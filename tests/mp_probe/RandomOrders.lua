-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- Random clicks for launcher_live_random.py. Every kind of order lists what the
-- interface would offer this player now, then sends one of them the way its click does.
do
local old = DuelRequest
local notices = {}
GameEvents.ChmProbeOrderNotice.Add(function(reason) notices[#notices+1] = '"' .. tostring(reason) .. '"' end)

-- The same seed repeats the same choice. The products stay exact in a double.
local current = 1
local function random(n)
    current = current * 16807 % 2147483647
    return math.floor(current / 2147483647 * n) + 1
end
local function pick(list) if #list > 0 then return list[random(#list)] end end

local seat, me, team
local G, M = GameInfoTypes, MissionTypes
local MESSAGE = GameMessageTypes

local function units(test)
    local out = {}
    for u in me:Units() do
        if not u:IsDead() and not u:IsDelayedDeath() and (not test or test(u)) then out[#out+1] = u end
    end
    return out
end
local function cities(test)
    local out = {}
    for c in me:Cities() do if not test or test(c) then out[#out+1] = c end end
    return out
end
local function around(x, y, range, test)
    local out = {}
    for dx = -range, range do for dy = -range, range do
        local p = Map.GetPlotXY(x, y, dx, dy)
        if p and Map.PlotDistance(x, y, p:GetX(), p:GetY()) <= range and (not test or test(p)) then out[#out+1] = p end
    end end
    return out
end
local function hostile(p)
    if not p:IsVisible(team, false) then return false end
    local city = p:GetPlotCity()
    if city and Teams[team]:IsAtWar(city:GetTeam()) then return true end
    for i = 0, p:GetNumUnits()-1 do
        local u = p:GetUnit(i)
        if u and Teams[team]:IsAtWar(u:GetTeam()) and not u:IsInvisible(team, false) then return true end
    end
    return false
end
local function rows(name, test)
    local out = {}
    for row in GameInfo[name]() do if test(row) then out[#out+1] = row end end
    return out
end
local function rivals(test)
    local out = {}
    for i = 0, Game.ChmProbeSeats()-1 do
        if i ~= seat and Players[i]:IsAlive() and Teams[team]:IsHasMet(Players[i]:GetTeam()) and (not test or test(i)) then
            out[#out+1] = i
        end
    end
    return out
end
local function minors(test)
    local out = {}
    for i = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
        local p = Players[i]
        if p and p:IsAlive() and Teams[team]:IsHasMet(p:GetTeam()) and (not test or test(p, i)) then out[#out+1] = i end
    end
    return out
end
local function name(u) return GameInfo.Units[u:GetUnitType()].Type:sub(6) .. " " .. u:GetID() end
local function spot(p) return p:GetX() .. "," .. p:GetY() end
local function shift() return random(6) == 1 end
local function push(mission, a, b, queued)
    Game.SelectionListGameNetMessage(MESSAGE.GAMEMESSAGE_PUSH_MISSION, mission, a, b, 0, false, queued or false)
end

-- One unit and one target tile that the unit may choose.
local function aim(list, range, test)
    while #list > 0 do
        local n = random(#list)
        local u = table.remove(list, n)
        local p = pick(around(u:GetX(), u:GetY(), range, function(p) return test(u, p) end))
        if p then
            assert(ProbeSelect(u:GetID()))
            return u, p
        end
    end
end

local K = {}

function K.move(_, only)
    local u, p = aim(only and {only} or units(function(u) return u:CanMove() and not u:IsTrade() end), random(3),
        function(u, p) return p:IsRevealed(team, false) and p ~= u:GetPlot() and not p:IsMountain() end)
    if not u then return end
    local queued = shift()
    if random(2) == 1 then Game.SelectionListMove(p, false, queued, false) else push(M.MISSION_MOVE_TO, p:GetX(), p:GetY(), queued) end
    return name(u) .. " to " .. spot(p) .. (queued and " queued" or "")
end
function K.far()
    local u, p = aim(units(function(u) return not u:IsTrade() end), 9, function(u, p)
        return p:IsRevealed(team, false) and Map.PlotDistance(u:GetX(), u:GetY(), p:GetX(), p:GetY()) > 3 and not p:IsMountain() end)
    if not u then return end
    local queued = shift()
    Game.SelectionListMove(p, false, queued, false)
    return name(u) .. " far to " .. spot(p) .. (queued and " queued" or "")
end
function K.explore()
    -- Ruins and camps first, otherwise the edge of the known map.
    local list = units(function(u) return u:CanMove() and not u:IsTrade() and u:GetDomainType() ~= DomainTypes.DOMAIN_AIR end)
    local u, p = aim(list, 4, function(u, p) return p:IsRevealed(team, false) and (p:IsGoody(team) or p:HasBarbarianCamp()) end)
    if not u then
        u, p = aim(units(function(u) return u:CanMove() and u:IsCombatUnit() end), 3, function(u, p)
            return p:IsRevealed(team, false) and not p:IsMountain() and p:GetNumUnits() == 0 and
                #around(p:GetX(), p:GetY(), 2, function(q) return not q:IsRevealed(team, false) end) > 0 end)
    end
    if not u then return end
    Game.SelectionListMove(p, false, false, false)
    return name(u) .. " explores " .. spot(p)
end
function K.attack()
    local u, p = aim(units(function(u) return u:CanMove() and u:IsCombatUnit() and not u:IsRanged() end), 3,
        function(u, p) return hostile(p) end)
    if not u then return end
    if random(2) == 1 then Game.SelectionListMove(p, false, false, false) else push(M.MISSION_MOVE_TO, p:GetX(), p:GetY()) end
    return name(u) .. " attacks " .. spot(p)
end
-- Into a city that is about to fall. What follows is the choice between annexing, puppet and razing.
function K.storm()
    local u, p = aim(units(function(u) return u:CanMove() and u:IsCombatUnit() and not u:IsRanged() end), 5, function(u, p)
        local city = p:GetPlotCity()
        return city and hostile(p) and city:GetDamage() * 2 > city:GetMaxHitPoints()
    end)
    if not u then return end
    Game.SelectionListMove(p, false, false, false)
    return name(u) .. " storms " .. spot(p)
end
function K.ranged()
    local u, p = aim(units(function(u) return u:IsRanged() and u:CanMove() end), 4,
        function(u, p) return u:CanRangeStrikeAt(p:GetX(), p:GetY(), true, true) end)
    if not u then return end
    if u:GetDomainType() == DomainTypes.DOMAIN_AIR then push(M.MISSION_MOVE_TO, p:GetX(), p:GetY())
    else push(M.MISSION_RANGE_ATTACK, p:GetX(), p:GetY()) end
    return name(u) .. " shoots " .. spot(p)
end
function K.swap()
    local u, p = aim(units(function(u) return u:CanMove() end), 2, function(u, p)
        for i = 0, p:GetNumUnits()-1 do
            local v = p:GetUnit(i)
            if v and v ~= u and v:GetOwner() == seat and v:GetDomainType() == u:GetDomainType()
                and v:IsCombatUnit() == u:IsCombatUnit() and v:CanMove() then return true end
        end
    end)
    if not u then return end
    Game.SelectionListMove(p, false, false, false) -- Civ V decides whether they can swap.
    return name(u) .. " swaps at " .. spot(p)
end

-- The targets of the unit panel's other modes, with Civ V's own tests for the button and for the tile.
local modes = {
    route = {M.MISSION_ROUTE_TO, 5, function(u) return u:CanBuildRoute() end, function(u, p) return p:IsRevealed(team, false) and not p:IsWater() and not p:IsMountain() end},
    embark = {M.MISSION_EMBARK, 1, function(u) return u:CanEmbark(u:GetPlot()) end, function(u, p) return u:CanEmbarkOnto(u:GetPlot(), p) end},
    disembark = {M.MISSION_DISEMBARK, 1, function(u) return u:CanDisembark(u:GetPlot()) end, function(u, p) return u:CanDisembarkOnto(p) end},
    rebase = {M.MISSION_REBASE, 9, function(u) return u:GetDomainType() == DomainTypes.DOMAIN_AIR end, function(u, p) return u:CanRebaseAt(u:GetPlot(), p:GetX(), p:GetY()) end},
    sweep = {M.MISSION_AIR_SWEEP, 8, function(u) return u:GetDomainType() == DomainTypes.DOMAIN_AIR end, function(u, p) return p:IsVisible(team, false) and u:CanStartMission(M.MISSION_AIR_SWEEP, p:GetX(), p:GetY()) end},
    airlift = {M.MISSION_AIRLIFT, 12, function(u) return u:CanAirlift(u:GetPlot()) end, function(u, p) return u:CanAirliftAt(u:GetPlot(), p:GetX(), p:GetY()) end},
    paradrop = {M.MISSION_PARADROP, 9, function(u) return u:CanParadrop(u:GetPlot(), false) end, function(u, p) return u:CanParadropAt(u:GetPlot(), p:GetX(), p:GetY()) end},
    nuke = {M.MISSION_NUKE, 8, function(u) return u:CanNuke(u:GetPlot()) end, function(u, p) return u:CanNukeAt(p:GetX(), p:GetY()) end},
}
for kind, mode in pairs(modes) do
    K[kind] = function()
        local u, p = aim(units(mode[3]), mode[2], mode[4])
        if not u then return end
        push(mode[1], p:GetX(), p:GetY(), kind == "route" and shift())
        return name(u) .. " " .. kind .. " " .. spot(p)
    end
end

-- A click that Civ V does not offer, as when the map has changed under the mouse. The game may refuse it, no more.
function K.wrong()
    local u, p = aim(units(), 3, function() return true end)
    if not u then return end
    local kind = pick({"MISSION_SWAP_UNITS", "MISSION_MOVE_TO", "MISSION_RANGE_ATTACK", "MISSION_EMBARK", "MISSION_DISEMBARK", "MISSION_ROUTE_TO",
        "MISSION_REBASE", "MISSION_AIR_SWEEP", "MISSION_AIRLIFT", "MISSION_PARADROP", "MISSION_NUKE", "MISSION_ESTABLISH_TRADE_ROUTE"})
    push(M[kind], p:GetX(), p:GetY(), shift())
    return name(u) .. " " .. kind .. " at " .. spot(p), kind
end
-- A swap for a tile where no unit can change places with this one
function K.badswap()
    local u, p = aim(units(function(u) return u:CanMove() end), 3, function(u, p) return p:GetNumUnits() == 0 end)
    if not u then return end
    push(M.MISSION_SWAP_UNITS, p:GetX(), p:GetY())
    return name(u) .. " swaps with nobody at " .. spot(p)
end

-- Any enabled button of the unit panel. Buttons that only open a target mode are above.
local panels = {
    promote = function(a) return a.SubType == ActionSubTypes.ACTIONSUBTYPE_PROMOTION end,
    build = function(a) return a.SubType == ActionSubTypes.ACTIONSUBTYPE_BUILD end,
    disband = function(a) return a.Type == "COMMAND_DELETE" end,
}
panels.panel = function(a)
    for kind, test in pairs(panels) do if kind ~= "panel" and test(a) then return false end end
    local info = tostring(a.Type)
    return info:match("^MISSION_") or info:match("^COMMAND_") or info:match("^AUTOMATE_") or info:match("^SPECIALIST_")
end
for kind, test in pairs(panels) do
    K[kind] = function()
        local list = units()
        for try = 1, 6 do
            local u = pick(list)
            if not u then return end
            if ProbeSelect(u:GetID()) then
                local able = {}
                for i = 0, #GameInfoActions do
                    local a = GameInfoActions[i]
                    if a and a.Visible and test(a) and Game.CanHandleAction(i) then able[#able+1] = {i, a.Type} end
                end
                local choice = pick(able)
                if choice then
                    Game.HandleAction(choice[1])
                    if kind == "disband" then
                        Game.SelectionListGameNetMessage(MESSAGE.GAMEMESSAGE_DO_COMMAND, CommandTypes.COMMAND_DELETE, -1, -1, 0, false)
                    end
                    return name(u) .. " " .. tostring(choice[2]), tostring(choice[2])
                end
            end
        end
    end
end

-- Cities
local function works(city, item, kind)
    if kind == OrderTypes.ORDER_TRAIN then return city:CanTrain(item, 0, 0) end
    if kind == OrderTypes.ORDER_CONSTRUCT then return city:CanConstruct(item, 0, 0) end
    if kind == OrderTypes.ORDER_CREATE then return city:CanCreate(item, 0, 0) end
    return city:CanMaintain(item)
end
local tables = {{"Units", OrderTypes.ORDER_TRAIN}, {"Buildings", OrderTypes.ORDER_CONSTRUCT},
                {"Projects", OrderTypes.ORDER_CREATE}, {"Processes", OrderTypes.ORDER_MAINTAIN}}
function K.produce()
    local city = pick(cities(function(c) return not c:IsPuppet() end))
    if not city then return end
    local list = {}
    for _, t in ipairs(tables) do
        for _, row in ipairs(rows(t[1], function(row) return works(city, row.ID, t[2]) end)) do list[#list+1] = {t[2], row.ID, row.Type} end
    end
    local item, append = pick(list), random(2) == 1
    if not item then return end
    -- The stock picker replaces or appends. EUI can also insert at the front with Alt.
    local front = random(6) == 1
    Game.CityPushOrder(city, item[1], item[2], front, append and not front, true)
    return item[3] .. (front and " first" or append and " after the others" or "") .. " in " .. city:GetID()
end
function K.queue()
    local city = pick(cities(function(c) return c:GetOrderQueueLength() > 0 end))
    if not city then return end
    local n = city:GetOrderQueueLength()
    local at = random(n) - 1
    if n > 1 and random(2) == 1 then
        at = random(n-1) - 1
        Game.ChmProbeSubmitQueue(city, at, at+1)
        return "swap " .. at .. " in " .. city:GetID()
    end
    Game.ChmProbeSubmitQueue(city, at)
    return "remove " .. at .. " in " .. city:GetID()
end
local function purchase(yield, gold)
    local city = pick(cities())
    if not city then return end
    local list = {}
    for _, row in ipairs(rows("Units", function(row) return city:IsCanPurchase(true, true, row.ID, -1, -1, yield) end)) do list[#list+1] = {true, row} end
    for _, row in ipairs(rows("Buildings", function(row) return city:IsCanPurchase(true, true, -1, row.ID, -1, yield) end)) do list[#list+1] = {false, row} end
    local item = pick(list)
    if not item then return end
    if item[1] then Game.CityPurchaseUnit(city, item[2].ID, yield) else Game.CityPurchaseBuilding(city, item[2].ID, yield) end
    return item[2].Type .. " in " .. city:GetID()
end
function K.buy() return purchase(YieldTypes.YIELD_GOLD) end
function K.faith() return purchase(YieldTypes.YIELD_FAITH) end
function K.plot()
    local city = pick(cities())
    if not city then return end
    local p = pick(around(city:GetX(), city:GetY(), 3, function(p) return city:CanBuyPlotAt(p:GetX(), p:GetY(), false) end))
    if not p then return end
    Game.ChmProbeSubmitPlot(city, p:GetX(), p:GetY())
    return spot(p) .. " for " .. city:GetID()
end
function K.citizen()
    local city = pick(cities(function(c) return not c:IsPuppet() end))
    if not city then return end
    local n = random(5)
    if n == 1 then
        local focus = random(9) - 2
        Game.ChmProbeSubmitCitizen(city, 0, focus)
        return "focus " .. focus .. " in " .. city:GetID(), "focus"
    elseif n == 2 then
        local on = random(2) - 1
        Game.ChmProbeSubmitCitizen(city, 1, on)
        return "avoid growth " .. on .. " in " .. city:GetID(), "avoid"
    elseif n == 3 then
        Game.ChmProbeSubmitCitizen(city, 4, 0)
        return "reset in " .. city:GetID(), "reset"
    end
    local list = {}
    for i = 1, city:GetNumCityPlots()-1 do
        local p = city:GetCityIndexPlot(i)
        if p and p:GetOwner() == seat and city:CanWork(p) or p and p:GetOwner() == seat and p:GetWorkingCity() ~= city then list[#list+1] = i end
    end
    local at = pick(list)
    if not at then return end
    Game.ChmProbeSubmitCitizen(city, 2, at)
    return "tile " .. at .. " in " .. city:GetID(), "tile"
end
function K.specialist()
    local list = {}
    for _, city in ipairs(cities(function(c) return not c:IsPuppet() end)) do
        for row in GameInfo.Buildings() do
            if city:IsHasBuilding(row.ID) then
                if city:GetNumSpecialistsInBuilding(row.ID) > 0 then list[#list+1] = {city, 7, row.ID, "remove " .. row.Type} end
                if city:GetNumSpecialistsAllowedByBuilding(row.ID) > city:GetNumSpecialistsInBuilding(row.ID) then
                    list[#list+1] = {city, 6, row.ID, "assign " .. row.Type}
                end
            end
        end
        if #list > 0 then
            local on = city:IsNoAutoAssignSpecialists()
            list[#list+1] = {city, 5, on and 0 or 1, "manual " .. tostring(not on)}
        end
    end
    local row = pick(list)
    if not row then return end
    Game.ChmProbeSubmitCitizen(row[1], row[2], row[3])
    return row[4] .. " in " .. row[1]:GetID()
end
function K.sell()
    local list = {}
    for _, city in ipairs(cities(function(c) return not c:IsPuppet() end)) do
        for row in GameInfo.Buildings() do
            if city:IsHasBuilding(row.ID) and city:IsBuildingSellable(row.ID) then list[#list+1] = {city, row} end
        end
    end
    local row = pick(list)
    if not row then return end
    Game.ChmProbeSubmitCitizen(row[1], 8, row[2].ID)
    return row[2].Type .. " in " .. row[1]:GetID()
end
function K.task()
    local city = pick(cities())
    if not city then return end
    local list = {{TaskTypes.TASK_SET_AUTOMATED_PRODUCTION, city:IsProductionAutomated() and 0 or 1, "automate"}}
    if city:IsPuppet() then list[#list+1] = {TaskTypes.TASK_ANNEX_PUPPET, 0, "annex"} end
    if city:IsRazing() then list[#list+1] = {TaskTypes.TASK_UNRAZE, 0, "unraze"}
    elseif me:CanRaze(city) then list[#list+1] = {TaskTypes.TASK_RAZE, 0, "raze"} end
    local row = pick(list)
    Game.ChmProbeSubmitCityTask(city:GetID(), row[1], row[2])
    return row[3] .. " " .. city:GetID(), row[3]
end
function K.rename()
    local text = pick({"Town ", "Veni, Vidi ", "\228\184\138\230\181\183 ", "A name that is far too long for any banner "}) .. random(9)
    local unit = random(2) == 1 and pick(units(function(u) return u:GetLevel() > 1 end))
    local owner = unit or pick(cities())
    if not owner then return end
    Game.ChmProbeSubmitName(unit and 1 or 0, owner:GetID(), text)
    return (unit and "unit " or "city ") .. owner:GetID(), unit and "unit" or "city"
end
function K.bombard()
    local city = me:GetCapitalCity()
    if not city or not city:CanRangeStrikeNow() then return end
    local p = pick(around(city:GetX(), city:GetY(), 3, function(p) return city:CanRangeStrikeAt(p:GetX(), p:GetY(), true, true) end))
    if not p then return end
    Game.SelectedCitiesGameNetMessage(MESSAGE.GAMEMESSAGE_DO_TASK, TaskTypes.TASK_RANGED_ATTACK, p:GetX(), p:GetY())
    return "capital at " .. spot(p)
end

-- The empire
function K.research()
    local free = me:GetNumFreeTechs()
    local queued = shift()
    local row = pick(rows("Technologies", function(row)
        return me:CanResearch(row.ID) and (free == 0 or me:CanResearchForFree(row.ID)) end))
    if not row then return end
    Game.ChmProbeSubmitResearch(row.ID, free, -1, queued)
    return row.Type .. (free > 0 and " free" or "") .. (queued and " queued" or "")
end
function K.policy()
    local list = {}
    for _, row in ipairs(rows("PolicyBranchTypes", function(row) return not me:IsPolicyBranchUnlocked(row.ID) and me:CanUnlockPolicyBranch(row.ID) end)) do
        list[#list+1] = {row, false}
    end
    for _, row in ipairs(rows("Policies", function(row) return me:CanAdoptPolicy(row.ID) and not me:IsPolicyBlocked(row.ID) end)) do
        list[#list+1] = {row, true}
    end
    local row = pick(list)
    if not row then return end
    Game.ChmProbeSubmitPolicy(row[1].ID, row[2], true)
    return row[1].Type
end
function K.ideology()
    if not Game.ChmProbePendingIdeology(seat) then
        local wanted = me:GetPublicOpinionPreferredIdeology()
        if wanted < 0 or me:GetPublicOpinionUnhappiness() == 0 or wanted == me:GetLateGamePolicyTree() then return end
        Game.ChmProbeSubmitIdeology(wanted, me:GetLateGamePolicyTree(), me:GetNumPoliciesInBranch(me:GetLateGamePolicyTree()))
        return "change to " .. wanted
    end
    local row = pick(rows("PolicyBranchTypes", function(row) return row.PurchaseByLevel end))
    if not row then return end
    Game.ChmProbeSubmitIdeology(row.ID)
    return row.Type
end
function K.pantheon()
    if not me:CanCreatePantheon(true) then return end
    local list = {}
    for _, id in ipairs(Game.GetAvailablePantheonBeliefs()) do list[#list+1] = id end
    local id = pick(list)
    if not id then return end
    Game.ChmProbeSubmitPantheon(id)
    return GameInfo.Beliefs[id].Type
end
function K.religion()
    local pending = Game.ChmProbePendingReligion(seat)
    if not pending then return end
    local unit = me:GetUnitByID(pending)
    local plot = unit and unit:GetPlot() or Map.GetPlotByIndex(pending)
    if not plot then return end
    local function belief(list) return pick(list) or -1 end
    if me:GetReligionCreatedByPlayer() > 0 then
        local b1, b2 = belief(Game.GetAvailableFollowerBeliefs()), belief(Game.GetAvailableEnhancerBeliefs())
        Game.ChmProbeSubmitEnhancement(me:GetReligionCreatedByPlayer(), b1, b2, plot:GetX(), plot:GetY())
        return "enhance " .. b1 .. " " .. b2, "enhance"
    end
    local taken = {}
    for i = 0, GameDefines.MAX_MAJOR_CIVS-1 do taken[Players[i]:GetReligionCreatedByPlayer()] = true end
    local row = pick(rows("Religions", function(row) return row.ID > 0 and not taken[row.ID] end))
    if not row then return end
    local pantheon = me:GetBeliefInPantheon()
    local b1 = pantheon >= 0 and pantheon or belief(Game.GetAvailablePantheonBeliefs())
    local b2, b3 = belief(Game.GetAvailableFounderBeliefs()), belief(Game.GetAvailableFollowerBeliefs())
    Game.ChmProbeSubmitReligion(row.ID, b1, b2, b3, -1, plot:GetX(), plot:GetY())
    return "found " .. row.Type .. " " .. b1 .. " " .. b2 .. " " .. b3, "found"
end
function K.person()
    if me:GetNumFreeGreatPeople() == 0 and me:GetNumMayaBoosts() == 0 then return end
    local maya = me:GetNumFreeGreatPeople() == 0
    local row = pick(rows("Units", function(row) return row.Special == "SPECIALUNIT_PEOPLE" and me:CanTrain(row.ID, true, true, true, false) end))
    if not row then return end
    Game.ChmProbeSubmitGreatPerson(seat, row.ID, maya)
    return row.Type
end
function K.choice()
    local unit, plot = Game.ChmProbePendingUnitChoice(seat, ButtonPopupTypes.BUTTONPOPUP_CHOOSE_GOODY_HUT_REWARD)
    if unit then
        local row = pick(rows("GoodyHuts", function(row) return me:CanGetGoody(Map.GetPlotByIndex(plot), row.ID, me:GetUnitByID(unit)) end))
        if not row then return end
        Game.ChmProbeSubmitGoody(unit, plot, row.ID)
        return "ruin " .. row.Type, "goody"
    end
    local original
    unit, original = Game.ChmProbePendingUnitChoice(seat, ButtonPopupTypes.BUTTONPOPUP_RETURN_CIVILIAN)
    if unit then
        local back = random(2) == 1
        Game.ChmProbeSubmitReturnCivilian(unit, original, back)
        return "civilian " .. unit .. " back " .. tostring(back), "civilian"
    end
    local dig = me:GetNextDigCompletePlot()
    if dig then
        local n = random(4)
        Game.ChmProbeSubmitArchaeology(dig:GetPlotIndex(), n)
        return "dig " .. dig:GetPlotIndex() .. " " .. n, "dig"
    end
    for _, city in ipairs(cities(function(c) return Game.ChmProbeCapturePending(c) end)) do
        local action = random(4) - 1
        Game.ChmProbeSubmitCapture(city, action)
        return "city " .. city:GetID() .. " " .. ({"annex", "puppet", "raze", "liberate"})[action+1], "capture"
    end
end
function K.spy()
    local list = {}
    for _, spy in ipairs(me:GetEspionageSpies()) do list[#list+1] = spy end
    local spy = pick(list)
    if not spy then return end
    local targets = {{-1, -1, false}}
    for _, v in ipairs(me:GetAvailableSpyRelocationCities(spy.AgentID)) do
        targets[#targets+1] = {v.PlayerID, v.CityID, false}
        if v.PlayerID ~= seat and v.PlayerID < GameDefines.MAX_MAJOR_CIVS then targets[#targets+1] = {v.PlayerID, v.CityID, true} end
    end
    local t = pick(targets)
    Game.ChmProbeSubmitSpy(seat, spy.AgentID, t[1], t[2], t[3])
    return "spy " .. spy.AgentID .. " to player " .. t[1] .. " city " .. t[2] .. (t[3] and " as diplomat" or "")
end
function K.steal()
    for _, rival in ipairs(rivals(function(i) return me:GetNumTechsToSteal(i) > 0 end)) do
        local row = pick(rows("Technologies", function(row)
            return Teams[Players[rival]:GetTeam()]:IsHasTech(row.ID) and me:CanResearch(row.ID) end))
        if row then
            Game.ChmProbeSubmitResearch(row.ID, 0, rival, false)
            return row.Type .. " from " .. rival
        end
    end
end

function K.league()
    local league = Game.GetActiveLeague()
    if not league then return end
    if league:CanPropose(seat) then
        local list = {}
        for _, p in ipairs(league:GetInactiveResolutions()) do
            local row = GameInfo.Resolutions[p.Type]
            local choices = league:GetChoicesForDecision(GameInfo.ResolutionDecisions[row.ProposerDecision].ID, seat)
            if #choices == 0 then choices[1] = -1 end
            for _, choice in ipairs(choices) do
                if league:CanProposeEnact(row.ID, seat, choice) then list[#list+1] = {0, row.ID, choice, row.Type} end
            end
        end
        for _, row in ipairs(league:GetActiveResolutions()) do
            if league:CanProposeRepeal(row.ID, seat) then list[#list+1] = {1, row.ID, -1, "repeal " .. row.ID} end
        end
        local item = pick(list)
        if not item then return end
        Game.ChmProbeSubmitProposal(league:GetID(), seat, item[1], item[2], item[3])
        return "propose " .. item[4], "propose"
    elseif league:IsInSession() and league:CanVote(seat) then
        local votes, ballot = league:GetRemainingVotesForMember(seat), {-1, 0, -1, 0}
        for n, p in ipairs(league:GetEnactProposals()) do
            if n <= 2 and votes > 0 then
                local share = random(votes + 1) - 1
                ballot[2*n-1], ballot[2*n] = p.ID, random(2) == 1 and share or -share
                votes = votes - share
            end
        end
        if ballot[2] == 0 then ballot = {ballot[3], ballot[4], -1, 0} end
        if ballot[4] == 0 then ballot[3] = -1 end
        if ballot[2] == 0 then ballot[1] = -1 end
        Game.ChmProbeSubmitBallot(league:GetID(), seat, votes, unpack(ballot))
        return "vote " .. table.concat(ballot, " ") .. " keeping " .. votes, "vote"
    end
end

-- Diplomacy
function K.war()
    local list = rivals(function(i) return not Teams[team]:IsAtWar(Players[i]:GetTeam()) end)
    for _, i in ipairs(minors(function(p) return not Teams[team]:IsAtWar(p:GetTeam()) end)) do list[#list+1] = i end
    local rival = pick(list)
    if not rival then return end
    Game.ChmProbeSubmitWar(Players[rival]:GetTeam())
    return "on player " .. rival, rival < Game.ChmProbeSeats() and "player" or "city-state"
end
function K.minorpeace()
    local rival = pick(minors(function(p) return Teams[team]:IsAtWar(p:GetTeam()) end))
    if not rival then return end
    Game.ChmProbeSubmitWar(Players[rival]:GetTeam(), false)
    return "with " .. rival
end
function K.denounce()
    local rival = pick(rivals())
    if not rival then return end
    Game.ChmProbeSubmitDenounce(rival, true)
    return "player " .. rival
end
local trade = Game.ChmProbeTradeFixture and Game.ChmProbeTradeFixture()
function K.deal()
    local rival = pick(rivals())
    if not rival or not trade then return end
    local long, treaty = Game.GetDealDuration(), Game.GetPeaceDuration()
    local war = Teams[team]:IsAtWar(Players[rival]:GetTeam())
    trade:ClearItems()
    trade:SetFromPlayer(seat)
    trade:SetToPlayer(rival)
    local what = {}
    if war then
        trade:AddPeaceTreaty(seat, treaty)
        trade:AddPeaceTreaty(rival, treaty)
        what[1] = "peace"
    elseif random(4) == 1 then
        trade:AddDeclarationOfFriendship(seat)
        trade:AddDeclarationOfFriendship(rival)
        what[1] = "friendship"
    end
    if #what == 0 or random(3) == 1 then
        for _ = 1, random(3) do
            local from = random(2) == 1 and seat or rival
            local to = from == seat and rival or seat
            local n = random(9)
            local function can(kind, a, b, c) return trade:IsPossibleToTradeItem(from, to, kind, a or -1, b or -1, c or -1) end
            local T = TradeableItems
            if n <= 2 and can(T.TRADE_ITEM_GOLD, 1) then
                local gold = random(math.max(1, math.min(200, Players[from]:GetGold())))
                trade:RemoveByType(T.TRADE_ITEM_GOLD, from)
                trade:AddGoldTrade(from, gold)
                what[#what+1] = from .. " " .. gold .. " gold"
            elseif n == 3 and can(T.TRADE_ITEM_GOLD_PER_TURN, 1, long) then
                trade:RemoveByType(T.TRADE_ITEM_GOLD_PER_TURN, from)
                trade:AddGoldPerTurnTrade(from, 1, long)
                what[#what+1] = from .. " 1 per turn"
            elseif n <= 5 then
                local row = pick(rows("Resources", function(row) return can(T.TRADE_ITEM_RESOURCES, row.ID, 1) end))
                if row then
                    trade:AddResourceTrade(from, row.ID, 1, long)
                    what[#what+1] = from .. " " .. row.Type
                end
            elseif n == 6 and can(T.TRADE_ITEM_ALLOW_EMBASSY, long) then
                trade:AddAllowEmbassy(from)
                what[#what+1] = from .. " embassy"
            elseif n == 7 and can(T.TRADE_ITEM_OPEN_BORDERS, long) then
                trade:AddOpenBorders(from, long)
                what[#what+1] = from .. " borders"
            elseif n == 8 and can(T.TRADE_ITEM_RESEARCH_AGREEMENT, long) then
                trade:AddResearchAgreement(seat, long)
                trade:AddResearchAgreement(rival, long)
                what[#what+1] = "research"
            elseif n == 9 and can(T.TRADE_ITEM_DEFENSIVE_PACT, long) then
                trade:AddDefensivePact(seat, long)
                trade:AddDefensivePact(rival, long)
                what[#what+1] = "pact"
            end
        end
    end
    if #what == 0 then return end
    Game.ChmProbeSubmitDeal(seat, rival, 0, trade)
    return "offer " .. table.concat(what, " + ")
end
function K.answer()
    if not trade then return end
    for _, rival in ipairs(rivals()) do
        local mine, theirs
        for a, b, last in Game.ChmProbeDealStatus(seat):gmatch("%[(%d+),(%d+),(%-?%d+)") do
            if last == "-1" and tonumber(a) == seat and tonumber(b) == rival then mine = true end
            if last == "-1" and tonumber(a) == rival and tonumber(b) == seat then theirs = true end
        end
        if mine or theirs then
            local action = theirs and random(3) or 3
            if action == 3 and not mine then action = 1 end
            Game.ChmProbeTradeFixture(action == 3 and seat or rival, action == 3 and rival or seat)
            Game.ChmProbeSubmitDeal(seat, rival, action, trade)
            local verb = ({"accept", "decline", "withdraw"})[action]
            return verb .. " " .. rival, verb
        end
    end
end
function K.minor()
    local minor = pick(minors(function(p) return not Teams[team]:IsAtWar(p:GetTeam()) end))
    if not minor then return end
    local p, n = Players[minor], random(6)
    if n == 1 then
        local gold = pick({GameDefines.MINOR_GOLD_GIFT_SMALL, GameDefines.MINOR_GOLD_GIFT_MEDIUM, GameDefines.MINOR_GOLD_GIFT_LARGE})
        if me:GetGold() < gold then return end
        Game.DoMinorGoldGift(minor, gold)
        return "gift " .. gold .. " to " .. minor, "gold"
    elseif n == 2 then
        local on = p:CanMajorStartProtection(seat)
        if not on and not p:CanMajorWithdrawProtection(seat) then return end
        Game.DoMinorPledgeProtection(seat, minor, on)
        return (on and "protect " or "stop protecting ") .. minor, "pledge"
    elseif n == 3 then
        if not p:CanMajorBullyGold(seat) then return end
        Game.DoMinorBullyGold(seat, minor)
        return "tribute from " .. minor, "tribute"
    elseif n == 4 then
        if not p:CanMajorBullyUnit(seat) then return end
        Game.DoMinorBullyUnit(seat, minor)
        return "worker from " .. minor, "worker"
    elseif n == 5 then
        if not p:CanMajorBuyout(seat) then return end
        Game.DoMinorBuyout(seat, minor)
        return "buy " .. minor, "buyout"
    end
    local u = pick(units(function(u) return u:CanDistanceGift(minor) end))
    if not u then return end
    Game.ChmProbeSubmitUnitGift(seat, minor, u:GetID())
    return name(u) .. " to " .. minor, "unit"
end
function K.trade()
    local u = pick(units(function(u) return u:IsTrade() and u:CanMakeTradeRoute(u:GetPlot()) end))
    if not u then return end
    local list = {}
    for _, goal in ipairs(me:GetPotentialInternationalTradeRouteDestinations(u)) do list[#list+1] = goal end
    local goal = pick(list)
    if not goal then return end
    assert(ProbeSelect(u:GetID()))
    push(M.MISSION_ESTABLISH_TRADE_ROUTE, Map.GetPlot(goal.X, goal.Y):GetPlotIndex(), goal.TradeConnectionType)
    return name(u) .. " to " .. goal.X .. "," .. goal.Y .. " kind " .. goal.TradeConnectionType
end
function K.home()
    local u = pick(units(function(u) return u:IsTrade() end))
    if not u then return end
    local list = {}
    for _, v in ipairs(me:GetPotentialTradeUnitNewHomeCity(u)) do list[#list+1] = v end
    local v = pick(list)
    if not v then return end
    assert(ProbeSelect(u:GetID()))
    push(M.MISSION_CHANGE_TRADE_UNIT_HOME_CITY, v.X, v.Y)
    return name(u) .. " to " .. v.X .. "," .. v.Y
end

-- The cards
function K.pick()
    local hand = Game.ChmGetDraft and Game.ChmGetDraft(seat, true)
    if not hand or hand.locked ~= 0 then return end
    local slot = random(#hand.slots)
    if random(3) == 1 and not hand.slots[slot].rerolled then
        Game.ChmSubmitReroll(hand.round, slot, hand.revision)
        return "reroll " .. slot .. " of round " .. hand.round, "reroll"
    end
    Game.ChmSubmitPick(hand.round, slot, hand.revision)
    return "pick " .. slot .. " of round " .. hand.round, "pick"
end
function K.use()
    if not Game.ChmCanUse then return end
    local seen, list = {}, {}
    for _, event in ipairs(Game.ChmGetHistory()) do
        if event.player == seat and event.card > 0 and not seen[event.card] then seen[event.card] = true end
    end
    for card in pairs(seen) do list[#list+1] = card end
    table.sort(list)
    local card = pick(list)
    if not card then return end
    -- Targets are units, cities, tiles or nothing. Ask the core which one it accepts.
    local targets = {-1, 0}
    for _, u in ipairs(units()) do targets[#targets+1] = u:GetID() end
    for _, c in ipairs(cities()) do targets[#targets+1] = c:GetID(); targets[#targets+1] = c:Plot():GetPlotIndex() end
    for _ = 1, 30 do targets[#targets+1] = random(Map.GetNumPlots()) - 1 end
    local able = {}
    for _, target in ipairs(targets) do for option = -1, 2 do
        if Game.ChmCanUse(card, target, option) then able[#able+1] = {target, option} end
    end end
    local use = pick(able)
    if not use then return end
    Game.ChmSubmitUse(card, use[1], use[2], Game.ChmGetUseRevision(seat))
    return "card " .. card .. " on " .. use[1] .. " option " .. use[2], tostring(card)
end

function K.done()
    Game.DoControl(G.CONTROL_ENDTURN)
    return "End Turn"
end
function K.force()
    for id, info in pairs(GameInfoActions) do
        if info.ControlType == G.CONTROL_FORCEENDTURN and info.ShiftDown then ProbeShiftEnter(info.HotKeyVal) break end
    end
    return "Shift+Enter"
end
function K.takeback()
    if not Game.ChmProbeTurnEnded() then return end
    Game.ChmProbeReopenTurn()
    return "take End Turn back"
end

-- Whatever stops End Turn now, in the order Civ V asks for it.
local acted
function K.settle()
    local blocker = me:GetEndTurnBlockingType()
    local B = EndTurnBlockingTypes
    local hand = Game.ChmGetDraft and Game.ChmGetDraft(seat)
    if hand and hand.locked == 0 then acted = "pick"; return K.pick() end
    local kind = ({[B.ENDTURN_BLOCKING_PRODUCTION or -9]="produce", [B.ENDTURN_BLOCKING_RESEARCH or -9]="research",
        [B.ENDTURN_BLOCKING_FREE_TECH or -9]="research", [B.ENDTURN_BLOCKING_POLICY or -9]="policy",
        [B.ENDTURN_BLOCKING_FREE_POLICY or -9]="policy", [B.ENDTURN_BLOCKING_UNIT_PROMOTION or -9]="promote",
        [B.ENDTURN_BLOCKING_FOUND_PANTHEON or -9]="pantheon", [B.ENDTURN_BLOCKING_FOUND_RELIGION or -9]="religion",
        [B.ENDTURN_BLOCKING_ENHANCE_RELIGION or -9]="religion", [B.ENDTURN_BLOCKING_CHOOSE_IDEOLOGY or -9]="ideology",
        [B.ENDTURN_BLOCKING_FREE_ITEMS or -9]="person", [B.ENDTURN_BLOCKING_MAYA_LONG_COUNT or -9]="person",
        [B.ENDTURN_BLOCKING_LEAGUE_CALL_FOR_PROPOSALS or -9]="league", [B.ENDTURN_BLOCKING_LEAGUE_CALL_FOR_VOTES or -9]="league",
        [B.ENDTURN_BLOCKING_STEAL_TECH or -9]="steal", [B.ENDTURN_BLOCKING_CHOOSE_ARCHAEOLOGY or -9]="choice"})[blocker]
    -- A captured city, a ruin or a dig asks first, in its own window. Until then the new city takes no production.
    local what = K.choice()
    if what then acted = "choice"; return what end
    if kind then
        acted = kind
        if kind == "produce" then
            for c in me:Cities() do
                if c:GetOrderQueueLength() == 0 and not c:IsPuppet() then
                    for _, t in ipairs(tables) do
                        local row = pick(rows(t[1], function(row) return works(c, row.ID, t[2]) end))
                        if row then Game.CityPushOrder(c, t[2], row.ID, false, false, true); return row.Type .. " in " .. c:GetID() end
                    end
                end
            end
        elseif kind == "promote" then
            for _, u in ipairs(units(function(u) return u:IsPromotionReady() end)) do
                assert(ProbeSelect(u:GetID()))
                for i = 0, #GameInfoActions do
                    local a = GameInfoActions[i]
                    if a and a.SubType == ActionSubTypes.ACTIONSUBTYPE_PROMOTION and Game.CanHandleAction(i) then
                        Game.HandleAction(i)
                        return name(u) .. " " .. tostring(a.Type)
                    end
                end
            end
        end
        return K[kind]()
    end
    what = K.person() -- A prepared position has no notification for it.
    if what then acted = "person"; return what end
    local ready = units(function(u) return u:IsReadyToMove() end)
    local u = ready[1]
    if u then
        -- Shift+Enter leaves the rest without orders. Otherwise some units do something first.
        if random(6) == 1 then acted = "force"; return K.force() end
        if random(3) == 1 then
            local kind = pick({"attack", "ranged", "explore", "build", "panel", "move", "far", "trade", "embark", "swap"})
            what = K[kind]()
            if what then acted = kind; return what end
            u = units(function(u) return u:IsReadyToMove() end)[1]
        end
        -- Two units of a kind on one tile cannot stay. One of them has to leave.
        if not u:CanStartMission(M.MISSION_SKIP, -1, -1) then acted = "move"; return K.move("move", u) end
        assert(ProbeSelect(u:GetID()))
        push(M.MISSION_SKIP, -1, -1)
        return "skip " .. name(u)
    end
    if blocker >= 0 then return "blocked by " .. blocker, "blocked" end
    acted = "done"
    return K.done()
end

-- A crowded position for a new save: two players of one era with cities, armies, money and choices.
local function arrange(era, salt)
    current = salt
    for _ = 1, 3 do random(9) end
    local count = {}
    local function known(tech) return tech == nil or GameInfo.Eras[GameInfo.Technologies[tech].Era].ID <= era end
    local function recent(tech) return tech ~= nil and known(tech) and GameInfo.Eras[GameInfo.Technologies[tech].Era].ID >= era - 1 end
    local function free(p, water)
        return p:GetNumUnits() == 0 and not p:IsCity() and not p:IsMountain() and p:IsWater() == water and p:GetFeatureType() ~= G.FEATURE_ICE
    end
    local function place(owner, kind, center, range, water)
        local p = pick(around(center:GetX(), center:GetY(), range, function(p)
            return free(p, water) and (p:GetOwner() == -1 or p:GetOwner() == owner or Teams[owner]:IsAtWar(p:GetOwner()))
                and (water or p:GetArea() == center:GetArea()) end))
        local u = p and Players[owner]:InitUnit(kind, p:GetX(), p:GetY())
        if u then count[#count+1] = GameInfo.Units[kind].Type end
        return u
    end
    local standard = {}
    for row in GameInfo.UnitClasses() do standard[row.DefaultUnit] = true end
    local function kinds(test) return rows("Units", function(row) return standard[row.Type] and test(row) end) end

    local majors = Game.ChmProbeSeats()
    for t = 0, majors-1 do for row in GameInfo.Technologies() do
        if known(row.Type) then Teams[t]:SetHasTech(row.ID, true, t, false) end
    end end
    Teams[0]:Meet(1, true)
    for i = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
        local p = Players[i]
        if p and p:IsAlive() then
            local at = p:GetStartingPlot()
            if at and p:GetNumCities() == 0 and not at:IsCity() then p:InitCity(at:GetX(), at:GetY()) end
            for t = 0, majors-1 do Teams[t]:Meet(p:GetTeam(), true) end
        end
    end
    local war = random(3) > 1
    if war then Teams[0]:DeclareWar(1, false) end

    local land = kinds(function(row) return row.Combat > 0 and row.Domain == "DOMAIN_LAND" and (recent(row.PrereqTech) or era == 0 and row.PrereqTech == nil) end)
    local ships = kinds(function(row) return row.Combat > 0 and row.Domain == "DOMAIN_SEA" and recent(row.PrereqTech) end)
    local planes = kinds(function(row) return row.Domain == "DOMAIN_AIR" and recent(row.PrereqTech) end)
    local people = kinds(function(row) return row.Special == "SPECIALUNIT_PEOPLE" end)
    local quiet = {"UNIT_WORKER", "UNIT_WORKER", "UNIT_SETTLER"}
    if era >= 1 then quiet[#quiet+1] = "UNIT_MISSIONARY" end
    if era >= 4 then quiet[#quiet+1] = "UNIT_ARCHAEOLOGIST" end
    local front = Players[random(2)-1]:GetCapitalCity():Plot()
    for i = 0, majors-1 do
        local p = Players[i]
        local home = p:GetCapitalCity():Plot()
        p:ChangeGold(500 * era + random(1500))
        p:SetFaith(random(400 + 400 * era))
        p:ChangeJONSCulture(random(200 + 400 * era))
        for _ = 1, 1 + random(2) do
            local site = pick(around(home:GetX(), home:GetY(), 8, function(q)
                return free(q, false) and p:CanFound(q:GetX(), q:GetY()) end))
            if site then p:InitCity(site:GetX(), site:GetY()) end
        end
        for c in p:Cities() do
            c:SetPopulation(2 + random(4 + 2 * era), true)
            for row in GameInfo.Buildings() do
                local class = GameInfo.BuildingClasses[row.BuildingClass]
                if known(row.PrereqTech) and row.Cost > 0 and class.DefaultBuilding == row.Type and class.MaxGlobalInstances == -1
                    and class.MaxPlayerInstances == -1 and random(3) == 1 and c:CanConstruct(row.ID, 0, 1) then c:SetNumRealBuilding(row.ID, 1) end
            end
            for n = 1, c:GetNumCityPlots()-1 do
                local q = c:GetCityIndexPlot(n)
                if q and n <= 18 and q:GetOwner() == -1 and random(2) == 1 then q:SetOwner(i, c:GetID()) end
                if q and q:GetOwner() == i and not q:IsWater() and not q:IsMountain() and not q:IsCity() and random(3) == 1 then
                    local farm = q:IsHills() and G.IMPROVEMENT_MINE or G.IMPROVEMENT_FARM
                    if q:GetFeatureType() == -1 and q:GetResourceType(-1) == -1 then q:SetImprovementType(farm) end
                end
            end
        end
        for _ = 1, 5 + era do
            local row = pick(land)
            local center = random(5) > 2 and front or home
            local u = row and place(i, row.ID, center, center == front and 4 or 3, false)
            if u then
                local fate = random(6)
                if fate == 1 then u:SetDamage(u:GetMaxHitPoints() - 1 - random(20), -1)
                elseif fate == 2 then u:ChangeExperience(30)
                elseif fate == 3 then u:SetMoves(0) end
            end
        end
        for _, kind in ipairs(quiet) do place(i, G[kind], home, 3, false) end
        if era >= 1 then
            p:InitUnit(G.UNIT_CARAVAN, home:GetX(), home:GetY())
            p:InitUnit(p:GetCapitalCity():IsCoastal(10) and G.UNIT_CARGO_SHIP or G.UNIT_CARAVAN, home:GetX(), home:GetY())
        end
        if era >= 2 and random(2) == 1 then
            local first = function(list) return list[random(#list)] end
            local belief = {first(Game.GetAvailablePantheonBeliefs()), first(Game.GetAvailableFounderBeliefs()), first(Game.GetAvailableFollowerBeliefs())}
            Game.FoundReligion(i, i + 2, nil, belief[1], belief[2], belief[3], -1, p:GetCapitalCity())
            for c in p:Cities() do c:AdoptReligionFully(i + 2) end
            p:SetFaith(2000)
        elseif era >= 1 then
            p:InitUnit(G.UNIT_PROPHET, home:GetX(), home:GetY()) -- to found one
        end
        if era >= 6 then
            for c in p:Cities() do c:SetNumRealBuilding(G.BUILDING_AIRPORT, 1) end
            p:InitUnit(G.UNIT_PARATROOPER, home:GetX(), home:GetY())
        end
        for _ = 1, 2 do local row = pick(people); place(i, row.ID, home, 3, false) end
        -- Two units at the shore, to embark
        for _, kind in ipairs({G.UNIT_WORKER, G.UNIT_WARRIOR}) do
            local shore = pick(around(home:GetX(), home:GetY(), 7, function(q) return free(q, false) and q:IsCoastalLand() end))
            if shore then place(i, kind, shore, 0, false) end
        end
        for _ = 1, 3 do local row = pick(ships); if row then place(i, row.ID, random(2) == 1 and home or front, 6, true) end end
        for _ = 1, 3 do
            local row = pick(planes)
            if row then p:InitUnit(row.ID, home:GetX(), home:GetY()); count[#count+1] = row.Type end
        end
        for _, row in ipairs(rows("Resources", function(row) return row.ResourceClassType == "RESOURCECLASS_MODERN" or row.ResourceClassType == "RESOURCECLASS_RUSH" end)) do
            p:ChangeNumResourceTotal(row.ID, 8)
        end
        local luxury = pick(rows("Resources", function(row) return row.ResourceClassType == "RESOURCECLASS_LUXURY" end))
        p:ChangeNumResourceTotal(luxury.ID, 2)
        if random(3) == 1 then p:ChangeGoldenAgeTurns(random(4)) end
        if random(3) == 1 then p:SetNumFreeGreatPeople(1) end
        if era >= 2 and random(3) == 1 then p:SetNumFreePolicies(1) end
    end
    -- One city of each player is about to fall, with a rival's army at its walls.
    if war then
        for i = 0, majors-1 do
            local weak = pick((function() local out = {} for c in Players[i]:Cities() do if not c:IsCapital() then out[#out+1] = c end end return out end)())
            if weak then
                weak:SetDamage(weak:GetMaxHitPoints() - 1)
                for _ = 1, 3 do local row = pick(land); if row then place(1-i, row.ID, weak:Plot(), 2, false) end end
            end
        end
    end
    local wild = place(GameDefines.BARBARIAN_PLAYER, G.UNIT_WARRIOR, front, 4, false)
    return string.format('{"era":%d,"war":%s,"units":"%s","barbarian":%s}', era, tostring(war), table.concat(count, " "), tostring(wild ~= nil))
end

function DuelRequest(text, state)
    local era, salt = text:match("^duel view position (%d) (%d+)$")
    if era then return arrange(tonumber(era), tonumber(salt)) end
    local card, round = text:match("^duel view grant (%d+) (%d)$")
    if card then return tostring(Game.ChmProbeScientistFixture(tonumber(card), tonumber(round))) end
    local kind, seed = text:match("^duel view random (%a+) (%d+)$")
    if not kind then
        if text ~= "duel view held" then return old(text, state) end
        seat = Game.GetActivePlayer()
        me = Players[seat]
        return string.format('{"order":[%s],"turn":[%s],"ended":%s,"blocker":%d,"active":%s,"alive":%s,"at":%d}',
            table.concat({Game.ChmProbeOrder(seat)}, ","), table.concat({Game.ChmProbeTurnOrder()}, ","),
            tostring(Game.ChmProbeTurnEnded()), me:GetEndTurnBlockingType(), tostring(me:IsTurnActive()), tostring(me:IsAlive()), Game.GetGameTurn())
    end
    seat = Game.GetActivePlayer()
    me, team, current, notices = Players[seat], Players[seat]:GetTeam(), tonumber(seed), {}
    for _ = 1, 3 do random(9) end
    acted = kind
    local good, what, detail = pcall(assert(K[kind], kind))
    local order = {Game.ChmProbeOrder(seat)}
    if #order == 0 then order = {Game.ChmProbeTurnOrder()} end
    return string.format('{"kind":"%s","as":"%s","%s":%s,"detail":%s,"order":[%s],"notices":[%s],"sent":%d}', kind, acted, good and "what" or "error",
        what and '"' .. tostring(what):gsub('[\\"\n]', "?") .. '"' or "null", detail and '"' .. tostring(detail) .. '"' or "null",
        table.concat(order, ","), table.concat(notices, ","), ProbeNativeSends())
end
end
