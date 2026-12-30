# SPDX-License-Identifier: GPL-3.0-or-later
"""Small data language shared by the Blender UI, the file importer and MCP.

Only the JSON Schema subset generated here is accepted. Nothing in a proposal
is an RNA path, Python expression, filename, URL or command.
"""

import json
import math
import re
import unicodedata


class Invalid(ValueError):
    """A proposal can be fixed by the artist or agent."""


MAX_STEPS = 96
MAX_MESSAGE = 512 * 1024
MAX_GEOMETRY = 2_000_000
MAX_SCENE_OBJECTS = 4000
MAX_COPIES = 32


def number(low, high):
    return {"type": "number", "minimum": low, "maximum": high}


def count(low, high):
    return {"type": "integer", "minimum": low, "maximum": high}


def string(size):
    return {"type": "string", "minLength": 1, "maxLength": size}


def choice(*items):
    return {"type": "string", "enum": list(items)}


def sequence(item, minimum, maximum):
    return {"type": "array", "minItems": minimum, "maxItems": maximum, "items": item}


def record(fields, required=(), *, minimum=0):
    return {
        "type": "object",
        "properties": fields,
        "required": list(required),
        "additionalProperties": False,
        "minProperties": minimum,
    }


def vector(low=-10000, high=10000):
    return sequence(number(low, high), 3, 3)


NAME = {
    **string(60),
    "description": "Exact object name from prisma_scene or an earlier step; max 60 UTF-8 bytes.",
}
POINT = vector()
ROTATION = vector(-36000, 36000)
SCALE = vector(0.001, 1000)
COLOR = {"type": "string", "pattern": "^#[0-9A-Fa-f]{6}$", "description": "sRGB #RRGGBB"}
BOOL = {"type": "boolean"}
UNIT = number(0, 1)
SIZE = number(0.001, 1000)
FRAME = count(1, 36000)
POSE = {"location": POINT, "rotation": ROTATION, "scale": SCALE}
NEW = {"name": NAME, **POSE}
SHAPES = ("cube", "plane", "sphere", "icosphere", "cylinder", "cone", "torus", "empty")
MESHABLE = {"MESH", "CURVE", "FONT"}
ABLE = MESHABLE | {"LIGHT", "CAMERA", "EMPTY"}
ACTIONS = {}


def action(tag, description, fields, required=(), *, minimum=0):
    ACTIONS[tag] = {
        **record({"op": choice(tag), **fields}, ("op", *required), minimum=minimum),
        "description": description,
    }


