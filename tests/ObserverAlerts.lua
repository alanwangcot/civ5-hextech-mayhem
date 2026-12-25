local zh=(os.getenv("CHM_UI_TEST_LANG") or "en_US"):upper()=="ZH_HANT_HK"
local function L(en,tw) return zh and tw or en end
local cards={
    [88]={"P28","Chronoshift","超時空傳送",12},
    [268]={"S68","Levy Military","徵召城邦軍隊",6},
    [322]={"S124","Bandit Patron","養寇自重",10},
    [477]={"G77","1v1 Me","有種來單挑",1},
    [664]={"P64","Iron Curtain Device","鐵幕降臨",0},
    [670]={"P70","Flip the Table","掀桌啦！",2},
}
local loads=0
function include(lib)
    assert(lib==L("CHM_English","CHM_TraditionalChinese"))
    loads=loads+1
    local dir=os.getenv("CHM_UI_TEST_CATALOG")
    if dir and dir~="" then return dofile(dir.."/"..lib..".lua") end
    CHMCardCatalog,CHMStrings={},{}
    for id,row in pairs(cards) do
        CHMCardCatalog[id]={code=row[1],cell=row[4],texture="art.dds"}
        CHMStrings["TXT_KEY_CHM_"..row[1].."_NAME"]=L(row[2],row[3])
    end
end

local shown,queue=false,{}
local function visible() return shown end
local function emit(e) queue[#queue+1]=e end
Game={GetGameSpeedType=function() return 0 end}
GameInfo={GameSpeeds={[0]={ResearchPercent=67,TrainPercent=67}}}
dofile("ui/CHMObserverAlerts.lua")
-- An unmodified BNW install has neither the hook nor the catalog.
CHMObserverAlerts.listen(visible,emit)
assert(loads==0 and #queue==0)

local activate
GameEvents={ChmAugmentActivated={Add=function(callback) activate=callback end}}
Game.ChmGetHistory=function() error("an alert must never replay previous uses") end
Game.GetGameTurn=function() return 79 end
Game.ChmGetIronCurtain=function(owner)
    assert(owner==1 and shown)
    return {shielded={10,11},marked={}}
end
Game.ChmGetDetail=function(owner,card,field)
    assert(owner==1 and shown and card==88 and field==1)
    return 81
end
Map={GetPlotByIndex=function(index)
    assert(index==127)
    return {GetX=function() return 45 end,GetY=function() return 7 end}
end}
CHMObserverAlerts.listen(visible,emit)
activate(1,664,-1)
assert(#queue==0 and loads==0)
shown=true
for _,id in ipairs({88,664,670,322,268,477}) do
    activate(1,id,(id==88 or id==322) and 127 or -1)
end
assert(#queue==6)
shown=false
activate(1,88,127)
assert(#queue==6)
Game.GetGameTurn=function() return 80 end
local image={}
function image:SetTexture(texture) self.texture=texture end
function image:SetTextureSizeVal(w,h) assert(w==128 and h==128) end
function image:SetTextureOffsetVal(x,y) self.x,self.y=x,y end
for i,e in ipairs(queue) do
    assert(e.owner==1 and e.turn==79)
    local row=cards[e.card]
    local owner=L("Korea","朝鮮")
    local title,detail=CHMObserverAlerts.describe(e,L,owner)
    assert(title==owner.."  ·  "..L(row[2],row[3]),title)
    assert(detail~="" and not detail:find("TXT_KEY_"))
    if i==1 or i==4 then assert(detail:find("(45, 7)",1,true)) end
    if i==1 then assert(detail:find("81")) end
    if i==2 then assert(detail:find("2")) end
    CHMObserverAlerts.icon(e,image)
    assert(image.texture==CHMCardCatalog[e.card].texture)
    assert(image.x==row[4]%5*128 and image.y==math.floor(row[4]/5)*128)
end
assert(loads==1)
print("Observer public augment alerts and card art passed",zh and "Traditional Chinese" or "English")
