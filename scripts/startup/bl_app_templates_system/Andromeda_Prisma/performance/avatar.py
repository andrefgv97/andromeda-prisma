# SPDX-License-Identifier: GPL-3.0-or-later
"""Lira, an original astronomical automaton. Build the same armature for Blender and glTF."""

import math
from collections import defaultdict
from math import cos, sin, tau

import bpy
from mathutils import Vector

from .. import geometry as geo

UP = Vector((0, 0, 1))
FRONT = Vector((0, -1, 0))
RIGHT = Vector((1, 0, 0))

# name, display / base color, metal, roughness, light
FINISH = {
    "Porcelana": ("#ecebff", 0.22, 0.24, 0),
    "Nácar": ("#a6a0eb", 0.42, 0.24, 0),
    "Amatista": ("#7453ea", 0.42, 0.26, 0),
    "Órbita": ("#362273", 0.55, 0.24, 0),
    "Noche": ("#211935", 0.3, 0.36, 0),
    "Cristal": ("#100e2c", 0.25, 0.23, 0.12),
    "Cobre": ("#c46a38", 0.74, 0.32, 0),
    "Oro": ("#ffbd60", 0.72, 0.24, 0.035),
    "Luz": ("#74fff6", 0.12, 0.18, 1.05),
    "Agua": ("#25d8ff", 0.23, 0.23, 0.45),
    "Coral": ("#ff81ac", 0.18, 0.26, 0.54),
    "Estrella": ("#fff5c9", 0.12, 0.22, 0.9),
}


def signed(x, power):
    return math.copysign(abs(x) ** power, x)


