-- A Compass-era work boat using the stock work boat model and one-use action.
CREATE TABLE IF NOT EXISTS CHM_UnitText (Type TEXT PRIMARY KEY, EnglishName TEXT, EnglishHelp TEXT, ChineseName TEXT, ChineseHelp TEXT);
CREATE TABLE IF NOT EXISTS CHM_BuildText (Type TEXT PRIMARY KEY, EnglishName TEXT, ChineseName TEXT);
CREATE TABLE IF NOT EXISTS CHM_ImprovementText (Type TEXT PRIMARY KEY, EnglishName TEXT, ChineseName TEXT, EnglishHelp TEXT, ChineseHelp TEXT);

INSERT INTO UnitClasses (Type,Description,DefaultUnit)
SELECT 'UNITCLASS_CHM_ATLANTIS_WORKBOAT','Atlantean Work Boat','UNIT_CHM_ATLANTIS_WORKBOAT'
WHERE NOT EXISTS (SELECT 1 FROM UnitClasses WHERE Type='UNITCLASS_CHM_ATLANTIS_WORKBOAT');

INSERT INTO Units (Type,Class,Description,Help,Civilopedia,Strategy,PrereqTech,Cost,Moves,BaseSightRange,
    Domain,CivilianAttackPriority,DefaultUnitAI,MilitarySupport,MilitaryProduction,Mechanized,
    AdvancedStartCost,WorkRate,XPValueDefense,UnitArtInfo,UnitArtInfoEraVariation,MoveRate,
    UnitFlagIconOffset,PortraitIndex,IconAtlas,UnitFlagAtlas)
SELECT 'UNIT_CHM_ATLANTIS_WORKBOAT','UNITCLASS_CHM_ATLANTIS_WORKBOAT','Atlantean Work Boat',
    'Atlantean Work Boat','Atlantean Work Boat','Atlantean Work Boat','TECH_COMPASS',Cost,Moves,BaseSightRange,
    Domain,CivilianAttackPriority,DefaultUnitAI,MilitarySupport,MilitaryProduction,Mechanized,
    -1,WorkRate,XPValueDefense,UnitArtInfo,UnitArtInfoEraVariation,MoveRate,
    UnitFlagIconOffset,PortraitIndex,IconAtlas,UnitFlagAtlas
FROM Units WHERE Type='UNIT_WORKBOAT'
AND NOT EXISTS (SELECT 1 FROM Units WHERE Type='UNIT_CHM_ATLANTIS_WORKBOAT');

-- Workers now build the platform. The boat stays defined, untrainable, for saves that still hold one.
UPDATE Units SET PrereqTech=NULL WHERE Type='UNIT_CHM_ATLANTIS_WORKBOAT';

INSERT OR REPLACE INTO CHM_UnitText VALUES ('UNIT_CHM_ATLANTIS_WORKBOAT','Atlantean Work Boat',
    'No longer trained; Workers build Atlantean Platforms. A boat already afloat can still be expended to build one.',
    '亞特蘭蒂斯工作船','已無法生產，改由工人建立亞特蘭蒂斯平台。現存的工作船仍可消耗自身建立平台。');

INSERT INTO IconTextureAtlases (Atlas,IconSize,Filename,IconsPerRow,IconsPerColumn)
SELECT 'CHM_ATLANTIS_PLATFORM_ATLAS',size,'CHM_AtlanteanPlatform' || size || '.dds',1,1
FROM (SELECT 36 AS size UNION ALL SELECT 45 UNION ALL SELECT 50 UNION ALL SELECT 64 UNION ALL SELECT 256)
WHERE NOT EXISTS (SELECT 1 FROM IconTextureAtlases WHERE Atlas='CHM_ATLANTIS_PLATFORM_ATLAS' AND IconSize=size);
INSERT INTO Improvements (Type,Description,Help,Civilopedia,ArtDefineTag,Water,DestroyedWhenPillaged,
    IgnoreOwnership,PillageGold,PortraitIndex,IconAtlas)
SELECT 'IMPROVEMENT_CHM_ATLANTIS_PLATFORM','Atlantean Platform','Atlantean Platform','Atlantean Platform',
    'ART_DEF_IMPROVEMENT_CHM_ATLANTIS_PLATFORM',1,DestroyedWhenPillaged,1,PillageGold,PortraitIndex,IconAtlas
