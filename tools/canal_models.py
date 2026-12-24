"""Build Canal meshes for Civ V. Plan coordinates are complex numbers, Z is up.

One bit per exit in BNW order (NE, E, SE, SW, W, NW). Between each pair
of successive exits a continuous quay runs along both arms. The same profile
at radius 32 on every arm lets independently chosen tiles meet.
"""

import runpy
from cmath import rect
from itertools import pairwise
from math import ceil, cos, pi, sin, sqrt, tan
from pathlib import Path

EDGE = 32
HALF_WIDTH = 5.4
WATER = 0.62
# Material slots in CHM_Canal_DIFF. The upper quarter holds the continuous
# water texture. The masonry swatches below are mirrored for the game's V axis.
CHANNEL, SHADE, WALL, CAP, EARTH, DECK, STEEL, IRON, TIMBER = range(-1, 8)


def direction(d):
    return rect(1, (1 - d) * pi / 3)


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y * w - z * v, z * u - x * w, x * v - y * u


def unit(v):
    size = sqrt(sum(x * x for x in v))
    return tuple(x / size for x in v)


# The water swatch repeats every 640 texels horizontally. A diagonal
# neighbor shifts the pattern by half a repeat and 144 rows.
WATER_U = 640 / (2 * EDGE * 1024)
WATER_V = 144 / (sqrt(3) * EDGE * 1024)


