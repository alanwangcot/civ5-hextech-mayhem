-- Append new types after the shipped promotions. The unit keeps these on
-- upgrade and gift. A free promotion marker disappears when spent.
INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_THIRD_HIT','Third Hit’s the Charm',
    'Every third attack against a military unit gains +25% attack strength. The count follows this unit through upgrades and gifts.',
    '三環才是本體','此單位每第 3 次攻擊軍事單位時，攻擊力 +25%。升級或贈送後保留攻擊次數。');
INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_DRAW_SWORD','Draw Your Sword!',
    'Heals 10 HP after its first surviving melee attack each turn.',
    '拔劍吧！','此單位每回合首次近戰攻擊後若存活，恢復 10 點生命值。');
INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_COAST_GUARD','Coast Guard',
    'This ship can choose one free standard promotion.',
    '海岸警衛隊','此艦可免費選擇 1 項一般晉升。');
INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_FRONT_DESK','Front Desk',
    'This unit can choose one free standard promotion.',
    '先登記，再出發','此單位可免費選擇 1 項一般晉升。');
INSERT INTO UnitPromotions (Type,Description,Help,CannotBeChosen,LostWithUpgrade,PortraitIndex,IconAtlas)
SELECT t.Type,t.EnglishName,t.EnglishHelp,1,0,
       CASE t.Type WHEN 'PROMOTION_CHM_THIRD_HIT' THEN 9 WHEN 'PROMOTION_CHM_DRAW_SWORD' THEN 31
                   WHEN 'PROMOTION_CHM_COAST_GUARD' THEN 52 ELSE 19 END,'PROMOTION_ATLAS'
FROM CHM_PromotionText t
WHERE t.Type IN ('PROMOTION_CHM_THIRD_HIT','PROMOTION_CHM_DRAW_SWORD','PROMOTION_CHM_COAST_GUARD','PROMOTION_CHM_FRONT_DESK')
  AND NOT EXISTS (SELECT 1 FROM UnitPromotions p WHERE p.Type=t.Type)
ORDER BY t.Type;

-- Promotion tooltips describe what this unit can do, without repeating how
-- many other units the original player can earn.
UPDATE CHM_PromotionText SET
    EnglishHelp='+100% Ranged Strength. This unit takes 50% more damage. Both effects stay with this unit through upgrades and gifts.',
    ChineseHelp='遠程戰鬥力 +100%，受到的傷害 +50%。此單位升級或贈送後保留兩項效果。'
WHERE Type='PROMOTION_CHM_GLASS_CANNON';
UPDATE CHM_PromotionText SET
    EnglishHelp='+1 Movement and +1 Sight. Both bonuses stay with this unit through upgrades and gifts.',
    ChineseHelp='移動力 +1、視野 +1。此單位升級或贈送後保留兩項效果。'
WHERE Type='PROMOTION_CHM_TRAILBLAZER';
UPDATE CHM_PromotionText SET
    EnglishHelp='+1 Movement. This Worker keeps the bonus when gifted.',
    ChineseHelp='移動力 +1。此工人贈送後保留加成。'
WHERE Type='PROMOTION_CHM_AGILE_WORKER';
UPDATE CHM_PromotionText SET
    EnglishHelp='+20% Combat Strength. The original pair shares 3 free promotions for killing barbarian military units. Each promotion goes to the unit that made the kill.',
    ChineseHelp='戰鬥力 +20%。原本的兩支獵人部隊合計前 3 次擊殺蠻族軍事單位時，由擊殺者各獲得 1 次免費晉升。'
WHERE Type='PROMOTION_CHM_HUNTER';

-- Append separately so existing promotion IDs keep their order.
INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_CARTOGRAPHER','Cartographer’s Fee',
    'This unit earns Gold for each new tile it reveals. The marker disappears when the Gold limit is reached or the unit changes hands.',
    '這片圖我探的','此單位每揭開一格新地塊即可獲得金幣。達到金幣上限或轉交單位後，此標記消失。');
INSERT INTO UnitPromotions (Type,Description,Help,CannotBeChosen,LostWithUpgrade,PortraitIndex,IconAtlas)
SELECT t.Type,t.EnglishName,t.EnglishHelp,1,0,0,'CHM_AUGMENT_PROMOTION_ATLAS'
FROM CHM_PromotionText t WHERE t.Type='PROMOTION_CHM_CARTOGRAPHER'
  AND NOT EXISTS (SELECT 1 FROM UnitPromotions p WHERE p.Type=t.Type);

-- G131 grants sight to the unit. BNW's EXTRA_SIGHT_II is an innate bonus
-- (e.g. the Conquistador) that CvUnit::convert intentionally drops.
INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_DIPLOMATIC_IMMUNITY','Diplomatic Immunity',
    '+2 Sight. This unit keeps the bonus through upgrades, including at Ancient Ruins.',
    '微服出巡','視野 +2 格。升級後保留此加成，透過遠古遺跡升級也一樣。');
INSERT INTO UnitPromotions (Type,Description,Help,CannotBeChosen,LostWithUpgrade,VisibilityChange,PortraitIndex,IconAtlas)
SELECT t.Type,t.EnglishName,t.EnglishHelp,1,0,2,0,'CHM_AUGMENT_PROMOTION_ATLAS'
FROM CHM_PromotionText t WHERE t.Type='PROMOTION_CHM_DIPLOMATIC_IMMUNITY'
  AND NOT EXISTS (SELECT 1 FROM UnitPromotions p WHERE p.Type=t.Type);

-- Apply after all CHM promotion inserts, including rows from earlier packages.
INSERT INTO IconTextureAtlases (Atlas,IconSize,Filename,IconsPerRow,IconsPerColumn)
SELECT 'CHM_AUGMENT_PROMOTION_ATLAS',size,'CHM_AugmentPromotion' || size || '.dds',1,1
FROM (SELECT 32 AS size UNION ALL SELECT 45 UNION ALL SELECT 64 UNION ALL SELECT 256)
WHERE NOT EXISTS (SELECT 1 FROM IconTextureAtlases WHERE Atlas='CHM_AUGMENT_PROMOTION_ATLAS' AND IconSize=size);
UPDATE UnitPromotions SET IconAtlas='CHM_AUGMENT_PROMOTION_ATLAS', PortraitIndex=0
WHERE Type GLOB 'PROMOTION_CHM_*';
