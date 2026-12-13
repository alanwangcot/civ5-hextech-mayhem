# Improvement models

Warded and Atlantis use original static models and matching Strategic View icons. Both disappear when pillaged.

| Improvement | Editable model | Civ V asset | Triangles | Strategic View |
|---|---|---|---:|---|
| Warded (S29) · Beacon | [CHM_Beacon.glb](CHM_Beacon.glb) | [CHM_Beacon.fxsxml](CHM_Beacon.fxsxml) | 840 | CHM_SV_Beacon.dds |
| Atlantis (P143) · Atlantean Platform | [CHM_Atlantis.glb](CHM_Atlantis.glb) | [CHM_Atlantis.fxsxml](CHM_Atlantis.fxsxml) | 1,932 | CHM_SV_Atlantis.dds |

The Beacon holds an amber crystal between four curved brass supports. The Atlantean Platform has a turquoise dome and six outlying pylons. Their bases extend below ground or water level. Keep the origin at the tile center when editing the models.

## Files and packaging

Open the GLB files in a glTF editor such as Blender. Each includes its diffuse texture. The game reads the corresponding Granny mesh from the FXSXML file. Changes to a GLB require a new GR2 export.

Both meshes use the Civ V BuildingShader with the shared CHM_Landmarks_DIFF.dds (512 × 512, DXT1) and CHM_Landmarks_SREF.dds (128 × 128, DXT5). The game supplies the three lighting and reflection maps named in each FXSXML. The Strategic View icons are 256 × 256 DXT5 renders with transparent margins and full mip chains.

[Landmarks.sql](../../gameplay/stock/Landmarks.sql) binds each improvement to its FXSXML and icon. The [packager](../../tools/package.py) copies the GR2, FXSXML and DDS files to the package’s Art directory. [CHM.Civ5Pkg](../../packaging/CHM.Civ5Pkg) registers that directory for gameplay and both UI skins so the loading screen and in-game Strategic View can resolve the same DDS filenames. The editable GLBs stay in the repository.

## In-game checks

Use a fresh Build ID when [building a developer package](../../packaging/BUILD.md) so Civ V refreshes the cached art definitions.

1. Start a new game and check that neither Strategic View texture prompts a load error before the map opens.
2. Grant Warded and place beacons on unowned, unimproved land and water. Check the tower base on slopes and at the waterline.
3. Grant Atlantis, research Compass and have Workers build platforms on empty Coast and Ocean tiles. Check the waterline and separation between adjacent platforms.
4. Switch to Strategic View, check both icons at normal zoom, then pillage each improvement and check that its model and icon disappear.

Original improvement artwork © Alan Wang.
