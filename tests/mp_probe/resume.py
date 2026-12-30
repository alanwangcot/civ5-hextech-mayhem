"""Disconnect during a CHM draft, restart the worker, then recover an unacknowledged pick."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile

from link import connect, ms
from online import arguments
from peer import Peer
from run import DLL


def restore(link, replica):
    before = replica.send("state")
    update = link.request("resume", revision=before["draft"]["revision"])
    assert len(update["actions"]) == 1
    current = replica.send(update["actions"][0])
    assert current == update["state"]
    return current


def restart(link, expected, count):
    started = ms()
    result = link.request("restart")
    result["elapsed_ms"] = ms() - started
    assert result["pid"] != result["old_pid"] and result["replayed"] == count
    assert result["state"] == expected
    print("Restored", result["pid"], "replayed", count, result["state"]["draft"], flush=True)
    return result


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="draft-", dir=stage))
    print(run, flush=True)
    save = stage / "seed/saves/Probe.Civ5Save"
    baseline = dict(json.loads((stage / "baseline.json").read_text()), net=True)
    report = {"baseline": baseline}

    def seat(i):
        return connect(args.host, args.unit, i)

    def launch(name):
        return Peer(stage.parent, DLL, run / name, save, {"CHM_TEST_MP": "1"})

    with launch("a") as a, launch("b") as b, ExitStack() as live:
        report["clients"] = [a.p.pid, b.p.pid]
        with seat(0) as owner:
            with seat(1) as observer:
                assert owner.request("start", scenario="draft")["baseline"] == baseline
                assert a.send("state") == b.send("state") == baseline
                assert observer.request("resume", revision=baseline["draft"]["revision"])["actions"] == []
            # Seat 1 is offline. Its game stays alive with the original hand.
            d = baseline["draft"]
            reroll = dict(action="reroll", slot=2, round=d["round"], revision=d["revision"])
            ack = owner.request("draft", **reroll)
            pending = a.send(ack["action"])
            assert ack["accepted"] and ack["state"] == pending and b.send("state") == baseline
            assert pending["draft"]["slots"][1][1] and not pending["draft"]["locked"]
            report["checkpoint"] = owner.request("checkpoint")
            report["pending"] = restart(owner, pending, 0)
            duplicate = owner.request("draft", **reroll)
            assert not duplicate["accepted"] and duplicate["state"] == pending
            observer = live.enter_context(seat(1))
            assert restore(observer, b) == pending
            d = pending["draft"]
            pick = dict(action="pick", slot=1, round=d["round"], revision=d["revision"])
            owner.send("draft", **pick)
            accepted = observer.read()
            locked = b.send(accepted["action"])
            assert accepted["accepted"] and locked == accepted["state"]
            assert locked["draft"]["locked"] == d["slots"][0][0]
            assert locked["draft"]["revision"] == d["revision"] + 1
            # The submitting client has not read its acknowledgment or applied the pick.
            assert a.send("state") == pending

        # The other player's channel remains connected through the owner's absence.
        assert observer.request("resume", revision=locked["draft"]["revision"])["state"] == locked
        with seat(0) as owner:
            report["locked"] = restart(owner, locked, 1)
            assert restore(owner, a) == locked
            assert observer.request("resume", revision=locked["draft"]["revision"])["actions"] == []
            retry = owner.request("draft", **pick)
            assert not retry["accepted"] and retry["state"] == locked
            following = owner.request("turn")
            assert a.send("turn") == b.send("turn") == following
            assert following["turn"] == 1
            assert [a.p.pid, b.p.pid] == report["clients"]
            report["next"] = following
            owner.request("end")
    (run / "results.json").write_text(json.dumps(report, indent=2))
    print("PASS two recoveries, both original clients reached turn 1", flush=True)


if __name__ == "__main__":
    main()
