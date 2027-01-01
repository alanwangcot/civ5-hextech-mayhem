#include "World.h"
#include "ai/ChmDraftAI.h"
#include "specials/CHMSpecials.h"
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <memory>
#include <algorithm>

#include "poolciv/ChmPoolCiv.h"
#include "heritage/CHMHeritage.h"
#include "poolsg/ChmPoolSG.h"
#include "pool/ChmConcept.h"
#include "PoolState.inc"
#include "Rules.inc"
#include "ResponseMoveGreatWorks.inc"
#include "TurnControl.inc"

// Give the panel's Lua tables real SDK instance lookups. Only the damage roll is fixed.
template<class T> class FObjectHandle;
#include "CvLuaUnit.h"
#include "CvLuaCity.h"
#include "AirPreview.inc"

void CvLuaUnit::PushMethods(lua_State* L, int t) {
    lua_pushcfunction(L,lGetAirCombatDamage);
    lua_setfield(L,t,"GetAirCombatDamage");
}
static int bindAirPreview(lua_State* L) {
    static CvUnit aircraft, defender;
    static CvCity city;
    lua_pushlightuserdata(L,&aircraft); lua_setfield(L,1,"__instance");
    lua_pushlightuserdata(L,&defender); lua_setfield(L,2,"__instance");
    lua_pushlightuserdata(L,&city); lua_setfield(L,3,"__instance");
    CvLuaUnit::PushMethods(L,1);
    return 0;
}

Globals GC;
LogManager LOGFILEMGR;
EngineDLL transport;
EngineDLL* gDLL=&transport;

namespace Database {
bool Results::Step() {
    return ++index<=int(amounts ? sizeof(values)/sizeof(values[0]) : sizeof(cards)/sizeof(cards[0]));
}
int Results::GetInt(int n) const {
    return amounts ? (n==0 ? values[index-1].card : values[index-1].stages[n-2]) : cards[index-1][n];
}
const char* Results::GetText(int n) const {assert(amounts && n==1);return values[index-1].name;}
}

// Model accepted card uses to exercise synchronized routing independently of
// the combat, city and diplomacy rules.
namespace ChmEffects {
void MigrateEightRoundBonuses() { ++GC.getGame().eightRoundCount; }
void MigrateAuditRetunes() { ++GC.getGame().auditCount; }
// Preserve the same six candidates for the two seeded strategy comparisons.
// The other network and redraw scenarios exercise the full current catalog.
bool betaStrategyFixture=false;
bool Implemented(int card) {
    if(betaStrategyFixture && ((card>=332 && card<=334) || (card>=545 && card<=559) || card>=744)) return false;
    if(GC.getGame().onlyCard) return card==GC.getGame().onlyCard || card==GC.getGame().secondCard;
    if(GC.getGame().smallPrismPool) return (card>=64 && card<=67) || (card>=71 && card<=75) || card==87;
    if(GC.getGame().regular) return chm::tierOf(card)>=0;
    return card==4 || card==6 || card==9 || card==21 || card==42 || card==47 || card==53;
}
int Value(int card,const char* name,int stage) {return GC.getGame().GetChmEffects().Value(card,name,stage);}
void ReportChosenUnit(CvPlayer& p,int card,int target,int option) {
    const int report[]={p.id,card,target,option};
    GC.getGame().chosenUnits.push_back(std::vector<int>(report,report+4));
}
bool PreviewUse(CvPlayer&,int,int,int,Preview&) {return false;}
void OnPicked(CvPlayer& p,int card,int stage,int prize) {
    // S21 schedules four future payments; the full effect harness exercises payout turns.
    Owned x;
    x.player=p.id;x.card=card;x.stage=stage;x.charges=card==88 ? 1 : card==21 ? 4 : card==559 ? 3 : 2;x.target=-1;x.aux=prize;x.lastTurn=-1;
    GC.getGame().GetChmEffects().Add(x);
}
int Remaining(CvPlayer& p,int card) {
    Owned* item=GC.getGame().GetChmEffects().Find(p.id,card);
    return item ? item->charges : 0;
}
bool CanUse(CvPlayer& p,int card,int target,int option) {
    Owned* own=GC.getGame().GetChmEffects().Find(p.id,card);
    if(!own || !own->charges) return false;
    switch(card) {
    case 88: return own->target<0 && ((option==0 && target==7 && own->usedTargets.empty()) ||
                                      (option==-1 && target==10 && !own->usedTargets.empty()));
    case ChmSpecials::BarbarianCamp: return target==13 && option==0;
    case 664: return option==0 ? target==7 && own->cityCredits.empty()
                               : option==1 && target==-1 && !own->cityCredits.empty();
    case 559: return target==314 && option==315; // Plot pair validated in the poolsg fixture.
    case 477: return target==1-p.id && option==0;
    case 670: return target==1-p.id && GC.getGame().chm.draft().owns(target,option);
    case 268: return target==MAX_MAJOR_CIVS && option==0;
    default: return false;
    }
}
bool Use(CvPlayer& p,int card,int target,int option) {
    if (!CanUse(p,card,target,option)) return false;
    if(card==88) {
        Owned* c=GC.getGame().GetChmEffects().Find(p.id,88);
        if(option==0) {c->usedTargets.push_back(target);return true;}
        c->target=target;c->lastTurn=GC.getGame().getGameTurn()+Value(88,"WarningTurns",c->stage);
        return true; // Production assignment and landing legality run in EffectsTest::airlift.
    }
    Owned* own=GC.getGame().GetChmEffects().Find(p.id,card);
    if(card==559) {--own->charges;return true;}
    if(card==664 && option==0) {own->cityCredits[target]=1;return true;}
    own->charges=0;
    return card!=670 || GC.getGame().chm.removeCard(GET_PLAYER(target),option,own->stage+1);
}
}
namespace ChmVoyage {
bool Eligible(CvPlayer&,int) {return true;}
int Date(int,int index) {return index ? 48 : 42;}
}
namespace ChmEngineering {
static int portRefreshes=0;
void RefreshLegacyPorts() { ++portRefreshes; }
void RecheckLandShips(CvPlayer&) {}
bool Implemented(int card) {return card==545 || card==556 || card==753 || card==754;}
void AfterRevoke(CvPlayer&,int) {}
bool Eligible(const CvPlayer&,int) {return true;}
}
namespace ChmRelations {
bool Implemented(int card) {return card==334 || card==547 || (card>=550 && card<=555);}
bool Eligible(const CvPlayer&,int) {return true;}
void AfterRevoke(CvPlayer&,int) {}
}
namespace ChmHeritage {
bool Implemented(int card) {return card==Impi || card==Bolts || card==333 || card==546 || card==548 || card==549 || (card>=749 && card<=751);}
void RestoreReplacements(std::vector<ChmEffects::Grant>&) {}
bool Eligible(CvPlayer&,int) {return true;}
void AfterRevoke(CvPlayer&,int) {}
}
namespace ChmPoolCiv {
bool Implemented(int card) {const ChmPoolCatalog::Card* c=ChmPoolCatalog::find(card);return c && c->civ[0];}
bool Eligible(const CvPlayer&,int) {return true;}
void AfterRevoke(CvPlayer&,int) {}
}
namespace ChmPoolSG {
bool Implemented(int card) {return card==559;}
bool MountainPlan(CvPlayer&,int&,int&) {return false;}
bool Eligible(const CvPlayer&,int) {return true;}
int Detail(int,int,int) {return -1;}
void DraftLocked(int,int,int) {}
void Revoke(CvPlayer&,ChmEffects::Owned&) {}
}
namespace ChmPoolP {
bool Implemented(int c){return c>=Formation && c<=Tithe;}
int honouredType(int,int){return -1;}
void Revoke(CvPlayer&,ChmEffects::Owned&) {}
void AfterRevoke(CvPlayer&,int) {}
}
namespace ChmConcept {
std::map<int,int> WonderRaces(CvPlayer& p) {
    std::map<int,int> races;
    if(p.id==0) {
        races[3*MAX_MAJOR_CIVS]=5;
        races[3*MAX_MAJOR_CIVS+1]=9;
        races[4*MAX_MAJOR_CIVS]=INT_MAX;
    }
    return races;
}
bool Implemented(int) {return false;}
bool Eligible(const CvPlayer&,int) {return true;}
void Revoke(CvPlayer&,int) {}
int Detail(int,int,int) {return -1;}
}
namespace ChmPrismatic {
bool Eligible(const CvPlayer&,int){return true;}
void MigrateSiamFood() {}
}
namespace ChmSilverGold { bool Eligible(const CvPlayer&,int){return true;} }
namespace ChmAtlantis { void Refresh(CvPlayer&) {} }
namespace ChmUnits {
void OwnerCardChanged(CvPlayer&,int) {}
void RestorePromotions() {}
int GateTroop(CvPlayer&,int) {return GC.getGame().infantry;}
int Infantry(CvPlayer&) {return GC.getGame().infantry;}
int WorldInfantry(CvPlayer&) {return GC.getGame().infantry;}
int ArmyTroop(CvPlayer&,int) {return GC.getGame().infantry;}
}
namespace ChmCities {
void MigrateSilverReviews() {}
void MigrateGoldReviews() {}
void MigratePrismaticReviews() {++GC.getGame().reviewCount;}
void RestoreBeaconArt() {}
}
namespace ChmTerrain {
bool Implemented(int card) { return card==13 || card==557 || card==558; }
void AfterRevoke(CvPlayer&,int) {}
void RefreshMigratedPlayers() {
    ChmEffects::Owned* old=GC.getGame().GetChmEffects().Find(0,13);
    if(old) { old->charges=0; ++GC.getGame().migrationCount; }
}
}
namespace ChmSpecials {
int Detail(int p,int c,int field) {
    ChmEffects::Owned* x=GC.getGame().GetChmEffects().Find(p,c);
    if(x && c==88) return field==0 ? x->target : field==1 ? x->lastTurn : (int)x->usedTargets.size();
    return x ? x->aux-1 : -1;
}
}

