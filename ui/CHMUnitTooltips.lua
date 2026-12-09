-- S123 Fox Apostles cost Faith and Gold. The purchase button shows the Faith price;
-- add the selected city's Gold part (GetUnitPurchaseCost) to the unit tooltip.
local apostle = GameInfo.Units.UNIT_CHM_FOX_APOSTLE
if not apostle or not GetHelpTextForUnit then return end
local chinese = string.upper(Locale.GetCurrentLanguage().Type) == "ZH_HANT_HK"
local helpText = GetHelpTextForUnit

function GetHelpTextForUnit(unitID, ...)
    local text = helpText(unitID, ...)
    local city = unitID == apostle.ID and UI.GetHeadSelectedCity()
    if not city then return text end
    local gold = city:GetUnitPurchaseCost(unitID)
    local line = chinese and ("另需 " .. gold .. " [ICON_GOLD] 金幣") or ("Also costs " .. gold .. " [ICON_GOLD] Gold")
    if Players[city:GetOwner()]:GetGold() < gold then
        line = "[COLOR_WARNING_TEXT]" .. line .. "[ENDCOLOR]"
    end
    return text .. "[NEWLINE]" .. line
end
