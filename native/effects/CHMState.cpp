#include "CvGameCoreDLLPCH.h"
#include "CHMEffects.h"
#include "CvInfos.h"
#include "../ChmDraft.h"
#include "../units/CHMUnits.h"

namespace ChmEffects
{
    std::map<int,int> State::PendingGrants(int player,int elapsed,const ChmUnits::State& units) const
    {
        std::map<int,int> counts;
        for(size_t i=0;i<grants.size();++i)
            if(grants[i].player==player) ++counts[grants[i].unit];
        for(size_t i=0;i<owned.size();++i)
        {
            const Owned& c=owned[i];
            if(c.player!=player) continue;
            // Barbarian-hunter grants have their own roster to track the eventual recruits' kills.
            if((c.card==49 || c.card==79) && c.aux>0) counts[c.target]+=c.aux;
            // Fleet Footed and City Gates promise infantry before a first city can establish the type.
            if((c.card==63 || c.card==75) && c.target==NO_UNIT) counts[NO_UNIT]+=c.card==75 ? ChmEffects::Value(75,"Infantry",c.stage) : 1;
            if(c.card==84 && c.aux>0) counts[c.target]+=c.aux;
        }
        for(size_t i=0;i<units.fallen.size();++i)
            if(units.fallen[i].owner==player && units.fallen[i].turn<=elapsed) ++counts[units.fallen[i].type];
        return counts;
    }

    void State::Reset()
    {
        lastCapitalYields.clear();
        owned.clear();
        ownedIndex.clear();
        grants.clear();
        firstFoundedPlots.clear();
        parameters.clear();
    }

    void State::Add(const Owned& item)
    {
        if (int(ownedIndex.size()) <= item.player) ownedIndex.resize(item.player+1);
        std::vector<int>& cards=ownedIndex[item.player];
        if (cards.empty()) cards.resize(chm::LastCardID+1,-1);
        cards[item.card]=int(owned.size());
        owned.push_back(item);
    }

    void State::Remove(int player,int card)
    {
        if(!Find(player,card)) return;
        size_t index=ownedIndex[player][card];
        if(index+1<owned.size()) {
            owned[index]=owned.back();
            ownedIndex[owned[index].player][owned[index].card]=(int)index;
        }
        owned.pop_back();ownedIndex[player][card]=-1;
    }

    Owned* State::Find(int player, int card)
    {
        if (player<0 || player>=int(ownedIndex.size())) return NULL;
        const std::vector<int>& cards=ownedIndex[player];
        if (card<0 || card>=int(cards.size()) || cards[card]<0) return NULL;
        return &owned[cards[card]];
    }

    int SpeedAmount(int quickAmount)
    {
        return chm::atGameSpeed(quickAmount,GC.getGame().getGameSpeedInfo().getResearchPercent());
    }

    int State::Value(int card, const char* name, int stage)
    {
        if (stage < 0 || stage > 7)
            return 0;
        if (parameters.empty())
        {
            Database::Results result;
            if (!GC.GetGameDatabase()->Execute(result, "SELECT CardID,Name,R1,R2,R3,R4,R5,R6,R7,R8,SpeedScaled FROM CHM_RoundValues"))
                return 0;
            while (result.Step())
            {
                Amounts values = {{0},result.GetInt(10)!=0};
                for (int i = 0; i < 8; ++i)
                    values.byStage[i] = result.GetInt(i + 2);
                parameters[std::make_pair(result.GetInt(0), std::string(result.GetText(1)))] = values;
            }
        }
        std::map<std::pair<int, std::string>, Amounts>::const_iterator value =
            parameters.find(std::make_pair(card, std::string(name)));
        if (value == parameters.end()) return 0;
        const Amounts& amounts=value->second;
        return amounts.speedScaled ? SpeedAmount(amounts.byStage[stage]) : amounts.byStage[stage];
    }

    void State::Write(FDataStream& stream) const
    {
        stream << (int)owned.size();
        for (size_t i = 0; i < owned.size(); ++i)
        {
            const Owned& item = owned[i];
            stream << item.player << item.card << item.stage << item.charges << item.target << item.aux << item.lastTurn;
            stream << (int)item.usedTargets.size();
            for (size_t j = 0; j < item.usedTargets.size(); ++j)
                stream << item.usedTargets[j];
            stream << (int)item.cityCredits.size();
            for (std::map<int,int>::const_iterator j=item.cityCredits.begin();j!=item.cityCredits.end();++j)
                stream << j->first << j->second;
        }
        stream << (int)grants.size();
        for (size_t i = 0; i < grants.size(); ++i)
            stream << grants[i].player << grants[i].unit << grants[i].promotion << grants[i].experience;
        stream << (int)firstFoundedPlots.size();
        for (std::map<int, std::vector<int> >::const_iterator i = firstFoundedPlots.begin(); i != firstFoundedPlots.end(); ++i)
        {
            stream << i->first << (int)i->second.size();
            for (size_t j = 0; j < i->second.size(); ++j) stream << i->second[j];
        }
    }

    void State::Read(FDataStream& stream,bool extended)
    {
        Reset();
        int count = 0;
        stream >> count;
        for (int i = 0; i < count; ++i)
        {
            Owned item;
            stream >> item.player >> item.card >> item.stage >> item.charges >> item.target >> item.aux >> item.lastTurn;
            if(!extended) item.stage=item.stage==0 ? 0 : item.stage==1 ? 4 : 7;
            int used = 0;
            stream >> used;
            for (int j = 0; j < used; ++j)
            {
                int id;
                stream >> id;
                item.usedTargets.push_back(id);
            }
            int credits;
            stream >> credits;
            for(int j=0;j<credits;++j)
            {
                int city, amount;
                stream >> city >> amount;
                item.cityCredits[city]=amount;
            }
            Add(item);
        }
        stream >> count;
        for (int i = 0; i < count; ++i)
        {
            Grant grant;grant.sourceCard=0;
            stream >> grant.player >> grant.unit >> grant.promotion;
            if(extended) stream >> grant.experience; else grant.experience=0;
            grants.push_back(grant);
        }
        stream >> count;
        for (int i = 0; i < count; ++i)
        {
            int player, cities;
            stream >> player >> cities;
            for (int j = 0; j < cities; ++j)
            {
                int plot;
                stream >> plot;
                firstFoundedPlots[player].push_back(plot);
            }
        }
    }
}
