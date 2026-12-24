-- Filter the distribution of all possible games using only the same deals
-- and public picks the player can see. No RNG or access to the saved schedule.
include("CHM_TierOdds")

local function probabilities(seen)
    local sums,total={},0
    for i=1,8 do sums[i]={0,0,0} end
    for schedule,weight in pairs(CHMScheduleOdds) do
        local matches=true
        for i,tier in pairs(seen) do
            if schedule:byte(i)~=48+tier then matches=false break end
        end
        if matches then
            total=total+weight
            for i=1,8 do
                local tier=schedule:byte(i)-47
                sums[i][tier]=sums[i][tier]+weight
            end
        end
    end
    if total==0 then return end
    for _,row in ipairs(sums) do
        for t=1,3 do row[t]=100*row[t]/total end
    end
    return sums
end

local function percent(value)
    if value==0 then return "0%" end
    if value>99.999999 then return "100%" end
    if value<0.05 then return "<0.1%" end
    if value>=99.95 then return ">99.9%" end
    return string.format("%.1f%%",value)
end

function CHMCreateTierPanel(ui,tierName,colors)
    local overall=probabilities({})
    local cachedKey,cachedOdds
    local function match(history,hand)
        local seen,last={},0
        for _,event in ipairs(history) do
            if event.action=="deal" or event.action=="pick" or event.action=="auto" then
                seen[event.round]=event.tier
            end
        end
        if hand and hand.round>0 then seen[hand.round]=hand.tier end
        local key=0
        for i,tier in pairs(seen) do
            key=key+(tier+1)*4^(i-1)
            last=math.max(last,i)
        end
        if key~=cachedKey then
            cachedKey=key
            cachedOdds=key==0 and overall or probabilities(seen)
        end
        return seen,last+1,cachedOdds
    end

    local function summary(turns,history,hand)
        if #turns~=8 then return end
        local _,nextRound,odds=match(history,hand)
        if not odds or not turns[nextRound] then return end
        local parts={}
        for t,chance in ipairs(odds[nextRound]) do
            parts[t]=colors[t]..tierName(t-1).." "..percent(chance).."[ENDCOLOR]"
        end
        local line=ui("ODDS_NEXT",nextRound,turns[nextRound]).."[NEWLINE]"..table.concat(parts,"   ")
        if odds[nextRound][3]>99.999999 then line=line.."[NEWLINE]"..ui("ODDS_GUARANTEED") end
        return line
    end

    local rows={}
    local live=true
    Controls.OddsLabel:SetText(ui("ODDS"))
    Controls.OddsMatchText:SetText(ui("ODDS_MATCH"))
    Controls.OddsOverallText:SetText(ui("ODDS_OVERALL"))
    Controls.OddsRound:SetText(ui("ODDS_ROUND"))
    Controls.OddsTurn:SetText(CHMStrings.TXT_KEY_CHM_TURN)
    for t=1,3 do Controls["OddsTier"..t]:SetText(tierName(t-1)) end
    local function draw()
        Controls.Status:SetText("")
        local turns=Game.ChmGetRoundTurns()
        local seen,nextRound,odds=match(Game.ChmGetHistory(),Game.ChmGetDraft(Game.GetActivePlayer()))
        local available=#turns==8 and odds~=nil
        if not live and available then seen,nextRound,odds={},nil,overall end
        Controls.Header:SetText(ui("ODDS"))
        Controls.OddsMatchActive:SetHide(not live)
        Controls.OddsOverallActive:SetHide(live)
        Controls.OddsSwitch:SetHide(#turns~=8)
        Controls.Subhead:SetText(not available and ui("ODDS_UNAVAILABLE") or
            (live and ui("ODDS_REVEALED") or ui("ODDS_START")))
        Controls.OddsFoot:SetText(available and
            (live and ui("ODDS_START") or ui("ODDS_MIX",unpack(CHMScheduleMix))) or "")
        for i,row in ipairs(rows) do row.Row:SetHide(i>#turns) end
        for i,turn in ipairs(turns) do
            local row=rows[i]
            if not row then
                row={}
                ContextPtr:BuildInstanceForControl("CHMOddsRow",row,Controls.OddsRows)
                rows[i]=row
            end
            row.Round:SetText("R"..i)
            row.Turn:SetText(tostring(turn))
            row.Highlight:SetHide(i~=nextRound)
            local actual=seen[i]
            local left,cumulative=0,0
            for t=1,3 do
                local label,bar=row["Pct"..t],row["Bar"..t]
                local value=available and odds[i][t] or 0
                if actual then value=actual+1==t and 100 or 0 end
                label:SetHide(actual~=nil and actual+1~=t)
                label:SetText(actual and tierName(t-1) or available and percent(value) or "—")
                cumulative=cumulative+value
                local width=math.floor(2.2*cumulative+0.5)-left
                bar:SetHide(width==0)
                if width>0 then
                    bar:SetOffsetVal(left,0)
                    bar:SetSizeX(width)
                    left=left+width
                end
            end
        end
        Controls.OddsRows:CalculateSize()
        Controls.OddsRows:ReprocessAnchoring()
        if available and nextRound and turns[nextRound] then
            local title=ui("ODDS_NEXT",nextRound,turns[nextRound])
            if odds[nextRound][3]>99.999999 then title=title.."  ·  "..ui("ODDS_GUARANTEED") end
            Controls.Status:SetText(title)
        end
    end
    Controls.OddsMatch:RegisterCallback(Mouse.eLClick,function() live=true;draw() end)
    Controls.OddsOverall:RegisterCallback(Mouse.eLClick,function() live=false;draw() end)
    return {summary=summary,draw=draw}
end
