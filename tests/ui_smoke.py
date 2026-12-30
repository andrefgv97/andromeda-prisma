# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional native UI exercise in a disposable Xvfb session, with ImageMagick screenshots."""

import os
import subprocess
import traceback
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/shots"
OUT.mkdir(exist_ok=True, parents=True)
assert not bpy.app.background and os.environ.get("PRISMA_UI_TEST") == "1"
assert not bpy.data.filepath and bpy.context.scene.name == "Planetario"
assert hasattr(bpy.context.window_manager, "prisma")
st = bpy.context.window_manager.prisma


def capture(name):
    print("UI", name, bpy.context.scene.name, st.section, st.alert, flush=True)
    assert not st.alert
    subprocess.run(["magick", "import", "-window", "root", str(OUT / (name + ".png"))], check=True)


def exercise():
    capture("01-studio")
    assert bpy.ops.prisma.recipe(key="RING") == {"FINISHED"}
    yield
    capture("02-review")
    assert bpy.ops.prisma.panel(section="TAKES") == {"FINISHED"}
    yield
    capture("03-takes")
    assert bpy.ops.prisma.panel(section="CONFIG") == {"FINISHED"}
    yield
    capture("04-config")
    st.lang = "en"
    for item in st.bl_rna.properties["theme"].enum_items:
        st.theme = item.identifier
    st.theme = "cosmico"
    st.lang = "es"
    assert bpy.ops.prisma.panel(section="ACT") == {"FINISHED"}
    assert bpy.ops.prisma.import_motion(filepath=str(Path(os.environ["PRISMA_TEST_CLIP"]))) == {"FINISHED"}
    assert bpy.ops.prisma.cast() == {"FINISHED"}
    bpy.context.scene.frame_set(41)
    yield
    capture("05-acting")
    assert bpy.ops.prisma.panel(section="ENGINE") == {"FINISHED"}
    yield
    capture("06-engine")
    print("PRISMA UI OK", flush=True)


steps = exercise()


def tick():
    try:
        next(steps)
        return 1.2
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(tick, first_interval=2.0)
