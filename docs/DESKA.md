# Integración con Deska

El Deskathon da hasta 10 puntos extra por integrarse a Deska: **7** si el proyecto funciona como panel de la comunidad y **3** si otros agentes de Deska pueden usar sus acciones. Este documento define qué se construye para cada uno y qué límites del entorno de paneles hay que respetar.

Fuentes: [tutorial del primer panel](https://deska.dev/docs/tutorial-first-panel), [paneles con acciones para agentes](https://deska.dev/docs/panel-mcp) y los [ejemplos oficiales](https://github.com/0xPasho/deska-panels-examples). Lo que sigue se leyó de esa documentación el 11 de diciembre de 2026, junto con las referencias del [SDK](https://deska.dev/docs/panel-sdk) y del [manifiesto](https://deska.dev/docs/panel-manifest). Hay dos paneles escritos: `deska/tablero-del-profe` (los 7 puntos) y `deska/plan-de-clases` (los 3 puntos). Los dos se cargaron y funcionaron dentro de la aplicación de Deska, y un agente de Deska usó las acciones del Plan de clases. Qué se comprobó y qué falta está en [Qué se probó](#qué-se-probó).

## Qué es un panel

Una carpeta con un `panel.json` y una página en HTML, CSS y JavaScript sin paso de compilación. Deska la muestra en el lienzo dentro de un entorno aislado y la página habla con Deska por el objeto `deska`.

Lo que condiciona el diseño:

- **Sin secretos.** Un panel no puede guardar claves. Todo lo que use tiene que ser público o de solo lectura.
- **Red restringida.** Solo alcanza los servidores listados en `network`, y esos servidores deben aceptar peticiones de cualquier origen (CORS), porque el origen del panel es opaco.
- **Sin `localStorage` ni cookies.** El estado se guarda con `deska.storage` (`get`, `set`, `remove`; todos devuelven una promesa). El panel guarda solo el código del tablero.
- **Revisión antes de publicar.** Deska revisa cada versión antes de que otras personas la instalen desde el Marketplace. Mientras tanto, cualquiera puede cargarla desde la carpeta.
- **Un panel con acciones para agentes no puede usar la red.** Es la restricción que separa los 7 puntos de los 3; ver más abajo.

## Los 7 puntos: "Tablero del profe"

Un panel que muestra, dentro del lienzo de Deska, cómo va la clase en vivo.

```mermaid
flowchart LR
    profe["Profesor"] -- "/tablero" --> bot["Bot de Telegram"]
    bot -- "código del tablero" --> profe
    profe -- "lo pega una vez" --> panel["Panel en Deska"]
    panel -- "cada 5 segundos<br/>GET /api/tablero/CODIGO" --> api["Tizapp en AWS"]
    api -- "avance de la sesión" --> panel
```

Qué muestra:

- Título del juego y estado de la sesión.
- Cuántos entraron, cuántos terminaron y cuánto falta para el cierre.
- Una fila por alumno o equipo con su avance.
- Los subtemas con más errores hasta el momento.
- En el título del panel, el resumen: "Fracciones · 7 de 12 terminaron".

Cómo funciona:

1. El profesor escribe `/tablero` en Telegram y recibe un código.
2. Lo pega en el panel. El panel lo guarda con `deska.storage` y no lo vuelve a pedir.
3. El panel consulta `GET /api/tablero/{codigo}` cada 5 segundos mientras está visible, y se detiene cuando Deska avisa que quedó oculto.

El código del tablero es distinto del código que ven los niños y solo permite leer. Cuando la sesión se cierra, el panel muestra el resultado final y deja de consultar. Por eso puede vivir en un panel sin ser un secreto.

### Manifiesto

`deska/tablero-del-profe/panel.json`:

```json
{
  "schema": 1,
  "id": "tizapp-tablero",
  "name": "Tablero del profe",
  "version": "0.1.0",
  "description": "Mira en vivo cómo va tu clase en Tizapp: quién juega, quién terminó y en qué tema se equivocan.",
  "author": "JFB DEVS",
  "icon": "icon.svg",
  "color": "#0f7b6c",
  "category": "productivity",
  "permissions": [],
  "network": ["tizapp.example.com"],
  "sdk": 1,
  "contributes": {
    "panel": {
      "entry": "index.html",
      "scope": "workspace",
      "size": { "width": 360, "height": 460 }
    }
  }
}
```

`network` lleva el nombre exacto del servidor: sin `https://`, sin puerto, sin comodines y nunca una IP ni `localhost`. Ese nombre solo se conoce después del primer despliegue en AWS, así que el repositorio trae uno de ejemplo y un comando lo cambia en `panel.json` y en `config.js` a la vez:

```bash
python deska/poner_host.py https://DIRECCION-DE-LA-FUNCTION-URL
```

Deska valida la carpeta al cargarla y la marca como lista o indica qué corregir.

### Probarlo sin Deska

Fuera de Deska el SDK no existe, y el panel lo reemplaza por uno mínimo para poder desarrollar: basta abrir `deska/tablero-del-profe/index.html` en un navegador, con el servidor local encendido, y pegar el enlace del tablero que imprime `python -m tizapp.dev publicar`. Dentro de Deska ese reemplazo no se usa.

### Reglas al escribir el panel

- Cargar `/__deska/sdk.js` como primer script. Lo sirve Deska; no es un archivo de la carpeta.
- Esperar `deska.ready()` antes de cualquier otra llamada.
- Usar las variables de tema de Deska (`--deska-bg`, `--deska-text`, `--deska-surface`, `--deska-border` y las demás) para que el panel se vea bien en claro y en oscuro.
- `deska.setTitle` acepta hasta 60 caracteres; si se pasa, la llamada falla en lugar de recortar.
- Todas las llamadas pueden fallar con un código de error: mostrar un estado claro ("sin conexión", "código vencido") y nunca una pantalla en blanco.
- Sin dependencias ni paso de compilación.

### Lo que necesita del servidor

- `GET /api/tablero/{codigo}` debe responder con `Access-Control-Allow-Origin: *`. Se configura en un solo lugar (en la aplicación o en la Function URL, no en ambos): dos encabezados repetidos hacen que el navegador rechace la respuesta.
- La respuesta no incluye nada que no se le mostraría al profesor en el chat.

### Cómo se instala

Deska es una aplicación de escritorio; se descarga en [deska.dev/download](https://deska.dev/download). Los paneles se cargan desde una carpeta, sin publicar nada:

1. Descargar este repositorio.
2. En Deska: **Marketplace**, **Yours**, **My panels**, **Create a panel**, **Build a panel**, **Load a folder**.
3. Elegir la carpeta `deska/tablero-del-profe`. Deska la valida y la deja en **Loaded folders** como **Ready**; si algo no pasa, lo lista en **What to fix**.
4. El panel aparece en el lienzo. Pegar el código que entrega el bot de Tizapp con `/tablero`.

Para que quede en el Marketplace se envía desde esa misma pantalla (**Submit…**, con una carpeta `screenshots/` de 1 a 5 imágenes) y una persona de Deska revisa la versión. La documentación no dice cuánto tarda; mientras tanto cualquiera lo carga desde la carpeta.

## Los 3 puntos: Plan de clases

Un panel puede declarar acciones que los agentes de Deska invocan. Ese tipo de panel **no puede** declarar `network`, contenido incrustado, inicio de sesión con Deska ni apertura de enlaces, y un identificador que alguna vez declaró acciones no puede agregarlos después. El Tablero del profe necesita la red, así que las acciones viven en **un segundo panel, con otro identificador y sin acceso a internet**: `deska/plan-de-clases` (`tizapp-plan`).

Qué hace: guarda las clases de la semana que el profesor quiere evaluar. Un agente de Deska las agrega (por ejemplo, después de leer el plan de área que el profesor tiene en su carpeta), el panel arma el pedido en texto («Evaluación sobre fracciones equivalentes para niños de 9 años») y el profesor lo copia con un botón y lo envía al bot de Tizapp. El panel no habla con Tizapp: no puede usar la red.

| Acción | Tipo | Entrada | Respuesta |
|---|---|---|---|
| `agregar_clase` | escritura | `tema` (hasta 120 caracteres), `edad` (5 a 16) y `dia` opcional (`lunes` a `sabado`) | `{ ok: true, revision }`, o `{ ok: false, error: "invalid" }` si el tema queda vacío o el plan está lleno (60 clases) |
| `ver_plan` | lectura | nada | `{ clases: [{ tema, edad, dia, pedido, pedida }] }` |
| `marcar_pedida` | escritura | `tema` | `{ ok: true, revision }`, o `{ ok: false, error: "not_found" }` si no hay una clase pendiente con ese tema |

Para el agente, cada acción es una herramienta llamada `tizapp_plan__agregar_clase`, `tizapp_plan__ver_plan` y `tizapp_plan__marcar_pedida` cuando el panel está instalado. Con la carpeta cargada (sin instalar), el agente las usa por las herramientas generales `panels_connected` y `panel_action`.

Detalles del manifiesto: `"permissions": ["agent", "clipboard-write"]`, `"sdk": 8` (Deska de escritorio 2.9.0 o posterior), sin el campo `network`, y un bloque `agent` con un resumen y las tres acciones. Los esquemas usan solo el subconjunto que Deska acepta: cada texto con `maxLength`, cada lista con `maxItems`, números con mínimo y máximo.

Detalles del código:

- El panel registra `deska.on("agent.action", …)` antes de `deska.ready()` y responde con `deska.agent.respond(callId, resultado)` dentro de los 30 segundos que da Deska.
- Las acciones leen y escriben `deska.storage`, no la pantalla: si el panel no está abierto, Deska arranca la página oculta para atender al agente y la lista es la misma.
- Los cambios van en fila, para que varias llamadas seguidas no se pisen.
- La copia visible vuelve a leer la lista cada dos segundos y cuando Deska avisa de un cambio. En la primera prueba en la aplicación, las clases que agregó el agente quedaron guardadas pero el panel abierto no las mostró hasta más tarde; con esto aparecen solas, sin borrar lo que el profesor esté escribiendo en el formulario.
- Si el portapapeles falla, el pedido queda en un recuadro que se puede seleccionar y copiar a mano.

### Cómo se instala y se prueba

1. En Deska, **Build a panel**, **Load a folder** y elegir `deska/plan-de-clases`.
2. Bajo la carpeta cargada aparece **Try an action**: elegir `agregar_clase`, llenar tema y edad, y **Run**. La clase aparece en el panel. `ver_plan` muestra la respuesta tal como la vería el agente.
3. Abrir una tarea nueva de Deska (después de cargar el panel) y pedirle al agente: «Agrega al plan de clases de Tizapp una evaluación de fracciones para niños de 9 años, el lunes, y léeme el plan». Con la carpeta cargada, el agente llega al panel con `panels_connected` y `panel_action`.

El interruptor que permite a los agentes usar el panel está en **Settings**, **Agents**, **Panel MCPs**. El panel muestra «Agentes: sí» o «Agentes: no» según ese interruptor.

## Qué se probó

No se usó la herramienta de vista previa del repositorio de ejemplos; se escribió un simulador local con lo que describe la documentación: la carpeta servida en un origen propio, con la política de seguridad que Deska construye a partir de `panel.json` (incluido el aislamiento que deja al panel sin `localStorage` y con origen `null`) y una página que hace de Deska para `ready`, `storage`, `setTitle`, `clipboard`, visibilidad y acciones de agente. En tema oscuro y claro, sin errores de consola ni de política:

| Panel | Comprobado en el simulador |
|---|---|
| Tablero del profe | Contra el servidor desplegado en AWS: rechaza un código incompleto, acepta el código o el enlace completo, pinta alumnos y temas con más errores, pone el título, recuerda el código al recargar, deja de consultar mientras está oculto y avisa cuando el código no existe |
| Plan de clases | Las tres acciones con respuestas de la forma que pide Deska, tres escrituras simultáneas sin perder ninguna, entrada inválida, tema inexistente, copiar el pedido, agregar y quitar a mano, y la lista guardada al recargar |

El manifiesto del Tablero del profe se revisó además contra las reglas del validador publicado en los ejemplos oficiales (campos, largo de textos, forma del nombre del servidor, tipos de archivo).

**En la aplicación de Deska (Windows, 11 de diciembre de 2026):**

- El Tablero del profe se cargó con Load a folder, pasó la validación y mostró en el lienzo una sesión real del servidor desplegado: título de la sesión, quién terminó y los temas con más errores.
- El Plan de clases se cargó igual; Deska lo marcó como panel con MCP y el panel mostró «Agentes: sí». Una tarea de Deska, con un agente, agregó dos clases con `agregar_clase` y leyó el plan con `ver_plan`: las dos aparecieron en el panel con su pedido listo («Evaluación sobre fracciones equivalentes para niños de 9 años»).

Una cosa que hay que saber al repetirlo: la tarea tiene que abrirse **después** de cargar el panel y de tener encendido Panel MCPs. Una sesión de agente que ya estaba abierta no recibe las herramientas `panels_connected` y `panel_action`, y responde que no ve el panel.

- Después de corregir el refresco del panel, se repitió con una tarea nueva: las dos clases aparecieron solas en el panel abierto, unos segundos después de que el agente las agregó. La captura del README sale de esa grabación.

**Falta:** `marcar_pedida` desde un agente (en el simulador sí se probó) y publicar los paneles en el Marketplace, que depende de la revisión de Deska.

## Deska durante la construcción

El equipo tiene Deska Team por cinco días a partir del momento en que entre el primer integrante. Conviene activarlo el viernes en la mañana, no antes, para que cubra la construcción y la grabación.
