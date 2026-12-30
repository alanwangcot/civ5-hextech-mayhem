// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
namespace
{
    // Slot coordinates must also identify an empty slot. Use the map and
    // building-class table as strides, independent of the popup's sort order.
    int workPosition(lua_State* L, CvPlayer& player, int arg)
    {
        const int id = luaL_checkint(L, arg), kind = luaL_checkint(L, arg+1), slot = luaL_checkint(L, arg+2);
        const int classes = GC.getNumBuildingClassInfos();
        if (id < 0 || kind < 0 || kind >= classes || slot < 0) return -1;
        CvCity* city = player.getCity(id);
        if (!city || city->GetID() != id || city->getOwner() != player.GetID()) return -1;
        const __int64 key = city->plot()->GetPlotIndex() +
            GC.getMap().numPlots() * (kind + (__int64)classes * slot);
        return key <= INT_MAX ? (int)key : -1;
    }

    struct WorkSlot
    {
        CvCity* city;
        BuildingClassTypes building;
        int index;
        GreatWorkSlotType type;

        int work() const { return city->GetCityBuildings()->GetBuildingGreatWork(building, index); }

        bool read(CvPlayer& player, int key, int previous)
        {
            if (key < 0 || previous < -1) return false;
            const int plots = GC.getMap().numPlots(), classes = GC.getNumBuildingClassInfos();
            city = GC.getMap().plotByIndex(key % plots)->getPlotCity();
            if (!city || city->getOwner() != player.GetID()) return false;
            building = (BuildingClassTypes)((key / plots) % classes);
            index = key / plots / classes;
            const BuildingTypes item = (BuildingTypes)player.getCivilizationInfo().getCivilizationBuildings(building);
            CvBuildingEntry* info = item == NO_BUILDING ? NULL : GC.getBuildingInfo(item);
            if (!info || !city->GetCityBuildings()->GetNumBuilding(item) || index >= info->GetGreatWorkCount())
                return false;
            type = info->GetGreatWorkSlotType();
            return type != NO_GREAT_WORK_SLOT && work() == previous;
        }
    };

    // The BNW Exchange tab offers writing, art and artifacts. Music can
    // move between domestic slots but has no listing control.
    int listedWork(CvPlayer& player, int kind)
    {
        CvPlayerCulture* culture = player.GetCulture();
        if (kind == GC.getInfoTypeForString("GREAT_WORK_LITERATURE")) return culture->GetSwappableWritingIndex();
        if (kind == GC.getInfoTypeForString("GREAT_WORK_ART")) return culture->GetSwappableArtIndex();
        if (kind == GC.getInfoTypeForString("GREAT_WORK_ARTIFACT")) return culture->GetSwappableArtifactIndex();
        return -2;
    }

    bool workAction(int owner, int tag, int a, int b, int c, int d)
    {
        const PlayerTypes seat = (PlayerTypes)owner;
        CvPlayer& player = GET_PLAYER(seat);
        if (!player.isAlive() || !player.isHuman() || !player.isTurnActive() || player.isEndTurn() ||
            TurnGate::closed(owner) || Regency::runs(owner)) return false;
        ICvNetMessageHandler3* handler = static_cast<ICvNetMessageHandler3*>(
            CvDllGameContext::GetSingleton()->GetNetMessageHandler());
        if (tag == -74) {
            WorkSlot left, right;
            if (a == b || c == d || !left.read(player, a, c) || !right.read(player, b, d) ||
                left.type != right.type) return false;
            ApprovedOrder approval(owner);
            handler->ResponseMoveGreatWorks(seat, left.city->GetID(), left.building, left.index,
                                           right.city->GetID(), right.building, right.index);
            return left.work() == d && right.work() == c;
        }
        CvGameCulture* works = GC.getGame().GetGameCulture();
        if (tag == -75) {
            if (d || b < -1 || c < -1 || b == c || listedWork(player, a) != c) return false;
            if (b != -1 && (b >= works->GetNumGreatWorks() || works->GetGreatWorkClass(b) != a ||
                            !player.GetCulture()->ControlsGreatWork(b))) return false;
            ApprovedOrder approval(owner);
            handler->ResponseSetSwappableGreatWork(seat, a, b);
            return listedWork(player, a) == b;
        }
        if (tag != -76 || d || b == owner || !BoundSeat::isSeat(b) || a < 0 || c < 0 || a == c ||
            a >= works->GetNumGreatWorks() || c >= works->GetNumGreatWorks()) return false;
        CvPlayer& other = GET_PLAYER((PlayerTypes)b);
        CvTeam& team = GET_TEAM(player.getTeam());
        const int kind = works->GetGreatWorkClass(a);
        // The SDK clears the first listing before checking the second. Check
        // both current owners and both offers before it can write either one.
        if (!other.isAlive() || !team.isHasMet(other.getTeam()) || team.isAtWar(other.getTeam()) ||
            works->GetGreatWorkClass(c) != kind || listedWork(player, kind) != a || listedWork(other, kind) != c ||
            !player.GetCulture()->ControlsGreatWork(a) || !other.GetCulture()->ControlsGreatWork(c)) return false;
        ApprovedOrder approval(owner);
        handler->ResponseSwapGreatWorks(seat, a, other.GetID(), c);
        return player.GetCulture()->ControlsGreatWork(c) && other.GetCulture()->ControlsGreatWork(a);
    }
}

int submitWorkMove(lua_State* L)
{
    if (!BoundSeat::active() || !liveInput() || luaL_checkint(L, 1) != liveSeat) return 0;
    CvPlayer& player = GET_PLAYER((PlayerTypes)liveSeat);
    const int a = workPosition(L, player, 2), b = workPosition(L, player, 6);
    const int left = luaL_checkint(L, 5), right = luaL_checkint(L, 9);
    if (a < 0 || b < 0) orderNotice(liveSeat, "unavailable");
    else if (a != b && left != right) submitChoice(liveSeat, -74, a, b, left, right);
    return 0;
}

int submitWorkOffer(lua_State* L)
{
    if (BoundSeat::active() && liveInput() && luaL_checkint(L, 3) != luaL_checkint(L, 4))
        submitChoice(luaL_checkint(L, 1), -75, luaL_checkint(L, 2), luaL_checkint(L, 3), luaL_checkint(L, 4), 0);
    return 0;
}

int submitWorkSwap(lua_State* L)
{
    if (BoundSeat::active() && liveInput())
        submitChoice(luaL_checkint(L, 1), -76, luaL_checkint(L, 2), luaL_checkint(L, 3), luaL_checkint(L, 4), 0);
    return 0;
}
