# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""A natural S04 pick and use through CHMDraft, a referee and two assigned games."""
import argparse
from contextlib import ExitStack
from io import BytesIO
import json
import mmap
import os
from pathlib import Path
import select
import socket
import struct
import tempfile
from unittest.mock import patch
from uuid import uuid4

from bound_journal import initial_registration, read, send
from coordinator import Match
from fields import archives, clear_archives
from peer import Peer
from run import BUILD, DLL, ROOT


class CardGame(Peer):
    def _launch(self, args, settings):
        source = (ROOT / "ui/CHMDraft.lua").read_text(encoding="utf-8-sig")
        use = source[source.index("local function use("):source.index("-- End Turn can put")]
        events = source[source.index("GameEvents.ChmCommandResult.Add("):source.index("Controls.Close:RegisterCallback(")]
        with (self.run / "peer.lua").open("a", encoding="utf-8") as f:
            f.write("""
do
local PICK, REROLL, USE = 1171, 1172, 1173
local actor, pending, notice, focusUnit
local received = {}
local Controls = {Shade = {IsHidden = function() return true end}}
local Events = { GameplayAlertMessage = function() end }
local function ui(key) return key end
local function updateLauncher() end
local function updateCurtain() end
local function draw() end
""" + use + events + """
GameEvents.ChmCommandResult.Add(function(owner, command, card, target, option, revision, accepted)
    if command == USE then
        received[#received+1] = string.format("[%d,%d,%d,%d,%d,%d,%s]", owner, command, card, target,
            option, revision, tostring(accepted))
    end
end)
local duel = DuelRequest
function DuelRequest(text, state)
    if not text:match("^duel view boots") then return duel(text, state) end
    actor = Game.GetActivePlayer()
    local unit = Players[0]:GetUnitByID(16385)
    assert(unit and unit:GetUnitType() == GameInfoTypes.UNIT_WARRIOR)
    local target = unit:GetID()
    if text == "duel view boots click" then use(4,target,0,"Warrior",1) end
    if text == "duel view boots bypass" then return tostring(Game.ChmProbeUseOrder(0,4,target,0,0)) end
    if text == "duel view boots raw" then return tostring(Game.ChmSubmitUse(4,target,0,0)) end
    return string.format('{"pending":%s,"events":[%s],"notice":"%s","state":[%d,%d,%s,%d,%d]}',
        tostring(pending ~= nil), table.concat(received, ","), notice or "", Game.ChmGetUseRevision(0),
        Game.ChmGetRemaining(0,4), tostring(unit:IsHasPromotion(GameInfoTypes.PROMOTION_CHM_TRAILBLAZER)),
        unit:GetMoves(), unit:MaxMoves())
end
end
""")
        super()._launch(args, settings)


def seed_save(host, folder):
    spec = dict(map=dict(script="Assets/Maps/Continents.lua", size="WORLDSIZE_DUEL"),
                speed="GAMESPEED_QUICK", difficulty="HANDICAP_PRINCE",
                slots=[dict(slot=0, civ="CIVILIZATION_CARTHAGE"), dict(slot=1, civ="CIVILIZATION_ROME")],
                minorCivs=["MINOR_CIV_BRATISLAVA", "MINOR_CIV_BOGOTA", "MINOR_CIV_KYZYL", "MINOR_CIV_GENEVA"],
                seeds=dict(map=1750, sync=12074))
    with Peer(host, DLL, folder / "seed", env=dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"),
              scenario="duel", spec=spec) as seed:
        assert seed.send("duel view 0")["player"]["draft"]["slots"][1] == [4, False]
        (folder / "baseline.json").write_text(json.dumps(seed.send("state"), indent=2))
        return seed.send("save")


