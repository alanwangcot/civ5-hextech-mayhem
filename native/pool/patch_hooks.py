"""Use the BNW economy, purchase, policy, visibility and combat paths for the cross-tier concepts."""
# The AI bonuses of a computer player's difficulty, by source file and player.
AI_BONUSES=[
    ('CvPlayer.cpp','GetID()',{'WorldTrainPercent':1,'TrainPercent':1,'PerEraModifier':4,'WorldConstructPercent':1,'ConstructPercent':1,'WorldCreatePercent':1,'CreatePercent':1,'UnitSupplyPercent':1,'UnhappinessPercent':1,'GrowthPercent':1}),
    ('CvCity.cpp','getOwner()',{'TrainPercent':1,'ConstructPercent':1}),
    ('CvUnit.cpp','getOwner()',{'FreeXP':1,'FreeXPPercent':1,'UnitUpgradePercent':1,'PerEraModifier':1,'WorkRateModifier':1}),
    ('CvTreasury.cpp','m_pPlayer->GetID()',{'UnitCostPercent':1,'PerEraModifier':1,'BuildingCostPercent':1})]

def apply(edit):
    inc='#include "CvGameCoreDLLPCH.h"'
    for f in ('CvPlayer.cpp','CvCity.cpp','CvReligionClasses.cpp','CvPolicyClasses.cpp','CvUnit.cpp',
              'CvUnitCombat.cpp','CvUnitMovement.cpp','CvStructs.cpp','CvPlot.cpp','CvTreasury.cpp','CvTeam.cpp'):
        edit(f,inc,inc+'\n#include "pool/ChmConcept.h"')
    edit('CvStructs.cpp',inc,inc+'\n#include "combat/CombatPreview.h"')
    w=edit.within
    def before(f,sig,anchor,code): w(f,sig,anchor,code+'\n\t'+anchor)
    def after(f,sig,anchor,code): w(f,sig,anchor,anchor+'\n\t'+code)
    p,c='CvPlayer.cpp','CvCity.cpp'
    # G74: foreign spies and diplomats cannot target the holder's capital. This also removes it from AI and UI lists.
    e='CvEspionageClasses.cpp'
    edit(e,inc,inc+'\n#include "pool/ChmConcept.h"')
    before(e,'bool CvPlayerEspionage::CanEverMoveSpyTo(','CvPlot* pPlot = pCity->plot();','if(ChmConcept::BlocksSpy(*pCity,m_pPlayer->GetID())) return false;')
    w(p,'int CvPlayer::GetTotalFaithPerTurn()', 'return iFaithPerTurn;',
      'if(ChmConcept::Window(GetID(),473)) return 0;\n\treturn iFaithPerTurn;')
    # S63 adds Science equal to 15% of Faith per turn (hundredths); Faith is unchanged.
    before(p,'int CvPlayer::GetScienceTimes100()', 'return max(iValue, 0);','if(ChmConcept::Window(GetID(),473)) return 0;\n\t'
           'if(ChmConcept::Has(GetID(),263)) iValue+=15*GetTotalFaithPerTurn();')
    before(p,'int CvPlayer::GetTotalJONSCulturePerTurn()', 'return iCulturePerTurn;','if(ChmConcept::Window(GetID(),473)) return 0;\n\tif(ChmConcept::Has(GetID(),665)) iCulturePerTurn+=GetScienceTimes100()*5/10000;')
    before(p,'int CvPlayer::calculateGoldRateTimes100()', 'return iRate;','if(iRate>0 && ChmConcept::Window(GetID(),473)) return 0;')
    a='return m_aiBaseYieldRateFromMisc[eIndex]'
    edit(c,a,a+' + (eIndex==YIELD_PRODUCTION && ChmConcept::WarProduction(getOwner()) && getProductionUnit()!=NO_UNIT && (GC.getUnitInfo(getProductionUnit())->GetCombat() || GC.getUnitInfo(getProductionUnit())->GetRangedCombat()) ? 3 : 0)')
    after(c,'int CvCity::getProductionModifier(UnitTypes','iMultiplier += thisPlayer.getProductionModifier(eUnit, toolTipSink);','if(ChmConcept::WarProduction(getOwner()) && (pkUnitInfo->GetCombat() || pkUnitInfo->GetRangedCombat())) iMultiplier+=ChmConcept::Window(getOwner(),473) ? 50 : 25;')
    after(c,'int CvCity::getProductionModifier(BuildingTypes','iMultiplier += GET_PLAYER(getOwner()).getProductionModifier(eBuilding, toolTipSink);',
          'if(ChmConcept::Has(getOwner(),668) && GC.getBuildingInfo(eBuilding)->GetBuildingClassType()==GC.getInfoTypeForString("BUILDINGCLASS_FACTORY")) iMultiplier+=50;')
    after(c,'int CvCity::getBaseYieldRateModifier(','int iModifier = 0;','if(eIndex==YIELD_PRODUCTION) iModifier+=ChmConcept::Factory(*this);')
    # Keep normal trainability, funds, occupied-city/tile and technology requirements.
    anchor='// Does this city have a majority religion?'
    before(c,'bool CvCity::IsCanPurchase(',anchor,
        'if(ChmConcept::FaithBuy(*this,eUnitType,eBuildingType)) {\n'
        '            bool unit=eUnitType!=NO_UNIT;\n'
        '            int price=unit ? GetFaithPurchaseCost(eUnitType,true) : GetFaithPurchaseCost(eBuildingType);\n'
        '            return price>0 && (!bTestPurchaseCost || GET_PLAYER(getOwner()).GetFaith()>=price) && (unit ? canTrain(eUnitType,false,!bTestTrainable,false,true) : canConstruct(eBuildingType,false,!bTestTrainable));\n        }')
    f='CvPolicyClasses.cpp'
    edit(f,'// Other Policies as Prereqs','if(!ChmConcept::Has(m_pPlayer->GetID(),669) || (pkPolicyBranchInfo && pkPolicyBranchInfo->IsPurchaseByLevel())) {\n\t// Other Policies as Prereqs')
    edit(f,'// Disabled by another Policy?', '}\n\t// Disabled by another Policy?')
    before(p,'int CvPlayer::getNumResourceTotal(', 'iTotalNumResource -= getResourceExport(eIndex);',
           'if(bIncludeImport && ChmConcept::Has(GetID(),476) && pkResource->getResourceUsage()==RESOURCEUSAGE_STRATEGIC) { const ChmEffects::Owned* iron=eIndex==GC.getInfoTypeForString("RESOURCE_IRON") ? GC.getGame().GetChmEffects().Find(GetID(),118) : NULL; iTotalNumResource+=std::max(0,iTotalNumResource-getResourceExport(eIndex)-(iron ? iron->aux : 0)); }')
    w(p,'bool CvPlayer::isHuman() const','return CvPreGame::isHuman(GetID());','return !ChmConcept::Window(GetID(),266) && CvPreGame::isHuman(GetID());')
    before(p,'HandicapTypes CvPlayer::getHandicapType() const','return CvPreGame::handicap(GetID());','if(ChmConcept::Window(GetID(),266)) return (HandicapTypes)GC.getInfoTypeForString("HANDICAP_DEITY");')
    edit('CvPlot.h','#define CIV5_PLOT_H','#define CIV5_PLOT_H\nclass CvPlot;\nnamespace ChmConcept { bool Fog(const CvPlot&,int); }')
    # These getters run constantly. Only city plots can be veiled, so test that inline first.
    for expr in ('return m_bfRevealed.GetBit(eTeam);','return ((getVisibilityCount(eTeam) > 0));'):
        edit('CvPlot.h',expr,expr.replace('return ','return !(m_plotCity.eOwner >= 0 && ChmConcept::Fog(*this,eTeam)) && '),2)
    w(c,'bool CvCity::isRevealed(', 'return m_abRevealed[eIndex];','return m_abRevealed[eIndex] && !ChmConcept::Fog(*plot(),eIndex);')
    # Simulation bookkeeping uses durable discovery bits. The viewer's temporary veil belongs only on the read path.
    w('CvPlot.cpp','CvPlot::setRevealed(TeamTypes','if(isRevealed(eTeam) != bNewValue)',
      'if(m_bfRevealed.GetBit(eTeam) != bNewValue)')
    w('CvPlot.cpp','CvPlot::setRevealed(TeamTypes',
      'if(isRevealed(eTeam))\n\t\t{\n\t\t\t// If this plot is owned',
      'if(m_bfRevealed.GetBit(eTeam))\n\t\t{\n\t\t\t// If this plot is owned')
    w(c,'bool CvCity::setRevealed(','if(isRevealed(eIndex, false) != bNewValue)','if(m_abRevealed[eIndex] != bNewValue)')
    before('CvTeam.cpp','void CvTeam::SetHasEmbassyAtTeam(','bRevealPlots = true;',
      'if(GetID()==GC.getGame().getActiveTeam() && ChmConcept::Has(ePlayer,474)) { pPlot->updateSymbols(); pPlot->updateFog(true); pPlot->updateVisibility(); }')

    for file,owner,modifiers in AI_BONUSES:
        for modifier,count in modifiers.items():
            key='GC.getGame().getHandicapInfo().getAI'+modifier+'()'
            edit(file,key,'ChmConcept::AIHandicap('+owner+').getAI'+modifier+'()',count)
    # S66 keeps these AI bonuses for as many turns after control returns. A human teammate
    # would otherwise make the player an AI teammate of a human and skip them during the AI turns too.
    t='CvTreasury.cpp'
    for file,guard,owner,count in [
        (p,'!isHuman() && !IsAITeammateOfHuman() && !isBarbarian()','GetID()',4),
        (p,'!isMinorCiv() && !isHuman() && !IsAITeammateOfHuman()','GetID()',1),
        (p,'!isHuman() && !IsAITeammateOfHuman()','GetID()',1),
        (c,'!isHuman() && !GET_PLAYER(getOwner()).IsAITeammateOfHuman() && !isBarbarian()','getOwner()',2),
        ('CvUnit.cpp','!isHuman() && !kPlayer.IsAITeammateOfHuman() && !isBarbarian()','getOwner()',1),
        ('CvUnit.cpp','!kPlayer.isHuman() && !kPlayer.IsAITeammateOfHuman() && !kPlayer.isBarbarian()','getOwner()',1),
        (t,'!m_pPlayer->isHuman() && !m_pPlayer->IsAITeammateOfHuman() && !m_pPlayer->isBarbarian()','m_pPlayer->GetID()',1),
        (t,'!m_pPlayer->IsAITeammateOfHuman()','m_pPlayer->GetID()',2)]:
        edit(file,'if('+guard+')','if(('+guard+') || ChmConcept::DeityBonus('+owner+'))',count)
    edit(t,'if(m_pPlayer->isHuman())','if(m_pPlayer->isHuman() && !ChmConcept::DeityBonus(m_pPlayer->GetID()))',2)
    for amount in ('iXP','iXPPercent'):
        edit('CvUnit.cpp','if ('+amount+' && !kPlayer.isHuman() &&','if ('+amount+' && (!kPlayer.isHuman() || ChmConcept::DeityBonus(getOwner())) &&')
    u='CvUnit.cpp'
    for anchor,near in [('pOldPlot->removeUnit(this, bUpdate);','pOldPlot'),('pNewPlot->addUnit(this, bUpdate);','pNewPlot')]:
        after(u,'void CvUnit::setXY(',anchor,'ChmConcept::RefreshFog('+near+');')
    # A replacement unit's stored wounds are state, not a new hit from an unknown attacker.
    old='int setDamage(int iNewValue, PlayerTypes ePlayer = NO_PLAYER, float fAdditionalTextDelay = 0.0f, const CvString* pAppendText = NULL);'
    edit('CvUnit.h',old,old.replace(' = NULL);',' = NULL, bool restoreHealthState = false);'))
    old='int CvUnit::setDamage(int iNewValue, PlayerTypes ePlayer, float fAdditionalTextDelay, const CvString* pAppendText)'
    edit(u,old,old[:-1]+', bool restoreHealthState)')
    after(u,'int CvUnit::setDamage(', 'iOldValue = getDamage();','if(!restoreHealthState && iNewValue>iOldValue && ChmConcept::Shield(*this)) return 0;')
    w(u,'bool CvUnit::IsIgnoreZOC()', 'return m_iIgnoreZOC > 0;','return m_iIgnoreZOC > 0 || ChmConcept::Shield(*this);')
    w(u,'void CvUnit::convert(', 'setDamage(pUnit->getDamage());',
      'setDamage(pUnit->getDamage(),NO_PLAYER,0.0f,NULL,true);\n\tif(bIsUpgrade) ChmConcept::Upgrade(*pUnit,*this);')
    edit(u,'pkCapturedUnit->setDamage(iCapturedHealth);','pkCapturedUnit->setDamage(iCapturedHealth,NO_PLAYER,0.0f,NULL,true);')
    a='if(pPlotTeam->isBorderObstacle() || pPlotPlayer->isBorderObstacle())'
    edit('CvUnitMovement.cpp',a,'if(!ChmConcept::Shield(*pUnit) && (pPlotTeam->isBorderObstacle() || pPlotPlayer->isBorderObstacle()))')
    f='CvUnitCombat.cpp'
    a='if(kEntry.GetFinalDamage() >= pkCity->GetMaxHitPoints() && !pkCity->IsOriginalCapital())'
    edit(f,a,'const int chmCityDamage=ChmConcept::Duel(pkCity->getOwner(),eAttackerOwner) ? pkCity->getDamage()+kEntry.GetDamage()*75/100 : kEntry.GetFinalDamage();\n\t\t\t\t'+a.replace('kEntry.GetFinalDamage()', 'chmCityDamage').replace(' && !pkCity->IsOriginalCapital()', ' && !pkCity->IsOriginalCapital() && !ChmConcept::Has(pkCity->getOwner(),472)'))
    a='pkCity->changePopulation(-(std::min((pkCity->getPopulation() - 1), iNukedPopulation)));'
    edit(f,a,'if(!ChmConcept::Has(pkCity->getOwner(),472)) '+a)
    a='pkCity->setDamage(kEntry.GetFinalDamage());'
    edit(f,a,'pkCity->setDamage(ChmConcept::Has(pkCity->getOwner(),472) ? std::min(pkCity->GetMaxHitPoints()-1,chmCityDamage) : chmCityDamage);')
    edit(f,'pkUnit->changeDamage(kEntry.GetDamage(), eAttackerOwner);','pkUnit->changeDamage(ChmConcept::Duel(pkUnit->getOwner(),eAttackerOwner) ? kEntry.GetDamage()*75/100 : kEntry.GetDamage(), eAttackerOwner);')
    a='else if(kEntry.GetDamage() >= /*6*/ GC.getNUKE_NON_COMBAT_DEATH_THRESHOLD())'
    edit(f,a,'else if(!ChmConcept::Shield(*pkUnit) && (ChmConcept::Duel(pkUnit->getOwner(),eAttackerOwner) ? kEntry.GetDamage()*75/100 : kEntry.GetDamage()) >= GC.getNUKE_NON_COMBAT_DEATH_THRESHOLD())')
    # P64: a protected civilian holds its tile outside cities. Capture moves and attacks are refused
    # and a melee winner stays put; anything else that lands on it, as when its city falls, moves it aside.
    w(u,'bool CvUnit::canMoveInto(const CvPlot& plot, byte bMoveFlags) const','if(atPlot(plot))','if(atPlot(plot) || ChmConcept::Shelters(plot,*this))')
    w(f,'CvUnitCombat::ATTACK_RESULT CvUnitCombat::Attack(CvUnit& kAttacker, CvPlot& targetPlot, ATTACK_OPTION eOption)',
      'else if(!pDefender->IsCanDefend())','else if(ChmConcept::Shelters(targetPlot,kAttacker))\n\t{\n\t}\n\telse if(!pDefender->IsCanDefend())')
    a='bool bCanAdvance = kCombatInfo.getAttackerAdvances() && pkTargetPlot->getNumVisibleEnemyDefenders(pkAttacker) == 0;'
    w(f,'void CvUnitCombat::ResolveMeleeCombat(const CvCombatInfo& kCombatInfo, uint uiParentEventID)',a,a[:-1]+' && !ChmConcept::Shelters(*pkTargetPlot,*pkAttacker);')
    # A healthy garrison is killed directly on city capture, bypassing the damage hook.
    # Use the same relocation as a displaced defender in the field.
    w(u,'void CvUnit::setXY(','if(!pNewPlot->isCity())',
      'if(!pNewPlot->isCity() || ChmConcept::Shield(*pLoopUnit))')
    w(u,'void CvUnit::setXY(','bool bDisplaced = false;','bool bDisplaced = ChmConcept::Shield(*pLoopUnit);\n\t\t\t\t\t\t\t\t\tif(bDisplaced) pLoopUnit->jumpToNearestValidPlot();')
    before('CvStructs.cpp','int CvCombatInfo::getDamageInflicted(', 'return m_iDamageInflicted[unitType];','''if(m_iDamageInflicted[unitType]>0) {
        BattleUnitTypes victim=unitType==BATTLE_UNIT_ATTACKER ? BATTLE_UNIT_DEFENDER : BATTLE_UNIT_ATTACKER;
        CvUnit* target=getUnit(victim);CvCity* city=getCity(victim);
        CvUnit* source=getUnit(unitType);CvCity* sourceCity=getCity(unitType);
        int attacker=source ? source->getOwner() : sourceCity ? sourceCity->getOwner() : NO_PLAYER;
        return ChmCombat::Received(target,city,attacker,m_iDamageInflicted[unitType]);
    }''')
