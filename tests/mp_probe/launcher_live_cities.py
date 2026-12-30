# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Run a burning city through the turn, lock a tile too many, found a city with a sleeping settler, buy a tile
and repeat a build. Set CHM_TEST_CASE to lock, sleep, buy, repeat or burn for one of them."""
import json
import os
from pathlib import Path
import sys
import tempfile

from join_ui import queue_controls
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL


class Cities(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        if self.run.name == "1" and os.environ.get("CHM_TEST_EUI"):
            self.eui = Path(os.environ["CHM_TEST_EUI"])
        source = queue_controls(Path(args[args.index("--game-dir") + 1]), self.eui)
        source = source.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
        start = source.index("function BuyPlotAnchorButtonClicked(")
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local old, selected, sounds = DuelRequest, nil, 0
    local function GetSelectedModifiableCity() return selected end
    local UI = {GetHeadSelectedCity=GetSelectedModifiableCity}
    local Events = {AudioPlay2DSound=function(name)
        assert(name == "AS2D_INTERFACE_BUY_TILE")
        sounds = sounds + 1
    end}
    local Network = {}
    local """ + source[start:source.index("\nend\n", start)+5] + """
    local T = GameInfoTypes
    local function free(city, i)
        local plot = i > 0 and city:GetCityIndexPlot(i)
        return plot and city:CanWork(plot) and not city:IsWorkingPlot(plot) and not plot:IsWater()
            and plot:GetNumUnits() == 0 and plot
    end
    local function worth(plot)
        return 100 * plot:GetYield(0) + 10 * plot:GetYield(1) + plot:GetYield(2)
    end
    local function pick(city, best)
        local index, value
        for i = 1, city:GetNumCityPlots()-1 do
            local plot = free(city, i)
            local v = plot and (best and worth(plot) or -worth(plot))
            if v and (not value or v > value) then index, value = i, v end
        end
        return index
    end
    function DuelRequest(text, state)
        if text == "duel view cities setup" then
            Teams[Players[0]:GetTeam()]:Meet(Players[1]:GetTeam(), true)
            Teams[Players[0]:GetTeam()]:DeclareWar(Players[1]:GetTeam(), false)
            local rows, sites, offers = {}, {}, {}
            for seat = 0, 1 do
                local home, site = Players[seat]:GetCapitalCity()
                home:SetPopulation(3, true)
                Players[seat]:ChangeGold(1000)
                local offer
                for i = 1, home:GetNumCityPlots()-1 do
                    local plot = home:GetCityIndexPlot(i)
                    if plot and plot:GetOwner() == -1 then
                        if not offer and not plot:IsWater() and plot:GetNumUnits() == 0 then
                            -- Better than anything the city works.
                            offer = i
                            plot:SetPlotType(PlotTypes.PLOT_LAND, false, false)
                            plot:SetTerrainType(T.TERRAIN_DESERT, false, false)
                            plot:SetFeatureType(T.FEATURE_OASIS)
                        else plot:SetOwner(seat, home:GetID()) end
                    end
                end
                for i = 0, Map.GetNumPlots()-1 do
                    local plot = Map.GetPlotByIndex(i)
                    local clear = not site and plot:GetOwner() == -1 and not plot:IsWater() and not plot:IsMountain()
                        and not plot:IsGoody() and plot:GetNumUnits() == 0
                    for owner = 0, GameDefines.MAX_CIV_PLAYERS-1 do
                        for city in Players[owner]:Cities() do
                            clear = clear and Map.PlotDistance(plot:GetX(), plot:GetY(), city:GetX(), city:GetY()) >= 5
                        end
                    end
                    if clear then site = plot end
                end
                local town = Players[1-seat]:InitCity(site:GetX(), site:GetY())
                sites[seat+1] = site
                town:SetPopulation(8, true)
                Players[seat]:AcquireCity(town, true, false)
                offers[seat+1] = assert(offer)
                -- The next tile is worth less than any the player has locked.
                local poor = home:GetCityIndexPlot(pick(home, false))
                poor:SetPlotType(PlotTypes.PLOT_HILLS, false, false)
                poor:SetTerrainType(T.TERRAIN_DESERT, false, false)
                poor:SetFeatureType(-1)
                poor:SetResourceType(-1)
                rows[seat+1] = string.format("[%d,%d,", home:GetID(), site:GetPlotCity():GetID())
            end
            for seat = 0, 1 do
                for i = 0, Map.GetNumPlots()-1 do
                    local plot = Map.GetPlotByIndex(i)
                    if not sites[seat+3] and plot:GetNumUnits() == 0 and not plot:IsGoody() and plot ~= sites[3]
                        and Players[seat]:CanFound(plot:GetX(), plot:GetY())
                        and (not sites[3] or Map.PlotDistance(plot:GetX(), plot:GetY(), sites[3]:GetX(), sites[3]:GetY()) > 5) then
                        sites[seat+3] = plot
                    end
                end
                local settler = Players[seat]:InitUnit(T.UNIT_SETTLER, sites[seat+3]:GetX(), sites[seat+3]:GetY())
                rows[seat+1] = rows[seat+1] .. settler:GetID() .. "," .. offers[seat+1] .. "]"
            end
            return "[" .. table.concat(rows, ",") .. "]"
        end
        local name = text:match("^duel view type ([%u_]+)$")
        if name then return tostring(T[name]) end
        local seat, order = text:match("^duel view tile ([01]) (%a+)$")
        if seat then
            local city = Players[tonumber(seat)]:GetCapitalCity()
            if order == "block" then
                -- An enemy stands on a tile the player locked. Civ V keeps the lock.
                for i = 1, city:GetNumCityPlots()-1 do
                    local plot = city:GetCityIndexPlot(i)
                    if plot and city:IsForcedWorkingPlot(plot) then
                        Players[1-tonumber(seat)]:InitUnit(T.UNIT_WARRIOR, plot:GetX(), plot:GetY())
                        assert(not city:CanWork(plot))
                        return tostring(i)
                    end
                end
                error("No locked tile to block")
            end
            return tostring(assert(pick(city, order == "best")))
        end
        local owner, id = text:match("^duel view workers ([01]) (%d+)$")
        if owner then
            local city, rows, forced = Players[tonumber(owner)]:GetCityByID(tonumber(id)), {}, {}
            for i = 1, city:GetNumCityPlots()-1 do
                local plot = city:GetCityIndexPlot(i)
                if plot and city:IsWorkingPlot(plot) then rows[#rows+1] = i end
                if plot and city:IsForcedWorkingPlot(plot) then forced[#forced+1] = i end
            end
            return string.format('{"worked":[%s],"forced":[%s],"razing":%d,"population":%d,"auto":%s,"queue":%d}',
                table.concat(rows, ","), table.concat(forced, ","), city:GetRazingTurns(), city:GetPopulation(),
                tostring(city:IsProductionAutomated()), city:GetOrderQueueLength())
        end
        owner, id = text:match("^duel view repeats ([01]) (%d+)$")
        if owner then
            local kind, item, _, again = Players[tonumber(owner)]:GetCityByID(tonumber(id)):GetOrderFromQueue(0)
            return string.format("[%d,%d,%s]", kind, item, tostring(again))
        end
        local task = text:match("^duel view task ([%u_]+)$")
        if task then return tostring(assert(TaskTypes[task])) end
        owner = text:match("^duel view cities ([01])$")
        if owner then
            local rows = {}
            for city in Players[tonumber(owner)]:Cities() do
                rows[#rows+1] = string.format("[%d,%d,%d]", city:GetID(), city:GetX(), city:GetY())
            end
            return "[" .. table.concat(rows, ",") .. "]"
        end
        local verb, id, item = text:match("^duel view press (%a+) (%d+) (%-?%d+)$")
        if not verb then return old(text, state) end
        local city = Players[Game.GetActivePlayer()]:GetCityByID(tonumber(id))
        if verb == "work" then Game.ChmProbeSubmitCitizen(city, 2, tonumber(item))
        elseif verb == "focus" then Game.ChmProbeSubmitCitizen(city, 0, tonumber(item))
        elseif verb == "auto" then
            Game.ChmProbeSubmitCityTask(city:GetID(), TaskTypes.TASK_SET_AUTOMATED_PRODUCTION, tonumber(item))
        elseif verb == "reset" then Game.ChmProbeSubmitCitizen(city, 4, 0)
        elseif verb == "buy" then
            selected, sounds = city, 0
            BuyPlotAnchorButtonClicked(tonumber(item))
            assert(sounds == 1)
        elseif verb == "again" then
            Game.CityPushOrder(city, OrderTypes.ORDER_TRAIN, tonumber(item), true, true, true)
        elseif verb == "once" then
            Game.CityPushOrder(city, OrderTypes.ORDER_TRAIN, tonumber(item), false, true, true)
        elseif verb == "build" then
            Game.CityPushOrder(city, OrderTypes.ORDER_TRAIN, tonumber(item), false, false, true)
        else error(verb) end
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="cities-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Cities(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save", env, "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        rows = game.send("duel view cities setup")
        for i, (home, ruin, *_) in enumerate(rows):
            game.duel_order(f"duel capture {i} {ruin} raze", 0, False)
            for _ in range(3):
                game.duel_order(f"duel citizen {i} {home} work {game.send(f'duel view tile {i} best')}", 0, False)
            blocked = game.send(f"duel view tile {i} block")
            game.duel_order(f"duel citizen {i} {home} focus 0", 0, False)
            town = game.send(f"duel view workers {i} {home}")
            assert len(town["forced"]) == 3 and blocked in town["forced"] and blocked not in town["worked"], town
        (folder / "cities.json").write_text(json.dumps(rows))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
    return folder


def cities(games, receipt, report, outage, rows):
    def town(i, city):
        a, b = [game.send(f"duel view workers {i} {city}") for game in games]
        assert a == b, (i, city, a, b)
        return a

    def press(i, verb, city, item, command):
        held = games[i].send(f"duel view press {verb} {city} {item}")
        assert held, (verb, city, item, "was refused before it left the game")
        result = collect(receipt, report)
        assert result == command, (result, command)
        return town(i, city)

    only = os.environ.get("CHM_TEST_CASE")
    # Three locks and an enemy on one of them. The next tile makes four, so Civ V drops the worst lock.
    # Here that is the tile that was just clicked. It is worked all the same.
    for i, (home, *_) in enumerate(rows):
        if only not in (None, "lock"):
            break
        tile = games[i].send(f"duel view tile {i} worst")
        after = press(i, "work", home, tile, f"duel citizen {i} {home} work {tile}")
        assert tile in after["worked"] and tile not in after["forced"] and len(after["forced"]) == 3, (tile, after)
        press(i, "focus", home, 2, f"duel citizen {i} {home} focus 2")
        print("Seat", i, "works tile", tile, "without a lock", flush=True)

    # A sleeping settler can found a city without being woken first.
    for i, (_, _, settler, _) in enumerate(rows):
        if only not in (None, "sleep"):
            break
        unit = next(u for u in games[i].send(f"duel view {i}")["player"]["units"] if u["id"] == settler)
        assert games[i].send(f"duel view posture {settler} MISSION_SLEEP")["order"]
        assert collect(receipt, report) == f"duel stance {i} {settler} 5 {unit['x']} {unit['y']}"
        assert games[i].send(f"duel view action {settler} 21")["order"]
        assert collect(receipt, report) == f"duel found {i} {settler} {unit['x']} {unit['y']}"
        city, = [c for c in games[1-i].send(f"duel view cities {i}") if c[1:] == [unit["x"], unit["y"]]]
        print("Seat", i, "founded a city with a sleeping settler", flush=True)

    # EUI's city works a better tile as soon as it is bought. Civ V's own screen leaves that to the next turn.
    for i, (home, _, _, offer) in enumerate(rows):
        if only not in (None, "buy"):
            break
        if town(i, home)["forced"]:
            press(i, "reset", home, 0, f"duel citizen {i} {home} reset 0")
        eui = games[i].eui is not None
        order = games[i].send(f"duel view press buy {home} {offer}")
        assert order[:4] == [0, i, -29, home] and (order[6] < 0) == eui, order
        command = collect(receipt, report)
        assert command.startswith(f"duel plot {i} {home} ") and command.endswith(" fill") == eui, command
        assert (offer in town(i, home)["worked"]) == eui, (offer, town(i, home))
        print("Seat", i, "bought tile", offer, "and works it" if eui else "", flush=True)

    scout = games[0].send("duel view type UNIT_SCOUT")
    # Alt makes EUI build the same item again and again. Choosing the only item once more does nothing.
    for i, (home, *_) in enumerate(rows):
        if only not in (None, "repeat"):
            break
        for verb, mode, again in (("again", "replacerepeat", True), ("once", "replace", False)):
            press(i, verb, home, scout, f"duel produce {i} {home} train {scout} {mode}")
            assert [g.send(f"duel view repeats {i} {home}") for g in games] == [[0, scout, again]] * 2
            assert not games[i].send(f"duel view press {verb} {home} {scout}")
        print("Seat", i, "switched a repeated build on and off", flush=True)

    auto = games[0].send("duel view task TASK_SET_AUTOMATED_PRODUCTION")
    assert not any(report["recoveries"]), report["recoveries"]
    if only not in (None, "burn"):
        return

    def finish(turn):
        for i, game in enumerate(games):
            for city, _, _ in games[i].send(f"duel view cities {i}"):
                if not town(i, city)["queue"]:
                    assert game.send(f"duel view press build {city} {scout}")
                    assert collect(receipt, report).startswith(f"duel produce {i} ")
            science = game.send("duel view research")
            if science:
                assert game.send(f"duel view science popup {min(science)}")
                assert collect(receipt, report) == f"duel research {i} {min(science)}"
            for uid in game.send("duel view needs")["ready"]:
                assert game.send(f"duel view action {uid} 4")["order"]
                assert collect(receipt, report).startswith(f"duel skip {i} {uid} ")
        for i, game in enumerate(games):
            assert game.send("duel view endnow") == [turn+1, turn, i, 13], game.send("duel view needs")
            assert collect(receipt, report) == f"duel complete {i}"
        shared_opening(turn+1, receipt, report)

    finish(0)
    # A burning city asks for production like any other, and End Turn waits for it.
    if only is None:
        assert all(offer in town(i, home)["worked"] for i, (home, _, _, offer) in enumerate(rows))
    for i, (_, ruin, *_) in enumerate(rows):
        game = games[i]
        assert town(i, ruin)["razing"], town(i, ruin)
        for uid in game.send("duel view needs")["ready"]:
            assert game.send(f"duel view action {uid} 4")["order"]
            assert collect(receipt, report).startswith(f"duel skip {i} {uid} ")
        assert game.send(f"duel view modify {ruin} 0 -1")
        assert collect(receipt, report) == f"duel queue {i} {ruin} 0"
        assert game.send("duel view production prompt"), game.send("duel view needs")
        press(i, "focus", ruin, 2, f"duel citizen {i} {ruin} focus 2")
        # The computer may find nothing worth building in a city that is about to go.
        assert press(i, "auto", ruin, 1, f"duel citytask {i} {ruin} {auto} 1")["auto"]
        after = press(i, "auto", ruin, 0, f"duel citytask {i} {ruin} {auto} 0")
        assert not after["auto"]
        if after["queue"]:
            assert game.send(f"duel view modify {ruin} 0 -1")
            assert collect(receipt, report) == f"duel queue {i} {ruin} 0"
        assert game.send("duel view production prompt")
        assert press(i, "build", ruin, scout, f"duel produce {i} {ruin} train {scout}")["queue"] == 1
        assert not game.send("duel view production prompt")
        print("Seat", i, "gave its burning city something to build", flush=True)
    finish(1)
    assert all(town(i, ruin)["razing"] for i, (_, ruin, *_) in enumerate(rows))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--prepare"]:
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        plan = json.loads((args.stage.resolve() / "cities.json").read_text())
        play(args, lambda *rest: cities(*rest, plan), Cities, assigned=True)
