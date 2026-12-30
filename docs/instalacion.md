# Instalar y abrir Prisma

Elige **una** de las modalidades siguientes. Los paquetes se pueden generar con [las herramientas del proyecto](compilar.md). Para probar la captura utiliza un navegador actualizado con WebGL 2, WebAssembly y permisos de cámara. Chromium, Chrome o Edge son buenas opciones. La cámara es opcional.

## Aplicación

Extrae todos los archivos en una carpeta de tu usuario. Conserva la estructura del paquete.

- En **Linux x64** abre una terminal en `Andromeda-Prisma` y ejecuta `./Prisma`. El ejecutable nativo carga la plantilla, identifica el editor y añade la auditoría al núcleo de Blender. En una distribución antigua revisa la versión de glibc y los requisitos de Blender. Puedes usar la variante portable con una instalación compatible.
- En **Windows x64** abre `Prisma\Prisma.cmd`. El paquete completo incluye el ejecutable oficial en `Runtime`. El lanzador admite arrastrar un archivo `.blend` encima. Para una comprobación sin ventana, ejecuta `Prisma.cmd --check` desde una consola.
- En **Portable** necesitas Blender 5.3.1 instalado. Usa `./Prisma.command` en Linux o macOS y `Prisma.cmd` en Windows. Si el sistema no encuentra Blender, especifica la ruta completa de su ejecutable con la variable `BLENDER`. Como alternativa usa `python3 prisma.py --blender "/ruta/a/blender"`. Para comprobar la instalación añade `--check`. En macOS se busca `/Applications/Blender.app/Contents/MacOS/Blender`. El lanzador para macOS aún requiere una prueba en ese sistema.

Estos lanzadores desactivan la ejecución automática de scripts del archivo y utilizan `~/.andromeda-prisma/perfil/5.3/` o `%USERPROFILE%\.andromeda-prisma\perfil\5.3\`. Abre siempre el lanzador para conservar ese perfil separado. Con `PRISMA_HOME` puedes elegir otra carpeta privada antes de iniciar. Tus proyectos se guardan donde tú decidas.

## Dentro de tu Blender

Para mantener la interfaz de Blender elige la **extensión**. En **Preferencias → Obtener extensiones** abre el menú de la esquina superior derecha, elige **Instalar desde disco** y selecciona `andromeda_prisma-0.1.0.zip` sin descomprimir. Actívala, sitúa el puntero sobre la Vista 3D y pulsa **N → Prisma**. Puedes abrir el ejemplo en **Tomas → Planetario**. Desactívala desde Preferencias si vas a utilizar la plantilla.

Para empezar con el Planetario elige la **plantilla**. Abre el menú del logotipo de Blender en la esquina superior izquierda y elige **Instalar plantilla de aplicación** o usa **F3** y busca `Install Application Template` en la interfaz en inglés. Selecciona `Prisma-Plantilla-0.1.0.zip` y abre **Archivo → Nuevo → Andromeda Prisma**. Si el panel estaba oculto, pulsa **N** en la Vista 3D.

Ambos paquetes incluyen el visor. Evita cargar la extensión y la plantilla en la misma sesión. Si usas tu perfil habitual, Blender gestiona sus preferencias como en cualquier otro proyecto.

## Apariencia

El engranaje de Prisma abre **Ajustes**. El idioma del panel puede ser español o inglés. Con el perfil de la aplicación también se adapta el idioma de Blender. El visor de Actuación está en español.

La plantilla reconoce el esquema de color de Plasma en Linux. Para elegir uno al arrancar usa `PRISMA_THEME` antes de abrir Prisma. La opción **Blender** en el selector recupera los colores que tenía el editor al inicio de la sesión.

| Valor | Tema |
| --- | --- |
| `cosmico` | Andromeda cósmico |
| `mercury` | Mercury oscuro |
| `mercuryclaro` | Mercury claro |
| `consola` | Consola luminosa |
| `cristal` | Cristal brillante |
| `metal` | Metal y tela |
| `lino` | Lino y cuero |
| `papel` | Cuero y papel |

```sh
PRISMA_THEME=mercury PRISMA_LANG=es ./Prisma
```

![El Planetario de Calíope, escena inicial de Prisma](media/planetario.webp)

## Si algo falla

- **Faltan los modelos del visor.** En un clon del repositorio ejecuta `python3 tools/prepare_stage.py`. En un paquete completo vuelve a extraer todos los archivos.
- **Se abre otra versión de Blender.** Comprueba la ruta con `python3 prisma.py --check --blender "/ruta/a/blender"` en Portable.
- **Faltan las herramientas glTF o Cycles.** Activa los módulos de importación y exportación glTF 2.0 y de render Cycles incluidos en Blender. Para enviar materiales sencillos puedes desactivar el horneado en **Engine**.
- **Quieres volver a empezar.** Cierra Prisma y elige una carpeta nueva con `PRISMA_HOME` para probar con preferencias limpias, conservando las actuales.
