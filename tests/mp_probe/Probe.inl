// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// Included in civ5-headless's HHNewGame.cpp. One real BNW DLL per process.
namespace
{
    int ProbeSeed(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        ICvRandom1* current = game.pGame->GetRandomNumberGenerator();
        lua_pushnumber(L, current->GetSeed());
        current->Destroy();
        return 1;
    }

    // Keep the last agreed generator on this game thread. CopyFrom preserves
    // call counts as well as the seed. Reset would lose that information.
    struct ProbeRandom
    {
        int turn;
        unsigned int index;
        ICvRandom1* saved;
        unsigned long next;

        void request(HHNewGameInterfaces& game, const char* command)
        {
            ICvRandom1* current = game.pGame->GetRandomNumberGenerator();
            const int now = game.pGame->GetGameTurn();
            int issued;
            unsigned long observed, expected;
            if (!strcmp(command, "rng mark")) {
                if (!saved) {
                    index = game.pContext->CreateRandomNumberGenerator();
                    saved = game.pContext->GetRandomNumberGenerator(index);
                }
                turn = now;
                saved->CopyFrom(current);
                saved->Get(100, "CHM probe one draw on copy");
                next = saved->GetSeed();
                saved->CopyFrom(current);
                printf("PEER {\"seed\":%lu,\"next\":%lu}\n", saved->GetSeed(), next);
            } else if (!strcmp(command, "rng fault")) {
                current->Get(100, "CHM probe discarded draw");
                printf("PEER %lu\n", current->GetSeed());
            } else if (!strcmp(command, "rng check") && saved && now == turn) {
                const bool same = game.pContext->RandomNumberGeneratorSyncCheck(
                    game.pPreGame->activePlayer(), saved, false);
                printf("PEER %s\n", same ? "true" : "false");
            } else if (sscanf_s(command, "rng repair %d %lu %lu", &issued, &observed, &expected) == 3) {
                const bool apply = saved && now == turn && issued == turn && observed == next &&
                    current->GetSeed() == observed && saved->GetSeed() == expected;
                if (apply) current->CopyFrom(saved);
                printf("PEER %s\n", apply ? "true" : "false");
            } else puts("ERROR invalid random check");
            current->Destroy();
            fflush(stdout);
        }
    };

    int ProbeSelect(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        int id = luaL_checkint(L, 1);
        ICvPlayer1* player = game.pGame->GetPlayer(game.pPreGame->activePlayer());
        ICvUnit1* unit = player ? player->GetUnit(id) : NULL;
        if (unit) {
            game.pGame->SelectUnit(unit, true, false, false);
            unit->Destroy();
        }
        if (player) player->Destroy();
        lua_pushboolean(L, unit != NULL);
        return 1;
    }

    int ProbeNativeSends(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        lua_pushinteger(L, game.pEngine->ProbeNativeSends());
        return 1;
    }

    int ProbeMission(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        int unit = luaL_checkint(L, 1);
        MissionTypes mission = (MissionTypes)luaL_checkint(L, 2);
        int x = luaL_checkint(L, 3), y = luaL_checkint(L, 4);
        PlayerTypes owner = (PlayerTypes)luaL_optint(L, 5, game.pPreGame->activePlayer());
        ICvNetMessageHandler1* orders = game.pContext->GetNetMessageHandler();
        if (!orders) return luaL_error(L, "Missing mission handler");
        orders->ResponsePushMission(owner, unit, mission, x, y, 0, false);
        orders->Destroy();
        return 0;
    }

    int ProbeAutoMission(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        const PlayerTypes owner = (PlayerTypes)luaL_checkint(L, 1);
        const int id = luaL_checkint(L, 2);
        ICvNetMessageHandler1* orders = game.pContext->GetNetMessageHandler();
        if (!orders) return luaL_error(L, "Missing mission handler");
        orders->ResponseAutoMission(owner, id);
        orders->Destroy();
        return 0;
    }

    static int probeCityReceipts;
    int ProbeCityOrder(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        const int* order = game.pEngine->ProbeCityOrder();
        for (int i = 0; i < 8; ++i) lua_pushinteger(L, order[i]);
        lua_pushinteger(L, probeCityReceipts);
        return 9;
    }

