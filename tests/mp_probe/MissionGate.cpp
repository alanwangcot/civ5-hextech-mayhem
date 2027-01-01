// One active command window at a time, only in the private probe DLL.
#include "CvGameCoreDLLPCH.h"
#include "MissionGate.h"
#include "BoundSeat.h"
#include "TurnGate.h"
#include "Regency.h"
#include "LuaGuard.h"
#include "CvAStar.h"
#include "CvBuilderTaskingAI.h"
#include "CvTacticalAnalysisMap.h"
#include "CvCity.h"
#include "CvCityCitizens.h"
#include "CvBuildingClasses.h"
#include "CvInfos.h"
#include "effects/CHMCities.h"
#include "engineering/CHMEngineering.h"
#include "pool/ChmConcept.h"
#include "CvTechClasses.h"
#include "CvPolicyClasses.h"
#include "CvCultureClasses.h"
#include "CvReligionClasses.h"
#include "CvVotingClasses.h"
#include "CvEspionageClasses.h"
#include "CvNotifications.h"
#include "CvDealClasses.h"
#include "CvDiplomacyAI.h"
#include "Lua/CvLuaDeal.h"
#include "pool/ChmConcept.h"
#include "DamageProbe.h"
#include "CvDllContext.h"
#include "CvMap.h"
#include "CvPlot.h"
#include "CvTypes.h"
#include "CvPlayer.h"
#include "CvTraitClasses.h"
#include "CvTeam.h"
#include "CvTreasury.h"
#include "CvMinorCivAI.h"
#include "CvUnit.h"
#include "CvPromotionClasses.h"
#include "CvUnitClasses.h"
#include "Lua/CvLuaSupport.h"
#include "Lua/CvLuaCity.h"
#include "Lua/CvLuaArgsHandle.h"
#include <winsock2.h>
#pragma comment(lib, "ws2_32.lib")

namespace MissionGate
{
    namespace
    {
        // Orders are nine little-endian int32s. An approved adjacent step may
        // append the referee's remaining movement to the launcher's reply.
        struct Order
        {
            int sequence, turn, owner, unit, mission, x, y, flags, shift;
        };
        struct Decision { Order order; int remaining; };
        // A unit mission can roll dice. Its receipt appends [next or zero,
        // server seed before the mission], as the live steps below do.
        struct SeededChoice { Order order; int next; unsigned long seed; };
        // A deal can hold any number of items. Its receipt appends [next or
        // zero, terms]. The order's flags count the integers in the terms.
        const int DEAL = -110, MAX_DEAL_INTS = 4 * 48;
        const int REOPEN = -114;  // The owner's End Turn is taken back
        const int COUP = -84, FOUND_RELIGION = -38, RENAME = -95;
        struct DealReceipt { Order order; int next, terms[MAX_DEAL_INTS]; };
        int dealInts[MAX_DEAL_INTS] = {}; // of the held selection
        // A queued MOVE_TO can end this turn short of the clicked destination.
        struct Position { int x, y, moves; };
        struct LocalReply { Order order; Position end; };
        struct Arrival { int x, y, remaining; Position origin; };
        struct Step { Order order; Arrival at; };
        // An earlier opposing step can reach the socket just before this
        // game's own click. The helper will submit that exact click at next.
        struct Earlier { Step step; int next; };
        // Live journal receipts append [next or zero, seed before the first
        // step]. A third player's click can still be waiting after a pair.
        struct LiveStep { Step step; int next; unsigned long seed; };
        struct LivePair { Step steps[2]; int next; unsigned long seed; };
        struct Target { int id, hp, shooterHP; };
        struct Approval { Position origin; Target target; bool repeats; };
        struct TargetedStep { LiveStep live; Target target; };
        struct TargetedPair { LivePair pair; Target targets[2]; };
        // Same local clock as the launcher's Stopwatch. Sample each
        // selection once and each accepted half of a pair.
        struct TimedOrder { Order order; LARGE_INTEGER tick; };
        TimedOrder selected = {}, dispatched[BoundSeat::MAX_SEATS] = {};
        struct Correction
        {
            int owner, observed, expected, after, before, budget;
        };
        // Only this unit's SDK checks see the confirmed movement budget.
        // A rejected second order must leave no changed unit or sync delta.
        struct Preview;
        const Preview* preview = NULL;
        struct Preview
        {
            const CvUnit* unit;
            int moves;
            const Preview* previous;
            Preview(const CvUnit* actor, int budget) : unit(actor), moves(budget), previous(preview) { preview = this; }
            ~Preview() { preview = previous; }
        };
        Order orders[BoundSeat::MAX_SEATS + 1] = {}, pendingDisband = {}; // the last one stays empty for a watching copy
        // Clicks made while an order is still unanswered. Their sequence says what
        // was clicked. All but CHOICE are kept as clicked, because the order before
        // them can move the unit, fill the queue or change what is new. WAR_MISSION
        // is the move or shot that asked for war, with the rival in flags.
        enum { CHOICE, UNIT_MISSION, UNIT_COMMAND, CITY_PRODUCTION, CITY_CITIZENS, RESEARCH, WAR_MISSION };
        const int KEPT_CLICKS = 8;
        Order kept[KEPT_CLICKS] = {}, newest = {};
        int keptCount = 0;
        enum Input { SEND, KEPT, DROPPED };
        // Set while a click is turned into its order, so that it is not taken twice.
        bool taken = false, sendingKept = false;
        struct Taken
        {
            const bool before;
            Taken() : before(taken) { taken = true; }
            ~Taken() { taken = before; }
        };
        Position priorOrigin; // used only when the referee already accepted another seat this window
        // While replaying each earlier opponent step, only its synchronous
        // ResponsePushMission may pass the local hold.
        const Order* replaying = NULL;
        Correction results[2] = {};
        int resultCount = 0;
        int sequence = 0, turn = -1;
        int liveSeat = -1, completed = 0, viewNonce = 0;
        CvRandom priorDraw;
        int drawTurn = -1;
        bool resolved = false, dispatchFailed = false;
        bool watching = false;
        bool march = false, paths = false, faultInjected = false;
        SOCKET channel = INVALID_SOCKET;
        int sendError = 0;
        bool joining = false, retried = false;
        DWORD lastContact = 0;
        DWORD aliveAt = 0;
        struct Selection {
            Order order;
            DWORD low;
            LONG high;
            int current;
        };
        Selection pendingSelection = {};
        struct DealSelection { Selection head; int terms[MAX_DEAL_INTS]; };

        bool connectLauncher(int port)
        {
            WSADATA data;
            if (port < 1 || port > 65535 || WSAStartup(MAKEWORD(2,2), &data)) return false;
            channel = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
            sockaddr_in address = {};
            address.sin_family = AF_INET;
            address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
            address.sin_port = htons((u_short)port);
            u_long nonblocking = 1;
            if (channel != INVALID_SOCKET && !ioctlsocket(channel, FIONBIO, &nonblocking) &&
                !connect(channel, (sockaddr*)&address, sizeof(address))) return true;
            if (channel != INVALID_SOCKET) closesocket(channel);
            channel = INVALID_SOCKET;
            WSACleanup();
            return false;
        }

        template<typename Packet>
        void transmit(const Packet& packet)
        {
            if (channel != INVALID_SOCKET && send(channel, (const char*)&packet, sizeof(packet), 0) == SOCKET_ERROR)
                sendError = WSAGetLastError();
        }

        // Adds a typed name. Without this line the template above would send the order alone.
        void transmit(const Selection& selection);

        void transmitSelection()
        {
            if (pendingSelection.order.unit != DEAL) {
                transmit(pendingSelection);
                return;
            }
            DealSelection packet;
            packet.head = pendingSelection;
            memcpy(packet.terms, dealInts, sizeof(dealInts));
            const int size = sizeof(Selection) + pendingSelection.order.flags * sizeof(int);
            if (channel != INVALID_SOCKET && send(channel, (const char*)&packet, size, 0) == SOCKET_ERROR)
                sendError = WSAGetLastError();
        }

        // The SDK pauses for a few updates between two queued legs. The
        // referee finishes them all before its next decision, so every client
        // must do the same before another order or view.
        bool chaining()
        {
            for (int i = 0; BoundSeat::isSeat(i); ++i) {
                CvPlayer& player = GET_PLAYER((PlayerTypes)i);
                int index = 0;
                for (CvUnit* unit = player.firstUnit(&index); unit; unit = player.nextUnit(&index))
                    if (unit->IsBusy() && unit->GetLengthMissionQueue() > 1) return true;
            }
            return false;
        }

        bool liveReady()
        {
            CvGame& game = GC.getGame();
            if (!game.isFinalInitialized() || !game.isGameMultiPlayer() ||
                game.getActivePlayer() != (BoundSeat::watches() ? BoundSeat::player() : liveSeat)) return false;
            if (BoundSeat::watches()) {
                // Without a turn of its own, wait until every player can act.
                if ((game.isPaused() && !finished()) || automating() || chaining()) return false;
                for (int i = 0; BoundSeat::isSeat(i); ++i) {
                    const CvPlayer& seat = GET_PLAYER((PlayerTypes)i);
                    if (seat.isAlive() && !(seat.isHuman() && seat.isTurnActive()) && !TurnGate::delegated(i)) return false;
                }
                return true;
            }
            // A defeated slot can cease being human. Living seats still wait
            // for the completed turn update, even when it declares a winner.
            // Automated units move after the turn opens. No order or view
            // may land before them, or the games would act in different order.
            const CvPlayer& player = GET_PLAYER((PlayerTypes)liveSeat);
            return !player.isAlive() || ((!game.isPaused() || finished()) && !automating() && !chaining() &&
                ((player.isHuman() && player.isTurnActive()) || TurnGate::delegated(liveSeat)));
        }

        // A silent seat must have a return address before the first opposing move.
        // The next registration acknowledges a settled decision, never just receipt.
        void registerLive(int next, bool earlier = false)
        {
            Order held = orders[liveSeat];
            viewNonce = 0;
            sequence = next;
            turn = GC.getGame().getGameTurn();
            resolved = false;
            watching = march = paths = true;
            memset(orders, 0, sizeof(orders));
            if (earlier && held.sequence) {
                watching = false;
                held.sequence = selected.order.sequence = next;
                orders[liveSeat] = held;
            } else pendingSelection.order.sequence = 0;
            Order registration = {sequence, turn, liveSeat, -1, -1, 0, 0, 0, 0};
            transmit(registration);
        }

        void restoreResearchPrompt();

        // A UI click can precede the first game update. Both paths use the
        // same registration. A configured seat must never fall through to
        // native play just because the game or its channel is not ready yet.
        bool liveInput()
        {
            if (channel != INVALID_SOCKET || sequence) return liveSeat >= 0;
            if (BoundSeat::active()) {
                const BoundSeat::Settings& s = BoundSeat::settings();
                liveSeat = s.seat;
                if (liveReady() && (!BoundSeat::watches() || BoundSeat::refreshObserverMap()) && connectLauncher(s.missionPort)) {
                    if (!BoundSeat::watches()) restoreResearchPrompt();
                    registerLive(s.sequence);
                    joining = true;
                    lastContact = GetTickCount();
                    TurnGate::restore();
                }
                return true;
            }
            const char* next = getenv("CHM_LIVE_SEQUENCE");
            if (!next || !getenv("CHM_TEST_PEER") || !getenv("CHM_TEST_MP")) return false;
            const char* seat = getenv("CHM_TEST_SEAT");
            if (!seat || seat[0] < '0' || seat[0] > '7' || seat[1]) return false;
            liveSeat = atoi(seat);
            const char* port = getenv("CHM_PROBE_GATE_PORT");
            if (port && atoi(next) > 0 && liveReady() && connectLauncher(atoi(port))) {
                restoreResearchPrompt();
                registerLive(atoi(next));
            }
            return true;
        }

        bool active(bool submission = false)
        {
            // Only the referee can consider another seat after one accepted step.
            return sequence && (!resolved || submission) && turn == GC.getGame().getGameTurn();
        }

        // Preserve the intent of an attack in the movement window. A defender
        // that already moved away must not turn the click into a normal move.
        // Both a melee attack and an air strike are native MOVE_TO.
        const int MOVE_ATTACK = -22;
        const int BOMBARD = -32;

        int nativeMission(int mission)
        {
            return mission == MOVE_ATTACK ? CvTypes::getMISSION_MOVE_TO() : mission;
        }

        bool eligible(int owner, int mission)
        {
            return BoundSeat::isSeat(owner) &&
                   (mission == BOMBARD || mission == MOVE_ATTACK || mission == CvTypes::getMISSION_MOVE_TO() ||
                    mission == CvTypes::getMISSION_SWAP_UNITS() || mission == CvTypes::getMISSION_RANGE_ATTACK());
        }

