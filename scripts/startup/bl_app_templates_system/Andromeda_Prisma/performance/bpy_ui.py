# SPDX-License-Identifier: GPL-3.0-or-later
"""Artist-only controls. The MCP server has no route to the camera, relay or file picker."""

from pathlib import Path

import bpy
from bpy.props import IntProperty, StringProperty
from bpy_extras.io_utils import ImportHelper
from mathutils import Vector

from .. import runtime
from ..operators import Guard
from ..panels import action, para
from ..runtime import tr
from . import motion, retarget
from .session import SESSION


def frame_actor(scene):
    if not bpy.context.screen:
        return
    for area in bpy.context.screen.areas:
        if area.type != "VIEW_3D":
            continue
        space = area.spaces.active
        region = space.region_3d
        region.view_rotation = scene.camera.matrix_world.to_quaternion()
        region.view_location = Vector((0.84, 0, 2.46))
        region.view_distance = 5.94
        region.view_perspective = "ORTHO"
        space.overlay.show_overlays = False
        space.shading.type = "SOLID"
        space.shading.color_type = "MATERIAL"
        space.shading.light = "STUDIO"
        space.shading.studio_light = "paint.sl"
        space.shading.show_cavity = True
        space.shading.cavity_type = "WORLD"
        space.shading.show_object_outline = False
        space.show_region_ui = True


class PRISMA_OT_stage(Guard, bpy.types.Operator):
    bl_idname = "prisma.stage"
    bl_label = "Actuación"
    bl_description = "El visor se abre en un navegador local. Solo tú puedes activar la cámara"
    cmd: StringProperty()

    def run(self, ctx, st):
        if self.cmd == "OPEN":
            SESSION.start()
        elif self.cmd == "LINK" and SESSION.url:
            ctx.window_manager.clipboard = SESSION.url
            self.report(
                {"INFO"},
                tr("Enlace de sesión copiado. No lo compartas.", "Session link copied. Keep it private."),
            )
        elif self.cmd == "STOP":
            SESSION.stop()
        elif self.cmd == "FREEZE":
            SESSION.monitor()
        elif self.cmd == "CLEAR":
            SESSION.put(None)
        elif self.cmd == "PLAY":
            bpy.ops.screen.animation_play()
        elif self.cmd == "HOME":
            ctx.scene.frame_set(ctx.scene.frame_start)
        else:
            raise motion.MotionError("Opción de actuación no disponible.")


class PRISMA_OT_motion(Guard, bpy.types.Operator, ImportHelper):
    bl_idname = "prisma.import_motion"
    bl_label = "Importar actuación"
    bl_description = "Abre un JSON de Prisma o CSV de Mercury o Live Link Face"
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json;*.csv", options={"HIDDEN"})
    csv_fps: IntProperty(name="FPS · CSV", default=60, min=1, max=60)

    def run(self, ctx, st):
        data = motion.load(Path(self.filepath), self.csv_fps)
        SESSION.put(data)
        st.section = "ACT"
        runtime.focus_panel()


class PRISMA_OT_cast(Guard, bpy.types.Operator):
    bl_idname = "prisma.cast"
    bl_label = "Crear escena de actuación"
    bl_options = {"UNDO"}
    cmd: StringProperty(default="TAKE", options={"SKIP_SAVE"})

    def run(self, ctx, st):
        use_take = self.cmd == "TAKE"
        direct = self.cmd == "DIRECT"
        if direct and not SESSION.url:
            raise motion.MotionError("Abre el visor de Actuación.")
        if use_take and not SESSION.pending:
            raise motion.MotionError("Importa o envía una toma desde el visor.")
        if self.cmd not in ("TAKE", "ACTOR", "DIRECT"):
            raise motion.MotionError("Opción de actuación no disponible.")
        use_active = (direct or use_take) and st.cast == "ACTIVE"
        selected = ctx.active_object if use_active else None
        if use_active and not selected:
            raise motion.MotionError("Selecciona el personaje en la Vista 3D.")
        if SESSION.direct:
            SESSION.monitor()
        scene, arm, masks = retarget.new_take(
            ctx.scene, SESSION.pending if use_take else None, selected, st.gain
        )
        if selected is None:
            frame_actor(scene)
        if direct:
            SESSION.monitor(scene, arm, masks)
            if selected is not None:
                target = arm or masks[0]
                if ctx.view_layer.objects.get(target.name) == target:
                    ctx.view_layer.objects.active = target
        st.audit = ""
        st.last_take = scene.name
        st.section = "ACT"
        runtime.focus_panel()
        self.report({"INFO"}, scene.name)


