# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Compare both players' local MatchReports for one private match."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re


def summarize(seat, launches):
    closes = {}
    repairs = Counter()
    joined = reconnects = rechecks = during = 0
    pending = last = finished = eliminated = None
    exits = []
    for rows in sorted(launches, key=lambda batch: batch[0]['utc']):
        if finished or eliminated is not None:
            raise ValueError(f"Seat {seat} has another launch after its result. Select one match.")
        joins = 0
        for row in rows[1:]:
            if "joined" in row:
                joins += 1
            if "rechecking" in row:
                rechecks += 1
                pending = row["rechecking"], row["settled"]
            if "verified" in row:
                turn, decision = last = row["verified"], row["settled"]
                if row["closing"]:
                    if closes.setdefault(turn, decision) != decision:
                        raise ValueError(f"Seat {seat} has conflicting closing checks on turn {turn}.")
                if row.get("correction"):
                    repairs.update(row["correction"].split(","))
                    during += bool(row.get("during"))
                if pending and last >= pending:
                    pending = None
            if "finished" in row:
                finished = row["settled"], row["finished"]["team"], row["finished"]["victory"]
                pending = None
            if "eliminated" in row:
                eliminated = row["settled"]
                pending = None
        joined += joins > 0
        reconnects += max(0, joins - 1)
        exits.append(str(rows[-1].get("exit", "missing")))
    print(f"Seat {seat}   joined {joined}/{len(launches)} launches, reconnects {reconnects}, "
          f"helper exits {', '.join(exits)}")
    fields = ", ".join(f"{k} {v}" for k, v in sorted(repairs.items())) or "none"
    print(f"  Verified corrections {fields}. Mid-turn repairs {during}. Rechecks {rechecks}.", end="")
    if pending:
        print(f" No later verification for turn {pending[0]}, decision {pending[1]}.")
    else:
        print(" None pending.")
    if last:
        print(f"  Last verification on turn {last[0]}, decision {last[1]}.")
    if finished:
        print(f"  Finished at decision {finished[0]}, team {finished[1]}, victory {finished[2]}.")
    elif eliminated is not None:
        print(f"  Eliminated at decision {eliminated}. A shared finish is not expected.")
    else:
        print("  No final result recorded.")
    return closes, finished, eliminated


def compare(paths):
    players = [[], []]
    builds = set()
    matches = {}
    for path in paths:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines()]
        if not rows or rows[0].get("seat") not in (0, 1):
            raise ValueError("Expected a player MatchReport with a seat header.")
        match = rows[0].get("match")
        if not isinstance(match, str) or not re.fullmatch("[0-9a-f]{32}", match):
            raise ValueError(f"{path} has no valid match ID. Use reports from a player kit that records it.")
        matches.setdefault(match, []).append(path)
        players[rows[0]["seat"]].append(rows)
        builds.add(rows[0]["build"])
    if len(matches) > 1:
        raise ValueError("Reports come from different matches." + "".join(
            f"\n  {match}  {path}" for match, files in matches.items() for path in files))
    if not all(players) or len(builds) != 1:
        raise ValueError("Select reports for both seats from the same build.")
    (a, first, lost0), (b, second, lost1) = [summarize(i, rows) for i, rows in enumerate(players)]
    common = sorted(a.keys() & b.keys())
    same = [turn for turn in common if a[turn] == b[turn]]
    if same:
        print(f"Last matching close on turn {same[-1]}, decision {a[same[-1]]}.")
    else:
        print("No matching closing checks recorded.")
    different = next((turn for turn in common if a[turn] != b[turn]), None)
    if different is not None:
        print(f"First different close on turn {different}. "
              f"Seat 0 decision {a[different]}, seat 1 decision {b[different]}.")
    # The surviving player can continue after the other leaves on defeat.
    missing = [t for t in sorted(a.keys() ^ b.keys())
               if not ((lost0 is not None and t in b and b[t] > lost0) or
                       (lost1 is not None and t in a and a[t] > lost1))]
    if missing:
        turn = missing[0]
        print(f"Unpaired closing checks {len(missing)}. "
              f"First missing on seat {1 if turn in a else 0}, turn {turn}.")
    if first and second:
        print("Final decision and result match." if first == second else "Final decision or result differs.")
    if different is not None or (first and second and first != second):
        print("Reports disagree. Check the selected game and the first differing decision.")
        return 1
    if not (first and second) or missing or not common:
        print("Incomplete evidence for a paired finish.")
        return 2
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path, help="Player .jsonl files for one match, including all relaunches")
    try:
        raise SystemExit(compare(parser.parse_args().reports))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(str(error))
