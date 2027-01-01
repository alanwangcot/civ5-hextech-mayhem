# Copyright (c) 2026 Alan Wang
"""Stage a local, per-game CHM menu in build/mp-probe. Never install or zip it."""
import argparse
from copy import deepcopy
import json
import re
from pathlib import Path
import runpy
import shutil
import tempfile
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
# The extracted kit keeps its installer and Player payload together.
KIT = HERE / "Player"
ROOT = HERE if KIT.is_dir() else HERE.parents[1]
package = runpy.run_path(str(ROOT / "tools/package.py"))


def replace(script, anchor, value):
    if script.count(anchor) != 1:
        raise ValueError(f"Unsupported menu layout near {anchor!r}")
    return script.replace(anchor, value)


def stock_menu(game, front):
    folder = game / "Assets/UI/FrontEnd/Multiplayer"
    xml = ET.parse(folder / "MultiplayerSelect.xml")
    stack = xml.find(".//Stack[@ID='MainStack']")
    button = deepcopy(stack.find("GridButton[@ID='HotSeatButton']"))
    button.attrib.update(ID="ChmJoinButton", Hidden="1")
    del button.attrib["ToolTip"], button.attrib["String"]
    stack.insert(0, button)
    xml.write(front / "MultiplayerSelect.xml", encoding="utf-8", xml_declaration=True)

    script = (folder / "MultiplayerSelect.lua").read_text(encoding="utf-8-sig")
    # Keep the mod browser and the LAN/Internet submenus unchanged.
    anchor = "function ToggleNetworkModeDisplay(showNetworkMode)"
    script = replace(script, anchor, """chmButton = Controls.ChmJoinButton
chmButton:SetText(chmLabel)
chmButton:RegisterCallback(Mouse.eLClick, chmJoinServer)
""" + anchor + "\n    chmShowJoin(not showNetworkMode and not bIsModding)")
    anchor = "ContextPtr:SetShowHideHandler( ShowHideHandler );"
    return replace(script, anchor, """ContextPtr:SetShowHideHandler(function(hide)
    ShowHideHandler(hide)
    chmShowJoin(not hide and not displayNetworkModes and not bIsModding)
end)""")


def eui_menu(eui):
    # EUI builds the Multiplayer list inside MainMenu instead of opening
    # MultiplayerSelect. Use its own button instance and existing stack.
    script = (eui / "FrontEnd/MainMenu.lua").read_text(encoding="utf-8-sig")
    start = script.index("-- Multi Player")
    end = script.index("-- Other", start)
    menu = script[start:end]
    anchor = "ReconnectButton.Button:SetDisabled( not Network.HasReconnectCache() )"
    menu = replace(menu, anchor, anchor + "\n            chmBack:SetOffsetY(chmShowJoin(true) and 0 or 45)")
    anchor = 'BuildEntry( "TXT_KEY_MODDING_MENU_BACK", SelectMenu, 0 ).Button:SetOffsetY(45)'
    menu = replace(menu, anchor, """chmButton = BuildEntry("", chmJoinServer).Button
        chmButton:SetText(chmLabel)
        chmBack = BuildEntry( "TXT_KEY_MODDING_MENU_BACK", SelectMenu, 0 ).Button""")
    return script[:start] + "local chmBack\n        " + menu + script[end:]


def citizen_controls(script, eui):
    # Intercept only deliberate choices. Opening a city or hovering a banner
    # still follows its normal refresh path. EUI's second reallocation call
    # is unnecessary after the SDK's focus and growth setters.
    city = b"city" if eui else b"pCity"
    buttons = [(b"Network.SendSetCityAIFocus(", b"0, focus"),
               (b"Network.SendSetCityAvoidGrowth(", b"1, " + city + b":IsForcedAvoidGrowth() and 0 or 1")]
    task = b"Network.SendDoTask(" + (b" " if eui else b"") + city + b":GetID(), TaskTypes.TASK_CHANGE_WORKING_PLOT, "
    for index in ([b"plotIndex"] if eui else [b"iPlotIndex", b"0"]):
        # EUI reallocates the citizens of a city that gets a tile from another one.
        buttons.append((task + index + b",", (b"outside and 10 or 2, " if eui else b"2, ") + index))
    for send, args in buttons:
        guard = b"if Game.ChmProbeSubmitCitizen(" + city + b", " + args + b") then return end"
        script = replace(script, send, guard + b"\n\t\t" + send)
    auto = b"Game.SelectedCitiesGameNetMessage(GameMessageTypes.GAMEMESSAGE_DO_TASK, TaskTypes.TASK_NO_AUTO_ASSIGN_SPECIALISTS, -1, -1, "
    if eui:
        at = b"local city = buildingID and slotID and GetSelectedModifiableCity()"
        script = replace(script, at, at + b"""
        if city and Game.ChmProbeServerStatus() ~= nil then
            local slots = g_citySpecialists[buildingID]
            if slots then Game.ChmProbeSubmitCitizen(city, slots[slotID] and 7 or 6, buildingID, true) end
            return
        end""")
        at = b"return " + auto + b"not GetHeadSelectedCity()"
        script = replace(script, at, b"local c = GetHeadSelectedCity()\n"
                         b"if c and Game.ChmProbeSubmitCitizen(c, 5, c:IsNoAutoAssignSpecialists() and 0 or 1) then return end\n" + at)
        at = b"Network.SendSellBuilding( cityID, buildingID )"
        script = replace(script, at, b"""if Game.ChmProbeServerStatus() ~= nil then
                    local city = GetSelectedModifiableCity()
                    if city:GetID() == cityID then Game.ChmProbeSubmitCitizen(city, 8, buildingID, true) end
                    return Controls.YesButton:SetVoids( -1, -1 )
                end
                """ + at)
    else:
        for method, kind in ((b"Add", b"6"), (b"Remove", b"7")):
            at = b"function " + method + b"Specialist(iBuilding, slot)"
            script = replace(script, at, at + b"\n\tif Game.ChmProbeSubmitCitizen(UI.GetHeadSelectedCity(), "
                             + kind + b", iBuilding) then return end")
        at = b"\n\t" + auto + b"bValue);"
        script = replace(script, at, b"\n\tif Game.ChmProbeSubmitCitizen(UI.GetHeadSelectedCity(), 5, bValue and 1 or 0) then return end" + at)
        at = b"local g_iBuildingToSell = -1;"
        script = replace(script, at, at + b"\nlocal chmSaleCity")
        at = b"g_iBuildingToSell = iBuildingID;"
        script = replace(script, at, at + b"\n\tchmSaleCity = UI.GetHeadSelectedCity():GetID()")
        at = b"Network.SendSellBuilding(pCity:GetID(), g_iBuildingToSell);"
        script = replace(script, at, b"if Game.ChmProbeServerStatus() ~= nil then "
                         b"if pCity and pCity:GetID() == chmSaleCity then Game.ChmProbeSubmitCitizen(pCity, 8, g_iBuildingToSell) end "
                         b"else " + at + b" end")
    return script


def production_control(script, eui):
    # A busy order returns false. Keep the current picker and selected city
    # instead of advancing the UI before the player can repeat the click.
    send = (b"Game.CityPushOrder( city, orderID, itemID, UI.AltKeyDown(), UI.ShiftKeyDown(), not UI.CtrlKeyDown() )"
            if eui else b"Game.CityPushOrder(city, eOrder, iData, false, not g_append, true)")
    return replace(script, send, b"if " + send + b" == false then return end")


