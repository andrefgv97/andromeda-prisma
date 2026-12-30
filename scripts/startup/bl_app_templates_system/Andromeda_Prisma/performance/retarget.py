# SPDX-License-Identifier: GPL-3.0-or-later
"""Map world directions to local rest axes, then author editable Blender actions."""

import math
import re

import bpy
import numpy as np
from bpy_extras.anim_utils import action_ensure_channelbag_for_slot
from mathutils import Matrix, Quaternion, Vector

from .. import engine
from . import avatar, motion
from .motion import MotionError

X, Y, Z = (Vector(v) for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))
IDENTITY = Quaternion((1, 0, 0, 0))
FACES = {k.lower(): i for i, k in enumerate(motion.FACE)}
ROLES = {"Hips", "Head", "Spine", *motion.BODY} - {"Shoulders", "Palm.L", "Palm.R"}
ALIASES = {
    "UpperArm": ("arm", "upperarm"),
    "LowerArm": ("forearm", "lowerarm", "elbow"),
    "Hand": ("hand", "wrist"),
    "UpperLeg": ("upleg", "thigh", "upperleg"),
    "LowerLeg": ("leg", "shin", "calf", "lowerleg", "knee"),
    "Foot": ("foot", "ankle"),
}


def simple(name):
    return re.sub("[^a-z0-9]", "", name.lower())


def alternatives(key):
    if "." not in key:
        return {
            "Hips": ("hips", "pelvis", "spine"),
            "Spine": ("upperchest", "chest", "spine2", "spine003", "spine1", "spine"),
            "Head": ("head", "spine006"),
        }[key]
    name, side = key.split(".")
    prefix = "left" if side == "L" else "right"
    if name in ALIASES:
        values = ALIASES[name]
    else:
        finger = name[:-1].lower()
        idx = name[-1]
        values = []
        for base in [finger] + (["pinky"] if finger == "little" else []):
            values.extend(
                [
                    base + idx,
                    "hand" + base + idx,
                    base + "0" + idx,
                    "f" + base + "0" + idx,
                    base + ("proximal", "intermediate", "distal")[int(idx) - 1],
                ]
            )
    return [
        x
        for name in values
        for x in (name + side.lower(), prefix + name, side.lower() + name, name + prefix)
    ]


def bones_for(rig):
    result = {}
    indexes = {}
    for b in rig.pose.bones:
        # Prefer an exact name if several names normalize alike.
        key = simple(b.name.split(":")[-1])
        key = re.sub(r"^(mixamorig[0-9]*|def|jpbip|jbip|bip0*1)", "", key)
        for name in (simple(b.name), key):
            indexes.setdefault(name, b)
    for role in sorted(ROLES):
        found = rig.pose.bones.get(role)
        if not found:
            found = next((indexes[name] for name in alternatives(role) if name in indexes), None)
        if found and found not in result.values():
            result[role] = found
    return result


def coordinates(bones):
    # A rig may have an unapplied FBX axis conversion on its object.
    for role in ("UpperArm", "UpperLeg"):
        a, b = bones.get(role + ".L"), bones.get(role + ".R")
        if a and b:
            x = a.bone.head_local - b.bone.head_local
            axis = bones.get("Spine") or bones.get("Head")
            z = axis.bone.tail_local - axis.bone.head_local if axis else Z
            y = z.cross(x)
            if x.length > 0.00001 and y.length > 0.00001:
                x.normalize()
                y.normalize()
                return Matrix((x, y, x.cross(y))).transposed().to_quaternion()
    return IDENTITY


def face_keys(obj):
    keys = getattr(obj.data, "shape_keys", None)
    if not keys or not keys.use_relative:
        return {}
    found = {}
    for key in list(keys.key_blocks)[1:]:
        name = simple(key.name.split(":")[-1])
        index = FACES.get(name)
        # Many exported heads use the left/right suffixes .L and .R.
        if index is None and name.endswith(("l", "r")):
            index = FACES.get(name[:-1] + ("left" if name[-1] == "l" else "right"))
        if index is not None:
            found[index] = key
    return found


