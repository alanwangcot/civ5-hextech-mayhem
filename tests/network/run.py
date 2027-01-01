"""Run two-peer CHM integration and the draft UI smoke test with Firaxis Lua (Win32).

Run with the same --vc and --windows-sdk paths as tools/build.py and pass --game
pointing to the Civ V install (for Firaxis' Lua 5.1 DLL). No game files change.
"""
import argparse
import json
import os
import re
import struct
import zlib
from pathlib import Path
import runpy
import shutil
import sqlite3
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
build = runpy.run_path(str(ROOT / "tools/build.py"))


def write_data(temp):
    with sqlite3.connect(":memory:") as db:
        db.executescript((ROOT / "gameplay/CHM_Rules.sql").read_text(encoding="utf-8"))
        db.executescript((ROOT / "gameplay/CHM_YPools.sql").read_text(encoding="utf-8"))
        cards = db.execute("SELECT CardID,RoundMask,CASE WHEN NativeCiv IS NULL THEN -1 ELSE 99 END,"
                           "NeedsBarbarians,NeedsCityStates,NeedsNukes, CASE Tier WHEN 'SILVER' THEN 0 WHEN 'GOLD' THEN 1 "
                           "WHEN 'PRISMATIC' THEN 2 END FROM CHM_Augments ORDER BY CardID")
        data = "static const int cards[][7]={\n" + "".join(
            "  {%s},\n" % ",".join(map(str, row)) for row in cards) + "};\n"
        db.executescript((ROOT/"gameplay/CHM_ZRoundValues.sql").read_text(encoding="utf-8"))
        data += "static const struct {int card;const char* name;int stages[9];} values[]={\n"
        for card,name,*vals in db.execute("SELECT CardID,Name,R1,R2,R3,R4,R5,R6,R7,R8,SpeedScaled FROM CHM_RoundValues"):
            data += "  {%d,%s,{%s}},\n" % (card,json.dumps(name),",".join(map(str,vals)))
        (temp / "Rules.inc").write_text(data + "};\n", encoding="ascii")


