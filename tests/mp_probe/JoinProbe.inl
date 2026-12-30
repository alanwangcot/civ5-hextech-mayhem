// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// The headless host has no FrontEnd. Use its normal save reader and
// compatibility checks for the two BNW menu queries. The load event selects
// a path, and only the driver's normal loadgame branch can open the game.
namespace
{
    HHNewGameInterfaces& MenuGame(lua_State* L)
    {
        return *(HHNewGameInterfaces*)lua_touserdata(L, lua_upvalueindex(1));
    }

    int MenuHeader(lua_State* L)
    {
        const char* path = luaL_checkstring(L, 1);
        HHSaveHeader h;
        std::string error;
        if (!HHReadSaveHeader(path, h, error)) return 0;
        lua_newtable(L);
        lua_pushinteger(L, h.gameType);
        lua_setfield(L, -2, "GameType");
        lua_pushinteger(L, h.turn);
        lua_setfield(L, -2, "TurnNumber");
        return 1;
    }

    int MenuCanLoad(lua_State* L)
    {
        const char* path = luaL_checkstring(L, 1);
        HHLoadRecord record;
        HHNewGameResult result;
        bool ok = HHReadSaveHeader(path, record.header, result.error) &&
                  HHCheckSaveHeader(record, MenuGame(L), result);
        HHLog("CHM menu check: %s", ok ? "compatible" : result.error.c_str());
        lua_pushinteger(L, ok ? 0 : 1);
        return 1;
    }

    int MenuSetType(lua_State* L)
    {
        MenuGame(L).pPreGame->setGameType((GameTypes)luaL_checkint(L, 1));
        return 0;
    }

    int MenuSetInternet(lua_State* L)
    {
        MenuGame(L).pPreGame->setInternetGame(lua_toboolean(L, 1) != 0);
        return 0;
    }

    int MenuSelected(lua_State* L)
    {
        std::string& path = HHGetOptions().loadPath;
        if (!path.empty()) return luaL_error(L, "Duplicate load event");
        path = luaL_checkstring(L, 1);
        HHLog("CHM menu selected %s", path.c_str());
        return 0;
    }

    bool ProbeChooseGame(HHNewGameInterfaces& game, HHNewGameResult& result)
    {
        const char* context = getenv("CHM_TEST_MENU");
        if (!getenv("CHM_TEST_PEER") || !context) return true;
        HHScriptSystem& scripts = *game.pScripts;
        lua_State* L = scripts.CreateLuaThread(context);
        if (!L) return false;
        lua_pushinteger(L, GAME_SINGLE_PLAYER);
        lua_setglobal(L, "MenuSinglePlayer");
        lua_register(L, "MenuHeader", MenuHeader);
        lua_register(L, "MenuSelected", MenuSelected);
        const luaL_Reg callbacks[] = {
            {"MenuCanLoad", MenuCanLoad}, {"MenuSetType", MenuSetType}, {"MenuSetInternet", MenuSetInternet}
        };
        for (size_t i = 0; i < sizeof(callbacks) / sizeof(callbacks[0]); ++i) {
            lua_pushlightuserdata(L, &game);
            lua_pushcclosure(L, callbacks[i].func, 1);
            lua_setglobal(L, callbacks[i].name);
        }
        const int errors = scripts.GetErrorCount();
        const bool ok = scripts.RunFile(L, HHGetPaths().run + "join-menu.lua");
        scripts.FreeLuaThread(L);
        if (!ok || errors != scripts.GetErrorCount() || HHGetOptions().loadPath.empty()) {
            result.error = "No game selected by the CHM menu";
            return false;
        }
        return true;
    }
}
