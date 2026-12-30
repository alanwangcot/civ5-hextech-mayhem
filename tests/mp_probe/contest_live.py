# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Replay both random-priority outcomes using the ordinary live movement path."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import mmap
from pathlib import Path
import select
import socket
import struct
import tempfile
from time import perf_counter_ns
from types import SimpleNamespace
from uuid import uuid4

from archive_compare import compare
from bound_journal import initial_registration, read, send
from coordinator import Match
from contest_stage import gesture, stage_contest
from fields import archives, clear_archives, visible_archer
from peer import Peer
from run import DLL
from view_ranged import word


class ContestPeer(Peer):
    def _launch(self, args, settings):
        # No setup state survives from contest_stage. Inject test-only
        # health drift while the ordinary mission is still held.
        with (self.run / "peer.lua").open("a", encoding="utf-8") as f:
            f.write("""
do
local duel = DuelRequest
function DuelRequest(text, state)
    local owner, delta = text:match("^duel hp drift ([01]) (%-?1)$")
    if owner then
        local team = Players[Game.GetActivePlayer()]:GetTeam()
        for u in Players[tonumber(owner)]:Units() do
            if u:GetUnitType() == GameInfoTypes.UNIT_ARCHER and u:GetPlot():IsVisible(team, false)
                and not u:IsInvisible(team, false, 1) then
                u:SetDamage(u:GetDamage() - tonumber(delta), -1)
                return tostring(u:GetCurrHitPoints())
            end
        end
        error("No visible archer")
    end
    if text ~= "duel view ruin" then return duel(text, state) end
    local target = Map.GetPlot(7, 7)
    local occupant = target:GetNumUnits() > 0 and target:GetUnit(0):GetOwner() or -1
    return string.format('[%s,%d,%s,%s]', tostring(target:IsGoody(-1)), occupant,
        tostring(Players[0]:GetEverPoppedGoody()), tostring(Players[1]:GetEverPoppedGoody()))
end
end
""")
        super()._launch(args, settings)


def repair_after_commit(server, games, views, expected, kind, winner, chosen):
    other = 1-winner
    for game in games:
        clear_archives(game)
    actor, = [u for u in expected[winner]["player"]["units"] if [u["x"], u["y"]] == chosen[5:7]]
    cases = {winner: ("moves", -7)}
    if kind == "ranged":
        assert games[winner].send("duel archer fault")
        cases[winner] = ("hp", -9)
        if visible_archer(expected[other]):
            assert games[other].send("duel opponent fault")
            cases[other] = ("opponent", -10)
        else:
            assert not games[other].send("duel opponent fault")
    elif actor["moves"]:
        assert games[winner].send(f"unit drift {winner} {actor['id']} -1") == [60, 59]
    else:
        assert games[winner].send(f"unit fault {actor['id']}")
    match = SimpleNamespace(game=server, scenario="duel", turn=0, sequence=1, room="contest")
    bad, grants = views(27), {}
    for seat, (field, marker) in cases.items():
        result = Match.compare(match, seat, dict(sequence=1, observed=bad[seat]))
        assert result[field][:3] == [0, winner, actor["id"]]
        grants[seat] = [marker, *result[field][2:]]
    if kind == "upgrade":
        # A correction for the old warrior must never hit the new spearman.
        assert views(27, {winner: [-7, chosen[1], *grants[winner][2:]]}) == bad
    assert views(28) == bad
    assert views(28, grants) == expected and views(29) == expected
    assert archives(games[winner], winner, "corrected")
    assert not archives(games[other], other, "corrected")
    return compare(server, games[winner], "corrected", "unit", winner, actor["id"], 0)


