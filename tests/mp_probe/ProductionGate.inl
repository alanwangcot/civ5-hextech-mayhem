// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// Game.CityPushOrder calls its last two flags Shift and Ctrl. They mean
// clear existing orders and insert at the back, respectively. EUI maps its
// ordinary click to append, and stock BNW uses a separate add-to-queue mode.
    namespace
    {
        // EUI's Alt click also asks Civ V to build the item again each time it is finished.
        enum ProductionMode { InitialOrder, ReplaceQueue, AppendOrder, PrependOrder, RepeatOrder };

        bool managesCity(CvCity* city, int owner, bool allowPuppet = false)
        {
            // A city that is being razed still builds, and Civ V asks for its next item before End Turn.
            if (!city || city->getOwner() != owner || (!allowPuppet && city->IsPuppet()) ||
                city->IsIgnoreCityForHappiness()) return false;
            const CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
            return player.isHuman() && player.isTurnActive() && !player.isEndTurn() &&
                   !TurnGate::closed(owner);
        }

        bool production(CvCity* city, int owner, int kind, int item, int mode, bool apply)
        {
            const bool repeat = (mode & RepeatOrder) != 0;
            mode &= ~RepeatOrder;
            if (!managesCity(city, owner) || item < 0 || mode < InitialOrder || mode > PrependOrder) return false;
            const int count = city->getOrderQueueLength();
            if ((mode == InitialOrder) != (count == 0)) return false;
            if (mode == ReplaceQueue && count == 1) {
                const OrderData* front = city->getOrderFromQueue(0);
                if (front->eOrderType == kind && front->iData1 == item && front->bSave == repeat) return false;
            }
            // The native replacement clears first. Validate the whole request
            // against the untouched city, including CHM's military drill rule.
            if (kind == ORDER_TRAIN) {
                if (item >= GC.getNumUnitInfos() || !city->canTrain((UnitTypes)item)) return false;
            } else if (kind == ORDER_CONSTRUCT) {
                if (item >= GC.getNumBuildingInfos() || !city->canConstruct((BuildingTypes)item)) return false;
            } else if (kind == ORDER_CREATE) {
                if (item >= GC.getNumProjectInfos() || !city->canCreate((ProjectTypes)item)) return false;
            } else if (kind == ORDER_MAINTAIN) {
                // The SDK starts and stops conversion when the queue head
                // changes. Starting a process never pays a turn's income.
                if (item >= GC.getNumProcessInfos() || !city->canMaintain((ProcessTypes)item)) return false;
            } else return false;
            if (!ChmCities::MayProduce(*city, kind, item)) return false;
            if (!apply) return true;
            CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
            ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
            ApprovedOrder approval(owner);
            handler->ResponseCityPushOrder((PlayerTypes)owner, city->GetID(), (OrderTypes)kind,
                                           item, repeat, mode == ReplaceQueue, mode != PrependOrder);
            if (city->getOrderQueueLength() != (mode == ReplaceQueue ? 1 : count+1)) return false;
            // Civ V drops the answered question with its next frame. The
            // server's game may have none before End Turn is checked.
            if (CvNotifications* notices = player.GetNotifications()) notices->Update();
            const OrderData* added = city->getOrderFromQueue(mode == AppendOrder ? count : 0);
            return added && added->eOrderType == kind && added->iData1 == item;
        }

        bool cityOrder(int owner, int id, int kind, int item, int mode, bool apply)
        {
            if (!BoundSeat::isSeat(owner) || id < 0) return false;
            CvCity* city = GET_PLAYER((PlayerTypes)owner).getCity(id);
            return city && city->GetID() == id && production(city, owner, kind, item, mode, apply);
        }

        // A stock arrow swaps adjacent items. EUI exchanges both ends of
        // a drag using two runs of the same adjacent SDK operations.
        bool editQueue(int owner, int id, int index, int other, bool apply)
        {
            if (!BoundSeat::isSeat(owner) || id < 0) return false;
            CvCity* city = GET_PLAYER((PlayerTypes)owner).getCity(id);
            if (!managesCity(city, owner) || city->GetID() != id) return false;
            const int count = city->getOrderQueueLength();
            if (index < 0 || index >= count || (other != -1 && (other <= index || other >= count))) return false;
            if (!apply) return true;
            ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
            if (other == -1) {
                ApprovedOrder approval(owner);
                handler->ResponseCityPopOrder((PlayerTypes)owner, id, index);
                if (city->getOrderQueueLength() != count-1) return false;
                // ResponseCityPopOrder omits the SDK's bChoose flag. The
                // owner needs a real prompt only after the final job is gone.
                if (count == 1) city->chooseProduction();
                return true;
            }
            for (int i = index; i < other; ++i) {
                ApprovedOrder approval(owner);
                handler->ResponseCitySwapOrder((PlayerTypes)owner, id, i);
            }
            for (int i = other-2; i >= index; --i) {
                ApprovedOrder approval(owner);
                handler->ResponseCitySwapOrder((PlayerTypes)owner, id, i);
            }
            return true;
        }

        bool applyQueue(const Order& order)
        {
            if (order.flags || !editQueue(order.owner, order.mission, order.x, order.y, true)) return false;
            resolved = true;
            resultCount = 0;
            return true;
        }

        bool applyProduction(const Order& order)
        {
            if (!cityOrder(order.owner, order.x, order.mission, order.y, order.flags, true)) return false;
            resolved = true;
            resultCount = 0;
            return true;
        }
    }

    bool holdProduction(CvCity* city, int kind, int item, bool alt, bool shift, bool ctrl)
    {
        if (!liveInput()) return false;
        const Order asked = {CITY_PRODUCTION, turn, liveSeat, city->GetID(), kind, item,
                             (alt ? 1 : 0) | (shift ? 2 : 0) | (ctrl ? 4 : 0), 0, 0};
        if (takeInput(asked) != SEND) return true;
        const Taken mark;
        const OrderData* front = city->headOrderQueueNode();
        const int mode = !front ? InitialOrder : shift ? ReplaceQueue : ctrl ? AppendOrder : PrependOrder;
        if (production(city, liveSeat, kind, item, alt ? mode | RepeatOrder : mode, false))
            submitChoice(liveSeat, -3, kind, city->GetID(), item, alt ? mode | RepeatOrder : mode);
        // Choosing the only item in the queue again changes nothing.
        else if (mode == ReplaceQueue && city->getOrderQueueLength() == 1 && front->eOrderType == kind && front->iData1 == item)
            inputClosed(liveSeat);
        else orderNotice(liveSeat, "unavailable");
        return true;
    }

    // Whether Civ V asked for production in this city. It does not ask in a
    // city that a deal or a stopped raze left without any until the next turn.
    int productionPending(lua_State* L)
    {
        CvCity* city = CvLuaCity::GetInstance(L, 1);
        const CvNotifications* notices = GET_PLAYER(city->getOwner()).GetNotifications();
        lua_pushboolean(L, !city->getOrderQueueLength() && notices &&
            notices->ChmPendingNotice(NOTIFICATION_PRODUCTION, city->getX(), city->getY()));
        return 1;
    }

    int submitQueue(lua_State* L)
    {
        const bool live = liveInput();
        if (live) {
            CvCity* city = CvLuaCity::GetInstance(L, 1);
            const int index = luaL_checkint(L, 2), other = luaL_optint(L, 3, -1);
            if (city && city->getOwner() == liveSeat && editQueue(liveSeat, city->GetID(), index, other, false))
                submitChoice(liveSeat, -17, city->GetID(), index, other, 0);
            else orderNotice(liveSeat, "unavailable");
        }
        lua_pushboolean(L, live);
        return 1;
    }

    int queueOrder(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1), id = luaL_checkint(L, 2);
        const int index = luaL_checkint(L, 3), other = luaL_optint(L, 4, -1);
        lua_pushboolean(L, isReferee() && !liveInput() && editQueue(owner, id, index, other, true));
        return 1;
    }

    int productionOrder(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1), id = luaL_checkint(L, 2), kind = luaL_checkint(L, 3);
        const int item = luaL_checkint(L, 4), mode = luaL_checkint(L, 5);
        const bool apply = lua_toboolean(L, 6) != 0;
        lua_pushboolean(L, (!apply || !liveInput()) && cityOrder(owner, id, kind, item, mode, apply));
        return 1;
    }
