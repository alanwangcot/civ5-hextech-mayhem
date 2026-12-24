-- Append after the existing stock additions so Beta 1.0 saves retain their unit,
-- build and improvement indices on a fresh cache as well as an upgraded one.

-- G156. Both spotters occupy a civilian slot and follow the General AI without
-- the Great General promotion. The normal upgrade uses the Cannon to Artillery
-- production difference. The DLL keeps both units out of production and purchases.
INSERT INTO UnitClasses (Type,Description,DefaultUnit)
SELECT 'UNITCLASS_CHM_OBSERVATION_BALLOON','Observation Balloon','UNIT_CHM_OBSERVATION_BALLOON'
WHERE NOT EXISTS (SELECT 1 FROM UnitClasses WHERE Type='UNITCLASS_CHM_OBSERVATION_BALLOON');
INSERT INTO UnitClasses (Type,Description,DefaultUnit)
SELECT 'UNITCLASS_CHM_DRONE','Drone','UNIT_CHM_DRONE'
WHERE NOT EXISTS (SELECT 1 FROM UnitClasses WHERE Type='UNITCLASS_CHM_DRONE');

-- Each portrait and flag occupies its own single-cell atlas.
INSERT INTO IconTextureAtlases (Atlas,IconSize,Filename,IconsPerRow,IconsPerColumn)
SELECT i.Atlas,i.IconSize,i.Filename,1,1 FROM (
    SELECT 'CHM_OBSERVATION_BALLOON_ATLAS' AS Atlas,256 AS IconSize,'CHM_ObservationBalloon256.dds' AS Filename UNION ALL
    SELECT 'CHM_OBSERVATION_BALLOON_ATLAS',128,'CHM_ObservationBalloon128.dds' UNION ALL
    SELECT 'CHM_OBSERVATION_BALLOON_ATLAS',80,'CHM_ObservationBalloon80.dds' UNION ALL
    SELECT 'CHM_OBSERVATION_BALLOON_ATLAS',64,'CHM_ObservationBalloon64.dds' UNION ALL
    SELECT 'CHM_OBSERVATION_BALLOON_ATLAS',45,'CHM_ObservationBalloon45.dds' UNION ALL
    SELECT 'CHM_OBSERVATION_BALLOON_FLAG_ATLAS',32,'CHM_ObservationBalloonFlag32.dds' UNION ALL
    SELECT 'CHM_DRONE_ATLAS',256,'CHM_Drone256.dds' UNION ALL
    SELECT 'CHM_DRONE_ATLAS',128,'CHM_Drone128.dds' UNION ALL
    SELECT 'CHM_DRONE_ATLAS',80,'CHM_Drone80.dds' UNION ALL
    SELECT 'CHM_DRONE_ATLAS',64,'CHM_Drone64.dds' UNION ALL
    SELECT 'CHM_DRONE_ATLAS',45,'CHM_Drone45.dds' UNION ALL
    SELECT 'CHM_DRONE_FLAG_ATLAS',32,'CHM_DroneFlag32.dds') i
WHERE NOT EXISTS (SELECT 1 FROM IconTextureAtlases a WHERE a.Atlas=i.Atlas AND a.IconSize=i.IconSize);

-- The 3D models still use the Smoky Skies airship and the Helicopter Gunship.
INSERT INTO Units (Class,Type,Description,PrereqTech,Cost,Moves,BaseSightRange,Domain,
    CivilianAttackPriority,DefaultUnitAI,AdvancedStartCost,UnitArtInfo,MoveRate,ShowInPedia)
SELECT 'UNITCLASS_CHM_OBSERVATION_BALLOON','UNIT_CHM_OBSERVATION_BALLOON','Observation Balloon',
    'TECH_MILITARY_SCIENCE',Cost,2,2,'DOMAIN_LAND','CIVILIAN_ATTACK_PRIORITY_HIGH','UNITAI_GENERAL',
    -1,'ART_DEF_UNIT_SMOKEY_STEAM_AIRSHIP','WHEELED',0
