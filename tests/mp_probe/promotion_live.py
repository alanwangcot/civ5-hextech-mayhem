# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the staged unit panel's promotion callback on an SDK player."""
import os
from pathlib import Path

from launcher_live_turns import Player


class PromotionPlayer(Player):
    def _launch(self, args, settings):
        game = Path(args[args.index("--game-dir") + 1])
        panel = game / "Assets/DLC/Expansion2/UI/InGame/WorldView/UnitPanel.lua"
        if os.getenv("CHM_TEST_EUI"):
            panel = Path(os.environ["CHM_TEST_EUI"]) / "UnitPanel/UnitPanel.lua"
        source = panel.read_text(encoding="utf-8-sig")
        start = source.index("function OnUnitActionClicked(")
        callback = source[start:source.index("\nend", start) + 4]
        lua = '''
do
local old = DuelRequest
function DuelRequest(text, state)
    local g_activePlayer = Players[Game.GetActivePlayer()]
    if text == "duel view promotion" then
        for unit in g_activePlayer:Units() do
            if unit:IsPromotionReady() and not unit:IsDelayedDeath() then
                local best
                for row in GameInfo.UnitPromotions() do
                    if (not best or row.ID < best) and unit:CanPromote(row.ID, -1) then best = row.ID end
                end
                return string.format("[%d,%d]", unit:GetID(), assert(best))
            end
        end
        return "false"
    end
    local uid, item = text:match("^duel view promote (%d+) (%d+)$")
    if not uid then return old(text, state) end
    uid, item = tonumber(uid), tonumber(item)
    assert(ProbeSelect(uid))
    local unit = g_activePlayer:GetUnitByID(uid)
    local level, damage = unit:GetLevel(), unit:GetDamage()
    local bOkayToProcess = true
    local Events = {AudioPlay2DSound = function() end}
    local %CALLBACK%
    for index, action in pairs(GameInfoActions) do
        if action.SubType == ActionSubTypes.ACTIONSUBTYPE_PROMOTION and action.CommandData == item then
            OnUnitActionClicked(index)
            assert(unit:GetLevel() == level and unit:GetDamage() == damage)
            return string.format('{"sent":%d,"order":[%s]}', ProbeNativeSends(),
                table.concat({Game.ChmProbeOrder(Game.GetActivePlayer())}, ","))
        end
    end
    error("Missing promotion action " .. item)
end
end
'''
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write(lua.replace("%CALLBACK%", callback))
        super()._launch(args, settings)
