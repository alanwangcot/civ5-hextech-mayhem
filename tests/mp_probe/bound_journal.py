# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise two assigned non-lobby clients against a two-human duel referee."""
import argparse
from contextlib import ExitStack
import mmap
from pathlib import Path
import select
import socket
import struct
import tempfile
import time
from uuid import uuid4

from fields import archives, clear_archives
from production_live import CityClient
from peer import Peer
from research_live import ResearchClient
from run import DLL
from scale import check_same, orders_for_turn


def read(channel):
    raw, source = channel.recvfrom(128)
    return list(struct.unpack(f'<{len(raw)//4}i', raw)), source


def send(channel, address, packet):
    channel.sendto(struct.pack(f'<{len(packet)}i', *packet), address)


def initial_registration(channel, sequence, turn, seat):
    # The raw SDK fixtures run without a network helper. A read-only poll
    # confirms this socket and drains any join retries during the other load.
    hello = [sequence, turn, seat, -1, -1, 0, 0, 0, 0]
    packet, source = read(channel)
    assert packet == hello, packet
    poll = [sequence, turn, seat, -1, -1, 1, 0, 0, 0]
    send(channel, source, poll)
    while packet == hello:
        packet, address = read(channel)
        assert address == source
    assert packet == poll, packet
    return source


class Client(ResearchClient, CityClient):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as f:
            f.write("""
do
local duel = DuelRequest
function DuelRequest(text, state)
    if text == "duel view ready" then return tostring(Game.ChmCanAct()) end
    if text == "duel view native" then
        -- Unsolicited SDK callbacks bypass the normal UI selection paths.
        local seat = Game.GetActivePlayer()
        local p = Players[seat]
        local c = p:GetCapitalCity()
        if c then ProbeProduce(c:GetID(), GameInfoTypes.UNIT_WARRIOR, seat) end
        for unit in p:Units() do
            if unit:GetUnitType() == GameInfoTypes.UNIT_WARRIOR then
                ProbeMission(unit:GetID(), GameInfoTypes.MISSION_ALERT, -1, -1, seat)
                return string.format('[%s,%d]', tostring(unit:IsWaiting()), c and c:GetOrderQueueLength() or -1)
            end
        end
        error("Missing initial warrior")
    end
    if text == "duel view early" then
        local hand = Game.ChmGetDraft(Game.GetActivePlayer())
        if hand and hand.locked == 0 then
            assert(not Game.ChmSubmitPick(hand.round, 1, hand.revision))
            assert(not Game.ChmSubmitReroll(hand.round, 1, hand.revision))
        end
        Game.DoControl(GameInfoTypes.CONTROL_AUTOMOVES)
        Game.DoControl(GameInfoTypes.CONTROL_ENDTURN)
        Game.DoControl(GameInfoTypes.CONTROL_FORCEENDTURN)
        if ProbeTurnStatus then
            local sent, _, _, _, auto = ProbeTurnStatus()
            assert(sent == 0 and auto == 0)
        end
        return tostring(Game.ChmCanAct())
    end
    if text == "duel view force" then Game.DoControl(GameInfoTypes.CONTROL_FORCEENDTURN) end
    if text == "duel view alternate" then Game.DoControl(GameInfoTypes.CONTROL_ENDTURN_ALT) end
    if text == "duel view ending" or text == "duel view force" or text == "duel view alternate" then
        return "[" .. table.concat({Game.ChmProbeTurnOrder()}, ",") .. "]"
    end
    if text == "duel view binding" then
        return string.format('[%d,%s,%s,%s]', Game.GetActivePlayer(), tostring(PreGame.IsMultiplayerGame()),
            tostring(Game.IsGameMultiPlayer()), tostring(Game.IsNetworkMultiPlayer()))
    end
    return duel(text, state)
end
end
""")
        super()._launch(args, settings)


