#pragma once

struct lua_State;

namespace ChmCityYields
{
    // Only the read-only city breakdown excludes these contributions.
    bool Include();
    int LoadEuiTooltip(lua_State* state);
    int LoadEuiTopPanel(lua_State* state);
    int LoadEuiTooltipServer(lua_State* state);
    int GetTollGold(lua_State* state);
    int LoadTechHelp(lua_State* state);
    int LoadTechButtons(lua_State* state);
    int TechOverrides(lua_State* state);
    int HasAugment(lua_State* state);
    class Exclude
    {
    public:
        explicit Exclude(bool exclude = true);
        ~Exclude();
    private:
        bool previous_;
        Exclude(const Exclude&);
        Exclude& operator=(const Exclude&);
    };
}
