-- Use BNW's wonder popup lifecycle for the installed voice track. Playback
-- is local to this UI and never takes a multiplayer turn timer semaphore.
CHMWonder = {}
local kind = ButtonPopupTypes.BUTTONPOPUP_WONDER_COMPLETED_ACTIVE_PLAYER
local art = {BUILDING_PYRAMID="Pyramids", BUILDING_FORBIDDEN_PALACE="Palace", BUILDING_GREAT_WALL="Wall"}
-- Animate for the same interval in every language. The popup owns
-- the stock soundtrack and keeps playing it until dismissal.
local duration = 15
local movies = {
    ALHAMBRA=true,
    ANGKOR_WAT=true,
    BIG_BEN=true,
    BOROBUDUR=true,
    BRANDENBURG_GATE=true,
    BROADWAY=true,
    CHICHEN_ITZA=true,
    CN_TOWER=true,
    COLOSSUS=true,
    CRISTO_REDENTOR=true,
    EIFFEL_TOWER=true,
    FORBIDDEN_PALACE=true,
    GLOBE_THEATER=true,
    GREAT_FIREWALL=true,
    GREAT_LIBRARY=true,
    GREAT_LIGHTHOUSE=true,
    GREAT_WALL=true,
    HAGIA_SOPHIA=true,
    HANGING_GARDEN=true,
    HIMEJI_CASTLE=true,
    HUBBLE=true,
    INTERNATIONAL_SPACE_STATION=true,
    KREMLIN=true,
    LEANING_TOWER=true,
    LOUVRE=true,
    MACHU_PICHU=true,
    MAUSOLEUM_HALICARNASSUS=true,
    MOSQUE_OF_DJENNE=true,
    NEUSCHWANSTEIN=true,
    NOTRE_DAME=true,
    ORACLE=true,
    PARTHENON=true,
    PENTAGON=true,
    PETRA=true,
    PORCELAIN_TOWER=true,
    PRORA_RESORT=true,
    PYRAMID=true,
    RED_FORT=true,
    SISTINE_CHAPEL=true,
    STATUE_OF_LIBERTY=true,
    STATUE_ZEUS=true,
    STONEHENGE=true,
    SYDNEY_OPERA_HOUSE=true,
    TAJ_MAHAL=true,
    TEMPLE_ARTEMIS=true,
    TERRACOTTA_ARMY=true,
    UFFIZI=true,
}
local queue, current = {}, nil
local elapsed, painted, evenFrame, oddFrame
local movie, camera, continuous, siteFrame, sitePage
CHMWonder.Cameras = {}

-- Stretch just the inner 320 x 180 of each padded BC1 cell. Alternate layers
-- so an update that jumps over several frames can seek directly to the next pair.
local function frameAt(image,index)
    if index==48 then
        image:SetTexture(movie.."_Final.dds")
        image:SetTextureSizeVal(960,540)
        image:SetTextureOffsetVal(0,0)
    else
        image:SetTextureSizeVal(320,180)
        image:SetTextureOffsetVal(2+index%6*324,2+math.floor(index/6)*184)
    end
    image:NormalizeTexture()
end
local function ease(t)
    t=math.min(1,math.max(0,t))
    return t*t*(3-2*t)
end

-- Both samples see the same moving rectangle in world coordinates. The
-- extra painted margin in each cell covers the trip to its neighbours.
local function project(image,view,x,y,scale)
    local width=view[4]*scale
    image:SetSizeVal(math.floor(width+0.5),math.floor(width*9/16+0.5))
    image:SetOffsetVal(math.floor((view[1]-x)*scale+0.5),math.floor((view[2]-y)*scale+0.5))
end

-- The Paris shot has a static workyard, the completed structure below
-- the crew and one opaque moving patch. All share one world coordinate
-- system. Only the lens is interpolated between construction frames.
local function region(image,u,v,w,h)
    image:SetTextureSizeVal(w,h)
    image:SetTextureOffsetVal(u,v)
    image:NormalizeTexture()