class Mesh:
    """Accumulate islands per bone, with named vertex offsets for facial expressions."""

    def __init__(self):
        self.positions = []
        self.polys = []
        self.materials = []
        self.groups = defaultdict(list)
        self.offsets = defaultdict(dict)
        self.bone = "Head"

    def point(self, co, delta=None):
        i = len(self.positions)
        self.positions.append(Vector(co))
        self.groups[self.bone].append(i)
        if delta:
            for key, value in delta.items():
                self.offsets[key][i] = Vector(value)
        return i

    def polygon(self, mat, *index):
        self.polys.append(index)
        self.materials.append(mat)

    def join(self, mat, rows, *, loop=False, cap=False):
        n = len(rows[0])
        for r in range(len(rows) if loop else len(rows) - 1):
            a, b = rows[r], rows[(r + 1) % len(rows)]
            for j in range(n):
                k = (j + 1) % n
                self.polygon(mat, a[j], a[k], b[k], b[j])
        if cap:
            self.polygon(mat, *reversed(rows[0]))
            self.polygon(mat, *rows[-1])

    def lathe(self, mat, a, b, profile, n=28, depth=1.0, power=1.0):
        start, end = Vector(a), Vector(b)
        axis = (end - start).normalized()
        u = RIGHT if abs(axis.x) < 0.88 else FRONT
        v = axis.cross(u).normalized()
        u = v.cross(axis)
        rings = []
        for f, r in profile:
            center = start.lerp(end, f)
            rings.append(
                [
                    self.point(
                        center
                        + u * (r * signed(cos(tau * j / n), power))
                        + v * (r * depth * signed(sin(tau * j / n), power))
                    )
                    for j in range(n)
                ]
            )
        self.join(mat, rings, cap=True)

    def oval(self, mat, center, r, n=24, levels=14, power=1.0, tilt=0.0):
        mid = Vector(center)
        rx, ry, rz = r if isinstance(r, tuple) else (r,) * 3

        def pos(a, b):
            p = rx * signed(cos(a), power) * signed(cos(b), power)
            q = ry * signed(sin(a), power) * signed(cos(b), power)
            z = rz * signed(sin(b), power)
            return mid + Vector((p * cos(tilt) - z * sin(tilt), q, p * sin(tilt) + z * cos(tilt)))

        rows = []
        for k in range(1, levels):
            b = (k / levels - 0.5) * math.pi
            rows.append([self.point(pos(tau * j / n, b)) for j in range(n)])
        self.join(mat, rows)
        top, bottom = self.point(pos(0, tau / 4)), self.point(pos(0, -tau / 4))
        for j in range(n):
            k = (j + 1) % n
            self.polygon(mat, bottom, rows[0][k], rows[0][j])
            self.polygon(mat, top, rows[-1][j], rows[-1][k])

    def seal(self, mat, center, axis, r, thick, n=32, *, width=1.0):
        axis = Vector(axis).normalized() * thick * 0.5
        self.lathe(
            mat,
            Vector(center) - axis,
            Vector(center) + axis,
            [(0, r * 0.88), (0.1, r * 0.97), (0.25, r), (0.75, r), (0.9, r * 0.97), (1, r * 0.88)],
            n,
            width,
        )

    def cable(self, mat, coords, radius, width=8, closed=False, offsets=None):
        pts = list(map(Vector, coords))
        rings = []
        for i, p in enumerate(pts):
            prev = pts[i - 1] if i or closed else p
            nxt = pts[(i + 1) % len(pts)] if i + 1 < len(pts) or closed else p
            direction = (nxt - prev).normalized()
            axis = FRONT if abs(direction.y) < 0.97 else UP
            v = direction.cross(axis).normalized()
            u = v.cross(direction)
            r = radius(i / (len(pts) - 1)) if callable(radius) else radius
            rings.append(
                [
                    self.point(
                        p + (u * cos(tau * k / width) + v * sin(tau * k / width)) * r,
                        offsets[i] if offsets else None,
                    )
                    for k in range(width)
                ]
            )
        self.join(mat, rings, loop=closed, cap=not closed)

    def hoop(self, mat, center, rx, ry, radius, tilt=0, n=64):
        center = Vector(center)
        self.cable(
            mat,
            [
                center
                + Vector(
                    (
                        rx * cos(tau * j / n),
                        ry * sin(tau * j / n) * cos(tilt),
                        ry * sin(tau * j / n) * sin(tilt),
                    )
                )
                for j in range(n)
            ],
            radius,
            8,
            True,
        )

    def star(self, mat, center, r, depth=0.027, aspect=1.0):
        mid = Vector(center)
        tip = self.point(mid + FRONT * depth)
        back = self.point(mid - FRONT * depth * 0.65)
        ring = []
        for k in range(8):
            size = r * (0.36 if k % 2 else 1)
            ring.append(
                self.point(mid + Vector((aspect * size * cos(tau * k / 8), 0, size * sin(tau * k / 8))))
            )
        for i, j in zip(ring, ring[1:] + ring[:1], strict=True):
            self.polygon(mat, i, j, tip)
            self.polygon(mat, j, i, back)

    def build(self, name, rig, mats):
        data = geo.shape_mesh(name, self.positions, self.polys, True)
        used = sorted(set(self.materials))
        for name_ in used:
            data.materials.append(mats[name_])
        data.polygons.foreach_set("material_index", [used.index(m) for m in self.materials])
        obj = bpy.data.objects.new(name, data)
        bpy.context.scene.collection.objects.link(obj)
        for bone, indices in self.groups.items():
            obj.vertex_groups.new(name=bone).add(indices, 1.0, "REPLACE")
        obj.parent = rig
        if self.offsets:
            obj.shape_key_add(name="Basis", from_mix=False)
            for channel, points in sorted(self.offsets.items()):
                shape = obj.shape_key_add(name=channel[0].lower() + channel[1:], from_mix=False)
                shape.value = 0.0
                for i, offset in points.items():
                    shape.data[i].co = self.positions[i] + offset
        obj.modifiers.new("Lira", "ARMATURE").object = rig
        return obj