def binding(rig):
    bones = bones_for(rig)
    roles = {b.name: role for role, b in bones.items()}
    items = []
    for role, b in bones.items():
        parent = next((roles[p.name] for p in b.parent_recursive if p.name in roles), None)
        rest = b.bone.matrix_local.to_quaternion()
        lateral = None
        if role.startswith("Hand."):
            side = role[-1]
            little, index = bones.get("Little1." + side), bones.get("Index1." + side)
            if little and index:
                lateral = (little.bone.head_local - index.bone.head_local).normalized()
        items.append((len(b.parent_recursive), role, b, parent, rest, rest @ Y, lateral))
    return coordinates(bones), sorted(items, key=lambda x: x[0])


def rotations(binding, frame):
    axes, items = binding
    body = frame["b"]
    head = frame["h"]
    deltas = {}

    def direction(role):
        x, up, front = body[role]
        return (axes @ Vector((x, -front, up))).normalized()

    for _, role, bone, parent, rest, axis, lateral in items:
        base = deltas.get(parent, IDENTITY)
        target = base
        if role == "Head" and head:
            yaw, pitch, roll = head
            target = (
                axes @ Quaternion(Z, yaw) @ Quaternion(X, -pitch) @ Quaternion(Y, -roll) @ axes.inverted()
            )
        elif role == "Spine" and "Shoulders" in body:
            x = direction("Shoulders")
            z = direction("Spine") if "Spine" in body else base @ (axes @ Z)
            y = z.cross(x)
            if y.length > 0.001:
                y.normalize()
                target = Matrix((x, y, x.cross(y))).transposed().to_quaternion() @ axes.inverted()
        elif role in body:
            source = axes @ X if role == "Hips" else axis
            goal = direction(role)
            target = (base @ source).rotation_difference(goal) @ base
            if lateral is not None and "Palm." + role[-1] in body:
                old = (target @ lateral).cross(goal)
                new = direction("Palm." + role[-1]).cross(goal)
                if old.length > 0.001 and new.length > 0.001:
                    angle = math.atan2(goal.dot(old.cross(new)), old.dot(new))
                    target = Quaternion(goal, angle) @ target
        deltas[role] = target
        yield role, bone, (rest.inverted() @ base.inverted() @ target @ rest).normalized()


def safe_to_start(scene):
    if bpy.context.mode != "OBJECT" or not scene.is_editable or scene.library:
        raise MotionError("Selecciona el modo Objeto en una escena local.")
    if bpy.context.screen and bpy.context.screen.is_animation_playing:
        raise MotionError("Pausa la reproducción primero.")
    if any(bpy.app.is_job_running(job) for job in ("RENDER", "OBJECT_BAKE")):
        raise MotionError("Espera a que termine el render.")


def model_in_copy(scene, selected):
    if not selected or selected.type not in ("ARMATURE", "MESH"):
        raise MotionError("Selecciona un esqueleto humanoide o una malla con claves ARKit.")
    arm = selected if selected.type == "ARMATURE" else selected.find_armature()
    targets = [
        o
        for o in scene.objects
        if o.type == "MESH"
        and (o == selected or (arm and (o.find_armature() == arm or o.parent == arm)))
        and face_keys(o)
    ]
    if not targets and not arm:
        raise MotionError("La malla no tiene claves de forma ARKit.")
    if not targets and not bones_for(arm):
        raise MotionError("No se encontraron huesos humanoides compatibles.")
    source = ([arm] if arm else []) + targets
    if any(o.library or not o.is_editable for o in source):
        raise MotionError("Haz local el personaje antes de usarlo en una toma.")
    if len(targets) > 16:
        raise MotionError("El personaje supera el límite de 16 mallas faciales.")
    take, refs = engine.copy_take(scene, "Actuación")
    if any(refs[obj.name] == obj or not refs[obj.name].is_editable for obj in source):
        raise MotionError("No se pudo aislar el personaje del original.")
    faces = []
    for old in targets:
        obj = refs[old.name]
        if obj.data == old.data or obj.data.users > 1 or obj.data.library:
            obj.data = obj.data.copy()
        if obj.data.shape_keys == old.data.shape_keys or obj.data.shape_keys.library:
            raise MotionError("Las claves de forma siguen vinculadas al original.")
        faces.append(obj)
    return take, refs[arm.name] if arm else None, faces


