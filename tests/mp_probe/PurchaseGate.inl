// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
namespace
{
    bool buyPlot(int owner, int id, int x, int y, int price, bool fill)
    {
        if (!BoundSeat::isSeat(owner) || id < 0 || price < 0 || !GC.getMap().isPlot(x, y)) return false;
        CvCity* city = GET_PLAYER((PlayerTypes)owner).getCity(id);
        // Recheck the specific hex after earlier orders. The core accounts
        // for the city's border, CHM discounts, distance and available gold.
        if (!managesCity(city, owner) || city->GetID() != id ||
            !city->CanBuyPlot(x, y) || city->GetBuyPlotCost(x, y) != price) return false;
        ApprovedOrder approval(owner);
        CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseCityBuyPlot((PlayerTypes)owner, id, x, y);
        if (fill) chooseTiles(owner, id);
        CvPlot* plot = GC.getMap().plot(x, y);
        return plot->getOwner() == owner && plot->GetCityPurchaseID() == id;
    }

    int purchaseCost(CvCity* city, int owner, int kind, int item, YieldTypes currency)
    {
        // IsCanPurchase handles Venice, placement, resistance, training and
        // affordability, including CHM discounts. Do not spend during preview.
        if (!managesCity(city, owner, true) || item < 0) return -1;
        if (kind == ORDER_TRAIN && item < GC.getNumUnitInfos() &&
            city->IsCanPurchase(true, true, (UnitTypes)item, NO_BUILDING, NO_PROJECT, currency))
            return currency == YIELD_FAITH ? city->GetFaithPurchaseCost((UnitTypes)item, true) :
                                            city->GetPurchaseCost((UnitTypes)item);
        if (kind == ORDER_CONSTRUCT && item < GC.getNumBuildingInfos() &&
            city->IsCanPurchase(true, true, NO_UNIT, (BuildingTypes)item, NO_PROJECT, currency))
            return currency == YIELD_FAITH ? city->GetFaithPurchaseCost((BuildingTypes)item) :
                                            city->GetPurchaseCost((BuildingTypes)item);
        return -1;
    }

    bool purchase(int owner, int id, int kind, int item, int price, YieldTypes currency)
    {
        if (!BoundSeat::isSeat(owner) || id < 0 || price < 0) return false;
        CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
        CvCity* city = player.getCity(id);
        if (!city || city->GetID() != id || purchaseCost(city, owner, kind, item, currency) != price) return false;
        const UnitTypes unit = kind == ORDER_TRAIN ? (UnitTypes)item : NO_UNIT;
        const BuildingTypes building = kind == ORDER_CONSTRUCT ? (BuildingTypes)item : NO_BUILDING;
        // The SDK handles rebates, completed production and unit movement.
        // Verify the result independently of any CHM refund.
        const int before = unit != NO_UNIT ? player.getNumUnits() : city->GetCityBuildings()->GetNumBuildings();
        ApprovedOrder approval(owner);
        ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
        static_cast<ICvNetMessageHandler2*>(handler)->ResponseCityPurchase(
            (PlayerTypes)owner, id, unit, building, NO_PROJECT, currency);
        return unit != NO_UNIT ? player.getNumUnits() > before :
            city->GetCityBuildings()->GetNumBuildings() > before || city->GetCityBuildings()->GetNumRealBuilding(building) > 0;
    }

    bool applyPurchase(const Order& order)
    {
        const YieldTypes currency = order.unit == -44 ? YIELD_FAITH : YIELD_GOLD;
        if (!purchase(order.owner, order.mission, order.x, order.y, order.flags, currency)) return false;
        if (order.owner == liveSeat && GC.GetEngineUserInterface()->isCityScreenUp())
            GC.GetEngineUserInterface()->setDirty(CityScreen_DIRTY_BIT, true);
        resolved = true;
        resultCount = 0;
        return true;
    }

    bool applyPlot(const Order& order)
    {
        // A price below zero is EUI's. The city also chooses its tiles again.
        const bool fill = order.flags < 0;
        if (!buyPlot(order.owner, order.mission, order.x, order.y, fill ? ~order.flags : order.flags, fill)) return false;
        // The native callback refreshes the buyer. Refresh the other
        // player's open city too, so a lost border tile is no longer offered.
        if (order.owner != liveSeat && GC.GetEngineUserInterface()->isCityScreenUp())
            GC.GetEngineUserInterface()->setDirty(CityScreen_DIRTY_BIT, true);
        resolved = true;
        resultCount = 0;
        return true;
    }
}

