// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// A prepared local save supplies the existing human slots. The normal
// single-player loader owns the process. Only this private GameCore runs MP.
#include "CvGameCoreDLLPCH.h"
#include "BoundSeat.h"
#include "MissionGate.h"
#include "CvPreGame.h"
#include "CvMap.h"
#include "CvPlayer.h"
#include "CvTeam.h"
#include "Lua/CvLuaSupport.h"

namespace BoundSeat
{
    namespace
    {
        Settings current = {};
        bool allowsTools = false;
        int announcedTurn = -1, openedTurn = -1;
        LONGLONG opens = 0;
        struct Clock { int turn, length, flags; LONGLONG at; } clock = {};
        enum { PAUSED = 1, EXPIRED = 2 };

        double milliseconds()
        {
            LARGE_INTEGER now, frequency;
            QueryPerformanceFrequency(&frequency);
            QueryPerformanceCounter(&now);
            return now.QuadPart * 1000.0 / frequency.QuadPart;
        }

        bool assignment(const char* marker, int turn, unsigned long seed, Settings& out)
        {
            // Steam starts the game in its own environment. The launcher
            // publishes only the assignment for this process and this save.
            char name[48];
            sprintf_s(name, sizeof(name), "Local\\CHM.Seat.%lu", GetCurrentProcessId());
            HANDLE file = OpenFileMappingA(FILE_MAP_READ, FALSE, name);
            if (!file) return false;
            const Settings* data = (const Settings*)MapViewOfFile(file, FILE_MAP_READ, 0, 0, sizeof(Settings));
            CloseHandle(file);
            if (!data) return false;
            const bool match = data->turn == turn &&
                // The watcher's save is the server's own, which carries no note of its seed.
                (data->seed == seed || data->seat == WATCHER) && !memcmp(data->room, marker + 4, 32);
            if (match) out = *data;
            UnmapViewOfFile(data);
            return match;
        }
    }

    bool load()
    {
        reset();
        CvGame& game = GC.getGame();
        // Only CvGame::Read calls this. DX11 sets GAME_LOADED later than
        // the SDK host. The launcher assignment must match this exact save.
        if (CvPreGame::gameType() != GAME_SINGLE_PLAYER || game.isOption(GAMEOPTION_NEW_RANDOM_SEED) ||
            CvPreGame::isPitBoss()) return false;
        const char* marker = CvPreGame::gameName().GetCString();
        // Only the server's watching connection hands out a save marked CHW, or CHT with the tools of a tournament match.
        const bool tools = marker && !strncmp(marker, "CHT-", 4), watcher = tools || (marker && !strncmp(marker, "CHW-", 4));
        if (!marker || (!watcher && strncmp(marker, "CHM-", 4)) || strlen(marker + 4) != 32 ||
            strspn(marker + 4, "0123456789abcdef") != 32) return false;
        Settings s = {};
        if (!assignment(marker, game.getGameTurn(), game.getJonRand().getSeed(), s) ||
            s.seats < 2 || s.seats > MAX_SEATS || s.sequence <= 0 ||
            (watcher ? s.seat != WATCHER || s.held : s.seat < 0 || s.seat >= s.seats) || s.missionPort <= 0 || s.missionPort > 65535 ||
            s.turnPort <= 0 || s.turnPort > 65535) return false;
        // The last player to end a turn is held until every game agrees.
        const int all = (1 << s.seats) - 1;
        if (s.completed < 0 || s.completed >= all ||
            (s.held && (s.held != 1 || s.completed != (all ^ (1 << s.seat))))) return false;
        // An elimination closes that player's native slot before the match
        // ends. The assigned survivor must still own a human slot.
        for (int i = 0; i < MAX_MAJOR_CIVS; ++i) {
            const PlayerTypes p = (PlayerTypes)i;
            if (i < s.seats && i != s.seat && CvPreGame::slotStatus(p) == SS_CLOSED) continue;
            if (i < s.seats ? CvPreGame::slotStatus(p) != SS_TAKEN : CvPreGame::isHuman(p)) return false;
        }
        if (watcher) {
            // As in Civ V's own observer mode, but only in this copy. The slot
            // was never in play and the server's game knows nothing of it.
            const PlayerTypes slot = (PlayerTypes)(MAX_MAJOR_CIVS - 1);
            if (s.seats > slot || CvPreGame::slotStatus(slot) == SS_COMPUTER) return false;
            CvPreGame::setSlotStatus(slot, SS_OBSERVER);
            // Civ V gives its own observers a civilization, and its screens look
            // up the name and colors of whoever plays on this PC.
            if (CvPreGame::civilization(slot) == NO_CIVILIZATION) {
                CvPreGame::setCivilization(slot, CvPreGame::civilization((PlayerTypes)0));
                CvPreGame::setLeaderHead(slot, CvPreGame::leaderHead((PlayerTypes)0));
                CvPreGame::setPlayerColor(slot, CvPreGame::playerColor((PlayerTypes)0));
            }
        }
        current = s;
        allowsTools = tools;
        return true;
    }

    bool watches() { return active() && current.seat == WATCHER; }

    bool tools() { return watches() && allowsTools; }

    int player() { return watches() ? MAX_MAJOR_CIVS - 1 : current.seat; }

    static TeamTypes observerTeam()
    {
        if (!watches()) return NO_TEAM;
        const TeamTypes team = GET_PLAYER((PlayerTypes)player()).getTeam();
        return team != NO_TEAM && !GET_TEAM(team).isAlive() ? team : NO_TEAM;
    }

