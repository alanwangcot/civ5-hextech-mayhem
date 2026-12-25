"""Exercise the native spectator ledger, Lua access gate and actual JSONL writer on Win32.

Run with --sdk <CvGameCoreSource> --game <Civ V install>. No game process required.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "native" / "spectator"
sys.path.insert(0, str(ROOT / "tools" / "spectator"))
from feed import Feed

# Use tiny game inputs. All bookkeeping, player filtering, serialization, Win32
# file handling and Lua table construction run in the production implementation.
WORLD = r'''
#define NOMINMAX
#include <windows.h>
#include <lua.hpp>
#include <algorithm>
#include <iomanip>
#include <iostream>
#include <locale>
#include <sstream>
#include <vector>
#include "ChmSpectator.h"

using PlayerTypes = int;
enum { MAX_MAJOR_CIVS=3, NO_PLAYER=-1, NO_CIVILIZATION=-1, NO_TEAM=-1, NO_UNIT=-1, NO_BUILDING=-1 };
struct Engine { const char* GetCacheFolderPath() { return ".\\cache"; } } engine, *gDLL=&engine;
namespace CvStringUtils {
    std::wstring FromUTF8ToUTF16(const char* path) { return std::wstring(path, path + strlen(path)); }
}
struct CvUnitEntry {
    int melee, ranged, nuke;
    int GetCombat() const { return melee; }
    int GetRangedCombat() const { return ranged; }
    int GetNukeDamageLevel() const { return nuke; }
    int GetProductionCost() const { return 100; }
} types[] = {{12,0,-1}, {0,10,-1}, {0,0,0}, {0,0,-1}};

struct Game {
    int turn=41, active=0;
    Game& getGame() { return *this; }
    Game& getMap() { return *this; }
    int getGameTurn() const { return turn; }
    int getActivePlayer() const { return active; }
    bool isFinalInitialized() const { return true; }
    int numPlots() const { return 100; }
    const CvUnitEntry* getUnitInfo(int type) const { return &types[type]; }
} GC;

struct CvPlayer {
    int id;
    bool isObserver() const { return id==2; }
    bool isEverAlive() const { return true; }
    int getCivilizationType() const { return id; }
    int getTeam() const { return id; }
    int GetID() const { return id; }
    int getProductionNeeded(int) const { return id==1 ? 120 : 80; }
} players[MAX_MAJOR_CIVS]={{0},{1},{2}};
struct Team {
    bool war=false;
    bool isAtWar(int) const { return war; }
} teams[MAX_MAJOR_CIVS];
#define GET_PLAYER(id) players[(id)]
#define GET_TEAM(id) teams[(id)]

class CvCity {
public:
    int owner, unit;
    bool process=false;
    int getOwner() const { return owner; }
    bool isProductionProcess() const { return process; }
    bool isProductionUnit() const { return unit>=0; }
    int getProductionUnit() const { return unit; }
    int getProductionNeeded() const { return 20; }
};
class CvUnit {
public:
    int owner;
    bool dead;
    int getOwner() const { return owner; }
    int getTeam() const { return owner; }
    int getUnitType() const { return 0; }
    const CvUnitEntry& getUnitInfo() const { return types[0]; }
    int GetMaxHitPoints() const { return 100; }
    bool IsDead() const { return dead; }
};
'''

SCENARIO = r'''
void check(lua_State* L, const char* code) {
    if (luaL_dostring(L, code)) {
        std::cerr << lua_tostring(L, -1) << std::endl;
        exit(1);
    }
}

int main() {
    using namespace ChmSpectator;
    lua_State* L=luaL_newstate();
    luaL_openlibs(L);
    lua_register(L, "observe", ObserverSnapshot);
    Reset();
    Spend(0, 50, "preload");
    Initial();
    Initial();
    check(L, "assert(observe()==nil)"); // A playing seat still writes the external log.

    Production({0,0}, 6250, 1875); // 1.25 remaining on a melee unit. Overflow stays banked.
    Production({0,1}, 450, 0);     // ranged
    Production({0,2}, 825, 0);     // nuclear
    Production({0,3}, 650, 0);     // civilian
    Production({0,-1}, 1150, 0);   // building
    Production({0,-1,true}, 525, 2000); // process, no cost cap
    Production({0,0}, -100, 0);
    Production({0,0}, 100, 2000);
    Purchase(0, 100, 8192, 3, -1, -1, false);
    Purchase(0, 200, 8192, -1, 42, -1, true);
    Spend(0, 35, "plot", 22, 8192, "Tikal 100% \"east\"\\\n");
    Spend(0, 0, "free");
    Damage(0, {1,false}, 12); // peace
    teams[0].war=teams[1].war=true;
    Damage(0, {0,false}, 12); // self
    Damage(0, {MAX_MAJOR_CIVS,false}, 12); // minor
    Damage(0, {1,false}, -12);
    Damage(0, {1,false}, 35);
    Damage(0, {1,true}, 15);
    EndTurn();
    ++GC.turn;
    Production({1,1}, 375, 0);
    Production({0,-1}, 200, 0);
    EndTurn();

    GC.active=2;
    check(L, R"(
        local s=observe()
        assert(s.startTurn==41 and s.turn==42 and #s.players==2)
        local p=s.players[1]
        assert(p.id==0 and p.militaryProduction==14 and p.otherProduction==25.25)
        assert(s.players[2].militaryProduction==3.75 and s.players[2].damage==0)
        assert(p.goldSpent==135 and p.faithSpent==200 and #p.purchases==3)
        assert(p.purchases[2].event=='faith' and p.purchases[2].item==42)
        assert(p.damage==50 and p.equivalent==60 and p.destroyed==120 and p.kills==1)
    )");
    Reset();
    check(L, R"(
        local p=observe().players[1]
        assert(p.damage==0 and p.kills==0 and p.equivalent==0 and p.destroyed==0 and #p.purchases==0)
        assert(p.militaryProduction==0 and p.otherProduction==0 and p.goldSpent==0 and p.faithSpent==0)
    )");
    GC.active=0;
    check(L, "assert(observe()==nil)");
    GC.active=NO_PLAYER;
    check(L, "assert(observe()==nil)");
    lua_close(L);
}
'''


def native_source():
    source = (NATIVE / "ChmSpectator.cpp").read_text(encoding="utf-8")
    # Omit unrelated city/tech/religion/unit enumeration. Keep playerState's
    # real ledger fields and the complete snapshot loop and public functions.
    return (WORLD + source[source.index("namespace ChmSpectator {"):source.index("    void cityState(")]
            + 'void playerState(Report& out, CvPlayer& player) { out.begin(); out.number("id", player.GetID());\n'
            + source[source.index("        const Totals& t = totals[player.GetID()];"):source.rindex("#endif")]
            + SCENARIO)


def check_log(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    initial, unit, building, plot, hit, kill, first, second = rows
    live = Feed(path).poll()
    assert live["skipped"] == 0
    assert live["frames"] == [first, second]
    assert live["events"] == [unit, building, plot, hit, kill]
    assert [(f["turn"], f["initial"]) for f in (initial, first, second)] == [(41, True), (41, False), (42, False)]
    assert all([p["id"] for p in f["players"]] == [0, 1] for f in (initial, first, second))
    assert all(e["turn"] == 41 and e["player"] == 0 for e in (unit, building, plot, hit, kill))
    assert [(e["event"], e["kind"], e["item"], e["amount"], e["city"]) for e in (unit, building, plot)] == [
        ("gold", "unit", 3, 100, 8192), ("faith", "building", 42, 200, 8192), ("gold", "plot", 22, 35, 8192)]
    assert plot["label"] == 'Tikal 100% "east"\\\n'
    assert [(e["event"], e["target"], e["damage"], e["kill"], e["value"], e["fullValue"])
            for e in (hit, kill)] == [("damage", 1, 35, False, 42, 120), ("damage", 1, 15, True, 18, 120)]
    # JSON reports each turn independently. Lua above sees cumulative totals.
    assert [(p["militaryProduction"], p["otherProduction"]) for f in (initial, first, second)
            for p in f["players"]] == [(0, 0), (0, 0), (14, 23.25), (0, 0), (0, 2), (3.75, 0)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", required=True, type=Path)
    parser.add_argument("--game", required=True, type=Path)
    args = parser.parse_args()
    lua = args.sdk.resolve() / "ThirdPartyLibs/Lua51"
    game = args.game.resolve()
    if not (game / "lua51_Win32.dll").is_file():
        parser.error(f"Missing Firaxis Lua DLL in {game}")
    vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    vs = Path(subprocess.check_output([vswhere, "-latest", "-products", "*", "-requires",
        "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"], text=True).strip())
    with tempfile.TemporaryDirectory(prefix="chm-spectator-native-") as folder:
        work = Path(folder)
        (work / "fixture.cpp").write_text(native_source(), encoding="utf-8")
        cmd = ["cl", "/nologo", "/EHsc", "/std:c++17", "/utf-8", "/DCHM_DEV_PANEL", "/I" + str(NATIVE),
               "/I" + str(lua / "include"), "fixture.cpp", "/link", str(lua / "lib/lua51_Win32.lib")]
        bat = work / "compile.cmd"
        bat.write_text('@echo off\ncall "' + str(vs / "VC/Auxiliary/Build/vcvars32.bat") +
                       '" >nul\nif errorlevel 1 exit /b 1\n' + subprocess.list2cmdline(cmd))
        subprocess.run(["cmd", "/d", "/c", str(bat)], cwd=work, check=True)
        env = dict(os.environ, PATH=str(game) + os.pathsep + os.environ["PATH"])
        subprocess.run([work / "fixture.exe"], cwd=work, env=env, check=True)
        check_log(work / "Logs/CHMSpectator.jsonl")
    print("Native spectator production, spending, damage, JSONL and observer access checks passed.")


if __name__ == "__main__":
    main()
