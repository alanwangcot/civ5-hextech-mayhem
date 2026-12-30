-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- In the private tech popup and tree, bind the engine-owned sender in this context.
-- Keep all unrelated network calls and ordinary sessions on the original API.
local engineNetwork = Network
Network = setmetatable({}, {__index = engineNetwork})
function Network.SendResearch(tech, free, steal, shift)
    if not Game.ChmProbeSubmitResearch(tech, free, steal, shift) then
        return engineNetwork.SendResearch(tech, free, steal, shift)
    end
end
