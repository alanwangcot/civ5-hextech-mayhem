// Private unit health correction and read-only SDK sync checks.
#include "CvGameCoreDLLPCH.h"
#include "DamageProbe.h"
#include "BoundSeat.h"
#include "CvCity.h"
#include "CvPlayer.h"
#include "CvPlot.h"
#include "CvTeam.h"
#include "CvUnit.h"
#include "Lua/CvLuaSupport.h"
#include <fstream>

int ProbeArcherDamage(lua_State* L)
{
    return getenv("CHM_TEST_PEER") ? ApplyUnitDamage(L) : 0;
}

// The live receiver passes this callback only to the fixed repair function.
int ApplyUnitDamage(lua_State* L)
{
    const int turn = luaL_checkint(L, 1), owner = luaL_checkint(L, 2), id = luaL_checkint(L, 3);
    const int type = luaL_checkint(L, 4), x = luaL_checkint(L, 5), y = luaL_checkint(L, 6);
    const int observed = luaL_checkint(L, 7), damage = luaL_checkint(L, 8);
    const int seat = GC.getGame().getActivePlayer();
    const bool opponent = lua_toboolean(L, 9) != 0;
    if (turn != GC.getGame().getGameTurn() || !BoundSeat::isSeat(seat) ||
        owner < 0 || owner >= MAX_PLAYERS || (opponent ? owner == seat : owner != seat)) return 0;
    CvUnit* unit = GET_PLAYER((PlayerTypes)owner).getUnit(id);
    if (!unit || unit->getOwner() != owner || unit->GetID() != id || unit->getUnitType() != type ||
        unit->getX() != x || unit->getY() != y || unit->IsDead() || unit->isDelayedDeath() ||
        unit->isInCombat() || unit->getDamage() != observed || observed == damage || damage < 0 ||
        damage >= unit->GetMaxHitPoints() || observed < 0 || observed >= unit->GetMaxHitPoints()) return 0;
    if (opponent) {
        // Sight can change between the report and the arrival of the correction.
        const TeamTypes team = GET_PLAYER((PlayerTypes)seat).getTeam();
        if (!GET_TEAM(team).isAtWar(unit->getTeam()) ||
            !unit->plot()->isVisible(team, false) || unit->isInvisible(team, false, true)) return 0;
    }
    // Restore the bar without a second damage popup, CHM shield or healing effect.
    unit->setDamage(damage, NO_PLAYER, -1.0f, NULL, true);
    lua_pushboolean(L, unit->getDamage() == damage);
    return 1;
}

// Compare the peer's original SDK message with this object's current values.
// The two replicas may have touched different fields since the last check.
static int compareIncoming(const FAutoArchive& archive, int& size)
{
    std::ifstream input("incoming.bin", std::ios::binary | std::ios::ate);
    size = (int)input.tellg();
    if (size < 4) return -1;
    std::vector<char> bytes(size);
    input.seekg(0);
    if (!input.read(&bytes[0], size)) return -1;
    try {
        FMemoryStream packet(size, &bytes[0]);
        int count = (int)archive.findMismatchedVariables(packet).size();
        return packet.AtEnd() ? count : -1;
    } catch (const std::exception&) {
        // FDataStream raises on an incomplete read.
        return -1;
    }
}

int ProbeCompareSync(lua_State* L)
{
    const int owner = luaL_checkint(L, 2), id = luaL_checkint(L, 3);
    if (!getenv("CHM_TEST_PEER") || !BoundSeat::isSeat(owner))
        return luaL_error(L, "Expected a test seat");
    CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
    const FAutoArchive* archive = NULL;
    if (lua_toboolean(L, 1)) {
        CvUnit* unit = player.getUnit(id);
        if (unit && unit->GetID() == id) archive = &unit->getSyncArchive();
    } else {
        CvCity* city = player.getCity(id);
        if (city && city->GetID() == id) archive = &city->getSyncArchive();
    }
    if (!archive) return luaL_error(L, "Missing test object");
    int size;
    int count = compareIncoming(*archive, size);
    if (count < 0) return luaL_error(L, "Incomplete incoming SDK check");
    lua_pushinteger(L, count);
    lua_pushinteger(L, size);
    return 2;
}
