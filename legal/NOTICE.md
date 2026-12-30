# Autoría, licencias y procedencia

[Andromeda Prisma](https://github.com/andrefgv97/andromeda-prisma) se distribuye bajo la [GNU GPL v3](https://www.gnu.org/licenses/gpl-3.0.html). La distribución conserva los siguientes avisos.

## Blender

Blender Foundation y autores de Blender. Base [5.3.1](https://projects.blender.org/blender/blender/src/tag/v5.3.1), revisión `6dba84d904e6d8ed72ba6c96396bd0417bf821b5`. El parche de Prisma para la compilación nativa modifica la API RNA de mallas, el inicio y la identificación de la edición. Las cabeceras originales y los avisos de las bibliotecas de Blender conservan sus respectivas licencias. La variante con el ejecutable oficial para Windows carga la plantilla por separado. Blender es una marca de Blender Foundation. Prisma es un proyecto independiente.

## Mercury para escritorio

© 2026 Andre García (Andromeda Phantom). Las adaptaciones conservan el [aviso MIT](Mercury-MIT.txt). Incluyen el puente MCP con reconexión (`bridge/prisma.mjs`), el filtro de texto para borradores (`bridge/borrador.mjs`) y el ciclo de la cámara del Espejo, adaptado para el navegador (`stage/feed.mjs`). El suavizado temporal de `stage/tracking.mjs` sigue la idea del modo mimo. La compatibilidad con los CSV del Espejo se prueba por separado. Las marcas y el isotipo de Mercury quedan fuera de la licencia del código.

## Apariencia

- [Andromeda Linux](https://github.com/andrefgv97/andromeda-linux/tree/0a3beb36df23d236bb9c7936700498decf27c3ac). © 2026 Andromeda Linux. El 30 de diciembre de 2026 se convirtieron los descriptores de temas y colores de KDE para crear `themes/palettes.json`. Se conserva la [licencia Apache 2.0](Andromeda-Linux-Apache-2.0.txt). La mascota, el sigilo y los fondos de pantalla originales quedan fuera de la distribución.
- [Manrope](https://github.com/sharanda/manrope). La fuente del visor se distribuye con la [SIL Open Font License 1.1](Manrope-OFL.txt).

## Visor de Actuación

El repositorio incluye las huellas de los recursos externos. El preparador del visor los descarga en `stage/vendor/`. Los paquetes completos contienen las copias locales y sus avisos.

- [Three.js 0.188.0](https://www.npmjs.com/package/three/v/0.188.0). MIT, `three/LICENSE`. Se adaptaron las referencias de importación de los módulos de ejemplo a rutas relativas.
- [MediaPipe Tasks Vision 1.5.0](https://www.npmjs.com/package/@mediapipe/tasks-vision/v/1.5.0). Apache 2.0, `mp/LICENSE` y `mp/NOTICE`. El aviso de Google describe el procesamiento en el dispositivo y la posible comunicación de métricas. El servidor de Prisma restringe las conexiones del documento y del trabajador a su propio origen local y a objetos en memoria.
- Modelos de Google para [cara](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker), [pose Lite](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker) y [manos](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker). Paquetes `float16/1`. Los enlaces de descarga y sumas SHA-256 de cada recurso están fijados en [prepare_stage.py](https://github.com/andrefgv97/andromeda-prisma/blob/main/tools/prepare_stage.py).

Lira, la actuación de ejemplo y el Planetario se generan desde las herramientas del proyecto. El saludo se animó con claves sintéticas. Los paquetes de Prisma prescinden de vídeos y capturas de intérpretes.
