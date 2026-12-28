#if __has_include("StagedTradeCommands.inc")
#include "../native/engineering/CHMEngineering.h"
#define VALIDATE_OBJECT
#include "StagedTradeCommands.inc"
#undef VALIDATE_OBJECT
#endif

static void tradeUnitOrigins() {
    reset();
    CvPlayer& p=players[0];
    const int caravan=type("UNITCLASS_CARAVAN"), ship=type("UNITCLASS_CARGO_SHIP");
    GC.unitInfo[caravan].trade=true;
    GC.unitInfo[ship].trade=true;GC.unitInfo[ship].domain=DOMAIN_SEA;
    pick(p,46,0);
    reload();OnTurnStart(p);
    assert(p.units.empty() && GC.game.effects.grants.size()==1);
    // An ordinary civilian already occupies the founding tile.
    CvUnit* worker=p.initUnit(type("UNITCLASS_WORKER"),5,0,NO_UNITAI,NO_DIRECTION,false);
    GC.map.plots[6].owner=p.id;
    CvCity& home=found(p,1,5);
    CvUnit& trader=p.units.at(2);
    assert(trader.plot()==home.plot() && worker->plot()==home.plot() && trader.getUnitType()==caravan);
    assert(trader.ai==UNITAI_TRADE_UNIT && trader.getMoves()>0 && ChmEconomy::ExtraRoutes(p.id)==1);
    assert(GC.game.effects.grants.empty());
    CvCity& target=found(players[1],1,14);
#if __has_include("StagedTradeCommands.inc")
    assert(trader.canChangeTradeUnitHomeCity(trader.plot()));
    assert(!trader.canMakeTradeRouteAt(trader.plot(),target.getX(),0,0));
    p.trade.reachable=&target;
    assert(trader.canMakeTradeRouteAt(trader.plot(),target.getX(),0,0));
#endif
    // Exercise an older save: the idle caravan was misplaced, another is on a route.
    trader.setXY(6,0);trader.finishMoves();
#if __has_include("StagedTradeCommands.inc")
    assert(!trader.canMakeTradeRouteAt(trader.plot(),target.getX(),0,0));
#endif
    CvUnit* travelling=p.initUnit(caravan,7,0,UNITAI_TRADE_UNIT,NO_DIRECTION,false);
    const CvCity& otherTarget=found(players[2],1,20);
    GC.game.trade.m_aTradeConnections.push_back({p.id,5,0,otherTarget.getX(),0,travelling->GetID()});
    GC.game.effects.Find(p.id,46)->aux=0;
    reload();OnTurnStart(p);
    assert(trader.plot()==home.plot() && trader.getMoves()>0 && travelling->plot()->getX()==7);
    assert(p.units.size()==3 && GC.game.effects.grants.empty());
    trader.finishMoves();reload();OnTurnStart(p);
    assert(!trader.getMoves() && travelling->plot()->getX()==7 && p.units.size()==3);
    // A sea grant waits for an owned port even if a foreign port already exists.
    target.coastal=true;
    QueueType(p,ship);OnCapitalReady(p);reload();
    assert(p.units.size()==3 && GC.game.effects.grants.size()==1);
    CvCity& port=found(p,2,11,false);port.coastal=true;
    OnCapitalReady(p);
    assert(p.units.at(4).plot()==port.plot() && p.units.at(4).getMoves()>0 && GC.game.effects.grants.empty());
    home.coastal=true;
    QueueType(p,ship);OnCapitalReady(p);
    assert(p.units.at(5).plot()==home.plot());
#if __has_include("StagedTradeCommands.inc")
    assert(p.units.at(4).makeTradeRoute(target.getX(),0,0) && p.units.at(4).isDelayedDeath());
    assert(trader.makeTradeRoute(target.getX(),0,0) && trader.isDelayedDeath());
    const auto& routes=GC.game.trade.m_aTradeConnections;
    assert(!ChmEngineering::HasTradeCapacity(p));
    assert(routes.size()==3 && routes[1].m_iOriginX==port.getX() && routes[2].m_iOriginX==home.getX());
    assert(routes[1].m_iDestX==target.getX() && routes[2].m_iDestX==target.getX());
#endif
}

