-- Two assignable capital Scientist seats for G100. The ordinary Palace is unchanged.
INSERT INTO BuildingClasses (Type, DefaultBuilding, Description, MaxPlayerInstances)
SELECT 'BUILDINGCLASS_CHM_PALACE_SCIENCE','BUILDING_CHM_PALACE_SCIENCE','TXT_KEY_BUILDING_PALACE',-1
WHERE NOT EXISTS (SELECT 1 FROM BuildingClasses WHERE Type='BUILDINGCLASS_CHM_PALACE_SCIENCE');
INSERT INTO Buildings (Type, BuildingClass, Description, Civilopedia, Help, Cost, FaithCost,
    GreatWorkCount, SpecialistType, SpecialistCount, PortraitIndex, IconAtlas, NeverCapture)
SELECT 'BUILDING_CHM_PALACE_SCIENCE','BUILDINGCLASS_CHM_PALACE_SCIENCE',Description,Civilopedia,
    'TXT_KEY_SPECIALIST_SCIENTIST',-1,-1,-1,'SPECIALIST_SCIENTIST',2,PortraitIndex,IconAtlas,1
FROM Buildings WHERE Type='BUILDING_PALACE'
AND NOT EXISTS (SELECT 1 FROM Buildings WHERE Type='BUILDING_CHM_PALACE_SCIENCE');
-- G134 lets its holder's Workers remove a bonus resource on land. It takes as long
-- as clearing Forest. The DLL limits it to holders, their own or unclaimed land and
-- the technology that improves the resource.
INSERT INTO Builds (Type,Description,Time,EntityEvent,OrderPriority,IconIndex,IconAtlas,ShowInPedia,ShowInTechTree)
SELECT 'BUILD_CHM_REMOVE_RESOURCE','Harvest Resource',Time,'ENTITY_EVENT_CHOP',50,38,'UNIT_ACTION_ATLAS',0,0
FROM BuildFeatures WHERE BuildType='BUILD_REMOVE_FOREST' AND FeatureType='FEATURE_FOREST'
AND NOT EXISTS (SELECT 1 FROM Builds WHERE Type='BUILD_CHM_REMOVE_RESOURCE');
INSERT INTO Unit_Builds (UnitType,BuildType)
SELECT UnitType,'BUILD_CHM_REMOVE_RESOURCE' FROM Unit_Builds WHERE BuildType='BUILD_REMOVE_FOREST'
AND NOT EXISTS (SELECT 1 FROM Unit_Builds WHERE BuildType='BUILD_CHM_REMOVE_RESOURCE');
CREATE TABLE IF NOT EXISTS CHM_BuildText (Type TEXT PRIMARY KEY, EnglishName TEXT, ChineseName TEXT);
INSERT OR REPLACE INTO CHM_BuildText VALUES ('BUILD_CHM_REMOVE_RESOURCE','Harvest Resource','收穫資源');
-- S123 Fox Apostles: a Longswordsman with a Missionary's charges and religious strength, bought
-- for 300 Faith at Standard speed (200 on Quick), scaled by era like a Missionary. Cost -1 keeps it
-- out of production, Gold purchases and gifted units. The DLL limits Faith purchases to holders,
-- prices its upgrade as a Longswordsman's, keeps it fighting when its preaching ends and gives it a
-- Missionary's right of entry, which the ejection at a declaration of war ignores.
-- Its portrait and map flag use Civ VI's Apostle glyph (tools/make_unit_icons.py).
INSERT INTO IconTextureAtlases (Atlas,IconSize,Filename,IconsPerRow,IconsPerColumn)
SELECT * FROM (
    SELECT 'CHM_FOX_APOSTLE_ATLAS',256,'CHM_FoxApostle256.dds',1,1 UNION ALL
    SELECT 'CHM_FOX_APOSTLE_ATLAS',128,'CHM_FoxApostle128.dds',1,1 UNION ALL
    SELECT 'CHM_FOX_APOSTLE_ATLAS',80,'CHM_FoxApostle80.dds',1,1 UNION ALL
    SELECT 'CHM_FOX_APOSTLE_ATLAS',64,'CHM_FoxApostle64.dds',1,1 UNION ALL
    SELECT 'CHM_FOX_APOSTLE_ATLAS',45,'CHM_FoxApostle45.dds',1,1 UNION ALL
    SELECT 'CHM_FOX_APOSTLE_FLAG_ATLAS',32,'CHM_FoxApostleFlag32.dds',1,1)
