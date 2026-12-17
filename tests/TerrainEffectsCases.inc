static int tileBonus(const CvPlot& plot,int yield) {
    if(plot.isCity()) return ChmTerrain::CityCenterYield(plot,plot.getOwner(),yield);
    return ChmTerrain::PlotYield(plot,plot.getOwner(),plot.getFeatureType(),
        plot.IsImprovementPillaged()?NO_IMPROVEMENT:plot.getImprovementType(),
        plot.IsRoutePillaged()?NO_ROUTE:plot.getRouteType(),yield);
}

static void riverMillYields() {
    reset();
    CvPlayer& p=players[0];
    CvCity& city=found(p,1,7);
    CvCity& other=found(p,2,11,false);
    CvPlot& center=*city.plot();
    CvPlot& tile=GC.map.plots[9];
    tile.owner=p.id;
    center.river=tile.river=true;
    pick(p,89,1);
    assert(p.treasury.gold==30 && tileBonus(tile,YIELD_GOLD)==1 && !tileBonus(tile,YIELD_PRODUCTION));
    tile.working=&city;
    assert(!tileBonus(tile,YIELD_PRODUCTION) && !tileBonus(center,YIELD_PRODUCTION));
    const int mill=type("BUILDING_WATERMILL");
    city.buildings.real[mill]=1;
    assert(tileBonus(tile,YIELD_PRODUCTION)==1 && tileBonus(center,YIELD_PRODUCTION)==1);
#if __has_include("StagedPlotHooks.inc")
    tile.worked=true;
    tile.updateYield();
    assert(city.workedYields[YIELD_PRODUCTION]==1 && tile.projectedTerrainBonus(type("BUILD_FARM"),YIELD_PRODUCTION)==1);
#endif
    city.buildings.real[mill]=0;
    tile.updateYield();
    assert(!tileBonus(tile,YIELD_PRODUCTION) && tileBonus(center,YIELD_GOLD)==1);
#if __has_include("StagedPlotHooks.inc")
    assert(!city.workedYields[YIELD_PRODUCTION] && tile.getYield(YIELD_GOLD)==1);
#endif
    city.buildings.free[mill]=1;
    assert(tileBonus(tile,YIELD_PRODUCTION)==1);
    tile.working=&other;
    other.buildings.real[type("BUILDING_FLOATING_GARDENS")]=1;
    assert(!tileBonus(tile,YIELD_PRODUCTION) && tileBonus(tile,YIELD_GOLD)==1);
    other.plot()->river=true;
    assert(tileBonus(tile,YIELD_PRODUCTION)==1);
    tile.river=false;
    assert(!tileBonus(tile,YIELD_GOLD) && !tileBonus(tile,YIELD_PRODUCTION));
}

