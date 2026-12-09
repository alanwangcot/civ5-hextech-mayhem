static void reloadRewardCounters(CvPlayer& player) {
    FDataStream saved;
    player.writeRewardCounters(saved);
    const int owned=player.policiesOwned;
    player.m_iNumGoldenAges=player.m_iGoldenAgeTurns=player.m_iGoldenAgeProgressMeter=-1;
    player.m_iNumFreePolicies=player.m_iNumFreePoliciesEver=player.m_iNumFreeTenets=-1;
    player.m_iGreatPeopleCreated=player.m_iGreatGeneralsThresholdModifier=player.m_iScientistsFromFaith=player.m_iNumProphetsSpawned=-1;
    std::fill(player.m_aiChmBirths,player.m_aiChmBirths+3,-1);
    player.readRewardCounters(saved);
    assert(saved.cursor==saved.data.size() && player.policiesOwned==owned);
    reload(); // CHM's per-card start-or-extension record shares the same save.
}

static void giftedRewardThresholds() {
    reset();
    CvPlayer& player=players[0];
    CvPlayer& other=players[1];
    found(player,1,10);
    found(other,1,20);
    player.m_iGoldenAgeProgressMeter=146;
    assert(goldenThreshold(player)==335 && goldenThreshold(other)==335);
    pick(player,37,1);
    assert(player.GetNumGoldenAges()==1 && player.getGoldenAgeTurns()==8 && goldenThreshold(player)==335);
    reloadRewardCounters(player);
    pick(player,72,1); // Extension while G07 is active.
    assert(player.GetNumGoldenAges()==1 && player.getGoldenAgeTurns()==20 && goldenThreshold(player)==335);
    player.changeGoldenAgeTurns(-20);
    player.changeGoldenAgeTurns(8); // Vanilla start; normal cost progression resumes.
    assert(player.GetNumGoldenAges()==2 && goldenThreshold(player)==500 && player.m_iGoldenAgeProgressMeter==146);
    assert(other.GetNumGoldenAges()==0 && goldenThreshold(other)==335);

    reset();
    found(player,1,10);
    pick(player,72,1);
    assert(player.getGoldenAgeTurns()==12);
    player.changeGoldenAgeTurns(-12);
    pick(player,37,1); // Both cards started a separate age.
    reloadRewardCounters(player);
    assert(player.GetNumGoldenAges()==2 && ChmCities::GiftedGoldenAgeStarts(0)==2 && goldenThreshold(player)==335);
    player.changeGoldenAgeTurns(-12);
    player.changeGoldenAgeTurns(8);
    assert(player.GetNumGoldenAges()==3 && goldenThreshold(player)==500);

    player.policiesOwned=3; // Three normally acquired policies, no cost-changing policy in the fixture.
    assert(policyThreshold(player)==70);
    pick(player,67,2);
    assert(player.GetNumFreePolicies()==2 && player.GetNumFreePoliciesEver()==2 && policyThreshold(player)==70);
    player.redeemPolicy(false);
    assert(player.GetNumFreePolicies()==1 && player.policiesOwned==4 && policyThreshold(player)==70);
    OnEraEntered(0); // P07 recurring award.
    assert(player.GetNumFreePolicies()==2 && player.GetNumFreePoliciesEver()==3 && policyThreshold(player)==70);
    reloadRewardCounters(player);
    player.redeemPolicy(true);
    player.redeemPolicy(false);
    pick(player,90,2);
    assert(player.GetNumFreePolicies()==1 && player.GetNumFreePoliciesEver()==4 && policyThreshold(player)==70);
    player.SetNumFreeTenets(1,true); // Native free ideology tenet takes precedence.
    player.redeemPolicy(true);
    assert(player.GetNumFreeTenets()==0 && player.GetNumFreePolicies()==1 && policyThreshold(player)==70);
    reloadRewardCounters(player);
    player.redeemPolicy(true);
    assert(player.GetNumFreePolicies()==0 && player.policiesOwned==8 && policyThreshold(player)==70);
    player.redeemPolicy(false); // Buy the next policy normally.
    assert(policyThreshold(player)==115);

    reset();
    const int infantry=stockArmy(player);
    found(player,1,6);
    auto costs=[&]() {
        return std::vector<int>{
            specialistThreshold(type("UNITCLASS_SCIENTIST"),player,0,0,0),
            specialistThreshold(type("UNITCLASS_ENGINEER"),player,0,0,0),
            specialistThreshold(type("UNITCLASS_MERCHANT"),player,0,0,0),
            specialistThreshold(type("UNITCLASS_WRITER"),player,0,0,0),
            specialistThreshold(type("UNITCLASS_ARTIST"),player,0,0,0),
            specialistThreshold(type("UNITCLASS_MUSICIAN"),player,0,0,0),
            generalThreshold(player.m_iGreatGeneralsThresholdModifier),
            GetFaithGreatPersonNumber(1+player.m_iScientistsFromFaith)*67/100,
            GetFaithGreatProphetNumber(1+player.m_iNumProphetsSpawned)*67/100};
    };
    // Stock player save v16 has a single historical count. No category can
    // recover its individual history, so keep every current threshold on load.
    FDataStream legacy;
    legacy << 2;
    player.readSpecialistCounts(legacy,16);
    assert(legacy.cursor==legacy.data.size());
    assert(costs()==std::vector<int>({201,201,201,67,67,67,200,670,134}));
    player.IncrementChmBirthCount(type("UNITCLASS_ENGINEER"));
    assert(costs()==std::vector<int>({201,268,201,67,67,67,200,670,134}));
    FDataStream fresh;
    fresh << 0 << 0 << 0 << 0;
    player.readSpecialistCounts(fresh,17);
    assert(fresh.cursor==fresh.data.size());
    const auto before=costs();
    assert(before==std::vector<int>({67,67,67,67,67,67,200,670,134}));
    for(int card : {65,66,69,83,84}) pick(player,card,0);
    std::map<int,int> delivered;
    for(const auto& item : player.units) ++delivered[item.second.type];
    assert(delivered[type("UNITCLASS_SCIENTIST")]==2 && delivered[type("UNITCLASS_ENGINEER")]==2 &&
           delivered[type("UNITCLASS_PROPHET")]==1 && delivered[type("UNIT_MONGOLIAN_KHAN")]==1 && delivered[ChmUnits::ArmyTroop(player,0)]==2);
    assert(costs()==before);
    reloadRewardCounters(player);
    assert(costs()==before);
    player.IncrementChmBirthCount(type("UNITCLASS_SCIENTIST"));
    assert(costs()==std::vector<int>({134,67,67,67,67,67,200,670,134}));
    player.IncrementChmBirthCount(type("UNITCLASS_ENGINEER"));
    assert(costs()==std::vector<int>({134,134,67,67,67,67,200,670,134}));
    player.IncrementChmBirthCount(type("UNITCLASS_MERCHANT"));
    assert(costs()==std::vector<int>({134,134,134,67,67,67,200,670,134}));
    player.ChangeNumProphetsSpawned(1);
    player.incrementScientistsFromFaith();
    player.changeGreatGeneralsThresholdModifier(100); // First general adds 50 to the player and 50 to their team.
    assert(costs()==std::vector<int>({134,134,134,67,67,67,400,1005,201}));
    reloadRewardCounters(player);
    assert(costs()==std::vector<int>({134,134,134,67,67,67,400,1005,201}));

    reset();
    stockArmy(player);
    found(player,1,6);
    pick(player,79,0);
    auto& hunter=player.units.at(1);
    CvUnit* barb=players[1].initUnit(infantry,20,0,0,0,true);
    barb->barbarian=true;
    ChmEconomy::OnKill(hunter,*barb);
    assert(ChmEconomy::FreePromotion(hunter,false) && xpThreshold(hunter)==10);
    spendPromotion(hunter);
    assert(!ChmEconomy::FreePromotion(hunter,false) && xpThreshold(hunter)==10);
    pick(player,15,1);
    assert(Use(player,15,hunter.id,0) && hunter.xp==15 && xpThreshold(hunter)==10);
    spendPromotion(hunter);
    assert(xpThreshold(hunter)==30);
    std::cout<<"Passed: SDK Quick happiness threshold 335 across gifted starts/extensions; next natural age 500. "
                "Four gifted policies/tenets and native tenet priority keep culture at 70; next paid count 115. "
                "Eight deployed units preserve independent specialist costs, artistic, general, faith and prophet thresholds.\n";
}