        bool visibleRoutePlot(CvPlot& plot, const CvUnit& unit)
        {
            return plot.isVisible(unit.getTeam()) &&
                   unit.canEnterTerrain(plot, CvUnit::MOVEFLAG_PRETEND_CORRECT_EMBARK_STATE);
        }

        // As in BNW, a new order replaces an unfinished route or build, wakes a
        // fortified or sleeping unit and ends automation. PushMission clears the
        // old queue on every copy.
        bool redirects(const CvUnit& unit)
        {
            return unit.canMove() && !unit.IsBusy();
        }

        // From further away the unit walks up first and strikes if it still can.
        bool attackTarget(const Order& order, const CvUnit& unit)
        {
            if (!GC.getMap().isPlot(order.x, order.y)) return false;
            CvPlot* target = GC.getMap().plot(order.x, order.y);
            return target->isVisible(unit.getTeam(), false) &&
                (target->isCity() ? target->isEnemyCity(unit) : target->isVisibleEnemyUnit(&unit));
        }

        CvUnit* meleeDefender(CvPlot& plot, const CvUnit& unit)
        {
            // Let the SDK choose a military escort before a civilian.
            // Another unit on the tile can be out of sight, as a Submarine.
            UnitHandle defender = plot.getBestDefender(NO_PLAYER, unit.getOwner(), &unit, true);
            if (defender) return defender.pointer();
            for (int i = 0; i < plot.getNumUnits(); ++i) {
                CvUnit* civilian = plot.getUnitByIndex(i);
                if (civilian && civilian->isEnemy(unit.getTeam(), &plot) &&
                    !civilian->isInvisible(unit.getTeam(), false, true)) return civilian;
            }
            return NULL;
        }

        // ResponseSwapUnits moves a same-slot unit out of the target plot.
        // Name that unit on the original click, before either player acts.
        CvUnit* swapPartner(const Order& order, const CvUnit& actor)
        {
            if (!GC.getMap().isPlot(order.x, order.y)) return NULL;
            CvPlot* plot = GC.getMap().plot(order.x, order.y);
            CvUnit* partner = NULL;
            for (int i = 0; i < plot->getNumUnits(); ++i) {
                CvUnit* other = plot->getUnitByIndex(i);
                if (!other || !(other->AreUnitsOfSameType(actor) || ChmEngineering::SharesLandSlot(*plot, *other, actor))) continue;
                if (partner || other == &actor || other->getOwner() != order.owner ||
                    other->isDelayedDeath() || other->ChmUnitChoice() != -1) return NULL;
                partner = other;
            }
            return partner;
        }

        bool legalMelee(const Order& order, CvUnit& unit, const Arrival* at)
        {
            if (order.shift || unit.GetID() != order.unit || unit.getOwner() != order.owner ||
                unit.IsDead() ||
                (unit.getDomainType() != DOMAIN_LAND && unit.getDomainType() != DOMAIN_SEA) ||
                !redirects(unit) || !attackTarget(order, unit))
                return false;
            CvPlot* target = GC.getMap().plot(order.x, order.y);
            if (target->isCity()) {
                if (order.flags || target->isFighting()) return false;
            } else {
                CvUnit* victim = meleeDefender(*target, unit);
                if (!victim || (!at && order.flags != victim->GetID()) ||
                    !victim->isEnemy(unit.getTeam(), target) ||
                    victim->IsDead() || victim->isDelayedDeath() || victim->isFighting() ||
                    victim->isInvisible(unit.getTeam(), false, true)) return false;
            }
            // The attack can start in the water, and an archer can catch a civilian.
            // finishStep checks where it ended.
            return unit.canMoveInto(*target, CvUnit::MOVEFLAG_DESTINATION | CvUnit::MOVEFLAG_ATTACK |
                                             CvUnit::MOVEFLAG_PRETEND_CORRECT_EMBARK_STATE);
        }

        // Called only after coordinates and owner have passed validation.
        bool explores(const Order& order)
        {
            return order.mission == CvTypes::getMISSION_MOVE_TO() &&
                !GC.getMap().plot(order.x, order.y)->isVisible(GET_PLAYER((PlayerTypes)order.owner).getTeam());
        }

        bool legalMove(const Order& order, CvUnit& unit, bool allowPath, const Arrival* at, const Step* first)
        {
            const bool ship = allowPath && unit.getDomainType() == DOMAIN_SEA;
            if (order.mission != CvTypes::getMISSION_MOVE_TO() || order.flags || order.shift ||
                unit.GetID() != order.unit || unit.getOwner() != order.owner || unit.IsDead() ||
                !redirects(unit) || (!allowPath && unit.isEmbarked()) ||
                (!ship && unit.getDomainType() != DOMAIN_LAND))
                return false;
            // plot() wraps coordinates. Only accept canonical map positions from the client.
            CvMap& map = GC.getMap();
            if (!map.isPlot(order.x, order.y)) return false;
            // The referee has judged and played this order. Play it as well and let
            // finishStep compare the arrival. A cost worked out in advance differs
            // from the SDK's when a step changes the unit's maximum or its shore.
            if (allowPath && at) return true;
            CvPlot* target = map.plot(order.x, order.y);
            const bool adjacent = target->isAdjacent(unit.plot());
            if (target == unit.plot() || (!allowPath && !adjacent)) return false;
            // An unseen destination is a request to explore. The human pathfinder
            // handles known terrain and plans through unexplored terrain without
            // revealing its occupants, land type or rewards to the player.
            if (!allowPath || adjacent || !explores(order)) {
                if ((!allowPath && target->isWater()) ||
                    (target->isCity() && (!allowPath || target->getOwner() != order.owner)))
                    return false;
                // The first to arrive claims a ruin or clears an empty camp, from any
                // distance. As in Civ V, any unit can do that, an archer included.
                if (allowPath && !visibleRoutePlot(*target, unit)) return false;
                // Use the pathfinder's destination rule for crossing shores.
                byte flags = CvUnit::MOVEFLAG_DESTINATION;
                if (allowPath) flags |= CvUnit::MOVEFLAG_PRETEND_CORRECT_EMBARK_STATE;
                // MOVEFLAG_DESTINATION checks friendly stacking, including
                // land garrisons, escorts, ports and CHM's shared unit slots.
                if (target->isUnit() && (!allowPath || target->isVisibleEnemyUnit(&unit))) {
                    // A paired reply can move into a plot vacated by the first step.
                    // The referee sees that plot empty when judging the second order.
                    if (!first || target->getNumUnits() != 1) return false;
                    CvUnit* occupant = target->getUnitByIndex(0);
                    if (!occupant || occupant->getOwner() != first->order.owner || occupant->GetID() != first->order.unit)
                        return false;
                    flags |= CvUnit::MOVEFLAG_IGNORE_STACKING;
                }
                if (!unit.canMoveInto(*target, flags)) return false;
            }
            if (!adjacent) {
                // Use the same planner as CvUnit::GeneratePath without replacing
                // the unit's cached route when a submission is rejected. Like
                // Civ V, let a route cross land that is out of sight.
                CvTwoLayerPathFinder& finder = GC.getPathFinder();
                if (!finder.GenerateUnitPath(&unit, unit.getX(), unit.getY(), order.x, order.y, 0, false))
                    return false;
                const CvAStarNode* node = finder.GetLastNode();
                return node && node->m_iX == order.x && node->m_iY == order.y;
            }
            if (!at) return true;
            // CvUnit::move takes the full cost of the terrain, so a real result can be negative.
            return target->getX() == at->x && target->getY() == at->y && at->remaining < unit.getMoves() &&
                (at->remaining >= 0 || at->remaining == unit.getMoves() - target->movementCost(&unit, unit.plot()));
        }

        // Use the same defender and war filter as CvUnit::airStrikeTarget,
        // including when a soldier is protecting a civilian on the plot.
        CvUnit* rangedDefender(CvPlot& target, const CvUnit& shooter)
        {
            UnitHandle unit = target.getBestDefender(NO_PLAYER, shooter.getOwner(), &shooter, true, false, false, true);
            return unit && !unit->IsDead() ? unit.pointer() : NULL;
        }

        bool legalShot(const Order& order, CvUnit& archer, const Arrival* at)
        {
            const bool air = order.mission == MOVE_ATTACK && archer.getDomainType() == DOMAIN_AIR;
            if (order.shift || archer.GetID() != order.unit || archer.getOwner() != order.owner ||
                archer.IsDead() || (!air && archer.getDomainType() != DOMAIN_LAND && archer.getDomainType() != DOMAIN_SEA) ||
                !redirects(archer) || !GC.getMap().isPlot(order.x, order.y)) return false;
            // MOVE_TO alone does not check range or war. Interception can kill
            // the plane, so finishStep verifies its actual arrival or loss.
            if (air && (archer.GetBaseCombatStrength() != 0 || !archer.canRangeStrikeAt(order.x, order.y))) return false;
            // Re-read the plot after any earlier move. CanStartMission checks
            // range, line of sight, war and the remaining attacks in the SDK.
            CvPlot* target = GC.getMap().plot(order.x, order.y);
            if (!target->isVisible(archer.getTeam(), false)) return false;
            if (target->isCity())
                return !order.flags && target->isEnemyCity(archer) && !target->isFighting() &&
                    archer.canRangeStrikeAt(order.x, order.y);
            CvUnit* defender = rangedDefender(*target, archer);
            return defender && (at || order.flags == defender->GetID()) &&
                defender->isEnemy(archer.getTeam(), target) &&
                defender->at(order.x, order.y) && !defender->isDelayedDeath() && !defender->isFighting() &&
                !defender->isInvisible(archer.getTeam(), false, true);
        }

        // The city spends its one attack in place. Re-read the live target
        // after any earlier move, using the same defender as CvCity::rangeStrike.
        bool legalBombard(const Order& order, CvCity* city, const Arrival* at)
        {
            if (!city || city->getOwner() != order.owner || city->GetID() != order.unit ||
                order.shift || !GC.getMap().isPlot(order.x, order.y) ||
                !city->canRangeStrikeAt(order.x, order.y)) return false;
            if (at && (!city->at(at->origin.x, at->origin.y) || !city->at(at->x, at->y) ||
                       at->origin.moves != 1 || at->remaining != 0)) return false;
            CvPlot* plot = GC.getMap().plot(order.x, order.y);
            CvUnit* victim = city->rangedStrikeTarget(plot);
            // A unit can leave a civilian on the same plot before this shot.
            // Check the intended defender on submission. Receipts independently
            // verify the approved victim and health before either move runs.
            return victim && (at || victim->GetID() == order.flags) &&
                !plot->isFighting() && !victim->isDelayedDeath() &&
                !victim->isInvisible(city->getTeam(), false, true) &&
                victim->isEnemy(city->getTeam(), plot);
        }

        // The click and the approved result identify the same unit even if
        // the defender moves away while a later command window is pending.
        CvUnit* targetUnit(const Order& order)
        {
            if (order.mission == CvTypes::getMISSION_SWAP_UNITS()) {
                CvUnit* actor = GET_PLAYER((PlayerTypes)order.owner).getUnit(order.unit);
                return actor ? swapPartner(order, *actor) : NULL;
            }
            if (order.mission == BOMBARD)
                return GET_PLAYER((PlayerTypes)order.owner).getCity(order.unit)->rangedStrikeTarget(
                    GC.getMap().plot(order.x, order.y));
            if (order.mission != MOVE_ATTACK && order.mission != CvTypes::getMISSION_RANGE_ATTACK()) return NULL;
            CvUnit* actor = GET_PLAYER((PlayerTypes)order.owner).getUnit(order.unit);
            if (!actor || !GC.getMap().isPlot(order.x, order.y)) return NULL;
            CvPlot* target = GC.getMap().plot(order.x, order.y);
            if (target->isCity() || !target->isVisible(actor->getTeam(), false)) return NULL;
            return order.mission == MOVE_ATTACK && actor->getDomainType() != DOMAIN_AIR ?
                meleeDefender(*target, *actor) : rangedDefender(*target, *actor);
        }

        // The defender need not have sight of a distant ranged unit.
        // Only both-visible shots can include the shooter's own health.
        CvUnit* visibleShooter(const Order& order, const CvUnit& defender)
        {
            if (order.mission == BOMBARD || order.mission == CvTypes::getMISSION_SWAP_UNITS() ||
                defender.getOwner() >= MAX_MAJOR_CIVS) return NULL;
            CvUnit* archer = GET_PLAYER((PlayerTypes)order.owner).getUnit(order.unit);
            const TeamTypes team = defender.getTeam();
            return archer->plot()->isVisible(team, false) && !archer->isInvisible(team, false, true) ? archer : NULL;
        }

