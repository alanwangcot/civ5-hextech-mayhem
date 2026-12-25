-- Lua 5.1. The isolated observer tests also run without a game install.
local zh=(os.getenv("CHM_UI_TEST_LANG") or "en_US"):upper()=="ZH_HANT_HK"
local function L(en,tc) return zh and tc or en end
local function control()
    local c={}
    function c:SetText(v) assert(type(v)=="string"); self.text=v end
    function c:SetToolTipString(v) self.tip=v end
    function c:SetColor(v,k) assert(v.x and v.y and v.z and v.w and k==0); self.color=v end
    function c:SetHide(v) self.hidden=v end
    function c:SetAlpha(v) self.alpha=v end
    function c:SetOffsetVal(x,y) self.x,self.y=x,y end
    function c:SetSizeVal(x,y) self.w,self.h=x,y end
    function c:SetFontByName(v) end
    function c:CalculateSize() end
    function c:ReprocessAnchoring() end
    function c:RegisterCallback(k,f) self.click=f end
    return c
end
local f=assert(io.open("ui/CHMObserver.xml","rb"))
local xml=f:read("*a")
f:close()
local templates={}
xml=xml:gsub('<Instance Name="([^"]+)">(.-)</Instance>',function(name,body)
    templates[name]=body
    return ""
end)
local function controls(name,target)
    local t=target or {}
    local body=name and assert(templates[name],name) or xml
    for kind,id in body:gmatch('<(%w+)[^>]- ID="([^"]+)"') do
        local c=control()
        -- BNW labels expose SetColor, not the Box-only SetColorVal.
        if kind=="Box" then
            function c:SetColorVal(r,g,b,a) assert(a==1) end
        end
        t[id]=c
    end
    return t
end
Mouse={eLClick=1}
function Color(r,g,b,a) return {x=r,y=g,z=b,w=a} end
function CivIconHookup(...) end
function TruncateString(c,width,text) assert(width>0);c:SetText(text) end
local screen=1440
UIManager={GetScreenSizeVal=function() return 2560,screen end}
local rows,instances,topics={},{}
InstanceManager={}
function InstanceManager:new(key)
    local pool={n=0}
    instances[key]=pool
    function pool:ResetInstances() self.n=0 end
    function pool:GetInstance()
        self.n=self.n+1
        self[self.n]=self[self.n] or controls(key)
        return self[self.n]
    end
    return pool
