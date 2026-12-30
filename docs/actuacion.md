# Actuar con Lira o con tu personaje

![Visor del saludo de Lira](media/actuacion.webp)

Abre **Prisma → Actuación → Abrir visor local**. El navegador mostrará a Lira con una animación de ejemplo de seis segundos. Pulsa **Espacio** para probarla, arrastra para girar el personaje y elige **Rostro**, **Medio** o **Entero** para cambiar el encuadre.

## Grabar en directo

1. Activa los canales que quieras seguir en **Cara**, **Cuerpo** y **Manos**. Para una toma facial en un equipo modesto, prueba con **Cara** solamente.
2. Pulsa **Activar cámara** y acepta el permiso del navegador. Colócate frente a la cámara con luz uniforme. Si aparecen varias cámaras, usa el selector. Cuando el indicador de cara esté activo, relaja la expresión y pulsa **Calibrar rostro en reposo**.
3. Si también quieres ver el movimiento en la Vista 3D, vuelve a Prisma y elige **Lira → Nueva Lira en directo**. Deja Blender en modo Objeto, con la línea de tiempo detenida. Podrás mover la barra del visor y comprobar el gesto antes de grabar.
4. En el visor pulsa **Grabar toma** y después **Detener**. La duración máxima es de 120 segundos. La velocidad en directo depende del equipo. En navegadores compatibles, **Refinar a 24 fps al detener** mantiene una copia temporal del vídeo en memoria y la analiza al terminar.
5. Revisa los gestos con **Espacio** o arrastra el cursor. Ajusta **Suavizado** para reducir el temblor y **Expresión** para graduar el rostro. Pulsa **Enviar a Blender**.
6. En Prisma revisa la duración y el número de muestras. Pulsa **Crear toma → Reproducir**. Guarda el `.blend`. Para pasar a un juego, sigue la [guía de Engine](engine.md).

La vista en directo refleja la pose más reciente. Para conservar la animación crea la toma o exporta sus gestos. **Detener directo** congela el personaje y **Desconectar** cierra la sesión local. Al cambiar de escena, empezar la reproducción o salir de modo Objeto se detiene el directo.

## Usar un vídeo

Arrastra un archivo al visor o pulsa **Abrir vídeo**. El navegador debe poder reproducir el formato. WebM y MP4 H.264 suelen funcionar según el sistema. Busca la primera y la última imagen con **Desde aquí** y **Hasta aquí** o escribe los tiempos en segundos. Puedes elegir hasta dos minutos de una grabación más larga. Pulsa **Analizar fragmento** y espera a que aparezca la barra de reproducción. El análisis muestrea a 24 fps y puede tardar más que la duración del clip.

Si el cuerpo se pierde, comprueba que se vean los hombros y los codos. Para las piernas encuadra hasta los pies. El visor estima una persona desde una sola cámara. Cruces de brazos, dedos ocultos y cambios bruscos de encuadre pueden producir errores. Las poses se basan en orientaciones. El desplazamiento global y el contacto de los pies con el suelo requieren edición posterior.

## Selección activa

1. Importa tu personaje en Blender y selecciona el esqueleto, una malla vinculada a él o una malla facial con claves de forma relativas.
2. En **Actuación** elige **Selección activa**. Para ensayar con el visor abierto pulsa **Copia en directo**. El navegador sigue mostrando a Lira como referencia. Tu personaje se mueve en Blender.
3. Envía o importa los gestos, comprueba que el objeto correcto sigue activo y pulsa **Crear toma**. Prisma genera curvas editables en una escena aparte. Puedes volver a la original en **Tomas**.

El esqueleto de Lira tiene 46 huesos y su cara, 52 claves de expresión. Prisma reconoce nombres habituales como `Head`, `UpperArm.L`, `mixamorig:LeftForeArm` y `Hand.R`, además de claves ARKit como `jawOpen` y `mouthSmileLeft`. Se admiten algunas variantes con sufijos `.L` y `.R`. Solo se animan los canales reconocidos. Los rigs con restricciones o controladores propios pueden requerir adaptación. Para una cabeza sin esqueleto se animan las expresiones. El giro de cabeza requiere su hueso.

## Guardar e intercambiar

| Opción | Contenido |
| --- | --- |
| **Prisma · JSON** | Formato `prisma.performance/1`. Guarda tiempos, expresiones, orientación de cabeza y direcciones del cuerpo y los dedos. Es la opción para volver a animar otro personaje. |
| **Live Link Face · CSV** | Cara y ejes a 60 fps. Importa también los CSV del Espejo de Mercury en **Actuación → Abrir JSON o CSV**. Indica los fps del archivo al abrirlo. La importación usa las expresiones y los tres ejes de cabeza. |
| **Vídeo de Lira** | Exporta la vista 3D sin sonido. Usa WebCodecs para codificar WebM a 24 fps cuando está disponible. En otros navegadores compatibles graba la vista en tiempo real. |
| **Guardar también el vídeo sin audio** | Opción independiente al grabar. Conserva una copia del vídeo de la cámara en tu carpeta de descargas. |

El formato de movimientos admite hasta 7.201 muestras y 16 MiB por toma. El [orden de los canales](https://github.com/andrefgv97/andromeda-prisma/blob/main/scripts/startup/bl_app_templates_system/Andromeda_Prisma/stage/channels.json) es estable en la versión 1. Los canales sin medida, por ejemplo `TongueOut` en el detector facial, quedan en reposo. El número de claves disponibles en un personaje puede ser mayor que el de gestos detectables por cámara.

## Privacidad del visor

El servidor escucha en `127.0.0.1` y usa un puerto aleatorio y una clave efímera. Si el navegador no se abre, pulsa **Copiar enlace** y ábrelo tú en ese equipo. Conserva el enlace en privado. Si recargas la pestaña y pierdes la conexión, vuelve a abrir el visor desde Prisma.

Las imágenes se procesan en la pestaña. La conexión con Prisma transmite datos numéricos de pose y tomas. El visor prescinde del micrófono y restringe las conexiones externas con una política de seguridad del contenido. Consulta el [aviso de MediaPipe](../legal/NOTICE.md). El agente MCP carece de controles de cámara. Los movimientos, las texturas y los nombres de personaje también pueden ser personales. Usa grabaciones para las que tengas permiso y revisa los archivos antes de compartirlos.
