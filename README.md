# Tizapp

Un profesor describe por voz o texto lo que quiere ensenar. Un equipo de agentes de IA crea el juego, el profesor lo revisa y lo aprueba, los ninos juegan desde un enlace o QR sin crear cuenta, y al terminar el profesor recibe en el mismo chat un reporte en Excel con las notas y recomendaciones de como ayudar a cada alumno.

Proyecto para el Deskathon "Agentes para todos" (Guadalajara y en linea, 10 al 12 de diciembre de 2026).

Documentos del proyecto:
- [docs/CONTEXTO.md](docs/CONTEXTO.md): por que existe el proyecto, el reto, decisiones tomadas y estado del arte.
- [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md): componentes, agentes, modelo de datos, contratos y plan de construccion.

Estado: propuesta pendiente de aval del equipo. No hay codigo todavia.

---

## 1. Problema

Los profesores, sobre todo en zonas rurales y con poco tiempo, no tienen forma facil de:
1. Crear actividades interactivas adaptadas a su tema y a la edad de sus alumnos.
2. Saber, despues de aplicarlas, que aprendio cada nino y en que se equivoca.
3. Convertir esa informacion en una accion concreta para ayudar a cada uno.

Las herramientas actuales (Kahoot, Wayground, Blooket, Gimkit, Wordwall, MagicSchool y otras) resuelven la creacion de un quiz o el ahorro de planeacion, pero ninguna cierra el circuito completo: crear, aplicar, entender a cada nino y reforzar.

## 2. Solucion

Un bot de Telegram (control remoto del profesor) y un juego web liviano (lo que usan los ninos), conectados por un equipo de agentes.

Flujo completo:

1. El profesor escribe o manda un audio: "Manana ensenio fracciones a ninios de 9 anios, quiero una evaluacion, juego grafico".
2. Los agentes disenan, validan, construyen y prueban el juego.
3. El bot envia al profesor una vista previa y un resumen de las preguntas. El profesor revisa, edita si quiere y presiona Aprobar. Sin aprobacion el juego no se publica.
4. Al aprobar, el bot responde con el enlace y un QR para compartir con los ninos.
5. Cada nino abre el enlace, escribe su nombre o apodo (si aplica) y juega.
6. Cuando el juego termina (el profesor lo cierra, vence la hora limite o todos los alumnos esperados terminaron), el bot envia al mismo chat un archivo Excel con las notas y el analisis.
7. El juego vive por el tiempo que el profesor elija (por defecto 7 dias). El profesor puede bajarlo, extender su vigencia o editarlo; cada juego se guarda en S3 como un paquete inmutable, y editar crea una version nueva sin tocar la que ya se sirvio.
8. El agente de refuerzo propone un juego de refuerzo para los alumnos o grupos con dificultades. El profesor lo aprueba con un toque y se publica.

## 3. Funcionalidades

### 3.1 Creacion del juego (profesor)

- Entrada por voz o texto en Telegram.
- Categoria del juego, elegida por el profesor o inferida por el agente:

| Categoria | Para que sirve | Comportamiento |
|---|---|---|
| Aprendizaje | Introducir un tema | Explicaciones breves entre niveles, pistas libres, sin nota |
| Quiz | Practica rapida | Carrera de respuestas, puntaje, ranking opcional |
| Refuerzo | Cerrar brechas | Contenido basado en los errores reales de cada alumno |
| Evaluacion | Medir lo aprendido | Sin pistas, tiempo definido, nota guardada |

- Formato visual, elegido por el profesor:

| Formato | Descripcion |
|---|---|
| Texto | Preguntas y opciones en texto. Liviano, ideal para celulares muy basicos |
| Grafico | Escenas, personajes e imagenes; el texto se reduce al minimo; pensado para ninos que leen poco |
| Mixto | Combina ambos: escena grafica con enunciados en texto |

- Control de calidad: el juego nunca sale sin la aprobacion del profesor (el check). Antes de pedirla, el agente Validador resuelve cada pregunta por su cuenta y marca las dudosas, y el agente Probador juega el juego completo para detectar fallos.

### 3.2 Juego (alumno)

- Se abre desde el enlace o QR, sin instalar nada y sin cuenta.
- Pide nombre o apodo cuando la categoria es evaluacion (opcional en las demas, segun lo defina el profesor).
- Liviano: corre en celulares de gama baja.
- Lectura en voz alta de cada pregunta (opcional) para ninos que leen poco.
- Tutor en el juego: da pistas progresivas sin entregar la respuesta (excepto en evaluacion, donde no hay pistas).