// A religion can lose a valid automatic purchase during the turn update.
// Every assigned core reaches that SDK decision, including the referee.
static void setAutoFaith(int owner, FaithPurchaseTypes kind, int item)
{
    ApprovedOrder approval(owner);
    ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
    static_cast<ICvNetMessageHandler2*>(handler)->ResponseFaithPurchase((PlayerTypes)owner, kind, item);
}

bool clearAutoFaith(int owner)
{
    if (!BoundSeat::active() && !isReferee()) return false;
    setAutoFaith(owner, NO_AUTOMATIC_FAITH_PURCHASE, 0);
    return true;
}

// This records a standing preference. CvGameReligions still chooses the
// purchase city, pays the actual cost and stops an unavailable plan.
static bool autoFaith(int owner, int kind, int item, int previous, int priorItem)
{
    CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
    if (!player.isAlive() || !player.isHuman() || !player.isTurnActive() || player.isEndTurn() ||
        Regency::runs(owner) || GC.getGame().isOption(GAMEOPTION_NO_RELIGION) ||
        item < 0 || player.GetFaithPurchaseType() != previous || player.GetFaithPurchaseIndex() != priorItem ||
        (kind == previous && item == priorItem)) return false;
    CvCity* capital = player.getCapitalCity();
    switch (kind) {
    case NO_AUTOMATIC_FAITH_PURCHASE:
        if (item) return false;
        break;
    case FAITH_PURCHASE_SAVE_PROPHET:
        if (item || player.GetCurrentEra() >= GC.getInfoTypeForString("ERA_INDUSTRIAL") ||
            (player.GetReligions()->GetReligionCreatedByPlayer() <= RELIGION_PANTHEON &&
             GC.getGame().GetGameReligions()->GetNumReligionsStillToFound() <= 0)) return false;
        break;
    case FAITH_PURCHASE_UNIT:
        if (!capital || item >= GC.getNumUnitInfos() || !GC.getUnitInfo((UnitTypes)item) ||
            capital->GetFaithPurchaseCost((UnitTypes)item, true) <= 0 ||
            !player.IsCanPurchaseAnyCity(false, true, (UnitTypes)item, NO_BUILDING, YIELD_FAITH) ||
            !CvReligionAIHelpers::DoesUnitPassFaithPurchaseCheck(player, (UnitTypes)item)) return false;
        break;
    case FAITH_PURCHASE_BUILDING:
        if (!capital || item >= GC.getNumBuildingInfos() || !GC.getBuildingInfo((BuildingTypes)item) ||
            capital->GetFaithPurchaseCost((BuildingTypes)item) <= 0 ||
            !player.IsCanPurchaseAnyCity(false, true, NO_UNIT, (BuildingTypes)item, YIELD_FAITH)) return false;
        break;
    default: return false;
    }
    setAutoFaith(owner, (FaithPurchaseTypes)kind, item);
    return player.GetFaithPurchaseType() == kind && player.GetFaithPurchaseIndex() == item;
}

int submitAutoFaith(lua_State* L)
{
    if (BoundSeat::active() && liveInput()) {
        const int kind = luaL_checkint(L, 1), item = luaL_checkint(L, 2);
        CvPlayer& player = GET_PLAYER((PlayerTypes)liveSeat);
        const int oldKind = player.GetFaithPurchaseType(), oldItem = player.GetFaithPurchaseIndex();
        if (kind != oldKind || item != oldItem)
            submitChoice(liveSeat, -69, kind, item, oldKind, oldItem);
    }
    lua_pushboolean(L, BoundSeat::active());
    return 1;
}

bool holdPurchase(CvCity* city, int unit, int building, bool faith)
{
    if (!BoundSeat::active()) return false;
    if (liveInput() && (unit == NO_UNIT) != (building == NO_BUILDING)) {
        const int kind = unit == NO_UNIT ? ORDER_CONSTRUCT : ORDER_TRAIN;
        const int item = unit == NO_UNIT ? building : unit;
        const int price = purchaseCost(city, liveSeat, kind, item, faith ? YIELD_FAITH : YIELD_GOLD);
        if (price >= 0) submitChoice(liveSeat, faith ? -44 : -30, city->GetID(), kind, item, price);
        else orderNotice(liveSeat, "unavailable");
    }
    return true;
}

