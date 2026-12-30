# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply an approved plan to a separate Blender scene, on the main thread."""

import itertools
from dataclasses import dataclass

import bpy
from bpy_extras.anim_utils import animdata_get_channelbag_for_assigned_slot
from mathutils import Matrix

from . import geometry as geo
from . import inspection
from .schema import Invalid, validate

CHANNELS = {"location": "location", "rotation": "rotation_euler", "scale": "scale"}
ALLOWED_SIZES = {
    "primitive": ("shape", "size", "depth", "segments", "tube", "smooth"),
    "text": ("body", "size", "depth", "bevel"),
    "path": ("points", "radius", "closed"),
    "mesh": ("vertices", "faces", "smooth"),
    "light": ("kind", "color", "energy", "size"),
    "camera": ("lens",),
}
BUILDERS = {
    "primitive": geo.primitive,
    "mesh": geo.shape_mesh,
    "camera": geo.camera,
    "light": geo.lamp,
    "text": geo.text,
    "path": geo.path,
}


def independent(obj):
    if obj.data and (obj.data.users > 1 or obj.data.library):
        obj.data = obj.data.copy()


def add_keys(obj, step):
    anim = obj.animation_data
    if anim and anim.action and (anim.action.users > 1 or anim.action.library):
        slot = anim.action_slot
        slot_name = slot.identifier if slot else None
        anim.action = anim.action.copy()
        if slot_name:
            anim.action_slot = anim.action.slots[slot_name]
    keyed = set()
    for point in step["keys"]:
        geo.place(obj, point)
        for prop, channel in CHANNELS.items():
            if prop in point:
                if not obj.keyframe_insert(data_path=channel, frame=point["frame"], group="Prisma"):
                    raise Invalid(f"No se pudo animar {obj.name}")
                keyed.add((channel, point["frame"]))
    if "interpolation" in step:
        bag = animdata_get_channelbag_for_assigned_slot(obj.animation_data)
        for curve in bag.fcurves:
            for k in curve.keyframe_points:
                if (curve.data_path, k.co.x) in keyed:
                    k.interpolation = step["interpolation"]
            curve.update()


def replace_material(obj, step):
    independent(obj)
    label = step.get("label", "Prisma · " + obj.name)
    mat = geo.material(
        label,
        step["color"],
        step.get("metallic", 0),
        step.get("roughness", 0.38),
        step.get("emission", 0),
        step.get("emission_color"),
    )
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    obj.material_slots[0].link = "DATA"
    obj.active_material_index = 0
    if obj.type == "MESH":
        for f in obj.data.polygons:
            f.material_index = 0
    obj.color = mat.diffuse_color


def link_new(scene, collections, obj):
    if not collections:
        target = bpy.data.collections.new("Prisma · Formas")
        scene.collection.children.link(target)
        collections.append(target)
    collections[0].objects.link(obj)


def run_steps(scene, steps, refs, *, protected=()):
    """Internal only. Caller manages validation, scene ownership and rollback."""
    created = []
    target = []
    keyed = False
    for step in steps:
        op = step["op"]
        name = step.get("name")
        obj = refs.get(step.get("object"))
        if obj and obj.session_uid in protected:
            raise Invalid("Blender no pudo aislar el objeto original.")
        if op in BUILDERS or op == "duplicate":
            if op == "duplicate":
                src = refs[step["source"]]
                obj = src.copy()
                obj.animation_data_clear()
                if src.data is not None:
                    obj.data = src.data.copy()
                obj.name = name
                if obj.instance_type != "NONE":
                    raise Invalid("No se admiten instancias enlazadas.")
            else:
                args = {k: step[k] for k in ALLOWED_SIZES[op] if k in step}
                data = BUILDERS[op](name, **args)
                obj = bpy.data.objects.new(name, data)
                if obj.type == "EMPTY":
                    obj.empty_display_type = "PLAIN_AXES"
                    obj.empty_display_size = step.get("size", 0.6)
            link_new(scene, target, obj)
            geo.place(obj, step)
            if "target" in step:
                geo.aim(obj, step["target"])
            if op == "camera":
                scene.camera = obj
            refs[name] = obj
            created.append(obj)
        elif op == "transform":
            geo.place(obj, step)
        elif op == "visibility":
            obj.hide_viewport = obj.hide_render = not step["visible"]
        elif op == "parent":
            bpy.context.view_layer.update()
            mat = obj.matrix_world.copy()
            obj.parent = refs[step["parent"]]
            obj.parent_type = "OBJECT"
            obj.parent_bone = ""
            obj.matrix_parent_inverse = Matrix.Identity(4)
            if step.get("keep_world", True):
                obj.matrix_parent_inverse = obj.parent.matrix_world.inverted()
                obj.matrix_basis = mat
        elif op == "surface":
            replace_material(obj, step)
        elif op == "modifier":
            geo.modifier(obj, step)
        elif op == "lens":
            scene.camera = obj
            if "lens" in step:
                independent(obj)
                obj.data.lens = step["lens"]
        elif op == "aim":
            geo.aim(obj, step["target"])
        elif op == "keyframes":
            add_keys(obj, step)
            keyed = True
        elif op == "timeline":
            scene.frame_end = step["end"]
            scene.frame_start = step["start"]
            if "fps" in step:
                scene.render.fps = step["fps"]
                scene.render.fps_base = 1.0
            keyed = True
        elif op == "world":
            scene.world = geo.world("Prisma · Cielo", step["color"], step.get("strength", 0.4))
        elif op == "frame":
            scene.render.resolution_x = step["width"]
            scene.render.resolution_y = step["height"]
            scene.render.resolution_percentage = 100
        else:
            raise Invalid("Operación sin implementación.")
    if keyed:
        scene.frame_set(max(scene.frame_start, min(scene.frame_end, scene.frame_current)))
    bpy.context.view_layer.update()
    return created