FROM Units WHERE Type='UNIT_CANNON'
AND NOT EXISTS (SELECT 1 FROM Units WHERE Type='UNIT_CHM_OBSERVATION_BALLOON');
INSERT INTO Units (Class,Type,Description,PrereqTech,Cost,Moves,BaseSightRange,Domain,
    CivilianAttackPriority,DefaultUnitAI,AdvancedStartCost,UnitArtInfo,MoveRate,ShowInPedia)
SELECT 'UNITCLASS_CHM_DRONE','UNIT_CHM_DRONE','Drone','TECH_RADAR',a.Cost,2,3,'DOMAIN_LAND',
    'CIVILIAN_ATTACK_PRIORITY_HIGH','UNITAI_GENERAL',-1,h.UnitArtInfo,h.MoveRate,0
FROM Units h, Units a WHERE h.Type='UNIT_HELICOPTER_GUNSHIP' AND a.Type='UNIT_ARTILLERY'
AND NOT EXISTS (SELECT 1 FROM Units WHERE Type='UNIT_CHM_DRONE');
-- Apply the same icon bindings to new rows and to caches with the borrowed icons.
UPDATE Units SET IconAtlas='CHM_OBSERVATION_BALLOON_ATLAS',PortraitIndex=0,
    UnitFlagAtlas='CHM_OBSERVATION_BALLOON_FLAG_ATLAS',UnitFlagIconOffset=0
WHERE Type='UNIT_CHM_OBSERVATION_BALLOON';
UPDATE Units SET IconAtlas='CHM_DRONE_ATLAS',PortraitIndex=0,
    UnitFlagAtlas='CHM_DRONE_FLAG_ATLAS',UnitFlagIconOffset=0
WHERE Type='UNIT_CHM_DRONE';
INSERT INTO Unit_ClassUpgrades (UnitType,UnitClassType)
SELECT 'UNIT_CHM_OBSERVATION_BALLOON','UNITCLASS_CHM_DRONE'
WHERE NOT EXISTS (SELECT 1 FROM Unit_ClassUpgrades WHERE UnitType='UNIT_CHM_OBSERVATION_BALLOON');
INSERT INTO Unit_AITypes (UnitType,UnitAIType)
SELECT Type, DefaultUnitAI FROM Units WHERE Type IN ('UNIT_CHM_OBSERVATION_BALLOON','UNIT_CHM_DRONE')
AND NOT EXISTS (SELECT 1 FROM Unit_AITypes WHERE UnitType=Units.Type);
INSERT OR REPLACE INTO CHM_UnitText VALUES ('UNIT_CHM_OBSERVATION_BALLOON','Observation Balloon',
    'Exclusive to You Spot, I Shoot. Your siege units here or on adjacent tiles gain +1 Range. Does not stack with the Range promotion or other spotters. Upgrade to a Drone with Gold at Radar.',
    '觀測氣球','「你升空，我開砲」專屬單位。同格及相鄰的己方攻城單位射程 +1。無法與射程晉升或其他觀測單位疊加。研究雷達後可用金幣升級為無人機。');
INSERT OR REPLACE INTO CHM_UnitText VALUES ('UNIT_CHM_DRONE','Drone',
    'Exclusive to You Spot, I Shoot. Has 1 more Sight than an Observation Balloon. Your siege units here or on adjacent tiles gain +1 Range and +10% ranged Combat Strength against cities. Range does not stack with the Range promotion. Multiple spotters grant the bonus only once.',
    '無人機','「你升空，我開砲」專屬單位。比觀測氣球多 1 格視野。同格及相鄰的己方攻城單位射程 +1，轟擊城市時戰鬥力 +10%。射程無法與射程晉升疊加。多個觀測單位的加成只計一次。');

