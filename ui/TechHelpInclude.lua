if CHMTechHelpLoaded then return end
local loadHelp, loadError = Game.ChmLoadTechHelp()
assert(loadHelp, loadError or "Cannot open BNW TechHelpInclude.lua")()
local stockHelp = GetHelpTextForTech
CHMTechHelpLoaded = true

-- Both the standard tree and EUI use this tooltip. Conditional actions also
-- fit here when a civilization's build button is hidden or the row is full.
local chinese = string.upper(Locale.GetCurrentLanguage().Type) == "ZH_HANT_HK"
-- The sixth Compass effect falls outside the five available icon slots.
local notes = {TECH_COMPASS = "[NEWLINE]" .. Locale.ConvertTextKey("TXT_KEY_EXTENDS_SEA_TRADE_ROUTE_RANGE")}
local function add(tech, card, english, traditional)
    local label = "[COLOR_SELECTED_TEXT]" .. card .. "[ENDCOLOR]"
    local line = chinese and ("擁有 " .. label .. " 時，" .. traditional)
        or ("With " .. label .. ", " .. english)
    notes[tech] = (notes[tech] or "") .. "[NEWLINE]" .. line
end

local builds = GameInfo.Builds
add(builds.BUILD_CHM_CANAL.PrereqTech, chinese and "P153「一鏟通兩海」" or "P153 Strait Through",
    "Workers can dig a Canal on a flat tile you own between two waterways.",
    "工人可在境內隔開兩片水域的平地上開鑿運河。")
add(builds.BUILD_CHM_ATLANTIS_PLATFORM.PrereqTech, chinese and "P143「亞特蘭蒂斯」" or "P143 Atlantis",
    "Workers can build an Atlantean Platform on unimproved Coast or Ocean without a resource.",
    "工人可在無資源、無改良設施的近海或海洋地塊建立亞特蘭蒂斯平台。")
add("TECH_SCIENTIFIC_THEORY", "P143",
    "Atlantean Platforms gain +1 Food.", "亞特蘭蒂斯平台額外提供 1 糧食。")
add(builds.BUILD_ROAD.PrereqTech, "G145",
    "each Caravan builds one missing Road tile per turn in your territory. G94 unlocks Roads earlier.",
    "每支商隊每回合在境內沿商路補鋪 1 格道路。G94 可提前解鎖道路。")
add(builds.BUILD_TERRACE_FARM.PrereqTech, "P13",
    "Workers can build Terrace Farms on Hills.", "工人可在丘陵上建造梯田。")
add(builds.BUILD_POLDER.PrereqTech, "G36",
    "Workers can build Polders.", "工人可建造圩田。")
add(builds.BUILD_KASBAH.PrereqTech, "P38",
    "Workers can build Kasbahs.", "工人可建造北非古堡。")
add("TECH_CIVIL_SERVICE", "G64",
    "France can build Châteaux early.", "法國可提前建造法國古堡。")
add("TECH_CIVIL_SERVICE", "P61",
    "Morocco can build Kasbahs early.", "摩洛哥可提前建造北非古堡。")
add("TECH_COMPASS", "G69",
    "Portugal can build Feitorias early with Workers or Work Boats.", "葡萄牙可用工人或工作船提前建造商站。")

-- G134 follows the normal improvement tech of each land bonus resource.
local harvest = {}
for row in DB.Query([[
    SELECT b.PrereqTech, r.Description FROM Resources r
    JOIN Improvement_ResourceTypes ir ON ir.ResourceType=r.Type AND ir.ResourceTrade=1
    JOIN Improvements i ON i.Type=ir.ImprovementType AND i.SpecificCivRequired=0 AND i.Water=0
    JOIN Builds b ON b.ImprovementType=i.Type
    WHERE r.ResourceClassType='RESOURCECLASS_BONUS' AND b.PrereqTech IS NOT NULL
    ORDER BY r.ID
]]) do
    local list = harvest[row.PrereqTech] or {}
    list[#list + 1] = Locale.ConvertTextKey(row.Description)
    harvest[row.PrereqTech] = list
end
for tech, resources in pairs(harvest) do
    add(tech, "G134", "Workers can harvest " .. table.concat(resources, " and ") .. ".",
        "工人可收穫" .. table.concat(resources, "和") .. "。")
end

function GetHelpTextForTech(techID, ...)
    return stockHelp(techID, ...) .. (notes[GameInfo.Technologies[techID].Type] or "")
end