### 3.3 Reporte para el profesor

Al cerrar el juego, el bot envia al mismo chat un archivo `.xlsx` con las hojas:

| Hoja | Contenido |
|---|---|
| Resumen | Titulo, categoria, formato, tema, fecha, alumnos que participaron, promedio, nota maxima y minima, porcentaje de aprobacion, tiempo promedio |
| Notas | Una fila por alumno: nombre, aciertos, errores, porcentaje, nota en la escala configurada, estado (aprobado, en riesgo, sin terminar), tiempo |
| Detalle por pregunta | Una fila por alumno y pregunta: respuesta dada, correcta o no, tiempo, pistas usadas |
| Analisis por tema | Porcentaje de acierto por subtema y por pregunta, y las preguntas con mas errores |
| Recomendaciones | Para cada alumno o grupo: que le cuesta, causa probable y accion sugerida para el profesor |

Ademas del archivo, el bot manda un resumen corto en texto (y en audio si el profesor lo pide).

Escala de nota: configurable por el profesor; por defecto de 0.0 a 5.0, con aprobacion en 3.0. La evaluacion de los alumnos es de apoyo al profesor, que decide la calificacion final.

### 3.4 Refuerzo automatico

El Analista agrupa a los alumnos por el mismo error. El agente de refuerzo genera un juego distinto para cada grupo y lo envia al profesor para su aprobacion. Tras el refuerzo se puede reevaluar y comparar.

## 4. Equipo de agentes

| Agente | Responsabilidad |
|---|---|
| Orquestador | Interpreta el mensaje, infiere categoria, edad, tema y formato; pide aclaracion solo si falta algo critico |
| Pedagogo | Objetivos de aprendizaje, preguntas, respuestas y retroalimentacion segun la edad |
| Validador | Resuelve cada pregunta de forma independiente y descarta o marca las que no coinciden o son ambiguas |
| Disenador de juego | Elige la mecanica y el flujo segun categoria y formato |
| Artista | Personajes, fondos e imagenes segun el formato |
| Constructor | Genera el juego a partir de plantillas y publica enlace y QR |
| Probador | Juega el juego en un navegador automatizado y corrige errores antes de la revision del profesor |
| Tutor en el juego | Pistas progresivas sin dar la respuesta. En la v1 son pistas precalculadas al crear el juego; el tutor en vivo es de la v2.0 |
| Analista | Calcula notas, detecta errores comunes y agrupa alumnos |
| Agente de refuerzo | Genera el juego de refuerzo por alumno o grupo |
| Reportero | Construye el Excel y el resumen y los envia por Telegram |

Detalle de cada agente, sus herramientas y su coordinacion en [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).

## 5. Alcance

### Minimo imprescindible (necesario para entregar)
- Creacion por texto y voz, con confirmacion del profesor (check).
- Las 4 categorias como configuraciones de una misma plantilla.
- Los 3 formatos (texto, grafico, mixto) sobre una o dos mecanicas bien hechas.
- Nombre del alumno, almacenamiento de resultados.
- Cierre del juego y envio del Excel al mismo chat.
- Validador y Probador.

### Segundo nivel
- Circuito evaluacion a refuerzo.
- Tutor con pistas progresivas.
- Lectura en voz alta.
- Edicion de preguntas desde Telegram.

### Solo si sobra tiempo
- Entrada por foto de la guia o del libro.
- Dificultad adaptativa.
- Reto cooperativo del salon.
- Mensaje a familias (con aprobacion del profesor).

### Fuera de alcance
- Juegos 3D (Meshy, Hyper3D): riesgo de lentitud y de celulares de gama baja.
- WhatsApp: requiere aprobacion de Meta.
- Cuentas de alumno, correo, contrasenas.
- Calificacion oficial: el producto apoya, no reemplaza, la decision del profesor.

## 6. Stack propuesto

| Capa | Tecnologia |
|---|---|
| Lenguaje | Python 3.12 en el servidor; JavaScript sin framework en el juego del alumno |
| Servidor y API | FastAPI |
| Bot del profesor | Telegram Bot API con python-telegram-bot |
| Voz a texto | Whisper (API) o Amazon Transcribe, a definir |
| Agentes y LLM | SDK de Anthropic (Claude) con uso de herramientas (tool use) |
| Juego del alumno | Aplicacion web estatica liviana (HTML, CSS y JS, sin framework pesado) |
| Base de datos | PostgreSQL en Amazon RDS |
| Excel | openpyxl |
| QR | segno |
| Probador | Playwright para Python |
| Imagenes (formato grafico) | Banco reservado de SVG e imagenes para la demo; generacion con IA solo cuando sea necesario |
| Nube | AWS: App Runner (contenedor del servidor), RDS, S3 y CloudFront (juego estatico, imagenes y reportes), Secrets Manager |

