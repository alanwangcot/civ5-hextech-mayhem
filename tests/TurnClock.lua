-- Copyright (c) 2026 Alan Wang
-- Run the packaged timer panel, chat notices, names and connection marks with stand-in controls:
--   lua tests/TurnClock.lua PACKAGE/UI/MPTurnPanel.lua tests/mp_probe
local panel, folder = arg[1], arg[2]
unpack = unpack or table.unpack
local language, update, showHide = "en_US", nil, nil
local clock = {}
local function control()
    local c = {hide = false}
    return setmetatable(c, {__index = function(_, name)
        if name == "SetHide" then return function(_, v) c.hide = v end end
        if name == "IsHidden" then return function() return c.hide end end
        if name == "SetText" then return function(_, v) c.text = v end end
        if name == "SetPercents" then return function(_, v) c.percent = v end end
        if name:match("^GetSize") then return function() return 10 end end
        return function() end
    end})
end
local env = setmetatable({
    Controls = setmetatable({}, {__index = function(t, k) t[k] = control() return t[k] end}),
    ContextPtr = {SetUpdate = function(_, f) update = f end, SetShowHideHandler = function(_, f) showHide = f end,
                  BuildInstanceForControl = function(_, _, t) setmetatable(t, {__index = function(s, k) s[k] = control() return s[k] end}) end},
    Events = setmetatable({}, {__index = function(t, k) t[k] = {Add = function() end} return t[k] end}),
    UIManager = {GetScreenSizeVal = function() return 1920, 1080 end},
    PreGame = {IsMultiplayerGame = function() return true end},
    Mouse = {eLClick = 1}, GameOptionTypes = {}, GameDefines = {MAX_MAJOR_CIVS = 0, BARBARIAN_PLAYER = 63},
    Players = {[63] = {IsAlive = function() return false end}}, Teams = {},
    Locale = {GetCurrentLanguage = function() return {Type = language} end},
    Game = {IsOption = function() return false end, GetActivePlayer = function() return 0 end,
            ChmProbeTurnClock = function() return unpack(clock, 1, 3) end},
    include = function() end, getEndTurnTimerLength = function() return 0 end,
}, {__index = _G})
local function load_file(path, prefix, suffix)
    local f = assert(io.open(path, "rb")) local text = (prefix or "") .. f:read("*a") .. (suffix or "") f:close()
    if setfenv then return setfenv(assert(loadstring(text, path)), env) end
    return assert(load(text, path, "t", env))
end
local onLoad, onMove, seat
env.Events.LoadScreenClose.Add = function(f) onLoad = f end
env.GameEvents = {UnitSetXY = {Add = function(f) onMove = f end}}
env.Game.ChmProbeServerStatus = function() return seat end
load_file(panel)()

-- GetPlayer returns nil for the administrator's observer slot.
env.Players[0] = {IsHuman = function() return false end}
env.OnRemotePlayerTurnEnd()

local root, label, meter = env.Controls.TurnTimeRoot, env.Controls.TimerCountDown, env.Controls.EndTurnTimeMeter_TurnEnded
showHide(false)
assert(root.hide, "An ordinary game without a timer shows none")
update(1)
assert(root.hide)
clock = {false}  -- The first turn has no limit.
update(1)
assert(root.hide)
clock = {false, 43000, 60000}
update(1)
assert(not root.hide and label.text == "43s", label.text)
assert(math.abs(meter.percent - 17 / 60) < 1e-6, meter.percent)
clock = {false, 75000, 90000}
update(1)
assert(label.text == "1m 15s", label.text)
clock = {false, 0, 90000}
update(1)
assert(label.text == "0s" and meter.percent == 1, label.text)
showHide(false)
assert(not root.hide, "Returning from a city keeps the timer")
clock = {true, 43000, 60000}
update(1)
assert(label.text == "Paused")
language = "ZH_Hant_HK"
update(1)
assert(label.text == "已暫停")
clock = {true}  -- Paused on the first turn
update(1)
assert(not root.hide and label.text == "已暫停")
clock = {false}
update(1)
assert(root.hide)

-- The first turn can be untimed. Two steps in a frame need one flag refresh
-- at the final plot, without waiting for the next clock tick or End Turn.
seat = 0
onLoad()
assert(not onMove)
seat = 8
onLoad()
local positioned, finished = 0, 0
env.Players[1] = {GetUnitByID = function(_, id)
    if id == 7 then return {GetX = function() return 5 end, GetY = function() return 6 end,
        GetPlot = function() return {} end, IsDelayedDeath = function() return false end} end
end}
env.GridToWorld = function(x, y) return x*10, y*10, 12 end
env.Events.LocalMachineUnitPositionChanged = function(owner, id, pos)
    assert(owner == 1 and id == 7 and pos.x == 50 and pos.y == 60 and pos.z == 12)
    positioned = positioned + 1
end
env.Events.UnitMoveQueueChanged = function(owner, id, moving)
    assert(owner == 1 and id == 7 and moving == false and positioned == 1)
    finished = finished + 1
end
onMove(1, 7, 4, 6)
onMove(1, 7, 5, 6)
onMove(1, 8, 3, 4)
onMove(1, 8, -1, -1)
assert(positioned == 0)
update(.01)
assert(positioned == 1 and finished == 1)
update(.01)
assert(positioned == 1 and finished == 1)

