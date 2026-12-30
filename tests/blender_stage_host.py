# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated Blender fixture for acting_stage.py. It never opens a real camera."""

import os
import sys
import time
from pathlib import Path

import bpy

base = Path(os.environ["PRISMA_HOME"]).resolve()
assert base.name.startswith("prisma-stage-") and bpy.app.background and not bpy.data.filepath
runtime = next(sys.modules[m] for m in sys.modules if m.endswith(".Andromeda_Prisma.runtime"))
session = runtime.SESSION
original = bpy.context.scene
assert len(original.objects) == 107 and not runtime.SERVER.enabled
try:
    session.start(launch=False)
    deadline = time.monotonic() + 380
    started = False
    count = 0
    while time.monotonic() < deadline and not (base / "stop").exists():
        session.tick()
        if session.url and not started:
            assert bpy.ops.prisma.cast(cmd="DIRECT") == {"FINISHED"}
            (base / "ready.tmp").write_text(session.url, "ascii")
            (base / "ready.tmp").rename(base / "ready")
            started = True
        if session.direct and not (base / "live").exists():
            keys = session.direct.masks[0].data.shape_keys.key_blocks
            if keys["mouthSmileLeft"].value > 0.3:
                (base / "live").touch()
        if session.pending:
            doc = session.pending
            assert bpy.ops.prisma.cast(cmd="TAKE") == {"FINISHED"}
            take = bpy.context.scene
            assert take != original and len(original.objects) == 107
            assert take["prisma_bone_count"] or take["prisma_expression_count"]
            count += 1
            if count == 1:
                assert doc["duration"] == 6 and len(doc["frames"]) == 145
                assert take["prisma_expression_count"] == 52
                assert take.frame_end - take.frame_start == 180
                take.frame_set(41)
                mask = next(o for o in take.objects if o.type == "MESH" and o.data.shape_keys)
                assert mask.data.shape_keys.key_blocks["mouthSmileLeft"].value > 0.3
            print("Toma recibida", count, doc["duration"], len(doc["frames"]), flush=True)
            session.put(None)
            (base / str(count)).touch()
        time.sleep(0.01)
    assert (base / "stop").exists() and count >= 1
finally:
    session.stop(clear=True)
