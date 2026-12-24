"""Check rendered Canal exits and water coverage without a game installation."""

import itertools
import runpy
import struct
import tempfile
import xml.etree.ElementTree as ET
from cmath import phase
from math import isclose, tau
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
art = runpy.run_path(str(ROOT / "tools/canal_models.py"))


def shore(mesh):
    # Cancel interior edges. Positive triangles with a boundary that sweeps
    # once around the fan origin cover the channel exactly once, including lips.
    boundary = set()
    for face in mesh.faces:
        a, b, c = (mesh.vertices[i] for i in face)
        if a[13] >= 0.25:
            continue
        p, q, r = (complex(round(v[0], 5), round(v[1], 5)) for v in (a, b, c))
        assert ((q - p).conjugate() * (r - p)).imag > 0
        for x, y in ((p, q), (q, r), (r, p)):
            if (y, x) in boundary:
                boundary.remove((y, x))
            else:
                assert (x, y) not in boundary
                boundary.add((x, y))
    angles = [phase((y - mesh.origin) / (x - mesh.origin)) for x, y in boundary]
    assert min(angles) > 0 and isclose(sum(angles), tau)
    return boundary


def seam(mesh, d):
    # All materials and spans must agree on the cross section at the hex edge.
    axis = art["direction"](d).conjugate()
    section = set()
    for v in mesh.vertices:
        p = complex(*v[:2]) * axis
        if isclose(p.real, 32):
            section.add((round(p.imag, 5), v[2], v[13] < 0.25))
    return section


def check_city_join(mesh, d, section):
    # A raised city and a level Canal have different local Z origins. Sample
    # each cross-section to verify that the water and both banks meet together.
    axis = art["direction"](d).conjugate()
    rows = {}
    for v in mesh.vertices:
        p = complex(*v[:2]) * axis
        if p.real >= 32 - 1e-5:
            rows.setdefault(round(p.real, 5), []).append((round(p.imag, 5), v[2], v[13] < 0.25))
    if not section:
        assert not rows
        return

    drops = []
    for x, row in sorted(rows.items()):
        z = next(height for y, height, wet in row if wet and y == 0)
        drop = art["WATER"] - z
        drops.append(drop)
        profile = {(y, round(h + drop, 5), wet) for y, h, wet in row}
        assert section <= profile
        # Only the extra retaining walls behind the banks may extend below it.
        assert all(h < -12 and not wet for y, h, wet in profile - section)
    assert min(rows) == 32 and max(rows) < 48  # stay inside the adjoining straight approach
    assert drops[0] == 0 and all(a < b for a, b in itertools.pairwise(drops))
    for rise in (0, 3, 6, 8, 12):
        assert sum(a <= rise < b for a, b in itertools.pairwise(drops)) == 1


def check_export(mesh, index):
    export = runpy.run_path(str(ROOT / "tools/canal_gr2.py"))["export"]
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder)
        export(target, f"CHM_Canal_{index}", mesh.vertices, mesh.faces)
        asset = ET.parse(target / f"CHM_Canal_{index}.fxsxml")
        raw = (target / asset.find("Mesh").get("file")).read_bytes()
        assert struct.unpack_from("<II", raw, 32) == (7, len(raw))
        # Static GR2 sections 1 and 2 hold 15-float vertices and 16-bit indices.
        for section, size in ((1, 60 * len(mesh.vertices)), (2, 6 * len(mesh.faces))):
            assert struct.unpack_from("<I", raw, 104 + 44 * section + 8)[0] == size
        textures = [node.get("file") for node in asset.findall("Texture")]
        assert textures[:2] == ["CHM_Canal_DIFF.dds", "CHM_Canal_SREF.dds"]
        for name in textures[:2]:
            assert name.encode() in raw and (ROOT / "art/improvements" / name).is_file()


def check_bends():
    for gap in (1, 2):
        inside = list(art["bank"](1, gap))
        outside = list(art["bank"](art["direction"](1 - gap), 6 - gap))
        for (p, _), (q, _) in zip(inside, reversed(outside), strict=True):
            assert isclose(abs(p - q), 2 * art["HALF_WIDTH"])
        for (_, a), (_, b) in itertools.pairwise(inside):
            assert abs(phase(a / b)) < tau / 45  # no more than 8 degrees per segment


def check_outlets():
    with Image.open(ROOT / "art/improvements/CHM_Canal_DIFF.dds") as texture:
        for d in range(6):
            mesh = art["model"](1 << d, 0, 0)
            axis = art["direction"](d)
            water = [v for v in mesh.vertices if v[13] < 0.25]
            # The far bank in the Dev 43 screenshot is about 12 units past
            # the hex edge. Keep the overlap below the next tile's surface.
            beyond = [(complex(*v[:2]) * axis.conjugate(), v[2]) for v in water]
            assert max(p.real for p, z in beyond if z > 0) >= 44
            assert all(z < art["WATER"] for p, z in beyond if p.real > 32.001)
            # Compare the actual diffuse texels on both sides of the join.
            dx = round(64 * axis.real * art["WATER_U"] * texture.width)
            dy = round(64 * axis.imag * art["WATER_V"] * texture.height)
            for v in water:
                if isclose((complex(*v[:2]) * axis.conjugate()).real, 32):
                    x, y = round(v[12] * texture.width), round(v[13] * texture.height)
                    assert texture.getpixel((x, y)) == texture.getpixel((x - dx, y - dy))


def check():
    check_bends()
    check_outlets()
    model = art["model"]
    check_export(model(63, 2, 2), 575)
    check_export(model(63, 0, 0, city=True), 638)
    section = seam(model(1, 0, 0), 0)
    assert section == {(-y, z, wet) for y, z, wet in section}
    assert (0, art["WATER"], True) in section and any(not wet for _, _, wet in section)
    for mask in range(64):
        boundary = shore(model(mask, 0, 0))
        for terrain in range(3):
            for span in range(3):
                mesh = model(mask, span, terrain)
                case = (mask, span, terrain)
                assert shore(mesh) == boundary, case
                height = max(v[2] for v in mesh.vertices)
                assert int(height > 3) + int(height > 6) == span, case
                for d in range(6):
                    expected = section if mask & (1 << d) else set()
                    assert seam(mesh, d) == expected, (case, d)
    for mask in range(1, 64):
        city = model(mask, 0, 0, city=True)
        shore(city)
        for d in range(6):
            check_city_join(city, d, section if mask & (1 << d) else set())
    print("Passed seams, water coverage and crossings for 576 Canals and 63 city quays.")


if __name__ == "__main__":
    check()