def play(stage, first, controls, restart=False):
    host, original = stage.parent, stage / "seed/saves/Probe.Civ5Save"
    room = uuid4().hex
    folder = Path(tempfile.mkdtemp(prefix="journal-", dir=DLL.parent.parent))
    print(folder)
    with ExitStack() as stack:
        def channel():
            sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            sock.bind(("127.0.0.1", 0))
            sock.settimeout(3)
            return sock
        env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server", CHM_TEST_ROOM=room)
        server = stack.enter_context(Peer(host, DLL, folder/"server", original, env, "duel"))
        seed = server.send("duel view 0")["seed"]
        assert server.send("seat save") == dict(turn=0, seed=seed)
        replica = server.run / "saves/Client.Civ5Save"
        gates, turns, clients, peers = ([None, None] for _ in range(4))
        sequence, turn = 1, 0
        def acknowledged():
            for i, gate in enumerate(gates):
                if peers[i] is None:
                    peers[i] = initial_registration(gate, sequence, turn, i)
                    continue
                packet, addr = read(gate)
                assert addr == peers[i] and packet == [sequence, turn, i, -1, -1, 0, 0, 0, 0], packet
        def attach(stack, folder, gate, end, seat, expected=room, t=0, rng=seed, pid_matched=True,
                   completed=0, pending=0):
            g = stack.enter_context(Client(host, DLL, folder, replica, dict(CHM_TEST_LIVE_FRAMES="1"), "duel"))
            packet = struct.pack("<5iI32s2i", seat, sequence, gate.getsockname()[1], end.getsockname()[1],
                                 t, rng, expected.encode("ascii"), completed, pending)
            pid = g.p.pid if pid_matched else server.p.pid
            assigned = stack.enter_context(mmap.mmap(-1, len(packet), tagname=fr"Local\CHM.Seat.{pid}"))
            assigned.write(packet)
            return g

        if controls:
            gate, end = channel(), channel()
            for name, invalid in (("room", dict(expected="a"*32)), ("turn", dict(t=1)),
                                  ("seed", dict(rng=seed^1)), ("process", dict(pid_matched=False)),
                                  ("both", dict(completed=3)), ("alone", dict(pending=1)),
                                  ("already", dict(completed=2, pending=1))):
                with ExitStack() as trial:
                    game = attach(trial, folder / name, gate, end, 1, **invalid)
                    assert game.send("duel view binding") == [0, False, False, False], name
                    assert not select.select([gate, end], [], [], .1)[0], name
                    if name == "room":
                        assert game.send("duel view native") == [True, -1]
                    print("Ignored assignment with incorrect", name)

        def early_actions(g, seat):
            refused = dict(sent=0, order=[])
            assert not g.send("duel view early")
            assert not g.send("duel view ending")
            choice = g.send("duel choices")[0]
            assert g.send("duel click {unit} {toX} {toY}".format(**choice)) == refused
            units = g.send(f"duel view {seat}")["player"]["units"]
            for unit in units:
                mission = 21 if unit["type"] == "UNIT_SETTLER" else 4
                assert g.send(f"duel view action {unit['id']} {mission}") == refused

        games = stack.enter_context(ExitStack())
        for i in (first, 1-first):
            gates[i], turns[i] = channel(), channel()
            g = attach(games, folder / str(i), gates[i], turns[i], i)
            binding = g.send("duel view binding")
            assert binding == [i, False, True, True], binding
            assert g.send(f"duel view {i}")["seat"] == i
            clients[i] = g
            if i == first:
                early_actions(g, i)  # the other client has not even started
        cores = [server, *clients]
        acknowledged()

        def compare():
            views = []
            for i, g in enumerate(clients):
                a, b = (target.send(f'duel view {i}') for target in (server, g))
                assert a['player']['net'] and g.send("duel view binding") == [i, False, True, True]
                assert b['player']['active'] and b['player']['turn'] == turn
                check_same(f't{turn} seat {i}', a, b)
                views.append(a)
            return views

        def quiet():
            assert not select.select(gates+turns, [], [], .07)[0]

        def clear():
            for g in cores:
                clear_archives(g)

        def compare_sdk():
            counts = []
            for i, g in enumerate(clients):
                a, b = archives(server, i, sequence, True), archives(g, i, sequence)
                assert a == b, (turn, sequence, i, list(a), list(b))
                counts.append(sum(len(raw)//2 for raw in a.values()))
            return counts

        def held(i):
            packet, src = read(gates[i])
            assert src == peers[i] and packet[:3] == [sequence, turn, i]
            return packet

        def commit(order, command, earlier=False):
            nonlocal sequence
            if command:
                clear()
                server.duel_order(command, turn, False)
            for i, gate in enumerate(gates):
                packet = order + ([sequence+1] if earlier and i != order[2] else [])
                send(gate, peers[i], packet)
            sequence += 1
            acknowledged()
            compare()
            print(sequence-1, command or "move", compare_sdk())

        def unit(i, kind, mission):
            actor = next(u for u in compare()[i]["player"]["units"] if u['type'] == kind)
            command = f"duel view action {actor['id']} {mission}"
            observed = clients[i].send(command)
            packet = held(i)
            assert packet == [sequence, turn, i, actor['id'], mission, actor['x'], actor['y'], 0, 0]
            assert observed == dict(sent=0, order=packet[1:])
            return packet

        def action(i, mission):
            name, kind = ("found", "UNIT_SETTLER") if mission == 21 else ("skip", "UNIT_WARRIOR")
            order = unit(i, kind, mission)
            commit(order, f'duel {name} {i} {order[3]} {order[5]} {order[6]}')

        def movement(i):
            choice = clients[i].send('duel choices')[0]
            result = clients[i].send('duel click {unit} {toX} {toY}'.format(**choice))
            order = held(i)
            assert order == [sequence, *result["order"]] and not result["sent"]
            return order

        def accept_move(order):
            clear()
            order[0] = sequence
            steps = server.send(f'duel judge {sequence} ' + ' '.join(map(str, order[1:])))['accepted']
            server.send('duel state')
            assert len(steps) == 1 and steps[0][:5] == order[2:7]
            commit(order + steps[0][5:], None)

        def end(i):
            assert server.send(f'duel view can end {i}')
            if i:
                assert clients[i].send("duel view alternate") == [turn+1, turn, i, 13]
            else:
                clients[i].send("end")
            packet, source = read(turns[i])
            assert packet[:3] == [turn+1, turn, i] and packet[3] in (13, 15)
            return packet, source

        def shared_opening():
            before = compare()
            for i, client in enumerate(clients):
                early_actions(client, i)
                for field, value in ((0, sequence + 1), (1, turn - 1), (2, 1 - i), (5, -1), (6, 1)):
                    wrong = [sequence, turn, i, -12, 1, 0, 0, 0, 0]
                    wrong[field] = value
                    send(gates[i], peers[i], wrong)
            quiet()
            # Both game clocks have the same QPC epoch as perf_counter on Windows.
            target = time.perf_counter_ns() // 1_000_000 + 400
            low, high = struct.unpack("<ii", struct.pack("<q", target))
            for i in (first, 1-first):
                request = [sequence, turn, i, -12, low, high, 0, 0, 0]
                for _ in range(2):
                    send(gates[i], peers[i], request)
                    assert held(i) == request
                send(gates[i], peers[i], [sequence, turn, i, -12, 1, 0, 0, 0, 0])
                early_actions(clients[i], i)
            assert time.perf_counter() * 1000 < target
            time.sleep(max(0, target / 1000 - time.perf_counter()))
            quiet()  # clicks made during loading have no priority at opening
            assert all(client.send("duel view ready") for client in clients)
            assert compare() == before
            print("Both players waited for turn", turn, "without prequeued inputs")

        shared_opening()
        for i, cmd in enumerate(orders_for_turn(compare(), 0)[:-3]):
            clients[i].duel_order(cmd, 0, False)
            order = held(i)
            assert order[3:5] == [-2, 1171]
            commit(order, cmd)
        for i in (0, 1):
            action(i, 21)
            assert clients[i].send("duel view native") == [False, 0]
            quiet()
            choice = next(row for row in clients[i].send("duel view production") if row["name"]=="UNIT_WARRIOR")
            if i == first:
                # A late join while the capital awaits choices. The popup and
                # tech screen can be visible before any shared start arrives.
                state = server.send("seat save")
                with ExitStack() as trial:
                    gate, turn_socket = channel(), channel()
                    fresh = attach(trial, folder / "city", gate, turn_socket, i, rng=state["seed"])
                    assert fresh.send("duel view binding") == [i, False, True, True]
                    initial_registration(gate, sequence, turn, i)
                    assert not fresh.send("duel view livepopup {city} {kind} {item}".format(**choice))
                    tech = min(fresh.send("duel view research"))
                    assert not fresh.send(f"duel view science popup {tech}")
                    assert not select.select([gate, turn_socket], [], [], .1)[0]
                    observed = fresh.send(f"duel view {i}")
                    assert observed["city"]["queue"] == 0 and observed["tech"] == -1
            fields = clients[i].send('duel view livepopup {city} {kind} {item}'.format(**choice))
            order = held(i)
            assert order == [sequence, *fields]
            commit(order, f'duel produce {i} {choice["city"]} train {choice["item"]}')
            tech = min(clients[i].send('duel view research'))
            screen = "popup" if i == 0 else "tree"
            fields = clients[i].send(f"duel view science {screen} {tech}")
            order = held(i)
            assert order == [sequence, turn, i, -4, tech, 0, 0, 0, 0] == [sequence, *fields]
            commit(order, f"duel research {i} {tech}")

        second = 1-first

        def refusal(seat, request, source, release):
            assert clients[seat].send("duel view ending") == request
            for idx, invalid in enumerate((turn+2, turn+1, 1-seat, 13 if request[3] == 15 else 15)):
                wrong = request.copy()
                wrong[idx] = invalid
                send(turns[seat], source, wrong + [0])
            quiet()
            assert clients[seat].send("duel view ending") == request
            send(turns[seat], source, request + [0])
            quiet()
            assert clients[seat].send("duel view ending") == ([] if release else request)
            compare()

        # The force control can reach the server before the warrior acts.
        # Once declined, even a delayed grant cannot resurrect that input.
        time.sleep(.10)
        force = clients[first].send("duel view force")
        assert force == [turn+1, turn, first, 15], force
        early, early_addr = read(turns[first])
        assert early == force
        refusal(first, early, early_addr, True)
        send(turns[first], early_addr, [*early, 1])
        quiet()
        action(first, 4)
        time.sleep(.10)
        req, addr = end(first)
        assert req[3] == 13, req
        # Retry the same normal click after an authority rejection.
        refusal(first, req, addr, True)
        assert end(first) == (req, addr)
        # The other seat can still act. This selection is already in flight
        # when the earlier completion is journaled.
        inflight = movement(second)
        done = [sequence, turn, first, -5, req[3], 0, 0, 0, 0]
        for idx, value in ((0, sequence+1), (1, turn+1), (4, 14), (5, 1), (8, 1)):
            wrong = done.copy()
            wrong[idx] = value
            send(gates[first], peers[first], wrong)
        send(gates[second], peers[second], done)  # no next tag, so must not consume held move
        quiet()
        if first == 0:
            send(turns[first], addr, req)
            send(turns[first], addr, [*req, 0])
            quiet()
            clients[first].send("end")
            quiet()
        commit(done, f'duel complete {first}', True)
        if first == 1:
            refusal(first, req, addr, False)
            send(turns[first], addr, req)
        # Repeated control and stale packets do not create additional actions.
        clients[first].send('end')
        send(gates[first], peers[first], done)
        quiet()
        accept_move(inflight)
        if not server.send(f'duel view can end {second}'):
            action(second, 4)
        time.sleep(.10)
        if restart:
            # Restart both processes from one authoritative mid-turn save.
            # Cover each completed bit. In the second case the remaining
            # player has clicked End Turn and is awaiting verification.
            pending = first == 1
            if pending:
                end(second)
            games.close()
            saved = server.send("seat save")
            for i in (first, second):
                peers[i] = None
                clients[i] = attach(games, folder / f"new-{i}", gates[i], turns[i], i, rng=saved["seed"],
                                    completed=1 << first, pending=int(pending and i == second))
                assert clients[i].send("duel view binding") == [i, False, True, True]
            cores = [server, *clients]
            acknowledged()
            req, addr = read(turns[first])
            assert req == [turn+1, turn, first, 13]
            if pending:
                req2, addr2 = read(turns[second])
                assert req2 == [turn+1, turn, second, 13]
            for i in (0, 1):
                assert not clients[i].send("duel view early")
                assert clients[i].send("duel view ending") == (req2 if pending and i == second else [])
                # A replay of the first completion at a fresh sequence must
                # be ignored even when it arrives before a paired grant.
                send(gates[i], peers[i], [sequence, turn, first, -5, 13, 0, 0, 0, 0])
            send(turns[first], addr, [*req, 0])
            quiet()
            compare()
            if not pending:
                opened = [sequence, turn, second, -12, 1, 0, 0, 0, 0]
                send(gates[second], peers[second], opened)
                assert held(second) == opened
                assert clients[second].send("duel view ready")
                req2, addr2 = end(second)
            print("Restored completion", first, "and", "held" if pending else "playable", second)
        else:
            req2, addr2 = end(second)
        last = [sequence, turn, second, -5, req2[3], 0, 0, 0, 0]
        send(turns[first], addr, [*req, 1])
        send(turns[second], addr2, [*req2, 1])  # no four-word acceptance on this client
        time.sleep(.1)
        compare()
        clear()
        server.duel_order(f'duel complete {second}', 0, True)
        for i, gate in enumerate(gates):
            send(gate, peers[i], last)
        sequence += 1
        acknowledged()
        turn += 1
        acknowledged()
        for g in clients:
            for _ in range(1000):
                if g.send('duel state') == dict(turn=turn, active=[True, True]):
                    break
            else:
                raise AssertionError('no human turn')
        send(turns[first], addr, [*req, 1])
        send(turns[second], addr2, req2)
        send(turns[second], addr2, [*req2, 0])
        quiet()
        views = compare()
        print("turn", turn, "sequence", sequence, "SDK bytes", compare_sdk(), "seed", views[0]['seed'])
        shared_opening()
        accept_move(movement(first))
        print("PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    args = parser.parse_args()
    for first in (0, 1):
        play(args.stage.resolve(), first, controls=first == 0)
        play(args.stage.resolve(), first, controls=False, restart=True)
