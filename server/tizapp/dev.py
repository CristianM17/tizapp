"""Herramientas para trabajar sin Telegram ni agentes.

    python -m tizapp.dev publicar contrato/ejemplos/fracciones-granja.game.json [--minutos 30] [--esperados 3] [--salon]
    python -m tizapp.dev simular CODIGO          tres alumnos de mentira juegan la sesión
    python -m tizapp.dev cerrar CODIGO           cierra, calcula notas y guarda el Excel
    python -m tizapp.dev tablero CODIGO          muestra el tablero como lo vería el profesor
"""
import argparse
import json
import sys
from pathlib import Path

from tizapp import contrato
from tizapp.almacen import almacen
from tizapp.api.profesor import enlace, qr_png
from tizapp.config import config
from tizapp.db import crear_tablas, sesion_db
from tizapp.report import analisis, datos as datos_mod, tablero as tablero_mod
from tizapp.servicios import juegos, sesiones

# Sofía y Mateo comparan mirando solo el número de abajo; Valentina acierta todo; Samuel no termina.
ALUMNOS_DE_PRUEBA = {
    "Valentina": {},
    "Sofía": {"p4": 1, "p5": 0, "p6": 0},
    "Mateo": {"p4": 1, "p5": 0, "p6": 0, "p8": 0},
    "Samuel": None,
}


def publicar(args) -> None:
    juego = json.loads(Path(args.archivo).read_text(encoding="utf-8"))
    if args.salon:
        juego["meta"]["modo"] = "salon"
    with sesion_db() as db:
        fila = juegos.registrar_borrador(db, juegos.profesor_local(db), juego)
        sesion = juegos.publicar(db, fila, minutos=args.minutos, esperados=args.esperados)
        base = config().url_publica
        carpeta = config().datos / "qr"
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / f"{sesion.codigo}.png").write_bytes(qr_png(sesion.codigo))
        print(f"Juego:        {fila.titulo} ({fila.categoria}, {fila.modo})")
        print(f"Vista previa: {base}/vista/{fila.token_vista_previa}")
        print(f"Para jugar:   {enlace(sesion.codigo)}")
        print(f"Código:       {sesion.codigo}")
        print(f"QR:           {carpeta / (sesion.codigo + '.png')}")
        print(f"Hoja:         {base}/hoja/{sesion.codigo}")
        print(f"Tablero:      {base}/api/tablero/{sesion.token_tablero}")


def simular(args) -> None:
    with sesion_db() as db:
        sesion = _sesion(db, args.codigo)
        completo, _, clave = juegos.cargar(sesion.juego)
        ids = [p["id"] for p in contrato.preguntas(completo)]
        for nombre, errores in ALUMNOS_DE_PRUEBA.items():
            intento = sesiones.registrar_alumno(db, sesion, nombre)
            for n, pid in enumerate(ids):
                if errores is None and n >= 4:
                    break
                correcta = clave["preguntas"][pid]["correcta"]
                opcion = (errores or {}).get(pid, correcta)
                sesiones.responder(db, sesion, intento, pid, opcion, tiempo_ms=9000 + 1500 * n)
            if errores is not None:
                sesiones.completar(db, sesion, intento)
            db.refresh(sesion)
        print(f"Jugaron {', '.join(ALUMNOS_DE_PRUEBA)} en {sesion.codigo}.")


def cerrar(args) -> None:
    with sesion_db() as db:
        sesion = _sesion(db, args.codigo)
        reporte = sesiones.cerrar(db, sesion, "profesor")
        destino = config().datos / "reportes" / reporte.nombre_archivo
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(almacen().leer(reporte.ruta))
        datos = datos_mod.de_sesion(sesion)
        print(analisis.texto_resumen(datos))
        print(f"Excel: {destino}")
        for grupo in analisis.grupos_de_refuerzo(datos):
            print(f"Refuerzo sugerido de «{grupo['subtema']}» para: {', '.join(grupo['alumnos'])}")


def tablero(args) -> None:
    with sesion_db() as db:
        print(tablero_mod.texto(tablero_mod.estado(datos_mod.de_sesion(_sesion(db, args.codigo)))))


def _sesion(db, codigo):
    sesion = sesiones.buscar(db, codigo)
    if sesion is None:
        sys.exit(f"No existe la sesión {codigo}")
    return sesion


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="python -m tizapp.dev", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("publicar")
    p.add_argument("archivo")
    p.add_argument("--minutos", type=int)
    p.add_argument("--esperados", type=int)
    p.add_argument("--salon", action="store_true", help="publica el mismo juego en modo salón")
    p.set_defaults(funcion=publicar)
    for nombre, funcion in (("simular", simular), ("cerrar", cerrar), ("tablero", tablero)):
        p = sub.add_parser(nombre)
        p.add_argument("codigo")
        p.set_defaults(funcion=funcion)
    args = parser.parse_args()
    crear_tablas()
    args.funcion(args)


if __name__ == "__main__":
    main()
