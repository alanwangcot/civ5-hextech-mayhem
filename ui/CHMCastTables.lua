-- Shared name wrapping and the two civilization-level broadcast tables.
CHMCastTables={}

-- Measure localized names in the game font. Never split a name across rows.
-- Reserve room for an overflow count on the last line only when needed.
function CHMCastTables.wrap(names,width)
    local measure=Controls.CastMeasure
    local lines,line={},{}
    local function fits(s)
        measure:SetText(s)
        return measure:GetSizeX()<=width
    end
    for i,name in ipairs(names) do
        if #line>0 and not fits(table.concat(line," · ").." · "..name) then
            if #lines==2 then
                local count=#names-i+1
                while #line>1 and not fits(table.concat(line," · ").."  +"..count) do
                    table.remove(line)
                    count=count+1
                end
                TruncateString(measure,width,table.concat(line," · "),"  +"..count)
                lines[3]=measure:GetText()
                return lines
            end
            lines[#lines+1]=table.concat(line," · ")
            line={}
        end
        if not fits(name) then
            TruncateString(measure,width,name)
            name=measure:GetText()
        end
        line[#line+1]=name
    end
    if #line>0 then lines[#lines+1]=table.concat(line," · ") end
    return lines
end

local function faithDetails(p,L)
    local names,tips,seen={},{},{}
    local function add(id)
        if not id or id<0 or seen[id] then return end
        local b=GameInfo.Beliefs[id]
        if not b then return end
        seen[id]=true
        local title=Locale.ConvertTextKey(b.ShortDescription or b.Description)
        names[#names+1]=title
        tips[#tips+1]=title.."    "..Locale.ConvertTextKey(b.Description)
    end
    add(p.pantheon)
    for _,id in ipairs(p.beliefs) do add(id) end
    local religion=p.religion>0 and GameInfo.Religions[p.religion]
    local title=religion and (p.religionName~="" and p.religionName or Locale.ConvertTextKey(religion.Description))
        or (#names>0 and L("Pantheon","萬神殿") or "")
    if #names==0 then names[1]=L("No pantheon yet","尚未建立萬神殿") end
    return {title=title,lines=CHMCastTables.wrap(names,435),tip=table.concat(tips,"[NEWLINE]")}
end

function CHMCastTables.new(L,helpers,colors,refresh)
    local C=Controls
    local people=InstanceManager:new("CHMCasterPeople","Row",C.TableGrid)
    local faith=InstanceManager:new("CHMCasterReligion","Row",C.TableGrid)
    local self={page=1}
    local kinds={
        {"SCIENTIST",L("Scientist","科學家")},{"ENGINEER",L("Engineer","工程師")},
        {"MERCHANT",L("Merchant","商人")},{"WRITER",L("Writer","作家")},
        {"ARTIST",L("Artist","藝術家")},{"MUSICIAN",L("Musician","音樂家")},
        {"PROPHET",L("Prophet","預言家")},{"GREAT_GENERAL",L("General","將軍")},
        {"GREAT_ADMIRAL",L("Admiral","海軍上將")}
    }
    local team={L("West","西隊"),L("East","東隊")}
    local function identify(row,p,side,width)
        local name=helpers.civ(p)
        local title=self.duplicates[p.civ]>1 and name.." / "..p.name or name
        TruncateString(row.Civilization,width,title)
        row.Civilization:SetColor(Color(unpack(colors[side])),0)
        row.Stripe:SetColorVal(unpack(colors[side]))
        row.Row:SetAlpha(p.alive and 1 or 0.6)
        CivIconHookup(p.id,32,row.Crest,row.BG,row.Shadow,false,true)
        row.Row:RegisterCallback(Mouse.eLClick,function() helpers.inspect(p.id,self.topic) end)
        return team[side].."    "..name.."  /  "..p.name
    end
    local function faithTable(rosters,teams,room)
        local rows={}
        local rowHeight=49
        for side,roster in ipairs(rosters) do
            local label=side==1 and C.FaithWest or C.FaithEast
            local totals=teams[side]
            label:SetText(team[side].."    [ICON_PEACE] "..helpers.number(totals.faith)
                .."    "..helpers.sign(totals.fpt)..L(" / turn"," / 回合"))
            rows[side]={}
            for i,p in ipairs(roster) do
                local item=faithDetails(p,L)
                rows[side][i]=item
                rowHeight=math.max(rowHeight,29+20*#item.lines)
            end
        end
        local limit=math.max(1,math.floor(room/(rowHeight+2)))
        local n=math.max(#rosters[1],#rosters[2])
        self.pages=math.ceil(n/limit)
        self.page=math.min(self.page,self.pages)
        local start=(self.page-1)*limit
        for side,roster in ipairs(rosters) do
            for i=start+1,math.min(start+limit,#roster) do
                local p,info=roster[i],rows[side][i]
                local row=faith:GetInstance()
                row.Row:SetOffsetVal((side-1)*501,(i-start-1)*(rowHeight+2))
                row.Row:SetSizeVal(495,rowHeight)
                row.Face:SetSizeVal(495,rowHeight)
                row.Hover:SetSizeVal(495,rowHeight)
                row.Stripe:SetSizeVal(3,rowHeight)
                local title=identify(row,p,side,148)
                TruncateString(row.Religion,134,info.title)
                TruncateString(row.Income,142,"[ICON_PEACE] "..helpers.number(p.faith).."  ("..helpers.sign(p.fpt)..")")
                for line=1,3 do row["Beliefs"..line]:SetText(info.lines[line] or "") end
                row.Row:SetToolTipString(title.."    "..info.title.."[NEWLINE]"..info.tip)
                row.Row:ReprocessAnchoring()
            end
        end
        return math.min(n-start,limit)*(rowHeight+2)
    end
    local function peopleTable(rosters,since,room)
        local caption=L("Great People    /    Acquired  /  In play","各類偉人    累計獲得 / 目前持有")
        if since then
            caption=caption..L("    Includes units held on joining T","    含加入時現有，自第 ")..since..L(""," 回合起統計")
        end
        C.TableTitle:SetText(caption)
        local header=people:GetInstance()
        header.Row:SetOffsetVal(0,0)
        header.Emblem:SetHide(true)
        header.Stripe:SetHide(true)
        header.Civilization:SetText(L("Civilization","文明"))
        header.Acquired:SetText(L("Total","累計"))
        header.Held:SetText(L("In play","現有"))
        for i,kind in ipairs(kinds) do
            local label=header["Kind"..i]
            label:SetFontByName("TwCenMT16")
            TruncateString(label,72,kind[2])
        end
        local limit=math.max(1,math.floor(room/33)-1)
        self.pages=math.ceil((#rosters[1]+#rosters[2])/limit)
        self.page=math.min(self.page,self.pages)
        local start=(self.page-1)*limit
        local index,shown=0,0
        for side,roster in ipairs(rosters) do
            for _,p in ipairs(roster) do
                index=index+1
                if index>start and shown<limit then
                    shown=shown+1
                    local row=people:GetInstance()
                    row.Row:SetOffsetVal(0,shown*33)
                    row.Emblem:SetHide(false)
                    row.Stripe:SetHide(false)
                    local title=identify(row,p,side,114)
                    local total,held=0,0
                    for i,kind in ipairs(kinds) do
                        local count=p.people["UNITCLASS_"..kind[1]]
                        local a,b=count and count.acquired or 0,count and count.current or 0
                        local label=row["Kind"..i]
                        label:SetFontByName("TwCenMT18")
                        label:SetColor(a>0 and Color(0.88,0.93,0.93,1) or Color(0.42,0.56,0.6,1),0)
                        label:SetText(a>0 and (a.." / "..b) or "-")
                        total,held=total+a,held+b
                    end
                    row.Acquired:SetText(tostring(total))
                    row.Held:SetText(tostring(held))
                    row.Row:SetToolTipString(title.."[NEWLINE]"..caption)
                end
            end
        end
        return 33*(shown+1)
    end
    function self:reset()
        self.topic,self.page=nil,1
    end
    function self:draw(topic,rosters,teams,since,maxDeck)
        if topic~=self.topic then self.topic,self.page=topic,1 end
        people:ResetInstances()
        faith:ResetInstances()
        self.duplicates={}
        for _,group in ipairs(rosters) do
            for _,p in ipairs(group) do self.duplicates[p.civ]=(self.duplicates[p.civ] or 0)+1 end
        end
        C.TableTitle:SetHide(topic~=7)
        C.FaithWest:SetHide(topic~=4)
        C.FaithEast:SetHide(topic~=4)
        local room=maxDeck-118
        local h=topic==7 and peopleTable(rosters,since,room) or faithTable(rosters,teams,room)
        C.TablePage:SetHide(self.pages<=1)
        C.TablePageText:SetText(self.page.."/"..self.pages.."  >")
        C.TableGrid:SetSizeVal(996,h)
        C.CastTable:SetSizeVal(996,h+30)
        C.CastTable:ReprocessAnchoring()
        return h+118
    end
    C.TablePage:RegisterCallback(Mouse.eLClick,function()
        self.page=self.page%self.pages+1
        refresh()
    end)
    return self
end