namespace ChmConcept {
    using ChmEffects::Owned;
    static Owned* held(int p,int card) {return GC.getGame().GetChmEffects().Find(p,card);}
    static int turn() {return GC.getGame().getElapsedGameTurns();}
    static bool contains(const std::vector<int>& v,int id) {return std::find(v.begin(),v.end(),id)!=v.end();}
}
// Team 0 is at war with its duel target 1 and a third party 3. Team 2 is neutral.
struct TestTeam {int id;bool isAtWar(int other) const {return id+other==1 || (id==0 && other==3) || (id==3 && other==0);}};
static TestTeam testTeam(int id) {TestTeam t={id};return t;}
#define GET_TEAM(team) testTeam(team)
#include "Protection.inc"
#undef GET_TEAM
static void protectedUpgrade() {
    CvGame game;GC.current=&game;game.turn=10;
    ChmEffects::Owned duel={};duel.card=477;duel.player=0;duel.target=1;duel.lastTurn=8;
    ChmEffects::Owned iron={};iron.card=664;iron.player=0;iron.lastTurn=9;iron.usedTargets.push_back(5);iron.cityCredits[7]=1;
    ChmEffects::Owned loan={};loan.card=268;loan.player=0;loan.usedTargets.push_back(5);
    game.GetChmEffects().Add(duel);game.GetChmEffects().Add(iron);game.GetChmEffects().Add(loan);
    CvUnit old={0,5,43},veteran={0,6,0};
    veteran.convertWounds(&old,true);
    assert(veteran.damage==43 && ChmConcept::Shield(veteran) && !ChmConcept::Shield(old));
    ChmCombat::Rows rows;
    assert(ChmCombat::Received(&veteran,NULL,3,39,&rows)==0);
    assert(rows.size()==1 && rows[0].card==664 && rows[0].value==-100);
    rows.clear();
    std::vector<int> marked,shielded;ChmConcept::IronCurtain(0,marked,shielded);
    assert(marked==std::vector<int>(1,7) && shielded==std::vector<int>(1,6));
    assert(game.GetChmEffects().Find(0,268)->usedTargets.front()==6);
    assert(!veteran.setDamage(70,1) && veteran.damage==43);
    // A protected civilian keeps enemies off its tile outside cities. A unit guarding it can be
    // fought, and the winner stays out once the guard falls.
    CvUnit guard={0,9,0,0,true},raider={1,20,0,1,true},envoy={2,30,0,2,true};
    CvPlot field;field.city=false;field.units.push_back(&veteran);
    assert(ChmConcept::Shelters(field,raider) && !ChmConcept::Shelters(field,envoy) && !ChmConcept::Shelters(field,guard));
    field.units.push_back(&guard);assert(!ChmConcept::Shelters(field,raider));
    guard.dying=true;assert(ChmConcept::Shelters(field,raider));
    CvPlot town=field;town.city=true;assert(!ChmConcept::Shelters(town,raider));
    CvPlot camp;camp.city=false;camp.units.push_back(&old);assert(!ChmConcept::Shelters(camp,raider));
    CvUnit defender=veteran;defender.combat=true;
    displaceDefender(&defender,&town);
    assert(defender.retreated && !defender.dying && defender.damage==43 && ChmConcept::Shield(defender));
    CvUnit trapped=defender;trapped.blocked=true;
    displaceDefender(&trapped,&town);assert(!trapped.retreated && trapped.dying);
    CvUnit normal={0,10,0,0,true};
    displaceDefender(&normal,&field);assert(normal.retreated && !normal.dying);
    game.turn=12;
    defender.retreated=false;displaceDefender(&defender,&town);assert(!defender.retreated && defender.dying);
    assert(!ChmConcept::Shield(veteran) && !ChmConcept::Shelters(field,raider));
    marked.clear();shielded.clear();ChmConcept::IronCurtain(0,marked,shielded);
    assert(marked.size()==1 && shielded.empty());
    assert(!ChmConcept::Duel(0,1) && !ChmConcept::Duel(0,2) && ChmConcept::Duel(0,3));
    assert(ChmCombat::Received(&veteran,NULL,1,39,&rows)==39 && rows.empty());
    assert(ChmCombat::Received(&veteran,NULL,3,39,&rows)==29);
    assert(rows.size()==1 && rows[0].card==477 && rows[0].value==-25);
    CvCity city;city.tile.owner=0;
    assert(ChmCombat::Received(NULL,&city,3,39)==29 && ChmCombat::Received(NULL,&city,1,39)==39);
    assert(veteran.setDamage(70,2)==27); // Mitigation now happens when calculating combat damage.
    game.turn=13;
    assert(!ChmConcept::Duel(0,3));
    CvUnit selected={0,7,31},pending={0,8,0};pending.convertWounds(&selected,true);
    assert(!game.GetChmEffects().Find(0,664)->cityCredits.count(7) && game.GetChmEffects().Find(0,664)->cityCredits.count(8));
    CvUnit captured={1,42,0};captured.convertWounds(&pending,true);
    assert(captured.damage==31 && game.GetChmEffects().Find(0,664)->cityCredits.count(8));
    std::puts("Passed: Firaxis upgrade copies damage during a duel and transfers active/pending Iron Curtain and levies only for the same owner.");
}
namespace FogTest {
struct Bits {
    bool raw;
    Bits():raw(false) {}
    bool GetBit(int)const{return raw;}
    void ToggleBit(int){raw=!raw;}
    void setAt(int,bool v){raw=v;}
    bool operator[](int)const{return raw;}
};
struct Plot {
    Bits m_bfRevealed;int discoveries,updates,canalRefreshes;bool veil,knownOwner,layoutDirty;
    Plot():discoveries(0),updates(0),canalRefreshes(0),veil(true),knownOwner(false),layoutDirty(false){}
    void setLayoutDirty(bool value){layoutDirty=value;}
    bool isRevealed(int) const{return !veil && m_bfRevealed.raw;}
    void reveal(int,bool);
    void updateSymbols(){++updates;}void updateFog(bool){++updates;}void updateVisibility(){++updates;}
};
struct City {
    Bits m_abRevealed;bool veil;Plot* center;
    explicit City(Plot* p):veil(true),center(p){}
    Plot* plot()const{return center;}
    bool isRevealed(int,bool)const{return !veil && m_abRevealed.raw;}
    bool reveal(int,bool);
};
struct Globals {Globals& getGame(){return *this;}int getActiveTeam(){return 1;}} GC;
namespace ChmEngineering {
    void RefreshCanalNeighbours(Plot& p,int team){assert(team==GC.getActiveTeam());++p.canalRefreshes;}
}
namespace ChmConcept {static bool Has(int p,int card){return p==0 && card==474;}}
struct Team {int id;int GetID()const{return id;}void refresh(Plot*,int);};
#include "StagedFog.inc"
static void checkMemory() {
    Plot p;City c(&p);Team observer={1},other={2};
    p.reveal(1,true);assert(c.reveal(1,true));p.reveal(1,true);assert(!c.reveal(1,true));
    assert(p.discoveries==1 && p.knownOwner && p.m_bfRevealed.raw && c.m_abRevealed.raw && !p.isRevealed(1));
    assert(p.layoutDirty && p.canalRefreshes==1);
    p.veil=c.veil=false;observer.refresh(&p,0);p.reveal(1,true);
    assert(p.isRevealed(1) && c.isRevealed(1,false) && p.updates==3 && p.discoveries==1);
    p.veil=c.veil=true;observer.refresh(&p,0);other.refresh(&p,0);p.reveal(1,true);
    assert(!p.isRevealed(1) && p.knownOwner && p.discoveries==1 && p.updates==6);
    p.reveal(1,false);assert(c.reveal(1,false));assert(!p.m_bfRevealed.raw && !p.knownOwner);
    assert(p.canalRefreshes==2);
    p.layoutDirty=false;assert(c.reveal(2,true));
    assert(!p.layoutDirty && p.canalRefreshes==2);
    std::puts("Passed: Firaxis fog/city discovery stays idempotent under G74, Canal and embassy redraws follow the active observer.");
}
}
unsigned int CvPreGame::syncSeed=1;
static lua_State* L;
static void check(bool value,const char* label) {
    if (!value) {std::fprintf(stderr,"FAIL: %s\n",label);std::exit(1);}
}
static void pendingGrantsThroughLua() {
    CvGame game;
    GC.current=&game;
    ChmEffects::State& effects=game.chm.effects();
    ChmEffects::Grant worker={0,7,-1},engineer={0,9,-1},opponent={1,20,-1};
    effects.grants.push_back(engineer);effects.grants.push_back(worker);
    effects.grants.push_back(worker);effects.grants.push_back(opponent);
    game.active=0;
    lua_settop(L,0);lua_pushcfunction(L,ChmLua::getPendingGrants);
    check(!lua_pcall(L,0,1,0) && lua_objlen(L,-1)==2,"only active player's two grant types");
    for(int idx=1;idx<=2;++idx) {
        lua_rawgeti(L,1,idx);
        lua_getfield(L,-1,"type");lua_getfield(L,-2,"count");
        check(lua_tointeger(L,-2)==(idx==1?7:9) && lua_tointeger(L,-1)==(idx==1?2:1),"pending Lua rows sorted by unit ID and grouped");
        lua_pop(L,3);
    }
    effects.grants.clear();
    lua_settop(L,0);lua_pushcfunction(L,ChmLua::getPendingGrants);
    check(!lua_pcall(L,0,1,0) && lua_istable(L,-1) && !lua_objlen(L,-1),"no waiting grants returns empty table");
    lua_settop(L,0);
}
static Message submit(CvGame& game,lua_CFunction method,int a,int b,int c,int d=0) {
    GC.current=&game;
    size_t prior=transport.sent.size();
    lua_settop(L,0);
    lua_pushcfunction(L,method);
    lua_pushinteger(L,a);lua_pushinteger(L,b);lua_pushinteger(L,c);
    if(method==ChmLua::submitUse) lua_pushinteger(L,d);
    check(!lua_pcall(L,method==ChmLua::submitUse?4:3,1,0),"Lua submission");
    check(lua_toboolean(L,-1)!=0 && transport.sent.size()==prior+1,"sent exactly one packet");
    return transport.sent.back();
}
static void deliver(CvGame& game,const Message& m) {
    GC.current=&game;
    const size_t receipts=game.receipts.size();
    CvDllNetMessageHandler().ResponseMoveGreatWorks(m.player,m.city1,m.building1,m.index1,
                                                    m.city2,m.building2,m.index2);
    if(ChmEngine::isCommand(m.index2) && m.player==game.active) {
        const int expect[]={m.player,m.index2,m.city1,m.building1,m.index1,m.city2};
        check(game.receipts.size()==receipts+1 && game.receipts.back().size()==7 &&
              std::equal(expect,expect+6,game.receipts.back().begin()),"local receipt matches complete request");
    } else check(game.receipts.size()==receipts,"no receipt for a remote seat or stock Great Works");
}
// Rules 14 end the CHM block with each major seat's Firaxis CvRandom:
// version, seed, call count, reset count and the release build's debug flag.
static const size_t seatStreamWords=MAX_MAJOR_CIVS*5;
static FDataStream save(CvGame& game) {
    GC.current=&game;FDataStream stream;game.chm.write(stream);return stream;
}
static void same(CvGame& a,CvGame& b) {
    check(save(a).words==save(b).words,"identical CHM state on both peers");
    for(int i=0;i<2;++i)check(a.players[i].treasury.gold==b.players[i].treasury.gold,"identical treasuries");
}
static void replay(CvGame& a,CvGame& b,const Message& m) {
    deliver(a,m);deliver(b,m);same(a,b);
}
static void rejoin(CvGame& game,const FDataStream& snapshot) {
    GC.current=&game;game.chm.reset();
    FDataStream stream=snapshot;game.chm.read(stream);
    check(stream.GetSizeLeft()==0,"consumed exactly one save block");
    game.chm.openTurn(game);
    check(save(game).words==snapshot.words,"rejoin preserved pending draft and saved effects");
}
static void start(CvGame& g,int turn) {
    GC.current=&g;
    if(turn)g.chm.closeTurn(g);
    g.turn=turn;g.chm.openTurn(g);
}
static const chm::Seat& seat(CvGame& g,int p) {return *g.chm.draft().seat(p);}
static int findSlot(CvGame& g,int p,int card) {
    for(int i=0;i<3;++i)if(seat(g,p).slots[i].card==card)return i+1;
    std::fprintf(stderr,"Missing test card %d on seat %d round %d, hand %d %d %d\n",card,p,seat(g,p).round,seat(g,p).slots[0].card,seat(g,p).slots[1].card,seat(g,p).slots[2].card);
    check(false,"expected card offered");return 0;
}
static int prepareSilver21(CvGame& host,CvGame& guest) {
    const chm::Seat& h=seat(guest,1);
    for(int i=0;i<3;++i) if(h.slots[i].card==21) return i+1;
    replay(host,guest,submit(guest,ChmLua::submitReroll,h.round,1,h.revision));
    return findSlot(guest,1,21);
}
static void expectLast(CvGame& g,int action,int player,int card,int other) {
    const chm::Event& e=g.chm.draft().history().back();
    check(e.action==action && e.player==player && e.card==card && e.prize==other,"public ledger actor and target");
}
static bool hasAutoReason(CvGame& game,int player,const char* reason) {
    GC.current=&game;
    lua_settop(L,0);lua_pushcfunction(L,ChmLua::getHistory);
    check(!lua_pcall(L,0,1,0),"read public history through Lua");
    for(size_t i=1;i<=lua_objlen(L,1);++i) {
        lua_rawgeti(L,1,int(i));lua_getfield(L,-1,"player");lua_getfield(L,-2,"reason");
        bool match=lua_tointeger(L,-2)==player && lua_isstring(L,-1) && !std::strcmp(lua_tostring(L,-1),reason);
        lua_pop(L,3);
        if(match)return true;
    }
    return false;
}

static bool readDetail(CvGame& game,int player,int card,int field,int* value=NULL) {
    GC.current=&game;
    lua_settop(L,0);lua_pushcfunction(L,ChmLua::getDetail);
    lua_pushinteger(L,player);lua_pushinteger(L,card);lua_pushinteger(L,field);
    check(!lua_pcall(L,3,1,0),"read detail");
    if(lua_isnil(L,-1))return false;
    if(value)*value=(int)lua_tointeger(L,-1);
    return true;
}

static void wonderRushDetail() {
    CvGame game;
    int city=-1;
    check(!readDetail(game,0,71,8),"No rush record before P11");
    ChmEffects::Owned rush={};rush.player=0; rush.card=71; rush.cityCredits[8]=42;
    game.GetChmEffects().Add(rush);
    check(readDetail(game,0,71,8,&city) && city==42 && !readDetail(game,0,71,9),"P11 identifies the funded Wonder");
    game.active=1;
    check(!readDetail(game,0,71,8),"P11 spending stays private from other players");
    game.players[1].observer=true;
    check(readDetail(game,0,71,8,&city) && city==42,"observer can attribute a P11 completion");
}

static void verifyDraftView(CvGame& game) {
    GC.current=&game;
    const int viewer=game.active;
    for (int player=0;player<2;++player) {
        lua_settop(L,0);lua_pushcfunction(L,ChmLua::getDraft);lua_pushinteger(L,player);
        check(!lua_pcall(L,1,1,0),"read draft through Lua");
        if (player!=viewer) {
            check(lua_isnil(L,-1),"other seat cannot read candidates or reroll flags");
            continue;
        }
        int count=0;
        while(count<3 && seat(game,player).slots[count].card) ++count;
        lua_getfield(L,-1,"canReroll");
        check(lua_isboolean(L,-1) && bool(lua_toboolean(L,-1))==game.chm.canReroll(player),"Lua exposes remaining unseen pool");
        lua_pop(L,1);
        lua_getfield(L,-1,"slots");
        check(lua_objlen(L,-1)==count,"Lua exposes precisely the nonempty private offer slots");
        for (int slot=0;slot<count;++slot) {
            const chm::Slot& actual=seat(game,player).slots[slot];
            lua_rawgeti(L,-1,slot+1);
            lua_getfield(L,-1,"card");lua_getfield(L,-2,"prize");lua_getfield(L,-3,"rerolled");
            check(lua_tointeger(L,-3)==actual.card && lua_tointeger(L,-2)==actual.prize &&
                bool(lua_toboolean(L,-1))==actual.rerolled,"local slot, box prize and reroll state match");
            lua_pop(L,4);
        }
    }

    lua_settop(L,0);lua_pushcfunction(L,ChmLua::getHistory);
    check(!lua_pcall(L,0,1,0),"read filtered history");
    const char* actions[]={"deal","reroll","pick","auto","prize","drop","gift","accept","decline"};
    const std::vector<chm::Event>& events=game.chm.draft().history();
    size_t visible=0;
    for (size_t i=0;i<events.size();++i) {
        const chm::Event& e=events[i];
        if(e.action==chm::DevGrant || e.action==chm::ReplacedOffer) continue;
        if (e.player!=viewer && (e.action==chm::Reroll || e.action==chm::Deal)) continue;
        lua_rawgeti(L,1,int(++visible));
        check(lua_istable(L,-1),"no holes from omitted private rows");
        lua_getfield(L,-1,"action");lua_getfield(L,-2,"player");lua_getfield(L,-3,"card");lua_getfield(L,-4,"prize");
        check(!std::strcmp(lua_tostring(L,-4),actions[e.action]) && lua_tointeger(L,-3)==e.player &&
            lua_tointeger(L,-2)==e.card && lua_tointeger(L,-1)==e.prize,"visible event keeps its actual outcome");
        lua_pop(L,4);
        lua_getfield(L,-1,"slot");lua_getfield(L,-2,"revision");lua_getfield(L,-3,"oldCard");
        if (e.player==viewer)
            check(lua_tointeger(L,-3)==e.slot && lua_tointeger(L,-2)==e.revision &&
                lua_tointeger(L,-1)==e.oldCard,"owner sees original and rerolled cards");
        else
            check(lua_isnil(L,-3) && lua_isnil(L,-2) && lua_isnil(L,-1),
                "public outcome omits other seat's slot and reroll metadata");
        lua_pop(L,4);
    }
    check(lua_objlen(L,-1)==visible,"history contains exactly the rows visible to this player");
    lua_settop(L,0);
}

