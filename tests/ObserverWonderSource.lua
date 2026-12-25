-- Wonder provenance is local UI data. Stock BNW does not load CHM or
-- make any calls to its player, history or command bindings.
local zh=os.getenv("CHM_UI_TEST_LANG")=="ZH_HANT_HK"
local function L(en,tw) return zh and tw or en end
local loads=0
function include(lib)
    assert(lib==L("CHM_English","CHM_TraditionalChinese"))
    loads=loads+1
    local dir=os.getenv("CHM_UI_TEST_CATALOG")
    if dir and dir~="" then return dofile(dir.."/"..lib..".lua") end
    CHMCardCatalog={[71]={code="P11"},[152]={code="P32"},[162]={code="P42"}}
    CHMStrings={TXT_KEY_CHM_P11_NAME=L("Gilded Hammers","鈔能力"),
        TXT_KEY_CHM_P32_NAME=L("The Great Wall Never Falls","萬里長城永不倒"),
        TXT_KEY_CHM_P42_NAME=L("Atop the Forbidden City","紫禁之巔")}
end
Game={GetGameSpeedType=function() return 0 end}
GameInfo={GameSpeeds={[0]={ResearchPercent=67,TrainPercent=67}},
    Buildings={[1]={Type="BUILDING_GREAT_WALL"},[2]={Type="BUILDING_FORBIDDEN_PALACE"},
        [3]={Type="BUILDING_PYRAMID"},[4]={Type="BUILDING_ORACLE"}}}
dofile("ui/CHMObserverWonderSource.lua")
local s=CHMObserverWonderSource
local function completed(id)
    return {owner=0,turn=150,elapsed=80,cityID=5,building=id,constructed=true,gold=false,faith=false}
end
local stock=completed(3)
s.reset()
s.sample()
s.constructed(stock)
assert(not s.card(nil,stock) and not s.name(nil,L) and loads==0)

GameDefines={MAX_MAJOR_CIVS=5}
Players={}
for id=0,3 do
    Players[id]={IsAlive=function() return id~=2 end, IsObserver=function() return id==3 end}
end
local charges={[0]=1,[1]=1}
local history={{player=0,action="pick",turn=60,card=71},{player=1,action="auto",turn=70,card=71}}
Game.ChmGetHistory=function() return history end
Game.ChmGetRemaining=function(id,card)
    assert(card==71 and id<=1)
    return charges[id]
end
s.sample()
local ordinary=completed(3)
s.constructed(ordinary)
assert(not s.card(nil,ordinary)) -- Owning P11 does not prove it was used.
charges[0]=0
local rushed=completed(4)
s.constructed(rushed)
s.sample()
assert(s.card(nil,rushed)==71)
local simultaneous=completed(1)
s.constructed(simultaneous)
assert(not s.card(nil,simultaneous))
-- A revoked card also loses its charge. A load must forget all old charges.
history[2],charges[1]=nil,0
local rival=completed(4)
rival.owner=1
s.constructed(rival)
assert(not s.card(nil,rival))
charges[0]=1
s.sample()
s.reset()
charges[0]=0
s.constructed(ordinary)
assert(not s.card(nil,ordinary))

-- A native transaction matches all of owner, city, turn and building.
local cost={kind="building",event="gold",label="Rush wonder",turn=150,city=5,item=3}
local p={id=0,purchases={cost}}
assert(s.card(p,ordinary)==71)
for key,v in pairs({turn=149,city=6,item=4,kind="unit",label="purchase"}) do
    local old=cost[key]
    cost[key]=v
    assert(not s.card(p,ordinary))
    cost[key]=old
end
p.id=1
assert(not s.card(p,ordinary))

-- Only the free copy belongs to P32. The granted wall may be deferred
-- until the player's first city. P42 needs a direct grant this elapsed turn.
local wall=completed(1)
wall.constructed,wall.freeCopy=false,true
history[2]={player=0,action="bonus",card=152,turn=50}
assert(s.card(nil,wall)==152 and not s.card(nil,simultaneous))
local palace=completed(2)
palace.constructed=false
history[3]={player=0,action="deal",card=162,turn=80}
assert(not s.card(nil,palace))
history[3].action="auto"
assert(s.card(nil,palace)==162 and not s.card(nil,completed(2)))
history[3].turn=79
assert(not s.card(nil,palace))
Game.ChmGetDevGrants=function(owner) return {{player=owner,card=162,turn=80}} end
assert(s.card(nil,palace)==162)
assert(loads==0)
assert(s.name(71,L)==L("Gilded Hammers","鈔能力"))
assert(s.name(152,L)==L("The Great Wall Never Falls","萬里長城永不倒"))
assert(s.name(162,L)==L("Atop the Forbidden City","紫禁之巔") and loads==1)
print("Observer wonder source: BNW, P11 charges and ledger, P32 free copy, P42 direct grant and localized titles passed.")
