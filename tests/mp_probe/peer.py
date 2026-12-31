# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""One local BNW game core. The caller controls each simulation update."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


QUICK_DUEL = dict(map=dict(script="Assets/Maps/Continents.lua", size="WORLDSIZE_DUEL"),
                   speed="GAMESPEED_QUICK", difficulty="HANDICAP_PRINCE",
                   slots=[dict(slot=0, civ="CIVILIZATION_CARTHAGE"), dict(slot=1, civ="CIVILIZATION_ROME")],
                   minorCivs=["MINOR_CIV_BRATISLAVA", "MINOR_CIV_BOGOTA", "MINOR_CIV_KYZYL", "MINOR_CIV_GENEVA"],
                   seeds=dict(map=1750, sync=11750))


def write_script(run, scenario):
    parts = ["peer"]
    if scenario:
        scripts = {"duel": ["city", "duel", "ruin", "ranged", "selection"], "damage": ["duel", "ranged"],
                   "scale": ["city", "duel", "scale"], "auto_move": ["duel", "auto_move"],
                   "selection-ruin": ["ruin", "selection"], "selection-ranged": ["ranged", "selection"],
                   "selection-march": ["march", "selection"]}
        parts.extend(scripts.get(scenario, [scenario]))
    if os.getenv("CHM_TEST_STATES"):
        parts.append("full_state")
    (run / "peer.lua").write_bytes(b"\n".join(Path(__file__).with_name(p + ".lua").read_bytes() for p in parts))


class Peer:
    def __init__(self, work, dll, run, save=None, env=None, scenario=None, wsl_worker=None, spec=None, *, paired=False):
        work = Path(work).resolve()
        host = work / "host"
        game = work / "game"
        db = work / "Civ5DebugDatabase.db"
        exe = Path((host / "out/latest.txt").read_text().strip()) / "civ5headless.exe"
        self.run = (work / run).resolve()
        self.run.mkdir(parents=True)
        write_script(self.run, scenario)
        if wsl_worker:
            shutil.copyfile((work / save).resolve(strict=True), self.run / "Probe.Civ5Save")
            self._launch(["wsl.exe", "--exec", wsl_worker], None)
            return
        if save:
            # A replacement launcher downloads its checkpoint before starting the host.
            mode = ["loadgame", "--load", (work / save).resolve()]
        else:
            sys.path.insert(0, str(host / "python"))
            from civ5headless.spec import resolve
            if spec is None:
                # The scripted players put their policies off.
                spec = dict(QUICK_DUEL, gameOptions={"GAMEOPTION_POLICY_SAVING": 1})
            path = self.run / "spec.json"
            resolved = resolve(spec, db)
            if paired:
                # The pinned single-player resolver makes every slot but the first a computer.
                for i in range(1, len(spec["slots"])):
                    resolved["slots"][i]["status"] = "taken"
                resolved["gameOptions"]["GAMEOPTION_SIMULTANEOUS_TURNS"] = {"value": 1}
            path.write_text(json.dumps(resolved), encoding="utf-8")
            mode = ["newgame", "--spec", path]
        args = [exe, *mode, "--out", self.run, "--dll", (work / dll).resolve(strict=True),
                "--db", db, "--turns", "1", "--no-mods", "--loc-db", work / "Localization-Merged.db",
                "--game-dir", game, "--profiles", host / "profiles", "--game-log-flags", "0",
                "--no-dumps", "--no-save-final"]
        settings = dict(os.environ, CHM_TEST_PEER="1")
        for name in ("CHM_TEST_LIVE_FRAMES", "CHM_TEST_AUTO_END_TURN", "CHM_PROBE_TURN_PORT", "CHM_LIVE_SEQUENCE",
                     "CHM_TEST_MP", "CHM_TEST_SEAT", "CHM_PROBE_ROLE", "CHM_PROBE_PORT",
                     "CHM_PROBE_GATE_PORT", "CHM_PROBE_STEP_FAULT", "CHM_PROBE_DELAY_MS", "CHM_PROBE_LOG"):
            settings.pop(name, None)
        settings.update({key: str(self.run) for key in ("TEMP", "TMP", "LOCALAPPDATA", "APPDATA", "USERPROFILE")})
        settings.update(env or {})
        self._launch(args, settings)

    def _launch(self, args, settings):
        self.p = subprocess.Popen(args, env=settings, cwd=self.run, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.log = (self.run / "session.txt").open("wb")

    def _request(self, text):
        self.p.stdin.write(text.encode("ascii") + b"\n")
        self.p.stdin.flush()
        for line in self.p.stdout:
            # A dump of the whole state is half a megabyte, and a test asks for dozens.
            self.log.write(line if len(line) < 50000 else line[:2000] + b"...\n")
            self.log.flush()
            if line.startswith(b"PEER "):
                if line.strip() == b"PEER saved":
                    return self.run / "saves/Probe.Civ5Save"
                return json.loads(line[5:])
            if line.startswith(b"ERROR "):
                raise RuntimeError(line.decode(errors="replace").strip())
        raise RuntimeError(f"Peer exited with {self.p.wait()}. See {self.log.name}")

    def send(self, text):
        """A state query advances one update. Movement returns the immediate mission result."""
        result = self._request(text)
        if text == "turn":
            self._request("end")
            for _ in range(2000):
                state = self._request("state")
                if state["active"] and state["turn"] > result["turn"]:
                    return state
            raise RuntimeError(f"Turn {result['turn']} did not finish. See {self.log.name}")
        if text.startswith(("pick ", "reroll ", "draft ")):
            return self._request("state")
        return result

    def human_phase(self, state, turn):
        if state["turn"] != turn:
            return False
        if "regencyReady" in state:
            return state["regencyReady"]
        if all(state["active"]):
            return True
        # Some humans can be inactive while the SDK is processing the turn.
        # Accept that only for players who have been eliminated.
        return any(state["active"]) and state["active"] == self.send("duel view alive")

    def duel_order(self, command, turn, advance):
        result = self.send(command)
        if result is False:
            raise RuntimeError(f"Refused {command}")
        if (not advance and command.startswith(("duel steps ", "duel spaceship ", "duel capture "))
                and result.get("result") and result["turn"] == turn):
            return result["result"]
        if result.get("result") or not self.human_phase(result, turn):
            raise RuntimeError(f"Unexpected human phase at {command}: {result}")
        if not advance:
            return
        automated = False
        for _ in range(2000):
            state = self.send("duel state")
            if state["turn"] > turn + 1:
                raise RuntimeError(f"Skipped turn {turn + 1}")
            # The SDK can declare a winner before it applies city production,
            # treasury and research. Compare only the settled human phase.
            if self.human_phase(state, turn + 1):
                # Automated units move one update after the turn opens. The
                # saved opening and both views must include those moves.
                automated = automated or state.get("automating", False)
                if state.get("result") or not automated or not self.send("duel view units busy"):
                    return state.get("result")
        raise RuntimeError(f"Human phase stalled on turn {turn}")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, value, tb):
        try:
            if self.p.poll() is None:
                tail, _ = self.p.communicate(b"close\n", timeout=20)
                self.log.write(tail)
        finally:
            self.log.close()
        # Each SDK process copies 55 MiB of inputs into this run. A failed
        # test still has its session log, saves and journal after it exits.
        for name in ("Localization-Merged.db", "Civ5DebugDatabase.db"):
            (self.run / "db" / name).unlink(missing_ok=True)
        if exc_type is None and self.p.returncode:
            raise RuntimeError(f"Peer failed with {self.p.returncode}. See {self.log.name}")