def run(args, temp):
    sdk, vc, win, game = [p.resolve() for p in (args.sdk, args.vc, args.windows_sdk, args.game)]
    project = build["SDK_PROJECT"]
    staged = temp / "sdk" / project
    (staged / "Lua").mkdir(parents=True)
    proj = build["PROJECT_FILE"]
    shutil.copyfile(sdk / project / proj, staged / proj)
    runpy.run_path(str(ROOT / "native/integration/apply_sdk.py"))["apply"](sdk, staged.parent)
    # Exercise the panel's unit-or-city arguments through the staged Lua binding.
    air = []
    for name, signature in (("CvLuaUnit", "int CvLuaUnit::lGetAirCombatDamage("),
                            ("CvLuaUnit", "void CvLuaUnit::HandleMissingInstance("),
                            ("CvLuaCity", "void CvLuaCity::HandleMissingInstance(")):
        source = (staged / "Lua" / (name + ".cpp")).read_text(encoding="latin-1")
        start = source.index(signature)
        air.append(source[start:source.index("\n}", start) + 2])
    (temp / "AirPreview.inc").write_text("\n".join(air), encoding="ascii")
    text = (staged / "CvDllNetMessageHandler.cpp").read_text(encoding="latin-1")
    start = text.index("void CvDllNetMessageHandler::ResponseMoveGreatWorks(")
    (temp / "ResponseMoveGreatWorks.inc").write_text(text[start:text.index("\n}", start)+2], encoding="ascii")
    game_cpp = (staged / "CvGame.cpp").read_text(encoding="latin-1")
    timer = game_cpp.index("bool CvGame::hasTurnTimerExpired(PlayerTypes playerID)")
    control = game_cpp.index("void CvGame::doControl(ControlTypes eControl)")
    vanilla_switch = game_cpp.index("switch(eControl)", control)
    # Execute the staged manual-control gate and the complete Firaxis timer
    # against a deterministic clock. Count calls that reach vanilla doControl.
    (temp / "TurnControl.inc").write_text(
        game_cpp[timer:game_cpp.index("\n}", timer)+2] + "\n" +
        game_cpp[control:vanilla_switch].replace("m_chmEngine", "chm") + "++stockControls;\n}\n",
        encoding="latin-1")
    # Exercise the exact rules-13 state codecs, including nonempty snapshots and world records.
    sections=[]
    for namespace,filename,signatures in [
        ("ChmPoolP","poolp/PoolPEconomy.cpp",("void World::Read(","void World::Write(")),
        ("ChmPoolCiv","poolciv/CivTrade.cpp",("void WriteSnapshots(","void ReadSnapshots("))]:
        source=(ROOT/"native"/filename).read_text(encoding="utf-8")
        sections.append("namespace "+namespace+" {")
        for sig in signatures:
            start=source.index(sig)
            depth=1
            end=source.index("{",start)+1
            while depth:
                depth+=(source[end]=="{")-(source[end]=="}")
                end+=1
            sections.append(source[start:end])
        sections.append("}")
    (temp/"PoolState.inc").write_text("\n".join(sections),encoding="ascii")
    unit=(staged/"CvUnit.cpp").read_text(encoding="latin-1")
    convert=unit[unit.index("void CvUnit::convert("):]
    health=convert[convert.index("setDamage(pUnit->getDamage()"):convert.index("setMoves(pUnit->getMoves())")]
    guard=next(line.strip() for line in unit.splitlines() if "restoreHealthState" in line and "ChmConcept::Shield" in line)
    capture=unit.index("// Unit somehow ended up on top of an enemy combat unit")
    retreat=unit[unit.index("if(!pNewPlot->isCity()",capture):unit.index("kPlayer.DoYieldsFromKill",capture)]
    concept=(ROOT/"native/pool/ChmConcept.cpp").read_text(encoding="utf-8")
    funcs=[]
    for sig in ("bool Window(", "bool Shield(","bool Shelters(","void IronCurtain(","static int duelTurns(","bool Duel(","void Upgrade("):
        start=concept.index(sig)
        funcs.append(concept[start:concept.index("\n}",start)+2])
    preview=(ROOT/"native/combat/CombatPreview.cpp").read_text(encoding="utf-8")
    received=preview[preview.index("    int Received("):]
    received=received[:received.index("\n    }")+6]
    (temp/"Protection.inc").write_text("namespace ChmConcept {\n"+"\n".join(funcs)+"\n}\n"+
        "static void displaceDefender(CvUnit* pLoopUnit,CvPlot* pNewPlot){\n"+
        retreat.replace("getOwner()", "1")+"pLoopUnit->kill(false,1);\n}}\n"+
        "namespace ChmCombat {\n"+received+"\n}\n"+
        "int CvUnit::setDamage(int iNewValue,int ePlayer,float,const char*,bool restoreHealthState){ int iOldValue=getDamage();\n"+
        guard+"\n damage=iNewValue;return damage-iOldValue;}\n"+
        "void CvUnit::convertWounds(CvUnit* pUnit,bool bIsUpgrade){\n"+health+"}\n",encoding="ascii")
    plot=(staged/"CvPlot.cpp").read_text(encoding="latin-1")
    start=plot.index("bool bVisbilityUpdated = false;",plot.index("CvPlot::setRevealed(TeamTypes"))
    change=plot[plot.index("if(",start):plot.index("m_bfRevealed.ToggleBit(eTeam);",start)+len("m_bfRevealed.ToggleBit(eTeam);")]
    book=plot.index("// If this plot is owned",start)
    known=plot[plot.rindex("if(",start,book):book]
    city=(staged/"CvCity.cpp").read_text(encoding="latin-1")
    start=city.index("bool CvCity::setRevealed(")
    setter=city[city.index("if(",start):city.index("\n}",start)]
    team=(staged/"CvTeam.cpp").read_text(encoding="latin-1")
    start=team.index("void CvTeam::SetHasEmbassyAtTeam(")
    redraw=next(line.strip() for line in team[start:team.index("\n}",start)].splitlines() if "ChmConcept::Has" in line)
    assert "m_abEmbassy[eIndex] = bNewValue;" in team[start:team.index(redraw,start)]
    (temp/"StagedFog.inc").write_text("void Plot::reveal(int eTeam,bool bNewValue){"+change+
        "++discoveries;}"+known+"knownOwner=true;}else knownOwner=false;}\n"+
        "bool City::reveal(int eIndex,bool bNewValue){"+setter+"}\n"+
        "void Team::refresh(Plot* pPlot,int ePlayer){"+redraw+"}",encoding="ascii")
    write_data(temp)
    for name in ("CvRandom.cpp", "CvRandom.h"):
        shutil.copyfile(sdk / project / name, temp / name)
    for name in ("CvGameCoreDLLPCH.h", "CvTreasury.h", "CvReligionClasses.h", "CvGameCoreUtils.h", "CvInfos.h", "CvVotingClasses.h", "Lua/CvLuaArgsHandle.h",
                 "Lua/CvLuaSupport.h", "CvGrandStrategyAI.h", "CvGlobals.h", "FCallStack.h", "FStlContainerSerialization.h", "LintFree.h"):
        path = temp / name
        path.parent.mkdir(exist_ok=True)
        path.write_text('#include "World.h"\n', encoding="ascii")

    compiler = build["locate"](vc, ["bin/cl.exe", "bin/x86/cl.exe"])
    kernel = build["locate"](win, ["Lib/kernel32.lib", "Lib/x86/kernel32.lib"])
    lua = sdk / "ThirdPartyLibs/Lua51"
    if not (game / "lua51_Win32.dll").is_file():
        raise SystemExit(f"Missing Firaxis Lua DLL in {game}")
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join(map(str, [compiler.parent, vc.parent / "Common7/IDE", game, env["PATH"]]))
    env["INCLUDE"] = os.pathsep.join(map(str, [vc / "include", win / "Include"]))
    env["LIB"] = os.pathsep.join(map(str, [vc / "lib", kernel.parent]))
    exe = temp / "NetworkIntegration.exe"
    sources = [ROOT / "native" / name for name in ("ChmEngine.cpp", "ChmDraft.cpp", "ai/ChmDraftAI.cpp", "effects/CHMState.cpp",
                                                    "units/CHMUnitState.cpp")] + [temp / "CvRandom.cpp", HERE / "Integration.cpp"]
    command = [compiler, "/nologo", "/MT", "/EHsc", "/W3", "/DFINAL_RELEASE", "/I"+str(HERE), "/I"+str(temp),
               "/I"+str(ROOT/"native"), "/I"+str(lua/"include"),
               "/I"+str(sdk/project/"Lua"), "/I"+str(sdk/"CvGameCoreDLLUtil/include"), *sources,
               "/Fe"+str(exe), "/link", lua/"lib/lua51_Win32.lib"]
    subprocess.run(list(map(str, command)), cwd=temp, env=env, check=True)
    subprocess.run([str(exe)], cwd=temp, env=env, check=True)
    if args.check_dev_panel:
        # Feed one actual developer save section to all three Win32 variants.
        grant_save = temp / "test-grants.bin"
        for mode, define in (("dev", "CHM_DEV_PANEL"), ("fixture", "CHM_M1_FIXTURE")):
            variant = temp / (mode + ".exe")
            args_for_mode = ["/Fe"+str(variant) if opt=="/Fe"+str(exe) else opt for opt in command]
            args_for_mode.insert(1, "/D" + define)
            subprocess.run(list(map(str, args_for_mode)), cwd=temp, env=env, check=True)
            subprocess.run([str(variant), "--dev-protocol", str(grant_save)], cwd=temp, env=env, check=True)
        subprocess.run([str(exe), "--dev-protocol", str(grant_save)], cwd=temp, env=env, check=True)
    if args.alpha_s11_saves:
        blocks = []
        for number, file in enumerate(args.alpha_s11_saves):
            source = file.read_bytes()
            for marker in re.finditer(rb"\x78[\x01\x5e\x9c\xda]", source):
                try:
                    prefix = zlib.decompressobj().decompress(source[marker.start():], 8196)
                except zlib.error:
                    continue
                if len(prefix) == 8196 and struct.unpack_from("<i", prefix)[0] == 2 and \
                        struct.unpack_from("<iii", prefix, 8) == (1, 1, 1):
                    path = temp / f"alpha-s11-{number}.bin"
                    path.write_bytes(prefix[4:])
                    blocks.append(str(path))
                    break
            else:
                raise ValueError(f"No game-version-2 S11 fixture payload found in {file}")
        subprocess.run([str(exe), "--alpha-files", *blocks], cwd=ROOT, env=env, check=True)
    if args.multiplayer_g04_save:
        source = args.multiplayer_g04_save.read_bytes()
        header = struct.pack("<ii", 3, 12) + b"0.1.0-alpha9" + struct.pack("<i", 6)
        if source.startswith(header[4:]):
            block = source  # Preserved raw CHM section from the rotating autosave.
        else:
            for marker in re.finditer(rb"\x78[\x01\x5e\x9c\xda]", source):
                try:
                    prefix = zlib.decompressobj().decompress(source[marker.start():], 8196)
                except zlib.error:
                    continue
                if prefix.startswith(header):
                    block = prefix[4:]
                    break
            else:
                raise ValueError("No alpha9 version-3 multiplayer game block in the supplied G04 save")
        g04 = temp / "mp-g04.bin"
        g04.write_bytes(block)
        subprocess.run([str(exe), "--mp-g04", str(g04)], cwd=ROOT, env=env, check=True)
    runpy.run_path(str(ROOT / "tools/ui_strings.py"))["write_ui_strings"](temp)
    runpy.run_path(str(ROOT / "native/units/preview_patch.py"))["write_combat_preview"](game, temp)
    runpy.run_path(str(ROOT / "native/cityui/income.py"))["write_income_ui"](
        game / "Assets/DLC/Expansion2/UI/InGame", temp)
    ui_modes=[{}]
    if args.eui:
        ui_modes.append({"CHM_UI_TEST_EUI":str(args.eui.resolve())})
    for overlay in ui_modes:
        for language in ("DE_DE", "ZH_HANT_HK"):
            ui_env = dict(env, CHM_UI_TEST_TEXT=str(temp), CHM_UI_TEST_CATALOG=str(temp), CHM_UI_TEST_GAME=str(game), CHM_UI_TEST_LANG=language, **overlay)
            for script in ("Observer", "ObserverData", "ObserverEvents", "ObserverAugments", "ObserverMap",
                           "CityPicker", "Director", "CleanView", "UiSmoke", "network/CombatPreview", "CityYieldTooltip", "TollIncome", "TechHelp", "TechButtons"):
                subprocess.run([str(exe), f"tests/{script}.lua"], cwd=ROOT, env=ui_env, check=True)
            if args.check_dev_panel:
                subprocess.run([str(exe), "tests/UiSmoke.lua"], cwd=ROOT,
                               env=dict(ui_env, CHM_UI_TEST_DEV="1"), check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, default=build["DEFAULT_SDK"])
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--eui",type=Path,help="also run the UI using this installed UI_bc1 directory")
    parser.add_argument("--check-dev-panel", action="store_true",
                        help="Also compile and compare developer, fixture and normal grant/saves")
    parser.add_argument("--vc", type=Path, required=True)
    parser.add_argument("--windows-sdk", type=Path, required=True)
    parser.add_argument("--alpha-s11-saves", type=Path, nargs=2, metavar=("PENDING", "LOCKED"),
                        help="Also cold-read the original two alpha5 Firaxis S11 fixture saves")
    parser.add_argument("--multiplayer-g04-save", type=Path,
                        help="Replay seat 1's G04 pick from the alpha9 multiplayer autosave or its extracted CHM block")
    with tempfile.TemporaryDirectory(prefix="chm-network-test-") as work:
        run(parser.parse_args(), Path(work))
