#pragma once

class CvPlayer;
namespace chm { class Draft; }

// One snapshot per computer hand. No cached world state survives a turn or load.
class ChmDraftAI {
public:
    ChmDraftAI(CvPlayer& player,const chm::Draft& draft);
    int score(int card) const;

private:
    CvPlayer& player;
    const chm::Draft& draft;
    bool war,deficit,unhappy,coastal;
    int cities,woods,wildWoods,jungle,rivers,hills,mines,pastures,hillFarms,riverFarms,mills;
    int priority(const char* name) const;
    int terrain(int card) const;
    int synergy(int card) const;
};