        struct Health
        {
            CvUnit* unit;
            int damage;

            bool check(CvUnit* actor, int hp)
            {
                unit = actor;
                if (!unit) return hp == 0;
                if (hp < 1 || hp > unit->GetMaxHitPoints()) return false;
                damage = unit->GetMaxHitPoints() - hp;
                return abs(unit->getDamage() - damage) <= 1;
            }

            void commit() const
            {
                if (unit && unit->getDamage() != damage) unit->setDamage(damage, NO_PLAYER, -1.0f, NULL, true);
            }
        };

        bool checkTarget(const Order& order, const Target& target, Health& victim, Health* shooter)
        {
            CvUnit* unit = targetUnit(order);
            if (order.mission == CvTypes::getMISSION_SWAP_UNITS())
                return unit && unit->GetID() == target.id && target.id == order.flags &&
                       unit->GetCurrHitPoints() == target.hp && !target.shooterHP;
            if (!unit) return target.id == -1 && !target.hp && !target.shooterHP;
            if (unit->GetID() != target.id || !victim.check(unit, target.hp)) return false;
            if (!shooter) return target.shooterHP == 0;
            return shooter->check(visibleShooter(order, *unit), target.shooterHP);
        }

        // CanSwapWithUnitHere asks a pathfinder that knows neither the units on the way
        // nor what embarking costs. The two units then walk by this one, and a swap that
        // stops halfway has to be undone.
        bool arrivesNow(const CvUnit& unit, const CvPlot& target)
        {
            CvTwoLayerPathFinder& finder = GC.getPathFinder();
            return finder.GenerateUnitPath(&unit, unit.getX(), unit.getY(), target.getX(), target.getY(),
                                           MOVE_IGNORE_STACKING, false) && finder.GetPathEndTurnPlot() == &target;
        }

        // The unit did not survive its order.
        bool lost(const Arrival& at) { return at.x == -1 && at.y == -1 && !at.remaining; }

        bool finishStep(const Order& order, const Arrival* at, bool allowPath, int before, bool exploring)
        {
            if (order.mission == BOMBARD) {
                const CvCity* city = GET_PLAYER((PlayerTypes)order.owner).getCity(order.unit);
                return city && city->isMadeAttack();
            }
            const char* fault = getenv("CHM_PROBE_STEP_FAULT");
            if (!faultInjected && fault && !strcmp(fault, "2") && at) {
                // A copy that ends up somewhere else has to load the match again.
                faultInjected = true;
                return false;
            }
            // Reacquire after ResponsePushMission. Never patch a unit that
            // failed to reach the approved plot or was replaced during play.
            CvUnit* unit = GET_PLAYER((PlayerTypes)order.owner).getUnit(order.unit);
            // A move into the fog can also run into an enemy and lose the unit.
            if (order.mission == MOVE_ATTACK || (at && lost(*at))) {
                // Native combat decides death, advance and attack cost. No path
                // correction may resurrect the attacker or grant another move.
                if (!at) return isReferee();
                if (GC.getGame().getGameTurn() != order.turn) return false;
                if (!unit || unit->GetID() != order.unit || unit->IsDead() || unit->isDelayedDeath()) return lost(*at);
                return unit->at(at->x, at->y) && unit->getMoves() == at->remaining;
            }
            if (GC.getGame().getGameTurn() != order.turn || !unit || unit->GetID() != order.unit ||
                unit->getOwner() != order.owner || !unit->at(at ? at->x : order.x, at ? at->y : order.y)) return false;
            if (unit->isDelayedDeath()) {
                // receiveGoody marks the old unit for deletion. Confirm its
                // replacement on the approved plot without editing either.
                if (!at || !allowPath || order.mission != CvTypes::getMISSION_MOVE_TO() ||
                    at->remaining || unit->getMoves() || !unit->IsHasBeenPromotedFromGoody()) return false;
                CvPlot* target = unit->plot();
                for (int i = 0; i < target->getNumUnits(); ++i) {
                    CvUnit* next = target->getUnitByIndex(i);
                    if (next && next != unit && next->getOwner() == order.owner && !next->IsDead() &&
                        !next->isDelayedDeath() && next->IsHasBeenPromotedFromGoody() && !next->getMoves())
                        return true;
                }
                return false;
            }
            if (unit->IsDead()) return false;
            if (order.mission == CvTypes::getMISSION_SWAP_UNITS()) {
                if (!at) return isReferee();
                // An enemy's zone of control can stop the first unit halfway. The
                // other one stays if another unit still stands where it would go.
                CvUnit* partner = GET_PLAYER((PlayerTypes)order.owner).getUnit(order.flags);
                return unit->at(order.x, order.y) && unit->getMoves() == at->remaining && partner &&
                    (partner->at(at->origin.x, at->origin.y) || partner->at(order.x, order.y));
            }
            // Never overwrite native combat or a path recalculated in the fog.
            if (exploring || order.mission == CvTypes::getMISSION_RANGE_ATTACK())
                return at && unit->getMoves() == at->remaining;
            if (!faultInjected && fault && !strcmp(fault, "1") && (allowPath || unit->getMoves() > 0)) {
                unit->setMoves(unit->getMoves() - 1);
                faultInjected = true;
            }
            if (!at) return true;
            Correction& last = results[resultCount++];
            last.owner = order.owner;
            last.before = before;
            last.budget = allowPath ? at->origin.moves : before;
            last.observed = unit->getMoves();
            last.expected = at->remaining;
            if (last.observed != last.expected) unit->setMoves(last.expected);
            last.after = unit->getMoves();
            return last.after == last.expected;
        }

        // Units and cities in the middle of something can hold back an order for a while.
        bool animating()
        {
            for (int i = 0; i < MAX_PLAYERS; ++i)
                if (GET_PLAYER((PlayerTypes)i).isAlive() && GET_PLAYER((PlayerTypes)i).hasBusyUnitOrCity()) return true;
            return false;
        }

        bool canExecute(const Order& order, bool allowPath, const Arrival* at, const Step* first)
        {
            CvPlayer& player = GET_PLAYER((PlayerTypes)order.owner);
            if (finished() || !player.isAlive() || !player.isHuman() || !player.isTurnActive() || player.isEndTurn() ||
                TurnGate::closed(player.GetID())) return false;
            if (order.mission == BOMBARD)
                return allowPath && (first || legalBombard(order, player.getCity(order.unit), at));
            CvUnit* unit = player.getUnit(order.unit);
            if (!unit || unit->isDelayedDeath() || unit->ChmUnitChoice() != -1 || unit->IsBusy()) return false;
            const bool shot = allowPath && order.mission == CvTypes::getMISSION_RANGE_ATTACK();
            const bool moveAttack = allowPath && order.mission == MOVE_ATTACK;
            const bool receipt = allowPath && at;
            if ((shot || moveAttack) && first && order.x == first->at.origin.x && order.y == first->at.origin.y &&
                (order.x != first->at.x || order.y != first->at.y)) return false;
            if (receipt && (!unit->at(at->origin.x, at->origin.y) || at->origin.moves <= 0 ||
                // A unit can have more than its maximum left, as when a golden age has just ended.
                at->origin.moves > max(unit->maxMoves(), unit->getMoves()) || (isReferee() && unit->getMoves() != at->origin.moves) ||
                ((shot || moveAttack) && abs(unit->getMoves() - at->origin.moves) > 1)))
                return false;
            // The referee judged the second order of a pair on the map which the first
            // one left. Its target, route and cost are checked there too.
            if (first) return true;
            Preview scope(unit, receipt ? at->origin.moves : unit->getMoves());
            if (order.mission == CvTypes::getMISSION_SWAP_UNITS()) {
                if (!allowPath || order.shift || unit->GetID() != order.unit || !redirects(*unit)) return false;
                CvUnit* partner = swapPartner(order, *unit);
                return partner && partner->GetID() == order.flags && partner->ReadyToMove() &&
                    (!at || partner->at(at->x, at->y)) && unit->CanSwapWithUnitHere(*partner->plot()) &&
                    (at || partner->plot()->isAdjacent(unit->plot()) ||
                     (arrivesNow(*unit, *partner->plot()) && arrivesNow(*partner, *unit->plot())));
            }
            const bool air = moveAttack && unit->getDomainType() == DOMAIN_AIR;
            const bool legal = (shot || air) ? legalShot(order, *unit, at) :
                moveAttack ? legalMelee(order, *unit, at) : legalMove(order, *unit, allowPath, at, first);
            return legal && unit->CanStartMission(nativeMission(order.mission), order.x, order.y);
        }

        bool valid(const Order& order, bool submission, const Arrival* at, const Step* first = NULL)
        {
            if (!active(submission) || sequence != order.sequence || turn != order.turn) return false;
            if (at && (!march || order.owner == -1)) return false;
            if (channel != INVALID_SOCKET) {
                const int seat = GC.getGame().getActivePlayer();
                if (!BoundSeat::watches() &&
                    (!BoundSeat::isSeat(seat) || (watching ? order.owner == seat : !orders[seat].sequence)))
                    return false;
                if (order.owner == -1) return true;
            } else if (order.owner == -1 && !submission && isReferee()) {
                // Neither click made the deadline. Release the referee's
                // queued orders without executing either of them.
                return true;
            }
            if (!eligible(order.owner, order.mission) || ((order.mission == BOMBARD || order.mission == MOVE_ATTACK) && !paths) ||
                (order.shift != 0 && order.shift != 1)) return false;
            // A local decision must match every selected field. Only the connected
            // launcher and the referee can supply a previously unseen winning order.
            const Order& held = orders[order.owner];
            if (held.sequence) {
                if (submission || held.unit != order.unit || held.mission != order.mission || held.x != order.x ||
                    held.y != order.y || held.flags != order.flags || held.shift != order.shift) return false;
            } else if (channel == INVALID_SOCKET && !submission) return false;

            if (submission || march) {
                // A window settles two steps at most, so only one can precede this.
                Order prior = {};
                for (int i = 0; i < BoundSeat::MAX_SEATS; ++i)
                    if (i != order.owner && orders[i].sequence) prior = orders[i];
                if (submission && prior.sequence && prior.x == order.x && prior.y == order.y) return false;
                // Match the paired receipt's check against the first unit's
                // origin, including an escort leaving a Worker behind.
                if (submission && prior.sequence && prior.mission != BOMBARD &&
                    (order.mission == MOVE_ATTACK || order.mission == CvTypes::getMISSION_RANGE_ATTACK()) &&
                    priorOrigin.x == order.x && priorOrigin.y == order.y) {
                    CvUnit* actor = GET_PLAYER((PlayerTypes)prior.owner).getUnit(prior.unit);
                    if (!actor || actor->IsDead() || actor->isDelayedDeath() || !actor->at(order.x, order.y))
                        return false;
                }
                return canExecute(order, paths, at, first);
            }
            CvPlayer& player = GET_PLAYER((PlayerTypes)order.owner);
            CvUnit* unit = player.getUnit(order.unit);
            if (!player.isTurnActive() || !unit || unit->isDelayedDeath() || !unit->canMove()) return false;
            if (order.mission == CvTypes::getMISSION_RANGE_ATTACK()) return unit->canRangeStrikeAt(order.x, order.y);
            return unit->CanStartMission(order.mission, order.x, order.y);
        }

        // A receipt may call its SDK handler exactly once. The 4-argument
        // research overload can return before forwarding to the actual handler.
        int approvedOwner = -1;
        struct ApprovedOrder
        {
            explicit ApprovedOrder(int owner) { approvedOwner = owner; }
            ~ApprovedOrder() { approvedOwner = -1; }
        };

        int pushMission(const Order& order, const Arrival* at)
        {
            if (order.mission == BOMBARD) {
                ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
                recordDispatch(order.owner, order.unit, order.mission, order.x, order.y);
                ApprovedOrder approval(order.owner);
                handler->ResponseCityDoTask((PlayerTypes)order.owner, order.unit, TASK_RANGED_ATTACK,
                                            order.x, order.y, false, false, false, false);
                return 0;
            }
            // Preview has ended. Commit the source correction only after
            // the complete receipt passes, immediately before native play.
            int before = 0;
            if (at && !isReferee()) {
                CvUnit* unit = GET_PLAYER((PlayerTypes)order.owner).getUnit(order.unit);
                before = unit->getMoves();
                if (before != at->origin.moves) unit->setMoves(at->origin.moves);
            }
            ICvNetMessageHandler1* handler = CvDllGameContext::GetSingleton()->GetNetMessageHandler();
            ApprovedOrder approval(order.owner);
            if (order.mission == CvTypes::getMISSION_SWAP_UNITS()) {
                recordDispatch(order.owner, order.unit, order.mission, order.x, order.y);
                handler->ResponseSwapUnits((PlayerTypes)order.owner, order.unit, (MissionTypes)order.mission,
                                           order.x, order.y, 0, false);
                return before;
            }
            // An attack uses the spare order field for its defender ID.
            // Never pass an ID as native movement flags.
            const bool attack = order.mission == MOVE_ATTACK || order.mission == CvTypes::getMISSION_RANGE_ATTACK();
            handler->ResponsePushMission((PlayerTypes)order.owner, order.unit, (MissionTypes)nativeMission(order.mission),
                                         order.x, order.y, attack ? 0 : order.flags, order.shift != 0);
            return before;
        }

