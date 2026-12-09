#include "CvGameCoreDLLPCH.h"
#include "CHMNuclear.h"
#include "CHMNuclearRules.h"
#include "../effects/CHMEffects.h"
#include "CvGame.h"
#include "CvVotingClasses.h"
#include "CvImprovementClasses.h"
#include "CvMap.h"
#include "CvInfos.h"
#include "CvPlayer.h"
#include "CvPlot.h"
#include "CvTeam.h"
#include "CvTechClasses.h"
#include "CvUnitClasses.h"

namespace ChmNuclear
{
    static const int Card = 87;

    static ChmEffects::Owned* holding(int player)
    {
        return player == NO_PLAYER ? NULL : GC.getGame().GetChmEffects().Find(player, Card);
    }

    static ResourceTypes uranium()
    {
        static const ResourceTypes type = (ResourceTypes)GC.getInfoTypeForString("RESOURCE_URANIUM");
        return type;
    }

    bool IsAtomicBomb(int unit)
    {
        static const int type = GC.getInfoTypeForString("UNIT_ATOMIC_BOMB");
        return unit == type && unit != NO_UNIT;
    }

    bool ConnectsUranium(int player, int resource)
    {
        return resource == uranium() && resource != NO_RESOURCE && holding(player) != NULL;
    }

    void OnPicked(CvPlayer& player)
    {
        CvTeam& team = GET_TEAM(player.getTeam());
        ResourceTypes resource = uranium();
        team.setForceRevealedResource(resource, true);
        const TechTypes tradeTech = (TechTypes)GC.getResourceInfo(resource)->getTechCityTrade();
        if (team.GetTeamTechs()->HasTech(tradeTech))
            return;

        // These plots existed before the permission did. Later improvements,
        // ownership changes and pillage/repair use the normal stock delta paths.
        for (int i = 0; i < GC.getMap().numPlots(); ++i)
        {
            CvPlot* plot = GC.getMap().plotByIndexUnchecked(i);
            if (plot->getOwner() != player.GetID() || plot->getResourceType() != resource)
                continue;
            ImprovementTypes improvement = plot->getImprovementType();
            if (!plot->isCity() && (improvement == NO_IMPROVEMENT || plot->IsImprovementPillaged()
                || !GC.getImprovementInfo(improvement)->IsImprovementResourceTrade(resource)))
                continue;
            player.changeNumResourceTotal(resource, plot->getNumResourceForPlayer(player.GetID()));
            if (plot->GetResourceLinkedCity() != NULL)
                plot->SetResourceLinkedCityActive(true);
            else
                plot->DoFindCityToLinkResourceTo();
        }
    }

    bool EarlyManhattan(const CvPlayer& player, int project)
    {
        static const int manhattan = GC.getInfoTypeForString("PROJECT_MANHATTAN_PROJECT");
        return project == manhattan && holding(player.GetID()) != NULL
            && !GC.getGame().isNoNukes()
            && !GC.getGame().GetGameLeagues()->IsNoTrainingNuclearWeapons(player.GetID());
    }

    bool EarlyBomb(const CvPlayer& player, int unit)
    {
        return IsAtomicBomb(unit) && holding(player.GetID()) != NULL;
    }

    static bool beforeFission(const CvPlayer& player)
    {
        static const TechTypes fission = (TechTypes)GC.getInfoTypeForString("TECH_NUCLEAR_FISSION");
        return !GET_TEAM(player.getTeam()).GetTeamTechs()->HasTech(fission);
    }

    bool SlotAvailable(const CvPlayer& player, int unit, bool continuing)
    {
        if (!IsAtomicBomb(unit))
            return true;
        ChmEffects::Owned* card = holding(player.GetID());
        if (card == NULL || !beforeFission(player))
            return true;
        const UnitClassTypes unitClass = (UnitClassTypes)GC.getUnitInfo((UnitTypes)unit)->GetUnitClassType();
        // BNW maintains this count on queue insert, cancellation, completion and
        // city loss. A continuing order already owns a reservation in this count.
        return ChmNuclearRules::HasEarlySlot(card->aux, player.getUnitClassMaking(unitClass),
            continuing, ChmEffects::Value(Card, "EarlyBombs", card->stage));
    }

    void OnUnitBuilt(CvPlayer& player, int unit)
    {
        if (!IsAtomicBomb(unit))
            return;
        ChmEffects::Owned* card = holding(player.GetID());
        if (card && beforeFission(player))
            ++card->aux;
    }

    static int discount(const CvPlayer& player, int unit)
    {
        if (!IsAtomicBomb(unit))
            return 0;
        ChmEffects::Owned* card = holding(player.GetID());
        if (!card)
            return 0;
        static const int industrial = GC.getInfoTypeForString("ERA_INDUSTRIAL");
        static const int modern = GC.getInfoTypeForString("ERA_MODERN");
        static const int atomic = GC.getInfoTypeForString("ERA_POSTMODERN");
        const int era = player.GetCurrentEra();
        const char* bracket = era >= atomic ? "AtomicDiscount" : era >= modern ? "ModernDiscount"
                            : era >= industrial ? "IndustrialDiscount" : "PreIndustrialDiscount";
        return ChmEffects::Value(Card, bracket, card->stage);
    }

    int ProductionPrice(const CvPlayer& player, int unit, int base)
    {
        return ChmNuclearRules::ProductionPrice(base, discount(player, unit));
    }

}
