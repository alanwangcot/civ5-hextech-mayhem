-- The CHM core broadcasts a single callback for each accepted public use.
-- It skips rejected actions and private unit selection. Never replay history.
CHMObserverAlerts={}

function CHMObserverAlerts.listen(visible,emit)
    if not Game.ChmGetHistory then return end
    GameEvents.ChmAugmentActivated.Add(function(owner,card,index)
        if not visible() then return end
        local e={owner=owner,card=card,index=index,turn=Game.GetGameTurn()}
        -- Snapshot transient public details before another turn or a queued
        -- alert changes the active shield or the scheduled landing.
        if card==88 then
            e.arrival=Game.ChmGetDetail(owner,card,1)
        elseif card==664 then
            e.protected=#Game.ChmGetIronCurtain(owner).shielded
        end
        emit(e)
    end)
end

local function location(index)
    local tile=Map.GetPlotByIndex(index)
    return "("..tile:GetX()..", "..tile:GetY()..")"
end

function CHMObserverAlerts.describe(e,L,ownerName)
    if not CHMCardCatalog then include(L("CHM_English","CHM_TraditionalChinese")) end
    local info=CHMCardCatalog[e.card]
    local title=CHMStrings["TXT_KEY_CHM_"..info.code.."_NAME"] or info.code
    local detail
    if e.card==88 then
        detail=L("Landing T"..e.arrival,"第 "..e.arrival.." 回合抵達").."  "..location(e.index)
    elseif e.card==322 then
        detail=L("Barbarian camp","建立蠻族營地").."  "..location(e.index)
    elseif e.card==664 then
        detail=L(e.protected==1 and "1 unit protected" or e.protected.." units protected",
            e.protected.." 支部隊獲得保護")
    elseif e.card==670 then
        detail=L("Removed a rival's augment","已移除對手的一枚海克斯")
    elseif e.card==477 then
        detail=L("Challenged a rival to a duel","向交戰文明發起單挑")
    elseif e.card==268 then
        detail=L("Levied a city-state's army","已徵召同盟城邦的軍隊")
    else
        detail=L("Augment activated","已啟動海克斯")
    end
    return ownerName.."  ·  "..title,detail
end

-- Source rect in the same five-column atlas as the picker. Keep the
-- destination at the broadcast's icon size, independent of the 128px cells.
function CHMObserverAlerts.icon(e,image)
    local info=CHMCardCatalog[e.card]
    image:SetTexture(info.texture)
    image:SetTextureSizeVal(128,128)
    image:SetTextureOffsetVal(info.cell%5*128,math.floor(info.cell/5)*128)
end
