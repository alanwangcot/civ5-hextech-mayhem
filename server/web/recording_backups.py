# Copyright (c) 2027 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Daily recording archives on a separate drive. The website database has its own independent backup.

The operator chooses the mount and installs the optional timer. Only the administrator panel
changes the schedule's enabled flag and retention policy. A fresh installation archives nothing.
"""
import argparse
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory, NamedTemporaryFile
from time import time
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile
import zlib

MIB = 1 << 20
DEFAULTS = dict(enabled=False, days=0, limitGiB=0, reserveMiB=1024)
# No invitations, certificates, keys, chat or logs from the connection helper.
REQUIRED = ("Probe.Civ5Save", "baseline.json", "match.json", "duel.sqlite")
LIVE = ("live/CHMSpectator.jsonl", "live/CHMWorld.jsonl")
FAILURES = (OSError, sqlite3.Error, ValueError, KeyError, BadZipFile, zlib.error)


def read(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write(path, data):
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as out:
        json.dump(data, out)
    os.replace(out.name, path)


def view(folder):
    """The panel only reads its own settings and the worker's most recent reports."""
    return dict(policy=read(folder / "settings.json", DEFAULTS), history=read(folder / "history.json", []))


def configure(folder, policy):
    if (set(policy) != set(DEFAULTS) or type(policy["enabled"]) is not bool or
            any(type(policy[k]) is not int or not lo <= policy[k] <= hi for k, lo, hi in (
                ("days", 0, 36500), ("limitGiB", 0, 100000), ("reserveMiB", 64, 1048576)))):
        raise ValueError("bad_request")
    state = view(folder)
    if policy["enabled"] and not state["policy"]["enabled"]:
        last = state["history"][0] if state["history"] else {}
        if not last.get("mounted") or time() - last["at"] > 36 * 3600:
            raise ValueError("drive_missing")
    folder.mkdir(mode=0o700, exist_ok=True)
    write(folder / "settings.json", policy)


@contextmanager
def on_drive(drive):
    """Keep the working directory on the checked file system for the whole worker process.

    systemd's writable bind path alone can look like a mount even when the data disk is absent.
    The device must also differ from the root device. Never create a missing mount or directory.
    """
    archive = drive / "chm-recordings"
    device = drive.stat().st_dev
    if (not drive.is_absolute() or archive.resolve() != archive or not os.path.ismount(drive)
            or device == Path(drive.anchor).stat().st_dev or not archive.is_dir()):
        raise OSError("Recording disk missing")
    previous = Path.cwd()
    os.chdir(archive)
    try:
        if Path(".").stat().st_dev != device or not os.access(".", os.W_OK):
            raise OSError("Recording directory unavailable")
        yield Path(".")
    finally:
        os.chdir(previous)


def snapshot(source, output):
    """Copy committed SQLite pages, including the most recent checkpoint and subsequent commands."""
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=30)) as src, \
            closing(sqlite3.connect(output)) as dst:
        src.backup(dst, pages=256)
        dst.execute("PRAGMA journal_mode=DELETE")
        if dst.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Journal failed its integrity check")
        row = dst.execute("SELECT build FROM saved_match").fetchone()
        if not row:
            raise ValueError("Missing game build")
        return row[0]


def check(path, number=None):
    """Read every member to check its CRC before publishing or restoring the ZIP."""
    with ZipFile(path) as bundle:
        names = bundle.namelist()
        if (len(names) != len(set(names)) or not set(REQUIRED).issubset(names)
                or set(names) - set(REQUIRED + LIVE + ("recording.json",)) or bundle.testzip()):
            raise ValueError("Invalid recording archive")
        data = json.loads(bundle.read("recording.json"))
        if type(data["match"]) is not int or (number is not None and data["match"] != number):
            raise ValueError("Wrong match")
        if set(data["files"]) != set(names) - {"recording.json"} or not data["build"]:
            raise ValueError("Incomplete recording")
        return data


def restore(path, dest):
    """Recover files into a new, private directory. Never replace a live match."""
    data = check(path)
    dest.mkdir(mode=0o700)
    with ZipFile(path) as bundle:
        for name in REQUIRED + LIVE + ("recording.json",):
            if name in bundle.namelist():
                file = dest / name
                file.parent.mkdir(mode=0o700, exist_ok=True)
                with bundle.open(name) as source, file.open("xb") as copy:
                    shutil.copyfileobj(source, copy)
    return data


