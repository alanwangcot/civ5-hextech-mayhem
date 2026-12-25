-- One native replay surface, shared by the stock and EUI replay viewers.
-- Paint from the live map only while the local seat is an observer.
CHMObserverMap={}
local C=Controls
local floor,min,max=math.floor,math.min,math.max

local function dimensions(width,deck,height)
    local w,bottom=min(364,floor((width-1008)/2)-28),18
    if width<1280 then w,bottom=150,deck+24 end
    local h=12+floor((w-12)*200/352+0.5)
    -- On short, narrow screens a tall deck can push the map into the
    -- first card. Slide it just inside the rail, keeping clicks aligned.
    local right=18
    if width<1280 and height and height-bottom-h<134+38+230+8 then right=18+344+8 end
    return w,h,bottom,right
end

function CHMObserverMap.reserve(width,deck,height)
    local _,h,bottom,right=dimensions(width,deck,height)
    if right>18 then return deck+20 end
    return h+bottom+8
end

local function rgb(r,g,b) return {r/255,g/255,b/255} end
local mountain,green=rgb(166,173,162),rgb(95,117,96)
local minor,minorCity=rgb(53,61,65),rgb(169,177,163)
local capital,city=rgb(255,204,95),rgb(255,244,208)

local function terrainPalette()
    return {
        [GameInfoTypes.TERRAIN_OCEAN]=rgb(21,54,70),
        [GameInfoTypes.TERRAIN_COAST]=rgb(43,87,100),
        [GameInfoTypes.TERRAIN_GRASS]=green,
        [GameInfoTypes.TERRAIN_PLAINS]=rgb(122,131,95),
        [GameInfoTypes.TERRAIN_DESERT]=rgb(169,150,110),
        [GameInfoTypes.TERRAIN_TUNDRA]=rgb(116,138,134),
        [GameInfoTypes.TERRAIN_SNOW]=rgb(156,176,181)
    }
end

local function territory(owner)
    local p=Players[owner]
    if p:IsMinorCiv() then return minor end
    local _,flag=p:GetPlayerColors()
    -- Keep very dark flags clear of the ocean and pale ones below the city dots.
    return {0.13+0.70*flag.x,0.15+0.70*flag.y,0.16+0.70*flag.z}
end

local function paint(self,first,last,visit)
    local atlas=C.CHMMapAtlas
    local colors,terrain,owners=self.colors,self.terrain,self.owners
    local getPlot=Map.GetPlotByIndex
    for i=first,last do
        local plot=getPlot(i)
        local id,ground=plot:GetOwner(),plot:GetTerrainType()
        if visit then visit(plot,i,id) end
        local color
        if id>=0 then
            color=owners[id]
            if not color then
                color=territory(id)
                owners[id]=color
            end
            if plot:IsCity() then
                color=color==minor and minorCity or plot:GetPlotCity():IsCapital() and capital or city
            end
        else
            color=plot:IsMountain() and mountain or self.palette[ground] or green
        end
        if colors[i]~=color or terrain[i]~=ground then
            atlas:SetPlot(i%self.cols,floor(i/self.cols),ground,color[1],color[2],color[3],1)
            colors[i],terrain[i]=color,ground
        end
    end
end

local function frame(self,x,y,w,h)
    local mark=C.CHMMapFocus
    if w<=0 or h<=0 then mark:SetHide(true);return end
    mark:SetSizeVal(w,h)
    -- In Civ V, XML size F stretches to the whole screen, even inside a
    -- container. Size the four edges against the camera rectangle instead.
    C.CHMMapTop:SetSizeVal(w,1)
    C.CHMMapBottom:SetSizeVal(w,1)
    C.CHMMapLeft:SetSizeVal(1,h)
    C.CHMMapRight:SetSizeVal(1,h)
    C.CHMMapDarkTop:SetSizeVal(w,3)
    C.CHMMapDarkBottom:SetSizeVal(w,3)
    C.CHMMapDarkLeft:SetSizeVal(3,h)
    C.CHMMapDarkRight:SetSizeVal(3,h)
    mark:SetOffsetVal(self.left+x,self.top+y)
    mark:ReprocessAnchoring()
    mark:SetHide(false)
end

local function camera(self)
    -- BNW's getters need a grid argument. Both return plot coordinates,
    -- with Y increasing northward and the far edges clamped to grid size.
    local a=UIManager:GetGameGridTopLeft(0)
    local b=UIManager:GetGameGridBottomRight(0)
    if a.x==self.west and a.y==self.south and b.x==self.east and b.y==self.north then return end
    self.west,self.south,self.east,self.north=a.x,a.y,b.x,b.y
    local sx,sy=self.w/self.cols,self.h/self.rows
    local x=floor(max(0,a.x)*sx+0.5)
    local y=floor(max(0,self.rows-b.y)*sy+0.5)
    frame(self,x,y,min(self.w,floor(b.x*sx+0.5))-x,min(self.h,floor((self.rows-a.y)*sy+0.5))-y)
