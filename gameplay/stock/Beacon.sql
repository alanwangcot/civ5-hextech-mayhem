-- S29's beacon. The game core places it on an unowned tile; pillaging destroys it and the beacon with it.
INSERT INTO Improvements (Type,Description,Help,Civilopedia,ArtDefineTag,DestroyedWhenPillaged,PillageGold,PortraitIndex,IconAtlas)
SELECT 'IMPROVEMENT_CHM_BEACON','Beacon','Beacon','Beacon','ART_DEF_IMPROVEMENT_CHM_BEACON',1,0,PortraitIndex,IconAtlas
FROM Improvements WHERE Type='IMPROVEMENT_LANDMARK'
AND NOT EXISTS (SELECT 1 FROM Improvements WHERE Type='IMPROVEMENT_CHM_BEACON');
INSERT OR REPLACE INTO CHM_ImprovementText VALUES ('IMPROVEMENT_CHM_BEACON','Beacon','烽火臺',
    'Warded: its civilization sees within 3 tiles. Destroyed when pillaged, or when another civilization or city-state claims the tile.',
    '這裡有眼：所屬文明獲得周圍 3 格視野。被掠奪，或該格被其他文明或城邦佔有時摧毀。');