        // The players' games check the result after they repeat the order.
        // The referee's own result has to pass the same check first.
        bool repeatable(const Order& order, const Position& origin, bool exploring)
        {
            Arrival at = {origin.x, origin.y, 0, origin};
            if (order.mission != BOMBARD) {
                const CvUnit* unit = GET_PLAYER((PlayerTypes)order.owner).getUnit(order.unit);
                const bool lost = !unit || unit->IsDead() || (order.mission == MOVE_ATTACK && unit->isDelayedDeath());
                at.x = lost ? -1 : unit->getX();
                at.y = lost ? -1 : unit->getY();
                at.remaining = lost ? 0 : unit->getMoves();
            }
            const bool agreed = finishStep(order, &at, true, origin.moves, exploring);
            resultCount = 0;
            return agreed;
        }

        void dispatch(const Order& order, const Arrival* at, Approval* approval = NULL)
        {
            resolved = true; // Let this replay and subsequent normal orders reach the SDK.
            if (order.owner == -1) return;
            orders[order.owner] = order;
            const bool exploring = paths && explores(order);
            int before = pushMission(order, paths ? at : NULL);
            if (march && !finishStep(order, at, paths, before, exploring)) dispatchFailed = true;
            if (approval && paths) approval->repeats = repeatable(order, approval->origin, exploring);
        }

        bool alignDraw(unsigned long expected);

        bool apply(const Order& order, bool submission = false, const Arrival* at = NULL,
                   Approval* approval = NULL, const unsigned long* seed = NULL, const Target* target = NULL)
        {
            // The referee must not hold a later ordinary mission if all steps
            // are rejected. Other submissions still go through active(true).
            if (submission && order.sequence == sequence) resolved = true;
            Health health = {}, shooter = {};
            if (!valid(order, submission, at) || (target && !checkTarget(order, *target, health, &shooter)) ||
                (seed && !alignDraw(*seed)))
                return false;
            if (approval) {
                CvPlayer& player = GET_PLAYER((PlayerTypes)order.owner);
                if (order.mission == BOMBARD) {
                    CvCity* city = player.getCity(order.unit);
                    approval->origin.x = city->getX();
                    approval->origin.y = city->getY();
                    approval->origin.moves = 1;
                } else {
                    CvUnit* unit = player.getUnit(order.unit);
                    approval->origin.x = unit->getX();
                    approval->origin.y = unit->getY();
                    approval->origin.moves = unit->getMoves();
                }
                priorOrigin = approval->origin;
                const CvUnit* victim = paths ? targetUnit(order) : NULL;
                approval->target.id = victim ? victim->GetID() : -1;
                approval->target.hp = victim ? victim->GetCurrHitPoints() : 0;
                const CvUnit* visible = victim ? visibleShooter(order, *victim) : NULL;
                approval->target.shooterHP = visible ? visible->GetCurrHitPoints() : 0;
            }
            health.commit();
            shooter.commit();
            // The same selection can outlive several earlier receipts. Report
            // corrections for this decision only, including a fresh opponent move.
            if (!submission) resultCount = 0;
            dispatch(order, at, approval);
            return true;
        }

        bool applyPair(const Step& a, const Step& b, const unsigned long* seed = NULL, const Target* targets = NULL)
        {
            // Validate the complete datagram before dispatching either order.
            Health first = {}, second = {};
            if (a.order.owner == b.order.owner || (a.order.x == b.order.x && a.order.y == b.order.y) ||
                !valid(a.order, false, &a.at) || !valid(b.order, false, &b.at, &a) ||
                (targets && (!checkTarget(a.order, targets[0], first, NULL) ||
                             !checkTarget(b.order, targets[1], second, NULL))) ||
                (seed && !alignDraw(*seed)))
                return false;
            // In a reciprocal exchange the second target fires first. Its
            // health affects damage, so restore both before either roll.
            first.commit();
            second.commit();
            resultCount = 0;
            dispatch(a.order, &a.at);
            if (paths && !canExecute(b.order, true, &b.at, NULL)) dispatchFailed = true;
            if (!dispatchFailed) dispatch(b.order, &b.at);
            return true;
        }

        Step adjacent(const Decision& reply)
        {
            Step step = {reply.order, {reply.order.x, reply.order.y, reply.remaining}};
            return step;
        }
    }

    bool isReferee()
    {
        const char* seat = getenv("CHM_TEST_SEAT");
        return seat && !strcmp(seat, "server");
    }

    // Civ V tells every game which builds a player's automated workers must
    // leave alone. A local setting would only reach this copy, so the order
    // that automates a worker sets these, and the save keeps them.
    bool sharedOption(int option)
    {
        return (BoundSeat::active() || isReferee()) &&
            (option == PLAYEROPTION_SAFE_AUTOMATION || option == PLAYEROPTION_LEAVE_FORESTS);
    }

    int savedOptions(const CvPlayer& player)
    {
        return (sharedOption(PLAYEROPTION_SAFE_AUTOMATION) && player.isOption(PLAYEROPTION_SAFE_AUTOMATION) ? 256 : 0) |
               (sharedOption(PLAYEROPTION_LEAVE_FORESTS) && player.isOption(PLAYEROPTION_LEAVE_FORESTS) ? 512 : 0);
    }

    // A road which ends with movement to spare makes the SDK reopen the local
    // player's turn. In a server game both completions are already recorded.
    bool keepsEndTurn()
    {
        return BoundSeat::active() || (isReferee() && getenv("CHM_TEST_ROOM"));
    }

    bool finished()
    {
        return GC.getGame().getWinner() != NO_TEAM && GC.getGame().getVictory() != NO_VICTORY;
    }

    // A finished game may never run its automated units again.
    bool automating()
    {
        return !finished() && !GC.getGame().allUnitAIProcessed();
    }

    int automationPending(lua_State* L)
    {
        lua_pushboolean(L, automating());
        return 1;
    }

    // Civ V skips a player whose units are still animating, so a drawn game
    // could run them in another order. Wait for everyone and keep this turn's order.
    bool holdAutomation(int owner)
    {
        if ((!BoundSeat::active() && !isReferee()) || !BoundSeat::isSeat(owner) ||
            !GET_PLAYER((PlayerTypes)owner).isHuman()) return false;
        for (int i = 0; BoundSeat::isSeat(i); ++i)
            if (GET_PLAYER((PlayerTypes)i).hasBusyUnitOrCity()) return true;
        return false;
    }

    // This is local UI feedback only. Do not notify the referee, other
    // player or a game that has already reached its victory screen.
    void orderNotice(int owner, const char* reason)
    {
        if (!BoundSeat::active() || owner != BoundSeat::settings().seat ||
            owner != GC.getGame().getActivePlayer() || finished()) return;
        ICvEngineScriptSystem1* scripts = gDLL->GetScriptSystem();
        if (!scripts) return;
        // The SDK checks refuse every order after End Turn and before a turn
        // opens. Do not blame the particular action the player clicked.
        if (!strcmp(reason, "unavailable")) {
            if (TurnGate::waiting() && !TurnGate::reopens()) reason = "closed";
            else if (BoundSeat::waiting()) reason = "opening";
        }
        if (BoundSeat::paused() && !strcmp(reason, "opening")) reason = "paused";
        CvLuaArgsHandle args;
        args->Push(reason, (int)strlen(reason));
        args->Push((int)GetTickCount());
        bool handled = false;
        LuaSupport::CallHook(scripts, "ChmProbeOrderNotice", args.get(), handled);
    }

    bool refuseNative(int owner, bool notify)
    {
        if (!BoundSeat::active() || !BoundSeat::isSeat(owner)) return false;
        if (owner == approvedOwner) {
            approvedOwner = -1;
            return false;
        }
        if (notify) orderNotice(owner, "unsupported");
        return true;
    }

    int planningMoves(const CvUnit* unit, int actual)
    {
        return preview && preview->unit == unit ? preview->moves : actual;
    }

    // The pathfinder treats an automated unit differently. Plan the player's
    // order as it will run, after PushMission has ended the automation.
    bool planningOrder(const CvUnit* unit)
    {
        return preview && preview->unit == unit;
    }

    static void disconnectLauncher()
    {
        if (channel != INVALID_SOCKET) {
            closesocket(channel);
            channel = INVALID_SOCKET;
            WSACleanup();
        }
    }

#ifdef CHM_SP_SMOKE
    // Single-player smoke has no launcher environment or multiplayer seat.
    static int localUnit = -1, localSends = 0;
    static DWORD started = 0;
    static bool requestReceipt = false, askedAgain = false;
    static const char* phase = "idle";

    static void finishLocal(const char* result)
    {
        resolved = true;
        phase = result;
        disconnectLauncher();
    }

    static bool localGame()
    {
        CvGame& game = GC.getGame();
        if (!game.isFinalInitialized() || game.isGameMultiPlayer() || game.isPitboss() ||
            game.isPaused() || game.getActivePlayer() != 0) return false;
        CvPlayer& player = GET_PLAYER((PlayerTypes)0);
        return player.isAlive() && player.isHuman() && player.isTurnActive() && !player.isEndTurn();
    }

    bool localPending() { return localUnit != -1 && !resolved; }
    void sentLocal() { ++localSends; }

    int localMove(lua_State* L)
    {
        if (!lua_gettop(L)) {
            // Once sent, stopping a local test cannot cancel a possible commitment.
            if (localPending()) {
                if (!requestReceipt || !orders[0].sequence) finishLocal("canceled");
                else if (askedAgain) finishLocal("abandoned");
            }
            return 0;
        }
        const int port = luaL_checkint(L, 1);
        if (port < 1 || port > 65535 || !localGame() || active() || channel != INVALID_SOCKET) return 0;
        auto_ptr<ICvUnit1> selectedUnit(GC.GetEngineUserInterface()->GetHeadSelectedUnit());
        CvUnit* actor = GC.UnwrapUnitPointer(selectedUnit.get());
        if (!actor || actor->getOwner() != 0 || !actor->ReadyToMove() || actor->isEmbarked() ||
            actor->getUnitType() != GC.getInfoTypeForString("UNIT_WARRIOR", true)) return 0;
        const int id = sequence + 1;
        reset();
        if (!connectLauncher(port)) return 0;
        sequence = id;
        turn = GC.getGame().getGameTurn();
        localUnit = actor->GetID();
        requestReceipt = lua_toboolean(L, 2) != 0;
        march = true;
        phase = "armed";
        started = GetTickCount();
        lua_pushinteger(L, sequence);
        return 1;
    }

    int localState(lua_State* L)
    {
        lua_pushstring(L, phase);
        lua_pushinteger(L, sequence);
        lua_pushinteger(L, localSends);
        lua_pushinteger(L, localUnit);
        lua_pushnumber(L, CvDllGameContext::GetSingleton()->GetDLLGUID().Data1);
        return 5;
    }

    // Reject a swap, order cancellation or unsupported movement before any native send.
    bool blockLocal(int unit, int message, int mission, int x, int y, int flags, bool shift)
    {
        if (!localPending()) return false;
        if (orders[0].sequence) return true;
        Order order = {sequence, turn, 0, unit, mission, x, y, flags, shift ? 1 : 0};
        if (localGame() && message == GAMEMESSAGE_PUSH_MISSION && unit == localUnit &&
            canExecute(order, false, NULL, NULL) &&
            visibleRoutePlot(*GC.getMap().plot(x, y), *GET_PLAYER((PlayerTypes)0).getUnit(unit))) return false;
        finishLocal("rejected");
        return true;
    }
#endif

#include "ServerStatus.inl"
#include "ServerChat.inl"

    void reset()
    {
        disconnectLauncher();
#ifdef CHM_SP_SMOKE
        localUnit = -1;
        localSends = 0;
        requestReceipt = askedAgain = false;
        phase = "idle";
#endif
        memset(&roster, 0, sizeof(roster));
        sequence = completed = keptCount = 0;
        pendingDisband.unit = 0;
        liveSeat = drawTurn = -1;
        replaying = NULL;
        resolved = dispatchFailed = false;
        watching = false;
        march = paths = false;
        faultInjected = false;
        resultCount = 0;
        sendError = 0;
        memset(orders, 0, sizeof(orders));
        selected.tick.QuadPart = 0;
        memset(dispatched, 0, sizeof(dispatched));
        joining = false;
        pendingSelection.order.sequence = 0;
    }


