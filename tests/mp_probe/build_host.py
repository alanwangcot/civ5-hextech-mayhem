# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Build the separate, local civ5-headless movement test host."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

PIN = "35f44e758de7609622d578d76e48e3e40db138ee"


def replace(path, old, new):
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise ValueError(f"Expected {old[:60]} once in {path}. Use civ5-headless {PIN}.")
    path.write_text(text.replace(old, new), encoding="utf-8")


def more_humans(host):
    # The resolved spec already supports taken slots. Upstream configures
    # only the local player, leaving all further slots on AI difficulty.
    setup = host / "setup/HHNewGame.cpp"
    start = 'HH_STEP("setGameType(GAME_SINGLE_PLAYER, GAME_NEW)", pg->setGameType(GAME_SINGLE_PLAYER, GAME_NEW));'
    replace(setup, start, '''if (kSpec["slots"].At(1)["status"].AsString() == "taken")
        HH_STEP("setGameType(GAME_NETWORK_MULTIPLAYER, GAME_NEW)", pg->setGameType(GAME_NETWORK_MULTIPLAYER, GAME_NEW));
    else
        ''' + start)
    assigned = "HH_STEP(HHFormat(\"setSlotStatus(%d, %s)\", (int)p, szStatus), pg->setSlotStatus(p, eStatus));"
    replace(setup, assigned, assigned + '''
        if (p != (PlayerTypes)0 && eStatus == SS_TAKEN) {
            HandicapTypes level = (HandicapTypes)kSpec["difficulty"]["id"].AsInt();
            HH_STEP(HHFormat("setHandicap(%d, %d)", (int)p, (int)level), pg->setHandicap(p, level));
            if (kIf.pPreGame2) HH_STEP(HHFormat("VerifyHandicap(%d)", (int)p), kIf.pPreGame2->VerifyHandicap(p));
        }''')
    reset = r'HH_STEP("SetGameOption(\"GAMEOPTION_SIMULTANEOUS_TURNS\", 0)", pg->SetGameOption("GAMEOPTION_SIMULTANEOUS_TURNS", 0));'
    replace(setup, reset, 'if (bLoaded || pg->gameType() != GAME_NETWORK_MULTIPLAYER) ' + reset)


def slot_setter(host):
    # Civ V's scripts can change a slot. A test uses it to pretend to be an observer.
    lua = host / "lua/HHLuaGlobals.cpp"
    read = "HH_PREGAME_INT1(PGGetSlotStatus, p->slotStatus(e))"
    replace(lua, read, read + """
	int PGSetSlotStatus(lua_State* L) { GetPreGame(L)->setSlotStatus(ArgPlayer(L), (SlotStatus)luaL_checkint(L, 2)); return 0; }""")
    entry = '{ "GetSlotStatus", PGGetSlotStatus },'
    replace(lua, entry, entry + '\n\t\t{ "SetSlotStatus", PGSetSlotStatus },')


