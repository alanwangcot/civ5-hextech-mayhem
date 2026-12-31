"""Exercise the patched attack gates and damage paths using a local, read-only BNW SDK."""

from pathlib import Path
import runpy
import shutil

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "CvGameCoreDLL_Expansion2"


def write_unit_hooks(sdk, scratch):
    project = scratch / "sdk" / PROJECT
    (project / "Lua").mkdir(parents=True)
    name = PROJECT + ".vs2013.vcxproj"
    shutil.copyfile(sdk / PROJECT / name, project / name)
    runpy.run_path(str(ROOT / "native/integration/apply_sdk.py"))["apply"](sdk, project.parent)
    runpy.run_path(str(ROOT / "tests/reward_sdk_hooks.py"))["write_reward_hooks"](project,sdk/PROJECT,scratch)

    def method(path, signature):
        src = (project / path).read_text(encoding="latin-1")
        start = src.index(signature)
        return src[start:src.index("\n}", start) + 2] + "\n"

    assert method("CvCity.cpp", "int CvCity::CreateUnit(").count("ChmUnits::OnTrainedOrPurchased(*pUnit);")==1
    assert method("CvCity.cpp", "void CvCity::Purchase(").count("CreateUnit(eUnitType)")==2
    # P56 must use the same per-player class replacement for training,
    # purchases, unit upgrades and the city's obsolescence checks.
    assert "ChmHeritage::ReplaceUnit(*this,eThisPlayersUnitType)" in method("CvPlayer.cpp", "bool CvPlayer::canTrain(")
    upgrade = method("CvUnit.cpp", "UnitTypes CvUnit::GetUpgradeUnitType()")
    assert upgrade.index("ChmHeritage::ReplaceUnit(GET_PLAYER(getOwner()),eUpgradeUnitType)") < upgrade.index("CanHaveUpgrade")
    assert "ChmHeritage::ReplaceUnit(GET_PLAYER(getOwner()),thisCiv.getCivilizationUnits(iI))" in method(
        "CvCity.cpp", "UnitTypes CvCity::allUpgradesAvailable(")

    # Run the full BNW location and river-trade methods, including the G40
    # Floating Gardens checks that apply before the native location rule.
    cities = (project / "expansion/SilverGoldCities.cpp").read_text(encoding="utf-8")
    expansion = (project / "expansion/ChmSilverGold.cpp").read_text(encoding="utf-8")
    adjacent = expansion[expansion.index("int adjacent("):expansion.index("void grantProduction(")]
    gardens = cities[cities.index("static bool floatingGardensSite("):cities.index("bool BuildingPrerequisite(")]
    location = method("CvCity.cpp", "bool CvCity::isValidBuildingLocation(")
    river = method("CvTradeClasses.cpp", "int CvPlayerTrade::GetTradeConnectionRiverValueModifierTimes100(")
    (scratch / "StagedSites.inc").write_text(
        "namespace ChmSilverGold {\n" + adjacent + gardens + "\n}\n" + location +
        river.replace("CvPlayerTrade::GetTradeConnectionRiverValueModifierTimes100", "riverTradeModifier"),
        encoding="utf-8")

    trade_commands = ("canMakeTradeRoute(", "canMakeTradeRouteAt(", "makeTradeRoute(", "canChangeTradeUnitHomeCity(")
    canal = (ROOT / "native/engineering/CanalTrade.cpp").read_text(encoding="utf-8")
    capacity = canal[canal.index("static int OpenTradeSlots("):canal.index("void EnforceCanalCapacity(")]
    (scratch / "StagedTradeCommands.inc").write_text(
        "namespace ChmEngineering { using TradeConnectionList = std::vector<TradeConnection>;\n"
        + capacity + "}\n" +
        "\n".join("inline "+method("CvUnit.cpp","bool CvUnit::"+name) for name in trade_commands),
        encoding="utf-8")

    # Execute the real allocation/founding/transfer callback guards, including an
    # acquisition that BNW disbands before the CityCaptureComplete event.
    initialise = method("CvPlayer.cpp", "CvCity* CvPlayer::initCity(")
    settle = method("CvPlayer.cpp", "void CvPlayer::found(")
    acquire = method("CvPlayer.cpp", "void CvPlayer::acquireCity(")
    assert initialise.index("pCity->init(") < initialise.index("ChmEffects::OnCityReady(")
    assert settle.index("CvCity* pCity = initCity(") < settle.index("ChmCities::OnFounded(")
    assert "(!bConquest && !bGift), true);" in acquire
    assert acquire.index("pNewCity->setPopulation(iPopulation);") < acquire.rindex("pNewCity = NULL;") < acquire.index("ChmEffects::OnCityReady(") < acquire.index('"CityCaptureComplete"')
    for name, source, hook in (("Init",initialise,"ChmEffects::OnCityReady("),("Founding",settle,"ChmCities::OnFounded("),
                               ("Transfer",acquire,"ChmEffects::OnCityReady(")):
        line, = [line.strip() for line in source.splitlines() if hook in line]
        (scratch/("Staged"+name+"Hooks.inc")).write_text(line.replace("*this","p").replace("*pCity","city")+"\n")

    # Only the ranged strength tells P76 so. It then counts for defense but not for the attack.
    for sig,ranged in (("int CvUnit::GetMaxAttackStrength(",0),("int CvUnit::GetMaxDefenseStrength(",0),
                       ("int CvUnit::GetMaxRangedCombatStrength(",1)):
        hook,=[line for line in method("CvUnit.cpp",sig).splitlines() if "ChmPoolP::combatBonus(" in line]
        assert hook.count(",NULL,true)")==ranged
    samples = [method("CvUnit.cpp", sig) for sig in (
        "void CvUnit::setMadeAttack(", "bool CvUnit::isOutOfAttacks(", "bool CvUnit::canMoveAfterAttacking(")]
    samples.append(method("Lua/CvLuaUnit.cpp", "int CvLuaUnit::lGetCombatDamage("))
    samples.append(method("CvCity.cpp", "int CvCity::getProductionToYieldModifier("))
    # P11 leaves completion to the same city production check used by Great Engineers.
    production=method("CvCity.cpp","void CvCity::doProduction(")
    start=production.index("if(getProduction() >= getProductionNeeded()")
    (scratch/"StagedFinishOrder.inc").write_text(production[start:production.index("\n\t}",start)],encoding="utf-8")

    # Anchor on Firaxis' vanilla preparation and settlement. This region executes
    # the inserted damage hook with each combatant, even if the hook is removed
    # or attached to the wrong unit (the numeric test then fails).
    melee = method("CvUnitCombat.cpp", "void CvUnitCombat::GenerateMeleeCombatInfo(")
    start = melee.index("if(kAttacker.getDomainType() == DOMAIN_AIR && pkDefender->getDomainType() != DOMAIN_AIR)")
    end = melee.index("// Will both units", start)
    samples.append("static std::pair<int,int> meleeTotals(CvUnit& kAttacker,CvUnit* pkDefender,"
                   "int iAttackerDamageInflicted,int iDefenderDamageInflicted) {\n"
                   + melee[start:end] + "return std::make_pair(iAttackerTotalDamageInflicted,iDefenderTotalDamageInflicted);\n}")

    for function, file, sig in (("rangedFinish", "CvUnit.cpp", "int CvUnit::GetRangeCombatDamage("),
                                ("airFinish", "CvUnit.cpp", "int CvUnit::GetAirCombatDamage("),
                                ("cityFinish", "CvCity.cpp", "int CvCity::rangeCombatDamage(")):
        body = method(file, sig)
        # Feed a specified vanilla damage roll (hundredths of HP) into the same
        # final rounding and recipient modifier used by attack and preview.
        start = body.rindex("iAttackerDamage /= 100;")
        samples.append(f"static int {function}(CvUnit* pDefender,int iAttackerDamage,CvUnit* attacker=nullptr,CvCity* pCity=nullptr) {{\n" + body[start:].replace("this", "attacker"))
    (scratch / "StagedUnitHooks.inc").write_text("\n".join(samples), encoding="utf-8")
    extract = runpy.run_path(str(ROOT/"tests/prismatic/run.py"))["function"]
    combat=(ROOT/"native/poolp/PoolPCombat.cpp").read_text()
    economy=(ROOT/"native/poolp/PoolPEconomy.cpp").read_text()
    pool=[extract(economy,sig) for sig in ("Owned* held(", "bool has(", "int type(", "int speed(", "int key(", "int distance(", "bool national(", "bool worldWonder(", "bool ordinary(", "bool military(", "void growth(", "void credits(", "void policy(", "int imports(", "int researchCost(", "static void firstExpansion(", "int settlerCost(", "void cityUnit(")]
    pool.extend(extract(economy,sig) for sig in ("bool nearbyGeneral(", "void trained(", "int unitProduction("))
    pool.extend(extract(combat,sig) for sig in ("static bool land(", "static bool melee(", "static bool major(", "static bool beside(",
        "static bool seen(", "int honoursBonus(", "int honouredType(", "static void loss(", "void killed(", "static bool honoured(", "void promote(", "void upgrade(",
        "int combatBonus(", "bool doubleFlanking(", "int fortifiedDamage(", "bool noRetaliation(", "int cityDamage(", "void endTurn(", "void experience("))
    events=(ROOT/"native/poolp/PoolPEvents.cpp").read_text()
    pool.extend(extract(events,sig) for sig in ("static bool claimCity(", "int trade(", "bool barracksGuard(", "void refreshGarrisons("))
    pool.extend(extract(economy,sig) for sig in ("void placeWork(", "void builtWonder(", "void razed("))
    yields=(ROOT/"native/poolp/PoolPYields.cpp").read_text()
    pool.extend(extract(economy,sig) for sig in ("bool hasClass(", "bool worked("))
    pool.extend(extract(yields,sig) for sig in ("bool inTopThree(", "int spareLux(", "int barracksCount(",
                                               "static int resources(", "static int countBuilding(", "static int records(",
                                               "static int sinceMoved(", "static int wonderYields(", "int PalaceYield(", "int wealthScience100(", "int cityYield(", "int centerYield(",
                                               "static bool mixedUse(", "static int zoningYield(", "static bool baseYield(", "int plotYield("))
    (scratch/"PoolCombatRules.inc").write_text("\n".join(pool))

    travel = ["inline " + method("CvUnit.cpp", sig) for sig in (
        "int CvUnit::visibilityRange(", "int CvUnit::baseMoves(", "int CvUnit::maxMoves(",
        "void CvUnit::changeExtraMoves(", "void CvUnit::changeExtraNavalMoves(",
        "void CvUnit::changeExtraVisibilityRange(", "void CvUnit::ChangeEmbarkExtraVisibility(")]
    promotion = method("CvUnit.cpp", "void CvUnit::setHasPromotion(")
    start = promotion.index("ChangeCanHeavyChargeCount(")
    end = promotion.index("changeHPHealedIfDefeatEnemy(",start)
    relevant = [line for line in promotion[start:end].splitlines()
                if any(token in line for token in ("chmEmbarkedSight","ChangeEmbarkExtraVisibility(",
                       "changeExtraVisibilityRange(","changeExtraMoves(","changeExtraNavalMoves("))]
    travel.append("inline void CvUnit::applyTravelStats(int eIndex,int iChange,const TravelInfo& thisPromotion) {\n"
                  +"\n".join(relevant)+"\n}")
    disembark = method("CvUnit.cpp", "void CvUnit::disembark(")
    travel.append("inline "+disembark[:disembark.index("auto_ptr<ICvUnit1>")]+ "}")
    transfer = method("CvUnit.cpp", "void CvUnit::convert(")
    owner = "ChmUnits::ApplyOwnerPromotions(*this,pUnit);"
    assert transfer.index("setHasPromotion(ePromotion, bGivePromotion);") < transfer.index(owner) < transfer.index(
        "ChmUnits::OnUpgrade(*pUnit,*this);") < transfer.index("pUnit->kill(true);")
    assert "pGiftUnit->convert(this, false);" in method("CvUnit.cpp","void CvUnit::gift(")
    for init in ("CvUnit* CvPlayer::initUnit(", "CvUnit* CvPlayer::initUnitWithNameOffset("):
        assert "ChmUnits::ApplyOwnerPromotions(*pUnit);" in method("CvPlayer.cpp",init)
    start = transfer.index("if(pUnit->isHasPromotion(ePromotion)")
    end = transfer.index("// New unit gets promotion for free",start)
    moves = transfer[transfer.index("setMoves(pUnit->getMoves());"):transfer.index("setFacingDirection(")]
    upgrade = method("CvUnit.cpp", "CvUnit* CvUnit::DoUpgrade(")
    assert "pNewUnit->convert(this, true);" in upgrade
    ruins = method("CvPlayer.cpp","void CvPlayer::receiveGoody(")
    assert "pNewUnit->convert(pUnit, true);" in ruins[ruins.index("if(kGoodyInfo.isUpgradeUnit())"):]
    exhausted = next(line.strip() for line in upgrade.splitlines() if "pNewUnit->finishMoves();" in line)
    travel.append("inline void CvUnit::copyTravelOnUpgrade(CvUnit* pUnit) {\n"
                  "for(const auto& entry:travelStats){int ePromotion=GC.getInfoTypeForString(entry.first);\n"
                  "auto pkPromotionInfo=&entry.second;bool bGivePromotion=false;\n"+transfer[start:end]+
                  "setHasPromotion(ePromotion,bGivePromotion);}\n"+moves+"CvUnit* pNewUnit=this;\n"+exhausted+"\n}")
    (scratch / "StagedTravelHooks.inc").write_text("\n".join(travel),encoding="utf-8")

    # Run the complete vanilla plot-extra and yield-cache methods. For calculation,
    # feed zero base terrain yield through the staged improvement and extra-yield
    # branches, leaving ownership, pillage, city collection and symbols observable.
    plot_code = ["inline " + method("CvGame.cpp", "int CvGame::getPlotExtraYield("),
                 "inline " + method("CvGame.cpp", "void CvGame::setPlotExtraYield("),
                 "inline " + method("CvPlot.cpp", "bool CvPlot::canHaveResource("),
                 "inline " + method("CvPlot.cpp", "void CvPlot::updateYield(")]
    improvement = method("CvPlot.cpp", "int CvPlot::calculateImprovementYieldChange(")
    start = improvement.index("iYield = pImprovement->GetYieldChange(eYield);")
    plot_code.append("inline int CvPlot::calculateImprovementYieldChange(int eImprovement,int eYield,int) const {\n"
                     "int iYield=0;auto pImprovement=GC.getImprovementInfo(eImprovement);\n"
                     + improvement[start:improvement.index("\n\n",start)] + "\nreturn iYield;\n}")
    calc = method("CvPlot.cpp", "int CvPlot::calculateYield(")
    start = calc.index("if(eImprovement != NO_IMPROVEMENT")
    end = calc.index("iYield += iCultureBoost;",start) + len("iYield += iCultureBoost;")
    extra = next(line for line in calc.splitlines() if "getPlotExtraYield(" in line)
    terrain = next(line for line in calc.splitlines() if "ChmTerrain::PlotYield(" in line)
    terrain = terrain.replace("bDisplay ? getRevealedOwner(GC.getGame().getActiveTeam()) : getOwner()", "getOwner()")
    center = next(line for line in calc.splitlines() if "ChmTerrain::CityCenterYield(" in line)
    center += next(line for line in calc.splitlines() if "ChmPoolP::centerYield(" in line)
    assert "ChmPoolP::refreshGarrisons(*this,pOldPlot,pNewPlot);" in method("CvUnit.cpp", "void CvUnit::setXY(")
    build = method("CvPlot.cpp", "int CvPlot::getYieldWithBuild(")
    for calculation in (calc, build):
        center_start = calculation.index("if(bCity)\n\t{\n\t\tiYield = std::max(iYield, kYield.getMinCity());")
        center_end = calculation.index("\n\t}",center_start)
        for bonus in ("ChmTerrain::CityCenterYield(", "ChmPoolP::centerYield(", "ChmSilverGold::CenterYield(",
                      "ChmPoolSG::CenterYield(", "ChmVoyage::CenterYield("):
            assert calculation[center_start:center_end].count(bonus)==1
        assert "ChmAtlantis::" not in calculation
    # Run the game's proposed feature, improvement and route selection through
    # the same augment calculation used for collection and map display.
    proposed = [build[build.index("bool bIgnoreFeature"):build.index("// Nature yield")],
                build[build.index("ImprovementTypes eImprovement ="):build.index("if(eImprovement != NO_IMPROVEMENT)")],
                build[build.index("RouteTypes eRoute ="):build.index("if(eRoute != NO_ROUTE)")]]
    plot_code.append("inline int CvPlot::projectedTerrainBonus(int eBuild,int eYield) const {\nint iYield=0;\n"
                     + "\n".join(proposed) + "\nreturn iYield;\n}")
    plot_code.append("inline int CvPlot::calculateYield(int eYield) {\n"
                     "int ePlayer=getOwner(),eImprovement=getImprovementType(),iYield=0,m_iX=getX(),m_iY=getY();\n"
                     + "int eRoute=getRouteType();\n" + terrain + "\n" + calc[start:end] + "\n}\n" + extra
                     + "\nif(isCity()) {"+center+"}\nreturn iYield;\n}")
    potential = method("CvPlot.cpp", "bool CvPlot::isPotentialCityWork() const")
    plot_code.append("inline " + potential.replace("{", "{\nconst bool m_bPotentialCityWork = !blocked && !openOcean;",1))
    (scratch / "StagedPlotHooks.inc").write_text("\n".join(plot_code), encoding="utf-8")

    # Run the SDK blockade scan, citizen verification and terrain yield accounting.
    # The fixture allows water work and has no occupying siege units or city UI.
    def citizen(signature):
        return method("CvCityCitizens.cpp", signature).replace("CvCityCitizens::", "")
    can_work = citizen("bool CvCityCitizens::IsCanWork(")
    can_work = can_work[:can_work.index("if(pPlot->plotCheck(")] + can_work[can_work.index("if(!pPlot->hasYield())"):]
    assign = citizen("void CvCityCitizens::SetWorkingPlot(")
    assign = assign[:assign.index("ChmPoolSG::WorkersChanged(")] + "}\n}\n"
    (scratch / "StagedBlockade.inc").write_text(
        citizen("bool CvCityCitizens::IsPlotBlockaded(") + can_work
        + citizen("bool CvCityCitizens::IsWorkingPlot(")
        + assign.replace("bool bUseUnassignedPool)", "bool bUseUnassignedPool=true)")
        + citizen("void CvCityCitizens::DoFoundCity(")
        + citizen("void CvCityCitizens::DoVerifyWorkingPlot(")
        + citizen("void CvCityCitizens::DoVerifyWorkingPlots("), encoding="utf-8")

    terrain = "using CvTerrainInfo = Globals::TerrainInfo;\n"
    site = "struct CvCitySiteEvaluator { bool CanFound(CvPlot*,const CvPlayer*,bool) const; };\n"
    port = "struct AtlantisPort { const CvPlot* tile; const CvPlot* plot() const {return tile;} bool isCoastal(int=-1) const; };\n"
    coast = method("CvCity.cpp", "bool CvCity::isCoastal(").replace("CvCity::", "AtlantisPort::")
    for sig in ("bool CvGameTrade::IsValidTradeRoutePath (", "bool CvGameTrade::CreateTradeRoute("):
        trade = method("CvTradeClasses.cpp", sig)
        assert "ChmEngineering::TradePort(*pOriginCity, eOriginPlayer)" in trade
        assert "ChmEngineering::TradePort(*pDestCity, eOriginPlayer, true)" in trade
    (scratch / "StagedAtlantis.inc").write_text(
        terrain + site + port + "inline int hexDistance(int dx,int) {return std::abs(dx);}\n"
        "#define CvAssert(test) assert(test)\n#define VALIDATE_OBJECT\n"
        + "inline " + method("CvSiteEvaluationClasses.cpp", "bool CvCitySiteEvaluator::CanFound(")
        + "inline " + coast + "#undef VALIDATE_OBJECT\n#undef CvAssert\n",
        encoding="utf-8")
