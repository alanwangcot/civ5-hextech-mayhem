#pragma once

class CvPlayer;
namespace chm { class Draft; }

// One snapshot per computer hand. No cached world state survives a turn or load.
class ChmDraftAI {
public:
    ChmDraftAI(CvPlayer& player,const chm::Draft& draft,int offerRound);
    int score(int card) const;

private:
    CvPlayer& player;
    const chm::Draft& draft;
    int round;
    bool war,deficit,unhappy,coastal,forestCity;
    int cities,woods,wildWoods,jungle,rivers,hills,mines,pastures,hillFarms,riverFarms,mills;
    int miningCities,marsh,lakes;
    int priority(const char* name) const;
    int timing(int card) const;
    int terrain(int card) const;
    int synergy(int card) const;
};
