-- Copyright (c) 2026 Alan Wang
-- Reuse BNW's chat display. Only the server's echo adds a local entry.
local function chmChatFailed()
    Events.GameplayAlertMessage(Locale.GetCurrentLanguage().Type:upper() == "ZH_HANT_HK"
        and "訊息未送出。請確認你仍與伺服器連線。" or "Message not sent. Check your connection to the server.")
end

local function chmSendChat(text)
    local sent = Game.ChmProbeSendChat(text, g_iChatPlayer ~= -1 and g_iChatPlayer or g_iChatTeam == -2 and -2 or -1)
    if sent == nil then
        Network.SendChat(text, g_iChatTeam, g_iChatPlayer)
    elseif not sent then
        chmChatFailed()
        return false
    end
    return true
end

-- The server sends a code and its values. Each player reads it in the language of their game.
local function chmMatchNotice(text)
    local zh = Locale.GetCurrentLanguage().Type:upper() == "ZH_HANT_HK"
    local words = {}
    for word in (text .. "|"):gmatch("(.-)|") do words[#words+1] = word end
    local seat = Game.ChmProbeServerStatus()
    local function name(player)
        -- The administrator acts from the website and has no seat.
        if player == "-1" then return zh and "主辦方" or "The organizer" end
        return chmPlayerName(tonumber(player), seat)
    end
    local function side(index)
        return index == "0" and (zh and "西方" or "West") or (zh and "東方" or "East")
    end
    local function team(players)
        local names = {}
        for player in players:gmatch("%d+") do names[#names+1] = name(player) end
        return table.concat(names, zh and "、" or ", ")
    end
    local code, a, b, c, d, e, f, g = unpack(words)
    if code == "pause" then
        return zh and name(a) .. "暫停了對局。輸入 /unpause 即可繼續。" or name(a) .. " paused the match. Type /unpause to continue."
    elseif code == "unpause" then
        return zh and name(a) .. "恢復了對局。" or name(a) .. " resumed the match."
    elseif code == "away" then
        return zh and name(a) .. "已離線，時間到後由伺服器結束其回合。" or name(a) .. " is away. The server ended their turn when time ran out."
    elseif code == "sides" then
        return zh and "西方：" .. team(a) .. "。東方：" .. team(b) .. "。現在可以輸入 /ff 投降。"
            or "West: " .. team(a) .. ". East: " .. team(b) .. ". You can now type /ff to concede."
    elseif code == "hold" then
        return zh and name(a) .. "已斷線。對局最多暫停 " .. b .. " 秒等待其返回。輸入 /unpause 立即繼續。"
            or name(a) .. " disconnected. The match waits up to " .. b .. " seconds for them. Type /unpause to go on now."
    elseif code == "back" then
        return zh and name(a) .. "已返回，對局繼續。" or name(a) .. " is back. The match goes on."
    elseif code == "rescue" then
        return zh and name(a) .. "的遊戲與伺服器不一致，正在自動重新載入對局。" or name(a) .. "'s game no longer matches the server. It is loading the match again by itself."
    elseif code == "stuck" then
        return zh and name(a) .. "的遊戲多次與伺服器不一致，已停止自動載入。請通知主辦方。"
            or name(a) .. "'s game keeps differing from the server and has stopped loading the match. Please tell the organizer."
    elseif code == "regent" then
        return zh and name(a) .. "尚未返回。從下一回合起由神級電腦代為行動，直到其返回。"
            or name(a) .. " has not returned. From next turn a Deity AI plays for them until they do."
    elseif code == "returned" then
        return zh and name(a) .. "已返回，下一回合起恢復控制。" or name(a) .. " is back and plays again from next turn."
    elseif code == "kicked" then
        return zh and name(a) .. "已被投票移出，其文明由神級電腦接管。" or name(a) .. " was voted out. A Deity AI takes over their civilization."
    elseif code == "update" then
        return zh and "伺服器即將更新，對局約一分鐘後自動繼續，請不要退出遊戲。" or "The server is about to update. The match goes on by itself in about a minute. Please stay in the game."
    elseif code == "watching" then
        return zh and "管理員正在觀看這場對局。" or "The administrator is watching this match."
    elseif code == "replaced" then
        return zh and "主辦方讓神級電腦接管了" .. name(a) .. "的文明。" or "The organizer handed " .. name(a) .. "'s civilization to a Deity AI."
    elseif code == "restored" then
        return zh and "主辦方恢復了" .. name(a) .. "的席位，返回前仍由電腦代為行動。"
            or "The organizer gave " .. name(a) .. " their seat back. The AI plays on until they return."
    elseif code == "timer" then
        if a == "0" then return zh and "主辦方關閉了回合計時。" or "The organizer turned the turn timer off." end
        return a == "-1" and (zh and "主辦方開啟了自動回合計時。" or "The organizer turned on the automatic turn timer.")
            or zh and "主辦方將每回合時間設為 " .. a .. " 秒。" or "The organizer set the turn timer to " .. a .. " seconds."
    elseif code == "decided" then
        return zh and "主辦方判定" .. side(a) .. "獲勝。" or "The organizer ended the match. " .. side(a) .. " wins."
    elseif code == "stopped" then
        return zh and "主辦方結束了對局，不計勝負。" or "The organizer ended the match without a result."
    elseif code == "whom" then
        local rows = {}
        for player in a:gmatch("%d+") do rows[#rows+1] = (player + 1) .. " " .. name(player) end
        return (zh and "輸入 /kick 加名字或編號：" or "Type /kick with a name or number: ") .. table.concat(rows, zh and "、" or ", ")
    elseif code == "duel" then
        return zh and "兩人對局不能移出對手。" or "You can't vote out a player in a two-player match."
    elseif code == "vote" then
        local count = a == "draw" and side("0") .. " " .. c .. (zh and "，" or ", ") .. side("1") .. " " .. d or c .. "/" .. d
        local question = zh and (a == "ff" and side(e) .. "是否投降？" or a == "kick" and "是否移出" .. name(e) .. "？" or a == "draw" and "平局？" or "是否重開？")
            or not zh and (a == "ff" and side(e) .. ": concede?" or a == "kick" and "Vote out " .. name(e) .. "?" or a == "draw" and "Draw?" or "Remake the map?")
        LuaEvents.CHMVote(question .. (zh and "　" or "  ") .. count, tonumber(f), g == "1")
        if zh then
            return (a == "ff" and side(e) .. "投降" or a == "kick" and "移出" .. name(e) .. "的" or a == "draw" and "平局" or "重開") .. "表決：" .. count
                .. "，剩餘 " .. f .. " 秒。輸入 /yes 或 /no。"
        end
        return (a == "ff" and side(e) .. " vote to concede: " or a == "kick" and "Vote to remove " .. name(e) .. ": " or a == "draw" and "Vote for a draw: " or "Vote to remake: ")
            .. count .. ", " .. f .. " seconds left. Type /yes or /no."
    elseif code == "expired" or code == "rejected" then
        LuaEvents.CHMVote()
        if zh then return (a == "ff" and "投降" or a == "kick" and "移出" .. name(b) .. "的" or a == "draw" and "平局" or "重開") .. (code == "expired" and "表決逾時，已取消。" or "表決未通過。") end
        return "The vote to " .. (a == "ff" and "concede" or a == "kick" and "remove " .. name(b) or a == "draw" and "end in a draw" or "remake") .. (code == "expired" and " ran out of time." or " did not pass.")
    elseif code == "busy" then
        return zh and "請等目前的表決結束。" or "Wait for the current vote to finish."
    elseif code == "novote" then
        return zh and "目前沒有需要你表決的事項。" or "There is no vote for you to answer."
    elseif code == "time" then
        return zh and name(a) .. "將本回合延長了 " .. b .. " 秒，還可使用 " .. c .. " 次。"
            or name(a) .. " added " .. b .. " seconds to this turn. Uses left: " .. c .. "."
    elseif code == "notime" then
        return zh and "目前沒有正在進行的倒數。" or "No turn timer is running."
    elseif code == "nomore" then
        return zh and "你已用完本局的 " .. a .. " 次延長。" or "You have used all " .. a .. " of your extensions in this match."
    elseif code == "here" then
        return zh and "對方仍有玩家在線。" or "Someone on the other side is still here."
    elseif code == "wait" then
        return zh and "對方全員離線滿 5 分鐘後才能判勝，還需 " .. a .. " 秒。"
            or "You can claim the win once the other side has been gone for 5 minutes. Seconds left: " .. a .. "."
    elseif code == "absent" then
        return zh and side(a == "0" and "1" or "0") .. "全員離線，" .. side(a) .. "獲勝。"
            or side(a == "0" and "1" or "0") .. " has left. " .. side(a) .. " wins."
    elseif code == "who" then
        local states = zh and {computer = "電腦代打", playing = "行動中", done = "已結束回合", loading = "載入中", away = "離線"}
            or {computer = "played by AI", playing = "playing", done = "turn ended", loading = "loading", away = "offline"}
        local rows = {}
        for player, state in a:gmatch("(%d+):(%a+)") do rows[#rows+1] = name(player) .. (zh and "：" or ": ") .. (states[state] or state) end
        return table.concat(rows, zh and "；" or "; ")
    elseif code == "help" then
        return table.concat(zh and {
            "/pause、/unpause　暫停或繼續", "/remake　表決重開", "/ff　表決投降", "/draw　雙方表決平局", "/kick　表決移出玩家", "/yes、/no　回應表決", "/time　本回合延長 60 秒",
            "/who　查看每位玩家的狀態", "/claim　對方全員離線滿 5 分鐘後判勝",
        } or {
            "/pause, /unpause: stop or continue", "/remake: vote for a new map", "/ff: vote to concede", "/draw: both sides vote for a draw", "/kick: vote a player out", "/yes, /no: answer a vote",
            "/time: 60 more seconds this turn", "/who: what everyone is doing", "/claim: win after the other side has been gone for 5 minutes",
        }, "[NEWLINE]")
    elseif code == "early" then
        return zh and "所有玩家建立首都後才能投降。" or "You can concede once every player has founded a capital."
    elseif code == "late" then
        return zh and "只能在第 " .. a .. " 回合前重開。" or "A remake is only possible before turn " .. a .. "."
    elseif code == "gone" then
        return zh and name(a) .. "目前離線，沒有收到你的私訊。" or name(a) .. " is offline and did not get your private message."
    elseif code == "noside" then
        return zh and "所有玩家建立首都後才會分出兩方。" or "The sides are set once every player has founded a capital."
    elseif code == "concede" then
        return zh and side(a == "0" and "1" or "0") .. "投降，" .. side(a) .. "獲勝。"
            or side(a == "0" and "1" or "0") .. " conceded. " .. side(a) .. " wins."
    elseif code == "draw" then
        return zh and "雙方同意平局，對局結束，不計分。" or "Both sides agreed to a draw. The match is over and not scored."
    elseif code == "eliminated" then
        return zh and side(a) .. "獲勝。" or side(a) .. " wins."
    elseif code == "remake" then
        if a == "-1" then
            return zh and "主辦方要求重開。文明不變，正在準備新地圖。" or "The organizer asked for a remake. Preparing a new map with the same civilizations."
        end
        return zh and "表決通過。文明不變，正在準備新地圖。" or "The vote passed. Preparing a new map with the same civilizations."
    elseif code == "unwatched" then
        return zh and "管理員目前沒有觀看這場對局，沒有收到你的私訊。" or "The administrator is not watching right now and did not get your message."
    elseif code == "hosthelp" then
        return zh and "觀看時可以輸入 /pause、/unpause 和 /who。其他操作請使用管理面板。"
            or "While watching you can type /pause, /unpause and /who. The admin panel has everything else."
    elseif code == "unchanged" then
        LuaEvents.CHMAugmentRefused()
        return zh and "符文沒有變更。請確認該玩家是否已擁有或能夠使用它。" or "The augment was not changed. Check whether the player already has it or can have it."
    elseif code == "unknown" then
        return zh and "沒有這個指令。輸入 /help 查看全部指令。" or "Unknown command. Type /help to see them all."
    end
end

GameEvents.ChmProbeChat.Add(function(sender, text, to)
    if sender == -1 then
        chmChatFailed()
        return
    elseif sender == -2 then
        local code = text:match("^%a+")
        if code == "ping" then
            LuaEvents.CHMPings(text)
            return
        end
        if code == "remake" then LuaEvents.CHMRemake() end
        if code == "remake" or code == "concede" or code == "draw" or code == "kicked" or code == "decided" or code == "stopped" then LuaEvents.CHMVote() end
        local notice = chmMatchNotice(text)
        if not notice then return end
        -- These two answer a line the player has just typed in the chat log.
        if code ~= "help" and code ~= "who" and code ~= "whom" then Events.GameplayAlertMessage(notice) end
        -- Keep it in the chat log too, for a player who missed the alert.
        OnChat(-2, -1, notice, -1)
        return
    end
    -- A player's words are plain text, including Civ's inline markup.
    text = text:gsub("%[", "［"):gsub("%]", "］")
    if to >= 0 and to == Game.ChmProbeServerStatus() then to = g_iLocalPlayer end
    OnChat(sender, to, text, to >= 0 and ChatTargetTypes.CHATTARGET_PLAYER or to == -2 and ChatTargetTypes.CHATTARGET_TEAM or -1)
end)
