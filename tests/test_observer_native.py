"""Exercise the native spectator ledger, Lua access gate and actual JSONL writer on Win32.

Run with --sdk <CvGameCoreSource> --game <Civ V install>. No game process required.
"""

import argparse
import json
import os
from pathlib import Path
import runpy
import shutil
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
enum { MAX_MAJOR_CIVS=4, NO_PLAYER=-1, NO_CIVILIZATION=-1, NO_TEAM=-1, NO_UNIT=-1, NO_BUILDING=-1 };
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
    int GetOriginalCapitalX() const { return id==0 ? 34 : -1; }
    CvPlayer* GetTreasury() { return this; }
    CvPlayer* GetReligions() { return this; }
    int GetScienceTimes100() const {
        if (!ChmSpectator::Reading()) abort();
        return 1412;
    }
    int GetGoldTimes100() const { return 1250+id; }
    int GetNumProphetsSpawned() const { return id+1; }
    int getTeam() const { return id; }
    int GetID() const { return id; }
    int getProductionNeeded(int) const { return id==1 ? 120 : 80; }
} players[MAX_MAJOR_CIVS]={{0},{1},{2},{3}};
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
    bool delayed=false, captured=false;
    int type=0;
    bool saved=false;
    void scrap() { if (!saved) delayed=true; }
    bool isDelayedDeath() const { return delayed; }
    bool IsCombatUnit() const { return types[type].melee > 0; }
    bool IsCanAttackRanged() const { return types[type].ranged > 0; }
    int GetNukeDamageLevel() const { return types[type].nuke; }
    int getOwner() const { return owner; }
    int getTeam() const { return owner; }
    int getUnitType() const { return type; }
    const CvUnitEntry& getUnitInfo() const { return types[type]; }
    int GetMaxHitPoints() const { return 100; }
    bool IsDead() const { return dead; }
    int getCapturingPlayer() const { return captured ? 1-owner : NO_PLAYER; }
};
namespace ChmUnits {
    bool IsBeingCaptured(const CvUnit& unit) { return unit.captured; }
}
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
    scrapLand({0,false}); // preload
    Initial();
    Initial();
    check(L, "assert(observe()==nil)");
#ifdef CHM_BNW_OBSERVER
    // Outside an observer seat, recording is disabled as well as reads.
    Spend(0, 500, "playing");
    Production({0,0}, 100, 0);
    scrapLand({0,false});
    GC.active=2;
    Initial();
    check(L, R"(
        local s=observe()
        local p=s.players[1]
        assert(s.ledger and p.gold==12.5 and p.prophets==1 and s.players[2].prophets==2)
        assert(p.cities==nil and p.science==nil and p.gpt==nil)
        assert(p.losses==0 and p.goldSpent==0 and p.militaryProduction==0)
    )");
