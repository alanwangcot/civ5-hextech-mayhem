# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Start a war with one atomic bomb, answer with another and compare both games."""
import json
import os
from pathlib import Path
import sys
import tempfile

from deal_terms import FRIENDSHIP, both, command, deal, offers, relation
from launcher_live import play
from launcher_live_air import callbacks
from launcher_live_opening import collect
from launcher_live_turns import Player
from online import arguments
from run import DLL


class Arsenal(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        game = Path(args[args.index("--game-dir")+1])
        eui = Path(os.environ["CHM_TEST_EUI"]) if self.run.name == "1" and os.getenv("CHM_TEST_EUI") else None
        # Rebase and Nuke share each panel's default map click. Change only the
        # mission it is bound to and keep the staged EUI mode table intact.
        bound = "local interfaceModeMission = GameInfoTypes.MISSION_"
        click = callbacks(game, eui).replace(bound + "REBASE", bound + "NUKE").replace("local Rebase", "local Launch")
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local selected, x, y
    local function GetMouseOverHex() return x, y end
    local function SetInterfaceMode() end
    local function noShift() return false end
    local GetPlot, GAMEMESSAGE_PUSH_MISSION = Map.GetPlot, GameMessageTypes.GAMEMESSAGE_PUSH_MISSION
    local UIManager = {GetShift=noShift}
    local UI = {GetMouseOverHex=GetMouseOverHex, ShiftKeyDown=noShift, SetInterfaceMode=SetInterfaceMode,
                GetInterfaceMode=function() return InterfaceModeTypes.INTERFACEMODE_NUKE end,
                CanDoInterfaceMode=function(id) return id == InterfaceModeTypes.INTERFACEMODE_NUKE and selected:CanNuke() end}
""" + click + """
    local old = DuelRequest
    local nuke = GameInfoTypes.MISSION_NUKE
    local function distance(a, b) return Map.PlotDistance(a:GetX(), a:GetY(), b:GetX(), b:GetY()) end
    local function around(center, radius)
        local plots = {}
        for dx = -radius, radius do
            for dy = -radius, radius do
                local plot = Map.PlotXYWithRangeCheck(center:GetX(), center:GetY(), dx, dy, radius)
                if plot then plots[#plots+1] = plot end
            end
        end
        return plots
    end
    local function land(plot)
        return plot and not plot:IsWater() and not plot:IsMountain() and not plot:IsImpassable() and not plot:IsGoody()
    end
    -- Only the infantry placed beside the target may draw a player into the war.
    local function site(bomb, taken)
        for _, plot in ipairs(around(bomb, 9)) do
            local open = land(plot) and plot:GetFeatureType() == -1 and distance(bomb, plot) > 3 and
                not (taken and distance(taken, plot) < 5) and bomb:CanStartMission(nuke, plot:GetX(), plot:GetY())
            for _, near in ipairs(open and around(plot, 2) or {}) do
                if near:GetNumUnits() > 0 or near:GetOwner() ~= -1 then open = false break end
            end
            for direction = 0, open and 5 or -1 do
                local post = Map.PlotDirection(plot:GetX(), plot:GetY(), direction)
                if land(post) then return plot, post end
            end
        end
        error("No open blast area")
    end
    function DuelRequest(text, state)
        if text == "duel view arsenal" then
            Teams[0]:Meet(1, true)
            local rows, taken = {}, nil
            for i = 0, 1 do
                local home = Players[i]:GetCapitalCity()
                local bomb = Players[i]:InitUnit(GameInfoTypes.UNIT_ATOMIC_BOMB, home:GetX(), home:GetY())
                local goal, post = site(bomb, taken)
                local victim = Players[1-i]:InitUnit(GameInfoTypes.UNIT_INFANTRY, post:GetX(), post:GetY())
                taken = goal
                rows[#rows+1] = string.format('{"unit":%d,"mission":%d,"origin":%d,"tile":%d,"x":%d,"y":%d,"victim":%d,"post":%d}',
                    bomb:GetID(), nuke, home:Plot():GetPlotIndex(), goal:GetPlotIndex(), goal:GetX(), goal:GetY(),
                    victim:GetID(), post:GetPlotIndex())
            end
            return "[" .. table.concat(rows, ",") .. "]"
        end
        local truce = text:match("^duel view truce ([01])$")
        if truce then
            Game.SetOption("GAMEOPTION_ALWAYS_PEACE", truce == "1")
            return tostring(Teams[0]:CanDeclareWar(1))
        end
        local col, row = text:match("^duel view blast (%d+) (%d+)$")
        if col then
            local rows = {}
            for _, plot in ipairs(around(Map.GetPlot(tonumber(col), tonumber(row)), 2)) do
                local units, damage = 0, 0
                for i = 0, plot:GetNumUnits()-1 do
                    local unit = plot:GetUnit(i)
                    if unit and not unit:IsDead() and not unit:IsDelayedDeath() then
                        units, damage = units+1, damage+unit:GetDamage()
                    end
                end
                rows[#rows+1] = string.format("[%d,%d,%d]", plot:GetFeatureType(), units, damage)
            end
            return "[" .. table.concat(rows, ",") .. "]"
        end
        local id, a, b = text:match("^duel view strike (%d+) (%d+) (%d+)$")
        if not id then return old(text, state) end
        id, x, y = tonumber(id), tonumber(a), tonumber(b)
        assert(ProbeSelect(id))
        selected = Players[Game.GetActivePlayer()]:GetUnitByID(id)
        assert(Launch())
        -- One stray local draw while the click is held. The receipt must undo
        -- it, or this game would roll different damage and fallout.
        local seed = ProbeSeed()
        Game.Rand(100, "Discarded local draw")
        assert(ProbeSeed() ~= seed and ProbeNativeSends() == 0)
        return "[" .. table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ",") .. "]"
    end
end
""")
        super()._launch(args, settings)


def prepare(stage):
    folder = Path(tempfile.mkdtemp(prefix="nuke-", dir=stage.parent))
    with Arsenal(stage.parent, DLL, folder / "seed", stage / "seed/saves/Probe.Civ5Save",
                 dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as game:
        for i in (0, 1):
            hand = game.send(f"duel view {i}")["player"]["draft"]
            game.duel_order(f"duel draft {i} pick {hand['round']} {2-i} {hand['revision']}", 0, False)
        game.duel_order("duel prepare", 0, False)
        plan = game.send("duel view arsenal")
        # The strike must also clear this offer, or it would block peace talks.
        game.duel_order(command(1, "offer", 0, deal(*both(FRIENDSHIP))), 0, False)
        (folder / "nuke.json").write_text(json.dumps(plan))
        (folder / "baseline.json").write_text(json.dumps(game.send("state")))
        game.send("save")

        a, b = plan
        order = "duel unitmission 0 {unit} {mission} {origin} {tile}".format(**a)
        before = game.send("duel view 0")
        assert not game.send("duel view truce 1")
        assert not game.send(order)  # No war is allowed, so neither is the strike.
        assert game.send("duel view truce 0")
        for unit, origin, tile in ((a["unit"], a["origin"] + 1, a["tile"]), (a["unit"], a["origin"], a["origin"]),
                                   (a["unit"], a["origin"], -1), (b["victim"], b["post"], a["tile"])):
            assert not game.send(f"duel unitmission 0 {unit} {a['mission']} {origin} {tile}")
        assert game.send("duel view 0") == before
        game.duel_order(order, 0, False)
        assert not game.send(order)  # The bomb is spent.
        after = game.send("duel view 0")
        assert relation(after, 1) == dict(war=1) and not offers(after)
    return folder


def strikes(games, receipt, report, outage, plan):
    def views():
        return [game.send(f"duel view {i}") for i, game in enumerate(games)]

    assert all(offers(v)[0][:2] == [1, 0] and not relation(v, 1-i) for i, v in enumerate(views()))
    for i, (game, row) in enumerate(zip(games, plan)):
        blast = "duel view blast {x} {y}".format(**row)
        before = [g.send(blast) for g in games]
        assert before[0] == before[1]
        fields = [row[key] for key in ("unit", "mission", "origin", "tile")]
        click = game.send("duel view strike {unit} {x} {y}".format(**row))
        assert click == [0, i, -78, *fields, 0], click
        assert collect(receipt, report) == f"duel unitmission {i} " + " ".join(map(str, fields))
        after = [g.send(blast) for g in games]
        assert after[0] == after[1] != before[0], after
        current = views()
        assert current[0]["seed"] == current[1]["seed"]
        assert all(relation(v, 1-seat) == dict(war=1) and not offers(v) for seat, v in enumerate(current))
        assert all(u["id"] != row["unit"] for u in current[i]["player"]["units"])
        print("Seat", i, "strike", after[0], flush=True)
    if outage == "unitmission":
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare":
        print(prepare(Path(sys.argv[2]).resolve()))
    else:
        args = arguments(__doc__)
        plan = json.loads((args.stage.resolve() / "nuke.json").read_text())
        play(args, lambda *rest: strikes(*rest, plan), Arsenal, assigned=True)
