# SPDX-License-Identifier: GPL-3.0-or-later
"""The native 3D View sidebar. Drawing never starts a connection or changes a scene."""

import json
import textwrap
import time

import bpy

from . import inspection, recipes, runtime
from .runtime import BOX, MODEL, SERVER, settings, tr


def sections():
    return (
        ("STUDIO", tr("Cabina", "Studio"), "CONSOLE"),
        ("ACT", tr("Actuación", "Acting"), "ARMATURE_DATA"),
        ("TAKES", tr("Tomas", "Takes"), "SCENE_DATA"),
        ("ENGINE", "Engine", "EXPORT"),
        ("CONFIG", tr("Ajustes", "Setup"), "PREFERENCES"),
    )


def action(layout, op, text, icon="NONE", down=False, **props):
    button = layout.operator("prisma." + op, text=text, icon=icon, depress=down, translate=False)
    for key, value in props.items():
        setattr(button, key, value)
    return button


def para(ui, msg, width=30):
    col = ui.column(align=True)
    col.scale_y = 0.89
    for line in textwrap.wrap(str(msg), width=width) or [""]:
        col.label(text=line, translate=False)


def close(ui, kind, title, icon):
    row = ui.row(align=True)
    row.label(text=title, icon=icon, translate=False)
    action(row, "clear", "", "X", kind=kind)


def connection(ui):
    enabled = SERVER.enabled
    row = ui.row(align=True)
    row.scale_y = 1.04
    if enabled:
        status = tr("MCP activo", "MCP active") + f"  ·  {len(SERVER.clients)}"
    else:
        status = tr("Activar MCP", "Enable MCP")
    action(row, "toggle", status, "PLUGIN" if enabled else "UNLINKED", enabled)
    action(row, "copy", tr("Conexión", "Config"), "COPYDOWN", kind="json")


