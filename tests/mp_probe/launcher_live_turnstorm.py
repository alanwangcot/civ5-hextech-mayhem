# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Random End Turn presses, take-backs, orders, pauses and lost connections in two running games.

Whatever happened, both copies must apply the same orders, need no correction and reach the next turn.
CHM_TEST_STORM is a seed, or a seed, a number of turns and a delay in seconds for player 2's connection.
CHM_TEST_COPIES=1 also closes a game now and then and loads a new copy. CHM_TEST_COPIES=leave keeps
one game closed for a random time, while the other player goes on and a Deity AI may take the seat.
CHM_TEST_COPIES=zero loses connections and games in turn zero with cards on the screen, and during a pause.
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
from queue import Empty
from random import Random
import tempfile
from threading import Thread
from time import monotonic, sleep

import launcher_live_rules
from launcher_live_turnkeys import KeysPlayer
from launcher_live_zero import Clock
from online import arguments

PRESSES = ["toggle", "toggle", "enter", "force", "focus", "focus", "focusend", "endfocus", "wake", "fortify", "idle"]


class StormPlayer(KeysPlayer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local previous = DuelRequest
function DuelRequest(text, state)
    if text == "duel storm units" then
        -- Automated units that Civ V has still to move keep every player's turn open.
        local rows = {}
        for i = 0, GameDefines.MAX_PLAYERS-1 do
            for unit in Players[i]:Units() do
                if unit:IsAutomated() then
                    rows[#rows+1] = string.format("[%d,%d,%d,%d,%d,%d,%d]", i, unit:GetID(), unit:GetX(), unit:GetY(), unit:GetMoves(),
                        Players[i]:IsTurnActive() and 1 or 0, Players[i]:IsHuman() and 1 or 0)
                end
            end
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end
    local wanted, turn = text:match("^duel storm (%a+) (%d+)$")
    if not wanted then return previous(text, state) end
    -- Only what this turn's screen would offer.
    if Game.GetGameTurn() ~= tonumber(turn) then return "false" end
    local player = Players[Game.GetActivePlayer()]
    if wanted == "toggle" then
        if Game.ChmProbeTurnEnded() then Game.ChmProbeReopenTurn() else Game.DoControl(GameInfoTypes.CONTROL_ENDTURN) end
    elseif wanted == "enter" then Game.DoControl(GameInfoTypes.CONTROL_ENDTURN)
    elseif wanted == "force" then Game.DoControl(GameInfoTypes.CONTROL_FORCEENDTURN)
    elseif wanted == "finish" then
        if Game.ChmProbeTurnEnded() then return "true" end
        -- A new hand opens every few turns and holds End Turn.
        local hand = Game.ChmGetDraft(player:GetID())
        if hand and hand.locked == 0 then
            Game.ChmSubmitPick(hand.round, 1, hand.revision)
            return "false"
        end
        for unit in player:Units() do
            if unit:IsReadyToMove() then
                assert(ProbeSelect(unit:GetID()))
                for index, info in pairs(GameInfoActions) do
                    if info.MissionType == GameInfoTypes.MISSION_SKIP then Game.HandleAction(index) break end
                end
                return "false"
            end
        end
        for city in player:Cities() do
            if city:GetOrderQueueLength() == 0 and not city:IsPuppet() then
                Game.CityPushOrder(city, OrderTypes.ORDER_TRAIN, GameInfoTypes.UNIT_WARRIOR, false, false, true)
                return "false"
            end
        end
        if player:GetEndTurnBlockingType() == EndTurnBlockingTypes.ENDTURN_BLOCKING_RESEARCH then
            for tech in GameInfo.Technologies() do
                if player:CanResearch(tech.ID) then
                    Game.ChmProbeSubmitResearch(tech.ID, 0, -1, false)
                    return "false"
                end
            end
        end
        if player:GetEndTurnBlockingType() == EndTurnBlockingTypes.ENDTURN_BLOCKING_POLICY then
            for kind, rows in ipairs({GameInfo.PolicyBranchTypes, GameInfo.Policies}) do
                for row in rows() do
                    if kind == 1 and not player:IsPolicyBranchUnlocked(row.ID) and player:CanUnlockPolicyBranch(row.ID)
                        or kind == 2 and player:CanAdoptPolicy(row.ID) then
                        Game.ChmProbeSubmitPolicy(row.ID, kind == 2, true)
                        return "false"
                    end
                end
            end
        end
        Game.DoControl(GameInfoTypes.CONTROL_ENDTURN)
    elseif wanted == "wake" or wanted == "fortify" then
        for unit in player:Units() do
            if unit:IsCombatUnit() then
                assert(ProbeSelect(unit:GetID()))
                for index, info in pairs(GameInfoActions) do
                    if wanted == "wake" and info.CommandType == GameInfoTypes.COMMAND_WAKE
                        or wanted == "fortify" and info.MissionType == GameInfoTypes.MISSION_FORTIFY then
                        if Game.CanHandleAction(index) then Game.HandleAction(index) end
                        break
                    end
                end
                break
            end
        end
    else
        DuelRequest("duel view " .. wanted, state)
    end
    return "true"
end
end
""")
        super()._launch(args, settings)


launcher_live_rules.RulesPlayer = StormPlayer


class Storm(Clock):
    def drain(self, seat):
        while True:
            try:
                self.read(seat, .05)
            except Empty:
                return

    def presses(self, seat, turn, rng, until):
        done = []
        while monotonic() < until:
            what = rng.choice(PRESSES)
            done.append(what)
            try:
                self.games[seat].send(f"duel storm {what} {turn}")
            except RuntimeError as error:
                done.append(str(error)[-80:])
            sleep(rng.choice((0, .01, .05, .2, .4)))
        self.done[seat] = done

    def chaos(self, rng, until, copies):
        self.trouble = []
        while monotonic() < until:
            sleep(rng.uniform(.1, 1))
            what, seat = rng.choice(("line", "line", "pause", "none")), rng.choice((0, 1))
            if what == "line":
                gone = rng.choice((.05, .3, 1, 2))
                self.trouble.append((what, seat, gone))
                self.cables[seat].unplug()
                sleep(gone)
                self.cables[seat].plugged = True

    def finish(self, turn, seats=(0, 1), limit=60):
        until = monotonic() + limit
        while min(self.opened[seat] for seat in seats) <= turn:
            for seat in seats:
                self.drain(seat)
                if self.opened[seat] <= turn:
                    self.games[seat].send(f"duel storm finish {turn}")
            if monotonic() > until:
                state = [(game.send("duel view finished"), game.send("duel view needs"), game.send("duel view told"),
                          game.send("duel view timer"), game.send("duel view turngate"), game.send("duel storm units"),
                          game.send(f"duel view {seat}")["player"]["units"]) for seat, game in ((seat, self.games[seat]) for seat in seats)]
                raise AssertionError(f"Turn {turn} never ended: {state} {self.done} {self.trouble} {self.orders}")
            sleep(.2)


def leave(table, seed, rounds):
    """A player leaves at any moment of a turn, for any time, and comes back to a match that went on."""
    table.done, table.trouble = [[], []], []
    for n in range(rounds):
        rng = Random(f"{seed} leave {n}")
        table.reach(max(table.opened))
        turn, gone, stays = table.opened[0], *rng.choice(((0, 1), (1, 0)))
        when, away, paused = rng.choice(("start", "ended", "closing", "reopened")), rng.choice((0, 0, 1, 2, 3)), rng.random() < .3
        print("Round", n, "turn", turn, "seat", gone, when, "away for", away, "turns", "paused" if paused else "", flush=True)
        if when != "start":
            table.ready(turn)
            table.games[gone].send(f"duel storm finish {turn}")
            if when == "reopened":
                table.games[gone].send(f"duel storm focus {turn}")
            if when == "closing":
                table.games[stays].send(f"duel storm finish {turn}")
            sleep(rng.choice((0, .02, .1, .3)))
        table.scopes[gone].close()
        if paused:
            table.say(stays, "/pause")
            sleep(rng.choice((1, 6, 12)))
            table.say(stays, "/unpause")
        for t in range(turn, turn + away):
            table.finish(t, (stays,), 90)
        if rng.random() < .3:
            # Twice in a row, the first time before the match has even loaded.
            table.join(gone)
            table.scopes[gone].close()
            print("  Left again at once", flush=True)
        info = table.join(gone)
        print("  Back on turn", info["turn"], "with", bin(info["completed"]), "held", info["held"], flush=True)
        table.opened[gone] = min(table.opened[gone], info["turn"] - 1)
        for t in range(info["turn"], info["turn"] + 2):
            table.finish(t)
        table.reach(max(table.opened))
        regents = [game.send("duel view regents") for game in table.games]
        assert regents == [[0, 0], [0, 0]], regents
        views = [table.games[seat].send(f"duel view {seat}")["player"]["active"] for seat in table.seats]
        assert views == [True, True], views


def zero(table, seed):
    """Connections and games are lost during the first choices of the match, and while it is paused."""
    table.done, table.trouble = [[], []], []

    def again(seat, turn, times):
        for _ in range(times):
            table.scopes[seat].close()
            info = table.join(seat)
            assert info["turn"] == turn, info
        table.opened[seat] = -1
        while table.opened[seat] < turn:
            table.read(seat)

    for seat in table.seats:
        again(seat, 0, 2)
        cut = Thread(target=table.chaos, args=(Random(f"{seed} zero {seat}"), monotonic() + 4, False))
        cut.start()
        table.play(0, seats=(seat,))
        cut.join()
        print("Seat", seat, "played turn zero through", table.trouble, flush=True)
        if not seat:
            # The player who is done comes back to a finished turn, the other still has cards to choose.
            again(0, 0, 1)
            assert table.games[0].send("duel view finished") == dict(players=[True, False], waiting=True)
    for seat in table.seats:
        table.opened[seat] = -1
    table.reach(1)
    table.ready(1)
    table.say(0, "/pause")
    sleep(1)
    again(1, 1, 2)
    again(0, 1, 1)
    before = max(table.orders[0], default=0)
    for seat in table.seats:
        assert table.timer(seat)[0], "The new copy does not know about the pause"
        table.games[seat].send("duel storm finish 1")
    sleep(1)
    table.say(1, "/unpause")
    sleep(1)
    for seat in table.seats:
        table.drain(seat)
    assert max(table.orders[0], default=0) == before and table.opened == [1, 1], "An order got through a pause"
    table.finish(1)
    table.reach(2)


def main():
    args = arguments(__doc__)
    args.stage = args.stage.resolve()
    seed, turns, delay = (os.environ["CHM_TEST_STORM"].split() + ["6", "0"])[:3] if " " in os.environ["CHM_TEST_STORM"] \
        else (os.environ["CHM_TEST_STORM"], 6, 0)
    copies = os.getenv("CHM_TEST_COPIES") == "1"
    run = Path(tempfile.mkdtemp(prefix=f"storm-{seed}-", dir=args.stage))
    print(run, flush=True)
    with ExitStack() as stack:
        table = Storm(args, stack, run)
        table.cables[1].delay = float(delay)
        for seat in table.seats:
            table.join(seat)
        table.opening(0)
        if os.getenv("CHM_TEST_COPIES") == "zero":
            zero(table, seed)
            turns = 0
        else:
            table.play(0)
            for seat in table.seats:
                table.opened[seat] = -1
            table.reach(1)
        if os.getenv("CHM_TEST_COPIES") == "leave":
            leave(table, seed, int(turns))
            turns = 0
        for turn in range(1, 1 + int(turns)):
            rng = Random(f"{seed} {turn}")
            table.ready(turn)
            table.done, table.trouble = [[], []], []
            until = monotonic() + rng.choice((1, 3, 6))
            storm = [Thread(target=table.presses, args=(seat, turn, Random(f"{seed} {turn} {seat}"), until)) for seat in table.seats]
            storm.append(Thread(target=table.chaos, args=(rng, until, copies)))
            for thread in storm:
                thread.start()
            for thread in storm:
                thread.join()
            if copies and rng.random() < .6:
                seat = rng.choice((0, 1))
                table.trouble.append(("copy", seat))
                table.scopes[seat].close()
                info = table.join(seat)
                print("  New copy for", seat, {k: info[k] for k in ("turn", "completed", "held", "next")}, flush=True)
            table.finish(turn)
            table.reach(turn + 1)
            print("Turn", turn, [len(d) for d in table.done], table.trouble, len(table.orders[0]), "orders", flush=True)
        (run / "results.json").write_text(json.dumps(dict(table.report, orders=table.orders), indent=2))
    print("Passed storm", seed, flush=True)


if __name__ == "__main__":
    main()
