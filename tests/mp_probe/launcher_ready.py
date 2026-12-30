# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Measure the first click after a turn opens, from receipt alone or a shared start."""
import json
import os
from pathlib import Path
import tempfile

from launcher_encounter import play
from online import arguments
from windows import HALF, PROFILES, WINDOW, midpoint


def check_opening(pair, turn, sequence):
    opens = pair[0]["opens"]
    assert all((v["turn"], v["sequence"], v["opens"]) == (turn, sequence, opens) for v in pair)
    assert midpoint(opens) == opens
    last = max(v["arrived"] for v in pair)
    assert HALF <= opens - last < HALF + WINDOW
    assert all(v["enabled"] >= max(opens, v["received"]) for v in pair)
    return dict(turn=turn, opens=opens, skew_ms=abs(pair[1]["enabled"] - pair[0]["enabled"]),
                slack_ms=min(opens - v["received"] for v in pair),
                ready_gap_ms=abs(pair[1]["arrived"] - pair[0]["arrived"]))


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-ready-", dir=stage))
    print(run, flush=True)
    cases = []
    interrupt = os.getenv("CHM_TEST_OUTAGE") == "opening"
    for kind in ("ruin", "ranged"):
        for i, profile in enumerate(PROFILES):
            fast = profile[:2].index(50)
            for mode in ("arrival", "together"):
                case = play(args, stage, run / str(len(cases)), kind, profile, i, None, False, opening=mode)
                case["mode"] = mode
                selected = case["selected"]
                winner = case["outcome"]["winner"]
                timing = case["timing"]["check"]
                lead = selected[1-fast]["stamp"] - selected[fast]["stamp"]
                if mode == "arrival":
                    # Each player acts on its own delivery of the same information.
                    assert lead > 0 and timing["centers"][fast] < timing["centers"][1-fast]
                    assert winner == fast
                else:
                    pair = [s["opening"] for s in selected]
                    first = check_opening(pair, 0, case["timing"]["sequence"] - 1)
                    assert all(s["stamp"] >= s["opening"]["enabled"] for s in selected)
                    case["starts"] = [first] + [check_opening(v["opening"], t, v["sequence"])
                                                for t, v in enumerate(case["turns"], 1)]
                    assert all(a["opens"] < b["opens"] for a, b in zip(case["starts"], case["starts"][1:]))
                    for turn, state in enumerate(case["turns"], 1):
                        for seat, event in enumerate(state["opening"]):
                            recovery = event["recovery"]
                            assert bool(recovery) == (interrupt and turn == 1)
                            if recovery:
                                info = recovery["restored"]
                                original = case["seats"][seat]
                                assert not recovery["retried"] and info["replayed"] == 0
                                assert info["turn"] == 1 and info["sequence"] == state["sequence"]
                                assert info["worker"] != original["worker"] and info["client"] == original["client"]
                    interrupt = False
                    if profile[2]:
                        # The low-ping client spent another 230 ms processing the first opening.
                        assert pair[fast]["arrived"] > pair[1-fast]["arrived"] + 100
                cases.append(case)
                (run / "results.json").write_text(json.dumps(cases, indent=2))
                print(kind, profile, mode, "fast lead ms", round(lead, 3), "tied", timing["tied"],
                      "winner", winner, "missing", timing["missing"], flush=True)


if __name__ == "__main__":
    main()
