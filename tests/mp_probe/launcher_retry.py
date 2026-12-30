"""Lose a resolved move on one launcher and recover it without submitting again."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile

from launcher_moves import CENTER, ORIGINS, audit_move, play, setup
from online import arguments


def exercise(args, stage, folder, role, targets, seed, drop, faulty=None):
    with ExitStack() as stack:
        clients, seats, state = setup(stack, args, stage, folder, faulty)
        room = seats[0]["authority"]["room"]
        interrupted = clients[drop]
        records = []

        def step(before, destinations, disconnect):
            record = play(clients, seats, before, destinations, seed, faulty=faulty, drop=disconnect)
            records.append(record)
            decision = record["plays"][0]["response"]
            record["audits"] = [audit_move(clients, decision["sequence"], decision["final"]["units"][order[1]])
                                for order in decision["accepted"]]
            return decision

        first = step(state, targets, drop)
        sequence = first["sequence"]
        timing = records[0]["plays"][drop]["timing"]
        assert 0 < timing["recovery_ms"] <= timing["received_ms"]
        # Reads cannot consume the saved draw, reroll it or expose a different room.
        assert interrupted.call("recover_move", room=room + "-old", sequence=sequence) == {"stale": True}
        assert interrupted.call("recover_move", room=room, sequence=sequence + 1) == {"stale": True}
        assert interrupted.call("recover_move", room=room, sequence=sequence) == first

        # Both seats now submit. A player who waited or lost the contest can
        # enter the center after the first mover steps back to their origin.
        back = list(ORIGINS)
        if len(first["accepted"]) == 1:
            back[1 - seed] = CENTER
        second = step(first["final"], back, None)
        assert second["sequence"] == sequence + 1 and len(second["accepted"]) == 2
        assert interrupted.call("recover_move", room=room, sequence=sequence) == {"stale": True}
        assert clients[0].call("end") == {"closed": True}
        print(role, "seat", drop, "recovery ms", round(timing["recovery_ms"], 2), flush=True)
        return dict(role=role, drop=drop, faulty=faulty, seats=seats,
                    launchers=[c.p.pid for c in clients], windows=records)


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-retry-", dir=stage))
    print(run, flush=True)
    cases = []
    for test in (("mover", (CENTER, None), 0, 0),
                 ("observer", (CENTER, None), 0, 1),
                 ("winner", (CENTER, CENTER), 1, 1),
                 ("loser", (CENTER, CENTER), 1, 0),
                 ("pair", (CENTER, (7, 8)), 0, 1, 1)):
        cases.append(exercise(args, stage, run / str(len(cases)), *test))
        (run / "results.json").write_text(json.dumps(cases, indent=2))


if __name__ == "__main__":
    main()
