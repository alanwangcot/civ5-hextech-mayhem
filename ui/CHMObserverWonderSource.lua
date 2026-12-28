-- Called by the observer-only wonder tracker. BNW needs neither the
-- augment catalogue nor CHM's command or history APIs.
CHMObserverWonderSource={}
local source=CHMObserverWonderSource
local rush,wall,palace=71,152,162

local function granted(owner,card,elapsed)
    local function matches(e)
        return e.player==owner and e.card==card and (not elapsed or e.turn==elapsed)
    end
    for _,e in ipairs(Game.ChmGetHistory()) do
        if (e.action=="pick" or e.action=="auto" or e.action=="bonus") and matches(e) then return true end
    end
    if Game.ChmGetDevGrants then
        for _,e in ipairs(Game.ChmGetDevGrants(owner)) do
            if matches(e) then return true end
        end
    end
end

-- P11 fills the production bar before the turn the order completes. Read
-- the exact project during CityConstructed, before the toast is queued.
function source.constructed(event)
    if not event.gold and not event.faith and Game.ChmGetDetail then
        event.rushed=Game.ChmGetDetail(event.owner,rush,event.building)==event.cityID
    end
end

function source.card(event)
    if not Game.ChmGetHistory then return end
    local building=GameInfo.Buildings[event.building]
    if event.freeCopy then
        -- P32 may arrive before the capital exists. It gives a separate
        -- free copy without completing the real Great Wall's world class.
        if building.Type=="BUILDING_GREAT_WALL" and granted(event.owner,wall) then return wall end
        return
    end
    if event.rushed then return rush end
    -- P42 calls CreateBuilding directly, outside the normal order queue.
    if building.Type=="BUILDING_FORBIDDEN_PALACE" and not event.constructed
        and granted(event.owner,palace,event.elapsed) then return palace end
end

function source.name(card,L)
    if not card or not Game.ChmGetHistory then return end
    if not CHMCardCatalog then include(L("CHM_English","CHM_TraditionalChinese")) end
    local info=CHMCardCatalog[card]
    return CHMStrings["TXT_KEY_CHM_"..info.code.."_NAME"] or info.code
end
