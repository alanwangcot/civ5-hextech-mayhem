# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The private build inputs for a workflow run, without downloading them from the server every time.

    python tools/ci_inputs.py name              writes name=... for the cache step to $GITHUB_OUTPUT
    python tools/ci_inputs.py fetch FOLDER      unpacks the inputs, from the cached copy when there is one

The compiler and the game files are licensed, and anyone can read a public repository's cache. The cached
copy is therefore encrypted with a key made from the deploy key, which only this repository's runs have.
"""
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

CACHED = Path("build-inputs.enc")


def server(folder):
    """The SSH command for the server's one release account."""
    identity, hosts = folder / "id_ed25519", folder / "known_hosts"
    identity.write_text(os.environ["CHM_DEPLOY_KEY"].strip() + "\n", encoding="ascii", newline="\n")
    identity.chmod(0o600)
    if os.name == "nt":  # Since Python 3.12.4 a temporary folder passes on a permission that ssh refuses
        subprocess.run(["icacls", identity, "/inheritance:r", "/grant:r", os.environ["USERNAME"] + ":F"], check=True,
                       stdout=subprocess.DEVNULL)
    hosts.write_text(os.environ["CHM_DEPLOY_HOST_KEY"].strip() + "\n", encoding="ascii", newline="\n")
    return ["ssh", "-T", "-i", str(identity), "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=20",
            "-o", "ServerAliveInterval=20", "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={hosts.as_posix()}",
            f"chm-deploy@{os.environ['CHM_DEPLOY_HOST']}"]


def cipher(way, source, target):
    secret = sha256(b"CHM build inputs\n" + os.environ["CHM_DEPLOY_KEY"].strip().encode()).hexdigest()
    return subprocess.run(["openssl", "enc", way, "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-salt", "-pass", "env:CHM_INPUTS_PASS",
                           "-in", source, "-out", target], env=dict(os.environ, CHM_INPUTS_PASS=secret)).returncode == 0


def digest(path):
    whole = sha256()
    with path.open("rb") as file:
        while part := file.read(1 << 20):
            whole.update(part)
    return whole.hexdigest()


def forget_key():
    """Nothing that a build starts needs the key to the server."""
    for name in ("CHM_DEPLOY_KEY", "CHM_DEPLOY_HOST_KEY"):
        os.environ.pop(name, None)


def fetch(ssh, folder, scratch):
    """Unpack the server's current inputs into folder. A cached copy must match the server's checksum."""
    wanted, archive = subprocess.check_output([*ssh, "inputs-checksum"], text=True).strip(), scratch / "inputs.zip"
    if not (CACHED.is_file() and cipher("-d", CACHED, archive) and digest(archive) == wanted):
        print("Downloading the build inputs from the server", flush=True)
        with archive.open("wb") as output:
            subprocess.run([*ssh, "inputs"], stdout=output, check=True)
        if digest(archive) != wanted:
            raise SystemExit("The build inputs arrived damaged.")
        if not cipher("-e", archive, CACHED):
            raise SystemExit("Could not encrypt the cached copy.")
    shutil.unpack_archive(archive, folder)
    archive.unlink()
    return wanted


def main():
    with tempfile.TemporaryDirectory(prefix="chm-inputs-") as temp:
        ssh = server(Path(temp))
        if sys.argv[1] == "name":
            wanted = subprocess.check_output([*ssh, "inputs-checksum"], text=True).strip()
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="ascii") as output:
                output.write(f"name=chm-inputs-{wanted[:24]}\n")
        else:
            fetch(ssh, Path(sys.argv[2]), Path(temp))


if __name__ == "__main__":
    main()
