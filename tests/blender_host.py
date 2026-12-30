# SPDX-License-Identifier: GPL-3.0-or-later
"""Short-lived test host. The file signals belong only to this fixture, never the app."""

import sys
import time
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/startup/bl_app_templates_system"))
from Andromeda_Prisma import inbox, inspection, transport

box = inbox.Inbox()
srv = transport.Server(box)
scene = bpy.context.scene
before = inspection.revision(scene)
folder = transport.home()
assert folder.name.startswith("prisma-test-"), "Use a disposable PRISMA_HOME"
try:
    srv.start()
    print("READY", flush=True)
    until = time.monotonic() + 75
    while time.monotonic() < until and not (folder / "stop").exists():
        srv.tick()
        if (folder / "approve").exists() and box.active():
            assert not bpy.data.objects.get("Anillo")
            assert inspection.revision(scene) == before
            (folder / "approve").unlink()
            box.decide(scene, box.active().receipt, True)
            assert inspection.revision(scene) == before
            assert bpy.context.scene != scene
        time.sleep(0.005)
    assert (folder / "stop").exists(), "Test host timeout"
finally:
    srv.stop()
