# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Use the staged game's own production chooser callbacks without rendering controls."""
from pathlib import Path

from join_ui import production_control


def city_view(eui):
    # EUI captures the selected city and uses Shift to replace, Ctrl for the front.
    raw = production_control((eui / "CityView/CityView.lua").read_bytes(), True)
    select = raw[raw.index(b"local function GetSelectedCity()"):raw.index(b"-- Citizen Focus")]
    start = raw.index(b"function( orderID, itemID )", raw.index(b"local g_SelectionListCallBacks"))
    callback = raw[start:raw.index(b"[eRClick]", start)].rstrip().rstrip(b",")
    return """
local g_activePlayerID = Game.GetActivePlayer()
local g_activePlayer = Players[g_activePlayerID]
local GetHeadSelectedCity = GetCurrentCity
local shift, ctrl
UI.AltKeyDown = function() return false end
UI.ShiftKeyDown = function() return shift end
UI.CtrlKeyDown = function() return ctrl end
""" + select.decode("ascii") + "\nlocal choose = " + callback.decode("ascii") + """
local function click(order, item, mode)
    shift, ctrl = mode == "replace", mode == "front"
    choose(order, item)
end
"""


def queue_callbacks(game, eui):
    from join_ui import queue_controls
    raw = queue_controls(game, eui)
    if eui:
        callbacks = raw[raw.index(b"local function RemoveQueueItem("):raw.index(b"Controls.AutomateProduction:RegisterCheckHandler")]
        return """
local g_queuedItemNumber
local Controls = {QueueSlider={IsTrackingLeftMouseButton=function() return true end}}
""" + callbacks.decode("ascii") + """
local remove = RemoveQueueItem
local function swap(index, other)
    g_queuedItemNumber = index
    SwapQueueItem(other)
end
"""
    remove = raw[raw.index(b"function OnRemoveClick("):raw.index(b"Controls.b1remove:RegisterCallback")]
    swap = raw[raw.index(b"function OnSwapClick("):raw.index(b"Controls.b1down:RegisterCallback")]
    return (remove + swap).decode("ascii") + """
UI.GetHeadSelectedCity = GetCurrentCity
local remove, swap = OnRemoveClick, OnSwapClick
"""


