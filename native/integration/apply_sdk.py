"""Apply the CHM hooks to a separate copy of Firaxis' Expansion2 SDK."""

import argparse
import re
import runpy
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PROJECT = "CvGameCoreDLL_Expansion2"


def apply(source_root, stage_root):
    source = (source_root / PROJECT).resolve()
    stage = (stage_root / PROJECT).resolve()
    if source == stage or source_root.resolve() in stage.parents:
        raise ValueError("Use a staging directory outside the original SDK")
    project_file = PROJECT + ".vs2013.vcxproj"
    if not (stage / project_file).is_file():
        raise ValueError("Stage the complete Expansion2 SDK before applying CHM")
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
        "ChmIsDeveloper": "isDeveloper", "ChmTestToolsOn": "testTools", "ChmDevGrant": "devGrant", "ChmDevRevoke": "devRevoke", "ChmGetDevGrants": "getDevGrants",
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
    edit(project_file, anchor, anchor + "\n" + "\n".join(items))

    additions = ["ChmDraft.h", "ChmDraft.cpp", "ChmEngine.h", "ChmEngine.cpp"]
    additions.extend(path.relative_to(native) for path in families + sorted(native.glob("*/*.h")))
    for name in additions:
        target = stage / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "native" / name, target)
    for name, (content, crlf) in files.items():
        data = (content.replace("\n", "\r\n") if crlf else content).encode("latin-1")
        (stage / name).write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--stage", type=Path, required=True)
    args = parser.parse_args()
    apply(args.source, args.stage)
