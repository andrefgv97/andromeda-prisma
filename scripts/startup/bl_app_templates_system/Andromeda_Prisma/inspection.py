# SPDX-License-Identifier: GPL-3.0-or-later
"""Compact, bounded observations. No paths, text blocks or arbitrary custom properties."""

import hashlib
import json
import math
from collections import Counter

import bpy
import numpy as np
from bpy_extras.anim_utils import animdata_get_channelbag_for_assigned_slot

from .schema import Invalid

FIELDS = (
    "isolated_vertices",
    "wire_edges",
    "boundary_edges",
    "overfull_edges",
    "degenerate_faces",
    "ngons",
    "non_finite_vertices",
)
KNOWN_MODIFIERS = {"BEVEL", "SOLIDIFY", "ARRAY", "MIRROR", "SUBSURF", "WEIGHTED_NORMAL"}


def values(seq, prop, n, dtype=np.int32):
    a = np.empty(len(seq) * n, dtype=dtype)
    if len(a):
        seq.foreach_get(prop, a)
    return a


def audit_python(mesh):
    """Vectorized counterpart of Mesh.prisma_audit for upstream Blender."""
    n = len(mesh.vertices)
    pos = values(mesh.vertices, "co", 3, np.float32).reshape(-1, 3)
    edges = values(mesh.edges, "vertices", 2)
    used = np.bincount(edges, minlength=n) if len(edges) else np.zeros(n)
    incidence = np.bincount(values(mesh.loops, "edge_index", 1), minlength=len(mesh.edges))
    area = values(mesh.polygons, "area", 1, np.float32)
    sides = values(mesh.polygons, "loop_total", 1)
    return tuple(
        map(
            int,
            (
                np.sum(used == 0),
                np.sum(incidence == 0),
                np.sum(incidence == 1),
                np.sum(incidence > 2),
                np.sum(~(area > np.float32(1e-12))),
                np.sum(sides > 4),
                np.sum(~np.isfinite(pos).all(axis=1)),
            ),
        )
    )


def audit(obj, evaluated=False):
    if obj is None or obj.type != "MESH":
        raise Invalid("Elige una malla.")
    if obj.mode != "OBJECT":
        raise Invalid("Vuelve al modo Objeto para auditar la malla.")
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data if evaluated else obj.data
    native = hasattr(mesh, "prisma_audit")
    counts = mesh.prisma_audit() if native else audit_python(mesh)
    return {
        "name": obj.name,
        "evaluated": evaluated,
        "engine": "RNA" if native else "NumPy",
        **mesh_size(mesh),
        **dict(zip(FIELDS, counts, strict=True)),
    }


def mesh_size(mesh):
    return {
        "vertices": len(mesh.vertices),
        "edges": len(mesh.edges),
        "faces": len(mesh.polygons),
        "triangles": max(0, len(mesh.loops) - 2 * len(mesh.polygons)),
    }


def numbers(v):
    return [round(x, 6) if math.isfinite(x) else None for x in v]


def color_srgb(rgb):
    def channel(v):
        v = max(0.0, min(v, 1.0))
        return round(255 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055))

    return "#" + "".join(f"{channel(v):02x}" for v in rgb[:3])


def object_info(obj, *, details=False):
    d = {
        "name": obj.name,
        "type": obj.type,
        "parent": obj.parent.name if obj.parent else None,
        "location": numbers(obj.location),
        "rotation": numbers(map(math.degrees, obj.matrix_basis.to_euler("XYZ"))),
        "scale": numbers(obj.scale),
        "visible": not obj.hide_viewport,
        "render": not obj.hide_render,
    }
    if obj.type == "MESH":
        d.update(mesh_size(obj.data))
    if obj.type == "LIGHT":
        d.update(kind=obj.data.type, energy=round(obj.data.energy, 4), color=color_srgb(obj.data.color))
    if obj.type == "CAMERA":
        d.update(lens=obj.data.lens, projection=obj.data.type)
    if obj.active_material:
        d.update(material=obj.active_material.name, color=color_srgb(obj.active_material.diffuse_color))
    if details:
        d.update(
            dimensions=numbers(obj.dimensions),
            collections=[c.name for c in obj.users_collection][:48],
            world_matrix=[numbers(row) for row in obj.matrix_world],
            materials=[s.name for s in obj.material_slots][:64],
            modifiers=[{"type": m.type, "name": m.name} for m in list(obj.modifiers)[:32]],
            keyed=bool(obj.animation_data and obj.animation_data.action),
            read_only=locked(obj),
        )
    return d


def locked(obj):
    return (
        not obj.is_editable
        or obj.library is not None
        or obj.override_library is not None
        or (obj.data is not None and obj.data.library is not None)
    )


def cost(obj):
    if obj.type != "MESH":
        return 1
    data = obj.data
    c = max(len(data.vertices), len(data.edges), len(data.loops), 1)
    for m in obj.modifiers:
        if m.type == "SUBSURF":
            c *= 4 ** max(m.levels, m.render_levels)
        elif m.type == "BEVEL":
            c *= 4 + 6 * m.segments
        elif m.type == "SOLIDIFY":
            c *= 6
        elif m.type == "MIRROR":
            c *= 2 ** sum(m.use_axis)
        elif m.type == "ARRAY":
            c *= m.count
        c = min(c, 10**9)
    return c


