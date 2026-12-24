-- Exercise the actual BNW tooltip, the EUI formatter and the overview row.
local root = assert(os.getenv("CHM_UI_TEST_TEXT")) .. "/"
local language = assert(os.getenv("CHM_UI_TEST_LANG"))
local eui = os.getenv("CHM_UI_TEST_EUI")
local tolls, display, amount, hidden, label
local function zero() return 0 end
local function format(key, value) return key .. "=" .. tostring(value) end
Locale = {ConvertTextKey = format, GetCurrentLanguage = function() return {Type=language} end}
Game = {GetActivePlayer = zero, ChmGetTollGold = function() return tolls end}
Players = {[0] = setmetatable({
    IsAnarchy = function() return false end,
    GetGoldPerTurnFromReligion = function() return 3 end
}, {__index = function() return zero end})}
Teams, UI, OptionsManager = {}, {GetHeadSelectedCity = zero}, {IsNoBasicHelp=function() return true end}
tipControlTable = {
    TooltipLabel = {SetText = function(_, s) display = s end},
    TopPanelMouseover = {SetHide = zero, DoAutoSize = zero}
}
Controls = {
    CHMTollIncome = {SetHide = function(_, v) hidden = v end},
    CHMTollName = {SetText = function(_, v) label = v end},
    CHMTollValue = {SetText = function(_, v) amount = v end}
}
local function part(file, start, stop)
    local f = assert(io.open(file, "rb"))
    local data = f:read("*a")
    f:close()
    local i = assert(data:find(start, 1, true))
    local j = assert(data:find(stop, i+1, true))
    return assert(loadstring(data:sub(i, j-1)))
end
function include(name)
    if name == "CHMStockTopPanel" then
        part(root .. name .. ".lua", "function GoldTipHandler", "-- Happiness Tooltip")()
    else
        dofile("ui/" .. name .. ".lua")
    end
end
local overview = part(root .. "EconomicGeneralInfo.lua", "local tolls = ", "local religionGPT = ")
dofile("ui/TopPanel.lua")
local formatter
Game.ChmLoadEuiTooltipServer = function() return function(l) formatter = l.ConvertTextKey end end
dofile("ui/EUI_tooltip_server.lua")
assert(Locale.ConvertTextKey == format and formatter("other", 2) == "other=2")
if eui then
    local f = assert(io.open(eui .. "/zEUI/EUI_tooltip_server.lua", "rb"))
    assert(loadstring("local Locale = ...\n" .. f:read("*a")))
    f:close()
    Controls.TopPanelMask = {}
    local loaded = false
    Game.ChmLoadEuiTopPanel = function() return function() loaded = true end end
    dofile("ui/TopPanel.lua")
    assert(loaded)
end
local expected = language == "ZH_HANT_HK" and "過路費" or "Trade route tolls"
for _, n in ipairs({0, 4, 0}) do
    tolls = n
    GoldTipHandler()
    local line = formatter("TXT_KEY_TP_TOTAL_INCOME", 3)
    for _, text in ipairs({display, line}) do
        assert(text:find("TXT_KEY_TP_TOTAL_INCOME=" .. (3+n), 1, true))
        assert((text:find(expected, 1, true) ~= nil) == (n>0))
    end
    assert(display:find("TXT_KEY_TP_GOLD_FROM_RELIGION=3", 1, true))
    overview()
    assert(hidden == (n==0) and amount==n and label==expected)
end
print("Toll Road income, localized Gold tooltips and economic overview passed")
