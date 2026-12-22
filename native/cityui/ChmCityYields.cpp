#include "CvGameCoreDLLPCH.h"
#include "ChmCityYields.h"
#include "Lua/CvLuaSupport.h"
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
    static int LoadTooltip(lua_State* state, const wchar_t* file, const char* source)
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
        const std::string script((std::istreambuf_iterator<char>(input)), std::istreambuf_iterator<char>());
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

    int LoadTechHelp(lua_State* state)
    {
        return LoadTooltip(state, L"Assets/DLC/Expansion2/UI/InGame/TechTree/TechHelpInclude.lua",
            "@Expansion2/UI/InGame/TechTree/TechHelpInclude.lua");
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
