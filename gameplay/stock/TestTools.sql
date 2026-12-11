-- 0.1.0-alpha41 and build9-dev added a test tools game option that crashed the multiplayer lobby.
-- Remove it from game databases that still hold it.
DELETE FROM GameOptions WHERE Type='GAMEOPTION_CHM_TEST_TOOLS';
