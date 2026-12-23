include("CHMCombatNames")

local chinese = string.upper(Locale.GetCurrentLanguage().Type) == "ZH_HANT_HK"
local heading = chinese and "來自海克斯的加成" or "From Augments"
local strength = chinese and "戰鬥力" or "Strength"
local promotionStrength = chinese and "晉升戰鬥力" or "Strength (promotion)"
local damage = chinese and "造成傷害" or "Damage dealt"
local received = chinese and "受到傷害" or "Damage taken"
local labels = {
    baseStrength = chinese and "基礎戰鬥力" or "Base strength",
    strength = strength, flatStrength = strength,
    damage = damage, flatDamage = damage,
    received = received, flatReceived = received,
    retaliation = chinese and "受到的反擊傷害" or "Retaliation damage taken",
    remaining = chinese and "按城市剩餘生命值追加傷害" or "Damage as % of city HP left",
    intercept = chinese and "若攔截成功" or "On interception",
    flank = chinese and "夾擊加成" or "Flanking bonus"
}

-- These modifiers already occur in stock totals. Show the named source once.
function ChmAttackModifier(rows, card)
    for _, row in ipairs(rows) do
        if row.side == 0 and row.card == card then return row.value end
    end
    return 0
end

-- P19 and P24 stay with the unit. Their promotions can contribute to the
-- same unit's generic strength, even if its current owner has neither card.
local function strengthPromotion(row)
    return row.kind == "strength" and (row.card == 79 or row.card == 84)
end

function ChmPromotionStrength(rows, side)
    local total = 0
    for _, row in ipairs(rows) do
        if row.side == side and strengthPromotion(row) then total = total + row.value end
    end
    return total
end

local function valueText(row, mine)
    local kind, value = row.kind, row.value
    local flat = kind == "intercept" or kind == "flatStrength" or kind == "flatDamage" or kind == "flatReceived"
    local incoming = kind == "received" or kind == "flatReceived" or kind == "retaliation"
    local good = (value > 0) == mine
    if incoming then good = not good end
    local color = good and "[COLOR_POSITIVE_TEXT]" or "[COLOR_NEGATIVE_TEXT]"
    local number = (value > 0 and "+" or "") .. value .. (flat and "" or "%")
    local text = color .. number .. "[ENDCOLOR]"
    return mine and " :  " .. text or text .. "  : "
end

function ChmShowCombatBonuses(rows, attacker, defender)
    if not rows then return end
    local shown = {}
    for _, row in ipairs(rows) do
        local mine = row.side == 0
        local stack = mine and attacker or defender
        if not shown[row.side] then
            local title = stack:GetInstance()
            title.Text:SetText("[COLOR_BUILDING_TEXT]" .. heading .. "[ENDCOLOR]")
            title.Value:SetText("")
            shown[row.side] = true
        end
        local item = stack:GetInstance()
        local label = strengthPromotion(row) and promotionStrength or labels[row.kind]
        item.Text:SetText(CHMCombatNames[row.card] .. " · " .. label)
        item.Value:SetText(valueText(row, mine))
    end
end
