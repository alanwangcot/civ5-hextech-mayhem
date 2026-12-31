-- Copyright (c) 2026 Alan Wang
-- Preserve the stock and EUI MarcPips icons, including the disconnected state.
-- The game reports this player's seat, then one status for each seat.
local function chmConnection(control, player, offset, reported)
    local status = reported[player + 2]
    control:SetHide(status == nil)
    if not status then return end
    local zh = Locale.GetCurrentLanguage().Type:upper() == "ZH_HANT_HK"
    local label = (zh and "專用伺服器 · " or "Dedicated server · ") .. chmPlayerName(player, reported[1])
    local state
    if status == 3 then
        state = zh and "正在重新核對本機與伺服器的遊戲狀態" or "Rechecking this game against the server"
    elseif status == 2 then
        state = zh and "已加入" or "Joined"
    elseif status == 1 then
        state = zh and "正在加入" or "Joining"
    elseif status == 0 then
        state = zh and "未連線" or "Disconnected"
    else
        state = zh and "等待伺服器回應" or "Waiting for server"
    end
    control:SetTextureOffsetVal(offset, offset + (status == 2 and 0 or (status == 1 or status == 3) and 32 or 96))
    control:SetToolTipString(label .. "[NEWLINE]" .. state)
end

-- Each player's round trip to the server in milliseconds. The server sends all of them every few seconds.
local chmPings, chmPingRows = {}, {}
local function chmPingTime(player)
    if not Game.ChmProbeServerStatus() then return Network.GetPingTime(player) end
    return chmPings[player] or -1
end

-- EUI's ribbon has no column for it, so it goes in front of the score.
local function chmScore(label, player, score)
    chmPingRows[player] = function()
        local ping = chmPings[player] or -1
        label:SetText(ping < 0 and score or (ping < 1000 and ping .. "ms" or string.format("%.1fs", ping / 1000)) .. "   " .. score)
    end
    chmPingRows[player]()
end

LuaEvents.CHMPings.Add(function(text)
    local player = 0
    for ping in text:gmatch("|(%-?%d+)") do
        chmPings[player] = tonumber(ping)
        player = player + 1
    end
    for _, show in pairs(chmPingRows) do show() end
end)
