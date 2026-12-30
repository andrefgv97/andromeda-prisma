# Compilación y pruebas

## Base reproducible

[native/VERSION](https://github.com/andrefgv97/andromeda-prisma/blob/main/native/VERSION) fija Blender `v5.3.1` en `6dba84d904e6d8ed72ba6c96396bd0417bf821b5`. El [parche](https://github.com/andrefgv97/andromeda-prisma/blob/main/native/prisma.patch) modifica cuatro archivos de Blender para proporcionar `Mesh.prisma_audit()` y cargar la plantilla con la identificación de Prisma. Los scripts y el visor de Prisma se instalan junto a las plantillas del sistema. Funcionan también con el ejecutable oficial usando el cálculo NumPy de los mismos indicadores.

Para crear los paquetes de la aplicación prepara Python 3.11 o posterior. Para las pruebas de integración con el editor usa Blender 5.3.1. Ejecuta las órdenes desde la raíz del proyecto.

```sh
python3 tools/prepare_stage.py
python3 tools/package.py
```

El preparador verifica SHA-256 antes de extraer la lista permitida de archivos. Coloca los originales en `build/downloads` y los recursos del visor en `stage/vendor`. Si la caché está completa puedes usar `--offline`. El empaquetador comprueba el contenido contra `stage/integrity.json` y crea tres archivos ZIP en `dist/` para la plantilla, extensión y versión portable.

Con el [ZIP oficial de Blender 5.3.1](https://download.blender.org/release/Blender5.3/) para Windows x64 puedes preparar un paquete con el ejecutable incluido. El empaquetador coteja su huella con [las publicadas por Blender](https://github.com/andrefgv97/andromeda-prisma/blob/main/native/blender-5.3.1.sha256) y conserva los archivos de la distribución en `Prisma/Runtime`.

```sh
python3 tools/package.py windows --windows-runtime /ruta/blender-5.3.1-windows-x64.zip
```

## Compilar la edición nativa

Instala Git con LFS, CMake, Ninja y los [requisitos para compilar Blender](https://developer.blender.org/docs/handbook/building_blender/) en tu plataforma. Usa una carpeta de trabajo dedicada. La descarga de fuentes y bibliotecas y la compilación requieren varios gigabytes. En Windows usa un entorno con las herramientas de compilación de Visual Studio configuradas.

```sh
python3 native/build.py --work build/native --prepare-only
python3 native/build.py --work build/native --jobs 4
```

La primera orden prepara el árbol `upstream`, comprueba el commit, aplica el parche y obtiene las bibliotecas de la plataforma. La segunda prepara el visor, configura la compilación Release, instala Blender en `build/native/install/` y añade la plantilla. En Linux abre `build/native/install/Prisma`. En Windows usa `Prisma.cmd`. Para reutilizar las fuentes y las bibliotecas sin red, añade `--offline` después de preparar también el visor.

El submódulo oficial `lib/linux_x64` corresponde a `e92f1a54a92c774fbeb0cf51c4652bc510d9a50a`. Para reproducir el perfil de Linux x64 probado con GCC 14 y LLD, añade las siguientes opciones. Las bibliotecas para GPU de Cycles se pueden configurar según el hardware. El perfil probado prioriza el render en CPU y prescinde de los kernels precompilados de CUDA, HIP y oneAPI.

```sh
python3 native/build.py --work build/native --jobs 4 \
  --cmake-arg="-DCMAKE_C_FLAGS_RELEASE=-O2 -DNDEBUG" \
  --cmake-arg="-DCMAKE_CXX_FLAGS_RELEASE=-O2 -DNDEBUG" \
  --cmake-arg=-DCMAKE_EXE_LINKER_FLAGS=-fuse-ld=lld \
  --cmake-arg=-DCMAKE_MODULE_LINKER_FLAGS=-fuse-ld=lld \
  --cmake-arg=-DCMAKE_SHARED_LINKER_FLAGS=-fuse-ld=lld \
  --cmake-arg=-DWITH_JACK_DYNLOAD=ON --cmake-arg=-DWITH_PULSEAUDIO_DYNLOAD=ON \
  --cmake-arg=-DWITH_PIPEWIRE_DYNLOAD=ON --cmake-arg=-DWITH_CYCLES_CUDA_BINARIES=OFF \
  --cmake-arg=-DWITH_CYCLES_HIP_BINARIES=OFF --cmake-arg=-DWITH_CYCLES_ONEAPI_BINARIES=OFF \
  --cmake-arg=-DWITH_CYCLES_DEVICE_ONEAPI=OFF
```

## Pruebas

Para las pruebas puras instala `pytest` y usa Node.js 20 o posterior. Las pruebas de integración se ejecutan con perfiles temporales o contra una sesión vacía de Blender. En los ejemplos de shell, `BLENDER` es la ruta absoluta al ejecutable oficial de Blender 5.3.1. Para comparar la auditoría nativa puedes repetir las pruebas del motor con la compilación de Prisma.

```sh
export BLENDER=/ruta/a/blender
python3 -m pytest -q
node tests/tracking.mjs
python3 tests/packages.py
"$BLENDER" -b --factory-startup --disable-autoexec -noaudio --python-exit-code 17 --python tests/blender_engine.py
"$BLENDER" -b --factory-startup --disable-autoexec -noaudio --python-exit-code 17 --python tests/blender_acting.py
```

Las pruebas que requieren la plantilla abren el Planetario. Usa una carpeta temporal privada para separar la configuración.

```sh
export PRISMA_HOME="$(mktemp -d)"
export BLENDER_USER_CONFIG="$PRISMA_HOME/config"
mkdir -p "$BLENDER_USER_CONFIG"
export BLENDER_SYSTEM_SCRIPTS="$PWD/scripts"
for prueba in blender_session blender_exchange
do
  "$BLENDER" -b -noaudio --disable-autoexec --app-template Andromeda_Prisma \
    --python-exit-code 17 --python "tests/$prueba.py" || exit 1
done
```

Con Playwright para Python y Chromium puedes ejecutar `python3 tests/acting_stage.py`. Comprueba el visor, la sonrisa en directo, la transferencia al editor y que las solicitudes de la página permanecen en local. Para cubrir el recorte y la grabación simulada, añade `--video video.webm --camera camara.y4m` con archivos de prueba propios. Para los ensayos opcionales de interoperabilidad con Mercury, proporciona a `tests/mercury.mjs` o `tests/mirror.mjs` la ruta de una copia local autorizada del módulo correspondiente.

## Regenerar los ejemplos

Los scripts `tools/build_assets.py` y `tools/build_actor.py` reconstruyen el Planetario de inicio y el modelo del visor desde sesiones de fábrica. Sustituyen recursos del árbol de trabajo. Ejecuta estas órdenes en una copia de desarrollo si quieres regenerarlos. Para crear la toma editable de ejemplo y un render en `dist/` basta con lo siguiente.

```sh
mkdir -p dist
node tools/greeting.mjs > dist/Saludo.prisma.json
"$BLENDER" -b --factory-startup --disable-autoexec -noaudio \
  --python-exit-code 17 --python tools/build_example.py -- render
```
