"""Use the stock settle, embark, coastal city, build and yield paths for Atlantis."""

def apply(edit):
    for file in ("CvSiteEvaluationClasses.cpp", "CvUnit.cpp", "CvPlayer.cpp", "CvPlot.cpp"):
        include = '#include "CvGameCoreDLLPCH.h"'
        edit(file, include, include + '\n#include "atlantis/Atlantis.h"')

    a = "if(pPlot->isWater())\n\t{\n\t\treturn false;\n\t}"
    edit.within("CvSiteEvaluationClasses.cpp", "bool CvCitySiteEvaluator::CanFound(", a, """if(pPlot->isWater())
    {
        if(!ChmAtlantis::CanFound(*pPlot,pPlayer)) return false;
        bValid = true;
    }""")
    edit.within("CvUnit.cpp", "bool CvUnit::canFound(", "VALIDATE_OBJECT",
                "VALIDATE_OBJECT\n\tif(pPlot->isWater() && !ChmAtlantis::IsSettler(getUnitClassType())) return false;")
    edit.within("CvCity.cpp", "bool CvCity::isCoastal(", "return plot()->isCoastalLand(iMinWaterSize);",
                "return (plot()->isWater() && !plot()->isLake()) || plot()->isCoastalLand(iMinWaterSize);")
    edit.within("CvCityStrategyAI.cpp", "bool CityStrategyAIHelpers::IsTestCityStrategy_CoastCity(",
                "pCity->plot()->isCoastalLand()", "pCity->isCoastal()")
    edit("CvMilitaryAI.cpp", "target.m_pTargetCity->plot()->isCoastalLand()", "target.m_pTargetCity->isCoastal()")
    a = "pPlot->setImprovementType((ImprovementTypes)(GC.getRUINS_IMPROVEMENT()));"
    edit.within("CvCity.cpp", "void CvCity::PostKill(", a,
                "if(pPlot->isWater()) pPlot->verifyUnitValidPlot();\n\telse " + a)
    # A city center is a place to stand and embark, even if its hex is still water.
    edit.within("CvPlot.cpp", "bool CvPlot::IsAllowsWalkWater() const", "ImprovementTypes eImprovement",
                "if(isWater() && isCity()) return true;\n\tImprovementTypes eImprovement")
    edit.within("CvUnit.cpp", "bool CvUnit::canEmbarkOnto(const CvPlot& originPlot,", "if(!originPlot.isAdjacentToShallowWater())",
                "if(!originPlot.isAdjacentToShallowWater() && !(originPlot.isWater() && originPlot.IsAllowsWalkWater(getOwner())))")
    # The holder's land units walk on the holder's own water. Every walk-on-water check the engine
    # makes for a moving unit asks for that unit's owner; checks without a unit keep the stock rule.
    edit("CvPlot.h", "bool IsAllowsWalkWater() const;",
         "bool IsAllowsWalkWater() const;\n\tbool IsAllowsWalkWater(PlayerTypes eMover) const;")
    edit("CvPlot.cpp", "bool CvPlot::IsAllowsWalkWater() const\n{", """bool CvPlot::IsAllowsWalkWater(PlayerTypes eMover) const
{
\treturn IsAllowsWalkWater() || ChmAtlantis::Walks(*this,eMover);
}

bool CvPlot::IsAllowsWalkWater() const
{""")

    def mover(owner, *signatures):
        def change(source):
            for signature in signatures:
                start = source.index(signature + "\n{")
                end = source.index("\n}", start)
                body = source[start:end]
                assert "IsAllowsWalkWater()" in body, signature
                source = source[:start] + body.replace("IsAllowsWalkWater()", f"IsAllowsWalkWater({owner})") + source[end:]
            return source
        return change
    # A unit still embarked on water it may walk on (older saves) steps ashore with its next move.
    edit.within("CvUnit.cpp", "void CvUnit::move(CvPlot& targetPlot, bool bShow)",
                "if(pOldPlot->isWater() && !pOldPlot->IsAllowsWalkWater())  // moving from water to the land",
                "if(isEmbarked() && (!targetPlot.isWater() || targetPlot.IsAllowsWalkWater(getOwner())))  // moving from water to the land")
    tail = "(CvAStarNode* parent, CvAStarNode* node, int data, const void* pointer, CvAStar* finder)"
    edit.transform("CvAStar.cpp", mover("pUnit->getOwner()",
        "int PathDestValid(int iToX, int iToY, const void* pointer, CvAStar* finder)",
        "int IgnoreUnitsDestValid(int iToX, int iToY, const void* pointer, CvAStar* finder)",
        *("int " + name + tail for name in ("PathCost", "PathValid", "PathAdd", "IgnoreUnitsCost",
                                            "IgnoreUnitsPathAdd", "TacticalAnalysisMapPathValid"))))
    edit.transform("CvUnit.cpp", mover("getOwner()",
        "bool CvUnit::canEnterTerrain(const CvPlot& enterPlot, byte bMoveFlags) const",
        "bool CvUnit::canMoveInto(const CvPlot& plot, byte bMoveFlags) const",
        "void CvUnit::move(CvPlot& targetPlot, bool bShow)",
        "bool CvUnit::canEmbarkOnto(const CvPlot& originPlot, const CvPlot& targetPlot, bool bOverrideEmbarkedCheck /* = false */, bool bIsDestination /* = false */) const",
        "bool CvUnit::PlotValid(CvPlot* pPlot) const"))
    edit.transform("CvPlot.cpp", mover("unit.getOwner()", "bool CvPlot::isValidDomainForAction(const CvUnit& unit) const"))
    # Leaving walkable water for the open sea embarks the unit and ends its move, as stepping off land does.
    move = "bool CvUnitMovement::ConsumesAllMoves(const CvUnit* pUnit, const CvPlot* pFromPlot, const CvPlot* pToPlot)"
    walk = "IsAllowsWalkWater(pUnit->getOwner())"
    edit.within("CvUnitMovement.cpp", move,
                "if (!pUnit->isEmbarked() && (pToPlot->IsAllowsWalkWater() || pFromPlot->IsAllowsWalkWater()))",
                f"if (!pUnit->isEmbarked() && pToPlot->{walk})")
    edit.within("CvUnitMovement.cpp", move, "if(pToPlot->isWater() != pFromPlot->isWater() && pUnit->CanEverEmbark())",
                f"if((pToPlot->isWater() && !pToPlot->{walk}) != (pFromPlot->isWater() && !pFromPlot->{walk}) && pUnit->CanEverEmbark())")
    edit.within("CvUnitMovement.cpp", move, "if(!pToPlot->isWater() && pFromPlot->isWater() && pUnit->isEmbarked()",
                f"if((!pToPlot->isWater() || pToPlot->{walk}) && pFromPlot->isWater() && pUnit->isEmbarked()")
    # Attacking from walkable water onto land is not amphibious.
    edit.within("CvUnit.cpp", "int CvUnit::GetMaxAttackStrength(",
                "if(!(pToPlot->isWater()) && pFromPlot->isWater() && getDomainType() == DOMAIN_LAND)",
                "if(!(pToPlot->isWater()) && pFromPlot->isWater() && !pFromPlot->IsAllowsWalkWater(getOwner()) && getDomainType() == DOMAIN_LAND)")
    # A tile changing hands changes who walks there.
    edit.within("CvPlot.cpp", "void CvPlot::setOwner(", "if(bCheckUnits)",
                "ChmAtlantis::RefreshUnits(*this);\n\t\t\tif(bCheckUnits)")
    # Stock ignores landless ocean even when it is in a city's working radius.
    edit.within("CvPlot.cpp", "bool CvPlot::isPotentialCityWork() const", "return m_bPotentialCityWork;",
                "return m_bPotentialCityWork || (isWater() && getCityRadiusCount()>0);")
    edit.within("CvPlot.cpp", "void CvPlot::updatePotentialCityWork()", "if(isPotentialCityWork() != bValid)",
                "if(m_bPotentialCityWork != bValid)")
    a = "CvUnitEntry* pUnitInfoPtr = GC.getUnitInfo(eUnit);"
    edit.within("CvPlayer.cpp", "bool CvPlayer::canTrain(", a,
                # Workers build the platform. The Atlantean Work Boat stays defined for saves that still hold one.
                "if(ChmAtlantis::IsWorkBoat(eUnit)) return false;\n\t" + a)
    # AI and automated Workers consider the holder's walkable water, where they build platforms.
    edit.within("CvBuilderTaskingAI.cpp", "bool CvBuilderTaskingAI::ShouldBuilderConsiderPlot(", "if(pPlot->isWater())",
                "if(pPlot->isWater() && !pPlot->IsAllowsWalkWater(pUnit->getOwner()))")
    a = "bValid = false;"
    edit.within("CvPlot.cpp", "bool CvPlot::canBuild(", a,
                "if(ChmAtlantis::IsPlatformBuild(eBuild) && !ChmAtlantis::CanBuildPlatform(*this,GET_PLAYER(ePlayer))) return false;\n\t"
                # Workers can now stand on the holder's water. Stock refuses land routes there only over an existing route.
                "if(isWater() && GC.getBuildInfo(eBuild)->getRoute()!=NO_ROUTE && !GC.getBuildInfo(eBuild)->IsWater()) return false;\n\t" + a)

    # Apply after the city-center minimum. The same delta drives the plot and build preview.
    a = "iYield += GC.getGame().getPlotExtraYield(m_iX, m_iY, eYield);"
    for signature, owner, city in (
        ("int CvPlot::calculateYield(", "bDisplay ? getRevealedOwner(GC.getGame().getActiveTeam()) : getOwner()",
         "bDisplay && pWorkingCity && !pWorkingCity->isRevealed(GC.getGame().getActiveTeam(), false) ? NULL : pWorkingCity"),
        ("int CvPlot::getYieldWithBuild(", "getOwner()", "getWorkingCity()"),
    ):
        bonus = f"ChmAtlantis::WaterYield(*this,{owner},{city},eYield)"
        edit.within("CvPlot.cpp", signature, a, f"iYield += {bonus};\n\t{a}")
