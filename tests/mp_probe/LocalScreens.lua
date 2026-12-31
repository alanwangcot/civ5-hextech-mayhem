-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- Run whole interface scripts in a live match with stand-ins for the engine's controls.
-- `screens` and `includes` hold the scripts. launcher_live_localgame.py puts them above this.
local real = getfenv(1)
local function noop() end

local function widget()
    local click = {}
    return setmetatable({click=click, hide=false}, {__index=function(self, name)
        local f = noop
        if name == "SetHide" then f = function(_, v) self.hide = v and true or false end
        elseif name == "IsHidden" then f = function() return self.hide end
        elseif name == "SetDisabled" then f = function(_, v) self.disabled = v and true or false end
        elseif name == "SetText" then f = function(_, v) self.shown = tostring(v) end
        elseif name == "SetVoid1" then f = function(_, v) self.player = v end
        elseif name == "SetOffsetY" then f = function(_, v) self.top = v end
        elseif name == "GetSizeY" and rawget(self, "height") then f = function() return self.height end
        elseif name == "RegisterCallback" then f = function(_, event, call) click[event] = call end
        elseif name == "GetID" then f = function() return "Local" end
        elseif name:find("^Get") then f = function() return 0, 0 end end
        rawset(self, name, f)
        return f
    end})
end

local function all(make)
    return setmetatable({}, {__index=function(self, name)
        local value = make(name)
        rawset(self, name, value)
        return value
    end})
end