def capture(folder, target, files, meta, headroom):
    # Keep both scratch files on the archive drive. Only replace the previous copy after verification.
    with TemporaryDirectory(dir=target.parent, prefix=".recording-") as scratch:
        journal, stage = Path(scratch) / "duel.sqlite", Path(scratch) / "recording.zip"
        meta["build"] = snapshot(folder / "duel.sqlite", journal)
        config = json.loads((folder / "match.json").read_text(encoding="utf-8"))
        config = {k: config[k] for k in ("mod", "settings", "rules", "civs") if k in config}
        with ZipFile(stage, "w", compression=ZIP_DEFLATED, compresslevel=5) as out:
            out.writestr("recording.json", json.dumps(meta))
            out.writestr("match.json", json.dumps(config))
            out.write(journal, "duel.sqlite")
            for name in files:
                if name in ("match.json", "duel.sqlite"):
                    continue
                # Live files can grow while we copy them. Limit each one to the length we measured.
                with (folder / name).open("rb") as src, out.open(name, "w") as dst:
                    left = files[name][0]
                    while left:
                        chunk = src.read(min(MIB, left))
                        if not chunk:
                            raise OSError("Recording changed during backup")
                        dst.write(chunk)
                        left -= len(chunk)
        if headroom is not None and stage.stat().st_size > headroom:
            return False
        check(stage, meta["match"])
        stage.replace(target)
    return True


def details(folder):
    files = {}
    for name in REQUIRED + LIVE + ("status.json",):
        path = folder / name
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError("Invalid recording path")
        if name in REQUIRED or path.is_file():
            info = path.stat()
            files[name] = [info.st_size, info.st_mtime_ns]
    status = read(folder / "status.json", {})
    ended = files["status.json"][1] / 1e9 if "status.json" in files and status.get("over") else None
    files.pop("status.json", None)
    return files, ended


def collect(matches, dest, policy, result):
    # Only our numbered archives in this dedicated folder participate in retention.
    archives = {int(p.stem): p for p in dest.glob("*.zip") if re.fullmatch(r"[1-9]\d*", p.stem) and not p.is_symlink()}
    sources = {int(p.name): p for p in matches.iterdir() if re.fullmatch(r"[1-9]\d*", p.name) and p.is_dir() and not p.is_symlink()}
    used = sum(p.stat().st_size for p in archives.values())
    cutoff = result["at"] - policy["days"] * 86400 if policy["days"] else 0
    limit = policy["limitGiB"] << 30
    reserve = policy["reserveMiB"] * MIB
    for number in sorted(sources.keys() | archives.keys()):
        path = dest / f"{number}.zip"
        try:
            old = None
            old_size = 0
            if number in archives:
                old_size = path.stat().st_size
                old = check(path, number)
                if old["ended"] and old["ended"] < cutoff:
                    path.unlink()
                    used -= old_size
                    result["expired"] += 1
                    continue
            if number not in sources:
                continue
            folder = sources[number]
            files, ended = details(folder)
            if ended and ended < cutoff:
                continue
            if old and old["files"] == files and old["ended"] == ended:
                continue
            if old and (old["ended"] and not ended or set(old["files"]) - set(files)):
                # Keep the good copy if the source has become incomplete during a restart.
                raise ValueError("Previously recorded data missing")
            # Worst case before compression plus SQLite's temporary copy and some ZIP overhead.
            needed = sum(item[0] for item in files.values()) + files["duel.sqlite"][0] + 2 * MIB
            if shutil.disk_usage(dest).free - needed < reserve:
                result["error"] = "low_space"
                break
            meta = dict(match=number, at=result["at"], ended=ended, files=files)
            if not capture(folder, path, files, meta, limit - used + old_size if limit else None):
                result["error"] = "limit"
                break
            used += path.stat().st_size - old_size
            result["written"] += 1
        except FAILURES as error:
            result["failed"].append(number)
            print(f"Recording {number}: {error}", flush=True)
    if result["failed"] and not result["error"]:
        result["error"] = "archive"


def daily(panel, matches, drive):
    state = view(panel)
    policy = state["policy"]
    result = dict(at=int(time()), drive=str(drive), enabled=policy["enabled"], mounted=False,
                  written=0, expired=0, failed=[], error=None)
    try:
        with on_drive(drive) as dest:
            result["mounted"] = True
            if policy["enabled"]:
                collect(matches, dest, policy, result)
            files = [p for p in dest.glob("*.zip") if p.stem.isdecimal() and not p.is_symlink()]
            result.update(count=len(files), bytes=sum(p.stat().st_size for p in files), free=shutil.disk_usage(dest).free)
            if policy["enabled"] and result["free"] < policy["reserveMiB"] * MIB and not result["error"]:
                result["error"] = "low_space"
    except FAILURES as error:
        print(error, flush=True)
        result["error"] = "archive" if result["mounted"] else "drive_missing"
    write(panel / "history.json", [result] + state["history"][:29])
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    job = commands.add_parser("daily")
    for name in ("drive", "matches", "panel"):
        job.add_argument("--" + name, type=Path, required=True)
    for action in ("verify", "restore"):
        command = commands.add_parser(action)
        command.add_argument("path", type=Path)
        if action == "restore":
            command.add_argument("dest", type=Path)
    args = cli.parse_args()
    if args.action == "daily":
        report = daily(args.panel, args.matches.absolute(), args.drive)
        print(json.dumps(report))
        return int(bool(report["error"]))
    data = check(args.path) if args.action == "verify" else restore(args.path, args.dest)
    print(f'Match {data["match"]}, build {data["build"]}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
