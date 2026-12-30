// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
    namespace
    {
        enum CitizenAction { Focus, AvoidGrowth, WorkPlot, UnworkPlot, ResetPlots, Manual, Assign, Remove, Sell, TakePlot, TakeAndFill };

        // EUI lets a city choose its tiles again after most orders in its city screen.
        void chooseTiles(int owner, int id)
        {
            ApprovedOrder approval(owner);
            CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseUpdateCityCitizens((PlayerTypes)owner, id);
        }

        bool changeCitizens(int owner, int id, int action, int item, bool fill, bool apply)
        {
            if (fill && (action < Assign || action > Sell)) return false;
            if (!BoundSeat::isSeat(owner) || id < 0) return false;
            CvCity* city = GET_PLAYER((PlayerTypes)owner).getCity(id);
            if (!managesCity(city, owner) || city->GetID() != id) return false;
            CvCityCitizens* people = city->GetCityCitizens();
            CvPlot* plot = NULL;
            if (action >= Manual && action <= Sell) {
                if (Regency::runs(owner)) return false;
                ICvNetMessageHandler1* net = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
                if (action == Manual) {
                    if ((item != 0 && item != 1) || people->IsNoAutoAssignSpecialists() == (item != 0)) return false;
                    if (!apply) return true;
                    ApprovedOrder approval(owner);
                    net->ResponseCityDoTask((PlayerTypes)owner, id, TASK_NO_AUTO_ASSIGN_SPECIALISTS,
                                            -1, -1, item != 0, false, false, false);
                    return true;
                }
                if (item < 0 || item >= GC.getNumBuildingInfos()) return false;
                const BuildingTypes building = (BuildingTypes)item;
                CvBuildingEntry* info = GC.getBuildingInfo(building);
                CvCityBuildings* buildings = city->GetCityBuildings();
                if (!info || !buildings->GetNumBuilding(building)) return false;
                if (action == Sell) {
                    if (!buildings->IsBuildingSellable(*info)) return false;
                    if (!apply) return true;
                    ApprovedOrder approval(owner);
                    net->ResponseSellBuilding((PlayerTypes)owner, id, building);
                    if (fill) chooseTiles(owner, id);
                    return true;
                }
                if (info->GetSpecialistType() < 0 || (action == Assign ? !people->IsCanAddSpecialistToBuilding(building)
                        : !people->GetNumSpecialistsInBuilding(building))) return false;
                if (!apply) return true;
                // One click switches to manual control and changes the slot together.
                // An approval covers a single native call, so each has its own.
                if (!people->IsNoAutoAssignSpecialists()) {
                    ApprovedOrder approval(owner);
                    net->ResponseCityDoTask((PlayerTypes)owner, id, TASK_NO_AUTO_ASSIGN_SPECIALISTS,
                                            -1, -1, true, false, false, false);
                }
                ApprovedOrder approval(owner);
                net->ResponseCityDoTask((PlayerTypes)owner, id, action == Assign ? TASK_ADD_SPECIALIST : TASK_REMOVE_SPECIALIST,
                                        info->GetSpecialistType(), item, false, false, false, false);
                if (fill) chooseTiles(owner, id);
                return true;
            }
            if (action == Focus) {
                // Balanced, the normal human focus buttons and Faith. The
                // two growth combinations in the SDK are for the AI.
                if ((item != CITY_AI_FOCUS_TYPE_FAITH &&
                     (item < NO_CITY_AI_FOCUS_TYPE || item > CITY_AI_FOCUS_TYPE_CULTURE)) ||
                    people->GetFocusType() == item) return false;
            } else if (action == AvoidGrowth) {
                if ((item != 0 && item != 1) || people->IsForcedAvoidGrowth() == (item != 0)) return false;
            } else if (action == ResetPlots) {
                // Even without a locked tile the city chooses its tiles again, as after buying one.
                if (item != CITY_HOME_PLOT) return false;
            } else if (action == WorkPlot || action == UnworkPlot) {
                if (item <= CITY_HOME_PLOT || item >= NUM_CITY_PLOTS) return false;
                plot = people->GetCityPlotFromIndex(item);
                // DoAlterWorkingPlot also changes a neighbouring city's plot
                // override if IsCanWork fails. This action only assigns workers.
                if (!plot || plot->isCity() || plot->getOwner() != owner || !people->IsCanWork(plot) ||
                    people->IsWorkingPlot(plot) != (action == UnworkPlot)) return false;
                if (action == WorkPlot && people->GetNumUnassignedCitizens() == city->getPopulation()) return false;
            } else if (action == TakePlot || action == TakeAndFill) {
                // Hand over a tile of the player's own that another of their cities works or could work.
                if (item <= CITY_HOME_PLOT || item >= NUM_CITY_PLOTS) return false;
                plot = people->GetCityPlotFromIndex(item);
                if (!plot || plot->isCity() || plot->getOwner() != owner || plot->getWorkingCity() == city) return false;
                // Civ V keeps a tile that was handed to a puppet.
                const CvCity* chosen = plot->getWorkingCityOverride();
                if (chosen && chosen->IsPuppet()) return false;
            } else return false;
            if (!apply) return true;
            ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
            ApprovedOrder approval(owner);
            if (action == Focus) {
                handler->ResponseSetCityAIFocus((PlayerTypes)owner, id, (CityAIFocusTypes)item);
                return people->GetFocusType() == item;
            }
            if (action == AvoidGrowth) {
                handler->ResponseSetCityAvoidGrowth((PlayerTypes)owner, id, item != 0);
                return people->IsForcedAvoidGrowth() == (item != 0);
            }
            handler->ResponseCityDoTask((PlayerTypes)owner, id, TASK_CHANGE_WORKING_PLOT, item, -1,
                                        false, false, false, false);
            if (action == TakePlot || action == TakeAndFill) {
                // Civ V's own screen waits for a second click.
                if (action == TakeAndFill) chooseTiles(owner, id);
                return plot->getWorkingCity() == city;
            }
            if (action == ResetPlots) return true;
            // With more locked tiles than workers, Civ V drops the worst lock. That can be this tile's.
            return people->IsWorkingPlot(plot) == (action == WorkPlot);
        }

        bool applyCitizen(const Order& order)
        {
            if ((order.flags & ~1) || !changeCitizens(order.owner, order.mission, order.x, order.y, order.flags != 0, true))
                return false;
            resolved = true;
            resultCount = 0;
            return true;
        }
    }

    static void sendCitizens(CvCity& city, int action, int item, bool refill)
    {
        if (changeCitizens(liveSeat, city.GetID(), action, item, refill, false))
            submitChoice(liveSeat, -19, city.GetID(), action, item, refill);
        else if (action == WorkPlot || action == UnworkPlot || action >= Assign)
            orderNotice(liveSeat, "unavailable");
        // Clicking the current focus changes nothing.
        else inputClosed(liveSeat);
    }

    int submitCitizen(lua_State* L)
    {
        const bool live = liveInput();
        if (live) {
            CvCity* city = CvLuaCity::GetInstance(L, 1);
            int action = luaL_checkint(L, 2);
            const int item = luaL_checkint(L, 3);
            const bool refill = lua_toboolean(L, 4) != 0;
            if (city && city->getOwner() == liveSeat) {
                // A tile click is a native toggle. Send an explicit action
                // so a stale command cannot reverse the intended selection.
                const bool fill = action == TakeAndFill;
                if (fill) action = WorkPlot;
                if (action == WorkPlot) {
                    if (item >= CITY_HOME_PLOT && item < NUM_CITY_PLOTS) {
                        CvCityCitizens* people = city->GetCityCitizens();
                        CvPlot* plot = people->GetCityPlotFromIndex(item);
                        if (item == CITY_HOME_PLOT) action = ResetPlots;
                        else if (plot && people->IsWorkingPlot(plot)) action = UnworkPlot;
                        else if (plot && plot->getWorkingCity() != city) action = fill ? TakeAndFill : TakePlot;
                    }
                    sendCitizens(*city, action, item, refill);
                } else {
                    // Any other click names what it wants. The order before it can still make that a change.
                    const Order asked = {CITY_CITIZENS, turn, liveSeat, city->GetID(), action, item, refill ? 1 : 0, 0, 0};
                    if (takeInput(asked) == SEND) {
                        const Taken mark;
                        sendCitizens(*city, action, item, refill);
                    }
                }
            }
        }
        lua_pushboolean(L, live);
        return 1;
    }

    int citizenOrder(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1), id = luaL_checkint(L, 2);
        const int action = luaL_checkint(L, 3), item = luaL_checkint(L, 4);
        lua_pushboolean(L, isReferee() && !liveInput() &&
                        changeCitizens(owner, id, action, item, lua_toboolean(L, 5) != 0, true));
        return 1;
    }