def queue_controls(game, eui):
    ui = eui or game / "Assets/DLC/Expansion2/UI/InGame"
    script = citizen_controls((ui / "CityView/CityView.lua").read_bytes(), eui)
    # Both skins use the active city's tile button. Wait for the award
    # before refreshing. EUI's city then chooses its tiles again.
    city = b"city" if eui else b"pHeadSelectedCity"
    send = b"\t\tNetwork.SendCityBuyPlot("
    script = replace(script, send, b"\t\tif Game.ChmProbeSubmitPlot(" + city + b", plotX, plotY" + (b", true" if eui else b"") +
                     b") then\n\t\t\tEvents.AudioPlay2DSound(\"AS2D_INTERFACE_BUY_TILE\")\n\t\t\treturn true\n\t\tend\n" + send)
    if not eui:
        script = replace(script, b"Mouse.eLCLick, BuyPlotAnchorButtonClicked",
                         b"Mouse.eLClick, BuyPlotAnchorButtonClicked")
    if eui:
        script = production_control(script, eui)
        # EUI posts its own notification before a server can accept a pop.
        # Hold it and let the SDK notify after removal. Capture both ends of
        # a drag once, before EUI expands it into several adjacent swaps.
        pop = b"Game.SelectedCitiesGameNetMessage( GameMessageTypes.GAMEMESSAGE_POP_ORDER, queuedItemNumber )"
        script = replace(script, pop, b"if Game.ChmProbeSubmitQueue(city, queuedItemNumber) then return end\n\t\t\t" + pop)
        idle = b"\t\tfor _=1, slotID<=0 and city:GetSpecialistCount( GameDefines.DEFAULT_SPECIALIST ) or 1 do"
        script = replace(script, idle, b"\t\tlocal chmIdle = slotID<=0 and city:GetSpecialistCount( GameDefines.DEFAULT_SPECIALIST ) or 1\n"
                         b"\t\tif Game.ChmProbeSubmitCityTask(city:GetID(), TaskTypes.TASK_REMOVE_SLACKER, chmIdle) then return end\n" + idle)
        auto = b"\tGame.SelectedCitiesGameNetMessage( GameMessageTypes.GAMEMESSAGE_DO_TASK, TaskTypes.TASK_SET_AUTOMATED_PRODUCTION,"
        script = replace(script, auto, b"\tlocal chmCity = UI.GetHeadSelectedCity()\n\tif chmCity and Game.ChmProbeSubmitCityTask("
                         b"chmCity:GetID(), TaskTypes.TASK_SET_AUTOMATED_PRODUCTION, isChecked and 1 or 0) then return end\n" + auto)
        sort = b"if a>b then a, b = b, a end"
        return replace(script, sort, sort + b"""
        local city = GetSelectedModifiableCity()
        if city and Game.ChmProbeSubmitQueue(city, a, b) then
            g_queuedItemNumber = queuedItemNumber
            return
        end""")
    for task, item in ((b"TASK_REMOVE_SLACKER, 0", b", 1"), (b"TASK_UNRAZE, -1", b"")):
        send = b"Network.SendDoTask(pCity:GetID(), TaskTypes." + task + b","
        script = replace(script, send, b"if Game.ChmProbeSubmitCityTask(pCity:GetID(), TaskTypes." + task.split(b",")[0] +
                         item + b") then return end\n\t\t" + send)
    for operation, args in ((b"POP", b"num"), (b"SWAP", b"num, num + 1")):
        send = b"Game.SelectedCitiesGameNetMessage(GameMessageTypes.GAMEMESSAGE_" + operation + b"_ORDER, num);"
        script = replace(script, send, b"local city = UI.GetHeadSelectedCity()\n\tif city and "
                         b"Game.ChmProbeSubmitQueue(city, " + args + b") then return end\n\t" + send)
    return script


def room_screen(game, eui, front, ui):
    # The menu and a running game share one screen. Separate names keep the
    # game from loading the other copy.
    source, layout = (HERE / "RoomScreen.lua").read_bytes(), ET.parse(HERE / "RoomScreen.xml")
    for folder, name, playing in ((front, "CHMRoom", b"false"), (ui, "CHMGameRoom", b"true")):
        if playing == b"true":
            # Only the menu shows the room. Its chat box must not keep a running game's keys.
            root, panel = layout.getroot(), layout.find("Box[@ID='Panel']")
            for part in root.findall("Instance"):
                root.remove(part)
            for part in list(panel):
                panel.remove(part)
        (folder / f"{name}.lua").write_bytes(b"local inGame = " + playing + b"\n" + source)
        layout.write(folder / f"{name}.xml", encoding="utf-8", xml_declaration=True)
    menu = front / "MainMenu.lua"
    script = (menu if eui else game / "Assets/UI/FrontEnd/MainMenu.lua").read_bytes().removeprefix(b"\xef\xbb\xbf")
    menu.write_bytes(script + b'\nContextPtr:LoadNewContext("CHMRoom")\n')
    # The city screen hides the world view, so attach to the screen above it.
    with (ui / "DiploCorner.lua").open("ab") as corner:
        corner.write(b'\n;(ContextPtr:LookUpControl("/InGame") or ContextPtr):LoadNewContext("CHMGameRoom")\n')


def observer_panel(game, dest):
    # Loaded in every game, but it opens nothing unless this copy only watches.
    observer = runpy.run_path(str(ROOT / "tools/package_observer.py"))
    source = game / "Assets/UI/InGame/GenericWorldAnchor.xml"
    mount = b'<LuaContext FileName="Assets/DLC/HextechMayhem/UI/CHMObserverMount" ID="CHMObserverMount"/>\n</Context>'
    (dest / source.name).write_bytes(replace(source.read_bytes(), b"</Context>", mount))
    for name in observer["UI_FILES"]:
        shutil.copyfile(ROOT / "ui" / name, dest / name)


def bind(dest, save):
    # Only the helper's private local filename is available to the menu.
    path = "nil"
    if save is not None:
        if save.name != "Match.Civ5Save":
            raise ValueError("Use the network helper's Match.Civ5Save")
        path = json.dumps(str(save.resolve(strict=True)), ensure_ascii=False)
    (dest / "FrontEnd/CHMJoinFile.lua").write_bytes(f"CHMJoinFile = {path}\n".encode("utf-8"))