def menu_probe(host):
    # The host has no retail browser. Expose the same type, mod and DLL checks
    # its loader already makes before it reads the pregame and compressed body.
    save = host / "setup/HHSaveGame.cpp"
    text = save.read_text(encoding="utf-8")
    block = text[text.index("\t// The save must fit"):text.index("\tif(h.gameVersion != kGameVersion)")]
    check = "bool HHCheckSaveHeader(HHLoadRecord& record, HHNewGameInterfaces& kIf, HHNewGameResult& kResult)"
    load = "bool HHLoadSavedGame(const std::string& strPath, HHNewGameInterfaces& kIf, HHNewGameResult& kResult)"
    replace(save.with_suffix(".h"), load + ";", check + ";\n" + load + ";")
    replace(save, block, "\tif(!HHCheckSaveHeader(s_load, kIf, kResult)) return false;\n")
    replace(save, load, check + "\n{\n\tHHSaveHeader& h = record.header;\n" +
            block.replace("s_load.warnings", "record.warnings") + "\treturn true;\n}\n\n" + load)
    # A menu test has no --load argument. Only its local load event supplies a path.
    main = host / "driver/HHMain.cpp"
    shutil.copyfile(Path(__file__).with_name("JoinProbe.inl"), main.with_name("JoinProbe.inl"))
    replace(main, "#include <psapi.h>", '#include <psapi.h>\n#include "JoinProbe.inl"')
    replace(main, 'if(o.command == "loadgame" && o.loadPath.empty())',
            'if(o.command == "loadgame" && o.loadPath.empty() && !(getenv("CHM_TEST_PEER") && getenv("CHM_TEST_MENU")))')
    replace(main, "if(bLoadGame)\n\t\t{\n\t\t\tHHSaveHeader", "if(bLoadGame && !o.loadPath.empty())\n\t\t{\n\t\t\tHHSaveHeader")
    replace(main, "bStarted = HHLoadSavedGame", "bStarted = ProbeChooseGame(nif, ng) && HHLoadSavedGame")
    # The pinned host normally scans only one directory under Assets/DLC.
    # EUI keeps its Expansion2 manifest one level deeper.
    vfs = host / "setup/HHVfs.cpp"
    anchor = "std::sort(folders.begin(), folders.end());"
    replace(vfs, anchor, 'if(getenv("CHM_TEST_MENU") && IsDirectory(dlcRoot + L"\\\\UI_bc1\\\\zEUI"))\n'
            '\t\tfolders.push_back(L"UI_bc1\\\\zEUI");\n\t' + anchor)