#endif

    Ruin(0);
    Ruin(MAX_MAJOR_CIVS);
    scrapLand({0,false,true}); // already dying
    scrapNaval({0,false,false,false,0,true}); // saved or declined
    scrapLand({MAX_MAJOR_CIVS,false}); // minor
    scrapLand({0,false});
    GC.active=2;
    check(L, R"(
        local p=observe().players[1]
        assert(p.ruins==1 and observe().players[2].ruins==0)
        assert(p.lost==1 and p.losses==80 and p.deficitLost==1 and p.deficitLosses==80)
        assert(p.kills==0 and p.received==0 and p.damage==0 and #p.opponents==0)
    )");
#ifdef CHM_DEV_PANEL
    GC.active=0; // Playing seats still record in the development build.
    lua_register(L, "publishMap", WorldFrame);
    lua_register(L, "stats", WorldStats);
    check(L, R"(
        local science,x,ruins=stats(0)
        assert(ruins==1)
        assert(science==14.12 and x==34 and stats(2)==nil and stats(4)==nil)
        assert(publishMap('{"old":1}',true))
        assert(publishMap('{"turn":41,"name":"首都"}',true))
        assert(publishMap('{"turn":42}',false))
    )");
    if (Reading()) abort();
#endif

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
    Spend(0, 0, "upgrade", 1); // no cost, no transaction
    Spend(0, 40, "upgrade", 1);
    Spend(0, 75, "upgrade", 2);
    Damage(0, {1,false}, 12); // peace
    DirectLoss(0, {1,false}); // transfer during peace
    teams[0].war=teams[1].war=teams[3].war=true;
    Damage(0, {0,false}, 12); // self
    Damage(0, {MAX_MAJOR_CIVS,false}, 12); // minor
    Damage(0, {1,false}, -12);
    Damage(0, {1,false}, 35);
    Damage(0, {1,true}, 15);
#ifdef CHM_BNW_OBSERVER
    // A kill can still be declined by CanSaveUnit. Only the accepted
    // removal should add production value to the recorded HP damage.
    check(L, "local p=observe().players[1]; assert(p.damage==50 and p.destroyed==0 and p.kills==0)");
#endif
    DirectLoss(0, {1,true}); // ordinary kill after the HP hook
    DirectLoss(0, {1,false,true}); // already scheduled for removal
    DirectLoss(0, {1,false,false,true}); // captured
    DirectLoss(0, {1,false,false,false,3}); // civilian
    DirectLoss(-1, {1,false}); // disband or upgrade
    DirectLoss(1, {1,false}); // own unit
    DirectLoss(0, {MAX_MAJOR_CIVS,false}); // minor
#ifdef CHM_BNW_OBSERVER
    {
        CvUnit ship={0,true};
        CaptureScope capture(&ship); // captor assigned after damage in BNW
        Damage(1, ship, 25);
        DirectLoss(1, ship);
    }
#else
    Damage(1, {0,true,false,true}, 25); // captured ship, HP only
#endif
    Damage(1, {0,true}, 35); // lethal retaliation
    DirectLoss(1, {0,true});
    DirectLoss(0, {3,false,false,false,1}); // aircraft in captured city
    DirectLoss(0, {3,false,false,false,2}); // missile aboard a carrier
    EndTurn();
    ++GC.turn;
    scrapNaval({0,false,false,false,1});
    Production({1,1}, 375, 0);
    Production({0,-1}, 200, 0);
    EndTurn();

    GC.active=2;
    check(L, R"(
        local s=observe()
        assert(s.startTurn==41 and s.turn==42 and #s.players==3)
        local p=s.players[1]
        assert(p.id==0 and p.militaryProduction==14 and p.otherProduction==25.25)
        assert(s.players[2].militaryProduction==3.75 and s.players[2].damage==60)
        assert(p.capitalX==34 and s.players[2].capitalX==-1)
        assert(p.goldSpent==250 and p.faithSpent==200 and #p.purchases==5)
        assert(p.upgradeGold==115 and p.upgrades==2)
        assert(p.purchases[4].kind=='upgrade' and p.purchases[4].amount==40)
        assert(p.purchases[5].kind=='upgrade' and p.purchases[5].amount==75)
        assert(p.purchases[2].event=='faith' and p.purchases[2].item==42)
        assert(p.damage==50 and p.equivalent==nil and p.destroyed==280 and p.kills==3)
        assert(p.received==60 and p.losses==240 and p.lost==3)
        assert(p.deficitLost==2 and p.deficitLosses==160)
        assert(#p.opponents==2)
        local one,three=p.opponents[1],p.opponents[2]
        assert(one.id==1 and one.damage==50 and one.received==60 and one.equivalent==nil)
        assert(one.kills==1 and one.destroyed==120 and one.lost==1 and one.losses==80)
        assert(three.id==3 and three.damage==0 and three.received==0 and three.equivalent==nil)
        assert(three.kills==2 and three.destroyed==160 and three.lost==0 and three.losses==0)
        local q,r=s.players[2],s.players[3]
        assert(q.id==1 and q.received==50 and q.equivalent==nil and q.lost==1)
        assert(q.deficitLost==0 and q.deficitLosses==0)
        assert(q.destroyed==80 and q.losses==120 and q.kills==1)
        assert(#q.opponents==1 and q.opponents[1].id==0)
        assert(q.upgradeGold==0 and q.upgrades==0)
        assert(r.id==3 and r.lost==2 and r.losses==160 and #r.opponents==1)
        assert(r.opponents[1].lost==2 and r.opponents[1].received==0)
        assert(p.destroyed==q.losses+r.losses and p.losses==q.destroyed+r.destroyed+p.deficitLosses)
    )");
    Reset();
    check(L, R"(
        local p=observe().players[1]
        assert(p.damage==0 and p.kills==0 and p.equivalent==nil and p.destroyed==0 and #p.purchases==0)
        assert(p.deficitLost==0 and p.deficitLosses==0)
        assert(p.received==0 and p.lost==0 and p.losses==0 and #p.opponents==0)
        assert(p.upgradeGold==0 and p.upgrades==0)
        assert(p.militaryProduction==0 and p.otherProduction==0 and p.goldSpent==0 and p.faithSpent==0)
    )");
    GC.active=0;
    check(L, "assert(observe()==nil)");
    GC.active=NO_PLAYER;
    check(L, "assert(observe()==nil)");
    lua_close(L);
}
'''


def deficit_hooks(sdk, work, stock=False):
    # Compile the two patched scrap sites from the real SDK. A generic hook on
    # CvUnit::scrap would also catch manual and voluntary AI disbands.
    name = "CvGameCoreDLL_Expansion2"
    project = work / "sdk" / name
    (project / "Lua").mkdir(parents=True)
    shutil.copyfile(sdk / name / (name + ".vs2013.vcxproj"), project / (name + ".vs2013.vcxproj"))
    apply = "apply_stock" if stock else "apply"
    flag = "CHM_BNW_OBSERVER" if stock else "CHM_DEV_PANEL"
    runpy.run_path(str(ROOT / "native/integration/apply_sdk.py"))[apply](sdk, project.parent)
    player = (project / "CvPlayer.cpp").read_text(encoding="latin-1")
    start = player.index("void CvPlayer::DoDeficit()")
    body = player[start:player.index("\n}", start)]
    assert player.count("ChmSpectator::DeficitLoss(") == body.count("ChmSpectator::DeficitLoss(") == 2
    for path in ("CvUnit.cpp", "CvMilitaryAI.cpp"):
        assert "ChmSpectator::DeficitLoss(" not in (project / path).read_text(encoding="latin-1")
    code = ""
    for kind in ("Land", "Naval"):
        unit = "p" + kind + "Unit"
        anchor = body.index(unit + "->scrap();")
        hook = body[body.rindex("#ifdef " + flag, 0, anchor):body.index("#endif", anchor)+6]
        code += f"void scrap{kind}(CvUnit u) {{ CvUnit* {unit}=&u;\n{hook}\n}}\n"
    return code


def native_source(sdk, work, stock=False):
    source = stock_source()
    # The development feed also enumerates cities, techs and live units.
    # Supply empty details here while retaining the complete shared ledger.
    if not stock:
        source = (source[:source.index("    void cityState(")] +
                  "    void playerDetails(Report&, CvPlayer&) {}\n" +
                  source[source.index("#endif\n\n    void playerState("):])
    return WORLD + source + deficit_hooks(sdk, work, stock) + SCENARIO


def check_log(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    initial, land, unit, building, plot, up1, up2, hit, kill, capture, retaliation, plane, missile, first, naval, second = rows
    live = Feed(path).poll()
    assert live["skipped"] == 0
    assert live["frames"] == [first, second]
    assert live["events"] == [land, unit, building, plot, up1, up2, hit, kill, capture, retaliation, plane, missile, naval]
    assert land == dict(event="deficit", turn=41, player=0, unit=0, fullValue=80)
    assert naval == dict(event="deficit", turn=42, player=0, unit=1, fullValue=80)
    assert [(f["turn"], f["initial"]) for f in (initial, first, second)] == [(41, True), (41, False), (42, False)]
    assert all([p["id"] for p in f["players"]] == [0, 1, 3] for f in (initial, first, second))
    assert all(e["turn"] == 41 and e["player"] == 0 for e in (unit, building, plot, hit, kill))
    assert [(e["event"], e["kind"], e["item"], e["amount"], e["city"]) for e in (unit, building, plot)] == [
        ("gold", "unit", 3, 100, 8192), ("faith", "building", 42, 200, 8192), ("gold", "plot", 22, 35, 8192)]
    assert plot["label"] == 'Tikal 100% "east"\\\n'
    assert all("value" not in e for e in (hit, kill, capture, retaliation, plane, missile))
    assert [(e["event"], e["target"], e["damage"], e["kill"], e["fullValue"])
            for e in (hit, kill)] == [("damage", 1, 35, False, 0), ("damage", 1, 15, True, 120)]
    assert [(e["kind"], e["item"], e["amount"]) for e in (up1, up2)] == [
        ("upgrade", 1, 40), ("upgrade", 2, 75)]
    assert [(e["player"], e["target"], e["damage"], e["kill"], e["fullValue"])
            for e in (capture, retaliation, plane, missile)] == [
        (1, 0, 25, False, 0), (1, 0, 35, True, 80),
        (0, 3, 0, True, 80), (0, 3, 0, True, 80)]
    assert [plane["unit"], missile["unit"]] == [1, 2]
    assert all("capitalX" not in p for p in first["players"])
    # JSON reports each turn independently. Lua above sees cumulative totals.
    assert [(p["militaryProduction"], p["otherProduction"]) for f in (initial, first, second)
            for p in f["players"]] == [(0, 0), (0, 0), (0, 0), (14, 23.25), (0, 0), (0, 0), (0, 2), (3.75, 0), (0, 0)]


def stock_source():
    source = (NATIVE / "ChmSpectator.cpp").read_text(encoding="utf-8")
    return source[source.index("namespace ChmSpectator {"):source.rindex("#endif")]


def compile_fixture(work, vs, lua, game, source, macro=None):
    (work / "fixture.cpp").write_text(source, encoding="utf-8")
    cmd = ["cl", "/nologo", "/EHsc", "/std:c++17", "/utf-8", *(["/D" + macro] if macro else []), "/I" + str(NATIVE),
           "/I" + str(lua / "include"), "fixture.cpp", "/link", str(lua / "lib/lua51_Win32.lib")]
    bat = work / "compile.cmd"
    bat.write_text('@echo off\ncall "' + str(vs / "VC/Auxiliary/Build/vcvars32.bat") +
                   '" >nul\nif errorlevel 1 exit /b 1\n' + subprocess.list2cmdline(cmd))
    subprocess.run(["cmd", "/d", "/c", str(bat)], cwd=work, check=True)
    env = dict(os.environ, PATH=str(game) + os.pathsep + os.environ["PATH"])
    subprocess.run([work / "fixture.exe"], cwd=work, env=env, check=True)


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
        compile_fixture(work, vs, lua, game, native_source(args.sdk.resolve(), work), "CHM_DEV_PANEL")
        check_log(work / "Logs/CHMSpectator.jsonl")
        records = (work / "Logs/CHMWorld.jsonl").read_text(encoding="utf-8").splitlines()
        assert [json.loads(row) for row in records] == [{"turn":41, "name":"首都"}, {"turn":42}]
    with tempfile.TemporaryDirectory(prefix="bnw-spectator-native-") as folder:
        work = Path(folder)
        compile_fixture(work, vs, lua, game, native_source(args.sdk.resolve(), work, stock=True), "CHM_BNW_OBSERVER")
        assert not (work / "Logs/CHMSpectator.jsonl").exists()
    print("BNW and CHM native spectator checks passed for production, upgrades, combat, disbands, JSONL and access.")


if __name__ == "__main__":
    main()