    static void sendSelection(const Order& order)
    {
        // As any order does, this one takes back an End Turn pressed before it.
        if (!sendingKept && order.unit != -16) TurnGate::forget();
        if (order.unit != DEAL && (!roster.notice || !BoundSeat::active())) {
            transmit(order);
            return;
        }
        // Keep the first local sequence and Stopwatch tick even if the
        // opponent settles an earlier order before our first packet arrives.
        pendingSelection.order = order;
        pendingSelection.low = selected.tick.LowPart;
        pendingSelection.high = selected.tick.HighPart;
        pendingSelection.current = sequence;
        retried = false;
        lastContact = GetTickCount();
        transmitSelection();
    }

    bool choicePending()
    {
        return liveSeat >= 0 && active() && (orders[liveSeat].sequence || keptCount);
    }

    bool clicksFull()
    {
        return choicePending() && keptCount == KEPT_CLICKS;
    }

    // Every local order passes here before it can be held. Say why a click
    // was dropped. Automatic route resumption asks quietly.
    bool inputClosed(int owner, bool notify)
    {
        // A click takes back End Turn while others are still playing. Civ V's own steps do not.
        const bool ended = TurnGate::waiting() && !(notify && TurnGate::reopens());
        if (!finished() && !BoundSeat::waiting() && !ended && owner == liveSeat &&
            active() && liveReady() && !dispatchFailed && !sendError) return false;
        if (notify) orderNotice(owner, ended ? "closed" :
                                       dispatchFailed || sendError ? "hold" : "opening");
        return true;
    }

    // A unit takes most orders only when it stands still on this screen. The
    // server is ahead of that. A move with movement left can go to it at once.
    static bool walking(const Order& click)
    {
        const bool order = click.sequence == UNIT_MISSION || click.sequence == WAR_MISSION;
        if (!order && click.sequence != UNIT_COMMAND) return false;
        const CvUnit* unit = GET_PLAYER((PlayerTypes)click.owner).getUnit(click.unit);
        return unit && unit->IsBusy() &&
            !(order && eligible(click.owner, click.mission) && unit->canMove());
    }

    // Each of these clicks adds one more specialist or one more item to the queue.
    static bool counts(const Order& click)
    {
        const int APPEND = 4, REPLACE = 2; // Ctrl and Shift, as holdProduction packs them
        return click.sequence == CITY_CITIZENS ||
            (click.sequence == CITY_PRODUCTION && (click.y & (APPEND | REPLACE)) == APPEND);
    }

    // Civ V sends every click at once. Here the server settles one order of a
    // player at a time. Clicks made meanwhile wait in this game and follow.
    static Input takeInput(const Order& click)
    {
        if (taken) return SEND;
        const bool busy = choicePending() || walking(click);
        if (busy) {
            // A repeat of the same click still has a result on its way.
            if ((choicePending() && !counts(click) && !memcmp(&newest, &click, sizeof(Order))) ||
                inputClosed(click.owner, true)) return DROPPED;
            // Deals and names have more to them than one order can hold.
            const int tag = click.sequence == CHOICE ? click.unit : 0;
            const bool named = tag == RENAME || (tag == FOUND_RELIGION && click.mission > 0);
            if (tag == DEAL || named || tag == REOPEN || clicksFull()) {
                orderNotice(click.owner, "pending");
                return DROPPED;
            }
            kept[keptCount++] = click;
            TurnGate::forget();
        }
        newest = click;
        return busy ? KEPT : SEND;
    }

    static bool submitChoice(int owner, int marker, int command, int a, int b, int c)
    {
        if (inputClosed(owner, marker != -16)) return false;
        if (marker == -16) {
            if (choicePending()) return false;
            newest.owner = -1;
        } else {
            const Order click = {CHOICE, turn, owner, marker, command, a, b, c, 0};
            const Input input = takeInput(click);
            if (input != SEND) return input == KEPT;
        }
        const Order order = {sequence, turn, owner, marker, command, a, b, c, 0};
        watching = false;
        orders[owner] = order;
        QueryPerformanceCounter(&selected.tick);
        selected.order = order;
        sendSelection(order);
        return !sendError;
    }

    bool holdBombard(int x, int y)
    {
        if (!liveInput()) return false;
        auto_ptr<ICvCity1> selected(GC.GetEngineUserInterface()->getHeadSelectedCity());
        CvCity* city = GC.UnwrapCityPointer(selected.get());
        // The headless host has no selection list. A test may select its capital.
        if (!city && getenv("CHM_TEST_PEER") && getenv("CHM_TEST_SELECTED_CAPITAL"))
            city = GET_PLAYER((PlayerTypes)liveSeat).getCapitalCity();
        if (city && city->getOwner() == liveSeat && GC.getMap().isPlot(x, y) && city->canRangeStrikeAt(x, y)) {
            CvUnit* victim = city->rangedStrikeTarget(GC.getMap().plot(x, y));
            if (victim) {
                submitChoice(liveSeat, city->GetID(), BOMBARD, x, y, victim->GetID());
                return true;
            }
        }
        orderNotice(liveSeat, "unavailable");
        return true;
    }

#include "DraftGate.inl"
#include "ProductionGate.inl"
#include "CitizenGate.inl"
#include "PurchaseGate.inl"
#include "CaptureGate.inl"
#include "UnitGate.inl"
#include "CityTaskGate.inl"
#include "RenameGate.inl"
#include "EspionageGate.inl"
#include "WorkGate.inl"
#include "ResearchGate.inl"
#include "PolicyGate.inl"
#include "WarGate.inl"
#include "PeaceGate.inl"
#include "PantheonGate.inl"
#include "ReligionGate.inl"
#include "LeagueGate.inl"

    void submitResume(int owner, int id, int x, int y, int issued)
    {
        submitChoice(owner, -16, id, x, y, issued);
    }

    static bool applyResume(const Order& order)
    {
        // Match the exact queued movement, excavation or new city. AutoMission may
        // wake the unit instead if another player changed the destination.
        const MissionData* head = TurnGate::pendingRoute(order.owner, order.mission);
        if (!head || head->iData1 != order.x || head->iData2 != order.y ||
            head->iPushTurn != order.flags || head->iPushTurn > order.turn) return false;
        resolved = true;
        resultCount = 0;
        ApprovedOrder approval(order.owner);
        CvDllGameContext::GetSingleton()->GetNetMessageHandler()->ResponseAutoMission(
            (PlayerTypes)order.owner, order.mission);
        return true;
    }

    // The referee and the clients run the same SDK checks and mutations.
    // Only a matching client receipt completes a local selection.
    static bool applyFixed(int tag, int owner, int item, int x, int y, int flags)
    {
        switch (tag) {
        case -13: return GC.getGame().GetChmEngine().receive(owner, 1173, item, x, y, flags);
        case RENAME: return rename(owner, item, x, arrivedName, y, true);
        case -18:
        case -77: return !x && !y && !flags && changeWar(owner, item, tag == -18, true);
        case -20: return !y && !flags && promotion(owner, item, x, true);
        case -31: return upgradeUnit(owner, item, x, y, flags);
        case -34: return tradeMission(owner, item, x, y, flags);
        case -35: return expendPerson(owner, item, x, y, flags);
        case -55: return !flags && archaeology(owner, item, x, y);
        case -58: return !flags && giveGold(owner, item, x, y);
        case -59: return rebase(owner, item, x, y, flags);
        case -66: return !flags && takeTribute(owner, item, x, y);
        case -67: return sendUnitGift(owner, item, x, y, flags);
        case -68: return !y && !flags && pledge(owner, item, x, true);
        case -74: case -75: case -76: return workAction(owner, tag, item, x, y, flags);
        case -69: return autoFaith(owner, item, x, y, flags);
        case -70: return !flags && unitChoice(owner, BUTTONPOPUP_CHOOSE_GOODY_HUT_REWARD, item, x, y);
        case -71: return !flags && unitChoice(owner, BUTTONPOPUP_RETURN_CIVILIAN, item, x, y);
        case -72: return cancelUnitOrder(owner, item, x, y, flags);
        case -73: return disbandUnit(owner, item, x, y, flags);
        case -78: return unitMission(owner, item, x, y, flags, true);
        case COUP: return !flags && stageCoup(owner, item, x, y, true);
        case -81: return automation(owner, item, x, y, flags, true);
        case -85: return !y && !flags && buyOut(owner, item, x);
        case -86: return improveTile(owner, item, x, y, flags);
        case -87: return queueMove(owner, item, x, y, flags, true);
        case -88: return !flags && routeTo(owner, item, x, y, true);
        case -91: return !flags && commandType(owner, item, x, y, true);
        case -92: return queueRoute(owner, item, x, y, flags, true);
        case -93: return !flags && cityTask(owner, item, x, y, true);
        case -94: return !y && !flags && minorUnits(owner, item, x, true);
        case -111: return !x && !y && !flags && denounce(owner, item, true);
        case -112: return presentUnit(owner, item, x, y, flags, true);
        default: return false;
        }
    }

    int adjudicateFixed(lua_State* L, int tag, int width)
    {
        const int owner = luaL_checkint(L, 1), item = luaL_checkint(L, 2);
        const int x = width >= 3 ? luaL_checkint(L, 3) : 0;
        const int y = width >= 4 ? luaL_checkint(L, 4) : 0;
        const int flags = width >= 5 ? luaL_checkint(L, 5) : 0;
        lua_pushboolean(L, isReferee() && !liveInput() && BoundSeat::isSeat(owner) &&
            !TurnGate::received(owner) && applyFixed(tag, owner, item, x, y, flags));
        return 1;
    }

    // The turn ended before the server saw this click, so nothing will answer it.
    static void dropLate(const Order& local)
    {
        if (local.unit == -2 || local.unit == -13) declineDraft(local);
        else if (local.unit == -27 && !local.x) declinePantheon(local.mission);
        else if (local.unit != -16) orderNotice(liveSeat, "closed");
    }

    static bool applyChoice(const Order& order, bool prior, const unsigned long* seed)
    {
        // A pillage, a liberated city and a ruin roll dice inside their own handlers.
        const bool rolls = order.unit == -28 || order.unit == -70 ||
            (order.unit >= 0 && order.mission == CvTypes::getMISSION_PILLAGE());
        if (!active() || order.sequence != sequence || order.turn != turn || order.shift ||
            (seed && !rolls && order.unit != -78 && order.unit != COUP)) return false;
        if (order.unit == -113) {
            // The server hands over a seat or changes its augments. Nobody's own click can ask for this.
            if (order.owner != -2 || order.flags || !Regency::apply(order.mission, order.x, order.y)) return false;
            resolved = true;
            resultCount = 0;
            return true;
        }
        if (!BoundSeat::isSeat(order.owner)) return false;
        const Order& local = orders[liveSeat];
        if (order.unit == -5) {
            // The command journal orders a completion beside moves. The turn
            // socket independently confirms the local click and grants the pair.
            if (order.x || order.y || order.flags ||
                !TurnGate::record(order.turn, order.owner, order.mission)) return false;
            if (local.sequence && !prior) dropLate(local);
            resolved = true;
            resultCount = 0;
            return true;
        }
        if (order.unit == REOPEN) {
            // The order which took back End Turn stays held and follows this one.
            const bool button = order.owner == liveSeat && local.unit == REOPEN;
            if (order.mission || order.x || order.y || order.flags || (local.sequence && !prior && !button) ||
                !TurnGate::reopen(order.turn, order.owner, button)) return false;
            resolved = true;
            resultCount = 0;
            return true;
        }
        if (BoundSeat::active() && TurnGate::received(order.owner)) return false;
        if (order.owner == liveSeat) {
            if (memcmp(&local, &order, sizeof(Order))) return false;
        } else if (local.sequence && !prior) return false;
        if (rolls && seed && !alignDraw(*seed)) return false;
        if (order.unit >= 0) return applyUnitAction(order);

        // Some handlers complete their own dispatch (including draft failure
        // and resume). The other SDK calls share the success path below.
        const int owner = order.owner, item = order.mission;
        const int x = order.x, y = order.y, flags = order.flags;
        if (seed && !rolls) {
            // Undo a discarded local draw only once the whole order passes.
            // From here every draw belongs to the mission. A partial result
            // must hold this game, never repeat the mission.
            if (!(order.unit == COUP ? !flags && stageCoup(owner, item, x, y, false)
                                     : unitMission(owner, item, x, y, flags, false)) || !alignDraw(*seed)) return false;
            resolved = true;
            resultCount = 0;
            dispatchFailed = !applyFixed(order.unit, owner, item, x, y, flags);
            return true;
        }
        bool accepted;
        switch (order.unit) {
        case -2: return applyDraft(order);
        case -3: return applyProduction(order);
        case -4: return applyResearch(order);
        case -14: return applyPolicy(order);
        case -15: accepted = wakeUnit(order); break;
        case -16: return applyResume(order);
        case -17: return applyQueue(order);
        case -19: return applyCitizen(order);
        case -27: return applyPantheon(order);
        case -28: return applyCapture(order);
        case -29: return applyPlot(order);
        case -30: case -44: return applyPurchase(order);
        case -38: case -39:
            accepted = religionAction(owner, item, x, y, flags, order.unit == -39, arrivedName, (int)strlen(arrivedName));
            break;
        case -46: accepted = faithMission(owner, item, x, y, flags); break;
        case -47:
            accepted = (y == 0 || y == 1) && !flags && chooseGreatPerson(owner, item, x, y == 1, true);
            break;
        case -51: case -52: case -53:
            accepted = leagueAction(owner, order.unit, item, x, y, flags);
            break;
        case -56: case -57:
            accepted = espionageAction(owner, order.unit, item, x, y, flags, true);
            break;
        case -60: accepted = assemblePart(owner, item, x, y, flags); break;
        default: accepted = applyFixed(order.unit, owner, item, x, y, flags); break;
        }
        if (!accepted) return false;
        resolved = true;
        resultCount = 0;
        return true;
    }