def ids():
    return {
        item.session_uid: item
        for prop in bpy.data.bl_rna.properties
        if prop.type == "COLLECTION"
        for item in getattr(bpy.data, prop.identifier)
        if isinstance(item, bpy.types.ID)
    }


def restore(source, before):
    """Remove only IDs created by the failed operation. Never purge the user's orphans."""
    bpy.context.window.scene = source
    added = [v for k, v in ids().items() if k not in before]
    if added:
        bpy.data.batch_remove(ids=added)
    bpy.context.view_layer.update()


@dataclass(frozen=True)
class Take:
    scene: str
    original: str
    names: dict[str, str]
    objects: int


def preflight(scene, plan):
    if scene != bpy.context.scene or scene.library or not scene.is_editable:
        raise Invalid("Elige una escena local editable.")
    if bpy.context.mode != "OBJECT":
        raise Invalid("Cambia al modo Objeto.")
    if bpy.context.screen and bpy.context.screen.is_animation_playing:
        raise Invalid("Pausa la reproducción antes de crear una toma.")
    if any(bpy.app.is_job_running(job) for job in ("RENDER", "OBJECT_BAKE")):
        raise Invalid("Hay un render o un horneado en curso.")
    validate(plan, inspection.index(scene))
    if plan["base"] != inspection.revision(scene):
        raise Invalid("La escena cambió. Actualiza la propuesta desde la toma actual.")


def copy_take(scene, title):
    # FULL_COPY preserves Blender's object / constraint remapping and collection order.
    old = list(scene.objects)
    if bpy.ops.scene.new(type="FULL_COPY") != {"FINISHED"}:
        raise Invalid("No se pudo crear una escena independiente.")
    result = bpy.context.window.scene
    if result == scene or len(old) != len(result.objects):
        raise Invalid("La copia no coincide con la escena original.")
    result.name = "Toma · " + title[:42]
    refs = {}
    for a, b in zip(old, result.objects, strict=True):
        if a.type != b.type or (a != b and a.matrix_basis != b.matrix_basis):
            raise Invalid("No se pudo verificar la correspondencia de objetos.")
        refs[a.name] = b
    return result, refs


def make_take(scene, plan, *, origin="Local"):
    """The only mutation entry point for approved proposals."""
    preflight(scene, plan)
    before = set(ids())
    original = scene.name
    try:
        take, refs = copy_take(scene, plan["title"])
        created = run_steps(take, plan["steps"], refs, protected=before)
        take["prisma_base"] = original
        take["prisma_title"] = plan["title"]
        take["prisma_origin"] = origin
        names = set(
            itertools.chain.from_iterable(
                [s[k] for k in ("name", "object", "source", "parent") if k in s] for s in plan["steps"]
            )
        )
        return Take(take.name, original, {k: refs[k].name for k in sorted(names)}, len(created))
    except Exception:
        restore(scene, before)
        raise
