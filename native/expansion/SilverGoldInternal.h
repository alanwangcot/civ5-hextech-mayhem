#pragma once
#include "ChmSilverGold.h"
#include "CvCity.h"
#include "CvPlot.h"
#include "CvPlayerAI.h"
#include "CvUnit.h"
#include "CvGameCoreUtils.h"
#include "CvBuildingClasses.h"
#include "CvUnitClasses.h"
#include "CvTraitClasses.h"
#include "CvTreasury.h"
#include "CvInfos.h"
#include "CvTechClasses.h"
#include "CvReligionClasses.h"
#include <algorithm>
namespace ChmSilverGold {
    typedef ChmEffects::Owned Owned;
    inline int type(const char* name) { return GC.getInfoTypeForString(name); }
    inline Owned* held(int p,int card) {return p==NO_PLAYER ? NULL : GC.getGame().GetChmEffects().Find(p,card);}
    inline bool tech(const CvPlayer& p,const char* key) {return GET_TEAM(p.getTeam()).GetTeamTechs()->HasTech((TechTypes)type(key));}
    inline bool isMilitary(const CvUnit& u) {return u.IsCombatUnit() || u.IsCanAttackRanged();}
    inline bool landArmy(const CvUnit& u) {return u.getDomainType()==DOMAIN_LAND && isMilitary(u);}
    inline int distance(const CvPlot& a,const CvPlot& b) {return plotDistance(a.getX(),a.getY(),b.getX(),b.getY());}
    inline bool seen(const std::vector<int>& v,int n) {return std::find(v.begin(),v.end(),n)!=v.end();}
    CvCity* firstCity(const CvPlayer& p,bool coastal=false);
    CvCity* nearest(const CvPlayer& p,const CvPlot& at,const CvCity* except=NULL);
    bool hasBuilding(const CvCity& c,const char* buildingClass);
    int adjacent(const CvCity& c,int terrain,int feature,bool lake=false,bool unimproved=false);
    void grantProduction(CvCity& c,int amount);
    int artifacts(const CvCity& c);
    bool hasBananaSite(const CvPlayer& p);
    bool hasOasisSite(const CvPlayer& p);
    void terrainGrant(CvPlayer& p,Owned& card);
    void cityGrant(CvPlayer& p,Owned& card);
    void militaryGrant(CvPlayer& p,Owned& card);
    void updateSight(CvPlayer& p,int added,bool grant=true);
    void turnCities(CvPlayer& p);
    void updateIron(CvPlayer& p);
}

