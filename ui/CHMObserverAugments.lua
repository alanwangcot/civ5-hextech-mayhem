-- Spectators see only public, completed picks. The native ledger already
-- excludes revoked cards, lost augments and another player's private offers.
CHMObserverAugments={}

local function ledger(rosters)
    local picks={}
    for _,e in ipairs(Game.ChmGetHistory()) do
        if e.action=="pick" or e.action=="auto" or e.action=="bonus" then
            local list=picks[e.player] or {}
            list[#list+1]=e
            picks[e.player]=list
        end
    end
    local rows,most={},0
    for side,roster in ipairs(rosters) do
        for _,p in ipairs(roster) do
            local list=picks[p.id] or {}
            if Game.ChmGetDevGrants then
                for _,e in ipairs(Game.ChmGetDevGrants(p.id)) do
                    list[#list+1]=e
                end
            end
            rows[#rows+1]={player=p,side=side,picks=list}
            most=math.max(most,#list)
        end
    end
    return rows,most
end

local tierKeys={"SILVER","GOLD","PRISMATIC"}
local rewards={"GOLD","PROD","FOOD","CULTURE","FAITH","SCIENCE"}
local function description(e,info)
    if not info then return "" end
    local base="TXT_KEY_CHM_"..info.code
    local stage="_R"..(e.powerRound or e.round)
    local detail=CHMStrings[base.."_DETAIL"..stage] or CHMStrings[base.."_HELP"..stage] or ""
    -- Include the actual rolled prize or unit, not just the range of possibilities.
    if info.code=="G26" and rewards[e.prize] then
        local prize=CHMStrings[base.."_"..rewards[e.prize]..stage]
        local preview=CHMStrings[base.."_PREVIEW"]
        if prize and preview then detail=preview:gsub("{1_[^}]+}",function() return prize end) end
    elseif e.unit and GameInfo.Units[e.unit] then
        local preview=CHMStrings[base.."_PREVIEW"..stage]
        if preview then
            local unit=Locale.ConvertTextKey(GameInfo.Units[e.unit].Description)
            detail=preview:gsub("{1_[^}]+}",function() return unit end).."[NEWLINE]"..detail
        end
    end
    return detail
end

function CHMObserverAugments.new(L,helpers,colors,refresh)
    local C=Controls
    local players=InstanceManager:new("CHMCasterAugmentPlayer","Row",C.AugmentGrid)
    local picks=InstanceManager:new("CHMCasterAugment","Row",C.AugmentGrid)
    local self={page={players=1,picks=1},pages={players=1,picks=1}}
    local tiers={Color(0.79,0.88,0.92,1),Color(1,0.82,0.42,1),Color(0.84,0.71,1,1)}
    local sides={L("West","西隊"),L("East","東隊")}
    C.AugmentHint:SetText(L("Hextech augments   ·   Hover over a pick for its effect",
        "海克斯符文   ·   滑鼠移至符文上查看效果"))
    local function pager(key,index,caption)
        C["Augment"..key.."Page"]:RegisterCallback(Mouse.eLClick,function()
            self.page[index]=self.page[index]%self.pages[index]+1
            refresh()
        end)
        return function(total,count)
            local pages=math.max(1,math.ceil(total/count))
            self.page[index]=math.min(self.page[index],pages)
            self.pages[index]=pages
            C["Augment"..key.."Page"]:SetHide(pages==1)
            C["Augment"..key.."Text"]:SetText(caption.."  "..self.page[index].."/"..pages.."  >")
            return (self.page[index]-1)*count
        end
    end
    local playerPage=pager("Players","players",L("Players","選手"))
    local pickPage=pager("Picks","picks",L("Picks","符文"))
    function self:reset()
        self.page.players,self.page.picks=1,1
    end
    local function drawPick(e,x,y,width,owner,empty)
        local cell=picks:GetInstance()
        cell.Row:SetOffsetVal(x,y)
        cell.Row:SetSizeVal(width-2,46)
        cell.Face:SetSizeVal(width-2,46)
        cell.Hover:SetSizeVal(width-2,46)
        cell.Row:ReprocessAnchoring()
        if not e then
            cell.Round:SetText("")
            cell.Name:SetText(empty and L("No picks yet","尚未選取符文") or "-")
            cell.Name:SetOffsetVal(0,12)
            cell.Name:SetColor(Color(0.6,0.71,0.73,1),0)
            cell.Row:SetToolTipString("")
            return
        end
        local info=CHMCardCatalog[e.card]
        local code=info and info.code or tostring(e.card)
        local title=CHMStrings["TXT_KEY_CHM_"..code.."_NAME"] or code
        local tier=(e.tier or (info and info.tier) or 0)+1
        local tierName=CHMStrings["TXT_KEY_CHM_TIER_"..tierKeys[tier]]
        local source=not e.action and L("Dev","測試") or e.action=="bonus" and L("Bonus","額外") or "R"..e.round
        local label=source.."  "..tierName
        TruncateString(cell.Round,width-8,label)
        cell.Name:SetOffsetVal(0,21)
        cell.Name:SetColor(tiers[tier],0)
        TruncateString(cell.Name,width-8,title)
        local tip=title.."  ·  "..code.."[NEWLINE]"..owner.."  /  "..label
        if e.turn then tip=tip.."  /  "..helpers.turnLabel(e.turn) end
        cell.Row:SetToolTipString(tip.."[NEWLINE]"..description(e,info))
    end
    function self:focus(id)
        if self.playerPage[id] then
            self.page.players,self.page.picks=self.playerPage[id],1
            refresh()
        end
    end
    function self:draw(rosters,height)
        -- The CHM package generates these strings with the current game speed.
        -- A vanilla observer never loads the catalog or queries the ledger.
        if not CHMCardCatalog then
            include(L("CHM_English","CHM_TraditionalChinese"))
        end
        local rows,most=ledger(rosters)
        local limit=height>=1200 and 8 or height>=900 and 6 or 4
        self.playerPage={}
        for index,row in ipairs(rows) do self.playerPage[row.player.id]=math.ceil(index/limit) end
        local start=playerPage(#rows,limit)
        local first=pickPage(most,8)
        local columns=math.max(1,math.min(8,most-first))
        local count=math.min(limit,#rows-start)
        players:ResetInstances()
        picks:ResetInstances()
        for i=1,count do
            local row=rows[start+i]
            local p,side=row.player,row.side
            local y=(i-1)*48
            local id=players:GetInstance()
            local team=sides[side].."  ·  "..helpers.civ(p)
            local owner=team.."  /  "..p.name
            id.Row:SetOffsetVal(0,y)
            id.Row:SetAlpha(p.alive and 1 or 0.6)
            id.Stripe:SetColorVal(unpack(colors[side]))
            id.Civilization:SetColor(Color(unpack(colors[side])),0)
            CivIconHookup(p.id,32,id.Crest,id.BG,id.Shadow,false,true)
            TruncateString(id.Civilization,126,team)
            TruncateString(id.Player,126,p.name)
            id.Row:SetToolTipString(owner)
            local n=math.max(0,math.min(columns,#row.picks-first))
            if n==0 then
                drawPick(nil,182,y,814,owner,#row.picks==0)
            else
                for j=1,columns do
                    local x=math.floor((j-1)*814/columns)
                    drawPick(row.picks[first+j],182+x,y,math.floor(j*814/columns)-x,owner)
                end
            end
        end
        C.AugmentGrid:SetSizeVal(996,48*count)
        C.CastAugments:SetSizeVal(996,32+48*count)
        return 42+32+48*count+46
    end
    return self
end
