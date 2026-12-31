-- Copyright (c) 2026 Alan Wang
-- The stock and EUI buttons must find their original renderer beside the
-- executable, including while the private mod is running an ordinary save.
local previous = DuelRequest
function DuelRequest(text, state)
    if text ~= "duel view menu" then return previous(text, state) end
    Locale.GetCurrentLanguage = function() return {Type="en_US"} end
    Locale.LookupLanguage = function(_, key) return Locale.Lookup(key) end
    if eui then
        -- The headless UI has no parent controls. Let EUI run its Lua caches.
        MouseOverStrategicViewResource = function() end
        function ContextPtr:LookUpControl()
            return {GetID=function() return "InGame" end, LoadNewContext=function() end}
        end
        include("UserInterfaceSettings")
        include("GameInfoCache")
        assert(GameInfoCache and UserInterfaceSettings)
    end
    for _, id in ipairs({"TechPanel", "TechPopup", "TechTree"}) do
        CHMTechButtonsLoaded = nil
        ContextPtr.GetID = function() return id end
        Controls = {TechTreeScrollPanel=id == "TechTree"}
        local sent = 0
        local engine = {SendResearch=function() sent = sent + 1 end}
        Network = engine
        include("TechButtonInclude")
        -- Plain Brave New World keeps its own copy of this file.
        assert((CHMTechButtonsLoaded or not Game.ChmGetHistory) and type(AddSmallButtonsToTechButton) == "function")
        assert((Network == engine) == (id == "TechPanel"))
        Network.SendResearch(4, 0, -1, false)
        assert(sent == 1)
    end
    return "true"
end
