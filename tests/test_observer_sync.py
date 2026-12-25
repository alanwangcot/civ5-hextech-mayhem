"""Compare stock BNW and observer SDK code paths using the same deterministic inputs.

Run on Windows with --sdk <CvGameCoreSource> --game <Civ V installation>.
No Civ V process is started. This exercises real patched SDK call sites and
the native ledger with fixture objects. It cannot test Steam lobby admission.
"""

import argparse
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "CvGameCoreDLL_Expansion2"
HOOK = re.compile(r"#ifdef CHM_BNW_OBSERVER\n(.*?)#endif", re.S)


def stage(sdk, work):
    stock, patched = sdk / PROJECT, work / PROJECT
    shutil.copytree(stock, patched)
    runpy.run_path(str(ROOT / "native/integration/apply_sdk.py"))["apply_stock"](sdk, work)
    # Removing instrumentation must recover the original code, including the
    # save reader/writer, synchronized classes and all network handlers.
    for source in stock.rglob("*"):
        if source.suffix not in {".cpp", ".h", ".inl", ".def", ".vcxproj"}:
            continue
        rel = source.relative_to(stock)
        before = source.read_text(encoding="latin-1")
        after = (patched / rel).read_text(encoding="latin-1")
        if source.name == "CvDllVersion.h":
            # A mod DLL must have a unique GUID. Keep all version fields intact.
            guid = r"(?m)^\{ 0x[0-9a-fx{}, ]+\};$"
            assert before != after and re.sub(guid, "", before) == re.sub(guid, "", after)
            continue
        if source.name == PROJECT + ".vs2013.vcxproj":
            extra = r'    <ClCompile Include="spectator\ChmSpectator.cpp" />' + "\n"
            assert after.count(extra) == 1 and after.replace(extra, "") == before
            continue
        if before == after:
            continue
        assert source.suffix == ".cpp", f"Unexpected class/interface change in {rel}"
        original = HOOK.sub(lambda m: m[1].partition("#else\n")[2], after)
        assert before.split() == original.split(), f"Non-observer edit in {rel}"
        if source.name == "CvDiplomacyAI.cpp":
            # Match the retail no-roll default if IsMakeRequest leaves its
            # output parameter untouched. Never change either rolled result.
            decision = between(after, "void CvDiplomacyAI::DoRequest(", "bool bMakeRequest =")
            assert len(HOOK.findall(after)) == 1 and HOOK.search(decision)
            assert HOOK.search(decision)[1].split() == "bool bRandPassed = false; #else bool bRandPassed;".split()
        # Insertion sites must not change simulation flow, random numbers, or
        # serialization. Production and tile improvements cache an input in
        # a temporary, preserving the exact number of game-state writes.
        for body in HOOK.findall(after):
            instrumented, _, baseline = body.partition("#else\n")
            forbidden = r"\b(return|break|continue|getJonRandNum|[Rr]ead|[Ww]rite|send\w+)\s*\b"
            assert not re.search(forbidden, instrumented), (rel, instrumented)
            actions = r"\b(?:[cC]hange\w*|[sS]et\w+|scrap|kill|getCurrentProductionDifferenceTimes100|getBuildCost)\("
            assert sorted(re.findall(actions, instrumented)) == sorted(re.findall(actions, baseline)), (rel, body)
    return stock, patched


def between(text, start, stop):
    pos = text.index(start)
    return text[pos:text.index(stop, pos)]


def sdk_methods(project, variant):
    player = (project / "CvPlayer.cpp").read_text(encoding="latin-1")
    unit = (project / "CvUnit.cpp").read_text(encoding="latin-1")
    city = (project / "CvCity.cpp").read_text(encoding="latin-1")
    deficit = between(player, "void CvPlayer::DoDeficit()", "\n}") + "\n}"
    production = between(city, "void CvCity::doProduction(", "setOverflowProduction(0);")
    production = production[production.rindex("\n\t\t}") + 4:]
    purchase = between(city, "GET_PLAYER(getOwner()).GetTreasury()->ChangeGold(-iGoldCost);", "bool bResult = false;")
    upgrade = between(unit, "thisPlayer.GetTreasury()->ChangeGold(-iUpgradeCost);", "// Add newly upgraded Unit")
    damage = between(unit, "m_iDamage = range(iNewValue, 0, GetMaxHitPoints());", "CvAssertMsg(")
    kill = between(unit, "void CvUnit::kill(bool bDelay", "auto_ptr<ICvUnit1> pDllThisUnit")
    kill = kill[kill.rindex("}") + 1:]
    return (f"""
    void deficit{variant}() {deficit[deficit.index('{'):]}
    """, f"""
    void build{variant}() {{
        {production}
    }}
    void buy{variant}(int iGoldCost) {{
        int eUnitType=0,eBuildingType=-1,eProjectType=-1;
        {purchase}
    }}
    """, f"""
    void upgrade{variant}(int iUpgradeCost) {{
        auto& thisPlayer=GET_PLAYER(getOwner());
        int eUnitType=1;
        {upgrade}
    }}
    void hit{variant}(int iNewValue,int ePlayer) {{
        int iOldValue=m_iDamage;
        {damage}
        if (IsDead()) {{
            {kill}
            delayed=true;
        }}
    }}
""")


