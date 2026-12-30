"""Update a launcher's saved match package over a small server that counts what it sends.

  python3 tests/test_package_delta.py --launcher LAUNCHER.exe --key TEST-KEY.pem --port PORT --test PackageDeltaTest.exe \
      --old OLD.zip --new NEW.zip [--run wine]

Build the launcher for http://127.0.0.1:PORT and for the public part of TEST-KEY.pem.
"""
import argparse
import base64
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import random
import re
import shutil
import subprocess
import tempfile
from threading import Thread

parser = argparse.ArgumentParser(description=__doc__)
for name in ("launcher", "key", "test", "old", "new"):
    parser.add_argument("--" + name, type=Path, required=True)
parser.add_argument("--port", type=int, required=True)
parser.add_argument("--run", nargs="*", default=[])
options = parser.parse_args()
build = re.fullmatch(r"CHM-Match-(.+)\.zip", options.new.name)[1]
new = options.new.read_bytes()
signature = subprocess.run(["openssl", "dgst", "-sha256", "-sign", options.key], input=new, stdout=subprocess.PIPE, check=True).stdout
manifest = json.dumps(dict(buildId=build, signature=base64.b64encode(signature).decode())).encode()
served = dict(sent=0, asked=0, ranges=True, cut=0)


class Server(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        data, status, extra = (manifest if self.path.endswith(".json") else new), 200, {}
        wanted = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if wanted and served["ranges"]:
            first, last = wanted[1], wanted[2]
            start = int(first) if first else len(data) - int(last)
            end = int(last) + 1 if first else len(data)
            extra["Content-Range"], status = f"bytes {start}-{end - 1}/{len(data)}", 206
            data = data[start:end]
        served["asked"] += 1
        served["sent"] += len(data)
        self.send_response(status)
        for name, value in dict(extra, **{"Content-Length":str(len(data))}).items():
            self.send_header(name, value)
        self.end_headers()
        if served["cut"] and status == 206 and served["asked"] > served["cut"]:
            self.wfile.write(data[:len(data) // 2])
            self.close_connection = True
            return
        self.wfile.write(data)

    def log_message(self, *_):
        pass


def damaged(path):
    """The same package with other bytes in the middle of its pictures."""
    data = bytearray(path.read_bytes())
    chance = random.Random(1)
    for _ in range(40):
        at = chance.randrange(len(data) // 4, len(data) // 2)
        data[at] ^= 0x5a
    return bytes(data)


def fetch(name, saved, most, **how):
    served.update(dict(sent=0, asked=0, ranges=True, cut=0), **how)
    with tempfile.TemporaryDirectory(dir=options.test.parent) as folder:
        folder = Path(folder)
        (folder / "saved").mkdir()
        (folder / "new").mkdir()
        for i, data in enumerate(saved):
            (folder / f"saved/{i}.zip").write_bytes(data)
        done = subprocess.run([*options.run, options.test, options.launcher, folder, build, sha256(new).hexdigest()], capture_output=True, text=True, timeout=100)
        assert done.returncode == 0, (name, done.stdout, done.stderr[-600:])
        assert (folder / f"new/{build}.zip").read_bytes() == new, name
        assert [p.name for p in (folder / "new").iterdir()] == [build + ".zip"], name
    print(f"{name}: {served['sent'] / 1e6:.2f} MB in {served['asked']} requests", flush=True)
    assert served["sent"] < most, (name, served)


server = ThreadingHTTPServer(("127.0.0.1", options.port), Server)
Thread(target=server.serve_forever, daemon=True).start()
old, whole = options.old.read_bytes(), len(new) + 10000
fetch("an update", [old], len(new) / 10)
fetch("a first download", [], whole + 300000)
fetch("a damaged saved package", [damaged(options.old)], 2.2 * whole)
fetch("something else in the folder", [b"not a package", old[:-4000]], whole + 300000)
fetch("a server without parts", [old], 2.1 * whole, ranges=False)
fetch("a connection that breaks", [old], 1.6 * whole, cut=4)
print("passed")
