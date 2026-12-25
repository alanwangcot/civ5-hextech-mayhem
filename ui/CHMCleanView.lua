-- Keep InGame and WorldView alive. BNW dispatches pan and zoom from WorldView,
-- EUI dispatches them from InGame. Both host popups outside these HUD elements.
CHMCleanView={}
CHMCleanView.__index=CHMCleanView

local hud={
    "TopPanel","PlotHelpManager","WorldView/PlotHelpText","WorldView/NewTurn","WorldView/InfoCorner","WorldView/DiploCorner",
    "WorldView/MiniMapPanel","WorldView/ActionInfoPanel","WorldView/EnemyUnitPanel",
    -- Hide the contents of these panels so the game can still manage their
    -- outer visibility, score-list preference and multiplayer callbacks.
    "WorldView/MPTurnPanel/MultiplayerStack","WorldView/MPList/MPListScroll",
    "WorldView/UnitPanel/Base",
    -- EUI reparents its two ribbon backdrops to WorldViewControls.
    "WorldView/UnitPanel/DarkBorders","WorldView/ActionInfoPanel/DarkBordersContainer",
    "CHMDraft/Launcher","CHMDraft/WonderTracker","CHMDraft/WarToasts",
}
local transient={"AlertStack","PopupTextContainer"}

local function lookup(path)
    return ContextPtr:LookUpControl("/InGame/"..path)
end

local function capture(paths)
    local state={}
    for _,path in ipairs(paths) do
        local control=lookup(path)
        -- The stock small-interface unit panel has no Base container.
        if not control and path=="WorldView/UnitPanel/Base" then control=lookup("WorldView/UnitPanel") end
        -- EUI omits BNW's PlotHelpText, BNW has no EUI ribbon backdrops.
        if control then
            state[#state+1]={control=control,hidden=control:IsHidden()}
        end
    end
    return state
end

local function setVisibility(state,restore)
    if not state then return end
    for _,entry in ipairs(state) do
        local hidden=not restore or entry.hidden
        if entry.control:IsHidden()~=hidden then entry.control:SetHide(hidden) end
    end
end

function CHMCleanView.new()
    return setmetatable({mode="normal"},CHMCleanView)
end

-- Hiding a parent does not necessarily clear its edit box's keyboard focus.
local function editing(panel,field)
    local parent=lookup(panel)
    if not parent or parent:IsHidden() then return false end
    local box=lookup(field)
    return box and not box:IsHidden() and box:HasFocus() or false
end

function CHMCleanView:editing()
    if editing("WorldView/DiploCorner","WorldView/DiploCorner/ChatEntry") then return true end
    local shade=lookup("CHMDraft/Shade")
    return shade and not shade:IsHidden() and editing("CHMDraft/DevToolbar","CHMDraft/DevSearch") or false
end

-- Hover previews and the wonder tracker can show themselves between updates.
function CHMCleanView:refresh()
    setVisibility(self.hud,false)
    setVisibility(self.transient,false)
end

-- A hidden ChatEntry can keep receiving characters, even when disabled.
-- Keep the original draft out of its send buffer until chat is visible again.
function CHMCleanView:clearHiddenChat()
    if self.chat and self.corner:IsHidden() and self.chat:GetText()~="" then
        self.chat:ClearString()
    end
end

function CHMCleanView:apply(mode)
    if mode==self.mode then return end
    if mode=="normal" then self:reset();return end
    if not self.hud then
        self.hud=capture(hud)
        self.corner=lookup("WorldView/DiploCorner")
        self.chat=self.corner and lookup("WorldView/DiploCorner/ChatEntry")
        if self.chat then self.draft=self.chat:GetText() end
    end
    if mode=="clean" then
        self.transient=capture(transient)
    else
        setVisibility(self.transient,true)
        self.transient=nil
    end
    self.mode=mode
    self:refresh()
    self:clearHiddenChat()
end

function CHMCleanView:reset()
    if self.chat then
        self:clearHiddenChat()
        if self.draft~="" then self.chat:SetText(self.draft) end
        self.chat,self.corner,self.draft=nil,nil,nil
    end
    setVisibility(self.transient,true)
    setVisibility(self.hud,true)
    self.mode,self.hud,self.transient="normal",nil,nil
end
