# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Run the staged tech popup and tree on two idle games, including a referee save."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import select
import socket
import struct
import tempfile

from peer import Peer
from run import DLL


def tree_callback(ui, eui):
    if not eui:
        source = (ui / "TechTree/TechTree.lua").read_text(encoding="utf-8-sig")
        return source[source.index("function TechSelected("):source.index("function AddTechButton(")]
    # EUI replaces both choosers with the tree. It captures the network
    # function once, after TechButtonInclude. Read only its ASCII callback.
    source = (eui / "TechTree/TechTree.lua").read_bytes()
    alias = source.index(b"local Network_SendResearch = Network.SendResearch")
    assert source.index(b'include "TechButtonInclude"') < alias
    return (source[alias:source.index(b"local Players = Players")].decode("ascii") + """
local GameInfoTechnologies = GameInfo.Technologies
local UserInterfaceSettings = {TechTreeAutoClose=1}
local g_popupInfoType = ButtonPopupTypes.BUTTONPOPUP_CHOOSETECH
local g_stealingTechTargetPlayer, g_stealingTechTargetPlayerID = nil, -1
local function CloseTechTree() closed = closed + 1 end
""" + source[source.index(b"local function TechSelected("):source.index(b"local function TechPedia(")].decode("ascii"))


class ResearchClient(Peer):
    eui = None

    def _launch(self, args, settings):
        ui = Path(args[args.index("--game-dir") + 1]) / "Assets/DLC/Expansion2/UI"
        binding = Path(__file__).with_name("ResearchInput.lua").read_text()
        popup = (ui / "InGame/TechPopup.lua").read_text(encoding="utf-8-sig")
        with (self.run / "peer.lua").open("a", encoding="utf-8") as f:
            f.write("""
do
local native, closed, grants = 0, 0, {}
GameEvents.TeamSetHasTech.Add(function(team, tech, known)
    if not known then return end
    for owner = 0, 1 do
        if team == Players[owner]:GetTeam() then
            grants[#grants+1] = string.format("[%d,%d,%d]", owner, tech, Game.GetGameTurn())
        end
    end
end)
local Network = {SendResearch = function() native = native + 1 end}
local ContextPtr = {SetHide = function() end}
local Events = {SerialEventGameMessagePopupProcessed = function() closed = closed + 1 end}
local shift = false
local UIManager = {GetShift = function() return shift end}
local player, stealingTechTargetPlayerID
local popupType = ButtonPopupTypes.BUTTONPOPUP_CHOOSETECH
""" + binding + popup[popup.index("function ClosePopup()"):popup.index("--Controls.CloseButton")] +
                    popup[popup.index("function TechSelected("):popup.index("function OnDisplay(")] +
                    "\nlocal popup = TechSelected\n" +
                    tree_callback(ui, self.eui) + """
local tree = TechSelected
local duel = DuelRequest
function DuelRequest(text, state)
    if text == "duel view grants" then return "[" .. table.concat(grants, ",") .. "]" end
    if text == "duel view science route" then
        return "[" .. table.concat({GameInfoTypes.TECH_POTTERY, GameInfoTypes.TECH_WRITING,
            GameInfoTypes.TECH_SAILING, GameInfoTypes.TECH_OPTICS}, ",") .. "]"
    end
    local source, tech = text:match("^duel view science (%a+) (%d+)$")
    player = Players[Game.GetActivePlayer()]
    if source then
        stealingTechTargetPlayerID = source == "steal" and 1 - Game.GetActivePlayer() or -1
        shift = source == "shift"
        local selectTech = (source == "tree" or shift) and tree or popup
        selectTech(tonumber(tech), source == "steal" and stealingTechTargetPlayerID or (source == "free" and 1 or 0))
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
    if text ~= "duel view science" then return duel(text, state) end
    local notes, queues = {}, {}
    for i = 0, player:GetNumNotifications()-1 do
        notes[#notes+1] = string.format("[%d,%s]", player:GetNotificationIndex(i), tostring(player:GetNotificationDismissed(i)))
    end
    for i = 0, 1 do
        local p = Players[i]
        queues[i+1] = string.format("[%d,%d]", p:GetCurrentResearch(), p:GetLengthResearchQueue())
    end
    return string.format('{"queues":[%s],"blocked":%s,"notice":%d,"notes":[%s],"native":%d,"closed":%d}',
        table.concat(queues, ","), tostring(player:GetEndTurnBlockingType() == EndTurnBlockingTypes.ENDTURN_BLOCKING_RESEARCH),
        player:GetEndTurnBlockingNotificationIndex(), table.concat(notes, ","), native, closed)
end
end
""")
        super()._launch(args, settings)