def play(host):
    folder = Path(tempfile.mkdtemp(prefix="activation-", dir=BUILD))
    room = uuid4().hex
    print(folder, flush=True)

    def launch(run, script, save, settings):
        return CardGame(host, DLL, run / "server", save, dict(settings, CHM_TEST_MP="1"), script)

    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, RUNTIME_DIRECTORY=str(folder), CHM_TEST_ROOM=room))
        stack.enter_context(patch.object(tempfile, "tempdir", str(folder)))
        match = Match(launch, seed_save(host, folder))
        stack.callback(match.log.close)
        stack.enter_context(match.resources)
        match.start("duel")
        server = match.game
        seed = server.send("seat save")["seed"]
        replica = server.run / "saves/Client.Civ5Save"
        match.joined = {0, 1}
        clients, gates, peers = [], [], []
        sequence = 1

        def channel():
            sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            sock.bind(("127.0.0.1", 0))
            sock.settimeout(3)
            return sock

        def register(i):
            if i == len(peers):
                peers.append(initial_registration(gates[i], sequence, 0, i))
                return
            packet, address = read(gates[i])
            assert address == peers[i] and packet == [sequence, 0, i, -1, -1, 0, 0, 0, 0], packet

        for i in range(2):
            gate, end = channel(), channel()
            gates.append(gate)
            g = stack.enter_context(CardGame(host, DLL, folder / str(i), replica,
                                             dict(CHM_TEST_LIVE_FRAMES="1"), "duel"))
            clients.append(g)
            packet = struct.pack("<5iI32s2i", i, sequence, gate.getsockname()[1], end.getsockname()[1],
                                 0, seed, room.encode("ascii"), 0, 0)
            mapping = stack.enter_context(mmap.mmap(-1, len(packet), tagname=fr"Local\CHM.Seat.{g.p.pid}"))
            mapping.write(packet)
            assert g.send(f"duel view {i}")["seat"] == i
            assert not g.send("duel view boots raw")
            register(i)
            opened = [sequence, 0, i, -12, 1, 0, 0, 0, 0]
            send(gate, peers[i], opened)
            assert read(gate) == (opened, peers[i])

        def request(i, command=None, **fields):
            match.clients = {seat: BytesIO() for seat in (0, 1)}
            match.duel(i, dict(turn=0, **fields))
            results = [stream.getvalue() for stream in match.clients.values()]
            if command is None:
                assert not results[1-i] and json.loads(results[i]) == dict(
                    rejected=True, room=room, turn=0, sequence=sequence-1), results
                assert match.sequence == sequence - 1
            else:
                assert results[0] == results[1]
                result = json.loads(results[0])
                assert result["sequence"] == sequence and result["command"] == command, result

        def standalone(order):
            nonlocal sequence
            for i in (0, 1):
                send(gates[i], peers[i], order)
            sequence += 1
            for i in (0, 1):
                register(i)

        clients[0].duel_order("duel draft 0 pick 1 2 3", 0, False)
        pick = [sequence, 0, 0, -2, 1171, 1, 2, 3, 0]
        assert read(gates[0]) == (pick, peers[0])
        request(0, "duel draft 0 pick 1 2 3", action="pick", round=1, slot=2, revision=3)
        standalone(pick)
        before, after = [0, 1, False, 120, 120], [1, 0, True, 180, 180]
        use = dict(action="use", card=4, target=16385, option=0, revision=0)

        def check(expected):
            for game in (server, *clients):
                observed = game.send("duel view boots")
                assert observed["state"] == expected, observed

        check(before)
        for game in clients:
            assert not game.send("duel view boots bypass")
        for invalid in (dict(card=1174), dict(card=True), dict(target=16384), dict(target=-1),
                        dict(target=2147483648), dict(option=None), dict(revision=1)):
            request(0, **dict(use, **invalid))
        request(1, **dict(use, owner=0))
        check(before)
        print("Unowned card, wrong target, revision, actor and invalid wire values refused")

        order = [sequence, 0, 0, -13, 4, 16385, 0, 0, 0]
        def click():
            state = clients[0].send("duel view boots click")
            assert state["pending"] and state["state"] == before, state
            assert read(gates[0]) == (order, peers[0])
            assert not clients[0].send("duel view boots raw")

        click()
        send(gates[0], peers[0], [*order[:5], 16384, *order[6:], 0])
        send(gates[0], peers[0], [*order[:5], 16384, *order[6:]])
        assert not select.select(gates, [], [], .08)[0]
        assert clients[0].send("duel view boots")["pending"]
        send(gates[0], peers[0], [*order, 0])
        register(0)
        rejected = [0, 1173, 4, 16385, 0, 0, False]
        assert clients[0].send("duel view boots") == dict(
            state=before, pending=False, notice="REJECTED", events=[rejected])
        check(before)
        for core in (server, *clients):
            clear_archives(core)
        click()
        request(0, "duel use 0 4 16385 0 0", **use)
        standalone(order)
        check(after)
        for i, g in enumerate(clients):
            assert archives(g, i, sequence) == archives(server, i, sequence, server=True)
            send(gates[i], peers[i], order)
        request(0, **use)
        request(0, **dict(use, revision=1))
        assert not select.select(gates, [], [], .08)[0]
        check(after)
        assert clients[0].send("duel view boots") == dict(
            state=after, pending=False, notice="BOOTS_EQUIPPED", events=[rejected, [*rejected[:-1], True]])
        assert not clients[1].send("duel view boots")["events"]
        assert len(match.history(0)) == 2
        match.resources.close()
        restored = Match(launch, match.seed)
        stack.callback(restored.log.close)
        stack.enter_context(restored.resources)
        restored.recover()
        assert restored.sequence == 2 and restored.recovery["replayed"] == 2
        assert restored.game.send("duel view boots")["state"] == after
        print("S04 applied once. Charge 1 -> 0, use revision 0 -> 1, warrior movement 120 -> 180.")
        print("Matched refusal, retry, duplicate, two SDK archives and referee journal replay passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--prepare", action="store_true", help="Only prepare the server seed for launcher_live_menu")
    options = parser.parse_args()
    work = options.stage.resolve().parent
    if options.prepare:
        dest = Path(tempfile.mkdtemp(prefix="card-", dir=work))
        seed_save(work, dest)
        print(dest)
    else:
        play(work)