action(
    "primitive",
    "New mesh centered on its origin. Size is diameter or side, depth is height. Torus size is the major diameter and tube is its minor radius. Empty creates a pivot.",
    {
        **NEW,
        "shape": choice(*SHAPES),
        "size": SIZE,
        "depth": SIZE,
        "tube": SIZE,
        "segments": count(3, 96),
        "smooth": BOOL,
    },
    ("name", "shape"),
)
action(
    "mesh",
    "Indexed local coordinates. Winding is counterclockwise from outside. Faces use zero-based indices.",
    {
        **NEW,
        "vertices": sequence(POINT, 3, 4096),
        "faces": sequence(sequence(count(0, 4095), 3, 32), 1, 8192),
        "smooth": BOOL,
    },
    ("name", "vertices", "faces"),
)
action(
    "path",
    "Polyline with a round bevel. Points are in local space.",
    {**NEW, "points": sequence(POINT, 2, 1024), "radius": SIZE, "closed": BOOL},
    ("name", "points"),
)
action(
    "text",
    "Editable Blender 3D text, centered, with the built-in font.",
    {**NEW, "body": string(160), "size": SIZE, "depth": number(0, 3), "bevel": number(0, 0.2)},
    ("name", "body"),
)
action(
    "light",
    "New point, area, spot or sun light. Power is in Blender units. Aim at a world point with target.",
    {
        **NEW,
        "kind": choice("AREA", "POINT", "SUN", "SPOT"),
        "energy": number(0, 100000),
        "color": COLOR,
        "size": SIZE,
        "target": POINT,
    },
    ("name", "kind", "location"),
)
action(
    "camera",
    "Create and activate a perspective camera. Target is a world point and lens is in mm.",
    {**NEW, "target": POINT, "lens": number(8, 300)},
    ("name", "location", "target"),
)
action(
    "duplicate",
    "Independent local copy of one object, without its animation. No automatic copying of children.",
    {**NEW, "source": NAME},
    ("name", "source"),
)
action(
    "transform",
    "Absolute local coordinates. Rotation uses XYZ Euler degrees. Offset adds a local displacement.",
    {"object": NAME, **POSE, "offset": POINT},
    ("object",),
    minimum=3,
)
action(
    "parent",
    "Parent to another object in the same take, preserving world position by default.",
    {"object": NAME, "parent": NAME, "keep_world": BOOL},
    ("object", "parent"),
)
action(
    "aim",
    "Orient local minus Z at a world-space point, with local Y up. For cameras and lights.",
    {"object": NAME, "target": POINT},
    ("object", "target"),
)
action(
    "surface",
    "Replace the object's material slots with one independent Principled BSDF. Never edits a shared material.",
    {
        "object": NAME,
        "color": COLOR,
        "metallic": UNIT,
        "roughness": UNIT,
        "emission": number(0, 50),
        "emission_color": COLOR,
        "label": NAME,
    },
    ("object", "color"),
)
action(
    "modifier",
    "Non-destructive mesh modifier. Bevel uses width and segments. Array uses count and relative offset. Mirror uses axis.",
    {
        "object": NAME,
        "kind": choice("bevel", "solidify", "subdivision", "mirror", "array", "weighted_normal"),
        "width": SIZE,
        "segments": count(1, 8),
        "levels": count(1, 3),
        "axis": choice("X", "Y", "Z"),
        "count": count(2, 24),
        "offset": vector(-100, 100),
    },
    ("object", "kind"),
)
action(
    "visibility",
    "Set viewport and render visibility in the new take.",
    {"object": NAME, "visible": BOOL},
    ("object", "visible"),
)
action(
    "keyframes",
    "Insert keyframes on local location, XYZ rotation (degrees) and/or scale, ordered by frame.",
    {
        "object": NAME,
        "keys": sequence(record({"frame": FRAME, **POSE}, ("frame",), minimum=2), 1, 120),
        "interpolation": choice("LINEAR", "BEZIER", "CONSTANT"),
    },
    ("object", "keys"),
)
action(
    "timeline",
    "Set scene frame range and optional integer fps.",
    {"start": FRAME, "end": FRAME, "fps": count(1, 120)},
    ("start", "end"),
)
action(
    "world",
    "Replace the world with a uniform background.",
    {"color": COLOR, "strength": number(0, 10)},
    ("color",),
)
action(
    "lens",
    "Activate a camera and optionally change its focal length, in mm.",
    {"object": NAME, "lens": number(8, 300)},
    ("object",),
)
action(
    "frame",
    "Set output dimensions in pixels. Does not render or choose an output path.",
    {"width": count(16, 7680), "height": count(16, 7680)},
    ("width", "height"),
)

SUMMARY = string(140)
REVISION = {"type": "string", "pattern": "^[a-f0-9]{32}$"}
STEPS = sequence({"oneOf": list(ACTIONS.values())}, 1, MAX_STEPS)
PLAN = record({"title": SUMMARY, "base": REVISION, "steps": STEPS}, ("title", "base", "steps"))


def safe_text(value):
    return (
        isinstance(value, str)
        and value == value.strip()
        and bool(value)
        and not any(
            unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} or c == "\u034f" for c in value
        )
    )


def _unique(items):
    out = {}
    for key, value in items:
        if key in out:
            raise Invalid("Hay claves JSON repetidas.")
        out[key] = value
    return out


def _invalid_float(_):
    raise Invalid("Número no finito.")


def loads(text, limit=MAX_MESSAGE):
    if len(text) > limit or len(text.encode("utf8", "surrogatepass")) > limit:
        raise Invalid("Mensaje demasiado grande.")
    try:
        # Limit nesting before calling a recursive decoder. Ignore string contents.
        quoted = escaped = False
        depth = 0
        for c in text:
            if quoted:
                if escaped:
                    escaped = False
                elif c == chr(92):
                    escaped = True
                elif c == '"':
                    quoted = False
            elif c == '"':
                quoted = True
            elif c in "[{":
                depth += 1
                if depth > 20:
                    raise Invalid("JSON demasiado anidado.")
            elif c in "]}":
                depth -= 1
        return json.loads(text, object_pairs_hook=_unique, parse_constant=_invalid_float)
    except (UnicodeError, ValueError, RecursionError) as e:
        raise Invalid(f"JSON no válido · {str(e)[:110]}") from e


