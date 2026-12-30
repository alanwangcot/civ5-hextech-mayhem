-- Copyright (c) 2026 Alan Wang
-- SPDX-License-Identifier: GPL-3.0-only
-- Test only. Read everything this copy of the game knows, whoever plays on it. Zero and false are left out.
do
    -- Depends on who looks, on the interface or on the clock, or is not a plain read. GetInlandCorner draws a random
    -- number, GetFoundValue keeps what it works out at the first question.
    local LOCAL = {}
    for name in ([[IsActiveVisible IsVisibleToWatchingHuman GetActiveFogOfWarMode IsSelected IsRevealedGoody IsRevealedBarbarian
        GetSelectedUnit GetNextBuyablePlot GetBuyablePlotList GetNewCityName GetTotalTimePlayed GetMinutesPlayed GetTurnSlice
        GetName GetFacingDirection HasTurnTimerExpired IsConnected GetTimeString GetActivePlayer GetActiveTeam GetHotKeyNumber
        GetActiveCivilizationType IsCombatWarned GetAdvisorCounsel IsScoreDirty GetEndTurnBlockingType IsCityHexesVisible
        GetEndTurnBlockingNotificationIndex HasReceivedNetTurnComplete GetNickName IsEverRightClickMoved GetPausePlayer IsPaused
        IsEverAttackedTutorial GetPitbossTurnTime IsProcessingMessages GetAllowRClickMovementWhileScrolling GetTutorialLevel
        HasAdvisorMessageBeenSeen IsOption IsNone IsBusy GetScriptData GetInstance GetReplayInfo CalculateOptionsChecksum
        GetArtifactName GetBeliefsInReligion GetNotificationDismissed GetNotificationStr GetNotificationSummaryStr GetNotificationIndex
        GetNotificationTurn GetNumNotifications GetProjectArtType CalculateSyncChecksum GetTeamVotingForInDiplo GetLastMoveTurn
        GetMajorityReligionAfterSpread GetNumFollowersAfterSpread GetCommitVoteDetails
        GetInlandCorner GetFoundValue]]):gmatch("%S+") do LOCAL[name] = true end
    -- These need another unit, city or plot.
    for name in ([[IsAdjacentToArea GetBestDefender IsFriendlyCity IsEnemyCity IsVisibleEnemyDefender GetNumFriendlyUnitsOfType
        IsValidDomainForLocation IsValidDomainForAction IsRiverCrossingToPlot GetCityPlotIndex IsPlotBlockaded IsLargerCivThan
        GetAirStrikeDefenseDamage IsWorkingPlot IsForcedWorkingPlot IsBetterDefenderThan GetDeclareWarRangeStrike GetCombatDamage
        IsNukeVictim GetHurryProduction GetTradeGold GetTradeInfluence IsCanDefend GetMaxAttackStrength GetMaxDefenseStrength
        GetMaxRangedCombatStrength GetAirCombatDamage GetRangeCombatDamage GetBestInterceptor GetInterceptorCount
        GetBestSeaPillageInterceptor GetCaptureChance IsNearSapper GetNumEnemyUnitsAdjacent IsCapitalConnectedToCity GetBestRoute
        GetCityConnectionRouteGoldTimes100 GetFoundedReligionEnemyCityCombatMod GetFoundedReligionFriendlyCityCombatMod
        GetUnhappinessForecast GetUnhappinessFromCityForUI GetUnhappinessFromCityCount GetUnhappinessFromCitySpecialists
        GetPotentialTradeUnitNewHomeCity GetPotentialAdmiralNewPort GetPlotDanger GetPlayerVisiblePlot GetPlotHasOrder GetNextCity
        GetPrevCity GetOpinionTable GetDealMyValue GetDealTheyreValue GetCoupChanceOfSuccess GetTradeRouteRange
        GetPotentialInternationalTradeRouteDestinations GetCombatPrediction
        CountNumCitiesByArea CountNumUnitsByArea CountTotalPopulationByArea CountEnemyDangerByArea
        GetAdvancedStartBuildingCost GetAdvancedStartCityCost GetAdvancedStartImprovementCost GetAdvancedStartPopCost
        GetAdvancedStartRouteCost GetAdvancedStartUnitCost GetAdvancedStartVisibilityCost GetFeatureProduction
        GetImprovementUpgradeTime GetNumVisibleEnemyDefenders GetNumVisiblePotentialEnemyDefenders IsPotentialCityWorkForArea]]):gmatch("%S+") do LOCAL[name] = true end

    local out, first
    local function put(key, value)
        if value == nil or value == 0 or value == false or value == "" then return end
        if type(value) == "number" then value = string.format("%.10g", value)
        elseif type(value) == "string" then value = string.format("%q", value):gsub("\\\n", "\\n"):gsub("\\r", "\\r"):gsub("[%z\1-\31\128-\255]", "?")
        elseif type(value) == "boolean" then value = "1"
        else return end
        out[#out+1] = (first and "" or ",") .. '"' .. key .. '":' .. value
        first = false
    end
    local names = {}
    local function getters(kind, object)
        if not names[kind] then
            local list = {}
            for name in pairs(object and getmetatable(object).__index or _G[kind]) do
                if type(name) == "string" and not LOCAL[name] and not name:match("Tool[Tt]ip") and not name:match("TTString")
                    and not name:match("^GetInternationalTradeRoute")
                    and (name:match("^Get") or name:match("^Is") or name:match("^Has") or name:match("^Count") or name:match("^Calculate"))
                then list[#list+1] = name end
            end
            table.sort(list)
            names[kind] = list
        end
        return names[kind]
    end
    local function read(kind, object)
        for _, name in ipairs(getters(kind, object)) do
            if TraceState then TraceState(name) end
            local ok, value = pcall(object[name], object)
            if ok then put(name, value) end
        end
    end
    local function each(label, first, last, value)
        if TraceState then TraceState(label) end
        for i = first, last do
            local ok, v = pcall(value, i)
            if ok then put(label .. "." .. i, v) end
        end
    end
    local function rows(infos) -- The highest ID of a table of the database
        local n = -1
        for row in infos() do n = math.max(n, row.ID) end
        return n
    end
    local function section(key, fill)
        if TraceState then TraceState("section " .. key) end
        out[#out+1] = (out[#out] == "{" and "" or ",") .. '"' .. key .. '":{'
        first = true
        fill()
        out[#out+1] = "}"
    end

    local function dump()
        out = {"{"}
        local players, teams = GameDefines.MAX_CIV_PLAYERS, GameDefines.MAX_CIV_TEAMS or GameDefines.MAX_CIV_PLAYERS
        local techs, policies, buildings, units, promotions, resources, religions, projects, builds, specialists, branches =
            rows(GameInfo.Technologies), rows(GameInfo.Policies), rows(GameInfo.Buildings), rows(GameInfo.Units),
            rows(GameInfo.UnitPromotions), rows(GameInfo.Resources), rows(GameInfo.Religions), rows(GameInfo.Projects),
            rows(GameInfo.Builds), rows(GameInfo.Specialists), rows(GameInfo.PolicyBranchTypes)
        section("game", function()
            put("seed", ProbeSeed())
            for _, name in ipairs(getters("Game")) do
                if TraceState then TraceState(name) end
                local ok, value = pcall(Game[name])
                if ok then put(name, value) end
            end
            each("score", 0, players-1, function(i) return Game.GetPlayerScore(i) end)
            each("unitClass", 0, rows(GameInfo.UnitClasses), function(i) return GameInfo.UnitClasses[i] and Game.GetUnitClassCreatedCount(i) end)
            each("buildingClass", 0, rows(GameInfo.BuildingClasses), Game.GetBuildingClassCreatedCount)
            each("project", 0, projects, Game.GetProjectCreatedCount)
            for p = 0, GameDefines.MAX_MAJOR_CIVS-1 do
                local r = Players[p]:IsEverAlive() and Players[p]:GetReligionCreatedByPlayer() or 0
                if r > 0 then
                    local holy = Game.GetHolyCityForReligion(r, p)
                    put("religion." .. p, r .. " " .. (holy and holy:Plot():GetPlotIndex() or -1) .. " " .. Game.GetNumCitiesFollowing(r))
                    for i, b in ipairs(Game.GetBeliefsInReligion(r)) do put("belief." .. r .. "." .. i, b + 1) end
                end
            end
        end)
        section("league", function()
            local league = Game.GetActiveLeague()
            if not league then return end
            read("League", league)
            for i = 0, GameDefines.MAX_MAJOR_CIVS-1 do
                put("votes." .. i, league:GetRemainingVotesForMember(i))
                put("spent." .. i, league:GetSpentVotesForMember(i))
                put("core." .. i, league:GetCoreVotesForMember(i))
                put("proposals." .. i, league:GetRemainingProposalsForMember(i))
            end
            for _, list in ipairs({"GetEnactProposals", "GetRepealProposals", "GetActiveResolutions", "GetEnactProposalsOnHold", "GetRepealProposalsOnHold"}) do
                local ok, items = pcall(league[list], league)
                for i, item in ipairs(ok and items or {}) do
                    for k, v in pairs(item) do put(list .. "." .. i .. "." .. tostring(k), v) end
                end
            end
        end)
        for i = 0, Map.GetNumPlots()-1 do
            local plot = Map.GetPlotByIndex(i)
            section("plot " .. i, function()
                read("Plot", plot)
                each("yield", 0, 5, function(y) return plot:GetYield(y) end)
                each("nature", 0, 5, function(y) return plot:CalculateNatureYield(y, 0) end)
                each("calculated", 0, 5, function(y) return plot:CalculateYield(y, false) end)
                each("build", 0, builds, function(b) return plot:GetBuildProgress(b) end)
                each("radius", 0, players-1, function(p) return plot:GetPlayerCityRadiusCount(p) end)
                for t = 0, teams-1 do
                    if Teams[t]:IsAlive() and not Teams[t]:IsMinorCiv() then
                        put("sight." .. t, plot:GetVisibilityCount(t))
                        put("known." .. t, plot:IsRevealed(t, false))
                        put("knownOwner." .. t, plot:GetRevealedOwner(t, false) + 1)
                        put("knownImprovement." .. t, plot:GetRevealedImprovementType(t, false) + 1)
                        put("knownRoute." .. t, plot:GetRevealedRouteType(t, false) + 1)
                    end
                end
                put("purchase", plot:GetCityPurchaseID() + 1)
                for n = 0, plot:GetNumUnits()-1 do
                    local unit = plot:GetUnit(n)
                    put("unit." .. n, unit:GetOwner() .. "-" .. unit:GetID())
                end
            end)
        end
        for p = 0, GameDefines.MAX_CIV_PLAYERS do
            local player = Players[p]
            if player and player:IsEverAlive() then
                section("player " .. p, function()
                    read("Player", player)
                    put("gold100", player.GetGoldTimes100 and player:GetGoldTimes100())
                    each("policy", 0, policies, function(i) return player:HasPolicy(i) end)
                    each("branch", 0, branches, function(i) return player:IsPolicyBranchUnlocked(i) end)
                    each("branchBlocked", 0, branches, function(i) return player:IsPolicyBranchBlocked(i) end)
                    each("canPolicy", 0, policies, function(i) return player:CanAdoptPolicy(i) end)
                    each("resource", 0, resources, function(i) return player:GetNumResourceTotal(i, true) end)
                    each("resourceUsed", 0, resources, function(i) return player:GetNumResourceUsed(i) end)
                    each("export", 0, resources, function(i) return player:GetResourceExport(i) end)
                    each("import", 0, resources, function(i) return player:GetResourceImport(i) end)
                    each("queue", 0, techs, function(i) return player:GetQueuePosition(i) + 1 end)
                    each("canResearch", 0, techs, function(i) return player:CanResearch(i) end)
                    each("cost", 0, techs, function(i) return player:GetResearchCost(i) end)
                    each("improvement", 0, rows(GameInfo.Improvements), function(i) return player:GetImprovementCount(i) end)
                    each("unitClass", 0, rows(GameInfo.UnitClasses), function(i) return player:GetUnitClassCount(i) end)
                    each("unitMaking", 0, rows(GameInfo.UnitClasses), function(i) return player:GetUnitClassMaking(i) end)
                    each("buildingClass", 0, rows(GameInfo.BuildingClasses), function(i) return player:GetBuildingClassCount(i) end)
                    each("freePromotion", 0, promotions, function(i) return player:IsFreePromotion(i) end)
                    each("baktun", 0, units, function(i) return player:GetUnitBaktun(i) end)
                    for o = 0, players-1 do
                        local other = Players[o]
                        if o ~= p and other:IsEverAlive() then
                            for _, name in ipairs({"GetMajorCivApproach", "GetApproachTowardsUsGuess", "GetInfluenceOn", "GetLastTurnInfluenceOn",
                                "GetWarmongerThreat", "IsDoF", "GetDoFCounter", "IsDenouncedPlayer", "GetDenouncedPlayerCounter", "GetNumWarsFought",
                                "GetLandDisputeLevel", "GetRecentTradeValue", "GetCommonFoeValue", "GetRecentAssistValue", "GetProximityToPlayer",
                                "GetNumTechsToSteal", "GetNumTimesRobbedBy", "GetTourismModifierWith", "IsPlayerHasOpenBorders", "GetNumCiviliansReturnedToMe",
                                "GetMinorCivFriendshipWithMajor", "GetFriendshipChangePerTurnTimes100", "IsProtectedByMajor", "GetTurnLastPledgedProtectionByMajor",
                                "GetTurnLastPledgeBrokenByMajor", "GetMinorCivNumActiveQuestsForPlayer", "GetMinorCivNumDisplayedQuestsForPlayer",
                                "IsMinorCivUnitSpawningDisabled", "IsMinorCivRouteEstablishedWithMajor", "GetBuyoutCost", "GetMinorCivBullyGoldAmount",
                                "GetTurnsSincePlayerBulliedProtectedMinor", "GetCurrentSpawnEstimate", "IsPlayerRecklessExpander"}) do
                                local ok, value = pcall(player[name], player, o)
                                if ok then put(name .. "." .. o, value) end
                            end
                            for q = 0, 20 do
                                local ok, value = pcall(player.IsMinorCivActiveQuestForPlayer, player, o, q)
                                if ok and value then
                                    put("quest." .. o .. "." .. q, 1)
                                    put("quest1." .. o .. "." .. q, player:GetQuestData1(o, q))
                                    put("quest2." .. o .. "." .. q, player:GetQuestData2(o, q))
                                    put("questTurns." .. o .. "." .. q, player:GetQuestTurnsRemaining(o, q, Game.GetGameTurn()))
                                end
                            end
                        end
                    end
                    for i, spy in ipairs(player:GetEspionageSpies()) do
                        for k, v in pairs(spy) do put("spy." .. i .. "." .. tostring(k), v) end
                    end
                    local routes = {}
                    for _, r in ipairs(player:GetTradeRoutes()) do
                        local row = {}
                        for k, v in pairs(r) do
                            if type(v) == "number" or type(v) == "string" then row[#row+1] = tostring(k) .. "=" .. tostring(v) end
                        end
                        table.sort(row)
                        routes[#routes+1] = table.concat(row, " ")
                    end
                    for i, route in ipairs(routes) do put("route." .. i, route) end
                end)
                for city in player:Cities() do
                    section("city " .. p .. "-" .. city:GetID(), function()
                        read("City", city)
                        put("name", city:GetName())
                        each("yield", 0, 5, function(i) return city:GetYieldRateTimes100(i) end)
                        each("base", 0, 5, function(i) return city:GetBaseYieldRate(i) end)
                        each("building", 0, buildings, function(i) return city:GetNumRealBuilding(i) end)
                        each("freeBuilding", 0, buildings, function(i) return city:GetNumFreeBuilding(i) end)
                        each("buildingProduction", 0, buildings, function(i) return city:GetBuildingProduction(i) end)
                        each("buildingYear", 0, buildings, function(i) return city:GetBuildingOriginalTime(i) end)
                        each("slots", 0, buildings, function(i) return city:GetNumSpecialistsInBuilding(i) end)
                        each("unitProduction", 0, units, function(i) return city:GetUnitProduction(i) end)
                        each("specialist", 0, specialists, function(i) return city:GetSpecialistCount(i) end)
                        each("person", 0, specialists, function(i) return city:GetSpecialistGreatPersonProgressTimes100(i) end)
                        each("followers", 0, religions, function(i) return city:GetNumFollowers(i) end)
                        each("pressure", 0, religions, function(i) return city:GetPressurePerTurn(i) end)
                        each("holy", 0, religions, function(i) return city:IsHolyCityForReligion(i) end)
                        each("seen", 0, teams-1, function(i) return not Teams[i]:IsMinorCiv() and city:IsRevealed(i, false) end)
                        for i = 0, city:GetNumCityPlots()-1 do
                            local plot = city:GetCityIndexPlot(i)
                            if plot then
                                put("work." .. i, city:IsWorkingPlot(plot))
                                put("forced." .. i, city:IsForcedWorkingPlot(plot))
                                put("canWork." .. i, city:CanWork(plot))
                            end
                        end
                        for row in GameInfo.Buildings("GreatWorkCount > 0") do
                            if city:IsHasBuilding(row.ID) then
                                each("greatWork" .. row.ID, 0, row.GreatWorkCount-1, function(i)
                                    local work = city:GetBuildingGreatWork(GameInfoTypes[row.BuildingClass], i)
                                    return work >= 0 and work .. " " .. Game.GetGreatWorkType(work) .. " " .. Game.GetGreatWorkCreator(work)
                                end)
                            end
                        end
                        for i = 0, city:GetOrderQueueLength()-1 do
                            local kind, item, extra = city:GetOrderFromQueue(i)
                            put("order." .. i, kind .. " " .. item .. " " .. tostring(extra))
                        end
                    end)
                end
                for unit in player:Units() do
                    section("unit " .. p .. "-" .. unit:GetID(), function()
                        read("Unit", unit)
                        put("name", unit:GetNameNoDesc())
                        each("promotion", 0, promotions, function(i) return unit:IsHasPromotion(i) end)
                    end)
                end
            end
        end
        for t = 0, GameDefines.MAX_CIV_PLAYERS do
            local team = Teams[t]
            if team and team:IsEverAlive() then
                section("team " .. t, function()
                    read("Team", team)
                    local science = team:GetTeamTechs()
                    each("tech", 0, techs, function(i) return team:IsHasTech(i) end)
                    each("progress", 0, techs, function(i) return science:GetResearchProgressTimes100(i) end)
                    each("project", 0, projects, function(i) return team:GetProjectCount(i) end)
                    for _, name in ipairs({"IsHasMet", "IsAtWar", "GetNumTurnsLockedIntoWar", "IsPermanentWarPeace", "HasEmbassyAtTeam",
                        "IsAllowsOpenBordersToTeam", "IsForcePeace", "IsDefensivePact", "IsHasResearchAgreement"}) do
                        each(name, 0, teams-1, function(i) return i ~= t and team[name](team, i) end)
                    end
                end)
            end
        end
        out[#out+1] = "}"
        return table.concat(out)
    end

    local old = ProbeRequest
    function ProbeRequest(text)
        if text ~= "duel view everything" then return old(text) end
        local seed = ProbeSeed()
        local result = dump()
        if ProbeSeed() ~= seed then -- A second pass names the function that drew.
            local last, name, found = ProbeSeed(), "?"
            TraceState = function(next)
                if not found and ProbeSeed() ~= last then found = name end
                name = next
            end
            dump()
            error("Reading the state drew a random number: " .. tostring(found))
        end
        return result
    end
end