end
local function site(progress)
    local phase=progress*360
    local frame=math.min(359,math.floor(phase))
    local a,b=camera[frame+1],camera[frame+2]
    local t=phase-frame
    local x=a[1]+t*(b[1]-a[1])
    local y=a[2]+t*(b[2]-a[2])
    local scale=960/(a[3]+t*(b[3]-a[3]))
    local page,w,h,top,finished=a[4],a[7],a[8],a[9],a[10]
    local background,base,crew=Controls.WonderArt,Controls.WonderWorks,Controls.WonderMotion
    local function place(image,width,height,worldY)
        image:SetSizeVal(2*math.floor(width*scale/2+0.5),2*math.floor(height*scale/2+0.5))
        image:SetOffsetVal(math.floor((832-x)*scale+0.5),math.floor((worldY+height/2-y)*scale+0.5))
    end
    if siteFrame~=frame then
        if not siteFrame or (sitePage~=0 and page==0) then
            region(background,0,page==0 and 936 or 0,1664,936)
        end
        base:SetHide(page==0 or finished==936)
        crew:SetHide(page==0)
        if page~=0 then
            if finished<936 then
                -- Overlap by one BC1 block to cover pixel rounding at the join.
                region(base,0,936+finished-4,1664,940-finished)
            end
            if sitePage~=page then
                crew:SetTexture(movie..(page==1 and "" or "_"..page)..".dds")
            end
            region(crew,a[5],a[6],w,h)
        end
        siteFrame,sitePage=frame,page
    end
    place(background,1664,936,0)
    if page==0 then return end
    if finished<936 then place(base,1664,940-finished,finished-4) end
    place(crew,w,h,top)
end

local function animate()
    local progress=elapsed/duration
    local caption=(movie or painted) and ease((progress-0.84)/0.06) or ease((elapsed-0.3)/1.1)
    if continuous then
        site(progress)
    elseif movie then
        local phase=48*progress
        local frame=math.min(47,math.floor(phase))
        local even,odd=frame+frame%2,frame+1-frame%2
        if evenFrame~=even then
            frameAt(Controls.WonderArt,even)
            evenFrame=even
        end
        if oddFrame~=odd then
            frameAt(Controls.WonderWorks,odd)
            oddFrame=odd
        end
        local mix=phase-frame
        if camera then
            local a,b=camera[frame+1],camera[frame+2]
            local x=a[1]+mix*(b[1]-a[1])
            local y=a[2]+mix*(b[2]-a[2])
            local scale=960/(a[3]+mix*(b[3]-a[3]))
            project(Controls.WonderArt,camera[even+1],x,y,scale)
            project(Controls.WonderWorks,camera[odd+1],x,y,scale)
        end
        Controls.WonderWorks:SetAlpha(frame%2==0 and mix or 1-mix)
    elseif painted then
        local phase=15*progress
        local frame=math.min(14,math.floor(phase))
        local mix=ease((phase-frame-0.1)/0.8)
        -- The opaque back layer holds even stages. Only replace the hidden
        -- texture between dissolves, including when an update skips stages.
        local even,odd=frame+frame%2,frame+1-frame%2
        if evenFrame~=even then
            Controls.WonderArt:SetTextureAndResize(string.format("CHM_Wonder%s%02d.dds",painted,even))
            evenFrame=even
        end
        if oddFrame~=odd then
            Controls.WonderWorks:SetTextureAndResize(string.format("CHM_Wonder%s%02d.dds",painted,odd))
            oddFrame=odd
        end
        Controls.WonderWorks:SetAlpha(frame%2==0 and mix or 1-mix)
        local finish=elapsed-duration+1.1
        Controls.WonderLight:SetAlpha(0.36*ease((finish+1.1)/0.9)*(1-ease((finish+0.2)/1.3)))
    end
    Controls.WonderCaption:SetAlpha(caption)
    Controls.WonderCurtain:SetAlpha(ease(elapsed/0.45))
    Controls.WonderProgress:SetSizeX(math.max(1,math.floor(960*progress)))
