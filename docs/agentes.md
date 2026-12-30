# Crear con agentes

Prisma ofrece un espacio de revisión dentro de Blender. El agente entrega un plan. En **Cabina → Para revisar** puedes leer sus pasos, **Descartar** la propuesta o **Crear toma**. Una toma es una escena dentro del mismo archivo. En **Tomas** puedes cambiar de escena y comparar resultados. Guarda el proyecto para conservarlos.

## Primera prueba sin configurar nada

Abre el Planetario, selecciona Calíope y pulsa **Cabina → Corona orbital**. Revisa los pasos, crea la toma y vuelve al Planetario desde **Tomas**. Las ocho recetas de la cabina usan la misma validación que las propuestas de los agentes. En **Auditar** puedes comprobar la malla original o usar **Con efectos** para evaluar los modificadores.

También puedes copiar el siguiente ejemplo al portapapeles y pulsar el botón **JSON** de la cabina. El nombre debe estar libre.

```json
{
  "title": "Rubí",
  "steps": [
    {"op": "primitive", "name": "Rubi", "shape": "sphere", "size": 2, "location": [0, 0, 1]},
    {"op": "surface", "object": "Rubi", "color": "#df254b", "roughness": 0.25}
  ]
}
```

## Mercury, Codex y otros clientes MCP

1. Instala Node.js 20 o posterior. El puente usa módulos integrados de Node.js. Abre una escena de confianza y pulsa **Activar MCP** en Prisma.
2. En **Ajustes → Conexión** copia la configuración JSON y añádela a la lista de servidores MCP de tu cliente. Conserva los servidores existentes. Para Codex, el botón **Codex** copia la orden `codex mcp add` con la ruta de esta instalación. Revísala y ejecútala en una terminal. Los botones **Ruta** y **Node** permiten configurar un cliente manualmente.
3. Reconecta el cliente. Pídele que consulte `prisma_scene` y prepare una propuesta con `prisma_propose`. Una buena primera prueba es añadir una esfera roja de dos metros en la posición (0, 0, 1).
4. Si usas **Mercury**, escribe el encargo en **Cabina** y pulsa **Borrador**. El enlace de escritorio prepara el texto para enviarlo desde Mercury. Si el sistema no reconoce el enlace, copia el encargo con el botón contiguo y pégalo en el cliente.
5. Revisa la propuesta en Prisma y decide. El agente puede consultar el recibo para saber qué ocurrió. Pulsa **MCP activo** para desconectar.

La sesión escucha en la interfaz local y escribe una llave temporal en `~/.andromeda-prisma/mcp/llave.json`. Conserva privada esta carpeta. Solo una ventana puede compartir una misma carpeta MCP. Si utilizas `PRISMA_HOME`, vuelve a copiar la configuración del panel. Al cargar otro archivo se cierra la conexión. El puente por entrada y salida estándar intenta reconectarse cuando se vuelve a activar.

### Herramientas del agente

| Herramienta | Uso |
| --- | --- |
| `prisma_scene` | Leer una página del inventario y la revisión de partida `base`. |
| `prisma_inspect` | Consultar transformaciones y propiedades de un objeto. |
| `prisma_audit` | Comprobar la topología de una malla. |
| `prisma_geometry` | Obtener porciones acotadas de geometría. |
| `prisma_actions` | Consultar los esquemas exactos de las operaciones. |
| `prisma_propose` | Entregar un plan de hasta 96 pasos para revisión. |
| `prisma_status` | Consultar el estado y los nombres efectivos de la toma. |
| `prisma_withdraw` | Retirar una propuesta pendiente. |

Usa las unidades de Blender con Z hacia arriba. Las rotaciones se expresan en grados XYZ locales y los colores en hexadecimal sRGB. Al proponer por MCP incluye en el plan el campo `base` devuelto por `prisma_scene`. Si la propuesta queda obsoleta, vuelve a inspeccionar la escena y a planificar.

Las 18 operaciones disponibles son `primitive`, `mesh`, `path`, `text`, `light`, `camera`, `duplicate`, `transform`, `parent`, `aim`, `surface`, `modifier`, `visibility`, `keyframes`, `timeline`, `world`, `lens` y `frame`. La operación `camera` crea una cámara virtual de Blender. Solo el usuario puede autorizar la cámara física, elegir archivos, aprobar propuestas, guardar el proyecto o enviarlo a Engine mediante Prisma. Las herramientas MCP de Prisma excluyen la ejecución de código arbitrario.

## Modelo local

Elige **Modelo local** en la cabina para solicitar un plan sin cliente MCP. Necesitas un modelo instalado por separado y un servidor de confianza que acepte `POST /v1/chat/completions` con salida JSON en `127.0.0.1:11434`. El nombre de ejemplo es `qwen2.5-coder:1.5b`. Puedes usar Ollama con un modelo descargado, o llama.cpp escuchando en ese puerto con el alias correspondiente.

Escribe el nombre que tenga el modelo en tu servidor y pulsa **Generar**. Prisma muestra lo que va a enviar y te pide confirmar el encargo. El contexto de la escena se limita al fotograma actual y al nombre, tipo y posición de hasta ocho objetos seleccionados. Un modelo pequeño puede devolver un plan inválido. En ese caso, simplifica el encargo y repite la solicitud.

## Qué datos se comparten

El procesamiento del visor y el puente MCP son independientes. Con MCP activo, el cliente puede leer nombres, transformaciones y geometría de la escena, incluso de un personaje animado si está en la escena actual. El destino posterior de esa información depende del cliente y su proveedor. Revisa sus permisos y las demás herramientas que tenga habilitadas. Si necesitas mantener un proyecto en el equipo, utiliza las recetas o un servidor local que hayas configurado para trabajar sin servicios externos.