end
ContextPtr={}
function ContextPtr:BuildInstanceForControl(key,c)
    assert(key=="CHMCasterCompare")
    controls(key,c)
    rows[#rows+1]=c
end

local loaded=0
GameInfo={GameSpeeds={[0]={ResearchPercent=67,TrainPercent=67}},Units={UNIT_A={Description="Unit A"}}}
Game={GetGameSpeedType=function() return 0 end}
Locale={ConvertTextKey=function(s) return s end}
function include(lib)
    if lib=="FLuaVector" then return end
    assert(Game.ChmGetHistory,"base game tried to load CHM")
    if lib=="CHMObserverAugments" then return dofile("ui/CHMObserverAugments.lua") end
    assert(lib==L("CHM_English","CHM_TraditionalChinese"))
    loaded=loaded+1
    local dir=os.getenv("CHM_UI_TEST_CATALOG")
    if dir then return dofile(dir.."/"..lib..".lua") end
    CHMCardCatalog={[1]={code="S01"},[56]={code="G26"},[61]={code="P01"},[40]={code="G10"}}
    CHMStrings={TXT_KEY_CHM_TIER_SILVER="Silver",TXT_KEY_CHM_TIER_GOLD="Gold",
        TXT_KEY_CHM_TIER_PRISMATIC="Prism",TXT_KEY_CHM_S01_NAME="Referral",
        TXT_KEY_CHM_S01_DETAIL_R3="Discount",TXT_KEY_CHM_G26_NAME="Prize",
        TXT_KEY_CHM_G26_PREVIEW="Gain {1_Prize}",TXT_KEY_CHM_G26_GOLD_R2="116 Gold",
        TXT_KEY_CHM_P01_NAME="Starter",TXT_KEY_CHM_P01_DETAIL_R1="Found a city",
        TXT_KEY_CHM_G10_NAME="Archers",TXT_KEY_CHM_G10_PREVIEW_R2="Receive {1_Unit}"}
end
local helpers={
    number=function(n) return n==nil and "-" or tostring(n) end,
    sign=tostring,tradeText=function() return "2x" end,turnLabel=function(n) return "T"..n end,
    civ=function(p) return "Civ "..p.id end,
    bar=function(c,n) c.fill=n end,inspect=function() error("wrong player tab") end,
    metric=function(stack,w,h,names,selectTopic)
        assert((w+1)*#names<=840)
        topics={}
        for i,t in ipairs(names) do
            local v=controls("CHMObserverMetric")
            v.Metric.click=function() selectTopic(i) end
            v.Caption:SetText(t[2])
            topics[i]=v
        end
        return topics
    end}
Players,Teams={},{}
local data={players={},turn=56,limited=true}
for i=0,9 do
    Players[i]={GetTeam=function() return i end}
    Teams[i]={GetAtWarCount=function() return 0 end}
    data.players[i+1]={id=i,alive=true,capitalX=i,civ=i,name="Seat "..i,food=10,science=9,
        cities={},techs={},population=1,units={},greatPeople={},values={0,1,0,0,2,0,3},gpt=1,
        kills=2,destroyed=4,losses=2,upgradeGold=5,prophets=1,militaryProduction=5,otherProduction=5,
        opponents={{id=i+5,destroyed=4,losses=2}}}
end
local function setup()
    rows={}
    Controls=controls()
    local hud=CHMBroadcast.new(L,helpers)
    hud:render(data)
    return hud,Controls
end
dofile("ui/CHMBroadcast.lua")
local hud,c=setup()
assert(#topics==7 and c.WestKills.text=="[ICON_WAR] -")
for i=3,6 do
    topics[i].Metric.click()
    assert(rows[3].Left.text=="-" and rows[3].LeftBar.fill==0)
end
assert(c.Duels.hidden and rows[1].Left.text=="-")
data.combat,data.upgrades=true,true
hud:render(data)
assert(not c.Duels.hidden and c.WestKills.text=="[ICON_WAR] 10")
assert(rows[1].Left.text=="20" and rows[3].Left.text=="2x")
assert(topics[6].Metric.tip:find(L("session","本次")))
topics[3].Metric.click()
assert(rows[3].Left.text=="25" and topics[3].Metric.tip:find(L("session","本次")))
data.currentProduction,data.prophets=true,true
hud:render(data)
topics[4].Metric.click()
assert(rows[3].Left.text=="5")
topics[5].Metric.click()
assert(rows[3].Left.text=="50%" and rows[3].Metric.text==L("Military now","本回合軍備佔比"))
data.currentProduction=nil
hud:reset()
assert(loaded==0)

local history={
    {player=0,card=1,tier=0,round=1,action="deal"},
    {player=0,card=1,tier=0,round=1,action="reroll"},
    {player=0,card=1,tier=0,round=1,powerRound=3,turn=12,action="pick"},
    {player=0,card=56,tier=1,round=2,prize=1,turn=25,action="auto"},
    {player=0,card=61,tier=2,round=1,turn=30,action="bonus"},
    {player=0,card=40,tier=1,round=2,unit="UNIT_A",turn=32,action="pick"},
}
local reads=0
Game.ChmGetHistory=function() reads=reads+1;return history end
data.limited=nil
hud,c=setup()
assert(#topics==8 and reads==0 and loaded==0)
hud:tick(70)
assert(not topics[8].Selected.hidden and c.CastRows.hidden and c.Duels.hidden)
assert(not c.CastAugments.hidden and reads==1 and loaded==1)
local picks=instances.CHMCasterAugment
local players=instances.CHMCasterAugmentPlayer
assert(players.n==8 and c.CastDeck.h==504 and picks.n==11)
assert(players[1].Player.text=="Seat 0" and players[6].Player.text=="Seat 5")
assert(players[1].Civilization.color.x~=players[6].Civilization.color.x)
assert(picks[1].Name.text==CHMStrings.TXT_KEY_CHM_S01_NAME and picks[1].Round.text:find("R1"))
assert(picks[1].Row.tip:find(CHMStrings.TXT_KEY_CHM_S01_DETAIL_R3,1,true))
assert(picks[2].Row.tip:find("116") and not picks[2].Row.tip:find("{1_"))
assert(picks[3].Round.text:find(L("Bonus","額外")) and picks[4].Row.tip:find("Unit A"))
assert(picks[1].Name.color.x~=picks[2].Name.color.x and picks[3].Name.color.z==1)
assert(c.AugmentPicksPage.hidden and not c.AugmentPlayersPage.hidden)
hud:tick(10)
assert(c.CastAugments.hidden and not topics[1].Selected.hidden and not c.CastRows.hidden)
topics[8].Metric.click()
c.AugmentPlayersPage.click()
assert(not hud.rotate and players.n==2 and players[1].Player.text=="Seat 8")
c.AugmentPlayersPage.click()
Game.ChmGetDevGrants=function(id)
    if id==0 then return {{player=0,card=61,tier=2,round=1}} end
    return {}
end
for i=1,4 do history[#history+1]=history[3] end
hud:render(data)
assert(not c.AugmentPicksPage.hidden and picks[8].Row.x+picks[8].Row.w<=996)
c.AugmentPicksPage.click()
assert(picks[1].Round.text:find(L("Dev","測試")) and picks[1].Name.text==CHMStrings.TXT_KEY_CHM_P01_NAME)
Game.ChmGetDevGrants=nil
history={}
screen=720
hud:render(data)
assert(c.AugmentPicksPage.hidden and players.n==4 and c.CastDeck.h==312)
assert(picks[1].Row.tip=="" and picks[1].Name.text==L("No picks yet","尚未選取符文"))
instances.CHMCasterPlayer[5].Row.click()
assert(players[1].Player.text=="Seat 8")
data.players[1].capitalX=-1
hud:render(data)
assert(c.CastAugments.hidden and c.CastDeck.h==43)
assert(loaded==1)
print("Observer augments, paging, optional public ledger, BNW label colors and limited telemetry passed.")
