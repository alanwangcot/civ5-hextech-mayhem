# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""CHM's stock CHMDraft send and result callbacks, a server and two real SDK seats."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import select
import socket
import struct
import tempfile

from peer import Peer
from run import DLL, ROOT


class DraftClient(Peer):
    def _launch(self, args, settings):
        source = (ROOT / "ui/CHMDraft.lua").read_text(encoding="utf-8-sig")
        send = source[source.index("local function sendDraft("):source.index("-- Own the three pairs")]
        events = source[source.index("GameEvents.ChmCommandResult.Add("):source.index("Controls.Close:RegisterCallback(")]
        with (self.run / "peer.lua").open("a", encoding="utf-8") as f:
            f.write("""
do
local PICK, REROLL = 1171, 1172
local actor, pending, notice, focusUnit, displayed
local draftLocks, received = {}, {}
local currentTab, active = "draft", {}
local Controls = {Shade = {IsHidden = function() return false end}}
local sounds = {}
local Events = { GameplayAlertMessage = function() end, AudioPlay2DSound = function(sound) sounds[#sounds+1] = sound end }
local function name(card) return tostring(card) end
local function ui(key) return key end
local function updateLauncher() end
local function draw() end
local function hide() end
local function waitingForCity(card) return false end
""" + send + events + """
GameEvents.ChmCommandResult.Add(function(owner, command, round, slot, revision, last, accepted)
    received[#received+1] = string.format("[%d,%d,%d,%d,%d,%d,%s]", owner, command, round, slot, revision, last, tostring(accepted))
end)
local duel = DuelRequest
function DuelRequest(text, state)
    -- The headless host advances a frame before non-view requests. Exercise
    -- the real movement callback here before the very first such frame.
    local move = text:match("^duel view raw (.+)$")
    if move then return duel("duel " .. move, state) end
    if not text:match("^duel view hand") then return duel(text, state) end
    actor = Game.GetActivePlayer()
    local hand = Game.ChmGetDraft(actor, true)
    local action, slot = text:match("^duel view hand (%a+) ([123])$")
    slot = tonumber(slot)
    if action == "busy" then return tostring(Game.ChmSubmitPick(hand.round, slot, hand.revision)) end
    if action == "previous" then
        sendDraft(slot, false, assert(displayed))
    elseif action then
        displayed = hand
        sendDraft(slot, action == "reroll", displayed)
    end
    return string.format('{"pending":%s,"events":[%s],"notice":"%s","sounds":%d}',
                         tostring(pending ~= nil), table.concat(received, ","), notice or "", #sounds)
end
end
""")
        super()._launch(args, settings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    stage = parser.parse_args().stage.resolve()
    save = stage / "seed/saves/Probe.Civ5Save"
    run = Path(tempfile.mkdtemp(prefix="draft-gate-", dir=stage))
    print(run, flush=True)

    def walk(client):
        choice = client.send("duel view raw choices")[0]
        return client.send("duel view raw click {unit} {toX} {toY}".format(**choice))

    # A configured seat without its port cannot silently use Firaxis's sender.
    unready = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="0", CHM_LIVE_SEQUENCE="1")
    with DraftClient(stage.parent, DLL, run / "offline", save, unready, "duel") as offline:
        before = offline.send("duel view 0")
        assert offline.send("duel view hand busy 2") is False
        assert walk(offline) == dict(sent=0, order=[])
        offline.send("duel state")
        assert offline.send("duel view 0") == before
        assert not offline.send("duel view hand")["events"]

    with ExitStack() as stack:
        server = stack.enter_context(Peer(stage.parent, DLL, run / "server", save,
                                          dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel"))
        clients, gates, records = [], [], []
        peers = [None, None]
        for seat in range(2):
            gate = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            gate.bind(("127.0.0.1", 0))
            gate.settimeout(4)
            gates.append(gate)
            env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT=str(seat), CHM_LIVE_SEQUENCE="1",
                       CHM_PROBE_GATE_PORT=str(gate.getsockname()[1]))
            clients.append(stack.enter_context(DraftClient(stage.parent, DLL, run / str(seat), save, env, "duel")))

        def read(seat):
            raw, address = gates[seat].recvfrom(128)
            if peers[seat] is None:
                peers[seat] = address
            assert address == peers[seat]
            return list(struct.unpack("<9i", raw))

        def ack(seat, sequence):
            assert read(seat) == [sequence, 0, seat, -1, -1, 0, 0, 0, 0]

        def send(seat, packet):
            gates[seat].sendto(struct.pack(f"<{len(packet)}i", *packet), peers[seat])

        def frame(seat):
            clients[seat].send("duel state")

        def quiet():
            assert not select.select(gates, [], [], .03)[0]

        def views():
            observed = [client.send(f"duel view {seat}") for seat, client in enumerate(clients)]
            assert observed == [server.send(f"duel view {seat}") for seat in range(2)]
            return observed

        def ui(seat, action=""):
            return clients[seat].send("duel view hand" + (" " + action if action else ""))

        def hold(seat, sequence, action, slot=None):
            before = views()
            if action == "move":
                held = walk(clients[seat])
                assert not held["sent"]
                expected = [sequence, *held["order"]]
            else:
                hand = before[seat]["player"]["draft"]
                if slot is None:
                    slot = next(i for i, (_, used) in enumerate(hand["slots"], 1) if not used)
                stats = ui(seat)
                pending = ui(seat, f"{action} {slot}")
                assert pending == dict(stats, pending=True, notice="")
                assert ui(seat, "pick 3") == pending
                command = 1171 if action == "pick" else 1172
                expected = [sequence, 0, seat, -2, command, hand["round"], slot, hand["revision"], 0]
            if sequence == 1:
                ack(seat, sequence)
            packet = read(seat)
            assert packet == expected
            assert ui(seat, "busy 2") is False
            quiet()
            assert views() == before
            return packet

        def settle(packet, prior=False, accept=True):
            n, turn, owner, unit, command, x, y, flags, shift = packet
            stats = [ui(i) for i in range(2)]
            hand = views()[owner]["player"]["draft"]
            if not accept:
                receipt = [n, turn, -1, 0, 0, 0, 0, 0, 0]
            elif unit == -2:
                action = "pick" if command == 1171 else "reroll"
                server.duel_order(f"duel draft {owner} {action} {x} {y} {flags}", turn, False)
                receipt = packet
            else:
                step, = server.send("duel judge " + " ".join(map(str, packet)))["accepted"]
                assert step[:5] == packet[2:7]
                server.send("duel state")
                receipt = packet + step[5:]
            for i in range(2):
                reply = receipt + ([n + 1] if prior and i != owner else [])
                send(i, reply)
                frame(i)
                ack(i, n + 1)
                send(i, reply)  # A duplicated receipt cannot cause a second UI result or grant.
                frame(i)
            quiet()
            current = views()
            now = [ui(i) for i in range(2)]
            assert now[1 - owner] == stats[1 - owner]
            if unit != -2:
                assert now == stats
            else:
                result = now[owner]
                event = [owner, command, x, y, flags, shift, accept]
                assert result["events"] == stats[owner]["events"] + [event]
                assert not result["pending"] and result["sounds"] == stats[owner]["sounds"] + int(accept)
                after = current[owner]["player"]["draft"]
                if not accept:
                    assert after == hand and result["notice"] == "REJECTED"
                else:
                    assert after["revision"] == hand["revision"] + 1
                    if command == 1172:
                        assert after["slots"][y - 1][1] and result["notice"] == "REROLLED"
                    else:
                        assert after["locked"] == hand["slots"][y - 1][0]
            records.append(dict(packet=packet, receipt=receipt, prior=prior, views=current, ui=now))
            (run / "results.json").write_text(json.dumps(records, indent=2))

        # The first two clicks precede either client's first simulation frame.
        first = hold(0, 1, "reroll")
        hold(1, 1, "move")
        for field, value in ((0, 2), (1, 1), (3, -1), (4, 1173), (5, 2),
                             (6, first[6] % 3 + 1), (7, first[7] + 1), (8, 1)):
            invalid = first.copy()
            invalid[field] = value
            send(0, invalid)
        frame(0)
        quiet()
        assert ui(0)["pending"] and not ui(0)["events"]
        settle(first, accept=False)

        # The earlier receipt retags a crossed local order without a second click.
        for n, lead, follow in ((2, (0, "reroll"), (1, "reroll")),
                                (4, (0, "reroll"), (1, "move")),
                                (6, (0, "move"), (1, "reroll")),
                                (8, (1, "pick", 1), (0, "pick", 2))):
            winner = hold(lead[0], n, *lead[1:])
            waiting = hold(follow[0], n, *follow[1:])
            settle(winner, prior=True)
            waiting[0] += 1
            settle(waiting)
        a, b = views()
        assert len(a["picks"]) == 2 and a["picks"] == b["picks"]
        print("PASS early clicks, crossed rerolls, moves and picks, refusals and duplicate receipts")


if __name__ == "__main__":
    main()