    bool hold(int owner, int unit, int mission, int x, int y, int flags, bool shift, bool selection)
    {
#ifdef CHM_SP_SMOKE
        if (localPending() && !selection) return false;
#endif
        if (selection && liveInput() && owner == liveSeat && approvedOwner != owner &&
            (BoundSeat::active() || eligible(owner, mission))) {
            // The question about war belongs to the click, also when that has to wait.
            if (!taken && !shift && mission == CvTypes::getMISSION_MOVE_TO() && eligible(owner, mission) &&
                (inputClosed(owner) || askWar(owner, unit, x, y))) return true;
            const Order click = {UNIT_MISSION, turn, owner, unit, mission, x, y, flags, shift ? 1 : 0};
            if (takeInput(click) != SEND) return true;
        }
        const Taken mark;
        const bool removeHeresy = mission == CvTypes::getMISSION_REMOVE_HERESY();
        if ((removeHeresy || mission == CvTypes::getMISSION_SPREAD_RELIGION()) && liveInput()) {
            if (selection && owner == liveSeat && !flags && !shift) {
                CvUnit* actor = controlledUnit(owner, unit);
                CvCity* city = actor ? actor->GetSpreadReligionTargetCity() : NULL;
                if (city && actor->CanStartMission(mission, -1, -1))
                    submitChoice(owner, -46, unit, removeHeresy ? 1 : 0,
                                 actor->plot()->GetPlotIndex(), city->plot()->GetPlotIndex());
                else orderNotice(owner, "unavailable");
            }
            return true;
        }
        const bool enhance = mission == CvTypes::getMISSION_ENHANCE_RELIGION();
        if ((enhance || mission == CvTypes::getMISSION_FOUND_RELIGION()) && liveInput()) {
            if (selection && owner == liveSeat && !flags && !shift) {
                CvUnit* actor = controlledUnit(owner, unit);
                if (actor && (enhance ? actor->CanEnhanceReligion(actor->plot()) : actor->CanFoundReligion(actor->plot())))
                    submitChoice(owner, enhance ? -39 : -38, 0, unit, actor->plot()->GetPlotIndex(), 0);
                else orderNotice(owner, "unavailable");
            }
            return true;
        }
        if (mission == CvTypes::getMISSION_SPACESHIP() && liveInput()) {
            if (selection && owner == liveSeat && !flags && !shift) {
                CvUnit* actor = availablePart(owner, unit);
                if (actor) {
                    const ProjectTypes project = (ProjectTypes)actor->getUnitInfo().GetSpaceshipProject();
                    submitChoice(owner, -60, unit, actor->plot()->GetPlotIndex(), project,
                                 GET_TEAM(actor->getTeam()).getProjectCount(project));
                } else orderNotice(owner, "unavailable");
            }
            return true;
        }
        // Golden Age and Give Policies with a data argument are animation-only.
        const bool culture = x == -1 && (mission == CvTypes::getMISSION_GIVE_POLICIES() ||
            mission == CvTypes::getMISSION_GOLDEN_AGE() || mission == CvTypes::getMISSION_GREAT_WORK());
        if (liveInput() && (culture || mission == CvTypes::getMISSION_DISCOVER() ||
            mission == CvTypes::getMISSION_HURRY() || mission == CvTypes::getMISSION_TRADE() || personBuild(mission, x))) {
            if (selection && owner == liveSeat && !flags && !shift && y == -1) {
                CvUnit* actor = controlledUnit(owner, unit);
                if (actor && actor->IsGreatPerson())
                    submitChoice(owner, -35, unit, actor->plot()->GetPlotIndex(), mission, personTarget(*actor, mission, x));
                else orderNotice(owner, "unavailable");
            }
            return true;
        }
        if (selection && mission == CvTypes::getMISSION_REBASE() && liveInput()) {
            if (owner != liveSeat || flags || shift || !GC.getMap().isPlot(x, y)) {
                if (shift) orderNotice(owner, "shift");
                return true;
            }
            CvUnit* actor = controlledUnit(owner, unit);
            CvPlot* target = GC.getMap().plot(x, y);
            if (actor && actor->CanStartMission(mission, x, y))
                submitChoice(owner, -59, unit, actor->plot()->GetPlotIndex(), target->GetPlotIndex(),
                             target->isCity() ? target->getPlotCity()->GetID() : 0);
            else orderNotice(owner, "unavailable");
            return true;
        }
        const bool home = mission == CvTypes::getMISSION_CHANGE_TRADE_UNIT_HOME_CITY();
        if ((home || mission == CvTypes::getMISSION_ESTABLISH_TRADE_ROUTE()) && liveInput()) {
            if (selection && owner == liveSeat && !flags && !shift) {
                CvUnit* actor = controlledUnit(owner, unit);
                // The home chooser sends coordinates. Route dispatch already uses a plot index.
                if (actor && actor->isTrade() && (home ? GC.getMap().isPlot(x, y) : y >= 0))
                    submitChoice(owner, -34, unit, actor->plot()->GetPlotIndex(),
                                 home ? GC.getMap().plot(x, y)->GetPlotIndex() : x, home ? CHANGE_TRADE_HOME : y);
                else orderNotice(owner, "unavailable");
            }
            return true;
        }
        // The stock and EUI shore buttons use distinct mission IDs. After
        // the same SDK target checks, they follow the ordinary map click.
        const bool boarding = mission == CvTypes::getMISSION_EMBARK();
        if (selection && (boarding || mission == CvTypes::getMISSION_DISEMBARK()) && liveInput()) {
            if (owner != liveSeat || flags || shift || !GC.getMap().isPlot(x, y)) {
                if (shift) orderNotice(owner, "shift");
                return true;
            }
            CvUnit* actor = controlledUnit(owner, unit);
            CvPlot* goal = GC.getMap().plot(x, y);
            if (!actor || !goal->isAdjacent(actor->plot()) || !actor->CanStartMission(mission, x, y) ||
                !(boarding ? actor->canEmbarkOnto(*actor->plot(), *goal, false, true) :
                             actor->canDisembarkOnto(*goal, true))) {
                orderNotice(owner, "unavailable");
                return true;
            }
            mission = CvTypes::getMISSION_MOVE_TO();
        }
        if (unitAction(mission) && liveInput()) {
            if (!selection) return !resolved;
            const bool build = mission == CvTypes::getMISSION_BUILD();
            if (owner == liveSeat && (build || x == -1) && y == -1 && !flags && !shift) {
                CvUnit* actor = actionUnit(owner, unit, mission, x);
                if (actor) {
                    const int item = mission == CvTypes::getMISSION_PILLAGE() ? pillageTarget(*actor->plot()) :
                        (build ? x : 0);
                    submitChoice(owner, unit, mission, actor->getX(), actor->getY(), item);
                } else if (mission == CvTypes::getMISSION_SKIP() && waitingUnit(owner, unit)) {
                    // Space can target last turn's fortified unit. Never
                    // redirect the player's skip to a different unit.
                    const CvPlayer& player = GET_PLAYER((PlayerTypes)owner);
                    const EndTurnBlockingTypes block = player.GetEndTurnBlockingType();
                    const bool next = (block == ENDTURN_BLOCKING_UNITS || block == ENDTURN_BLOCKING_UNIT_NEEDS_ORDERS)
                        && player.GetFirstReadyUnit();
                    orderNotice(owner, next ? "nextUnit" : "wakeUnit");
                } else orderNotice(owner, "unavailable");
            } else orderNotice(owner, "unsupported");
            return true;
        }
        if (selection && singleMission(mission) && liveInput()) {
            CvUnit* actor = owner == liveSeat ? controlledUnit(owner, unit) : NULL;
            const int origin = actor ? actor->plot()->GetPlotIndex() : -1;
            const int target = GC.getMap().isPlot(x, y) ? GC.getMap().plot(x, y)->GetPlotIndex() : -1;
            if (!flags && !shift && unitMission(owner, unit, mission, origin, target, false))
                submitChoice(owner, -78, unit, mission, origin, target);
            else orderNotice(owner, "unavailable");
            return true;
        }
        const bool route = mission == CvTypes::getMISSION_ROUTE_TO();
        const bool later = !shift && mission == CvTypes::getMISSION_MOVE_TO() && selection && liveInput() &&
            restingUnit(owner, unit);
        if (selection && (route || later || (shift && eligible(owner, mission))) && liveInput()) {
            if (inputClosed(owner)) return true;
            CvUnit* actor = GC.getMap().isPlot(x, y) && !flags ? controlledUnit(owner, unit) : NULL;
            const int tile = actor ? actor->plot()->GetPlotIndex() : -1;
            const int target = actor ? GC.getMap().plot(x, y)->GetPlotIndex() : -1;
            if (later) {
                // Without movement left, a plain click sets the route for later turns.
                if (actor && queueMove(owner, unit, tile, -1, target, false)) submitChoice(owner, -87, unit, tile, -1, target);
                else orderNotice(owner, "move");
                return true;
            }
            if (route) {
                const int count = actor ? actor->GetLengthMissionQueue() : 0;
                // An idle worker starts at once, with or without Shift.
                if (shift && !(actor && actor->ReadyToMove())) {
                    if (!actor || !queueable(owner, unit)) orderNotice(owner, "shift");
                    else if (queueRoute(owner, unit, tile, count, target, false))
                        submitChoice(owner, -92, unit, tile, count, target);
                    else orderNotice(owner, "unavailable");
                } else if (actor && routeTo(owner, unit, tile, target, false)) submitChoice(owner, -88, unit, tile, target, 0);
                else orderNotice(owner, "unavailable");
                return true;
            }
            const Order click = {sequence, turn, owner, unit, mission, x, y, flags, 0};
            const bool move = actor && mission == CvTypes::getMISSION_MOVE_TO();
            // An idle unit starts its first leg at once, as on a plain click.
            if (move && actor->ReadyToMove() && actor->getDomainType() != DOMAIN_AIR && !attackTarget(click, *actor))
                shift = false;
            else {
                if (!move || !queueable(owner, unit)) orderNotice(owner, "shift");
                else {
                    const int count = actor->GetLengthMissionQueue();
                    if (queueMove(owner, unit, tile, count, target, false))
                        submitChoice(owner, -87, unit, tile, count, target);
                    else orderNotice(owner, "move");
                }
                return true;
            }
        }
        if (!eligible(owner, mission)) return selection && refuseNative(owner);
        if (selection && liveInput()) {
            if (inputClosed(owner) || (mission == CvTypes::getMISSION_MOVE_TO() && askWar(owner, unit, x, y))) return true;
            watching = false;
        }
        if (!active()) return false;
        if (!selection && replaying && replaying->owner == owner && replaying->unit == unit &&
            nativeMission(replaying->mission) == mission && replaying->x == x && replaying->y == y &&
            replaying->flags == flags && replaying->shift == (shift ? 1 : 0)) {
            replaying = NULL;
            return false;
        }
        if (watching || (channel != INVALID_SOCKET && !selection)) return true;
        Order order = {sequence, turn, owner, unit, mission, x, y, flags, shift ? 1 : 0};
        if (selection && paths && mission == CvTypes::getMISSION_MOVE_TO()) {
            const CvUnit* actor = GET_PLAYER((PlayerTypes)owner).getUnit(unit);
            if (actor && (actor->getDomainType() == DOMAIN_AIR || attackTarget(order, *actor))) order.mission = MOVE_ATTACK;
        }
        if (selection && paths && (order.mission == MOVE_ATTACK || order.mission == CvTypes::getMISSION_RANGE_ATTACK() ||
                                   order.mission == CvTypes::getMISSION_SWAP_UNITS())) {
            CvUnit* target = flags ? NULL : targetUnit(order);
            if (target) order.flags = target->GetID();
            else if (flags || order.mission == CvTypes::getMISSION_SWAP_UNITS()) {
                // Nothing is held after this click. Other players' orders still have to get through.
                if (liveInput() && !orders[owner].sequence) watching = true;
                orderNotice(owner, "unavailable");
                return true;
            }
        }
        if (!orders[owner].sequence) {
            orders[owner] = order;
            if (selection) {
                QueryPerformanceCounter(&selected.tick);
                selected.order = order;
            }
            sendSelection(order);
#ifdef CHM_SP_SMOKE
            if (localPending()) {
                phase = requestReceipt ? "pending" : "held";
                started = GetTickCount();
                if (sendError) finishLocal("send error");
            }
#endif
        }
        return true;
    }