static bool mayAct(CvGame& game) {
    GC.current=&game;lua_settop(L,0);lua_pushcfunction(L,ChmLua::canAct);
    check(!lua_pcall(L,0,1,0),"query native seat turn");
    return lua_toboolean(L,-1)!=0;
}
static void cannotSubmit(CvGame& game,lua_CFunction method,int a,int b,int c,int d=0) {
    GC.current=&game;const size_t sent=transport.sent.size();lua_settop(L,0);
    lua_pushcfunction(L,method);lua_pushinteger(L,a);lua_pushinteger(L,b);lua_pushinteger(L,c);
    if(method==ChmLua::submitUse)lua_pushinteger(L,d);
    check(!lua_pcall(L,method==ChmLua::submitUse?4:3,1,0) && !lua_toboolean(L,-1) &&
          sent==transport.sent.size(),"inactive or already-ready seat cannot send");
}


// The national treasury and synchronous RNG belong to vanilla CvGame/CvPlayer.
// Capture those independently of the CHM block. The fresh guest starts with
// no draft, unit history, entitlement, choice revision or RNG state.
static CvGame* coldPeer(CvGame& host) {
    FDataStream mod=save(host), vanilla;
    host.jonRand.write(vanilla);
    CvGame* peer=new CvGame();
    peer->regular=host.regular;peer->smallPrismPool=host.smallPrismPool;peer->banNukes=host.banNukes;
    peer->minorCivs=host.minorCivs;
    peer->active=1;peer->turn=host.turn;peer->infantry=host.infantry;
    for(int i=0;i<2;++i)peer->players[i]=host.players[i];
    GC.current=peer;
    peer->chm.read(mod);peer->jonRand.read(vanilla);
    check(mod.GetSizeLeft()==0 && vanilla.GetSizeLeft()==0,"cold guest read both save sections");
    peer->chm.openTurn(*peer);
    same(host,*peer);
    check(host.jonRand.getSeed()==peer->jonRand.getSeed() &&
          host.jonRand.getCallCount()==peer->jonRand.getCallCount(),"cold join did not roll again");
    return peer;
}

// Firaxis runs another machine's command when it arrives and its own a few turn
// slices later, so two machines may apply the same commands in different orders,
// between different vanilla rolls. Each seat draws from its own saved stream, so
// both machines hold the same offers. Each history lists them in its own order.
static void sameSeats(CvGame& a,CvGame& b) {
    const FDataStream x=save(a),y=save(b);
    check(std::equal(x.words.end()-seatStreamWords,x.words.end(),y.words.end()-seatStreamWords),"identical seat streams");
    for(int p=0;p<2;++p) {
        const chm::Seat &s=seat(a,p),&t=seat(b,p);
        check(s.revision==t.revision && s.seen==t.seen && s.owned==t.owned,"identical seat history");
        for(int i=0;i<3;++i)
            check(s.slots[i].card==t.slots[i].card && s.slots[i].prize==t.slots[i].prize,"identical offers on both machines");
    }
}
static void commandOrderAcrossMachines() {
    CvGame west,east;
    west.regular=east.regular=true;east.active=1;
    GC.current=&west;west.init(4242);start(west,0);
    GC.current=&east;east.init(4242);start(east,0);
    same(west,east);
    const unsigned long scheduled=west.jonRand.getCallCount(); // The game-wide round schedule.
    const Message westReroll=submit(west,ChmLua::submitReroll,1,1,seat(west,0).revision);
    const Message eastReroll=submit(east,ChmLua::submitReroll,1,2,seat(east,1).revision);
    west.getJonRandNum(100,"vanilla roll");
    deliver(west,eastReroll);deliver(west,westReroll);
    deliver(east,westReroll);deliver(east,eastReroll);
    east.getJonRandNum(100,"vanilla roll");
    sameSeats(west,east);
    check(west.jonRand.getSeed()==east.jonRand.getSeed() && west.jonRand.getCallCount()==scheduled+1,
          "draft commands leave the game RNG to vanilla");
    const Message later=submit(west,ChmLua::submitReroll,1,2,seat(west,0).revision);
    deliver(west,later);deliver(east,later);sameSeats(west,east);
    std::auto_ptr<CvGame> joined(coldPeer(west));
    replay(west,*joined,submit(west,ChmLua::submitReroll,1,3,seat(west,0).revision));
    std::puts("Passed: rerolls applied in either order around vanilla rolls deal the same cards; streams survive a cold join.");
}

static void expiredHumanTurn() {
    CvGame host;
    host.regular=true;host.timerEnabled=true;
    GC.current=&host;host.init(872);start(host,0);
    host.m_timeSinceGameTurnStart.seconds=71;
    check(!host.hasTurnTimerExpired(0),"Firaxis keeps the timer stopped on T0");
    std::auto_ptr<CvGame> guest(coldPeer(host));
    replay(host,*guest,submit(host,ChmLua::submitPick,1,1,seat(host,0).revision));
    replay(host,*guest,submit(*guest,ChmLua::submitPick,1,1,seat(*guest,1).revision));
    start(host,10);start(*guest,10);same(host,*guest);
    const Message refresh=submit(host,ChmLua::submitReroll,2,1,seat(host,0).revision);
    replay(host,*guest,refresh);
    const chm::Seat original=seat(host,0);
    const FDataStream pending=save(host);
    const ControlTypes endControls[]={CONTROL_ENDTURN,CONTROL_ENDTURN_ALT,CONTROL_FORCEENDTURN};
    GC.current=&host;
    host.m_timeSinceGameTurnStart.seconds=69;
    host.controlAllowed=false;host.doControl(CONTROL_FORCEENDTURN);
    check(!host.pickPrompts,"vanilla input focus prevents a spurious draft prompt");
    host.controlAllowed=true;
    for(int i=0;i<3;++i)host.doControl(endControls[i]);
    check(host.pickPrompts==3 && !host.stockControls && host.chm.hasPendingLocalPick(),
          "three manual controls must choose a card before 70 seconds");
    host.doControl(CONTROL_CENTERONSELECTION);
    check(host.stockControls==1,"ordinary commands still reach vanilla");
    host.m_timeSinceGameTurnStart.seconds=71;
    check(host.hasTurnTimerExpired(0),"real Firaxis simultaneous timer expires at T10");
    host.doControl(CONTROL_FORCEENDTURN);
    check(host.stockControls==2 && host.pickPrompts==3 && save(host).words==pending.words,
          "timer can force completion without modifying a human offer or budget");
    start(host,11);start(*guest,11);same(host,*guest);
    host.m_timeSinceGameTurnStart.seconds=0;
    GC.current=&host;host.doControl(CONTROL_ENDTURN);
    check(host.stockControls==2 && host.pickPrompts==4,"manual end remains gated on next turn");
    host.players[0].human=guest->players[0].human=false;
    start(host,25);start(*guest,25);same(host,*guest);
    guest.reset(coldPeer(host));
    start(host,40);start(*guest,40);same(host,*guest);
    const chm::Seat& restored=seat(*guest,0);
    check(!host.chm.isComputerSeat(0) && !guest->chm.isComputerSeat(0),
          "a disconnected human keeps control of irreversible terrain changes");
    check(restored.round==2 && restored.revision==original.revision && restored.owned==original.owned &&
          restored.seen==original.seen && !restored.locked,"temporary AI takeover did not consume an owed human choice");
    for(int i=0;i<3;++i)
        check(restored.slots[i].card==original.slots[i].card && restored.slots[i].prize==original.slots[i].prize &&
              restored.slots[i].rerolled==original.slots[i].rerolled,"all original private offer fields survive cold join");
    host.players[0].human=guest->players[0].human=true;
    start(host,51);start(*guest,51);
    const FDataStream beforeReplay=save(host);
    replay(host,*guest,refresh);
    check(save(host).words==beforeReplay.words,"late duplicate reroll never restores spent budget");
    replay(host,*guest,submit(host,ChmLua::submitReroll,2,2,restored.revision));
    for (int round=2;round<=4;++round) {
        const chm::Seat& pendingSeat=seat(host,0);
        check(pendingSeat.round==round && !pendingSeat.locked,"oldest outstanding round is actionable");
        const int card=pendingSeat.slots[2].card;
        const Message pick=submit(host,ChmLua::submitPick,round,3,pendingSeat.revision);
        const size_t prior=host.chm.draft().history().size();
        replay(host,*guest,pick);
        const chm::Event& outcome=host.chm.draft().history()[prior];
        check(outcome.action==chm::Pick && outcome.round==round && outcome.card==card && outcome.turn==51,
              "late confirmation records actual turn and original round");
        if(card!=11) check(host.chm.effects().Find(0,card)->stage==chm::stageOfRound(round),
                          "delayed award uses the original round's stage");
        const FDataStream paid=save(host);
        guest.reset(coldPeer(host));
        replay(host,*guest,pick);
        check(save(host).words==paid.words,"double confirmation never repays or opens an extra round");
    }
    GC.current=&host;host.doControl(CONTROL_FORCEENDTURN);
    check(host.stockControls==3 && seat(host,0).owned.size()==4 && !hasAutoReason(host,0,"forced"),
          "all earned choices claimed once, turn released");
    std::puts("Passed: staged BNW end-turn controls and 70s timer, human takeover/reconnect, deferred rounds and original awards.");
}

static void futureDeals() {
    CvGame host;host.regular=true;host.infantry=7;
    GC.current=&host;host.init(873); // A seed whose deals include a unit-granting card.
    start(host,0);
    std::auto_ptr<CvGame> guest(coldPeer(host));
    const int turns[]={0,10,25,40,60,85,110,130};
    bool prism=false,unitSnapshot=false;
    for(int i=0;i<8;++i) {
        if(i) { start(host,turns[i]);start(*guest,turns[i]);same(host,*guest); }
        const chm::Seat& s=seat(host,0);
        if(i<3 && s.tier==2)prism=true;
        Message first=submit(host,ChmLua::submitReroll,s.round,1,s.revision);
        Message other=submit(*guest,ChmLua::submitReroll,s.round,2,seat(*guest,1).revision);
        replay(host,*guest,other);replay(host,*guest,first);
        const unsigned long calls=host.jonRand.getCallCount();
        guest.reset(coldPeer(host));
        verifyDraftView(host);verifyDraftView(*guest);
        replay(host,*guest,first);
        check(host.jonRand.getCallCount()==calls && guest->jonRand.getCallCount()==calls,
              "duplicate request and guest UI do not consume game RNG");
        for(size_t e=0;e<host.chm.draft().history().size();++e)
            if(host.chm.historyUnit((int)e)==7)unitSnapshot=true;
        if(unitSnapshot)host.infantry=guest->infantry=9+i;
        Message lock=submit(*guest,ChmLua::submitPick,s.round,2,seat(*guest,1).revision);
        replay(host,*guest,lock);
        guest.reset(coldPeer(host));
        verifyDraftView(*guest);
        replay(host,*guest,lock);
        replay(host,*guest,submit(host,ChmLua::submitPick,s.round,3,s.revision));
        check(host.jonRand.getSeed()==guest->jonRand.getSeed() &&
              host.jonRand.getCallCount()==guest->jonRand.getCallCount(),"same game RNG after next unseen deal");
    }
    check(prism && host.chm.draft().seat(1)->owned.size()==8,"cold guest completed all eight rounds");
    bool originalUnit=false;
    for(size_t e=0;e<host.chm.draft().history().size();++e)
        if(guest->chm.historyUnit((int)e)==7)originalUnit=true;
    check(unitSnapshot && originalUnit,"public historical unit survives a changed live preview");
    std::puts("Passed: fresh peer from pending/locked saves, 8 future rounds, Firaxis CvRandom save/restore and public unit snapshot.");
}

static void appendedGoldOnTwoPeers() {
    bool onDeal=false,onRefresh=false;
    for(unsigned seed=1;seed<=1000 && !(onDeal && onRefresh);++seed) {
        CvGame host;host.regular=true;GC.current=&host;host.init(seed);start(host,0);
        const chm::Seat& hand=seat(host,0);
        if(hand.tier!=1) continue;
        std::auto_ptr<CvGame> guest(coldPeer(host));
        int slot=0;
        while(slot<3 && hand.slots[slot].card!=91) ++slot;
        if(slot<3) onDeal=true;
        else {
            if(onRefresh) continue;
            replay(host,*guest,submit(host,ChmLua::submitReroll,1,1,hand.revision));
            if(hand.slots[0].card!=91) continue;
            slot=0;onRefresh=true;
        }
        replay(host,*guest,submit(host,ChmLua::submitPick,1,slot+1,hand.revision));
        guest.reset(coldPeer(host));
        check(guest->chm.draft().owns(0,91) && guest->chm.effects().Find(0,91)->stage==0,
              "G31 survives a cold two-peer join after its actual deal or refresh");
    }
    check(onDeal && onRefresh,"G31 enters the gold pool for both initial offers and refreshes");
}

static void privateSupplyBox() {
    for (unsigned seed=1;seed<=1000;++seed) {
        CvGame game;game.regular=true;GC.current=&game;game.init(seed);start(game,0);
        const chm::Seat& offered=seat(game,1);
        for (int slot=0;slot<3;++slot) if (offered.slots[slot].card==56) {
            int prize=-1;
            verifyDraftView(game);
            check(readDetail(game,1,56,0,&prize) && prize==-1,"unselected opponent's box has no public prize");
            game.active=1;verifyDraftView(game);
            deliver(game,submit(game,ChmLua::submitPick,1,slot+1,offered.revision));
            game.active=0;verifyDraftView(game);
            expectLast(game,chm::Pick,1,56,offered.slots[slot].prize);
            return;
        }
    }
    check(false,"test must cover an opposing supply box offer");
}