-- P153. A Canal occupies the improvement slot, leaving the underlying land
-- and any Road intact. Use the Fort's build time.
INSERT INTO IconTextureAtlases (Atlas,IconSize,Filename,IconsPerRow,IconsPerColumn)
SELECT 'CHM_CANAL_ATLAS',size,'CHM_Canal' || size || '.dds',1,1
FROM (SELECT 36 AS size UNION ALL SELECT 45 UNION ALL SELECT 50 UNION ALL SELECT 64 UNION ALL SELECT 256)
WHERE NOT EXISTS (SELECT 1 FROM IconTextureAtlases WHERE Atlas='CHM_CANAL_ATLAS' AND IconSize=size);
INSERT INTO Improvements (Type,Description,ArtDefineTag,RequiresFlatlands,BuildableOnResources,
    PortraitIndex,IconAtlas)
SELECT 'IMPROVEMENT_CHM_CANAL','Canal','ART_DEF_IMPROVEMENT_CHM_CANAL',1,1,0,'CHM_CANAL_ATLAS'
WHERE NOT EXISTS (SELECT 1 FROM Improvements WHERE Type='IMPROVEMENT_CHM_CANAL');
UPDATE Improvements SET ArtDefineTag='ART_DEF_IMPROVEMENT_CHM_CANAL',PortraitIndex=0,IconAtlas='CHM_CANAL_ATLAS'
WHERE Type='IMPROVEMENT_CHM_CANAL';

-- The 26 old GraphicalOnly rows also appeared in IGE. All variants now
-- live in the art tables and the renderer, outside gameplay improvement IDs.
DELETE FROM Improvements WHERE GraphicalOnly=1 AND Type GLOB 'IMPROVEMENT_CHM_CANAL_*';
DELETE FROM ArtDefine_Landmarks WHERE ImprovementType GLOB 'ART_DEF_IMPROVEMENT_CHM_CANAL*';
DELETE FROM ArtDefine_StrategicView WHERE StrategicViewType GLOB 'ART_DEF_IMPROVEMENT_CHM_CANAL*';
DELETE FROM ArtDefine_LandmarkTypes WHERE Type GLOB 'ART_DEF_IMPROVEMENT_CHM_CANAL*';

-- Canal tiles use six connection bits, three bridge states and three materials.
-- City quays use the 63 nonempty connections. Only index 0 is a real improvement.
CREATE TEMP TABLE CHM_CanalDigit AS
SELECT 0 AS n UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3
UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7;
CREATE TEMP TABLE CHM_CanalArt AS
SELECT idx, 'ART_DEF_IMPROVEMENT_CHM_CANAL' || CASE WHEN idx=0 THEN '' ELSE '_'||idx END AS tag,
       'CHM_Canal_'||idx||'.fxsxml' AS model
FROM (SELECT low.n + 8*high.n + 64*span.n + 192*terrain.n AS idx
      FROM CHM_CanalDigit low CROSS JOIN CHM_CanalDigit high
      CROSS JOIN CHM_CanalDigit span CROSS JOIN CHM_CanalDigit terrain
      WHERE span.n<3 AND terrain.n<3
      UNION ALL
      SELECT 575 + low.n + 8*high.n FROM CHM_CanalDigit low CROSS JOIN CHM_CanalDigit high
      WHERE low.n + 8*high.n > 0);
DROP TABLE CHM_CanalDigit;
INSERT INTO ArtDefine_LandmarkTypes (Type,LandmarkType,FriendlyName)
SELECT tag,'Improvement','Canal' FROM CHM_CanalArt;
INSERT INTO ArtDefine_Landmarks (Era,State,Scale,ImprovementType,LayoutHandler,ResourceType,Model,TerrainContour)
SELECT 'Any',phase,1.0,tag,'SNAPSHOT','ART_DEF_RESOURCE_ALL',
       CASE WHEN phase='Constructed' THEN model ELSE 'CHM_Canal_Works.fxsxml' END,1
