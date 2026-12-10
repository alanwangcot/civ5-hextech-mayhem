#!/usr/bin/python3
"""Serve private build inputs and atomically publish signed CHM downloads over SSH."""

import base64
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile


ROOT = Path("/srv/chm")
CI = ROOT / "ci"
PUBLIC = ROOT / "public/chm"
RELEASES = PUBLIC / "releases"
UPDATES = PUBLIC / "updates/v1"
HISTORY = ROOT / "release-history"
GAME = re.compile(r"HextechMayhem-(0\.1\.0-alpha(\d{1,6}))\.zip")
LAUNCHER = re.compile(r"文明海斗启动器-(\d{1,6}\.\d{1,6}\.\d{1,6})\.exe")
LIMIT = 128 * 1024 * 1024


def read_manifest(name):
    return json.loads((UPDATES / name).read_bytes())


def serve(path):
    with path.open("rb") as data:
        shutil.copyfileobj(data, sys.stdout.buffer)


def sign(data):
    signature = subprocess.check_output(
        ["openssl", "dgst", "-sha256", "-sign", str(CI / "signing.pem"), str(data)]
    )
    return base64.b64encode(signature).decode("ascii")


def stage_manifest(stage, data, name, field, value):
    path = stage / name
    manifest = {field: value, "signature": sign(data)}
    path.write_text(json.dumps(manifest, separators=(",", ":")), encoding="ascii")
    return path


def confirm_main(sha):
    url = "https://api.github.com/repos/alanwangcot/civ5-hextech-mayhem/git/ref/heads/main"
    request = Request(url, headers={"User-Agent": "CHM-release-server"})
    with urlopen(request, timeout=20) as response:
        if json.load(response)["object"]["sha"] != sha:
            raise ValueError("GitHub main has changed. Its newer run will publish the release.")


def install(stage, manifests, assets):
    for asset in assets:
        if (RELEASES / asset.name).exists():
            raise ValueError(f"Immutable public file already exists: {asset.name}")
    for manifest, previous_version in manifests:
        shutil.copy2(UPDATES / manifest.name, HISTORY / f"{previous_version}-{manifest.name}")
    for asset in assets:
        asset.chmod(0o644)
        os.replace(asset, RELEASES / asset.name)
    for manifest, _ in manifests:
        manifest.chmod(0o644)
        os.replace(manifest, UPDATES / manifest.name)


def publish(sha):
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
                raise ValueError("Expected a game ZIP and optionally a launcher EXE")
            game = launcher = None
            for item in files:
                match_game = GAME.fullmatch(item.filename)
                match_launcher = LAUNCHER.fullmatch(item.filename)
                path = stage / item.filename
                if match_game and game is None:
                    build_id, alpha = match_game.groups()
                    game = path
                elif match_launcher and launcher is None:
                    launch_version = match_launcher[1]
                    launcher = path
                else:
                    raise ValueError("Unexpected release file")
                with archive.open(item) as source, path.open("wb") as dest:
                    shutil.copyfileobj(source, dest)
        if game is None:
            raise ValueError("Missing the game ZIP")
        with ZipFile(game) as archive:
            if archive.read("HextechMayhem/build-id.txt").decode("ascii").strip() != build_id:
                raise ValueError("Game ZIP Build ID does not match its filename")
            for name in ("CvGameCore_Expansion2.dll", "CHM_Encyclopedia.json", "CHM_EncyclopediaIcons.png"):
                archive.getinfo(f"HextechMayhem/{name}")
        with (ROOT / ".publish.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            confirm_main(sha)
            previous_build = read_manifest("latest.json")["buildId"]
            previous_alpha = GAME.fullmatch(f"HextechMayhem-{previous_build}.zip")
            if previous_alpha is None or int(alpha) <= int(previous_alpha[2]):
                raise ValueError(f"Expected an Alpha newer than {previous_build}")
            assets = [game]
            manifests = [(stage_manifest(stage, game, "latest.json", "buildId", build_id), previous_build)]
            if launcher is not None:
                previous_launcher = read_manifest("launcher.json")["version"]
                if tuple(map(int, launch_version.split("."))) <= tuple(map(int, previous_launcher.split("."))):
                    raise ValueError(f"Expected a launcher newer than {previous_launcher}")
                assets.append(launcher)
                manifests.append((stage_manifest(stage, launcher, "launcher.json", "version", launch_version),
                                  previous_launcher))
            install(stage, manifests, assets)
        print(f"Published {build_id} from {sha}")


def main():
    command = os.environ.get("SSH_ORIGINAL_COMMAND", "").split()
    if command == ["state"]:
        print(json.dumps({"buildId": read_manifest("latest.json")["buildId"],
                          "version": read_manifest("launcher.json")["version"]}))
    elif command == ["inputs"]:
        serve(CI / "inputs.zip")
    elif command == ["previous"]:
        build_id = read_manifest("latest.json")["buildId"]
        serve(RELEASES / f"HextechMayhem-{build_id}.zip")
    elif len(command) == 2 and command[0] == "publish" and re.fullmatch(r"[0-9a-f]{40}", command[1]):
        publish(command[1])
    else:
        raise ValueError("Unsupported CHM deployment command")


if __name__ == "__main__":
    try:
        main()
    except (BadZipFile, KeyError, OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