static void publicAirliftOrder() {
    for(unsigned seed=1;seed<=1000;++seed) {
        CvGame host;host.regular=true;GC.current=&host;host.init(seed);start(host,0);
        const chm::Seat& hand=seat(host,0);
        int slot=0;
        while(slot<3 && hand.slots[slot].card!=88) ++slot;
        if(slot==3) continue;
        std::auto_ptr<CvGame> guest(coldPeer(host));
        replay(host,*guest,submit(host,ChmLua::submitPick,1,slot+1,hand.revision));
        replay(host,*guest,submit(host,ChmLua::submitUse,88,7,0,0));
        check(host.activationNotices.empty() && guest->activationNotices.empty() && !readDetail(*guest,0,88,2),
              "Chronoshift selection stays private before marking");
        guest.reset(coldPeer(host));
        check(guest->chm.effects().Find(0,88)->usedTargets==std::vector<int>(1,7),"Chronoshift roster survives a rejoin");
        const Message mark=submit(host,ChmLua::submitUse,88,10,-1,1);
        replay(host,*guest,mark);
        expectLast(*guest,chm::DropWarning,0,88,10);
        const int notice[]={0,88,10};
        check(host.activationNotices.size()==1 && host.activationNotices[0]==std::vector<int>(notice,notice+3) &&
              host.activationNotices==guest->activationNotices,"both peers receive the same airdrop notice with its target");
        int target=-1,turn=-1;
        check(readDetail(*guest,0,88,0,&target) && target==10 &&
              readDetail(*guest,0,88,1,&turn) && turn==2,"both peers see the confirmed marker and landing turn");
        const FDataStream issued=save(host);
        guest.reset(coldPeer(host));
        replay(host,*guest,mark);
        replay(host,*guest,submit(host,ChmLua::submitUse,88,10,-1,2));
        replay(host,*guest,submit(host,ChmLua::submitUse,88,-1,-3,2));
        check(host.activationNotices.size()==1 && guest->activationNotices.empty(),
              "loading and rejected uses do not announce the airdrop again");
        check(save(host).words==issued.words && host.chm.useRevision(0)==2,
              "marker cannot be repeated, replaced or manually triggered after rejoin");
        return;
    }
    check(false,"P28 needed for public marker regression");
}

static void publicAugmentActivations() {
    CvGame host;start(host,0);
    host.minorCivs=1;
    const int camp=ChmSpecials::BarbarianCamp;
    const int cards[]={664,477,268,670,camp};
    const int owners[]={0,1,0,1,0};
    for(size_t i=0;i<sizeof(cards)/sizeof(cards[0]);++i) {
        host.onlyCard=cards[i];
        check(host.chm.bonus(host.players[owners[i]],chm::tierOf(cards[i]),4),"grant an announced augment");
    }
    std::auto_ptr<CvGame> guest(coldPeer(host));
    replay(host,*guest,submit(host,ChmLua::submitUse,664,-1,1,0));
    check(!host.receipts.back().back(),"Iron Curtain requires a marked unit");
    replay(host,*guest,submit(host,ChmLua::submitUse,664,7,0,0));
    check(host.receipts.back().back() && host.activationNotices.empty() && guest->activationNotices.empty(),
          "marking an Iron Curtain unit does not announce activation");
    const int mark[]={0,664,7,0};
    check(host.chosenUnits==guest->chosenUnits && host.chosenUnits.size()==1 && host.chosenUnits[0]==std::vector<int>(mark,mark+4),
          "an accepted action reports its unit once on each peer; a rejected one does not");
    for(int peer=0;peer<2;++peer) {
        GC.current=peer ? guest.get() : &host;
        lua_settop(L,0);lua_pushcfunction(L,ChmLua::getIronCurtain);lua_pushinteger(L,0);
        check(!lua_pcall(L,1,1,0),"read Iron Curtain through Lua");
        lua_getfield(L,-1,"marked");lua_getfield(L,-2,"shielded");
        check(lua_objlen(L,-2)==(peer ? 0u : 1u) && lua_objlen(L,-1)==0,"only the owner sees units marked for Iron Curtain");
    }

    const Message shield=submit(host,ChmLua::submitUse,664,-1,1,1);
    const Message duel=submit(*guest,ChmLua::submitUse,477,0,0,0);
    replay(host,*guest,duel);
    replay(host,*guest,shield);
    replay(host,*guest,shield);
    replay(host,*guest,submit(host,ChmLua::submitUse,268,MAX_MAJOR_CIVS,0,2));
    replay(host,*guest,submit(*guest,ChmLua::submitUse,670,0,268,1));
    replay(host,*guest,submit(host,ChmLua::submitUse,camp,12,0,3));
    replay(host,*guest,submit(host,ChmLua::submitUse,camp,13,0,3));

    const int expected[][3]={{1,477,-1},{0,664,-1},{0,268,-1},{1,670,-1},{0,camp,13}};
    check(host.activationNotices==guest->activationNotices && host.activationNotices.size()==5,
          "both peers see one public notice per confirmed activation");
    for(size_t i=0;i<host.activationNotices.size();++i)
        check(host.activationNotices[i]==std::vector<int>(expected[i],expected[i]+3),
              "each notice identifies the caster and augment, and a camp notice has its target");
    std::puts("Passed: public augment activations on both peers, private Iron Curtain selections, and rejected replay.");
}

// Nine or ten Prismatic cards for eight Prismatic rounds.
static void scarceOffers(bool lateNuclearBan) {
    CvGame host;
    host.smallPrismPool=true;
    start(host,0);
    std::auto_ptr<CvGame> guest(coldPeer(host));
    const int turns[]={0,10,25,40,60,85,110,130};
    std::set<int> passed;
    bool returned=false,refused=false,nuclear=false;
    for (int r=0;r<8;++r) {
        if (r==6) host.banNukes=guest->banNukes=lateNuclearBan;
        if (r) {start(host,turns[r]);start(*guest,turns[r]);}
        const chm::Seat& current=seat(host,0);
        std::set<int> shown;
        for(int i=0;i<3 && current.slots[i].card;++i) {
            const int card=current.slots[i].card;
            check(!current.owned.count(card) && shown.insert(card).second,"a scarce hand holds different cards that the player doesn't own");
            returned|=passed.count(card)!=0;
            nuclear|=card==87;
        }
        check(current.round==r+1 && shown.size()==(r<7 ? 3u : 2u),"cards passed over in earlier rounds fill a scarce hand");
        verifyDraftView(host);
        GC.current=&host;
        const bool possible=host.chm.canReroll(0);
        const FDataStream before=save(host);
        replay(host,*guest,submit(host,ChmLua::submitReroll,r+1,1,current.revision));
        check(host.receipts.back().back()==possible,"a scarce refresh needs a card that this round has not shown");
        if(possible) check(!current.owned.count(current.slots[0].card) && shown.insert(current.slots[0].card).second,"a refresh shows another card");
        else {refused=true;check(save(host).words==before.words,"rejected empty-pool refresh preserves full saved state");}
        guest.reset(coldPeer(host));
        passed.insert(shown.begin(),shown.end());
        replay(host,*guest,submit(host,ChmLua::submitPick,r+1,1,current.revision));
    }
    check(returned && refused && seat(host,0).owned.size()==8,"every scarce round gives a card");
    check(!(lateNuclearBan && nuclear),"banned nuclear weapons stay out of a scarce hand");
    std::puts("Passed: real Lua 3/2-card offers, returning cards in eight prismatic rounds, unavailable refresh and cold join.");
}

static void verifyRulesHeader(CvGame& game) {
    FDataStream stream=save(game);
    std::string from;int rules;stream >> from >> rules;
    check(!from.empty() && rules==18 && stream.words[stream.words.size()-seatStreamWords-9]==3,
          "rules, build and both human seats saved");
    const size_t rulesOffset=stream.cursor-1;
    stream.words[rulesOffset]=rules+1;stream.cursor=0;
    CvGame fresh;
    bool mismatch=false;
    try { fresh.chm.read(stream); }
    catch(const std::runtime_error& error) { mismatch=std::string(error.what()).find(from)!=std::string::npos; }
    check(mismatch,"wrong rules reports the originating package");
}

static void highlandsDraft(const char* script,bool allowed,int prismatic,int gold) {
    CvGame game;
    game.mapScript=script;
    game.players[1].human=false;
    // The first prismatic deal has one candidate.
    game.onlyCard=prismatic;
    start(game,0);start(game,10);start(game,25);
    for(int id=0;id<2;++id) {
        const chm::Seat* hand=game.chm.draft().seat(id);
        // AI players never draw P04.
        const bool offered=allowed && (id==0 || chm::allowedForAI(prismatic));
        check((hand && hand->slots[0].card==prismatic)==offered,"Highlands excludes P13 and P04 for human and AI seats");
    }
    if(allowed) deliver(game,submit(game,ChmLua::submitPick,3,1,seat(game,0).revision));
    game.chm.closeTurn(game);
    check(game.chm.draft().owns(1,prismatic)==(allowed && chm::allowedForAI(prismatic)),"AI cannot acquire P13 or P04 on Highlands");

    // Give the player an ordinary gold card, then leave one Highlands exclusion in the pool.
    game.onlyCard=42;game.turn=40;game.chm.openTurn(game);
    check(seat(game,0).slots[0].card==42,"ordinary gold still offered on Highlands");
    game.onlyCard=gold;
    deliver(game,submit(game,ChmLua::submitReroll,4,1,seat(game,0).revision));
    check(seat(game,0).slots[0].card==(allowed ? gold : 42),"Highlands excludes G33 and G40 on reroll");

    CvGame solo;
    solo.networkGame=false;solo.mapScript=script;
    start(solo,0);
    solo.onlyCard=gold;
    check(solo.chm.bonus(solo.players[0],1,4)==allowed,"Highlands excludes G33 and G40 from single-player random rewards");
}

static void polarOffers() {
    CvGame game;start(game,0);
    CvPlayer& p=game.players[0];
    CvPlot& center=*plotXYWithRangeCheck(0,0,0,0,10);
    center.terrain=GC.getInfoTypeForString("TERRAIN_TUNDRA");
    game.onlyCard=149;
    check(!game.chm.bonus(p,1,1),"G60 requires a city even with a Settler on Tundra");
    game.players[1].cities.resize(1);
    check(game.chm.bonus(game.players[1],1,1),"G60 includes terrain under the City Center");
    center=CvPlot();
    CvPlot& edge=*plotXYWithRangeCheck(16,0,10,0,10);
    edge.owner=1;edge.revealed=false;
    edge.terrain=GC.getInfoTypeForString("TERRAIN_SNOW");
    p.cities.resize(1);p.cities[0].tile.x=15;
    check(!game.chm.bonus(p,1,3),"G60 excludes Snow eleven tiles away");
    game.onlyCard=157;
    edge.feature=GC.getInfoTypeForString("FEATURE_ICE");
    check(!game.chm.bonus(p,2,3),"P37 excludes ice eleven tiles away");
    p.cities.resize(2);p.cities[1].tile.x=16;
    check(!game.chm.bonus(p,2,2) && game.chm.bonus(p,2,3),"P37 opens in round three with foreign ice ten tiles from an inland second city");
    edge.feature=-2;
    game.onlyCard=149;
    check(game.chm.bonus(p,1,3),"G60 includes unseen foreign Snow ten tiles from the second city");
    edge=CvPlot();
    game.onlyCard=162;
    check(!game.chm.bonus(p,2,3) && game.chm.bonus(p,2,4),"P42 first enters the pool in round four");
}

// Seed 5's first seat roll falls between 1/3 and 1/2. Against one ordinary
// lower-numbered card this draw wins at weight 2, but loses at weight 1.
static bool terrainDraw(int card,int seed=5,bool settled=false) {
    CvGame game;
    game.onlyCard=14; // Gold only, so the Silver opening consumes no seat rolls.
    game.init(seed);start(game,0);
    if(settled) game.players[0].cities.resize(1);
    const int tier=chm::tierOf(card);
    game.onlyCard=card;
    game.secondCard=tier==0 ? 4 : tier==1 ? 14 : 65;
    check(game.chm.bonus(game.players[0],tier,5),"ordinary alternative available");
    return game.chm.draft().owns(0,card);
}

static void terrainOffers() {
    CvPlot& tile=*plotXYWithRangeCheck(0,0,3,0,3);
    tile.terrain=GC.getInfoTypeForString("TERRAIN_TUNDRA");
    check(terrainDraw(123) && terrainDraw(123,5,true),"G32 favored near a starting Settler or city");
    // Seed 9 is between 1/4 and 1/3. Only civilization-specific cards win it.
    check(!terrainDraw(123,9) && terrainDraw(261,9),"terrain weight two and civilization weight three");
    tile.feature=GC.getInfoTypeForString("FEATURE_FOREST");
    check(!terrainDraw(123) && !terrainDraw(48),"forested Tundra and ordinary Forest do not trigger extra weight");
    tile.feature=GC.getInfoTypeForString("FEATURE_JUNGLE");
    check(terrainDraw(13) && terrainDraw(48),"Jungle favors both Woodland cards");
    tile.improvement=GC.getInfoTypeForString("IMPROVEMENT_FARM");
    check(!terrainDraw(13) && terrainDraw(48),"S13 needs unimproved Jungle");
    tile=CvPlot();
    tile.resource=RESOURCE_SUGAR;
    check(terrainDraw(110) && terrainDraw(562) && !terrainDraw(16),"Sugar favors only Plantation bonuses");
    tile.revealed=false;
    check(!terrainDraw(110) && !terrainDraw(562),"unrevealed Sugar has ordinary weight");
    tile.revealed=true;tile.resource=RESOURCE_IVORY;
    check(terrainDraw(16) && !terrainDraw(562),"Ivory favors Camps");
    tile.owner=1;
    check(!terrainDraw(16),"foreign Ivory cannot favor Camps");
    tile.owner=NO_PLAYER;tile.resource=RESOURCE_BANANA;
    check(!terrainDraw(110) && !terrainDraw(562),"Bananas do not add luxury weight");
    tile.resource=RESOURCE_DEER;
    check(!terrainDraw(16) && terrainDraw(158),"Desert Deer favors P38 but is not a Camp luxury");
    tile.resource=RESOURCE_ARTIFACT;
    check(!terrainDraw(158),"antiquity sites do not favor Desert Caravan");
    tile=CvPlot();
    std::puts("Passed: terrain and luxury weights on opening and settled sites, with civilization priority preserved.");
}

