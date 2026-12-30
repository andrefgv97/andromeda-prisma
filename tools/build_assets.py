# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the self-contained template from a factory session. No user preferences or assets."""

import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "scripts/startup/bl_app_templates_system"
PKG = TEMPLATES / "Andromeda_Prisma"
sys.path.insert(0, str(TEMPLATES))

from Andromeda_Prisma import planetarium, runtime  # noqa: E402

if not (bpy.app.background and "--factory-startup" in sys.argv and not bpy.data.filepath):
    raise SystemExit("Se necesita --background --factory-startup y una sesión vacía.")

scene = planetarium.new()
for old in list(bpy.data.scenes):
    if old != scene:
        bpy.data.scenes.remove(old)
bpy.data.orphans_purge(do_recursive=True)
bpy.context.window.workspace.name = "Prisma"
runtime.frame_example(scene)
for screen in bpy.data.screens:
    for area in screen.areas:
        for space in area.spaces:
            if space.type == "FILE_BROWSER" and space.params:
                space.params.directory = b"//"
scene.render.filepath = "//render/Planetario"
bpy.context.preferences.filepaths.save_version = 0
assert not bpy.data.libraries and not bpy.data.texts and not bpy.utils.blend_paths()
assert "FINISHED" in bpy.ops.wm.save_as_mainfile(
    filepath=str(PKG / "startup.blend"), compress=True, relative_remap=False
)
print("Planetario", len(scene.objects), "objects", scene.frame_end, "frames")
