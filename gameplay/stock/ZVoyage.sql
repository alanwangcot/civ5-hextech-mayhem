-- P152 research portraits. Unit badges keep the shared augment promotion art.
INSERT INTO IconTextureAtlases (Atlas,IconSize,Filename,IconsPerRow,IconsPerColumn)
SELECT 'CHM_FORMATIONS_ATLAS',size,'CHM_Formations' || size || '.dds',2,1
FROM (SELECT 45 AS size UNION ALL SELECT 64)
WHERE NOT EXISTS (SELECT 1 FROM IconTextureAtlases WHERE Atlas='CHM_FORMATIONS_ATLAS' AND IconSize=size);

-- Append after shipped promotion IDs. A merger replaces the previous rank.
INSERT INTO UnitPromotions (Type, Description, Help, CannotBeChosen, LostWithUpgrade, CombatPercent, PortraitIndex, IconAtlas)
SELECT 'PROMOTION_CHM_CORPS', 'TXT_KEY_CHM_CORPS_NAME', 'TXT_KEY_CHM_CORPS_HELP', 1, 0, 0, 0, 'PROMOTION_ATLAS'
WHERE NOT EXISTS (SELECT 1 FROM UnitPromotions WHERE Type='PROMOTION_CHM_CORPS');
INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_CORPS','Corps',
    '+35% base melee and ranged strength, retained through upgrades and gifts. With the augment and Replaceable Parts, add another unit of this type to form an Army.',
    '軍團','基礎近戰與遠程戰鬥力 +35%，升級或贈送後保留。持有「三人成軍」且已研發可替換部件時，再合併 1 支同類單位可組成集團軍。');

INSERT INTO UnitPromotions (Type, Description, Help, CannotBeChosen, LostWithUpgrade, CombatPercent, PortraitIndex, IconAtlas)
SELECT 'PROMOTION_CHM_FIELD_ARMY', 'TXT_KEY_CHM_FIELD_ARMY_NAME', 'TXT_KEY_CHM_FIELD_ARMY_HELP', 1, 0, 0, 1, 'PROMOTION_ATLAS'
WHERE NOT EXISTS (SELECT 1 FROM UnitPromotions WHERE Type='PROMOTION_CHM_FIELD_ARMY');
-- A cached database can still contain the previous ranks. Preserve promotion IDs.
UPDATE UnitPromotions SET CombatPercent=0 WHERE Type IN ('PROMOTION_CHM_CORPS','PROMOTION_CHM_FIELD_ARMY');
INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_FIELD_ARMY','Army',
    '+60% base melee and ranged strength, retained through upgrades and gifts.','集團軍','基礎近戰與遠程戰鬥力 +60%，升級或贈送後保留。');
