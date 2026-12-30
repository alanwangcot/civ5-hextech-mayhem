"""Stage either CHM or the independent observer hooks on a copy of the Firaxis SDK."""

import argparse
import re
import runpy
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PROJECT = "CvGameCoreDLL_Expansion2"
PROJECT_FILE = PROJECT + ".vs2013.vcxproj"


def _editor(source_root, stage_root):
    source = (source_root / PROJECT).resolve()
    stage = (stage_root / PROJECT).resolve()
    if source == stage or source_root.resolve() in stage.parents:
        raise ValueError("Use a staging directory outside the original SDK")
    if not (stage / PROJECT_FILE).is_file():
        raise ValueError("Stage the complete Expansion2 SDK before patching")
    files = {}

    def edit(name, old, new, count=1):
        if name not in files:
            # The original game sources contain both legacy Windows codepage
            # bytes and UTF-8. All inserted hooks are ASCII; preserve the rest.
            raw = (source / name).read_bytes()
            files[name] = [raw.decode("latin-1").replace("\r\n", "\n"), b"\r\n" in raw]
        content = files[name][0]
        if content.count(old) != count:
            raise ValueError(f"{name}: expected {count} instance(s) of {old[:85]!r}")
        files[name][0] = content.replace(old, new)

    def within(name, signature, old, new):
        text = files[name][0] if name in files else (source/name).read_bytes().decode("latin-1").replace("\r\n","\n")
        start = text.index(signature)
        end = text.index("\n}", start) + 2
        body = text[start:end]
        if body.count(old) != 1:
            raise ValueError(f"{name}: missing or ambiguous hook in {signature}: {old[:65]!r}")
        edit(name,body,body.replace(old,new))

    edit.within = within

    def transform(name, change):
        raw = (source / name).read_bytes()
        content, crlf = files.get(name, (raw.decode("latin-1").replace("\r\n", "\n"), b"\r\n" in raw))
        updated = change(content)
        if updated == content:
            raise ValueError(f"{name}: no city yield hooks found")
        files[name] = [updated, crlf]

    edit.transform = transform
    return stage, files, edit


def _write(stage, files, additions):
    for name in additions:
        target = stage / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "native" / name, target)
    for name, (content, crlf) in files.items():
        data = (content.replace("\n", "\r\n") if crlf else content).encode("latin-1")
        (stage / name).write_bytes(data)


def _identity(edit, guid):
    # The SDK requires a distinct game-core identity for a custom DLL.
    edit("CvDllVersion.h",
         "{ 0x83f34ff0, 0x3d60, 0x43e7, { 0xae, 0xdb, 0x82, 0xc7, 0x98, 0x67, 0xee, 0x3f } };", guid)


def apply_stock(source_root, stage_root):
    """No CHM gameplay, save format, random rolls or network commands."""
    stage, files, edit = _editor(source_root, stage_root)
    _identity(edit, "{ 0x2b1a2296, 0x21d9, 0x49ce, { 0xb4, 0xe0, 0x52, 0xb7, 0x57, 0x4d, 0x08, 0x4c } };")
    # BNW's published SDK can read an uninitialized result when no request
    # was eligible. Retail records REQUEST_RANDFAILED on that path. Match its
    # 15-turn cooldown, otherwise an extra future diplomacy roll can desync.
    # Keep both the eligibility check and every actual RNG call unchanged.
    edit.within("CvDiplomacyAI.cpp", "void CvDiplomacyAI::DoRequest(", "bool bRandPassed;",
                "\n#ifdef CHM_BNW_OBSERVER\n\t\t\tbool bRandPassed = false;\n#else\n"
                "\t\t\tbool bRandPassed;\n#endif\n")
    runpy.run_path(str(ROOT / "native/spectator/patch_hooks.py"))["apply"](edit, stock=True)
    anchor = '    <ClCompile Include="CvGame.cpp" />'
    edit(PROJECT_FILE, anchor, anchor + '\n    <ClCompile Include="spectator\\ChmSpectator.cpp" />')
    _write(stage, files, ["spectator/ChmSpectator.h", "spectator/ChmSpectator.cpp",
                         "spectator/ChmObserverView.h"])


