# De Prisma a Andromeda Engine y de vuelta

El puente usa glTF 2.0 binario y una carpeta de proyecto local. Funciona con la base de Godot 4.7.2 de Andromeda Engine. Puedes cerrar una aplicación durante el intercambio.

![Panel Engine de Prisma con la toma de Lira](media/puente.webp)

## Enviar una escena

1. Prepara tu modelo, el **Planetario** o una [toma de Actuación](actuacion.md). Deja Blender en modo Objeto y detén la reproducción.
2. En **Prisma → Engine** elige el `project.godot` del proyecto de destino. Escribe un nombre estable, por ejemplo `ensayo`. Prisma lo normaliza para usarlo como nombre de archivo.
3. Elige las opciones de la tabla. Pulsa **Enviar a Engine** y revisa la ruta y el contenido del aviso antes de confirmar.
4. En el editor del motor espera la importación de `res://prisma/ensayo.glb`. Puedes arrastrarlo desde el panel de archivos a una escena 3D y reproducir los clips con `AnimationPlayer`.

| Opción | Efecto |
| --- | --- |
| **Solo selección** | Limita los objetos visibles exportados. Para un personaje selecciona también el esqueleto y todas sus mallas. Desactivada, usa lo visible de la escena actual. |
| **Incluir animación** | Muestrea el intervalo de la escena, hasta 14.401 fotogramas. Desactivada, exporta el fotograma actual como escena estática. |
| **Cámaras y luces** | Incluye las cámaras y luces compatibles. Se aproximan las luces de área con focos. Comprueba exposición e intensidad en Engine. |
| **Hornear color de nodos** | Usa Cycles en CPU para hornear en una copia el color base procedural de hasta ocho mallas. Cada malla necesita UV y un solo material Principista compatible. Se integra un PNG de 1.024 × 1.024 por trabajo. También se usa para la emisión si comparte la misma salida de color. |

Cuando el modelo carece de UV, Prisma puede generar coordenadas sencillas para el motor en la copia que se exporta. Para hornear una textura prepara antes el desplegado UV en Blender. Comprueba en el informe cuántas texturas se hornearon.

## Con el panel de Engine

Si tienes el complemento **Andromeda Prisma** de Engine, coloca su carpeta en `res://addons/andromeda_prisma/`, junto al `project.godot` del proyecto, y actívalo en **Proyecto → Ajustes del proyecto → Plugins**. La demo del puente ya lo trae habilitado.

- En el panel **Prisma** del motor, actualiza la lista de modelos, selecciona el padre 3D y pulsa **Añadir a la escena**. Se puede deshacer y rehacer la operación.
- Reenvía el mismo recurso desde Prisma para actualizar sus instancias. Si la versión de destino ha cambiado fuera del puente, conserva esa versión y elige otro nombre. Guarda la jugabilidad y las colisiones en tus propios nodos del juego.
- Para volver, selecciona la raíz 3D que contiene las mallas y el reproductor de animación. Pulsa **Devolver selección → Mostrar archivo**. Engine escribe un archivo nuevo con la hora UTC bajo `res://prisma/retorno/`.
- En Prisma elige **Engine → Recibir GLB** y abre ese archivo. Se crea una escena independiente. Vuelve a la original desde **Tomas**.

## Formato y límites

Cada entrega de Prisma consta de `nombre.glb` y `nombre.prisma.json`. El manifiesto `andromeda.prisma/1` contiene el origen, el nombre del archivo, una huella SHA-256, el intervalo, los fps y un resumen. El panel de Engine verifica la pareja al insertar. Prisma valida el manifiesto de retorno si existe. La huella permite detectar cambios. Abre archivos de procedencia conocida.

El intercambio admite GLB autocontenidos de hasta 512 MiB. Se transfieren geometría, materiales PBR compatibles, imágenes integradas, huesos, expresiones y animaciones. La vuelta desde el panel del motor se muestrea a 30 fps. Al importar, el motor puede extraer las imágenes al proyecto. Ajusta sus opciones de importación si prefieres mantenerlas integradas.

Conserva el `.blend` original para editar nodos de material, restricciones y controladores. La iluminación, los sombreados y los efectos de posprocesado varían entre motores. El GLB deja fuera la lógica del juego, los scripts y las señales. Aunque se omiten las propiedades personalizadas de Blender, siguen viajando nombres, texturas, geometría y movimiento. Revisa los archivos del proyecto antes de publicarlo.

La elección de la ruta, la confirmación y el envío están reservados al usuario en la interfaz de Prisma. El intercambio de archivos funciona sin conexión MCP.
