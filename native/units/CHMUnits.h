#pragma once
#include "../effects/CHMEffects.h"

class CvUnit;
class CvPlayer;
class FDataStream;

namespace ChmUnits
{
    struct Fallen
    {
        int owner, previousID, turn, type, xp, level, plot;
        std::vector<int> promotions;
    };
    struct State
    {
        std::map<std::pair<int,int>,int> attacks;
        std::vector<Fallen> fallen;
        void Reset();
        void Write(FDataStream& stream) const;
        void Read(FDataStream& stream,bool extended=true);
    };
#if defined(CHM_DEV_PANEL) || defined(CHM_MATCH_VIEW)
    bool IsBeingCaptured(const CvUnit& unit);
#endif
    class CombatScope
    {
    public:
        explicit CombatScope(const CvUnit* captured);
        ~CombatScope();
    private:
        size_t firstFallen;
        bool priorBattle;
        const CvUnit* priorCaptured;
    };
    class SupportScope
    {
    public:
        explicit SupportScope(bool supporting);
        ~SupportScope();
    private:
        bool prior;
    };
    bool Implemented(int card);
    void Pick(CvPlayer& player, ChmEffects::Owned& item);
    bool CanUse(CvPlayer& player, const ChmEffects::Owned& item, int target, int option);
    bool Use(CvPlayer& player, ChmEffects::Owned& item, int target, int option);
    int Infantry(CvPlayer& player);
    int WorldInfantry(CvPlayer& player);
    int ArmyTroop(CvPlayer& player,int stage);
    int GateTroop(CvPlayer& player,int stage);
    bool IsArcheryLine(const CvUnit& unit);
    void OnTrainedOrPurchased(CvUnit& unit);
    void OnCapitalReady(CvPlayer& player);
    void OnTurn(CvPlayer& player);
    int ExtraMoves(const CvUnit& unit);
    // Melee and gunpowder land units.
    bool LandInfantry(const CvUnit& unit);
    int ExtraHealing(const CvUnit& unit);
    void OnBattleKill(CvUnit* winner, CvUnit* loser);
    void RestorePromotions();
    void TrackUnit(ChmEffects::Owned& source,const CvUnit& unit,int progress);
    ChmEffects::Owned* FindTrackedUnit(int card,int player,int id,int& index);
    void TransferPromotionProgress(int player,int id,CvUnit& unit);
    void OnUpgrade(const CvUnit& oldUnit, CvUnit& newUnit);
    int GlassAttack(const CvUnit& unit,bool ranged);
    int GlassIncoming(const CvUnit& unit);
    int ThirdAttack(const CvUnit& attacker,const CvUnit* defender);
    int AttackBonus(const CvUnit& attacker,const CvUnit* defender,bool ranged);
    int IncomingDamage(const CvUnit* unit,int damage);
    void CombatDeath(const CvUnit& unit);
    void AfterAttack(int player,int unit,bool targetedMilitary,bool melee);
}
