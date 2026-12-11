"""BNW game rules used by the eight-round prismatic expansion."""

def apply(edit):
    include = '#include "CvGameCoreDLLPCH.h"'
    for file in ("CvCity.cpp", "CvCityCitizens.cpp", "CvCityConnections.cpp", "CvCultureClasses.cpp", "CvDealClasses.cpp",
                 "CvGame.cpp", "CvMinorCivAI.cpp", "CvPlayer.cpp", "CvPlot.cpp", "CvReligionClasses.cpp",
                 "CvTradeClasses.cpp", "CvUnit.cpp", "CvUnitCombat.cpp", "CvUnitMovement.cpp"):
        edit(file, include, include + '\n#include "prismatic/CHMPrismatic.h"')

    def after(file, line, extra):
        edit(file, line, line + "\n\t" + extra)

    def before(file, line, extra):
        edit(file, line, extra + "\n\t" + line)

    # Travel costs, both when BNW previews a step and when it executes it.
    after("CvCity.cpp", "int iResult = CreateUnit(eTrainUnit, eTrainAIUnit);",
          "if(iResult!=FFreeList::INVALID_INDEX) ChmPrismatic::Trained(kOwner.getUnit(iResult));")
    edit("CvUnit.cpp", "if(kPlayer.GetPlayerTraits()->IsEmbarkedAllWater())", "if(kPlayer.GetPlayerTraits()->IsEmbarkedAllWater() || "
         "(getDomainType()==DOMAIN_LAND && ChmPrismatic::Has(getOwner(),ChmPrismatic::Wayfinding)))")
    edit("CvUnitMovement.cpp", "iRegularCost += GC.getHILLS_EXTRA_MOVEMENT();",
         "if(pUnit->getDomainType()!=DOMAIN_LAND || !ChmPrismatic::Has(pUnit->getOwner(),ChmPrismatic::Alpine)) "
         "iRegularCost += GC.getHILLS_EXTRA_MOVEMENT();")
    before("CvCity.cpp", "if (!ChmCities::MayConstruct(*this,eBuilding)) return false;", "if(!ChmPrismatic::MayBuild(*this,eBuilding)) return false;")
    for payer, amount, count in (
        ("getOwner()", "-GC.getRouteInfo(getRouteType())->GetGoldMaintenance()", 3),
        ("GetPlayerResponsibleForRoute()", "-GC.getRouteInfo(getRouteType())->GetGoldMaintenance()", 1),
        ("eNewValue", "GC.getRouteInfo(getRouteType())->GetGoldMaintenance()", 1),
        ("GetPlayerResponsibleForRoute()", "-pkRouteInfo->GetGoldMaintenance()", 1),
        ("getOwner()", "newRouteInfo->GetGoldMaintenance()", 1),
        ("getOwner()", "GC.getRouteInfo(getRouteType())->GetGoldMaintenance()", 1),
        ("ePlayer", "pkRouteInfo->GetGoldMaintenance()", 1),
    ):
        player = "kPlayer" if payer=="ePlayer" else "GET_PLAYER("+payer+")"
        call = player+".GetTreasury()->ChangeBaseImprovementGoldMaintenance("
        edit("CvPlot.cpp",call+amount+");",call+"ChmPrismatic::HillMaintenance(*this,"+payer+","+amount+"));",count)

    # Hook the visible and actual plot values together; share the normal final city minimum.
    anchor = 'iYield = calculateNatureYield(eYield, ((ePlayer != NO_PLAYER) ? GET_PLAYER(ePlayer).getTeam() : NO_TEAM));'
    after("CvPlot.cpp",anchor, "iYield += ChmPrismatic::PlotYield(*this,bDisplay ? getRevealedOwner(GC.getGame().getActiveTeam()) : getOwner(),"
          "getFeatureType(),IsImprovementPillaged() ? NO_IMPROVEMENT : eImprovement,eYield);")
    anchor = 'if(eRoute != NO_ROUTE)\n\t{\n\t\teImprovement = getImprovementType();'
    before("CvPlot.cpp",anchor, "iYield += ChmPrismatic::PlotYield(*this,getOwner(),bIgnoreFeature ? NO_FEATURE : getFeatureType(),eImprovement,eYield);")
    floor="iYield = std::max(iYield, kYield.getMinCity());"
    edit("CvPlot.cpp", floor, floor+"\n\t\tiYield += ChmPrismatic::CenterYield(*this,getOwner(),eYield);", 2)
    edit.within("CvPlot.cpp", "int CvPlot::calculateYield(", "return std::max(0, iYield);",
                "if(ChmPrismatic::MasterworkDoubles(*this)) iYield *= 2;\n\treturn std::max(0, iYield);")
    edit.within("CvPlot.cpp", "void CvPlot::updateYield()", "if(bChange)",
                "ChmPrismatic::RefreshMasterwork(getWorkingCity());\n\tif(bChange)")
    edit.within("CvCityCitizens.cpp", "void CvCityCitizens::SetWorkingPlot(",
                "if(GetCity()->isCitySelected())",
                "ChmPrismatic::RefreshMasterwork(GetCity());\n\t\tif(GetCity()->isCitySelected())")
    after("CvCityConnections.cpp","BroadcastPlotRouteStateChanges();","ChmPrismatic::UpdateSeaConnections(*m_pPlayer);")
    edit.within("CvCityCitizens.cpp","bool CvCityCitizens::IsCanWork(", "if(!(GET_TEAM(GetTeam()).isWaterWork()))",
                "if(!GET_TEAM(GetTeam()).isWaterWork() && !ChmPrismatic::IceWork(*m_pCity,*pPlot))")
    edit.within("CvPlayer.cpp", "bool CvPlayer::canBuild(", "pkEntry->IsSpecificCivRequired()", "pkEntry->IsSpecificCivRequired() && "
         "!(eImprovement==GC.getInfoTypeForString(\"IMPROVEMENT_KASBAH\") && ChmPrismatic::Has(GetID(),ChmPrismatic::Caravan))")
    edit("CvTradeClasses.cpp", "iNumRoutes /= 100;", "iNumRoutes /= 100;\n\tif(ChmPrismatic::Has(m_pPlayer->GetID(),ChmPrismatic::Caravan)) iNumRoutes+=2;\n\tif(ChmPrismatic::Has(m_pPlayer->GetID(),ChmPrismatic::Silk)) iNumRoutes+=2;")
    at="return iValue;"
    edit.within("CvTradeClasses.cpp","int CvPlayerTrade::GetTradeConnectionValueTimes100 (",at,
                """if(bAsOriginPlayer && eYield==YIELD_PRODUCTION && kTradeConnection.m_eConnectionType==TRADE_CONNECTION_INTERNATIONAL &&
            kTradeConnection.m_eDomain==DOMAIN_SEA && ChmPrismatic::Has(kTradeConnection.m_eOriginOwner,ChmPrismatic::Silk)) {
        int gold=GetTradeConnectionValueTimes100(kTradeConnection,YIELD_GOLD,true);
        iValue+=std::min(1000,gold/2);
    }
    return ChmPrismatic::TradeYield(kTradeConnection.m_eOriginOwner,kTradeConnection.m_eDomain,kTradeConnection.m_eConnectionType,
        eYield,bAsOriginPlayer,kTradeConnection.m_iOriginX,kTradeConnection.m_iOriginY,iValue);""")
    edit("CvCity.cpp", "return m_aiBaseYieldRateFromMisc[eIndex]", "return m_aiBaseYieldRateFromMisc[eIndex] + ChmPrismatic::CityYield(*this,eIndex)")
    after("CvCity.cpp","int iFaith = GetFaithPerTurnFromBuildings() + ChmCities::CityYield(*this,YIELD_FAITH);",
          "iFaith += ChmPrismatic::CityYield(*this,YIELD_FAITH);")
    after("CvCity.cpp","iCulturePerTurn += GetJONSCulturePerTurnFromBuildings() + ChmCities::CityYield(*this,YIELD_CULTURE) + ChmEconomy::CityYield(*this,YIELD_CULTURE);",
          "iCulturePerTurn += ChmPrismatic::CityYield(*this,YIELD_CULTURE);")
    edit.within("CvCity.cpp","int CvCity::getBaseYieldRateModifier(","int iModifier = 0;",
                "int iModifier = eIndex==YIELD_PRODUCTION ? ChmPrismatic::ProductionModifier(*this) : 0;")
    edit.within("CvPlayer.cpp","int CvPlayer::getGreatPeopleRateModifier()","return m_iGreatPeopleRateModifier;",
                "return m_iGreatPeopleRateModifier + (ChmPrismatic::Has(GetID(),ChmPrismatic::Masterwork) ? 25 : 0);")
    edit.within("CvPlayer.cpp","int CvPlayer::getGreatScientistRateModifier()","return m_iGreatScientistRateModifier;",
                "return m_iGreatScientistRateModifier + (ChmPrismatic::Has(GetID(),ChmPrismatic::Academy) ? 50 : 0);")
    edit.within("CvCity.cpp","bool CvCity::canMaintain(", "VALIDATE_OBJECT", "VALIDATE_OBJECT\n\tif(!ChmPrismatic::CanMaintain(*this,eProcess)) return false;")
    # canConstruct and the Lua production list both ask this before building a Circus.
    edit.within("CvCity.cpp","bool CvCity::IsBuildingLocalResourceValid(", "VALIDATE_OBJECT",
                "VALIDATE_OBJECT\n\tif(ChmPrismatic::LocalResourceWaived(*this,eBuilding)) return true;")

    anchor = "kPlayer.ChangeFaith(-iFaithCost);\n\n\t\t\tUnitClassTypes eUnitClass"
    edit("CvCity.cpp",anchor,anchor.replace("\n\n","\n\t\t\tChmPrismatic::FaithPurchase(*this,iFaithCost);\n\n"))
    anchor = "kPlayer.ChangeFaith(-iFaithCost);\n\n\t\t\tif(GC.getLogging())"
    edit("CvCity.cpp",anchor,anchor.replace("\n\n","\n\t\t\tif(bResult) ChmPrismatic::FaithPurchase(*this,iFaithCost);\n\n"))
    # Direct prophet founding stores the chosen pantheon belief in the full
    # religion. Both stock and EUI ask Lua about it to display the next prophet.
    edit("CvReligionClasses.cpp", "return NO_BELIEF;\n}\n\n/// Has this player created a pantheon?",
         """const ReligionTypes founded = GetReligionCreatedByPlayer(ePlayer);
    if (founded > RELIGION_PANTHEON)
    {
        const CvReligion* religion = GetReligion(founded, ePlayer);
        if (religion)
        {
            for (int i = 0; i < religion->m_Beliefs.GetNumBeliefs(); ++i)
            {
                BeliefTypes belief = religion->m_Beliefs.GetBelief(i);
                CvBeliefEntry* entry = GC.getBeliefInfo(belief);
                if (entry && entry->IsPantheonBelief()) return belief;
            }
        }
    }
    return NO_BELIEF;
}

/// Has this player created a pantheon?""")
    edit("Lua/CvLuaPlayer.cpp", "const bool bResult = pkPlayer->GetReligions()->HasCreatedPantheon();",
         "const bool bResult = GC.getGame().GetGameReligions()->GetBeliefInPantheon(pkPlayer->GetID()) != NO_BELIEF;")
    # Faith can arrive before the first city. Wait for a capital before normal
    # pantheon founding, including commands already queued in multiplayer.
    edit.within("CvReligionClasses.cpp", "CvGameReligions::FOUNDING_RESULT CvGameReligions::CanCreatePantheon(",
                "if(kPlayer.isMinorCiv())", "if(kPlayer.isMinorCiv() || !kPlayer.getCapitalCity())")
    found_pantheon = "void CvGameReligions::FoundPantheon(PlayerTypes ePlayer, BeliefTypes eBelief)"
    edit.within("CvReligionClasses.cpp", found_pantheon, "CvPlayer& kPlayer = GET_PLAYER(ePlayer);",
                "CvPlayer& kPlayer = GET_PLAYER(ePlayer);\n\tconst CvCity* capital = kPlayer.getCapitalCity();\n"
                "\tif(!capital) return;")
    edit.within("CvReligionClasses.cpp", found_pantheon, "args->Push(GET_PLAYER(ePlayer).getCapitalCity()->GetID());",
                "args->Push(capital->GetID());")
    after("CvReligionClasses.h", "void FoundPantheon(PlayerTypes ePlayer, BeliefTypes eBelief);",
          "void AddChmPantheon(PlayerTypes player, BeliefTypes belief);")
    before("CvReligionClasses.cpp","void CvGameReligions::FoundPantheon(PlayerTypes ePlayer, BeliefTypes eBelief)",
           """void CvGameReligions::AddChmPantheon(PlayerTypes player, BeliefTypes belief)
{
    CvPlayer& owner=GET_PLAYER(player);
    for(ReligionList::iterator i=m_CurrentReligions.begin();i!=m_CurrentReligions.end();++i) {
        if(i->m_eFounder!=player || i->m_Beliefs.HasBelief(belief)) continue;
        i->m_Beliefs.AddBelief(belief);
        if(i->m_eReligion!=RELIGION_PANTHEON) UpdateAllCitiesThisReligion(i->m_eReligion);
    }
    int index;
    for(CvCity* city=owner.firstCity(&index);city;city=owner.nextCity(&index))
        if(city->GetCityReligions()->GetReligiousMajority()==RELIGION_PANTHEON) city->UpdateReligion(RELIGION_PANTHEON);
    owner.UpdateReligion();
}
""")
    anchor="kReligion.m_Beliefs.AddBelief(eBelief);\n\n\tkReligion.m_Beliefs.AddBelief(eBelief1);"
    edit("CvReligionClasses.cpp",anchor,anchor.replace("\n\n", "\n\tconst int chmSecond=ChmPrismatic::SecondBelief(ePlayer);\n"
         "\tif(chmSecond>=0) kReligion.m_Beliefs.AddBelief((BeliefTypes)chmSecond);\n\n"),2)
    edit.within("CvCultureClasses.cpp","int CvCityCulture::GetBaseTourismBeforeModifiers()", "return iBase;",
                "return iBase + ChmPrismatic::Tourism(*m_pCity);")
    edit.within("CvCultureClasses.cpp","int CvCityCulture::GetThemingBonus(", "return iRtnValue;",
                "return ChmPrismatic::Has(m_pCity->getOwner(),ChmPrismatic::Theme) ? iRtnValue*6 : iRtnValue;")
    anchor="kUnitOwner.GetCulture()->ChangeInfluenceOn(eOwner, iTourismBlast);"
    edit("CvUnit.cpp",anchor,anchor.replace("iTourismBlast);","iTourismBlast + (ChmPrismatic::Has(getOwner(),ChmPrismatic::Music) ? iTourismBlast/2 : 0));"))
    after("CvUnit.cpp","int iGWindex = pCulture->CreateGreatWork(eGreatWorkType, eClass, m_eOwner, kPlayer.GetCurrentEra(), getName());",
          'if(eClass==GC.getInfoTypeForString("GREAT_WORK_LITERATURE")) ChmPrismatic::Writing(kPlayer);')
    before("CvCultureClasses.cpp","m_pPlayer->SetNumArchaeologyChoices(m_pPlayer->GetNumArchaeologyChoices() - 1);", "ChmPrismatic::Excavation(*m_pPlayer,pPlot,eChoice);")
    after("CvPlot.cpp","ImprovementTypes eOldImprovement = getImprovementType();",
          'if(eOldImprovement!=eNewValue && eOldImprovement==GC.getInfoTypeForString("IMPROVEMENT_LANDMARK")) ChmPrismatic::LandmarkRemoved(*this);')
    after("CvPlot.cpp","setImprovementType(eImprovement, ePlayer);", "ChmPrismatic::NewImprovement(*this,ePlayer,eImprovement);")
    edit("CvMinorCivAI.cpp","int iModifier = GET_PLAYER(ePlayer).GetPlayerTraits()->GetCityStateBonusModifier();",
         "int iModifier = GET_PLAYER(ePlayer).GetPlayerTraits()->GetCityStateBonusModifier()+ChmPrismatic::SiamBonus(ePlayer);",7)
    after("CvUnitCombat.cpp","void CvUnitCombat::ApplyPostCombatTraitEffects(CvUnit* pkWinner, CvUnit* pkLoser)\n{",
          "ChmPrismatic::Killed(pkWinner,pkLoser);")
    after("CvPlayer.cpp","pLoopUnit->SetIgnoreDangerWakeup(false);","ChmPrismatic::RailTurn(*pLoopUnit);")
    edit("CvUnit.cpp","int CvUnit::workRate(bool bMax, BuildTypes /*eBuild*/) const","int CvUnit::workRate(bool bMax, BuildTypes eBuild) const")
    edit.within("CvUnit.cpp","int CvUnit::workRate(", "return iRate;",
                "return ChmPrismatic::WorkRate(*this,eBuild==NO_BUILD ? getBuildType() : eBuild,iRate);")
    # P44: +15% Faith per turn. P47: +25% Tourism with every other civilization, listed in the tooltip.
    edit.within("CvPlayer.cpp","int CvPlayer::GetTotalFaithPerTurn()","iFaithPerTurn += GetFaithPerTurnFromReligion();",
                "iFaithPerTurn += GetFaithPerTurnFromReligion();\n\tif(ChmPrismatic::Has(GetID(),ChmPrismatic::Leap)) iFaithPerTurn=iFaithPerTurn*115/100;")
    edit.within("CvCultureClasses.cpp","int CvPlayerCulture::GetTourismModifierWith(","\treturn iMultiplier;",
                "\tif(ChmPrismatic::Has(m_pPlayer->GetID(),ChmPrismatic::Music)) iMultiplier+=25;\n\treturn iMultiplier;")
    # CHM text is not in the game's localization database, so this line carries its own English and Chinese.
    tour_zh="".join("\\x%02X" % b for b in "舞臺是全世界，+%d%%旅遊業績[NEWLINE]".encode("utf-8"))
    edit.within("CvCultureClasses.cpp","CvString CvPlayerCulture::GetTourismModifierWithTooltip(","\t// NEUTRAL MODIFIERS",
                "\tif(ChmPrismatic::Has(m_pPlayer->GetID(),ChmPrismatic::Music)) {\n"
                "\t\tconst char* chmLanguage=Localization::GetCurrentLanguage().GetType();\n"
                "\t\tCvString chmTour;\n"
                "\t\tchmTour.Format(chmLanguage && _stricmp(chmLanguage,\"zh_Hant_HK\")==0 ? \"" + tour_zh + "\" : \"+%d%% Bonus from World Tour[NEWLINE]\", 25);\n"
                "\t\tszRtnValue += \"[COLOR_POSITIVE_TEXT]\" + chmTour + \"[ENDCOLOR]\";\n\t}\n\n\t// NEUTRAL MODIFIERS")
    edit.within("CvGame.cpp","int CvGame::GetResearchAgreementCost(", "return iCost;",
                "return ChmPrismatic::Has(ePlayer1,ChmPrismatic::Review) ? iCost/4 : iCost;")
    after("CvDealClasses.cpp","iBeakersBonus = (iBeakersBonus * toPlayer.GetMedianTechPercentage()) / 100;",
          "if(ChmPrismatic::Has(toPlayer.GetID(),ChmPrismatic::Review)) iBeakersBonus+=iBeakersBonus/2;")
    edit.within("CvPlayer.cpp","void CvPlayer::acquireCity(", "IDInfo* pUnitNode;",
                "if(bConquest) ChmPrismatic::Captured(*this,*pOldCity);\n\tIDInfo* pUnitNode;")
