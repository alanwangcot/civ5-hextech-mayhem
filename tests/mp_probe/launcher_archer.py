# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Compare a winning archer's real SDK messages before and after a one-point HP repair."""
from functools import partial
import json
from pathlib import Path
import tempfile

from fields import archives, visible_archer
from launcher_encounter import play
from online import arguments
from windows import PROFILES


def inspect_observer(observer, owner, unit, sequence, packet):
    before = observer.call("check")
    assert before["sequence"] == sequence and not before["repaired"]
    target = visible_archer(before["view"])
    # On this opening seat 0 still has sight from the nearby starting units.
    # Seat 1 loses sight as soon as the archer dies.
    assert (target is not None) == (owner == 1)
    assert observer.call("opponent_fault") == bool(target)
    if target:
        assert target["owner"] == owner and target["id"] == unit and target["hp"] == 1
        (observer.run / "incoming.bin").write_bytes(bytes.fromhex(packet))
        sample = observer.call("receive_unit", owner=owner, unit=unit)
        assert sample == dict(bytes=44, mismatches=0)
    after = observer.call("check")
    assert after["repaired"] == bool(target) and after["view"] == before["view"]
    assert after["client"] == before["client"] and after["sequence"] == sequence
    assert not archives(observer, 1-owner, f"observed-{sequence}")
    return dict(visible=bool(target), repaired=after["repaired"], received=sample if target else None)


def inspect(clients, sequence, owner, unit, early):
    actor, observer = clients[owner], clients[1-owner]
    view = actor.call("check")
    assert not view["repaired"] and view["sequence"] == sequence
    player = view["view"]["player"]
    archer = next(u for u in player["units"] if u["id"] == unit)
    assert archer["hp"] == 1 and archer["xp"] == 2
    name = f"unit-{owner}-{unit}.bin"
    reference = actor.call("audit")
    assert list(reference) == [name]
    watched = inspect_observer(observer, owner, unit, sequence, reference[name])

    def receive(client, packet):
        # The test harness delivers the original SDK bytes to a private
        # replica. This read never advances the game or modifies the archive.
        (client.run / "incoming.bin").write_bytes(bytes.fromhex(packet))
        return client.call("receive_unit", owner=owner, unit=unit)

    def capture(label, mismatches):
        outgoing = archives(actor, owner, label)
        assert list(outgoing) == [name]
        packet = outgoing[name]
        authority = actor.call("verify_unit", unit=unit, packet=packet)
        other = receive(observer, packet)
        assert authority == other == dict(bytes=len(packet)//2, mismatches=mismatches)
        return authority

    drift = actor.call("archer_fault")
    assert drift == dict(player, units=[dict(u, hp=2) if u == archer else u for u in player["units"]])
    # The undamaged winner had no health delta on the referee. That packet
    # alone cannot detect a client that acquired one extra HP.
    reverse = receive(actor, reference[name])
    assert reverse == dict(bytes=44, mismatches=0)
    premature = capture(f"early-{sequence}", 1) if early else None
    fixed = actor.call("check")
    assert fixed["repaired"] and fixed["view"] == view["view"]
    assert fixed["sequence"] == sequence and fixed["client"] == view["client"]
    result = capture(sequence, 0)
    assert result["bytes"] == (12 if early else 52)
    assert not archives(actor, owner, f"after-{sequence}")
    return dict(reference=reverse, early=premature, corrected=result, observer=watched,
                sync_bytes={name: result["bytes"]})


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-archer-", dir=stage))
    print(run, flush=True)
    cases = []
    for early in (False, True):
        for profile in PROFILES[2:]:
            i = len(cases)
            case = play(args, stage, run / str(i), "ranged", profile, i, None, False,
                        archer_check=partial(inspect, early=early))
            cases.append(case)
            (run / "results.json").write_text(json.dumps(cases, indent=2))
            print("Winner", case["outcome"]["winner"], "early", early, case["health"], flush=True)


if __name__ == "__main__":
    main()
