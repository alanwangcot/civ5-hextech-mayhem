# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Select Wealth and Research through stock and EUI, switch jobs and reload both seats."""
from functools import partial
import json
from pathlib import Path
import sys
import tempfile

from launcher_live import Network, play, shared_opening
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from peer import Peer
from run import DLL


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
local prior = DuelRequest
function DuelRequest(text, state)
    local seat = tonumber(text:match("^duel view unlock ([01])$"))
    if not seat then return prior(text, state) end
    local p = Players[seat]
    local id = seat == 0 and GameInfoTypes.PROCESS_WEALTH or GameInfoTypes.PROCESS_RESEARCH
    local city = p:GetCapitalCity()
    assert(not Game.ChmProbeProductionOrder(seat, city:GetID(), OrderTypes.ORDER_MAINTAIN, id, 0, false))
    Teams[p:GetTeam()]:SetHasTech(GameInfoTypes[GameInfo.Processes[id].TechPrereq], true, seat, false)
    assert(city:CanMaintain(id))
    return tostring(id)
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="process-", dir=stage.parent))
    source = stage / "seed/saves/Probe.Civ5Save"
    with Fixture(stage.parent, DLL, folder / "seed", source,
                 dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as server:
        for i in (0, 1):
            p = server.send(f"duel view {i}")["player"]
            hand = p["draft"]
            server.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            settler = next(u for u in p["units"] if u["type"] == "UNIT_SETTLER")
            server.duel_order(f"duel found {i} {settler['id']} {settler['x']} {settler['y']}", 0, False)
            city = server.send(f"duel view {i}")["city"]["id"]
            item = server.send(f"duel view unlock {i}")
            assert server.send(f"duel view produce {i} {city} maintain {item}")
            assert not server.send(f"duel view produce {i} {city} maintain 999999")
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    return folder


class City(Player):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
local prior = DuelRequest
function DuelRequest(text, state)
    if text ~= "duel view income" then return prior(text, state) end
    local p = Players[Game.GetActivePlayer()]
    return string.format("[%d,%d]", p:CalculateGoldRateTimes100(), p:GetScienceTimes100())
end
""")
        super()._launch(args, settings)


def balance(view):
    return view["gold100"], view["researchQueue"][0][1]


def processes(saved, games, receipt, report, outage):
    rates, initial = [], []
    for i, game in enumerate(games):
        before = game.send(f"duel view {i}")
        tech = min(game.send("duel view research"))
        assert game.send(f"duel view science popup {tech}")
        assert collect(receipt, report) == f"duel research {i} {tech}"
        initial.append(balance(game.send(f"duel view {i}")))
        city = before["city"]["id"]
        choices = {r["name"]: r["item"] for r in game.send("duel view production")}
        job = choices[("PROCESS_WEALTH", "PROCESS_RESEARCH")[i]]
        scout = choices["UNIT_SCOUT"]

        def choose(mode, kind, item):
            suffix = "" if mode == "livepopup" else " " + mode
            held = game.send(f"duel view {mode} {city} {kind} {item}")
            assert held[:6] == [0, i, -3, 4 if kind == "maintain" else 0, city, item], held
            assert collect(receipt, report) == f"duel produce {i} {city} {kind} {item}" + suffix

        base = game.send("duel view income")
        choose("livepopup", "maintain", job)
        active = game.send("duel view income")
        print(("Wealth", "Research")[i], "rates in hundredths", base, "to", active, flush=True)
        assert active[i] > base[i] and active[1-i] == base[1-i]
        assert not game.send(f"duel view replace {city} maintain {job}")
        choose("replace", "train", scout)
        assert game.send("duel view income") == base
        choose("append", "maintain", job)
        assert game.send("duel view income") == base
        assert game.send(f"duel view {i}")["city"]["tail"] == [[4, job]]
        assert game.send(f"duel view modify {city} 0 -1")
        assert collect(receipt, report) == f"duel queue {i} {city} 0"
        assert game.send("duel view income") == active
        assert game.send(f"duel view {i}")["city"]["process"] == job
        assert balance(game.send(f"duel view {i}")) == initial[i]
        rates.append(active)
        for unit in before["player"]["units"]:
            assert game.send(f"duel view action {unit['id']} 4")["order"]
            assert collect(receipt, report).startswith(f"duel skip {i} {unit['id']} ")
    for i, game in enumerate(games):
        assert game.send(f"duel view can end {i}"), game.send("duel view needs")
        assert game.send("duel view endnow") == [1, 0, i, 13], game.send("duel view needs")
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    for i, game in enumerate(games):
        view = game.send(f"duel view {i}")
        assert balance(view) == tuple(a + b for a, b in zip(initial[i], rates[i]))
        assert not any(check["correction"] for check in report["checks"][i])
        saved.append((view, game.send("duel view income")))


def rejoin(args, seat, expected):
    stage = args.stage.resolve()
    folder = Path(tempfile.mkdtemp(prefix="process-return-", dir=stage))
    with Network(args, stage, folder, seat, True) as link:
        info = link.event()
        with City(stage.parent, DLL, folder / str(seat), folder / "Match.Civ5Save",
                  dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
            link.bind(game)
            view = game.send(f"duel view {seat}")
            assert link.event()["joined"] == info["next"] - 1
            verified = link.event()
            assert verified["verified"] == 1 and not verified["correction"], verified
            assert (view, game.send("duel view income")) == expected
            assert game.send(f"duel view {seat}") == view
            print("Fresh join preserved process, income and balances for", seat, flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        saved = []
        play(args, partial(processes, saved), City, assigned=True)
        for i, expected in enumerate(saved):
            rejoin(args, i, expected)
