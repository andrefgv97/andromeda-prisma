# SPDX-License-Identifier: GPL-3.0-or-later
"""Lifecycle shared by the app template and the installable Blender extension."""

import atexit
import contextlib
import os
import time
from pathlib import Path

import bpy
import bpy.utils.previews
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty

from . import appearance
from .inbox import Inbox
from .local_model import LocalTask
from .performance.session import SESSION
from .transport import Server

BOX = Inbox()
SERVER = Server(BOX)
MODEL = LocalTask()
DIR = Path(__file__).parent
ICONS = None
APP_TEMPLATE = False
LAST = None
FIRST = True
OPEN = 0
LANG = os.environ.get("PRISMA_LANG", "es")[:2].lower()
PALETTE_ITEMS = [(k, v["name"]["es"], v["name"]["en"]) for k, v in appearance.PALETTES.items()]
ORIGINAL_PREFS = {}


def settings(ctx=None):
    return (ctx or bpy.context).window_manager.prisma


def tr(es, en):
    return en if settings().lang == "en" else es


def icon():
    return ICONS["brand"].icon_id if ICONS and "brand" in ICONS else 0


def redraw():
    wm = getattr(bpy.context, "window_manager", None)
    if wm:
        for w in wm.windows:
            for area in w.screen.areas:
                if area.type in ("VIEW_3D", "TOPBAR", "STATUSBAR"):
                    area.tag_redraw()


def apply_theme(state, ctx):
    if state.theme == "ORIGINAL":
        appearance.reset()
    else:
        appearance.apply(state.theme)
    redraw()


def switch_lang(state, ctx):
    # Blender-wide language only when the custom app has its own user configuration.
    if APP_TEMPLATE and os.environ.get("PRISMA_PROFILE") == "1":
        ctx.preferences.view.language = "es" if state.lang == "es" else "en_US"
    redraw()


class PRISMA_PG_Session(bpy.types.PropertyGroup):
    lang: EnumProperty(
        name="Idioma · Language",
        items=[("es", "Español", ""), ("en", "English", "")],
        default="en" if LANG == "en" else "es",
        options={"SKIP_SAVE"},
        update=switch_lang,
    )
    theme: EnumProperty(
        name="Tema",
        items=[("ORIGINAL", "Blender", ""), *PALETTE_ITEMS],
        options={"SKIP_SAVE"},
        update=apply_theme,
    )
    section: EnumProperty(
        name="Prisma",
        items=[
            ("STUDIO", "Cabina", ""),
            ("ACT", "Actuación", ""),
            ("TAKES", "Tomas", ""),
            ("CONFIG", "Ajustes", ""),
            ("ENGINE", "Engine", ""),
        ],
        options={"SKIP_SAVE"},
    )
    cast: EnumProperty(
        name="Personaje",
        items=[("LIRA", "Lira", ""), ("ACTIVE", "Selección activa", "Selected character")],
        options={"SKIP_SAVE"},
    )
    gain: FloatProperty(name="Expresión", min=0, max=2, default=1.0, precision=2, options={"SKIP_SAVE"})
    project: StringProperty(name="project.godot", subtype="FILE_PATH", options={"SKIP_SAVE"})
    asset: StringProperty(name="Recurso", maxlen=64, options={"SKIP_SAVE"})
    selection: BoolProperty(name="Solo selección", options={"SKIP_SAVE"})
    bake_colors: BoolProperty(
        name="Hornear color",
        description="Usa Cycles para convertir color base procedural en PNG de 1024 px, hasta ocho mallas con UV",
        default=True,
        options={"SKIP_SAVE"},
    )
    illumination: BoolProperty(name="Cámaras y luces", options={"SKIP_SAVE"})
    animated: BoolProperty(name="Animación", default=True, options={"SKIP_SAVE"})
    exchange_info: StringProperty(options={"SKIP_SAVE"})
    provider: EnumProperty(
        name="Asistente",
        items=[("MERCURY", "Mercury", ""), ("LOCAL", "Modelo local", "")],
        options={"SKIP_SAVE"},
    )
    message: StringProperty(name="Encargo", maxlen=1200, options={"SKIP_SAVE", "TEXTEDIT_UPDATE"})
    model: StringProperty(name="Modelo", default="qwen2.5-coder:1.5b", maxlen=100, options={"SKIP_SAVE"})
    expanded: BoolProperty(name="Detalles", default=False, options={"SKIP_SAVE"})
    page: IntProperty(name="Página", default=0, min=0, options={"SKIP_SAVE"})
    last_take: StringProperty(options={"SKIP_SAVE"})
    audit: StringProperty(options={"SKIP_SAVE"})
    alert: StringProperty(options={"SKIP_SAVE"})


def focus_panel(attempts=10):
    global OPEN
    OPEN = attempts
    screen = bpy.context.screen
    if screen:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.show_region_ui = True
                area.tag_redraw()


def frame_example(scene):
    if not scene.camera or not bpy.context.screen:
        return
    from mathutils import Vector

    for area in bpy.context.screen.areas:
        if area.type != "VIEW_3D":
            continue
        v = area.spaces.active
        v.region_3d.view_rotation = scene.camera.matrix_world.to_quaternion()
        v.region_3d.view_location = Vector((0, 0, 2.05)) + v.region_3d.view_rotation @ Vector((1.02, 0, 0))
        v.region_3d.view_distance = 6.7
        v.region_3d.view_perspective = "ORTHO"
        v.overlay.show_overlays = False
        v.shading.type = "SOLID"
        v.shading.light = "STUDIO"
        v.shading.studio_light = "paint.sl"
        v.shading.color_type = "MATERIAL"
        v.shading.background_type = "THEME"
        v.shading.show_cavity = True
        v.shading.cavity_type = "WORLD"
        v.shading.show_specular_highlight = True
        v.shading.show_object_outline = False
        v.show_region_ui = True
        v.show_region_toolbar = True
        v.show_gizmo = True


