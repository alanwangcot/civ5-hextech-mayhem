-- Granted only by the corresponding augment. Civ V carries these through upgrades.
INSERT INTO UnitPromotions
    (Type, Description, Help, CannotBeChosen, LostWithUpgrade, MovesChange, VisibilityChange,
     ExtraNavalMovement, EmbarkExtraVisibility, PortraitIndex, IconAtlas)
VALUES
    ('PROMOTION_CHM_TRAILBLAZER', 'TXT_KEY_CHM_S04_NAME', 'TXT_KEY_CHM_S04_HELP',
     1, 0, 1, 1, 1, 1, 0, 'PROMOTION_ATLAS');
INSERT INTO UnitPromotions
    (Type, Description, Help, CannotBeChosen, LostWithUpgrade, MovesChange, ExtraNavalMovement, PortraitIndex, IconAtlas)
VALUES
    ('PROMOTION_CHM_AGILE_WORKER', 'TXT_KEY_CHM_G01_NAME', 'TXT_KEY_CHM_G01_HELP',
     1, 0, 1, 1, 0, 'PROMOTION_ATLAS');
INSERT INTO UnitPromotions
    (Type, Description, Help, CannotBeChosen, LostWithUpgrade, PortraitIndex, IconAtlas)
VALUES
    ('PROMOTION_CHM_SCIENTIST', 'TXT_KEY_CHM_P06_NAME', 'TXT_KEY_CHM_P06_HELP',
     1, 1, 0, 'PROMOTION_ATLAS');
INSERT INTO UnitPromotions
    (Type, Description, Help, CannotBeChosen, LostWithUpgrade, CombatPercent, PortraitIndex, IconAtlas)
VALUES
    ('PROMOTION_CHM_HUNTER', 'TXT_KEY_CHM_P19_NAME', 'TXT_KEY_CHM_P19_HELP',
     1, 0, 20, 0, 'PROMOTION_ATLAS');

INSERT INTO UnitPromotions
    (Type, Description, Help, CannotBeChosen, LostWithUpgrade, PortraitIndex, IconAtlas)
VALUES
    ('PROMOTION_CHM_BOUNTY', 'TXT_KEY_CHM_G19_NAME', 'TXT_KEY_CHM_G19_HELP', 1, 0, 0, 'PROMOTION_ATLAS'),
    ('PROMOTION_CHM_GLASS_CANNON', 'TXT_KEY_CHM_G24_NAME', 'TXT_KEY_CHM_G24_HELP', 1, 0, 0, 'PROMOTION_ATLAS');