def pending(ui, st):
    p = BOX.active()
    if not p:
        return
    box = ui.box()
    items = BOX.pending()
    box.label(text=tr("Para revisar", "For review") + f"   ·   {len(items)}", icon="FILE_TICK")
    if len(items) > 1:
        grid = box.grid_flow(columns=5, align=True, row_major=True)
        for i, item in enumerate(items, 1):
            action(grid, "pick", str(i), down=item == p, receipt=item.receipt)
    para(box, p.plan["title"])
    box.label(text=p.client + "   ·   " + p.scene, icon="SCENE_DATA", translate=False)
    steps = p.plan["steps"]
    size = 4
    page = min(st.page, (len(steps) - 1) // size)
    row = box.row(align=True)
    row.prop(st, "expanded", text=tr("Detalles", "Details"), toggle=True, icon="PROPERTIES")
    action(row, "copy", "JSON", "COPYDOWN", kind="proposal", receipt=p.receipt)
    if len(steps) > size:
        box.prop(st, "page", text=tr("Página", "Page") + f"  0 – {(len(steps) - 1) // size}")
    for i in range(page * size, min(len(steps), (page + 1) * size)):
        para(box, f"{i + 1}. " + recipes.describe(steps[i], st.lang))
        if st.expanded:
            payload = json.dumps(steps[i], ensure_ascii=False, separators=(", ", " = "))
            para(box, payload[:400] + ("…" if len(payload) > 400 else ""))
    row = box.row(align=True)
    row.scale_y = 1.28
    action(row, "decide", tr("Crear toma", "New take"), "CHECKMARK", True, receipt=p.receipt, accept=True)
    action(row, "decide", tr("Descartar", "Dismiss"), "X", receipt=p.receipt)


def audit_box(ui, ctx, st):
    mesh = ctx.active_object if ctx.active_object and ctx.active_object.type == "MESH" else None
    row = ui.row(align=True)
    row.label(
        text=mesh.name if mesh else tr("Elige una malla", "Select a mesh"),
        icon="MESH_DATA",
        translate=False,
    )
    if mesh:
        row.label(text=f"{len(mesh.data.vertices):,} " + tr("vért.", "verts"))
    row = ui.row(align=True)
    row.enabled = mesh is not None
    action(row, "audit", tr("Auditar", "Audit"), "VIEWZOOM")
    action(row, "audit", tr("Con efectos", "Evaluated"), "MODIFIER", evaluated=True)
    if st.audit:
        data = json.loads(st.audit)
        box = ui.box()
        close(box, "audit", data["name"] + " · " + data["engine"], "MESH_DATA")
        labels = (
            tr("Vértices aislados", "Loose vertices"),
            tr("Aristas sueltas", "Wire edges"),
            tr("Bordes abiertos", "Boundaries"),
            tr("Aristas con 3+ caras", "Edges with 3+ faces"),
            tr("Caras degeneradas", "Degenerate faces"),
            "N-gons",
            tr("Valores no finitos", "Non-finite vertices"),
        )
        for key, label in zip(inspection.FIELDS, labels, strict=True):
            box.label(text=f"{label}   {data[key]:,}", icon="INFO" if data[key] else "CHECKMARK")
        action(box, "copy", tr("Copiar informe", "Copy report"), "COPYDOWN", kind="audit")


def studio(ui, ctx, st):
    pending(ui, st)
    box = ui.box()
    row = box.row(align=True)
    row.label(text=tr("Asistente", "Assistant"), icon="CONSOLE")
    row.enabled = not MODEL.process
    row.prop(st, "provider", text="")
    if MODEL.process:
        progress = int(time.monotonic() - MODEL.started)
        close(box, "model", tr("Generando", "Generating") + f"   ·   {progress} s", "TIME")
    else:
        line = box.row(align=True)
        line.scale_y = 1.25
        line.prop(st, "message", text="", placeholder=tr("Describe tu cambio…", "Describe your edit…"))
        if st.message:
            action(line, "clear", "", "X", kind="message")
        line = box.row(align=True)
        line.scale_y = 1.14
        prompt = line.row(align=True)
        prompt.enabled = bool(st.message.strip())
        title = tr("Borrador", "Draft") if st.provider == "MERCURY" else tr("Generar", "Generate")
        action(prompt, "request", title, "RIGHTARROW", bool(st.message.strip()))
        action(prompt, "copy", "", "COPYDOWN", kind="request")
        action(line, "recipe", "JSON", "PASTEDOWN", key="PASTE")
    if st.provider == "MERCURY":
        connection(box)
    else:
        box.prop(st, "model", text="")
    box = ui.box()
    box.label(text=tr("Recetas locales", "Local recipes"), icon="PRESET")
    grid = box.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
    grid.scale_y = 1.18
    for key, (es, en, icon) in recipes.LABELS.items():
        action(grid, "recipe", tr(es, en), icon, key=key)
    audit_box(ui.box(), ctx, st)
    ui.prop(st, "theme", text="", icon="COLOR")


def takes(ui, ctx, st):
    box = ui.box()
    box.label(text=tr("Escenas del archivo", "Project scenes"), icon="SCENE_DATA")
    for scene in bpy.data.scenes:
        row = box.row()
        current = scene == ctx.scene
        action(
            row,
            "scene",
            scene.name,
            "LAYER_ACTIVE" if current else "SCENE_DATA",
            current,
            target=scene.name,
        )
    row = box.row(align=True)
    action(row, "scene", tr("Vacía", "Empty"), "PLUS", mode="empty")
    action(row, "scene", tr("Planetario", "Orrery"), "WORLD", mode="example")
    if st.last_take:
        para(
            ui,
            tr("Guarda el archivo .blend para conservar las tomas.", "Save the .blend to keep your takes."),
        )
    if BOX.items:
        ui.label(text=tr("En esta sesión", "This session"), icon="TIME")
    for item in reversed(BOX.items.values()):
        box = ui.box()
        para(box, item.plan["title"])
        if item.status == "pending":
            action(box, "pick", tr("Revisar", "Review"), "FILE_TICK", receipt=item.receipt)
        else:
            label = {
                "accepted": tr("Creada", "Created"),
                "withdrawn": tr("Retirada", "Withdrawn"),
                "rejected": tr("Descartada", "Dismissed"),
            }[item.status]
            box.label(
                text=label + " · " + item.result.get("take", item.client),
                icon="CHECKMARK" if item.status == "accepted" else "X",
            )


def config(ui, ctx, st):
    ui.prop(st, "lang", text="")
    ui.prop(st, "theme", text="", icon="COLOR")
    box = ui.box()
    box.label(text="Mercury   ·   MCP", icon="PLUGIN")
    para(
        box,
        tr(
            "Copia la configuración en tu cliente y activa MCP cuando quieras compartir la escena.",
            "Copy the config into your client. Enable MCP when ready to share the scene.",
        ),
    )
    connection(box)
    row = box.row(align=True)
    for k, label in (("path", tr("Ruta", "Path")), ("command", "Node"), ("codex", "Codex")):
        action(row, "copy", label, kind=k)
    action(box, "copy", tr("Copiar escena", "Copy snapshot"), "COPYDOWN", kind="scene")
    box = ui.box()
    box.label(text=tr("Modelo local", "Local model"), icon="DESKTOP")
    box.prop(st, "model", text="")
    box.label(text="127.0.0.1:11434", icon="LOCKED")
    para(
        box,
        tr(
            "Usa un servidor compatible con OpenAI, por ejemplo Ollama.",
            "Use an OpenAI-compatible server such as Ollama.",
        ),
    )
    ui.label(text="Prisma 0.1   ·   Blender " + bpy.app.version_string, icon_value=runtime.icon())


class PRISMA_PT_cabin(bpy.types.Panel):
    bl_label = "Andromeda Prisma"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Prisma"
    bl_options = {"HIDE_HEADER"}
    bl_order = -15

    def draw(self, ctx):
        st = settings(ctx)
        ui = self.layout
        row = ui.row(align=True)
        row.scale_y = 1.22
        row.label(text="Andromeda Prisma", icon_value=runtime.icon())
        controls = row.row(align=True)
        controls.alignment = "RIGHT"
        if BOX.pending():
            action(controls, "panel", str(len(BOX.pending())), "FILE_TICK", True, section="STUDIO")
        action(controls, "panel", "", "PREFERENCES", st.section == "CONFIG", section="CONFIG")
        row = ui.row(align=True)
        row.scale_y = 1.17
        for i, (key, label, _) in enumerate(sections()[:-1]):
            if i < 3:
                row = row.split(factor=(0.23, 0.405, 0.49)[i], align=True)
            action(row, "panel", label, "NONE", key == st.section, section=key)
        ui.separator(factor=0.5)
        if st.alert:
            box = ui.box()
            close(box, "alert", tr("Aviso", "Notice"), "INFO")
            para(box, st.alert)
        if st.section == "ACT":
            from .performance.bpy_ui import draw

            draw(ui, ctx, st)
        elif st.section == "ENGINE":
            from .exchange import draw

            draw(ui, ctx, st)
        else:
            {"STUDIO": studio, "TAKES": takes, "CONFIG": config}[st.section](ui, ctx, st)


class PRISMA_MT_menu(bpy.types.Menu):
    bl_label = "Prisma"

    def draw(self, ctx):
        for key, label, icon in sections():
            action(self.layout, "panel", label, icon, section=key)
        self.layout.separator()
        action(self.layout, "scene", tr("Nuevo planetario", "New orrery"), "WORLD", mode="example")
        action(
            self.layout,
            "toggle",
            tr("Cerrar MCP", "Disable MCP") if SERVER.enabled else tr("Activar MCP", "Enable MCP"),
            "PLUGIN",
        )


def top_menu(self, ctx):
    self.layout.menu("PRISMA_MT_menu", text="Prisma")


def header(self, ctx):
    count = len(BOX.pending())
    self.layout.operator(
        "prisma.panel",
        text=f"Prisma  ·  {count}" if count else "Prisma",
        icon_value=runtime.icon(),
        depress=bool(count),
    )


CLASSES = PRISMA_PT_cabin, PRISMA_MT_menu
