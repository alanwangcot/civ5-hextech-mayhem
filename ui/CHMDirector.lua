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
    self.cities,self.units,self.shown={},{},{}
    self.unbuilt={}
    self.opening,self.holding,self.highlightUntil=false,false,0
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
local function hotspots(fronts,offer)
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
                    offer(center.plot,"siege",center.owner,2,center.siege+score/100)
                elseif center.count>0 or inRange then
                    -- An undefended city in either side's firing range is
                    -- already a battle, even at full health.
                    offer(center.plot,"battle",center.owner,1,score)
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
            state.expires=self.now+4
        elseif prev and prev.expires and prev.expires>self.now and damage>=prev.damage then
            state.reason,state.expires=prev.reason,prev.expires
        end
        if state.reason then
            local severity=damage/city:GetMaxHitPoints()
            local urgency=state.expires-self.now+(state.reason=="capture" and 5 or 0)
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

local function units(self,player,enemies,history,offer,early)
    local owner,team=player:GetID(),player:GetTeam()
    for unit in player:Units() do
        if not unit:IsDelayedDeath() and not unit:IsDead() and not unit:IsCargo() then
            local plot=unit:GetPlot()
            local soldier=(early or #enemies>0) and (unit:IsCombatUnit() or unit:IsCanAttackRanged())
            if plot and soldier then
                for _,front in ipairs(enemies) do
                    if plot:IsVisible(front.team,false) and not unit:IsInvisible(front.team,false,1) then
                        local cell=contact(front,plot,owner,team)
                        cell.count=cell.count+1
                        if unit:IsCanAttackRanged() then cell.range=math.max(cell.range or 0,unit:Range()) end
                    end
                end
            end
            local role=history and roleFor(unit:GetUnitType())
            if plot and (role or (early and soldier)) then
                local key="u"..owner.."/"..unit:GetID()
                local prev=self.units[key]
                local index=plot:GetPlotIndex()
                local moved=prev and prev.index~=index
                local untilTime=moved and self.now+4 or (prev and prev.moving or 0)
                history[key]={index=index,moving=untilTime}
                local moving=untilTime>self.now
                if role or moving then
                    local score=role=="settler" and 85 or role and 65 or 15
                    if moving then score=score+50 end
                    offer(plot,role or "scout",owner,0,score,key,moving)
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
                cell.owner=player:GetID()
            end
        end
    end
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
    local function add(plot,reason,owner,tier,score)
        shots[#shots+1]={plot=plot,reason=reason,owner=owner,tier=tier,score=score,
            index=plot:GetPlotIndex(),x=plot:GetX(),y=plot:GetY()}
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
    table.sort(shots,function(a,b)
        if a.tier~=b.tier then return a.tier>b.tier end
        if a.score~=b.score then return a.score>b.score end
        return a.index<b.index
    end)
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
                if Map.PlotDistance(shot.x,shot.y,other.x,other.y)<=radius then distinct=false;break end
            end
            if distinct then
                if advance then best=shot;break end
                seen[#seen+1]=shot
                advance=Map.PlotDistance(shot.x,shot.y,last.x,last.y)<=radius
            end
        end
    end
    self.front={x=best.x,y=best.y,turn=turn}
    return best.plot,best.reason,best.owner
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
    local early=Game.GetElapsedGameTurns()<50
    local function offer(plot,reason,owner,tier,score,key,moving)
        local index=plot:GetPlotIndex()
        -- After the opening, ordinary exploration is a last resort. A
        -- moving scout can still appear as part of an actual battle.
        if not early and reason=="scout" then tier=-1 end
        if tier==0 and not moving then
            if last and index==last.index then score=score-120
            elseif self.shown[key] then score=score-55 end
        end
        if not best or tier>best.tier or (tier==best.tier and
            (score>best.score or score==best.score and index<best.index)) then
            best={plot=plot,index=index,reason=reason,owner=owner,tier=tier,score=score,key=key}
        end
    end
    local cityHistory,unitHistory={},{}
    for _,p in ipairs(roster) do
        cities(self,p,cityHistory,offer)
        local enemies=sides[p:GetTeam()]
        units(self,p,enemies,unitHistory,offer,early)
        if #enemies>0 then besieged(p,enemies) end
    end
    self.cities,self.units,self.turn=cityHistory,unitHistory,turn
    local protected,stillAtFront=false,false
    hotspots(fronts,function(plot,reason,owner,tier,score)
        if opening then
            -- A declaration alone is insufficient. Once a live contact
            -- exists, discard peaceful candidates and rank fronts only.
            if not protected then protected=true;best=nil end
            local city=cityHistory[plot:GetPlotIndex()]
            if city and city.reason then
                reason,tier,score=city.reason,2,score+10
            end
            if last and last.tier~=3 and Map.PlotDistance(last.x,last.y,plot:GetX(),plot:GetY())<=2 then
                stillAtFront=true
            end
        end
        offer(plot,reason,owner,tier,score)
    end)
    if protected then
        -- Refresh the label even when the camera was already on this city.
        if not self.holding then last=nil end
        self.holding,self.highlightUntil=true,0
    elseif self.holding then
        -- Leave the camera on the last real front through brief gaps in
        -- visibility. Keep sampling and queuing until the opening ends.
        return
    elseif self.now<self.highlightUntil then
        self.sample=math.min(self.sample,self.highlightUntil)
        return
    else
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
    if not best then return end
    local x,y=best.plot:GetX(),best.plot:GetY()
    if last and last.tier~=3 and (not protected or stillAtFront) then
        local dist=Map.PlotDistance(last.x,last.y,x,y)
        if dist==0 or (dist<=2 and best.tier==1 and last.tier==1) then return end
        local follow=best.key and best.key==last.key and dist>=2
        local hold=(follow or best.tier>last.tier or best.tier==2) and 3 or 9
        if self.now-self.cut<hold then return end
    end
    self.last={x=x,y=y,index=best.index,tier=best.tier,key=best.key}
    self.front=best.tier>0 and {x=x,y=y,turn=turn} or nil
    self.cut=self.now
    if best.key then self.shown[best.key]=self.now+26 end
    return best.plot,best.reason,best.owner
end
