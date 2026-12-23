-- Run the installed BNW/EUI renderer against a small technology tree.
local game, eui = os.getenv("CHM_UI_TEST_GAME"), os.getenv("CHM_UI_TEST_EUI")
local path = eui and eui.."/ToolTips/TechButtonInclude.lua" or
    game.."/Assets/DLC/Expansion2/UI/InGame/TechTree/TechButtonInclude.lua"
local file = io.open(path, "rb")
if not file then
    print("Tech button renderer not in package fixture")
    return
end
local source = file:read("*a")
file:close()
local owned, swaps, open = {}, {}
local function noop() end
include, MouseOverStrategicViewResource = noop, noop
Game = {GetActiveLeague=noop, GetReligionName=noop,
    ChmLoadTechButtons=function(useEui)
        assert(useEui == (eui ~= nil))
        return loadstring("local GameInfo, GameInfoCache = ...\n"..source)
    end,
    ChmHasAugment=function(id) return owned[id] or false end,
    ChmTechOverrides=function()
        local result = {}
        for k,v in pairs(swaps) do result[k]=v end
        return result
    end}
Locale = {GetCurrentLanguage=function() return {Type=os.getenv("CHM_UI_TEST_LANG")} end,
    ConvertTextKey=function(k) return k end}
Mouse = {eRClick=2}
Events = {SerialEventGameMessagePopupShown={Add=function(f) open=f end},
    SearchForPediaEntry={Call=noop}}
LuaEvents = {TechButtonTooltip={Call=noop}}
OrderTypes = {ORDER_TRAIN=0,ORDER_CONSTRUCT=1,ORDER_CREATE=2,ORDER_MAINTAIN=3}
Controls = {TechTreeScrollPanel={}}
local function button()
    return setmetatable({
        SetHide=function(b,v) b.hidden=v end,
        ChangeParent=function(b,v) b.parent=v end,
        SetOffsetVal=function(b,x,y) b.x,b.y=x,y end,
        SetTextureOffset=function(b,id) b.icon=id end,
        SetToolTipString=function(b,text) b.help=text end,
        SetVoid2=function(b,id) b.void=id end,
        RegisterCallback=function(b,event,cb) b[event]=cb end,
        ClearCallback=function(b,event) b[event]=nil end,
    }, {__index=function() return noop end})
end
-- Stock BNW builds techs while InGame is loading. EUI draws on first open.
local inGameReady = eui ~= nil
ContextPtr={LookUpControl=function(_,path)
    assert(path=="/InGame")
    if not inGameReady then return nil end
    return {BuildInstanceForControl=function(_,name,slots,parent)
        assert(name=="CHMTechUnlock")
        slots.B6=button()
        slots.B6.parent=parent
    end}
end}
ButtonPopupTypes = {BUTTONPOPUP_TECH_TREE=1}
UI = {GetUnitPortraitIcon=function(id) return id,"UNIT" end}
function IconLookup(id, size, atlas) return id,atlas end
function IconHookup(id, size, atlas, b) b.icon,b.atlas,b.size=id,atlas,size return true end
function GetHelpTextForUnit(id) return "Unit "..id end
function GetHelpTextForBuilding(id) return "Building "..id end

local function collection(rows)
    local t = {}
    for i,r in ipairs(rows) do
        r.ID,r.Description,r._Name = i,r.Type,r.Type
        t[i],t[r.Type] = r,r
    end
    return setmetatable(t,{__call=function(_, query)
        if type(query) == "string" then query={PrereqTech=query:match("'(.-)'")} end
        local i=0
        return function()
            while i<#rows do
                i=i+1
                local ok=true
                for k,v in pairs(query or {}) do if rows[i][k]~=v then ok=false end end
                if ok then return rows[i] end
            end
        end
    end})
