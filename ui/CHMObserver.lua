-- A separate world-view context. The native snapshot also checks the local seat.
include("InstanceManager")
include("IconSupport")
include("SupportFunctions")
include("CHMObserverData")
include("CHMObserverStates")
include("CHMObserverYields")
include("CHMObserverResources")
include("CHMObserverPeople")
include("CHMObserverRuins")
include("CHMObserverWonderSource")
include("CHMObserverWonders")
include("CHMObserverDiplomacy")
include("CHMObserverAlerts")
include("CHMObserverToast")
include("CHMObserverEvents")
include("CHMObserverMap")
include("CHMBroadcast")
include("CHMCityPicker")
include("CHMDirector")
include("CHMCleanView")

local zh=string.upper(Locale.GetCurrentLanguage().Type)=="ZH_HANT_HK"
local function L(en,tc) return zh and tc or en end
local function text(key) return key and Locale.ConvertTextKey(key) or "" end
local function number(n)
    if n==nil then return "-" end
    return (string.format("%.1f",n):gsub("%.0$",""))
end
local function sign(n) return (n>0 and "+" or "")..number(n) end
local function turnLabel(n,short)
    if zh then return "第 "..n.." 回合" end
    return (short and "T" or "Turn ")..n
end
local function turns(n)
    if n==0 then return L("Ready","已達門檻") end
    if n==1 then return L("1 turn","1 回合") end
    return n and n>0 and (number(n)..L(" turns"," 回合")) or "-"
end
local function name(record)
    return record and text(record.Description) or "-"
end
local function civ(p)
    local record=GameInfo.Civilizations[p.civ]
    return record and text(record.ShortDescription or record.Description) or "-"
end
local function ratio(a,b)
    if b and b>0 then return math.min(1,math.max(0,a/b)) end
end
local function percent(x) return x and number(100*x).."%" or "-" end
local function bar(control,x,w)
    control:SetHide(not x or x<=0)
    if x and x>0 then control:SetSizeX(math.max(1,math.floor(w*x+0.5))) end
end
local function scroll(panel,stack)
    stack:CalculateSize()
    stack:ReprocessAnchoring()
    panel:CalculateInternalSize()
end

local columns={
    {"[ICON_RESEARCH]",L("Science","科技"),L("Science per turn and technologies owned","每回合科技值與已知科技數")},
    {"[ICON_PRODUCTION]",L("Cities","城市"),L("Production per turn and number of cities","每回合產能與城市數")},
    {"[ICON_GOLD]",L("Gold","金幣"),L("Treasury and net gold per turn","國庫與每回合淨收入")},
    {"[ICON_PEACE]",L("Faith","信仰"),L("Current faith and faith per turn","信仰值與每回合信仰收入")},
    {"[ICON_STRENGTH]",L("Army","軍力"),L("Military replacement cost and unit count","重建軍事單位所需的產能與單位數量")},
    {"[ICON_WAR]",L("Damage","傷害"),L("Damage dealt to major civ units and production value destroyed","對主要文明單位造成的傷害與被摧毀單位的產能總值")},
    {"[ICON_GREAT_PEOPLE]",L("People","偉人"),L("Total Great Person points per turn and next birth","每回合偉人點數與下一位偉人誕生時間")},
    {"[ICON_PRODUCTION]",L("Military","軍備佔比"),L("Share of production spent on military units","訓練軍事單位所用的產能佔總產能的比例")},
}
local tradeRule=L("Trade ratio = enemy production lost / own production lost","戰損比 = 敵方損失產能 ÷ 己方損失產能")
local combatColumns={
    {"[ICON_WAR]",L("Damage","傷害"),L("HP dealt above, HP taken below. Enemy major civilizations only.","上方為造成傷害，下方為承受傷害。僅統計敵對主要文明。")},
    {"",L("Kills","殲敵"),L("Enemy units destroyed","摧毀的敵方單位數")},
    {"",L("Lost","損失"),L("Own units lost, including forced disbands from a treasury deficit","己方損失單位數，含國庫赤字導致的強制解散")},
    {"[ICON_GOLD]",L("Upgrade","升級費"),L("Gold spent on unit upgrades and number of paid upgrades","升級單位花費的金幣與付費升級次數")},
    {zh and "" or "[ICON_PRODUCTION]",L("Enemy","敵損產能"),L("Full production cost of enemy units killed and average per kill. Nonlethal damage earns no production credit.","殲敵總產能與每個單位的平均成本。僅計入摧毀的單位，未致命的傷害不計產能。")},
    {zh and "" or "[ICON_PRODUCTION]",L("Own","己損產能"),L("Production lost and average per unit, including forced disbands from a treasury deficit","己損總產能與每個單位的平均成本，含國庫赤字導致的強制解散")},
    {"[ICON_PRODUCTION]",L("Net","淨差額"),L("Enemy losses minus own losses in production and units","敵損減去己損的產能與單位數差額")},
    {"",L("Ratio","戰損比"),tradeRule..L(". Deficit disbands count only against their owner.","。因赤字解散的單位只計入己方損失。")},
}
local series={
    {"SCIENCEPERTURN",L("Science","科技")},{"TECHSKNOWN",L("Techs","科技數")},
    {"PRODUCTIONPERTURN",L("Production","產能")},{"TOTALGOLD",L("Treasury","國庫")},
    {"POPULATION",L("Population","人口")},{"CITYCOUNT",L("Cities","城市")},
    {"MILITARYMIGHT",L("Might","軍力")},{"CULTUREPERTURN",L("Culture","文化")},
}
local portraits={unit=GameInfo.Units,upgrade=GameInfo.Units,building=GameInfo.Buildings,
                 project=GameInfo.Projects,process=GameInfo.Processes,specialist=GameInfo.Specialists}
local function item(row)
    local db=portraits[row.kind]
    if db and row.item and row.item>=0 then return db[row.item] end
end

local ranks=InstanceManager:new("CHMObserverStanding","Row",Controls.Ranks)
local details=InstanceManager:new("CHMObserverDetail","Row",Controls.Details)
local lines=InstanceManager:new("CHMObserverLine","Segment",Controls.Canvas)
local legend=InstanceManager:new("CHMObserverLegend","Row",Controls.Legend)
local mode,seat,tab,sortBy,graph=nil,nil,2,1,1
local combatSort=5
local snapshot,active,clock,checkClock=nil,-1,0,0
local draw,refreshHUD,setAuto
local casting,clean,auto=false,false,false
local director,chrome=CHMDirector.new(),CHMCleanView.new()
local hud,picker
local function observer()
    return CHMObserverData.available()
end
local function snapshotForSeat()
    local data=CHMObserverData.snapshot()
    if data and data.limited then CHMObserverEvents.apply(data) end
    if data then CHMObserverRuins.apply(data) end
    return data
end
local function world()
    return observer() and not UI.IsCityScreenUp() and not UI.IsPopupUp()
        and GetGameViewRenderType()~=GameViewTypes.GAMEVIEW_NONE
end
local minimap=CHMObserverMap.new(function(plot)
    if not casting or mode or clean or not world() then return end
    setAuto(false)
    picker:hide()
    UI.LookAt(plot,0)
end)
local function hide()
    mode,snapshot=nil,nil
    Controls.Panel:SetHide(true)
end
local toast=CHMObserverToast.new(L,{civ=civ,turnLabel=turnLabel})
local function showingBroadcast()
    return casting and not mode and not clean and world()
