# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Use launcher_live_war's prepared duel. Correct XP between two real archer shots."""
from coordinator import local_differences
from launcher_live import play
from launcher_live_opening import collect
from launcher_live_war import WarClient
from online import arguments


class Archer(WarClient):
    def _launch(self, args, settings):
        # Faults are private to one SDK process. Neither helper sees an XP command.
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
    local prior = DuelRequest
    function DuelRequest(text, state)
        local id, xp = text:match("^duel view experience (%d+) (%d+)$")
        if not id then return prior(text, state) end
        local unit = Players[Game.GetActivePlayer()]:GetUnitByID(tonumber(id))
        unit:SetExperience(tonumber(xp))
        return tostring(unit:GetExperience())
    end
end
""")
        super()._launch(args, settings)


def archers(games, receipt, report, outage):
    def views():
        return [game.send(f"duel view {i}") for i, game in enumerate(games)]

    def archer(view):
        return next(u for u in view["player"]["units"] if u["type"] == "UNIT_ARCHER")

    def shot(i, before=None):
        # The shot that asked for war follows by itself. Any other one needs a click.
        clicked = before is not None
        before = before or views()
        actor, target = archer(before[i]), archer(before[1-i])
        x, y = target["x"], target["y"]
        order = [0, i, actor["id"], 19, x, y, target["id"], 0]
        if not clicked:
            assert games[i].send(f"duel fire {actor['id']} {x} {y}") == dict(sent=0, order=order)
        result = collect(receipt, report).split()
        assert result[:2] == ["duel", "steps"] and list(map(int, result[3:8])) == order[1:6]
        after = views()
        assert 0 < archer(after[1-i])["hp"] < target["hp"]
        assert all(archer(new)["xp"] > archer(old)["xp"] for old, new in zip(before, after))
        return after

    peace = views()
    assert games[0].send("duel view war shot 1")["pending"]
    assert collect(receipt, report) == "duel war 0 1"
    settled = shot(0, peace)
    for i, game in enumerate(games):
        view = settled[i]
        unit = archer(view)
        key = str(unit["id"])
        info = view["training"][key]
        assert info["spent"] == (i == 0) and not info["ready"]
        xp = 0 if i == 0 else 2 * unit["xp"]
        assert xp < info["needed"]

        def fault(amount):
            units = [dict(u, xp=amount) if u == unit else u for u in view["player"]["units"]]
            return dict(view, player=dict(view["player"], units=units))

        changed = fault(xp)
        assert local_differences(i, 0, changed, view, False) is None
        assert local_differences(i, 0, fault(info["needed"]), view, True) is None
        for extra in (dict(level=info["level"]+1), dict(ready=True), dict(spent=not info["spent"]),
                      dict(promotions=info["promotions"] + [999])):
            mixed = dict(changed, training={**view["training"], key: dict(info, **extra)})
            assert local_differences(i, 0, mixed, view, True) is None
        combat = view["combatXP"].copy()
        combat[0] += 1
        assert local_differences(i, 0, dict(changed, combatXP=combat), view, True) is None

        assert game.send(f"duel view experience {key} {xp}") == xp
        check = receipt(i, during=True)
        assert check["settled"] == 2 and check["correction"] == "experience" and not check["closing"], check
        assert views() == settled
        print("Seat", i, "corrected", xp, "to", unit["xp"], "below", info["needed"], flush=True)

    after = shot(1)
    assert not any(report["recoveries"])
    print("The defender fired back. Final XP", [archer(v)["xp"] for v in after], flush=True)


if __name__ == "__main__":
    play(arguments(__doc__), archers, Archer, assigned=True)