def apply_match(source_root, stage_root, hooks):
    """Brave New World's own rules with the match server's authority and recorder."""
    stage, files, edit = _editor(source_root, stage_root)
    _identity(edit, "{ 0x6d0f5b1c, 0x8a43, 0x4e27, { 0x9b, 0x35, 0x1f, 0xc2, 0x7a, 0xe8, 0x40, 0xd6 } };")
    # See apply_stock. Every machine in a match runs this DLL.
    edit.within("CvDiplomacyAI.cpp", "void CvDiplomacyAI::DoRequest(", "bool bRandPassed;",
                "bool bRandPassed = false;")
    # Civ V keeps its rules in a cache between starts. CHM writes to that copy.
    anchor = "//The following code depends on a valid initialized database."
    edit("CvDllDatabaseUtility.cpp", anchor, """Database::Results kCards;
    if (DB.Execute(kCards, "SELECT 1 FROM sqlite_master WHERE name='CHM_PackageVersion'") && kCards.Step())
    {
        LogMsg("The cached game rules still include Hextech Mayhem. Clear the cache folder and start again.");
        return false;
    }

    """ + anchor)
    # The match code asks about cards. Its stand-in header always answers no.
    edit("CvGame.h", '#include "CvRandom.h"', '#include "CvRandom.h"\n#include "ChmEngine.h"')
    edit("CvGame.h", "\tCvGame();", """\tCvGame();
    ChmEngine& GetChmEngine() const { static ChmEngine none; return none; }
    const ChmEffects::State& GetChmEffects() const { return GetChmEngine().effects(); }""")
    # Corrections name the argument that skips CHM's shields. Stock has none.
    edit("CvUnit.h", "int setDamage(int iNewValue, PlayerTypes ePlayer = NO_PLAYER, float fAdditionalTextDelay = 0.0f, const CvString* pAppendText = NULL);",
         "int setDamage(int iNewValue, PlayerTypes ePlayer = NO_PLAYER, float fAdditionalTextDelay = 0.0f, const CvString* pAppendText = NULL, bool restore = false);")
    edit("CvUnit.cpp", "int CvUnit::setDamage(int iNewValue, PlayerTypes ePlayer, float fAdditionalTextDelay, const CvString* pAppendText)",
         "int CvUnit::setDamage(int iNewValue, PlayerTypes ePlayer, float fAdditionalTextDelay, const CvString* pAppendText, bool)")
    members = "void CvLuaGame::RegisterMembers(lua_State* L)\n{"
    edit("Lua/CvLuaGame.cpp", members, """namespace ChmLua
{
    static int getBuildID(lua_State* L)
    {
        lua_pushstring(L, CHM_BUILD_ID);
        return 1;
    }
}

""" + members + '\n    RegisterMethod(L, ChmLua::getBuildID, "ChmGetBuildID");')
    runpy.run_path(str(ROOT / "native/spectator/patch_hooks.py"))["apply"](edit, stock=True, match=True)
    hooks(edit, stage, PROJECT_FILE, cards=False)
    anchor = '    <ClCompile Include="CvGame.cpp" />'
    edit(PROJECT_FILE, anchor, anchor + '\n    <ClCompile Include="spectator\\ChmSpectator.cpp" />')
    _write(stage, files, ["spectator/ChmSpectator.h", "spectator/ChmSpectator.cpp", "spectator/ChmObserverView.h"])
    shutil.copytree(ROOT / "native/integration/plain", stage, dirs_exist_ok=True)


