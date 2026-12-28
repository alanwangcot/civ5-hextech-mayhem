#include "CvGameCoreDLLPCH.h"
#include "ChmDraft.h"
#include "CHMSpecials.h"
#include "CHMCities.h"
#include "CHMExtra.h"
#include "CHMEconomy.h"
#include "CHMNuclear.h"
#include <iostream>

Globals GC;
int rewardClass(const char* name) {return GC.getInfoTypeForString(name);}
CvPlayer players[MAX_CIV_PLAYERS];
Team teams[MAX_CIV_PLAYERS];
using namespace ChmEffects;
static std::set<int> exercisedCards;

static void reset() {
    auto names = GC.names;
    GC = Globals();
    GC.names = names;
    for (int i = 0; i < MAX_CIV_PLAYERS; ++i) {
        players[i] = CvPlayer();
        players[i].id = i;
        players[i].alive = true;
        teams[i] = Team();
    }
    for (int i = 0; i < GC.map.numPlots(); ++i)
        GC.map.plots[i].index = i;
}
static CvCity &initCity(CvPlayer &p, int id, int plot, bool capital, bool bDeferChmRewards) {
    CvCity &city = p.cities[id];
    city.id = id;
    city.owner = p.id;
    city.x = plot;
    city.capital = capital;
    GC.map.plots[plot].city = &city;
    GC.map.plots[plot].owner = p.id;
    GC.map.plots[plot].purchase = id;
    city.founded = GC.game.turn;
    city.original = p.id;
    if (capital)
        p.capital = id;
#if __has_include("StagedInitHooks.inc")
#include "StagedInitHooks.inc"
#else
    if(!bDeferChmRewards) OnCityReady(p);
#endif
    return city;
}
static CvCity &found(CvPlayer &p, int id, int plot, bool capital = true) {
    CvCity& city=initCity(p,id,plot,capital,false);
#if __has_include("StagedFoundingHooks.inc")
#include "StagedFoundingHooks.inc"
#else
    ChmCities::OnFounded(city);
#endif
    return city;
}
static void transferComplete(CvPlayer& p,CvCity* pNewCity) {
#if __has_include("StagedTransferHooks.inc")
#include "StagedTransferHooks.inc"
#else
    if(pNewCity) OnCityReady(p);
#endif
}
static void reload() {
    FDataStream stream;
    GC.game.effects.Write(stream);
    GC.game.engine.units().Write(stream);
    GC.game.effects.Reset();
    GC.game.engine.units().Reset();
    GC.game.effects.Read(stream);
    GC.game.engine.units().Read(stream);
    assert(stream.cursor == stream.data.size());
}
struct Offers : chm::Rules {
    int card, round, prize, count = 0;
    Offers(int c, int r, int reward) : card(c), round(r), prize(reward) {}
    int randomBelow(int,int n) {
        if (count++ == 0)
            return 0;
        if (count <= 9) {
            int r = count - 1;
            const int goldRolls[]={37,31,23,21,18,15,12,9};
            int tier=chm::tierOf(card);
            if (r == round) {
                return tier==0 ? 2 : tier==1 ? goldRolls[r-1] : 98;
            }
            // Only the tested round needs this tiny fixture pool. Later rounds
            // use a different tier, so the real future-card reservation still runs.
            if(r<=3 && (tier!=2 || round>3)) return 98;
            return tier==1 ? 98 : goldRolls[r-1];
        }
        return n == 6 ? prize - 1 : 0;
    }
    int roundMask(int c) const {return c==card ? 255 : chm::Rules::roundMask(c);}
    bool eligible(int, int c) const {
        if (c == card)
            return true;
        // Stable IDs no longer imply a tier (G135 is ID 16, G31 is ID 91).
        static const int fillers[][3]={{14,17,19},{45,46,47},{75,76,77}};
        const int tier=chm::tierOf(c);
        int offered=0;
        for(int i=0;i<3;++i) {
            const int filler=fillers[tier][i];
            if(filler!=card && ++offered<=2 && c==filler) return true;
        }
        return false;
    }
};
static void grantLockedReward(CvPlayer& owner,int card,int round,int prize) {
#include "PickedReward.inc"
}
static void pick(CvPlayer &p, int card, int stage, int specificRound = 0, int prize = 1) {
    // A separate legal draft drives each fixture seed; game/effect state is shared per scenario.
    chm::Draft &draft = GC.game.engine.draft();
    draft.reset();
    const int anchors[]={1,5,8};
    int r = specificRound ? specificRound : anchors[stage];
    Offers rules(card, r, prize);
    static const int turns[] = {0, 10, 25, 40, 60, 85, 110, 130};
    for (int i = 0; i < r-1; ++i)
        draft.openTurn(turns[i], std::vector<int>(), rules);
    draft.openTurn(turns[r-1], std::vector<int>(1,p.id), rules);
    const chm::Seat *seat = draft.seat(p.id);
    assert(seat && seat->round == r);
    int slot = 1;
    while (slot <= 3 && seat->slots[slot - 1].card != card)
        ++slot;
    if (slot > 3)
        std::cerr << "Missing fixture offer " << card << " in round " << r << " (" << seat->tier << ")\n";
    assert(slot <= 3);
    assert(draft.pick(p.id, r, slot, seat->revision));
    assert(seat->locked==card && chm::stageOfRound(seat->round)==r-1);
    grantLockedReward(p,seat->locked,seat->round,seat->slots[slot-1].prize);
    assert(Implemented(card) && (card==11 || GC.game.effects.Find(p.id, card)));
    exercisedCards.insert(card);
    assert(!draft.pick(p.id, r, slot, seat->revision));
}
static int type(const char *name) {
    return GC.getInfoTypeForString(name);
}
static void grantsAndStocks() {
    reset();
    CvPlayer &p = players[0];
    pick(p, 31, 0);
    pick(p, 65, 1);
    pick(p, 69, 2);
    assert(GC.game.effects.grants.size() == 3 && p.units.empty() && p.faith == 260);
    std::map<int,int> waiting=GC.game.effects.PendingGrants(0,0,GC.game.engine.units());
    assert(waiting.size()==3 && waiting[type("UNITCLASS_WORKER")]==1 && waiting[type("UNITCLASS_ENGINEER")]==1 &&
           waiting[type("UNITCLASS_PROPHET")]==1 && GC.game.effects.PendingGrants(1,0,GC.game.engine.units()).empty());
    reload();
    p.religion.id = 2;
    CvCity &capital = found(p, 7, 5);
    assert(p.units.size() == 1 && GC.game.effects.grants.size() == 2);
    assert(GC.game.effects.PendingGrants(0,0,GC.game.engine.units()).size()==2);
    assert(p.units.at(1).isHasPromotion(type("PROMOTION_CHM_AGILE_WORKER")));
    assert(p.units.at(1).maxMoves()==180);
    p.units.at(1).setEmbarked(true);
    assert(p.units.at(1).maxMoves()==240);
    p.units.at(1).setEmbarked(false);
    assert(p.units.at(1).getMoves() == 180 && p.units.at(1).loc->index == 5);
    GC.map.plots[4].owner = p.id;
    GC.map.plots[6].owner = p.id;
    OnTurnStart(p);
    // The Great Engineer and the Great Prophet fill the free owned plots in order.
    assert(p.units.size() == 3 && p.units.at(2).loc->index == 4 && p.units.at(3).loc->index == 6);
    assert(p.units.at(2).getMoves()==p.units.at(2).maxMoves() && p.units.at(3).getMoves()==p.units.at(3).maxMoves());
    assert(p.units.at(3).religion.religion == 2 && p.units.at(3).religion.spreads == 4);
    assert(GC.game.effects.grants.empty() && WorldWonderProduction(capital) == 25);
    assert(GC.game.effects.PendingGrants(0,0,GC.game.engine.units()).empty());
    assert(p.improvements[std::make_pair(type("IMPROVEMENT_HOLY_SITE"), YIELD_PRODUCTION)] == 3);
    pick(p, 6, 1);
    assert(p.culture == 24 && PalaceYield(capital,YIELD_CULTURE) == 0);
    capital.buildings.real[type("BUILDINGCLASS_PALACE")] = 1;
    assert(PalaceYield(capital,YIELD_CULTURE) == 1);
    pick(p, 9, 2);
    assert(p.treasury.gold == Value(9, "Gold", 7) && Happiness(0) == Value(9, "Happiness", 7));
    pick(p, 37, 1);
    assert(p.culture == 24 + Value(37, "Culture", 4) && p.getGoldenAgeTurns() == p.getGoldenAgeLength());
    pick(p, 42, 2);
    assert(p.improvements[std::make_pair(type("IMPROVEMENT_MINE"), YIELD_GOLD)] == 1 &&
           p.improvements[std::make_pair(type("IMPROVEMENT_QUARRY"), YIELD_GOLD)] == 1);
    OnPicked(p, 69, 2, 0);
    OnCapitalReady(p);
    assert(p.units.size() == 3 && p.faith == 260);
    pick(p, 83, 0);
    assert(!Use(p,83,2,4) && Remaining(p,83)==0);
    assert(GC.game.effects.grants.size() == 2);
    GC.map.plots[8].owner = p.id;
    GC.map.plots[9].owner = p.id;
    OnCapitalReady(p);
    assert(p.units.size() == 5 && p.units.at(4).type == type("UNITCLASS_SCIENTIST") &&
           p.units.at(5).type == type("UNITCLASS_ENGINEER"));
}
static void trailblazerMovementAndSight() {
    for (int embarked = 0; embarked <= 1; ++embarked) {
        reset();
        CvPlayer& player=players[0];
        CvUnit* unit=player.initUnit(1000,5,0,0,0,true);
        unit->setEmbarked(embarked!=0);
        unit->plot()->water=embarked!=0;
        unit->plot()->trackUnitSight=true;
        const int oldRange=unit->visibilityRange();
        const int oldMaximum=unit->maxMoves();
        const int remaining=embarked?0:35;
        unit->setMoves(remaining);
        unit->plot()->changeAdjacentSight(0,oldRange,true,-1,-1);
        pick(player,4,0);
        assert(unit->maxMoves()==oldMaximum && unit->getMoves()==remaining && unit->visibilityRange()==oldRange);
        assert(Use(player,4,unit->GetID(),0));
        assert(unit->maxMoves()==oldMaximum+60 && unit->getMoves()==remaining+60);
        assert(unit->visibilityRange()==oldRange+1 && unit->plot()->sightAtRadius[oldRange+1]==1);
        assert(unit->plot()->sightAtRadius[oldRange]==1 && !Use(player,4,unit->GetID(),0));
        unit->setHasPromotion(type("PROMOTION_CHM_TRAILBLAZER"),true);
        assert(unit->getMoves()==remaining+60 && unit->maxMoves()==oldMaximum+60);
        reload();
        assert(Remaining(player,4)==0);
        CvUnit* upgraded=player.initUnit(1000,10,0,0,0,true);
        upgraded->copyTravelOnUpgrade(unit);
        assert(upgraded->isHasPromotion(type("PROMOTION_CHM_TRAILBLAZER")) && upgraded->maxMoves()==oldMaximum+60);
        assert(upgraded->getMoves()==0 && upgraded->visibilityRange()==oldRange+1);
    }
    std::cout<<"Passed: S04 land 35/120 to 95/180, embarked 0/180 to 60/240, immediate sight and upgrade persistence.\n";
}
static void scoutUpgrades() {
    reset();
    CvPlayer& p=players[0];
    const int k=ChmPoolP::Immunity, sight=type("PROMOTION_CHM_DIPLOMATIC_IMMUNITY");
    const int scoutClass=type("UNITCLASS_SCOUT"), pathfinder=type("UNIT_SHOSHONE_PATHFINDER");
    p.civ.unitTypes[scoutClass]=pathfinder;
    GC.unitInfo[pathfinder].cls=scoutClass;
    GC.unitInfo[pathfinder].combatType=type("UNITCOMBAT_RECON");
    GC.unitInfo[pathfinder].combat=8;
    GC.unitInfo[type("UNITCLASS_COMPOSITE_BOWMAN")].combatType=type("UNITCOMBAT_ARCHER");
    GC.unitInfo[type("UNITCLASS_CROSSBOWMAN")].combatType=type("UNITCOMBAT_ARCHER");
    // G131 can arrive before founding a city. The reward survives a reload.
    using ChmPoolP::Immunity;
#include "ScoutGrant.inc"
    reload();
    found(p,1,5);
    CvUnit* scout=p.getUnit(1);
    assert(scout && scout->type==pathfinder && scout->isHasPromotion(sight));
    CvUnit* bow=p.initUnit(type("UNITCLASS_COMPOSITE_BOWMAN"),7,0,0,0,true);
    const int base=bow->visibilityRange();
    assert(scout->visibilityRange()==base+2);
    pick(p,4,0);
    assert(Use(p,4,scout->GetID(),0));
    // Ruins change the unit from recon to archery. A paid upgrade follows.
    bow->copyTravelOnUpgrade(scout);
    ChmUnits::OnUpgrade(*scout,*bow);
    assert(bow->isHasPromotion(sight) && bow->visibilityRange()==base+3);
    CvUnit* crossbow=p.initUnit(type("UNITCLASS_CROSSBOWMAN"),8,0,0,0,true);
    crossbow->copyTravelOnUpgrade(bow);
    ChmUnits::OnUpgrade(*bow,*crossbow);
    assert(crossbow->isHasPromotion(sight) && crossbow->visibilityRange()==base+3);
    assert(crossbow->isHasPromotion(type("PROMOTION_CHM_TRAILBLAZER")));
    // Only a legacy Scout's +2 Sight came from this card.
    for(int cls:{scoutClass,type("UNITCLASS_KNIGHT")}) {
        CvUnit* old=p.initUnit(cls,9,0,0,0,true);
        old->setHasPromotion(type("PROMOTION_EXTRA_SIGHT_II"),true);
        CvUnit* upgraded=p.initUnit(type("UNITCLASS_ARCHER"),10,0,0,0,true);
        ChmUnits::OnUpgrade(*old,*upgraded);
        assert(upgraded->isHasPromotion(sight)==(cls==scoutClass));
    }
    std::cout<<"Passed: G131 and S04 retain stacked sight through Ancient Ruins and regular upgrades.\n";
}
static void promotionsResearchAndPlots() {
    reset();
    CvPlayer &p = players[0];
    CvPlayer &q = players[1];
    found(p, 3, 1);
    CvUnit *u = p.initUnit(1000, 1, 0, 0, 0, true);
    CvUnit *civilian = p.initUnit(1001, 1, 0, 0, 0, true);
    pick(p, 4, 1);
    assert(!Use(p, 4, civilian->id, 0) && Use(p, 4, u->id, 0) && !Use(p, 4, u->id, 0));
    assert(u->isHasPromotion(type("PROMOTION_CHM_TRAILBLAZER")));
    pick(p, 47, 1);
    assert(Use(p, 47, 13, 0) && Remaining(p, 47) == 1);
    assert(ChmSpecials::Detail(p.id,47,0)==13);
    OnTechAcquired(q.id, 13);
    assert(GC.game.effects.Find(p.id, 47)->target == 13);
    OnTechAcquired(p.id, 13);
    assert(ChmSpecials::Detail(p.id,47,0)==-1);
    assert(GC.game.effects.Find(p.id, 47)->target == -1 && Remaining(p, 47) == 1);
    assert(Use(p, 47, 17, 0));
    OnEligibleOrderCompleted(p);
    OnEligibleOrderCompleted(p);
    assert(teams[0].techs.progress[17] == 35 && Remaining(p, 47) == 0);
    OnEraEntered(p.id);
    assert(!Use(p, 47, 17, 0) && Remaining(p, 47) == 1);
}
static void treasureTrove() {
    reset();
    CvPlayer &p = players[0];
    const int silk=type("RESOURCE_SILK"),spice=type("RESOURCE_SPICES"),salt=type("RESOURCE_SALT");
    for(int res:{silk,spice,salt}) { GC.resInfo[res].usage=RESOURCEUSAGE_LUXURY;GC.resInfo[res].terrains.insert(0); }
    auto deposits=[]() {
        std::map<int,int> found;
        for(int i=0;i<GC.map.numPlots();++i) if(GC.map.plots[i].resource!=NO_RESOURCE) found[i]=GC.map.plots[i].resource;
        return found;
    };
    // Picked before founding: nothing is placed and nothing is left to use.
    pick(p, 53, 0);
    reload();
    assert(deposits().empty() && Remaining(p, 53) == 0 && !CanUse(p, 53, -1, -1));
    // Own unimproved tiles 9 and 12 come first; two different resources fill those tiles.
    // A rival's tile 6 in the same ring and the improved tile 11 stay empty.
    for(int i:{9,11,12}) GC.map.plots[i].owner=p.id;
    GC.map.plots[6].owner=1;
    GC.map.plots[11].improvement=type("IMPROVEMENT_FARM");
    found(p, 1, 10);
    std::map<int,int> placed=deposits();
    assert(placed.size()==2 && placed.count(9) && placed.count(12));
    assert(placed.at(9)!=placed.at(12));
    OnTurnStart(p);
    assert(deposits()==placed && Remaining(p, 53) == 0);

    // A flexible site and a Silk-only site must always produce both luxuries.
    const int grass=type("TERRAIN_GRASS"),plains=type("TERRAIN_PLAINS");
    for(int roll=0;roll<2;++roll) {
        reset();
        GC.game.roll=roll;
        GC.resInfo[silk].usage=GC.resInfo[spice].usage=RESOURCEUSAGE_LUXURY;
        GC.resInfo[silk].terrains={grass,plains};GC.resInfo[spice].terrains={grass};
        found(p,1,10);
        GC.map.plots[9].terrain=grass;
        GC.map.plots[13].terrain=plains;
        pick(p,53,0);
        assert(deposits().size()==2 && deposits().at(9)==spice && deposits().at(13)==silk);
        assert(GC.map.plots[13].owner==NO_PLAYER);
    }

    // Only one type fits now. Keep its identity and the missing count through a reload.
    reset();
    GC.resInfo[silk].usage=GC.resInfo[spice].usage=RESOURCEUSAGE_LUXURY;
    GC.resInfo[silk].terrains={plains};GC.resInfo[spice].terrains={grass};
    found(p,1,10);found(p,2,21,false);
    GC.map.plots[7].terrain=plains; // neutral capital site outranks the other city's owned tile
    GC.map.plots[20].terrain=plains;GC.map.plots[20].owner=p.id;
    GC.map.plots[14].terrain=grass;
    GC.map.plots[6].terrain=grass;GC.map.plots[6].owner=p.id;
    GC.map.plots[12].terrain=grass;GC.map.plots[12].owner=1;
    pick(p,53,0);
    assert(deposits().size()==1 && deposits().at(7)==silk && GC.game.effects.Find(p.id,53)->aux==1);
    reload();++GC.game.turn;OnTurnStart(p);
    assert(deposits().size()==1);
    GC.map.plots[24].terrain=grass;
    OnCapitalReady(p);
    assert(deposits().size()==1);
    reload();++GC.game.turn;OnTurnStart(p);
    assert(deposits().size()==2 && deposits().at(24)==spice && !GC.game.effects.Find(p.id,53)->aux);
    GC.map.plots[9].terrain=grass;
    ++GC.game.turn;OnTurnStart(p);
    assert(deposits().size()==2);

    // Rules 15: a holder who already placed two luxuries gets no more.
    reset();
    for(int res:{silk,spice,salt}) { GC.resInfo[res].usage=RESOURCEUSAGE_LUXURY;GC.resInfo[res].terrains.insert(0); }
    found(p, 1, 10);
    GC.map.plots[9].owner=p.id;
    pick(p, 53, 0);
    for(int i=0;i<GC.map.numPlots();++i) GC.map.plots[i].resource=NO_RESOURCE;
    Owned border=Owned();border.card=152;border.player=p.id;border.usedTargets={1,7};
    GC.game.effects.owned.push_back(border);
    Owned& old=*GC.game.effects.Find(p.id,53);
    old.charges=0;old.aux=2;old.target=silk;old.usedTargets={0,1,0,1};
    ChmEffects::MigrateAuditRetunes();
    assert(old.aux==0 && deposits().empty());
    // P32 grants the wonder on capital refresh, without an extra permanent obstacle.
    const Owned& wall=GC.game.effects.owned.back();
    assert(p.borderObstacles==0 && wall.aux==1 && wall.usedTargets.empty());
    OnTurnStart(p);
    placed=deposits();
    assert(placed.empty() && old.aux==0);
}
#if __has_include("StagedBlockade.inc")
struct PortCitizens {
    enum { CITY_HOME_PLOT=0 };
    CvCity* m_pCity;
    CvPlot* plots[NUM_CITY_PLOTS];
    bool m_pabWorkingPlot[NUM_CITY_PLOTS]={};
    int workers=0,unassigned=1;
    CvCity* GetCity() const {return m_pCity;}
    CvPlot* GetCityPlotFromIndex(int i) const {return plots[i];}
    int GetCityIndexFromPlot(const CvPlot* tile) const {
        for(int i=0;i<NUM_CITY_PLOTS;++i) if(plots[i]==tile) return i;
        return -1;
    }
    static CvPlot* plotXY(int x,int,int dx,int dy) {return dy ? nullptr : GC.map.plotByIndex(x+dx);}
    void ChangeNumCitizensWorkingPlots(int n) {workers+=n;}
    void ChangeNumUnassignedCitizens(int n) {unassigned+=n;}
    void DoAddBestCitizenFromUnassigned() {}
#include "StagedBlockade.inc"
};

