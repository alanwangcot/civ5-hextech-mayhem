-- Exercise only stock Civ V controls and plot methods. The live rendering
-- path uses one ReplayMap; the mock counts SetPlot calls separately.
local function control()
    local c={}
    function c:SetSizeVal(w,h) self.w,self.h=w,h end
    function c:SetOffsetVal(x,y) self.x,self.y=x,y end
    function c:SetHide(v) self.hidden=v end
    function c:IsHidden() return self.hidden end
    function c:SetToolTipString(s) self.tip=s end
    function c:RegisterCallback(k,f) assert(k==Mouse.eLClick);self.click=f end
    function c:ReprocessAnchoring() end
    function c:GetSizeY() return self.h end
    return c
end
Controls={CHMMapAtlas=control(),CHMMapPanel=control(),CHMMapFocus=control(),CHMMapHit=control(),
          Broadcast=control(),CastDeck=control()}
local C=Controls
for _,side in ipairs({"Top","Bottom","Left","Right","RuleTop","RuleBottom"}) do
    C["CHMMap"..side]=control()
    C["CHMMapDark"..side]=control()
end
local atlas,panel,reticle,hit=C.CHMMapAtlas,C.CHMMapPanel,C.CHMMapFocus,C.CHMMapHit
local width,height=2560,1440
local mx,my,active,reads,draws,resizes,focused,language=nil,nil,0,0,0,0,nil,"ZH_HANT_HK"
local dots={}
function atlas:SetMapSize(w,h,a,b)
    assert(w==80 and h==52 and a==0 and b==-1)
    resizes=resizes+1
end
function atlas:SetPlot(x,y,ground,r,g,b,a)
    assert(x>=0 and x<80 and y>=0 and y<52 and ground>=0 and ground<=6)
    assert(r>=0 and r<=1 and g>=0 and g<=1 and b>=0 and b<=1 and a==1)
    dots[y*80+x]={r,g,b}
    draws=draws+1
end
Mouse={eLClick=1}
Locale={GetCurrentLanguage=function() return {Type=language} end}
UIManager={GetScreenSizeVal=function() return width,height end,GetMousePos=function() return mx,my end}
local low,high={x=9,y=3},{x=25,y=17}
function UIManager:GetGameGridTopLeft(grid) assert(grid==0);return low end
function UIManager:GetGameGridBottomRight(grid) assert(grid==0);return high end
Game={GetActivePlayer=function() return active end}
GameInfoTypes={TERRAIN_OCEAN=6,TERRAIN_COAST=5,TERRAIN_GRASS=0,TERRAIN_PLAINS=1,
               TERRAIN_DESERT=2,TERRAIN_TUNDRA=3,TERRAIN_SNOW=4}
local function player(red,blue,minor)
    return {IsObserver=function() return false end,IsMinorCiv=function() return minor end,
        GetPlayerColors=function() return {},{x=red,y=0.3,z=blue} end}
end
Players={[0]=player(1,0),[1]=player(0,1),[22]=player(0,0,true),[2]={IsObserver=function() return true end}}
local plot={}
function plot:GetX() return self.i%80 end
function plot:GetY() return math.floor(self.i/80) end
function plot:GetOwner() return self.owner end
function plot:GetTerrainType() return self.terrain end
function plot:IsMountain() return self.mountain end
function plot:IsCity() return self.city end
function plot:GetPlotCity() return {IsCapital=function() return self.capital end} end
local plots={}
for i=0,4159 do plots[i]=setmetatable({i=i,owner=-1,terrain=6},{__index=plot}) end
plots[1].terrain=5
plots[2].terrain=2
plots[3].terrain,plots[3].mountain=0,true
for i,owner in ipairs({0,1,22,0,1,22}) do
    local p=plots[3+i]
    p.terrain,p.owner,p.city,p.capital=0,owner,i>3,i==4
end
dofile("ui/CHMObserverMap.lua")
local map=CHMObserverMap.new(function(p) focused=p end)
assert(panel.hidden and hit.tip:find("首都"))
map:update(0,true) -- No world loaded
Map={GetGridSize=function() return 80,52 end,
     GetPlotByIndex=function(i) reads=reads+1;return plots[i] end,
     GetPlot=function(x,y) return plots[y*80+x] end}
