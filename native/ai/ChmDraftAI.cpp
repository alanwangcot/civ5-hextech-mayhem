#include "CvGameCoreDLLPCH.h"
#include "ChmDraftAI.h"
#include "../ChmDraft.h"
#include "../poolsg/ChmPoolSG.h"
#include "CvGrandStrategyAI.h"
#include "CvGameCoreUtils.h"
#include "CvTreasury.h"
#include <algorithm>
#include <cstring>
#include <map>

ChmDraftAI::ChmDraftAI(CvPlayer& p,const chm::Draft& d,int offerRound)
    : player(p),draft(d),round(d.powerRound(offerRound)),
      war(GET_TEAM(p.getTeam()).getAtWarCount(true)>0),
      deficit(p.GetTreasury()->CalculateBaseNetGoldTimes100()<0),
      unhappy(p.IsEmpireUnhappy()),coastal(false),forestCity(false),cities(p.getNumCities()),
      woods(0),wildWoods(0),jungle(0),rivers(0),hills(0),mines(0),pastures(0),
      hillFarms(0),riverFarms(0),mills(0),miningCities(0),marsh(0),lakes(0)
{
    std::vector<CvPlot*> centers;
    int it;
    for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) centers.push_back(c->plot());
    if(!cities) for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it))
        if(u->isFound() && u->plot()) centers.push_back(u->plot());

    const int forest=GC.getInfoTypeForString("FEATURE_FOREST"),rainforest=GC.getInfoTypeForString("FEATURE_JUNGLE");
    const int wetland=GC.getInfoTypeForString("FEATURE_MARSH");
    const int mine=GC.getInfoTypeForString("IMPROVEMENT_MINE"),quarry=GC.getInfoTypeForString("IMPROVEMENT_QUARRY");
    const int pasture=GC.getInfoTypeForString("IMPROVEMENT_PASTURE"),camp=GC.getInfoTypeForString("IMPROVEMENT_CAMP");
    const int farm=GC.getInfoTypeForString("IMPROVEMENT_FARM"),mill=GC.getInfoTypeForString("IMPROVEMENT_LUMBERMILL");
    std::set<const CvPlot*> seen;
    std::map<const CvCity*,int> workedMines;
    for(size_t i=0;i<centers.size();++i) {
        CvPlot& center=*centers[i];
        int adjacentForests=0;
        if(center.isCoastalLand()) coastal=true;
        for(int x=-3;x<=3;++x) for(int y=-3;y<=3;++y) {
            CvPlot* t=plotXYWithRangeCheck(center.getX(),center.getY(),x,y,3);
            if(!t || !t->isRevealed(p.getTeam(),false)) continue;
            const PlayerTypes owner=t->getRevealedOwner(p.getTeam());
            if((owner!=NO_PLAYER && owner!=p.GetID()) || t->isMountain() || t->isCity()) continue;
            const int feature=t->getFeatureType(),improvement=t->getRevealedImprovementType(p.getTeam());
            // Adjacency is per center, even when city radii overlap.
            if(feature==forest && improvement==NO_IMPROVEMENT && (x || y) &&
               plotXYWithRangeCheck(center.getX(),center.getY(),x,y,1)) {
                if(++adjacentForests>=2) forestCity=true;
            }
            if(!seen.insert(t).second) continue;
            const bool owned=owner==p.GetID();
            const bool worked=owned && t->isBeingWorked();
            // Credit a settler's surroundings before borders exist. After
            // founding, nearby unclaimed land has less value than owned land.
            const int weight=worked ? 4 : !cities ? 3 : owned ? 2 : 1;
            if(t->isWater()) {
                if(t->isLake()) lakes+=weight;
                continue;
            }
            if(feature==wetland) marsh+=weight;
            if(feature==forest || feature==rainforest) {
                woods+=weight;
                if(improvement==NO_IMPROVEMENT) wildWoods+=weight;
                if(feature==rainforest) jungle+=weight;
            }
            if(t->isHills()) ++hills;
            if(t->isRiver()) ++rivers;
            if(!owned || improvement==NO_IMPROVEMENT || t->IsImprovementPillaged()) continue;
            if(improvement==mine || improvement==quarry) mines+=weight;
            if(improvement==mine && worked && ++workedMines[t->getWorkingCity()]==2) ++miningCities;
            if(improvement==pasture || improvement==camp) pastures+=weight;
            if(improvement==mill) mills+=weight;
            if(improvement==farm && t->isHills()) hillFarms+=weight;
            if(improvement==farm && t->isRiver()) riverFarms+=weight;
        }
    }
}

