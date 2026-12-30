# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Drive one private single-player selection against a second warm SDK game."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import socket
import tempfile
import time

from peer import Peer
from sp_controller import retry_receipt, wire

CASES = ("approve", "lost", "replay", "receipt")
DLL = Path(__file__).resolve().parents[2] / "build/sp-smoke/CvGameCore_Expansion2.dll"


def create_seed(work, run, dll=DLL):
    with Peer(work, dll, Path(run).resolve(), scenario="sp_roundtrip") as game:
        start = game.send("state")
        assert not start["net"] and start["build"].endswith("-sp-smoke")
        assert game.send("pick 2")["draft"]["locked"]
        view = game.send("duel view sp")
        assert not view["human1"] and view["turn"] == 0 and view["position"] == [7, 7, 120]
        return game.send("save")


def _channel():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    s.settimeout(2)
    return s


def _select(game, channel, unit, x, y, track=False):
    kind = "track" if track else "select"
    gate = game.send(f"sp {kind} {channel.getsockname()[1]} {unit} {x} {y}")
    assert gate["native"] == gate["sends"] == 0 and gate["actor"] == unit, gate
    if gate["phase"] == "rejected":
        return None, None
    assert gate["phase"] == ("pending" if track else "held"), gate
    data, source = channel.recvfrom(128)
    order = list(wire.unpack(data))
    assert order[0] == gate["seq"] and order[2:] == [0, unit, 0, x, y, 0, 0], order
    return order, source


class Referee:
    """The peer can be a local Peer or WineGame running beside this socket."""
    def __init__(self, game):
        self.game = game
        self.channel = _channel()
        self.last = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.channel.close()

    def view(self):
        return self.game.send("duel view sp")

    def decide(self, order):
        seq, turn, owner, unit, mission, x, y, flags, shift = order
        if self.last and order == self.last["order"]:
            return self.last
        before = self.view()
        if (before["net"] or before["human1"] or turn != before["turn"] or
                seq != (self.last["order"][0] + 1 if self.last else 1) or
                (owner, unit, mission, flags, shift) != (0, 16385, 0, 0, 0)):
            raise ValueError("Expected the next selected warrior step in the single-player fixture")
        # Ask this SDK first. An already-occupied destination fails the real selection guard.
        held, endpoint = _select(self.game, self.channel, unit, x, y)
        step = []
        if held:
            assert held == order, (held, order)
            self.channel.sendto(wire.pack(*held), endpoint)
            gate = self.game.send("sp poll")
            assert gate["phase"] == "released" and gate["sends"] == gate["native"] == 0, gate
            after = self.view()
            assert after["position"][:2] == [x, y] and after["position"][2] < before["position"][2]
            step = order[2:7] + after["position"]
        else:
            after = self.view()
            assert after == before
        self.last = dict(order=order, step=step, origin=before["position"], view=after)
        return self.last

    def advance(self):
        self.game.send("turn")
        return self.view()


def exercise(player, ref, case):
    """Use fresh copies of one seed per case. The lost control deliberately ends apart."""
    assert case in CASES
    initial = player.send("duel view sp")
    assert initial == ref.view() and initial["position"] == [7, 7, 120], initial
    with _channel() as channel, ThreadPoolExecutor(max_workers=1) as worker:
        def play(drop):
            track = case == "receipt"
            order, endpoint = _select(player, channel, 16385, 7, 6, track)
            start = time.perf_counter()
            if track:
                pending = worker.submit(retry_receipt, channel, endpoint, order, ref.decide)
            else:
                pending = worker.submit(ref.decide, order)
            phases = []
            sent, frames = False, 0
            while True:
                elapsed = time.perf_counter() - start
                if not track and not sent and pending.done() and elapsed >= .2:
                    receipt = pending.result()
                    assert receipt["order"] == order
                    if not drop:
                        answer = order if receipt["step"] else order[:2] + [-1, 0, 0, 0, 0, 0, 0]
                        channel.sendto(wire.pack(*answer), endpoint)
                        channel.sendto(wire.pack(*answer), endpoint)
                    sent = True
                gate = player.send("sp poll")
                frames += 1
                if not phases or phases[-1] != gate["phase"]:
                    phases.append(gate["phase"])
                if gate["phase"] not in ("held", "pending", "unknown"):
                    break
                if track and pending.done():
                    pending.result()  # Surface controller errors while the gate would keep waiting.
                assert elapsed < 6 and player.send("duel view sp") == initial
                time.sleep(1 / 60)
            receipt = pending.result()
            if track:
                assert phases == ["pending", "unknown", "confirmed"], phases
            else:
                assert sent
            assert gate["sends"] == gate["native"] == 0, (elapsed, gate)
            return dict(receipt=receipt, phase=gate["phase"], phases=phases, frames=frames,
                        view=player.send("duel view sp"), timing=player.send("duel view timing"))

        first = play(case != "approve")
        receipt = first["receipt"]
        audit = dict(case=case, initial=initial, first=first)
        assert receipt["step"] == [0, 16385, 0, 7, 6, 7, 6, 60], receipt
        if case in ("approve", "receipt"):
            assert first["phase"] == ("confirmed" if case == "receipt" else "released")
            assert first["view"] == receipt["view"]
            if case == "receipt":
                audit["correction"] = player.send("duel view correction")
                seq, observed, expected, after, owner = audit["correction"]
                assert (seq, expected, after, owner) == (receipt["order"][0], 60, 60, 0)
        else:
            assert first["phase"] == "expired" and first["view"] == initial
            if case == "lost":
                retry = play(False)
                assert retry["phase"] == "denied" and retry["receipt"]["step"] == []
                assert retry["view"] == initial and retry["receipt"]["view"] == receipt["view"] != initial
                return dict(audit, retry=retry, matched=False)
            # Request the original receipt, never a second selection. Replay the
            # recorded endpoint through the same native journal API as the duel.
            copy = ref.decide(receipt["order"])
            assert copy == receipt
            fields = copy["order"][:2] + copy["step"] + copy["origin"]
            replay = player.send("sp receipt " + " ".join(map(str, fields)))
            assert replay["native"] == replay["sends"] == 0
            audit["replayed"] = fields
        current = player.send("duel view sp")
        assert current == ref.view() == receipt["view"]
        player.send("turn")
        following = player.send("duel view sp")
        assert following == ref.advance() and following["turn"] == 1
        return dict(audit, matched=True, current=current, following=following)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    root = Path(tempfile.mkdtemp(prefix="roundtrip-", dir=args.work.resolve()))
    print(root, flush=True)
    save = create_seed(args.work, root / "seed")
    for case in CASES:
        fault = {"CHM_PROBE_STEP_FAULT": "1"} if case == "receipt" else {}
        with Peer(args.work, DLL, root / case / "player", save, env=fault, scenario="sp_roundtrip") as player, \
             Peer(args.work, DLL, root / case / "authority", save, scenario="sp_roundtrip") as other, \
             Referee(other) as ref:
            report = exercise(player, ref, case)
            if fault:
                assert report["correction"][1] == 59
            (root / case / "results.json").write_text(json.dumps(report, indent=2) + "\n")
            print(case, report["first"]["phase"], "matched", report["matched"], flush=True)
