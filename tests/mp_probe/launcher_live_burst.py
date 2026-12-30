# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Choose production three times and press End Turn before the first answer comes. All of it follows in order."""
from time import sleep

from launcher_live import play, shared_opening
from launcher_live_feedback import FeedbackClient
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments


class Client(Player, FeedbackClient):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local previous = DuelRequest
function DuelRequest(text, state)
    if text == "duel view city clicks" then
        -- Repeating the current focus is harmless. Removing a job that is
        -- not in the queue is a refused click.
        local city = Players[Game.GetActivePlayer()]:GetCapitalCity()
        assert(Game.ChmProbeSubmitCitizen(city, 0, city:GetFocusType()))
        assert(Game.ChmProbeSubmitQueue(city, 99))
        return "true"
    end
    local scout, warrior = text:match("^duel view rapid (%d+) (%d+)$")
    if not scout then return previous(text, state) end
    -- One frame guarantees the initial order is still pending.
    local function append(item)
        return DuelRequest("duel view append 8192 train " .. item, state)
    end
    local sent = append(scout)
    append(scout)  -- As in Civ V, a second click on the same choice adds another one.
    append(warrior)
    assert(DuelRequest("duel view endnow", state) == "[]")
    return sent
end
end
""")
        super()._launch(args, settings)


def exercise(games, receipt, report, outage):
    def click(i, action, sent):
        assert games[i].send("duel view " + action)
        assert collect(receipt, report) == f"duel {sent}"

    for i, game in enumerate(games):
        units = {u["type"]: u for u in game.send(f"duel view {i}")["player"]["units"]}
        x, y = units["UNIT_SETTLER"]["x"], units["UNIT_SETTLER"]["y"]
        click(i, f"hand pick {2-i}", f"draft {i} pick 1 {2-i} 3")
        click(i, "action 8192 21", f"found {i} 8192 {x} {y}")
        choices = {r["name"]: r["item"] for r in game.send("duel view production")}
        scout, warrior = choices["UNIT_SCOUT"], choices["UNIT_WARRIOR"]
        click(i, "livepopup 8192 construct 28", f"produce {i} 8192 construct 28")
        click(i, "science tree 1", f"research {i} 1")
        click(i, "action 16385 4", "skip {} 16385 {x} {y}".format(i, **units["UNIT_WARRIOR"]))
        assert not game.send("duel view alerts")
        assert game.send("duel view city clicks")
        declined, = game.send("duel view alerts")
        assert ("Choose another action", "請改選其他操作")[i] in declined
        click(i, f"rapid {scout} {warrior}", f"produce {i} 8192 train {scout} append")
        assert collect(receipt, report) == f"duel produce {i} 8192 train {scout} append"
        assert collect(receipt, report) == f"duel produce {i} 8192 train {warrior} append"
        assert collect(receipt, report) == f"duel complete {i}"
        assert not any(g.send("duel view alerts") for g in games)
        assert game.send(f"duel view queue {i} 8192") == [[1, 28], [0, scout], [0, scout], [0, warrior]]
        if not i:
            # Carthage is still playing. A click that changes nothing or is
            # refused right here does not take back Rome's End Turn.
            sleep(2)  # The same notice appears at most once every two seconds.
            assert game.send("duel view city clicks")
            declined, = game.send("duel view alerts")
            assert "Choose another action" in declined, declined
    shared_opening(1, receipt, report)


if __name__ == "__main__":
    play(arguments(__doc__), exercise, Client, assigned=True)
