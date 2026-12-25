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
    function c:SetText(v) assert(type(v)=="string");self.text=v end
    function c:SetToolTipString(v) assert(type(v)=="string");self.tip=v end
    function c:SetTexture(v) self.texture=v end
    function c:SetTextureOffsetVal(x,y) assert(x>=0 and y>=0) end
    function c:SetColor(v) assert(v) end
    function c:SetHide(h) self.hidden=h end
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
    function c:SetColorVal(r,g,b,a) assert(r and g and b and a) end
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
function ContextPtr:SetUpdate(fn) self.tick=fn end
function ContextPtr:BuildInstanceForControl(key,target,parent)
    build(target,assert(templates[key],key))
    children[parent]=children[parent] or {}
    table.insert(children[parent],target)
end

Mouse={eLClick=1}
local function event()
    local t={}
    function t.Add(fn) t.fire=fn end
    return t
end
Events={GameplaySetActivePlayer=event(),NewGameTurn=event(),LoadScreenClose=event(),
        AfterModsActivate=event(),AfterModsDeactivate=event()}
local translated={Mining="採礦業",Ancient="遠古時代",Archer="弓箭手",Library="圖書館",Maya="馬雅",
                  Russia="俄國",Taoism="道教",Goddess="狩獵女神",ScienceHistory="每回合科技值"}
Locale={ConvertTextKey=function(k) return zh and translated[k] or k end,
        GetCurrentLanguage=function() return {Type=language} end,
        Length=string.len,Substring=string.sub}
function include(lib)
    if lib=="FLuaVector" then return end
    if eui and (lib=="InstanceManager" or lib=="StackInstanceManager" or lib=="IconHookup" or lib=="IconSupport") then
        dofile(eui.."/zEUI/"..lib..".lua")
    else dofile(game.."/Assets/UI/"..lib..".lua") end
end
LuaEvents={PopupTypesForCHMObserver=event(),QuerySerialEventGameMessagePopup=function() end}
GameDefines={MAX_MAJOR_CIVS=22}
PreGame={GetCivilization=function(id) return id end,GetCivilizationColor=function() return 0 end}
Color=function(r,g,b,a) return {x=r,y=g,z=b,w=a} end
InStrategicView=function() return false end

local function info(title)
    return {[0]={ID=0,Description=title,IconAtlas="Atlas",PortraitIndex=0,Era=0,GridX=1,Cost=20}}
end
GameInfo={Technologies=info("Mining"),Eras=info("Ancient"),Units=info("Archer"),Buildings=info("Library"),
          Civilizations=info("Maya"),Religions=info("Taoism"),Beliefs=info("Goddess"),ReplayDataSets={REPLAYDATASET_SCIENCEPERTURN={Description="ScienceHistory"}}}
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
UI={LookAt=function(p) looked=p end,IsCityScreenUp=function() return cityUp end}
local replay={REPLAYDATASET_SCIENCEPERTURN={[0]=7,[1]=8,[2]=14}}
Players={
    [0]={IsObserver=function() return false end,GetReplayData=function() return replay end,
         GetCityByID=function(_,id) assert(id==7);return {Plot=function() return "city" end} end,
         GetUnitByID=function(_,id) assert(id==8);return {GetPlot=function() return "unit" end} end},
    [1]={IsObserver=function() return false end,GetReplayData=function() return replay end},
    [2]={IsObserver=function() return true end},
}
local p={id=0,civ=0,name="A",alive=true,techs={0},science=75,research=0,researchProgress=5,researchCost=20,
    cities={{id=7,name="Capital",capital=true,population=6,production=13,kind="unit",item=0,progress=12,
             cost=39,surplus=4,growthTurns=5,foodStored=10,foodNeeded=30}},
    gold=123,gpt=-2.5,faith=91,fpt=3,pantheon=0,religion=0,religionName="",prophets=1,beliefs={0},
    units={{id=8,type=0,hp=40,maxHp=100,strength=5.6,ranged=9.6,value=39}},
    greatPeople={{type=0,city=7,points=44,rate=4,threshold=100,turns=14}},
    militaryProduction=100,otherProduction=300,damage=125,destroyed=80,kills=1,goldSpent=150,faithSpent=100,
    received=75,losses=50,lost=2,deficitLosses=10,deficitLost=1,upgradeGold=0,upgrades=0,
    opponents={{id=1,damage=125,received=75,kills=1,lost=1,destroyed=80,losses=40}},
    purchases={{event="faith",turn=9,amount=100,item=0,kind="unit",city=7},
               {event="gold",turn=6,amount=150,item=0,kind="building",city=7}}}
local q={id=1,civ=1,name="B",alive=true,techs={},science=24,research=-1,cities={},
         gold=900,gpt=0,faith=0,fpt=0,pantheon=-1,religion=-1,religionName="",prophets=0,beliefs={},
         units={},greatPeople={},militaryProduction=0,otherProduction=0,damage=0,destroyed=0,kills=0,
         received=0,losses=0,lost=0,deficitLosses=0,deficitLost=0,upgradeGold=0,upgrades=0,opponents={},
         goldSpent=0,faithSpent=0,purchases={}}
Game={GetActivePlayer=function() return active end,ChmObserverSnapshot=function()
    assert(active==2,"a non-observer requested other players' data")
    reads=reads+1
    return {turn=turn,startTurn=4,players={p,q}}
end}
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
local rank=children[C.Ranks][1]
assert(rank.CrestBG.texture=="32.dds")
assert(C.Heading.text==expect("World standings","各國概況"))
assert(C.Turn.text==expect("Turn 11","第 11 回合"))
assert(not C.Panel.hidden and rank.Civ.text==expect("Maya","馬雅") and rank.Value8.text=="25%")
children[C.SortStack][3].Metric.click()
assert(rank.Player.text=="B")
children[C.SortStack][1].Metric.click()
rank.Row.click()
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
C.Launch.click()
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
assert(looked=="city" and C.Panel.hidden)
C.Launch.click()
C.History.click()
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
C.Launch.click()
cityUp=true
ContextPtr.tick(0.5)
assert(C.Panel.hidden and C.Launch.hidden)
cityUp=false
ContextPtr.tick(0.5)
C.Launch.click()
active=0
local previous=reads
Events.GameplaySetActivePlayer.fire()
rank.Row.click()
C.Combat.click()
assert(C.Panel.hidden and C.Launch.hidden and reads==previous)
active=2
ContextPtr.tick(1)
assert(not C.Launch.hidden)
C.Launch.click()
active=0
ContextPtr.tick(1)
assert(C.Launch.hidden and C.Panel.hidden and reads==previous+1)
active=2
Game.ChmObserverSnapshot=function() return nil end
Events.GameplaySetActivePlayer.fire()
C.Launch.click()
assert(C.Panel.hidden)
Game.ChmObserverSnapshot=nil
Events.GameplaySetActivePlayer.fire()
assert(C.Launch.hidden and C.Panel.hidden)
print("Observer-only rankings, city growth, economy, combat trades, opponent losses, upgrade spending, production share, focus, charts and seat changes passed",eui and "EUI" or "BNW",language)