def peace_inputs(game, eui, dest):
    # Both PvP trade screens already prepare the items and display offers
    # from the SDK's proposed-deal list. Only change their submitters.
    folder = eui / "LeaderHead" if eui else game / "Assets/DLC/Expansion2/UI/InGame/WorldView"
    script = (folder / "TradeLogic.lua").read_bytes()
    if not eui:
        # Stock displays Game.GetPeaceDuration() but inserts a fixed duration.
        script = script.replace(b"GameDefines.PEACE_TREATY_LENGTH", b"g_iPeaceDuration")
    for action, call in enumerate((b"UI.DoProposeDeal()", b"UI.DoFinalizePlayerDeal( g_iThem, g_iUs, true )",
                                   b"UI.DoFinalizePlayerDeal( g_iThem, g_iUs, false )",
                                   b"UI.DoFinalizePlayerDeal( g_iUs, g_iThem, false )")):
        if script.count(call) != (2 if action == 0 or (eui and action == 3) else 1):
            raise ValueError(f"Unsupported PvP trade callback near {call!r}")
        submit = (b"do local sent = Game.ChmProbeSubmitDeal(g_iUs, g_iThem, %d, g_Deal)\n"
                  b"if sent == nil then " + call + b" elseif not sent then return end end") % action
        # The second DoProposeDeal is used for AI diplomacy.
        script = script.replace(call, submit, 1 if action == 0 else -1)
    # Both skins register this function after they load the file.
    (dest / "TradeLogic.lua").write_bytes(script + b"""
local chmOpenTrade = OnOpenPlayerDealScreen
function OnOpenPlayerDealScreen(player)
    chmOpenTrade(player)
    if not ContextPtr:IsHidden() then LuaEvents.CHMTradeOpened(player, ContextPtr) end
end
""")


def denounce_button(ui):
    # The city screen hides the world view, so attach to the screen above it.
    (ui / "CHMDenounce.lua").write_bytes((HERE / "ServerName.lua").read_bytes() + (HERE / "Denounce.lua").read_bytes())
    shutil.copyfile(HERE / "Denounce.xml", ui / "CHMDenounce.xml")
    with (ui / "DiploCorner.lua").open("ab") as corner:
        corner.write(b'\n;(ContextPtr:LookUpControl("/InGame") or ContextPtr):LoadNewContext("CHMDenounce")\n')


def war_inputs(game, eui, dest):
    # In BNW both skins share this confirmation. The game keeps the move or
    # shot that opened it and sends it once the server has declared the war.
    ingame = game / "Assets/DLC/Expansion2/UI/InGame"
    source = (ingame / "Popups/DeclareWarPopup.lua").read_bytes()
    marker = b"PopupLayouts[ButtonPopupTypes.BUTTONPOPUP_DECLAREWARMOVE] = function"
    before, layout, actions = source.partition(marker)
    send = b"Network.SendChangeWar(eRivalTeam, true);"
    if actions.count(send) != 2:
        raise ValueError("Unsupported war confirmation")
    submit = b"if Game.ChmProbeSubmitWar(eRivalTeam, true, %s, iX, iY) then return end\n\t\t" + send
    for mission in (b"plot and MissionTypes.MISSION_MOVE_TO", b"MissionTypes.MISSION_RANGE_ATTACK"):
        head, _, actions = actions.partition(send)
        layout += head + submit % mission
    (dest / "DeclareWarPopup.lua").write_bytes(before + layout + actions)
    if not eui:
        # Stock has a separate human-opponent confirmation. EUI opens the BNW popup.
        script = (ingame / "DiploList.lua").read_bytes()
        send = b"Network.SendChangeWar( g_WarTarget, true);"
        script = replace(script, send, b"if not Game.ChmProbeSubmitWar(g_WarTarget) then " + send + b" end")
        # The list hides its war button for a computer player, whose leader screen stays closed here.
        human = b"if( pOtherPlayer:IsHuman() ) then"
        (dest / "DiploList.lua").write_bytes(replace(
            script, human, b"if pOtherPlayer:IsHuman() or Game.ChmProbeServerStatus() then"))


def server_status(game, eui, dest):
    # The shared MPList and EUI's separate ribbon both have a host-only kick action.
    source = (HERE / "ServerName.lua").read_bytes() + (HERE / "ServerStatus.lua").read_bytes() + b"\n"
    read = b"local chmReported = {Game.ChmProbeServerStatus()}\n    local chmSeat = chmReported[1]"
    script = (game / "Assets/UI/InGame/WorldView/MPList.lua").read_bytes().removeprefix(b"\xef\xbb\xbf")
    anchor = b"function UpdatePlayerData( pPlayer, controlTable )"
    script = replace(script, anchor, anchor + b"\n    " + read)
    script = replace(script, b"if(Matchmaking.IsHost()) then", b"if not chmSeat and Matchmaking.IsHost() then")
    script = replace(script, b"controlTable.HostBox:SetHide(false)", b"controlTable.HostBox:SetHide(chmSeat ~= nil)")
    script = replace(script, b"controlTable.Name:SetText(pPlayer:GetNickName())",
                     b"controlTable.Name:SetText(chmPlayerName(pPlayer:GetID(), chmSeat))")
    script = replace(script, b"if(IsActiveHuman(pPlayer)) then", b"""if chmSeat then
        chmConnection(controlTable.ConnectionStatus, pPlayer:GetID(), 0, chmReported)
    elseif IsActiveHuman(pPlayer) then""")
    script = replace(script, b"controlTable.HostIcon:SetHide( not (", b"controlTable.HostIcon:SetHide(chmSeat ~= nil or not (")
    script = replace(script, b"local allowKick = Matchmaking", b"local allowKick = not chmSeat and Matchmaking")
    # Civ V has a ping column but only fills it on Steam. The server measures everyone, this player too.
    script = replace(script, b"local g_bShowPings = false;", b"local g_bShowPings = Game.ChmProbeServerStatus() ~= nil;")
    script = replace(script, b"local iPingTime = Network.GetPingTime( playerID );", b"local iPingTime = chmPingTime( playerID );")
    script = replace(script, b"controlTable.Ping:SetHide( not bIsHuman or bIsLocalPlayer );",
                     b"controlTable.Ping:SetHide( not bIsHuman or bIsLocalPlayer and not chmSeat );")
    script += b"""
LuaEvents.CHMPings.Add(function()
    for player, row in pairs(g_PlayerEntries) do
        row.Ping:SetHide(false)
        UpdatePingTimeLabel(row.Ping, player)
    end
end)
"""
    for click in (b"function MPListEntryClick()", b"function OnKickPlayer( selectionIndex )"):
        script = replace(script, click, click + b"\n    if Game.ChmProbeServerStatus() then return end")
    (dest / "MPList.lua").write_bytes(source + script)

    # The server's journal holds End Turn, so a second click asks it for the turn back.
    def end_turn(script):
        script = replace(script, b"if Network.SendTurnUnready() then",
                         b"if not Game.ChmProbeReopenTurn() and Network.SendTurnUnready() then")
        ended = b"Network.HasSentNetTurnComplete()"
        # A match is loaded as a local game, so these scripts don't take it for a multiplayer
        # one. The button would never show that it waits, and a second click would do nothing.
        multiplayer = b"g_isNetworkMultiPlayer" if eui else b"PreGame.IsMultiplayerGame()"
        script, count = re.subn(b"(?:" + re.escape(multiplayer) + b" and )?" + re.escape(ended) +
                                b"(?: and " + re.escape(multiplayer) + b")?", b"chmTurnEnded()", script)
        if count != (3 if eui else 4):
            raise ValueError("Unsupported End Turn button")
        return b"""local function chmTurnEnded()
    local ended = Game.ChmProbeTurnEnded()
    if ended == nil then return PreGame.IsMultiplayerGame() and Network.HasSentNetTurnComplete() end
    return ended
end
""" + script

    if not eui:
        script = (game / "Assets/DLC/Expansion2/UI/InGame/WorldView/ActionInfoPanel.lua").read_bytes().removeprefix(b"\xef\xbb\xbf")
        (dest / "ActionInfoPanel.lua").write_bytes(end_turn(script))
    if eui:
        script = (eui / "ActionInfoPanel/ActionInfoPanel.lua").read_bytes().removeprefix(b"\xef\xbb\xbf")
        script = end_turn(script)
        # Without this the ribbon hides the connection and trade offer icons and starts under the open chat box.
        script = replace(script, b"\nlocal g_isNetworkMultiPlayer = PreGame.IsMultiplayerGame()",
                         b"\nlocal g_isNetworkMultiPlayer = Game.IsNetworkMultiPlayer()")
        # The engine's own turn signals don't count in a match, so they must not lock End Turn.
        script = replace(script, b"if g_isNetworkMultiPlayer and Network.HasSentNetTurnAllComplete() then",
                         b"if PreGame.IsMultiplayerGame() and Network.HasSentNetTurnAllComplete() then")
        # The chat box sends and clears its line before this handler sees the same Enter.
        # That key repeats while it is held, and is easily pressed once more.
        script = replace(script, b"\tContextPtr:SetInputHandler( function( uiMsg, wParam )", b"""\tlocal chatAt, keyAt = -9, -9
\tLuaEvents.CHMChatEntered.Add( function() chatAt = os.clock() end )
\tlocal function chmChatKey()
\t\tlocal now = os.clock()
\t\tif now - chatAt > 1.5 and now - keyAt > 0.6 then return false end
\t\tkeyAt = now
\t\treturn true
\tend
\tContextPtr:SetInputHandler( function( uiMsg, wParam )""")
        script = replace(script, b"if not (g_isChatOpen and ChatEntry and #ChatEntry:GetText()>0) then",
                         b"if not chmChatKey() and not (g_isChatOpen and ChatEntry and #ChatEntry:GetText()>0) then")
        # Ctrl+click asks for peace. Between players that is the trade screen, not an answer from Civ V's AI.
        ask = b"Game.DoFromUIDiploEvent( FROM_UI_DIPLO_EVENT_HUMAN_NEGOTIATE_PEACE, playerID, 0, 0 )"
        script = replace(script, ask, b"if player:IsHuman() then Events.OpenPlayerDealScreenEvent( playerID ) else " + ask + b" end")
        anchor = b"local function UpdateCivList()"
        script = replace(script, anchor, b"""if Game.ChmProbeServerStatus() then
    g_civListInstanceCallBacks.Connection = nil
    g_civListInstanceToolTips.Connection = nil
end
""" + anchor + b"\n    " + read)
        script = replace(script, b"if Matchmaking.GetHostID() == playerID then", b"""if chmSeat then
                            chmConnection(instance.Connection, playerID, 4, chmReported)
                        elseif Matchmaking.GetHostID() == playerID then""")
        script = replace(script, b"instance.Score:SetText( player:GetScore() )",
                         b"chmScore( instance.Score, playerID, player:GetScore() )")
        (dest / "ActionInfoPanel.lua").write_bytes(source + script)


