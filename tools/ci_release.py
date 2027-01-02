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
from time import monotonic, sleep
from urllib.parse import quote
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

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


def installed_beta(ssh, source, number, sha, wait=1500):
    """The match workflow publishes one signed core shared by all CHM players."""
    deadline = monotonic() + wait
    while True:
        active = json.loads(subprocess.check_output([*ssh, "match-state"]))
        result = active.get("result") or {}
        if active.get("game") == source and result.get("state") != "installing":
            build = active["builds"]["chm"]
            if not re.fullmatch(re.escape(number) + r"-[0-9a-f]{12}-mp-probe", build):
                raise SystemExit(f"Expected Beta {number}, but the server has {build}.")
            return build
        if result.get("sha") == sha and result["state"] == "failed":
            raise SystemExit("The match release failed. " + result["text"])
        if monotonic() >= deadline:
            raise SystemExit("The matching Beta is not live. Check the match workflow, then retry this release.")
        print(f"Waiting for the match server to publish Beta {number}…", flush=True)
        sleep(15)


def stock_package(archive, build, number, out):
    """Adapt the signed Stock payload to the older updater's folder and numeric metadata.

    Keep the exact game DLL, gameplay SQL and UI. EUI installations use the new launcher.
    """
    folder = "HextechMayhem/"
    out.mkdir(exist_ok=True)
    target = out / f"HextechMayhem-{number}.zip"
    with ZipFile(archive) as package:
        if package.read("common/build-id.txt").decode("ascii").strip() != build:
            raise ValueError("The signed archive belongs to a different CHM build.")
        with ZipFile(target, "w", ZIP_DEFLATED) as flat:
            for entry in package.infolist():
                section, _, name = entry.filename.partition("/")
                if section not in ("common", "stock") or entry.is_dir():
                    continue
                data = package.read(entry)
                if name == "build-id.txt":
                    data = number.encode("ascii")
                elif name in ("CHM_Encyclopedia.json", "CHM_PatchNotes.json"):
                    book = json.loads(data)
                    book["buildId"] = number
                    data = json.dumps(book, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                flat.writestr(folder + name, data)
    return target


def build_release(ssh, paths, base_id, dev, sha, origin):
    # Dev packages carry the developer panel; build.py appends "-dev" to their Build ID.
    build_id = base_id + "-dev" if dev else base_id
    route = "/chm-dev" if dev else "/chm"
    state = json.loads(subprocess.check_output([*ssh, "state"]))
    brand = Path("launcher/Brand.cs").read_text(encoding="utf-8")
    launcher_version = re.search(r'const string Version = "([0-9.]+)"', brand)[1]
    new_launcher = version(launcher_version) > version(state["version"])
    inputs = paths / "inputs"
    inputs_key = ci_inputs.fetch(ssh, inputs, paths)
    ci_inputs.forget_key()
    source = ci_sources.key(False, "dev", inputs_key) if dev else ci_sources.key(True, inputs_key)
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
    elif dev:
        subprocess.run([sys.executable, "tools/build.py", *flags, "--dev-panel", "--build-id", base_id], check=True)
        subprocess.run([sys.executable, "tests/network/run.py", *flags, "--game", game, "--check-dev-panel"], check=True)
        subprocess.run([sys.executable, "tools/build.py", *flags, "--bnw-observer", "--build-id", base_id], check=True)
        subprocess.run([sys.executable, "tools/package.py", "--game", game, "--dev-panel", "--with-observer"], check=True)
        game_zip = Path("dist") / f"HextechMayhem-{build_id}.zip"
        subprocess.run([sys.executable, "tests/test_observer_package.py", "--game", game, game_zip], check=True)
        assets = [game_zip]
    else:
        build = installed_beta(ssh, source, base_id, sha)
        signed = paths / "beta.zip"
        subprocess.run(["pwsh", "-NoProfile", "-File", "tools/launcher.ps1", "fetch-beta",
                        "-PublicKey", inputs / "public-key.xml", "-Origin", origin, "-BuildId", build,
                        "-Archive", signed], check=True)
        game_zip = stock_package(signed, build, base_id, Path("dist"))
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
