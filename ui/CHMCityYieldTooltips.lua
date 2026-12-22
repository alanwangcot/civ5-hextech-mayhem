local yield = YieldTypes
if not yield then return end
local chinese = string.upper(Locale.GetCurrentLanguage().Type) == "ZH_HANT_HK"

local function signedAmount(times100)
    local value = times100 / 100
    return (value > 0 and "+" or "") .. tostring(value)
end

local function wrap(original, yieldID, icon)
    return function(city, ...)
        if not city.ChmGetYieldBreakdown then return original(city, ...) end
        local amount, source, base, detail, foodWithoutTrade, foodEaten, foodTerrain =
            city:ChmGetYieldBreakdown(yieldID)
        if not amount then return original(city, ...) end

        -- Change only the source rows. The total and turns-to-completion use
        -- the real city getters, and the terrain row includes worked tile bonuses.
        local overrides = {}
        if yieldID == yield.YIELD_CULTURE then
            function overrides.GetJONSCulturePerTurnFromBuildings() return source end
            function overrides.GetBaseJONSCulturePerTurn() return base end
            function overrides.GetJONSCulturePerTurnFromGreatWorks()
                return detail or city:GetJONSCulturePerTurnFromGreatWorks()
            end
        elseif source ~= nil then
            function overrides:GetBaseYieldRateFromMisc(id)
                if id == yieldID then return source end
                return city:GetBaseYieldRateFromMisc(id)
            end
            function overrides:GetYieldModifierTooltip(id)
                return city:GetYieldModifierTooltip(id, id == yieldID)
            end
            function overrides:GetBaseYieldRate(id)
                if id == yieldID then return base end
                return city:GetBaseYieldRate(id)
            end
        end
        if yieldID == yield.YIELD_FOOD or yieldID == yield.YIELD_PRODUCTION then
            function overrides:GetYieldRate(id, ignoreTrade)
                if id == yield.YIELD_FOOD then return ignoreTrade and foodWithoutTrade or detail end
                return city:GetYieldRate(id, ignoreTrade)
            end
            function overrides.FoodConsumption() return foodEaten end
        end
        if foodTerrain ~= nil then
            function overrides:GetBaseYieldRateFromTerrain(id)
                if id == yield.YIELD_FOOD then return foodTerrain end
                return city:GetBaseYieldRateFromTerrain(id)
            end
        end

        local view = setmetatable(overrides, {
            __index = function(_, key)
                local getter = city[key]
                if type(getter) ~= "function" then return getter end
                return function(_, ...) return getter(city, ...) end
            end
        })
        local tip = original(view, ...)
        if amount == 0 then return tip end
        local line = signedAmount(amount) .. " " .. icon
        if chinese then
            line = "來自海克斯加成的 " .. line
        else
            line = line .. " from Hextech Augments"
        end
        return tip .. "[NEWLINE][ICON_BULLET]" .. line
    end
end

GetFoodTooltip = wrap(GetFoodTooltip, yield.YIELD_FOOD, "[ICON_FOOD]")
GetProductionTooltip = wrap(GetProductionTooltip, yield.YIELD_PRODUCTION, "[ICON_PRODUCTION]")
GetGoldTooltip = wrap(GetGoldTooltip, yield.YIELD_GOLD, "[ICON_GOLD]")
GetScienceTooltip = wrap(GetScienceTooltip, yield.YIELD_SCIENCE, "[ICON_RESEARCH]")
GetCultureTooltip = wrap(GetCultureTooltip, yield.YIELD_CULTURE, "[ICON_CULTURE]")
GetFaithTooltip = wrap(GetFaithTooltip, yield.YIELD_FAITH, "[ICON_PEACE]")
GetTourismTooltip = wrap(GetTourismTooltip, yield.NUM_YIELD_TYPES or 6, "[ICON_TOURISM]")

-- A city-specific Palace hover reads the same building yields as the city screen.
-- Imports under P62 are received after modifiers and may contain hundredths.
local buildingHelp = GetHelpTextForBuilding
local icons = {
    {yield.YIELD_FOOD, "[ICON_FOOD]"}, {yield.YIELD_PRODUCTION, "[ICON_PRODUCTION]"},
    {yield.YIELD_GOLD, "[ICON_GOLD]"}, {yield.YIELD_SCIENCE, "[ICON_RESEARCH]"},
    {yield.YIELD_CULTURE, "[ICON_CULTURE]"}, {yield.YIELD_FAITH, "[ICON_PEACE]"}
}
local function addBonus(row, amount100, icon)
    if amount100 ~= 0 then row[#row+1] = signedAmount(amount100) .. " " .. icon end
end

function GetHelpTextForBuilding(id, noName, noHeader, free, city)
    local tip = buildingHelp(id, noName, noHeader, free, city)
    if not city or not city.ChmGetPalaceBonuses then return tip end
    local building = GameInfo.Buildings[id]
    if not building or building.BuildingClass ~= "BUILDINGCLASS_PALACE" then return tip end
    local base, friends, tourism, happiness, points, specialist = city:ChmGetPalaceBonuses()
    if not base then return tip end

    local palace, imported = {}, {}
    for _, pair in ipairs(icons) do
        addBonus(palace, 100 * base[pair[1]], pair[2])
        addBonus(imported, friends[pair[1]], pair[2])
    end
    addBonus(palace, 100 * tourism, "[ICON_TOURISM]")
    addBonus(palace, 100 * happiness, "[ICON_HAPPINESS_1]")
    if #palace > 0 then
        tip = tip .. "[NEWLINE][ICON_BULLET]" .. (chinese and "海克斯宮殿加成  " or "Palace bonuses from Hextech Augments  ")
            .. table.concat(palace, "  ")
    end
    if #imported > 0 then
        tip = tip .. "[NEWLINE][ICON_BULLET]" .. (chinese and "友邦提供（加成後計入）  " or "From friends after modifiers  ")
            .. table.concat(imported, "  ")
    end
    if points > 0 then
        local class = GameInfo.Specialists[specialist].GreatPeopleUnitClass
        local unit = Locale.ConvertTextKey(GameInfo.UnitClasses[class].Description)
        local text = chinese and ("每回合結束時 +" .. points .. " " .. unit .. "點數")
            or ("+" .. points .. " " .. unit .. " points at the end of each turn")
        tip = tip .. "[NEWLINE][ICON_BULLET]" .. text
    end
    -- G100 and P123 store their assignable slots separately.
    local slots = city:GetNumSpecialistsAllowedByBuilding(id)
    local office = GameInfoTypes.BUILDING_CHM_PALACE_SCIENCE
    if office and city:GetNumBuilding(office) > 0 then
        slots = slots + city:GetNumSpecialistsAllowedByBuilding(office)
    end
    if slots > 0 then
        tip = tip .. "[NEWLINE][ICON_BULLET]" .. (chinese and "宮殿科學家席位合計  " or "Total Palace Scientist slots  ") .. slots
    end
    return tip
end