CLASSES = (PRISMA_OT_stage, PRISMA_OT_motion, PRISMA_OT_cast)


def draw(ui, ctx, st):
    source = ui.box()
    source.label(text=tr("Vídeo y cámara", "Video and camera"), icon="CAMERA_DATA")
    row = source.row()
    row.scale_y = 1.34
    row.enabled = not SESSION.process or bool(SESSION.url)
    action(
        row,
        "stage",
        tr("Abrir visor local", "Open local stage") if row.enabled else tr("Preparando…", "Preparing…"),
        "WINDOW",
        True,
        cmd="OPEN",
    )
    if not SESSION.process:
        para(
            source,
            tr(
                "Abre un vídeo o graba tus gestos y envía la toma a Blender.",
                "Open a video or record gestures and send the take to Blender.",
            ),
        )
    if SESSION.url:
        row = source.row(align=True)
        action(row, "stage", tr("Copiar enlace", "Copy link"), "COPYDOWN", cmd="LINK")
        action(row, "stage", tr("Desconectar", "Disconnect"), "UNLINKED", cmd="STOP")
        if SESSION.direct:
            action(
                source, "stage", tr("Detener directo", "Stop live preview"), "RECORD_ON", True, cmd="FREEZE"
            )
        else:
            source.prop(st, "cast", text="")
            if st.cast == "ACTIVE":
                direct_label = tr("Copia en directo", "Live copy")
                source.label(
                    text=ctx.active_object.name
                    if ctx.active_object
                    else tr("Elige un personaje", "Select a character"),
                    icon="ARMATURE_DATA",
                    translate=False,
                )
            else:
                direct_label = tr("Nueva Lira en directo", "New live Lira")
            action(source, "cast", direct_label, "RECORD_OFF", cmd="DIRECT")
    else:
        action(source, "cast", tr("Crear a Lira", "Create Lira"), "ARMATURE_DATA", cmd="ACTOR")
    panel = ui.box()
    panel.label(text=tr("Movimiento", "Motion"), icon="ACTION")
    action(panel, "import_motion", tr("Abrir JSON o CSV", "Open JSON or CSV"), "FILE_FOLDER")
    if SESSION.pending is not None:
        sample = SESSION.pending
        row = panel.row(align=True)
        row.label(
            text=f"{sample['duration']:.2f} s  ·  {len(sample['frames'])} " + tr("muestras", "samples"),
            icon="TIME",
        )
        action(row, "stage", "", "X", cmd="CLEAR")
        if not SESSION.url or SESSION.direct:
            panel.prop(st, "cast", text="")
        if st.cast == "ACTIVE" and (not SESSION.url or SESSION.direct):
            panel.label(
                text=ctx.active_object.name
                if ctx.active_object
                else tr("Selecciona un modelo", "Select a model"),
                icon="RESTRICT_SELECT_OFF",
                translate=False,
            )
        panel.prop(st, "gain", text=tr("Expresión", "Expression"), slider=True)
        row = panel.row()
        row.scale_y = 1.34
        action(row, "cast", tr("Crear toma", "Create take"), "CHECKMARK", True, cmd="TAKE")
        para(
            panel,
            tr(
                "Se crea una escena aparte con curvas editables.",
                "Creates a new scene with editable curves.",
            ),
        )
    else:
        para(
            panel,
            tr(
                "Admite CSV de Mercury y Live Link Face. Selecciona los fps al importar.",
                "Supports Mercury and Live Link Face CSV. Select fps on import.",
            ),
        )
    if "prisma_expression_count" in ctx.scene:
        box = ui.box()
        n = ctx.scene["prisma_expression_count"]
        k = ctx.scene["prisma_bone_count"]
        box.label(
            text=f"{n} " + tr("gestos", "shapes") + f"  ·  {k} " + tr("huesos", "bones"),
            icon="SHAPEKEY_DATA",
        )
        row = box.row(align=True)
        action(row, "stage", "", "REW", cmd="HOME")
        playing = ctx.screen.is_animation_playing
        action(
            row,
            "stage",
            tr("Pausar", "Pause") if playing else tr("Reproducir", "Play"),
            "PAUSE" if playing else "PLAY",
            cmd="PLAY",
        )
        box.prop(ctx.scene, "frame_current", text=tr("Fotograma", "Frame"))
        action(box, "panel", tr("Enviar a Engine", "Send to Engine"), "EXPORT", section="ENGINE")
    ui.label(text=tr("Sin acceso del agente", "Independent from agents"), icon="LOCKED")
