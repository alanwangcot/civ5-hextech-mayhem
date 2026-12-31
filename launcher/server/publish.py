#!/usr/bin/python3
"""Serve private build inputs and atomically publish signed CHM downloads over SSH."""

import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile


ROOT = Path("/srv/chm")
CI = ROOT / "ci"
LIMIT = 128 * 1024 * 1024
# The match server's own installer takes a release from this folder and answers in the other one.
MATCH = CI / "match"
MATCH_RESULT = CI / "match-result/latest.json"
MATCH_LIVE = Path("/opt/chm-match/current")


class Channel:
    def __init__(self, branch, public, history, game, launcher):
        self.branch = branch
        self.releases = ROOT / "public" / public / "releases"
        self.updates = ROOT / "public" / public / "updates/v1"
        self.history = ROOT / history
        self.game = re.compile(game)
        self.launcher = re.compile(launcher + r"-(\d{1,6}\.\d{1,6}\.\d{1,6})\.exe")


# Both workflows use one deploy key. A leading "dev" in the SSH command selects the dev channel.
# Each channel only accepts its own file names, and publishing checks its branch head on GitHub.
CHANNELS = {
    "release": Channel("main", "chm", "release-history",
                       r"HextechMayhem-(\d{1,6}\.\d{1,6}\.\d{1,6}(?:-alpha\d{1,6})?)\.zip", "文明海斗启动器"),
    "dev": Channel("dev", "chm-dev", "release-history-dev",
                   r"HextechMayhem-(0\.1\.0-build\d{1,6}-dev)\.zip", "文明海斗启动器开发版"),
}


def order(build_id):
    """Beta 1.0.18 is build 1.0.18. It follows 0.1.0-alpha82, the last build that was numbered by workflow run."""
    return tuple(map(int, re.findall(r"\d+", build_id)))


def read_manifest(channel, name):
    """Return a live manifest, or None before the channel's first release."""
    path = channel.updates / name
    return json.loads(path.read_bytes()) if path.exists() else None


def serve(path):
    with path.open("rb") as data:
        shutil.copyfileobj(data, sys.stdout.buffer)


def checksum(path):
    """What a file holds, for a workflow that has it already and must not download it again."""
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def current(channel, kind):
    """The file that players get now."""
    if kind == "game":
        return channel.releases / f"HextechMayhem-{read_manifest(channel, 'latest.json')['buildId']}.zip"
    wanted = read_manifest(channel, "launcher.json")["version"]
    return next(path for path in channel.releases.glob(f"*-{wanted}.exe") if channel.launcher.fullmatch(path.name))


def match_state():
    """The match release in service, what its game was built from, and the last handed over release."""
    def text(name):
        path = MATCH_LIVE / name
        return path.read_text(encoding="ascii").strip() if path.is_file() else None
    return dict(release=text("VERSION"), game=text("GAME"), builds=json.loads(text("games.json") or "null"),
                result=json.loads(MATCH_RESULT.read_text(encoding="utf-8")) if MATCH_RESULT.is_file() else None)


def wait_for_match_server(seconds=180):
    """Its installer compares the files here before and after its own work, and takes a change for a mistake of its own."""
    until = time.monotonic() + seconds
    while (MATCH / "ready").exists() or (match_state()["result"] or {}).get("state") == "installing":
        if time.monotonic() > until:
            break
        time.sleep(1)


def hand_over(sha):
    """Leave a match release for the installer. This account can't install or restart anything itself."""
    confirm_branch(CHANNELS["release"], sha)
    ready = MATCH / "ready"
    if ready.exists():
        raise ValueError("Another match release is still waiting to be installed.")
    draft = MATCH / "release.partial"
    remaining = LIMIT
    with draft.open("wb") as output:
        for data in iter(lambda: sys.stdin.buffer.read(1024 * 1024), b""):
            remaining -= len(data)
            if remaining < 0:
                raise ValueError("Match release exceeds 128 MiB")
            output.write(data)
    os.replace(draft, MATCH / "release.zip")
    note = MATCH / "ready.partial"
    note.write_text(sha, encoding="ascii")
    os.replace(note, ready)
    print(f"Handed over the match release from {sha}")


def sign(data):
    signature = subprocess.check_output(
        ["openssl", "dgst", "-sha256", "-sign", str(CI / "signing.pem"), str(data)]
    )
    return base64.b64encode(signature).decode("ascii")


def label(archive, build_id):
    """What players call this build, from its own patch notes. A launcher that is older than it shows this."""
    try:
        notes = json.loads(archive.read("HextechMayhem/CHM_PatchNotes.json"))
        return next((entry["version"] for entry in notes["entries"] if entry["id"] == build_id), None)
    except (KeyError, TypeError, ValueError):
        return None


def stage_manifest(stage, data, name, field, value, **more):
    path = stage / name
    manifest = {field: value, "signature": sign(data), **more}
    path.write_text(json.dumps(manifest, separators=(",", ":")), encoding="ascii")
    return path


def confirm_branch(channel, sha):
    url = f"https://api.github.com/repos/alanwangcot/civ5-hextech-mayhem/git/ref/heads/{channel.branch}"
    request = Request(url, headers={"User-Agent": "CHM-release-server"})
    with urlopen(request, timeout=20) as response:
        if json.load(response)["object"]["sha"] != sha:
            raise ValueError(f"GitHub {channel.branch} has changed. Its newer run will publish the release.")