def skeleton():
    """Neutral rest pose, facing -Y. Left means the actor's own left (+X)."""
    joints = {}

    def bone(name, base, tip, parent=None):
        joints[name] = (Vector(base), Vector(tip), parent)

    bone("Hips", (0, 0, 1.56), (0, 0, 1.91))
    bone("Spine", (0, 0, 1.91), (0, 0, 2.90), "Hips")
    bone("Neck", (0, 0, 2.90), (0, 0, 3.23), "Spine")
    bone("Head", (0, 0, 3.23), (0, 0, 4.42), "Neck")
    for side, s in (("L", 1), ("R", -1)):
        shoulder = Vector((s * 0.62, 0, 2.81))
        elbow = Vector((s * 0.855, 0.045, 2.15))
        wrist = Vector((s * 0.98, -0.112, 1.59))
        palm = wrist + Vector((s * 0.015, -0.03, -0.203))
        hip = Vector((s * 0.242, 0, 1.70))
        knee = Vector((s * 0.273, -0.05, 1.02))
        ankle = Vector((s * 0.30, 0, 0.285))
        bone("UpperArm." + side, shoulder, elbow, "Spine")
        bone("LowerArm." + side, elbow, wrist, "UpperArm." + side)
        bone("Hand." + side, wrist, palm, "LowerArm." + side)
        bone("UpperLeg." + side, hip, knee, "Hips")
        bone("LowerLeg." + side, knee, ankle, "UpperLeg." + side)
        bone("Foot." + side, ankle, (s * 0.32, -0.34, 0.125), "LowerLeg." + side)
        for i, finger in enumerate(("Thumb", "Index", "Middle", "Ring", "Little")):
            base = palm + Vector(((i - 2.5) * s * 0.061, 0, 0.018 if i == 4 else 0))
            if i == 0:
                base = wrist + Vector((-s * 0.088, -0.008, -0.086))
            parent = "Hand." + side
            for j in range(3):
                z = (0.075, 0.064, 0.052)[j] * (0.81, 1, 1.074, 1, 0.84)[i]
                tip = base + Vector(
                    (
                        (-0.048 if j == 0 else -0.022) * s if i == 0 else (i - 2.5) * s * 0.006,
                        -0.01 + j * 0.007,
                        -z,
                    )
                )
                key = finger + str(j + 1) + "." + side
                bone(key, base, tip, parent)
                parent = key
                base = tip
    return joints


def build_rig(joints):
    data = bpy.data.armatures.new("Lira")
    rig = bpy.data.objects.new("Lira", data)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for name, (start, end, parent) in joints.items():
            b = data.edit_bones.new(name)
            b.head = start
            b.tail = end
            if parent:
                b.parent = data.edit_bones[parent]
            b.use_deform = True
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    rig["prisma_actor"] = "Lira"
    rig.data.display_type = "STICK"
    rig.hide_render = False
    return rig


