#include "CvGameCoreDLLPCH.h"
#if defined(CHM_DEV_PANEL) || defined(CHM_MATCH_VIEW) || defined(CHM_BNW_OBSERVER)
#include "ChmSpectator.h"
#if !defined(CHM_BNW_OBSERVER) && !defined(CHM_PLAIN_MATCH)
#include "../units/CHMUnits.h"
#endif
#include "CvCityCitizens.h"
#include "CvGameCoreUtils.h"
#include "CvInfos.h"
#include "CvMinorCivAI.h"
#include "CvReligionClasses.h"
#include "CvStringUtils.h"
#include "CvTechClasses.h"
#include "CvTreasury.h"
#include "Lua/CvLuaArgsHandle.h"
#include "Lua/CvLuaSupport.h"
#include <sstream>
#include <iomanip>
#include <locale>

namespace ChmSpectator {
namespace {
    struct Expense {
        int turn, amount, item, city;
        bool faith;
        std::string kind, label;
    };

    // Store each attack once. The target's losses are the same entry seen
    // from the opposite direction, even when both units retaliate on one turn.
    struct Hits {
        int damage, kills, destroyed;
        Hits() : damage(0), kills(0), destroyed(0) {}
        void add(const Hits& other)
        {
            damage += other.damage;
            kills += other.kills;
            destroyed += other.destroyed;
        }
    };

    // Local reporting only. None of this is synchronized or serialized.
    struct Totals {
        double military, other, turnMilitary, turnOther;
        int gold, faith, upgrades, upgradeGold;
        int ruins, deficitLost, deficitLosses;
        Hits against[MAX_MAJOR_CIVS];
        std::vector<Expense> purchases;
        Totals() : military(0), other(0), turnMilitary(0), turnOther(0),
                   gold(0), faith(0), upgrades(0), upgradeGold(0),
                   ruins(0), deficitLost(0), deficitLosses(0) {}
    };
    Totals totals[MAX_MAJOR_CIVS];
    int startTurn = -1;
    bool reading = false;

    bool major(int id) { return id >= 0 && id < MAX_MAJOR_CIVS; }

#if defined(CHM_BNW_OBSERVER) || defined(CHM_PLAIN_MATCH)
    const CvUnit* capturedUnit = NULL;
    bool captured(const CvUnit& unit)
    {
        return capturedUnit == &unit || unit.getCapturingPlayer() != NO_PLAYER;
    }
#else
    bool captured(const CvUnit& unit) { return ChmUnits::IsBeingCaptured(unit); }
#endif

#ifndef CHM_BNW_OBSERVER
    // The cache path supplied by Civ V follows the active Documents profile.
    // Append complete records independently of the game's optional log manager,
    // whose printf buffer can truncate a large late-game snapshot.
    bool publish(const std::string& line, bool world = false, bool initial = false)
    {
#ifdef CHM_MATCH_VIEW
        if (!Enabled()) return false;
        std::wstring path = CvStringUtils::FromUTF8ToUTF16(getenv("CHM_SPECTATOR_FEED"));
#else
        const char* cache = gDLL->GetCacheFolderPath();
        if (!cache || !*cache) return false;
        std::wstring path = CvStringUtils::FromUTF8ToUTF16(cache);
        size_t end = path.find_last_not_of(L"\\/");
        size_t slash = path.find_last_of(L"\\/", end);
        if (slash == std::wstring::npos) return false;
        path.resize(slash + 1);
        path += L"Logs";
        CreateDirectoryW(path.c_str(), NULL);
#endif
        path += world ? L"\\CHMWorld.jsonl" : L"\\CHMSpectator.jsonl";
        HANDLE file = CreateFileW(path.c_str(), initial ? GENERIC_WRITE : FILE_APPEND_DATA,
            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL, initial ? CREATE_ALWAYS : OPEN_ALWAYS,
            FILE_ATTRIBUTE_NORMAL, NULL);
        if (file == INVALID_HANDLE_VALUE) return false;
        DWORD written = 0;
        BOOL ok = WriteFile(file, line.data(), static_cast<DWORD>(line.size()), &written, NULL);
        CloseHandle(file);
        return ok && written == line.size();
    }
#endif