Decisiones confirmadas por el equipo: Python y AWS, solo espanol, tutor en vivo en la v2.0. Pendiente: modelo de IA y tope de gasto, Whisper o Transcribe, e integracion con Deska. Ver `docs/ARQUITECTURA.md`.

## 7. Estructura propuesta del repositorio

```
tizapp/
  README.md
  docs/
    CONTEXTO.md
    ARQUITECTURA.md
  server/
    tizapp/
      api/           rutas FastAPI (juego, sesiones, webhook)
      bot/           bot de Telegram
      agents/        prompts, herramientas y logica de cada agente
      schema/        esquema JSON del juego y validadores (pydantic)
      report/        calculo de notas y generacion del Excel
      db/            modelos y migraciones
    tests/
    pyproject.toml
  player/            juego web del alumno (estatico)
  infra/             definicion de recursos AWS y Dockerfile
  assets/            banco reservado de SVG e imagenes para la demo
  scripts/           utilidades (datos de demo, pruebas del probador)
  LICENSE
  .env.example
```

## 8. Como correrlo (pendiente)

Se completara cuando exista el primer codigo. Variables de entorno previstas:

```
TELEGRAM_BOT_TOKEN=
ANTHROPIC_API_KEY=
OPENAI_API_KEY=            # solo para Whisper, si se usa
DATABASE_URL=              # PostgreSQL en RDS
AWS_REGION=
S3_BUCKET=
PUBLIC_BASE_URL=           # URL publica donde se sirve el juego
```

Nunca subir claves al repositorio.

## 9. Criterios de exito

| Id | Criterio |
|---|---|
| J1 | El profesor manda un mensaje y recibe una vista previa en pocos minutos |
| J2 | Ningun juego se publica sin la aprobacion del profesor |
| J3 | Las preguntas son correctas y adecuadas a la edad (Validador mas revision del profesor) |
| J4 | El juego corre fluido en un celular barato, sin cuenta del alumno |
| J5 | Al menos 3 niveles con retroalimentacion clara de acierto y error |
| J6 | Se comparte por QR |
| J7 | Un agente prueba el juego en un navegador y corrige errores antes de la revision |
| J8 | Al cerrar, el profesor recibe en el mismo chat un Excel con notas y recomendaciones |
| J9 | El profesor elige formato texto, grafico o mixto y el juego lo respeta |
| J10 | El profesor ve que aprendio cada alumno y que hacer con cada uno |

## 10. Criterios del Deskathon y como se cubren

| Criterio | Puntos | Como se cubre |
|---|---|---|
| Resultado de punta a punta | 30 | Del audio al juego publicado, jugado, calificado y reportado en Excel |
| Los agentes hacen el trabajo | 25 | Equipo de agentes con roles, validacion y prueba independientes, analisis y refuerzo autonomos con aprobacion humana |
| Para el consumidor | 20 | Profesor sin conocimientos tecnicos, ninos sin cuenta, QR, celular barato |
| Originalidad | 15 | Circuito cerrado crear, entender y reforzar; no es un chat |
| Video y descripcion | 10 | Demo de 2 minutos con una sola historia |

Entregables: repositorio publico, video de maximo 2 minutos visible sin cuenta, descripcion (problema, uso, agentes), enlace de prueba (opcional), panel de Deska (opcional, hasta 10 puntos extra).

## 11. Privacidad y uso responsable

- Solo se guarda el nombre o apodo que el profesor permita y los resultados de juego. Sin correo, sin telefono, sin datos sensibles.
- El profesor es responsable del contenido publicado: nada sale sin su aprobacion.
- Las preguntas generadas por IA pueden contener errores; por eso existen el Validador y la revision humana.
- No se prometen mejoras de aprendizaje comprobadas. La evidencia sobre tutores de IA es mixta; el diseno mantiene al profesor en el centro.

## 12. Equipo y reparto

Equipo de 2 personas. El reparto de trabajo se define tras el aval de la propuesta. La propuesta de paquetes de trabajo esta en `docs/ARQUITECTURA.md`, seccion de plan de construccion.

## 13. Licencia

MIT. Ver el archivo `LICENSE`.
