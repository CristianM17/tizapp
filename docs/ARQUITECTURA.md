# Arquitectura

Propuesta tecnica de "Tizapp" para revision del equipo. Todo lo marcado como "Decision abierta" se confirma en la revision.

## 1. Principios de diseno

1. El profesor siempre aprueba. Ningun juego se publica sin el check del profesor, ni ningun refuerzo, ni ningun mensaje a familias.
2. El LLM rellena datos, no escribe el programa. El juego se arma a partir de plantillas fijas y un archivo JSON validado; asi se evitan los cortes de salida y los errores de codigo.
3. Validar antes de mostrar. Esquema JSON, Validador pedagogico y Probador en navegador antes de pedir la aprobacion.
4. Sin cuentas para el alumno. Una sesion de juego se identifica por un codigo; el alumno solo escribe un nombre o apodo.
5. Liviano. El juego del alumno es estatico, sin framework pesado, con pocos kilobytes por escena.
6. Un flujo bien terminado vale mas que cinco a medias.

## 2. Vista general

```
 Profesor (Telegram: voz, texto, botones)
        |
        v
 +-------------------- Servidor (Python, FastAPI) ---------------------+
 |  Bot Telegram (python-telegram-bot) <-> Orquestador                  |
 |        |                         |                                   |
 |        |                 Equipo de agentes (LLM con herramientas)    |
 |        |   Pedagogo, Validador, Disenador, Artista, Constructor,     |
 |        |   Probador, Analista, Refuerzo, Reportero                   |
 |        |                         |                                   |
 |  API publica del juego    Generador de reportes (Excel)              |
 +-------------|-----------------------|--------------------------------+
               |                       |
               v                       v
        Juego web (alumno)       Base de datos (PostgreSQL en RDS)
        enlace y QR              juegos, sesiones, alumnos, respuestas
               ^
               |
        Ninos (celular)
```

Componentes:

| Componente | Ubicacion | Funcion |
|---|---|---|
| Bot de Telegram | server/tizapp/bot | Entrada del profesor, vista previa, aprobacion, envio de enlace, QR y Excel |
| Orquestador | server/tizapp/agents | Coordina agentes y mantiene el estado de cada solicitud |
| Agentes | server/tizapp/agents | Prompts, herramientas y esquemas de salida de cada rol |
| Esquema del juego | server/tizapp/schema | Definicion y validacion del JSON del juego |
| Juego del alumno | player | Lee el JSON y lo ejecuta con plantillas por mecanica y formato |
| API de sesion | server/tizapp/api | Entrega el juego, recibe respuestas, cierra sesiones |
| Reportes | server/tizapp/report | Calcula notas y genera el Excel |
| Base de datos | Amazon RDS (PostgreSQL) | Persistencia |

## 3. Flujo extremo a extremo

### 3.1 Creacion y aprobacion

```
Profesor -> Bot: audio o texto
Bot -> Whisper (si es audio) -> texto
Bot -> Orquestador: solicitud
Orquestador -> infiere {tema, edad, categoria, formato, duracion, cantidad de preguntas}
   si falta un dato critico -> pregunta con botones (categoria, formato)
Pedagogo -> borrador de objetivos y preguntas (JSON)
Validador -> resuelve cada pregunta de forma independiente
   si no coincide -> devuelve al Pedagogo (maximo 2 reintentos) o marca como dudosa
Disenador -> mecanica y estructura de niveles
Artista -> recursos graficos (segun formato)
Constructor -> game.json valido contra el esquema; publica una version "borrador" con enlace de vista previa
Probador -> abre el borrador en un navegador, juega, intenta ganar y perder, reporta fallos
   si hay fallos -> Constructor corrige (maximo 2 reintentos)
Bot -> Profesor: resumen, advertencias del Validador, enlace de vista previa, botones [Aprobar] [Editar] [Rechazar]
Profesor -> [Aprobar]
Constructor -> cambia el estado a "publicado", genera codigo de sesion, enlace y QR
Bot -> Profesor: enlace y QR
```

Estados de un juego: `borrador`, `en_revision`, `publicado`, `bajado`, `vencido`, `archivado`. Solo `publicado` es accesible para alumnos; la vista previa usa un token distinto que no registra resultados. El ciclo de vida completo y el almacenamiento en S3 estan en la seccion 3.4.