    // One traversal for the live Lua table and the JSONL snapshots. Lua uses
    // one-based sequence indexes while field values keep their original DB IDs.
    class Report {
        struct Frame {
            const char* name;
            int count;
            bool array;
            Frame(const char* key, bool list) : name(key), count(0), array(list) {}
        };
        std::vector<Frame> stack;
        std::ostringstream json;
        lua_State* L;

        void quoted(const char* value)
        {
            static const char hex[] = "0123456789abcdef";
            json << '"';
            for (const char* p = value; p && *p; ++p)
            {
                const unsigned char c = *p;
                if (c < 32) json << "\\u00" << hex[c / 16] << hex[c % 16];
                else
                {
                    if (c == '"' || c == '\\') json << '\\';
                    json << *p;
                }
            }
            json << '"';
        }
        void prefix(const char* key)
        {
            if (stack.empty()) return;
            if (++stack.back().count > 1 && !L) json << ',';
            if (key && !L) json << '"' << key << "\":";
        }
        void assign(const char* key)
        {
            if (!L || stack.empty()) return;
            if (key) lua_setfield(L, -2, key);
            else lua_rawseti(L, -2, stack.back().count);
        }
    public:
        explicit Report(lua_State* state = NULL) : L(state)
        {
            json.imbue(std::locale::classic());
            json << std::setprecision(12);
        }
        bool live() const { return L != NULL; }
        void begin(const char* key = NULL, bool array = false)
        {
            prefix(key);
            if (L) lua_newtable(L);
            else json << (array ? '[' : '{');
            stack.push_back(Frame(key, array));
        }
        void list(const char* key) { begin(key, true); }
        void end()
        {
            Frame frame = stack.back();
            stack.pop_back();
            if (!L) json << (frame.array ? ']' : '}');
            assign(frame.name);
        }
        void number(const char* key, double value)
        {
            prefix(key);
            if (L) lua_pushnumber(L, value);
            else json << value;
            assign(key);
        }
        void text(const char* key, const char* value)
        {
            prefix(key);
            if (L) lua_pushstring(L, value ? value : "");
            else quoted(value);
            assign(key);
        }
        void flag(const char* key, bool value)
        {
            prefix(key);
            if (L) lua_pushboolean(L, value);
            else json << (value ? "true" : "false");
            assign(key);
        }
#ifndef CHM_BNW_OBSERVER
        std::string str() const { return json.str(); }
        void write()
        {
            json << '\n';
            publish(json.str());
        }
#endif
    };

    void writeCombat(Report& out, const Hits& dealt, const Hits& taken)
    {
        out.number("damage", dealt.damage);
        out.number("received", taken.damage);
        out.number("destroyed", dealt.destroyed);
        out.number("losses", taken.destroyed);
        out.number("kills", dealt.kills);
        out.number("lost", taken.kills);
    }

    void opponents(Report& out, int player)
    {
        Hits dealt, taken;
        out.list("opponents");
        for (int i = 0; i < MAX_MAJOR_CIVS; ++i)
        {
            const Hits& attack = totals[player].against[i];
            const Hits& defense = totals[i].against[player];
            if (!attack.damage && !attack.kills && !defense.damage && !defense.kills) continue;
            dealt.add(attack);
            taken.add(defense);
            out.begin();
            out.number("id", i);
            writeCombat(out, attack, defense);
            out.end();
        }
        out.end();
        // Forced disbands add to the owner's losses without crediting an opponent.
        const Totals& t = totals[player];
        out.number("deficitLost", t.deficitLost);
        out.number("deficitLosses", t.deficitLosses);
        taken.kills += t.deficitLost;
        taken.destroyed += t.deficitLosses;
        writeCombat(out, dealt, taken);
    }