static void automaticPlotYields() {
    riverMillYields();
    reset();
    CvPlayer& p=players[0];
    CvCity& city=found(p,1,7);
    CvPlot& tile=GC.map.plots[9];
    tile.owner=p.id;
    tile.purchase=city.GetID();
    tile.feature=type("FEATURE_FOREST");
    tile.hills=true;
    tile.river=true;
    tile.route=type("ROUTE_ROAD");
    tile.improvement=type("IMPROVEMENT_FARM");
    GC.map.plots[8].improvement=GC.map.plots[10].improvement=type("IMPROVEMENT_FARM"); // G144: +1 Food per 2 adjacent Farms
#if __has_include("StagedPlotHooks.inc")
    tile.working=&city;
    tile.worked=true;
#endif
    const int ids[]={13,14,16,24,48,55,64,81,89};
    for(int id:ids) {
        pick(p,id,1);
        assert(Remaining(p,id)==0 && !Use(p,id,9,0));
    }
    assert(p.treasury.gold==10+12+30 && p.culture==0 && Happiness(0)==2);
    // The Farm stops S13's Forest Gold and earns no P21 Production.
    assert(tileBonus(tile,YIELD_GOLD)==2 && tileBonus(tile,YIELD_FOOD)==2 &&
           tileBonus(tile,YIELD_PRODUCTION)==0 && tileBonus(tile,YIELD_CULTURE)==1);
    tile.purchase=-1;assert(tileBonus(tile,YIELD_GOLD)==1);tile.purchase=city.GetID(); // S24: capital tiles only
    tile.improvement=NO_IMPROVEMENT;assert(tileBonus(tile,YIELD_GOLD)==3 && tileBonus(tile,YIELD_FOOD)==0);
    tile.improvement=type("IMPROVEMENT_FARM");
    GC.map.plots[8].improvement=NO_IMPROVEMENT;assert(tileBonus(tile,YIELD_FOOD)==1); // one Farm is not enough
    GC.map.plots[8].improvement=type("IMPROVEMENT_FARM");
#if __has_include("StagedPlotHooks.inc")
    assert(tile.getYield(YIELD_FOOD)==2 && city.workedYields[YIELD_FOOD]==2 && tile.symbols>0);
    assert(tile.getYield(YIELD_CULTURE)==1 && city.workedYields[YIELD_CULTURE]==1);
    int quarry=type("BUILD_QUARRY"),repair=type("BUILD_REPAIR"),remove=type("BUILD_REMOVE_ROUTE");
    GC.buildInfo[quarry].imp=type("IMPROVEMENT_QUARRY");
    GC.buildInfo[quarry].removedFeature=tile.feature;
    GC.buildInfo[remove].removesRoute=true;
    assert(tile.projectedTerrainBonus(quarry,YIELD_CULTURE)==0 && tile.projectedTerrainBonus(quarry,YIELD_FOOD)==0);
    assert(tile.projectedTerrainBonus(remove,YIELD_GOLD)==1 && tile.getYield(YIELD_GOLD)==2);
    tile.pillaged=true;tile.routePillaged=true;tile.updateYield();
    assert(tile.getYield(YIELD_FOOD)==0 && city.workedYields[YIELD_FOOD]==0 && tile.getYield(YIELD_GOLD)==2);
    GC.buildInfo[repair].repair=true;
    assert(tile.projectedTerrainBonus(repair,YIELD_FOOD)==2 && tile.projectedTerrainBonus(repair,YIELD_GOLD)==2);
    tile.pillaged=false;tile.routePillaged=false;tile.updateYield();
    assert(tile.getYield(YIELD_FOOD)==2 && tile.getYield(YIELD_GOLD)==2);
    GC.map.plots[10].pillaged=true;
    ChmTerrain::RefreshAdjacentFarms(GC.map.plots[10]);
    assert(tile.getYield(YIELD_FOOD)==1);
    GC.map.plots[10].pillaged=false;
    ChmTerrain::RefreshAdjacentFarms(GC.map.plots[10]);
    assert(tile.getYield(YIELD_FOOD)==2);
#endif
    tile.feature=type("FEATURE_JUNGLE");tile.river=false;tile.route=NO_ROUTE;tile.hills=false;
    for(const char* imp:{"IMPROVEMENT_PASTURE","IMPROVEMENT_CAMP","IMPROVEMENT_MINE","IMPROVEMENT_QUARRY"}) {
        tile.improvement=type(imp);assert(tileBonus(tile,YIELD_PRODUCTION)==1);
    }
    assert(tileBonus(tile,YIELD_CULTURE)==1 && tileBonus(tile,YIELD_FOOD)==0);
    tile.improvement=NO_IMPROVEMENT;tile.terrain=type("TERRAIN_DESERT");tile.feature=NO_FEATURE;tile.hills=true;
    assert(tileBonus(tile,YIELD_FOOD)==1 && tileBonus(tile,YIELD_PRODUCTION)==1);
    tile.city=&city;assert(tileBonus(tile,YIELD_FOOD)==1 && tileBonus(tile,YIELD_PRODUCTION)==1);tile.city=NULL;
    tile.feature=type("FEATURE_FLOOD_PLAINS");tile.hills=false;
    assert(tileBonus(tile,YIELD_FOOD)==0 && tileBonus(tile,YIELD_PRODUCTION)==0);
    tile.water=true;tile.terrain=type("TERRAIN_COAST"); // P29 pays only on riverside land.
    assert(!tileBonus(tile,YIELD_GOLD) && !tileBonus(tile,YIELD_PRODUCTION));
    tile.terrain=type("TERRAIN_OCEAN");
    assert(!tileBonus(tile,YIELD_GOLD));tile.lake=true;assert(!tileBonus(tile,YIELD_GOLD));
    tile.owner=1;tile.updateYield();assert(tileBonus(tile,YIELD_GOLD)==0);
    tile.owner=NO_PLAYER;assert(tileBonus(tile,YIELD_GOLD)==0);
    tile.owner=0;tile.city=&city;tile.water=false;tile.lake=false;tile.river=true;
    tile.route=type("ROUTE_ROAD");assert(tileBonus(tile,YIELD_GOLD)==2 && tileBonus(tile,YIELD_PRODUCTION)==0);
    tile.route=NO_ROUTE;
    tile.city=NULL;reload();assert(tileBonus(tile,YIELD_GOLD)==1);
    CvCity& colony=found(p,2,23,false);
    CvPlot& newlyOwned=GC.map.plots[22];newlyOwned.owner=p.id;newlyOwned.hills=true;
    assert(tileBonus(newlyOwned,YIELD_FOOD)==0 && tileBonus(*colony.plot(),YIELD_FOOD)==0);
    int gold=p.treasury.gold;OnPicked(p,64,2,0);assert(gold==p.treasury.gold);
}

