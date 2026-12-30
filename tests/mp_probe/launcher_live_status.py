# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Read the in-game server indicators across a helper exit and a replacement seat."""
from contextlib import ExitStack
from pathlib import Path
import tempfile
from time import monotonic, sleep

from launcher_live import Network
from online import arguments
from peer import Peer
from run import DLL


class StatusClient(Peer):
    def _launch(self, args, settings):
        status = "".join(Path(__file__).with_name(name).read_text(encoding="utf-8")
                         for name in ("ServerName.lua", "ServerStatus.lua"))
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local Locale = {GetCurrentLanguage = function() return { Type = "en_US" } end}
local Modding = {OpenUserData = function() return {GetValue = function() end} end}
""" + status + """
local duel = DuelRequest
function DuelRequest(text, state)
    if text ~= "duel view roster" then return duel(text, state) end
    local reported = {Game.ChmProbeServerStatus()}
    local seat = reported[1]
    if not seat then return "[]" end
    for _, offset in ipairs({0, 4}) do
        for player = 0, #reported - 2 do
            local icon = {}
            function icon:SetHide(hide) assert(not hide) end
            function icon:SetTextureOffsetVal(x, y) self.value = y - x end
            function icon:SetToolTipString(value) self.tip = value end
            chmConnection(icon, player, offset, reported)
            local code = reported[player + 2]
            assert(icon.value == ({[-1]=96, [0]=96, 32, 0, 32})[code] and icon.tip:find("Dedicated server"))
            local name = "Player " .. (player + 1) .. (player == seat and " (You)" or "")
            assert(chmPlayerName(player, seat) == name and icon.tip:find(name, 1, true))
        end
    end
    return "[" .. table.concat(reported, ",") .. "]"
end
end
""")
        super()._launch(args, settings)


def wait(game, expected, timeout=5):
    until = monotonic() + timeout
    while True:
        actual = game.send("duel view roster")
        if actual == expected:
            print("Roster", actual, flush=True)
            return
        assert monotonic() < until, (expected, actual)
        sleep(.05)


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="roster-", dir=stage))
    print(run, flush=True)
    with ExitStack() as stack:
        def join(seat, name, other=None):
            scope = stack.enter_context(ExitStack())
            link = scope.enter_context(Network(args, stage, run / name, seat, True))
            info = link.event()
            if other:
                wait(other, [0, 2, 1])
            game = stack.enter_context(StatusClient(stage.parent, DLL, link.folder / "client",
                                       link.folder / "Match.Civ5Save", dict(CHM_TEST_LIVE_FRAMES="1"), "duel"))
            link.bind(game)
            assert game.send(f"duel view {seat}")["seat"] == seat
            assert link.event()["joined"] == info["next"] - 1 == 0
            return game, scope

        with StatusClient(stage.parent, DLL, run / "unassigned", stage / "seed/saves/Probe.Civ5Save",
                          dict(CHM_TEST_MP="1", CHM_TEST_SEAT="server"), "duel") as unassigned:
            wait(unassigned, [])
        first, _ = join(0, "first")
        wait(first, [0, 2, 0])
        second, helper = join(1, "second", first)
        wait(first, [0, 2, 2])
        wait(second, [1, 2, 2])
        helper.close()
        wait(first, [0, 2, 0])
        # The old process never receives a new packet. Its stale indicator
        # expires even as periodic server notices keep the first seat online.
        wait(second, [1, -1, -1], timeout=12)
        wait(first, [0, 2, 0])
        replacement, _ = join(1, "replacement", first)
        wait(first, [0, 2, 2])
        wait(replacement, [1, 2, 2])


if __name__ == "__main__":
    main()
