# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate Lira.glb with the exact same armature, bind pose and morphs as in Blender."""

import json
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "scripts/startup/bl_app_templates_system"
STAGE = TEMPLATES / "Andromeda_Prisma/stage"
sys.path.insert(0, str(TEMPLATES))
from Andromeda_Prisma.performance import avatar, motion  # noqa: E402

assert bpy.app.background and "--factory-startup" in sys.argv and not bpy.data.filepath
scene, (rig, suit, face) = avatar.create()
for obj in (rig, suit, face):
    obj.select_set(True)
keys = {k.name.lower() for k in face.data.shape_keys.key_blocks}
assert {k.lower() for k in motion.FACE} <= keys
assert all(k.value == 0 for k in face.data.shape_keys.key_blocks if k.name != "Basis")
print("Actor", len(rig.data.bones), len(keys) - 1, len(suit.data.vertices), len(face.data.vertices))
spec = {}
for name, (p, q, parent) in avatar.skeleton().items():
    direction = (q - p).normalized()
    spec[name] = {"parent": parent, "axis": [round(v, 7) for v in (direction.x, direction.z, -direction.y)]}
(STAGE / "bind.json").write_text(json.dumps(spec, indent=2) + "\n", "utf-8")
assert bpy.ops.export_scene.gltf(
    filepath=str(STAGE / "Lira.glb"),
    use_selection=True,
    use_active_scene=True,
    export_format="GLB",
    export_animations=False,
    export_skins=True,
    export_morph=True,
    export_morph_normal=False,
    export_morph_tangent=False,
    export_yup=True,
    export_leaf_bone=False,
) == {"FINISHED"}
if "--" in sys.argv and "render" in sys.argv[sys.argv.index("--") + 1 :]:
    scene.render.resolution_percentage = 70
    scene.cycles.samples = 8
    scene.render.filepath = str(ROOT / "build/Lira.png")
    bpy.ops.render.render(write_still=True)
