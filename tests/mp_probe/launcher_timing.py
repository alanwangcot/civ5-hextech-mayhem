# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Check unscheduled ruin and one-HP archer races using the launchers' actual selection times."""
import json
from pathlib import Path
import tempfile

from launcher_mission import race
from online import arguments
from windows import HALF, PROFILES, midpoint


def check_timing(case):
    result = case["plays"][0]["response"]
    times = [play["timing"] for play in case["plays"]]
    stamps = [t["stamp"] for t in times]
    centers = [midpoint(stamp) for stamp in stamps]
    center = result["center"]
    for i, timing in enumerate(times):
        assert abs(stamps[i] - center - timing["click_error_ms"]) < 0.01
    assert result["began"] >= center + HALF

    # Arrivals contain only admitted selections. A later valid slot is distinct
    # from a packet the server never observed before closing the contest.
    received = {}
    for arrival, seat, stamp in result["arrivals"]:
        assert seat not in received and stamp == stamps[seat]
        assert stamp <= arrival <= centers[seat] + HALF
        received[seat] = arrival
    if received:
        assert center == min(centers[i] for i in received)
    eligible = {i for i in received if centers[i] == center}
    priority = result["priority"]
    assert set(priority) == eligible and len(priority) == len(eligible)
    assert result["winner"] == (priority[0] if priority else -1)

    slow = case["profile"][:2].index(150)
    fast = 1 - slow
    inverted = (len(received) == 2 and centers[slow] < centers[fast]
                and received[slow] > received[fast])
    if inverted:
        assert result["winner"] == slow
    return dict(high_ping_seat=slow, high_ping_lead_ms=stamps[fast] - stamps[slow],
                centers=centers, arrival_order=sorted(received, key=received.get),
                inbound_slack_ms=[centers[i] + HALF - received[i] if i in received else None for i in (0, 1)],
                missing=sorted({0, 1} - received.keys()), later=sorted(received.keys() - eligible),
                tied=len(eligible) == 2, inverted=inverted,
                late=[i for i, timing in enumerate(times) if timing["deadline_slack_ms"] < 0])


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-timing-", dir=stage))
    print(run, flush=True)
    records = []
    for scenario in ("ruin", "ranged"):
        for profile in PROFILES:
            high = profile[:2].index(150)
            # Near-simultaneous selections may straddle a boundary. For the
            # spaced case the higher-ping player should click one slot earlier.
            near = (0, 0) if not profile[2] else ((0, 2) if scenario == "ruin" else (2, 0))
            spaced = [0, 0]
            spaced[1 - high] = 25 if profile[2] else 28
            for pauses in (near, spaced):
                n = len(records)
                case = race(args, stage, run / str(n), scenario, None, profile, pause_ms=pauses, jitter_seed=n)
                case.update(pause_ms=pauses, jitter_seed=n)
                records.append(case)
                try:
                    check = case["check"] = check_timing(case)
                finally:
                    (run / "results.json").write_text(json.dumps(records, indent=2))
                result = case["plays"][0]["response"]
                print(scenario, profile, "pause ms", pauses, "high-ping lead ms",
                      round(check["high_ping_lead_ms"], 2), "arrivals", check["arrival_order"],
                      "priority", result["priority"], "missing", check["missing"], "late", check["late"], flush=True)
    checks = [case["check"] for case in records]
    print(len(records), "cases,", sum(c["tied"] for c in checks), "same-window draws,",
          sum(c["inverted"] for c in checks), "earlier high-ping clicks won after arriving second,",
          sum(len(c["later"]) for c in checks), "later-window inputs,",
          sum(len(c["missing"]) for c in checks), "unrecorded inputs,",
          sum(len(c["late"]) for c in checks), "decisions ready late", flush=True)


if __name__ == "__main__":
    main()
