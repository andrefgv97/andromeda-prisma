# SPDX-License-Identifier: GPL-3.0-or-later
"""Integration checks. Run only in a clean --background --factory-startup session."""

import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/startup/bl_app_templates_system"))
from Andromeda_Prisma import engine, geometry, inbox, inspection, schema

assert bpy.app.background and not bpy.data.filepath and bpy.app.version[:2] == (5, 3)
scene = bpy.context.scene
box = inbox.Inbox()
cube = scene.objects["Cube"]
audit = inspection.audit(cube)
assert [audit[k] for k in inspection.FIELDS] == [0] * 7
assert audit["triangles"] == 12
assert tuple(audit[k] for k in inspection.FIELDS) == inspection.audit_python(cube.data)
print("Auditoría", audit["engine"])

data = bpy.data.meshes.new("Defectos")
data.from_pydata(
    [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (3, 0, 0), (5, 0, 0), (6, 0, 0)],
    [(5, 6)],
    [(0, 1, 2), (1, 0, 3), (0, 1, 4)],
)
bad = bpy.data.objects.new("Informe", data)
stats = inspection.audit(bad)
assert tuple(stats[k] for k in inspection.FIELDS) == (1, 1, 6, 1, 0, 0, 0), stats
assert inspection.audit_python(data) == tuple(stats[k] for k in inspection.FIELDS)
broken = geometry.shape_mesh("Degenerate", [(0, 0, 0), (1, 1, 1), (2, 2, 2)], [(0, 1, 2)])
assert inspection.audit_python(broken)[4] == 1
if hasattr(broken, "prisma_audit"):
    assert tuple(broken.prisma_audit()) == inspection.audit_python(broken)

base = inspection.revision(scene)
steps = [
    {"op": "primitive", "name": "Eje", "shape": "empty"},
    {"op": "primitive", "name": "Planeta", "shape": "sphere", "location": [1, 0, 0]},
    {"op": "parent", "object": "Planeta", "parent": "Eje"},
    {"op": "surface", "object": "Planeta", "color": "#7755ee", "metallic": 0.35, "emission": 0.01},
    {"op": "surface", "object": "Cube", "color": "#ffff00"},
    {"op": "modifier", "object": "Cube", "kind": "bevel", "segments": 2},
    {"op": "modifier", "object": "Cube", "kind": "weighted_normal"},
    {"op": "modifier", "object": "Planeta", "kind": "subdivision", "levels": 1},
    {
        "op": "keyframes",
        "object": "Eje",
        "interpolation": "LINEAR",
        "keys": [{"frame": 1, "rotation": [0, 0, 0]}, {"frame": 101, "rotation": [0, 0, 360]}],
    },
    {"op": "timeline", "start": 1, "end": 100, "fps": 25},
    {"op": "light", "name": "Rim", "kind": "AREA", "location": [2, -1, 4], "target": [0, 0, 0]},
    {"op": "camera", "name": "Lente", "lens": 35, "location": [4, -6, 4], "target": [0, 0, 0]},
    {"op": "lens", "object": "Lente", "lens": 40},
    {"op": "frame", "width": 640, "height": 360},
    {"op": "text", "name": "Leyenda", "body": "Órbita", "size": 0.2},
    {"op": "visibility", "object": "Leyenda", "visible": False},
    {
        "op": "mesh",
        "name": "Triángulo",
        "vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
        "faces": [[0, 1, 2]],
    },
    {"op": "duplicate", "source": "Triángulo", "name": "Vela"},
    {"op": "modifier", "object": "Vela", "kind": "solidify", "width": 0.02},
    {"op": "modifier", "object": "Vela", "kind": "array", "count": 3},
    {"op": "modifier", "object": "Triángulo", "kind": "mirror", "axis": "Y"},
    {"op": "transform", "object": "Vela", "offset": [0, 0, 2]},
    {"op": "path", "name": "Guía", "points": [[0, 0, 0], [0, 1, 0], [2, 2, 2]]},
    {"op": "aim", "object": "Rim", "target": [0, 0, 0.2]},
    {"op": "world", "color": "#223388", "strength": 0.25},
]
plan = {"base": base, "title": "Órbita", "steps": steps}
assert set(schema.ACTIONS) == {s["op"] for s in steps}
pending = box.submit(scene, plan, "Mercury")
assert box.submit(scene, plan, "Mercury") == pending
assert not bpy.data.objects.get("Planeta")
assert len(bpy.data.scenes) == 1
old_material = cube.active_material
cube.data.vertices[0].co.z += 1
try:
    box.decide(scene, pending.receipt, True)
    raise AssertionError("stale proposal")
except schema.Invalid:
    pass
cube.data.vertices[0].co.z -= 1
assert inspection.revision(scene) == base
assert box.decide(scene, pending.receipt, False).status == "rejected"
assert len(bpy.data.scenes) == 1
# Throw after actual Blender changes. Even unrelated unused data-blocks must survive.
before = set(engine.ids())
try:
    engine.make_take(
        scene, {**plan, "steps": [*steps, {"op": "aim", "object": "Lente", "target": [4, -6, 4]}]}
    )
    raise AssertionError("invalid aim should have rolled back")
except schema.Invalid as e:
    assert "destino" in str(e), str(e)
assert bpy.context.scene == scene and set(engine.ids()) == before
assert inspection.revision(scene) == base
pending = box.submit(scene, plan, "Mercury")
result = box.decide(scene, pending.receipt, True).report()
assert result["state"] == "accepted"
t = bpy.context.scene
assert t != scene and t.camera.data.lens == 40 and t.render.resolution_x == 640
assert t.objects["Planeta"].parent == t.objects["Eje"]
assert (
    inspection.audit(t.objects["Planeta"], True)["faces"] > inspection.audit(t.objects["Planeta"])["faces"]
)
assert (
    cube.active_material == old_material
    and cube.active_material != t.objects[result["names"]["Cube"]].active_material
)
assert cube.data != t.objects[result["names"]["Cube"]].data
assert not cube.modifiers and scene.camera != t.camera and scene.world != t.world
assert inspection.revision(scene) == base
t.frame_set(26)
assert abs(t.objects["Planeta"].matrix_world.translation.y - 1) < 1e-4
assert t.objects["Leyenda"].hide_render
assert len(box.pending()) == 0
# A second take using animated objects must not change the first one's keys.
t.frame_set(1)
revision = inspection.revision(t)
second = engine.make_take(
    t,
    {
        "base": revision,
        "title": "Segunda",
        "steps": [{"op": "keyframes", "object": "Eje", "keys": [{"frame": 50, "rotation": [0, 0, 5]}]}],
    },
)
assert (
    t.objects["Eje"].animation_data.action
    != bpy.context.scene.objects[second.names["Eje"]].animation_data.action
)
assert inspection.revision(t) == revision
print("All Blender engine tests passed", len(schema.ACTIONS), "operations")
