// Included by the native effect fixture to reuse its real draft, SDK objects and SQL.
static void pickBeforeFounding() {
    const int firstCityID=8192; // First class ID returned by Firaxis' FFreeListTrashArray.
    const std::set<int> cityDesignations={26,27,34,43,77}; // P30 no longer designates a city.
    for(int card=1;card<=91;++card) {
        reset();
        CvPlayer& p=players[0];
        CvUnit* settler=p.initUnit(type("UNITCLASS_SETTLER"),5,0,0,0,true);
        p.initUnit(1000,6,0,0,0,true);
        const int stage=card==87 ? 2 : 0;
        const int round=card==87 ? 7 : 1;
        pick(p,card,stage,round);
        assert(p.getNumCities()==0 && !p.getCapitalCity());
        const int charges=Remaining(p,card);
        for(int field=0;field<3;++field) ChmSpecials::Detail(0,card,field);
        if(card==11) assert(p.GetTreasury()->GetGold()==Value(11,"Gold",0));
        if(cityDesignations.count(card)) {
            Preview preview;
            assert(charges>0 && !CanUse(p,card,firstCityID,0) && !PreviewUse(p,card,firstCityID,0,preview));
            assert(!Use(p,card,firstCityID,0) && Remaining(p,card)==charges);
        }
        if(card==34) assert(charges==1 && ChmSpecials::Detail(0,34,0)==-1 && ChmSpecials::Detail(0,34,2)==0);
        reload();
        assert(Remaining(p,card)==charges);
        CvCity& city=found(p,firstCityID,5);
        settler->kill(false); // Stock CvUnit::found() consumes the settler after CvPlayer::found().
        assert(p.getCapitalCity()==&city);
        if(cityDesignations.count(card)) assert(Remaining(p,card)==charges && CanUse(p,card,firstCityID,0));
        if(card==34) {
            const int ordinary=type("BUILDING_MONUMENT"), wonder=type("BUILDING_STONEHENGE");
            GC.buildings[wonder].limit=1;
            assert(Remaining(p,card)==1 && ChmCities::MayConstruct(city,wonder));
            assert(ChmCities::BuildingProductionModifier(city,ordinary)==0);
            assert(Use(p,card,firstCityID,0) && !Use(p,card,firstCityID,0));
            assert(ChmSpecials::Detail(0,card,0)==firstCityID && !ChmCities::MayConstruct(city,wonder));
            assert(ChmCities::BuildingProductionModifier(city,ordinary)==30);
            ChmCities::ApplyCredits(city); // City's initial queue is still empty.
            assert(!city.production && ChmSpecials::Detail(0,card,2)==0);
            reload();
            city.building=ordinary;
            ChmCities::ApplyCredits(city);
            assert(city.production==0 && ChmCities::CityYield(city,YIELD_PRODUCTION)==3 && !ChmSpecials::Detail(0,card,2));
        }
    }
    std::cout<<"Passed: "<<91<<" independent unlanded picks, save/reload and first city; "
                "G04 survives empty targets and grants its +30% and +3 production per turn after designation.\n";
}
static void firstCityByTransfer() {
    const int ids[]={62,70,85};
    const int bonus[]={1,2,2};
    for(int i=0;i<3;++i) {
        reset();
        CvPlayer& p=players[0];
        const int card=ids[i];
        pick(p,card,0);
        CvCity& discarded=initCity(p,8192,7,true,true);
        assert(discarded.population==1 && GC.game.effects.Find(0,card)->aux==0);
        p.capital=-1;
        p.cities.erase(8192);
        GC.map.plots[7].city=NULL;
        transferComplete(p,NULL); // ONE_CITY_CHALLENGE or immediate AI liberation.
        assert(!GC.game.effects.Find(0,card)->aux);
        reload();
        CvCity& capital=initCity(p,16384,9,true,true);
        assert(capital.population==1 && !GC.game.effects.Find(0,card)->aux);
        capital.population=6; // BNW's post-transfer population, after any conquest losses.
        transferComplete(p,&capital);
        assert(capital.population==6+bonus[i] && GC.game.effects.Find(0,card)->aux==1);
        assert(capital.food==(card==70?15:0));
        reload();
        CvCity& additional=initCity(p,24577,20,false,true);
        additional.population=4;
        transferComplete(p,&additional);
        OnTurnStart(p);
        assert(capital.population==6+bonus[i] && additional.population==4 && capital.food==(card==70?15:0));
        assert(GC.game.effects.firstFoundedPlots[0].empty()); // Acquiring a city is not founding one.
    }
    std::cout<<"Passed: retained first-city transfers settle P02/P10/P25 after base population restoration;"
               " relinquished transfers and later acquisitions do not consume or repeat awards.\n";
}
static void lostCitiesWhileAssigning() {
    reset();
    CvPlayer& p=players[0];
    pick(p,3,0);
    assert(ChmSpecials::Detail(0,3,2)==2000);
    CvCity& first=found(p,1,10);
    first.building=type("BUILDING_EXAMPLE");
    first.production=9700;
    ChmCities::ApplyCredits(first);
    assert(first.overflowProd==2000 && ChmSpecials::Detail(0,3,2)==0);
    first.capital=false;
    CvCity& second=found(p,2,14);
    first.production=0;second.building=first.building;
    ChmCities::ApplyCredits(first);ChmCities::ApplyCredits(second);
    assert(first.production==0 && second.production==0 && first.overflowProd==2000);
    ChmCities::GrantProduction(second,20);
    assert(second.production==2000);
    pick(p,77,1);
    assert(Use(p,77,1,0) && ChmSpecials::Detail(0,77,0)==1);
    p.cities.erase(1);
    assert(Remaining(p,77)==2 && ChmSpecials::Detail(0,77,0)==-1);
    reload();
    assert(Use(p,77,2,0) && Remaining(p,77)==1 && ChmSpecials::Detail(0,77,0)==2);
    found(p,3,22,false);
    assert(Use(p,77,3,0) && Remaining(p,77)==0 && ChmSpecials::Detail(0,77,1)==3);
    // P17's link is permanent, even after one of its cities is lost.
    GC.game.turn+=100;
    assert(!Use(p,77,2,0) && Remaining(p,77)==0 && ChmSpecials::Detail(0,77,3)<=0);
    p.cities.erase(3);
    assert(!Use(p,77,2,0) && Remaining(p,77)==0 && ChmSpecials::Detail(0,77,0)==2);
}
static void cityOpening() {
    reset();
    CvPlayer &p = players[0];
    pick(p, 2, 0);
    pick(p, 3, 0);
    pick(p, 61, 0);
    pick(p, 62, 0);
    assert(p.cities.empty() && p.units.empty());
    reload();
    CvCity &cap = found(p, 1, 10);
    assert(cap.food == 10 && cap.population == 2 && p.units.size() == 1);
    assert(cap.buildings.free[type("BUILDINGCLASS_LIBRARY")] == 0 &&
           cap.buildings.free[type("BUILDINGCLASS_GRANARY")] == 1);
    assert(ChmCities::SoloCapitalModifier(cap, YIELD_FOOD) == 25 &&
           ChmCities::SoloCapitalModifier(cap, YIELD_PRODUCTION) == 25);
    GC.game.turn=9;OnTurnStart(p);assert(cap.population==2);
    reload();GC.game.turn=10;OnTurnStart(p);OnTurnStart(p);assert(cap.population==3);
    reload();GC.game.turn=11;OnTurnStart(p);assert(cap.population==3);
    cap.building = type("BUILDING_EXAMPLE");
    ChmCities::ApplyCredits(cap);
    ChmCities::ApplyCredits(cap);
    assert(cap.production == 0 && cap.overflowProd==2000);
    assert(ChmCities::GrowthFoodKept(cap,21,2)==10);
    ChmCities::OnGrowth(cap);
    assert(ChmCities::GrowthFoodKept(cap,31,20)==20);
    ChmCities::OnGrowth(cap);
    assert(ChmCities::GrowthFoodKept(cap,40,3)==3);
    ChmCities::OnGrowth(cap);
    assert(cap.food == 10);
    CvCity &colony = found(p, 4, 17, false);
    assert(colony.buildings.free[type("BUILDINGCLASS_GRANARY")] == 1);
    assert(!ChmCities::SoloCapitalModifier(cap, YIELD_PRODUCTION));
    pick(p, 38, 1);
    assert(p.plotCost == 0 && ChmEconomy::PlotPrice(p.id,100,p.getCapitalCity())==80 && GC.map.plots[9].owner == 0 && GC.map.plots[11].owner == 0 &&
           GC.map.plots[18].owner == 0);
    GC.game.turn = 51;
    auto &third = found(p, 5, 25, false);
    assert(GC.map.plots[24].owner == 0 && !third.buildings.free[type("BUILDINGCLASS_MONUMENT")]);
    p.cities.erase(4);
    GC.map.plots[17].city = nullptr;
    GC.game.turn = 52;
    auto &refound = found(p, 6, 17, false);
    assert(!refound.buildings.free[type("BUILDINGCLASS_MONUMENT")] &&
           GC.game.effects.Find(0, 61)->usedTargets.size() == 2);
    assert(ChmEconomy::PlotPrice(p.id,100,&third)==80 && ChmEconomy::PlotPrice(p.id,100,&refound)==100);
    pick(p, 51, 1);
    assert(!Use(p,51,5,1) && third.population==1 && p.units.at(p.nextID-1).type==type("UNITCLASS_SETTLER"));
    auto &fourth = found(p, 7, 22, false);
    assert(fourth.buildings.free[type("BUILDINGCLASS_GRANARY")] == 0 && fourth.buildings.free[type("BUILDINGCLASS_MONUMENT")] == 1);
    const int aqueduct=type("BUILDINGCLASS_AQUEDUCT"),lab=type("BUILDINGCLASS_MEDICAL_LAB");
    cap.buildings.real[aqueduct]=1;
    third.population=5;
    pick(p, 85, 1);
    assert(cap.population==5 && third.population==7 && fourth.population==2);
    assert(cap.buildings.free[lab]==1 && third.buildings.free[aqueduct]==1 && !fourth.buildings.free[aqueduct]);
}
static void cartographer() {
    reset();
    CvPlayer& p=players[0];
    const int mark=type("PROMOTION_CHM_CARTOGRAPHER");
    CvUnit* scout=p.initUnit(1000,8,0,0,0,true);
    CvUnit* worker=p.initUnit(type("UNITCLASS_WORKER"),8,0,0,0,true);
    CvUnit* rival=players[1].initUnit(1000,8,0,0,0,true);
    pick(p,10,0);
    assert(Use(p,10,scout->id,0) && p.treasury.gold==10 && GC.popups.empty());
    auto discover=[](CvUnit* u,int x){
        GC.map.plots[x].revealed=false;
        GC.map.plots[x].setRevealed(u->getTeam(),true,false,NO_TEAM,u);
    };
    discover(worker,14);discover(rival,15);
    assert(p.treasury.gold==10 && !players[1].treasury.gold && GC.popups.empty());
    // The survey can be on either side of a formation merge.
    CvUnit* veteran=p.initUnit(1000,9,0,0,0,true);
    veteran->setHasPromotion(mark,true);
    ChmUnits::TransferPromotionProgress(p.id,scout->id,*veteran);
    CvUnit* third=p.initUnit(1000,10,0,0,0,true);
    ChmUnits::TransferPromotionProgress(p.id,third->id,*veteran);
    assert(veteran->isHasPromotion(mark) && GC.game.effects.Find(p.id,10)->target==veteran->id);
    scout=veteran;
    CvUnit* upgraded=p.initUnit(1000,8,0,0,0,true);
    upgraded->convert(scout,true);
    ChmUnits::OnUpgrade(*scout,*upgraded);
    assert(upgraded->isHasPromotion(mark));
    GC.game.activePlayer=1;
    discover(upgraded,16);
    assert(p.treasury.gold==12 && GC.popups.empty()); // remote peer credits the same amount silently
    GC.game.activePlayer=0;
    discover(upgraded,17);
    assert(p.treasury.gold==14 && GC.popups.size()==1 && GC.popups[0].first==17);
    rival->convert(upgraded,false);ChmUnits::OnUpgrade(*upgraded,*rival);
    discover(rival,18);
    assert(!rival->isHasPromotion(mark) && p.treasury.gold==14 && !players[1].treasury.gold);

    // A pre-marker save keeps its balance, without repeating the fee or revealing land twice.
    reset();
    worker=p.initUnit(type("UNITCLASS_WORKER"),8,0,0,0,true);
    pick(p,10,0);
    Owned* legacy=GC.game.effects.Find(0,10);
    legacy->charges=0;legacy->aux=7;
    reload();ChmUnits::RestorePromotions();
    GC.map.plots[9].revealed=false;
    assert(Use(p,10,worker->id,0) && !GC.map.plots[9].revealed && !p.treasury.gold);
    assert(worker->isHasPromotion(mark) && !Use(p,10,worker->id,0));
    discover(worker,9);
    assert(p.treasury.gold==2 && GC.game.effects.Find(0,10)->aux==5);
    GC.game.effects.Remove(0,10);
    ChmUnits::OwnerCardChanged(p,10);
    assert(!worker->isHasPromotion(mark));
}
static void tileAndWorkerOrders() {
    reset();
    CvPlayer &p = players[0];
    found(p, 1, 8);
    GC.game.turn = 25;
    pick(p, 5, 1);
    assert(!Use(p, 5, 12, 0) && Use(p, 5, 9, 0) && Use(p, 5, 10, 0) && GC.map.plots[10].purchase == 1);
    int mine=type("IMPROVEMENT_MINE");
    pick(p, 29, 1);
    const int beacon=type("IMPROVEMENT_CHM_BEACON");
    assert(!Use(p,29,10,0) && Use(p,29,12,0) && GC.map.plots[12].sight==1 && GC.map.plots[12].improvement==beacon);
    const int beaconWait=ChmSpecials::Detail(0,29,3);
    assert(beaconWait>0 && !Remaining(p,29) && !Use(p,29,13,0)); // S29: beacons are placed some turns apart.
    GC.game.turn+=beaconWait;
    assert(Remaining(p,29)==2 && !Use(p,29,12,0) && Use(p,29,13,0) && GC.map.plots[13].sight==1);
    ChmCities::BeaconOwnerChanged(GC.map.plots[12],0);
    assert(GC.map.plots[12].sight==1 && GC.map.plots[12].improvement==beacon); // Its holder may claim the tile.
    ChmCities::BeaconOwnerChanged(GC.map.plots[12],1);
    ChmCities::BeaconOwnerChanged(GC.map.plots[12],0);
    assert(!GC.map.plots[12].sight && GC.map.plots[12].improvement==NO_IMPROVEMENT && GC.map.plots[13].sight==1 &&
           GC.game.effects.Find(0,29)->usedTargets==std::vector<int>{13});
    GC.map.plots[13].setImprovementType(NO_IMPROVEMENT,NO_PLAYER); // Pillaged
    assert(!GC.map.plots[13].sight && GC.game.effects.Find(0,29)->usedTargets.empty());
    GC.game.turn+=beaconWait;
    GC.map.plots[14].improvement=mine;
    GC.map.plots[15].blocked=true;
    assert(Remaining(p,29)==1 && !Use(p,29,14,0) && !Use(p,29,15,0)); // S29 needs an enterable tile with no improvement.
    GC.map.plots[14].improvement=NO_IMPROVEMENT;
    GC.map.plots[15].blocked=false;
    assert(Use(p,29,14,0) && GC.map.plots[14].improvement==beacon && GC.map.plots[14].sight==1);
    ChmCities::ClearBeacons(0); // Revoking S29 removes its beacons.
    assert(!GC.map.plots[14].sight && GC.map.plots[14].improvement==NO_IMPROVEMENT && GC.game.effects.Find(0,29)->usedTargets.empty());
    pick(p, 10, 1);
    CvUnit *scout = p.initUnit(1000, 8, 0, 0, 0, true);
    GC.map.plots[5].revealed = false;
    GC.map.plots[12].revealed = false;
    GC.map.plots[13].revealed = false;
    assert(Use(p, 10, scout->id, 0) && p.treasury.gold == 34 && GC.map.plots[5].revealed &&
           !GC.map.plots[13].revealed);
    const int mark=type("PROMOTION_CHM_CARTOGRAPHER");
    const std::string two="[COLOR_YELLOW]+2[ENDCOLOR][ICON_GOLD]";
    assert(scout->isHasPromotion(mark) && !Use(p,10,scout->id,0));
    assert(GC.popups.size()==2 && GC.popups[0]==std::make_pair(5,two) && GC.popups[1]==std::make_pair(12,two));
    reload();
    GC.map.plots[12].setRevealed(0,true,false,NO_TEAM,scout); // already known
    GC.map.plots[13].setRevealed(0,true); // borders or shared map
    assert(p.treasury.gold==34 && GC.popups.size()==2);
    for(int i=0;i<GC.map.numPlots();++i) {
        if(i==5 || i==12 || i==13) continue;
        GC.map.plots[i].revealed=false;
        GC.map.plots[i].setRevealed(0,true,false,NO_TEAM,scout);
    }
    assert(p.treasury.gold==75 && GC.popups.size()==23 && !scout->isHasPromotion(mark));
    assert(GC.popups.back().second=="[COLOR_YELLOW]+1[ENDCOLOR][ICON_GOLD]");
    pick(p, 8, 1);
    CvUnit *worker = p.initUnit(type("UNITCLASS_WORKER"), 8, 0, 0, 0, true);
    const int build = type("BUILD_MINE");
    GC.buildInfo[build].imp = mine;
    worker->buildable = true;
    assert(worker->getMoves()==worker->maxMoves() && ChmCities::FastBuild(*worker, build));
    ChmCities::OnBuildFinished(*worker, build, true);
    assert(Remaining(p, 8) == 2);
    worker->finishMoves();
    OnCapitalReady(p);
    assert(!ChmCities::FastBuild(*worker, build));
    worker->setMoves(worker->maxMoves());
    GC.buildInfo[build].imp=NO_IMPROVEMENT;
    GC.buildInfo[build].removedFeature=worker->plot()->feature=type("FEATURE_JUNGLE");
    assert(ChmCities::FastBuild(*worker,build));
    ChmCities::OnBuildFinished(*worker,build,true);
    assert(Remaining(p, 8) == 1);
    GC.game.effects.Find(0,8)->charges=0;
    assert(!ChmCities::FastBuild(*worker,build));
    pick(p, 66, 1);
    GC.map.plots[7].owner = 0;
    OnCapitalReady(p);
    CvUnit *scientist = nullptr;
    for (auto &v : p.units)
        if (v.second.type == type("UNITCLASS_SCIENTIST"))
            scientist = &v.second;
    assert(scientist);
    scientist->dying=true; // kill(true) marks the spent scientist before its replacement is delivered.
    const int scientists=static_cast<int>(p.units.size()),usedOn=GC.game.turn;
    ChmCities::ScientistDiscovered(*scientist);
    ChmCities::ScientistDiscovered(*scientist);
    // P06: the next Great Scientist arrives some turns later, with a notification.
    extern int scientistNotifications;
    auto* gift=GC.game.effects.Find(0,66);
    const int due=gift->target,notified=scientistNotifications;
    assert(due-usedOn==ChmEffects::SpeedAmount(10) && static_cast<int>(p.units.size())==scientists);
    GC.game.turn=due-1;OnTurnStart(p);
    assert(static_cast<int>(p.units.size())==scientists && scientistNotifications==notified);
    GC.game.turn=due;OnTurnStart(p);
    assert(static_cast<int>(p.units.size())==scientists+1 && GC.game.effects.grants.empty() && scientistNotifications==notified+1);
    ++GC.game.turn;OnTurnStart(p);
    assert(static_cast<int>(p.units.size())==scientists+1 && gift->aux==1);
    int academy=type("IMPROVEMENT_ACADEMY");
    const int buildAcademy=type("BUILD_ACADEMY");
    GC.buildInfo[buildAcademy].imp=academy;
    gift->aux=0;
    ChmCities::OnBuildFinished(*scientist,buildAcademy,false); // An Academy also counts.
    assert(gift->target==GC.game.turn+(due-usedOn));
}
static void migratedSilverAwards() {
    reset();
    CvPlayer& p=players[0];
    for(int id : {1,8,18,22,29}) pick(p,id,1);
    auto& state=GC.game.effects;
    state.Find(0,1)->charges=1;  // two of three old discounts used
    state.Find(0,8)->charges=2;  // one of three old quick builds used
    state.Find(0,22)->charges=25; // 40 of the old 65 upgrade Gold used
    state.Find(0,18)->charges=1;
    state.Find(0,29)->target=12;
    state.Find(0,29)->charges=0; // Its one beacon was placed.
    GC.map.plots[12].owner=0;
    GC.map.plots[12].sight=1;
    ChmCities::MigrateSilverReviews();
    assert(state.Find(0,1)->charges==3 && state.Find(0,8)->charges==1 && state.Find(0,22)->charges==120);
    assert(!state.Find(0,18)->charges && state.Find(0,29)->target==12 && GC.map.plots[12].sight==1);
    ChmEffects::MigrateAuditRetunes(); // Rules 15 keeps the beacon in S29's list.
    assert(state.Find(0,29)->target==-1 && state.Find(0,29)->usedTargets==std::vector<int>{12} && Remaining(p,29)==2);
    ChmCities::RestoreBeaconArt(); // Loading a save from before beacons were improvements.
    assert(GC.map.plots[12].improvement==type("IMPROVEMENT_CHM_BEACON"));
    ChmCities::BeaconOwnerChanged(GC.map.plots[12],1);
    assert(!GC.map.plots[12].sight && state.Find(0,29)->usedTargets.empty() && GC.map.plots[12].improvement==NO_IMPROVEMENT);
}
static void cityTargetsAndYields() {
    reset();
    CvPlayer &p = players[0];
    auto &cap = found(p, 1, 1);
    auto &other = found(p, 2, 9, false);
    const int palace=type("BUILDINGCLASS_PALACE");
    cap.buildings.real[palace]=1;
    pick(p, 7, 1);
    assert(p.faith == 25 && PalaceYield(cap, YIELD_FAITH) == 1 &&
           !PalaceYield(other, YIELD_FAITH) && !ChmCities::CityYield(cap,YIELD_FAITH));
    cap.capital=false;other.capital=true;p.capital=other.id;
    assert(!PalaceYield(cap,YIELD_FAITH) && !PalaceYield(other,YIELD_FAITH));
    other.buildings.real[palace]=1;
    assert(PalaceYield(other,YIELD_FAITH)==1 && !PalaceYield(cap,YIELD_FAITH));
    other.buildings.real[palace]=0;cap.capital=true;other.capital=false;p.capital=cap.id;
    pick(p, 12, 1);
    assert(p.overflow == 48);
    pick(p, 18, 2);
    assert(!Use(p,18,2,0) && !PalaceYield(other,YIELD_SCIENCE) && PalaceYield(cap,YIELD_SCIENCE)==1);
    cap.buildings.real[type("BUILDINGCLASS_LIBRARY")]=1;
    assert(PalaceYield(cap,YIELD_SCIENCE)==2 && PalaceYield(cap,YIELD_CULTURE)==1);
    cap.buildings.real[type("BUILDINGCLASS_AMPHITHEATER")]=1;
    assert(PalaceYield(cap,YIELD_CULTURE)==2);
    cap.buildings.real.erase(type("BUILDINGCLASS_LIBRARY"));
    cap.buildings.real.erase(type("BUILDINGCLASS_AMPHITHEATER"));
    pick(p, 21, 1);
    assert(!Use(p,21,-1,1) && p.treasury.gold==0 && cap.food==0 && other.food==0);
    const int chosenTurn=GC.game.turn;
    for(int delay=1;delay<=35;++delay) {
        GC.game.turn=chosenTurn+delay;
        ChmCities::OnTurn(p);
        ChmCities::OnTurn(p);
        assert(p.treasury.gold==50*std::min(delay/7,4));
        if(delay==13) reload();
    }
    p.policyCost = 350;
    pick(p, 25, 1);
    assert(p.culture == 55); // 20 up front plus 10% of the next policy.
    pick(p, 26, 1);
    other.damage = 60;
    assert(Use(p,26,2,0) && !other.damage && ChmCities::CityYield(other,YIELD_FOOD)==1 && ChmCities::CityYield(other,YIELD_CULTURE)==1);
    GC.game.turn = 25;
    p.historyScience = 1000;
    pick(p,30,1);
    assert(!Use(p,30,-1,1) && p.faith==125);
    pick(p, 33, 0);
    assert(PalaceYield(cap, YIELD_FOOD) == 2 && !ChmCities::CityYield(cap,YIELD_FOOD));
    ChmCities::OnGrowth(cap);
    assert(Remaining(p, 33) == 5);
    cap.building = 7;
    ChmCities::OnGrowth(cap);
    assert(Remaining(p, 33) == 4 && cap.production == 1000);
    const int library=type("BUILDINGCLASS_LIBRARY"),paper=type("BUILDING_PAPER_MAKER");
    GC.buildings[library].cls=GC.buildings[paper].cls=library;
    const int openingGold=p.treasury.gold;
    cap.buildings.free[library]=1;
    pick(p,36,1);
    assert(p.treasury.gold==openingGold+30 && cap.buildings.free[paper]==1 && !cap.buildings.GetNumBuilding(library));
    const int built=ChmSpecials::CompletedBuildingType(other,library);
    assert(built==paper);
    other.buildings.real[built]=1;
    ChmCities::OnBuildingCompleted(other,built);
    reload();OnCapitalReady(p);ChmCities::OnBuildingCompleted(other,paper);
    assert(p.treasury.gold==openingGold+60 && other.buildings.real[paper]==1);
    assert(PalaceYield(cap,YIELD_SCIENCE)==2 && !PalaceYield(other,YIELD_SCIENCE));
    // Last copy sold: a genuine rebuild can pay again even in the same turn. A surviving free copy cannot.
    other.buildings.real[paper]=0;other.buildings.free[paper]=1;
    ChmCities::ClearAbsentPaperMaker(other,paper);ChmCities::OnBuildingCompleted(other,paper);
    assert(p.treasury.gold==openingGold+60);
    other.buildings.free[paper]=0;
    ChmCities::ClearAbsentPaperMaker(other,paper);
    reload();OnCapitalReady(p);
    const int rebuilt=ChmSpecials::CompletedBuildingType(other,library);
    ChmCities::ClearAbsentPaperMaker(other,rebuilt);
    other.buildings.real[rebuilt]=1;
    ChmCities::OnBuildingCompleted(other,rebuilt);OnCapitalReady(p);
    assert(p.treasury.gold==openingGold+90);
    other.buildings.real[paper]=0; // Stock DoSellBuilding clears a normal player's real copy.
    ChmCities::ClearAbsentPaperMaker(other,paper);
    assert(!GC.game.effects.Find(0,36)->cityCredits.count(other.plot()->GetPlotIndex()));
    reload();
    other.buildings.real[paper]=1;
    ChmCities::OnBuildingCompleted(other,paper);ChmCities::OnBuildingCompleted(other,paper);
    assert(p.treasury.gold==openingGold+120);
    pick(p, 43, 2);
    assert(Use(p, 43, 2, 0) && ChmCities::CityYield(other, YIELD_PRODUCTION) == 11);
    assert(Use(p, 43, 1, 0) && ChmSpecials::Detail(0, 43, 0) == 2 && ChmSpecials::Detail(0, 43, 1) == 1);
    OnTurnStart(p);
    assert(ChmCities::CityYield(other, YIELD_PRODUCTION) == 11);
    reload();
    ++GC.game.turn;
    OnTurnStart(p);
    assert(ChmCities::CityYield(other, YIELD_PRODUCTION) == 1 && ChmSpecials::Detail(0, 43, 0) == 1 &&
           ChmSpecials::Detail(0, 43, 1) == -1);
    const int cultureBeforeForest=p.culture;
    pick(p, 48, 1);
    assert(p.culture==cultureBeforeForest && !Use(p,48,2,0));
    other.citizens.count = 3;
    assert(ChmCities::CityYield(other, YIELD_CULTURE) == 1);
    pick(p, 55, 0);
    assert(!Use(p, 55, 2, 0) && Happiness(0) == 2);
    for (int i = 0; i < 6; i++)
        ChmCities::OnGrowth(other);
    assert(ChmCities::CityYield(other, YIELD_FOOD) == 1);
    p.historyCulture = 40;
    pick(p, 90, 2);
    assert(!Use(p, 90, 2, 0) && !Remaining(p, 90) && p.GetNumFreePolicies() == 1); // P30 has no city to choose.
    other.unit = 20;
    other.culturePerTurn = 30;
    GC.unitInfo[20].combat = 30;
    assert(ChmCities::CityYield(other, YIELD_PRODUCTION) == 1 + 30*33/100); // Every city, from its own Culture.
    GC.unitInfo[20].nuke = 1;
    assert(ChmCities::CityYield(other, YIELD_PRODUCTION) == 1);
}
static void constructionAndSupply() {
    reset();
    CvPlayer &p = players[0];
    auto &cap = found(p, 1, 1);
    auto &other = found(p, 2, 9, false);
    GC.game.turn = 25;
    const int market = type("BUILDING_MARKET"), wonder = type("BUILDING_STONEHENGE");
    GC.buildings[wonder].limit = 1;
    pick(p, 23, 1);
    assert(!Use(p,23,2,0) && Remaining(p,23)==0 && ChmSpecials::Detail(0,23,2)==3200);
    cap.building = wonder;
    ChmCities::ApplyCredits(cap);
    assert(cap.production == 0);
    cap.building = market;
    cap.production = 9900;
    ChmCities::ApplyCredits(cap);
    assert(cap.production == 10000);
    cap.production = 0;
    ChmCities::ApplyCredits(cap);
    assert(cap.production == 1500);
    pick(p, 27, 1);
    other.orders.push_back({ORDER_CONSTRUCT,market});
    assert(Use(p, 27, 2, 0));
    assert(other.orders.empty() && ChmCities::MilitaryDrill(other));
    GC.unitInfo[20].ranged = 15;
    assert(ChmCities::MayProduce(other,ORDER_TRAIN,20) && !ChmCities::MayProduce(other,ORDER_TRAIN,21));
    assert(!ChmCities::MayProduce(other,ORDER_CONSTRUCT,market) && ChmCities::DrillModifier(other,20)==30);
    for(int i=0;i<8;++i) {
        ++GC.game.turn;
        assert(ChmCities::DrillModifier(other,20)==30);
        ChmCities::FinishDrillTurn(other);
        ChmCities::FinishDrillTurn(other);
    }
    assert(!ChmCities::MilitaryDrill(other) && !ChmCities::DrillModifier(other,20));
    pick(p, 34, 1);
    other.orders.push_back({ORDER_CONSTRUCT, wonder});
    assert(!Use(p, 34, 2, 0));
    other.orders.clear();
    assert(Use(p, 34, 2, 0) && !ChmCities::MayConstruct(other, wonder));
    assert(ChmCities::BuildingProductionModifier(other, market) == 30 && ChmCities::MayConstruct(cap, wonder));
    const int moveWait=ChmSpecials::Detail(0,34,3);
    assert(moveWait>0 && !Remaining(p,34) && !Use(p,34,cap.GetID(),0)); // G04 moves to another city after the cooldown.
    GC.game.turn+=moveWait;
    assert(Remaining(p,34)==1 && !Use(p,34,2,0) && Use(p,34,cap.GetID(),0));
    assert(ChmCities::MayConstruct(other,wonder) && !ChmCities::MayConstruct(cap,wonder) && !ChmCities::BuildingProductionModifier(other,market));
    GC.game.turn+=moveWait;
    assert(Use(p,34,2,0));
    pick(p, 52, 1);
    assert(ChmCities::BuildingProductionModifier(cap, wonder) == 15);
    ChmCities::OnWonderLost(cap, wonder, 35);
    assert(p.culture == 17);
    const int swordClass=type("UNITCLASS_SWORDSMAN"),legion=type("UNIT_ROMAN_LEGION"),swordsman=type("UNIT_SWORDSMAN");
    GC.unitInfo[swordsman].cls=swordClass;
    CvUnit* sword=p.initUnit(swordClass,9,0,0,0,true);sword->xp=12;
    unitNotifications.clear();
    pick(p, 82, 1);
    CvUnit& converted=p.units.at(p.nextID-1);
    assert(unitNotifications==std::vector<std::vector<int> >({{0,82,1,legion}}));
    assert(sword->isDelayedDeath() && converted.type==legion && converted.xp==12);
    assert(reportedUnits.back()==std::make_pair(82,converted.GetID())); // The Legion is shown on the map.
    assert(ChmSpecials::ReplaceUnit(p,swordsman)==legion && ChmSpecials::ReplaceUnit(players[1],swordsman)==swordsman);
    cap.buildings.real[market] = 1;
    assert(Use(p, 82, -1, market) && !Use(p, 82, -1, market));
    assert(ChmSpecials::Detail(0, 82, 0) == market && ChmCities::BuildingProductionModifier(other, market) == 55);
    assert(!Use(p, 82, 2, wonder) && other.buildings.free[market] == 1 &&
           !Use(p, 82, 2, market));
    pick(p, 56, 1);
    assert(ChmSpecials::Detail(0, 56, 0) == 1);
    GC.game.roll = 1;
    assert(!Use(p,56,-1,1) && ChmSpecials::Detail(0,56,0)==1 && p.treasury.gold==220);
    reload();
    assert(!Use(p,56,2,0) && other.food==0 && p.treasury.gold==220);
}

