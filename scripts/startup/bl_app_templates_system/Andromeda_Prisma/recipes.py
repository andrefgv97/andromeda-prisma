# SPDX-License-Identifier: GPL-3.0-or-later
"""Editable deterministic examples, independent of agent or network availability."""

import math

from mathutils import Vector

from .inspection import revision
from .schema import Invalid

LABELS = {
    "RING": ("Corona orbital", "Orbital crown", "MESH_TORUS"),
    "LIGHT": ("Luz de estudio", "Studio lighting", "LIGHT_AREA"),
    "SPIN": ("Giro de 360°", "360° turn", "FILE_REFRESH"),
    "LENS": ("Retrato", "Portrait", "CAMERA_DATA"),
    "MERCURY": ("Oro y azogue", "Liquid gold", "MATSPHERE"),
    "COSMOS": ("Cristal violeta", "Violet crystal", "MATERIAL"),
    "NIGHT": ("Noche polar", "Polar night", "WORLD"),
    "FRAME": ("Plano cuadrado", "Square frame", "IMAGE_PLANE"),
}
# All labels summarize real operations. No special cases in the execution engine.


def reference(obj):
    if obj and obj.type in ("MESH", "FONT", "CURVE"):
        bounds = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
        return sum(bounds, Vector()) / 8, max(0.1, max(obj.dimensions) / 2)
    return Vector((0, 0, 0)), 1.0


def recipe(scene, obj, tag, lang="es"):
    center, r = reference(obj)
    where = list(center)
    in_scene = {o.name for o in scene.objects}

    def fresh(base):
        name = base
        for i in range(2, 10000):
            if name not in in_scene:
                return name
            name = f"{base} {i}"
        raise Invalid("Elige una escena con menos objetos.")

    def point(coords):
        return [round(x, 4) for x in center + Vector(coords) * max(r, 0.45)]

    if tag in {"RING", "LENS", "LIGHT"} and r > 100:
        raise Invalid("El objeto es demasiado grande para esta receta.")
    if tag == "RING":
        n = fresh("Aurora")
        steps = [
            {
                "op": "primitive",
                "shape": "torus",
                "name": n,
                "size": max(0.04, r * 2.88),
                "tube": max(0.004, r * 0.022),
                "segments": 88,
                "rotation": [22, -23, 8],
                "location": where,
            },
            {
                "op": "surface",
                "object": n,
                "color": "#a0fcff",
                "emission_color": "#35e3ff",
                "metallic": 0.65,
                "roughness": 0.2,
                "emission": 2.6,
            },
        ]
    elif tag == "LIGHT":
        steps = []
        for key, coords, color, energy in (
            ("Luz principal", (-3, -4, 4), "#ffe9d8", 490),
            ("Tinte", (3, -1, 2), "#64cfff", 235),
            ("Recorte", (-1, 3, 2), "#b489ff", 540),
        ):
            steps.append(
                {
                    "op": "light",
                    "kind": "AREA",
                    "name": fresh(key),
                    "location": point(coords),
                    "target": where,
                    "size": r * 2.2,
                    "energy": min(energy * max(0.3, r * r), 100000),
                    "color": color,
                }
            )
    elif tag == "LENS":
        steps = [
            {
                "op": "camera",
                "name": fresh("Retrato"),
                "location": point((3.7, -5.8, 2.8)),
                "target": where,
                "lens": 59,
            }
        ]
    elif tag == "NIGHT":
        steps = [
            {"op": "world", "color": "#3a2570", "strength": 0.45},
            {
                "op": "light",
                "kind": "SUN",
                "name": fresh("Boreal"),
                "color": "#77b5ff",
                "energy": 1.0,
                "location": [-3, -1, 8],
                "rotation": [30, -22, -36],
            },
        ]
    elif tag == "FRAME":
        steps = [{"op": "frame", "width": 1080, "height": 1080}]
    else:
        if obj is None:
            raise Invalid("Selecciona un objeto.")
        if tag == "SPIN":
            if obj.rotation_mode not in ("XYZ", "QUATERNION", "AXIS_ANGLE"):
                raise Invalid("La receta usa rotación XYZ.")
            start = [round(math.degrees(v), 5) for v in obj.matrix_basis.to_euler("XYZ")]
            end = [*start[:2], start[2] + 360]
            last = min(scene.frame_start + round(5 * scene.render.fps / scene.render.fps_base), 36000)
            steps = [
                {"op": "timeline", "start": max(1, scene.frame_start), "end": last - 1},
                {
                    "op": "keyframes",
                    "object": obj.name,
                    "interpolation": "LINEAR",
                    "keys": [
                        {"frame": max(1, scene.frame_start), "rotation": start},
                        {"frame": last, "rotation": end},
                    ],
                },
            ]
        elif tag in {"MERCURY", "COSMOS"}:
            gold = tag == "MERCURY"
            steps = [
                {
                    "op": "surface",
                    "object": obj.name,
                    "color": "#ffc370" if gold else "#8157ff",
                    "roughness": 0.24,
                    "metallic": 0.87 if gold else 0.38,
                    "emission": 0 if gold else 0.38,
                    "label": "Mercury" if gold else "Andromeda",
                }
            ]
        else:
            raise Invalid("Receta no disponible.")
    return {"title": LABELS[tag][lang != "es"], "base": revision(scene), "steps": steps}


def describe(step, lang="es"):
    target = step.get("name") or step.get("object", "")
    op = step["op"]
    labels = {
        "primitive": "Forma",
        "duplicate": "Copia",
        "camera": "Cámara",
        "surface": "Material",
        "world": "Mundo",
        "visibility": "Visibilidad",
        "modifier": "Modificador",
        "light": "Luz",
        "frame": "Resolución",
        "timeline": "Duración",
        "keyframes": "Animación",
        "aim": "Apuntar",
        "lens": "Óptica",
        "parent": "Vincular",
        "mesh": "Malla",
        "transform": "Transformar",
        "text": "Texto",
        "path": "Trazo",
    }
    title = labels.get(op, op) if lang == "es" else op.title()
    detail = {
        "timeline": f"{step.get('start')} – {step.get('end')}",
        "frame": f"{step.get('width')} × {step.get('height')}",
        "surface": step.get("color"),
        "world": step.get("color"),
        "modifier": step.get("kind"),
        "primitive": step.get("shape"),
        "light": step.get("kind"),
        "keyframes": str(len(step.get("keys", []))) + " ◆",
    }.get(op)
    return " · ".join(str(x) for x in (title, target, detail) if x)