def limbs(m, joints):
    for side, s in (("L", 1), ("R", -1)):
        for region, rad in (
            ("UpperArm", 0.147),
            ("LowerArm", 0.146),
            ("UpperLeg", 0.195),
            ("LowerLeg", 0.194),
        ):
            m.bone = region + "." + side
            p, q, _ = joints[m.bone]
            d = (q - p).normalized()
            upper = region.startswith("Upper")
            leg = region.endswith("Leg")
            m.oval("Noche", p, rad * 0.88, 20, 12)
            m.seal("Oro", p + RIGHT * (rad * 0.81 * s), RIGHT, rad * 0.51, 0.046, 24)
            m.seal("Órbita", p + RIGHT * (rad * 0.962 * s), RIGHT, rad * 0.33, 0.02, 20)
            m.seal("Agua", p + RIGHT * (rad * 1.036 * s), RIGHT, rad * 0.17, 0.02, 16)
            m.lathe("Órbita", p, q, [(0.02, rad * 0.54), (0.97, rad * 0.6)], 18)
            for i in (0.14, 0.86, 0.91):
                m.seal("Oro" if i == 0.86 else "Noche", p.lerp(q, i), d, rad * 0.73, 0.032, 22)
            if upper:
                profile = [
                    (0.16, 0.72),
                    (0.21, 0.92),
                    (0.29, 1.0),
                    (0.42, 1.0),
                    (0.72, 0.85),
                    (0.79, 0.76),
                    (0.82, 0.64),
                ]
            else:
                profile = [
                    (0.18, 0.76),
                    (0.22, 0.955),
                    (0.29, 1.04),
                    (0.41, 1.06),
                    (0.72, 0.81),
                    (0.81, 0.8),
                    (0.83, 0.72),
                ]
            m.lathe(
                "Porcelana" if not leg or not upper else "Nácar",
                p,
                q,
                [(f, v * rad) for f, v in profile],
                24,
            )
            if not upper:
                m.seal("Amatista", p.lerp(q, 0.784), d, rad * 0.83, 0.076, 24)
                m.seal("Luz", p.lerp(q, 0.737), d, rad * 0.85, 0.018, 24)
                m.seal("Oro", p.lerp(q, 0.837), d, rad * 0.805, 0.017, 24)
                m.star("Oro", p.lerp(q, 0.38) + FRONT * (rad * 1.058), 0.071, 0.014, 0.71)
            if region == "UpperArm":
                m.oval("Amatista", p + Vector((0.032 * s, 0, 0.043)), (0.213, 0.21, 0.192), 28, 14)
                m.seal("Oro", p + Vector((0.029 * s, 0, 0.019)), d, 0.219, 0.041, 32)
                m.oval("Nácar", p + Vector((0.038 * s, 0, 0.089)), (0.202, 0.207, 0.164), 24, 12)
                m.star("Estrella", p + Vector((0.05 * s, -0.202, 0.095)), 0.066, 0.012, 0.68)
        m.bone = "Hand." + side
        a, b, _ = joints[m.bone]
        mid = a.lerp(b, 0.58)
        m.oval("Noche", a, 0.093, 16, 10)
        m.oval("Porcelana", mid, (0.145, 0.083, 0.124), 20, 12, 0.72)
        m.star("Amatista", mid + FRONT * 0.084, 0.065, 0.012, 0.72)
        m.star("Luz", mid + FRONT * 0.096, 0.033, 0.009, 0.72)
        for finger in ("Thumb", "Index", "Middle", "Ring", "Little"):
            for j in range(1, 4):
                m.bone = finger + str(j) + "." + side
                p, q, _ = joints[m.bone]
                r = 0.026 if finger != "Thumb" else 0.031
                m.oval("Órbita", p, r * 0.91, 10, 6)
                m.lathe(
                    "Porcelana" if j != 3 else "Nácar",
                    p,
                    q,
                    [(0.08, r * 0.7), (0.19, r), (0.68, r * 0.96), (0.98, r * 0.75)],
                    10,
                )
                if j == 3:
                    m.oval("Nácar", q, r * 0.74, 10, 6)
        m.bone = "Foot." + side
        ankle = joints[m.bone][0]
        mid = ankle + Vector((0, -0.089, -0.104))
        m.oval("Órbita", mid, (0.207, 0.343, 0.189), 24, 12, 0.77)
        m.oval("Porcelana", mid + Vector((0, -0.12, -0.021)), (0.222, 0.289, 0.157), 28, 14, 0.72)
        m.oval("Oro", mid + Vector((0, -0.059, -0.098)), (0.23, 0.36, 0.041), 28, 10, 0.52)
        m.oval("Noche", mid + Vector((0, -0.059, -0.133)), (0.231, 0.361, 0.047), 28, 10, 0.53)
        m.seal("Amatista", ankle + UP * 0.01, UP, 0.184, 0.091)
        m.seal("Oro", ankle + UP * 0.052, UP, 0.182, 0.02)


