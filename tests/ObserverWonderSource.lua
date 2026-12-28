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
s.constructed(stock)
assert(not s.card(stock) and not s.name(nil,L) and loads==0)

local history={{player=0,action="pick",turn=60,card=71}}
Game.ChmGetHistory=function() return history end
local ordinary=completed(3)
s.constructed(ordinary)
assert(not s.card(ordinary)) -- Older CHM builds have no project detail.

-- The charge was spent earlier. Only the original owner, city and wonder match.
local paidCity=5
Game.ChmGetDetail=function(owner,card,building)
    assert(card==71)
    if owner==0 and building==4 then return paidCity end
end
local simultaneous=completed(1)
s.constructed(simultaneous)
assert(not s.card(simultaneous))
for key,value in pairs({owner=1,cityID=6,building=3,gold=true,faith=true}) do
    local other=completed(4)
    other[key]=value
    s.constructed(other)
    assert(not s.card(other))
end
local rushed=completed(4)
s.constructed(rushed)
paidCity=nil -- Native state may change before a queued toast is shown.
assert(s.card(rushed)==71)
local lost=completed(4)
s.constructed(lost)
assert(not s.card(lost))

-- Only the free copy belongs to P32. The granted wall may be deferred
-- until the player's first city. P42 needs a direct grant this elapsed turn.
local wall=completed(1)
wall.constructed,wall.freeCopy=false,true
history[2]={player=0,action="bonus",card=152,turn=50}
assert(s.card(wall)==152 and not s.card(simultaneous))
local palace=completed(2)
palace.constructed=false
history[3]={player=0,action="deal",card=162,turn=80}
assert(not s.card(palace))
history[3].action="auto"
assert(s.card(palace)==162 and not s.card(completed(2)))
history[3].turn=79
assert(not s.card(palace))
Game.ChmGetDevGrants=function(owner) return {{player=owner,card=162,turn=80}} end
assert(s.card(palace)==162)
assert(loads==0)
assert(s.name(71,L)==L("Gilded Hammers","鈔能力"))
assert(s.name(152,L)==L("The Great Wall Never Falls","萬里長城永不倒"))
assert(s.name(162,L)==L("Atop the Forbidden City","紫禁之巔") and loads==1)
print("Observer wonder source: BNW, P11 project identity, P32 free copy, P42 direct grant and localized titles passed.")