static void reviewedHillYields() {
    reset();
    CvPlayer& p=players[0];
    CvCity& city=found(p,1,8);
    pick(p,55,1);
    pick(p,64,1);
    CvPlot& hill=GC.map.plots[9];
    hill.owner=p.id;hill.hills=true;hill.route=type("ROUTE_ROAD");
    assert(!tileBonus(hill,YIELD_FOOD) && !tileBonus(hill,YIELD_GOLD));
    for(const char* site:{"IMPROVEMENT_GOODY_HUT","IMPROVEMENT_CITY_RUINS","IMPROVEMENT_BARBARIAN_CAMP"}) {
        hill.improvement=type(site);
        assert(!tileBonus(hill,YIELD_FOOD) && !tileBonus(hill,YIELD_GOLD));
    }
    const int mine=type("IMPROVEMENT_MINE"),farm=type("IMPROVEMENT_FARM");
#if __has_include("StagedPlotHooks.inc")
    const int buildMine=type("BUILD_MINE"),buildFarm=type("BUILD_FARM");
    GC.buildInfo[buildMine].imp=mine;GC.buildInfo[buildFarm].imp=farm;
    assert(hill.projectedTerrainBonus(buildMine,YIELD_FOOD)==0 && hill.projectedTerrainBonus(buildFarm,YIELD_FOOD)==1 &&
           hill.projectedTerrainBonus(buildFarm,YIELD_GOLD)==0);
#endif
    hill.improvement=mine;assert(!tileBonus(hill,YIELD_FOOD)); // G25 counts only Farms.
    hill.improvement=farm;
    assert(tileBonus(hill,YIELD_FOOD)==1 && tileBonus(hill,YIELD_GOLD)==0 && !tileBonus(hill,YIELD_PRODUCTION));
    hill.resource=type("RESOURCE_IRON");
    hill.resourceHiddenForTeam=p.getTeam();
    assert(tileBonus(hill,YIELD_GOLD)==0);
    hill.resourceHiddenForTeam=-1;
    assert(!tileBonus(hill,YIELD_GOLD) && tileBonus(hill,YIELD_FOOD)==1);
    hill.resource=NO_RESOURCE;
    hill.city=&city;hill.improvement=NO_IMPROVEMENT;
    assert(tileBonus(hill,YIELD_GOLD)==0 && !tileBonus(hill,YIELD_FOOD));
    hill.resource=type("RESOURCE_IRON");
    assert(!tileBonus(hill,YIELD_GOLD));
    hill.city=NULL;hill.resource=NO_RESOURCE;
    hill.terrain=type("TERRAIN_DESERT");hill.improvement=farm;
    assert(tileBonus(hill,YIELD_FOOD)==2 && tileBonus(hill,YIELD_PRODUCTION)==1 && !tileBonus(hill,YIELD_GOLD));
    hill.pillaged=true;
    assert(tileBonus(hill,YIELD_FOOD)==1 && tileBonus(hill,YIELD_PRODUCTION)==1 && !tileBonus(hill,YIELD_GOLD));
    hill.hills=false;hill.improvement=NO_IMPROVEMENT;
    assert(tileBonus(hill,YIELD_FOOD)==1 && tileBonus(hill,YIELD_PRODUCTION)==1);
    hill.feature=type("FEATURE_FLOOD_PLAINS");
    assert(!tileBonus(hill,YIELD_FOOD) && !tileBonus(hill,YIELD_PRODUCTION) && !tileBonus(hill,YIELD_GOLD));
    assert(p.treasury.gold==0 && Happiness(p.id)==2);
}