def rng(project):
    source = (project / "CvRandom.cpp").read_text(encoding="latin-1")
    return between(source, "#define RANDOM_A", "CvRandom::CvRandom()") + """
    unsigned long m_ulRandomSeed=173, m_ulCallCount=0;
    unsigned short getJonRandNum(unsigned short usNum,const char*) {
        const unsigned MAX_UNSIGNED_SHORT=65535;
    """ + between(source, "m_ulCallCount++;", "if(GC.getLogging())") + """
        m_ulRandomSeed=ulNewSeed;
        return us;
    }
    """


# Minimal dependencies for the complete SDK DoDeficit decision. The two military
# candidates alternate, including cancelled scraps and failed random rolls.
WORLD = r"""
#include <cassert>
enum { MAX_INT=INT_MAX, NOTIFICATION_UNIT_DIED=1, DEFENSE_STATE_NEUTRAL=1 };
namespace Localization {
    struct String { const char* toUTF8() const { return ""; } };
    String Lookup(const char*) { return {}; }
}
struct CvNotifications {
    int sent=0;
    void Add(int,const char*,const char*,int,int,int,int) { ++sent; }
};
struct SimUnit : CvUnit {
    int getX() const { return 0; }
    int getY() const { return 0; }
    static int range(int x,int low,int high) { return std::clamp(x,low,high); }
    UNIT_METHODS
};
using UnitHandle=SimUnit*;
struct SimPlayer {
    SimUnit land{{0,false}}, ship{{0,false}};
    CvNotifications messages;
    int GetID() const { return 0; }
    int getNumCities() const { return 1; }
    CvUnit* firstUnit(int* i) { *i=0; return &land; }
    CvUnit* nextUnit(int* i) { return ++*i==1 ? &ship : nullptr; }
    SimPlayer* GetMilitaryAI() { return this; }
    int GetLandDefenseState() const { return GC.turn%2; }
    int GetNavalDefenseState() const { return 0; }
    UnitHandle FindBestUnitToScrap(bool isLand,bool,int& score) {
        score=isLand ? 2 : 1; return isLand ? &land : &ship;
    }
    int attempts=0;
    void LogDeficitScrapUnit(UnitHandle) { ++attempts; }
    CvNotifications* GetNotifications() { return &messages; }
    PLAYER_METHODS
};
struct SimCity : CvCity {
    int progress=0, calls=0;
    int GetID() const { return 19; }
    int getProductionTimes100() const { return progress; }
    int getCurrentProductionDifferenceTimes100(bool,bool) { ++calls; return 500+GC.turn; }
    void changeProductionTimes100(int amount) { progress+=amount; }
    CITY_METHODS
};
"""