### 3.4 Vida del juego y almacenamiento en S3

Principio: un juego publicado es un paquete inmutable guardado en S3. Lo que se sirvio una vez no cambia; si el profesor modifica algo, se crea una version nueva y la anterior se conserva.

Vigencia:
- Al aprobar, el profesor elige cuanto tiempo vive el juego (por defecto 7 dias; se propone ofrecer 1 dia, 7 dias, 30 dias). Pasado ese tiempo el juego pasa a `vencido` y deja de aceptar alumnos.
- El profesor puede extender la vigencia (`/extender`) o bajarlo antes (`/bajar`). Bajar un juego cambia su estado a `bajado`: el enlace muestra "Juego no disponible", pero los archivos y los resultados se conservan en S3 y en la base de datos.
- Un juego bajado o vencido se puede volver a publicar (`/republicar`) con la misma version o con una nueva.

Estructura en S3:

```
s3://tizapp-juegos/
  publico/juegos/{juego_id}/v{n}/        servido por CloudFront
      index.html
      game.js, estilos.css               copia del motor del juego en esa fecha
      game.public.json                   enunciados, opciones, pistas, niveles, tema visual
      assets/                            SVG e imagenes usados
  privado/juegos/{juego_id}/v{n}/        sin acceso publico; solo el servidor
      game.key.json                      respuestas correctas, pesos y retroalimentacion
  privado/reportes/{sesion_id}/          Excel generados
```

Reglas:
1. Separar el JSON en dos archivos. Las preguntas y pistas viven en `game.public.json` (el navegador las necesita). Las respuestas correctas viven en `game.key.json`, en una ruta privada: si estuvieran en el archivo publico se podrian leer inspeccionando la pagina, y se rompe la decision de que el servidor corrige siempre.
2. Cada version es inmutable. El Constructor sube la carpeta `v{n}` completa al aprobar. Nunca se sobrescribe; editar crea `v{n+1}`.
3. El HTML y el JS se copian dentro de cada version (no se enlazan a un motor compartido). Asi una mejora posterior del motor no rompe juegos ya publicados.
4. Cada sesion queda fijada a la version con la que se abrio. Un juego que ya sirvio se mantiene igual aunque el profesor edite despues. Los alumnos que ya estan jugando terminan con la misma version.
5. La vigencia y el estado se verifican en el servidor, no en S3: al cargar, el juego consulta la API de sesion y, si esta bajado o vencido, recibe un error 410 y muestra "Juego no disponible".
6. Los archivos se sirven por CloudFront con cache larga (son inmutables, la ruta incluye la version).
7. Se guarda en la base de datos el indice (juego, version, ruta en S3, estado, vigencia) para que el bot pueda listar, bajar, editar y republicar.

Edicion de un juego existente:
```
Profesor -> /editar (elige el juego)
Bot -> muestra las preguntas con [Quitar] [Pedir otra] [Cambiar] o una instruccion en texto
Orquestador -> crea v{n+1} desde v{n} con los cambios; Validador y Probador la revisan de nuevo
Profesor -> [Aprobar] la nueva version (el check es obligatorio tambien en cada version)
Profesor elige: publicarla con un enlace nuevo, o reemplazar el enlace actual para sesiones nuevas
```
Las sesiones ya abiertas no cambian de version; las sesiones nuevas usan la version elegida. Los reportes indican siempre la version con la que se jugo.

### 3.2 Juego y cierre

```
Alumno abre enlace -> escribe nombre o apodo (si aplica) -> juega
Cada respuesta -> se guarda en el navegador (localStorage) y se envia a la API de sesion cuando hay red
Al terminar -> el navegador envia el lote completo de respuestas pendientes (idempotente)
El servidor corrige y guarda (alumno, pregunta, respuesta, correcta, tiempo, pistas)
Cierre de sesion, por cualquiera de:
   a) el profesor presiona [Cerrar] en el bot
   b) vence la hora limite configurada
   c) terminaron todos los alumnos esperados (si el profesor indico la cantidad)
Al cerrar:
   Analista -> notas, estadisticas, errores comunes, grupos
   Reportero -> Excel + resumen
   Bot -> envia el Excel y el resumen al mismo chat donde se creo el juego
   Agente de refuerzo -> propone juegos de refuerzo (el profesor aprueba cada uno)
```

