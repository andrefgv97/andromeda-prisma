# Andromeda Prisma

Edición independiente de [Blender 5.3.1](https://projects.blender.org/blender/blender/src/tag/v5.3.1) para trabajar con agentes, actuar frente a la cámara y llevar la animación a Andromeda Engine. **Prisma 0.1.0** está en desarrollo. Conserva tus originales y guarda las tomas que quieras mantener en un archivo `.blend`.

![Lira en el visor de Actuación de Prisma](docs/media/actuacion.webp)

## Prueba el primer saludo

1. Abre Prisma. En la Vista 3D pulsa **N** si la barra lateral está cerrada y elige **Prisma → Actuación → Abrir visor local**.
2. Pulsa **Espacio** en el navegador para ver a Lira. El ejemplo ya incluye un saludo, una sonrisa y un guiño. Puedes probarlo con la cámara apagada.
3. Pulsa **Enviar a Blender** y vuelve a Prisma. Elige **Lira → Crear toma → Reproducir**. Las curvas de animación quedan disponibles para editar.
4. En **Engine** elige el `project.godot` de tu juego, escribe un nombre nuevo y pulsa **Enviar a Engine**. Encontrarás el modelo animado en `res://prisma/`.

## Cómo abrir Prisma

| Formato | Primer inicio |
| --- | --- |
| Linux x64, edición nativa | Extrae el archivo `.tar.xz` y ejecuta `./Prisma` en su carpeta. Incluye el motor compilado con el parche de Prisma. |
| Windows x64, edición con Blender incluido | Extrae el ZIP completo a una ruta corta y abre `Prisma.cmd`. Usa Blender 5.3.1 oficial y la plantilla de Prisma. |
| Portable sobre Blender 5.3.1 | Descomprime el ZIP y abre `Prisma.command` en Linux o macOS, o `Prisma.cmd` en Windows. También puedes indicar el ejecutable con `python3 prisma.py --blender /ruta/a/blender`. |
| Plantilla o extensión | [Elige una de las dos](docs/instalacion.md) para trabajar desde tu instalación de Blender. |

Los lanzadores usan un perfil separado. El saludo, el Planetario, las recetas y el visor de los paquetes completos funcionan sin cuenta ni modelo de lenguaje. Las descargas de las dependencias del visor solo hacen falta si preparas el proyecto desde el código.

### Desde el repositorio

Necesitas Python 3.11 o posterior y Blender 5.3.1. Si el ejecutable está en tu `PATH`, puedes omitir `--blender`.

```sh
git clone https://github.com/andrefgv97/andromeda-prisma.git
cd andromeda-prisma
python3 tools/prepare_stage.py
python3 prisma.py --blender /ruta/a/blender --check
python3 prisma.py --blender /ruta/a/blender
```

En Windows puedes ejecutar los mismos scripts con `py -3`. El [preparador](https://github.com/andrefgv97/andromeda-prisma/blob/main/tools/prepare_stage.py) verifica los archivos de Three.js, MediaPipe y sus tres modelos de seguimiento por SHA-256.

## Qué hay en el estudio

![El Planetario en la interfaz de Prisma con la paleta Andromeda cósmico](docs/media/prisma.webp)

- **[Cabina](docs/agentes.md)**. Conecta Mercury, Codex u otro cliente MCP, o usa un servidor de IA local. Revisa cada propuesta antes de crear una toma. También hay ocho recetas y una auditoría de malla para probar el flujo sin instalar un agente.
- **[Actuación](docs/actuacion.md)**. Graba con la cámara, elige un fragmento de vídeo o importa un CSV del Espejo de Mercury. Prueba el movimiento en Lira o en una copia de un personaje compatible.
- **Tomas**. Pasa de una escena a otra, crea una escena vacía o recupera el Planetario. Cada toma es una escena de Blender dentro del mismo proyecto.
- **[Engine](docs/engine.md)**. Envía GLB con mallas, materiales y animación a un proyecto local. El complemento del motor añade una selección a la escena y permite devolverla a Prisma.
- **[Ajustes](docs/instalacion.md#apariencia)**. Elige entre ocho paletas de Andromeda Linux y cambia el idioma del panel.

La conexión MCP y la cámara empiezan desactivadas. El visor analiza las imágenes en el navegador y envía datos de movimiento a la sesión local cuando lo indicas. Un cliente MCP o un modelo configurado por ti puede tener sus propias políticas de datos. Revisa los nombres, texturas y movimientos antes de compartir un archivo.

## Desarrollo y licencias

Consulta la [guía de compilación y pruebas](docs/compilar.md). El [parche nativo](https://github.com/andrefgv97/andromeda-prisma/blob/main/native/prisma.patch) incorpora `Mesh.prisma_audit()`, identifica la edición y activa la plantilla al iniciar la interfaz. En el ejecutable oficial, Prisma calcula los mismos indicadores con NumPy.

El proyecto se distribuye bajo [GNU GPL v3](LICENSE). Las adaptaciones de Mercury conservan el [aviso MIT](legal/Mercury-MIT.txt) de Andre García (Andromeda Phantom). Consulta los [créditos y licencias](legal/NOTICE.md) de Blender, Andromeda Linux y los componentes del visor. Blender es una marca de Blender Foundation.
