"""Run the staged BNW and CHM observer map bindings against stale fog records.

Use --sdk <CvGameCoreSource> --game <Civ V installation> with the Windows
toolchain from test_observer_native.py. No game process is started.
"""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "CvGameCoreDLL_Expansion2"


def method(source, signature):
    start = source.index(signature)
    return source[start:source.index("\n}", start) + 2]


def fixture(project, flag):
    def read(file):
        return (project / file).read_text(encoding="latin-1")

    plot = read("CvPlot.cpp")
    lua = read("Lua/CvLuaPlot.cpp")
    header = read("spectator/ChmObserverView.h")
    guard = "#ifdef " + flag

    def site(signature, end):
        body = method(plot, signature)
        return body[body.rindex(guard, 0, body.index(end)):body.index(end)]

    layout = method(plot, "void CvPlot::updateLayout(")
    start = layout.index("ImprovementTypes eThisImprovement")
    middle = layout.index("RouteTypes eRoute =")
    # Omit construction previews. In CHM, verify the renderer receives the
    # live route before substituting a canal model.
    layout = (layout[start:layout.index("bool bShowHalfBuilt", start)]
              + layout[middle:layout.index("byte eRoadTypeValue", middle)])
    bindings = [method(lua, "int CvLuaPlot::lGetRevealed" + key + "(")
                for key in ("Owner", "Team", "ImprovementType", "RouteType")]
    bindings.append(method(lua, "int CvLuaPlot::lIsRevealedGoody("))
    sites = {
        "VIEW_HEADER": header[header.index("namespace ChmObserverView"):],
        "YIELD_GATE": site("int CvPlot::calculateYield(", "if(getTerrainType()"),
        "IMPROVEMENT_DIRTY": site("void CvPlot::setImprovementType(", "\n\t}\n}"),
        "ROUTE_DIRTY": site("void CvPlot::setRouteType(", "\n\t}\n}"),
        "PILLAGE_DIRTY": site("void CvPlot::SetRoutePillaged(", "for(int iI ="),
        "LAYOUT": layout,
        "VISIBLE": method(plot, "void CvPlot::getVisibleImprovementState(") + "\n"
                   + method(plot, "void CvPlot::getVisibleResourceState("),
        "DLL_GETTER": method(read("CvDllPlot.cpp"), "ImprovementTypes CvDllPlot::GetRevealedImprovementType("),
        "LUA_GETTERS": "\n".join(bindings),
    }
    source = SCENARIO
    for key, snippet in sites.items():
        source = source.replace("/*" + key + "*/", "\n" + snippet + "\n")
    return source


