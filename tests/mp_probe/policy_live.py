# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Play Quick Duel with two assigned local seats through normal BNW controls."""
import argparse
import asyncio
from contextlib import ExitStack
from io import BytesIO
import json
import mmap
import os
from pathlib import Path
import socket
import struct
import tempfile
import time
from unittest.mock import patch
from uuid import uuid4

from bound_journal import Client, initial_registration, read, send
from coordinator import Match, ms
from fields import archives, clear_archives
from peer import Peer
from run import BUILD, DLL
from scale import check_same


class Policies(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf-8") as f:
            f.write("""
do
local duel = DuelRequest
function DuelRequest(text, state)
    local who, uid = text:match("^duel view posture ([0-7]) (%d+)$")
    if who then
        local u = Players[tonumber(who)]:GetUnitByID(tonumber(uid))
        if not u then return "null" end
        return string.format('{"moves":%d,"hp":%d,"activity":%d,"fortified":%d,"waiting":%s,"ready":%s}',
            u:GetMoves(), u:GetCurrHitPoints(), u:GetActivityType(), u:GetFortifyTurns(),
            tostring(u:IsWaiting()), tostring(u:IsReadyToMove()))
    end

    local workerSeat,id,build,wx,wy = text:match("^duel view work (%d+) (%d+) (%d+) (%d+) (%d+)$")
    if workerSeat then
        local p = Map.GetPlot(tonumber(wx), tonumber(wy))
        local worker = Players[tonumber(workerSeat)]:GetUnitByID(tonumber(id))
        return string.format('{"x":%d,"y":%d,"moves":%d,"build":%d,"ready":%s,"progress":%d,"improvement":%d,"feature":%d,"clearing":%d,"route":%d,"plot":%d}',
            worker:GetX(), worker:GetY(), worker:GetMoves(), worker:GetBuildType(), tostring(worker:IsReadyToMove()),
            p:GetBuildProgress(tonumber(build)), p:GetImprovementType(), p:GetFeatureType(), p:GetBuildProgress(GameInfoTypes.BUILD_REMOVE_FOREST),
            p:GetRouteType(), p:GetPlotIndex())
    end
    local owner = text:match("^duel view civic ([0-7])$")
    if not owner then return duel(text, state) end
    local player = Players[tonumber(owner)]
    local branches, policies, choices, available = {}, {}, {}, {}
    for row in GameInfo.PolicyBranchTypes() do
        if player:IsPolicyBranchUnlocked(row.ID) then
            branches[#branches+1] = row.ID
        elseif not player:IsPolicyBranchBlocked(row.ID) and player:CanUnlockPolicyBranch(row.ID) then
            available[#available+1] = row.ID
        end
    end
    for row in GameInfo.Policies() do
        if player:HasPolicy(row.ID) then policies[#policies+1] = row.ID end
        if player:CanAdoptPolicy(row.ID) and not player:IsPolicyBlocked(row.ID) then
            choices[#choices+1] = row.ID
        end
    end
    local id = GameInfoTypes.POLICY_BRANCH_TRADITION
    local unlock = not player:IsPolicyBranchUnlocked(id) and player:CanUnlockPolicyBranch(id)
    return string.format('{"branches":[%s],"policies":[%s],"options":[%s],"available":[%s],"tradition":%d,"culture":%d,"cost":%d,"free":%d}',
        table.concat(branches, ","), table.concat(policies, ","), table.concat(choices, ","), table.concat(available, ","),
        unlock and id or -1, player:GetJONSCulture(), player:GetNextPolicyCost(), player:GetNumFreePolicies())
end
end
""")
        super()._launch(args, settings)


def popup(game, eui):
    if eui:
        src = (eui / "Improvements/SocialPolicyPopup.lua").read_bytes().decode("utf-8-sig", "replace")
        return """
local Network = Network
local GameInfoPolicies, GameInfoPolicyBranchTypes = GameInfo.Policies, GameInfo.PolicyBranchTypes
local GetActivePlayer = Game.GetActivePlayer
local UserInterfaceSettings = {PolicyConfirm=0}
local function MaybeClose() end
local function CloseSubPopups() end
""" + src[src.index("local function UpdatePolicies("):src.index("local function PolicyBranchPedia(")] + """
local function click(kind, id)
    if kind == "policy" then PolicySelect(id) else PolicyBranchSelect(id) end
end
"""
    src = (game / "Assets/DLC/Expansion2/UI/InGame/Popups/SocialPolicyPopup.lua").read_text(encoding="utf-8-sig")
    return """
local m_gPolicyID, m_gAdoptingPolicy
local PolicySelected, PolicyBranchSelected, OnYes
""" + src[src.index("function PolicySelected("):src.index("function OnPopupMessage(")] + (
        src[src.index("function OnYes("):src.index("Controls.Yes:RegisterCallback(")]) + """
local function click(kind, id)
    m_gPolicyID = nil
    if kind == "policy" then PolicySelected(id) else PolicyBranchSelected(id) end
    if m_gPolicyID then OnYes() end
end
"""


def unit_panel(game, eui):
    if eui:
        src = (eui / "UnitPanel/UnitPanel.lua").read_bytes().decode("utf-8-sig", "replace")
        return "local g_activePlayer\n" + src[src.index("local function OnUnitActionClicked("):src.index("Controls.CycleLeft:RegisterCallback(")]
    src = (game / "Assets/DLC/Expansion2/UI/InGame/WorldView/UnitPanel.lua").read_text(encoding="utf-8-sig")
    return "local bOkayToProcess, OnUnitActionClicked, g_activePlayer = true\n" + (
        src[src.index("function OnUnitActionClicked("):src.index("function OnActivePlayerTurnEnd(")])


class PolicyClient(Policies, Client):
    def __init__(self, *args, eui=None):
        self.eui = eui
        super().__init__(*args)

    def _launch(self, args, settings):
        binding = Path(__file__).with_name("PolicyInput.lua").read_text()
        game = Path(args[args.index("--game-dir") + 1])
        with (self.run / "peer.lua").open("a", encoding="utf-8") as f:
            f.write("""
do
local native = 0
local print = function() end
local Network = {SendUpdatePolicies = function() native = native + 1 end}
local Events = {AudioPlay2DSound=function() end}
local Controls = {PolicyConfirm={SetHide=function() end}, BGBlock={SetHide=function() end}}
""" + binding + popup(game, self.eui) + unit_panel(game, self.eui) + """
local duel = DuelRequest
function DuelRequest(text, state)
    local raw = text:match("^duel view inject (.+)$")
    if raw then
        local args = {}
        for n in raw:gmatch("%d+") do args[#args+1] = tonumber(n) end
        return tostring(Game.ChmProbeBuildOrder(unpack(args)))
    end
    local id, build = text:match("^duel view improve (%d+) (%d+)$")
    local action
    if id then action = GameInfo.Builds[tonumber(build)].Type
    else id, action = text:match("^duel view posture (%d+) ([%u_]+)$") end
    if id then
        g_activePlayer = Players[Game.GetActivePlayer()]
        assert(ProbeSelect(tonumber(id)))
        for index, info in pairs(GameInfoActions) do
            if info.Type == action then
                OnUnitActionClicked(index)
                local held = {Game.ChmProbeOrder(Game.GetActivePlayer())}
                return string.format('{"sent":%d,"order":[%s]}', ProbeNativeSends(), table.concat(held, ","))
            end
        end
        error("Missing unit action " .. action)
    end
    local find = text:match("^duel view neighbor (%d+)$")
    if find then
        local owner = Game.GetActivePlayer()
        local u = assert(Players[owner]:GetUnitByID(tonumber(find)))
        local choices = {}
        for _, build in ipairs({GameInfoTypes.BUILD_FARM, GameInfoTypes.BUILD_MINE}) do
            for d = 0, 5 do
                local p = Map.PlotDirection(u:GetX(), u:GetY(), d)
                if p and p:GetOwner() == owner and not p:IsCity() and not p:IsWater() and not p:IsUnit()
                    and p:GetImprovementType() == -1 and (p:GetFeatureType() == -1 or p:GetFeatureType() == GameInfoTypes.FEATURE_FOREST)
                    and u:CanMoveThrough(p) and u:CanBuild(p, build) then
                    choices[#choices+1] = string.format('[%d,%d,%d,%d]', build, p:GetX(), p:GetY(),
                        GameInfoTypes[GameInfo.Builds[build].ImprovementType])
                end
            end
        end
        return "[" .. table.concat(choices, ",") .. "]"
    end
    local kind, item = text:match("^duel view choose (%a+) (%d+)$")
    if kind then
        if kind == "remove" then Network.SendUpdatePolicies(tonumber(item), true, false)
        elseif kind == "raw" then Network.SendUpdatePolicies(tonumber(item), false, true)
        else click(kind, tonumber(item)) end
        assert(native == 0)
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
    if text == "duel view endnow" then
        Game.DoControl(GameInfoTypes.CONTROL_ENDTURN)
        return "[" .. table.concat({Game.ChmProbeTurnOrder()}, ",") .. "]"
    end
    if text == "duel view needs" then
        local player = Players[Game.GetActivePlayer()]
        local ready, walks = {}, 0
        for unit in player:Units() do
            if unit:IsReadyToMove() then ready[#ready+1] = unit:GetID() end
            if Game.ChmProbeAutoOrder(player:GetID(), unit:GetID()) then walks = walks + 1 end
        end
        return string.format('{"blocker":%d,"ready":[%s],"walks":%d,"policy":%s,"cost":%d,"free":%d,"pantheon":%s}',
            player:GetEndTurnBlockingType(), table.concat(ready, ","), walks,
            tostring(player:GetEndTurnBlockingType() == EndTurnBlockingTypes.ENDTURN_BLOCKING_POLICY),
            player:GetNextPolicyCost(), player:GetNumFreePolicies(), tostring(player:CanCreatePantheon(true)))
    end
    return duel(text, state)
end
end
""")
        super()._launch(args, settings)


def play(stage, eui=None, turns=30):
    host, original = stage.parent, stage / "seed/saves/Probe.Civ5Save"
    folder = Path(tempfile.mkdtemp(prefix="policy-", dir=BUILD))
    print(folder)
    room = uuid4().hex
    with ExitStack() as stack:
        def channel():
            sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            sock.bind(("127.0.0.1", 0))
            sock.settimeout(5)
            return sock

        def launch(run, script, save, settings):
            return Policies(host, DLL, run / "server", save, dict(settings, CHM_TEST_MP="1"), script)

        def referee(recover=False):
            m = Match(launch, original)
            stack.callback(m.log.close)
            stack.enter_context(m.resources)
            if recover:
                m.recover()
            else:
                m.start("duel")
            m.joined.update((0, 1))
            return m

        stack.enter_context(patch.dict(os.environ, RUNTIME_DIRECTORY=str(folder), CHM_TEST_ROOM=room))
        stack.enter_context(patch.object(tempfile, "tempdir", str(folder)))
        match = referee()
        server = match.game
        seed = server.send("seat save")["seed"]
        replica = server.run / "saves/Client.Civ5Save"
        gates, ends, clients, peers = [], [], [], [None, None]
        sequence, turn = 1, 0

        def register():
            for i, gate in enumerate(gates):
                if peers[i] is None:
                    peers[i] = initial_registration(gate, sequence, turn, i)
                    continue
                packet, addr = read(gate)
                assert packet == [sequence, turn, i, -1, -1, 0, 0, 0, 0] and addr == peers[i], packet

        for i in (0, 1):
            gate, end = channel(), channel()
            g = stack.enter_context(PolicyClient(host, DLL, folder / str(i), replica,
                                                dict(CHM_TEST_LIVE_FRAMES="1"), "duel", eui=eui if i else None))
            packet = struct.pack("<5iI32s2i", i, sequence, gate.getsockname()[1], end.getsockname()[1],
                                 0, seed, room.encode("ascii"), 0, 0)
            assigned = stack.enter_context(mmap.mmap(-1, len(packet), tagname=fr"Local\CHM.Seat.{g.p.pid}"))
            assigned.write(packet)
            assert g.send("duel view binding") == [i, False, True, True]
            gates.append(gate)
            ends.append(end)
            clients.append(g)
        register()

        def compare():
            views = []
            for i, g in enumerate(clients):
                a, b = (target.send(f"duel view {i}") for target in (server, g))
                assert a["player"]["net"]
                assert b["player"]["active"] and b["player"]["turn"] == turn
                check_same(f"t{turn} s{sequence} seat {i}", a, b)
                views.append(a)
            return views

        def clear():
            for core in (server, *clients):
                clear_archives(core)

        def sdk():
            counts = []
            for i, client in enumerate(clients):
                authority = archives(server, i, sequence, server=True)
                local = archives(client, i, sequence)
                assert authority == local, (turn, sequence, i, list(authority), list(local))
                counts.append(sum(len(s) // 2 for s in authority.values()))
            return counts

        def journal(order):
            nonlocal sequence
            for i, gate in enumerate(gates):
                send(gate, peers[i], order)
            sequence += 1
            register()

        def issue(i, command, **fields):
            match.clients = {seat: BytesIO() for seat in (0, 1)}
            match.duel(i, dict(turn=turn, **fields))
            results = [stream.getvalue() for stream in match.clients.values()]
            if command is None:
                assert not results[1-i] and json.loads(results[i]) == dict(
                    rejected=True, room=room, turn=turn, sequence=sequence-1), results
                assert match.sequence == sequence - 1
                return
            assert results[0] == results[1], (command, results)
            result = json.loads(results[0])
            if result.get("held"):
                assert match.held == i and fields == dict(action="complete")
                for seat, client in enumerate(clients):
                    observed = client.send(f"duel view {seat}")
                    request = dict(sequence=match.sequence, observed=observed)
                    assert match.compare(seat, request) == dict(matched=True)
                    match.verified.add(seat)
                return issue(i, command, **fields)
            assert result["sequence"] == sequence and result["command"] == command, result

        def submit(i, command, expected, **fields):
            order, addr = read(gates[i])
            assert addr == peers[i] and order == [sequence, turn, i, *expected], order
            clear()
            issue(i, command, **fields)
            journal(order)
            compare()
            print(turn, sequence-1, command, sdk())

        def action(i, mission, unit):
            observed = clients[i].send(f"duel view action {unit['id']} {mission}")
            assert observed["order"], (turn, i, unit, clients[i].send("duel view needs"))
            kind = "found" if mission == 21 else "skip"
            command = f"duel {kind} {i} {unit['id']} {unit['x']} {unit['y']}"
            submit(i, command, [unit["id"], mission, unit["x"], unit["y"], 0, 0],
                   action=kind, unit=unit["id"], target=[unit["x"], unit["y"]])

        worksites = {}
        completed = {}

        def work(i):
            unit, build, x, y, improvement = worksites[i]
            cmd = f"duel view work {i} {unit} {build} {x} {y}"
            actual = [g.send(cmd) for g in (server, *clients)]
            assert actual[0] == actual[1] == actual[2], actual
            if actual[0]["improvement"] == improvement:
                completed.setdefault(i, turn)
            return actual[0]

        async def move_unit(i, uid, x, y):
            clear()
            result = clients[i].send(f"duel click {uid} {x} {y}")
            packet, addr = read(gates[i])
            assert addr == peers[i] and result == dict(sent=0, order=packet[1:])
            assert packet == [sequence, turn, i, uid, 0, x, y, 0, 0], packet
            stamp = ms()
            match.clients = {k: BytesIO() for k in (0, 1)}
            match.submit(i, dict(sequence=sequence, stamp=stamp, order=packet[1:]), stamp)
            for _ in range(200):
                if match.window is None:
                    break
                await asyncio.sleep(.01)
            assert match.window is None
            result = json.loads(match.clients[i].getvalue())
            fields = list(map(int, result["command"].split()[3:]))
            assert fields[:5] == [i, uid, 0, x, y] and fields[5:7] == [x, y], result
            journal(packet + fields[5:])
            compare()
            print("Move", i, uid, x, y, sdk())

        def improve(i, worker):
            uid = worker["id"]
            if i not in worksites:
                choices = clients[i].send(f"duel view neighbor {uid}")
                assert choices
                build, x, y, improvement = choices[0]
                worksites[i] = uid, build, x, y, improvement
                asyncio.run(move_unit(i, uid, x, y))
            if uid != worksites[i][0]:
                return False
            _, build, x, y, improvement = worksites[i]
            before = work(i)
            if before["improvement"] == improvement:
                return False
            if not before["ready"]:
                return True
            command = f"duel build {i} {uid} {build} {x} {y}"
            request = dict(action="build", unit=uid, item=build, target=[x, y])
            assert not clients[i].send(f"duel view inject {i} {uid} {build} {x} {y}")
            issue(1-i, None, **request)
            for invalid in (dict(target=[x+1, y]), dict(item=2147483647), dict(item=-1),
                            dict(item=12), dict(unit=16385), dict(target=[x])):
                issue(i, None, **dict(request, **invalid))

            # The first click receives an exact refusal. A mismatch must not
            # clear the selection or let a different plot be improved.
            choice = [uid, 33, x, y, build, 0]
            click = f"duel view improve {uid} {build}"
            expected = dict(sent=0, order=[turn, i, *choice])
            assert clients[i].send(click) == expected
            packet, addr = read(gates[i])
            assert packet == [sequence, *expected["order"]] and addr == peers[i]
            wrong = packet.copy()
            wrong[5] += 1
            send(gates[i], addr, [*wrong, 0])
            for k in (0, 1):
                send(gates[k], peers[k], wrong)
            send(gates[i], addr, [*packet, 0])
            assert read(gates[i]) == ([sequence, turn, i, -1, -1, 0, 0, 0, 0], addr)
            assert work(i) == before
            assert clients[i].send(click) == expected
            assert work(i) == before
            submit(i, command, choice, **request)
            after = work(i)
            assert (after["progress"] > before["progress"] or after["clearing"] > before["clearing"]
                    or after["improvement"] == improvement)
            issue(i, None, **request)
            assert work(i) == after
            return True

        for turn in range(turns):
            if turn in (13, 25):
                # Reload just the referee. Replay policy choices or partially
                # finished worker orders and compare with both running clients.
                match.resources.close()
                match = referee(recover=True)
                server = match.game
                assert match.recovery["turn"] == turn // 10 * 10 and match.recovery["replayed"] > 0
                assert match.sequence == sequence-1 and match.turn == turn
                compare()
                for i in (0, 1):
                    expected = server.send(f"duel view civic {i}")
                    assert all(g.send(f"duel view civic {i}") == expected for g in clients)
                for i in worksites:
                    work(i)
            for i, gate in enumerate(gates):
                assert not clients[i].send("duel view choose raw 0")
                opened = [sequence, turn, i, -12, 1, 0, 0, 0, 0]
                send(gate, peers[i], opened)
                assert read(gate) == (opened, peers[i])
            first = turn % 2
            order = (first, 1-first)
            for i in order:
                g = clients[i]
                view = compare()[i]
                player = view["player"]
                print("T", turn, i, "culture", view["culture"], "tech", view["tech"], "needs", g.send("duel view needs"))
                hand = player["draft"]
                if hand and not hand["locked"]:
                    slot = 2-i
                    cmd = f"duel draft {i} pick {hand['round']} {slot} {hand['revision']}"
                    g.duel_order(cmd, turn, False)
                    submit(i, cmd, [-2, 1171, hand["round"], slot, hand["revision"], 0],
                           action="pick", round=hand["round"], slot=slot, revision=hand["revision"])
                if turn == 0:
                    action(i, 21, next(u for u in player["units"] if u["type"] == "UNIT_SETTLER"))
                choices = g.send("duel view production")
                if choices:
                    priority = ("BUILDING_MONUMENT", "BUILDING_GRANARY", "BUILDING_LIBRARY", "UNIT_WORKER")
                    row = next(r for name in priority for r in choices if r["name"] == name)
                    print("production", row)
                    result = g.send("duel view livepopup {city} {kind} {item}".format(**row))
                    assert result
                    cmd = f"duel produce {i} {row['city']} {row['kind']} {row['item']}"
                    submit(i, cmd, [-3, int(row["kind"] == "construct"), row["city"], row["item"], 0, 0],
                           action="produce", city=row["city"], item=row["item"], kind=row["kind"])
                choices = g.send("duel view research")
                if choices:
                    item = min(choices)
                    assert g.send(f"duel view science popup {item}")
                    submit(i, f"duel research {i} {item}", [-4, item, 0, 0, 0, 0], action="research", item=item)
                state = g.send(f"duel view civic {i}")
                if turn == 0:
                    for kind, item in (("branch", 0), ("branch", 2147483647), ("branch", -1),
                                       ("policy", 7), ("policy", True), ("remove", 6)):
                        issue(i, None, action="policy", kind=kind, item=item)
                if state["options"] or state["tradition"] >= 0:
                    if state["options"]:
                        kind, item = "policy", min(state["options"])
                    else:
                        kind, item = "branch", state["tradition"]
                    assert not g.send(f"duel view choose remove {item}")
                    click = g.send(f"duel view choose {kind} {item}")
                    assert click == [turn, i, -14, int(kind == "policy"), item, 0, 0, 0], click
                    assert g.send(f"duel view civic {i}") == state
                    cmd = f"duel policy {i} {kind} {item}"
                    submit(i, cmd, [-14, int(kind == "policy"), item, 0, 0, 0],
                           action="policy", kind=kind, item=item)
                    after = server.send(f"duel view civic {i}")
                    assert item in after["policies" if kind == "policy" else "branches"]
                    assert all(core.send(f"duel view civic {i}") == after for core in clients)
                    issue(i, None, action="policy", kind=kind, item=item)
                    assert not g.send(f"duel view choose {kind} {item}")
                    print("POLICY", turn, i, state, after)
                for uid in g.send("duel view needs")["ready"]:
                    if uid not in g.send("duel view needs")["ready"]:
                        continue
                    actor = next(u for u in compare()[i]["player"]["units"] if u["id"] == uid)
                    if actor["type"] == "UNIT_WORKER" and improve(i, actor):
                        continue
                    action(i, 4, actor)

            time.sleep(.05)
            receipts = {}
            for i in order:
                client = clients[i]
                needs = client.send("duel view needs")
                assert server.send(f"duel view can end {i}"), (turn, i, needs)
                click = client.send("duel view endnow")
                assert click == [turn+1, turn, i, 13], (turn, i, click, needs)
                receipt, addr = read(ends[i])
                assert receipt == click
                receipts[i] = (receipt, addr)
                last = i != first
                clear()
                issue(i, f"duel complete {i}", action="complete")
                journal([sequence, turn, i, -5, 13, 0, 0, 0, 0])
                if not last:
                    send(ends[i], addr, receipt)
                    compare()
            for i in order:
                receipt, addr = receipts[i]
                send(ends[i], addr, [*receipt, 1])
            turn += 1
            register()
            compare()
            print("turn", turn, "sequence", sequence, "SDK", sdk())
            for i in worksites:
                print("Worker", turn, i, work(i))
        assert completed.keys() == {0, 1}, completed
        print("Finished improvements", completed)
        history = match.history(0)
        assert len(history) == sequence - 1
        commands = [entry["command"] for entry in history]
        for seat in (0, 1):
            assert f"duel policy {seat} branch 0" in commands
            assert f"duel policy {seat} policy 7" in commands
            assert any(cmd.startswith(f"duel draft {seat} pick 2 ") for cmd in commands)
            assert any(cmd.startswith(f"duel draft {seat} pick 3 ") for cmd in commands)
            assert sum(cmd.startswith(f"duel build {seat} ") for cmd in commands) == 1
        print("PASS", turn, "turns", sequence-1, "commands")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--eui", type=Path)
    options = parser.parse_args()
    play(options.stage.resolve(), options.eui)
