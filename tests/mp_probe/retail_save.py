# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise a local copy of a two-human sequential network save between turns."""
import argparse
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import tempfile

from fields import archives, clear_archives
from peer import Peer
from run import DLL


# The normal duel fixture prepares both players at once. A sequential game must
# issue orders only for the active human, without changing existing city queues.
SEQUENTIAL = """
local original = DuelRequest
function DuelRequest(text, state)
    if text == "duel view flags" then
        return string.format('{"network":%s,"simultaneous":%s,"dynamic":%s,"policySaving":%s,"quickCombat":%s,"quickMovement":%s}',
            tostring(PreGame.IsMultiplayerGame()), tostring(Game.IsOption("GAMEOPTION_SIMULTANEOUS_TURNS")),
            tostring(Game.IsOption("GAMEOPTION_DYNAMIC_TURNS")), tostring(Game.IsOption("GAMEOPTION_POLICY_SAVING")),
            tostring(Game.IsOption("GAMEOPTION_QUICK_COMBAT")), tostring(Game.IsOption("GAMEOPTION_QUICK_MOVEMENT")))
    end
    local seat = tonumber(text:match("^duel skip ([01])$"))
    if seat then
        local p, count = Players[seat], 0
        assert(p:IsHuman() and p:IsTurnActive())
        for u in p:Units() do
            if u:IsReadyToMove() then
                ProbeMission(u:GetID(), GameInfoTypes.MISSION_SKIP, -1, -1, seat)
                count = count + 1
            end
        end
        return tostring(count)
    end
    return original(text, state)
end
"""


class PrivatePeer(Peer):
    def _launch(self, args, settings):
        # Keep the loaded game options instead of the synthetic duel overrides.
        script = self.run / "peer.lua"
        lines = script.read_text(encoding="utf-8").splitlines()
        source = "\n".join(line for line in lines if not line.startswith("Game.SetOption("))
        script.write_text(source + "\n" + SEQUENTIAL, encoding="utf-8")
        super()._launch([*args, "--no-game-logging"], settings)
        # The protocol includes private game state. Never record it in session.txt.
        self.log.close()
        self.log = open(os.devnull, "wb")


@contextmanager
def match(args, folder, save):
    with ExitStack() as stack:
        cores = [stack.enter_context(PrivatePeer(args.work, args.dll, folder / role, save,
                                                {"CHM_TEST_MP": "1", "CHM_TEST_SEAT": role}, "duel"))
                 for role in ("server", "0", "1")]
        assert len({core.p.pid for core in cores}) == 3
        yield cores
    for core in cores:
        report = json.loads((core.run / "newgame-report.json").read_text(encoding="utf-8"))
        assert report["status"] == "passed" and not report["newgame"]["lua_errors"]


def send(cores, command):
    results = [core.send(command) for core in cores]
    assert results[0] == results[1] == results[2], "Core responses differ"
    return results[0]


def views(cores):
    pair = []
    for seat, client in enumerate(cores[1:]):
        command = f"duel view {seat}"
        view = cores[0].send(command)
        assert client.send(command) == view, "Client view differs from its authority"
        assert view["seat"] == seat and view["player"]["net"]
        pair.append(view)
    assert pair[0]["seed"] == pair[1]["seed"] and pair[0]["picks"] == pair[1]["picks"]
    return pair


def activate(cores, turn, seat):
    expected = dict(turn=turn, active=[seat == 0, seat == 1])
    for _ in range(2000):
        phase = send(cores, "duel state")
        assert phase["turn"] <= turn, "Skipped a human turn"
        if phase == expected:
            # The active flag rises one frame before unit movement refreshes.
            assert send(cores, "duel state") == expected
            return views(cores)
    raise RuntimeError(f"Human turn {turn} did not activate")


def play(cores, turn):
    for core in cores:
        clear_archives(core)
    phases = []
    skips = 0
    for seat in (0, 1):
        hand = views(cores)[seat]["player"]["draft"]
        if hand and not hand["locked"]:
            send(cores, f"duel draft {seat} pick {hand['round']} 1 {hand['revision']}")
        skips += send(cores, f"duel skip {seat}")
        assert send(cores, f"duel complete {seat}") == dict(turn=turn, active=[seat == 0, seat == 1])
        phases.append(activate(cores, turn + seat, 1 - seat))
    samples = []
    for seat, client in enumerate(cores[1:]):
        data = archives(cores[0], seat, turn, server=True)
        assert archives(client, seat, turn) == data, "SDK archive mismatch"
        samples.append(data)
    return phases, samples, skips


def exercise(args, folder):
    with match(args, folder / "initial", args.save) as cores:
        options = send(cores, "duel view flags")
        assert options["network"] and not options["simultaneous"] and not options["dynamic"]
        opening = views(cores)
        assert not any(v["player"]["active"] for v in opening), "Expected a save between human turns"
        start = opening[0]["player"]["turn"]
        # Finish the pending AI update. This host's two network acknowledgments
        # are external to the save, and both human turns have already ended.
        pending = dict(turn=start, active=[False, False])
        assert send(cores, "duel state") == pending
        for seat in (0, 1):
            assert send(cores, f"duel complete {seat}") == pending
        activate(cores, start + 1, 0)
        first = [play(cores, turn) for turn in range(start + 1, start + 4)]
        checkpoint = start + 4
        before_save = views(cores)
        save = cores[0].send("save")
        for client in cores[1:]:
            client.send("duel state")  # save also advances one frame on the host
        assert views(cores) == before_save
        remaining = [play(cores, turn) for turn in range(checkpoint, checkpoint + 7)]
        assert send(cores, "duel view flags") == options

    with match(args, folder / "reload", save) as cores:
        assert send(cores, "duel view flags") == options
        assert views(cores) == before_save, "Reloaded checkpoint differs"
        for turn, recorded in enumerate(remaining, checkpoint):
            assert play(cores, turn) == recorded, f"Replay differs at turn {turn}"

    turns = first + remaining
    names = [name for _, samples, _ in turns for seat in samples for name in seat]
    units = sum(name.startswith("unit-") for name in names)
    cities = sum(name.startswith("city-") for name in names)
    assert units and cities
    return dict(start=start, end=start + 1 + len(turns), checkpoint=checkpoint, replayed=len(remaining),
                skips=sum(n for _, _, n in turns), unit_archives=units, city_archives=cities, options=options)


def main():
    if not __debug__:
        raise SystemExit("Run without -O so the test checks execute.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", required=True, type=Path, help="Private headless host directory")
    parser.add_argument("--save", required=True, type=Path, help="Local copy of a network autosave")
    parser.add_argument("--dll", type=Path, default=DLL, help="Test-only CHM gameplay DLL")
    args = parser.parse_args()
    args.save = args.save.resolve(strict=True)
    args.dll = args.dll.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="retail-", dir=args.work.resolve()) as folder:
        summary = exercise(args, Path(folder))
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
