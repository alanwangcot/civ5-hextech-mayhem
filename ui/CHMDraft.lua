include("InstanceManager")
include("FLuaVector")
include("IconSupport")
include("CHMActions")
include("CHMPoolSGActions")
print("Hextech Mayhem UI",ContextPtr:GetID(),Game.ChmGetBuildID and Game.ChmGetBuildID())

local cardManager = InstanceManager:new("CHMCard", "Root", Controls.Cards)
local rows = InstanceManager:new("CHMRow", "Row", Controls.Rows)
local headers = InstanceManager:new("CHMPlayerHeader","HeaderRow",Controls.Rows)
local targets = InstanceManager:new("CHMTargetCard","TargetRow",Controls.Rows)
local tierKeys = {"SILVER", "GOLD", "PRISMATIC"}
local stages = {"R1","R2","R3","R4","R5","R6","R7","R8"}
local infantryCards = {[40]=true,[49]=true,[63]=true,[75]=true,[79]=true,[84]=true}
local currentTab, actionCard, mapCard = "draft", nil, nil
local openTargets, updateCurtain
local overWorld=true
local actor, shownRound, shownTurn = -1, 0, -1
local confirmRemoval
local actionRound
local hasTargets=false
local draw
local active={}
local PICK, REROLL, USE, DEV_GRANT, DEV_REVOKE = 1171,1172,1173,1174,1175
local pending, notice
local draftLocks={}
local loadScreenClosed=false
local toastRound
-- A new hand announces its tier: each tier has its own, grander stinger (sounds/, tools/make_chm_sounds.py).
local revealSounds={"AS2D_CHM_REVEAL_SILVER","AS2D_CHM_REVEAL_GOLD","AS2D_CHM_REVEAL_PRISMATIC"}
local developer=Game.ChmIsDeveloper and Game.ChmIsDeveloper()
-- seat is the major civ whose augments the developer panel changes.
local dev={tier=0,stage=0,ownership=0,activation=0,page=1,query="",terms={},text="",seat=-1,shown="",changedAt=-1}
-- Seconds of UI time, counted by the panel's per-frame update.
local uiClock=0
local devRows=developer and InstanceManager:new("CHMDevCard","Row",Controls.Rows)
-- Stock text colours closest to the silver, gold and prismatic card frames.
local tierColors={"[COLOR_BUILDING_TEXT]","[COLOR_SELECTED_TEXT]","[COLOR_PLAYER_PURPLE_TEXT]"}

local language = string.upper(Locale.GetCurrentLanguage().Type)=="ZH_HANT_HK" and "zh_Hant_HK" or "en_US"
if developer then
    include(language=="en_US" and "CHM_TraditionalChinese" or "CHM_English")
    dev.other=CHMStrings
end
include(language=="en_US" and "CHM_English" or "CHM_TraditionalChinese")
local function tr(key, ...)
    if key:sub(1,12)=="TXT_KEY_CHM_" then
        local value=CHMStrings[key]
        if not value then return Locale.ConvertTextKey(key,...) end
        if select("#",...)==0 then return value end
        local args={...}
        return (value:gsub("{(%d+)_[^}]+}",function(n) return tostring(args[tonumber(n)]) end))
    end
    return Locale.LookupLanguage(language,key)
end
local function ui(key, ...) return tr("TXT_KEY_CHM_UI_"..key, ...) end
-- The team's major-war count excludes city-states and barbarians.
function CHMUseWarToasts()
    local id=Game.GetActivePlayer()
    return id>=0 and Game.IsGameMultiPlayer() and Teams[Players[id]:GetTeam()]:GetAtWarCount(true)>0
end
include("CHMWonderCompletion")
Controls.DraftToastTitle:SetText(ui("PICKS"))
Controls.DraftToast:SetToolTipString(ui("PICK_BEFORE_END"))
Controls.MapHint:SetText(ui("SELECT_PLOT"))
Controls.DraftLabel:SetText(tr("TXT_KEY_CHM_DRAFT"))
Controls.OwnedLabel:SetText(tr("TXT_KEY_CHM_OWNED"))
Controls.LedgerLabel:SetText(ui("LEDGER_TAB"))
Controls.CloseLabel:SetText(ui("CLOSE"))
Controls.BackLabel:SetText(tr("TXT_KEY_CHM_OWNED"))
Controls.Back:SetToolTipString(ui("BACK_TIP"))
Controls.MapCancelLabel:SetText(ui("MAP_CANCEL"))
Controls.LauncherLabel:SetText(ui("LAUNCHER"))
Controls.Launcher:SetToolTipString(ui("TOGGLE_HINT"))
Controls.DevTab:SetHide(not developer)
local function cardCode(card)
    return CHMCardCatalog[card].code
end
local function cardKey(card)
    return "TXT_KEY_CHM_"..cardCode(card)
end
local function name(card) return tr(cardKey(card).."_NAME") end
local function tierName(tier) return tr("TXT_KEY_CHM_TIER_"..tierKeys[tier+1]) end
include("CHMTierPanel")
local tierPanel=CHMCreateTierPanel(ui,tierName,tierColors)
local function offer(card, round, prize, viewer, savedUnit)
    local stage = stages[round]
    if card == 56 and prize and prize > 0 then
        local kind = ({"GOLD","PROD","FOOD","CULTURE","FAITH","SCIENCE"})[prize]
        return tr("TXT_KEY_CHM_G26_PREVIEW", tr("TXT_KEY_CHM_G26_"..kind.."_"..stage))
    end
    if infantryCards[card] then
        local unit = savedUnit or (viewer and Game.ChmGetInfantry and Game.ChmGetInfantry(viewer,card,round))
        if unit then return tr(cardKey(card).."_PREVIEW_"..stage,tr(GameInfo.Units[unit].Description)) end
    end
    local text=tr(cardKey(card).."_HELP_"..stage)
    if card==748 and actor>=0 and (not viewer or viewer==actor) then
        return text.."[NEWLINE]"..ui("LONG_COUNT",Game.ChmGetDetail(actor,card,0),Game.ChmGetDetail(actor,card,1))
    end
    return text
end
local playtestNote=ui("PLAYTEST_NOTE")
local function withPlaytestNote(card,text)
    return CHMCardCatalog[card].playtest and (text.."[NEWLINE]"..playtestNote) or text