static void expansionStateAndEligibility() {
    CvGame host;host.regular=true;GC.current=&host;host.init(125);start(host,0);
    CvGame gates;start(gates,0);gates.onlyCard=261;
    for(int id=0;id<2;++id) gates.chm.bonus(gates.players[id],1,6);
    check(gates.chm.draft().owns(0,261) && !gates.chm.draft().owns(1,261),"Assyrian entitlement belongs only to Assyria");
    gates.onlyCard=465;
    for(int id=0;id<2;++id) gates.chm.bonus(gates.players[id],1,6);
    check(!gates.chm.draft().owns(0,465) && gates.chm.draft().owns(1,465),"German entitlement belongs only to Germany");
    gates.onlyCard=562;
    CvPlot& sugar=*plotXYWithRangeCheck(0,0,3,0,3);
    check(!gates.chm.bonus(gates.players[0],1,1),"G162 needs a Plantation resource");
    sugar.resource=RESOURCE_SUGAR;sugar.owner=1;
    check(!gates.chm.bonus(gates.players[0],1,1),"G162 ignores foreign Sugar");
    sugar.owner=NO_PLAYER;
    check(gates.chm.bonus(gates.players[0],1,1),"G162 accepts unclaimed Sugar near the starting Settler");
    gates.players[1].cities.resize(1);sugar.owner=1;
    check(gates.chm.bonus(gates.players[1],1,8),"G162 accepts owned Sugar near a city in round eight");
    sugar=CvPlot();
    gates.onlyCard=526;gates.chm.bonus(gates.players[0],1,6);
    check(!gates.chm.draft().owns(0,526),"single-player-only choice omitted from multiplayer");
    gates.networkGame=false;gates.chm.bonus(gates.players[0],1,6);check(gates.chm.draft().owns(0,526),"same award legal in single-player");
    GC.current=&host;
    for(int active=-1;active<2;++active) {
        host.active=active;lua_settop(L,0);lua_pushcfunction(L,ChmLua::getWonderRaces);
        check(!lua_pcall(L,0,1,0) && lua_objlen(L,-1)==(active==0 ? 3 : 0),"wonder reports belong to the active owner");
        if(active==0) {
            const int expected[][3]={{3,0,5},{3,1,9},{4,0,-1}};
            for(int line=0;line<3;++line) {
                lua_rawgeti(L,1,line+1);lua_getfield(L,-1,"building");lua_getfield(L,-2,"player");lua_getfield(L,-3,"turns");
                check(lua_tointeger(L,-3)==expected[line][0] && lua_tointeger(L,-2)==expected[line][1] &&
                      lua_tointeger(L,-1)==expected[line][2],"wonder report gives owner and rival ETAs, including stalled second wonder");
                lua_pop(L,4);
            }
        }
    }
    host.active=0;
    ChmPoolP::World& world=host.chm.poolPWorld();
    world.trainedTypes.insert(std::make_pair(4,7));
    world.trainedTypes.insert(std::make_pair(4,12));
    world.trainedTypes.insert(std::make_pair(8,7));
    world.workOrigins[8]=13;world.wonderEras[std::make_pair(4,5)]=3;
    const int capital[]={26,1400,900,600,3700};
    host.chm.effects().lastCapitalYields[1].assign(capital,capital+5);
    int slot=1;int selected=seat(host,0).slots[0].card;
    deliver(host,submit(host,ChmLua::submitPick,1,slot,seat(host,0).revision));
    ChmEffects::Grant a={0,6,-1,10,selected},b={1,6,-1,10,selected},c={0,6,-1,10,0};
    host.chm.effects().grants.push_back(a);host.chm.effects().grants.push_back(b);host.chm.effects().grants.push_back(c);
    // A rejoining player has spent the first Long Count choice and still has the second.
    host.onlyCard=748;
    check(host.chm.bonus(host.players[0],2,4),"round four Long Count award");
    host.onlyCard=0;
    ChmEffects::Owned* dates=host.chm.effects().Find(0,748);
    dates->lastTurn=42;dates->aux=48;dates->charges=1;dates->usedTargets.push_back(8);
    std::auto_ptr<CvGame> guest(coldPeer(host));
    const ChmEffects::Owned* restored=guest->chm.effects().Find(0,748);
    check(restored && restored->lastTurn==42 && restored->aux==48 && restored->charges==1 &&
          restored->usedTargets==dates->usedTargets && !guest->chm.effects().Find(1,748),
          "calendar dates, remaining award and excluded first class survive cold join for the correct seat");
    check(guest->chm.poolPWorld().trainedTypes==world.trainedTypes &&
          guest->chm.poolPWorld().wonderEras==world.wonderEras && guest->chm.poolPWorld().workOrigins==world.workOrigins &&
          guest->chm.effects().lastCapitalYields[1]==host.chm.effects().lastCapitalYields[1],
          "world provenance and previous-turn diplomatic capital output survive a cold join");
    GC.current=&host;check(host.chm.removeCard(host.players[0],selected,1),"remove owned card from host");
    GC.current=guest.get();check(guest->chm.removeCard(guest->players[0],selected,1),"remove owned card from rejoined peer");
    same(host,*guest);
    check(host.chm.effects().grants.size()==2 && host.chm.effects().grants[0].player==1 &&
          host.chm.effects().grants[1].player==0 && host.chm.effects().grants[1].sourceCard==0,
          "revoking cancels only this player's still-undelivered rewards from this card");
    std::puts("Passed: exclusive seat and multiplayer gates, nonempty rules-13 world state, grant provenance and revocation across two peers.");
}

static void speedAndLegacyCalendar() {
    CvGame host,guest;
    host.regular=guest.regular=true;
    host.speed.research=300;
    GC.current=&host;
    lua_settop(L,0);lua_pushcfunction(L,ChmLua::getRoundTurns);
    check(!lua_pcall(L,0,2,0),"read both round arrays before the opening hand");
    lua_rawgeti(L,1,8);lua_rawgeti(L,2,8);
    check(lua_tointeger(L,-2)==582 && lua_tointeger(L,-1)==8,"Marathon UI advertises actual T582 at stage eight");
    FDataStream unstarted=save(host);
    GC.current=&guest;guest.chm.read(unstarted);
    start(host,0);start(guest,0);same(host,guest);
    start(host,10);start(guest,10);
    check(!host.chm.draft().due(15) && host.chm.draft().due(45),"T10 cannot start the second Marathon round");
    start(host,45);start(guest,45);start(host,112);start(guest,112);
    rejoin(guest,save(host));
    start(host,113);start(guest,113);
    for(int round=1;round<=3;++round) {
        const chm::Seat& hand=seat(host,0);
        const int dates[]={0,45,112};
        check(hand.round==round && hand.turn==dates[round-1],"deferred hands retain the deal date after a Marathon cold join");
        replay(host,guest,submit(host,ChmLua::submitPick,round,1,hand.revision));
    }
    check(host.chm.draft().due(179),"next scaled round resumes after settling the backlog");

    CvGame quick;
    start(quick,0);
    FDataStream old=save(quick);
    std::string build;int rule,wordCount;
    old >> build >> rule >> wordCount;
    const size_t header=old.cursor;
    old.words[header-2]=11;old.words[header-1]=wordCount-1;old.words[header]=4;
    old.words.erase(old.words.begin()+header+4+8); // rules 11 had no research percentage.
    old.words.resize(old.words.size()-seatStreamWords-4); // No rules-13 world tables or rules-14 seat streams.
    old.cursor=0;
    GC.current=&host;host.chm.reset();host.chm.read(old);
    check(host.chm.draft().due(10) && !host.chm.draft().due(45),"rules 11 retains its fixed eight-round calendar on Marathon");
    start(host,10);
    rejoin(guest,save(host));
    check(guest.chm.draft().due(25),"upgraded legacy calendar survives another save");
    std::puts("Passed: Marathon before T0, Firaxis Lua calendar, deferred cold join and legacy eight-round save.");
}

static void alphaFile(const char* bytes,bool locked) {
    std::ifstream input(bytes,std::ios::binary);
    FDataStream stream;int word;
    while(input.read((char*)&word,4))stream.words.push_back(word);
    CvGame game;GC.current=&game;game.chm.read(stream,2);
    const chm::Seat& s=seat(game,0);
    check(s.round==1 && s.turn==0 && s.tier==0 && s.slots[0].card==4 &&
          s.slots[1].card==11 && s.slots[2].card==9,"real alpha5 S11 fixture offers");
    check(s.locked==(locked?11:0) && s.revision==(locked?4:3) && s.seen.size()==3 &&
          (s.owned.count(11)>0)==locked,"real alpha5 pending and locked seat");
    for(int i=0;i<3;++i)check(!s.slots[i].rerolled,"actual initial file has no rerolls");
    check(game.chm.draft().history().size()==(locked?7u:6u),"real public event count");
    FDataStream current=save(game);
    std::string build;int version=0;current >> build >> version;
    current.cursor=0;
    CvGame restored;GC.current=&restored;restored.chm.read(current);
    const chm::Seat& peer=seat(restored,0);
    check(!current.GetSizeLeft() && peer.seen==s.seen && peer.owned==s.owned && peer.locked==s.locked &&
          restored.chm.draft().turnOf(4)==50 && restored.chm.draft().powerRound(4)==5,
          "converted alpha5 save retains six-round calendar and promised amounts");
    std::printf("Read real alpha5 fixture: locked=%d, revision=%d, %u legacy CHM bytes preserved.\n",
                s.locked,s.revision,(unsigned)(stream.cursor*sizeof(int)));
}

static void portMigrationAfterLoad() {
    // The current owner need not hold G163 for the city to contain a stranded Harbor.
    CvGame original;
    start(original,0);
    FDataStream current=save(original),legacy=current;
    std::string build;int rules;
    legacy >> build >> rules;
    check(rules==18 && original.chm.effects().owned.empty(),"fresh save includes the P114 training history");
    // The previous two versions have no training history. The empty count precedes snapshots, seat streams and the audit flag.
    legacy.words.erase(legacy.words.end()-seatStreamWords-3);
    const size_t header=legacy.cursor-1;
    legacy.words[header]=17;legacy.cursor=0;
    CvGame dev48;GC.current=&dev48;dev48.chm.read(legacy);
    check(dev48.chm.poolPWorld().trainedTypes.empty() && save(dev48).words==current.words,
          "rules 17 gains an empty city training history and preserves all other fields");
    legacy.words[header]=16;legacy.cursor=0;

    const int before=ChmEngineering::portRefreshes;
    CvGame pending;GC.current=&pending;pending.finalReady=false;
    pending.chm.read(legacy);
    pending.chm.finishLoadedMigration();
    FDataStream early=save(pending);
    check(ChmEngineering::portRefreshes==before && early.words==legacy.words,
          "pre-world resave preserves rules 16 and its entire save block");

    CvGame resumed;GC.current=&resumed;resumed.chm.read(early);
    resumed.chm.finishLoadedMigration();resumed.chm.finishLoadedMigration();
    FDataStream converted=save(resumed);
    check(ChmEngineering::portRefreshes==before+1 && converted.words==current.words,
          "loaded ports refresh once and gain empty training history");
    CvGame clean;GC.current=&clean;clean.chm.read(converted);
    clean.chm.finishLoadedMigration();
    check(ChmEngineering::portRefreshes==before+1,"current reload leaves suspended ports alone");
}

static void terrainMigrationAfterLoad() {
    CvGame original;
    start(original,0);
    ChmEffects::Owned old;
    old.player=0;old.card=13;old.stage=1;old.charges=2;old.target=-1;old.aux=0;old.lastTurn=-1;
    original.chm.effects().Add(old);
    FDataStream previous=save(original);
    std::string name;int rules;
    previous >> name >> rules;
    previous.words[previous.cursor-1]=8;previous.cursor=0;
    previous.words.resize(previous.words.size()-seatStreamWords-8); // v3 lacked the migration flags, rules-13 tables, seat streams and the rules-15 flag.
    CvGame pending;GC.current=&pending;
    pending.finalReady=false;
    pending.chm.read(previous,3);
    pending.chm.finishLoadedMigration();
    check(!pending.migrationCount && pending.chm.effects().Find(0,13)->charges==2,
          "map-dependent legacy conversion waits until the world is ready");
    FDataStream interrupted=save(pending);
    interrupted >> name >> rules;check(rules==16 && interrupted.words[interrupted.words.size()-seatStreamWords-5]==1 && interrupted.words.back()==1,"early resave still requests legacy refresh");
    interrupted.cursor=0;
    CvGame resumed;GC.current=&resumed;
    resumed.chm.read(interrupted);
    resumed.chm.finishLoadedMigration();resumed.chm.finishLoadedMigration();
    check(resumed.eightRoundCount==1 && resumed.migrationCount==1 && resumed.auditCount==1 && !resumed.chm.effects().Find(0,13)->charges,
          "first completed world update migrates the old passive once");
    FDataStream current=save(resumed);
    current >> name >> rules;check(rules==18 && !current.words[current.words.size()-seatStreamWords-6] && !current.words.back(),"completed terrain refresh saves new rules");
    current.cursor=0;
    CvGame clean;GC.current=&clean;clean.chm.read(current);
    clean.chm.finishLoadedMigration();
    check(!clean.migrationCount && !clean.reviewCount && !clean.eightRoundCount && !clean.auditCount,"reloading the new rules never repeats migration");
    previous.cursor=0;previous >> name >> rules;previous.words[previous.cursor-1]=9;previous.cursor=0;
    CvGame prior;GC.current=&prior;prior.finalReady=false;prior.chm.read(previous,3);
    prior.chm.finishLoadedMigration();
    FDataStream delay=save(prior);delay >> name >> rules;
    check(rules==16 && delay.words[delay.words.size()-seatStreamWords-5]==1 && !prior.reviewCount,"pre-world resave retains rules9 for new review migration");
    CvGame ready;GC.current=&ready;delay.cursor=0;ready.chm.read(delay);
    ready.chm.finishLoadedMigration();ready.chm.finishLoadedMigration();
    check(ready.reviewCount==1 && !ready.migrationCount,"rules9 review conversion executes once without rules8 conversion");
}

