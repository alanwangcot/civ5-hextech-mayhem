# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Introduce errors only in an SDK replica, then wait for ordinary automatic repair."""
from launcher_live import play, shared_opening
from launcher_live_opening import OpeningClient, collect
from online import arguments


class Recipient(OpeningClient):
    def _launch(self, args, settings):
        # No diagnostic flag or fault command sent to either network helper.
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
local prior = DuelRequest
function DuelRequest(text, state)
    if text == "duel view extra coin" then
        Players[Game.GetActivePlayer()]:ChangeGold(1)
        return tostring(Game.ChmProbeGold100())
    end
    if text == "duel view lost research" then
        local p = Players[Game.GetActivePlayer()]
        local team, tech = Teams[p:GetTeam()]:GetTeamTechs(), p:GetCurrentResearch()
        team:ChangeResearchProgressTimes100(tech, -1, p:GetID())
        return tostring(team:GetResearchProgressTimes100(tech))
    end
    if text == "duel view mixed" then
        -- One game-thread update, no window for an intermediate sample.
        local p = Players[Game.GetActivePlayer()]
        p:ChangeGold(1)
        p:GetCapitalCity():ChangeFood(1)
        p:GetCapitalCity():ChangeProduction(1)
        for u in p:Units() do
            if u:GetUnitType() == GameInfoTypes.UNIT_WARRIOR then
                u:SetMoves(u:GetMoves()-1)
                u:SetDamage(17, -1)
                return "true"
            end
        end
        return "false"
    end
    return prior(text, state)
end
""")
        super()._launch(args, settings)


def quiet(games, receipt, report, outage):
    def view(i):
        return games[i].send(f"duel view {i}")

    def restored(i, difference, before):
        # Neither a click nor a state query runs between the fault and this
        # unsolicited confirmation of a fresh post-repair game-thread read.
        event = receipt(i, during=True)
        assert event["correction"] == difference and event["settled"] == len(report["decisions"]), event
        assert event["verified"] == before["player"]["turn"] and not event["closing"] and view(i) == before

    def hand(i, action, slot):
        draft = view(i)["player"]["draft"]
        assert games[i].send(f"duel view hand {action} {slot}")["pending"]
        assert collect(receipt, report) == f"duel draft {i} {action} 1 {slot} {draft['revision']}"

    before = view(0)
    unit = next(u for u in before["player"]["units"] if u["type"] == "UNIT_WARRIOR")
    assert games[0].send(f"unit drift 0 {unit['id']} -1") == [unit["moves"], unit["moves"] - 1]
    restored(0, "moves", before)
    for slot in (1, 2, 3):
        hand(1, "reroll", slot)
    if outage == "worker":
        first = report["sessions"][0]["joined"]
        returned = report["recoveries"]
        assert all(len(side) == 1 and side[0]["joined"] == 1 for side in returned), returned
        for key in ("coordinator", "worker"):
            assert returned[0][0][key] == returned[1][0][key] != first[key], returned
        print("Both players rejoined the replacement worker at the first committed reroll.", flush=True)
    prior = view(1)
    hand(1, "pick", 3)
    good = view(1)
    assert good["player"]["draft"]["locked"] == 71 and good["gold100"] == prior["gold100"] + 10000
    events = games[1].send("duel view hand")["events"]
    assert games[1].send("duel view extra coin") == good["gold100"] + 100
    restored(1, "treasury", good)
    assert games[1].send("duel view hand")["events"] == events
    hand(0, "pick", 2)

    for i, game in enumerate(games):
        settler = next(u for u in view(i)["player"]["units"] if u["type"] == "UNIT_SETTLER")
        assert game.send(f"duel view action {settler['id']} 21")["order"]
        assert collect(receipt, report).startswith(f"duel found {i} ")
        row = next(r for r in game.send("duel view production") if r["name"] == "UNIT_SCOUT")
        assert game.send("duel view livepopup {city} {kind} {item}".format(**row))
        assert collect(receipt, report).startswith(f"duel produce {i} ")
    city = view(0)
    assert games[0].send("city fault")["production100"] == city["city"]["production100"] + 100
    restored(0, "city", city)
    combined = view(1)
    assert games[1].send("duel view mixed")
    restored(1, "treasury,moves,hp,food,city", combined)
    assert games[1].send("duel view hand")["events"] == events

    for i, game in enumerate(games):
        tech = min(game.send("duel view research"))
        assert game.send(f"duel view science popup {tech}")
        assert collect(receipt, report) == f"duel research {i} {tech}"
        for u in view(i)["player"]["units"]:
            if u["moves"] > 0:
                assert game.send(f"duel view action {u['id']} 4")["order"]
                assert collect(receipt, report).startswith(f"duel skip {i} ")
        assert game.send("turngate click")["held"] == [1, 0, i, 13]
        assert collect(receipt, report) == f"duel complete {i}"
    shared_opening(1, receipt, report)
    science, other = view(0), view(1)
    assert games[0].send("duel view lost research") == science["researchQueue"][0][1] - 1
    restored(0, "research", science)
    assert not games[0].send("duel view grants") and view(1) == other
    assert [[c["correction"] for c in side if c["correction"]] for side in report["checks"]] == [
        ["moves", "city", "research"], ["treasury", "treasury,moves,hp,food,city"]]
    print("Idle clients repaired isolated and simultaneous errors before End Turn.", flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), quiet, Recipient, assigned=True)