def patch(host):
    # The pinned host's SDK targets a 64-bit seed extension. The unmodified
    # BNW interface our DLL implements returns a 32-bit Windows unsigned long.
    replace(host.parent / "sdk/CvGameCoreDLLUtil/include/CvDllInterfaces.h",
            "unsigned long long DLLCALL GetSeed() const", "unsigned long DLLCALL GetSeed() const")
    services = host / "engine/HHEngineServices.h"
    declaration = "bool HasReceivedTurnComplete(PlayerTypes ePlayer);"
    source = services.with_suffix(".cpp")
    # Make the SDK's real selection path observable. The stock host drops
    # sendPushMission in a stub even when the selected unit is valid.
    mission = "sendPushMission(int unit, MissionTypes mission, int x, int y, int flags, bool shift)"
    replace(services, "CITY_DO_TASK, MOVE_GREAT_WORKS", "CITY_DO_TASK, MOVE_GREAT_WORKS, PUSH_MISSION")
    case = "case HHNetMessage::MOVE_GREAT_WORKS:"
    replace(source, case, "case HHNetMessage::PUSH_MISSION: pHandler->ResponsePushMission("
            "(PlayerTypes)a[0], a[1], (MissionTypes)a[2], a[3], a[4], a[5], a[6] != 0); break;\n\t\t" + case)
    # Record the actual unit and city deltas delivered by the gameplay DLL.
    signature = ("void sendUnitSyncCheck(PlayerTypes player, int id, FMemoryStream& stream, "
                 "const std::vector<std::pair<std::string, std::string> >&) const")
    replace(services, declaration, declaration + "\n\tvoid sendTurnComplete();\n\tbool sendTurnUnready();" +
            "\n\tvoid sendAutoMoves();\n\tint ProbeAutoRequests() const;\n\tint ProbeUnready(bool afterBarrier) const;" +
            "\n\tvoid ProbeTurnComplete(PlayerTypes id);\n\tbool ProbeTurnReopen(PlayerTypes id);" +
            "\n\tbool ProbeTurnAllComplete(unsigned living);\n\tint ProbeTurnSends() const;" +
            "\n\tbool HasReceivedTurnAllComplete(PlayerTypes id);" +
            "\n\tbool HasSentTurnComplete();\n\tbool HasReceivedTurnAllCompleteFromAllPlayers();" +
            "\n\tvoid " + mission + ";\n\tint ProbeNativeSends() const;" +
            "\n\t" + signature + ";\n\t" + signature.replace("Unit", "City") + ";")
    callback = signature.replace("void send", "void HHEngineUtility::send") + """
{
    HH_IMPL_CALL("ICvEngineUtility1::sendUnitSyncCheck");
    std::string bytes(stream.GetEOF(), char(0));
    stream.Rewind();
    if (!bytes.empty() && stream.ReadIt((uint)bytes.size(), &bytes[0]) != bytes.size()) {
        HHLogError("Cannot read unit delta");
        return;
    }
    HHWriteTextFile(HHGetPaths().run + HHFormat("unit-%d-%d.bin", (int)player, id), bytes);
}
"""
    callback += callback.replace("Unit", "City").replace("unit", "city")
    callback += """
static int probeMissionCount = 0;
int HHEngineUtility::ProbeNativeSends() const { return probeMissionCount; }
void HHEngineUtility::""" + mission + """
{
    ++probeMissionCount;
    Queue(HHNetMessage::PUSH_MISSION, "PushMission", ActivePlayer(), unit, mission, x, y, flags, shift);
}
"""
    # The ordinary popup sends a native order. Only the referee's receipt may enqueue it.
    order = "sendPushOrder(int city, OrderTypes kind, int item, bool alt, bool shift, bool ctrl)"
    replace(services, declaration, declaration + "\n\tvoid " + order + ";\n\tconst int* ProbeCityOrder() const;")
    callback += """
static int probeCityOrder[8];
const int* HHEngineUtility::ProbeCityOrder() const { return probeCityOrder; }
void HHEngineUtility::""" + order + """
{
    ++probeCityOrder[0];
    probeCityOrder[1] = ActivePlayer();
    probeCityOrder[2] = city;
    probeCityOrder[3] = kind;
    probeCityOrder[4] = item;
    probeCityOrder[5] = alt;
    probeCityOrder[6] = shift;
    probeCityOrder[7] = ctrl;
}
"""
    include = '#include "engine/HHEngineServices.h"'
    replace(source, include, include + '\n#include <FireWorks/FMemoryStream.h>\n#include "setup/HHJson.h"')
    # Only the referee owns AI sync messages in a match.
    probe_host = 'HH_IMPL_CALL("ICvEngineUtility1::IsHost");'
    replace(source, probe_host + '\n\treturn true;', probe_host + '\n\tconst char* seat = getenv("CHM_TEST_SEAT");'
            '\n\treturn !seat || !strcmp(seat, "server");')
    publish = "void HHEngineUtility::PublishNewGameTurn(int) {"
    replace(source, publish, callback + "\nstatic int probeTurnSends, probeAutoRequests, probeUnready[2];\n" +
            "static unsigned probeCompleted; // One bit per seat\nstatic bool probeAllComplete;\n" +
            publish + " probeCompleted = 0; probeAllComplete = false;")
    # HumanTurnFrame calls the DLL's UpdateTestEndTurn. Remember its actual
    # button state instead of the pinned host's always-false UI stub.
    replace(services, "bool isFocused();", """bool isFocused();
    bool IsMPAutoEndTurnEnabled() { return getenv("CHM_TEST_AUTO_END_TURN") != NULL; }
    bool isHasMovedUnit() {
        const char* mode = getenv("CHM_TEST_AUTO_END_TURN");
        return mode && !strcmp(mode, "moved");
    }
    bool canEndTurn() const { return m_bCanEndTurn; }
    void setCanEndTurn(bool value) { m_bCanEndTurn = value; }""")
    replace(services, "bool m_bActivePlayerTurnStart;", "bool m_bActivePlayerTurnStart, m_bCanEndTurn;")
    replace(source, "m_bActivePlayerTurnStart(false),", "m_bActivePlayerTurnStart(false), m_bCanEndTurn(false),")
    # Notification lookup IDs are local to each player. The SDK broadcasts
    # additions for the active seat, but dismissals for every human.
    replace(source, "void HHUserInterface::RemoveNotification(int iID, PlayerTypes)",
            "void HHUserInterface::RemoveNotification(int iID, PlayerTypes player)")
    replace(source, "m_shownNotifications.erase(iID);",
            "std::map<int, PlayerTypes>::iterator it = m_shownNotifications.find(iID);\n"
            "\tif (it != m_shownNotifications.end() && it->second == player) m_shownNotifications.erase(it);")
    # In simultaneous turns the AI deactivates one update before the next
    # human phase starts. The single-player host would skip that phase.
    replace(source, 'HH_IMPL_CALL("ICvEngineUtility1::CanAdvanceTurn"); return true;',
            'HH_IMPL_CALL("ICvEngineUtility1::CanAdvanceTurn"); '
            'return !getenv("CHM_TEST_SEAT") || HasReceivedTurnAllCompleteFromAllPlayers();')
    # Upstream AI autoplay never ends a human turn. Return that message to the DLL.
    replace(source, 'bool HHEngineUtility::HasReceivedTurnComplete(PlayerTypes) { HH_IMPL_CALL("ICvEngineUtility1::HasReceivedTurnComplete"); return false; }',
            """bool HHEngineUtility::HasReceivedTurnComplete(PlayerTypes id)
{ return id >= 0 && id < 8 && (probeCompleted & (1u << id)) != 0; }
bool HHEngineUtility::HasSentTurnComplete() { return HasReceivedTurnComplete(ActivePlayer()); }
bool HHEngineUtility::HasReceivedTurnAllComplete(PlayerTypes id)
{ return probeAllComplete && HasReceivedTurnComplete(id); }
bool HHEngineUtility::HasReceivedTurnAllCompleteFromAllPlayers()
{ return probeAllComplete; }
void HHEngineUtility::ProbeTurnComplete(PlayerTypes id)
{ if (id >= 0 && id < 8) probeCompleted |= 1u << id; }
bool HHEngineUtility::ProbeTurnReopen(PlayerTypes id) {
    if (probeAllComplete || !HasReceivedTurnComplete(id)) return false;
    probeCompleted &= ~(1u << id);
    return true;
}
bool HHEngineUtility::ProbeTurnAllComplete(unsigned living) {
    if (!living || (probeCompleted & living) != living || probeAllComplete) return false;
    probeAllComplete = true;
    return true;
}
int HHEngineUtility::ProbeTurnSends() const { return probeTurnSends; }
int HHEngineUtility::ProbeAutoRequests() const { return probeAutoRequests; }
int HHEngineUtility::ProbeUnready(bool afterBarrier) const { return probeUnready[afterBarrier]; }
void HHEngineUtility::sendAutoMoves() {
    ++probeAutoRequests;
    HHStubEngineUtility::sendAutoMoves();
}
void HHEngineUtility::sendTurnComplete() {
    ++probeTurnSends;
    ProbeTurnComplete(ActivePlayer());
}
bool HHEngineUtility::sendTurnUnready() {
    ++probeUnready[probeAllComplete];
    PlayerTypes id = ActivePlayer();
    if (id >= 0 && id < 8) {
        probeCompleted &= ~(1u << id);
        probeAllComplete = false;
    }
    return true;
}""")
    shutil.copyfile(Path(__file__).with_name("Probe.inl"), host / "setup/Probe.inl")
    # A checkpoint written by a multiplayer probe keeps its original game type.
    replace(host / "setup/HHSaveGame.cpp", "if(h.gameType != GAME_SINGLE_PLAYER)",
            'if(h.gameType != GAME_SINGLE_PLAYER && !(h.gameType == GAME_NETWORK_MULTIPLAYER && '
            'getenv("CHM_TEST_PEER") && getenv("CHM_TEST_MP")))')
    more_humans(host)
    menu_probe(host)
    slot_setter(host)
    run = "bool HHRunAutoplay(HHNewGameInterfaces& kIf, HHNewGameResult& kResult, int nTurns, int nIdleUpdates)\n{"
    replace(host / "setup/HHNewGame.cpp", run, '#include "Probe.inl"\n\n' + run +
            '\n\tif (getenv("CHM_TEST_PEER")) return ProbeRun(kIf, kResult);')

    # native/engineering/patch_hooks.py exposes 638 extra Canal graphics IDs to the engine.
    main = host / "driver/HHMain.cpp"
    replace(main, "const bool bMatch = bExact || r.dll == dbs.IdRange(c.szTable);",
            """const bool chmArt = strcmp(c.szTable, "Improvements") == 0 &&
                pContext->GetInfoTypeForString("IMPROVEMENT_CHM_CANAL", true) >= 0 &&
                r.dll == dbs.IdRange(c.szTable) + 64*3*3 - 1 + 63;
            const bool bMatch = chmArt || bExact || r.dll == dbs.IdRange(c.szTable);""")
    replace(main, 'bExact ? "" : bMatch ?', 'bExact ? "" : chmArt ? "(638 Canal graphics IDs)" : bMatch ?')