static void replayMultiplayerG04(const char* bytes) {
    // Firaxis stores the version-3 Build ID as a counted byte string. The
    // fixture stream represents strings as ints; all following CHM fields are ints.
    std::ifstream input(bytes,std::ios::binary);
    int length=0;
    input.read((char*)&length,4);
    check(length==12,"alpha9 saved Build ID length");
    std::string build(length,'\0');
    input.read(&build[0],length);
    check(build=="0.1.0-alpha9","alpha9 multiplayer saved Build ID");
    FDataStream stream;
    stream << build;
    int word=0;
    while(input.read((char*)&word,4)) stream.words.push_back(word);

    CvGame host,guest;
    host.regular=guest.regular=true;
    host.jonRand.init(1234);guest.jonRand.init(1234);
    guest.active=1;
    GC.current=&host;
    host.chm.read(stream,3);
    stream.cursor=0;GC.current=&guest;guest.chm.read(stream,3);
    same(host,guest);
    const chm::Seat& player=seat(guest,1);
    check(player.round==1 && player.turn==0 && player.revision==3 && !player.locked &&
          player.slots[2].card==34,"original T0 G04 is pending in seat 1 slot 3");
    verifyDraftView(host);verifyDraftView(guest);
    for (int slot=1;slot<=2;++slot) {
        replay(host,guest,submit(guest,ChmLua::submitReroll,1,slot,slot+2));
        check(guest.receipts.back().back() && player.slots[slot-1].rerolled &&
              player.slots[2].card==34,"peer accepts reroll without changing G04");
    }
    Message pick=submit(guest,ChmLua::submitPick,1,3,5);
    replay(host,guest,pick);
    check(guest.receipts.back().back() && player.locked==34 && player.revision==6,"G04 lock confirmed to seat 1");
    FDataStream saved=save(host);
    rejoin(guest,saved);verifyDraftView(guest);verifyDraftView(host);
    replay(host,guest,pick);
    check(!guest.receipts.back().back() && save(guest).words==saved.words,"reconnect and duplicate do not grant again");
    expectLast(guest,chm::Pick,1,34,0);
    const chm::Seat& restored=seat(guest,1);
    check(restored.owned.count(34) && restored.slots[0].rerolled && restored.slots[1].rerolled &&
          !restored.slots[2].rerolled && restored.locked==34,"save restores both rerolls and the confirmed pick");
    std::puts("Passed: actual multiplayer T0 CHM block, seat 1 rerolled slots 1/2, locked G04 in slot 3, saved, rejoined and rejected replay.");
}

// Seat -1 leaves the Lua argument out, so the binding picks the signed-in seat.
static bool requestDev(CvGame& game,lua_CFunction binding,int card,int round,int seat) {
    GC.current=&game;
    const size_t before=transport.sent.size();
    lua_settop(L,0);lua_pushcfunction(L,binding);
    lua_pushinteger(L,card);
    if(binding==ChmLua::devGrant)lua_pushinteger(L,round);
    if(seat!=-1)lua_pushinteger(L,seat);
    check(!lua_pcall(L,lua_gettop(L)-1,1,0),"call actual developer Lua binding");
    const bool sent=lua_toboolean(L,-1)!=0;
    check(transport.sent.size()==before+(sent ? 1 : 0),"reported sync packet status");
    return sent;
}
static bool requestDevGrant(CvGame& game,int card,int round,int seat=-1) {
    return requestDev(game,ChmLua::devGrant,card,round,seat);
}
static bool requestDevRevoke(CvGame& game,int card,int seat=-1) {
    return requestDev(game,ChmLua::devRevoke,card,0,seat);
}
static Message submitDev(CvGame& game,int card,int round,int seat=-1) {
    check(requestDevGrant(game,card,round,seat),"test grant submitted");
    return transport.sent.back();
}
static Message submitRevoke(CvGame& game,int card,int seat=-1) {
    check(requestDevRevoke(game,card,seat),"test removal submitted");
    return transport.sent.back();
}
static bool lastAccepted(CvGame& game) {return game.receipts.back().back()!=0;}
// Iron Curtain removed after a unit was marked but before activation, by the developer panel or by
// Flip the Table. Removal moves the last stored augment into its place; nothing may still refer to it.
// Only the developer build sends the panel's removal.
static void removeMarkedIronCurtain() {
    for(int flip=chm::developerBuild() ? 0 : 1;flip<2;++flip) {
        CvGame host;start(host,0);
        const int cards[]={664,477,670},owners[]={0,0,1};
        for(int i=0;i<3;++i) {
            host.onlyCard=cards[i];
            check(host.chm.bonus(host.players[owners[i]],chm::tierOf(cards[i]),4),"grant Iron Curtain and later augments");
        }
        std::auto_ptr<CvGame> guest(coldPeer(host));
        replay(host,*guest,submit(host,ChmLua::submitUse,664,7,0,0));
        check(lastAccepted(host),"mark a unit for Iron Curtain");
        if(flip) replay(host,*guest,submit(*guest,ChmLua::submitUse,670,0,664,0));
        else replay(host,*guest,submitRevoke(host,664,0));
        check(lastAccepted(host),"remove Iron Curtain with a unit marked");
        for(int peer=0;peer<2;++peer) {
            CvGame& game=peer ? *guest : host;GC.current=&game;
            const ChmEffects::Owned* duel=game.GetChmEffects().Find(0,477);
            const ChmEffects::Owned* table=game.GetChmEffects().Find(1,670);
            check(!game.GetChmEffects().Find(0,664) && !game.chm.draft().owns(0,664) && duel && duel->card==477 &&
                  duel->player==0 && table && table->card==670 && table->player==1,
                  "Iron Curtain is gone and the augments stored after it are intact");
            std::vector<int> marked,shielded;ChmConcept::IronCurtain(0,marked,shielded);
            CvUnit unit={0,7,0},upgraded={0,8,0};upgraded.convertWounds(&unit,true);
            check(marked.empty() && shielded.empty() && !ChmConcept::Shield(unit) && !ChmConcept::Shield(upgraded),
                  "the marked unit is neither marked nor protected, also after an upgrade");
            lua_settop(L,0);lua_pushcfunction(L,ChmLua::getIronCurtain);lua_pushinteger(L,0);
            check(!lua_pcall(L,1,1,0),"read Iron Curtain through Lua");
            lua_getfield(L,-1,"marked");lua_getfield(L,-2,"shielded");
            check(lua_objlen(L,-2)==0 && lua_objlen(L,-1)==0,"Lua sees no marked or protected units");
        }
        replay(host,*guest,submit(host,ChmLua::submitUse,664,-1,1,1));
        check(!lastAccepted(host),"a removed Iron Curtain cannot be activated");
    }
    std::puts("Passed: Iron Curtain removed with a unit marked, by the developer panel or Flip the Table, leaves no mark, protection or activation.");
}
static int devList(CvGame& game,int player=-1) {
    GC.current=&game;
    lua_settop(L,0);lua_pushcfunction(L,ChmLua::getDevGrants);
    if(player>=0)lua_pushinteger(L,player);
    check(!lua_pcall(L,player>=0 ? 1 : 0,1,0) && lua_istable(L,-1),"developer grants list");
    return (int)lua_objlen(L,1);
}
static int heldRound(CvGame& game,int player,int card) {
    devList(game,player);
    int round=0,copies=0;
    for(int i=1;i<=(int)lua_objlen(L,1);++i) {
        lua_rawgeti(L,1,i);lua_getfield(L,-1,"card");
        if(lua_tointeger(L,-1)==card) {lua_getfield(L,-2,"round");round=(int)lua_tointeger(L,-1);++copies;lua_pop(L,1);}
        lua_pop(L,2);
    }
    check(copies<=1,"a test grant is listed once");
    return round;
}
static bool historyShows(CvGame& game,int player,int card) {
    GC.current=&game;
    lua_settop(L,0);lua_pushcfunction(L,ChmLua::getHistory);
    check(!lua_pcall(L,0,1,0) && lua_istable(L,-1),"history list");
    for(int i=1;i<=(int)lua_objlen(L,1);++i) {
        lua_rawgeti(L,1,i);lua_getfield(L,-1,"player");lua_getfield(L,-2,"card");lua_getfield(L,-3,"action");
        const bool match=lua_tointeger(L,-3)==player && lua_tointeger(L,-2)==card && !std::strcmp(lua_tostring(L,-1),"pick");
        lua_pop(L,4);
        if(match) return true;
    }
    return false;
}
// Grants to another seat, then removes picked and test-granted cards and grants one again.
static void devChanges(CvGame& host,CvGame& guest) {
    const chm::Draft& draft=host.chm.draft();
    replay(host,guest,submitDev(host,63,2,1));
    check(lastAccepted(host) && draft.devOwns(1,63) && heldRound(guest,1,63)==2 && heldRound(host,0,63)==6,
          "a test grant reaches the other seat at its own stage");
    replay(host,guest,submitDev(guest,63,2,1));
    check(!guest.receipts.back().back(),"the receiving seat cannot be granted the same card twice");

    // Seat 0 holds S21 from a test grant and a later pick; seat 1 picked it.
    check(historyShows(host,0,21) && historyShows(host,1,21),"both picks are listed before removal");
    const int gold=host.players[0].treasury.gold;
    replay(host,guest,submitRevoke(host,21));
    check(lastAccepted(host) && !draft.owns(0,21) && !host.chm.effects().Find(0,21) && !heldRound(host,0,21) &&
          !historyShows(host,0,21) && host.players[0].treasury.gold==gold,
          "removing a picked card stops its effect and keeps what it already paid");
    const chm::Event& lost=draft.history().back();
    check(lost.action==chm::Lost && lost.player==0 && lost.card==21 && lost.round==6,
          "removal records the stage of the test grant that set the effect");
    replay(host,guest,submitRevoke(guest,21,1));
    check(lastAccepted(guest) && !draft.owns(1,21) && !historyShows(guest,1,21),"any seat can remove another seat's picked card");
    const Message again={0,21,0,0,0,0,1175};
    replay(host,guest,again);
    check(!lastAccepted(host),"a card can be removed only while held");
    const Message staged={0,63,4,0,0,0,1175},extra={0,63,0,0,1,0,1175},absent={0,63,0,2,0,0,1175};
    const Message bad[]={staged,extra,absent};
    for(int i=0;i<3;++i) {replay(host,guest,bad[i]);check(!lastAccepted(host),"malformed removals are refused");}

    replay(host,guest,submitRevoke(host,56));
    check(lastAccepted(host) && !draft.devOwns(0,56) && !host.chm.effects().Find(0,56),"removing a test grant clears it");
    replay(host,guest,submitDev(host,21,3));
    check(lastAccepted(host) && draft.devOwns(0,21) && heldRound(host,0,21)==3 && heldRound(guest,0,21)==3,
          "a removed card can be granted again at a new stage");
    replay(host,guest,submitRevoke(host,21));
    replay(host,guest,submitDev(host,21,4));
    check(heldRound(host,0,21)==4 && !historyShows(host,0,21),"repeated grants keep a single current listing");

    // A save whose only test grant was later removed still needs a developer package.
    const int legacy[]={3,0,0,-1,-1,-1,-1,-1,-1,0,0,1,0,0,chm::DevGrant,0,16,0,0,0};
    chm::Draft tester;
    std::vector<int> words(legacy,legacy+sizeof(legacy)/sizeof(*legacy));
    check(tester.decode(words) && tester.removeCard(0,16,1,0),"remove the only test grant");
    tester.encode(words);
    chm::Draft reread;
    check(words[0]==7 && reread.decode(words) && !reread.owns(0,16),"removed test grants keep the developer format");
    std::puts("Passed: any-seat test grants after the turn ended, removal of picked and granted cards, regrant and resave.");
}

