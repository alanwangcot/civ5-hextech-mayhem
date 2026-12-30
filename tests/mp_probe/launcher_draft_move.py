# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""A player who picked first moves while the other player chooses a card."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile

from fields import archives, clear_archives
from launcher import Launcher, check_dispatch, next_pair
from online import arguments
from windows import midpoint


def play(args, stage, folder, actor, first, reconnect=False, reroll=False):
    with ExitStack() as stack:
        clients = [stack.enter_context(Launcher(args, stage, folder, seat)) for seat in (0, 1)]
        a, b = clients
        created = a.call("create")
        sequence = created["sequence"]
        joined = b.call("join", room=created["room"], sequence=sequence)
        ids = [created["client"], joined["client"]]
        assert ids[0] != ids[1] and joined["room"] == created["room"]
        mover, picker = clients[actor], clients[1-actor]

        def check(turn=0):
            reports = [c.call("check") for c in clients]
            for i, report in enumerate(reports):
                assert report["client"] == ids[i] and report["view"]["seat"] == i
                assert report["sequence"] == sequence and not report["repaired"]
                assert report["view"]["player"]["turn"] == turn
            return [r["view"] for r in reports]

        def receive(turn=0):
            nonlocal sequence
            sequence += 1
            assert next_pair(clients) == [dict(turn=turn, sequence=sequence)] * 2

        mover.call("pick")
        receive()
        before = check()
        assert before[actor]["player"]["draft"]["locked"]
        hand = before[1-actor]["player"]["draft"]
        # The probe picks slot 2 - seat. In Python the picker uses index actor.
        assert not hand["locked"]
        choice = mover.call("choices")[0]
        for c in clients:
            clear_archives(c)
        a.call("reset_deltas")
        nonce = sequence + 1
        action = "reroll" if reroll else "pick"
        if first == "draft":
            # The moving client has not yet read the other player's card receipt.
            picker.call(action)
            assert picker.call("next") == dict(turn=0, sequence=nonce)

        target = [choice["toX"], choice["toY"]]
        held = mover.call("select", unit=choice["unit"], target=target, sequence=nonce)
        assert held["view"] == before[actor] and not held["held"]["sent"]
        recovery = None
        if first == "move":
            picker.call(action)
            if reconnect:
                picker.call("disconnect")
                recovery = picker.call("next")
                for _ in range(2):
                    sequence += 1
                    assert mover.call("next") == dict(turn=0, sequence=sequence)
            else:
                receive()
                receive()
        else:
            sequence = nonce
            if reconnect:
                mover.call("disconnect")
                recovery = mover.call("next")
                sequence += 1
                assert picker.call("next") == dict(turn=0, sequence=sequence)
            else:
                assert mover.call("next") == dict(turn=0, sequence=sequence)
                receive()
        if reconnect:
            assert recovery["restored"]["replayed"] == 2 and not recovery["retried"]
            assert recovery["restored"]["room"] == created["room"] and recovery["restored"]["sequence"] == sequence
        decisions = [c.call("movement") for c in clients]
        assert decisions[actor]["gate_sequence"] == nonce
        for i, decision in enumerate(decisions):
            assert decision["sequence"] == nonce + int(first == "draft")
            assert int(decision["command"].split()[2]) == midpoint(held["stamp"])
            check_dispatch(decision, held if i == actor else None)

        after = check()
        changed = None
        if reroll:
            assert after[actor]["player"]["draft"] == before[actor]["player"]["draft"]
            assert all(v["seed"] == before[actor]["seed"] for v in after)
            updated = after[1-actor]["player"]["draft"]
            assert updated["revision"] == hand["revision"] + 1 and not updated["locked"]
            assert not hand["slots"][actor][1] and updated["slots"][actor][1]
            assert updated["slots"][actor][0] != hand["slots"][actor][0]
            assert all(slot == hand["slots"][i] for i, slot in enumerate(updated["slots"]) if i != actor)
            changed = dict(before=hand, after=updated, seed=after[actor]["seed"])
            hand = updated
            picker.call("pick")
            receive()
            after = check()
        assert after[0]["picks"] == after[1]["picks"] and len(after[0]["picks"]) == 2
        assert after[1-actor]["player"]["draft"]["locked"] == hand["slots"][actor][0]
        unit = next(u for u in after[actor]["player"]["units"] if u["id"] == choice["unit"])
        assert [unit["x"], unit["y"]] == target
        for i, c in enumerate(clients):
            packet = archives(c, i, sequence)
            assert packet == c.call("audit")
            if i == actor:
                size = len(packet[f"unit-{actor}-{unit['id']}.bin"]) // 2
                assert size
        for c, op, turn in ((a, "prepare", 0), (a, "complete", 0), (b, "complete", 1)):
            c.call(op)
            receive(turn)
            check(turn)
        assert a.call("end") == {"closed": True}
        return dict(actor=actor, first=first, recovery=recovery, held=held, decisions=decisions,
                    sdk_bytes=size, after=after, reroll=changed)


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launcher-draft-move-", dir=stage))
    print(run, flush=True)
    reports = []
    for actor, first, reconnect, reroll in (
            (0, "move", False, False), (0, "draft", False, False), (1, "draft", True, False),
            (0, "move", True, False), (0, "move", True, True), (0, "draft", True, True)):
        result = play(args, stage, run / str(len(reports)), actor, first, reconnect, reroll)
        reports.append(result)
        (run / "results.json").write_text(json.dumps(reports, indent=2))
        print(first, "first, mover", actor, "reconnect", reconnect, "reroll", reroll,
              "SDK bytes", result["sdk_bytes"], flush=True)
    assert reports[-2]["reroll"] == reports[-1]["reroll"]
    assert reports[-2]["after"] == reports[-1]["after"]


if __name__ == "__main__":
    main()
