# SPDX-License-Identifier: GPL-3.0-or-later
"""A kinetic astronomical instrument. All meshes and shaders are original and editable."""

import math
import random
from math import cos, sin, tau

import bpy
from mathutils import Vector

from . import geometry as geo
from .engine import add_keys, ids, restore
from .schema import Invalid


def angle(x=0, y=0, z=0):
    return tuple(map(math.radians, (x, y, z)))


def radial_mesh(name, profile, n=144):
    """Revolve a closed radius/height section. Profile runs counter-clockwise."""
    verts = []
    faces = []
    k = len(profile)
    for i in range(n):
        a = tau * i / n
        b = (i + 1) % n
        for j, (r, z) in enumerate(profile):
            verts.append((r * cos(a), r * sin(a), z))
            l2 = (j + 1) % k
            faces.append((i * k + j, b * k + j, b * k + l2, i * k + l2))
    return geo.shape_mesh(name, verts, faces, True)


def engravings(name, radius, n, width, depth, height, *, large=10, skip=0):
    verts = []
    faces = []
    for i in range(n):
        if skip and i % skip == 0:
            continue
        a = tau * i / n
        major = i % large == 0
        d = depth * (1 if major else 0.55 if i % 5 == 0 else 0.29)
        w = width * (1 if major else 0.68 if i % 5 == 0 else 0.40)
        base = len(verts)
        for z in (0, height):
            for r, t in ((radius - d, -w), (radius, -w), (radius, w), (radius - d, w)):
                verts.append((r * cos(a) - t * sin(a), r * sin(a) + t * cos(a), z))
        for face in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            faces.append(tuple(base + p for p in face))
    return geo.shape_mesh(name, verts, faces)


def planet_mat(name, palette, *, luminous=0.23):
    """Storm bands follow the surface in generated (local) coordinates."""
    m = geo.material(name, palette[3][1], 0.13, 0.37)
    graph = m.node_tree
    nodes = graph.nodes

    def node(kind, x, y):
        n = nodes.new("ShaderNode" + kind)
        n.location = (x, y)
        return n

    def link(a, output, b, input_):
        graph.links.new(a.outputs[output], b.inputs[input_])

    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    output = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
    bsdf.location = (600, 200)
    output.location = (920, 200)
    bsdf.inputs["Coat Weight"].default_value = 0.19
    bsdf.inputs["Coat Roughness"].default_value = 0.27
    coord = node("TexCoord", -1210, 180)
    noise = node("TexNoise", -985, 85)
    noise.inputs["Scale"].default_value = 3.1
    noise.inputs["Detail"].default_value = 6
    noise.inputs["Roughness"].default_value = 0.59
    noise.inputs["Distortion"].default_value = 1.9
    link(coord, "Generated", noise, "Vector")
    shift = node("VectorMath", -750, 100)
    shift.operation = "SCALE"
    shift.inputs["Scale"].default_value = 0.17
    link(noise, "Color", shift, 0)
    perturb = node("VectorMath", -530, 260)
    perturb.operation = "ADD"
    link(coord, "Generated", perturb, 0)
    link(shift, "Vector", perturb, 1)
    anisotropic = node("VectorMath", -320, 260)
    anisotropic.operation = "MULTIPLY"
    anisotropic.inputs[1].default_value = (1.1, 1.1, 6.4)
    link(perturb, "Vector", anisotropic, 0)
    bands = node("TexNoise", -110, 260)
    bands.inputs["Scale"].default_value = 3.85
    bands.inputs["Detail"].default_value = 5
    bands.inputs["Roughness"].default_value = 0.58
    bands.inputs["Distortion"].default_value = 0.2
    link(anisotropic, "Vector", bands, "Vector")
    ramp = node("ValToRGB", 145, 240)
    cr = ramp.color_ramp
    cr.elements.remove(cr.elements[1])
    for i, (pos, col) in enumerate(palette):
        el = cr.elements.new(pos) if i else cr.elements[0]
        el.position = pos
        el.color = (*geo.linear(col), 1.0)
    link(bands, "Fac", ramp, "Fac")
    link(ramp, "Color", bsdf, "Base Color")
    link(ramp, "Color", bsdf, "Emission Color")
    bsdf.inputs["Emission Strength"].default_value = luminous
    bump = node("Bump", 340, -114)
    bump.inputs["Distance"].default_value = 0.006
    bump.inputs["Strength"].default_value = 0.22
    link(bands, "Fac", bump, "Height")
    link(bump, "Normal", bsdf, "Normal")
    return m