static void devProtocol(const char* saveFile) {
    CvGame host,guest;guest.active=1;
    host.init(2);guest.init(2); // One game's pregame seed: seat 0's first hand includes S21.
    host.infantry=guest.infantry=7;
    start(host,0);start(guest,0);
    GC.current=&host;
    lua_settop(L,0);lua_pushcfunction(L,ChmLua::isDeveloper);
    check(!lua_pcall(L,0,1,0) && (lua_toboolean(L,-1)!=0)==chm::developerBuild(),"Lua reports compiled build mode");
    const FDataStream initial=save(host);
    const int landfall[]={557,558,754};
    if(!chm::developerBuild()) {
        // Regular and fixed-draft packages never send test changes, but apply, announce and load a developer peer's.
        check(!requestDevGrant(host,21,6) && !requestDevGrant(host,21,6,1) && !requestDevRevoke(host,21) && !devList(host),
              "a regular package never sends a grant or removal");
        const Message raw={0,21,6,0,0,0,1174};
        replay(host,guest,raw);
        const int granted[]={0,0,21,6,0};
        check(lastAccepted(host) && devList(host,0)==1 && devList(guest,0)==1 && host.testNotices.size()==1 &&
              host.testNotices==guest.testNotices && host.testNotices[0]==std::vector<int>(granted,granted+5),
              "regular receivers apply and announce a developer peer's grant alike");
        const Message revoke={0,21,0,0,0,0,1175};
        replay(host,guest,revoke);
        const int removed[]={0,0,21,6,1};
        check(lastAccepted(host) && !devList(host,0) && !devList(guest,0) && guest.testNotices.size()==2 &&
              guest.testNotices==host.testNotices && guest.testNotices[1]==std::vector<int>(removed,removed+5),
              "regular receivers apply and announce a test removal alike");
        std::ifstream f(saveFile,std::ios::binary);
        FDataStream dev;int word;
        while(f.read((char*)&word,4))dev.words.push_back(word);
        check(!dev.words.empty(),"saved developer fixture exists");
        CvGame reader;reader.init(2);start(reader,0);
        GC.current=&reader;reader.chm.reset();reader.chm.read(dev);
        for(int i=0;i<3;++i)
            check(reader.chm.draft().devOwns(0,landfall[i]) && reader.chm.effects().Find(0,landfall[i]),
                  "regular and fixed-draft packages load the new Gold and Prismatic test grants");
        std::puts("Passed: regular packages never send test changes but apply, announce and load a developer peer's.");
        return;
    }
    FDataStream original=initial, regular;
    std::string originating;int rules;
    original >> originating >> rules;
    regular << std::string("ordinary-release") << rules;
    regular.words.insert(regular.words.end(),original.words.begin()+original.cursor,original.words.end());
    rejoin(host,regular);rejoin(guest,regular);
    const chm::Seat opening=seat(host,0);
    const int cashSlot=findSlot(host,0,21);
    check(!requestDevGrant(host,0,1) && !requestDevGrant(host,1,9),"invalid grant parameters do not send");
    check(!requestDevGrant(host,21,6,2) && !requestDevGrant(host,21,6,22) && !requestDevGrant(host,21,6,-2),
          "grants only reach living major seats");
    check(!requestDevRevoke(host,21) && !requestDevRevoke(host,0),"removal needs a card the seat holds");
    const int oldDev[]={3,0,0,-1,-1,-1,-1,-1,-1,0,0,1,0,0,chm::DevGrant,0,16,0,0,0};
    std::vector<int> oldGrant(oldDev,oldDev+sizeof(oldDev)/sizeof(oldDev[0])),resaved;
    chm::Draft oldTester;
    check(oldTester.decode(oldGrant) && oldTester.devOwns(0,16),"legacy silver developer grant stays owned");
    oldTester.encode(resaved);
    check(resaved[0]==7 && oldTester.decode(resaved) && oldTester.devOwns(0,16),"legacy developer grant survives repeated saves");
    const int oldP45[]={5,0,0,8,-1,-1,-1,-1,-1,-1,-1,-1,0,0,1,0,2,chm::DevGrant,0,165,0,0,0};
    oldGrant.assign(oldP45,oldP45+sizeof(oldP45)/sizeof(*oldP45));
    check(oldTester.decode(oldGrant) && oldTester.devOwns(0,165),"legacy prismatic P45 developer grant survives its move to gold");
    oldTester.encode(resaved);
    check(oldTester.decode(resaved) && oldTester.history()[0].tier==2,"old P45 records preserve their tier through another save");
    // The tester has already ended the turn: grants still go out and both receivers apply them.
    host.players[0].turnActive=guest.players[0].turnActive=false;
    host.players[0].ended=guest.players[0].ended=host.turnCompleteSent=true;
    const Message cash=submitDev(host,21,6);
    check(cash.index1==0,"a grant without a seat goes to the signed-in seat");
    check(!host.players[0].treasury.gold && !devList(host),"no payout before synchronized response");
    replay(host,guest,cash);
    check(lastAccepted(host),"a test grant applies after its sender ended the turn");
    const int cashNotice[]={0,0,21,6,0};
    check(host.testNotices.back()==std::vector<int>(cashNotice,cashNotice+5) && guest.testNotices==host.testNotices,
          "both peers announce the test grant");
    host.players[0].turnActive=guest.players[0].turnActive=true;
    host.players[0].ended=guest.players[0].ended=host.turnCompleteSent=false;
    FDataStream converted=save(host);
    converted >> originating;
    lua_settop(L,0);lua_pushcfunction(L,ChmLua::getBuildID);
    check(!lua_pcall(L,0,1,0) && originating==lua_tostring(L,-1),"first grant marks imported regular save with developer package ID");
    const int gold=0;
    check(host.players[0].treasury.gold==gold && !host.players[1].treasury.gold &&
          seat(host,0).revision==opening.revision && !seat(host,0).locked,"late S21 installed for packet actor, opening hand preserved");
    replay(host,guest,cash);
    replay(host,guest,submitDev(host,21,1));
    check(!host.receipts.back().back() && devList(host)==1 && !devList(guest) && devList(guest,0)==1,
          "duplicates across rounds do not pay; explicit overview shows only public grants");
    lua_rawgeti(L,1,1);
    lua_getfield(L,-1,"card");lua_getfield(L,-2,"round");
    check(lua_tointeger(L,-2)==21 && lua_tointeger(L,-1)==6,"public grant contains original numeric card and test round");
    verifyDraftView(host);verifyDraftView(guest);
    replay(host,guest,submit(host,ChmLua::submitPick,1,cashSlot,opening.revision));
    check(seat(host,0).locked==21 && host.players[0].treasury.gold==gold,
          "normal confirmation locks its round and cannot pay S21 a second time");
    const int guestCash=prepareSilver21(host,guest);
    replay(host,guest,submit(guest,ChmLua::submitPick,1,guestCash,seat(guest,1).revision));
    replay(host,guest,submitDev(guest,21,5));
    check(!guest.receipts.back().back() && !devList(guest),"an already normal-owned card cannot be test-granted");
    replay(host,guest,submitDev(host,56,5));
    const ChmEffects::Owned* box=host.chm.effects().Find(0,56);
    const chm::Event& boxGrant=host.chm.draft().history().back();
    check(box->stage==4 && boxGrant.action==chm::DevGrant && boxGrant.card==56 && box->aux==boxGrant.prize &&
          box->aux>=1 && box->aux<=6,"G26 rolls an independent prize and uses the requested test stage");
    replay(host,guest,submitDev(host,63,6)); // Uses the current world-era table.
    check(devList(guest,0)==3,"grant a prismatic card at a late stage");
    lua_rawgeti(L,1,3);lua_getfield(L,-1,"unit");
    check(lua_isstring(L,-1) && !std::strcmp(lua_tostring(L,-1),"UNIT_WARRIOR"),"historical unit type on tester grant");
    replay(host,guest,submitDev(host,11,1));
    check(!host.receipts.back().back() && !host.chm.draft().devOwns(0,11),"retired cards cannot be newly granted");
    replay(host,guest,submitDev(host,91,3));
    check(host.receipts.back().back() && host.chm.draft().devOwns(0,91),"appended G31 can be granted");
    replay(host,guest,submitDev(host,53,4));
    replay(host,guest,submitDev(host,88,6));
    replay(host,guest,submit(host,ChmLua::submitUse,88,7,0,0));
    replay(host,guest,submit(host,ChmLua::submitUse,88,10,-1,1));
    expectLast(guest,chm::DropWarning,0,88,10);
    start(host,10);start(guest,10);same(host,guest);
    const chm::Seat& next=seat(host,0);
    check(next.round==2,"developer grants leave the next natural draft intact");
    for(int i=0;i<3;++i)check(next.slots[i].card!=53 && next.slots[i].card!=56,"test-owned cards excluded from future offers");
    const FDataStream saved=save(host);
    rejoin(guest,saved);replay(host,guest,cash);
    check(save(guest).words==saved.words && devList(guest,0)==6 && guest.players[0].treasury.gold==gold,
          "restored developer grants remain idempotent");
    devChanges(host,guest);
    for(int i=0;i<3;++i) {
        replay(host,guest,submitDev(host,landfall[i],8));
        check(lastAccepted(host) && heldRound(guest,0,landfall[i])==8,"new passive card granted on both peers");
    }
    replay(host,guest,submitDev(host,559,6));
    const Message move=submit(host,ChmLua::submitUse,559,314,315,host.chm.useRevision(0));
    replay(host,guest,move);
    check(lastAccepted(host) && guest.chm.effects().Find(0,559)->charges==2,"both plots reach the peer in one use");
    const FDataStream changed=save(host);
    rejoin(guest,changed);
    replay(host,guest,move);
    check(!lastAccepted(host) && guest.chm.effects().Find(0,559)->charges==2,
          "a repeated mountain move after rejoin never spends another charge");
    std::ofstream file(saveFile,std::ios::binary);
    file.write((const char*)&changed.words[0],changed.words.size()*sizeof(int));
    check(file.good(),"write developer save for non-developer readers");
    for(int i=0;i<3;++i) {
        replay(host,guest,submitRevoke(host,landfall[i]));
        check(lastAccepted(host) && !guest.chm.effects().Find(0,landfall[i]),"remove the passive after rejoining");
    }
    std::puts("Passed: developer Lua to two native receivers, card overlap, sampled prize, active powers, public grants and rejoin.");
}

static void computerEmpireNeeds() {
    CvGame game;
    GC.current=&game;
    game.regular=true;
    CvPlayer& p=game.players[0];
    p.human=false;
    game.init(72);
    start(game,0);
    const chm::Draft& draft=game.chm.draft();
    const ChmDraftAI opening(p,draft,1);
    const ChmDraftAI middle(p,draft,4),late(p,draft,8);
    check(middle.score(717)>middle.score(703) && middle.score(703)>middle.score(718),
          "production cards with the same leader flavor have different intrinsic values");
    check(opening.score(21)>opening.score(305),"repeated gold beats a small sale refund");
    check(opening.score(65)>middle.score(65) && middle.score(65)>late.score(65),
          "a wonder production bonus has more time to pay back early");
    check(ChmDraftAI(p,draft,3).score(717)>middle.score(717) && middle.score(717)>late.score(717),
          "Built Different has fewer regular picks left to reward late");
    check(opening.score(37)==late.score(37),"unrelated cards retain their normal priorities");
    const int culture=opening.score(37),science=opening.score(513);
    p.flavors.active=GC.getInfoTypeForString("FLAVOR_PRODUCTION");
    check(ChmDraftAI(p,draft,1).score(513)>science,"library production counts as a secondary priority");
    p.flavors.active=-1;
    CvPlot& tile=*plotXYWithRangeCheck(0,0,1,0,3);
    tile.feature=GC.getInfoTypeForString("FEATURE_FOREST");
    tile.revealed=false;
    check(ChmDraftAI(p,draft,1).score(48)==opening.score(48),"unknown forest does not bias draft");
    tile.revealed=true;tile.owner=1;
    check(ChmDraftAI(p,draft,1).score(48)==opening.score(48),"foreign forest does not bias draft");
    tile.owner=NO_PLAYER;
    check(ChmDraftAI(p,draft,1).score(48)>opening.score(48),"settler considers revealed forest before first city");
    tile=CvPlot();
    p.cities.resize(3);
    tile.hills=true;tile.owner=0;
    const int bareHill=ChmDraftAI(p,draft,4).score(42);
    tile.improvement=GC.getInfoTypeForString("IMPROVEMENT_MINE");
    const ChmDraftAI settled(p,draft,4);
    check(settled.score(513)>science && settled.score(42)>bareHill,"wide empire and developed mine change priorities");
    tile.workerCity=&p.cities[0];
    check(ChmDraftAI(p,draft,4).score(42)>settled.score(42),"a worked mine beats an idle mine");
    tile.pillaged=true;
    check(ChmDraftAI(p,draft,4).score(42)==bareHill,"pillaged improvements give no yield bonus");
    tile.pillaged=false;
    CvPlot& other=*plotXYWithRangeCheck(0,0,2,0,3);
    other=tile;
    other.workerCity=&p.cities[1];
    check(ChmDraftAI(p,draft,4).score(734)==settled.score(734),"split mines do not qualify for Foundry Town");
    other.workerCity=tile.workerCity;
    check(ChmDraftAI(p,draft,4).score(734)>settled.score(734),"two worked mines in one city favor Foundry Town");
    other=CvPlot();
    tile.workerCity=NULL;
    p.cities.resize(1);
    check(ChmDraftAI(p,draft,4).score(42)==settled.score(42),"overlapping radii only count each mine once");
    tile=CvPlot();
    p.treasury.income=-4;p.happiness=-3;
    const ChmDraftAI crisis(p,draft,4);
    check(crisis.score(21)>opening.score(21) && crisis.score(9)>opening.score(9) &&
          crisis.score(51)<opening.score(51),"deficit and unhappiness favor relief over expansion");
    p.treasury.income=0;p.happiness=0;
    game.onlyCard=72;
    check(game.chm.bonus(p,2,1) && ChmDraftAI(p,draft,1).score(37)>culture,"longer Golden Ages raise value of starting one");
    check(game.chm.removeCard(p,72,1) && ChmDraftAI(p,draft,1).score(37)==culture,"lost card stops contributing to synergy");

    ChmEffects::betaStrategyFixture=true;
    // Seed 14 has Poets of the Grove as its fourth candidate. Only terrain changes.
    CvGame forest;
    forest.regular=true;forest.players[0].human=false;
    GC.current=&forest;forest.init(14);start(forest,0);
    const FDataStream bare=save(forest);
    forest.chm.closeTurn(forest);
    const chm::Seat dry=seat(forest,0);
    rejoin(forest,bare);
    for(int x=1;x<=3;++x) plotXYWithRangeCheck(0,0,x,0,3)->feature=GC.getInfoTypeForString("FEATURE_FOREST");
    forest.chm.closeTurn(forest);
    check(dry.locked!=48 && seat(forest,0).locked==48 && dry.seen==seat(forest,0).seen,
          "nearby forest reverses the decision without changing the six choices");
    for(int x=1;x<=3;++x) *plotXYWithRangeCheck(0,0,x,0,3)=CvPlot();
    ChmEffects::betaStrategyFixture=false;
    std::puts("Passed: active secondary priorities, opening and overlapping terrain, economy, owned and lost synergies.");
}