WHERE NOT EXISTS (SELECT 1 FROM IconTextureAtlases WHERE Atlas='CHM_FOX_APOSTLE_ATLAS');
INSERT INTO UnitClasses (Type,Description,DefaultUnit)
SELECT 'UNITCLASS_CHM_FOX_APOSTLE','Fox Apostle','UNIT_CHM_FOX_APOSTLE'
WHERE NOT EXISTS (SELECT 1 FROM UnitClasses WHERE Type='UNITCLASS_CHM_FOX_APOSTLE');
INSERT INTO Units (Class,Type,PrereqTech,Combat,Cost,FaithCost,Moves,CombatClass,Domain,DefaultUnitAI,
    Description,Civilopedia,Strategy,Help,MilitarySupport,MilitaryProduction,Pillage,GoodyHutUpgradeUnitClass,
    AdvancedStartCost,XPValueAttack,XPValueDefense,SpreadReligion,ReligionSpreads,ReligiousStrength,
    UnitArtInfo,UnitFlagAtlas,UnitFlagIconOffset,IconAtlas,PortraitIndex)
SELECT 'UNITCLASS_CHM_FOX_APOSTLE','UNIT_CHM_FOX_APOSTLE','TECH_THEOLOGY',s.Combat,-1,300,s.Moves,
    s.CombatClass,s.Domain,s.DefaultUnitAI,'Fox Apostle','Fox Apostle','Fox Apostle','Fox Apostle',
    s.MilitarySupport,s.MilitaryProduction,s.Pillage,s.GoodyHutUpgradeUnitClass,-1,s.XPValueAttack,s.XPValueDefense,
    1,m.ReligionSpreads,m.ReligiousStrength,s.UnitArtInfo,'CHM_FOX_APOSTLE_FLAG_ATLAS',0,'CHM_FOX_APOSTLE_ATLAS',0
FROM Units s, Units m WHERE s.Type='UNIT_LONGSWORDSMAN' AND m.Type='UNIT_MISSIONARY'
AND NOT EXISTS (SELECT 1 FROM Units WHERE Type='UNIT_CHM_FOX_APOSTLE');
-- Caches from before the Faith-only price and the Apostle glyph hold a Missionary's price and icons.
UPDATE Units SET FaithCost=300,UnitFlagAtlas='CHM_FOX_APOSTLE_FLAG_ATLAS',UnitFlagIconOffset=0,
    IconAtlas='CHM_FOX_APOSTLE_ATLAS',PortraitIndex=0 WHERE Type='UNIT_CHM_FOX_APOSTLE';
INSERT INTO Unit_ClassUpgrades (UnitType,UnitClassType)
SELECT 'UNIT_CHM_FOX_APOSTLE',UnitClassType FROM Unit_ClassUpgrades WHERE UnitType='UNIT_LONGSWORDSMAN'
AND NOT EXISTS (SELECT 1 FROM Unit_ClassUpgrades WHERE UnitType='UNIT_CHM_FOX_APOSTLE');
INSERT INTO Unit_AITypes (UnitType,UnitAIType)
SELECT 'UNIT_CHM_FOX_APOSTLE',UnitAIType FROM Unit_AITypes WHERE UnitType='UNIT_LONGSWORDSMAN'
AND NOT EXISTS (SELECT 1 FROM Unit_AITypes WHERE UnitType='UNIT_CHM_FOX_APOSTLE');
INSERT INTO Unit_Flavors (UnitType,FlavorType,Flavor)
SELECT 'UNIT_CHM_FOX_APOSTLE',FlavorType,Flavor FROM Unit_Flavors WHERE UnitType='UNIT_LONGSWORDSMAN'
AND NOT EXISTS (SELECT 1 FROM Unit_Flavors WHERE UnitType='UNIT_CHM_FOX_APOSTLE');
-- The Missionary's rival-territory loss, lost with the upgrade along with the preaching.
INSERT INTO UnitPromotions (Type,Description,Help,Sound,CannotBeChosen,LostWithUpgrade,
    ReligiousStrengthLossRivalTerritory,PortraitIndex,IconAtlas)
