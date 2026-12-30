-- Copyright (c) 2026 Alan Wang
-- Exercise the complete locally generated front-end script. The host has no
-- retail menus, so these controls record which engine callback would run.
local eui, resolve, globals = StateName == "MainMenu", include, getfenv(1)
local function noop() end

-- With no override, the package's file is the only possible launch target.
-- The standalone tests also exercise unassigned and withdrawn seats.
local function menu(chinese, override)
    local join, controls, modes = nil, {}, {}
    local gameType, closed, show, update, internet, lobby
    local label = chinese and "加入文明海斗伺服器" or "JOIN CHM SERVER"
    local function text(self, s)
        if s == label then join = self end
    end
    local function widget()
        return {
            SetText=text, LocalizeAndSetText=text, LocalizeAndSetToolTip=noop,
            SetToBeginning=noop, Play=noop, SetOffsetY=noop,
            SetHide=function(self, v) self.hide = v end, IsHidden=function() return true end,
            GetID=function() return "Widget" end,
            SetDisabled=function(self, v) self.disabled = v end,
            RegisterCallback=function(self, _, fn) self.click = fn end,
            SetVoid1=function(self, v) if v then modes[v] = self end end
        }
    end
    setmetatable(controls, {__index=function(t, k) t[k] = widget() return t[k] end})
    local context = {
        GetID=function() return eui and "MainMenu" or "MultiplayerSelectScreen" end,
        IsHotLoad=function() return false end, SetInputHandler=noop,
        LoadNewContext=function(_, name) assert(name == "CHMRoom") end,
        SetShowHideHandler=function(_, f) show = f end,
        BuildInstanceForControl=function(_, _, instance)
            setmetatable(instance, {__index=function(t, k) t[k] = widget() return t[k] end})
        end
    }
    local event = {Add=noop, Call=noop}
    local opened, queued
    local env = {
        print=noop, pairs=pairs, string=string, table=table, type=type,
        Controls=controls, ContextPtr=context, Mouse={eLClick=1}, KeyEvents={}, Keys={},
        PreGame={
            Reset=noop, ResetSlots=noop, GameStarted=noop,
            SetGameType=function(t) gameType = t if override == nil then MenuSetType(t) end end,
            SetInternetGame=function(v) internet = v if override == nil then MenuSetInternet(v) end end,
            GetFileHeader=MenuHeader
        },
        Modding={ActivateDLC=noop, CanLoadSavedGame=MenuCanLoad,
                 GetInstalledFiraxisScenarios=function() return noop end},
        GameTypes={GAME_SINGLE_PLAYER=MenuSinglePlayer, GAME_NETWORK_MULTIPLAYER=1},
        UI={GetVersionInfo=function() return "1.0.3" end, IsTouchScreenEnabled=noop,
            CheckForCommandLineInvitation=noop, SetMultiplayerLobbyMode=function(mode) lobby = mode end},
        UIManager={SetUICursor=noop, DequeuePopup=function(_, c) assert(c == context) closed = true end,
            QueuePopup=function(_, screen)
            assert(screen == controls.LobbyScreen)
            queued = (queued or 0) + 1
        end},
        PopupPriority={}, ResetMultiplayerOptions=noop, SystemUpdateUIType={RestoreUI=7},
        Steam={SetOverlayNotificationPosition=noop},
        Network={HasReconnectCache=noop, IsConnectedToSteam=function() return true end,
                 IsDedicatedServer=noop, Reconnect=noop},
        MultiplayerLobbyMode={LOBBYMODE_STANDARD_INTERNET=20, LOBBYMODE_STANDARD_LAN=21,
                             LOBBYMODE_PITBOSS_INTERNET=22, LOBBYMODE_PITBOSS_LAN=23},
        Locale={GetCurrentLanguage=function() return {Type=chinese and "zh_Hant_HK" or "en_US"} end},
        Events={
            SystemUpdateUI={Add=function(f) update = f end},
            UserRequestClose=event, SerialEventStartGame=event, MultiplayerGameLaunched=event,
            AfterModsActivate=event, AfterModsDeactivate=event,
            PlayerChoseToLoadGame=function(file)
                assert(file == CHMJoinFile and gameType == MenuSinglePlayer and internet == false)
                assert(override == nil and not opened)
                opened = true
                MenuSelected(file)
            end
        }
    }
    for k, v in pairs(env) do globals[k] = v end
    globals.include = function(name)
        local result = resolve(name)
        if name == "CHMJoinFile" and override ~= nil then globals.CHMJoinFile = override or nil end
        if name == "MPGameDefaults" and override == false then globals.ResetMultiplayerOptions = noop end
        return result
    end
    resolve(StateName)
    if eui then update(7, "MainMenu", 2) else show(false) end
    assert(join, "The private Multiplayer menu did not load")
    if override == nil then
        if not join.hide then
            join.click()
            join.click()
            assert(opened and join.disabled and not queued and (not closed) == eui)
        end
        return
    end
    if override == "Withdrawn.Civ5Save" then
        assert(not join.hide)
        -- Only the disposable test copy in the isolated working directory.
        assert(os.remove("Withdrawn.Civ5Save"))
    end
    join.click()
    assert(join.hide and not opened)
    if override then return end
    for mode=20,23 do
        if eui then modes[mode].click(mode)
        else
            local btn = mode < 22 and controls.StandardButton or controls.PitbossButton
            btn.click()
            assert(join.hide)
            local route = mode % 2 == 0 and controls.InternetButton or controls.LANButton
            route.click()
            controls.BackButton.click()
        end
        assert(gameType == 1 and mode == lobby and internet == (mode % 2 == 0))
    end
    assert(queued == 4)
end

if rejectedFiles then
    menu(false, false)
    menu(true, "Withdrawn.Civ5Save")
    for _, file in ipairs(rejectedFiles) do
        assert(MenuHeader(file), "Expected a real Civ V save for the rejection check")
        menu(false, file)
    end
end
menu(false)