static void portBlockade(CvCity& port,CvPlot& ocean,CvPlot& coast) {
    PortCitizens citizens{&port,{&ocean,&coast}};
    ocean.m_aiYield[YIELD_FOOD]=2;
    ocean.m_aiYield[YIELD_PRODUCTION]=1;
    coast.m_aiYield[YIELD_PRODUCTION]=2;
    citizens.DoFoundCity();
    citizens.SetWorkingPlot(&coast,true);
    assert(port.workedYields[YIELD_PRODUCTION]==3 && citizens.workers==1);

    CvUnit ship;
    ship.domain=DOMAIN_SEA;
    ship.owner=1;
    CvPlot& adjacent=GC.map.plots[9];
    adjacent.water=true;
    adjacent.units.push_back(&ship);
    citizens.DoVerifyWorkingPlots();
    assert(citizens.IsWorkingPlot(&ocean) && !citizens.IsPlotBlockaded(&ocean));
    assert(!citizens.IsWorkingPlot(&coast) && citizens.IsPlotBlockaded(&coast));
    assert(port.workedYields[YIELD_PRODUCTION]==1 && port.workedYields[YIELD_FOOD]==2);
    adjacent.units.clear();
    citizens.DoVerifyWorkingPlots();
    assert(citizens.IsCanWork(&coast) && port.workedYields[YIELD_PRODUCTION]==1);

    // An old save can have an unworked center and its yields already deducted.
    citizens.SetWorkingPlot(&ocean,false);
    assert(!port.workedYields[YIELD_PRODUCTION] && !port.workedYields[YIELD_FOOD]);
    adjacent.units.push_back(&ship);
    citizens.DoVerifyWorkingPlots();
    assert(port.workedYields[YIELD_PRODUCTION]==1);
    adjacent.units.clear();
    citizens.DoVerifyWorkingPlots();
    citizens.DoVerifyWorkingPlots();
    assert(citizens.IsWorkingPlot(&ocean) && citizens.workers==0 && citizens.unassigned==1);
    assert(port.workedYields[YIELD_PRODUCTION]==1 && port.workedYields[YIELD_FOOD]==2);
}
#endif