end
local db = setmetatable({
    Units=collection({
        {Type="CROSSBOW",Class="UNITCLASS_CROSSBOWMAN",PrereqTech="MACHINERY"},
        {Type="LONGBOW",Class="UNITCLASS_CROSSBOWMAN",PrereqTech="MACHINERY"},
        {Type="CHUKONU",Class="UNITCLASS_CROSSBOWMAN",PrereqTech="MACHINERY"},
        {Type="BALLOON",Class="UNITCLASS_CHM_OBSERVATION_BALLOON",PrereqTech="TECH_MILITARY_SCIENCE"},
        {Type="CARAVEL",Class="UNITCLASS_CARAVEL",PrereqTech="ASTRONOMY"},
        {Type="UNIT_PORTUGUESE_NAU",Class="UNITCLASS_CARAVEL",PrereqTech="ASTRONOMY",PortraitIndex=6},
        {Type="APOSTLE",Class="UNITCLASS_CHM_FOX_APOSTLE",PrereqTech="TECH_THEOLOGY"},
        {Type="DRONE",Class="UNITCLASS_CHM_DRONE",PrereqTech="TECH_RADAR"}
    }),
    UnitClasses=collection({{Type="UNITCLASS_CROSSBOWMAN",DefaultUnit="CROSSBOW"},
        {Type="UNITCLASS_CHM_OBSERVATION_BALLOON",DefaultUnit="BALLOON"},
        {Type="UNITCLASS_CARAVEL",DefaultUnit="CARAVEL"},
        {Type="UNITCLASS_CHM_FOX_APOSTLE",DefaultUnit="APOSTLE"},
        {Type="UNITCLASS_CHM_DRONE",DefaultUnit="DRONE"}}),
    BuildingClasses=collection({{Type="BUILDINGCLASS_BARRACKS",DefaultBuilding="BARRACKS"},
        {Type="BUILDINGCLASS_GARDEN",DefaultBuilding="GARDEN"},
        {Type="HAGIA",DefaultBuilding="HAGIA"},{Type="MOSQUE",DefaultBuilding="MOSQUE"},
        {Type="TEMPLE",DefaultBuilding="TEMPLE"},{Type="BOROBUDUR",DefaultBuilding="BOROBUDUR"}}),
    Buildings=collection({
        {Type="BARRACKS",BuildingClass="BUILDINGCLASS_BARRACKS",PrereqTech="BRONZE",PortraitIndex=21},
        {Type="IKANDA",BuildingClass="BUILDINGCLASS_BARRACKS",PrereqTech="BRONZE",PortraitIndex=22},
        {Type="HAGIA",BuildingClass="HAGIA",PrereqTech="TECH_THEOLOGY",PortraitIndex=51},
        {Type="MOSQUE",BuildingClass="MOSQUE",PrereqTech="TECH_THEOLOGY",PortraitIndex=52},
        {Type="TEMPLE",BuildingClass="TEMPLE",PrereqTech="TECH_THEOLOGY",PortraitIndex=53},
        {Type="BOROBUDUR",BuildingClass="BOROBUDUR",PrereqTech="TECH_THEOLOGY",PortraitIndex=54},
        {Type="GARDEN",BuildingClass="BUILDINGCLASS_GARDEN",PrereqTech="TECH_THEOLOGY",PortraitIndex=55},
        {Type="CANDI",BuildingClass="BUILDINGCLASS_GARDEN",PrereqTech="TECH_THEOLOGY",PortraitIndex=56}}),
    Improvements=collection({{Type="CANAL"},{Type="PLATFORM"},{Type="CHATEAU",CivilizationType="FRANCE",SpecificCivRequired=true}}),
    Builds=collection({
        {Type="BUILD_CHM_ATLANTIS_PLATFORM",PrereqTech="TECH_COMPASS",ShowInTechTree=1,ImprovementType="PLATFORM",IconIndex=33},
        {Type="BUILD_CHM_CANAL",PrereqTech="MACHINERY",ShowInTechTree=1,ImprovementType="CANAL",IconIndex=31},
        {Type="BUILD_CHATEAU",PrereqTech="CHIVALRY",ShowInTechTree=1,ImprovementType="CHATEAU",IconIndex=32}})
}, {__index=function() return collection({}) end})
GameInfo = db
if eui then UserInterfaceSettings,GameInfoCache={},db end
dofile("ui/TechButtonInclude.lua")
GatherInfoAboutUniqueStuff("FRANCE")
local function make(tech, limit, size)
    local instance={TechButton={}}
    for i=1,limit or 5 do instance["B"..i]=button() end
    AddSmallButtonsToTechButton(instance, {ID=tech,Type=tech,EmbarkedMoveChange=0,
        UnitFortificationModifier=0,UnitBaseHealModifier=0,InternationalTradeRoutesChange=0,
        InfluenceSpreadModifier=0,ExtraVotesPerDiplomat=0}, limit or 5, size or 45)
    return instance
