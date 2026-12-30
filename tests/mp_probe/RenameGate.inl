// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// Names a player types for a city, a unit, the World Congress or a religion.
// The usual fixed order says what is named, and the text follows it in the same
// packet. A religion's name follows the order that founds it (ReligionGate.inl).
    namespace
    {
        const int RENAME = -95;
        enum Named { NAMED_CITY, NAMED_UNIT, NAMED_CONGRESS, NAMED_RELIGION };
        const int MAX_NAME = 127; // bytes, one less than the SDK has for the Congress or a religion
        char typedName[MAX_NAME + 1] = {}, arrivedName[MAX_NAME + 1] = {};
        bool renaming = false;

        // Both skins allow 15 characters for a city or unit, 48 for the Congress and 16 for a religion.
        int nameLimit(int kind) { return kind == NAMED_CONGRESS ? 48 : kind == NAMED_RELIGION ? 16 : 15; }

        bool named(const Order& order) { return order.unit == RENAME || (order.unit == -38 && order.mission > 0); }

        // The bytes in the UTF-8 character at this position, or 0 if a name
        // cannot contain it. The refused marks have a meaning in Civ V's
        // text, in file names or in either skin's own check.
        int nameCharacter(const char* text, int left)
        {
            const unsigned char first = (unsigned char)text[0];
            if (first < 32 || first == 127 || strchr("%\"<>|/\\*?[]{}:", first)) return 0;
            if (first < 128) return 1;
            const int size = first >= 0xC2 && first < 0xE0 ? 2 : first >= 0xE0 && first < 0xF0 ? 3 : first >= 0xF0 && first < 0xF5 ? 4 : 0;
            if (!size || size > left) return 0;
            for (int i = 1; i < size; ++i)
                if (((unsigned char)text[i] & 0xC0) != 0x80) return 0;
            return size;
        }

        bool validName(int kind, const char* text, int length)
        {
            // An empty name gives a unit or religion its ordinary one.
            if (!length) return kind == NAMED_UNIT || kind == NAMED_RELIGION;
            if (length < 0 || length > MAX_NAME) return false;
            int characters = 0;
            bool visible = false;
            for (int at = 0, size; at < length; at += size) {
                size = nameCharacter(text + at, length - at);
                if (!size || ++characters > nameLimit(kind)) return false;
                visible = visible || text[at] != ' ';
            }
            return visible;
        }

        // Keep as many whole characters as fit. EUI would cut one in half.
        int wholeName(int kind, const char* text, int typed)
        {
            int length = 0;
            for (int count = 0; count < nameLimit(kind) && length < typed; ++count) {
                const int size = nameCharacter(text + length, typed - length);
                if (!size) return -1;
                if (length + size > MAX_NAME) break;
                length += size;
            }
            return length;
        }

        // The packet of a held order still needs the name typed for it.
        void keepName(const char* text, int length)
        {
            if (choicePending()) return;
            memcpy(typedName, text, length);
            typedName[length] = 0;
        }

        bool rename(int owner, int kind, int id, const char* text, int length, bool apply)
        {
            if (owner < 0 || owner >= MAX_MAJOR_CIVS || id < 0 || finished() || !validName(kind, text, length)) return false;
            CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
            if (!player.isHuman() || !player.isTurnActive() || player.isEndTurn() || TurnGate::closed(owner)) return false;
            CvString name(std::string(text, length).c_str());
            ICvNetMessageHandler3* handler = static_cast<ICvNetMessageHandler3*>(
                CvDllGameContext::GetSingleton()->GetNetMessageHandler());
            if (kind == NAMED_CITY) {
                CvCity* city = player.getCity(id);
                if (!city || city->getOwner() != owner || !player.isCityNameValid(name, false)) return false;
                if (!apply) return true;
                ApprovedOrder approval(owner);
                renaming = true;
                handler->ResponseRenameCity((PlayerTypes)owner, id, name.c_str());
                renaming = false;
                return name == city->getNameKey();
            }
            if (kind == NAMED_UNIT) {
                CvUnit* unit = player.getUnit(id);
                if (!unit || unit->isDelayedDeath()) return false;
                if (!apply) return true;
                ApprovedOrder approval(owner);
                renaming = true;
                handler->ResponseRenameUnit((PlayerTypes)owner, id, name.c_str());
                renaming = false;
                return name == unit->getNameNoDesc();
            }
            // The host may rename the Congress between its sessions.
            CvLeague* league = GC.getGame().GetGameLeagues()->GetActiveLeague();
            if (kind != NAMED_CONGRESS || !league || league->GetID() != id ||
                !league->CanChangeCustomName((PlayerTypes)owner)) return false;
            if (!apply) return true;
            ApprovedOrder approval(owner);
            handler->ResponseLeagueEditName((LeagueTypes)id, (PlayerTypes)owner, name.c_str());
            return true;
        }

        // A normal selection, with the name after it.
        void transmit(const Selection& selection)
        {
            struct { Selection head; char text[MAX_NAME + 1]; } packet;
            packet.head = selection;
            memcpy(packet.text, typedName, sizeof(typedName));
            const int size = sizeof(Selection) + (named(selection.order) ? (int)strlen(typedName) : 0);
            if (channel != INVALID_SOCKET && send(channel, (const char*)&packet, size, 0) == SOCKET_ERROR)
                sendError = WSAGetLastError();
        }
    }

    // The engine may strip characters that the headless server keeps. A name
    // that passed the check above is stored as approved on every copy.
    bool namingApproved() { return renaming; }

    static bool applyChoice(const Order& order, bool prior, const unsigned long* seed);

    // The order, its zero-ended name in whole integers, then [next or zero].
    // Even an empty name makes this longer than a refusal.
    static bool applyNamed(const void* data, int size, bool& prior)
    {
        const Order& order = *(const Order*)data;
        const char* text = (const char*)data + sizeof(Order);
        const char* tail = (const char*)data + size - sizeof(int);
        if (tail <= text || tail[-1]) return false;
        const int length = (int)strlen(text), next = *(const int*)tail;
        if (length > MAX_NAME || size != (int)(sizeof(Order) + (length / 4 + 2) * sizeof(int)) ||
            (order.unit == RENAME && (order.y != length || order.flags))) return false;
        if (order.owner == liveSeat ? next || strcmp(text, typedName) : next && next != sequence + 1) return false;
        memcpy(arrivedName, text, length + 1);
        const bool applied = applyChoice(order, next != 0, NULL);
        arrivedName[0] = 0; // A religion's order without a text has its ordinary name.
        if (applied) prior = next != 0;
        return applied;
    }

    int submitName(lua_State* L)
    {
        const bool live = liveInput();
        if (live) {
            const int kind = luaL_checkint(L, 1), id = luaL_checkint(L, 2);
            size_t typed = 0;
            const char* text = luaL_checklstring(L, 3, &typed);
            const int length = wholeName(kind, text, (int)typed);
            const CvPlayer& player = GET_PLAYER((PlayerTypes)liveSeat);
            const CvCity* city = kind == NAMED_CITY ? player.getCity(id) : NULL;
            const bool same = city && length > 0 && std::string(text, length) == city->getName().c_str();
            if (!roster.notice || !BoundSeat::active()) orderNotice(liveSeat, "opening");
            else if (length < 0 || (!same && !rename(liveSeat, kind, id, text, length, false))) orderNotice(liveSeat, "name");
            else if (!same) {
                keepName(text, length);
                submitChoice(liveSeat, RENAME, kind, id, length, 0);
            }
        }
        lua_pushboolean(L, live);
        return 1;
    }

    int renameOrder(lua_State* L)
    {
        size_t length = 0;
        const char* text = luaL_checklstring(L, 4, &length);
        lua_pushboolean(L, isReferee() && !liveInput() && length <= (size_t)MAX_NAME &&
            rename(luaL_checkint(L, 1), luaL_checkint(L, 2), luaL_checkint(L, 3), text, (int)length, true));
        return 1;
    }
