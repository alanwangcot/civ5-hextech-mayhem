-- BNW sends its notifications to living players who know the participants.
-- Observe the public outcomes directly, without reading anyone's inbox.
CHMObserverDiplomacy={}
local seat,turn,previous
local queue={}

function CHMObserverDiplomacy.clear()
    queue={}
end

local function watching()
    return seat and CHMObserverData.available() and Game.GetActivePlayer()==seat and Game.GetGameTurn()>=turn
end

local function announce(kind,owner,target)
    queue[#queue+1]={kind=kind,owner=owner,target=target,turn=Game.GetGameTurn()}
end

local function major(id)
    local p=id>=0 and id<GameDefines.MAX_MAJOR_CIVS and Players[id]
    if p and p:IsAlive() and not p:IsObserver() then return p end
end

-- CvTeam calls each hook once with team IDs in declaration order. In
-- contrast WarStateChanged is raised twice, once from each perspective.
local function change(kind,first,second)
    if not watching() or first==second then return end
    local a,b=Teams[first]:GetLeaderID(),Teams[second]:GetLeaderID()
    if major(a) and major(b) then announce(kind,a,b) end
end

if GameEvents and GameEvents.DeclareWar then
    GameEvents.DeclareWar.Add(function(a,b) change("war",a,b) end)
end
if GameEvents and GameEvents.MakePeace then
    GameEvents.MakePeace.Add(function(a,b) change("peace",a,b) end)
end

function CHMObserverDiplomacy.update(visible)
    if not visible or not CHMObserverData.available() then
        seat,previous=nil,nil
        CHMObserverDiplomacy.clear()
        return
    end
    if not watching() then
        seat,previous=Game.GetActivePlayer(),{}
        CHMObserverDiplomacy.clear()
    end
    turn=Game.GetGameTurn()
    -- There is no observer hook for accepted declarations or agreements.
    -- Establish a silent baseline on join, reload and returning to the HUD.
    local current={}
    local function sample(kind,a,b,flag,owner,target)
        local key=kind..a.."/"..b
        if flag and previous[key]==false then announce(kind,owner or a,target or b) end
        current[key]=flag
    end
    local ids,leaders={},{}
    for id=0,GameDefines.MAX_MAJOR_CIVS-1 do
        local p=major(id)
        if p then
            ids[#ids+1]=id
            local team=p:GetTeam()
            leaders[team]=leaders[team] or id
        end
    end
    for i,a in ipairs(ids) do
        local x=Players[a]:GetTeam()
        for j=i+1,#ids do
            local b=ids[j]
            local y=Players[b]:GetTeam()
            if x~=y then
                sample("friendship",a,b,Players[a]:IsDoF(b))
                sample("denounce",a,b,Players[a]:IsDenouncedPlayer(b))
                sample("denounce",b,a,Players[b]:IsDenouncedPlayer(a))
                -- Agreements apply to the entire team. Emit once, even
                -- with multiple members or a change of team leader.
                if leaders[x]==a and leaders[y]==b then
                    local lo,hi=math.min(x,y),math.max(x,y)
                    sample("pact",lo,hi,Teams[x]:IsDefensivePact(y),a,b)
                    sample("research",lo,hi,Teams[x]:IsHasResearchAgreement(y),a,b)
                end
            end
        end
    end
    previous=current
end

function CHMObserverDiplomacy.take()
    if #queue>0 and watching() then return table.remove(queue,1) end
end

function CHMObserverDiplomacy.describe(event,L,a,b)
    local kind=event.kind
    if kind=="war" then return L("War declared","戰爭爆發"),L(a.." against "..b,a.." 向 "..b.." 宣戰") end
    if kind=="denounce" then return L("Denouncement","公開譴責"),L(a.." denounces "..b,a.." 譴責 "..b) end
    local pair=L(a.." and "..b,a.." 與 "..b)
    if kind=="peace" then return L("Peace treaty","簽訂和平條約"),pair end
    if kind=="friendship" then return L("Declaration of Friendship","友好宣言"),pair end
    if kind=="pact" then return L("Defensive pact","共同防禦條約"),pair end
    if kind=="research" then return L("Research agreement","研究協定"),pair end
end
