-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
Game.SetOption("GAMEOPTION_SIMULTANEOUS_TURNS", true)

-- The archer fault fixture uses the lowest visible ID even after a reload.
local function visibleOpponentArcher(seat)
    local owner = 1 - seat -- Only the two-player encounter prepares one.
    local player, enemy = Players[seat], Players[owner]
    if not player:IsHuman() or not enemy:IsHuman() then return end
    local team = player:GetTeam()
    local chosen
    for unit in enemy:Units() do
        if unit:GetOwner() == owner and unit:GetUnitType() == GameInfoTypes.UNIT_ARCHER
            and not unit:IsDead() and not unit:IsDelayedDeath()
            and unit:GetPlot():IsVisible(team, false) and not unit:IsInvisible(team, false, 1)
            and (not chosen or unit:GetID() < chosen:GetID()) then
            chosen = unit
        end
    end
    return chosen
end

-- The engine selects a winning team and victory type. Losing a city
-- or becoming inactive by itself does not decide a match.
local function gameResult()
    local team, victory = Game.GetWinner(), Game.GetVictory()
    if team < 0 or victory < 0 then return "" end
    return string.format(',"result":{"team":%d,"victory":%d}', team, victory)
end

local function view(state)
    local seat = Game.GetActivePlayer()
    local p = Players[seat]
    local result = gameResult()
    if not p:IsAlive() and result == "" then result = ',"eliminated":true' end
    -- Report our listings and only the rival listings visible in the Exchange tab.
    local function offers(key, writing, art, artifact)
        if writing >= 0 or art >= 0 or artifact >= 0 then
            result = result .. string.format(',"%s":[%d,%d,%d]', key, writing, art, artifact)
        end
    end
    offers("workOffers", p:GetSwappableGreatWriting(), p:GetSwappableGreatArt(), p:GetSwappableGreatArtifact())
    -- Keys about one rival end in that seat, unless there is only one rival.
    local seats = Game.ChmProbeSeats()
    local function about(key, rival) return seats > 2 and key .. "-" .. rival or key end
    for _, row in ipairs(p:GetOthersGreatWorks()) do
        if row.iPlayer < seats and row.iPlayer ~= seat then
            offers(about("rivalWorks", row.iPlayer), row.WritingIndex, row.ArtIndex, row.ArtifactIndex)
        end
    end
    -- Only the reporting player sees their agents and pending technology choice.
    local agents = {}
    for _, spy in ipairs(p:GetEspionageSpies()) do
        agents[#agents+1] = string.format('{"id":%d,"x":%d,"y":%d,"rank":"%s","state":"%s","turns":%d,"progress":%d,"diplomat":%s}',
            spy.AgentID, spy.CityX, spy.CityY, spy.Rank, spy.State, spy.TurnsLeft, spy.PercentComplete, tostring(spy.IsDiplomat))
    end
    if #agents > 0 then result = result .. ',"agents":[' .. table.concat(agents, ",") .. ']' end
    for rival = 0, seats-1 do
        local pendingTech = rival ~= seat and p:GetNumTechsToSteal(rival) or 0
        if pendingTech > 0 then result = result .. string.format(',"%s":%d', about("steals", rival), pendingTech) end
    end
    local picker, site = Game.ChmProbePendingUnitChoice(seat, ButtonPopupTypes.BUTTONPOPUP_CHOOSE_GOODY_HUT_REWARD)
    if picker then result = result .. string.format(',"goody":[%d,%d]', picker, site) end
    local rescued, original = Game.ChmProbePendingUnitChoice(seat, ButtonPopupTypes.BUTTONPOPUP_RETURN_CIVILIAN)
    if rescued then result = result .. string.format(',"civilian":[%d,%d]', rescued, original) end
    local dig = p:GetNextDigCompletePlot()
    if dig then result = result .. ',"archaeology":' .. dig:GetPlotIndex() end
    local pending, religion = Game.ChmProbePendingReligion(seat), p:GetReligionCreatedByPlayer()
    if pending then result = result .. (religion > 0 and ',"enhancing":' or ',"founding":') .. pending end
    if religion > 0 then
        local holy = Game.GetHolyCityForReligion(religion, seat)
        local name = Game.GetReligionName(religion)
        name = name ~= GameInfo.Religions[religion].Description and string.format(',"name":%q', name) or ""
        result = result .. string.format(',"religion":{"id":%d,"holy":%d,"beliefs":[%s]%s}', religion,
            holy and holy:Plot():GetPlotIndex() or -1, table.concat(Game.GetBeliefsInReligion(religion), ","), name)
    end
    if Game.ChmProbePantheonPending(seat) then result = result .. ',"pendingPantheon":true' end
    local faithEarned, threshold, prophets, freeEver, policies, added, bought = Game.ChmProbeEarnings()
    local branches = {}
    for row in GameInfo.PolicyBranchTypes() do
        if p:IsPolicyBranchUnlocked(row.ID) then
            branches[#branches+1] = string.format("[%d,%s]", row.ID, tostring(p:IsPolicyBranchBlocked(row.ID)))
        end
    end
    result = result .. string.format(',"cultureEarned":%d,"previousCulture":%d,"policyCost":%d,"policies":[%s],"branches":[%s],"freePolicies":%d,"freePoliciesEver":%d,"freeTenets":%d,"era":%d',
        p:GetJONSCultureEverGenerated(), p:GetLastTurnLifetimeCulture(), p:GetNextPolicyCost(), table.concat(policies, ","),
        table.concat(branches, ","), p:GetNumFreePolicies(), freeEver, p:GetNumFreeTenets(), p:GetCurrentEra())
    result = result .. string.format(',"faithEarned":%d,"faithThreshold":%d,"prophets":%d,"faithPeople":%d,"faithPurchase":[%d,%d],"faithBought":[%s]',
        faithEarned, threshold, prophets, p:GetNumFaithGreatPeople(), p:GetFaithPurchaseType(), p:GetFaithPurchaseIndex(),
        table.concat(bought, ","))
    result = result .. string.format(',"whole":[%d,%d,%d,%d]', Game.ChmProbeWhole())
    local admirals, promotions = Game.ChmProbeTraining()
    local training = {}
    for unit in p:Units() do
        local owned = promotions[unit:GetID()]
        if owned then
            training[#training+1] = string.format('"%d":{"level":%d,"needed":%d,"ready":%s,"spent":%s,"promotions":[%s]}',
                unit:GetID(), unit:GetLevel(), unit:ExperienceNeeded(), tostring(unit:IsPromotionReady()),
                tostring(unit:IsOutOfAttacks()), table.concat(owned, ","))
        end
    end
    result = result .. string.format(',"combatXP":[%d,%d,%d,%d],"training":{%s}',
        p:GetCombatExperience(), p:GetNavalCombatExperience(), p:GetGreatGeneralsCreated(), admirals, table.concat(training, ","))
    if p:IsUsingMayaCalendar() then
        local chosen = {}
        for row in GameInfo.Units{Special = "SPECIALUNIT_PEOPLE"} do
            local cycle = p:GetUnitBaktun(row.ID)
            if cycle > 0 then chosen[#chosen+1] = string.format("[%d,%d]", row.ID, cycle) end
        end
        result = result .. string.format(',"maya":{"remaining":%d,"chosen":[%s],"repeatable":%s}',
            p:GetNumMayaBoosts(), table.concat(chosen, ","), tostring(p:IsFreeMayaGreatPersonChoice()))
    end
    local freePeople = p:GetNumFreeGreatPeople()
    if freePeople > 0 then result = result .. ',"freePeople":' .. freePeople end
    local ideology = p:GetLateGamePolicyTree()
    if ideology >= 0 then
        local tenets = {}
        for policy in GameInfo.Policies{PolicyBranchType = GameInfo.PolicyBranchTypes[ideology].Type} do
            if p:HasPolicy(policy.ID) then tenets[#tenets+1] = policy.ID end
        end
        result = result .. string.format(',"ideology":{"id":%d,"free":%d,"tenets":[%s]}',
            ideology, p:GetNumFreeTenets(), table.concat(tenets, ","))
        if p:GetPublicOpinionUnhappiness() > 0 then
            result = result .. string.format(',"pressure":[%d,%d]', p:GetPublicOpinionPreferredIdeology(), p:GetPublicOpinionUnhappiness())
        end
        if p:GetAnarchyNumTurns() > 0 then result = result .. ',"anarchy":' .. p:GetAnarchyNumTurns() end
    elseif Game.ChmProbePendingIdeology(seat) then
        result = result .. ',"pendingIdeology":true'
    end
    if p:GetGoldenAgeTurns() > 0 or p:GetNumUnitGoldenAges() > 0 then
        result = result .. string.format(',"goldenAge":{"turns":%d,"fromUnits":%d}',
            p:GetGoldenAgeTurns(), p:GetNumUnitGoldenAges())
    end
    local cards = Game.ChmGetDraft ~= nil -- A plain Brave New World match has none.
    local revision = cards and Game.ChmGetUseRevision(seat) or 0
    if revision > 0 then result = result .. ',"useRevision":' .. revision end
    local count = cards and Game.ChmGetDetail(seat, 88, 2) or -1
    if count >= 0 then
        -- Only compare this seat's riders and marker, even before a destination is chosen.
        local riders = {}
        for i = 1, count do riders[i] = Game.ChmGetDetail(seat, 88, i+3) end
        result = result .. string.format(',"chronoshift":{"units":[%s],"target":%d,"turn":%d,"remaining":%d}',
            table.concat(riders, ","), Game.ChmGetDetail(seat, 88, 0), Game.ChmGetDetail(seat, 88, 1),
            Game.ChmGetRemaining(seat, 88))
    end
    local due = Game.ChmProbeScientistDue()
    if due then result = result .. ',"scientistDue":' .. due end
    for i = 0, seats-1 do
        assert(Players[i]:IsHuman() or not Players[i]:IsAlive() or Game.ChmProbeDelegated(i))
        assert(i == seat or not cards or not Game.ChmGetDraft(i), "Opponent's hidden offer is visible")
    end
    local picks = {}
    for _, event in ipairs(cards and Game.ChmGetHistory() or {}) do
        if event.action == "pick" or event.action == "auto" then
            picks[#picks+1] = string.format('[%d,%d,%d,"%s"]',
                event.player, event.round, event.card, event.action)
        elseif event.action == "deal" or event.action == "reroll" then
            assert(event.player == seat, "Opponent's private draft history is visible")
        end
    end
    local city, others = "null", {}
    local hasReligion = Game.GetNumReligionsFounded() > 0
    for c in p:Cities() do
        local tail = {}
        for index = 1, c:GetOrderQueueLength()-1 do
            local kind, item = c:GetOrderFromQueue(index)
            tail[index] = string.format("[%d,%d]", kind, item)
        end
        local orders = #tail > 0 and ',"tail":[' .. table.concat(tail, ",") .. ']' or ""
        local project = c:GetProductionProject()
        if project >= 0 then orders = orders .. ',"project":' .. project end
        local process = c:GetProductionProcess()
        if process >= 0 then orders = orders .. ',"process":' .. process end
        local workers, land = {}, {}
        for index = 1, c:GetNumCityPlots()-1 do
            local plot = c:GetCityIndexPlot(index)
            if plot and plot:GetOwner() == seat and plot:GetCityPurchaseID() == c:GetID() then
                land[#land+1] = index
            end
            if plot and c:IsWorkingPlot(plot) then
                workers[#workers+1] = string.format("[%d,%d]", index, c:IsForcedWorkingPlot(plot) and 1 or 0)
            end
        end
        local assignments = string.format(',"focus":%d,"avoid":%s,"workers":[%s],"land":[%s],"buildings":%d,"idle":%d',
            c:GetFocusType(), tostring(c:IsForcedAvoidGrowth()), table.concat(workers, ","), table.concat(land, ","),
            c:GetNumBuildings(), c:GetSpecialistCount(GameDefines.DEFAULT_SPECIALIST))
        if c:IsNoAutoAssignSpecialists() then
            local slots = {}
            for row in GameInfo.Buildings("SpecialistCount > 0") do
                if c:IsHasBuilding(row.ID) then
                    slots[#slots+1] = string.format("[%d,%d]", row.ID, c:GetNumSpecialistsInBuilding(row.ID))
                end
            end
            assignments = assignments .. ',"manualSlots":[' .. table.concat(slots, ",") .. ']'
        end
        if c:GetNumGreatWorks() > 0 then
            local works = {}
            for building in GameInfo.Buildings() do
                if building.GreatWorkCount > 0 and c:IsHasBuilding(building.ID) then
                    local class = GameInfoTypes[building.BuildingClass]
                    for slot = 0, building.GreatWorkCount - 1 do
                        local id = c:GetBuildingGreatWork(class, slot)
                        if id >= 0 then
                            works[#works+1] = string.format("[%d,%d,%d,%d]", class, slot, id, Game.GetGreatWorkType(id))
                        end
                    end
                end
            end
            assignments = assignments .. ',"works":[' .. table.concat(works, ",") .. ']'
        end
        if added[c:GetID()] then
            assignments = assignments .. ',"addedBuildings":[' .. table.concat(added[c:GetID()], ",") .. ']'
        end
        if hasReligion then
            local followers = {}
            for row in GameInfo.Religions() do
                local n = c:GetNumFollowers(row.ID)
                if n > 0 then followers[#followers+1] = string.format('"%d":%d', row.ID, n) end
            end
            assignments = assignments .. string.format(',"majority":%d,"followers":{%s}',
                c:GetReligiousMajority(), table.concat(followers, ","))
        end
        local conquest = string.format(',"x":%d,"y":%d,"hp":%d,"maxHp":%d,"capture":%s,"occupied":%s,"puppet":%s,"resistance":%d,"razing":%d,"bombarded":%s',
            c:GetX(), c:GetY(), c:GetMaxHitPoints()-c:GetDamage(), c:GetMaxHitPoints(), tostring(Game.ChmProbeCapturePending(c)),
            tostring(c:IsOccupied()), tostring(c:IsPuppet()), c:GetResistanceTurns(), c:GetRazingTurns(),
            tostring(c:HasPerformedRangedStrikeThisTurn()))
        local value = string.format('{"id":%d,"owner":%d,"turn":%d,"population":%d,"food100":%d,"growth":%d,"queue":%d,"unit":%d,"building":%d,"needed":%d,"production100":%d%s}',
            c:GetID(), c:GetOwner(), Game.GetGameTurn(), c:GetPopulation(), c:GetFoodTimes100(), c:GrowthThreshold(), c:GetOrderQueueLength(),
            c:GetProductionUnit(), c:GetProductionBuilding(), c:GetProductionNeeded(), c:GetProductionTimes100(), orders .. assignments .. conquest)
        if c:IsCapital() then city = value else others[#others+1] = value end
    end
    local terrain = {}
    for id, jobs in pairs(Game.ChmProbeWorkerPlots()) do
        local tile = Map.GetPlotByIndex(id)
        local resource = tile:GetResourceType(p:GetTeam())
        local progress = #jobs > 0 and "," .. table.concat(jobs, ",") or ""
        terrain[#terrain+1] = string.format('"%d":[%d,%d,%d,%d,%d,%d,%d%s]', id,
            tile:GetFeatureType(), tile:GetImprovementType(), tile:IsImprovementPillaged() and 1 or 0,
            tile:GetRouteType(), tile:IsRoutePillaged() and 1 or 0, resource,
            resource >= 0 and p:GetNumResourceTotal(resource, false) or 0, progress)
    end
    local opponent = ""
    local visible = {}
    local team = Teams[p:GetTeam()]
    -- City IDs are unique only within their owner's roster.
    for owner = 0, GameDefines.MAX_CIV_PLAYERS-1 do
        local enemy = Players[owner]
        if enemy and enemy:IsAlive() and owner ~= seat and (owner < seats or team:IsAtWar(enemy:GetTeam())) then
            for c in enemy:Cities() do
                if c:Plot():IsVisible(p:GetTeam(), false) then
                    visible[#visible+1] = string.format('"%d-%d":[%d,%d,%d,%d]', owner, c:GetID(), c:GetX(), c:GetY(),
                        c:GetMaxHitPoints()-c:GetDamage(), c:GetMaxHitPoints())
                end
            end
        end
    end
    if #visible > 0 then opponent = opponent .. ',"enemyCities":{' .. table.concat(visible, ",") .. '}' end
    local projects = {}
    for row in GameInfo.Projects() do
        local count = team:GetProjectCount(row.ID)
        if count > 0 then projects[#projects+1] = string.format('"%d":%d', row.ID, count) end
    end
    if #projects > 0 then result = result .. ',"projects":{' .. table.concat(projects, ",") .. '}' end
    local minors = Game.ChmProbeGiftStatus()
    if #minors > 0 then opponent = opponent .. ',"cityStates":[' .. table.concat(minors, ",") .. ']' end
    -- What this player has open or signed with each of the others.
    local deals, relations, goods = Game.ChmProbeDealStatus(seat)
    if deals ~= "[]" then opponent = opponent .. ',"deals":' .. deals end
    if relations ~= "[]" then opponent = opponent .. ',"relations":' .. relations end
    if goods ~= "[]" then opponent = opponent .. ',"goods":' .. goods end
    -- The comparison reports the public agenda and this player's own
    -- remaining decisions. Both game cores replay the ballots.
    local league = Game.GetActiveLeague()
    if league then
        local function resolutions(list)
            local rows = {}
            for _, item in ipairs(list) do
                rows[#rows+1] = string.format("[%d,%d,%d]", item.ID, item.Type, item.ProposerDecision or -1)
            end
            return "[" .. table.concat(rows, ",") .. "]"
        end
        opponent = opponent .. string.format(',"league":{"id":%d,"host":%d,"turns":%d,"session":%s,"proposals":%d,"votes":%d,"spent":%d,"enact":%s,"repeal":%s,"active":%s}',
            league:GetID(), league:GetHostMember(), league:GetTurnsUntilSession(), tostring(league:IsInSession()),
            league:GetRemainingProposalsForMember(seat), league:GetRemainingVotesForMember(seat),
            league:GetSpentVotesForMember(seat), resolutions(league:GetEnactProposals()),
            resolutions(league:GetRepealProposals()), resolutions(league:GetActiveResolutions()))
    end
    -- Only the current player's established outbound routes. Read the same
    -- per-turn yields in hundredths that the BNW trade overview displays.
    local routes = {}
    for _, r in ipairs(p:GetTradeRoutes()) do
        routes[#routes+1] = string.format("[%d,%d,%d,%d,%d,%d,%d,%d,%d]",
            r.FromCity:Plot():GetPlotIndex(), r.ToCity:Plot():GetPlotIndex(), r.ToID, r.Domain, r.TurnsLeft,
            r.FromGPT, r.FromScience, r.ToFood, r.ToProduction)
    end
    local tech = p:GetCurrentResearch()
    local cost, overflow = Game.ChmProbeResearch100()
    local queue = {}
    if tech >= 0 then
        local science = Teams[p:GetTeam()]:GetTeamTechs()
        queue[1] = string.format("[%d,%d]", tech, science:GetResearchProgressTimes100(tech))
        if p:GetLengthResearchQueue() > 1 then
            for row in GameInfo.Technologies() do
                local pos = p:GetQueuePosition(row.ID)
                if pos > 1 then
                    queue[pos] = string.format("[%d,%d]", row.ID, science:GetResearchProgressTimes100(row.ID))
                end
            end
        end
    end
    return string.format('{"seat":%d,"seed":%.0f,"player":%s%s,"gold100":%d,"plotsBought":%d,"city":%s,"otherCities":[%s],"culture":%d,"faith":%d,"pantheon":%d,"tech":%d,"freeTechs":%d,"progress":%d,"cost100":%d,"overflow100":%d,"researchQueue":[%s],"routes":[%s],"picks":[%s],"terrain":{%s}}',
        seat, ProbeSeed(), state(p), opponent .. result, Game.ChmProbeGold100(), p:GetNumPlotsBought(), city, table.concat(others, ","), p:GetJONSCulture(), p:GetFaith(), p:GetBeliefInPantheon(),
        tech, p:GetNumFreeTechs(), tech >= 0 and p:GetResearchProgress(tech) or 0, cost, overflow, table.concat(queue, ","),
        table.concat(routes, ","), table.concat(picks, ","), table.concat(terrain, ","))
end

local function unstack(unit, seat)
    local function open(plot)
        return plot and not plot:IsCity() and not plot:IsWater() and unit:CanMoveThrough(plot)
    end
    local function tryMove(target)
        ProbeMission(unit:GetID(), GameInfoTypes.MISSION_MOVE_TO, target:GetX(), target:GetY(), seat)
        -- A longer route may take more than this turn. Cancel any remainder
        -- and use another exit if the unit is still stacked in the city.
        if not unit:AtPlot(target) then unit:PopMission() end
        return unit:CanHold(unit:GetPlot()) or not unit:CanMove()
    end
    local neighbors = {}
    for direction = 0, 5 do
        local nextPlot = Map.PlotDirection(unit:GetX(), unit:GetY(), direction)
        if open(nextPlot) then
            if nextPlot:GetNumFriendlyUnitsOfType(unit) == 0 and tryMove(nextPlot) then return end
            neighbors[direction] = nextPlot
        end
    end
    -- The SDK can cross a friendly unit. Check the bends too, since the
    -- straight path may exhaust the warrior before it reaches a free tile.
    for _, bend in ipairs({0, -1, 1}) do
        for direction = 0, 5 do
            local neighbor = neighbors[direction]
            if neighbor then
                local target = Map.PlotDirection(neighbor:GetX(), neighbor:GetY(), (direction + bend) % 6)
                if open(target) and target:GetNumFriendlyUnitsOfType(unit) == 0 and tryMove(target) then
                    return
                end
            end
        end
    end
end

local function finishUnit(unit, seat)
    local ready = unit:IsReadyToMove()
    if ready and not unit:CanHold(unit:GetPlot()) then unstack(unit, seat) end
    while unit:IsPromotionReady() do
        local promotion
        for row in GameInfo.UnitPromotions() do
            if (not promotion or row.ID < promotion) and unit:CanPromote(row.ID, -1) then
                promotion = row.ID
            end
        end
        unit:Promote(assert(promotion), -1)
    end
    -- A unit still completing the move can have points left for this turn.
    if ready and unit:CanMove() and unit:CanHold(unit:GetPlot()) then
        ProbeMission(unit:GetID(), GameInfoTypes.MISSION_SKIP, -1, -1, seat)
    end
end

local function canProduce(city, kind, item)
    if kind == "train" then return GameInfo.Units[item] and city:CanTrain(item) end
    if kind == "create" then return GameInfo.Projects[item] and city:CanCreate(item) end
    if kind == "maintain" then return GameInfo.Processes[item] and city:CanMaintain(item) end
    return kind == "construct" and GameInfo.Buildings[item] and city:CanConstruct(item)
end

local function productionChoices()
    local choices = {}
    local function add(c, kind, rows)
        for row in rows() do
            if canProduce(c, kind, row.ID) then
                choices[#choices+1] = string.format('{"city":%d,"kind":"%s","item":%d,"name":"%s"}',
                    c:GetID(), kind, row.ID, row.Type)
            end
        end
    end
    for c in Players[Game.GetActivePlayer()]:Cities() do
        if c:GetOrderQueueLength() == 0 and not c:IsPuppet() and not c:IsRazing() and not Game.ChmProbeCapturePending(c) then
            add(c, "train", GameInfo.Units)
            add(c, "construct", GameInfo.Buildings)
            add(c, "create", GameInfo.Projects)
            add(c, "maintain", GameInfo.Processes)
        end
    end
    return "[" .. table.concat(choices, ",") .. "]"
end

local productionOrders = {train=OrderTypes.ORDER_TRAIN, construct=OrderTypes.ORDER_CONSTRUCT,
    create=OrderTypes.ORDER_CREATE, maintain=OrderTypes.ORDER_MAINTAIN}
local productionModes = {[""]=0, [" replace"]=1, [" append"]=2, [" front"]=3,
    [" repeat"]=4, [" replacerepeat"]=5, [" appendrepeat"]=6, [" frontrepeat"]=7}
local function produce(text, apply)
    local seat, id, kind, item, suffix = text:match("produce ([0-7]) (%d+) (%a+) (%d+)(.*)$")
    local mode = productionModes[suffix]
    local order = productionOrders[kind]
    return mode ~= nil and order and Game.ChmProbeProductionOrder(tonumber(seat), tonumber(id), order,
        tonumber(item), mode, apply)
end

local function foundCity(text, apply)
    local seat, id, x, y = text:match("found ([0-7]) (%d+) (%d+) (%d+)$")
    seat, id = tonumber(seat), tonumber(id)
    local p = Players[seat]
    local settler = p:GetUnitByID(id)
    if not p:IsHuman() or not p:IsTurnActive() or not settler or settler:GetID() ~= id or
        settler:GetOwner() ~= seat or settler:GetX() ~= tonumber(x) or settler:GetY() ~= tonumber(y) or
        -- Like Civ V, take a settler that sleeps or waits. The player's own game asks the same.
        -- Without movement left it founds the city on its next turn (TurnGate's queuedMove).
        settler:IsAutomated() or settler:IsBusy() or
        not settler:CanFound(settler:GetPlot()) then return false end
    if apply then
        local count = p:GetNumCities() + (settler:CanMove() and 1 or 0)
        ProbeMission(id, GameInfoTypes.MISSION_FOUND, -1, -1, seat)
        assert(p:GetNumCities() == count)
    end
    return true
end

-- The SDK also validates changing the current research topic.
local function research(text, apply)
    local seat, item, mode = text:match("research ([0-7]) (%d+) ?(%w*)$")
    if not seat or (mode ~= "" and mode ~= "append" and not tonumber(mode)) then return false end
    return Game.ChmProbeResearchOrder(tonumber(seat), tonumber(item), apply, tonumber(mode) or 0, mode == "append")
end

local function prepare(seat, manual)
    local p = Players[seat]
    assert(p:IsTurnActive() and p:IsSimultaneousTurns())
    if not p:GetCapitalCity() then
        for unit in p:Units() do
            if unit:GetUnitType() == GameInfoTypes.UNIT_SETTLER then
                ProbeMission(unit:GetID(), GameInfoTypes.MISSION_FOUND, -1, -1, seat)
                break
            end
        end
    end
    local c = assert(p:GetCapitalCity(), "Missing capital for seat " .. seat)
    if not manual and c:GetOrderQueueLength() == 0 then
        -- Keep the opening warrior orders through the scripted production faults.
        -- Then develop the capital without competing for world wonders.
        local building
        if Game.GetGameTurn() >= 25 then
            for row in GameInfo.Buildings() do
                local class = GameInfo.BuildingClasses[row.BuildingClass]
                if class.MaxGlobalInstances == -1 and class.MaxTeamInstances == -1
                    and (not building or row.ID < building) and c:CanConstruct(row.ID) then
                    building = row.ID
                end
            end
        end
        if building then
            c:PushOrder(OrderTypes.ORDER_CONSTRUCT, building, -1, 0, false, true)
            assert(c:GetProductionBuilding() == building)
        else
            local warrior = GameInfoTypes.UNIT_WARRIOR
            assert(c:CanTrain(warrior))
            ProbeTrain(c:GetID(), warrior, seat)
            assert(c:GetProductionUnit() == warrior)
        end
    end
    if p:CanCreatePantheon(true) then
        local belief = assert(Game.GetAvailablePantheonBeliefs()[1])
        Game.FoundPantheon(seat, belief)
        assert(p:GetBeliefInPantheon() == belief)
    end
    if p:GetCurrentResearch() < 0 then
        local nextTech
        for t in GameInfo.Technologies() do
            if p:CanResearch(t.ID) and (not nextTech or t.ID < nextTech) then nextTech = t.ID end
        end
        p:PushResearch(assert(nextTech), true)
    end
    for unit in p:Units() do
        finishUnit(unit, seat)
    end
end

local function choices()
    local moves = {}
    for unit in Players[Game.GetActivePlayer()]:Units() do
        if unit:GetUnitType() == GameInfoTypes.UNIT_WARRIOR and unit:IsReadyToMove() and not unit:IsEmbarked() then
            local x, y = unit:GetX(), unit:GetY()
            for direction = 0, 5 do
                local p = Map.PlotDirection(x, y, direction)
                if p and not p:IsWater() and not p:IsCity() and not p:IsUnit() and not p:HasBarbarianCamp()
                    and not p:IsGoody(-1) and unit:CanMoveThrough(p) then
                    moves[#moves+1] = string.format('{"unit":%d,"x":%d,"y":%d,"toX":%d,"toY":%d}',
                        unit:GetID(), x, y, p:GetX(), p:GetY())
                end
            end
        end
    end
    return "[" .. table.concat(moves, ",") .. "]"
end

-- The journal writes a name in hexadecimal, or "-" for an empty one.
local function typedName(hex)
    return (hex:gsub("-", ""):gsub("%x%x", function(byte) return string.char(tonumber(byte, 16)) end))
end

local function numbers(text)
    local fields = {}
    for n in text:gmatch("%-?%d+") do fields[#fields+1] = tonumber(n) end
    return fields
end

local function judge(fields)
    assert(#fields == 1 or #fields == 9 or #fields == 17)
    local sequence, accepted, targets, before = fields[1], {}, {}, ProbeSeed()
    -- Both receipts are checked before either step executes. A melee
    -- attacker takes retaliation damage before the second order is judged.
    local first
    if #fields == 17 and fields[5] == -22 and fields[3] >= 0 and fields[3] < Game.ChmProbeSeats() then
        local actor = Players[fields[3]]:GetUnitByID(fields[4])
        if actor then first = {id=actor:GetID(), x=actor:GetX(), y=actor:GetY(), hp=actor:GetCurrHitPoints()} end
    end
    if #fields > 1 then Game.ChmProbeBegin(sequence, false, true, true) end
    for i = 2, #fields, 8 do
        local applied, fromX, fromY, budget, victim, hp, shooter, repeats =
            Game.ChmProbeAdjudicate(sequence, unpack(fields, i, i+7))
        -- The coordinator then goes back to the journal and refuses this order.
        assert(repeats ~= false, "The players' games would refuse this result")
        if applied then
            local owner, id, mission, x, y = unpack(fields, i+1, i+5)
            if #accepted == 1 and first and victim == first.id and x == first.x and y == first.y then
                hp = first.hp
            end
            targets[#targets+1] = {victim, hp, shooter}
            local endX, endY, left = fromX, fromY, 0
            if mission == -32 then
                assert(Players[owner]:GetCityByID(id):HasPerformedRangedStrikeThisTurn())
            else
                local unit = Players[owner]:GetUnitByID(id)
                -- A move into the fog can also end in a fight.
                if not unit or unit:IsDead() or (mission == -22 and unit:IsDelayedDeath()) then
                    endX, endY = -1, -1
                else
                    endX, endY, left = unit:GetX(), unit:GetY(), unit:GetMoves()
                end
            end
            accepted[#accepted+1] = "[" .. table.concat({owner, id, mission, x, y,
                endX, endY, left, fromX, fromY, budget}, ",") .. "]"
        end
    end
    -- In a pair the second shooter may already have taken damage. Only
    -- report its pre-hit HP as the first shot's target.
    for i, target in ipairs(targets) do
        if #accepted == 2 then target[3] = 0 end
        targets[i] = "[" .. table.concat(target, ",") .. "]"
    end
    return string.format('{"before":%.0f,"accepted":[%s],"targets":[%s]}', before, table.concat(accepted, ","), table.concat(targets, ","))
end

local function replaySteps(fields)
    assert(#fields == 0 or #fields == 11 or (#fields == 22 and fields[1] ~= fields[12] and
        (fields[4] ~= fields[15] or fields[5] ~= fields[16])))
    Game.ChmProbeReplaySteps(Game.GetGameTurn(), unpack(fields))
    for i = 1, #fields, 11 do
        local owner, id, mission, _, _, x, y, remaining = unpack(fields, i, i+7)
        local unit = Players[owner]:GetUnitByID(id)
        if mission == -32 then
            local city = Players[owner]:GetCityByID(id)
            assert(city and city:GetX() == x and city:GetY() == y and city:HasPerformedRangedStrikeThisTurn())
        elseif x == -1 and y == -1 and remaining == 0 then
            assert(not unit or unit:IsDead() or unit:IsDelayedDeath())
        else
            assert(unit and unit:GetX() == x and unit:GetY() == y and unit:GetMoves() == remaining)
        end
    end
end

local routeSeat, resumed = nil, {}

local function needsOrders(owner, force)
    for c in Players[owner]:Cities() do
        if Game.ChmProbeCapturePending(c) or
            (Game.ChmProbeProductionPending(c) and not c:IsPuppet() and not c:IsRazing()) then return true end
    end
    local last = resumed[owner]
    for unit in Players[owner]:Units() do
        if unit:IsPromotionReady() and not unit:IsDelayedDeath() and
            not Game.IsOption("GAMEOPTION_PROMOTION_SAVING") then return true end
        if Game.ChmProbeAutoOrder(owner, unit:GetID()) then return true end
        -- AutoMission can leave the unit moving for a frame before the SDK
        -- reports its ordinary unit-orders blocker. Sleep, fortify and
        -- other waiting orders can leave unused moves on a settled unit.
        if not force and last and last.turn == Game.GetGameTurn() and last.id == unit:GetID() and
            not unit:IsDead() and unit:CanMove() and not unit:IsWaiting() and not unit:IsAutomated() then return true end
    end
    return false
end

local function routeAction(action, fields, apply)
    local first = action == "resume" and 2 or 1
    local owner, id = unpack(fields, first, first+1)
    if not owner or owner >= Game.ChmProbeSeats() or not id then return false end
    local player = Players[owner]
    local unit = player:GetUnitByID(id)
    if not player:IsHuman() or not player:IsTurnActive() or ProbeReady(owner) or
        not unit or unit:GetID() ~= id or unit:GetOwner() ~= owner or unit:IsDead() or unit:IsBusy() then return false end

    if action == "resume" then
        -- A newly occupied goal is legal here. AutoMission decides whether
        -- to continue the route or wake the unit for a new order.
        local order = {Game.ChmProbeAutoOrder(owner, id)}
        if #fields ~= 7 or fields[6] > Game.GetGameTurn() or fields[7] ~= 0 or
            table.concat(fields, " ") ~= table.concat(order, " ") then return false end
        if apply then
            ProbeAutoMission(owner, id)
            resumed[owner] = {turn=Game.GetGameTurn(), id=id}
        end
    elseif action == "skip" then
        if #fields == 4 and (unit:GetX() ~= fields[3] or unit:GetY() ~= fields[4]) then return false end
        if (#fields ~= 2 and #fields ~= 4) or not unit:CanMove() or not unit:CanHold(unit:GetPlot()) or
            -- A route or work under way can be cancelled, so it can be skipped too.
            not (unit:IsReadyToMove() or unit:CanDoCommand(CommandTypes.COMMAND_CANCEL, -1, -1)) then return false end
        if apply then
            if routeSeat == owner then
                local sent = ProbeNativeSends()
                assert(ProbeSelect(id))
                for index, info in pairs(GameInfoActions) do
                    if info.MissionType == GameInfoTypes.MISSION_SKIP then
                        Game.HandleAction(index)
                        break
                    end
                end
                assert(ProbeNativeSends() == sent + 1)
            else
                ProbeMission(id, GameInfoTypes.MISSION_SKIP, -1, -1, owner)
            end
            if resumed[owner] and resumed[owner].id == id then resumed[owner] = nil end
        end
    else
        return false
    end
    return true
end

local function repairHealth(turn, owner, id, x, y, observed, expected, opponent, apply)
    if not Players[owner] then return false end
    local unit = Players[owner]:GetUnitByID(id)
    if not unit or unit:GetID() ~= id then return false end
    local max = unit:GetMaxHitPoints()
    return apply(turn, owner, id, unit:GetUnitType(), x, y, max - observed, max - expected, opponent) or false
end

local function archerHealth(text, state)
    local seat = Game.GetActivePlayer()
    local player = Players[seat]
    local archer = GameInfoTypes.UNIT_ARCHER
    local opponent = text:match("^duel opponent ") ~= nil
    if text == "duel opponent fault" then
        local u = visibleOpponentArcher(seat)
        if not u or u:GetExperience() <= 0 or u:GetCurrHitPoints() ~= 1 then return "false" end
        u:SetDamage(u:GetDamage() - 1, -1)
        return tostring(u:GetCurrHitPoints() == 2)
    end
    if text == "duel archer fault" then
        for unit in player:Units() do
            if unit:GetUnitType() == archer and unit:GetCurrHitPoints() == 1 and unit:GetExperience() > 0 then
                assert(Game.ChmProbeArcherDamage(Game.GetGameTurn(), seat, unit:GetID(), archer,
                    unit:GetX(), unit:GetY(), unit:GetDamage(), unit:GetDamage() - 1))
                return state(player)
            end
        end
        error("No winning archer")
    end
    local turn, owner, id, x, y, observed, expected = unpack(numbers(text))
    if not text:match("^duel %a+ repair ") then return "false" end
    return tostring(repairHealth(turn, owner, id, x, y, observed, expected, opponent, Game.ChmProbeArcherDamage))
end

-- One value per seat, in seat order.
local function eachSeat(value)
    local rows = {}
    for seat = 0, Game.ChmProbeSeats()-1 do rows[seat+1] = tostring(value(Players[seat], seat)) end
    return "[" .. table.concat(rows, ",") .. "]"
end

local encounter
function DuelRequest(text, state)
    if text == "duel view alive" then return eachSeat(function(p) return p:IsAlive() end) end
    if text == "duel view units busy" then
        for seat = 0, Game.ChmProbeSeats()-1 do
            if Players[seat]:HasBusyUnit() then return "true" end
        end
        return tostring(Game.ChmProbeAutomating())
    end
    if text == "duel view limit" then
        local time = GameInfoTypes.VICTORY_TIME
        return string.format('{"turns":%d,"elapsed":%d,"minimum":%d,"time":%d,"scores":%s}',
            Game.GetMaxTurns(), Game.GetElapsedGameTurns(), GameDefines.MIN_GAME_TURNS_ELAPSED_TO_TEST_VICTORY + 1,
            Game.IsVictoryValid(time) and time or -1,
            eachSeat(function(p) return Game.GetTeamScore(p:GetTeam()) end))
    end
    if text == "duel view clock" then
        -- The game's automatic length: the speed's base time, plus time for
        -- the most cities and the most units any one player has.
        local timers = {GAMESPEED_EPIC="TURNTIMER_SNAIL", GAMESPEED_STANDARD="TURNTIMER_MEDIUM", GAMESPEED_QUICK="TURNTIMER_FAST"}
        local timer = GameInfo.TurnTimers[timers[GameInfo.GameSpeeds[Game.GetGameSpeedType()].Type]]
        if not timer then return "0" end
        local cities, units = 0, 0
        for i = 0, GameDefines.MAX_CIV_PLAYERS - 1 do
            local p = Players[i]
            if p and p:IsAlive() then
                cities, units = math.max(cities, p:GetNumCities()), math.max(units, p:GetNumUnits())
            end
        end
        return tostring(timer.BaseTime + timer.CityResource * cities + timer.UnitResource * units)
    end
    if text == "duel view homes" then
        -- Each seat, whether it has founded a city, and the column it started from.
        local rows = {}
        for seat = 0, Game.ChmProbeSeats()-1 do
            local p = Players[seat]
            local home, founded = p:GetStartingPlot(), false
            for i = 0, GameDefines.MAX_MAJOR_CIVS - 1 do
                for c in Players[i]:Cities() do
                    if c:IsOriginalCapital() and c:GetOriginalOwner() == seat then home, founded = c:Plot(), true end
                end
            end
            rows[#rows+1] = string.format("[%d,%s,%d]", seat, tostring(founded), home and home:GetX() or 0)
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end
    local away = text:match("^duel view routes ([0-7])$")
    if away then
        local rows, owner = {}, tonumber(away)
        for unit in Players[owner]:Units() do
            local order = {Game.ChmProbeAutoOrder(owner, unit:GetID())}
            if #order == 7 and order[7] == 0 then
                rows[#rows+1] = "[" .. table.concat(order, ",") .. "]"
            end
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end
    if text == "duel view setup" then
        -- Every human may already be active while the city-states and
        -- barbarians are still spending their first turn's random draws.
        for i = Game.ChmProbeSeats(), GameDefines.MAX_CIV_PLAYERS do
            local p = Players[i]
            if p and p:IsAlive() and p:IsTurnActive() then return "false" end
        end
        local rows = {}
        for seat = 0, Game.ChmProbeSeats()-1 do
            local p = Players[seat]
            rows[#rows+1] = string.format('{"civ":"%s","human":%s,"active":%s,"simultaneous":%s,"difficulty":"%s","pottery":%d,"writing":%d}',
                GameInfo.Civilizations[p:GetCivilizationType()].Type, tostring(p:IsHuman()), tostring(p:IsTurnActive()), tostring(p:IsSimultaneousTurns()),
                GameInfo.HandicapInfos[p:GetHandicapType()].Type, p:GetResearchCost(GameInfoTypes.TECH_POTTERY),
                p:GetResearchCost(GameInfoTypes.TECH_WRITING))
        end
        return "[" .. table.concat(rows, ",") .. "]"
    end
    if text:match("^duel view [0-7]$") then
        assert(tonumber(text:sub(-1)) == Game.GetActivePlayer())
        return view(state)
    end
    if text:match("^duel view action %d+ %d+$") then
        local id, mission = unpack(numbers(text))
        assert(mission == GameInfoTypes.MISSION_FOUND or mission == GameInfoTypes.MISSION_SKIP)
        assert(ProbeSelect(id))
        for index, info in pairs(GameInfoActions) do
            if info.MissionType == mission then
                Game.HandleAction(index)
                local held = {Game.ChmProbeOrder(Game.GetActivePlayer())}
                return string.format('{"sent":%d,"order":[%s]}', ProbeNativeSends(), table.concat(held, ","))
            end
        end
        error("Missing unit action")
    end
    if text == "duel view production" then return productionChoices() end
    if text == "duel view research" then
        local p = Players[Game.GetActivePlayer()]
        -- Only list choices here when this seat actually needs a prompt.
        local free = p:GetNumFreeTechs()
        if free == 0 and p:GetCurrentResearch() >= 0 then return "[]" end
        local choices = {}
        for row in GameInfo.Technologies() do
            if p:CanResearch(row.ID) and Game.ChmProbeResearchOrder(p:GetID(), row.ID, false, free) then
                choices[#choices+1] = row.ID
            end
        end
        return "[" .. table.concat(choices, ",") .. "]"
    end
    if text:match("^duel view research ") then return tostring(research(text, false)) end
    if text:match("^duel view delegated [0-7]$") then return tostring(Game.ChmProbeDelegated(tonumber(text:sub(-1)))) end
    if text == "duel view regents" then return eachSeat(function(p) return Game.ChmProbeRegent(p:GetID()) end) end
    local ending, force = text:match("^duel view can end ([0-7]) ?(%a*)$")
    if ending then
        local owner = tonumber(ending)
        local p = Players[owner]
        force = force == "force"
        if Game.ChmProbeDelegated(owner) then return "true" end
        for rival = 0, Game.ChmProbeSeats()-1 do
            if rival ~= owner and p:GetNumTechsToSteal(rival) > 0 then return "false" end
        end
        local league = Game.GetActiveLeague()
        if league and (league:CanPropose(owner) or (league:IsInSession() and league:CanVote(owner))) then
            return "false"
        end
        -- Shift+Enter leaves idle units where they are, except one that has to move out of a shared tile.
        local idle = p:GetFirstReadyUnit()
        if idle and not (force and idle:CanHold(idle:GetPlot())) then return "false" end
        return tostring(p:IsHuman() and p:IsTurnActive() and not p:GetNextDigCompletePlot() and not p:HasBusyUnit()
            and not Game.ChmProbePendingUnitChoice(owner)
            -- Civ V asks for a topic only while the player makes science.
            and p:GetNumFreeTechs() == 0 and (p:GetCurrentResearch() >= 0 or p:IsNoResearchAvailable()
                                              or p:GetScienceTimes100() <= 0)
            and p:GetNumFreeGreatPeople() == 0 and p:GetNumMayaBoosts() == 0
            and not needsOrders(owner, force) and not Game.ChmProbePendingIdeology(owner)
            and not Game.ChmProbePolicyPending(owner)
            and not Game.ChmProbePantheonPending(owner) and not Game.ChmProbePendingReligion(owner))
    end
    if text:match("^duel view produce ") then return tostring(produce(text, false)) end
    if text:match("^duel view found ") then return tostring(foundCity(text, false)) end
    if text:match("^duel view needs orders [0-7]$") then
        return tostring(needsOrders(tonumber(text:sub(-1))))
    end
    if text == "duel view corrections" then
        local items = {}
        for index = 1, 2 do
            local _, observed, expected, after, owner, before, budget = Game.ChmProbeCorrection(index)
            if not owner then break end
            local start = before and string.format(',"before":%d,"budget":%d', before, budget) or ""
            items[index] = string.format('{"owner":%d,"observed":%d,"expected":%d,"after":%d%s}',
                owner, observed, expected, after, start)
        end
        return "[" .. table.concat(items, ",") .. "]"
    end
    local kind, owner, id = text:match("^duel view archive (%a+) ([0-7]) (%d+)$")
    if kind then
        assert(kind == "unit" or kind == "city")
        local count, bytes = Game.ChmProbeCompareSync(kind == "unit", tonumber(owner), tonumber(id))
        return string.format('{"mismatches":%d,"bytes":%d}', count, bytes)
    end
    if text:match("^duel archer ") or text:match("^duel opponent ") then
        return archerHealth(text, state)
    end
    local telemetry = ""
    if text:match("^duel pillage ") or text:match("^duel capture ") or text:match("^duel goody ") then
        -- Every game rolls the loot, the buildings that survive and the reward from this same draw.
        telemetry = string.format(',"before":%.0f', ProbeSeed())
    end
    if text:match("^duel encounter ") then
        local kind = text:match("^duel encounter (%a+)$")
        assert(Game.GetGameTurn() == 0 and not encounter and (kind == "ruin" or kind == "ranged" or kind == "exchange"))
        encounter = kind
        ContestRequest = kind == "ruin" and RuinRequest or RangedRequest
        if kind == "exchange" then DamageRequest("damage setup")
        else ContestRequest("contest setup") end
    elseif text:match("^duel race ") then
        -- Replay the committed order on a fresh authority. The window center
        -- schedules client delivery only. An unclaimed window has no mission.
        local kind, payload = text:match("^duel race (%a+) %d+(.*)$")
        assert(kind and kind == encounter and Game.GetGameTurn() == 0)
        if payload ~= "" then
            local fields = numbers(payload)
            assert(#fields == 5)
            local owner, id, mission, x, y = unpack(fields)
            assert(mission == (kind == "ruin" and GameInfoTypes.MISSION_MOVE_TO or GameInfoTypes.MISSION_RANGE_ATTACK))
            ProbeMission(id, mission, x, y, owner)
        end
    elseif text == "duel choices" then
        return choices()
    elseif text == "duel route enable" then
        Game.ChmProbeEnableAutoMoves()
        routeSeat = Game.GetActivePlayer()
        return "true"
    elseif text == "duel auto" then
        return "[" .. table.concat({Game.ChmProbeAutoOrder()}, ",") .. "]"
    elseif text:match("^duel valid ") then
        return tostring(routeAction(text:match("^duel valid (%a+) "), numbers(text), false))
    elseif text:match("^duel select ") or text:match("^duel shoot ") or
        text:match("^duel click ") or text:match("^duel fire ") or text:match("^duel push ") then
        local fields = numbers(text)
        if text:match("^duel select ") or text:match("^duel shoot ") then
            Game.ChmProbeBegin(table.remove(fields, 1), false, true, true)
        end
        local id, x, y = unpack(fields)
        assert(ProbeSelect(id))
        if text:match("^duel shoot ") or text:match("^duel fire ") or text:match("^duel push ") then
            local mission = text:match("^duel push ") and GameInfoTypes.MISSION_MOVE_TO or GameInfoTypes.MISSION_RANGE_ATTACK
            Game.SelectionListGameNetMessage(GameMessageTypes.GAMEMESSAGE_PUSH_MISSION, mission, x, y, 0, false, false)
        else
            Game.SelectionListMove(assert(Map.GetPlot(x, y)), false, false)
        end
        local order = {Game.ChmProbeOrder(Game.GetActivePlayer())}
        return string.format('{"sent":%d,"order":[%s]}', ProbeNativeSends(), table.concat(order, ","))
    elseif text:match("^duel resume ") or text:match("^duel skip ") then
        assert(routeAction(text:match("^duel (%a+) "), numbers(text), true), text)
    elseif text == "duel movement" then
        telemetry = string.format(',"resolved":%d,"sent":%d', Game.ChmProbeResolved(), ProbeNativeSends())
    elseif text:match("^duel judge ") then
        return judge(numbers(text))
    elseif text:match("^duel steps ") then
        -- The recorded midpoint schedules the live observer's update.
        replaySteps(numbers(assert(text:match("^duel steps %d+(.*)$"))))
    elseif text == "duel prepare" or text == "duel prepare manual" then
        for seat = 0, Game.ChmProbeSeats()-1 do prepare(seat, text == "duel prepare manual") end
    elseif text:match("^duel found ") then
        assert(foundCity(text, true), text)
    elseif text:match("^duel capture ") then
        local seat, id, kind = text:match("^duel capture ([0-7]) (%d+) (%a+)$")
        local action = ({annex=0, puppet=1, raze=2, liberate=3})[kind]
        if not action or not Game.ChmProbeCaptureOrder(tonumber(seat), tonumber(id), action) then return "false" end
    elseif text:match("^duel citizen ") then
        local seat, id, kind, item, fill = text:match("^duel citizen ([0-7]) (%d+) (%a+) (%-?%d+) ?(%a*)$")
        local action = ({focus=0, avoid=1, work=2, unwork=3, reset=4, manual=5, assign=6, remove=7, sell=8, take=9, takefill=10})[kind]
        if not action or (fill ~= "" and fill ~= "fill") or
            not Game.ChmProbeCitizenOrder(tonumber(seat), tonumber(id), action, tonumber(item), fill == "fill") then
            return "false"
        end
    elseif text:match("^duel purchase [0-7] %d+ [01] %d+ %d+$") or
           text:match("^duel purchase [0-7] %d+ [01] %d+ %d+ faith$") then
        local seat, city, kind, item, cost = unpack(numbers(text))
        if not Game.ChmProbePurchaseOrder(seat, city, kind, item, cost, text:match(" faith$") ~= nil) then
            return "false"
        end
    elseif text:match("^duel plot [0-7] %d+ %d+ %d+ %d+ %d+$") or text:match("^duel plot [0-7] %d+ %d+ %d+ %d+ %d+ fill$") then
        local seat, city, x, y, cost, stamp = unpack(numbers(text))
        if not Game.ChmProbePlotOrder(seat, city, x, y, cost, stamp, text:match(" fill$") ~= nil) then return "false" end
    elseif text:match("^duel queue [0-7] %d+ %d+$") or text:match("^duel queue [0-7] %d+ %d+ %d+$") then
        if not Game.ChmProbeQueueOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel produce ") then
        assert(produce(text, true), text)
    elseif text:match("^duel research ") then
        assert(research(text, true), text)
    elseif text:match("^duel use [0-7] %d+ %-?%d+ %-?%d+ %d+$") then
        if not Game.ChmProbeUseOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel spread [0-7] %d+ %d+ %d+ %d+$") or text:match("^duel purge [0-7] %d+ %d+ %d+ %d+$") then
        local seat, unit, origin, target = unpack(numbers(text))
        local remove = text:match("^duel purge ") and 1 or 0
        if not Game.ChmProbeFaithMissionOrder(seat, unit, remove, origin, target) then return "false" end
    elseif text:match("^duel spy [0-7] %d+ %-?%d+ %-?%d+ [01]$") then
        local owner, spy, target, city, diplomat = unpack(numbers(text))
        if not Game.ChmProbeEspionageOrder(owner, -56, spy, target, city, diplomat) then return "false" end
    elseif text:match("^duel steal [0-7] %d+ [0-7] %d+$") then
        local owner, tech, target, count = unpack(numbers(text))
        if not Game.ChmProbeEspionageOrder(owner, -57, tech, target, count) then return "false" end
    elseif text:match("^duel proposal [0-7] %d+ [01] %d+ %-?%d+ %d+$") then
        local owner, league, repeal, item, choice = unpack(numbers(text))
        if not Game.ChmProbeLeagueOrder(owner, -51, league, repeal, item, choice) then return "false" end
    elseif text:match("^duel ballot [0-7] [01] %-?%d+ %-?%d+ %-?%d+ %-?%d+$") then
        local owner, abstain, first, a, second, b = unpack(numbers(text))
        if not Game.ChmProbeLeagueOrder(owner, -52-abstain, first, a, second, b) then return "false" end
    elseif text:match("^duel prophet [0-7] %d+ %d+$") or text:match("^duel prophet [0-7] %d+ %d+ enhance$") then
        local owner, unit, tile = unpack(numbers(text))
        if not Game.ChmProbeReligionOrder(owner, 0, unit, tile, 0, text:match(" enhance$") ~= nil) then return "false" end
    elseif text:match("^duel religion [0-7] %d+ %d+ %d+ %d+ %d+$") or
           text:match("^duel religion [0-7] %d+ %d+ %d+ %d+ %d+ %x+$") or
           text:match("^duel enhance [0-7] %d+ %d+ %d+ %d+ %d+$") then
        local owner, religion, tile, first, last = unpack(numbers(text))
        local enhance = text:match("^duel enhance ") ~= nil
        local name = typedName(text:match("^duel religion %d %d+ %d+ %d+ %d+ %d+ (%x+)$") or "")
        if religion <= 0 or not Game.ChmProbeReligionOrder(owner, religion, tile, first, last, enhance, name) then return "false" end
    elseif text:match("^duel pantheon [0-7] %d+ %d+$") or text:match("^duel reformation [0-7] %d+ %d+$") then
        local owner, item = unpack(numbers(text))
        if not Game.ChmProbePantheonOrder(owner, item, text:match("^duel reformation ") ~= nil) then return "false" end
    elseif text:match("^duel deal ") then
        local kind = text:match("^duel deal [0-7] (%a+) [0-7] [%d ]+$")
        local action = ({offer = 0, accept = 1, decline = 2, withdraw = 3, counter = 4})[kind]
        local fields = numbers(text)
        if not action or not Game.ChmProbeDealOrder(fields[1], action, unpack(fields, 2)) then return "false" end
    elseif text:match("^duel regent [0-7] [0-4] %d+$") then
        if not Game.ChmProbeRegentOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel denounce [0-7] [0-7]$") then
        if not Game.ChmProbeDenounceOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel unitpresent [0-7] %d+ %d+ %d+ %d+$") then
        if not Game.ChmProbeUnitPresentOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel goody [0-7] %d+ %d+ %d+$") then
        if not Game.ChmProbeGoodyOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel returncivilian [0-7] %d+ %d+ [01]$") then
        if not Game.ChmProbeReturnCivilianOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel autofaith [0-7] %d+ %d+ %d+ %d+$") then
        if not Game.ChmProbeAutoFaithOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel pledge [0-7] %d+ [01]$") then
        if not Game.ChmProbePledgeOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel unitgift [0-7] %d+ %d+ %d+ %d+$") then
        if not Game.ChmProbeUnitGiftOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel tribute [0-7] %d+ [01] %d+$") then
        if not Game.ChmProbeTributeOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel gift [0-7] %d+ %d+ %d+$") then
        if not Game.ChmProbeGiftOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel buyout [0-7] %d+ %d+$") then
        if not Game.ChmProbeBuyoutOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel tilegift [0-7] %d+ %d+ %d+ %d+$") then
        if not Game.ChmProbeTileGiftOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel war [0-7] %d+$") then
        if not Game.ChmProbeWarOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel minorpeace [0-7] %d+$") then
        if not Game.ChmProbeMinorPeaceOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel greatperson [0-7] %d+ %d+$") or text:match("^duel greatperson [0-7] %d+ %d+ maya$") then
        local seat, item, remaining = unpack(numbers(text))
        if not Game.ChmProbeGreatPersonOrder(seat, item, remaining, text:match(" maya$") ~= nil) then return "false" end
    elseif text:match("^duel ideology [0-7] %d+ %d+$") then
        local owner, item = unpack(numbers(text))
        if not Game.ChmProbePolicyOrder(owner, 2, item) then return "false" end
    elseif text:match("^duel policy [0-7] switch %d+ %d+ %d+$") then
        local owner, target, previous, tenets = unpack(numbers(text))
        if not Game.ChmProbePolicyOrder(owner, 3, target, previous, tenets) then return "false" end
    elseif text:match("^duel policy ") then
        local seat, kind, item = text:match("^duel policy ([0-7]) (%a+) (%d+)$")
        assert(kind == "branch" or kind == "policy", text)
        if not Game.ChmProbePolicyOrder(tonumber(seat), kind == "policy" and 1 or 0, tonumber(item)) then return "false" end
    elseif text:match("^duel archaeology [0-7] %d+ %d+ %d+$") then
        if not Game.ChmProbeArchaeologyOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel build [0-7] %d+ %d+ %d+ %d+$") or text:match("^duel pillage [0-7] %d+ %d+ %d+ %d+$") then
        local owner, id, item, x, y = unpack(numbers(text))
        if not Game.ChmProbeBuildOrder(owner, id, item, x, y, text:match("^duel pillage ") ~= nil) then return "false" end
    elseif text:match("^duel stance [0-7] %d+ %d+ %d+ %d+$") then
        if not Game.ChmProbeStanceOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel spaceship [0-7] %d+ %d+ %d+ %d+ %d+$") then
        if not Game.ChmProbeSpaceshipOrder(unpack(numbers(text), 1, 5)) then return "false" end
    elseif text:match("^duel expend [0-7] %d+ %d+ %d+ %-?%d+$") then
        if not Game.ChmProbeExpendOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel workmove [0-7] %d+ %d+ %-?%d+ %-?%d+$") then
        if not Game.ChmProbeWorkMoveOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel workoffer [0-7] %d+ %-?%d+ %-?%d+$") then
        if not Game.ChmProbeWorkOfferOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel workswap [0-7] %d+ [0-7] %d+$") then
        if not Game.ChmProbeWorkSwapOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel rebase [0-7] %d+ %d+ %d+ %d+$") then
        if not Game.ChmProbeRebaseOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel traderoute [0-7] %d+ %d+ %d+ %-?%d+$") then
        if not Game.ChmProbeRouteOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel disband [0-7] %d+ %d+ %d+ %d+$") then
        if not Game.ChmProbeDisbandOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel cancelunit [0-7] %d+ %d+ %d+ %d+$") then
        if not Game.ChmProbeCancelUnitOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel unitmission [0-7] %d+ %d+ %d+ %-?%d+$") then
        -- Both clients start a strike, a sweep or a ruin from this same draw.
        telemetry = string.format(',"before":%.0f', ProbeSeed())
        if not Game.ChmProbeUnitMissionOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel coup [0-7] %d+ %d+ %d+$") then
        telemetry = string.format(',"before":%.0f', ProbeSeed())
        if not Game.ChmProbeCoupOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel automate [0-7] %d+ %d+ %d+ %d+$") then
        if not Game.ChmProbeAutomateOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel queuemove [0-7] %d+ %d+ %-?%d+ %d+$") then
        if not Game.ChmProbeQueueMoveOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel routeto [0-7] %d+ %d+ %d+$") then
        if not Game.ChmProbeRouteToOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel minorunits [0-7] %d+ [01]$") then
        if not Game.ChmProbeMinorUnitsOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel rename [0-7] %a+ %d+ [%x-]+$") then
        local owner, kind, id, name = text:match("^duel rename (%d) (%a+) (%d+) ([%x-]+)$")
        kind = ({city = 0, unit = 1, congress = 2})[kind]
        if not kind or not Game.ChmProbeRenameOrder(tonumber(owner), kind, tonumber(id), typedName(name)) then return "false" end
    elseif text:match("^duel citytask [0-7] %d+ %d+ %d+$") then
        if not Game.ChmProbeCityTaskOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel queueroute [0-7] %d+ %d+ %d+ %d+$") then
        if not Game.ChmProbeQueueRouteOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel sametype [0-7] %d+ %d+ %d+$") then
        if not Game.ChmProbeSameTypeOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel upgrade [0-7] %d+ %d+ %d+ %d+$") then
        if not Game.ChmProbeUpgradeOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel promote [0-7] %d+ %d+$") then
        if not Game.ChmProbePromotionOrder(unpack(numbers(text))) then return "false" end
    elseif text:match("^duel wake [0-7] %d+ %d+ %d+$") then
        local seat, id, x, y = unpack(numbers(text))
        if not Game.ChmProbeStanceOrder(seat, id, -15, x, y) then return "false" end
    elseif text == "duel advance" then
        -- The survivors had already ended when the last open player died.
        for seat = 0, Game.ChmProbeSeats()-1 do
            assert(ProbeReady(seat) or not Players[seat]:IsAlive())
        end
        assert(ProbeTurnAllComplete())
    elseif text:match("^duel complete [0-7]$") then
        -- The host counts living players only. A closed slot needs no command.
        ProbeComplete(tonumber(text:sub(-1)))
    elseif text:match("^duel reopen [0-7]$") then
        assert(ProbeReopen(tonumber(text:sub(-1))), "This turn is not finished, or already closing")
    elseif text ~= "duel state" then
        local seat, action, round, slot, revision =
            text:match("^duel draft ([0-7]) (%a+) (%d+) (%d+) (%d+)$")
        assert(action == "pick" or action == "reroll", text)
        seat, round, slot, revision = tonumber(seat), tonumber(round), tonumber(slot), tonumber(revision)
        if seat == Game.GetActivePlayer() then
            local submit = action == "pick" and Game.ChmSubmitPick or Game.ChmSubmitReroll
            assert(submit(round, slot, revision), "Local draft rejected")
        else
            ProbeRemoteDraft(seat, action == "pick", round, slot, revision)
        end
    end
    -- Simultaneous turns activate every AI before processing them one at a time.
    -- Keep the real active bits and explicitly report an unfinished AI phase.
    local regency, ready = false, false
    for seat = 0, Game.ChmProbeSeats()-1 do
        regency = regency or (Players[seat]:IsAlive() and not Players[seat]:IsHuman())
        ready = ready or Game.ChmProbeDelegated(seat)
    end
    if regency then telemetry = telemetry .. ',"regencyReady":' .. tostring(ready) end
    if Game.ChmProbeAutomating() then telemetry = telemetry .. ',"automating":true' end
    return string.format('{"turn":%d,"active":%s%s}', Game.GetGameTurn(),
        eachSeat(function(p) return p:IsTurnActive() end), telemetry .. gameResult())
end