local function run(name, extra)
    local events = all(function()
        local calls = {}
        return setmetatable({calls=calls, Add=function(f) calls[#calls+1] = f end, Remove=noop, RemoveAll=noop, Call=noop},
                            {__call=function(_, ...) for _, f in ipairs(calls) do f(...) end end})
    end)
    local env = {
        built={}, Controls=all(widget), Events=events, LuaEvents=all(function() return {Add=noop, Call=noop} end),
        print=noop, UserInterfaceSettings=all(function() return 1 end),
        ContentManager={IsActive=function() return true end}, ContentType={GAMEPLAY=0}
    }
    env.LuaEvents = setmetatable(env.LuaEvents, {__index=function(self, key)
        local event = setmetatable({Add=noop, Call=noop}, {__call=noop})
        rawset(self, key, event)
        return event
    end})
    env.ContextPtr = setmetatable({SetInputHandler=function(_, f) env.input = f end, BuildInstanceForControl=function(_, kind, instance)
        env.built[#env.built+1] = {kind, instance}
        setmetatable(instance, {__index=function(self, key)
            local value = type(key) == "string" and widget() or nil
            rawset(self, key, value)
            return value
        end})
    end, LookUpControl=widget}, {__index=widget()})
    env.LookUpControl = function(path)
        local control = widget()
        if path:find("ChatPanel") then control.height = 170 end
        if path:find("ChatEntry") then control.GetText = function() return env.typed or "" end end
        if path:find("LeaderHeadRoot") then control.hide = true end
        return control
    end
    env.include = function(file)
        if includes[file] then setfenv(includes[file], env)() end
    end
    for key, value in pairs(extra or {}) do env[key] = value end
    setmetatable(env, {__index=real})
    env._G = env
    local result = setfenv(assert(screens[name], name), env)()
    return env, result
end

-- The debug menu and the revealed map stop short of changing this game.
local function keys(kind)
    local menu, reveal = false, false
    local held = {DebugFlag=function() return true end, CtrlKeyDown=function() return true end, ShiftKeyDown=function() return false end}
    local extra = {
        UI=setmetatable(held, {__index=UI}), UIManager={GetControl=function() return true end},
        KeyEvents={KeyUp=1}, Keys={VK_OEM_3=1, Z=2, G=3}, DefaultMessageHandler={},
        GetNumPlots=function() return 0 end, Map=setmetatable({GetNumPlots=function() return 0 end}, {__index=Map}),
        Game=setmetatable({ToggleDebugMode=function() reveal = true end}, {__index=Game})
    }
    local env, handlers = run(kind .. " InGame", extra)
    env.Controls.DebugMenu.hide = true
    if handlers then
        handlers[1]()
        handlers[2]()
    else
        extra.DefaultMessageHandler[1](1)
        extra.DefaultMessageHandler[1](2)
    end
    menu = not env.Controls.DebugMenu.hide
    return string.format('{"menu":%s,"reveal":%s}', tostring(menu), tostring(reveal))
end

local function load(kind)
    local paused = -9
    local env = run(kind .. " LoadScreen", {
        KeyEvents={KeyDown=1}, Keys={VK_ESCAPE=1, VK_RETURN=2}, Mouse={eLClick=1},
        UI=setmetatable({SetDontShowPopups=noop, IsLoadedGame=function() return true end}, {__index=UI}),
        UIManager=all(function() return noop end), PopulateUniqueBonuses=function() return {} end,
        SimpleCivIconHookup=noop, PopulateCivilizationUniques=noop,
        Game=setmetatable({SetPausePlayer=function(player) if player >= 0 then paused = player end end}, {__index=Game})
    })
    local closed = false
    env.Events.LoadScreenClose.Add(function() closed = true end)
    env.Events.SequenceGameInitComplete()
    return string.format('{"closed":%s,"paused":%d}', tostring(closed), paused)
end

-- How many of these Enter keys reach the End Turn button?
local function enter(env, chat, clock, clicks)
    local function keys(times, typed)
        local before = clicks()
        env.typed = typed
        for _, at in ipairs(times) do
            clock(at)
            env.input(1, 13)
        end
        return clicks() - before
    end
    local held = {}
    for i = 0, 60 do held[i+1] = 20.5 + i / 30 end
    local result = {keys({10})}
    clock(20)
    chat()
    result[2] = keys({20})      -- The key that sent the line
    result[3] = keys(held)      -- The same key, held for another two and a half seconds
    result[4] = keys({24})      -- A key of its own
    clock(30)
    chat()
    result[5] = keys({30, 31})  -- Pressed twice
    result[6] = keys({33}, "hi")
    clock(33)
    chat()
    result[7] = keys({33.5})    -- The panel may also see the key before the chat box does.
    return table.concat(result, ",")
end

-- What both players' rows say before the first ping and after each of two. A hidden label says nothing.
local function shown(rows, label, pings)
    local result = {}
    for _, text in ipairs({"", "ping|45|-1", "ping|1234|7"}) do
        if text ~= "" then pings(text) end
        for player = 1, 2 do
            local control = rows[player][label]
            result[#result+1] = string.format("%q", not control.hide and rawget(control, "shown") or "")
        end
    end
    return "[" .. table.concat(result, ",") .. "]"
end

-- Civ V's own list of players
local function list(kind)
    local pings, rows = {}, {}
    local env = run(kind .. " MPList", {
        CivIconHookup=noop, Mouse={eLClick=1}, Matchmaking={IsHost=function() return true end, GetHostID=function() return 0 end},
        Network={GetPingTime=function() return 5 end, IsPlayerConnected=function() return true end, IsPlayerHotJoining=function() return false end},
        Modding={OpenUserData=function() return {GetValue=noop} end}, UIManager={GetScreenSizeVal=function() return 1920, 1080 end},
        OptionsManager={GetMPScoreList=function() return true end, GetScoreList=function() return true end},
        UI=setmetatable({ProposedDealExists=function() return false end}, {__index=UI}),
        LuaEvents=all(function(name)
            return setmetatable({Add=name == "CHMPings" and function(f) pings[#pings+1] = f end or noop, Call=noop}, {__call=noop})
        end)
    })
    for _, built in ipairs(env.built) do
        if built[1] == "PlayerEntry" then rows[built[2].KickButton.player + 1] = built[2] end
    end
    -- As after any change in the game, the whole list is drawn again.
    env.Events.SerialEventGameDataDirty()
    env.Events.LocalMachineAppUpdate()
    local result = shown(rows, "Ping", function(text) for _, f in ipairs(pings) do f(text) end end)
    return string.format('{"column":%s,"pings":%s}', tostring(not rows[1].PingBox.hide), result)
end

local function ribbon(kind)
    if not screens[kind .. " ActionInfoPanel"] then return "null" end
    local seat, peace, instances = Game.GetActivePlayer(), "none", {}
    local now, clicks, chat, pings = 0, 0, noop, noop
    local rival = 1 - seat
    -- Both players have met and are at war, but only for this script.
    local teams = setmetatable({}, {__index=function(_, id)
        local team = Teams[id]
        return setmetatable({IsAtWar=function() return true end, IsHasMet=function() return true end,
                             CanChangeWarPeace=function() return true end},
            {__index=function(_, name) return function(_, ...) return team[name](team, ...) end end})
    end})
    local env = run(kind .. " ActionInfoPanel", {
        Teams=teams, Mouse={eLClick=1, eRClick=2, eMouseEnter=3, eMouseExit=4}, KeyEvents={KeyDown=1}, Keys={VK_RETURN=13},
        os=setmetatable({clock=function() return now end}, {__index=os}),
        LuaEvents=all(function(name)
            local add = name == "CHMChatEntered" and function(f) chat = f end or name == "CHMPings" and function(f) pings = f end
            return setmetatable({Add=add or noop, Call=noop}, {__call=noop})
        end),
        UIManager={GetScreenSizeVal=function() return 1920, 1080 end, DequeuePopup=noop},
        Network={HasSentNetTurnAllComplete=function() return true end, HasSentNetTurnComplete=function() return false end},
        Modding={OpenUserData=function() return {GetValue=noop, SetValue=noop} end},
        OptionsManager=setmetatable({GetAutoUnitCycle=function() return false end}, {__index=OptionsManager}),
        UI=setmetatable({
            GetScratchDeal=function() return setmetatable({}, {__index=function() return function() return false end end}) end,
            ProposedDealExists=function(from, to) return from == rival and to == seat end, HasMadeProposal=function() return -1 end,
            CtrlKeyDown=function() return true end, RebroadcastNotifications=noop, WaitingForRemotePlayers=function() return false end
        }, {__index=UI}),
        Game=setmetatable({
            DoFromUIDiploEvent=function() peace = "computer" end,
            -- The first question the button asks after a click. Stop there.
            IsProcessingMessages=function() clicks = clicks + 1 return true end
        }, {__index=Game})
    })
    local build = env.ContextPtr.BuildInstanceForControl
    env.ContextPtr.BuildInstanceForControl = function(context, name, instance, parent)
        build(context, name, instance, parent)
        if name == "LeaderButtonInstance" then instances[#instances+1] = instance end
    end
    env.Events.OpenPlayerDealScreenEvent.Add(function(player) assert(player == rival) peace = "trade" end)
    env.Events.SequenceGameInitComplete()
    local instance = assert(instances[rival + 1])
    instance.Button.click[1](rival)
    -- After End Turn the button must still take the turn back, whatever the engine's own turn signal says.
    env.Events.ActivePlayerTurnEnd()
    local scores = shown(instances, "Score", pings)
    return string.format('{"connection":%s,"offer":%s,"top":%d,"peace":"%s","locked":%s,"scores":%s,"enter":[%s]}', tostring(not instance.Connection.hide),
        tostring(not instance.Diplomacy.hide), env.Controls.CivPanelContainer.top, peace,
        tostring(rawget(env.Controls.EndTurnButton, "disabled") or false), scores,
        enter(env, chat, function(at) now = at end, function() return clicks end))
end

-- The launcher passed on one name, for the second player's civilization.
local function names(kind)
    local result = {}
    for player = 0, 1 do result[player + 1] = Players[player]:GetNickName() end
    if kind == "new" then
        run("names", {
            Locale={GetCurrentLanguage=function() return {Type="en_US"} end},
            Modding={OpenUserData=function() return {GetValue=function()
                return GameInfo.Civilizations[Players[1]:GetCivilizationType()].Type .. "\tAlan"
            end} end},
            PreGame=setmetatable({SetNickName=function(player, name) result[player + 1] = name end}, {__index=PreGame})
        })
    end
    return string.format('[%q,%q]', result[1], result[2])
end

local old = DuelRequest
function DuelRequest(text, state)
    local kind = text:match("^duel view local (%a+)$")
    if not kind then return old(text, state) end
    assert(not PreGame.IsMultiplayerGame() and Game.IsNetworkMultiPlayer())
    return string.format('{"keys":%s,"load":%s,"names":%s,"list":%s,"ribbon":%s}', keys(kind), load(kind), names(kind), list(kind), ribbon(kind))
end
