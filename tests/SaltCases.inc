static void saltPlacements() {
    const int salt=type("RESOURCE_SALT"),plains=type("TERRAIN_PLAINS"),desert=type("TERRAIN_DESERT"),tundra=type("TERRAIN_TUNDRA");
    std::set<int> first;
    for(int peer=0;peer<2;++peer) {
        reset(); CvPlayer& p=players[0];
        GC.resInfo[salt].terrains={plains,desert,tundra};
        for(int i=0;i<GC.map.numPlots();++i) GC.map.plots[i].terrain=plains;
        found(p,1,9);found(p,2,12,false);
        GC.map.plots[6].resource=type("RESOURCE_URANIUM");
        GC.map.plots[7].owner=1;GC.map.plots[8].improvement=type("IMPROVEMENT_CITADEL");
        GC.map.plots[10].terrain=desert;GC.map.plots[11].terrain=tundra;GC.map.plots[11].owner=0;
        GC.map.plots[14].hills=true;
        GC.game.roll=3;
        pick(p,91,1);reload();OnTurnStart(p);found(p,3,25,false);
        std::set<int> deposits;
        for(int i=0;i<GC.map.numPlots();++i) if(GC.map.plots[i].resource==salt) {assert(GC.map.plots[i].quantity==1);deposits.insert(i);}
        assert(deposits==std::set<int>({10,11,13,15}) && GC.map.plots[6].resource==type("RESOURCE_URANIUM"));
        if(peer) assert(first==deposits);else first=deposits;
    }
    // More than four legal plots: both peers use the synchronized draw, not map order.
    std::set<int> rolled;
    for(int run=0;run<3;++run) {
        reset(); CvPlayer& owner=players[0];
        GC.resInfo[salt].terrains={plains};
        for(int i=0;i<GC.map.numPlots();++i) GC.map.plots[i].terrain=plains;
        found(owner,1,9);found(owner,2,12,false);
        GC.game.roll=run==2 ? 1 : 0;
        pick(owner,91,1);
        std::set<int> picked;
        for(int i=0;i<GC.map.numPlots();++i) if(GC.map.plots[i].resource==salt) {
            assert(i>=6 && i<=15 && i!=9 && i!=12);picked.insert(i);
        }
        assert(picked.size()==4);
        if(!run) rolled=picked;
        else if(run==1) assert(rolled==picked);
        else assert(rolled!=picked);
    }
    // Grassland is eligible even when the natural salt generator excludes it.
    for(int shift=0;shift<4;++shift) {
        reset();CvPlayer& owner=players[0];
        GC.resInfo[salt].terrains={plains,desert,tundra};
        const int order[]={plains,type("TERRAIN_GRASS"),tundra,desert};
        for(int i=0;i<GC.map.numPlots();++i) GC.map.plots[i].terrain=type("TERRAIN_SNOW");
        found(owner,1,9);
        const int indices[]={6,7,8,10,11,12};
        for(int i=0;i<6;++i) GC.map.plots[indices[i]].terrain=order[std::min(3,shift+(i>=4))];
        pick(owner,91,1);
        int deposits=0;
        for(int i=0;i<6;++i) if(GC.map.plots[indices[i]].resource==salt) {
            assert(GC.map.plots[indices[i]].terrain==order[shift]);++deposits;
        }
        assert(deposits==4);
    }
    reset(); CvPlayer& p=players[0];
    GC.resInfo[salt].terrains={plains,desert,tundra};
    GC.map.plots[8].terrain=plains;
    GC.map.plots[7].terrain=plains;GC.map.plots[7].feature=type("FEATURE_FOREST");
    pick(p,91,0);assert(GC.game.effects.Find(0,91)->aux==4 && !Remaining(p,91));
    reload();OnTurnStart(p);assert(GC.map.plots[8].resource==NO_RESOURCE);
    CvCity& acquired=initCity(p,1,10,true,true);
    assert(GC.map.plots[8].resource==NO_RESOURCE);
    transferComplete(p,&acquired);
    assert(GC.map.plots[8].resource==salt && GC.map.plots[7].resource==NO_RESOURCE && !GC.game.effects.Find(0,91)->aux);
    GC.map.plots[12].terrain=plains;reload();OnTurnStart(p);
    assert(GC.map.plots[12].resource==NO_RESOURCE);
}


static void goldReviewPersistence() {
    reset();
    CvPlayer& p=players[0];
    CvCity& city=found(p,73,11);
    const int library=type("BUILDINGCLASS_LIBRARY"),paper=type("BUILDING_PAPER_MAKER");
    GC.buildings[library].cls=GC.buildings[paper].cls=library;
    city.buildings.free[library]=1;
    legacyReward(36,0,1); // This capital already collected the old library payout.
    legacyReward(34,0).cityCredits[city.GetID()]=2600;
    legacyReward(38,0);p.ChangePlotGoldCostMod(-20);
    legacyReward(49,4,1);
    legacyReward(54,0).usedTargets.push_back(123);
    reload();
    ChmCities::MigrateGoldReviews();
    reload();OnCapitalReady(p);
    assert(city.buildings.free[paper]==1 && !p.treasury.gold && !p.plotCost);
    assert(GC.game.effects.Find(0,34)->cityCredits.empty() && !Remaining(p,49) && Remaining(p,54)==2);
    assert(ChmEconomy::PlotPrice(p.id,100,&city)==80);

    reset();
    const int salt=type("RESOURCE_SALT"),spice=type("RESOURCE_SPICES"),iron=type("RESOURCE_IRON");
    const int plain=type("TERRAIN_PLAINS");
    for(int res:{salt,spice}) {GC.resInfo[res].usage=RESOURCEUSAGE_LUXURY;GC.resInfo[res].terrains.insert(plain);}
    found(p,81,10);pick(p,53,0);
    GC.map.plots[8].terrain=plain;GC.map.plots[8].resource=iron;
    assert(!CanUse(p,53,81,-1) && !Use(p,53,81,-1) && Remaining(p,53)==2);
    GC.map.plots[9].terrain=plain;GC.map.plots[11].terrain=plain;
    assert(Use(p,53,81,-1) && Remaining(p,53)==1);
    reload();assert(Use(p,53,81,-1) && !Remaining(p,53));
    assert(GC.map.plots[8].resource==iron && GC.map.plots[9].resource!=GC.map.plots[11].resource);

    reset();found(p,82,12);
    int ranged=type("UNITCLASS_ARCHER");GC.unitInfo[ranged].ranged=8;
    pick(p,54,0);
    for(int i=0;i<4;++i) {
        CvUnit* archer=p.initUnit(ranged,2+i,0,0,0,true);
        ChmEconomy::Trained(archer);
        assert(ChmUnits::IncomingDamage(archer,20)==(i<3?30:20));
        assert(ChmUnits::AttackBonus(*archer,NULL,true)==(i<3?100:0));
        reload();
    }
    assert(!Remaining(p,54));
}
