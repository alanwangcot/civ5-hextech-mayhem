# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Select two Chronoshift riders, found the capital, remove the lost Settler and land on turn 2."""
import json
from pathlib import Path
import sys
import tempfile

from coordinator import local_differences
from fresh_stage import stage_opening
from launcher_live import play, shared_opening
from launcher_live_opening import collect
from launcher_retail import companion
from online import arguments
from peer import QUICK_DUEL
from promotion_live import PromotionPlayer
from run import ROOT


def prepare(work):
    stage = Path(tempfile.mkdtemp(prefix="chrono-", dir=work))
    # This ordinary Quick Duel deals Chronoshift to Carthage in the opening hand.
    _, baseline = stage_opening(work, stage, dict(QUICK_DUEL, seeds=dict(map=1750, sync=156971033)))
    assert baseline["draft"]["slots"][0] == [88, False]
    (stage / "baseline.json").write_text(json.dumps(baseline))
    return stage


class Chrono(PromotionPlayer):
    def _launch(self, args, settings):
        hud = (ROOT / "ui/CHMDraft.lua").read_text(encoding="utf-8-sig")

        def part(first, last):
            start = hud.index(first)
            return hud[start:hud.index(last, start)]

        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local USE = 1173
local actor, pending, notice, focusUnit, rows
local language = "en_US"
local Controls = {Shade = {IsHidden = function() return true end}}
local Events = { GameplayAlertMessage = function() end }
local UI = { GetHeadSelectedUnit = function() end }
local CHMActions = {MapHint = function() return "" end, Step = function() return 1 end}
local function ui(key) return key end
local function unitLabel(unit) return tostring(unit:GetID()) end
local function draw() end
local function updateLauncher() end
local function updateCurtain() end
local function addTarget(label, title, callback, tip, detail)
    local key = detail and detail.unit:GetID() or label
    assert(not rows[key])
    rows[key] = callback
end
""" + part("local function ownUnits(", "-- Map picks") +
            part("local function mapOption(", "-- Keep a selected") +
            part("local function markedDrop(", "local function manualAction(") +
            part("local function use(", "-- End Turn can put") +
            part("GameEvents.ChmCommandResult.Add(", "Controls.Close:RegisterCallback(") + """
local function mapPick(card)
    assert(Game.ChmCanUse(card, 205, mapOption(card)))
    use(card, 205, mapOption(card), "tile")
end
local function targets(p, card)
    local count = 0
""" + part("if card==88 and not markedDrop(card) then", "elseif plotTargets[card] or card==88 then") + """
    end
end
local previous = DuelRequest
function DuelRequest(text, state)
    local action = text:match("^duel view chrono (%w+)$")
    if not action then return previous(text, state) end
    actor = Game.GetActivePlayer()
    rows = {}
    targets(Players[actor], 88)
    if action == "select" then
        rows[8192]()
        rows[16385]() -- ignored while the first click is pending
    elseif action == "warrior" then rows[16385]()
    elseif action == "remove" then
        assert(not rows[8192] and rows[16385] and not rows.CHRONO_MARK)
        assert(not Game.ChmCanUse(88, 205, -1))
        rows.CHRONO_REMOVE()
    elseif action == "mark" then
        assert(not rows.CHRONO_REMOVE and rows[16385])
        rows.CHRONO_MARK()
    elseif action == "stale" then return tostring(Game.ChmSubmitUse(88, 16385, 0, 1))
    else assert(action == "status") end
    return tostring(pending ~= nil)
end
end
""")
        super()._launch(args, settings)


def chrono(games, receipt, report, outage):
    game = games[0]

    def accept(command):
        got = collect(receipt, report)
        assert got == command, (got, command)

    def click(action, target, option, revision, riders):
        assert game.send("duel view chrono " + action)
        accept(f"duel use 0 88 {target} {option} {revision}")
        assert not game.send("duel view chrono status")
        own = game.send("duel view 0")
        assert own["useRevision"] == revision + 1
        assert own["chronoshift"] == dict(units=riders, target=target if option else -1,
                                         turn=2 if option else -1, remaining=1), own["chronoshift"]
        other = games[1].send("duel view 1")
        assert "chronoshift" not in other and "useRevision" not in other
        return own

    assert game.send("duel view hand pick 1")["pending"]
    accept("duel draft 0 pick 1 1 3")
    one = click("select", 8192, 0, 0, [8192])
    two = click("warrior", 16385, 0, 1, [8192, 16385])
    assert local_differences(0, 0, dict(two, chronoshift=one["chronoshift"]), two, True) is None
    assert local_differences(0, 0, dict(two, useRevision=1), two, True) is None
    assert game.send("duel view action 8192 21")["order"]
    accept("duel found 0 8192 8 8")
    clean = click("remove", 8192, 0, 2, [16385])
    # Replaying the old second click would toggle the remaining Warrior off.
    assert game.send("duel view chrono stale")
    assert receipt(0) == dict(refused="choice", turn=0, settled=5)
    assert game.send("duel view 0") == clean
    click("mark", 205, -1, 3, [16385])
    for turn in range(2):
        for i, player in enumerate(games):
            for command in companion(player, i, turn):
                accept(command)
        shared_opening(turn + 1, receipt, report)
    final = game.send("duel view 0")
    warrior = next(u for u in final["player"]["units"] if u["id"] == 16385)
    assert final["useRevision"] == 4 and final["chronoshift"] == dict(units=[], target=-1, turn=2, remaining=0)
    assert [warrior["x"], warrior["y"]] == [5, 5], warrior
    if outage == "use":
        for joined in report["recoveries"]:
            assert len(joined) == 1 and joined[0]["joined"] == 2, joined
    print("T2 Warrior landing", warrior["x"], warrior["y"], final["chronoshift"], flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        play(arguments(__doc__), chrono, Chrono, assigned=True)