def watch(collection, center=(0, 0, 0)):
    """The engraved base and its luminous enamel compass."""
    objs = []

    def obj(label, data, xyz=(0, 0, 0), mat=None, rot=(0, 0, 0), parent=None):
        o = bpy.data.objects.new(label, data)
        collection.objects.link(o)
        o.parent = parent
        o.location = xyz
        o.rotation_euler = rot
        if mat:
            o.data.materials.append(mat)
            o.color = mat.diffuse_color
        if not data:
            o.empty_display_type = "PLAIN_AXES"
            o.empty_display_size = 0.18
        objs.append(o)
        return o

    def ring(label, xyz, r, b, mat, rot=(0, 0, 0), parent=None):
        return obj(label, geo.torus(label, r, b, 144, 10), xyz, mat, rot, parent)

    def solid(label, xyz, r, h, mat, b=0.012, parent=None, rot=(0, 0, 0), n=144):
        o = obj(label, geo.primitive(label, "cylinder", r * 2, h, n, smooth=True), xyz, mat, rot, parent)
        if b:
            geo.modifier(o, {"kind": "bevel", "width": b, "segments": 3})
        return o

    def sphere(label, xyz, r, mat, parent=None, n=56):
        return obj(label, geo.primitive(label, "sphere", r * 2, segments=n), xyz, mat, parent=parent)

    return obj, ring, solid, sphere, objs


def studio_stars(obj):
    rng = random.Random(301)
    positions, faces = [], []
    front = Vector((3.85, -12.8, 0)).normalized()
    right = Vector((-front.y, front.x, 0))
    up = Vector((0, 0, 1))
    for i in range(380):
        p = right * rng.uniform(-7, 7) + up * rng.uniform(0.48, 6.0) - front * rng.uniform(3.0, 5.5)
        radius = 0.0035 + rng.random() ** 4 * 0.013
        if i % 16 == 1:
            radius *= 2.9
        base = len(positions)
        n = 8
        for k in range(n):
            a = k * tau / n
            r = radius * (0.19 if k % 2 and i % 16 == 1 else 1.0)
            positions.append(p + right * (r * cos(a)) + up * (r * sin(a)))
        faces.append(tuple(range(base, base + n)))
    data = geo.shape_mesh("Polvo estelar", positions, faces)
    stars = obj(
        "Polvo estelar", data, mat=geo.material("Cielo · estrellas", "#adc4ff", 0.0, 0.4, 1.2, "#b39cff")
    )
    stars.visible_shadow = False
    stars.visible_diffuse = False
    stars.visible_glossy = False
    stars.hide_select = True
    return stars


