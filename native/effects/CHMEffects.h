#pragma once
#include <map>
#include <string>
#include <vector>

class CvPlayer;
class CvUnit;
class CvCity;
class CvPlot;
class FDataStream;
namespace ChmUnits { struct State; }

namespace ChmEffects
{
    struct Owned
    {
        int player, card, stage, charges, target;
        int aux, lastTurn;
        std::vector<int> usedTargets;
        std::map<int,int> cityCredits;
    };

    struct Grant
    {
        int player, unit, promotion, experience, sourceCard;
    };

    struct Amounts
    {
        int byStage[8];
        bool speedScaled;
    };

    class State
    {
    public:
        void Reset();
        void Read(FDataStream& stream,bool extended=true);
        void Write(FDataStream& stream) const;
        void Add(const Owned& item);
        void Remove(int player,int card);
        Owned* Find(int player, int card);
        int Value(int card, const char* name, int stage);
        std::map<int,int> PendingGrants(int player,int elapsed,const ChmUnits::State& units) const;
        std::map<int, std::vector<int> > lastCapitalYields;
        std::vector<Owned> owned;
        std::vector<Grant> grants;
        std::map<int, std::vector<int> > firstFoundedPlots;
    private:
        std::vector<std::vector<int> > ownedIndex;
        std::map<std::pair<int, std::string>, Amounts> parameters;
    };

    int SpeedAmount(int quickAmount);
    bool Implemented(int cardID);
    int Value(int cardID, const char* name, int stage);
    enum RewardKind { RewardUnit, RewardGold };
    void ReportReward(const CvPlayer& player, int card, RewardKind kind, int amount, int unit = -1);
    void ReportUnits(const CvPlayer& player, int card, const std::map<int,int>& counts);
    // Tells the owner's panel that card chose, created or moved this unit, so the map can show it.
    void ReportUnit(const CvUnit& unit, int card);
    // An accepted action that targets one of the player's own units reports that unit.
    void ReportChosenUnit(CvPlayer& player, int card, int target, int option);
    // A card effect's random choice for its holder, from that seat's saved stream.
    int Random(int player, int exclusive, const char* label);
    void OnPicked(CvPlayer& player, int cardID, int stage, int prize);
    int Remaining(CvPlayer& player, int cardID);
    struct Preview { int gold, food, production, faith, unit; };
    bool PreviewUse(CvPlayer& player,int card,int target,int option,Preview& preview);
    bool CanUse(CvPlayer& player, int cardID, int target, int option);
    bool Use(CvPlayer& player, int cardID, int target, int option);
    void OnTurnStart(CvPlayer& player);
    void OnCapitalReady(CvPlayer& player);
    void OnCityReady(CvPlayer& player);
    int CivilizationUnit(CvPlayer& player, const char* unitClass);
    void QueueClass(CvPlayer& player, const char* unitClass, const char* promotion = NULL);
    // A unit that arrives later, reported as the card's reward when it is placed.
    void QueueReward(CvPlayer& player, int card, const char* unitClass);
    void QueueReward(CvPlayer& player, int card, int unit, int promotion = -1, int experience = 0);
    void QueueType(CvPlayer& player, int unit, int promotion = -1, int experience = 0);
    // New units only. Conversions and revivals retain the original unit's training.
    CvUnit* CreateRewardUnit(CvPlayer& player,int card,int unit,const CvCity* origin = 0);
    CvPlot* FindGrantPlot(const CvPlayer& player, int unit, const CvCity* origin = 0);
    void BanWonder(CvPlayer& player,const char* buildingType);
    void MigrateEightRoundBonuses();
    void MigrateAuditRetunes();
    int Happiness(int player);
    bool HasPalace(const CvCity& city);
    int PalaceYield(const CvCity& city, int yield);
    int WorldWonderProduction(const CvCity& city);
    void OnTechAcquired(int team, int tech);
    void OnEraEntered(int team);
    void OnEligibleOrderCompleted(CvPlayer& player);
}
