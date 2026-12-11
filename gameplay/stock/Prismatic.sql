-- P43 no longer unlocks this process, and no city can choose it. The row stays so saves made
-- while a city ran it still load; the city drops the order at its next turn.
INSERT INTO Processes (Type,Description,Help,Strategy,PortraitIndex,IconAtlas)
SELECT 'PROCESS_CHM_ENTERTAINMENT','Entertainment',
'Convert 25% of this city''s production to empire happiness, up to 10 per city.',
'Convert 25% of this city''s production to empire happiness, up to 10 per city.',0,'INTL_PROJECT_ATLAS_EXP2'
WHERE NOT EXISTS(SELECT 1 FROM Processes WHERE Type='PROCESS_CHM_ENTERTAINMENT');
CREATE TABLE IF NOT EXISTS CHM_ProcessText (Type TEXT PRIMARY KEY, EnglishName TEXT, EnglishHelp TEXT, ChineseName TEXT, ChineseHelp TEXT);
INSERT OR REPLACE INTO CHM_ProcessText VALUES ('PROCESS_CHM_ENTERTAINMENT','Entertainment',
'Convert 25% of this city''s production to empire happiness, up to 10 per city.',
'娛樂','將本城 25% 的生產力轉為帝國幸福度，每城最多 +10。');
INSERT INTO Process_Flavors (ProcessType,FlavorType,Flavor)
SELECT 'PROCESS_CHM_ENTERTAINMENT','FLAVOR_HAPPINESS',5
WHERE NOT EXISTS(SELECT 1 FROM Process_Flavors WHERE ProcessType='PROCESS_CHM_ENTERTAINMENT' AND FlavorType='FLAVOR_HAPPINESS');