static void strategicComputerDraft() {
    ChmEffects::betaStrategyFixture=true;
    CvGame game;
    game.regular=true;
    game.players[0].human=false;
    GC.current=&game;
    game.init(3389); // Gold: city defense, training, Culture, expansion, training, Science.
    start(game,0);
    const FDataStream pending=save(game);
    const unsigned long calls=game.jonRand.getCallCount();
    const chm::Seat human=seat(game,1);
    std::auto_ptr<CvGame> peer(coldPeer(game));
    game.players[0].strategy.preferred=peer->players[0].strategy.preferred=1;
    GC.current=&game;game.chm.closeTurn(game);
    GC.current=peer.get();peer->chm.closeTurn(*peer);
    same(game,*peer);
    const chm::Seat& ai=seat(game,0);
    check(ai.seen.size()==6 && ai.locked==513 && ai.owned.size()==1,"AI can choose sixth offer after cold join");
    check(game.jonRand.getCallCount()==calls && seat(game,1).seen==human.seen && !seat(game,1).locked,
          "computer draft leaves shared RNG and pending human offers alone");
    verifyDraftView(*peer);
    rejoin(game,save(game));
    game.chm.closeTurn(game);
    same(game,*peer);
    rejoin(game,pending);
    game.players[0].strategy.preferred=2;
    game.chm.closeTurn(game);
    check(seat(game,0).locked==37 && seat(game,0).seen==seat(*peer,0).seen,"Culture favors original third card from same six");
    rejoin(game,pending);
    game.players[0].strategy.preferred=-1;
    game.players[0].flavors.active=GC.getInfoTypeForString("FLAVOR_CULTURE");
    game.chm.closeTurn(game);
    check(seat(game,0).locked==37,"temporary cultural priority can change a close pick");
    rejoin(game,pending);
    game.players[0].flavors.active=-1;
    game.players[0].team.war=true;
    game.chm.closeTurn(game);
    check(seat(game,0).locked==139,"wartime AI chooses city defense from the same six");
    game.players[0].team.war=false;
    rejoin(game,pending);
    game.active=1;
    deliver(game,submit(game,ChmLua::submitPick,1,1,seat(game,1).revision));
    const FDataStream humanPicked=save(game);
    // A particular pair of seeds can agree when the card weights change.
    // Replay a fixed range twice to test both variation and reproducibility.
    const int samples=16;
    int winners[4+2*samples];
    bool varied=false;
    for(int i=0;i<4+2*samples;++i) {
        game.networkGame=i<2;
        game.newSeed=i==1 || i>=4;
        rejoin(game,humanPicked);
        game.jonRand.init(2027+(i<4 ? i%2 : (i-4)%samples));
        game.chm.finishLoadedMigration();
        game.chm.closeTurn(game);
        winners[i]=seat(game,0).locked;
        if(i>=4+samples) {
            check(winners[i]==winners[i-samples],"same new seed reproduces the same pick");
            if(winners[i]!=winners[4]) varied=true;
        }
        check(seat(game,0).seen==seat(*peer,0).seen && seat(game,1).locked,"variation leaves all offers and locked choices intact");
    }
    check(winners[0]==winners[1],"multiplayer ignores the vanilla RNG and new seed option");
    check(winners[2]==winners[3] && winners[2]==winners[0],"ordinary solo replay uses the saved seat stream");
    check(varied,"new single-player seed can vary a close pick");
    game.networkGame=true;game.newSeed=false;
    rejoin(game,pending);
    game.onlyCard=37;
    game.chm.closeTurn(game);
    check(seat(game,0).locked==37 && seat(game,0).seen.size()==3,"only legal card survives two invalid offers and no extras");
    rejoin(game,save(game));
    rejoin(game,pending);
    game.onlyCard=513;
    game.chm.closeTurn(game);
    check(seat(game,0).locked==513 && seat(game,0).seen.size()==4,"AI replaces a fully ineligible hand before ranking");
    ChmEffects::betaStrategyFixture=false;
    std::puts("Passed: six private AI offers, strategy, wartime priorities, seed variation and save/rejoin.");
}

static void savedTurnRedraw() {
    CvGame game;
    game.regular=true;
    GC.current=&game;
    game.init(93);
    start(game,0);
    deliver(game,submit(game,ChmLua::submitReroll,1,2,seat(game,0).revision));
    const chm::Seat original=seat(game,0), other=seat(game,1);
    check(original.slots[1].rerolled,"save has a spent slot");
    const FDataStream snapshot=save(game);
    for(int mode=0;mode<5;++mode) {
        game.turn=mode==3 ? 1 : 0;
        game.newSeed=mode!=0;
        game.networkGame=mode==1;
        game.hotseat=mode==2;
        game.finalReady=false;
        rejoin(game,snapshot);
        game.jonRand.init(2027);
        const unsigned long calls=game.jonRand.getCallCount();
        game.chm.finishLoadedMigration();
        check(save(game).words==snapshot.words,"world must finish loading before redraw");
        game.finalReady=true;
        game.chm.finishLoadedMigration();
        if(mode!=4) {
            check(game.jonRand.getCallCount()==calls && save(game).words==snapshot.words,
                  "option off, network, hotseat and overdue hands preserve offers and RNG");
            continue;
        }
        const chm::Seat& hand=seat(game,0);
        check(hand.tier==original.tier && hand.round==original.round && !hand.locked &&
              hand.revision==original.revision+3 && hand.seen.size()==original.seen.size()+3,
              "same-turn single-player load replaces original candidates");
        for(int i=0;i<3;++i) {
            check(!original.seen.count(hand.slots[i].card) && hand.slots[i].rerolled==original.slots[i].rerolled,
                  "private slot keeps its spent refresh and excludes seen cards");
            check(seat(game,1).slots[i].card==other.slots[i].card,"only the active player redraws");
        }
        const FDataStream redrawn=save(game);
        game.chm.finishLoadedMigration();
        check(save(game).words==redrawn.words,"one redraw per load");
        game.newSeed=false;
        rejoin(game,redrawn);
        game.chm.finishLoadedMigration();
        check(save(game).words==redrawn.words,"redrawn hand persists with seed option off");
        deliver(game,submit(game,ChmLua::submitPick,1,1,seat(game,0).revision));
        const FDataStream locked=save(game);
        game.newSeed=true;
        rejoin(game,locked);
        game.chm.finishLoadedMigration();
        check(save(game).words==locked.words,"a confirmed reward is never redrawn");
    }
    std::puts("Passed: same-save single-player redraw, option off/on, spent refresh, locked and overdue hands, MP isolation.");
}

int main(int argc,char** argv) {
    if(argc==3 && !std::strcmp(argv[1],"--dev-protocol")) {
        L=luaL_newstate();devProtocol(argv[2]);lua_close(L);return 0;
    }
    if(argc==4 && !std::strcmp(argv[1], "--alpha-files")) {
        alphaFile(argv[2],false);alphaFile(argv[3],true);return 0;
    }
    if(argc==3 && !std::strcmp(argv[1],"--mp-g04")) {
        L=luaL_newstate();replayMultiplayerG04(argv[2]);lua_close(L);return 0;
    }
    if (argc==2) {
        lua_State* panel=luaL_newstate();
        luaL_openlibs(panel);
        lua_register(panel,"BindAirPreview",bindAirPreview);
        const int status=luaL_dofile(panel,argv[1]);
        if (status) std::fprintf(stderr,"%s\n",lua_tostring(panel,-1));
        lua_close(panel);
        return status ? 1 : 0;
    }
    L=luaL_newstate();
    FogTest::checkMemory();
    protectedUpgrade();
    const int offMap[][2]={{73,124},{64,130}};
    for(int i=0;i<2;++i) {
        highlandsDraft("Assets\\Maps\\Highlands.lua",false,offMap[i][0],offMap[i][1]);
        highlandsDraft("HIGHLANDS.LUA",false,offMap[i][0],offMap[i][1]);
        highlandsDraft("Assets/Maps/Highlands_zhanluepingheng.lua",false,offMap[i][0],offMap[i][1]);
        highlandsDraft("Assets/Maps/Pangaea.lua",true,offMap[i][0],offMap[i][1]);
        highlandsDraft("Assets/Maps/HighlandSeabattle/Highlands2.lua",true,offMap[i][0],offMap[i][1]);
    }
    std::puts("Passed: Highlands P13, P04, G33 and G40 exclusions for human and AI drafts, rerolls and random rewards; other maps unchanged.");
    polarOffers();
    terrainOffers();
    expansionStateAndEligibility();
    speedAndLegacyCalendar();
    savedTurnRedraw();
    computerEmpireNeeds();
    strategicComputerDraft();
    struct PortableRules : chm::Rules {
        int randomBelow(int,int) {return 0;}
        bool eligible(int,int) const {return true;}
    } portable;
    for(size_t i=0;i<sizeof(cards)/sizeof(cards[0]);++i) {
        const int card=cards[i][0];
        check(portable.roundMask(card)==cards[i][1] && chm::tierOf(card)==cards[i][6],
              "each native grade and default round mask match the shipped SQL catalog");
    }
    pendingGrantsThroughLua();
    wonderRushDetail();
    CvGame west,east;
    west.init(2);east.init(2); // One game's pregame seed: seat 0's first hand includes S21.
    east.active=1;
    start(west,0);start(east,0);same(west,east);
    check(mayAct(west) && mayAct(east),"both simultaneous T0 seats can act");
    const Message beforeHandoff=submit(east,ChmLua::submitReroll,1,1,seat(east,1).revision);
    west.players[1].turnActive=east.players[1].turnActive=false;
    check(mayAct(west) && !mayAct(east),"only active sequential seat can act");
    cannotSubmit(east,ChmLua::submitPick,1,1,seat(east,1).revision);
    replay(west,east,beforeHandoff);
    check(east.receipts.back().back()==0 && seat(east,1).revision==3,"late command rejected while inactive");
    west.players[1].turnActive=east.players[1].turnActive=true;
    east.turnCompleteSent=true;
    cannotSubmit(east,ChmLua::submitReroll,1,1,seat(east,1).revision);
    east.turnCompleteSent=false;check(mayAct(east),"second seat can act after activation or unready");
    GC.current=&west;
    check(west.chm.blockLocalEndTurn(),"normal end turn blocked on open draft");
    int slot=findSlot(west,0,21);
    Message reroll=submit(west,ChmLua::submitReroll,1,slot==2?3:2,seat(west,0).revision);
    check(!seat(west,0).slots[reroll.building1-1].rerolled,"UI cannot apply its own command");
    replay(west,east,reroll);
    check(west.receipts.back().back()==1,"successful reroll receipt");
    check(seat(west,0).slots[reroll.building1-1].rerolled,"server applied reroll");
    FDataStream rerolled=save(west);
    rejoin(east,rerolled);replay(west,east,reroll);
    check(west.receipts.back().back()==0,"stale reroll receipt");
    check(save(west).words==rerolled.words,"duplicate reroll consumed no budget");
    Message pick=submit(west,ChmLua::submitPick,1,slot,seat(west,0).revision);
    replay(west,east,pick);replay(west,east,pick);
    check(west.players[0].treasury.gold==0 && west.chm.effects().Find(0,21)->charges==4 && west.players[1].treasury.gold==0,"one S21 grant to packet actor");
    check(seat(west,0).locked==21 && !seat(west,1).locked,"pending remote player retained");
    GC.current=&west;check(!west.chm.blockLocalEndTurn(),"normal turn enabled after pick");
    rejoin(east,save(west));replay(west,east,pick);
    check(west.players[0].treasury.gold==0 && west.chm.effects().Find(0,21)->charges==4,"reconnect did not repay S21");
    Message vanilla={1,29,17,0,42,39,1};
    replay(west,east,vanilla);
    check(west.culture.moves.size()==1 && west.culture.moves[0]==vanilla &&
          east.culture.moves.size()==1 && east.culture.moves[0]==vanilla,"stock Great Works payload preserved");
    start(west,1);start(east,1);same(west,east);
    check(!west.players[1].treasury.gold && !seat(east,1).locked && !hasAutoReason(east,1,"forced"),
          "human seat retains the unpaid offer across a turn boundary");
    const int guestCash=prepareSilver21(west,east);
    replay(west,east,submit(east,ChmLua::submitPick,1,guestCash,seat(east,1).revision));
    check(west.players[1].treasury.gold==0 && west.chm.effects().Find(1,21)->charges==4,"late human confirmation schedules the four payments once");
    start(west,10);start(east,10);same(west,east);
    FDataStream afterOpen=save(west);
    replay(west,east,pick);check(save(west).words==afterOpen.words,"late old-round command ignored");
    replay(west,east,submit(west,ChmLua::submitPick,2,findSlot(west,0,53),seat(west,0).revision));
    const Message guestPick=submit(east,ChmLua::submitPick,2,1,seat(east,1).revision);
    check(!readDetail(east,0,53,0) && !readDetail(east,0,47,0) && !readDetail(east,0,77,1) && !readDetail(east,0,88,2),
          "private technology, city and planned airdrop orders stay with owner");
    check(readDetail(east,0,88,0) && readDetail(east,0,88,1) && readDetail(east,0,56,0) &&
          readDetail(west,0,47,0),"public marker, prize and owner's target remain queryable");
    FDataStream pending=save(west);rejoin(east,pending);
    west.players[1].ended=east.players[1].ended=true;
    cannotSubmit(east,ChmLua::submitPick,2,1,seat(east,1).revision);
    replay(west,east,guestPick);
    check(save(west).words==pending.words && !east.receipts.back().back(),"ended seat cannot pick");
    west.players[1].ended=east.players[1].ended=false;
    replay(west,east,guestPick);
    check(seat(west,1).locked && seat(east,1).locked==seat(west,1).locked,"guest pick applies once the seat is active");
    CvGame ai;
    ai.players[0].human=false;start(ai,0);
    check(!ai.chm.hasPendingLocalPick(),"original AI seat has no human control gate");
    ai.chm.closeTurn(ai);
    rejoin(ai,save(ai));
    check(hasAutoReason(ai,0,"ai"),"AI-controlled pick reason survives rejoin");
    verifyRulesHeader(west);verifyDraftView(west);verifyDraftView(east);
    east.active=-1;verifyDraftView(east); // Observer sees public outcomes only.
    futureDeals();appendedGoldOnTwoPeers();privateSupplyBox();publicAirliftOrder();publicAugmentActivations();removeMarkedIronCurtain();
    commandOrderAcrossMachines();expiredHumanTurn();scarceOffers(false);scarceOffers(true);terrainMigrationAfterLoad();
    portMigrationAfterLoad();
    lua_close(L);
    std::puts("Passed: Lua -> stock response, two peers, S21, reroll/replay, save/rejoin, end turn, ended-seat pick, vanilla Great Works");
}
