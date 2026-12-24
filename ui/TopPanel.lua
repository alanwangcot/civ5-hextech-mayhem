-- Match the panel to the XML selected on this client.
if Controls.TopPanelMask then
    local panel, err = Game.ChmLoadEuiTopPanel()
    assert(panel, err or "Cannot load EUI TopPanel.lua")()
else
    include("CHMTollIncome")
    include("CHMStockTopPanel")
end
