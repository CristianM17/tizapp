# Diagramas

Los diagramas de Tizapp como imágenes, para presentaciones y para el video. La fuente es el bloque Mermaid del documento indicado: si el diagrama cambia, se cambia allá y se vuelve a exportar.

| Imagen | Qué muestra | Fuente |
|---|---|---|
| `arquitectura-aws.png` | La arquitectura en AWS con los íconos oficiales, lista para presentaciones y para el video | [`fuente/arquitectura.js`](fuente/arquitectura.js), fiel a [`infra/cloudformation.yml`](../../infra/cloudformation.yml) |
| `01-vista-general.png` | El recorrido completo, del pedido al refuerzo | [ARQUITECTURA.md, sección 2](../ARQUITECTURA.md#2-vista-general) |
| `02-arquitectura-aws.png` | Los servicios de AWS y cómo se conectan | [ARQUITECTURA.md, sección 3](../ARQUITECTURA.md#3-arquitectura-en-aws) |
| `03-secuencia-creacion.png` | Del pedido al juego publicado | [ARQUITECTURA.md, sección 4.1](../ARQUITECTURA.md#41-del-pedido-al-juego-publicado) |
| `04-estados-del-juego.png` | Estados por los que pasa un juego | [ARQUITECTURA.md, sección 4.2](../ARQUITECTURA.md#42-estados-del-juego) |
| `05-secuencia-juego-y-refuerzo.png` | Juego, cierre, reporte y refuerzo | [ARQUITECTURA.md, sección 4.3](../ARQUITECTURA.md#43-juego-cierre-reporte-y-refuerzo) |
| `06-coordinacion-de-agentes.png` | Cómo se pasan el trabajo los agentes y dónde reintentan | [ARQUITECTURA.md, sección 5.2](../ARQUITECTURA.md#52-coordinación) |
| `07-modelo-de-datos.png` | Tablas y relaciones | [ARQUITECTURA.md, sección 9](../ARQUITECTURA.md#9-modelo-de-datos) |
| `08-recursos-de-la-pila.png` | Qué crea la plantilla de CloudFormation | [AWS.md](../AWS.md#qué-se-crea) |
| `09-panel-de-deska.png` | Cómo obtiene sus datos el panel de Deska | [DESKA.md](../DESKA.md#los-7-puntos-tablero-del-profe) |

Para exportar de nuevo, con [mermaid-cli](https://github.com/mermaid-js/mermaid-cli): guardar el bloque en un archivo `.mmd` y ejecutar `npx -p @mermaid-js/mermaid-cli mmdc -i diagrama.mmd -o diagrama.png -b white -s 2`.

`arquitectura-aws.png` se genera aparte: los nodos y las flechas están en `fuente/arquitectura.js`, el estilo en `fuente/arquitectura.css` y los íconos de AWS en `fuente/iconos/`. Para regenerarla, con Playwright y Google Chrome instalados: `python docs/diagramas/fuente/generar.py`.