El chat de destino se guarda al crear el juego (`chat_id` del profesor). Si el profesor escribe desde otro chat, el reporte llega al chat que creo el juego, salvo que use `/reporte` para pedirlo de nuevo.

### 3.3 Reglas de sesion

- Un alumno que repite el mismo nombre en la misma sesion continua su intento si no ha terminado; si ya termino, se crea un nuevo intento y el reporte usa el mejor intento para la nota (decision tomada). Los demas intentos quedan en el detalle.
- Una sesion cerrada rechaza nuevas respuestas.
- Alumnos que empezaron y no terminaron aparecen como "sin terminar" con las respuestas parciales.

## 4. Esquema del juego (game.json)

Contrato central entre agentes, servidor y juego. Se valida con pydantic y JSON Schema en `server/tizapp/schema`.

Nota: el ejemplo de abajo muestra el juego completo tal como lo generan los agentes. Al publicar, el Constructor lo separa en `game.public.json` (sin los campos `correcta`, `peso` ni `retroalimentacion_*`) y `game.key.json` (solo esos campos, indexados por id de pregunta). Ver seccion 3.4.

```json
{
  "version": 1,
  "meta": {
    "titulo": "Fracciones con la granja",
    "tema": "Fracciones",
    "subtemas": ["fraccion de un entero", "comparar fracciones"],
    "edad": 9,
    "idioma": "es",
    "categoria": "evaluacion",
    "formato": "mixto",
    "mecanica": "carrera_respuestas",
    "escala": { "min": 0, "max": 5, "aprueba": 3 },
    "pide_nombre": true,
    "tiempo_limite_seg": 900,
    "lectura_en_voz_alta": true
  },
  "tema_visual": { "mascota": "oveja", "fondo": "granja", "paleta": "calida" },
  "niveles": [
    {
      "id": "n1",
      "titulo": "Partes de un entero",
      "explicacion": "Texto corto opcional, usado en la categoria aprendizaje",
      "preguntas": [
        {
          "id": "p1",
          "subtema": "fraccion de un entero",
          "enunciado": "Una pizza esta cortada en 4 partes iguales. Te comes 1. Que fraccion comiste?",
          "imagen": "assets/pizza_1_4.svg",
          "tipo": "opcion_multiple",
          "opciones": ["1/2", "1/4", "1/3", "4/1"],
          "correcta": 1,
          "peso": 1,
          "pistas": ["Cuenta en cuantas partes se corto la pizza", "El numero de abajo dice cuantas partes hay en total"],
          "retroalimentacion_acierto": "Muy bien",
          "retroalimentacion_error": "Recuerda: el numero de abajo es el total de partes"
        }
      ]
    }
  ],
  "validacion": {
    "validador": { "total": 12, "coinciden": 11, "dudosas": ["p7"] },
    "probador": { "ok": true, "fallos": [] },
    "aprobado_por_profesor": false,
    "aprobado_en": null
  }
}
```

Reglas del esquema segun categoria y formato:

| Campo | Aprendizaje | Quiz | Refuerzo | Evaluacion |
|---|---|---|---|---|
| Pistas | libres | limitadas | libres | desactivadas |
| Explicaciones entre niveles | si | no | breves | no |
| Nota guardada | no | opcional | opcional | si |
| Nombre del alumno | opcional | opcional | si | si |
| Tiempo limite | no | por pregunta | no | global |

| Formato | Reglas |
|---|---|
| texto | Sin imagenes obligatorias; enunciados completos; botones grandes |
| grafico | Imagen o escena por pregunta; enunciado corto; lectura en voz alta activada por defecto |
| mixto | Escena grafica con enunciado completo en texto |

Tipos de pregunta iniciales: `opcion_multiple` y `verdadero_falso`. Segundo nivel: `arrastrar_y_soltar` y `emparejar`. El resto se agrega solo si sobra tiempo.