static void economicModifiers() {
    reset();
    CvPlayer &p = players[0];
    auto &cap = found(p, 1, 1);
    pick(p, 1, 0);
    assert(ChmEconomy::PlotPrice(0, 60) == 30 && ChmEconomy::PlotPrice(1, 60) == 60);
    for (int i = 0; i < 5; ++i)
        ChmEconomy::BoughtPlot(0);
    assert(ChmEconomy::PlotPrice(0, 60) == 60);
    pick(p, 44, 1);
    CvUnit *unit = p.initUnit(1000, 1, 0, 0, 0, true);
    ChmEconomy::Trained(unit);
    assert(unit->xp == 10);
    pick(p, 22, 1);
    pick(p, 59, 1);
    assert(ChmEconomy::UpgradePrice(*unit, 200, false) == 0 && Remaining(p, 59) == 5);
    for (int i = 0; i < 4; ++i)
        ChmEconomy::UpgradePrice(*unit, 200, true);
    assert(ChmEconomy::UpgradePrice(*unit,200,true)==0);
    assert(ChmEconomy::UpgradePrice(*unit, 200, false) == 10 && Remaining(p, 22) == 160);
    assert(ChmEconomy::UpgradePrice(*unit, 200, true) == 10 && ChmEconomy::UpgradePrice(*unit, 200, true) == 170);
    pick(p, 17, 1);
    pick(p, 86, 1);
    assert(p.treasury.gold == 600);
    ChmEconomy::GoldPurchase(cap, 400);  // 30% is 120, capped at 100.
    assert(cap.overflowProd == 6000 && p.treasury.gold == 700);
    ChmEconomy::GoldPurchase(cap, 20);
    assert(cap.overflowProd == 6000 && p.treasury.gold == 706 && Remaining(p, 17) == 1);
    cap.building = 1;
    ++GC.game.turn;
    ChmEconomy::GoldPurchase(cap, 100);
    assert(cap.production == 1500 && p.treasury.gold == 736);
    pick(p, 19, 1);
    assert(p.treasury.gold == 771);
    ChmEconomy::BarbarianKilled(0);
    ChmEconomy::BarbarianKilled(0);
    ChmEconomy::BarbarianKilled(0);
    assert(p.treasury.gold == 841 && Remaining(p, 19) == 0);
    ++GC.game.turn;
    ChmEconomy::GoldPurchase(cap,1200);
    assert(cap.production==7500);
}
static void diplomacyAndProduction() {
    reset();
    CvPlayer &p = players[0];
    CvPlayer &q = players[1];
    auto &cap = found(p, 1, 1);
    auto &copy = found(p, 2, 5, false);
    auto &foreign = found(q, 1, 12);
    for (int n = 4; n <= 5; ++n)
        players[n].minorCiv = true;
    pick(p, 20, 1);
    assert(!Use(p, 20, 4, 0));
    teams[0].met.insert(4);
    teams[0].met.insert(5);
    assert(Use(p, 20, 4, 0) && p.treasury.gold == 0 && players[4].minor.friendship[0] == 35);
    pick(p, 50, 2);
    assert(Use(p, 50, 4, 0) && ChmEconomy::GiftInfluence(0, 40) == 50 && players[4].minor.friendship[0] == 125);
    pick(p, 80, 1);
    assert(Use(p, 80, 4, 0) && !Use(p, 80, 4, 0) && Use(p, 80, 5, 0));
    players[4].minor.ally = 0;
    players[5].minor.ally = 0;
    players[4].currentScience100=2300;players[5].currentScience100=2599;
    players[4].currentCulture=6;players[5].currentCulture=7;
    found(players[4],1,20).rate=1800;found(players[5],1,24).rate=3099;
    // The allied city-state share follows the capital independently of the Palace.
    assert(ChmEconomy::CityYield(cap,YIELD_CULTURE)==3);
    assert(ChmEconomy::CityYield(cap,YIELD_SCIENCE)==12 && !ChmEconomy::CityYield(copy,YIELD_SCIENCE));
    cap.buildings.real[type("BUILDINGCLASS_PALACE")]=1;
    assert(!PalaceYield(cap,YIELD_CULTURE) && !PalaceYield(cap,YIELD_SCIENCE));
    assert(ChmEconomy::CityYield(cap,YIELD_PRODUCTION)==12);
    pick(p, 46, 1);
    assert(ChmEconomy::ExtraRoutes(0) == 1 && p.units.at(1).type == type("UNITCLASS_CARAVAN"));
    GC.game.trade.m_aTradeConnections.push_back({0, 1, 0, 12, 0});
    assert(!PalaceYield(cap, YIELD_PRODUCTION) && ChmEconomy::CityYield(cap, YIELD_PRODUCTION) == 13 &&
           ChmEconomy::CityYield(foreign, YIELD_PRODUCTION) == 0);
    p.diplomacy.friends.insert(1);
    assert(ChmEconomy::CityYield(foreign, YIELD_PRODUCTION) == 1);
    GC.game.trade.m_aTradeConnections.push_back({0,1,0,5,0});
    assert(!PalaceYield(cap,YIELD_PRODUCTION) && ChmEconomy::CityYield(cap,YIELD_PRODUCTION)==14 && ChmEconomy::CityYield(copy,YIELD_PRODUCTION)==1);
    GC.game.trade.m_aTradeConnections.pop_back();
    pick(p, 78, 1);
    teams[1].techs.known.insert(30);
    assert(!Use(p,78,30,-1));
    teams[0].met.insert(1);teams[1].met.insert(0);
    assert(!Use(p,78,30,1) && Use(p,78,30,-1) && teams[0].techs.known.count(30));
    teams[0].techs.known.insert(31);
    pick(q, 78, 1);
    Preview tech;
    const int beforeTech=q.treasury.gold;
    assert(PreviewUse(q,78,31,-1,tech) && tech.gold==120 && q.treasury.gold==beforeTech);
    assert(Use(q, 78, 31, -1) && q.treasury.gold-beforeTech==tech.gold && teams[1].techs.known.count(31));
    pick(p, 77, 1);
    assert(Use(p, 77, 1, 0) && !Use(p, 77, 1, 0) && Use(p, 77, 2, 0));
    assert(ChmEconomy::CityYield(copy,YIELD_PRODUCTION)==3);
    int market = type("BUILDING_MARKET"), cls = type("BUILDINGCLASS_MARKET");
    GC.buildings[market].cls = cls;
    p.civ.buildings[cls] = market;
    ChmEconomy::BuildingFinished(cap, market);
    assert(!copy.buildings.real[market] && copy.buildings.invested[market]==copy.needed*50);
    copy.buildings.invested[market]=copy.needed*70;
    ChmEconomy::BuildingFinished(cap,market);
    assert(copy.buildings.invested[market]==copy.needed*70);
    int wonder = type("BUILDING_WONDER");
    GC.buildings[wonder].limit = 1;
    pick(p, 71, 1);
    cap.building = wonder;
    cap.production = 5000;
    Preview preview;
    assert(PreviewUse(p,71,1,wonder,preview));
    const int beforeWonder=p.treasury.gold;
    assert(preview.gold==150 && beforeWonder>=150);
    cap.building=market;
    assert(!Use(p,71,1,wonder) && p.treasury.gold==beforeWonder);
    cap.building=wonder;
    p.treasury.gold=149;
    assert(!Use(p,71,1,wonder) && p.treasury.gold==149 && cap.production==5000 && Remaining(p,71)==1);
    p.treasury.gold=beforeWonder;
    assert(Use(p,71,1,wonder) && p.treasury.gold==beforeWonder-150);
    assert(cap.production==10000 && cap.building==wonder && cap.completed==0 && Remaining(p,71)==0);
    reload();
    assert(GC.game.effects.Find(p.id,71)->cityCredits.at(wonder)==cap.GetID());
    assert(!Use(p,71,1,wonder) && Remaining(p,71)==0);
    ++teams[0].era;
    // An era change cannot spend a second charge on a fully funded order.
    assert(Remaining(p,71)==1 && !PreviewUse(p,71,1,wonder,preview) && !Use(p,71,1,wonder));
    assert(p.treasury.gold==beforeWonder-150 && cap.completed==0);
    // Only the normal city production step finishes the queued Wonder.
    ++GC.game.turn;
    OnTurnStart(p);
    assert(cap.building==wonder && cap.production==10000 && cap.completed==0);
#if __has_include("StagedFinishOrder.inc")
    cap.changeProductionTimes100(cap.getCurrentProductionDifferenceTimes100(false,true));
    cap.finishOrderIfReady();
    assert(cap.completed==1 && cap.building==NO_BUILDING);
#endif
    const int next=type("BUILDING_ANOTHER_WONDER");
    GC.buildings[next].limit=1;
    copy.building=next;
    copy.production=9950;
    p.treasury.gold=120;
    assert(PreviewUse(p,71,2,next,preview) && preview.gold==2); // 0.50 Production, rounded up once.
    copy.production=9999;
    assert(Use(p,71,2,next) && p.treasury.gold==119 && copy.production==10000 && !copy.completed);
}
static int stockArmy(CvPlayer &p) {
    int infantry = type("UNIT_TEST_INFANTRY");
    auto &info = GC.unitInfo[infantry];
    info.combat = 22;
    info.combatType = type("UNITCOMBAT_GUN");
    info.cls = type("UNITCLASS_TEST_INFANTRY");
    p.civ.unitTypes[info.cls]=infantry;
    int bow = type("UNITCLASS_ARCHER");
    GC.unitInfo[bow].ranged = 14;
    GC.unitInfo[bow].combat = 6;
    GC.unitInfo[bow].combatType = type("UNITCOMBAT_ARCHER");
    GC.unitInfo[bow].cls = bow;
    int horse = type("UNIT_HORSEMAN");
    GC.unitInfo[horse].combat = 16;
    GC.unitInfo[horse].combatType = type("UNITCOMBAT_MOUNTED");
    GC.unitInfo[horse].cls = type("UNITCLASS_HORSEMAN");
    p.civ.unitTypes[GC.unitInfo[horse].cls]=horse;
    for (int i = 0; i < 14; ++i)
        GC.map.plots[i].owner = p.id;
    return infantry;
}
static void civilizationUnitGifts() {
    reset();
    CvPlayer& p=players[0];
    stockArmy(p);
    const int horse=type("UNIT_HORSEMAN"), horseClass=type("UNITCLASS_HORSEMAN");
    const int companion=type("UNIT_GREEK_COMPANIONCAVALRY"), khan=type("UNIT_MONGOLIAN_KHAN");
    GC.unitInfo[companion]=GC.unitInfo[horse];
    p.civ.unitTypes[horseClass]=companion;
    players[1].civ.unitTypes[horseClass]=horse;
    pick(p,35,0);
    pick(p,84,1);
    reload();
    auto waiting=GC.game.effects.PendingGrants(p.id,0,GC.game.engine.units());
    assert(waiting.size()==2 && waiting[companion]==3 && waiting[khan]==1 && p.units.empty());
    found(p,1,5);
    int horses=0,trained=0,generals=0;
    for(const auto& entry:p.units) {
        const CvUnit& unit=entry.second;
        if(unit.type==khan) ++generals;
        if(unit.type==companion) {
            ++horses;
            if(unit.isHasPromotion(type("PROMOTION_CHM_ARMY"))) ++trained;
        }
    }
    reload();OnTurnStart(p);
    assert(horses==3 && trained==2 && generals==1 && p.units.size()==4 && p.resources[type("RESOURCE_HORSE")]==2);

    // A trainable Camel Archer fills the Knight slot. It must not leak to a different civilization.
    for(int scenario=0;scenario<3;++scenario) {
        reset();stockArmy(p);
        const int knight=type("UNIT_KNIGHT"), knightClass=type("UNITCLASS_KNIGHT"), camel=type("UNIT_ARABIAN_CAMELARCHER");
        GC.unitInfo[knight]=GC.unitInfo[horse];
        GC.unitInfo[knight].cls=knightClass;GC.unitInfo[knight].combat=20;
        GC.unitClasses[knightClass].defaultUnit=knight;
        GC.unitInfo[camel]=GC.unitInfo[knight];GC.unitInfo[camel].combatType=type("UNITCOMBAT_ARCHER");
        GC.unitInfo[camel].combat=17;GC.unitInfo[camel].ranged=21;
        p.civ.unitTypes[knightClass]=scenario==2 ? knight : camel;
        CvCity& city=found(p,1,5);
        if(scenario==1) city.untrainable.insert(camel);
        pick(p,35,1,6);
        assert(p.units.size()==1 && p.units.begin()->second.type==(scenario==2 ? knight : camel));
    }

    reset();stockArmy(p);
    const int pathfinder=type("UNIT_SHOSHONE_PATHFINDER");
    p.civ.unitTypes[type("UNITCLASS_SCOUT")]=pathfinder;
    found(p,1,5);pick(p,32,0);
    assert(p.units.size()==2);
    for(const auto& entry:p.units) // G02 gives the Shoshone Scouts too.
        assert(entry.second.type==type("UNIT_SCOUT") && entry.second.isHasPromotion(type("PROMOTION_GOODY_HUT_PICKER"))==(entry.first==1));
}

