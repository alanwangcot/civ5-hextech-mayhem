"""Check in-move correction against the first native unit archive for each human seat."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile

from launcher_moves import CENTER, audit_move, play, setup
from online import arguments


def exercise(args, stage, folder, actor, faulty, withhold):
    with ExitStack() as stack:
        clients, seats, state = setup(stack, args, stage, folder, faulty)
        unit = state["units"][actor]
        # Stop the negative control while the movement mismatch is still visible.
        route = [CENTER] if withhold else [CENTER, (unit["x"], unit["y"])]
        records = []
        for target in route:
            targets = [None, None]
            targets[actor] = target
            case = play(clients, seats, state, targets, seed=0, faulty=faulty, withhold=withhold)
            sequence = case["window"]["sequence"]
            state = case["plays"][0]["response"]["final"]
            case["audit"] = audit_move(clients, sequence, unit, withhold)
            records.append(case)
        assert clients[0].call("end") == {"closed": True}
        return dict(actor=actor, faulty=faulty, withhold=withhold, seats=seats,
                    launchers=[client.p.pid for client in clients], windows=records)


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-repair-", dir=stage))
    print(run, flush=True)
    cases = []
    for actor in (0, 1):
        for faulty, withhold in ((None, False), (actor, True), (actor, False), (1 - actor, False)):
            case = exercise(args, stage, run / str(len(cases)), actor, faulty, withhold)
            cases.append(case)
            (run / "results.json").write_text(json.dumps(cases, indent=2))
            print("Actor", actor, "fault", faulty, "withhold", withhold,
                  "archive matches", [w["audit"]["matched"] for w in case["windows"]], flush=True)


if __name__ == "__main__":
    main()