static void atlantis() {
    reset();
    CvPlayer& owner=players[0];
    CvPlayer& rival=players[1];
    CvPlot& ocean=GC.map.plots[10];
    CvPlot& coast=GC.map.plots[11];
    CvPlot& lake=GC.map.plots[12];
    ocean.water=coast.water=lake.water=true;
    ocean.terrain=GC.getDEEP_WATER_TERRAIN();
    coast.terrain=lake.terrain=GC.getSHALLOW_WATER_TERRAIN();
    lake.lake=true;
    assert(!ChmAtlantis::CanFound(ocean,&owner));
    pick(owner,ChmAtlantis::Card,0);
    assert(ChmAtlantis::CanFound(ocean,&owner) && ChmAtlantis::CanFound(coast,&owner));
    assert(!ChmAtlantis::CanFound(lake,&owner) && !ChmAtlantis::CanFound(ocean,&rival));

    // Only the holder's own land units walk on the holder's water, lakes included.
    CvPlot& shore=GC.map.plots[13];
    for(CvPlot* tile:{&ocean,&lake,&shore}) tile->owner=owner.id;
    assert(ChmAtlantis::Walks(ocean,owner.id) && ChmAtlantis::Walks(lake,owner.id));
    assert(!ChmAtlantis::Walks(ocean,rival.id) && !ChmAtlantis::Walks(coast,owner.id) && !ChmAtlantis::Walks(shore,owner.id));
    assert(!ChmAtlantis::Walks(coast,NO_PLAYER));
    ocean.owner=rival.id;
    assert(!ChmAtlantis::Walks(ocean,owner.id) && !ChmAtlantis::Walks(ocean,rival.id));
    for(CvPlot* tile:{&ocean,&lake,&shore}) tile->owner=NO_PLAYER;

    assert(ChmAtlantis::CanBuildPlatform(ocean,owner) && ChmAtlantis::CanBuildPlatform(coast,owner));
    assert(!ChmAtlantis::CanBuildPlatform(lake,owner) && !ChmAtlantis::CanBuildPlatform(ocean,rival));
    coast.resource=8;
    assert(!ChmAtlantis::CanBuildPlatform(coast,owner));
    coast.resource=NO_RESOURCE;
    coast.improvement=9;
    assert(!ChmAtlantis::CanBuildPlatform(coast,owner));

#if __has_include("StagedAtlantis.inc")
    CvCitySiteEvaluator site;
    assert(site.CanFound(&ocean,&owner,false) && site.CanFound(&coast,&owner,false));
    assert(!site.CanFound(&lake,&owner,false) && !site.CanFound(&ocean,&rival,false));
    ocean.owner=rival.id;
    assert(!site.CanFound(&ocean,&owner,false));
    ocean.owner=NO_PLAYER;
    ocean.blocked=true;
    assert(!site.CanFound(&ocean,&owner,false));
    ocean.blocked=false;
    ocean.openOcean=true;
    assert(!ocean.isPotentialCityWork());
#endif

    CvCity& port=found(owner,2,10);
    assert(!ChmAtlantis::CanFound(ocean,&owner));
    port.buildings.SetNumRealBuilding(type("BUILDING_LIGHTHOUSE"),1);
    port.buildings.SetNumRealBuilding(type("BUILDING_HARBOR"),1);
    reload();
    assert(ChmAtlantis::Has(owner));
#if __has_include("StagedAtlantis.inc")
    assert(AtlantisPort{&ocean}.isCoastal(0));
    assert(!AtlantisPort{&lake}.isCoastal(0));
    assert(!site.CanFound(&ocean,&owner,false) && !site.CanFound(&coast,&owner,false));
    ocean.cityRadius=1;
    assert(ocean.isPotentialCityWork());
    // The staged calculation excludes stock yields. Neither building adds an Atlantis bonus.
    coast.improvement=NO_IMPROVEMENT;
    for(CvPlot* tile:{&ocean,&coast}) {
        tile->owner=owner.id;
        tile->working=&port;
        assert(tile->calculateYield(YIELD_FOOD)==0 && tile->calculateYield(YIELD_PRODUCTION)==0);
    }
    portBlockade(port,ocean,coast);
#endif
    GC.game.effects.Remove(owner.id,ChmAtlantis::Card);
    assert(!ChmAtlantis::Walks(ocean,owner.id) && !ChmAtlantis::CanBuildPlatform(coast,owner));
}