    // The minimap reads terrain before the first live frame. Give only the
    // unused observer team vision, without rewards or news for discoveries.
    void prepareObserverMap()
    {
        const TeamTypes team = observerTeam();
        if (team == NO_TEAM) return;
        CvMap& map = GC.getMap();
        for (int i = 0; i < map.numPlots(); ++i) map.plotByIndexUnchecked(i)->ChmShowTo(team);
    }

    bool refreshObserverMap()
    {
        if (observerTeam() == NO_TEAM) return false;
        if (!GC.IsGraphicsInitialized()) return true;
        CvMap& map = GC.getMap();
        for (int i = 0; i < map.numPlots(); ++i) {
            CvPlot* plot = map.plotByIndexUnchecked(i);
            plot->updateSymbols();
            plot->updateFog();
            plot->updateVisibility();
        }
        GC.GetEngineUserInterface()->setDirty(MinimapSection_DIRTY_BIT, true);
        return true;
    }

    void reset()
    {
        current.sequence = 0;
        announcedTurn = openedTurn = -1;
        memset(&clock, 0, sizeof(clock));
    }

    void setClock(int turn, unsigned low, int high, int length, int flags)
    {
        if (!active()) return;
        const bool before = paused();
        clock.turn = turn;
        clock.at = ((LONGLONG)high << 32) | low;
        clock.length = length;
        clock.flags = flags;
        // Buttons read the held state. Redraw them when it changes.
        if (before != paused()) GC.GetEngineUserInterface()->setDirty(GameData_DIRTY_BIT, true);
    }

    bool paused() { return active() && (clock.flags & PAUSED); }

    bool expired()
    {
        return active() && (clock.flags & EXPIRED) && clock.turn == GC.getGame().getGameTurn();
    }

    // Milliseconds left and the full length, or nothing on an untimed turn.
    int turnClock(lua_State* L)
    {
        if (!active()) return 0;
        lua_pushboolean(L, paused());
        if (clock.length <= 0 || clock.turn != GC.getGame().getGameTurn()) return 1;
        const double left = paused() ? (double)clock.at : clock.at - milliseconds();
        lua_pushnumber(L, left > 0 ? left : 0);
        lua_pushinteger(L, clock.length);
        return 3;
    }

    bool announce(int turn, unsigned low, int high)
    {
        if (high < 0 || (!high && !low)) return false;
        const LONGLONG target = ((LONGLONG)high << 32) | low;
        if (announcedTurn == turn) return target == opens;
        announcedTurn = turn;
        opens = target;
        return true;
    }

    // Check the same monotonic clock as the helper on each input, including
    // clicks between game updates. No early choice gets a place in the queue.
    bool waiting()
    {
        if (!active()) return false;
        if (watches() || paused()) return true;
        const int turn = GC.getGame().getGameTurn();
        if (openedTurn == turn) return false;
        if (announcedTurn != turn) return true;
        return milliseconds() < opens;
    }

    void update()
    {
        if (!active() || openedTurn == GC.getGame().getGameTurn() || waiting()) return;
        const bool loaded = openedTurn < 0 && GC.getGame().getGameTurn() == current.turn;
        openedTurn = GC.getGame().getGameTurn();
        if (loaded) {
            MissionGate::restoreCaptures();
            MissionGate::showUnitChoice(true);
        }
        // Refresh CHM controls once, even when the player has been idle.
        GC.GetEngineUserInterface()->setDirty(GameData_DIRTY_BIT, true);
    }

    bool active() { return current.sequence != 0; }

    // The referee and the test clients have no assignment. A computer player
    // is not a seat, and an eliminated player keeps theirs.
    bool isSeat(int id)
    {
        if (id < 0 || id >= MAX_SEATS) return false;
        if (active()) return id < current.seats;
        return CvPreGame::slotStatus((PlayerTypes)id) != SS_COMPUTER && GET_PLAYER((PlayerTypes)id).isEverAlive();
    }

    int seats()
    {
        int count = 0;
        while (isSeat(count)) ++count;
        return count;
    }

    int countSeats(lua_State* L)
    {
        lua_pushinteger(L, seats());
        return 1;
    }

    static unsigned mix(unsigned n)
    {
        n = (n ^ n >> 16) * 0x7feb352dU;
        n = (n ^ n >> 15) * 0x846ca68bU;
        return n ^ n >> 16;
    }

    // Every copy works the order out from the seeds in the match's save. That
    // takes nothing from the shared random numbers and needs nothing saved.
    static int inTurn(int place, int turn)
    {
        const int count = seats();
        if (place < 0 || place >= count) return place;
        const unsigned match = mix(CvPreGame::mapRandomSeed() ^ mix(CvPreGame::syncRandomSeed()));
        unsigned lot[MAX_SEATS];
        for (int i = 0; i < count; ++i) lot[i] = mix(match ^ mix(turn * MAX_SEATS + i));
        for (int i = 0; i < count; ++i) {
            int before = 0;
            for (int j = 0; j < count; ++j) before += lot[j] < lot[i] || (lot[j] == lot[i] && j < i);
            if (before == place) return i;
        }
        return place;
    }

    int inTurn(int place) { return inTurn(place, GC.getGame().getGameTurn()); }

    int seatOrder(lua_State* L)
    {
        const int turn = luaL_optint(L, 1, GC.getGame().getGameTurn()), count = seats();
        lua_createtable(L, count, 0);
        for (int i = 0; i < count; ++i) {
            lua_pushinteger(L, inTurn(i, turn));
            lua_rawseti(L, -2, i + 1);
        }
        return 1;
    }

    const Settings& settings() { return current; }
}
