# Andromeda Prisma

Edición independiente de [Blender 5.3.1](https://projects.blender.org/blender/blender/src/tag/v5.3.1) para crear en 3D con agentes de IA. El agente lee una escena y entrega una propuesta. Tú decides si quieres una toma nueva dentro del mismo proyecto.

## Motor y conexión

La escena original se mantiene aparte. Cada propuesta lleva una revisión de partida. Prisma comprueba tipos, límites, referencias y cambios de la escena antes de crear la copia. Un recibo permite consultar si sigue pendiente, se aceptó, se descartó o se retiró.

- El [parche nativo](native/prisma.patch) incorpora la auditoría de topología a la API de mallas de Blender, identifica la edición y carga la plantilla al iniciar la interfaz.
- El [motor](scripts/startup/bl_app_templates_system/Andromeda_Prisma) funciona también sobre la versión oficial con una implementación equivalente de la auditoría en NumPy.
- El [puente MCP](scripts/startup/bl_app_templates_system/Andromeda_Prisma/bridge) adapta la conexión de Mercury. Solo se comunica con la sesión de Prisma de esta computadora.
- La interfaz MCP permite leer, inspeccionar y proponer. Aprobar, guardar y publicar quedan fuera de las herramientas del agente.

## Desarrollo

Se necesita Blender 5.3.1 para las pruebas de integración. Las pruebas del formato usan Python 3.11 o posterior y pytest.

```sh
python3 -m pytest -q
blender -b --factory-startup --disable-autoexec -noaudio --python-exit-code 17 --python tests/blender_engine.py
```

El árbol de Blender se reconstruye desde el commit de [native/VERSION](native/VERSION). La utilidad [native/build.py](native/build.py) verifica la revisión, aplica el parche y obtiene las bibliotecas de Blender de la plataforma local. Usa un directorio de compilación separado y requiere Git LFS, CMake, Ninja y los [requisitos de Blender](https://developer.blender.org/docs/handbook/building_blender/).

## Licencias

Proyecto bajo [GNU GPL v3](LICENSE). Se conservan los avisos de los archivos de Blender y las licencias de los componentes de terceros. Los archivos adaptados del puente y los borradores de Mercury para escritorio mantienen el [aviso MIT](legal/Mercury-MIT.txt). Los esquemas de Andromeda Linux se distribuyen bajo [Apache 2.0](legal/Andromeda-Linux-Apache-2.0.txt). Blender es una marca de Blender Foundation. Prisma es un proyecto independiente.
