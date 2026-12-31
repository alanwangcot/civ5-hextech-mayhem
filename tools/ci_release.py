"""Build a main or dev branch release on Windows and send it to the CHM download server.

Players download every new mod package, so a push that changes nothing in it publishes none. The server
charges for what it sends: the build inputs and the last package come from the workflow's cache, and the
published files are compared by checksum.
"""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote
from urllib.request import Request, urlopen
from zipfile import ZIP_STORED, ZipFile

import ci_inputs
import ci_sources

PREVIOUS = Path("previous-package")  # Cached between runs under the build it holds


def version(text):
    return tuple(map(int, text.split(".")))


def beta(notes):
    """The Build ID of the newest Beta in the patch notes, which is also its number."""
    newest = notes["release"][0]
    if not re.fullmatch(r"\d+\.\d+\.\d+", newest["id"]) or newest["version"] != f"Beta {newest['id']}":
        raise SystemExit(f"The patch notes call build {newest['id']} {newest['version']}. Expected the same number.")
    return newest["id"]


def build_release(ssh, paths, base_id, dev, sha, origin):
    # Dev packages carry the developer panel; build.py appends "-dev" to their Build ID.
    build_id = base_id + "-dev" if dev else base_id
    mode = ["--dev-panel"] if dev else []
    route = "/chm-dev" if dev else "/chm"
    state = json.loads(subprocess.check_output([*ssh, "state"]))
    brand = Path("launcher/Brand.cs").read_text(encoding="utf-8")
    launcher_version = re.search(r'const string Version = "([0-9.]+)"', brand)[1]
    new_launcher = version(launcher_version) > version(state["version"])
    inputs = paths / "inputs"
    inputs_key = ci_inputs.fetch(ssh, inputs, paths)
    ci_inputs.forget_key()
    source = ci_sources.key(False, "dev" if dev else "release", inputs_key)
    if state["source"] == source:
        if not new_launcher:
            print("Nothing in the mod or the launcher has changed. Players download nothing.")
            return
        print("Only the launcher has changed.")
    elif state["buildId"] == build_id:
        raise SystemExit(f"{build_id} is already deployed and the mod has changed. Add the next version to the patch notes.")
    for wav in (inputs / "sounds").glob("*.wav"):
        shutil.copy2(wav, Path("sounds/Interface") / wav.name)

    game = inputs / "game"
    toolchain = inputs / "toolchain"
    flags = ["--sdk", inputs / "sdk",
             "--vc", toolchain / "Microsoft Visual Studio 9.0/VC",
             "--windows-sdk", toolchain / "Microsoft SDKs/Windows/v6.0A"]
    if state["source"] == source:
        game_zip, assets = previous_package(ssh, state["buildId"]), []
    else:
        subprocess.run([sys.executable, "tools/build.py", *flags, *mode, "--build-id", base_id], check=True)
        checks = ["--check-dev-panel"] if dev else []
        subprocess.run([sys.executable, "tests/network/run.py", *flags, "--game", game, *checks], check=True)
        if dev:
            subprocess.run([sys.executable, "tools/build.py", *flags, "--bnw-observer", "--build-id", base_id], check=True)
            mode.append("--with-observer")
        subprocess.run([sys.executable, "tools/package.py", "--game", game, *mode], check=True)
        game_zip = Path("dist") / f"HextechMayhem-{build_id}.zip"
        if dev:
            subprocess.run([sys.executable, "tests/test_observer_package.py", "--game", game, game_zip], check=True)
        assets = [game_zip]

    name = re.search(r'const string Name = "([^"]+)"', brand)[1]
    if dev:
        name += re.search(r'const string Edition = "([^"]+)"', brand)[1]
    if new_launcher:
        launcher = ["-Channel", "dev"] if dev else []
        if state["buildId"] and game_zip in assets:
            launcher += ["-PreviousArchive", previous_package(ssh, state["buildId"])]
        subprocess.run(["pwsh", "-NoProfile", "-File", "tools/launcher.ps1", "build",
                        "-PublicKey", inputs / "public-key.xml", "-Origin", origin, "-Site", os.environ["CHM_SITE"],
                        "-Archive", game_zip, *launcher], check=True)
        assets.append(Path("dist") / f"{name}-{launcher_version}.exe")

    bundle = paths / "release.zip"
    with ZipFile(bundle, "w", compression=ZIP_STORED) as out:
        for asset in assets:
            out.write(asset, asset.name)
    with bundle.open("rb") as data:
        subprocess.run([*ssh, "publish", sha, source], stdin=data, check=True)

    for asset in assets:
        if subprocess.check_output([*ssh, "checksum", "game" if asset is game_zip else "launcher"], text=True).strip() != ci_inputs.digest(asset):
            raise ValueError(f"Published bytes differ for {asset.name}")
        # The address must work for players too. Its headers are enough to see that.
        with urlopen(Request(f"{origin}{route}/releases/{quote(asset.name)}", method="HEAD"), timeout=30) as live:
            if int(live.headers["Content-Length"]) != asset.stat().st_size:
                raise ValueError(f"The public address serves another {asset.name}")
    if game_zip in assets:
        with urlopen(f"{origin}{route}/updates/v1/latest.json", timeout=30) as live:
            if json.load(live)["buildId"] != build_id:
                raise ValueError(f"Public update manifest does not point to {build_id}")
        shutil.rmtree(PREVIOUS, ignore_errors=True)
        PREVIOUS.mkdir()
        shutil.copyfile(game_zip, PREVIOUS / game_zip.name)
    print(f"Published and verified {', '.join(asset.name for asset in assets)} from {sha}.")


def previous_package(ssh, build_id):
    """The package that players have now, from the cache or else from the server."""
    package = PREVIOUS / f"HextechMayhem-{build_id}.zip"
    wanted = subprocess.check_output([*ssh, "checksum", "game"], text=True).strip()
    if not package.is_file() or ci_inputs.digest(package) != wanted:
        shutil.rmtree(PREVIOUS, ignore_errors=True)
        PREVIOUS.mkdir()
        with package.open("wb") as output:
            subprocess.run([*ssh, "previous"], stdout=output, check=True)
    return package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", choices=("release", "dev"), default="release")
    dev = parser.parse_args().channel == "dev"
    # Dev packages are numbered by GitHub, which counts every run, including failed or superseded pushes.
    base_id = f"0.1.0-build{os.environ['GITHUB_RUN_NUMBER']}" if dev else beta(
        json.loads(Path("launcher/assets/PatchNotes.json").read_text(encoding="utf-8")))
    sha = os.environ["GITHUB_SHA"]
    host = os.environ["CHM_DEPLOY_HOST"]
    origin = f"http://{host}"
    with tempfile.TemporaryDirectory(prefix="chm-release-") as temp:
        paths = Path(temp)
        ssh = ci_inputs.server(paths)
        build_release([*ssh, "dev"] if dev else ssh, paths, base_id, dev, sha, origin)


if __name__ == "__main__":
    main()