int ChmDraftAI::priority(const char* name) const
{
    const FlavorTypes flavor=(FlavorTypes)GC.getInfoTypeForString(name);
    // Economic and military strategies can push active flavors far outside
    // the usual leader scale. Keep a temporary priority from deciding every pick.
    const int active=player.GetFlavorManager()->GetIndividualFlavor(flavor);
    const int longTerm=player.GetGrandStrategyAI()->GetPersonalityAndGrandStrategy(flavor);
    return 2*std::min(12,longTerm)+std::max(0,std::min(12,active));
}

int ChmDraftAI::terrain(int card) const
{
    // Bare land is a small opportunity, never a substitute for improvements.
    const int hillPotential=std::min(2,hills/2);
    switch(card) {
    case 13: return wildWoods ? std::min(6,wildWoods/3) : -5;
    case 48: return woods ? std::min(9,woods) : -12;
    case 121: return forestCity ? 5 : -4;
    case 143: return std::min(9,jungle/2);
    case 313: return mills ? std::min(10,2*mills) : (woods>jungle ? 0 : -10);
    case 92: return marsh ? std::min(8,marsh) : -10;
    case 93: return lakes ? std::min(8,lakes) : -10;
    case 14: return rivers ? std::min(10,std::min(2,rivers/2)+riverFarms) : -12;
    case 324: return rivers ? std::min(8,2*rivers) : -8;
    case 16: return pastures ? std::min(10,2*pastures) : (cities ? -5 : 0);
    case 42: return mines ? std::min(9,mines) : (hills ? hillPotential-2 : -10);
    case 81: return std::min(10,hillPotential+mines);
    case 734: return std::min(10,5*miningCities);
    case 55: return std::min(10,hillPotential+hillFarms);
    case 73: return hills ? 2*hillPotential : -4;
    case 104: return hills ? std::min(8,2*hills) : -4;
    case 559: {
        int from,to;
        return ChmPoolSG::MountainPlan(player,from,to) ? 10 : -12;
    }
    case 146: case 156: case 325: case 754: return coastal ? 4 : -10;
    default: return 0;
    }
}

int ChmDraftAI::synergy(int card) const
{
    // Bidirectional complements, counted once even if several partners are owned.
    static const int pairs[][2]={
        {37,72}, {72,303}, {139,303}, {534,706},    // Golden Ages, garrisons and celebrations
        {13,48}, {48,313}, {42,81}, {81,734},       // Woods and mines
        {319,494}, {494,684}, {494,685},            // Roads and city connections
        {31,484}, {81,484}, {484,694}, {484,712},   // Workers improving tiles
        {52,65}, {52,735}, {65,735}, {713,735},     // Wonder production and completion
        {52,732}, {65,732}, {713,732}, {499,713},
        {690,737}, {144,690}, {144,737},            // Policies and new citizens
        {500,528}, {500,723}, {528,723}, {723,727}, // Specialists
        {101,517}, {101,729}, {517,729},            // Great Works of Writing
        {60,689}, {665,696}, {665,727},             // Research and Culture
        {41,703}, {86,479}, {51,497}, {704,733},    // Reserves, purchases and growth
        {44,714}, {44,726}, {76,284}, {76,675},     // Training and ranged attacks
        {76,520}, {284,521}, {283,720}, {489,520},
        {490,738}, {148,677}, {505,677}             // Defense and city bombardment
    };
    for(size_t i=0;i<sizeof(pairs)/sizeof(*pairs);++i) {
        const int a=pairs[i][0],b=pairs[i][1];
        if((a==card && draft.owns(player.GetID(),b)) || (b==card && draft.owns(player.GetID(),a))) return 9;
    }
    return 0;
}