end
CHMObserverAlerts.listen(showingBroadcast,function(event) toast:push(event) end)
local function open(view,questPlayer)
    if not casting or not world() or clean then return end
    picker:hide()
    toast:clear()
    Controls.Broadcast:SetHide(true)
    mode=view
    Controls.RankScroll:SetScrollValue(0)
    Controls.DetailScroll:SetScrollValue(0)
    Controls.LegendScroll:SetScrollValue(0)
    Controls.StateScroll:SetScrollValue(0)
    draw(true,questPlayer)
end
local function inspect(id)
    seat=id
    open("player")
end
local function jumpTo(plot,keepFront)
    if not plot then return end
    setAuto(false,keepFront)
    picker:hide()
    if mode then hide();refreshHUD() end
    UI.LookAt(plot,0)
    minimap:lookAt(plot)
end
local function focus(id,objectID,unit)
    if not casting or not world() then return end
    local p=Players[id]
    local object
    if unit then object=p:GetUnitByID(objectID) else object=p:GetCityByID(objectID) end
    if object then
        local plot
        if unit then plot=object:GetPlot() else plot=object:Plot() end
        jumpTo(plot)
    end
end

-- One source for both the sortable standings and the player's tab totals.
local function totals(p)
    local production,army,points,nextBirth=0,0,0,nil
    local cityNames={}
    p.population,p.food=0,0
    for _,c in ipairs(p.cities) do
        production=production+c.production
        p.population=p.population+c.population
        p.food=p.food+c.food
        cityNames[c.id]=c.name
    end
    for _,u in ipairs(p.units) do army=army+u.value end
    for _,g in ipairs(p.greatPeople) do
        points=points+g.rate
        if g.turns and g.turns>=0 and (not nextBirth or g.turns<nextBirth.turns) then nextBirth=g end
    end
    local share=ratio(p.militaryProduction,p.militaryProduction+p.otherProduction)
    p.values={p.science,production,p.gold,p.faith,army,p.damage,points,share and (100*share) or -1}
    p.notes={#p.techs..L(" techs"," 項科技"),#p.cities..L(" cities"," 座城市"),sign(p.gpt)..L(" / turn"," / 回合"),
        sign(p.fpt)..L(" / turn"," / 回合"),#p.units..L(" units"," 個單位"),
        "[ICON_PRODUCTION] "..number(p.destroyed),turns(nextBirth and nextBirth.turns),
        "[ICON_PRODUCTION] "..number(p.militaryProduction)}
    p.nextBirth,p.cityNames,p.share=nextBirth,cityNames,share
end
-- A production ratio can exceed one. Never feed infinity to a progress bar.
local function trade(p)
    if p.losses>0 then return p.destroyed/p.losses end
    if p.destroyed>0 then return math.huge end
end
local function tradeText(p)
    local n=trade(p)
    if not n then return "-" end
    -- The stock TwCenMT atlas lacks the infinity glyph.
    if n==math.huge then return L("No loss","無損失") end
    if n>0 and n<0.005 then return "<0.01×" end
    return string.format("%.2f",n).."×"
end
local function average(cost,count)
    return count>0 and L("Avg. ","平均 ")..number(cost/count) or "-"
end
local function combatTotals(p)
    local net=p.destroyed-p.losses
    p.values={p.damage,p.kills,p.lost,p.upgradeGold,p.destroyed,p.losses,net,trade(p) or -1}
    p.notes={L("Taken ","承受 ")..number(p.received),L("Enemy units","敵方單位"),
        p.deficitLost>0 and (L("Deficit ","赤字解散 ")..p.deficitLost) or L("Own units","己方單位"),
        number(p.upgrades)..L(" paid"," 次升級"),average(p.destroyed,p.kills),average(p.losses,p.lost),
        sign(p.kills-p.lost)..L(" units"," 個單位"),L("Production","產能比")}
end
-- The stock path has live yields but no cumulative HP damage or production ledger.
-- A zero is meaningful only if the corresponding event feed is available.
local dash="—"
local missing=L("Unavailable","無法取得")
local function available(i,combat)
    if not snapshot.limited then return true end
    if not combat then return i~=6 and (i~=8 or snapshot.currentProduction) end
    if i==1 then return false end
    if i==4 then return snapshot.upgrades end
    return snapshot.combat
end
local function value(p,i)
    if not available(i,mode=="combat") then return dash end
    if mode=="combat" then
        if i==7 then return sign(p.values[i]) end
        if i==8 then return tradeText(p) end
    end
    if i==8 then return percent(p.share) end
    return number(p.values[i])
end
local function since()
    if snapshot.limited then
        if snapshot.combat or snapshot.upgrades or snapshot.purchases then
            local start=snapshot.since or snapshot.startTurn
            if start then return L("Events since turn ","僅統計自第 ")..start..L(""," 回合起的事件") end
            return L("Events since joining","僅統計加入後的事件")
        end
        return L("Live values only","僅顯示即時數據")
    end
    return zh and ("自"..turnLabel(snapshot.startTurn).."起統計") or ("Since turn "..snapshot.startTurn)
end
local function metricTip(i,combat)
    local col=(combat and combatColumns or columns)[i]
    if not snapshot.limited then return col[3] end
    if not combat and i==8 and snapshot.currentProduction then
        return L("Current share of production assigned to military units.","本回合各城市分配給軍事單位的產能佔比。")
    end
    if not combat and i==6 and snapshot.combat then
        return L("HP damage unavailable. Production destroyed is shown below.","無法取得傷害值。下方顯示摧毀的產能。").."  "..since()
    end
    if not available(i,combat) then return col[2].."  "..dash.."  "..missing end
    if combat then return col[2].."  /  "..since() end
    return col[3]
end
local function hintWithCoverage(hint)
    local suffix=snapshot.limited and ("    /    "..dash.." "..missing) or ""
    Controls.Hint:SetText(hint.."    /    "..since()..suffix)
end

local function metric(stack,width,height,names,callback)
    local controls={}
    for i,col in ipairs(names) do
        local v={}
        ContextPtr:BuildInstanceForControl("CHMObserverMetric",v,stack)
        v.Face:SetSizeVal(width,height)
        v.Metric:SetSizeVal(width,height)
        v.Hover:SetSizeX(width-10)
        v.Selected:SetSizeX(width-10)
        local title=(names~=series and col[1]~="" and col[1].." " or "")..col[2]
        v.Caption:SetText(title)
        v.Metric:SetToolTipString(col[3] or col[2])
        v.Metric:RegisterCallback(Mouse.eLClick,function() callback(i) end)
        controls[i]=v
    end
    stack:CalculateSize()
    stack:ReprocessAnchoring()
    return controls
end
local sortKeys=metric(Controls.SortStack,87,32,columns,function(i)
    if not snapshot or not available(i,false) then return end
    sortBy=i
    open("board")
end)
local combatKeys=metric(Controls.CombatSort,87,32,combatColumns,function(i)
    if not snapshot or not available(i,true) then return end
    combatSort=i
    open("combat")
end)
local tabs=metric(Controls.Tabs,112,52,columns,function(i)
    tab=i
    open("player")
end)
local graphKeys=metric(Controls.GraphChoices,112,32,series,function(i)
    graph=i
    open("graph")
end)

local function showPlayerInfo(p,eraLabel,alliesLabel,alliesWidth)
    local era,allies,tip=CHMBroadcast.playerInfo(p,L,snapshot.startTurn)
    TruncateString(eraLabel,319,era)
    TruncateString(alliesLabel,alliesWidth or 550,allies)
    return tip
end