def install(channel, manifests, assets):
    for asset in assets:
        if (channel.releases / asset.name).exists():
            raise ValueError(f"Immutable public file already exists: {asset.name}")
    for manifest, previous_version in manifests:
        if previous_version is not None:
            shutil.copy2(channel.updates / manifest.name, channel.history / f"{previous_version}-{manifest.name}")
    for asset in assets:
        asset.chmod(0o644)
        os.replace(asset, channel.releases / asset.name)
    for manifest, _ in manifests:
        manifest.chmod(0o644)
        os.replace(manifest, channel.updates / manifest.name)


def publish(channel, sha, made_from=None):
    with tempfile.TemporaryDirectory(dir=CI / "stage") as temp:
        stage = Path(temp)
        bundle = stage / "bundle"
        with bundle.open("wb") as output:
            remaining = LIMIT
            for data in iter(lambda: sys.stdin.buffer.read(1024 * 1024), b""):
                remaining -= len(data)
                if remaining < 0:
                    raise ValueError("Release bundle exceeds 128 MiB")
                output.write(data)
        with ZipFile(bundle) as archive:
            files = archive.infolist()
            if not 1 <= len(files) <= 2 or sum(item.file_size for item in files) > LIMIT:
                raise ValueError("Expected a game ZIP, a launcher EXE or both")
            game = launcher = None
            for item in files:
                match_game = channel.game.fullmatch(item.filename)
                match_launcher = channel.launcher.fullmatch(item.filename)
                path = stage / item.filename
                if match_game and game is None:
                    build_id = match_game[1]
                    game = path
                elif match_launcher and launcher is None:
                    launch_version = match_launcher[1]
                    launcher = path
                else:
                    raise ValueError("Unexpected release file")
                with archive.open(item) as source, path.open("wb") as dest:
                    shutil.copyfileobj(source, dest)
        named = {}
        if game is not None:
            with ZipFile(game) as archive:
                if text := label(archive, build_id):
                    named["label"] = text
                if archive.read("HextechMayhem/build-id.txt").decode("ascii").strip() != build_id:
                    raise ValueError("Game ZIP Build ID does not match its filename")
                for name in ("CvGameCore_Expansion2.dll", "CHM_Encyclopedia.json", "CHM_EncyclopediaIcons.png"):
                    archive.getinfo(f"HextechMayhem/{name}")
        with (ROOT / ".publish.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            confirm_branch(channel, sha)
            assets, manifests = [], []
            if game is not None:
                latest = read_manifest(channel, "latest.json")
                previous_build = latest and latest["buildId"]
                if previous_build is not None:
                    if order(build_id) <= order(previous_build):
                        raise ValueError(f"Expected a build newer than {previous_build}")
                assets.append(game)
                manifests.append((stage_manifest(stage, game, "latest.json", "buildId", build_id, **named), previous_build))
            if launcher is not None:
                current = read_manifest(channel, "launcher.json")
                previous_launcher = current and current["version"]
                if previous_launcher is not None and (
                        tuple(map(int, launch_version.split("."))) <= tuple(map(int, previous_launcher.split(".")))):
                    raise ValueError(f"Expected a launcher newer than {previous_launcher}")
                assets.append(launcher)
                manifests.append((stage_manifest(stage, launcher, "launcher.json", "version", launch_version),
                                  previous_launcher))
            wait_for_match_server()
            install(channel, manifests, assets)
            if game is not None:
                # What this package was made from. The next run compares it before it builds another.
                (channel.history / "source.txt").write_text(made_from or "", encoding="ascii")
        print(f"Published {', '.join(asset.name for asset in assets)} from {sha}")


def main():
    command = os.environ.get("SSH_ORIGINAL_COMMAND", "").split()
    channel = CHANNELS["release"]
    if command[:1] == ["dev"]:
        channel, command = CHANNELS["dev"], command[1:]
    if command == ["state"]:
        latest, launcher = read_manifest(channel, "latest.json"), read_manifest(channel, "launcher.json")
        source = channel.history / "source.txt"
        print(json.dumps({"buildId": latest and latest["buildId"],
                          "source": source.read_text(encoding="ascii") if source.is_file() else None,
                          "version": launcher["version"] if launcher else "0.0.0"}))
    elif command == ["inputs"]:
        serve(CI / "inputs.zip")
    elif command == ["inputs-checksum"]:
        print(checksum(CI / "inputs.zip"))
    elif command in (["checksum", "game"], ["checksum", "launcher"]):
        print(checksum(current(channel, command[1])))
    elif command == ["match-state"]:
        print(json.dumps(match_state()))
    elif len(command) == 2 and command[0] == "match" and re.fullmatch(r"[0-9a-f]{40}", command[1]):
        hand_over(command[1])
    elif command == ["previous"]:
        build_id = read_manifest(channel, "latest.json")["buildId"]
        serve(channel.releases / f"HextechMayhem-{build_id}.zip")
    elif len(command) in (2, 3) and command[0] == "publish" and re.fullmatch(r"[0-9a-f]{40}", command[1]) and (
            len(command) == 2 or re.fullmatch(r"[0-9a-f]{20}", command[2])):
        publish(channel, *command[1:])
    else:
        raise ValueError("Unsupported CHM deployment command")


if __name__ == "__main__":
    try:
        main()
    except (BadZipFile, KeyError, OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