Mecanicas iniciales (acotar a 2): `carrera_respuestas` y `aventura_por_niveles` (jefe final). Memoria y arrastrar quedan como extras.

## 5. Agentes

Cada agente es una funcion con un prompt de sistema, un conjunto de herramientas y una salida con esquema JSON estricto. La salida de uno es la entrada del siguiente. Cuando un agente falla la validacion, el orquestador lo reintenta con el error como contexto (maximo 2 veces) y, si persiste, avisa al profesor en lugar de continuar.

| Agente | Entrada | Herramientas | Salida |
|---|---|---|---|
| Orquestador | Mensaje del profesor, historial | `preguntar_al_profesor`, `llamar_agente`, `guardar_estado` | Solicitud normalizada y estado del flujo |
| Pedagogo | Solicitud | Ninguna (razonamiento) | Objetivos y preguntas en JSON |
| Validador | Preguntas sin la respuesta correcta | Ninguna; opcional calculadora | Respuesta propia por pregunta y marca de coincidencia o duda |
| Disenador | Preguntas, categoria, formato | Catalogo de mecanicas | Mecanica, niveles, reglas |
| Artista | Disenio, formato | Banco de SVG, plantillas, opcional generacion de imagenes | Lista de assets |
| Constructor | Todo lo anterior | `validar_esquema`, `publicar_borrador`, `publicar_final`, `generar_qr` | `game.json` y enlaces |
| Probador | Enlace de vista previa | Playwright para Python (`abrir`, `hacer_clic`, `leer_pantalla`, `capturar`) | Informe de fallos y capturas |
| Tutor en el juego | Pregunta y respuesta del nino | Ninguna | Pista del nivel siguiente (se precalcula en el JSON para evitar latencia) |
| Analista | Respuestas de la sesion | Consultas a la base de datos | Notas, errores comunes, grupos |
| Agente de refuerzo | Informe del Analista | Mismos del Pedagogo y Constructor | Borradores de juegos de refuerzo por grupo |
| Reportero | Informe del Analista | `generar_excel`, `enviar_telegram` | Archivo xlsx y mensaje |

Decisiones de diseno de los agentes:
- Validador independiente: no recibe la respuesta del Pedagogo; resuelve y se compara. Reduce el sesgo de confirmacion.
- Las pistas se generan durante la creacion y viajan en el JSON; el Tutor no hace llamadas al LLM durante el juego, asi el juego es rapido, barato y funciona con mala conexion. (Decision abierta: tutor en vivo como extra para preguntas abiertas.)
- Las notas se calculan con codigo determinista, no con el LLM. El LLM solo interpreta patrones de error y redacta recomendaciones.
- Modelo: Claude para razonamiento y salida estructurada; un modelo mas pequeno para tareas simples (inferir categoria, redactar mensajes). Decision abierta.

## 6. Calculo de notas

- Porcentaje = suma de pesos de respuestas correctas / suma de pesos de preguntas.
- Nota = min + porcentaje * (max - min), redondeada a un decimal. Escala por defecto 0.0 a 5.0, aprueba en 3.0.
- Estados: `aprobado`, `en_riesgo` (entre 80 % y 100 % de la nota minima de aprobacion), `no_aprobado`, `sin_terminar`.
- La categoria aprendizaje no genera nota; el reporte muestra participacion y dominio por subtema.
- Pistas usadas: en quiz y refuerzo pueden restar un porcentaje configurable; en evaluacion no hay pistas.
- La nota es una ayuda; el profesor decide la calificacion final.

## 7. Reporte en Excel

Generado con openpyxl en memoria y enviado como documento de Telegram con nombre `Reporte_<tema>_<fecha>.xlsx`.

| Hoja | Columnas |
|---|---|
| Resumen | Titulo, tema, categoria, formato, fecha, alumnos, completaron, promedio, maxima, minima, porcentaje de aprobacion, tiempo promedio |
| Notas | Alumno, aciertos, errores, porcentaje, nota, estado, tiempo total, pistas usadas |
| Detalle por pregunta | Alumno, id de pregunta, subtema, respuesta dada, correcta, tiempo, pistas |
| Analisis por tema | Subtema, preguntas, porcentaje de acierto, preguntas mas falladas con la respuesta incorrecta mas elegida |
| Recomendaciones | Alumno o grupo, subtema debil, causa probable, accion sugerida, juego de refuerzo propuesto |

