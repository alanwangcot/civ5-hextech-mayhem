#include "CvGameCoreDLLPCH.h"
#include "CHMUnits.h"

namespace ChmUnits
{
    void State::Reset(){ attacks.clear();fallen.clear(); }
    void State::Write(FDataStream& s) const
    {
        s << int(attacks.size());
        for(std::map<std::pair<int,int>,int>::const_iterator it=attacks.begin();it!=attacks.end();++it)
        {s<<it->first.first;s<<it->first.second;s<<it->second;}
        s << int(fallen.size());
        for(size_t i=0;i<fallen.size();++i) {
            const Fallen& f=fallen[i];s<<f.owner;s<<f.previousID;s<<f.turn;s<<f.type;s<<f.xp;s<<f.level;
            s<<f.plot;
            s<<int(f.promotions.size());for(size_t j=0;j<f.promotions.size();++j)s<<f.promotions[j];
        }
    }
    void State::Read(FDataStream& s,bool extended)
    {
        Reset();int count=0;s>>count;
        for(int i=0;i<count;++i){int p,id,n;s>>p;s>>id;s>>n;attacks[std::make_pair(p,id)]=n;}
        s>>count;
        for(int i=0;i<count;++i) {
            Fallen f;s>>f.owner;s>>f.previousID;s>>f.turn;s>>f.type;s>>f.xp;s>>f.level;
            f.plot=-1;if(extended) s>>f.plot;
            int n;s>>n;for(int j=0;j<n;++j){int p;s>>p;f.promotions.push_back(p);}fallen.push_back(f);
        }
    }
}
