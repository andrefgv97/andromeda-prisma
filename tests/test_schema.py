# SPDX-License-Identifier: GPL-3.0-or-later
import importlib.util
from pathlib import Path

import pytest

# Exercise the data language without importing Blender or its Python runtime.
path = (
    Path(__file__).resolve().parents[1]
    / "scripts/startup/bl_app_templates_system/Andromeda_Prisma/schema.py"
)
spec = importlib.util.spec_from_file_location("prisma_schema", path)
schema = importlib.util.module_from_spec(spec)
spec.loader.exec_module(schema)

BASE = "0123456789abcdef" * 2
CUBE = {"Cube": {"type": "MESH", "cost": 24}}


def check(*steps):
    return schema.validate({"title": "Prueba", "base": BASE, "steps": list(steps)}, CUBE)


def test_plan():
    assert check(
        {"op": "primitive", "name": "Luna", "shape": "sphere"},
        {"op": "surface", "object": "Luna", "color": "#e8fbf8"},
        {"op": "keyframes", "object": "Luna", "keys": [{"frame": 1, "scale": [2, 1, 1]}]},
    )
    assert len(schema.ACTIONS) >= 15


@pytest.mark.parametrize(
    "bad",
    [
        {"op": "python", "code": "pass"},
        {"op": "mesh", "name": "A", "vertices": [[0, 0, 0]] * 3, "faces": [[0, 1, 3]]},
        {"op": "mesh", "name": "A", "vertices": [[0, 0, 0]] * 3, "faces": [[0, 1, 1]]},
        {"op": "primitive", "shape": "sphere", "name": "Cube"},
        {"op": "primitive", "shape": "sphere", "name": "Hidden\u202enote"},
        {"op": "text", "name": "Label", "body": "   "},
        {"op": "light", "name": "Sun", "kind": "SUN", "location": [0, 0, 2], "energy": 99999},
        {"op": "visibility", "object": "Cube", "visible": 1},
        {"op": "transform", "object": "Cube", "location": [1, 2, float("nan")]},
        {"op": "transform", "object": "Cube", "location": [1, True, 2]},
        {"op": "transform", "object": "Cube", "offset": [1, 2]},
        {"op": "transform", "object": "Cube"},
        {"op": "surface", "object": "No existe", "color": "#123456"},
        {"op": "modifier", "object": "Cube", "kind": "array", "count": 50},
        {"op": "modifier", "object": "Cube", "kind": "mirror", "levels": 2},
        {"op": "lens", "object": "Cube", "lens": 50},
        {"op": "camera", "name": "C", "location": [0, 0, 0], "target": [0, 0, 0]},
        {"op": "camera", "name": "C", "location": [1, 1, 1], "target": [0, 0, 0], "path": "relative"},
        {"op": "timeline", "start": 10, "end": 1},
        {"op": "timeline", "start": 1, "end": 2, "fps": True},
        {"op": "frame", "width": 8192, "height": 16},
        {"op": "parent", "object": "Cube", "parent": "Cube"},
        {"op": "keyframes", "object": "Cube", "keys": [{"frame": 1}]},
        {"op": "keyframes", "object": "Cube", "keys": [{"frame": 1, "scale": [1] * 3}] * 2},
        {"op": "surface", "object": "Cube", "color": "blue"},
        {"op": {}},
        [],
        None,
    ],
)
def test_reject(bad):
    with pytest.raises(schema.Invalid):
        check(bad)


def test_cycles_and_limits():
    with pytest.raises(schema.Invalid):
        check(
            {"op": "duplicate", "source": "Cube", "name": "B"},
            {"op": "parent", "object": "B", "parent": "Cube"},
            {"op": "parent", "object": "Cube", "parent": "B"},
        )
    with pytest.raises(schema.Invalid):
        check(*([{"op": "modifier", "object": "Cube", "kind": "array", "count": 20}] * 5))
    with pytest.raises(schema.Invalid):
        check(*([{"op": "frame", "width": 500, "height": 500}] * 97))


@pytest.mark.parametrize(
    "data", ['{"x":1,"x":2}', "{", "NaN", "[Infinity]", "[" * 2000 + "]" * 2000, " " * 600000]
)
def test_json_rejects_ambiguous_or_oversized(data):
    with pytest.raises(schema.Invalid):
        schema.loads(data)
