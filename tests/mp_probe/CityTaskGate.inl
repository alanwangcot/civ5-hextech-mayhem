// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// City screen buttons outside the capture popup: annex a puppet, start or
// stop razing, put unemployed citizens to work and EUI's automatic production.
    namespace
    {
        bool cityTask(int owner, int id, int task, int item, bool apply)
        {
            if (owner < 0 || owner >= MAX_MAJOR_CIVS || id < 0 || finished()) return false;
            CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
            CvCity* city = player.getCity(id);
            // A city waiting for its capture choice answers that popup first.
            if (!player.isHuman() || !player.isTurnActive() || player.isEndTurn() || TurnGate::closed(owner) ||
                !city || city->GetID() != id || city->getOwner() != owner || city->IsIgnoreCityForHappiness() ||
                Regency::runs(owner)) return false;
            CvCityCitizens* people = city->GetCityCitizens();
            const bool razing = city->IsRazing(), puppet = city->IsPuppet();
            if (task == TASK_REMOVE_SLACKER) {
                // EUI's first slot sends every unemployed citizen at once.
                if (puppet || razing || item < 1 || item > people->GetNumDefaultSpecialists()) return false;
            } else if (task == TASK_SET_AUTOMATED_PRODUCTION) {
                if (puppet || razing || (item != 0 && item != 1) || city->isProductionAutomated() == (item != 0)) return false;
            } else if (item) return false;
            else if (task == TASK_ANNEX_PUPPET) {
                if (!puppet || razing || player.GetPlayerTraits()->IsNoAnnexing()) return false;
            } else if (task == TASK_RAZE) {
                // Venice cannot annex, so its puppets can be razed as they are.
                if ((puppet && !player.GetPlayerTraits()->IsNoAnnexing()) || razing || !player.canRaze(city)) return false;
            } else if (task == TASK_UNRAZE) {
                if (!razing) return false;
            } else return false;
            if (!apply) return true;

            const bool automatic = task == TASK_SET_AUTOMATED_PRODUCTION && item != 0;
            for (int i = task == TASK_REMOVE_SLACKER ? item : 1; i > 0; --i) {
                ApprovedOrder approval(owner);
                CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseCityDoTask(
                    (PlayerTypes)owner, id, (TaskTypes)task, -1, -1, automatic, false, false, false);
            }
            if (task == TASK_ANNEX_PUPPET && !city->isProduction()) city->chooseProduction();
            if (task == TASK_ANNEX_PUPPET) return !city->IsPuppet();
            if (task == TASK_RAZE || task == TASK_UNRAZE) return city->IsRazing() == (task == TASK_RAZE);
            return task == TASK_REMOVE_SLACKER || city->isProductionAutomated() == automatic;
        }
    }

    int submitCityTask(lua_State* L)
    {
        const bool live = liveInput();
        if (live) {
            const int id = luaL_checkint(L, 1), task = luaL_checkint(L, 2), item = luaL_optint(L, 3, 0);
            if (cityTask(liveSeat, id, task, item, false)) submitChoice(liveSeat, -93, id, task, item, 0);
            else orderNotice(liveSeat, "unavailable");
        }
        lua_pushboolean(L, live);
        return 1;
    }
