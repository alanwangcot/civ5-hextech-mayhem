# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Show one local notice for a declined order and allow the next legal click."""
from pathlib import Path

from launcher_live import play
from launcher_live_opening import collect
from online import arguments
from peer import Peer


class FeedbackClient(Peer):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        source = Path(__file__).with_name("OrderFeedback.lua").read_text(encoding="utf-8")
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local Locale = { GetCurrentLanguage = function()
    return { Type = Game.GetActivePlayer() == 0 and "en_US" or "zh_Hant_HK" }
end }
local alerts = {}
local Events = { GameplayAlertMessage = function(text) alerts[#alerts+1] = '"' .. text .. '"' end }
""" + source + """
local duel = DuelRequest
function DuelRequest(text, state)
    if text == "duel view alerts" then
        local previous = alerts
        alerts = {}
        return "[" .. table.concat(previous, ",") .. "]"
    end
    local action, id, x, y = text:match("^duel view burst (%a+) (%d+) (%d+) (%d+)$")
    if action then
        assert(ProbeSelect(tonumber(id)))
        local here = Players[Game.GetActivePlayer()]:GetUnitByID(tonumber(id)):GetPlot()
        for n=1,3 do
            if action ~= "move" then
                Game.SelectionListGameNetMessage(GameMessageTypes.GAMEMESSAGE_PUSH_MISSION,
                    assert(GameInfoTypes[action == "shift" and "MISSION_REBASE" or "MISSION_ROUTE_TO"]),
                    tonumber(x), tonumber(y), 0, false, action == "shift")
            else
                Game.SelectionListMove(n > 1 and here or Map.GetPlot(tonumber(x), tonumber(y)), false, false)
            end
        end
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
    return duel(text, state)
end
end
""")
        super()._launch(args, settings)


def feedback(games, receipt, report, outage):
    for seat, actor in enumerate(games):
        other = games[1-seat]

        def notice(english, chinese):
            messages = actor.send("duel view alerts")
            assert len(messages) == 1 and (english, chinese)[seat] in messages[0], messages
            assert not other.send("duel view alerts")
            print(seat, *messages)

        before = actor.send(f"duel view {seat}")
        choice = actor.send("duel choices")[0]
        uid, x, y = choice["unit"], choice["toX"], choice["toY"]
        assert not actor.send(f"duel view burst route {uid} {x} {y}")
        notice("Order declined", "指令未獲接受")  # This unit cannot build roads
        assert not actor.send(f"duel view burst shift {uid} {x} {y}")
        notice("Release Shift", "放開 Shift")  # Only moves and roads can be queued
        assert actor.send(f"duel view {seat}") == before
        # Two clicks back to where it stands follow a valid move in the same frame.
        # They count once. The unit returns, now or on later turns.
        assert actor.send(f"duel view burst move {uid} {x} {y}") == [0, seat, uid, 0, x, y, 0, 0]
        assert list(map(int, collect(receipt, report).split()[3:8])) == [seat, uid, 0, x, y]
        print(collect(receipt, report), flush=True)
        assert not any(game.send("duel view alerts") for game in games)


if __name__ == "__main__":
    play(arguments(__doc__), feedback, FeedbackClient, assigned=True)