int purchaseOrder(lua_State* L)
{
    const int owner = luaL_checkint(L, 1), id = luaL_checkint(L, 2);
    const int kind = luaL_checkint(L, 3), item = luaL_checkint(L, 4), price = luaL_checkint(L, 5);
    const YieldTypes currency = lua_toboolean(L, 6) ? YIELD_FAITH : YIELD_GOLD;
    lua_pushboolean(L, isReferee() && !liveInput() && purchase(owner, id, kind, item, price, currency));
    return 1;
}

int submitPlot(lua_State* L)
{
    if (BoundSeat::active() && liveInput()) {
        CvCity* city = CvLuaCity::GetInstance(L, 1);
        const int x = luaL_checkint(L, 2), y = luaL_checkint(L, 3);
        if (managesCity(city, liveSeat) && GC.getMap().isPlot(x, y) && city->CanBuyPlot(x, y))
            submitChoice(liveSeat, -29, city->GetID(), x, y,
                         lua_toboolean(L, 4) ? ~city->GetBuyPlotCost(x, y) : city->GetBuyPlotCost(x, y));
        else orderNotice(liveSeat, "unavailable");
    }
    lua_pushboolean(L, BoundSeat::active());
    return 1;
}

int plotOrder(lua_State* L)
{
    const int owner = luaL_checkint(L, 1), id = luaL_checkint(L, 2);
    const int x = luaL_checkint(L, 3), y = luaL_checkint(L, 4), price = luaL_checkint(L, 5);
    lua_pushboolean(L, isReferee() && !liveInput() && buyPlot(owner, id, x, y, price, lua_toboolean(L, 7) != 0));
    return 1;
}

static CvMinorCivAI* contactedMinor(int owner, int minor)
{
    if (!BoundSeat::isSeat(owner) || minor < MAX_MAJOR_CIVS || minor >= MAX_CIV_PLAYERS || finished())
        return NULL;
    CvPlayer& actor = GET_PLAYER((PlayerTypes)owner);
    CvPlayer& target = GET_PLAYER((PlayerTypes)minor);
    if (!actor.isAlive() || !actor.isHuman() || !actor.isTurnActive() || actor.isEndTurn() ||
        TurnGate::closed(owner) || !target.isAlive() || !target.isMinorCiv() ||
        Regency::runs(owner)) return NULL;
    CvTeam& team = GET_TEAM(actor.getTeam());
    if (!team.isHasMet(target.getTeam()) || team.isAtWar(target.getTeam())) return NULL;
    return target.GetMinorCivAI();
}

// Use the SDK's saved total to distinguish a new gift from a repeated click
// on the same receipt. An intentional second gift has a new starting total.
static int giftedSoFar(int owner, int minor, int amount)
{
    CvMinorCivAI* ai = contactedMinor(owner, minor);
    if (!ai || (amount != GC.getMINOR_GOLD_GIFT_SMALL() && amount != GC.getMINOR_GOLD_GIFT_MEDIUM() &&
                amount != GC.getMINOR_GOLD_GIFT_LARGE()) ||
        GET_PLAYER((PlayerTypes)owner).GetTreasury()->GetGold() < amount) return -1;
    return ai->GetNumGoldGifted((PlayerTypes)owner);
}

static bool giveGold(int owner, int minor, int amount, int previous)
{
    if (previous < 0 || giftedSoFar(owner, minor, amount) != previous) return false;
    ApprovedOrder approval(owner);
    // Keeps CHM restrictions, influence modifiers, alliances and quests.
    CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseMinorCivGiftGold(
        (PlayerTypes)owner, (PlayerTypes)minor, amount);
    return GET_PLAYER((PlayerTypes)minor).GetMinorCivAI()->GetNumGoldGifted((PlayerTypes)owner) == previous + amount;
}

bool holdGift(int minor, int amount)
{
    if (!BoundSeat::active()) return false;
    if (liveInput()) {
        const int previous = giftedSoFar(liveSeat, minor, amount);
        if (previous >= 0) submitChoice(liveSeat, -58, minor, amount, previous, 0);
        else orderNotice(liveSeat, "unavailable");
    }
    return true;
}

// Re-evaluate military pressure, city population and recent tribute at settlement.
// The request names a worker or the displayed gold amount, never a unit type.
static int tributeQuote(int owner, int minor, int worker)
{
    CvMinorCivAI* ai = contactedMinor(owner, minor);
    const PlayerTypes major = (PlayerTypes)owner;
    if (!ai || ai->GetTurnLastBulliedByMajor(major) == GC.getGame().getGameTurn()) return -1;
    if (worker == 1 && ai->CanMajorBullyUnit(major)) return 0;
    if (worker == 0 && ai->CanMajorBullyGold(major)) return ai->GetBullyGoldAmount(major);
    return -1;
}

