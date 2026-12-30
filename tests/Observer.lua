-- Executed by the stock Win32 Lua runner with either installed instance manager.
local game=assert(os.getenv("CHM_UI_TEST_GAME"))
local eui=os.getenv("CHM_UI_TEST_EUI")
local language=os.getenv("CHM_UI_TEST_LANG") or "EN_US"
local zh=language:upper()=="ZH_HANT_HK"
local function expect(en,tc) return zh and tc or en end
local file=assert(io.open("ui/CHMObserver.xml","rb"))
local xml=file:read("*a")
file:close()

local function control(id)
    local c={id=id,scroll=0}
    function c:SetFontByName(v) self.font=v end
    function c:SetText(v) assert(type(v)=="string");self.text=v end
    function c:GetText() return self.text or "" end
    function c:SetToolTipString(v) assert(type(v)=="string");self.tip=v end
    function c:SetTextureAndResize(v) self.texture=v;self.width,self.height=1200,800 end
    function c:SetTextureSizeVal(w,h) self.textureW,self.textureH=w,h end
    function c:GetSizeY() return self.height end
    function c:GetSizeVal() return self.width,self.height end
    function c:UnloadTexture() self.texture=nil end
    function c:SetTexture(v) self.texture=v end
    function c:SetTextureOffsetVal(x,y) assert(x>=0 and y>=0) end
    function c:SetColor(v) assert(v) end
    function c:SetHide(h) self.hidden=h end
    function c:SetOffsetVal(x,y) self.x=x;self.y=y end
    function c:IsHidden() return not not self.hidden end
    function c:SetScrollValue(v) self.scroll=v end
    function c:GetScrollValue() return self.scroll end
    function c:SetSizeX(v) assert(v>0);self.width=v end
    function c:SetSizeVal(w,h) self.width=w;self.height=h end
    function c:GetSizeX() return self.text and #self.text or 0 end
    function c:ChangeParent(p) self.parent=p end
    function c:RegisterCallback(k,fn) assert(k==Mouse.eLClick);self.click=fn end
    function c:ClearCallback(k) self.click=nil end
    function c:SetAlpha(a) self.alpha=a end
    function c:CalculateSize() end
    function c:ReprocessAnchoring() end
    function c:CalculateInternalSize() end
    function c:SetStartVal(x,y) assert(x>=0 and y>=0 and x<=570 and y<=320) end
    c.SetEndVal=c.SetStartVal
    function c:SetWidth(w) assert(w>0) end
    function c:SetColorVal(r,g,b,a) assert(id~="Name","Label requires SetColor");assert(r and g and b and a) end
    return c
end

local function build(target,s)
    for id in s:gmatch(' ID="([^"]+)"') do
        assert(not target[id],"duplicate XML control "..id)
        target[id]=control(id)
    end
end
local templates={}
xml=xml:gsub('<Instance Name="([^"]+)">(.-)</Instance>',function(id,body)
    templates[id]=body
    return ""
end)
Controls={}
build(Controls,xml)
local children={}
ContextPtr={}
function ContextPtr:GetID() return "CHMObserver" end
local topPanel=control("TopPanel")
function ContextPtr:LookUpControl(path)
    if path=="/InGame/TopPanel" then return topPanel end
end
function ContextPtr:SetInputHandler(fn) self.key=fn end
function ContextPtr:SetUpdate(fn) self.tick=fn end
function ContextPtr:BuildInstanceForControl(key,target,parent)
    build(target,assert(templates[key],key))
    children[parent]=children[parent] or {}
    table.insert(children[parent],target)
end

Mouse={eLClick=1}
Keys={VK_BACK=8,VK_TAB=9,VK_SPACE=32,A=65,B=66,C=67,D=68,E=69,Q=81,R=82,T=84,VK_ESCAPE=27,VK_LEFT=37,VK_UP=38,VK_RIGHT=39,VK_DOWN=40}
KeyEvents={KeyDown=256,KeyUp=257}
GameViewTypes={GAMEVIEW_NONE=0}
local render=1
function GetGameViewRenderType() return render end
local screenX,screenY=2560,1440
local shift,ctrl,alt=false,false,false
UIManager={GetScreenSizeVal=function() return screenX,screenY end,
    GetShift=function() return shift end,GetControl=function() return ctrl end,GetAlt=function() return alt end}
local function event()
    local t={}
    function t.Add(fn) t.fire=fn end
    return t
end
GameEvents={DeclareWar=event(),MakePeace=event(),ChmAugmentActivated=event(),PlayerDoTurn=event(),UnitPrekill=event(),UnitSetXY=event(),CityConstructed=event()}
Events={KeyUpEvent=event(),SerialEventUnitSetDamage=event(),SerialEventCitySetDamage=event(),SerialEventCityCreated=event(),SerialEventCityCaptured=event(),SerialEventCityDestroyed=event(),
        GameplaySetActivePlayer=event(),NewGameTurn=event(),LoadScreenClose=event(),EndTurnTimerUpdate=event(),
        AfterModsActivate=event(),AfterModsDeactivate=event()}
local translated={Mining="採礦業",Ancient="遠古時代",Archer="弓箭手",Library="圖書館",Maya="馬雅",
                  Russia="俄國",Taoism="道教",Goddess="狩獵女神",ScienceHistory="每回合科技值"}
Locale={ConvertTextKey=function(k) return zh and translated[k] or k end,
        GetCurrentLanguage=function() return {Type=language} end,
        Length=string.len,Substring=string.sub}
function include(lib)
    if lib:sub(1,3)=="CHM" then return dofile("ui/"..lib..".lua") end
    if lib=="FLuaVector" then return end
    if eui and (lib=="InstanceManager" or lib=="StackInstanceManager" or lib=="IconHookup" or lib=="IconSupport") then
        dofile(eui.."/zEUI/"..lib..".lua")
    else dofile(game.."/Assets/UI/"..lib..".lua") end
end
LuaEvents={PopupTypesForCHMObserver=event(),QuerySerialEventGameMessagePopup=function() end}
GameDefines={MAX_MAJOR_CIVS=22,MAX_CIV_PLAYERS=62}
PreGame={GetCivilization=function(id) return id end,GetCivilizationColor=function() return 0 end}
Color=function(r,g,b,a) return {x=r,y=g,z=b,w=a} end
InStrategicView=function() return false end

local function info(title)
    return {[0]={ID=0,Description=title,IconAtlas="Atlas",PortraitIndex=0,Era=0,GridX=1,Cost=20}}
end
GameInfo={Technologies=info("Mining"),Eras=info("Ancient"),Units=info("Archer"),Buildings=info("Library"),
          Civilizations=info("Maya"),Religions=info("Taoism"),Beliefs=info("Goddess"),ReplayDataSets={REPLAYDATASET_SCIENCEPERTURN={Description="ScienceHistory"}}}
local policyTypes={"LIBERTY","HONOR","PIETY","COMMERCE","EXPLORATION","RATIONALISM","ORDER"}
local allBranches={5,2,3,0,1,1,4}
local branchCounts,tourism=allBranches,28
GameInfo.PolicyBranchTypes=function()
    local i=#policyTypes+1
    return function()
        i=i-1
        local name=policyTypes[i]
        if name then return {ID=i,Type="POLICY_BRANCH_"..name,Description=name} end
    end
end
local wonderCount=0
GameInfo.BuildingClasses=function()
    local row={MaxGlobalInstances=1,Type="CLASS_WONDER",ID=31,DefaultBuilding="WONDER"}
    return function() local result=row;row=nil;return result end
