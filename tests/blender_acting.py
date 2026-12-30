# SPDX-License-Identifier: GPL-3.0-or-later
"""Acting tests. Pass a CSV made with tests/mirror.mjs after -- for the optional interop check."""

import copy
import sys
from pathlib import Path

import bpy
from bpy_extras.anim_utils import animdata_get_channelbag_for_assigned_slot
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/startup/bl_app_templates_system"))
from Andromeda_Prisma import engine
from Andromeda_Prisma.performance import motion, retarget

assert bpy.app.background and "--factory-startup" in sys.argv and not bpy.data.filepath
source = bpy.context.scene
csv = "Timecode,EyeBlinkLeft,JawOpen,HeadYaw\n00:00:00:00,0,0,0\n00:00:00:30,1,.8,.3\n00:00:01:00,0,0,0"
take = motion.load(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv else motion.live_link(csv)
original = copy.deepcopy(take)
peak = min(take["frames"], key=lambda f: abs(f["t"] - 0.5))
peak["b"] = {
    "UpperArm.L": [1, 0, 0],
    "LowerArm.L": [0, 1, 0],
    "Hand.L": [0, 1, 0],
    "UpperLeg.R": [0, -1, 0],
}
scene, rig, faces = retarget.new_take(source, take)
assert len(rig.pose.bones) == 46
assert scene["prisma_bone_count"] == 5 and scene["prisma_expression_count"] == 52
scene.frame_set(16)


def follows(bone, goal):
    v = (bone.tail - bone.head).normalized()
    assert v.dot(Vector(goal)) > 0.999, (bone.name, v, goal)


follows(rig.pose.bones["UpperArm.L"], (1, 0, 0))
follows(rig.pose.bones["LowerArm.L"], (0, 0, 1))
follows(rig.pose.bones["UpperLeg.R"], (0, 0, -1))
keys = faces[0].data.shape_keys


def value(name):
    return keys.key_blocks[name].value


assert value("eyeBlinkLeft") > 0.99 and value("eyeBlinkRight") == 0 and abs(value("jawOpen") - 0.8) < 0.001
assert len(animdata_get_channelbag_for_assigned_slot(keys.animation_data).fcurves) == 52
assert len(animdata_get_channelbag_for_assigned_slot(rig.animation_data).fcurves) == 20
print("Lira i/o", scene.name, len(take["frames"]), scene.frame_end)
source_action = keys.animation_data.action
source_pose = rig.animation_data.action
new, arm, masks = retarget.new_take(scene, original, rig, 0.5)
assert arm != rig and masks[0] != faces[0] and masks[0].data.shape_keys != keys
assert keys.animation_data.action == source_action and rig.animation_data.action == source_pose
new.frame_set(16)
assert abs(masks[0].data.shape_keys.key_blocks["jawOpen"].value - 0.4) < 0.001
assert abs(value("jawOpen") - 0.8) < 0.001
bpy.context.window.scene = source
before = set(engine.ids())
try:
    retarget.new_take(source, take, source.objects["Cube"])
    raise RuntimeError("Expected a non-ARKit cube to be rejected")
except motion.MotionError:
    pass
assert set(engine.ids()) == before and bpy.context.scene == source
# A common imported mesh with shape keys and no armature is supported.
cube = source.objects["Cube"]
cube.shape_key_add(name="Basis")
key = cube.shape_key_add(name="eyeBlink.L")
key.value = 0.3
mesh_scene, none, targets = retarget.new_take(source, original, cube)
mesh_scene.frame_set(13)
assert (
    none is None and targets[0].data.shape_keys.key_blocks[1].value > 0.99 and abs(key.value - 0.3) < 0.001
)
# A clip that contains no matching channels must roll back all created data.
bpy.context.window.scene = source
before = set(engine.ids())
only_body = copy.deepcopy(take)
for x in only_body["frames"]:
    x["b"] = {"Hand.L": [1, 0, 0]}
    x["h"] = x["f"] = []
try:
    retarget.new_take(source, only_body, cube)
    raise RuntimeError("Expected unmapped character to be rejected")
except motion.MotionError:
    pass
assert bpy.context.scene == source and set(engine.ids()) == before
print("PRISMA ACTING OK", bpy.app.version_string)
