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
ButtonPopupTypes = {BUTTONPOPUP_TECH_TREE=1}
UI = {GetUnitPortraitIcon=function(id) return id,"UNIT" end}
function IconLookup(id, size, atlas) return id,atlas end
function IconHookup(id, size, atlas, b) b.icon=id return true end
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
        {Type="UNIT_PORTUGUESE_NAU",Class="UNITCLASS_CARAVEL",PrereqTech="ASTRONOMY",PortraitIndex=6}
    }),
    UnitClasses=collection({{Type="UNITCLASS_CROSSBOWMAN",DefaultUnit="CROSSBOW"},
        {Type="UNITCLASS_CHM_OBSERVATION_BALLOON",DefaultUnit="BALLOON"},
        {Type="UNITCLASS_CARAVEL",DefaultUnit="CARAVEL"}}),
    BuildingClasses=collection({{Type="BUILDINGCLASS_BARRACKS",DefaultBuilding="BARRACKS"}}),
    Buildings=collection({
        {Type="BARRACKS",BuildingClass="BUILDINGCLASS_BARRACKS",PrereqTech="BRONZE",PortraitIndex=21},
        {Type="IKANDA",BuildingClass="BUILDINGCLASS_BARRACKS",PrereqTech="BRONZE",PortraitIndex=22}}),
    Improvements=collection({{Type="CANAL"},{Type="CHATEAU",CivilizationType="FRANCE",SpecificCivRequired=true}}),
    Builds=collection({
        {Type="BUILD_CHM_CANAL",PrereqTech="MACHINERY",ShowInTechTree=1,ImprovementType="CANAL",IconIndex=31},
        {Type="BUILD_CHATEAU",PrereqTech="CHIVALRY",ShowInTechTree=1,ImprovementType="CHATEAU",IconIndex=32}}),
    UnitPromotions={PROMOTION_CHM_CORPS={PortraitIndex=41},PROMOTION_CHM_FIELD_ARMY={PortraitIndex=42}}
}, {__index=function() return collection({}) end})
GameInfo = db
if eui then UserInterfaceSettings,GameInfoCache={},db end
dofile("ui/TechButtonInclude.lua")
GatherInfoAboutUniqueStuff("FRANCE")
local function make(tech, limit)
    local instance={}
    for i=1,limit or 5 do
        instance["B"..i]=setmetatable({
            SetHide=function(b,value) b.hidden=value end,
            SetTextureOffset=function(b,id) b.icon=id end,
            SetToolTipString=function(b,text) b.help=text end,
            SetVoid2=function(b,id) b.void=id end
        }, {__index=function() return noop end})
    end
    AddSmallButtonsToTechButton(instance, {ID=tech,Type=tech,EmbarkedMoveChange=0,
        UnitFortificationModifier=0,UnitBaseHealModifier=0,InternationalTradeRoutesChange=0,
        InfluenceSpreadModifier=0,ExtraVotesPerDiplomat=0}, limit or 5, 45)
    return instance
end
local function refresh() open({Type=1}) end
local x, b = make("MACHINERY"), make("BRONZE")
local m, r = make("TECH_MILITARY_SCIENCE"), make("TECH_REPLACEABLE_PARTS")
local a, c, ch = make("ASTRONOMY"), make("TECH_CIVIL_SERVICE"), make("CHIVALRY")
assert(x.B1.icon==1 and x.B2.hidden and b.B1.icon==21)
assert(m.B1.hidden and r.B1.hidden and ch.B1.icon==32)
swaps.UNITCLASS_CROSSBOWMAN="LONGBOW"
swaps.BUILDINGCLASS_BARRACKS="IKANDA"
owned[752],owned[753],owned[464],owned[548]=true,true,true,true
refresh()
assert(x.B1.icon==2 and x.B2.icon==31 and x.B3.hidden and b.B1.icon==22)
assert(m.B1.icon==41 and m.B1.help:find("+60%",1,true))
assert(r.B1.icon==42 and r.B1.help:find("+100%",1,true))
assert(a.B1.icon==5 and a.B2.icon==6 and a.B3.hidden)
assert(ch.B1.hidden and c.B1.icon==32)
swaps.UNITCLASS_CROSSBOWMAN="CHUKONU"
owned[556]=true
refresh()
assert(x.B1.icon==3 and m.B1.icon==4 and m.B2.icon==41)
if eui then assert(x.B1.void==3*16) else assert(x.B1.help=="Unit 3" and techPediaSearchStrings[tostring(x.B1)]=="CHUKONU") end
assert(make("TECH_MILITARY_SCIENCE",1).B1.icon==4)
swaps,owned={},{}
refresh()
assert(x.B1.icon==1 and x.B2.hidden and b.B1.icon==21 and r.B1.hidden)
assert(a.B2.hidden and ch.B1.icon==32 and c.B1.hidden)
-- The stock panel uses a separate Lua context and never opens the tree.
if not eui then
    local command
    GameEvents = {ChmCommandResult={Add=function(callback) command=callback end},ChmTestChange={Add=noop}}
    Events.ActivePlayerTurnStart = {Add=noop}
    Controls,CHMTechButtonsLoaded = {},nil
    dofile("ui/TechButtonInclude.lua")
    GatherInfoAboutUniqueStuff("FRANCE")
    assert(make("MACHINERY").B1.icon==1)
    swaps.UNITCLASS_CROSSBOWMAN="LONGBOW"
    command(0,1171,0,0,0,0,true)
    assert(make("MACHINERY").B1.icon==2)
end
print("Technology icons, replacement, additions and removal passed ("..(eui and "EUI" or "BNW")..")")
