# SPDX-License-Identifier: GPL-3.0-or-later
"""Map the eight Andromeda Linux schemes onto Blender's gamma-space UI colors."""

import configparser
import json
import os
import sys
from pathlib import Path

import bpy

PALETTES = json.loads((Path(__file__).parent / "themes/palettes.json").read_text(encoding="utf8"))
AREAS = (
    "view_3d",
    "graph_editor",
    "file_browser",
    "nla_editor",
    "dopesheet_editor",
    "image_editor",
    "sequence_editor",
    "properties",
    "text_editor",
    "node_editor",
    "outliner",
    "info",
    "preferences",
    "console",
    "clip_editor",
    "topbar",
    "statusbar",
    "spreadsheet",
)
initial = {}


def desktop_palette():
    requested = os.environ.get("PRISMA_THEME")
    if requested in PALETTES:
        return requested
    if sys.platform.startswith("linux"):
        path = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "kdeglobals"
        try:
            settings = configparser.ConfigParser(interpolation=None, strict=False)
            settings.read(path, encoding="utf8")
            name = settings.get("General", "ColorScheme", fallback="")
            for key, p in PALETTES.items():
                if name == p["kde"]:
                    return key
        except (OSError, UnicodeError, configparser.Error):
            pass
    return "cosmico"


def rgb(hex_):
    return tuple(int(hex_[i : i + 2], 16) / 255 for i in (1, 3, 5))


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b, strict=True))


def owner(theme, field):
    parts = field.split(".")
    for name in parts[:-1]:
        theme = getattr(theme, name, None)
    return theme, parts[-1]


def change(field, value, alpha=1):
    ob, key = owner(bpy.context.preferences.themes[0], field)
    if ob is None or not hasattr(ob, key):
        return
    prop = ob.bl_rna.properties[key]
    if field not in initial:
        prev = getattr(ob, key)
        initial[field] = tuple(prev) if getattr(prop, "is_array", False) else prev
    if isinstance(value, tuple) and prop.array_length == 4:
        value = (*value, alpha)
    setattr(ob, key, value)


def reset():
    if not initial or not hasattr(bpy.context, "preferences"):
        return
    for path, val in initial.items():
        ob, key = owner(bpy.context.preferences.themes[0], path)
        if ob is not None:
            setattr(ob, key, val)
    initial.clear()


def apply(theme_id):
    palette = PALETTES[theme_id]
    p = {key: rgb(v) for key, v in palette.items() if isinstance(v, str) and v.startswith("#")}
    text = p["text"]
    bright = p["selected"]
    dark = sum(p["view"]) < 1.5
    calm = (0.055, 0.055, 0.083) if dark else (0.966, 0.968, 0.981)
    # Keep a quiet working area behind geometry even in the saturated desktop themes.
    bg = mix(p["view"], calm, 0.42)
    surface = mix(p["window"], calm, 0.52)
    card = mix(p["surface"], calm, 0.54)

    button = mix(p["button"], calm, 0.33)
    stroke = mix(card, text, 0.105)
    fill = p["selection"]
    accent = p["accent"]
    highlight = p["highlight"]
    for area in AREAS:
        shade = bg if area in ("topbar", "statusbar", "outliner", "text_editor", "console") else surface
        change(area + ".space.back", shade)
        change(area + ".space.header", bg if area in ("topbar", "statusbar") else surface)
        change(area + ".space.text", text)
        change(area + ".space.text_hi", text)
    for field, value in {
        "editor_border": bg,
        "editor_outline": mix(bg, card, 0.5),
        "editor_outline_active": stroke,
        "panel_header": card,
        "panel_title": text,
        "panel_text": text,
        "panel_back": card,
        "panel_sub_back": surface,
        "panel_outline": stroke,
        "panel_active": accent,
        "link": highlight,
        "widget_text_cursor": highlight,
        "icon_scene": p["muted"],
        "icon_collection": mix(highlight, text, 0.45),
        "icon_object": mix(accent, text, 0.52),
        "icon_object_data": highlight,
        "icon_modifier": mix(accent, text, 0.55),
        "icon_shading": p["alert"],
    }.items():
        change("user_interface." + field, value)
    change("user_interface.panel_roundness", 0.38)
    change("user_interface.icon_saturation", 1.0)
    for ob in bpy.context.preferences.themes[0].user_interface.bl_rna.properties:
        key = ob.identifier
        if not key.startswith("wcol_") or key == "wcol_state":
            continue
        inner = button
        if key in (
            "wcol_menu_back",
            "wcol_pie_menu",
            "wcol_text",
            "wcol_num",
            "wcol_numslider",
            "wcol_tooltip",
        ):
            inner = bg
        if key in (
            "wcol_list_item",
            "wcol_tab",
            "wcol_box",
            "wcol_pulldown",
            "wcol_menu_item",
            "wcol_toolbar_item",
        ):
            inner = surface
        item = highlight if key in ("wcol_numslider", "wcol_progress") else text
        for attr, color in {
            "inner": inner,
            "inner_sel": fill,
            "text": text,
            "text_sel": bright,
            "outline": stroke,
            "outline_sel": accent,
            "item": item,
        }.items():
            change("user_interface." + key + "." + attr, color)
        change("user_interface." + key + ".roundness", 0.43)
    for attr, color in {
        "sidebars.back": surface,
        "sidebars.tab_back": bg,
        "channels.back": surface,
        "channels.text": text,
        "channels.text_selected": bright,
        "scrubbing.back": surface,
        "scrubbing.text": text,
    }.items():
        change("regions." + attr, color)
    for name, val in {
        "object_active": highlight,
        "object_selected": mix(highlight, accent, 0.55),
        "vertex_select": highlight,
        "face_select": accent,
        "edge_select": highlight,
        "grid": mix(bg, text, 0.19),
        "grid_major": mix(bg, text, 0.26),
        "light": p["muted"],
        "camera": p["muted"],
        "wire": mix(text, bg, 0.75),
    }.items():
        change("view_3d." + name, val, 0.24 if name == "face_select" else 1.0)
    change("view_3d.space.gradients.background_type", "RADIAL")
    change("view_3d.space.gradients.high_gradient", mix(card, accent, 0.13))
    change("view_3d.space.gradients.gradient", bg)
    change("outliner.selected_highlight", mix(bg, fill, 0.72))
    change("outliner.active", mix(bg, accent, 0.58))
    change("outliner.active_object", highlight)
    change("outliner.selected_object", mix(fill, highlight, 0.45))
    change("outliner.row_alternate", card, 0.35)
    change("common.anim.playhead", highlight)
    change("common.anim.channels", card)
    change("common.anim.keyframe", p["muted"])
    change("common.anim.keyframe_selected", highlight)
    change("dopesheet_editor.grid", stroke)
    change("graph_editor.grid", stroke)
