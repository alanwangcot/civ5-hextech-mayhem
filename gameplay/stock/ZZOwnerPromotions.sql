-- Gifts and upgrades use CvUnit::convert. Recompute these three abilities
-- for the receiving player after BNW has copied the unit's own promotions.
INSERT INTO UnitPromotions
    (Type,Description,Help,CannotBeChosen,LostWithUpgrade,CanMoveAfterAttacking,PortraitIndex,IconAtlas)
SELECT 'PROMOTION_CHM_SHOOT_AND_SCOOT','Shoot and Scoot','Shoot and Scoot',1,1,1,59,'ABILITY_ATLAS'
WHERE NOT EXISTS (SELECT 1 FROM UnitPromotions WHERE Type='PROMOTION_CHM_SHOOT_AND_SCOOT');
INSERT INTO UnitPromotions
    (Type,Description,Help,CannotBeChosen,LostWithUpgrade,CaptureDefeatedEnemy,PortraitIndex,IconAtlas)
SELECT 'PROMOTION_CHM_PRIZE_CREW','Prize Crew','Prize Crew',1,1,1,59,'ABILITY_ATLAS'
WHERE NOT EXISTS (SELECT 1 FROM UnitPromotions WHERE Type='PROMOTION_CHM_PRIZE_CREW');
INSERT INTO UnitPromotions
    (Type,Description,Help,CannotBeChosen,LostWithUpgrade,VisibilityChange,PortraitIndex,IconAtlas)
SELECT 'PROMOTION_CHM_EYES_ON_THE_ROAD','Eyes on the Road','Eyes on the Road',1,1,1,59,'ABILITY_ATLAS'
WHERE NOT EXISTS (SELECT 1 FROM UnitPromotions WHERE Type='PROMOTION_CHM_EYES_ON_THE_ROAD');

INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_SHOOT_AND_SCOOT','Shoot and Scoot',
'Can move after attacking while its owner holds Shoot and Scoot.',
'打了就跑','擁有者持有「打了就跑」時，此單位可在攻擊後移動。');
INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_PRIZE_CREW','Prize Crew',
'Can capture defeated enemy ships while its owner holds Prize Crew.',
'順手牽羊','擁有者持有「順手牽羊」時，此單位有機會俘獲擊敗的敵艦。');
INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_EYES_ON_THE_ROAD','Eyes on the Road',
'+1 Sight on land while its owner holds Eyes on the Road.',
'出門看路','擁有者持有「出門看路」時，此單位在陸地上的視野 +1 格。');