def apply(source_root, stage_root, probe=None):
    stage, files, edit = _editor(source_root, stage_root)

    edit("CvGame.h", '#include "CvRandom.h"', '#include "CvRandom.h"\n#include "ChmEngine.h"')
    edit("CvGame.h", "\tCvGame();", """\tCvGame();
    ChmEngine& GetChmEngine() { return m_chmEngine; }
    ChmEffects::State& GetChmEffects() { return m_chmEngine.effects(); }
    const ChmEffects::State& GetChmEffects() const { return m_chmEngine.effects(); }""")
    edit("CvGame.h", "\tint m_iEndTurnMessagesSent;", "    ChmEngine m_chmEngine;\n\tint m_iEndTurnMessagesSent;")
    edit("CvGame.cpp", "const int g_CurrentCvGameVersion = 1;", "const int g_CurrentCvGameVersion = 4;")
    edit("CvGame.cpp", "void CvGame::reset(HandicapTypes eHandicap, bool bConstructorCall)\n{",
         "void CvGame::reset(HandicapTypes eHandicap, bool bConstructorCall)\n{\n    m_chmEngine.reset();")
    edit("CvGame.cpp", "setFinalInitialized(true);\n\n\treturn true;",
         "setFinalInitialized(true);\n    m_chmEngine.openTurn(*this);\n\n\treturn true;")
    edit("CvGame.cpp","void CvGame::update()\n{","void CvGame::update()\n{\n    m_chmEngine.finishLoadedMigration();")
    edit("CvGame.cpp", "\tincrementGameTurn();\n\tincrementElapsedGameTurns();",
         "    m_chmEngine.closeTurn(*this);\n\tincrementGameTurn();\n\tincrementElapsedGameTurns();\n    m_chmEngine.openTurn(*this);")
    edit.within("CvGame.cpp","void CvGame::doControl(ControlTypes eControl)",
                "switch(eControl)", """if ((eControl == CONTROL_ENDTURN || eControl == CONTROL_ENDTURN_ALT || eControl == CONTROL_FORCEENDTURN)
        && m_chmEngine.blockLocalEndTurn())
        return;
    switch(eControl)""")
    # The vanilla automatic-turn setting has two independent send paths. Leave
    # notifications and the executable's independent timer completion running.
    edit.within("CvGame.cpp","void CvGame::updateTestEndTurn()",
                "if(automaticallyEndTurns)","if(automaticallyEndTurns && !m_chmEngine.hasPendingLocalPick())")
    edit.within("CvGame.cpp","void CvGame::updateTestEndTurn()",
                "&& pkIface->IsMPAutoEndTurnEnabled())",
                "&& pkIface->IsMPAutoEndTurnEnabled() && !m_chmEngine.hasPendingLocalPick())")
    edit("CvGame.cpp", "\tkStream >> m_iEndTurnMessagesSent;",
         "    if (uiVersion >= 2) m_chmEngine.read(kStream, uiVersion);\n\tkStream >> m_iEndTurnMessagesSent;")
    edit("CvGame.cpp", "\tkStream << m_iEndTurnMessagesSent;",
         "    m_chmEngine.write(kStream);\n\tkStream << m_iEndTurnMessagesSent;")
    normal = "\tGC.getGame().GetGameCulture()->MoveGreatWorks(ePlayer, iCity1, iBuildingClass1, iWorkIndex1, iCity2, iBuildingClass2, iWorkIndex2);"
    edit("CvDllNetMessageHandler.cpp", normal, """    if (ChmEngine::isCommand(iWorkIndex2))
    {
        GC.getGame().GetChmEngine().receive(ePlayer, iWorkIndex2, iCity1, iBuildingClass1, iWorkIndex1, iCity2);
        return;
    }
""" + normal)

    bindings = {
        "ChmIsDeveloper": "isDeveloper", "ChmDevGrant": "devGrant", "ChmDevRevoke": "devRevoke", "ChmGetDevGrants": "getDevGrants",
        "ChmGetBuildID": "getBuildID", "ChmGetPlayerLabel": "getPlayerLabel", "ChmGetRoundTurns": "getRoundTurns",
        "ChmGetDraft": "getDraft", "ChmGetHistory": "getHistory",
        "ChmGetUseRevision": "getUseRevision", "ChmGetRemaining": "getRemaining", "ChmGetInfantry": "getInfantry",
        "ChmGetWonderRaces":"getWonderRaces", "ChmGetDetail": "getDetail", "ChmGetIronCurtain": "getIronCurtain", "ChmGetPreview": "getPreview",
        "ChmGetPendingGrants": "getPendingGrants",
        "ChmCanUse": "canUse", "ChmCanAct": "canAct", "ChmSubmitPick": "submitPick",
        "ChmSubmitReroll": "submitReroll", "ChmSubmitUse": "submitUse",
    }
    anchor = "void CvLuaGame::RegisterMembers(lua_State* L)\n{"
    declarations = [f'    RegisterMethod(L, ChmLua::{method}, "{label}");' for label, method in bindings.items()]
    edit("Lua/CvLuaGame.cpp", anchor, anchor + "\n" + "\n".join(declarations))

    native = ROOT / "native"
    # Each real effect family supplies the hooks it uses and its translation units.
    for hooks in sorted(native.glob("*/patch_hooks.py")):
        runpy.run_path(str(hooks))["apply"](edit)
    runpy.run_path(str(native / "cityui/breakdown.py"))["apply"](edit)
    # The temporary AI runs its actions in the simulator. During those turns a
    # human seat may still send ordinary UI orders (especially on simultaneous turns).
    handler="CvDllNetMessageHandler.cpp"
    include='#include "CvGameCoreDLLPCH.h"'
    edit(handler,include,include+'\n#include "pool/ChmConcept.h"')
    callbacks=re.findall(r"void CvDllNetMessageHandler::Response(\w+)\(([^)]*)\)\n\{",files[handler][0])
    for method,params in callbacks:
        if method in ("ExtendedGame","PlayerOption","RenameCity","RenameUnit","LeagueEditName"): continue
        actor=next((special for special in ("eActBy","eProposer","eVoter") if special in params),None)
        if not actor:
            match=re.search(r"PlayerTypes (\w+)",params)
            if not match: continue
            actor=match[1]
        head=f"void CvDllNetMessageHandler::Response{method}({params})\n{{"
        edit(handler,head,head+f"\n    if(ChmConcept::Window({actor},266)) return;")

    # Portable draft logic also builds in a normal C++03 test executable.
    items = ['    <ClCompile Include="ChmDraft.cpp"><PrecompiledHeader>NotUsing</PrecompiledHeader></ClCompile>',
             '    <ClCompile Include="ChmEngine.cpp" />']
    families = sorted(native.glob("*/*.cpp"))
    items.extend('    <ClCompile Include="' + str(path.relative_to(native)).replace("/", "\\") + '" />'
                 for path in families)
    anchor = '    <ClCompile Include="CvGame.cpp" />'
    edit(PROJECT_FILE, anchor, anchor + "\n" + "\n".join(items))

    additions = ["ChmDraft.h", "ChmDraft.cpp", "ChmEngine.h", "ChmEngine.cpp"]
    if probe:
        probe(edit, stage, PROJECT_FILE)
    additions.extend(path.relative_to(native) for path in families + sorted(native.glob("*/*.h")))
    _write(stage, files, additions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--stage", type=Path, required=True)
    args = parser.parse_args()
    apply(args.source, args.stage)
