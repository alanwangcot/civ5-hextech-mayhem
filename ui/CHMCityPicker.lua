-- Included by CHMObserver. Keep only scalar city identities between updates:
-- a capture or razing can invalidate the Lua city object before a click.
CHMCityPicker={}
local minors=-1

local function cityOrder(a,b)
    if a.capital~=b.capital then return a.capital end
    if a.owner~=b.owner then return a.owner<b.owner end
    if a.pop~=b.pop then return a.pop>b.pop end
    if a.founded~=b.founded then return a.founded<b.founded end
    return a.id<b.id
end

local function scan()
    local owners,cities={},{}
    -- Major slots precede minor slots. MAX_CIV_PLAYERS excludes barbarians.
    for id=0,GameDefines.MAX_CIV_PLAYERS-1 do
        local p=Players[id]
        if p and p:IsAlive() and not p:IsObserver() then
            local n=0
            for city in p:Cities() do
                n=n+1
                cities[#cities+1]={owner=id,id=city:GetID(),x=city:GetX(),y=city:GetY(),
                    founded=city:GetGameTurnFounded(),name=city:GetName(),pop=city:GetPopulation(),
                    capital=city:IsCapital()}
            end
            if n>0 then
                owners[id]={name=p:GetCivilizationShortDescription(),minor=p:IsMinorCiv(),
                    nick=p:GetNickName(),count=n}
            end
        end
    end
    table.sort(cities,cityOrder)
    return owners,cities
end

local function changed(old,rows)
    if not old then return true end
    for i,row in pairs(rows) do
        local prior=old[i]
        if not prior then return true end
        for key,value in pairs(row) do
            if prior[key]~=value then return true end
        end
    end
    for i in pairs(old) do if not rows[i] then return true end end
    return false
end

local function resize(panel,stack,position)
    stack:CalculateSize()
    stack:ReprocessAnchoring()
    panel:CalculateInternalSize()
    panel:SetScrollValue(position)
end

function CHMCityPicker.new(L,focus,close)
    local C=Controls
    local picker={}
    local filters=InstanceManager:new("CHMCPFilter","Row",C.CHMCPFilters)
    local places=InstanceManager:new("CHMCPCity","Row",C.CHMCPCities)
    local shown,selected,owners,cities=false,nil,nil,nil
    local selectOwner

    local function jump(row)
        if not shown then return end
        local p=Players[row.owner]
        local city=p and p:GetCityByID(row.id)
        if city and city:GetX()==row.x and city:GetY()==row.y and city:GetGameTurnFounded()==row.founded then
            focus(row.owner,row.id)
        else
            picker:refresh()
        end
    end

    local function draw(reset)
        local left=C.CHMCPFilterScroll:GetScrollValue()
        local right=reset and 0 or C.CHMCPCityScroll:GetScrollValue()
        C.CHMCPAllMark:SetHide(selected~=nil)
        C.CHMCPMinorMark:SetHide(selected~=minors)
        filters:ResetInstances()
        for id=0,GameDefines.MAX_CIV_PLAYERS-1 do
            local p=owners[id]
            if p then
                local row=filters:GetInstance()
                CivIconHookup(id,32,row.Crest,row.BG,row.Shadow,false,true)
                row.Selected:SetHide(selected~=id)
                TruncateString(row.Civ,93,p.name)
                row.Count:SetText(tostring(p.count))
                local hint=p.minor and L("City-state","城邦") or p.nick
                row.Row:SetToolTipString(p.name..(hint~="" and "  /  "..hint or ""))
                row.Row:RegisterCallback(Mouse.eLClick,function() selectOwner(id) end)
            end
        end
        resize(C.CHMCPFilterScroll,C.CHMCPFilters,left)

        places:ResetInstances()
        local count=0
        for _,city in ipairs(cities) do
            local p=owners[city.owner]
            if not selected or selected==city.owner or (selected==minors and p.minor) then
                count=count+1
                local row=places:GetInstance()
                local title=(city.capital and "[ICON_CAPITAL] " or "")..city.name
                row.Capital:SetHide(not city.capital)
                TruncateString(row.City,149,title)
                TruncateString(row.Civ,100,p.name)
                row.Pop:SetText(tostring(city.pop))
                row.Row:SetToolTipString(title.."   /   "..p.name.."   /   [ICON_CITIZEN] "..city.pop)
                row.Row:RegisterCallback(Mouse.eLClick,function() jump(city) end)
            end
        end
        C.CHMCPCitiesTitle:SetText(L("Cities","城市").."  "..count)
        C.CHMCPEmpty:SetHide(count>0)
        resize(C.CHMCPCityScroll,C.CHMCPCities,right)
    end

    selectOwner=function(id)
        if not shown or id==selected then return end
        selected=id
        draw(true)
    end
    function picker:refresh()
        if not shown then return end
        local nextOwners,nextCities=scan()
        if not changed(owners,nextOwners) and not changed(cities,nextCities) then return end
        owners,cities=nextOwners,nextCities
        local lost=selected and selected~=minors and not owners[selected]
        if lost then selected=nil end
        draw(lost)
    end
    function picker:isOpen() return shown end
    function picker:show()
        shown=true
        C.CHMCPPanel:SetHide(false)
        self:refresh()
    end
    function picker:hide()
        shown=false
        C.CHMCPPanel:SetHide(true)
    end
    function picker:reset()
        self:hide()
        selected,owners,cities=nil,nil,nil
        C.CHMCPFilterScroll:SetScrollValue(0)
        C.CHMCPCityScroll:SetScrollValue(0)
    end

    C.CHMCPTitle:SetText(L("Find a city","定位城市"))
    C.CHMCPHint:SetText(L("Capitals first, then by population","首都置頂，其餘依各文明人口排序"))
    C.CHMCPAllText:SetText(L("All","全部"))
    C.CHMCPMinorText:SetText(L("City-states","城邦"))
    C.CHMCPCivTitle:SetText(L("Civilization","文明"))
    C.CHMCPPopTitle:SetText(L("Pop.","人口"))
    C.CHMCPEmpty:SetText(L("No cities yet","尚無城市"))
    C.CHMCPClose:SetToolTipString(L("Close","關閉"))
    C.CHMCPClose:RegisterCallback(Mouse.eLClick,close)
    C.CHMCPAll:RegisterCallback(Mouse.eLClick,function() selectOwner(nil) end)
    C.CHMCPMinor:RegisterCallback(Mouse.eLClick,function() selectOwner(minors) end)
    return picker
end
