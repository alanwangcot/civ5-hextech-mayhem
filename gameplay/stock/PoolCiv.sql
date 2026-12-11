-- Extra use for the native Feitoria build. The SDK also requires Portugal's augment and a sea luxury.
INSERT INTO Unit_Builds (UnitType,BuildType)
SELECT 'UNIT_WORKBOAT','BUILD_FEITORIA'
WHERE NOT EXISTS(SELECT 1 FROM Unit_Builds WHERE UnitType='UNIT_WORKBOAT' AND BuildType='BUILD_FEITORIA');
INSERT INTO UnitPromotions (Type,Description,Help,CannotBeChosen,LostWithUpgrade,MovesChange,ExtraNavalMovement,PortraitIndex,IconAtlas)
SELECT 'PROMOTION_CHM_BLITZ_DELIVERY','Blitz Delivery','+1 Movement.',1,0,1,1,0,'PROMOTION_ATLAS'
WHERE NOT EXISTS(SELECT 1 FROM UnitPromotions WHERE Type='PROMOTION_CHM_BLITZ_DELIVERY');
INSERT OR REPLACE INTO CHM_PromotionText VALUES ('PROMOTION_CHM_BLITZ_DELIVERY','Blitz Delivery',
'+1 Movement, retained on upgrade.','閃電到貨','移動力 +1，升級後保留。');