def check(value, spec, where="plan"):
    def require(ok, message):
        if not ok:
            raise Invalid(f"{where} · {message}")

    if "oneOf" in spec:
        require(isinstance(value, dict), "falta una operación")
        tag = value.get("op")
        require(isinstance(tag, str) and tag in ACTIONS, "operación desconocida")
        return check(value, ACTIONS[tag], where)
    kind = spec["type"]
    if kind == "object":
        require(isinstance(value, dict), "se esperaba un objeto")
        missing = set(spec["required"]) - set(value)
        require(not missing, "faltan campos " + ", ".join(sorted(missing)))
        extra = set(value) - set(spec["properties"])
        require(not extra, "campos desconocidos " + ", ".join(sorted(map(str, extra)))[:90])
        require(len(value) >= spec.get("minProperties", 0), "faltan valores que cambiar")
        for key, sub in value.items():
            check(sub, spec["properties"][key], f"{where}.{key}")
    elif kind == "array":
        require(isinstance(value, list), "se esperaba una lista")
        require(
            spec["minItems"] <= len(value) <= spec["maxItems"],
            f"se esperan {spec['minItems']} a {spec['maxItems']} elementos",
        )
        for i, sub in enumerate(value):
            check(sub, spec["items"], f"{where}[{i}]")
    elif kind == "string":
        require(safe_text(value), "texto vacío, invisible o con espacios en los extremos")
        require(spec.get("minLength", 0) <= len(value) <= spec.get("maxLength", 1024), "longitud no válida")
        if spec is NAME:
            require(len(value.encode()) <= 60, "el nombre rebasa 60 bytes UTF-8")
        if "pattern" in spec:
            require(re.fullmatch(spec["pattern"], value), "formato no válido")
        if "enum" in spec:
            require(value in spec["enum"], "se esperaba " + ", ".join(spec["enum"]))
    elif kind in ("integer", "number"):
        require(
            type(value) is int or (kind == "number" and type(value) is float and math.isfinite(value)),
            "se esperaba un número finito de tipo " + kind,
        )
        require(
            spec["minimum"] <= value <= spec["maximum"],
            f"fuera del intervalo {spec['minimum']} a {spec['maximum']}",
        )
    elif kind == "boolean":
        require(type(value) is bool, "se esperaba true o false")
    else:
        raise RuntimeError(f"Esquema desconocido {kind}")
    return value


