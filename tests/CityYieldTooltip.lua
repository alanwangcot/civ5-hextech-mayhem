-- Run with Firaxis Lua against the two installed tooltip implementations.
local game = assert(os.getenv("CHM_UI_TEST_GAME"))
local eui = os.getenv("CHM_UI_TEST_EUI")
local dlc = game .. "/Assets/DLC/"
local language = assert(os.getenv("CHM_UI_TEST_LANG"))

function include(name)
    if name == "CHMStockInfoTooltip" then
        dofile(dlc .. "Expansion2/UI/InGame/InfoTooltipInclude.lua")
    elseif name == "CHMCityYieldTooltips" then
        dofile("ui/CHMCityYieldTooltips.lua")
    end
end

local function empty() return function() end end
local function zero() return 0 end
local function no() return false end
InStrategicView = no
ContentManager = {IsActive = function() return true end}
ContentType = {GAMEPLAY = 1}
DB = {Query = empty}
OptionsManager = {IsNoBasicHelp = function() return true end}
Game = {IsOption = no, GetDealDuration = zero}
PreGame = {GetGameSpeed = zero}
GameOptionTypes = {}
GameDefines = {PUPPET_CULTURE_MODIFIER = -25, PUPPET_FAITH_MODIFIER = -25}
UI = {}
Players = {[0] = {GetCultureCityModifier = zero}}
YieldTypes = {YIELD_FOOD = 0, YIELD_PRODUCTION = 1, YIELD_GOLD = 2, YIELD_SCIENCE = 3,
              YIELD_CULTURE = 4, YIELD_FAITH = 5, NUM_YIELD_TYPES = 6}
GameInfo = {Yields = empty, Religions = empty, GameSpeeds = {}}
if eui then
    UserInterfaceSettings = {}
    GameInfoCache = GameInfo
    Game.ChmLoadEuiTooltip = function()
        return assert(loadfile(eui .. "/ToolTips/InfoTooltipInclude.lua"))
    end
end

Locale = {
    GetCurrentLanguage = function() return {Type = language} end,
    ToUpper = string.upper,
    ConvertTextKey = function(key, ...)
        local fields = {...}
        for index, value in ipairs(fields) do fields[index] = tostring(value) end
        return key .. "(" .. table.concat(fields, ",") .. ")"
    end
}

dofile("ui/InfoTooltipInclude.lua")
GetReligionTooltip = function() return "religion" end
local function number(value) return function() return value end end
local function str(value) return function() return value end end

local city = setmetatable({
    GetBaseYieldRateFromTerrain = number(4),
    GetBaseYieldRateFromMisc = number(9),
    GetBaseYieldRate = number(13),
    GetYieldRateTimes100 = number(1300),
    GetYieldRate = function(_, _, ignoreTrade) return ignoreTrade and 13 or 15 end,
    FoodConsumption = number(3),
    FoodDifferenceTimes100 = number(1200),
    GetFoodTurnsLeft = number(2),
    GrowthThreshold = number(20),
    GetPopulation = number(3),
    GetCurrentProductionDifferenceTimes100 = number(1300),
    GetProductionUnit = number(-1),
    GetProductionBuilding = number(-1),
    GetProductionProject = number(-1),
    GetProductionProcess = number(-1),
    GetYieldModifierTooltip = function(_, _, excluding) return excluding and "" or "MERGED CARD MODIFIER" end,
    GetJONSCulturePerTurnFromBuildings = number(9),
    GetJONSCulturePerTurnFromGreatWorks = number(10),
    GetJONSCulturePerTurn = number(13),
    GetBaseJONSCulturePerTurn = number(13),
    GetJONSCultureThreshold = number(20),
    GetFaithPerTurn = number(13),
    GetTourismTooltip = str("Tourism detail"),
    GetProductionNameKey = str("UNIT_TEST"),
    IsProduction = no,
    IsProductionUnit = no,
    IsProductionBuilding = no,
    IsProductionProject = no,
    IsProductionProcess = no,
    IsFoodProduction = no,
    IsForcedAvoidGrowth = no,
    IsPuppet = no,
    IsResistance = no,
    IsRazing = no,
    ChmGetYieldBreakdown = function(_, id)
        if id == 0 then return 200, 9, 13, 13, 13, 3, 4 end
        if id == 1 then return 700, 2, 6, 13, 13, 3, 4 end
        if id == 4 then return 700, 2, 6, 3 end
        if id == 5 or id == 6 then return 250 end
        return 700, 2, 6
    end,
}, {__index = function(_, key)
    if key:sub(1, 2) == "Is" then return no end
    return zero
end})

local label = language == "ZH_HANT_HK" and "來自海克斯加成的" or "from Hextech Augments"
local functions = {GetFoodTooltip, GetProductionTooltip, GetGoldTooltip, GetScienceTooltip,
                   GetCultureTooltip, GetFaithTooltip, GetTourismTooltip}
for index, tooltip in ipairs(functions) do
    local tip = tooltip(city)
    local start, finish = tip:find(label, 1, true)
    assert(start and not tip:find(label, finish + 1, true), "missing or duplicated source for yield " .. index)
end
local science = GetScienceTooltip(city)
assert(science:find("TXT_KEY_YIELD_FROM_TERRAIN(4", 1, true), science)
assert(science:find("TXT_KEY_YIELD_FROM_POP(2", 1, true), science)
assert(science:find("TXT_KEY_YIELD_TOTAL(13", 1, true), science)
assert(not science:find("MERGED CARD MODIFIER", 1, true), science)
local food = GetFoodTooltip(city)
assert(not food:find("TXT_KEY_FOOD_FROM_TRADE_ROUTES", 1, true), food)
assert(food:find("TXT_KEY_YIELD_TOTAL(12", 1, true), food)
local culture = GetCultureTooltip(city)
assert(culture:find("TXT_KEY_CULTURE_FROM_BUILDINGS(2", 1, true), culture)
assert(culture:find("TXT_KEY_CULTURE_FROM_GREAT_WORKS(3", 1, true), culture)
assert(GetFaithTooltip(city):find("+2.5 [ICON_PEACE]", 1, true))
city.ChmGetYieldBreakdown = function() return 0, 9, 13 end
assert(not GetScienceTooltip(city):find(label, 1, true))
city.ChmGetYieldBreakdown = function() return -150, 9, 13 end
assert(GetScienceTooltip(city):find("-1.5 [ICON_RESEARCH]", 1, true))
print("City yield tooltips passed (" .. (eui and "EUI" or "stock") .. ", " .. language .. ")")
