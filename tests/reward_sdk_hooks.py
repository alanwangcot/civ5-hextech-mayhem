"""Exercise BNW's reward counters and threshold formulas on one unmodified Quick-speed city."""
import re


def write_reward_hooks(staged, sdk, scratch):
    def source(file):
        path = staged / file
        return (path if path.exists() else sdk / file).read_text(encoding="latin-1")

    def method(file, signature):
        data = source(file)
        at = data.index(signature)
        return data[at:data.index("\n}", at) + 2]

    def body(file, signature):
        return method(file, signature).split("{", 1)[1].rsplit("}", 1)[0]

    def segment(data, start, end):
        return data[data.index(start):data.index(end, data.index(start))]

    fields = ["m_iGoldenAgeProgressMeter", "m_iNumGoldenAges", "m_iGoldenAgeTurns",
              "m_iNumFreePolicies", "m_iNumFreePoliciesEver", "m_iNumFreeTenets", "m_iGreatPeopleCreated",
              "m_iGreatGeneralsThresholdModifier", "m_iScientistsFromFaith"]
    player = source("CvPlayer.cpp")
    accounting = []
    accounting.extend(["int m_aiChmBirths[3] = {};",
                       method("CvPlayer.cpp","static int ChmBirthIndex(").replace("GC.getInfoTypeForString","rewardClass"),
                       method("CvPlayer.cpp","int CvPlayer::GetChmBirthCount(").replace("CvPlayer::","")
                           .replace("GC.getInfoTypeForString","rewardClass")
                           .replace("GetReligions()->GetNumProphetsSpawned()","m_iNumProphetsSpawned")
                           .replace("getGreatPeopleCreated()","m_iGreatPeopleCreated"),
                       method("CvPlayer.cpp","void CvPlayer::IncrementChmBirthCount(").replace("CvPlayer::","")])
    load_births = segment(player, "kStream >> m_iGreatPeopleCreated;", "kStream >> m_iGreatGeneralsCreated;")
    accounting.append("void readSpecialistCounts(FDataStream& kStream,int uiVersion) {"+load_births+"}")
    for op, action in (("<<", "write"), (">>", "read")):
        rows = re.findall(r"kStream " + op + r" (\w+);", player)
        assert all(rows.count(f) == 1 for f in fields)
        prophet = f"kStream {op} m_iNumProphetsSpawned;"
        assert prophet in method("CvReligionClasses.cpp","void CvPlayerReligions::"+action.capitalize()+"(")
        accounting.append(f"void {action}RewardCounters(FDataStream& kStream) {{\n"
                          + "\n".join(f"kStream {op} {f};" for f in rows if f in fields) + f"\nfor (int i=0;i<3;++i) kStream {op} m_aiChmBirths[i];\n"+prophet+"\n}")
    for signature in ("void CvPlayer::SetNumFreePolicies(", "void CvPlayer::SetNumFreeTenets(",
                      "void CvPlayer::incrementGreatPeopleCreated(", "void CvPlayer::incrementScientistsFromFaith(",
                      "void CvPlayer::changeGreatGeneralsThresholdModifier("):
        accounting.append(method("CvPlayer.cpp", signature).replace("CvPlayer::", ""))
    accounting.append(method("CvReligionClasses.cpp","void CvPlayerReligions::ChangeNumProphetsSpawned(")
                      .replace("CvPlayerReligions::", ""))

    ages = method("CvPlayer.cpp", "void CvPlayer::changeGoldenAgeTurns(")
    # Only the map, notification and graphics callbacks are omitted.
    delta = segment(ages, "bOldGoldenAge = isGoldenAge();", "CvAssert(")
    count = segment(ages, "if(isGoldenAge())", "locString =")
    accounting.append("void changeGoldenAgeTurns(int iChange) {bool bOldGoldenAge; if(iChange!=0) {\n"
                      + delta + "if(bOldGoldenAge!=isGoldenAge()) {\n" + count + "\n}}}}")
    base_length = body("CvGame.cpp", "int CvGame::goldenAgeLength(")
    accounting.append("int baseGoldenAgeLength() const {"
                      + base_length.replace("GC.getGOLDEN_AGE_LENGTH()", "10")
                      .replace("getGameSpeedInfo().getGoldenAgePercent()", "80") + "}")
    length = body("CvPlayer.cpp","int CvPlayer::getGoldenAgeLength(")
    accounting.append("int getGoldenAgeLength() const {" + length.replace("GC.getGame().goldenAgeLength()", "baseGoldenAgeLength()")
                      .replace("getGoldenAgeModifier()", "gaModifier").replace("GetPlayerTraits()->GetGoldenAgeDurationModifier()", "0") + "}")
    opener = method("CvPolicyClasses.cpp", "void CvPlayerPolicies::DoUnlockPolicyBranch(")
    accounting.append("void redeemOpener() {\n"
                      + segment(opener, "if(GetPlayer()->GetNumFreePolicies() == 0)", "// Update cost")
                        .replace("GetPlayer()", "this")
                      + "++policiesOwned;\n}")
    adopt = method("CvPlayer.cpp", "void CvPlayer::doAdoptPolicy(")
    accounting.append("void redeemPolicy(bool bTenet) {\n"
                      + segment(adopt, "if (bTenet && GetNumFreeTenets()", "setHasPolicy(ePolicy, true);")
                      + "++policiesOwned;\n}")
    accounting.append("int policiesOwned=0; void ChangeNumFreeTenets(int n,bool count) "
                      "{SetNumFreeTenets(GetNumFreeTenets()+n,count);}")
    (scratch / "StagedRewardAccounting.inc").write_text("\n".join(accounting), encoding="utf-8")

    # Supply input data from the shipping Quick speed, ancient start, one city and
    # no modifiers. The actual BNW integer rounding and order of operations remain.
    settings = {
        "GC.getGOLDEN_AGE_BASE_THRESHOLD_HAPPINESS()":"500", "GC.getGOLDEN_AGE_EACH_GA_ADDITIONAL_HAPPINESS()":"250",
        "GC.getGOLDEN_AGE_THRESHOLD_CITY_MULTIPLIER()":"0.01", "GC.getGOLDEN_AGE_VISIBLE_THRESHOLD_DIVISOR()":"5",
        "GC.getBASE_POLICY_COST()":"25", "GC.getPOLICY_COST_INCREASE_TO_BE_EXPONENTED()":"3",
        "GC.getPOLICY_COST_EXPONENT()":"2.01", "GC.getPOLICY_COST_VISIBLE_DIVISOR()":"5",
        "GC.getGame().getGameSpeedInfo().getCulturePercent()":"67", "GC.getGame().getGameSpeedInfo().getGreatPeoplePercent()":"67",
        "GC.getGame().getGameSpeedInfo().getTrainPercent()":"67", "GC.getGame().getStartEraInfo().getGreatPeoplePercent()":"100",
        "GC.getMap().getWorldInfo().GetNumCitiesPolicyCostMod()":"10", "GC.getGREAT_GENERALS_THRESHOLD()":"200",
        "GC.getGREAT_PERSON_THRESHOLD_BASE()":"100", "GC.getGREAT_PERSON_THRESHOLD_INCREASE()":"100",
        "GC.getRELIGION_MIN_FAITH_FIRST_PROPHET()":"200", "GC.getRELIGION_FAITH_DELTA_NEXT_PROPHET()":"100",
        "GC.getRELIGION_MIN_FAITH_FIRST_GREAT_PERSON()":"1000", "GC.getRELIGION_FAITH_DELTA_NEXT_GREAT_PERSON()":"500",
    }
    ga = body("CvPlayer.cpp","int CvPlayer::GetGoldenAgeProgressThreshold(")
    policy = body("CvPolicyClasses.cpp","int CvPlayerPolicies::GetNextPolicyCost(")
    specialist = body("CvCityCitizens.cpp","int CvCityCitizens::GetSpecialistUpgradeThreshold(")
    general = body("CvPlayer.cpp","int CvPlayer::greatGeneralThreshold(")
    counters = {"GetChmBirthCount(eUnitClass)":"p.GetChmBirthCount(eUnitClass)", "getGreatWritersCreated()":"writers",
                "getGreatArtistsCreated()":"artists", "getGreatMusiciansCreated()":"musicians"}
    for getter, arg in counters.items():
        specialist = specialist.replace("GET_PLAYER(GetCity()->getOwner())."+getter,arg)
    policy = policy.replace("m_pPlayer->", "p.")
    formulas = ("static int goldenThreshold(CvPlayer& p) {" + ga.replace("GetNumGoldenAges()", "p.GetNumGoldenAges()")
                .replace("GetID()", "p.GetID()").replace("getNumCities()", "p.getNumCities()").replace("GetGoldenAgeMeterMod()", "0") + "}\n"
                + "static int policyThreshold(CvPlayer& p) {" + policy.replace("GetNumPoliciesOwned()", "p.policiesOwned")
                .replace("p.GetNumCitiesPolicyCostDiscount()", "0").replace("p.GetMaxEffectiveCities()", "p.getNumCities()")
                .replace("p.getPolicyCostModifier()", "0").replace("p.getHandicapInfo().getPolicyPercent()", "100") + "}\n"
                + "static int specialistThreshold(int eUnitClass,const CvPlayer& p,int writers,int artists,int musicians) {"
                + specialist.replace(', true)', ')') + "}\n"
                + "static int generalThreshold(int modifier) {" + general.replace("getGreatGeneralsThresholdModifier()", "modifier") + "}\n")
    for sig in ("GetFaithGreatPersonNumber", "GetFaithGreatProphetNumber"):
        formulas += "static int "+sig+"(int iNum) {"+body("CvReligionClasses.cpp","int CvGameReligions::"+sig+"(")+"}\n"
    xp = body("CvUnit.cpp","int CvUnit::experienceNeeded(")
    formulas += ("static int xpThreshold(CvUnit& u) {" + xp.replace("VALIDATE_OBJECT", "")
                 .replace("getLevel()", "u.getLevel()").replace("GC.getEXPERIENCE_PER_LEVEL()", "10")
                 .replace("GET_PLAYER(getOwner()).getLevelExperienceModifier()", "0") + "}\n")
    promote = method("CvUnit.cpp","void CvUnit::promote(")
    level = segment(promote, "if(!pkPromotionInfo->IsLeader()", "// Insta-Heal:")
    formulas += ("static void spendPromotion(CvUnit& unit) {" + level.replace("pkPromotionInfo->IsLeader()", "false")
                 .replace("pkPromotionInfo->IsInstaHeal()", "false").replace("*this", "unit")
                 .replace("changeLevel(1)", "unit.setLevel(unit.getLevel()+1)") + "}\n")
    for name, value in settings.items():
        formulas = formulas.replace(name, value)
    (scratch / "StagedRewardThresholds.inc").write_text(formulas, encoding="utf-8")

    # The allocation path used by CHM is common to every unit class, including
    # a civilian (and the previous owner's name generation) before deployment.
    alloc = method("CvPlayer.cpp", "CvUnit* CvPlayer::initUnit(")
    unit_init = method("CvUnit.cpp", "void CvUnit::init(")
    setup = method("CvUnit.cpp", "void CvUnit::initWithNameOffset(")
    assert "pUnit->init(" in alloc and "initWithNameOffset(" in unit_init
    assert not re.search(r"increment\w+(?:Created|FromFaith)\(|ChangeNumProphetsSpawned|createGreatGeneral|"
                         r"changeGreatGeneralsThresholdModifier", alloc+unit_init+setup)
    natal = method("CvCityCitizens.cpp", "void CvCityCitizens::DoSpawnGreatPerson(")
    assert "int chmCard = 0" in source("CvCityCitizens.h")
    assert natal.index("kPlayer.initUnit(") < natal.index("if(chmCard)") < natal.index(
        "ChmEffects::ReportReward(kPlayer,chmCard,ChmEffects::RewardUnit,1,newUnit->getUnitType())"
    ) < natal.index("else if(GET_PLAYER(GetOwner()).GetNotifications())")
    assert natal.index("kPlayer.initUnit(") < natal.index("if(bIncrementCount && !bCountAsProphet)")
    assert "IncrementChmBirthCount(newUnit->getUnitClassType())" in natal and "ChangeNumProphetsSpawned(1)" in natal
    assert "incrementGreatWritersCreated()" in natal and "incrementGreatArtistsCreated()" in natal
    general_birth = method("CvPlayer.cpp", "void CvPlayer::createGreatGeneral(")
    assert "incrementGreatGeneralsCreated()" in general_birth and "changeGreatGeneralsThresholdModifier(" in general_birth
    purchase = method("CvCity.cpp", "void CvCity::Purchase(")
    for category in ("Scientists","Engineers","Generals","Writers","Artists","Musicians"):
        assert "increment"+category+"FromFaith()" in purchase
    assert "ChangeNumProphetsSpawned(1)" in purchase
    xp = method("CvUnit.cpp", "void CvUnit::changeExperience(")
    assert "bFromCombat = false" in source("CvUnit.h")
    assert xp.index("if(bFromCombat)") < xp.index("if(bUpdateGlobal)") < xp.index("kPlayer.changeCombatExperience(")
