-- Keep the original research tooltip intact for the tech tree and EUI.
local game = assert(os.getenv("CHM_UI_TEST_GAME"))
local language = assert(os.getenv("CHM_UI_TEST_LANG"))
local chinese = language == "ZH_HANT_HK"
local eui = os.getenv("CHM_UI_TEST_EUI")
local function zero() return 0 end
local function empty() return function() end end
Game = {GetActiveTeam = zero, GetActivePlayer = zero}
Players = {[0] = {GetResearchCost = zero, GetResearchProgress = zero}}
Teams = {[0] = {GetTeamTechs = function() return {HasTech = function() return false end} end}}
Locale = {GetCurrentLanguage = function() return {Type = language} end, ToUpper = string.upper,
          ConvertTextKey = function(key) return key end}
GameInfo = {Technology_PrereqTechs = empty, Technologies = {}, Builds = {}}
for build, tech in pairs({CHM_CANAL = "MACHINERY", CHM_ATLANTIS_PLATFORM = "COMPASS",
        TERRACE_FARM = "CONSTRUCTION", POLDER = "GUILDS", KASBAH = "CHIVALRY", ROAD = "THE_WHEEL", FORT = "ENGINEERING"}) do
    GameInfo.Builds["BUILD_" .. build] = {PrereqTech = "TECH_" .. tech}
end
local owned = {}
function Game.ChmHasAugment(id) return owned[id] end
DB = {Query = function(sql)
    if sql:find("CHM_Augments") then
        local rows = {}
        for _, file in ipairs({"CHM_Rules", "CHM_YPools"}) do
            for line in io.lines("gameplay/"..file..".sql") do
                local id, code = line:match("CHM_Augments VALUES %((%d+),%s*'(%w+)'")
                if id then rows[#rows+1] = {CardID=tonumber(id), Code=code} end
            end
        end
        return function() return table.remove(rows) end
    end
    local rows = {{"AGRICULTURE", "Wheat"}, {"TRAPPING", "Deer"}, {"TRAPPING", "Bison"}}
    return function()
        local row = table.remove(rows, 1)
        if row then return {PrereqTech = "TECH_" .. row[1], Description = row[2]} end
    end
end}
-- The release runner only has the assets needed for packaging.
local path = game .. "/Assets/DLC/Expansion2/UI/InGame/TechTree/TechHelpInclude.lua"
local file = io.open(path, "rb")
if file then file:close() end
local function original()
    if file then return assert(loadfile(path)) end
    return function() GetHelpTextForTech = function(id) return GameInfo.Technologies[id].Help end end
end
Game.ChmLoadTechHelp = original
original()()
local stock = GetHelpTextForTech
dofile("ui/TechHelpInclude.lua")
dofile("ui/TechHelpInclude.lua")

local function check(tech, ...)
    GameInfo.Technologies[1] = {ID = 1, Type = "TECH_" .. tech, Description = tech, Help = "Original help"}
    local expected = stock(1, true)
    local result = eui and GetHelpTextForTech(1, true) or GetHelpTextForTech(1)
    assert(result:sub(1, #expected) == expected, result)
    if select("#", ...) == 0 then assert(result == expected, result) end
    for _, text in ipairs({...}) do
        local pos = result:find(text, 1, true)
        assert(pos and not result:find(text, pos + 1, true), result)
    end
    return result
end
check("WRITING")
assert(not check("MACHINERY","P153"):find("P56"))
assert(not check("COMPASS","P143"):find("G69"))
check("SCIENTIFIC_THEORY","P143")
assert(not check("THEOLOGY","S123"):find("P148"))
check("EDUCATION")
check("BANKING")
check("MILITARY_SCIENCE","G156","P152")
check("RADAR","G156")
check("REPLACEABLE_PARTS","P152")
owned[752] = true
check("MILITARY_SCIENCE", "P152", "+35%")
check("REPLACEABLE_PARTS", "P152", "+60%")
owned[752] = nil
check("MILITARY_SCIENCE","G156","P152")
setmetatable(owned, {__index = function() return true end})
check("WRITING", "P10")
check("THEOLOGY", "S123", "P148")
check("POTTERY", "G09", "S100")
check("EDUCATION", "G54", "G100", "S65", chinese and "+1 糧食、+1 科技值" or "+1 Food and +1 Science")
check("BANKING", "G149")
check("ASTRONOMY", "G148", "G157", "P55")
check("CIVIL_SERVICE", "S32", "G43", chinese and "每個湖泊地塊 +1 糧食" or "each lake tile yields +1 Food")
check("MILITARY_SCIENCE", "G156", "P152")
check("RADAR", "G156")
check("NAVIGATION", "G44")
check("ARCHAEOLOGY", "P50")
check("COMBINED_ARMS", "P54")
check("NUCLEAR_FISSION", "P27")
check("MACHINERY", "P56")
check("MACHINERY", "P153", chinese and "開鑿運河" or "dig a Canal")
check("COMPASS", "P143", "G69", "TXT_KEY_EXTENDS_SEA_TRADE_ROUTE_RANGE",
    chinese and "亞特蘭蒂斯平台" or "Atlantean Platform")
check("SCIENTIFIC_THEORY", "P143", chinese and "糧食" or "+1 Food")
check("THE_WHEEL", "G145", "G94")
check("ENGINEERING", "P78")
check("CONSTRUCTION", "P13")
check("GUILDS", "G36")
check("CHIVALRY", "P38")
check("CIVIL_SERVICE", "G64", "P61")
assert(not check("AGRICULTURE", "G134", "Wheat"):find("Deer"))
check("TRAPPING", "G134", "Deer", "Bison")
print("Construction tech help passed (" .. (eui and "EUI" or "stock") .. ", " .. language .. ")")