static void barbarianCamp() {
    reset();
    const int card=ChmSpecials::BarbarianCamp;
    CvPlayer& owner=players[0];
    CvPlayer& rival=players[1];
    const CvPlayer& barbarians=players[BARBARIAN_PLAYER];
    pick(owner,card,0);
    pick(rival,card,2);
    assert(owner.getNumCities()==0 && Remaining(owner,card)==1);
    assert(!Use(owner,card,-1,0) && !Use(owner,card,GC.map.numPlots(),0) && !Use(owner,card,0,1));
    GC.map.plots[8].water=true;
    GC.map.plots[9].owner=1;
    GC.map.plots[10].revealed=false;
    GC.map.plots[11].resource=1;
    GC.map.plots[12].improvement=1;
    GC.map.plots[13].mountain=true;
    GC.map.plots[14].feature=2;
    GC.features[2].noImprovement=true;
    rival.initUnit(1000,15,0,0,0,true);
    GC.map.plots[16].blocked=true;
    for(int plot=8;plot<=16;++plot) assert(!Use(owner,card,plot,0));
    GC.game.noBarbarians=true; // S124 places its own camp even with barbarians off.
    assert(CanUse(owner,card,0,0));
    GC.game.noBarbarians=false;

    const char* expected[]={"UNITCLASS_WARRIOR","UNITCLASS_SWORDSMAN","UNITCLASS_PIKEMAN","UNITCLASS_MUSKETMAN",
                            "UNITCLASS_RIFLEMAN","UNITCLASS_INFANTRY","UNITCLASS_MARINE","UNITCLASS_XCOM_SQUAD"};
    for(int era=0;era<8;++era) {
        GC.game.worldEra=era;
        assert(Use(owner,card,era,0));
        const CvPlot& camp=GC.map.plots[era];
        assert(camp.improvement==GC.game.GetBarbarianCampImprovementType() && camp.getNumUnits()==1);
        const CvUnit& defender=*camp.units[0];
        assert(defender.owner==barbarians.id && defender.type==GC.getInfoTypeForString(expected[era]));
        assert(defender.ai==UNITAI_DEFENSE && defender.moves==0);
        assert(Remaining(owner,card)==0 && ChmSpecials::Detail(0,card,0)==15);
        assert(!Use(rival,card,era,0) && Remaining(rival,card)==1);
        reload();
        GC.game.turn+=14;
        assert(!Use(owner,card,17,0) && ChmSpecials::Detail(0,card,0)==1);
        ++GC.game.turn;
        assert(Remaining(owner,card)==1 && ChmSpecials::Detail(0,card,0)==0);
    }
}

