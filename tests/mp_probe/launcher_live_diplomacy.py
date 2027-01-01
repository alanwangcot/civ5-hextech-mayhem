# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Give, trade and sign everything Civ V allows between two people, then denounce and rejoin."""
import json
from pathlib import Path
import sys
import tempfile

from deal_terms import (BORDERS, CITY, EMBASSY, FRIENDSHIP, GOLD, INCOME, PACT, PEACE, RESEARCH, RESOURCE, THIRD_PEACE,
                        THIRD_WAR, VOTES, both, click, command, deal, offers, relation)
from launcher_live_luxury import test
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


class Envoys(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local old = DuelRequest
    local deal, long, treaty = Game.ChmProbeTradeFixture(), Game.GetDealDuration(), Game.GetPeaceDuration()
    -- Fill the trade screen's own deal through the functions its buttons use.
    local add = {
        [0]=function(from, a) deal:AddGoldTrade(from, a) end,
        [1]=function(from, a) deal:AddGoldPerTurnTrade(from, a, long) end,
        [3]=function(from, a, b) deal:AddResourceTrade(from, a, b, long) end,
        [4]=function(from, a, b)
            local city = Map.GetPlot(a, b):GetPlotCity()
            deal:AddCityTrade(from, city:GetID())
        end,
        [6]=function(from) deal:AddOpenBorders(from, long) end,
        [7]=function(from) deal:AddDefensivePact(from, long) end,
        [8]=function(from) deal:AddResearchAgreement(from, long) end,
        [13]=function(from) deal:AddPeaceTreaty(from, treaty) end,
        [14]=function(from, a) deal:AddThirdPartyPeace(from, a, treaty) end,
        [15]=function(from, a) deal:AddThirdPartyWar(from, a) end,
        [17]=function(from) deal:AddAllowEmbassy(from) end,
        [18]=function(from) deal:AddDeclarationOfFriendship(from) end,
    }
    local function numbers(text)
        local values = {}
        for n in text:gmatch("%-?%d+") do values[#values+1] = tonumber(n) end
        return values
    end
    local function free(plot)
        return plot:GetNumUnits() == 0 and not plot:IsCity() and not plot:IsWater() and not plot:IsMountain()
    end
    local function held(seat) return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]" end

    function DuelRequest(text, state)
        local seat = Game.GetActivePlayer()
        local mode, rival, list = text:match("^duel view bargain (%a+) (%d) ([%d ]+)$")
        if mode then
            rival = tonumber(rival)
            if mode == "offer" then
                local terms = numbers(list)
                deal:ClearItems()
                deal:SetFromPlayer(seat)
                deal:SetToPlayer(rival)
                for i = 1, #terms, 4 do
                    add[math.floor(terms[i] / 4)](terms[i] % 2 == 0 and seat or rival, terms[i+1], terms[i+2])
                end
                assert(deal:GetNumItems() == #terms / 4, "The trade screen refused an item")
            elseif mode == "withdraw" then assert(Game.ChmProbeTradeFixture(seat, rival))
            else assert(Game.ChmProbeTradeFixture(rival, seat)) end
            local action = ({offer=0, accept=1, decline=2, withdraw=3})[mode]
            assert(Game.ChmProbeSubmitDeal(seat, rival, action, deal), mode)
            return held(seat)
        elseif text:match("^duel view denounce %d$") then
            rival = tonumber(text:match("%d$"))
            assert(Game.ChmProbeSubmitDenounce(rival))
            assert(not Game.ChmProbeOrder(seat), "Only the second click denounces")
            Game.ChmProbeSubmitDenounce(rival, true)
            return held(seat)
        elseif text:match("^duel view present %d+$") then
            local id = tonumber(text:match("%d+$"))
            assert(ProbeSelect(id))
            Game.SelectionListGameNetMessage(GameMessageTypes.GAMEMESSAGE_DO_COMMAND, CommandTypes.COMMAND_GIFT)
            local unit = Players[seat]:GetUnitByID(id)
            assert(Game.ChmProbeOrder(seat), string.format("No gift from tile %d of player %d, able %s, busy %s, moves %d",
                unit:GetPlot():GetPlotIndex(), unit:GetPlot():GetOwner(),
                tostring(unit:CanDoCommand(CommandTypes.COMMAND_GIFT, -1, -1)), tostring(unit:IsBusy()), unit:MovesLeft()))
            return held(seat)
        elseif text:match("^duel view puppet %d+$") then
            assert(Game.ChmProbeSubmitCapture(Players[seat]:GetCityByID(tonumber(text:match("%d+$"))), 1))
            return held(seat)
        elseif text:match("^duel view asked %d+ %d+$") then
            -- How often this player is asked what the city should build.
            local x, y = text:match("(%d+) (%d+)$")
            local name, count = Map.GetPlot(tonumber(x), tonumber(y)):GetPlotCity():GetNameKey(), 0
            for i = 0, Players[seat]:GetNumNotifications()-1 do
                if not Players[seat]:GetNotificationDismissed(i) and Players[seat]:GetNotificationStr(i) ==
                   Locale.ConvertTextKey("TXT_KEY_NOTIFICATION_NEW_CONSTRUCTION", name) then count = count + 1 end
            end
            return tostring(count)
        elseif text:match("^duel view notice ") then
            local title, body = text:match("^duel view notice (%u[%u_]+) (%u[%u_]+)$")
            local p = Players[seat]
            local i = p:GetNumNotifications()-1
            assert(i >= 0 and not p:GetNotificationDismissed(i))
            assert(p:GetNotificationSummaryStr(i) == Locale.ConvertTextKey("TXT_KEY_DEAL_" .. title),
                   p:GetNotificationSummaryStr(i))
            assert(p:GetNotificationStr(i) == Locale.ConvertTextKey("TXT_KEY_DEAL_" .. body, Players[1-seat]:GetNickName()),
                   p:GetNotificationStr(i))
            return tostring(p:GetNotificationIndex(i))
        elseif text == "duel view wealth" then
            return string.format("[%d,%d,%d,%d]", Players[0]:GetGold(), Players[1]:GetGold(),
                Players[0]:GetGoldPerTurnFromDiplomacy(), Players[1]:GetGoldPerTurnFromDiplomacy())
        elseif text:match("^duel view garrison %d+$") then
            -- Settle the city-state and put a warrior of seat 0 inside its borders.
            local minor = Players[tonumber(text:match("%d+$"))]
            local start = minor:GetStartingPlot()
            minor:InitCity(start:GetX(), start:GetY())
            for i = 0, Map.GetNumPlots()-1 do
                local plot = Map.GetPlotByIndex(i)
                if plot:GetOwner() == minor:GetID() and free(plot) then
                    local unit = Players[0]:InitUnit(GameInfoTypes.UNIT_WARRIOR, plot:GetX(), plot:GetY())
                    return string.format("[%d,%d,%d,%d]", unit:GetID(), unit:GetUnitType(), i, minor:GetID())
                end
            end
        elseif text == "duel view summit" then
            Teams[0]:Meet(1, true)
            local minor
            for i = GameDefines.MAX_MAJOR_CIVS, GameDefines.MAX_CIV_PLAYERS-1 do
                if not minor and Players[i]:IsAlive() then minor = Players[i]:GetTeam() end
            end
            assert(minor, "Use a stage with city-states, not a two-player tournament")
            for i = 0, 1 do
                Teams[i]:Meet(minor, true)
                for _, tech in ipairs {"TECH_WRITING", "TECH_CIVIL_SERVICE", "TECH_CHIVALRY", "TECH_EDUCATION"} do
                    Teams[i]:SetHasTech(GameInfoTypes[tech], true, i, false)
                end
                Players[i]:ChangeGold(1000)
            end
            Players[0]:ChangeNumResourceTotal(GameInfoTypes.RESOURCE_DYE, 1)
            Players[1]:ChangeNumResourceTotal(GameInfoTypes.RESOURCE_IRON, 4)
            local city, warrior
            for i = 0, Map.GetNumPlots()-1 do
                local plot = Map.GetPlotByIndex(i)
                if not city and free(plot) and plot:GetOwner() == -1 and Players[0]:CanFound(plot:GetX(), plot:GetY()) then
                    city = {plot:GetX(), plot:GetY()}
                    Players[0]:InitCity(city[1], city[2])
                elseif not warrior and free(plot) and plot:GetOwner() == 1 then
                    for unit in Players[0]:Units() do
                        if unit:IsCombatUnit() and not warrior then
                            unit:SetXY(plot:GetX(), plot:GetY())
                            warrior = {unit:GetID(), unit:GetUnitType(), i}
                        end
                    end
                end
            end
            local x, y = Players[0]:GetCapitalCity():GetX(), Players[0]:GetCapitalCity():GetY()
            return string.format('{"minor":%d,"dye":%d,"iron":%d,"capital":[%d,%d],"city":[%d,%d],"unit":[%d,%d,%d]}',
                minor, GameInfoTypes.RESOURCE_DYE, GameInfoTypes.RESOURCE_IRON, x, y, city[1], city[2], unpack(warrior))
        end
        return old(text, state)
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="diplomacy-", dir=stage.parent))
    save = Path("seed/saves/Probe.Civ5Save")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Envoys(stage.parent, DLL, folder / "seed", stage / save, env, "duel") as host:
        for i in (0, 1):
            p = host.send(f"duel view {i}")["player"]
            hand = p["draft"]
            host.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            unit = next(u for u in p["units"] if u["type"] == "UNIT_SETTLER")
            host.duel_order(f"duel found {i} {unit['id']} {unit['x']} {unit['y']}", 0, False)
        plan = host.send("duel view summit")
        (folder / "plan.json").write_text(json.dumps(plan))
        (folder / "baseline.json").write_text(json.dumps(host.send("state")))
        host.send("save")

    with Envoys(stage.parent, DLL, folder / "refusals", folder / save, env, "duel") as host:
        def refuse(*items, action="offer", seat=0, other=1):
            text = command(seat, action, other, deal(*items))
            assert not host.send(text), text

        def sign(*items):
            terms = deal(*items)
            host.duel_order(command(0, "offer", 1, terms), 0, False)
            host.duel_order(command(1, "accept", 0, terms), 0, False)

        before = [host.send(f"duel view {i}") for i in (0, 1)]
        refuse((GOLD, 0, 10))                                   # Friends only
        refuse(*both(PACT))                                     # No embassies
        refuse(*both(RESEARCH))
        refuse(*both(PEACE))                                    # No war
        refuse((PACT, 0))                                       # One-sided promises
        refuse((FRIENDSHIP, 1))
        for unsupported in (2, 5, 9, 10, 11, 12, 16, 20):       # Maps, units, trade agreements and the rest
            refuse((unsupported, 0))
            refuse(*both(unsupported))
        refuse((CITY, 0, *plan["capital"]))
        refuse((CITY, 1, *plan["city"]))                        # Not theirs to give
        refuse((CITY, 0, 9999, 0))
        for team in (0, 1, 63, 64, 9999):                       # Themselves, barbarians, nobody
            refuse((THIRD_WAR, 0, team))
        refuse((THIRD_PEACE, 0, plan["minor"]))                 # Already at peace
        refuse((VOTES, 0, 0, 0, 1))                             # No Congress
        refuse((VOTES, 0, 2147483647, 2147483647, 1))
        refuse((INCOME, 0, 1), action="counter")                # Nothing to answer
        for other in (0, 2, plan["minor"]):                     # Themselves, an empty seat, a city-state
            refuse((INCOME, 0, 1), other=other)
        unit, kind, tile = plan["unit"]
        for words in ((unit, kind, tile, 0), (unit, kind, tile, plan["minor"]), (unit, kind + 1, tile, 1),
                      (unit, kind, tile + 1, 1), (unit + 1, kind, tile, 1)):
            assert not host.send("duel unitpresent 0 " + " ".join(map(str, words))), words
        assert not host.send(f"duel unitpresent 1 {unit} {kind} {tile} 1")
        assert [host.send(f"duel view {i}") for i in (0, 1)] == before

        # The same button inside a city-state's borders.
        present = host.send(f"duel view garrison {plan['minor']}")
        before = host.send("duel view 0")
        assert not host.send("duel unitpresent 0 " + " ".join(map(str, present[:3] + [1])))
        host.duel_order("duel unitpresent 0 " + " ".join(map(str, present)), 0, False)
        after = host.send("duel view 0")
        assert len(after["player"]["units"]) == len(before["player"]["units"]) - 1
        influence = [next(row for row in v["cityStates"] if row[10] == plan["minor"])[2] for v in (before, after)]
        assert influence[1] > influence[0], influence

        # Pay for peace with a city-state.
        minor = plan["minor"]
        host.duel_order(f"duel war 0 {minor}", 0, False)
        sign((THIRD_PEACE, 0, minor), (RESOURCE, 1, plan["iron"], 1))
        assert next(row for row in host.send("duel view 0")["cityStates"] if row[10] == minor)[11] == 0
        refuse((THIRD_PEACE, 0, minor))

        assert not host.send("duel denounce 0 0") and not host.send("duel denounce 0 2")
        host.duel_order(command(1, "offer", 0, deal((INCOME, 0, 1))), 0, False)
        refuse((INCOME, 0, 1))                                  # It crossed theirs. Only a counter answers it.
        host.duel_order(command(0, "counter", 1, deal((INCOME, 1, 1))), 0, False)
        assert offers(host.send("duel view 1")) == [[0, 1, -1, *deal((INCOME, 1, 1))]]
        host.duel_order("duel denounce 1 0", 0, False)
        assert not host.send("duel denounce 1 0")
        host.duel_order("duel denounce 0 1", 0, False)          # Each speaks for themselves.
        assert relation(host.send("duel view 0"), 1) == dict(denounced=1, denouncedBy=1)
        host.duel_order(command(0, "withdraw", 1, deal((INCOME, 1, 1))), 0, False)
        host.duel_order("duel war 0 1", 0, False)
        refuse((INCOME, 0, 1))                                  # Only a treaty ends a war.
        assert not host.send("duel denounce 1 0")
        sign(*both(PEACE), (GOLD, 0, 40), (CITY, 0, *plan["city"]))
        assert relation(host.send("duel view 0"), 1)["truce"]
    return folder