def validate(plan, objects):
    """Preflight an entire plan against a plain, immutable scene index."""
    check(plan, PLAN)
    if len(objects) > MAX_SCENE_OBJECTS:
        raise Invalid("La escena supera el límite para duplicar objetos.")
    kinds = {k: v["type"] for k, v in objects.items()}
    costs = {k: v.get("cost", 0) for k, v in objects.items()}
    parents = {k: v.get("parent") for k, v in objects.items()}
    copies = 0
    for index, step in enumerate(plan["steps"], 1):
        op = step["op"]
        name = step.get("name")
        ref = step.get("object") or step.get("source")

        def expect(ok, message, index=index, op=op):
            if not ok:
                raise Invalid(f"Paso {index} · {op} · {message}")

        if ref:
            expect(ref in kinds, f"no se encontró «{ref}»")
            expect(not objects.get(ref, {}).get("locked"), "objeto vinculado o protegido")
            expect(kinds[ref] in ABLE, "tipo de objeto incompatible")
        if name:
            expect(name not in kinds, f"«{name}» ya existe")
            expect(len(kinds) < MAX_SCENE_OBJECTS, "demasiados objetos")
            kinds[name] = {"light": "LIGHT", "camera": "CAMERA", "path": "CURVE", "text": "FONT"}.get(
                op, "MESH"
            )
            costs[name] = 0
            parents[name] = None
        if op == "primitive":
            shape = step["shape"]
            if shape == "empty":
                kinds[name] = "EMPTY"
            n = step.get("segments", 32)
            costs[name] = {
                "empty": 0,
                "cube": 6,
                "plane": 1,
                "cylinder": 3 * n,
                "cone": 2 * n,
                "icosphere": 1280,
                "sphere": n * n,
                "torus": n * n,
            }[shape]
            if "depth" in step:
                expect(shape in {"cone", "cylinder"}, "depth solo se aplica a cilindros o conos")
            if "segments" in step:
                expect(shape in {"cone", "cylinder", "sphere", "torus"}, "esta forma no usa segments")
            if "tube" in step:
                expect(shape == "torus", "tube solo se aplica al toroide")
            if shape == "torus":
                expect(
                    step.get("tube", step.get("size", 2) * 0.1) < step.get("size", 2) * 0.5,
                    "el tubo es demasiado ancho",
                )
        elif op == "mesh":
            vs = step["vertices"]
            seen = set()
            for face in step["faces"]:
                expect(
                    len(face) == len(set(face)) and max(face) < len(vs),
                    "índice de cara repetido o inexistente",
                )
                key = tuple(sorted(face))
                expect(key not in seen, "cara repetida")
                seen.add(key)
            costs[name] = sum(len(face) - 2 for face in step["faces"])
        elif op == "path":
            expect(
                not step.get("closed") or len(step["points"]) >= 3,
                "un trazado cerrado requiere tres puntos",
            )
            costs[name] = len(step["points"]) * 32
        elif op == "text":
            costs[name] = len(step["body"]) * 500
        elif op in ("light", "camera"):
            if "target" in step:
                expect(
                    "rotation" not in step and step["location"] != step["target"],
                    "usa un destino diferente de la posición, sin rotation",
                )
            if step.get("kind") == "SUN":
                expect(step.get("energy", 3) <= 100, "potencia solar excesiva")
        elif op == "duplicate":
            copies += 1
            expect(copies <= MAX_COPIES, "demasiadas copias")
            expect(not objects.get(ref, {}).get("complex"), "el origen tiene modificadores no acotados")
            kinds[name] = kinds[ref]
            parents[name] = parents.get(ref)
            costs[name] = max(1, costs[ref])
        elif op == "surface":
            expect(kinds[ref] in MESHABLE, "este objeto no admite materiales")
        elif op == "transform":
            expect(not ("location" in step and "offset" in step), "elige location u offset")
        elif op == "aim":
            expect(kinds[ref] in ("CAMERA", "LIGHT"), "se esperaba una cámara o luz")
        elif op == "lens":
            expect(kinds[ref] == "CAMERA", "se esperaba una cámara")
        elif op == "modifier":
            expect(kinds[ref] == "MESH", "el modificador necesita una malla")
            expect(not objects.get(ref, {}).get("complex"), "la malla ya tiene modificadores no acotados")
            kind = step["kind"]
            extras = {
                "bevel": {"width", "segments"},
                "solidify": {"width"},
                "array": {"count", "offset"},
                "mirror": {"axis"},
                "subdivision": {"levels"},
                "weighted_normal": set(),
            }
            expect(set(step) - {"object", "op", "kind"} <= extras[kind], "parámetro ajeno al modificador")
            factors = {
                "bevel": 4 + 6 * step.get("segments", 3),
                "solidify": 6,
                "array": step.get("count", 3),
                "mirror": 2,
                "subdivision": 4 ** step.get("levels", 1),
                "weighted_normal": 1,
            }
            costs[ref] = max(1, costs[ref]) * factors[kind]
        elif op == "keyframes":
            last = 0
            for key in step["keys"]:
                expect(key["frame"] > last, "ordena los fotogramas sin repetirlos")
                last = key["frame"]
        elif op == "parent":
            other = step["parent"]
            expect(other in kinds, "padre inexistente")
            parents[ref] = other
            seen = set()
            while other:
                expect(other not in seen, "dependencia circular")
                seen.add(other)
                other = parents.get(other)
        elif op == "timeline":
            expect(step["end"] >= step["start"], "rango invertido")
        elif op == "frame":
            expect(step["width"] * step["height"] <= 33_177_600, "la imagen supera 8K UHD")
        if name or op == "modifier":
            # Existing large scenes must stay usable for lights/materials.
            added = sum(max(0, v - objects.get(k, {}).get("cost", 0)) for k, v in costs.items())
            expect(added <= MAX_GEOMETRY, "demasiada geometría en una toma")
    return plan
