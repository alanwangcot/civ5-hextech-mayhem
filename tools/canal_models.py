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


class Mesh:
    def __init__(self, terrain, works):
        self.terrain = terrain
        self.works = works
        self.vertices = []
        self.faces = []
        self.lookup = {}

    def face(self, points, material):
        # A distinct normal per plane keeps cut stone sharp. Share vertices
        # across the flat water surface, which needs a fine grid for slopes.
        xyz = [(p.real, p.imag, z) for p, z in points]
        if material == CHANNEL and self.works:
            material = EARTH
        if material == CHANNEL:
            normal, tangent, bitangent = (0, 0, 1), (1, 0, 0), (0, 1, 0)
            uv = [(0.5 + x / 72, 0.125 + y / 288) for x, y, z in xyz]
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
        indices = []
        for p, st in zip(xyz, uv):
            vertex = (*p, *normal, *tangent, *bitangent, *st, 0)
            index = self.lookup.setdefault(vertex, len(self.vertices))
            if index == len(self.vertices):
                self.vertices.append(vertex)
            indices.append(index)
        for j in range(2, len(indices)):
            self.faces.append((indices[0], indices[j - 1], indices[j]))

    def beam(self, a, b, width, z, top, material, cap=None, rise=0):
        side = (b - a) * (0.5j * width / abs(b - a))
        ring = [a - side, b - side, b + side, a + side]
        lift = [0, rise, rise, 0]
        lower = [(p, z + h) for p, h in zip(ring, lift)]
        upper = [(p, top + h) for p, h in zip(ring, lift)]
        for j in range(4):
            self.face([lower[j - 1], lower[j], upper[j], upper[j - 1]], material)
        self.face(upper, material if cap is None else cap)

    def water(self, a, b):
        # Fan sectors subdivided radially so the surface can contour with the
        # terrain. Each boundary walks counterclockwise around the basin.
        self.face([(0j, WATER), (a / 5, WATER), (b / 5, WATER)], CHANNEL)
        for j in range(1, 5):
            self.face(
                [(a * j / 5, WATER), (a * (j + 1) / 5, WATER), (b * (j + 1) / 5, WATER), (b * j / 5, WATER)],
                CHANNEL,
            )


def bank(a, steps, end=EDGE):
    """Sample a bank and its landward normals. steps is the CCW gap in sixths."""
    angle = steps * pi / 3
    b = a * rect(1, angle)
    h = HALF_WIDTH
    if steps < 3:
        # Round the inside corner, leaving room for the coping even for two
        # exits only 60 degrees apart.
        radius = 4
        start = (h + radius) / tan(angle / 2)
    else:
        # Convex outside of an elbow, or semicircular head of a dead end.
        radius = -h
        start = -10 if steps == 6 else 0
    center = (start + (h + radius) * 1j) * a
    count = ceil((end - start) / 3.5)
    for k in range(count):
        yield a * (end - (end - start) * k / count + h * 1j), a * 1j
    segments = max(1, abs(steps - 3) * 3)
    for k in range(1 if steps == 3 else segments + 1):
        normal = a * 1j * rect(1, (angle - pi) * k / segments)
        yield center - normal * radius, normal
    for k in range(1, count + 1):
        yield b * (start + (end - start) * k / count - h * 1j), -b * 1j


# Cross-section shared by the quay and the short lip at each exit.
# Each strip specifies the inner offset and height, outer offset and height, material.
BANK = (
    (0, WATER, 0.87, 0.68, SHADE),
    (0.87, -2, 0.87, 1.64, WALL),
    (0.87, 1.64, 1.95, 1.64, CAP),
    (1.95, 1.64, 3.24, 0.1, EARTH),
    (3.24, 0.1, 3.24, -2, EARTH),
)


def quay(mesh, profile):
    for k, ((a, u), (b, v)) in enumerate(pairwise(profile)):
        mesh.water(a, b)
        for d, z, e, w, mat in BANK:
            if mesh.works and mat == CAP:
                mat = EARTH
            mesh.face([(a + u * d, z), (a + u * e, w), (b + v * e, w), (b + v * d, z)], mat)
        if k % 5 == 2 and abs(a) > 13 and not mesh.works:
            # Low, dark mooring posts along the cut.
            p = a + u * 1.25
            mesh.beam(p - 0.22, p + 0.22, 0.5, 1.55, 2.4, IRON, STEEL)


def mouth(mesh, a):
    left = a * (EDGE + HALF_WIDTH * 1j)
    right = a * (EDGE - HALF_WIDTH * 1j)
    # Corresponding vertices on opposite edges meet even across climates.
    for k in range(4):
        p = right + (left - right) * k / 4
        q = right + (left - right) * (k + 1) / 4
        mesh.water(p, q)
        # A low apron reaches past the hex edge into irregular shorelines.
        # On a connected Canal it sits underneath the neighboring water.
        mesh.face([(p, WATER), (p + 0.65 * a, 0.41), (q + 0.65 * a, 0.41), (q, WATER)], CHANNEL)
        mesh.face([(p + 0.65 * a, 0.41), (p + 3 * a, 0.21), (q + 3 * a, 0.21), (q + 0.65 * a, 0.41)], CHANNEL)
    for sign in (-1, 1):
        n = a * sign * 1j
        p = EDGE * a + HALF_WIDTH * n
        for d, z, e, w, mat in BANK:
            x, y = p + d * n, p + e * n
            lip = [(x, z), (x + 0.65 * a, z - 0.21), (y + 0.65 * a, w - 0.21), (y, w)]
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


def model(mask, span, terrain, works=False):
    mesh = Mesh(terrain, works)
    exits = [d for d in range(6) if mask & (1 << d)]
    if not exits:
        for a in (1, -1):
            quay(mesh, bank(a, 6, 0))
    for i, d in enumerate(exits):
        axis = direction(d)
        gap = (d - exits[i - 1]) % 6 or 6
        quay(mesh, bank(axis, gap))
        mouth(mesh, axis)
    if span:
        straight = len(exits) == 2 and exits[1] - exits[0] == 3

        # Prefer an arm with space for both landings.
        def near(d):
            return sum((d + offset) % 6 in exits for offset in (-1, 1))

        axis = direction(min(exits, key=near)) if exits else 1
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
    works = model(0, 0, 0, True)
    export(directory, "CHM_Canal_Works", works.vertices, works.faces)