end
local function refresh() open({Type=1}) end
local x, b = make("MACHINERY"), make("BRONZE")
local m, r = make("TECH_MILITARY_SCIENCE"), make("TECH_REPLACEABLE_PARTS")
local a, c, ch = make("ASTRONOMY"), make("TECH_CIVIL_SERVICE"), make("CHIVALRY")
assert(x.B1.icon==1 and x.B2.icon==31 and b.B1.icon==21)
assert(m.B1.icon==4 and ch.B1.icon==32)
local function checkFormations(corps,army,size)
    assert(corps.atlas=="CHM_FORMATIONS_ATLAS" and corps.icon==0 and corps.size==size)
    assert(army.atlas=="CHM_FORMATIONS_ATLAS" and army.icon==1 and army.size==size)
end
checkFormations(m.B2,r.B1,45)
assert(make("TECH_RADAR").B1.icon==8)
local theology=make("TECH_THEOLOGY")
local compass=make("TECH_COMPASS")
if not eui then
    assert(not theology.chmButtons and not compass.chmButtons)
    inGameReady=true
    refresh()
end
assert(compass.B1.icon==33 and compass.chmButtons)
local slots=theology.chmButtons
assert(slots.B1.icon==7 and slots.B6.icon==55 and not slots.B6.hidden)
for i=2,6 do
    local icon=slots["B"..i]
    assert(icon.icon==49+i and icon.x==slots.B1.x+33*(i-1) and icon.parent==theology.TechButton)
end
theology.B5:RegisterCallback(1,refresh)
assert(slots.B6[1]==refresh and slots.B5[1]==refresh)
theology.B5:ClearCallback(1)
assert(rawget(slots.B6,1)==nil)
swaps.BUILDINGCLASS_GARDEN="CANDI"
swaps.UNITCLASS_CROSSBOWMAN="LONGBOW"
swaps.BUILDINGCLASS_BARRACKS="IKANDA"
owned[752],owned[753],owned[464],owned[548]=true,true,true,true
refresh()
assert(x.B1.icon==2 and x.B2.icon==31 and x.B3.hidden and b.B1.icon==22)
assert(slots.B6.icon==56 and slots.B1.icon==7)
assert(m.B2.icon==0 and m.B2.help:find("+35%",1,true))
assert(r.B1.icon==1 and r.B1.help:find("+60%",1,true))
assert(a.B1.icon==5 and a.B2.icon==6 and a.B3.hidden)
assert(ch.B1.hidden and c.B1.icon==32)
swaps.UNITCLASS_CROSSBOWMAN="CHUKONU"
owned[556]=true
refresh()
assert(x.B1.icon==3 and m.B1.icon==4 and m.B2.icon==0)
if eui then assert(x.B1.void==3*16) else assert(x.B1.help=="Unit 3" and techPediaSearchStrings[tostring(x.B1)]=="CHUKONU") end
assert(make("TECH_MILITARY_SCIENCE",1).B1.icon==4)
swaps,owned={},{}
refresh()
assert(x.B1.icon==1 and x.B2.icon==31 and b.B1.icon==21 and r.B1.icon==1)
assert(slots.B6.icon==55 and slots.B1.icon==7 and m.B1.icon==4 and m.B2.icon==0)
assert(a.B2.hidden and ch.B1.icon==32 and c.B1.hidden)
-- The stock panel uses a separate Lua context and never opens the tree.
if not eui then
    local command
    GameEvents = {ChmCommandResult={Add=function(callback) command=callback end},ChmTestChange={Add=noop}}
    Events.ActivePlayerTurnStart = {Add=noop}
    Controls,CHMTechButtonsLoaded = {},nil
    dofile("ui/TechButtonInclude.lua")
    GatherInfoAboutUniqueStuff("FRANCE")
    checkFormations(make("TECH_MILITARY_SCIENCE",5,64).B2,make("TECH_REPLACEABLE_PARTS",5,64).B1,64)
    assert(make("MACHINERY").B1.icon==1)
    swaps.UNITCLASS_CROSSBOWMAN="LONGBOW"
    command(0,1171,0,0,0,0,true)
    assert(make("MACHINERY").B1.icon==2)
end
print("Technology icons, replacement, additions and removal passed ("..(eui and "EUI" or "BNW")..")")
