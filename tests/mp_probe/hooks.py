"""Add the multiplayer experiments only to the separate --mp-probe SDK copy."""
import json
from pathlib import Path
import runpy
import shutil


def build_live_view(here, stage):
    # Embed only the named helpers. No command parser or fault injection
    # is available to the live socket, and the client needs no probe script.
    def helper(file, name):
        source = (here / file).read_text(encoding="utf-8")
        start = source.index("local function " + name + "(")
        return source[start:source.index("\nend\n", start) + 5]

    view = ("local nonce, seed, kind, turn, seat, id, a, b, observed, expected, health = ...\n"
            "local function ProbeSeed() return seed end\n"
            + helper("peer.lua", "state")
            + helper("duel.lua", "gameResult") + helper("duel.lua", "view")
            + helper("peer.lua", "repairMoves")
            + helper("duel.lua", "repairHealth")
            + """if kind == -7 then repairMoves(turn, seat, id, a, b, observed, expected)
elseif kind == -9 or kind == -10 then
    repairHealth(turn, seat, id, a, b, observed, expected, kind == -10, health)
end
return '{"nonce":' .. nonce .. ',"view":' .. view(state) .. '}'""")
    literals = (json.dumps(line) for line in view.splitlines(True))
    (stage / "ViewLua.inl").write_text("\n".join(literals), encoding="ascii")
    for name in ("LiveView.inl", "LiveDispatch.inl", "ServerStatus.inl", "ServerChat.inl"):
        shutil.copyfile(here / name, stage / name)


def _build_engine(edit, here, stage, project_file):
    # CHM sources are copied after apply(). Build a private translation unit
    # for the ordinary CHM commands, leaving native/ChmEngine.cpp alone.
    engine = (here.parents[1] / "native/ChmEngine.cpp").read_bytes()
    send = b"        gDLL->sendMoveGreatWorks(player, a, b, c, d, 0, command);"
    if engine.count(send) != 1:
        raise ValueError("Expected one CHM sendCommand hook")
    engine = engine.replace(b'#include "ChmEngine.h"', b'#include "ChmEngine.h"\n#include "MissionGate.h"')
    engine = engine.replace(b'#include "ChmEngine.h"', b'#include "ChmEngine.h"\n#include "TurnGate.h"')
    engine = engine.replace(b'#include "ChmEngine.h"', b'#include "ChmEngine.h"\n#include "BoundSeat.h"')
    engine = engine.replace(b'#include "ChmEngine.h"', b'#include "ChmEngine.h"\n#include "Regency.h"')
    # A removed player's cards are drafted and used like any computer player's.
    human = b"!(humanSeats_ & (1 << seat)) && !GET_PLAYER"
    if engine.count(human) != 1:
        raise ValueError("Expected one computer seat test")
    engine = engine.replace(human, b"(Regency::removed(seat) || !(humanSeats_ & (1 << seat))) && !GET_PLAYER")
    engine = engine.replace(b"!gDLL->HasSentTurnComplete()", b"((!TurnGate::localDone() || TurnGate::reopens()) && !BoundSeat::waiting())")
    # In a match these clicks are the administrator's, from the copy that watches a tournament match.
    for old, new in ((b"lua_pushboolean(L,chm::developerBuild());", b"lua_pushboolean(L,chm::developerBuild() || BoundSeat::tools());"),
                     (b"        if (!chm::developerBuild() || !game.isFinalInitialized()",
                      b"        if (BoundSeat::active()) return MissionGate::sendTool(command == RevokeCard, card, round, seat);\n"
                      b"        if (!chm::developerBuild() || !game.isFinalInitialized()")):
        if engine.count(old) != 1:
            raise ValueError("Expected one developer check")
        engine = engine.replace(old, new)
    engine = engine.replace(send, b"""        bool queued = false;
        if ((command == PickCard || command == RerollSlot || command == UseCard) &&
            MissionGate::holdChm(player, command, a, b, c, d, queued)) return queued;
""" + send)
    (stage / "ProbeChmEngine.cpp").write_bytes(engine)
    edit(project_file, '<ClCompile Include="ChmEngine.cpp" />', '<ClCompile Include="ProbeChmEngine.cpp" />')


def _introduce_players(edit):
    """Without the World Congress its founding still makes every player known to the others, once."""
    off = "if (!GC.getGame().isOption(GAMEOPTION_NO_LEAGUES))"
    edit.within("CvVotingClasses.cpp", "void CvGameLeagues::DoTurn()", off, """const bool congress = !GC.getGame().isOption(GAMEOPTION_NO_LEAGUES);
	if (congress || !m_iNumLeaguesEverFounded)""")
    edit.within("CvVotingClasses.cpp", "void CvGameLeagues::DoTurn()", "GC.getGame().DoUpdateDiploVictory();",
                "if (congress) GC.getGame().DoUpdateDiploVictory();")
    found = "void CvGameLeagues::FoundLeague(PlayerTypes eFounder)"
    edit.within("CvVotingClasses.cpp", found, off + "\n", "")
    # Joining is what introduces a member. This league is never kept.
    edit.within("CvVotingClasses.cpp", found, "// Optional: Set initial host",
                "if (GC.getGame().isOption(GAMEOPTION_NO_LEAGUES)) return;\n\t\t\t// Optional: Set initial host")


def _take_turns(edit):
    """The seats act in a new order each turn: AI players, automated units, then cities, research and spies as a turn opens."""
    moves = "void CvGame::updateMoves()"
    seat, drawn = "GET_PLAYER((PlayerTypes)iI);", "GET_PLAYER((PlayerTypes)BoundSeat::inTurn(iI));"
    push, whose = "push_back(static_cast<PlayerTypes>(iI));", "push_back(player.GetID());"
    for old in (seat + "\n\t\tif(player.isAlive() && player.isTurnActive() && !player.isHuman())\n\t\t{\n\t\t\tplayersToProcess." + push,
                seat + "\n\n\t\t\t\tplayer.checkInitialTurnAIProcessed();\n\t\t\t\tif(player.isTurnActive() && player.isHuman())\n"
                "\t\t\t\t{\n\t\t\t\t\tplayersToProcess." + push,
                seat + "\n\t\t\t\tif(!player.isTurnActive() && player.isHuman() && player.isAlive() && player.isSimultaneousTurns())"):
        edit.within("CvGame.cpp", moves, old, old.replace(seat, drawn).replace(push, whose))


def _hand_over_seats(edit, here, cards):
    """Civ V plays an absent player's seat through its ordinary AI."""
    include = '#include "CvGameCoreDLLPCH.h"'
    edit("CvGame.h", "class CvGame\n{\n", "struct Regency;\nclass CvGame\n{\n\tfriend struct Regency;\n")
    bonuses = runpy.run_path(str(here.parents[1] / "native/pool/patch_hooks.py"))["AI_BONUSES"]
    for source in [name for name, _, _ in bonuses] + ["CvDiplomacyAI.cpp", "CvGame.cpp"]:
        edit(source, include, include + '\n#include "Regency.h"')
    human = "CvPreGame::isHuman(GetID())"
    edit.within("CvPlayer.cpp", "bool CvPlayer::isHuman() const", human, "!Regency::active(GetID()) && " + human)
    level = "return CvPreGame::handicap(GetID());"
    edit.within("CvPlayer.cpp", "HandicapTypes CvPlayer::getHandicapType() const", level,
                'if (Regency::active(GetID())) return (HandicapTypes)GC.getInfoTypeForString("HANDICAP_DEITY");\n\t' + level)
    for source, owner, modifiers in bonuses:
        for name, count in modifiers.items():
            stock = f"ChmConcept::AIHandicap({owner})" if cards else "GC.getGame().getHandicapInfo()"
            edit(source, f"{stock}.getAI{name}()", f"Regency::handicap({owner}).getAI{name}()", count)
    # Deals and wars between people wait for the people. Only a removed
    # player's AI joins the war against the other side.
    turn = "void CvDiplomacyAI::DoTurn(PlayerTypes eTargetPlayer)"
    edit.within("CvDiplomacyAI.cpp", turn, "\t\tMakeWar();\n", "\t\tRegency::fight(GetPlayer()->GetID());\n\t\tMakeWar();\n")
    edit.within("CvDiplomacyAI.cpp", turn, "\t\tDoContactMajorCivs();\n",
                "\t\tif (!Regency::active(GetPlayer()->GetID())) DoContactMajorCivs();\n")
    war = "void CvDiplomacyAI::DoMakeWarOnPlayer(PlayerTypes eTargetPlayer)\n{\n"
    edit("CvDiplomacyAI.cpp", war, war + "\tif (Regency::holdsPeace(GetPlayer()->GetID(), eTargetPlayer)) return;\n")
    # This AI's own pledges, tribute and buyouts would come back as network
    # orders, which a player's game refuses. Every copy carries them out here.
    for name, actor, call in (("PledgeProtection", "eMajor", "DoChangeProtectionFromMajor(eMajor, bProtect, bPledgeNowBroken)"),
                              ("BullyGold", "eBully", "DoMajorBullyGold(eBully, iGold)"),
                              ("BullyUnit", "eBully", "DoMajorBullyUnit(eBully, eUnitType)"),
                              ("Buyout", "eMajor", "DoBuyout(eMajor)")):
        edit.within("CvGame.cpp", f"void CvGame::DoMinor{name}(", f"\tgDLL->sendMinor{name}(",
                    f"\tif (Regency::active({actor})) GET_PLAYER(eMinor).GetMinorCivAI()->{call};\n\telse gDLL->sendMinor{name}(")