static void reviewedPrismaticUnits() {
    reset();
    CvPlayer& p=players[0];
    const int basic=stockArmy(p),classID=GC.unitInfo[basic].cls;
    const int advanced=type("UNIT_ADVANCED_TEST"),foreign=type("UNIT_FOREIGN_TEST"),tech=type("TECH_ADVANCED_TEST");
    GC.unitInfo[advanced]=GC.unitInfo[basic];
    GC.unitInfo[advanced].cls=type("UNITCLASS_ADVANCED_TEST");
    GC.unitInfo[advanced].tech=tech;GC.unitInfo[advanced].combat=55;
    p.civ.unitTypes[GC.unitInfo[advanced].cls]=advanced;
    GC.techInfo[tech].era=3;
    // A Faith-only Fox Apostle must lose to eligible infantry even when stronger.
    const int apostle=type("UNIT_CHM_FOX_APOSTLE");
    GC.unitInfo[apostle]=GC.unitInfo[advanced];
    GC.unitInfo[apostle].cls=type("UNITCLASS_CHM_FOX_APOSTLE");
    GC.unitInfo[apostle].combatType=type("UNITCOMBAT_MELEE");
    GC.unitInfo[apostle].combat=60;
    p.civ.unitTypes[GC.unitInfo[apostle].cls]=apostle;
    GC.unitInfo[foreign]=GC.unitInfo[basic];GC.unitInfo[foreign].cls=classID;GC.unitInfo[foreign].combat=99;
    assert(ChmUnits::WorldInfantry(p)==basic && ChmUnits::Infantry(p)==NO_UNIT);
    GC.game.worldEra=3;
    assert(ChmUnits::WorldInfantry(p)==advanced && !teams[0].techs.HasTech(tech));
    pick(p,63,1);
    auto waiting=GC.game.effects.PendingGrants(p.id,0,GC.game.engine.units());
    assert(waiting[advanced]==1 && waiting[type("UNIT_SHOSHONE_PATHFINDER")]==1);
    found(p,1,5);
    assert(ChmUnits::Infantry(p)==advanced);
    pick(p,76,1);
    const int archer=type("UNITCLASS_ARCHER"),promotion=type("PROMOTION_LOGISTICS");
    CvUnit* bought=p.initUnit(archer,12,0,0,0,true);
    assert(!bought->isHasPromotion(promotion) && ChmUnits::IsArcheryLine(*bought));
    assert(Remaining(p,76)==5);
    ChmUnits::OnTrainedOrPurchased(*bought);
    assert(bought->isHasPromotion(promotion) && Remaining(p,76)==4);
    for(const char* cls : {"UNITCLASS_KNIGHT","UNITCLASS_CHARIOT_ARCHER"}) {
        CvUnit* mounted=p.initUnit(type(cls),23,0,0,0,true);
        mounted->info.combatType=type("UNITCOMBAT_ARCHER");
        mounted->info.ranged=16;
        mounted->combat=true;
        ChmUnits::OnTrainedOrPurchased(*mounted);
        assert(!ChmUnits::IsArcheryLine(*mounted) && !mounted->isHasPromotion(promotion) && Remaining(p,76)==4);
    }
    CvUnit* first=nullptr;
    for(int i=0;i<6;++i) {
        CvUnit* u=p.initUnit(archer,13+i,0,0,0,true);
        if(i==2) u->info.combatType=type("UNITCOMBAT_SIEGE");
        ChmUnits::OnTrainedOrPurchased(*u);
        assert(u->isHasPromotion(promotion)==(i<4));
        if(!i) first=u;
    }
    assert(Remaining(p,76)==0);
    auto melee=p.initUnit(basic,22,0,0,0,true);
    ChmUnits::OnUpgrade(*first,*melee);
    reload();
    assert(ChmUnits::ExtraMoves(*melee)==1 && ChmUnits::ExtraMoves(*bought)==0); // P03 moves only melee and gunpowder units.
    for(int round=3;round<=8;++round) {
        reset();stockArmy(p);
        pick(p,84,0,round);
        const int troop=type(round==3 ? "UNIT_EGYPTIAN_WARCHARIOT" : round<=6 ? "UNIT_HORSEMAN" : "UNIT_MONGOLIAN_KESHIK");
        auto pending=GC.game.effects.PendingGrants(0,0,GC.game.engine.units());
        assert(pending.size()==2 && pending[type("UNIT_MONGOLIAN_KHAN")]==1 && pending[troop]==2);
        reload();found(p,1,5);
        assert(p.units.size()==3);
        for(const auto& entry:p.units) {
            const CvUnit& unit=entry.second;
            assert(unit.isHasPromotion(type("PROMOTION_CHM_ARMY"))==(unit.type==troop));
        }
    }
}
static void prismaticReviewMigration() {
    reset();
    CvPlayer& p=players[0];
    int infantry=stockArmy(p);
    CvUnit* veteran=p.initUnit(infantry,5,0,0,0,true);
    legacyReward(73,3);
    legacyReward(76,1).usedTargets.push_back(veteran->id);
    legacyReward(82,2,91).usedTargets.push_back(14);
    legacyReward(66,0).target=2;
    reload();
    ChmCities::MigratePrismaticReviews();
    assert(!Remaining(p,73) && Remaining(p,76)==4);
    assert(veteran->isHasPromotion(type("PROMOTION_SECOND_ATTACK")));
    assert(Remaining(p,82)==1 && GC.game.effects.Find(0,82)->usedTargets.front()==14 && GC.game.effects.Find(0,82)->aux==91);
    assert(GC.game.effects.Find(0,66)->target==-1 && GC.game.effects.grants.empty());
    reload();
    assert(Remaining(p,76)==4 && Remaining(p,82)==1 && !Remaining(p,73));
}
static void armyBeforeFirstCity() {
    reset();
    CvPlayer& p=players[0];
    stockArmy(p);
    pick(p,84,0);
    std::map<int,int> waiting=GC.game.effects.PendingGrants(0,0,GC.game.engine.units());
    const int khan=type("UNIT_MONGOLIAN_KHAN"),chariot=type("UNIT_EGYPTIAN_WARCHARIOT");
    assert(waiting.size()==2 && waiting[chariot]==2 && waiting[khan]==1);
    reload();
    found(p,1,5);
    assert(p.units.size()==3 && p.units.at(1).type==khan && p.units.at(2).type==chariot && p.units.at(3).type==chariot);
    assert(GC.game.effects.PendingGrants(0,0,GC.game.engine.units()).empty());
    reload();
    ChmUnits::OnTurn(p);
    OnTurnStart(p);
    assert(p.units.size()==3);
}
static void capitalTraining() {
    reset();
    CvPlayer& p=players[0];
    const int infantry=stockArmy(p), horns=type("PROMOTION_BUFFALO_HORNS");
    const int army=type("PROMOTION_CHM_ARMY"), ship=type("UNIT_TEST_SHIP");
    GC.unitInfo[ship].domain=DOMAIN_SEA;
    GC.unitInfo[ship].ranged=15;
    auto& capital=found(p,1,5);
    capital.trainingXP=15;capital.trainingPromotion=horns;
    QueueReward(p,133,infantry,army,30);
    QueueReward(p,51,type("UNITCLASS_SETTLER"));
    QueueReward(p,134,ship,-1,15);
    OnCapitalReady(p);
    assert(p.units.size()==2 && p.units.at(1).xp==45);
    assert(p.units.at(1).isHasPromotion(horns) && p.units.at(1).isHasPromotion(army));
    assert(!p.units.at(2).xp && !p.units.at(2).isHasPromotion(horns));
    assert(p.units.at(1).getMoves()==0 && p.units.at(2).getMoves()==p.units.at(2).maxMoves());
    reload();
    auto& port=found(p,2,12,false);
    port.coastal=true;port.trainingXP=60;
    OnCapitalReady(p);OnCapitalReady(p);
    assert(p.units.size()==3 && p.units.at(3).loc==port.plot() && p.units.at(3).xp==30);
    assert(p.units.at(3).getMoves()==0);
    pick(p,49,1);
    assert(p.units.at(4).xp==45 && p.units.at(4).isHasPromotion(horns));
    const int boat=type("UNITCLASS_WORKBOAT");
    GC.unitInfo[boat].domain=DOMAIN_SEA;
    CvUnit* worker=CreateRewardUnit(p,96,boat,&port);
    assert(worker && worker->getMoves()==worker->maxMoves() && !worker->xp);
}
static void recruitsAndCombat() {
    reset();
    CvPlayer &p = players[0];
    CvPlayer &q = players[1];
    int infantry = stockArmy(p), archer = type("UNITCLASS_ARCHER");
    pick(p, 49, 1);
    pick(p, 79, 2);
    assert(p.units.empty());
    std::map<int,int> recruits=GC.game.effects.PendingGrants(0,0,GC.game.engine.units());
    assert(recruits.size()==1 && recruits[NO_UNIT]==3);
    reload();
    found(p, 1, 6);
    assert(GC.game.effects.PendingGrants(0,0,GC.game.engine.units()).empty());
    assert(p.units.size() == 3 && p.units.at(1).type == infantry &&
           p.units.at(2).isHasPromotion(type("PROMOTION_CHM_HUNTER")));
    CvUnit *hunter = p.getUnit(2);
    CvUnit *barb = q.initUnit(infantry, 15, 0, 0, 0, true);
    barb->barbarian = true;
    ChmEconomy::BarbarianKilled(0);
    assert(!p.treasury.gold && !Remaining(p,49));
    barb->barbarian=false;
    ChmEconomy::OnKill(p.units.at(1),*barb);
    assert(p.treasury.gold==barb->getUnitInfo().GetCombat()*30/100 && p.units.at(1).xp==30);
    ChmEconomy::OnKill(*hunter,*barb); // Every melee or gunpowder land unit earns the bounty.
    const int ordinaryGold=p.treasury.gold;
    assert(ordinaryGold==2*(barb->getUnitInfo().GetCombat()*30/100));
    const int air=type("UNIT_TEST_FIGHTER");
    GC.unitInfo[air].ranged=23;
    CvUnit* plane=q.initUnit(air,24,0,0,0,true);
    ChmEconomy::OnKill(p.units.at(1),*plane);
    assert(p.treasury.gold==ordinaryGold+23*30/100);
    barb->barbarian=true;
    ChmUnits::OnBattleKill(hunter, barb);
    assert(ChmEconomy::FreePromotion(*hunter, false) && Remaining(p, 79) == 2);
    assert(ChmEconomy::FreePromotion(*hunter, true) && !ChmEconomy::FreePromotion(*hunter, false));
    pick(p, 32, 0);
    assert(p.overflow == 0 && p.units.at(4).isHasPromotion(type("PROMOTION_GOODY_HUT_PICKER")));
    assert(p.units.at(4).isHasPromotion(type("PROMOTION_GOODY_HUT_PICKER")) && !p.units.at(5).isHasPromotion(type("PROMOTION_GOODY_HUT_PICKER")));
    assert(p.units.at(4).visibilityRange()==2);
    p.units.at(4).setEmbarked(true);
    assert(p.units.at(4).visibilityRange()==1);
    p.units.at(4).setEmbarked(false);
    pick(p, 35, 1);
    assert(p.resources[type("RESOURCE_HORSE")] == 2 && p.units.at(6).type == type("UNIT_HORSEMAN"));
    pick(p, 15, 2);
    CvUnit *mate = p.getUnit(3);
    hunter->setXY(22,0);mate->setXY(23,0);p.getUnit(1)->setXY(21,0);
    assert(!Use(p,15,hunter->id,mate->id) && Use(p,15,hunter->id,0));
    assert(hunter->xp==20 && p.getUnit(1)->xp==40 && mate->xp==0);
    pick(p, 45, 1);
    hunter->dmg = 60;
    barb->barbarian = false;
    ChmUnits::OnBattleKill(hunter, barb);
    ChmUnits::OnBattleKill(hunter, barb);
    assert(hunter->dmg == 48 && ChmUnits::ExtraHealing(*hunter) == 7);
    pick(p, 28, 2);
    assert(Use(p, 28, mate->id, 0));
    ChmUnits::AfterAttack(0, mate->id, true, false);
    ChmUnits::AfterAttack(0, mate->id, true, false);
    reload();
    assert(ChmUnits::AttackBonus(*mate, barb, false) == 25);
    {
        ChmUnits::SupportScope scope(true);
        assert(!ChmUnits::AttackBonus(*mate, barb, false));
    }
    ChmUnits::AfterAttack(0, mate->id, true, false);
    assert(!ChmUnits::AttackBonus(*mate, barb, false));
    unitNotifications.clear();
    pick(p, 40, 1);
    CvUnit *bow = p.getUnit(p.nextID-1);
    assert(bow->type == archer);
    bow->xp = 30;
    bow->dmg = 34;
    assert(Use(p, 40, bow->id, 0));
    CvUnit *converted = p.getUnit(p.nextID-1);
    assert(converted->xp == 30 && converted->dmg == 34 && converted->type == infantry);
    assert(unitNotifications==std::vector<std::vector<int> >({{0,40,1,archer},{0,40,1,infantry}}));
    ChmUnits::AfterAttack(0, converted->id, true, true);
    ChmUnits::AfterAttack(0, converted->id, true, true);
    assert(converted->dmg == 24);
    CvUnit *ranged = p.initUnit(archer, 16, 0, 0, 0, true);
    const int beforeArcher=p.treasury.gold;
    ChmEconomy::OnKill(*ranged,*barb);
    assert(p.treasury.gold==beforeArcher); // Ranged units earn no G19 bounty.
    pick(p, 54, 1);
    pick(p, 76, 1);
    ChmUnits::OnTrainedOrPurchased(*ranged);
    ChmEconomy::Trained(ranged);
    assert(!Use(p, 54, hunter->id, 0) && !Use(p, 54, ranged->id, 0) && !Use(p, 76, ranged->id, 0) && Remaining(p,76)==4);
    assert(ChmUnits::AttackBonus(*ranged, barb, true) == 100 && ChmUnits::IncomingDamage(ranged, 40) == 60);
    assert(ranged->isHasPromotion(type("PROMOTION_LOGISTICS")) && ranged->isHasPromotion(type("PROMOTION_CHM_GLASS_CANNON")) &&
           ChmUnits::ExtraMoves(*ranged) == 0);
    pick(p, 74, 1);
    ranged->xp = 55;
    ranged->level = 4;
    ranged->setHasPromotion(3, true);
    const int trail=type("PROMOTION_CHM_TRAILBLAZER");
    ranged->setHasPromotion(trail,true);
    const int fullMoves=ranged->maxMoves();
    ranged->finishMoves();
    ranged->setMadeAttack(true);
    ranged->setMadeAttack(true);
    assert(ranged->isOutOfAttacks());
    ChmUnits::CombatDeath(*ranged);
    assert(GC.game.engine.units().fallen.empty());
    {
        ChmUnits::CombatScope combat(nullptr);
        ChmUnits::CombatDeath(*ranged);
        ChmUnits::CombatDeath(*ranged);
        assert(GC.game.engine.units().fallen.size() == 1);
        ranged->kill(false);
    }
    auto revived = p.getUnit(p.nextID - 1);
    assert(GC.game.engine.units().fallen.empty() && Remaining(p, 74) == 5);
    assert(revived->dmg == 25 && revived->xp == 55 && revived->level == 4 && revived->isHasPromotion(3));
    assert(revived->isHasPromotion(trail) && revived->moves == fullMoves && revived->moves == revived->maxMoves());
    assert(revived->isHasPromotion(type("PROMOTION_LOGISTICS")) && !revived->isOutOfAttacks());
    revived->setMadeAttack(true);
    assert(!revived->isOutOfAttacks());
    revived->setMadeAttack(true);
    assert(revived->isOutOfAttacks());
}
static void transitAndCopy() {
    reset();
    CvPlayer &p = players[0];
    CvPlayer &q = players[1];
    int infantry = stockArmy(p);
    auto &cap = found(p, 1, 5);
    auto &second = found(p, 2, 12, false);
    CvUnit *soldier = p.initUnit(infantry, 19, 0, 0, 0, true);
    pick(p, 63, 0);
    assert(ChmUnits::ExtraMoves(*soldier) == 1 && p.units.size() == 3);
    pick(p, 68, 1);
    int iron = type("RESOURCE_IRON");
    soldier->info.cost[iron] = 1;
    assert(!Use(p, 68, soldier->id, 0));
    p.resources[iron] = 1;
    cap.trainingXP=15;
    soldier->xp = 80;
    assert(Use(p, 68, soldier->id, 0));
    assert(p.units.at(4).xp == 15 && !p.units.at(4).moves && !Use(p, 68, soldier->id, 0));
    pick(p, 75, 1);
    soldier->setXY(cap.x, 0);
    auto enemy = q.initUnit(infantry, 11, 0, 0, 0, true);
    assert(!Use(p, 75, soldier->id, 2));
    enemy->setXY(20, 0);
    const int moves=soldier->moves;
    assert(Use(p, 75, soldier->id, 2) && soldier->loc == second.plot() && soldier->moves==moves);
    ChmUnits::OnTurn(p);
    assert(Remaining(p, 75) == 2);
    size_t before = p.units.size();
    pick(p,84,1);
    assert(!Use(p,84,1,0) && p.units.size()==before+3);
    int generals = 0, marked = 0;
    for (auto &v : p.units) {
        generals += v.second.type == type("UNIT_MONGOLIAN_KHAN");
        marked += v.second.isHasPromotion(type("PROMOTION_CHM_ARMY"));
    }
    assert(generals == 1 && marked == 2 && Remaining(p, 84) == 0);
}
static void nuclear() {
    reset();
    CvPlayer &p = players[0];
    int u = type("RESOURCE_URANIUM"), fission = type("TECH_NUCLEAR_FISSION"), mine = type("IMPROVEMENT_MINE");
    int bomb = type("UNIT_ATOMIC_BOMB"), wonder = type("PROJECT_MANHATTAN_PROJECT"),
        cls = type("UNITCLASS_ATOMIC_BOMB");
    int industrial = type("ERA_INDUSTRIAL"), modern = type("ERA_MODERN"), atomic = type("ERA_POSTMODERN");
    GC.resInfo[u].tech = fission;
    GC.impInfo[mine].trade = true;
    GC.unitInfo[bomb].cls = cls;
    found(p, 1, 5);
    for (int i = 5; i <= 7; ++i) {
        auto &tile = GC.map.plots[i];
        tile.owner = 0;
        tile.resource = u;
        tile.quantity = 2;
        tile.improvement = mine;
    }
    GC.map.plots[7].pillaged = true;
    pick(p, 87, 2, 7);
    assert(teams[0].revealed.count(u) && p.resources[u] == 4 && GC.map.plots[5].linked && !GC.map.plots[7].linked);
    assert(ChmNuclear::ConnectsUranium(0, u) && !ChmNuclear::ConnectsUranium(1, u));
    assert(ChmNuclear::EarlyManhattan(p, wonder));
    GC.game.leagues.ban = true;
    assert(!ChmNuclear::EarlyManhattan(p, wonder));
    assert(ChmNuclear::EarlyBomb(p, bomb) && ChmNuclear::SlotAvailable(p, bomb, false));
    p.making[cls] = 1;
    assert(!ChmNuclear::SlotAvailable(p, bomb, false) && ChmNuclear::SlotAvailable(p, bomb, true));
    p.making[cls] = 0;
    ChmNuclear::OnUnitBuilt(p, bomb);
    reload();
    assert(!ChmNuclear::SlotAvailable(p, bomb, false));
    teams[0].techs.known.insert(fission);
    assert(ChmNuclear::SlotAvailable(p, bomb, false));
    teams[0].era = industrial;
    assert(ChmNuclear::ProductionPrice(p, bomb, 101) == 91);
    teams[0].era = modern;
    assert(ChmNuclear::ProductionPrice(p, bomb, 400) == 340);
    teams[0].era = atomic;
    assert(ChmNuclear::ProductionPrice(p, bomb, 100) == 80 && ChmNuclear::ProductionPrice(p, 5, 400) == 400);
}

