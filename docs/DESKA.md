# Integración con Deska

El Deskathon da hasta 10 puntos extra por integrarse a Deska: **7** si el proyecto funciona como panel de la comunidad y **3** si otros agentes de Deska pueden usar sus acciones. Este documento define qué se construye para cada uno y qué límites del entorno de paneles hay que respetar.

Fuentes: [tutorial del primer panel](https://deska.dev/docs/tutorial-first-panel), [paneles con acciones para agentes](https://deska.dev/docs/panel-mcp) y los [ejemplos oficiales](https://github.com/0xPasho/deska-panels-examples). Lo que sigue se leyó de esa documentación el 11 de diciembre de 2026, junto con las referencias del [SDK](https://deska.dev/docs/panel-sdk) y del [manifiesto](https://deska.dev/docs/panel-manifest). El panel ya está escrito en `deska/tablero-del-profe` y probado en un navegador contra el servidor local; **todavía no se ha cargado en Deska**.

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

1. Descargar el repositorio.
2. En Deska, abrir **Build a panel**, elegir **Load a folder** y seleccionar `deska/tablero-del-profe`.
3. Agregar el panel al lienzo y pegar el código que entrega el bot con `/tablero`.

Para que quede en el Marketplace hay que enviarlo desde esa misma pantalla y esperar la revisión de Deska. Se envía en cuanto funcione; si la revisión no alcanza a salir antes del cierre, el jurado lo puede cargar desde la carpeta.

**Pregunta abierta para el canal de dudas del Deskathon:** si para los 7 puntos basta con que el panel se pueda cargar desde el repositorio o si debe estar aprobado en el Marketplace.

## Los 3 puntos: acciones para otros agentes

Un panel puede declarar acciones que los agentes de Deska invocan. La documentación es explícita en que ese tipo de panel **no puede** declarar `network`, contenido incrustado, inicio de sesión con Deska ni apertura de enlaces, y que un identificador que alguna vez declaró acciones no puede agregarlos después.

Consecuencia: el Tablero del profe necesita la red, así que no puede ser a la vez el panel con acciones. Los 3 puntos piden **un segundo panel, con otro identificador y sin acceso a internet**.

Propuesta, solo si sobra tiempo:

| | |
|---|---|
| Panel | "Plan de clases" (`tizapp-plan`) |
| Qué guarda | La lista de clases de la semana, en `deska.storage` |
| Acción de escritura | `agregar_clase`: tema, edad y día. La puede usar cualquier agente de Deska, por ejemplo al leer el plan de área del profesor |
| Acción de lectura | `listar_clases`: devuelve las clases pendientes |
| Cómo llega a Tizapp | El panel arma el pedido en texto ("Evaluación de fracciones para niños de 9 años") y el profesor lo envía al bot |

Requisitos del manifiesto para este panel: `"agent"` en `permissions`, `"sdk": 8` (Deska de escritorio 2.9.0 o posterior) y un bloque `agent` con las acciones. Cada acción lleva nombre, descripción, tipo (`read` o `write`) y esquemas de entrada y salida con un subconjunto reducido de JSON Schema. Cada versión con acciones la revisa una persona antes de publicarse.

Es el primer elemento que se recorta: vale 3 puntos, exige otro panel y no toca el flujo principal.

## Deska durante la construcción

El equipo tiene Deska Team por cinco días a partir del momento en que entre el primer integrante. Conviene activarlo el viernes en la mañana, no antes, para que cubra la construcción y la grabación.
