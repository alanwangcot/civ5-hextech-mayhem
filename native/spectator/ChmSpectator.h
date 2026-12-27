#pragma once

#if defined(CHM_DEV_PANEL) || defined(CHM_BNW_OBSERVER)
class CvUnit;
class CvCity;
struct lua_State;

namespace ChmSpectator {
#ifdef CHM_BNW_OBSERVER
    // The SDK assigns the captor after melee damage and the death callback.
    class CaptureScope {
        const CvUnit* previous;
    public:
        explicit CaptureScope(const CvUnit* defender);
        ~CaptureScope();
    };
#endif
    void Reset();
    int ObserverSnapshot(lua_State* L);
#ifdef CHM_DEV_PANEL
    int WorldFrame(lua_State* L);
    int WorldStats(lua_State* L);
#endif
    void Production(const CvCity& city, int applied100, int before100);
    void Ruin(int owner);
    void Initial();
    void EndTurn();
    bool Reading();
    void Spend(int owner, int amount, const char* kind, int item = -1, int city = -1,
               const char* label = "", bool faith = false);
    void Purchase(int owner, int amount, int city, int unit, int building, int project, bool faith);
    void Damage(int source, const CvUnit& target, int amount);
    void DirectLoss(int source, const CvUnit& target);
    void DeficitLoss(const CvUnit& unit);
}
#endif
