-- Live city-state diplomacy. A global quest can have different recipients
-- and standings. Personal requests always keep their individual recipient.
CHMObserverStates={}

function CHMObserverStates.new(L,civ,turns,scroll,locate)
    local C=Controls
    local filters=InstanceManager:new("CHMCPFilter","Row",C.StateFilters)
    local rows=InstanceManager:new("CHMObserverState","Row",C.StateRows)
    local selected,states,majors
    local names={
        KILL_CAMP=L("Clear barbarian camp","清剿蠻族營地"),ROUTE=L("Build road to capital","修路連通首都"),
        CONNECT_RESOURCE=L("Connect resource","連接資源"),CONSTRUCT_WONDER=L("Build wonder","建造奇觀"),
        GREAT_PERSON=L("Recruit great person","招募偉人"),KILL_CITY_STATE=L("Conquer city-state","消滅城邦"),
        FIND_PLAYER=L("Find territory","發現領土"),FIND_NATURAL_WONDER=L("Discover natural wonder","發現自然奇觀"),
        GIVE_GOLD=L("Gift gold","贈送金幣"),PLEDGE_TO_PROTECT=L("Pledge protection","承諾保護"),
        CONTEST_CULTURE=L("Culture contest","文化競賽"),CONTEST_FAITH=L("Faith contest","信仰競賽"),
        CONTEST_TECHS=L("Technology contest","科技競賽"),INVEST=L("Gold gift bonus","贈金加成"),
        BULLY_CITY_STATE=L("Demand tribute","索取貢品"),DENOUNCE_MAJOR=L("Denounce civilization","譴責文明"),
        SPREAD_RELIGION=L("Spread religion","傳播宗教"),TRADE_ROUTE=L("Establish trade route","建立商路"),
        INVADING_BARBS=L("Repel barbarians","擊退入侵蠻族"),GIFT_UNIT=L("Gift a military unit","贈送軍事單位")
    }

    local function objective(q)
        local name=names[q.kind]
        if not q.target then return name end
        local bully=q.kind=="GIVE_GOLD" or q.kind=="PLEDGE_TO_PROTECT"
        return name.." · "..(bully and L("Bullied by ","威脅方 ") or "")..q.target
    end
    local function scope(q)
        return q.event and L("Event","事件") or q.global and L("Global","公共") or L("Personal","專屬")
    end
    local function standingTasks(players)
        local byId={}
        for _,p in ipairs(players) do
            p.questLines={}
            byId[p.id]=p.questLines
        end
        local current=CHMObserverData.cityStates(players)
        -- Put personal assignments first and keep the city-state order stable.
        for _,personal in ipairs({true,false}) do
            for _,state in ipairs(current) do
                for _,q in ipairs(state.quests) do
                    if (q.global==false)==personal then
                        local label=scope(q).."  "..state.name.." · "..objective(q)
                        table.insert(byId[q.player],label..(q.turns and "  "..turns(q.turns) or ""))
                    end
                end
            end
        end
    end

    local function requests(state)
        local list,shared={},{}
        for _,q in ipairs(state.quests) do
            if not selected or selected==q.player then
                local label=objective(q)
                local key=label.."/"..(q.turns or "")
                local record=shared[key]
                if not record then
                    record={quest=q,label=label,players={}}
                    list[#list+1]=record
                    if q.global or q.event then shared[key]=record end
                end
                table.insert(record.players,majors[q.player].label)
            end
        end
        return list
    end

    local function draw(state)
        local enemies={}
        for _,id in ipairs(state.wars) do
            if not selected or selected==id then table.insert(enemies,majors[id].label) end
        end
        local list=requests(state)
        local row=rows:GetInstance()
        row.Header:SetHide(false)
        row.Quest:SetHide(true)
        TruncateString(row.CityState,172,state.name)
        local status=L("At peace","和平")
        if #enemies>0 then status=L("At war with ","交戰中  ")..table.concat(enemies," · ") end
        row.Peace:SetHide(#enemies>0)
        row.War:SetHide(#enemies==0)
        TruncateString(#enemies>0 and row.War or row.Peace,370,status)
        row.Empty:SetHide(#list>0)
        row.Empty:SetText(L("No active quests","暫無任務"))
        row.Row:SetToolTipString(state.name.."  /  "..status.."[NEWLINE]"..L("Locate city-state","定位城邦"))
        row.Row:RegisterCallback(Mouse.eLClick,function() locate(state.id) end)
        for _,entry in ipairs(list) do
            local q=entry.quest
            local task=rows:GetInstance()
            task.Header:SetHide(true)
            task.Quest:SetHide(false)
            task.Row:ClearCallback(Mouse.eLClick)
            local category=scope(q)
            task.Scope:SetText(category)
            local participants=table.concat(entry.players," · ")
            TruncateString(task.Goal,300,entry.label)
            TruncateString(task.Recipients,215,participants)
            local left=q.turns and turns(q.turns) or ""
            task.Remaining:SetText(left)
            task.Row:SetToolTipString(state.name.."  /  "..category.."  "..entry.label.."  "..left.."[NEWLINE]"..participants)
        end
    end

    local function show()
        rows:ResetInstances()
        C.StateAllMark:SetHide(selected~=nil)
        for _,state in ipairs(states) do draw(state) end
        scroll(C.StateScroll,C.StateRows)
        C.StateEmpty:SetHide(#states>0)
        C.Hint:SetText(L("Select a city-state to locate it. Contest scores show each player's score / highest score.",
            "點選城邦名稱可定位。競賽數字為玩家得分 / 目前最高分。"))
    end
    local function choose(id)
        if id==selected then return end
        selected=id
        C.StateScroll:SetScrollValue(0)
        for player,filter in pairs(majors) do
            filter.mark:SetHide(selected~=player)
        end
        show()
    end
    C.StateAll:RegisterCallback(Mouse.eLClick,function() choose(nil) end)
    C.StateAllText:SetText(L("All players","全部玩家"))
    C.StateEmpty:SetText(L("No living city-states","目前沒有存活的城邦"))
    C.StateGoal:SetText(L("City-state and quest","城邦與任務"))
    C.StateRecipient:SetText(L("Participants","參與玩家"))
    C.StateTurns:SetText(L("Time left","剩餘回合"))
    local function page(players,reset,questPlayer)
        states=CHMObserverData.cityStates(players)
        local old=reset and 0 or C.StateFilterScroll:GetScrollValue()
        local seen={}
        majors={}
        filters:ResetInstances()
        for _,p in ipairs(players) do
            if Players[p.id]:IsAlive() then
                local title=civ(p)
                if seen[title] then seen[title].duplicate=true end
                majors[p.id]={name=title,nick=p.name,duplicate=seen[title]~=nil}
                seen[title]=majors[p.id]
            end
        end
        if reset or not majors[selected] then selected=questPlayer end
        for _,p in ipairs(players) do
            local id=p.id
            local owner=majors[id]
            if owner then
                local row=filters:GetInstance()
                CivIconHookup(id,32,row.Crest,row.BG,row.Shadow,false,true)
                owner.mark=row.Selected
                row.Selected:SetHide(selected~=id)
                local full=owner.name.." / "..owner.nick
                owner.label=owner.duplicate and full or owner.name
                TruncateString(row.Civ,118,owner.label)
                row.Count:SetHide(true)
                row.Row:SetToolTipString(full)
                row.Row:RegisterCallback(Mouse.eLClick,function() choose(id) end)
            end
        end
        scroll(C.StateFilterScroll,C.StateFilters)
        C.StateFilterScroll:SetScrollValue(old)
        show()
    end
    return page,standingTasks
end
