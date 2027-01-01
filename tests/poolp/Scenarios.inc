// Called from the actual SDK combat suite. PoolCombatRules.inc contains the
// unmodified production functions for each of these player actions.
static ChmEffects::Owned& givePool(CvPlayer& player,int card) {
    ChmEffects::Owned item={};
    item.player=player.GetID();item.card=card;item.target=item.lastTurn=-1;
    GC.game.effects.Add(item);
    return *GC.game.effects.Find(item.player,card);
}
static void palaceDrafts() {
    struct Rules : chm::Rules {
        bool offerBuilt=false;
        int randomBelow(int player,int) {return player<0 ? 88 : 0;} // All Prismatic.
        bool eligible(int,int card) const {return (card==ChmPoolP::Built)==offerBuilt;}
    } rules;
    assert(rules.roundMask(67)==252 && rules.roundMask(ChmPoolP::Built)==252);
    for(bool bonus : {false,true}) {
        reset();
        CvCity& capital=found(players[0],1,5);
        capital.buildings.real[type("BUILDINGCLASS_PALACE")]=1;
        CvCity& other=found(players[0],2,8,false);
        chm::Draft& draft=GC.game.engine.draft();
        for(int round=1;round<=8;++round) {
            const int turn=draft.turnOf(round);
            rules.offerBuilt=round==3 && !bonus;
            draft.openTurn(turn,{0},rules);
            const chm::Seat* seat=draft.seat(0);
            assert(seat && draft.pick(0,round,1,seat->revision,round==4));
            if(round<3) continue;
            if(round==3) {
                if(bonus) {
                    rules.offerBuilt=true;
                    assert(draft.bonus(0,2,round,turn,rules)==ChmPoolP::Built);
                }
                assert(draft.owns(0,ChmPoolP::Built));
                givePool(players[0],ChmPoolP::Built);
            }
            if(round==4) {
                assert(draft.bonus(0,0,round,turn,rules));
                std::vector<int> save;
                draft.encode(save);draft.reset();
                assert(draft.decode(save));
                reload();
            }
            const int picks=round-2-int(bonus);
            assert(ChmEffects::PalaceYield(capital,YIELD_FOOD)==2*picks);
            assert(ChmEffects::PalaceYield(capital,YIELD_PRODUCTION)==2*picks);
            assert(ChmEffects::PalaceYield(capital,YIELD_SCIENCE)==picks);
            assert(ChmEffects::PalaceYield(capital,YIELD_CULTURE)==picks);
            assert(!ChmEffects::PalaceYield(other,YIELD_FOOD) && !ChmPoolP::cityYield(capital,YIELD_FOOD));
        }
    }
    std::cout<<"Passed: Built Different counts regular picks from acquisition, including automatic picks across reload.\n";
}
static void battleHonours() {
    reset();
    CvPlayer& p=players[0];
    CvCity& capital=found(p,1,5);
    capital.buildings.real[type("BUILDINGCLASS_PALACE")]=1;
    givePool(p,ChmPoolP::Honours);
    auto soldier=[&](CvPlayer& player,int unitType) -> CvUnit& {
        CvUnit& u=*player.initUnit(unitType,6,0,0,0,true);
        u.combat=true;
        return u;
    };
    CvUnit& swordsman=soldier(p,10);
    CvUnit& other=soldier(p,10);
    CvUnit& legion=soldier(p,11);
    CvUnit& longsword=soldier(p,12);
    swordsman.info.cls=other.info.cls=legion.info.cls=44;
    CvUnit& target=soldier(players[1],20);
    auto tally=[&](int expected) {
        ChmCombat::Rows rows;
        assert(ChmEffects::PalaceYield(capital,YIELD_CULTURE)==expected);
        assert(ChmPoolP::combatBonus(legion,legion.plot(),false,&rows)==expected);
        assert(ChmPoolP::combatBonus(other,other.plot(),true)==expected);
        assert(ChmPoolP::combatBonus(target,target.plot(),true)==0);
        if(expected) assert(rows.size()==1 && rows[0].card==ChmPoolP::Honours && rows[0].value==expected);
        else assert(rows.empty());
    };
    target.owner=MAX_MAJOR_CIVS;
    ChmPoolP::killed(&swordsman,&target);
    target.owner=1;target.combat=false;
    ChmPoolP::killed(&swordsman,&target);
    target.combat=true;swordsman.domain=DOMAIN_SEA;
    ChmPoolP::killed(&swordsman,&target);
    swordsman.domain=DOMAIN_LAND;
    tally(0);
    ChmPoolP::killed(&swordsman,&target);
    ChmPoolP::killed(&other,&target);
    tally(5);
    ChmPoolP::killed(&legion,&target); // Same class, different type.
    ChmPoolP::upgrade(swordsman,longsword);
    tally(10);
    ChmPoolP::killed(&longsword,&target);
    reload();
    ChmPoolP::killed(&legion,&target);
    tally(15);
    assert(ChmPoolP::honouredType(0,0)==10 && ChmPoolP::honouredType(0,1)==11);
    assert(ChmPoolP::honouredType(0,2)==12 && ChmPoolP::honouredType(0,3)==NO_UNIT);
    ChmPoolP::killed(&soldier(p,13),&target);
    CvUnit& fifth=soldier(p,14);
    ChmPoolP::killed(&fifth,&target);
    tally(20);
    const int food=capital.food;
    ChmPoolP::promote(other);
    ChmPoolP::promote(fifth);
    assert(capital.food==food+2*ChmEffects::SpeedAmount(15));
    // Pre-change saves recorded unit classes and allowed five stacks.
    auto* card=ChmPoolP::held(0,ChmPoolP::Honours);
    assert(card->usedTargets.size()==4);
    card->aux=0;card->usedTargets={44};p.civ.unitTypes[44]=10;
    assert(ChmPoolP::honouredType(0,0)==10 && card->usedTargets.front()==44);
    ChmPoolP::killed(&other,&target);
    tally(5);
    card->aux=0;card->usedTargets={44,45,46,47,48};
    tally(20);
    std::cout<<"Passed: Battle Honours exact types, upgrade, repeats, promotion food and legacy cap.\n";
}
static void mintCondition() {
    reset();
    CvCity& city=found(players[0],1,5);
    city.process=type("PROCESS_WEALTH");
    city.m_aiProductionToYieldModifier[YIELD_GOLD]=25;
    city.rate=4000;
    assert(!ChmPoolP::wealthScience100(city));
    givePool(players[0],ChmPoolP::Wealth);
    // Keep stock process percentages intact. Only the extra Science uses hundredths.
    assert(city.getProductionToYieldModifier(YIELD_GOLD)==25);
    assert(city.getProductionToYieldModifier(YIELD_SCIENCE)==0);
    assert(ChmPoolP::wealthScience100(city)==500);
    city.rate=900;
    assert(ChmPoolP::wealthScience100(city)==112); // 2.25 Gold, truncated to 1.12 Science.
    city.rate=1000;
    assert(ChmPoolP::wealthScience100(city)==125);
    city.m_aiProductionToYieldModifier[YIELD_GOLD]=20;
    assert(ChmPoolP::wealthScience100(city)==100);
    city.process=type("PROCESS_RESEARCH");
    assert(!ChmPoolP::wealthScience100(city));
    std::cout<<"Passed: P82 keeps Wealth Gold and grants half as Science in hundredths.\n";
}
static void blueprintLibrary() {
    reset();
    CvPlayer& p=players[0];
    CvCity& a=found(p,1,5);
    CvCity& b=found(p,2,8,false);
    const int soldier=stockArmy(p),bow=type("UNITCLASS_ARCHER");
    CvUnit& first=*p.initUnit(soldier,5,0,0,0,true);
    ChmPoolP::trained(a,first);
    assert(!ChmPoolP::unitProduction(a,soldier));
    auto& old=givePool(p,ChmPoolP::Blueprint);
    old.cityCredits[bow]=1; // Pre-change army-wide credits have no local producer.
    first.setXY(8,0);
    assert(ChmPoolP::unitProduction(a,soldier)==25 && !ChmPoolP::unitProduction(b,soldier));
    assert(!ChmPoolP::unitProduction(a,bow) && !ChmPoolP::unitProduction(b,bow));
    CvUnit& second=*p.initUnit(soldier,8,0,0,0,true);
    ChmPoolP::trained(b,second);
    ChmPoolP::trained(b,second);
    assert(ChmPoolP::unitProduction(b,soldier)==25);
    ChmPoolP::razed(a);
    assert(!ChmPoolP::unitProduction(a,soldier) && ChmPoolP::unitProduction(b,soldier)==25);
    std::cout<<"Passed: P114 tracks exact types by training city before and after selection and clears razed sites.\n";
}
static void poolEconomyAndArmy() {
    blueprintLibrary();
    mintCondition();
    battleHonours();
    palaceDrafts();
    reset();
    // BNW deletes the United Nations building while leaving a gap at ID 89.
    GC.missingBuilding = 89;
    const int fictionalNationalWonder = 90;
    GC.buildings[fictionalNationalWonder].limit = 2;
    assert(!ChmPoolP::national(89) && !ChmPoolP::worldWonder(89) && !ChmPoolP::ordinary(89));
    assert(ChmPoolP::national(fictionalNationalWonder));
    CvPlayer& p=players[0];
    CvCity& capital=found(p,1,5);
    CvCity& nearOld=found(p,2,8,false);
    CvCity& nearNew=found(p,3,2,false);
    CvCity& distant=found(p,4,18,false);
    capital.buildings.real[type("BUILDINGCLASS_PALACE")]=1;
    givePool(p,ChmPoolP::Breadwinner);
    CvPlot ring;ring.owner=0;ring.index=6;ring.working=&capital;
    assert(!ring.worked && !ChmPoolP::plotYield(ring,0,NO_IMPROVEMENT,YIELD_FOOD)); // Yields nothing on its own, like flat Desert.
    ring.nature[YIELD_PRODUCTION]=1;
    assert(ChmPoolP::plotYield(ring,0,NO_IMPROVEMENT,YIELD_FOOD)==1 && !ChmPoolP::plotYield(ring,0,NO_IMPROVEMENT,YIELD_PRODUCTION));
    assert(ChmEffects::PalaceYield(capital,YIELD_FOOD)==2 && !ChmPoolP::cityYield(nearOld,YIELD_FOOD));
    ring.working=&nearOld;assert(!ChmPoolP::plotYield(ring,0,NO_IMPROVEMENT,YIELD_FOOD));
    ring.working=&capital;ring.index=7;assert(!ChmPoolP::plotYield(ring,0,NO_IMPROVEMENT,YIELD_FOOD));
    capital.capital=false;nearOld.capital=true;ring.working=&nearOld;
    assert(ChmPoolP::plotYield(ring,0,NO_IMPROVEMENT,YIELD_FOOD)==1);
    capital.capital=true;nearOld.capital=false;
    givePool(p,ChmPoolP::Campus);
    auto campus=[&](int food,int production) {
        assert(ChmPoolP::plotYield(ring,0,NO_IMPROVEMENT,YIELD_FOOD)==food);
        assert(ChmPoolP::plotYield(ring,0,NO_IMPROVEMENT,YIELD_PRODUCTION)==production);
    };
    ring.working=&capital;
    campus(0,0);
    ring.working=&nearNew;
    ring.nature[YIELD_PRODUCTION]=0;
    campus(0,0); // No natural yield.
    ring.nature[YIELD_FAITH]=2;
    campus(1,0); // A productive tile with equal Food and Production.
    ring.nature[YIELD_FAITH]=0;
    ring.nature[YIELD_FOOD]=2;
    campus(1,0);
    ring.nature[YIELD_FOOD]=ring.nature[YIELD_PRODUCTION]=1;
    campus(1,0); // Plains.
    ring.feature=type("FEATURE_FOREST");
    ring.clearedNature[YIELD_PRODUCTION]=2;
    const int chop=type("BUILD_REMOVE_FOREST");
    GC.buildInfo[chop].removedFeature=ring.feature;
    assert(ring.projectedTerrainBonus(chop,YIELD_FOOD)==0);
    assert(ring.projectedTerrainBonus(chop,YIELD_PRODUCTION)==1);
    ring.feature=NO_FEATURE;
    ring.nature[YIELD_FOOD]=0;
    ring.nature[YIELD_PRODUCTION]=2;
    campus(0,1); // Cleared Hill.
    ring.resource=type("RESOURCE_IRON");
    ring.resourceHiddenForTeam=p.getTeam();
    campus(0,1);
    ring.resourceHiddenForTeam=NO_TEAM;
    campus(0,0);
    ring.resource=NO_RESOURCE;
    assert(!ChmPoolP::plotYield(ring,0,NO_IMPROVEMENT,YIELD_SCIENCE));
    assert(!ChmPoolP::plotYield(ring,0,NO_IMPROVEMENT,YIELD_CULTURE));
    const int farm=type("IMPROVEMENT_FARM");
    assert(!ChmPoolP::plotYield(ring,0,farm,YIELD_PRODUCTION));
    ring.improvement=farm;
    campus(0,0); // A pillaged improvement still occupies the tile.
    ring.improvement=NO_IMPROVEMENT;
    ring.city=&nearNew;
    campus(0,0);
    ring.city=nullptr;
    ring.water=true;
    campus(0,0);
    std::cout<<"Passed: Country Campus boosts the higher natural yield, favors Food on ties and previews clearing.\n";
    int warrior=stockArmy(p),building=GC.getInfoTypeForString("BUILDING_GRANARY");
    givePool(p,ChmPoolP::Migration);givePool(p,ChmPoolP::Citizen);
    capital.population=24;capital.unit=warrior;capital.production=0;
    ChmPoolP::growth(capital);
    assert(nearOld.food==5 && nearNew.food==5 && distant.food==5);
    nearOld.population=nearNew.population=3;nearNew.founded=7;distant.population=9;
    givePool(p,ChmPoolP::Seat);
    // Exercise both BNW payment paths. A free opener consumes its policy without spending Culture.
    p.culture=2*p.getNextPolicyCost();
    p.ChangeNumFreePolicies(1);
    p.redeemOpener();
    assert(!p.GetNumFreePolicies() && nearNew.population==3 && nearOld.population==3);
    assert(ChmPoolP::held(0,ChmPoolP::Seat)->cityCredits.empty());
    p.redeemOpener();
    assert(nearNew.population==4 && nearOld.population==3 && p.culture==p.getNextPolicyCost());
    assert(ChmPoolP::held(0,ChmPoolP::Seat)->cityCredits.at(nearNew.x)==1);
    p.redeemPolicy(false);
    assert(nearNew.population==4 && nearOld.population==4 && !p.culture);
    assert(ChmPoolP::held(0,ChmPoolP::Seat)->cityCredits.at(nearOld.x)==1);

    givePool(p,ChmPoolP::Memorial).aux=62;
    givePool(p,ChmPoolP::Waste).cityCredits[capital.x]=40;
    givePool(p,ChmPoolP::Builders).cityCredits[capital.x]=15;
    capital.production=6500;capital.needed=100;
    ChmPoolP::credits(capital);
    assert(capital.getProduction()==100 && ChmPoolP::held(0,ChmPoolP::Memorial)->aux==27);
    capital.production=0;capital.unit=NO_UNIT;capital.building=building;
    ChmPoolP::credits(capital);ChmPoolP::credits(capital);
    assert(capital.getProduction()==55 && ChmPoolP::held(0,ChmPoolP::Memorial)->aux==27);
    capital.production=0;capital.building=NO_BUILDING;capital.unit=warrior;
    ChmPoolP::credits(capital);assert(capital.getProduction()==27);

    auto& visited=givePool(p,ChmPoolP::Reverse);
    assert(ChmPoolP::claimCity(visited,nearOld) && !ChmPoolP::claimCity(visited,nearOld));
    ++nearOld.founded;assert(ChmPoolP::claimCity(visited,nearOld));
    givePool(p,ChmPoolP::Imports);GC.resInfo[3].tech=17;
    assert(!ChmPoolP::imports(p,3));teams[0].techs.known.insert(17);
    assert(ChmPoolP::imports(p,3)==3);
    p.resources[3]=p.exports[3]=1;
    assert(!ChmPoolP::imports(p,3));
    CvPlot mine;mine.owner=0;mine.resource=3;GC.impInfo[5].trade=true;
    assert(ChmPoolP::plotYield(mine,0,5,YIELD_PRODUCTION)==2 && ChmPoolP::plotYield(mine,0,5,YIELD_GOLD)==2 && !ChmPoolP::plotYield(mine,0,NO_IMPROVEMENT,YIELD_GOLD));
    givePool(p,ChmPoolP::HomeRule);
    assert(ChmPoolP::researchCost(0,10000,5,5)==10500);
    assert(ChmPoolP::researchCost(0,10000,5,20)==11000);
    assert(ChmPoolP::researchCost(1,10000,5,20)==12000);
    // Infinite City Sprawl halves each additional city's increase; with Home Rule, one sixth.
    givePool(players[1],ChmPoolP::Sprawl);
    assert(ChmPoolP::researchCost(1,10000,5,5)==10500 && ChmPoolP::researchCost(1,10000,5,20)==11250);
    auto& sprawl=givePool(p,ChmPoolP::Sprawl);
    CvUnit pioneer;
    const int settler=GC.getInfoTypeForString("UNIT_SETTLER");
    GC.getUnitInfo(settler)->found=true;
    ChmPoolP::firstExpansion(0,1);
    ChmPoolP::cityUnit(capital,pioneer);
    assert(!sprawl.aux && !ChmPoolP::settlerCost(p,settler,71));
    pioneer.info.found=true;
    ChmPoolP::cityUnit(capital,pioneer);
    ChmPoolP::firstExpansion(0,2);
    assert(sprawl.aux==1 && !ChmPoolP::settlerCost(p,settler,71));
    ChmPoolP::cityUnit(capital,pioneer);
    assert(ChmPoolP::settlerCost(p,settler,71)==36);
    sprawl.aux=0;
    ChmPoolP::firstExpansion(0,2); // first expansion with a free Settler
    assert(sprawl.aux==1 && !ChmPoolP::settlerCost(p,settler,71));
    sprawl.aux=2; // already founded two expansions before selecting P141
    assert(ChmPoolP::settlerCost(p,settler,71)==36);
    ChmPoolP::cityUnit(capital,pioneer);
    assert(ChmPoolP::settlerCost(p,settler,71)==72);
    assert(ChmPoolP::researchCost(0,10000,5,20)==10750);

    givePool(p,ChmPoolP::Freight);givePool(p,ChmPoolP::Mileage).cityCredits[3]=1;
    TradeConnection route={0,0,0,15,0};route.m_eConnectionType=TRADE_CONNECTION_INTERNATIONAL;
    route.m_iID=3;assert(ChmPoolP::trade(route,true,YIELD_GOLD,200)==200);
    route.m_iID=4;assert(ChmPoolP::trade(route,true,YIELD_GOLD,200)==900);
    route.m_eConnectionType=TRADE_CONNECTION_FOOD;p.trade.shipment100=550;
    assert(ChmPoolP::trade(route,false,YIELD_PRODUCTION,0)==275 && !ChmPoolP::trade(route,true,YIELD_PRODUCTION,0));
    route.m_eDestOwner=1;assert(!ChmPoolP::trade(route,false,YIELD_PRODUCTION,0));

    givePool(p,ChmPoolP::Manual);givePool(p,ChmPoolP::Cover);
    CvUnit& left=*p.initUnit(warrior,14,0,0,0,true);
    CvUnit& middle=*p.initUnit(warrior,15,0,0,0,true);
    CvUnit& right=*p.initUnit(warrior,16,0,0,0,true);
    CvUnit& secondGuard=*p.initUnit(warrior,17,0,0,0,true);
    left.dmg=33;right.dmg=80;
    ChmPoolP::experience(middle,5);
    assert(left.xp==1 && right.xp==1 && secondGuard.xp==0);
    ChmPoolP::experience(middle,0);
    assert(left.xp==1 && right.xp==1);
    ChmPoolP::experience(middle,1);
    assert(left.xp==2 && right.xp==2 && middle.xp==0 && secondGuard.xp==0);
    // Each healthy unit covers every wounded neighbour, and cover from several neighbours adds up.
    ChmPoolP::endTurn(p);
    assert(right.dmg==60 && left.dmg==23 && middle.dmg==0 && secondGuard.dmg==0);
    givePool(p,ChmPoolP::Living);
    capital.plot()->terrain=GC.getInfoTypeForString("TERRAIN_GRASS");
    assert(ChmPoolP::centerYield(*capital.plot(),0,YIELD_PRODUCTION)==2);
    assert(ChmPoolP::centerYield(*capital.plot(),0,YIELD_FOOD)==1);
    capital.plot()->terrain=GC.getInfoTypeForString("TERRAIN_PLAINS");
    assert(ChmPoolP::centerYield(*capital.plot(),0,YIELD_FOOD)==2);
    assert(!ChmPoolP::centerYield(*capital.plot(),1,YIELD_FOOD));
    const int baseProduction=ChmPoolP::cityYield(distant,YIELD_PRODUCTION);
    givePool(p,ChmPoolP::BarracksTown);
    assert(ChmPoolP::cityYield(distant,YIELD_PRODUCTION)==baseProduction);
    distant.plot()->terrain=GC.getInfoTypeForString("TERRAIN_GRASS");
    CvPlot& center=*distant.plot();
    center.working=&distant;center.worked=true;center.updateYield();
    // Only the guard at 17 is adjacent to the center at 18.
    assert(center.getYield(YIELD_PRODUCTION)==3 && distant.workedYields[YIELD_PRODUCTION]==3);
    CvPlot* old=secondGuard.plot();secondGuard.setXY(18,0);
    ChmPoolP::refreshGarrisons(secondGuard,old,secondGuard.plot());
    assert(center.getYield(YIELD_PRODUCTION)==2 && distant.workedYields[YIELD_PRODUCTION]==2);
    CvUnit& scout=*p.initUnit(warrior,17,0,0,0,true);
    scout.info.combatType=type("UNITCOMBAT_RECON");
    old=middle.plot();middle.setXY(19,0);
    ChmPoolP::refreshGarrisons(middle,old,middle.plot());
    assert(center.getYield(YIELD_PRODUCTION)==3 && distant.workedYields[YIELD_PRODUCTION]==3);
    old=middle.plot();middle.setXY(20,0);
    ChmPoolP::refreshGarrisons(middle,old,middle.plot());
    assert(center.getYield(YIELD_PRODUCTION)==2 && distant.workedYields[YIELD_PRODUCTION]==2);

    // A swapped work keeps its first city; a destroyed city and a later
    // settlement on the same hex are different places.
    int museum=40,work=31;
    GC.buildings[museum].cls=11;GC.buildings[museum].workCount=2;
    capital.buildings.real[museum]=nearOld.buildings.real[museum]=1;
    ChmPoolP::placeWork(capital,work);ChmPoolP::placeWork(nearOld,work);
    nearOld.buildings.works[{11,0}]=work;
    assert(ChmPoolP::sinceMoved(nearOld)==1);
    capital.buildings.works[{11,0}]=work;nearOld.buildings.works.clear();
    assert(!ChmPoolP::sinceMoved(capital));
    int world=41,national=42,palace=43;
    GC.buildings[world].limit=1;GC.buildings[world].cls=12;
    GC.buildings[national].limit=2;GC.buildings[national].cls=13;
    GC.buildings[palace].limit=2;GC.buildings[palace].palace=true;
    capital.buildings.real[world]=capital.buildings.real[national]=capital.buildings.real[palace]=1;
    teams[0].era=1;ChmPoolP::builtWonder(capital,world);
    teams[0].era=3;ChmPoolP::builtWonder(capital,national);ChmPoolP::builtWonder(capital,palace);
    ChmPoolP::builtWonder(capital,world); // capturer sees the surviving historical record
    teams[0].era=8;
    assert(ChmPoolP::wonderYields(capital,false)==2 && ChmPoolP::wonderYields(capital,true)==11);
    ChmPoolP::razed(capital);
    assert(ChmPoolP::sinceMoved(capital)==1 && !ChmPoolP::wonderYields(capital,true));
    std::cout<<"Passed: grass/plains capital, first Great Work placement, World/National Wonder construction ages, six-era cap and razed-site identity.\n";
    std::cout<<"Passed: nearest growth, policy tie, three scoped production banks, one-time city identities, strategic imports, route origin/destination, XP sharing and one cover per ally.\n";
}
