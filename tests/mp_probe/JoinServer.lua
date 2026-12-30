-- Copyright (c) 2026 Alan Wang
-- The private package supplies chmSave. Only the assigned game DLL can
-- recognize its room, seat and random seed after the local loader begins.
include("CHMJoinFile")
local chmSave = CHMJoinFile
local chmButton, chmLoading
local chmLabel = Locale.GetCurrentLanguage().Type:upper() == "ZH_HANT_HK"
    and "加入文明海斗伺服器" or "JOIN CHM SERVER"

local function chmShowJoin(visible)
    local header = visible and chmSave and not chmLoading and PreGame.GetFileHeader(chmSave)
    local ready = header and header.GameType == GameTypes.GAME_SINGLE_PLAYER
        and Modding.CanLoadSavedGame(chmSave) <= 0
    chmButton:SetHide(not ready)
    return ready
end

local function chmJoinServer()
    if not chmShowJoin(true) then return end
    chmLoading = true
    chmButton:SetDisabled(true)
    PreGame.SetInternetGame(false)
    PreGame.SetGameType(GameTypes.GAME_SINGLE_PLAYER)
    UIManager:SetUICursor(1)
    Events.PlayerChoseToLoadGame(chmSave)
    if ContextPtr:GetID() == "MultiplayerSelectScreen" then UIManager:DequeuePopup(ContextPtr) end
end
