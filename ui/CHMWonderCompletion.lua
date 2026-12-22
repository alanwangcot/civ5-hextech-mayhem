-- Use BNW's wonder popup lifecycle for the installed voice track. Playback
-- is local to this UI and never takes a multiplayer turn timer semaphore.
CHMWonder = {}
local kind = ButtonPopupTypes.BUTTONPOPUP_WONDER_COMPLETED_ACTIVE_PLAYER
local queue, current = {}, nil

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

function CHMWonder.Update(ready)
    if current then
        if not ready then CHMWonder.Skip() end
    elseif ready and #queue>0 then
        start(table.remove(queue,1))
    end
end

Events.SerialEventGameMessagePopup.Add(function(info)
    if info.Type==kind then queue[#queue+1]=info end
end)
Events.GameplaySetActivePlayer.Add(function()
    queue={}
    CHMWonder.Skip()
end)

-- Ctrl+Shift+W in the developer build previews one card at a time.
local preview={"BUILDING_PYRAMID","BUILDING_FORBIDDEN_PALACE","BUILDING_GREAT_WALL"}
local nextPreview=1
function CHMWonder.Preview()
    if current or #queue>0 then return end
    local row=GameInfo.Buildings[preview[nextPreview]]
    Events.SerialEventGameMessagePopup({Type=kind,Data1=row.ID})
    nextPreview=nextPreview%#preview+1
end
