# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Exchange embassies and open borders through the two Civ V trade screens."""
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import tempfile

from deal_terms import BORDERS, EMBASSY, PEACE, both, click, command, deal, offers, relation
from launcher_live import Network, observe, play
from launcher_live_opening import collect
from launcher_live_peace import TradePlayer
from online import arguments
from peer import Peer
from run import DLL


TERMS = dict(embassy=deal(*both(EMBASSY)), borders=deal(*both(BORDERS)), one=deal((EMBASSY, 0)))


class Scene(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
local before = DuelRequest
function DuelRequest(text, state)
    if text ~= "duel view unlock" then return before(text, state) end
    Teams[0]:Meet(1, true)
    for i = 0, 1 do
        Teams[i]:SetHasTech(GameInfoTypes.TECH_WRITING, true, i, false)
        Teams[i]:SetHasTech(GameInfoTypes.TECH_CIVIL_SERVICE, true, i, false)
    end
    return tostring(Game.GetDealDuration())
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="borders-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    save = Path("seed/saves/Probe.Civ5Save")
    with Scene(stage.parent, DLL, folder / "seed", stage / save, env, "duel") as host:
        for i in (0, 1):
            p = host.send(f"duel view {i}")["player"]
            hand = p["draft"]
            host.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            unit = next(u for u in p["units"] if u["type"] == "UNIT_SETTLER")
            host.duel_order(f"duel found {i} {unit['id']} {unit['x']} {unit['y']}", 0, False)
        embassy, borders = TERMS["embassy"], TERMS["borders"]
        assert not host.send(command(0, "offer", 1, embassy))
        host.send("duel view unlock")
        assert not host.send(command(1, "offer", 0, borders))
        (folder / "baseline.json").write_text(json.dumps(host.send("state")))
        host.send("save")
    with Peer(stage.parent, DLL, folder / "controls", folder / save, env, "duel") as host:
        host.duel_order(command(0, "offer", 1, embassy), 0, False)
        assert not host.send(command(0, "accept", 1, embassy))
        assert not host.send(command(1, "accept", 0, borders))
        host.duel_order(command(1, "accept", 0, embassy), 0, False)
        assert not host.send(command(1, "accept", 0, embassy))
        host.duel_order(command(1, "offer", 0, borders), 0, False)
        host.duel_order("duel war 0 1", 0, False)
        assert not host.send(command(0, "accept", 1, borders))
        assert not offers(host.send("duel view 0"))
        host.duel_order(command(1, "offer", 0, deal(*both(PEACE))), 0, False)
    return folder


def views(games):
    return [g.send(f"duel view {i}") for i, g in enumerate(games)]


def trade(games, receipt, report, outage):
    embassies = dict(ourEmbassy=1, theirEmbassy=1)

    def send(i, item, action):
        terms = TERMS[item]
        held = games[i].send("duel view negotiate " + (item if action == "offer" else action))
        assert held == click(i, action, 1-i, terms), held
        assert collect(receipt, report) == command(i, action, 1-i, terms)
        for seat, view in enumerate(views(games)):
            assert offers(view) == ([[i, 1-i, -1, *terms]] if action == "offer" else []), view.get("deals")
            assert relation(view, 1-seat) == (embassies if item == "borders" or action == "accept" else {}), view

    for i in (0, 1):  # One player can give an embassy without asking for one.
        send(i, "one", "offer")
        send(i, "one", "withdraw")
    send(1, "embassy", "offer")
    send(0, "embassy", "decline")
    send(0, "embassy", "offer")
    send(1, "embassy", "accept")
    send(0, "borders", "offer")
    send(0, "borders", "withdraw")
    send(1, "borders", "offer")


def rejoin(args):
    stage = args.stage.resolve()
    run, = stage.glob("live-games-*")
    report = json.loads((run / "results.json").read_bytes())
    games, links = [], []
    with ExitStack() as stack:
        for i in (0, 1):
            folder = run / f"return{i}"
            link = stack.enter_context(Network(args, stage, folder, i, True))
            info = link.event()
            game = stack.enter_context(TradePlayer(stage.parent, DLL, folder / str(i), folder / "Match.Civ5Save",
                                                   dict(CHM_TEST_LIVE_FRAMES="1"), "duel"))
            link.bind(game)
            assert game.send(f"duel view {i}") == report["views"][i]
            assert link.event()["joined"] == info["next"] - 1 == len(report["decisions"])
            games.append(game)
            links.append(link)

        def receipt(i):
            event = links[i].event()
            while "verified" in event or "opened" in event:
                assert not event.get("correction"), event
                event = links[i].event()
            return event

        borders = TERMS["borders"]
        assert games[0].send("duel view negotiate accept") == click(0, "accept", 1, borders)
        assert collect(receipt, report) == command(0, "accept", 1, borders)
        final = views(games)
        for i, view in enumerate(final):
            assert relation(view, 1-i) == dict(ourEmbassy=1, theirEmbassy=1, ourBorders=1, theirBorders=1), view
            duration, = [row[2] for row in view["deals"] if row[3:] == borders]
            assert duration > 0, view["deals"]
    for i, view in enumerate(final):
        with observe(args, i) as channel:
            match = channel.request("catchup", room=info["room"], build=info["build"], sequence=0)
            assert match["sequence"] == len(report["decisions"])
            assert channel.request("report", sequence=match["sequence"], observed=view) == {"matched": True}
    print("Both fresh joins restored the proposal and opened both borders for", duration, "turns.")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        play(args, trade, TradePlayer, assigned=True)
        rejoin(args)
