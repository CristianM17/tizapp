# Demostración y entrega

El caso que se muestra, el guion del video de dos minutos y los textos que se pegan en el formulario de entrega. El jurado no ve una presentación en vivo: califica con el repositorio, el video y la descripción.

## El caso

Una sola historia, siempre la misma, para ensayarla hasta que salga sin tropiezos.

| | |
|---|---|
| Profesora | Marta, tercero de primaria, escuela rural |
| Pedido | Un audio de 8 segundos: "Mañana enseño fracciones a mis niños de tercero, tienen 9 años. Hazme una evaluación cortica" |
| Juego | "Fracciones en la granja": 3 niveles, 9 preguntas, mascota oveja |
| Alumnos | Tres celulares con nombres ficticios: Sofía, Mateo y Valentina |
| Lo que pasa | Valentina acierta todo. Sofía y Mateo fallan las de comparar fracciones: creen que 1/6 es más que 1/3 porque el 6 es más grande |
| Resultado | Excel con las notas. Recomendación para Sofía y Mateo. Refuerzo propuesto: "¿Cuál fracción es mayor?" |

Los dos juegos del caso ya existen como ejemplos del contrato: `contrato/ejemplos/fracciones-granja.game.json` y `contrato/ejemplos/refuerzo-comparar.game.json`. Sirven de referencia de calidad para lo que deben producir los agentes y de respaldo si algo falla el día de grabar.

## Guion del video

Dos minutos como máximo. Pantalla del celular de la profesora a la izquierda y lo que ocurre a la derecha. Narración corta; que se vea trabajar al producto.

| Tiempo | Qué se ve | Qué se dice |
|---|---|---|
| 0:00 – 0:12 | La profesora frente a una pila de cuadernos. Texto en pantalla: "Preparar, calificar y reforzar: horas que no tiene" | "Marta tiene 32 niños y una tarde. Preparar una actividad, calificarla y pensar qué hacer con quien no entendió le toma más horas de las que tiene." |
| 0:12 – 0:22 | Telegram. Marta graba el audio y lo envía | "Con Tizapp solo lo dice." |
| 0:22 – 0:45 | La bitácora se llena en el chat: Orquestador, Pedagogo, Validador ("la pregunta 7 tenía dos respuestas válidas; la reescribí"), Constructor, Probador con sus capturas | "Un equipo de agentes hace el trabajo: uno escribe las preguntas, otro las resuelve sin ver las respuestas para atrapar errores, otro arma el juego y otro lo juega completo antes de mostrárselo." |
| 0:45 – 0:55 | Vista previa. Marta toca "Aprobar". Llegan el enlace, el QR y la hoja imprimible | "Nada se publica sin que ella lo apruebe." |
| 0:55 – 1:15 | Tres celulares jugando: Sofía mueve la oveja y atrapa "1/4" mientras caen las demás; Mateo revienta un globo; confeti y estrellas. Corte al modo salón en un televisor. En el chat de Marta, el tablero: "2 de 3 terminaron" | "Los niños entran con un código, sin cuenta, y juegan de verdad: atrapan la respuesta, revientan el globo. Si no hay celulares, juegan por equipos en una sola pantalla, o en papel." |
| 1:15 – 1:35 | Marta toca "Cerrar". Llega el Excel. Se abre: hoja de notas y hoja de recomendaciones | "Al cerrar, Marta recibe las notas listas para su planilla y qué le cuesta a cada niño." |
| 1:35 – 1:50 | Mensaje del agente: "Sofía y Mateo comparan mirando solo el número de abajo. Les preparé un refuerzo". Marta aprueba. Sofía juega el refuerzo, con pistas | "Y lo que ninguna otra herramienta hace: un agente convierte los errores de cada grupo en un juego nuevo, hecho para ellos." |
| 1:50 – 2:00 | En Deska: un agente agrega una clase al panel "Plan de clases" y, al lado, el panel "Tablero del profe" con la clase en vivo. Nombre y repositorio | "Tizapp. El profe lo pide con su voz; los agentes hacen el resto." |

