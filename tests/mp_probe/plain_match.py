# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Two players in a plain Brave New World room: a remake, a correction, a lost connection, a war, a return and a result.

Run through tests/match_from_website.py with CHM_TEST_MOD=bnw.
"""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
from time import monotonic, sleep

from deal_terms import relation
from launcher_live_limit import prepare_turn
from launcher_live_rules import RulesPlayer
from launcher_retail import finish_turn
from online import arguments
from peer import Peer
import website_match
from website_match import SiteTable, post

TURNS = 40  # The two warriors meet long before this.
MAPS, FAR = 6, 40


class Fault(Peer):
    armed = True

    def _launch(self, args, settings):
        if Fault.armed and self.run.parent.name == "player0":  # This game loses one movement point on its first move.
            settings["CHM_PROBE_STEP_FAULT"] = "1"
        super()._launch(args, settings)


# The rules test's player clears that setting, so Fault must come after it.
class PlainPlayer(RulesPlayer, Fault):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local previous = DuelRequest
local function fighter(seat)
    local best
    for u in Players[seat]:Units() do
        if u:IsCombatUnit() and not u:IsDead() and not u:IsDelayedDeath() and (not best or u:GetID() < best:GetID()) then best = u end
    end
    return best
end
function DuelRequest(text, state)
    local seat = Game.GetActivePlayer()
    if text == "duel view cards" then
        -- Everything CHM adds to a game: its functions, tables, units and promotions.
        local found = {}
        for name in pairs(Game) do
            if tostring(name):match("^Chm") and not tostring(name):match("^ChmProbe") and name ~= "ChmGetBuildID" then found[#found+1] = '"' .. name .. '"' end
        end
        for _, name in ipairs({"ChmGetDraft", "ChmGetHistory", "ChmSubmitPick", "ChmCanUse"}) do
            assert(Game[name] == nil, name)
        end
        local rows = {}
        for row in DB.Query("SELECT name FROM sqlite_master WHERE name LIKE 'CHM%'") do rows[#rows+1] = '"' .. row.name .. '"' end
        for _, kind in ipairs({"UnitPromotions", "Units", "Buildings", "Policies", "Improvements", "Builds"}) do
            for row in DB.Query("SELECT Type AS name FROM " .. kind .. " WHERE Type LIKE '%CHM%'") do rows[#rows+1] = '"' .. row.name .. '"' end
        end
        return '{"functions":[' .. table.concat(found, ",") .. '],"rows":[' .. table.concat(rows, ",") .. ']}'
    end
    if text == "duel view declare" then return tostring(Game.ChmProbeSubmitWar(Players[1-seat]:GetTeam())) end
    if text == "duel view met" then return tostring(Teams[Players[seat]:GetTeam()]:IsHasMet(Players[1-seat]:GetTeam())) end
    if text == "duel view march" or text == "duel view distance" then
        -- The next tile on the way to the other player's warrior. Without a war, stop at the border.
        local own, enemy = fighter(seat), fighter(1-seat)
        if text ~= "duel view distance" and (not own or not enemy or own:GetMoves() <= 0) then return "[]" end
        local war = Teams[own:GetTeam()]:IsAtWar(enemy:GetTeam())
        local start, goal = own:GetPlot():GetPlotIndex(), enemy:GetPlot():GetPlotIndex()
        -- Spread out from one tile over land. Return the first step and the distance to each tile.
        local function spread(from, open)
            local first, far, queue, at = {[from]=from}, {[from]=0}, {from}, 1
            while queue[at] do
                local id, plot = queue[at], Map.GetPlotByIndex(queue[at])
                at = at + 1
                for d = 0, 5 do
                    local q = Map.PlotDirection(plot:GetX(), plot:GetY(), d)
                    local step = q and q:GetPlotIndex()
                    if q and not first[step] and not q:IsWater() and not q:IsMountain() and not q:IsCity() and open(q, step) then
                        first[step], far[step] = id == from and step or first[id], far[id] + 1
                        queue[#queue+1] = step
                    end
                end
            end
            return first, far
        end
        local _, left = spread(goal, function() return true end)
        if text == "duel view distance" then return tostring(left[start] or -1) end
        local first = spread(start, function(q, id)
            return (id == goal and war or q:GetNumUnits() == 0) and (q:GetOwner() < 0 or q:GetOwner() == seat or war)
        end)
        local best = start
        for id in pairs(first) do
            if left[id] and (not left[best] or left[id] < left[best]) then best = id end
        end
        if best == start then return "[]" end
        local tile = Map.GetPlotByIndex(first[best])
        return string.format("[%d,%d,%d]", own:GetID(), tile:GetX(), tile:GetY())
    end
    return previous(text, state)
end
end
""")
        super()._launch(args, settings)