class Mesh:
    def __init__(self, terrain, works):
        self.origin = 0j
        self.terrain = terrain
        self.works = works
        self.vertices = []
        self.faces = []
        self.lookup = {}

    def face(self, points, material, bank_normals=None):
        # A distinct normal per plane keeps cut stone sharp. Share vertices
        # across the flat water surface, which needs a fine grid for slopes.
        xyz = [(p.real, p.imag, z) for p, z in points]
        if material == CHANNEL and self.works:
            material = EARTH
        if material == CHANNEL:
            normal, tangent, bitangent = (0, 0, 1), (1, 0, 0), (0, 1, 0)
            uv = [(0.5 + x * WATER_U, 0.125 + y * WATER_V) for x, y, _ in xyz]
        else:
            a, b, c = xyz[:3]
            tangent = unit(tuple(j - i for i, j in zip(a, b)))
            normal = unit(cross(tangent, tuple(j - i for i, j in zip(a, c))))
            bitangent = cross(normal, tangent)
            if material in (WALL, CAP, EARTH) and self.terrain:
                material += 4 * (1 + self.terrain)
            u, v = material % 4, material // 4
            uv = [
                ((u + x) / 4, 0.25 + (v + y) / 16)
                for x, y in ((0.08, 0.08), (0.92, 0.08), (0.92, 0.92), (0.08, 0.92))
            ]
        if bank_normals:
            across = tangent, unit(tuple(y - x for x, y in zip(xyz[3], xyz[2])))
        indices = []
        for i, (p, st) in enumerate(zip(xyz, uv)):
            if bank_normals:
                # Follow the arc at each end of a bank segment. Retain the
                # crease between the vertical wall, bevel and capstone.
                n = bank_normals[i // 2]
                bitangent = -n.imag, n.real, 0
                tangent = across[i // 2]
                normal = cross(tangent, bitangent)
            vertex = (*p, *normal, *tangent, *bitangent, *st, 0)
            index = self.lookup.setdefault(vertex, len(self.vertices))
            if index == len(self.vertices):
                self.vertices.append(vertex)
            indices.append(index)
        for j in range(2, len(indices)):
            self.faces.append((indices[0], indices[j - 1], indices[j]))

    def beam(self, a, b, width, z, top, material, cap=None, rise=0, base_rise=None):
        side = (b - a) * (0.5j * width / abs(b - a))
        ring = [a - side, b - side, b + side, a + side]
        if base_rise is None:
            base_rise = rise
        lower = [(p, z + h) for p, h in zip(ring, (0, base_rise, base_rise, 0))]
        upper = [(p, top + h) for p, h in zip(ring, (0, rise, rise, 0))]
        for j in range(4):
            self.face([lower[j - 1], lower[j], upper[j], upper[j - 1]], material)
        self.face(upper, material if cap is None else cap)

    def water(self, a, b):
        # Fan sectors subdivided radially so the surface can contour with the
        # terrain. Each boundary walks counterclockwise around the basin.
        c = self.origin

        def point(p, t):
            return c + (p - c) * (t / 5), WATER

        for k in range(5):
            face = [point(a, k), point(a, k + 1), point(b, k + 1)]
            if k:
                face.append(point(b, k))
            self.face(face, CHANNEL)


def bank(a, steps, end=EDGE):
    """Sample a bank and its landward normals. steps is the CCW gap in sixths."""
    angle = steps * pi / 3
    b = a * rect(1, angle)
    h = HALF_WIDTH
    # Offset both banks from a common circular centerline. The 60-degree
    # hairpin has less room between its arms than a shallow bend.
    if steps in (3, 6):
        radius = -h
        start = -10 if steps == 6 else 0
    else:
        curve = 9.4 if steps in (1, 5) else 16
        radius = (curve if steps < 3 else -curve) - h
        start = (h + radius) / tan(angle / 2)
    center = (start + (h + radius) * 1j) * a
    count = ceil((end - start) / 3.5)
    for k in range(count):
        yield a * (end - (end - start) * k / count + h * 1j), a * 1j
    segments = max(1, abs(steps - 3) * 8)
    for k in range(1 if steps == 3 else segments + 1):
        normal = a * 1j * rect(1, (angle - pi) * k / segments)
        yield center - normal * radius, normal
    for k in range(1, count + 1):
        yield b * (start + (end - start) * k / count - h * 1j), -b * 1j


# Cross-section shared by the quay and the short lip at each exit.
# Each strip specifies the inner offset and height, outer offset and height, material.
BANK = (
    (0, WATER, 0.60, 0.66, SHADE),
    (0.60, -2, 0.72, 1.28, WALL),
    (0.72, 1.28, 1.02, 1.52, CAP),
    (1.02, 1.52, 1.92, 1.52, CAP),
    (1.92, 1.52, 3.55, -0.24, EARTH),
)


# A city can stand above the adjoining flat Canal. Keep masonry behind the
# sloping earth where the terrain falls away below the city entrance.
CITY_BANK = BANK + ((1.92, 1.52, 1.92, -13, WALL),)


def quay(mesh, profile, strips=BANK):
    for k, ((a, u), (b, v)) in enumerate(pairwise(profile)):
        mesh.water(a, b)
        for d, z, e, w, mat in strips:
            if mesh.works and mat == CAP:
                mat = EARTH
            mesh.face([(a + u * d, z), (a + u * e, w), (b + v * e, w), (b + v * d, z)], mat, (u, v))
        if k % 5 == 2 and abs(a) > 13 and abs(v - u) < 1e-6 and not mesh.works:
            # Low, dark mooring posts along the cut.
            p = a + u * 1.25
            mesh.beam(p - 0.22, p + 0.22, 0.5, 1.44, 2.4, IRON, STEEL)


def mouth(mesh, a, city):
    # Coastlines can recede well into the neighboring water hex. Sink a
    # rounded outlet below water level. A neighboring Canal covers this lip.
    def section(distance, height, inset=0):
        return [
            (a * (EDGE + distance - inset * t * t + HALF_WIDTH * t * 1j), height)
            for t in (-1, -0.75, -0.5, -0.25, 0, 0.25, 0.5, 0.75, 1)
        ]

    edge = section(0, WATER)
    for (p, _), (q, _) in pairwise(edge):
        mesh.water(p, q)
    if city:
        # Carry the full section down until it intersects the neighboring
        # channel. On level ground the entire extension lies below that Canal.
        slope = ((0, 0), (2, 0.85), (4, 2.4), (7, 5.8), (10, 9.6), (12, 13))
        rows = [section(distance, WATER - drop) for distance, drop in slope[1:]]
    else:
        slope = ((0, 0), (1, 0.23), (6, 0.48), (11, 1.8))
        rows = [
            section(1, 0.39),
            section(6, 0.28),
            section(11, 0.18, 1),
            section(15, 0.11, 2),
            section(16, -0.5, 2),
        ]
    for row in rows:
        for (p, q), (r, s) in zip(pairwise(edge), pairwise(row)):
            mesh.face([p, r, s, q], CHANNEL)
        edge = row

    # The city banks follow the water. At the coast, sink the final stones
    # into the sand before the rounded end of the water surface.
    for sign in (-1, 1):
        n = a * sign * 1j
        p = EDGE * a + HALF_WIDTH * n
        for d, z, e, w, mat in CITY_BANK if city else BANK:
            x, y = p + d * n, p + e * n
            for (start, drop), (end, fall) in pairwise(slope):
                lip = [
                    (x + a * start, z - drop),
                    (x + a * end, z - fall),
                    (y + a * end, w - fall),
                    (y + a * start, w - drop),
                ]
                mesh.face(lip if sign == 1 else lip[::-1], mat)


def bridge(mesh, axis, location, rail):
    # A central span on a straight or isolated cut. At junctions bridge a
    # single arm beyond the fan of mouths so no pier plugs another channel.
    def beam(x, y, xx, yy, width, z, top, material, cap=None, rise=0):
        mesh.beam(
            axis * (location + x + 1j * y), axis * (location + xx + 1j * yy), width, z, top, material, cap, rise
        )

    for sign in (-1, 1):
        beam(-2.55, sign * 6.6, 2.55, sign * 6.6, 1.9, -1.5, 3.6, WALL, CAP)
        beam(0, sign * 7, 0, sign * 13.5, 4.6, 2.8, 3.77, WALL, DECK, -3.6)
    if rail:
        beam(0, -7, 0, 7, 4.6, 3, 3.8, IRON, TIMBER)
        for i in range(-6, 7):
            beam(-1.45, i, 1.45, i, 0.37, 3.8, 4, TIMBER)
        for s in (-1, 1):
            beam(s, -7, s, 7, 0.23, 3.91, 4.16, STEEL)
            for end in (-1, 1):
                beam(s, 7 * end, s, 13.5 * end, 0.23, 3.7, 4.15, STEEL, rise=-3.65)
            x = s * 2.14
            beam(x, -7, x, 7, 0.38, 3.52, 4.15, IRON)
            beam(x, -4.8, x, 4.8, 0.4, 6.49, 6.9, STEEL)
            for i in range(-3, 3):
                h = 4 if i % 2 else 6.51
                beam(x, i * 2.4, x, (i + 1) * 2.4, 0.32, h, h + 0.42, STEEL, rise=10.51 - 2 * h)
    else:
        # Masonry voussoirs follow the curved underside of the raised deck.
        beam(0, -7, 0, 7, 4.35, 3.28, 3.78, WALL, DECK)
        for s in (-1, 1):
            x = s * 2.1
            beam(x, -7, x, 7, 0.44, 3.66, 4.38, WALL, CAP)
            for y in (-6.4, 6.4):
                beam(x, y - 0.48, x, y + 0.48, 0.9, 3.5, 4.9, WALL, CAP)
            for j in range(10):
                a, b = j * pi / 10, (j + 1) * pi / 10
                y, z = -5.85 * cos(a), 0.65 + 2.7 * sin(a)
                yy, zz = -5.85 * cos(b), 0.65 + 2.7 * sin(b)
                side = [(axis * (location + x + 1j * t), h) for t, h in ((y, z), (yy, zz), (yy, 3.78), (y, 3.78))]
                mesh.face(side if s > 0 else side[::-1], WALL)
                beam(x, y, x, yy, 0.32, z, z + 0.46, CAP, rise=zz - z)


def landing(mesh, axis):
    # A short timber landing with banded mooring piles beside the quay.
    for x in (26.8, 27.7, 28.6, 29.5, 30.4):
        mesh.beam(axis * (x + 3.6j), axis * (x + 6.2j), 0.86, 0.85, 1.23, TIMBER)
    for x in (26.8, 30.4):
        p = axis * (x + 3.6j)
        for bottom, top, mat in ((0, 2.1, TIMBER), (2.1, 2.6, CAP), (2.6, 3.2, TIMBER), (3.2, 3.5, CAP)):
            mesh.beam(p - axis * 0.32, p + axis * 0.32, 0.64, bottom, top, mat)


def footbridge(mesh, axis):
    # A stepped stone arch just inside the city, clear of the central buildings.
    center = 23 * axis

    def section(x, a, b, width, base, top, material=WALL, rise=0, base_rise=None):
        start, end = center + axis * (x + a * 1j), center + axis * (x + b * 1j)
        mesh.beam(start, end, width, base, top, material, CAP, rise, base_rise)

    def arch(y):
        return 0.38 + 2.9 * sqrt(1 - (y / 6) ** 2)

    section(0, -1, 1, 3.5, arch(1), 4.22)
    for x in (-1.56, 1.56):
        section(x, -1, 1, 0.4, 4.2, 5.1)
        section(x, -1, 1, 0.49, arch(1) - 0.12, arch(1) + 0.26, CAP)
        section(x, -0.43, 0.43, 0.76, 4.18, 5.5)
    for sign in (-1, 1):
        for i in range(12):
            a, b = sign * (i + 1), sign * (i + 2)
            # The underside follows the arch while the stair treads stay level.
            z, zz = (arch(a), arch(b)) if i < 5 else (-0.5, -0.5)
            step = 4.22 - 0.34 * (i + 1)
            section(0, a, b, 3.5, z, step, base_rise=zz - z)
            for x in (-1.56, 1.56):
                section(x, a, b, 0.4, step - 0.04, step + 1.22, rise=-0.34)
                if i < 5:
                    section(x, a, b, 0.49, z - 0.12, z + 0.26, CAP, zz - z)
                if i in (5, 11):
                    section(x, a + sign * 0.12, b - sign * 0.12, 0.72, step - 0.15, step + 1.52)


def model(mask, span, terrain, works=False, city=False):
    mesh = Mesh(terrain, works)
    exits = [d for d in range(6) if mask & (1 << d)]
    if len(exits) == 2 and exits[1] - exits[0] in (1, 5):
        # The tile center lies outside a tight bend. Fan the water triangles
        # from the inside of the elbow, in sight of both mouths.
        mesh.origin = 4 * (direction(exits[0]) + direction(exits[1]))
    if not exits:
        for a in (1, -1):
            quay(mesh, bank(a, 6, 0))
    for i, d in enumerate(exits):
        axis = direction(d)
        gap = (d - exits[i - 1]) % 6 or 6
        quay(mesh, bank(axis, gap), CITY_BANK if city else BANK)
        mouth(mesh, axis, city)
        if city:
            landing(mesh, axis)
    if span or city:
        straight = len(exits) == 2 and exits[1] - exits[0] == 3

        # Prefer an arm with space for both landings.
        def near(d):
            return sum((d + offset) % 6 in exits for offset in (-1, 1))

        axis = direction(min(exits, key=near)) if exits else 1
        if city:
            footbridge(mesh, axis)
        else:
            bridge(mesh, axis, 0 if straight or len(exits) < 2 else 22, span == 2)
    if works:
        # An excavated trench without water or a crossing.
        for x in (-8, -3, 2, 7):
            mesh.beam(x - 4.8j, x + 4.8j, 0.54, 0.68, 1.03, TIMBER)
    return mesh


def write_models(directory):
    export = runpy.run_path(str(Path(__file__).with_name("canal_gr2.py")))["export"]
    for index in range(576):
        mesh = model(index % 64, index // 64 % 3, index // 192)
        export(directory, "CHM_Canal_" + str(index), mesh.vertices, mesh.faces)
    for mask in range(1, 64):
        mesh = model(mask, 0, 0, city=True)
        export(directory, f"CHM_Canal_{575 + mask}", mesh.vertices, mesh.faces)

    # A fully transparent DXT5 texture leaves the city's own Strategic View
    # marker visible. Reuse the Canal icon's header and mip dimensions.
    icon = (directory / "CHM_SV_Canal.dds").read_bytes()
    (directory / "CHM_SV_Quay.dds").write_bytes(icon[:128] + bytes(len(icon) - 128))
    works = model(0, 0, 0, True)
    export(directory, "CHM_Canal_Works", works.vertices, works.faces)