    int valueOf(const CvUnit& unit)
    {
        if (unit.getUnitInfo().GetProductionCost() <= 0) return 0;
        return GET_PLAYER(unit.getOwner()).getProductionNeeded(unit.getUnitType());
    }

    void describe(Report& out, const Expense& expense)
    {
        out.number("turn", expense.turn);
        out.text("event", expense.faith ? "faith" : "gold");
        out.number("amount", expense.amount);
        out.text("kind", expense.kind.c_str());
        out.number("item", expense.item);
        out.number("city", expense.city);
        out.text("label", expense.label.c_str());
    }

#ifndef CHM_BNW_OBSERVER
    void cityState(Report& out, CvCity& city)
    {
        int item = -1;
        const char* kind = "idle";
        if (city.isProductionUnit()) { kind = "unit"; item = city.getProductionUnit(); }
        else if (city.isProductionBuilding()) { kind = "building"; item = city.getProductionBuilding(); }
        else if (city.isProductionProject()) { kind = "project"; item = city.getProductionProject(); }
        else if (city.isProductionProcess()) { kind = "process"; item = city.getProductionProcess(); }
        else if (city.isProductionSpecialist()) { kind = "specialist"; item = city.getProductionSpecialist(); }
        out.begin();
        out.number("id", city.GetID());
        out.text("name", city.getName().c_str());
        // A default city name has a localization key. A renamed city has
        // literal text, even if the player chose another city's name.
        if (!out.live()) out.text("nameKey", city.getNameKey());
        out.flag("capital", city.isCapital());
        out.number("population", city.getPopulation());
        out.number("food", city.getYieldRateTimes100(YIELD_FOOD, false) / 100.0);
        int surplus = city.foodDifferenceTimes100(false);
        out.number("surplus", surplus / 100.0);
        out.number("growthTurns", surplus > 0 && !city.GetCityCitizens()->IsForcedAvoidGrowth()
            ? city.getFoodTurnsLeft() : -1);
        out.number("foodStored", city.getFoodTimes100() / 100.0);
        out.number("foodNeeded", city.growthThreshold());
        int production = city.getCurrentProductionDifferenceTimes100(false, false);
        out.number("production", production / 100.0);
        if (item >= 0 && !city.isProductionProcess() && production > 0)
            out.number("productionTurns", city.getProductionTurnsLeft());
        out.text("kind", kind);
        out.number("item", item);
        out.number("progress", city.getProductionTimes100() / 100.0);
        out.number("cost", item < 0 || city.isProductionProcess() ? 0 : city.getProductionNeeded());
        out.end();
    }

    void greatPeople(Report& out, CvPlayer& player)
    {
        out.list("greatPeople");
        int idx;
        for (CvCity* city = player.firstCity(&idx); city; city = player.nextCity(&idx))
        {
            CvCityCitizens* citizens = city->GetCityCitizens();
            for (int i = 0; i < GC.getNumSpecialistInfos(); ++i)
            {
                SpecialistTypes type = static_cast<SpecialistTypes>(i);
                CvSpecialistInfo* info = GC.getSpecialistInfo(type);
                if (!info || info->getGreatPeopleUnitClass() == NO_UNITCLASS) continue;
                UnitClassTypes cls = static_cast<UnitClassTypes>(info->getGreatPeopleUnitClass());
                int unit = player.getCivilizationInfo().getCivilizationUnits(cls);
                if (unit == NO_UNIT) continue;
                int points = citizens->GetSpecialistGreatPersonProgressTimes100(type);
                int rate = citizens->ChmSpectatorRate100(type);
                if (points <= 0 && rate <= 0) continue;
                int threshold = citizens->GetSpecialistUpgradeThreshold(cls);
                int gap = std::max(0, threshold * 100 - points);
                out.begin();
                out.number("type", unit);
                out.number("city", city->GetID());
                out.number("points", points / 100.0);
                out.number("rate", rate / 100.0);
                out.number("threshold", threshold);
                if (rate > 0) out.number("turns", (gap + rate - 1) / rate);
                out.end();
            }
        }
        out.end();
    }

