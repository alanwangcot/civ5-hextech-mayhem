#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Run the staged x86 worker under Wine, keeping database and log writes on Linux."""
import os
from pathlib import Path
import resource
import shutil
import subprocess
from tempfile import TemporaryDirectory


def core(stage):
    """The folder with this match's game core. The rest of the package serves both."""
    return stage / "bnw" if os.getenv("CHM_MATCH_MOD") == "bnw" else stage


def _host(stage, local, *mode):
    base = f"Z:{stage}"
    return ["wine", stage / "civ5headless.exe", *mode,
            "--out", f"Z:{local}", "--dll", f"Z:{core(stage)}/CvGameCore_Expansion2.dll",
            "--db", f"{base}/Civ5DebugDatabase.db", "--turns", "1", "--no-mods",
            "--loc-db", f"{base}/Localization-Merged.db", "--game-dir", f"{base}/game",
            "--profiles", f"{base}/profiles", "--game-log-flags", "0", "--no-dumps", "--no-save-final"]


def command(stage, local, save):
    return _host(stage, local, "loadgame", "--load", f"Z:{save}")


def new_game(stage, local, spec):
    return _host(stage, local, "newgame", "--spec", f"Z:{spec}")


def main():
    stage = Path(__file__).resolve().parent
    env = dict(os.environ, CHM_TEST_PEER="1", CHM_TEST_MP="1")
    env.setdefault("WINEPREFIX", str(stage / "prefix"))
    for key in ("CHM_PROBE_ROLE", "CHM_PROBE_PORT", "CHM_PROBE_DELAY_MS", "CHM_PROBE_LOG"):
        env.pop(key, None)
    with TemporaryDirectory(prefix="chm-worker-") as tmp:
        local = Path(tmp)
        for name in ("peer.lua", "Probe.Civ5Save"):
            shutil.copyfile(name, local / name)
        args = command(stage, local, local / "Probe.Civ5Save")
        status = subprocess.run(args, cwd=local, env=env)
        peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        Path("wine-peak-kib.txt").write_text(str(peak))
        for report in local.glob("*.json"):
            shutil.copyfile(report, report.name)
        return status.returncode


if __name__ == "__main__":
    raise SystemExit(main())
