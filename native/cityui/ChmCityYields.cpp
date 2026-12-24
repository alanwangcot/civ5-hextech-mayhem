#include "CvGameCoreDLLPCH.h"
#include "ChmCityYields.h"
#include "Lua/CvLuaSupport.h"
#include "../expansion/ChmSilverGold.h"
#include "../heritage/CHMHeritage.h"
#include "../poolsg/ChmPoolSG.h"
#include "../specials/CHMSpecials.h"
#include "CvPlayerAI.h"
#include "CvUnitClasses.h"
#include "CvBuildingClasses.h"
#include "CvInfos.h"
#include <fstream>
#include <iterator>

namespace ChmCityYields
{
    static __declspec(thread) bool excluded = false;

    bool Include()
    {
        return !excluded;
    }

    // Lua includes resolve by basename. Read the original script by its
    // fixed game-relative path so each wrapper can call the original once.
    static int LoadTooltip(lua_State* state, const wchar_t* file, const char* source, const char* prefix = "")
    {
        wchar_t executable[MAX_PATH];
        const DWORD size = GetModuleFileNameW(NULL, executable, MAX_PATH);
        if (!size || size >= MAX_PATH)
            return 0;
        std::wstring path(executable, size);
        path.erase(path.find_last_of(L"\\/") + 1);
        path += file;
        std::ifstream input(path.c_str(), std::ios::binary);
        if (!input)
            return 0;
        std::string script(prefix);
        script.append(std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>());
        if (luaL_loadbuffer(state, script.data(), script.size(), source) != 0)
        {
            lua_pushnil(state);
            lua_insert(state, -2);
            return 2;
        }
        lua_Debug caller;
        if (lua_getstack(state, 1, &caller) && lua_getinfo(state, "f", &caller))
        {
            lua_getfenv(state, -1);
            lua_remove(state, -2);
            lua_setfenv(state, -2);
        }
        return 1;
    }

    int LoadEuiTooltip(lua_State* state)
    {
        return LoadTooltip(state, L"Assets/DLC/UI_bc1/ToolTips/InfoTooltipInclude.lua",
            "@UI_bc1/ToolTips/InfoTooltipInclude.lua");
    }

    int LoadEuiTopPanel(lua_State* state)
    {
        return LoadTooltip(state, L"Assets/DLC/UI_bc1/TopPanel/TopPanel.lua",
            "@UI_bc1/TopPanel/TopPanel.lua");
    }

    int LoadEuiTooltipServer(lua_State* state)
    {
        return LoadTooltip(state, L"Assets/DLC/UI_bc1/zEUI/EUI_tooltip_server.lua",
            "@UI_bc1/zEUI/EUI_tooltip_server.lua", "local Locale = ...\n");
    }

    int GetTollGold(lua_State* state)
    {
        const PlayerTypes id = GC.getGame().getActivePlayer();
        lua_pushinteger(state, id == NO_PLAYER ? 0 : ChmPoolSG::TollGold(GET_PLAYER(id)));
        return 1;
    }

    int LoadTechHelp(lua_State* state)
    {
        return LoadTooltip(state, L"Assets/DLC/Expansion2/UI/InGame/TechTree/TechHelpInclude.lua",
            "@Expansion2/UI/InGame/TechTree/TechHelpInclude.lua");
    }

    int LoadTechButtons(lua_State* state)
    {
        // Only the button renderer sees the player's class overrides. Neither
        // the shared database nor EUI's cache is modified.
        const char* view = "local GameInfo, GameInfoCache = ...\n";
        if (lua_toboolean(state, 1))
            return LoadTooltip(state, L"Assets/DLC/UI_bc1/ToolTips/TechButtonInclude.lua",
                "@UI_bc1/ToolTips/TechButtonInclude.lua", view);
        return LoadTooltip(state, L"Assets/DLC/Expansion2/UI/InGame/TechTree/TechButtonInclude.lua",
            "@Expansion2/UI/InGame/TechTree/TechButtonInclude.lua", view);
    }

    int HasAugment(lua_State* state)
    {
        const PlayerTypes id = GC.getGame().getActivePlayer();
        lua_pushboolean(state, id != NO_PLAYER && GC.getGame().GetChmEffects().Find(id, luaL_checkint(state, 1)));
        return 1;
    }

    int TechOverrides(lua_State* state)
    {
        lua_newtable(state);
        const PlayerTypes id = GC.getGame().getActivePlayer();
        if (id == NO_PLAYER) return 1;
        const CvPlayer& player = GET_PLAYER(id);
        const CvCivilizationInfo& civ = player.getCivilizationInfo();
        // Match the order of CvPlayer::canTrain, even if two augments
        // affect the same class. Leave tech, resources and obsolescence out.
        for (int i = 0; i < GC.getNumUnitClassInfos(); ++i)
        {
            const CvUnitClassInfo* cls = GC.getUnitClassInfo((UnitClassTypes)i);
            if (!cls) continue;
            const int base = civ.getCivilizationUnits(i);
            if (base == NO_UNIT) continue;
            int unit = ChmSilverGold::ReplaceUnit(player, base);
            unit = ChmSpecials::ReplaceUnit(player, unit);
            unit = ChmHeritage::ReplaceUnit(player, unit);
            if (unit == base) continue;
            lua_pushstring(state, GC.getUnitInfo((UnitTypes)unit)->GetType());
            lua_setfield(state, -2, cls->GetType());
        }
        for (int i = 0; i < GC.getNumBuildingInfos(); ++i)
        {
            const CvBuildingEntry* building = GC.getBuildingInfo((BuildingTypes)i);
            if (!building || !(ChmSilverGold::IsBorrowed(player, i) || ChmSpecials::CanBorrowBuilding(player, i))) continue;
            lua_pushstring(state, building->GetType());
            lua_setfield(state, -2, building->GetBuildingClassInfo().GetType());
        }
        return 1;
    }

    Exclude::Exclude(bool exclude) : previous_(excluded)
    {
        excluded = exclude;
    }

    Exclude::~Exclude()
    {
        excluded = previous_;
    }
}
