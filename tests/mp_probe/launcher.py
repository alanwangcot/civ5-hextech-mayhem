"""Run the private C# launcher twice. Each instance owns one game and its match transport."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import tempfile
from time import monotonic, sleep

from fields import archives, clear_archives
from online import arguments
from peer import Peer
from run import DLL, ROOT
from windows import TARGET, midpoint


class Launcher(Peer):
    def __init__(self, args, stage, run, seat, step_fault=False, restore=False):
        self.config = dict(host=args.host, unit=args.unit, seat=seat, scenario="duel",
                           step_fault=step_fault, restore=restore)
        folder = run / str(seat)
        save = folder / "Rejoin.Civ5Save" if restore else stage / "seed/saves/Probe.Civ5Save"
        super().__init__(stage.parent, DLL, folder, save, scenario="duel")

    def _launch(self, args, settings):
        exe = ROOT / "build/mp-session/CHM-Match-Test.exe"
        self.log = (self.run / "launcher.log").open("wb")
        self.p = subprocess.Popen([exe], cwd=self.run, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=self.log, creationflags=subprocess.CREATE_NO_WINDOW)
        self.config.update(exe=str(args[0]), arguments=subprocess.list2cmdline(args[1:]))
        self.write(self.config)

    def write(self, data):
        self.p.stdin.write(json.dumps(data).encode("ascii") + b"\n")
        self.p.stdin.flush()

    def call(self, op, **fields):
        self.write(dict(op=op, **fields))
        return self.read(op)

    # Route the archive helpers' Peer.send calls through this launcher.
    send = call

    def read(self, op):
        reply = self.p.stdout.readline()
        if not reply:
            raise RuntimeError(f"Launcher stopped during {op}. See {self.log.name}")
        return json.loads(reply)


def next_pair(clients, fault_after_check=None):
    # Each launcher services its own final turn check before advancing.
    for i, client in enumerate(clients):
        client.write(dict(op="next", fault=i == fault_after_check))
    return [client.read("next") for client in clients]


def select_orders(clients, commands, drop=None, openings=None):
    # A live player should never wait for the other launcher's diagnostic
    # output before it starts reading its own decision.
    for i, command in commands.items():
        if openings:
            clients[i].write(dict(op="ready", **openings[i]))
        clients[i].write(command)
    for i, client in enumerate(clients):
        if i != drop:
            client.write(dict(op="next"))
    enabled = {i: clients[i].read("ready") for i in commands} if openings else {}
    selected = {i: clients[i].read(command["op"]) for i, command in commands.items()}
    for i, event in enabled.items():
        selected[i]["opening"] = event
    return selected


def check_dispatch(decision, selection=None):
    # The SDK timestamps are relative to this decision's window midpoint.
    native, turn = decision["native"], decision["phase"]["turn"]
    if selection:
        event = native["selection"]
        assert event[:6] == selection["order"][:6]
        assert event[6] <= decision["click_error_ms"] + .001
    else:
        assert not native["selection"]
    words = decision["command"].split()
    action = words[1]
    fields = list(map(int, words[4 if action == "race" else 3:]))
    stride = 11 if action == "steps" else 5
    accepted = [[turn, *fields[i:i+5]] for i in range(0, len(fields), stride)]
    dispatched = sorted(native["dispatch"], key=lambda event: event[6])
    assert [event[:6] for event in dispatched] == accepted, decision
    for event in dispatched:
        assert decision["released_ms"] <= event[6] <= decision["applied_ms"] + .001


def check_early_sync(name, early, reference, later, observed, expected):
    # Only the injected field may differ in the first native message.
    assert early.keys() == reference.keys()
    assert {k for k in early if early[k] != reference[k]} == {name}
    first = bytes.fromhex(early[name])
    correct = bytes.fromhex(reference[name])
    offset = next(i for i, (a, b) in enumerate(zip(first, correct)) if a != b)
    assert first[offset:offset+4] == observed.to_bytes(4, "little")
    assert first[:offset] + expected.to_bytes(4, "little") + first[offset+4:] == correct
    # The SDK has consumed these deltas. A second check emits only the new change.
    assert 0 < len(later[name]) < len(reference[name])
    return dict(file=name, offset=offset, observed=observed, expected=expected,
                first_bytes=len(first), later_bytes=len(later[name])//2)


def main():
    args = arguments(__doc__, turns=True, early_sync=True, route=True)
    late_restart = os.getenv("CHM_TEST_OUTAGE") == "turn144"
    if late_restart and args.turns < 146:
        raise SystemExit("CHM_TEST_OUTAGE=turn144 needs at least 146 turns for the following SDK check.")
    audit_turns = {145, args.turns - 1} if late_restart else set()
    if late_restart and args.replace and args.turns > 146:
        audit_turns.add(146)
    if args.early_sync and args.turns < 24:
        raise SystemExit("--early-sync needs 24 turns to exercise both held repairs.")
    if args.route is None and (args.blocked or os.getenv("CHM_TEST_OUTAGE") == "resume"):
        raise SystemExit("--blocked and CHM_TEST_OUTAGE=resume require --route 0, 1 or both.")
    if args.replace and args.route != "both":
        raise SystemExit("--replace uses the two Standard routes. Specify --route both.")
    last_leg = 28 if args.route == "both" else 27
    if args.route and args.turns <= last_leg:
        raise SystemExit(f"--route {args.route} needs at least {last_leg+1} turns to finish the queued moves.")
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="launchers-", dir=stage))
    print(run, flush=True)
    with ExitStack() as stack:
        slots = [stack.enter_context(ExitStack()) for _ in range(2)]
        clients = [slots[i].enter_context(Launcher(args, stage, run, i)) for i in range(2)]
        a, b = clients
        created = a.call("create")
        joined = b.call("join", room=created["room"], sequence=created["sequence"])
        assert created["client"] != joined["client"] and created["room"] == joined["room"]
        assert created["build"] == joined["build"] and created["turn"] == joined["turn"] == 0
        ids = [created["client"], joined["client"]]
        first_turn = [0, 0]
        report = dict(launchers=[c.p.pid for c in clients], seats=[created, joined], turns=[])
        print("Connected", created["build"], "RTT ms", [created["ping"], joined["ping"]], flush=True)
        sequence = created["sequence"]
        resolved = [0, 0]
        # Standard map. The unit starts at path[0]. Each later entry is its
        # actual position and remaining movement after that turn's order.
        routes = {}
        if args.route == "both":
            routes = {0: (24576, [[42, 43], [41, 44, -60], [40, 43, 0], [40, 42, 60]]),
                      1: (24576, [[57, 25], [56, 25, 0], [55, 24, -60]])}
            report["route"] = dict(owner="both", blocked=args.blocked, paths=routes)
        elif args.route:
            seat = int(args.route)
            unit, path = ((65542, [[42, 42], [40, 41, -60], [40, 42, 60]]),
                          (16385, [[56, 23], [55, 23, 0], [55, 24, 60]]))[seat]
            routes[seat] = unit, path
            report["route"] = dict(owner=seat, blocked=args.blocked, unit=unit, target=path[-1][:2])

        def check():
            states = [c.call("check") for c in clients]
            assert [s["client"] for s in states] == ids
            assert all(s["sequence"] == sequence and not s["repaired"] for s in states)
            views = [s["view"] for s in states]
            assert [v["seat"] for v in views] == [0, 1] and views[0]["picks"] == views[1]["picks"]
            return views

        def picks(turn):
            nonlocal sequence
            if turn == 25:
                # The second player double-clicks before seeing their first confirmation.
                act(a, "pick", turn)
                for _ in range(2):
                    assert b.call("pick")["sequence"] == sequence
                sequence += 1
                for client in clients:
                    assert client.call("next") == dict(turn=turn, sequence=sequence)
                check()  # The duplicate receipt precedes the response to this comparison.
                return
            for client in clients:
                client.write({"op": "pick"})
            for client in clients:
                assert client.read("pick")["sequence"] == sequence
            results = [c.call("next") for c in clients]
            if "restored" in results[0]:
                assert turn == 10 and sum(record["retried"] for record in results) == 1
                for client, record, previous in zip(clients, results, (created, joined)):
                    recovered = record["restored"]
                    # One launcher can resubmit before the other finishes reconnecting.
                    assert recovered["replayed"] in (1, 2)
                    assert recovered["sequence"] == sequence + recovered["replayed"]
                    assert recovered["client"] == previous["client"]
                    assert recovered["worker"] != previous["worker"]
                    assert recovered["coordinator"] != previous["coordinator"]
                    assert recovered["room"] == previous["room"]
                    if recovered["replayed"] == 1:
                        assert client.call("next") == dict(turn=turn, sequence=sequence+2)
                report["outage"] = results
                print("Recovered both picks", sequence+1, sequence+2, flush=True)
            else:
                assert results == [dict(turn=turn, sequence=sequence+1)] * 2, results
                for client in clients:
                    assert client.call("next") == dict(turn=turn, sequence=sequence+2)
            sequence += 2

        def act(player, op, expected_turn, **fields):
            nonlocal sequence
            assert player.call(op, **fields)["sequence"] == sequence
            sequence += 1
            assert next_pair(clients) == [dict(turn=expected_turn, sequence=sequence)] * 2

        def step_window(turn):
            options = [c.call("choices") for c in clients]
            if turn == 22:
                # The previous turn cleared the capital's newly trained garrison.
                # Both of these warriors can now return to their starting tiles.
                choices = [moves[0] for moves in options]
            else:
                outward = report["movements"][-1]["choices"]
                choices = [next(m for m in moves if m["unit"] == old["unit"] and
                                (m["toX"], m["toY"]) == (old["x"], old["y"]))
                           for moves, old in zip(options, outward)]
            targets = {i: (m["unit"], [m["toX"], m["toY"]]) for i, m in enumerate(choices)}
            event, after = move_window(turn, targets)
            for seat, (unit, target) in targets.items():
                assert position(after, seat, unit)[:2] == target
            report.setdefault("movements", []).append(dict(event, choices=choices))
            print("Selected moves", turn, "priority", event["priority"], "applied ms",
                  [round(d["applied_ms"], 2) for d in event["decisions"]], flush=True)

        def position(views, seat, unit):
            u = next(u for u in views[seat]["player"]["units"] if u["id"] == unit)
            assert u["owner"] == seat
            return [u["x"], u["y"], u["moves"]]

        def move_window(turn, targets):
            nonlocal sequence
            before = check()
            nonce = sequence + 1
            commands = {i: dict(op="select", unit=unit, target=target, sequence=nonce)
                        for i, (unit, target) in targets.items()}
            if turn == 23 and args.route == "both":
                # Put two receipts on the interrupted seat's downlink.
                commands[1]["pause_ms"] = 35
            selected = select_orders(clients, commands, drop=1 if turn == 23 else None)
            for seat, (unit, target) in targets.items():
                held = selected[seat]
                assert held["client"] == ids[seat] and held["view"] == before[seat]
                order = [turn, seat, unit, 0, *target, 0, 0]
                assert held["order"] == order and held["held"] == dict(sent=0, order=order)

            # Use the time of each actual selection. Independent moves can
            # land in adjacent slots even when both players click together.
            centers = sorted({int(midpoint(h["stamp"])) for h in selected.values()})
            live = [a] if turn == 23 else clients
            for client in live:
                for index in range(len(centers)):
                    if index:
                        client.write(dict(op="next"))
                    client.write(dict(op="movement"))
                    client.write(dict(op="repeat"))
            recovery = None
            records = []
            values = []
            for index, center in enumerate(centers):
                sequence += 1
                expected = dict(turn=turn, sequence=sequence)
                assert [c.read("next") for c in live] == [expected] * len(live)
                decisions = [c.read("movement") for c in live]
                assert [c.read("repeat") for c in live] == [expected] * len(live)
                if turn == 23 and index == len(centers) - 1:
                    # Drop all unread receipts. Join applies every journal
                    # entry. Its final decision is still available to inspect.
                    b.call("disconnect")
                    recovery = b.call("next")
                    restored = recovery["restored"]
                    assert restored["client"] == ids[1] and restored["room"] == created["room"]
                    assert restored["turn"] == turn and restored["sequence"] == sequence
                    assert restored["replayed"] == len(centers) and not recovery["retried"]
                    assert b.call("repeat") == expected
                    decisions.append(b.call("movement"))
                command = decisions[0]["command"]
                words = command.split()
                assert words[:2] == ["duel", "steps"] and int(words[2]) == center
                this_window = {i: h for i, h in selected.items() if midpoint(h["stamp"]) == center}
                fields = list(map(int, words[3:]))
                assert sorted(fields[::11]) == sorted(this_window), (center, fields, this_window.keys())
                values.extend(fields)
                for seat in this_window:
                    resolved[seat] = nonce
                for seat, decision in enumerate(decisions):
                    assert decision["sequence"] == sequence and decision["command"] == command
                    assert decision.get("passive", False) == (seat not in this_window)
                    assert decision["phase"] == dict(turn=turn, active=[True, True], resolved=resolved[seat], sent=0)
                    assert decision["applied_ms"] >= decision["released_ms"] >= TARGET
                    check_dispatch(decision, this_window.get(seat))
                records.extend(decisions)

            after = check()
            priority = values[::11]
            for i, seat in enumerate(priority):
                order = selected[seat]["order"]
                assert values[i*11:i*11+11] == [*order[1:6], *position(after, seat, order[2]),
                                               *position(before, seat, order[2])]
            return dict(turn=turn, centers=centers, selected=list(selected.values()),
                        decisions=records, priority=priority, recovery=recovery), after

        def reset_deltas():
            for client in clients:
                clear_archives(client)
            assert a.call("reset_deltas") == dict(sequence=sequence)

        def replace_seat(turn, seat):
            nonlocal a, b
            before = check()
            old = ids[seat]
            slots[seat].close()
            assert clients[seat].p.returncode == 0
            # No lobby creation and no local save. The new launcher fetches
            # the authority's opening checkpoint, then consumes its journal.
            client = Launcher(args, stage, run / f"rejoin-{turn}", seat, restore=True)
            clients[seat] = slots[seat].enter_context(client)
            a, b = clients
            result = client.call("restore", room=created["room"], build=created["build"])
            restored = result["restored"]
            assert restored["room"] == created["room"] and restored["build"] == created["build"]
            assert not result["retried"] and not restored["held"] and restored["client"] not in ids
            checkpoint = turn // 10 * 10
            assert result["from_turn"] == checkpoint and result["checkpoint"] == report["turns"][checkpoint-1]["sequence"]
            assert restored["turn"] == turn and restored["sequence"] == sequence
            assert restored["replayed"] == sequence - result["checkpoint"]
            assert result["bytes"] == (client.run / "Rejoin.Civ5Save").stat().st_size > 0
            ids[seat] = restored["client"]
            resolved[seat] = 0
            first_turn[seat] = turn
            assert check() == before
            assert client.call("turn_status")["sent"] == 0
            result.update(seat=seat, old=old, opponent=ids[1-seat])
            report.setdefault("replacements", []).append(result)
            print("Replaced seat", seat, "at", turn, "from", checkpoint, "replayed", restored["replayed"], flush=True)
            # The new process has accumulated deltas since the checkpoint.
            # Compare the next real action from a common starting point.
            reset_deltas()

        def audit_warrior(seat, unit):
            local = archives(clients[seat], seat, sequence)
            assert local[f"unit-{seat}-{unit}.bin"] and local == clients[seat].call("audit")
            return local

        def route_window(turn, owners):
            reset_deltas()
            for seat in owners:
                unit, path = routes[seat]
                assert position(views, seat, unit) == [*path[turn-26][:2], 120]
            if turn == 26:
                for c in clients:
                    assert c.call("route_enable")
                targets = {i: (unit, path[-1][:2]) for i, (unit, path) in routes.items()}
            else:
                if not args.blocked or turn != last_leg:
                    return
                # A second warrior occupies the goal just before the final leg.
                seat, = owners
                targets = {seat: (49156, routes[seat][1][-1][:2])}
            event, after = move_window(turn, targets)
            for seat, (unit, target) in targets.items():
                at = position(after, seat, unit)
                if turn == 26:
                    assert at == routes[seat][1][1]
                    samples = audit_warrior(seat, unit)
                    event.setdefault("sync_bytes", {})[seat] = {k: len(v)//2 for k, v in samples.items()}
                else:
                    assert at[:2] == target
            if len(targets) == 1:
                event["held"], = event.pop("selected")
            report["route"].setdefault("windows", []).append(event)

        def recover_accepted(turn, actor, action, **fields):
            nonlocal sequence
            assert actor.call(action, **fields) == dict(turn=turn, sequence=sequence)
            sequence += 1
            for client in clients:
                client.write(dict(op="next"))
            receipts = [c.read("next") for c in clients]
            for i, receipt in enumerate(receipts):
                info = receipt["restored"]
                assert not receipt["retried"] and info["replayed"] == 1 and not info["held"]
                assert info["client"] == ids[i] and info["room"] == created["room"]
                assert info["turn"] == turn and info["sequence"] == sequence
                assert info["worker"] != created["worker"] and info["coordinator"] != created["coordinator"]
                assert clients[i].call("repeat") == dict(sequence=sequence, turn=turn)
            return receipts

        def recover_resume(order):
            turn, seat, unit = order[:3]
            actor = clients[seat]
            receipts = recover_accepted(turn, actor, "resume", order=order)

            # The restarted referee has deltas since the checkpoint, while the
            # mover cleared its own at turn 27. Compare each packet against
            # the receiving unit before any auto/status request pumps a frame.
            name = f"unit-{seat}-{unit}.bin"
            source = actor.call("audit")[name]
            samples = archives(actor, seat, sequence)
            checks = [actor.call("verify_unit", unit=unit, packet=samples[name])]
            for client in clients:
                (client.run / "incoming.bin").write_bytes(bytes.fromhex(source))
                checks.append(client.call("receive_unit", owner=seat, unit=unit))
            print("Resumed through restart", sequence, checks, flush=True)
            assert all(c["bytes"] and not c["mismatches"] for c in checks), checks
            report["route"]["recovery"] = dict(receipts=receipts, checks=checks)
            return samples

        def resume_route(turn, seat, other_ready):
            actor = clients[seat]
            unit, path = routes[seat]
            began = actor.call("turn_begin")
            assert began["turn"] == turn and began["seat"] == seat
            order = actor.call("auto")
            assert order == [turn, seat, unit, *path[-1][:2], 26, 0]
            pending = actor.call("turn_status")
            assert not pending["canEnd"] and not pending["held"] and pending["sent"] == turn - first_turn[seat], pending
            assert pending["ready"] == [other_ready and i != seat for i in range(2)] and not pending["all"]
            restarted = os.getenv("CHM_TEST_OUTAGE") == "resume" and "recovery" not in report["route"]
            if restarted:
                local = recover_resume(order)
            else:
                act(actor, "resume", turn, order=order)
                # Compare the first packet before the UI performs another update.
                local = audit_warrior(seat, unit)
            resumed_bytes = len(local[f"unit-{seat}-{unit}.bin"])//2
            assert actor.call("auto") == []
            if other_ready:
                assert clients[1 - seat].call("auto") == []
            else:
                # Only this client has pumped another frame. A finished
                # mission must not emit a late activity change on its own.
                assert not archives(actor, seat, f"after-auto-{sequence}")
            awake = actor.call("turn_status")
            at = path[turn-25]
            if args.blocked and turn == last_leg:
                at = [*path[-2][:2], 120]
            assert position(check(), seat, unit) == at
            # An exhausted unit may still have a queued leg tomorrow. Only
            # skip when the SDK actually asks for another order this turn.
            skipped = None
            if at[2] > 0:
                assert awake["blocker"] == 3 and not awake["canEnd"] and not awake["held"], awake
                act(actor, "skip", turn, unit=unit)
                skipped = actor.call("turn_status")
                assert position(check(), seat, unit) == at
            ready = skipped or awake
            assert ready["canEnd"] and ready["blocker"] == -1 and not ready["held"], ready
            assert ready["sent"] == turn - first_turn[seat] and ready["ready"] == pending["ready"] and not ready["all"]
            if skipped:
                local = audit_warrior(seat, unit)
            elif restarted and not other_ready:
                # Restart replay regenerated deltas for both seats. Keep
                # only the second actor's next move for its own byte audit.
                reset_deltas()
            event = dict(order=order, pending=pending, awake=awake, skipped=skipped, resumed_bytes=resumed_bytes,
                         sync_bytes={k: len(v)//2 for k, v in local.items()})
            if args.route == "both":
                report["route"].setdefault("automatic", []).append(event)
            else:
                report["route"].update(event)
            print("Queued move settled", turn, seat, at[:2], at[2], "movement left", flush=True)

        def interrupted_completion(turn):
            nonlocal sequence
            seat = turn % 2
            player, other = clients[seat], clients[1 - seat]
            committed = turn == 7
            if not committed:
                player.call("disconnect")  # The channel expired while the player was thinking.
            assert player.call("complete") == dict(turn=turn, sequence=sequence)
            accepted = dict(turn=turn, sequence=sequence+1)
            if committed:
                assert other.call("next") == accepted
                player.call("disconnect")  # Discard the confirmation before the launcher reads it.
            recovery = player.call("next")
            info = recovery["restored"]
            assert info["client"] == ids[seat] and info["room"] == created["room"]
            assert info["turn"] == turn and not info["held"]
            assert info["sequence"] == sequence + int(committed) and info["replayed"] == int(committed)
            assert recovery["retried"] is not committed
            if not committed:
                assert [c.call("next") for c in clients] == [accepted] * 2
            sequence += 1
            report.setdefault("completion_recovery", []).append(recovery)

        def controls(turn):
            # These are the callbacks captured during the turn. Do not pump
            # another game update between completion and the next human phase.
            events = [c.call("turn_controls") for c in clients]
            for i, event in enumerate(events):
                pending, sent, barrier = event["pending"], event["sent"], event["barrier"]
                count = turn - first_turn[i]
                assert all(e["turn"] == turn and e["seat"] == i for e in event.values())
                assert event["began"]["sent"] == count and not event["began"]["held"]
                assert pending["held"] == [turn + 1, turn, i, (13, 15)[i]]
                assert pending["sent"] == count and not pending["ready"][i] and not pending["all"]
                assert sent["applied"] and not sent["held"] and sent["ready"][i] and not sent["all"]
                assert barrier["applied"] and barrier["all"] and all(barrier["ready"])
                assert sent["sent"] == barrier["sent"] == count + 1
            return events

        def interrupted_check(turn, faulty):
            nonlocal sequence
            waiting, first = clients[faulty], clients[1 - faulty]
            if turn == 13:
                waiting.call("disconnect")
            assert first.call("complete")["sequence"] == sequence
            sequence += 1
            assert first.call("next") == dict(turn=turn, sequence=sequence)
            # The first completion is now queued before the report, or missing on a dropped channel.
            result = waiting.call("check", fault=True)
            assert result["client"] == ids[faulty] and result["sequence"] == sequence and result["repaired"]
            if turn == 13:
                restored = result["reconnect"]["restored"]
                previous = report["outage"][faulty]["restored"] if "outage" in report else joined
                assert restored["worker"] == previous["worker"] and restored["coordinator"] == previous["coordinator"]
                assert restored["replayed"] == 1 and restored["room"] == created["room"]
                report["seat_reconnect"] = result["reconnect"]
            else:
                assert result["reconnect"] is None
            check()
            act(waiting, "complete", turn+1)

        def held_completion(turn, faulty):
            nonlocal sequence
            waiting, first = clients[faulty], clients[1 - faulty]
            # Matching reports before the first completion cannot authorize the next order.
            before = check()[faulty]
            movement = turn == 20
            units = before["player"]["units"]

            def drift_unit(index):
                original = units[index]
                damaged = waiting.call("unit_fault", unit=original["id"])["units"][index]
                assert damaged == dict(original, moves=original["moves"] + 1)
                return damaged

            # An expensive final step on the Standard map can leave -60.
            # Repair it separately from production, before the first SDK audit.
            if not movement:
                for index, unit in enumerate(units):
                    if unit["moves"] < 0:
                        drift = drift_unit(index)
                        fixed = waiting.call("check")
                        assert fixed["repaired"] and fixed["view"] == before and fixed["sequence"] == sequence
                        report["terrain_cost"] = dict(drift=drift, repaired=unit, turn=turn)
                        break
            act(first, "complete", turn)
            if not movement:
                city = before["city"]
                drift = waiting.call("fault")
                assert drift["id"] == city["id"] and drift["production100"] == city["production100"] + 100

            def submit():
                assert waiting.call("complete") == dict(sequence=sequence, turn=turn)
                receipt = waiting.call("next", withhold=True)
                assert receipt == dict(held=True, sequence=sequence, turn=turn), receipt
                return receipt

            held = submit()
            pending = waiting.call("turn_status")
            assert pending["held"] == [turn + 1, turn, faulty, (13, 15)[faulty]]
            assert pending["sent"] == turn and not pending["ready"][faulty] and not pending["all"]
            # Capture the authority at the held sequence, before any crash or turn advance.
            reference = waiting.call("audit")
            crash = turn == 23 and os.getenv("CHM_TEST_OUTAGE") == "held"
            if turn == 23 and not crash:
                waiting.call("disconnect")  # The authority already acknowledged the held click.
            start = monotonic()
            sleep(0.25)
            good = first.call("check")
            assert not good["repaired"] and good["sequence"] == sequence
            assert good["client"] == ids[1 - faulty] and good["view"]["player"]["turn"] == turn
            if movement:
                assert submit() == held  # A single matching seat is still insufficient.
                # This warrior has actually spent all its movement. Change
                # only the held replica, after the real Shift+Enter control.
                index = next(i for i, u in enumerate(units) if u["moves"] == 0 and u["maxMoves"] > 0)
                drift = drift_unit(index)
                during = waiting.call("turn_status")
                assert during["held"] == pending["held"] and during["sent"] == turn and not during["all"]
            if args.early_sync:
                early = archives(waiting, faulty, f"early-{sequence}")
            delay = (monotonic() - start) * 1000
            fixed = waiting.call("check")
            assert fixed["client"] == ids[faulty] and fixed["repaired"] and fixed["sequence"] == sequence
            assert fixed["view"] == before
            repaired = fixed["view"]["player"]["units"][index] if movement else fixed["view"]["city"]
            # Sample before consuming the broadcast or advancing the local simulation.
            local = archives(waiting, faulty, sequence)
            name = f"{'unit' if movement else 'city'}-{faulty}-{repaired['id']}.bin"
            assert local.get(name) and reference.get(name), (turn, name, local.keys(), reference.keys())
            if args.early_sync:
                field = "moves" if movement else "production100"
                evidence = check_early_sync(name, early, reference, local, drift[field], repaired[field])
                (run / f"reference-{sequence}-{name}").write_bytes(bytes.fromhex(reference[name]))
                print("Early SDK mismatch", evidence, flush=True)
            else:
                assert local == reference, (turn, {k for k in local.keys() | reference.keys()
                                                  if local.get(k) != reference.get(k)})
            assert waiting.call("turn_status") == pending
            assert delay > 200
            if turn == 23:
                for status in ((good, fixed) if crash else (fixed,)):
                    info = status["reconnect"]["restored"]
                    assert info["held"] is (status is fixed) and not status["reconnect"]["retried"]
                    if crash:
                        assert info["worker"] != created["worker"] and info["coordinator"] != created["coordinator"]
                    assert info["room"] == created["room"] and info["replayed"] == 0
                    assert info["sequence"] == sequence and info["turn"] == turn
                report["held_recovery"] = [good["reconnect"], fixed["reconnect"]]
            else:
                assert good["reconnect"] is None and fixed["reconnect"] is None
            # The last matched reply releases the pending completion without a third submission.
            sequence += 1
            for client in clients:
                assert client.call("next") == dict(turn=turn+1, sequence=sequence)
                assert client.call("repeat") == dict(turn=turn+1, sequence=sequence)
            result = dict(
                held=held, delayed_report_ms=delay, released=sequence, pending=pending,
                clients=ids.copy(), drift=drift, repaired=repaired, sync_bytes={k: len(v)//2 for k, v in local.items()})
            if args.early_sync:
                result["early_sync"] = evidence
            report["movement_gate" if movement else "turn_gate"] = result
            print("Turn held through repair", turn, round(delay, 1), "ms", flush=True)

        views = check()
        manual_picks = 0
        for turn in range(args.turns):
            if not views[0]["player"]["draft"]["locked"]:
                assert not views[1]["player"]["draft"]["locked"]
                picks(turn)
                manual_picks += len(clients)
            if turn in (22, 23):
                step_window(turn)
            leg = turn - 25
            owners = [i for i, (_, path) in routes.items() if 0 < leg < len(path)]
            if owners:
                route_window(turn, owners)
            if args.replace and turn in (26, 28):
                replace_seat(turn, int(turn != 28))
            act(a, "prepare", turn)
            assert b.call("repeat") == dict(sequence=sequence, turn=turn)
            if turn == 8:
                assert a.call("prepare")["sequence"] == sequence
                assert a.call("next") == dict(stale=True, turn=turn, sequence=sequence)
            faulty = {3: 0, 13: 1, 20: 1, 23: 0}.get(turn)
            if turn in (20, 23):
                held_completion(turn, faulty)
            elif faulty is not None:
                interrupted_check(turn, faulty)
            else:
                prepared = check()
                if turn in audit_turns:
                    for seat, client in enumerate(clients):
                        local = archives(client, seat, sequence)
                        remote = client.call("audit")
                        assert {k.split("-")[0] for k in local} == {"city", "unit"}
                        assert local == remote, (turn, seat, {k for k in local.keys() | remote.keys()
                                                              if local.get(k) != remote.get(k)})
                        report["late"]["audits"].append(dict(turn=turn, seat=seat, sequence=sequence,
                                                            bytes={k: len(v)//2 for k, v in local.items()}))
                    print("Both SDK archives matched on turn", turn, flush=True)
                # Preserve the first messages produced after the server's
                # restart before replacing a client and resetting its deltas.
                if args.replace and turn == 145:
                    replace_seat(turn, 1)
                if turn in (5, 11):
                    seat = int(turn == 11)
                    draw = clients[seat].call("rng", fault=turn == 5)
                    assert draw["client"] == ids[seat] and draw["sequence"] == sequence
                    assert draw["early"] is (False if turn == 5 else None)
                    assert draw["mark"]["seed"] == prepared[seat]["seed"]
                    assert draw["observed"] == draw["mark"]["next"]
                    assert draw["repaired"] and draw["matched"] and draw["reconnect"] is None
                    assert draw["view"] == prepared[seat]
                    report.setdefault("draws", []).append(draw)
                # Let a passive seat finish first. When both warriors have
                # orders queued, each must resume before its owner can finish.
                pending = owners if turn > 26 else []
                first = 1 - pending[0] if len(pending) == 1 else turn % 2
                if first in pending:
                    resume_route(turn, first, False)
                if turn in (2, 7):
                    interrupted_completion(turn)
                elif late_restart and turn == 144:
                    receipts = recover_accepted(turn, clients[first], "complete")
                    report["late"] = dict(receipts=receipts, audits=[])
                    print("Recovered first completion", turn, sequence, flush=True)
                else:
                    act(clients[first], "complete", turn)
                check()
                if turn + 1 in (20, 23) or turn + 1 in audit_turns:
                    reset_deltas()
                last = clients[1 - first]
                if 1 - first in pending:
                    resume_route(turn, 1 - first, True)
                if turn == 9:
                    # Both clicks precede the checkpoint broadcast. The receipt for
                    # the discarded click will be in front of the next comparison.
                    for _ in range(2):
                        assert last.call("complete")["sequence"] == sequence
                    sequence += 1
                    assert next_pair(clients) == [dict(turn=turn+1, sequence=sequence)] * 2
                else:
                    act(last, "complete", turn + 1)
            views = check()
            assert all(v["player"]["turn"] == turn + 1 for v in views)
            for seat in owners:
                unit, path = routes[seat]
                at = path[-2] if args.blocked and turn == last_leg else path[leg]
                assert position(views, seat, unit) == [*at[:2], 120]
            report["turns"].append(dict(turn=turn+1, sequence=sequence, repaired_seat=faulty, views=views,
                                        controls=controls(turn)))
            (run / "results.json").write_text(json.dumps(report, indent=2))
            if faulty is not None or (turn+1) % 10 == 0:
                print("Turn", turn+1, "repaired", faulty, flush=True)
        assert ("outage" in report) == (os.getenv("CHM_TEST_OUTAGE") == "1")
        human = [p for p in views[0]["picks"] if p[0] in (0, 1)]
        assert len(human) == manual_picks and all(p[3] == "pick" for p in human)
        if args.turns == 30:
            assert manual_picks == 6
        assert a.call("end") == {"closed": True}
    print("Launcher session passed", sequence - created["sequence"], "orders", flush=True)


if __name__ == "__main__":
    main()