// Relative value within a tier. A typical three-point leader preference is
// worth nine points, so it can still outweigh most of these differences.
static int baseValue(int card)
{
    switch(card) {
    case 717: return 10; // Built Different counts past and future regular picks.
    // Broad production, research or policy engines, even off strategy.
    case 480: case 485: case 500: case 690: case 703: case 713: case 727:
        return 7;
    // Reliable tempo, empire-wide yields or decisive combat abilities.
    case 6: case 33: case 41: case 45: case 51: case 57: case 72: case 76:
    case 83: case 139: case 144: case 276: case 284: case 290: case 316:
    case 483: case 489: case 490: case 521: case 528: case 530: case 675:
    case 689: case 696: case 700: case 704: case 715: case 723: case 737:
        return 4;
    // Modest returns or a trigger the AI rarely controls.
    case 42: case 286: case 292: case 296: case 304: case 305: case 307:
    case 325: case 535: case 536: case 537: case 682:
        return -5;
    case 323: case 327: return -9; // Embassy maps, fallout cleanup.
    default: return 0;
    }
}

int ChmDraftAI::timing(int card) const
{
    // Use the hand's award round, including deferred picks and six-round saves.
    // Keep the swing smaller than a synergy or an active emergency.
    const int early=round<=4 ? 5-round : 4-round;
    switch(card) {
    // Expansion, first improvements and wonder races need time to pay back.
    case 31: case 51: case 52: case 65: case 73: case 271: case 295:
    case 320: case 484: case 497: case 499: case 712: case 735:
        return early;
    // Flat early yields and fixed windfalls become small relative to an empire.
    case 6: case 12: case 33: case 270: case 276: case 290:
    case 305: case 307: case 530: case 722:
        return early;
    // Expensive upgrades, established specialists, catch-up buildings and
    // immediate rewards based on past picks or completed policy trees.
    case 59: case 83: case 316: case 525: case 528: case 690: case 717:
    case 718: case 723: case 727:
        return -early;
    default: return 0;
    }
}

int ChmDraftAI::score(int card) const
{
    const char* focus=chm::aiFlavor(card);
    int value=baseValue(card)+timing(card)+priority(focus)+terrain(card)+synergy(card);
    if(war && (!std::strcmp(focus,"FLAVOR_OFFENSE") || !std::strcmp(focus,"FLAVOR_DEFENSE") ||
               !std::strcmp(focus,"FLAVOR_CITY_DEFENSE") || !std::strcmp(focus,"FLAVOR_RANGED") ||
               !std::strcmp(focus,"FLAVOR_MILITARY_TRAINING"))) value+=9;
    if(deficit && (!std::strcmp(focus,"FLAVOR_GOLD") || card==494 || card==707)) value+=10;
    if(unhappy) {
        if(!std::strcmp(focus,"FLAVOR_HAPPINESS") || card==55 || card==139 || card==685) value+=12;
        else if(!std::strcmp(focus,"FLAVOR_GROWTH") || !std::strcmp(focus,"FLAVOR_EXPANSION")) value-=6;
    }
    // Secondary yields and uses matter less than the card's main purpose.
    const char* secondary=0;
    switch(card) {
    case 9: case 16: case 37: case 44: case 59: case 98: case 101: case 283: case 325:
    case 494: case 537: case 691: case 695: case 696: case 707: case 720:
        secondary="FLAVOR_GOLD";break;
    case 31: case 42: case 51: case 65: case 86: case 121: case 319: case 513:
    case 683: case 694: case 697: case 700: case 706: case 712: case 714: case 724: case 726:
        secondary="FLAVOR_PRODUCTION";break;
    case 83: case 484: case 500: case 517: case 665: case 682: case 698: case 723: case 730:
        secondary="FLAVOR_SCIENCE";break;
    case 99: case 271: case 295: case 313: case 497: case 693: case 701: case 732: case 737:
        secondary="FLAVOR_GROWTH";break;
    case 52: case 60: case 100: case 144: case 288: case 320: case 527: case 528: case 713: case 731:
        secondary="FLAVOR_CULTURE";break;
    case 525: case 708: case 727: case 729:
        secondary="FLAVOR_GREAT_PEOPLE";break;
    case 55: case 93: case 139: case 685:
        secondary="FLAVOR_HAPPINESS";break;
    case 76: case 284: case 306: case 520: case 521: case 675: case 679:
        secondary="FLAVOR_OFFENSE";break;
    }
    if(secondary) value+=(priority(secondary)-15)/2;
    if(cities>=3 && (card==295 || card==497 || card==513 || card==685 || card==733)) value+=5;
    if(card==311 && !war) value-=8;
    return value;
}
