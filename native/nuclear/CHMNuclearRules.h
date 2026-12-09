#pragma once

namespace ChmNuclearRules
{
    inline int ProgressToAnnounce(int before100,int after100,int needed)
    {
        if(needed<=0 || after100<=before100) return -1;
        const int percent=after100/needed;
        if(before100/needed>=100 || before100/needed==percent) return -1;
        return percent>100 ? 100 : percent;
    }

    inline int ProductionPrice(int base, int percent)
    {
        return percent ? (base * (100 - percent) + 99) / 100 : base;
    }

    inline bool HasEarlySlot(int spent, int queued, bool continuing, int limit)
    {
        if (continuing && queued > 0)
            --queued;
        return spent + queued < limit;
    }
}
