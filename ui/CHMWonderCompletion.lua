-- Use BNW's wonder popup lifecycle for the installed voice track. Playback
-- is local to this UI and never takes a multiplayer turn timer semaphore.
CHMWonder = {}
local kind = ButtonPopupTypes.BUTTONPOPUP_WONDER_COMPLETED_ACTIVE_PLAYER
local queue, current = {}, nil
local toast, timeLeft, hovered

-- Every card uses the still artwork shipped with the installed game.
local function start(info)
    current=info
    local row=GameInfo.Buildings[info.Data1]
    Controls.WonderArt:SetTextureAndResize(row.WonderSplashImage)
    local x,y=Controls.WonderArt:GetSizeVal()
    local scale=math.max(960/x,540/y)
    Controls.WonderArt:SetSizeVal(math.ceil(x*scale),math.ceil(y*scale))
    Controls.WonderKicker:SetText(CHMStrings.TXT_KEY_CHM_UI_WONDER_COMPLETE)
    Controls.WonderSkipLabel:SetText(Locale.ConvertTextKey("TXT_KEY_CLOSE"))
    Controls.WonderName:SetText(Locale.ConvertTextKey(row.Description))
    -- The stock splash indents quotations and pads both ends with blank lines.
    local quote=Locale.ConvertTextKey(row.Quote):gsub("%[TAB%]",""):gsub("\t","")
    quote=quote:gsub("%[NEWLINE%]%s*","[NEWLINE]"):gsub("^%[NEWLINE%]",""):gsub("%[NEWLINE%]$","")
    Controls.WonderQuote:SetText(quote:match("^%s*(.-)%s*$"))
    for _,font in ipairs({"TwCenMT18","TwCenMT16","TwCenMT14"}) do
        Controls.WonderQuote:SetFontByName(font)
        if Controls.WonderQuote:GetSizeY()<=96 then break end
    end
    IconHookup(row.PortraitIndex,80,row.IconAtlas,Controls.WonderSeal)
    if not row.Help and not GetHelpTextForBuilding then include("InfoTooltipInclude") end
    local help=row.Help and Locale.ConvertTextKey(row.Help) or GetHelpTextForBuilding(info.Data1,true,false)
    Controls.WonderSeal:SetToolTipString(help)
    Controls.WonderCaption:SetToolTipString(help)
    Controls.WonderCurtain:SetHide(false)
    Events.SerialEventGameMessagePopupShown(info)
end

function CHMWonder.Skip()
    if not current then return false end
    current=nil
    Controls.WonderCurtain:SetHide(true)
    Controls.WonderArt:UnloadTexture()
    Events.SerialEventGameMessagePopupProcessed.CallImmediate(kind,0)
    return true
end
Controls.WonderSkip:RegisterCallback(Mouse.eLClick,CHMWonder.Skip)

-- Only opening the card should load its art and start BNW's narration.
local function finishToast(view)
    if not toast then return end
    local info=toast
    toast=nil
    if view then start(info)
    else Events.SerialEventGameMessagePopupProcessed.CallImmediate(kind,0) end
end
Controls.WonderToastTitle:SetText(CHMStrings.TXT_KEY_CHM_UI_WONDER_COMPLETE)
Controls.WonderToast:SetToolTipString(CHMStrings.TXT_KEY_CHM_UI_WONDER_TOAST_HINT)
Controls.WonderToast:RegisterCallback(Mouse.eLClick,function() finishToast(true) end)
Controls.WonderToast:RegisterCallback(Mouse.eRClick,function() finishToast(false) end)
Controls.WonderToast:RegisterCallback(Mouse.eMouseEnter,function() hovered=true end)
Controls.WonderToast:RegisterCallback(Mouse.eMouseExit,function() hovered=false end)

function CHMWonder.Update(ready,delta)
    if current then
        if not ready then CHMWonder.Skip() end
    elseif toast then
        if not ready or UI.IsCityScreenUp() then
            hovered=false
        elseif not hovered then
            timeLeft=timeLeft-delta
            if timeLeft<=0 then finishToast(false) end
        end
    elseif ready and #queue>0 then
        local entry=table.remove(queue,1)
        if entry.wartime or CHMUseWarToasts() then
            toast,timeLeft,hovered=entry.info,12,false
            local row=GameInfo.Buildings[toast.Data1]
            Controls.WonderToastName:SetText(Locale.ConvertTextKey(row.Description))
            IconHookup(row.PortraitIndex,45,row.IconAtlas,Controls.WonderToastIcon)
        else start(entry.info) end
    end
    return toast~=nil
end

Events.SerialEventGameMessagePopup.Add(function(info)
    if info.Type==kind then queue[#queue+1]={info=info,wartime=CHMUseWarToasts()} end
end)
Events.GameplaySetActivePlayer.Add(function()
    queue={}
    finishToast(false)
    CHMWonder.Skip()
end)

-- Ctrl+Shift+W in the developer build previews one card at a time.
local preview={"BUILDING_PYRAMID","BUILDING_FORBIDDEN_PALACE","BUILDING_GREAT_WALL"}
local nextPreview=1
function CHMWonder.Preview()
    if current or toast or #queue>0 then return end
    local row=GameInfo.Buildings[preview[nextPreview]]
    start({Type=kind,Data1=row.ID})
    nextPreview=nextPreview%#preview+1
end