def attach_popup(folder, args, eui=None):
    # Execute BNW's stock production callback on the client, including real CityPushOrder.
    game = Path(args[args.index("--game-dir") + 1])
    ui = game / "Assets/DLC/Expansion2/UI/InGame/Popups"
    source = production_control((ui / "ProductionPopup.lua").read_bytes(), False).decode("utf-8-sig")
    fields = source[source.index("local g_currentCityOwnerID"):source.index("local screenSizeX")]
    functions = source[source.index("function GetCurrentCity()"):source.index("function OnCityButton(")]
    selection = city_view(eui) if eui else """
local function click(order, item, mode)
    g_append = mode == "append"
    ProductionSelected(order == OrderTypes.ORDER_MAINTAIN and g_MAINTAIN_PROCESS or
        order == OrderTypes.ORDER_CREATE and g_CONSTRUCT_PROJECT or
        order == OrderTypes.ORDER_TRAIN and g_CONSTRUCT_UNIT or g_CONSTRUCT_BUILDING, item)
end
"""
    with (folder / "peer.lua").open("a", encoding="utf-8") as f:
        f.write("""
do
local UI = { IsCityScreenViewingMode = function() return false end }
local refreshed
local Events = { SpecificCityInfoDirty = function() refreshed = true end }
local CityUpdateTypes = {}
local function OnClose() end
local native, raw = Game
local Game = setmetatable({}, {__index=native})
function Game.CityPushOrder(city, order, item, alt, shift, ctrl)
    raw = {city:GetOwner(), city:GetID(), order, item, alt, shift, ctrl}
    return native.CityPushOrder(city, order, item, alt, shift, ctrl)
end
""" + fields + functions + selection + queue_callbacks(game, eui) + """
function Game.SelectedCitiesGameNetMessage() error("Unexpected native queue edit") end
local duel, applied = DuelRequest, 0
function DuelRequest(text, state)
    if text == "duel view production prompt" then
        local p = Players[Game.GetActivePlayer()]
        return tostring(p:GetEndTurnBlockingType() == EndTurnBlockingTypes.ENDTURN_BLOCKING_PRODUCTION
            and p:GetEndTurnBlockingNotificationIndex() >= 0)
    end
    local target, first, last = text:match("^duel view modify (%d+) (%d+) (%-?%d+)$")
    if target then
        g_currentCityOwnerID = Game.GetActivePlayer()
        g_currentCityID = tonumber(target)
        if last == "-1" then remove(tonumber(first)) else swap(tonumber(first), tonumber(last)) end
        return "[" .. table.concat({Game.ChmProbeOrder(g_currentCityOwnerID)}, ",") .. "]"
    end
    if text:match("^duel produce ") then
        -- The passive replica now routes through the SDK. Count only after
        -- it has confirmed the chosen item and resulting queue length.
        local phase = duel(text, state)
        applied = applied + 1
        return phase
    end
    if text == "duel view popup counts" then
        local sent = ProbeCityOrder()
        return string.format('{"sent":%d,"applied":%d}', sent, applied)
    end
    local mode, id, kind, choice = text:match("^duel view (%a+) (%d+) (%a+) (%d+)$")
    if mode ~= "popup" and mode ~= "livepopup" and mode ~= "replace" and mode ~= "append" and mode ~= "front" then
        local seat, target = text:match("^duel view queue ([01]) (%d+)$")
        if not seat then return duel(text, state) end
        local city = assert(Players[tonumber(seat)]:GetCityByID(tonumber(target)))
        local queue = {}
        for n = 0, city:GetOrderQueueLength()-1 do
            local order, item = city:GetOrderFromQueue(n)
            queue[#queue+1] = string.format("[%d,%d]", order, item)
        end
        return "[" .. table.concat(queue, ",") .. "]"
    end
    g_currentCityOwnerID = Game.GetActivePlayer()
    g_currentCityID = tonumber(id)
    local city = assert(GetCurrentCity())
    local length = city:GetOrderQueueLength()
    local before = ProbeCityOrder()
    raw, refreshed = nil, false
    local selected = kind == "maintain" and OrderTypes.ORDER_MAINTAIN or
        kind == "create" and OrderTypes.ORDER_CREATE or
        kind == "train" and OrderTypes.ORDER_TRAIN or OrderTypes.ORDER_CONSTRUCT
    click(selected, tonumber(choice), mode)
    local replace = mode == "replace" or (not UI.ShiftKeyDown and mode ~= "append")
    assert(raw and raw[1] == g_currentCityOwnerID and raw[2] == g_currentCityID)
    assert(raw[3] == selected and raw[4] == tonumber(choice))
    assert(not raw[5] and raw[6] == replace and raw[7] == (mode ~= "front"))
    local sent, owner, target, order, item, alt, shift, ctrl = ProbeCityOrder()
    assert(city:GetOrderQueueLength() == length)
    if mode ~= "popup" then
        assert(sent == 0)
        if not refreshed then return "false" end
        return "[" .. table.concat({Game.ChmProbeOrder(g_currentCityOwnerID)}, ",") .. "]"
    end
    assert(sent == before + 1 and length == 0)
    assert(owner == g_currentCityOwnerID and target == g_currentCityID and item == tonumber(choice))
    assert(alt == 0 and shift == 1 and ctrl == 1)
    local actual = ({[OrderTypes.ORDER_TRAIN]="train", [OrderTypes.ORDER_CONSTRUCT]="construct",
        [OrderTypes.ORDER_CREATE]="create", [OrderTypes.ORDER_MAINTAIN]="maintain"})[order]
    assert(actual == kind)
    return string.format('{"owner":%d,"city":%d,"kind":"%s","item":%d}', owner, target, actual, item)
end
end
""")