def great_person_input(game, dest):
    # Liberty and the free Great Person from a wonder share this BNW popup.
    source = game / "Assets/DLC/Expansion2/UI/InGame/Popups/ChooseFreeItem.lua"
    send = b"Network.SendGreatPersonChoice(playerID, unit.ID);"
    (dest / source.name).write_bytes(replace(source.read_bytes(), send,
        b"if not Game.ChmProbeSubmitGreatPerson(playerID, unit.ID) then " + send + b" end"))
    source = source.with_name("ChooseMayaBonus.lua")
    send = b"Network.SendMayaBonusChoice(playerID, unit.ID);"
    (dest / source.name).write_bytes(replace(source.read_bytes(), send,
        b"if not Game.ChmProbeSubmitGreatPerson(playerID, unit.ID, true) then " + send + b" end"))


def espionage_input(game, dest):
    source = game / "Assets/DLC/Expansion2/UI/InGame/Popups/EspionageOverview.lua"
    script = source.read_bytes().removeprefix(b"\xef\xbb\xbf")
    sender = b"Network.SendMoveSpy("
    if sender not in script:
        raise ValueError("Unsupported Espionage Overview")
    bridge = b"""local function chmMoveSpy(player, agent, target, city, diplomat)
    if not Game.ChmProbeSubmitSpy(player, agent, target, city, diplomat) then
        Network.SendMoveSpy(player, agent, target, city, diplomat)
    end
end
"""
    coup = b"Network.SendStageCoup(Game.GetActivePlayer(), v.AgentID);"
    script = replace(script, coup, b"if not Game.ChmProbeSubmitCoup(Game.GetActivePlayer(), v.AgentID) then " + coup + b" end")
    (dest / source.name).write_bytes(bridge + script.replace(sender, b"chmMoveSpy("))


def archaeology_input(game, dest):
    # The stock popup's Data2 is not the dig ID. Bind the site the player
    # actually saw, even if another Archaeologist finishes before confirmation.
    source = game / "Assets/DLC/Expansion2/UI/InGame/Popups/ChooseArchaeologyPopup.lua"
    plot = b"local pPlot = pPlayer:GetNextDigCompletePlot();"
    script = replace(source.read_bytes(), b"function OnClose()",
                     b"local g_chmDig\nfunction OnClose()\n    g_chmDig = nil")
    script = replace(script, plot, plot + b"""
    if Game.ChmProbeServerStatus() ~= nil then
        if not pPlot then OnClose() return false end
        g_chmDig = pPlot:GetPlotIndex()
    end""")
    script = replace(script, b"RefreshList();", b"if RefreshList() == false then return end")
    confirm = b"function OnConfirmYes( )"
    script = replace(script, confirm, confirm + b"\n    if Game.ChmProbeServerStatus() ~= nil and not g_chmDig then return end")
    script += b"""
GameEvents.ChmProbeDigLost.Add(function(tile)
    if g_chmDig == tile then OnClose() end
end)
"""
    send = b"Network.SendArchaeologyChoice(Game.GetActivePlayer(), g_iUnitIndex, g_iChoice);"
    (dest / source.name).write_bytes(replace(script, send,
        b"if Game.ChmProbeServerStatus() ~= nil then Game.ChmProbeSubmitArchaeology(g_chmDig, g_iChoice) "
        b"else " + send + b" end"))


