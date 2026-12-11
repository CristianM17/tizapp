# Plan de construcción

Qué se construye, quién, en qué orden y qué se recorta si el tiempo no alcanza. Las entregas cierran el **sábado 12 de diciembre a las 12:00 p. m. de México, 1:00 p. m. de Bogotá**. La meta interna es entregar dos horas antes.

Todas las horas de este documento están en hora de Bogotá.

> Es una propuesta. El reparto y los horarios se confirman entre los dos antes de empezar.

## Reparto en dos frentes

El contrato del juego (`contrato/game.schema.json`) y la tabla de la API ([ARQUITECTURA.md](ARQUITECTURA.md#10-api-del-servidor)) son la frontera. Cada frente trabaja en sus carpetas y nadie edita las del otro sin avisar.

| Frente | Responsable | Carpetas | Qué incluye |
|---|---|---|---|
| **A. Del pedido al juego aprobado** | Cristian | `server/tizapp/bot`, `server/tizapp/agents` | Bot de Telegram, voz y foto, Orquestador, Pedagogo, Validador, Constructor, Probador, bitácora en el chat, aprobación, Refuerzo |
| **B. Del niño al reporte** | Pedro | `player/`, `server/tizapp/api`, `server/tizapp/report`, `server/tizapp/db`, `infra/`, `deska/` | Juego del alumno, API de sesión, corrección, notas, Excel, tablero en vivo, modo salón, hoja imprimible, despliegue en AWS, panel de Deska |
| **Compartido** | Los dos | `contrato/`, `server/tizapp/schema`, `docs/` | Contrato, Analista (B calcula, A redacta), integración, video y entrega |

Cómo no pisarse:

- Cada uno trabaja en una rama y abre una solicitud de cambios pequeña por pieza terminada.
- El contrato solo cambia de acuerdo entre los dos, y en el mismo cambio se actualizan los ejemplos. `python contrato/verificar.py` tiene que seguir pasando.
- El frente B construye contra `contrato/ejemplos/*.public.json` desde el primer minuto; no espera a los agentes. El frente A valida su salida contra el contrato; no espera al juego.

## Cronograma

| Cuándo | Frente A | Frente B | Punto de control |
|---|---|---|---|
| **Viernes 8:00 – 9:00** | Revisar esta propuesta, ajustar y congelar el contrato | Lo mismo | Contrato congelado y reparto confirmado |
| **Viernes 9:00 – 13:00** | Bot que recibe texto; Orquestador, Pedagogo y Validador; sale un `game.json` válido | Juego jugable con el ejemplo de fracciones; API de sesión; corrección en el servidor; base local | Cada mitad funciona sola |
| **Viernes 13:00 – 14:00** | Primera integración | Primera integración | **Hito 1:** un pedido por texto termina en un enlace que se puede jugar |
| **Viernes 14:00 – 18:00** | Constructor y Probador; bitácora en vivo; vista previa y botones; voz | Cierre de sesión, notas y Excel; tablero en vivo; despliegue en AWS | |
| **Viernes 18:00 – 19:00** | Segunda integración, ya en AWS | Segunda integración, ya en AWS | **Hito 2:** audio, juego aprobado, tres celulares jugando, Excel en el chat. Desde aquí ya hay algo que se puede grabar |
| **Viernes 19:00 – 23:00** | Analista y Refuerzo; entrada por foto | Modo salón; hoja imprimible; panel de Deska | **Hito 3:** el circuito completo, con refuerzo |
| **Sábado 7:00 – 9:00** | Pulir mensajes y casos raros | Pulir el juego en un celular real | Dos corridas completas del guion sin tocar nada a mano |
| **Sábado 9:00 – 11:00** | Grabar y editar el video | README final y textos de la entrega | Video subido y visible sin cuenta |
| **Sábado 11:00** | Entregar en "Mi equipo" | Verificar repositorio y video en una ventana de incógnito | **Entregado**, con dos horas de margen |
| **Sábado 13:00** | Cierre oficial | | |

La entrega se puede guardar antes y cambiar hasta el cierre: conviene subir una primera versión en cuanto exista el Hito 2.

## Qué se recorta, y en qué orden

Si el tiempo no alcanza, se quita de arriba hacia abajo:

1. Acciones del panel de Deska para otros agentes (los 3 puntos extra).
2. Hoja imprimible.
3. Modo salón.
4. Entrada por foto.
5. Panel de Deska (los 7 puntos extra).
6. Probador con navegador real; queda el recorrido por la API.
7. Entrada por voz; queda el texto.

**No se recortan:** la aprobación del profesor, el Validador, el Excel al cierre y el refuerzo. Sin ellos Tizapp es un generador de quizzes más.

## Cuándo algo está terminado

- Corre de principio a fin sin pasos a mano.
- Está desplegado en AWS, no solo en la máquina de quien lo hizo.
- Se probó en un celular real con datos móviles.
- Sus pruebas pasan y `python contrato/verificar.py` sigue en verde.
- El README dice la verdad sobre lo que hace.

## Lista de entrega

Se sube en "Mi equipo" del sitio del Deskathon.

- [ ] Repositorio público con el código del proyecto.
- [ ] Video de dos minutos o menos, público o no listado, con el proyecto funcionando.
- [ ] Descripción: qué problema resuelve y para quién, cómo se usa, cómo se usaron los agentes. Los textos están en [DEMO.md](DEMO.md).
- [ ] Enlace para probarlo: el bot y un juego de ejemplo abierto.
- [ ] Panel de Deska: qué hace y cómo instalarlo, en el README y en el video.
- [ ] Repositorio y video abiertos en una ventana de incógnito: si piden iniciar sesión, el jurado no los puede ver.
- [ ] Nombres ficticios en todo lo que se muestre de alumnos.
- [ ] Sin claves en el repositorio ni en el video.

## Riesgos

| Riesgo | Qué se hace |
|---|---|
| Queda un día y medio y aún no hay código | Hitos cada pocas horas; a partir del Hito 2 siempre hay algo entregable |
| Una pregunta incorrecta en la demostración | Validador a ciegas, aprobación del profesor y un caso fijo ensayado |
| El Probador no arranca en Lambda | Recorrido por la API en la nube; recorrido con navegador desde la máquina del equipo para el video |
| El juego se ve mal en un celular barato | Probar en un teléfono real desde el viernes en la mañana, no al final |
| Se cae Telegram, la API de Claude o AWS durante la grabación | Grabar en cuanto exista el Hito 2 y regrabar solo si mejora |
| Los dos editan el mismo archivo | Carpetas por frente y contrato congelado |
