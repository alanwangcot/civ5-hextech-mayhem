# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Four players make deals, wars and private conversations in pairs, and the others stay out of them.

Prepare it from a four-player stage, then run it with local_launcher.py --seats 4.
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
from time import monotonic, sleep

from deal_terms import EMBASSY, INCOME, PACT, PEACE, RESOURCE, THIRD_PEACE, THIRD_WAR, both, click, command, deal, offers, relation
from launcher_live import Network, observe, wait_until
from launcher_live_diplomacy import Envoys
from launcher_live_rules import RulesPlayer
from online import arguments
from run import DLL

SEATS = range(4)


class Delegate(Envoys, RulesPlayer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    ChatTargetTypes = ChatTargetTypes or {CHATTARGET_TEAM=1, CHATTARGET_PLAYER=2}
    local old = DuelRequest
    function DuelRequest(text, state)
        local to, words = text:match("^duel view tell (%-?%d) (%x+)$")
        if to then
            g_iChatTeam, g_iChatPlayer = to == "-2" and -2 or -1, tonumber(to) >= 0 and tonumber(to) or -1
            return DuelRequest("duel view say " .. words, state)
        elseif text:match("^duel view fall %d$") then
            local fallen = Players[tonumber(text:sub(-1))]
            fallen:KillCities()
            fallen:KillUnits()
            return tostring(not fallen:IsAlive())
        elseif text == "duel view congress" then
            for i = 0, 3 do
                for j = i+1, 3 do Teams[i]:Meet(j, true) end
                for _, tech in ipairs {"TECH_WRITING", "TECH_CHIVALRY"} do
                    Teams[i]:SetHasTech(GameInfoTypes[tech], true, i, false)
                end
            end
            Players[2]:ChangeNumResourceTotal(GameInfoTypes.RESOURCE_IRON, 4)
            for i = 0, Map.GetNumPlots()-1 do
                local plot = Map.GetPlotByIndex(i)
                if plot:GetOwner() == 2 and plot:GetNumUnits() == 0 and not plot:IsCity() and not plot:IsWater() and
                   not plot:IsMountain() then
                    for unit in Players[0]:Units() do
                        if unit:IsCombatUnit() then
                            unit:SetXY(plot:GetX(), plot:GetY())
                            return string.format('{"iron":%d,"unit":[%d,%d,%d]}', GameInfoTypes.RESOURCE_IRON,
                                unit:GetID(), unit:GetUnitType(), i)
                        end
                    end
                end
            end
        end
        return old(text, state)
    end
end
""")
        super()._launch(args, settings)


def wars(view):
    return [i for i in SEATS if relation(view, i).get("war")]


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="pairs-", dir=stage.parent))
    save = Path("seed/saves/Probe.Civ5Save")
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Delegate(stage.parent, DLL, folder / "seed", stage / save, env, "duel") as host:
        for i in SEATS:
            p = host.send(f"duel view {i}")["player"]
            hand = p["draft"]
            host.duel_order(f"duel draft {i} pick {hand['round']} {1 + i % 3} {hand['revision']}", 0, False)
            unit = next(u for u in p["units"] if u["type"] == "UNIT_SETTLER")
            host.duel_order(f"duel found {i} {unit['id']} {unit['x']} {unit['y']}", 0, False)
        plan = host.send("duel view congress")
        (folder / "plan.json").write_text(json.dumps(plan))
        (folder / "baseline.json").write_text(json.dumps(host.send("state")))
        host.send("save")

    with Delegate(stage.parent, DLL, folder / "control", folder / save, env, "duel") as host:
        def refuse(seat, action, other, terms):
            assert not host.send(command(seat, action, other, terms)), (seat, action, other, terms)

        def order(seat, action, other, terms):
            host.duel_order(command(seat, action, other, terms), 0, False)

        def sign(a, b, *items):
            order(a, "offer", b, deal(*items))
            order(b, "accept", a, deal(*items))

        def views():
            return [host.send(f"duel view {i}") for i in SEATS]

        gift, other = deal((INCOME, 0, 1)), deal((INCOME, 0, 2))
        order(0, "offer", 2, gift)
        order(1, "offer", 3, other)                             # Two pairs at once
        for seat, rival in ((1, 0), (3, 0), (2, 1), (2, 3), (0, 2)):
            refuse(seat, "accept", rival, gift)                 # Only its reader can answer it.
        refuse(0, "withdraw", 1, gift)
        shown = [offers(v) for v in views()]
        assert shown == [[[0, 2, -1, *gift]], [[1, 3, -1, *other]], [[0, 2, -1, *gift]], [[1, 3, -1, *other]]], shown
        order(2, "accept", 0, gift)
        order(3, "decline", 1, other)

        unit, kind, tile = plan["unit"]
        for seat, receiver in ((0, 1), (0, 3), (2, 0), (3, 2)):
            assert not host.send(f"duel unitpresent {seat} {unit} {kind} {tile} {receiver}")
        host.duel_order(f"duel unitpresent 0 {unit} {kind} {tile} 2", 0, False)

        # A pact drags its other member into a war somebody paid for.
        sign(1, 3, *both(EMBASSY))
        sign(3, 1, *both(PACT))
        open_offer = deal((INCOME, 0, 1))
        order(2, "offer", 3, open_offer)
        sign(0, 2, (THIRD_WAR, 1, 1), (INCOME, 0, 1))
        after = views()
        assert [wars(v) for v in after] == [[], [2], [1, 3], [2]], [v.get("relations") for v in after]
        assert not any(offers(v) for v in after), "The war closes their open offer"
        refuse(0, "offer", 2, deal((THIRD_PEACE, 1, 1)))        # Seat 1 has a say in that.
        assert relation(after[2], 1)["warTurns"] > 0
        refuse(1, "offer", 2, deal(*both(PEACE)))               # Seat 2 was paid to fight for some turns.
        sign(3, 2, *both(PEACE))                                # Seat 3 was only dragged in.
        assert [wars(v) for v in views()] == [[], [2], [1], []]

        host.duel_order("duel denounce 0 3", 0, False)
        flags = [[(i, key) for i in SEATS for key in ("denounced", "denouncedBy") if relation(v, i).get(key)] for v in views()]
        assert flags == [[(3, "denounced")], [], [], [(0, "denouncedBy")]], flags
        assert not host.send("duel denounce 1 2")               # They are at war.

        # Whoever had an offer open to a player who falls can make another one.
        order(0, "offer", 3, gift)
        host.send("duel view fall 3")
        host.send("duel state")
        assert host.send("duel view fall 3")
        assert not offers(host.send("duel view 0"))
        order(0, "offer", 1, gift)
    return folder


class Summit:
    def __init__(self, args, stack, client=Delegate):
        stage = args.stage
        run = Path(tempfile.mkdtemp(prefix="live-games-", dir=stage))
        self.links = [stack.enter_context(Network(args, stage, run / f"net{i}", i, True)) for i in SEATS]
        self.games, self.count, self.orders = [], 0, []
        for i, link in enumerate(self.links):
            info = link.event()
            assert info["seat"] == i and info["next"] == 1, info
            self.match = dict(room=info["room"], build=info["build"], sequence=0)
            game = stack.enter_context(client(stage.parent, DLL, run / str(i), link.folder / "Match.Civ5Save",
                                              dict(CHM_TEST_LIVE_FRAMES="1"), "duel"))
            link.bind(game)
            assert game.send(f"duel view {i}")["seat"] == i and link.event()["joined"] == 0
            self.games.append(game)
        rows = [self.receipt(i) for i in SEATS]
        assert all(row["opened"] == 0 for row in rows), rows
        wait_until(max(row["deadline"] for row in rows))

    def receipt(self, i):
        while "verified" in (event := self.links[i].event()):
            assert not event["correction"], event
        return event

    def settle(self, expected):
        rows = [self.receipt(i) for i in SEATS]
        self.count += 1
        self.orders.append(expected)
        assert all(r["settled"] == self.count and r["command"] == expected for r in rows), (expected, rows)
        print(self.count, expected, flush=True)

    def act(self, i, action, other, terms):
        held = self.games[i].send(f"duel view bargain {action} {other} " + " ".join(map(str, terms)))
        assert held == click(i, action, other, terms), held
        self.settle(command(i, action, other, terms))

    def sign(self, a, b, *items):
        self.act(a, "offer", b, deal(*items))
        self.act(b, "accept", a, deal(*items))

    def views(self):
        return [game.send(f"duel view {i}") for i, game in enumerate(self.games)]

    def tell(self, i, to, text):
        assert self.games[i].send(f"duel view tell {to} " + text.encode().hex())

    def heard(self, text, seats):
        """Wait for the readers, then return everyone who has the line."""
        until = monotonic() + 5
        while True:
            have = [i for i in seats if any(text in words for _, words in self.games[i].send("duel view heard"))]
            if have == list(seats):
                return
            assert monotonic() < until, (text, seats, have)
            sleep(.05)


def summit(args):
    plan = json.loads((args.stage / "plan.json").read_text())
    with ExitStack() as stack:
        table = Summit(args, stack)
        x = [view["city"]["x"] for view in table.views()]
        west = sorted(sorted(SEATS, key=lambda i: (x[i], i))[:2])

        lines = {"private from 0 to 2": (0, 2, {0, 2}), "private from 3 to 1": (3, 1, {1, 3}),
                 "to the west": (west[0], -2, set(west)), "to the east": (min(set(SEATS) - set(west)), -2, set(SEATS) - set(west))}
        for text, (sender, to, _) in lines.items():
            table.tell(sender, to, text)
        for i in SEATS:                                         # Later lines prove the earlier ones are not on the way.
            table.tell(i, -1, f"to everyone from {i}")
        for i in SEATS:
            table.heard(f"to everyone from {i}", SEATS)
        for i, game in enumerate(table.games):
            seen = {words for sender, words in game.send("duel view heard") if sender >= 0}
            assert seen & lines.keys() == {text for text, (_, _, readers) in lines.items() if i in readers}, (i, seen)
        print("Private and side lines reached only their readers", flush=True)

        unit, kind, tile = plan["unit"]
        assert table.games[0].send(f"duel view present {unit}") == [0, 0, -112, unit, kind, tile, 2, 0]
        table.settle(f"duel unitpresent 0 {unit} {kind} {tile} 2")
        table.act(0, "offer", 2, deal((INCOME, 0, 1), (RESOURCE, 1, plan["iron"], 2)))
        table.act(1, "offer", 3, deal(*both(EMBASSY)))
        assert [len(offers(v)) for v in table.views()] == [1] * 4
        table.act(3, "accept", 1, deal(*both(EMBASSY)))
        table.act(2, "accept", 0, deal((INCOME, 0, 1), (RESOURCE, 1, plan["iron"], 2)))
        table.sign(3, 1, *both(PACT))
        table.act(2, "offer", 3, deal((INCOME, 0, 1)))
        table.sign(0, 2, (THIRD_WAR, 1, 1), (INCOME, 0, 1))
        assert [wars(v) for v in table.views()] == [[], [2], [1, 3], [2]]
        table.sign(3, 2, *both(PEACE))
        assert [wars(v) for v in table.views()] == [[], [2], [1], []]
        assert table.games[3].send("duel view denounce 0") == [0, 3, -111, 0, 0, 0, 0, 0]
        table.settle("duel denounce 3 0")

        # One player's helper stops. The rest keep talking, and the sender learns who missed a line.
        table.links[3].p.stdin.close()
        table.links[3].p.wait(timeout=15)
        table.heard("", range(3))
        until = monotonic() + 10
        while True:
            table.tell(0, 3, "are you there")
            sleep(.2)
            if any("is offline" in words for _, words in table.games[0].send("duel view heard")):
                break
            assert monotonic() < until
        table.tell(1, -1, "still three of us")
        table.heard("still three of us", range(3))
        views = table.views()
    # A fresh game core that replays the journal must agree with all four.
    with Delegate(args.stage.parent, DLL, args.stage / "replay", args.stage / "seed/saves/Probe.Civ5Save",
                  dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as host:
        for order in table.orders:
            host.duel_order(order, 0, False)
        for i in SEATS:
            replayed = host.send(f"duel view {i}")
            assert replayed == views[i], (i, {k: (replayed.get(k), views[i].get(k)) for k in replayed.keys() | views[i].keys()
                                              if replayed.get(k) != views[i].get(k)})
    for i in SEATS:
        with observe(args, i) as channel:
            assert channel.request("catchup", **table.match)["sequence"] == table.count
            answer = channel.request("report", sequence=table.count, observed=views[i])
            while "matched" not in answer:                      # The clock and the player list arrive in between.
                assert answer.keys() <= {"timer", "roster"}, (i, answer)
                answer = channel.read()
    print("All four games match the server after", table.count, "orders", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        args.stage = args.stage.resolve()
        summit(args)
