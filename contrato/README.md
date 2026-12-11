# Contrato del juego

`game.json` es el acuerdo entre las dos mitades de Tizapp: los agentes lo **producen** y el juego lo **dibuja**. Mientras el contrato no cambie, cada mitad se puede construir y probar sin la otra.

```
contrato/
  game.schema.json    definición formal (JSON Schema 2020-12)
  verificar.py        valida los ejemplos y separa la parte pública de la clave
  ejemplos/
    fracciones-granja.game.json     evaluación: 3 niveles, 9 preguntas
    refuerzo-comparar.game.json     refuerzo: 1 nivel, 3 preguntas, con pistas
    *.public.json                   lo que recibe el navegador
    *.key.json                      lo que se queda en el servidor
```

## Verificar

```bash
pip install jsonschema
python contrato/verificar.py
```

Comprueba cada `*.game.json` contra el esquema, aplica las reglas que un esquema no puede expresar y confirma que los `*.public.json` y `*.key.json` guardados coinciden con lo que se genera. Si se cambia un ejemplo, `python contrato/verificar.py --escribir` los vuelve a generar.

## Tres archivos por juego

| Archivo | Contiene | Quién lo ve |
|---|---|---|
| `*.game.json` | El juego completo, con respuestas y validación | Agentes y servidor |
| `*.public.json` | Lo mismo sin `correcta`, `peso`, retroalimentaciones ni `validacion`. En evaluación, además, sin pistas | El navegador del alumno |
| `*.key.json` | Por cada pregunta: respuesta correcta, peso y retroalimentaciones | Solo el servidor |

Esa separación es la que garantiza que un alumno no encuentre las respuestas mirando el código de la página.

## Estructura

| Bloque | Qué define |
|---|---|
| `meta` | Título, tema y subtemas, edad, categoría, formato, mecánica, modo (`individual` o `salon`), escala de notas y de dónde vino el pedido (voz, texto o foto; si es refuerzo, de qué sesión y para qué grupo) |
| `tema_visual` | Mascota, escenario y paleta, elegidos de listas cerradas |
| `niveles[].minijuego` | Cómo se responden las preguntas del nivel: `botones` (la lista de siempre; es lo que vale si el campo falta), `atrapar` (las opciones caen y el niño mueve la mascota para recibir la correcta) o `globos` (las opciones suben en globos y se toca el correcto). La respuesta que se envía es la misma en los tres. Una pregunta con una opción de más de 16 caracteres (12 en `globos`) se responde con botones aunque su nivel sea un minijuego |
| `niveles[].preguntas[]` | Enunciado, ilustración opcional, tipo, opciones, respuesta correcta, peso, hasta tres pistas y retroalimentación |
| `validacion` | Qué encontró el Validador, qué encontró el Probador y si el profesor aprobó |

### Ilustraciones

El agente no adjunta imágenes: describe el dibujo y el juego lo pinta.

| Tipo | Campos | Ejemplo |
|---|---|---|
| `fraccion` | `forma` (círculo o barra), `partes`, `resaltadas` | Un círculo en 4 partes con 1 resaltada |
| `conjunto` | `objeto`, `cantidad`, `resaltados` | 8 ovejas, 3 resaltadas |
| `recta` | `desde`, `hasta`, `divisiones`, `punto` | Una recta de 0 a 1 en 8 divisiones |

## Reglas que el esquema no alcanza a expresar

Las aplica `verificar.py`, y las debe aplicar también el servidor antes de publicar:

- Los identificadores de niveles y preguntas no se repiten.
- El subtema de cada pregunta está en `meta.subtemas`.
- `correcta` apunta a una opción que existe.
- Una pregunta de verdadero o falso tiene exactamente las opciones "Verdadero" y "Falso".
- En una ilustración, lo resaltado no supera el total.
- En la escala, mínimo < nota de aprobación ≤ máximo.
- Una evaluación siempre pide nombre.
- Solo un juego de refuerzo puede decir de qué sesión viene.
- Las preguntas que el Validador marca como dudosas existen en el juego.

## Cambiar el contrato

1. Se acuerda entre los dos frentes; nadie lo cambia solo.
2. En el mismo cambio se actualizan el esquema, los ejemplos y este archivo.
3. `python contrato/verificar.py` tiene que terminar en verde.
4. Si el cambio rompe juegos ya guardados, sube `version`.
