-- Only the observer HUD adds a carry. The map stream and the native ledger
-- keep their per-load counters so the web viewer can reconstruct its own log.
CHMObserverRuins={}
local db,session

local function matchKey(players)
    local parts={}
    for _,p in ipairs(players) do
        local player=Players[p.id]
        -- Starting plots are serialized even when capitals move or are lost.
        local plot=player:GetStartingPlot()
        parts[#parts+1]=table.concat({p.id,player:GetCivilizationType(),
            plot and plot:GetX() or -1,plot and plot:GetY() or -1},",")
    end
    return table.concat(parts,"/")
end

local function load(data)
    if not Modding or not Modding.OpenUserData or not data.players[1] or data.players[1].ruins==nil then return end
    if session and session.start==data.startTurn then return session end
    db=db or Modding.OpenUserData("CHM Observer Ruins",1)
    if not db then return end
    local key=matchKey(data.players)
    local old=db.GetValue(key) or ""
    local start=data.startTurn
    local since=math.min(start,tonumber(old:match("^(%d+)|")) or start)
    local s={start=start,since=since,key=key,base={},seen={},history=since.."|"}
    -- One turn/player pair per pickup. Discard the abandoned timeline,
    -- including pickups made on the turn we're about to replay.
    for turn,id in old:gmatch("(%d+),(%d+)|") do
        if tonumber(turn)<start then
            s.history=s.history..turn..","..id.."|"
            id=tonumber(id)
            s.base[id]=(s.base[id] or 0)+1
        end
    end
    if old~=s.history then db.SetValue(key,s.history) end
    session=s
    return s
end

function CHMObserverRuins.apply(data)
    local s=load(data)
    if not s then return end
    for _,p in ipairs(data.players) do
        p.ruinTotal=(s.base[p.id] or 0)+p.ruins
        p.ruinsSince=s.since
    end
end

function CHMObserverRuins.reset()
    session=nil
end

function CHMObserverRuins.advance()
    -- BNW has advanced the turn counter. Include the last actions of the
    -- previous turn even when the spectator never opened the panel.
    local read=Game.ChmObserverLedger or Game.ChmObserverSnapshot
    if not read or not CHMObserverData.available() or not Modding then return end
    local data=read()
    if not data or data.turn<=data.startTurn then return end
    local s=load(data)
    if not s then return end
    local before=s.history
    for _,p in ipairs(data.players) do
        for i=(s.seen[p.id] or 0)+1,p.ruins do
            s.history=s.history..(data.turn-1)..","..p.id.."|"
        end
        s.seen[p.id]=p.ruins
    end
    if before~=s.history then db.SetValue(s.key,s.history) end
end
