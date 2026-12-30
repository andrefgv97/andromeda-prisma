# SPDX-License-Identifier: GPL-3.0-or-later
"""Data-block constructors shared by scene operations and the example."""

import math
from math import cos, sin, tau

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

from .schema import Invalid


def linear(color):
    def channel(i):
        c = int(color[i : i + 2], 16) / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return tuple(channel(i) for i in (1, 3, 5))


def material(name, color, metallic=0, roughness=0.38, emission=0, emission_color=None):
    mat = bpy.data.materials.new(name)
    rgba = (*linear(color), 1.0)
    mat.diffuse_color = rgba
    mat.metallic = metallic
    mat.roughness = roughness
    inputs = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs
    inputs["Base Color"].default_value = rgba
    inputs["Roughness"].default_value = roughness
    inputs["Metallic"].default_value = metallic
    inputs["Emission Color"].default_value = (*linear(emission_color or color), 1.0)
    inputs["Emission Strength"].default_value = emission
    return mat


def world(name, color, strength):
    w = bpy.data.worlds.new(name)
    w.color = linear(color)
    background = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs["Color"].default_value = (*w.color, 1.0)
    background.inputs["Strength"].default_value = strength
    return w


def shape_mesh(name, vertices, faces, smooth=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    if data.validate(verbose=False):
        raise Invalid("Blender detectó una malla no válida.")
    data.update()
    if smooth:
        data.shade_smooth()
    return data


def torus(name, major, minor, segments=64, sides=16, smooth=True):
    verts = []
    faces = []
    for i in range(segments):
        a = i * tau / segments
        for j in range(sides):
            b = j * tau / sides
            width = major + minor * cos(b)
            verts.append((width * cos(a), width * sin(a), minor * sin(b)))
            k = (i + 1) % segments
            following = (j + 1) % sides
            faces.append((i * sides + j, k * sides + j, k * sides + following, i * sides + following))
    return shape_mesh(name, verts, faces, smooth)


def primitive(name, shape, size=2, depth=None, segments=32, tube=None, smooth=None):
    if shape == "empty":
        return None
    if smooth is None:
        smooth = shape in ("sphere", "torus")
    if shape == "torus":
        return torus(name, size * 0.5, tube or 0.1 * size, segments, max(8, segments // 3), smooth)
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    try:
        # The BMesh operators fill only an existing loop layer, even with calc_uvs=True.
        bm.loops.layers.uv.verify()
        if shape == "cube":
            bmesh.ops.create_cube(bm, size=size, calc_uvs=True)
        elif shape == "plane":
            bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=size * 0.5, calc_uvs=True)
        elif shape == "sphere":
            bmesh.ops.create_uvsphere(
                bm, u_segments=segments, v_segments=max(3, segments // 2), radius=size * 0.5, calc_uvs=True
            )
        elif shape == "icosphere":
            bmesh.ops.create_icosphere(bm, subdivisions=3, radius=size * 0.5, calc_uvs=True)
        elif shape in ("cone", "cylinder"):
            bmesh.ops.create_cone(
                bm,
                cap_ends=True,
                cap_tris=False,
                segments=segments,
                radius1=size * 0.5,
                radius2=0 if shape == "cone" else size * 0.5,
                depth=depth or size,
                calc_uvs=True,
            )
        else:
            raise Invalid("Forma inexistente")
        bm.normal_update()
        for f in bm.faces:
            f.smooth = smooth and (shape not in ("cylinder", "cone") or abs(f.normal.z) < 0.9999)
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()
    return mesh


def path(name, points, radius=0.025, closed=False):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    curve.bevel_resolution = 3
    curve.use_fill_caps = True
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for point, v in zip(spline.points, points, strict=True):
        point.co = (*v, 1)
    spline.use_cyclic_u = closed
    return curve


def text(name, body, size=1, depth=0.04, bevel=0.008):
    curve = bpy.data.curves.new(name, "FONT")
    curve.body = body
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    curve.size = size
    curve.extrude = depth
    curve.bevel_depth = bevel
    curve.resolution_u = 6
    curve.bevel_resolution = 2
    return curve


def lamp(name, kind="AREA", energy=None, color="#ffffff", size=None):
    light = bpy.data.lights.new(name, kind)
    light.energy = energy if energy is not None else (3 if kind == "SUN" else 450)
    light.color = linear(color)
    if kind == "AREA":
        light.shape = "DISK"
        light.size = size or 4
    elif kind in {"POINT", "SPOT"}:
        light.shadow_soft_size = size or 0.15
    elif kind == "SUN" and size:
        light.angle = math.radians(min(size, 180))
    return light


def camera(name, lens=50):
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.clip_start = 0.01
    data.clip_end = 20000
    return data


def aim(obj, target):
    bpy.context.view_layer.update()
    delta = Vector(target) - obj.matrix_world.translation
    if delta.length < 1e-6:
        raise Invalid("El destino coincide con el origen.")
    rot = delta.to_track_quat("-Z", "Y")
    obj.matrix_world = Matrix.LocRotScale(obj.matrix_world.translation, rot, obj.matrix_world.to_scale())


def place(obj, step):
    if "location" in step:
        obj.location = step["location"]
    if "offset" in step:
        obj.location += Vector(step["offset"])
    if "rotation" in step:
        obj.rotation_mode = "XYZ"
        obj.rotation_euler = Euler(tuple(map(math.radians, step["rotation"])))
    if "scale" in step:
        obj.scale = step["scale"]


def modifier(obj, step):
    kind = step["kind"]
    type_ = {"subdivision": "SUBSURF"}.get(kind, kind.upper())
    m = obj.modifiers.new("Prisma · " + kind, type_)
    if kind == "bevel":
        m.width = step.get("width", 0.06)
        m.segments = step.get("segments", 3)
        m.limit_method = "ANGLE"
        m.harden_normals = True
    elif kind == "solidify":
        m.thickness = step.get("width", 0.05)
    elif kind == "subdivision":
        m.levels = m.render_levels = step.get("levels", 1)
    elif kind == "array":
        m.count = step.get("count", 3)
        m.relative_offset_displace = step.get("offset", [1.2, 0, 0])
    elif kind == "mirror":
        m.use_axis = tuple(step.get("axis", "X") == axis for axis in "XYZ")
    return m