FROM CHM_CanalArt CROSS JOIN (SELECT 'Constructed' AS phase UNION ALL SELECT 'UnderConstruction' UNION ALL SELECT 'Pillaged');
INSERT INTO ArtDefine_StrategicView (StrategicViewType,TileType,Asset)
SELECT tag,'Improvement',CASE WHEN idx<576 THEN 'CHM_SV_Canal.dds' ELSE 'CHM_SV_Quay.dds' END
FROM CHM_CanalArt;
DROP TABLE CHM_CanalArt;
INSERT INTO Improvement_ValidTerrains (ImprovementType,TerrainType)
SELECT 'IMPROVEMENT_CHM_CANAL',Type FROM Terrains
WHERE Type IN ('TERRAIN_GRASS','TERRAIN_PLAINS','TERRAIN_DESERT','TERRAIN_TUNDRA','TERRAIN_SNOW')
AND NOT EXISTS (SELECT 1 FROM Improvement_ValidTerrains
                WHERE ImprovementType='IMPROVEMENT_CHM_CANAL' AND TerrainType=Terrains.Type);
INSERT INTO Builds (Type,Description,Time,PrereqTech,ImprovementType,EntityEvent,
    OrderPriority,ShowInPedia)
SELECT 'BUILD_CHM_CANAL','Dig Canal',f.Time,'TECH_MACHINERY','IMPROVEMENT_CHM_CANAL',
    f.EntityEvent,p.OrderPriority,0
FROM Builds f, Builds p WHERE f.Type='BUILD_FORT' AND p.Type='BUILD_POLDER'
AND NOT EXISTS (SELECT 1 FROM Builds WHERE Type='BUILD_CHM_CANAL');
-- Dev 29 caches have the Polder button and explicitly hide it from Machinery.
UPDATE Builds SET ShowInTechTree=1,IconIndex=0,IconAtlas='CHM_CANAL_ATLAS'
WHERE Type='BUILD_CHM_CANAL';
INSERT INTO BuildFeatures (BuildType,FeatureType,PrereqTech,Time,Production,Cost,Remove)
SELECT 'BUILD_CHM_CANAL',FeatureType,PrereqTech,Time,Production,Cost,Remove
FROM BuildFeatures WHERE BuildType='BUILD_FARM'
AND NOT EXISTS (SELECT 1 FROM BuildFeatures WHERE BuildType='BUILD_CHM_CANAL');
INSERT INTO Unit_Builds (UnitType,BuildType)
SELECT 'UNIT_WORKER','BUILD_CHM_CANAL'
WHERE NOT EXISTS (SELECT 1 FROM Unit_Builds WHERE UnitType='UNIT_WORKER' AND BuildType='BUILD_CHM_CANAL');
INSERT OR REPLACE INTO CHM_BuildText VALUES ('BUILD_CHM_CANAL',
    'Dig Canal (Machinery + P153)','開鑿運河（機械 + P153）');
INSERT OR REPLACE INTO CHM_ImprovementText VALUES ('IMPROVEMENT_CHM_CANAL','Canal','運河',
    'Requires Machinery and P153 Strait Through. Workers can dig a Canal on owned flat land within 2 tiles of a coast, ocean or lake. Each tile costs 5 Gold per turn. Ships and Cargo Ships can pass through intact Canals, and adjacent cities count as coastal. Land units pay a river crossing cost on entry unless the tile has an intact Road or Railroad.[NEWLINE]Closing a Canal ends trade routes through it. Ships and Great Admirals move to the nearest valid tile. Cargo Ships return home and need a new coastal home if their city loses coastal status.[NEWLINE]Coastal buildings and Wonders keep their one-time rewards but lose ongoing benefits until coastal access returns. If the Colossus goes inactive, excess routes stop, newest first.',
    '需要機械與 P153「一鏟通兩海」。工人可在境內距海岸、遠洋或湖泊 2 格內的平地上開鑿運河。每格每回合維護費為 5 金幣。完好的運河可供船艦與貨船通行，鄰接城市視為沿海城市。陸軍進入運河格時須支付渡河移動力，該格有完好的道路或鐵路則免。[NEWLINE]運河中斷時，途經的海上貿易路線終止，船艦與海軍上將移往最近的合法地格。貨船返回母港，若該城失去沿海資格，須改派至其他沿海城市。[NEWLINE]城市失去沿海資格時，沿海建築與奇觀的持續效果暫停，恢復沿海資格後重新生效。已獲得的一次性獎勵保留。若大銅像暫停生效且貿易路線超出上限，從最新建立的路線開始依序中止。');