-- Every notice the server can send has words in both languages.
local received, spoken, alert
env.GameEvents = {ChmProbeChat = {Add = function(f) received = f end}}
env.Events = {GameplayAlertMessage = function(text) alert = text end}
env.OnChat = function(from, _, text) spoken = {from, text} end
local covered = 0
local vote
env.LuaEvents = {CHMRemake = function() covered = covered + 1 end, CHMVote = function(...) vote = {...} end, CHMPings = {Add = function() end}}
local reported = {1}
env.Game.ChmProbeServerStatus = function() return unpack(reported) end
local passed  -- The website's names, by civilization
env.Modding = {OpenUserData = function(name, version)
    assert(name == "CHM Room" and version == 1)
    return {GetValue = function(key) assert(key == "names") return passed end}
end}
env.GameInfo = {Civilizations = {}}
for player = 0, 7 do
    env.GameInfo.Civilizations[player] = {Type = "CIVILIZATION_" .. player}
    env.Players[player] = {GetCivilizationType = function() return player end}
end
load_file(folder .. "/ServerName.lua", nil)
local function read(name)
    local f = assert(io.open(folder .. "/" .. name, "rb")) local text = f:read("*a") f:close()
    return text .. "\n"
end
local names = read("ServerName.lua")
load_file(folder .. "/ServerChat.lua", names)()
for _, notice in ipairs({"pause|0", "unpause|1", "away|0", "sides|1|0", "vote|ff|0|1|2|0|30|1", "vote|remake|0|1|2|-1|30|0",
                         "vote|draw|0|1/2|0/1|-1|30|1", "expired|draw|-1", "rejected|draw|-1", "draw", "early", "late|15", "concede|1", "eliminated|0", "remake", "unknown",
                         "hold|1|120", "back|1", "regent|1", "returned|1", "kicked|1", "whom|0,2", "duel", "vote|kick|0|1|2|3|30|1", "expired|kick|3", "expired|remake|-1", "expired|ff|0", "rejected|remake|-1",
                         "busy", "novote", "time|1|60|2", "notime", "nomore|3", "here", "wait|61", "absent|0", "pause|-1", "unpause|-1", "timer|0", "timer|-1", "timer|90", "replaced|1",
                         "restored|1", "remake|-1", "decided|1", "stopped"}) do
    local seen = {}
    for _, name in ipairs({"en_US", "ZH_Hant_HK"}) do
        language, alert, spoken = name, nil, nil
        received(-2, notice)
        assert(spoken[1] == -2 and (notice:find("^whom") or spoken[2] == alert), notice)
        seen[name] = spoken[2]
    end
    assert(seen.en_US ~= seen.ZH_Hant_HK and not seen.en_US:find("[\128-\255]"), notice)
    if os.getenv("SHOW") then print(seen.en_US, seen.ZH_Hant_HK) end
end
-- The vote panel opens with its time and closes with the vote, whatever ends it.
received(-2, "vote|remake|0|1|2|-1|30|1")
assert(vote[1] == "是否重開？　1/2" and vote[2] == 30 and vote[3] == true, vote[1])
received(-2, "vote|ff|0|1|2|1|12|0")
assert(vote[1] == "東方是否投降？　1/2" and vote[2] == 12 and vote[3] == false, vote[1])
received(-2, "vote|draw|0|1/2|0/1|-1|30|1")
assert(vote[1] == "平局？　西方 1/2，東方 0/1" and vote[3] == true, vote[1])
for _, done in ipairs({"expired|ff|1", "rejected|remake|-1", "concede|1", "kicked|1", "decided|0", "stopped", "draw"}) do
    vote = nil
    received(-2, done)
    assert(vote and #vote == 0, done)
end
-- Answers to a typed line stay in the chat log.
alert = nil
received(-2, "help")
assert(not alert and spoken[2]:find("/claim", 1, true))
received(-2, "who|0:playing,1:done,2:away,3:loading")
assert(not alert and spoken[2]:find("離線", 1, true) and spoken[2]:find("載入中", 1, true), spoken[2])
-- Only a remake covers the finished map, by vote or by the organizer, once for each language above.
assert(covered == 4, covered)
language = "en_US"
received(-2, "concede|1")
assert(alert == "West conceded. East wins.", alert)
received(0, "[ICON_GOLD] hi", -1)
assert(spoken[1] == 0 and spoken[2] == "［ICON_GOLD］ hi")

-- A website match names each player. Two players with one civilization, and
-- matches without a website room, use the seat number instead.
passed = "CIVILIZATION_6\tBea\nCIVILIZATION_2\tCai [ICON]\nCIVILIZATION_3\tDan\nCIVILIZATION_3\tEve\nCIVILIZATION_3\tFay"
load_file(folder .. "/ServerChat.lua", names)()
received(-2, "sides|6,2|3,1")
assert(alert == "West: Bea, Cai ［ICON］. East: Player 4, Player 2 (You). You can now type /ff to concede.", alert)
received(-2, "away|6")
assert(alert:find("^Bea is away"), alert)

-- Every seat has its own mark, and players outside the match have none.
local connection = load_file(folder .. "/ServerStatus.lua", names, "\nreturn chmConnection")()
reported = {6, 2, 1, 0, 2, 2, 2, 3, -1}
for player = 0, 9 do
    local icon = {SetHide = function(self, v) self.hide = v end, SetToolTipString = function(self, v) self.tip = v end,
                  SetTextureOffsetVal = function(self, x, y) self.mark = y - x end}
    connection(icon, player, 4, reported)
    assert(icon.hide == (player > 7), player)
    if player < 8 then
        assert(icon.mark == ({[-1] = 96, [0] = 96, 32, 0, 32})[reported[player + 2]], player)
        assert(icon.tip:find(player == 6 and "Bea (You)" or player == 2 and "Cai" or "Player " .. player + 1, 1, true), icon.tip)
    end
end
print("Turn clock, match notices, names and connection marks passed")
