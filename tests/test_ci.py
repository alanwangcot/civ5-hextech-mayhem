# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The workflow's scripts against the server's real receiver in a private folder. Needs openssl, no network and no server."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import ci_inputs
import ci_match
import ci_release
import ci_sources

BUILDS = dict(chm="0.1.0-aaaaaaaaaaaa-mp-probe", bnw="0.1.0-aaaaaaaaaaaa-bnw-mp-probe")
# The receiver as sshd starts it, with its folders moved and without asking GitHub.
SERVER = """
import os, sys
from pathlib import Path
sys.path.insert(0, {source!r})
import publish as p
root = Path({root!r})
for name in ("ROOT", "CI", "MATCH", "MATCH_RESULT", "MATCH_LIVE"):
    setattr(p, name, root / {{"ROOT": ".", "CI": "ci", "MATCH": "ci/match", "MATCH_RESULT": "ci/match-result/latest.json", "MATCH_LIVE": "live"}}[name])
for channel in p.CHANNELS.values():
    for name in ("releases", "updates", "history"):
        setattr(channel, name, root / getattr(channel, name).relative_to("/srv/chm"))
p.confirm_branch = lambda channel, sha: None
with (root / "log").open("a") as log: log.write(" ".join(sys.argv[1:]) + "\\n")
os.environ["SSH_ORIGINAL_COMMAND"] = " ".join(sys.argv[1:])
p.main()
"""