end

local function start(info)
    current=info
    local row=GameInfo.Buildings[info.Data1]
    local key=row.Type:sub(10)
    elapsed=0
    movie=CHMWonder.Rendered and movies[key] and ("CHM_W_"..key)
    camera=movie and CHMWonder.Cameras[key]
    continuous=camera and #camera==361
    painted=not movie and art[row.Type]
    Controls.WonderWorks:SetHide(not (movie or painted))
    Controls.WonderLight:SetHide(not painted)
    evenFrame,oddFrame=nil,nil
    if continuous then
        siteFrame,sitePage=nil,nil
        Controls.WonderArt:SetTexture(movie.."_Final.dds")
        Controls.WonderWorks:SetTexture(movie.."_Final.dds")
        Controls.WonderWorks:SetAlpha(1)
    elseif movie then
        for _,image in ipairs({Controls.WonderArt,Controls.WonderWorks}) do
            image:SetTexture(movie..".dds")
            image:SetSizeVal(960,540)
        end
    elseif not painted then
        Controls.WonderArt:SetTextureAndResize(row.WonderSplashImage)
        local x,y=Controls.WonderArt:GetSizeVal()
        local scale=math.max(960/x,540/y)
        Controls.WonderArt:SetSizeVal(math.ceil(x*scale),math.ceil(y*scale))
    end
    Controls.WonderKicker:SetText(CHMStrings.TXT_KEY_CHM_UI_WONDER_COMPLETE)
    Controls.WonderSkipLabel:SetText(CHMStrings.TXT_KEY_CHM_UI_WONDER_SKIP)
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
    animate()
    Controls.WonderCurtain:SetHide(false)
    Events.SerialEventGameMessagePopupShown(info)
end

function CHMWonder.Skip()
    if not current then return false end
    current=nil
    Controls.WonderCurtain:SetHide(true)
    if movie then
        for _,image in ipairs({Controls.WonderArt,Controls.WonderWorks}) do
            if camera then
                image:SetSizeVal(960,540)
                image:SetOffsetVal(0,0)
            end
            image:SetTextureOffsetVal(0,0)
            image:SetTextureSizeVal(960,540)
            image:NormalizeTexture()
        end
    end
    if continuous then
        Controls.WonderMotion:SetHide(true)
        Controls.WonderMotion:UnloadTexture()
    end
    Controls.WonderArt:UnloadTexture()
    if movie or painted then Controls.WonderWorks:UnloadTexture() end
    Events.SerialEventGameMessagePopupProcessed.CallImmediate(kind,0)
    return true
end
Controls.WonderSkip:RegisterCallback(Mouse.eLClick,CHMWonder.Skip)

function CHMWonder.Update(delta,ready)
    if current then
        if not ready then CHMWonder.Skip();return end
        -- Keep the popup open while the rest of the stock track plays.
        -- Only dismissal releases the artwork and advances the queue.
        if elapsed==duration then return end
        elapsed=math.min(duration,elapsed+delta)
        animate()
        if elapsed==duration then
            Controls.WonderSkipLabel:SetText(Locale.ConvertTextKey("TXT_KEY_CLOSE"))
        end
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

-- The developer shortcut previews one card per press. Never put 47 test
-- popups in front of a real completion or another player's turn.
local preview, nextPreview = {}, 1
function CHMWonder.Preview()
    if current or #queue>0 then return end
    if #preview==0 then
        for key in pairs(movies) do
            local name="BUILDING_"..key
            if (CHMWonder.Rendered or art[name]) and GameInfo.Buildings[name] then
                preview[#preview+1]=name
            end
        end
        table.sort(preview)
        for i,name in ipairs(preview) do
            if name=="BUILDING_PYRAMID" then
                table.insert(preview,1,table.remove(preview,i))
                break
            end
        end
    end
    local row=GameInfo.Buildings[preview[nextPreview]]
    Events.SerialEventGameMessagePopup({Type=kind,Data1=row.ID})
    nextPreview=nextPreview%#preview+1
end
