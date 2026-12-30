# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Repair culture and faith without counting income twice or changing a free choice."""
import json
from pathlib import Path
import sys
import tempfile

from coordinator import local_differences
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_live_status import StatusClient, wait
from online import arguments
from research_live import seed
from run import DLL


class Balances(StatusClient):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local prior = DuelRequest
function DuelRequest(text, state)
    local p = Players[Game.GetActivePlayer()]
    if text == "duel view earnings seed" then
        for seat = 0, 1 do
            local player = Players[seat]
            player:SetJONSCulture(player:GetNextPolicyCost() + 3)
            player:ChangeFaith(3)
        end
        return "true"
    elseif text == "duel view lost earnings" then
        p:ChangeJONSCulture(-1)
        p:ChangeFaith(-1)
    elseif text == "duel view duplicate earnings" then
        p:ChangeJONSCulture(1)
        p:ChangeFaith(1)
    elseif text == "duel view changed entitlement" then
        p:SetNumFaithGreatPeople(1)
        p:ChangeFaith(-1)
    elseif text == "duel view restore entitlement" then
        p:SetNumFaithGreatPeople(0)
    else
        return prior(text, state)
    end
    local faith = Game.ChmProbeEarnings()
    return string.format("[%d,%d,%d,%d]", p:GetJONSCulture(), p:GetJONSCultureEverGenerated(), p:GetFaith(), faith)
end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="earnings-", dir=stage.parent))
    env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    source = seed(stage, folder)
    with Balances(stage.parent, DLL, folder / "seed", source, env, "duel") as server:
        assert server.send("duel view earnings seed")
        for i in (0, 1):
            server.duel_order(f"duel policy {i} branch 0", 0, False)
            server.duel_order(f"duel research {i} 1", 0, False)
        before = server.send("duel view 0")
        assert before["policies"] and before["culture"] == 3 and before["faith"] == 3, before
        for field, threshold in (("culture", "policyCost"), ("faith", "faithThreshold")):
            key = field + "Earned"
            # An independent lifetime discrepancy or a newly affordable
            # policy/pantheon needs more than a balance correction.
            history = dict(before, **{key: before[key] + 1})
            gain = before[threshold] - before[field]
            eligible = dict(before, **{field: before[threshold], key: before[key] + gain})
            assert local_differences(0, 0, history, before, True) is None
            assert local_differences(0, 0, eligible, before, True) is None
        lost = dict(before, faith=2)
        assert local_differences(0, 0, lost, before, False) is None
        purchases = before["faithBought"].copy()
        purchases[3] += 1  # A Great Scientist can have been spent already.
        assert local_differences(0, 0, dict(lost, faithBought=purchases), before, True) is None
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    # Spend the same amount on Liberty instead of Tradition in the real SDK.
    with Balances(stage.parent, DLL, folder / "alternative", source, env, "duel") as server:
        assert server.send("duel view earnings seed")
        for i in (0, 1):
            server.duel_order(f"duel policy {i} branch {1-i}", 0, False)
            server.duel_order(f"duel research {i} 1", 0, False)
        server.send("duel view lost earnings")
        other = server.send("duel view 0")
        assert other["policies"] != before["policies"]
        # The numbers for the whole game cover the other player's choices too.
        wanted = dict(before, culture=2, faith=2, **{k: other[k] for k in ("policies", "branches", "whole")})
        assert other == wanted, {k: (wanted.get(k), other.get(k)) for k in {*wanted, *other} if wanted.get(k) != other.get(k)}
        assert local_differences(0, 0, other, before, True) is None
    return folder


def verify(games, receipt, report, outage):
    def views():
        return [g.send(f"duel view {i}") for i, g in enumerate(games)]

    before = views()
    for i, fault in enumerate(("lost", "duplicate")):
        view = before[i]
        balance = -1 if i == 0 else 1
        changed = games[i].send(f"duel view {fault} earnings")
        assert changed == [view["culture"] + balance, view["cultureEarned"] + i,
                           view["faith"] + balance, view["faithEarned"] + i]
        check = receipt(i, during=True)
        assert check["correction"] == "culture,faith" and check["settled"] == 0 and not check["closing"]
        assert views() == before

    first, second = games
    assert first.send("turngate click")["held"] == [1, 0, 0, 13]
    assert collect(receipt, report) == "duel complete 0"
    view = first.send("duel view 0")
    assert not view["faithPeople"]
    first.send("duel view changed entitlement")
    assert second.send("turngate click")["held"] == [1, 0, 1, 13]
    wait(first, [0, 3, 2], timeout=9)
    seen = first.send("duel view 0")
    assert seen == dict(view, faithPeople=1, faith=view["faith"] - 1, whole=seen["whole"])
    assert second.send("duel view 1")["player"]["turn"] == 0
    first.send("duel view restore entitlement")
    assert collect(receipt, report) == "duel complete 1"
    shared_opening(1, receipt, report)
    assert [row["correction"] for row in report["checks"][0] if row["closing"]] == ["faith"]
    assert not any(report["recoveries"])
    for old, new in zip(before, views()):
        assert new["previousCulture"] == old["cultureEarned"]
        assert new["faithEarned"] == old["faithEarned"] and new["policies"] == old["policies"]
    print("Both balances and lifetime totals restored. The distinct free choice held the turn.", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), verify, Balances, assigned=True)