def seed(stage, run):
    fixture = stage / "seed/saves/Probe.Civ5Save"
    mode = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Peer(stage.parent, DLL, run / "opening", fixture, mode, "duel") as opening:
        assert not opening.send("duel view research")
        for i in range(2):
            player = opening.send(f"duel view {i}")["player"]
            hand = player["draft"]
            opening.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
            settler = next(u for u in player["units"] if u["type"] == "UNIT_SETTLER")
            opening.duel_order(f"duel found {i} {settler['id']} {settler['x']} {settler['y']}", 0, False)
            opening.duel_order(f"duel produce {i} 8192 construct 28", 0, False)
            for unit in opening.send(f"duel view {i}")["player"]["units"]:
                if unit["moves"] > 0:
                    opening.duel_order(f"duel skip {i} {unit['id']}", 0, False)
        return opening.send("save")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--eui", type=Path, help="Use the local UI_bc1 tech tree for both seats")
    args = parser.parse_args()
    ResearchClient.eui = args.eui
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="research-live-", dir=stage))
    print(run, flush=True)
    save = seed(stage, run)
    with ExitStack() as stack:
        server = stack.enter_context(ResearchClient(stage.parent, DLL, run / "server", save,
                                          dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel"))
        games, gates, peers = [], [], []
        report = dict(opening=[], decisions=[])
        for i in range(2):
            gate = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            gate.bind(("127.0.0.1", 0))
            gate.settimeout(4)
            env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT=str(i), CHM_LIVE_SEQUENCE="1",
                       CHM_PROBE_GATE_PORT=str(gate.getsockname()[1]), CHM_TEST_LIVE_FRAMES="1")
            game = stack.enter_context(ResearchClient(stage.parent, DLL, run / str(i), save, env, "duel"))
            game.send(f"duel view {i}")
            raw, address = gate.recvfrom(128)
            assert list(struct.unpack("<9i", raw)) == [1, 0, i, -1, -1, 0, 0, 0, 0]
            games.append(game)
            gates.append(gate)
            peers.append(address)

        def receive(i):
            packet, address = gates[i].recvfrom(128)
            assert address == peers[i]
            return list(struct.unpack("<9i", packet))

        def send(i, packet):
            gates[i].sendto(struct.pack(f"<{len(packet)}i", *packet), peers[i])

        def quiet():
            assert not select.select(gates, [], [], .07)[0]

        def science():
            return [game.send("duel view science") for game in games]

        def compare():
            observed = [game.send(f"duel view {i}") for i, game in enumerate(games)]
            assert observed == [server.send(f"duel view {i}") for i in range(2)]
            return observed

        quiet()
        opening = report["opening"] = science()
        print("Opening", opening, flush=True)
        expected = [[-1, 0], [-1, 0]]

        def verify():
            for i, state in enumerate(science()):
                assert state["queues"] == expected and state["native"] == 0, state
                notice = opening[i]["notice"]
                selected = expected[i][0] >= 0
                assert notice >= 0 and dict(state["notes"])[notice] == selected
                assert state["blocked"] == (not selected)
                assert state["notice"] == (-1 if selected else notice)
            return compare()

        def hold(owner, n, tech, turn=0):
            initial = verify()
            source = "tree" if owner or args.eui else "popup"
            order = games[owner].send(f"duel view science {source} {tech}")
            assert order == [turn, owner, -4, tech, 0, 0, 0, 0], order
            assert receive(owner) == [n, *order]
            quiet()
            assert verify() == initial
            return [n, *order]

        def settle(order, prior=False, accept=True):
            n, turn, owner, marker, tech = order[:5]
            if accept:
                assert server.send(f"duel view research {owner} {tech}")
                server.duel_order(f"duel research {owner} {tech}", turn, False)
                assert not server.send(f"duel view research {owner} {tech}")
                expected[owner] = [tech, 1]
            receipt = order if accept else [n, turn, -1, 0, 0, 0, 0, 0, 0]
            dispatch = []
            for i, game in enumerate(games):
                payload = receipt + ([n + 1] if prior and owner != i else [])
                send(i, payload)
                assert receive(i) == [n + 1, turn, i, -1, -1, 0, 0, 0, 0]
                sample = game.send("duel view timing")["dispatch"]
                if accept:
                    assert sample[owner][:6] == order[1:7] and not sample[1-owner], sample
                else:
                    assert sample == [[], []], sample
                dispatch.append(sample)
                send(i, payload)
            quiet()
            assert [game.send("duel view timing")["dispatch"] for game in games] == dispatch
            report["decisions"].append(dict(receipt=receipt, dispatch=dispatch, views=verify(), ui=science()))
            print("Research", n, owner, tech, accept, flush=True)

        choices = [game.send("duel view research") for game in games]
        first, second = min(choices[0]), max(choices[1])
        assert first != second
        original = verify()
        for mode in ("free", "steal"):
            assert not games[0].send(f"duel view science {mode} {first}")
        quiet()
        assert verify() == original
        wait = hold(0, 1, first)
        for field, value in ((0, 2), (1, 1), (4, second), (5, 1), (6, 1), (7, 1), (8, 1)):
            invalid = wait.copy()
            invalid[field] = value
            send(0, invalid)
        quiet()
        settle(wait, accept=False)
        a = hold(0, 2, first)
        b = hold(1, 2, second)
        settle(a, prior=True)
        b[0] += 1
        settle(b)
        assert not games[0].send(f"duel view science tree {first}")
        assert not games[1].send(f"duel view science popup {second}")
        assert not any(g.send("duel view research") for g in games)
        quiet()
        verify()
        # A client loading an existing queue must not get a fresh prompt.
        checkpoint = server.send("save")
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as channel:
            channel.bind(("127.0.0.1", 0))
            channel.settimeout(4)
            settings = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="1", CHM_LIVE_SEQUENCE="4",
                            CHM_PROBE_GATE_PORT=str(channel.getsockname()[1]), CHM_TEST_LIVE_FRAMES="1")
            with ResearchClient(stage.parent, DLL, run / "saved", checkpoint, settings, "duel") as restored:
                restored.send("duel view 1")
                raw, _ = channel.recvfrom(128)
                assert struct.unpack("<9i", raw) == (4, 0, 1, -1, -1, 0, 0, 0, 0)
                assert not restored.send(f"duel view science popup {second}")
                assert not select.select([channel], [], [], .06)[0]
                saved = report["saved"] = restored.send("duel view science")
                assert saved["queues"] == expected and not saved["blocked"] and not saved["native"], saved

        for game in (server, *games):
            game.duel_order("duel complete 0", 0, False)
            game.duel_order("duel complete 1", 0, True)
        report["next"] = compare()
        assert all(v["tech"] == tech and v["progress"] > 0 for v, tech in zip(report["next"], (first, second)))
        # Switch after spending a turn researching, then return to each
        # original topic. Check the active queue and the retained beakers.
        for i in (0, 1):
            assert receive(i) == [4, 1, i, -1, -1, 0, 0, 0, 0]
        for i, tech in enumerate((second, first)):
            assert not games[i].send(f"duel view science shift {expected[i][0]}")
            settle(hold(i, 4+i, tech, 1))
            changed = compare()[i]
            assert changed["tech"] == tech and not changed["progress"], changed
        for i, tech in enumerate((first, second)):
            settle(hold(i, 6+i, tech, 1))
        assert compare() == report["next"]
        # No shortcut grant. Let the SDK accumulate science and report the
        # team's actual acquisition on the referee and both replicas.
        for turn in range(1, 12):
            grants = [game.send("duel view grants") for game in (server, *games)]
            assert grants[0] == grants[1] == grants[2], grants
            if len(grants[0]) >= 2:
                break
            for game in (server, *games):
                game.duel_order("duel complete 0", turn, False)
                game.duel_order("duel complete 1", turn, True)
            compare()
        report["grants"] = grants
        print("Grants", grants, flush=True)
        assert sorted(row[:2] for row in grants[0]) == [[0, first], [1, second]]
        (run / "results.json").write_text(json.dumps(report, indent=2))
        print("PASS", "EUI tree" if args.eui else "popup and tree",
              "selection, changing topics, saved-seat notification, duplicates and research progress")


if __name__ == "__main__":
    main()