def culture_input(game, dest):
    # EUI uses BNW's Culture Overview. Preserve both displayed work IDs,
    # including an empty slot, until the SDK accepts the move.
    source = game / "Assets/DLC/Expansion2/UI/InGame/Popups/CultureOverview.lua"
    move = b"Network.SendMoveGreatWorks("
    script = replace(source.read_bytes(), move, b"""if Game.ChmProbeServerStatus() ~= nil then
                            local a, b = currentGreatWorkSlot, selectionPoint
                            Game.ChmProbeSubmitWorkMove(activePlayerID,
                                a.CityID, a.BuildingClassID, a.GreatWorkSlotIndex, a.GreatWorkIndex,
                                b.CityID, b.BuildingClassID, b.GreatWorkSlotIndex, b.GreatWorkIndex)
                        else """ + move)
    last = b"selectionPoint.CityID, selectionPoint.BuildingClassID, selectionPoint.GreatWorkSlotIndex);"
    script = replace(script, last, last + b" end")
    # Capture the listing at the time each dropdown was populated.
    script = replace(script, b"function PopulatePullDown(pullDown, iGreatWorkType)",
                     b"function PopulatePullDown(pullDown, iGreatWorkType, previous)")
    for kind, item in ((1, "Art"), (2, "Artifact"), (3, "Writing")):
        call = f"PopulatePullDown(pullDown, {kind})".encode()
        script = replace(script, call, call[:-1] + f", i{item}SwapIndex)".encode())
    offer = b"Network.SendSetSwappableGreatWork(activePlayerID, workType, index);"
    script = replace(script, offer, b"if Game.ChmProbeServerStatus() ~= nil then "
                     b"Game.ChmProbeSubmitWorkOffer(activePlayerID, workType, index, previous) else " + offer + b" end")
    swap = b"Network.SendSwapGreatWorks(activePlayerID, g_iYourItem, g_iTradingPartner, g_iTheirItem);"
    script = replace(script, swap, b"if Game.ChmProbeServerStatus() ~= nil then "
                     b"Game.ChmProbeSubmitWorkSwap(activePlayerID, g_iYourItem, g_iTradingPartner, g_iTheirItem) else "
                     + swap + b" end")
    (dest / source.name).write_bytes(script)


def league_input(game, dest):
    # BNW and EUI both use this controller. Keep the original confirmation,
    # including the explicit warning about unspent delegates.
    source = game / "Assets/DLC/Expansion2/UI/InGame/Popups/LeagueOverview.lua"
    enact = b"Network.SendLeagueProposeEnact(controller.LeagueId, proposal.Type, controller.ActivePlayerId, choice);"
    repeal = b"Network.SendLeagueProposeRepeal(controller.LeagueId, proposal.Id, controller.ActivePlayerId);"
    script = replace(source.read_bytes(), enact,
        b"if Game.ChmProbeServerStatus() ~= nil then Game.ChmProbeSubmitProposal(controller.LeagueId, "
        b"controller.ActivePlayerId, 0, proposal.Type, choice) else " + enact + b" end")
    script = replace(script, repeal,
        b"if Game.ChmProbeServerStatus() ~= nil then Game.ChmProbeSubmitProposal(controller.LeagueId, "
        b"controller.ActivePlayerId, 1, proposal.Id, -1) else " + repeal + b" end")
    name = b"Network.SendLeagueEditName(m_iCurrentLeague, Game.GetActivePlayer(), name);"
    script = replace(script, name, b"if Game.ChmProbeSubmitName(2, m_iCurrentLeague, name) then "
                     b"Controls.ChangeNamePopup:SetHide(true) return end\n\t\t" + name)
    loop = b"for _, entry in ipairs(controller.VoteEntries) do"
    script = replace(script, loop, b"""if Game.ChmProbeServerStatus() ~= nil then
            local ballot = {-1, 0, -1, 0}
            local i = 1
            for _, entry in ipairs(controller.VoteEntries) do
                if entry.Votes ~= 0 then
                    if i > 3 or entry.Choice < 0 then return end
                    -- LeagueGate.inl reads the choice back from this number.
                    local votes = math.abs(entry.Votes)
                    ballot[i] = entry.ResolutionId
                    ballot[i+1] = entry.Choice == 0 and -votes or votes + 4096 * (entry.Choice - 1)
                    i = i + 2
                end
            end
            Game.ChmProbeSubmitBallot(controller.LeagueId, controller.ActivePlayerId,
                controller.VotesAvailable, unpack(ballot))
            return
        end
        """ + loop)
    (dest / source.name).write_bytes(script)


def social_policy_input(game, eui):
    # Stock and EUI both send branch unlocks and adoptions from this popup.
    # EUI captures Network in a local, so bind the sender before its first line.
    popup = (eui / "Improvements" if eui else game / "Assets/DLC/Expansion2/UI/InGame/Popups")
    script = (popup / "SocialPolicyPopup.lua").read_bytes().removeprefix(b"\xef\xbb\xbf")
    if b"Network.SendUpdatePolicies(" not in script:
        raise ValueError("Unsupported social policy popup")
    show = b"Controls.ChangeIdeologyConfirm:SetHide(false)"
    script = replace(script, show, b"chmChange = {ePreferredIdeology, eCurrentIdeology, iCurrentIdeologyTenets}\n" + show)
    return (HERE / "PolicyInput.lua").read_bytes() + b"\n" + script


def ideology_input(game, dest):
    # The first ideology uses a separate BNW popup. Tenets already go
    # through SendUpdatePolicies in the stock and EUI social policy popup.
    source = game / "Assets/DLC/Expansion2/UI/InGame/Popups/ChooseIdeologyPopup.lua"
    send = b"Network.SendIdeologyChoice(Game.GetActivePlayer(), g_iChoice);"
    (dest / source.name).write_bytes(replace(source.read_bytes(), send,
        b"if not Game.ChmProbeSubmitIdeology(g_iChoice) then " + send + b" end"))


def pantheon_input(game, dest):
    # Stock and EUI share the BNW chooser for pantheons and Reformation.
    source = game / "Assets/DLC/Expansion2/UI/InGame/Popups/ChoosePantheonPopup.lua"
    send = b"Network.SendFoundPantheon(Game.GetActivePlayer(), g_BeliefID);"
    (dest / source.name).write_bytes(replace(source.read_bytes(), send,
        b"if not Game.ChmProbeSubmitPantheon(g_BeliefID, g_bPantheons <= 0) then " + send + b" end"))


def faith_preference(game, eui):
    source = eui / "Improvements" if eui else game / "Assets/DLC/Expansion2/UI/InGame/Popups"
    send = b"Network.SendFaithPurchase(Game.GetActivePlayer(), v1, v2);"
    return replace((source / "ReligionOverview.lua").read_bytes(), send,
                   b"if not Game.ChmProbeSubmitAutoFaith(v1, v2) then " + send + b" end")


def religion_input(game, dest):
    # Both UIs use this BNW chooser. Keep its ordered selections, including
    # the optional pantheon and bonus belief, and the name typed for a new religion.
    source = game / "Assets/DLC/Expansion2/UI/InGame/Popups/ChooseReligionPopup.lua"
    # RenameGate.inl refuses these marks. Say so while the name can still be changed.
    empty = b"if(Locale.IsNilOrEmpty(name)) then"
    script = replace(source.read_bytes(), empty, r"""if Game.ChmProbeServerStatus() ~= nil and name and (name:find('[%%"<>|/\\*?%[%]{}:]') or name:find("^ +$")) then
		local zh = Locale.GetCurrentLanguage().Type:upper() == "ZH_HANT_HK"
		Controls.ChangeNameError:SetText(zh and "無法使用這個名稱，請另取一個。" or "This name cannot be used. Choose another.")
		Controls.ChangeNameError:SetHide(false)
		return
	end
	""".encode() + empty)
    choices = b"beliefsToSend[1], beliefsToSend[2], beliefsToSend[3], beliefsToSend[4], g_iCityX, g_iCityY"
    send = b"Network.SendFoundReligion(Game.GetActivePlayer(), g_CurrentReligionID, customName, " + choices + b");"
    script = replace(script, send,
        b"if Game.ChmProbeServerStatus() ~= nil then Game.ChmProbeSubmitReligion(g_CurrentReligionID, "
        + choices + b", customName) else " + send + b" end")
    extra = b"g_Beliefs[4], g_Beliefs[5], g_iCityX, g_iCityY"
    enhance = b"Network.SendEnhanceReligion(Game.GetActivePlayer(), g_CurrentReligionID, customName, " + extra + b");"
    (dest / source.name).write_bytes(replace(script, enhance,
        b"if Game.ChmProbeServerStatus() ~= nil then Game.ChmProbeSubmitEnhancement(g_CurrentReligionID, "
        + extra + b") else " + enhance + b" end"))


