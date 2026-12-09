"""Wire P27 into the stock resource, production, queue and purchase operations."""


def apply(edit):
    for name in ("CvPlayer.cpp", "CvCity.cpp", "CvTeam.cpp", "CvPlot.cpp"):
        pch = '#include "CvGameCoreDLLPCH.h"'
        edit(name, pch, pch + '\n#include "nuclear/CHMNuclear.h"')

    def wrap_gate(name, original, alternative, count=1):
        edit(name, original, "(" + original + " || " + alternative + ")", count)

    plot_trade = "GET_TEAM(getTeam()).GetTeamTechs()->HasTech((TechTypes) GC.getResourceInfo(getResourceType())->getTechCityTrade())"
    wrap_gate("CvPlot.cpp", plot_trade, "ChmNuclear::ConnectsUranium(getOwner(), getResourceType())", 5)
    for plot in ("plot()", "pPlot"):
        expr = "GET_TEAM(getTeam()).GetTeamTechs()->HasTech((TechTypes) GC.getResourceInfo(" + plot + "->getResourceType())->getTechCityTrade())"
        wrap_gate("CvCity.cpp", expr, "ChmNuclear::ConnectsUranium(getOwner(), " + plot + "->getResourceType())")
    reveal = "GET_TEAM(getTeam()).GetTeamTechs()->HasTech((TechTypes) pkResource->getTechReveal())"
    wrap_gate("CvPlot.cpp", reveal, "ChmNuclear::ConnectsUranium(ePlayer, eResource)")
    edit("CvTeam.cpp", "if(pResourceInfo->getTechCityTrade() == eIndex)",
         "if(pResourceInfo->getTechCityTrade() == eIndex && !ChmNuclear::ConnectsUranium(pLoopPlot->getOwner(), eResource))")

    tech = "GET_TEAM(getTeam()).GetTeamTechs()->HasTech((TechTypes)(pProjectInfo.GetTechPrereq()))"
    wrap_gate("CvPlayer.cpp", tech, "ChmNuclear::EarlyManhattan(*this, eProject)")
    tech = "GET_TEAM(getTeam()).GetTeamTechs()->HasTech((TechTypes)(pUnitInfo.GetPrereqAndTech()))"
    wrap_gate("CvPlayer.cpp", tech, "ChmNuclear::EarlyBomb(*this, eUnit)")
    anchor = "\t// Project required?\n\t\tProjectTypes ePrereqProject = (ProjectTypes) pUnitInfo.GetProjectPrereq();"
    edit("CvPlayer.cpp", anchor, "\tif (!ChmNuclear::SlotAvailable(*this, eUnit, bContinue))\n\t\t\treturn false;\n\n\t" + anchor)

    # A P27 holder can only make Atomic Bombs in a production queue.
    purchase = "bool CvCity::IsCanPurchase(bool bTestPurchaseCost, bool bTestTrainable, UnitTypes eUnitType, BuildingTypes eBuildingType, ProjectTypes eProjectType, YieldTypes ePurchaseYield)\n{"
    edit("CvCity.cpp", purchase, purchase + "\n\tif(ePurchaseYield==YIELD_GOLD && ChmNuclear::EarlyBomb(GET_PLAYER(getOwner()),eUnitType)) return false;")

    # Report actual hammer changes on every client, including final overflow;
    # clearing the production counter after completion is not another update.
    project_setter = "void CvCity::setProjectProductionTimes100(ProjectTypes eIndex, int iNewValue)"
    broadcaster = """static void chmReportNuclearProgress(const CvCity& city, int bomb, int before, int after, int needed)
{
    if(!GC.getGame().isFinalInitialized()) return;
    const int percent=ChmNuclearRules::ProgressToAnnounce(before,after,needed);
    if(percent<0) return;
    ICvEngineScriptSystem1* scripts=gDLL->GetScriptSystem();
    if(scripts) {
        CvLuaArgsHandle args;
        args->Push(city.getOwner()); args->Push(bomb); args->Push(percent);
        bool handled=false;
        LuaSupport::CallHook(scripts,"ChmNuclearProgress",args.get(),handled);
    }
}
"""
    edit("CvCity.cpp", project_setter, '#include "nuclear/CHMNuclearRules.h"\n'+broadcaster+"\n"+project_setter)
    for kind, permission, flag in (("Project", "EarlyManhattan", 0), ("Unit", "EarlyBomb", 1)):
        put = f"m_pai{kind}Production.setAt(eIndex, iNewValue);"
        edit("CvCity.cpp", put, f"if(ChmNuclear::{permission}(GET_PLAYER(getOwner()),eIndex))\n"
             f"\t\t\tchmReportNuclearProgress(*this,{flag},get{kind}ProductionTimes100(eIndex),iNewValue,getProductionNeeded(eIndex));\n\t\t"+put)

    cost = "iProductionNeeded += getUnitExtraCost(eUnitClass);\n\n\treturn std::max(1, iProductionNeeded);"
    edit("CvPlayer.cpp", cost, cost.replace("std::max(1, iProductionNeeded);",
         "ChmNuclear::ProductionPrice(*this,eUnit,std::max(1,iProductionNeeded));"))
    marker = "//Increment for stat tracking and achievements"
    edit("CvCity.cpp", marker, "ChmNuclear::OnUnitBuilt(thisPlayer, eUnitType);\n\t" + marker)
