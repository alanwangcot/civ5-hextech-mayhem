# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Start a playable private match with every player's first hand intact."""
import argparse
from pathlib import Path
import runpy
import sys
import tempfile

from new_match import PLAIN, opening
from peer import Peer, QUICK_DUEL
from run import BUILD, DLL, ROOT
from stage import write_archive

sys.path.insert(0, str(ROOT / "server/multiplayer"))
from tournament import match_spec


def stage_opening(work, run, spec):
    version = (BUILD / "build-id.txt").read_text().strip()
    return opening(version, spec,
                   lambda: Peer(work, DLL, run / "seed", scenario="duel", spec=spec, paired=True),
                   lambda save: Peer(work, DLL, run / "check", save, dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel"))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so the opening checks execute.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True, help="Output directory of build_host.py")
    parser.add_argument("--game", type=Path, help="Regenerate gameplay SQL from the licensed BNW installation")
    parser.add_argument("--difficulty", default=QUICK_DUEL["difficulty"])
    parser.add_argument("--civs", nargs="+", metavar="CIVILIZATION",
                        help="One BNW civilization type per seat, for example CIVILIZATION_EGYPT random")
    parser.add_argument("--map", choices=("Continents", "Pangaea", "Archipelago"), default="Continents")
    parser.add_argument("--tournament", action="store_true",
                        help="Use the tournament map and rules. Requires --civs")
    parser.add_argument("--city-states", nargs="+", metavar="TYPE", help="Name the first city-states, as in MINOR_CIV_GENEVA")
    parser.add_argument("--new-map", action="store_true", help="Generate fresh map and game seeds")
    parser.add_argument("--turn-limit", type=int, help="Set the SDK turn limit for Time victory (default by speed)")
    args = parser.parse_args()
    if args.turn_limit is not None and not 0 < args.turn_limit <= 2147483647:
        parser.error("--turn-limit must be a positive SDK integer")
    if args.civs and len(args.civs) not in (2, 4, 6, 8):
        parser.error("--civs needs 2, 4, 6 or 8 civilizations")
    if args.tournament and not args.civs:
        parser.error("--tournament requires --civs")
    work = args.work.resolve()
    sql = BUILD / "CHM_Gameplay.sql"
    version = (BUILD / "build-id.txt").read_text().strip()
    cards = not version.endswith(PLAIN)  # Plain Brave New World uses the stock rules as they are.
    if args.game and cards:
        runpy.run_path(str(ROOT / "tools/package.py"))["make_gameplay_sql"](sql, args.game, version)
    if cards and (not sql.is_file() or
                  not sql.read_bytes().startswith(f"-- Hextech Mayhem gameplay {version}\n".encode())):
        parser.error("Pass --game to build matching CHM gameplay data.")
    run = Path(tempfile.mkdtemp(prefix="fresh-", dir=work))
    print(run, flush=True)
    spec = dict(QUICK_DUEL, difficulty=args.difficulty, maxTurns=args.turn_limit or 0)
    spec["map"] = dict(QUICK_DUEL["map"], script=f"Assets/Maps/{args.map}.lua")
    if args.civs:
        spec["slots"] = [dict(slot=i, civ=civ) for i, civ in enumerate(args.civs)]
    if args.tournament:
        spec = dict(match_spec(args.civs, None if args.new_map else QUICK_DUEL["seeds"]), maxTurns=args.turn_limit or 0)
    elif args.new_map:
        del spec["seeds"]  # The host records the chosen seeds in seed/spec.json.
    if args.city_states:
        spec["minorCivs"] = args.city_states
    save, baseline = stage_opening(work, run, spec)
    write_archive(work, run, save, baseline)
