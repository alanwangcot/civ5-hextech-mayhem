# Static Z-up Civ V improvement, little endian GR2 v7.
import struct
import zlib


def export(dest, name, vtx, idx):
    """Write a single rigid BuildingShader mesh, with one material and a 16-bit triangle list."""
    assert len(vtx) < 65536
    coordinates = list(zip(*vtx))[:3]
    vertex_pack = struct.Struct("<15f")
    triangles = struct.Struct("<3H")
    # GR2 sections 0, 1, 2 and 6 contain the object graph, vertices,
    # indices and type definitions. Record pointer fixups alongside each.
    buf = [bytearray() for i in range(8)]
    rel = [[] for i in buf]
    types = {}
    strings = {}

    def alloc(s, size):
        data = buf[s]
        data.extend(bytes(-len(data) % 4))
        p = len(data)
        data.extend(bytes(size))
        return s, p

    def raw(s, b):
        p = alloc(s, len(b))
        buf[s][p[1] :] = b
        return p

    def link(s, o, t):
        if t is not None:
            rel[s].append((o, *t))

    def string(s):
        if s not in strings:
            strings[s] = raw(0, s.encode() + b"\0")
        return strings[s]

    def typ(fields):
        if fields in types:
            return types[fields]
        s, p = types[fields] = alloc(6, 32 * (len(fields) + 1))
        for key, k, n, sub in fields:
            struct.pack_into("<4I", buf[s], p, k, 0, 0, n)
            link(s, p + 4, string(key))
            link(s, p + 8, typ(sub) if sub else None)
            p += 32
        return types[fields]

    # Each field is (Granny member type, value, nested type, array width).
    # Store strings, referenced objects and dynamic arrays out of line.
    class Obj:
        def __init__(self, **kw):
            fields = []
            items = []
            data = bytearray()
            for key, (k, val, sub, n) in kw.items():
                key = key.replace("_", "-")
                fields.append((key, k, n, sub))
                o = len(data)
                if k == 1:
                    data += val.data
                    items.extend((p + o, t) for p, t in val.refs)
                elif k in (2, 8):
                    items.append((o, val))
                    data += bytes(4)
                elif k in (3, 4):
                    count, adr = val
                    items.append((o + 4, adr))
                    data += struct.pack("<2I", count, 0)
                elif k in (5, 7):
                    items.append((o, val[0]))
                    items.append((o + 4 if k == 5 else o + 8, val[-1]))
                    data += bytes(8) if k == 5 else struct.pack("<3I", 0, val[1], 0)
                else:
                    data += val
            self.data, self.refs, self.fields = data, items, tuple(fields)

        def write(self):
            if not hasattr(self, "addr"):
                self.addr = raw(0, self.data)
                for p, t in self.refs:
                    link(0, self.addr[1] + p, t)
            return self.addr

    def I(*x):
        return 19, struct.pack(f"<{len(x)}i", *x), None, len(x) if len(x) > 1 else 0

    def F(*x):
        return 10, struct.pack(f"<{len(x)}f", *x), None, len(x) if len(x) > 1 else 0

    def S(x):
        return 8, string(x) if x else None, None, 0

    def R(x):
        return 2, x.write(), x.fields, 0

    def V(x):
        return 5, (typ(x.fields), x.write()), None, 0

    def A(rows):
        if not rows:
            raise ValueError
        s, p = alloc(0, sum(len(x.data) for x in rows))
        at = p
        for item in rows:
            assert item.fields == rows[0].fields
            buf[s][at : at + len(item.data)] = item.data
            for off, t in item.refs:
                link(s, at + off, t)
            at += len(item.data)
        return 3, (len(rows), (s, p)), rows[0].fields, 0

    def L(obj):
        s, p = alloc(0, 4)
        link(s, p, obj.write())
        return 4, (1, (s, p)), obj.fields, 0

    def empty(k, f):
        return 3, (0, None), ((f, k, 0, None),), 0

    def ints(nums):
        return A([Obj(Int32=I(n)) for n in nums])

    def strs(names):
        return A([Obj(String=S(n)) for n in names])

    def params(block, labels, kinds, usage, regs, sizes, semantics, slots, **kw):
        return R(
            Obj(
                ParamBlock=S(block),
                ParamCount=I(len(labels)),
                ParamNames=strs(labels),
                ParamTypes=ints(kinds),
                ParamUsage=ints(usage),
                ParamRegs=ints(regs),
                ParamSize=ints(sizes),
                ParamSemantics=ints(semantics),
                ParamStoreIdx=ints(slots),
                ParamDataF=kw.get("ParamDataF", empty(10, "Real32")),
                ParamDataI=empty(19, "Int32"),
                ParamDataT=kw.get("ParamDataT", empty(8, "String")),
                ParamActive=I(1),
                ParamFlags=ints([8] * len(labels)),
            )
        )

    transform = 9, struct.pack("<I16f", 0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 0, 0, 1, 0, 0, 0, 1), None, 0
    textures = [
        "CHM_Canal_DIFF.dds",
        "CHM_Canal_SREF.dds",
        "CubeLight_Generic_32.dds",
        "Environment_Steel_Sharp_64.dds",
        "Environment_Steel_Dull_32.dds",
    ]
    usages = [
        "Diffuse",
        "BuildingSREF",
        "Irradiance",
        "SpecSharp",
        "SpecSoft",
        "DistanceFogRamp",
        "ColorCorrection",
        "FOWMask",
        "FOWBaseLayer",
        "FOWColorKey",
    ]
    globalvars = [
        "ViewInverseMatrix",
        "ViewProjMatrix",
        "ViewMatrix",
        "OverlayProjection",
        "f4FOWBaseScale",
        "f4ControlValues",
        "f3FogColor",
        "v3CameraWorld",
        "fWaterHeight",
        "fZBias",
    ]
    shader = Obj(
        ShaderSet=S("BuildingShader"),
        FallbackMtl=strs([""]),
        UseFallbackMtl=I(0),
        AlphaMode=I(8),
        ZMode=I(4),
        AlphaRef=I(128),
        SkinBoneCount=I(0),
        Reflections=I(0),
        Shadows=I(1),
        AlphaSort=I(0),
        Version=I(4),
        Invisible=I(0),
        Z_Fail=I(0),
        typeName=S("FireGrafixMaterial"),
        ParameterSetCount=I(2),
        ParameterSet0=params(
            "BuildingGlobal",
            globalvars,
            [0] * 10,
            [1] * 4 + [0] * 6,
            [851968, 65535, 327679, 589823, 851967, -65532, -65531, -65530, -65529, -65528],
            [64] * 4 + [16] * 6,
            [12, 4, 3] + [-1] * 7,
            [-1] * 3 + [0, 16, 20, 24, 28, 32, 36],
            ParamDataF=A([Obj(Real32=F(0)) for _ in range(40)]),
        ),
        ParameterSet1=params(
            "BuildingTextures",
            usages,
            [6, 6, 7, 7, 7, 6, 10, 6, 6, 10],
            [0] * 10,
            range(-65536, -65526),
            [16] * 10,
            [42] + [-1] * 9,
            range(0, 40, 4),
            ParamDataT=strs([textures[i // 4] if i % 4 == 0 and i < 20 else "" for i in range(40)]),
        ),
    )

    def tex(t, u):
        tex = Obj(
            FromFileName=S(t),
            TextureType=I(0),
            Width=I(0),
            Height=I(0),
            Encoding=I(1),
            SubFormat=I(0),
            Layout=(
                1,
                (
                    layout := Obj(
                        BytesPerPixel=I(4), ShiftForComponent=I(0, 8, 16, 24), BitsForComponent=I(8, 8, 8, 8)
                    )
                ),
                layout.fields,
                0,
            ),
        )
        return Obj(Usage=S(u), Map=R(Obj(Name=S(u), Texture=R(tex))))

    mat = Obj(
        Name=S(name + "_Material"), Maps=A([tex(t, u) for t, u in zip(textures, usages)]), ExtendedData=V(shader)
    )
    names = ["Position", "Normal", "Tangent", "Binormal", "TextureCoordinates0"]
    vertex = typ(tuple((n, 10, 3, None) for n in names))
    vertices = Obj(
        Vertices=(7, (vertex, len(vtx), raw(1, b"".join(vertex_pack.pack(*row) for row in vtx))), None, 0),
        VertexComponentNames=strs(names),
    )
    topology = Obj(
        Groups=A([Obj(MaterialIndex=I(0), TriFirst=I(0), TriCount=I(len(idx)))]),
        Indices16=(
            3,
            (len(idx) * 3, raw(2, b"".join(triangles.pack(*row) for row in idx))),
            (("Int16", 15, 0, None),),
            0,
        ),
    )
    bone = Obj(
        Name=S(name),
        ParentIndex=I(-1),
        Transform=transform,
        InverseWorldTransform=F(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1),
        LODError=F(-1),
    )
    skel = Obj(Name=S(name), Bones=A([bone]), LODType=I(0))
    mesh = Obj(
        Name=S(name),
        PrimaryVertexData=R(vertices),
        PrimaryTopology=R(topology),
        MaterialBindings=A([Obj(Material=R(mat))]),
        BoneBindings=A(
            [Obj(BoneName=S(name), OBBMin=F(*map(min, coordinates)), OBBMax=F(*map(max, coordinates)))]
        ),
    )
    model = Obj(Name=S(name), Skeleton=R(skel), InitialPlacement=transform, MeshBindings=A([Obj(Mesh=R(mesh))]))
    root = Obj(
        ArtToolInfo=R(
            Obj(
                FromArtToolName=S("CHM"),
                ArtToolMajorRevision=I(1),
                ArtToolMinorRevision=I(0),
                ArtToolPointerSize=I(32),
                UnitsPerMeter=F(39.370079),
                Origin=F(0, 0, 0),
                RightVector=F(1, 0, 0),
                UpVector=F(0, 0, 1),
                BackVector=F(0, -1, 0),
            )
        ),
        ExporterInfo=R(
            Obj(
                ExporterName=S("CHM"),
                ExporterMajorRevision=I(1),
                ExporterMinorRevision=I(0),
                ExporterCustomization=I(0),
                ExporterBuildNumber=I(0),
            )
        ),
        FromFileName=S("canal_models.py"),
        Materials=L(mat),
        Skeletons=L(skel),
        VertexDatas=L(vertices),
        TriTopologies=L(topology),
        Meshes=L(mesh),
        Models=L(model),
    )
    rt, rp = typ(root.fields), root.write()
    body = bytearray(44 * 8)
    for i, b in enumerate(buf):
        b += bytes(-len(b) % 4)
        start = 104 + len(body)
        body += b
        fix = 104 + len(body)
        for entry in sorted(rel[i]):
            body += struct.pack("<3I", *entry)
        struct.pack_into(
            "<11I",
            body,
            i * 44,
            0,
            start,
            len(b),
            len(b),
            4,
            0 if i == 2 else len(b),
            len(b),
            fix,
            len(rel[i]),
            104 + len(body),
            0,
        )
    header = bytes.fromhex("29de6cc0baa4532b25f5b7a5f666e2ee") + struct.pack(
        "<22I", 456, 0, 0, 0, 7, 104 + len(body), zlib.crc32(body), 72, 8, *rt, *rp, 0x80000030, *([0] * 8)
    )
    (dest / (name + ".gr2")).write_bytes(header + body)
    (dest / (name + ".fxsxml")).write_text(
        '<Asset>\n  <Mesh file="'
        + name
        + '.gr2" source="Max" />\n'
        + "".join('  <Texture file="' + t + '" source="Max" />\n' for t in textures)
        + "</Asset>\n"
    )
