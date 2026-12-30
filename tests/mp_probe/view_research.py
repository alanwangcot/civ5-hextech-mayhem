# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Repair only unfinished science on the current topic. Refuse a stale grant after a switch."""
import argparse
from contextlib import ExitStack
from pathlib import Path
import tempfile
from types import SimpleNamespace

from coordinator import Match
from research_live import ResearchClient, seed
from run import DLL
from view_live import Client


class Topic(ResearchClient):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local prior = DuelRequest
    function DuelRequest(text, state)
        local p = Players[0]
        local team = Teams[p:GetTeam()]:GetTeamTechs()
        local amount = text:match("^duel view pottery (%d+)$")
        if amount then
            team:SetResearchProgressTimes100(GameInfoTypes.TECH_POTTERY, tonumber(amount), 0)
            return tostring(team:GetResearchProgressTimes100(GameInfoTypes.TECH_POTTERY))
        end
        if text == "duel view pottery" then
            return tostring(team:GetResearchProgressTimes100(GameInfoTypes.TECH_POTTERY))
        end
        if text == "duel view switch" then
            assert(p:PushResearch(GameInfoTypes.TECH_MINING, true))
            return tostring(p:GetCurrentResearch())
        end
        return prior(text, state)
    end
end
""")
        super()._launch(args, settings)


def check(stage):
    run = Path(tempfile.mkdtemp(prefix="view-research-", dir=stage))
    mode = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Topic(stage.parent, DLL, run / "scene", seed(stage, run), mode, "duel") as scene:
        pottery, writing, _, _ = scene.send("duel view science route")
        scene.duel_order(f"duel research 0 {writing}", 0, False)
        assert scene.send("duel view pottery 237") == 237
        save = scene.send("save")

    with ExitStack() as stack:
        server = stack.enter_context(Topic(stage.parent, DLL, run / "server", save, mode, "duel"))
        match = SimpleNamespace(game=server, scenario="duel", sequence=0, turn=0, room="test", hosted=True)
        client = Client(stack, stage, run, 0, save, Topic)
        other = Client(stack, stage, run, 1, save, Topic)

        def compare(view):
            return Match.compare(match, 0, dict(sequence=0, observed=view))

        expected = client.poll(1)
        assert compare(expected) == dict(matched=True)
        assert expected["researchQueue"] == [[pottery, 237], [writing, 0]]
        cost = expected["cost100"]
        assert cost % 100 and not expected["overflow100"]
        assert client.game.send("duel view pottery 236") == 236
        drift = client.poll(2)
        grant = compare(drift)["research"]
        assert grant == [0, 0, pottery, cost, 0, 236, 237]
        # One hundredth of a beaker is invisible in the whole-number readout.
        assert drift["progress"] == expected["progress"] == 2
        for change in (dict(researchQueue=[[pottery, 236], [writing, 1]]),
                       dict(researchQueue=[[pottery, cost], [writing, 0]], progress=cost // 100),
                       dict(freeTechs=1), dict(overflow100=1), dict(cost100=cost+1)):
            assert compare(dict(drift, **change)) == dict(unhandled=True)

        # The actual SDK threshold is below its rounded display price.
        fields = grant[2:]
        assert client.poll(2, -40, [*fields[:-1], cost]) == drift
        assert client.poll(3) == drift
        assert client.poll(3, -40, fields) == expected
        assert not client.game.send("duel view grants")
        assert other.game.send("duel view pottery") == 237

        assert client.game.send("duel view pottery 236") == 236
        assert client.poll(4) == drift
        switched = client.game.send("duel view switch")
        assert switched != pottery
        after = client.poll(4, -40, fields)
        assert after["researchQueue"] == [[switched, 0]] and compare(after) == dict(unhandled=True)
        assert client.game.send("duel view pottery") == 236
        assert not client.game.send("duel view grants")
        print("Restored 2.36 to 2.37, kept Writing queued. Refused completion and a stale topic.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    check(parser.parse_args().stage.resolve())
