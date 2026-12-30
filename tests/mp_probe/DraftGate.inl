// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// Included in the private MissionGate. A draft uses the same channel and
// sequence as a move: unit = -2, then command, round, slot, revision, 0.
// An activation has a fixed command (1173), so -13 leaves four fields
// for card, target, option and use revision. No test grants travel this way.
    bool holdChm(int owner, int command, int a, int b, int c, int d, bool& queued)
    {
        if (!liveInput()) return false;
        queued = command == 1173 ? submitChoice(owner, -13, a, b, c, d)
                                 : submitChoice(owner, -2, command, a, b, c);
        return true;
    }

    namespace
    {
        bool applyDraft(const Order& order)
        {
            if (order.mission != 1171 && order.mission != 1172) return false;
            ChmEngine& engine = GC.getGame().GetChmEngine();
            const chm::Seat* hand = engine.draft().seat(order.owner);
            if (!hand || hand->locked || hand->round != order.x || hand->revision != order.flags ||
                order.y < 1 || order.y > 3 || (order.mission == 1172 && hand->slots[order.y-1].rerolled))
                return false;
            resolved = true;
            resultCount = 0;
            // A pick can be refused and replace a now-ineligible offer.
            // Keep the UI's refusal, but acknowledge the same hand change
            // the referee recorded for this request. A round that opened behind
            // this hand is dealt at once and can have the same revision.
            engine.receive(order.owner, order.mission, order.x, order.y, order.flags, 0);
            dispatchFailed = hand->round == order.x && hand->revision == order.flags;
            return true;
        }

        // A refusal clears only the matching CHM UI request. There is no
        // gameplay command to execute, even if the local hand is still valid.
        void declineDraft(const Order& order)
        {
            ICvEngineScriptSystem1* scripts = gDLL->GetScriptSystem();
            if (!scripts) return;
            CvLuaArgsHandle args;
            args->Push(order.owner);
            if (order.unit == -13) args->Push(1173);
            args->Push(order.mission); args->Push(order.x); args->Push(order.y); args->Push(order.flags);
            if (order.unit == -2) args->Push(0);
            args->Push(false);
            bool handled = false;
            LuaSupport::CallHook(scripts, "ChmCommandResult", args.get(), handled);
        }
    }