static bool takeTribute(int owner, int minor, int worker, int gold)
{
    if (gold < 0 || tributeQuote(owner, minor, worker) != gold) return false;
    const PlayerTypes major = (PlayerTypes)owner, target = (PlayerTypes)minor;
    ICvNetMessageHandler2* handler = static_cast<ICvNetMessageHandler2*>(
        CvDllGameContext::GetSingleton()->GetNetMessageHandler());
    ApprovedOrder approval(owner);
    if (worker)
        handler->ResponseMinorCivBullyUnit(
            major, target, (UnitTypes)GC.getInfoTypeForString("UNIT_WORKER"));
    else
        handler->ResponseMinorCivBullyGold(major, target, gold);
    return GET_PLAYER(target).GetMinorCivAI()->GetTurnLastBulliedByMajor(major) == GC.getGame().getGameTurn();
}

bool holdTribute(int owner, int minor, int worker)
{
    if (!BoundSeat::active()) return false;
    if (liveInput() && owner == liveSeat) {
        const int gold = tributeQuote(owner, minor, worker);
        if (gold >= 0) submitChoice(owner, -66, minor, worker, gold, 0);
        else orderNotice(owner, "unavailable");
    }
    return true;
}

// A voluntary withdrawal uses the standard grace period. A dishonoured
// pledge is a separate consequence applied by the diplomacy AI.
static bool pledge(int owner, int minor, int protect, bool apply)
{
    CvMinorCivAI* ai = contactedMinor(owner, minor);
    const PlayerTypes major = (PlayerTypes)owner;
    if (!ai || (protect != 0 && protect != 1)) return false;
    if (!(protect ? ai->CanMajorStartProtection(major) : ai->CanMajorWithdrawProtection(major))) return false;
    if (!apply) return true;
    ICvNetMessageHandler2* handler = static_cast<ICvNetMessageHandler2*>(
        CvDllGameContext::GetSingleton()->GetNetMessageHandler());
    ApprovedOrder approval(owner);
    handler->ResponsePledgeMinorProtection(major, (PlayerTypes)minor, protect != 0, false);
    return ai->IsProtectedByMajor(major) == (protect != 0);
}

bool holdPledge(int owner, int minor, bool protect)
{
    if (!BoundSeat::active()) return false;
    if (liveInput() && owner == liveSeat) {
        if (pledge(owner, minor, protect, false)) submitChoice(owner, -68, minor, protect, 0, 0);
        else orderNotice(owner, "unavailable");
    }
    return true;
}

// A militaristic friend sends units until the player asks it to stop.
static bool minorUnits(int owner, int minor, int stop, bool apply)
{
    CvMinorCivAI* ai = contactedMinor(owner, minor);
    const PlayerTypes major = (PlayerTypes)owner;
    if (!ai || (stop != 0 && stop != 1) || !ai->IsUnitSpawningAllowed(major) ||
        ai->IsUnitSpawningDisabled(major) == (stop != 0)) return false;
    if (!apply) return true;
    ApprovedOrder approval(owner);
    CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseMinorNoUnitSpawning(
        major, (PlayerTypes)minor, stop != 0);
    return ai->IsUnitSpawningDisabled(major) == (stop != 0);
}

int submitMinorUnits(lua_State* L)
{
    const bool live = liveInput();
    if (live) {
        const int minor = luaL_checkint(L, 1), stop = lua_toboolean(L, 2) != 0;
        if (minorUnits(liveSeat, minor, stop, false)) submitChoice(liveSeat, -94, minor, stop, 0, 0);
        else orderNotice(liveSeat, "unavailable");
    }
    lua_pushboolean(L, live);
    return 1;
}

// CanMajorBuyout checks the trait or policy, alliance length and gold. The
// price includes the city-state's units, so a changed army makes a click stale.
static int buyoutPrice(int owner, int minor)
{
    CvMinorCivAI* ai = contactedMinor(owner, minor);
    const PlayerTypes major = (PlayerTypes)owner;
    return ai && ai->CanMajorBuyout(major) ? ai->GetBuyoutCost(major) : -1;
}

