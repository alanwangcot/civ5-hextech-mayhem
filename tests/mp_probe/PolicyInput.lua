-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- Bind only this popup. Unassigned games retain the native sender.
local chmChange
local policyNetwork = Network
local Network = setmetatable({}, {__index = policyNetwork})
function Network.SendUpdatePolicies(item, isPolicy, acquire)
    if not Game.ChmProbeSubmitPolicy(item, isPolicy, acquire) then
        return policyNetwork.SendUpdatePolicies(item, isPolicy, acquire)
    end
end
function Network.SendChangeIdeology()
    if Game.ChmProbeServerStatus() == nil then return policyNetwork.SendChangeIdeology() end
    if chmChange then
        Game.ChmProbeSubmitIdeology(unpack(chmChange))
        chmChange = nil
    end
end