    int ProbeProduce(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        const int city = luaL_checkint(L, 1), item = luaL_checkint(L, 2);
        const OrderTypes kind = (OrderTypes)luaL_optint(L, 4, ORDER_TRAIN);
        PlayerTypes owner = (PlayerTypes)luaL_optint(L, 3, game.pPreGame->activePlayer());
        ICvNetMessageHandler1* orders = game.pContext->GetNetMessageHandler();
        if (!orders) return luaL_error(L, "Missing city handler");
        orders->ResponseCityPushOrder(owner, city, kind, item, false, false, true);
        ++probeCityReceipts;
        orders->Destroy();
        return 0;
    }

    int ProbeRemoteDraft(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        // Deliver the same MoveGreatWorks payload as ChmEngine::sendCommand.
        const PlayerTypes owner = (PlayerTypes)luaL_checkint(L, 1);
        const int command = lua_toboolean(L, 2) ? 1171 : 1172;
        game.pEngine->sendMoveGreatWorks(owner, luaL_checkint(L, 3), luaL_checkint(L, 4),
                                        luaL_checkint(L, 5), 0, 0, command);
        return 0;
    }

    // Every living human must end the turn. The slot of an eliminated player
    // is closed, and computer players never send a completion.
    unsigned ProbeLivingSeats(HHNewGameInterfaces& game)
    {
        unsigned living = 0;
        for (int i = 0; i < 8; ++i) {
            if (game.pPreGame->slotStatus((PlayerTypes)i) != SS_TAKEN) continue;
            ICvPlayer1* player = game.pGame->GetPlayer((PlayerTypes)i);
            if (player->IsAlive()) living |= 1u << i;
            player->Destroy();
        }
        return living;
    }

    int ProbeReady(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        lua_pushboolean(L, game.pEngine->HasReceivedTurnComplete((PlayerTypes)luaL_checkint(L, 1)));
        return 1;
    }

    int ProbeComplete(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        game.pEngine->ProbeTurnComplete((PlayerTypes)luaL_checkint(L, 1));
        // Existing scripted duels deliver TurnAllComplete with the last remote
        // completion. Manual controls test the two engine messages separately.
        if (!lua_toboolean(L, 2)) game.pEngine->ProbeTurnAllComplete(ProbeLivingSeats(game));
        return 0;
    }

    int ProbeReopen(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        lua_pushboolean(L, game.pEngine->ProbeTurnReopen((PlayerTypes)luaL_checkint(L, 1)));
        return 1;
    }

    int ProbeTurnAllComplete(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        lua_pushboolean(L, game.pEngine->ProbeTurnAllComplete(ProbeLivingSeats(game)));
        return 1;
    }

    int ProbeTurnStatus(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        lua_pushinteger(L, game.pEngine->ProbeTurnSends());
        lua_pushboolean(L, game.pEngine->HasReceivedTurnComplete((PlayerTypes)0));
        lua_pushboolean(L, game.pEngine->HasReceivedTurnComplete((PlayerTypes)1));
        lua_pushboolean(L, game.pEngine->HasReceivedTurnAllCompleteFromAllPlayers());
        lua_pushinteger(L, game.pEngine->ProbeAutoRequests());
        lua_pushinteger(L, game.pEngine->ProbeUnready(false));
        lua_pushinteger(L, game.pEngine->ProbeUnready(true));
        return 7;
    }

    int ProbeShiftEnter(lua_State* L)
    {
        HHNewGameInterfaces& game = *static_cast<HHNewGameInterfaces*>(lua_touserdata(L, lua_upvalueindex(1)));
        const int action = game.pGame->GetAction(luaL_checkint(L, 1), false, true, false);
        if (action >= 0) game.pGame->HandleAction(action);
        lua_pushinteger(L, action);
        return 1;
    }

