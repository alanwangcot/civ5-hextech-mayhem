-- Local broadcast groups never change engine teams, ownership or vision.
include("FLuaVector")
include("CHMCastTables")
CHMBroadcast={}

-- The player card, standings and inspection tabs share these two labels.
function CHMBroadcast.playerInfo(p,L,startTurn)
    local turns=p.goldenTurns
    local progress=turns>0 and L(turns..(turns==1 and " turn left" or " turns left"),"剩 "..turns.." 回合")
        or p.goldenProgress.."/"..p.goldenThreshold
    startTurn=p.ruinsSince or startTurn
    local ruins=L("Ruins ","遺跡 ")..(p.ruinTotal or p.ruins or "—")
    if p.ruins and startTurn and startTurn>0 then
        ruins=ruins..L(" (T"..startTurn.."+)","（T"..startTurn.."起）")
    end
    local era=ruins.."     "..L("Golden ages ","黃金時代 ")..p.goldenAges.."  ·  "..progress
    local allies=L("Allied city-states ","同盟城邦 ")..#p.allies
    local tip=era
    if p.ruins==nil then
        tip=tip.."[NEWLINE]"..L("Ruin count unavailable with this observer core","目前的觀戰核心未提供遺跡數量")
    elseif startTurn then
        tip=tip.."[NEWLINE]"..L("Ruins counted since turn "..startTurn,"遺跡自第 "..startTurn.." 回合起累計")
    end
    tip=tip.."[NEWLINE]"..allies
    for i=1,#p.allies,3 do
        tip=tip.."[NEWLINE]"..table.concat(p.allies," · ",i,math.min(i+2,#p.allies))
    end
    local details=allies.."   "..table.concat(p.allies," · ")
    if #p.warStates>0 then
        local war="[ICON_WAR] "..L("At war ","交戰城邦 ")..#p.warStates
        tip=tip.."[NEWLINE]"..war
        for i=1,#p.warStates,3 do
            tip=tip.."[NEWLINE]"..table.concat(p.warStates," · ",i,math.min(i+2,#p.warStates))
        end
        details=war.."  "..table.concat(p.warStates," · ").."     "..details
    end
    return era,details,tip
end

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
        gold=0,gpt=0,faith=0,fpt=0,kills=0,destroyed=0,losses=0,upgradeGold=0,
        military=0,other=0}
    for _,p in ipairs(players) do
        -- Historical totals survive elimination. Current output does not.
        for _,key in ipairs({"kills","destroyed","losses","upgradeGold"}) do t[key]=t[key]+(p[key] or 0) end
        t.military=t.military+(p.militaryProduction or 0)
        t.other=t.other+(p.otherProduction or 0)
        if p.alive then
            t.alive=t.alive+1
            for _,key in ipairs({"science","gold","gpt","faith","fpt"}) do t[key]=t[key]+(p[key] or 0) end
            t.known=t.known+#p.techs
            t.most=math.max(t.most,#p.techs)
            t.cities=t.cities+#p.cities
            t.pop=t.pop+p.population
            t.production=t.production+p.values[2]
            t.army=t.army+p.values[5]
            t.units=t.units+#p.units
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
    function grid:draw(rosters,limited,maxDeck)
        self.limited=limited
        C.DuelHint:SetText(limited and partial or directions)
        local west,east=rosters[1],rosters[2]
        labels:ResetInstances()
        cells:ResetInstances()
        -- One page holds 6x6 at 1440p. Keep the centre of smaller maps clear.
        local limits={math.max(1,math.min(6,math.floor((maxDeck-244)/32)-1)),6}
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
        {"",L("Faith","信仰"),L("Religions and beliefs by civilization","各文明的宗教與信條"),{}},
        {"",L("Army","軍力"),nil,{"army","units","share"}},
        {"",L("Combat","戰損"),nil,{"destroyed","losses","trade"}},
        {"",L("People","偉人"),L("Acquired and remaining by civilization","各文明獲得和現有的偉人"),{}}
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
        faith="[ICON_PEACE] "..L("Faith","信仰值"),
        army="[ICON_STRENGTH] "..L("Army cost","軍隊產能"),units=L("Military units","軍事單位"),share=L("Military share","軍備佔比"),
        destroyed=L("Cost destroyed","摧毀敵方產能"),losses=L("Cost lost","己方損失產能"),trade=L("Trade ratio","戰損比"),
    }
    local function available(key)
        local data=self.data
        if not data.limited then return true end
        if key=="share" then return data.currentProduction end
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
    C.MetricHead:SetText(L("Team statistics","全隊數據"))
    C.WestHead:SetText(L("West","西隊"))
    C.EastHead:SetText(L("East","東隊"))
    C.GapHead:SetText(L("Difference","兩隊差額"))
    local function difference(key,left,right)
        local a,b=left[key],right[key]
        if not available(key) or not a or not b then return "-" end
        if a==b then return L("Even","持平") end
        local west=a>b
        if key=="losses" then west=not west end
        local side=west and L("West","西隊") or L("East","東隊")
        if a==math.huge or b==math.huge then return side..L(" no losses","無損失") end
        local delta=math.abs(a-b)
        local value=number(delta)
        if key=="trade" then value=delta<0.005 and "<0.01×" or string.format("%.2f×",delta)
        elseif key=="share" then value=value..L(" pp"," 個百分點") end
        if value=="0" then value="<0.1" end
        if key=="losses" then return side..L(" lost ","少損失 ")..value..L(" less","") end
        return side..L(" +","多 ")..value
    end
    local measures={}
    for i=1,3 do
        local row={}
        ContextPtr:BuildInstanceForControl("CHMCasterCompare",row,C.CastRows)
        row.Band:SetHide(i==2)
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
    local function prepareCard(p)
        p.wonderNames={}
        for _,id in ipairs(p.wonders) do
            p.wonderNames[#p.wonderNames+1]=Locale.ConvertTextKey(GameInfo.Buildings[id].Description)
        end
        p.wonderLines=CHMCastTables.wrap(p.wonderNames,264)
        p.policyHeight=18*math.ceil(math.min(#p.branches,6)/3)
        p.cardHeight=140+p.policyHeight+18*#p.wonderLines
    end
    local function diplomacy(row,p)
        local atWar=#p.warStates>0
        local allies=L("Allies ","同盟 ")..#p.allies.."  "..table.concat(p.allies," · ")
        TruncateString(row.Allies,atWar and 150 or 319,(p.alive and not atWar and L("Peace  ·  ","和平  ·  ") or "")..allies)
        row.WarStates:SetHide(not atWar)
        if atWar then
            TruncateString(row.WarStates,161,L("At war ","交戰 ")..#p.warStates.."  "..table.concat(p.warStates," · "))
        end
    end
    local function policies(row,p)
        local h=p.cardHeight
        row.Row:SetSizeVal(344,h)
        row.Face:SetSizeVal(344,h)
        row.Stripe:SetSizeVal(4,h)
        row.Hover:SetSizeVal(344,h)
        row.Policies:SetHide(p.policyHeight==0)
        row.PolicyTitle:SetText(L("Policy","政策"))
        if p.policyHeight>0 then row.Policies:SetSizeVal(324,p.policyHeight) end
        for i=1,6 do
            local b=p.branches[i]
            local label=row["Policy"..i]
            label:SetHide(not b)
            if b then
                local name=Locale.ConvertTextKey(b.description)
                local short=shortNames[b.type:gsub("^POLICY_BRANCH_","")]
                TruncateString(label,86,L(name,short or name),L(" ","")..b.count)
            end
        end
        row.Wonders:SetHide(#p.wonderLines==0)
        row.WonderTitle:SetText(L("Wonders","奇觀"))
        row.Wonders:SetOffsetVal(10,136+p.policyHeight)
        if #p.wonderLines>0 then row.Wonders:SetSizeVal(324,18*#p.wonderLines) end
        for i=1,3 do row["Wonder"..i]:SetText(p.wonderLines[i] or "") end
        row.Row:ReprocessAnchoring()
    end
    local function amount(label,n,width,rate,large)
        local s=rate and helpers.sign(n) or number(n)
        label:SetFontByName(large and "TwCenMT18" or "TwCenMT16")
        label:SetText(s)
        if label:GetSizeX()<=width then return end
        if large then label:SetFontByName("TwCenMT16") end
        if label:GetSizeX()>width then
            local v=math.abs(n)
            local small=v>=1000000 and string.format("%.1fm",v/1000000)
                or v>=10000 and string.format("%.1fk",v/1000) or string.format("%.0f",v)
            label:SetText((n<0 and "-" or rate and n>0 and "+" or "")..small)
        end
    end
    local profit,loss=Color(1,0.87,0.52,1),Color(1,0.48,0.41,1)
    local duels=matchupGrid(L,helpers)
    local buttons,drawTeam,augments,tables
    local function countdown()
        local seconds=math.ceil(10-self.elapsed)
        C.RotateText:SetText(self.rotate and (L("Next in ","輪播  ")..seconds..L("s"," 秒")) or L("Pinned","已固定"))
        bar(C.Countdown,self.rotate and (1-self.elapsed/10),168)
    end
    local function compare(refresh)
        if not self.teams then return end
        for i,b in ipairs(buttons) do b.Selected:SetHide(i~=self.topic) end
        local showPicks=self.topic==8
        local showTable=self.topic==4 or self.topic==7
        C.CastTable:SetHide(not showTable)
        if augments then C.CastAugments:SetHide(not showPicks) end
        for i,key in ipairs(topics[self.topic][4]) do
            local row=measures[i]
            local left,right=self.teams[1],self.teams[2]
            row.Metric:SetText(key=="share" and self.data.currentProduction
                and L("Military now","本回合軍備佔比") or captions[key])
            TruncateString(row.Left,191,display(key,left))
            TruncateString(row.Right,191,display(key,right))
            TruncateString(row.Gap,306,difference(key,left,right))
        end
        local width,height=UIManager:GetScreenSizeVal()
        local top=(width<1200 and (self.prompt or self.moving)) and 134 or 102
        local maxDeck=height>=1200 and 500 or height>=900 and 420 or 354
        -- At least one complete card must fit above the deck on narrow screens.
        if width<1750 then maxDeck=math.min(maxDeck,height-top-38-self.cardHeight-20) end
        local show=self.topic==6 and available("trade") and #self.rosters[1]>0 and #self.rosters[2]>0
        C.Duels:SetHide(not show)
        -- Leave one full card clear of the bottom deck even at 720p.
        local compact=maxDeck<(show and 308 or 206)
        local matrixOnly=show and maxDeck<282
        C.CompareHead:SetHide(showPicks or showTable or compact)
        C.CastRows:SetHide(showPicks or showTable or matrixOnly)
        C.CastRows:SetOffsetVal(0,compact and 42 or 68)
        local duelTop=matrixOnly and 42 or compact and 136 or 162
        C.Duels:SetOffsetVal(6,duelTop)
        local deck
        if showTable then
            deck=tables:draw(self.topic,self.rosters,self.teams,self.data.peopleStartTurn,maxDeck)
        elseif showPicks then
            deck=augments:draw(self.rosters,height,maxDeck)
        else
            deck=duelTop+44+(show and duels:draw(self.rosters,self.data.limited,maxDeck) or 0)
        end
        C.CastDeck:SetSizeVal(1008,deck)
        C.CastDeck:ReprocessAnchoring()
        local bottom=width<1750 and (deck+20) or 4
        if CHMObserverMap then bottom=math.max(bottom,CHMObserverMap.reserve(width,deck,height)) end
        local room=height-top-38-bottom
        if refresh or room~=self.room or top~=self.top then
            self.room,self.top=room,top
            for side,roster in ipairs(self.rosters) do
                C[sides[side].."Rail"]:SetOffsetVal(18,top)
                -- A single builder with three lines of wonders should not
                -- take that space from every other player in both columns.
                local starts,used={1},0
                for i,p in ipairs(roster) do
                    if used>0 and used+p.cardHeight>room then
                        starts[#starts+1]=i
                        used=0
                    end
                    used=used+p.cardHeight+4
                end
                self.pages[side]=#starts
                drawTeam(side,roster,starts)
            end
        end
        C.Rotate:SetToolTipString("R  "..(self.rotate and L("Pause rotation","暫停輪播") or L("Rotate every 10 seconds","每 10 秒切換項目")))
        countdown()
    end
    local function pinPage()
        self.rotate,self.elapsed=false,0
        compare()
    end
    tables=CHMCastTables.new(L,helpers,colors,pinPage)
    if hasAugments then augments=CHMObserverAugments.new(L,helpers,colors,pinPage) end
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
        else countdown() end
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
    drawTeam=function(side,roster,starts)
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
        for pos=starts[page],(starts[page+1] or (#roster+1))-1 do
            local p=roster[pos]
            local row=pool:GetInstance()
            local war=p.alive and (#p.warStates>0 or Teams[Players[p.id]:GetTeam()]:GetAtWarCount(true)>0)
            local name=helpers.civ(p)
            local army=p.values[5]
            CivIconHookup(p.id,32,row.Crest,row.BG,row.Shadow,false,true)
            row.Row:SetAlpha(p.alive and 1 or 0.55)
            row.Stripe:SetColorVal(unpack(colors[side]))
            row.Stripe:SetOffsetVal(side==1 and 0 or 340,0)
            row.AtWar:SetHide(not war)
            TruncateString(row.Civ,war and 118 or 145,name)
            local move=side==1 and L("Move east  >","移至東隊  >") or L("<  Move west","<  移至西隊")
            local arrow=side==1 and "  >" or "  <"
            TruncateString(row.Nickname,p.tourism>0 and 184 or 258,p.name,self.moving and arrow or "")
            local era,_,info=CHMBroadcast.playerInfo(p,L,self.data.startTurn)
            TruncateString(row.Era,319,era)
            diplomacy(row,p)
            policies(row,p)
            row.TechLabel:SetText(L("Tech","科技"))
            row.CityLabel:SetText(L("Cities","城市"))
            row.Cities:SetText(tostring(#p.cities))
            local happy=p.happiness
            row.Mood:SetText(happy<0 and "[ICON_HAPPINESS_3]" or "[ICON_HAPPINESS_1]")
            row.Happiness:SetColor(happy<0 and loss or Color(0.65,0.9,0.61,1),0)
            amount(row.Happiness,happy,35,true)
            amount(row.Population,p.population,43,false,true)
            amount(row.Known,#p.techs,32,false,true)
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
            amount(row.Output,p.values[2],44)
            amount(row.Army,army,52)
            local tip=name.."  /  "..p.name.."[NEWLINE]"..captions.pop.."  "..p.population
                .."    [ICON_FOOD] "..L("Gross food per turn","每回合糧食總產出").."  "..number(p.food)
                .."[NEWLINE]"..L("Known technologies","已知科技數").."  "..#p.techs
                .."    "..captions.science.."  "..number(p.science).."[NEWLINE]"
                ..captions.production.."  "..number(p.values[2]).."    "..captions.army.."  "..number(army)
                .."    "..captions.cities.."  "..#p.cities
                .."    "..L("Net happiness","淨幸福度").."  "..helpers.sign(happy)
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
            if #p.wonderNames>0 then
                tip=tip.."[NEWLINE]"..L("World wonders built","建成的世界奇觀").."  "..#p.wonderNames
                for i=1,#p.wonderNames,3 do
                    tip=tip.."[NEWLINE]"..table.concat(p.wonderNames," · ",i,math.min(i+2,#p.wonderNames))
                end
            end
            tip=tip.."[NEWLINE]"..(self.moving and move or self.topic==8 and topics[8][3] or L("Inspect civilization","檢視文明詳情"))
            local slot=side==1 and pos or #self.rosters[1]+pos
            if p.alive and slot<=8 then
                tip=tip.."[NEWLINE]Shift+"..slot.."  "..L("Go to capital","定位首都")
            end
            row.Row:SetToolTipString(tip.."[NEWLINE]"..info)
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
        tables:reset()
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
            C.CastTable:SetHide(true)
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
        local rosters={{},{}}
        self.cardHeight=140
        for _,p in ipairs(data.players) do
            local side=self.moves[p.id] or groups[p.id]
            if side then
                table.insert(rosters[side],p)
                prepareCard(p)
                self.cardHeight=math.max(self.cardHeight,p.cardHeight)
            end
        end
        self.rosters=rosters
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