def apply(edit, stage, project_file, cards=True):
    """cards=False patches the stock SDK for a plain match, without any CHM hook in place."""
    here = Path(__file__).resolve().parent
    build_live_view(here, stage)
    include = '#include "CvGameCoreDLLPCH.h"'
    edit("CvRandom.cpp", include, include + '\n#include "MissionGate.h"')
    anchor = "unsigned short CvRandom::get(unsigned short usNum, const char* pszLog)\n{"
    edit("CvRandom.cpp", anchor, anchor + "\n\tif (m_bSynchronous) MissionGate::beforeDraw(*this);")
    # SQLite Random() is independent in each process. For the popup preview,
    # the actual award and journal replay, sample the same legal artifact list
    # with a separate per-site RNG without advancing the game RNG.
    edit("CvCultureClasses.cpp", include, include + '\n#include "MissionGate.h"\n#include "CvPreGame.h"')
    artifact = "GreatWorkType CultureHelpers::GetArtifact(CvPlot *pPlot)"
    edit.within("CvCultureClasses.cpp", artifact, "const char* szSql =",
                "const bool shared = MissionGate::stableArtifacts();\n\tstd::string szSql =")
    edit.within("CvCultureClasses.cpp", artifact, '"order by Random() limit 1;";',
                ';\n\tszSql += shared ? "order by gw.ID;" : "order by Random() limit 1;";')
    edit.within("CvCultureClasses.cpp", artifact, "db->Execute(kQuery, szSql)", "db->Execute(kQuery, szSql.c_str())")
    edit.within("CvCultureClasses.cpp", artifact, "if(kQuery.Step())", """if(shared)
        {
            std::vector<int> works;
            while (kQuery.Step()) works.push_back(kQuery.GetInt(0));
            if (works.empty()) return NO_GREAT_WORK;
            CvRandom draw;
            draw.init(CvPreGame::mapRandomSeed() + pPlot->GetPlotIndex());
            return (GreatWorkType)works[draw.get((unsigned short)works.size())];
        }
        else if(kQuery.Step())""")
    # A new zone for the computer's units kept whatever was in memory here, so
    # ships joined the attack on a barbarian camp in one game but not another.
    edit("CvTacticalAI.h", "\t\tm_eTargetType = AI_TACTICAL_TARGET_NONE;\n\t\tm_iLastTurn = 0;\n",
         "\t\tm_eTargetType = AI_TACTICAL_TARGET_NONE;\n\t\tm_iLastTurn = 0;\n\t\tm_bIsNavalInvasion = false;\n")
    # Civ V never builds this map for the barbarians. Without computer players
    # they used what was left of the last player's, and nothing after a load.
    refresh = "void CvTacticalAnalysisMap::RefreshDataForNextPlayer(CvPlayer* pPlayer"
    edit("CvTacticalAnalysisMap.h", "void RefreshDataForNextPlayer(CvPlayer* pPlayer);",
         "void RefreshDataForNextPlayer(CvPlayer* pPlayer, bool bAgain = false);")
    edit("CvTacticalAnalysisMap.cpp", refresh + ")", refresh + ", bool bAgain)")
    edit.within("CvTacticalAnalysisMap.cpp", refresh, "if(pPlayer != m_pPlayer ||", "if(bAgain || pPlayer != m_pPlayer ||")
    edit.within("CvTacticalAnalysisMap.cpp", refresh, "\t\t\tm_pPlayer = pPlayer;", """\t\t\tif(pPlayer->isBarbarian() && m_iTurnBuilt < GC.getGame().getGameTurn())
			{
				for(int iI = 0; iI < m_iNumPlots; iI++) m_pPlots[iI].Clear();
				m_DominanceZones.clear();
				m_EnemyUnits.clear();
			}
			m_pPlayer = pPlayer;""")
    # The computer players look at last turn's decisions. Civ V left them out of
    # the save, so they played on differently in the game of a player who rejoined.
    # Keep the original single-player layout. A server also writes per-seat
    # copies while the game type is temporarily single-player, so check its role.
    for source, cls in (("CvTacticalAI", "CvTacticalAI"), ("CvMilitaryAI", "CvMilitaryAI"),
                        ("CvAIOperation", "CvAINavalEscortedOperation")):
        edit(source + ".cpp", include, include + '\n#include "MissionGate.h"')
        edit.within(source + ".cpp", f"void {cls}::Write(", "uint uiVersion = 1;",
                    "uint uiVersion = (GC.getGame().isNetworkMultiPlayer() || MissionGate::isReferee()) ? 2 : 1;")
    edit.within("CvTacticalAI.cpp", "void CvTacticalAI::Write(", "\tkStream << m_TempZones;", """\tkStream << m_TempZones;
	if(uiVersion >= 2)
	{
		kStream << (int)m_Postures.size();
		for(unsigned int i = 0; i < m_Postures.size(); i++)
		{
			kStream << (int)m_Postures[i].GetPlayer();
			kStream << m_Postures[i].IsWater();
			kStream << m_Postures[i].GetCityID();
			kStream << (int)m_Postures[i].GetPosture();
		}
	}""")
    edit.within("CvTacticalAI.cpp", "void CvTacticalAI::Read(", "\tkStream >> m_TempZones;", """\tkStream >> m_TempZones;
	m_Postures.clear();
	int iPostures = 0;
	if(uiVersion >= 2) kStream >> iPostures;
	for(int i = 0; i < iPostures; i++)
	{
		int iPlayer, iCity, iPosture;
		bool bWater;
		kStream >> iPlayer;
		kStream >> bWater;
		kStream >> iCity;
		kStream >> iPosture;
		m_Postures.push_back(CvTacticalPosture((PlayerTypes)iPlayer, bWater, iCity, (AITacticalPosture)iPosture));
	}""")
    edit.within("CvMilitaryAI.cpp", "void CvMilitaryAI::Write(", "\tkStream << m_iTotalThreatWeight;",
                "\tif(uiVersion >= 2) kStream << m_iNumAirUnits;\n\tkStream << m_iTotalThreatWeight;")
    edit.within("CvMilitaryAI.cpp", "void CvMilitaryAI::Read(", "\tkStream >> m_iTotalThreatWeight;",
                "\tif(uiVersion >= 2) kStream >> m_iNumAirUnits;\n\tkStream >> m_iTotalThreatWeight;")
    # A settlement across the sea forgot which land its settler came from, so
    # after a load that player no longer bought the last unit it needs.
    edit.within("CvAIOperation.cpp", "void CvAINavalEscortedOperation::Write(", "\tkStream << m_eCivilianType;",
                "\tkStream << m_eCivilianType;\n\tif(uiVersion >= 2) kStream << m_iInitialAreaID;")
    edit.within("CvAIOperation.cpp", "void CvAINavalEscortedOperation::Read(", "\tkStream >> m_eCivilianType;",
                "\tkStream >> m_eCivilianType;\n\tif(uiVersion >= 2) kStream >> m_iInitialAreaID;")
    # Civ V ends the turn of a stuck computer unit some frames after the last
    # move of its player. A player's game shows far more frames in a turn than
    # the server, so count from the start of this turn.
    edit.within("CvPlayer.cpp", "void CvPlayer::setTurnActive(bool bNewValue, bool bDoTurn)", "\t\t\tDoUnitAttrition();",
                "\t\t\tSetLastSliceMoved(kGame.getTurnSlice());\n\t\t\tDoUnitAttrition();")
    # The UI rounds costs up. Share the exact completion threshold from
    # the CHM-patched setter, including each player's city modifiers.
    setter = "void SetResearchProgressTimes100(TechTypes eIndex, int iNewValue, PlayerTypes ePlayer);"
    edit("CvTechClasses.h", setter, setter + "\n\tint GetResearchCostTimes100(TechTypes eIndex, PlayerTypes ePlayer) const;")

    def share_research_cost(text):
        method = text.index("void CvTeamTechs::SetResearchProgressTimes100(")
        start = text.index("\t\tint iResearchCost = GetResearchCost(eIndex) * 100;", method)
        end = text.index("\t\tint iOverflow = iResearchProgress - iResearchCost;", start)
        calculation = text[start:end].rstrip()
        helper = ("int CvTeamTechs::GetResearchCostTimes100(TechTypes eIndex, PlayerTypes ePlayer) const\n{\n"
                  + calculation + "\n\treturn iResearchCost;\n}\n\n")
        return (text[:method] + helper + text[method:start]
                + "\t\tint iResearchCost = GetResearchCostTimes100(eIndex, ePlayer);\n" + text[end:])

    edit.transform("CvTechClasses.cpp", share_research_cost)
    # In this private DLL alone, restore the stored value without the normal
    # XP popup, promotion handling or another combat award.
    setter = "void setExperience(int iNewValue, int iMax = -1);"
    edit("CvUnit.h", setter, setter + "\n\tvoid ChmRestoreExperience(int value) { m_iExperience = value; }")
    # A correction can cross a percentage threshold without earning any
    # production. Keep the normal setters and UI updates, skip only the alert.
    for kind, early in (("Project", "EarlyManhattan"), ("Unit", "EarlyBomb")):
        signature = f"set{kind}ProductionTimes100({kind}Types eIndex, int iNewValue"
        edit("CvCity.h", signature + ");", signature + ", bool announce = true);")
        edit("CvCity.cpp", signature + ")", signature + ", bool announce)")
        if cards:
            check = f"ChmNuclear::{early}(GET_PLAYER(getOwner()),eIndex)"
            edit.within("CvCity.cpp", "void CvCity::" + signature, check, "announce && " + check)
    # Engineer routing considers both lists. A unit left by a preceding
    # garrison search can otherwise take the engineer's job until a reload.
    edit.within("CvHomelandAI.cpp", "void CvHomelandAI::PlotEngineerMoves()",
                "ClearCurrentMoveUnits();", "ClearCurrentMoveUnits();\n\tClearCurrentMoveHighPriorityUnits();")
    # BNW overwrites the saved flag on load. Reassigning every spy changes
    # intrigue decisions and the synchronized random stream after a checkpoint.
    edit("CvEspionageClasses.cpp", "loadFrom >> writeTo.m_bEvaluateReassignment;\n\t"
         "writeTo.m_bEvaluateReassignment = true;", "loadFrom >> writeTo.m_bEvaluateReassignment;")
    # CvEspionageAI::Reset already filled one entry per major. Read every
    # value, including extra entries appended by older loads, but restore
    # only the slots the running game indexed when it wrote this save.
    for field in ("CivOutOfTechTurn", "NumSpiesCaught", "NumSpiesKilled", "NumSpiesDied",
                  "TurnLastSpyCaught", "TurnLastSpyKilled", "TurnLastSpyDied"):
        vector = "writeTo.m_ai" + field
        edit.within("CvEspionageClasses.cpp", "FDataStream& operator>>(FDataStream& loadFrom, CvEspionageAI& writeTo)",
                    f"{vector}.push_back(iValue);", f"if (ui < {vector}.size()) {vector}[ui] = iValue;")
    for source in ("CvUnit.cpp", "CvGame.cpp", "CvDllNetworkSyncronization.cpp"):
        include = '#include "CvGameCoreDLLPCH.h"'
        edit(source, include, include + '\n#include "MovementProbe.h"')
    # Show each committed position immediately in the watching copy. Use
    # BNW's direct placement for the model and skip the corresponding queued
    # animation, without changing the match's movement or combat options.
    for method in ("void CvUnit::setXY(", "bool CvUnit::UnitMove("):
        edit.within("CvUnit.cpp", method, "if(CvPreGame::quickMovement())",
                    "if(CvPreGame::quickMovement() || BoundSeat::watches())")
    signature = "void CvUnit::move(CvPlot& targetPlot, bool bShow)"
    anchor = "setXY(targetPlot.getX(), targetPlot.getY(), true, true, bShow && targetPlot.isVisibleToWatchingHuman(), bShow);"
    edit.within("CvUnit.cpp", signature, anchor, """const PlayerTypes probeOwner = getOwner();
    const int probeId = GetID(), probeFrom = pOldPlot->GetPlotIndex();
    """ + anchor + """
    MovementProbe::moved(probeOwner, probeId, probeFrom, targetPlot.GetPlotIndex());""")
    anchor = "void CvGame::update()\n{"
    edit("CvGame.cpp", anchor, anchor + "\n    MovementProbe::update();\n    MissionGate::update();\n    TurnGate::update();\n    FontGuard::update();\n    LuaGuard::update();")
    edit("CvGame.cpp", include, include + '\n#include "FontGuard.h"\n#include "LuaGuard.h"')
    # Guard the game's font code for as long as this core is loaded.
    edit("CvGameCoreDLL.cpp", include, include + '\n#include "FontGuard.h"\n#include "LuaGuard.h"')
    for anchor, call in (("CvDllGameContext::InitializeSingleton();", "FontGuard::install();"),
                         ("CvDllGameContext::DestroySingleton();", "FontGuard::remove();\n\t\tLuaGuard::remove();")):
        edit("CvGameCoreDLL.cpp", anchor, call + "\n\t\t" + anchor)
    anchor = "void CvGame::uninit()\n{"
    edit("CvGame.cpp", anchor, anchor + "\n    MissionGate::reset();\n    TurnGate::reset();")
    # Several players' automated units can compete for a tile or a random draw.
    run = "player.AI_unitUpdate();"
    edit.within("CvGame.cpp", "void CvGame::updateMoves()", run,
                "if (!MissionGate::holdAutomation(player.GetID())) " + run)
    _take_turns(edit)
    for method in ("SyncUnits", "ClearUnitDeltas"):
        anchor = f"void CvDllNetworkSyncronization::{method}()\n{{"
        edit("CvDllNetworkSyncronization.cpp", anchor, anchor + f'\n    MovementProbe::trace("{method}");')
    include = '#include "CvGameCoreDLLPCH.h"'
    for source in ("CvGame.cpp", "CvDllNetMessageHandler.cpp", "CvUnit.cpp", "CvDllGameDeals.cpp", "CvReligionClasses.cpp"):
        edit(source, include, include + '\n#include "MissionGate.h"')
    reset = "gDLL->SendFaithPurchase(kPlayer.GetID(), NO_AUTOMATIC_FAITH_PURCHASE, 0);"
    edit("CvReligionClasses.cpp", reset, "if (!MissionGate::clearAutoFaith(kPlayer.GetID())) " + reset)
    # Delayed death reaches this point only once the unit is really removed.
    removed = "GET_PLAYER(getOwner()).GetUnitCycler().RemoveUnit(GetID());"
    edit.within("CvUnit.cpp", "void CvUnit::kill(bool bDelay, PlayerTypes ePlayer", removed,
                removed + "\n\tif (AI_getUnitAIType() == UNITAI_ARCHAEOLOGIST) MissionGate::abandonDig(*this);")
    # An approved name is stored as it was checked. The headless host does
    # nothing in this engine call, so the retail one could store another name.
    for unit in ("City", "Unit"):
        strip = f"gDLL->stripSpecialCharacters(str{'Name' if unit == 'City' else 'NewValue'});"
        edit.within(f"Cv{unit}.cpp", f"void Cv{unit}::setName(", strip, "if (!MissionGate::namingApproved()) " + strip)
    # Direct Network.Send* calls bypass the selection paths. Guard the
    # mutating overload once, using the initiating player. Keep automatic
    # engine sends such as CvCity's spaceship launch outside this list.
    actor = {"StageCoup": "eSpyPlayer", "SwapGreatWorks": "ePlayer1",
             "MinorCivGiftTileImprovement": "eMajor", "MinorCivBuyout": "eMajor"}
    for method in ("PushMission", "AutoMission", "SwapUnits", "DoCommand", "DestroyUnit",
                   "CityDoTask", "CityPushOrder", "CityPopOrder", "CitySwapOrder", "CityBuyPlot",
                   "SellBuilding", "SetCityAIFocus", "SetCityAvoidGrowth", "UpdateCityCitizens",
                   "MoveSpy", "StageCoup", "MoveGreatWorks", "SetSwappableGreatWork", "SwapGreatWorks",
                   "ArchaeologyChoice", "UpdatePolicies", "ChangeWar", "IgnoreWarning", "FoundPantheon",
                   "MinorCivGiftGold", "MinorCivBullyGold", "MinorCivBullyUnit", "GiftUnit",
                   "MinorCivGiftTileImprovement", "MinorCivBuyout", "MinorNoUnitSpawning",
                   "FaithPurchase", "FaithGreatPersonChoice", "GoodyChoice", "BarbarianRansom",
                   "ReturnCivilian", "LiberatePlayer", "RenameCity", "RenameUnit", "LeagueEditName", "DiploVote",
                   "FoundReligion", "EnhanceReligion", "IdeologyChoice", "ChangeIdeology", "GreatPersonChoice",
                   "MayaBonusChoice",
                   "Research(PlayerTypes ePlayer, TechTypes eTech, int iDiscover, PlayerTypes",
                   "CityPurchase(PlayerTypes ePlayer, int iCityID, UnitTypes eUnitType, BuildingTypes "
                   "eBuildingType, ProjectTypes eProjectType, int"):
        owner = actor.get(method, "ePlayer")
        # Opening the city screen itself asks for a citizen reallocation.
        quiet = ", false" if method == "UpdateCityCitizens" else ""
        guard = f"MissionGate::refuseNative({owner}{quiet})"
        # DoContactMinorCivs also sends buyouts during S66's AI turns.
        if method == "MinorCivBuyout":
            guard = "GET_PLAYER(eMajor).isHuman() && " + guard
        edit.within("CvDllNetMessageHandler.cpp", "void CvDllNetMessageHandler::Response" + method,
                    "\n{\n", f"\n{{\n    if ({guard}) return;\n")
    edit("CvDllNetMessageHandler.cpp", '#include "MissionGate.h"', '#include "MissionGate.h"\n#include "TurnGate.h"')
    edit.within("CvDllNetMessageHandler.cpp", "void CvDllNetMessageHandler::ResponseAutoMission(",
                "pkUnit->AutoMission();", "TurnGate::proceed(*pkUnit);")
    for method in ("VoteEnact", "VoteRepeal", "VoteAbstain", "ProposeEnact", "ProposeRepeal"):
        owner = "eVoter" if method.startswith("Vote") else "eProposer"
        edit.within("CvDllNetMessageHandler.cpp", "void CvDllNetMessageHandler::ResponseLeague" + method,
                    "\n{\n", f"\n{{\n    if (MissionGate::refuseNative({owner})) return;\n")
    # Each player's own automation options decide what workers build on every copy.
    edit.within("CvDllNetMessageHandler.cpp", "void CvDllNetMessageHandler::ResponsePlayerOption(",
                "\n{\n", "\n{\n    if (MissionGate::sharedOption(eOption)) return;\n")
    edit.within("CvPlayer.cpp", "void CvPlayer::Write(FDataStream& kStream) const", "kStream << g_CurrentCvPlayerVersion;",
                "kStream << (g_CurrentCvPlayerVersion | MissionGate::savedOptions(*this));")
    edit.within("CvPlayer.cpp", "void CvPlayer::Read(FDataStream& kStream)", "kStream >> uiVersion;",
                """kStream >> uiVersion;
	if (uiVersion & 256) setOption(PLAYEROPTION_SAFE_AUTOMATION, true);
	if (uiVersion & 512) setOption(PLAYEROPTION_LEAVE_FORESTS, true);
	uiVersion &= 255;""")
    # Read required choices from the SDK's saved notification queue.
    anchor = "void Activate(Notification& notification);"
    edit("CvNotifications.h", anchor, anchor + """
    const Notification* ChmPendingNotice(NotificationTypes type, int x = -1, int y = -1) const
    {
        for (int i = m_iNotificationsBeginIndex; i != m_iNotificationsEndIndex;
             i = (i + 1) % (int)m_aNotifications.size()) {
            const Notification& notice = m_aNotifications[i];
            if (!notice.m_bDismissed && notice.m_eNotificationType == type &&
                (x < 0 || (notice.m_iX == x && notice.m_iY == y))) return &notice;
        }
        return NULL;
    }""")
    # Only the accepted PvP receipt may consume a proposal.
    edit.within("CvDllNetMessageHandler.cpp", "void CvDllNetMessageHandler::ResponsePlayerDealFinalized(",
                "\n{\n", "\n{\n    if (MissionGate::refuseNative(eActBy)) return;\n")
    edit.within("CvDllGameDeals.cpp", "void CvDllGameDeals::AddProposedDeal(",
                "\n{\n", "\n{\n    if (MissionGate::refuseNative(GC.getGame().getActivePlayer())) return;\n")
    edit.within("CvDllGameDeals.cpp", "bool CvDllGameDeals::FinalizeDeal(",
                "\n{\n", "\n{\n    if (MissionGate::refuseNative(GC.getGame().getActivePlayer())) return false;\n")
    # A player has one open offer at a time and could never withdraw one made to
    # an eliminated player.
    ended = "GC.getGame().GetGameDeals()->DoCancelAllDealsWithPlayer(GetID());"
    edit.within("CvPlayer.cpp", "void CvPlayer::setAlive(", ended,
                ended + "\n\t\t\tGC.getGame().GetGameDeals()->DoCancelAllProposedDealsWithPlayer(GetID());")
    # A city its owner lost must not keep asking them what to build.
    edit.within("CvNotifications.cpp", "bool CvNotifications::IsNotificationExpired(", "if(!pCity)",
                "if(!pCity || pCity->getOwner() != m_ePlayer)")
    # A move or shot can prompt for war before its mission is held.
    # The leader screen can also declare war through a diplomacy event.
    edit.within("CvGame.cpp", "void CvGame::DoFromUIDiploEvent(", "\n{\n",
                "\n{\n    if (eEvent == FROM_UI_DIPLO_EVENT_HUMAN_DECLARES_WAR && "
                "MissionGate::holdLeaderWar(eAIPlayer)) return;\n")
    edit.within("CvDllNetMessageHandler.cpp", "void CvDllNetMessageHandler::ResponseDiplomacyFromUI(",
                "\n{\n", "\n{\n    if (MissionGate::refuseNative(ePlayer)) return;\n")
    # While Civ V plays for someone, every contact button opens its leader
    # screen. The deals and answers there would change this game alone.
    edit("CvDiplomacyAI.cpp", include, include + '\n#include "MissionGate.h"')
    for screen in ("", "EspionageResult", "InDiscuss"):
        edit.within("CvDiplomacyAI.cpp", f"void CvDiplomacyAI::DoBeginDiploWithHuman{screen}()", "\n{\n",
                    "\n{\n    if (MissionGate::holdLeader()) return;\n")
    # The standard BNW production button calls CvGame before the native send.
    send = "gDLL->sendPushOrder(pCity->GetID(), eOrder, iData, bAlt, bShift, bCtrl);"
    edit.within("CvGame.cpp", "void CvGame::cityPushOrder(", send,
                "if (MissionGate::holdProduction(pCity, eOrder, iData, bAlt, bShift, bCtrl)) return;\n\t" + send)
    # Do not intercept broken pledges applied by the SDK's diplomacy logic.
    edit.within("CvDllNetMessageHandler.cpp", "void CvDllNetMessageHandler::ResponsePledgeMinorProtection(",
                "\n{\n", "\n{\n    if (!bPledgeNowBroken && MissionGate::refuseNative(ePlayer)) return;\n")
    send = "GC.getGame().DoMinorPledgeProtection("
    edit.within("Lua/CvLuaGame.cpp", "int CvLuaGame::lDoMinorPledgeProtection(", send,
                "if (MissionGate::holdPledge(iMajor, iMinor, bProtect)) return 0;\n\t" + send)
    # Hold the human confirmation before the P2P send. The AI also calls
    # CvGame::DoMinorBully* directly, outside these Lua entry points.
    for worker, kind in enumerate(("Gold", "Unit")):
        send = f"GC.getGame().DoMinorBully{kind}("
        edit.within("Lua/CvLuaGame.cpp", f"int CvLuaGame::lDoMinorBully{kind}(", send,
                    f"if (MissionGate::holdTribute(iBully, iMinor, {worker})) return 0;\n\t" + send)
    # The AI also calls CvGame::DoMinorBuyout directly during S66.
    send = "GC.getGame().DoMinorBuyout("
    edit.within("Lua/CvLuaGame.cpp", "int CvLuaGame::lDoMinorBuyout(", send,
                "if (MissionGate::holdBuyout(iMajor, iMinor)) return 0;\n\t" + send)
    # Both city-state gift panels enter here before the native send.
    edit.within("CvGame.cpp", "void CvGame::DoMinorGiftGold(", "\n{\n",
                "\n{\n    if (MissionGate::holdGift(eMinor, iNumGold)) return;\n")
    # Only the stock and EUI map clicks call this.
    edit.within("CvGame.cpp", "void CvGame::DoMinorGiftTileImprovement(", "\n{\n",
                "\n{\n    if (MissionGate::holdTileGift(eMajor, eMinor, iPlotX, iPlotY)) return;\n")
    # Stock and EUI both enter the SDK here for gold and faith purchases.
    anchor = "if(!pCity) return;"
    edit.within("CvGame.cpp", "void CvGame::CityPurchase(", anchor, anchor +
                "\n\tif ((ePurchaseYield == YIELD_GOLD || ePurchaseYield == YIELD_FAITH) && eProjectType == NO_PROJECT && "
                "MissionGate::holdPurchase(pCity, eUnitType, eBuildingType, ePurchaseYield == YIELD_FAITH)) return;")
    push = "pkCity->pushOrder(eOrder, iData, -1, bAlt, bShift, bCtrl);"
    edit.within("CvDllNetMessageHandler.cpp", "void CvDllNetMessageHandler::ResponseCityPushOrder(", push,
                push + "\n\t\tMissionGate::recordDispatch(ePlayer, -3, eOrder, iCityID, iData);")
    choose = "kPlayer.pushResearch(eTech, !bShift);"
    edit.within("CvDllNetMessageHandler.cpp",
                "void CvDllNetMessageHandler::ResponseResearch(PlayerTypes ePlayer, TechTypes eTech, int iDiscover, PlayerTypes",
                choose, choose + "\n\t\t\tMissionGate::recordDispatch(ePlayer, -4, eTech, 0, bShift ? 1 : 0);")
    # Run the normal SDK pathfinder with the approved starting movement.
    # Calling setMoves during preview would dirty even a rejected order.
    edit.within("CvUnit.cpp", "int CvUnit::getMoves() const", "return m_iMoves;",
                "return MissionGate::planningMoves(this, m_iMoves);")
    edit.within("CvUnit.cpp", "bool CvUnit::IsAutomated() const", "return (GetAutomateType() != NO_AUTOMATE);",
                "return GetAutomateType() != NO_AUTOMATE && !MissionGate::planningOrder(this);")
    edit("CvGame.cpp", include, include + '\n#include "TurnGate.h"')
    edit("Lua/CvLuaGame.cpp", include, include +
         '\n#include "../MissionGate.h"\n#include "../DamageProbe.h"\n#include "../TurnGate.h"\n#include "../BoundSeat.h"\n#include "../Regency.h"')
    # A click that can't wait must not dismiss the popup or select another city.
    # Successful clicks keep the original binding's empty return value.
    send = "GetInstance()->cityPushOrder(pkCity, eOrder, iData, bAlt, bShift, bCtrl);"
    edit.within("Lua/CvLuaGame.cpp", "int CvLuaGame::lCityPushOrder(", send,
                """if (BoundSeat::active() && MissionGate::clicksFull()) {
        MissionGate::orderNotice(GC.getGame().getActivePlayer(), "productionPending");
        lua_pushboolean(L, false);
        return 1;
    }
    """ + send)
    # Both manual paths must pass the SDK checks and the CHM draft gate.
    # Stop before EndTurn achievements, the send and the force-ending flag.
    for condition in ("GC.GetEngineUserInterface()->canEndTurn() && gDLL->allAICivsProcessedThisTurn() && allUnitAIProcessed()",
                      "gDLL->allAICivsProcessedThisTurn() && allUnitAIProcessed() && "
                      "(eBlock == NO_ENDTURN_BLOCKING_TYPE || eBlock == ENDTURN_BLOCKING_UNITS)"):
        anchor = f"if({condition})\n\t\t{{"
        edit.within("CvGame.cpp", "void CvGame::doControl(ControlTypes eControl)", anchor,
                    anchor + "\n\t\t\tif (TurnGate::hold(eControl, true)) return;")
    # Alt+Q ends a game with one human left. Here that would only end this copy of the match.
    control = "void CvGame::doControl(ControlTypes eControl)"
    edit.within("CvGame.cpp", control, "countHumanPlayersAlive() == 1", "(!BoundSeat::active() && countHumanPlayersAlive() == 1)")
    # A save shows everything about the other players.
    for kind in ("GROUP", "NORMAL"):
        save = f"gDLL->SaveGame(SAVEGAME_{kind});"
        edit.within("CvGame.cpp", control, save,
                    'if (BoundSeat::active()) MissionGate::orderNotice(getActivePlayer(), "save");\n\t\telse ' + save)
    # The MP auto-end preference has two direct sends outside doControl.
    # Keep the regular button/blocker updates while holding the request.
    for condition in ("pkIface->canEndTurn() && gDLL->allAICivsProcessedThisTurn() && allUnitAIProcessed() && "
                      "!gDLL->HasSentTurnComplete()",
                      "!gDLL->HasSentTurnComplete() && gDLL->allAICivsProcessedThisTurn() && allUnitAIProcessed() && "
                      "pkIface && pkIface->IsMPAutoEndTurnEnabled()" +
                      (" && !m_chmEngine.hasPendingLocalPick()" if cards else "")):
        edit.within("CvGame.cpp", "void CvGame::updateTestEndTurn()", f"if({condition})",
                    f"if({condition} && !TurnGate::hold(CONTROL_ENDTURN))")
    # A marked local save uses the assigned human before any per-seat UI runs.
    # The executable-facing interfaces must still describe a native local game.
    for source in ("CvGame.cpp", "CvDllGame.cpp", "CvDllGameAsynch.cpp",
                   "CvCity.cpp", "CvUnit.cpp", "CvPlayer.cpp"):
        edit(source, include, include + '\n#include "BoundSeat.h"')
    edit("CvPlayer.cpp", include, include + '\n#include "TurnGate.h"')
    edit("Lua/CvLuaPlayer.cpp", "#include \"CvLuaPlayer.h\"", "#include \"CvLuaPlayer.h\"\n#include \"../TurnGate.h\"")
    _introduce_players(edit)
    _hand_over_seats(edit, here, cards)
    # Preserve an earned choice even on the referee without a local popup.
    # The goody popup ID is negative. Only -1 denotes an ordinary v9 unit.
    edit("CvPlayer.cpp", include, include + '\n#include "MissionGate.h"')
    anchor = "int GetNumGoodyHutsPopped() const;"
    edit("CvUnit.h", anchor, anchor + """
\tint ChmUnitChoice() const { return m_iChmUnitChoice; }
\tint ChmChoiceTarget() const { return m_iChmChoiceTarget; }
\tvoid SetChmUnitChoice(int kind, int target) { m_iChmUnitChoice = kind; m_iChmChoiceTarget = target; }""")
    anchor = "int m_iNumGoodyHutsPopped;"
    edit("CvUnit.h", anchor, anchor + "\n\tint m_iChmUnitChoice;\n\tint m_iChmChoiceTarget;")
    anchor = "m_iNumGoodyHutsPopped = 0;"
    edit.within("CvUnit.cpp", "void CvUnit::reset(", anchor, anchor + "\n\tSetChmUnitChoice(-1, -1);")
    write = "void CvUnit::write(FDataStream& kStream) const"
    edit.within("CvUnit.cpp", write, "uint uiVersion = 9;",
                "uint uiVersion = ChmUnitChoice() != -1 ? 10 : 9;")
    for function, op in ((write, "<<"), ("void CvUnit::read(FDataStream& kStream)", ">>")):
        anchor = f"kStream {op} m_iNumGoodyHutsPopped;"
        edit.within("CvUnit.cpp", function, anchor,
                    anchor + f"\n\tif (uiVersion == 10) {{ kStream {op} m_iChmUnitChoice; kStream {op} m_iChmChoiceTarget; }}")
    goody = "void CvPlayer::doGoody("
    picker = "pUnit && pUnit->isHasPromotion((PromotionTypes)GC.getPROMOTION_GOODY_HUT_PICKER())"
    edit.within("CvPlayer.cpp", goody, "if (" + picker + ")",
                "const bool dedicated = BoundSeat::active() || MissionGate::isReferee();\n"
                "\t\t\t\tif (" + picker + " && !(dedicated && Regency::runs(GetID())))")
    anchor = "if(GC.getGame().getActivePlayer() == GetID())"
    edit.within("CvPlayer.cpp", goody, anchor,
                "if (dedicated && isHuman())\n"
                "\t\t\t\t\t\tpUnit->SetChmUnitChoice(BUTTONPOPUP_CHOOSE_GOODY_HUT_REWARD, pPlot->GetPlotIndex());\n"
                "\t\t\t\t\t" + anchor)
    # The original local popup branch falls through to Venice's automatic
    # conversion on other replicas. Keep the same entitlement on all cores.
    capture = "CvUnit* CvUnit::createCaptureUnit("
    anchor = "if(bShowingHumanPopup && bShowingActivePlayerPopup && pkCapturedUnit)"
    edit.within("CvUnit.cpp", capture, anchor, """const bool dedicated = BoundSeat::active() || MissionGate::isReferee();
\t\t\t\t\t\tif (dedicated && Regency::runs(kCaptureDef.eCapturingPlayer))
\t\t\t\t\t\t\tbShowingHumanPopup = false;
\t\t\t\t\t\tconst bool pending = dedicated && bShowingHumanPopup && pkCapturedUnit && kCapturingPlayer.isHuman();
\t\t\t\t\t\tif (pending)
\t\t\t\t\t\t\tpkCapturedUnit->SetChmUnitChoice(BUTTONPOPUP_RETURN_CIVILIAN, kCaptureDef.eOriginalOwner);
\t\t\t\t\t\t""" + anchor)
    anchor = "else if (kCapturingPlayer.GetPlayerTraits()->IsNoAnnexing())"
    edit.within("CvUnit.cpp", capture, anchor, anchor.replace("if (", "if (!pending && "))
    # BNW drops the temporary choice on load. A pending server capture
    # gets one additional bool. All other cities retain the stock v6 layout.
    edit("CvCity.cpp", include, include + '\n#include "MissionGate.h"')
    write = "void CvCity::write(FDataStream& kStream) const"
    edit.within("CvCity.cpp", write, "uint uiVersion = 6;",
                "uint uiVersion = MissionGate::saveCapture(*this) ? 7 : 6;")
    for function, op in ((write, "<<"), ("void CvCity::read(FDataStream& kStream)", ">>")):
        anchor = f"kStream {op} m_bPuppet;"
        edit.within("CvCity.cpp", function, anchor,
                    anchor + f"\n\tif (uiVersion == 7) kStream {op} m_bIgnoreCityForHappiness;")
    # The referee's active player is just its UI context. If that player
    # dies, BNW records a local GAMESTATE_OVER, then reads it as an extended
    # game with victory testing disabled. Keep this local defeat on clients.
    anchor = "CvPreGame::slotStatus(getActivePlayer()) != SS_OBSERVER && !GET_PLAYER(getActivePlayer()).isAlive()"
    edit.within("CvGame.cpp", "void CvGame::update()", anchor, anchor + " && !MissionGate::isReferee()")
    # The defeated seat still needs to return the final SDK frame to its helper.
    anchor = "if(CvPreGame::isNetworkMultiplayerGame() && m_eID == GC.getGame().getActivePlayer())"
    edit.within("CvPlayer.cpp", "void CvPlayer::setAlive(bool bNewValue, bool bNotify)", anchor,
                anchor.replace("if(", "if(!BoundSeat::active() && "))
    anchor = "kStream >> m_iNumSessions;"
    edit.within("CvGame.cpp", "void CvGame::Read(FDataStream& kStream)", anchor,
                anchor + "\n\tif (BoundSeat::load()) setActivePlayer((PlayerTypes)BoundSeat::player());")
    # The map, teams and players are loaded here, before the renderer starts.
    anchor = "CvGoodyHuts::Read(kStream, uiVersion);"
    edit.within("CvGame.cpp", "void CvGame::ReadSupportingClassData(", anchor,
                anchor + "\n\tBoundSeat::prepareObserverMap();")
    show = "\tvoid ChmShowTo(TeamTypes eTeam);"
    edit("CvPlot.h", "\tbool isRevealedBarbarian() const;", "\tbool isRevealedBarbarian() const;\n" + show)
    anchor = "void CvPlot::updateFog(bool bDefer)\n{"
    edit("CvPlot.cpp", anchor, """void CvPlot::ChmShowTo(TeamTypes eTeam)
{
	m_aiVisibilityCount[eTeam] = 1;
	for (int i = 0; i < NUM_INVISIBLE_TYPES; ++i) m_apaiInvisibleVisibilityCount[eTeam][i] = 1;
	m_bfRevealed.SetBit(eTeam);
}

""" + anchor)
    # A stock observer releases the shared turn barrier here. A watching copy has none.
    anchor = "if(eActivePlayer != NO_PLAYER && CvPreGame::slotStatus(eActivePlayer) == SS_OBSERVER)"
    edit.within("CvGame.cpp", "void CvGame::updateMoves()", anchor, anchor.replace("if(", "if(!BoundSeat::active() && "))
    anchor = "void CvGame::DoGameStarted()\n{"
    edit("CvGame.cpp", anchor, anchor + """
    if (BoundSeat::active()) {
        setOption(GAMEOPTION_DYNAMIC_TURNS, false);
        setOption(GAMEOPTION_SIMULTANEOUS_TURNS, true);
    }""")
    anchor = "void CvGame::uninit()\n{"
    edit("CvGame.cpp", anchor, anchor + "\n    BoundSeat::reset();")
    edit.within("CvGame.cpp", "bool CvGame::isNetworkMultiPlayer() const",
                "return CvPreGame::isNetworkMultiplayerGame();",
                "return BoundSeat::active() || CvPreGame::isNetworkMultiplayerGame();")
    for source in ("CvDllGame.cpp", "CvDllGameAsynch.cpp"):
        for method in ("isNetworkMultiPlayer", "isGameMultiPlayer"):
            call = f"return m_pGame->{method}();"
            edit(source, call, call.replace("return ", "return !BoundSeat::active() && "))
    # The local engine cannot appoint an AI authority or replace a disconnected human.
    for source, function in (("CvCity.cpp", "SyncCities"), ("CvUnit.cpp", "SyncUnits"), ("CvPlayer.cpp", "SyncPlayer")):
        edit.within(source, f"void {function}()", "gDLL->IsHost()", "(!BoundSeat::active() && gDLL->IsHost())")
    anchor = "void CvPlayer::disconnected()\n{"
    edit("CvPlayer.cpp", anchor, anchor + "\n    if (BoundSeat::active() && BoundSeat::isSeat(GetID())) return;")
    # The AI leaves its automatic moves switched on. A player who takes over from
    # it starts the turn without them on every copy, also with units left to move.
    edit.within("CvPlayer.cpp", "void CvPlayer::setEndTurn(bool bNewValue)", "if(!isEndTurn() && isHuman() && GetID()",
                "if(bNewValue && !isEndTurn() && isHuman() && GetID()")
    # These gameplay paths read the lobby directly instead of asking the game.
    for file, count in (("CvDiplomacyAI.cpp", 2), ("CvDiplomacyRequests.cpp", 2),
                        ("CvPlayer.cpp", 3), ("CvUnit.cpp", 1), ("CvUnitMission.cpp", 1)):
        edit(file, "CvPreGame::isNetworkMultiplayerGame()", "GC.getGame().isNetworkMultiPlayer()", count=count)
    # Civ V also rates every other player for a human, and nothing reads those ratings. They took a varying
    # number of shared random draws, so a hidden difference between two copies moved everything drawn afterwards.
    edit("CvDiplomacyAI.cpp", "if(iRandAmount > 0)", "if(iRandAmount > 0 && !GetPlayer()->isHuman())", count=2)
    for prefix in ("!", "&& "):
        edit.within("CvGame.cpp", "void CvGame::update()",
                    prefix + "CvPreGame::isNetworkMultiplayerGame()", prefix + "isNetworkMultiPlayer()")
    # The last one is what the turn list and the End Turn button read.
    for source, count in (("CvGame.cpp", 3), ("CvPlayer.cpp", 1), ("Lua/CvLuaPlayer.cpp", 1)):
        edit(source, "gDLL->HasReceivedTurnComplete(", "TurnGate::received(", count=count)
    edit("CvPlayer.cpp", "gDLL->HasReceivedTurnAllComplete(GetID())", "TurnGate::allFor(GetID())")
    edit("CvPlayer.cpp", "gDLL->HasReceivedTurnAllCompleteFromAllPlayers()", "TurnGate::allDone()", count=2)
    edit("CvGame.cpp", "gDLL->CanAdvanceTurn()", "(BoundSeat::active() ? TurnGate::allDone() : gDLL->CanAdvanceTurn())")
    edit("CvGame.cpp", "gDLL->HasSentTurnComplete()", "TurnGate::localDone()", count=2)
    # The server keeps a match. A save on a player's disk would hold everything the other players hide.
    edit("CvGame.cpp", "gDLL->AutoSave(", "if (!BoundSeat::active()) gDLL->AutoSave(", count=5)
    # A road finished in the end-of-turn pass must not reopen a recorded turn.
    unready = "player.isLocalPlayer() && gDLL->sendTurnUnready()"
    edit("CvGame.cpp", unready, "!MissionGate::keepsEndTurn() && " + unready, count=2)
    # Nor may a popup from that pass, such as a ruin or a returned civilian.
    # The choice stays open and comes back at the next turn's opening.
    edit.within("CvPlayer.cpp", "bool CancelActivePlayerEndTurn()", "if (gDLL->sendTurnUnready())",
                "if (!MissionGate::keepsEndTurn() && gDLL->sendTurnUnready())")
    # Block native inputs at the local selection boundary, before a swap,
    # action or purchase can bypass the ordinary mission callback.
    for signature in ("selectionListGameNetMessage", "selectedCitiesGameNetMessage", "CityPurchase"):
        edit.within("CvGame.cpp", "void CvGame::" + signature + "(", "\n{\n",
                    "\n{\n\tif (BoundSeat::waiting()) { MissionGate::inputClosed(getActivePlayer()); return; }\n")
    # Stock WorldView and EUI both enter here before clearing selection.
    anchor = "pSelectedCityNode = GC.GetEngineUserInterface()->headSelectedCitiesNode();"
    edit.within("CvGame.cpp", "void CvGame::selectedCitiesGameNetMessage(", anchor,
                """if (eMessage == GAMEMESSAGE_DO_TASK && iData2 == TASK_RANGED_ATTACK &&
        MissionGate::holdBombard(iData3, iData4)) return;
    """ + anchor)
    # In a match, queued routes wait for End Turn as in Civ V. The tests without an assigned
    # seat take them here. m_sentAutoMoves stays clear until their move is settled.
    edit.within("CvGame.cpp", "void CvGame::updateTestEndTurn()", "if(!(gDLL->shiftKey()))",
                "if(!(gDLL->shiftKey()) && !TurnGate::holdAutoMoves())")
    for signature in ("void CvGame::cycleUnits(", "void CvGame::doControl(ControlTypes eControl)"):
        edit.within("CvGame.cpp", signature, "gDLL->sendAutoMoves();",
                    "if (!TurnGate::holdAutoMoves()) gDLL->sendAutoMoves();")
    anchor = "gDLL->sendAutoMission(pkSelectedUnit->GetID());"
    edit.within("CvGame.cpp", "void CvGame::selectionListGameNetMessage(", anchor,
                "if (!TurnGate::holdAuto(pkSelectedUnit->GetID())) " + anchor)
    # Stock and EUI both re-read the current selection when the player clicks Yes.
    anchor = "CvPopupInfo kPopupInfo(BUTTONPOPUP_CONFIRMCOMMAND, iAction);"
    edit.within("CvGame.cpp", "void CvGame::handleAction(", anchor,
                """if (pkActionInfo->getCommandType() == COMMAND_DELETE &&
                    !MissionGate::confirmDisband(GC.UnwrapUnitPointer(pHeadSelectedUnit.get()))) return;
                """ + anchor)
    anchor = "gDLL->sendDoCommand(pkSelectedUnit->GetID(), ((CommandTypes)iData2), iData3, iData4, bAlt);"
    edit.within("CvGame.cpp", "void CvGame::selectionListGameNetMessage(", anchor,
                """if (MissionGate::holdCommand(getActivePlayer(), pkSelectedUnit->GetID(), iData2,
                                             iData3, iData4, bAlt)) return;
                """ + anchor)
    # The map and selection message can each choose the SDK's swap path.
    swap = "gDLL->sendSwapUnits(pkSelectedUnit->GetID(), ((MissionTypes)iData2), iData3, iData4, iFlags, bShift);"
    edit("CvGame.cpp", swap, """if (BoundSeat::active() && MissionGate::hold(getActivePlayer(),
                    pkSelectedUnit->GetID(), CvTypes::getMISSION_SWAP_UNITS(), iData3, iData4, iFlags, bShift, true)) return;
                """ + swap, count=2)
    anchor = 'gDLL->sendPushMission(pkSelectedUnit->GetID(), ((MissionTypes)iData2), iData3, iData4, iFlags, bShift);'
    edit.within("CvGame.cpp", "void CvGame::selectionListGameNetMessage(", anchor,
                """if (MissionGate::hold(getActivePlayer(), pkSelectedUnit->GetID(), eMission,
                                              iData3, iData4, iFlags, bShift, true)) return;
                        """ + anchor)
    edit.within("CvDllNetMessageHandler.cpp", "void CvDllNetMessageHandler::ResponsePushMission(",
                "CvUnit::dispatchingNetMessage(true);", """if (MissionGate::hold(ePlayer, iUnitID, eMission,
                                 iData1, iData2, iFlags, bShift, false)) return;
    CvUnit::dispatchingNetMessage(true);""")
    anchor = "pkUnit->PushMission(eMission, iData1, iData2, iFlags, bShift, true);"
    edit.within("CvDllNetMessageHandler.cpp", "void CvDllNetMessageHandler::ResponsePushMission(", anchor,
                "MissionGate::recordDispatch(ePlayer, iUnitID, eMission, iData1, iData2);\n\t\t" + anchor)
    # Keep each existing SDK method name. The referee receives the seat
    # first, followed by the integer fields in the same order as the clients.
    fixed = []
    for line in (here / "choice_fields.txt").read_text(encoding="ascii").splitlines():
        tag, _, name, *fields = line.split()
        if name != "-":
            fixed.append(f'    RegisterMethod(L, MissionGate::fixedOrder<{int(tag)}, {len(fields)+1}>, '
                         f'"ChmProbe{name}Order");')
    anchor = 'RegisterMethod(L, ChmLua::getBuildID, "ChmGetBuildID");'
    edit("Lua/CvLuaGame.cpp", anchor, anchor + "\n" + "\n".join(fixed) + """
    RegisterMethod(L, MissionGate::begin, "ChmProbeBegin");
    RegisterMethod(L, MissionGate::productionOrder, "ChmProbeProductionOrder");
    RegisterMethod(L, MissionGate::submitQueue, "ChmProbeSubmitQueue");
    RegisterMethod(L, MissionGate::queueOrder, "ChmProbeQueueOrder");
    RegisterMethod(L, MissionGate::submitCitizen, "ChmProbeSubmitCitizen");
    RegisterMethod(L, MissionGate::citizenOrder, "ChmProbeCitizenOrder");
    RegisterMethod(L, MissionGate::submitPlot, "ChmProbeSubmitPlot");
    RegisterMethod(L, MissionGate::plotOrder, "ChmProbePlotOrder");
    RegisterMethod(L, MissionGate::purchaseOrder, "ChmProbePurchaseOrder");
    RegisterMethod(L, MissionGate::submitAutoFaith, "ChmProbeSubmitAutoFaith");
    RegisterMethod(L, MissionGate::submitUnitGift, "ChmProbeSubmitUnitGift");
    RegisterMethod(L, MissionGate::submitMinorUnits, "ChmProbeSubmitMinorUnits");
    RegisterMethod(L, MissionGate::giftStatus, "ChmProbeGiftStatus");
    RegisterMethod(L, MissionGate::capturePending, "ChmProbeCapturePending");
    RegisterMethod(L, MissionGate::productionPending, "ChmProbeProductionPending");
    RegisterMethod(L, MissionGate::submitCapture, "ChmProbeSubmitCapture");
    RegisterMethod(L, MissionGate::captureOrder, "ChmProbeCaptureOrder");
    RegisterMethod(L, MissionGate::submitCityTask, "ChmProbeSubmitCityTask");
    RegisterMethod(L, MissionGate::submitName, "ChmProbeSubmitName");
    RegisterMethod(L, MissionGate::renameOrder, "ChmProbeRenameOrder");
    RegisterMethod(L, MissionGate::submitResearch, "ChmProbeSubmitResearch");
    RegisterMethod(L, MissionGate::researchOrder, "ChmProbeResearchOrder");
    RegisterMethod(L, MissionGate::submitGreatPerson, "ChmProbeSubmitGreatPerson");
    RegisterMethod(L, MissionGate::greatPersonOrder, "ChmProbeGreatPersonOrder");
    RegisterMethod(L, MissionGate::submitIdeology, "ChmProbeSubmitIdeology");
    RegisterMethod(L, MissionGate::pendingIdeology, "ChmProbePendingIdeology");
    RegisterMethod(L, MissionGate::policyPending, "ChmProbePolicyPending");
    RegisterMethod(L, MissionGate::submitPolicy, "ChmProbeSubmitPolicy");
    RegisterMethod(L, MissionGate::policyOrder, "ChmProbePolicyOrder");
    RegisterMethod(L, MissionGate::workerPlots, "ChmProbeWorkerPlots");
    RegisterMethod(L, MissionGate::submitWar, "ChmProbeSubmitWar");
    RegisterMethod(L, MissionGate::submitDeal, "ChmProbeSubmitDeal");
    RegisterMethod(L, MissionGate::submitDenounce, "ChmProbeSubmitDenounce");
    RegisterMethod(L, MissionGate::dealOrder, "ChmProbeDealOrder");
    RegisterMethod(L, MissionGate::dealStatus, "ChmProbeDealStatus");
    if (getenv("CHM_TEST_PEER"))
        RegisterMethod(L, MissionGate::tradeFixture, "ChmProbeTradeFixture");
    RegisterMethod(L, MissionGate::submitPantheon, "ChmProbeSubmitPantheon");
    RegisterMethod(L, MissionGate::pantheonOrder, "ChmProbePantheonOrder");
    RegisterMethod(L, MissionGate::pantheonPending, "ChmProbePantheonPending");
    RegisterMethod(L, MissionGate::submitReligion, "ChmProbeSubmitReligion");
    RegisterMethod(L, MissionGate::submitEnhancement, "ChmProbeSubmitEnhancement");
    RegisterMethod(L, MissionGate::religionOrder, "ChmProbeReligionOrder");
    RegisterMethod(L, MissionGate::submitSpy, "ChmProbeSubmitSpy");
    RegisterMethod(L, MissionGate::submitCoup, "ChmProbeSubmitCoup");
    RegisterMethod(L, MissionGate::submitWorkMove, "ChmProbeSubmitWorkMove");
    RegisterMethod(L, MissionGate::submitWorkOffer, "ChmProbeSubmitWorkOffer");
    RegisterMethod(L, MissionGate::submitWorkSwap, "ChmProbeSubmitWorkSwap");
    RegisterMethod(L, MissionGate::espionageOrder, "ChmProbeEspionageOrder");
    RegisterMethod(L, MissionGate::submitProposal, "ChmProbeSubmitProposal");
    RegisterMethod(L, MissionGate::submitBallot, "ChmProbeSubmitBallot");
    RegisterMethod(L, MissionGate::leagueOrder, "ChmProbeLeagueOrder");
    RegisterMethod(L, MissionGate::submitArchaeology, "ChmProbeSubmitArchaeology");
    RegisterMethod(L, MissionGate::pendingUnitChoice, "ChmProbePendingUnitChoice");
    RegisterMethod(L, MissionGate::submitGoody, "ChmProbeSubmitGoody");
    RegisterMethod(L, MissionGate::submitReturnCivilian, "ChmProbeSubmitReturnCivilian");
    RegisterMethod(L, MissionGate::faithMissionOrder, "ChmProbeFaithMissionOrder");
    RegisterMethod(L, MissionGate::pendingReligion, "ChmProbePendingReligion");
    RegisterMethod(L, MissionGate::buildOrder, "ChmProbeBuildOrder");
    RegisterMethod(L, MissionGate::spaceshipOrder, "ChmProbeSpaceshipOrder");
    RegisterMethod(L, MissionGate::scientistDue, "ChmProbeScientistDue");
    if (getenv("CHM_TEST_PEER") && getenv("CHM_TEST_P06_FIXTURE"))
        RegisterMethod(L, MissionGate::scientistFixture, "ChmProbeScientistFixture");
    RegisterMethod(L, MissionGate::stanceOrder, "ChmProbeStanceOrder");
    RegisterMethod(L, MissionGate::automationPending, "ChmProbeAutomating");
    RegisterMethod(L, MissionGate::pending, "ChmProbeOrder");
    RegisterMethod(L, MissionGate::timing, "ChmProbeTiming");
    RegisterMethod(L, MissionGate::serverStatus, "ChmProbeServerStatus");
    RegisterMethod(L, MissionGate::reopenTurn, "ChmProbeReopenTurn");
    RegisterMethod(L, MissionGate::turnEnded, "ChmProbeTurnEnded");
    RegisterMethod(L, MissionGate::sendChat, "ChmProbeSendChat");
    RegisterMethod(L, BoundSeat::turnClock, "ChmProbeTurnClock");
    RegisterMethod(L, BoundSeat::countSeats, "ChmProbeSeats");
    RegisterMethod(L, BoundSeat::seatOrder, "ChmProbeSeatOrder");
    RegisterMethod(L, MissionGate::status, "ChmProbeResolved");
    RegisterMethod(L, MissionGate::gold100, "ChmProbeGold100");
    RegisterMethod(L, MissionGate::research100, "ChmProbeResearch100");
    RegisterMethod(L, MissionGate::earnings, "ChmProbeEarnings");
    RegisterMethod(L, MissionGate::whole, "ChmProbeWhole");
    RegisterMethod(L, MissionGate::training, "ChmProbeTraining");
    RegisterMethod(L, MissionGate::probeProduction, "ChmProbeProduction");
    RegisterMethod(L, MissionGate::correction, "ChmProbeCorrection");
    RegisterMethod(L, MissionGate::confirm, "ChmProbeConfirm");
    RegisterMethod(L, MissionGate::adjudicate, "ChmProbeAdjudicate");
    RegisterMethod(L, MissionGate::replaySteps, "ChmProbeReplaySteps");
    RegisterMethod(L, TurnGate::isDelegated, "ChmProbeDelegated");
    RegisterMethod(L, Regency::order, "ChmProbeRegentOrder");
    RegisterMethod(L, Regency::kind, "ChmProbeRegent");
    RegisterMethod(L, TurnGate::begin, "ChmProbeTurnBegin");
    RegisterMethod(L, TurnGate::pending, "ChmProbeTurnOrder");
    RegisterMethod(L, TurnGate::confirm, "ChmProbeTurnConfirm");
    RegisterMethod(L, TurnGate::enableAutoMoves, "ChmProbeEnableAutoMoves");
    RegisterMethod(L, TurnGate::autoOrder, "ChmProbeAutoOrder");
    RegisterMethod(L, ProbeArcherDamage, "ChmProbeArcherDamage");
    RegisterMethod(L, ProbeCompareSync, "ChmProbeCompareSync");""")
    anchor = '    <ClCompile Include="CvGame.cpp" />'
    if cards:
        _build_engine(edit, here, stage, project_file)
    for name in ("DraftGate.inl", "ProductionGate.inl", "CitizenGate.inl", "PurchaseGate.inl", "CaptureGate.inl", "UnitGate.inl", "CityTaskGate.inl", "RenameGate.inl", "EspionageGate.inl", "WorkGate.inl", "ResearchGate.inl", "PolicyGate.inl", "WarGate.inl", "PeaceGate.inl", "PantheonGate.inl", "ReligionGate.inl", "LeagueGate.inl"):
        shutil.copyfile(here / name, stage / name)
    probes = ("BoundSeat", "MovementProbe", "MissionGate", "DamageProbe", "TurnGate", "FontGuard", "LuaGuard", "Regency")
    edit(project_file, anchor, anchor + "".join(f'\n    <ClCompile Include="{p}.cpp" />' for p in probes))
    for probe in probes:
        for suffix in (".h", ".cpp"):
            shutil.copyfile(here / (probe + suffix), stage / (probe + suffix))


