# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The server's install files and the players' match package. Needs bash and openssl, no root and no server."""
import base64
from contextlib import closing, redirect_stdout
import hashlib
import importlib.util
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "server/deploy"
sys.path[:0] = [str(DEPLOY), str(ROOT / "tools"), str(ROOT / "server/web")]
import backup
import bundle
import match_package
import publish_game
import receive
import traffic
from store import Store

BUILD = "0.1.0-0123456789ab-mp-probe"
PLAIN = "0.1.0-0123456789ab-bnw-mp-probe"


class Package(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for kind in ("stock", "eui"):
            for name, text in {"build-id.txt": BUILD, match_package.CORE: "core", "UI/Both.lua": "same",
                               "UI/InGame.lua": kind, "FrontEnd/CHMJoinFile.lua": "CHMJoinFile = nil\n"}.items():
                self.write(f"{kind}/{name}", text)
        self.write("UI_bc1/InGame/InGame.lua", "their file")
        self.write("UI_bc1/Other/Other.lua", "not replaced")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def pack(self):
        return match_package.pack(self.root / "stock", self.root / "eui", self.root / "UI_bc1", self.root / "dist")

    def test_one_package_for_both_interfaces(self):
        with ZipFile(self.pack()) as package:
            self.assertEqual(sorted(package.namelist()), sorted([
                "common/build-id.txt", "common/" + match_package.CORE, "common/UI/Both.lua",
                "common/FrontEnd/CHMJoinFile.lua", "eui/UI/InGame.lua", "stock/UI/InGame.lua", "eui.json"]))
            self.assertEqual(json.loads(package.read("eui.json")),
                             {"InGame/InGame.lua": hashlib.sha256(b"their file").hexdigest()})

    def test_refused_packages(self):
        for name, text in (("eui/" + match_package.CORE, "another core"), ("stock/Match.Civ5Save", "a save"),
                           ("eui/FrontEnd/CHMJoinFile.lua", 'CHMJoinFile = "C:/x"'), ("stock/build-id.txt", "1.0.15")):
            path = self.root / name
            before = path.read_text(encoding="utf-8") if path.exists() else None
            self.write(name, text)
            with self.assertRaises(ValueError, msg=name):
                self.pack()
            self.write(name, before) if before else path.unlink()
        self.pack()

    @unittest.skipUnless(shutil.which("openssl"), "openssl signs on the server")
    def test_publish(self):
        for name, value in dict(GAME="game", RELEASES="releases", KEY="signing.pem").items():
            self.addCleanup(setattr, publish_game, name, getattr(publish_game, name))
            setattr(publish_game, name, self.root / value)
        self.write("game/build-id.txt", BUILD + "\n")
        self.write("game/" + match_package.CORE, "core")
        self.write("releases/latest.json", "untouched")
        subprocess.run(["openssl", "genrsa", "-out", publish_game.KEY, "2048"], check=True, capture_output=True)
        package = self.pack()
        for _ in range(2):
            publish_game.main(package)
        added = publish_game.RELEASES / package.name
        self.assertEqual(added.read_bytes(), package.read_bytes())
        manifest = json.loads(added.with_suffix(".json").read_text())
        self.assertEqual(manifest["buildId"], BUILD)
        (self.root / "signature").write_bytes(base64.b64decode(manifest["signature"]))
        subprocess.run(["openssl", "rsa", "-in", publish_game.KEY, "-pubout", "-out", self.root / "public.pem"],
                       check=True, capture_output=True)
        subprocess.run(["openssl", "dgst", "-sha256", "-verify", self.root / "public.pem", "-signature",
                        self.root / "signature", added], check=True, capture_output=True)
        self.assertEqual({p.name for p in publish_game.RELEASES.iterdir()},
                         {"latest.json", package.name, package.stem + ".json"})
        # The server's game changed after this package was made.
        self.write("game/" + match_package.CORE, "newer core")
        with self.assertRaises(SystemExit):
            publish_game.main(package)
        # The plain game's core is in its own folder of the same package.
        self.write("game/bnw/build-id.txt", PLAIN)
        self.write("game/bnw/" + match_package.CORE, "plain core")
        for kind in ("stock", "eui"):
            self.write(f"{kind}/build-id.txt", PLAIN)
            self.write(f"{kind}/{match_package.CORE}", "plain core")
        publish_game.main(self.pack())
        self.assertTrue((publish_game.RELEASES / f"CHM-Match-{PLAIN}.zip").exists())

    @unittest.skipIf(os.name == "nt", "the update service runs on Linux")
    def test_publish_never_follows_a_link(self):
        self.addCleanup(setattr, publish_game, "RELEASES", publish_game.RELEASES)
        publish_game.RELEASES = self.root / "releases"
        self.write("releases/latest.json", "untouched")
        self.write("private/key", "private")
        victim = self.root / "private/key"
        victim.chmod(0o600)
        for name in ("CHM-Match-x.zip", ".CHM-Match-x.zip.partial"):
            (publish_game.RELEASES / name).symlink_to(victim)
        with self.assertRaises(SystemExit):
            publish_game.add("CHM-Match-x.zip", b"new")
        (publish_game.RELEASES / "CHM-Match-y.zip").symlink_to(self.root / "private/new")
        with self.assertRaises(SystemExit):
            publish_game.add("CHM-Match-y.zip", b"new")
        publish_game.add("CHM-Match-z.zip", b"new")
        self.assertEqual((victim.read_text(), victim.stat().st_mode & 0o777), ("private", 0o600))
        self.assertFalse((self.root / "private/new").exists())
        self.assertEqual((publish_game.RELEASES / "CHM-Match-z.zip").stat().st_mode & 0o777, 0o644)
        self.assertEqual(len(list(publish_game.RELEASES.iterdir())), 5)

    def test_one_server_package_for_both_games(self):
        with tarfile.open(self.root / "game.tar.gz", "w:gz") as package:
            for name, text in {"build-id.txt": BUILD, "bnw/build-id.txt": PLAIN, "civ5headless.exe": "host",
                               "bnw/" + match_package.CORE: "plain core", "Probe.Civ5Save": "a test"}.items():
                entry = tarfile.TarInfo(name)
                entry.size = len(text)
                package.addfile(entry, BytesIO(text.encode()))
        added = {}
        builds = bundle.add_game(self.root / "game.tar.gz", lambda path, data, mode: added.update({path: mode}))
        self.assertEqual(builds, dict(chm=BUILD, bnw=PLAIN))
        self.assertEqual(added, {"games/chm/build-id.txt": 0o644, "games/chm/bnw/build-id.txt": 0o644,
                                 "games/chm/civ5headless.exe": 0o755, f"games/chm/bnw/{match_package.CORE}": 0o644})


class Server(unittest.TestCase):
    def test_backup(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            store = Store(folder / "site.db")
            with store.write() as db:
                backup.backup(folder / "site.db", folder, "while-in-use")
            with closing(sqlite3.connect(folder / "while-in-use.db")) as copy:
                self.assertEqual(copy.execute("SELECT COUNT(*) FROM users").fetchone(), (0,))
            for name in ("../site", "a/b", ""):
                with self.assertRaises(SystemExit):
                    backup.backup(folder / "site.db", folder, name)

    def test_panel_key_opens_one_port_only(self):
        text = (DEPLOY / "sshd.conf").read_text(encoding="ascii")
        for line in ("Match User chm-panel", "PermitOpen 127.0.0.1:8091", "PermitListen none", "PermitTTY no",
                     "PasswordAuthentication no", "AllowStreamLocalForwarding no"):
            self.assertIn(line, text)
        self.assertIn("ForceCommand", text)

    @unittest.skipUnless(shutil.which("bash"), "the server uses bash")
    def test_script_syntax(self):
        subprocess.run(["bash", "-n", DEPLOY / "chm-match"], check=True)

    @unittest.skipUnless(shutil.which("bash") and os.name != "nt", "the server is Linux")
    def test_root_never_follows_an_account_into_a_link(self):
        code = (DEPLOY / "chm-match").read_text(encoding="utf-8")
        parts = [code[code.index(f"\n{name}() {{"):] for name in ("die", "folder")]
        script = "".join(part[:part.index("\n}\n") + 3] if name == "folder" else part[:part.index("\n", 1) + 1]
                         for name, part in zip(("die", "folder"), parts))
        with TemporaryDirectory() as temp:
            root = Path(temp)
            secret, matches = root / "etc", root / "match/matches"
            secret.mkdir()
            secret.chmod(0o700)
            matches.parent.mkdir()

            def folder(parent):
                # Without root, chown is limited to our own account. The mode shows whether a link was followed.
                stat = f"stat() {{ echo {parent}; }}\n"
                return subprocess.run(["bash", "-c", f'{script}{stat}folder 755 "{os.getuid()}" "{matches}"'],
                                      capture_output=True, text=True)
            self.assertEqual(folder(0).returncode, 0)
            self.assertEqual(matches.stat().st_mode & 0o777, 0o755)
            matches.rename(root / "moved")
            matches.symlink_to(secret)
            self.assertIn("STOPPED", folder(0).stderr)
            self.assertEqual(secret.stat().st_mode & 0o777, 0o700)
            # An account that owns the folder around it could swap it at any moment.
            matches.unlink()
            self.assertIn("STOPPED", folder(1234).stderr)
            self.assertFalse(matches.exists())

    def test_no_service_owns_the_folder_around_its_folders(self):
        for path in (DEPLOY / "units").glob("*.service"):
            for line in path.read_text(encoding="utf-8").splitlines():
                names = line.partition("=")[2].split() if line.startswith("StateDirectory=") else []
                for name in names:
                    self.assertFalse([other for other in names if other.startswith(name + "/")], path.name)

    def test_every_service_is_shut_in(self):
        for path in (DEPLOY / "units").glob("*.service"):
            text = path.read_text(encoding="utf-8")
            if path.name == "chm-match-receive.service":
                # It installs, so it is root. It runs only the script that is installed already.
                self.assertIn("ExecStart=/bin/bash /opt/chm-match/current/deploy/chm-match receive\n", text)
                continue
            for line in ("ProtectSystem=strict", "ProtectHome=yes", "MemoryMax="):
                self.assertIn(line, text, path.name)
            # A dynamic user can never gain privileges either.
            self.assertRegex(text, "(?m)^(NoNewPrivileges|DynamicUser)=yes$", path.name)
            # chm-reports belongs to the update service. A shared drop-in name would reach it.
            self.assertNotIn("chm-reports", text, path.name)


class Traffic(unittest.TestCase):
    def listed(self, download=0, game=0, site=0, rest=0, **peers):
        ssh = [dict(elem=dict(val=dict(concat=["9.9.9.9", int(port[1:])]), timeout=3600, counter=dict(packets=1, bytes=sent))) for port, sent in peers.items()]
        counters = dict(download=download, game=game, site=site, rest=rest)
        return traffic.parse(json.dumps(dict(nftables=[dict(metainfo={}), dict(set=dict(name="ssh", **(dict(elem=ssh) if ssh else {})))] +
                                                      [dict(counter=dict(name=k, packets=1, bytes=v)) for k, v in counters.items()])))

    def test_days_and_purposes(self):
        midnight = 1798646400  # 31 December 2026 in China
        state = dict(updated=midnight - 300, days={}, counters={}, peers={})
        traffic.add(state, *self.listed(download=100, game=10, site=5, rest=50, p1=30, p2=15), {"9.9.9.9 1"}, midnight)
        self.assertEqual(state["days"], {"2026-12-30": dict(download=100, game=10, site=5, workflow=30, other=20)})
        # Only the growth counts. A connection the kernel had forgotten starts again at zero.
        state["updated"] = midnight
        traffic.add(state, *self.listed(download=100, game=25, site=5, rest=69, p1=4, p3=8), {"9.9.9.9 1", "9.9.9.9 3"}, midnight + 300)
        self.assertEqual(state["days"]["2026-12-31"], dict(download=0, game=15, site=0, workflow=12, other=7))
        self.assertEqual(sum(sum(day.values()) for day in state["days"].values()), 100 + 25 + 5 + 69)

    def test_workflow_logins(self):
        text = "Accepted publickey for chm-deploy from 1.2.3.4 port 55 ssh2: ED25519 SHA256:x\nAccepted publickey for root from 1.2.3.4 port 56 ssh2: x\n"
        self.assertEqual(traffic.LOGIN.findall(text), [("1.2.3.4", "55")])

    def test_the_table_only_counts(self):
        rules = traffic.RULES % dict(table=traffic.TABLE, site=8080, game=26900)
        self.assertNotRegex(rules, r"\b(drop|reject|queue|dnat|snat|masquerade|flush)\b")
        self.assertIn("policy accept", rules)


class FromGitHub(unittest.TestCase):
    """What the server accepts from the account that GitHub's key opens."""

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.box, self.installed = self.root / "box", self.root / "installed"
        self.box.mkdir()
        self.builds = dict(chm=BUILD, bnw=PLAIN)
        for name, text in self.files("old").items():
            path = self.installed / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def files(self, name, **more):
        return {"VERSION": name, "games.json": json.dumps(self.builds), "deploy/chm-match": "script", "server/web/x.py": name,
                "games/chm/build-id.txt": BUILD, "games/chm/peer.py": "old", "games/chm/bnw/build-id.txt": PLAIN, **more}

    def send(self, files, name="new", players=(f"CHM-Match-{BUILD}.zip",), entries=(), top="chm-match-new"):
        data = BytesIO()
        with tarfile.open(fileobj=data, mode="w:gz") as archive:
            for path, text in files.items():
                entry = tarfile.TarInfo(f"{top}/{path}")
                entry.size = len(text)
                archive.addfile(entry, BytesIO(text.encode()))
            for entry in entries:
                archive.addfile(entry)
        with ZipFile(self.box / "release.zip", "w") as bundle:
            bundle.writestr(f"chm-match-{name}.tar.gz", data.getvalue())
            for player in players:
                bundle.writestr(player, "game")

    def receive(self):
        work = Path(tempfile.mkdtemp(dir=self.root))
        release, players = receive.unpack(receive.take(self.box, work), work)
        receive.main(self.box, self.installed, Path(tempfile.mkdtemp(dir=self.root)))
        receive.keep_game(release, self.installed)
        return release, [p.name for p in players]

    def test_release_with_a_new_game(self):
        self.builds = dict(chm="0.1.0-new-mp-probe")
        self.send(self.files("new", **{"games/chm/build-id.txt": "0.1.0-new-mp-probe", "deploy/README.md": "Only this may differ"}))
        release, players = self.receive()
        self.assertEqual((players, (release / "games/chm/build-id.txt").read_text()), ([f"CHM-Match-{BUILD}.zip"], "0.1.0-new-mp-probe"))

    def test_release_goes_on_with_the_installed_game(self):
        files = {name: text for name, text in self.files("new", **{"games/chm/peer.py": "newer"}).items() if "build-id" not in name}
        self.send(files, players=())
        release, _ = self.receive()
        self.assertEqual([(release / "games/chm" / name).read_text() for name in ("build-id.txt", "peer.py", "bnw/build-id.txt")],
                         [BUILD, "newer", PLAIN])
        self.assertEqual((self.installed / "games/chm/peer.py").read_text(), "old")
        for wrong in ({"games.json": '{"chm":"another"}'}, {"games/chm/CvGameCore_Expansion2.dll": "core"}):
            self.send(dict(files, **wrong), players=())
            with self.assertRaises(SystemExit, msg=wrong):
                self.receive()

    def test_refused_releases(self):
        good = self.files("new")
        link, out = tarfile.TarInfo("chm-match-new/server/link"), tarfile.TarInfo("chm-match-new/../outside")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        for case in (dict(files=dict(good, **{"deploy/chm-match": "another script"})), dict(files=dict(good, **{"deploy/more": "x"})),
                     dict(files=good, entries=[link]), dict(files=good, entries=[out]), dict(files=good, name="../new"),
                     dict(files=good, players=("evil.sh",)), dict(files=good, players=("CHM-Match-../a-mp-probe.zip",)),
                     dict(files=dict(good, VERSION="other")), dict(files=good, top="elsewhere")):
            self.send(**case)
            with self.assertRaises((SystemExit, tarfile.TarError, OSError), msg=case):
                self.receive()
        self.assertFalse((self.root / "outside").exists())
        (self.box / "release.zip").unlink()
        (self.box / "release.zip").symlink_to("/etc/passwd")
        with self.assertRaises(OSError):
            self.receive()

    def test_hand_over(self):
        spec = importlib.util.spec_from_file_location("publish", ROOT / "launcher/server/publish.py")
        publish = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(publish)
        asked = []
        publish.confirm_branch = lambda channel, sha: asked.append((channel.branch, sha))
        publish.MATCH, publish.MATCH_LIVE, publish.MATCH_RESULT = self.box, self.installed, self.root / "latest.json"

        class In:
            def __init__(self, data):
                self.buffer = BytesIO(data)

        def run(command, data=b""):
            before, out = sys.stdin, StringIO()
            sys.stdin = In(data)
            os.environ["SSH_ORIGINAL_COMMAND"] = command
            try:
                with redirect_stdout(out):
                    publish.main()
            finally:
                sys.stdin = before
                del os.environ["SSH_ORIGINAL_COMMAND"]
            return out.getvalue()
        run("match " + "a" * 40, b"release")
        self.assertEqual(((self.box / "release.zip").read_bytes(), (self.box / "ready").read_text(), asked),
                         (b"release", "a" * 40, [("main", "a" * 40)]))
        self.assertEqual(json.loads(run("match-state")), dict(release="old", game=None, builds=self.builds, result=None))
        for wrong in ("match " + "a" * 40, "match x", "match", "dev checksum ../../ci/signing.pem", "checksum signing.pem", "publish " + "a" * 40 + " x", "sh"):
            with self.assertRaises(ValueError, msg=wrong):
                run(wrong, b"second")
        self.assertEqual((self.box / "release.zip").read_bytes(), b"release")


if __name__ == "__main__":
    unittest.main()