    void ProbeSecondHuman(HHNewGameInterfaces& game)
    {
        // A loaded human may still be waiting for the previous turn to end.
        // Only the generated fixture needs to convert its AI player.
        // Leave the closed slot of an eliminated player alone.
        const SlotStatus status = game.pPreGame->slotStatus((PlayerTypes)1);
        if (status == SS_TAKEN || status == SS_CLOSED) return;
        game.pPreGame->setSlotStatus((PlayerTypes)1, SS_TAKEN);
        ICvPlayer1* rome = game.pGame->GetPlayer((PlayerTypes)1);
        if (!rome->IsTurnActive()) rome->SetTurnActive(true, false);
        rome->Destroy();
    }

    void ProbeFrame(HHNewGameInterfaces& game, HHNewGameResult& result)
    {
        game.pEngine->SetInGameCoreUpdate(true);
        game.pGame->Update();
        game.pEngine->SetInGameCoreUpdate(false);
        game.pEngine->EndOfUpdate();
        HHDeliverNetMessages(game);
        NotificationAdded(game);
        HHGetProfiles().RunHook(*game.pScripts, "ui-frame", NULL);
        ShowQueuedPopups(game, result);
        HumanTurnFrame(game);
        ++result.iUpdates;
    }

    bool ProbeBusyUnit(HHNewGameInterfaces& game)
    {
        const unsigned living = ProbeLivingSeats(game);
        for (int i = 0; i < 8; ++i) {
            if (!(living & (1u << i))) continue;
            ICvPlayer1* player = game.pGame->GetPlayer((PlayerTypes)i);
            const bool busy = player->HasBusyUnit();
            player->Destroy();
            if (busy) return true;
        }
        return false;
    }