    void forces(Report& out, CvPlayer& player)
    {
        out.list("units");
        int idx;
        for (CvUnit* unit = player.firstUnit(&idx); unit; unit = player.nextUnit(&idx))
        {
            if (unit->isDelayedDeath() || unit->IsDead() || !unit->plot()) continue;
            if (!unit->IsCombatUnit() && !unit->IsCanAttackRanged() && unit->GetNukeDamageLevel() < 0) continue;
            // Neutral target. Apply the SDK wound penalty without pulling RNG.
            int maxHp = unit->GetMaxHitPoints();
            int injury = unit->getDamage() * (GC.getWOUNDED_DAMAGE_MULTIPLIER() + player.GetWoundedUnitDamageMod()) / 100;
            double scale = std::max(0, maxHp - injury) / (100.0 * maxHp);
            out.begin();
            out.number("id", unit->GetID());
            out.number("type", unit->getUnitType());
            out.number("hp", unit->GetCurrHitPoints());
            out.number("maxHp", maxHp);
            out.number("strength", unit->GetMaxAttackStrength(NULL, NULL, NULL) * scale);
            out.number("ranged", unit->GetMaxRangedCombatStrength(NULL, NULL, true, true) * scale);
            out.number("value", valueOf(*unit));
            out.end();
        }
        out.end();
    }

    void playerDetails(Report& out, CvPlayer& player)
    {
        const char* nickname = player.getNickName();
        CvTeamTechs* techs = GET_TEAM(player.getTeam()).GetTeamTechs();
        CvPlayerTechs* research = player.GetPlayerTechs();
        TechTypes current = research->GetCurrentResearch();
        out.text("name", nickname && *nickname ? nickname : player.getName());
        if (!out.live() && (!nickname || !*nickname)) out.text("nameKey", player.getNameKey());
        out.number("civ", player.getCivilizationType());
        out.flag("alive", player.isAlive());
        if (!out.live())
        {
            out.number("goldenAges", player.GetNumGoldenAges());
            out.number("goldenTurns", player.getGoldenAgeTurns());
            out.number("goldenProgress", player.GetGoldenAgeProgressMeter());
            out.number("goldenThreshold", player.GetGoldenAgeProgressThreshold());
            out.list("allies");
            for (int i = MAX_MAJOR_CIVS; i < MAX_CIV_PLAYERS; ++i)
            {
                CvPlayer& minor = GET_PLAYER(static_cast<PlayerTypes>(i));
                if (minor.isAlive() && minor.GetMinorCivAI()->GetAlly() == player.GetID())
                    out.text(NULL, minor.getCivilizationShortDescription());
            }
            out.end();
        }
        out.list("techs");
        for (int i = 0; i < GC.getNumTechInfos(); ++i)
            if (techs->HasTech(static_cast<TechTypes>(i))) out.number(NULL, i);
        out.end();
        out.number("science", player.GetScienceTimes100() / 100.0);
        out.number("research", current);
        out.number("researchProgress", current == NO_TECH ? 0 : research->GetResearchProgress(current));
        out.number("researchCost", current == NO_TECH ? 0 : research->GetResearchCost(current));
        out.list("cities");
        int idx;
        for (CvCity* city = player.firstCity(&idx); city; city = player.nextCity(&idx))
            cityState(out, *city);
        out.end();
        CvGameReligions* religions = GC.getGame().GetGameReligions();
        ReligionTypes founded = player.GetReligions()->GetReligionCreatedByPlayer();
        const CvReligion* faith = founded > RELIGION_PANTHEON ? religions->GetReligion(founded, player.GetID()) : NULL;
        out.number("gold", player.GetTreasury()->GetGoldTimes100() / 100.0);
        out.number("gpt", player.calculateGoldRateTimes100() / 100.0);
        out.number("faith", player.GetFaith());
        out.number("fpt", player.GetTotalFaithPerTurn());
        out.number("pantheon", religions->GetBeliefInPantheon(player.GetID()));
        out.number("religion", founded);
        out.number("prophets", player.GetReligions()->GetNumProphetsSpawned());
        // GetName() returns a localization key for ordinary religions. Let
        // each viewer resolve that key in its own language unless renamed.
        out.text("religionName", faith ? faith->m_szCustomName : "");
        out.list("beliefs");
        if (faith)
            for (int i = 0; i < faith->m_Beliefs.GetNumBeliefs(); ++i)
                out.number(NULL, faith->m_Beliefs.GetBelief(i));
        out.end();
        forces(out, player);
        greatPeople(out, player);
    }
#endif