def exercise(games, receipt, report, outage):
    plan = json.loads((Path(games[0].run).parents[1] / "plan.json").read_text())

    def views():
        return [game.send(f"duel view {i}") for i, game in enumerate(games)]

    def between():
        a, b = views()
        return relation(a, 1), relation(b, 0)

    def wealth():
        a, b = [game.send("duel view wealth") for game in games]
        assert a == b, (a, b)
        return a

    def act(i, action, terms, sent=None):
        held = games[i].send(f"duel view bargain {sent or action} {1-i} " + " ".join(map(str, terms)))
        assert held == click(i, action, 1-i, terms), (action, held)
        assert collect(receipt, report) == command(i, action, 1-i, terms)

    def sign(i, *items):
        terms = deal(*items)
        act(i, "offer", terms)
        act(1-i, "accept", terms)
        assert not any(offers(v) for v in views())

    # Gifts. Nothing comes back, and the giver can be either player.
    start = wealth()
    sign(0, (INCOME, 0, 1))
    sign(1, (RESOURCE, 0, plan["iron"], 1))
    assert wealth() == [*start[:2], -1, 1]
    assert [v["goods"] for v in views()] == [[[plan["iron"], 0, 1]], [[plan["iron"], 1, 0]]]

    unit, kind, tile = plan["unit"]
    units = [len(v["player"]["units"]) for v in views()]
    held = games[0].send(f"duel view present {unit}")
    assert held == [0, 0, -112, unit, kind, tile, 1, 0], held
    assert collect(receipt, report) == f"duel unitpresent 0 {unit} {kind} {tile} 1"
    assert [len(v["player"]["units"]) for v in views()] == [units[0] - 1, units[1] + 1]

    # Treaties and goods in one deal, then what each of them allows.
    sign(0, *both(EMBASSY, FRIENDSHIP), (RESOURCE, 1, plan["iron"], 2), (INCOME, 1, 2))
    sign(1, *both(BORDERS), (GOLD, 0, 25))
    sign(0, (GOLD, 0, 50))
    sign(0, (GOLD, 0, 7), (GOLD, 1, 9), (RESOURCE, 0, plan["dye"], 1))
    assert wealth() == [start[0] - 23, start[1] + 23, 1, -1], (start, wealth())

    # Answer an offer with another. The first one is gone.
    first, second = deal(*both(RESEARCH)), deal(*both(RESEARCH, PACT), (GOLD, 1, 10))
    def notices(left, right):
        return [g.send("duel view notice " + keys) for g, keys in zip(games, (left, right))]

    act(0, "offer", first)
    original = notices("OFFERED OFFERED_BY_YOU", "OFFERED OFFERED_BY_THEM")
    revised = deal(*both(RESEARCH, PACT), (GOLD, 0, 10))
    act(1, "counter", revised, sent="offer")
    # BNW spells the received title RECIEVED. Neither side should also see a rejection.
    counter = notices("COUNTER_RECIEVED COUNTER_BY_THEM", "COUNTER_SENT COUNTER_BY_YOU")
    assert counter == [index + 1 for index in original], (original, counter)
    assert all(offers(v) == [[1, 0, -1, *revised]] for v in views())
    act(1, "withdraw", revised)
    notices("WITHDRAWN WITHDRAWN_BY_THEM", "WITHDRAWN WITHDRAWN_BY_YOU")
    act(0, "offer", second)
    act(1, "decline", second)
    notices("REJECTED REJECTED_BY_THEM", "REJECTED REJECTED_BY_YOU")
    act(0, "offer", second)
    act(1, "accept", second)
    assert all(r["pact"] and r["research"] and r["friends"] and r["ourBorders"] for r in between()), between()

    # Pay for a war on a city-state, then for peace with it.
    def fighting():
        rows = [next(r for r in v["cityStates"] if r[10] == plan["minor"])[11] for v in views()]
        return rows

    sign(1, (THIRD_WAR, 1, plan["minor"]), (GOLD, 0, 5))
    print("War with the city-state", fighting(), flush=True)
    assert fighting()[0] == 1

    # Hand over a city, then an insult.
    x, y = plan["city"]
    def asked():
        return [game.send(f"duel view asked {x} {y}") for game in games]

    assert asked() == [1, 0]
    sign(0, (CITY, 0, x, y), (INCOME, 1, 1))
    assert asked() == [0, 0]                                    # It is no longer seat 0's.
    city = next(c for v in views()[1:] for c in v["otherCities"] + [v["city"]] if c and [c.get("x"), c.get("y")] == [x, y])
    assert city["owner"] == 1 and city["capture"], city         # Its new owner decides what becomes of it.
    assert games[1].send(f"duel view puppet {city['id']}")[:2] == [0, 1]
    assert collect(receipt, report) == f"duel capture 1 {city['id']} puppet"

    assert games[1].send("duel view denounce 0") == [0, 1, -111, 0, 0, 0, 0, 0]
    assert collect(receipt, report) == "duel denounce 1 0"
    ours, theirs = between()
    assert ours["denouncedBy"] and theirs["denounced"], (ours, theirs)
    assert not any(key in side for side in (ours, theirs) for key in ("friends", "ourEmbassy", "theirEmbassy")), (ours, theirs)
    print("Denounced. Still in force:", ours, flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        test(arguments(__doc__), exercise, Envoys)