#if __has_include("StagedUnitHooks.inc")
#include "UnitHookProbe.h"
#endif

static void giftedUnitPromotions() {
    reset();
    CvPlayer& p=players[0];CvPlayer& q=players[1];
    const int infantry=stockArmy(p),archer=type("UNITCLASS_ARCHER");
    q.civ=p.civ;
    for(int i=20;i<30;++i) GC.map.plots[i].owner=q.id;
    found(p,1,4);found(q,1,26);
    auto gift=[](CvUnit& old,CvPlayer& recipient) {
        CvUnit* unit=recipient.initUnit(old.type,old.getX(),0,0,0,true);
        unit->convert(&old,false);
        ChmUnits::OnUpgrade(old,*unit);
        old.kill(false);
        return unit;
    };
    // The same numerical unit ID on the other team is unrelated.
    CvUnit* original=p.initUnit(archer,7,0,0,0,true);
    CvUnit* other=q.initUnit(archer,21,0,0,0,true);
    assert(original->id==other->id);
    pick(p,54,1);ChmEconomy::Trained(original);
    pick(p,28,1);assert(Use(p,28,original->id,0));
    ChmUnits::AfterAttack(p.id,original->id,true,false);
    ChmUnits::AfterAttack(p.id,original->id,true,false);
    CvUnit* gifted=gift(*original,q);
    reload();ChmUnits::RestorePromotions();
    assert(!ChmUnits::GlassAttack(*other,true) && !ChmUnits::GlassIncoming(*other));
    assert(ChmUnits::GlassAttack(*gifted,true)==100 && !ChmUnits::GlassAttack(*gifted,false));
    assert(ChmUnits::GlassIncoming(*gifted)==50 && ChmUnits::IncomingDamage(gifted,40)==60);
    assert(ChmUnits::ThirdAttack(*gifted,other)==25 && ChmUnits::AttackBonus(*gifted,other,true)==125);
    pick(q,28,1);assert(!Use(q,28,gifted->id,0));
    ChmUnits::AfterAttack(q.id,gifted->id,true,false);
    assert(!ChmUnits::ThirdAttack(*gifted,other));
    CvUnit* returned=gift(*gifted,p);
    assert(ChmUnits::AttackBonus(*returned,other,true)==100);

    // A gift cannot refresh the once-per-turn healing or spend the recipient's own card.
    pick(p,40,1);assert(Use(p,40,p.nextID-1,0));
    CvUnit* sword=p.getUnit(p.nextID-1);sword->dmg=60;
    ChmUnits::AfterAttack(p.id,sword->id,true,true);
    sword=gift(*sword,q);
    pick(q,40,1);assert(Use(q,40,q.nextID-1,0));
    CvUnit* ownSword=q.getUnit(q.nextID-1);ownSword->dmg=60;
    ChmUnits::AfterAttack(q.id,sword->id,true,true);
    ChmUnits::AfterAttack(q.id,ownSword->id,true,true);
    assert(sword->dmg==50 && ownSword->dmg==50);
    ++GC.game.turn;
    ChmUnits::AfterAttack(q.id,sword->id,true,true);
    assert(sword->dmg==40);

    // P19's unspent picks travel with the killer. The original pair still shares three kills.
    pick(p,79,1);pick(q,79,1);
    CvUnit* hunter=p.getUnit(p.nextID-1);CvUnit* partner=p.getUnit(p.nextID-2);
    assert(hunter->isHasPromotion(type("PROMOTION_CHM_HUNTER")) && partner->isHasPromotion(type("PROMOTION_CHM_HUNTER")));
    CvUnit* barb=players[2].initUnit(infantry,16,0,0,0,true);barb->barbarian=true;
    ChmEconomy::OnKill(*hunter,*barb);
    hunter=gift(*hunter,q);
    reload();ChmUnits::RestorePromotions();
    assert(ChmEconomy::FreePromotion(*hunter,true) && !ChmEconomy::FreePromotion(*hunter,false));
    ChmEconomy::OnKill(*hunter,*barb);ChmEconomy::OnKill(*partner,*barb);ChmEconomy::OnKill(*hunter,*barb);
    assert(Remaining(p,79)==0 && Remaining(q,79)==3);
    assert(ChmEconomy::FreePromotion(*partner,true) && ChmEconomy::FreePromotion(*hunter,true));
    assert(!ChmEconomy::FreePromotion(*hunter,false));

    // P152 can put two hunters and a swordsman's heal on one unit. Earned
    // picks survive the merge, but the pair still shares its remaining quota.
    reset();stockArmy(p);
    hunter=p.initUnit(infantry,7,0,0,0,true);
    partner=p.initUnit(infantry,8,0,0,0,true);
    hunter->setHasPromotion(type("PROMOTION_CHM_HUNTER"),true);
    partner->setHasPromotion(type("PROMOTION_CHM_HUNTER"),true);
    partner->setHasPromotion(type("PROMOTION_CHM_DRAW_SWORD"),true);
    Owned& pair=legacyReward(79,1);
    ChmUnits::TrackUnit(pair,*hunter,1);
    ChmUnits::TrackUnit(pair,*partner,1);
    ChmUnits::TrackUnit(legacyReward(40,0),*partner,GC.game.turn);
    hunter->setHasPromotion(type("PROMOTION_CHM_DRAW_SWORD"),true);
    ChmUnits::TransferPromotionProgress(0,partner->id,*hunter);
    assert(GC.game.effects.Find(0,79)->usedTargets.size()==3);
    hunter=gift(*hunter,q);
    reload();ChmUnits::RestorePromotions();
    assert(ChmEconomy::FreePromotion(*hunter,true) && ChmEconomy::FreePromotion(*hunter,true));
    assert(!ChmEconomy::FreePromotion(*hunter,false) && Remaining(p,79)==1);
    hunter->dmg=40;
    ChmUnits::AfterAttack(q.id,hunter->id,true,true);
    assert(hunter->dmg==40);
    ++GC.game.turn;
    ChmUnits::AfterAttack(q.id,hunter->id,true,true);
    assert(hunter->dmg==30);

    // Old saves recorded source-owner IDs. Restoring twice must not recreate spent choices.
    reset();stockArmy(p);
    CvUnit* veteran=p.initUnit(infantry,7,0,0,0,true);
    legacyReward(28,0).usedTargets.push_back(veteran->id);
    legacyReward(108,0).usedTargets.push_back(veteran->id);
    legacyReward(503,0).usedTargets.push_back(veteran->id);
    Owned& hunters=legacyReward(79,1);hunters.usedTargets.push_back(veteran->id);hunters.cityCredits[veteran->id]=2;
    reload();ChmUnits::RestorePromotions();
    assert(veteran->isHasPromotion(type("PROMOTION_CHM_THIRD_HIT")) && veteran->isHasPromotion(type("PROMOTION_CHM_COAST_GUARD")));
    assert(veteran->isHasPromotion(type("PROMOTION_CHM_FRONT_DESK")) && ChmEconomy::FreePromotion(*veteran,true));
    veteran->setHasPromotion(type("PROMOTION_CHM_FRONT_DESK"),false);
    reload();ChmUnits::RestorePromotions();
    assert(!veteran->isHasPromotion(type("PROMOTION_CHM_FRONT_DESK")));
    assert(ChmEconomy::FreePromotion(*veteran,true) && !ChmEconomy::FreePromotion(*veteran,false));
}