local function standings()
    local combat=mode=="combat"
    Controls.SortStack:SetHide(combat)
    Controls.CombatSort:SetHide(not combat)
    local selected=combat and combatSort or sortBy
    if not available(selected,combat) then
        selected=available(5,combat) and 5 or available(4,combat) and 4 or nil
    end
    local ordered,best={},{}
    for i,key in ipairs(combat and combatKeys or sortKeys) do
        key.Selected:SetHide(i~=selected)
        key.Metric:SetToolTipString(metricTip(i,combat))
        best[i]=0
    end
    for _,p in ipairs(snapshot.players) do
        ordered[#ordered+1]=p
        for i,n in ipairs(p.values) do best[i]=math.max(best[i],math.abs(n)) end
    end
    table.sort(ordered,function(a,b)
        if a.alive~=b.alive then return a.alive end
        if selected and a.values[selected]~=b.values[selected] then return a.values[selected]>b.values[selected] end
        return a.id<b.id
    end)
    if combat then
        -- The two production bars must have the same scale.
        best[5]=math.max(best[5],best[6])
        best[6]=best[5]
    end
    ranks:ResetInstances()
    for _,p in ipairs(ordered) do
        local row=ranks:GetInstance()
        CivIconHookup(p.id,32,row.Crest,row.CrestBG,row.CrestShadow,false,true)
        TruncateString(row.Civ,149,civ(p))
        TruncateString(row.Player,149,p.name)
        row.Row:SetAlpha(p.alive and 1 or 0.55)
        for i,n in ipairs(p.values) do
            TruncateString(row["Value"..i],83,value(p,i))
            local note=p.notes[i]
            local fraction
            if not available(i,combat) then
                if combat or i~=6 or not snapshot.combat then note=missing end
            elseif i==8 then
                if combat then fraction=ratio(p.destroyed,p.destroyed+p.losses) else fraction=p.share end
            else
                fraction=ratio(math.abs(n),best[i])
            end
            TruncateString(row["Note"..i],83,note)
            bar(row["Bar"..i],fraction,70)
        end
        -- The same rows are recycled between the two pages.
        if not combat then row.Bar7:SetColorVal(194/255,165/255,244/255,1)
        elseif p.destroyed>=p.losses then row.Bar7:SetColorVal(137/255,215/255,179/255,1)
        else row.Bar7:SetColorVal(239/255,129/255,106/255,1) end
        local action=combat and L("View losses by opponent","依對手查看戰損") or L("Click to inspect","點選查看詳情")
        local height=combat and 50 or 68
        row.Row:SetSizeVal(900,height)
        row.Face:SetSizeVal(900,height)
        row.Hover:SetSizeVal(900,height)
        row.Era:SetHide(combat)
        row.Allies:SetHide(combat)
        local tip=civ(p).."  /  "..p.name
        row.Quests:SetHide(combat or not p.alive)
        if not combat then
            tip=tip.."[NEWLINE]"..showPlayerInfo(p,row.Era,row.Allies,444)
            if p.alive then
                local count=L("Quests ","任務 ")..#p.questLines
                row.QuestCount:SetText(count.."  >")
                row.Quests:SetToolTipString(civ(p).."  /  "..count.."[NEWLINE]"..table.concat(p.questLines,"[NEWLINE]"))
                row.Quests:RegisterCallback(Mouse.eLClick,function() open("states",p.id) end)
            end
        end
        row.Row:SetToolTipString(tip.."[NEWLINE]"..action)
        row.Row:RegisterCallback(Mouse.eLClick,function()
            if combat then tab=6 end
            inspect(p.id)
        end)
    end
    local hint=combat and (tradeRule..L(". Click a civilization for opponents.","。點選文明可依對手查看戰損。"))
        or L("Select a civilization for details. Click a heading to rank players.","選擇文明查看詳情，點選欄名進行排名。")
    if combat and snapshot.limited then
        hint=snapshot.combat and L("Only destroyed units count. Select a civilization for opponents.",
            "僅計入已摧毀的單位，點選文明可查看各對手戰損。")
            or L("Combat history unavailable. Select a civilization for details.","無法取得戰損紀錄，點選文明可查看詳情。")
    end
    hintWithCoverage(hint)
    scroll(Controls.RankScroll,Controls.Ranks)
end

local function detail(icon,title,note,first,firstNote,fraction,second,secondNote,other,click)
    local row=details:GetInstance()
    local show=icon and icon.IconAtlas and icon.PortraitIndex and IconHookup(icon.PortraitIndex,45,icon.IconAtlas,row.Portrait)
    row.Portrait:SetHide(not show)
    TruncateString(row.Title,230,title)
    TruncateString(row.Note,230,note)
    TruncateString(row.First,252,first)
    TruncateString(row.FirstNote,252,firstNote)
    TruncateString(row.Second,306,second)
    TruncateString(row.SecondNote,306,secondNote)
    row.FirstTrack:SetHide(not fraction)
    row.SecondTrack:SetHide(not other)
    bar(row.FirstBar,fraction,240)
    bar(row.SecondBar,other,296)
    row.Row:SetToolTipString(title.."   "..note.."[NEWLINE]"..first.."   "..firstNote.."[NEWLINE]"..second.."   "..secondNote)
    row.Row:ClearCallback(Mouse.eLClick)
    if click then row.Row:RegisterCallback(Mouse.eLClick,click) end
end
local function cityName(p,id)
    return p.cityNames[id] or (id and id>=0 and L("City #","城市 #")..id or "")
end
local function cityClick(p,id)
    if p.cityNames[id] then return function() focus(p.id,id,false) end end
end
local function research(p)
    local tech=p.research>=0 and GameInfo.Technologies[p.research]
    local current=tech and name(tech) or L("No research selected","尚未選擇科技")
    if tech then
        detail(tech,current,L("Researching","正在研究"),
            "[ICON_RESEARCH] "..number(p.researchProgress).." / "..number(p.researchCost),
            L("Research progress","研究進度"),ratio(p.researchProgress,p.researchCost),
            sign(p.science).." [ICON_RESEARCH]",L("Science per turn","每回合科技值"))
    end
    local owned={}
    for _,id in ipairs(p.techs) do owned[#owned+1]=GameInfo.Technologies[id] end
    table.sort(owned,function(a,b)
        if a.GridX~=b.GridX then return a.GridX>b.GridX end
        return a.ID<b.ID
    end)
    for _,t in ipairs(owned) do
        detail(t,name(t),L("Researched","已研究"),name(GameInfo.Eras[t.Era]),"",nil,
            L("Base cost","基礎成本"),number(t.Cost).." [ICON_RESEARCH]")
    end
    return current.."    /    "..p.notes[1]
end
local function cities(p)
    for _,c in ipairs(p.cities) do
        local build=item(c)
        local growth=turns(c.growthTurns)
        if c.surplus<0 then growth=L("Starving","飢荒")
        elseif not c.growthTurns or c.growthTurns<=0 then growth=L("No growth","停止成長") end
        local queue=build and name(build) or L("Idle","閒置")
        local progress=c.cost>0 and ("    "..number(c.progress).." / "..number(c.cost)) or ""
        detail(build,(c.capital and "[ICON_CAPITAL] " or "")..c.name,
            "[ICON_CITIZEN] "..c.population.."   "..sign(c.surplus).." [ICON_FOOD]",
            L("Growth   ","成長   ")..growth,number(c.foodStored).." / "..number(c.foodNeeded).." [ICON_FOOD]",
            ratio(c.foodStored,c.foodNeeded),queue,number(c.production).." [ICON_PRODUCTION]"..progress,
            ratio(c.progress,c.cost),cityClick(p,c.id))
    end
    return p.notes[2].."    /    "..p.population.." [ICON_CITIZEN]    /    "..number(p.food).." [ICON_FOOD]    /    "..number(p.values[2]).." [ICON_PRODUCTION] "..L("per turn","每回合")
end
-- Purchase reasons in the developer feed are language-independent identifiers.
-- Use the actual item name from GameInfo for purchases with portraits.
local reasons={
    ["Rush production"]="趕工生產",
    ["Trade payment"]="交易付款",
    ["Research agreement"]="研究協定",
    ["Deal fee"]="交易費用",
    ["City-state buyout"]="收購城邦",
    ["City-state gift"]="贈予城邦金幣",
    ["City-state improvement"]="為城邦建造改良設施",
    ["Barbarian ransom"]="支付蠻族贖金",
    ["Rush policy or research"]="加速採行政策或研究科技",
    ["Pantheon"]="創立萬神殿",
    ["Great Prophet spawn"]="大預言家誕生",
    ["Tile improvement"]="建造地塊改良設施",
    ["City-state levy"]="徵召城邦部隊",
    ["Rush wonder"]="趕造奇觀",
    ["Patronage"]="贊助偉人",
}
local function purchases(p,faith)
    local event=faith and "faith" or "gold"
    local symbol=faith and " [ICON_PEACE]" or " [ICON_GOLD]"
    local total=faith and p.faithSpent or p.goldSpent
    local counts=0
    local limited=snapshot.limited
    local tracked=not limited or snapshot.purchases
    local upgrades=not limited or snapshot.upgrades
    if not tracked and (faith or not upgrades) then
        local label=faith and L("Faith spent","信仰支出") or L("Gold spent","金幣支出")
        detail(nil,label,missing,dash,L("Purchase history","購買紀錄"),nil,"","")
        return label.." "..dash
    end
    for i=#p.purchases,1,-1 do
        local buy=p.purchases[i]
        if buy.event==event and ((buy.kind=="upgrade" and upgrades) or (buy.kind~="upgrade" and tracked)) then
            local icon=item(buy)
            local reason=buy.label or ""
            if zh and reason~="" then reason=reasons[reason] or "支出" end
            local label=reason~="" and reason or L("Payment","支出")
            if buy.kind=="plot" then label=L("Land purchase","購買地塊")
            elseif buy.kind=="upgrade" then label=L("Upgrade to ","升級為 ")..name(icon)
            elseif icon then label=name(icon) end
            local share=not limited and ratio(buy.amount,total)
            detail(icon,label,turnLabel(buy.turn),cityName(p,buy.city),icon and reason or "",nil,
                number(buy.amount)..symbol,share and percent(share) or "",share,cityClick(p,buy.city))
            counts=counts+1
        end
    end
    if limited then
        if counts==0 then detail(nil,L("No recorded purchases","尚無購買紀錄"),since(),"","",nil,"","") end
        if not tracked then return L("Gold spent ","金幣支出 ")..dash end
        return L("Recorded spending ","已記錄支出 ")..number(total)..symbol
    end
    if counts==0 then detail(nil,L("No purchases","尚無購買紀錄"),since(),"","",nil,"","") end
    return number(total)..symbol.." "..L("spent","支出")
end
local function upgradeTotal(p)
    if snapshot.limited and not snapshot.upgrades then return L("Upgrades ","單位升級 ")..dash end
    return L("Upgrades ","單位升級 ")..number(p.upgradeGold).." [ICON_GOLD]  ("..number(p.upgrades)..L(" paid)"," 次付費升級)")
end
local function money(p)
    return number(p.gold).." [ICON_GOLD]    /    "..p.notes[3].."    /    "..purchases(p,false).."    /    "..upgradeTotal(p)
end
local function faith(p)
    local pantheon=p.pantheon>=0 and GameInfo.Beliefs[p.pantheon]
    local religion=p.religionName~="" and p.religionName or name(p.religion>=0 and GameInfo.Religions[p.religion])
    local prophets=not snapshot.limited or snapshot.prophets
    detail(nil,religion,L("Religion","宗教"),name(pantheon),L("Pantheon","萬神殿"),nil,
        prophets and number(p.prophets).." "..L("Great Prophets","位大預言家") or dash,
        prophets and L("Generated","已誕生") or L("Great Prophets generated","已誕生的大預言家"))
    for _,id in ipairs(p.beliefs) do
        local belief=GameInfo.Beliefs[id]
        if belief and id~=p.pantheon then
            detail(nil,name(belief),L("Belief","信條"),text(belief.Description),"",nil,"","")
        end
    end
    return number(p.faith).." [ICON_PEACE]    /    "..p.notes[4].."    /    "..purchases(p,true)
end
local function military(p)
    table.sort(p.units,function(a,b)
        if a.value~=b.value then return a.value>b.value end
        if a.type~=b.type then return a.type<b.type end
        return a.id<b.id
    end)
    for _,u in ipairs(p.units) do
        local unit=GameInfo.Units[u.type]
        local strength=number(u.strength).." [ICON_STRENGTH]"
        if u.ranged>0 then strength=strength.."    "..number(u.ranged).." [ICON_RANGE_STRENGTH]" end
        detail(unit,name(unit),number(u.hp).." / "..number(u.maxHp)..L(" HP"," 生命值"),strength,
            L("Effective strength","有效戰力"),ratio(u.hp,u.maxHp),number(u.value).." [ICON_PRODUCTION]",
            L("Replacement cost","重建成本"),ratio(u.value,p.units[1].value),function() focus(p.id,u.id,true) end)
    end
    return p.notes[5].."    /    "..value(p,5).." [ICON_PRODUCTION]    /    "..
        L("Strength reflects wounds before target modifiers","戰力已計入損傷，未計目標加成")
end
local function damage(p)
    local limited=snapshot.limited
    local combat=not limited or snapshot.combat
    local upgrades=not limited or snapshot.upgrades
    detail(nil,L("Major civilizations","主要文明"),since(),limited and dash or number(p.damage)..L(" HP"," 點傷害"),
        L("Damage dealt to units","對單位造成的傷害"),nil,limited and dash or number(p.received)..L(" HP"," 點傷害"),
        L("Damage taken by units","己方單位承受的傷害"))
    if combat then
        detail(nil,L("Trade ratio  ","戰損比  ")..tradeText(p),L("Net production  ","產能淨差額  ")..sign(p.destroyed-p.losses),
            number(p.losses).." [ICON_PRODUCTION]",L("Own losses  ","己方損失  ")..p.lost..L(" units"," 個單位"),nil,
            number(p.destroyed).." [ICON_PRODUCTION]",L("Enemy losses  ","敵方損失  ")..p.kills..L(" units"," 個單位"))
    else
        detail(nil,L("Trade ratio  ","戰損比  ")..dash,missing,dash,L("Own losses","己方損失"),nil,dash,L("Enemy losses","敵方損失"))
    end
    if limited then
        detail(nil,L("Forced disbands","強制解散"),L("Treasury deficit","國庫赤字"),
            dash,L("Production lost","損失產能"),nil,dash,L("Units disbanded","解散單位數"))
    else
        detail(nil,L("Forced disbands","強制解散"),L("Treasury deficit","國庫赤字"),
            number(p.deficitLosses).." [ICON_PRODUCTION]",L("Included in own losses","已計入己方總損失"),ratio(p.deficitLosses,p.losses),
            number(p.deficitLost)..L(p.deficitLost==1 and " unit" or " units"," 個單位"),L("No opponent receives credit","不計入任何對手的殲敵數或產能"))
    end
    local function showGold() tab=3;open("player") end
    detail(nil,L("Unit upgrades","單位升級"),upgrades and L("Click to view payments","點選查看付款紀錄") or missing,
        upgrades and number(p.upgradeGold).." [ICON_GOLD]" or dash,
        upgrades and number(p.upgrades)..L(" paid upgrades"," 次付費升級") or missing,
        not limited and ratio(p.upgradeGold,p.goldSpent),
        (not limited or snapshot.purchases) and number(p.goldSpent).." [ICON_GOLD]" or dash,
        limited and L("Recorded spending","已記錄支出") or L("Total spending including upgrades","金幣總支出（含升級費）"),
        nil,upgrades and showGold)
    if not combat then return L("Combat history unavailable","無法取得戰損紀錄") end
    local opponents={}
    for _,rival in ipairs(snapshot.players) do opponents[rival.id]=rival end
    for _,foe in ipairs(p.opponents) do
        local rival=opponents[foe.id]
        if rival then
            detail(GameInfo.Civilizations[rival.civ],civ(rival).."    "..tradeText(foe),
                L("Kills / lost   ","殲敵 / 陣亡   ")..foe.kills.." / "..foe.lost,
                number(foe.destroyed).." / "..number(foe.losses).." [ICON_PRODUCTION]   ("..sign(foe.destroyed-foe.losses)..")",
                L("Enemy / own losses (net)","敵損 / 己損產能（淨差額）"),ratio(foe.destroyed,foe.destroyed+foe.losses),
                limited and dash or number(foe.damage).." / "..number(foe.received),L("Damage dealt / taken","造成傷害 / 承受傷害"),
                not limited and ratio(foe.damage,foe.damage+foe.received))
        end
    end
    if #p.opponents==0 then
        local title=limited and L("No recorded unit losses","尚無單位戰損紀錄") or L("No major opponents","尚無交戰對手")
        detail(nil,title,since(),"","",nil,"","")
    end
    return tradeRule.."    /    "..L("Only kills count toward enemy production destroyed.","摧毀敵方產能只計入已殲滅的單位。")
end
local function people(p)
    table.sort(p.greatPeople,function(a,b)
        local one,two=a.turns or math.huge,b.turns or math.huge
        if one~=two then return one<two end
        if a.city~=b.city then return a.city<b.city end
        return a.type<b.type
    end)
    for _,g in ipairs(p.greatPeople) do
        local unit=GameInfo.Units[g.type]
        detail(unit,name(unit),cityName(p,g.city),
            sign(g.rate)..L(" per turn"," / 回合"),number(g.points).." / "..number(g.threshold).." [ICON_GREAT_PEOPLE]",
            ratio(g.points,g.threshold),g.turns and turns(g.turns) or L("Paused","暫停"),
            L("At current rate","按目前速度"),nil,cityClick(p,g.city))
    end
    local g=p.nextBirth
    return g and (L("Next   ","下一位   ")..name(GameInfo.Units[g.type]).."    /    "..cityName(p,g.city).."    /    "..turns(g.turns))
        or L("No Great Person currently progressing","目前無偉人誕生進度")
end
local function spending(p)
    if snapshot.limited and not snapshot.currentProduction then
        detail(nil,L("Military share","軍備佔比"),missing,dash,L("Military units","軍事單位"),nil,dash,L("Other production","其他項目"))
        return L("Production spending history unavailable","無法取得歷史產能支出")
    end
    local total=p.militaryProduction+p.otherProduction
    local rest=ratio(p.otherProduction,total)
    detail(nil,L("Military units","軍事單位"),snapshot.currentProduction and turnLabel(snapshot.turn) or since(),
        number(p.militaryProduction).." [ICON_PRODUCTION]",
        percent(p.share),p.share,L("Other production","其他項目"),
        number(p.otherProduction).." [ICON_PRODUCTION]    "..percent(rest),rest)
    if snapshot.currentProduction then
        return L("Current production   ","本回合產能   ")..number(total).." [ICON_PRODUCTION]    /    "..
            L("Based on each city's active order and production rate","依各城市目前的生產項目與每回合產能計算")
    end
    return L("Total production spent   ","總投入產能   ")..number(total).." [ICON_PRODUCTION]    /    "..
        L("Excludes purchased and free units","不含購買或免費獲得的單位")
end
local sections={research,cities,money,faith,military,damage,people,spending}
local function inspector(p)
    details:ResetInstances()
    for i,key in ipairs(tabs) do
        key.Selected:SetHide(tab~=i)
        TruncateString(key.Value,108,value(p,i))
        key.Metric:SetToolTipString(metricTip(i,false))
    end
    local info=showPlayerInfo(p,Controls.PlayerEra,Controls.PlayerAllies)
    Controls.PlayerEra:SetToolTipString(info)
    Controls.PlayerAllies:SetToolTipString(info)
    local summary=sections[tab](p)
    TruncateString(Controls.Summary,888,summary)
    Controls.Summary:SetToolTipString(summary)
    if tab==2 and #p.cities==0 then detail(nil,L("No cities","無城市"),"","","",nil,"","") end
    if tab==5 and #p.units==0 then detail(nil,L("No military units","無軍事單位"),"","","",nil,"","") end
    local hint=L("Select a category or use the arrows to change civilization.","點選分類查看詳情，或用箭頭切換文明。")
    if tab==2 or tab==7 then hint=L("Click a city row to locate it on the map.","點選城市列即可在地圖上定位。")
    elseif tab==5 then hint=L("Click a unit to locate it on the map.","點選單位即可在地圖上定位。") end
    if snapshot.limited then
        if tab==3 and snapshot.purchases then
            hint=L("Recorded costs exclude diplomacy and tile purchases.","已記錄的支出不含外交付款及購買地塊。")
        elseif tab==3 and snapshot.upgrades then
            hint=L("Only unit upgrades are recorded.","僅記錄單位升級費用。")
        elseif tab==4 and snapshot.purchases then
            hint=L("Only purchases of units and buildings are recorded.","僅記錄購買單位與建築的信仰支出。")
        end
    end
    hintWithCoverage(hint)
    scroll(Controls.DetailScroll,Controls.Details)
end

-- The same replay series used by BNW and EUI. No access to EUI-private controls.
local colors={{0.4,0.86,1},{1,0.77,0.33},{0.50,0.93,0.64},{1,0.53,0.48},
    {0.77,0.62,1},{1,0.97,0.79},{0.50,0.64,1},{0.96,0.56,0.84},
    {0.36,0.74,0.69},{0.84,0.49,0.19},{0.73,0.92,0.31},{0.9,0.36,0.47},
    {0.41,0.63,0.83},{0.84,0.69,0.18},{0.90,0.69,0.92},{0.8,0.81,0.98},
    {0.42,0.71,0.40},{0.99,0.56,0.68},{0.33,0.98,0.94},{0.76,0.76,0.72},
    {0.71,0.45,0.96},{0.98,0.68,0.54}}
local function line(x1,y1,x2,y2,color,width)
    local segment=lines:GetInstance().Segment
    segment:SetStartVal(x1,y1)
    segment:SetEndVal(x2,y2)
    segment:SetColorVal(color[1],color[2],color[3],color[4] or 1)
    segment:SetWidth(width)
end
local function charts()
    lines:ResetInstances()
    legend:ResetInstances()
    for i,k in ipairs(graphKeys) do k.Selected:SetHide(graph~=i) end
    local key="REPLAYDATASET_"..series[graph][1]
    local entry=GameInfo.ReplayDataSets[key]
    local chart,lo,hi,first,last={},0,0,nil,nil
    for i,p in ipairs(snapshot.players) do
        local samples=(Players[p.id]:GetReplayData() or {})[key] or {}
        local latest
        for t,v in pairs(samples) do
            if t<=snapshot.turn then
                latest=math.max(latest or t,t)
                first=math.min(first or t,t)
                last=math.max(last or t,t)
                lo,hi=math.min(lo,v),math.max(hi,v)
            end
        end
        local color=colors[(i-1)%#colors+1]
        chart[i]={data=samples,color=color}
        local row=legend:GetInstance()
        row.Swatch:SetColorVal(color[1],color[2],color[3],1)
        TruncateString(row.Civ,194,civ(p))
        row.Score:SetText(latest and (number(samples[latest]).."   /   "..turnLabel(latest,true)) or "-")
        row.Row:SetToolTipString(p.name)
        row.Row:RegisterCallback(Mouse.eLClick,function() inspect(p.id) end)
    end
    scroll(Controls.LegendScroll,Controls.Legend)
    Controls.GraphTitle:SetText(entry and text(entry.Description) or series[graph][2])
    Controls.Hint:SetText(L("Recorded at turn end. Select a civilization in the legend for details.",
        "顯示回合結束時的紀錄。選擇圖例中的文明查看詳情。"))
    Controls.Begin:SetText(first and turnLabel(first,true) or "")
    Controls.End:SetText(last and turnLabel(last,true) or "")
    Controls.NoData:SetHide(first~=nil and last>first)
    if hi==lo then hi=lo+1 end
    Controls.High:SetText(number(hi))
    Controls.Middle:SetText(number((hi+lo)/2))
    Controls.Low:SetText(number(lo))
    if not first or first==last then return end
    for i=0,4 do line(0,80*i,570,80*i,{0.64,0.77,0.75,0.22},1) end
    -- Cap geometry in long games. Keep genuine adjacent turns in normal matches.
    local stride=math.max(1,math.ceil((last-first)/570))
    for _,s in ipairs(chart) do
        local px,py
        for t=first,last+stride-1,stride do
            local index=math.min(last,t)
            local value=s.data[index]
            if value then
                local x=570*(index-first)/(last-first)
                local y=320*(hi-value)/(hi-lo)
                if px then line(px,py,x,y,s.color,2) end
                px,py=x,y
            else
                px,py=nil,nil
            end
        end
    end
end

local function findSeat(offset)
    local players=snapshot.players
    for i,p in ipairs(players) do
        if p.id==seat then return players[(i-1+offset)%#players+1] end
    end
    return players[1]
end
local function cycle(offset)
    if snapshot and mode=="player" and observer() then inspect(findSeat(offset).id) end
end
local cityStates,standingTasks=CHMObserverStates.new(L,civ,turns,scroll,function(id)
    if mode~="states" or not world() then return end
    local capital=Players[id]:GetCapitalCity()
    if capital then jumpTo(capital:Plot()) end
end)
draw=function(reset,questPlayer)
    if not mode or not observer() then hide();return end
    local data=snapshotForSeat()
    if not data or #data.players==0 then hide();refreshHUD();return end
    snapshot=data
    if mode=="board" or mode=="player" then CHMObserverData.enrichPlayers(data) end
    if mode=="board" then standingTasks(data.players) end
    local label="[ICON_PRODUCTION] "..(data.currentProduction and L("Army %","軍備/回合") or columns[8][2])
    sortKeys[8].Caption:SetText(label)
    tabs[8].Caption:SetText(data.currentProduction and L("Military now","本回合軍備") or label)
    for _,p in ipairs(data.players) do
        if mode=="combat" then combatTotals(p) else totals(p) end
    end
    local selected=findSeat(0)
    seat=selected.id
    local heading=L("World standings","各國概況")
    local scroller=Controls.RankScroll
    if mode=="player" then heading=civ(selected).."   /   "..selected.name;scroller=Controls.DetailScroll
    elseif mode=="states" then heading=L("City-state diplomacy","城邦外交與任務");scroller=Controls.StateScroll
    elseif mode=="combat" then heading=L("Combat","戰鬥")
    elseif mode=="graph" then heading=L("History","歷史圖表");scroller=Controls.LegendScroll end
    local scrollValue=not reset and scroller:GetScrollValue() or 0
    TruncateString(Controls.Heading,249,heading)
    Controls.Turn:SetText(turnLabel(data.turn))
    Controls.Prev:SetHide(mode~="player")
    Controls.Next:SetHide(mode~="player")
    Controls.Standings:SetHide(mode~="board" and mode~="combat")
    Controls.Inspector:SetHide(mode~="player")
    Controls.Graphs:SetHide(mode~="graph")
    Controls.StatePage:SetHide(mode~="states")
    Controls.Panel:SetHide(false)
    if mode=="player" then inspector(selected)
    elseif mode=="graph" then charts()
    elseif mode=="states" then cityStates(data.players,reset,questPlayer)
    else standings() end
    scroller:SetScrollValue(scrollValue)
    clock=0
end
Controls.LaunchText:SetText("[ICON_CAPITAL] "..L("Spectator","觀戰面板"))
Controls.PlayerHeading:SetText(L("Civilization   /   Player","文明   /   玩家"))
Controls.BoardText:SetText(L("Standings","總覽"))
Controls.CombatText:SetText(L("Combat","戰鬥"))
Controls.HistoryText:SetText(L("Graphs","歷史圖表"))
Controls.StatesText:SetText(L("Quests","城邦任務"))
Controls.CloseText:SetText(L("Minimize","收合"))
Controls.Prev:SetToolTipString(L("Previous civilization","上一個文明"))
Controls.Next:SetToolTipString(L("Next civilization","下一個文明"))
Controls.NoData:SetText(L("Waiting for two recorded turns","等待兩個回合的紀錄"))
Controls.Prev:RegisterCallback(Mouse.eLClick,function() cycle(-1) end)
Controls.Next:RegisterCallback(Mouse.eLClick,function() cycle(1) end)
Controls.Board:RegisterCallback(Mouse.eLClick,function() open("board") end)
Controls.Combat:RegisterCallback(Mouse.eLClick,function() open("combat") end)
Controls.History:RegisterCallback(Mouse.eLClick,function() open("graph") end)
Controls.Close:RegisterCallback(Mouse.eLClick,function() hide();refreshHUD() end)
-- The broadcast is the map view. The existing detail pages replace it only
-- while inspecting data. A seat change tears down every local camera and mask.
hud=CHMBroadcast.new(L,{number=number,sign=sign,tradeText=tradeText,turnLabel=turnLabel,
    civ=civ,bar=bar,metric=metric,inspect=function(id,section) tab=section;inspect(id) end})
picker=CHMCityPicker.new(L,focus,function() picker:hide() end)
local shots={
    settler=L("Settler","移民"),scout=L("Exploration","探索"),battle=L("Front line","交戰前線"),
    siege=L("Under attack","城市受襲"),capture=L("Changed hands","城市易主"),city=L("City","城市")
}
local manualCaption=0
local function opposes(viewer,owner)
    if Teams[Players[viewer]:GetTeam()]:IsAtWar(Players[owner]:GetTeam()) then return true end
    if not hud.default then return false end
    local a=hud.moves[viewer] or hud.default[viewer]
    local b=hud.moves[owner] or hud.default[owner]
    return a and b and a~=b
end
local function visitTile(plot,index,owner)
    director:observe(plot,index,owner,opposes)
end
local function showShot(reason,owner,item)
    local title
    if reason=="wonder" then
        title=L("Wonder","奇觀落成").."  /  "..text(GameInfo.Buildings[item].Description)
    elseif reason=="natural" then
        title=Players[owner]:GetCivilizationShortDescription()..L(" found "," 發現 ")..text(GameInfo.Features[item].Description)
    elseif reason=="border" then
        title=Players[owner]:GetCivilizationShortDescription()..L(" spotted "," 發現 ")..
            Players[item]:GetCivilizationShortDescription()..L("’s border","領土")
    else
        title=shots[reason].."  /  "..Players[owner]:GetCivilizationShortDescription()
    end
    TruncateString(Controls.Shot,186,title)
end
setAuto=function(on,keepFront)
    manualCaption=0
    auto=on
    director:reset(on,keepFront)
    Controls.CameraText:SetText(auto and L("Auto camera","自動鏡頭") or L("Manual camera","手動鏡頭"))
    local tip=auto and L("Manual camera","切換手動鏡頭") or L("Auto camera","自動導播")
    Controls.Camera:SetToolTipString(tip.."  [A][NEWLINE]"..L(
        "Space  Main front   /   Shift + Space  Next front[NEWLINE]No active front? Cycle settlers, scouts and cities.[NEWLINE]Shift + 1–8  Jump to capital",
        "空白鍵  主要戰場   /   Shift + 空白鍵  下一處戰場[NEWLINE]無戰場時輪看移民、斥候與城市。[NEWLINE]Shift + 1–8  定位首都"))
    Controls.Shot:SetText(auto and L("Director","自動導播") or L("Manual","手動鏡頭"))
end
local cleanKeyPending,held,released=false,{},{}
local function stop(reset)
    toast:clear()
    casting,clean,cleanKeyPending=false,false,false
    held,released={},{}
    Controls.Restore:SetHide(true)
    hide()
    picker:reset()
    minimap:reset()
    if reset then hud:reset() else hud.data,hud.moving=nil,false end
    setAuto(false)
    Controls.Broadcast:SetHide(true)
    chrome:reset()
    Controls.Launch:SetHide(not world())
end
local function renderBroadcast()
    local data=snapshotForSeat()
    if not data or #data.players==0 then return false end
    CHMObserverData.enrichBroadcast(data)
    CHMObserverPeople.apply(data)
    for _,p in ipairs(data.players) do totals(p) end
    hud:render(data)
    return true
end
refreshHUD=function()
    if not casting or clean or mode or not world() then return end
    if not renderBroadcast() then stop();return end
    if Controls.Broadcast:IsHidden() then CHMObserverDiplomacy.update(true) end
    Controls.Broadcast:SetHide(false)
    minimap:update(0)
    chrome:apply("broadcast")
    clock=0
end
local function toggleClean()
    if not casting or not world() then return end
    cleanKeyPending=false
    clean=not clean
    Controls.Restore:SetHide(not clean)
    if clean then
        toast:clear()
        hide()
        picker:hide()
        if hud.moving then hud:edit(false) end
        Controls.Broadcast:SetHide(true)
        chrome:apply("clean")
    else refreshHUD() end
end
local function launch()
    if not world() or casting then return end
    CHMObserverWonders.update(false)
    casting=true
    Controls.Launch:SetHide(true)
    refreshHUD()
end
Controls.Launch:RegisterCallback(Mouse.eLClick,launch)
Controls.CastBoardText:SetText(L("Details","總覽"))
Controls.CastCombatText:SetText(L("Combat","戰鬥"))
Controls.CastGraphsText:SetText(L("Graphs","圖表"))
Controls.CastStatesText:SetText(L("City-states","城邦"))
Controls.LocateText:SetText("[ICON_CAPITAL] "..L("Cities","定位城市"))
Controls.ClearText:SetText(L("Hide [Bksp]","清屏 [退格]"))
Controls.RestoreText:SetText(L("Restore broadcast","還原轉播"))
Controls.Clear:SetToolTipString(L("To restore, move the mouse to the top center and click Restore broadcast, or press Backspace or Esc.",
    "清屏後，移到畫面頂端中央點擊「還原轉播」，或按退格鍵或 Esc。"))
Controls.LeaveText:SetText(L("Exit HUD","退出轉播"))
Controls.Leave:SetToolTipString(L("Return to the game interface","返回遊戲介面").."  [Esc]")
Controls.Locate:SetToolTipString(L("Find a city","定位城市").."  [C]")
Controls.CHMCPClose:SetToolTipString(L("Close city list","關閉城市清單").."  [C / Esc]")
local function pageTip(control,link,label,key)
    local tip=label.."  ["..key.."]"
    control:SetToolTipString(tip)
    link:SetToolTipString(tip)
end
pageTip(Controls.CastBoard,Controls.Board,L("Standings","總覽"),"Tab")
pageTip(Controls.CastCombat,Controls.Combat,L("Combat","戰鬥"),"B")
pageTip(Controls.CastGraphs,Controls.History,L("Graphs","歷史圖表"),"T")
pageTip(Controls.CastStates,Controls.States,L("City-state wars and quests","城邦交戰狀態與任務"),"D")
Controls.Close:SetToolTipString(L("Back to map","返回地圖").."  [Esc]")
Controls.CastBoard:RegisterCallback(Mouse.eLClick,function() open("board") end)
Controls.CastCombat:RegisterCallback(Mouse.eLClick,function() open("combat") end)
Controls.CastGraphs:RegisterCallback(Mouse.eLClick,function() open("graph") end)
Controls.CastStates:RegisterCallback(Mouse.eLClick,function() open("states") end)
Controls.States:RegisterCallback(Mouse.eLClick,function() open("states") end)
local function togglePicker()
    if not casting or clean or not world() then return end
    if mode then hide();refreshHUD() end
    if not casting then return end
    if picker:isOpen() then picker:hide() else picker:show() end
end
Controls.Locate:RegisterCallback(Mouse.eLClick,togglePicker)
Controls.Camera:RegisterCallback(Mouse.eLClick,function()
    if casting and world() then setAuto(not auto) end
end)
Controls.Clear:RegisterCallback(Mouse.eLClick,toggleClean)
Controls.Restore:RegisterCallback(Mouse.eLClick,function()
    if clean then toggleClean() end
end)
Controls.Leave:RegisterCallback(Mouse.eLClick,function() stop(false) end)

-- Only the broadcast owns these keys. Keep Ctrl/Alt, number pad, chat,
-- game popups and the CHM picker available to their normal handlers.
local backspace=Keys.VK_BACK or 0x08
local pages={[Keys.VK_TAB]="board",[Keys.B]="combat",[Keys.T]="graph",[Keys.D]="states"}
local function shortcutsBlocked(key)
    if not world() or chrome:editing() or UIManager:GetControl() or UIManager:GetAlt() then return true end
    local function visible(path)
        local c=ContextPtr:LookUpControl("/InGame/"..path)
        return c and not c:IsHidden()
    end
    -- BNW's chat focuses its edit box on Tab release even before typing.
    if key==Keys.VK_TAB and visible("WorldView/DiploCorner") and visible("WorldView/DiploCorner/ChatPanel") then return true end
    return visible("CHMDraft/Shade") or visible("CHMDraft/MapMode") or visible("CHMDraft/WonderCurtain")
end

local function jumpCapital(slot)
    -- All players may have settled while the interface was hidden.
    if not hud.teams and (clean or mode) then renderBroadcast() end
    local id=hud:playerAt(slot)
    local player=id and Players[id]
    local city=player and player:IsAlive() and player:GetCapitalCity()
    if city then jumpTo(city:Plot()) end
end

local function command(key,shift)
    local slot=key>=0x31 and key<=0x38 and key-0x30
    if key==Keys.VK_SPACE then
        local plot,reason,owner=director:hotspot(shift)
        if plot then
            jumpTo(plot,true)
            showShot(reason,owner)
            manualCaption=3
        else
            Controls.Shot:SetText(L("No camera target","暫無鏡頭目標"))
            manualCaption=3
        end
    elseif shift then
        if not slot then return false end
        jumpCapital(slot)
    elseif key==Keys.VK_ESCAPE then
        if clean then toggleClean()
        elseif picker:isOpen() then picker:hide()
        elseif mode then hide();refreshHUD()
        elseif hud.moving or hud.prompt then hud:edit(false)
        else stop() end
    elseif key==Keys.VK_LEFT or key==Keys.VK_RIGHT or key==Keys.VK_UP or key==Keys.VK_DOWN then
        if auto then setAuto(false) end
        return false -- BNW and EUI still perform the pan.
    elseif key==Keys.A then
        setAuto(not auto)
    elseif clean then
        return false
    elseif pages[key] then
        if mode==pages[key] then hide();refreshHUD() else open(pages[key]) end
    elseif key==Keys.C then
        togglePicker()
    elseif slot or key==Keys.Q or key==Keys.E or key==Keys.R then
        if slot==8 and type(Game.ChmGetHistory)~="function" then return false end
        if mode then hide();refreshHUD() end
        if not casting then return true end
        picker:hide()
        if slot then hud:selectTopic(slot)
        elseif key==Keys.R then hud:toggleRotation()
        else hud:stepTopic(key==Keys.Q and -1 or 1) end
    else return false end
    return true
end

-- A focused control can swallow the entire local key sequence on entry
-- (observed with EUI). Both routes still see the engine's key-up. Keep the
-- result through this frame, whichever release arrives first. A false entry
-- means the press belonged to chat, another modifier or the game's own UI.
local function release(key)
    if not casting then return false end
    if released[key]~=nil then return released[key] end
    chrome:clearHiddenChat()
    local claimed=held[key] -- Preserve ownership through popup transitions.
    held[key]=nil
    if key==backspace and claimed~=false then
        claimed=not shortcutsBlocked(key) and not UIManager:GetShift()
        if claimed then cleanKeyPending=true end
    elseif claimed==nil and not shortcutsBlocked(key) then
        -- An Esc consumed by a game popup must not exit the broadcast.
        if key~=Keys.VK_ESCAPE or clean then claimed=command(key,UIManager:GetShift()) end
    end
    released[key]=claimed or false
    return released[key]
end
Events.KeyUpEvent.Add(function(key) release(key) end)
ContextPtr:SetInputHandler(function(msg,key)
    if not casting then return false end
    if msg==KeyEvents.KeyUp then return release(key) end
    if msg~=KeyEvents.KeyDown then return false end
    released[key]=nil
    if held[key]~=nil then return held[key] end
    if shortcutsBlocked(key) then held[key]=false;return false end
    local shift=UIManager:GetShift()
    local claimed=(key==backspace and not shift) or command(key,shift)
    if casting then held[key]=claimed end
    return claimed
end)
local function seatChanged()
    CHMObserverPeople.sync()
    CHMObserverWonders.sync()
    if active~=Game.GetActivePlayer() then CHMObserverEvents.reset() end
    active=Game.GetActivePlayer()
    seat=nil
    stop(true)
end
Events.GameplaySetActivePlayer.Add(seatChanged)
Events.LoadScreenClose.Add(function()
    CHMObserverRuins.reset()
    seatChanged()
end)
-- Keep turn time independent of the HUD, manual camera and modal screens.
-- The synchronized countdown also corrects the age after joining mid-turn.
local timedTurn,turnAge,synced=nil,0,false
local function checkTurn()
    local turn=Game.GetGameTurn()
    if timedTurn~=turn then
        timedTurn,turnAge,synced=turn,0,false
    end
end
Events.EndTurnTimerUpdate.Add(function(fraction)
    if PreGame.GetGameOption("GAMEOPTION_SIMULTANEOUS_TURNS")~=1 then return end
    local length=getEndTurnTimerLength()
    if length>0 then
        checkTurn()
        turnAge,synced=length*fraction,true
    end
end)
local noticeClock=0
local function sampleNotices()
    noticeClock=0
    local visible=showingBroadcast()
    CHMObserverWonders.update(visible)
    CHMObserverDiplomacy.update(visible)
end
Events.NewGameTurn.Add(function()
    CHMObserverRuins.advance()
    checkTurn()
    sampleNotices()
    if not casting or not world() then return end
    if mode then draw(false) else refreshHUD() end
    picker:refresh()
end)
-- Coalesce engine notifications until the city transfer or founding is complete.
local cityClock=0
local function checkCombat()
    if casting and auto then director:combatChanged() end
end
Events.SerialEventCitySetDamage.Add(checkCombat)
Events.SerialEventUnitSetDamage.Add(function(...)
    if casting and auto then director:unitDamageChanged(...) end
end)
GameEvents.UnitPrekill.Add(function(...)
    if casting and auto then director:unitKilled(...) end
end)
local function cityChanged()
    if casting then cityClock,clock=1,3 end
    checkCombat()
end
Events.SerialEventCityCreated.Add(cityChanged)
Events.SerialEventCityCaptured.Add(cityChanged)
Events.SerialEventCityDestroyed.Add(cityChanged)
ContextPtr:SetUpdate(function(delta)
    CHMObserverYields.tick()
    CHMObserverResources.tick(casting)
    if casting and not mode and not clean then toast:tick(delta) end
    for key in pairs(released) do released[key]=nil end
    if cleanKeyPending then
        cleanKeyPending=false
        if active==Game.GetActivePlayer() then toggleClean() end
    end
    checkClock=checkClock+delta
    if checkClock<0.25 then return end
    local elapsed=checkClock
    checkClock=0
    checkTurn()
    if not synced and not Game.IsPaused() then turnAge=turnAge+elapsed end
    synced=false
    if active~=Game.GetActivePlayer() then seatChanged() end
    noticeClock=noticeClock+elapsed
    if noticeClock>=1 then sampleNotices() end
    if not casting then Controls.Launch:SetHide(not world());return end
    if not observer() then stop(true);return end
    if not world() then
        Controls.Restore:SetHide(true)
        if chrome.mode~="normal" then
            toast:clear()
            hide()
            picker:hide()
            Controls.Broadcast:SetHide(true)
            chrome:reset()
        end
        return
    end
    if chrome.mode=="normal" then
        if clean then
            chrome:apply("clean")
            Controls.Restore:SetHide(false)
        else refreshHUD() end
        return
    end
    chrome:refresh()
    clock=clock+elapsed
    if mode then
        if clock>=3 and mode~="graph" then draw(false) end
        return
    end
    if clean and auto and not hud.teams and clock>=3 then
        renderBroadcast()
        clock=0
    end
    if not clean and clock>=3 then refreshHUD() end
    if not clean or auto then minimap:update(elapsed,false,auto and visitTile) end
    if not clean then
        if picker:isOpen() then
            cityClock=cityClock+elapsed
            if cityClock>=1 then picker:refresh();cityClock=0 end
            return
        end
        if hud.moving then return end
        hud:tick(elapsed)
        while true do
            local notice=CHMObserverDiplomacy.take()
            if not notice then break end
            toast:push(notice)
        end
        if not toast.time then
            local event=CHMObserverWonders.take()
            if event then
                for _,p in ipairs(hud.data.players) do
                    if p.id==event.owner then toast:show(event,p);break end
                end
            end
        end
    end
    if manualCaption>0 then
        manualCaption=manualCaption-elapsed
        if manualCaption<=0 then
            Controls.Shot:SetText(auto and L("Director","自動導播") or L("Manual","手動鏡頭"))
        end
    end
    if auto then
        local plot,reason,owner,item=director:update(elapsed,turnAge)
        if plot then
            UI.LookAt(plot,0)
            minimap:lookAt(plot)
            manualCaption=0
            showShot(reason,owner,item)
        end
    end
end)
seatChanged()
