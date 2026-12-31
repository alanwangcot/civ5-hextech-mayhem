#pragma once

#include "ChmDraft.h"
#include "poolp/CHMPoolP.h"
#include "effects/CHMEffects.h"
#include "units/CHMUnits.h"

class CvGame;
class CvPlayer;
class FDataStream;
struct lua_State;
#include "CvRandom.h" // Declares its save methods with FDataStream.

// Embedded in CvGame so a new game, a loaded game and the UI share one state.
class ChmEngine : private chm::Rules
{
public:
    void reset();
    void openTurn(CvGame& game);
    void closeTurn(CvGame& game);
    void read(FDataStream& stream, unsigned gameVersion = 4);
    void finishLoadedMigration();
    void write(FDataStream& stream) const;
    bool receive(int player, int command, int arg1, int arg2, int arg3, int arg4);
    bool blockLocalEndTurn() const;
    bool hasPendingLocalPick() const;
    bool canReroll(int player);
    bool isComputerSeat(int player) const;
    bool delegatesCardActions(int player) const;
    const chm::Draft& draft() const { return draft_; }
    ChmEffects::State& effects() { return effects_; }
    const ChmEffects::State& effects() const { return effects_; }
    ChmPoolP::World& poolPWorld() { return poolPWorld_; }
    ChmUnits::State& units() { return units_; }
    int useRevision(int player) const;
    bool bonus(CvPlayer& owner,int tier,int round,int replace=0);
    void randomBonus(CvPlayer& owner,int minTier,int round);
    int random(int player,int exclusive,const char* label);
    bool canRemoveCard(int seat,int card) const;
    bool removeCard(CvPlayer& owner,int card,int round);
    int historyUnit(int event) const;
    int ownedRound(int player,int card) const;
    static bool isCommand(int command);

private:
    struct Definition {
        Definition() : mask(0), native(-1), barbarians(false), cityStates(false), nukes(false) {}
        int mask, native;
        bool barbarians, cityStates, nukes;
    };
    chm::Draft draft_;
    std::string saveBuild_;
    ChmEffects::State effects_;
    ChmUnits::State units_;
    ChmPoolP::World poolPWorld_;
    std::vector<Definition> cards_;
    int humanSeats_; // BNW's 22 major slots. Retain human ownership during AI takeover.
    bool pendingTerrainRefresh_, pendingReviewRefresh_, pendingEightRoundRefresh_, pendingAuditRefresh_;
    bool pendingPorts_, pendingLoadRedraw_;
    std::map<int, int> used_;
    std::map<int, int> historyUnits_;
    // One synchronized stream per major seat. Each machine runs other seats' commands
    // as they arrive, so the order differs between machines; the shared game RNG would
    // hand each command a different roll.
    std::vector<CvRandom> streams_;
    void seedStreams(unsigned long base);
    void recordOfferUnits(size_t first);
    bool loadDefinitions();
    int randomBelow(int player, int exclusive);
    bool eligible(int player, int card) const;
    bool terrainMatch(int player, int card) const;
    int roundMask(int card) const;
    void pickLeft(int player);
    bool pick(int player, int round, int slot, int revision, bool automatic);
    void grantEffect(CvPlayer& owner,int card,int round,int prize);
    bool applyCommand(int player, int command, int a, int b, int c, int d);
};

namespace ChmLua
{
    int getBuildID(lua_State* L);
    int getRoundTurns(lua_State* L);
    int isDeveloper(lua_State* L);
    int devGrant(lua_State* L);
    int devRevoke(lua_State* L);
    int getDevGrants(lua_State* L);
    int getDraft(lua_State* L);
    int getHistory(lua_State* L);
    int getPlayerLabel(lua_State* L);
    int getUseRevision(lua_State* L);
    int getInfantry(lua_State* L);
    int getDetail(lua_State* L);
    int getIronCurtain(lua_State* L);
    int getWonderRaces(lua_State* L);
    int getRemaining(lua_State* L);
    int getPendingGrants(lua_State* L);
    int getPreview(lua_State* L);
    int canUse(lua_State* L);
    int canAct(lua_State* L);
    int submitPick(lua_State* L);
    int submitReroll(lua_State* L);
    int submitUse(lua_State* L);
}
