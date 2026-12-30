// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// HandleAction passes -1,-1 for unit stances, Found and Skip, build ID,-1 for Build.
// On the wire x,y identify the unit's tile. Flags carries the build ID for
// Build or the pillageTarget for Pillage. Restore native arguments on dispatch.
    namespace
    {
        ActivityTypes stance(int mission)
        {
            // The SDK never starts MISSION_GARRISON. A city's best defender is its garrison.
            if (mission == CvTypes::getMISSION_SLEEP() || mission == CvTypes::getMISSION_FORTIFY()) return ACTIVITY_SLEEP;
            if (mission == CvTypes::getMISSION_ALERT()) return ACTIVITY_SENTRY;
            if (mission == CvTypes::getMISSION_AIRPATROL()) return ACTIVITY_INTERCEPT;
            if (mission == CvTypes::getMISSION_HEAL()) return ACTIVITY_HEAL;
            return NO_ACTIVITY;
        }

        bool posture(int mission)
        {
            return mission == CvTypes::getMISSION_SET_UP_FOR_RANGED_ATTACK() || stance(mission) != NO_ACTIVITY;
        }

        bool unitAction(int mission)
        {
            return mission == CvTypes::getMISSION_FOUND() || mission == CvTypes::getMISSION_SKIP() ||
                   mission == CvTypes::getMISSION_BUILD() || mission == CvTypes::getMISSION_PILLAGE() || posture(mission);
        }

        CvUnit* controlledUnit(int owner, int id)
        {
            if (id < 0) return NULL;
            CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
            if (!player.isHuman() || !player.isTurnActive() || player.isEndTurn() ||
                TurnGate::closed(player.GetID())) return NULL;
            CvUnit* unit = player.getUnit(id);
            if (!unit || unit->GetID() != id || unit->getOwner() != owner || unit->isDelayedDeath() ||
                unit->ChmUnitChoice() != -1 || unit->IsBusy()) return NULL;
            return unit;
        }

        CvUnit* giftUnit(int owner, int minor, int id)
        {
            if (!contactedMinor(owner, minor)) return NULL;
            CvUnit* unit = controlledUnit(owner, id);
            // The SDK queues only one incoming unit per player. Gifting a
            // loaded carrier would remove its passengers and the carrier.
            if (!unit || unit->getCargo() || !unit->CanDistanceGift((PlayerTypes)minor)) return NULL;
            return unit;
        }

        bool sendUnitGift(int owner, int minor, int id, int type, int origin)
        {
            CvUnit* unit = giftUnit(owner, minor, id);
            if (!unit || unit->getUnitType() != type || unit->plot()->GetPlotIndex() != origin) return false;
            const PlayerTypes major = (PlayerTypes)owner, target = (PlayerTypes)minor;
            ApprovedOrder approval(owner);
            CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseGiftUnit(major, target, id);
            // The next agreed view must omit the gift even before the next frame.
            if (GET_PLAYER(major).getUnit(id) == unit) unit->doDelayedDeath();
            return GET_PLAYER(target).GetIncomingUnitType(major) == type;
        }

        bool rivals(int owner, int other);

        // The Gift button hands over a unit where it stands, inside the
        // borders of whoever receives it. Name them, in case a tile changes
        // hands first. The SDK decides which units each kind of player takes.
        bool presentUnit(int owner, int id, int type, int tile, int receiver, bool apply)
        {
            CvUnit* unit = controlledUnit(owner, id);
            if (!unit || unit->getUnitType() != type || unit->plot()->GetPlotIndex() != tile ||
                unit->plot()->getOwner() != receiver || unit->getCargo() || Regency::runs(owner) ||
                !(rivals(owner, receiver) || contactedMinor(owner, receiver)) ||
                !unit->canDoCommand(COMMAND_GIFT, -1, -1)) return false;
            if (!apply) return true;
            CvPlayer& taker = GET_PLAYER((PlayerTypes)receiver);
            const int before = taker.getNumUnits();
            ApprovedOrder approval(owner);
            CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseDoCommand(
                (PlayerTypes)owner, id, COMMAND_GIFT, -1, -1, false);
            if (GET_PLAYER((PlayerTypes)owner).getUnit(id) == unit) unit->doDelayedDeath();
            return taker.getNumUnits() == before + 1;
        }

        // The SDK pillages an intact improvement before the route under it.
        // Name which one the player saw. Routes follow the improvement IDs.
        int pillageTarget(const CvPlot& plot)
        {
            if (plot.getImprovementType() != NO_IMPROVEMENT && !plot.IsImprovementPillaged())
                return plot.getImprovementType();
            if (plot.getRouteType() != NO_ROUTE && !plot.IsRoutePillaged() && !plot.isCity())
                return GC.getNumImprovementInfos() + plot.getRouteType();
            return -1;
        }

        CvUnit* actionUnit(int owner, int id, int mission, int item)
        {
            CvUnit* unit = controlledUnit(owner, id);
            // Space skips a unit that waits for orders or, as in Civ V, drops
            // what is left of its route or work. The keys for a build and a
            // city also work without movement left. As in Civ V, the work then
            // starts with the unit's next turn.
            const bool later = (mission == CvTypes::getMISSION_BUILD() || mission == CvTypes::getMISSION_FOUND()) &&
                unit && !unit->canMove();
            if (!unit || !(mission == CvTypes::getMISSION_SKIP() ?
                    unit->ReadyToMove() || (unit->ReadyToAuto() && !unit->IsAutomated()) : redirects(*unit) || later))
                return NULL;
            if (mission == CvTypes::getMISSION_BUILD()) {
                if (item < 0 || item >= GC.getNumBuildInfos()) return NULL;
                const CvBuildInfo* info = GC.getBuildInfo((BuildTypes)item);
                // CanStartMission checks the unit's actual build list, domain,
                // territory, resource and tech. This includes roads outside the
                // borders, a Legion's fort, CHM's Atlantis platform, a Work
                // Boat's Feitoria and repairs by an embarked Worker.
                if (!info) return NULL;
                if (item == GC.getInfoTypeForString("BUILD_ARCHAEOLOGY_DIG")) {
                    if (unit->getUnitClassType() != GC.getInfoTypeForString("UNITCLASS_ARCHAEOLOGIST")) return NULL;
                } else if (info->isKill() && !info->IsWater()) return NULL; // Great People use expendPerson.
            }
            if (mission == CvTypes::getMISSION_PILLAGE()) {
                CvPlot* plot = unit->plot();
                // Anyone can pillage a neutral tile. An owned one needs a declared war.
                if (!unit->IsCombatUnit() || pillageTarget(*plot) < 0 ||
                    (plot->isOwned() && !GET_TEAM(unit->getTeam()).isAtWar(plot->getTeam()))) return NULL;
            }
            return unit->CanStartMission(mission, item, -1) ? unit : NULL;
        }

        bool applyUnitAction(const Order& order, bool referee = false)
        {
            const bool build = order.mission == CvTypes::getMISSION_BUILD();
            const bool pillage = order.mission == CvTypes::getMISSION_PILLAGE();
            if (!build && !pillage && order.flags) return false;
            CvUnit* unit = actionUnit(order.owner, order.unit, order.mission, build ? order.flags : -1);
            if (!unit || unit->getX() != order.x || unit->getY() != order.y) return false;
            CvPlot* plot = unit->plot();
            // A duplicate must never fall through to the road underneath.
            if (pillage && pillageTarget(*plot) != order.flags) return false;
            const FeatureTypes feature = plot->getFeatureType();
            const ResourceTypes resource = plot->getResourceType();
            const bool repairImprovement = plot->IsImprovementPillaged();
            CvPlayer& player = GET_PLAYER((PlayerTypes)order.owner);
            const int cities = player.getNumCities();
            const bool ready = unit->canMove();
            if (!referee) {
                resolved = true;
                resultCount = 0;
            }
            Order native = order;
            native.x = build ? order.flags : -1;
            native.y = -1;
            native.flags = 0;
            pushMission(native, NULL);
            if (pillage) {
                // The SDK rolls the spoils, heals and runs CHM's pillage hooks once.
                const bool changed = pillageTarget(*plot) != order.flags;
                if (referee) return changed;
                dispatchFailed = !changed;
            } else if (build) {
                // A Work Boat can be consumed immediately. Only a surviving
                // builder can still have a queued job after clearing a feature.
                unit = player.getUnit(order.unit);
                // BNW tries a separate chop first. Archaeologists cannot chop,
                // leaving their valid dig queued but idle. Start that mission
                // with the SDK's combined excavation and feature work cost.
                if (order.flags == GC.getInfoTypeForString("BUILD_ARCHAEOLOGY_DIG") &&
                    unit && !unit->isDelayedDeath() && unit->ReadyToAuto()) {
                    const MissionData* head = unit->GetHeadMissionData();
                    if (head && head->eMissionType == order.mission && head->iData1 == order.flags)
                        unit->AutoMission();
                }
                const int size = unit && !unit->isDelayedDeath() ? unit->GetLengthMissionQueue() : 0;
                const MissionData* last = size ? unit->GetMissionData(size-1) : NULL;
                bool started = last && last->eMissionType == order.mission && last->iData1 == order.flags;
                if (!started) {
                    const CvBuildInfo& info = *GC.getBuildInfo((BuildTypes)order.flags);
                    if (info.getImprovement() != NO_IMPROVEMENT)
                        started = plot->getImprovementType() == info.getImprovement();
                    else if (info.getRoute() != NO_ROUTE)
                        started = plot->getRouteType() == info.getRoute();
                    else if (info.IsRemoveRoute())
                        started = plot->getRouteType() == NO_ROUTE;
                    else if (info.isRepair())
                        started = repairImprovement ? !plot->IsImprovementPillaged() : !plot->IsRoutePillaged();
                    else // A resumed CHM resource harvest can also finish at once.
                        started = plot->getResourceType() != resource ||
                            (feature != NO_FEATURE && info.isFeatureRemove(feature) && plot->getFeatureType() != feature);
                }
                if (referee) return started;
                dispatchFailed = !started;
            } else if (order.mission == CvTypes::getMISSION_FOUND() && !ready) {
                const MissionData* head = unit->GetHeadMissionData();
                dispatchFailed = !head || head->eMissionType != order.mission;
            } else if (order.mission == CvTypes::getMISSION_FOUND()) {
                CvCity* city = plot->getPlotCity();
                dispatchFailed = !city || city->getOwner() != order.owner || player.getNumCities() != cities + 1;
            } else if (order.mission == CvTypes::getMISSION_SKIP()) {
                dispatchFailed = unit->ReadyToMove();
            } else {
                const bool set = order.mission == CvTypes::getMISSION_SET_UP_FOR_RANGED_ATTACK() ?
                    unit->isSetUpForRangedAttack() : unit->GetActivityType() == stance(order.mission);
                if (referee) return set;
                dispatchFailed = !set;
            }
            return true;
        }

        // Both stock and EUI send COMMAND_PROMOTION through HandleAction.
        // Promotions remain available to a unit that has spent its moves.
        bool promotion(int owner, int id, int item, bool apply)
        {
            if (!BoundSeat::isSeat(owner) || item < 0 || item >= GC.getNumPromotionInfos()) return false;
            CvUnit* unit = controlledUnit(owner, id);
            if (!unit || !unit->canDoCommand(COMMAND_PROMOTION, item, -1)) return false;
            if (!apply) return true;
            const PromotionTypes type = (PromotionTypes)item;
            const int damage = unit->getDamage();
            ApprovedOrder approval(owner);
            CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseDoCommand(
                (PlayerTypes)owner, id, COMMAND_PROMOTION, item, -1, false);
            // The SDK spends the level on instant healing without setting a promotion bit.
            return GC.getPromotionInfo(type)->IsInstaHeal() ? unit->getDamage() < damage : unit->isHasPromotion(type);
        }

        CvUnit* availablePart(int owner, int id)
        {
            if (!BoundSeat::isSeat(owner)) return NULL;
            CvUnit* unit = controlledUnit(owner, id);
            if (!unit || !redirects(*unit) ||
                !unit->CanStartMission(CvTypes::getMISSION_SPACESHIP(), -1, -1)) return NULL;
            CvTeam& team = GET_TEAM(unit->getTeam());
            const ProjectTypes required = (ProjectTypes)unit->getUnitInfo().GetProjectPrereq();
            const ProjectTypes project = (ProjectTypes)unit->getUnitInfo().GetSpaceshipProject();
            if ((required != NO_PROJECT && !team.getProjectCount(required)) || team.isProjectMaxedOut(project))
                return NULL;
            return unit;
        }

        bool assemblePart(int owner, int id, int tile, int project, int previous)
        {
            CvUnit* unit = availablePart(owner, id);
            if (!unit || unit->plot()->GetPlotIndex() != tile || unit->getUnitInfo().GetSpaceshipProject() != project ||
                GET_TEAM(unit->getTeam()).getProjectCount((ProjectTypes)project) != previous) return false;
            // DoBuildSpaceship checks the capital, creates the project and
            // runs the SDK victory check before retiring the part.
            return unit->DoBuildSpaceship();
        }

        bool personBuild(int mission, int item)
        {
            if (mission != CvTypes::getMISSION_BUILD() || item < 0 || item >= GC.getNumBuildInfos()) return false;
            const CvBuildInfo* build = GC.getBuildInfo((BuildTypes)item);
            return build && build->isKill() && !build->IsWater();
        }

        // Bind the confirmation to the actual subject of the mission.
        // A switch from a wonder to a different project must release the Engineer.
        int personTarget(CvUnit& unit, int mission, int build)
        {
            if (mission == CvTypes::getMISSION_DISCOVER())
                return GET_PLAYER(unit.getOwner()).GetPlayerTechs()->GetCurrentResearch();
            if (mission == CvTypes::getMISSION_GIVE_POLICIES()) return unit.getGivePoliciesCulture();
            if (mission == CvTypes::getMISSION_GOLDEN_AGE()) return unit.GetGoldenAgeTurns();
            if (mission == CvTypes::getMISSION_GREAT_WORK()) return unit.GetGreatWork();
            if (mission == CvTypes::getMISSION_TRADE()) return unit.plot()->getOwner();
            if (mission == CvTypes::getMISSION_HURRY()) {
                CvCity* city = unit.plot()->getPlotCity();
                if (!city || city->getOwner() != unit.getOwner()) return -1;
                if (city->isProductionBuilding()) return city->getProductionBuilding();
                // The SDK can allow a spaceship part with the right policy.
                if (city->isProductionUnit()) return GC.getNumBuildingInfos() + city->getProductionUnit();
                return -1;
            }
            return build;
        }

        bool expendPerson(int owner, int id, int tile, int mission, int item)
        {
            if (!BoundSeat::isSeat(owner)) return false;
            CvUnit* unit = controlledUnit(owner, id);
            if (!unit || !redirects(*unit) || !unit->IsGreatPerson() || unit->plot()->GetPlotIndex() != tile ||
                personTarget(*unit, mission, item) != item) return false;
            // Native actions enforce the unit ability and run CHM's expenditure hooks.
            if (mission == CvTypes::getMISSION_DISCOVER()) return unit->discover();
            if (mission == CvTypes::getMISSION_GIVE_POLICIES()) return unit->givePolicies();
            if (mission == CvTypes::getMISSION_GOLDEN_AGE()) return unit->goldenAge();
            // The SDK picks the closest available slot of the right class.
            if (mission == CvTypes::getMISSION_GREAT_WORK()) return item >= 0 && unit->createGreatWork();
            if (mission == CvTypes::getMISSION_TRADE()) return unit->trade();
            if (mission == CvTypes::getMISSION_HURRY()) return item >= 0 && unit->hurry();
            return personBuild(mission, item) && unit->CanStartMission(mission, item, -1) &&
                   unit->build((BuildTypes)item);
        }

        bool rebase(int owner, int id, int origin, int destination, int city)
        {
            if (!BoundSeat::isSeat(owner)) return false;
            CvUnit* unit = controlledUnit(owner, id);
            CvPlot* target = GC.getMap().plotByIndex(destination);
            if (!unit || !redirects(*unit) || unit->getDomainType() != DOMAIN_AIR ||
                unit->plot()->GetPlotIndex() != origin || !target ||
                (target->isCity() ? target->getPlotCity()->GetID() : 0) != city) return false;
            // A carrier is a base as well, or a ship for missiles. Its order names no city.
            // The SDK checks the owner, movement, rebase range, free air slots and CHM's
            // extra rebase rules. Dispatch the same mission as the map click.
            const int mission = CvTypes::getMISSION_REBASE(), x = target->getX(), y = target->getY();
            if (!unit->CanStartMission(mission, x, y)) return false;
            Order order = {0, GC.getGame().getGameTurn(), owner, id, mission, x, y, 0, 0};
            pushMission(order, NULL);
            return unit->plot() == target;
        }

        // Missions which the SDK finishes in one dispatch. Anything absent
        // here still reaches refuseNative. An unknown name matches nothing.
        enum MissionEffect { RELOCATES, SWEEPS, DETONATES, PLUNDERS, SELLS, SPENDS };
        struct SingleMission { const char* type; MissionEffect effect; };
        const SingleMission* singleMission(int mission)
        {
            static const SingleMission missions[] = {
                {"MISSION_PARADROP", RELOCATES}, {"MISSION_AIRLIFT", RELOCATES},
                {"MISSION_CHANGE_ADMIRAL_PORT", RELOCATES}, {"MISSION_AIR_SWEEP", SWEEPS},
                {"MISSION_NUKE", DETONATES},
                {"MISSION_PLUNDER_TRADE_ROUTE", PLUNDERS}, {"MISSION_SELL_EXOTIC_GOODS", SELLS},
                {"MISSION_ONE_SHOT_TOURISM", SPENDS}, {"MISSION_REPAIR_FLEET", SPENDS},
                {"MISSION_BUY_CITY_STATE", SPENDS}};
            if (mission < 0) return NULL;
            for (int i = 0; i < (int)(sizeof(missions) / sizeof(missions[0])); ++i)
                if (GC.getInfoTypeForString(missions[i].type, true) == mission) return &missions[i];
            return NULL;
        }

        void declineProposals(int owner);

        // The panel sends -1,-1 for an action in place. Map targets travel as
        // a plot index. The SDK's own mission check decides eligibility. For a
        // nuclear strike it also refuses a blast on anyone we cannot be at war
        // with. The strike itself declares war on everyone else it hits.
        bool unitMission(int owner, int id, int mission, int origin, int target, bool apply)
        {
            const SingleMission* single = singleMission(mission);
            CvUnit* unit = single ? controlledUnit(owner, id) : NULL;
            if (!unit || !unit->canMove() || unit->plot()->GetPlotIndex() != origin) return false;
            const bool aimed = single->effect == RELOCATES || single->effect == SWEEPS || single->effect == DETONATES;
            CvPlot* goal = aimed ? GC.getMap().plotByIndex(target) : NULL;
            if (aimed ? !goal : target != -1) return false;
            const int x = goal ? goal->getX() : -1, y = goal ? goal->getY() : -1;
            if (!unit->CanStartMission(mission, x, y)) return false;
            // For this mission the SDK check above ignores the destination.
            if (mission == CvTypes::getMISSION_CHANGE_ADMIRAL_PORT() &&
                !unit->canChangeAdmiralPortAt(unit->plot(), x, y)) return false;
            if (!apply) return true;

            CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
            const int moves = unit->getMoves(), goods = unit->getNumExoticGoods();
            const int gold = player.GetTreasury()->GetGoldTimes100();
            const int nukes = GC.getGame().getNukesExploded();
            Order order = {0, GC.getGame().getGameTurn(), owner, id, mission, x, y, 0, 0};
            pushMission(order, NULL);
            declineProposals(owner); // A blast can start a war.
            // Reacquire the actor. A Great Person is spent by the mission, a
            // sweep can be fatal and a ruin can replace the unit that lands on it.
            unit = player.getUnit(id);
            if (!unit || unit->isDelayedDeath()) return true;
            switch (single->effect) {
            case RELOCATES: return unit->plot() == goal;
            // A rendered client can still be showing the combat.
            case SWEEPS: return unit->IsBusy() || unit->getMoves() < moves;
            // The bomb is normally gone already. A script can save it.
            case DETONATES: return GC.getGame().getNukesExploded() > nukes;
            case PLUNDERS: return player.GetTreasury()->GetGoldTimes100() > gold;
            // A sale keeps the ship, its moves and any goods left to sell.
            case SELLS: return unit->getNumExoticGoods() < goods;
            default: return false;
            }
        }

        // Both trade popups bind an idle unit, origin and destination.
        // A home change has no connection type and starts no route.
        const int CHANGE_TRADE_HOME = -1;
        bool tradeMission(int owner, int id, int origin, int destination, int kind)
        {
            if (!BoundSeat::isSeat(owner) || kind < CHANGE_TRADE_HOME || kind >= NUM_TRADE_CONNECTION_TYPES)
                return false;
            CvUnit* unit = controlledUnit(owner, id);
            CvPlot* target = GC.getMap().plotByIndex(destination);
            if (!unit || !redirects(*unit) || unit->plot()->GetPlotIndex() != origin || !target) return false;
            // This checks ownership and the CHM port rule, then spends the unit's moves.
            if (kind == CHANGE_TRADE_HOME) return unit->changeTradeUnitHomeCity(target->getX(), target->getY());
            // Same SDK action as MISSION_ESTABLISH_TRADE_ROUTE. The SDK checks
            // the owner's remaining slots, cities, port, visibility and path.
            return unit->makeTradeRoute(target->getX(), target->getY(), (TradeConnectionType)kind);
        }

        CvUnit* upgradeableUnit(int owner, int id)
        {
            CvUnit* unit = controlledUnit(owner, id);
            // The SDK checks moves, territory, tech, resources and funds.
            return unit && unit->canDoCommand(COMMAND_UPGRADE, -1, -1) ? unit : NULL;
        }

        bool upgradeUnit(int owner, int id, int tile, int item, int price)
        {
            if (!BoundSeat::isSeat(owner)) return false;
            CvUnit* unit = upgradeableUnit(owner, id);
            if (!unit || unit->plot()->GetPlotIndex() != tile || unit->GetUpgradeUnitType() != item ||
                unit->upgradePrice((UnitTypes)item) != price) return false;
            CvPlot* plot = unit->plot();
            ApprovedOrder approval(owner);
            CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseDoCommand(
                (PlayerTypes)owner, id, COMMAND_UPGRADE, -1, -1, false);
            // DoUpgrade converts the unit and marks the original for removal
            // at the end of this frame. Never transfer stats a second time.
            if (!unit->isDelayedDeath()) return false;
            for (int i = 0; i < plot->getNumUnits(); ++i) {
                CvUnit* next = plot->getUnitByIndex(i);
                if (next && next->getOwner() == owner && next->GetID() != id && next->getUnitType() == item &&
                    !next->IsDead() && !next->isDelayedDeath() && !next->getMoves()) return true;
            }
            return false;
        }

        CvUnit* disbandChoice(int owner, int id, Order& choice)
        {
            CvUnit* unit = controlledUnit(owner, id);
            if (!unit || !unit->canDoCommand(COMMAND_DELETE, -1, -1)) return NULL;
            CvPlot* plot = unit->plot();
            const int refund = plot->getOwner() == owner ? unit->GetScrapGold() : 0;
            // The opposing player can issue unrelated orders while this dialog is open.
            Order current = {0, GC.getGame().getGameTurn(), owner, -73, id,
                             unit->getUnitType(), plot->GetPlotIndex(), refund, 0};
            choice = current;
            return unit;
        }

        bool disbandUnit(int owner, int id, int type, int tile, int refund)
        {
            Order current;
            CvUnit* unit = disbandChoice(owner, id, current);
            if (!unit || current.x != type || current.y != tile || current.flags != refund) return false;
            // Only scrap() grants the SDK refund and CHM's city production effect.
            ApprovedOrder approval(owner);
            CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseDoCommand(
                (PlayerTypes)owner, id, COMMAND_DELETE, -1, -1, false);
            return unit->isDelayedDeath();
        }

        // Cancel pops the tail, which can be a build queued behind a chop.
        // A unit out of moves can still cancel its remaining orders.
        CvUnit* cancellable(int owner, int id, int command, int& mission, int& target)
        {
            if (command != COMMAND_CANCEL && command != COMMAND_CANCEL_ALL) return NULL;
            CvUnit* unit = controlledUnit(owner, id);
            if (!unit || Regency::runs(owner) ||
                !unit->canDoCommand((CommandTypes)command, -1, -1)) return NULL;
            const MissionData* last = unit->GetMissionData(unit->GetLengthMissionQueue()-1);
            if (!last) return NULL;
            mission = last->eMissionType;
            if (mission == CvTypes::getMISSION_MOVE_TO() || mission == CvTypes::getMISSION_ROUTE_TO()) {
                CvPlot* goal = GC.getMap().plot(last->iData1, last->iData2);
                if (!goal) return NULL;
                target = goal->GetPlotIndex();
            } else if (mission == CvTypes::getMISSION_BUILD()) target = last->iData1;
            else return NULL;
            return unit;
        }

        bool cancelUnitOrder(int owner, int id, int command, int mission, int target)
        {
            int current, goal;
            CvUnit* unit = cancellable(owner, id, command, current, goal);
            if (!unit || current != mission || goal != target) return false;
            const int remaining = command == COMMAND_CANCEL ? unit->GetLengthMissionQueue()-1 : 0;
            ApprovedOrder approval(owner);
            CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseDoCommand(
                (PlayerTypes)owner, id, (CommandTypes)command, -1, -1, false);
            return unit->GetLengthMissionQueue() == remaining;
        }

        // Shift adds a leg to a unit which has stopped for the turn. The SDK
        // lets a leg attack only on the turn it was pushed. With no movement
        // left, each new leg starts on a later turn and can only be a move.
        // A civilian never attacks, so it can add to its orders at any time.
        CvUnit* queueable(int owner, int id)
        {
            CvUnit* unit = controlledUnit(owner, id);
            if (!unit || unit->IsAutomated() ||
                (unit->canMove() && (unit->IsCombatUnit() || !unit->GetLengthMissionQueue())) ||
                (unit->getDomainType() != DOMAIN_LAND && unit->getDomainType() != DOMAIN_SEA)) return NULL;
            const ActivityTypes activity = unit->GetActivityType();
            if (activity == ACTIVITY_SLEEP || activity == ACTIVITY_HEAL || activity == ACTIVITY_SENTRY ||
                activity == ACTIVITY_INTERCEPT) return NULL;
            // The SDK expects fewer than ten missions after the append.
            const int count = unit->GetLengthMissionQueue();
            if (count > 8) return NULL;
            for (int i = 0; i < count; ++i) {
                const MissionData* leg = unit->GetMissionData(i);
                const bool work = leg->eMissionType == CvTypes::getMISSION_ROUTE_TO() ||
                    (leg->eMissionType == CvTypes::getMISSION_BUILD() &&
                     leg->iData1 != GC.getInfoTypeForString("BUILD_ARCHAEOLOGY_DIG"));
                if ((!work && leg->eMissionType != CvTypes::getMISSION_MOVE_TO()) || leg->iFlags) return NULL;
            }
            return unit;
        }

        CvUnit* restingUnit(int owner, int id)
        {
            CvUnit* unit = controlledUnit(owner, id);
            return unit && !unit->canMove() &&
                (unit->getDomainType() == DOMAIN_LAND || unit->getDomainType() == DOMAIN_SEA) ? unit : NULL;
        }

        // A count of -1 replaces the queue, as a plain click does.
        bool queueMove(int owner, int id, int tile, int count, int target, bool apply)
        {
            const bool replace = count == -1;
            CvUnit* unit = replace ? restingUnit(owner, id) : queueable(owner, id);
            CvPlot* goal = GC.getMap().plotByIndex(target);
            if (!unit || !goal || unit->plot()->GetPlotIndex() != tile ||
                (!replace && unit->GetLengthMissionQueue() != count)) return false;
            // An added leg starts where the queue ends.
            const int mission = CvTypes::getMISSION_MOVE_TO(), x = goal->getX(), y = goal->getY();
            if (!unit->CanStartMission(mission, x, y, replace ? unit->plot() : unit->LastMissionPlot())) return false;
            // As on an ordinary click, an unseen goal is a request to explore.
            if (goal->isVisible(unit->getTeam()) &&
                (!visibleRoutePlot(*goal, *unit) || goal->isVisibleEnemyUnit(unit) ||
                 (goal->isCity() && goal->getOwner() != owner))) return false;
            if (!apply) return true;
            const Order order = {0, GC.getGame().getGameTurn(), owner, id, mission, x, y, 0, replace ? 0 : 1};
            replaying = &order;
            pushMission(order, NULL);
            replaying = NULL;
            return unit->GetLengthMissionQueue() == (replace ? 1 : count + 1);
        }

        // Civ V also queues Route To. Its build buttons ignore Shift.
        bool queueRoute(int owner, int id, int tile, int count, int target, bool apply)
        {
            CvUnit* unit = queueable(owner, id);
            CvPlot* goal = GC.getMap().plotByIndex(target);
            if (!unit || !goal || unit->plot()->GetPlotIndex() != tile || !unit->canBuildRoute() ||
                unit->GetLengthMissionQueue() != count) return false;
            const int mission = CvTypes::getMISSION_ROUTE_TO(), x = goal->getX(), y = goal->getY();
            CvPlot* from = unit->LastMissionPlot();
            if (!unit->CanStartMission(mission, x, y, from) || (goal != from &&
                !GC.GetBuildRouteFinder().GeneratePath(from->getX(), from->getY(), x, y, owner))) return false;
            if (!apply) return true;
            const Order order = {0, GC.getGame().getGameTurn(), owner, id, mission, x, y, 0, 1};
            pushMission(order, NULL);
            return unit->GetLengthMissionQueue() == count + 1;
        }

        // The SDK builds the best road here or steps along its road path. It
        // repeats that at the end of every later turn, like an ordinary build.
        bool routeTo(int owner, int id, int tile, int target, bool apply)
        {
            CvUnit* unit = controlledUnit(owner, id);
            CvPlot* goal = GC.getMap().plotByIndex(target);
            if (!unit || !goal || unit->plot()->GetPlotIndex() != tile || !unit->canBuildRoute()) return false;
            const int mission = CvTypes::getMISSION_ROUTE_TO(), x = goal->getX(), y = goal->getY();
            if (!unit->CanStartMission(mission, x, y) || (goal != unit->plot() &&
                !GC.GetBuildRouteFinder().GeneratePath(unit->getX(), unit->getY(), x, y, owner))) return false;
            if (!apply) return true;
            const Order order = {0, GC.getGame().getGameTurn(), owner, id, mission, x, y, 0, 0};
            pushMission(order, NULL);
            return true;
        }

        // The order only turns automation on or off. Each SDK then moves the
        // unit itself, on this frame and at every later turn opening. A stop
        // names the automation the player saw, so a late one changes nothing.
        // A worker's order also carries the player's own two automation options.
        bool automation(int owner, int id, int tile, int command, int kind, bool apply)
        {
            const bool start = command == COMMAND_AUTOMATE;
            const int options = kind >> 4;
            kind &= 15;
            if (options && (options > 3 || !start || kind != AUTOMATE_BUILD)) return false;
            if ((!start && command != COMMAND_STOP_AUTOMATION) ||
                (kind != AUTOMATE_BUILD && kind != AUTOMATE_EXPLORE)) return false;
            CvUnit* unit = controlledUnit(owner, id);
            if (!unit || unit->plot()->GetPlotIndex() != tile ||
                unit->GetAutomateType() != (start ? NO_AUTOMATE : (AutomateTypes)kind) ||
                !unit->canDoCommand((CommandTypes)command, start ? kind : -1, -1)) return false;
            if (!apply) return true;
            if (start) {
                // A game loaded this turn has rebuilt its route plan, can hold
                // older danger values and has no map of the units to walk
                // around. Refresh all three on every copy.
                CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
                player.UpdateDangerPlots();
                GC.getGame().GetTacticalAnalysisMap()->RefreshDataForNextPlayer(&player, true);
                if (kind == AUTOMATE_BUILD) {
                    player.setOption(PLAYEROPTION_SAFE_AUTOMATION, (options & 1) != 0);
                    player.setOption(PLAYEROPTION_LEAVE_FORESTS, (options & 2) != 0);
                    player.GetBuilderTaskingAI()->Update();
                }
            }
            ApprovedOrder approval(owner);
            CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseDoCommand(
                (PlayerTypes)owner, id, (CommandTypes)command, start ? kind : -1, -1, false);
            return unit->GetAutomateType() == (start ? (AutomateTypes)kind : NO_AUTOMATE);
        }

        // With Alt held, Civ V gives Wake, Cancel, Cancel All and Stop
        // Automation to every unit of the selected unit's type. It has no
        // such rule for the other commands, including starting automation.
        bool sharedCommand(int command)
        {
            return command >= 0 && command < NUM_COMMAND_TYPES && GC.getCommandInfo((CommandTypes)command)->getAll();
        }

        bool commandType(int owner, int id, int tile, int command, bool apply)
        {
            CvUnit* unit = controlledUnit(owner, id);
            if (!sharedCommand(command) || !unit || unit->plot()->GetPlotIndex() != tile ||
                Regency::runs(owner) || !unit->canDoCommand((CommandTypes)command, -1, -1)) return false;
            if (!apply) return true;
            const int queued = unit->GetLengthMissionQueue();
            ApprovedOrder approval(owner);
            CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseDoCommand(
                (PlayerTypes)owner, id, (CommandTypes)command, -1, -1, true);
            if (command == COMMAND_CANCEL) return unit->GetLengthMissionQueue() < queued;
            return !unit->canDoCommand((CommandTypes)command, -1, -1);
        }

        // Wake is a unit command, not a mission. -15 carries the unit ID
        // and the tile on which the local player selected that unit.
        CvUnit* waitingUnit(int owner, int id)
        {
            CvUnit* unit = controlledUnit(owner, id);
            return unit && unit->canDoCommand(COMMAND_WAKE, -1, -1) ? unit : NULL;
        }

        bool wakeUnit(const Order& order)
        {
            CvUnit* unit = waitingUnit(order.owner, order.mission);
            if (!unit || order.flags || unit->getX() != order.x || unit->getY() != order.y) return false;
            ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
            ApprovedOrder approval(order.owner);
            handler->ResponseDoCommand((PlayerTypes)order.owner, order.mission, COMMAND_WAKE, -1, -1, false);
            return unit->GetActivityType() == ACTIVITY_AWAKE;
        }
    }

    bool confirmDisband(CvUnit* selected)
    {
        if (!liveInput()) return true;
        pendingDisband.unit = 0;
        if (selected && selected->getOwner() == liveSeat &&
            disbandChoice(liveSeat, selected->GetID(), pendingDisband)) return true;
        orderNotice(liveSeat, "unavailable");
        return false;
    }

    bool holdCommand(int owner, int id, int command, int a, int b, bool alt)
    {
        if (!liveInput()) return false;
        if (command == COMMAND_DELETE) {
            Order current = {};
            const bool confirmed = owner == liveSeat && a == -1 && b == -1 &&
                disbandChoice(owner, id, current) && !memcmp(&current, &pendingDisband, sizeof(Order));
            pendingDisband.unit = 0;
            if (confirmed) submitChoice(owner, -73, id, current.x, current.y, current.flags);
            else orderNotice(owner, "unavailable");
            return true;
        }
        const bool cancel = command == COMMAND_CANCEL || command == COMMAND_CANCEL_ALL;
        if (!(alt && sharedCommand(command)) && !cancel && command != COMMAND_AUTOMATE && command != COMMAND_STOP_AUTOMATION &&
            command != COMMAND_GIFT && command != COMMAND_WAKE && command != COMMAND_PROMOTION && command != COMMAND_UPGRADE)
            return false;
        const Order asked = {UNIT_COMMAND, turn, owner, id, command, a, b, alt ? 1 : 0, 0};
        if (takeInput(asked) != SEND) return true;
        const Taken mark;
        if (alt && sharedCommand(command)) {
            CvUnit* unit = owner == liveSeat ? controlledUnit(owner, id) : NULL;
            const int tile = unit ? unit->plot()->GetPlotIndex() : -1;
            if (a == -1 && b == -1 && commandType(owner, id, tile, command, false))
                submitChoice(owner, -91, id, tile, command, 0);
            else orderNotice(owner, "unavailable");
            return true;
        }
        if (command == COMMAND_AUTOMATE || command == COMMAND_STOP_AUTOMATION) {
            CvUnit* unit = owner == liveSeat ? controlledUnit(owner, id) : NULL;
            const int tile = unit ? unit->plot()->GetPlotIndex() : -1;
            int kind = command == COMMAND_AUTOMATE ? a : unit ? unit->GetAutomateType() : NO_AUTOMATE;
            if (command == COMMAND_AUTOMATE && kind == AUTOMATE_BUILD)
                kind |= (gDLL->getPlayerOption(PLAYEROPTION_SAFE_AUTOMATION_HASH) ? 16 : 0) |
                        (gDLL->getPlayerOption(PLAYEROPTION_LEAVE_FORESTS_HASH) ? 32 : 0);
            if (b == -1 && automation(owner, id, tile, command, kind, false))
                submitChoice(owner, -81, id, tile, command, kind);
            else orderNotice(owner, "unavailable");
            return true;
        }
        if (command == COMMAND_GIFT) {
            CvUnit* unit = owner == liveSeat ? controlledUnit(owner, id) : NULL;
            const int type = unit ? unit->getUnitType() : -1, tile = unit ? unit->plot()->GetPlotIndex() : -1;
            const int receiver = unit ? unit->plot()->getOwner() : -1;
            if (a == -1 && b == -1 && !alt && presentUnit(owner, id, type, tile, receiver, false))
                submitChoice(owner, -112, id, type, tile, receiver);
            else orderNotice(owner, "unavailable");
            return true;
        }
        if (owner != liveSeat || b != -1) {
            orderNotice(owner, "unsupported");
            return true;
        }
        if (cancel) {
            int mission, target;
            if (a == -1 && cancellable(owner, id, command, mission, target)) {
                submitChoice(owner, -72, id, command, mission, target);
                return true;
            }
            // A right click released on the unit's own tile also sends Cancel
            // All. With nothing queued there is no refused order to report.
            CvUnit* unit = GET_PLAYER((PlayerTypes)owner).getUnit(id);
            if (!unit || !unit->GetLengthMissionQueue()) return true;
        } else if (command == COMMAND_PROMOTION) {
            if (promotion(owner, id, a, false)) {
                submitChoice(owner, -20, id, a, 0, 0);
                return true;
            }
        } else if (command == COMMAND_UPGRADE && a == -1) {
            CvUnit* unit = upgradeableUnit(owner, id);
            if (unit) {
                const UnitTypes item = unit->GetUpgradeUnitType();
                submitChoice(owner, -31, id, unit->plot()->GetPlotIndex(), item, unit->upgradePrice(item));
                return true;
            }
        } else if (a == -1) {
            CvUnit* unit = waitingUnit(owner, id);
            if (unit) {
                submitChoice(owner, -15, id, unit->getX(), unit->getY(), 0);
                return true;
            }
        }
        orderNotice(owner, "unavailable");
        return true;
    }

    int spaceshipOrder(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1), id = luaL_checkint(L, 2), tile = luaL_checkint(L, 3);
        const int project = luaL_checkint(L, 4), previous = luaL_checkint(L, 5);
        lua_pushboolean(L, isReferee() && !liveInput() && assemblePart(owner, id, tile, project, previous));
        return 1;
    }

    int scientistDue(lua_State* L)
    {
        const PlayerTypes owner = GC.getGame().getActivePlayer();
        if (!BoundSeat::isSeat(owner)) return 0;
        const ChmEffects::Owned* effect = GC.getGame().GetChmEffects().Find(owner, 66);
        if (!effect || effect->target < 0) return 0;
        lua_pushinteger(L, effect->target);
        return 1;
    }

    // Only the disposable test host preparing a new save can grant a card: P06, or the one named.
    int scientistFixture(lua_State* L)
    {
        if (!getenv("CHM_TEST_PEER") || !getenv("CHM_TEST_P06_FIXTURE") || (!isReferee() && !getenv("CHM_TEST_PICKS")) ||
            liveInput() || GC.getGame().getGameTurn() != 0) return 0;
        ChmEngine& chm = GC.getGame().GetChmEngine();
        const int card = luaL_optint(L, 1, 66), round = luaL_optint(L, 2, 5);
        bool granted = true;
        for (int i = 0; BoundSeat::isSeat(i); ++i) granted = chm.receive(i, 1174, card, round, i, 0) && granted;
        lua_pushboolean(L, granted);
        return 1;
    }

    int stanceOrder(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1), id = luaL_checkint(L, 2), mission = luaL_checkint(L, 3);
        const int x = luaL_checkint(L, 4), y = luaL_checkint(L, 5);
        const bool wake = mission == -15;
        Order order = {0, GC.getGame().getGameTurn(), owner, wake ? -15 : id, wake ? id : mission, x, y, 0, 0};
        lua_pushboolean(L, isReferee() && !liveInput() && BoundSeat::isSeat(owner) &&
            (wake ? wakeUnit(order) : posture(mission) && applyUnitAction(order, true)));
        return 1;
    }

    // Keep changes to owned tiles visible after their workers leave.
    int workerPlots(lua_State* L)
    {
        CvPlayer& player = GET_PLAYER(GC.getGame().getActivePlayer());
        const CvPlotsVector& plots = player.GetPlots();
        lua_createtable(L, 0, 0);
        for (unsigned int i = 0; i < plots.size(); ++i) {
            if (plots[i] < 0) continue;
            CvPlot* plot = GC.getMap().plotByIndex(plots[i]);
            if (!plot || plot->getOwner() != player.GetID()) continue;
            const bool visible = plot->getFeatureType() != NO_FEATURE || plot->getImprovementType() != NO_IMPROVEMENT ||
                plot->getRouteType() != NO_ROUTE || plot->getResourceType(player.getTeam()) != NO_RESOURCE;
            if (!visible && !plot->getAnyBuildProgress()) continue;

            // An interrupted job retains progress even without a worker or mission.
            lua_createtable(L, 0, 0);
            int size = 0;
            if (plot->getAnyBuildProgress()) {
                for (int item = 0; item < GC.getNumBuildInfos(); ++item) {
                    const int progress = plot->getBuildProgress((BuildTypes)item);
                    if (progress <= 0) continue;
                    lua_pushinteger(L, item);
                    lua_rawseti(L, -2, ++size);
                    lua_pushinteger(L, progress);
                    lua_rawseti(L, -2, ++size);
                }
            }
            if (visible || size) lua_rawseti(L, -2, plots[i]);
            else lua_pop(L, 1);
        }
        return 1;
    }

    bool stableArtifacts()
    {
        return BoundSeat::active() || isReferee();
    }

    // A rival can take the digger while the owner is choosing. Remove only
    // that site. Resolving a choice here could consume a different digger.
    void abandonDig(CvUnit& unit)
    {
        const PlayerTypes owner = unit.getOwner();
        if (!BoundSeat::isSeat(owner) || (!BoundSeat::active() && !isReferee())) return;
        CvPlayer& player = GET_PLAYER(owner);
        CvPlot* plot = unit.plot();
        const int pending = player.GetNumArchaeologyChoices();
        if (!plot || pending <= 0 || !player.GetCulture()->HasDigCompleteHere(plot)) return;
        player.GetCulture()->RemoveDigCompletePlot(plot);
        player.SetNumArchaeologyChoices(pending - 1);

        if (!BoundSeat::active() || owner != BoundSeat::settings().seat ||
            owner != GC.getGame().getActivePlayer()) return;
        ICvEngineScriptSystem1* scripts = gDLL->GetScriptSystem();
        if (!scripts) return;
        CvLuaArgsHandle args;
        args->Push(plot->GetPlotIndex());
        bool handled = false;
        LuaSupport::CallHook(scripts, "ChmProbeDigLost", args.get(), handled);
    }

    // BNW saves completed plots in order and consumes the nearest Archaeologist.
    // Bind the confirmation to the same plot and unit that the player saw.
    static bool archaeology(int owner, int id, int tile, int choice)
    {
        if (!BoundSeat::isSeat(owner)) return false;
        const PlayerTypes seat = (PlayerTypes)owner;
        CvPlayer& player = GET_PLAYER(seat);
        const int before = player.GetNumArchaeologyChoices();
        if (before <= 0 || !player.isAlive() || !player.isHuman() || !player.isTurnActive() ||
            player.isEndTurn() || TurnGate::closed(owner) || Regency::runs(owner)) return false;
        CvPlayerCulture* culture = player.GetCulture();
        CvPlot* plot = NULL;
        CvUnit* actor = culture->GetNextDigCompleteArchaeologist(&plot);
        if (!actor || actor->GetID() != id || actor->getOwner() != seat || actor->isDelayedDeath() ||
            !plot || plot->GetPlotIndex() != tile || actor->plot() != plot) return false;
        const CvArchaeologyData& site = plot->GetArchaeologicalRecord();
        if (plot->HasWrittenArtifact()) {
            if (choice != ARCHAEOLOGY_CULTURE_BOOST &&
                (choice != ARCHAEOLOGY_ARTIFACT_WRITING || site.m_eWork == NO_GREAT_WORK ||
                 !culture->HasAvailableGreatWorkSlot(CvTypes::getGREAT_WORK_SLOT_LITERATURE()))) return false;
        } else if (choice != ARCHAEOLOGY_LANDMARK) {
            if (choice != ARCHAEOLOGY_ARTIFACT_PLAYER1 && choice != ARCHAEOLOGY_ARTIFACT_PLAYER2) return false;
            if (choice == ARCHAEOLOGY_ARTIFACT_PLAYER2 &&
                (site.m_ePlayer2 == NO_PLAYER || site.m_eArtifactType == CvTypes::getARTIFACT_ANCIENT_RUIN() ||
                 site.m_eArtifactType == CvTypes::getARTIFACT_BARBARIAN_CAMP())) return false;
            if (!culture->HasAvailableGreatWorkSlot(CvTypes::getGREAT_WORK_SLOT_ART_ARTIFACT())) return false;
        }

        ApprovedOrder approved(owner);
        ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
        static_cast<ICvNetMessageHandler3*>(handler)->ResponseArchaeologyChoice(seat, (ArchaeologyChoiceType)choice);
        return player.GetNumArchaeologyChoices() == before - 1 && !culture->HasDigCompleteHere(plot);
    }

    int submitArchaeology(lua_State* L)
    {
        if (BoundSeat::active() && liveInput()) {
            const int tile = luaL_checkint(L, 1), choice = luaL_checkint(L, 2);
            CvPlot* plot = NULL;
            CvUnit* actor = GET_PLAYER((PlayerTypes)liveSeat).GetCulture()->GetNextDigCompleteArchaeologist(&plot);
            if (actor && plot && plot->GetPlotIndex() == tile)
                submitChoice(liveSeat, -55, actor->GetID(), tile, choice, 0);
            else orderNotice(liveSeat, "unavailable");
        }
        return 0;
    }

    static CvUnit* firstUnitChoice(int owner, int kind)
    {
        if (!BoundSeat::isSeat(owner)) return NULL;
        CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
        int i;
        for (CvUnit* unit = player.firstUnit(&i); unit; unit = player.nextUnit(&i)) {
            if (!unit->isDelayedDeath() && unit->ChmUnitChoice() != -1 &&
                (kind == -1 || unit->ChmUnitChoice() == kind)) return unit;
        }
        return NULL;
    }

    int pendingUnitChoice(lua_State* L)
    {
        CvUnit* unit = firstUnitChoice(luaL_checkint(L, 1), luaL_optint(L, 2, -1));
        if (!unit) return 0;
        lua_pushinteger(L, unit->GetID());
        lua_pushinteger(L, unit->ChmChoiceTarget());
        return 2;
    }

    bool showUnitChoice(bool show)
    {
        const PlayerTypes seat = GC.getGame().getActivePlayer();
        CvUnit* unit = firstUnitChoice(seat, -1);
        if (!unit) return false;
        if (show) {
            const bool rescue = unit->ChmUnitChoice() == BUTTONPOPUP_RETURN_CIVILIAN;
            int data[5] = {seat, rescue ? unit->ChmChoiceTarget() : unit->GetID(),
                           rescue ? unit->GetID() : 0, 0, NO_PLAYER};
            bool options[2] = {false, false};
            GC.GetEngineUserInterface()->AddPopup((ButtonPopupTypes)unit->ChmUnitChoice(),
                POPUP_PARAM_INT_ARRAY(data), POPUP_PARAM_BOOL_ARRAY(options));
        }
        return true;
    }

    static bool unitChoice(int owner, int kind, int id, int target, int choice)
    {
        const PlayerTypes seat = (PlayerTypes)owner;
        CvPlayer& player = GET_PLAYER(seat);
        if (id < 0 || !player.isHuman() || !player.isTurnActive() || player.isEndTurn() ||
            TurnGate::closed(owner)) return false;
        CvUnit* unit = player.getUnit(id);
        if (!unit || unit->GetID() != id || unit->getOwner() != seat || unit->isDelayedDeath() ||
            unit->ChmUnitChoice() != kind || unit->ChmChoiceTarget() != target || !unit->plot()) return false;
        CvPlot* plot = unit->plot();
        if (kind == BUTTONPOPUP_CHOOSE_GOODY_HUT_REWARD) {
            if (plot->GetPlotIndex() != target) return false;
            CvHandicapInfo& handicap = player.getHandicapInfo();
            int i = 0;
            while (i < handicap.getNumGoodies() && handicap.getGoodies(i) != choice) ++i;
            if (i == handicap.getNumGoodies() || !player.canReceiveGoody(plot, (GoodyTypes)choice, unit))
                return false;
        } else {
            if (unit->GetOriginalOwner() != target || target == owner || (choice != 0 && choice != 1))
                return false;
            const CvPlayer& original = GET_PLAYER((PlayerTypes)target);
            if (choice && (!original.isAlive() || GET_TEAM(original.getTeam()).isAtWar(player.getTeam()) ||
                           !GET_TEAM(original.getTeam()).isHasMet(player.getTeam()))) return false;
            if (!choice && unit->getCaptureUnitType(player.getCivilizationType()) == NO_UNIT) return false;
        }

        // Either handler can replace the unit. Consume this decision first.
        unit->SetChmUnitChoice(-1, -1);
        ApprovedOrder approval(owner);
        ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
        if (kind == BUTTONPOPUP_CHOOSE_GOODY_HUT_REWARD)
            static_cast<ICvNetMessageHandler3*>(handler)->ResponseGoodyChoice(
                seat, plot->getX(), plot->getY(), (GoodyTypes)choice, id);
        else
            handler->ResponseReturnCivilian(seat, (PlayerTypes)target, id, choice != 0);
        return true;
    }

    int submitGoody(lua_State* L)
    {
        lua_pushboolean(L, BoundSeat::active() && liveInput() &&
            submitChoice(liveSeat, -70, luaL_checkint(L, 1), luaL_checkint(L, 2), luaL_checkint(L, 3), 0));
        return 1;
    }

    int submitReturnCivilian(lua_State* L)
    {
        if (BoundSeat::active() && liveInput())
            submitChoice(liveSeat, -71, luaL_checkint(L, 1), luaL_checkint(L, 2), luaL_checkint(L, 3), 0);
        lua_pushboolean(L, BoundSeat::active());
        return 1;
    }

    int buildOrder(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1), id = luaL_checkint(L, 2), item = luaL_checkint(L, 3);
        const int x = luaL_checkint(L, 4), y = luaL_checkint(L, 5);
        const int mission = lua_toboolean(L, 6) ? CvTypes::getMISSION_PILLAGE() : CvTypes::getMISSION_BUILD();
        Order order = {0, GC.getGame().getGameTurn(), owner, id, mission, x, y, item, 0};
        lua_pushboolean(L, isReferee() && !liveInput() && BoundSeat::isSeat(owner) && id >= 0 &&
            applyUnitAction(order, true));
        return 1;
    }

    int submitUnitGift(lua_State* L)
    {
        if (!BoundSeat::active()) return 0;
        const int owner = luaL_checkint(L, 1), minor = luaL_checkint(L, 2), id = luaL_checkint(L, 3);
        CvUnit* unit = liveInput() && owner == liveSeat ? giftUnit(owner, minor, id) : NULL;
        if (unit) submitChoice(owner, -67, minor, id, unit->getUnitType(), unit->plot()->GetPlotIndex());
        else orderNotice(liveSeat, "unavailable");
        lua_pushboolean(L, true);
        return 1;
    }