static bool buyOut(int owner, int minor, int price)
{
    if (price < 0 || buyoutPrice(owner, minor) != price) return false;
    ICvNetMessageHandler3* handler = static_cast<ICvNetMessageHandler3*>(
        CvDllGameContext::GetSingleton()->GetNetMessageHandler());
    ApprovedOrder approval(owner);
    handler->ResponseMinorCivBuyout((PlayerTypes)owner, (PlayerTypes)minor);
    // The city-state is already eliminated. Its buyer stays on record.
    return GET_PLAYER((PlayerTypes)minor).GetMinorCivAI()->GetMajorBoughtOutBy() == owner;
}

bool holdBuyout(int owner, int minor)
{
    if (!BoundSeat::active()) return false;
    if (liveInput() && owner == liveSeat) {
        const int price = buyoutPrice(owner, minor);
        if (price >= 0) submitChoice(owner, -85, minor, price, 0, 0);
        else orderNotice(owner, "unavailable");
    }
    return true;
}

// The SDK picks the improvement from the giver's technology.
static int giftImprovement(int owner, int minor, CvPlot* plot)
{
    CvMinorCivAI* ai = plot ? contactedMinor(owner, minor) : NULL;
    const PlayerTypes major = (PlayerTypes)owner;
    return ai && ai->CanMajorGiftTileImprovementAtPlot(major, plot->getX(), plot->getY()) ?
        plot->getImprovementTypeNeededToImproveResource(major, false) : NO_IMPROVEMENT;
}

static bool improveTile(int owner, int minor, int tile, int improvement, int price)
{
    CvPlot* plot = GC.getMap().plotByIndex(tile);
    if (improvement < 0 || giftImprovement(owner, minor, plot) != improvement ||
        GET_PLAYER((PlayerTypes)minor).GetMinorCivAI()->GetGiftTileImprovementCost((PlayerTypes)owner) != price)
        return false;
    ICvNetMessageHandler3* handler = static_cast<ICvNetMessageHandler3*>(
        CvDllGameContext::GetSingleton()->GetNetMessageHandler());
    ApprovedOrder approval(owner);
    handler->ResponseMinorCivGiftTileImprovement((PlayerTypes)owner, (PlayerTypes)minor, plot->getX(), plot->getY());
    return plot->getImprovementType() == improvement;
}

bool holdTileGift(int owner, int minor, int x, int y)
{
    if (!BoundSeat::active()) return false;
    if (liveInput() && owner == liveSeat) {
        CvPlot* plot = GC.getMap().isPlot(x, y) ? GC.getMap().plot(x, y) : NULL;
        const int improvement = giftImprovement(owner, minor, plot);
        if (improvement >= 0)
            submitChoice(owner, -86, minor, plot->GetPlotIndex(), improvement,
                         GET_PLAYER((PlayerTypes)minor).GetMinorCivAI()->GetGiftTileImprovementCost((PlayerTypes)owner));
        else orderNotice(owner, "unavailable");
    }
    return true;
}

// A missed gift or alliance change must not look like a gold-only error.
int giftStatus(lua_State* L)
{
    const PlayerTypes owner = GC.getGame().getActivePlayer();
    CvTeam& team = GET_TEAM(GET_PLAYER(owner).getTeam());
    lua_newtable(L);
    int count = 0;
    for (int i = MAX_MAJOR_CIVS; i < MAX_CIV_PLAYERS; ++i) {
        CvPlayer& minor = GET_PLAYER((PlayerTypes)i);
        if (!minor.isAlive() || !minor.isMinorCiv() || !team.isHasMet(minor.getTeam())) continue;
        CvMinorCivAI* ai = minor.GetMinorCivAI();
        lua_pushfstring(L, "[%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d]", i, ai->GetNumGoldGifted(owner),
            ai->GetEffectiveFriendshipWithMajorTimes100(owner), ai->GetAlly(), ai->GetTurnLastBulliedByMajor(owner),
            minor.GetIncomingUnitType(owner), minor.GetIncomingUnitCountdown(owner), ai->GetNumUnitsGifted(owner),
            ai->IsProtectedByMajor(owner) ? ai->GetTurnLastPledgedProtectionByMajor(owner) : -1,
            ai->GetTurnLastPledgeBrokenByMajor(owner), minor.getTeam(), team.isAtWar(minor.getTeam()) ? 1 : 0,
            ai->IsPeaceBlocked(team.GetID()) ? 1 : 0);
        lua_rawseti(L, -2, ++count);
    }
    return 1;
}
