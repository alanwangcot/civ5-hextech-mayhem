-- EUI totals individual sources instead of reading the treasury's gross income.
-- Only this script receives the extended formatter, leaving shared Locale intact.
include("CHMTollIncome")
local server, err = Game.ChmLoadEuiTooltipServer()
local function formatIncome(key, ...)
    if key == "TXT_KEY_TP_TOTAL_INCOME" then
        local tolls = Game.ChmGetTollGold()
        return Locale.ConvertTextKey(key, (...) + tolls) .. CHMTollLine(tolls)
    end
    return Locale.ConvertTextKey(key, ...)
end
assert(server, err or "Cannot load EUI tooltip server")(setmetatable(
    {ConvertTextKey = formatIncome}, {__index = Locale}))