end
local function detailed(card, round) return withPlaytestNote(card,tr(cardKey(card).."_DETAIL_"..stages[round])) end
-- Card copy runs from below the name to the frame's inner edge. Long copy first drops to the
-- small font, then stops at a word with a hint; the card's tooltip always has the full text.
local cardCopyBottom=354
local function trimEnd(s)
    local trimmed
    repeat
        trimmed=false
        s=s:gsub("[%s,;:%.]+$","")
        for _,mark in ipairs({"，","、","；","：","。"}) do
            if s:sub(-#mark)==mark then s=s:sub(1,-#mark-1);trimmed=true end
        end
    until not trimmed
    return s
end
local function fitCopy(view,text)
    local top=math.max(239,215+view.Name:GetSizeY())
    view.Help:SetOffsetY(top)
    view.MoreHint:SetHide(true)
    for _,font in ipairs({"TwCenMT16","TwCenMT14"}) do
        view.Help:SetFontByName(font)
        view.Help:SetText(text)
        if view.Help:GetSizeY()<=cardCopyBottom-top then return end
    end
    view.MoreHint:SetHide(false)
    local room=cardCopyBottom-top-view.MoreHint:GetSizeY()
    -- Cut before a space or a CJK character, never inside [ICON_...] style markup.
    local cuts,depth,i={},0,1
    while i<=#text do
        local b=text:byte(i)
        if b==91 then depth=depth+1 elseif b==93 then depth=math.max(0,depth-1)
        elseif depth==0 and (b==32 or b>=0xE3) and i>1 then cuts[#cuts+1]=i-1 end
        i=i+1
        while i<=#text and text:byte(i)>=0x80 and text:byte(i)<0xC0 do i=i+1 end
    end
    local low,high,best=1,#cuts,ui("ELLIPSIS")
    while low<=high do
        local middle=math.floor((low+high)/2)
        local candidate=trimEnd(text:sub(1,cuts[middle]))..ui("ELLIPSIS")
        view.Help:SetText(candidate)
        if view.Help:GetSizeY()<=room then best=candidate;low=middle+1 else high=middle-1 end
    end
    view.Help:SetText(best)
end
local function playerLabel(id)
    local civ = GameInfo.Civilizations[Players[id]:GetCivilizationType()]
    local nick = Game.ChmGetPlayerLabel(id) or tostring(id)
    return civ and (nick.."  /  "..tr(civ.ShortDescription)) or nick
end
local wonderRaces, wonderOwner, previousRaces = {}, nil, nil
local wonderElapsed=0
Controls.WonderTitle:SetText(name(269))
local function notifyPlayer(player, title, text, x, y)
    Players[player]:AddNotification(NotificationTypes.NOTIFICATION_GENERIC,text,title,x or -1,y or -1,-1)
end
local function racePosition(ours, theirs)
    if ours<0 or theirs<0 then return "RACE_UNKNOWN",0 end
    local delta=theirs-ours
    if delta==0 then return "RACE_TIED",0 end
    return delta>0 and "RACE_AHEAD" or "RACE_BEHIND", math.abs(delta)
end
-- English uses the key's _ONE form for a single turn.
local function counted(key, n, ...)
    if language=="en_US" and n==1 then return ui(key.."_ONE",n,...) end
    return ui(key,n,...)
end
local function refreshWonderTracker()
    if not Game.ChmGetWonderRaces then return end
    local player=Game.GetActivePlayer()
    if wonderOwner~=player then previousRaces=nil;wonderOwner=player end
    local byWonder, ordered={},{}
    for _,entry in ipairs(Game.ChmGetWonderRaces()) do
        local race=byWonder[entry.building]
        if not race then
            race={building=entry.building,rivals={}}
            byWonder[entry.building]=race;ordered[#ordered+1]=race
        end
        if entry.player==player then race.turns=entry.turns
        else race.rivals[#race.rivals+1]=entry end
    end
    wonderRaces=ordered
    local lines, statuses, alerts={},{},{}
    for _,race in ipairs(ordered) do
        local wonder=tr(GameInfo.Buildings[race.building].Description)
        local closest
        for _,rival in ipairs(race.rivals) do
            local key, turns=racePosition(race.turns,rival.turns)
            local id=race.building..":"..rival.player
            statuses[id]=key
            if previousRaces and previousRaces[id]~=key then
                alerts[#alerts+1]=ui("RACE_VS",wonder,playerLabel(rival.player),counted(key,turns))
            end
            if not closest or (rival.turns>=0 and (closest.turns<0 or rival.turns<closest.turns)) then closest=rival end
        end
        local eta=race.turns>=0 and counted("RACE_ETA",race.turns) or ui("RACE_STALLED")
        local summary=ui("RACE_NO_RIVALS")
        if closest then
            local key, turns=racePosition(race.turns,closest.turns)
            summary=counted(key,turns)
        end
        lines[#lines+1]=ui("RACE_TRACKER_LINE",wonder,eta,summary)
    end
    previousRaces=statuses
    Controls.WonderTracker:SetHide(#lines==0 or mapCard~=nil)
    local text=table.concat(lines,"[NEWLINE]")
    if Controls.WonderLines:GetText()~=text then
        Controls.WonderLines:SetText(text)
        Controls.WonderStack:CalculateSize()
        Controls.WonderStack:ReprocessAnchoring()
        local height=math.min(126,Controls.WonderLines:GetSizeY()+4)
        Controls.WonderScroll:SetSizeY(height)
        Controls.WonderScroll:CalculateInternalSize()
        Controls.WonderTracker:SetSizeY(height+30)
    end
    for _,message in ipairs(alerts) do notifyPlayer(player,name(269),message) end
end
GameEvents.ChmRewardReceived.Add(function(player,card,kind,amount,unit)
    if player~=Game.GetActivePlayer() then return end
    local title=CHMCardCatalog[card] and name(card) or tr("TXT_KEY_CHM_TITLE")
    local reward=kind==0 and ui("REWARD_UNITS",amount,tr(GameInfo.Units[unit].Description)) or ui("REWARD_GOLD",amount)
    local message=CHMCardCatalog[card] and ui("REWARD_FROM_AUGMENT",title,reward) or ui("REWARD_RECEIVED",reward)
    notifyPlayer(player,title,message)
end)
GameEvents.ChmAugmentActivated.Add(function(player,card,index)
    local recipient=Game.GetActivePlayer()
    if recipient<0 then return end
    local civ=GameInfo.Civilizations[Players[player]:GetCivilizationType()]
    local tile=index>=0 and Map.GetPlotByIndex(index)
    local x,y=tile and tile:GetX(),tile and tile:GetY()
    local message=card==322 and ui("CAMP_PLACED",tr(civ.ShortDescription),name(card),x,y)
        or ui("AUGMENT_ACTIVATED",tr(civ.ShortDescription),name(card))
    notifyPlayer(recipient,message,message,x,y)
    if card==664 then updateCurtain() end
end)
-- Players rarely read grid coordinates, so a unit is placed by its nearest city.
local function unitLabel(unit)
    local tile=unit:GetPlot()
    local x,y=tile:GetX(),tile:GetY()
    local where,nearest="("..x..", "..y..")",nil
    for city in Players[actor]:Cities() do
        local d=Map.PlotDistance(x,y,city:GetX(),city:GetY())
        if not nearest or d<nearest then
            nearest=d
            where=d==0 and ui("IN_CITY",city:GetName()) or counted("TILES_FROM",d,city:GetName())
        end
    end
    return tr(GameInfo.Units[unit:GetUnitType()].Description).."  ·  "..where
end
-- The unit selected on the map comes first: select it, then open the action.
local function ownUnits(p)
    local head=UI.GetHeadSelectedUnit()
    local selected=head and head:GetOwner()==actor and head:GetID()
    local list={}
    for unit in p:Units() do
        if unit:GetID()==selected then table.insert(list,1,unit) else list[#list+1]=unit end
    end
    return list,selected
end
-- Map picks outline tiles in a highlight style no stock screen uses, so clearing it touches only ours.
-- Iron Curtain's units share the style, so leaving a pick repaints them.
local mapStyle="TempBorder"
local mapColors={candidate=Vector4(0.42,0.86,0.8,1),valid=Vector4(1,0.84,0.38,1),invalid=Vector4(0.95,0.3,0.24,1),
    marked=Vector4(0.6,0.66,0.76,1),shielded=Vector4(0.86,0.93,1,1)}
-- candidates: the tiles a pick may choose; in a unit pick, the units there that may be chosen.
local candidates,hovered,hoverColor,rowHover,mapBack,mapUnits={},nil,nil,nil,nil,false
local mountainSource
local curtain,curtainUnits={},{}
local function mapOption(card) return card==88 and -1 or 0 end
-- Keep a selected mountain gold. Elsewhere the cursor takes precedence over other outlines.
local function outline(index)
    local tile=Map.GetPlotByIndex(index)
    local color=index==mountainSource and mapColors.valid or index==hovered and hoverColor
        or index==rowHover and mapColors.valid
        or candidates[index] and mapColors.candidate or curtain[index]
    Events.SerialEventHexHighlight(ToHexFromGrid(Vector2(tile:GetX(),tile:GetY())),color~=nil,color or mapColors.valid,mapStyle)
end
local function leaveMap()
    local repaint=mapCard or rowHover
    if repaint then Events.ClearHexHighlightStyle(mapStyle) end
    if mountainSource then
        mountainSource=nil
        Controls.MapCancelLabel:SetText(ui("MAP_CANCEL"))
    end
    mapCard,mapBack,candidates,hovered,rowHover,mapUnits=nil,nil,{},nil,nil,false
    if repaint then for index in pairs(curtain) do outline(index) end end
    Controls.MapMode:SetHide(true)
end
-- Iron Curtain's protected units are outlined for everyone who can see them. Units marked for
-- the next activation are outlined for their owner alone.
updateCurtain=function()
    local shown,tracked={},{}
    local me=Game.GetActivePlayer()
    local team=me>=0 and Players[me]:GetTeam()
    for id=0,GameDefines.MAX_MAJOR_CIVS-1 do
        local p=Players[id]
        if team and p:IsAlive() then
            local lists=Game.ChmGetIronCurtain(id)
            tracked[id]={}
            for _,kind in ipairs({"marked","shielded"}) do
                for _,unitID in ipairs(lists[kind]) do
                    tracked[id][unitID]=true
                    local unit=p:GetUnitByID(unitID)
                    local tile=unit and unit:GetPlot()
                    if tile and tile:IsVisible(team,false) and not unit:IsInvisible(team,false) then
                        shown[tile:GetPlotIndex()]=mapColors[kind]
                    end
                end
            end
        end
    end
    local old=curtain
    curtain,curtainUnits=shown,tracked
    for index in pairs(old) do if not shown[index] then outline(index) end end
    for index in pairs(shown) do outline(index) end
end
local function setRowHover(index)
    local old=rowHover
    rowHover=index
    if old then outline(old) end
    if index then outline(index) end
end
local function setMapHint(text)
    Controls.MapHint:SetText(text)
    Controls.MapMode:SetSizeY(math.max(64,Controls.MapHint:GetSizeY()+42))
end
local function clearStatus() Controls.Status:SetText("") end
local function hide()
    Controls.Shade:SetHide(true)
    leaveMap()
    notice=nil
    Controls.WonderTracker:SetHide(#wonderRaces==0)
end
local unitFilter
local function show(tab)
    if not Game.ChmGetDraft then return end
    leaveMap()
    currentTab, actionCard, unitFilter = tab, nil, nil
    dev.choosing=false
    notice=nil
    Controls.WonderTracker:SetHide(#wonderRaces==0)
    Controls.Shade:SetHide(false)
    clearStatus()
    draw()
end
local function togglePanel()
    if not Controls.Shade:IsHidden() or mapCard then hide();return end
    local id=Game.GetActivePlayer()
    if id<0 or not Game.ChmGetDraft then return end
    local current=Game.ChmGetDraft(id)
    show(current and current.locked==0 and "draft" or "owned")
end
local plotTargets = {[5]=true,[29]=true,[322]=true}
-- Picks whose tiles sit within this range of your cities are outlined up front. For picks anywhere
-- on the map (a beacon, a drop zone) the tile under the cursor alone shows whether it can be chosen.
local nearbyPicks = {[5]=3,[486]=3,[506]=4}
-- Your units this action can target, by tile, in ownUnits order.
local function pickableUnits(card)
    local found={}
    for _,unit in ipairs((ownUnits(Players[actor]))) do
        local id,ok=unit:GetID(),false
        if card==75 then
            for city in Players[actor]:Cities() do ok=ok or Game.ChmCanUse(card,id,city:GetID()) end
        else ok=Game.ChmCanUse(card,id,0) end
        if ok then
            local index=unit:GetPlot():GetPlotIndex()
            found[index]=found[index] or {}
            table.insert(found[index],id)
        end
    end
    return found
end
-- On a shared tile the selected unit comes first, then a military unit.
local function unitOnTile(ids)
    local head=UI.GetHeadSelectedUnit()
    for _,id in ipairs(ids) do if head and head:GetOwner()==actor and head:GetID()==id then return id end end
    for _,id in ipairs(ids) do if Players[actor]:GetUnitByID(id):IsCombatUnit() then return id end end
    return ids[1]
end
-- fromList: the pick was started from a target list, so cancelling returns to that list.
local function mapPick(card,fromList,source)
    local destinations=source and CHMPoolSGActions.MountainDestinations(Map.GetPlotByIndex(source))
    if source and not next(destinations) and not mountainSource then
        setMapHint(CHMActions.InvalidTile().."  "..CHMPoolSGActions.MountainHint(nil,next(candidates)))
        return
    end
    leaveMap()
    currentTab,actionCard,mapCard,mapBack="targets",card,card,fromList and card or nil
    notice=nil
    Controls.Shade:SetHide(true)
    Controls.MapMode:SetHide(false)
    Controls.WonderTracker:SetHide(true)
    local family=CHMCardCatalog[card].family
    Controls.MapEmblem:SetTextureOffsetVal((family%4)*32,math.floor(family/4)*32)
    Controls.MapTitle:SetText(CHMActions.Label(card).."  ·  "..name(card))
    if card==559 then
        if source and next(destinations) then
            mountainSource,candidates=source,destinations
            Controls.MapCancelLabel:SetText(ui("BACK"))
            outline(source)
        else
            -- Mountain ownership can extend beyond a city's workable radius.
            for i=0,Map.GetNumPlots()-1 do
                local tile=Map.GetPlotByIndex(i)
                if tile:GetOwner()==actor and tile:IsMountain() and next(CHMPoolSGActions.MountainDestinations(tile)) then
                    candidates[i]=true
                end
            end
        end
        for i in pairs(candidates) do outline(i) end
        setMapHint(CHMPoolSGActions.MountainHint(mountainSource,next(candidates)))
        return
    end
    setMapHint(CHMActions.MapHint(card))
    if CHMActions.UnitPick[card] then
        mapUnits=true
        candidates=pickableUnits(card)
        for index in pairs(candidates) do outline(index) end
        return
    end
    local range=nearbyPicks[card]
    if not range then return end
    for city in Players[actor]:Cities() do
        local x,y=city:GetX(),city:GetY()
        for dx=-range,range do for dy=-range,range do
            local tile=Map.PlotXYWithRangeCheck(x,y,dx,dy,range)
            local index=tile and tile:GetPlotIndex()
            if index and not candidates[index] and Game.ChmCanUse(card,index,mapOption(card)) then
                candidates[index]=true
                outline(index)
            end
        end end
    end
end
local function rejectMapPick(card,message)
    if card==559 then
        -- Recheck all six neighbors. If none remain, return to choosing a mountain.
        mapPick(card,true,mountainSource)
        setMapHint(message.."  "..CHMPoolSGActions.MountainHint(mountainSource,next(candidates)))
    else setMapHint(message.."  "..CHMActions.MapHint(card)) end
end
local function markedDrop(card)
    return card==88 and Game.ChmGetDetail(actor,88,0)>=0
end
local function manualAction(card)
    return active[card] and Game.ChmGetRemaining(actor,card)>0 and not markedDrop(card)
end
-- A normal pick may also have been granted for testing. Its actual reward
-- keeps the original strength, while the numbered shortcut follows the draft.
local function ownedEvents(player)
    player=player or actor
    local list,byCard={},{}
    for _,e in ipairs(Game.ChmGetHistory()) do
        if e.player==player and (e.action=="pick" or e.action=="auto" or e.action=="bonus") then
            list[#list+1]={card=e.card,round=e.powerRound or e.round,prize=e.prize,unit=e.unit,shortcut=e.action~="bonus" and e.round or nil}
            byCard[e.card]=list[#list]
        end
    end
    -- Test grants count on every package: developer and regular players can share a game.
    for _,g in ipairs(Game.ChmGetDevGrants(player)) do
        local e=byCard[g.card]
        if not e then
            e={card=g.card}
            list[#list+1]=e
        end
        e.round,e.prize,e.unit,e.test=g.round,g.prize,g.unit,true
    end
    return list
end
-- Another augment still waits for this player after using card.
local function waitingElsewhere(card)
    for _,e in ipairs(ownedEvents()) do if e.card~=card and manualAction(e.card) then return true end end
    return false
end
-- unit: list only this unit's rows, after it was clicked on the map.
openTargets=function(card,unit)
    confirmRemoval=nil
    leaveMap()
    currentTab,actionCard,unitFilter="targets",card,unit
    notice=nil
    if Game.ChmCanAct() and not pending and
       (card==29 or card==322 or (card==5 and Players[actor]:GetNumCities()>0)) then
        mapPick(card)
        return
    end
    actionRound=nil
    for _,e in ipairs(ownedEvents()) do
        if e.card==card then actionRound=e.round;break end
    end
    Controls.Shade:SetHide(false)
    draw()
end
local function showAvailableTargets(card)
    openTargets(card)
    if not mapCard and not hasTargets then hide() end
end
local function addTarget(lead,body,callback,tip,info)
    local view=targets:GetInstance()
    local detail=info or {}
    local icon=detail.icon
    local family=CHMCardCatalog[actionCard].family
    view.TargetArt:SetTexture("CHM_TargetIcons.dds")
    view.TargetArt:SetTextureOffsetVal(family%4*64,math.floor(family/4)*64)
    if icon then IconHookup(icon.PortraitIndex,64,icon.IconAtlas,view.TargetArt) end
    view.TargetName:SetText(body)
    view.Compare:SetText(detail.compare or "")
    view.Compare:SetHide(not detail.compare)
    view.TargetHelp:SetText(detail.help or "")
    view.TargetHelp:SetHide(not detail.help)
    view.Action:SetText(callback and lead or "")
    view.TargetRow:SetDisabled(not callback or pending~=nil)
    view.TargetRow:SetToolTipString(tip or (callback and CHMActions.Hint(actionCard,detail.step) or detail.help) or "")
    view.TargetRow:RegisterCallback(Mouse.eLClick,callback or function() end)
    local unitTile=detail.unit and detail.unit:GetPlot():GetPlotIndex()
    view.TargetRow:RegisterCallback(Mouse.eMouseEnter,function() setRowHover(unitTile) end)
    view.TargetRow:RegisterCallback(Mouse.eMouseExit,function() setRowHover(nil) end)
    view.TargetCopy:CalculateSize()
    local height=math.max(84,view.TargetCopy:GetSizeY()+18)
    view.TargetRow:SetSizeY(height)
    view.TargetBack:SetSizeY(height)
    view.TargetEdge:SetSizeY(height)
    view.TargetHover:SetSizeY(height)
    return view
end
local function sendTest(command,card,round,seat)
    if pending then return end
    -- The administrator of a match watches without a civilization. The server answers each
    -- of their clicks with the change itself or with a refusal.
    local watching=not Players[actor]:IsAlive()
    if not watching then pending={player=actor,command=command,a=card,b=round,c=seat,d=0} end
    notice=watching and ui("SENDING") or nil
    draw()
    local sent=command==DEV_GRANT and Game.ChmDevGrant(card,round,seat) or
        command==DEV_REVOKE and Game.ChmDevRevoke(card,seat)
    if not sent then pending=nil;notice=ui("REJECTED");draw() end
end
-- Capture the owner of this row, independent of the catalog's seat selector.
local function bindAugment(button,tip,card,seat,moved)
    if developer then
        local removable=card and Players[seat]:IsAlive()
        if removable then tip=tip.."[NEWLINE]"..ui("DEV_REMOVE_HINT",Game.ChmGetPlayerLabel(seat)) end
        -- Owned and catalog rows are reused, including for entries with no augment to remove.
        button:RegisterCallback(Mouse.eRClick,function()
            if removable and not pending and not (moved and moved()) then sendTest(DEV_REVOKE,card,0,seat) end
        end)
    end
    button:SetToolTipString(tip)
end
-- Only actions show the verb plate, shortcut and gold edge.
local function addRow(lead,body,callback,tip,card,key)
    if currentTab=="targets" then return addTarget(lead,body,callback,tip) end
    local row=rows:GetInstance()
    row.Emblem:SetHide(not card)
    if card then
        local family=CHMCardCatalog[card].family
        row.Emblem:SetTextureOffsetVal((family%4)*32,math.floor(family/4)*32)
    end
    local action=callback~=nil
    row.Lead:SetHide(action)
    row.Lead:SetText(action and "" or lead)
    row.Plate:SetHide(not action)
    row.PlateHover:SetHide(not action)
    row.ReadyEdge:SetHide(not action)
    row.Shortcut:SetHide(not key)
    row.Shortcut:SetText(key or "")
    local left=row.Lead:GetSizeY()
    if action then
        row.PlateLabel:SetText(lead)
        local plate=math.max(30,row.PlateLabel:GetSizeY()+10)
        local lift=key and 9 or 0
        for _,c in ipairs({row.Plate,row.PlateHover}) do c:SetSizeY(plate);c:SetOffsetY(-lift) end
        row.Shortcut:SetOffsetY(math.floor(plate/2)-lift+10)
        left=plate+(key and 18 or 0)
    end
    row.Body:SetText(body)
    local height=math.max(48,row.Body:GetSizeY()+12,left+12)
    row.Row:SetSizeY(height)
    row.Back:SetSizeY(height-1)
    row.ReadyEdge:SetSizeY(height-1)
    bindAugment(row.Row,tip or "",card,actor)
    row.Row:RegisterCallback(Mouse.eLClick, callback or function() end)
end
-- Your action's unit, as its effect reports it; selected once the action is confirmed.
local focusUnit
-- plot: the tile clicked for a map pick.
local function use(card,target,option,label,step,plot)
    if pending then return end
    if not Game.ChmCanUse(card,target,option) then
        if card==559 and mapCard==card then rejectMapPick(card,CHMActions.InvalidTile());return end
        draw()
        Controls.Status:SetText(ui("REJECTED").."  "..CHMActions.Empty(card))
        return
    end
    local revision=Game.ChmGetUseRevision(actor)
    pending={player=actor,command=USE,a=card,b=target,c=option,d=revision,label=label,step=step or CHMActions.Step(card,target,option),plot=plot}
    focusUnit=nil
    if card==4 and not label then
        local unit=Players[actor]:GetUnitByID(target)
        pending.label=unitLabel(unit)
    end
    notice=nil
    draw()
    if not Game.ChmSubmitUse(card,target,option,revision) then
        pending=nil
        notice=ui("REJECTED")
        if mapCard==card then rejectMapPick(card,notice) end
        draw()
    end
end
-- End Turn can put a previously seen hand back under the cursor. Only that
-- forced reopening restarts the clock. Manual reopening and rerolls keep it.
local function stepDraftLocks(delta)
    local refresh=false
    for id,lock in pairs(draftLocks) do
        local before=math.ceil(lock.left)
        -- The first frame delta can include time spent loading the map.
        if lock.fresh then lock.fresh=false else lock.left=math.max(0,lock.left-delta) end
        if id==actor and math.ceil(lock.left)~=before then refresh=true end
    end
    wonderElapsed=wonderElapsed+delta
    if wonderElapsed>=1 then wonderElapsed=0;refreshWonderTracker() end
    if refresh and currentTab=="draft" then draw() end
end
local function startDraftLock(player,round)
    local lock=draftLocks[player]
    if not lock or lock.round~=round then
        lock={round=round}
        draftLocks[player]=lock
    end
    lock.left,lock.fresh=2,true
    return lock
end
local function sendDraft(slot,reroll,displayed)
    local lock=draftLocks[actor]
    if pending or (lock and lock.round==displayed.round and lock.left>0) or displayed.locked~=0 then return end
    if reroll and (not displayed.canReroll or displayed.slots[slot].rerolled) then return end
    pending={player=actor,command=reroll and REROLL or PICK,a=displayed.round,b=slot,c=displayed.revision,d=0,card=displayed.slots[slot].card}
    notice=nil
    draw()
    local submit=reroll and Game.ChmSubmitReroll or Game.ChmSubmitPick
    if not submit(displayed.round,slot,displayed.revision) then pending=nil;notice=ui("REJECTED");draw() end
end
-- Own the three pairs of buttons for this UI context's lifetime. A redraw (including
-- the one inside sendDraft) must not reparent them or replace live callbacks.
local cards = {}
for slot=1,3 do
    local view=cardManager:GetInstance()
    cards[slot]=view
    view.Choose:RegisterCallback(Mouse.eLClick,function()
        if view.hand then sendDraft(slot,false,view.hand) end
    end)
    view.Shuffle:RegisterCallback(Mouse.eLClick,function()
        if not view.hand then return end
        if view.action then openTargets(view.action) else sendDraft(slot,true,view.hand) end
    end)
end
ContextPtr:SetShutdown(function()
    for _,view in ipairs(cards) do
        view.Choose:ClearCallback(Mouse.eLClick)
        view.Shuffle:ClearCallback(Mouse.eLClick)
    end
end)
local function drawOffers(draft)
    for slot,view in ipairs(cards) do
        view.hand=draft and draft.slots[slot] and draft or false
        view.Root:SetHide(not view.hand)
    end
    if not draft then Controls.Status:SetText(ui("WAIT")); return end
    local lock=draftLocks[actor]
    if draft.locked==0 and (not lock or lock.round~=draft.round) then
        lock=startDraftLock(actor,draft.round)
    end
    if draft.locked==0 and loadScreenClosed and not lock.announced and Game.ChmCanAct() then
        lock.announced=true
        Events.AudioPlay2DSound(revealSounds[draft.tier+1])
    end
    local reading=draft.locked==0 and lock.left>0
    Controls.Subhead:SetText(ui("ROUND",draft.round,#Game.ChmGetRoundTurns()).."  ·  "..tierName(draft.tier).."  ·  "..ui("TURN",draft.turn))
    if draft.locked==0 and draft.turn<Game.GetElapsedGameTurns() then
        Controls.Status:SetText(ui("CARRIED_PICK"))
    end
    local tested={}
    for _,grant in ipairs(Game.ChmGetDevGrants()) do tested[grant.card]=true end
    for slot,entry in ipairs(draft.slots) do
        local view=cards[slot]
        local card=entry.card
        local info=CHMCardCatalog[card]
        local cell=info.cell
        view.Frame:SetTexture("CHM_Frame"..draft.tier..".dds")
        view.Art:SetTexture(info.texture)
        view.Art:SetTextureOffsetVal((cell%5)*128,math.floor(cell/5)*128)
        view.PlaytestNote:SetText(ui("PLAYTEST_TAG"))
        view.PlaytestMarker:SetHide(not info.playtest)
        view.Name:SetText(name(card))
        view.Family:SetText(ui("F"..info.family))
        view.MoreHint:SetText(ui("MORE_ON_HOVER"))
        fitCopy(view,tested[card] and draft.locked==0 and ui("DEV_OVERLAP") or offer(card,draft.powerRound or draft.round,entry.prize,actor))
        view.Choose:SetToolTipString(detailed(card,draft.powerRound or draft.round))
        view.Prism:SetHide(draft.tier~=2)
        view.Selected:SetHide(draft.locked~=card)
        local canAct=Game.ChmCanAct()
        view.Choose:SetDisabled(reading or not canAct or pending~=nil or draft.locked~=0)
        -- Once a card is chosen, the others step back.
        view.Choose:SetAlpha((draft.locked~=0 and draft.locked~=card) and 0.55 or 1)
        local canActivate=draft.locked==card and manualAction(card)
        view.action=canActivate and card or false
        local shuffleOff=reading or not canAct or pending~=nil or (not canActivate and (not draft.canReroll or entry.rerolled or draft.locked~=0))
        view.Shuffle:SetDisabled(shuffleOff)
        -- An unavailable reroll looks unavailable; the chosen card's label stays bright.
        view.Shuffle:SetAlpha((shuffleOff and draft.locked~=card) and 0.45 or 1)
        local label=""
        if canActivate then label=CHMActions.Label(card)
        elseif draft.locked==card then label=ui("CHOSEN")
        elseif entry.rerolled then label=ui("SPENT") end
        view.ShuffleText:SetText(label)
        view.RerollLabel:SetText(ui("REROLL"))
        view.RerollContent:SetHide(label~="")
        view.RerollContent:CalculateSize()
        view.RerollContent:ReprocessAnchoring()
        view.ShuffleText:SetHide(label=="")
        view.Shuffle:SetToolTipString(label~="" and label or (draft.canReroll and ui("REROLL_SLOT",slot) or ui("NO_FRESH_REROLL")))
    end
    Controls.Cards:CalculateSize()
    Controls.Cards:ReprocessAnchoring()
end
local function ledgerColumnPair(left,right,list,grantByCard)
    left:DestroyAllChildren()
    right:DestroyAllChildren()
    local split=math.ceil(#list/2)
    for index,event in ipairs(list) do
        local row={}
        ContextPtr:BuildInstanceForControl("CHMLedgerPick",row,index<=split and left or right)
        local card=event.card
        local reward=grantByCard[card] or event
        local power=reward.powerRound or reward.round
        local tip=detailed(card,power)
        if (card==56 and reward.prize and reward.prize>0) or (infantryCards[card] and reward.unit) then
            tip=offer(card,power,reward.prize,nil,reward.unit).."[NEWLINE]"..tip
        end
        row.Caption:SetText(tierColors[event.tier+1]..tierName(event.tier).."[ENDCOLOR]  ·  "..name(card))
        row.Hover:SetSizeY(math.max(20,row.Caption:GetSizeY()))
        bindAugment(row.Hover,tip,card,event.player)
    end
    left:CalculateSize()
    right:CalculateSize()
    return math.max(left:GetSizeY(),right:GetSizeY())
end
local function drawLedger()
    local picks={}
    for _,event in ipairs(Game.ChmGetHistory()) do
        if event.action=="pick" or event.action=="auto" or event.action=="bonus" then
            local list=picks[event.player]
            if not list then list={};picks[event.player]=list end
            list[#list+1]=event
        end
    end
    local function renderPlayer(id)
        local list=picks[id]
        local grants=Game.ChmGetDevGrants(id)
        if not list and not Players[id]:IsAlive() and #grants==0 then return end
        local header=headers:GetInstance()
        local civ=GameInfo.Civilizations[Players[id]:GetCivilizationType()]
        header.Leader:SetText(Game.ChmGetPlayerLabel(id))
        header.Civilization:SetText(tr(civ.ShortDescription))
        header.Crest:SetHide(false)
        header.CrestBG:SetHide(false)
        CivIconHookup(id,32,header.Crest,header.CrestBG,header.CrestShadow,false,true)
        local count=list and #list or 0
        header.PickCount:SetText(ui("PICK_COUNT",count,#Game.ChmGetRoundTurns()))
        header.NoPicks:SetText(ui("NO_PICKS"))
        header.NoPicks:SetHide(count>0)
        local grantByCard={}
        for _,grant in ipairs(grants) do grantByCard[grant.card]=grant end
        local pickHeight=ledgerColumnPair(header.FirstPicks,header.MorePicks,list or {},grantByCard)
        if count==0 then pickHeight=header.NoPicks:GetSizeY() end
        header.Identity:CalculateSize()
        header.DevPicks:SetHide(#grants==0)
        header.FirstGrants:SetHide(#grants==0)
        header.MoreGrants:SetHide(#grants==0)
        if #grants>0 then
            header.DevPicks:SetOffsetY(pickHeight+16)
            header.DevPicks:SetText(ui("DEV_PUBLIC",#grants))
            pickHeight=pickHeight+8+header.DevPicks:GetSizeY()
            header.FirstGrants:SetOffsetY(10+pickHeight)
            header.MoreGrants:SetOffsetY(10+pickHeight)
            pickHeight=pickHeight+ledgerColumnPair(header.FirstGrants,header.MoreGrants,grants,grantByCard)
        end
        local height=math.max(68,header.Identity:GetSizeY()+16,pickHeight+20)
        header.HeaderRow:SetSizeY(height)
        header.HeaderEdge:SetSizeY(height)
    end
    renderPlayer(actor)
    for id=0,GameDefines.MAX_MAJOR_CIVS-1 do if id~=actor then renderPlayer(id) end end
end
for _,id in ipairs({4,5,10,15,20,26,27,28,29,
                    34,40,43,47,50,68,71,75,77,78,80,82,88,165,172,268,322,477,664,670,482,486,498,506,510,515,532,559,747,748,752}) do active[id]=true end
local passiveBalance={
    [1]="PURCHASES",[2]="GROWTHS",[8]="BUILDS",[17]="PURCHASES",[19]="KILLS",
    [22]="UPGRADE_GOLD",[33]="GROWTHS",[54]="NEXT_UNITS",[59]="UPGRADES",[74]="REVIVES",[76]="NEXT_UNITS",[79]="KILLS"
}
local productionBalance={[3]=true,[23]=true,[56]=true}
local cityTargets={[26]=true,[27]=true,[34]=true,[43]=true,[77]=true}
local function ownedStatus(card,left)
    if passiveBalance[card] then return ui(passiveBalance[card],left) end
    if card==27 and left==0 then
        local turns=Game.ChmGetDetail(actor,card,3)
        if turns>0 then return counted("DRILL_TURNS",turns) end
    end
    if card==71 or card==747 then return ui("PER_ERA") end
    if card==752 then return left==0 and Locale.ConvertTextKey("TXT_KEY_TECH_MILITARY_SCIENCE_TITLE") or ui("FORMATIONS") end
    if card==75 then return ui("TURN_USES",left) end
    if card==88 and left==0 then return counted("CAMP_COOLDOWN",Game.ChmGetDetail(actor,card,3)) end
    if (card==322 or card==532 or card==477) and left==0 then return counted("CAMP_COOLDOWN",Game.ChmGetDetail(actor,card,0)) end
    if (card==29 or card==34) and left==0 and Game.ChmGetDetail(actor,card,3)>0 then
        return counted("CAMP_COOLDOWN",Game.ChmGetDetail(actor,card,3))
    end
    if card==43 then return ui("REASSIGN") end
    if card==88 and left>0 and markedDrop(card) then
        local turn=Game.ChmGetDetail(actor,88,1)
        return Game.GetGameTurn()<turn and ui("DROP_READY",turn) or ui("DROP_WAITING")
    end
    return (card==559 or left>0 and active[card]) and ui("CREDITS",left) or ui("GAINED")
end
local function shortcut(round) return "Ctrl+Shift+"..tostring(round) end
local function updateLauncher()
    local lines={ui("TOGGLE_HINT")}
    local hand=Game.ChmGetDraft(actor)
    local waiting=hand and hand.locked==0
    if toastRound and (not waiting or hand.round~=toastRound or not Game.ChmCanAct()) then toastRound=nil end
    if waiting then lines[#lines+1]=ui("PICKS") end
    local history=Game.ChmGetHistory()
    for _,e in ipairs(history) do
        if e.player==actor and (e.action=="pick" or e.action=="auto" or e.action=="bonus") and manualAction(e.card) then
            lines[#lines+1]=shortcut(e.round).."   "..name(e.card)
        end
    end
    Controls.LauncherSignal:SetHide(#lines==1)
    local turns=Game.ChmGetRoundTurns()
    lines[#lines+1]=tierPanel.summary(turns,history,hand)
    lines[#lines+1]=ui("DRAFT_TIMETABLE",table.concat(turns,", "))
    if developer then lines[#lines+1]=ui("DEV_TOGGLE") end
    Controls.Launcher:SetToolTipString(table.concat(lines,"[NEWLINE]"))
end
local function drawOwned()
    local events=ownedEvents()
    local any=false
    -- Usable actions come first, in the order drawn; everything else follows.
    local first,later,waiting={},{},0
    local function queue(lead,body,callback,tip,card,key)
        local list=callback and first or later
        list[#list+1]={lead=lead,body=body,callback=callback,tip=tip,card=card,key=key}
    end
    for i=#events,1,-1 do
        local e=events[i]
        any=true
        local card=e.card
        local left=Game.ChmGetRemaining(actor,card)
        local body=name(card)
        if productionBalance[card] then
            local bank=Game.ChmGetDetail(actor,card,2)
            if bank>0 then body=body.."  ·  "..ui("BANKED_PROD",bank/100) end
        end
        if card==47 then
            local tech=Game.ChmGetDetail(actor,card,0)
            if tech>=0 then body=body.."  ·  "..tr(GameInfo.Technologies[tech].Description) end
        elseif card==731 then
            local types={}
            for slot=0,3 do
                local id=Game.ChmGetDetail(actor,card,slot)
                if id<0 then break end
                types[#types+1]=tr(GameInfo.Units[id].Description)
            end
            body=body.."  ·  "..#types.."/4"
            if #types>0 then body=body.."  ·  "..table.concat(types,language=="en_US" and ", " or "、") end
        elseif cityTargets[card] then
            for field=0,(card==77 and 1 or 0) do
                local id=Game.ChmGetDetail(actor,card,field)
                local city=id>=0 and Players[actor]:GetCityByID(id)
                if city then body=body.."  ·  "..city:GetName() end
            end
        end
        local ready=manualAction(card)
        local label=ownedStatus(card,left)
        if ready then
            waiting=waiting+1
            local step=CHMActions.CurrentStep(card,actor)
            body=body.."  ·  "..label.."[NEWLINE]"..CHMActions.Hint(card,step)
            label=CHMActions.Label(card,step)
        elseif card~=88 or left==0 then
            body=body.."[NEWLINE]"..offer(card,e.round,e.prize,nil,e.unit)
        end
        if card==269 then
            for _,race in ipairs(wonderRaces) do
                local wonder=tr(GameInfo.Buildings[race.building].Description)
                for _,rival in ipairs(race.rivals) do
                    local key,turns=racePosition(race.turns,rival.turns)
                    body=body.."[NEWLINE]"..ui("RACE_VS",wonder,playerLabel(rival.player),counted(key,turns))
                end
            end
        end
        if e.test then body=body.."  ·  "..ui("DEV_SOURCE") end
        queue(label,withPlaytestNote(card,body),ready and function() openTargets(card) end or nil,detailed(card,e.round),card,
               ready and e.shortcut and shortcut(e.shortcut) or nil)
    end
    for _,grant in ipairs(Game.ChmGetPendingGrants()) do
        local kind=grant.type<0 and ui("PENDING_INFANTRY") or tr(GameInfo.Units[grant.type].Description)
        queue(ui("PENDING_UNITS"),ui("PENDING_DEPLOY",grant.count,kind))
        any=true
    end
    for _,list in ipairs({first,later}) do
        for _,r in ipairs(list) do addRow(r.lead,r.body,r.callback,r.tip,r.card,r.key) end
    end
    if not any then Controls.Status:SetText(ui("EMPTY"))
    else Controls.Subhead:SetText(waiting>0 and ui("READY_COUNT",waiting) or ui("NOTHING_READY")) end
end

-- Actions pass stable object identifiers to the DLL. The DLL verifies the
-- target again when the command arrives from the synchronized network stream.
local unitTargets = {[4]=true,[10]=true,[15]=true,[28]=true,[40]=true,[68]=true,[75]=true}
-- These actions also need a city to train, receive, move or produce their target.
local otherCityActions = {[40]=true,[68]=true,[71]=true,[75]=true,[82]=true}
local function waitingForCity(card)
    return (cityTargets[card] or card==5 or otherCityActions[card])
        and Players[actor]:GetNumCities()==0
end
local function drawTargets(card)
    local p=Players[actor]
    if waitingForCity(card) then
        Controls.Status:SetText(ui("FOUND_CITY_FIRST"))
        return false
    end
    local count=0
    local phase=CHMActions.CurrentStep(card,actor)
    local function choice(title,t,o,detail)
        if Game.ChmCanUse(card,t,o) then
            count=count+1
            detail=detail or {}
            local step=CHMActions.Step(card,t,o) or phase
            if card==43 and t==Game.ChmGetDetail(actor,card,0) then step="keep" end
            detail.step=step
            local verb=CHMActions.Label(card,step)
            addTarget(verb,title,function()
                if card==670 and not confirmRemoval then
                    confirmRemoval={player=t,card=o,title=title}
                    draw()
                else use(card,t,o,title,step) end
            end,CHMActions.Hint(card,step),detail)
        end
    end
    if CHMActions.UnitPick[card] and not unitFilter and next(pickableUnits(card)) then
        addTarget(CHMActions.Label(card,phase),CHMActions.UnitMapRow(),function() mapPick(card,true) end,CHMActions.MapHint(card))
    end
    if CHMPoolSGActions.Has(card) then
        return CHMPoolSGActions.Draw(card,actor,addTarget,use,function(c) mapPick(c,true) end)
    end
    if card==88 and not markedDrop(card) then
        local chosen={}
        local total=Game.ChmGetDetail(actor,88,2)
        local missing=false
        for i=1,total do
            local id=Game.ChmGetDetail(actor,88,i+3)
            chosen[id]=true
            -- A selected Settler can found a city before the marker is placed.
            -- Its selection still blocks the drop until removed or the turn ends.
            if not p:GetUnitByID(id) and Game.ChmCanUse(card,id,0) then
                local title=language=="en_US" and "Unit no longer available" or "已離場的單位"
                addTarget(ui("CHRONO_REMOVE"),title,function() use(card,id,0,title) end)
                missing=true
                count=count+1
            end
        end
        if total>0 and not missing then
            addTarget(ui("CHRONO_MARK",total),CHMActions.MapHint(card),function() mapPick(card) end)
            count=count+1
        end
        local list=ownUnits(p)
        for _,unit in ipairs(list) do
            local id=unit:GetID()
            if Game.ChmCanUse(card,id,0) then
                local title=unitLabel(unit)
                addTarget(ui(chosen[id] and "CHRONO_REMOVE" or "CHRONO_ADD"),title,function() use(card,id,0,title) end,nil,{unit=unit})
                count=count+1
            end
        end
    elseif plotTargets[card] or card==88 then
        if markedDrop(card) then
            Controls.Status:SetText(ownedStatus(card,Game.ChmGetRemaining(actor,card)))
            return false
        end
        addTarget(CHMActions.Label(card),CHMActions.MapHint(card),function() mapPick(card) end)
        return true
    elseif card==664 then
        local list,selected=ownUnits(p)
        for _,unit in ipairs(list) do
            choice(unitLabel(unit),unit:GetID(),0,{help=unit:GetID()==selected and ui("SELECTED_ON_MAP") or nil,unit=unit})
        end
        choice(CHMActions.Label(card,"activateShield"),-1,1)
    elseif card==268 then
        for id=GameDefines.MAX_MAJOR_CIVS,GameDefines.MAX_CIV_PLAYERS-1 do
            local quote=Game.ChmGetPreview(card,id,0)
            if quote then choice(Players[id]:GetName(),id,0,{compare=ui("GOLD_COST",quote.gold)}) end
        end
    elseif card==477 then
        for id=0,GameDefines.MAX_MAJOR_CIVS-1 do if Players[id]:IsAlive() then choice(playerLabel(id),id,0) end end
    elseif card==670 then
        if confirmRemoval then
            choice((language=="en_US" and "Confirm removal · " or "確認移除 · ")..confirmRemoval.title,confirmRemoval.player,confirmRemoval.card)
            addTarget(language=="en_US" and "Back" or "返回",language=="en_US" and "Choose another target" or "重新選擇目標",function() confirmRemoval=nil;draw() end)
            return true
        end
        local function target(e)
            if e.player~=actor then choice(playerLabel(e.player).."  ·  "..name(e.card),e.player,e.card,{help=detailed(e.card,e.powerRound or e.round)}) end
        end
        for _,e in ipairs(Game.ChmGetHistory()) do if e.action=="pick" or e.action=="auto" or e.action=="bonus" then target(e) end end
        for id=0,GameDefines.MAX_MAJOR_CIVS-1 do for _,e in ipairs(Game.ChmGetDevGrants(id)) do target(e) end end
    elseif card==165 then
        for belief in GameInfo.Beliefs() do
            choice(tr(belief.ShortDescription),belief.ID,0,{compare=tr(belief.Description)})
        end
    elseif card==78 then
        for tech in GameInfo.Technologies() do
            local quote=Game.ChmGetPreview(card,tech.ID,-1)
            if quote then choice(tr(tech.Description),tech.ID,-1,{icon=tech,compare=ui("COLLECT_GOLD",quote.gold)}) end
        end
    elseif card==47 then
        for tech in GameInfo.Technologies() do choice(tr(tech.Description),tech.ID,0) end
    elseif card==82 then
        for b in GameInfo.Buildings() do choice(tr(b.Description),-1,b.ID,{icon=b}) end
    elseif unitTargets[card] then
        local list,selected=ownUnits(p)
        for _,unit in ipairs(list) do
            local id=unit:GetID()
            local icon=GameInfo.Units[unit:GetUnitType()]
            local here=id==selected and ui("SELECTED_ON_MAP") or nil
            if card==75 then
                if not unitFilter or id==unitFilter then
                    for city in p:Cities() do
                        choice(unitLabel(unit).."  →  "..city:GetName(),id,city:GetID(),{icon=icon,help=here,unit=unit})
                    end
                end
            elseif card==4 then
                local moves=unit:MaxMoves()/GameDefines.MOVE_DENOMINATOR
                choice(unitLabel(unit),id,0,{icon=icon,help=here,unit=unit,compare=ui("BOOT_STATS",moves,moves+1,unit:VisibilityRange(),unit:VisibilityRange()+1)})
            else choice(unitLabel(unit),id,0,{icon=icon,help=here,unit=unit}) end
        end
    elseif card==71 then
        for city in p:Cities() do
            local building=city:GetProductionBuilding()
            if building>=0 then
                local id=city:GetID()
                local preview=Game.ChmGetPreview(card,id,building)
                if preview then
                    local wonder=GameInfo.Buildings[building]
                    local title=tr(wonder.Description)
                    local detail={icon=wonder,compare=ui("GOLD_COST",preview.gold),help=city:GetName()}
                    if Game.ChmCanUse(card,id,building) then choice(title,id,building,detail)
                    else detail.help=city:GetName().."  /  "..ui("NEED_GOLD");addTarget("",title,nil,nil,detail) end
                end
            end
        end
    elseif cityTargets[card] then
        if card==43 then
            local assigned={}
            for field=0,1 do
                local id=Game.ChmGetDetail(actor,card,field)
                local city=id and id>=0 and p:GetCityByID(id)
                if city then assigned[#assigned+1]=ui(field==0 and "ASSIGNED" or "QUEUED",city:GetName()) end
            end
            if #assigned>0 then Controls.Status:SetText(table.concat(assigned,"     ")) end
        end
        for city in p:Cities() do choice(city:GetName(),city:GetID(),0) end
    elseif card==20 or card==50 or card==80 or card==172 then
        for id=GameDefines.MAX_MAJOR_CIVS,GameDefines.MAX_CIV_PLAYERS-1 do
            if Players[id]:IsAlive() and Teams[p:GetTeam()]:IsHasMet(Players[id]:GetTeam()) then
                choice(Players[id]:GetName(),id,0)
            end
        end
    else
        choice(CHMActions.Hint(card),0,0)
    end
    if count==0 then
        Controls.Status:SetText(CHMActions.Empty(card))
        if actionRound then addRow(ui("DETAIL"),detailed(card,actionRound)) end
    end
    return count>0
end
local function stageLabel(round,turns)
    return #turns==#stages and ("T"..turns[round]) or stages[round]
end
local function powerRound(turns,powers)
    if dev.stage>0 then return dev.stage end
    local turn=Game.GetElapsedGameTurns()
    for round=#turns,1,-1 do
        if turn>=turns[round] then return powers[round],turns[round] end
    end
    return 1,0
end
-- Developer changes reach any living major seat at any time; the core confirms them on every machine.
local function testSeats()
    local seats={}
    for id=0,GameDefines.MAX_MAJOR_CIVS-1 do
        local player=Players[id]
        if player and player:IsAlive() then seats[#seats+1]=id end
    end
    return seats
end
local function testSeat()
    local seats=testSeats()
    for _,id in ipairs(seats) do if id==dev.seat then return id end end
    dev.seat=Players[actor]:IsAlive() and actor or seats[1]
    return dev.seat
end
local function seatLabel(id)
    local label=Game.ChmGetPlayerLabel(id) or ""
    if id==actor then return ui("DEV_SEAT_SELF",label) end
    return Players[id]:IsHuman() and label or ui("DEV_SEAT_AI",label)
end
local function drawDeveloper()
    Controls.Subhead:SetText(ui("DEV_INTRO"))
    -- The introduction can take two lines: the toolbar and the rows move down below it.
    local toolbarTop=math.max(69,42+Controls.Subhead:GetSizeY())
    Controls.DevToolbar:SetOffsetY(toolbarTop)
    dev.listTop=toolbarTop+102
    Controls.DevCategories:SetOffsetY(dev.listTop)
    local turns,powers=Game.ChmGetRoundTurns()
    local round,currentTurn=powerRound(turns,powers)
    local auto=ui("DEV_AUTO")
    dev.stages[1].Caption:SetText(dev.stage==0 and (auto.." T"..currentTurn) or auto)
    for i=1,#stages do dev.stages[i+1].Caption:SetText(stageLabel(i,turns)) end
    for i,button in ipairs(dev.tiers) do button.Selected:SetHide(i~=dev.tier+1) end
    for i,button in ipairs(dev.stages) do button.Selected:SetHide(i~=dev.stage+1) end
    local seat=testSeat()
    Controls.DevSeatName:SetText(seatLabel(seat))
    Controls.DevSeatName:SetToolTipString(seatLabel(seat)) -- a long name is cut short in the box
    local held={}
    for _,e in ipairs(ownedEvents(seat)) do held[e.card]=e end
    for i,b in ipairs(dev.owners) do b.Selected:SetHide(dev.ownership~=i) end
    for i,b in ipairs(dev.actions) do b.Selected:SetHide(dev.activation~=i) end
    Controls.DevRoundLabel:SetText(ui("DEV_ROUND_POOL",round))
    Controls.DevRoundOn:SetHide(not dev.roundOnly)
    Controls.DevCategoryName:SetText(dev.family and ui("F"..dev.family) or ui("DEV_CATEGORIES"))
    Controls.DevCategoryOn:SetHide(not dev.family and not dev.choosing)
    Controls.DevCategoryArrow:SetText(dev.choosing and "‹" or "›")
    Controls.DevCategories:SetHide(not dev.choosing)
    Controls.Scroll:SetHide(dev.choosing)
    local matches,counts={},{}
    for _,card in ipairs(CHMAvailableCards) do
        local entry=dev.index[card]
        local info=CHMCardCatalog[card]
        local owned=held[card]
        if (dev.tier==0 or dev.tier==info.tier+1) and
           (dev.ownership==0 or dev.ownership==(owned and 1 or 2)) and
           (dev.activation==0 or dev.activation==(active[card] and 1 or 2)) and
           (not dev.roundOnly or math.floor(info.roundMask/2^(round-1))%2==1) and
           dev.matches(card,entry,owned,round,seat) then
            local family=info.family
            counts[family]=(counts[family] or 0)+1
            if not dev.family or family==dev.family then
                if entry.short==dev.query or entry.code==dev.query or dev.names[dev.query]==card then
                    table.insert(matches,1,card)
                else matches[#matches+1]=card end
            end
        end
    end
    Controls.Header:SetText(ui("DEV_PANEL").."  ·  "..ui(#matches==1 and "DEV_ONE" or "DEV_COUNT",#matches))
    if dev.choosing then
        for family,button in pairs(dev.categories) do
            button.Count:SetText(tostring(counts[family] or 0))
            button.Selected:SetHide(dev.family~=family)
        end
        dev.shown=nil
        Controls.DevPrev:SetDisabled(true)
        Controls.DevNext:SetDisabled(true)
        Controls.DevPage:SetText("")
        return
    end
    local pageSize=6
    local pages=math.max(1,math.ceil(#matches/pageSize))
    dev.page=math.min(pages,dev.page)
    Controls.DevPage:SetText(ui("DEV_PAGE",dev.page,pages))
    Controls.DevPrev:SetDisabled(dev.page==1)
    Controls.DevNext:SetDisabled(dev.page==pages)
    local shown=table.concat(matches,",",(dev.page-1)*pageSize+1,math.min(dev.page*pageSize,#matches))
    if shown~=dev.shown then dev.shown,dev.changedAt=shown,uiClock end
    -- A click lasts a moment. If the rows changed within it, the press may have been on
    -- another augment, so the click does nothing and asks for another.
    local function moved()
        if uiClock-dev.changedAt>=0.5 then return false end
        notice=ui("DEV_LIST_CHANGED");draw()
        return true
    end
    for index=(dev.page-1)*pageSize+1,math.min(dev.page*pageSize,#matches) do
        local card=matches[index]
        local e=held[card]
        local power=e and e.round or round
        local tier=CHMCardCatalog[card].tier+1
        local row=devRows:GetInstance()
        local family=CHMCardCatalog[card].family
        row.Icon:SetTextureOffsetVal((family%4)*32,math.floor(family/4)*32)
        row.Code:SetText(tierColors[tier]..cardCode(card).."  ·  "..tierName(tier-1).."[ENDCOLOR]")
        row.Name:SetText(name(card))
        row.Title:CalculateSize()
        local effect=offer(card,power,e and e.prize,seat,e and e.unit)
        if card==56 and not e then effect=ui("DEV_RANDOM_PRIZE") end
        row.Effect:SetText(withPlaytestNote(card,effect))
        local height=math.max(45,row.Title:GetSizeY()+4,row.Effect:GetSizeY()+6)
        row.Back:SetSizeY(height);row.Row:SetSizeY(height)
        -- Only your own seat can spend an augment, and only on your turn.
        local usable=e and seat==actor and manualAction(card) and Game.ChmCanAct()
        row.Grant:SetText(ui(usable and "DEV_ACTION" or e and "DEV_HELD" or "DEV_GRANT"))
        bindAugment(row.Row,detailed(card,power),e and card,seat,moved)
        row.Row:SetDisabled(pending~=nil)
        row.Row:RegisterCallback(Mouse.eLClick,function()
            if pending or moved() then return end
            if not e then sendTest(DEV_GRANT,card,round,seat)
            elseif usable then openTargets(card) end
        end)
    end
    if #matches==0 then Controls.Status:SetText(ui("DEV_NONE")) end
end
draw=function()
    if Controls.Shade:IsHidden() or not Game.ChmGetDraft then return end
    actor=Game.GetActivePlayer()
    if actor<0 then hide();return end
    clearStatus()
    rows:ResetInstances();headers:ResetInstances();targets:ResetInstances()
    if developer then devRows:ResetInstances() end
    Controls.DevToolbar:SetHide(currentTab~="developer")
    if currentTab~="developer" then Controls.DevCategories:SetHide(true) end
    if developer then Controls.DevSeat:SetHide(currentTab~="developer") end
    Controls.Cards:SetHide(currentTab~="draft")
    Controls.OddsPanel:SetHide(currentTab~="odds")
    Controls.OddsActive:SetHide(currentTab~="odds")
    Controls.Scroll:SetHide(currentTab=="draft" or currentTab=="odds")
    Controls.ActionHint:SetHide(currentTab~="targets")
    Controls.Back:SetHide(currentTab~="targets")
    if developer then Controls.DevTab:SetHide(currentTab=="targets") end
    Controls.DraftActive:SetHide(currentTab~="draft")
    Controls.OwnedActive:SetHide(currentTab~="owned" and currentTab~="targets")
    Controls.LedgerActive:SetHide(currentTab~="ledger")
    Controls.Subhead:SetText("")
    local build=Game.ChmGetBuildID()
    local beta=build:match("^%d+%.%d+%.%d+$") or build:match("^([1-9]%d*%.%d+%.%d+)%-%x+%-mp%-probe$")
    Controls.Header:SetToolTipString(beta and "Beta "..beta or build)
    local displayed
    if currentTab=="draft" then
        displayed=Game.ChmGetDraft(actor,true)
        Controls.Header:SetText(ui("PICKS"));drawOffers(displayed)
    elseif currentTab=="odds" then
        tierPanel.draw()
    elseif currentTab=="ledger" then
        Controls.Header:SetText(tr("TXT_KEY_CHM_LEDGER"));drawLedger()
    elseif currentTab=="owned" then
        Controls.Header:SetText(tr("TXT_KEY_CHM_OWNED"));drawOwned()
    elseif currentTab=="developer" then
        drawDeveloper()
    else
        local step=CHMActions.CurrentStep(actionCard,actor)
        Controls.Header:SetText(name(actionCard))
        Controls.ActionHint:SetText(withPlaytestNote(actionCard,CHMActions.Hint(actionCard,step)))
        Controls.Subhead:SetText(CHMActions.Label(actionCard,step).."  ·  "..ownedStatus(actionCard,Game.ChmGetRemaining(actor,actionCard)))
        if Game.ChmCanAct() then hasTargets=drawTargets(actionCard)
        else hasTargets=false;Controls.Status:SetText(ui("YOUR_TURN_ACTION")) end
    end
    if currentTab~="draft" and currentTab~="odds" then
        local top=currentTab=="developer" and dev.listTop or currentTab=="targets" and math.max(93,Controls.ActionHint:GetSizeY()+76) or 78
        Controls.Scroll:SetOffsetY(top)
        Controls.Scroll:SetSizeY((currentTab=="developer" and 486 or 478)-top)
        Controls.Rows:CalculateSize();Controls.Rows:ReprocessAnchoring();Controls.Scroll:CalculateInternalSize()
    end
    if pending then Controls.Status:SetText(ui("SENDING"))
    elseif notice then Controls.Status:SetText(notice) end
    if displayed and displayed.locked==0 then
        local lock=draftLocks[actor]
        if lock.left>0 then
            Controls.Status:SetText(ui("READ_HAND",math.ceil(lock.left)))
        end
    end
end
local highlighted={}
local function updateAirdrops()
    local marked={}
    for id=0,GameDefines.MAX_MAJOR_CIVS-1 do
        if Game.ChmGetRemaining(id,88)>0 then
            local index=Game.ChmGetDetail(id,88,0)
            if index and index>=0 then marked[index]=true end
        end
    end
    local function highlight(index,visible)
        local tile=Map.GetPlotByIndex(index)
        local hex=ToHexFromGrid(Vector2(tile:GetX(),tile:GetY()))
        Events.SerialEventHexHighlight(hex,visible,Vector4(0.89,0.35,0.95,1),"GUHB")
    end
    for index in pairs(highlighted) do if not marked[index] then highlight(index,false) end end
    for index in pairs(marked) do if not highlighted[index] then highlight(index,true) end end
    highlighted=marked
end
local function showPendingRound(draft)
    shownRound,shownTurn=draft.round,Game.GetElapsedGameTurns()
    if CHMUseWarToasts() then
        -- A second hand can arrive before the previous pick's receipt.
        -- Leave unrelated tabs and map targeting alone.
        if currentTab=="draft" and not Controls.Shade:IsHidden() then hide() end
        toastRound=draft.round
        Controls.DraftToastRound:SetText(ui("ROUND",draft.round,#Game.ChmGetRoundTurns()).." · "..tierName(draft.tier))
    else
        toastRound=nil
        show("draft")
    end
end
Controls.DraftToast:RegisterCallback(Mouse.eLClick,function()
    if toastRound and actor==Game.GetActivePlayer() and Game.ChmCanAct() then show("draft") end
end)
local function onDirty()
    if not Game.ChmGetDraft then return end
    local id=Game.GetActivePlayer()
    refreshWonderTracker()
    if id<0 then toastRound=nil;hide();return end
    updateAirdrops()
    updateCurtain()
    if actor~=id then actor=id;shownRound=0;shownTurn=-1;toastRound=nil;pending=nil;hide() end
    updateLauncher()
    local draft=Game.ChmGetDraft(id)
    if draft and draft.locked==0 and Game.ChmCanAct() and
       (draft.round~=shownRound or shownTurn~=Game.GetElapsedGameTurns()) then
        showPendingRound(draft)
        return
    end
    draw()
end
-- Effects report each of your units they choose, create or move: the tile flashes as for a unit
-- waiting for orders and the augment's name rises over it. Several on one tile rise in turn.
local popups={}
GameEvents.ChmUnitAffected.Add(function(player,card,id)
    local tile=Players[player]:GetUnitByID(id):GetPlot()
    local index=tile:GetPlotIndex()
    local hex=ToHexFromGrid(Vector2(tile:GetX(),tile:GetY()))
    Events.GameplayFX(hex.x,hex.y,-1)
    local info=CHMCardCatalog[card]
    local text=info and tierColors[info.tier+1]..name(card).."[ENDCOLOR]" or tr("TXT_KEY_CHM_TITLE")
    if pending and pending.command==USE and pending.player==player and pending.a==card then
        text=text.."  ·  "..CHMActions.Label(card,pending.step)
        if pending.b>=0 and (not focusUnit or id==pending.b) then focusUnit=id end
    end
    Events.AddPopupTextEvent(HexToWorld(hex),text,(popups[index] or 0)*0.5)
    popups[index]=(popups[index] or 0)+1
end)
-- Iron Curtain's outlines follow your units and the units it tracks, by step or by teleport.
local function unitMoved(player,id)
    if not Game.ChmGetDraft then return end
    if player==Game.GetActivePlayer() or (curtainUnits[player] and curtainUnits[player][id]) then updateCurtain() end
end
Events.LocalMachineUnitPositionChanged.Add(function(player,id) unitMoved(player,id) end)
Events.SerialEventUnitTeleportedToHex.Add(function(x,y,player,id) unitMoved(player,id) end)
-- Each test grant or removal reaches every player, whichever package they run.
GameEvents.ChmTestChange.Add(function(tester,seat,card,round,removed)
    local recipient=Game.GetActivePlayer()
    if recipient<0 then return end
    local message
    if tester==GameDefines.MAX_MAJOR_CIVS-1 and not Players[tester]:IsAlive() then
        -- The match server made this change for its administrator.
        message=removed and ui("ADMIN_REMOVED",name(card),playerLabel(seat))
            or ui("ADMIN_GRANTED",name(card),stageLabel(round,Game.ChmGetRoundTurns()),playerLabel(seat))
    else
        message=removed and ui("TEST_REMOVED",playerLabel(tester),name(card),playerLabel(seat))
            or ui("TEST_GRANTED",playerLabel(tester),name(card),stageLabel(round,Game.ChmGetRoundTurns()),playerLabel(seat))
    end
    if recipient==tester and not Players[tester]:IsAlive() then notice=message;draw()
    else notifyPlayer(recipient,message,message) end
end)
LuaEvents.CHMAugmentRefused.Add(function() notice=ui("REJECTED");draw() end)
GameEvents.ChmCommandResult.Add(function(player,command,a,b,c,d,accepted)
    local sent=pending
    if not sent or sent.player~=player or sent.command~=command or sent.a~=a or sent.b~=b or sent.c~=c or sent.d~=d then return end
    pending=nil
    local focus=focusUnit
    focusUnit=nil
    if player~=Game.GetActivePlayer() then return end
    updateLauncher()
    local visible=not Controls.Shade:IsHidden()
    if not accepted then
        notice=ui("REJECTED")
        if command==USE and mapCard==a then rejectMapPick(a,notice) end
    elseif command==PICK then
        Events.AudioPlay2DSound("AS2D_CHM_PICK")
        local message=ui("PICK_CONFIRMED",name(sent.card))
        if visible and currentTab=="draft" then
            local later={[40]=true,[71]=true,[73]=true,[75]=true,[747]=true,[752]=true}
            local nextDraft=Game.ChmGetDraft(player)
            if nextDraft and nextDraft.locked==0 and nextDraft.round~=a then
                showPendingRound(nextDraft)
            elseif waitingForCity(sent.card) then
                message=message.." "..ui("FOUND_CITY_FIRST")
                hide()
            elseif active[sent.card] and not later[sent.card] and Game.ChmGetRemaining(player,sent.card)>0 then
                showAvailableTargets(sent.card)
            else hide() end
        end
        Events.GameplayAlertMessage(message)
    elseif command==DEV_GRANT then
        local stage=stageLabel(b,Game.ChmGetRoundTurns())
        notice=c==player and ui("DEV_GRANTED",name(a),stage) or ui("DEV_GRANTED_TO",name(a),stage,seatLabel(c))
        Events.AudioPlay2DSound(revealSounds[CHMCardCatalog[a].tier+1])
        Events.GameplayAlertMessage(notice)
    elseif command==DEV_REVOKE then
        notice=ui("DEV_REMOVED",name(a),seatLabel(c))
        Events.GameplayAlertMessage(notice)
    elseif command==REROLL then
        local draft=Game.ChmGetDraft(player)
        if draft and draft.round==a then
            notice=ui("REROLLED",b,name(draft.slots[b].card))
            Events.AudioPlay2DSound("AS2D_CHM_REROLL")
        end
    else
        updateCurtain()
        -- Select the unit; move the camera unless it is on the tile you clicked.
        local unit=focus and Players[player]:GetUnitByID(focus)
        if unit then
            UI.SelectUnit(unit)
            if unit:GetPlot():GetPlotIndex()~=sent.plot then UI.LookAt(unit:GetPlot(),0) end
        end
        -- A unit pick stays on the map while the action has uses and units left to choose.
        if mapCard==a and mapUnits and Game.ChmGetRemaining(player,a)>0 then
            if next(pickableUnits(a)) then mapPick(a,true) else openTargets(a) end
        elseif mapCard==a then hide() end
        if visible and currentTab=="targets" and actionCard==a then
            if a~=43 and a~=47 and Game.ChmGetRemaining(player,a)>0 then showAvailableTargets(a)
            elseif waitingElsewhere(a) then show("owned")
            else hide() end
        end
        local unit=a==4 and Players[player]:GetUnitByID(b)
        if unit and unit:IsHasPromotion(GameInfoTypes.PROMOTION_CHM_TRAILBLAZER) then
            notice=ui("BOOTS_EQUIPPED",sent.label,unit:MaxMoves()/GameDefines.MOVE_DENOMINATOR,unit:VisibilityRange())
        elseif a==88 and markedDrop(a) then notice=ui("DROP_READY",Game.ChmGetDetail(player,88,1))
        elseif a==88 then notice=ui("CHRONO_COUNT",Game.ChmGetDetail(player,88,2))
        else notice=CHMActions.Completed(a,sent.label,sent.step) end
        Events.GameplayAlertMessage(notice)
    end
    draw()
end)
Controls.Close:RegisterCallback(Mouse.eLClick,hide)
Controls.Back:RegisterCallback(Mouse.eLClick,function() show("owned") end)
-- Cancelling a map pick returns to the list it was started from, or else to My augments.
local function cancelMap()
    if mountainSource and not pending then mapPick(559,true);return end
    local back=mapBack
    if back then openTargets(back) else show("owned") end
end
Controls.MapCancel:RegisterCallback(Mouse.eLClick,cancelMap)
-- While picking a tile, the tile under the cursor turns gold if it can be chosen and red if not.
Events.SerialEventMouseOverHex.Add(function(x,y)
    if not mapCard then return end
    local tile=Map.GetPlot(x,y)
    local index=tile and tile:GetPlotIndex()
    if index==hovered then return end
    local old=hovered
    hovered=index
    if old then outline(old) end
    if not index then return end
    local valid
    if mountainSource then valid=Game.ChmCanUse(559,mountainSource,index)
    elseif mapCard==559 then valid=next(CHMPoolSGActions.MountainDestinations(tile))~=nil
    elseif mapUnits then valid=candidates[index]~=nil else valid=Game.ChmCanUse(mapCard,index,mapOption(mapCard)) end
    hoverColor=valid and mapColors.valid or mapColors.invalid
    outline(index)
end)
Controls.Launcher:RegisterCallback(Mouse.eLClick,togglePanel)
Controls.OddsTab:RegisterCallback(Mouse.eLClick,function() show("odds") end)
Controls.LedgerTab:RegisterCallback(Mouse.eLClick,function() show("ledger") end)
Controls.DraftTab:RegisterCallback(Mouse.eLClick,function() show("draft") end)
Controls.OwnedTab:RegisterCallback(Mouse.eLClick,function() show("owned") end)
local function toggleDeveloper()
    if actor<0 then return end
    if currentTab=="developer" and not Controls.Shade:IsHidden() then hide() else show("developer") end
end
if developer then
    Controls.DevLabel:SetText(ui("DEV_PANEL"))
    Controls.DevTab:SetToolTipString(ui("DEV_TOGGLE"))
    Controls.DevTab:RegisterCallback(Mouse.eLClick,toggleDeveloper)
    Controls.DevSearchLabel:SetText(ui("DEV_SEARCH"))
    Controls.DevSearch:SetToolTipString(ui("DEV_SEARCH_TIP"))
    Controls.DevCategory:SetToolTipString(ui("DEV_CATEGORY_TIP"))
    Controls.DevAllLabel:SetText(ui("DEV_CATEGORIES"))
    Controls.DevCategoryHint:SetText(ui("DEV_CATEGORY_HINT"))
    Controls.DevResetLabel:SetText(ui("DEV_RESET"))
    Controls.DevReset:SetToolTipString(ui("DEV_RESET_TIP"))
    Controls.DevRoundOnly:SetToolTipString(ui("DEV_ROUND_TIP"))
    Controls.DevClear:SetToolTipString(ui("DEV_CLEAR"))
    Controls.DevTierLabel:SetText(ui("DEV_TIER"))
    Controls.DevStageLabel:SetText(ui("DEV_STAGE"))
    local box=Controls.DevSearch
    local function writeSearch(text)
        dev.writing=true
        -- Reset the native cursor before SetText, including on an explicit clear.
        box:ClearString()
        box:SetText(text)
        dev.writing=false
    end
    local function redrawCatalog()
        notice=nil
        draw()
        Controls.Scroll:SetScrollValue(0)
    end
    local function refreshCatalog()
        -- A toolbar click can clear the native edit without an edit callback.
        -- Keep the query through both the click and the ensuing focus change.
        dev.filterClicked=dev.text~=""
        redrawCatalog()
        if dev.filterClicked and box:GetText()~=dev.text then writeSearch(dev.text) end
    end
    local function filters(parent,labels,field,tips)
        local manager=InstanceManager:new(field=="stage" and "CHMDevRoundFilter" or "CHMDevFilter","Filter",parent)
        local buttons={}
        for i,text in ipairs(labels) do
            local value=tips and i or i-1
            local button=manager:GetInstance()
            if tips then button.Filter:SetToolTipString(ui(tips[i])) end
            buttons[i]=button
            if field=="stage" and i==1 then
                -- Auto also shows the turn it follows, which needs a wider button.
                button.Filter:SetSizeX(92);button.Face:SetSizeX(92)
                button.Selected:SetSizeX(84);button.Hover:SetSizeX(84)
            end
            button.Caption:SetText(text)
            button.Filter:RegisterCallback(Mouse.eLClick,function()
                dev[field]=tips and dev[field]==value and 0 or value
                dev.page=1
                refreshCatalog()
            end)
        end
        parent:CalculateSize()
        parent:ReprocessAnchoring()
        return buttons
    end
    dev.tiers=filters(Controls.DevTiers,{ui("DEV_ALL"),tierName(0),tierName(1),tierName(2)},"tier")
    local roundFilters={ui("DEV_AUTO")}
    for _,stage in ipairs(stages) do roundFilters[#roundFilters+1]=stage end
    dev.stages=filters(Controls.DevStages,roundFilters,"stage")
    dev.stages[1].Filter:SetToolTipString(ui("DEV_AUTO_TIP"))
    dev.owners=filters(Controls.DevOwnership,{ui("DEV_HELD"),ui("DEV_UNOWNED")},"ownership",{"DEV_OWNED_TIP","DEV_UNOWNED_TIP"})
    dev.actions=filters(Controls.DevActivation,{ui("DEV_MANUAL"),ui("DEV_AUTOMATIC")},"activation",{"DEV_MANUAL_TIP","DEV_AUTOMATIC_TIP"})
    Controls.DevRoundOnly:RegisterCallback(Mouse.eLClick,function()
        dev.roundOnly=not dev.roundOnly
        dev.page=1
        refreshCatalog()
    end)
    local function chooseCategory(family)
        if dev.family==family then family=nil end
        dev.family,dev.choosing,dev.page=family,false,1
        refreshCatalog()
    end
    Controls.DevCategory:RegisterCallback(Mouse.eLClick,function()
        dev.choosing=not dev.choosing
        refreshCatalog()
    end)
    local function allCategories() chooseCategory(nil) end
    Controls.DevCategory:RegisterCallback(Mouse.eRClick,allCategories)
    Controls.DevAllCategories:RegisterCallback(Mouse.eLClick,allCategories)
    dev.categories={}
    local categories=InstanceManager:new("CHMDevCategory","Pick",Controls.DevCategories)
    for family=0,15 do
        local button=categories:GetInstance()
        dev.categories[family]=button
        local x,y=family%4,math.floor(family/4)
        button.Pick:SetOffsetVal(x*194,39+y*53)
        button.Icon:SetTextureOffsetVal(x*32,y*32)
        button.Caption:SetText(ui("F"..family))
        button.Pick:RegisterCallback(Mouse.eLClick,function() chooseCategory(family) end)
    end

    -- Index each distinct localized effect only once, including variants at other powers.
    local function normalize(text)
        return text:lower():gsub("’","'"):gsub("%s+"," "):match("^%s*(.-)%s*$")
    end
    dev.index,dev.names={},{}
    for _,card in ipairs(CHMAvailableCards) do
        local code=cardCode(card):lower()
        local prefix=cardKey(card).."_"
        local parts,seen={code},{}
        local function add(text)
            if text and not seen[text] then
                seen[text]=true
                parts[#parts+1]=normalize(text)
            end
        end
        for _,strings in ipairs({CHMStrings,dev.other}) do
            local title=strings[prefix.."NAME"]
            dev.names[normalize(title)]=card
            add(title)
            add(strings["TXT_KEY_CHM_UI_F"..CHMCardCatalog[card].family])
            for _,stage in ipairs(stages) do
                add(strings[prefix.."HELP_"..stage])
                add(strings[prefix.."DETAIL_"..stage])
            end
            if card==56 then add(strings.TXT_KEY_CHM_UI_DEV_RANDOM_PRIZE) end
        end
        dev.index[card]={code=code,short=code:gsub("^([sgp])0(%d)$","%1%2"),search=table.concat(parts,"\n")}
    end
    dev.other=nil
    function dev.matches(card,entry,owned,round,seat)
        local preview
        for _,term in ipairs(dev.terms) do
            if term~=entry.short and not entry.search:find(term,1,true) then
                if not infantryCards[card] and not (card==56 and owned) then return false end
                preview=preview or normalize(offer(card,owned and owned.round or round,owned and owned.prize,seat,owned and owned.unit))
                if not preview:find(term,1,true) then return false end
            end
        end
        return true
    end

    local function setQuery(text)
        dev.text=text
        local query=normalize(text)
        if query==dev.query then return end
        dev.query,dev.terms,dev.page=query,{},1
        for term in query:gmatch("%S+") do dev.terms[#dev.terms+1]=term end
        redrawCatalog()
    end
    box:RegisterCallback(function()
        if dev.writing then return end
        local text=box:GetText()
        -- Civ V can send a transient empty edit before focus moves to the clicked row.
        -- Check the settled focus next frame instead of guessing from the old string length.
        dev.pendingEmpty=text=="" and dev.text~=""
        if not dev.pendingEmpty then dev.filterClicked=false;setQuery(text) end
    end)
    function dev.finishEdit()
        local keep=dev.filterClicked
        dev.pendingEmpty,dev.filterClicked=false,false
        local text=box:GetText()
        if keep or (text=="" and not box:HasFocus()) then
            if text~=dev.text then writeSearch(dev.text) end
        else setQuery(text) end
    end
    function dev.clearSearch()
        dev.pendingEmpty=false
        dev.text,dev.query,dev.terms,dev.page="","",{},1
        writeSearch("")
        refreshCatalog()
    end
    Controls.DevClear:RegisterCallback(Mouse.eLClick,dev.clearSearch)
    Controls.DevReset:RegisterCallback(Mouse.eLClick,function()
        dev.tier,dev.ownership,dev.activation=0,0,0
        dev.family,dev.choosing,dev.roundOnly=nil,false,false
        dev.clearSearch()
    end)
    Controls.DevPrev:RegisterCallback(Mouse.eLClick,function()
        dev.page=math.max(1,dev.page-1);refreshCatalog()
    end)
    Controls.DevSeatPrev:SetToolTipString(ui("DEV_SEAT_TIP"))
    Controls.DevSeatNext:SetToolTipString(ui("DEV_SEAT_TIP"))
    local function cycleSeat(step)
        local seats,current=testSeats(),testSeat()
        for i,id in ipairs(seats) do
            if id==current then dev.seat=seats[(i-1+step)%#seats+1];dev.page=1;break end
        end
        refreshCatalog()
    end
    Controls.DevSeatPrev:RegisterCallback(Mouse.eLClick,function() cycleSeat(-1) end)
    Controls.DevSeatNext:RegisterCallback(Mouse.eLClick,function() cycleSeat(1) end)
    Controls.DevNext:RegisterCallback(Mouse.eLClick,function()
        dev.page=dev.page+1;refreshCatalog()
    end)
end
Events.WorldMouseOver.Add(function(isOver) overWorld=isOver end)
ContextPtr:SetInputHandler(function(msg,key)
    if msg==KeyEvents.KeyDown and key==Keys.VK_ESCAPE and CHMWonder.Skip() then return true end
    if (msg==KeyEvents.KeyUp or msg==KeyEvents.KeyDown) and UIManager:GetControl() and UIManager:GetShift() then
        if developer and key==0x57 then
            if msg==KeyEvents.KeyUp and not mapCard and Controls.Shade:IsHidden() then CHMWonder.Preview() end
            return true
        end
        if developer and key==0x44 then
            if msg==KeyEvents.KeyUp then toggleDeveloper() end
            return true
        end
        if key==Keys.H then
            if msg==KeyEvents.KeyUp then togglePanel() end
            return true
        end
        -- Windows virtual key codes for the number row, using the draft round as a stable slot.
        if key and key>=0x31 and key<=0x38 and actor>=0 and Game.ChmGetDraft then
            local hand=Game.ChmGetDraft(actor)
            if pending or (hand and hand.locked==0 and not Controls.Shade:IsHidden() and currentTab=="draft") then return true end
            for _,e in ipairs(Game.ChmGetHistory()) do
                if e.player==actor and e.round==key-0x30 and (e.action=="pick" or e.action=="auto" or e.action=="bonus") and manualAction(e.card) then
                    if msg==KeyEvents.KeyUp then openTargets(e.card) end
                    return true
                end
            end
        end
    end
    -- Esc steps back one level: map pick or target list, then My augments, then the map.
    if msg==KeyEvents.KeyDown and key==Keys.VK_ESCAPE then
        if mapCard then cancelMap();return true end
        if Controls.Shade:IsHidden() then return false end
        if currentTab=="developer" and dev.choosing then dev.choosing=false;draw()
        elseif currentTab=="developer" and dev.text~="" and Controls.DevSearch:HasFocus() then dev.clearSearch()
        elseif currentTab=="targets" and confirmRemoval then confirmRemoval=nil;draw()
        elseif currentTab=="targets" then show("owned")
        else hide() end
        return true
    elseif mapCard and overWorld and msg==MouseEvents.LButtonDown then
        return true
    elseif mapCard and overWorld and msg==MouseEvents.LButtonUp then
        if pending then return true end
        local tile=Map.GetPlot(UI.GetMouseOverHex())
        local ids=tile and mapUnits and candidates[tile:GetPlotIndex()]
        if tile and mapCard==559 then
            local index=tile:GetPlotIndex()
            if mountainSource then
                local first=Map.GetPlotByIndex(mountainSource)
                local label=ui("PLOT",first:GetX(),first:GetY()).." → "..ui("PLOT",tile:GetX(),tile:GetY())
                setMapHint(ui("SENDING"))
                use(559,mountainSource,index,label,nil,index)
            else
                mapPick(559,true,index)
            end
        elseif ids and mapCard==75 then
            openTargets(75,unitOnTile(ids))
        elseif ids then
            local id=unitOnTile(ids)
            setMapHint(ui("SENDING"))
            use(mapCard,id,0,unitLabel(Players[actor]:GetUnitByID(id)),nil,tile:GetPlotIndex())
        elseif tile and mapUnits then
            setMapHint(CHMActions.InvalidUnit().."  "..CHMActions.MapHint(mapCard))
        elseif tile then
            local t,o=tile:GetPlotIndex(),mapOption(mapCard)
            if Game.ChmCanUse(mapCard,t,o) then
                setMapHint(ui("SENDING"))
                use(mapCard,t,o,ui("PLOT",tile:GetX(),tile:GetY()))
            elseif mapCard==88 then
                -- Every selected unit needs a tile, so the player picks again rather than leave any behind.
                local message=CHMActions.InvalidDrop()
                Events.GameplayAlertMessage(message)
                setMapHint(message)
            else
                setMapHint(CHMActions.InvalidTile().."  "..CHMActions.MapHint(mapCard))
            end
        end
        return true
    end
    return false
end)
Events.SerialEventGameDataDirty.Add(onDirty)
Events.SerialEventCityInfoDirty.Add(refreshWonderTracker)
Events.ActivePlayerTurnStart.Add(onDirty)
-- An ability that could not be used for at least two turns notifies its owner once it can be
-- used again: cooldowns and once-per-era uses. Shorter gaps are abilities that refresh every
-- turn. Each client checks its own player's augments at the end and start of its turns.
local readiness={}
local function checkReady(starting)
    local player=Game.GetActivePlayer()
    if player<0 or not Game.ChmGetDraft then return end
    local turn=Game.GetGameTurn()
    readiness[player]=readiness[player] or {}
    local seen=readiness[player]
    for _,e in ipairs(ownedEvents(player)) do
        if active[e.card] then
            local left=Game.ChmGetRemaining(player,e.card)
            local r=seen[e.card]
            if not r then
                seen[e.card]={left=left,since=turn}
            else
                if starting and left>0 and ((e.card==748 and left>r.left) or (r.left==0 and turn-r.since>=2)) then
                    notifyPlayer(player,ui("READY_AGAIN_TITLE"),ui("READY_AGAIN",name(e.card)))
                end
                if left==0 and r.left>0 then r.since=turn end
                r.left=left
            end
        end
    end
end
Events.ActivePlayerTurnStart.Add(function() checkReady(true) end)
Events.ActivePlayerTurnEnd.Add(function() toastRound=nil;checkReady(false) end)
GameEvents.ChmNuclearProgress.Add(function(player,bomb,percent)
    Events.GameplayAlertMessage(ui(bomb==1 and "PUBLIC_BOMB" or "PUBLIC_MANHATTAN",Game.ChmGetPlayerLabel(player),percent))
end)
Events.GameplaySetActivePlayer.Add(onDirty)
Events.SequenceGameInitComplete.Add(onDirty)
Events.LoadScreenClose.Add(function()
    -- Stock and EUI can open the first hand underneath the loading screen.
    if loadScreenClosed then return end
    loadScreenClosed=true
    if currentTab~="draft" or actor<0 or Controls.Shade:IsHidden() or not Game.ChmGetDraft then return end
    local hand=Game.ChmGetDraft(actor)
    if hand and hand.locked==0 then
        startDraftLock(actor,hand.round)
        draw()
    end
end)
GameEvents.ChmPickRequired.Add(function(id)
    if id~=Game.GetActivePlayer() then return end
    local lock=draftLocks[id]
    if lock and (Controls.Shade:IsHidden() or currentTab~="draft") then
        startDraftLock(id,lock.round)
    end
    show("draft")
    if not pending then
        notice=ui("PICK_BEFORE_END")
        draw()
    end
end)
ContextPtr:SetUpdate(function(delta)
    uiClock=uiClock+delta
    if dev.pendingEmpty or dev.filterClicked then dev.finishEdit() end
    if next(popups) then popups={} end
    stepDraftLocks(delta)
    local ready=loadScreenClosed and not mapCard and Controls.Shade:IsHidden()
    local wonder=CHMWonder.Update(ready,delta)
    local available=ready and (toastRound~=nil or wonder) and Controls.WonderCurtain:IsHidden() and not UI.IsCityScreenUp()
    local hideDraft=not available or not toastRound
    local hideWonder=not available or not wonder
    if Controls.DraftToast:IsHidden()~=hideDraft or Controls.WonderToast:IsHidden()~=hideWonder then
        Controls.DraftToast:SetHide(hideDraft)
        Controls.WonderToast:SetHide(hideWonder)
        Controls.WarToasts:CalculateSize()
        Controls.WarToasts:ReprocessAnchoring()
    end
end)
onDirty()