end
GameInfo.Buildings.WONDER={ID=42,WonderSplashImage="Pyramids.dds",BuildingClass="CLASS_WONDER",Description=expect("Pyramids","金字塔")}
GameInfo.Buildings[42]=GameInfo.Buildings.WONDER
setmetatable(GameInfo.Buildings,{__call=function(t)
    local item=t.WONDER
    return function() local b=item;item=nil;return b end
end})
GameInfo.Civilizations[1]={ShortDescription="Russia",IconAtlas="Atlas",PortraitIndex=0}
GameInfo.Civilizations[0].DefaultPlayerColor=0
GameInfo.Civilizations[1].DefaultPlayerColor=0
GameInfo.PlayerColors={[0]={ID=0}}
GameInfo.IconTextureAtlases=function()
    local sizes={45,32}
    return function()
        local size=table.remove(sizes)
        if size then
            return {IconSize=size,Atlas="Atlas",Filename=size..".dds",IconsPerRow=1,IconsPerColumn=1}
        end
    end
end
local active,turn,reads,cityUp,looked=0,11,0,false,nil
local popup=false
UI={IsPopupUp=function() return popup end,LookAt=function(p) looked=p end,IsCityScreenUp=function() return cityUp end}
local replay={REPLAYDATASET_SCIENCEPERTURN={[0]=7,[1]=8,[2]=14}}
local plot={GetPlotIndex=function() return 8 end,GetX=function() return 8 end,GetY=function() return 0 end}
function plot:IsVisible(team,debug)
    assert(team==1 and not debug)
    return false
end
local city={GetID=function() return 7 end,GetName=function() return "Capital" end,GetGameTurnFounded=function() return 0 end,
    GetX=plot.GetX,GetY=plot.GetY,GetDamage=function() return 0 end,GetPopulation=function() return 6 end,
    IsCapital=function() return true end,Plot=function() return plot end}
Players={
    [0]={IsObserver=function() return false end,GetReplayData=function() return replay end,
         GetCityByID=function(_,id) assert(id==7);return city end,
         GetUnitByID=function(_,id) assert(id==8);return {GetPlot=function() return "unit" end} end},
    [1]={IsObserver=function() return false end,GetReplayData=function() return replay end},
    [2]={IsObserver=function() return true end},
}
Teams={}
for id,player in pairs(Players) do
    player.GetTeam=function() return id end
    player.GetID=function() return id end
    player.IsAlive=function() return true end
    player.IsDoF=function() return false end
    player.IsDenouncedPlayer=function() return false end
    player.IsMinorCiv=function() return false end
    player.GetCivilizationShortDescription=function() return id==0 and "Maya" or "Russia" end
    player.IsPolicyBranchUnlocked=function(_,branch) return id==0 and branchCounts[branch]~=nil end
    player.GetNumPoliciesInBranch=function(_,branch) return assert(branchCounts[branch]) end
    player.GetJONSCultureEverGenerated=function() return 1690 end
    player.GetJONSCulture=function() return 115 end
    player.GetTotalJONSCulturePerTurn=function() return 36 end
    player.GetNumGoldenAges=function() return 2 end
    player.GetGoldenAgeProgressMeter=function() return 45 end
    player.GetGoldenAgeProgressThreshold=function() return 500 end
    player.GetGoldenAgeTurns=function() return 4 end
    player.GetExcessHappiness=function() return id==0 and 12 or -4 end
    player.GetTourism=function() return id==0 and tourism or 0 end
    player.GetNickName=function() return id==0 and "A" or "B" end
    player.Cities=function()
        local nextCity=id==0 and city or nil
        return function() local c=nextCity;nextCity=nil;return c end
    end
    player.Units=function() return function() end end
    Teams[id]={GetLeaderID=function() return id end,IsDefensivePact=function() return false end,IsHasResearchAgreement=function() return false end,GetAtWarCount=function(_,major) assert(major);return 0 end,IsAtWar=function() return false end}
end
local p={id=0,civ=0,ruins=3,capitalX=39,name="A",alive=true,techs={0},science=75,research=0,researchProgress=5,researchCost=20,
    cities={{id=7,name="Capital",capital=true,population=6,food=16.5,production=13,kind="unit",item=0,progress=12,
             cost=39,surplus=4,growthTurns=5,foodStored=10,foodNeeded=30}},
    gold=123,gpt=-2.5,faith=91,fpt=3,pantheon=0,religion=0,religionName="",prophets=1,beliefs={0},
    units={{id=8,type=0,hp=40,maxHp=100,strength=5.6,ranged=9.6,value=39}},
    greatPeople={{type=0,city=7,points=44,rate=4,threshold=100,turns=14}},
    militaryProduction=100,otherProduction=300,damage=125,destroyed=80,kills=1,goldSpent=150,faithSpent=100,
    received=75,losses=50,lost=2,deficitLosses=10,deficitLost=1,upgradeGold=0,upgrades=0,
    opponents={{id=1,damage=125,received=75,kills=1,lost=1,destroyed=80,losses=40}},
    purchases={{event="faith",turn=9,amount=100,item=0,kind="unit",city=7},
               {event="gold",turn=6,amount=150,item=0,kind="building",city=7}}}
local q={id=1,civ=1,ruins=0,capitalX=-1,name="B",alive=true,techs={},science=24,research=-1,cities={},
         gold=900,gpt=0,faith=0,fpt=0,pantheon=-1,religion=-1,religionName="",prophets=0,beliefs={},
         units={},greatPeople={},militaryProduction=0,otherProduction=0,damage=0,destroyed=0,kills=0,
         received=0,losses=0,lost=0,deficitLosses=0,deficitLost=0,upgradeGold=0,upgrades=0,opponents={},
         goldSpent=0,faithSpent=0,purchases={}}
Game={GetGameTurn=function() return turn end,GetElapsedGameTurns=function() return turn end,GetActivePlayer=function() return active end,ChmObserverSnapshot=function()
    assert(active==2,"a non-observer requested other players' data")
    reads=reads+1
    return {turn=turn,startTurn=4,players={p,q}}
end}
local ally=1
local minorWar=false
Teams[22]={IsAtWar=function(_,team) return minorWar and team==0 end}
Players[22]={GetTeam=function() return 22 end,IsAlive=function() return true end,IsObserver=function() return false end,IsAllies=function(_,id) return id==ally end,
    GetCivilizationShortDescription=function() return "Geneva" end, Cities=function() return function() end end}