def new_action(obj, title):
    animation = obj.animation_data_create()
    if animation.action:
        old_slot = animation.action_slot
        action = animation.action.copy()
        animation.action = action
        if old_slot:
            animation.action_slot = action.slots[old_slot.identifier]
        action.name = title
    else:
        action = bpy.data.actions.new(title)
        animation.action = action
    if not animation.action_slot:
        animation.action_slot = action.slots.new(obj.id_type, obj.name)
    return action_ensure_channelbag_for_slot(action, animation.action_slot)


def curve(bag, path, index, times, values, group):
    old = bag.fcurves.find(path, index=index)
    if old:
        bag.fcurves.remove(old)
    # Preserve extrema, plateaus and original timestamps. Drop redundant linear samples.
    keep = np.ones(len(times), dtype=bool)
    if len(times) > 2:
        keep[1:-1] = (np.abs(values[1:-1] - values[:-2]) > 1e-6) | (
            np.abs(values[1:-1] - values[2:]) > 1e-6
        )
    pairs = np.column_stack((times[keep], values[keep])).astype(np.float32)
    fc = bag.fcurves.new(path, index=index, group_name=group)
    fc.keyframe_points.add(len(pairs))
    fc.keyframe_points.foreach_set("co", pairs.ravel())
    code = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
    fc.keyframe_points.foreach_set("interpolation", np.full(len(pairs), code, dtype=np.int32))
    fc.update()


def animate(take, rig, faces, doc, gain=1.0):
    frames = doc["frames"]
    fps = take.render.fps / take.render.fps_base
    start = take.frame_start
    times = np.array([start + f["t"] * fps for f in frames])
    take.frame_end = start + math.ceil(doc["duration"] * fps - 1e-6)
    take.use_preview_range = False
    channels = set()
    n_bones = 0
    if rig and (any(f["h"] or f["b"] for f in frames)):
        bound = binding(rig)
        driven = {role for f in frames for role in f["b"]}
        if any(f["h"] for f in frames):
            driven.add("Head")
        if "Shoulders" in driven:
            driven.add("Spine")
        mapped = [(role, bone) for _, role, bone, *_ in bound[1] if role in driven]
        if mapped:
            bag = new_action(rig, "Actuación · Cuerpo")
            n_bones = len(mapped)
            data = {role: np.zeros((len(frames), 4)) for role, b in mapped}
            for i, f in enumerate(frames):
                for role, _bone, q in rotations(bound, f):
                    if role not in data:
                        continue
                    column = data[role]
                    column[i] = q
                    if i and np.dot(column[i], column[i - 1]) < 0:
                        column[i] *= -1
            for role, bone in mapped:
                bone.rotation_mode = "QUATERNION"
                for idx in range(4):
                    curve(
                        bag,
                        bone.path_from_id("rotation_quaternion"),
                        idx,
                        times,
                        data[role][:, idx],
                        bone.name,
                    )
    if faces and any(f["f"] for f in frames):
        values = np.clip(np.array([f["f"] or [0.0] * len(motion.FACE) for f in frames]) * gain, 0, 1)
        # Avoid allocating unbounded numbers of f-curves on highly split imported characters.
        mapped = [(mesh, face_keys(mesh)) for mesh in faces]
        if sum(len(links) * len(frames) for _, links in mapped) > 1600000:
            raise MotionError("Acorta la toma o reduce las mallas faciales del personaje.")
        for mesh, links in mapped:
            if not links:
                continue
            bag = new_action(mesh.data.shape_keys, "Actuación · Rostro")
            for index, key in links.items():
                curve(bag, key.path_from_id("value"), 0, times, values[:, index], "Expresión")
                channels.add(index)
    if not channels and not n_bones:
        raise MotionError("No coinciden los huesos o las claves ARKit. Prueba con Lira.")
    take.frame_set(start)
    take["prisma_expression_count"] = len(channels)
    take["prisma_bone_count"] = n_bones
    return n_bones, len(channels)


def new_take(scene, doc=None, selected=None, gain=1.0):
    safe_to_start(scene)
    if doc is not None:
        motion.clip(doc)
    before = set(engine.ids())
    try:
        if selected is None:
            take, (rig, _, mask) = avatar.create()
            faces = [mask]
        else:
            take, rig, faces = model_in_copy(scene, selected)
        if doc is not None:
            animate(take, rig, faces, doc, gain)
        take["prisma_base"] = scene.name
        take["prisma_origin"] = "Actuación"
        return take, rig, faces
    except Exception:
        engine.restore(scene, before)
        raise