extern std::vector<std::pair<int,int> > reportedUnits;
extern std::vector<std::vector<int> > unitNotifications;
static void airlift() {
    reset();
    CvPlayer& p=players[0];
    CvPlayer& other=players[1];
    CvUnit* far=p.initUnit(1000,0,0,0,0,true);
    CvUnit* logistics=p.initUnit(1000,2,0,0,0,true);
    CvUnit* embarked=p.initUnit(1000,4,0,0,0,true);
    CvUnit* near=p.initUnit(1000,7,0,0,0,true);
    CvUnit* civilian=p.initUnit(2000,14,0,0,0,true);
    CvUnit* trader=p.initUnit(2000,15,0,0,0,true);
    CvUnit* bystander=p.initUnit(1000,12,0,0,0,true);
    CvUnit* worker=p.initUnit(2000,11,0,0,0,true);
    CvUnit* neighbour=other.initUnit(1000,9,0,0,0,true);
    civilian->combat=trader->combat=worker->combat=false;
    trader->info.trade=true;
    logistics->m_iNumAttacks=2;
    embarked->setEmbarked(true);
    embarked->plot()->water=true;
    embarked->plot()->trackUnitSight=true;
    embarked->plot()->changeAdjacentSight(0,embarked->visibilityRange(),true,-1,-1);
    near->ordered=civilian->ordered=embarked->ordered=true;
    near->automated=true;
    pick(p,88,1);
    GC.game.turn=50;
    // Civilians may be selected. Trade units follow their routes.
    assert(!Use(p,88,10,-1) && !Use(p,88,trader->id,0));
    assert(Use(p,88,near->id,0) && Use(p,88,near->id,0)); // toggle off
    for(CvUnit* u : {near,civilian,embarked,logistics,far}) assert(Use(p,88,u->id,0));
    reload();
    assert(ChmSpecials::Detail(0,88,2)==5 && !Use(p,88,bystander->id,0));
    GC.map.plots[10].revealed=false;
    assert(!Use(p,88,10,-1) && !Use(p,88,-1,-1));
    GC.map.plots[10].revealed=true;
    // The 5 land tiles of this area exactly fit the 5 units: a mountain leaves one behind.
    GC.map.plots[8].mountain=true;
    assert(!Use(p,88,10,-1));
    GC.map.plots[8].mountain=false;
    assert(Use(p,88,10,-1) && !Use(p,88,9,-1));
    assert(ChmSpecials::Detail(0,88,0)==10 && ChmSpecials::Detail(0,88,1)==52);
    assert(!Use(p,88,near->id,10) && !Use(p,88,-1,-3));
    OnTurnStart(p);
    assert(near->loc->index==7 && Remaining(p,88)==1);
    reload(); // Confirmed public mark survives the warning; the roster stays locked.
    ++GC.game.turn;
    OnTurnStart(p);OnTurnStart(other);
    assert(near->loc->index==7);
    ++GC.game.turn;
    reportedUnits.clear();
    OnTurnStart(p);
    // Nearest units take the nearest tiles.
    assert(near->loc->index==10 && civilian->loc->index==9 && embarked->loc->index==11);
    assert(logistics->loc->index==8 && far->loc->index==12);
    // Every other unit leaves the area for the nearest tile where it may stand,
    // here beside a unit of the other kind.
    assert(neighbour->loc->index==6 && worker->loc->index==13 && bystander->loc->index==13);
    assert(trader->loc->index==15 && !neighbour->isDelayedDeath());
    // Military units keep their full Movement, but landing uses their attack. A
    // second attack from Blitz or Logistics remains. Civilians stop.
    for(CvUnit* u : {near,embarked,logistics,far}) assert(u->moves==u->maxMoves() && u->moves==120);
    assert(civilian->moves==0);
    assert(near->isOutOfAttacks() && far->isOutOfAttacks() && embarked->isOutOfAttacks() && !logistics->isOutOfAttacks());
    assert(!embarked->isEmbarked() && !near->ordered && !civilian->ordered && !embarked->ordered);
    assert(!near->automated && near->awake && embarked->awake);
    assert(GC.map.plots[4].sightAtRadius[0]==0 && GC.map.plots[4].sightAtRadius[2]==0);
    assert(!Remaining(p,88) && ChmSpecials::Detail(0,88,0)==-1 && ChmSpecials::Detail(0,88,3)==13);
    std::set<int> reported;
    for(size_t i=0;i<reportedUnits.size();++i) if(reportedUnits[i].first==88) reported.insert(reportedUnits[i].second);
    assert(reportedUnits.size()==5 && reported==std::set<int>({near->id,civilian->id,embarked->id,logistics->id,far->id}));
    reload();++GC.game.turn;OnTurnStart(p);
    assert(far->loc->index==12 && !Use(p,88,15,-1));

    GC.game.turn=64;
    assert(!Use(p,88,near->id,0));
    GC.game.turn=65;
    assert(Remaining(p,88)==1 && Use(p,88,near->id,0) && Use(p,88,18,-1));

    // The mark needs a landing tile within 2 tiles for each selected unit.
    // Mountains, water, cities, impassable and unexplored tiles do not count,
    // nor do tiles a selected unit may not enter.
    reset();pick(p,88,2);
    CvUnit* first=p.initUnit(1000,1,0,0,0,true);
    CvUnit* second=p.initUnit(1000,2,0,0,0,true);
    CvUnit* settler=p.initUnit(2000,3,0,0,0,true);
    settler->combat=false;
    for(CvUnit* u : {first,second,settler}) assert(Use(p,88,u->id,0));
    GC.map.plots[8].mountain=true;
    GC.map.plots[9].water=true;
    CvCity& city=found(other,1,11);
    assert(!CanUse(p,88,10,-1));
    assert(Use(p,88,settler->id,0) && CanUse(p,88,10,-1));
    GC.map.plots[12].blocked=true;
    assert(!CanUse(p,88,10,-1));
    GC.map.plots[12].blocked=false;
    GC.map.plots[12].revealed=false;
    assert(!CanUse(p,88,10,-1));
    GC.map.plots[12].revealed=true;
    first->forbiddenTerrain.insert(12);
    assert(!CanUse(p,88,10,-1));
    first->forbiddenTerrain.clear();
    GC.map.plots[12].owner=1;
    assert(!CanUse(p,88,10,-1));
    teams[1].openBorders.insert(0);
    assert(CanUse(p,88,10,-1));
    teams[1].openBorders.clear();
    // A mark is judged on the borders and cities its owner has seen, so it gives
    // nothing hidden by fog away. Units that cannot land there take the nearest land beyond.
    GC.map.plots[12].seenOwner=-1;
    assert(CanUse(p,88,10,-1) && Use(p,88,settler->id,0) && !CanUse(p,88,10,-1));
    city.seen=false;
    GC.map.plots[11].seenOwner=-1;
    assert(Use(p,88,10,-1));
    GC.game.turn+=2;OnTurnStart(p);
    assert(settler->loc->index==10 && second->loc->index==7 && first->loc->index==13 && settler->moves==0);
    assert(teams[0].wars.empty() && teams[1].wars.empty());

    // If the area shrinks during the warning, the units still land, on the
    // nearest land beyond it. Units there make room too.
    reset();pick(p,88,2);
    std::vector<CvUnit*> riders;
    for(int x=0;x<5;++x) riders.push_back(p.initUnit(1000,x,0,0,0,true));
    CvUnit* guard=other.initUnit(1000,13,0,0,0,true);
    for(CvUnit* u : riders) assert(Use(p,88,u->id,0));
    assert(Use(p,88,10,-1));
    found(other,1,11);
    GC.map.plots[12].owner=1;
    reload();GC.game.turn+=2;OnTurnStart(p);
    assert(riders[4]->loc->index==10 && riders[3]->loc->index==9 && riders[2]->loc->index==8);
    assert(riders[1]->loc->index==7 && riders[0]->loc->index==13 && guard->loc->index==14);
    assert(!Remaining(p,88) && teams[0].wars.empty() && teams[1].wars.empty());

    // A selected unit already in the area keeps its tile, Movement and attack.
    reset();pick(p,88,2);
    CvUnit* inside=p.initUnit(1000,11,0,0,0,true);
    CvUnit* outside=p.initUnit(1000,0,0,0,0,true);
    inside->moves=30;
    assert(Use(p,88,inside->id,0) && Use(p,88,outside->id,0) && Use(p,88,10,-1));
    reportedUnits.clear();GC.game.turn+=2;OnTurnStart(p);
    assert(inside->loc->index==11 && inside->moves==30 && !inside->isOutOfAttacks());
    assert(outside->loc->index==10 && reportedUnits.size()==1 && reportedUnits[0].second==outside->id);

    // A unit pushed from the area with nowhere to stand is lost, as in BNW.
    reset();pick(p,88,2);
    CvUnit* lone=p.initUnit(1000,20,0,0,0,true);
    CvUnit* stranded=other.initUnit(1000,10,0,0,0,true);
    lone->setEmbarked(true);
    for(int x=0;x<30;++x) if(x<8 || x>12) GC.map.plots[x].water=true;
    assert(Use(p,88,lone->id,0) && Use(p,88,10,-1));
    GC.game.turn+=2;OnTurnStart(p);
    assert(lone->loc->index==10 && !lone->isEmbarked() && stranded->isDelayedDeath());

    // Pre-Chronoshift warnings without a roster send the nearest military units
    // from outside the area, with pre-rule-9 plans first.
    reset();
    pick(p,88,0);
    near=p.initUnit(1000,7,0,0,0,true);
    CvUnit* tied=p.initUnit(1000,13,0,0,0,true);
    far=p.initUnit(1000,0,0,0,0,true);
    settler=p.initUnit(2000,6,0,0,0,true);
    settler->combat=false;
    Owned* saved=GC.game.effects.Find(0,88);
    saved->target=10;saved->lastTurn=GC.game.turn+2;
    saved->cityCredits[far->id]=11;
    saved->cityCredits[tied->id]=9;
    CvUnit* blocker=other.initUnit(1000,9,0,0,0,true);
    reload();GC.game.turn+=2;OnTurnStart(p);
    assert(tied->loc->index==10 && far->loc->index==9 && near->loc->index==11);
    assert(settler->loc->index==6 && blocker->loc->index==5);
    assert(!Remaining(p,88) && ChmSpecials::Detail(0,88,2)==0);

    // Landing in enemy territory pushes its defenders away. No one is left behind.
    reset();pick(p,88,2);
    for(int x=1;x<=6;++x) p.initUnit(1000,x,0,0,0,true);
    for(int x=8;x<=12;++x) GC.map.plots[x].owner=1;
    teams[0].wars.insert(1);teams[1].wars.insert(0);
    CvUnit* defender=other.initUnit(1000,10,0,0,0,true);
    for(int id=1;id<=5;++id) assert(Use(p,88,id,0));
    assert(!Use(p,88,6,0) && Use(p,88,10,-1));
    reportedUnits.clear();GC.game.turn+=2;OnTurnStart(p);
    // Each unit that lands is reported to its owner's panel.
    reported.clear();
    for(size_t i=0;i<reportedUnits.size();++i) if(reportedUnits[i].first==88) reported.insert(reportedUnits[i].second);
    assert(reportedUnits.size()==5 && reported==std::set<int>({1,2,3,4,5}));
    std::set<int> arrived;
    for(int id=1;id<=5;++id) {
        const CvUnit* u=p.getUnit(id);
        assert(u->moves==120 && u->getX()>=8 && u->getX()<=12 && arrived.insert(u->getX()).second);
    }
    assert(p.getUnit(6)->getX()==6 && defender->loc->index==7 && !Remaining(p,88)); // The closest unit was not selected.
}
static void borrowedUniques() {
    reset();
    CvPlayer &p = players[0];
    CvPlayer &q = players[1];
    const int shrine = type("BUILDING_SHRINE"), pyramid = type("BUILDING_MAYA_PYRAMID"),
              cls = type("BUILDINGCLASS_SHRINE");
    p.civ.buildings[cls] = shrine;
    GC.buildings[shrine].cls = cls;
    GC.buildings[pyramid].cls = cls;
    CvCity &capital = found(p, 1, 1);
    CvCity &colony = found(p, 2, 4, false);
    colony.buildings.real[shrine] = 1;
    pick(p, 39, 1);
    assert(!capital.buildings.GetNumBuilding(pyramid));
    teams[0].techs.known.insert(type("TECH_POTTERY"));
    OnTechAcquired(0, type("TECH_POTTERY"));
    assert(capital.buildings.free[pyramid] == 0 && colony.buildings.real[shrine] == 0 &&
           colony.buildings.real[pyramid] == 1);
    assert(ChmSpecials::CanBorrowBuilding(p, pyramid) && !ChmSpecials::CanBorrowBuilding(q, pyramid));
    assert(!ChmSpecials::MayConstruct(capital, shrine) && ChmSpecials::PyramidPrerequisite(colony, shrine));
    pick(p, 57, 0);
    int bow = type("UNIT_ENGLISH_LONGBOWMAN"), crossbow = type("UNIT_CROSSBOWMAN");
    GC.unitInfo[crossbow].cls = type("UNITCLASS_CROSSBOWMAN");
    assert(ChmSpecials::ReplaceUnit(p, crossbow) == bow && ChmSpecials::ReplaceUnit(q, crossbow) == crossbow && p.units.empty());
    teams[0].techs.known.insert(type("TECH_MACHINERY"));
    OnTechAcquired(0, type("TECH_MACHINERY"));
    assert(p.units.empty());
    OnTechAcquired(0, type("TECH_MACHINERY"));
    assert(p.units.empty());
    teams[1].techs.known.insert(type("TECH_INDUSTRIALIZATION"));
    CvUnit *ranged = q.initUnit(1000, 8, 0, 0, 0, true);
    pick(q, 57, 2); // P155 no longer has an Industrial-era branch.
    assert(ChmSpecials::ReplaceUnit(q, crossbow) == bow && !Use(q, 57, ranged->id, 0));
    ranged->range = 10;
    assert(!Use(q,57,ranged->id,0));
    ranged->type=type("UNITCLASS_MACHINE_GUN");
    ChmEconomy::Trained(ranged);
    assert(!ranged->isHasPromotion(type("PROMOTION_RANGE")));
    // P71 changes the trainable unit for the holder until the augment is removed.
    const int chariot=type("UNIT_CHARIOT_ARCHER"), horse=type("UNIT_HUN_HORSE_ARCHER");
    GC.unitInfo[chariot].cls=type("UNITCLASS_CHARIOT_ARCHER");
    Owned scourge={};
    scourge.player=p.id;
    scourge.card=671;
    scourge.stage=2;
    GC.game.effects.Add(scourge);
    reload();
    assert(ChmSpecials::ReplaceUnit(p,chariot)==horse && ChmSpecials::ReplaceUnit(q,chariot)==chariot);
    GC.game.effects.Remove(p.id,671);
    assert(ChmSpecials::ReplaceUnit(p,chariot)==chariot);

    pick(p, 73, 1);
    int terrace = type("IMPROVEMENT_TERRACE_FARM");
    assert(ChmSpecials::CanBorrowImprovement(p, terrace) && !ChmSpecials::CanBorrowImprovement(q, terrace));
    CvUnit &worker = p.units.at(1);
    assert(!Use(p, 73, worker.id, 0));
    worker.buildable = true;
    assert(!Use(p, 73, worker.id, 0) && Remaining(p, 73) == 0 &&
           p.improvements[std::make_pair(terrace, YIELD_PRODUCTION)] == 0);
}
#include "OwnerPromotions.h"
#include "CityEffectsCases.inc"
#include "MilitaryEconomyCases.inc"
static void unitRewardNotices() {
    reset();
    CvPlayer& p=players[0];
    int soldier=stockArmy(p);
    unitNotifications.clear();
    pick(p,51,1);
    assert(unitNotifications.empty()); // A Settler is pending until the first city.
    found(p,1,4);
    assert(unitNotifications==std::vector<std::vector<int> >({{0,51,1,type("UNITCLASS_SETTLER")}}));

    // The same unit from two cards should have two distinct notices.
    unitNotifications.clear();
    QueueReward(p,63,soldier);
    QueueReward(p,75,soldier);
    QueueReward(p,75,soldier);
    OnCapitalReady(p);
    OnCapitalReady(p);
    assert(unitNotifications==std::vector<std::vector<int> >({{0,63,1,soldier},{0,75,2,soldier}}));
}
static void eightRoundRewards() {
    const char* classes[]={"HORSEMAN","HORSEMAN","HORSEMAN","HORSEMAN","HORSEMAN","KNIGHT","KNIGHT","CAVALRY"};
    const int counts[]={1,1,1,2,2,1,1,1}, experience[]={0,15,30,0,15,0,15,0};
    for(int round=1;round<=8;++round) {
        reset();
        CvPlayer& p=players[0];
        stockArmy(p);
        const int cls=type((std::string("UNITCLASS_")+classes[round-1]).c_str());
        p.civ.unitTypes[cls]=type("UNIT_TEST_UNIQUE");
        pick(p,35,0,round);
        reload();
        found(p,1,5);
        assert(p.units.size()==counts[round-1]);
        for(const auto& entry:p.units) {
            assert(entry.second.type==type("UNIT_TEST_UNIQUE"));
            assert(entry.second.xp==experience[round-1]);
        }
    }

    reset();
    CvPlayer& p=players[0];
    const int soldier=stockArmy(p);
    auto& capital=found(p,1,3);
    auto& colony=found(p,2,22,false);
    const int petra=type("BUILDING_PETRA"), market=type("BUILDING_MARKET");
    capital.orders={{ORDER_CONSTRUCT,market},{ORDER_CONSTRUCT,petra}};
    capital.buildings.invested[petra]=1325;
    colony.buildings.invested[petra]=700; // Production banked in a paused order.
    pick(p,64,1);
    reload();
    assert(p.treasury.gold==20 && p.treasury.cents==25);
    assert(capital.orders.size()==1 && capital.orders[0].iData1==market);
    assert(colony.buildings.invested[petra]==0 && !ChmCities::MayConstruct(colony,petra));
    OnTurnStart(p);
    assert(p.treasury.gold==20);
    pick(p,74,0);
    auto* unit=p.initUnit(soldier,24,0,0,0,true);
    unit->setDamage(80);
    unitNotifications.clear();
    {
        ChmUnits::CombatScope combat(nullptr);
        ChmUnits::CombatDeath(*unit);
        unit->kill(false);
    }
    auto* revived=p.getUnit(p.nextID-1);
    assert(revived->plot()==colony.plot() && revived->getDamage()==25);
    assert(reportedUnits.back()==std::make_pair(74,revived->GetID()));
    reload();
    ++GC.game.turn;
    ChmUnits::OnTurn(p);
    assert(unitNotifications==std::vector<std::vector<int> >({{0,74,1,soldier}}));

    // A loss before founding is reserved across a reload and granted once.
    reset();
    stockArmy(p);
    pick(p,74,0);
    auto* guard=p.initUnit(soldier,4,0,0,0,true);
    {
        ChmUnits::CombatScope combat(nullptr);
        ChmUnits::CombatDeath(*guard);
        guard->kill(false);
    }
    reload();
    assert(Remaining(p,74)==6 && GC.game.engine.units().fallen.size()==1);
    pick(p,ChmAtlantis::Card,0);
    GC.map.plots[5].water=true;
    auto& home=found(p,1,5);
    auto* returned=p.getUnit(p.nextID-1);
    assert(returned->plot()==home.plot() && returned->getMoves()==returned->maxMoves());
    assert(Remaining(p,74)==5 && GC.game.engine.units().fallen.empty());

    // One combat can kill troops from both sides. The occupied city uses
    // the nearest legal tile, including walkable Atlantean water.
    CvPlayer& rival=players[1];
    auto& rivalHome=found(rival,1,18);
    pick(rival,74,0);
    GC.map.plots[4].water=true;
    auto* ally=p.initUnit(soldier,11,0,0,0,true);
    auto* enemy=rival.initUnit(soldier,12,0,0,0,true);
    {
        ChmUnits::CombatScope combat(nullptr);
        ChmUnits::CombatDeath(*ally);
        ChmUnits::CombatDeath(*enemy);
        ally->kill(false);
        enemy->kill(false);
    }
    assert(p.getUnit(p.nextID-1)->plot()==&GC.map.plots[4] && Remaining(p,74)==4);
    assert(rival.getUnit(rival.nextID-1)->plot()==rivalHome.plot() && Remaining(rival,74)==5);
}
#if __has_include("StagedRewardThresholds.inc")
#include "StagedRewardThresholds.inc"
#include "RewardThresholdCases.inc"
#endif
#include "TerrainEffectsCases.inc"
#include "SaltCases.inc"
#ifdef CHM_DEV_PANEL
#include "DeveloperGrantCases.inc"
#endif

