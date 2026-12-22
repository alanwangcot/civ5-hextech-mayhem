#include "CvGameCoreDLLPCH.h"
#include "Internal.h"
namespace ChmPoolSG
{
    // G137 Tourist Trap. A natural wonder that spans two tiles, such as the Great Barrier Reef,
    // counts once: at its tile with the lower plot index.
    static bool sameWonder(const CvPlot& a,const CvPlot* b) {return b && b->getFeatureType()==a.getFeatureType();}
    static bool wonderTile(const CvPlot& pl) {
        if(!pl.IsNaturalWonder())return false;
        for(int d=0;d<NUM_DIRECTION_TYPES;++d){const CvPlot* o=plotDirection(pl.getX(),pl.getY(),(DirectionTypes)d);
            if(sameWonder(pl,o) && o->GetPlotIndex()<pl.GetPlotIndex())return false;}
        return true;
    }
    // Offered once you have found a natural wonder that no other civilization owns.
    bool wonderSite(const CvPlayer& p) {
        for(int i=0;i<GC.getMap().numPlots();++i){const CvPlot* pl=GC.getMap().plotByIndexUnchecked(i);
            if(pl->IsNaturalWonder() && pl->isRevealed(p.getTeam()) && (!pl->isOwned() || pl->getOwner()==p.GetID()))return true;}
        return false;
    }
    int Tourism(const CvCity& c) {
        if(!Has(c.getOwner(),Tourist) || !ChmEffects::HasPalace(c))return 0;
        int n=0;
        for(int i=0;i<GC.getMap().numPlots();++i){const CvPlot* pl=GC.getMap().plotByIndexUnchecked(i);
            if(pl->getOwner()==c.getOwner() && wonderTile(*pl))++n;}
        return 3*n;
    }
    // BNW reveals each tile once per team; a team that already knows the wonder's other tile pays nothing.
    void WonderFound(const CvPlot& pl,int team) {
        const int owner=pl.getOwner();
        if(owner==NO_PLAYER || !Has(owner,Tourist) || team==GET_PLAYER((PlayerTypes)owner).getTeam() ||
           GET_TEAM((TeamTypes)team).isMinorCiv())return;
        for(int d=0;d<NUM_DIRECTION_TYPES;++d){const CvPlot* o=plotDirection(pl.getX(),pl.getY(),(DirectionTypes)d);
            if(sameWonder(pl,o) && o->isRevealed((TeamTypes)team))return;}
        cash(GET_PLAYER((PlayerTypes)owner),amount(20));
    }
    // S126 Shared Atlas: each team gains every tile the other has explored, as BNW shares maps
    // between teammates.
    static void shareMaps(int a,int b) {
        for(int i=0;i<GC.getMap().numPlots();++i){CvPlot* pl=GC.getMap().plotByIndexUnchecked(i);
            const bool ra=pl->isRevealed((TeamTypes)a),rb=pl->isRevealed((TeamTypes)b);
            if(ra && !rb)pl->setRevealed((TeamTypes)b,true,false,(TeamTypes)a);
            else if(rb && !ra)pl->setRevealed((TeamTypes)a,true,false,(TeamTypes)b);}
    }
    // Team `team` has just established an Embassy with team `other`.
    void EmbassyMap(int team,int other) {
        if(team==other || other<0 || other>=MAX_CIV_TEAMS || GET_TEAM((TeamTypes)other).isMinorCiv() || !GET_TEAM((TeamTypes)other).isAlive())return;
        for(int i=0;i<MAX_MAJOR_CIVS;++i){const CvPlayer& p=GET_PLAYER((PlayerTypes)i);
            if(p.isAlive() && p.getTeam()==team && Has(i,Atlas)){shareMaps(team,other);return;}}
    }
    void atlasPicked(const CvPlayer& p) {
        for(int t=0;t<MAX_CIV_TEAMS;++t)if(GET_TEAM(p.getTeam()).HasEmbassyAtTeam((TeamTypes)t))EmbassyMap(p.getTeam(),t);
    }
    // S127 and P154. Two neighbouring tiles share two neighbours, at the source's directions d-1
    // and d+1. The move follows the river when it runs along both tiles' edges with one shared
    // neighbour, so it reaches the corner where the three tiles meet, and does not cross between them.
    bool AlongRiver(const CvPlot& from,const CvPlot& to) {
        if(from.isWater() || to.isWater())return false;
        const DirectionTypes d=directionXY(&from,&to);
        if(d==NO_DIRECTION)return false;
        const int back=(d+3)%6;
        return !from.isRiverCrossing((DirectionTypes)d) &&
            ((from.isRiverCrossing((DirectionTypes)((d+5)%6)) && to.isRiverCrossing((DirectionTypes)((back+1)%6))) ||
             (from.isRiverCrossing((DirectionTypes)((d+1)%6)) && to.isRiverCrossing((DirectionTypes)((back+5)%6))));
    }
    bool RiverRoad(const CvUnit& u,const CvPlot& from,const CvPlot& to) {
        return Has(u.getOwner(),River) && u.getDomainType()==DOMAIN_LAND && AlongRiver(from,to);
    }
}
