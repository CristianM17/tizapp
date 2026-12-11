# Después del Deskathon

Diseño que el equipo dejó listo y que no entra en la versión del evento. Se conserva tal como se escribió el 10 de diciembre de 2026 para retomarlo cuando el flujo principal esté estable. La versión del evento guarda cada juego una sola vez en S3 y no maneja versiones ni vigencias; ver [ARQUITECTURA.md](ARQUITECTURA.md).

Pendiente de este diseño: CloudFront delante de S3. La cuenta de AWS del equipo es nueva y todavía no tiene habilitado CloudFront.

## Vida del juego y almacenamiento en S3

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