    void playerState(Report& out, CvPlayer& player)
    {
        out.begin();
        out.number("id", player.GetID());
#ifdef CHM_BNW_OBSERVER
        // The HUD gets live city, unit and research data through BNW Lua.
        // Do not call calculateGoldRateTimes100 or GetScienceTimes100 here:
        // both can write the treasury's cached expenses into the save.
        out.number("gold", player.GetTreasury()->GetGoldTimes100() / 100.0);
        out.number("prophets", player.GetReligions()->GetNumProphetsSpawned());
#else
        playerDetails(out, player);
#endif
        const Totals& t = totals[player.GetID()];
        out.number("ruins", t.ruins);
        out.number("militaryProduction", out.live() ? t.military : t.turnMilitary);
        out.number("otherProduction", out.live() ? t.other : t.turnOther);
        if (out.live())
        {
            // Original capitals stay fixed across captures, relocations and reloads.
            out.number("capitalX", player.GetOriginalCapitalX());
            out.number("goldSpent", t.gold);
            out.number("faithSpent", t.faith);
            out.number("upgradeGold", t.upgradeGold);
            out.number("upgrades", t.upgrades);
            opponents(out, player.GetID());
            out.list("purchases");
            for (size_t n = 0; n < t.purchases.size(); ++n)
            {
                out.begin();
                describe(out, t.purchases[n]);
                out.end();
            }
            out.end();
        }
        out.end();
    }

    bool observer()
    {
        const PlayerTypes local = GC.getGame().getActivePlayer();
        return local != NO_PLAYER && GET_PLAYER(local).isObserver();
    }

    bool ready()
    {
        return GC.getGame().isFinalInitialized() && GC.getMap().numPlots() > 0;
    }

    bool recording()
    {
#ifdef CHM_BNW_OBSERVER
        if (!observer()) return false;
#endif
        return Enabled() && startTurn >= 0 && ready();
    }

