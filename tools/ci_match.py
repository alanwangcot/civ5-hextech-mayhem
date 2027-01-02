# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Build and hand over a release of the match server. GitHub runs this for main.

    python tools/ci_match.py check      on Linux, as the server's own code runs there
    python tools/ci_match.py INPUTS     on Windows, as the game does

A push that changes only the website or the match scripts keeps the game that the server has, so
players download nothing. The server pauses a running match with a notice, updates and goes on.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from time import sleep, time
from zipfile import ZIP_STORED, ZipFile

import ci_inputs
from ci_release import beta, version
import ci_sources

ROOT = ci_sources.ROOT
HOST = "https://github.com/ruskyandrei/civ5-headless.git"
WAIT = 900


def run(*command, **more):
    print("+", *(str(part) for part in command), flush=True)
    return subprocess.run([str(part) for part in command], cwd=ROOT, check=True, **more)


def python(*command, **more):
    return run(*(os.environ.get("CHM_BUILD_PYTHON", "").split() or [sys.executable]), "-B", *command, **more)


def build_game(inputs, work, build):
    """Both game cores, the headless host and one checked opening. Returns the server's game package."""
    game, tools = inputs / "match/game", inputs / "toolchain"
    flags = ["--sdk", inputs / "sdk", "--vc", tools / "Microsoft Visual Studio 9.0/VC", "--windows-sdk", tools / "Microsoft SDKs/Windows/v6.0A"]
    # Run the regular release checks before the unified game can reach players.
    python("tests/network/run.py", *flags, "--game", inputs / "game")
    with ThreadPoolExecutor() as pool:
        def host():
            if ready := os.environ.get("CHM_BUILD_HOST"):  # A tested host, for a run away from GitHub
                return run("cp", "-r", ready, work)
            source = work.with_name("civ5-headless")
            run("git", "clone", "-q", HOST, source)
            pin = next(line.split('"')[1] for line in (ROOT / "tests/mp_probe/build_host.py").read_text(encoding="utf-8").splitlines()
                       if line.startswith("PIN = "))
            run("git", "-C", source, "checkout", "-q", "--detach", pin)
            return python("tests/mp_probe/build_host.py", source, "--toolchain", tools, "--game", game, "--output", work, "--cache", inputs / "match/cache")
        jobs = [pool.submit(host), *(pool.submit(python, "tools/build.py", flavor, "--build-id", build, *flags) for flavor in ("--mp-probe", "--mp-bnw"))]
        for job in jobs:
            job.result()
    # The host loads the new core, makes a tournament map and loads its save again.
    python("tests/mp_probe/fresh_stage.py", "--work", work, "--game", game, "--tournament", "--civs", "CIVILIZATION_EGYPT", "CIVILIZATION_ROME")
    package, = work.glob("fresh-*/game.tar.gz")
    return package


def checks():
    """Quick tests of the server's own code. They need no game."""
    for name in ("match_service", "match_rules", "match_site", "custom_rooms", "scoring", "match_stats",
                 "match_exports", "recording_backups"):
        run(sys.executable, "-B", f"tests/test_{name}.py")


def missing_pictures(inputs):
    """Cards added since the website's pictures were made. The match plays without them."""
    cards = json.loads((ROOT / "server/web/cards.json").read_text(encoding="utf-8"))
    codes = {str(card.get("id", "")) for card in cards} if isinstance(cards, list) else set(cards)
    have = {path.stem for path in (inputs / "match/art/live/augment").glob("*.webp")}
    return sorted(code for code in codes if code.isdigit() and code not in have) if have else []


def report_art(inputs, folder):
    """Add technology names to older website art in the temporary build folder."""
    art = inputs / "match/art"
    db = inputs / "match/cache/Civ5DebugDatabase.db"
    if not db.is_file():
        return art
    names = None
    for language, code in (("zh", "zh-CN"), ("en", "en")):
        page = art / "live" / f"names-{language}.json"
        if not page.is_file():
            continue
        book = json.loads(page.read_bytes())
        if "tech" in book["names"]:
            continue
        if names is None:
            from spectator.catalog import catalogs
            names = catalogs(db, inputs / "match/game")
            art = shutil.copytree(art, folder / "art")
        book["names"]["tech"] = names[code]["tech"]
        (art / "live" / page.name).write_text(json.dumps(book, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return art


def make(inputs, state, sha, folder, inputs_key):
    """The bundle that the server's installer accepts."""
    source = ci_sources.key(True, inputs_key)
    out, art = folder / "out", report_art(inputs, folder)
    out.mkdir()
    if state["game"] == source:
        print("The game has not changed. Players download nothing.", flush=True)
        known = folder / "builds.json"
        known.write_text(json.dumps(state["builds"]), encoding="utf-8")
        run(sys.executable, "-B", "server/deploy/bundle.py", "--keep-game", known, "--art", art, "--output", out, "--game-key", source)
    else:
        number = beta(json.loads((ROOT / "launcher/assets/PatchNotes.json").read_text(encoding="utf-8")))
        previous = (state.get("builds") or {}).get("chm")
        if previous and version(number) <= version(previous.split("-")[0]):
            raise SystemExit("The game changed. Add the next Beta to the patch notes before deploying.")
        build = f"{number}-{sha[:12]}"
        package = build_game(inputs, folder / "work", build)
        run(sys.executable, "-B", "server/deploy/bundle.py", "--game", package, "--art", art, "--output", out, "--game-key", source)
        for flavor in ("mp-probe", "mp-bnw"):
            run(sys.executable, "-B", "tools/match_package.py", "--game", inputs / "match/game", "--build", f"build/{flavor}", "--output", out)
    if missing := missing_pictures(inputs):
        print(f"::warning::The website has no picture for cards {', '.join(missing)}. Run server/web/build_art.py and renew the build inputs.", flush=True)
    bundle = folder / "release.zip"
    with ZipFile(bundle, "w", compression=ZIP_STORED) as archive:
        for path in sorted(out.iterdir()):
            archive.write(path, path.name)
    print(bundle, f"{bundle.stat().st_size >> 20} MB", flush=True)
    return bundle


def hand_over(ssh, bundle, sha, wait=WAIT):
    """The server installs by itself and says how it went. A failed release leaves the old one running."""
    with bundle.open("rb") as data:
        subprocess.run([*ssh, "match", sha], stdin=data, check=True)
    end, result = time() + wait, None
    while time() < end:
        sleep(5)
        result = json.loads(subprocess.check_output([*ssh, "match-state"]))["result"]
        if result and result["sha"] == sha and result["state"] != "installing":
            break
    if not result or result["sha"] != sha or result["state"] != "installed":
        text = result["text"] if result and result["sha"] == sha else "The server did not answer in time."
        raise SystemExit(f"::error::Not installed. {text}")
    print(result["text"])


def main():
    if sys.argv[1:] == ["check"]:
        return checks()
    inputs, sha = Path(sys.argv[1]).resolve(), os.environ["GITHUB_SHA"]
    with tempfile.TemporaryDirectory(prefix="chm-match-", ignore_cleanup_errors=True) as temp:
        folder = Path(temp)
        ssh = ci_inputs.server(folder)
        ci_inputs.forget_key()
        state = json.loads(subprocess.check_output([*ssh, "match-state"]))
        bundle = make(inputs, state, sha, folder, subprocess.check_output([*ssh, "inputs-checksum"], text=True).strip())
        hand_over(ssh, bundle, sha)


if __name__ == "__main__":
    main()
