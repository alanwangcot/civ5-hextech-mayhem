#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Let Civ V play for missing players in the match server's own game core.

    python3 tests/regency_match.py PAYLOAD [TURNS]

Four players: one stays, two are gone and one was voted out. A second game loads the
first one's save partway and must agree with it on every later turn, as a returning
player's game does. CHM_MATCH_MOD=bnw plays plain Brave New World.
"""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4

CIVS = ["CIVILIZATION_" + name for name in ("ROME", "EGYPT", "GREECE", "CHINA")]
STAYS, GONE, REMOVED = 0, (2, 3), 1
BACK, ABSENT, OUT = 0, 1, 2
SIDE = 0b0011  # The player who stays and the one voted out
SCRIPT = """
do
local previous = DuelRequest
function DuelRequest(text, state)
    if text == "duel view meet" then
        for a = 0, Game.ChmProbeSeats()-1 do
            for b = 0, a-1 do Teams[Players[a]:GetTeam()]:Meet(Players[b]:GetTeam(), false) end
        end
        return "true"
    end
    if text == "duel view wars" then
        local rows = {}
        for a = 0, Game.ChmProbeSeats()-1 do
            for b = 0, a-1 do
                if Teams[Players[a]:GetTeam()]:IsAtWar(Players[b]:GetTeam()) then rows[#rows+1] = string.format("[%d,%d]", b, a) end
            end
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end
    if text == "duel view strength" then
        local rows = {}
        for a = 0, Game.ChmProbeSeats()-1 do
            local p = Players[a]
            rows[#rows+1] = string.format("[%d,%d,%d,%d]", p:GetNumCities(), p:GetNumUnits(), p:GetScore(), p:GetHandicapType())
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end
    return previous(text, state)
end
end
"""


def main():
    payload, turns = Path(sys.argv[1]).resolve(), int(sys.argv[2]) if len(sys.argv) > 2 else 60
    sys.path.insert(0, str(payload))
    import new_match
    from wine_worker import command

    def load(folder, save):
        return new_match.WinePeer(folder, lambda run: command(new_match.STAGE, run, save),
                                  dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server", CHM_TEST_ROOM=uuid4().hex), SCRIPT)

    save, _ = new_match.create_match(CIVS)
    with TemporaryDirectory(prefix="regency-") as tmp:
        tmp = Path(tmp)
        (tmp / "Probe.Civ5Save").write_bytes(save)
        with load(tmp / "first", tmp / "Probe.Civ5Save") as first:
            games, turn, slowest = [first], first.send("duel state")["turn"], 0

            def order(text, advance=False):
                for game in games:
                    game.duel_order(text, turn, advance)

            def agree(question):
                answers = [game.send(question) for game in games]
                assert all(answer == answers[0] for answer in answers), (turn, question, answers)
                return answers[0]

            def end_turn():
                nonlocal turn, slowest
                alive = agree("duel view alive")
                seats = [seat for seat in (*GONE, REMOVED, STAYS) if alive[seat]]
                for seat in seats:
                    if seat != seats[-1]:
                        order(f"duel complete {seat}")
                began = monotonic()
                order(f"duel complete {seats[-1]}", True)
                slowest = max(slowest, (monotonic() - began) / len(games))
                turn += 1
                for seat in range(4):
                    if alive[seat]:
                        agree(f"duel view {seat}")

            first.send("duel view meet")
            settler = next(u for u in first.send("duel view 0")["player"]["units"] if u["type"] == "UNIT_SETTLER")
            order(f"duel found 0 {settler['id']} {settler['x']} {settler['y']}")
            for seat in GONE:
                order(f"duel regent {seat} {ABSENT} 0")
            order(f"duel regent {REMOVED} {OUT} {SIDE}")
            assert first.send("duel view regents") == [BACK, OUT, ABSENT, ABSENT]
            assert not any(first.send(f"duel view delegated {seat}") for seat in range(4)), "Only from the next turn on"
            assert not first.send("duel view wars")
            end_turn()
            assert [first.send(f"duel view delegated {seat}") for seat in range(4)] == [False, True, True, True]
            wars = [[REMOVED, seat] for seat in GONE]
            for step in range(turns):
                if step == turns // 2:
                    second = first.send("seat save")
                    assert second["turn"] == turn
                    path = tmp / "Second.Civ5Save"
                    path.write_bytes((first.run / "saves/Client.Civ5Save").read_bytes())
                    print("Turn", turn, "second game joins", agree("duel view strength"), flush=True)
                    with load(tmp / "second", path) as late:
                        games.append(late)
                        finish(games, turns - step, end_turn, agree, order, wars)
                        games.pop()
                    break
                end_turn()
                assert sorted(agree("duel view wars")) == wars, (turn, agree("duel view wars"))
            print("Reached turn", turn, "Slowest turn change", round(slowest, 2), "s", flush=True)


def finish(games, left, end_turn, agree, order, wars):
    for _ in range(left - 6):
        end_turn()
        assert sorted(agree("duel view wars")) == wars, agree("duel view wars")
    strength = agree("duel view strength")
    print("Cities, units, score, difficulty:", strength, flush=True)
    assert len({row[3] for row in strength}) == 1 and all(row[0] for row in strength[1:]), "Every AI has cities"
    # A player on the same side may turn on the AI. The AI never starts that war.
    order(f"duel war {STAYS} {REMOVED}")
    order(f"duel regent {GONE[0]} {BACK} 0")
    assert agree(f"duel view delegated {GONE[0]}")
    end_turn()
    assert sorted(agree("duel view wars")) == sorted([[STAYS, REMOVED], *wars])
    assert agree("duel view regents") == [BACK, OUT, BACK, ABSENT]
    assert agree(f"duel view {GONE[0]}")["player"]["active"], "The player has their seat back"
    for _ in range(5):
        end_turn()
    assert sorted(agree("duel view wars")) == sorted([[STAYS, REMOVED], *wars])


if __name__ == "__main__":
    main()
