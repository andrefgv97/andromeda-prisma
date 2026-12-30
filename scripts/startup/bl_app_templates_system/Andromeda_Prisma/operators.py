# SPDX-License-Identifier: GPL-3.0-or-later
"""Operators exposed to the artist only. None is registered as an MCP tool."""

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlencode

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator

from . import inspection, planetarium, recipes, runtime, schema, transport
from .runtime import BOX, DIR, MODEL, SERVER, settings, tr


def mcp_config(style="json"):
    script = str(DIR / "bridge/prisma.mjs")
    node = shutil.which("node") or "node"
    cmd = [node, script]
    directory = transport.home()
    if directory != Path.home() / ".andromeda-prisma":
        cmd.extend(["--home", str(directory)])
    if style == "codex":
        prefix = ["codex", "mcp", "add", "prisma", "--"]
        return subprocess.list2cmdline(prefix + cmd) if os.name == "nt" else shlex.join(prefix + cmd)
    if style == "command":
        return subprocess.list2cmdline(cmd) if os.name == "nt" else shlex.join(cmd)
    if style == "path":
        return script
    return json.dumps(
        {"mcpServers": {"prisma": {"command": node, "args": cmd[1:]}}}, ensure_ascii=False, indent=2
    )


def prompt(text):
    if not schema.safe_text(text):
        raise schema.Invalid(tr("Escribe un encargo de una línea.", "Enter a single-line request."))
    return (
        tr(
            "En la conexión MCP prisma, consulta prisma_scene y prisma_actions. "
            "Prepara una propuesta con prisma_propose para que la revise en Blender. "
            "No ejecutes código ni modifiques archivos. Encargo del artista — ",
            "Use the prisma MCP connection. Read prisma_scene and prisma_actions. "
            "Prepare a plan via prisma_propose for review in Blender. Do not run code or modify files. Request — ",
        )
        + text
    )


