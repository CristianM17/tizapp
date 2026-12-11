# Contexto del proyecto

Resumen del contexto que dio origen a "Tizapp". Fuente original ampliada: `contexto-deskathon.md` (secciones 1 a 12).

Fecha de referencia: 10 de diciembre de 2026.

## 1. El evento

- Deskathon "Agentes para todos". Sitio oficial: https://deskathon.deska.dev/
- Jueves 10 a sabado 12 de diciembre de 2026, en Guadalajara (UNIAT, Zapopan) y en linea. Hora de Mexico (UTC-6).
- Registro: https://deskathon.deska.dev/registro (correo y codigo de 6 digitos).
- Hay informacion contradictoria sobre la hora de cierre de registro (1:00 p.m. contra 6:00 p.m. del jueves 10) y sobre si el evento "ya empezo" o "termino" en la pagina. Confirmar con la organizacion.
- Entregas: sabado 12, 12:00 p.m. Ganadores: 2:00 p.m.
- Ayuda: Discord (#deskathon, #deskathon-preguntas, #deskathon-dudas).

## 2. El reto

Construir en 3 dias un producto que una persona comun pueda usar, donde uno o varios agentes de IA hagan un trabajo completo por ella. "No queremos otro chat".

### Reglas
- Equipos de 1 a 4 personas.
- El codigo empieza en el evento: se puede llevar la idea, no codigo terminado.
- Cualquier herramienta o IA esta permitida. Programar con Deska no da puntos.
- Se evalua la ultima version guardada antes del cierre.
- Nadie presenta en vivo: los jueces ven el video y el codigo.

### Entregables
1. Repositorio publico (GitHub o GitLab).
2. Video de maximo 2 minutos, visible sin cuenta.
3. Descripcion: problema, como se usa, como se usaron los agentes.
4. Enlace para probarlo (opcional).
5. Panel de Deska (opcional, hasta 10 puntos extra).

### Criterios (100 puntos mas 10 de bonus)
| Puntos | Criterio |
|---|---|
| 30 | Resultado de punta a punta |
| 25 | Los agentes hacen el trabajo (deciden, actuan, se reparten y coordinan) |
| 20 | Para el consumidor |
| 15 | Originalidad |
| 10 | Video y descripcion |
| +10 | Integracion con Deska (hasta 7 por panel comunitario, 3 si otros agentes de Deska usan sus acciones) |

No se vieron puntos por Meshy o Hyper3D. Verificar con la organizacion.

### Premios
1.o US$300 mas US$200 en tokens; 2.o US$150 mas US$150; 3.o US$100 mas US$100. Los equipos ganadores reciben ademas Deska Teams por 6 meses y 2 meses de mentoria.

## 3. Ideas consideradas

### Idea A: Tienda por Telegram (descartada por el equipo)
El tendero maneja inventario, fiado y publicidad por voz y foto del cuaderno desde Telegram. Segura y con competencia menor en el flujo integrado, pero con impacto visual medio. Quedo como alternativa.

### Idea B: El juego de tu clase (elegida)
El profesor pide un juego por voz o texto y lo comparte a los ninos. Elegida por el equipo porque los jueces pueden abrir y jugar el resultado ellos mismos, tiene alto impacto visual y buen resultado de punta a punta.

Decisiones previas sobre la idea B:
- Version 3D con Meshy o Hyper3D descartada por riesgo (servicios externos, lentitud, celulares de gama baja). Se usa 2D en HTML.
- Plantillas de mecanica en lugar de generar codigo desde cero.
- El agente pedagogo valida sus propias preguntas; ademas hay un Validador independiente.
- El reporte por alumno requiere almacenamiento simple (Supabase o Firebase; el equipo decidio usar PostgreSQL en AWS RDS).

## 4. Decisiones del equipo sobre el producto

1. Se construye la idea B.
2. El profesor crea el juego por voz o texto.
3. Categorias: aprendizaje, evaluacion, quiz, refuerzo.
4. El juego se comparte a los ninos por enlace y QR. Cada nino pone su nombre si aplica para guardar nota y rendimiento.
5. Con el rendimiento por alumno el profesor sabe como ayudar a cada uno.
6. Al terminar el juego se envia al profesor, en el mismo chat, un reporte en Excel con notas y datos para calificar el tema visto.
7. El juego sale solo con el check (aprobacion) del profesor, para garantizar la calidad de lo que se ensena.
8. El profesor elige el formato del juego: texto, grafico o mixto.
9. Se suman capacidades de agentes para hacerlo mas llamativo: Validador, Probador, Tutor en el juego, Analista, agente de refuerzo y Reportero.
10. Equipo de 2 personas; el reparto lo define el usuario despues del aval.
11. Flujo de trabajo: el usuario crea el repositorio, su companero lo revisa y, con su aval, se empieza a construir.

## 5. Estado del arte resumido

Busqueda rapida, no exhaustiva. Verificar datos criticos en las paginas oficiales antes de citarlos en el video.

### Generadores de quiz y juegos
- Kahoot: generador con IA desde tema, PDF o pagina web; segun comparativas, las funciones de IA estan en planes de pago.
- Quizizz (ahora Wayground): IA y reportes; plan gratuito amplio. Blooket: muchos modos de juego. Gimkit: economia dentro del juego.
- Wordwall: plan gratuito limitado (3 actividades y 12 plantillas segun su pagina de precios). Educaplay, Genially, Educandy: versiones gratuitas con limites.
- "Prompt a juego": Rosebud AI, Canva AI, Figma, TinyLabs. Problemas reportados: limite de salida que corta el codigo y necesidad de revision del docente.

### Herramientas de IA para docentes
- MagicSchool (mas de 80 herramientas, salas para estudiantes), Diffit (textos adaptados por nivel), Curipod (lecciones interactivas). Son cajas de herramientas, no juegos con seguimiento por alumno y refuerzo automatico.

### Evidencia sobre tutores de IA
- Rori (tutor de matematicas por WhatsApp, Ghana): funciona en celulares basicos, costo marginal cercano a US$5 por estudiante, evaluacion preliminar con unos 500 estudiantes.
- Revision del Banco Mundial/IZA: estudiantes que practicaron con un chatbot sacaron cerca de 17 % menos en un examen posterior sin IA. Implicacion de diseno: pistas sin entregar la respuesta y profesor siempre en el centro.
- No se encontro un estudio riguroso de juegos educativos generados por IA con resultados de aprendizaje. Se presenta como hipotesis.

### Hueco de mercado
Ninguna herramienta vista toma el rendimiento de cada nino y genera sola el siguiente juego de refuerzo, con el profesor aprobando.

## 6. Curva de valor

Puntaje de 1 a 5, estimado por el equipo (no medido). Columnas de competidores agrupadas por tipo.

| Factor | Kahoot / Wayground | Blooket / Gimkit | Wordwall / Educaplay | MagicSchool / Curipod | Prompt a juego | Tutor IA por chat | Tizapp |
|---|---|---|---|---|---|---|---|
| Creacion por voz o texto sin esfuerzo | 3 | 2 | 2 | 4 | 4 | 1 | 5 |
| Juego realmente jugable | 2 | 4 | 3 | 1 | 4 | 1 | 4 |
| Varias categorias | 2 | 2 | 3 | 3 | 1 | 2 | 5 |
| Validacion pedagogica y revision del profesor | 2 | 1 | 2 | 3 | 1 | 3 | 5 |
| Seguimiento por alumno y por tema | 3 | 2 | 2 | 2 | 1 | 3 | 5 |
| Reporte descargable listo para calificar | 3 | 2 | 1 | 2 | 1 | 1 | 5 |
| Recomendacion de como ayudar a cada alumno | 1 | 1 | 1 | 2 | 1 | 2 | 5 |
| Refuerzo automatico personalizado | 2 | 1 | 1 | 2 | 1 | 4 | 5 |
| Eleccion de formato (texto, grafico, mixto) | 1 | 1 | 2 | 1 | 2 | 1 | 5 |
| Celular barato, sin cuenta del alumno | 3 | 3 | 3 | 2 | 3 | 4 | 4 |
| Costo bajo para el profesor | 3 | 3 | 3 | 3 | 2 | 4 | 4 |
| Espanol y contexto local | 3 | 2 | 3 | 3 | 2 | 2 | 5 |

Mensaje: no competir en cantidad de modos de juego ni de herramientas. El espacio nuevo esta en revision del profesor, reporte listo para calificar, recomendacion por alumno y refuerzo automatico.

Eliminar o reducir frente al mercado: cuentas obligatorias para el alumno, instalacion de apps, edicion pregunta por pregunta, mundos 3D.
Crear: agente que lee el rendimiento y recomienda acciones, refuerzo generado desde errores reales, tutor con pistas sin respuesta.

Posicionamiento: "Las herramientas actuales te ayudan a hacer un quiz. Esta cierra el circuito: crea el juego, el profesor lo aprueba, entiende a cada nino y arma solo el siguiente juego para quien lo necesita."

## 7. Riesgos conocidos

| Riesgo | Mitigacion |
|---|---|
| Alcance ambicioso para 3 dias y 2 personas | Priorizar crear, aprobar, jugar y reportar; refuerzo despues |
| Preguntas incorrectas | Validador independiente mas aprobacion obligatoria del profesor |
| Codigo del juego cortado por limite de salida del LLM | Plantillas fijas; el LLM solo rellena datos en JSON |
| Fragilidad del agente Probador | Acotar mecanicas; grabar una toma buena para el video |
| Datos de menores | Guardar lo minimo; avisar al profesor; sin correo ni telefono |
| Promesas de impacto no comprobadas | Presentar como hipotesis; no afirmar mejoras de aprendizaje |
| Informacion contradictoria del evento | Confirmar registro y horarios en Discord |

## 8. Pendientes de contexto

- Confirmar registro y hora de cierre.
- Aclarar con la organizacion el bonus de Deska y como integrar una accion de agente.
- Definir el reparto de trabajo entre las 2 personas (lo indica el usuario).
- Elegir tema y caso de demo (candidato: fracciones para ninos de 9 anios).
- Verificar los puntajes de la curva probando Kahoot y Wordwall en vivo.

## 9. Fuentes

- https://ahaslides.com/blog/kahoot-vs-blooket-vs-gimkit/
- https://www.aimadefor.com/blog/quizizz-vs-kahoot-vs-gimkit-teachers/
- https://kahoot.com/ai/
- https://qzzr.com/?p=5888
- https://wordwall.net/price-plans
- https://www.ecml.at/en/Resources/ICT/InventoryID/267
- https://magicschool.ai/
- https://www.unite.ai/magicschool-ai-review
- https://www.edutopia.org/article/4-time-saving-ai-tools-for-teachers
- https://arxiv.org/pdf/2402.09809
- https://docs.iza.org/dp19025.pdf
- https://wheelerblog.london.edu/the-edge-of-equity-deploying-adaptive-learning-tools-in-low-connectivity-classrooms/
- https://rosebud.ai/g/Education
- https://www.figma.com/solutions/ai-educational-game-generator/
- https://devpost.com/software/tinylabs-ai-educational-game-generator
- https://www.computingatschool.org.uk/forum-news-blogs/2025/april/i-used-ai-to-build-vital-tools-for-teaching/
- https://arxiv.org/pdf/2603.03644.pdf