def index(scene):
    result = {}
    for obj in scene.objects:
        if obj.name in result:
            raise Invalid("La escena tiene nombres duplicados en bibliotecas vinculadas.")
        result[obj.name] = {
            "type": obj.type,
            "locked": locked(obj),
            "cost": cost(obj),
            "complex": any(
                m.type not in KNOWN_MODIFIERS or (m.type == "ARRAY" and m.fit_type != "FIXED_COUNT")
                for m in obj.modifiers
            ),
            "parent": obj.parent.name if obj.parent else None,
        }
    return result


def unique(scene, name):
    objs = [o for o in scene.objects if o.name == name]
    if len(objs) != 1:
        raise Invalid(f"Objeto ausente o ambiguo · {name}")
    return objs[0]


def key_data(obj):
    anim = obj.animation_data
    if anim and anim.action:
        yield anim.action.session_uid
        bag = animdata_get_channelbag_for_assigned_slot(anim)
        if bag:
            for curve in bag.fcurves:
                yield (curve.data_path, curve.array_index)
                yield values(curve.keyframe_points, "co", 2, np.float32)


def revision(scene):
    """Optimistic concurrency token for editable inputs, not a file checksum."""
    h = hashlib.blake2s(digest_size=16)

    def note(x):
        h.update(repr(x).encode("utf8", "surrogatepass"))
        h.update(b"\0")

    note(
        (
            scene.name,
            scene.session_uid,
            scene.frame_start,
            scene.frame_end,
            scene.frame_current,
            scene.frame_subframe,
            scene.render.fps,
            scene.render.fps_base,
            scene.render.resolution_x,
            scene.render.resolution_y,
            scene.render.resolution_percentage,
            scene.camera and scene.camera.session_uid,
            scene.world and scene.world.session_uid,
        )
    )
    seen = set()
    for obj in sorted(scene.objects, key=lambda v: v.name):
        data = obj.data
        note(
            (
                obj.name,
                obj.session_uid,
                obj.type,
                data and data.session_uid,
                obj.parent and obj.parent.session_uid,
                tuple(map(tuple, obj.matrix_basis)),
                obj.rotation_mode,
                tuple(map(tuple, obj.matrix_parent_inverse)),
                obj.hide_viewport,
                obj.hide_render,
                tuple(c.session_uid for c in obj.users_collection),
            )
        )
        for m in obj.modifiers:
            note((m.type, m.name, m.show_viewport, m.show_render))
            for field in (
                "width",
                "segments",
                "count",
                "thickness",
                "levels",
                "render_levels",
                "relative_offset_displace",
                "use_axis",
                "offset_type",
                "ratio",
            ):
                if hasattr(m, field):
                    x = getattr(m, field)
                    note(tuple(x) if hasattr(x, "__iter__") else x)
        for s in obj.material_slots:
            mat = s.material
            if mat is not None:
                note((mat.name, mat.session_uid, tuple(mat.diffuse_color), mat.metallic, mat.roughness))
                if mat.session_uid not in seen and mat.node_tree:
                    seen.add(mat.session_uid)
                    for node in mat.node_tree.nodes:
                        note((node.name, node.type))
                        for sock in node.inputs:
                            if hasattr(sock, "default_value") and sock.type in {"VALUE", "RGBA", "VECTOR"}:
                                x = sock.default_value
                                note(tuple(x) if sock.type != "VALUE" else x)
        for item in key_data(obj):
            if isinstance(item, np.ndarray):
                h.update(item)
            else:
                note(item)
        if data is None or data.session_uid in seen:
            continue
        seen.add(data.session_uid)
        if obj.type == "MESH":
            note(mesh_size(data))
            for seq, prop, n, dtype in (
                (data.vertices, "co", 3, np.float32),
                (data.edges, "vertices", 2, np.int32),
                (data.loops, "vertex_index", 1, np.int32),
                (data.polygons, "loop_start", 1, np.int32),
                (data.polygons, "material_index", 1, np.int32),
            ):
                h.update(values(seq, prop, n, dtype))
        elif obj.type == "CAMERA":
            note((data.type, data.lens, data.ortho_scale, data.shift_x, data.shift_y))
        elif obj.type == "LIGHT":
            note((data.type, data.energy, tuple(data.color), getattr(data, "size", None)))
        elif obj.type == "FONT":
            note((data.body, data.size, data.extrude, data.bevel_depth))
        elif obj.type == "CURVE":
            for spline in data.splines:
                h.update(values(spline.points, "co", 4, np.float32))
                h.update(values(spline.bezier_points, "co", 3, np.float32))
    return h.hexdigest()


def snapshot(scene, offset=0, limit=50, selected_only=False):
    items = sorted(scene.objects, key=lambda o: o.name.casefold())
    selected = {o.session_uid for o in getattr(bpy.context, "selected_objects", ())}
    if selected_only:
        items = [o for o in items if o.session_uid in selected]
    objects = []
    size = 0
    for o in items[offset : offset + limit]:
        row = {**object_info(o), "selected": o.session_uid in selected}
        size += len(json.dumps(row, ensure_ascii=True))
        if size > 44000:
            break
        objects.append(row)
    end = offset + len(objects)
    return {
        "scene": scene.name,
        "base": revision(scene),
        "blender": bpy.app.version_string,
        "frame": scene.frame_current,
        "range": [scene.frame_start, scene.frame_end],
        "fps": scene.render.fps / scene.render.fps_base,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y],
        "camera": scene.camera and scene.camera.name,
        "total": len(items),
        "counts": dict(Counter(o.type for o in items)),
        "next": end if end < len(items) else None,
        "objects": objects,
    }