Formato: encabezados con color, columnas autoajustadas, notas con formato condicional (rojo bajo la aprobacion), fila de promedio en Notas con formulas de Excel (`PROMEDIO`) para que el profesor pueda editar y recalcular. Hojas con datos en bruto y sin celdas combinadas para facilitar filtros.

Mensaje que acompana al archivo (texto corto): promedio, cuantos aprobaron, el subtema mas debil, y los alumnos en riesgo. Audio opcional.

## 8. Modelo de datos (PostgreSQL)

```
profesores(id, telegram_user_id, nombre, creado_en)
chats(id, profesor_id, telegram_chat_id)

juegos(id, profesor_id, chat_id, titulo, tema, categoria, formato, edad,
       estado, version_actual, creado_en)
juegos_versiones(id, juego_id, n, ruta_publica_s3, ruta_privada_s3, hash,
                 aprobado_en, vigente_hasta, bajado_en, creado_en)
sesiones(id, juego_id, version_id, codigo, estado, abre_en, cierra_en, esperados, cerrada_por)
alumnos(id, sesion_id, nombre, creado_en)            -- sin correo ni telefono
intentos(id, alumno_id, inicio, fin, completo)
respuestas(id, intento_id, pregunta_id, subtema, respuesta, correcta, tiempo_ms, pistas)

reportes(id, sesion_id, archivo_url, enviado_en)
refuerzos(id, sesion_id, grupo, juego_id, estado)
ejecuciones_agentes(id, solicitud_id, agente, entrada, salida, ok, duracion_ms)   -- trazabilidad para el video y la descripcion
```

Politicas: acceso de alumnos solo mediante la API del servidor con el codigo de sesion; las credenciales de la base de datos y de AWS nunca llegan al navegador; los datos de alumnos se pueden borrar por sesion con un comando del profesor.

## 9. API del servidor

| Metodo y ruta | Quien | Funcion |
|---|---|---|
| POST /telegram/webhook | Telegram | Recibe mensajes y botones |
| GET /g/:codigo | Alumno | Entrega la pagina del juego y su JSON si la sesion esta abierta |
| GET /preview/:token | Profesor | Vista previa sin registrar resultados |
| POST /api/sesion/:codigo/alumno | Alumno | Registra nombre o apodo, devuelve id de intento |
| POST /api/sesion/:codigo/respuesta | Alumno | Guarda una respuesta (idempotente por intento y pregunta); responde acierto y retroalimentacion si la categoria lo permite |
| POST /api/sesion/:codigo/lote | Alumno | Recibe todas las respuestas guardadas en el navegador y marca el intento como completo |
| GET /api/sesion/:codigo/estado | Profesor y bot | Participantes y progreso |
| POST /api/sesion/:codigo/cerrar | Bot | Cierra y dispara el reporte |

Decision tomada: el juego del alumno solo es una guia de presentacion. Nunca resuelve ni corrige por si solo: las respuestas correctas no viajan al navegador en ninguna categoria, y toda correccion, retroalimentacion y nota se calcula en el servidor. Las pistas si viajan precalculadas en el JSON, pero no revelan la respuesta.

Respaldo ante fallos de red (decision tomada): el navegador guarda cada respuesta en localStorage (o sessionStorage) y las envia al servidor; al terminar el juego envia el lote completo. Si la conexion falla durante el juego, el nino puede continuar y no se pierde nada; el servidor aplica la misma correccion al recibir el lote. Consecuencia: la retroalimentacion de acierto o error en pantalla solo aparece cuando el servidor alcanza a responder; en evaluacion no se muestra durante el juego.

## 10. Comandos y botones de Telegram

