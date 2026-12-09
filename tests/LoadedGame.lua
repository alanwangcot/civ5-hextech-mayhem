-- Read-only FireTuner check. Run in the InGame Lua context after entering a map.
local player=Game.GetActivePlayer()
local build=Game.ChmGetBuildID and Game.ChmGetBuildID()
print("CHM core",build or "not loaded","active player",player)
local schema=DB.Query("SELECT name FROM sqlite_master WHERE type='table' AND name='CHM_Augments'")()
if schema then
    for row in DB.Query("SELECT Tier,COUNT(*) AS Cards FROM CHM_Augments WHERE RoundMask<>0 GROUP BY Tier") do
        print("CHM loaded pool",row.Tier,row.Cards)
    end
else
    print("CHM_Augments missing in the live game database")
end
local panel=ContextPtr:LookUpControl("/InGame/CHMDraft/Shade")
print("CHM panel",panel and (panel:IsHidden() and "hidden" or "visible") or "not mounted")
local draft=player>=0 and Game.ChmGetDraft and Game.ChmGetDraft(player)
if draft then
    print("CHM round",draft.round,"turn",draft.turn,"locked",draft.locked,"gold",Players[player]:GetGold())
    for slot,entry in ipairs(draft.slots) do print("CHM offer",slot,entry.card,"rerolled",entry.rerolled) end
end