static void interestCapAtEachSpeed() {
    for(int speed : {67,100,150,300}) {
        reset();
        GC.game.speed.research=speed;
        CvPlayer& p=players[0];
        GC.game.turn=60;
        p.treasury.gold=10000;
        pick(p,41,1);
        OnTurnStart(p);
        assert(p.treasury.gold==10000);
        for(int turn : {61,99,100,101,300}) {
            GC.game.turn=turn;
            int before=p.treasury.gold;
            OnTurnStart(p);
            assert(p.treasury.gold-before==std::min(turn,50));
            reload();
            OnTurnStart(p);
            assert(p.treasury.gold-before==std::min(turn,50));
        }
    }
}

extern int mealNotifications, mealNotifiedGold;
static void rewardsAtEachSpeed() {
    // Actual stock GameSpeeds percentages. Whole installments are rounded independently.
    const int percentages[]={67,100,150,300}, food[]={10,15,22,45}, treasury[]={23,34,51,103};
    const int meal[]={50,75,112,224}, interval[]={7,10,16,31}, drill[]={8,12,18,36}, refund[]={100,149,224,448};
    for(int i=0;i<4;++i) {
        reset();
        mealNotifications=mealNotifiedGold=0;
        GC.game.speed.research=percentages[i];
        CvPlayer& p=players[0];
        pick(p,2,0);
        pick(p,9,0);
        pick(p,21,0);
        reload();
        CvCity& city=found(p,1,1);
        assert(city.food==food[i] && p.treasury.gold==treasury[i] && Happiness(0)==2);
        assert(Value(42,"Gold",0)==1 && Value(17,"RefundPercent",0)==30 && Value(17,"MaxRefund",0)==refund[i]);
        assert(Value(88,"WarningTurns",0)==2 && Value(74,"Charges",0)==6);
        pick(p,27,0);
        assert(Use(p,27,city.GetID(),0) && GC.game.effects.Find(0,27)->aux==drill[i]);
        for(int n=1;n<=4;++n) {
            GC.game.turn=n*interval[i]-1;
            OnTurnStart(p);
            assert(p.treasury.gold==treasury[i]+(n-1)*meal[i]);
            assert(mealNotifications==n-1);
            ++GC.game.turn;
            OnTurnStart(p);
            OnTurnStart(p);
            assert(p.treasury.gold==treasury[i]+n*meal[i]);
            assert(mealNotifications==n && mealNotifiedGold==n*meal[i]);
            reload();
        }
        GC.game.turn+=interval[i];
        OnTurnStart(p);
        assert(p.treasury.gold==treasury[i]+4*meal[i]);
        assert(mealNotifications==4);
    }
}

