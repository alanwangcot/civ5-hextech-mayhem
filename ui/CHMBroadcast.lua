-- Local broadcast groups never change engine teams, ownership or vision.
include("FLuaVector")
CHMBroadcast={}

local function classify(players)
    local order,waiting={},{}
    for _,p in ipairs(players) do
        if p.capitalX>=0 then
            order[#order+1]=p
        else
            waiting[#waiting+1]=p.name
        end
    end
    -- No provisional split. A last settler can still cross the entire map.
    if #waiting>0 or #order==0 then return nil,waiting end
    table.sort(order,function(a,b)
        if a.capitalX==b.capitalX then return a.id<b.id end
        return a.capitalX<b.capitalX
    end)
    local boundary=math.ceil(#order/2)
    local tie=order[boundary+1] and order[boundary].capitalX==order[boundary+1].capitalX
    local groups={}
    for i,p in ipairs(order) do groups[p.id]=i<=boundary and 1 or 2 end
    return groups,nil,tie
end

local function aggregate(players)
    local t={alive=0,science=0,known=0,most=0,cities=0,pop=0,production=0,army=0,units=0,
        gold=0,gpt=0,faith=0,fpt=0,prophets=0,kills=0,destroyed=0,losses=0,upgradeGold=0,
        points=0,active=0,military=0,other=0}
    for _,p in ipairs(players) do
        -- Historical totals survive elimination. Current output does not.
        for _,key in ipairs({"kills","destroyed","losses","upgradeGold"}) do t[key]=t[key]+(p[key] or 0) end
        t.military=t.military+(p.militaryProduction or 0)
        t.other=t.other+(p.otherProduction or 0)
        if p.alive then
            t.alive=t.alive+1
            for _,key in ipairs({"science","gold","gpt","faith","fpt","prophets"}) do t[key]=t[key]+(p[key] or 0) end
            t.known=t.known+#p.techs
            t.most=math.max(t.most,#p.techs)
            t.cities=t.cities+#p.cities
            t.pop=t.pop+p.population
            t.production=t.production+p.values[2]
            t.army=t.army+p.values[5]
            t.units=t.units+#p.units
            t.points=t.points+p.values[7]
            for _,g in ipairs(p.greatPeople) do
                if g.rate>0 then t.active=t.active+1 end
                if g.turns and g.turns>=0 then t.soon=math.min(t.soon or g.turns,g.turns) end
            end
        end
    end
    if t.alive>0 then t.mean=t.known/t.alive end
    if t.military+t.other>0 then t.share=100*t.military/(t.military+t.other) end
    if t.losses>0 then t.trade=t.destroyed/t.losses
    elseif t.destroyed>0 then t.trade=math.huge end
    return t
end

local function compact(n)
    if math.abs(n)<10000 then return tostring(math.floor(n+0.5)) end
    return string.format("%.1fk",n/1000)
end

local colors={{82/255,198/255,221/255,1},{237/255,137/255,105/255,1}}
local sides={"West","East"}
-- The snapshot stores both directions of each engagement in a single
-- opponent record. Pivot by player ID (duplicate civilizations are legal).
local function matchupGrid(L,helpers)
    local C=Controls
    local labels=InstanceManager:new("CHMCasterAxis","Row",C.DuelGrid)
    local cells=InstanceManager:new("CHMCasterDuel","Row",C.DuelGrid)
    local grid={pages={1,1},index={1,1}}
    local directions=L("West / East  ·  Hover for production destroyed and lost","每格左為西隊、右為東隊。移入查看雙方摧毀與損失產能。")
    local partial=L("West / East  ·  Since joining this session","左為西隊、右為東隊。僅統計本次加入後的戰損。")
    local function place(item,x,y,width)
        item.Row:SetOffsetVal(x,y)
        item.Row:SetSizeVal(width-2,31)
        item.Face:SetSizeVal(width-2,31)
        if item.Hover then item.Hover:SetSizeVal(width-2,31) end
        item.Row:ReprocessAnchoring()
    end
    local function label(p,side,x,y,width,duplicate)
        local item=labels:GetInstance()
        place(item,x,y,width)
        item.Name:SetColor(Color(unpack(colors[side])),0)
        local title=helpers.civ(p)
        if duplicate then title=title.." / "..p.name end
        TruncateString(item.Name,width-10,title)
        item.Row:SetToolTipString(helpers.civ(p).."  /  "..p.name)
    end
    local function cell(a,b,foe,x,y,width)
        local item=cells:GetInstance()
        place(item,x,y,width)
        local tip=helpers.civ(a).." ("..a.name..")  /  "..helpers.civ(b).." ("..b.name..")"
        if foe and (foe.destroyed>0 or foe.losses>0) then
            local left=helpers.tradeText(foe)
            local right=helpers.tradeText({destroyed=foe.losses,losses=foe.destroyed})
            TruncateString(item.Left,62,left)
            TruncateString(item.Right,62,right)
            item.Divider:SetText("/")
            tip=tip.."[NEWLINE]"..helpers.civ(a).."   "..left.."   [ICON_PRODUCTION] "..foe.destroyed.." / "..foe.losses
                .."[NEWLINE]"..helpers.civ(b).."   "..right.."   [ICON_PRODUCTION] "..foe.losses.." / "..foe.destroyed
        else
            item.Left:SetText("")
            item.Right:SetText("")
            item.Divider:SetText("-")
            tip=tip.."[NEWLINE]"..L("No production lost between these players","雙方交戰尚無產能損失")
        end
        if grid.limited then tip=tip.."[NEWLINE]"..partial end
        item.Row:SetToolTipString(tip)
    end
    C.DuelTitle:SetText(L("Matchups","文明戰損比"))
    function grid:draw(rosters,height,limited)
        self.limited=limited
        C.DuelHint:SetText(limited and partial or directions)
        local west,east=rosters[1],rosters[2]
        labels:ResetInstances()
        cells:ResetInstances()
        -- One page holds 6x6 at 1440p. Keep the centre of smaller maps clear.
        local limits={height<900 and 3 or 6,6}
        local start,count,seen={},{},{{},{}}
        for side,key in ipairs(sides) do
            for _,p in ipairs(rosters[side]) do
                seen[side][p.civ]=(seen[side][p.civ] or 0)+1
            end
            local n=#rosters[side]
            local pages=math.ceil(n/limits[side])
            local page=math.min(self.index[side],pages)
            self.pages[side],self.index[side]=pages,page
            start[side]=(page-1)*limits[side]
            count[side]=math.min(n-start[side],limits[side])
            C["Duel"..key.."Page"]:SetHide(pages<=1)
            local name=side==1 and L("West","西隊") or L("East","東隊")
            C["Duel"..key.."Text"]:SetText(name.."  "..page.."/"..pages.."  >")
        end
        local axis=labels:GetInstance()
        place(axis,0,0,156)
        axis.Name:SetText(L("West / East","西隊  /  東隊"))
        axis.Name:SetColor(Color(0.92,0.84,0.67,1),0)
        axis.Row:SetToolTipString(limited and partial or L("Rows are west, columns are east. Forced disbands count only in totals.",
            "每列為西隊文明，每欄為東隊文明。因赤字被強制解散的單位僅計入總損失。"))
        local width=840/count[2]
        for col=1,count[2] do
            local b=east[start[2]+col]
            label(b,2,156+(col-1)*width,0,width,seen[2][b.civ]>1)
        end
        for row=1,count[1] do
            local a=west[start[1]+row]
            label(a,1,0,row*32,156,seen[1][a.civ]>1)
            local byID={}
            for _,foe in ipairs(a.opponents or {}) do byID[foe.id]=foe end
            for col=1,count[2] do
                local b=east[start[2]+col]
                cell(a,b,byID[b.id],156+(col-1)*width,row*32,width)
            end
        end
        local h=32*(count[1]+1)
        C.DuelGrid:SetSizeVal(996,h)
        C.Duels:SetSizeVal(996,h+34)
        return h+38
    end
    return grid
end

function CHMBroadcast.new(L,helpers)
    local C,number,bar=Controls,helpers.number,helpers.bar
    local self={page={1,1},moves={},topic=1,rotate=true,elapsed=0}
    local rails={
        InstanceManager:new("CHMCasterPlayer","Row",C.WestPlayers),
        InstanceManager:new("CHMCasterPlayer","Row",C.EastPlayers)
    }
    local topics={
        {"",L("Science","科技"),nil,{"science","mean","most"}},
        {"",L("Cities","城市"),nil,{"cities","pop","production"}},
        {"",L("Gold","經濟"),nil,{"gold","gpt","upgradeGold"}},
        {"",L("Faith","信仰"),nil,{"faith","fpt","prophets"}},
        {"",L("Army","軍力"),nil,{"army","units","share"}},
        {"",L("Combat","戰損"),nil,{"destroyed","losses","trade"}},
        {"",L("People","偉人"),nil,{"points","active","soon"}}
    }
    local hasAugments=type(Game.ChmGetHistory)=="function"
    if hasAugments then
        include("CHMObserverAugments")
        topics[8]={"",L("Augments","符文"),L("Hextech augments by player","各選手的海克斯符文"),{}}
    end
    local captions={
        science="[ICON_RESEARCH] "..L("Science / turn","每回合科技"),mean=L("Avg. techs","平均科技數"),most=L("Most techs","最高科技數"),
        cities=L("Cities","城市數"),pop="[ICON_CITIZEN] "..L("Population","總人口"),production="[ICON_PRODUCTION] "..L("Output / turn","每回合產能"),
        gold="[ICON_GOLD] "..L("Treasury","國庫"),gpt=L("Gold / turn","每回合淨收入"),upgradeGold=L("Upgrades","升級花費"),
        faith="[ICON_PEACE] "..L("Faith","信仰值"),fpt=L("Faith / turn","每回合信仰"),prophets=L("Prophets","大預言家"),
        army="[ICON_STRENGTH] "..L("Army cost","軍隊產能"),units=L("Military units","軍事單位"),share=L("Military share","軍備佔比"),
        destroyed=L("Cost destroyed","摧毀敵方產能"),losses=L("Cost lost","己方損失產能"),trade=L("Trade ratio","戰損比"),
        points=L("Points / turn","每回合偉人點數"),active=L("Active pools","累積中項目"),soon=L("Turns to birth","最快誕生回合數")
    }
    local function available(key)
        local data=self.data
        if not data.limited then return true end
        if key=="share" then return data.currentProduction end
        if key=="prophets" then return data.prophets end
        if key=="upgradeGold" then return data.upgrades end
        if key=="kills" or key=="trade" or key=="destroyed" or key=="losses" then return data.combat end
        return true
    end
    local function display(key,t)
        if not available(key) then return "-" end
        local n=t[key]
        if key=="trade" then return helpers.tradeText(t) end
        if key=="share" and n then return number(n).."%" end
        if key=="gpt" then return helpers.sign(n) end
        return number(n)
    end
    local measures={}
    for i=1,3 do
        local row={}
        ContextPtr:BuildInstanceForControl("CHMCasterCompare",row,C.CastRows)
        measures[i]=row
    end
    C.CastRows:CalculateSize()
    C.CastRows:ReprocessAnchoring()

    -- Two short lines at most. Keep the count visible even for long
    -- localized names and reserve the second line only once it is needed.
    local shortNames={
        TRADITION="傳統",LIBERTY="自主",HONOR="榮譽",PIETY="虔信",
        PATRONAGE="贊助",AESTHETICS="美學",COMMERCE="商業",EXPLORATION="探索",
        RATIONALISM="理性",FREEDOM="自由",ORDER="秩序",AUTOCRACY="獨裁"
    }
    local function cardHeight(p)
        return 130+21*math.ceil(math.min(#p.branches,6)/3)
    end
    local function policies(row,p)
        local h=cardHeight(p)
        row.Row:SetSizeVal(318,h)
        row.Face:SetSizeVal(318,h)
        row.Stripe:SetSizeVal(4,h)
        if row.Hover then row.Hover:SetSizeVal(318,h) end
        row.Policies:SetHide(#p.branches==0)
        if #p.branches>0 then row.Policies:SetSizeVal(294,h-130) end
        for i=1,6 do
            local b=p.branches[i]
            local label=row["Policy"..i]
            label:SetHide(not b)
            if b then
                local name=Locale.ConvertTextKey(b.description)
                local short=shortNames[b.type:gsub("^POLICY_BRANCH_","")]
                TruncateString(label,89,L(name,short or name),L(" ","")..b.count)
            end
        end
        row.Row:ReprocessAnchoring()
    end
    local function amount(label,n,width,rate,large)
        local s=rate and helpers.sign(n) or number(n)
        label:SetFontByName(large and "TwCenMT20" or "TwCenMT18")
        label:SetText(s)
        if label:GetSizeX()<=width then return end
        label:SetFontByName("TwCenMT16")
        if label:GetSizeX()>width then
            local v=math.abs(n)
            local small=v>=1000000 and string.format("%.1fm",v/1000000)
                or v>=10000 and string.format("%.1fk",v/1000) or string.format("%.0f",v)
            label:SetText((n<0 and "-" or rate and n>0 and "+" or "")..small)
        end
    end
    local profit,loss=Color(1,0.87,0.52,1),Color(1,0.48,0.41,1)
    local duels=matchupGrid(L,helpers)
    local buttons,drawTeam,augments
    local function compare(refresh)
        if not self.teams then return end
        for i,b in ipairs(buttons) do b.Selected:SetHide(i~=self.topic) end
        local showPicks=self.topic==8
        C.CastRows:SetHide(showPicks)
        if augments then C.CastAugments:SetHide(not showPicks) end
        for i,key in ipairs(topics[self.topic][4]) do
            local row=measures[i]
            local left,right=self.teams[1],self.teams[2]
            local a,b=left[key] or 0,right[key] or 0
            if not available(key) then
                a,b=0,0
            elseif key=="trade" then
                a=left.destroyed/math.max(1,left.destroyed+left.losses)
                b=right.destroyed/math.max(1,right.destroyed+right.losses)
            end
            local scale=math.max(math.abs(a),math.abs(b),1)
            row.Metric:SetText(key=="share" and self.data.currentProduction
                and L("Military now","本回合軍備佔比") or captions[key])
            TruncateString(row.Left,108,display(key,left))
            TruncateString(row.Right,108,display(key,right))
            bar(row.LeftBar,math.abs(a)/scale,268)
            bar(row.RightBar,math.abs(b)/scale,268)
        end
        local width,height=UIManager:GetScreenSizeVal()
        local show=self.topic==6 and available("trade") and #self.rosters[1]>0 and #self.rosters[2]>0
        C.Duels:SetHide(not show)
        local deck=showPicks and augments:draw(self.rosters,height) or 184+(show and duels:draw(self.rosters,height,self.data.limited) or 0)
        C.CastDeck:SetSizeVal(1008,deck)
        C.CastDeck:ReprocessAnchoring()
        local top=(width<1200 and (self.prompt or self.moving)) and 134 or 102
        local bottom=width<1680 and (deck+20) or 4
        if CHMObserverMap then bottom=math.max(bottom,CHMObserverMap.reserve(width,deck,height)) end
        local limit=math.max(1,math.floor((height-top-38-bottom+4)/(self.cardHeight+4)))
        if refresh or limit~=self.limit or top~=self.top or self.showPicks~=showPicks then
            self.showPicks=showPicks
            self.limit,self.top=limit,top
            for side,roster in ipairs(self.rosters) do
                C[sides[side].."Rail"]:SetOffsetVal(18,top)
                self.pages[side]=math.max(1,math.ceil(#roster/limit))
                drawTeam(side,roster,self.maximum,limit)
            end
        end
        C.RotateText:SetText(self.rotate and L("Auto  10s","輪播  10 秒") or L("Pinned","已固定"))
        C.Rotate:SetToolTipString("R  "..(self.rotate and L("Pause rotation","暫停輪播") or L("Rotate every 10 seconds","每 10 秒切換項目")))
        bar(C.Countdown,self.rotate and (1-self.elapsed/10),168)
    end
    if hasAugments then
        augments=CHMObserverAugments.new(L,helpers,colors,function()
            self.rotate,self.elapsed=false,0
            compare()
        end)
    end
    function self:selectTopic(i)
        if not self.teams or not topics[i] then return false end
        self.topic,self.rotate,self.elapsed=i,false,0
        compare()
        return true
    end
    function self:stepTopic(delta)
        return self:selectTopic((self.topic-1+delta)%#topics+1)
    end
    function self:toggleRotation()
        if not self.teams then return false end
        self.rotate,self.elapsed=not self.rotate,0
        compare()
        return true
    end
    buttons=helpers.metric(C.CastTopics,hasAugments and 104 or 119,36,topics,function(i) self:selectTopic(i) end)
    for _,button in ipairs(buttons) do
        button.Caption:SetFontByName("TwCenMT20")
        button.Caption:SetOffsetVal(0,7)
    end
    local combatTip=L("Team totals include all opponents and forced disbands. Below, compare each pair across sides.",
        "上方為全隊對所有文明的戰績，含因赤字強制解散的損失。下方僅統計兩隊文明之間的對戰。")
    local scoreTip=L("Military production value and total kills. Groups use original capital positions.",
        "顯示軍隊總產能與殲敵數。依初始首都位置分隊，僅影響觀戰畫面。")
    local unavailable=L("Unavailable in this game.","本局無法取得。")
    local tracked=L("Only events recorded since joining this session are counted.",
        "僅統計本次加入遊戲後記錄的事件。")
    local stepHint=L("Q  Previous topic    E  Next topic","Q  上一項    E  下一項")
    local function trackingTips(data)
        local combat=data.limited and (data.combat and tracked or unavailable) or combatTip
        C.Score:SetToolTipString(data.limited and (L("Military production value and kills. ","軍隊總產能與殲敵數。")..combat) or scoreTip)
        topics[6][3]=combat
        topics[3][3]=data.limited and (captions.upgradeGold.."  "..(data.upgrades and tracked or unavailable))
        topics[4][3]=data.limited and not data.prophets and (captions.prophets.."  "..unavailable)
        topics[5][3]=data.currentProduction and L("Current military share of production assigned to active orders.",
            "依城市目前的生產項目與每回合產能計算軍備佔比。") or data.limited and (captions.share.."  "..unavailable)
        for i,topic in ipairs(topics) do
            local title=i.."  "..topic[2].."[NEWLINE]"..stepHint
            buttons[i].Metric:SetToolTipString(topic[3] and title.."[NEWLINE]"..topic[3] or title)
        end
    end
    C.Rotate:RegisterCallback(Mouse.eLClick,function() self:toggleRotation() end)
    function self:tick(delta)
        if not self.teams or not self.rotate or self.moving then return end
        self.elapsed=self.elapsed+delta
        if self.elapsed>=10 then
            self.topic=(self.topic-1+math.floor(self.elapsed/10))%#topics+1
            self.elapsed=self.elapsed%10
            compare()
        else bar(C.Countdown,1-self.elapsed/10,168) end
    end

    local function selectPlayer(id)
        if not self.teams then return end
        if self.moving then
            self.moves[id]=3-(self.moves[id] or self.default[id])
            self:render(self.data)
        elseif self.topic==8 then
            augments:focus(id)
        else helpers.inspect(id,self.topic) end
    end
    -- Keep the numbering stable across paging and include eliminated rows.
    function self:playerAt(slot)
        if not self.rosters or slot<1 or slot>8 then return nil end
        local west,east=self.rosters[1],self.rosters[2]
        local p=west[slot] or east[slot-#west]
        return p and p.id
    end
    drawTeam=function(side,roster,maximum,limit)
        local key=sides[side]
        local t=self.teams[side]
        local title=side==1 and L("West","西隊") or L("East","東隊")
        C[key.."Name"]:SetText(title)
        C[key.."Power"]:SetText("[ICON_STRENGTH] "..compact(t.army))
        C[key.."Kills"]:SetText("[ICON_WAR] "..(available("kills") and number(t.kills) or "-"))
        C[key.."Title"]:SetText(title.."  "..#roster)
        C[key.."MoveText"]:SetText(self.moving and L("Done","完成") or L("Move","換邊"))
        local pages=self.pages[side]
        self.page[side]=math.min(self.page[side],pages)
        local page=self.page[side]
        C[key.."Page"]:SetHide(pages==1)
        C[key.."PageText"]:SetText(page.."/"..pages.."  >")
        C[key.."Move"]:SetOffsetVal(pages==1 and 1 or 94,0)
        local pool=rails[side]
        pool:ResetInstances()
        for pos=(page-1)*limit+1,math.min(page*limit,#roster) do
            local p=roster[pos]
            local row=pool:GetInstance()
            local war=p.alive and Teams[Players[p.id]:GetTeam()]:GetAtWarCount(true)>0
            local name=helpers.civ(p)
            local army=p.values[5]
            CivIconHookup(p.id,45,row.Crest,row.BG,row.Shadow,false,true)
            row.Row:SetAlpha(p.alive and 1 or 0.55)
            row.Stripe:SetColorVal(unpack(colors[side]))
            row.Stripe:SetOffsetVal(side==1 and 0 or 314,0)
            row.Strength:SetColorVal(unpack(colors[side]))
            bar(row.Strength,army/maximum,288)
            row.AtWar:SetHide(not war)
            TruncateString(row.Civ,war and 119 or 146,name)
            local move=side==1 and L("Move east  >","移至東隊  >") or L("<  Move west","<  移至西隊")
            local arrow=side==1 and "  >" or "  <"
            TruncateString(row.Nickname,146,p.name,self.moving and arrow or "")
            policies(row,p)
            row.TechLabel:SetText(L("Tech","科技"))
            row.CityLabel:SetText(L("Cities","城市"))
            row.Cities:SetText(tostring(#p.cities))
            amount(row.Population,p.population,41,false,true)
            amount(row.Known,#p.techs,24,false,true)
            amount(row.Food,p.food,46,false,true)
            amount(row.Science,p.science,49,false,true)
            amount(row.Gold,p.gold,52)
            amount(row.GoldRate,p.gpt,57,true)
            row.GoldRate:SetColor(p.gpt<0 and loss or profit,0)
            amount(row.Faith,p.faith,52)
            amount(row.FaithRate,p.fpt,58,true)
            amount(row.Culture,p.totalCulture,52)
            amount(row.CultureRate,p.cpt,57,true)
            row.TourismIcon:SetHide(p.tourism<=0)
            row.Tourism:SetHide(p.tourism<=0)
            if p.tourism>0 then amount(row.Tourism,p.tourism,49) end
            TruncateString(row.Output,84,"[ICON_PRODUCTION] "..number(p.values[2]))
            TruncateString(row.Army,84,"[ICON_STRENGTH] "..compact(army))
            local tip=name.."  /  "..p.name.."[NEWLINE]"..captions.pop.."  "..p.population
                .."    [ICON_FOOD] "..L("Gross food per turn","每回合糧食總產出").."  "..number(p.food)
                .."[NEWLINE]"..L("Known technologies","已知科技數").."  "..#p.techs
                .."    "..captions.science.."  "..number(p.science).."[NEWLINE]"
                ..captions.production.."  "..number(p.values[2]).."    "..captions.army.."  "..number(army)
                .."    "..captions.cities.."  "..#p.cities
                .."[NEWLINE]"..captions.gold.."  "..number(p.gold).."  ("..helpers.sign(p.gpt)..")"
                .."    "..captions.faith.."  "..number(p.faith).."  ("..helpers.sign(p.fpt)..")"
                .."[NEWLINE][ICON_CULTURE] "..L("Lifetime culture","累計文化").."  "..number(p.totalCulture)
                .."  ("..helpers.sign(p.cpt)..")    "..L("Available","可用文化").."  "..number(p.culture)
            if p.tourism>0 then
                tip=tip.."[NEWLINE][ICON_TOURISM] "..L("Base tourism","基礎旅遊業績").."  "..number(p.tourism)
            end
            if #p.branches>0 then
                tip=tip.."[NEWLINE]"..L("0 means only the opener has been adopted.","0 代表僅開啟該政策樹。")
            end
            tip=tip.."[NEWLINE]"..(self.moving and move or self.topic==8 and topics[8][3] or L("Inspect civilization","檢視文明詳情"))
            local slot=side==1 and pos or #self.rosters[1]+pos
            if p.alive and slot<=8 then
                tip=tip.."[NEWLINE]Shift+"..slot.."  "..L("Go to capital","定位首都")
            end
            row.Row:SetToolTipString(tip)
            row.Row:RegisterCallback(Mouse.eLClick,function() selectPlayer(p.id) end)
        end
        C[key.."Players"]:CalculateSize()
        C[key.."Players"]:ReprocessAnchoring()
    end
    function self:edit(on)
        self.moving,self.prompt=on,false
        if self.data then self:render(self.data) end
    end
    for i,key in ipairs(sides) do
        C["Duel"..key.."Page"]:RegisterCallback(Mouse.eLClick,function()
            duels.index[i]=duels.index[i]%duels.pages[i]+1
            self.rotate,self.elapsed=false,0
            compare()
        end)
        C[key.."Page"]:SetToolTipString(L("Next players","下一頁選手"))
        C[key.."Page"]:RegisterCallback(Mouse.eLClick,function()
            if self.data then
                self.page[i]=self.page[i]%self.pages[i]+1
                self:render(self.data)
            end
        end)
        C[key.."Move"]:SetToolTipString(L("Move players between the two broadcast sides","調整選手在觀戰畫面中的分隊"))
        C[key.."Move"]:RegisterCallback(Mouse.eLClick,function() self:edit(not self.moving) end)
    end
    C.ResetTeams:RegisterCallback(Mouse.eLClick,function()
        if self.moving then self.moves={} end
        self:edit(true)
    end)
    C.TeamsDone:RegisterCallback(Mouse.eLClick,function() self:edit(false) end)
    function self:reset()
        self.data,self.default,self.teams,self.rosters=nil,nil,nil,nil
        duels.index={1,1}
        if augments then augments:reset() end
        self.moves,self.page,self.moving,self.prompt={},{1,1},false,false
        self.elapsed,self.topic,self.rotate=0,1,true
    end
    function self:render(data)
        self.data=data
        trackingTips(data)
        local groups,waiting,tie=classify(data.players)
        local turn=helpers.turnLabel(data.turn)
        C.Pending:SetHide(groups~=nil)
        C.Score:SetHide(not groups)
        C.WestRail:SetHide(not groups)
        C.EastRail:SetHide(not groups)
        C.Compare:SetHide(not groups)
        if not groups then
            C.Duels:SetHide(true)
            if augments then C.CastAugments:SetHide(true) end
            C.CastDeck:SetSizeVal(1008,43)
            C.CastDeck:ReprocessAnchoring()
            self.default,self.teams,self.rosters,self.moves=nil,nil,nil,{}
            self.moving,self.prompt=false,false
            C.TeamEdit:SetHide(true)
            C.Waiting:SetText(turn.."    /    "..L("Waiting for capitals","等待全員建都").."   "..(#data.players-#waiting).."/"..#data.players)
            local list=table.concat(waiting,"   /   ")
            TruncateString(C.Unsettled,442,list)
            C.Pending:SetToolTipString(list)
            return
        end
        if not self.default then self.prompt=tie or false;self.elapsed=0 end
        self.default=groups
        C.TeamEdit:SetHide(not self.moving and not self.prompt)
        C.TeamHint:SetText(self.moving and L("Select a player to switch sides on this screen.","點選兩側選手即可換邊，僅影響此觀戰畫面。")
            or L("Capital X tied. Seat order broke the tie.","分界處首都橫座標相同，已暫依席位號分隊。"))
        C.ResetText:SetText(self.moving and L("Reset","復原") or L("Edit","換邊"))
        C.DoneText:SetText(self.moving and L("Done","完成") or L("OK","知道了"))
        C.CastTurn:SetText(turn)
        local rosters,maximum={{},{}},1
        self.cardHeight=130
        for _,p in ipairs(data.players) do
            local side=self.moves[p.id] or groups[p.id]
            if side then
                table.insert(rosters[side],p)
                self.cardHeight=math.max(self.cardHeight,cardHeight(p))
                maximum=math.max(maximum,p.values[5])
            end
        end
        self.rosters,self.maximum=rosters,maximum
        self.teams={aggregate(rosters[1]),aggregate(rosters[2])}
        local a,b=self.teams[1].army,self.teams[2].army
        local split=a+b>0 and a/(a+b) or 0.5
        bar(C.WestShare,split,760)
        bar(C.EastShare,1-split,760)
        self.pages={}
        compare(true)
    end
    return self
end
