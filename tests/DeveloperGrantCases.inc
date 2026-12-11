struct GrantRules : chm::Rules {
    int prize;
    explicit GrantRules(int n):prize(n) {}
    int randomBelow(int,int bound) {assert(bound==6);return prize-1;}
    bool eligible(int,int) const {return false;} // An ordinary deal cannot draw this pool.
};

static bool directGrant(CvPlayer& p,int card,int round,GrantRules& rules) {
    chm::Draft& draft=GC.game.engine.draft();
    if(!draft.devGrant(p.GetID(),card,round,GC.game.turn,rules)) return false;
    const chm::Event& grant=draft.history().back();
    assert(grant.action==chm::DevGrant && grant.player==p.GetID() && grant.card==card);
    grantLockedReward(p,card,round,grant.prize);
    return true;
}

static void allDeveloperGrants() {
    for(int stage=0;stage<3;++stage) {
        reset();
        CvPlayer& p=players[0];
        GC.game.noNukes=true;
        chm::Draft& draft=GC.game.engine.draft();
        GrantRules rules(stage+1);
        size_t available=0;
        for(int id=1;id<=91;++id) {
            if(!rules.roundMask(id)) {
                assert(!directGrant(p,id,(stage==0?1:stage==1?5:8),rules) && !draft.owns(p.id,id));
                continue;
            }
            ++available;
            assert(directGrant(p,id,(stage==0?1:stage==1?5:8),rules) && draft.owns(p.id,id));
            if(id!=11) assert(GC.game.effects.Find(p.id,id)->stage==(stage==0?0:stage==1?4:7));
            assert(!directGrant(p,id,(stage==0?1:stage==1?5:8),rules) && !draft.owns(1,id));
        }
        assert(p.getNumCities()==0 && p.units.empty());
        assert(GC.game.effects.owned.size()==available && draft.history().size()==available && !draft.seat(p.id));
        assert(!ChmNuclear::EarlyManhattan(p,type("PROJECT_MANHATTAN_PROJECT")));
        assert(ChmSpecials::Detail(0,56,0)==rules.prize);
        assert(!CanUse(p,34,8192,0) && !CanUse(p,4,1,0));
        std::vector<int> save;
        draft.encode(save);draft.reset();assert(draft.decode(save));reload();
        assert(draft.owns(p.id,34) && !directGrant(p,34,1,rules));
        CvCity& capital=found(p,8192,10);
        assert(Remaining(p,34)==1 && Use(p,34,capital.GetID(),0));
        assert(Use(p,90,capital.GetID(),0) && !Use(p,34,capital.GetID(),0));
        int combatType=type("UNIT_DEV_TEST_INFANTRY");
        GC.unitInfo[combatType].combat=10;
        CvUnit* soldier=p.initUnit(combatType,11,0,0,0,true);
        assert(Use(p,4,soldier->GetID(),0) && Use(p,10,soldier->GetID(),0));
        assert(!Use(p,4,soldier->GetID(),0) && !Use(p,10,soldier->GetID(),0));
        assert(Remaining(p,34)==0 && ChmSpecials::Detail(0,90,0)==capital.GetID());
        assert(!ChmSpecials::Detail(0,56,2));
        assert(Remaining(p,56)==0 && !GC.game.effects.Find(1,56));
    }
    std::cout<<"Passed: "<<91<<" active/retired grant decisions in each stage at turn zero with no city, disabled nuclear weapons, "
                "save/load, duplicate protection and concurrent city/unit actives.\n";
}

static void independentPandoraPrize() {
    for(int prize=1;prize<=6;++prize) {
        reset();
        CvPlayer& p=players[0];
        chm::Draft& draft=GC.game.engine.draft();
        const int promised=prize%6+1;
        Offers regular(56,1,promised);
        draft.openTurn(0,std::vector<int>(1,0),regular);
        const chm::Seat& seat=*draft.seat(0);
        int slot=0;
        while(slot<3 && seat.slots[slot].card!=56) ++slot;
        assert(slot<3 && seat.slots[slot].prize==promised);
        GrantRules grant(prize);
        assert(directGrant(p,56,8,grant) && !seat.locked && seat.slots[slot].prize==promised);
        assert(ChmSpecials::Detail(0,56,0)==prize && GC.game.effects.Find(0,56)->stage==7);
        assert(p.culture==(prize==4 ? Value(56,"Culture",7) : 0) && p.faith==(prize==5 ? Value(56,"Faith",7) : 0) &&
               p.overflow==(prize==6 ? Value(56,"Science",7) : 0));
        CvCity& city=found(p,8192,10);
        assert(p.treasury.gold==(prize==1 ? Value(56,"Gold",7) : 0));
        assert(city.food==(prize==3 ? Value(56,"Food",7) : 0));
        assert(city.overflowProd==(prize==2 ? 100*Value(56,"Production",7) : 0));
    }
}
