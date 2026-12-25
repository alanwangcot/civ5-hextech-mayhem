-- Called by the observer-only wonder tracker. BNW needs neither the
-- augment catalogue nor CHM's command or history APIs.
CHMObserverWonderSource={}
local source=CHMObserverWonderSource
local rush,wall,palace=71,152,162
local ready={}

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

function source.reset()
    ready={}
end

function source.sample()
    if not Game.ChmGetRemaining then return end
    for id=0,GameDefines.MAX_MAJOR_CIVS-1 do
        local player=Players[id]
        ready[id]=player and player:IsAlive() and not player:IsObserver() and Game.ChmGetRemaining(id,rush)>0
    end
end

-- P11 consumes the era charge immediately before popOrder calls
-- CityConstructed. Sample in that callback to distinguish two completions
-- in the same turn. Confirm ownership because removal also clears charges.
function source.constructed(event)
    if not Game.ChmGetRemaining then return end
    local owner=event.owner
    local before=ready[owner]
    ready[owner]=Game.ChmGetRemaining(owner,rush)>0
    if before and not ready[owner] and not event.gold and not event.faith and granted(owner,rush) then
        event.rushed=true
    end
end

function source.card(p,event)
    if not Game.ChmGetHistory then return end
    local building=GameInfo.Buildings[event.building]
    if event.freeCopy then
        -- P32 may arrive before the capital exists. It gives a separate
        -- free copy without completing the real Great Wall's world class.
        if building.Type=="BUILDING_GREAT_WALL" and granted(event.owner,wall) then return wall end
        return
    end
    if event.rushed then return rush end
    -- The dev ledger also covers a pick and an immediate rush between
    -- samples. Match the actual purchase, never a treasury change.
    if p and p.id==event.owner then
        for _,cost in ipairs(p.purchases) do
            if cost.label=="Rush wonder" and cost.kind=="building" and cost.item==event.building
                and cost.city==event.cityID and cost.turn==event.turn then return rush end
        end
    end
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