static void unitUpgradeAndAttackCases() {
    giftedUnitPromotions();
    reset();
    CvPlayer &p = players[0];
    int infantry = stockArmy(p), archer = type("UNITCLASS_ARCHER");
    found(p, 1, 6);
    CvUnit *scout = p.initUnit(infantry, 3, 0, 0, 0, true);
    CvUnit *foe = players[1].initUnit(archer, 16, 0, 0, 0, true);
    pick(p, 28, 1);
    assert(Use(p, 28, scout->id, 0));
    ChmUnits::AfterAttack(p.id, scout->id, true, true);
    ChmUnits::AfterAttack(p.id, scout->id, true, true);
    CvUnit *upgraded = p.initUnit(infantry, 4, 0, 0, 0, true);
    upgraded->convert(scout,true); // The SDK copies persistent promotions before moving the counter.
    ChmUnits::OnUpgrade(*scout, *upgraded);
    reload();
    assert(!ChmUnits::AttackBonus(*scout, foe, false));
    assert(ChmUnits::AttackBonus(*upgraded, foe, false) == 25);
    ChmUnits::AfterAttack(p.id, upgraded->id, false, true); // city target
    {
        ChmUnits::SupportScope support(true);
        ChmUnits::AfterAttack(p.id, upgraded->id, true, false);
    }
    assert(ChmUnits::AttackBonus(*upgraded, foe, false) == 25);
    ChmUnits::AfterAttack(p.id, upgraded->id, true, true);
    assert(!ChmUnits::AttackBonus(*upgraded, foe, false));

    // EXTRA_SIGHT_I is LostWithUpgrade in BNW. Same-type revival restores
    // the old unit's promotions. G10 instead retrains the unit from its XP.
    const int sight = type("PROMOTION_EXTRA_SIGHT_I");
    pick(p, 74, 1);
    upgraded->xp = 47;
    upgraded->setHasPromotion(sight, true);
    {
        ChmUnits::CombatScope combat(upgraded);
        ChmUnits::CombatDeath(*upgraded);
    }
    assert(GC.game.engine.units().fallen.empty() && Remaining(p,74)==6);
    {
        ChmUnits::CombatScope combat(nullptr);
        ChmUnits::CombatDeath(*upgraded);
        upgraded->kill(false);
    }
    CvUnit *restored = p.getUnit(p.nextID - 1);
    assert(restored->type == infantry && restored->xp == 47 && restored->isHasPromotion(sight));
    reload();
    ChmUnits::OnTurn(p);
    assert(p.getUnit(p.nextID - 1) == restored && Remaining(p, 74) == 5);

    pick(p, 40, 1);
    CvUnit *bow = p.getUnit(p.nextID - 1);
    bow->xp = 35;
    bow->setHasPromotion(sight, true);
    bow->m_iAttacksMade = 1;
    assert(Use(p, 40, bow->id, 0));
    CvUnit *trained = p.getUnit(p.nextID - 1);
    assert(trained->type == infantry && trained->xp == 35 && !trained->isHasPromotion(sight));
    assert(trained->m_iAttacksMade == 1);

#if __has_include("StagedUnitHooks.inc")
    testSdkUnitHooks(p, *foe, archer);
#endif
}
