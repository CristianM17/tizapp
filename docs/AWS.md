# Despliegue en AWS

Cómo llevar Tizapp a la cuenta de AWS del equipo, cómo comprobar que quedó bien y cómo apagarlo. La arquitectura y sus razones están en [ARQUITECTURA.md](ARQUITECTURA.md#3-arquitectura-en-aws).

> **Estado al 12 de diciembre de 2026:** desplegado con `infra/desplegar.sh`. La tabla dice qué se comprobó contra el servicio en la nube y qué falta.

| Qué | Cómo se comprobó | Resultado |
|---|---|---|
| El servicio responde | `GET /healthz` por la dirección pública | 200 |
| Publicar un juego (base y almacén) | `python -m tizapp.dev publicar` con las variables de la nube | Sesión creada en RDS, `game.json` en S3 |
| Juego del alumno y API | Tres alumnos responden por la API pública | 200 en cada paso; el JSON público no trae las respuestas |
| Tablero y QR | `GET /api/tablero/…` y `GET /qr/….png` | "3 de 3 terminaron"; imagen PNG |
| Cola y cierre automático | Al terminar los tres esperados, el trabajo viaja por SQS | Sesión cerrada, notas y Excel de 11 KB calculados en `tizapp-agentes` |
| Navegador dentro de Lambda | Trabajo `probar_juego` por la cola | El recorrido jugó las nueve preguntas y guardó dos capturas en S3. En frío tardó 67 segundos |
| Hoja imprimible en PDF | Trabajo `hacer_hoja` por la cola y, aparte, `GET /hoja/….pdf` sin prepararla antes | La cola la deja lista en 6 segundos y se descarga en menos de uno; armada en el momento por la función web tarda 5,5 segundos. Con 1 GB y 30 segundos la función web no alcanzaba: por eso tiene 2 GB y 90 segundos |
| Minijuegos | Un navegador de celular contra la dirección pública: se movió la mascota hasta recibir la respuesta correcta y se tocó un globo | El juego marcó el acierto, sumó la estrella y pasó al nivel de globos sin errores en el navegador. El recorrido del Probador dentro de la función de agentes también llegó al final (68 segundos) |
| Columnas nuevas sobre una base ya creada | Segundo despliegue | Cuatro columnas agregadas al arrancar, sin tocar datos |
| Webhook de Telegram | `POST /telegram/webhook` sin el secreto | 403 |
| Reloj | Registros de `tizapp-agentes` | Un trabajo `reloj` por minuto, de unos 10 ms |
| Bot y agentes con el modelo real | Conversación completa con el bot en Telegram | Pedido por texto, juego de 9 preguntas listo en menos de un minuto, aprobar, tres alumnos por la dirección pública, una hoja leída desde una foto, cierre con Excel de cinco hojas y refuerzo de 4 preguntas publicado y jugado |
| Voz con Amazon Transcribe | Nota de voz de 8 segundos enviada al bot | La bitácora mostró la transcripción exacta. La primera vez el juego no se armó por una regla del contrato sobre los refuerzos pedidos directamente; con la corrección desplegada se repitió el mismo audio y el juego se armó, pasó el Validador y el Probador lo recorrió |

## Qué se crea

```mermaid
flowchart LR
    subgraph pila["Pila de CloudFormation: tizapp"]
        web["Lambda tizapp-web<br/>+ Function URL"]
        agentes["Lambda tizapp-agentes"]
        cola["SQS tizapp-trabajos<br/>+ tizapp-fallos"]
        reloj["EventBridge tizapp-reloj"]
        base[("RDS tizapp")]
        s3[("S3 tizapp-CUENTA")]
        sb["Secreto tizapp/base"]
        rol["Rol de IAM"]
    end
    ecr["ECR tizapp<br/>(lo crea el paso 1)"] --> web
    ecr --> agentes
    sa["Secreto tizapp/app<br/>(se crea a mano)"] -.-> web
    sa -.-> agentes
```

Fuera de la pila quedan dos cosas, a propósito: el repositorio de ECR (tiene que existir antes, porque la pila necesita la imagen) y el secreto `tizapp/app` (lleva claves que nadie debe escribir en un archivo).

## Camino corto: dos guiones

Con AWS CLI v2, Docker encendido y un perfil que apunte a la cuenta:

```bash
PERFIL=<tu-perfil> bash infra/desplegar.sh          # imagen, repositorio, secreto y pila
python infra/poner_claves.py --perfil <tu-perfil>   # claves del bot y del modelo, y webhook
```

`desplegar.sh` se puede repetir las veces que haga falta: cada corrida construye la imagen, la sube y actualiza las dos funciones. La primera vez crea además el repositorio de ECR y el secreto `tizapp/app` (con el secreto del webhook ya generado y las dos claves vacías), y despliega dos veces para que el servicio conozca su propia dirección. Tarda unos quince minutos la primera vez (casi todo es la base) y cuatro o cinco las siguientes.

`poner_claves.py` pide el token del bot y la clave de la API de OpenAI en la terminal, sin mostrarlas, las guarda en Secrets Manager, reinicia las funciones y le dice a Telegram a dónde enviar los mensajes. Con `--profesores 111,222` el bot solo atiende a esos usuarios de Telegram; con `--solo-webhook` vuelve a conectar el bot sin pedir claves.

Al arrancar, el servicio crea las tablas que falten y agrega las columnas nuevas a las que ya existían; nunca borra ni cambia datos. No hay un paso de migración aparte.

Los pasos de abajo son lo mismo que hacen los guiones, uno por uno, para entenderlos o para cuando algo falla a mitad.

## Antes de empezar

- AWS CLI v2 con un perfil que apunte a la cuenta del equipo. En los comandos se usa la variable `PERFIL`.
- Docker.
- El token del bot (lo entrega BotFather en Telegram) y una clave de la API de OpenAI.

```bash
export PERFIL=<tu-perfil>
export REGION=us-east-1
export CUENTA=$(aws sts get-caller-identity --profile $PERFIL --query Account --output text)
```

## Paso 0. Guardar las claves, una sola vez

Las claves se escriben en la terminal de quien despliega y van directo a Secrets Manager. No se pegan en el chat, en el repositorio ni en un archivo.

```bash
aws secretsmanager create-secret --profile $PERFIL --region $REGION \
  --name tizapp/app \
  --secret-string '{"TELEGRAM_BOT_TOKEN":"...","TELEGRAM_WEBHOOK_SECRET":"...","OPENAI_API_KEY":"..."}'
```

`TELEGRAM_WEBHOOK_SECRET` es una cadena aleatoria que uno inventa (letras, números, guion y guion bajo). Telegram la devuelve en cada llamada y el servidor rechaza lo que no la traiga.

## Paso 1. Construir y subir la imagen

```bash
ECR=$CUENTA.dkr.ecr.$REGION.amazonaws.com
TAG=$(date +%Y%m%d%H%M)

aws ecr describe-repositories --repository-names tizapp --profile $PERFIL --region $REGION >/dev/null 2>&1 \
  || aws ecr create-repository --repository-name tizapp --profile $PERFIL --region $REGION

aws ecr get-login-password --profile $PERFIL --region $REGION | docker login --username AWS --password-stdin $ECR

docker build --platform linux/amd64 --provenance=false --sbom=false -t $ECR/tizapp:$TAG .
docker push $ECR/tizapp:$TAG
```

Lambda solo acepta imágenes de una plataforma y sin los anexos que BuildKit agrega por defecto; de ahí `--provenance=false --sbom=false`.

Lo que debe traer la imagen:

- Base `python:3.12-slim` con el servidor instalado.
- Lambda Web Adapter, copiado desde su imagen pública a `/opt/extensions/lambda-adapter`. Es lo que traduce los eventos de Lambda (la Function URL y la cola) a peticiones HTTP normales para FastAPI.
- Chromium y sus dependencias: `playwright install --with-deps chromium`.
- Arranque con `uvicorn` escuchando en `$PORT`, y una ruta `/healthz` que responda apenas el proceso esté listo.

## Paso 2. Desplegar la pila

La dirección pública solo existe después del primer despliegue, y el servidor la necesita para armar los enlaces y los QR. Por eso se despliega dos veces la primera vez.

```bash
desplegar() {
  aws cloudformation deploy --profile $PERFIL --region $REGION \
    --stack-name tizapp --template-file infra/cloudformation.yml \
    --capabilities CAPABILITY_IAM \
    --parameter-overrides ImagenUri=$ECR/tizapp:$TAG UrlPublica="$1"
}

desplegar ""
URL=$(aws cloudformation describe-stacks --profile $PERFIL --region $REGION --stack-name tizapp \
  --query "Stacks[0].Outputs[?OutputKey=='UrlPublica'].OutputValue" --output text)
desplegar "${URL%/}"
echo $URL
```

La base tarda unos diez minutos en crearse la primera vez. Los despliegues siguientes solo cambian la imagen y toman uno o dos minutos: repetir el paso 1 y `desplegar "${URL%/}"`.

## Paso 3. Conectar Telegram

```bash
curl -s "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/setWebhook" \
  -d "url=${URL%/}/telegram/webhook" \
  -d "secret_token=$TELEGRAM_WEBHOOK_SECRET"
```

Aquí `TELEGRAM_BOT_TOKEN` y `TELEGRAM_WEBHOOK_SECRET` son variables de la terminal de quien despliega, con los mismos valores del paso 0.

## Paso 4. Comprobar

| Qué | Cómo | Resultado esperado |
|---|---|---|
| El servicio responde | `curl ${URL%/}/healthz` | 200 |
| Telegram llega | `curl -s "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/getWebhookInfo"` | La dirección correcta y `last_error_message` vacío |
| La cola trabaja | Escribirle al bot y mirar `aws sqs get-queue-attributes` de `tizapp-trabajos` | El mensaje entra y sale; `tizapp-fallos` sigue en cero |
| Los agentes corren | `aws logs tail /aws/lambda/tizapp-agentes --follow --profile $PERFIL --region $REGION` | Una línea por agente |
| El reloj no estorba | Los mismos registros | Un trabajo `reloj` por minuto que termina en menos de un segundo |

Si algo cae en `tizapp-fallos`, el mensaje conserva el trabajo completo: se lee, se corrige la causa y se reenvía a `tizapp-trabajos`.

## Lo que ya se sabe de esta cuenta

Aprendido en un despliegue anterior del equipo en la misma cuenta:

- **App Runner** no recibe cuentas nuevas desde el 30 de abril de 2026.
- **CloudFront** y **Bedrock con modelos de Anthropic** no están habilitados en la cuenta. Por eso el juego lo sirve la función y los agentes llaman a la API de OpenAI directamente.
- **Amazon Transcribe** sí responde con las credenciales de la cuenta.
- Una **Function URL pública necesita dos permisos** (`InvokeFunctionUrl` e `InvokeFunction` limitado a la URL). Con uno solo responde 403. La plantilla trae los dos.
- Las cuentas nuevas tienen **tope de 3008 MB** de memoria por función; es lo que pide `tizapp-agentes`.

Cosas a tener presentes:

- **Chromium dentro de Lambda.** Se lanza con `--no-sandbox`, `--single-process`, `--no-zygote` y `--disable-dev-shm-usage`, y solo puede escribir en `/tmp` (la plantilla pone `HOME=/tmp`). Si el navegador no abre, el Probador lo dice en la vista previa ("no se pudo abrir un navegador") y el juego llega igual al profesor, con el contrato comprobado.
- **Arranque en frío.** La imagen con Chromium es grande; la primera llamada tras un rato de inactividad puede tardar varios segundos. Antes de grabar se hace una llamada de calentamiento.
- **Límite de concurrencia.** La cola entrega a lo sumo dos trabajos a la vez. Alcanza para la demostración; para un salón de verdad no hace falta más, porque los niños usan la función web, no la de agentes.

## Costo

Estimado, sin medir: menos de 5 dólares de AWS por la semana del evento.

| Servicio | Estimado |
|---|---|
| RDS `db.t4g.micro` | Dentro de la capa gratuita si la cuenta aún la tiene; si no, cerca de 0,40 dólares al día |
| Lambda, SQS, EventBridge, S3, registros | Dentro de la capa gratuita con el uso de una demostración |
| Transcribe | 0,024 dólares por minuto de audio |
| Secrets Manager | 0,40 dólares al mes por secreto |

El gasto real es el de los modelos y se mide por juego: [ARQUITECTURA.md](ARQUITECTURA.md#54-modelos-y-costo).

## Apagar

```bash
aws cloudformation delete-stack --profile $PERFIL --region $REGION --stack-name tizapp
```

Borra todo lo de la pila, incluida la base. El bucket se conserva a propósito (ahí están los juegos y los reportes); para borrarlo hay que vaciarlo primero. Quedan además el repositorio de ECR y el secreto `tizapp/app`, que se borran a mano.

Antes de apagar conviene quitar el webhook: `curl "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/deleteWebhook"`.

Para dejar de pagar la base sin perder nada mientras no se usa, se puede detener desde la consola de RDS (se vuelve a encender sola a los siete días).
