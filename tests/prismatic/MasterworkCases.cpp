#include <algorithm>
#include <cassert>
#include <climits>
#include <cstdio>

typedef int YieldTypes;
const int NUM_YIELD_TYPES=6, NUM_CITY_PLOTS=5, MAX_MAJOR_CIVS=2, NO_IMPROVEMENT=-1;
class CvCity;
class CvPlot;
namespace ChmPrismatic {
    enum { Masterwork=160 };
    bool MasterworkDoubles(CvPlot& plot);
    void RefreshMasterwork(CvCity* city);
    bool Has(int player,int card);
}
struct Improvement {
    bool great;
    bool IsCreatedByGreatPerson() const {return great;}
};
struct Globals {
    Improvement improvements[2];
    Improvement* getImprovementInfo(int id) {return &improvements[id];}
} GC;
class Citizens {
public:
    CvPlot* plots[NUM_CITY_PLOTS];
    bool worked[NUM_CITY_PLOTS];
    Citizens() {for(int i=0;i<NUM_CITY_PLOTS;++i) {plots[i]=NULL;worked[i]=false;}}
    CvPlot* GetCityPlotFromIndex(int i) {return plots[i];}
    bool IsWorkingPlot(const CvPlot* plot) const;
};
class CvCity {
public:
    int owner;
    int total[NUM_YIELD_TYPES];
    Citizens citizens;
    CvCity(int p):owner(p) {for(int i=0;i<NUM_YIELD_TYPES;++i) total[i]=0;}
    int getOwner() const {return owner;}
    Citizens* GetCityCitizens() {return &citizens;}
};
class CvPlot {
public:
    int owner,index,improvement,base[NUM_YIELD_TYPES],yield[NUM_YIELD_TYPES];
    bool pillaged;
    CvCity* city;
    CvPlot(int i,CvCity* c):owner(c->owner),index(i),improvement(0),pillaged(false),city(c) {
        for(int y=0;y<NUM_YIELD_TYPES;++y) base[y]=yield[y]=0;
        c->citizens.plots[i]=this;
    }
    int getOwner() const {return owner;}
    CvCity* getWorkingCity() const {return city;}
    int getImprovementType() const {return improvement;}
    bool IsImprovementPillaged() const {return pillaged;}
    int GetPlotIndex() const {return index;}
    int calculateYield(YieldTypes y,bool display=false);
    void updateYield();
};
bool Citizens::IsWorkingPlot(const CvPlot* plot) const {return worked[plot->index];}
namespace ChmPrismatic {
    bool held[2]={true,true};
    bool Has(int player,int) {return player>=0 && player<2 && held[player];}
#include "MasterworkRules.inc"
}
int CvPlot::calculateYield(YieldTypes y,bool) {
    int result=base[y];
    if(ChmPrismatic::MasterworkDoubles(*this)) result*=2;
    return std::max(0,result);
}
void CvPlot::updateYield() {
    for(int y=0;y<NUM_YIELD_TYPES;++y) {
        int value=calculateYield(y);
        if(city && city->citizens.IsWorkingPlot(this)) city->total[y]+=value-yield[y];
        yield[y]=value;
    }
    ChmPrismatic::RefreshMasterwork(city);
}
static void work(CvPlot& plot,bool value) {
    CvCity& city=*plot.city;
    if(city.citizens.worked[plot.index]==value) return;
    city.citizens.worked[plot.index]=value;
    for(int y=0;y<NUM_YIELD_TYPES;++y) city.total[y]+=value ? plot.yield[y] : -plot.yield[y];
    ChmPrismatic::RefreshMasterwork(&city);
}
int main() {
    GC.improvements[0].great=true;
    GC.improvements[1].great=false;
    CvCity city(0),other(1);
    CvPlot a(1,&city),b(2,&city),c(3,&city),d(1,&other);
    a.base[0]=2;a.base[3]=8;b.base[0]=2;b.base[1]=5;
    c.improvement=1;c.base[3]=30;d.base[3]=4;
    a.updateYield();b.updateYield();c.updateYield();d.updateYield();
    work(a,true);work(b,true);work(c,true);work(d,true);
    assert(a.yield[0]==4 && a.yield[3]==16 && b.yield[1]==5 && c.yield[3]==30);
    assert(city.total[0]==6 && city.total[1]==5 && city.total[3]==46 && d.yield[3]==8);
    work(a,false);
    assert(a.yield[3]==8 && b.yield[1]==10 && city.total[1]==10 && city.total[3]==30);
    work(a,true);
    b.base[1]=12;b.updateYield();
    assert(a.yield[3]==8 && b.yield[1]==24 && city.total[1]==24 && city.total[3]==38);
    b.pillaged=true;b.updateYield();
    assert(a.yield[3]==16 && b.yield[1]==12 && city.total[1]==12 && city.total[3]==46);
    b.pillaged=false;b.updateYield();
    assert(a.yield[3]==8 && b.yield[1]==24);
    b.base[1]=8;b.updateYield();
    assert(a.yield[3]==16 && b.yield[1]==8);
    b.improvement=1;b.updateYield();
    assert(a.yield[3]==16 && b.yield[1]==8);
    work(a,false);assert(a.yield[3]==8 && city.total[3]==30);
    // A legacy save has the card but still stores undoubled tile yields.
    ChmPrismatic::held[0]=false;
    work(a,true);a.updateYield();b.updateYield();
    assert(a.yield[3]==8 && city.total[3]==38);
    ChmPrismatic::held[0]=true;
    a.updateYield();b.updateYield();
    assert(a.yield[3]==16 && city.total[3]==46);
    a.updateYield();b.updateYield();
    assert(a.yield[3]==16 && city.total[3]==46);
    puts("Masterwork worked plots, yield changes, pillage, repairs, ties and city totals passed.");
}
