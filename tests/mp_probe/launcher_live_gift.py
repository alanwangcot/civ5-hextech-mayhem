# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Stock and EUI city-state gifts, receipt loss and a fresh save for each player."""
import json
import os
from pathlib import Path
import sys
import tempfile

from launcher_live import Network, play
from launcher_live_opening import collect
from online import arguments
from peer import Peer
from run import DLL


def buttons(game, eui):
    if eui:
        src = (eui / "CityStatePopup/CityStateDiploPopup.lua").read_bytes()
        start = src.index(b"local function DoMinorGoldGift(")
        end = src.index(b"\n", src.index(b"Controls.LargeGiftButton:SetVoid1", start))
        return src[start:end].decode("ascii")
    src = (game / "Assets/DLC/Expansion2/UI/InGame/Popups/CityStateDiploPopup.lua").read_text(encoding="utf-8-sig")
    sizes = src[src.index("local iGoldGiftLarge"):src.index("function PopulateGiftChoices")]
    return sizes + src[src.index("function OnSmallGold"):src.index("function OnGiftUnit")]


class Diplomat(Peer):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir")+1])
        eui = Path(os.environ["CHM_TEST_EUI"]) if self.run.name == "1" and os.getenv("CHM_TEST_EUI") else None
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local g_iMinorCivID, g_minorCivID
    local Mouse, Controls = {eLClick=1}, {}
    for _, name in ipairs({"Small", "Medium", "Large"}) do
        Controls[name.."GiftButton"] = {
            RegisterCallback=function(self, _, handler) self.click=handler end,
            SetVoid1=function(self, amount) self.gold=amount end}
    end
    local function OnCloseGive() end
    local function AutoClosePopup() end
""" + buttons(game, eui) + """
    local old = DuelRequest
    function DuelRequest(text, state)
        if text == "duel view minor" then
            for i = 0, 1 do Players[i]:ChangeGold(1750-Players[i]:GetGold()) end
            for id = 2, GameDefines.MAX_CIV_PLAYERS-1 do
                local minor = Players[id]
                if minor:IsAlive() and minor:IsMinorCiv() and not Teams[0]:IsHasMet(minor:GetTeam()) then
                    return string.format("[%d,%d]", id, minor:GetTeam())
                end
            end
        end
        local team = tonumber(text:match("^duel view meet (%d+)$"))
        if team then
            for i = 0, 1 do Teams[Players[i]:GetTeam()]:Meet(team, true) end
            return "true"
        end
        local id, size = text:match("^duel view give (%d+) (%a+)$")
        if id then
            g_iMinorCivID, g_minorCivID = tonumber(id), tonumber(id)
            local button = Controls[size.."GiftButton"]
            button.click(button.gold)
            return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
        end
        local minor, gold = text:match("^duel view influence (%d+) (%d+)$")
        if minor then
            return tostring(Players[tonumber(minor)]:GetFriendshipFromGoldGift(Game.GetActivePlayer(), tonumber(gold)))
        end
        return old(text, state)
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="gift-", dir=stage.parent))
    with Diplomat(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                  dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        minor, team = game.send("duel view minor")
        cmd = f"duel gift 0 {minor} 250 0"
        assert not game.send(cmd)
        assert game.send(f"duel view meet {team}")
        before = game.send("duel view 0")
        assert not game.send("duel gift 0 1 250 0")
        assert not game.send(f"duel gift 0 {minor} 251 0")
        assert game.send("duel view 0") == before
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")
        game.duel_order(cmd, 0, False)
        settled = game.send("duel view 0")
        assert not game.send(cmd) and game.send("duel view 0") == settled
        game.duel_order(f"duel gift 0 {minor} 1000 250", 0, False)
        assert not game.send(f"duel gift 0 {minor} 1000 1250")
        game.duel_order(f"duel war 0 {team}", 0, False)
        assert not game.send(f"duel gift 0 {minor} 250 1250")
    return folder


def exercise(games, receipt, report, outage):
    for size, amount in (("Small", 250), ("Medium", 500), ("Large", 1000)):
        for i, game in enumerate(games):
            before = game.send(f"duel view {i}")
            minor, prior, influence, _ = before["cityStates"][0][:4]
            gain = game.send(f"duel view influence {minor} {amount}")
            order = game.send(f"duel view give {minor} {size}")
            assert order == [0, i, -58, minor, amount, prior, 0, 0], order
            assert collect(receipt, report) == f"duel gift {i} {minor} {amount} {prior}"
            after = game.send(f"duel view {i}")
            assert after["gold100"] == before["gold100"] - amount*100
            assert gain > 0 and after["cityStates"][0][:3] == [minor, prior + amount, influence + gain*100], after["cityStates"]
            print("Seat", i, "gave", amount, "for", gain, "influence", after["cityStates"], flush=True)
    if outage == "gift":
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])


def test(args):
    play(args, exercise, Diplomat, assigned=True)
    stage = args.stage.resolve()
    run, = stage.glob("live-games-*")
    saved = json.loads((run / "results.json").read_bytes())["views"]
    for i in (0, 1):
        with tempfile.TemporaryDirectory(dir=stage) as tmp, Network(args, stage, Path(tmp), i, True) as link:
            assert link.event()["next"] == 7
            with Diplomat(stage.parent, DLL, Path(tmp) / str(i), Path(tmp) / "Match.Civ5Save",
                          dict(CHM_TEST_LIVE_FRAMES="1"), "duel") as game:
                link.bind(game)
                view = game.send(f"duel view {i}")
                assert link.event()["joined"] == 6 and view == saved[i]
                print("Rejoined seat", i, "gold", view["gold100"], "city-states", view["cityStates"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        test(arguments(__doc__))