    // Send the next kept click once the order before it is settled. It passes
    // the same checks as a click made now.
    void sendKept()
    {
        if (!keptCount) return;
        const bool late = finished() || BoundSeat::expired() || kept[0].turn != GC.getGame().getGameTurn();
        if (!late && (orders[liveSeat].sequence || BoundSeat::waiting() || !liveReady() || walking(kept[0]))) return;
        const Order next = kept[0];
        memmove(kept, kept + 1, --keptCount * sizeof(Order));
        const Taken mark;
        sendingKept = true;
        CvCity* city;
        if (late) dropLate(next);
        else switch (next.sequence) {
        case UNIT_MISSION:
            hold(next.owner, next.unit, next.mission, next.x, next.y, next.flags, next.shift != 0, true);
            break;
        case WAR_MISSION:
            followWar(next);
            break;
        case UNIT_COMMAND:
            holdCommand(next.owner, next.unit, next.mission, next.x, next.y, next.flags != 0);
            break;
        case CITY_PRODUCTION:
            city = GET_PLAYER((PlayerTypes)next.owner).getCity(next.unit);
            if (city) holdProduction(city, next.mission, next.x, (next.y & 1) != 0, (next.y & 2) != 0, (next.y & 4) != 0);
            else orderNotice(next.owner, "unavailable");
            break;
        case CITY_CITIZENS:
            city = GET_PLAYER((PlayerTypes)next.owner).getCity(next.unit);
            if (city) sendCitizens(*city, next.mission, next.x, next.y != 0);
            else orderNotice(next.owner, "unavailable");
            break;
        case RESEARCH:
            clickResearch(next.unit, next.mission, next.x, next.y != 0);
            break;
        default:
            // A popup which waits for its answer has to open again.
            if (!submitChoice(next.owner, next.unit, next.mission, next.x, next.y, next.flags) &&
                (next.unit == -2 || next.unit == -13 || next.unit == -27)) dropLate(next);
        }
        sendingKept = false;
    }

    // Both the launcher gate and the passive client's replay reach the
    // same SDK call after the unit has been found and the hold has cleared.
    void recordDispatch(int owner, int unit, int mission, int x, int y)
    {
        if (unit == -3 || unit == -4 || unitAction(mission)) {
            if (liveSeat < 0 || !BoundSeat::isSeat(owner)) return;
        } else if (!eligible(owner, mission) || (channel == INVALID_SOCKET && !getenv("CHM_PROBE_GATE_PORT"))) return;
        QueryPerformanceCounter(&dispatched[owner].tick);
        Order order = {sequence, GC.getGame().getGameTurn(), owner, unit, mission, x, y, 0, 0};
        dispatched[owner].order = order;
    }

#include "LiveView.inl"

    // Answer a missing registration without clearing the held order,
    // canceling a view nonce or advancing this game. The helper has the
    // server's state loaded again if this copy can't go on.
    static void answerPoll(const Order& poll)
    {
        if (poll.owner != liveSeat || poll.mission != -1 || poll.x <= 0 || poll.y ||
            poll.flags || poll.shift || (poll.turn != turn && poll.turn != turn - 1) ||
            (poll.sequence != sequence && poll.sequence != sequence - 1)) return;
        Order status = {sequence, turn, liveSeat, -1, -1, poll.x, orders[liveSeat].sequence,
                        dispatchFailed ? 2 : animating() ? 1 : 0, 0};
        transmit(status);
    }

    // Does this receipt name a unit that is still walking or fighting on this screen?
    static bool moving(const Order& order)
    {
        const int id = order.unit >= 0 ? order.unit : order.mission;
        if (order.sequence != sequence || order.mission == BOMBARD || id < 0 || !BoundSeat::isSeat(order.owner))
            return false;
        const CvUnit* unit = GET_PLAYER((PlayerTypes)order.owner).getUnit(id);
        return unit && unit->IsBusy();
    }

    static void receive(Order& view);
#include "LiveDispatch.inl"

    void update()
    {
        if (channel == INVALID_SOCKET && !sequence) liveInput();
        if (channel == INVALID_SOCKET) return;
        // Civ V still runs. Say so while turns are processed too, when nothing below is read.
        if (BoundSeat::active() && !BoundSeat::watches() && GetTickCount() - aliveAt >= 1000u) {
            aliveAt = GetTickCount();
            Order alive = {sequence, turn, liveSeat, -131, 0, 0, 0, 0, 0};
            transmit(alive);
        }
        if (liveSeat >= 0 && dispatchFailed) {
            Order poll;
            int bytes;
            while ((bytes = recv(channel, (char*)&poll, sizeof(poll), 0)) != SOCKET_ERROR || WSAGetLastError() == WSAEMSGSIZE)
                if (bytes == sizeof(poll) && poll.unit == -1) answerPoll(poll);
            return;
        }
        if (liveSeat >= 0) {
            // Three missed roster pulses, even if the local helper exited.
            if (roster.connected && GetTickCount() - roster.seen >= 9000u) setRoster(0, 0);
            if (!liveReady()) return;
            if (turn != GC.getGame().getGameTurn() && watching) registerLive(sequence);
            BoundSeat::update();
            const DWORD elapsed = GetTickCount() - lastContact;
            if (joining && elapsed >= 500u) {
                Order registration = {sequence, turn, liveSeat, -1, -1, 0, 0, 0, 0};
                transmit(registration);
                lastContact = GetTickCount();
            } else if (pendingSelection.order.sequence && orders[liveSeat].sequence && elapsed >= (retried ? 250u : 15u)) {
                retried = true;
                pendingSelection.current = sequence;
                transmitSelection();
                lastContact = GetTickCount();
            }

            // Don't enter Lua on idle frames. The nonblocking receive loop
            // still leaves orders for moving units queued on the socket.
            u_long bytes = 0;
            if (ioctlsocket(channel, FIONREAD, &bytes) == SOCKET_ERROR || !bytes) return;
            dispatchLive();
            return;
        }
        Order unused = {};
        receive(unused);
    }

    static void receive(Order& view)
    {
#ifdef CHM_SP_SMOKE
        const bool waiting = localPending() && requestReceipt && orders[0].sequence;
        if (waiting && GC.getGame().isPaused()) return;
        if (localPending() && (!localGame() || turn != GC.getGame().getGameTurn() ||
            (!waiting && GetTickCount() - started > (orders[0].sequence ? 2000u : 15000u)))) {
            finishLocal(waiting ? "abandoned" : "expired");
            return;
        }
#endif
        union {
            Order single; LocalReply local; Decision legacy[2]; Step steps[2]; Earlier earlier;
            SeededChoice choice; LiveStep live; LivePair pair; TargetedStep shot; TargetedPair exchange; Chat chat;
            DealReceipt deal;
        } reply;
        bool earlier = false;
        int size;
        for (;;) {
            // A unit can still be on its way here when its next order arrives.
            // Leave that order on the socket until the unit stands still.
            size = recv(channel, (char*)&reply, sizeof(reply), MSG_PEEK);
            if (liveSeat >= 0 && size >= (int)sizeof(Order) && moving(reply.single)) return;
            if ((size = recv(channel, (char*)&reply, sizeof(reply), 0)) == SOCKET_ERROR) break;
            joining = false;
            if (liveSeat >= 0 && size > (int)sizeof(Decision) && named(reply.single)) {
                if (!applyNamed(&reply, size, earlier)) continue;
                break;
            }
            if (liveSeat >= 0 && size >= (int)sizeof(Order) && reply.single.unit == -26) {
                receiveChat(reply.chat, size);
                continue;
            }
            // A refusal is shorter and takes the usual path below.
            if (liveSeat >= 0 && size > (int)sizeof(Decision) && reply.single.unit == DEAL) {
                const int count = (size - sizeof(Decision)) / sizeof(int), next = reply.deal.next;
                if (size > (int)sizeof(DealReceipt) ||
                    (next && (reply.single.owner == liveSeat || next != sequence + 1)) ||
                    !applyDeal(reply.single, reply.deal.terms, count, next != 0)) continue;
                earlier = next != 0;
                break;
            }
            if (liveSeat >= 0 && size == sizeof(Order) && reply.single.unit == -24) {
                noteRoster(reply.single);
                continue;
            }
            if (liveSeat >= 0 && size == sizeof(Order) && reply.single.unit == -90) {
                noteClock(reply.single);
                continue;
            }
            if (BoundSeat::watches() && size == sizeof(Order) && reply.single.unit == -115) {
                // The server's turn ended with the last order applied here.
                if (reply.single.sequence == sequence && reply.single.turn == turn && reply.single.owner == liveSeat)
                    TurnGate::grant();
                continue;
            }
            if (liveSeat >= 0 && BoundSeat::active() && size == sizeof(Order) && reply.single.unit == -1) {
                answerPoll(reply.single);
                continue;
            }
            if (liveSeat >= 0 && size == sizeof(Order) &&
                ((reply.single.unit <= -6 && reply.single.unit >= -11) || reply.single.unit == -23 ||
                 reply.single.unit == -36 || reply.single.unit == -37 || reply.single.unit == -40 ||
                 reply.single.unit == -48 || reply.single.unit == -49 || reply.single.unit == -54)) {
                if (validView(reply.single)) view = reply.single;
                return;
            }
#ifdef CHM_SP_SMOKE
            if (localPending()) {
                const Order& order = reply.single;
                if (size == sizeof(Order) && order.owner == -1) {
                    if (waiting && (order.unit || order.mission || order.x || order.y || order.flags || order.shift))
                        continue;
                    if (!apply(order)) continue;
                    finishLocal("denied");
                    return;
                }
                if (size != (waiting ? sizeof(LocalReply) : sizeof(Order)) || order.owner != 0) continue;
                if (waiting) {
                    const Position& end = reply.local.end;
                    Arrival at = {end.x, end.y, end.moves};
                    if (!apply(order, false, &at)) continue;
                } else if (!apply(order)) continue;
                finishLocal(dispatchFailed ? "failed" : waiting ? "confirmed" : "released");
                return;
            }
#endif
            if (liveSeat >= 0 && size == sizeof(Decision) && reply.legacy[0].remaining == 0) {
                const Order& local = orders[liveSeat];
                if (!local.sequence || memcmp(&local, &reply.single, sizeof(Order))) continue;
                if (TurnGate::waiting() && local.unit != -2 && local.unit != -13 && local.unit != -27) {
                    // Too late to take back End Turn. The last player finished first, or time ran out.
                    orderNotice(liveSeat, "closed");
                } else if (local.unit >= 0 && !unitAction(local.mission)) {
                    // Only an input carried past an earlier receipt can
                    // have missed a window which already closed locally.
                    if (!eligible(liveSeat, local.mission) || !pendingSelection.order.sequence ||
                        pendingSelection.order.sequence >= local.sequence) continue;
                    orderNotice(liveSeat, "contested");
                } else if (local.unit == -2 || local.unit == -13) declineDraft(local);
                else if (local.unit == -27 && !local.x) declinePantheon(local.mission);
                // Reopen the reward or return choice. An opponent may have taken the unit.
                else if ((local.unit == -70 || local.unit == -71) && showUnitChoice(true)) {}
                else orderNotice(liveSeat, "unavailable");
                registerLive(sequence);
                return;
            }
            if (liveSeat >= 0 && size == sizeof(Decision) && reply.single.owner == -1 &&
                reply.legacy[0].remaining == sequence + 1) {
                const Order& empty = reply.single;
                if (empty.unit || empty.mission || empty.x || empty.y || empty.flags || empty.shift ||
                    !apply(empty)) continue;
                earlier = true;
                break;
            }
            if (BoundSeat::active() && size == sizeof(Order) && reply.single.unit == -12) {
                const Order& start = reply.single;
                if (start.sequence == sequence && start.turn == turn && start.owner == liveSeat &&
                    !start.y && !start.flags && !start.shift && BoundSeat::announce(turn, start.mission, start.x))
                    transmit(start);
                continue;
            }
            // Control messages were handled above. A negative unit now
            // denotes a choice tag. Leave movement and targeting to the step paths.
            if (liveSeat >= 0 && (size == sizeof(Order) || size == sizeof(Decision) || size == sizeof(SeededChoice)) &&
                (reply.single.unit < 0 || unitAction(reply.single.mission))) {
                const bool seeded = size == sizeof(SeededChoice);
                const bool prior = size == sizeof(Decision) || (seeded && reply.choice.next);
                // Both layouts keep next in the word after the order.
                const bool turnOrder = reply.single.unit == -5 || reply.single.unit == REOPEN;
                if (prior && ((reply.single.owner == liveSeat && !turnOrder) || reply.legacy[0].remaining != sequence + 1))
                    continue;
                if (!applyChoice(reply.single, prior, seeded ? &reply.choice.seed : NULL)) continue;
                // A simultaneous losing launch has no next selection to preserve.
                earlier = prior && !finished();
                break;
            }
            if (liveSeat >= 0 && (size == sizeof(LiveStep) || size == sizeof(TargetedStep))) {
                const Step& first = reply.live.step;
                const int next = reply.live.next;
                const Target* target = size == sizeof(TargetedStep) ? &reply.shot.target : NULL;
                if (next && (first.order.owner == liveSeat || next != sequence + 1)) continue;
                if (!apply(first.order, false, &first.at, NULL, &reply.live.seed, target)) continue;
                earlier = next != 0;
                if (!earlier && first.order.owner != liveSeat && orders[liveSeat].sequence)
                    orderNotice(liveSeat, "contested");
                break;
            }
            if (liveSeat >= 0 && (size == sizeof(LivePair) || size == sizeof(TargetedPair))) {
                const Target* targets = size == sizeof(TargetedPair) ? reply.exchange.targets : NULL;
                const Step* steps = reply.pair.steps;
                const bool mine = steps[0].order.owner == liveSeat || steps[1].order.owner == liveSeat;
                if ((reply.pair.next && (mine || reply.pair.next != sequence + 1)) ||
                    !applyPair(steps[0], steps[1], &reply.pair.seed, targets)) continue;
                earlier = reply.pair.next != 0;
                if (!earlier && !mine && orders[liveSeat].sequence) orderNotice(liveSeat, "contested");
                break;
            }
            if (liveSeat >= 0 && size == sizeof(Earlier)) {
                const Step& first = reply.earlier.step;
                if (first.order.owner == liveSeat || reply.earlier.next != sequence + 1 ||
                    !apply(first.order, false, &first.at)) continue;
                earlier = true;
                break;
            }
            if (size == sizeof(Order)) {
                if (liveSeat >= 0 && (reply.single.unit || reply.single.mission || reply.single.x ||
                    reply.single.y || reply.single.flags || reply.single.shift)) continue;
                if ((!paths || reply.single.owner == -1) && apply(reply.single)) {
                    if (liveSeat >= 0 && reply.single.owner == -1 && orders[liveSeat].sequence) {
                        const Order& local = orders[liveSeat];
                        if (local.unit == -2 || local.unit == -13) declineDraft(local);
                        else if (local.unit >= 0 && local.mission == CvTypes::getMISSION_MOVE_TO())
                            orderNotice(liveSeat, local.shift ? "shift" : "move");
                        else orderNotice(liveSeat, "unavailable");
                    }
                    break;
                }
            } else if (size == (paths ? sizeof(Step) : sizeof(Decision))) {
                const Step step = paths ? reply.steps[0] : adjacent(reply.legacy[0]);
                if (apply(step.order, false, &step.at)) break;
            } else if (size == (paths ? sizeof(reply.steps) : sizeof(reply.legacy))) {
                if (paths ? applyPair(reply.steps[0], reply.steps[1]) :
                    applyPair(adjacent(reply.legacy[0]), adjacent(reply.legacy[1]))) break;
            }
        }
        if (liveSeat >= 0 && resolved && !dispatchFailed) {
            completed = sequence;
            registerLive(sequence + 1, earlier);
        }
#ifdef CHM_SP_SMOKE
        // Re-query the same local controller, on the original socket. Never submit
        // a second native mission or release an unconfirmed selection on timeout.
        if (waiting && !askedAgain && GetTickCount() - started >= 2000u) {
            askedAgain = true;
            phase = "unknown";
            transmit(orders[0]);
        }
#endif
    }