end

local function layout(self,width,height,deck)
    local w,h,bottom,right=dimensions(width,deck,height)
    self.width,self.height,self.deck=width,height,deck
    self.panelX,self.panelY=width-right-w,height-bottom-h
    C.CHMMapPanel:SetSizeVal(w,h)
    C.CHMMapRuleTop:SetSizeVal(w,1)
    C.CHMMapRuleBottom:SetSizeVal(w,1)
    C.CHMMapPanel:SetOffsetVal(right,bottom)
    -- Point-up hexes, odd rows shifted half a tile east. Letterbox unusual
    -- map shapes and give the click target exactly the same usable rectangle.
    local pitch=min((w-12)/(self.cols+0.5),(h-12)/(self.rows*0.8660254))
    self.w,self.h=floor((self.cols+0.5)*pitch+0.5),floor(self.rows*0.8660254*pitch+0.5)
    self.left,self.top=floor((w-self.w)/2),floor((h-self.h)/2)
    for _,control in ipairs({C.CHMMapAtlas,C.CHMMapHit}) do
        control:SetOffsetVal(self.left,self.top)
        control:SetSizeVal(self.w,self.h)
    end
    C.CHMMapPanel:ReprocessAnchoring()
    self.west=nil
end

local function observer()
    local p=Players[Game.GetActivePlayer()]
    return p and p:IsObserver()
end

function CHMObserverMap.new(onFocus)
    local self={}
    local zh=string.upper(Locale.GetCurrentLanguage().Type)=="ZH_HANT_HK"
    C.CHMMapHit:SetToolTipString(zh and "點選地圖移動鏡頭。金色為首都，白色為城市，灰色為城邦。"
        or "Click to focus. Gold marks capitals, ivory marks cities and grey marks city-states.")

    function self:reset()
        self.cols,self.rows,self.west=nil,nil,nil
        self.colors,self.terrain,self.owners=nil,nil,nil
        C.CHMMapFocus:SetHide(true)
        C.CHMMapPanel:SetHide(true)
    end

    function self:lookAt(plot)
        -- Mark the requested target immediately, before the camera settles.
        -- On the next tick use the actual bounds, including manual pans and zoom.
        if not self.cols then return end
        self.west=nil
        if not plot then C.CHMMapFocus:SetHide(true);return end
        local x=(plot:GetX()+0.5+(plot:GetY()%2)*0.5)*self.w/(self.cols+0.5)
        local y=(self.rows-0.5-plot:GetY())*self.h/self.rows
        local w,h=min(22,self.w),min(16,self.h)
        frame(self,max(0,min(self.w-w,floor(x-w/2+0.5))),max(0,min(self.h-h,floor(y-h/2+0.5))),w,h)
    end

    C.CHMMapHit:RegisterCallback(Mouse.eLClick,function()
        if not self.cols or C.Broadcast:IsHidden() or not observer() then return end
        local mx,my=UIManager:GetMousePos()
        local dx,dy=mx-self.panelX-self.left,my-self.panelY-self.top
        if dx<0 or dy<0 or dx>=self.w or dy>=self.h then return end
        local y=self.rows-1-floor(dy*self.rows/self.h)
        local x=floor(dx*(self.cols+0.5)/self.w-(y%2)*0.5)
        local plot=Map.GetPlot(max(0,min(self.cols-1,x)),y)
        if plot then self:lookAt(plot);onFocus(plot) end
    end)

    function self:update(elapsed,force,visit)
        if not Map or not observer() then
            if self.cols then self:reset() end
            return
        end
        local width,height=UIManager:GetScreenSizeVal()
        local deck=width<1280 and C.CastDeck:GetSizeY() or 0
        if not self.cols then
            self.cols,self.rows=Map.GetGridSize()
            self.colors,self.terrain,self.owners={},{},{}
            self.palette=terrainPalette()
            layout(self,width,height,deck)
            C.CHMMapAtlas:SetMapSize(self.cols,self.rows,0,-1)
            force=true
        elseif self.width~=width or self.height~=height or self.deck~=deck then
            layout(self,width,height,deck)
        end
        local n=self.rows*self.cols
        if force then
            paint(self,0,n-1,visit)
            self.nextPlot=0
            C.CHMMapPanel:SetHide(false)
        else
            -- Sweep in strips over three seconds. Unchanged plots never cross
            -- the drawing API again, including on forced city/turn refreshes.
            local last=min(n,self.nextPlot+math.ceil(n*elapsed/3))
            paint(self,self.nextPlot,last-1,visit)
            self.nextPlot=last%n
        end
        camera(self)
    end
    self:reset()
    return self
end
