# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Spend a Great Library choice on the current topic or a different technology."""
import json
import os
from pathlib import Path
import sys
import tempfile

from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from research_live import ResearchClient, seed
from run import DLL


class Award(Peer):
    def _launch(self, args, settings):
        # Use the SDK notification and award counter from Great Library completion.
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
local duel = DuelRequest
function DuelRequest(text, state)
    if text ~= "duel view award" then return duel(text, state) end
    for i = 0, 1 do Players[i]:ChooseTech(1, "Great Library", -1) end
    return "true"
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="discovery-", dir=stage.parent))
    source = seed(stage, folder)
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Award(stage.parent, DLL, folder / "seed", source, env, "duel") as server:
        tech = min(server.send("duel view research"))
        for i in (0, 1):
            assert not server.send(f"duel view research {i} {tech} 1")
            server.duel_order(f"duel research {i} {tech}", 0, False)
            assert server.send(f"duel view can end {i}")
        assert server.send("duel view award")
        for i in (0, 1):
            assert not server.send(f"duel view can end {i}")
            assert not server.send(f"duel view research {i} {tech} 2")
            assert server.send(f"duel view research {i} {tech} 1")
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    return folder


def discovery(games, receipt, report, outage):
    grants = []
    for i, game in enumerate(games):
        before = game.send(f"duel view {i}")
        choices = game.send("duel view research")
        assert before["freeTechs"] == 1 and before["tech"] in choices
        other = next(t for t in choices if t != before["tech"])
        tech = other if i else before["tech"]
        assert not game.send(f"duel view science popup {other}")
        # Civ V ignores Shift in the technology tree while a technology is free.
        source = "shift" if i else "free"
        click = game.send(f"duel view science {source} {tech}")
        assert click == [0, i, -4, tech, 1, 0, 0, 0], click
        assert collect(receipt, report) == f"duel research {i} {tech} 1"
        grants.append([i, tech, 0])
        assert all(g.send("duel view grants") == grants for g in games)
        assert not game.send(f"duel view science free {other}")
        after = game.send(f"duel view {i}")
        assert after["freeTechs"] == 0 and not game.send("duel view science")["native"]
        if i:
            assert (after["tech"], after["progress"]) == (before["tech"], before["progress"])
        else:
            assert after["tech"] == -1 and game.send("duel view science")["blocked"]
            assert game.send(f"duel view science popup {other}") == [0, i, -4, other, 0, 0, 0, 0]
            assert collect(receipt, report) == f"duel research {i} {other}"
        assert game.send(f"duel view can end {i}")
    print("Each team learned the selected technology once", grants)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        if os.getenv("CHM_TEST_EUI"):
            ResearchClient.eui = Path(os.environ["CHM_TEST_EUI"])
        play(arguments(__doc__), discovery, ResearchClient, assigned=True)
