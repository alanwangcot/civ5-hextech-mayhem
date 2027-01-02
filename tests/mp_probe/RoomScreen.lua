-- Copyright (c) 2026 Alan Wang
-- The player's launcher describes the current room through the game's own
-- user data file. The front end and a running game load this same context.
-- One text value holds a whole update, so a read never mixes two of them.
-- join_ui.py puts "local inGame" in front of each copy.
include("IconSupport")

local data = Modding.OpenUserData("CHM Room", 1)
local PERIOD, STALE = .5, 6
local elapsed, silent = PERIOD, 0
local last, shown, asked, pressed, leaving, remaking, left
local you, others, settings, chat = nil, {}, {}, {}
local seated, written, heard, newest

-- Names are plain text. Civ's inline markup must not reach a label.
local function plain(text)
    return (text:gsub("%[", "［"):gsub("%]", "］"))
end

local function split(text, mark)
    local parts = {}
    for part in (text .. mark):gmatch("(.-)" .. mark) do parts[#parts + 1] = part end
    return parts
end

local function hide()
    Controls.Panel:SetHide(true)
    Controls.Notice:SetHide(true)
    Controls.Veil:SetHide(true)
end

-- Tell the launcher what this game has actually loaded.
local function answer(token, path)
    if token == "" or token == asked then return end
    asked = token
    local reply = { token, inGame and "game" or "menu" }
    if inGame then
        local player = Players[Game.GetActivePlayer()]
        local seat = Game.ChmProbeServerStatus and Game.ChmProbeServerStatus()
        local place = "-"
        for unit in player:Units() do
            place = unit:GetX() .. "," .. unit:GetY()
            break
        end
        reply[3] = Game.GetGameTurn()
        reply[4] = seat or -1
        reply[5] = GameInfo.Civilizations[player:GetCivilizationType()].Type
        reply[6] = place
    elseif path ~= "" then
        local header = PreGame.GetFileHeader(path)
        reply[3] = header and header.GameType or -1
        reply[4] = Modding.CanLoadSavedGame(path)
    end
    data.SetValue("seen", table.concat(reply, "|"))
end

local function load(id, path)
    -- Each request loads once. The new game reads the same request again.
    if data.GetValue("loading") == id then return end
    local header = PreGame.GetFileHeader(path)
    if not header or header.GameType ~= GameTypes.GAME_SINGLE_PLAYER or Modding.CanLoadSavedGame(path) > 0 then
        data.SetValue("failed", id)
        return
    end
    data.SetValue("loading", id)
    leaving = id
    -- After a remake the finished map stays covered until the loading screen opens.
    if not remaking then hide() end
    if not inGame then
        PreGame.SetInternetGame(false)
        PreGame.SetGameType(GameTypes.GAME_SINGLE_PLAYER)
    end
    UIManager:SetUICursor(1)
    Events.PlayerChoseToLoadGame(path)
end

-- One row for each line of text. Spare rows from a longer list stay hidden.
local function fill(list, instance, stack, count, set)
    for i = 1, math.max(count, #list) do
        local row = list[i]
        if not row then
            row = {}
            ContextPtr:BuildInstanceForControl(type(instance) == "function" and instance(i) or instance, row, stack)
            list[i] = row
        end
        row.Root:SetHide(i > count)
        if i <= count then set(row, i) end
    end
    stack:CalculateSize()
    stack:ReprocessAnchoring()
end

-- A line holds the name, civilization and status, then y for you and r for ready.
local function player(row, line)
    if row.line == line then return end
    row.line = line
    local name, civ, status, flags = unpack(split(line, "\t"))
    local info = GameInfo.Civilizations[civ]
    row.Leader:SetHide(not info)
    row.Symbol:SetHide(not info)
    local text = ""
    if info then
        local link = GameInfo.Civilization_Leaders("CivilizationType = '" .. info.Type .. "'")()
        local leader = GameInfo.Leaders[link.LeaderheadType]
        IconHookup(leader.PortraitIndex, 64, leader.IconAtlas, row.Portrait)
        IconHookup(info.PortraitIndex, 64, info.IconAtlas, row.Icon)
        text = Locale.ConvertTextKey("TXT_KEY_RANDOM_LEADER_CIV", Locale.ConvertTextKey(leader.Description),
            Locale.ConvertTextKey(info.ShortDescription))
    end
    row.Name:SetText(plain(name))
    row.Civ:SetText(text)
    row.Status:SetText(plain(status))
    row.ReadyHighlight:SetHide(not (flags or ""):find("r"))
end

local function showSettings(text)
    if text == written then return end
    written = text
    local lines = split(text or "", "\n")
    if lines[1] == "" then lines = {} end
    fill(settings, function(i) return i <= 5 and "MainSetting" or "Setting" end, Controls.Settings, #lines, function(row, i)
        row.Text:SetText(plain(lines[i]))
        -- A long list of rules takes several lines.
        if i > 5 then row.Root:SetSizeY(row.Text:GetSizeY() + 2) end
    end)
    Controls.SettingsScroll:CalculateInternalSize()
end

local function showChat(text)
    if text == heard then return end
    local quiet = not heard
    heard = text
    -- The first line only says that the room has a chat.
    local lines = split(text or "", "\n")
    Controls.ChatBox:SetHide(lines[1] == "")
    -- Follow new messages only while the reader is at the end.
    local view, before = Controls.ChatScroll:GetSizeY(), Controls.Chat:GetSizeY()
    local place = before > view and Controls.ChatScroll:GetScrollValue() or 1
    fill(chat, "ChatLine", Controls.Chat, #lines - 1, function(row, i)
        local name, words = unpack(split(lines[i + 1], "\t"))
        row.Text:SetText(plain(name) .. ": " .. plain(words))
        row.Root:SetSizeY(row.Text:GetSizeY() + 3)
    end)
    local _, _, mine = unpack(split(lines[#lines], "\t"))
    if not quiet and mine == "" and lines[#lines] ~= newest then Events.AudioPlay2DSound("AS2D_IF_MP_CHAT_DING") end
    newest = lines[#lines]
    Controls.ChatScroll:CalculateInternalSize()
    local after = Controls.Chat:GetSizeY()
    Controls.ChatScroll:SetScrollValue(place > .98 and 1 or after > view and place * (before - view) / (after - view) or 0)
end

local function show(lines)
    local title, message, button = plain(lines[6]), plain(lines[7]), plain(lines[8])
    if inGame then
        Controls.Notice:SetHide(message == "")
        Controls.NoticeText:SetText(message)
        if remaking then
            Controls.Veil:SetHide(message == "")
            local _, height = UIManager:GetScreenSizeVal()
            Controls.Notice:SetOffsetVal(0, math.floor(height / 2) - 60)
        end
        return
    end
    Controls.Panel:SetHide(false)
    Controls.Title:SetText(title)
    Controls.Message:SetText(message)
    Controls.Ready:SetHide(button == "")
    Controls.ReadyText:SetText(button)
    -- Your own slot is above the others, as in Civ V.
    local own, rest = nil, {}
    for i = 9, #lines do
        local flags = split(lines[i], "\t")[4]
        if flags and flags:find("y") then own = lines[i] else rest[#rest + 1] = lines[i] end
    end
    -- An older launcher doesn't say which player this is.
    own = own or table.remove(rest, 1)
    Controls.YouFrame:SetHide(not own)
    if own then player(you, own) end
    fill(others, "PlayerRow", Controls.Others, #rest, function(row, i) player(row, rest[i]) end)
    if #rest ~= seated then
        seated = #rest
        Controls.OthersScroll:CalculateInternalSize()
    end
    showSettings(data.GetValue("settings"))
    showChat(data.GetValue("chat"))
end

local function poll()
    -- A native multiplayer save uses Civ V's own lobby. It has no assigned server
    -- seat, even if the launcher is still following a previous room.
    if inGame and Game.ChmProbeServerStatus() == nil then return end
    local text = data.GetValue("state")
    -- The launcher changes this every second. A value left by an earlier
    -- session stays still, so it never opens a room or loads a game.
    if text == last then
        silent = silent + PERIOD
        if shown and silent >= STALE then
            shown = false
            hide()
        end
        return
    end
    local first = last == nil
    last, silent = text or false, 0
    if first or type(text) ~= "string" then return end
    local lines = split(text, "\n")
    if #lines < 8 then return end
    -- This game is about to close. Only the next one may answer.
    if leaving and lines[4] == leaving then return end
    shown = true
    answer(lines[3], lines[5])
    if lines[2] == "load" then
        load(lines[4], lines[5])
    elseif lines[2] == "close" then
        hide()
    elseif lines[2] == "menu" and inGame then
        -- The match is over. The launcher repeats this until the main menu answers.
        if left then return end
        left = true
        UIManager:SetUICursor(1)
        Events.ExitToMainMenu()
    else
        show(lines)
    end
end

if not inGame then
    you = {}
    ContextPtr:BuildInstanceForControl("PlayerRow", you, Controls.You)

    Controls.Ready:RegisterCallback(Mouse.eLClick, function()
        if not last then return end
        -- A changing value lets the launcher see each separate press.
        pressed = (pressed or 0) + 1
        data.SetValue("ready", split(last, "\n")[1] .. "|" .. pressed)
    end)
    Controls.Exit:RegisterCallback(Mouse.eLClick, function() Events.UserRequestClose() end)

    -- Enter sends the line and does nothing else. The launcher takes each one
    -- out again, so every line needs a name of its own, also after a match.
    Controls.ChatEntry:RegisterCallback(function(text)
        Controls.ChatEntry:ClearString()
        if not text:find("%S") then return end
        local number = (tonumber(data.GetValue("said")) or 0) + 1
        data.SetValue("said", number)
        -- The table turns a value such as 007 into a number. The mark keeps it a text.
        data.SetValue("say" .. number, ">" .. text)
    end)

    -- The same heights as in Civ V's staging room, with a lower slot for you.
    local function fit()
        local _, height = UIManager:GetScreenSizeVal()
        local all = math.floor(height - 52 - math.max(0, height - 768) * .3)
        local middle = all - 348
        Controls.MainGrid:SetSizeY(all)
        Controls.VerticalTrim:SetSizeY(middle)
        Controls.SettingsScroll:SetSizeY(middle - 8)
        Controls.SettingsScroll:CalculateInternalSize()
        Controls.OthersScroll:SetSizeY(middle - 90)
        Controls.OthersScroll:CalculateInternalSize()
        Controls.MainGrid:ReprocessAnchoring()
    end
    Events.SystemUpdateUI.Add(function(kind)
        if kind == SystemUpdateUIType.ScreenResize then fit() end
    end)
    fit()

    -- EUI's main menu starts over on Escape. Not while its player is in a room.
    ContextPtr:SetInputHandler(function(message, key)
        return shown and message == KeyEvents.KeyDown and key == Keys.VK_ESCAPE or false
    end)
end

-- This map is finished. Its End Turn button no longer does anything.
LuaEvents.CHMRemake.Add(function() remaking = true end)

-- A vote never covers the map or takes the keyboard. Everyone keeps playing.
local voteEnds
local function answerVote(word)
    Controls.VoteYes:SetHide(true)
    Controls.VoteNo:SetHide(true)
    Game.ChmProbeSendChat(word, -1)
end
Controls.VoteYes:RegisterCallback(Mouse.eLClick, function() answerVote("/yes") end)
Controls.VoteNo:RegisterCallback(Mouse.eLClick, function() answerVote("/no") end)
Controls.Vote:SetHide(true)
LuaEvents.CHMVote.Add(function(text, seconds, asked)
    voteEnds = text and inGame and seconds
    Controls.Vote:SetHide(not voteEnds)
    if not voteEnds then return end
    local zh = Locale.GetCurrentLanguage().Type:upper() == "ZH_HANT_HK"
    Controls.VoteText:SetText(text)
    Controls.VoteLeft:SetText(math.ceil(voteEnds) .. "s")
    Controls.VoteYesText:SetText(zh and "同意" or "Yes")
    Controls.VoteNoText:SetText(zh and "反對" or "No")
    Controls.VoteYes:SetHide(not asked)
    Controls.VoteNo:SetHide(not asked)
end)

ContextPtr:SetUpdate(function(delta)
    if voteEnds then
        voteEnds = voteEnds - delta
        Controls.VoteLeft:SetText(math.max(0, math.ceil(voteEnds)) .. "s")
        -- The server ends every vote. This only covers a lost connection.
        if voteEnds < -3 then
            voteEnds = nil
            Controls.Vote:SetHide(true)
        end
    end
    elapsed = elapsed + delta
    if elapsed < PERIOD then return end
    elapsed = 0
    poll()
end)
hide()