| Interaccion | Accion |
|---|---|
| Mensaje de voz o texto | Crea una solicitud de juego |
| Botones de categoria y formato | Se muestran si el mensaje no los especifica |
| [Aprobar] [Editar] [Rechazar] | Tras la vista previa |
| Editar | Lista las preguntas con boton [Quitar] y [Pedir otra]; el profesor tambien puede escribir una instruccion ("hazla mas facil") |
| /sesiones | Lista sesiones abiertas y progreso |
| /cerrar | Cierra una sesion y envia el reporte |
| /reporte | Reenvia el Excel de una sesion |
| /borrar | Borra los datos de alumnos de una sesion |
| /juegos | Lista los juegos del profesor con estado y vigencia |
| /bajar | Baja un juego: el enlace deja de funcionar y los archivos se conservan |
| /extender | Amplia la vigencia de un juego |
| /republicar | Vuelve a publicar un juego bajado o vencido |
| /editar | Crea una version nueva de un juego para modificarlo (con nueva aprobacion) |
| [Aprobar refuerzo] | Publica un juego de refuerzo propuesto |

## 11. Seguridad y privacidad

- Secretos solo en variables de entorno; `.env` fuera del repositorio.
- El bot responde solo a profesores registrados (el primer mensaje registra al profesor; opcional, lista de usuarios permitidos para la demo).
- Codigos de sesion aleatorios y no adivinables; tokens de vista previa de un solo uso.
- Limite de peticiones por IP en la API de alumnos.
- Datos de alumnos minimos; el profesor puede borrarlos.
- Contenido generado por IA: filtro basico de seguridad y revision obligatoria del profesor.
- Cumplimiento: al ser datos de menores, el profesor debe tener autorizacion de la institucion; se indica en la descripcion del proyecto.

## 12. Despliegue

- Un contenedor con el servidor FastAPI y Playwright en AWS App Runner (o ECS Fargate si App Runner limita el Probador), que sirve la API y el bot por webhook.
- Juegos publicados (HTML, JS, JSON publico y recursos) en S3 con CloudFront por delante; respuestas correctas y reportes en una ruta privada de S3. Detalle en la seccion 3.4.
- PostgreSQL en Amazon RDS (instancia pequena para la demo).
- Claves en AWS Secrets Manager; `.env` solo en local.
- Supuesto a confirmar: se reemplaza Supabase por RDS para quedar todo en AWS.
- Dominio o URL publica configurada en `PUBLIC_BASE_URL`; necesaria para el webhook de Telegram y para los enlaces y QR.
- Para desarrollo local: modo polling del bot y tunel (por ejemplo cloudflared o ngrok) para probar el juego en un celular.
- Decision abierta: si el Probador pesa demasiado en el contenedor, ejecutarlo en un servicio aparte o en la maquina del equipo durante la demo.

## 13. Pruebas

| Nivel | Que | Como |
|---|---|---|
| Esquema | game.json valido e invalido | Pruebas unitarias con ejemplos |
| Notas | Calculo de nota, estados y escala | Pruebas unitarias con casos limite |
| Excel | Hojas y columnas esperadas | Generar y reabrir con openpyxl |
| Agentes | Salida cumple esquema y preguntas correctas | Conjunto fijo de 5 temas y edades; revision manual |
| Juego | Corre en celular de gama baja | Prueba manual con un telefono real y estrangulamiento de red |
| Extremo a extremo | Audio a Excel | Guion de demo ejecutado de principio a fin antes de grabar |

Caso fijo de demo (candidato): "Manana ensenio fracciones a ninios de 9 anios, quiero una evaluacion, formato mixto", con 3 alumnos que juegan, uno que falla comparar fracciones, cierre y Excel.

## 14. Plan de construccion (2 personas, 3 dias)

El reparto de personas lo define el usuario despues del aval. Los paquetes estan pensados para trabajar en paralelo con un contrato claro (el esquema de game.json y la API).

### Paquetes de trabajo

