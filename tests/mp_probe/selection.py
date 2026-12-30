"""Compare native and held selection-list orders for both active human seats."""
import argparse
import json
from pathlib import Path
import tempfile

from fields import confirm
from peer import Peer
from races import check_result
from run import DLL


def launch(work, folder, save, scenario, seat):
    settings = dict(CHM_TEST_MP="1", CHM_TEST_SEAT=str(seat))
    return Peer(work, DLL, folder, save, settings, "selection-" + scenario)


def hold(game, seat, scenario, sequence, initial):
    held = game.send(f"selection {scenario} {sequence}")
    assert held["seat"] == seat and held["sent"] == 0 and held["state"] == initial, held
    order = held["orders"][seat]
    assert len(order) == 8 and order[1] == seat and not held["orders"][1 - seat], held
    return order


def receive(game, local, remote, initial):
    peer_order = " ".join(map(str, remote))
    both = game.send(f"selection receive {peer_order}")
    seat = local[1]
    orders = [local, remote] if seat == 0 else [remote, local]
    assert both == dict(seat=seat, sent=0, orders=orders, state=initial), both
    return both


def unit_deltas(game):
    game.send("sync")
    return {path.name: path.read_bytes() for path in game.run.glob("unit-*.bin")}


def exercise(work, folder, save, scenario, winner):
    # Leave the gate unarmed. The host counts real sendPushMission calls and
    # loops each one back through ResponsePushMission after Lua returns.
    with launch(work, folder / "control", save, scenario, winner) as control:
        assert control.send("state")["net"]
        initial = control.send("contest setup")
        control.send("clear")
        sent = control.send(f"selection {scenario} 0")
        assert sent == dict(seat=winner, sent=1, orders=[[], []], state=initial), sent
        reference = unit_deltas(control)
        expected = control.send("contest state")
        assert expected["winner"] == winner, expected

    with launch(work, folder / "held-0", save, scenario, 0) as a, \
            launch(work, folder / "held-1", save, scenario, 1) as b:
        assert a.p.pid != b.p.pid
        sequence = 1
        orders = []
        for seat, game in enumerate((a, b)):
            assert game.send("state")["net"]
            assert game.send("contest setup") == initial
            game.send("clear")
            orders.append(hold(game, seat, scenario, sequence, initial))

        selected = reference[f"unit-{winner}-{orders[winner][2]}.bin"]
        assert any(selected)
        sends = []
        for seat, game in enumerate((a, b)):
            both = receive(game, orders[seat], orders[1 - seat], initial)
            assert not unit_deltas(game), "Pending selection generated a unit sync message"
            first = confirm(game, sequence, orders[winner])
            assert first == dict(applied=True, state=expected), first
            if seat == winner:  # SyncUnits emits only the active human's deltas.
                assert unit_deltas(game) == reference
            for order in orders:
                assert confirm(game, sequence, order) == dict(applied=False, state=expected)
            final = game.send("selection state")
            assert final == dict(both, state=expected), final
            sends.append(final["sent"])
            check_result(scenario, initial, dict(first["state"], accepted=first["applied"]), final["state"], winner)
        return dict(scenario=scenario, winner=winner, orders=orders, control=sent, confirmed=expected,
                    pids=[a.p.pid, b.p.pid], native_sends=sends, matched_sync_bytes=len(selected))


def main():
    if not __debug__:
        raise SystemExit("Run without -O so the probe assertions execute.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True, help="Output directory of build_host.py")
    parser.add_argument("--save", type=Path, required=True, help="Turn-zero Duel seed from run.py")
    args = parser.parse_args()
    work, save = args.work.resolve(), args.save.resolve(strict=True)
    run = Path(tempfile.mkdtemp(prefix="selection-", dir=work))
    print(run, flush=True)
    cases = []
    for scenario in ("ruin", "ranged"):
        for winner in (0, 1):
            case = exercise(work, run / f"{scenario}-{winner}", save, scenario, winner)
            print("PASS", case, flush=True)
            cases.append(case)
    (run / "results.json").write_text(json.dumps(cases, indent=2))


if __name__ == "__main__":
    main()
