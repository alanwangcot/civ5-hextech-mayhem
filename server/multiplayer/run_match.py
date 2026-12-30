#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Create or resume the match in one private folder and run it to its end.

match_service.py writes match.json there first. This process never sees the
website's accounts. It leaves the invitations, status.json and the journal.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

STAGE = Path(__file__).resolve().parent
ATTEMPTS = 3  # A lost game core or coordinator resumes from the journal.
RECENT = 900  # Seconds. A long match may recover more often than that.


def main():
    folder = Path(sys.argv[1]).resolve(strict=True)
    settings = json.loads((folder / "match.json").read_text(encoding="utf-8"))
    env = dict(os.environ, WINEDEBUG="-all", WINEDLLOVERRIDES="mscoree,mshtml=")
    env.setdefault("WINEPREFIX", str(folder / "prefix"))
    env.pop("DISPLAY", None)
    env["CHM_MATCH_MOD"] = settings.get("mod", "chm")
    if not (Path(env["WINEPREFIX"]) / "system.reg").exists():
        Path(env["WINEPREFIX"]).mkdir(parents=True, exist_ok=True)
        subprocess.run(["wineboot", "--init"], env=env, check=True, timeout=180,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def python(script, *args, **more):
        return subprocess.run([sys.executable, "-B", "-u", STAGE / script, *args], env=env, cwd=folder, **more)

    opening = folder / "Probe.Civ5Save"
    if not opening.exists():
        for attempt in range(ATTEMPTS):
            if python("new_match.py", folder, *settings["civs"]).returncode == 0:
                break
        else:
            return 1

    # A later starting era begins on a later turn.
    first = json.loads((folder / "baseline.json").read_text(encoding="utf-8"))["turn"]
    env.update(CHM_MATCH_DATA=str(folder), CHM_MATCH_OPENING=str(opening),
               CHM_MATCH_RULES=json.dumps(dict(settings["rules"], first=first)),
               CHM_INVITE_HOST=settings["host"], CHM_INVITE_PORT=str(settings["port"]),
               CHM_MATCH_VIEW=str(folder / "live"))
    if settings.get("listen"):
        env["CHM_LISTEN"] = settings["listen"]
    failures = []
    while len(failures) < ATTEMPTS:
        with TemporaryDirectory(prefix="chm-match-") as runtime:
            env["RUNTIME_DIRECTORY"] = os.getenv("RUNTIME_DIRECTORY") or runtime
            code = python("coordinator.py").returncode
        if code == 0:
            return 0
        failures = [at for at in failures if monotonic() - at < RECENT] + [monotonic()]
        print(f"Coordinator stopped ({code}), {len(failures)} of {ATTEMPTS} in a short time", flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