#include "OwnerPromotions.inc"

int main() {
    ownerPromotions();
    rewardsAtEachSpeed();
    interestCapAtEachSpeed();
    unitRewardNotices();
    eightRoundRewards();
#ifdef CHM_DEV_PANEL
    allDeveloperGrants();
    independentPandoraPrize();
#endif
    pickBeforeFounding();
    firstCityByTransfer();
    exercisedCards.clear(); // Individual effect assertions below still have to cover each card.
    trailblazerMovementAndSight();
    scoutUpgrades();
    grantsAndStocks();
    promotionsResearchAndPlots();
    automaticPlotYields();
    reviewedHillYields();
    plantingAndMigration();
    saltPlacements();
    goldReviewPersistence();
    treasureTrove();
    barbarianCamp();
    atlantis();
    airlift();
    borrowedUniques();
    cityOpening();
    lostCitiesWhileAssigning();
    migratedSilverAwards();
    cartographer();
    tileAndWorkerOrders();
    cityTargetsAndYields();
    constructionAndSupply();
    romeOldestCities();
    automaticRewardsAcrossSaves();
    claimOverdueSupplyBox();
    citiesAcrossEras();
    economicModifiers();
    tradeUnitOrigins();
    diplomacyAndProduction();
    capitalTraining();
    recruitsAndCombat();
    civilizationUnitGifts();
    transitAndCopy();
    armyBeforeFirstCity();
    nuclear();
    unitUpgradeAndAttackCases();
    reviewedPrismaticUnits();
    prismaticReviewMigration();
#if __has_include("StagedRewardThresholds.inc")
    giftedRewardThresholds();
#endif
    for (int card = 1; card <= 91; ++card)
        if (card != 11)
            assert(exercisedCards.count(card));
    std::cout << "Passed: "<<90<<" non-treasury cards via production draft, SQL, effects and save stream; S11 uses the "
                 "separate network integration test.\n";
}
