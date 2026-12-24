static void cityAndTradeCases() {
    using namespace ChmSilverGold;owned.clear();GC.game.trade.m_aTradeConnections.clear();
    CvCity cap{14,0,7},second{9,0,12},third{12,0,20},foreign{1,1,24};
    CvPlayer& p=players[0];p= CvPlayer();p.cities={&cap,&second,&third};cap.capital=true;
    CvPlot center,j1,j2,farJungle;cap.center=&center;
    for(int id=0;id<8;++id)players[id].id=id;
    // S32 pays once per lakeside city, then adds Food to individual lake tiles at Civil Service.
    CvPlot lake;lake.water=lake.lake=true;
    cap.lakeNeighbors=2;second.lakeNeighbors=foreign.lakeNeighbors=1;
    pick(0,Lake);
    assert(CityYield(cap,YIELD_FOOD)==2 && CityYield(second,YIELD_FOOD)==2 && EmpireHappiness(p)==2);
    assert(!CityYield(third,YIELD_FOOD) && !CityYield(foreign,YIELD_FOOD));
    assert(!PlotYield(lake,0,NO_FEATURE,NO_IMPROVEMENT,YIELD_FOOD));
    p.civil=players[1].civil=true;
    assert(PlotYield(lake,0,NO_FEATURE,NO_IMPROVEMENT,YIELD_FOOD)==1);
    assert(!PlotYield(lake,1,NO_FEATURE,NO_IMPROVEMENT,YIELD_FOOD));
    lake.lake=false;
    assert(!PlotYield(lake,0,NO_FEATURE,NO_IMPROVEMENT,YIELD_FOOD));
    assert(CityYield(cap,YIELD_FOOD)==2 && EmpireHappiness(p)==2);
    p.civil=players[1].civil=false;owned.clear();
    assert(!Eligible(p,Museum) && !Eligible(p,Concerts) && Eligible(p,Missionary));
    cap.religion.majority=0;assert(!Eligible(p,Missionary));cap.religion.majority=2;
    cap.data.present.insert(type("TEST_ARTIFACT"));assert(Eligible(p,Museum));
    assert(!Eligible(p,Boats));second.coastal=true;assert(Eligible(p,Boats) && Eligible(p,Merchant));
    assert(!Eligible(p,Banana));p.banana=true;assert(Eligible(p,Banana));
    assert(!Eligible(p,Oasis));p.oasis=true;assert(Eligible(p,Oasis));
    assert(Eligible(p,Repair));p.policy.policies.insert(type("POLICY_CITIZENSHIP"));assert(!Eligible(p,Repair));p.policy.policies.clear();
    cap.data.present.insert(type("BUILDING_PYRAMID"));assert(!Eligible(p,Repair));
    GC.game.noBarb=true;assert(!Eligible(p,Camp));GC.game.noBarb=false;
    farJungle.feat=type("FEATURE_JUNGLE");farJungle.purchaseOwner=0;farJungle.purchaseID=cap.id;GC.map.tile={&farJungle};
    assert(!Eligible(p,Jungle));p.edu=true;assert(Eligible(p,Jungle));farJungle.owner=1;assert(!Eligible(p,Jungle));
    pick(0,Notes);cap.buildings.insert("BUILDINGCLASS_MONUMENT");
    assert(PalaceYield(cap,YIELD_CULTURE)==1 && !CityYield(cap,YIELD_CULTURE) && CityYield(cap,YIELD_SCIENCE)==1);
    cap.buildings.clear();
    pick(0,Granary);cap.buildings.insert("BUILDINGCLASS_GRANARY");
    assert(CityYield(cap,YIELD_FOOD)==1 && CityYield(cap,YIELD_FAITH)==1);cap.religion.majority=0;assert(!CityYield(cap,YIELD_FOOD));cap.religion.majority=2;
    pick(0,Seats);cap.buildings.insert("BUILDINGCLASS_LIBRARY");assert(!CityYield(cap,YIELD_SCIENCE));
    cap.citizens.jobs[type("SPECIALIST_ENGINEER")]=2;assert(CityYield(cap,YIELD_SCIENCE)==2);
    const int production=CityYield(cap,YIELD_PRODUCTION);pick(0,Scouts);cap.adjacency[type("FEATURE_FOREST")]=2;
    cap.unimproved[type("FEATURE_FOREST")]=1;assert(CityYield(cap,YIELD_PRODUCTION)==production && !CenterYield(cap,YIELD_PRODUCTION));
    cap.unimproved[type("FEATURE_FOREST")]=2;assert(CityYield(cap,YIELD_PRODUCTION)==production && CenterYield(cap,YIELD_PRODUCTION)==2);
    cap.adjacency.clear();cap.unimproved.clear();
    const int science=CityYield(cap,YIELD_SCIENCE);pick(0,Lighthouse);cap.light=true; // S50 and a Lighthouse.
    cap.coastal=true;assert(CityYield(cap,YIELD_SCIENCE)==science+1);
    cap.coastal=false;assert(CityYield(cap,YIELD_SCIENCE)==science);
    cap.light=false;
    pick(0,Guilds);cap.citizens.guild[type("BUILDING_MUSICIANS_GUILD")]=2;
    assert(CityYield(cap,YIELD_FOOD)==5 && CityYield(cap,YIELD_CULTURE)==4 && LocalHappiness(cap)==2);
    pick(0,Workshop);assert(CityYield(cap,YIELD_GOLD)==6);
    pick(0,Temples);cap.buildings.insert("BUILDINGCLASS_TEMPLE");cap.religion.followers=19;assert(CityYield(cap,YIELD_SCIENCE)==8);
    pick(0,Roads);p.roads={second.id,third.id};assert(PalaceYield(cap,YIELD_PRODUCTION)==1 && CityYield(cap,YIELD_PRODUCTION)==2 && CityYield(second,YIELD_FOOD)==1);
    pick(0,Polar);held(0,Polar)->aux=1;p.era=3;cap.adjacency[type("TERRAIN_SNOW")]=1;cap.adjacency[type("TERRAIN_TUNDRA")]=2;
    assert(CityYield(cap,YIELD_SCIENCE)==8 && CenterYield(cap,YIELD_SCIENCE)==10); // (+3+2*2) snow + (+1+2) tundra, plus the library and temple.
    pick(0,Jungle);j1.feat=j2.feat=type("FEATURE_JUNGLE");j1.working=&cap;j2.working=&second;
    for(int yield : {YIELD_FOOD,YIELD_SCIENCE})
        assert(!PlotYield(j1,0,j1.feat,-1,yield));
    cap.buildings.insert("BUILDINGCLASS_UNIVERSITY");
    for(int yield : {YIELD_FOOD,YIELD_SCIENCE}) {
        assert(PlotYield(j1,0,j1.feat,-1,yield)==1 && !PlotYield(j2,0,j2.feat,-1,yield));
        assert(!PlotYield(j1,0,NO_FEATURE,-1,yield) && !PlotYield(j1,1,j1.feat,-1,yield));
    }
    j2.working=&cap;GC.map.tile={&j1,&j2};cap.citizens.worked={&j1,&j2};
    for(int yield : {YIELD_FOOD,YIELD_SCIENCE})
        assert(PlotYield(j1,0,j1.feat,-1,yield)+PlotYield(j2,0,j2.feat,-1,yield)==2);
    assert(!PlotYield(j1,0,j1.feat,-1,YIELD_PRODUCTION) && CityYield(cap,YIELD_SCIENCE)==8);
    assert(CityYield(cap,YIELD_PRODUCTION)==2 && !eligibleSite(p,j1,Jungle));
    owned.clear();pick(0,Winds);pick(0,Business);
    assert(TradeRange(p,DOMAIN_SEA,20)==25 && TradeRange(p,DOMAIN_LAND,20)==20);
    GC.game.trade.m_aTradeConnections={{0,0,cap.position,0,second.position,0,DOMAIN_SEA},{1,0,foreign.position,0,cap.position,0,DOMAIN_SEA}};
    assert(CityYield(cap,YIELD_GOLD)==4 && CityYield(cap,YIELD_SCIENCE)==2 && tradeYield(cap,-1,true)==2);
    GC.game.trade.m_aTradeConnections.push_back(GC.game.trade.m_aTradeConnections[1]);
    assert(CityYield(cap,YIELD_GOLD)==7 && CityYield(cap,YIELD_CULTURE)==4 && tradeYield(cap,-1,true)==4);
    pick(0,Neighbors);p.diplomacy.friends.insert(1);assert(PalaceYield(cap,YIELD_GOLD)==2 && CityYield(cap,YIELD_GOLD)==7 && !CityYield(second,YIELD_GOLD));
    p.diplomacy.friends.insert(2);p.diplomacy.friends.insert(3);
    assert(PalaceYield(cap,YIELD_GOLD)==4 && CityYield(cap,YIELD_GOLD)==7);
    // S48: +2 Culture per Great Work of Music and per Musician, besides the guild.
    cap.data.music=2;cap.citizens.jobs[type("SPECIALIST_MUSICIAN")]=1;const int culture=CityYield(cap,YIELD_CULTURE);
    pick(0,Concerts);assert(CityYield(cap,YIELD_CULTURE)==culture+6);
    cap.buildings.insert("BUILDINGCLASS_MUSICIANS_GUILD");assert(CityYield(cap,YIELD_CULTURE)==culture+8);
}