def server_chat(game, dest):
    # EUI uses its own XML and the same BNW Lua callback.
    source = game / "Assets/DLC/Expansion2/UI/InGame/WorldView/DiploCorner.lua"
    script = (HERE / "ServerName.lua").read_bytes() + source.read_bytes().removeprefix(b"\xef\xbb\xbf")
    for player in (b"Players[fromPlayer]", b"Players[toPlayer]", b"Players[ iPlayer ]", b"pPlayer"):
        number = player.partition(b"[")[2].strip(b" ]") or b"iPlayer"
        script = replace(script, player + b":GetNickName()", b"chmPlayerName(" + number + b", Game.ChmProbeServerStatus())")
    # A notice from the server has no player's name in front.
    named = b"controlTable.String:SetText( fromName .. \": \" .. text );"
    if script.count(named) != 3:
        raise ValueError("Unsupported chat layout")
    script = script.replace(named, b"controlTable.String:SetText( (fromPlayer == -2 and \"\" or fromName .. \": \") .. text );")
    script = replace(script, b"Network.SendChat( text, g_iChatTeam, g_iChatPlayer );",
                     b"if not chmSendChat(text) then return end")
    script = replace(script, b"function SendChat( text )", b"function SendChat( text )\n    LuaEvents.CHMChatEntered()")
    marker = b"Events.GameMessageChat.Add( OnChat );"
    script = replace(script, marker, marker + b"\n" + (HERE / "ServerChat.lua").read_bytes()
                     + b"\n" + (HERE / "OrderFeedback.lua").read_bytes())
    # Every player has a team of their own here. The match decides the two
    # sides, so offer a side as soon as it can hold more than one player.
    script = replace(script, b"pPlayer:GetTeam() == g_iLocalTeam ) then",
                     b"(pPlayer:GetTeam() == g_iLocalTeam or Game.ChmProbeServerStatus()) ) then")
    script = replace(script, b"if( iTeamCount > 0 ) then",
                     b"if( iTeamCount > (Game.ChmProbeServerStatus() and 1 or 0) and Game.ChmProbeServerStatus() ~= 8 ) then")
    script = replace(script, b"SetVoids( g_iLocalTeam, -1 );",
                     b"SetVoids( Game.ChmProbeServerStatus() and -2 or g_iLocalTeam, -1 );")
    # Rebuilding the list must not show All while the next line is still private.
    script = replace(script, b'    Controls.ChatPull:GetButton():LocalizeAndSetText( "TXT_KEY_DIPLO_TO_ALL" );\r\n    Controls',
                     b"    OnChatTarget( g_iChatTeam, g_iChatPlayer );\r\n    Controls")
    # The administrator may be watching. They have no player of their own to list.
    script = replace(script, b"    Controls.ChatPull:CalculateInternals();", b"""    if (Game.ChmProbeServerStatus() or 8) ~= 8 then
        controlTable = {};
        Controls.ChatPull:BuildEntry( "InstanceOne", controlTable );
        controlTable.Button:SetVoids( -1, 8 );
        TruncateString( controlTable.Button:GetTextControl(), Controls.ChatPull:GetSizeX()-20, Locale.ConvertTextKey("TXT_KEY_DIPLO_TO_PLAYER", chmPlayerName(8, Game.ChmProbeServerStatus())));
    end
    Controls.ChatPull:CalculateInternals();""")
    # Civ V's notices, the trade screen and many other screens use the lobby names,
    # which a new map does not have. Give this game the names the chat shows.
    script += b"""
if Game.ChmProbeServerStatus() then
    for player = 0, Game.ChmProbeSeats() - 1 do PreGame.SetNickName(player, chmPlayerName(player, -1)) end
end
"""
    (dest / "DiploCorner.lua").write_bytes(script)


def turn_clock(game, dest):
    # Both skins load this BNW panel for the multiplayer timer.
    source = (game / "Assets/UI/InGame/WorldView/MPTurnPanel.lua").read_bytes().removeprefix(b"\xef\xbb\xbf")
    for name in (b"function showEndTurnTimer()", b"function OnEndTurnTimerUpdate(percentComplete)", b"getEndTurnTimerLength()"):
        if name not in source:
            raise ValueError(f"Unsupported turn timer near {name!r}")
    # The observer has no turn of its own. BNW's GetPlayer returns nil for it.
    source = replace(source, b"if( pPlayer:HasReceivedNetTurnComplete()",
                     b"if( not pPlayer or pPlayer:HasReceivedNetTurnComplete()")
    # The sound that opens every multiplayer turn.
    sound = b'if(PreGame.IsMultiplayerGame()) then\r\n\t\tEvents.AudioPlay2DSound("AS2D_EVENT_ACTIVE_PLAYER_TURN_START")'
    source = replace(source, sound, sound.replace(b"if(", b"if(Game.ChmProbeServerStatus() or "))
    (dest / "MPTurnPanel.lua").write_bytes(source + b"\n" + (HERE / "ServerClock.lua").read_bytes())


def minor_popup(game, eui):
    # BNW uses DeclareWarPopup for war. Peace is sent by the city-state panel.
    source = (eui / "CityStatePopup/CityStateDiploPopup.lua" if eui else
              game / "Assets/DLC/Expansion2/UI/InGame/Popups/CityStateDiploPopup.lua")
    team = b"g_minorCivTeamID" if eui else b"g_iMinorCivTeamID"
    send = b"Network.SendChangeWar(" + team + b", false)"
    script = replace(source.read_bytes(), send, b"if not Game.ChmProbeSubmitWar(" + team + b", false) then "
                     + send + b" end")
    minor = b"g_minorCivID" if eui else b"g_iMinorCivID"
    send = b"Network.SendMinorNoUnitSpawning(" + minor + b", not bSpawningDisabled)"
    return replace(script, send, b"if not Game.ChmProbeSubmitMinorUnits(" + minor + b", not bSpawningDisabled) then "
                   + send + b" end")


def gift_popup(game):
    # Both city-state ribbons use the stock generic confirmation.
    script = (game / "Assets/UI/InGame/PopupsGeneric/ConfirmGiftPopup.lua").read_bytes()
    send = b"Network.SendGiftUnit(iGiftedPlayer, iUnitIndex);"
    return replace(script, send, b"if not Game.ChmProbeSubmitUnitGift(iGiftingPlayer, iGiftedPlayer, iUnitIndex) then "
                   + send + b" end")