def stage(game, cache, output):
    # Leave the real game and profile alone. The test only needs the stock Lua VFS and runtime.
    copy = output / "game"
    copy.mkdir(exist_ok=True)
    for directory, subdirs, files in os.walk(game / "Assets"):
        root = Path(directory)
        if root == game / "Assets/DLC":
            subdirs[:] = [d for d in subdirs if d.startswith("DLC_") or d in ("Shared", "Tablet", "Expansion", "Expansion2")]
        for name in files:
            if Path(name).suffix.lower() in (".lua", ".civ5pkg") or name == "CvGameCore_Expansion2.dll":
                target = copy / root.relative_to(game) / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / name, target)
    for name in ("CvGameDatabaseWin32Final Release.dll", "CvLocalizationWin32Final Release.dll",
                 "lua51_Win32.dll", "zlib1.dll", "Locale/icudt44l.dat"):
        (copy / name).parent.mkdir(exist_ok=True)
        shutil.copyfile(game / name, copy / name)
    for name in ("Civ5DebugDatabase.db", "Localization-Merged.db"):
        shutil.copyfile(cache / name, output / name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, help=f"Local checkout of ruskyandrei/civ5-headless at {PIN}")
    for option in ("toolchain", "game", "output", "cache"):
        p.add_argument("--" + option, type=Path, required=True)
    args = p.parse_args()
    source, work = args.source.resolve(), args.output.resolve()
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip() != PIN:
        p.error("Expected civ5-headless " + PIN)
    work.mkdir(parents=True, exist_ok=True)
    dest = work / "host"
    dest.mkdir()
    for folder in ("host", "tools", "profiles", "sdk", "python"):
        shutil.copytree(source / folder, dest / folder)
    shutil.copyfile(source / "LICENSE", dest / "LICENSE")
    patch(dest / "host")
    stage(args.game.resolve(), args.cache.resolve(), work)
    # Accept the existing CHM VC9 Express + Windows SDK v6.0A layout.
    toolchain = args.toolchain.resolve()
    if (toolchain / "Microsoft Visual Studio 9.0").is_dir():
        toolchain /= "Microsoft Visual Studio 9.0"
        replace(dest / "tools/toolchain.py", "sdks = list(_windows_sdk_dirs())",
                "sdks = [root.parent / 'Microsoft SDKs/Windows/v6.0A']")
    subprocess.run([sys.executable, "-B", dest / "tools/build_host.py", "--toolchain", toolchain],
                   cwd=dest, check=True, env=dict(os.environ, TEMP=str(work), TMP=str(work)))


if __name__ == "__main__":
    main()
