# Tizapp

**El profe lo pide con un audio. Un equipo de agentes arma el juego, lo revisa, lo prueba y, cuando los niños terminan, le entrega las notas y el refuerzo para quien lo necesita.**

Tizapp es un bot de Telegram para profesores y un juego web para sus alumnos. El profesor describe la clase con su voz, un texto o la foto de una página del libro. Los agentes hacen el resto: escriben las preguntas, las verifican, construyen el juego, lo juegan para probarlo y lo dejan listo para compartir con un código QR. Al cerrar, el profesor recibe en el mismo chat un Excel con las notas, qué le cuesta a cada niño y un juego de refuerzo ya armado para quienes lo necesitan.

Proyecto del equipo **JFB DEVS** para el [Deskathon 2026](https://deskathon.deska.dev/), temática "Agentes para todos".

> **Estado al 11 de diciembre de 2026:** el juego, la API, el reporte, el bot de Telegram y los ocho agentes están escritos y desplegados en AWS. La sección [Qué funciona hoy](#qué-funciona-hoy) dice exactamente qué se probó y cómo.

## Cómo se usa

```mermaid
flowchart LR
    a["El profe manda un audio:<br/><i>Mañana enseño fracciones<br/>a niños de 9 años</i>"] --> b["Los agentes escriben,<br/>verifican, construyen<br/>y prueban el juego"]
    b --> c["El profe revisa<br/>y toca Aprobar"]
    c --> d["Los niños juegan<br/>con un QR, sin cuenta"]
    d --> e["Llega el Excel:<br/>notas y qué le cuesta<br/>a cada niño"]
    e --> f["Refuerzo propuesto<br/>para quien lo necesita"]
    f -. "aprobar" .-> d
```

1. **Pedir.** Un audio, un texto o la foto del libro, por Telegram. Sin formularios.
2. **Ver trabajar.** El chat muestra qué hace cada agente: "Validador: la pregunta 7 tenía dos respuestas válidas; la reescribí".
3. **Aprobar.** El profesor recibe la vista previa y decide. Nada se publica sin su visto bueno. Si algo no le gusta, lo dice con sus palabras: "hazla más fácil".
4. **Jugar.** Enlace y QR para los celulares, **modo salón** para jugar por equipos en una sola pantalla, o la **hoja imprimible** donde no hay internet: el profesor manda la foto de cada hoja respondida y un agente la lee.
5. **Entender.** Al cerrar llega un Excel con las notas listas para la planilla y una recomendación por alumno.
6. **Reforzar.** Un agente agrupa a los niños por el error que cometieron y propone un juego distinto para cada grupo. El profesor lo aprueba con un toque.

## Por qué no es otro generador de quizzes

Kahoot, Wordwall o MagicSchool ayudan a hacer la actividad. Ninguna de las herramientas revisadas cierra el circuito: crear, aplicar, entender a cada niño y reforzar.

| | Generadores de quizzes | Tizapp |
|---|---|---|
| Cómo se pide | Formulario o editor pregunta por pregunta | Un audio, un texto o una foto |
| Cómo responde el niño | Toca una opción de una lista | Juega: mueve su mascota para atrapar la respuesta que cae o revienta el globo que la lleva |
| Quién verifica las preguntas | El profesor, a mano | Un agente que las resuelve a ciegas y el profesor aprueba |
| Quién prueba que funcione | Nadie | Un agente que lo juega en un navegador |
| Qué recibe el profesor al final | Un puntaje | Excel con notas, análisis por tema y qué hacer con cada niño |
| Qué pasa con quien no aprendió | Nada | Juego de refuerzo hecho con sus errores reales |
| Si los niños no tienen celular | No sirve | Modo salón y hoja imprimible |

### El niño juega, no llena un cuestionario

![Los minijuegos: atrapar la respuesta y reventar el globo](docs/capturas/minijuegos.png)

Cada nivel se responde con un minijuego que elige el Constructor según lo que se pregunta:

- **Atrapa la respuesta.** Las opciones caen del cielo. El niño mueve su mascota con el dedo, recibe la correcta y esquiva las demás.
- **Revienta el globo.** Las opciones suben flotando y el niño toca el globo que lleva la correcta.
- **Botones.** La lista de siempre, para las preguntas que piden leer con calma o cuyas opciones son frases.

Hay estrellas por cada acierto, racha, sonidos y confeti. Lo que no cambia es lo que le importa al profesor: cada jugada es una respuesta a una pregunta, el servidor la corrige y la nota sale igual. Tres cuidados para que el juego no dañe la medición:

- En una **evaluación** lo atrapado se confirma («¿Tu respuesta es 3/4?»): la nota mide lo que el niño sabe, no su puntería. Tampoco se le dice si acertó.
- Nada se atrapa solo: hasta que el niño no mueve la mascota, las respuestas pasan de largo.
- Con teclado, lector de pantalla o el enlace «Prefiero responder con botones» se responde sin jugar, y si el dispositivo pide menos movimiento el juego usa botones.

## El equipo de agentes

| Agente | Qué decide y hace |
|---|---|
| **Orquestador** | Entiende el audio, el texto o la foto y arma el pedido. Solo pregunta si falta algo imprescindible |
| **Pedagogo** | Escribe objetivos, preguntas, pistas e ilustraciones según la edad |
| **Validador** | Resuelve cada pregunta sin ver la respuesta y marca las ambiguas o mal planteadas |
| **Constructor** | Reparte las preguntas en niveles, elige el minijuego de cada uno, arma el juego y lo valida contra el contrato |
| **Probador** | Abre un navegador, juega el juego completo y reporta fallos con capturas |
| **Analista** | Tras el cierre, detecta patrones de error, agrupa alumnos y redacta las recomendaciones |
| **Refuerzo** | Convierte cada grupo de errores en un juego nuevo y lo manda a aprobación |
| **Lector** | Lee la foto de una hoja impresa que un niño respondió a mano: el nombre y qué marcó en cada pregunta. No ve la clave, y lo que no distingue lo pregunta en vez de adivinarlo |

Las notas y el Excel los calcula código determinista: un número que va a la planilla del profesor no depende de un modelo.

```mermaid
flowchart LR
    orq["Orquestador"] --> ped["Pedagogo"]
    ped --> val["Validador"]
    val -- "no coincide" --> ped
    val --> con["Constructor"]
    con --> pro["Probador"]
    pro -- "encontró fallos" --> con
    pro --> ok{"El profesor<br/>aprueba"}
    ok --> jugar["Los niños juegan"]
    jugar --> ana["Analista"]
    ana --> ref["Refuerzo"]
    ref -- "un juego por grupo" --> ped
```

Cómo se coordinan, qué recibe y entrega cada uno y cómo se reintentan los fallos: [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md#5-agentes).

## Qué incluye

**Imprescindible para la entrega**

- Pedido por voz y texto, con la bitácora de los agentes en el chat.
- Validador, Probador y aprobación del profesor antes de publicar.
- Juego de aventura por niveles con minijuegos (atrapar la respuesta, reventar el globo), ilustraciones, lectura en voz alta y respaldo ante mala conexión.
- Enlace y QR, sin cuenta para el alumno.
- Cierre de la sesión, notas y Excel en el mismo chat.
- Análisis por alumno y juego de refuerzo con aprobación.

**Segundo nivel**

- Pedido por foto del libro, la guía o el cuaderno.
- Modo salón: una pantalla, equipos y turnos.
- Hoja imprimible en PDF, y lectura de las hojas respondidas a partir de fotos (`/hojas`).
- Tablero en vivo en el chat y como panel dentro de Deska.

**Después del evento**

- Más mecánicas, formatos y categorías (el contrato ya las contempla).
- Tutor en vivo, versionado y vigencia de los juegos ([docs/DESPUES_DEL_EVENTO.md](docs/DESPUES_DEL_EVENTO.md)).
- WhatsApp, mensajes a las familias y dificultad adaptativa.

**Fuera de alcance:** cuentas de alumno, juegos en 3D y calificación oficial. Tizapp apoya la decisión del profesor; no la reemplaza.

## Arquitectura

![Arquitectura de Tizapp en AWS](docs/diagramas/arquitectura-aws.png)

Una sola imagen de contenedor, desplegada como servicio web y como trabajador de agentes. La función web responde al instante y deja el trabajo largo en una cola; la de agentes lo ejecuta y le escribe al profesor.

| Capa | Tecnología |
|---|---|
| Servidor | Python 3.12, FastAPI |
| Bot del profesor | Telegram Bot API, llamada directamente con httpx (webhook en AWS, sondeo en local) |
| Agentes | SDK de OpenAI para Python (`gpt-5.5` por defecto), salida estructurada y llamadas a funciones |
| Voz a texto | Amazon Transcribe |
| Probador y PDF | Playwright para Python |
| Juego del alumno | HTML, CSS y JavaScript sin framework; ilustraciones en SVG |
| Datos | PostgreSQL en RDS; SQLite en local |
| Reporte | openpyxl |
| QR | segno |
| Nube | AWS: Lambda, SQS, EventBridge, RDS, S3, Secrets Manager, ECR |

Detalle, flujos y modelo de datos: [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md). Despliegue paso a paso: [docs/AWS.md](docs/AWS.md).

## Qué funciona hoy

Todo el recorrido está escrito: del mensaje del profesor al juego revisado, de la partida al Excel y del Excel al refuerzo. Cada fila dice cómo se comprobó, porque no es lo mismo "pasa las pruebas" que "lo usó un profesor".

| Parte | Estado |
|---|---|
| Contrato del juego (`contrato/`) y sus dos ejemplos | Funciona, con verificador |
| Juego del alumno (`player/`): celular, pantalla del salón por equipos, refuerzo con pistas, lectura en voz alta, sin conexión a mitad de partida | Funciona, probado en navegador |
| Minijuegos (`player/minijuegos.js`): atrapar la respuesta y reventar el globo, con confirmación en las evaluaciones y paso a botones cuando una opción no cabe | Funciona, probado en navegador con el puntero y con teclado. Falta verlo en manos de niños: la velocidad por edad es una estimación |
| API de la sesión: el servidor corrige y el navegador nunca recibe las respuestas | Funciona |
| Notas, análisis por subtema, grupos de refuerzo y Excel de cinco hojas | Funciona |
| Cierre por tiempo, por orden del profesor o cuando terminan todos | Funciona |
| Código QR y hoja imprimible en PDF | Funciona |
| Hojas respondidas a mano: `/hojas`, foto de cada hoja, lectura del agente Lector, confirmación del profesor y guardado como un intento más | El camino está probado de punta a punta con un modelo simulado (`server/tests/test_hojas.py`). El Lector se probó con el modelo real sobre imágenes de la hoja de un juego publicado, marcadas y degradadas como fotos de celular: leyó bien las 9 respuestas en las dos, avisó de la pregunta con dos círculos marcados y rechazó una imagen que no era una hoja. El 12 de diciembre se probó por Telegram contra la nube: leyó el nombre y las 9 marcas de una de esas imágenes, el profesor confirmó y el alumno entró al tablero y al Excel. Falta la foto de una hoja impresa y respondida a lápiz |
| Tablero en vivo y paneles de Deska (`deska/tablero-del-profe`, `deska/plan-de-clases`) | El tablero funciona en el chat. Los dos paneles se cargaron y funcionaron dentro de Deska, y un agente de Deska agregó clases y leyó el plan con las acciones del panel |
| Bot de Telegram (`server/tizapp/bot`): pedido por texto, voz o foto, botones, bitácora, tablero en el chat, cierre y comandos | Probado de punta a punta con un modelo simulado y, el 12 de diciembre, en una conversación real con el bot desplegado: pedido por texto, bitácora, vista previa, aprobar, enlace y QR, tablero, `/hojas`, cierre con Excel y refuerzo. Con una nota de voz, el audio se transcribió bien y el juego se armó. Con la imagen de una página de libro (hecha por computador, no una foto de celular) el pedido se entendió y el juego se armó; en esa corrida el Validador devolvió cuatro preguntas y el Pedagogo las reescribió. Falta una foto real de un libro |
| Los ocho agentes (`server/tizapp/agents`): Orquestador, Pedagogo, Validador, Constructor, Probador, Analista, Refuerzo y Lector | El camino entre ellos está probado con un modelo simulado y las llamadas se comprobaron contra el SDK real con la red simulada. El Probador juega en un navegador de verdad. Con el modelo real corrieron en la nube el 12 de diciembre: una evaluación de 9 preguntas quedó lista en menos de un minuto, el Validador coincidió en las 9, el Lector leyó una hoja, el Analista agrupó los errores y el de Refuerzo armó un juego de 4 preguntas que un alumno jugó |
| Despliegue en AWS (`infra/`) | Desplegado; ver [docs/AWS.md](docs/AWS.md) para lo que se comprobó allí |

Qué significa "modelo simulado": las pruebas reemplazan al modelo por un guion que responde con el tipo pedido. Así se comprueba quién llama a quién, qué pasa cuando el Validador no está de acuerdo, qué ve el profesor y qué datos no salen nunca hacia el modelo. Que las preguntas que escribe el modelo real sean buenas se ve jugando, no en una prueba.

Para ver la parte del juego sin bot ni claves, tres comandos después de instalar (abajo):

```bash
python -m tizapp.dev publicar contrato/ejemplos/fracciones-granja.game.json
python -m tizapp.dev simular CODIGO      # cuatro alumnos de prueba responden
python -m tizapp.dev cerrar CODIGO       # notas, resumen y Excel en datos/reportes/
```

`publicar` imprime el enlace del juego, el de la vista previa, la hoja para imprimir, el código QR y el enlace del tablero. Con `--salon` el mismo juego se juega por equipos en una sola pantalla.

## Cómo correrlo en local

Hace falta Python 3.12 o posterior.

```bash
git clone https://github.com/CristianM17/tizapp.git
cd tizapp
pip install -e "server[dev,navegador]"
playwright install chromium            # para la hoja en PDF y las pruebas en navegador
python -m tizapp                       # juego y API en http://localhost:8080
```

En otra terminal, `python -m tizapp.dev publicar contrato/ejemplos/fracciones-granja.game.json` y abrir el enlace que imprime.

En local todo corre en un solo proceso: SQLite en vez de RDS, la carpeta `datos/` en vez de S3 y un hilo en vez de la cola. Así no pide ninguna clave. Para jugar desde un celular hace falta un túnel (`cloudflared` o `ngrok`) y poner esa dirección en `PUBLIC_BASE_URL`; el archivo `.env.example` lista las variables.

Para usar el bot en local se copia `.env.example` a `.env` y se completan dos valores: `TELEGRAM_BOT_TOKEN` (lo entrega BotFather al crear un bot) y `OPENAI_API_KEY`. Al arrancar, el servidor pregunta a Telegram por mensajes nuevos, sin webhook. Los audios necesitan Amazon Transcribe y solo funcionan en AWS; en local el bot pide el mismo pedido por escrito. El archivo `.env` no se sube al repositorio.

Pruebas:

```bash
cd server
python -m pytest                       # 60 pruebas; 10 abren un navegador de verdad
python ../contrato/verificar.py        # los juegos de ejemplo cumplen el contrato
```

Las pruebas de navegador juegan una partida completa en un celular simulado, atrapan una respuesta moviendo la mascota con el puntero, revientan un globo, cortan la conexión a la mitad, recorren el modo salón, generan el PDF y dejan que el Probador juegue con sus herramientas. Si no hay navegador instalado, se saltan solas. Ninguna prueba llama a Telegram ni al modelo: no hacen falta claves y no cuestan.

## Estructura del repositorio

```
tizapp/
  README.md
  contrato/          game.schema.json, juegos de ejemplo y verificador
  docs/
    ARQUITECTURA.md  componentes, flujos, agentes, datos y API
    AWS.md           recursos, despliegue, costo y apagado
    DEMO.md          guion del video y textos de la entrega
    DESKA.md         paneles de Deska
    DESPUES_DEL_EVENTO.md   lo que sigue: versiones, vigencia y edición de juegos
    diagramas/       los diagramas de la arquitectura como imágenes
  infra/             plantilla de CloudFormation, guion de despliegue y guion para poner las claves
  server/            API, juego servido, notas, Excel y tablero; pruebas en server/tests
    tizapp/agents/   los ocho agentes, sus tipos de salida y el flujo que los ordena
    tizapp/bot/      lo que el profesor escribe, toca y recibe en Telegram
  player/            juego del alumno, minijuegos y hoja imprimible, sin framework
  deska/             panel «Tablero del profe»
  Dockerfile         una imagen para las dos funciones de Lambda
  .env.example
  LICENSE
```

## Integración con Deska

Tizapp trae dos paneles para Deska:

- **Tablero del profe** (`deska/tablero-del-profe`): muestra en el lienzo el avance de la clase en vivo: quién juega, quién terminó y en qué tema se equivocan.
- **Plan de clases** (`deska/plan-de-clases`): la lista de clases que el profesor quiere evaluar. Los agentes de Deska la llenan y la leen con tres acciones (`agregar_clase`, `ver_plan`, `marcar_pedida`); el profesor copia cada pedido y lo envía al bot.

![Los dos paneles de Tizapp en el lienzo de Deska: el Tablero del profe con la clase en vivo y el Plan de clases con dos clases que agregó un agente](docs/capturas/deska-paneles.png)

La captura es de la aplicación de Deska: las dos clases del Plan las agregó un agente de Deska con la acción `agregar_clase`.

Para instalarlos: en Deska, **Marketplace**, **Yours**, **My panels**, **Create a panel**, **Build a panel**, **Load a folder**, y elegir la carpeta del panel. El paso a paso, las acciones y lo que se probó están en [docs/DESKA.md](docs/DESKA.md).

## Cómo responde a los criterios del Deskathon

| Criterio | Puntos | Cómo se cubre |
|---|---|---|
| Resultado de punta a punta | 30 | Del audio al juego publicado, jugado, calificado, reportado en Excel y reforzado |
| Los agentes hacen el trabajo | 25 | Ocho agentes con roles; uno resuelve a ciegas, otro juega en un navegador, otro agrupa errores y lanza nuevos juegos. Se ve en la bitácora |
| Para el consumidor | 20 | Un profesor que solo manda un audio; niños sin cuenta; modo salón y hoja imprimible para escuelas sin celulares |
| Originalidad | 15 | Circuito cerrado: crear, aplicar, entender a cada niño y reforzar |
| Video y descripción | 10 | Una sola historia en dos minutos: [docs/DEMO.md](docs/DEMO.md) |
| Extra: integrado a Deska | +10 | Panel "Tablero del profe" (la clase en vivo) y panel "Plan de clases", con acciones que usan los agentes de Deska |

## Privacidad y uso responsable

- De los niños solo se guarda un nombre o apodo y sus respuestas. Sin correo ni teléfono. El profesor puede borrar los datos de una sesión.
- El profesor es responsable de lo que publica: nada sale sin su aprobación.
- Las preguntas generadas por un modelo pueden tener errores. Por eso existen el Validador, el Probador y la revisión humana.
- La nota es una ayuda; la calificación final la decide el profesor.
- No se prometen mejoras de aprendizaje comprobadas. La evidencia sobre tutores de IA es mixta y el diseño mantiene al profesor en el centro.

## Equipo

**JFB DEVS**: Cristian Marín y Pedro Restrepo.

## Licencia

MIT. Ver [LICENSE](LICENSE).
