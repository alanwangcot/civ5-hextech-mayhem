-- The host's switch for test grants and removals in multiplayer. Every package reads the same
-- game option, so each change applies on every peer or on none. Games on one machine do not need it.
INSERT INTO GameOptions (Type,Description,Help,"Default",Visible,SupportsSinglePlayer,SupportsMultiplayer)
SELECT 'GAMEOPTION_CHM_TEST_TOOLS','Hextech Mayhem: test tools','',0,1,0,1
WHERE NOT EXISTS (SELECT 1 FROM GameOptions WHERE Type='GAMEOPTION_CHM_TEST_TOOLS');
CREATE TABLE IF NOT EXISTS CHM_GameOptionText (Type TEXT PRIMARY KEY, EnglishName TEXT, EnglishHelp TEXT, ChineseName TEXT, ChineseHelp TEXT);
INSERT OR REPLACE INTO CHM_GameOptionText VALUES ('GAMEOPTION_CHM_TEST_TOOLS','Hextech Mayhem: test tools',
'Players on the developer launcher can give and remove any player''s augments during the game. Every player is notified of each change.',
'文明海斗：測試工具','使用開發版啟動器的玩家可在遊戲中給予或移除任何玩家的符文，每次變更都會通知所有玩家。');
