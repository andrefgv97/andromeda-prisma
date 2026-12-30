# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the UI operators on a disposable project, from an actual application template."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
ap = next(sys.modules[m] for m in sys.modules if m.endswith(".Andromeda_Prisma.runtime"))
io = sys.modules[ap.__package__ + ".interchange"]
assert bpy.app.background and ap.APP_TEMPLATE and not bpy.data.filepath
ctx = bpy.context
state = ap.settings()
initial = ctx.scene
with tempfile.TemporaryDirectory(prefix="prisma-exchange-") as tmp:
    root = Path(tmp).resolve()
    config = root / "project.godot"
    config.write_text('config_version=5\n[application]\nconfig/name="Prueba"\n')
    script = ROOT / "tools/greeting.mjs"
    clip = root / "Saludo.prisma.json"
    clip.write_bytes(subprocess.check_output(["node", str(script)]))
    assert bpy.ops.prisma.import_motion(filepath=str(clip)) == {"FINISHED"}
    assert bpy.ops.prisma.cast() == {"FINISHED"}
    source = ctx.scene
    source.frame_set(41, subframe=0.25)
    mask = next(o for o in source.objects if o.type == "MESH" and o.data.shape_keys)
    mask["prueba_privacidad"] = "dato_que_debe_quedarse_en_prisma"
    assert all(not o.data.uv_layers for o in source.objects if o.type == "MESH" and not o.hide_get())
    state.project = str(config)
    state.asset = "Lira"
    assert bpy.ops.prisma.send_engine() == {"FINISHED"}, state.alert
    assert source.frame_current == 41 and abs(source.frame_subframe - 0.25) < 0.01
    file = root / "prisma/lira.glb"
    binary = io.load_glb(file)
    metadata = file.with_suffix(".prisma.json")
    doc = json.loads(metadata.read_bytes())
    assert doc["sha256"] == io.digest(binary)
    summary = doc["summary"]
    assert summary["meshes"] == 2 and summary["joints"] == 46 and summary["shapes"] == 52
    assert len(summary["animations"]) == 1 and summary["generated_uv"] > 0
    assert doc["timeline"] == {"fps": 30, "first": 1, "last": 181}
    content, _ = io.inspect_glb(binary)
    assert "cameras" not in content and b"dato_que_debe" not in binary
    assert "Calíope".encode() not in binary and str(root).encode() not in binary
    assert all("TEXCOORD_0" in p["attributes"] for m in content["meshes"] for p in m["primitives"])
    assert all(not o.data.uv_layers for o in source.objects if o.type == "MESH" and not o.hide_get())
    assert bpy.ops.prisma.send_engine() == {"CANCELLED"}
    assert io.load_glb(file) == binary
    assert bpy.ops.prisma.send_engine(expected=doc["sha256"], resource=str(file)) == {"FINISHED"}
    assert source.frame_current == 41 and len(initial.objects) == 107
    fresh = metadata.read_bytes()
    metadata.write_bytes(b'{"schema":"wrong"}')
    assert bpy.ops.prisma.from_engine(filepath=str(file)) == {"CANCELLED"}
    assert ctx.scene == source and len(bpy.data.scenes) == 2
    metadata.write_bytes(fresh)
    assert bpy.ops.prisma.from_engine(filepath=str(file)) == {"FINISHED"}, state.alert
    imported = ctx.scene
    assert imported != source and imported["prisma_base"] == source.name
    assert imported.frame_end - imported.frame_start == 180
    assert len(next(o for o in imported.objects if o.type == "ARMATURE").data.bones) == 46
    keys = next(o for o in imported.objects if o.type == "MESH" and o.data.shape_keys).data.shape_keys
    imported.frame_set(40)
    assert len(keys.key_blocks) == 53 and keys.key_blocks["mouthSmileLeft"].value > 0.3
    assert source.frame_current == 41
    ctx.window.scene = initial
    bpy.ops.object.select_all(action="DESELECT")
    state.asset = "Selección"
    state.selection = True
    state.animated = False
    assert bpy.ops.prisma.send_engine() == {"CANCELLED"}
    chosen = initial.objects["Calíope"]
    chosen.select_set(True)
    ctx.view_layer.objects.active = chosen
    assert bpy.ops.prisma.send_engine() == {"FINISHED"}, state.alert
    static = io.load_glb(root / "prisma/seleccion.glb")
    selected, _ = io.inspect_glb(static)
    assert not selected.get("animations") and len(selected["meshes"]) == 1
    assert b"Astrotraje" not in static and b"dato_que_debe" not in static
    state.selection = False
    state.asset = "Planetario"
    state.illumination = True
    before = set(sys.modules[ap.__package__ + ".engine"].ids())
    assert bpy.ops.prisma.send_engine() == {"FINISHED"}, state.alert
    assert before == set(sys.modules[ap.__package__ + ".engine"].ids())
    world, data = io.inspect_glb(io.load_glb(root / "prisma/planetario.glb"))
    assert len(world["images"]) == 3
    for image in world["images"]:
        assert image["mimeType"] == "image/png"
        start = world["bufferViews"][image["bufferView"]]["byteOffset"]
        assert data[start : start + 8] == b"\x89PNG\r\n\x1a\n"
    assert len(world["meshes"]) > 20 and world["cameras"]
    lamps = world["extensions"]["KHR_lights_punctual"]["lights"]
    assert len(lamps) == 5 and all(lamp["type"] == "spot" for lamp in lamps)
    assert all(o.data.type == "AREA" for o in initial.objects if o.type == "LIGHT")
    assert not world.get("animations")
    print("PRISMA EXCHANGE OK", summary, "Planetario", len(world["meshes"]))
