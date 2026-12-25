-- Passive observer overlay. Artwork is loaded only while a toast is visible.
CHMObserverToast={}
function CHMObserverToast.new(L,helpers)
    local C=Controls
    local toast=C.CastWonder
    local self={}
    local duration=8
    local feed,queue={},{}
    local lifetime=5
    local function anchor(x,y)
        local w=math.min(384,x-748)
        local top=x<2050 and 138 or 104
        if x<1280 and y<900 then top=96 end
        return w,top
    end
    local function close()
        if not self.time then return end
        toast:SetHide(true)
        C.CastWonderArt:UnloadTexture()
        self.time=nil
    end
    function self:clear()
        close()
        CHMObserverWonders.clear()
        CHMObserverDiplomacy.update(false)
        queue={}
        for _,row in ipairs(feed) do
            row.event=nil
            row.Row:SetHide(true)
        end
        C.CastFeed:SetHide(true)
    end
    local function fit(label,width,value)
        label:SetFontByName("TwCenMT18")
        label:SetText(value)
        if label:GetSizeX()>width then
            label:SetFontByName("TwCenMT16")
            TruncateString(label,width,value)
        end
    end
    local function layout()
        local x,y=UIManager:GetScreenSizeVal()
        -- Tuck the announcement into the gap next to the east roster.
        -- On narrow maps the minimap may also move into that gap.
        local w,top=anchor(x,y)
        local h=y>=900 and 228 or x<1280 and 108 or y<780 and 126 or 178
        toast:SetSizeVal(w,h)
        toast:SetOffsetVal(374,top)
        C.CastWonderBorder:SetSizeVal(w-4,h-4)
        C.CastWonderCrop:SetSizeVal(w-8,h-8)
        local scale=math.max((w-8)/self.artWidth,(h-8)/self.artHeight)
        C.CastWonderArt:SetSizeVal(math.ceil(self.artWidth*scale),math.ceil(self.artHeight*scale))
        C.CastWonderRibbon:SetSizeVal(w-8,28)
        C.CastWonderPanel:SetSizeVal(w-8,65)
        C.CastWonderLine:SetSizeX(w-8)
        C.CastWonderKicker:SetText(self.kicker)
        TruncateString(C.CastWonderTitle,w-81,self.title)
        fit(C.CastWonderBy,w-81,self.by)
        toast:ReprocessAnchoring()
        self.width,self.height,self.rule,self.bottom=x,y,w-8,top+h
    end
    function self:show(event,p)
        local info=GameInfo.Buildings[event.building]
        local card=CHMObserverWonderSource.card(p,event)
        local civ=helpers.civ(p)
        self.title=Locale.ConvertTextKey(info.Description)
        self.kicker=card==71 and L("WONDER RUSHED","世界奇觀趕工完成")
            or card and L("WONDER GRANTED","獲得世界奇觀") or L("WORLD WONDER","世界奇觀落成")
        if card then
            local augment=CHMObserverWonderSource.name(card,L)
            self.by=L(civ.."  via "..augment,civ.."  透過「"..augment.."」"..(card==71 and "趕工" or "獲得"))
        else
            local where=civ.."  ·  "..event.city
            local count=event.turns or event.observedTurns
            if count and count>0 then
                local turns=tostring(count)
                local suffix=event.turns and L(" in ","  歷時 ") or L(" in at least ","  至少 ")
                suffix=suffix..turns..L(count==1 and " turn" or " turns"," 回合")
                -- Preserve the time even when a player renamed the city.
                local width=math.min(384,UIManager:GetScreenSizeVal()-748)-81
                C.CastWonderBy:SetFontByName("TwCenMT16")
                TruncateString(C.CastWonderBy,width,where,suffix)
                self.by=C.CastWonderBy:GetText()
            else
                self.by=where
            end
        end
        C.CastWonderTurn:SetText(helpers.turnLabel(event.turn,true))
        CivIconHookup(p.id,45,C.CastWonderCrest,C.CastWonderBG,C.CastWonderShadow,false,true)
        C.CastWonderArt:SetTextureAndResize(info.WonderSplashImage)
        self.artWidth,self.artHeight=C.CastWonderArt:GetSizeVal()
        self.time=0
        layout()
        toast:SetAlpha(0)
        toast:SetHide(false)
    end
    -- Public news has its own two slots. A war never waits for the end of
    -- a wonder splash. Keep a slot's age when a resize temporarily hides it.
    function self:push(event)
        queue[#queue+1]={event=event,age=0}
    end
    local function empire(id)
        return Locale.ConvertTextKey(Players[id]:GetCivilizationShortDescription())
    end
    local function bind(row,event,w)
        local title,detail
        local color
        row.Target:SetHide(not event.target)
        row.Augment:SetHide(not event.card)
        CivIconHookup(event.owner,45,row.OwnerCrest,row.OwnerBG,row.OwnerShadow,false,true)
        if event.card then
            title,detail=CHMObserverAlerts.describe(event,L,empire(event.owner))
            CHMObserverAlerts.icon(event,row.Augment)
            color={0.82,0.71,1,1}
        else
            title,detail=CHMObserverDiplomacy.describe(event,L,empire(event.owner),empire(event.target))
            CivIconHookup(event.target,45,row.TargetCrest,row.TargetBG,row.TargetShadow,false,true)
            local hostile=event.kind=="war" or event.kind=="denounce"
            color=hostile and {1,0.56,0.41,1} or {0.53,0.9,0.79,1}
        end
        row.Accent:SetColorVal(unpack(color))
        row.Headline:SetColor(Color(unpack(color)),0)
        local space=w-134
        row.When:SetText(helpers.turnLabel(event.turn,true))
        row.Headline:SetFontByName("TwCenMT20")
        row.Headline:SetText(title)
        if row.Headline:GetSizeX()+row.When:GetSizeX()+10>space then
            row.When:SetHide(true)
            fit(row.Headline,space,title)
        else row.When:SetHide(false) end
        fit(row.Detail,space,detail)
        row.width=w
        row.Row:SetSizeVal(w,64)
        row.Row:ReprocessAnchoring()
    end
    local function news(dt)
        if #queue==0 then return end
        local x,y=UIManager:GetScreenSizeVal()
        local w,top=anchor(x,y)
        if self.time then top=self.bottom+8 end
        local bottom=y-C.CastDeck:GetSizeY()-20
        if x<1280 then bottom=bottom-100 end
        local slots=math.min(2,math.floor((bottom-top+8)/72))
        for i=math.min(slots,#queue),1,-1 do
            local entry=queue[i]
            if entry.started then
                entry.age=entry.age+dt
                if entry.age>=lifetime then table.remove(queue,i) end
            end
        end
        local count=0
        for i=1,2 do
            local row,entry=feed[i],queue[i]
            if i<=slots and entry then
                if not row then
                    row={}
                    ContextPtr:BuildInstanceForControl("CHMCastNotice",row,C.CastFeed)
                    feed[i]=row
                end
                if row.event~=entry.event or row.width~=w then
                    bind(row,entry.event,w)
                    row.event=entry.event
                    row.Row:SetOffsetVal(0,(i-1)*72)
                    row.Row:SetHide(false)
                end
                entry.started=true
                row.Row:SetAlpha(math.min(1,(entry.age+0.01)/0.18,(lifetime-entry.age)/0.45))
                count=count+1
            elseif row and row.event then
                row.event=nil
                row.Row:SetHide(true)
            end
        end
        if count>0 and (self.feedTop~=top or self.feedWidth~=w) then
            self.feedTop,self.feedWidth=top,w
            C.CastFeed:SetOffsetVal(374,top)
            C.CastFeed:SetSizeVal(w,136)
            C.CastFeed:ReprocessAnchoring()
        end
        C.CastFeed:SetHide(count==0)
    end
    function self:tick(dt)
        if self.time then
            local x,y=UIManager:GetScreenSizeVal()
            if x~=self.width or y~=self.height then layout() end
            self.time=self.time+dt
            if self.time>=duration then close() end
        end
        news(dt)
        if not self.time then return end
        toast:SetAlpha(math.min(1,self.time/0.25,(duration-self.time)/0.55))
        C.CastWonderTimer:SetSizeX(math.max(1,math.floor(self.rule*(1-self.time/duration))))
    end
    return self
end
