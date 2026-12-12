#!/usr/bin/env bash
# Construye la imagen, la sube a ECR y despliega la pila de Tizapp.
#
#   PERFIL=<perfil-de-aws> bash infra/desplegar.sh
#
# La primera vez crea el repositorio de imágenes y el secreto tizapp/app (con el secreto del
# webhook ya generado y las claves del bot y del modelo vacías: se ponen después con
# infra/poner_claves.py). Se puede repetir las veces que haga falta; cada corrida sube una
# imagen nueva y actualiza las dos funciones.
set -euo pipefail
export MSYS_NO_PATHCONV=1

: "${PERFIL:?Falta PERFIL=<perfil de AWS>}"
REGION="${REGION:-us-east-1}"
AWS="aws --profile $PERFIL --region $REGION"
cd "$(dirname "$0")/.."

CUENTA=$($AWS sts get-caller-identity --query Account --output text)
ECR="$CUENTA.dkr.ecr.$REGION.amazonaws.com"
TAG=$(date +%Y%m%d%H%M%S)

echo "== 1/4 Secreto de la aplicación"
if ! $AWS secretsmanager describe-secret --secret-id tizapp/app >/dev/null 2>&1; then
  SECRETO=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
  $AWS secretsmanager create-secret --name tizapp/app \
    --description "Tizapp: token del bot, secreto del webhook y clave del modelo." \
    --secret-string "{\"TELEGRAM_BOT_TOKEN\":\"\",\"TELEGRAM_WEBHOOK_SECRET\":\"$SECRETO\",\"OPENAI_API_KEY\":\"\"}" >/dev/null
  echo "   creado (claves del bot y del modelo vacías)"
else
  echo "   ya existe"
fi

echo "== 2/4 Imagen"
$AWS ecr describe-repositories --repository-names tizapp >/dev/null 2>&1 \
  || $AWS ecr create-repository --repository-name tizapp >/dev/null
$AWS ecr get-login-password | docker login --username AWS --password-stdin "$ECR" >/dev/null
docker build --platform linux/amd64 --provenance=false --sbom=false -t "$ECR/tizapp:$TAG" .
docker push "$ECR/tizapp:$TAG"

desplegar() {
  $AWS cloudformation deploy --stack-name tizapp --template-file infra/cloudformation.yml \
    --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset \
    --parameter-overrides ImagenUri="$ECR/tizapp:$TAG" UrlPublica="$1" Modelo="${MODELO:-gpt-5.5}"
}
url() {
  $AWS cloudformation describe-stacks --stack-name tizapp \
    --query "Stacks[0].Outputs[?OutputKey=='UrlPublica'].OutputValue" --output text 2>/dev/null || true
}

echo "== 3/4 Pila"
URL=$(url)
if [ -z "$URL" ] || [ "$URL" = "None" ]; then
  # Primera vez: la dirección pública no existe hasta que se crea la función.
  desplegar ""
  URL=$(url)
fi
desplegar "${URL%/}"

echo "== 4/4 Comprobación"
curl -s -o /dev/null -w "   ${URL%/}/healthz -> %{http_code} en %{time_total}s\n" --max-time 60 "${URL%/}/healthz" || true
echo "Listo: ${URL%/}"