FROM Improvements WHERE Type='IMPROVEMENT_OFFSHORE_PLATFORM'
AND NOT EXISTS (SELECT 1 FROM Improvements WHERE Type='IMPROVEMENT_CHM_ATLANTIS_PLATFORM');
-- Platforms used to borrow the Offshore Platform's art, which BNW draws only on Oil. Landmarks.sql defines their own.
UPDATE Improvements SET ArtDefineTag='ART_DEF_IMPROVEMENT_CHM_ATLANTIS_PLATFORM',
    PortraitIndex=0,IconAtlas='CHM_ATLANTIS_PLATFORM_ATLAS'
WHERE Type='IMPROVEMENT_CHM_ATLANTIS_PLATFORM';
INSERT OR REPLACE INTO CHM_ImprovementText VALUES ('IMPROVEMENT_CHM_ATLANTIS_PLATFORM',
    'Atlantean Platform','亞特蘭蒂斯平台',
    'Requires Compass and P143 Atlantis. Workers can build on unimproved Coast or Ocean without a resource. +1 Production. Gain +1 Food after Scientific Theory.',
    '需要羅盤與 P143「亞特蘭蒂斯」。工人可在無資源、無改良設施的近海或海洋地塊建立平台。+1 生產力，研究科學理論後再 +1 糧食。');

INSERT INTO Improvement_ValidTerrains (ImprovementType,TerrainType)
SELECT 'IMPROVEMENT_CHM_ATLANTIS_PLATFORM',Type FROM Terrains WHERE Type IN ('TERRAIN_COAST','TERRAIN_OCEAN')
AND NOT EXISTS (SELECT 1 FROM Improvement_ValidTerrains WHERE ImprovementType='IMPROVEMENT_CHM_ATLANTIS_PLATFORM' AND TerrainType=Terrains.Type);
INSERT INTO Improvement_Yields (ImprovementType,YieldType,Yield)
SELECT 'IMPROVEMENT_CHM_ATLANTIS_PLATFORM','YIELD_PRODUCTION',1
WHERE NOT EXISTS (SELECT 1 FROM Improvement_Yields WHERE ImprovementType='IMPROVEMENT_CHM_ATLANTIS_PLATFORM' AND YieldType='YIELD_PRODUCTION');
-- Replace the old Chemistry and Scientific Theory bonuses on cache upgrades.
DELETE FROM Improvement_TechYieldChanges WHERE ImprovementType='IMPROVEMENT_CHM_ATLANTIS_PLATFORM';
INSERT INTO Improvement_TechYieldChanges (ImprovementType,TechType,YieldType,Yield)
VALUES ('IMPROVEMENT_CHM_ATLANTIS_PLATFORM','TECH_SCIENTIFIC_THEORY','YIELD_FOOD',1);

INSERT INTO Builds (Type,Description,Water,PrereqTech,ImprovementType)
SELECT 'BUILD_CHM_ATLANTIS_PLATFORM','Build Atlantean Platform',1,'TECH_COMPASS',
    'IMPROVEMENT_CHM_ATLANTIS_PLATFORM'
WHERE NOT EXISTS (SELECT 1 FROM Builds WHERE Type='BUILD_CHM_ATLANTIS_PLATFORM');
-- Workers build the platform in as many turns as a Farm, without being used up.
UPDATE Builds SET Kill=0,Help=NULL,ShowInTechTree=1,IconIndex=0,IconAtlas='CHM_ATLANTIS_PLATFORM_ATLAS',
    Time=(SELECT Time FROM Builds WHERE Type='BUILD_FARM'),
    EntityEvent=(SELECT EntityEvent FROM Builds WHERE Type='BUILD_FARM')
WHERE Type='BUILD_CHM_ATLANTIS_PLATFORM';
INSERT INTO Unit_Builds (UnitType,BuildType)
SELECT DISTINCT UnitType,'BUILD_CHM_ATLANTIS_PLATFORM' FROM Unit_Builds WHERE BuildType='BUILD_FARM'
AND UnitType NOT IN (SELECT UnitType FROM Unit_Builds WHERE BuildType='BUILD_CHM_ATLANTIS_PLATFORM');
INSERT INTO Unit_Builds (UnitType,BuildType)
SELECT 'UNIT_CHM_ATLANTIS_WORKBOAT','BUILD_CHM_ATLANTIS_PLATFORM'
WHERE NOT EXISTS (SELECT 1 FROM Unit_Builds WHERE UnitType='UNIT_CHM_ATLANTIS_WORKBOAT' AND BuildType='BUILD_CHM_ATLANTIS_PLATFORM');
INSERT OR REPLACE INTO CHM_BuildText VALUES ('BUILD_CHM_ATLANTIS_PLATFORM',
    'Build Atlantean Platform (Compass + P143)','建立亞特蘭蒂斯平台（羅盤 + P143）');
