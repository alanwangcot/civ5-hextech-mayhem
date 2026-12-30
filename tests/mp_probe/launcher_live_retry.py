# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Keep a mandatory turn check open until a transient city difference settles."""
from launcher_live import play, shared_opening
from launcher_live_feedback import FeedbackClient
from launcher_live_opening import OpeningClient, collect, opening
from launcher_live_status import StatusClient, wait
from online import arguments


class Player(OpeningClient, StatusClient, FeedbackClient):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
    local duel = DuelRequest
    function DuelRequest(text, state)
        local city = Players[Game.GetActivePlayer()]:GetCapitalCity()
        if text == "duel view pending growth" then
            city:ChangeFood(city:GrowthThreshold())
            city:ChangeProduction(1)
        elseif text == "duel view settle growth" then
            city:ChangeFood(1 - city:GrowthThreshold())
        else
            return duel(text, state)
        end
        return tostring(city:GetFoodTimes100())
    end
end
""")
        super()._launch(args, settings)


def retry(games, receipt, report, outage):
    opening(games, receipt, report, outage)
    first, second = games
    assert first.send("turngate click")["held"] == [1, 0, 0, 13]
    assert collect(receipt, report) == "duel complete 0"
    before = first.send("duel view 0")["city"]
    # A client in the middle of growth cannot be repaired, even though
    # the independent production error would normally be eligible.
    excess = first.send("duel view pending growth")
    assert excess == before["food100"] + 100 * before["growth"]
    assert second.send("turngate click")["held"] == [1, 0, 1, 13]
    wait(first, [0, 3, 2], timeout=9)
    assert second.send("duel view roster") == [1, 2, 2]
    assert first.send("duel view 0")["city"] == dict(before, food100=excess, production100=before["production100"]+100)
    assert second.send("duel view 1")["player"]["turn"] == 0
    message, = first.send("duel view alerts")
    assert "match the server" in message and not second.send("duel view alerts")

    # Remove only the transient condition. The remaining two differences
    # must clear through the regular game thread before the held turn opens.
    assert first.send("duel view settle growth") == before["food100"] + 100
    assert collect(receipt, report) == "duel complete 1"
    shared_opening(1, receipt, report)
    wait(first, [0, 2, 2])
    assert not any(report["recoveries"])
    assert [row["correction"] for row in report["checks"][0] if row["closing"]] == ["food,city"]
    assert not any(g.send("duel view alerts") for g in games)
    print("Held the original turn, restored food and production, then opened the next turn once.", flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), retry, Player, assigned=True)
