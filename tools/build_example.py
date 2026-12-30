# SPDX-License-Identifier: GPL-3.0-or-later
"""Make the editable demo. Run greeting.mjs first. Never reads user scenes."""

import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/startup/bl_app_templates_system"))
from Andromeda_Prisma.performance import bpy_ui, motion, retarget  # noqa: E402

if not (bpy.app.background and "--factory-startup" in sys.argv and not bpy.data.filepath):
    raise SystemExit("Se necesita --background --factory-startup y una sesión vacía.")
dist = ROOT / "dist"
clip = motion.load(dist / "Saludo.prisma.json")
assert len(clip["frames"]) == 145 and clip["duration"] == 6
scene, rig, masks = retarget.new_take(bpy.context.scene, clip)
del scene["prisma_base"]
for old in list(bpy.data.scenes):
    if old != scene:
        bpy.data.scenes.remove(old)
bpy.data.orphans_purge(do_recursive=True)
scene.frame_set(41)
assert len(rig.pose.bones) == 46 and len(masks[0].data.shape_keys.key_blocks) == 53
assert masks[0].data.shape_keys.key_blocks["mouthSmileLeft"].value > 0.3
bpy.context.window.workspace.name = "Prisma"
bpy_ui.frame_actor(scene)
for screen in bpy.data.screens:
    for area in screen.areas:
        for space in area.spaces:
            if space.type == "FILE_BROWSER" and space.params:
                space.params.directory = b"//"
bpy.context.preferences.filepaths.save_version = 0
assert not bpy.data.libraries and not bpy.data.texts and not bpy.utils.blend_paths()
assert "FINISHED" in bpy.ops.wm.save_as_mainfile(
    filepath=str(dist / "Lira.blend"), compress=True, relative_remap=False
)
print("Lira", len(bpy.data.actions), "actions", scene.frame_start, scene.frame_end, flush=True)
if "--" in sys.argv and "render" in sys.argv[sys.argv.index("--") + 1 :]:
    scene.render.filepath = str(dist / "Lira.png")
    bpy.ops.render.render(write_still=True)
