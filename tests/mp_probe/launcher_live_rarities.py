# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Run each uncommon one-step mission once: airlift, sweep, plunder, port, fleet repair, goods, tour and purchase."""
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import play
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL


class Rarities(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local old = DuelRequest
    local T = GameInfoTypes
    local function distance(a, b) return Map.PlotDistance(a:GetX(), a:GetY(), b:GetX(), b:GetY()) end
    local function open(plot)
        return not plot:IsMountain() and not plot:IsGoody() and plot:GetNumUnits() == 0 and not plot:IsCity()
    end
    local function plots(accept)
        local rows = {}
        for i = 0, Map.GetNumPlots()-1 do
            local plot = Map.GetPlotByIndex(i)
            if accept(plot) then rows[#rows+1] = plot end
        end
        return rows
    end
    local function ports()
        return plots(function(plot)
            if plot:GetOwner() ~= -1 or not plot:IsCoastalLand() or not open(plot) then return false end
            for i = 0, GameDefines.MAX_CIV_PLAYERS-1 do
                for city in Players[i]:Cities() do
                    if distance(city:Plot(), plot) < 4 then return false end
                end
            end
            return true
        end)
    end
    local function around(center, accept)
        for direction = 0, 5 do
            local plot = Map.PlotDirection(center:GetX(), center:GetY(), direction)
            if plot and open(plot) and accept(plot) then return plot end
        end
    end
    local function found(owner, plot)
        local city = Players[owner]:InitCity(plot:GetX(), plot:GetY())
        city:SetNumRealBuilding(T.BUILDING_AIRPORT, 1)
        return plot
    end
    local function minors()
        local rows = {}
        for i = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
            local minor = Players[i]
            if minor:IsAlive() and minor:IsMinorCiv() and minor:GetCapitalCity() then rows[#rows+1] = minor end
        end
        return rows
    end
    local function unit(owner, kind, plot)
        return Players[owner]:InitUnit(T["UNIT_" .. kind], plot:GetX(), plot:GetY())
    end
    local function city(owner, index)
        local n = 0
        for c in Players[owner]:Cities() do
            if not c:IsCapital() then
                if n == index then return c:Plot() end
                n = n + 1
            end
        end
    end

    -- Two more ports per seat. The first pair stands within fighter range.
    function RaritiesPorts()
        for i = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
            local minor = Players[i]
            if minor:IsAlive() and minor:IsMinorCiv() then
                local start = minor:GetStartingPlot()
                if not minor:GetCapitalCity() then minor:InitCity(start:GetX(), start:GetY()) end
                for seat = 0, 1 do Teams[Players[seat]:GetTeam()]:Meet(minor:GetTeam(), true) end
            end
        end
        local sites = ports()
        for _, a in ipairs(sites) do
            for _, b in ipairs(sites) do
                if distance(a, b) >= 4 and distance(a, b) <= 8 then
                    found(0, a)
                    found(1, b)
                    found(0, ports()[1])
                    found(1, ports()[1])
                    return
                end
            end
        end
        error("No pair of ports")
    end

    local function route()
        local p = Players[0]
        for _, tech in ipairs{"TECH_ANIMAL_HUSBANDRY", "TECH_SAILING"} do
            Teams[p:GetTeam()]:SetHasTech(T[tech], true, 0, false)
        end
        for home in p:Cities() do
            for _, kind in ipairs{"CARAVAN", "CARGO_SHIP"} do
                local trader = unit(0, kind, home:Plot())
                for _, goal in ipairs(p:GetPotentialInternationalTradeRouteDestinations(trader)) do
                    local target = Map.GetPlot(goal.X, goal.Y)
                    if Players[target:GetOwner()]:IsMinorCiv() then
                        return string.format("[%d,%d,%d,%d]", trader:GetID(), home:Plot():GetPlotIndex(),
                            target:GetPlotIndex(), goal.TradeConnectionType)
                    end
                end
                trader:Kill(false, -1)
            end
        end
        error("No trade route")
    end

    local function rarities()
        local rows = {}
        local function add(seat, name, actor, target)
            local mission = T["MISSION_" .. name]
            local x, y = target and target:GetX() or -1, target and target:GetY() or -1
            assert(actor:CanStartMission(mission, x, y), name .. " " .. seat)
            rows[#rows+1] = string.format('{"seat":%d,"name":"%s","unit":%d,"mission":%d,"origin":%d,"target":%d,"x":%d,"y":%d}',
                seat, name, actor:GetID(), mission, actor:GetPlot():GetPlotIndex(), target and target:GetPlotIndex() or -1, x, y)
        end
        Teams[0]:Meet(1, true)
        Teams[0]:DeclareWar(1, false)
        for i = 0, 1 do
            local a, b = city(i, 0), city(i, 1)
            add(i, "AIRLIFT", unit(i, "INFANTRY", a), b)
            add(i, "CHANGE_ADMIRAL_PORT", unit(i, "GREAT_ADMIRAL", a), b)
            local dock = assert(around(a, function(plot) return plot:IsWater() end), "No dock")
            local ship = unit(i, "DESTROYER", dock)
            ship:SetDamage(60)
            add(i, "REPAIR_FLEET", unit(i, "GREAT_ADMIRAL", a))
            local patrol = unit(1-i, "FIGHTER", city(1-i, 0))
            assert(patrol:CanAirPatrol(patrol:GetPlot()))
            ProbeMission(patrol:GetID(), T.MISSION_AIRPATROL, -1, -1, 1-i)
            add(i, "AIR_SWEEP", unit(i, "FIGHTER", a), a)
            local stage = assert(around(city(1-i, 1), function(plot)
                return not plot:IsWater() and plot:GetOwner() == 1-i
            end), "No stage")
            add(i, "ONE_SHOT_TOURISM", unit(i, "MUSICIAN", stage))
            for _, minor in ipairs(minors()) do
                local shore = around(minor:GetCapitalCity():Plot(), function(plot) return plot:IsWater() end)
                if shore then
                    add(i, "SELL_EXOTIC_GOODS", unit(i, "PORTUGUESE_NAU", shore))
                    break
                end
            end
        end
        local trader
        for u in Players[0]:Units() do
            if u:IsTrade() and not u:GetPlot():IsCity() then trader = u:GetPlot() end
        end
        assert(trader, "No trade unit to plunder")
        add(1, "PLUNDER_TRADE_ROUTE", unit(1, trader:IsWater() and "DESTROYER" or "INFANTRY", trader))
        for _, minor in ipairs(minors()) do
            local land = around(minor:GetCapitalCity():Plot(), function(plot) return not plot:IsWater() end)
            if land then
                add(0, "BUY_CITY_STATE", unit(0, "VENETIAN_MERCHANT", land))
                break
            end
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end

    -- Everything these missions touch which the ordinary seat view leaves out.
    local function facts()
        local rows = {}
        for i = 0, 1 do
            local p = Players[i]
            local units, cities = {}, {}
            for u in p:Units() do
                units[#units+1] = string.format('"%d":[%d,%d,%d,%d,%d]', u:GetID(), u:GetPlot():GetPlotIndex(), u:MovesLeft(),
                    u:GetDamage(), u:GetExperience(), u:GetExoticGoodsGoldAmount())
            end
            for c in p:Cities() do
                cities[#cities+1] = string.format('[%d,%s,%s,%d]', c:Plot():GetPlotIndex(), tostring(c:IsPuppet()),
                    tostring(c:IsOccupied()), c:GetResistanceTurns())
            end
            rows[#rows+1] = string.format('{"gold":%d,"influence":%d,"units":{%s},"cities":[%s],"routes":%d}',
                p:GetGold(), p:GetInfluenceOn(1-i), table.concat(units, ","), table.concat(cities, ","), #p:GetTradeRoutes())
        end
        return string.format('{"seed":%.0f,"seats":[%s]}', ProbeSeed(), table.concat(rows, ","))
    end

    function DuelRequest(text, state)
        if text == "duel view rare ports" then
            RaritiesPorts()
            return route()
        end
        if text == "duel view rare plan" then return rarities() end
        if text == "duel view rare facts" then return facts() end
        local id, mission, x, y = text:match("^duel view rare click (%d+) (%d+) (%-?%d+) (%-?%d+)$")
        if not id then return old(text, state) end
        id, mission, x, y = tonumber(id), tonumber(mission), tonumber(x), tonumber(y)
        assert(ProbeSelect(id))
        if x >= 0 then
            -- The map click and the Admiral's port popup send the same message.
            Game.SelectionListGameNetMessage(GameMessageTypes.GAMEMESSAGE_PUSH_MISSION, mission, x, y, 0, false, false)
        else
            local sent
            for index, action in pairs(GameInfoActions) do
                if action.MissionType == mission then sent = Game.HandleAction(index) or true break end
            end
            assert(sent, "No panel button")
        end
        assert(ProbeNativeSends() == 0)
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def command(row):
    return "duel unitmission {seat} {unit} {mission} {origin} {target}".format(**row)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="rarities-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Rarities(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        trader = game.send("duel view rare ports")
        game.duel_order("duel traderoute 0 {} {} {} {}".format(*trader), 0, False)
        # The trade unit leaves its city at the next opening.
        game.duel_order("duel complete 0", 0, False)
        game.duel_order("duel complete 1", 0, True)
        game.duel_order("duel prepare", 1, False)
        plan = game.send("duel view rare plan")
        (folder / "rarities.json").write_text(json.dumps(plan))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        save = game.send("save")

    with Rarities(stage.parent, DLL, folder / "check", save, env, "duel") as game:
        for row in plan:
            before = game.send("duel view rare facts")
            for change in (dict(seat=1-row["seat"]), dict(origin=row["origin"]+1),
                           dict(target=row["origin"] if row["target"] < 0 else -1), dict(mission=0)):
                assert not game.send(command(dict(row, **change))), (row, change)
            assert game.send("duel view rare facts") == before, row
            game.duel_order(command(row), 1, False)
            print(row["name"], row["seat"], flush=True)
            # Exotic goods can be sold again while any are left.
            if row["name"] != "SELL_EXOTIC_GOODS":
                assert not game.send(command(row)), row
    return folder


def effect(row, before, after):
    """The change each mission must make, in the same terms for both games."""
    seat, uid = row["seat"], str(row["unit"])
    was, now = before["seats"][seat], after["seats"][seat]
    actor, left = was["units"][uid], now["units"].get(uid)
    name = row["name"]
    if name in ("AIRLIFT", "CHANGE_ADMIRAL_PORT"):
        return left and left[:2] == [row["target"], 0]
    if name == "AIR_SWEEP":
        return after["seed"] != before["seed"] and (not left or left[1] < actor[1])
    if name == "REPAIR_FLEET":
        healed = [u for u, v in was["units"].items() if v[2] == 60 and now["units"][u][2] == 0]
        return not left and len(healed) == 1
    if name == "ONE_SHOT_TOURISM":
        return not left and now["influence"] > was["influence"]
    if name == "SELL_EXOTIC_GOODS":
        return left[4] < actor[4] and left[3] > actor[3] and now["gold"] > was["gold"]
    if name == "PLUNDER_TRADE_ROUTE":
        return left and now["gold"] > was["gold"] and after["seats"][1-seat]["routes"] == before["seats"][1-seat]["routes"]-1
    if name == "BUY_CITY_STATE":
        return not left and len(now["cities"]) == len(was["cities"])+1 and now["cities"][-1][1:] == [True, False, 0]
    raise AssertionError(name)


def rarities(games, receipt, report, outage, plan):
    def facts():
        rows = [game.send("duel view rare facts") for game in games]
        assert rows[0] == rows[1], rows
        return rows[0]

    for row in plan:
        before = facts()
        click = games[row["seat"]].send("duel view rare click {unit} {mission} {x} {y}".format(**row))
        assert click == [1, row["seat"], -78, row["unit"], row["mission"], row["origin"], row["target"], 0], (row, click)
        assert collect(receipt, report) == command(row)
        after = facts()
        assert effect(row, before, after), (row, before, after)
        print("Seat", row["seat"], row["name"], "agreed", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        plan = json.loads((args.stage.resolve() / "rarities.json").read_text())
        play(args, lambda *rest: rarities(*rest, plan), Rarities, assigned=True, continuing=True)
