# Arquitectura

Cómo está armado Tizapp: qué corre dónde, cómo se coordinan los agentes y qué contratos unen las piezas. Revisión del 11 de diciembre de 2026: se recorta el alcance a lo que cabe en el evento, se define el despliegue en AWS y se agregan el modo salón, la entrada por foto, la hoja imprimible y el tablero en vivo.

Las decisiones del equipo y en qué quedó cada una están en la [sección 14](#14-decisiones).

Los diagramas se dibujan aquí mismo en GitHub; también están como imágenes en [`docs/diagramas`](diagramas/).

## 1. Principios

1. **El profesor siempre aprueba.** Ningún juego ni refuerzo se publica sin su visto bueno.
2. **El modelo llena datos; el programa es fijo.** Los agentes producen un `game.json` validado y el juego lo dibuja con plantillas. No se genera código en caliente.
3. **Validar antes de mostrar.** Contrato, Validador que resuelve a ciegas y Probador que juega en un navegador, todo antes de pedir la aprobación.
4. **El servidor corrige.** Las respuestas correctas nunca llegan al navegador.
5. **Sin cuentas para el alumno.** Un código de sesión y un nombre o apodo.
6. **Los agentes trabajan a la vista.** Cada paso queda en una bitácora que el profesor ve en el chat mientras ocurre.
7. **Un flujo terminado vale más que cinco a medias.**

## 2. Vista general

```mermaid
flowchart LR
    profe["Profesor<br/>voz, texto o foto<br/>en Telegram"]
    subgraph tizapp["Tizapp"]
        bot["Bot de Telegram"]
        agentes["Equipo de agentes"]
        juego["Juego web"]
        datos[("Resultados")]
    end
    ninos["Niños<br/>celular o pantalla del salón"]

    profe -- "1. pide el juego" --> bot
    bot --> agentes
    agentes -- "2. vista previa y bitácora" --> bot
    bot -- "3. aprueba" --> agentes
    agentes -- "4. enlace, QR y hoja imprimible" --> profe
    profe -. "comparte" .-> ninos
    ninos -- "5. juegan" --> juego
    juego --> datos
    datos --> agentes
    agentes -- "6. Excel, recomendaciones<br/>y refuerzo propuesto" --> profe
```

| Pieza | Carpeta | Qué hace |
|---|---|---|
| Bot de Telegram | `server/tizapp/bot` | Recibe voz, texto y fotos; muestra la bitácora, la vista previa y los botones; entrega QR, hoja y Excel |
| Agentes | `server/tizapp/agents` | Instrucciones, herramientas y salida estructurada de cada rol; el flujo que los coordina |
| Contrato | `contrato/` y `server/tizapp/schema` | Definición del `game.json` y su validación |
| Juego del alumno | `player/` | Página estática que dibuja el juego a partir del JSON público |
| API de sesión | `server/tizapp/api` | Entrega el juego, recibe respuestas, corrige y cierra sesiones |
| Reportes | `server/tizapp/report` | Notas con código determinista y Excel |
| Paneles de Deska | `deska/` | Tablero del profesor dentro de Deska y Plan de clases, con acciones para los agentes de Deska ([DESKA.md](DESKA.md)) |
| Infraestructura | `infra/` | Plantilla de CloudFormation y guía de despliegue ([AWS.md](AWS.md)) |

## 3. Arquitectura en AWS

Todo corre en la cuenta personal de AWS del equipo, región `us-east-1`. Una sola imagen de contenedor se despliega dos veces: como servicio web y como trabajador de agentes.

![Arquitectura de Tizapp en AWS](diagramas/arquitectura-aws.png)

El mismo diagrama en Mermaid, para editarlo sin regenerar la imagen:

```mermaid
flowchart TB
    profe["Profesor<br/>Telegram"]
    ninos["Niños<br/>navegador"]
    panel["Panel de Deska"]
    tg["Telegram Bot API"]
    openai["API de OpenAI"]

    subgraph aws["AWS · us-east-1"]
        url["Function URL<br/>HTTPS público"]
        web["Lambda tizapp-web<br/>FastAPI, juego estático,<br/>webhook de Telegram"]
        reloj["EventBridge<br/>cada minuto"]
        cola["SQS tizapp-trabajos"]
        fallos["SQS tizapp-fallos"]
        agentes["Lambda tizapp-agentes<br/>agentes y Playwright<br/>hasta 15 min"]
        rds[("RDS PostgreSQL")]
        s3[("S3 privado<br/>juegos, medios,<br/>capturas, reportes")]
        transcribe["Amazon Transcribe"]
        subgraph soporte["Soporte de las dos funciones"]
            ecr["ECR<br/>una sola imagen"]
            secretos["Secrets Manager"]
            logs["CloudWatch Logs"]
        end
    end

    profe --> tg
    tg -- "webhook" --> url
    ninos --> url
    panel --> url
    url --> web
    web -- "encola el trabajo" --> cola
    reloj -- "revisa cierres" --> cola
    cola --> agentes
    cola -. "tras 2 intentos" .-> fallos
    web --> rds
    web --> s3
    agentes --> rds
    agentes --> s3
    agentes --> transcribe
    agentes --> openai
    agentes -- "bitácora, QR, Excel" --> tg
```

### Recursos

| Recurso | Configuración | Para qué |
|---|---|---|
| Lambda `tizapp-web` | Imagen de contenedor con Lambda Web Adapter, 2 GB, 90 s, Function URL pública | Sirve el juego, la API de sesión, el tablero y el webhook de Telegram. Responde rápido y deja lo lento en la cola |
| Lambda `tizapp-agentes` | La misma imagen, 3 GB, 900 s, disparada por SQS de a un mensaje | Corre a los agentes, transcribe, prueba el juego con Playwright, genera el Excel y el PDF, y escribe al profesor |
| SQS `tizapp-trabajos` | Visibilidad de 960 s, dos intentos, cola de fallos | Separa "recibir" de "trabajar": Telegram recibe su 200 al instante y el trabajo largo corre aparte |
| EventBridge | Una regla cada minuto que deja un mensaje `reloj` en la cola | Cierra las sesiones que llegaron a su hora límite |
| RDS PostgreSQL | `db.t4g.micro`, 20 GB, acceso público restringido por usuario y contraseña | Profesores, juegos, sesiones, respuestas y bitácora |
| S3 `tizapp-<cuenta>` | Privado, cifrado, sin acceso público | `juegos/`, `medios/` (audios y fotos del profesor), `capturas/` del Probador, `hojas/` y `reportes/` |
| Amazon Transcribe | Trabajo por lotes, `es-US`, audio OGG de Telegram | Voz a texto sin sumar otro proveedor ni otra clave |
| Secrets Manager | Un secreto `tizapp/app` | Token del bot, clave de la API de OpenAI, contraseña de la base y secreto del webhook |
| ECR | Repositorio `tizapp` | La imagen que usan las dos funciones |
| CloudWatch Logs | Retención de 14 días | Registros de las dos funciones |

### Por qué así

- **Lambda con Function URL y no App Runner.** App Runner no acepta cuentas nuevas desde el 30 de abril de 2026 y, además, le quita CPU al contenedor cuando no hay una petición en curso, lo que frena el trabajo en segundo plano. La Function URL da HTTPS público sin comprar dominio, que es lo que piden el webhook de Telegram y el QR.
- **Dos funciones con una sola imagen.** Lambda congela el proceso al responder, así que el trabajo de los agentes (minutos) no puede quedar "en segundo plano" dentro de la función web. La cola lo resuelve y de paso da reintentos. Con Lambda Web Adapter el evento de SQS llega a la aplicación como un `POST /events`: mismo código, mismo contenedor, dos formas de entrar.
- **Sin CloudFront por ahora.** La cuenta es nueva y aún no lo tiene habilitado. El juego estático pesa poco y lo sirve la misma función; S3 queda privado y todo sale por la API.
- **Sin Bedrock.** Los agentes llaman a la API de OpenAI con el SDK oficial.
- **RDS fuera de una VPC privada.** La función corre fuera de VPC para salir a internet sin NAT (Telegram y la API de OpenAI). La base queda pública con contraseña fuerte en Secrets Manager; es una decisión de evento, no de producción.

### Local y nube con el mismo código

| Pieza | En local (`TIZAPP_ENTORNO=local`) | En AWS |
|---|---|---|
| Base de datos | SQLite en `./datos/tizapp.db` | RDS PostgreSQL |
| Archivos | Carpeta `./datos/archivos` | S3 |
| Cola de trabajos | Tarea en segundo plano del mismo proceso | SQS y la función `tizapp-agentes` |
| Bot | Sondeo (polling) | Webhook en la Function URL |
| Enlace público para probar en un celular | Túnel (`cloudflared` o `ngrok`) | La Function URL |

Cada pieza está detrás de una interfaz pequeña (`Almacen`, `Cola`, `Transcriptor`) y se elige por variables de entorno. Así los dos frentes trabajan sin depender del despliegue.

### Costo estimado

Estimado, sin medir: menos de 5 dólares de AWS durante la semana del evento (RDS pequeña, Lambda y SQS dentro de la capa gratuita, Transcribe a 0,024 dólares por minuto de audio). El gasto que importa es el de los modelos: ver [sección 5.4](#54-modelos-y-costo).

Los pasos de despliegue, verificación y apagado están en [AWS.md](AWS.md).

## 4. Flujos

### 4.1 Del pedido al juego publicado

```mermaid
sequenceDiagram
    autonumber
    actor P as Profesor
    participant T as Telegram
    participant W as tizapp-web
    participant Q as Cola
    participant A as tizapp-agentes
    participant C as API de OpenAI
    participant D as Base y S3

    P->>T: Audio, texto o foto
    T->>W: Webhook
    W->>D: Guarda la solicitud
    W->>Q: Trabajo crear_juego
    W-->>T: 200 inmediato
    Q->>A: Entrega el trabajo
    A->>T: "Estoy armando tu juego" (bitácora en vivo)
    opt Si llegó un audio
        A->>D: Sube el audio y lo transcribe
    end
    A->>C: Orquestador interpreta el pedido
    A->>C: Pedagogo escribe preguntas y pistas
    A->>C: Validador resuelve sin ver las respuestas
    alt No coinciden
        A->>C: Pedagogo corrige (máximo 2 veces)
    end
    A->>A: Constructor arma game.json y lo valida
    A->>D: Guarda el borrador
    A->>A: Probador lo juega en un navegador
    A->>T: Vista previa, advertencias y botones
    P->>T: Aprobar
    T->>W: Webhook
    W->>D: Publica y crea la sesión
    W->>T: Enlace, QR y hoja imprimible
```

El profesor ve una sola burbuja que se va actualizando: cada agente deja una línea cuando termina ("Validador: la pregunta 7 tenía dos respuestas válidas; la reescribí"). Esa bitácora sale de la tabla `ejecuciones_agentes`.

Si el pedido no trae un dato imprescindible (la edad o el tema), el Orquestador pregunta con botones en lugar de suponer. Todo lo demás lo decide solo y lo cuenta en el resumen.

Si el trabajo falla a la mitad, SQS lo vuelve a entregar y el flujo continúa desde el último paso guardado; no repite los agentes que ya terminaron.

### 4.2 Estados del juego

```mermaid
stateDiagram-v2
    [*] --> en_construccion: llega el pedido
    en_construccion --> en_revision: Validador y Probador terminaron
    en_construccion --> fallido: dos intentos sin lograrlo
    en_revision --> en_construccion: el profesor pide un cambio
    en_revision --> descartado: el profesor lo descarta
    en_revision --> publicado: el profesor aprueba
    publicado --> cerrado: cierre manual, hora límite o terminaron todos
    cerrado --> [*]
    fallido --> [*]
    descartado --> [*]
```

Solo un juego `publicado` acepta alumnos. La vista previa usa un token aparte y no registra resultados. El versionado y la vigencia de los juegos quedaron diseñados para después del evento: [DESPUES_DEL_EVENTO.md](DESPUES_DEL_EVENTO.md).

### 4.3 Juego, cierre, reporte y refuerzo

```mermaid
sequenceDiagram
    autonumber
    actor N as Niños
    actor P as Profesor
    participant J as Juego web
    participant W as tizapp-web
    participant A as tizapp-agentes
    participant C as API de OpenAI
    participant T as Telegram

    N->>J: Abren el enlace o el QR
    J->>W: Nombre o apodo
    loop Cada pregunta
        J->>W: Respuesta
        W-->>J: Acierto o error (según la categoría)
    end
    J->>W: Lote final con todas las respuestas
    W->>T: Tablero en vivo "7 de 12 terminaron"
    P->>T: Cerrar (o vence la hora límite)
    W->>A: Trabajo cerrar_sesion
    A->>A: Notas con código determinista
    A->>C: Analista agrupa errores y recomienda
    A->>T: Excel y resumen
    A->>C: Refuerzo arma un juego por grupo
    A->>T: "Propongo un refuerzo para Sofía y Mateo"
    P->>T: Aprobar refuerzo
    A->>T: Enlace y QR del refuerzo
```

El juego de refuerzo pasa por el mismo camino que cualquier juego: Pedagogo, Validador, Constructor y Probador. Lo único que cambia es la entrada: en vez del pedido del profesor recibe los errores reales del grupo.

### 4.4 Reglas de sesión

- El navegador guarda cada respuesta en `localStorage` y la envía cuando hay red. Al terminar manda el lote completo; el envío es idempotente por intento y pregunta.
- Si un alumno repite el mismo nombre y no había terminado, continúa. Si ya había terminado, se crea otro intento y la nota usa el mejor.
- Una sesión cerrada rechaza respuestas nuevas. Quien empezó y no terminó aparece como "sin terminar" con lo que alcanzó a responder.
- La sesión se cierra por cualquiera de tres caminos: el profesor toca Cerrar, vence la hora límite o terminaron todos los alumnos esperados.

## 5. Agentes

### 5.1 Quién hace qué

| Agente | Recibe | Decide y hace | Entrega |
|---|---|---|---|
| Orquestador | El mensaje del profesor: texto, transcripción o foto | Qué tema, edad, categoría, modo y duración pidió; si falta algo imprescindible, pregunta | Solicitud normalizada |
| Pedagogo | La solicitud, o los errores de un grupo si es refuerzo | Objetivos, preguntas, opciones, pistas e ilustraciones adecuadas a la edad | Preguntas con respuesta |
| Validador | Las preguntas sin la respuesta marcada | Resuelve cada una por su cuenta; compara; marca las ambiguas o mal planteadas | Coincidencias y dudas |
| Constructor | Preguntas validadas | Reparte en niveles, elige el minijuego de cada nivel (atrapar, globos o botones), la mascota y el escenario, arma el `game.json`, lo valida contra el contrato y publica el borrador | Juego en borrador |
| Probador | El enlace de vista previa | Abre un navegador, juega el juego completo intentando ganar y perder, toma capturas | Informe de fallos |
| Analista | Las respuestas de la sesión y las notas ya calculadas | Detecta patrones de error, agrupa alumnos, redacta la recomendación para cada uno y el resumen | Análisis y texto del reporte |
| Refuerzo | El análisis | Define un objetivo de refuerzo por grupo y lanza de nuevo el flujo de creación | Borradores de refuerzo |
| Lector | La foto de una hoja respondida a mano y las preguntas del juego, sin la clave | Lee el nombre y qué círculo marcó el niño en cada pregunta; lo que no distingue lo marca como dudoso | Una lectura que el profesor confirma o corrige |

Dos tareas son código y no agentes, a propósito: el cálculo de notas y la construcción del Excel. Un número que el profesor va a pasar a su planilla no puede depender de un modelo.

Frente a la propuesta inicial, el Diseñador y el Artista se integran en el Constructor (los minijuegos son plantillas ya hechas que él elige por nivel, y las ilustraciones se describen con datos), el Reportero pasa a ser una herramienta del Analista y el Tutor en vivo sigue para después: las pistas van precalculadas en el JSON.

### 5.2 Coordinación

```mermaid
flowchart TD
    pedido["Pedido del profesor<br/>voz, texto o foto"] --> orq["Orquestador"]
    orq -- "falta la edad o el tema" --> pregunta["Pregunta con botones"]
    pregunta --> orq
    orq --> ped["Pedagogo"]
    ped --> val["Validador<br/>resuelve a ciegas"]
    val -- "no coincide<br/>(máximo 2 veces)" --> ped
    val -- "coincide o queda marcada" --> con["Constructor"]
    con --> contrato{"¿Cumple el<br/>contrato?"}
    contrato -- "no" --> con
    contrato -- "sí" --> pro["Probador<br/>juega en un navegador"]
    pro -- "objeta una pregunta<br/>(una vez)" --> ped
    pro -- "sin fallos" --> revision["Vista previa al profesor"]
    revision -- "pide un cambio" --> ped
    revision -- "aprueba" --> publicado["Publicado: enlace, QR y hoja"]
    publicado --> cierre["Cierre de la sesión"]
    cierre --> notas["Notas<br/>(código)"]
    notas --> ana["Analista"]
    ana --> excel["Excel y resumen<br/>(código)"]
    ana --> ref["Refuerzo"]
    ref -- "un juego por grupo" --> ped
```

Reglas del flujo:

- El orden lo lleva el código; cada agente decide dentro de su paso. Si un agente falla la validación, se le devuelve el error y reintenta, máximo dos veces. Si persiste, el profesor recibe un aviso claro en lugar de un juego dudoso.
- El Validador no ve la respuesta del Pedagogo. Resolver a ciegas y comparar evita que confirme lo que le dijeron.
- El Probador es el único que maneja herramientas en ciclo (mirar la pantalla, tocar, escribir, informar). Tiene tope de pasos y de tiempo; si no logra terminar, o no hay modelo, un recorrido fijo en el mismo navegador comprueba que el juego se pueda jugar hasta el final. Si objeta una pregunta, vuelve al Pedagogo una sola vez.
- Cada paso deja su resultado en el almacén (`solicitudes/<id>/<paso>.json`). Si el trabajo se corta y la cola lo vuelve a entregar, continúa desde el último paso guardado en lugar de repetir llamadas al modelo.
- Al Analista no le llegan los nombres de los niños: van como "Alumno 1", "Alumno 2" y el código los vuelve a poner en el reporte.
- Cada ejecución guarda entrada, salida, duración y resultado en `ejecuciones_agentes`. De ahí salen la bitácora del chat y el material para el video.

### 5.3 Notas para quien programe los agentes

Los agentes usan el SDK oficial de OpenAI para Python (`server/tizapp/agents/modelo.py` es la única puerta al modelo). Tres cosas que evitan errores:

- **Salida estructurada con `client.chat.completions.parse(...)`** y un modelo de pydantic en `response_format`. La respuesta llega validada en `message.parsed`. Los tipos están en `server/tizapp/agents/esquemas.py`, con todos los campos obligatorios (los opcionales son `null`) y sin límites numéricos, que es lo que exige el modo estricto; los límites del contrato los aplica el Constructor en código.
- **La profundidad se gradúa con `reasoning_effort`** (`low`, `medium`, `high`); no se envía `temperature`.
- **Antes de leer el contenido, revisar `refusal` y `finish_reason`.** Si hay rechazo o el motivo es `length`, el paso se trata como fallido y entra al reintento.

La foto del libro se envía como `image_url` con la imagen en base64 junto al texto; no hace falta otro servicio de lectura. El Probador usa un ciclo de herramientas propio (`modelo.correr_agente`): llamadas a funciones con tope de pasos, que termina cuando el Probador informa.

### 5.4 Modelos y costo

Decisión del equipo: OpenAI. Por defecto `gpt-5.5` en todos los agentes, con el identificador en la variable `TIZAPP_MODELO` para cambiarlo sin tocar código (la cuenta del equipo también ve `gpt-5.4-mini` y la familia `gpt-6.x`). En la primera corrida real un juego de 9 preguntas tardó unos 80 segundos entre Orquestador, Pedagogo, Validador y Constructor, con unos 4.600 tokens de salida solo en el Pedagogo. El costo por juego se mide con los tokens guardados y con eso el equipo fija el tope de gasto.

Cada llamada guarda sus tokens (`usage.prompt_tokens` y `usage.completion_tokens`) en `ejecuciones_agentes`, así el costo por juego se consulta con una suma.

## 6. Contrato del juego

`game.json` es lo que une a los dos frentes. Está definido en [`contrato/game.schema.json`](../contrato/game.schema.json), con dos juegos de ejemplo y un verificador:

```bash
pip install jsonschema
python contrato/verificar.py
```

| Archivo | Quién lo usa |
|---|---|
| `*.game.json` | Lo producen los agentes; es el juego completo, con respuestas |
| `*.public.json` | Lo recibe el navegador: sin `correcta`, `peso` ni retroalimentaciones; en evaluación tampoco lleva pistas |
| `*.key.json` | Solo el servidor: respuesta, peso y retroalimentación por pregunta |

Lo que construye la versión del evento, dentro de lo que el contrato permite:

| Campo | Versión del evento | Definido para después |
|---|---|---|
| `categoria` | `evaluacion`, `refuerzo` | `aprendizaje`, `quiz` |
| `formato` | `mixto` | `texto`, `grafico` |
| `mecanica` | `aventura_por_niveles` | `carrera_respuestas` |
| `modo` | `individual`, `salon` | |
| `tipo` de pregunta | `opcion_multiple`, `verdadero_falso` | arrastrar y emparejar |

Comportamiento por categoría:

| | Evaluación | Refuerzo |
|---|---|---|
| Pistas | No | Sí, de la más general a la más concreta |
| Explicación antes del nivel | No | Sí |
| Acierto o error en pantalla | Al final | En cada pregunta |
| Nota guardada | Sí | Sí, para comparar con la evaluación |
| Tiempo límite | Global | No |

## 7. Juego del alumno

Página estática (HTML, CSS y JavaScript sin framework) que la función web sirve en `/g/{codigo}`. Carga el JSON público y lo dibuja.

- **Mecánica.** Aventura por niveles: la mascota avanza por un camino del escenario; cada respuesta la mueve; el último nivel es el reto final.
- **Minijuegos.** Cada nivel declara cómo se responde (`minijuego`): `atrapar` (las opciones caen y el niño mueve la mascota para recibir la correcta), `globos` (suben flotando y se toca el correcto) o `botones`. Son plantillas en `player/minijuegos.js`; el Constructor elige cuál y el código comprueba que las opciones quepan. Las opciones siguen siendo botones del documento, solo que se mueven: por eso el teclado, un lector de pantalla y el Probador las eligen igual, y lo que viaja al servidor es el mismo número de opción. En una evaluación lo atrapado se confirma antes de darlo por respondido, y nada se atrapa hasta que el niño mueve la mascota.
- **Ilustraciones con datos.** El agente no adjunta imágenes: describe el dibujo (`fraccion`, `conjunto`, `recta`) y el juego lo pinta en SVG. Así la ilustración siempre coincide con la pregunta y no hay archivos que descargar. Mascotas y escenarios sí son un banco pequeño de SVG en `player/assets`.
- **Lectura en voz alta.** Con la voz del propio navegador (`speechSynthesis`); no cuesta ni viaja al servidor.
- **Mala conexión.** Las respuestas se guardan en el teléfono y se envían cuando vuelve la red.
- **Modo salón.** Para escuelas donde los niños no tienen celular: una sola pantalla (el teléfono del profesor, un portátil o un televisor), el salón se divide en equipos y el juego reparte los turnos. El reporte sale por equipo.
- **Hoja imprimible.** La misma actividad en una página lista para imprimir o fotocopiar, con espacio para el nombre. El servidor la genera como PDF con el navegador que ya usa el Probador. La clave de respuestas va aparte y solo al profesor.
- **Hojas respondidas.** Con `/hojas` el profesor manda la foto de cada hoja. El Lector dice qué hay en el papel y el bot se lo muestra al profesor con los aciertos ya contados: «Ana Pérez: 1-B, 2-A… ¿La guardo así?». Nada se guarda sin ese toque. Si una marca o el nombre no se leen, el profesor los escribe («4 C», «nombre Ana Pérez») y el bot aplica la corrección sin volver a llamar al modelo. Al guardar, la hoja entra por `servicios/sesiones.py` igual que un niño que jugó en el celular: cuenta en el tablero, en las notas, en el Excel y en el refuerzo. Solo se pueden sumar hojas mientras el juego está abierto, y cada lectura queda en la bitácora de agentes.

Meta de peso: menos de 200 KB en total para que abra en un celular de gama baja con datos móviles.

## 8. Notas y reporte

### Cálculo

- Porcentaje = suma de pesos de las respuestas correctas / suma de pesos de las preguntas.
- Nota = mínimo + porcentaje × (máximo − mínimo), redondeada a un decimal. Por defecto de 0,0 a 5,0, con aprobación en 3,0. El profesor puede cambiar la escala.
- Estados: `aprobado`, `en_riesgo` (nota entre el 80 % y el 100 % de la nota de aprobación; con la escala por defecto, de 2,4 a 2,9), `no_aprobado`, `sin_terminar`.
- La nota es una ayuda. El profesor decide la calificación final.

### Excel

Generado con openpyxl y enviado como documento al mismo chat donde se pidió el juego, con el nombre `Reporte_<tema>_<fecha>.xlsx`.

| Hoja | Contenido |
|---|---|
| Resumen | Título, tema, categoría, fecha, participantes, cuántos terminaron, promedio, máxima, mínima, porcentaje de aprobación, tiempo promedio |
| Notas | Una fila por alumno o equipo: aciertos, errores, porcentaje, nota, estado, tiempo |
| Detalle | Una fila por alumno y pregunta: subtema, respuesta dada, si fue correcta, tiempo, pistas usadas |
| Análisis por tema | Acierto por subtema; preguntas más falladas y la opción equivocada más elegida |
| Recomendaciones | Por alumno o grupo: qué le cuesta, causa probable, qué hacer en clase y el refuerzo propuesto |

Encabezados con color, formato condicional en las notas por debajo de la aprobación, fórmulas de promedio para que el profesor pueda editar y recalcular, y hojas sin celdas combinadas para poder filtrar.

Junto al archivo llega un resumen corto en texto: promedio, cuántos aprobaron, el subtema más débil y los alumnos en riesgo.

## 9. Modelo de datos

```mermaid
erDiagram
    PROFESORES ||--o{ SOLICITUDES : hace
    PROFESORES ||--o{ JUEGOS : tiene
    SOLICITUDES ||--o| JUEGOS : produce
    SOLICITUDES ||--o{ EJECUCIONES_AGENTES : registra
    JUEGOS ||--o{ SESIONES : abre
    SESIONES ||--o{ PARTICIPANTES : recibe
    PARTICIPANTES ||--o{ INTENTOS : juega
    INTENTOS ||--o{ RESPUESTAS : contiene
    SESIONES ||--o| REPORTES : genera
    SESIONES ||--o{ REFUERZOS : origina
    REFUERZOS }o--|| JUEGOS : apunta

    PROFESORES {
        int id PK
        bigint telegram_user_id
        bigint telegram_chat_id
        string nombre
    }
    SOLICITUDES {
        int id PK
        int profesor_id FK
        string origen
        string texto
        string ruta_medio
        string estado
        string paso_actual
    }
    JUEGOS {
        int id PK
        int profesor_id FK
        int solicitud_id FK
        string titulo
        string categoria
        string modo
        string estado
        string ruta_s3
        string token_vista_previa
    }
    SESIONES {
        int id PK
        int juego_id FK
        string codigo
        string token_tablero
        string estado
        datetime cierra_en
        int esperados
        string cerrada_por
    }
    PARTICIPANTES {
        int id PK
        int sesion_id FK
        string nombre
        string tipo
    }
    INTENTOS {
        int id PK
        int participante_id FK
        datetime inicio
        datetime fin
        bool completo
    }
    RESPUESTAS {
        int id PK
        int intento_id FK
        string pregunta_id
        string subtema
        int respuesta
        bool correcta
        int tiempo_ms
        int pistas
    }
    REPORTES {
        int id PK
        int sesion_id FK
        string ruta_s3
        datetime enviado_en
    }
    REFUERZOS {
        int id PK
        int sesion_id FK
        int juego_id FK
        string grupo
        string estado
    }
    EJECUCIONES_AGENTES {
        int id PK
        int solicitud_id FK
        string agente
        string resumen
        bool ok
        int duracion_ms
        int tokens_entrada
        int tokens_salida
    }
```

`participantes.tipo` es `alumno` o `equipo` (modo salón). No se guarda correo, teléfono ni ningún otro dato de los niños. El profesor puede borrar los datos de una sesión con `/borrar`.

## 10. API del servidor

| Método y ruta | Quién | Qué hace |
|---|---|---|
| `POST /telegram/webhook` | Telegram | Recibe mensajes y botones. Valida el encabezado secreto, guarda, encola y responde 200 |
| `POST /events` | SQS, por Lambda Web Adapter | Entrada de la función `tizapp-agentes`: ejecuta el trabajo de la cola |
| `GET /g/{codigo}` | Alumno | Página del juego |
| `GET /api/sesion/{codigo}/juego` | Alumno | JSON público del juego; 410 si la sesión está cerrada |
| `POST /api/sesion/{codigo}/participante` | Alumno | Registra nombre, apodo o equipos; devuelve el intento |
| `POST /api/sesion/{codigo}/respuesta` | Alumno | Guarda una respuesta y devuelve acierto y retroalimentación si la categoría lo permite |
| `POST /api/sesion/{codigo}/lote` | Alumno | Recibe las respuestas guardadas en el teléfono y marca el intento como completo |
| `GET /vista/{token}` | Profesor y Probador | Vista previa; no registra resultados |
| `GET /api/vista/{token}/juego` y `POST /api/vista/{token}/respuesta` | Vista previa | El juego y la corrección de cada respuesta, sin guardar nada |
| `GET /hoja/{codigo}` y `GET /hoja/{codigo}.pdf` | Profesor | Hoja imprimible: la página y su PDF |
| `GET /qr/{codigo}.png` | Profesor | Código QR con el enlace del juego |
| `GET /` | Alumno | Página para escribir el código a mano |
| `GET /api/tablero/{token}` | Bot y panel de Deska | Avance de la sesión: quién terminó y cuánto falta. Solo lectura |
| `GET /healthz` | Lambda Web Adapter | Comprobación de arranque |

Los códigos de sesión y los tokens son aleatorios y no adivinables. El tablero usa un token distinto del código que ven los niños.

## 11. Telegram

| Interacción | Qué pasa |
|---|---|
| Mensaje de voz, texto o foto | Crea una solicitud de juego |
| Botones de edad, tema o modo | Solo aparecen si el pedido no trae el dato |
| Burbuja de bitácora | Se actualiza con lo que hace cada agente |
| `Aprobar` · `Cambiar algo` · `Descartar` | Tras la vista previa. "Cambiar algo" recibe una instrucción libre ("hazla más fácil", "quita la 4") |
| Tablero en vivo | Una burbuja que se actualiza: quién va, quién terminó |
| `Cerrar` o `/cerrar` | Cierra la sesión y dispara el reporte |
| `Aprobar refuerzo` | Publica el juego de refuerzo propuesto |
| `/hojas` y fotos | Lee cada hoja respondida a mano y pide confirmación: `Guardar` · `Corregir` · `Descartar`. `/listo` termina la tanda |
| `/reporte` | Reenvía el Excel |
| `/tablero` | Entrega el código para el panel de Deska |
| `/borrar` | Borra los datos de los alumnos de una sesión |

## 12. Seguridad y privacidad

- Secretos solo en Secrets Manager y, en local, en un `.env` que no se sube. El repositorio trae `.env.example`.
- El webhook valida el encabezado `X-Telegram-Bot-Api-Secret-Token`.
- Para la demostración el bot atiende a una lista de profesores permitidos.
- Datos de menores: solo un nombre o apodo y sus respuestas. El profesor los puede borrar. En la demostración y el video se usan nombres ficticios.
- La foto del libro se usa para entender el tema y escribir preguntas propias; no se reproduce la página.
- Lo que genera un modelo puede tener errores: por eso existen el Validador, el Probador y la aprobación del profesor.
- No se prometen mejoras de aprendizaje comprobadas. El diseño mantiene al profesor en el centro.

## 13. Pruebas

| Nivel | Qué se prueba | Cómo |
|---|---|---|
| Contrato | Juegos válidos e inválidos | `python contrato/verificar.py` y casos negativos |
| Notas | Cálculo, estados y escala | Pruebas unitarias con casos límite |
| Excel | Hojas y columnas esperadas | Generar y reabrir con openpyxl |
| Agentes | La salida cumple el contrato y las preguntas son correctas | Cinco pedidos fijos de temas y edades distintos, con revisión humana |
| Hojas | De la foto a la respuesta guardada, con dudas, correcciones y descartes | `server/tests/test_hojas.py`, con un modelo simulado |
| Juego | Corre en un celular de gama baja | Teléfono real y red limitada |
| Extremo a extremo | Del audio al Excel y al refuerzo | El recorrido completo, del pedido al refuerzo, dos veces seguidas contra el producto desplegado |

## 14. Decisiones

| # | Decisión | Estado |
|---|---|---|
| 1 | Python con FastAPI y AWS | Resuelta por el equipo el 10 de diciembre |
| 2 | Solo español | Resuelta |
| 3 | El servidor corrige siempre; el navegador guarda y reenvía | Resuelta |
| 4 | Cuenta el mejor intento | Resuelta |
| 5 | Pistas precalculadas; tutor en vivo para después | Resuelta |
| 6 | Licencia MIT | Resuelta |
| 7 | Cuenta personal de AWS, `us-east-1`, Lambda con Function URL, SQS, RDS y S3 | Resuelta el 11 de diciembre |
| 8 | Recorte de alcance: opción múltiple y verdadero o falso, evaluación y refuerzo | Construido; después se sumaron los minijuegos de atrapar y de globos |
| 9 | El refuerzo sube a imprescindible; versionado, vigencia y edición por comandos bajan a después del evento | Construido el refuerzo; lo demás está en [DESPUES_DEL_EVENTO.md](DESPUES_DEL_EVENTO.md) |
| 10 | Siete agentes; notas y Excel como código | Construido; después se sumó el Lector, el octavo |
| 11 | Ilustraciones descritas con datos y dibujadas en SVG, en lugar de un banco de imágenes por pregunta | Construido |
| 12 | Modo salón, entrada por foto, hoja imprimible y tablero en vivo | Construido |
| 13 | Voz con Amazon Transcribe; Whisper como alternativa detrás de la misma interfaz | Construido con Amazon Transcribe |
| 14 | OpenAI, `gpt-5.5` configurable por variable; tope de gasto tras medir el primer día | Decidido el 11 de diciembre: el equipo usa OpenAI |
| 15 | Paneles de Deska: "Tablero del profe" y "Plan de clases" | Construidos y comprobados dentro de Deska, ver [DESKA.md](DESKA.md) |
| 16 | Reparto en dos frentes: del pedido al juego aprobado, y del niño al reporte | Así se trabajó |