map:update(1,true)
assert(panel.hidden and reads==0 and draws==0)
active=2
map:update(0)
assert(not panel.hidden and draws==4160 and resizes==1)
assert(not reticle.hidden and reticle.x==hit.x+40 and reticle.y==hit.y+133)
assert(dots[0][3]<dots[1][3] and dots[2][1]>dots[2][3] and dots[3][3]>dots[2][3])
assert(dots[4][1]>dots[4][3] and dots[5][1]<dots[5][3])
assert(dots[6][1]<dots[9][1] and dots[7][3]<dots[8][3])
map:update(0,true)
assert(draws==4160 and resizes==1)
local before=reads
plots[5].owner,plots[7].capital,plots[8].city,plots[31].owner=0,false,false,1
local visits=0
map:update(0.25,false,function(p,i,owner)
    assert(p==plots[i] and owner==p.owner)
    visits=visits+1
end)
assert(visits==reads-before and visits>0)
assert(reads-before<350 and draws==4164)
assert(dots[5][1]==dots[4][1] and dots[7][1]>dots[8][1] and dots[7][3]>0.8)
plots[4159].owner=1
for i=1,11 do map:update(0.25) end
assert(draws==4165 and reads-before==4160)

local function click(x,y)
    mx=width-panel.x-panel.w+hit.x+(x+0.5+(y%2)*0.5)*hit.w/80.5
    my=height-panel.y-panel.h+hit.y+(51.5-y)*hit.h/52
    focused=nil
    hit.click()
end
for _,screen in ipairs({{2560,1440},{1920,1080},{1680,1050},{1600,900},{1366,768},{1280,720},{1024,720}}) do
    width,height=unpack(screen)
    for _,deck in ipairs({43,184,312,354}) do
        C.CastDeck.h=deck
        map:update(0)
        assert(panel.w+panel.x<(width-1008)/2 or panel.y>deck+14)
        local reserve=CHMObserverMap.reserve(width,deck,height)
        if panel.x==18 then
            assert(reserve>=panel.y+panel.h+8)
        else
            assert(panel.x>=18+344+8 and width-panel.x-panel.w>=18+344+8)
            assert(panel.y>deck+14 and height-panel.y-panel.h>=134)
        end
        local top=width<1200 and 134 or 102
        local room=height-top-38-math.max(reserve,width<1750 and deck+20 or 4)+4
        assert(math.floor(room/176)>=1)
        if width>=1920 then assert(panel.w==364 and panel.h==212) end
        assert(atlas.w==hit.w and atlas.h==hit.h and atlas.x==hit.x and atlas.y==hit.y)
        for _,xy in ipairs({{0,0},{0,51},{79,0},{79,51},{39,35},{39,36}}) do
            click(unpack(xy))
            assert(focused==plots[xy[2]*80+xy[1]] and not reticle.hidden)
            assert(reticle.x>=0 and reticle.y>=0 and reticle.x+reticle.w<=panel.w and reticle.y+reticle.h<=panel.h)
        end
    end
end
assert(resizes==1 and draws==4165)
assert(CHMObserverMap.reserve(2560,184)==238)
assert(CHMObserverMap.reserve(1920,408)==238)
low,high={x=0,y=43},{x=9,y=52}
map:update(0.25)
assert(not reticle.hidden and reticle.x==hit.x and reticle.y==hit.y)
local small=reticle.w
high.x=28
map:update(0.25)
assert(reticle.w>small)
assert(C.CHMMapDarkTop.w==reticle.w and C.CHMMapTop.w==reticle.w)
assert(C.CHMMapDarkLeft.h==reticle.h and C.CHMMapLeft.h==reticle.h)
assert(C.CHMMapRuleTop.w==panel.w)
low,high={x=62,y=0},{x=80,y=14}
map:update(0.25)
assert(reticle.x+reticle.w==hit.x+hit.w and reticle.y+reticle.h==hit.y+hit.h)
C.Broadcast.hidden=true
click(39,35)
assert(not focused)
C.Broadcast.hidden=false
active=0
click(39,35)
assert(not focused)
map:update(0)
assert(panel.hidden and reticle.hidden)
active=2
map:update(0)
assert(resizes==2 and draws==8325)
map:reset()
click(39,35)
assert(panel.hidden and not focused)
language="EN_US"
map=CHMObserverMap.new(function() end)
assert(hit.tip:find("capitals"))
print("Observer minimap passed: observer access, live map, cached drawing, focus and 7 screen sizes")
