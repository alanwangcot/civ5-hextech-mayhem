#pragma once

#ifdef CHM_DEV_PANEL
class CvUnit;
class CvCity;
struct lua_State;

namespace ChmSpectator {
    void Reset();
    int ObserverSnapshot(lua_State* L);
    void Production(const CvCity& city, int applied100, int before100);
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
