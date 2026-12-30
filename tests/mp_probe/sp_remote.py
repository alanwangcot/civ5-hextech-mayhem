# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Run the one-warrior single-player SDK test against a private Linux worker."""
import json
from pathlib import Path
import tempfile

from link import connect, ms
from online import arguments
from peer import Peer
from sp_roundtrip import CASES, DLL, exercise


class Remote:
    def __init__(self, link):
        self.link = link
        self.decisions = []

    def view(self):
        return self.link.request("sp")

    def decide(self, order):
        start = ms()
        receipt = self.link.request("sp", order=order)
        self.decisions.append(ms() - start)
        return receipt

    def advance(self):
        return self.link.request("sp", advance=True)


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    save = stage / "seed/saves/Probe.Civ5Save"
    root = Path(tempfile.mkdtemp(prefix="remote-", dir=stage))
    print(root, flush=True)
    with connect(args.host, args.unit, 0) as link:
        link.calibrate()
        for case in CASES:
            ref = Remote(link)
            baseline = link.request("start", scenario="sp_roundtrip")
            fault = {"CHM_PROBE_STEP_FAULT": "1"} if case == "receipt" else {}
            with Peer(stage.parent, DLL, root / case, save, env=fault, scenario="sp_roundtrip") as player:
                assert player.send("duel view sp") == baseline
                report = exercise(player, ref, case)
                if fault:
                    assert report["correction"][1] == 59
                report.update(ping_ms=link.rtt, decision_ms=ref.decisions)
                (root / case / "results.json").write_text(json.dumps(report, indent=2) + "\n")
                print(case, report["first"]["phase"], "matched", report["matched"],
                      "decision ms", [round(t, 2) for t in ref.decisions], flush=True)
            assert link.request("end") == {"closed": True}


if __name__ == "__main__":
    main()
