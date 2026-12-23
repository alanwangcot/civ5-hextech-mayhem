# Improvement models

Warded and Atlantis use original static models and matching Strategic View icons. Both disappear when pillaged.

| Improvement | Editable model | Civ V asset | Triangles | Strategic View |
|---|---|---|---:|---|
| Warded (S29) · Beacon | [CHM_Beacon.glb](CHM_Beacon.glb) | [CHM_Beacon.fxsxml](CHM_Beacon.fxsxml) | 840 | CHM_SV_Beacon.dds |
| Atlantis (P143) · Atlantean Platform | [CHM_Atlantis.glb](CHM_Atlantis.glb) | [CHM_Atlantis.fxsxml](CHM_Atlantis.fxsxml) | 1,932 | CHM_SV_Atlantis.dds |

The Beacon holds an amber crystal between four curved brass supports. The Atlantean Platform has a turquoise dome and six outlying pylons. Their bases extend below ground or water level. Keep the origin at the tile center when editing the models.

## P153 · Canal

The Canal uses the original improvement ID in game rules and saves. The map chooses a graphical variant using the revealed route and surrounding tiles. The channel follows one of three straight hex axes, favoring adjoining canals, then water. A bend or junction uses its strongest axis. The underlying terrain remains visible around the lock walls.

| Terrain | Open channel | Road bridge | Rail bridge |
|---|---|---|---|
| Grassland and plains | [Stone](CHM_Canal_Stone_Open.glb) | [Masonry arch](CHM_Canal_Stone_Road.glb) | [Steel truss](CHM_Canal_Stone_Rail.glb) |
| Desert | [Sandstone](CHM_Canal_Sand_Open.glb) | [Masonry arch](CHM_Canal_Sand_Road.glb) | [Steel truss](CHM_Canal_Sand_Rail.glb) |
| Tundra and snow | [Frost](CHM_Canal_Frost_Open.glb) | [Masonry arch](CHM_Canal_Frost_Road.glb) | [Steel truss](CHM_Canal_Frost_Rail.glb) |

Intact roads and railroads add the corresponding bridge. An unfinished or pillaged route leaves the channel open. A canal under construction or under repair uses the [earthworks](CHM_Canal_Works.glb). Each editable GLB faces east. The three GR2 exports use 0°, +60° and −60° rotations around the vertical axis for E, NE and SE. [ZEngineering.sql](../../gameplay/stock/ZEngineering.sql) registers the models and their shared Strategic View icon, CHM_SV_Canal.dds.

## Files and packaging

Open the GLB files in a glTF editor such as Blender. Each includes its diffuse texture. The game reads the corresponding Granny mesh from the FXSXML file. Changes to a GLB require a new GR2 export.

All meshes use the Civ V BuildingShader with the shared CHM_Landmarks_DIFF.dds (512 × 512, DXT1) and CHM_Landmarks_SREF.dds (128 × 128, DXT5). The game supplies the three lighting and reflection maps named in each FXSXML. The Strategic View icons are 256 × 256 DXT5 renders with transparent margins and full mip chains.

[Landmarks.sql](../../gameplay/stock/Landmarks.sql) binds the Beacon and Atlantean Platform to their models and icons. The [packager](../../tools/package.py) copies the GR2, FXSXML and DDS files to the package’s Art directory. [CHM.Civ5Pkg](../../packaging/CHM.Civ5Pkg) registers that directory for gameplay and both UI skins so the loading screen and in-game Strategic View can resolve the same DDS filenames. The editable GLBs stay in the repository.

## In-game checks

Use a fresh Build ID when [building a developer package](../../packaging/BUILD.md) so Civ V refreshes the cached art definitions.

1. Start a new game and check that neither Strategic View texture prompts a load error before the map opens.
2. Grant Warded and place beacons on unowned, unimproved land and water. Check the tower base on slopes and at the waterline.
3. Grant Atlantis, research Compass and have Workers build platforms on empty Coast and Ocean tiles. Check the waterline and separation between adjacent platforms.
4. Switch to Strategic View, check both icons at normal zoom, then pillage each improvement and check that its model and icon disappear.
5. Build a canal on grassland, desert and snow. Add a road, upgrade to rail, pillage the route and repair it. Check the bridge, the contour of the banks and the Strategic View icon at each step.

Original improvement artwork © Alan Wang.
