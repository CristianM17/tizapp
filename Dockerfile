# Una sola imagen para las dos funciones de Lambda (tizapp-web y tizapp-agentes).
# Lambda Web Adapter traduce los eventos de Lambda a peticiones HTTP para FastAPI.
FROM python:3.12-slim

COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.9.0 /lambda-adapter /opt/extensions/lambda-adapter

ENV PORT=8080 \
    PYTHONUNBUFFERED=1 \
    TIZAPP_RAIZ=/app \
    PLAYWRIGHT_BROWSERS_PATH=/opt/navegadores \
    HOME=/tmp

WORKDIR /app

# Primero las dependencias y el navegador: esta capa solo se rehace si cambia pyproject.toml.
# libatomic1 lo necesita el Node que trae Playwright y la imagen slim no lo incluye.
COPY server/pyproject.toml server/pyproject.toml
RUN mkdir -p server/tizapp && touch server/tizapp/__init__.py \
    && apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && pip install --no-cache-dir -e "./server[aws,navegador]" \
    && playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

COPY server/tizapp server/tizapp
COPY contrato contrato
COPY player player

CMD ["python", "-m", "uvicorn", "tizapp.app:app", "--host", "0.0.0.0", "--port", "8080"]