def play(work, run, save, kind, winner, drift=False, pair=False, earlier=False):
    room = uuid4().hex
    with ExitStack() as stack:
        def channel():
            sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            sock.bind(("127.0.0.1", 0))
            sock.settimeout(4)
            return sock

        env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server", CHM_TEST_ROOM=room)
        server = stack.enter_context(ContestPeer(work, DLL, run / "server", save, env, "duel"))
        entry = server.send("seat save")
        replica = server.run / "saves/Client.Civ5Save"
        gates, games, addresses = [], [], []
        before = [server.send(f"duel view {i}") for i in (0, 1)]
        for i in (0, 1):
            gate, turn = channel(), channel()
            game = stack.enter_context(ContestPeer(work, DLL, run / str(i), replica,
                                                    dict(CHM_TEST_LIVE_FRAMES="1"), "duel"))
            assigned = stack.enter_context(mmap.mmap(-1, 64, tagname=fr"Local\CHM.Seat.{game.p.pid}"))
            assigned.write(struct.pack("<5iI32s2i", i, 1, gate.getsockname()[1], turn.getsockname()[1],
                                       entry["turn"], entry["seed"], room.encode("ascii"), 0, 0))
            assert game.send(f"duel view {i}") == before[i]
            addr = initial_registration(gate, 1, 0, i)
            gates.append(gate)
            addresses.append(addr)
            games.append(game)

        def views(nonce, actions=None):
            for i in (0, 1):
                request = actions[i] if actions and i in actions else [-6, 0, 0, 0, 0, 0]
                send(gates[i], addresses[i], [nonce, 0, 1-i if request[0] == -10 else i, *request])
            results = []
            for i in (0, 1):
                buf, origin = gates[i].recvfrom(65535)
                reply = json.loads(buf)
                assert origin == addresses[i] and reply["nonce"] == nonce
                results.append(reply["view"])
            return results

        cores = [server, *games]
        ruin = kind in ("ruin", "upgrade")
        hidden = kind == "hidden"
        health = hidden or kind in ("threshold", "exchange", "shooter")
        two = pair or kind == "exchange"
        assert views(20) == before
        if ruin:
            assert all(g.send("duel view ruin") == [True, -1, False, False] for g in cores)
        for game in cores:
            clear_archives(game)
        low, high = struct.unpack("<ii", struct.pack("<q", perf_counter_ns() // 1_000_000))
        for i in (0, 1):
            opened = [1, 0, i, -12, low, high, 0, 0, 0]
            send(gates[i], addresses[i], opened)
            assert read(gates[i]) == (opened, addresses[i])

        def click(i):
            if pair and i != winner:
                choice = games[i].send("duel choices")[0]
                text = "duel click {unit} {toX} {toY}".format(**choice)
            else:
                text = gesture(kind, before, i)
            held = games[i].send(text)
            packet, origin = read(gates[i])
            assert origin == addresses[i] and packet[:3] == [1, 0, i]
            assert held == dict(order=packet[1:], sent=0)
            assert games[i].send(text) == held
            return packet

        if hidden:
            assert not visible_archer(before[1])
            clicks = [click(0), None]
        else:
            with ThreadPoolExecutor(2) as pool:
                clicks = list(pool.map(click, (0, 1)))
        assert not select.select(gates, [], [], .07)[0]
        assert views(21) == before
        if drift:
            # Correct a discarded draw before combat or ruin rewards spend
            # it. Holding the orders must not block fresh frame requests.
            seat = 1-winner
            seed = before[seat]["seed"]
            extra = games[seat].send("rng fault")
            bad = views(22)
            assert bad[seat] == dict(before[seat], seed=extra) and bad[winner] == before[winner]
            assert views(22, {seat: [-11, 0, 0, 0, word(extra), word(seed)]}) == before
            assert views(23) == before
        assert not any(archives(game, i, "pending") for i, game in enumerate(games))
        # Use the same SDK validator the dedicated worker calls after the
        # 20 ms window closes. Test either priority without rolling it twice.
        other = 1-winner
        fields = [n for i in ([winner] if earlier or hidden else [winner, other]) for n in clicks[i][1:]]
        seed = server.send("rng mark")["seed"]
        judged = server.send("duel judge 1 " + " ".join(map(str, fields)))
        accepted, targets = judged["accepted"], judged["targets"]
        server.send("duel state")
        chosen = accepted[0]
        assert [s[0] for s in accepted] == ([winner, other] if two else [winner])
        assert all(s[:5] == clicks[s[0]][2:7] for s in accepted)
        expected = [server.send(f"duel view {i}") for i in (0, 1)]
        steps = [v for s in accepted for v in clicks[s[0]] + s[5:]]
        assert len(steps) == (30 if two else 15)
        if ruin:
            assert targets == [[-1, 0, 0]] * len(accepted)
        else:
            assert len(targets) == len(accepted)
            for step, target in zip(accepted, targets):
                source = step[0]
                victim = visible_archer(before[source])
                shooter_hp = 0 if hidden or two else visible_archer(before[1-source])["hp"]
                assert target == [victim["id"], victim["hp"], shooter_hp]
        # Exercise the previous 17/32-word receipts alongside the optional
        # per-step health records used by the live helper.
        tail = [v for target in targets for v in target] if health or earlier or drift and not pair else []
        held = before
        if health:
            for game in games:
                # +1 on the defender changes lethal to non-lethal. The other
                # target in an exchange fires first. Its -1 changes damage.
                if kind != "shooter":
                    assert game.send(f"duel hp drift {other} 1") == targets[0][1] + 1
                if two or kind == "shooter":
                    hp = visible_archer(before[other])["hp"]
                    assert game.send(f"duel hp drift {winner} -1") == hp - 1
                clear_archives(game)
            held = views(23)
            assert held[other] != before[other] and held[winner] != before[winner]
        if drift:
            # An extra draw *after* the last clean view must be corrected by
            # the commit itself. A bad second action must repair nothing.
            extra = games[other].send("rng fault")
            changed = steps.copy()
            changed[-3] = -1
            for packet in (changed + [0, word(seed)], steps + [0, word(seed ^ 1)],
                           steps + [2 if two else 3, word(seed)]):
                send(gates[other], addresses[other], packet + tail)
            if health:
                # Mismatching ID, HP by two, unsupported field and an
                # impossible post-combat balance must reject before rewinding.
                full = steps + [0, word(seed)] + tail
                for index, value in ((-3, tail[-3] & 0x1fff), (-2, tail[-2] + (1 if two else -2)),
                                     (-2, 0), (-1, tail[-1] + 2), (len(steps)-4, 1)):
                    invalid = full.copy()
                    invalid[index] = value
                    send(gates[other], addresses[other], invalid)
                send(gates[other], addresses[other], full[:-3] + [-1, 0, 0])
                if hidden:
                    # Even the correct HP is not authorized through fog.
                    send(gates[other], addresses[other], full[:-1] + [52])
            bad = views(24)
            assert bad[other] == dict(held[other], seed=extra) and bad[winner] == held[winner]
            assert games[other].send("duel view timing")["dispatch"] == [[], []]
            assert not archives(games[other], other, "rejected")
        if drift and kind == "ranged":
            assert games[winner].send(f"unit drift {winner} {chosen[1]} -1") == [120, 119]
            # An invalid budget still refuses the whole shot. No native
            # mission or local repair may run before the correct receipt.
            send(gates[winner], addresses[winner], [*steps[:-1], 117, 0, word(seed)])
            held = views(25)
            unit = next(u for u in held[winner]["player"]["units"] if u["id"] == chosen[1])
            assert unit["moves"] == 119 and unit["xp"] == 0
            assert games[winner].send("duel view timing")["dispatch"] == [[], []]
        for i, gate in enumerate(gates):
            receipt = steps + [2 if earlier and i == other else 0, word(seed)] + tail
            send(gate, addresses[i], receipt)
            send(gate, addresses[i], receipt)
        for i, gate in enumerate(gates):
            assert read(gate) == ([2, 0, i, -1, -1, 0, 0, 0, 0], addresses[i])
        assert views(26) == expected
        if kind == "ranged":
            # The shot consumed exactly one draw. A late grant cannot undo
            # it, even if issued against the current report.
            stale = [-11, 0, 0, 0, word(expected[winner]["seed"]), word(seed)]
            assert views(26, {winner: stale}) == expected
        assert not select.select(gates, [], [], .07)[0]
        if ruin:
            state = [False, winner, winner == 0, winner == 1]
            assert all(g.send("duel view ruin") == state for g in cores)
            if kind == "upgrade":
                units = expected[winner]["player"]["units"]
                upgraded, = [u for u in units if u["type"] == "UNIT_SPEARMAN"]
                assert upgraded["moves"] == chosen[7] == 0 and upgraded["id"] != chosen[1]
                assert all(u["id"] != chosen[1] for u in units)
            else:
                assert expected[winner]["culture"] == 13 and not expected[1-winner]["culture"]
        else:
            survivors = [u for v in expected for u in v["player"]["units"] if u["type"] == "UNIT_ARCHER"]
            if hidden:
                assert len(survivors) == 2 and survivors[1]["hp"] == 46
            elif two:
                assert len(survivors) == 2 and all(u["xp"] == 4 for u in survivors)
                assert survivors[other]["hp"] == targets[0][1] - (21, 22)[winner]
            else:
                assert len(survivors) == 1 and survivors[0]["owner"] == winner
                assert survivors[0]["hp"] == visible_archer(before[other])["hp"] and survivors[0]["xp"] == 2
        sizes = []
        for i, game in enumerate(games):
            assert game.send("duel movement")["sent"] == 0
            assert game.send(f"duel view {i}") == expected[i]
            native = game.send("duel view timing")["dispatch"]
            assert all(native[s[0]][:6] == clicks[s[0]][1:7] for s in accepted)
            assert two or not native[other]
            local = archives(game, i, "resolved")
            remote = archives(server, i, "resolved", server=True)
            if kind == "shooter" and i == winner:
                # The shooter's damage was repaired only on the client.
                # Its extra dirty field must match the server's current value.
                assert local.keys() == remote.keys() == {f"unit-{i}-{chosen[1]}.bin"}
                assert compare(server, game, "resolved", "unit", i, chosen[1], 0) == 52
            else:
                assert local == remote
            sizes.append({key: len(bytes.fromhex(value)) for key, value in local.items()})
        corrected = 0
        if drift and not health:
            corrected = repair_after_commit(server, games, views, expected, kind, winner, chosen)
        if earlier:
            # The opponent clicked in a later window. Keep their local
            # selection until the referee denies the now-dead archer.
            assert games[other].send("duel view timing")["selection"][:6] == clicks[other][1:7]
            assert not server.send("duel judge 2 " + " ".join(map(str, clicks[other][1:])))["accepted"]
            send(gates[other], addresses[other], [2, 0, -1, 0, 0, 0, 0, 0, 0])
            assert read(gates[other]) == ([3, 0, other, -1, -1, 0, 0, 0, 0], addresses[other])
            assert views(30) == expected
        if drift:
            # Replay from the opening checkpoint on a clean authority.
            with ContestPeer(work, DLL, run / "replay", save, env, "duel") as replay:
                replay.duel_order("duel steps 200 " + " ".join(str(n) for s in accepted for n in s), 0, False)
                replay.send("duel state")
                assert [replay.send(f"duel view {i}") for i in (0, 1)] == expected
        if pair:
            # A two-draw discrepancy is not a single discarded draw. Refuse
            # a valid next receipt without changing the RNG or moving a unit.
            choice = games[winner].send("duel choices")[0]
            games[winner].send("duel click {unit} {toX} {toY}".format(**choice))
            late, source = read(gates[winner])
            assert source == addresses[winner] and late[0] == 2
            step, = server.send("duel judge 2 " + " ".join(map(str, late[1:])))["accepted"]
            games[winner].send("rng fault")
            twice = games[winner].send("rng fault")
            send(gates[winner], source, late + step[5:] + [0, word(expected[winner]["seed"])])
            assert views(31)[winner] == dict(expected[winner], seed=twice)
            assert games[winner].send("duel movement")["resolved"] == 1
        print(kind, winner, drift, accepted, sizes, corrected, expected[0]["seed"], flush=True)
        return dict(kind=kind, winner=winner, drift=drift, earlier=earlier, clicks=clicks, accepted=accepted,
                    sizes=sizes, corrected=corrected, targets=targets, views=expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True, help="Unmodified Quick Duel stage")
    stage = parser.parse_args().stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="live-contest-", dir=DLL.parent.parent))
    print(run, flush=True)
    results = []
    for kind in ("ruin", "upgrade", "ranged", "threshold", "exchange", "shooter"):
        save = stage_contest(stage, kind, run / kind)
        for winner in (0, 1):
            drift = winner == 1 or kind in ("threshold", "exchange", "shooter")
            results.append(play(stage.parent, run / kind / str(winner), save, kind, winner, drift=drift))
        if kind == "ruin":
            results.append(play(stage.parent, run / kind / "pair", save, kind, 0, drift=True, pair=True))
        if kind == "ranged":
            results.append(play(stage.parent, run / kind / "later", save, kind, 0, drift=True, earlier=True))
    save = stage_contest(stage, "hidden", run / "hidden")
    results.append(play(stage.parent, run / "hidden" / "0", save, "hidden", 0, drift=True))
    (run / "results.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
