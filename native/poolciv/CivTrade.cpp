#include "CvGameCoreDLLPCH.h"
#include "ChmPoolCiv.h"
#include "CvPlayerAI.h"
#include "CvCity.h"
#include "CvPlot.h"
#include "CvInfos.h"
#include "CvDiplomacyAI.h"
#include "CvMinorCivAI.h"

namespace ChmPoolCiv {
    static ChmEffects::State& state() {return GC.getGame().GetChmEffects();}
    static bool snapshotting=false;
    static const YieldTypes snapshotYields[]={YIELD_FOOD,YIELD_PRODUCTION,YIELD_FAITH,YIELD_SCIENCE};
    void Snapshot() {
        // Remove imports from all capital calculations, including process production and local multipliers.
        snapshotting=true;
        state().lastCapitalYields.clear();
        for(int i=0;i<MAX_MAJOR_CIVS;++i) {
            const CvPlayer& p=GET_PLAYER((PlayerTypes)i);
            const CvCity* c=p.getCapitalCity();
            if(!p.isAlive() || !c) continue;
            std::vector<int>& out=state().lastCapitalYields[i];
            out.push_back(c->plot()->GetPlotIndex());
            out.push_back(c->getYieldRateTimes100(YIELD_FOOD,false));
            out.push_back(c->getRawProductionDifferenceTimes100(true,false));
            out.push_back(100*c->GetFaithPerTurn());
            out.push_back(c->getYieldRateTimes100(YIELD_SCIENCE,false));
        }
        snapshotting=false;
    }
    int FriendshipYield100(const CvCity& c,int yield) {
        // Only the receiver's capital gains the friends' output.
        if(snapshotting || !Has(c.getOwner(),Letters) || !ChmEffects::HasPalace(c)) return 0;
        int slot=0;
        while(slot<4 && snapshotYields[slot]!=yield) ++slot;
        if(slot==4) return 0;
        const CvPlayer& receiver=GET_PLAYER(c.getOwner());
        const std::map<int,std::vector<int> >& snapshots=state().lastCapitalYields;
        // The three largest friendly capitals count for each yield.
        int best[3]={0,0,0};
        for(std::map<int,std::vector<int> >::const_iterator it=snapshots.begin();it!=snapshots.end();++it) {
            PlayerTypes id=(PlayerTypes)it->first;
            if(id==receiver.GetID() || !receiver.GetDiplomacyAI()->IsDoFAccepted(id)) continue;
            const CvPlayer& friendPlayer=GET_PLAYER(id);const CvCity* capital=friendPlayer.getCapitalCity();
            if(!friendPlayer.isAlive() || !capital || capital->plot()->GetPlotIndex()!=it->second[0]) continue;
            int value=it->second[1+slot];
            for(int i=0;i<3;++i) if(value>best[i]) std::swap(value,best[i]);
        }
        return (best[0]+best[1]+best[2])*15/100;
    }
    void WriteSnapshots(const ChmEffects::State& s,FDataStream& out) {
        out<<(int)s.lastCapitalYields.size();
        for(std::map<int,std::vector<int> >::const_iterator it=s.lastCapitalYields.begin();it!=s.lastCapitalYields.end();++it) {
            out<<it->first;for(int n=0;n<5;++n) out<<it->second[n];
        }
    }
    void ReadSnapshots(ChmEffects::State& s,FDataStream& in) {
        s.lastCapitalYields.clear();int count;in>>count;
        for(int i=0;i<count;++i) {
            int id;in>>id;std::vector<int>& v=s.lastCapitalYields[id];v.resize(5);
            for(int n=0;n<5;++n) in>>v[n];
        }
    }
    void FinishedImprovement(CvPlot& pl,int builder,int improvement) {
        if(!LuxurySite(pl,builder,GC.getInfoTypeForString("BUILD_FEITORIA")) ||
            improvement!=GC.getInfoTypeForString("IMPROVEMENT_FEITORIA")) return;
        ChmEffects::Owned* item=state().Find(builder,Feitoria);
        item->cityCredits[pl.GetPlotIndex()]=pl.getResourceType(GET_PLAYER((PlayerTypes)builder).getTeam());
        GET_PLAYER((PlayerTypes)builder).UpdateResourcesSiphoned();
    }
    void RefreshStation(CvPlot& pl) {
        const int feitoria=GC.getInfoTypeForString("IMPROVEMENT_FEITORIA");
        for(int i=0;i<MAX_MAJOR_CIVS;++i) {
            ChmEffects::Owned* item=state().Find(i,Feitoria);if(!item) continue;
            std::map<int,int>::iterator it=item->cityCredits.find(pl.GetPlotIndex());
            if(it==item->cityCredits.end()) continue;
            if(pl.getImprovementType()!=feitoria || pl.GetPlayerThatBuiltImprovement()!=i || pl.getResourceType()!=it->second)
                item->cityCredits.erase(it);
            GET_PLAYER((PlayerTypes)i).UpdateResourcesSiphoned();
        }
    }
    void StationCopies(const CvPlayer& p,std::vector<int>& quantities) {
        ChmEffects::Owned* item=state().Find(p.GetID(),Feitoria);if(!item) return;
        quantities.assign(GC.getNumResourceInfos(),0);
        for(std::map<int,int>::const_iterator it=item->cityCredits.begin();it!=item->cityCredits.end();++it) {
            CvPlot* pl=GC.getMap().plotByIndex(it->first);
            if(!pl || pl->getImprovementType()!=GC.getInfoTypeForString("IMPROVEMENT_FEITORIA") ||
                pl->GetPlayerThatBuiltImprovement()!=p.GetID() || pl->getResourceType()!=it->second) continue;
            ResourceTypes r=(ResourceTypes)it->second;int bonus=pl->IsImprovementPillaged()?0:1;
            PlayerTypes owner=pl->getOwner();
            if(owner!=NO_PLAYER && GET_PLAYER(owner).isMinorCiv() && p.getSiphonLuxuryCount(owner)>0) {
                // The stock Feitoria grants one of every luxury the minor supplies, per Feitoria.
                const CvPlayer& minor=GET_PLAYER(owner);
                if(minor.getNumResourceTotal(r,false)>0 || minor.getResourceExport(r)>0) --bonus;
            }
            quantities[r]+=bonus;
        }
    }
}
