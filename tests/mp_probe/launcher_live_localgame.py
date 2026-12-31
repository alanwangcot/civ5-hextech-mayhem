# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The engine loads a match as a local game. Run the screens that ask, before and after our changes."""
import os
from pathlib import Path

from join_ui import local_game, server_chat, server_status
from launcher_live import play
from launcher_live_turns import Player
from online import arguments


class Local(Player):
    def _launch(self, args, settings):
        settings.pop("CHM_PROBE_STEP_FAULT", None)
        if self.run.name == "1" and os.environ.get("CHM_TEST_EUI"):
            self.eui = Path(os.environ["CHM_TEST_EUI"])
        game, eui = Path(args[args.index("--game-dir") + 1]), self.eui
        panels = self.run / "panels"
        panels.mkdir()
        server_status(game, eui, panels)
        local_game(game, eui, panels, panels)
        server_chat(game, panels)
        root = eui or game / "Assets"
        old = {"LoadScreen": root / ("FrontEnd/LoadScreen.lua" if eui else "UI/FrontEnd/LoadScreen.lua"),
               "InGame": root / ("InGame/InGame.lua" if eui else "DLC/Expansion2/UI/InGame/InGame.lua"),
               "MPList": game / "Assets/UI/InGame/WorldView/MPList.lua"}
        if eui:
            old["ActionInfoPanel"] = root / "ActionInfoPanel/ActionInfoPanel.lua"
        script = "do\nlocal screens, includes = {}, {}\n"

        def add(table, name, path):
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            if name.endswith("InGame"):  # Only the two debug keys
                start = text.index("\t[Keys.VK_OEM_3]" if eui else "DefaultMessageHandler[KeyEvents.KeyUp]")
                text = text[start:text.index("\t[Keys.G]", start) if eui else text.index("\nend", start) + 4]
                text = "return {" + text + "}" if eui else "local bHideDebug = true\n" + text
            return f"{table}[{name!r}] = function()\n{text}\nend\n"

        for name, path in old.items():
            script += add("screens", "old " + name, path) + add("screens", "new " + name, panels / f"{name}.lua")
        for name in ("GameInfoCache", "GameInfoActualCache", "FLuaVector", "IconHookup", "GreatPeopleIcons") if eui else ():
            script += add("includes", name, eui / f"zEUI/{name}.lua")
        if eui:
            script += add("includes", "CityStateStatusHelper", eui / "ToolTips/CityStateStatusHelper.lua")
        chat = (panels / "DiploCorner.lua").read_text(encoding="utf-8")
        names = chat[chat.rindex("\nif Game.ChmProbeServerStatus() then"):]
        script += "screens['names'] = function()\n" + Path(__file__).with_name("ServerName.lua").read_text(encoding="utf-8") + names + "\nend\n"
        script += Path(__file__).with_name("LocalScreens.lua").read_text(encoding="utf-8") + "end\n"
        with (self.run / "peer.lua").open("a", encoding="utf-8") as peer:
            peer.write(script)
        super()._launch(args, settings)


def local(games, receipt, report, outage):
    for i, game in enumerate(games):
        old, new = (game.send(f"duel view local {kind}") for kind in ("old", "new"))
        print(i, "before", old, "\n  after ", new, flush=True)
        # What each script did in a match without our change
        assert old["keys"] == dict(menu=True, reveal=True) and old["load"] == dict(closed=False, paused=i)
        assert new["keys"] == dict(menu=False, reveal=False) and new["load"] == dict(closed=True, paused=-9)
        assert new["names"] == ["Player 1", "Alan"], (old["names"], new["names"])
        assert old["list"] == dict(column=False, pings=[""] * 6)
        assert new["list"] == dict(column=True, pings=["", "", "45ms", "", "1.23s", "7ms"]), new["list"]
        if i == 1 and game.eui:
            before, after = (r["ribbon"].pop("scores") for r in (old, new))
            assert before == before[:2] * 3 and after == before[:2] + ["45ms   " + before[0], before[1],
                                                                       "1.2s   " + before[0], "7ms   " + before[1]], (before, after)
            assert old["ribbon"] == dict(connection=False, offer=False, top=108, peace="computer", locked=False,
                                         enter=[1, 1, 61, 1, 2, 1, 1])
            assert new["ribbon"] == dict(connection=True, offer=True, top=278, peace="trade", locked=False,
                                         enter=[1, 0, 0, 1, 0, 0, 0])


if __name__ == "__main__":
    play(arguments(__doc__), local, Local, assigned=True)
