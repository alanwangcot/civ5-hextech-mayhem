-- A separate world-view context. The native snapshot also checks the local seat.
include("InstanceManager")
include("IconSupport")
include("SupportFunctions")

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
    return record and text(record.ShortDescription or record.Description) or "-"
end
local function civ(p) return name(GameInfo.Civilizations[p.civ]) end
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
    {"[ICON_FAITH]",L("Faith","信仰"),L("Current faith and faith per turn","信仰值與每回合信仰收入")},
    {"[ICON_STRENGTH]",L("Army","軍力"),L("Military replacement cost and unit count","重建軍事單位所需的產能與單位數量")},
    {"[ICON_WAR]",L("Damage","傷害"),L("Damage dealt to major civ units and production value destroyed","對主要文明單位造成的傷害與被摧毀單位的產能總值")},
    {"[ICON_GREAT_PEOPLE]",L("People","偉人"),L("Total Great Person points per turn and next birth","每回合偉人點數與下一位偉人誕生時間")},
    {"[ICON_PRODUCTION]",L("Military","軍備佔比"),L("Share of production spent on military units","訓練軍事單位所用的產能佔總產能的比例")},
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
local snapshot,active,clock,checkClock=nil,-1,0,0
local draw
local function observer()
    local id=Game.GetActivePlayer()
    return Game.ChmObserverSnapshot and id and id>=0 and Players[id] and Players[id]:IsObserver()
end
local function hide()
    mode,snapshot=nil,nil
    Controls.Panel:SetHide(true)
end
local function open(view)
    if not observer() then hide();return end
    mode=view
    Controls.RankScroll:SetScrollValue(0)
    Controls.DetailScroll:SetScrollValue(0)
    Controls.LegendScroll:SetScrollValue(0)
    draw(true)
end
local function inspect(id)
    seat=id
    open("player")
end
local function focus(id,objectID,unit)
    if not observer() then return end
    local p=Players[id]
    local object
    if unit then object=p:GetUnitByID(objectID) else object=p:GetCityByID(objectID) end
    if object then
        local plot
        if unit then plot=object:GetPlot() else plot=object:Plot() end
        if plot then hide();UI.LookAt(plot,0) end
    end
end

-- One source for both the sortable standings and the player's tab totals.
local function totals(p)
    local production,army,points,nextBirth=0,0,0,nil
    local cityNames={}
    for _,c in ipairs(p.cities) do
        production=production+c.production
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
local function value(p,i)
    if i==8 then return percent(p.share) end
    return number(p.values[i])
end
local function since()
    return zh and ("自"..turnLabel(snapshot.startTurn).."起統計") or ("Since turn "..snapshot.startTurn)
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
        local title=(names==columns and col[1].." " or "")..col[2]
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
    sortBy=i
    open("board")
end)
local tabs=metric(Controls.Tabs,112,52,columns,function(i)
    tab=i
    open("player")
end)
local graphKeys=metric(Controls.GraphChoices,112,32,series,function(i)
    graph=i
    open("graph")
end)