SCENARIO = r"""
#include <cassert>
#include <initializer_list>
#include <lua.hpp>
using PlayerTypes=int;
using TeamTypes=int;
using ImprovementTypes=int;
using RouteTypes=int;
using ResourceTypes=int;
enum { NO_PLAYER=-1, NO_TEAM=-1, NO_IMPROVEMENT=-1, NO_RESOURCE=-1, RUIN=5, FARM=6 };
struct Game {
    int active=0;
    Game& getGame() { return *this; }
    int getActivePlayer() const { return active; }
    int getActiveTeam() const { return active==NO_PLAYER ? NO_TEAM : active+10; }
    bool isDebugMode() const { return false; }
    int improvement;
    Game* getImprovementInfo(int kind) { improvement=kind; return this; }
    bool IsImprovementResourceTrade(int) const { return improvement==FARM; }
} GC;
struct Player { int id; bool isObserver() const { return id==2; } };
Player GET_PLAYER(int id) { assert(id!=NO_PLAYER); return {id}; }

struct CvPlot {
    int improvement=NO_IMPROVEMENT, route=4;
    bool dirty=false;
    int getOwner() const { return 7; }
    int getTeam() const { return 8; }
    int getImprovementType() const { return improvement; }
    int getRouteType() const { return route; }
    int getYield(int i) const { return i==0 ? 4 : 0; }
    bool isGoody() const { return improvement==RUIN; }
    // The observer's initial discovery record still says "ruins".
    int getRevealedOwner(int,bool=false) const { return 1; }
    int getRevealedTeam(int,bool=false) const { return 3; }
    int getRevealedImprovementType(int,bool=false) const { return RUIN; }
    int getRevealedRouteType(int,bool=false) const { return -1; }
    bool isRevealedGoody(int) const { return true; }
    bool isRevealed(int) const { return true; }
    int getResourceType(int=-1) const { return 9; }
    bool isBeingWorked() const { return true; }
    bool isActiveVisible(bool) const { return true; }
    void setLayoutDirty(bool on) { dirty=on; }
    void getVisibleImprovementState(int&,bool&);
    void getVisibleResourceState(int&,bool&,bool&);
    int yield(int eYield,bool bDisplay);
    void checkLayout(int expectedImprovement,int expectedRoute);
    void improvementChanged();
    void routeChanged();
    void pillageChanged();
} tile;
/*VIEW_HEADER*/
namespace ChmEngineering {
    int CanalArt(CvPlot&,int imp,int route,int,bool) {
        assert(route==(GC.active==2 ? tile.route : -1));
        return imp;
    }
}
int CvPlot::yield(int eYield,bool bDisplay) {
    /*YIELD_GATE*/
    return bDisplay ? 1 : 2; // normal display vs simulation fall-through
}
void CvPlot::improvementChanged() { /*IMPROVEMENT_DIRTY*/ }
void CvPlot::routeChanged() { /*ROUTE_DIRTY*/ }
void CvPlot::pillageChanged() { /*PILLAGE_DIRTY*/ }
void CvPlot::checkLayout(int expectedImprovement,int expectedRoute) {
    int eActiveTeam=GC.getActiveTeam();
    bool bDebug=false;
    /*LAYOUT*/
    assert(eThisImprovement==expectedImprovement && eRoute==expectedRoute);
}
/*VISIBLE*/
struct CvDllPlot {
    CvPlot* m_pPlot;
    int GetRevealedImprovementType(int,bool) const;
};
/*DLL_GETTER*/
bool luaL_optbool(lua_State* L,int i,bool fallback) {
    return lua_isnoneornil(L,i) ? fallback : lua_toboolean(L,i);
}
struct CvLuaPlot {
    static CvPlot* GetInstance(lua_State*) { return &tile; }
    static int lGetRevealedOwner(lua_State*);
    static int lGetRevealedTeam(lua_State*);
    static int lGetRevealedImprovementType(lua_State*);
    static int lGetRevealedRouteType(lua_State*);
    static int lIsRevealedGoody(lua_State*);
    static int lIsGoody(lua_State* L) { lua_pushboolean(L,tile.isGoody()); return 1; }
    static int BasicLuaMethod(lua_State* L,bool(CvPlot::*fn)(int) const) {
        lua_pushboolean(L,(tile.*fn)(lua_tointeger(L,2)));
        return 1;
    }
};
/*LUA_GETTERS*/
int main() {
    lua_State* L=luaL_newstate();
    CvDllPlot dll{&tile};
    for (int seat : {0,2,0}) {
        GC.active=seat;
        bool observer=seat==2;
        for (int imp : {NO_IMPROVEMENT,FARM,RUIN}) {
            tile.improvement=imp;
            int visible=observer ? imp : RUIN;
            tile.checkLayout(visible,observer ? 4 : -1);
            int kind;
            bool improved,worked;
            tile.getVisibleImprovementState(kind,worked);
            assert(kind==visible);
            tile.getVisibleResourceState(kind,improved,worked);
            assert(improved==(visible==FARM));
            assert(tile.yield(0,true)==(observer?4:1));
            assert(tile.yield(1,true)==(observer?0:1));
            assert(tile.yield(0,false)==2);
            for (int team : {10,12,13}) for (int debug : {-1,0,1}) {
                bool live=observer && team==12;
                auto query=[&](lua_CFunction fn) {
                    lua_settop(L,0);
                    lua_pushlightuserdata(L,&tile);
                    lua_pushinteger(L,team);
                    if (debug>=0) lua_pushboolean(L,debug);
                    assert(fn(L)==1);
                    return lua_isboolean(L,-1) ? lua_toboolean(L,-1) : int(lua_tointeger(L,-1));
                };
                assert(query(CvLuaPlot::lGetRevealedOwner)==(live ? 7 : 1));
                assert(query(CvLuaPlot::lGetRevealedTeam)==(live ? 8 : 3));
                assert(query(CvLuaPlot::lGetRevealedRouteType)==(live ? 4 : -1));
                assert(query(CvLuaPlot::lGetRevealedImprovementType)==(live ? imp : RUIN));
                assert(query(CvLuaPlot::lIsRevealedGoody)==(!live || imp==RUIN));
                assert(dll.GetRevealedImprovementType(team,debug>0)==(live ? imp : RUIN));
            }
            assert(!tile.dirty);
            for (auto change : {&CvPlot::improvementChanged,&CvPlot::routeChanged,&CvPlot::pillageChanged}) {
                (tile.*change)();
                assert(tile.dirty==observer);
                tile.dirty=false;
            }
        }
    }
    GC.active=NO_PLAYER;
    assert(!ChmObserverView::Active() && !ChmObserverView::LocalTeam(NO_TEAM));
    lua_close(L);
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", required=True, type=Path)
    parser.add_argument("--game", required=True, type=Path)
    args = parser.parse_args()
    sdk = args.sdk.resolve()
    vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    vs = Path(subprocess.check_output([vswhere, "-latest", "-products", "*", "-requires",
        "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"], text=True).strip())
    compile_fixture = runpy.run_path(str(ROOT / "tests/test_observer_native.py"))["compile_fixture"]
    patch = runpy.run_path(str(ROOT / "native/integration/apply_sdk.py"))
    for apply, flag in (("apply_stock", "CHM_BNW_OBSERVER"), ("apply", "CHM_GAMECORE")):
        with tempfile.TemporaryDirectory(prefix="observer-display-") as folder:
            work = Path(folder)
            project = work / PROJECT
            (project / "Lua").mkdir(parents=True)
            shutil.copy(sdk / PROJECT / (PROJECT + ".vs2013.vcxproj"), project)
            patch[apply](sdk, work)
            compile_fixture(work, vs, sdk / "ThirdPartyLibs/Lua51", args.game.resolve(), fixture(project, flag), flag)
        print(flag, "observer display, seat isolation and terrain refresh passed")


if __name__ == "__main__":
    main()