SELECT 'PROMOTION_CHM_FOX_APOSTLE','Fox Apostle','Fox Apostle',Sound,1,1,
    ReligiousStrengthLossRivalTerritory,PortraitIndex,IconAtlas
FROM UnitPromotions WHERE Type='PROMOTION_UNWELCOME_EVANGELIST'
AND NOT EXISTS (SELECT 1 FROM UnitPromotions WHERE Type='PROMOTION_CHM_FOX_APOSTLE');
-- Like the other CHM promotions it has no Civilopedia entry. Earlier builds gave it the
-- evangelist's PediaType without a PediaEntry, which stopped the stock Civilopedia from loading.
UPDATE UnitPromotions SET PediaType=NULL WHERE Type='PROMOTION_CHM_FOX_APOSTLE';
INSERT INTO Unit_FreePromotions (UnitType,PromotionType)
SELECT 'UNIT_CHM_FOX_APOSTLE','PROMOTION_CHM_FOX_APOSTLE'
WHERE NOT EXISTS (SELECT 1 FROM Unit_FreePromotions WHERE UnitType='UNIT_CHM_FOX_APOSTLE');
INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_FOX_APOSTLE','Fox Apostle',
'Spreads the religion of the city it was bought in twice, with a Missionary''s strength. Loses 250 religious strength each turn it ends in another civilization''s territory without Open Borders. Like a Missionary, it may enter that territory, but it is expelled when war breaks out with its owner. Upgrading ends its preaching.',
'狐衛兵','可傳播購買城市的宗教 2 次，宗教強度與傳教士相同。每回合在未開放邊界的其他文明領土結束時，宗教強度 -250。與傳教士一樣可進入該領土，但與其擁有者開戰時會被逐出。升級後不再傳教。');
-- G143: marks a unit that has already paid out under Lend-Lease. Upgrades and gifts keep it.
INSERT INTO UnitPromotions (Type,Description,Help,CannotBeChosen,LostWithUpgrade,PortraitIndex,IconAtlas)
SELECT 'PROMOTION_CHM_LEND_LEASE','Lend-Lease','Lend-Lease',1,0,0,'PROMOTION_ATLAS'
WHERE NOT EXISTS(SELECT 1 FROM UnitPromotions WHERE Type='PROMOTION_CHM_LEND_LEASE');
INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_LEND_LEASE','Lend-Lease',
'Already paid out under Lend-Lease. Gifting this unit again pays no Gold.','租借法案','已依租借法案領取過金幣，再次贈送此單位不會獲得金幣。');
CREATE TABLE IF NOT EXISTS CHM_UnitText (Type TEXT PRIMARY KEY, EnglishName TEXT, EnglishHelp TEXT, ChineseName TEXT, ChineseHelp TEXT);
INSERT OR REPLACE INTO CHM_UnitText VALUES ('UNIT_CHM_FOX_APOSTLE','Fox Apostle',
'A Longswordsman who preaches. Bought with Faith in a city with a majority religion. Spreads that religion twice with a Missionary''s strength, and loses 250 religious strength each turn it ends in another civilization''s territory without Open Borders. Like a Missionary, it may enter other civilizations'' territory without Open Borders, but it is expelled from a civilization''s territory when war breaks out with it. Upgrades to a Musketman.',
'狐衛兵','會傳教的長劍士。在有主要宗教的城市以信仰值購買。可傳播該宗教 2 次，宗教強度與傳教士相同；每回合在未開放邊界的其他文明領土結束時，宗教強度 -250。與傳教士一樣，它毋須開放邊界即可進入其他文明領土，但與該文明開戰時會被逐出其領土。可升級為火槍兵。');