def close_agents():
    SESSION.stop(clear=True)
    SERVER.stop()
    MODEL.cancel()
    BOX.clear()


@persistent
def before_history(_):
    # An undo can invalidate pose channels even when the scene name stays the same.
    if SESSION.direct:
        with contextlib.suppress(OSError, ValueError):
            SESSION.monitor()


@persistent
def before_load(_):
    close_agents()


@persistent
def after_load(_):
    wm = getattr(bpy.context, "window_manager", None)
    if wm and hasattr(wm, "prisma"):
        st = wm.prisma
        st.last_take = st.alert = st.audit = st.message = ""
        st.asset = st.project = st.exchange_info = ""
        st.expanded = False
        st.page = 0
    if APP_TEMPLATE and not bpy.app.background:
        focus_panel()


def initialize_view():
    global FIRST
    if not FIRST:
        return
    FIRST = False
    st = settings()
    if APP_TEMPLATE:
        st.theme = appearance.desktop_palette()
        if os.environ.get("PRISMA_PROFILE") == "1":
            prefs = bpy.context.preferences.view
            ORIGINAL_PREFS["language"] = prefs.language
            ORIGINAL_PREFS.setdefault("show_splash", prefs.show_splash)
            prefs.show_splash = False
            switch_lang(st, bpy.context)
    focus_panel()


def timer():
    global LAST, OPEN
    if (
        not hasattr(bpy.context, "window_manager")
        or not bpy.context.window_manager
        or not bpy.context.scene
    ):
        return 0.25
    try:
        initialize_view()
        if OPEN and bpy.context.screen:
            OPEN -= 1
            for area in bpy.context.screen.areas:
                if area.type != "VIEW_3D":
                    continue
                region = next((r for r in area.regions if r.type == "UI"), None)
                if region and region.width > 10:
                    with contextlib.suppress(TypeError, ValueError, RuntimeError, AttributeError):
                        if region.active_panel_category != "Prisma":
                            region.active_panel_category = "Prisma"
                            area.tag_redraw()
                        if region.active_panel_category == "Prisma":
                            OPEN = 0
        if SESSION.tick():
            settings().section = "ACT"
            focus_panel()
        if SERVER.enabled:
            SERVER.tick()
        if MODEL.poll(bpy.context.scene, BOX):
            settings().alert = MODEL.error
            if not MODEL.error:
                settings().section = "STUDIO"
        marker = (
            BOX.generation,
            SESSION.generation,
            SERVER.enabled,
            tuple(SERVER.clients),
            MODEL.error,
            int(time.monotonic() - MODEL.started) if MODEL.process else None,
        )
        if marker != LAST:
            redraw()
            LAST = marker
    except Exception as e:
        if SERVER.enabled:
            SERVER.stop()
        settings().alert = f"{type(e).__name__} · {str(e)[:125]}"
        redraw()
        return 1.0
    if SESSION.direct:
        return 0.029
    return 0.055 if SERVER.enabled or OPEN or SESSION.process else 0.2 if MODEL.process else 0.45


def install(template):
    global APP_TEMPLATE, FIRST, ICONS, LAST
    APP_TEMPLATE = template
    if template and not bpy.app.background and os.environ.get("PRISMA_PROFILE") == "1":
        prefs = bpy.context.preferences.view
        ORIGINAL_PREFS["show_splash"] = prefs.show_splash
        prefs.show_splash = False
    atexit.register(close_agents)
    FIRST = True
    LAST = None
    bpy.types.WindowManager.prisma = bpy.props.PointerProperty(
        type=PRISMA_PG_Session, options={"SKIP_SAVE"}
    )
    bpy.app.handlers.load_pre.append(before_load)
    bpy.app.handlers.load_post.append(after_load)
    bpy.app.handlers.undo_pre.append(before_history)
    bpy.app.handlers.redo_pre.append(before_history)
    if not bpy.app.background:
        ICONS = bpy.utils.previews.new()
        ICONS.load("brand", str(DIR / "art/prisma.png"), "IMAGE")
        bpy.app.timers.register(timer, first_interval=0.05, persistent=True)


def uninstall():
    atexit.unregister(close_agents)
    global ICONS
    if bpy.app.timers.is_registered(timer):
        bpy.app.timers.unregister(timer)
    close_agents()
    for signal, func in [
        (bpy.app.handlers.load_pre, before_load),
        (bpy.app.handlers.load_post, after_load),
        (bpy.app.handlers.undo_pre, before_history),
        (bpy.app.handlers.redo_pre, before_history),
    ]:
        if func in signal:
            signal.remove(func)
    if ICONS is not None:
        bpy.utils.previews.remove(ICONS)
        ICONS = None
    appearance.reset()
    if hasattr(bpy.context, "preferences"):
        for key, value in ORIGINAL_PREFS.items():
            setattr(bpy.context.preferences.view, key, value)
    ORIGINAL_PREFS.clear()
    del bpy.types.WindowManager.prisma
