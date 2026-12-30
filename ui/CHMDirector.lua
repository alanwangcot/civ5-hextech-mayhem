-- Local observer camera. Return a live plot only for a new shot. Keep no
-- engine handles across updates: cities change hands and units can disappear.
CHMDirector={}
CHMDirector.__index=CHMDirector

function CHMDirector.new()
    local self=setmetatable({},CHMDirector)
    self:reset()
    return self
end

function CHMDirector:reset(automatic,keepFront)
    self.now,self.sample,self.cut=0,0,0
    self.last,self.turn=nil,nil
    if not keepFront then self.front,self.tour=nil,nil end
    self.cities,self.units,self.shown,self.aired={},{},{},{}
    self.unbuilt,self.losses={},{}
    self.opening,self.holding,self.highlightUntil,self.frontUntil=false,false,0,0
    self.borders,self.sites,self.discoveries={},{},{}
    if automatic then
        self:seedDiscoveries()
        -- A global creation count survives capture and razing. Start with
        -- only unbuilt world wonders each time the director takes over.
        for class in GameInfo.BuildingClasses() do
            if class.MaxGlobalInstances>0 and Game.GetBuildingClassCreatedCount(class.ID)==0 then
                local building=GameInfo.Buildings[class.DefaultBuilding]
                if building then
                    self.unbuilt[#self.unbuilt+1]={class=class.ID,building=building.ID}
                end
            end
        end
    end
end

-- Record every completion at the time we see it, even while covering a
-- front or showing a different highlight. Locate its city only on playback.
local function queueWonders(self)
    for i=#self.unbuilt,1,-1 do
        local w=self.unbuilt[i]
        if Game.GetBuildingClassCreatedCount(w.class)>0 then
            table.remove(self.unbuilt,i)
            self.discoveries[#self.discoveries+1]={kind="wonder",item=w.building}
        end
    end
end

-- One front per pair of opposing major teams. Observers' own visibility
-- would incorrectly include hidden armies, submarines and carrier cargo.
local function wars(roster)
    local fronts,sides={},{}
    for _,player in ipairs(roster) do
        local team=player:GetTeam()
        if not sides[team] then
            sides[team]={}
            for other,enemy in pairs(sides) do
                if other~=team and Teams[team]:IsAtWar(other) then
                    local cells={}
                    fronts[#fronts+1]=cells
                    sides[team][#sides[team]+1]={team=other,cells=cells}
                    enemy[#enemy+1]={team=team,cells=cells}
                end
            end
        end
    end
    return fronts,sides
end

local function contact(front,plot,owner,team)
    local i=plot:GetPlotIndex()
    local cell=front.cells[i]
    if not cell then
        cell={plot=plot,x=plot:GetX(),y=plot:GetY(),owner=owner,team=team,count=0}
        front.cells[i]=cell
    end
    return cell
end

-- Query a bounded neighbourhood in each sparse contact grid, not all
-- possible pairs of units. PlotDistance handles hex rows and map seams.
local radius=4
local smallLimit,quietAfter=4,6
local function hotspots(fronts,offer,quiet)
    if #fronts==0 then return end
    local w,h=Map.GetGridSize()
    local wrapX,wrapY=Map.IsWrapX(),Map.IsWrapY()
    for _,cells in ipairs(fronts) do
        for _,center in pairs(cells) do
            local own,enemy,distance,inRange=0,0,0,false
            for row=center.y-radius,center.y+radius do
                local y=wrapY and row%h or row
                if y>=0 and y<h then
                    for col=center.x-radius,center.x+radius do
                        local x=wrapX and col%w or col
                        local cell=x>=0 and x<w and cells[y*w+x]
                        if cell then
                            local d=Map.PlotDistance(center.x,center.y,x,y)
                            if d<=radius then
                                if center.team==cell.team then own=own+cell.count
                                elseif cell.count>0 then
                                    enemy=enemy+cell.count
                                    if d<=(GameDefines.CITY_ATTACK_RANGE or 2) or d<=(cell.range or 0) then
                                        inRange=true
                                    end
                                end
                                distance=distance+d*cell.count
                            end
                        end
                    end
                end
            end
            if enemy>0 then
                -- Densest contact first. Prefer balanced, central shots on ties.
                local n=own+enemy
                local score=n+math.min(own,enemy)/n-distance/(10*n)
                if center.siege then
                    offer(center.plot,"siege",center.owner,2,center.siege+score/100,true)
                elseif center.city and inRange then
                    -- An undefended city in either side's firing range is
                    -- already a battle, even at full health.
                    offer(center.plot,"battle",center.owner,1,score,true)
                elseif center.count>0 then
                    -- Manual jumps include outposts. In auto mode a small
                    -- field contact needs a hit on this front, not just war.
                    local small=n<=smallLimit
                    if quiet and small and not center.hit then
                        quiet[center.plot:GetPlotIndex()]=true
                    else
                        if center.hit then center.hit.inContact=true end
                        offer(center.plot,"battle",center.owner,1,score,center.city,small)
                    end
                end
            end
        end
    end
end

local function cities(self,player,history,offer)
    local owner=player:GetID()
    for city in player:Cities() do
        local plot=city:Plot()
        local index=plot:GetPlotIndex()
        local prev=self.cities[index]
        local damage=city:GetDamage()
        local state={owner=owner,damage=damage,founded=prev and prev.founded}
        if self.turn and not prev then state.founded=self.now end
        history[index]=state
        -- Remember brief events through the minimum shot hold. A healed
        -- city and a city already damaged on load are not a fresh siege.
        if prev and (owner~=prev.owner or damage>prev.damage) then
            state.reason=owner~=prev.owner and "capture" or "siege"
            state.expires,state.pending=self.now+4,true
        elseif prev and prev.reason and damage>=prev.damage
            and (prev.expires>self.now or (prev.contact and prev.pending)) then
            -- Simultaneous attacks can wait longer than a single shot.
            -- Keep an unseen attack urgent only while the siege is live.
            state.reason,state.expires=prev.reason,prev.expires
            state.pending=prev.pending
        end
        if state.reason then
            local severity=damage/city:GetMaxHitPoints()
            local urgency=math.max(0,state.expires-self.now)+(state.reason=="capture" and 5 or 0)
            offer(plot,state.reason,owner,2,urgency+severity)
        else
            local score=math.min(city:GetPopulation(),25)+(city:IsCapital() and 18 or 0)
            if state.founded and self.now-state.founded<10 then score=105 end
            offer(plot,"city",owner,0,score,"c"..index)
        end
    end
end

-- Resolve the database once per type, including unique and modded units.
local roles={}
local function roleFor(unitType)
    if roles[unitType]==nil then
        local info=GameInfo.Units[unitType]
        local settler=info.Class=="UNITCLASS_SETTLER" or info.Found==true or info.Found==1
        local scout=info.CombatClass=="UNITCOMBAT_RECON" or info.DefaultUnitAI=="UNITAI_EXPLORE"
            or info.DefaultUnitAI=="UNITAI_EXPLORE_SEA"
        roles[unitType]=settler and "settler" or scout and "scout" or false
    end
    return roles[unitType]
end

local function unitKey(owner,id)
    return "u"..owner.."/"..id
end

-- Baseline even at peace: a declaration and the first volley can land
-- between samples. A hit belongs to the original fight, not to a rider
-- or ship that may reach a different outpost before the next sample.
local function watchDamage(self,unit,plot,state,prev,turn)
    state.damage=unit:GetDamage()
    if not prev or not prev.damage then return end
    local hit=prev.hit
    if state.damage>prev.damage then
        hit={x=plot:GetX(),y=plot:GetY(),expires=self.now+quietAfter}
    elseif not prev.inContact or self.turn~=turn or hit.expires<=self.now
        or Map.PlotDistance(hit.x,hit.y,plot:GetX(),plot:GetY())>radius then
        return
    end
    self.sample=math.min(self.sample,hit.expires)
    state.hit=hit
    return state
end

local function units(self,player,enemies,history,offer,early,turn)
    local owner,team=player:GetID(),player:GetTeam()
    for unit in player:Units() do
        if not unit:IsDelayedDeath() and not unit:IsDead() and not unit:IsCargo() then
            local plot=unit:GetPlot()
            local soldier=unit:IsCombatUnit() or unit:IsCanAttackRanged()
            local role=history and roleFor(unit:GetUnitType())
            local hit
            if plot and history and (role or soldier) then
                local key=unitKey(owner,unit:GetID())
                local prev=self.units[key]
                local index=plot:GetPlotIndex()
                local state={index=index}
                history[key]=state
                if soldier then hit=watchDamage(self,unit,plot,state,prev,turn) end
                if role or early then
                    local moved=prev and prev.index~=index
                    state.moving=moved and self.now+4 or (prev and prev.moving or 0)
                    local moving=state.moving>self.now
                    if role or moving then
                        local score=role=="settler" and 85 or role and 65 or 15
                        if moving then score=score+50 end
                        offer(plot,role or "scout",owner,0,score,key,moving)
                    end
                end
            end
            if plot and soldier then
                for _,front in ipairs(enemies) do
                    if plot:IsVisible(front.team,false) and not unit:IsInvisible(front.team,false,1) then
                        local cell=contact(front,plot,owner,team)
                        cell.count=cell.count+1
                        if hit then cell.hit=hit end
                        if unit:IsCanAttackRanged() then cell.range=math.max(cell.range or 0,unit:Range()) end
                    end
                end
            end
        end
    end
end

local function majors()
    local roster={}
    for id=0,GameDefines.MAX_MAJOR_CIVS-1 do
        local p=Players[id]
        if p and p:IsAlive() and not p:IsObserver() then roster[#roster+1]=p end
    end
    return roster
end

local function participants()
    local roster=majors()
    return roster,wars(roster)
end

local function enqueue(self,index,kind,viewer,item)
    local queue=self.discoveries
    -- One location can reveal both a wonder and its owner's border.
    for _,shot in ipairs(queue) do
        if shot.index==index and shot.viewer==viewer then return end
    end
    queue[#queue+1]={index=index,kind=kind,viewer=viewer,item=item}
end

-- BNW learns a border's owner separately from revealing its terrain.
-- Check only teams with discoveries left, using the minimap's existing
-- sweep. The initial pass records prior knowledge without queuing shots.
function CHMDirector:observe(plot,index,owner,opposes)
    local site=self.sites[index]
    if site then
        for team,viewer in pairs(site.pending) do
            if plot:IsRevealed(team,false) then
                site.pending[team]=nil
                if opposes then enqueue(self,index,"natural",viewer,site.feature) end
            end
        end
    end
    local border=self.borders[owner]
    if border then
        for team,viewer in pairs(border) do
            if plot:GetRevealedOwner(team,false)==owner then
                border[team]=nil
                if opposes and opposes(viewer,owner) then enqueue(self,index,"border",viewer,owner) end
            end
        end
        if not next(border) then self.borders[owner]=nil end
    end
end

function CHMDirector:seedDiscoveries()
    local roster=majors()
    local viewers={}
    for _,p in ipairs(roster) do
        local team=p:GetTeam()
        viewers[team]=viewers[team] or p:GetID()
    end
    local function pending(except)
        local list={}
        for team,id in pairs(viewers) do
            if team~=except then list[team]=id end
        end
        return list
    end
    for _,p in ipairs(roster) do
        self.borders[p:GetID()]=pending(p:GetTeam())
    end
    if not Map then return end
    for i=0,Map.GetNumPlots()-1 do
        local plot=Map.GetPlotByIndex(i)
        local feature=plot:GetFeatureType()
        local info=feature>=0 and GameInfo.Features[feature]
        if info and (info.NaturalWonder==true or info.NaturalWonder==1) then
            -- Adjacent tiles of the Great Barrier Reef share one discovery.
            local site
            for dir=0,5 do
                local near=Map.PlotDirection(plot:GetX(),plot:GetY(),dir)
                site=near and self.sites[near:GetPlotIndex()]
                if site and site.feature==feature then break end
                site=nil
            end
            self.sites[i]=site or {feature=feature,pending=pending()}
        end
        self:observe(plot,i,plot:GetOwner())
    end
end

local function nextHighlight(self,roster)
    while #self.discoveries>0 do
        local shot=table.remove(self.discoveries,1)
        if shot.kind=="wonder" then
            for _,player in ipairs(roster) do
                for city in player:Cities() do
                    if city:GetNumRealBuilding(shot.item)>0
                        and city:GetBuildingOriginalOwner(shot.item)==player:GetID() then
                        return city:Plot(),shot.kind,player:GetID(),shot.item
                    end
                end
            end
        else
            local plot=Map.GetPlotByIndex(shot.index)
            local player=Players[shot.viewer]
            if player:IsAlive() and (shot.kind=="natural" or plot:GetOwner()==shot.item) then
                return plot,shot.kind,shot.viewer,shot.item
            end
        end
    end
end

-- Cities are targets, not extra soldiers. Require a visible opponent
-- nearby so a previously damaged city cannot steal the camera on its own.
local function besieged(player,enemies)
    for city in player:Cities() do
        local plot,damage=city:Plot(),city:GetDamage()
        for _,front in ipairs(enemies) do
            if plot:IsVisible(front.team,false) then
                local cell=contact(front,plot,player:GetID(),player:GetTeam())
                if damage>0 then cell.siege=damage/city:GetMaxHitPoints() end
                cell.owner,cell.city=player:GetID(),true
            end
        end
    end
end

local function stronger(a,b)
    if a.tier~=b.tier then return a.tier>b.tier end
    if a.city~=b.city then return a.city end
    if a.score~=b.score then return a.score>b.score end
    return a.index<b.index
end

-- Keep automatic framing wider than the four-tile contact scan. Anchor
-- it to the actual cut so a moving line can eventually leave the frame.
-- Manual jumps can visit every city. Auto separates only real sieges
-- and captures, not undamaged cities among the troops.
local frameRadius=6
local function covers(view,shot,auto)
    if shot.city and (not auto or shot.tier>1) then
        return view.city and view.index==shot.index
    end
    return Map.PlotDistance(view.x,view.y,shot.x,shot.y)<=(auto and frameRadius or radius)
end

-- Mark one small hex area per cut. A long war with many fronts still
-- needs just one lookup per candidate, independent of the number shown.
local function markFront(aired,shot)
    if shot.city then aired["c"..shot.index]=true end
    for dx=-frameRadius,frameRadius do
        for dy=-frameRadius,frameRadius do
            local plot=Map.PlotXYWithRangeCheck(shot.x,shot.y,dx,dy,frameRadius)
            if plot then aired[plot:GetPlotIndex()]=true end
        end
    end
end

local function position(shot)
    return {index=shot.index,x=shot.x,y=shot.y,city=shot.city}
end

local function candidate(plot,reason,owner,tier,score,city)
    return {plot=plot,reason=reason,owner=owner,tier=tier,score=score,city=city==true,
        index=plot:GetPlotIndex(),x=plot:GetX(),y=plot:GetY()}
end

-- Re-score live contacts on each press. Cycle between fronts, not each
-- adjacent unit on a front, and remember coordinates only across presses.
function CHMDirector:hotspot(cycle)
    local roster,fronts,sides=participants()
    for _,p in ipairs(roster) do
        local enemies=sides[p:GetTeam()]
        if #enemies>0 then
            units(self,p,enemies,nil,nil,false)
            besieged(p,enemies)
        end
    end
    local shots={}
    local function add(plot,reason,owner,tier,score,city)
        shots[#shots+1]=candidate(plot,reason,owner,tier,score,city)
    end
    hotspots(fronts,add)
    local tour=#shots==0
    if tour then
        -- With no active front, both keys cycle distinct locations. Use
        -- the director's normal map targets without advancing its timers.
        self.front=nil
        for _,p in ipairs(roster) do
            cities(self,p,{},add)
            units(self,p,{},{},add,false)
        end
        if #shots==0 then self.tour=nil;return end
    end
    table.sort(shots,stronger)
    if tour then
        local previous=self.tour or (self.last and self.last.index)
        local best,seen,advance=shots[1],{},false
        for _,shot in ipairs(shots) do
            if not seen[shot.index] then
                if advance then best=shot;break end
                seen[shot.index]=true
                advance=shot.index==previous
            end
        end
        self.tour=best.index
        return best.plot,best.reason,best.owner
    end
    self.tour=nil
    local turn=Game.GetGameTurn()
    local best=shots[1]
    local last=self.front
    if cycle and last and turn>=last.turn then
        local seen={}
        local advance=false
        for _,shot in ipairs(shots) do
            local distinct=true
            for _,other in ipairs(seen) do
                if covers(other,shot) then distinct=false;break end
            end
            if distinct then
                if advance then best=shot;break end
                seen[#seen+1]=shot
                advance=covers(shot,last)
            end
        end
    end
    self.front=position(best)
    self.front.turn=turn
    return best.plot,best.reason,best.owner
end

-- Cover every live front once before repeating. Store locations only,
-- never queues of units or cities that may be gone by the next cut.
local function chooseFront(self,shots,last)
    local current,activeCity,fresh,other
    for _,shot in ipairs(shots) do
        if last and last.combat and covers(last,shot,true) then
            current=true
            if shot.recent then activeCity=true end
        else
            if not other or stronger(shot,other) then other=shot end
            local shown=self.aired[shot.tier>1 and "c"..shot.index or shot.index]
            -- A new attack merits coverage even on a previously shown front.
            if not shown or shot.urgent then
                if not fresh or stronger(shot,fresh) then fresh=shot end
            end
        end
    end
    local nextShot=fresh or other
    -- Cover simultaneous skirmishes before they expire, without
    -- interrupting an active city attack or cutting faster than 3s.
    local short=fresh and (fresh.urgent or fresh.small)
    if current and (not nextShot or (activeCity and not nextShot.urgent)
        or self.now-self.cut<(short and 3 or 6)) then
        return
    end
    return nextShot,not fresh
end

-- Healing and a return volley can both occur before a single HUD tick.
-- Lower the baseline on healing. Graphics setup can also send a positive
-- damage event for an old wound, so confirm increases in watchDamage.
function CHMDirector:unitDamageChanged(owner,id,damage,previous)
    if damage>previous then
        self:combatChanged()
    else
        local state=self.units[unitKey(owner,id)]
        if state and state.damage then state.damage=math.min(state.damage,damage) end
    end
end

-- A lethal hit can remove the only defender before the next HUD tick.
-- BNW sends UnitPrekill for live removals and delayed cleanup as well.
function CHMDirector:unitKilled(owner,id,kind,x,y,delay,source)
    if not source or source<0 or source>=GameDefines.MAX_MAJOR_CIVS
        or owner>=GameDefines.MAX_MAJOR_CIVS then return end
    local victim,killer=Players[owner],Players[source]
    local team,enemy=victim:GetTeam(),killer:GetTeam()
    if victim:IsObserver() or killer:IsObserver() or team==enemy or not Teams[team]:IsAtWar(enemy) then return end
    local u=victim:GetUnitByID(id)
    if not u or u:GetUnitType()~=kind or u:IsDelayedDeath() or not u:IsDead() or u:IsCargo()
        or not (u:IsCombatUnit() or u:IsCanAttackRanged()) then return end
    local plot=u:GetPlot()
    if not plot then return end
    self.losses[plot:GetPlotIndex()]={owner=owner,team=team,enemy=enemy,
        turn=Game.GetGameTurn(),expires=self.now+quietAfter}
    self.sample=0
end

-- Observe the final owner and damage on the next HUD tick, after any transfer.
function CHMDirector:combatChanged()
    self.sample=0
end

function CHMDirector:update(delta,turnAge)
    local turn=Game.GetGameTurn()
    if self.turn and turn<self.turn then self:reset(true) end
    self.now=self.now+delta
    -- Turn age comes from the HUD clock, independent of camera toggles.
    -- Never let sampling delay a new turn or the end of the protected window.
    local opening=turnAge~=nil and turnAge<15
    if self.turn==turn and self.opening==opening and self.now<self.sample then return end
    if self.turn~=turn or not opening then self.holding=false end
    self.opening,self.sample=opening,self.now+1
    local roster,fronts,sides=participants()
    queueWonders(self)
    local best,last=nil,self.last
    local shots,events={},{}
    local scouts,quiet={},{}
    local early=Game.GetElapsedGameTurns()<50
    local function consider(shot)
        if not best or shot.tier>best.tier or (shot.tier==best.tier and
            (shot.score>best.score or shot.score==best.score and shot.index<best.index)) then
            best=shot
        end
    end
    local function offer(plot,reason,owner,tier,score,key,moving)
        local index=plot:GetPlotIndex()
        if tier>0 then
            -- A newly hit or captured city can outlive its last attacker.
            events[index]=candidate(plot,reason,owner,tier,score,true)
            return
        end
        -- After the opening, ordinary exploration is a last resort. A
        -- moving scout can still appear as part of an actual battle.
        if not early and reason=="scout" then tier=-1 end
        if tier==0 and not moving then
            if last and index==last.index then score=score-120
            elseif self.shown[key] then score=score-55 end
        end
        local shot={plot=plot,index=index,reason=reason,owner=owner,tier=tier,score=score,key=key}
        if reason=="scout" then scouts[#scouts+1]=shot else consider(shot) end
    end
    local cityHistory,unitHistory={},{}
    for _,p in ipairs(roster) do
        cities(self,p,cityHistory,offer)
        local enemies=sides[p:GetTeam()]
        units(self,p,enemies,unitHistory,offer,early,turn)
        if #enemies>0 then besieged(p,enemies) end
    end
    self.cities,self.units,self.turn=cityHistory,unitHistory,turn
    hotspots(fronts,function(plot,reason,owner,tier,score,city,small)
        local index=plot:GetPlotIndex()
        if city then cityHistory[index].contact=true end
        if not events[index] then
            local shot=candidate(plot,reason,owner,tier,score,city)
            shot.small=small
            shots[#shots+1]=shot
        end
    end,quiet)
    for index,loss in pairs(self.losses) do
        if loss.turn~=turn or loss.expires<=self.now or not Teams[loss.team]:IsAtWar(loss.enemy) then
            self.losses[index]=nil
        elseif not events[index] then
            self.sample=math.min(self.sample,loss.expires)
            local shot=candidate(Map.GetPlotByIndex(index),"battle",loss.owner,1,1)
            shot.small=true
            shots[#shots+1]=shot
        end
    end
    -- A quiet picket must not sneak back into the tour as a moving scout.
    for _,shot in ipairs(scouts) do
        if not quiet[shot.index] then consider(shot) end
    end
    local cityAction=false
    for index,event in pairs(events) do
        local state=cityHistory[index]
        if state.contact or state.expires>self.now then
            if last and last.city and last.index==index then state.pending=false end
            event.urgent=state.pending
            event.recent=state.expires>self.now
            if event.urgent then event.score=event.score+10 end
            shots[#shots+1]=event
            cityAction=true
        end
    end

    local protected=opening and #shots>0
    if protected then
        -- Enter combat immediately, including on the current city tile.
        if not self.holding and not (last and last.combat) then last=nil end
        self.holding=true
    elseif self.holding then
        -- Leave the camera on the last real front through brief gaps in
        -- visibility. Keep sampling and queuing until the opening ends.
        return
    end

    -- Hits and captures can interrupt a running highlight. After a cutaway
    -- count six seconds from the actual return, even if the front changes.
    if self.highlightUntil>0 then
        if not protected and not cityAction and self.now<self.highlightUntil then
            self.sample=math.min(self.sample,self.highlightUntil)
            return
        end
        self.highlightUntil=0
        if #shots>0 then self.frontUntil=self.now+6 end
    end
    if #shots==0 then self.frontUntil=0 end
    if self.now<self.frontUntil then
        self.sample=math.min(self.sample,self.frontUntil)
    elseif not protected and not cityAction then
        local target,reason,owner,item=nextHighlight(self,roster)
        if target then
            self.highlightUntil=self.now+3
            self.last={index=target:GetPlotIndex(),tier=3}
            return target,reason,owner,item
        end
    end
    for key,expires in pairs(self.shown) do
        if expires<=self.now then self.shown[key]=nil end
    end
    if #shots>0 then
        local restart
        best,restart=chooseFront(self,shots,last)
        if not best then return end
        if last and last.tier<=0 and not best.small and self.now-self.cut<3 then return end
        if restart then self.aired={} end
        if best.city then cityHistory[best.index].pending=false end
        self.front=position(best)
        self.front.small=best.small
        self.front.turn,self.front.combat,self.front.tier=turn,true,best.tier
        markFront(self.aired,best)
        self.last=self.front
    else
        self.aired={}
        if not best then return end
        local x,y=best.plot:GetX(),best.plot:GetY()
        if last and last.tier~=3 and not last.small then
            local dist=Map.PlotDistance(last.x,last.y,x,y)
            if dist==0 then return end
            local follow=best.key and best.key==last.key and dist>=2
            if self.now-self.cut<((follow or best.tier>last.tier) and 3 or 9) then return end
        end
        self.last={x=x,y=y,index=best.index,tier=best.tier,key=best.key}
        self.front=nil
    end
    self.cut=self.now
    if best.key then self.shown[best.key]=self.now+26 end
    return best.plot,best.reason,best.owner
end
