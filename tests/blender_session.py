# SPDX-License-Identifier: GPL-3.0-or-later
"""Run in --background --app-template Andromeda_Prisma. Opens no camera or browser."""

import http.client
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import bpy

ap = next(sys.modules[m] for m in sys.modules if m.endswith(".Andromeda_Prisma.runtime"))
session = ap.SESSION
assert ap.APP_TEMPLATE and bpy.app.background
st = ap.settings()
config = json.loads(sys.modules[ap.__package__ + ".operators"].mcp_config())
command = config["mcpServers"]["prisma"]["args"]
assert Path(command[0]).is_file()
home = sys.modules[ap.__package__ + ".transport"].home()
if home != Path.home() / ".andromeda-prisma":
    assert command[1:] == ["--home", str(home)]
else:
    assert len(command) == 1
assert not session.process and not ap.SERVER.enabled
scene = bpy.context.scene
assert scene.name == "Planetario" and len(scene.objects) == 107
assert not any(bpy.data.libraries) and not bpy.data.texts
session.start(launch=False)


def pump(condition):
    until = time.monotonic() + 12
    while not condition() and time.monotonic() < until:
        session.tick()
        time.sleep(0.01)
    assert condition()


pump(lambda: session.url)
url = urlsplit(session.url)
origin = "http://" + url.netloc


def fetch(path="/session", data=None, *, auth=True, other=False, host=None):
    httpc = http.client.HTTPConnection(url.hostname, url.port, timeout=6)
    headers = {"Origin": "https://invalid.test" if other else origin, "Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = "Bearer " + url.fragment
    if host:
        headers["Host"] = host
    if data is None:
        httpc.request("GET", path, headers=headers)
    else:
        httpc.request("POST", path, json.dumps(data).encode(), headers)
    res = httpc.getresponse()
    payload = res.read()
    httpc.close()
    return res, payload


res, page = fetch("/")
assert res.status == 200 and b"Prisma" in page
assert "connect-src 'self' blob:" in res.getheader("Content-Security-Policy")
assert "microphone=()" in res.getheader("Permissions-Policy")
assert fetch("/../runtime.py")[0].status == 404
assert fetch("/", host="not-the-loopback")[0].status == 403
assert json.loads(fetch(auth=False)[1])["blend"] is False
assert json.loads(fetch()[1]) == {"live": False, "blend": True}
sample = {"t": 0.0, "h": [0, 0.12, 0], "f": [0.0] * 52, "b": {"UpperArm.L": [1, 0, 0]}}
sample["f"][17] = 0.79
take = {
    "format": "prisma.performance/1",
    "fps": 24,
    "duration": 1.0,
    "frames": [sample, {**sample, "t": 1.0}],
}
assert fetch("/pose", sample)[0].status == 403
assert fetch("/motion", take, auth=False)[0].status == 403
assert fetch("/motion", take, other=True)[0].status == 403
assert fetch("/motion", {"path": "file", "image": "unwanted"})[0].status == 422
assert bpy.ops.prisma.cast(cmd="DIRECT") == {"FINISHED"}
pump(lambda: json.loads(fetch()[1])["live"])
assert fetch("/pose", sample)[0].status == 202
mask = session.direct.masks[0]
pump(lambda: abs(mask.data.shape_keys.key_blocks["jawOpen"].value - 0.79) < 0.01)
assert fetch("/motion", take)[0].status == 202
pump(lambda: session.pending)
assert session.pending == take
assert bpy.ops.prisma.cast() == {"FINISHED"}
assert bpy.context.scene["prisma_bone_count"] == 2
assert len(bpy.data.scenes) == 3 and not session.direct
# Monitor a real character, then a face-only mesh. Both are independent of the active data.
st.cast = "ACTIVE"
original = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
bpy.context.view_layer.objects.active = original
assert bpy.ops.prisma.cast(cmd="DIRECT") == {"FINISHED"}
live = session.direct
assert live.rig != original and len(live.shapes) == 52
untouched = live.rig.pose.bones["Hand.R"]
untouched.rotation_quaternion = (0.8, 0, 0.6, 0)
live.rig.pose.bones["UpperArm.L"].rotation_mode = "XYZ"
before = tuple(original.pose.bones["UpperArm.L"].rotation_quaternion)
session.pose({**sample, "b": {"UpperArm.L": [0, 1, 0]}})
bpy.context.view_layer.update()
moved = live.rig.pose.bones["UpperArm.L"]
assert moved.rotation_mode == "QUATERNION"
assert (moved.tail - moved.head).normalized().z > 0.99
assert tuple(original.pose.bones["UpperArm.L"].rotation_quaternion) == before
assert abs(untouched.rotation_quaternion.y - 0.6) < 1e-4
ap.before_history(None)
assert not session.direct
face = live.masks[0]
face.parent = None
face.modifiers.clear()
assert face.find_armature() is None
bpy.context.view_layer.objects.active = face
prior = face.data.shape_keys.key_blocks["jawOpen"].value
assert bpy.ops.prisma.cast(cmd="DIRECT") == {"FINISHED"}
live = session.direct
assert not live.rig and len(live.shapes) == 52
frame = {**sample, "f": list(sample["f"])}
frame["f"][17] = 0.33
session.pose(frame)
assert abs(live.masks[0].data.shape_keys.key_blocks["jawOpen"].value - 0.33) < 0.001
assert face.data.shape_keys.key_blocks["jawOpen"].value == prior
assert len(bpy.data.scenes) == 5
bpy.context.window.scene = scene
session.tick()
assert not session.direct
st.cast = "LIRA"
assert bpy.ops.prisma.stage(cmd="STOP") == {"FINISHED"}
assert session.pending and not session.process
assert bpy.ops.prisma.stage(cmd="CLEAR") == {"FINISHED"}
assert not session.pending
bpy.context.window.scene = scene
for key in ("RING", "LIGHT", "SPIN", "LENS", "MERCURY", "COSMOS", "NIGHT", "FRAME"):
    bpy.context.window.scene = scene
    assert bpy.ops.prisma.recipe(key=key) == {"FINISHED"}, (key, st.alert)
    item = ap.BOX.active()
    assert bpy.ops.prisma.decide(receipt=item.receipt, accept=True) == {"FINISHED"}, (key, st.alert)
    assert bpy.context.scene != scene
    assert len(scene.objects) == 107 and scene.objects["Calíope"].name == "Calíope"
assert len(bpy.data.scenes) == 13
assert bpy.ops.prisma.toggle() == {"FINISHED"}
session.start(launch=False)
pump(lambda: session.url)
ap.before_load(None)
assert not session.process and not ap.SERVER.enabled and not ap.BOX.pending()
print("PRISMA SESSION OK", bpy.app.version_string)