@unittest.skipUnless(shutil.which("openssl"), "openssl signs and encrypts")
class Workflow(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root, self.work = Path(temp.name) / "server", Path(temp.name) / "work"
        self.work.mkdir()
        for name in ("ci/match", "ci/match-result", "ci/stage", "live", "release-history", "release-history-dev",
                     *(f"public/{c}/{f}" for c in ("chm", "chm-dev") for f in ("releases", "updates/v1"))):
            (self.root / name).mkdir(parents=True)
        subprocess.run(["openssl", "genrsa", "-out", self.root / "ci/signing.pem", "2048"], check=True, capture_output=True)
        with ZipFile(self.root / "ci/inputs.zip", "w") as inputs:
            inputs.writestr("sdk/secret.txt", "licensed " * 2000)
        script = self.root / "server.py"
        script.write_text(SERVER.format(source=str(ROOT / "launcher/server"), root=str(self.root)))
        self.ssh = [sys.executable, "-B", str(script)]
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.work)
        os.environ["CHM_DEPLOY_KEY"] = "a private key"
        self.addCleanup(os.environ.pop, "CHM_DEPLOY_KEY", None)

    def asked(self):
        return (self.root / "log").read_text().split("\n")[:-1]

    def quiet(self, work, *args):
        with redirect_stdout(StringIO()) as out:
            work(*args)
        return out.getvalue()

    def test_inputs_come_from_the_encrypted_copy(self):
        for number, folder in enumerate(("first", "second", "third")):
            scratch = self.work / f"scratch{number}"
            scratch.mkdir()
            if folder == "third":  # Another run's leftovers, or a damaged file
                (self.work / ci_inputs.CACHED).write_bytes(b"Salted__ nonsense")
            self.quiet(ci_inputs.fetch, self.ssh, self.work / folder, scratch)
            self.assertTrue((self.work / folder / "sdk/secret.txt").read_text().startswith("licensed"))
        self.assertEqual(self.asked(), ["inputs-checksum", "inputs", "inputs-checksum", "inputs-checksum", "inputs"])
        self.assertNotIn(b"licensed", (self.work / ci_inputs.CACHED).read_bytes())

    def live(self, game):
        (self.root / "live/VERSION").write_text("old")
        (self.root / "live/GAME").write_text(game)
        (self.root / "live/games.json").write_text(json.dumps(BUILDS))

    def test_website_only_release(self):
        inputs = self.work / "inputs"
        (inputs / "match/art").mkdir(parents=True)
        (inputs / "match/art/hextech.ico").write_bytes(b"icon")
        self.live(ci_sources.key(True, "inputs"))
        state = json.loads(subprocess.check_output([*self.ssh, "match-state"]))
        sha = subprocess.check_output(["git", "-C", ROOT, "rev-parse", "HEAD"], text=True).strip()
        said = self.quiet(ci_match.make, inputs, state, sha, self.work, "inputs")
        self.assertIn("Players download nothing", said)
        with ZipFile(self.work / "release.zip") as bundle:
            release, = bundle.namelist()
        self.assertRegex(release, r"\Achm-match-[\w-]+\.tar\.gz\Z")
        sent = []

        def answer(state):
            (self.root / "ci/match-result/latest.json").write_text(json.dumps(dict(sha=sha, state=state, text="It says " + state)))
        real, ci_match.sleep = ci_match.sleep, lambda _: (sent.append(1), answer("installing" if len(sent) < 3 else self.outcome))
        self.addCleanup(setattr, ci_match, "sleep", real)
        self.outcome = "installed"
        self.assertIn("It says installed", self.quiet(ci_match.hand_over, self.ssh, self.work / "release.zip", sha))
        self.assertEqual((self.root / "ci/match/release.zip").read_bytes(), (self.work / "release.zip").read_bytes())
        (self.root / "ci/match/ready").unlink()
        self.outcome = "failed"
        with self.assertRaisesRegex(SystemExit, "It says failed"):
            self.quiet(ci_match.hand_over, self.ssh, self.work / "release.zip", sha)

    def test_beta_requires_a_matching_completed_game_release(self):
        sha, source = "a" * 40, "b" * 20
        result = self.root / "ci/match-result/latest.json"
        self.live(source)

        def installed():
            return ci_release.installed_beta(self.ssh, source, "1.0.25", sha, wait=0)

        with self.assertRaisesRegex(SystemExit, "Expected Beta 1.0.25"):
            installed()
        build = "1.0.25-aaaaaaaaaaaa-mp-probe"
        (self.root / "live/games.json").write_text(json.dumps(dict(chm=build)))
        result.write_text(json.dumps(dict(sha=sha, state="installing")))
        with self.assertRaisesRegex(SystemExit, "not live"):
            installed()
        result.write_text(json.dumps(dict(sha=sha, state="installed")))
        self.assertEqual(installed(), build)
        self.live("c" * 20)
        with self.assertRaisesRegex(SystemExit, "not live"):
            installed()
        result.write_text(json.dumps(dict(sha=sha, state="failed", text="Rolled back")))
        with self.assertRaisesRegex(SystemExit, "Rolled back"):
            installed()

    def test_only_what_changed_is_published(self):
        """The mod's own build is a stand-in here. Everything around it is real."""
        built = []

        def tool(command, **more):
            command = [str(part) for part in command]
            if command[0] == sys.executable and command[1] == "-B":
                return real(command, **more)
            if command[0] == "pwsh" and "fetch-beta" in command:
                build = command[command.index("-BuildId") + 1]
                self.assertEqual(build, self.number + "-bbbbbbbbbbbb-mp-probe")
                with ZipFile(command[command.index("-Archive") + 1], "w") as package:
                    package.writestr("common/build-id.txt", build)
                    for name in ("CvGameCore_Expansion2.dll", "CHM_Encyclopedia.json", "CHM_EncyclopediaIcons.png"):
                        package.writestr("common/" + name, json.dumps(dict(buildId=build)) if name.endswith(".json") else "x" * 1000)
                    package.writestr("common/CHM_PatchNotes.json", json.dumps(dict(entries=[dict(id="1.0.0", version="Beta 1.0.0")])))
                    package.writestr("common/CHM_Gameplay.sql", build)
                    package.writestr("stock/UI/test.lua", "Stock")
                    package.writestr("eui/UI/test.lua", "EUI")
                built.append("fetch-beta")
                return subprocess.CompletedProcess(command, 0)
            if command[0] == "pwsh":
                Path("dist").mkdir(exist_ok=True)
                Path(f"dist/文明海斗启动器-{self.launcher}.exe").write_bytes(b"launcher " + self.launcher.encode())
            built.append(command[1].split("/")[-1] if command[0] != "pwsh" else "launcher")
            if command[0] == "openssl" or command[0] == "ssh":
                return real(command, **more)
            return subprocess.CompletedProcess(command, 0)
        real, ci_release.subprocess = subprocess.run, type("Tools", (), dict(run=staticmethod(tool), check_output=subprocess.check_output))
        self.addCleanup(setattr, ci_release, "subprocess", subprocess)

        class Live:
            def __init__(self, request, timeout):
                url = request if isinstance(request, str) else request.full_url
                from urllib.parse import unquote
                self.path = test.root / "public" / unquote(url.split("test", 1)[1]).lstrip("/")
                self.headers = {"Content-Length": str(self.path.stat().st_size)}

            def __enter__(self):
                return self.path.open("rb") if self.path.suffix == ".json" else self

            def __exit__(self, *_):
                return False
        test, before = self, ci_release.urlopen
        ci_release.urlopen = Live
        self.addCleanup(setattr, ci_release, "urlopen", before)
        self.addCleanup(setattr, ci_sources, "key", ci_sources.key)
        os.environ["CHM_SITE"] = "http://test/"
        self.addCleanup(os.environ.pop, "CHM_SITE")

        def push(number, source, launcher):
            self.number, self.launcher = number, launcher
            ci_sources.key = lambda *_: source * 20
            self.live(source * 20)
            (self.root / "live/games.json").write_text(json.dumps(dict(chm=number + "-bbbbbbbbbbbb-mp-probe")))
            for name in ("launcher", "sounds/Interface", "dist"):
                shutil.rmtree(name, ignore_errors=True)
                Path(name).mkdir(parents=True)
            Path("launcher/Brand.cs").write_text(f'const string Name = "文明海斗启动器"; const string Edition = "x"; const string Version = "{launcher}";', encoding="utf-8")
            os.environ["CHM_DEPLOY_KEY"] = "a private key"
            built.clear()
            (self.root / "log").write_text("")
            paths = Path(mkdtemp(dir=self.work))
            self.quiet(ci_release.build_release, self.ssh, paths, number, False, "b" * 40, "http://test")
            state = json.loads(subprocess.check_output([*self.ssh, "state"]))
            self.assertNotIn("build.py", built)
            return state["buildId"], state["version"], [c for c in self.asked() if c in ("inputs", "previous")], "fetch-beta" in built, "launcher" in built
        self.assertEqual(push("1.0.0", "a", "2.0.0"), ("1.0.0", "2.0.0", ["inputs"], True, True))
        latest = self.root / "public/chm/updates/v1/latest.json"
        self.assertEqual(json.loads(latest.read_text())["label"], "Beta 1.0.0")
        with ZipFile(self.root / "public/chm/releases/HextechMayhem-1.0.0.zip") as archive:
            read = lambda name: archive.read("HextechMayhem/" + name)
            self.assertEqual(read("UI/test.lua"), b"Stock")
            self.assertEqual(read("CHM_Gameplay.sql"), b"1.0.0-bbbbbbbbbbbb-mp-probe")
            self.assertEqual(json.loads(read("CHM_Encyclopedia.json"))["buildId"], "1.0.0")
        self.assertEqual(push("1.0.18", "a", "2.0.0"), ("1.0.0", "2.0.0", [], False, False))
        self.assertEqual(push("1.0.18", "a", "2.0.1"), ("1.0.0", "2.0.1", [], False, True))
        self.assertEqual(push("1.0.18", "b", "2.0.2"), ("1.0.18", "2.0.2", [], True, True))
        self.assertNotIn("label", json.loads(latest.read_text()))  # Its notes don't name it
        shutil.rmtree(ci_release.PREVIOUS)  # GitHub forgot its copy
        self.assertEqual(push("1.0.19", "c", "2.0.3"), ("1.0.19", "2.0.3", ["previous"], True, True))
        self.assertEqual(push("1.0.19", "c", "2.0.3"), ("1.0.19", "2.0.3", [], False, False))
        with self.assertRaisesRegex(SystemExit, "Add the next version to the patch notes"):
            push("1.0.19", "d", "2.0.3")
        for older in ("1.0.9", "0.1.0-alpha99"):
            with self.assertRaises(subprocess.CalledProcessError):
                push(older, "d", "2.0.3")
        self.assertEqual(push("1.1.0", "d", "2.0.3"), ("1.1.0", "2.0.3", [], True, False))

    def test_a_download_waits_for_the_match_installer(self):
        bundle, manifest = self.work / "bundle.zip", self.root / "public/chm/updates/v1/launcher.json"
        result = self.root / "ci/match-result/latest.json"
        with ZipFile(bundle, "w") as out:
            out.writestr("文明海斗启动器-2.0.0.exe", b"launcher")
        result.write_text(json.dumps(dict(state="installing")))
        with bundle.open("rb") as data:
            publisher = subprocess.Popen([*self.ssh, "publish", "b" * 40], stdin=data, stdout=subprocess.DEVNULL)
        with self.assertRaises(subprocess.TimeoutExpired):
            publisher.wait(3)
        self.assertFalse(manifest.exists())
        result.write_text(json.dumps(dict(state="installed")))
        self.assertEqual(publisher.wait(20), 0)
        self.assertTrue(manifest.exists())

    def test_the_patch_notes_number_the_next_beta(self):
        notes = json.loads((ROOT / "launcher/assets/PatchNotes.json").read_text(encoding="utf-8"))
        self.assertEqual("Beta " + ci_release.beta(notes), notes["release"][0]["version"])
        for wrong in (dict(id="1.0.18", version="Beta 1.0.19"), dict(id="0.1.0-alpha83", version="Beta 1.0.18")):
            with self.assertRaisesRegex(SystemExit, "Expected the same number"):
                ci_release.beta(dict(release=[wrong]))

    def test_keys(self):
        files = [("ui/CHMDraft.lua", "1"), ("tests/mp_probe/TurnGate.cpp", "1"), ("server/web/site_server.py", "1"), ("README.md", "1"),
                 ("tests/mp_probe/peer.py", "1"), ("launcher/Launcher.cs", "1"), ("tools/ci_match.py", "1")]

        def keys(changed=None):
            now = [(path, "2" if path == changed else blob) for path, blob in files]
            return ci_sources.key(False, files=now), ci_sources.key(True, files=now)
        mod, match = keys()
        for path, wanted in (("ui/CHMDraft.lua", (True, True)), ("tests/mp_probe/TurnGate.cpp", (False, True)), ("server/web/site_server.py", (False, False)),
                             ("README.md", (False, False)), ("tests/mp_probe/peer.py", (False, False)), ("launcher/Launcher.cs", (False, False)),
                             ("tools/ci_match.py", (False, False))):
            now = keys(path)
            self.assertEqual((now[0] != mod, now[1] != match), wanted, path)


if __name__ == "__main__":
    unittest.main()