def body(m):
    m.bone = "Hips"
    m.oval("Noche", (0, 0, 1.784), (0.46, 0.3, 0.28), 32, 16, 0.85)
    m.seal("Amatista", (0, 0, 1.8), UP, 0.448, 0.27, 40, width=0.72)
    m.seal("Oro", (0, 0, 1.87), UP, 0.453, 0.041, 40, width=0.736)
    m.oval("Órbita", (0, -0.305, 1.824), (0.168, 0.072, 0.091), 24, 12, 0.72)
    m.star("Luz", (0, -0.384, 1.837), 0.066, 0.016, 1.15)
    m.bone = "Spine"
    m.lathe(
        "Noche",
        (0, 0, 1.87),
        (0, 0, 2.92),
        [(0, 0.331), (0.14, 0.323), (0.37, 0.39), (0.82, 0.529), (0.9, 0.51), (0.99, 0.302)],
        40,
        depth=0.72,
    )
    for k in range(3):
        m.seal("Órbita", (0, 0, 1.976 + 0.091 * k), UP, 0.351 + k * 0.019, 0.082, 36, width=0.72)
    m.lathe(
        "Porcelana",
        (0, 0, 2.111),
        (0, 0, 2.973),
        [
            (0.0, 0.358),
            (0.07, 0.418),
            (0.28, 0.479),
            (0.53, 0.547),
            (0.73, 0.572),
            (0.84, 0.55),
            (0.92, 0.469),
            (1, 0.326),
        ],
        48,
        depth=0.71,
        power=0.91,
    )
    m.seal("Oro", (0, 0, 2.155), UP, 0.411, 0.036, 40, width=0.735)
    m.oval("Nácar", (0, 0, 2.853), (0.569, 0.386, 0.178), 40, 16, 0.81)
    m.oval("Órbita", (0, 0, 2.914), (0.499, 0.374, 0.147), 36, 14)
    for s in (-1, 1):
        m.cable(
            "Oro",
            [
                (s * 0.48, -0.25, 2.78),
                (s * 0.36, -0.315, 2.766),
                (s * 0.241, -0.37, 2.744),
                (s * 0.135, -0.39, 2.705),
            ],
            0.02,
            10,
        )
    for mat, y, r, depth in (
        ("Noche", -0.366, 0.213, 0.095),
        ("Oro", -0.428, 0.199, 0.053),
        ("Órbita", -0.452, 0.173, 0.035),
        ("Amatista", -0.463, 0.135, 0.024),
    ):
        m.seal(mat, (0, y, 2.633), FRONT, r, depth, 44)
    m.star("Luz", (0, -0.48, 2.633), 0.136, 0.057, 0.84)
    m.star("Estrella", (0, -0.53, 2.633), 0.062, 0.017, 0.72)
    for k in range(3):
        m.oval("Oro", ((k - 1) * 0.053, -0.339, 2.299), 0.014, 10, 6)
    m.bone = "Neck"
    m.seal("Noche", (0, 0, 3.08), UP, 0.213, 0.4, 32)
    m.seal("Oro", (0, 0, 3.027), UP, 0.317, 0.09, 36)
    m.seal("Agua", (0, 0, 3.102), UP, 0.237, 0.051, 36)


def helmet(m):
    m.bone = "Head"
    # Lacquer, gold gasket and soft rectangular glass.
    m.oval("Porcelana", (0, 0, 3.966), (0.888, 0.732, 0.803), 64, 36, 0.86)
    m.oval("Nácar", (0, -0.287, 3.91), (0.863, 0.567, 0.696), 56, 28, 0.85)
    m.oval("Oro", (0, -0.361, 3.922), (0.809, 0.503, 0.636), 80, 44, 0.824)
    m.oval("Cristal", (0, -0.408, 3.922), (0.779, 0.513, 0.606), 92, 56, 0.824)
    for s in (-1, 1):
        for mat, x, r, thick in (
            ("Órbita", 0.837, 0.336, 0.163),
            ("Oro", 0.938, 0.302, 0.062),
            ("Amatista", 0.982, 0.268, 0.062),
            ("Nácar", 1.015, 0.21, 0.063),
            ("Oro", 1.051, 0.136, 0.035),
            ("Luz", 1.072, 0.083, 0.026),
        ):
            m.seal(mat, (s * x, -0.024, 3.848), RIGHT, r, thick, 36)
        m.oval("Oro", (s * 0.901, 0.122, 4.268), (0.078, 0.101, 0.352), 24, 12, 0.89, -s * 0.39)
        m.oval("Amatista", (s * 0.896, 0.081, 4.286), (0.052, 0.111, 0.279), 20, 12, 0.93, -s * 0.39)
        m.oval("Agua", (s * 1.043, 0.12, 4.596), 0.055, 16, 10)
        for k in range(3):
            m.oval("Cobre", (s * (0.734 - 0.038 * k), -0.458, 3.493 - 0.044 * k), 0.021, 12, 8)
    m.oval("Amatista", (0, -0.565, 4.54), (0.207, 0.103, 0.152), 32, 16, 0.82)
    m.star("Oro", (0, -0.678, 4.544), 0.183, 0.06, 0.89)
    m.star("Estrella", (0, -0.731, 4.544), 0.108, 0.031, 0.76)
    m.hoop("Oro", (0, 0.104, 4.715), 0.647, 0.462, 0.021, -0.21)
    m.hoop("Oro", (0, 0.104, 4.747), 0.531, 0.344, 0.009, -0.21)
    m.oval("Agua", (0.57, -0.108, 4.762), 0.053, 16, 10)
    m.oval("Coral", (-0.411, 0.45, 4.637), 0.042, 16, 10)


