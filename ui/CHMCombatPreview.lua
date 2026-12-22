include("CHMCombatNames")

local chinese = string.upper(Locale.GetCurrentLanguage().Type) == "ZH_HANT_HK"
local heading = chinese and "來自海克斯的加成" or "From Augments"
local strength = chinese and "戰鬥力" or "Strength"
local damage = chinese and "造成傷害" or "Damage dealt"
local received = chinese and "受到傷害" or "Damage taken"
local labels = {
    strength = strength, flatStrength = strength,
    damage = damage, flatDamage = damage,
    received = received, flatReceived = received,
    retaliation = chinese and "受到的反擊傷害" or "Retaliation damage taken",
    remaining = chinese and "按城市剩餘生命值追加傷害" or "Damage as % of city HP left",
    flank = chinese and "夾擊加成" or "Flanking bonus"
}

-- These modifiers already occur in stock totals. Show the named source once.
function ChmAttackModifier(rows, card)
    for _, row in ipairs(rows) do
        if row.side == 0 and row.card == card then return row.value end
    end
    return 0
end

local function valueText(row, mine)
    local kind, value = row.kind, row.value
    local flat = kind == "flatStrength" or kind == "flatDamage" or kind == "flatReceived"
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
        item.Text:SetText(CHMCombatNames[row.card] .. " · " .. labels[row.kind])
        item.Value:SetText(valueText(row, mine))
    end
end