    int begin(lua_State* L)
    {
        const int id = luaL_checkint(L, 1);
        // The referee may finish a window with no accepted orders, including no submissions.
        if (id <= sequence || (active() && !isReferee()) || !getenv("CHM_TEST_PEER"))
            return luaL_error(L, "Expected a new test window after the previous decision");
        const char* port = getenv("CHM_PROBE_GATE_PORT");
        if (port && channel == INVALID_SOCKET && !connectLauncher(atoi(port)))
            return luaL_error(L, "Could not connect to test launcher");
        const bool watch = lua_toboolean(L, 2) != 0;
        const int seat = GC.getGame().getActivePlayer();
        if (watch && (channel == INVALID_SOCKET || !BoundSeat::isSeat(seat)))
            return luaL_error(L, "Watching requires a connected test seat");
#ifdef CHM_SP_SMOKE
        localUnit = -1;
        phase = "idle";
#endif
        sequence = id;
        turn = GC.getGame().getGameTurn();
        resolved = dispatchFailed = false;
        watching = watch;
        paths = lua_toboolean(L, 4) != 0;
        march = channel != INVALID_SOCKET && (watching || paths || lua_toboolean(L, 3) != 0);
        resultCount = 0;
        sendError = 0;
        memset(orders, 0, sizeof(orders));
        selected.tick.QuadPart = 0;
        memset(dispatched, 0, sizeof(dispatched));
        if (watching) {
            // Register the local return address without creating a playable order.
            Order registration = {sequence, turn, seat, -1, -1, 0, 0, 0, 0};
            transmit(registration);
        }
        return 0;
    }

    static void pushFields(lua_State* L, const Order& order)
    {
        lua_pushinteger(L, order.turn);
        lua_pushinteger(L, order.owner);
        lua_pushinteger(L, order.unit);
        lua_pushinteger(L, order.mission);
        lua_pushinteger(L, order.x);
        lua_pushinteger(L, order.y);
    }

    int pending(lua_State* L)
    {
        const int owner = luaL_checkint(L, 1);
        if (sendError) return luaL_error(L, "Could not send mission to test launcher (%d)", sendError);
        if (!BoundSeat::isSeat(owner) || !orders[owner].sequence) return 0;
        const Order& order = orders[owner];
        pushFields(L, order);
        lua_pushinteger(L, order.flags);
        lua_pushinteger(L, order.shift);
        return 8;
    }

    int timing(lua_State* L)
    {
        const int owner = luaL_optint(L, 1, -1);
        if (owner < -1 || owner >= BoundSeat::MAX_SEATS) return 0;
        const TimedOrder& sample = owner == -1 ? selected : dispatched[owner];
        if (!sample.tick.QuadPart) return 0;
        if (liveSeat >= 0 && sample.order.sequence != (owner == -1 && !watching ? sequence : completed)) return 0;
        LARGE_INTEGER frequency;
        QueryPerformanceFrequency(&frequency);
        pushFields(L, sample.order);
        lua_pushnumber(L, sample.tick.QuadPart * 1000.0 / frequency.QuadPart);
        return 7;
    }

    int status(lua_State* L)
    {
        if (dispatchFailed) return luaL_error(L, "SDK did not reach the confirmed step");
        lua_pushinteger(L, liveSeat >= 0 ? completed : (resolved ? sequence : 0));
        return 1;
    }

    int correction(lua_State* L)
    {
        const int position = luaL_optint(L, 1, 1);
        if (position < 1 || position > resultCount) return 0;
        const Correction& last = results[position - 1];
        lua_pushinteger(L, liveSeat >= 0 ? completed : sequence);
        lua_pushinteger(L, last.observed);
        lua_pushinteger(L, last.expected);
        lua_pushinteger(L, last.after);
        lua_pushinteger(L, last.owner);
        if (last.before != last.budget) {
            lua_pushinteger(L, last.before);
            lua_pushinteger(L, last.budget);
            return 7;
        }
        return 5;
    }

    static Order readOrder(lua_State* L)
    {
        Order order = {luaL_checkint(L, 1), luaL_checkint(L, 2), luaL_checkint(L, 3),
                       luaL_checkint(L, 4), luaL_checkint(L, 5), luaL_checkint(L, 6),
                       luaL_checkint(L, 7), luaL_checkint(L, 8), luaL_checkint(L, 9)};
        return order;
    }

    int confirm(lua_State* L)
    {
        // In launcher mode there is no second confirmation path through Lua.
        lua_pushboolean(L, channel == INVALID_SOCKET && apply(readOrder(L)));
        return 1;
    }

    int adjudicate(lua_State* L)
    {
        Approval approval = {};
        bool accepted = isReferee() && channel == INVALID_SOCKET && apply(readOrder(L), true, NULL, &approval);
        lua_pushboolean(L, accepted);
        if (accepted && paths) {
            lua_pushinteger(L, approval.origin.x);
            lua_pushinteger(L, approval.origin.y);
            lua_pushinteger(L, approval.origin.moves);
            lua_pushinteger(L, approval.target.id);
            lua_pushinteger(L, approval.target.hp);
            lua_pushinteger(L, approval.target.shooterHP);
            lua_pushboolean(L, approval.repeats);
            return 8;
        }
        return 1;
    }

    int replaySteps(lua_State* L)
    {
        // An idle seat has no local click to release. On a fresh authority
        // replay, verify the engine result directly without applying repairs.
        const int count = lua_gettop(L);
        const int now = luaL_checkint(L, 1);
        if (!getenv("CHM_TEST_PEER") || now != GC.getGame().getGameTurn() ||
            (count != 1 && count != 12 && count != 23)) return luaL_error(L, "Invalid step replay");
        const bool held = active();
        if (held) {
            const int seat = GC.getGame().getActivePlayer();
            if (!paths || !march || watching || count != 12 || !BoundSeat::isSeat(seat) ||
                orders[seat].sequence != sequence || !eligible(seat, orders[seat].mission) ||
                luaL_checkint(L, 2) == seat)
                return luaL_error(L, "Expected one earlier opponent move during a local selection");
        }
        Step steps[2];
        int size = 0;
        for (int i = 2; i <= count; i += 11) {
            Order order = {0, now, luaL_checkint(L, i), luaL_checkint(L, i+1), luaL_checkint(L, i+2),
                           luaL_checkint(L, i+3), luaL_checkint(L, i+4), 0, 0};
            Arrival at = {luaL_checkint(L, i+5), luaL_checkint(L, i+6), luaL_checkint(L, i+7),
                          {luaL_checkint(L, i+8), luaL_checkint(L, i+9), luaL_checkint(L, i+10)}};
            if (eligible(order.owner, order.mission) && order.mission == CvTypes::getMISSION_SWAP_UNITS()) {
                CvUnit* partner = targetUnit(order);
                if (!partner) return luaL_error(L, "Missing swap partner");
                order.flags = partner->GetID();
            }
            if (!eligible(order.owner, order.mission) || !canExecute(order, true, &at, size ? steps : NULL))
                return luaL_error(L, "Illegal replayed step");
            steps[size].order = order;
            steps[size++].at = at;
        }
        resultCount = 0;
        for (int i = 0; i < size; ++i) {
            const Order& order = steps[i].order;
            const Arrival& at = steps[i].at;
            if (i && !canExecute(order, true, &at, NULL)) return luaL_error(L, "Invalid second step");
            if (held && order.mission != BOMBARD && order.mission != CvTypes::getMISSION_SWAP_UNITS()) replaying = &order;
            const bool exploring = explores(order);
            int before = pushMission(order, &at);
            if (replaying) {
                replaying = NULL;
                return luaL_error(L, "Opponent replay did not reach the held mission gate");
            }
            if (!isReferee() && !finishStep(order, &at, true, before, exploring)) return luaL_error(L, "Wrong step endpoint");
        }
        return 0;
    }
}