    void snapshot(bool initial, lua_State* L)
    {
        reading = true;
        Report out(L);
        out.begin();
        out.number("turn", GC.getGame().getGameTurn());
        out.number("startTurn", startTurn >= 0 ? startTurn : GC.getGame().getGameTurn());
        out.flag("initial", initial);
#ifdef CHM_BNW_OBSERVER
        out.flag("ledger", true);
#endif
        out.list("players");
        for (int i = 0; i < MAX_MAJOR_CIVS; ++i)
        {
            CvPlayer& player = GET_PLAYER(static_cast<PlayerTypes>(i));
            if (!player.isEverAlive() || player.getCivilizationType() == NO_CIVILIZATION ||
                player.getTeam() == NO_TEAM || player.isObserver()) continue;
            playerState(out, player);
        }
        out.end();
        out.end();
        reading = false;
#ifndef CHM_BNW_OBSERVER
        if (!L) out.write();
#endif
    }
}

#if defined(CHM_BNW_OBSERVER) || defined(CHM_PLAIN_MATCH)
CaptureScope::CaptureScope(const CvUnit* defender) : previous(capturedUnit) { capturedUnit = defender; }
CaptureScope::~CaptureScope() { capturedUnit = previous; }
#endif

bool Reading() { return reading; }

bool Enabled()
{
#ifdef CHM_MATCH_VIEW
    // Players run this same DLL. Only the match server names a folder.
    static const char* const folder = getenv("CHM_SPECTATOR_FEED");
    return folder && *folder;
#else
    return true;
#endif
}

void Reset()
{
    startTurn = -1;
    for (int i = 0; i < MAX_MAJOR_CIVS; ++i) totals[i] = Totals();
}

void Initial()
{
    if (!Enabled()) return;
#ifdef CHM_BNW_OBSERVER
    if (!observer())
    {
        if (startTurn >= 0) Reset();
        return;
    }
#endif
    if (startTurn < 0 && ready())
    {
        startTurn = GC.getGame().getGameTurn();
#ifndef CHM_BNW_OBSERVER
        snapshot(true, NULL);
#endif
    }
}

void EndTurn()
{
    Initial();
    if (startTurn < 0) return;
#ifndef CHM_BNW_OBSERVER
    snapshot(false, NULL);
#endif
    for (int i = 0; i < MAX_MAJOR_CIVS; ++i)
        totals[i].turnMilitary = totals[i].turnOther = 0;
}

#ifndef CHM_BNW_OBSERVER
// A separate, local map stream. The UI cannot select a file or submit game
// actions. A new game or reload starts with a complete replacement map.
int WorldFrame(lua_State* L)
{
    size_t length = 0;
    const char* data = luaL_checklstring(L, 1, &length);
    bool initial = lua_toboolean(L, 2) != 0;
    lua_pushboolean(L, ready() && publish(std::string(data, length) + '\n', true, initial));
    return 1;
}

int WorldStats(lua_State* L)
{
    const int id = luaL_checkint(L, 1);
    if (!major(id) || !ready()) return 0;
    CvPlayer& player = GET_PLAYER(static_cast<PlayerTypes>(id));
    if (player.isObserver() || !player.isEverAlive()) return 0;
    // The SDK's science deficit calculation also computes maintenance.
    // As for turn snapshots, direct those cache writes to a treasury copy.
    const bool previous = reading;
    reading = true;
    const int science = player.GetScienceTimes100();
    reading = previous;
    lua_pushnumber(L, science / 100.0);
    lua_pushinteger(L, player.GetOriginalCapitalX());
    lua_pushinteger(L, totals[id].ruins);
    return 3;
}
#endif

#ifdef CHM_MATCH_VIEW
static void append(std::string& out, int value)
{
    char text[16];
    sprintf_s(text, "%d", value);
    out += text;
}

// What each player's team can see, for the website's team views. Only tiles
// that changed since the last call, as [tile, state, owner, improvement, route].
// State 0 is unexplored, 1 remembered and 2 in sight. Add 4 when the tile has a
// resource this team can't recognize yet. Remembered tiles carry the last three.
int Sight(lua_State* L)
{
    static std::vector<int> known[MAX_MAJOR_CIVS];
    if (!ready()) return 0;
    const bool initial = lua_toboolean(L, 1) != 0;
    CvMap& map = GC.getMap();
    const int plots = map.numPlots();
    // Report's stream takes most of a frame for a whole map.
    std::string out = "{\"players\":[";
    for (int i = 0; i < MAX_MAJOR_CIVS; ++i)
    {
        CvPlayer& player = GET_PLAYER(static_cast<PlayerTypes>(i));
        if (!player.isEverAlive() || player.getTeam() == NO_TEAM || player.isObserver()) continue;
        const TeamTypes team = player.getTeam();
        std::vector<int>& old = known[i];
        if (initial || old.size() != static_cast<size_t>(plots) * 4) old.assign(plots * 4, 0);
        if (*out.rbegin() == '}') out += ',';
        out += "{\"id\":";
        append(out, i);
        out += ",\"tiles\":[";
        for (int n = 0; n < plots; ++n)
        {
            const CvPlot& plot = *map.plotByIndexUnchecked(n);
            int now[4] = {0, -1, -1, -1};
            if (plot.isVisible(team)) now[0] = 2;
            else if (plot.isRevealed(team))
            {
                now[0] = 1;
                now[1] = plot.getRevealedOwner(team);
                now[2] = plot.getRevealedImprovementType(team);
                now[3] = plot.getRevealedRouteType(team);
            }
            if (now[0] && plot.getResourceType() != NO_RESOURCE && plot.getResourceType(team) == NO_RESOURCE) now[0] += 4;
            if (std::equal(now, now + 4, old.begin() + n * 4)) continue;
            std::copy(now, now + 4, old.begin() + n * 4);
            if (*out.rbegin() == ']') out += ',';
            out += '[';
            append(out, n);
            for (int k = 0; k < ((now[0] & 3) == 1 ? 4 : 1); ++k)
            {
                out += ',';
                append(out, now[k]);
            }
            out += ']';
        }
        // Submarines and other units can stay hidden on a tile in sight.
        out += "],\"unseen\":[";
        for (int other = 0; other < MAX_PLAYERS; ++other)
        {
            CvPlayer& owner = GET_PLAYER(static_cast<PlayerTypes>(other));
            if (!owner.isAlive() || owner.getTeam() == team) continue;
            int idx;
            for (CvUnit* unit = owner.firstUnit(&idx); unit; unit = owner.nextUnit(&idx))
            {
                if (!unit->plot() || !unit->plot()->isVisible(team) || !unit->isInvisible(team, false)) continue;
                if (*out.rbegin() == ']') out += ',';
                out += '[';
                append(out, other);
                out += ',';
                append(out, unit->GetID());
                out += ']';
            }
        }
        out += "]}";
    }
    out += "]}";
    lua_pushlstring(L, out.data(), out.size());
    return 1;
}
#endif

int ObserverSnapshot(lua_State* L)
{
    if (!ready() || !observer())
    {
        lua_pushnil(L);
        return 1;
    }
    snapshot(false, L);
    return 1;
}

// Include applied CHM credits before a completed order can pop.
// Excess hammers are counted when spent on their next order. Idle production
// stays banked. Process output has no cost cap and is counted only once.
void Production(const CvCity& city, int applied100, int before100)
{
    const PlayerTypes owner = city.getOwner();
    if (!major(owner) || applied100 <= 0) return;
#ifdef CHM_BNW_OBSERVER
    if (!recording()) return;
#endif
    if (!city.isProductionProcess())
        applied100 = std::min(applied100, std::max(0, city.getProductionNeeded() * 100 - before100));
    const CvUnitEntry* unit = city.isProductionUnit() ? GC.getUnitInfo(city.getProductionUnit()) : NULL;
    const bool military = unit && (unit->GetCombat() > 0 || unit->GetRangedCombat() > 0 || unit->GetNukeDamageLevel() >= 0);
    Totals& t = totals[owner];
    const double amount = applied100 / 100.0;
    if (military) { t.turnMilitary += amount; t.military += amount; }
    else { t.turnOther += amount; t.other += amount; }
}

void Ruin(int owner)
{
    if (major(owner) && recording()) ++totals[owner].ruins;
}

void Spend(int owner, int amount, const char* kind, int item, int city, const char* label, bool faith)
{
    if (!major(owner) || amount <= 0 || !recording()) return;
    Totals& t = totals[owner];
    Expense expense = { GC.getGame().getGameTurn(), amount, item, city, faith, kind, label };
    t.purchases.push_back(expense);
    if (faith) t.faith += amount;
    else
    {
        t.gold += amount;
        if (expense.kind == "upgrade")
        {
            ++t.upgrades;
            t.upgradeGold += amount;
        }
    }
#ifndef CHM_BNW_OBSERVER
    Report out;
    out.begin();
    out.number("player", owner);
    describe(out, expense);
    out.end();
    out.write();
#endif
}

#ifdef CHM_MATCH_VIEW
// A resumed match loads a save and counts from zero again. Write down what the
// turn had already produced by then. Events before this line stay valid.
void Saved()
{
    if (!recording()) return;
    Report out;
    out.begin();
    out.text("event", "saved");
    out.number("turn", GC.getGame().getGameTurn());
    out.list("seats");
    for (int i = 0; i < MAX_MAJOR_CIVS; ++i)
    {
        CvPlayer& player = GET_PLAYER(static_cast<PlayerTypes>(i));
        if (!player.isEverAlive() || player.isObserver()) continue;
        out.begin();
        out.number("id", i);
        out.number("militaryProduction", totals[i].turnMilitary);
        out.number("otherProduction", totals[i].turnOther);
        out.number("ruins", totals[i].ruins);
        out.end();
    }
    out.end();
    out.end();
    out.write();
}
#endif

void Purchase(int owner, int amount, int city, int unit, int building, int project, bool faith)
{
    Spend(owner, amount, unit != NO_UNIT ? "unit" : (building != NO_BUILDING ? "building" : "project"),
          unit != NO_UNIT ? unit : (building != NO_BUILDING ? building : project), city, "", faith);
}

static void recordHit(int source, const CvUnit& target, int amount, bool killed)
{
    const PlayerTypes victim = target.getOwner();
    if (!major(source) || !major(victim) || source == victim || !recording()) return;
    if (!GET_TEAM(target.getTeam()).isAtWar(GET_PLAYER(static_cast<PlayerTypes>(source)).getTeam())) return;
    const int cost = killed ? valueOf(target) : 0;
    Hits& t = totals[source].against[victim];
    t.damage += amount;
    if (killed)
    {
        t.destroyed += cost;
        ++t.kills;
    }
#ifndef CHM_BNW_OBSERVER
    Report out;
    out.begin();
    out.number("turn", GC.getGame().getGameTurn());
    out.number("player", source);
    out.text("event", "damage");
    out.number("target", victim);
    out.number("unit", target.getUnitType());
    out.number("damage", amount);
    out.flag("kill", killed);
    out.number("fullValue", cost);
    out.end();
    out.write();
#endif
}

void Damage(int source, const CvUnit& target, int amount)
{
    if (amount <= 0) return;
#ifdef CHM_BNW_OBSERVER
    // A script can still veto the kill. Credit the loss only after CanSaveUnit.
    recordHit(source, target, amount, false);
#else
    recordHit(source, target, amount, target.IsDead() && !captured(target));
#endif
}

void DirectLoss(int source, const CvUnit& target)
{
    // Some units are removed directly, e.g. a garrison when the city falls,
    // aircraft on a carrier, or missiles in a captured city. No HP was dealt.
#ifndef CHM_BNW_OBSERVER
    if (target.IsDead()) return; // The developer feed includes kills in Damage.
#endif
    if (!major(source) || target.isDelayedDeath() || captured(target)) return;
    if (!target.IsCombatUnit() && !target.IsCanAttackRanged() && target.GetNukeDamageLevel() < 0) return;
    recordHit(source, target, 0, true);
}

void DeficitLoss(const CvUnit& unit)
{
    const PlayerTypes owner = unit.getOwner();
    if (!major(owner) || !recording()) return;
    if (!unit.isDelayedDeath() || unit.IsDead() || captured(unit)) return;
    const int cost = valueOf(unit);
    Totals& t = totals[owner];
    ++t.deficitLost;
    t.deficitLosses += cost;
#ifndef CHM_BNW_OBSERVER
    Report out;
    out.begin();
    out.text("event", "deficit");
    out.number("turn", GC.getGame().getGameTurn());
    out.number("player", owner);
    out.number("unit", unit.getUnitType());
    out.number("fullValue", cost);
    out.end();
    out.write();
#endif
}
}
#endif
