# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Test native MP auto End Turn through the coordinator with a late city mismatch."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile

from fields import clear_archives
from launcher import Launcher, next_pair
from online import arguments


class AutoLauncher(Launcher):
    def _launch(self, args, settings):
        self.config["relay"] = True
        super()._launch(args, settings)


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-auto-turn-", dir=stage))
    print(run, flush=True)
    with ExitStack() as stack:
        clients = [stack.enter_context(AutoLauncher(args, stage, run, i)) for i in range(2)]
        a, b = clients
        initial = a.call("create")
        sequence = initial["sequence"]
        joined = b.call("join", room=initial["room"], sequence=sequence)
        for client in clients:
            assert client.call("pick") == dict(turn=0, sequence=sequence)
            sequence += 1
            assert next_pair(clients) == [dict(turn=0, sequence=sequence)] * 2
        for client in clients:
            clear_archives(client)
        a.call("reset_deltas")
        assert a.call("prepare") == dict(turn=0, sequence=sequence)
        # Read the preparation. No button, completion, or comparison is scripted
        # between this point and both players reaching the next turn.
        expected = dict(turn=1, sequence=sequence+3)
        assert next_pair(clients) == [expected] * 2
        result = []
        for i, (client, first) in enumerate(zip(clients, (initial, joined))):
            controls = client.call("turn_controls")
            assert controls["began"] is None
            assert controls["pending"]["held"] == [1, 0, i, 13] and controls["pending"]["sent"] == 0
            assert controls["sent"]["sent"] == 1 and controls["sent"]["ready"][i]
            assert controls["barrier"]["all"] and controls["barrier"]["sent"] == 1
            verification = client.call("turn_check")
            assert verification == dict(turn=0, sequence=sequence+2, repaired=i == 1)
            reference = json.loads((client.run / "authority.json").read_text())
            assert {key.split("-")[0] for key in reference} == {"unit", "city"}
            for key, data in reference.items():
                assert (client.run / key).read_bytes().hex() == data
            assert client.call("repeat") == expected
            after = client.call("check")
            assert after["client"] == first["client"] and not after["repaired"] and after["sequence"] == sequence+3
            result.append(dict(controls=controls, verification=verification, client=after["client"],
                               sync_bytes={k: len(v) // 2 for k, v in reference.items()}))
        assert a.call("end") == {"closed": True}
        (run / "results.json").write_text(json.dumps(result, indent=2))
        print("PASS native MP auto turn, automatic city repair and first SDK records on both seats")


if __name__ == "__main__":
    main()
