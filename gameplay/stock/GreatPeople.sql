-- Great Merchants may hold a trade mission anywhere (native/greatpeople/patch_hooks.py).
CREATE TABLE IF NOT EXISTS CHM_MissionText (Type TEXT PRIMARY KEY, EnglishHelp TEXT, ChineseHelp TEXT);
INSERT OR REPLACE INTO CHM_MissionText VALUES ('MISSION_TRADE',
'The Great Merchant conducts a trade mission wherever it stands, giving you a large amount of [ICON_GOLD] Gold. In the territory of a city-state you are not at war with, it also improves relations with that city-state. In another major civilization''s territory, you also gain [ICON_GOLD] Gold equal to twice that civilization''s Gold per turn, at least 50 and at most 200. It consumes the Great Person.',
'大商業家在所在地點開展貿易任務，使您獲得大量[ICON_GOLD]金幣。若在未與您交戰的城邦領土內，同時改善與該城邦的關係。若在其他主要文明的領土內，另獲得該文明每回合金幣收入 2 倍的[ICON_GOLD]金幣，最少 50、最多 200。此指令將消耗偉人。');
