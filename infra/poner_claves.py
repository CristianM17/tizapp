"""Pone las claves del bot y del modelo en el secreto de la aplicación y conecta el bot con el servidor.

Las claves se escriben aquí, en tu terminal, y no se muestran ni quedan en el historial:

    python infra/poner_claves.py --perfil <tu-perfil-de-aws>

Qué hace:
  1. Te pide el token del bot (el que entrega BotFather) y la clave de la API de OpenAI.
     Enter deja la que ya estaba.
  2. Las guarda en Secrets Manager, en el secreto tizapp/app.
  3. Reinicia las dos funciones para que lean el secreto nuevo.
  4. Le dice a Telegram a qué dirección enviar los mensajes (webhook), con un secreto que solo
     conocen Telegram y el servidor.

Opcional: --profesores 111,222 limita el bot a esos usuarios de Telegram (vacío = abierto).
"""
import argparse
import getpass
import json
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import boto3

SECRETO = "tizapp/app"
PILA = "tizapp"


def telegram(token: str, metodo: str, **datos) -> dict:
    cuerpo = urllib.parse.urlencode(datos).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/{metodo}", cuerpo, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        # Sin la dirección: lleva el token.
        raise SystemExit(f"Telegram rechazó {metodo}: {e.code} {e.read().decode()[:200]}") from None


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--perfil", help="perfil de AWS; sin él se usan las credenciales por defecto")
    p.add_argument("--region", default="us-east-1")
    p.add_argument("--profesores", help="identificadores de Telegram permitidos, separados por coma")
    p.add_argument("--solo-webhook", action="store_true", help="no pide claves: solo vuelve a conectar el bot")
    a = p.parse_args()

    sesion = boto3.Session(profile_name=a.perfil, region_name=a.region)
    sm, cf, lam = sesion.client("secretsmanager"), sesion.client("cloudformation"), sesion.client("lambda")

    salidas = {s["OutputKey"]: s["OutputValue"] for s in cf.describe_stacks(StackName=PILA)["Stacks"][0]["Outputs"]}
    url = salidas["UrlPublica"].rstrip("/")
    actual = json.loads(sm.get_secret_value(SecretId=SECRETO)["SecretString"])

    if not a.solo_webhook:
        print("Enter deja el valor que ya estaba. Lo que escribas no se ve en pantalla.")
        for clave, nombre in (("TELEGRAM_BOT_TOKEN", "Token del bot de Telegram"), ("OPENAI_API_KEY", "Clave de la API de OpenAI")):
            estado = "ya hay una" if actual.get(clave) else "falta"
            valor = getpass.getpass(f"{nombre} ({estado}): ").strip()
            if valor:
                actual[clave] = valor
    if a.profesores is not None:
        actual["TIZAPP_PROFESORES_PERMITIDOS"] = a.profesores.replace(" ", "")
    actual.setdefault("TELEGRAM_WEBHOOK_SECRET", secrets.token_urlsafe(32))
    faltan = [c for c in ("TELEGRAM_BOT_TOKEN", "OPENAI_API_KEY") if not actual.get(c)]

    sm.put_secret_value(SecretId=SECRETO, SecretString=json.dumps(actual))
    print("Secreto guardado.")

    # Las funciones leen el secreto al arrancar: cambiar una variable las obliga a arrancar de nuevo.
    sello = str(int(time.time()))
    for nombre in ("tizapp-web", "tizapp-agentes"):
        variables = lam.get_function_configuration(FunctionName=nombre)["Environment"]["Variables"]
        lam.update_function_configuration(FunctionName=nombre, Environment={"Variables": {**variables, "TIZAPP_CLAVES_EN": sello}})
        lam.get_waiter("function_updated_v2").wait(FunctionName=nombre)
    print("Funciones reiniciadas.")

    if actual.get("TELEGRAM_BOT_TOKEN"):
        token = actual["TELEGRAM_BOT_TOKEN"]
        yo = telegram(token, "getMe")["result"]
        telegram(token, "setWebhook", url=f"{url}/telegram/webhook", secret_token=actual["TELEGRAM_WEBHOOK_SECRET"],
                 allowed_updates=json.dumps(["message", "callback_query"]), drop_pending_updates="true")
        telegram(token, "setMyCommands", commands=json.dumps([
            {"command": "ayuda", "description": "Cómo pedir un juego"},
            {"command": "mis_juegos", "description": "Ver mis juegos y reutilizarlos"},
            {"command": "cerrar", "description": "Cerrar el juego y recibir las notas"},
            {"command": "hojas", "description": "Calificar hojas impresas con fotos"},
            {"command": "reporte", "description": "Reenviar el último Excel"},
            {"command": "tablero", "description": "Código para el panel de Deska"},
            {"command": "borrar", "description": "Borrar los datos de los alumnos"},
        ]))
        print(f"Bot conectado: https://t.me/{yo['username']}  ->  {url}/telegram/webhook")
    if faltan:
        print("Aún falta: " + ", ".join(faltan) + ". Vuelve a correr este script cuando la tengas.")
        sys.exit(1)
    print("Listo. Escríbele al bot: «Evaluación de fracciones para niños de 9 años».")


if __name__ == "__main__":
    main()
