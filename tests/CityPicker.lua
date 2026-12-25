-- Exercise the live city list using the stock or EUI instance pool.
local game=assert(os.getenv("CHM_UI_TEST_GAME"))
local eui=os.getenv("CHM_UI_TEST_EUI")
local zh=(os.getenv("CHM_UI_TEST_LANG") or "EN_US"):upper()=="ZH_HANT_HK"
local function L(en,tc) return zh and tc or en end
local file=assert(io.open("ui/CHMObserver.xml","rb"))
local xml=file:read("*a")
file:close()
local function control(parent)
    local c={scroll=0,parent=parent}
    function c:SetHide(v) self.hidden=v end
    function c:SetText(v) assert(type(v)=="string");self.text=v end
    function c:SetToolTipString(v) self.tip=v end
    function c:ChangeParent(p) self.parent=p end
    function c:RegisterCallback(key,f) self.click=f end
    function c:CalculateSize() end
    function c:ReprocessAnchoring() end
    function c:CalculateInternalSize() end
    function c:SetScrollValue(v) self.scroll=v end
    function c:GetScrollValue() return self.scroll end
    return c
end
local function build(t,s,parent)
    for id in s:gmatch(' ID="([^"]+)"') do t[id]=control(parent) end
end
local templates,children={},{}
xml=xml:gsub('<Instance Name="([^"]+)">(.-)</Instance>',function(id,s) templates[id]=s;return "" end)
Controls={}
local C=Controls
build(C,xml)
ContextPtr={GetID=function() return "CHMObserver" end}
function ContextPtr:BuildInstanceForControl(id,t,parent)
    build(t,assert(templates[id],id),parent)
    children[parent]=children[parent] or {}
    table.insert(children[parent],t)
end
local function rows(stack)
    local result={}
    for _,r in ipairs(children[stack] or {}) do
        if r.Row.parent==stack and not r.Row.hidden then table.insert(result,r) end
    end
    return result
end
local function cities() return rows(C.CHMCPCities) end
local function filters() return rows(C.CHMCPFilters) end
function TruncateString(label,width,s) label:SetText(s) end
function CivIconHookup(id,size,crest,bg,shadow)
    assert(size==32 and bg and shadow)
    crest.player=id
end
Mouse={eLClick=1}
function include(lib) dofile((eui and eui.."/zEUI/" or game.."/Assets/UI/")..lib..".lua") end
include("InstanceManager")
dofile("ui/CHMCityPicker.lua")

local function city(id,name,pop,capital)
    return {id=id,name=name,pop=pop,capital=capital or false,x=id,y=5,turn=id,
        GetID=function(c) return c.id end,GetName=function(c) return c.name end,
        GetX=function(c) return c.x end,GetY=function(c) return c.y end,
        IsCapital=function(c) return c.capital end,GetPopulation=function(c) return c.pop end,
        GetGameTurnFounded=function(c) return c.turn end}
end
local reads=0
local function player(name,minor)
    return {list={},alive=true,IsAlive=function(p) return p.alive end,
        IsObserver=function(p) return p.observer or false end,IsMinorCiv=function() return minor end,
        GetNickName=function() return "" end,GetCivilizationShortDescription=function() return name end,
        Cities=function(p)
            reads=reads+1
            local n=0
            return function() n=n+1;return p.list[n] end
        end,
        GetCityByID=function(p,id)
            for _,c in ipairs(p.list) do if c.id==id then return c end end
        end}
end
GameDefines={MAX_CIV_PLAYERS=6}
Players={[0]=player("Rome",false),player("China",false),player("Spectator",false),
         player("Defeated",false),player("Geneva",true),player("Manila",true),player("Barbarian",false)}
Players[2].observer=true
Players[3].alive=false
for _,id in ipairs({2,3,6}) do Players[id].list={city(1,"Exclude",12,true)} end
local jumps,closed={},false
local picker=CHMCityPicker.new(L,function(p,c) jumps[#jumps+1]={p,c} end,function() closed=true end)
picker:refresh()
assert(reads==0 and not picker:isOpen())
picker:show()
assert(C.CHMCPTitle.text==L("Find a city","定位城市") and not C.CHMCPEmpty.hidden)
assert(#cities()==0 and #filters()==0 and reads==4)
Players[0].list={city(4,"R4",5),city(1,"R1",1,true),city(3,"R3",5),city(2,"R2",8)}
Players[1].list={city(1,"C1",10,true),city(2,"C2",11)}
Players[4].list={city(1,"G",4,true)}
Players[5].list={city(1,"M",6,true)}
picker:refresh()
local r=cities()
assert(#r==8 and #filters()==4 and filters()[1].Count.text=="4")
for i,label in ipairs({"R1","C1","G","M","R2","R3","R4","C2"}) do
    assert(r[i].City.text==(i<=4 and "[ICON_CAPITAL] " or "")..label)
end
r[2].Row.click()
assert(jumps[1][1]==1 and jumps[1][2]==1)
C.CHMCPMinor.click()
assert(#cities()==2 and cities()[1].Civ.text=="Geneva")
filters()[4].Row.click()
cities()[1].Row.click()
assert(#cities()==1 and jumps[2][1]==5)
filters()[1].Row.click()
C.CHMCPFilterScroll.scroll=0.4
C.CHMCPCityScroll.scroll=0.7
local stable=cities()[1].Row.click
picker:refresh()
assert(cities()[1].Row.click==stable)
Players[0].list[1].pop=12
picker:refresh()
assert(cities()[2].City.text=="R4" and C.CHMCPFilterScroll.scroll==0.4 and C.CHMCPCityScroll.scroll==0.7)
-- A city vanished before the next periodic scan and its former ID was reused.
local stale=cities()[2].Row.click
Players[0].list[1].turn=87
Players[0].list[1].name="Refounded"
stale()
assert(#jumps==2 and cities()[2].City.text=="Refounded")
table.remove(Players[0].list,1)
cities()[2].Row.click()
assert(#jumps==2 and #cities()==3)
Players[0].list={}
picker:refresh()
assert(not C.CHMCPAllMark.hidden and #cities()==4 and C.CHMCPCityScroll.scroll==0)
C.CHMCPClose.click()
assert(closed)
picker:hide()
local before=reads
picker:refresh()
cities()[1].Row.click()
assert(#jumps==2 and reads==before)
picker:reset()
picker:show()
assert(picker:isOpen() and C.CHMCPFilterScroll.scroll==0 and #filters()==3)
-- Ownership and capital changes must be visible without reopening the drawer.
local oldCapital=cities()[1].Row.click
local captured=table.remove(Players[1].list,1)
captured.capital=false
Players[1].list[1].capital=true
captured.id=12
Players[4].list[2]=captured
oldCapital()
assert(#jumps==2 and cities()[1].City.text=="[ICON_CAPITAL] C2")
assert(cities()[4].City.text=="C1" and cities()[4].Civ.text=="Geneva")
cities()[4].Row.click()
assert(jumps[3][1]==4 and jumps[3][2]==12)
for i=3,52 do table.insert(Players[1].list,city(i,"C"..i,i)) end
picker:refresh()
filters()[1].Row.click()
assert(#cities()==51 and cities()[2].Pop.text=="52")
C.CHMCPCityScroll.scroll=0.8
table.remove(Players[1].list)
picker:refresh()
assert(#cities()==50 and cities()[2].Pop.text=="51" and C.CHMCPCityScroll.scroll==0.8)
print("Live city picker, capital order, filters, city-states, population and stale clicks passed",eui and "EUI" or "BNW",L("EN","繁中"))