| Id | Paquete | Depende de | Prioridad |
|---|---|---|---|
| P0 | Repositorio, esquema `game.json`, ejemplos de juego, variables de entorno | Aval | Minimo |
| P1 | Bot de Telegram: texto, audio, botones, envio de archivos | P0 | Minimo |
| P2 | Agentes de creacion: Orquestador, Pedagogo, Validador, Disenador, Constructor | P0 | Minimo |
| P3 | Juego del alumno: 2 mecanicas, 3 formatos, 4 categorias como configuracion | P0 | Minimo |
| P4 | API de sesion y base de datos | P0 | Minimo |
| P5 | Aprobacion del profesor: vista previa, botones, estados del juego | P1, P2, P3 | Minimo |
| P6 | Cierre de sesion, calculo de notas y Excel enviado al chat | P4 | Minimo |
| P7 | Probador con Playwright (Python) | P3 | Minimo |
| P8 | Artista y recursos graficos para el formato grafico | P3 | Minimo |
| P9 | Analista, recomendaciones y agente de refuerzo | P6 | Segundo nivel |
| P10 | Pistas progresivas precalculadas y lectura en voz alta (el tutor en vivo es de la v2.0) | P3 | Segundo nivel |
| P11 | Edicion de preguntas desde Telegram | P5 | Segundo nivel |
| P12 | Despliegue, pruebas extremo a extremo, video y descripcion | todos | Minimo |
| P13 | Extras (foto de guia, adaptativo, cooperativo, familias) | todos | Si sobra tiempo |

### Propuesta de division en dos frentes (para confirmar)

- Frente A, "creacion": P1, P2, P5, P7, P11. Todo lo que ocurre entre el profesor y el juego aprobado.
- Frente B, "juego y datos": P3, P4, P6, P8, P10. Todo lo que ocurre entre el nino, el dato y el reporte.
- Compartido: P0 al inicio (esquema, juntos), P9, P12.

### Cronograma tentativo

| Momento | Objetivo |
|---|---|
| Jueves tarde | P0 listo; esqueleto del bot que responde; juego que carga un JSON de ejemplo; tabla de respuestas |
| Viernes manana | Creacion completa hasta el borrador; juego jugable con 1 mecanica y 3 formatos |
| Viernes tarde | Aprobacion del profesor, publicacion, enlace y QR; guardado de respuestas |
| Viernes noche | Cierre, notas y Excel en el chat; Probador |
| Sabado madrugada | Pruebas extremo a extremo, segunda mecanica, refuerzo si hay tiempo |
| Sabado hasta 10:00 | Congelar codigo, grabar video, escribir descripcion |
| Sabado 12:00 | Entrega |

Regla de recorte, en este orden: extras (P13), edicion desde Telegram (P11), tutor (P10), refuerzo (P9), segunda mecanica. No se recortan: aprobacion del profesor, Validador, Excel al cierre.

## 15. Decisiones abiertas para la revision

Estado tras la revision del equipo (10 de diciembre de 2026):

| # | Decision | Estado |
|---|---|---|
| 1 | Stack | Resuelta: Python (FastAPI) y AWS. Pendiente de confirmar el supuesto de RDS en lugar de Supabase y App Runner o Fargate |
| 2 | Mecanicas iniciales | Resuelta: `carrera_respuestas` y `aventura_por_niveles` |
| 3 | Formato grafico | Resuelta: banco reservado de SVG e imagenes para la demo; generar con IA solo cuando sea necesario |
| 4 | Intento repetido | Resuelta: cuenta el mejor intento |
| 5 | Respuestas y fallos de red | Resuelta: el servidor corrige siempre; el navegador guarda las respuestas en local o sesion y envia el lote al final |
| 6 | Pistas y tutor | Resuelta: pistas precalculadas en la v1; tutor en vivo en la v2.0 |
| 7 | Cierre automatico | Resuelta: hora limite configurable y cantidad de alumnos esperados opcional |
| 8 | Idioma | Resuelta: solo espanol |
| 9 | Modelo y tope de gasto | Pendiente: definir primero que IA se usa y luego fijar el tope |
| 10 | Integracion con Deska | Pendiente: se evalua cuando sea posible |
| 11 | Licencia | Resuelta: MIT |

Abiertas ademas:
- Whisper de OpenAI o Amazon Transcribe para la voz.
- Vigencia por defecto del juego (propuesta: 7 dias) y opciones que se ofrecen al profesor.
- Por cuanto tiempo se conservan en S3 los juegos bajados o vencidos (propuesta: 180 dias con regla de ciclo de vida de S3, o indefinido si el costo es bajo).
- Al editar, si se reemplaza el enlace actual o siempre se crea uno nuevo (propuesta: el profesor elige).
