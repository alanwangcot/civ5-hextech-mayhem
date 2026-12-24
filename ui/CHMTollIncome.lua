-- Only show an income line when another team's routes actually pay tolls.
local chinese = string.upper(Locale.GetCurrentLanguage().Type) == "ZH_HANT_HK"
CHMTollLabel = chinese and "過路費" or "Trade route tolls"
function CHMTollLine(amount)
    if amount <= 0 then return "" end
    return "[NEWLINE]  [ICON_BULLET]" .. CHMTollLabel .. "  +" .. amount .. " [ICON_GOLD]"
end
