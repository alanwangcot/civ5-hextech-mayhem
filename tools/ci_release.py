"""Build a main-branch release on Windows and send it to the CHM download server."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote
from urllib.request import urlopen
from zipfile import ZIP_STORED, ZipFile


def version(text):
    return tuple(map(int, text.split(".")))


def build_release(ssh, paths, build_id, sha, origin):
    state = json.loads(subprocess.check_output([*ssh, "state"]))
    if state["buildId"] == build_id:
        print(f"{build_id} is already deployed.")
        return
    with (paths / "inputs.zip").open("wb") as output:
        subprocess.run([*ssh, "inputs"], stdout=output, check=True)
    inputs = paths / "inputs"
    shutil.unpack_archive(paths / "inputs.zip", inputs)
    for wav in (inputs / "sounds").glob("*.wav"):
        shutil.copy2(wav, Path("sounds/Interface") / wav.name)

    game = inputs / "game"
    toolchain = inputs / "toolchain"
    flags = ["--sdk", inputs / "sdk",
             "--vc", toolchain / "Microsoft Visual Studio 9.0/VC",
             "--windows-sdk", toolchain / "Microsoft SDKs/Windows/v6.0A"]
    subprocess.run([sys.executable, "tools/build.py", *flags, "--build-id", build_id], check=True)
    subprocess.run([sys.executable, "tests/network/run.py", *flags, "--game", game], check=True)
    subprocess.run([sys.executable, "tools/package.py", "--game", game], check=True)
    game_zip = Path("dist") / f"HextechMayhem-{build_id}.zip"

    brand = Path("launcher/Brand.cs").read_text(encoding="utf-8")
    name = re.search(r'const string Name = "([^"]+)"', brand)[1]
    launcher_version = re.search(r'const string Version = "([0-9.]+)"', brand)[1]
    assets = [game_zip]
    if version(launcher_version) > version(state["version"]):
        previous = paths / "previous.zip"
        with previous.open("wb") as output:
            subprocess.run([*ssh, "previous"], stdout=output, check=True)
        subprocess.run(["pwsh", "-NoProfile", "-File", "tools/launcher.ps1", "build",
                        "-PublicKey", inputs / "public-key.xml", "-Origin", origin,
                        "-Archive", game_zip, "-PreviousArchive", previous], check=True)
        assets.append(Path("dist") / f"{name}-{launcher_version}.exe")

    bundle = paths / "release.zip"
    with ZipFile(bundle, "w", compression=ZIP_STORED) as out:
        for asset in assets:
            out.write(asset, asset.name)
    with bundle.open("rb") as data:
        subprocess.run([*ssh, "publish", sha], stdin=data, check=True)

    for asset in assets:
        with urlopen(f"{origin}/chm/releases/{quote(asset.name)}", timeout=90) as live:
            with asset.open("rb") as built:
                for chunk in iter(lambda: built.read(1024 * 1024), b""):
                    if live.read(len(chunk)) != chunk:
                        raise ValueError(f"Published bytes differ for {asset.name}")
                if live.read(1):
                    raise ValueError(f"Published file is longer than expected: {asset.name}")
    with urlopen(f"{origin}/chm/updates/v1/latest.json", timeout=30) as live:
        if json.load(live)["buildId"] != build_id:
            raise ValueError(f"Public update manifest does not point to {build_id}")
    print(f"Published and verified {build_id} from {sha}.")


def main():
    # GitHub numbers every execution of this workflow, including failed or superseded pushes.
    build_id = f"0.1.0-alpha{35 + int(os.environ['GITHUB_RUN_NUMBER'])}"
    sha = os.environ["GITHUB_SHA"]
    host = os.environ["CHM_DEPLOY_HOST"]
    origin = f"http://{host}"
    with tempfile.TemporaryDirectory(prefix="chm-release-") as temp:
        paths = Path(temp)
        identity = paths / "id_ed25519"
        identity.write_text(os.environ.pop("CHM_DEPLOY_KEY").strip() + "\n", encoding="ascii")
        known_hosts = paths / "known_hosts"
        known_hosts.write_text(os.environ.pop("CHM_DEPLOY_HOST_KEY").strip() + "\n", encoding="ascii")
        ssh = ["ssh", "-T", "-i", str(identity), "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
               "-o", "ConnectTimeout=20", "-o", "ServerAliveInterval=20",
               "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={known_hosts.as_posix()}",
               f"chm-deploy@{host}"]
        build_release(ssh, paths, build_id, sha, origin)


if __name__ == "__main__":
    main()
