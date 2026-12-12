# Improvement models

Two Hextech Mayhem improvements appear on the map. Each one is drawn with a stock model and Strategic View icon until custom art replaces them.

| Improvement | Comes from | Art tag | Stand-in model | Stand-in icon |
|---|---|---|---|---|
| Beacon (烽火臺) | Warded (S29), on unowned land or water | `ART_DEF_IMPROVEMENT_CHM_BEACON` | Monolith (`Monolith_EURO.fxsxml`) | `SV_Landmark.dds` |
| Atlantean Platform (亞特蘭蒂斯平台) | Atlantis, on Coast and Ocean | `ART_DEF_IMPROVEMENT_CHM_ATLANTIS_PLATFORM` | Oil rig (`Oil_Platform.fxsxml`) | `SV_OffshorePlatform.dds` |

`gameplay/stock/Landmarks.sql` maps each art tag to its model and icon. Both improvements are destroyed when pillaged, so each needs one model and no pillaged version.

## Files for one model

A Civilization V map model has three kinds of file:

- **`.fxsxml`**: a short XML file that names the mesh and every texture the mesh uses. The game finds the files by name alone, wherever they sit in a loaded package.
- **`.gr2`**: the mesh in Granny 3D format. Blender and 3ds Max cannot write it directly. Modders commonly use Nexus Buddy 2 from the CivFanatics forums to export Civ V `.gr2` files.
- **`.dds`**: the textures, in power-of-two sizes such as 256×256 or 512×512, saved as DXT1 (no transparency) or DXT5 (with transparency), with mipmaps.

The Norman Fort that Firaxis shipped with DLC_04 is a stock improvement stored as loose files. Use it as a reference for structure, scale and texture naming: `Assets/DLC/DLC_04/Buildings/Improvements/Norman_Fort/` in the game folder. Its `Norman_Fort.fxsxml`:

```xml
<Asset>
  <Mesh file="Norman_Fort.gr2" source="Max" />
  <Texture file="Norman_Fort_DIFF.dds" source="Max" />
  <Texture file="Norman_Fort_SREF.dds" source="Max" />
  ...
</Asset>
```

A model fits one hex at scale 1.0 with its origin at the tile center, at ground level. The Atlantean Platform's origin sits at the water surface, as the oil rig's does.

A **Strategic View icon** is a single `.dds`. The stock ones are 256×256 with mipmaps and transparency around the symbol.

Give every new file a name that starts with `CHM_`, so it cannot collide with a stock or DLC file of the same name. Keep Firaxis files out of this folder and out of the repository: the stand-ins are referenced from the game's own assets, not copied.

## Adding the files

1. Put the `.fxsxml`, `.gr2` and `.dds` files in this folder (`art/improvements/`). The packager copies every file with those extensions into the package's `Art` folder and lists that folder in `CHM.Civ5Pkg`. Other files here, such as this README, stay out of the package.
2. In `gameplay/stock/Landmarks.sql`, replace the stand-in's model path with the new `.fxsxml` file name, for example:

   ```sql
   INSERT INTO ArtDefine_Landmarks (Era,State,Scale,ImprovementType,LayoutHandler,ResourceType,Model,TerrainContour)
   VALUES ('Any','Any',1.0,'ART_DEF_IMPROVEMENT_CHM_BEACON','SNAPSHOT','ART_DEF_RESOURCE_ALL',
       'CHM_Beacon.fxsxml',1);
   ```

   Adjust `Scale` if the model is too large or small on the map. `TerrainContour` 1 lets the model follow the terrain under it.
3. For a new icon, replace the `Asset` value in the matching `ArtDefine_StrategicView` row, for example `'CHM_SV_Beacon.dds'`.
4. Build the package as `packaging/BUILD.md` describes (`tools/build.py`, then `tools/package.py`).

To try a model before building, edit an installed copy instead. The launcher replaces these files at its next update.

1. Copy the files into `Assets/DLC/HextechMayhem/Art/` in the game folder.
2. In the installed `CHM.Civ5Pkg`, add `<Directory>Art</Directory>` inside `<Gameplay>`, next to `<Directory>Sounds</Directory>`.
3. In the installed `CHM_Gameplay.sql`, make the same `ArtDefine_Landmarks` and `ArtDefine_StrategicView` changes. They are near the end of the file.

## Checking in game

The game applies these rows when a new package build is first loaded, and keeps them in its database cache. When testing a changed package that reuses a Build ID, delete `Documents/My Games/Sid Meier's Civilization 5/cache` first so the rows are applied again.

1. Start a game with the developer package. In the developer panel, grant Warded, then place a beacon on an empty unowned tile. Grant Atlantis and have a Worker build an Atlantean Platform on a Coast tile.
2. Look at both tiles on the map, then switch to Strategic View and check the icons.
3. If a model is missing, check `Documents/My Games/Sid Meier's Civilization 5/Logs/Database.log` for an error that names `ArtDefine_`. Then check that every file name inside the `.fxsxml` matches a file in this folder exactly, and that the packaged zip has an `Art` folder holding them.