static void plantingAndMigration() {
    reset();
    CvPlayer& p=players[0];
    for(int i=3;i<=11;++i) GC.map.plots[i].owner=p.id;
    GC.map.plots[4].route=type("ROUTE_ROAD");
    GC.map.plots[5].resource=type("RESOURCE_URANIUM"); // hidden resources also survive
    GC.map.plots[6].feature=type("FEATURE_OASIS");
    GC.map.plots[9].improvement=type("IMPROVEMENT_MINE");
    pick(p,58,2);
    reload();
    assert(p.treasury.gold==0 && !Remaining(p,58));
    found(p,1,7);
    const int forest=type("FEATURE_FOREST");
    assert(GC.map.plots[8].feature==forest && GC.map.plots[10].feature==forest && p.treasury.gold==25);
    assert(GC.map.plots[4].feature==NO_FEATURE && GC.map.plots[5].feature==NO_FEATURE &&
           GC.map.plots[6].feature==type("FEATURE_OASIS") && GC.map.plots[9].feature==NO_FEATURE);
    assert(tileBonus(GC.map.plots[8],YIELD_PRODUCTION)==1);
    reload();OnTurnStart(p);assert(p.treasury.gold==25);
    reset();
    for(int i=4;i<=10;++i) GC.map.plots[i].owner=p.id;
    CvCity& home=found(p,1,7);
    GC.map.plots[4].forestAllowed=false;
    GC.map.plots[5].workInProgress=0;
    p.initUnit(1000,6,0,0,0,true);
    GC.map.plots[8].forestAllowed=false;
    GC.map.plots[9].route=type("ROUTE_RAILROAD");GC.map.plots[9].routePillaged=true;
    GC.map.plots[10].water=true;
    pick(p,58,1);
    for(int i=4;i<=10;++i) assert(GC.map.plots[i].feature==NO_FEATURE);
    assert(p.treasury.gold==50 && home.getOwner()==p.id);
    reset();
    found(p,1,7);
    const int remade[]={13,14,16,24,48,55,58,64,81,89};
    for(int card:remade) {
        Owned old={};old.player=p.id;old.stage=2;old.card=card;old.charges=2;old.aux=3;old.target=1;
        old.usedTargets.push_back(9);GC.game.effects.Add(old);
    }
    GC.game.setPlotExtraYield(9,0,YIELD_FOOD,2);
    p.treasury.gold=45;p.culture=17;
    QueueClass(p,"UNITCLASS_WORKER");
    reload();ChmTerrain::RefreshMigratedPlayers();
    assert(GC.game.effects.grants.size()==1 && p.units.empty() && p.treasury.gold==45 && p.culture==17);
    assert(GC.game.getPlotExtraYield(9,0,YIELD_FOOD)==2);
    for(int card:remade) {
        Owned& c=*GC.game.effects.Find(0,card);
        assert(!c.charges && c.target==-1 && c.aux==0 && c.usedTargets.empty() && !Use(p,card,1,0));
    }
    ChmCities::OnGrowth(*p.getCapitalCity());OnTurnStart(p);reload();OnTurnStart(p);
    assert(ChmCities::CityYield(*p.getCapitalCity(),YIELD_FOOD)==0 && p.units.size()==1 && p.treasury.gold==45);
    assert(GC.map.plots[8].getFeatureType()==NO_FEATURE && ChmSpecials::Detail(p.id,55,0)==-1);
    std::cout<<"Passed: ten automatic map augments, worked yields, ownership, forest planting and save migration.\n";
}