def goody_popup(game):
    source = game / "Assets/DLC/Expansion2/UI/InGame/Popups/ChooseGoodyHutReward.lua"
    script = replace(source.read_bytes(), b"local pPlot = nil;", b"local pPlot, chmPlot")
    # A different player's attack can remove this unit before confirmation.
    plot = b"pPlot = pUnit:GetPlot();"
    script = replace(script, plot, b"""if not pUnit or pUnit:IsDelayedDeath() then return end
        pPlot = pUnit:GetPlot();
        chmPlot = pPlot:GetPlotIndex()""")
    debug = b'print("Unit: " .. pUnit:GetID());'
    script = replace(script, debug, b"""if Game.ChmProbeServerStatus() ~= nil then
                local unitID = m_PopupInfo.Data2
                local current = activePlayer:GetUnitByID(unitID)
                if not current or current:IsDelayedDeath() then return true end
                return Game.ChmProbeSubmitGoody(unitID, chmPlot, iGoodyType)
            end""")
    send = b"CommitItems[classType](SelectedItems, playerID);"
    return replace(script, send, b"if " + send[:-1] + b" == false then return end")


def return_popup(game):
    # Stock BNW and EUI share the same generic Return and Take buttons.
    script = (game / "Assets/UI/InGame/PopupsGeneric/ReturnCivilianPopup.lua").read_bytes()
    unit = b"pUnit = pGiftingPlayer:GetUnitByID(iUnitIndex);"
    script = replace(script, unit, unit + b"\n    if not pUnit or pUnit:IsDelayedDeath() then return false end")
    for flag, choice in enumerate((b"false", b"true")):
        send = b"Network.SendReturnCivilian(" + choice + b", iGiftedPlayer, iUnitIndex);"
        submit = b"if not Game.ChmProbeSubmitReturnCivilian(iUnitIndex, iGiftedPlayer, %d) then " % flag
        script = replace(script, send, submit + send + b" end")
    return script


def city_tasks(game, eui, dest):
    # The stock annex question and either skin's raze confirmation.
    annex = game / "Assets/UI/InGame/PopupsGeneric/AnnexCityPopup.lua"
    confirm = game / "Assets/UI/InGame/PopupsGeneric/ConfirmCityTaskPopup.lua"
    if eui and (eui / "InGame/PopupsGeneric/ConfirmCityTaskPopup.lua").is_file():
        confirm = eui / "InGame/PopupsGeneric/ConfirmCityTaskPopup.lua"
    for source, city, task in ((annex, b"cityID", b"TaskTypes.TASK_ANNEX_PUPPET"),
                               (confirm, b"cityID" if eui else b"iCityID", b"taskID" if eui else b"iTask")):
        send = b"Network.SendDoTask(" + (b" " if source == confirm and eui else b"") + city + b", " + task + b","
        guard = b"if Game.ChmProbeSubmitCityTask(" + city + b", " + task + b") then return end "
        (dest / source.name).write_bytes(replace(source.read_bytes(), send, guard + send))


def name_popups(game, eui, dest):
    # Both skins share the Congress dialog, handled in league_input. EUI cuts
    # a name to 15 bytes, so let the match code count characters instead.
    for thing, control in (("City", "EditCityName"), ("Unit", "EditUnitName")):
        script = f"Set{thing}Name.lua"
        source = game / "Assets/UI/InGame/Popups" / script
        send = f"Network.SendRename{thing}(p{thing}:GetID(), Controls.{control}:GetText());"
        text, owner = f"Controls.{control}:GetText()", f"p{thing}"
        if eui and (eui / "InGame/PopupsGeneric" / script).is_file():
            source = eui / "InGame/PopupsGeneric" / script
            line = next(row for row in source.read_text(encoding="utf-8-sig").splitlines() if "Network.SendRename" in row)
            send = line.strip()
            text = "(" + send.partition(", ")[2].removesuffix(":sub(1,15) )") + ")"
            owner = thing.lower()
        kind = 0 if thing == "City" else 1
        guard = f"if Game.ChmProbeSubmitName({kind}, {owner}:GetID(), {text}) then return end "
        if owner[0] == "p":  # Stock closes its own window afterwards.
            guard = guard.replace("then return end ", "then UIManager:DequeuePopup( ContextPtr ) return end ")
        (dest / script).write_bytes(replace(source.read_bytes(), send.encode(), (guard + send).encode()))


def capture_popup(game):
    # EUI and stock BNW share the generic city capture popup. Let the
    # approved Annex task prompt for production after both games receive it.
    path = game / "Assets/DLC/Expansion2/UI/InGame/PopupsGeneric/PuppetCityPopup.lua"
    script = path.read_bytes().removeprefix(b"\xef\xbb\xbf")
    # A last-city conquest can queue this popup immediately before the
    # game declares victory. Leave the engine's end screen unobstructed.
    layout = b"PopupLayouts[ButtonPopupTypes.BUTTONPOPUP_CITY_CAPTURED] = function(popupInfo)"
    script = replace(script, layout, layout + b"""
	if Game.GetWinner() >= 0 and Game.GetVictory() >= 0 then return false end""")
    # Take the Liberate offer from the server rules, both on the original
    # popup and after a rejoin. An eliminated player's seat cannot reopen.
    target = b"= popupInfo.Data5;"
    script = replace(script, target, target + b"""
	local chmCity = Game.ChmProbeServerStatus() ~= nil and Players[Game.GetActivePlayer()]:GetCityByID(cityID)
	if chmCity then
		local _, target = Game.ChmProbeCapturePending(chmCity)
		iLiberatedPlayer = target
	end""")
    sends = [f"Network.SendDoTask(cityID, TaskTypes.TASK_{task}," for task in ("ANNEX_PUPPET", "CREATE_PUPPET", "RAZE")]
    for action, send in enumerate([*sends, "Network.SendLiberateMinor("]):
        send = send.encode()
        submit = f"if Game.ChmProbeSubmitCapture(newCity, {action}) then return end\n\t\t".encode()
        script = replace(script, send, submit + send)
    return script


def air_controls(eui):
    # EUI's default handler passes mission 18 (Gift Unit as a mode) instead
    # of interface mode 14 to CanDoInterfaceMode. Fix only the assigned
    # game's missions which the server accepts from this handler.
    script = (eui / "InGame/InGame.lua").read_bytes()
    modes = b", ".join(b"[GameInfoTypes.MISSION_%s] = InterfaceModeTypes.INTERFACEMODE_%s" % (name, name)
                       for name in (b"REBASE", b"PARADROP", b"AIRLIFT", b"AIR_SWEEP", b"NUKE"))
    return replace(script, b"UI.CanDoInterfaceMode(interfaceModeMission)",
                   b"UI.CanDoInterfaceMode(Game.ChmProbeServerStatus() and ({" + modes +
                   b"})[interfaceModeMission] or interfaceModeMission)")


def local_game(game, eui, front, dest):
    # The engine loads a match as a local game, and PreGame tells these two scripts so. Keep Civ V's
    # multiplayer rules: no debug menu, no revealed map, and the loading screen closes by itself.
    script = air_controls(eui) if eui else (game / "Assets/DLC/Expansion2/UI/InGame/InGame.lua").read_bytes()
    alone = b"not PreGame.IsMultiplayerGame() and not PreGame.IsHotSeatGame()"
    if script.count(alone) != 2:
        raise ValueError("Unsupported debug keys")
    (dest / "InGame.lua").write_bytes(script.replace(alone, b"not Game.IsNetworkMultiPlayer() and not PreGame.IsHotSeatGame()"))
    script = ((eui or game / "Assets/UI") / "FrontEnd/LoadScreen.lua").read_bytes()
    (front / "LoadScreen.lua").write_bytes(replace(script, b"PreGame.IsMultiplayerGame() or PreGame.IsHotSeatGame()",
                                                   b"Game.IsNetworkMultiPlayer() or PreGame.IsHotSeatGame()"))


