"""Check rendered Canal exits and water coverage without a game installation."""
from cmath import phase
from math import isclose, tau
from pathlib import Path
import runpy
import struct
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
art = runpy.run_path(str(ROOT / "tools/canal_models.py"))


def shore(mesh):
    # Cancel interior edges. Positive triangles with a boundary that sweeps
    # once around the center cover the channel exactly once, including lips.
    boundary = set()
    for face in mesh.faces:
        a, b, c = (mesh.vertices[i] for i in face)
        if a[13] >= .25:
            continue
        p, q, r = (complex(round(v[0], 5), round(v[1], 5)) for v in (a, b, c))
        assert ((q-p).conjugate() * (r-p)).imag > 0
        for x, y in ((p, q), (q, r), (r, p)):
            if (y, x) in boundary:
                boundary.remove((y, x))
            else:
                assert (x, y) not in boundary
                boundary.add((x, y))
    angles = [phase(y/x) for x, y in boundary]
    assert min(angles) > 0 and isclose(sum(angles), tau)
    return boundary


def seam(mesh, d):
    # All materials and spans must agree on the cross section at the hex edge.
    axis = art["direction"](d).conjugate()
    section = set()
    for v in mesh.vertices:
        p = complex(*v[:2]) * axis
        if isclose(p.real, 32):
            section.add((round(p.imag, 5), v[2], v[13] < .25))
    return section


def check_export(mesh):
    export = runpy.run_path(str(ROOT / "tools/canal_gr2.py"))["export"]
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder)
        export(target, "CHM_Canal_575", mesh.vertices, mesh.faces)
        asset = ET.parse(target / "CHM_Canal_575.fxsxml")
        raw = (target / asset.find("Mesh").get("file")).read_bytes()
        assert struct.unpack_from("<II", raw, 32) == (7, len(raw))
        # Static GR2 sections 1 and 2 hold 15-float vertices and 16-bit indices.
        for section, size in ((1, 60 * len(mesh.vertices)), (2, 6 * len(mesh.faces))):
            assert struct.unpack_from("<I", raw, 104 + 44 * section + 8)[0] == size
        textures = [node.get("file") for node in asset.findall("Texture")]
        assert textures[:2] == ["CHM_Canal_DIFF.dds", "CHM_Canal_SREF.dds"]
        for name in textures[:2]:
            assert name.encode() in raw and (ROOT / "art/improvements" / name).is_file()


def check():
    model = art["model"]
    check_export(model(63, 2, 2))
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
    print("Passed Canal seams, water coverage and crossings for all 576 models.")


if __name__ == "__main__":
    check()