def visor(x, z, extra=0):
    k = 2 / 0.824
    d = (abs(x) / 0.779) ** k + (abs(z - 3.922) / 0.606) ** k
    return Vector((x, -0.408 - 0.513 * max(0.01, 1 - d) ** (1 / k) - 0.034 - extra, z))


def delta(p, dx, dz):
    return visor(p.x + dx, p.z + dz) - visor(p.x, p.z)


def face(m):
    m.bone = "Head"
    for side, s in (("Left", 1), ("Right", -1)):
        # Display eyes, a bright iris and two reflections on each side.
        for mat, rx, rz, x0, z0, depth in (
            ("Agua", 0.122, 0.171, 0, 0, 0.01),
            ("Luz", 0.106, 0.154, 0, 0, 0.018),
            ("Órbita", 0.074, 0.119, 0, 0.016, 0.038),
            ("Estrella", 0.033, 0.046, -0.029, 0.083, 0.053),
            ("Luz", 0.015, 0.019, 0.035, -0.052, 0.05),
        ):

            def point(a, r, x0=x0, z0=z0, rx=rx, rz=rz, depth=depth, side=side, s=s):
                x = x0 + r * rx * cos(a)
                z = z0 + r * rz * sin(a)
                p = visor(s * 0.3 + x, 3.94 + z, depth)
                # Blink into a small arc. Preserve the glint inside the upper lid.
                shut = -z * 0.937 - 0.018 - 0.017 * (x / 0.12) ** 2
                return m.point(
                    p,
                    {
                        "EyeBlink" + side: delta(p, 0, shut),
                        "EyeWide" + side: delta(p, 0.08 * x, 0.19 * z),
                        "EyeSquint" + side: delta(p, 0, -0.26 * z + 0.017),
                        "EyeLookDown" + side: delta(p, 0, -0.06),
                        "EyeLookUp" + side: delta(p, 0, 0.054),
                        "EyeLookIn" + side: delta(p, -0.066 * s, 0),
                        "EyeLookOut" + side: delta(p, 0.066 * s, 0),
                        "CheekSquint" + side: delta(p, 0, 0.012 - 0.09 * z),
                    },
                )

            center = point(0, 0)
            ring = [point(tau * k / 24, 1) for k in range(24)]
            for i in range(24):
                m.polygon(mat, center, ring[i], ring[(i + 1) % 24])
        line = []
        offsets = []
        for i in range(11):
            t = i / 10
            p = visor(s * (0.188 + 0.236 * t), 4.185 + 0.044 * sin(math.pi * t) + 0.018 * (1 - t), 0.03)
            line.append(p)
            offsets.append(
                {
                    "BrowInnerUp": delta(p, 0, 0.071 * (1 - t)),
                    "BrowOuterUp" + side: delta(p, 0.012 * s, 0.091 * t + 0.018),
                    "BrowDown" + side: delta(p, -s * 0.025, -0.103 * (1 - t) + 0.011),
                }
            )
        m.cable("Estrella", line, lambda f: 0.012 + 0.009 * sin(f * math.pi), 6, offsets=offsets)
        for k in range(3):
            line, offsets = [], []
            for i in range(2):
                p = visor(s * (0.405 + 0.045 * k + i * 0.018), 3.745 + 0.045 * i, 0.009)
                line.append(p)
                offsets.append(
                    {
                        "CheekPuff": delta(p, s * 0.021, 0.027),
                        "CheekSquint" + side: delta(p, 0, 0.047),
                        "NoseSneer" + side: delta(p, -0.036 * s, 0.053),
                    }
                )
            m.cable("Coral", line, 0.011, 6, offsets=offsets)
    # The two arcs of the mouth share corners. Open, purse and smile are independent.
    for top in (-1, 1):
        line, offsets = [], []
        for k in range(25):
            u = k / 12 - 1
            weight = abs(u)
            side = "Left" if u >= 0 else "Right"
            w = 1 - u * u
            p = visor(0.183 * u, 3.704 + 0.052 * u * u + top * 0.005 * w, 0.036)
            line.append(p)
            upper = 1 if top == 1 else 0
            lower = 1 - upper
            d = {
                "JawOpen": (0, (0.026 * upper - 0.168 * lower) * w - 0.034),
                "MouthClose": (0, -0.08 * top * w),
                "MouthFunnel": (-0.074 * u, 0.046 * top * w),
                "MouthPucker": (-0.097 * u, 0.022 * w * top - 0.034 * weight),
                "MouthSmile" + side: (0.059 * u, 0.095 * weight),
                "MouthFrown" + side: (-0.011 * u, -0.127 * weight),
                "MouthDimple" + side: (0.024 * u, 0.019 * weight),
                "MouthStretch" + side: (0.09 * u, 0.009 * weight),
                "MouthRollLower": (0, 0.032 * lower * w),
                "MouthRollUpper": (0, -0.019 * upper * w),
                "MouthShrugLower": (0, 0.031 * lower * w),
                "MouthShrugUpper": (0, 0.037 * upper * w),
                "MouthPress" + side: (-0.018 * u, -0.02 * weight * top * w),
                "MouthLowerDown" + side: (0.021 * u, -0.122 * weight * lower * w),
                "MouthUpperUp" + side: (0.02 * u, 0.11 * weight * upper * w),
                "MouthLeft": (0.095, 0),
                "MouthRight": (-0.095, 0),
                "JawLeft": (0.05 * lower * w, 0),
                "JawRight": (-0.05 * lower * w, 0),
            }
            moves = {name: delta(p, x, z) for name, (x, z) in d.items()}
            moves["JawForward"] = Vector((0, -0.034, 0))
            offsets.append(moves)
        m.cable("Luz", line, lambda f: 0.012 + 0.006 * sin(math.pi * f), 8, offsets=offsets)
    p = visor(0, 3.665, -0.169)
    # Recessed pink tongue, visible only when the source supplies this ARKit channel.
    ring = []
    t = m.point(p, {"TongueOut": (0, -0.207, -0.054)})
    for i in range(20):
        a = i / 20 * tau
        ring.append(
            m.point(p + Vector((0.066 * cos(a), 0, 0.052 * sin(a))), {"TongueOut": (0, -0.207, -0.054)})
        )
    for i in range(20):
        m.polygon("Coral", t, ring[i], ring[(i + 1) % 20])


