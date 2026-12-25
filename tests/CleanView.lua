-- Use the actual stock/EUI HUD IDs and a small control harness. The two layouts
-- handle camera keys in different contexts and move several ribbon controls.
local game=assert(os.getenv("CHM_UI_TEST_GAME"))
local eui=os.getenv("CHM_UI_TEST_EUI")
local stock=game.."/Assets/UI/InGame/WorldView/"
local bnw=game.."/Assets/DLC/Expansion2/UI/InGame/"
local function xml(file)
    local f=assert(io.open(file,"rb"))
    local s=f:read("*a")
    f:close()
    return (s:gsub("<!%-%-.-%-%->",""))
end

dofile("ui/CHMCleanView.lua")
local function exercise(size)
    local controls,writes={},0
    local function register(prefix,file)
        for id in xml(file):gmatch(' ID="([^"]+)"') do
            local c={hidden=false}
            function c:IsHidden() return self.hidden end
            function c:SetHide(v) writes=writes+1;self.hidden=v end
            function c:HasFocus() return self.focused end
            function c:SetText(v) self.text=v end
            function c:GetText() return self.text or "" end
            function c:ClearString() self.text="" end
            controls[prefix..id]=c
        end
    end
    register("",bnw.."InGame.xml")
    register("CHMDraft/","ui/CHMDraft.xml")
    register("WorldView/",eui and eui.."/InGame/WorldView.xml" or stock.."WorldView.xml")
    register("WorldView/MPTurnPanel/",stock.."MPTurnPanel.xml")
    register("WorldView/MPList/",stock.."MPList.xml")
    register("WorldView/DiploCorner/",eui and eui.."/ActionInfoPanel/DiploCorner.xml" or bnw.."WorldView/DiploCorner.xml")
    register("WorldView/UnitPanel/",(eui and eui.."/UnitPanel/" or bnw.."WorldView/").."UnitPanel"..size..".xml")
    if eui then register("WorldView/ActionInfoPanel/",eui.."/ActionInfoPanel/ActionInfoPanel.xml") end
    ContextPtr={}
    function ContextPtr:LookUpControl(path)
        return controls[assert(path:match("^/InGame/(.+)$"))]
    end
    local function hidden(id) return assert(controls[id],id):IsHidden() end
    local function untouched()
        for _,id in ipairs({"WorldView","WorldViewControls","ScreenEdgeScrolling","CityBannerManager",
            "UnitFlagManager","GameMenu","GenericPopup","WorldView/MPList/ConfirmKick",
            "WorldView/DiploCorner/ChatPanel","CHMDraft/Shade"}) do assert(not hidden(id),id) end
    end

    local view=CHMCleanView.new()
    local chat=controls["WorldView/DiploCorner/ChatEntry"]
    chat:SetText("Existing chat draft")
    controls["WorldView/EnemyUnitPanel"].hidden=true
    controls["WorldView/DiploCorner/ChatEntry"].focused=true
    assert(view:editing())
    controls["WorldView/DiploCorner/ChatEntry"].focused=false
    assert(not view:editing())
    view:apply("broadcast")
    assert(chat:GetText()=="")
    chat:SetText("a1 ")
    view:clearHiddenChat()
    assert(chat:GetText()=="")
    -- BNW can leave focus on an EditBox after its ancestor is hidden.
    controls["WorldView/DiploCorner/ChatEntry"].focused=true
    assert(not view:editing())
    controls["WorldView/DiploCorner/ChatEntry"].focused=false
    controls["CHMDraft/DevSearch"].focused=true
    assert(view:editing())
    controls["CHMDraft/DevToolbar"].hidden=true
    assert(not view:editing())
    controls["CHMDraft/DevToolbar"].hidden=false
    controls["CHMDraft/Shade"].hidden=true
    assert(not view:editing())
    controls["CHMDraft/Shade"].hidden=false
    controls["CHMDraft/DevSearch"].focused=false
    for _,id in ipairs({"WorldView/DiploCorner","WorldView/ActionInfoPanel","WorldView/InfoCorner",
        "WorldView/MPList/MPListScroll","WorldView/MPTurnPanel/MultiplayerStack","TopPanel",
        "WorldView/MiniMapPanel","CHMDraft/Launcher","CHMDraft/WonderTracker","CHMDraft/WarToasts"}) do
        assert(hidden(id),id)
    end
    assert(hidden((size=="" or eui) and "WorldView/UnitPanel/Base" or "WorldView/UnitPanel"))
    if eui then
        assert(hidden("WorldView/UnitPanel/DarkBorders"))
        assert(hidden("WorldView/ActionInfoPanel/DarkBordersContainer"))
    end
    untouched()
    assert(not hidden("PopupTextContainer") and hidden("PlotHelpManager"))
    view:apply("clean")
    assert(hidden("PopupTextContainer") and hidden("AlertStack") and hidden("PlotHelpManager"))
    if not eui then assert(hidden("WorldView/PlotHelpText")) end
    local changed=writes
    view:apply("clean")
    view:refresh()
    assert(changed==writes)
    controls["WorldView/EnemyUnitPanel"].hidden=false
    view:refresh()
    assert(hidden("WorldView/EnemyUnitPanel"))
    untouched()
    view:apply("broadcast")
    assert(not hidden("PopupTextContainer") and hidden("TopPanel"))
    view:apply("normal")
    assert(chat:GetText()=="Existing chat draft")
    view:clearHiddenChat()
    assert(chat:GetText()=="Existing chat draft")
    for id,c in pairs(controls) do assert(c.hidden==(id=="WorldView/EnemyUnitPanel"),id) end
    controls.TopPanel.hidden=true
    view:apply("clean")
    view:reset()
    view:refresh()
    assert(hidden("TopPanel") and not hidden("AlertStack") and not hidden("CHMDraft/Launcher"))
end
exercise("")
exercise("_small")
print("Observer HUD visibility, clean view and restoration passed",eui and "EUI" or "BNW")
