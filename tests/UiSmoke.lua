-- Execute with Lua 5.1 from the Civ V installation, with the repo as the working directory.
-- Exercise the panel's real build, binding, ledger and target rendering code.
local measuredHeights={}
local function control(id)
    local c={hidden=false}
    function c:ChangeParent(parent) self.parent=parent end
    function c:SetHide(value) self.hidden=value end
    function c:IsHidden() return self.hidden end
    -- A focused edit box keeps its cursor through SetText. The game crashes on the next character
    -- typed if the cursor is then past the end of the text; ClearString puts it back at the start.
    function c:SetText(value)
        assert(type(value)=="string")
        assert(not self.focus or #value>=(self.cursor or 0),"SetText left a focused box's cursor past its text")
        self.text=value
    end
    function c:ClearString() self.text,self.cursor="",0 end
    function c:SetSizeX(v) self.width=v end
    function c:GetText() return self.text or "" end
    function c:SetScrollValue(value) self.scroll=value end
    function c:SetSizeY(v) self.height=v end
    function c:SetOffsetY(v) self.offsetY=v end
    function c:SetOffsetVal(x,y) self.offsetX,self.offsetY=x,y end
    function c:GetSizeY()
        local measured=measuredHeights[id]
        if type(measured)=="function" then return measured(self) end
        return self.height or measured or 20
    end
    function c:SetFontByName(name) self.font=name end
    function c:SetAlpha(value) self.alpha=value end
    function c:SetSizeVal(w,h) self.width,self.height=w,h end
    function c:GetSizeVal() return self.width,self.height end
    function c:SetTexture(value) local f=assert(io.open("ui/"..value,"rb")); assert(f:read(4)=="DDS "); f:close(); self.texture=value end
    function c:SetTextureOffsetVal(x,y) assert(x>=0 and y>=0); self.texX,self.texY=x,y end
    function c:SetToolTipString(value) assert(type(value)=="string");self.tip=value end
    function c:SetDisabled(value) self.disabled=value end
    function c:HasFocus() return self.focus==true end
    function c:RegisterCallback(first,cb)
        if cb and first==Mouse.eRClick then self.rclick=cb
        elseif cb and first==Mouse.eMouseEnter then self.enter=cb
        elseif cb and first==Mouse.eMouseExit then self.exit=cb
        else self.click=cb or first end
    end
    function c:ClearCallback(button)
        assert(button==Mouse.eLClick)
        self.click=nil
    end
    function c:SetInputHandler(cb) self.input=cb end
    function c:CalculateSize() end
    function c:DestroyAllChildren() self.children={} end
    function c:ReprocessAnchoring() end
    function c:CalculateInternalSize() end
    return c
end
local function controls() return setmetatable({},{__index=function(t,key)
    if key=="Scrap" then return nil end -- The CHM layout has no EUI pool container.
    local c=control(key);t[key]=c;return c
end}) end
Controls=controls();Controls.Shade:SetHide(true)
ContextPtr=control()
function ContextPtr:GetID() return "CHMDraft" end
function ContextPtr:SetUpdate(cb) self.update=cb end
function ContextPtr:SetShutdown(cb) self.shutdown=cb end
function ContextPtr:ClearUpdate() self.update=nil end
local groups={}
local byParent={}
local eui=os.getenv("CHM_UI_TEST_EUI")
local file=assert(io.open("ui/CHMDraft.xml","rb"))
local layouts={}
local panelXml=file:read("*a")
assert(not panelXml:find('ID="ActionLauncher"',1,true) and not panelXml:find('ID="ActionsTab"',1,true))
for name,body in panelXml:gmatch('<Instance Name="([^"]+)">(.-)</Instance>') do layouts[name]=body end
-- The exit button has its own enabled bronze plate and a hover state, apart from the tabs.
local closeXml=assert(panelXml:match('<Button ID="Close".-</Button>'))
assert(closeXml:find('TextureOffset="576,582"',1,true) and closeXml:find('<ShowOnMouseOver><Image[^>]-TextureOffset="732,582"'))
file:close()
-- In the Firaxis renderer "Full" measures the screen, even inside a 770px list row.
for _,name in ipairs({"CHMPlayerHeader","CHMTargetCard"}) do
    assert(not layouts[name]:find('Size="[^"]*Full'),name.." draws outside the player panel")
end
function ContextPtr:BuildInstance(name,instance)
    for id in assert(layouts[name]):gmatch('%sID="([^"]+)"') do instance[id]=control(id) end
end
function ContextPtr:BuildInstanceForControl(name,instance,parent)
    self:BuildInstance(name,instance)
    parent.children=parent.children or {}
    table.insert(parent.children,instance)
end
InstanceManager={}
function InstanceManager:new(key,root,parent)
    local group={items={}}
    groups[key]=group
    byParent[parent]=group
    function group:GetInstance() local v=controls(); table.insert(self.items,v);return v end
    function group:ResetInstances() self.items={} end
    return group
end
local function event()
    local v={}
    function v.Add(cb) v[#v+1]=cb end -- the game calls every handler, in the order added
    return setmetatable(v,{__call=function(_,...) for _,cb in ipairs(v) do cb(...) end end})
end
local function events() return setmetatable({},{__index=function(t,k) local v=event();t[k]=v;return v end}) end
GameEvents=events();LuaEvents=events()
-- The game creates GameEvents and LuaEvents on first use but has a fixed set of engine Events:
-- a name missing from stock Civilization V scripts fails here as it fails in game.
ButtonPopupTypes={BUTTONPOPUP_WONDER_COMPLETED_ACTIVE_PLAYER=69,BUTTONPOPUP_NATURAL_WONDER_REWARD=56}
local engineEvents={"SerialEventGameMessagePopup","SerialEventGameMessagePopupShown","SerialEventGameMessagePopupProcessed",
    "ActivePlayerTurnEnd","ActivePlayerTurnStart","AddPopupTextEvent","AudioPlay2DSound","ClearHexHighlightStyle",
    "GameplayAlertMessage","GameplayFX","GameplaySetActivePlayer","LoadScreenClose","LocalMachineUnitPositionChanged",
    "SequenceGameInitComplete","SerialEventCityInfoDirty","SerialEventGameDataDirty","SerialEventHexHighlight",
    "SerialEventMouseOverHex","SerialEventUnitTeleportedToHex","WorldMouseOver"}
Events={}
for _,name in ipairs(engineEvents) do Events[name]=event() end
setmetatable(Events,{__index=function(_,k) error("Civilization V has no engine event Events."..tostring(k),2) end})
local sounds={}
local revealSounds={"AS2D_CHM_REVEAL_SILVER","AS2D_CHM_REVEAL_GOLD","AS2D_CHM_REVEAL_PRISMATIC"}
local pickSound,rerollSound="AS2D_CHM_PICK","AS2D_CHM_REROLL"
-- Every cue the panel played is one the package defines in sounds/XML.
local function assertSoundsDefined()
    local f=assert(io.open("sounds/XML/CHM_Audio2DScripts.xml","rb"));local scripts=f:read("*a");f:close()
    for _,sound in ipairs(sounds) do assert(scripts:find("<ScriptID>"..sound.."</ScriptID>",1,true),sound) end
end
Events.AudioPlay2DSound.Add(function(sound) sounds[#sounds+1]=sound end)
Mouse={eLClick=1,eRClick=2,eMouseEnter=3,eMouseExit=4};Keys={VK_ESCAPE=27,H=72};KeyEvents={KeyDown=1,KeyUp=3};MouseEvents={LButtonUp=2}
UIManager={GetControl=function()return true end,GetShift=function()return true end}
function IconHookup() return false end
function CivIconHookup(id,_,crest) crest.player=id end
function include(name)
    if name=="CHMTierPanel" or name=="CHMActions" or name=="CHMPoolSGActions" or name=="CHMWonderCompletion" then dofile("ui/"..name..".lua") end
    if eui and (name=="InstanceManager" or name=="StackInstanceManager") then
        dofile(eui.."/zEUI/"..name..".lua")
        if name=="InstanceManager" then
            local create=InstanceManager.new
            function InstanceManager:new(key,...)
                local manager=create(self,key,...)
                local get,reset=manager.GetInstance,manager.ResetInstances
                groups[key]=manager
                    local _,parent=...
                    byParent[parent]=manager
                manager.items={}
                function manager:GetInstance(...)
                    local row,new=get(self,...)
                    table.insert(self.items,row)
                    return row,new
                end
                function manager:ResetInstances(...) reset(self,...);self.items={} end
                return manager
            end
        end
    end
    if name:sub(1,4)=="CHM_" then dofile(assert(os.getenv("CHM_UI_TEST_TEXT")).."/"..name..".lua") end
end
function Vector2(x,y) return {x=x,y=y} end
function Vector4(r,g,b,a) return {r,g,b,a} end
function ToHexFromGrid(v) return v end
function HexToWorld(hex) return {world=hex} end
GameDefines={MAX_MAJOR_CIVS=2,MAX_CIV_PLAYERS=2,MOVE_DENOMINATOR=60}
GameInfoTypes={UNITCLASS_WORKER=4,PROMOTION_CHM_TRAILBLAZER=12}
local city={GetID=function() return 47 end,GetName=function()return "York" end,GetNumCityPlots=function()return 1 end,GetPopulation=function()return 6 end}
function city:IsHasBuilding() return true end
function city:GetX() return 6 end
function city:GetY() return 11 end
function city:CanBuyPlotAt(x,y) return x==10 and y==11 end
function city:GetBuyPlotCost() return 60 end
function city:GetProductionBuilding() return 1 end
local tile={GetX=function()return 10 end,GetY=function()return 11 end,GetPlotIndex=function()return 13 end,
    GetTerrainType=function()return 1 end,GetOwner=function()return -1 end,IsVisible=function()return true end}
function city:GetCityIndexPlot(i) if i==0 then return tile end end
local unit={GetID=function()return 27 end,GetPlot=function()return tile end,GetUnitType=function()return 1 end,GetUnitClassType=function()return 4 end,
    GetOwner=function()return 0 end,IsCombatUnit=function()return true end,IsInvisible=function()return false end}
function unit:GetX() return 10 end
function unit:GetY() return 11 end
function unit:GetExperience() return 5 end
function unit:GetNameKey() return "TXT_KEY_STOCK" end
function unit:GetCurrHitPoints() return 25 end
local equipped=false
function unit:MaxMoves() return equipped and 180 or 120 end
function unit:VisibilityRange() return equipped and 3 or 2 end
function unit:IsHasPromotion(p) return equipped and p==GameInfoTypes.PROMOTION_CHM_TRAILBLAZER end
local function iterator(v) local first=true;return function() if first then first=false;return v end end end
local player={GetCivilizationType=function()return 0 end,IsAlive=function()return true end,IsHuman=function()return true end,
  GetTeam=function()return 0 end,
  GetNumCities=function()return 1 end,
  GetCapitalCity=function() return city end,
  GetCityByID=function(self,id) if id==47 then return city end end,
  GetUnitByID=function(self,id) if id==27 then return unit end end,
  Units=function()return iterator(unit)end,Cities=function()return iterator(city)end}
Players={[0]=player,[1]=player}
Map={GetPlotByIndex=function()return tile end,GetPlot=function()return tile end,PlotXYWithRangeCheck=function()return tile end}
function Map.PlotDirection(x,y,d)
    if d==0 then return {GetNumUnits=function() return 1 end,GetUnit=function()
        return setmetatable({GetID=function()return 28 end,GetExperience=function()return 15 end,GetCurrHitPoints=function()return 80 end,GetX=function()return 11 end},{__index=unit})
    end} end
end
function Map.PlotDistance(x1,y1,x2,y2) return math.abs(x2-x1)+math.abs(y2-y1) end
local function info()
    local row={Description="TXT_KEY_STOCK",ShortDescription="TXT_KEY_STOCK",ID=1}
    return setmetatable({},{__index=function()return row end,__call=function()return iterator(row)end})
end
GameInfo={GameSpeeds={[2]={ResearchPercent=100,TrainPercent=100}},GoodyHuts=info(),Beliefs=info(),Units=info(),Civilizations=info(),Builds=info(),Technologies=info(),Buildings=info(),Terrains=info()}
GameInfo.Specialists=function() return iterator({ID=4,GreatPeopleUnitClass="UNITCLASS_SCIENTIST"}) end
GameInfo.Units.UNIT_GREEK_COMPANIONCAVALRY={Description="TXT_KEY_UNIT_GREEK_COMPANIONCAVALRY"}
GameInfo.Units[4]={Description="TXT_KEY_UNIT_WARRIOR"}
GameInfo.Units[5]=GameInfo.Units.UNIT_GREEK_COMPANIONCAVALRY
local mode=os.getenv("CHM_UI_TEST_LANG") or "DE_DE"
local speech="en_US"
Locale={GetCurrentSpokenLanguage=function()return {Type=speech} end,
    GetCurrentLanguage=function()return {Type=mode} end,
 ConvertTextKey=function(key,...) return key.." "..table.concat({...}," ") end,
 LookupLanguage=function(lang,key)
     assert(lang==(mode=="ZH_HANT_HK" and "zh_Hant_HK" or "en_US"))
     if key=="TXT_KEY_UNIT_GREEK_COMPANIONCAVALRY" then return mode=="ZH_HANT_HK" and "夥友騎兵" or "Companion Cavalry" end
     return mode=="ZH_HANT_HK" and "勇士" or "Warrior"
 end}
local selectedUnit
local lookedAt,selectedBy={},{}
UI={LookAt=function(plot)lookedAt[#lookedAt+1]=plot end,GetMouseOverHex=function()return 10,11 end,GetHeadSelectedUnit=function()return selectedUnit end,
    SelectUnit=function(u)selectedBy[#selectedBy+1]=u end}
local function zero()return 0 end
local current=1
local log={}
local function draft() return {round=8,tier=CHMCardCatalog[current].tier,turn=130,locked=0,revision=3,canReroll=true,
    slots={{card=current,prize=current==56 and 1 or 0},{card=current,prize=0},{card=current,prize=0}}} end
local sent,submissions,draftSubmissions=nil,0,0
Game={IsGameMultiPlayer=function()return false end,GetGameSpeedType=function()return 2 end,GetActivePlayer=zero,GetGameTurn=function()return 110 end,GetElapsedGameTurns=function()return 110 end,ChmGetDraft=draft,ChmGetHistory=function()return log end,
 ChmGetPlayerLabel=function(i)return "P"..i end,ChmGetDetail=function(_,card,field)
    if card==748 then return field==0 and 42 or 48 end
    if card==731 then return ({4,5})[field+1] or -1 end
    if card==56 then return 1 end
    if card==88 then return field==0 and 13 or 3 end
    return -1 end,
 ChmGetRoundTurns=function()return {0,15,37,60,90,127,164,194},{1,2,3,4,5,6,7,8} end,
 ChmGetBuildID=function()return "UI test" end,ChmGetInfantry=function(_,card,round)
    if card==84 and round==5 then return "UNIT_GREEK_COMPANIONCAVALRY" end
    return "UNIT_WARRIOR" end,
 ChmGetWonderRaces=function()return {} end,ChmGetPendingGrants=function()return {} end,
 ChmGetPreview=function(card,target,option)
    if card==747 then return option==8 and {unit=1,gold=50} or {unit=1,faith=40} end
    if card==71 then return {gold=240,food=0,production=0} end
    if card==78 then return {gold=60,food=0,production=0} end
    if card==16 or card==81 then return {gold=5,food=0,production=0} end
    if card==14 or card==64 then return {food=2,production=1} end
 end,
 ChmCanAct=function()return true end,ChmCanUse=function(c)return c~=4 or not equipped end,ChmGetRemaining=function(_,c)return c==4 and equipped and 0 or 1 end,ChmGetUseRevision=zero,
 ChmSubmitUse=function(card,target,option,revision)submissions=submissions+1;sent={card,target,option,revision};return true end,
 ChmSubmitReroll=function()draftSubmissions=draftSubmissions+1;return true end,ChmSubmitPick=function()draftSubmissions=draftSubmissions+1;return true end}
local curtainLists={}
Game.ChmGetIronCurtain=function(id) return curtainLists[id] or {marked={},shielded={}} end
local devMode=os.getenv("CHM_UI_TEST_DEV")=="1"
local grantsByPlayer={[0]={},[1]={}}
local grantSent,revokeSent
Game.ChmIsDeveloper=function() return devMode end
Game.ChmGetDevGrants=function(id) return grantsByPlayer[id or Game.GetActivePlayer()] end
Game.ChmDevGrant=function(card,round,seat)
    grantSent={card,round,seat};return true
end
Game.ChmDevRevoke=function(card,seat)
    revokeSent={card,seat};return true
end
dofile("ui/CHMDraft.lua")
assert(not Controls.LauncherSignal:IsHidden() and not Controls.DraftActive:IsHidden())
assert(groups.CHMCard.items[1].Choose.disabled and groups.CHMCard.items[1].Shuffle.disabled and Controls.Status.text:find("2"))
groups.CHMCard.items[1].Choose.click()
groups.CHMCard.items[1].Shuffle.click()
assert(draftSubmissions==0)
ContextPtr.update(4) -- the frame that introduced the panel included a slow map load
assert(Controls.Status.text:find("2"))
ContextPtr.update(3) -- the first hand can already be behind the load screen
assert(#sounds==0)
Events.LoadScreenClose()
assert(#sounds==1 and sounds[1]==revealSounds[CHMCardCatalog[current].tier+1])
ContextPtr.update(0)
ContextPtr.update(1.125)
assert(Controls.Status.text:find("1") and groups.CHMCard.items[1].Choose.disabled)
Controls.Close.click()
Controls.Launcher.click()
Events.SerialEventGameDataDirty()
ContextPtr.update(0.75)
assert(#sounds==1)
groups.CHMCard.items[1].Choose.click()
assert(draftSubmissions==0 and groups.CHMCard.items[1].Shuffle.disabled)
ContextPtr.update(0.125)
assert(not groups.CHMCard.items[1].Choose.disabled and not groups.CHMCard.items[1].Shuffle.disabled)
-- A map move refreshes the draft, then the player clicks the rightmost reroll.
-- The same buttons must use the hand now on screen, including its revision.
do
    local get, submit = Game.ChmGetDraft, Game.ChmSubmitReroll
    local right = groups.CHMCard.items[3]
    local reroll, pick = right.Shuffle.click, right.Choose.click
    local hand = draft()
    hand.revision = 7
    Game.ChmGetDraft = function() return hand end
    local count = 0
    Game.ChmSubmitReroll = function(round,slot,revision)
        assert(round==8 and slot==3 and revision==7)
        count=count+1
        return true
    end
    Events.SerialEventGameDataDirty()
    assert(groups.CHMCard.items[3].Shuffle.click==reroll and groups.CHMCard.items[3].Choose.click==pick,
        "draft refresh replaced live click handlers")
    reroll()
    assert(right.Shuffle.disabled and count==1)
    GameEvents.ChmCommandResult(0,1172,8,3,7,0,false)
    assert(not right.Shuffle.disabled and right.Shuffle.click==reroll)
    Game.ChmGetDraft, Game.ChmSubmitReroll = get, submit
    Events.SerialEventGameDataDirty()
end
local notifications={}
NotificationTypes={NOTIFICATION_GENERIC=1}
function player:AddNotification(kind,message,title,x,y)
    assert(kind==NotificationTypes.NOTIFICATION_GENERIC)
    notifications[#notifications+1]={message,title,x,y}
end
GameInfo.Buildings[101]={Description="A"}
GameInfo.Buildings[102]={Description="B"}
local lookup=Locale.LookupLanguage
Locale.LookupLanguage=function(lang,key) if key=="A" or key=="B" then return key end;return lookup(lang,key) end
local first={building=101,player=0,turns=4}
local rival={building=101,player=1,turns=6}
local second={building=102,player=0,turns=3}
local tracking={first,rival,second}
Game.ChmGetWonderRaces=function()return tracking end
Events.SerialEventCityInfoDirty()
local function hasText(text,part) return text:find(part,1,true) end
local chinese=mode=="ZH_HANT_HK"
assert(not Controls.WonderTracker:IsHidden())
assert(hasText(Controls.WonderLines.text,"A") and hasText(Controls.WonderLines.text,"B"))
assert(hasText(Controls.WonderLines.text,chinese and "領先 2 回合" or "Ahead by 2 turns"))
assert(#notifications==1 and hasText(notifications[1][1],chinese and "領先 2 回合" or "Ahead by 2 turns"))
rival.turns=3
ContextPtr.update(1.1)
assert(hasText(Controls.WonderLines.text,chinese and "落後 1 回合" or "Behind by 1 turn"))
assert(#notifications==2)
rival.turns=4
Events.SerialEventCityInfoDirty()
assert(hasText(Controls.WonderLines.text,chinese and "持平" or "Tied"))
tracking={}
Events.SerialEventCityInfoDirty()
assert(Controls.WonderTracker:IsHidden())
GameEvents.ChmRewardReceived(1,21,1,50,-1)
assert(#notifications==3)
GameEvents.ChmRewardReceived(0,21,1,50,-1)
GameEvents.ChmRewardReceived(0,712,0,2,1)
assert(#notifications==5 and hasText(notifications[4][1],chinese and "50 金幣" or "50 Gold"))
assert(hasText(notifications[5][1],chinese and "2 個新單位" or "2 ×"))
do
    GameInfo.Civilizations[1]={ShortDescription="Assyria"}
    Locale.LookupLanguage=function(lang,key)
        if key=="Assyria" then return lang=="zh_Hant_HK" and "亞述" or "Assyria" end
        return lookup(lang,key)
    end
    Players[1]={GetCivilizationType=function()return 1 end,IsAlive=function()return true end}
    GameEvents.ChmAugmentActivated(1,88,13)
    GameEvents.ChmAugmentActivated(1,664,-1)
    GameEvents.ChmAugmentActivated(1,322,13)
    Players[1]=player
    local drop=notifications[6]
    for round=1,8 do
        assert(CHMStrings["TXT_KEY_CHM_P28_DETAIL_R"..round]==CHMStrings["TXT_KEY_CHM_P28_HELP_R"..round])
    end
    local name=CHMStrings.TXT_KEY_CHM_P28_NAME
    local expected=chinese and ("「亞述」的技能「"..name.."」已發動。") or ("Assyria activated “"..name.."”.")
    assert(#notifications==8 and drop[1]==expected and drop[2]==expected)
    assert(drop[3]==tile:GetX() and drop[4]==tile:GetY())
    local shield=notifications[7]
    assert(hasText(shield[1],CHMStrings.TXT_KEY_CHM_P64_NAME) and shield[1]==shield[2])
    assert(shield[3]==-1 and shield[4]==-1)
    local camp=notifications[8]
    assert(hasText(camp[1],CHMStrings.TXT_KEY_CHM_S124_NAME) and hasText(camp[1],"10, 11"))
    assert(camp[3]==tile:GetX() and camp[4]==tile:GetY())
end
Locale.LookupLanguage=lookup
-- Every package tells its player about each test grant and removal, including ones for other players.
GameEvents.ChmTestChange(1,0,21,6,false)
GameEvents.ChmTestChange(0,1,21,6,true)
do
    local granted,removed=notifications[9],notifications[10]
    assert(#notifications==10 and granted[1]==granted[2] and removed[1]==removed[2] and granted[1]~=removed[1])
    for _,notice in ipairs({granted[1],removed[1]}) do
        assert(hasText(notice,CHMStrings.TXT_KEY_CHM_S21_NAME) and hasText(notice,"P0") and hasText(notice,"P1"))
        assert(not notice:find("{",1,true) and not notice:find("TXT_KEY",1,true))
    end
    assert(hasText(granted[1],"T127"))
end
assert(CHMStrings.TXT_KEY_CHM_S21_HELP_R1:find("75",1,true)
       and CHMStrings.TXT_KEY_CHM_S21_HELP_R1:find("10",1,true)
       and CHMStrings.TXT_KEY_CHM_S21_HELP_R1:find("300",1,true))
assert(not CHMStrings.TXT_KEY_CHM_P27_HELP_R7:find("164",1,true))
assert(CHMStrings.TXT_KEY_CHM_P27_DETAIL_R7:find("20%%"))
assert(CHMStrings.TXT_KEY_CHM_P52_HELP_R1:find("25%%") and CHMStrings.TXT_KEY_CHM_P52_HELP_R1:find("75",1,true))
local playtestNote=CHMStrings.TXT_KEY_CHM_UI_PLAYTEST_NOTE
assert(playtestNote==(mode=="ZH_HANT_HK" and "尚待實機驗證，可能出現未預期的錯誤。" or
                                            "Awaiting playtesting. Unexpected bugs may occur."))
for id,info in pairs(CHMCardCatalog) do
    current=id;log={{player=0,round=8,tier=info.tier,slot=1,turn=130,card=id,action="pick",prize=id==56 and 1 or 0}}
    Controls.DraftTab.click()
    assert(#groups.CHMCard.items==3 and groups.CHMCard.items[1].Name.text)
    assert(not groups.CHMCard.items[1].Name.text:find("TXT_KEY"))
    assert(groups.CHMCard.items[1].PlaytestMarker:IsHidden()==(not info.playtest))
    assert((groups.CHMCard.items[1].Choose.tip:find(playtestNote,1,true)~=nil)==(info.playtest==true))
    assert(groups.CHMCard.items[1].Prism:IsHidden()==(info.tier~=2))
    if id==748 then
        local help=groups.CHMCard.items[1].Help.text
        assert(help:find("42",1,true) and help:find("48",1,true))
    end
    if id==91 then
        local card=groups.CHMCard.items[1]
        assert(info.code=="G31" and info.tier==1 and card.Family.text==CHMStrings.TXT_KEY_CHM_UI_F6)
        assert(card.Art.texture=="CHM_G31.dds" and card.Art.texX==0 and card.Art.texY==0 and card.Frame.texture=="CHM_Frame1.dds")
    end
    if id==16 then assert(info.code=="G135" and info.tier==1 and groups.CHMCard.items[1].Frame.texture=="CHM_Frame1.dds") end
    assert(not groups.CHMCard.items[1].RerollContent:IsHidden() and groups.CHMCard.items[1].ShuffleText:IsHidden())
    assert(groups.CHMCard.items[1].RerollLabel.text==CHMStrings.TXT_KEY_CHM_UI_REROLL)
    assert(not Controls.Subhead.text:find("{1_"))
    Controls.OwnedTab.click()
    assert(#groups.CHMRow.items==1)
    assert((groups.CHMRow.items[1].Body.text:find(playtestNote,1,true)~=nil)==(info.playtest==true))
    if id==731 then
        local row=groups.CHMRow.items[1].Body.text
        assert(hasText(row,"2/4") and hasText(row,mode=="ZH_HANT_HK" and "勇士、夥友騎兵" or "Warrior, Companion Cavalry"))
    end
    groups.CHMRow.items[1].Row.click()
    if id==747 then
        local targets=groups.CHMTargetCard.items
        assert(#targets==2 and targets[1].Compare.text=="[ICON_GOLD] 50" and targets[2].Compare.text=="[ICON_PEACE] 40")
    elseif id==748 then assert(#groups.CHMTargetCard.items==1)
    elseif id==752 then
        local targets=groups.CHMTargetCard.items
        assert(#targets==1 and targets[1].TargetName.text:find("15 XP · 80 HP",1,true) and targets[1].TargetHelp.text:find("5 XP · 25 HP",1,true))
    end
    local automatic={[13]=true,[14]=true,[16]=true,[18]=true,[24]=true,[48]=true,[54]=true,[55]=true,[57]=true,[58]=true,[64]=true,[73]=true,[76]=true,[81]=true,[84]=true,[89]=true,[91]=true}
    if automatic[id] then
        assert(Controls.Header.text==CHMStrings.TXT_KEY_CHM_OWNED and Controls.MapMode:IsHidden() and not groups.CHMRow.items[1].Lead.text:find("Ctrl",1,true))
    end
end
-- Rebuild each speed's real Lua dictionary and feed its eight round-specific tooltips
-- through the chooser. The verification copy stays distinct from the scaling values.
do
    local speed=GameInfo.GameSpeeds[Game.GetGameSpeedType()]
    local originalCalendar=Game.ChmGetRoundTurns
    local filename=mode=="ZH_HANT_HK" and "CHM_TraditionalChinese" or "CHM_English"
    for _,percent in ipairs({67,100,150,300}) do
        speed.ResearchPercent=percent
        speed.TrainPercent=percent
        Game.ChmGetRoundTurns=function()
            local dates={}
            for i,turn in ipairs({0,10,25,40,60,85,110,130}) do dates[i]=math.floor((turn*percent+33)/67) end
            return dates,{1,2,3,4,5,6,7,8}
        end
        include(filename)
        -- No card awaits playtesting now. Mark these five so the ribbon and note stay covered.
        for _,id in ipairs({9,21,91,87,165}) do CHMCardCatalog[id].playtest=true end
        for round=1,8 do
            Game.ChmGetDraft=function() local hand=draft();hand.round=round;return hand end
            local hammers=CHMStrings["TXT_KEY_CHM_P11_DETAIL_R"..round]
            local gold=math.floor((({100,130,170,210,250,310,380,450})[round]*percent+33)/67)
            assert(hasText(hammers,gold..(chinese and " 金幣" or " Gold")))
            assert(hasText(hammers,chinese and "每點 3 金幣" or "3 Gold per remaining Production"))
            assert(hasText(hammers,chinese and "下回合開始時" or "start of your next turn"))
            for _,id in ipairs({9,21,91,87,165}) do
                current=id
                Controls.DraftTab.click()
                local c=groups.CHMCard.items[1]
                local key="TXT_KEY_CHM_"..CHMCardCatalog[id].code
                assert(not c.PlaytestMarker:IsHidden() and c.PlaytestNote.text==CHMStrings.TXT_KEY_CHM_UI_PLAYTEST_TAG)
                assert(c.Help.text==CHMStrings[key.."_HELP_R"..round])
                assert(c.Choose.tip==CHMStrings[key.."_DETAIL_R"..round].."[NEWLINE]"..playtestNote)
            end
        end
    end
    speed.ResearchPercent=100;speed.TrainPercent=100;Game.ChmGetRoundTurns=originalCalendar;include(filename)
    Game.ChmGetDraft=draft
    -- A prize preview uses a different effect string. Flag it as a future review case.
    current=56;CHMCardCatalog[56].playtest=true
    Controls.DraftTab.click()
    local c=groups.CHMCard.items[1]
    assert(not c.PlaytestMarker:IsHidden() and c.Help.text~=CHMStrings.TXT_KEY_CHM_G26_HELP_R8)
    assert(c.Choose.tip:find(playtestNote,1,true))
    CHMCardCatalog[56].playtest=nil
    ContextPtr.update(0);ContextPtr.update(2)
end
current=84
Game.ChmGetDraft=function() local hand=draft();hand.round=5;hand.locked=84;hand.slots[2].card=9;return hand end
Controls.DraftTab.click()
assert(groups.CHMCard.items[1].Help.text:find(mode=="ZH_HANT_HK" and "夥友騎兵" or "Companion Cavalry",1,true))
assert(groups.CHMCard.items[1].Help.text:find("+20%",1,true))
-- The chosen card keeps its bright label; the cards passed over step back.
assert(groups.CHMCard.items[1].Choose.alpha==1 and groups.CHMCard.items[1].Shuffle.alpha==1)
assert(groups.CHMCard.items[2].Choose.alpha<1 and groups.CHMCard.items[2].Shuffle.alpha<1)
-- Long copy drops to the small font, then stops at a word with a hint. The tooltip keeps the full text.
do
    Game.ChmGetDraft=draft
    for _,id in ipairs(CHMAvailableCards) do
        local help=CHMStrings["TXT_KEY_CHM_"..CHMCardCatalog[id].code.."_HELP_R8"]
        -- G26 and the infantry cards show a per-player preview instead of the round text.
        local preview={[40]=true,[49]=true,[56]=true,[63]=true,[75]=true,[79]=true,[84]=true}
        if not preview[id] and help and #help>120 then current=id;break end
    end
    local key="TXT_KEY_CHM_"..CHMCardCatalog[current].code
    Controls.DraftTab.click()
    local c=groups.CHMCard.items[1]
    local full=c.Help.text
    assert(c.Help.font=="TwCenMT16" and c.MoreHint:IsHidden() and #full>60)
    measuredHeights.Help=function(label) return label.font=="TwCenMT16" and 200 or 90 end
    Controls.DraftTab.click()
    c=groups.CHMCard.items[1]
    assert(c.Help.font=="TwCenMT14" and c.Help.text==full and c.MoreHint:IsHidden())
    measuredHeights.Help=function(label) return #label.text>40 and 200 or 60 end
    Controls.DraftTab.click()
    c=groups.CHMCard.items[1]
    local ellipsis=CHMStrings.TXT_KEY_CHM_UI_ELLIPSIS
    local cut=c.Help.text
    local kept=cut:sub(1,-#ellipsis-1)
    assert(not c.MoreHint:IsHidden() and c.MoreHint.text==CHMStrings.TXT_KEY_CHM_UI_MORE_ON_HOVER)
    assert(#cut<=40 and #kept>0 and cut:sub(-#ellipsis)==ellipsis and full:sub(1,#kept)==kept)
    assert(not full:sub(#kept+1,#kept+1):match("%w") and select(2,kept:gsub("%[",""))==select(2,kept:gsub("%]","")))
    assert(c.Choose.tip:find(CHMStrings[key.."_DETAIL_R8"],1,true)==1)
    measuredHeights.Help=nil
end
Game.ChmGetDraft=draft
current=75;log[1].card=75
measuredHeights.TargetCopy=112
local function cardName(id) return CHMStrings["TXT_KEY_CHM_"..CHMCardCatalog[id].code.."_NAME"] end
-- An action row reads as a button with its verb on a plate; Esc and Back both step back to My augments.
Controls.OwnedTab.click()
assert(not groups.CHMRow.items[1].Plate:IsHidden() and groups.CHMRow.items[1].Lead:IsHidden()
    and groups.CHMRow.items[1].PlateLabel.text==CHMActions.Label(75) and not groups.CHMRow.items[1].ReadyEdge:IsHidden())
assert(Controls.Subhead.text==CHMStrings.TXT_KEY_CHM_UI_READY_COUNT:gsub("{1_Count}","1"))
groups.CHMRow.items[1].Row.click()
assert(Controls.Header.text==cardName(75) and not Controls.Back:IsHidden())
assert(ContextPtr.input(KeyEvents.KeyDown,Keys.VK_ESCAPE) and not Controls.Shade:IsHidden()
    and Controls.Header.text==CHMStrings.TXT_KEY_CHM_OWNED and Controls.Back:IsHidden())
groups.CHMRow.items[1].Row.click()
Controls.Back.click()
assert(Controls.Header.text==CHMStrings.TXT_KEY_CHM_OWNED and not Controls.Shade:IsHidden())
selectedUnit=unit
groups.CHMRow.items[1].Row.click()
-- The first row picks the unit on the map; the unit rows follow.
assert(#groups.CHMTargetCard.items==2 and groups.CHMTargetCard.items[1].TargetName.text==CHMActions.UnitMapRow()
    and groups.CHMTargetCard.items[2].TargetName.text:find("York",1,true))
-- Units are placed by their nearest city instead of grid coordinates; the selected one is marked.
local where=CHMStrings.TXT_KEY_CHM_UI_TILES_FROM:gsub("{1_Count}","4"):gsub("{2_City}","York")
assert(groups.CHMTargetCard.items[2].TargetName.text:find(where,1,true) and not groups.CHMTargetCard.items[2].TargetName.text:find("(10",1,true))
assert(groups.CHMTargetCard.items[2].TargetHelp.text==CHMStrings.TXT_KEY_CHM_UI_SELECTED_ON_MAP and not groups.CHMTargetCard.items[2].TargetHelp:IsHidden())
selectedUnit=nil
local target=groups.CHMTargetCard.items[2]
assert(target.TargetRow.height==130 and target.TargetBack.height==130 and target.TargetEdge.height==130 and target.TargetHover.height==130)
measuredHeights.TargetCopy=nil
groups.CHMTargetCard.items[2].TargetRow.click()
assert(sent[1]==75 and sent[2]==27 and sent[3]==47)
-- The effect reports the unit: its tile flashes, the augment's name and action rise over it,
-- and once the action is confirmed the unit is selected and the camera moves to it.
local fx,popupTexts={},{}
Events.GameplayFX.Add(function(x,y) fx[#fx+1]={x=x,y=y} end)
Events.AddPopupTextEvent.Add(function(pos,text,delay) popupTexts[#popupTexts+1]={pos=pos,text=text,delay=delay} end)
GameEvents.ChmUnitAffected(0,75,27)
assert(#fx==1 and fx[1].x==10 and fx[1].y==11 and popupTexts[1].pos.world.x==10 and popupTexts[1].delay==0)
assert(popupTexts[1].text:find(cardName(75),1,true) and popupTexts[1].text:find(CHMActions.Label(75),1,true))
GameEvents.ChmCommandResult(0,1173,75,27,47,0,true)
assert(selectedBy[1]==unit and lookedAt[#lookedAt]==tile)
-- A unit from a grant flashes too, without selecting it. Floating texts on one tile rise in turn.
ContextPtr.update(0)
GameEvents.ChmUnitAffected(0,0,27)
GameEvents.ChmUnitAffected(0,0,27)
assert(#fx==3 and #selectedBy==1 and popupTexts[2].delay==0 and popupTexts[3].delay==0.5)
assert(not popupTexts[2].text:find(CHMActions.Label(75),1,true))
local function targets(card)
    current=card;log[1].card=card
    Controls.OwnedTab.click();groups.CHMRow.items[1].Row.click()
end
local outlines,cleared={},{}
Events.SerialEventHexHighlight.Add(function(hex,on,color,style) outlines[#outlines+1]={x=hex.x,on=on,color=color,style=style} end)
Events.ClearHexHighlightStyle.Add(function(style) cleared[#cleared+1]=style end)
targets(5)
assert(not Controls.MapMode:IsHidden() and submissions==1)
-- The banner names the augment; legal tiles near your cities are outlined once each.
assert(Controls.MapTitle.text:find(cardName(5),1,true) and Controls.MapCancelLabel.text==CHMStrings.TXT_KEY_CHM_UI_MAP_CANCEL)
assert(#outlines==1 and outlines[1].on and outlines[1].style=="TempBorder" and outlines[1].color[1]<0.5)
-- The hovered tile turns gold when it can be chosen and red when not; leaving it restores the outline.
Events.SerialEventMouseOverHex(10,11)
assert(#outlines==2 and outlines[2].on and outlines[2].color[1]==1 and outlines[2].color[2]>0.8)
local farTile={GetX=function()return 11 end,GetY=function()return 11 end,GetPlotIndex=function()return 14 end}
local getPlot,plotByIndex,canUseTile=Map.GetPlot,Map.GetPlotByIndex,Game.ChmCanUse
Map.GetPlot=function() return farTile end
Map.GetPlotByIndex=function(i) return i==14 and farTile or tile end
Game.ChmCanUse=function(c,t) return t~=14 end
Events.SerialEventMouseOverHex(11,11)
assert(#outlines==4 and outlines[3].x==10 and outlines[3].color[1]<0.5 and outlines[4].x==11 and outlines[4].color[2]<0.5)
Map.GetPlot,Map.GetPlotByIndex,Game.ChmCanUse=getPlot,plotByIndex,canUseTile
ContextPtr.input(MouseEvents.LButtonUp)
ContextPtr.input(MouseEvents.LButtonUp)
assert(submissions==2 and sent[1]==5 and sent[2]==13 and sent[3]==0)
GameEvents.ChmCommandResult(1,1173,5,13,0,0,true)
GameEvents.ChmCommandResult(0,1173,5,14,0,0,true)
assert(Controls.MapHint.text==CHMStrings.TXT_KEY_CHM_UI_SENDING)
GameEvents.ChmCommandResult(0,1173,5,13,0,0,false)
assert(Controls.MapHint.text:find(CHMStrings.TXT_KEY_CHM_UI_REJECTED,1,true))
ContextPtr.input(KeyEvents.KeyDown,Keys.VK_ESCAPE)
assert(Controls.Header.text==CHMStrings.TXT_KEY_CHM_OWNED and Controls.MapMode:IsHidden() and cleared[#cleared]=="TempBorder")
-- A pick started from a target list returns to that list when cancelled.
targets(506)
assert(#groups.CHMTargetCard.items==2)
groups.CHMTargetCard.items[1].TargetRow.click()
assert(not Controls.MapMode:IsHidden() and Controls.Shade:IsHidden())
assert(ContextPtr.input(KeyEvents.KeyDown,Keys.VK_ESCAPE) and Controls.MapMode:IsHidden() and Controls.Header.text==cardName(506))
assert(ContextPtr.input(KeyEvents.KeyDown,Keys.VK_ESCAPE) and Controls.Header.text==CHMStrings.TXT_KEY_CHM_OWNED)
-- Moving Mountains previews both steps locally. Plot zero is a valid destination.
do
    local oldMap,remaining=Map,Game.ChmGetRemaining
    local function plot(i)
        return {GetPlotIndex=function() return i end,GetX=function() return i end,GetY=zero,
            GetOwner=zero,IsMountain=function() return i==2 end}
    end
    local plots={[0]=plot(0),plot(1),plot(2)}
    local cursor,uses=2,3
    local allowed={[0]=true,[1]=true}
    Map=setmetatable({
        GetNumPlots=function() return 3 end,
        GetPlotByIndex=function(i) return plots[i] or oldMap.GetPlotByIndex(i) end,
        GetPlot=function() return plots[cursor] end,
        PlotDirection=function(x,y,d)
            if x==2 and d==0 then return plots[1] end
            if x==2 and d==5 then return plots[0] end
        end
    },{__index=oldMap})
    Game.ChmCanUse=function(c,t,o)
        if c==559 then return uses>0 and t==2 and allowed[o] end
        return canUseTile(c,t,o)
    end
    Game.ChmGetRemaining=function(id,c) if c==559 then return uses end;return remaining(id,c) end
    local function click(i)
        cursor=i
        Events.SerialEventMouseOverHex(i,0)
        assert(ContextPtr.input(MouseEvents.LButtonUp))
    end
    local before=submissions
    targets(559)
    assert(#groups.CHMTargetCard.items==1 and Controls.Subhead.text:find("3",1,true))
    groups.CHMTargetCard.items[1].TargetRow.click()
    assert(not Controls.MapMode:IsHidden() and outlines[#outlines].x==2 and outlines[#outlines].on)
    local first=Controls.MapHint.text
    click(1)
    assert(Controls.MapHint.text:find(CHMActions.InvalidTile(),1,true))
    click(2)
    local second=Controls.MapHint.text
    assert(second~=first and submissions==before and Controls.MapCancelLabel.text==CHMStrings.TXT_KEY_CHM_UI_BACK)
    local lit={}
    for i=#outlines-2,#outlines do lit[outlines[i].x]=outlines[i].color[1] end
    assert(lit[2]==1 and lit[0]<0.5 and lit[1]<0.5)
    Controls.MapCancel.click()
    assert(Controls.MapHint.text==first and Controls.MapCancelLabel.text==CHMStrings.TXT_KEY_CHM_UI_MAP_CANCEL)
    click(2)
    assert(ContextPtr.input(KeyEvents.KeyDown,Keys.VK_ESCAPE) and Controls.MapHint.text==first)
    Controls.MapCancel.click()
    assert(Controls.MapMode:IsHidden() and Controls.Header.text==cardName(559) and submissions==before)
    groups.CHMTargetCard.items[1].TargetRow.click()
    allowed[1]=nil
    click(2) -- only the sixth direction is legal
    assert(Controls.MapHint.text==second)
    click(1)
    assert(submissions==before and Controls.MapHint.text:find(second,1,true))
    allowed[0]=nil -- a unit moved onto the only remaining destination
    click(0)
    assert(submissions==before and Controls.MapCancelLabel.text==CHMStrings.TXT_KEY_CHM_UI_MAP_CANCEL)
    allowed[0]=true
    click(2)
    click(0)
    click(0)
    assert(submissions==before+1 and sent[1]==559 and sent[2]==2 and sent[3]==0)
    GameEvents.ChmCommandResult(0,1173,559,2,1,sent[4],true)
    assert(Controls.MapHint.text==CHMStrings.TXT_KEY_CHM_UI_SENDING)
    allowed[0]=nil
    GameEvents.ChmCommandResult(0,1173,559,2,0,sent[4],false)
    assert(Controls.MapHint.text:find(CHMStrings.TXT_KEY_CHM_UI_REJECTED,1,true) and not Controls.MapMode:IsHidden())
    allowed[0]=true
    click(2)
    click(0)
    uses=2
    GameEvents.ChmCommandResult(0,1173,559,2,0,sent[4],true)
    assert(Controls.MapMode:IsHidden() and submissions==before+2 and cleared[#cleared]=="TempBorder")
    targets(559)
    assert(Controls.Subhead.text:find("2",1,true))
    uses=0
    targets(559)
    assert(Controls.Header.text==CHMStrings.TXT_KEY_CHM_OWNED and groups.CHMRow.items[1].Lead.text:find("0",1,true))
    Map,Game.ChmCanUse,Game.ChmGetRemaining=oldMap,canUseTile,remaining
end
-- Unit actions can also be picked on the map. Hovering a unit row outlines its tile.
targets(10)
local mapRow=groups.CHMTargetCard.items[1]
assert(#groups.CHMTargetCard.items==2 and mapRow.TargetName.text==CHMActions.UnitMapRow())
local drawn=#outlines
groups.CHMTargetCard.items[2].TargetRow.enter()
assert(#outlines==drawn+1 and outlines[#outlines].on and outlines[#outlines].x==10 and outlines[#outlines].color[1]==1)
groups.CHMTargetCard.items[2].TargetRow.exit()
assert(#outlines==drawn+2 and not outlines[#outlines].on)
-- The pick outlines the tiles of units that can be chosen; a tile without one cannot be clicked.
mapRow.TargetRow.click()
assert(not Controls.MapMode:IsHidden() and Controls.Shade:IsHidden() and Controls.MapHint.text==CHMActions.MapHint(10))
assert(outlines[#outlines].on and outlines[#outlines].x==10 and outlines[#outlines].color[1]<0.5)
local sentBefore=submissions
Map.GetPlot=function() return farTile end
Map.GetPlotByIndex=function(i) return i==14 and farTile or tile end
Events.SerialEventMouseOverHex(11,11)
assert(outlines[#outlines].x==11 and outlines[#outlines].color[2]<0.5)
ContextPtr.input(MouseEvents.LButtonUp)
assert(submissions==sentBefore and Controls.MapHint.text:find(CHMActions.InvalidUnit(),1,true))
Map.GetPlot,Map.GetPlotByIndex=getPlot,plotByIndex
Events.SerialEventMouseOverHex(10,11)
assert(outlines[#outlines].x==10 and outlines[#outlines].color[1]==1)
ContextPtr.input(MouseEvents.LButtonUp)
assert(submissions==sentBefore+1 and sent[1]==10 and sent[2]==27 and sent[3]==0)
GameEvents.ChmUnitAffected(0,10,27)
local looks=#lookedAt
GameEvents.ChmCommandResult(0,1173,10,27,0,sent[4],true)
-- The clicked unit is selected without moving the camera, and the pick stays open while uses remain.
assert(selectedBy[#selectedBy]==unit and #lookedAt==looks and not Controls.MapMode:IsHidden())
assert(ContextPtr.input(KeyEvents.KeyDown,Keys.VK_ESCAPE) and Controls.MapMode:IsHidden() and Controls.Header.text==cardName(10))
-- Iron Curtain: after the last mark the pick returns to the list, where the shield is activated.
targets(664)
groups.CHMTargetCard.items[1].TargetRow.click()
ContextPtr.input(MouseEvents.LButtonUp)
assert(sent[1]==664 and sent[2]==27 and sent[3]==0)
Game.ChmCanUse=function(c,t,o) return c~=664 or o==1 end
GameEvents.ChmCommandResult(0,1173,664,27,0,sent[4],true)
assert(Controls.MapMode:IsHidden() and not Controls.Shade:IsHidden() and Controls.Header.text==cardName(664)
    and #groups.CHMTargetCard.items==1 and groups.CHMTargetCard.items[1].Action.text==CHMActions.Label(664,"activateShield"))
Game.ChmCanUse=canUseTile
-- Hextech Gates: clicking the unit lists only its destinations.
targets(75)
groups.CHMTargetCard.items[1].TargetRow.click()
assert(Controls.MapHint.text==CHMActions.MapHint(75))
ContextPtr.input(MouseEvents.LButtonUp)
assert(Controls.MapMode:IsHidden() and #groups.CHMTargetCard.items==1 and groups.CHMTargetCard.items[1].TargetName.text:find("York",1,true))
assert(ContextPtr.input(KeyEvents.KeyDown,Keys.VK_ESCAPE) and Controls.Header.text==CHMStrings.TXT_KEY_CHM_OWNED)
-- Iron Curtain outlines: marked units for their owner, protected units while visible.
curtainLists[0]={marked={27},shielded={}}
Events.LocalMachineUnitPositionChanged(0,27,{})
assert(outlines[#outlines].on and outlines[#outlines].x==10 and outlines[#outlines].color[1]<0.7 and outlines[#outlines].color[3]>0.7)
curtainLists[0]={marked={},shielded={27}}
Events.SerialEventUnitTeleportedToHex(10,11,0,27)
assert(outlines[#outlines].on and outlines[#outlines].color[1]>0.8)
unit.IsInvisible=function() return true end
Events.LocalMachineUnitPositionChanged(0,27,{})
assert(not outlines[#outlines].on)
unit.IsInvisible=function() return false end
curtainLists[0]=nil
Events.LocalMachineUnitPositionChanged(0,27,{})
targets(71)
assert(groups.CHMTargetCard.items[1].Compare.text:find("240"))
assert(hasText(Controls.ActionHint.text,chinese and "下回合開始時" or "start of your next turn"))
assert(hasText(CHMActions.Completed(71,"Oracle"),chinese and "已補滿奇觀生產力" or "Wonder production filled"))
groups.CHMTargetCard.items[1].TargetRow.click()
assert(sent[1]==71 and sent[2]==47 and sent[3]==1)
GameEvents.ChmCommandResult(0,1173,71,47,1,0,true)
targets(82)
assert(#groups.CHMTargetCard.items==1)
groups.CHMTargetCard.items[1].TargetRow.click()
assert(sent[1]==82 and sent[2]==-1 and sent[3]==1)
GameEvents.ChmCommandResult(0,1173,82,-1,1,0,true)
local defaultDraft=Game.ChmGetDraft
current=56
for prize,kind in ipairs({"GOLD","PROD","FOOD","CULTURE","FAITH","SCIENCE"}) do
    local hand=draft()
    hand.slots[1].prize=prize
    Game.ChmGetDraft=function() return hand end
    Controls.DraftTab.click()
    local expected=CHMStrings["TXT_KEY_CHM_G26_"..kind.."_R8"]
    assert(groups.CHMCard.items[1].Help.text:find(expected,1,true))
end
Game.ChmGetDraft=defaultDraft
Game.ChmGetPendingGrants=function() return {{type=-1,count=2},{type=1,count=1}} end
Controls.OwnedTab.click()
assert(#groups.CHMRow.items==3 and groups.CHMRow.items[2].Body.text:find(CHMStrings.TXT_KEY_CHM_UI_PENDING_INFANTRY,1,true))
assert(groups.CHMRow.items[2].Body.text:find("2") and not groups.CHMRow.items[3].Body.text:find("TXT_KEY"))
if devMode then groups.CHMRow.items[2].Row.rclick();assert(not revokeSent) end
Game.ChmGetPendingGrants=function() return {} end
log={}
for i,a in ipairs({"prize","drop","gift","accept","decline","deal","reroll"}) do
    log[i]={player=0,round=5,turn=111,tier=1,slot=1,card=({56,88,53,53,53,32,33})[i],action=a,prize=1}
end
for i,id in ipairs({11,36,90,7,53,81}) do
    log[#log+1]={player=1,round=i,tier=CHMCardCatalog[id].tier,card=id,action=i==1 and "auto" or "pick"}
end
local function removalTip(seat)
    return (CHMStrings.TXT_KEY_CHM_UI_DEV_REMOVE_HINT:gsub("{1_Player}","P"..seat))
end
local function listTip(detail,seat)
    return devMode and detail.."[NEWLINE]"..removalTip(seat) or detail
end
measuredHeights.MorePicks=76
Controls.LedgerTab.click()
assert(#groups.CHMPlayerHeader.items==2 and #groups.CHMRow.items==0)
local owner,other=unpack(groups.CHMPlayerHeader.items)
assert(owner.NoPicks.text==CHMStrings.TXT_KEY_CHM_UI_NO_PICKS and #owner.FirstPicks.children==0)
assert(other.FirstPicks.children[1].Caption.text:find(CHMStrings.TXT_KEY_CHM_S11_NAME,1,true)
    and other.FirstPicks.children[1].Hover.tip==listTip(CHMStrings.TXT_KEY_CHM_S11_DETAIL_R1,1)
    and other.FirstPicks.children[2].Hover.tip==listTip(CHMStrings.TXT_KEY_CHM_G06_DETAIL_R2,1)
    and other.FirstPicks.children[3].Caption.text:find(CHMStrings.TXT_KEY_CHM_TIER_PRISMATIC,1,true)
    and other.MorePicks.children[3].Hover.tip==listTip(CHMStrings.TXT_KEY_CHM_P21_DETAIL_R6,1) and other.PickCount.text=="6 / 8")
assert(other.HeaderRow.height==96 and other.HeaderEdge.height==96 and not other.HeaderRow.click)
if devMode then
    other.MorePicks.children[3].Hover.rclick()
    assert(revokeSent[1]==81 and revokeSent[2]==1)
    groups.CHMPlayerHeader.items[2].FirstPicks.children[1].Hover.rclick()
    assert(revokeSent[1]==81) -- still waiting on the first removal
    table.remove(log)
    GameEvents.ChmCommandResult(0,1175,81,0,1,0,true)
    assert(groups.CHMPlayerHeader.items[2].PickCount.text=="5 / 8")
    revokeSent=nil
else
    assert(not other.FirstPicks.children[1].Hover.rclick)
end
measuredHeights.MorePicks=nil
GameEvents.ChmPickRequired(0);assert(not Controls.Shade:IsHidden() and #groups.CHMCard.items==3)
ContextPtr.update(0)
ContextPtr.update(2)
current=4
local acknowledged=draft()
Game.ChmGetDraft=function() return acknowledged end
Controls.DraftTab.click()
groups.CHMCard.items[1].Choose.click()
assert(#groups.CHMCard.items==3 and not equipped)
acknowledged.locked=4
Events.SerialEventGameDataDirty()
assert(Controls.Status.text==CHMStrings.TXT_KEY_CHM_UI_SENDING)
GameEvents.ChmCommandResult(0,1171,8,1,3,0,true)
assert(Controls.Header.text==CHMStrings.TXT_KEY_CHM_S04_NAME)
local equip=groups.CHMTargetCard.items[2]
assert(equip.Action.text==CHMActions.Label(4) and equip.Compare.text:find("2 → 3"))
equip.TargetRow.click()
assert(sent[1]==4 and sent[2]==27 and not equipped)
equipped=true
Game.ChmGetUseRevision=function() return 1 end
local alert=""
Events.GameplayAlertMessage.Add(function(text) alert=text end)
GameEvents.ChmNuclearProgress(1,0,37)
assert(alert:find("P1",1,true) and alert:find("37%",1,true))
local projectAlert=alert
GameEvents.ChmNuclearProgress(1,1,37)
assert(alert~=projectAlert and alert:find("P1",1,true) and alert:find("37%",1,true))
GameEvents.ChmCommandResult(0,1173,4,27,0,0,true)
Events.SerialEventGameDataDirty()
assert(Controls.Shade:IsHidden() and alert:find("3") and not alert:find("TXT_KEY"))
Controls.Launcher.click()
assert(Controls.Header.text==CHMStrings.TXT_KEY_CHM_OWNED)
assert(ContextPtr.input(KeyEvents.KeyDown,Keys.H) and not Controls.Shade:IsHidden())
assert(ContextPtr.input(KeyEvents.KeyUp,Keys.H) and Controls.Shade:IsHidden())
current=21;acknowledged=draft()
ContextPtr.input(KeyEvents.KeyUp,Keys.H)
groups.CHMCard.items[1].Choose.click()
assert(not Controls.Shade:IsHidden())
acknowledged.locked=21
GameEvents.ChmCommandResult(0,1171,8,1,3,0,true)
assert(Controls.Shade:IsHidden() and alert:find(CHMStrings.TXT_KEY_CHM_S21_NAME,1,true))
log={{player=0,round=6,turn=110,tier=2,slot=1,card=88,action="pick",prize=0}}
local marker=-1
do
    local roster=false
    Game.ChmGetDetail=function(_,card,field)
        if card~=88 then return -1 end
        if field==0 then return marker end
        if field==1 then return 111 end
        if field==2 then return roster and 1 or 0 end
        return roster and field==4 and 27 or -1
    end
    targets(88)
    assert(Controls.MapMode:IsHidden() and #groups.CHMTargetCard.items==1)
    groups.CHMTargetCard.items[1].TargetRow.click()
    assert(sent[1]==88 and sent[2]==27 and sent[3]==0)
    roster=true
    GameEvents.ChmCommandResult(0,1173,88,27,0,sent[4],true)
    assert(#groups.CHMTargetCard.items==2)
    groups.CHMTargetCard.items[1].TargetRow.click()
end
assert(not Controls.MapMode:IsHidden() and Controls.MapHint.text==CHMActions.MapHint(88))
local beforeMark=submissions
Events.WorldMouseOver(false)
assert(not ContextPtr.input(MouseEvents.LButtonUp) and beforeMark==submissions)
Events.WorldMouseOver(true)
ContextPtr.input(MouseEvents.LButtonUp)
ContextPtr.input(MouseEvents.LButtonUp)
assert(sent[1]==88 and sent[2]==13 and sent[3]==-1 and submissions==beforeMark+1)
marker=13
GameEvents.ChmCommandResult(0,1173,88,13,-1,sent[4],true)
assert(Controls.Shade:IsHidden() and Controls.MapMode:IsHidden() and alert:find("111"))
Controls.OwnedTab.click()
assert(groups.CHMRow.items[1].Lead.text:find("111") and groups.CHMRow.items[1].Shortcut:IsHidden() and groups.CHMRow.items[1].Plate:IsHidden())
assert(Controls.Subhead.text==CHMStrings.TXT_KEY_CHM_UI_NOTHING_READY)
local getTurn=Game.GetGameTurn
Game.GetGameTurn=function()return 113 end
Controls.OwnedTab.click()
assert(groups.CHMRow.items[1].Lead.text==CHMStrings.TXT_KEY_CHM_UI_DROP_WAITING)
Game.GetGameTurn=getTurn
local founded=false
local elapsed=0
Game.GetElapsedGameTurns=function() return elapsed end
local cityQueries=0
player.GetNumCities=function() return founded and 1 or 0 end
player.GetCapitalCity=function() if founded then return city end end
player.GetCityByID=function(_,id) if founded and id==city:GetID() then return city end end
player.Cities=function()
    cityQueries=cityQueries+1
    return iterator(founded and city or nil)
end
targets(29)
assert(not Controls.MapMode:IsHidden())
Controls.MapCancel.click()
assert(Controls.MapMode:IsHidden() and not Controls.Shade:IsHidden() and Controls.Header.text==CHMStrings.TXT_KEY_CHM_OWNED)
targets(29)
ContextPtr.input(MouseEvents.LButtonUp)
assert(sent[1]==29 and sent[2]==13 and sent[3]==0)
GameEvents.ChmCommandResult(0,1173,29,13,0,sent[4],true)
do
    log={{player=0,round=1,turn=0,tier=0,slot=1,card=322,action="pick",prize=0}}
    local detail,remain=Game.ChmGetDetail,Game.ChmGetRemaining
    local ready=true
    Game.ChmGetDetail=function(id,card,field)
        if card==322 then return ready and 0 or 15 end
        return detail(id,card,field)
    end
    Game.ChmGetRemaining=function(id,card)
        if card==322 then return ready and 1 or 0 end
        return remain(id,card)
    end
    targets(322)
    assert(Controls.Shade:IsHidden() and not Controls.MapMode:IsHidden())
    local previous=submissions
    assert(ContextPtr.input(MouseEvents.LButtonUp))
    assert(sent[1]==322 and sent[2]==13 and sent[3]==0 and submissions==previous+1)
    ready=false
    GameEvents.ChmCommandResult(0,1173,322,13,0,sent[4],true)
    Controls.OwnedTab.click()
    assert(Controls.MapMode:IsHidden() and hasText(groups.CHMRow.items[1].Lead.text,"15"))
    Game.ChmGetDetail,Game.ChmGetRemaining=detail,remain
end
for _,card in ipairs({5,26,27,34,40,43,68,71,75,77,82}) do
    current=card
    acknowledged=draft()
    acknowledged.round=1;acknowledged.turn=0
    log={}
    Controls.DraftTab.click()
    if ContextPtr.update then ContextPtr.update(0);ContextPtr.update(2) end
    groups.CHMCard.items[1].Choose.click()
    acknowledged.locked=card
    log[1]={player=0,round=1,turn=0,tier=acknowledged.tier,slot=1,card=card,action="pick",prize=0}
    GameEvents.ChmCommandResult(0,1171,1,1,3,0,true)
    assert(Controls.Shade:IsHidden() and alert:find(CHMStrings.TXT_KEY_CHM_UI_FOUND_CITY_FIRST,1,true),card)
    Controls.OwnedTab.click()
    groups.CHMRow.items[1].Row.click()
    assert(Controls.Status.text==CHMStrings.TXT_KEY_CHM_UI_FOUND_CITY_FIRST and #groups.CHMTargetCard.items==0,card)
end
assert(cityQueries==0)
targets(34)
founded=true
Events.SerialEventGameDataDirty()
assert(#groups.CHMTargetCard.items==1 and groups.CHMTargetCard.items[1].TargetName.text==city:GetName())
groups.CHMTargetCard.items[1].TargetRow.click()
assert(sent[1]==34 and sent[2]==city:GetID() and sent[3]==0)
local remaining=Game.ChmGetRemaining
Game.ChmGetRemaining=function(who,c) return c==34 and 0 or remaining(who,c) end
log[2]={player=0,card=75,round=2,tier=2,action="pick"}
GameEvents.ChmCommandResult(0,1173,34,city:GetID(),0,sent[4],true)
assert(not Controls.Shade:IsHidden() and Controls.Header.text==CHMStrings.TXT_KEY_CHM_OWNED and Controls.Status.text:find(CHMActions.Label(34),1,true))
assert(groups.CHMRow.items[1].PlateLabel.text==CHMActions.Label(75) and groups.CHMRow.items[2].Plate:IsHidden())
log[2]=nil
Controls.Close.click()
local activeTurn=true
Game.ChmCanAct=function() return activeTurn end
current=21
acknowledged=draft()
acknowledged.round=1;acknowledged.turn=0;acknowledged.slots[2].rerolled=true
Events.ActivePlayerTurnStart()
local cueCount=#sounds
ContextPtr.update(0)
ContextPtr.update(2)
Controls.Close.click()
-- End Turn forces a second reading period for this hand, without replaying the cue.
do
    local left=groups.CHMCard.items[1]
    local before=draftSubmissions
    GameEvents.ChmPickRequired(1)
    assert(Controls.Shade:IsHidden())
    GameEvents.ChmPickRequired(0)
    assert(not Controls.Shade:IsHidden() and Controls.Status.text:find("2"))
    assert(left.Choose.disabled and left.Shuffle.disabled)
    ContextPtr.update(3) -- the opening frame can include the previous turn
    ContextPtr.update(1.875)
    left.Choose.click()
    left.Shuffle.click()
    assert(draftSubmissions==before and Controls.Status.text:find("1"))
    ContextPtr.update(0.125)
    assert(not left.Choose.disabled and not left.Shuffle.disabled)
    assert(#sounds==cueCount and Controls.Status.text==CHMStrings.TXT_KEY_CHM_UI_PICK_BEFORE_END)
    Controls.Close.click()
    Controls.Launcher.click()
    assert(not left.Choose.disabled and not left.Shuffle.disabled)
end
Controls.Close.click()
activeTurn=false;elapsed=1
Events.SerialEventGameDataDirty()
assert(Controls.Shade:IsHidden())
activeTurn=true
Events.ActivePlayerTurnStart()
assert(not Controls.Shade:IsHidden() and Controls.Status.text==CHMStrings.TXT_KEY_CHM_UI_CARRIED_PICK)
assert(#sounds==cueCount)
assert(groups.CHMCard.items[2].Shuffle.disabled)
Controls.Close.click()
Events.SerialEventGameDataDirty()
assert(Controls.Shade:IsHidden()) -- one automatic reminder per active turn
elapsed=10
Events.ActivePlayerTurnStart()
groups.CHMCard.items[1].Choose.click()
acknowledged=draft();acknowledged.round=2;acknowledged.turn=10
Events.SerialEventGameDataDirty() -- the second round may become visible before the first receipt
GameEvents.ChmCommandResult(0,1171,1,1,3,0,true)
-- The next hand announced its tier when it became visible; the receipt then locks in the pick.
assert(#sounds==cueCount+2 and sounds[#sounds-1]==revealSounds[CHMCardCatalog[21].tier+1] and sounds[#sounds]==pickSound)
assert(not Controls.Shade:IsHidden() and Controls.Header.text==CHMStrings.TXT_KEY_CHM_UI_PICKS)
local before=draftSubmissions
groups.CHMCard.items[1].Choose.click()
assert(draftSubmissions==before and groups.CHMCard.items[1].Choose.disabled)
ContextPtr.update(0)
ContextPtr.update(2)
groups.CHMCard.items[1].Choose.click()
acknowledged.locked=21
GameEvents.ChmCommandResult(0,1171,2,1,3,0,true)
assert(Controls.Shade:IsHidden())
-- Pool exhaustion yields a short hand. Rerolls use the original hand clock.
acknowledged=draft();acknowledged.round=3;acknowledged.slots[3]=nil;acknowledged.canReroll=false
Events.ActivePlayerTurnStart()
ContextPtr.update(0)
ContextPtr.update(2)
assert(groups.CHMCard.items[3].Root:IsHidden() and not groups.CHMCard.items[2].Root:IsHidden())
assert(not groups.CHMCard.items[2].Choose.disabled and groups.CHMCard.items[2].Shuffle.disabled)
before=draftSubmissions
groups.CHMCard.items[3].Shuffle.click()
groups.CHMCard.items[3].Choose.click()
assert(draftSubmissions==before)
assert(groups.CHMCard.items[2].Shuffle.alpha<1 and groups.CHMCard.items[2].Choose.alpha==1)
before=draftSubmissions
cueCount=#sounds
groups.CHMCard.items[2].Shuffle.click()
assert(draftSubmissions==before and #sounds==cueCount)
acknowledged.canReroll=true
Events.SerialEventGameDataDirty()
groups.CHMCard.items[2].Shuffle.click()
assert(draftSubmissions==before+1)
GameEvents.ChmCommandResult(1,1172,3,2,3,0,true)
GameEvents.ChmCommandResult(0,1172,3,2,3,0,false)
assert(#sounds==cueCount)
groups.CHMCard.items[2].Shuffle.click()
acknowledged.slots[2]={card=18,rerolled=true};acknowledged.revision=4
GameEvents.ChmCommandResult(0,1172,3,2,3,0,true)
GameEvents.ChmCommandResult(0,1172,3,2,3,0,true)
Events.SerialEventGameDataDirty()
assert(#sounds==cueCount+1 and sounds[#sounds]==rerollSound)
assert(not groups.CHMCard.items[2].Choose.disabled and groups.CHMCard.items[2].Shuffle.disabled)
acknowledged.locked=21
Controls.Close.click()
-- Two independent shortcuts and one map entrance. A map command cannot consume another card.
log={{player=0,card=75,round=2,tier=2,action="pick"},{player=0,card=88,round=3,tier=2,action="pick"},{player=0,card=21,round=4,tier=0,action="pick"}}
marker=-1
Events.SerialEventGameDataDirty()
assert(not Controls.LauncherSignal:IsHidden() and Controls.Launcher.tip:find("Ctrl+Shift+3",1,true))
assert(Controls.Launcher.tip:find("0, 15, 37, 60, 90, 127, 164, 194",1,true))
Controls.Launcher.click()
assert(Controls.Header.text==CHMStrings.TXT_KEY_CHM_OWNED and #groups.CHMRow.items==3 and not Controls.OwnedActive:IsHidden())
assert(groups.CHMRow.items[1].Shortcut.text=="Ctrl+Shift+3" and groups.CHMRow.items[2].Shortcut.text=="Ctrl+Shift+2")
local passive=groups.CHMRow.items[3]
assert(passive.Body.text:find(cardName(21),1,true) and passive.Plate:IsHidden() and passive.Shortcut:IsHidden() and passive.ReadyEdge:IsHidden())
assert(Controls.Subhead.text==CHMStrings.TXT_KEY_CHM_UI_READY_COUNT:gsub("{1_Count}","2"))
if devMode then
    passive.Row.rclick()
    assert(revokeSent[1]==21 and revokeSent[2]==0)
    GameEvents.ChmCommandResult(0,1175,21,0,0,0,false)
    assert(#groups.CHMRow.items==3 and Controls.Status.text==CHMStrings.TXT_KEY_CHM_UI_REJECTED)
    revokeSent=nil
else
    assert(not passive.Row.rclick)
end
local count=submissions
assert(ContextPtr.input(KeyEvents.KeyUp,0x33) and Controls.MapMode:IsHidden())
groups.CHMTargetCard.items[1].TargetRow.click()
assert(not Controls.MapMode:IsHidden())
assert(ContextPtr.input(KeyEvents.KeyUp,0x32) and Controls.MapMode:IsHidden() and Controls.Header.text==CHMStrings.TXT_KEY_CHM_P15_NAME)
assert(submissions==count)
assert(ContextPtr.input(KeyEvents.KeyUp,0x33))
groups.CHMTargetCard.items[1].TargetRow.click()
local canUse=Game.ChmCanUse
Game.ChmCanUse=function() return false end
alert=nil
ContextPtr.input(MouseEvents.LButtonUp)
-- A Chronoshift mark without room for every selected unit is refused with an alert to choose again.
local invalidDrop=CHMActions.InvalidDrop()
assert(Controls.MapHint.text==invalidDrop and alert==invalidDrop and submissions==count)
Game.ChmCanUse=canUse
ContextPtr.input(MouseEvents.LButtonUp)
assert(submissions==count+1 and sent[1]==88 and sent[2]==13 and sent[3]==-1)
marker=13
GameEvents.ChmCommandResult(0,1173,88,13,-1,sent[4],true)
assert(Controls.Shade:IsHidden() and not ContextPtr.input(KeyEvents.KeyUp,0x33))
log={}
Controls.Launcher.click()
assert(Controls.Header.text==CHMStrings.TXT_KEY_CHM_OWNED)
-- The distribution depends only on observable draft tiers, including unpicked hands.
do
    local oldDraft,oldTurns,oldLog=Game.ChmGetDraft,Game.ChmGetRoundTurns,log
    Game.ChmGetDraft=function() return nil end
    log={}
    Controls.OddsTab.click()
    Events.SerialEventGameDataDirty()
    local row=Controls.OddsRows.children
    assert(not Controls.OddsPanel:IsHidden() and Controls.Scroll:IsHidden() and #row==8)
    assert(row[3].Pct3.text=="72.4%" and row[3].Turn.text=="37" and row[8].Pct3.text=="65.1%")
    assert(Controls.Launcher.tip:find("36.0%",1,true))
    log={{action="deal",round=1,tier=0,player=0,card=1},
         {action="bonus",round=3,tier=2,player=0,card=63}}
    Game.ChmGetDraft=function()return {round=2,tier=1,locked=49} end
    Events.SerialEventGameDataDirty()
    assert(not row[1].Pct1:IsHidden() and row[1].Pct2:IsHidden() and row[1].Pct1.text==Controls.OddsTier1.text)
    assert(not row[2].Pct2:IsHidden() and row[2].Pct2.text==Controls.OddsTier2.text)
    assert(not row[3].Highlight:IsHidden() and row[3].Pct1.text=="0%" and row[3].Pct3.text=="100%")
    assert(row[3].Bar3.width==220 and row[3].Bar1:IsHidden() and row[4].Pct3.text=="46.0%")
    assert(Controls.Launcher.tip:find(CHMStrings.TXT_KEY_CHM_UI_ODDS_GUARANTEED,1,true))
    Controls.OddsOverall.click()
    assert(row[3].Pct3.text=="72.4%" and row[1].Pct2.text=="28.2%" and Controls.Status.text=="")
    Controls.OddsMatch.click()
    assert(row[3].Pct3.text=="100%")
    Game.ChmGetDraft=function()return nil end
    log={{action="auto",round=1,tier=2,player=1,card=63},{action="pick",round=2,tier=2,player=1,card=75}}
    Events.SerialEventGameDataDirty()
    assert(row[3].Pct3.text=="68.7%" and Controls.Launcher.tip:find("68.7%",1,true))
    log={}
    for i=1,7 do log[i]={action="pick",round=i,tier=i==3 and 2 or 0,player=1,card=i==3 and 63 or i} end
    Events.SerialEventGameDataDirty()
    assert(row[8].Pct2.text=="<0.1%" and Controls.Launcher.tip:find("<0.1%",1,true))
    log[#log+1]={action="deal",round=8,tier=1,player=0,card=49}
    Events.SerialEventGameDataDirty()
    assert(not Controls.Launcher.tip:find("%",1,true))
    Game.ChmGetRoundTurns=function()return {0,10,25,50,75,110} end
    Events.SerialEventGameDataDirty()
    assert(Controls.OddsSwitch:IsHidden() and Controls.Subhead.text==CHMStrings.TXT_KEY_CHM_UI_ODDS_UNAVAILABLE)
    Game.ChmGetDraft,Game.ChmGetRoundTurns,log=oldDraft,oldTurns,oldLog
    Controls.OwnedTab.click()
    assert(Controls.OddsPanel:IsHidden())
end
-- An ability its owner could not use for two turns or more notifies them once it can be used
-- again. An ability that refreshes every turn does not.
do
    local getTurn,remain,savedLog=Game.GetGameTurn,Game.ChmGetRemaining,log
    local now,left,before=200,{[664]=1,[532]=0},#notifications
    log={{player=0,round=5,turn=180,tier=2,slot=1,card=664,action="pick",prize=0},
         {player=0,round=6,turn=190,tier=1,slot=1,card=532,action="pick",prize=0}}
    Game.GetGameTurn=function() return now end
    Game.ChmGetRemaining=function(id,card) return left[card] or remain(id,card) end
    Events.ActivePlayerTurnStart() -- 532 is already cooling down, as after a reconnect
    left[664]=0;Events.ActivePlayerTurnEnd()
    now,left[664]=201,1;Events.ActivePlayerTurnStart() -- ready again the next turn: no notice
    assert(#notifications==before)
    left[664]=0;Events.ActivePlayerTurnEnd()
    now=215;Events.ActivePlayerTurnStart()
    assert(#notifications==before)
    now,left[664],left[532]=216,1,1;Events.ActivePlayerTurnStart()
    assert(#notifications==before+2 and hasText(notifications[before+1][1],CHMStrings.TXT_KEY_CHM_P64_NAME))
    for i=1,2 do
        local ready=notifications[before+i]
        assert(not ready[1]:find("{",1,true) and not ready[1]:find("TXT_KEY",1,true) and not ready[2]:find("TXT_KEY",1,true))
    end
    Game.GetGameTurn,Game.ChmGetRemaining,log=getTurn,remain,savedLog
end
assertSoundsDefined()
print("Civ V Lua: unified entrance, dedicated action shortcuts, Chronoshift unit selection and city transfer and automatic cards passed.")
print("Civ V Lua: card catalog, two-second draft lock, partial hands, first-city assignment and turn timer carry-over passed.")

do
    local getBuild=Game.ChmGetBuildID
    for build,tooltip in pairs({
        ["1.0.18"]="Beta 1.0.18",
        ["1.10.0"]="Beta 1.10.0",
        ["1.0.25-123456abcdef-mp-probe"]="Beta 1.0.25",
        ["0.1.0-build62-dev"]="0.1.0-build62-dev",
        ["0.1.0-b3e28a704a5b-mp-probe"]="0.1.0-b3e28a704a5b-mp-probe"
    }) do
        Game.ChmGetBuildID=function() return build end
        Controls.OwnedTab.click()
        assert(Controls.Header.tip==tooltip,Controls.Header.tip)
    end
    Game.ChmGetBuildID=getBuild
end
local function checkWonderCards()
    -- BNW Buildings rows. Keep the original filenames, even where the game spells a name differently.
    local wonders={
        {63,"GREAT_LIGHTHOUSE","WonderConceptGreatLighthouse.dds"},
        {64,"STONEHENGE","WonderConceptStonehedge.dds"},
        {65,"GREAT_LIBRARY","WonderConceptGreatLibrary.dds"},
        {66,"PYRAMID","WonderConceptPyramids.dds"},
        {67,"COLOSSUS","WonderConceptColossus.dds"},
        {68,"ORACLE","WonderConceptOracle.dds"},
        {69,"HANGING_GARDEN","WonderConceptHangingGardens.dds"},
        {70,"GREAT_WALL","WonderConceptGreatWall.dds"},
        {71,"ANGKOR_WAT","WonderConceptAngkorWat.dds"},
        {72,"HAGIA_SOPHIA","WonderConceptHagiaSophia.dds"},
        {73,"CHICHEN_ITZA","WonderConceptChichenItza.dds"},
        {74,"MACHU_PICHU","WonderConceptMachuPicchu.dds"},
        {75,"NOTRE_DAME","WonderConceptNotreDame.dds"},
        {76,"PORCELAIN_TOWER","WonderConceptPorcelainTower.dds"},
        {77,"HIMEJI_CASTLE","WonderConceptHimejiCastle.dds"},
        {78,"SISTINE_CHAPEL","WonderConceptSistineChapel.dds"},
        {79,"KREMLIN","WonderConceptKremlin.dds"},
        {80,"FORBIDDEN_PALACE","WonderConceptForbiddenPalace.dds"},
        {81,"TAJ_MAHAL","WonderConceptTajMahal.dds"},
        {82,"BIG_BEN","WonderConceptBigBen.dds"},
        {83,"LOUVRE","WonderConceptLouvre.dds"},
        {84,"BRANDENBURG_GATE","WonderConceptBrandenburg.dds"},
        {85,"STATUE_OF_LIBERTY","WonderConceptStatueLiberty.dds"},
        {86,"CRISTO_REDENTOR","WonderConceptChristoRedentor.dds"},
        {87,"EIFFEL_TOWER","WonderConceptEiffelTower.dds"},
        {88,"PENTAGON","WonderConceptPentagon.dds"},
        {90,"SYDNEY_OPERA_HOUSE","WonderConceptSydneyOperaHouse.dds"},
        {93,"STATUE_ZEUS","WonderConceptTempleZues.dds"},
        {94,"TEMPLE_ARTEMIS","WonderTempleArtemis.dds"},
        {95,"MAUSOLEUM_HALICARNASSUS","WonderMosuleumHalicarnassus.dds"},
        {128,"ALHAMBRA","WonderConceptAlahambra.dds"},
        {129,"CN_TOWER","WonderConceptCNTower.dds"},
        {130,"HUBBLE","WonderConceptHubble.dds"},
        {131,"LEANING_TOWER","WonderConceptLeaningTower.dds"},
        {132,"MOSQUE_OF_DJENNE","WonderConceptDjennie.dds"},
        {133,"NEUSCHWANSTEIN","WonderConceptNeuschwanstein.dds"},
        {134,"PETRA","WonderConceptPetra.dds"},
        {135,"TERRACOTTA_ARMY","WonderConceptTerracottaArmy.dds"},
        {136,"GREAT_FIREWALL","WonderConceptGreatFirewall.dds"},
        {154,"UFFIZI","WonderConceptUffizi.dds"},
        {155,"GLOBE_THEATER","WonderConceptGlobe.dds"},
        {156,"BROADWAY","WonderConceptBroadway.dds"},
        {157,"RED_FORT","WonderConceptRedFort.dds"},
        {158,"PRORA_RESORT","WonderConceptProra.dds"},
        {159,"BOROBUDUR","WonderConceptBorobudur.dds"},
        {160,"PARTHENON","WonderConceptParthenon.dds"},
        {161,"INTERNATIONAL_SPACE_STATION","WonderConceptSpaceStation.dds"},
    }
    assert(#wonders==47)
    local original=GameInfo.Buildings
    GameInfo.Buildings={}
    for _,entry in ipairs(wonders) do
        local id,key,image=unpack(entry)
        local row={ID=id,Type="BUILDING_"..key,Description="TXT_KEY_BUILDING_"..key,
            Quote="[NEWLINE][TAB]"..key.."[NEWLINE]",WonderSplashImage=image}
        if key~="STONEHENGE" and key~="NOTRE_DAME" then row.Help="Help "..key end
        GameInfo.Buildings[id],GameInfo.Buildings[row.Type]=row,row
    end
    function GetHelpTextForBuilding(id) return "Generated help "..id end
    assert(panelXml:match('<Box ID="WonderTracker".-<Label ID="WonderTitle"'))
    assert(panelXml:match('<Box ID="WonderCaption".-<Label ID="WonderName"'))
    assert(panelXml:match('<Box ID="WonderCurtain".-<Image ID="WonderArt".-<Button ID="WonderSkip"'))
    for _,id in ipairs({"WonderMotion","WonderWorks","WonderLight","WonderProgress"}) do
        assert(not panelXml:find('ID="'..id..'"',1,true))
    end
    local trackerTitle=Controls.WonderTitle.text
    local image=Controls.WonderArt
    function image:SetTextureAndResize(path)
        assert(not self.texture,"wonder art reloaded before dismissal")
        self.texture=path
        self:SetSizeVal(1024,576)
    end
    function image:UnloadTexture() self.texture=nil end
    local function pauseTimer() error("Wonder cards must leave the multiplayer timer running") end
    UI.incTurnTimerSemaphore,UI.decTurnTimerSemaphore=pauseTimer,pauseTimer
    local kind=ButtonPopupTypes.BUTTONPOPUP_WONDER_COMPLETED_ACTIVE_PLAYER
    local shown,closed,skipped={},0,0
    Events.SerialEventGameMessagePopupShown.Add(function(info)
        assert(info.Type==kind and #shown==closed)
        shown[#shown+1]=info
    end)
    Events.SerialEventGameMessagePopupProcessed.CallImmediate=function(typeID,result)
        assert(typeID==kind and result==0)
        if #shown==closed then skipped=skipped+1;return end
        assert(#shown==closed+1)
        closed=closed+1
    end
    local function complete(id)
        local info={Type=kind,Data1=id}
        Events.SerialEventGameMessagePopup(info)
        return info
    end
    local function checkShown(id)
        local row=GameInfo.Buildings[id]
        assert(#shown==closed+1 and shown[#shown].Data1==id)
        assert(not Controls.WonderCurtain:IsHidden() and image.texture==row.WonderSplashImage)
        assert(not Controls.WonderCaption:IsHidden() and (Controls.WonderCaption.alpha or 1)==1)
        assert(image.width==960 and image.height==540 and Controls.WonderTitle.text==trackerTitle)
        assert(Controls.WonderKicker.text==CHMStrings.TXT_KEY_CHM_UI_WONDER_COMPLETE)
        assert(Controls.WonderName.text==Locale.ConvertTextKey(row.Description))
        assert(Controls.WonderSkipLabel.text==Locale.ConvertTextKey("TXT_KEY_CLOSE"))
        assert(Controls.WonderCaption.tip==(row.Help and Locale.ConvertTextKey(row.Help) or GetHelpTextForBuilding(id)))
    end
    -- Defer until the panel releases focus. Natural wonder rewards belong to another popup.
    local visible=not Controls.Shade:IsHidden()
    Controls.Shade:SetHide(false)
    Events.SerialEventGameMessagePopup({Type=ButtonPopupTypes.BUTTONPOPUP_NATURAL_WONDER_REWARD,Data1=66})
    local queued={}
    for i,wonder in ipairs(wonders) do queued[i]=complete(wonder[1]) end
    ContextPtr.update(1)
    assert(#shown==0)
    Controls.Shade:SetHide(true)
    for i,wonder in ipairs(wonders) do
        ContextPtr.update(0)
        checkShown(wonder[1])
        assert(shown[i]==queued[i] and Controls.WonderQuote.text==wonder[2])
        -- Both dismissals work on the first frame. A long wait never advances the queue.
        if i>2 then ContextPtr.update(120);checkShown(wonder[1]) end
        if i==1 then assert(ContextPtr.input(KeyEvents.KeyDown,Keys.VK_ESCAPE))
        else Controls.WonderSkip.click() end
        assert(closed==i and Controls.WonderCurtain:IsHidden() and not image.texture)
        assert(not CHMWonder.Skip())
    end
    -- A new draft interrupts the current card. Only the next card waits behind it.
    complete(66)
    complete(80)
    ContextPtr.update(0)
    checkShown(66)
    local previousDraft=Game.ChmGetDraft
    local hand=draft()
    hand.round=4
    Game.ChmGetDraft=function() return hand end
    Events.ActivePlayerTurnStart()
    ContextPtr.update(0)
    assert(not Controls.Shade:IsHidden() and Controls.WonderCurtain:IsHidden() and closed==#wonders+1)
    Game.ChmGetDraft=previousDraft
    Controls.Close.click()
    ContextPtr.update(0)
    checkShown(80)
    complete(70)
    Events.GameplaySetActivePlayer()
    ContextPtr.update(1)
    assert(not image.texture and closed==#wonders+2 and #shown==closed,"discard previous player's queue")
    assert(skipped==0)
    -- Neither a solo war nor multiplayer peace (including city-state wars)
    -- defers a hand or a wonder. Only count major opponents of our own team.
    local oldMP,oldTeams,oldCity=Game.IsGameMultiPlayer,Teams,UI.IsCityScreenUp
    local multiplayer,majorWars,cityOpen=false,1,false
    Game.IsGameMultiPlayer=function() return multiplayer end
    UI.IsCityScreenUp=function() return cityOpen end
    Teams={[0]={GetAtWarCount=function(_,ignoreMinor)
        assert(ignoreMinor==true)
        return majorWars
    end}}
    assert(panelXml:match('<Stack ID="WarToasts" Anchor="R,B".-<Button ID="DraftToast".-<Button ID="WonderToast"'))
    Game.ChmGetDraft=function() return hand end
    for round=5,6 do
        multiplayer,majorWars=round==6,round==5 and 1 or 0
        hand.round=round
        Events.ActivePlayerTurnStart()
        assert(not Controls.Shade:IsHidden())
        Controls.Close.click()
        complete(66)
        ContextPtr.update(0)
        checkShown(66)
        Controls.WonderSkip.click()
    end
    local cueCount=#sounds
    majorWars,hand.round=1,7
    complete(66)
    complete(80)
    Events.ActivePlayerTurnStart()
    Events.SerialEventGameDataDirty()
    ContextPtr.update(0)
    assert(Controls.Shade:IsHidden() and not Controls.DraftToast:IsHidden())
    assert(Controls.WonderCurtain:IsHidden() and not Controls.WonderToast:IsHidden())
    assert(Controls.WonderToastName.text==Locale.ConvertTextKey(GameInfo.Buildings[66].Description))
    assert(Controls.WonderToast.tip==CHMStrings.TXT_KEY_CHM_UI_WONDER_TOAST_HINT)
    assert(Controls.DraftToast.tip==CHMStrings.TXT_KEY_CHM_UI_PICK_BEFORE_END)
    assert(Controls.DraftToastRound.text:find("7",1,true))
    assert(not image.texture and #shown==closed and #sounds==cueCount)
    cityOpen=true
    ContextPtr.update(30)
    assert(Controls.DraftToast:IsHidden() and Controls.WonderToast:IsHidden())
    cityOpen=false
    ContextPtr.update(0)
    Controls.WonderToast.enter()
    ContextPtr.update(30)
    Controls.WonderToast.exit()
    Controls.WonderToast.click()
    ContextPtr.update(0)
    checkShown(66)
    assert(Controls.DraftToast:IsHidden())
    Controls.WonderSkip.click()
    ContextPtr.update(0)
    assert(not Controls.WonderToast:IsHidden() and not Controls.DraftToast:IsHidden())
    Controls.DraftToast.click()
    ContextPtr.update(0)
    assert(not Controls.Shade:IsHidden() and Controls.WonderToast:IsHidden())
    assert(groups.CHMCard.items[1].Choose.disabled and #sounds==cueCount+1)
    ContextPtr.update(30)
    Controls.Close.click()
    ContextPtr.update(0)
    assert(not Controls.DraftToast:IsHidden() and not Controls.WonderToast:IsHidden())
    Controls.WonderToast.rclick()
    ContextPtr.update(0)
    assert(Controls.WonderToast:IsHidden() and skipped==1 and not image.texture)
    complete(70)
    ContextPtr.update(0)
    ContextPtr.update(13)
    assert(skipped==2 and Controls.WonderToast:IsHidden() and #shown==closed)
    assert(not Controls.DraftToast:IsHidden(),"waiting for a pick is not timed like a wonder")
    GameEvents.ChmPickRequired(0)
    assert(not Controls.Shade:IsHidden() and Controls.Status.text:find("2"))
    assert(groups.CHMCard.items[1].Choose.disabled and groups.CHMCard.items[1].Shuffle.disabled)
    ContextPtr.update(0)
    ContextPtr.update(2)
    assert(Controls.Status.text==CHMStrings.TXT_KEY_CHM_UI_PICK_BEFORE_END)
    assert(#sounds==cueCount+1 and not groups.CHMCard.items[1].Choose.disabled)
    Controls.Close.click()
    Events.ActivePlayerTurnEnd()
    ContextPtr.update(0)
    assert(Controls.DraftToast:IsHidden())
    local oldElapsed=elapsed
    elapsed=elapsed+1
    Events.ActivePlayerTurnStart()
    ContextPtr.update(0)
    assert(Controls.Shade:IsHidden() and not Controls.DraftToast:IsHidden())
    Controls.DraftToast.click()
    groups.CHMCard.items[1].Choose.click()
    hand.round=8
    Events.SerialEventGameDataDirty()
    GameEvents.ChmCommandResult(0,1171,7,1,3,0,true)
    ContextPtr.update(0)
    assert(Controls.Shade:IsHidden() and not Controls.DraftToast:IsHidden())
    assert(Controls.DraftToastRound.text:find("8",1,true))
    hand.locked=hand.slots[1].card
    Events.SerialEventGameDataDirty()
    ContextPtr.update(0)
    assert(Controls.DraftToast:IsHidden())
    complete(66)
    complete(80)
    ContextPtr.update(0)
    Events.GameplaySetActivePlayer()
    ContextPtr.update(0)
    assert(skipped==3 and Controls.WonderToast:IsHidden() and not image.texture)
    Game.IsGameMultiPlayer,Teams,UI.IsCityScreenUp=oldMP,oldTeams,oldCity
    Game.ChmGetDraft,elapsed=previousDraft,oldElapsed
    print("Civ V Lua: major-war multiplayer toasts, queued wonders, picks and turn blocking passed.")
    -- Developer previews cycle once per key press. The normal build ignores the shortcut.
    for _,id in ipairs({66,80,70,66}) do
        assert(ContextPtr.input(KeyEvents.KeyUp,0x57)==devMode)
        ContextPtr.update(0)
        if devMode then
            checkShown(id)
            Controls.WonderSkip.click()
        end
        assert(#shown==closed)
    end
    Controls.Shade:SetHide(not visible)
    GameInfo.Buildings=original
    GetHelpTextForBuilding=nil
    UI.incTurnTimerSemaphore,UI.decTurnTimerSemaphore=nil,nil
    print("Civ V Lua: 47 static wonder splashes, stock popup events, dismissal, draft and player changes, and developer previews passed.")
end
checkWonderCards()
local function shutdownDraft()
    ContextPtr.shutdown()
    for _,view in ipairs(groups.CHMCard.items) do
        assert(not view.Shuffle.click and not view.Choose.click)
    end
end
if not devMode then
    shutdownDraft()
    assert(Controls.DevTab:IsHidden() and not ContextPtr.input(KeyEvents.KeyUp,0x44))
    return
end
assert(not Controls.DevTab:IsHidden() and Controls.DevTab.click)
-- No card awaits playtesting now. Mark two so the catalog still covers the note.
for _,c in pairs(CHMCardCatalog) do if c.code=="S21" or c.code=="P45" then c.playtest=true end end
Controls.DevTab.click()
assert(not Controls.DevToolbar:IsHidden() and #groups.CHMDevCard.items==6)
-- The toolbar and rows sit below the introduction, also when it takes two lines.
assert(Controls.DevToolbar.offsetY==69 and Controls.Scroll.offsetY==171)
measuredHeights.Subhead=44
Controls.DevTab.click();Controls.DevTab.click()
assert(Controls.DevToolbar.offsetY==86 and Controls.Scroll.offsetY==188 and Controls.Scroll.height==298)
measuredHeights.Subhead=nil
Controls.DevTab.click();Controls.DevTab.click()
assert(Controls.DevToolbar.offsetY==69)
-- Auto shows the turn it follows, so only its button is wider.
assert(byParent[Controls.DevStages].items[1].Filter.width==92 and not byParent[Controls.DevStages].items[2].Filter.width)
assert(Controls.DevSeatName.tip==Controls.DevSeatName.text)
local seen={}
local pages=math.ceil(#CHMAvailableCards/6)
for page=1,pages do
    for _,row in ipairs(groups.CHMDevCard.items) do
        local code=row.Code.text:match("]([SGP]%d+)")
        assert(code and not seen[code] and row.Name.text==CHMStrings["TXT_KEY_CHM_"..code.."_NAME"])
        assert(row.Effect.text~="" and not row.Effect.text:find("TXT_KEY",1,true))
        local hasNote=row.Effect.text:find(playtestNote,1,true)~=nil
        assert(hasNote==(row.Row.tip:find(playtestNote,1,true)~=nil))
        if code=="S21" or code=="P45" then assert(hasNote) end
        seen[code]=true
    end
    if page<pages then Controls.DevNext.click() end
end
assert(Controls.DevNext.disabled)
for _,id in ipairs(CHMAvailableCards) do assert(seen[CHMCardCatalog[id].code]) end
assert(seen.G31 and not seen.S11)
-- Typing leaves the cursor after the last character.
local function typeText(value,committed)
    local box=Controls.DevSearch
    box.text,box.cursor=value,#value
    box.click(value,box,committed or false)
end
local function search(value)
    Controls.DevSearch.focus=true
    typeText(value)
    ContextPtr.update(0.5) -- the pointer moves to a result before clicking it
end
local function firstDevCard() return groups.CHMDevCard.items[1] end
byParent[Controls.DevTiers].items[4].Filter.click()
-- P155 keeps ID 57 and sorts before P01 by permanent ID.
assert(firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_P155_NAME)
search("P56")
assert(firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_P56_NAME)
search("S21")
assert(#groups.CHMDevCard.items==0 and Controls.Status.text==CHMStrings.TXT_KEY_CHM_UI_DEV_NONE)
byParent[Controls.DevTiers].items[1].Filter.click()
assert(firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_S21_NAME)
search(CHMCardCatalog[88].altName)
assert(#groups.CHMDevCard.items==1 and firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_P28_NAME)
search("  p28 ")
-- A toolbar click can discard the uncommitted edit without a callback. Keep the
-- verbatim text (including spaces), even across a filter with no matches.
do
    local box=Controls.DevSearch
    local tiers=byParent[Controls.DevTiers].items
    box.focus,box.text=false,""
    tiers[2].Filter.click()
    ContextPtr.update(0.01)
    assert(box.text=="  p28 " and #groups.CHMDevCard.items==0)
    -- The empty edit can also arrive after the click, while focus still looks active.
    box.focus=true
    tiers[4].Filter.click()
    typeText("",true)
    ContextPtr.update(0.01)
    box.focus=false
    assert(box.text=="  p28 " and #groups.CHMDevCard.items==1 and firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_P28_NAME)
    tiers[1].Filter.click()
    box.text="" -- no callback, after the redraw
    ContextPtr.update(0.01)
    assert(box.text=="  p28 " and #groups.CHMDevCard.items==1)
    -- A new edit wins over the queued check, with its insertion point intact.
    tiers[1].Filter.click()
    box.focus=true
    typeText("P28",true)
    ContextPtr.update(0.01)
    assert(box.text=="P28" and box.cursor==3)
end
-- Moving between stages changes the preview and only the signed-in player can submit.
byParent[Controls.DevStages].items[9].Filter.click()
assert(firstDevCard().Effect.text==CHMStrings.TXT_KEY_CHM_P28_HELP_R8)
Controls.DevClear.click()
ContextPtr.update(0.01)
assert(Controls.DevSearch.text=="" and Controls.DevSearch.cursor==0)
-- Match localized effect text, even when another language or power is displayed.
search("COMPASS platform")
assert(firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_P143_NAME)
search("羅盤 平台")
assert(firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_P143_NAME)
search("S04 starting") -- only the detailed tooltip mentions "starting this turn"
assert(firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_S04_NAME)
search("p24 +20% Chariots")
assert(firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_P24_NAME)
search("p24 +20% Keshiks")
assert(firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_P24_NAME)
byParent[Controls.DevStages].items[6].Filter.click()
search(mode=="ZH_HANT_HK" and "p24 夥友騎兵" or "p24 Companion Cavalry")
assert(firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_P24_NAME)
byParent[Controls.DevStages].items[9].Filter.click()
assert(#groups.CHMDevCard.items==0)
search("spend to build")
assert(firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_P26_NAME)
search("g4 "..CHMStrings.TXT_KEY_CHM_G04_NAME)
assert(firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_G04_NAME)
search("s21")
Controls.DevRoundOnly.click() -- S21 is outside the R8 pool.
assert(#groups.CHMDevCard.items==0)
search("p28")
do
    local actions=byParent[Controls.DevActivation].items
    typeText("") -- focus changes as the filter is clicked
    actions[2].Filter.click()
    Controls.DevSearch.focus=false
    ContextPtr.update(0.01)
    assert(Controls.DevSearch.text=="p28" and #groups.CHMDevCard.items==0)
    actions[1].Filter.click()
    assert(#groups.CHMDevCard.items==1)
    Controls.DevCategory.click()
    assert(not Controls.DevCategories:IsHidden() and Controls.Scroll:IsHidden())
    local family=CHMCardCatalog[88].family
    local categories=byParent[Controls.DevCategories].items
    assert(#categories==16 and categories[family+1].Count.text=="1" and categories[1].Count.text=="0")
    categories[1].Pick.click()
    assert(Controls.DevCategories:IsHidden() and #groups.CHMDevCard.items==0)
    Controls.DevCategory.rclick()
    assert(#groups.CHMDevCard.items==1)
    Controls.DevCategory.click()
    categories[family+1].Pick.click()
    assert(Controls.DevCategoryName.text==CHMStrings["TXT_KEY_CHM_UI_F"..family] and Controls.DevSearch.text=="p28")
    Controls.DevClear.click()
    assert(Controls.DevSearch.text=="" and not actions[1].Selected:IsHidden() and not Controls.DevRoundOn:IsHidden())
    byParent[Controls.DevTiers].items[4].Filter.click()
    Controls.DevCategory.click()
    Controls.DevReset.click()
    assert(Controls.DevCategories:IsHidden() and not Controls.Scroll:IsHidden())
    assert(Controls.Header.text:find(tostring(#CHMAvailableCards),1,true) and Controls.DevPrev.disabled)
    assert(not byParent[Controls.DevStages].items[9].Selected:IsHidden())
end
-- Typing away the last character clears the search.
search("g")
search("")
assert(Controls.DevSearch.text=="" and #groups.CHMDevCard.items==6)
-- An input method can commit a word with Enter: the word is the new search, and the box keeps it.
search("g")
typeText("g4",true)
assert(Controls.DevSearch.text=="g4" and firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_G04_NAME)
search("g4")
assert(firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_G04_NAME)
-- Clicking a result takes focus from the box, which may report itself empty: the search and
-- the rows under the click stay, whether the call says so or the box simply lost focus.
Controls.DevSearch.focus=false
for _,committed in ipairs({true,false}) do
    Controls.DevSearch.text=""
    Controls.DevSearch.click("",Controls.DevSearch,committed)
    ContextPtr.update(0.01)
    assert(Controls.DevSearch.text=="g4" and firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_G04_NAME)
end
-- A transient empty callback can arrive just before a row takes focus.
Controls.DevSearch.focus=true
typeText("")
Controls.DevSearch.focus=false
ContextPtr.update(0.01)
assert(Controls.DevSearch.text=="g4" and firstDevCard().Name.text==CHMStrings.TXT_KEY_CHM_G04_NAME)
-- Select-all + delete, an empty IME commit and Escape all clear the query.
search("g4")
search("")
assert(Controls.DevSearch.text=="" and #groups.CHMDevCard.items==6)
search("燈塔")
typeText("",true)
ContextPtr.update(0.01)
assert(Controls.DevSearch.text=="" and #groups.CHMDevCard.items==6)
search("P143")
assert(ContextPtr.input(KeyEvents.KeyDown,Keys.VK_ESCAPE))
assert(Controls.DevSearch.text=="" and #groups.CHMDevCard.items==6 and not Controls.DevToolbar:IsHidden())
search("g4")
typeText("") -- The clear button also cancels a pending focus check.
Controls.DevSearch.focus=false
-- Rows that changed moments before a click may not be what was pressed: that click grants nothing.
Controls.DevClear.click()
firstDevCard().Row.click()
assert(not grantSent and Controls.Status.text==CHMStrings.TXT_KEY_CHM_UI_DEV_LIST_CHANGED)
search("g4")
local afterGrant=#grantsByPlayer[0]+1
cueCount=#sounds
firstDevCard().Row.click()
assert(grantSent[1]==34 and grantSent[2]==8 and grantSent[3]==0 and firstDevCard().Row.disabled)
GameEvents.ChmCommandResult(1,1174,34,8,0,0,true)
assert(firstDevCard().Row.disabled and not Controls.DevToolbar:IsHidden())
GameEvents.ChmCommandResult(0,1174,34,8,0,0,false)
assert(#sounds==cueCount)
assert(not firstDevCard().Row.disabled and Controls.Status.text==CHMStrings.TXT_KEY_CHM_UI_REJECTED)
firstDevCard().Row.click()
grantsByPlayer[0][afterGrant]={player=0,card=34,round=8,tier=1}
GameEvents.ChmCommandResult(0,1174,34,8,0,0,true)
assert(#sounds==cueCount+1 and sounds[#sounds]==revealSounds[CHMCardCatalog[34].tier+1])
assert(not Controls.DevToolbar:IsHidden() and Controls.Status.text:find(CHMStrings.TXT_KEY_CHM_G04_NAME,1,true))
assert(firstDevCard().Grant.text==CHMStrings.TXT_KEY_CHM_UI_DEV_HELD)
-- These Standard-speed dates come from the same calendar as the actual deal.
byParent[Controls.DevStages].items[1].Filter.click()
search("p29")
assert(byParent[Controls.DevStages].items[9].Caption.text=="T194")
for _,pair in ipairs({{0,1},{10,1},{15,2},{36,2},{37,3},{60,4},{89,4},{90,5},{127,6},{164,7},{194,8}}) do
    elapsed=pair[1];Events.SerialEventGameDataDirty()
    firstDevCard().Row.click()
    assert(grantSent[1]==89 and grantSent[2]==pair[2])
    GameEvents.ChmCommandResult(0,1174,89,pair[2],0,0,false)
end
local currentCalendar=Game.ChmGetRoundTurns
Game.ChmGetRoundTurns=function()return {0,10,25,50,75,110},{1,1,5,5,8,8} end
elapsed=50;Events.SerialEventGameDataDirty()
assert(byParent[Controls.DevStages].items[1].Caption.text:find("T50",1,true))
assert(byParent[Controls.DevStages].items[9].Caption.text=="R8")
firstDevCard().Row.click()
assert(grantSent[2]==5 and Controls.Launcher.tip:find("0, 10, 25, 50, 75, 110",1,true))
GameEvents.ChmCommandResult(0,1174,89,5,0,0,false)
Game.ChmGetRoundTurns=currentCalendar
-- Test grants can be used from the catalog. Their seats and power levels never claim real shortcuts.
Game.ChmGetDetail=function(_,card,field)
    if card==88 and field==2 then return 1 end
    if card==88 and field==4 then return 27 end
    return -1
end
grantsByPlayer[0][2]={player=0,card=88,round=1,tier=2}
grantsByPlayer[1][1]={player=1,card=11,round=3,tier=0}
search("p28")
do
    local owners=byParent[Controls.DevOwnership].items
    owners[1].Filter.click()
    assert(#groups.CHMDevCard.items==1)
    Controls.DevSeatNext.click()
    assert(#groups.CHMDevCard.items==0)
    owners[2].Filter.click()
    assert(#groups.CHMDevCard.items==1)
    Controls.DevSeatPrev.click()
    assert(#groups.CHMDevCard.items==0)
    owners[2].Filter.click() -- repeated click removes the restriction
    ContextPtr.update(0.5)
end
assert(firstDevCard().Grant.text==CHMStrings.TXT_KEY_CHM_UI_DEV_ACTION)
firstDevCard().Row.click()
assert(Controls.MapMode:IsHidden())
groups.CHMTargetCard.items[1].TargetRow.click()
assert(not Controls.MapMode:IsHidden())
assert(ContextPtr.input(KeyEvents.KeyDown,Keys.VK_ESCAPE) and Controls.Header.text==CHMStrings.TXT_KEY_CHM_OWNED)
assert(#groups.CHMRow.items==2 and groups.CHMRow.items[1].Shortcut:IsHidden())
log={{player=0,card=88,round=2,tier=2,action="pick"}}
Controls.OwnedTab.click()
assert(#groups.CHMRow.items==2)
local function ownedAirdrop()
    for _,v in ipairs(groups.CHMRow.items) do if v.Body.text:find(CHMStrings.TXT_KEY_CHM_P28_NAME,1,true) then return v end end
end
assert(ownedAirdrop().Shortcut.text=="Ctrl+Shift+2" and ownedAirdrop().Row.tip==listTip(CHMStrings.TXT_KEY_CHM_P28_DETAIL_R1,0))
Controls.LedgerTab.click()
local headers=groups.CHMPlayerHeader.items
assert(headers[1].MoreGrants.children[1].Hover.tip==listTip(CHMStrings.TXT_KEY_CHM_P28_DETAIL_R1,0))
assert(headers[2].FirstGrants.children[1].Caption.text:find(CHMStrings.TXT_KEY_CHM_S11_NAME,1,true)
    and headers[2].FirstGrants.children[1].Hover.tip==listTip(CHMStrings.TXT_KEY_CHM_S11_DETAIL_R3,1))
headers[2].FirstGrants.children[1].Hover.rclick()
assert(revokeSent[1]==11 and revokeSent[2]==1) -- catalog still targets P0
GameEvents.ChmCommandResult(0,1175,11,0,1,0,false)
revokeSent=nil
assert(ContextPtr.input(KeyEvents.KeyUp,0x44) and not Controls.DevToolbar:IsHidden())
-- Testers change any living seat at any time: after ending the turn, and on AI seats.
local function devText(key,...)
    local args={...}
    return (CHMStrings["TXT_KEY_CHM_UI_"..key]:gsub("{(%d+)_[^}]+}",function(n) return tostring(args[tonumber(n)]) end))
end
local canAct=Game.ChmCanAct
Game.ChmCanAct=function() return false end
Events.SerialEventGameDataDirty()
assert(not Controls.DevSeat:IsHidden() and Controls.DevSeatName.text==devText("DEV_SEAT_SELF","P0"))
assert(firstDevCard().Grant.text==CHMStrings.TXT_KEY_CHM_UI_DEV_HELD) -- P28 waits for this seat's turn
assert(firstDevCard().Row.tip:find(removalTip(0),1,true))
local s21
for id,c in pairs(CHMCardCatalog) do if c.code=="S21" then s21=id end end
local s21Name=CHMStrings.TXT_KEY_CHM_S21_NAME
search("s21")
assert(firstDevCard().Grant.text==CHMStrings.TXT_KEY_CHM_UI_DEV_GRANT and not firstDevCard().Row.disabled)
assert(not firstDevCard().Row.tip:find(removalTip(0),1,true))
firstDevCard().Row.rclick() -- nothing to remove yet
assert(not revokeSent)
firstDevCard().Row.click()
assert(grantSent[1]==s21 and grantSent[3]==0 and firstDevCard().Row.disabled)
GameEvents.ChmCommandResult(0,1174,s21,grantSent[2],0,0,false)
Controls.DevSeatNext.click()
assert(Controls.DevSeatName.text=="P1" and firstDevCard().Grant.text==CHMStrings.TXT_KEY_CHM_UI_DEV_GRANT)
firstDevCard().Row.click()
assert(grantSent[1]==s21 and grantSent[3]==1)
local power=grantSent[2]
grantsByPlayer[1][2]={player=1,card=s21,round=power,tier=0}
GameEvents.ChmCommandResult(0,1174,s21,power,1,0,true)
assert(Controls.Status.text:find(s21Name,1,true) and Controls.Status.text:find("P1",1,true)) -- names the receiving seat
assert(firstDevCard().Grant.text==CHMStrings.TXT_KEY_CHM_UI_DEV_HELD)
firstDevCard().Row.click() -- another seat's augment is never spent here
assert(not revokeSent and Controls.MapMode:IsHidden() and not firstDevCard().Row.disabled)
firstDevCard().Row.rclick()
assert(revokeSent[1]==s21 and revokeSent[2]==1 and firstDevCard().Row.disabled)
GameEvents.ChmCommandResult(0,1175,s21,0,0,0,true) -- a receipt for seat 0 does not match
assert(firstDevCard().Row.disabled)
grantsByPlayer[1][2]=nil
GameEvents.ChmCommandResult(0,1175,s21,0,1,0,true)
assert(Controls.Status.text==devText("DEV_REMOVED",s21Name,"P1"))
assert(firstDevCard().Grant.text==CHMStrings.TXT_KEY_CHM_UI_DEV_GRANT)
Players[1]=setmetatable({IsHuman=function()return false end},{__index=player})
Events.SerialEventGameDataDirty()
assert(Controls.DevSeatName.text==devText("DEV_SEAT_AI","P1"))
Players[1]=player
Controls.DevSeatNext.click() -- wraps back to the signed-in seat
assert(Controls.DevSeatName.text==devText("DEV_SEAT_SELF","P0"))
Controls.DevSeatPrev.click()
assert(Controls.DevSeatName.text=="P1")
Controls.DevSeatPrev.click()
Game.ChmCanAct=canAct
Controls.LedgerTab.click()
assert(Controls.DevSeat:IsHidden())
assert(ContextPtr.input(KeyEvents.KeyUp,0x44) and not Controls.DevToolbar:IsHidden())
assert(ContextPtr.input(KeyEvents.KeyUp,0x44) and Controls.Shade:IsHidden())
-- The administrator of a match has this panel in the copy that watches, and no civilization.
do
    local active,sent=Game.GetActivePlayer,#notifications
    GameDefines.MAX_MAJOR_CIVS=3
    Players[2]=setmetatable({IsAlive=function() return false end},{__index=player})
    Game.GetActivePlayer=function() return 2 end
    Game.ChmCanAct=function() return false end
    assert(ContextPtr.input(KeyEvents.KeyUp,0x44) and not Controls.DevToolbar:IsHidden())
    search("s21")
    assert(Controls.DevSeatName.text=="P0" and not firstDevCard().Row.disabled)
    Controls.DevSeatPrev.click()
    assert(Controls.DevSeatName.text=="P1")
    firstDevCard().Row.click()
    assert(grantSent[1]==s21 and grantSent[3]==1 and Controls.Status.text==CHMStrings.TXT_KEY_CHM_UI_SENDING)
    assert(not firstDevCard().Row.disabled,"A lost answer must not lock the panel")
    LuaEvents.CHMAugmentRefused()
    assert(Controls.Status.text==CHMStrings.TXT_KEY_CHM_UI_REJECTED)
    grantsByPlayer[1][2]={player=1,card=s21,round=6,tier=0}
    GameEvents.ChmTestChange(2,1,s21,6,false)
    assert(hasText(Controls.Status.text,s21Name) and hasText(Controls.Status.text,"P1") and not Controls.Status.text:find("{",1,true))
    firstDevCard().Row.rclick()
    assert(revokeSent[1]==s21 and revokeSent[2]==1)
    grantsByPlayer[1][2]=nil
    GameEvents.ChmTestChange(2,1,s21,6,true)
    assert(hasText(Controls.Status.text,s21Name) and #notifications==sent)
    assert(ContextPtr.input(KeyEvents.KeyUp,0x44) and Controls.Shade:IsHidden())
    -- Every player reads who made the change.
    Game.GetActivePlayer=active
    GameEvents.ChmTestChange(2,1,s21,6,false)
    assert(#notifications==sent+1 and hasText(notifications[sent+1][1],s21Name) and hasText(notifications[sent+1][1],"P1"))
    assert(not notifications[sent+1][1]:find("P0",1,true))
    GameDefines.MAX_MAJOR_CIVS,Players[2],Game.ChmCanAct=2,nil,canAct
end
assertSoundsDefined()
shutdownDraft()
print("Civ V Lua: developer catalog, search, filters, strength, matched network receipts, active effects and public ledger passed.")