    bool ProbeRun(HHNewGameInterfaces& game, HHNewGameResult& result)
    {
        const char* mode = getenv("CHM_TEST_MP");
        if (mode && !strcmp(mode, "saved")) {
            // The exporter must preserve the network game type in the serialized
            // pregame too. Never force it for this test.
            if (game.pPreGame->gameType() != GAME_NETWORK_MULTIPLAYER) {
                result.error = "Expected a native network game after load";
                return false;
            }
        } else if (mode) game.pPreGame->setGameType(GAME_NETWORK_MULTIPLAYER);
        const char* seat = getenv("CHM_TEST_SEAT");
        if (seat) {
            ProbeSecondHuman(game);
            game.pPreGame->setActivePlayer((PlayerTypes)(*seat >= '1' && *seat <= '7' ? *seat - '0' : 0));
        }
        HHScriptSystem& scripts = *game.pScripts;
        lua_State* L = HHLuaCreateUIContext(scripts, "InGame", false);
        if (!L) { result.error = "InGame context unavailable"; return false; }
        lua_pushlightuserdata(L, &game);
        lua_pushcclosure(L, ProbeMission, 1);
        lua_setglobal(L, "ProbeMission");
        lua_pushlightuserdata(L, &game);
        lua_pushcclosure(L, ProbeSelect, 1);
        lua_setglobal(L, "ProbeSelect");
        lua_pushlightuserdata(L, &game);
        lua_pushcclosure(L, ProbeNativeSends, 1);
        lua_setglobal(L, "ProbeNativeSends");
        lua_pushlightuserdata(L, &game);
        lua_pushcclosure(L, ProbeSeed, 1);
        lua_setglobal(L, "ProbeSeed");
        lua_pushlightuserdata(L, &game);
        lua_pushcclosure(L, ProbeProduce, 1);
        lua_setglobal(L, "ProbeProduce");
        lua_pushlightuserdata(L, &game);
        lua_pushcclosure(L, ProbeProduce, 1);
        lua_setglobal(L, "ProbeTrain");
        lua_pushlightuserdata(L, &game);
        lua_pushcclosure(L, ProbeCityOrder, 1);
        lua_setglobal(L, "ProbeCityOrder");
        if (seat) {
            lua_pushlightuserdata(L, &game);
            lua_pushcclosure(L, ProbeAutoMission, 1);
            lua_setglobal(L, "ProbeAutoMission");
            lua_pushlightuserdata(L, &game);
            lua_pushcclosure(L, ProbeRemoteDraft, 1);
            lua_setglobal(L, "ProbeRemoteDraft");
            lua_pushlightuserdata(L, &game);
            lua_pushcclosure(L, ProbeComplete, 1);
            lua_setglobal(L, "ProbeComplete");
            lua_pushlightuserdata(L, &game);
            lua_pushcclosure(L, ProbeReopen, 1);
            lua_setglobal(L, "ProbeReopen");
            lua_pushlightuserdata(L, &game);
            lua_pushcclosure(L, ProbeTurnAllComplete, 1);
            lua_setglobal(L, "ProbeTurnAllComplete");
        }
        // A locally loaded client has no forced seat. Observe any native
        // completions and exercise the same Shift+Enter binding there too.
        lua_pushlightuserdata(L, &game);
        lua_pushcclosure(L, ProbeTurnStatus, 1);
        lua_setglobal(L, "ProbeTurnStatus");
        lua_pushlightuserdata(L, &game);
        lua_pushcclosure(L, ProbeReady, 1);
        lua_setglobal(L, "ProbeReady");
        lua_pushlightuserdata(L, &game);
        lua_pushcclosure(L, ProbeShiftEnter, 1);
        lua_setglobal(L, "ProbeShiftEnter");
        if (!scripts.RunFile(L, HHGetPaths().run + "peer.lua"))
        {
            result.error = "Cannot load peer.lua";
            return false;
        }
        HHFireUIEvent(scripts, "LoadScreenClose", std::string());
        game.pGame->SetPausePlayer(NO_PLAYER);
        HHDeliverNetMessages(game);
        result.iStartTurn = game.pGame->GetGameTurn();
        // Normal tests advance only on request. The live relay also receives
        // game-thread callbacks while the input pipe is idle.
        HANDLE input = GetStdHandle(STD_INPUT_HANDLE);
        const bool live = getenv("CHM_TEST_LIVE_FRAMES") && GetFileType(input) == FILE_TYPE_PIPE;
        if (live) setvbuf(stdin, NULL, _IONBF, 0);
        DWORD frame = GetTickCount();
        char line[4096]; // A trade can list many items and a name is in hexadecimal.
        ProbeRandom random = {};
        for (;;)
        {
            if (live) {
                DWORD available = 0;
                while (PeekNamedPipe(input, NULL, 0, NULL, &available, NULL) && !available) {
                    const DWORD now = GetTickCount();
                    if (now - frame >= 16) {
                        ProbeFrame(game, result);
                        frame = now - frame < 32 ? frame + 16 : now;
                    } else Sleep(1);
                }
                if (!available) break;
            }
            if (!fgets(line, sizeof(line), stdin)) break;
            line[strcspn(line, "\r\n")] = 0;
            if (!strcmp(line, "close")) break;
            // Queue each test gesture ahead of time. Windows can wake the
            // two idle pipe readers a timer tick apart. Neither the mission
            // clock nor the network helper sees this requested time.
            if (live && !strncmp(line, "at ", 3)) {
                char* command;
                const double at = strtod(line + 3, &command);
                LARGE_INTEGER clock, rate;
                QueryPerformanceFrequency(&rate);
                QueryPerformanceCounter(&clock);
                if (*command != ' ' || at - clock.QuadPart * 1000.0 / rate.QuadPart > 1000) {
                    puts("ERROR invalid test gesture time");
                    fflush(stdout);
                    continue;
                }
                memmove(line, command + 1, strlen(command + 1) + 1);
                const LONGLONG deadline = (LONGLONG)(at * rate.QuadPart / 1000.0);
                while (clock.QuadPart < deadline) {
                    if (deadline - clock.QuadPart > rate.QuadPart / 50) Sleep(1);
                    else SwitchToThread();
                    QueryPerformanceCounter(&clock);
                }
            }
            if (!strncmp(line, "rng ", 4)) {
                random.request(game, line);
                continue;
            }
            if (!strcmp(line, "seat save")) {
                // The retail network-save menu would create a native lobby.
                // Serialize a local load with the real human slots and room
                // marker. Only this private copy uses the local game type.
                const char* room = getenv("CHM_TEST_ROOM");
                if (!room || strlen(room) != 32 || !seat || strcmp(seat, "server") ||
                    game.pPreGame->gameType() != GAME_NETWORK_MULTIPLAYER) {
                    puts("ERROR expected the dedicated game");
                    fflush(stdout);
                    continue;
                }
                const CvString name = game.pPreGame->gameName();
                const bool internet = game.pPreGame->isInternetGame();
                const std::string marker = std::string("CHM-") + room;
                game.pPreGame->setGameName(CvString(marker.c_str()));
                game.pPreGame->setGameType(GAME_SINGLE_PLAYER);
                const bool saved = HHSaveNamed("Client");
                game.pPreGame->setGameType(GAME_NETWORK_MULTIPLAYER);
                game.pPreGame->setInternetGame(internet);
                game.pPreGame->setGameName(name);
                ICvRandom1* current = game.pGame->GetRandomNumberGenerator();
                if (saved) printf("PEER {\"turn\":%d,\"seed\":%lu}\n", game.pGame->GetGameTurn(), current->GetSeed());
                else puts("ERROR client save failed");
                current->Destroy();
                fflush(stdout);
                continue;
            }
            // Read a private hand or outgoing SDK archive for another human
            // on the referee without advancing a simulation step.
            int other = 0;
            if (seat && !strcmp(seat, "server")) {
                static const char* reads[] = {"duel view ", "sync ", "sync city "};
                for (int i = 0; i < 3; ++i) {
                    const size_t size = strlen(reads[i]);
                    if (strncmp(line, reads[i], size) || line[size] < '1' || line[size] > '7' || line[size+1]) continue;
                    other = line[size] - '0';
                    if (i) line[size-1] = 0;
                }
            }
            // Sample or clear the outgoing archive without applying a queued correction.
            if (!strcmp(line, "sync") || !strcmp(line, "clear") ||
                !strcmp(line, "sync city") || !strcmp(line, "clear city"))
            {
                ICvNetworkSyncronization1* sync = game.pContext->GetNetworkSyncronizer();
                if (!sync) { puts("ERROR missing sync"); fflush(stdout); continue; }
                if (other) game.pPreGame->setActivePlayer((PlayerTypes)other);
                if (!strcmp(line, "sync")) sync->SyncUnits();
                else if (!strcmp(line, "sync city")) sync->SyncCities();
                else if (!strcmp(line, "clear city")) sync->ClearCityDeltas();
                else sync->ClearUnitDeltas();
                sync->Destroy();
                strcpy(line, "state");
            }
            else if (other) game.pPreGame->setActivePlayer((PlayerTypes)other);
            else if (strncmp(line, "duel view", 9)) ProbeFrame(game, result);
            if (!strcmp(line, "save"))
            {
                if (HHSaveNamed("Probe")) puts("PEER saved");
                else puts("ERROR save failed");
            }
            else
            {
                if (!strcmp(line, "contest setup")) ProbeSecondHuman(game);
                lua_getglobal(L, "ProbeRequest");
                lua_pushstring(L, line);
                int status = lua_pcall(L, 1, 1, 0);
                if (other) game.pPreGame->setActivePlayer((PlayerTypes)0);
                std::string response(lua_tostring(L, -1));
                lua_pop(L, 1);
                HHDeliverNetMessages(game);
                // A warrior can already be on the destination while its SDK
                // activity is still MISSION. Finish the move before End Turn
                // or a comparison, regardless of how many UI reads each seat made.
                if (!status && (!strcmp(line, "duel prepare") || !strcmp(line, "duel prepare manual") ||
                                !strncmp(line, "duel found ", 11) || !strncmp(line, "duel resume ", 12))) {
                    for (int tick = 0; ProbeBusyUnit(game); ++tick) {
                        if (tick == 2000) {
                            status = 1;
                            response = "Unit still busy after resolving a human move";
                            break;
                        }
                        ProbeFrame(game, result);
                    }
                }
                fprintf(stdout, "%s %s\n", status ? "ERROR" : "PEER", response.c_str());
            }
            fflush(stdout);
        }
        if (random.saved) {
            random.saved->Destroy();
            game.pContext->DestroyRandomNumberGenerator(random.index);
        }
        result.iTurnsPlayed = game.pGame->GetGameTurn();
        return true;
    }
}