def open_draft(text):
    # Local URI supported by Mercury. Opening it prepares an unsent draft.
    url = "mercury-arcana://nuevo?" + urlencode({"pedido": text})
    if len(url) > 7800:
        raise schema.Invalid("Encargo demasiado largo. Usa Copiar.")
    if os.name == "nt":
        os.startfile(url)
    elif sys.platform == "darwin":
        subprocess.Popen(["/usr/bin/open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        app = shutil.which("xdg-open")
        xdg = shutil.which("xdg-mime")
        if not app or (
            xdg
            and not subprocess.run(
                [xdg, "query", "default", "x-scheme-handler/mercury-arcana"], capture_output=True, timeout=3
            ).stdout.strip()
        ):
            raise schema.Invalid(
                tr("No se encontró Mercury. Copia el encargo.", "Mercury was not found. Copy the request.")
            )
        subprocess.Popen([app, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Guard:
    def execute(self, ctx):
        st = settings(ctx)
        st.alert = ""
        try:
            self.run(ctx, st)
            runtime.redraw()
            return {"FINISHED"}
        except Exception as exc:
            st.alert = str(exc)[:180]
            self.report({"WARNING"}, st.alert or type(exc).__name__)
            runtime.redraw()
            return {"CANCELLED"}


class PRISMA_OT_panel(Guard, Operator):
    bl_idname = "prisma.panel"
    bl_label = "Cabina de Prisma"
    bl_description = "Abre la cabina en la barra lateral de la Vista 3D"
    section: StringProperty()

    def run(self, ctx, st):
        if self.section:
            st.section = self.section
        if not any(a.type == "VIEW_3D" for a in ctx.screen.areas):
            raise schema.Invalid(tr("Abre una Vista 3D.", "Open a 3D Viewport."))
        runtime.focus_panel()


class PRISMA_OT_toggle(Guard, Operator):
    bl_idname = "prisma.toggle"
    bl_label = "Conexión MCP"
    bl_description = "Comparte datos de la escena con clientes MCP locales o cierra la conexión"

    def run(self, ctx, st):
        if SERVER.enabled:
            SERVER.stop()
        else:
            SERVER.start()

    def invoke(self, ctx, event):
        if SERVER.enabled:
            return self.execute(ctx)
        return ctx.window_manager.invoke_props_dialog(
            self,
            width=440,
            title=tr("Compartir esta escena por MCP", "Share this scene via MCP"),
            confirm_text=tr("Activar MCP", "Enable MCP"),
        )

    def draw(self, ctx):
        ui = self.layout
        ui.label(
            text=tr(
                "Los clientes locales podrán consultar objetos,", "Local clients can read object names,"
            ),
            icon="INFO",
        )
        ui.label(
            text=tr("materiales, luces, cámaras y geometría.", "materials, lights, cameras and geometry.")
        )
        ui.label(
            text=tr(
                "El proveedor del agente podría recibir esos datos.",
                "The agent's provider may receive that data.",
            )
        )
        ui.separator()
        ui.label(text=tr("Solo tú puedes aprobar una toma.", "Only you can approve a take."), icon="LOCKED")
        ui.label(text=tr("Al abrir otro archivo se desconecta.", "Opening another file disconnects MCP."))


class PRISMA_OT_copy(Guard, Operator):
    bl_idname = "prisma.copy"
    bl_label = "Copiar"
    bl_description = "Copia el texto en el portapapeles local"
    kind: StringProperty(default="json")
    receipt: StringProperty()

    def run(self, ctx, st):
        if self.kind == "proposal":
            value = json.dumps(BOX.get(self.receipt).plan, ensure_ascii=False, indent=2)
        elif self.kind == "scene":
            value = json.dumps(inspection.snapshot(ctx.scene, limit=100), ensure_ascii=False, indent=2)
        elif self.kind == "audit":
            value = st.audit
        elif self.kind == "request":
            value = prompt(st.message.strip())
        else:
            value = mcp_config(self.kind)
        ctx.window_manager.clipboard = value
        self.report({"INFO"}, tr("Copiado", "Copied"))


class PRISMA_OT_request(Guard, Operator):
    bl_idname = "prisma.request"
    bl_label = "Preparar propuesta"
    bl_description = "Mercury abre un borrador. El modo local pide una propuesta en 127.0.0.1"

    def run(self, ctx, st):
        if st.provider == "MERCURY":
            open_draft(prompt(st.message.strip()))
        elif MODEL.process:
            MODEL.cancel()
        else:
            MODEL.start(ctx.scene, ctx.selected_objects, st.message, st.model)

    def invoke(self, ctx, event):
        if MODEL.process or settings(ctx).provider == "MERCURY":
            return self.execute(ctx)
        return ctx.window_manager.invoke_props_dialog(
            self,
            width=430,
            title=tr("Pedir una propuesta local", "Request a local plan"),
            confirm_text=tr("Generar", "Generate"),
        )

    def draw(self, ctx):
        self.layout.label(text="127.0.0.1:11434 · " + settings(ctx).model, icon="DESKTOP")
        self.layout.label(
            text=tr(
                "Se comparte el encargo, el fotograma y la selección",
                "Sends prompt, current frame and selection",
            )
        )
        self.layout.label(
            text=tr(
                "(nombre, tipo y posición de hasta ocho objetos).",
                "(name, type and position of up to eight objects).",
            )
        )


class PRISMA_OT_recipe(Guard, Operator):
    bl_idname = "prisma.recipe"
    bl_label = "Probar receta"
    bl_description = "Prepara un plan local para revisión sin cambiar la escena"
    key: StringProperty()

    def run(self, ctx, st):
        if self.key == "PASTE":
            plan = schema.loads(ctx.window_manager.clipboard)
            if isinstance(plan, dict) and set(plan) == {"title", "steps"}:
                plan["base"] = inspection.revision(ctx.scene)
            item = BOX.submit(ctx.scene, plan, tr("Portapapeles", "Clipboard"))
        else:
            plan = recipes.recipe(ctx.scene, ctx.active_object, self.key, st.lang)
            item = BOX.submit(ctx.scene, plan, tr("Receta local", "Local recipe"))
        BOX.current = item.receipt
        st.page = 0
        st.section = "STUDIO"
        runtime.focus_panel()


class PRISMA_OT_pick(Guard, Operator):
    bl_idname = "prisma.pick"
    bl_label = "Revisar"
    receipt: StringProperty()

    def run(self, ctx, st):
        pending = BOX.get(self.receipt)
        if pending.status != "pending":
            raise schema.Invalid("La propuesta ya está cerrada.")
        BOX.current = self.receipt
        st.page = 0
        st.section = "STUDIO"


class PRISMA_OT_decide(Guard, Operator):
    bl_idname = "prisma.decide"
    bl_label = "Resolver propuesta"
    bl_options = {"UNDO"}
    receipt: StringProperty(options={"SKIP_SAVE"})
    accept: BoolProperty(default=False, options={"SKIP_SAVE"})

    def invoke(self, ctx, event):
        if not self.accept:
            return self.execute(ctx)
        return ctx.window_manager.invoke_props_dialog(
            self,
            width=460,
            title=tr("Crear una toma independiente", "Create an independent take"),
            confirm_text=tr("Crear toma", "Create take"),
        )

    def draw(self, ctx):
        ui = self.layout
        p = BOX.items.get(self.receipt)
        if p is not None:
            ui.label(text=p.plan["title"], icon="SCENE_DATA")
            ui.label(text=f"{p.client}   ·   {len(p.plan['steps'])} " + tr("operaciones", "operations"))
            ui.label(
                text=tr(
                    "La escena original seguirá disponible en Tomas.",
                    "The original scene will stay available in Takes.",
                )
            )
            ui.label(
                text=tr(
                    "Guarda el .blend para conservar ambas escenas.", "Save the .blend to keep both scenes."
                )
            )

    def run(self, ctx, st):
        item = BOX.decide(ctx.scene, self.receipt, self.accept)
        st.page = 0
        if self.accept:
            st.last_take = item.result["take"]
            st.section = "TAKES"
            st.audit = ""
            self.report({"INFO"}, item.result["take"])
        else:
            self.report({"INFO"}, tr("Propuesta descartada", "Proposal dismissed"))


class PRISMA_OT_scene(Guard, Operator):
    bl_idname = "prisma.scene"
    bl_label = "Cambiar de toma"
    bl_options = {"UNDO"}
    target: StringProperty()
    mode: StringProperty(default="switch")

    def run(self, ctx, st):
        if ctx.mode != "OBJECT":
            raise schema.Invalid(tr("Vuelve al modo Objeto.", "Return to Object Mode."))
        if self.mode == "example":
            scene = planetarium.new()
            runtime.frame_example(scene)
            st.section = "STUDIO"
        elif self.mode == "empty":
            scene = bpy.data.scenes.new(tr("Lienzo", "Canvas"))
            ctx.window.scene = scene
            for area in ctx.screen.areas:
                if area.type == "VIEW_3D":
                    space = area.spaces.active
                    space.overlay.show_overlays = True
                    space.region_3d.view_location = (0, 0, 0)
                    space.region_3d.view_perspective = "PERSP"
                    space.region_3d.view_distance = 8
            st.section = "STUDIO"
        else:
            scene = bpy.data.scenes.get(self.target)
            if not scene:
                raise schema.Invalid(
                    tr("La toma ya no está disponible.", "This take is no longer available.")
                )
            ctx.window.scene = scene
        st.audit = ""


class PRISMA_OT_audit(Guard, Operator):
    bl_idname = "prisma.audit"
    bl_label = "Auditar malla"
    bl_description = "Revisa la topología sin editar la malla"
    evaluated: BoolProperty(default=False)

    def run(self, ctx, st):
        st.audit = json.dumps(
            inspection.audit(ctx.active_object, self.evaluated), ensure_ascii=False, indent=2
        )


class PRISMA_OT_clear(Guard, Operator):
    bl_idname = "prisma.clear"
    bl_label = "Cerrar"
    kind: StringProperty()

    def run(self, ctx, st):
        if self.kind == "audit":
            st.audit = ""
        if self.kind == "message":
            st.message = ""
        if self.kind == "model":
            MODEL.cancel()


CLASSES = (
    PRISMA_OT_panel,
    PRISMA_OT_toggle,
    PRISMA_OT_copy,
    PRISMA_OT_request,
    PRISMA_OT_recipe,
    PRISMA_OT_pick,
    PRISMA_OT_decide,
    PRISMA_OT_scene,
    PRISMA_OT_audit,
    PRISMA_OT_clear,
)
