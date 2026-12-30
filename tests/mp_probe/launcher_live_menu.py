# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Select Join CHM Server from both staged menus and use a naturally offered card.

With CHM_TEST_MOD=bnw and plain packages, found both cities instead.
"""
import json
import os
from pathlib import Path

from draft_hud import attach_hud
from join_ui_test import mount_menu, stage_menu
from launcher_live import Network, play
from launcher_live_opening import collect
from launcher_retail import develop
from online import arguments
from peer import Peer


class MenuGame(Peer):
    def _launch(self, args, settings):
        save = Path(args[args.index("--load") + 1])
        self.root = save.parent
        package = self.root / "Assets/DLC/HextechMayhem"
        self.slot = package / "FrontEnd/CHMJoinFile.lua"
        assert self.slot.read_bytes() == ('CHMJoinFile = ' + json.dumps(str(save), ensure_ascii=False) + '\n').encode()
        mount_menu(self.run, args, settings, package, game=self.root)
        if (package / "UI/CHMDraft.xml").exists():
            attach_hud(self.run, package)
        assert "--load" not in args and "CHM_TEST_SEAT" not in settings and "CHM_TEST_MP" not in settings
        super()._launch(args, settings)

    def __exit__(self, kind, value, traceback):
        super().__exit__(kind, value, traceback)
        if not kind:
            host = json.loads((self.run / "host-report.json").read_bytes())
            assert Path(host["load"]["path"]) == self.root / "Match.Civ5Save"
            assert Path(host["host"]["exe"]).parent == self.root
            assert Path(host["dll"]["path"]).parent == self.slot.parent.parent
            assert not json.loads((self.run / "newgame-report.json").read_bytes())["newgame"]["lua_errors"]


def network(args, stage, folder, seat, assigned):
    eui = seat == int(os.getenv("CHM_TEST_EUI_SEAT", "1"))
    package = Path(os.environ["CHM_TEST_EUI_PACKAGE" if eui else "CHM_TEST_STOCK_PACKAGE"])
    assert (package / "FrontEnd/CHMJoinFile.lua").read_bytes() == b"CHMJoinFile = nil\n"
    stage_menu(stage.parent / "game", folder, package, Path(os.environ["CHM_TEST_EUI"]) if eui else None)
    return Network(args, stage, folder, seat, assigned)


def hud(games, receipt, report, outage):
    report["hud"] = []
    for game in games:
        assert game.slot.read_bytes() == b"CHMJoinFile = nil\n"
        ready = game.send("duel view hud ready")
        assert ready["visible"] and ready["net"] and ready["canAct"] and not ready["events"], ready
    for i, action in ((0, "reroll 1"), (1, "reroll 2"), (0, "pick 2"), (0, "use"), (1, "pick 1")):
        game = games[i]
        before = game.send(f"duel view {i}")
        old = game.send("duel view hud")
        assert not old["pending"] and old["visible"]
        if action == "use":
            assert before["player"]["draft"]["locked"] == 4
            warrior = next(u for u in before["player"]["units"] if u["type"] == "UNIT_WARRIOR")
            assert warrior["moves"] == 120
            payload = [i, 1173, 4, warrior["id"], 0, 0]
            expected = f"duel use {i} 4 {warrior['id']} 0 0"
        else:
            verb, slot = action.split()
            hand = before["player"]["draft"]
            payload = [i, 1171 if verb == "pick" else 1172, hand["round"], int(slot), hand["revision"], 0]
            expected = f"duel draft {i} {verb} {hand['round']} {slot} {hand['revision']}"
        click = game.send("duel view hud " + action)
        assert click["pending"] and not click["rejected"], click
        assert collect(receipt, report) == expected
        current = game.send("duel view hud")
        assert current["events"] == old["events"] + [[*payload, True]], current
        assert not current["pending"] and not current["rejected"]
        after = game.send(f"duel view {i}")
        if action == "use":
            assert next(u for u in after["player"]["units"] if u["id"] == warrior["id"])["moves"] == 180
        if not current["visible"]:
            assert game.send("duel view hud open")["visible"]
        report["hud"].append(dict(action=action, seat=i, status=current, gold=after["player"]["gold"],
                                  picks=after["picks"]))
    if outage:
        for i, joined in enumerate(report["recoveries"]):
            result, = joined
            assert result["joined"] == 4 and result["worker"] != report["sessions"][i]["joined"]["worker"]


def first_cities(games, receipt, report, outage):
    for i, game in enumerate(games):
        assert game.slot.read_bytes() == b"CHMJoinFile = nil\n"
        assert game.send("state")["draft"] is None
        expected = next(develop(game, i, 0))
        assert collect(receipt, report) == expected


if __name__ == "__main__":
    play(arguments(__doc__), first_cities if os.getenv("CHM_TEST_MOD") == "bnw" else hud, MenuGame, assigned=True, network=network)