SCENARIO = r"""
using Trace = std::vector<std::vector<long long>>;
Trace replay(lua_State* L, bool observed, int polls) {
    GC=Game{};
    GC.active=observed ? 2 : 0;
    teams[1].war=teams[0].war=true;
    players[0].gold=100000;
    SimPlayer p;
    SimCity city{{0,0}};
    SimUnit attacker{{0,false}}, victim{{1,false}};
    int disbanded=0, naval=0, kills=0;
    Trace trace;
    for (GC.turn=0; GC.turn<128; ++GC.turn) {
        if (observed && GC.turn%64==0) {
            // Simulate loading an existing match without altering its game state.
            ChmSpectator::Reset();
            ChmSpectator::Initial();
        }
        if (victim.delayed) victim=SimUnit{{1,false}};
        p.land.delayed=p.ship.delayed=false;
        p.land.saved=p.ship.saved=(GC.turn%5==0);
        city.unit=(GC.turn%2==0 ? 1 : NO_UNIT);
        city.progress=0;
        int damage=victim.m_iDamage+GC.getJonRandNum(110,"attack");
        if (observed) {
            city.buildObserved();
            city.buyObserved(29);
            attacker.upgradeObserved(12);
            victim.hitObserved(damage,0);
            p.deficitObserved();
            ChmSpectator::EndTurn();
            for (int i=0; i<polls; ++i)
                check(L, "local s=observe(); assert(s.turn>=0 and #s.players==3)");
            if (polls && GC.turn%64==63) {
                check(L, R"(
                    local p=observe().players[1]
                    assert(p.militaryProduction>0 and p.otherProduction>0)
                    assert(p.upgrades==64 and p.goldSpent==64*41)
                    assert(p.kills>0 and p.destroyed==120*p.kills and p.damage>0)
                    assert(p.deficitLost>0 and p.deficitLosses==80*p.deficitLost)
                )");
                GC.active=0;
                check(L, "assert(observe()==nil)");
                GC.active=2;
            }
        } else {
            city.buildStock();
            city.buyStock(29);
            attacker.upgradeStock(12);
            victim.hitStock(damage,0);
            p.deficitStock();
        }
        disbanded+=p.land.delayed+p.ship.delayed;
        naval+=p.ship.delayed;
        kills+=victim.delayed;
        trace.push_back({GC.turn, GC.m_ulRandomSeed, GC.m_ulCallCount,
            city.progress, city.calls, players[0].gold, victim.m_iDamage, victim.delayed,
            p.land.delayed, p.ship.delayed, p.attempts, p.messages.sent});
    }
    assert(GC.m_ulCallCount==256 && city.calls==128 && kills>0);
    assert(naval>0 && disbanded>naval && p.attempts>disbanded && p.attempts<128);
    return trace;
}
int main() {
    lua_State* L=luaL_newstate();
    luaL_openlibs(L);
    lua_register(L,"observe",ChmSpectator::ObserverSnapshot);
    auto baseline=replay(L,false,0);
    for (int polls : {0,1,10}) {
        auto observer=replay(L,true,polls);
        for (int turn=0; turn<128; ++turn) {
            if (observer[turn]!=baseline[turn]) {
                std::cerr<<"Mismatch at turn "<<turn<<" with "<<polls<<" polls per turn"<<std::endl;
                return 1;
            }
        }
    }
    lua_close(L);
}
"""


def fixture_source(fixture, stock, patched):
    world = fixture["WORLD"].replace("struct Game {", "struct Game {\n" + rng(stock))
    world = world.replace("int GetGoldTimes100() const { return 1250+id; }", """
        int gold=0;
        void ChangeGold(int amount) { gold+=amount; }
        int GetGoldTimes100() const { return gold*100; }
    """).replace("bool IsDead() const { return dead; }", """
        int m_iDamage=0;
        bool IsDead() const { return dead || m_iDamage>=100; }
    """)
    simulation = WORLD
    for slot, before, after in zip(("PLAYER_METHODS", "CITY_METHODS", "UNIT_METHODS"),
                                   sdk_methods(stock, "Stock"), sdk_methods(patched, "Observed")):
        simulation = simulation.replace(slot, before + after)
    check = fixture["SCENARIO"].split("int main()")[0]
    return world + fixture["stock_source"]() + simulation + check + SCENARIO


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", required=True, type=Path)
    parser.add_argument("--game", required=True, type=Path)
    args = parser.parse_args()
    sdk, game = args.sdk.resolve(), args.game.resolve()
    vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    vs = Path(subprocess.check_output([vswhere, "-latest", "-products", "*", "-requires",
        "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"], text=True).strip())
    fixture = runpy.run_path(str(ROOT / "tests/test_observer_native.py"))
    with tempfile.TemporaryDirectory(prefix="bnw-observer-sync-") as folder:
        work = Path(folder)
        stock, patched = stage(sdk, work)
        source = fixture_source(fixture, stock, patched)
        fixture["compile_fixture"](work, vs, sdk / "ThirdPartyLibs/Lua51", game, source, "CHM_BNW_OBSERVER")
    print("BNW observer SDK parity passed. Matched 128 turns at 0, 1 and 10 polls per turn.")


if __name__ == "__main__":
    main()