static void romeOldestCities() {
    reset();
    CvPlayer &p = players[0];
    auto &cap = found(p, 1, 1);
    auto &newest = found(p, 2, 3, false);
    auto &first = found(p, 3, 5, false);
    auto &second = found(p, 4, 7, false);
    auto &third = found(p, 5, 9, false);
    auto &tied = found(p, 6, 10, false);
    newest.founded = 40; first.founded = 10; second.founded = third.founded = tied.founded = 20;
    const int market = type("BUILDING_MARKET");
    pick(p, 82, 1);
    cap.buildings.real[market] = 1;
    assert(Use(p, 82, -1, market));
    // P22 copies the building to the 3 cities held longest; the lower city ID wins a tie.
    assert(first.buildings.free[market] == 1 && second.buildings.free[market] == 1 && third.buildings.free[market] == 1);
    assert(!tied.buildings.free[market] && !newest.buildings.free[market]);
    std::cout << "Passed: All Roads Lead to Rome copies a building to the 3 cities held longest.\n";
}
static Owned& legacyReward(int card, int charges, int aux=0) {
    Owned item = {};
    item.player=0;
    item.card=card;
    item.stage=4;
    item.charges=charges;
    item.aux=aux;
    item.target=item.lastTurn=-1;
    GC.game.effects.Add(item);
    return GC.game.effects.owned.back();
}
static void automaticRewardsAcrossSaves() {
    for(int prize=1; prize<=3; ++prize) {
        reset();
        CvPlayer& p=players[0];
        pick(p,56,1,0,prize);
        const chm::Event& event=GC.game.engine.draft().history().back();
        assert(event.action==chm::Pick && event.card==56 && event.prize==prize);
        assert(p.treasury.gold==(prize==1?220:0) && Remaining(p,56)==(prize==1?0:1));
        pick(p,23,1);
        reload();
        CvCity& cap=found(p,7,10);
        assert(Remaining(p,23)==0 && GC.game.effects.Find(0,23)->cityCredits.at(7)==3200);
        assert(cap.food==(prize==3?60:0) && cap.overflowProd==(prize==2?9000:0));
        reload();
        OnTurnStart(p);
        assert(cap.food==(prize==3?60:0) && p.treasury.gold==(prize==1?220:0));
        assert(cap.overflowProd==(prize==2?9000:0));
    }

    reset();
    CvPlayer& p=players[0];
    found(p,1,5).population=6;
    found(p,4,22,false).population=8;
    found(p,2,14,false).population=8;
    Owned& partial=legacyReward(23,1);
    partial.usedTargets.push_back(4);
    partial.cityCredits[4]=600;
    legacyReward(56,1,-3); // The player's old prize reroll had fixed food.
    legacyReward(21,1);
    legacyReward(30,1);
    legacyReward(51,1);
    legacyReward(83,1);
    GC.game.turn=25;
    p.historyScience=76;
    for(int i=3;i<=9;++i) GC.map.plots[i].owner=0;
    reload();
    OnTurnStart(p);
    assert(p.cities.at(1).food==60 && p.treasury.gold==50 && p.faith==76);
    assert(GC.game.effects.Find(0,23)->cityCredits.at(4)==600 && GC.game.effects.Find(0,23)->cityCredits.at(2)==1600);
    assert(p.units.size()==3 && p.units.at(1).type==type("UNITCLASS_SETTLER") &&
           p.units.at(2).type==type("UNITCLASS_SCIENTIST") && p.units.at(3).type==type("UNITCLASS_ENGINEER"));
    assert(found(p,5,29,false).buildings.free[type("BUILDINGCLASS_MONUMENT")]==1);
    reload();
    OnTurnStart(p);
    assert(p.units.size()==3 && p.cities.at(1).food==60 && p.treasury.gold==50 && p.faith==76);
    assert(GC.game.effects.Find(0,23)->cityCredits.size()==2 && GC.game.effects.Find(0,23)->cityCredits.at(2)==1600);

    reset();
    legacyReward(21,0);
    legacyReward(30,0);
    legacyReward(51,0,1); // A previously taken city-population reward.
    legacyReward(56,0,-2);
    legacyReward(83,0);
    legacyReward(84,0);
    reload();
    CvCity& cap=found(p,7,10);
    OnTurnStart(p);
    assert(!cap.food && !p.faith && !p.treasury.gold && p.units.empty() && GC.game.effects.grants.empty());
    assert(!cap.buildings.GetNumBuilding(type("BUILDINGCLASS_GRANARY")) && !ChmSpecials::Detail(0,56,2));
}
static void claimOverdueSupplyBox() {
    struct NextHand : chm::Rules {
        int randomBelow(int,int) { return 0; }
        bool eligible(int,int) const { return true; }
    } next;
    for(int prize=1;prize<=3;++prize) {
        reset();
        CvPlayer& p=players[0];
        chm::Draft& draft=GC.game.engine.draft();
        Offers rules(56,1,prize);
        const std::vector<int> seats(1,0);
        draft.openTurn(0,seats,rules);
        const chm::Seat hand=*draft.seat(0);
        int slot=0;
        while(slot<3 && hand.slots[slot].card!=56) ++slot;
        assert(slot<3 && hand.slots[slot].prize==prize);
        for(int turn:{10,25,40,60,85,110}) draft.openTurn(turn,seats,rules);
        std::vector<int> saved;
        draft.encode(saved);
        draft.reset();
        assert(draft.decode(saved));
        assert(!GC.game.effects.Find(0,56) && draft.seat(0)->slots[slot].prize==prize);
        GC.game.turn=112;
        assert(draft.pick(0,1,slot+1,hand.revision,false,chm::Unspecified,112));
        grantLockedReward(p,draft.seat(0)->locked,draft.seat(0)->round,draft.history().back().prize);
        assert(draft.history().back().turn==112 && draft.history().back().round==1 && draft.history().back().prize==prize);
        assert(draft.dealNext(0,112,next) && draft.seat(0)->round==2);
        draft.encode(saved);
        draft.reset();
        assert(draft.decode(saved));
        reload();
        assert(!draft.pick(0,1,slot+1,hand.revision,false,chm::Unspecified,112));
        assert(GC.game.effects.Find(0,56)->stage==0 && ChmSpecials::Detail(0,56,0)==prize);
        assert(p.treasury.gold==(prize==1?95:0) && Remaining(p,56)==(prize==1?0:1));
        CvCity& city=found(p,8192,12);
        OnPicked(p,56,0,prize); // A repeated effect dispatch must not pay a second time.
        OnTurnStart(p);
        assert(p.treasury.gold==(prize==1?95:0) && city.food==(prize==3?25:0));
        assert(city.overflowProd==(prize==2?3600:0) && Remaining(p,56)==0);
    }
    std::cout<<"Passed: G26 held from T0 to T112, persisted across two reloads, pays its original 95 gold/36 production/25 food once.\n";
}
static void citiesAcrossEras() {
    reset();
    CvPlayer &p = players[0];
    auto &cap = found(p, 1, 1);
    pick(p, 41, 1);
    GC.game.turn=60;
    p.treasury.gold = 501;
    ++GC.game.turn;
    OnTurnStart(p);
    OnTurnStart(p);
    assert(p.treasury.gold == 526);
    p.treasury.gold = 20;
    ++GC.game.turn;
    OnTurnStart(p);
    assert(p.treasury.gold == 25);
    pick(p, 60, 1);
    assert(p.overflow == 30);
    teams[0].techs.known.insert(30);
    ChmCities::OnResearchCompleted(p, 31, 100);
    ChmCities::OnResearchCompleted(p, 30, 101);
    assert(p.culture == 8);
    pick(p, 67, 2);
    assert(p.GetNumFreePolicies() == 2);
    OnEraEntered(1);
    assert(p.GetNumFreePolicies() == 2);
    OnEraEntered(0);
    assert(p.GetNumFreePolicies() == 3);
    pick(p, 70, 1);
    assert(cap.population == 3 && cap.food == 30);
    teams[0].techs.current = 31;
    ChmCities::OnGrowth(cap);
    assert(teams[0].techs.progress[31] == 0 && p.treasury.gold == 49);
    teams[0].techs.known.insert(type("TECH_WRITING"));
    ChmCities::OnGrowth(cap);
    assert(teams[0].techs.progress[31] == 24 && p.treasury.gold == 73);
    pick(p, 72, 1);
    assert(p.gaModifier == 50 && p.getGoldenAgeTurns() == 12 && ChmCities::GoldenAgeMoves(0) == 1 &&
           ChmCities::GoldenAgeStrength(0) == 10);
}