def night_floor():
    floor = geo.material("Terciopelo · infinito", "#120e28", 0.31, 0.32)
    tree = floor.node_tree
    bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    coord = tree.nodes.new("ShaderNodeTexCoord")
    coord.location = (-920, 0)
    gradient = tree.nodes.new("ShaderNodeSeparateXYZ")
    gradient.location = (-690, 0)
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-490, 0)
    ramp.color_ramp.elements[0].position = 0.32
    ramp.color_ramp.elements[0].color = (*geo.linear("#07041a"), 1)
    ramp.color_ramp.elements[1].position = 1
    ramp.color_ramp.elements[1].color = (*geo.linear("#261351"), 1)
    ramp.color_ramp.elements.new(0.76).color = (*geo.linear("#341d63"), 1)
    tree.links.new(coord.outputs["Window"], gradient.inputs[0])
    tree.links.new(gradient.outputs[1], ramp.inputs[0])
    tree.links.new(ramp.outputs[0], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.83
    return floor


def build(scene):
    def layer(name):
        c = bpy.data.collections.new(name)
        scene.collection.children.link(c)
        return c

    base = layer("01   ·   Astrolabio")
    orbits = layer("02   ·   Órbitas")
    worlds = layer("03   ·   Sistema")
    studio = layer("04   ·   Estudio")
    brass = geo.material("Latón cepillado", "#f2ad59", 0.87, 0.26)
    gold = geo.material("Oro pálido", "#ffce78", 0.8, 0.21)
    bronze = geo.material("Cobre rosa", "#ba6946", 0.82, 0.32)
    enamel = geo.material("Esmalte · noche", "#181433", 0.55, 0.23)
    violet = geo.material("Laca violeta", "#402078", 0.45, 0.22)
    teal = geo.material("Pátina", "#22787e", 0.35, 0.3)
    steel = geo.material("Acero lunar", "#b2c6d9", 0.93, 0.23)
    halo = geo.material("Filamento · ámbar", "#ffe988", 0.2, 0.2, 3.4, "#ffb25b")
    ice = geo.material("Filamento · hielo", "#79f7ff", 0.38, 0.16, 3, "#41cfff")
    plum = geo.material("Filamento · iris", "#d691ff", 0.38, 0.13, 3.5, "#ad55ff")
    obj, ring, solid, sphere, _ = watch(base)
    solid("Zócalo", (0, 0, 0.098), 1.54, 0.196, enamel, 0.048)
    solid("Bisel de bronce", (0, 0, 0.204), 1.62, 0.102, bronze, 0.024)
    ring("Filete exterior", (0, 0, 0.232), 1.608, 0.022, gold)
    solid("Tambor", (0, 0, 0.34), 1.57, 0.184, enamel, 0.025)
    ring("Aro de luz", (0, 0, 0.299), 1.571, 0.009, ice)
    ring("Virola", (0, 0, 0.39), 1.573, 0.014, brass)
    solid("Tapa", (0, 0, 0.459), 1.615, 0.079, brass, 0.018)
    solid("Brújula", (0, 0, 0.511), 1.535, 0.061, enamel, 0.009)
    ring("Canto", (0, 0, 0.524), 1.545, 0.019, gold)
    obj(
        "Minutero", engravings("180 marcas", 1.505, 180, 0.012, 0.187, 0.009, large=15), (0, 0, 0.541), gold
    )
    for i, (r, b, m) in enumerate(
        [
            (1.28, 0.007, brass),
            (1.22, 0.012, brass),
            (1.15, 0.006, ice),
            (0.79, 0.008, brass),
            (0.58, 0.012, gold),
            (0.53, 0.015, bronze),
        ]
    ):
        ring("Graduación " + str(i + 1), (0, 0, 0.544), r, b, m)
    obj(
        "Rosa de los vientos",
        engravings("Rosa", 1.119, 48, 0.017, 0.51, 0.006, large=6),
        (0, 0, 0.542),
        brass,
    )
    for i, char in enumerate("NESO"):
        a = tau * i / 4
        obj(
            "Cardinal " + char,
            geo.text(char, char, 0.16, 0.002, 0),
            (sin(a) * 0.978, cos(a) * 0.978, 0.555),
            gold,
            angle(0, 0, -90 * i),
        )
    for i in range(12):
        a = (i + 0.5) * tau / 12
        solid(
            f"Engaste {i + 1:02d}",
            (1.349 * cos(a), 1.349 * sin(a), 0.545),
            0.035,
            0.014,
            bronze,
            0.003,
            n=20,
        )
        sphere(f"Zafiro {i + 1:02d}", (1.349 * cos(a), 1.349 * sin(a), 0.556), 0.023, ice, n=16)
    solid("Columna", (0, 0, 0.642), 0.43, 0.196, brass, 0.03)
    solid("Laca", (0, 0, 0.655), 0.438, 0.069, violet, 0.011)
    ring("Ecuador del soporte", (0, 0, 0.685), 0.439, 0.009, halo)
    solid("Cuna", (0, 0, 0.753), 0.254, 0.154, enamel, 0.016)
    solid("Pivote", (0, 0, 0.808), 0.162, 0.14, gold, 0.018)

    center = (0, 0, 2.57)
    obj, ring, solid, sphere, _ = watch(orbits)
    gimbal = obj("Meridiano", None, center, rot=angle(90, 0, -12))
    section = [
        (1.732, -0.046),
        (1.742, -0.056),
        (1.81, -0.056),
        (1.824, -0.038),
        (1.824, 0.038),
        (1.81, 0.056),
        (1.742, 0.056),
        (1.732, 0.046),
    ]
    obj("Meridiano · latón", radial_mesh("Sección", section), mat=brass, parent=gimbal)
    ring("Meridiano · filo", (0, 0, 0.052), 1.747, 0.012, gold, parent=gimbal)
    ring("Meridiano · núcleo", (0, 0, 0), 1.823, 0.025, enamel, parent=gimbal)
    obj(
        "Escala celeste",
        engravings("Escala", 1.808, 180, 0.011, 0.07, 0.01, large=15),
        (0, 0, 0.056),
        enamel,
        parent=gimbal,
    )
    ring("Meridiano · luz", (0, 0, 0), 1.722, 0.009, halo, parent=gimbal)
    for i in range(2):
        z = center[2] + (1 if i else -1) * 1.79
        sphere(["Polo sur", "Polo norte"][i], (0, 0, z), 0.105, gold, n=40)
    solid("Corona", (0, 0, 4.422), 0.102, 0.107, enamel, 0.018)
    ring("Corona · aro", (0, 0, 4.47), 0.095, 0.014, brass)
    sphere("Corona · luz", (0, 0, 4.495), 0.055, ice, n=36)

    tilt = angle(0, -20, 0)
    pivot = obj("Inclinación axial", None, center, rot=tilt)
    ring("Órbita de cobre", (0, 0, 0), 1.56, 0.032, bronze, angle(84, 0, 56), pivot)
    ring("Aro interior", (0, 0, 0), 1.50, 0.01, gold, angle(84, 0, 56), pivot)
    solid("Eje norte", (0, 0, 1.32), 0.039, 0.53, gold, 0.005, parent=pivot, n=36)
    solid("Eje sur", (0, 0, -1.32), 0.039, 0.53, gold, 0.005, parent=pivot, n=36)
    for sign in (-1, 1):
        sphere("Junta", (0, 0, 1.57 * sign), 0.074, gold, parent=pivot, n=32)
        solid("Casquillo", (0, 0, 1.17 * sign), 0.129, 0.124, enamel, 0.018, pivot, n=56)
        ring("Ajuste", (0, 0, 1.20 * sign), 0.127, 0.015, brass, parent=pivot)
    belt = obj("Plano orbital", None, center, rot=angle(6, -18, 8))
    for i, (r, b, m) in enumerate(
        [
            (1.26, 0.008, gold),
            (1.44, 0.026, brass),
            (1.506, 0.01, halo),
            (1.668, 0.021, bronze),
            (2.076, 0.018, gold),
            (2.13, 0.008, halo),
            (2.47, 0.012, brass),
        ]
    ):
        ring(f"Órbita {i + 1:02d}", (0, 0, 0), r, b, m, parent=belt)
    obj(
        "Almanaque",
        engravings("Calendario", 1.66, 144, 0.014, 0.108, 0.014, large=12),
        (0, 0, -0.007),
        gold,
        parent=belt,
    )
    for i in range(8):
        a = i * tau / 8
        sphere(
            "Estrella guía",
            (1.662 * cos(a), 1.662 * sin(a), 0),
            0.032,
            ice if i % 2 == 0 else gold,
            parent=belt,
            n=14,
        )

    obj, ring, solid, sphere, _ = watch(worlds)
    planet = planet_mat(
        "Calíope · nubes",
        [
            (0.21, "#120e45"),
            (0.35, "#332569"),
            (0.42, "#5741aa"),
            (0.493, "#7947dd"),
            (0.535, "#bf79ee"),
            (0.565, "#efb7db"),
            (0.599, "#8667ee"),
            (0.65, "#613acc"),
            (0.72, "#2287ac"),
            (0.78, "#93fbff"),
        ],
    )
    core = sphere("Calíope", (0, 0, 0), 1.111, planet, pivot, n=128)
    # The stripes are shader-based in Cycles. Workbench uses a matching enamel color.
    core.color = (*geo.linear("#9665f6"), 1)
    axis = obj("Aguja · 10 s", None, parent=belt)
    moon1 = planet_mat(
        "Pelagia",
        [
            (0.28, "#052640"),
            (0.38, "#206c8c"),
            (0.47, "#17cadd"),
            (0.54, "#7bfafa"),
            (0.61, "#addbef"),
            (0.69, "#08608e"),
        ],
        luminous=0.45,
    )
    a = math.radians(194)
    here = (2.076 * cos(a), 2.076 * sin(a), 0)
    sphere("Pelagia", here, 0.253, moon1, axis)
    ring("Halo de Pelagia", here, 0.326, 0.013, gold, angle(30, 52, 0), axis)
    a = math.radians(-16)
    here = (2.47 * cos(a), 2.47 * sin(a), 0)
    moon2 = planet_mat(
        "Helia",
        [
            (0.27, "#ab2315"),
            (0.41, "#ea5112"),
            (0.5, "#ff980f"),
            (0.555, "#ffb636"),
            (0.6, "#ffe98c"),
            (0.75, "#fff7d5"),
        ],
        luminous=1.25,
    )
    sphere("Helia", here, 0.305, moon2, axis)
    ring("Helia · ecuador", here, 0.392, 0.018, brass, angle(9, 21, -18), axis)
    ring("Helia · luz", here, 0.426, 0.006, halo, angle(9, 21, -18), axis)
    a = math.radians(-71)
    sphere("Nix", (1.44 * cos(a), 1.44 * sin(a), 0), 0.096, steel, axis)
    a = math.radians(49)
    sphere("Rocío", (2.13 * cos(a), 2.13 * sin(a), 0), 0.115, teal, axis)
    a = math.radians(149)
    sphere("Vesta", (2.47 * cos(a), 2.47 * sin(a), 0), 0.082, plum, axis)
    for body, deg in ((axis, 360), (core, -360)):
        add_keys(
            body,
            {
                "keys": [{"frame": 1, "rotation": [0, 0, 0]}, {"frame": 241, "rotation": [0, 0, deg]}],
                "interpolation": "LINEAR",
            },
        )
    obj, ring, solid, sphere, _ = watch(studio)
    for name, xyz, energy, col, size in (
        ("Clave · marfil", (-3.5, -4, 7.8), 680, "#ffe4ce", 4.0),
        ("Relleno · cielo", (5, -1, 4.5), 400, "#99cdff", 3.5),
        ("Ribete · amatista", (-2, 3, 5.5), 860, "#a364ff", 3.8),
        ("Rebote", (0, -6, 1.5), 120, "#ffd4a3", 2),
        ("Destello", (2, 2, 7), 510, "#ffe9c9", 2.5),
    ):
        o = obj(name, geo.lamp(name, "AREA", energy, col, size), xyz)
        geo.aim(o, center)
    floor = night_floor()
    studio_stars(obj)
    surface = obj("Ciclorama", geo.primitive("Plató", "plane", 200), (0, 0, -0.012), floor)
    surface.hide_set(True)
    scene.world = geo.world("Cosmos", "#281b54", 0.38)
    cam = obj("Óptica", geo.camera("Retrato", 60), (3.85, -12.8, 6.64))
    geo.aim(cam, (0, 0, 2.05))
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 9.2
    cam.data.passepartout_alpha = 1
    scene.camera = cam
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 240
    scene.frame_set(1)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.cycles.preview_samples = 12
    scene.cycles.max_bounces = 6
    scene.cycles.use_denoising = True
    scene.render.film_transparent = False
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -0.4
    bpy.context.view_layer.update()
    bpy.context.view_layer.objects.active = core
    core.select_set(True)
    return core


def new():
    source = bpy.context.scene
    if bpy.context.mode != "OBJECT":
        raise Invalid("Cambia al modo Objeto para abrir el ejemplo.")
    before = set(ids())
    try:
        scene = bpy.data.scenes.new("Planetario")
        bpy.context.window.scene = scene
        build(scene)
        return scene
    except Exception:
        restore(source, before)
        raise
