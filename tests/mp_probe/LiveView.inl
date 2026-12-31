// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
    int gold100(lua_State* L)
    {
        const PlayerTypes seat = GC.getGame().getActivePlayer();
        if (!BoundSeat::isSeat(seat)) return 0;
        lua_pushinteger(L, GET_PLAYER(seat).GetTreasury()->GetGoldTimes100());
        return 1;
    }

    static int faithThreshold(CvPlayer& player)
    {
        if (GC.getGame().isOption(GAMEOPTION_NO_RELIGION)) return -1;
        CvGameReligions* religions = GC.getGame().GetGameReligions();
        if (religions->CanCreatePantheon(player.GetID(), false) == CvGameReligions::FOUNDING_OK)
            return religions->GetMinimumFaithNextPantheon();
        return player.GetReligions()->GetCostNextProphet(true, true);
    }

    int earnings(lua_State* L)
    {
        const PlayerTypes seat = GC.getGame().getActivePlayer();
        if (!BoundSeat::isSeat(seat)) return 0;
        CvPlayer& player = GET_PLAYER(seat);
        lua_pushinteger(L, player.GetFaithEverGenerated());
        lua_pushinteger(L, faithThreshold(player));
        lua_pushinteger(L, player.GetReligions()->GetNumProphetsSpawned());
        lua_pushinteger(L, player.GetNumFreePoliciesEver());
        // Compare the policies themselves. Different choices can cost exactly
        // the same amount and consume the same number of free policies.
        lua_newtable(L);
        CvPlayerPolicies* policies = player.GetPlayerPolicies();
        int count = 0;
        for (int i = 0; i < GC.getNumPolicyInfos(); ++i) {
            if (!policies->HasPolicy((PolicyTypes)i)) continue;
            lua_pushinteger(L, i);
            lua_rawseti(L, -2, ++count);
        }
        // Tithe also lets faith buy ordinary buildings. Compare only real
        // additions stamped with this game year, including the city identity.
        lua_newtable(L);
        const int year = GC.getGame().getGameTurnYear();
        int it;
        for (CvCity* city = player.firstCity(&it); city; city = player.nextCity(&it)) {
            CvCityBuildings* buildings = city->GetCityBuildings();
            int added = 0;
            for (int i = 0; i < GC.getNumBuildingInfos(); ++i) {
                if (buildings->GetBuildingOriginalTime((BuildingTypes)i) != year) continue;
                if (!added) lua_newtable(L);
                lua_pushinteger(L, i);
                lua_rawseti(L, -2, ++added);
            }
            if (added) lua_rawseti(L, -2, city->GetID());
        }
        // A spent Great Person is no longer in the unit list. These SDK
        // totals still determine the cost of the next faith purchase.
        const int purchased[] = {player.getWritersFromFaith(), player.getArtistsFromFaith(),
            player.getMusiciansFromFaith(), player.getScientistsFromFaith(), player.getMerchantsFromFaith(),
            player.getEngineersFromFaith(), player.getGeneralsFromFaith(), player.getAdmiralsFromFaith()};
        lua_newtable(L);
        for (int i = 0; i < _countof(purchased); ++i) {
            lua_pushinteger(L, purchased[i]);
            lua_rawseti(L, -2, i+1);
        }
        return 7;
    }

    int training(lua_State* L)
    {
        const PlayerTypes seat = GC.getGame().getActivePlayer();
        if (!BoundSeat::isSeat(seat)) return 0;
        CvPlayer& player = GET_PLAYER(seat);
        lua_pushinteger(L, player.getGreatAdmiralsCreated());
        lua_newtable(L);
        int it;
        for (CvUnit* unit = player.firstUnit(&it); unit; unit = player.nextUnit(&it)) {
            if (!unit->IsCombatUnit()) continue;
            lua_newtable(L);
            int count = 0;
            for (int i = 0; i < GC.getNumPromotionInfos(); ++i) {
                if (!unit->isHasPromotion((PromotionTypes)i)) continue;
                lua_pushinteger(L, i);
                lua_rawseti(L, -2, ++count);
            }
            lua_rawseti(L, -2, unit->GetID());
        }
        return 2;
    }

    int research100(lua_State* L)
    {
        const PlayerTypes seat = GC.getGame().getActivePlayer();
        if (!BoundSeat::isSeat(seat)) return 0;
        CvPlayer& player = GET_PLAYER(seat);
        CvTeamTechs& team = *GET_TEAM(player.getTeam()).GetTeamTechs();
        const TechTypes tech = player.GetPlayerTechs()->GetCurrentResearch();
        lua_pushinteger(L, tech == NO_TECH || team.HasTech(tech) ? 0 : team.GetResearchCostTimes100(tech, seat));
        lua_pushinteger(L, player.getOverflowResearchTimes100());
        return 2;
    }

    // One number each for the map, all units, all cities and all players. The
    // server compares them with its own game to notice a difference that this
    // seat's view does not show. They say nothing about what the game contains.
    int whole(lua_State* L)
    {
        struct Sum
        {
            unsigned int value;
            Sum() : value(2166136261u) {}
            Sum& operator<<(int x) { value = (value ^ (unsigned int)x) * 16777619u; value ^= value >> 15; return *this; }
        } map, units, cities, players;
        for (int i = 0; i < GC.getMap().numPlots(); ++i) {
            const CvPlot& plot = *GC.getMap().plotByIndexUnchecked(i);
            map << plot.getOwner() << plot.getPlotType() << plot.getTerrainType() << plot.getFeatureType()
                << plot.getResourceType() << plot.getNumResource() << plot.getImprovementType() << plot.getRouteType()
                << plot.IsImprovementPillaged() << plot.IsRoutePillaged();
            for (int t = 0; t < MAX_MAJOR_CIVS; ++t)
                if (GET_TEAM((TeamTypes)t).isAlive())
                    map << plot.isRevealed((TeamTypes)t) << plot.isVisible((TeamTypes)t);
        }
        for (int p = 0; p < MAX_PLAYERS; ++p) {
            CvPlayer& player = GET_PLAYER((PlayerTypes)p);
            if (!player.isEverAlive()) continue;
            int it;
            for (CvUnit* unit = player.firstUnit(&it); unit; unit = player.nextUnit(&it)) {
                if (unit->isDelayedDeath()) continue;
                units << p << unit->GetID() << unit->getUnitType() << unit->getX() << unit->getY() << unit->getDamage()
                      << unit->getMoves() << unit->getExperience() << unit->getLevel() << unit->isEmbarked();
                for (int i = 0; i < GC.getNumPromotionInfos(); ++i)
                    if (unit->isHasPromotion((PromotionTypes)i)) units << i;
            }
            for (CvCity* city = player.firstCity(&it); city; city = player.nextCity(&it)) {
                cities << p << city->GetID() << city->getX() << city->getY() << city->getPopulation() << city->getFoodTimes100()
                       << city->getProductionTimes100() << city->getDamage() << city->GetJONSCultureStored()
                       << city->GetCityReligions()->GetReligiousMajority() << city->GetResistanceTurns() << city->IsRazing();
                for (int i = 0; i < GC.getNumBuildingInfos(); ++i)
                    if (city->GetCityBuildings()->GetNumBuilding((BuildingTypes)i)) cities << i;
            }
            CvTeam& team = GET_TEAM(player.getTeam());
            players << p << player.isAlive() << player.GetTreasury()->GetGoldTimes100() << player.getJONSCulture()
                    << player.GetFaith() << player.GetGoldenAgeProgressMeter() << player.getGoldenAgeTurns()
                    << player.getOverflowResearchTimes100() << player.GetPlayerPolicies()->GetNumPoliciesOwned();
            for (int i = 0; i < GC.getNumTechInfos(); ++i) {
                if (team.GetTeamTechs()->HasTech((TechTypes)i)) players << i;
                players << team.GetTeamTechs()->GetResearchProgressTimes100((TechTypes)i);
            }
            for (int o = 0; o < MAX_MAJOR_CIVS; ++o) {
                CvPlayer& other = GET_PLAYER((PlayerTypes)o);
                if (o == p || !other.isEverAlive()) continue;
                players << team.isAtWar(other.getTeam()) << team.isHasMet(other.getTeam());
                if (player.isMinorCiv()) players << player.GetMinorCivAI()->GetBaseFriendshipWithMajorTimes100((PlayerTypes)o);
            }
        }
        lua_pushinteger(L, (int)map.value);
        lua_pushinteger(L, (int)units.value);
        lua_pushinteger(L, (int)cities.value);
        lua_pushinteger(L, (int)players.value);
        return 4;
    }

    // Touch only the current item's stored progress. The normal turn update
    // still owns completion, overflow and moving to the next order.
    static void restoreProduction(int atTurn, int owner, int id, int first, int second, int observed, int amount)
    {
        CvGame& game = GC.getGame();
        if (isReferee() || atTurn != game.getGameTurn() || owner != game.getActivePlayer() ||
            !BoundSeat::isSeat(owner) || id < 0 || (first < 0 && second < 0) || observed < 0 || amount < 0) return;
        CvCity* city = GET_PLAYER((PlayerTypes)owner).getCity(id);
        if (!city || city->getOwner() != owner || city->GetID() != id || city->IsPuppet() ||
            city->IsRazing() || pendingCapture(*city) || city->getProductionTimes100() != observed) return;
        const int needed = city->getProductionNeeded();
        if (observed / 100 >= needed || amount / 100 >= needed) return;
        // Only a project has two nonnegative fields. The server checked
        // the full queue, and any accepted edit retires the read nonce.
        if (city->isProductionProject()) {
            if (city->getProductionProject() != first || city->getOrderQueueLength() != second) return;
            city->setProjectProductionTimes100((ProjectTypes)first, amount, false);
        } else if (city->getProductionUnit() == first && city->getProductionBuilding() == second) {
            if (first >= 0) city->setUnitProductionTimes100((UnitTypes)first, amount, false);
            else city->setProductionTimes100(amount);
        }
    }

    int probeProduction(lua_State* L)
    {
        if (getenv("CHM_TEST_PEER"))
            restoreProduction(luaL_checkint(L, 1), luaL_checkint(L, 2), luaL_checkint(L, 3),
                              luaL_checkint(L, 4), luaL_checkint(L, 5), luaL_checkint(L, 6), luaL_checkint(L, 7));
        return 0;
    }

    // Keep only the immediately previous state of this game's synchronized
    // stream. SDK copies preserve the call and reset counts as well as the seed.
    void beforeDraw(const CvRandom& generator)
    {
        if (liveSeat < 0 || &generator != &GC.getGame().getJonRand()) return;
        // A draw consumed by an approved mission is part of the outcome.
        // Never expose it as a discarded draw to the next correction.
        if (resolved) {
            drawTurn = -1;
            return;
        }
        priorDraw = generator;
        drawTurn = GC.getGame().getGameTurn();
    }

    namespace
    {
        // Called only after the entire action or repair has passed validation.
        // A discarded draw must be reversed before combat or a ruin consumes it.
        bool alignDraw(unsigned long expected)
        {
            CvRandom& current = GC.getGame().getJonRand();
            if (current.getSeed() == expected) return true;
            if (turn != drawTurn || priorDraw.getSeed() != expected ||
                current.getCallCount() != priorDraw.getCallCount() + 1 ||
                current.getResetCount() != priorDraw.getResetCount()) return false;
            current = priorDraw;
            drawTurn = -1;
            return true;
        }

        // Corrections carry the affected owner. The resulting view always
        // belongs to the local seat, even when correcting a visible enemy.
        bool viewOwner(const Order& q)
        {
            // A watching copy reads any player's view and corrects nothing.
            if (BoundSeat::watches()) return q.owner == liveSeat && q.unit == -6 && BoundSeat::isSeat(q.mission);
            if (q.unit == -37) return q.owner >= 0 && q.owner < MAX_CIV_PLAYERS;
            if (q.unit == -10) return q.owner >= 0 && q.owner < MAX_PLAYERS && q.owner != liveSeat;
            return q.owner == liveSeat;
        }

        void restoreEarnings(const Order& q)
        {
            // [observed lifetime, authoritative lifetime, threshold, observed balance, balance]
            if (isReferee() || q.flags < 0 || q.shift < 0 || q.mission < q.flags || q.x < q.shift ||
                q.y < 0 || (q.flags >= q.y) != (q.shift >= q.y)) return;
            const bool lost = q.flags < q.shift && q.mission == q.x;
            if (!lost && q.mission - q.flags != q.x - q.shift) return;
            CvPlayer& player = GET_PLAYER((PlayerTypes)q.owner);
            // Both SDK balance setters count increases as new earnings. Restore
            // the authoritative cumulative value under the same game lock.
            if (q.unit == -48) {
                if (player.getJONSCulture() != q.flags || player.GetJONSCultureEverGenerated() != q.mission ||
                    player.getNextPolicyCost() != q.y || player.GetCulture()->GetLastTurnLifetimeCulture() >
                    std::min(q.mission, q.x)) return;
                player.setJONSCulture(q.shift);
                player.SetJONSCultureEverGenerated(q.x);
            } else {
                if (player.GetFaith() != q.flags || player.GetFaithEverGenerated() != q.mission ||
                    faithThreshold(player) != q.y) return;
                player.SetFaith(q.shift);
                player.SetFaithEverGenerated(q.x);
            }
        }

        void restoreExperience(const Order& q)
        {
            // [unit, level, next threshold, observed XP, authoritative XP]
            if (isReferee() || q.owner != liveSeat || q.mission < 0 || q.x < 1 ||
                q.flags < 0 || q.flags >= q.y || q.shift < 0 || q.shift >= q.y) return;
            CvUnit* unit = GET_PLAYER((PlayerTypes)liveSeat).getUnit(q.mission);
            if (!unit || unit->GetID() != q.mission || unit->getOwner() != liveSeat ||
                !unit->IsCombatUnit() || unit->IsDead() || unit->isDelayedDeath() || unit->isInCombat() ||
                unit->isPromotionReady() || unit->getLevel() != q.x || unit->experienceNeeded() != q.y ||
                unit->getExperience() != q.flags) return;
            unit->ChmRestoreExperience(q.shift);
            if (unit->IsSelected()) GC.GetEngineUserInterface()->setDirty(UnitInfo_DIRTY_BIT, true);
        }

        void restoreResearch(const Order& q)
        {
            if (isReferee() || q.mission < 0 || q.flags < 0 || q.flags >= q.x || q.shift < 0 || q.shift >= q.x)
                return;
            CvPlayer& player = GET_PLAYER((PlayerTypes)q.owner);
            CvTeamTechs& team = *GET_TEAM(player.getTeam()).GetTeamTechs();
            const TechTypes tech = (TechTypes)q.mission;
            if (player.GetPlayerTechs()->GetCurrentResearch() != tech || player.GetNumFreeTechs() ||
                player.getOverflowResearchTimes100() != q.y || team.HasTech(tech) ||
                team.GetResearchCostTimes100(tech, player.GetID()) != q.x ||
                team.GetResearchProgressTimes100(tech) != q.flags) return;
            team.SetResearchProgressTimes100(tech, q.shift, player.GetID());
        }

        void restoreCity(const Order& q)
        {
            if (isReferee() || q.mission < 0) return;
            CvCity* city = GET_PLAYER((PlayerTypes)q.owner).getCity(q.mission);
            if (!city || city->getOwner() != q.owner || city->GetID() != q.mission ||
                city->isFighting() || pendingCapture(*city) || city->IsRazing()) return;
            if (q.unit == -36) {
                // Restore stored food between growth events, never population.
                if (city->IsResistance() || city->getPopulation() != q.x || city->growthThreshold() != q.y ||
                    city->getFoodTimes100() != q.flags || q.flags < 0 || q.flags / 100 >= q.y ||
                    q.shift < 0 || q.shift / 100 >= q.y) return;
                city->setFoodTimes100(q.shift);
                GC.GetEngineUserInterface()->setDirty(CityScreen_DIRTY_BIT, true);
                GC.GetEngineUserInterface()->setDirty(CityInfo_DIRTY_BIT, true);
            } else {
                const int maximum = city->GetMaxHitPoints();
                if (city->getX() != q.x || city->getY() != q.y || q.flags <= 0 || q.flags > maximum ||
                    maximum - city->getDamage() != q.flags || q.shift <= 0 || q.shift > maximum) return;
                const TeamTypes team = GET_PLAYER((PlayerTypes)liveSeat).getTeam();
                if (q.owner != liveSeat && !city->plot()->isVisible(team, false)) return;
                if (q.owner >= MAX_MAJOR_CIVS && !GET_TEAM(team).isAtWar(city->getTeam())) return;
                city->setDamage(maximum - q.shift, true);
            }
        }

        // One packet holds at most 64 KB. A large empire's view goes in parts,
        // each behind [nonce, turn, seat, -130, first byte, bytes in all, 0, 0, 0].
        bool sendView(const Order& q, const char* data, int length)
        {
            const int most = 32768;
            if (length <= most) return send(channel, data, length, 0) == length;
            static char packet[9 * sizeof(int) + most];
            for (int at = 0; at < length; at += most) {
                const int head[9] = {q.sequence, q.turn, q.owner, -130, at, length};
                const int size = std::min(most, length - at);
                memcpy(packet, head, sizeof(head));
                memcpy(packet + sizeof(head), data + at, size);
                if (send(channel, packet, sizeof(head) + size, 0) != (int)sizeof(head) + size) return false;
            }
            return true;
        }

        int readView(lua_State* L)
        {
            const Order& q = *static_cast<Order*>(lua_touserdata(L, 1));
            static const char view[] =
#include "ViewLua.inl"
            ;
            LuaGuard::install(L);
            static int script = LUA_NOREF;
            if (script == LUA_NOREF) {
                if (luaL_loadbuffer(L, view, sizeof(view) - 1, "CHM state")) return lua_error(L);
                script = luaL_ref(L, LUA_REGISTRYINDEX);
            }
            lua_rawgeti(L, LUA_REGISTRYINDEX, script);
            // Capture and update under the game lock, after taking the Lua lock.
            bool acquire = !gDLL->HasGameCoreLock();
            if (acquire) gDLL->GetGameCoreLock();
            const bool current = active() && liveReady() && viewOwner(q) && q.turn == turn;
            int error = 0;
            if (current) {
                // A new decision or a prior correction retires the read nonce.
                // Stale grants are read-only and still return the actual state.
                const bool grant = q.unit != -6 && q.sequence == viewNonce;
                if (grant) {
                    viewNonce = 0;
                    if (q.unit == -8)
                        restoreProduction(q.turn, q.owner, q.mission, q.x, q.y, q.flags, q.shift);
                    if (q.unit == -36 || q.unit == -37) restoreCity(q);
                    if (q.unit == -40) restoreResearch(q);
                    if (q.unit == -48 || q.unit == -49) restoreEarnings(q);
                    if (q.unit == -54) restoreExperience(q);
                    if (q.unit == -11 && !isReferee() && !q.mission && !q.x && !q.y &&
                        GC.getGame().getJonRand().getSeed() == (unsigned long)q.flags &&
                        !alignDraw((unsigned long)q.shift)) {
                        // The server found every unit, city, tile and player equal, so only the position differs.
                        GC.getGame().getJonRand().reseed((unsigned long)q.shift);
                        drawTurn = -1;
                    }
                    if (q.unit == -23 && !isReferee() && !q.mission && !q.x && !q.y &&
                        q.flags >= 0 && q.shift >= 0) {
                        // Restore this seat's exact balance. Never reapply the source reward.
                        CvTreasury& gold = *GET_PLAYER((PlayerTypes)liveSeat).GetTreasury();
                        if (gold.GetGoldTimes100() == q.flags) gold.SetGoldTimes100(q.shift);
                    }
                }
                lua_pushinteger(L, q.sequence);
                lua_pushnumber(L, GC.getGame().getJonRand().getSeed());
                lua_pushinteger(L, grant ? q.unit : -6);
                lua_pushinteger(L, q.turn);
                lua_pushinteger(L, q.owner);
                lua_pushinteger(L, q.mission);
                lua_pushinteger(L, q.x);
                lua_pushinteger(L, q.y);
                lua_pushinteger(L, q.flags);
                lua_pushinteger(L, q.shift);
                lua_pushcfunction(L, ApplyUnitDamage);
                // The view is the active player's. Nothing else runs under this lock.
                if (BoundSeat::watches()) CvPreGame::setActivePlayer((PlayerTypes)q.mission);
                error = lua_pcall(L, 11, 1, 0);
                if (BoundSeat::watches()) CvPreGame::setActivePlayer((PlayerTypes)BoundSeat::player());
            }
            if (acquire) gDLL->ReleaseGameCoreLock();
            if (error) return lua_error(L);
            if (current) {
                size_t length = 0;
                const char* data = lua_tolstring(L, -1, &length);
                if (data && sendView(q, data, (int)length) && q.unit == -6)
                    viewNonce = q.sequence;
            }
            return 0;
        }

        void sampleView(Order& q)
        {
            // [nonce, turn, owner, -6, 0...], or -7 through -10 followed
            // by [id, x or unit, y or building, observed, expected].
            // A project uses [id, project, queue length, observed, expected].
            // The -11 draw repair uses [0, 0, 0, observedSeed, expectedSeed].
            if (q.sequence <= 0 || q.turn != turn || !viewOwner(q) ||
                (q.unit == -6 && ((q.mission && !BoundSeat::watches()) || q.x || q.y || q.flags || q.shift))) return;
            ICvEngineScriptSystem1* scripts = gDLL->GetScriptSystem();
            if (!scripts) return;
            // As in LuaSupport::CallHook, enter the engine without the core lock.
            bool locked = gDLL->HasGameCoreLock();
            if (locked) gDLL->ReleaseGameCoreLock();
            // Civ V collects all of its Lua memory at once whenever a thread is
            // freed. This runs after every order, so keep one thread for it.
            static lua_State* L = NULL;
            if (!L) L = scripts->CreateLuaThread("CHM state");
            if (L) scripts->CallCFunction(L, readView, &q);
            if (locked) gDLL->GetGameCoreLock();
        }
    }
