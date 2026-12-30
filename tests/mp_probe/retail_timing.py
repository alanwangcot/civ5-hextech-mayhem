"""Summarize a Civ V net_message_debug.log without printing messages or player data."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
from statistics import median


# Match the ASCII headers only. The rest of a retail log can use a local code page.
PACKET = re.compile(rb"^\[(\d+)\.(\d{3})\] Net (SEND|RECV) \([^)]+\)\s*:\s*"
                    rb"(?:size=\d+:\s*)?(?:chunks=\d+:\s*)?(Net\w+)\b")
COUNT = re.compile(rb"\bcount=(\d+)\s*/\s*(\d+)")
CHECKS = {"NetCitySyncCheck": "NetPushOrder", "NetUnitSyncCheck": "NetPushMission"}
TURNS = ("NetTurnComplete", "NetTurnAllComplete")


def timing(values):
    if not values:
        return {"samples": 0}
    return dict(samples=len(values), min=min(values), median=median(values), max=max(values),
                same_timestamp=values.count(0), under_200_ms=sum(v < 200 for v in values))


def analyze(lines):
    total, grouped, before_rng, players = Counter(), Counter(), Counter(), Counter()
    delays = defaultdict(list)
    pending = {}
    window = None
    previous = barriers = 0
    for line in lines:
        packet = PACKET.match(line)
        if not packet:
            continue
        ms = 1000 * int(packet[1]) + int(packet[2])
        name = packet[4].decode("ascii")
        if name in ("NetLaunchGame", "NetCloseConnection") or ms < previous:
            pending, window = {}, None
        previous = ms
        if packet[3] == b"RECV":
            if name in TURNS or name in CHECKS.values():
                pending[name] = ms
                total[name] += 1
            if name == "NetLoopBarrier":
                count = COUNT.search(line)
                if count and count[1] == count[2]:
                    # The final barrier receipt opens the observed sync interval.
                    barriers += 1
                    window = ms, int(count[2]), pending
                    pending, first, sends, pre_rng = {}, {}, Counter(), Counter()
                    rng = False
            continue

        if name in CHECKS:
            total[name] += 1
        if window is None:
            continue
        if name in CHECKS:
            first.setdefault(name, ms)
            sends[name] += 1
            if not rng:
                pre_rng[name] += 1
        elif name == "NetRandomNumberGeneratorSyncCheck":
            rng = True
        elif name == "NetLoopBarrierComplete":
            start, size, receipts = window
            window = None
            players[size] += 1
            grouped.update(sends)
            if rng:
                before_rng.update(pre_rng)
            for check, stamp in first.items():
                delays[check].append(stamp - start)
                order = CHECKS[check]
                if order in receipts:
                    delays[order].append(stamp - receipts[order])
            for turn in TURNS:
                if first and turn in receipts:
                    delays[turn].append(min(first.values()) - receipts[turn])

    return dict(
        final_barrier_receipts=barriers, completed_intervals_by_player_count=dict(players),
        checks={name: dict(sends=total[name], in_completed_intervals=grouped[name],
                          before_rng_in_interval=before_rng[name], barrier_to_first_send_ms=timing(delays[name]))
                for name in CHECKS},
        orders={name: dict(receipts=total[name], first_send=check,
                           last_receipt_to_first_send_ms=timing(delays[name]))
                for check, name in CHECKS.items()},
        turns={name: dict(receipts=total[name], last_receipt_to_first_city_or_unit_send_ms=timing(delays[name]))
               for name in TURNS},
        limits=[
            "Intervals run from NetLoopBarrier RECV count=N/N to the local NetLoopBarrierComplete SEND.",
            "Order and turn samples use the last receipt before each barrier. Orders may concern other objects.",
            "Packet times do not establish DLL call times, visible resync timing or a guaranteed repair window.",
            "Equal timestamps can hide sub-tick delays. Checks without outgoing packets are invisible.",
        ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, help="Path to an existing net_message_debug.log")
    args = parser.parse_args()
    try:
        with args.log.open("rb") as lines:
            result = analyze(lines)
    except OSError:
        parser.error("Cannot read the specified log.")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
