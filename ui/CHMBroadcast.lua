-- Local broadcast groups never change engine teams, ownership or vision.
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
        for _,key in ipairs({"kills","destroyed","losses","upgradeGold"}) do t[key]=t[key]+p[key] end
        t.military=t.military+p.militaryProduction
        t.other=t.other+p.otherProduction
        if p.alive then
            t.alive=t.alive+1
            for _,key in ipairs({"science","gold","gpt","faith","fpt","prophets"}) do t[key]=t[key]+p[key] end
            t.known=t.known+#p.techs
            t.most=math.max(t.most,#p.techs)
            t.cities=t.cities+#p.cities
            for _,c in ipairs(p.cities) do t.pop=t.pop+c.population end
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
    local captions={
        science="[ICON_RESEARCH] "..L("Science / turn","每回合科技"),mean=L("Avg. techs","平均科技數"),most=L("Most techs","最高科技數"),
        cities=L("Cities","城市數"),pop="[ICON_CITIZEN] "..L("Population","總人口"),production="[ICON_PRODUCTION] "..L("Output / turn","每回合產能"),
        gold="[ICON_GOLD] "..L("Treasury","國庫"),gpt=L("Gold / turn","每回合淨收入"),upgradeGold=L("Upgrades","升級花費"),
        faith="[ICON_FAITH] "..L("Faith","信仰值"),fpt=L("Faith / turn","每回合信仰"),prophets=L("Prophets","大預言家"),
        army="[ICON_STRENGTH] "..L("Army cost","軍隊產能"),units=L("Military units","軍事單位"),share=L("Military share","軍備佔比"),
        destroyed=L("Cost destroyed","摧毀敵方產能"),losses=L("Cost lost","己方損失產能"),trade=L("Trade ratio","戰損比"),
        points=L("Points / turn","每回合偉人點數"),active=L("Active pools","累積中項目"),soon=L("Turns to birth","最快誕生回合數")
    }
    local function display(key,t)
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

    local buttons
    local function compare()
        if not self.teams then return end
        for i,b in ipairs(buttons) do b.Selected:SetHide(i~=self.topic) end
        for i,key in ipairs(topics[self.topic][4]) do
            local row=measures[i]
            local left,right=self.teams[1],self.teams[2]
            local a,b=left[key] or 0,right[key] or 0
            if key=="trade" then
                a=left.destroyed/math.max(1,left.destroyed+left.losses)
                b=right.destroyed/math.max(1,right.destroyed+right.losses)
            end
            local scale=math.max(math.abs(a),math.abs(b),1)
            row.Metric:SetText(captions[key])
            TruncateString(row.Left,74,display(key,left))
            TruncateString(row.Right,74,display(key,right))
            bar(row.LeftBar,math.abs(a)/scale,158)
            bar(row.RightBar,math.abs(b)/scale,158)
        end
        C.RotateText:SetText(self.rotate and L("Auto  10s","輪播  10 秒") or L("Pinned","已固定"))
        C.Rotate:SetToolTipString(self.rotate and L("Pause rotation","暫停輪播") or L("Rotate every 10 seconds","每 10 秒切換項目"))
        bar(C.Countdown,self.rotate and (1-self.elapsed/10),123)
    end
    buttons=helpers.metric(C.CastTopics,74,28,topics,function(i)
        self.topic,self.rotate,self.elapsed=i,false,0
        compare()
    end)
    C.Rotate:RegisterCallback(Mouse.eLClick,function()
        self.rotate,self.elapsed=not self.rotate,0
        compare()
    end)
    function self:tick(delta)
        if not self.teams or not self.rotate or self.moving then return end
        self.elapsed=self.elapsed+delta
        if self.elapsed>=10 then
            self.topic=(self.topic-1+math.floor(self.elapsed/10))%#topics+1
            self.elapsed=self.elapsed%10
            compare()
        else bar(C.Countdown,1-self.elapsed/10,123) end
    end

    local function selectPlayer(id)
        if not self.teams then return end
        if self.moving then
            self.moves[id]=3-(self.moves[id] or self.default[id])
            self:render(self.data)
        else helpers.inspect(id,self.topic) end
    end
    local function drawTeam(side,roster,maximum,limit)
        local key=sides[side]
        local t=self.teams[side]
        local title=side==1 and L("West","西隊") or L("East","東隊")
        C[key.."Name"]:SetText(title)
        C[key.."Power"]:SetText("[ICON_STRENGTH] "..compact(t.army))
        C[key.."Kills"]:SetText("[ICON_WAR] "..number(t.kills))
        C[key.."Title"]:SetText(title.."  "..#roster)
        C[key.."MoveText"]:SetText(self.moving and L("Done","完成") or L("Move","換邊"))
        local pages=self.pages[side]
        self.page[side]=math.min(self.page[side],pages)
        local page=self.page[side]
        C[key.."Page"]:SetHide(pages==1)
        C[key.."PageText"]:SetText(page.."/"..pages.."  >")
        C[key.."Move"]:SetOffsetVal(pages==1 and 1 or 68,0)
        local pool=rails[side]
        pool:ResetInstances()
        for pos=(page-1)*limit+1,math.min(page*limit,#roster) do
            local p=roster[pos]
            local row=pool:GetInstance()
            local war=p.alive and Teams[Players[p.id]:GetTeam()]:GetAtWarCount(true)>0
            local name=helpers.civ(p)
            local army=p.values[5]
            CivIconHookup(p.id,32,row.Crest,row.BG,row.Shadow,false,true)
            row.Row:SetAlpha(p.alive and 1 or 0.55)
            row.Stripe:SetColorVal(unpack(colors[side]))
            row.Stripe:SetOffsetVal(side==1 and 0 or 193,0)
            row.Strength:SetColorVal(unpack(colors[side]))
            bar(row.Strength,army/maximum,178)
            row.AtWar:SetHide(not war)
            TruncateString(row.Civ,war and 116 or 138,name)
            local move=side==1 and L("Move east  >","移至東隊  >") or L("<  Move west","<  移至西隊")
            local arrow=side==1 and "  >" or "  <"
            TruncateString(row.Nickname,138,p.name,self.moving and arrow or "")
            TruncateString(row.Science,59,"[ICON_RESEARCH] "..compact(p.science))
            TruncateString(row.Output,58,"[ICON_PRODUCTION] "..compact(p.values[2]))
            TruncateString(row.Army,58,"[ICON_STRENGTH] "..compact(army))
            local tip=name.."  /  "..p.name.."[NEWLINE]"..captions.science.."  "..number(p.science)
                .."    "..captions.production.."  "..number(p.values[2]).."[NEWLINE]"..captions.army.."  "..number(army)
                .."    "..captions.cities.."  "..#p.cities.."[NEWLINE]"..(self.moving and move or L("Inspect civilization","檢視文明詳情"))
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
    C.Score:SetToolTipString(L("Military production value and total kills. Groups use original capital positions.",
        "顯示軍隊總產能與殲敵數。依初始首都位置分隊，僅影響觀戰畫面。"))
    function self:reset()
        self.data,self.default,self.teams=nil,nil,nil
        self.moves,self.page,self.moving,self.prompt={},{1,1},false,false
        self.elapsed,self.topic,self.rotate=0,1,true
    end
    function self:render(data)
        self.data=data
        local groups,waiting,tie=classify(data.players)
        local turn=helpers.turnLabel(data.turn)
        C.Pending:SetHide(groups~=nil)
        C.Score:SetHide(not groups)
        C.WestRail:SetHide(not groups)
        C.EastRail:SetHide(not groups)
        C.Compare:SetHide(not groups)
        C.CastDeck:SetSizeVal(648,groups and 141 or 34)
        if not groups then
            self.default,self.teams,self.moves=nil,nil,{}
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
        for _,p in ipairs(data.players) do
            local side=self.moves[p.id] or groups[p.id]
            if side then
                table.insert(rosters[side],p)
                maximum=math.max(maximum,p.values[5])
            end
        end
        self.teams={aggregate(rosters[1]),aggregate(rosters[2])}
        local a,b=self.teams[1].army,self.teams[2].army
        local split=a+b>0 and a/(a+b) or 0.5
        bar(C.WestShare,split,548)
        bar(C.EastShare,1-split,548)
        local _,height=UIManager:GetScreenSizeVal()
        local limit=math.max(1,math.floor((height-262)/66))
        self.pages={}
        for side,roster in ipairs(rosters) do
            self.pages[side]=math.max(1,math.ceil(#roster/limit))
            drawTeam(side,roster,maximum,limit)
        end
        compare()
    end
    return self
end
