# Tizapp

**El profe lo pide con un audio. Un equipo de agentes arma el juego, lo revisa, lo prueba y, cuando los niños terminan, le entrega las notas y el refuerzo para quien lo necesita.**

Tizapp es un bot de Telegram para profesores y un juego web para sus alumnos. El profesor describe la clase con su voz, un texto o la foto de una página del libro. Los agentes hacen el resto: escriben las preguntas, las verifican, construyen el juego, lo juegan para probarlo y lo dejan listo para compartir con un código QR. Al cerrar, el profesor recibe en el mismo chat un Excel con las notas, qué le cuesta a cada niño y un juego de refuerzo ya armado para quienes lo necesitan.

Proyecto del equipo **JFB DEVS** para el [Deskathon 2026](https://deskathon.deska.dev/), temática "Agentes para todos".

> **Estado al 11 de diciembre de 2026:** diseño, contrato del juego y arquitectura terminados; el código se escribe durante el evento. Este README describe lo que se está construyendo y se actualiza con cada entrega. La sección [Qué funciona hoy](#qué-funciona-hoy) dice exactamente qué se puede ejecutar.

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
4. **Jugar.** Enlace y QR para los celulares, **modo salón** para jugar por equipos en una sola pantalla, o la **hoja imprimible** donde no hay internet.
5. **Entender.** Al cerrar llega un Excel con las notas listas para la planilla y una recomendación por alumno.
6. **Reforzar.** Un agente agrupa a los niños por el error que cometieron y propone un juego distinto para cada grupo. El profesor lo aprueba con un toque.

## Por qué no es otro generador de quizzes

Kahoot, Wordwall o MagicSchool ayudan a hacer la actividad. Ninguna de las herramientas revisadas cierra el circuito: crear, aplicar, entender a cada niño y reforzar.

| | Generadores de quizzes | Tizapp |
|---|---|---|
| Cómo se pide | Formulario o editor pregunta por pregunta | Un audio, un texto o una foto |
| Quién verifica las preguntas | El profesor, a mano | Un agente que las resuelve a ciegas y el profesor aprueba |
| Quién prueba que funcione | Nadie | Un agente que lo juega en un navegador |
| Qué recibe el profesor al final | Un puntaje | Excel con notas, análisis por tema y qué hacer con cada niño |
| Qué pasa con quien no aprendió | Nada | Juego de refuerzo hecho con sus errores reales |
| Si los niños no tienen celular | No sirve | Modo salón y hoja imprimible |

El análisis completo de alternativas está en [docs/CONTEXTO.md](docs/CONTEXTO.md).

## El equipo de agentes

| Agente | Qué decide y hace |
|---|---|
| **Orquestador** | Entiende el audio, el texto o la foto y arma el pedido. Solo pregunta si falta algo imprescindible |
| **Pedagogo** | Escribe objetivos, preguntas, pistas e ilustraciones según la edad |
| **Validador** | Resuelve cada pregunta sin ver la respuesta y marca las ambiguas o mal planteadas |
| **Constructor** | Arma el juego, lo valida contra el contrato y publica el borrador |
| **Probador** | Abre un navegador, juega el juego completo y reporta fallos con capturas |
| **Analista** | Tras el cierre, detecta patrones de error, agrupa alumnos y redacta las recomendaciones |
| **Refuerzo** | Convierte cada grupo de errores en un juego nuevo y lo manda a aprobación |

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
- Juego de aventura por niveles con ilustraciones, lectura en voz alta y respaldo ante mala conexión.
- Enlace y QR, sin cuenta para el alumno.
- Cierre de la sesión, notas y Excel en el mismo chat.
- Análisis por alumno y juego de refuerzo con aprobación.

**Segundo nivel**

- Pedido por foto del libro, la guía o el cuaderno.
- Modo salón: una pantalla, equipos y turnos.
- Hoja imprimible en PDF.
- Tablero en vivo en el chat y como panel dentro de Deska.

**Después del evento**

- Más mecánicas, formatos y categorías (el contrato ya las contempla).
- Tutor en vivo, versionado y vigencia de los juegos ([docs/DESPUES_DEL_EVENTO.md](docs/DESPUES_DEL_EVENTO.md)).
- WhatsApp, mensajes a las familias y dificultad adaptativa.

**Fuera de alcance:** cuentas de alumno, juegos en 3D y calificación oficial. Tizapp apoya la decisión del profesor; no la reemplaza.

## Arquitectura

```mermaid
flowchart TB
    profe["Profesor<br/>Telegram"] --> tg["Telegram Bot API"]
    ninos["Niños<br/>navegador"] --> url
    tg --> url["Function URL · HTTPS"]
    subgraph aws["AWS"]
        url --> web["Lambda web<br/>API, juego y webhook"]
        web --> cola["SQS"]
        cola --> agentes["Lambda agentes<br/>Claude y Playwright"]
        web --> rds[("RDS PostgreSQL")]
        agentes --> rds
        agentes --> s3[("S3")]
        agentes --> tr["Transcribe"]
    end
    agentes --> claude["API de Claude"]
    agentes --> tg
```

Una sola imagen de contenedor, desplegada como servicio web y como trabajador de agentes. La función web responde al instante y deja el trabajo largo en una cola; la de agentes lo ejecuta y le escribe al profesor.

| Capa | Tecnología |
|---|---|
| Servidor | Python 3.12, FastAPI |
| Bot del profesor | Telegram Bot API con python-telegram-bot |
| Agentes | SDK de Anthropic para Python, salida estructurada y uso de herramientas |
| Voz a texto | Amazon Transcribe |
| Probador y PDF | Playwright para Python |
| Juego del alumno | HTML, CSS y JavaScript sin framework; ilustraciones en SVG |
| Datos | PostgreSQL en RDS; SQLite en local |
| Reporte | openpyxl |
| QR | segno |
| Nube | AWS: Lambda, SQS, EventBridge, RDS, S3, Secrets Manager, ECR |

Detalle, flujos y modelo de datos: [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md). Despliegue paso a paso: [docs/AWS.md](docs/AWS.md).

## Qué funciona hoy

El contrato del juego y sus ejemplos se pueden verificar ya:

```bash
git clone https://github.com/CristianM17/tizapp.git
cd tizapp
pip install jsonschema
python contrato/verificar.py
```

Salida esperada:

```
OK     fracciones-granja.game.json: 3 niveles, 9 preguntas
OK     refuerzo-comparar.game.json: 1 niveles, 3 preguntas
```

`contrato/` define el `game.json` que producen los agentes y dibuja el juego. Es el acuerdo que permite construir las dos mitades en paralelo. Más en [contrato/README.md](contrato/README.md).

## Cómo correrlo en local

Esta sección describe el arranque previsto y se confirma cuando entre el servidor.

```bash
cp .env.example .env          # completar el token del bot y la clave de la API de Claude
pip install -e "server[dev]"
playwright install chromium
python -m tizapp              # bot en modo sondeo, API y juego en http://localhost:8080
```

En local todo corre en un solo proceso: SQLite en vez de RDS, una carpeta en vez de S3 y una tarea en segundo plano en vez de la cola. Para probar el juego en un celular hace falta un túnel (`cloudflared` o `ngrok`) y poner esa dirección en `PUBLIC_BASE_URL`.

## Estructura del repositorio

```
tizapp/
  README.md
  contrato/          game.schema.json, juegos de ejemplo y verificador
  docs/
    ARQUITECTURA.md  componentes, flujos, agentes, datos y API
    AWS.md           recursos, despliegue, costo y apagado
    PLAN.md          reparto, cronograma y regla de recorte
    DEMO.md          guion del video y textos de la entrega
    DESKA.md         panel de Deska
    CONTEXTO.md      el reto, las alternativas y las decisiones
    DESPUES_DEL_EVENTO.md
    diagramas/       los diagramas de la arquitectura como imágenes
  infra/             plantilla de CloudFormation
  server/            (por construir) API, bot, agentes y reportes
  player/            (por construir) juego del alumno
  deska/             (por construir) panel de Deska
  .env.example
  LICENSE
```

## Integración con Deska

Tizapp se integra a Deska como panel de la comunidad: **Tablero del profe**, que muestra dentro de Deska el avance de la clase en vivo. El plan, el manifiesto y los límites del entorno de paneles están en [docs/DESKA.md](docs/DESKA.md).

## Cómo responde a los criterios del Deskathon

| Criterio | Puntos | Cómo se cubre |
|---|---|---|
| Resultado de punta a punta | 30 | Del audio al juego publicado, jugado, calificado, reportado en Excel y reforzado |
| Los agentes hacen el trabajo | 25 | Siete agentes con roles; uno resuelve a ciegas, otro juega en un navegador, otro agrupa errores y lanza nuevos juegos. Se ve en la bitácora |
| Para el consumidor | 20 | Un profesor que solo manda un audio; niños sin cuenta; modo salón y hoja imprimible para escuelas sin celulares |
| Originalidad | 15 | Circuito cerrado: crear, aplicar, entender a cada niño y reforzar |
| Video y descripción | 10 | Una sola historia en dos minutos: [docs/DEMO.md](docs/DEMO.md) |
| Extra: integrado a Deska | +10 | Panel "Tablero del profe" |

## Privacidad y uso responsable

- De los niños solo se guarda un nombre o apodo y sus respuestas. Sin correo ni teléfono. El profesor puede borrar los datos de una sesión.
- El profesor es responsable de lo que publica: nada sale sin su aprobación.
- Las preguntas generadas por un modelo pueden tener errores. Por eso existen el Validador, el Probador y la revisión humana.
- La nota es una ayuda; la calificación final la decide el profesor.
- No se prometen mejoras de aprendizaje comprobadas. La evidencia sobre tutores de IA es mixta y el diseño mantiene al profesor en el centro.

## Equipo

**JFB DEVS**: Cristian Marín y Pedro Restrepo. Reparto y cronograma en [docs/PLAN.md](docs/PLAN.md).

## Licencia

MIT. Ver [LICENSE](LICENSE).