Players[22].GetMinorCivNumDisplayedQuestsForPlayer=function() return 0 end
Players[22].IsThreateningBarbariansEventActiveForPlayer=function() return false end
Players[22].IsProxyWarActiveForMajor=function() return false end
Players[1].GetGoldenAgeTurns=function() return 0 end
local paused,simultaneous=false,1
function Game.IsPaused() return paused end
function PreGame.GetGameOption(key) assert(key=="GAMEOPTION_SIMULTANEOUS_TURNS");return simultaneous end
function getEndTurnTimerLength() return 60 end
Game.GetBuildingClassCreatedCount=function(id) assert(id==31);return wonderCount end
city.GetNumRealBuilding=function(_,id) assert(id==42);return wonderCount end
city.GetBuildingOriginalOwner=function() return 0 end
city.GetBuildingOriginalTime=function() return -500 end
city.GetProductionBuilding=function() return -1 end
city.GetBuildingProduction=function() return 0 end
Game.GetTurnYear=function() return -500 end
dofile("ui/CHMObserver.lua")
local C=Controls
assert(C.LaunchText.text=="[ICON_CAPITAL] "..expect("Spectator","觀戰面板"))
assert(C.CombatText.text==expect("Combat","戰鬥"))
assert(C.HistoryText.text==expect("Graphs","歷史圖表"))
assert(C.Launch.hidden and C.Panel.hidden)
C.Launch.click()
C.Combat.click()
Events.NewGameTurn.fire()
ContextPtr.tick(4)
assert(reads==0 and C.Panel.hidden)
active=2
Events.GameplaySetActivePlayer.fire()
assert(not C.Launch.hidden and C.Panel.hidden)
C.Launch.click()
assert(C.Launch.hidden and C.Score.hidden and not C.Pending.hidden and C.Broadcast.hidden==false)
assert(C.Waiting.text:find("1/2") and C.Unsettled.text=="B" and C.Compare.hidden and C.WestRail.hidden and C.EastRail.hidden)
assert(topPanel.hidden and not children[C.WestPlayers] and not children[C.EastPlayers])
-- A tie on the boundary is assigned by ID. No assignment was made before
-- the second capital, even when opening after another player's settlement.
q.capitalX=39
Events.SerialEventCityCreated.fire()
ContextPtr.tick(0.25)
assert(C.Pending.hidden and not C.Score.hidden and not C.Compare.hidden and not C.TeamEdit.hidden)
local west,east=children[C.WestPlayers][1],children[C.EastPlayers][1]
assert(west.Nickname.text=="A" and east.Nickname.text=="B")
assert(west.Population.text=="6" and west.Food.text=="16.5" and west.Known.text=="1" and west.Science.text=="75")
assert(west.Cities.text=="1" and east.Cities.text=="0")
assert(west.Happiness.text=="+12" and east.Happiness.text=="-4")
assert(west.Mood.text=="[ICON_HAPPINESS_1]" and east.Mood.text=="[ICON_HAPPINESS_3]")
assert(west.Wonders.hidden and east.Wonders.hidden)
assert(west.Gold.text=="123" and west.GoldRate.text=="-2.5")
assert(west.Faith.text=="91" and west.FaithRate.text=="+3")
assert(west.Culture.text=="1690" and west.CultureRate.text=="+36" and west.Row.tip:find("115"))
assert(west.Tourism.text=="28" and not west.Tourism.hidden and not west.TourismIcon.hidden)
assert(west.Era.text:find(expect("4 turns left","剩 4 回合")) and west.Allies.text:find("0"))
assert(west.Era.text:find(expect("Ruins 3","遺跡 3")) and west.Era.text:find(expect("Golden ages 2","黃金時代 2")))
assert(west.Row.tip:find(expect("Ruins counted since turn 4","遺跡自第 4 回合起累計")))
assert(east.Era.text:find(expect("Ruins 0","遺跡 0")) and east.Era.text:find("45/500") and east.Era.text:find("T4"))
assert(east.Allies.text:find("Geneva"))
assert(east.Tourism.hidden and east.TourismIcon.hidden and east.Policies.hidden and east.Row.height==140)
assert(#p.branches==7 and not west.Policy7 and west.Row.height==176 and west.Face.height==west.Row.height)
assert(west.Policy1.text==expect("LIBERTY 5","自主5") and west.Policy4.text==expect("COMMERCE 0","商業0"))
assert(west.Policy6.text==expect("RATIONALISM 1","理性1") and not west.Policy6.hidden)
assert(east.Population.text=="0" and east.Food.text=="0" and east.Known.text=="0")
assert(west.Row.tip:find(expect("Gross food per turn","每回合糧食總產出")))
assert(C.TeamHint.text:find(expect("Capital X tied","橫座標相同")))
C.ResetTeams.click()
west.Row.click()
assert(C.WestTitle.text:find("0") and C.EastTitle.text:find("2"))
C.TeamsDone.click()
branchCounts,tourism={0},0
ContextPtr.tick(3)
local moved=children[C.EastPlayers][1]
assert(moved.Nickname.text=="A" and moved.Tourism.hidden and moved.TourismIcon.hidden)
assert(moved.Row.height==158 and moved.Policy1.text==expect("LIBERTY 0","自主0") and moved.Policy2.hidden)
branchCounts={}
assert(C.WestTitle.text:find("0") and C.EastTitle.text:find("2"))
C.Leave.click()
C.Launch.click()
assert(C.WestTitle.text:find("0") and C.EastTitle.text:find("2"))
C.EastMove.click()
C.ResetTeams.click()
C.TeamsDone.click()
assert(C.WestTitle.text:find("1") and west.Nickname.text=="A")
assert(west.Policies.hidden and west.Policy6.hidden and west.Row.height==140 and west.Tourism.hidden)
local topics=children[C.CastTopics]
local lines=children[C.CastRows]
assert(lines[1].Left.text=="75" and lines[1].Right.text=="24")
assert(not lines[1].LeftBar and lines[1].Gap.text==expect("West +51","西隊多 51"))
assert(C.RotateText.text==expect("Next in 7s","輪播  7 秒"))
ContextPtr.tick(6.5)
assert(not topics[1].Selected.hidden and C.RotateText.text==expect("Next in 1s","輪播  1 秒"))
ContextPtr.tick(0.25)
assert(not topics[2].Selected.hidden and lines[1].Left.text=="1")
assert(C.RotateText.text==expect("Next in 10s","輪播  10 秒"))
topics[3].Metric.click()
assert(lines[2].Left.text=="-2.5" and lines[2].Gap.text==expect("East +2.5","東隊多 2.5"))
assert(C.RotateText.text==expect("Pinned","已固定"))
topics[4].Metric.click()
assert(not C.CastTable.hidden and C.CastRows.hidden and C.CompareHead.hidden)
local faithRow=children[C.TableGrid][1]
assert(faithRow.Religion.text==expect("Pantheon","萬神殿") and faithRow.Beliefs1.text==expect("Goddess","狩獵女神"))
assert(children[C.TableGrid][2].Beliefs1.text==expect("No pantheon yet","尚未建立萬神殿"))
GameInfo.Beliefs[1]={ShortDescription="Tithe",Description="Gold per follower"}
GameInfo.Religions[1]={Description="Faith"}
p.religion,p.religionName,p.beliefs=1,"River",{0,1,1}
topics[4].Metric.click()
assert(faithRow.Religion.text=="River" and faithRow.Beliefs1.text==expect("Goddess · Tithe","狩獵女神 · Tithe"))
assert(faithRow.Row.tip:find("Gold per follower") and C.FaithWest.text:find("91"))
p.religion,p.religionName,p.beliefs=0,"",{0}
topics[6].Metric.click()
ContextPtr.tick(11)
assert(not topics[6].Selected.hidden and lines[3].Left.text=="1.60×" and C.Countdown.hidden)
-- Direct trade is 80/40. The 10 production forced disband belongs only
-- to the owner's aggregate. Damage alone never creates a matchup ratio.
assert(not C.Duels.hidden and C.CastDeck.height==308)
local function duel(index)
    local n=0
    for _,v in ipairs(children[C.DuelGrid]) do
        if v.Divider then
            n=n+1
            if n==index then return v end
        end
    end
end
local pair=duel(1)
assert(pair.Left.text=="2.00×" and pair.Right.text=="0.50×" and pair.Row.tip:find("80 / 40"))
local foe=p.opponents[1]
p.cities[2]={id=9,name="Port",population=3,food=10.7,production=4,surplus=-6}
foe.destroyed,foe.losses=0,0
ContextPtr.tick(3)
assert(pair.Divider.text=="-" and pair.Left.text=="" and pair.Right.text=="")
assert(west.Cities.text=="2" and west.Population.text=="9" and west.Food.text=="27.2")
p.cities[2]=nil
foe.destroyed=80
ContextPtr.tick(3)
assert(pair.Left.text==expect("No loss","無損失") and pair.Right.text=="0.00×")
foe.losses=40
C.EastMove.click()
east.Row.click()
assert(C.Duels.hidden and C.CastDeck.height==206)
C.ResetTeams.click()
C.TeamsDone.click()
assert(not C.Duels.hidden and pair.Left.text=="2.00×" and pair.Right.text=="0.50×")
C.Rotate.click()
ContextPtr.tick(10)
assert(not topics[7].Selected.hidden and C.Duels.hidden and not C.CastTable.hidden and C.CastDeck.height==217)
assert(C.TableTitle.text:find("11") and not C.TableTitle.hidden)
p.people={UNITCLASS_SCIENTIST={acquired=4,current=1},UNITCLASS_GREAT_ADMIRAL={acquired=2,current=0}}
topics[7].Metric.click()
local peopleRow=children[C.TableGrid][4]
assert(peopleRow.Kind1.text=="4 / 1" and peopleRow.Kind9.text=="2 / 0")
assert(peopleRow.Acquired.text=="6" and peopleRow.Held.text=="1")
assert(children[C.TableGrid][5].Acquired.text=="0" and children[C.TableGrid][5].Held.text=="0")
topics[2].Metric.click()
west.Row.click()
assert(not C.Inspector.hidden and C.Broadcast.hidden)
C.Close.click()
assert(not C.Broadcast.hidden and C.Panel.hidden)
-- Manual switching and a jump take precedence over camera direction.
C.Camera.click()
ContextPtr.tick(1)
assert(looked==plot and C.CameraText.text==expect("Auto camera","自動鏡頭"))
looked=nil
wonderCount=1
GameEvents.CityConstructed.fire(0,7,42,false,false)
ContextPtr.tick(1)
assert(not C.CastWonder.hidden and C.CastWonderArt.texture=="Pyramids.dds")
assert(C.CastWonderTitle.text==expect("Pyramids","金字塔") and C.CastWonderBy.text:find("Capital"))
assert(C.CastWonderBy.text:find(expect("1 turn","1 回合")))
assert(looked==plot and C.Shot.text:find(expect("Pyramids","金字塔")))
-- An immediate declaration and a peace treaty can share the screen with a wonder.
GameEvents.DeclareWar.fire(0,1)
GameEvents.MakePeace.fire(0,1)
ContextPtr.tick(.25)
ContextPtr.tick(.01)
assert(not C.CastFeed.hidden and not C.CastWonder.hidden)
local news=children[C.CastFeed]
assert(#news==2 and news[1].Headline.text==expect("War declared","戰爭爆發"))
assert(news[1].Detail.text==expect("Maya against Russia","馬雅 向 俄國 宣戰"))
assert(news[2].Headline.text==expect("Peace treaty","簽訂和平條約"))
assert(C.CastFeed.y>=C.CastWonder.y+C.CastWonder.height)
looked=nil
ContextPtr.tick(2.5)
assert(not looked and C.Shot.text:find(expect("Wonder","奇觀落成")))
assert(west.Row.height==158 and not west.Wonders.hidden and west.Wonders.y==136)
assert(west.Wonder1.text==expect("Pyramids","金字塔") and west.Wonder2.text=="")
-- Panning during a wonder shot must immediately return control.

assert(not ContextPtr.key(KeyEvents.KeyDown,Keys.VK_LEFT))
assert(C.CameraText.text==expect("Manual camera","手動鏡頭"))
C.Camera.click()
ContextPtr.tick(1)
assert(looked==plot and not C.Shot.text:find(expect("Wonder","奇觀落成")))
looked=nil
C.Locate.click()
ContextPtr.tick(1)
assert(not C.CHMCPPanel.hidden and not looked)
children[C.CHMCPCities][1].Row.click()
assert(C.CHMCPPanel.hidden and looked==plot and C.CameraText.text==expect("Manual camera","手動鏡頭"))
C.Clear.click()
assert(C.Broadcast.hidden and topPanel.hidden and C.Launch.hidden and not C.Restore.hidden)
assert(C.CastWonder.hidden and not C.CastWonderArt.texture and C.CastFeed.hidden)
do
    local toast=CHMObserverToast.new(expect,{civ=function() return "Maya" end,turnLabel=tostring})
    toast:show({owner=0,building=42,city="Capital",turn=turn,turns=6},p)
    toast:tick(7.99)
    assert(not C.CastWonder.hidden and C.CastWonderArt.texture)
    toast:tick(0.02)
    assert(C.CastWonder.hidden and not C.CastWonderArt.texture)
    local lines=CHMCastTables.wrap({"AAAA","BBBB","CCCC","DDDD","EEEE"},9)
    assert(#lines==3 and lines[3]:find("+2",1,true))
end
assert(C.RestoreText.text==expect("Restore broadcast","還原轉播"))
assert(ContextPtr.key(KeyEvents.KeyDown,8) and C.Broadcast.hidden)
assert(ContextPtr.key(KeyEvents.KeyUp,8))
Events.KeyUpEvent.fire(8)
ContextPtr.tick(0.01)
assert(not C.Broadcast.hidden and C.Restore.hidden)
-- Both delivery orders and repeated keydowns must only hide once.
assert(ContextPtr.key(KeyEvents.KeyDown,8) and ContextPtr.key(KeyEvents.KeyDown,8))
Events.KeyUpEvent.fire(8)
assert(ContextPtr.key(KeyEvents.KeyUp,8))
ContextPtr.tick(0.01)
assert(C.Broadcast.hidden and not C.Restore.hidden)
-- Simulate an input chain that never reaches the observer's own handler.
Events.KeyUpEvent.fire(8)
ContextPtr.tick(0.01)
assert(not C.Broadcast.hidden and C.Restore.hidden)
C.Clear.click()
Events.KeyUpEvent.fire(27)
ContextPtr.tick(0.01)
assert(not C.Broadcast.hidden and C.Restore.hidden)
C.Clear.click()
assert(ContextPtr.key(KeyEvents.KeyDown,27) and not C.Broadcast.hidden)
assert(ContextPtr.key(KeyEvents.KeyUp,27))
Events.KeyUpEvent.fire(27)
ContextPtr.tick(0.01)
assert(not C.Broadcast.hidden and C.Restore.hidden)
-- No keyboard. Keep the recovery button available after leaving a popup.
C.Clear.click()
popup=true
ContextPtr.tick(0.5)
assert(C.Restore.hidden)
Events.KeyUpEvent.fire(8)
popup=false
ContextPtr.tick(0.5)
assert(not C.Restore.hidden and C.Broadcast.hidden)
C.Restore.click()
assert(C.Restore.hidden and not C.Broadcast.hidden and topPanel.hidden)
C.Restore.click()
assert(not C.Broadcast.hidden)
C.Leave.click()
assert(C.Broadcast.hidden and not C.Launch.hidden and not topPanel.hidden)
-- The map split uses the actual coordinates, not the seat ordering.
q.capitalX=5
C.Launch.click()
assert(west.Nickname.text=="B" and east.Nickname.text=="A" and C.TeamEdit.hidden)
q.opponents={{id=0,destroyed=40,losses=80}}
topics[6].Metric.click()
assert(pair.Left.text=="0.50×" and pair.Right.text=="2.00×")
topics[2].Metric.click()
q.opponents={}
popup=true
ContextPtr.tick(1)
assert(C.Broadcast.hidden and not topPanel.hidden)
popup=false
ContextPtr.tick(1)
assert(not C.Broadcast.hidden and topPanel.hidden)
do
    local old=CHMObserverData.cityStates
    local before=east.Row.height
    local wars={0}
    minorWar=true
    CHMObserverData.cityStates=function(majors)
        assert(#majors==2)
        return {{id=22,name="Geneva",wars=wars,quests={
            {kind="KILL_CAMP",player=0,global=true,target="(6, 8)",turns=9},
            {kind="KILL_CAMP",player=1,global=true,target="(6, 8)",turns=9},
            {kind="CONNECT_RESOURCE",player=1,global=false,target="Silk"},
            {kind="GIFT_UNIT",player=1,event=true}}}}
    end
    C.CastStates.click()
    local rows=children[C.StateRows]
    assert(not C.StatePage.hidden and C.Standings.hidden and #rows==4)
    assert(rows[1].CityState.text=="Geneva" and rows[1].War.text:find(expect("Maya","馬雅")))
    assert(rows[2].Scope.text==expect("Global","公共") and rows[2].Goal.text:find("6, 8"))
    assert(rows[2].Remaining.text:find("9") and rows[2].Recipients.text:find(expect("Russia","俄國")))
    assert(rows[3].Scope.text==expect("Personal","專屬") and rows[3].Goal.text:find("Silk"))
    assert(rows[4].Scope.text==expect("Event","事件"))
    children[C.StateFilters][1].Row.click()
    assert(rows[2].Recipients.text==expect("Maya","馬雅") and (rows[3].Row.hidden or rows[3].Row.parent==C.Scrap))
    wars={}
    ContextPtr.tick(3.1)
    assert(not rows[1].Peace.hidden and rows[1].War.hidden)
    C.StateAll.click()
    assert(not rows[3].Row.hidden and (not eui or rows[3].Row.parent==C.StateRows))
    Players[22].GetCapitalCity=function() return city end
    rows[1].Row.click()
    assert(looked==plot and not C.Broadcast.hidden)
    assert(east.WarStates.text:find("Geneva") and east.WarStates.text:find(expect("At war","交戰")))
    assert(not east.Quest1 and not west.QuestCount and not west.Row.tip:find("Silk"))
    assert(west.Allies.text:find("Geneva") and east.Row.height==before)
    C.CastBoard.click()
    local first,second=children[C.Ranks][1],children[C.Ranks][2]
    if first.Player.text=="B" then first,second=second,first end
    assert(first.QuestCount.text:find("1") and first.Quests.tip:find("6, 8") and not first.Quests.tip:find("Silk"))
    assert(second.QuestCount.text:find("3") and second.Quests.tip:find("Silk") and second.Quests.tip:find(expect("Event","事件")))
    second.Quests.click()
    assert(not C.StatePage.hidden and not children[C.StateFilters][2].Selected.hidden)
    assert(rows[2].Recipients.text==expect("Russia","俄國") and rows[3].Goal.text:find("Silk"))
    ContextPtr.tick(3.1)
    assert(rows[2].Recipients.text==expect("Russia","俄國"))
    CHMObserverData.cityStates=old
    minorWar=false
    C.Close.click()
    assert(east.WarStates.hidden)
end
C.CastBoard.click()
local rank=children[C.Ranks][1]
assert(rank.CrestBG.texture=="32.dds")
assert(C.Heading.text==expect("World standings","各國概況"))
assert(C.Turn.text==expect("Turn 11","第 11 回合"))
assert(not C.Panel.hidden and rank.Civ.text==expect("Maya","馬雅") and rank.Value8.text=="25%")
assert(rank.Row.height==68 and rank.Face.height==68 and rank.Hover.height==68)
assert(rank.Era.text:find(expect("Ruins 3","遺跡 3")) and not rank.Allies.hidden)
children[C.SortStack][3].Metric.click()
assert(rank.Player.text=="B")
assert(rank.Allies.text:find("Geneva") and rank.Era.text:find("45/500"))
children[C.SortStack][1].Metric.click()
rank.Row.click()
assert(C.PlayerEra.text==rank.Era.text and not C.PlayerAllies.text:find("Geneva"))
ally=0
p.ruins=4
Players[0].GetGoldenAgeTurns=function() return 0 end
ContextPtr.tick(3.1)
assert(C.PlayerEra.text:find(expect("Ruins 4","遺跡 4")) and C.PlayerEra.text:find("45/500"))
assert(C.PlayerAllies.text:find("Geneva") and C.PlayerAllies.tip:find("Geneva"))
Players[22]=nil
local first=children[C.Details][1]
assert(first.Portrait.texture=="45.dds" and not first.Portrait.hidden)
assert(first.Title.text:find("Capital") and first.Note.text:find("+4") and first.Second.text==expect("Archer","弓箭手"))
assert(first.FirstBar.width==80 and first.First.text:find("5"))
local function tab(i) children[C.Tabs][i].Metric.click() end
tab(1)
assert(first.Title.text==expect("Mining","採礦業") and first.FirstBar.width==60)
tab(3)
assert(first.Title.text==expect("Library","圖書館") and first.Second.text:find("150"))
assert(first.Note.text==expect("Turn 6","第 6 回合"))
tab(4)
assert(first.Title.text==expect("Taoism","道教"))
assert(first.First.text==expect("Goddess","狩獵女神") and children[C.Details][2].Second.text:find("100"))
p.religionName="Custom faith"
ContextPtr.tick(3)
assert(first.Title.text=="Custom faith")
p.religionName=""
-- Native purchase labels are the same in both clients. The game localizes
-- them along with the associated item, without translating a custom name.
for _,payment in ipairs({
    {"Research agreement","研究協定"}, {"Trade payment","交易付款"}, {"Deal fee","交易費用"},
    {"Barbarian ransom","支付蠻族贖金"}, {"Tile improvement","建造地塊改良設施"},
    {"City-state levy","徵召城邦部隊"}, {"City-state buyout","收購城邦"},
    {"City-state gift","贈予城邦金幣"}, {"City-state improvement","為城邦建造改良設施"},
    {"Rush policy or research","加速採行政策或研究科技"}, {"Rush production","趕工生產"},
    {"Pantheon","創立萬神殿",true}, {"Great Prophet spawn","大預言家誕生",true},
    {"Rush wonder","趕造奇觀",false,"building"}, {"Patronage","贊助偉人",true,"unit"},
}) do
    local label,tc,faith,kind=unpack(payment)
    p.purchases[3]={event=faith and "faith" or "gold",turn=11,amount=40,item=0,city=7,kind=kind or "other",label=label}
    tab(faith and 4 or 3)
    local row=children[C.Details][faith and 2 or 1]
    if kind then
        assert(row.FirstNote.text==expect(label,tc))
        assert(row.Title.text==Locale.ConvertTextKey(kind=="building" and "Library" or "Archer"))
    else
        assert(row.Title.text==expect(label,tc))
    end
end
p.purchases[3]=nil
tab(5)
assert(first.Note.text==expect("40 / 100 HP","40 / 100 生命值"))
assert(first.First.text:find("5.6") and first.First.text:find("9.6"))
first.Row.click()
assert(looked=="unit" and C.Panel.hidden)
C.CastBoard.click()
rank.Row.click()
tab(6)
assert(first.First.text==expect("125 HP","125 點傷害") and first.Second.text==expect("75 HP","75 點傷害"))
assert(children[C.Details][2].Second.text:find("80"))
-- Own loss totals include deficit disbands once. They have no opposing civilization.
p.purchases[3]={event="gold",turn=11,amount=55,item=0,kind="upgrade",city=-1}
p.upgradeGold,p.upgrades,p.goldSpent=55,1,205
C.Combat.click()
assert(C.Heading.text==expect("Combat","戰鬥") and C.Inspector.hidden and not C.Standings.hidden)
assert(C.SortStack.hidden and not C.CombatSort.hidden)
assert(rank.Era.hidden and rank.Allies.hidden and rank.Quests.hidden and rank.Row.height==50)
local battle=children[C.CombatSort]
assert(battle[8].Caption.text==expect("Ratio","戰損比"))
assert(rank.Value1.text=="125" and rank.Value2.text=="1" and rank.Value3.text=="2")
assert(rank.Note3.text==expect("Deficit 1","赤字解散 1"))
assert(battle[6].Metric.tip:find(expect("treasury deficit","國庫赤字")))
assert(rank.Value4.text=="55" and rank.Value5.text=="80" and rank.Value6.text=="50")
assert(rank.Value7.text=="+30" and rank.Value8.text=="1.60×")
assert(rank.Bar5.width==70 and rank.Bar6.width==44)
local other=children[C.Ranks][2]
assert(other.Value8.text=="-" and other.Bar8.hidden)
q.destroyed,q.kills=65,2
battle[8].Metric.click()
assert(rank.Player.text=="B" and rank.Value8.text==expect("No loss","無損失") and rank.Bar8.width==70)
q.destroyed,q.losses=0,80
ContextPtr.tick(3)
assert(other.Value8.text=="0.00×" and other.Bar8.hidden)
q.destroyed,q.losses,q.lost=50,80,1
q.received,q.damage=125,75
ContextPtr.tick(3)
assert(rank.Player.text=="A" and other.Value7.text=="-30" and other.Value8.text=="0.63×")
battle[2].Metric.click()
assert(rank.Player.text=="B")
battle[3].Metric.click()
assert(rank.Player.text=="A")
battle[6].Metric.click()
assert(rank.Player.text=="B")
battle[4].Metric.click()
assert(rank.Player.text=="A")
rank.Row.click()
assert(not C.Inspector.hidden and C.Standings.hidden and not children[C.Tabs][6].Selected.hidden)
assert(children[C.Details][2].Title.text:find("1.60×",1,true))
assert(children[C.Details][2].First.text:find("50"))
local deficit=children[C.Details][3]
assert(deficit.Title.text==expect("Forced disbands","強制解散"))
assert(deficit.Note.text==expect("Treasury deficit","國庫赤字"))
assert(deficit.First.text:find("10") and deficit.FirstBar.width==48)
assert(deficit.Second.text==expect("1 unit","1 個單位"))
local foe=children[C.Details][5]
assert(foe.Title.text:find("2.00×",1,true))
assert(foe.Title.text:find(expect("Russia","俄國")) and foe.First.text:find("80 / 40"))
assert(foe.Second.text=="125 / 75" and foe.Note.text:find("1 / 1"))
p.opponents[1].damage,p.opponents[1].received=0,0
ContextPtr.tick(3)
assert(foe.Second.text=="0 / 0" and foe.First.text:find("80 / 40"))
local upgrades=children[C.Details][4]
assert(upgrades.First.text:find("55") and upgrades.Second.text:find("205"))
upgrades.Row.click()
assert(not children[C.Tabs][3].Selected.hidden)
assert(C.Summary.text:find("55") and C.Summary.text:find("205"))
assert(first.Title.text==expect("Upgrade to Archer","升級為 弓箭手"))
C.Board.click()
assert(not C.SortStack.hidden and C.CombatSort.hidden and rank.Value8.text=="25%")
assert(not rank.Era.hidden and rank.Row.height==68 and not rank.Allies.text:find("Geneva"))
rank.Row.click()
tab(7)
assert(first.Second.text:find("14") and first.First.text:find("+4"))
p.greatPeople[1].turns=0
ContextPtr.tick(3)
assert(not first.Second.text:find("14") and first.Second.text~="-")
p.greatPeople[1].turns=nil
ContextPtr.tick(3)
assert(first.Second.text==expect("Paused","暫停"))
tab(8)
assert(first.FirstNote.text=="25%")
C.Next.click()
for i=1,8 do tab(i) end
assert(first.FirstNote.text=="-" and first.FirstTrack.hidden and first.SecondTrack.hidden)
C.Prev.click()
tab(2)
C.DetailScroll:SetScrollValue(0.5)
turn=12
p.cities[1].surplus=-3
p.cities[1].growthTurns=-1
Events.NewGameTurn.fire()
assert(C.Turn.text:find("12") and C.DetailScroll.scroll==0.5)
assert(first.Note.text:find("-3") and not first.First.text:find("-1"))
first.Row.click()
assert(looked==plot and C.Panel.hidden)
C.CastGraphs.click()
assert(C.NoData.hidden and #children[C.Canvas]==9)
assert(C.GraphTitle.text==expect("ScienceHistory","每回合科技值"))
assert(C.Begin.text==expect("T0","第 0 回合") and C.End.text==expect("T2","第 2 回合"))
assert(children[C.Legend][1].Score.text==expect("14   /   T2","14   /   第 2 回合"))
children[C.GraphChoices][2].Metric.click()
assert(not C.NoData.hidden)
children[C.Legend][1].Row.click()
assert(not C.Inspector.hidden)
C.Close.click()
assert(C.Panel.hidden)
C.CastBoard.click()
cityUp=true
ContextPtr.tick(0.5)
assert(C.Panel.hidden and C.Launch.hidden)
cityUp=false
ContextPtr.tick(0.5)
C.Camera.click()
C.Clear.click()
Events.KeyUpEvent.fire(8)
active=0
local previous=reads
Events.GameplaySetActivePlayer.fire()
rank.Row.click()
C.Combat.click()
assert(C.Panel.hidden and C.Launch.hidden and C.Broadcast.hidden and not topPanel.hidden and reads==previous)
assert(C.Restore.hidden and not ContextPtr.key(KeyEvents.KeyUp,8))
active=2
ContextPtr.tick(1)
assert(not C.Launch.hidden)
C.Launch.click()
active=0
ContextPtr.tick(1)
assert(C.Launch.hidden and C.Panel.hidden and reads==previous+1)
-- Simulate a physical press with repeats and both engine release routes.
local function press(key,claimed)
    local down=ContextPtr.key(KeyEvents.KeyDown,key)
    assert(not not down==claimed,"key down "..key)
    if claimed then assert(ContextPtr.key(KeyEvents.KeyDown,key)) end
    Events.KeyUpEvent.fire(key)
    local up=ContextPtr.key(KeyEvents.KeyUp,key)
    assert(not not up==claimed,"key up "..key)
    ContextPtr.tick(0.005)
end
local function pressNone()
    for _,k in ipairs({9,32,49,56,65,66,67,68,69,81,82,84}) do press(k,false) end
end
do
    local rightPlot={GetPlotIndex=function() return 12 end}
    local rightCity={Plot=function() return rightPlot end}
    Players[0].GetCapitalCity=function() return city end
    Players[1].GetCapitalCity=function() return rightCity end
    active=0
    Events.GameplaySetActivePlayer.fire()
    pressNone()
    active=2
    Events.GameplaySetActivePlayer.fire()
    pressNone()
    C.Launch.click()
    assert(not C.Broadcast.hidden and west.Nickname.text=="B" and east.Nickname.text=="A")
    local first=children[C.CastTopics]
    -- Some EUI loads initially deliver only the global release. A later
    -- local then global pair must also issue each command exactly once.
    local function globalOnly(key)
        Events.KeyUpEvent.fire(key)
        ContextPtr.tick(0.01)
    end
    globalOnly(Keys.D)
    assert(not C.StatePage.hidden and not C.StateEmpty.hidden)
    globalOnly(Keys.D)
    assert(not C.Broadcast.hidden)
    globalOnly(Keys.C)
    assert(not C.CHMCPPanel.hidden)
    globalOnly(Keys.C)
    assert(C.CHMCPPanel.hidden)
    globalOnly(49)
    assert(not first[1].Selected.hidden and C.Countdown.hidden)
    assert(ContextPtr.key(KeyEvents.KeyDown,Keys.E))
    assert(ContextPtr.key(KeyEvents.KeyUp,Keys.E))
    globalOnly(Keys.E)
    assert(not first[2].Selected.hidden)
    globalOnly(8)
    assert(C.Broadcast.hidden and not C.Restore.hidden)
    shift=true;globalOnly(49);shift=false
    assert(looked==rightPlot)
    globalOnly(27)
    assert(not C.Broadcast.hidden and C.Restore.hidden)
    ctrl=true
    assert(not ContextPtr.key(KeyEvents.KeyDown,Keys.B))
    ctrl=false
    globalOnly(Keys.B)
    assert(C.Panel.hidden)
    for i=1,7 do
        press(48+i,true)
        assert(not first[i].Selected.hidden and C.Countdown.hidden)
    end
    press(56,false)
    assert(not first[7].Selected.hidden)
    press(Keys.E,true)
    assert(not first[1].Selected.hidden)
    press(Keys.Q,true)
    assert(not first[7].Selected.hidden)
    press(Keys.R,true)
    ContextPtr.tick(10)
    assert(not first[1].Selected.hidden and not C.Countdown.hidden)
    press(Keys.R,true)
    press(Keys.VK_TAB,true)
    assert(not C.Panel.hidden and not C.Standings.hidden)
    press(Keys.B,true)
    assert(C.Heading.text==expect("Combat","戰鬥"))
    press(Keys.T,true)
    assert(not C.Graphs.hidden)
    press(Keys.T,true)
    assert(C.Panel.hidden and not C.Broadcast.hidden)
    press(Keys.B,true)
    press(Keys.B,true)
    press(Keys.VK_TAB,true)
    press(Keys.VK_TAB,true)
    assert(C.Panel.hidden and not C.Broadcast.hidden)
    press(Keys.C,true)
    assert(not C.CHMCPPanel.hidden)
    press(Keys.C,true)
    assert(C.CHMCPPanel.hidden)
    press(Keys.A,true)
    assert(C.CameraText.text==expect("Auto camera","自動鏡頭"))
    press(Keys.VK_LEFT,false)
    assert(C.CameraText.text==expect("Manual camera","手動鏡頭"))
    press(97,false) -- numpad 1
    ctrl=true;pressNone()
    shift=true;pressNone()
    ctrl=false;alt=true;pressNone()
    shift=false;pressNone()
    alt=false;shift=true
    press(Keys.A,false)
    press(Keys.VK_TAB,false)
    press(49,true)
    assert(looked==rightPlot)
    press(50,true)
    assert(looked==plot)
    press(56,true)
    assert(looked==plot)
    shift=false
    C.WestMove.click()
    west.Row.click()
    C.TeamsDone.click()
    shift=true
    press(49,true)
    assert(looked==plot)
    C.EastMove.click();C.ResetTeams.click();C.TeamsDone.click()
    press(49,true)
    assert(looked==rightPlot)
    shift=false
    -- Run the actual director while at peace through both input paths.
    looked=nil
    globalOnly(Keys.VK_SPACE)
    assert(looked==plot and C.Shot.text:find(expect("City","城市")))
    looked=nil
    press(Keys.VK_SPACE,true)
    assert(looked==plot)
    ContextPtr.tick(3)
    assert(C.Shot.text==expect("Manual","手動鏡頭"))
    looked=rightPlot
    local calls={}
    local realHotspot=CHMDirector.hotspot
    CHMDirector.hotspot=function(_,cycle)
        calls[#calls+1]=cycle
        if #calls==1 then return nil end
        return cycle and rightPlot or plot,"battle",0
    end
    press(Keys.A,true)
    press(Keys.VK_SPACE,true)
    assert(looked==rightPlot and C.CameraText.text==expect("Auto camera","自動鏡頭"))
    assert(C.Shot.text==expect("No camera target","暫無鏡頭目標"))
    press(Keys.VK_SPACE,true)
    assert(#calls==2 and looked==plot and C.CameraText.text==expect("Manual camera","手動鏡頭"))
    assert(C.Shot.text:find(expect("Front line","交戰前線")))
    press(8,true)
    assert(C.Broadcast.hidden)
    press(Keys.C,false)
    press(Keys.B,false)
    press(Keys.A,true)
    shift=true;press(Keys.VK_SPACE,true)
    assert(#calls==3 and calls[3] and looked==rightPlot and C.Broadcast.hidden)
    press(50,true)
    assert(looked==plot and C.Broadcast.hidden)
    shift=false;press(8,true)
    assert(not C.Broadcast.hidden and C.CameraText.text==expect("Manual camera","手動鏡頭"))
    CHMDirector.hotspot=realHotspot
    local oldLookup=ContextPtr.LookUpControl
    local fake={}
    local box=control("fake")
    function box:HasFocus() return true end
    function ContextPtr:LookUpControl(path) return fake[path] or oldLookup(self,path) end
    fake["/InGame/WorldView/DiploCorner"]=box
    fake["/InGame/WorldView/DiploCorner/ChatPanel"]=box
    press(Keys.VK_TAB,false)
    fake["/InGame/WorldView/DiploCorner/ChatEntry"]=box
    pressNone()
    globalOnly(Keys.A);globalOnly(Keys.B);globalOnly(8)
    assert(not C.Broadcast.hidden and C.Panel.hidden and C.CameraText.text==expect("Manual camera","手動鏡頭"))
    fake={}
    for _,overlay in ipairs({"Shade","MapMode","WonderCurtain"}) do
        fake["/InGame/CHMDraft/"..overlay]=box
        pressNone()
        fake={}
    end
    ContextPtr.LookUpControl=oldLookup
    cityUp=true;pressNone();cityUp=false
    popup=true;pressNone()
    assert(not ContextPtr.key(KeyEvents.KeyDown,Keys.B))
    ContextPtr.tick(0.5)
    popup=false
    ContextPtr.tick(0.5)
    globalOnly(Keys.B)
    assert(C.Panel.hidden and not C.Broadcast.hidden)
    C.Leave.click()
    pressNone()
end
-- The opening window starts with the turn, including time the camera is
-- off. A synced timer overrides local time in simultaneous games only.
do
    local update,age=CHMDirector.update
    CHMDirector.update=function(_,dt,seconds) age=seconds end
    turn=turn+1
    Events.NewGameTurn.fire()
    ContextPtr.tick(11)
    C.Launch.click()
    C.Camera.click()
    ContextPtr.tick(1)
    assert(age>=12 and age<12.25)
    local invalidate,notices=CHMDirector.combatChanged,0
    CHMDirector.combatChanged=function(self) notices=notices+1;invalidate(self) end
    Events.SerialEventCitySetDamage.fire()
    Events.SerialEventCityCaptured.fire()
    Events.SerialEventUnitSetDamage.fire(0,1,30,0)
    Events.SerialEventUnitSetDamage.fire(0,1,20,30)
    local killed,losses=CHMDirector.unitKilled,0
    CHMDirector.unitKilled=function() losses=losses+1 end
    GameEvents.UnitPrekill.fire()
    assert(notices==3 and losses==1)
    C.Camera.click()
    Events.SerialEventCitySetDamage.fire()
    Events.SerialEventUnitSetDamage.fire(0,1,40,20)
    GameEvents.UnitPrekill.fire()
    assert(notices==3 and losses==1)
    CHMDirector.unitKilled=killed
    CHMDirector.combatChanged=invalidate
    ContextPtr.tick(4)
    C.Camera.click()
    ContextPtr.tick(.25)
    assert(age>16)
    turn=turn+1
    Events.NewGameTurn.fire()
    ContextPtr.tick(.25)
    assert(age==.25)
    Events.EndTurnTimerUpdate.fire(.25)
    ContextPtr.tick(.25)
    assert(age==15)
    paused=true;ContextPtr.tick(5);paused=false
    assert(age==15)
    simultaneous=0
    Events.EndTurnTimerUpdate.fire(.75)
    ContextPtr.tick(1)
    assert(age==16)
    simultaneous=1
    C.Leave.click()
    CHMDirector.update=update
end
-- Exercise discovery through the real HUD and minimap with two players.
-- The observer sees every tile. Only changes in a major's knowledge count.
do
    local tiles={}
    local function make(i,owner,feature)
        local tile={known={},seen={}}
        function tile:GetX() return i end
        function tile:GetY() return 0 end
        function tile:GetPlotIndex() return i end
        function tile:GetFeatureType() return feature or -1 end
        function tile:GetOwner() return owner end
        function tile:GetTerrainType() return 0 end
        function tile:IsCity() return false end
        function tile:IsMountain() return false end
        function tile:IsRevealed(team) return team==2 or self.seen[team] end
        function tile:GetRevealedOwner(team) return team==2 and owner or self.known[team] or -1 end
        tiles[i]=tile
        return tile
    end
    local eastLand,westLand,peak=make(0,0),make(1,1),make(2,-1,8)
    GameInfo.Features={[8]={NaturalWonder=true,Description=expect("Fuji","富士山")}}
    GameInfoTypes={TERRAIN_GRASS=0,TERRAIN_PLAINS=1,TERRAIN_DESERT=2,TERRAIN_TUNDRA=3,
        TERRAIN_SNOW=4,TERRAIN_COAST=5,TERRAIN_OCEAN=6}
    function UIManager:GetGameGridTopLeft() return {x=0,y=0} end
    function UIManager:GetGameGridBottomRight() return {x=3,y=1} end
    function C.CHMMapAtlas:SetMapSize() end
    function C.CHMMapAtlas:SetPlot() end
    for _,player in pairs(Players) do
        function player:GetPlayerColors() return {},{x=0,y=0,z=1} end
    end
    Map={GetNumPlots=function() return 3 end,GetGridSize=function() return 3,1 end,
        GetPlotByIndex=function(i) return tiles[i] end,PlotDirection=function() end,
        IsWrapX=function() return false end, IsWrapY=function() return false end,
        PlotDistance=function(x,y,a,b) return math.abs(x-a) end}
    local function sweep()
        for i=1,12 do ContextPtr.tick(.25) end
    end
    C.Launch.click()
    C.Camera.click()
    westLand.known[0]=1
    ContextPtr.tick(3)
    assert(looked==westLand and C.Shot.text:find(expect("Maya spotted Russia’s border","Maya 發現 Russia領土")))
    looked=nil
    ContextPtr.tick(2.75)
    assert(not looked)
    ContextPtr.tick(.25)
    assert(looked==plot)
    C.WestMove.click();west.Row.click();C.TeamsDone.click()
    eastLand.known[1]=0
    looked=nil
    sweep()
    assert(looked~=eastLand) -- same broadcast side during peace
    local oldWar=Teams[1].IsAtWar
    Teams[1].IsAtWar=function(_,t) return t==0 end
    sweep()
    assert(looked~=eastLand) -- no replay when starting a war
    C.Camera.click()
    eastLand.known[1]=nil
    C.Camera.click()
    C.Clear.click()
    eastLand.known[1]=0
    sweep()
    assert(C.Broadcast.hidden and looked==eastLand) -- actual war overrides side
    C.Restore.click()
    peak.seen[1]=true
    sweep()
    assert(looked==peak and C.Shot.text:find(expect("Russia found Fuji","Russia 發現 富士山")))
    C.Leave.click()
    Teams[1].IsAtWar=oldWar
    Map=nil
end
-- Even with duplicate civilizations, matches use seat IDs. Test both axes.
active=2
branchCounts=allBranches
local crowded={}
for i=0,20 do
    local id=i<2 and i or i+1
    local player={}
    for k,v in pairs(p) do player[k]=v end
    player.id,player.name,player.capitalX=id,"Seat "..i,i
    player.opponents={}
    Players[id]=Players[0]
    crowded[#crowded+1]=player
end
-- Six players with two rows of policies and three rows of wonders fit
-- beside the minimap without paging, even when every card is full.
do
    local six={unpack(crowded,1,6)}
    local wrap=CHMCastTables.wrap
    CHMCastTables.wrap=function() return {"A","B","C"} end
    screenX,screenY=1920,1200
    Game.ChmObserverSnapshot=function() return {players=six,turn=60,startTurn=20} end
    Events.GameplaySetActivePlayer.fire()
    C.Launch.click()
    assert(C.WestPage.hidden and C.EastPage.hidden)
    for _,rail in ipairs({C.WestPlayers,C.EastPlayers}) do
        local last=children[rail][3]
        assert(not last.Row.hidden and last.Row.height==230 and last.Wonders.y==172)
    end
    C.Leave.click()
    screenX,screenY=2560,1440
    CHMCastTables.wrap=wrap
end
crowded[1].opponents={{id=crowded[12].id,destroyed=50,losses=20}}
crowded[7].opponents={{id=crowded[18].id,destroyed=180,losses=90}}
Game.ChmObserverSnapshot=function() return {players=crowded,turn=60,startTurn=20} end
Events.GameplaySetActivePlayer.fire()
C.Launch.click()
assert(not C.WestPage.hidden and not C.EastPage.hidden and C.WestTitle.text:find("11") and C.EastTitle.text:find("10"))
assert(#children[C.WestPlayers]==5 and lines[1].Left.text=="825" and lines[1].Right.text=="750")
topics[6].Metric.click()
assert(not C.DuelWestPage.hidden and not C.DuelEastPage.hidden)
local named=false
for _,item in ipairs(children[C.DuelGrid]) do
    if item.Name and item.Name.text:find("Seat 11") then named=true end
end
assert(named,"duplicate civilizations must be identifiable in the matrix")
assert(duel(1).Left.text=="2.50×" and duel(1).Right.text=="0.40×")
assert(duel(2).Divider.text=="-" and duel(36).Divider.text=="-")
C.DuelWestPage.click()
assert(duel(1).Divider.text=="-")
C.DuelEastPage.click()
assert(duel(1).Left.text=="2.00×" and duel(1).Right.text=="0.50×")
assert(duel(1).Row.tip:find("Seat 6") and duel(1).Row.tip:find("Seat 17"))
assert(west.Row.height==194 and west.Wonder1.text==expect("Pyramids","金字塔"))
screenX,screenY=1920,1080
ContextPtr.tick(3)
assert(C.WestPageText.text=="1/4  >")
-- On a narrow screen leave room below both rails for the combat grid.
branchCounts={}
screenX,screenY=1024,720
ContextPtr.tick(3)
assert(not C.WestPage.hidden and not C.EastPage.hidden and C.CastDeck.height<400)
topics[1].Metric.click()
C.WestPage.click()
assert(west.Nickname.text=="Seat 2")
for i=1,5 do C.WestPage.click() end
assert(west.Nickname.text=="Seat 0")
C.EastPage.click()
assert(east.Nickname.text=="Seat 13")
C.WestMove.click()
west.Row.click()
C.TeamsDone.click()
assert(lines[1].Left.text=="750" and lines[1].Right.text=="825")
C.CastCombat.click()
assert(not C.Panel.hidden and C.Heading.text==expect("Combat","戰鬥"))
assert(ContextPtr.key(KeyEvents.KeyDown,27))
render=GameViewTypes.GAMEVIEW_NONE
ContextPtr.tick(1)
assert(not topPanel.hidden and C.Broadcast.hidden)
render=1
ContextPtr.tick(1)
assert(topPanel.hidden and not C.Broadcast.hidden)
Game.ChmObserverSnapshot=function() return nil end
Events.GameplaySetActivePlayer.fire()
C.Launch.click()
assert(C.Panel.hidden)
Game.ChmObserverSnapshot=nil
Events.GameplaySetActivePlayer.fire()
assert(C.Launch.hidden and C.Panel.hidden)
print("Observer broadcast, team assignment, food and research, paired ratios, rotation, clean view, camera, rankings, city growth, economy, combat trades, opponent losses, upgrade spending, production share, focus, charts and seat changes passed",eui and "EUI" or "BNW",language)
