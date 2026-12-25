"""Read-only hooks for local development builds."""


def apply(edit):
    def enabled(code):
        return "\n#ifdef CHM_DEV_PANEL\n" + code + "\n#endif\n"

    def after(source, anchor, code, count=1):
        edit(source + ".cpp", anchor, anchor + enabled("    ChmSpectator::" + code), count)

    header = '#include "CvGameCoreDLLPCH.h"'
    for source in ("CvGame", "CvPlayer", "CvCity", "CvUnit", "CvDealClasses", "CvMinorCivAI",
                   "CvMilitaryAI", "CvDllNetMessageHandler", "CvUnitMission", "CvReligionClasses"):
        edit(source + ".cpp", header, header + enabled('#include "spectator/ChmSpectator.h"'))

    edit("Lua/CvLuaGame.cpp", header, header + enabled('#include "../spectator/ChmSpectator.h"'))
    register = "void CvLuaGame::RegisterMembers(lua_State* L)\n{"
    edit("Lua/CvLuaGame.cpp", register,
         register + enabled('    RegisterMethod(L, ChmSpectator::ObserverSnapshot, "ChmObserverSnapshot");'))

    # Capture the original amount and queue head before XP, bonuses or a new
    # order can change the city's production. Do not run the calculation twice.
    apply_production = "changeProductionTimes100(getCurrentProductionDifferenceTimes100(false, true));"
    edit.within("CvCity.cpp", "void CvCity::doProduction(", apply_production, """#ifdef CHM_DEV_PANEL
        const int before100 = getProductionTimes100();
        const int applied100 = getCurrentProductionDifferenceTimes100(false, true);
        changeProductionTimes100(applied100);
#else
        """ + apply_production + """
#endif""")

    # The two credit hooks can also contribute production to the current order.
    # Processes consume this turn's production without filling a progress bar.
    after("CvCity", "ChmPoolP::credits(*this);",
          "Production(*this, isProductionProcess() ? applied100 : getProductionTimes100() - before100, before100);")

    # Read also runs reset. Wait for the first fully initialized update, when
    # the entire map and all players are loaded, before reading their data.
    after("CvGame", "m_chmEngine.reset();", "Reset();")
    after("CvGame", "m_chmEngine.finishLoadedMigration();", "Initial();")
    after("CvGame", "m_chmEngine.closeTurn(*this);", "EndTurn();")

    # Treasury calculations cache unit maintenance and supply in the save.
    # Both the GPT and the science deficit queries use this calculation.
    rate = "iRate = GetTreasury()->CalculateBaseNetGoldTimes100();"
    edit.within("CvPlayer.cpp", "int CvPlayer::calculateGoldRateTimes100()", rate,
                enabled("""    if (ChmSpectator::Reading())
    {
        CvTreasury copy(*GetTreasury());
        iRate = copy.CalculateBaseNetGoldTimes100();
    }
    else""") + "\t" + rate)

    # Use the exact staged (including CHM) GPP expression. Stop before the
    # mutating call so the readout cannot advance a specialist or spawn a GP.
    head = "void CvCityCitizens::DoSpecialists()"
    decl = "void DoSpecialists();"
    edit("CvCityCitizens.h", decl, decl + enabled("    int ChmSpectatorRate100(SpecialistTypes eSpecialist);"))

    def add_rate(text):
        start = text.index("iCount = GetSpecialistCount(eSpecialist);", text.index(head))
        end = text.index("ChangeSpecialistGreatPersonProgressTimes100(eSpecialist, iGPPChange);", start)
        formula = text[start:end].rstrip()
        assert formula.endswith("iGPPChange /= 100;")
        fn = """int CvCityCitizens::ChmSpectatorRate100(SpecialistTypes eSpecialist)
{
    CvSpecialistInfo* pkSpecialistInfo = GC.getSpecialistInfo(eSpecialist);
    int iCount, iGPPChange, iMod;
    """ + formula + """
    }
    return iGPPChange;
}"""
        return text.replace(head, enabled(fn) + head)

    edit.transform("CvCityCitizens.cpp", add_rate)

    # Record applied damage, after shields and HP clamping, and before kill
    # can remove the victim. This also sees counterattacks and city bombardment.
    after("CvUnit", "int iDiff = m_iDamage - iOldValue;", "Damage(ePlayer, *this, iDiff);")

    # After CanSaveUnit has accepted the removal, before cargo is removed.
    kill = "auto_ptr<ICvUnit1> pDllThisUnit = GC.WrapUnitPointer(this);"
    edit.within("CvUnit.cpp", "void CvUnit::kill(bool bDelay", kill,
                enabled("    ChmSpectator::DirectLoss(ePlayer, *this);") + "\t" + kill)

    # Only DoDeficit forces a disband. Manual scraps and the AI's voluntary
    # cost cutting also call scrap(). A successful scrap starts delayed death,
    # but canScrap() or CanSaveUnit can leave the selected unit alive.
    for unit in ("pLandUnit", "pNavalUnit"):
        scrap = unit + "->scrap();"
        edit.within("CvPlayer.cpp", "void CvPlayer::DoDeficit()", scrap,
                    enabled(f"    const bool chmAlreadyDying = {unit}->isDelayedDeath();") +
                    "\t\t\t\t\t" + scrap +
                    enabled(f"    if (!chmAlreadyDying && {unit}) ChmSpectator::DeficitLoss(*{unit});"))

    # Charge at the actual debit, never on the send path or cost preview.
    after("CvCity", "GET_PLAYER(getOwner()).GetTreasury()->ChangeGold(-iGoldCost);",
          "Purchase(getOwner(), iGoldCost, GetID(), eUnitType, eBuildingType, eProjectType, false);")
    after("CvCity", "kPlayer.ChangeFaith(-iFaithCost);",
          "Purchase(getOwner(), iFaithCost, GetID(), eUnitType, eBuildingType, eProjectType, true);", 2)
    after("CvCity", "thisPlayer.GetTreasury()->ChangeGold(-iCost);",
          'Spend(getOwner(), iCost, "plot", pPlot->GetPlotIndex(), GetID());')
    after("CvCity", "GET_PLAYER(getOwner()).GetTreasury()->ChangeGold(-(iHurryGold));",
          'Spend(getOwner(), iHurryGold, "other", -1, GetID(), "Rush production");')
    after("CvUnit", "thisPlayer.GetTreasury()->ChangeGold(-iUpgradeCost);",
          'Spend(getOwner(), iUpgradeCost, "upgrade", eUnitType);')
    after("CvDealClasses", "GET_PLAYER(eAcceptedFromPlayer).GetTreasury()->ChangeGold(-iGoldAmount);",
          'Spend(eAcceptedFromPlayer, iGoldAmount, "other", eAcceptedToPlayer, -1, "Trade payment");')
    after("CvDealClasses", "GET_PLAYER(eAcceptedFromPlayer).GetTreasury()->ChangeGold(-iCost);",
          'Spend(eAcceptedFromPlayer, iCost, "other", eAcceptedToPlayer, -1, '
          'it->m_eItemType == TRADE_ITEM_RESEARCH_AGREEMENT ? "Research agreement" : "Deal fee");')
    after("CvMinorCivAI", "GET_PLAYER(eMajor).GetTreasury()->ChangeGold(-iBuyoutCost);",
          'Spend(eMajor, iBuyoutCost, "other", GetPlayer()->GetID(), -1, "City-state buyout");')
    after("CvMinorCivAI", "GET_PLAYER(ePlayer).GetTreasury()->ChangeGold(-iGold);",
          'Spend(ePlayer, iGold, "other", GetPlayer()->GetID(), -1, "City-state gift");')
    after("CvMinorCivAI", "pPlayer->GetTreasury()->ChangeGold(-iCost);",
          'Spend(eMajor, iCost, "other", GetPlayer()->GetID(), -1, "City-state improvement");')
    after("CvDllNetMessageHandler", "pkTreasury->ChangeGold(-iNumGold);",
          'Spend(ePlayer, iNumGold, "other", -1, -1, "Barbarian ransom");')
    after("CvPlayer", "GetTreasury()->ChangeGold(-iGoldCost);",
          'Spend(GetID(), iGoldCost, "other", -1, -1, "Rush policy or research");')
    after("CvMilitaryAI", "m_pPlayer->ChangeFaith(-iFaithCost);",
          'Spend(m_pPlayer->GetID(), iFaithCost, "unit", eType, pCity->GetID(), "", true);')
    after("CvReligionClasses", "kPlayer.ChangeFaith(-GetMinimumFaithNextPantheon());",
          'Spend(ePlayer, GetMinimumFaithNextPantheon(), "other", eBelief, -1, "Pantheon", true);')
    after("CvReligionClasses", "kPlayer.SetFaith(0);",
          'Spend(kPlayer.GetID(), iFaith, "other", eUnit, pSpawnCity->GetID(), "Great Prophet spawn", true);', 2)
    for kind, item in (("Unit", "pUnit->getUnitType()"), ("Building", "eBldg")):
        charge = "m_pPlayer->GetTreasury()->ChangeGold(-iGoldCost);"
        edit.within("CvMilitaryAI.cpp", "CvMilitaryAI::BuyEmergency" + kind + "(", charge, charge +
                    enabled('    ChmSpectator::Spend(m_pPlayer->GetID(), iGoldCost, "' + kind.lower() +
                            '", ' + item + ', pCity->GetID());'))
    cost = "kUnitOwner.getBuildCost(hUnit->plot(), (BuildTypes)(hUnit->HeadMissionQueueNode()->iData1))"
    anchor = "kUnitOwner.GetTreasury()->ChangeGold(-(" + cost + "));"
    edit("CvUnitMission.cpp", anchor, """#ifdef CHM_DEV_PANEL
                const int buildCost = """ + cost + """;
                kUnitOwner.GetTreasury()->ChangeGold(-buildCost);
                ChmSpectator::Spend(kUnitOwner.GetID(), buildCost, "other", hUnit->HeadMissionQueueNode()->iData1, -1, "Tile improvement");
#else
                """ + anchor + """
#endif""")
