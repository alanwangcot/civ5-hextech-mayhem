-- Copyright (c) 2026 Alan Wang
-- The save's lobby nickname can be blank. The launcher passes the website
-- names on by civilization, once before each map. Without them, count the seats.
local chmNames
local function chmPlayerName(player, seat)
    if player < 0 then return "" end  -- A notice from the server
    if not seat then return Players[player]:GetNickName() end
    local zh = Locale.GetCurrentLanguage().Type:upper() == "ZH_HANT_HK"
    -- The number after the last possible seat is the administrator's, who watches without a civilization.
    if player == 8 then return (zh and "管理員" or "Administrator") .. (seat == 8 and (zh and "（你）" or " (You)") or "") end
    if not chmNames then
        chmNames = {}
        for civ, name in (Modding.OpenUserData("CHM Room", 1).GetValue("names") or ""):gmatch("([^\t\n]+)\t([^\n]+)") do
            -- Two players with the same civilization keep their numbers.
            chmNames[civ] = chmNames[civ] == nil and name:gsub("%[", "［"):gsub("%]", "］")
        end
    end
    local name = chmNames[GameInfo.Civilizations[Players[player]:GetCivilizationType()].Type]
        or (zh and "玩家 " or "Player ") .. (player + 1)
    if player == seat then name = name .. (zh and "（你）" or " (You)") end
    return name
end
