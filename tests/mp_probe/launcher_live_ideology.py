# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Choose the same ideology through both BNW popups and spend the SDK's free tenets."""
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import json
from pathlib import Path
import sys
import tempfile

from join_ui import ideology_input
from launcher_live import Network, play, shared_opening
from launcher_live_opening import collect
from link import ms
from online import arguments
from peer import Peer
from research_live import seed
from run import DLL
from windows import WINDOW, midpoint


class Fixture(Peer):
    def _launch(self, args, settings):
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
function DuelRequest(text, state)
    if text == "duel view modern" then
        for i = 0, 1 do Teams[Players[i]:GetTeam()]:SetCurrentEra(GameInfoTypes.ERA_MODERN) end
        return "true"
    end
    if text == "duel view reset turn" then
        Game.SetGameTurn(0)
        return "true"
    end
    if text == "duel view order id" then return tostring(GameInfoTypes.POLICY_BRANCH_ORDER) end
    return old(text, state)
end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="ideology-", dir=stage.parent))
    source = seed(stage, folder)
    mode = dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server")
    with Fixture(stage.parent, DLL, folder / "seed", source, mode, "duel") as server:
        target = server.send("duel view order id")
        assert server.send(f"duel ideology 0 {target} 100") is False
        server.duel_order("duel prepare", 0, False)
        # Cross one real turn boundary for both required notifications.
        assert server.send("duel view modern")
        server.duel_order("duel complete 0", 0, False)
        server.duel_order("duel complete 1", 0, True)
        server.duel_order("duel prepare", 1, False)
        assert server.send("duel view reset turn")
        for i in (0, 1):
            assert server.send(f"duel view {i}")["pendingIdeology"]
            assert not server.send(f"duel view can end {i}")
            assert server.send(f"duel ideology {i} 0 100") is False
        (folder / "baseline.json").write_text(json.dumps(server.send("state")))
        server.send("save")
    return folder


class IdeologyClient(Peer):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir") + 1])
        ideology_input(game, self.run)
        ui = (self.run / "ChooseIdeologyPopup.lua").read_text(encoding="utf-8-sig")
        choose = ui[ui.index("function SelectIdeologyChoice("):ui.index("Controls.ConfirmYes:RegisterCallback")]
        policies = (game / "Assets/DLC/Expansion2/UI/InGame/Popups/SocialPolicyPopup.lua").read_text(encoding="utf-8-sig")
        adopt = policies[policies.index("function OnTenetConfirmYes("):policies.index("Controls.TenetConfirmYes:RegisterCallback")]
        binding = Path(__file__).with_name("PolicyInput.lua").read_text(encoding="utf8")
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local function native() error("Unexpected P2P order") end
local Network = {SendIdeologyChoice=native, SendUpdatePolicies=native}
local Events = {AudioPlay2DSound=function() end}
local box = {SetHide=function() end}
local Controls = {ConfirmText={LocalizeAndSetText=function() end}, ChooseConfirm=box,
                  TenetConfirm=box, ChooseTenet=box, BGBlock=box}
local function OnClose() end
local g_iChoice, SelectIdeologyChoice, OnConfirmYes, g_SelectedTenet, OnTenetConfirmYes
""" + binding + choose + adopt + """
local prior = DuelRequest
function DuelRequest(text, state)
    local seat = Game.GetActivePlayer()
    local player = Players[seat]
    if text == "duel view order id" then return tostring(GameInfoTypes.POLICY_BRANCH_ORDER) end
    if text == "duel view tenets" then
        return "[" .. table.concat(player:GetAvailableTenets(1), ",") .. "]"
    end
    local branch = text:match("^duel view ideology (%d+)$")
    local tenet = text:match("^duel view tenet (%d+)$")
    if branch then
        assert(not Game.ChmProbePolicyOrder(1-seat, 2, tonumber(branch)))
        SelectIdeologyChoice(tonumber(branch))
        OnConfirmYes()
    elseif tenet then
        g_SelectedTenet = tonumber(tenet)
        OnTenetConfirmYes()
    else return prior(text, state) end
    return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
end
end
""")
        super()._launch(args, settings)


def contest(saved, games, receipt, report, outage):
    order = games[0].send("duel view order id")
    before = [game.send(f"duel view {i}") for i, game in enumerate(games)]
    assert all(row["pendingIdeology"] for row in before)
    for i, game in enumerate(games):
        assert not game.send("duel view ideology 0")
        assert not game.send(f"duel view can end {i}")
    deadline = sum(row["deadline"] for row in report["openings"][0]) / 2
    deadline += max(10, int((ms() - deadline) / WINDOW) + 8) * WINDOW

    def click(i):
        pending = games[i].send(f"at {deadline:.4f} duel view ideology {order}")
        assert pending == [0, i, -14, 2, order, 0, 0, 0], pending
        return pending

    with ThreadPoolExecutor(2) as pool:
        report["clicks"] = list(pool.map(click, (0, 1)))
    clicks = [game.send("duel view timing")["selection"][6] for game in games]
    first, second = [collect(receipt, report).split() for _ in games]
    for clicked, opened in zip(clicks, report["openings"][0]):
        assert midpoint(clicked + opened["server"] - opened["deadline"]) == int(first[4]), clicks
    winner = int(first[2])
    assert first[:4] == ["duel", "ideology", str(winner), str(order)]
    assert second == ["duel", "ideology", str(1-winner), str(order), first[4]]
    for i, game in enumerate(games):
        award = 2 if i == winner else 1
        initial = game.send(f"duel view {i}")
        assert "pendingIdeology" not in initial
        assert initial["ideology"] == dict(id=order, free=award, tenets=[]), initial["ideology"]
        assert not game.send(f"duel view ideology {order}")
        chosen = []
        for left in reversed(range(award)):
            item = game.send("duel view tenets")[0]
            click = game.send(f"duel view tenet {item}")
            assert click == [0, i, -14, 1, item, 0, 0, 0], click
            assert collect(receipt, report) == f"duel policy {i} policy {item}"
            chosen.append(item)
            view = game.send(f"duel view {i}")
            assert view["ideology"] == dict(id=order, free=left, tenets=sorted(chosen)), view["ideology"]
            assert view["culture"] == before[i]["culture"]
            assert not game.send(f"duel view tenet {item}")
        assert game.send(f"duel view can end {i}")
        print("Seat", i, "adopted", order, "and spent", award, "free tenets", chosen, flush=True)

    for i, game in enumerate(games):
        assert game.send("turngate click")["held"] == [1, 0, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    for i, game in enumerate(games):
        saved.append(game.send(f"duel view {i}"))


def rejoin(args, seat, expected):
    stage = args.stage.resolve()
    folder = Path(tempfile.mkdtemp(prefix="ideology-return-", dir=stage))
    with Network(args, stage, folder, seat, True) as link:
        info = link.event()
        with IdeologyClient(stage.parent, DLL, folder / str(seat), folder / "Match.Civ5Save",
                            dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
            link.bind(game)
            assert game.send(f"duel view {seat}") == expected
            assert link.event()["joined"] == info["next"] - 1
            verified = link.event()
            assert verified["verified"] == 1 and not verified["correction"], verified
            assert not game.send(f"duel view ideology {expected['ideology']['id']}")
            print("Returning seat", seat, "kept", expected["ideology"], flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        saved = []
        play(args, partial(contest, saved), IdeologyClient, assigned=True)
        for i, expected in enumerate(saved):
            rejoin(args, i, expected)
