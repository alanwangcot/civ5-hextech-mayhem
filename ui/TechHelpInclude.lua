if CHMTechHelpLoaded then return end
local loadHelp, loadError = Game.ChmLoadTechHelp()
assert(loadHelp, loadError or "Cannot open BNW TechHelpInclude.lua")()
local stockHelp = GetHelpTextForTech
CHMTechHelpLoaded = true

-- Both the standard tree and EUI use this tooltip. Conditional actions also
-- fit here when a civilization's build button is hidden or the row is full.
local chinese = string.upper(Locale.GetCurrentLanguage().Type) == "ZH_HANT_HK"
local notes = {}
local ids = {}
for row in DB.Query("SELECT Code, CardID FROM CHM_Augments") do ids[row.Code] = row.CardID end
local function note(tech, card, line)
    local list = notes[tech] or {}
    list[#list+1] = {id=card and assert(ids[card:match("^%u%d+")], card), text=line}
    notes[tech] = list
end
-- These augment-only unlocks are listed for everyone. Replacements and
-- changes to ordinary unlocks still follow the active player's choices.
local visible = {S123=true, P143=true, P153=true, G156=true, P152=true}
local function add(tech, card, english, traditional)
    local label = "[COLOR_SELECTED_TEXT]" .. card .. "[ENDCOLOR]"
    local line = chinese and ("擁有 " .. label .. " 時，" .. traditional)
        or ("With " .. label .. ", " .. english)
    if visible[card:match("^%u%d+")] then card = nil end
    note(tech, card, line)
end

-- The last Compass effect may fall outside the five icon slots.
note("TECH_COMPASS", nil, Locale.ConvertTextKey("TXT_KEY_EXTENDS_SEA_TRADE_ROUTE_RANGE"))
add("TECH_EDUCATION", "G54", "each Jungle tile worked by a city with a University yields +1 Food and +1 Science.", "有大學的城市每工作 1 格叢林，+1 糧食、+1 科技值。")
add("TECH_THEOLOGY", "P148", "choose a free Great Person at the end of each Maya Long Count cycle.", "每個馬雅長紀曆週期結束時，可免費選擇 1 位偉人。")
add("TECH_BANKING", "G149", "your earliest-founded eligible city gets a free Hanse.", "符合建造條件的城市中，最早建立的一座免費獲得漢薩會館。")

add("TECH_MILITARY_SCIENCE", "P152",
    "combine two adjacent land military units of the same type into a Corps (+35% base strength).",
    "可將 2 支相鄰的同類陸軍合併為軍團（基礎戰鬥力 +35%）。")
add("TECH_REPLACEABLE_PARTS", "P152",
    "add a third unit of the same type to a Corps to form an Army (+60% base strength in total).",
    "軍團可再編入 1 支同類單位組成集團軍（基礎戰鬥力合計 +60%）。")

-- One-time rewards and changes to existing unlocks have no standard icon.
add("TECH_THEOLOGY", "S123", "cities with a majority religion can buy Fox Apostles with Faith.", "有多數宗教的城市可用信仰值購買狐衛兵。")
add("TECH_POTTERY", "G09", "existing Shrines become Mayan Pyramids.", "現有神祠改為瑪雅金字塔。")
add("TECH_CIVIL_SERVICE", "G43", "train Impis and receive one free Impi.", "可訓練祖魯戰士並免費獲得 1 支。")
add("TECH_MACHINERY", "P56", "receive one free Chu-Ko-Nu.", "免費獲得 1 支諸葛弩兵。")
add("TECH_NAVIGATION", "G44", "gain 1 Iron, a Ship of the Line and a Privateer with 15 XP each.", "獲得 1 鐵及各有 15 經驗值的英格蘭風帆戰艦和私掠艦各 1 艘。")
add("TECH_ASTRONOMY", "G148", "train Naus and receive one free Nau in a coastal city.", "可建造克拉克帆船，並在沿海城市免費獲得 1 艘。")
add("TECH_ASTRONOMY", "G157", "Observatories no longer require a nearby Mountain.", "建造天文台無須鄰接山脈。")
add("TECH_ASTRONOMY", "P55", "receive two ocean-going Turtle Ships with Targeting I and II.", "獲得 2 艘可進入海洋且有照準一級和二級的朝鮮龜船。")
add("TECH_ARCHAEOLOGY", "P50", "receive two Archaeologists.", "獲得 2 名考古學家。")
add("TECH_COMBINED_ARMS", "P54", "gain 5 Oil and three Panzers with 15 XP each.", "獲得 5 石油及 3 支各有 15 經驗值的德國戰車。")
add("TECH_MILITARY_SCIENCE", "G156", "receive an Observation Balloon, or a Drone if you know Radar.", "獲得 1 個觀測氣球，若已有雷達則改為無人機。")
add("TECH_RADAR", "G156", "upgrade your Observation Balloon to a Drone.", "可將觀測氣球升級為無人機。")
add("TECH_NUCLEAR_FISSION", "P27", "the one-bomb production limit ends.", "不再限造 1 枚原子彈。")
add("TECH_EDUCATION", "S65", "buy Universities with Faith.", "可用信仰值購買大學。")
add("TECH_SCIENTIFIC_THEORY", "S65", "buy Public Schools with Faith.", "可用信仰值購買公立學校。")
add("TECH_PLASTIC", "S65", "buy Research Labs with Faith.", "可用信仰值購買研發實驗室。")

add("TECH_POTTERY", "S100", "the Food bonus for working unimproved flat Grassland or Plains without resources rises to +2.", "有市民在無資源、未改良的平坦草原或平原工作的城市，糧食加成提高至 +2。")
add("TECH_WRITING", "P10", "capital growth also grants 12 Science.", "首都成長也會獲得 12 科技值。")
add("TECH_CIVIL_SERVICE", "S32", "each lake tile yields +1 Food.", "每個湖泊地塊 +1 糧食。")
add("TECH_EDUCATION", "G100", "your Palace gains a second Scientist slot.", "宮殿獲得第 2 個科學家席位。")
add("TECH_ACOUSTICS", "G64", "Châteaux gain +1 Culture.", "法國古堡額外提供 1 文化。")
add("TECH_FLIGHT", "G64", "Châteaux gain another +1 Culture and +2 Gold.", "法國古堡再增加 1 文化及 2 金幣。")
add("TECH_ECONOMICS", "P61", "Kasbahs gain +2 Gold.", "北非古堡額外提供 2 金幣。")
add("TECH_FERTILIZER", "P61", "Kasbahs gain +1 Food.", "北非古堡額外提供 1 糧食。")

local builds = GameInfo.Builds
add(builds.BUILD_CHM_CANAL.PrereqTech, chinese and "P153「一鏟通兩海」" or "P153 Strait Through",
    "Workers can dig a Canal on owned flat land within 2 tiles of a coast, ocean or lake. Each tile costs 5 Gold per turn. Adjacent cities count as coastal while the Canal is intact.",
    "工人可在境內距海岸、遠洋或湖泊 2 格內的平地上開鑿運河。每格每回合維護費為 5 金幣。鄰接完好運河的城市視為沿海城市。")
add(builds.BUILD_CHM_ATLANTIS_PLATFORM.PrereqTech, chinese and "P143「亞特蘭蒂斯」" or "P143 Atlantis",
    "Workers can build an Atlantean Platform on unimproved Coast or Ocean without a resource.",
    "工人可在無資源、無改良設施的近海或海洋地塊建立亞特蘭蒂斯平台。")
add("TECH_SCIENTIFIC_THEORY", "P143",
    "Atlantean Platforms gain +1 Food.", "亞特蘭蒂斯平台額外提供 1 糧食。")
add(builds.BUILD_ROAD.PrereqTech, "G145",
    "each Caravan builds one missing Road tile per turn in your territory.",
    "每支商隊每回合在境內沿商路補鋪 1 格道路。")
add(builds.BUILD_ROAD.PrereqTech, "G94",
    "Workers can already build Roads before The Wheel.", "工人無須研發輪子即可鋪設道路。")
add(builds.BUILD_FORT.PrereqTech, "P78",
    "Workers can already build Forts before Engineering.", "工人無須研發工程學即可建造堡壘。")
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
    local text = stockHelp(techID, ...)
    for _, entry in ipairs(notes[GameInfo.Technologies[techID].Type] or {}) do
        if not entry.id or Game.ChmHasAugment(entry.id) then
            text = text .. "[NEWLINE]" .. entry.text
        end
    end
    return text
end