def make():
    joints = skeleton()
    rig = build_rig(joints)
    materials = {name: geo.material(name, *args) for name, args in FINISH.items()}
    shell = Mesh()
    limbs(shell, joints)
    body(shell)
    helmet(shell)
    armor = shell.build("Lira · Astrotraje", rig, materials)
    expression = Mesh()
    face(expression)
    mask = expression.build("Lira · Expresión", rig, materials)
    bpy.context.view_layer.update()
    return rig, armor, mask


def stage(scene):
    def put(name, data, co):
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.location = co
        return obj

    scene.world = geo.world("Observatorio", "#41335e", 0.46)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.max_bounces = 5
    scene.cycles.use_denoising = True
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.fps = 30
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1350
    scene.render.resolution_percentage = 100
    scene.render.filepath = "//render/Lira"
    scene.render.film_transparent = False
    for name, pos, energy, color, size in (
        ("Ventana", (-3.8, -4, 7.6), 630, "#fff2df", 4.5),
        ("Azul", (4, -1.7, 4.5), 384, "#93ceff", 3.6),
        ("Halo", (-2, 2.8, 5.2), 870, "#b781ff", 3.2),
        ("Cabello", (1.4, 1, 7.5), 309, "#ffce81", 2.8),
        ("Rebote", (-0.9, -3.5, 1.45), 95, "#ffdae4", 2.3),
    ):
        lamp = put(name, geo.lamp(name, "AREA", energy, color, size), pos)
        geo.aim(lamp, (0, 0, 2.53))
    ground = put("Plató", geo.primitive("Base", "plane", 200), (0, 0, -0.005))
    ground.data.materials.append(geo.material("Índigo", "#251d48", 0.23, 0.34))
    ground.hide_set(True)
    cam = put("Retrato", geo.camera("Lira", 68), (0, -9.6, 3.28))
    geo.aim(cam, (0, 0, 2.48))
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 5.55
    cam.data.passepartout_alpha = 1
    scene.camera = cam
    bpy.context.view_layer.update()


def create():
    scene = bpy.data.scenes.new("Actuación · Lira")
    bpy.context.window.scene = scene
    actor = make()
    stage(scene)
    return scene, actor
