if CHMInfoTooltipLoaded then return end
CHMInfoTooltipLoaded = true

-- Keep the tooltip implementation selected by the client's interface.
-- EUI's tooltip server sets up its settings and cache before including this file.
local eui, loadError
if UserInterfaceSettings and GameInfoCache and Game and Game.ChmLoadEuiTooltip then
    eui, loadError = Game.ChmLoadEuiTooltip()
end
if loadError then error(loadError) end
if eui then
    eui()
else
    include("CHMStockInfoTooltip")
end
include("CHMCityYieldTooltips")
include("CHMUnitTooltips")