def match_screens(game, eui, dest):
    """Screens that ask PreGame, which takes a match for the local game it was loaded as."""
    match = b"(Game and Game.ChmProbeServerStatus and Game.ChmProbeServerStatus())"
    network = b"PreGame.IsMultiplayerGame()"
    # Saves show the other players' empires, and only the server can continue a match.
    menu = (game / "Assets/UI/InGame/Menus/GameMenu.lua").read_bytes()
    (dest / "GameMenu.lua").write_bytes(replace(menu, b"if(not Matchmaking.IsHost()) then",
                                                b"if " + match + b" or not Matchmaking.IsHost() then"))
    # Everyone plays with the server's quick combat and quick movement, as with a host.
    source = eui / "Options/OptionsMenu.lua" if eui else None
    script = (source if eui and source.is_file() else game / "Assets/UI/Options/OptionsMenu.lua").read_bytes()
    if script.count(network) < 3 or script.count(b"Matchmaking.IsHost()") != 2:
        raise ValueError("Unsupported options menu")
    script = script.replace(network, b"(" + network + b" or " + match + b")")
    (dest / "OptionsMenu.lua").write_bytes(script.replace(b"Matchmaking.IsHost()",
                                                          b"(Matchmaking.IsHost() and not " + match + b")"))
    # City-states move while everyone plays on, so no window covers the map.
    script = (game / "Assets/UI/InGame/TurnProcessing.lua").read_bytes()
    (dest / "TurnProcessing.lua").write_bytes(replace(script, network, network + b" or " + match))


def plain_mod(game, eui, build, dest):
    """The same match controls for plain Brave New World. No CHM rules, cards, art, sounds or screens."""
    (dest / "UI").mkdir(parents=True)
    for name in ("CvGameCore_Expansion2.dll", "build-id.txt"):
        shutil.copy2(build / name, dest)
    shutil.copy2(ROOT / "LICENSE", dest)
    shutil.copy2(ROOT / "packaging/BNWMatch.Civ5Pkg", dest)
    tech = eui / "ToolTips" if eui else game / "Assets/DLC/Expansion2/UI/InGame/TechTree"
    shutil.copyfile(tech / "TechButtonInclude.lua", dest / "UI/TechButtonInclude.lua")


def stage(game, save=None, eui=None, *, folder=None, build=None):
    build = build or (KIT / "HextechMayhem" if KIT.is_dir() else ROOT / "build/mp-probe")
    version = (build / "build-id.txt").read_text().strip()
    if not version.endswith("-mp-probe"):
        raise ValueError("Build the private game DLL first")
    if folder is None:
        folder = Path(tempfile.mkdtemp(dir=None if KIT.is_dir() else build, prefix="join-"))
    dest = folder / "HextechMayhem"
    plain = version.endswith("-bnw-mp-probe")
    if plain:
        plain_mod(game, eui, build, dest)
    elif KIT.is_dir():
        # Never modify the kit. Recordings and patched UI stay on this PC.
        shutil.copytree(build, dest)
        sounds = runpy.run_path(str(ROOT / "tools/make_chm_sounds.py"))
        package["finish_game"](game, dest, "mp-probe", sounds["write_cues"])
    else:
        observer = runpy.run_path(str(ROOT / "tools/package_observer.py"))
        package["stage_game"](game, build, dest, version, "mp-probe", observer)
    front = dest / "FrontEnd"
    front.mkdir()
    bind(dest, save)
    source = (HERE / "JoinServer.lua").read_text(encoding="utf-8") + "\n"
    name = "MainMenu.lua" if eui else "MultiplayerSelect.lua"
    source += eui_menu(eui) if eui else stock_menu(game, front)
    (front / name).write_bytes(source.encode("utf-8"))

    # Both tech menus include this file before they bind SendResearch. The
    # panel includes it too but must keep the engine's original network API.
    with (dest / "UI/TechButtonInclude.lua").open("ab") as tech:
        tech.write(b'\nif ContextPtr:GetID() == "TechPopup" or ContextPtr:GetID() == "TechTree" then\n')
        tech.write((HERE / "ResearchInput.lua").read_bytes())
        tech.write(b"\nend\n")

    server_status(game, eui, dest / "UI")
    server_chat(game, dest / "UI")
    turn_clock(game, dest / "UI")
    room_screen(game, eui, front, dest / "UI")
    if not KIT.is_dir():
        observer_panel(game, dest / "UI")
    denounce_button(dest / "UI")
    pantheon_input(game, dest / "UI")
    great_person_input(game, dest / "UI")
    ideology_input(game, dest / "UI")
    espionage_input(game, dest / "UI")
    culture_input(game, dest / "UI")
    league_input(game, dest / "UI")
    archaeology_input(game, dest / "UI")
    religion_input(game, dest / "UI")
    (dest / "UI/ReligionOverview.lua").write_bytes(faith_preference(game, eui))
    war_inputs(game, eui, dest / "UI")
    peace_inputs(game, eui, dest / "UI")

    (dest / "UI/SocialPolicyPopup.lua").write_bytes(social_policy_input(game, eui))

    (dest / "UI/CityStateDiploPopup.lua").write_bytes(minor_popup(game, eui))
    (dest / "UI/ConfirmGiftPopup.lua").write_bytes(gift_popup(game))
    (dest / "UI/ReturnCivilianPopup.lua").write_bytes(return_popup(game))
    (dest / "UI/ChooseGoodyHutReward.lua").write_bytes(goody_popup(game))
    (dest / "UI/PuppetCityPopup.lua").write_bytes(capture_popup(game))
    city_tasks(game, eui, dest / "UI")
    name_popups(game, eui, dest / "UI")
    local_game(game, eui, front, dest / "UI")
    match_screens(game, eui, dest / "UI")
    if not eui:
        chooser = game / "Assets/DLC/Expansion2/UI/InGame/Popups/ProductionPopup.lua"
        (dest / "UI/ProductionPopup.lua").write_bytes(production_control(chooser.read_bytes(), False))
    (dest / "UI/CityView.lua").write_bytes(queue_controls(game, eui))
    path = dest / ("BNWMatch.Civ5Pkg" if plain else "CHM.Civ5Pkg")
    manifest = ET.parse(path).getroot()
    ET.SubElement(manifest.find("UISkin/Skin"), "Directory").text = front.name
    package["write_xml"](manifest, path)
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True, help="BNW installation (read only)")
    parser.add_argument("--save", type=Path, help="Fresh Match.Civ5Save from the helper")
    parser.add_argument("--build", type=Path, help="build/mp-bnw for plain Brave New World")
    parser.add_argument("--eui", type=Path, help="Use the local UI_bc1 directory instead of stock BNW menus")
    print(stage(**vars(parser.parse_args())))
