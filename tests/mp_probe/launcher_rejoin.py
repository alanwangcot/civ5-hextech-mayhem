# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Restart one local game from the live match while its peer stays in play."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile

from fields import archives, clear_archives, visible_archer
from launcher import Launcher, check_dispatch, select_orders, next_pair
from online import arguments


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    seed = (stage / "seed/saves/Probe.Civ5Save").read_bytes()
    run = Path(tempfile.mkdtemp(prefix="launcher-rejoin-", dir=stage))
    print(run, flush=True)
    with ExitStack() as primary, ExitStack() as replaceable:
        a = primary.enter_context(Launcher(args, stage, run, 0))
        created = a.call("create")
        turn, sequence = 0, created["sequence"]
        b = replaceable.enter_context(Launcher(args, stage, run, 1))
        joined = b.call("join", room=created["room"], sequence=sequence)
        ids = [created["client"], joined["client"]]
        reports = {}
        outage = os.getenv("CHM_TEST_OUTAGE")
        checkpoint = sequence

        def restore(reason, ready=(False, False), held=False, seat=1):
            nonlocal a, b
            # Keep the other seat playing while this local process restarts.
            stack = replaceable if seat else primary
            old, peer = (b, a) if seat else (a, b)
            stack.close()
            assert old.p.returncode == 0 and peer.p.poll() is None
            client = stack.enter_context(Launcher(args, stage, run / reason, seat, restore=True))
            a, b = (peer, client) if seat else (client, peer)
            result = client.call("restore", room=created["room"], build=created["build"])
            info = result["restored"]
            assert not result["retried"] and result["from_turn"] == (turn//10)*10
            saved = (client.run / "Rejoin.Civ5Save").read_bytes()
            assert result["bytes"] == len(saved) > 0
            if not result["from_turn"]:
                assert saved == seed
            assert result["checkpoint"] == checkpoint
            assert info["sequence"] == sequence and info["replayed"] == sequence - checkpoint
            assert info["turn"] == turn and info["held"] == held and info["client"] not in ids
            assert info["room"] == created["room"] and info["build"] == created["build"]
            for k in ("coordinator", "worker"):
                assert (info[k] != created[k]) == bool(outage)
            ids[seat] = info["client"]
            status = client.call("turn_status")
            assert status["ready"] == list(ready) and not status["all"] and status["sent"] == 0
            assert status["held"] == ([turn+1, turn, 1, 15] if held else [])
            reports[reason] = dict(receipt=result, status=status)
            print(reason, "replayed", info["replayed"], "orders in", round(result["elapsed_ms"]), "ms", flush=True)

        def check():
            results = [client.call("check") for client in (a, b)]
            for seat, result in enumerate(results):
                assert result["client"] == ids[seat] and result["sequence"] == sequence
                assert not result["repaired"] and result["reconnect"] is None
                assert result["view"]["seat"] == seat and result["view"]["player"]["turn"] == turn
            return [s["view"] for s in results]

        def receive(advance=False, unread=False):
            nonlocal turn, sequence
            sequence += 1
            turn += advance
            if unread:
                assert a.call("next") == dict(turn=turn, sequence=sequence)
            else:
                assert next_pair((a, b)) == [dict(turn=turn, sequence=sequence)] * 2

        def act(client, op, *, advance=False, unread=False, **extra):
            assert client.call(op, **extra) == dict(turn=turn, sequence=sequence)
            receive(advance, unread)

        def finish_turn():
            act(a, "prepare")
            check()
            act(a, "complete")
            check()
            act(b, "complete", advance=True)

        if outage == "1":
            act(a, "pick")
            act(b, "pick")
            act(a, "encounter", kind="ranged")
            shot = b.call("select", sequence=sequence+1)
            unit = shot["order"][2]
            receive()
            # Spend movement each turn so the winning archer stays at 1 HP.
            while turn < 10:
                if turn:
                    target = [7, 5 if turn % 2 else 6]
                    b.call("select", sequence=sequence+1, unit=unit, target=target)
                    receive()
                finish_turn()
            checkpoint = sequence
            before = check()
            archer = dict(owner=1, id=unit, x=7, y=5, hp=1)
            assert visible_archer(before[0]) == archer
            # The authority exits after journaling seat 0's new draft pick.
            assert a.call("pick") == dict(turn=turn, sequence=sequence)
            sequence += 1
            warm = a.call("next")
            assert not warm["retried"] and warm["restored"]["replayed"] == 1
            assert warm["restored"]["client"] == ids[0]
            restore("actor")
            expected = check()
            assert visible_archer(expected[0]) == archer
            assert expected[0]["player"]["draft"]["locked"] and not expected[1]["player"]["draft"]["locked"]
            restore("observer", seat=0)
            assert check() == expected
            for seat, client in enumerate((a, b)):
                assert client.call("archer_fault" if seat else "opponent_fault")
                fixed = client.call("check")
                assert fixed["repaired"] and fixed["view"] == expected[seat]
                assert fixed["sequence"] == sequence and fixed["client"] == ids[seat] and not fixed["reconnect"]
                reports["actor" if seat else "observer"]["corrected"] = fixed
            act(b, "pick")
            finish_turn()
            final = check()
            assert turn == 11 and a.call("end") == {"closed": True}
            (run / "results.json").write_text(json.dumps(dict(replacements=reports, peer=warm, final=final), indent=2))
            print("Restored archer and observer verified through turn", turn, flush=True)
            return

        if outage in ("exchange", "uncommitted"):
            # The seat exits after submitting but before consuming a result.
            # Both surviving and replacement launchers rejoin the new referee.
            act(a, "pick")
            act(b, "pick")
            act(a, "encounter", kind="exchange")
            before = check()
            m = b.call("choices")[0]
            target = [m["toX"], m["toY"]]
            selected = b.call("select", sequence=sequence+1, unit=m["unit"], target=target)
            assert selected["held"] == dict(sent=0, order=selected["order"])
            sequence += 1
            a.write(dict(op="next"))
            restore("decision")
            recovered = a.read("next")
            info = recovered["restored"]
            assert not recovered["retried"] and info["replayed"] == 1 and info["client"] == ids[0]
            assert info["sequence"] == sequence and info["room"] == created["room"]
            for k in ("coordinator", "worker"):
                assert info[k] == reports["decision"]["receipt"]["restored"][k]
            assert a.call("repeat") == b.call("repeat") == dict(turn=turn, sequence=sequence)
            if outage == "uncommitted":
                assert a.call("movement") is None and check() == before
                retry = b.call("select", sequence=sequence+1, unit=m["unit"], target=target)
                assert retry["order"] == selected["order"]
                receive()
            decision = a.call("movement")
            assert decision["passive"] and decision["command"].split()[3:8] == list(map(str, selected["order"][1:6]))
            check_dispatch(decision)
            moved = next(u for u in check()[1]["player"]["units"] if u["id"] == m["unit"])
            assert [moved["x"], moved["y"]] == target
            reports["decision"].update(selected=selected, opponent=recovered, applied=decision)
            finish_turn()
            final = check()
            assert a.call("end") == {"closed": True}
            (run / "results.json").write_text(json.dumps(dict(replacements=reports, final=final), indent=2))
            print(outage, "decision verified through turn", turn, flush=True)
            return

        if outage == "held":
            while True:
                views = check()
                for seat, client in enumerate((a, b)):
                    if not views[seat]["player"]["draft"]["locked"]:
                        act(client, "pick")
                act(a, "prepare")
                check()
                act(a, "complete")
                if turn == 23:
                    break
                check()
                act(b, "complete", advance=True)
                if turn % 10 == 0:
                    checkpoint = sequence
            assert b.call("complete") == dict(turn=turn, sequence=sequence)
            assert b.call("next", withhold=True) == dict(turn=turn, sequence=sequence, held=True)
            replaceable.close()

            # The first report exits the server. This client reconnects,
            # rechecks its own state, then waits for the replacement seat.
            peer = a.call("check")
            fresh = peer["reconnect"]
            assert not fresh["retried"] and not peer["repaired"] and peer["client"] == ids[0]
            assert fresh["restored"]["replayed"] == 0 and not fresh["restored"]["held"]
            restore("second", ready=(True, False), held=True)
            for key in ("coordinator", "worker"):
                assert fresh["restored"][key] == reports["second"]["receipt"]["restored"][key]
            reports["second"]["opponent"] = fresh
            receive(advance=True)
            assert b.call("turn_check") == dict(turn=23, sequence=sequence-1, repaired=False)
            final = check()
            for client, count in ((a, 24), (b, 1)):
                gate = client.call("turn_controls")
                assert gate["sent"]["sent"] == count and gate["barrier"]["all"]
            assert turn == 24 and a.call("end") == {"closed": True}
            (run / "results.json").write_text(json.dumps(dict(replacements=reports, final=final), indent=2))
            print("Held decision released to turn", turn, flush=True)
            return

        # Seat 0's receipt proves commitment. Seat 1 loses its local intent
        # and unread receipt together, including the still-open draft UI.
        act(b, "pick", unread=True)
        restore("draft")
        views = check()
        assert views[1]["player"]["draft"]["locked"] and not views[0]["player"]["draft"]["locked"]
        assert all(len(v["picks"]) == 1 for v in views)
        act(a, "pick")
        assert all(len(v["picks"]) == 2 for v in check())

        move = b.call("choices")[0]
        target = [move["toX"], move["toY"]]
        selected = b.call("select", sequence=sequence+1, unit=move["unit"], target=target)
        assert not selected["held"]["sent"]
        receive(unread=True)
        observed = a.call("movement")
        assert observed["passive"] and observed["command"].split()[3:8] == list(map(str, selected["order"][1:6]))
        check_dispatch(observed)
        restore("move")
        moved = next(u for u in check()[1]["player"]["units"] if u["id"] == move["unit"])
        assert [moved["x"], moved["y"]] == target

        act(a, "encounter", kind="ranged")
        opening = check()
        restore("aim")
        assert check() == opening
        for client in (a, b):
            clear_archives(client)
        assert a.call("reset_deltas") == dict(sequence=sequence)
        sequence += 1
        shot = select_orders([a, b], {1: dict(op="select", sequence=sequence)})[1]
        assert shot["order"][1] == 1 and shot["order"][3] == 19
        for i, client in enumerate((a, b)):
            assert client.read("next") == client.call("repeat") == dict(turn=turn, sequence=sequence)
            event = client.call("movement")
            assert event["command"].startswith("duel race ranged ") and not event["phase"]["sent"]
            check_dispatch(event, shot if i else None)
        unit = shot["order"][2]
        local = archives(b, 1, sequence)
        assert local == b.call("audit")
        packet = bytes.fromhex(local[f"unit-1-{unit}.bin"])
        fired = check()
        assert not any(u["type"] == "UNIT_ARCHER" for u in fired[0]["player"]["units"])
        survivor = next(u for u in fired[1]["player"]["units"] if u["id"] == unit)
        assert survivor["hp"] == 1 and survivor["xp"] > 0
        restore("shot")
        assert check() == fired
        (b.run / "incoming.bin").write_bytes(packet)
        assert b.call("receive_unit", owner=1, unit=unit) == dict(bytes=len(packet), mismatches=0)

        # Server-held final completion survives without a second request.
        act(a, "prepare")
        check()
        act(a, "complete")
        assert b.call("complete") == dict(turn=turn, sequence=sequence)
        assert b.call("next", withhold=True) == dict(turn=turn, sequence=sequence, held=True)
        restore("held", ready=(True, False), held=True)
        receive(advance=True)
        for client in (a, b):
            assert client.call("turn_check") == dict(turn=0, sequence=sequence-1, repaired=False)
        assert b.call("turn_controls")["sent"]["sent"] == 1
        check()

        # A purely local click cannot be inferred from the journal. A fresh
        # click is required. Its committed result must then replay silently.
        act(a, "prepare")
        before = check()
        b.call("disconnect")
        assert b.call("complete") == dict(turn=turn, sequence=sequence)
        assert b.call("turn_status")["held"] == [turn+1, turn, 1, 15]
        restore("unsubmitted")
        assert check() == before
        act(b, "complete", unread=True)
        restore("committed", ready=(False, True))
        check()
        act(a, "complete", advance=True)
        assert b.call("turn_status")["sent"] == 0
        check()

        finish_turn()
        final = check()
        assert turn == 3
        for client, count in ((a, 3), (b, 1)):
            controls = client.call("turn_controls")
            assert controls["sent"]["sent"] == count and controls["barrier"]["all"]
        assert a.call("end") == {"closed": True}
        (run / "results.json").write_text(json.dumps(dict(replacements=reports, final=final), indent=2))
        print("Turn 3 verified with the original opponent", ids[0], flush=True)


if __name__ == "__main__":
    main()