Para grabar:

- Hacer primero una corrida de calentamiento: la primera llamada tras un rato de inactividad tarda más.
- Grabar la creación completa una vez en tiempo real y acelerar la espera en edición, dejando visible que es un solo proceso sin cortes tramposos.
- Nombres ficticios en todas las pantallas. Sin tokens, sin claves, sin el número de teléfono real en la barra de Telegram.
- Subirlo como público o no listado y abrirlo en una ventana de incógnito antes de entregar.

## Textos para el formulario

Los tres primeros son obligatorios y tienen un tope de 400 caracteres; el del panel, 500. Están escritos como si todo el segundo nivel se hubiera terminado: **antes de pegar, quitar lo que no llegó**. Las longitudes se verifican con `python docs/verificar_textos.py`.

<!-- texto:problema max=400 -->
Un profesor de primaria gasta horas preparando una actividad, calificándola y pensando qué hacer con quien no entendió. Las herramientas actuales le piden formularios y lo dejan solo después del quiz. Tizapp es para ese profesor, incluso en escuelas con poca conexión y sin celulares: lo pide con un audio y recibe el juego, las notas y el refuerzo.
<!-- /texto -->

<!-- texto:uso max=400 -->
El profesor manda a Telegram un audio, un texto o la foto del libro. Ve en el chat cómo los agentes arman el juego, revisa la vista previa y aprueba. Comparte el QR, lo proyecta para jugar por equipos o imprime la hoja. Al cerrar recibe un Excel con notas y recomendaciones, y un refuerzo listo para los niños que lo necesitan.
<!-- /texto -->

<!-- texto:agentes max=400 -->
Ocho agentes con rol propio. El Pedagogo escribe; el Validador resuelve a ciegas y devuelve lo ambiguo; el Constructor arma el juego; el Probador lo juega en un navegador y reporta fallos. El Lector califica las hojas impresas desde una foto. Tras el cierre, el Analista agrupa a los niños por tipo de error y el de Refuerzo lanza un juego nuevo por grupo. El profesor solo aprueba.
<!-- /texto -->

<!-- texto:distinto max=400 -->
No termina en el quiz, ni se juega como un quiz: el niño atrapa la respuesta con su mascota. Cierra el circuito completo: crear, aplicar, entender a cada niño y reforzar con un juego hecho a partir de sus errores reales. Los agentes se revisan entre sí antes de mostrarle algo al profesor. Y funciona donde otras no llegan: por audio, sin cuentas, en una sola pantalla o en papel.
<!-- /texto -->

<!-- texto:falta max=400 -->
Más mecánicas de juego y tipos de pregunta, un tutor que dé pistas en vivo, mensajes a las familias y WhatsApp como canal. Falta probarlo con profesores reales en el aula: hasta hoy se validó con el equipo. Las preguntas las genera un modelo y pueden tener errores; por eso el profesor aprueba siempre.
<!-- /texto -->

<!-- texto:panel max=500 -->
Dos paneles. "Tablero del profe" muestra en el lienzo la clase en vivo: quién juega, quién terminó y en qué tema se equivocan. "Plan de clases" guarda las clases por evaluar y tiene acciones para los agentes de Deska: agregar_clase, ver_plan y marcar_pedida; un agente lo llena y el profesor copia cada pedido al bot. Se cargan con Build a panel, Load a folder, desde deska/tablero-del-profe y deska/plan-de-clases. El paso a paso está en el README y en docs/DESKA.md.
<!-- /texto -->

## Antes de entregar

- [ ] El video dura dos minutos o menos y se ve sin iniciar sesión.
- [ ] El repositorio es público y el README coincide con lo que hace el producto.
- [ ] Cada texto del formulario describe algo que se ve en el video.
- [ ] `python docs/verificar_textos.py` pasa.
- [ ] Se quitó de los textos lo que no se alcanzó a construir.