class PlainTable(SiteTable):
    def march(self, seat):
        """Move this player's warrior until it has no moves left. Report any attack."""
        attacks = 0
        while step := self.games[seat].send("duel view march"):
            unit, x, y = step
            war = relation(self.games[seat].send(f"duel view {seat}"), 1 - seat).get("war")
            before = self.health(1 - seat)
            assert self.games[seat].send(f"duel click {unit} {x} {y}")["order"], step
            command = self.collect()
            for game in self.games:
                for row in game.send("duel view corrections"):
                    if row["observed"] != row["expected"]:
                        assert row["after"] == row["expected"], row
                        self.corrected += 1
                        print("Corrected in the running game", row, flush=True)
            after = self.health(1 - seat)
            if war and after != before:
                attacks += 1
                print("Seat", seat, "attacked at", (x, y), before, "->", after, command, flush=True)
            elif len(command.split()) <= 3:
                break  # The tile was taken or cannot be entered.
        return attacks

    def health(self, seat):
        return {u["id"]: u["hp"] for u in self.games[seat].send(f"duel view {seat}")["player"]["units"]}

    def turn(self, turn):
        attacks = 0
        for seat, game in enumerate(self.games):
            if turn:
                attacks += self.march(seat)
            prepare_turn(game, seat, turn, self.receipt, self.report)
            for expected in finish_turn(game, seat, turn):
                actual = self.collect()
                assert actual == expected, (actual, expected)
        self.opening(turn + 1)
        return attacks


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    website_match.RulesPlayer = PlainPlayer
    run = Path(tempfile.mkdtemp(prefix="plain-", dir=args.stage))
    with ExitStack() as stack:
        table = PlainTable(args, stack, run)
        table.corrected = 0
        first = table.gather(1)
        for game in table.games:
            assert game.send("state")["build"].endswith("-bnw-mp-probe")
            assert game.send("duel view cards") == dict(functions=[], rows=[]), game.send("duel view cards")
            assert game.send("state")["draft"] is None
        table.opening(0)
        table.say(0, "/remake")
        table.heard(1, "Vote to remake: 1/2")
        table.say(1, "/remake")
        table.ended("remake")

        number, last = 2, first
        while True:
            here = table.gather(number)
            assert here != last, "The remake used the same map"
            table.opening(0)
            # Some maps keep the two starts apart. Vote those away as well.
            distance = table.games[0].send("duel view distance")
            print("Map", number, "distance between the warriors", distance, flush=True)
            if 0 < distance <= FAR:
                break
            assert number < MAPS, "No map with a way between the players"
            for seat in (0, 1):
                table.say(seat, "/remake")
            table.ended("remake")
            number, last = number + 1, here
        table.turn(0)
        cities = [game.send(f"duel view {seat}")["city"] for seat, game in enumerate(table.games)]
        assert all(cities), cities
        print("Cities founded at", [(c["x"], c["y"]) for c in cities], flush=True)

        # A short outage of seat 1. The same game carries on.
        cable = table.cables[1]
        cable.unplug()
        sleep(1)
        cable.plugged = True
        event = table.links[1].event(10)
        assert "joined" in event, event
        table.turn(1)
        print("Seat 1 reconnected and played on", flush=True)

        attacks, turn, war = 0, 2, False
        while attacks < 2:
            assert turn < TURNS, "The warriors never met"
            if not war and table.games[0].send("duel view met"):
                assert table.games[0].send("duel view declare")
                assert table.collect() == "duel war 0 1"
                war = True
                print("Seat 0 declared war on turn", turn, flush=True)
            attacks += table.turn(turn)
            turn += 1

        assert table.corrected == 1, table.corrected
        # Seat 1 leaves the game, then comes back in a new one.
        table.quit(1)
        Fault.armed = False
        info = table.back(1, turn)
        views = [game.send(f"duel view {seat}") for seat, game in enumerate(table.games)]
        assert all(relation(view, 1 - seat).get("war") for seat, view in enumerate(views)), views
        print("Seat 1 returned on turn", info["turn"], flush=True)
        table.turn(turn)

        table.say(1, "/ff")
        homes = [table.games[seat].send(f"duel view {seat}")["city"]["x"] for seat in (0, 1)]
        table.ended("concede", int(homes[1] < homes[0]))
        print("Verified reports", [len(c) for c in table.report["checks"]], "attacks", attacks, "last turn", turn, flush=True)
    until = monotonic() + 20
    while (row := post("follow", token=table.tokens[0], ready=False))["state"] != "over":
        assert monotonic() < until, row
        sleep(.5)
    print("Result", json.dumps(row["match"]), flush=True)


if __name__ == "__main__":
    main()