def apply_smoke(edit, stage, project_file):
    """Single-player-only controls for the separate development DLL."""
    apply(edit, stage, project_file)
    edit("CvDllVersion.h",
         "{ 0x83f34ff0, 0x3d60, 0x43e7, { 0xae, 0xdb, 0x82, 0xc7, 0x98, 0x67, 0xee, 0x3f } };",
         "{ 0xc2d2d92d, 0xce02, 0x4cd7, { 0xa1, 0xe1, 0x69, 0x4f, 0x54, 0xd3, 0xc6, 0x24 } };")
    anchor = 'RegisterMethod(L, MissionGate::begin, "ChmProbeBegin");'
    edit("Lua/CvLuaGame.cpp", anchor, anchor + """
    RegisterMethod(L, MissionGate::localMove, "ChmProbeLocalMove");
    RegisterMethod(L, MissionGate::localState, "ChmProbeLocalState");""")
    signature = "void CvGame::selectionListGameNetMessage("
    anchor = "if(eMessage == GAMEMESSAGE_DO_COMMAND)"
    edit.within("CvGame.cpp", signature, anchor, """if (MissionGate::blockLocal(pkSelectedUnit->GetID(),
                eMessage, iData2, iData3, iData4, iFlags, bShift)) return;
            """ + anchor)
    # Count selection sends at the point they actually reach the engine.
    for name in ("DoCommand", "PushMission"):
        anchor = "gDLL->send" + name + "(pkSelectedUnit->GetID(),"
        edit.within("CvGame.cpp", signature, anchor, "MissionGate::sentLocal(); " + anchor)
    anchor = "gDLL->sendSwapUnits(pkSelectedUnit->GetID(),"
    edit("CvGame.cpp", anchor, "MissionGate::sentLocal(); " + anchor, count=2)
    anchor = "gDLL->sendAutoMission(pkSelectedUnit->GetID());"
    edit.within("CvGame.cpp", signature, anchor, "{ MissionGate::sentLocal(); " + anchor + " }")
    anchor = "void CvGame::updateTestEndTurn()\n{"
    edit("CvGame.cpp", anchor, anchor + "\n    if (MissionGate::localPending()) return;")
    anchor = "void CvGame::doControl(ControlTypes eControl)\n{"
    edit("CvGame.cpp", anchor, anchor + """
    if (MissionGate::localPending() && (eControl == CONTROL_ENDTURN || eControl == CONTROL_ENDTURN_ALT ||
        eControl == CONTROL_FORCEENDTURN || eControl == CONTROL_AUTOMOVES)) return;""")