local function standings()
    local ordered,best={},{}
    for i,key in ipairs(sortKeys) do key.Selected:SetHide(i~=sortBy);best[i]=0 end
    for _,p in ipairs(snapshot.players) do
        ordered[#ordered+1]=p
        for i,n in ipairs(p.values) do best[i]=math.max(best[i],n) end
    end
    table.sort(ordered,function(a,b)
        if a.alive~=b.alive then return a.alive end
        if a.values[sortBy]~=b.values[sortBy] then return a.values[sortBy]>b.values[sortBy] end
        return a.id<b.id
    end)
    ranks:ResetInstances()
    for _,p in ipairs(ordered) do
        local row=ranks:GetInstance()
        CivIconHookup(p.id,32,row.Crest,row.CrestBG,row.CrestShadow,false,true)
        TruncateString(row.Civ,149,civ(p))
        TruncateString(row.Player,149,p.name)
        row.Row:SetAlpha(p.alive and 1 or 0.55)
        for i,n in ipairs(p.values) do
            TruncateString(row["Value"..i],83,value(p,i))
            TruncateString(row["Note"..i],83,p.notes[i])
            bar(row["Bar"..i],i==8 and p.share or ratio(n,best[i]),70)
        end
        row.Row:SetToolTipString(civ(p).."  /  "..p.name.."[NEWLINE]"..L("Click to inspect","點選查看詳情"))
        row.Row:RegisterCallback(Mouse.eLClick,function() inspect(p.id) end)
    end
    Controls.Hint:SetText(L("Select a civilization for details. Click a heading to rank players.   ",
        "選擇文明查看詳情，點選欄名進行排名。   ")..since())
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
    local pop=0
    for _,c in ipairs(p.cities) do
        pop=pop+c.population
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
    return p.notes[2].."    /    "..pop.." [ICON_CITIZEN]    /    "..number(p.values[2]).." [ICON_PRODUCTION] "..L("per turn","每回合")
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
    local symbol=faith and " [ICON_FAITH]" or " [ICON_GOLD]"
    local total=faith and p.faithSpent or p.goldSpent
    local counts=0
    for i=#p.purchases,1,-1 do
        local buy=p.purchases[i]
        if buy.event==event then
            local icon=item(buy)
            local reason=buy.label or ""
            if zh and reason~="" then reason=reasons[reason] or "支出" end
            local label=reason~="" and reason or L("Payment","支出")
            if buy.kind=="plot" then label=L("Land purchase","購買地塊")
            elseif buy.kind=="upgrade" then label=L("Upgrade to ","升級為 ")..name(icon)
            elseif icon then label=name(icon) end
            detail(icon,label,turnLabel(buy.turn),cityName(p,buy.city),icon and reason or "",nil,
                number(buy.amount)..symbol,percent(ratio(buy.amount,total)),ratio(buy.amount,total),cityClick(p,buy.city))
            counts=counts+1
        end
    end
    if counts==0 then detail(nil,L("No purchases","尚無購買紀錄"),since(),"","",nil,"","") end
    return number(total)..symbol.." "..L("spent","支出")
end
local function money(p)
    return number(p.gold).." [ICON_GOLD]    /    "..p.notes[3].."    /    "..purchases(p,false)
end
local function faith(p)
    local pantheon=p.pantheon>=0 and GameInfo.Beliefs[p.pantheon]
    local religion=p.religionName~="" and p.religionName or name(p.religion>=0 and GameInfo.Religions[p.religion])
    detail(nil,religion,L("Religion","宗教"),name(pantheon),L("Pantheon","萬神殿"),nil,
        number(p.prophets).." "..L("Great Prophets","位大預言家"),L("Generated","已誕生"))
    for _,id in ipairs(p.beliefs) do
        local belief=GameInfo.Beliefs[id]
        if belief and id~=p.pantheon then
            detail(nil,name(belief),L("Belief","信條"),text(belief.Description),"",nil,"","")
        end
    end
    return number(p.faith).." [ICON_FAITH]    /    "..p.notes[4].."    /    "..purchases(p,true)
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
    detail(nil,L("Major civilizations","主要文明"),since(),number(p.damage)..L(" HP"," 點傷害"),
        L("Damage to units","對單位造成的傷害"),nil,number(p.equivalent).." [ICON_PRODUCTION]",
        L("Production equivalent","等值產能"))
    detail(nil,L("Units destroyed","摧毀的單位數"),number(p.kills),L("Damage value","等值產能"),
        L("Unit cost × HP lost / max HP","單位成本 × 損失生命值 ÷ 最大生命值"),nil,number(p.destroyed).." [ICON_PRODUCTION]",
        L("Cost of units killed","被摧毀單位的產能總值"))
    return number(p.damage).." [ICON_WAR]    /    "..number(p.kills)..L(" kills"," 個單位被摧毀")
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
    local total=p.militaryProduction+p.otherProduction
    local rest=ratio(p.otherProduction,total)
    detail(nil,L("Military units","軍事單位"),since(),number(p.militaryProduction).." [ICON_PRODUCTION]",
        percent(p.share),p.share,L("Other production","其他項目"),
        number(p.otherProduction).." [ICON_PRODUCTION]    "..percent(rest),rest)
    return L("Total production spent   ","總投入產能   ")..number(total).." [ICON_PRODUCTION]    /    "..
        L("Excludes purchased and free units","不含購買或免費獲得的單位")
end
local sections={research,cities,money,faith,military,damage,people,spending}
local function inspector(p)
    details:ResetInstances()
    for i,key in ipairs(tabs) do
        key.Selected:SetHide(tab~=i)
        TruncateString(key.Value,108,value(p,i))
    end
    local summary=sections[tab](p)
    TruncateString(Controls.Summary,888,summary)
    Controls.Summary:SetToolTipString(summary)
    if tab==2 and #p.cities==0 then detail(nil,L("No cities","無城市"),"","","",nil,"","") end
    if tab==5 and #p.units==0 then detail(nil,L("No military units","無軍事單位"),"","","",nil,"","") end
    local hint=L("Select a category or use the arrows to change civilization.","點選分類查看詳情，或用箭頭切換文明。")
    if tab==2 or tab==7 then hint=L("Click a city row to locate it on the map.","點選城市列即可在地圖上定位。")
    elseif tab==5 then hint=L("Click a unit to locate it on the map.","點選單位即可在地圖上定位。") end
    Controls.Hint:SetText(hint.."    /    "..since())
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
draw=function(reset)
    if not mode or not observer() then hide();return end
    local data=Game.ChmObserverSnapshot()
    if not data or #data.players==0 then hide();return end
    snapshot=data
    for _,p in ipairs(data.players) do totals(p) end
    local selected=findSeat(0)
    seat=selected.id
    local heading=L("World standings","各國概況")
    local scroller=Controls.RankScroll
    if mode=="player" then heading=civ(selected).."   /   "..selected.name;scroller=Controls.DetailScroll
    elseif mode=="graph" then heading=L("History","歷史圖表");scroller=Controls.LegendScroll end
    local scrollValue=not reset and scroller:GetScrollValue() or 0
    TruncateString(Controls.Heading,350,heading)
    Controls.Turn:SetText(turnLabel(data.turn))
    Controls.Prev:SetHide(mode~="player")
    Controls.Next:SetHide(mode~="player")
    Controls.Standings:SetHide(mode~="board")
    Controls.Inspector:SetHide(mode~="player")
    Controls.Graphs:SetHide(mode~="graph")
    Controls.Panel:SetHide(false)
    if mode=="player" then inspector(selected)
    elseif mode=="graph" then charts()
    else standings() end
    scroller:SetScrollValue(scrollValue)
    clock=0
end
Controls.LaunchText:SetText("[ICON_CAPITAL] "..L("Spectator","觀戰面板"))
Controls.PlayerHeading:SetText(L("Civilization   /   Player","文明   /   玩家"))
Controls.BoardText:SetText(L("Standings","總覽"))
Controls.HistoryText:SetText(L("Graphs","歷史圖表"))
Controls.CloseText:SetText(L("Minimize","收合"))
Controls.Prev:SetToolTipString(L("Previous civilization","上一個文明"))
Controls.Next:SetToolTipString(L("Next civilization","下一個文明"))
Controls.NoData:SetText(L("Waiting for two recorded turns","等待兩個回合的紀錄"))
Controls.Prev:RegisterCallback(Mouse.eLClick,function() cycle(-1) end)
Controls.Next:RegisterCallback(Mouse.eLClick,function() cycle(1) end)
Controls.Board:RegisterCallback(Mouse.eLClick,function() open("board") end)
Controls.History:RegisterCallback(Mouse.eLClick,function() open("graph") end)
Controls.Close:RegisterCallback(Mouse.eLClick,hide)
Controls.Launch:RegisterCallback(Mouse.eLClick,function()
    if mode then hide() else open("board") end
end)

local function seatChanged()
    hide()
    seat=nil
    active=Game.GetActivePlayer()
    Controls.Launch:SetHide(not observer() or UI.IsCityScreenUp())
end
Events.GameplaySetActivePlayer.Add(seatChanged)
Events.LoadScreenClose.Add(seatChanged)
Events.NewGameTurn.Add(function() if mode then draw(false) end end)
ContextPtr:SetUpdate(function(delta)
    clock=clock+delta
    checkClock=checkClock+delta
    if checkClock<0.25 then return end
    checkClock=0
    if active~=Game.GetActivePlayer() then seatChanged() end
    local available=observer() and not UI.IsCityScreenUp()
    Controls.Launch:SetHide(not available)
    if not available or not mode then
        if mode then hide() end
        clock=0
    elseif clock>=3 then
        if mode~="graph" then draw(false) else clock=0 end
    end
end)
seatChanged()
