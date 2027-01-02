# CHM multiplayer design and test results

**Players join a server-owned match and play CHM inside Civilization V.** The launcher starts the network helper and the game. Civ V keeps the map, unit selection, targeting, draft, city screens and End Turn. The helper carries inputs, confirmations and corrections in the background. The first player has no special authority. Their exit only vacates their seat. The server retains the match, including when both clients disconnect.

**The release requirement is silent recovery.** A client that diverges must return to the authoritative state while everyone stays in the game. A visible reload, lobby rebuild or manual save transfer fails this requirement. Keep the built-in consistency checks enabled during testing.

## Current status

**Website rooms, 29 December 2026.** On this branch, two scripted players went from website accounts through a draft, the real launcher code, a voted remake or a return from the menu, and a concession to a saved result. Website, match service and game core ran on Linux. The players were SDK games under Wine. [Room browser, spectators and administration](#room-browser-spectators-and-administration) describes it.

**First match between two people, 29 December 2026.** Release `20261229-6d80824e` was installed on Aliyun. Two players on their own PCs registered, drafted, started Civ V from the launcher and played four turns of a 1v1. Both agreed to a remake, and the new map loaded in the running games. One Civ V crashed about 20 seconds later. That player returned to the match with the launcher. The other had quit. It showed four faults: Enter in the chat box also ended the turn, the old map stayed on screen after a remake vote, a refused room link only said "Unauthorized", and the crash described under [Chinese text after a remake](#chinese-text-after-a-remake). No full match has been played by two people yet.

**Private two-player build, 29 December 2026.** Players open a seat invitation in the launcher, then choose **Multiplayer → Join CHM Server** in Civ V. The local candidate is build `0.1.0-376cdd306c41-mp-probe`. Two local SDK games finished a 12-turn match on this build against the isolated Aliyun worker. Its player ZIP passed the offline installer comparison. [Candidate checks](#candidate-checks) has the details. This build has not been played in a rendered game, and the session on two licensed PCs is still pending.

The following results come from earlier builds and apply only to them. The packaged launcher and one licensed DX11 client completed a fresh 12-turn game on Aliyun with a headless SDK partner. Both games passed the same 12 turn checks and reported the same result after 58 decisions. A brief network interruption and a later quit were both recovered. A separate trial kept both SDK games open through a complete stop and restart of the match service. Two local SDK games also finished [full Quick Duels](#phase-16--a-full-quick-duel) against local and Aliyun authorities without restarting. See [player setup](../tests/mp_probe/PLAYER.md) for private invitations and local testing.

The Aliyun worker runs the Windows headless host and CHM gameplay DLL under Wine on Linux. Each seat has its own helper. SSH to private sockets is for administrators testing the build. No public game port was opened. The existing launcher and deployment services are independent of the trial.

There are two recovery paths. A running client with a supported state difference receives a correction in the same game. If a player's game has already exited, a new process for that seat can fetch a checkpoint and catch up while the opponent stays in play. That second path involves a load for the returning player. **It does not count as silent correction.**

The remaining retail check requires two independently licensed computers. The second retail process exited on this workstation. The dedicated path loads an assigned game and never opens a Steam peer lobby. Its control is a real disagreement that blocks a shared turn while correction is withheld. Returning the correction must let both original games continue without a reload, extra click or manual intervention by either player. The [one-PC control](#silent-repair-in-dx11) passed on an earlier build with a rendered game and an SDK partner. An earlier Phase 19 build passed the same kind of control with [two SDK games](#held-turns-and-returning-seats). [Local tests](../tests/mp_probe/README.md) and [private Linux worker instructions](../tests/mp_probe/REMOTE.md) describe the reproducible experiments. The [two-PC handoff](../tests/mp_probe/TWO_PC.md) lists the remaining session with real players.

### Two-player release checklist

**About 85% ready as of 29 December 2026 for a private two-player trial.** This is an engineering judgment and not release approval. It is weighted heavily toward normal play and silent recovery on independent retail installations, which only two licensed PCs can prove. A completed SDK check establishes only the behavior described. Larger lobbies need their own release criteria.

- [x] Run the authoritative CHM game core on isolated Aliyun infrastructure with two equal seats.
- [x] Launch Civ V from a private invitation and join from the in-game multiplayer menu.
- [x] Resolve ruin and ranged contests with random priority in 20 ms windows at the 200 ms target, including swapped 50 and 150 ms connections with jitter.
- [x] Complete a short match with one rendered DX11 game and one SDK client, including CHM drafting and an SDK victory.
- [x] Complete 330 turns on Aliyun with two local SDK games. Also restore the last ten turns of a local match from its retained checkpoint and compare both final reports.
- [x] Correct identified differences without reloading and recover both SDK clients through server interruption.
- [x] Finish a game from the player ZIP on one Windows PC. Drop the connection, play on, then quit and return with the same invitation while the SDK partner stays connected.
- [x] Verify automatic treasury repair in the running DX11 game. Hold the same fault through End Turn, restore the reply and finish the match.
- [x] Preserve a retried click's original window and recover lost registration and End Turn messages. Restore control after S66 with one or both seats delegated.
- [x] Route disbanding, naval melee, city-state combat and peace, and Great Work exchanges through the authority. Verify the new paths with two SDK games.
- [x] Withhold a treasury correction from one of two SDK games through End Turn. Release only the reply and confirm that both original games advance on their own.
- [x] Restart the coordinator during an open turn and replace one SDK seat while its rival stays in the game.
- [x] Reclaim a seat abandoned at the menu while the other seat stays connected. Refuse reports from different matches.
- [x] Trade resources, automate workers and scouts, land paratroopers, start neutral roads, liberate or buy a city-state and launch a nuclear strike in two SDK games.
- [x] Show a notice when a production click arrives while another order is pending.
- [x] Queue moves with Route To and Shift, cancel waypoints and keep the queue through a coordinator restart in two SDK games.
- [x] Finish a 12-turn match on Aliyun with the current candidate and two local SDK games. Compare its player ZIP with the stock and EUI installations offline.
- [ ] Finish everyday movement, combat, city, diplomacy and CHM actions. The [open gaps](#open-gaps) list what remains.
- [ ] Repeat the held-turn control on two retail PCs and confirm the same games resume when the affected seat corrects itself.
- [ ] Complete a normal-length game with both retail players. Include a network outage, a seat returning after a quit and an uninterrupted opponent.
- [ ] Confirm installation, updates and recovery on a second PC before the first private release.

## Room browser, spectators and administration

**On Aliyun for trials since 29 December 2026.** Rooms, drafts, results and administration are on a website. The launcher shows the website in its own window, installs the mod, starts Civ V and follows the room. No Steam invite, lobby or login is used. The seat invitations from the current candidate still work for tests.

### Rooms

The [website](../server/web/) keeps accounts, rooms and drafts in one SQLite database. It runs no programs. Simplified Chinese is the default language. An account has a username for signing in and a displayed name, the same at first. Players can change both, the displayed name not during a match. The administrator can change both at any time. No two accounts can share either name. The administrator can also enter a tournament match that was played elsewhere. It takes its place in the history by its time, and later matches are recounted. The panel shows what the server sends to the internet and what it costs, by purpose.

| Room state | Meaning |
|---|---|
| open, draft | Players gather, lock in and pick a civilization from their pools |
| ready | Waiting for the match server |
| playing | The one running match |
| aside | Saved and unfinished. Any of its players can queue it again |
| over, closed | Finished with a result, or ended without one |

The [match service](../server/multiplayer/match_service.py) takes one ready room at a time. [run_match.py](../server/multiplayer/run_match.py) creates the map and runs the coordinator in its own process and folder, without the website's database. It leaves the invitations, `status.json` and the journal there. A remake is a new map for the same room, created at once. It opens as soon as it is ready, without another countdown. A match with nobody connected for 30 minutes is set aside. A lost worker resumes from its journal three times before the match is set aside with an error. A restarted service resumes the match it was running.

**Open game** creates a code that works once within ten minutes. The link `chm://join/CODE` hands it to the launcher, which trades it for a token limited to that player and room. [RoomPlay.cs](../launcher/Multiplayer/RoomPlay.cs) then shows the room over Civ V's main menu, sends the ready button and loads each map the server assigns. The match starts ten seconds after everyone is ready. The same running game follows a remake or returns after leaving.

Civ V loads its game core only when it starts, so it can stay open between rooms while they use the same match build. The launch button then reads **回到游戏**. It brings Civ V to the front and opens the player's room if the game is not in it yet. After a finished match every game shows for ten seconds that it is over and then returns to the main menu, whatever ended the match. The launcher asks for that and `RoomScreen.lua` does it. A player who was voted out or replaced goes there too, while an eliminated player may stay until the match is over. The finished room's screen has a **Main menu** button that closes it. The next room appears there with its Ready button. Any other build needs a new start: the normal mod, plain BNW instead of CHM, or a newer match build. The button reads **重启并进入** and asks first, because the player may have an unsaved game. Civ V answers a request to close with its own question, so the launcher ends it three seconds after the player's yes. It then puts the player's mods back, installs the match build and starts Civ V again. A game with the wrong build has no Ready button. [LauncherReturnTest.cs](../tests/LauncherReturnTest.cs) runs all of this in the real window with a stand-in for Civ V.

**Launcher 2.0** has two WebView2 views in one window. Its own [pages](../launcher/ui/) are inside the EXE and send named commands to [Launcher.cs](../launcher/Launcher.cs). The website lies over the match page as a second view, which [LauncherWeb.cs](../launcher/LauncherWeb.cs) keeps on the website's own address. It can only name the player's room and hand over a room code. **Launch game** asks the website to start. The website answers with a code, or shows the player in a new room what is still missing. A player without a room gets Civ V with the normal mod, updated first. If the website can't be reached, the installed version starts. Without WebView2 a small native window updates, launches and reports problems, and website links still open the game. The pages are tested in Chromium. The window with real WebView2 has not run on Windows yet.

During a match the launcher runs the network helper, because Civ V's own multiplayer only connects players through Steam and its program can't be changed. Closing the window then only hides it. It puts the player's mods back and closes after Civ V has exited. Starting it again brings the window back. If the launcher is ended by force, the helper ends with it, and the match treats the player as absent until they open the game from the website again. [LauncherClosingTest.cs](../tests/LauncherClosingTest.cs) opens the real window for this.

The launcher starts Civ V through Steam with the player's own settings. **画面设置** beside the launch button changes the video options of Civ V's menu in the settings file of the DirectX version that ran last ([VideoSettings.cs](../launcher/VideoSettings.cs)). Civ V numbers its fullscreen modes per graphics card, so a fullscreen resolution can only be picked in the game.

The room looks like Civ V's own staging room. The player's own slot is on top and the others follow in the order they joined, because the sides are only known once capitals stand. A ready player's slot is green. The room's settings are on the right and its chat, shared with the website, is at the bottom. It fits Civ V's smallest window, where long lists scroll. The launcher sends each typed line under its own mark, so a line repeated after a lost answer appears once. A running game does not load this chat box. The message names up to two players who are not ready and counts them beyond that. The launcher also gives the running game each player's website name by civilization. The player list, connection marks, chat and match notices use it. Two players with the same civilization appear by seat number. An eliminated player waits for the others to finish and still follows a remake.

[custom.json](../server/web/custom.json) holds the tournament's original map and rules for each match size. The administrator can set other ones for new rooms. [tournament.py](../server/multiplayer/tournament.py) has the same originals for test matches, and a test compares the two. Every seat plays on Deity. A seat is the engine's player number, from 0 up to 7.

One decision settles at most two moves. When more players click in the same 20 ms window, the server draws one random order, settles the first two and names the others in the entry's `waiting` list. Their clicks follow at once with the same presentation time. An entry's `eliminated` list names every player who fell with it. The others play on. If the last player with an open turn falls, everyone left compares their game before the turn advances. A match ends when one side has no player left.

An eight-player match on the Standard Pangaea with 16 city-states and barbarians passed on 29 December 2026 with the match service limited to 768 MB and no swap. Its peak was 311 MB, over two maps and a remake. The server's processes together stayed near 240 MB. The match played three turns. A server game alone then ran 120 turns of the same map with eight idle one-city players: a turn change took at most 0.37 seconds, a save about half a second, and the game core grew by 6 MB. Full empires late in a game were not measured.

The [PC test](../tests/mp_probe/PcTest.cs) passed on 29 December 2026 in one retail DX11 game, with and without EUI. The match build ran in the normal Civ V folder, the main menu showed live room data, and the running game loaded two more maps without returning to the menu. No server or second player took part.

#### Tournament and custom rooms

A room is a tournament room or a custom room from its creation, and keeps its own copy of the settings and draft. A tournament room shows them all greyed out. Its creator can only switch the turn timer, and the match still counts. The administrator can change any room. Each map keeps the settings it was made with, so a change during a match waits for the next map, except the timer.

A custom room starts from the tournament settings of its size, so on Deity. Its creator can change the map, rules and draft until everyone locks in. Each change clears the lock-ins, and a player confirms the exact revision on their own screen. Custom matches never count towards scores, the statistics page or the totals on player pages. A finished one keeps its own match page, linked from its room.

- [custom.json](../server/web/custom.json) lists every choice, with the game's own names. [build_custom.py](../server/web/build_custom.py) makes it from the game's database and text. [custom.py](../server/web/custom.py) refuses anything outside that list.
- The match server receives every map's checked settings in `match.json` as `settings` and `mod`. [game_setup.py](../server/multiplayer/game_setup.py) looks every name up again in the game's database and writes the new-game file on Linux, for both kinds of room.
- A draft deals pools from the room's own ban list, or lets everyone pick freely without repeats. Each account can save its settings and its drafts as presets.
- A later starting era begins on a later turn, such as 125 for Medieval at Standard speed. The clock and the remake limit count from there. From the Industrial Era on there is no religion.
- The game drops city-states that don't fit, so a small map can have fewer than asked for.
- Tournament rooms play without the World Congress and so without a Diplomatic Victory. Its founding still introduces everyone, on Civ V's own conditions: someone has met every major civilization and someone has Printing Press. A custom room can turn it back on.
- The seats act in a new random order each turn. Civ V goes through the players by number, so the first seat would win every wonder that two cities finish on the same turn, and its automated units would move first. A turn now opens in the drawn order: production, gold, culture, research, spies and faith of one player, then of the next. Automated units and players the AI stands in for follow the same order. Every copy works it out from the seeds in the match's save and the turn number, so nothing is sent or saved. An absent player's AI still finishes before the people begin, as AI players do in Civ V.
- `mod` is `chm`, or `bnw` for Brave New World without the mod. A custom room's creator chooses it. `MODS` in custom.py can switch either off.

| Left out | Why |
|---|---|
| Turn order, Pitboss | The match server only runs simultaneous turns |
| Quick combat, quick movement | The match server's scripts switch these on for every match |
| New random seed, random personalities | Only for single player or computer opponents |
| Premade maps such as Earth | The server package has no `.Civ5Map` files |
| Map packs and downloaded scripts | Not every player has them. Whether a retail game loads such a save is untested |
| Hidden options such as no science | The game's own setup screen does not show them |
| World sizes below the player count | The game gives those sizes fewer seats |

Policy Saving is a choice in custom rooms and off by default. Tournament matches never have it. Civ V's reminder then blocks End Turn from the turn on which a policy comes due until one is chosen, and the server refuses such an End Turn too. Culture gained during the turn asks on the next one. The clock still ends the turn, and the culture stays.

#### Clock, votes and absent players

[match_rules.py](../server/multiplayer/match_rules.py) runs the turn clock, pauses, votes, absent players and the end of the match. The clock uses the engine's automatic timer lengths, or a custom room's fixed seconds or no limit. Only the server decides when time is up, and the clock stands still while the match is paused.

**Lag.** Nobody waits for a slow connection during a turn. A late click joins the first window still open, up to a second after it was made. A turn opens once every connected game has reached it, so there a slow player does hold up the others. The server measures each player's round trip from its three-second presence update and the answer, leaves out the time its own game was working, and sends all of them to every game. Civ V's player list shows them in its ping column, EUI's ribbon in front of the score. An update without an answer raises the number at once. After 15 seconds without one the player counts as absent.

| Chat command | Effect |
|---|---|
| `/pause`, `/unpause` | Any player. `/unpause` also ends the wait for an absent player |
| `/remake` | More than half of the connected players, before turn 15 (1v1, 2v2) or turn 20 (3v3, 4v4). In a 1v1 both must agree |
| `/ff` | Concede, by more than half of that side's connected players |
| `/draw` | End without a winner. More than half of the connected players of each side must agree. The match is shown as a draw and not scored |
| `/kick NAME` | More than half of the other connected players. Not in a 1v1. A Deity AI takes the seat for good |
| `/yes`, `/no` | Answer the running vote. There are buttons too |
| `/time` | One more minute for this turn, three times a match for each player |
| `/claim` | Win once every opponent has been gone for five minutes |
| `/who`, `/help` | What each player is doing, and this list |

- A vote is cancelled after 30 seconds. It never blocks an order, not even the starter's.
- When a player drops, the match waits up to two minutes. Then Civ V's own AI plays the seat on Deity from the next turn on. The player gets it back at the turn after they return.
- An AI that plays for someone starts no deals, peace or war with another civilization of its own accord. A removed player's AI does go to war with the whole other side. People on its old side may declare war on it. It doesn't keep its side in the match.
- A turn can't hang on a player who returns just as time runs out. The rules passed 882 simulated returns within six seconds of zero. The same with real game copies is still to do.

### Chinese text after a remake

A remake loads the new map in the running Civ V, by decision. After the first real one, Civ V crashed at `CivilizationV_DX11.exe+0xd76d9`. That address is in the game's own font code (`FGXIMEFont.cpp`), which draws every label when the language uses the extended font, as Chinese does.

The code asks Windows for the width of each new character with `GetCharABCWidthsI`, or `GetCharWidthI` for a bitmap font, and never checks whether the call succeeded. After a refusal it copies the character with whatever number was in memory and runs off its buffer. No SimHei character is too wide for its cell at the sizes Civ V uses, so a refused call is what remains. Windows refuses when another thread is drawing on the same context. That happens in the game: Alan's log of 30 December 2026 counts 14 refused calls in one match.

[FontGuard.cpp](../tests/mp_probe/FontGuard.cpp) is in both match cores. While the core is loaded, the game's two calls go through it. It tries a refused call again and never returns a width beyond the buffer. It changes the running process only, and does nothing if the program does not import both calls. It writes `Logs/CHMFont.log` at the start and whenever its counts change. That log is the evidence to look for after a remake. [font_guard_test.cpp](../tests/mp_probe/font_guard_test.cpp) checks it without the game.

The first guard answered 0 when Windows refused for too long. In the first match with it, on 30 December 2026, both players crashed when they rerolled a card. Both dumps show Civ V uploading a font picture 0 pixels wide and 14 high, and a division by zero in NVIDIA's driver (`nvwgf2um.dll+0x5b5ff5`). Civ V uses a width without checking it for 0 either. The guard then waited longer and never answered 0.

That was not the cause. Alan's game crashed the same way after a reroll on 30 December 2026 (`nvwgf2um.dll+0x59ac8e`, a picture from column 868 to column 868) although the log shows that every width was good. Civ V lays out text on one thread and draws new characters on others, without a lock. When it adds a character it first marks the cell for drawing and only then asks for the width (`0x4d78ce` and `0x4d78fc` in the DirectX 11 program). Another thread that draws all marked cells in between (`0x4d7d20`) finds a width of 0, because the table starts empty. A reroll brings many new characters at once. The guard's own waiting made that gap longer.

[font_race_test.cpp](../tests/mp_probe/font_race_test.cpp) runs these functions from a local copy of the game's program on two threads. With the old guard 14,488 of 36,144 uploads were empty. Now the guard marks a cell only when it is complete, by redirecting the two calls that add a character, and lets one thread at a time use the drawing context. In 15 seconds each with one and two drawing threads, none of 1.7 million uploads was empty and Windows refused nothing. The guard finds the place by its code, which is the same in the DirectX 9, DirectX 11 and tablet programs, and changes nothing if it is not there. The first line of `CHMFont.log` says whether it was found. **Not yet seen in a real game.**

On 31 December 2026 Alan's game crashed twice in match 19, at 04:48:59 and 04:58:16 PST, with the same dump. The place Civ V reports (`ntdll.dll`, a lock that no longer exists) comes from closing down. The cause is further up the stack. `sampleView` reads the player's view after every order and freed its Lua thread each time. Civ V's `FreeLuaThread` collects all Lua memory at once (`0x77740e` in the DirectX 11 program), about once a second in a match and hardly ever in the base game. While collecting, Lua shrinks the stacks of idle scripts. Windows refused to shrink a block (2,304 to 1,248 bytes, then 1,728 to 960), Lua treats that as fatal outside a protected call, and Civ V called `exit`. Memory was not short: the dumps show the same use as earlier ones. Why Windows refused is not known.

The check now keeps one Lua thread and its compiled script. [LuaGuard.cpp](../tests/mp_probe/LuaGuard.cpp) also stands in for the game's Lua memory function while the core is loaded. When a block cannot shrink it stays where it is, which is always large enough. It writes `Logs/CHMLua.log` only after a refusal, and says whether a new block of that size was available. [lua_guard_test.cpp](../tests/mp_probe/lua_guard_test.cpp) runs both ways with the game's own `lua51_Win32.dll`: one refusal ends the program without the guard.

The server also refused every move of two or more tiles onto or across a ruin or a barbarian camp, a limit left from the first prototype. In the same match both players clicked a ruin two tiles away in vain, and the turn timer ran out. Such a move is now accepted. Its arrival is checked after native play, as for a move into fog, because a reward can end the move, replace the unit or show new ground ([launcher_live_ruins.py](../tests/mp_probe/launcher_live_ruins.py)).

The End Turn button never showed that it was waiting in that match, and a second click did not take the turn back. Civ V loads a match as a local game, so `PreGame.IsMultiplayerGame()` is false there, and both interfaces ask it first. The earlier test had replaced that answer. The button now asks the server's turn only ([join_ui.py](../tests/mp_probe/join_ui.py), [launcher_live_ended.py](../tests/mp_probe/launcher_live_ended.py)).

### Plain Brave New World

A room with `"mod": "bnw"` in its `match.json` plays Brave New World's own rules. The server authority, corrections, turn gate, room screen, chat commands and recorder are the same as in CHM. There are no cards, balance changes, art or sounds.

`tools/build.py --mp-bnw` applies the [match hooks](../tests/mp_probe/hooks.py) to the original SDK. Where the hooks ask about cards, small [stand-in headers](../native/integration/plain/) answer that there are none. Reports have no draft and an empty pick list, so the coordinator needs no second protocol. The build ID ends in `-bnw-mp-probe`, which tells the two cores apart everywhere.

The server package holds both cores. CHM's is at the top and the plain one is in `bnw/`. Both start from the same stock database. Only CHM's core adds its rules, from the SQL file beside it. For players, `join_ui.py --build build/mp-bnw` makes the folder that takes CHM's place in `HextechMayhem`.

Civ V keeps the last modified rules in `cache/Civ5DebugDatabase.db` in the player's Documents folder, and the plain core refuses to start on rules that still hold CHM tables. Before a plain match the launcher renames that one file to `Civ5DebugDatabase.db.chm-aside`, replacing only an earlier copy of that name. It leaves a cache without CHM tables alone. If the file is in use, it says so and does not start the match. CHM needs nothing here, because its core adds its own rules whenever the cache lacks its exact build.

**Unproven.** Civ V should build a new cache when the file is missing. Only a first plain start in a retail game can show that.

### Match numbers

The match server's game writes a line to `live/CHMSpectator.jsonl` for every hit, purchase and forced disband, and one for everything the players own as each turn ends. When a match ends, [stats.py](../server/web/stats.py) reads that ledger once. The match service saves player totals in `match_stats` and a compressed turn report in `match_reports`. If a recording is missing, the match still gets a result. Keep the recording files for recovery and future analysis.

Open a match from the scores or a player's history to compare players and teams. The overview and ordered augment picks describe the finished match. The other tabs share a turn slider and player selector. Combat, production and spending can cover one turn, the last ten or everything up to that point. The final open turn includes spending and battles through the end of play. Empire values come from the last completed turn, or from the opening if the first turn never ended. Selecting a point in a graph moves the slider. A game without a report still shows whatever summary was recorded.

| Number | Definition |
|---|---|
| 战损比, loss ratio | Enemy production destroyed ÷ own production lost, as on the [broadcast](../tools/spectator/battle.js). ∞ without losses, – without either |
| Production destroyed and lost | Production cost of each combat loss between players at war, for its owner at that moment. Units disbanded by a gold deficit are losses without a killer. Captured units, city-states and barbarians don't count |
| Overall ratio | The sum destroyed ÷ the sum lost over all counted matches. Ratios are not averaged |
| Gold and faith spent | Every charge the recorder reports, including deals, gifts and upgrades, to the end of the match |
| HP ratio | Damage dealt ÷ damage received, with the same zero rules as the loss ratio |
| Military share | Production applied to military units ÷ all applied production. Overflow counts when used. Purchases and free units contribute nothing |
| Cities, population, technologies, science, units, production, ruins | As the last complete turn ended |
| Augments | The picks in the game's own history, from the last full player list in `CHMWorld.jsonl` |

Remakes and voided matches have no public report. Voiding a match preserves its stored numbers and excludes them from the standings. Imported and manually entered results still count as won or lost by player and match size. They have no recorded turns.

To fill in missing reports and picks from earlier recordings, run `python3 -B server/web/backfill.py DATABASE MATCHES` under the account with access to the database and numbered match folders. It previews changes without writing. To apply them, add `--apply --backup NEW_DATABASE_COPY` with a fresh path for a private SQLite copy. The tool verifies that copy before writing and preserves every existing pick list and report. Scoring and aggregate statistics use the updated numbers on the next request.

Participants can [export a multiplayer save](multiplayer-saves.md) from a finished match. The daily database backup keeps the results and reports. The separate [recording backup](../server/recordings/README.md) includes the raw journals and game logs. It stays disabled until the operator mounts the data drive and enables it.

A match continues from its last checkpoint, which is saved every tenth turn after that turn has opened. The game then counts from zero and plays the later orders again. By then the turn already has its production and any deficit losses, and neither happens again. The game therefore writes a `saved` line with each save. The reader returns to the first one of that turn. Later saves of the same turn are for players who join it. [ledger_from_website.py](../tests/ledger_from_website.py) crashes a real match on the checkpoint turn, sets it aside a turn later, and compares the saved numbers with one uninterrupted run of the same orders.

赛事统计 (`#/stats`) is for the tournament. A switch in the panel's 积分 section closes and reopens it. While it is closed, the server refuses the request and the website shows no link. Scores, player pages, match pages and saved numbers stay.

Augment names on the website come from `server/web/cards.json`. Run [build_cards.py](../server/web/build_cards.py) after a card is added, renamed or moved to another tier. `tests/test_match_stats.py` fails until then.

### Spectators

The room page and the admin panel link to a live map of the running match. There is no delay.

The server's game writes the map and each player's sight about once a second, with no observer seat ([live_view.py](../server/multiplayer/live_view.py)). It works in steps of a few milliseconds and stops while an order is waiting. [live.py](../server/web/live.py) reads those files and cuts them down before anything is sent. The page uses the drawing code of the [local observer](../tools/spectator/).

- A player in the match sees the shared vision of their own side, with fog and unexplored land. They see their teammates' cards and stats and none of the enemy's. Before sides are decided they see only their own vision.
- Everyone else signed in can switch between the full map, the west side's view and the east side's view.
- The administrator can always watch from the admin panel.

A side's view never holds hidden or invisible units, unexplored land, resources nobody there can recognize, or the yields of other civilizations' land. Enemy cities show what their banner shows in the game. Remembered land keeps its last look.

The website and the panel need `--matches` with the match service's folder, and read only `live/` in it. Pictures and names come from [build_art.py](../server/web/build_art.py). Give it the database cached by a game that has run this CHM build, because the pictures go by its numbers.

The recorder left the save identical over 60 turns of a 1v1 and over 44 turns of two human seats among 16 city-states and barbarians. A turn-92 save with eight computer civilizations plays on differently with it, but also with an empty script callback on unit moves. That fault is in the game core and its cause is not known. Late 3v3 and 4v4 matches, which have city-states, are untested. On that late map a step took 6 ms, with 90% under 11 ms and the longest 30 ms.

#### Watching in Civ V

The administrator can also follow a match inside the game. **进入游戏观战** in the panel makes a `chm://join/` code. It works once, for two minutes, and only the panel's process can make one. The launcher follows the room as a player's would, also to a new map after a remake.

A watching copy has no seat. It uses Civ V's own observer mode in the last civilization slot, which no match fills, so no player's state is touched ([BoundSeat.cpp](../tests/mp_probe/BoundSeat.cpp)). It loads the server's last checkpoint, replays the orders since and then gets each order when the players do. The checkpoint is at most ten turns old. The server doesn't save for a watcher, because a save holds the match for about 0.3 s.

[match_watch.py](../server/multiplayer/match_watch.py) gives each watcher its own writer. The match never waits for one, never counts one and takes no player's order from one. A connection that stops reading is dropped after 15 s. The players' own state checks supply the answers for the watcher's checks. A copy that differs loads the match again. Players get one chat notice.

A watcher reads the public chat and can write to everyone or to one player, as "Administrator". The players' chat list has an entry to write back in private. `/pause`, `/unpause` and `/who` work there too. A side's own chat and private lines between players stay hidden from the watcher.

In a tournament match the watching copy also has the developer panel. Each click asks the server, which adds or removes the augment between two decisions, also during a pause. The order is `duel regent SEAT 3|4 VALUE` in the journal, so every copy, a returning player and a restarted server repeat it. Every player is told. The game refuses what a player can't have, and S66 stays in place while Civ V plays its three turns. The save's mark decides whether the panel shows (`CHT-` instead of `CHW-`), and the server checks the kind of match again on each click. A player who types the same words gets "Unknown command".

The panel does the same without a watching copy. **修改海克斯…** beside a running tournament match lists what each player holds, taken from the live map, and sends an `augment` order with the seat, card and round strength (0 removes the card). The match service checks the seat and card and that the match has the tools. The game then decides, and the panel marks an order it refused.

Match builds contain the observer panel, but the game DLL opens the map only for the server's watching connection. A player who changes a slot in their own copy sees nothing more. As before, every copy holds the whole match in memory, so this doesn't stop a modified DLL.

In local tests, a copy that joined on turn 12 followed 109 turns, mostly played by the AI. All 109 worlds and 436 player views matched the server. In a real two-player match the watcher joined in the middle of a turn, left, returned while a player was away, moved to a remake and saw the end ([watch_match.py](../tests/mp_probe/watch_match.py)). In the same match the administrator chatted with both players and changed augments from both the watching copy and the panel, and the server's game was killed and repeated all 68 orders in under two seconds. [watch_copy.py](../tests/mp_probe/watch_copy.py) `--augments` changes random augments every turn: over 1,000 changes on more than 160 turns left server, players and watcher equal. Alternating blocks of 96 orders took a median of 48 ms with and without a stuck watcher. This has not run in the real Civ V yet.

### Administration

The [admin panel](../server/web/panel_server.py) is a separate process on the server's loopback address. It opens through an SSH tunnel with a single-use ticket. The public website has no administrator account or action.

The panel can change every setting of any room. Once a map exists, new settings wait for the next map and only the timer applies at once. It also sets the tournament's defaults for each size. Its orders to a match (pause, resume, timer, computer, restore, remake, end) go into the `controls` table through [controls.py](../server/web/controls.py). The match service copies them to `controls.json` in the match's private folder, and [match_rules.py](../server/multiplayer/match_rules.py) runs each number once, also after a restart. Players get a chat notice for each.

- **Computer** hands the seat to the Deity AI and bars the player until **restore**. It uses the reversible hand-over for absent players, so the side stays in the match and no war is forced. Restore also undoes a vote kick.
- **Timer** restarts the current turn with the full new time. A turn whose time was already up finishes closing.
- **End** names a winning side or none. A match without a result is shown in the history and not scored. A saved match can be ended without starting its game.
- **Score changes** apply from that moment on. Taking points away stops at 950, as a loss does, and the change shows what it really took. A later reset wipes them. The player sees the amount, reason and date.

### Server installation and match builds

**Installed on Aliyun on 29 December 2026.** [server/deploy](../server/deploy/README.md) installs the website, the match service and the panel beside the update service. Each has its own account, and the website and the matches have no network of their own beyond one public port each. A failed update is taken back.

Starting with Beta 1.0.25, the stable launcher installs one CHM package for offline single-player, regular multiplayer and website rooms. **Mod & settings** uses the CHM entry in `/api/builds` for updates. A room invitation or exported multiplayer save can request an exact older build. The launcher verifies the signature of `releases/CHM-Match-BUILD.zip` against its matching JSON. The old `latest.json` channel carries a Stock copy of the same DLL for earlier launchers.

The installed game stays in place. Launching it for local play works offline. Return to the menu after a match to join another room with the same build in the running Civ V process. Room codes and seats can change. Switching between CHM and plain Brave New World, updating the loaded DLL or returning to a match pinned to a different build requires a restart. Close Civ V and choose **Restore my mods** to bring back the setup the launcher put aside.

For a manual installation, use the launcher to save a Stock or EUI ZIP from the same [signed package](../tools/match_package.py). Close the game, restore managed mods and move conflicting mods and the previous `HextechMayhem` directory aside. Extract the ZIP directly into `Assets/DLC` and verify the installation in the launcher. EUI needs an existing compatible `UI_bc1` directory. For Stock, move `UI_bc1` aside. The player manages files installed manually. Civ V still needs write access to its own profile.

## How an order should work

1. An isolated process on Aliyun owns the match and its journal. Each game connects for one seat. The server's game core checks each action against the CHM rules, map, save and random state. A client can leave or rejoin without transferring control to another player.
2. Show turn openings and newly revealed information at a common time. Give immediate local selection and targeting feedback. Hold contested state changes until the server confirms them.
3. Translate each click to server time. Resolve earlier 20 ms windows first. For competing legal actions in the same window, draw random priority once on the server, one entry per player. Record the order for replay. Repeated clicks give no extra chances.
4. Apply the first valid command and check the next against the resulting world. One warrior can collect a ruin. A dead archer cannot shoot. The server sends the accepted sequence and outcomes, and each client applies them once.
5. Compare the relevant game values at the same command. If a client differs, send just that client a correction tied to the turn, command and affected objects. Apply it on the game thread before the engine checks that state. A late reply must never undo a newer move.

Pitboss is useful as a reference for persistent sessions. A persistent host alone does not provide the per-client repair path. The private DLL holds supported retail commands until confirmation. Each unsupported gameplay path needs its own review before a public release.

## Timing decision

The **200 ms effective latency** target runs from click to a shared visible result. Ping means round-trip time. A symmetric 50 ms connection takes about 25 ms each way and a 150 ms connection about 75 ms. Adding the same delay to packet arrivals would retain the faster player's 50 ms advantage.

For a window covering 100 up to but excluding 120 ms, the midpoint is 110 ms. Accept eligible commands through 210 ms and schedule the visible result for 310 ms. This gives roughly 190–210 ms from click to result depending on the click's position in its window. A command at 119 ms precedes one at 120 ms even if their packets arrive in reverse order. A missed cutoff cannot reopen a resolved contest. The prototype drops late entries. A live client will need feedback on such a miss.

### Measuring the clock

In a local three-core test, the default Windows Python 3.12 monotonic clock advanced in 15.625 ms ticks. With this clock the two launchers' estimated offsets disagreed by as much as 15.18 ms on the same machine. That is most of a 20 ms window. Switching the referee to `perf_counter` reduced the largest disagreement to 0.017 ms across the same 16 races. All eight spaced clicks by the higher-ping player won even though they arrived later. One of 32 results was ready 0.66 ms late. A high-resolution clock improves assignment to windows but cannot guarantee that an operating system will wake a waiting process on time.

### Opening the turn together

On Aliyun we ran the ruin and lethal archer contests at 50/150 and 150/50 ms with and without ±10 ms jitter. In each control the two automated players acted immediately upon receiving the start message. The faster link led by a median 51.03 ms and won eight out of eight. Matching the time of the click alone cannot undo this earlier view of the board.

When both games first verified the board and waited for one announced server time, the median click gap fell to 0.43 ms. All eight races entered the same 20 ms window, including the jitter cases. The faster link won two draws. These eight draws check window assignment. The larger simulation below measures the random distribution. Across 16 deliveries the median time from window midpoint to SDK dispatch was 200.16 ms. These timings exclude rendering. An interruption before the first turn's start was announced recovered in about 4.1 seconds with both local games intact.

## Phase 0 findings

The [local test host](../tests/mp_probe/README.md) loads a turn-zero Quick Duel save into independent Windows processes using the CHM BNW DLL. A second retail DX11 instance exited on the test PC. Two headless game cores ran together without Steam matchmaking. The test host activates two human slots for the contests, with simultaneous turns enabled. These are scripted inputs in copies of the same world.

### Fairness

Each cell below covers two selected random draws, one for each first actor. Both cores had to agree on the starting state, first order, rejected second order and settled result. Jitter was uniform from −10 to +10 ms independently on each direction of each connection.

| RTT for A / B | Jitter per leg | Ruin | Two 1 HP archers |
| --- | --- | --- | --- |
| 50 / 150 ms | None | 2/2 passed | 2/2 passed |
| 150 / 50 ms | None | 2/2 passed | 2/2 passed |
| 50 / 150 ms | ±10 ms | 2/2 passed | 2/2 passed |
| 150 / 50 ms | ±10 ms | 2/2 passed | 2/2 passed |

All 16 cases used the same click time at the window midpoint. The ruin disappeared and only the winner had collected a ruin. The surviving archer retained 1 HP. The game core executed the winning mission. The test script rechecked eligibility using game state and withheld the losing mission. Retail handling of two already queued orders remains untested.

In a separate [virtual clock test](../tests/mp_probe/windows.py), 10,000 draws were each replayed across the four network profiles. The 50 ms player arrived first in all 40,000 schedules. **Zero winners changed** with the same draw. A won 4,978 draws and B won 5,022. The test also covered duplicate input, reversed arrivals across adjacent windows and the exact deadline.

The smallest modeled margins were 6 ms before the input cutoff and 15 ms for processing before a returned result would miss display time. The model assumes synchronized clocks and zero processing cost. With one clock 1 ms early and the other 1 ms late, equal clicks split across windows at 2 of 20 integer millisecond positions. Measure clock error, asymmetric paths, scheduling and actual display timing before judging fairness on a live connection. Use server observations to bound allowable timestamps.

### Silent correction

All eight movement cases passed their expected checks. A deliberately perturbed warrior had 59 movement points while its peer had 60. Without repair, the SDK unit messages differed. With 0, 50 or 150 ms of added delivery delay, the client could repair the value, match the reference message, make a second move and reach turn 1. If a second move was already made, applying the newer result corrected −1 to 0.

The timing of repair matters. An early SDK check still detected the mismatch. Waiting for the confirmed result let the faulty client repair inside the move, before the first check. The host calls the SDK check manually. The later Aliyun trials also exercise city, combat and random-state differences. Retail timing remains open.

## Phase 1 findings

The [three-process test](../tests/mp_probe/authority.py) adds a headless match worker to the two Windows replicas. **Headless** means the worker runs the gameplay DLL without the Civ V window or renderer. The host executable and the CHM DLL are both 32-bit Windows binaries. Wine supplies the Windows runtime on Linux. The local experiment used Wine 11 under Ubuntu 24.04 in WSL 2 with the display disabled.

The coordinator starts three copies of the same save, verifies the initial turn, units, treasury and CHM draft, and times a simultaneous click at the midpoint of a window. It applies the simulated link delays in real time over loopback UDP. It orders the inputs and asks the worker to execute each in sequence. Only the accepted mission goes to the replicas. Each runs it locally and checks its result against the worker. The coordinator and sockets stay on Windows. Linux runs the game core through a pipe.

This initial local run measured when each replica finished applying the command. A timer held the test readout until the common deadline. The runner expected two inputs and reported a test failure if either missed admission. Later remote runs measure clock estimates, input capture and transport. Actual display timing remains unmeasured.

### Local results

Each run used the same 16 ruin and archer cases as Phase 0. Both random draws, the network delay samples, the accepted command and the rejected follow-up matched across all runs. Each contest gives two client readiness measurements. Decision time covers both orders, the bridge to the game core and sending the result, after the input deadline.

| Worker and storage | Contests agreed | Slowest decision | Latest client ready | Clients late |
| --- | --- | --- | --- | --- |
| Windows, two runs | 32/32 | 2.80 ms | 180.22 ms | 0/64 |
| Ubuntu under WSL, working files on the Windows drive | 16/16 | 224.57 ms | 401.81 ms | 2/32 |
| Ubuntu under WSL, working files on Linux | 16/16 | 2.58 ms | 180.98 ms | 0/32 |

Both misses came from one ruin contest. Moving temporary databases and logs onto Linux reduced median decision time from 8.41 to 1.84 ms in these runs. The stall did not recur. The small sample and varying background load leave its cause unresolved. Keep active match files local to the worker and measure long-tail latency over full matches.

The Windows game process peaked at 83.7 MiB working set. The Linux run with local files measured 143.3 MiB peak child RSS. Neither figure represents the total cost of running a match. Wine services, the coordinator and later turns require separate measurement. The latest Linux run released results by 200.64 ms on the test clock. These timings establish local feasibility for the two contests. Aliyun performance and silent repair in retail clients are still unverified.

### Aliyun test with two local clients

The actual Aliyun test machine runs Alibaba Cloud Linux 4 with two CPUs and about 1.6 GiB RAM. The experiment ran the coordinator and the game worker on that machine. Two independent Windows headless game processes on one PC connected through separate SSH streams, each bound to a different seat. The coordinator used the Linux clock, estimated client clock offsets and a fixed admission deadline. The four simulated link profiles added only the remaining delay after measuring the real route.

| Scenario | No added delay | 50 / 150 ms, both assignments | Same profiles with jitter | Latest readiness |
| --- | --- | --- | --- | --- |
| Ruin | 2/2 | 4/4 | 4/4 | 189.34 ms |
| Archers | 2/2 | 4/4 | 4/4 | 188.03 ms |

All 40 commands reached the server before their deadlines. Both replicas applied the correct mission in every contest before the common release time. The slowest server decision took 2.29 ms. The median of 280 clock samples was 8.83 ms, with a maximum of 240.59 ms. That spike occurred during calibration. A live session can still miss a deadline. Both clients used scripted input from the same PC and the results cover one small turn-zero map.

In separate tests, withholding seat 1's input or delaying it by 130 ms let seat 0 act at the deadline in both scenarios. Sending three copies of seat 0's order gave it one entry in the draw. No extra reward, shot or rollback occurred.

The temporary worker ran as a dynamic unprivileged user, with private networking, a read-only game directory and private storage. It had up to 65% of one CPU and a 512 MiB memory limit. The first run's service peak was about 411 MiB including file cache and Wine. The test opened no public port and used neither the launcher's signing files nor its deployment channel.

### Holding both missions inside the DLL

In a follow-up run, both orders entered the BNW `ResponsePushMission` handler on both clients. Each received its own order first. The test DLL stored the two missions without moving a unit or firing. The coordinator checked each submission against the corresponding seat's expected order on the server. The game core released the approved mission at the common deadline and suppressed both the losing order and any repeat of the winning order.

| Contest | Cases passed | Latest client readiness | Median click to applied mission | Full observed range |
| --- | --- | --- | --- | --- |
| Ruin | 10/10 | 181.28 ms | 202.03 ms | 201.08–202.64 ms |
| Two 1 HP archers | 10/10 | 181.65 ms | 200.62 ms | 199.89–201.08 ms |

Each row includes two draws on the real route and both draws with 50/150 ms and 150/50 ms RTTs, with and without jitter. All 40 inputs arrived before cutoff. The slowest server decision took 2.34 ms. Eight additional cases covered late, missing, repeated and altered submissions for both scenarios. A confirmation with an earlier sequence or a different target had no effect on the held orders.

These times end when the gameplay DLL applies the mission. They exclude the next rendered frame. Each run used one scripted window, with the possible orders known in advance and fixed draws for reproducibility. The retail executable's handling of delayed missions and its sync checks remains unverified.

### Holding the selection before native transmission

Each human seat now selects its own warrior with `Game.SelectionListMove` or issues a ranged attack with `Game.SelectionListGameNetMessage`. The SDK holds the mission before `sendPushMission`. The other player only needs the winning order. In four local controls, the normal path sent one native message, the held path sent none, and the winner produced the same 44-byte unit sync message after confirmation. Neither player emitted a unit delta while waiting.

On Aliyun both players finished all 20 selection contests with zero native sends, zero missed inputs and zero late decisions. The same draw kept the same winner after swapping RTTs and adding jitter. Median scripted selection to applied result was 201.86 ms for ruins and 200.43 ms for archers. The latest client was ready after 188.64 ms. All ten additional cases for missing, late, repeated, retargeted and wrong-seat orders passed. These trials still used scripted target positions.

## Phase 2 · Targeted repair on Aliyun

### The retail timing boundary

An existing retail two-seat log contained 103 complete synchronization intervals. All 229 outgoing city checks and 579 unit checks fell between receipt of the final `NetLoopBarrier` and the random generator check. The first city check had the same logged timestamp as the final barrier in all 103 intervals. The first unit check did so 102 times and followed by 15 ms once.

The median gap from the last `NetTurnAllComplete` receipt to the first outgoing city or unit check was 219 ms. In 26 intervals it was under 200 ms, with a minimum of 140 ms. **Resolve outstanding commands and repairs before releasing the final turn completion.** There is no reliable extra round trip after the barrier. These are packet timestamps from one earlier game. They cannot establish when the executable invokes the SDK, decides to resync or displays a reload.

Use the [timing analyzer](../tests/mp_probe/retail_timing.py) on an existing `net_message_debug.log`. It emits aggregate counts and timings without player names or packet contents.

The experimental server now holds the last player's completion until both players report matching views at the latest order. An action or disconnect invalidates the relevant previous approvals. A repeated completion leaves the held turn in place. On Aliyun the C# launchers waited 281 ms on turn 23 at sequence 75. The server accepted one matching report, held a second click, corrected production from 18 to 17 on the other client and released sequence 76 exactly once. The two game processes completed all 30 turns. The authority controls the headless barrier. A retail test still needs to verify that no native end-turn path bypasses it.

### Repair scenarios

For a discarded random draw, the client keeps a copy of the last agreed Civ V generator. Both clients report the synchronized seed with their seat views in the private test. When only the seed differs, the server advances a copy once to check that the client is exactly one draw ahead. A reply names the room, sequence, turn and both seeds. The client must still have the matching earlier generator and the observed value. It restores the copy, including call counts, before any result is used.

A larger gap is corrected the same way, but only when the checksums of all units, cities, tiles and players agree as well. Otherwise the player loads the match again. In a match on 1 January 2027 all six games fell three draws behind the server on one turn. Civ V also rates every other civilization for each human player. Nothing uses those ratings, but they took a varying number of shared draws. They take none now. What made the ratings differ is still unknown, so a computer civilization could still cause the same gap.

On Aliyun the unmodified `RandomNumberGeneratorSyncCheck` detected the injected draw in a turn-5 control. It passed on both repaired seats, including a second test on turn 11 where the first check was after repair. A repeat correction changed nothing. The server refused a report with both a culture difference and an extra draw. This cannot undo an already different combat, espionage or AI decision. The release design should keep private diagnostic state off public channels.

Two Windows processes simulated the same active player's world from the same save. The server issued one action and compared the clients' reports against its own game core. Only the client with the differing value received repair data. The other received a match acknowledgment. Both clients stayed in the same processes.

| Fault introduced on one replica | Withhold the reply | Apply the reply, then swap the faulty replica |
| --- | --- | --- |
| Warrior has 59 movement units instead of 60 | Its SDK unit message differed | Both runs matched the server's 44-byte message. The warrior returned to the original tile and reached turn 1 with 120 movement units. |
| Capital has 6 production instead of 5 on its first warrior | Its SDK city message differed | Both runs matched the server's 740-byte message. Turn 2 had 10 production, one queue entry and the same population. Repeating the correction did nothing. |
| Archer has 75 HP after a hit instead of 76 | Its SDK unit message differed | Both runs matched the server's 20-byte message. The archer returned fire for 26 damage and both archers reached turn 1 with 4 XP and 120 movement units. |

The movement reply in this test contains the DLL's 28-byte move result. The original city fixture uses a whole-point adjustment through the game's Lua API, checked against the turn, owner, city, unit and observed amount. Phase 8 also covers buildings. The server has no general rollback for a completed build, a different queue or a divergent combat result.

The damage fixture covers a living archer after combat has settled. The correction checks the current turn, owner, unit identity, type, tile and previous damage, then updates health through the SDK without displaying another damage number. A duplicate correction or a copy delivered on the next turn did nothing. A death, extra shot, different XP total or diverged random stream still requires a different recovery path.

**Compare the same simulation step.** Immediately after a move the SDK reports `ACTIVITY_MISSION` (6). On the next update it reports `ACTIVITY_AWAKE` (0). Comparing those steps produced different unit messages even with the right movement value. The remote test samples the settled step across all cores. The retail executable controls its own checks. A working headless repair does not yet guarantee the retail client will stay in the match.

## Phase 3 · Interrupted draft on Aliyun

The server checkpointed a pending draft after a reroll. One client lost its connection during the reroll and applied only that missing action on reconnect. The submitting client later disconnected without reading the pick acknowledgment. The coordinator replaced the game process, loaded the pending checkpoint and replayed the single accepted pick. Both original clients reached turn 1 with identical hand, revision, lock, gold and units. Repeating either input with its original revision had no effect.

Worker replacements took 3.8–9.3 seconds across the two runs. The surviving coordinator retained the accepted action list in memory. This was an orderly game-process restart, with the other client's channel kept open in the second run.

## Two human seats on Aliyun

Carthage and Rome completed 30 simultaneous turns with two Windows headless clients and a third game core on Aliyun. Each player saw a different opening hand. The CHM Lua API hid the other player's offer and reroll history. Both players picked before founding their capitals and again on turns 10 and 25. All six picks were recorded once. Retrying a pick at its old revision or sending the same end-turn twice had no effect.

The test added one production point to Carthage on turn 3 and to Rome on turn 13. Only the affected client received a correction. Both processes stayed open through turn 30. Capital population reached four and three respectively, with seven units each. The clients' individual readings of their cards, gold, units, culture, research, capital food and production matched the server after each repair and through the remaining turns.

The worker handled 96 ordered actions. Turn changes took a median of 23.93 ms and a maximum of 50.41 ms inside the server, excluding transit and rendering. The isolated service peaked at about 412 MiB including Wine and file cache. This was one Quick Duel game with scripted research, city orders and unit skips. The host supplied the two end-turn messages and waited for both before advancing. These checks cover the sampled values and private UI visibility. They do not prove equality of every field or prevent a modified client from reading its own memory.

### Coordinator loss during the second draft

The server now records each accepted duel action in SQLite before telling either player. In a separate Aliyun run the coordinator exited immediately after committing the first turn-10 pick. Both connections dropped. A replacement coordinator launched a fresh game core, loaded the original seed and replayed all 33 accepted actions. The clients kept their processes, reconnected and each applied just the one missing pick. Only the pending player needed a new submission. Both views matched again after 5.55 seconds, measured from disconnect detection. All six picks still appeared exactly once at turn 30.

The action log is private to the temporary Linux service. It survives a coordinator exit. Stopping the unit or rebooting the machine removes the runtime copy.

### Periodic checkpoints

Every tenth turn the experimental worker records the new save and the last accepted order in the same SQLite transaction. In a second turn-10 interruption on Aliyun it loaded a 461,288-byte checkpoint at order 32, then replayed one pick. Both clients caught up in 5.38 seconds. The game continued through turn 30 with all six picks present. On turns 1, 3, 13 and 29, each client's outgoing city and unit sync messages matched the server byte for byte. Each client sent only its own objects. The server handled AI objects separately.

A successful load is insufficient evidence of correct recovery. Check subsequent turns against uninterrupted play, including random draws and AI decisions. Checkpoints remain experimental until those checks pass on older worlds.

### Replacing the entire worker

We stopped the coordinator on Aliyun after committing the first turn-10 pick, copied the closed database into private staging, stopped its whole service and verified removal of the runtime directory. A new service with a fresh Wine prefix loaded the 460,269-byte checkpoint at order 32 and replayed order 33. Both local Windows game processes stayed open. They recovered in 38.16 seconds, including 4.84 seconds for loading the game and replaying the pick. Turn 30 ended with 96 accepted orders, six picks and all 31 sampled unit and city messages matching the server.

The operator transferred the database on the same machine. A lost machine or a crash before that transfer would still require storage outside the worker. A full replacement pauses the match much longer than an ordinary correction.

### Late-game reload differences

The local Standard Continents game used two scripted human capitals, six AI civilizations and 16 city-states. A turn-80 checkpoint had 35 cities and 140 units. Three fresh cores loaded it and replayed 62 orders through turn 100 with matching seat views. In an extended run, a turn-140 checkpoint had 41 cities and 180 units. All three reloaded processes agreed with each other but diverged from uninterrupted play.

* The SDK reads a spy's saved reassignment flag and then forces it on. After reload Germany sent a spy from Thebes to Memphis. On turn 145 this consumed eight extra synchronized random draws. Carthage's deficit roll changed from 38 to 55 and a warrior survived. Keeping the saved flag in the probe restored all 4,540 recorded draws through turn 148. Both seat views matched the original through turn 180.
* The espionage AI also appended saved history after 22 initialized player entries. Across two reloads, each of seven arrays grew from 44 to 66 to 88 elements. A record of two spies caught, most recently on turn 138, moved away from its player slot. Reading into the existing slots kept all seven arrays at 22 entries and preserved those values across two reloads. The reader still consumes old extra entries. Neither fix changes the save layout.
* A turn-139 reload exposed a separate AI decision. An old garrison candidate could be chosen for a Great Engineer's assignment during uninterrupted play. Loading cleared the temporary list and changed the next turn. The probe clears both candidate lists before selecting engineers. The same build then gave the engineer its own move in both runs. From turns 139 to 148 the two runs matched on all 5,101 synchronized draws and the inspected units, cities and spies. This correction changes the original AI's behavior when the stale entry would have won the assignment.

The combined fixes passed a new local 180-turn run. The turn-139 save was 999,151 bytes. Three fresh processes loaded it in 3.09 seconds and replayed 123 actions. All 42 inspected states from 139 through 180 matched the original server, including the synchronized seed and the measured AI, economy, spy, unit and city fields. The final map had 43 cities, 245 units and 13 spies. Median turn processing rose from 59 ms in the opening 20 turns to 965 ms in the final 20. This measures an AI-heavy game with small human empires.

### Standard map on Aliyun

The isolated worker ran 100 turns and accepted 312 actions with two local Windows clients. The coordinator exited after recording one player's completion at turn 84. It restored turn 80 from 871,590 bytes and replayed 14 actions. Both clients stayed open and caught up after 9.23 seconds. The recovered authority still required the other player's completion. Both seats' SDK messages matched on turns 1, 3, 13, 85 and 99.

A longer run reached turn 180 with 556 accepted orders and 18 checkpoints. It used Standard map dimensions (80 × 52), Quick speed, two human slots, six major AIs and 16 city-states. This is a scripted match. The humans found one capital each and keep training units. Both local Windows clients survived an interruption after the first End Turn on turn 84. Loading the turn-80 checkpoint and replaying 14 orders took 7.92 seconds on the worker. The clients caught up in 8.53 seconds. All 67 sampled human city and unit messages matched across turns 1, 3, 13, 85 and 179.

| Server work | Median | 95th percentile |
| --- | --- | --- |
| In-turn commands, 375 measured | 0.53 ms | 1.15 ms |
| All 180 turn transitions | 0.91 s | 2.42 s |
| Last 40 transitions | 2.09 s | 3.05 s |

Transitions include AI activity and a checkpoint every tenth turn. The slowest took 3.85 seconds. The interrupted order had no timing reply. Peak service memory was 402 MiB with a quota of 65% of one CPU. These times exclude client rendering and transit. The 200 ms command target does not apply to AI turns.

An uninterrupted Windows game core then replayed the same starting save and all 556 commands in the recorded order. Both opening views and all 360 end-of-turn player views matched exactly, including the random seed and public pick history. This comparison covers the reported fields. The separate local world comparison above also inspects hidden AI state.

## Phase 4 · Private launcher sessions

Two private builds of the C# launcher each started one local headless game and opened its own channel to Aliyun. Each launcher read its gameplay build ID and private hand from the local core. The worker rejected a wrong build ID. The launchers then applied 96 orders in sequence, ignored repeated orders and repaired one production error apiece. The turn-10 coordinator interruption happened after a pick was recorded. Both launchers replaced their connections and applied only the missing order while keeping their original game processes. The match reached turn 30 with six picks.

The experiment uses a console entry point and private SSH transport. The normal launcher build excludes both the test driver and the experimental session code. There is no player-facing server selection or public game endpoint. A live service needs player authentication and seat assignment independent of the administrator's SSH access.

With both picks submitted together, a broadcast can reach the launcher ahead of the reply to a state check. The launcher now applies intervening orders once, discards the stale comparison and checks again. A repeat Aliyun run exercised this on turn 3. During the turn-10 interruption one launcher recovered the recorded pick and retried its still-open hand. The other received both orders during catch-up. On turn 13 a single disconnected seat rejoined the same worker in 446 ms, caught up one order and repaired its production error. Both game processes completed all 96 orders through turn 30.

### End Turn while the coordinator is down

The private launcher now uses the SDK's End Turn button on one client and the Shift+Enter action on the other. The DLL waits after normal eligibility checks and before the native send. The launcher keeps the original request while the game checks the server result. A separate test confirmed that an open CHM hand blocks both inputs. Once both players have chosen, repeated presses produce one send. The headless host models the remote completion and the final all-ready signal separately.

During a 30-turn Aliyun trial the coordinator exited after acknowledging the last End Turn on turn 23. The server retained the pending request in SQLite. The replacement loaded turn 20 and replayed 11 actions. Both launchers rejoined at order 75 without repeating a move. The second client had already finished. The first client's send count stayed at 23 through the 5.94-second wait and a one-point city correction. Both had to verify their state again before order 76 released the turn. They finished with 30 native sends apiece, 96 orders and six human picks. The same run handled a double press before a checkpoint, a repeated pick and an unused random draw on each seat.

### When the SDK samples an order

A 100-turn Quick Duel on Aliyun delivered 312 orders, 12 human picks and 100 native End Turn sends per player. One launcher used the ordinary button and the other used Shift+Enter. On turn 20 the second launcher held its send for 266 ms while the server corrected one warrior from 1 movement point to 0. On turn 23 the first launcher held for 5.31 seconds through a coordinator restart and a production correction from 1,200 to 1,100 hundredths. All 12 outgoing unit and city messages in the two checks matched the authority byte for byte before release.

Sending the checks early exposed the incorrect unit value at offset 16 of 36 bytes and production at offset 408 of 740 bytes. Sending again after repair produced only 12 and 676 bytes. The first call consumes changes. A later comparison cannot stand in for the original check.

On Standard, a warrior had already reached (43,40) with −60 movement on both computers. An immediate check still found a different byte at offset 40 of its 44-byte record. The server saw an active mission while the client had finished it. The host now waits for the SDK to report no busy human units after the scripted moves. The first check then matched all eight original client messages, including that byte, without overwriting the unit's activity or movement. The server must finish processing the command before comparing it.

### Two simultaneous rooms

One room used both C# launchers and a second room used two Python-driven Windows clients. Each isolated Linux worker played 30 turns on the Quick Duel fixture and repaired the two injected production errors. The server reported at least 1.03 GiB of available memory in the one-second samples during the run. Free disk space fell to 3.1 GiB with two private Wine prefixes. All 20 local HTTP checks of the stable and development update endpoints returned 200 within 1.86 ms. The web and report services kept their original process IDs with zero restarts. Both temporary units were stopped after the run. This is a short concurrency check. It does not establish capacity for large or late-game matches.

### Selected orders through the launcher

Two private launcher processes on Windows each held one seat on Aliyun. The DLL sent its selected mission to its own launcher over loopback. Each launcher timed the submission using its estimated server clock and returned the winning command at the shared deadline. The DLL polled for the result during the game update. The test script supplied the selection triggers and verified the results.

| Trigger to resolved game update | Cases | Median | Range | Smallest time left before release |
| --- | --- | --- | --- | --- |
| Warrior entering the ruin | 5/5 | 201.52 ms | 201.42–203.41 ms | 13.91 ms |
| Lethal ranged attack | 5/5 | 200.85 ms | 200.77–201.01 ms | 19.83 ms |

Each contest used the measured route and four mirrored ping profiles. All 20 inputs were admitted. Swapping pings preserved the winner for each fixed draw. The launcher timestamped the order when it received the local packet, about 5–6 ms after the scripted trigger in the median case. These timings exclude rendering. A separate two-window test confirmed that a window with no winner leaves both units untouched and that a subsequent unarmed move still works.

### Independent click timing

In 16 additional Aliyun contests the server announced no start time or priority seed. The two launchers timestamped their own selections. The server used the earliest eligible 20 ms window and drew a random order only within it. The two scenarios each used four mirrored 50/150 ms profiles with and without ±10 ms jitter. Each profile included a near-simultaneous case and a case giving the higher-ping player an earlier click.

| Scenario | Earlier high-ping click arrived second and won | Same-window draws | Split near-clicks |
| --- | --- | --- | --- |
| Ruin | 4 of 4 | 3 | 1 |
| Two 1 HP archers | 4 of 4 | 4 | 0 |

The measured head starts were 24.77–28.25 ms. All 32 inputs arrived by their own cutoffs. All 32 replies were ready before release, with 2.63 ms to spare in the tightest case. Winning selections took 192.38–209.65 ms from launcher receipt to application in the game core. Both clients use the same release time, so a later click can see the result sooner relative to that click. These timings exclude rendering.

The window boundary matters. Two ruin selections just 0.73 ms apart landed on opposite sides of a boundary. The first won outright. Estimated clock offsets on the same PC differed by up to 1.16 ms. The higher-ping player won four of seven random draws, a sample too small to estimate a win rate.

### A destination chosen by the client

For adjacent land movement, the server now receives the selected hex and asks its own game core whether the unit can enter it. Both test warriors have the same unit ID. The server binds each order to the connection's seat and checks the unit inside that player's roster. Passive players receive the result without sending an order to the referee.

On Aliyun the launchers submitted 24 moves across 15 windows. Both players can move in a single window when the targets are independent. The second can also enter a hex vacated by the first. Two players choosing the same empty hex produced one winner each across the two draws. One empty window changed neither unit. The server accepted 22 moves and the launchers delivered each ordered pair in one local datagram. All 16 paired movement messages matched the referee. Across 30 client observations the median time from the scripted trigger to the game update was 200.54 ms, ranging from 200.24 to 200.95 ms.

### Lost result after a successful move

The worker closed one client's channel after executing a movement window and before broadcasting its decision. The affected client retrieved the exact decision using the current room and sequence. The mover, a watcher, the winner and loser of a contest and the second mover in a pair each recovered without a new submission. Both games continued through the next window in every trial. All 16 movement messages matched, including a case with a simultaneous one-point correction.

The interrupted client took 1.07–1.14 seconds from click to update. Reconnecting after detecting the closure accounted for 460–525 ms. The unaffected client's update stayed near 200 ms. This test covers a lost reply while the worker still holds its latest movement decision. Earlier movement windows do not yet have the duel's durable replay history.

### Movement correction during the same game update

Each approved step includes the server's remaining movement. The DLL checks this value immediately after running the move, before returning from the game update. One extra 32-bit integer suffices for this specific error.

On Aliyun we injected 59 instead of 60 on the moving player and then on the observer, reversing roles for the second pair. All four errors corrected in that update. Both clients agreed on the return step without a reload. The moving player's first outgoing unit message matched the server byte for byte in all 12 clean or repaired steps. With the correction withheld on each mover, byte 16 of the 44-byte message still read 59 on the client and 60 on the server. Only the mover emits this unit message. The observer check reads its game state directly. Across all 28 client observations the median trigger-to-update time was 200.46 ms, ranging from 200.24 to 201.66 ms.

These tests explicitly sample the SDK after dispatch. A retail game must still demonstrate that the correction beats its own synchronization checks and prevents a visible reload.

### A Standard match with manual controls and selected moves

Two private launchers completed a 150-turn Standard match on Aliyun with 466 recorded orders, 16 human picks and exactly 150 native End Turn sends per client. When the channel was closed before submission on turn 2, the launcher retried once. On turn 7 the worker had accepted the click before the channel closed. The launcher applied its receipt without sending another click. A restart while the last player waited on turn 23 replayed 11 orders after the turn-20 checkpoint. All 14 unit and city messages sampled across the two held turns matched the server.

The next run included two windows of client-selected movement on the same Standard seed. Each seat selected its own warrior, ID 24576. On turn 22 both moved to an adjacent hex and on turn 23 both returned. The worker committed each ordered pair once, including its remaining movement. The first priority orders were 0 then 1, followed by 1 then 0. Three uninterrupted releases took 200.81–201.45 ms from the scheduled midpoint to the local game update. Seat 1 discarded the return receipt, reconnected and applied its missed decision once at 729.74 ms.

That turn also tested a different warrior. A legal terrain cost left it at −60. The worker repaired a one-point drift from −59 to −60 before comparing the first SDK messages. The coordinator then restarted during the pending city check, replayed 13 orders from turn 20 in 5.66 seconds and kept the last End Turn on hold for 7.11 seconds overall. Both clients retained their processes. All 14 sampled messages matched, totaling 4,440 bytes. The match finished 100 turns with 314 recorded orders, 12 human picks and 100 sends per seat.

Across the 100 shared turns the two trials made the same picks in different arrival orders. Comparing each player's reported values showed only the two intended warrior positions at the opening of turn 23. The views agreed again when they returned. This comparison does not inspect unreported map fields.

### Queued movement can reopen a completed turn

On Standard, a warrior needed two turns to reach its destination. When auto-movement resumed after the final ready signal, the owner reopened turn 27 while the other client advanced to 28. The problem also occurred with the other seat as owner. The local test delivers the queued SDK mission first and waits for it to settle. The owner still has 60 movement left on a clear path or 120 when blocked. The player has to choose what to do next. Choosing Skip and then confirming the turn once kept all three games together. A live client must retain that choice and preserve the engine's unready signal.

## Phase 5 · Contests inside a continuing game

Both players selected cards on turn zero and then competed for one ruin or the first shot between two archers at 1 HP. Each launcher timed its own selection. For each encounter Aliyun drew priority only within the earliest eligible 20 ms window. The worker recorded the winner, mission and release time as one decision before sending it to either seat. The ruin granted 13 culture once on this seed. The surviving archer kept 1 HP and gained 2 XP. Both clients used normal End Turn controls through turn 2.

Each run covered both 50/150 ms assignments, with and without ±10 ms jitter per leg, and two controls where neither order met its deadline. The jittered cases gave the higher-ping player a head start and dropped one client's result. A dropped result came from the same recorded decision on reconnect. The two expired cases left both units untouched.

| Interruption on the first ruin | Result on recovery | Earlier 150 ms click arrived second and won | Games reaching turn 2 |
| --- | --- | --- | --- |
| After committing the winner, before either receipt | Both launchers replayed one decision. The server replayed four records from the opening. | 3 of 4 | 10 of 10 |
| After a held selection, before committing a winner | Both launchers closed the unfinished window. The players could select again without a duplicate reward. | 4 of 4 | 10 of 10 |

One jittered ruin race in the first run missed the fairness target. The earlier selection was 57.04 ms ahead but did not finish its local send until 103.40 ms after receipt. Only 2.22 ms remained to reach the server. The later click won. This shows the cost of a local stall even with an accurate clock. One of the two launchers needed 234.63 ms from the winning midpoint to its game update. The restarted game has no surviving arrival trace for its first decision.

All 16 regular inputs in the second run made their cutoffs. Three contests shared a window. Uninterrupted updates arrived 200.84–202.95 ms after the chosen midpoint. Replaying a dropped receipt took 702–802 ms. A complete coordinator restart took several seconds. These are game updates in a headless process. Measure rendering separately.

The worker reserves the sequence before offering a window and removes that reservation in the same SQLite transaction as the decision. An unfinished reservation becomes one cancellation on restart. This releases the player's selection even when the other player never clicked. Neither client repeats the action automatically. Once committed, a decision survives reconnect without a new draw.

### What the receiving SDK actually checks

For both winners on Aliyun, the private launcher repaired a surviving archer from 2 HP to 1 without changing its XP, the casualty or the random seed. The two repaired games and two deliberately early controls reached turn 2. The server and the other local game passed each original outgoing message to `FAutoArchive::findMismatchedVariables` against their live units.

| Outgoing check | Bytes | Mismatches on each receiver |
| --- | --- | --- |
| Winner after correction, first send | 52 | 0 |
| Winner before correction, early control | 52 | 1 |
| Winner after that early send | 12 | 0 |

The authority never took damage. Its own 44-byte message omitted the HP field, so applying its comparison to a client at 2 HP also reported zero mismatches. The client's reported health caught that difference. Touching health during repair added one 8-byte field to the outgoing message. Keep the exact byte comparisons for runs where the same fields changed. For this case the SDK's read-only comparison checks what each recipient actually received. Neither test edits a sync message or disables a check.

### Watching an order and checking visibility

An idle player receives the accepted order and release time even if they never selected a unit. In ten Aliyun games the launchers applied single moves, ruin claims, lethal shots and a pair of independent moves. All 11 initial SDK messages and 144 messages from the following two turns matched the authority byte for byte. Fourteen uninterrupted game updates completed 200.60–203.66 ms from the chosen midpoint. Six clients deliberately lost their connection before reading a committed order and replayed it once at 653.63–733.33 ms. Neither game was reopened.

The headless clients simulate the whole map. A targeted correction still has to respect what the player can see. On the Duel seed, seat 0 retains sight of the surviving enemy archer from nearby starting units. Seat 1 loses sight when its own archer dies. In four additional Aliyun games the two visible reports repaired 2 HP to 1. The other two reports contained no enemy and received no correction. The server's 44-byte unit check still gave zero mismatches while the visible HP was wrong. No observer sent a native unit change.

The worker checks the reporting team's sight and the exact current unit. The receiving core checks again when applying the correction. Moving the two sources of sight away before delivery rejected a previously valid reply in the same turn. This test covers the specific archer and HP difference. It does not demonstrate secrecy for a whole-map simulation or authorize sending a hidden roster to a player.

### Where the latency goes

The launcher now submits the selection before reading the diagnostic response. Each live instance can read the decision independently. A private SDK timestamp records the original selection and another records each approved mission immediately before `PushMission`. The command window still uses the launcher's receipt of the local selection, translated to the server clock. The measurements below use the chosen midpoint as time zero. A player's own selection can be up to 10 ms either side of that midpoint in a shared window.

In 14 further Aliyun games the ruin and first-shot tests each included both 50/150 ms assignments, ±10 ms jitter on each leg, deliberate disconnects and a fully expired control. All 24 ordinary inputs met their cutoffs. Four contests shared a window. In the eight jittered races the higher-ping player selected in an earlier window, arrived second and won. The two expired controls dispatched no mission. These results exercise the ordering rule. They cannot guarantee fairness under arbitrary clock error, stalls or asymmetric links.

| Measurement | Count | Median | Range |
| --- | ---: | ---: | ---: |
| Live native mission dispatch from the winning midpoint | 20 | 200.19 ms | 200.14–205.78 ms |
| Time from dispatch until the launcher saw the completed update | 20 | 2.04 ms | 0.62–66.53 ms |
| Difference between dispatch times for two live clients | 8 | 0.04 ms | 0.01–4.63 ms |
| Dispatch on an intentionally disconnected client after reconnect | 4 | 807.18 ms | 776.40–834.76 ms |

The expanded observer trial covered both seats watching, either seat losing a receipt, and two independent moves. Across 13 games the first 14 SDK messages and the next 188 messages matched the server exactly. Live dispatch was 200.12–200.66 ms. In seven games with both clients connected, the largest difference between them was 0.20 ms. The other six clients applied their missed decision at 690.57–772.95 ms.

Another Standard run missed a scripted paired move on turn 22. The local game took 12.95 ms to deliver the selection after the driver triggered it at the midpoint. Its real timestamp was already outside that slot. The driver now requests scripted simultaneous movement 6 ms before the midpoint. The server still uses the measured input time and the same 20 ms window. Unscheduled ruin and shot contests get no adjustment.

### A queued move during a server restart

The two launchers selected a warrior's destination on turn 26 of a Standard game. The server checked the actual head of the movement queue on turn 27, including the issuing turn and flags. A blocked target left the unit at the waypoint with 120 movement. The owner chose Skip, then End Turn. All six owner messages matched in the blocked game. It reached turn 30 after 102 recorded orders.

In the clear-path game the server stopped after committing the turn-27 auto-move and before either client received it. The worker loaded turn 20 and replayed 29 decisions in 8.95 seconds. Both clients remained open and recovered one order each in 9.29–9.46 seconds. The unit reached its goal with 60 movement left and could still accept a player order. That game reached turn 30 after 101 recorded orders.

The correct tile and remaining movement alone missed a difference. In the untreated local replay both clients still marked the unit busy. Their 36-byte outgoing check passed at the server, but the server's 1,360-byte unit message had one mismatch on each client. One extra update settled this particular route. On Aliyun the server then accepted the 44-byte owner message, and both clients accepted the 1,360-byte server message with zero mismatches. The two-route test below shows why a fixed update count is insufficient.

## Phase 6 · Ordering independent actions

### Either player can open a window

The first selection can start a contest without asking the other player to register or confirm. The coordinator records when the input arrived before asking the game core which actions are legal. A lost selection retains its original timestamp. If the server never received it, reconnecting can release the local hold but cannot recreate the click. The player can then select again.

Three Aliyun games exercised the second seat acting first. With the first seat offline, one lost click ended in a cancellation after 573 ms. A fresh move awarded 13 culture exactly once. The mover applied it at 200.13 ms and the observer at 637.27 ms after reconnecting. In another game the first seat lost its shot in transit. The other player clicked 41 ms later and survived. In the third game the server committed the winning shot at 102.24 ms. The other player clicked at 158.10 ms, before either client had displayed the decision. Both applied only the winner at 200.13 and 200.17 ms. All three games reached turn 1.

With direct input, another 14 Aliyun games covered both 50/150 ms assignments, independent ±10 ms jitter per leg, lost receipts and two expired controls. All 24 ordinary selections qualified. Four contests drew priority in one window. In all eight cases where the high-ping player clicked in an earlier window but arrived second, the earlier click won. No expired control dispatched a mission.

| Measurement from the winning midpoint | Samples | Median | Range |
| --- | ---: | ---: | ---: |
| Native mission dispatch on a connected client | 20 | 200.21 ms | 200.14–201.02 ms |
| Difference between two connected clients | 8 | 0.04 ms | 0.02–0.16 ms |
| Dispatch after a dropped receipt | 4 | 890.63 ms | 829.27–1,086.51 ms |

The smallest margin before scheduled dispatch was 1.04 ms. Across two sets of 28 selections, the local handoff from the SDK to the launcher took 0.19–0.58 ms. No handoff changed the assigned 20 ms window. These timings exclude rendering.

### Separate movement windows

Discarding the second input when a window closes is appropriate for a dead archer. It lost a legal independent move just 35 ms after the first. The server now keeps the later move's own deadline and checks it on the resulting map. The local game keeps its original selection number while the launcher applies earlier decisions in journal order.

On Aliyun, a 39.08 ms separation put the second input in the next 40 ms of game time. Both arrived before the first decision. At a 156.67 ms separation the second click came after the first commit but before presentation. In a third trial the earlier click led by 25.48 ms and arrived 22.72 ms later with the simulated uplinks reversed. Both moves executed in click-window order each time. All 12 connected native dispatches were 200.17–202.77 ms from their respective midpoints. This staggered trial added uplink delay only. The contest trials above exercise both directions.

The fourth trial stopped the coordinator between the two decisions. A single transaction had recorded the first move and reserved the second. Recovery applied four journal entries in 4.34 seconds and both clients caught up in 4.83–4.90 seconds. The second selection was released once without moving. A fresh click succeeded. All three receiving SDK checks had zero mismatches. All four games reached turn 1 and both players' 44-byte unit messages matched in each game.

### Two queued routes and a blocked goal

For a visible land move, the authority records owner, unit, mission, requested destination, actual waypoint and remaining movement. The two coordinates can differ. The SDK planner limits movement to zero while a real terrain cost can take the unit to −60. Replaying the destination alone cannot establish what happened on the first turn. In 13 further observer games on Aliyun, one-point movement faults were corrected on the acting and observing clients with and without a dropped receipt. The first 14 SDK messages and 188 later messages matched.

On Standard, both players selected warriors numbered 24576 on turn 26. The owner distinguishes them. One traveled from (42,43) through (41,44) and (40,43) to (40,42) on turn 28. The other traveled from (57,25) through (56,25) to (55,24) on turn 27. The clear route reached turn 30 in 103 decisions. When another warrior occupied the first destination, the blocked warrior stayed at (40,43) with 120 movement and waited for its owner's choice. The owner chose Skip. That game reached turn 30 in 104 decisions.

With two routes, one extra update still allowed an activity change on a later client frame. Both recipients detected one mismatch in the resulting 20-byte message. The host now waits for the SDK's busy-unit check to clear. An exhausted unit can keep a queued mission for tomorrow. In the blocked trial the coordinator restarted just after the first turn-27 automatic move. It loaded turn 20 and replayed 28 decisions in 8.92 seconds. The same launchers caught up in 9.14 and 9.32 seconds. The server accepted the 52-byte owner message and both clients accepted the 68-byte server message. A further client update produced no new change.

### Unread moves, draft races and a stalled connection

If a player misses two updates while an opponent moves out and back, the next selection can carry an older sequence number. The server checks the intervening journal entries before moving that request forward. Only earlier opposing moves, empty movement decisions and the opposing player's draft actions on that turn can be crossed. The client applies each of those records, then releases its own original click. A repeated receipt gives no extra move.

On Aliyun the two launchers passed seven cases including a return move sharing the next window with the other player's first click. In another case one player had two unread moves and lost their own outgoing click. Rejoining in 537 ms applied both opponent moves and one cancellation. A new click worked. Both 44-byte messages matched in every case. One test deliberately kept the first SSH handshake open after the coordinator restarted. The unaffected player rejoined in 4.18 seconds. The stalled launcher replaced its transport after 12 seconds and caught up in 13.11 seconds. Neither game restarted.

On turn zero a player can finish choosing a card and move while their opponent is still picking. The server previously rejected a valid pick during movement. An unread pick in front of a move could also leave that move pending. The coordinator now finishes the reserved movement window before checking the original hand revision. In the opposite order the launcher keeps the original movement time while applying the draft receipt.

Six Aliyun games exercised both arrival orders, including four disconnects. The latter recovered two records each in 462–572 ms without a resubmission. A reroll changed slot 1 from 92 to 103 and the hand revision from 3 to 4. The other two slots kept cards 276 and 278. Both orderings retained the same shared seed, locked the same two picks, matched the first 44-byte owner message and reached turn 1.

### Late restart with the compiled launchers

In a Standard trial both local games needed 27–33 ms to process a scripted input on turn 22. The actual clicks landed outside the preassigned 20 ms window. The Standard driver now uses the measured windows and accepts one or two decisions according to those timestamps. In a local 30-turn run the interrupted player recovered two decisions on turn 23. The same game restarted during a queued move and reached turn 30 with 105 orders and zero mismatches on the three receiving checks.

The two launchers completed a separate 155-turn Standard game on Aliyun with 488 orders and 16 human card picks. The coordinator stopped after logging the first End Turn on turn 144. The replacement loaded turn 140 and replayed 14 orders in 13.12 seconds. The two original clients recovered in 13.27 and 13.36 seconds. Each replayed a single missing decision without resubmitting. The second End Turn advanced the game once.

All 21 sampled human city and unit messages on turn 145 matched. Another 22 matched on turn 154. The worker peaked at 425 MiB under the existing 512 MiB cap. The launcher endpoints for both channels returned HTTP 200 before, during and after the test. The web and reports services retained the same process IDs and zero restarts.

### Ranged combat over several turns

Two full-health archers can both shoot in a window. The server checks the second order again after the first. If the target moves away first, the shot is no longer legal. If the shot comes first and the target survives, the wounded unit can still move. Two cases with no timely order preserved both archers' health, experience and the random seed.

In ten games on Aliyun all 75 checks of the original unit messages passed at the receiving SDKs. In one game the coordinator stopped after committing both shots, before either launcher received the result. The replacement replayed four decisions in 3.90 seconds. Both clients caught up within 4.16 seconds. Each 52-byte owner message passed on the new authority and both clients. A separate dropped reply took 530 ms to recover with the original coordinator still running.

In two four-turn duels the archers started at 100 HP apiece. After three exchanges each had 24 HP. Only the first legal shot on the fourth turn executed. The winner had 24 HP and 14 experience. The defeated archer contributed no second shot.

| Fourth-turn input | Difference in click times | Arrival of the first click relative to the second | Game-thread dispatch from the winning midpoint |
| --- | ---: | ---: | ---: |
| Same window, random priority | 0.69 ms | 52.32 ms earlier | 200.12–200.13 ms |
| 150 ms player clicked before 50 ms player | 30.32 ms | 19.52 ms later | 200.14–200.17 ms |

The second game gave the shot to the earlier window. The losing player's later window remained empty. The ping difference was simulated on the real test connection. The measurements end at SDK dispatch and exclude rendering.

## Phase 7 · Recovery from inside the game update

The [private single-player input test](../tests/mp_probe/SP_SMOKE.md) isolates a question the two-launcher tests cannot answer on their own. Can a selected unit remain pending across game updates and recover an approval without a second click or a script telling the client to replay? A separate test DLL exposes controls for one selected warrior on turn zero. It uses a different DLL identity, its own fresh save and a small Lua add-in. The host invokes the real callbacks with simulated widgets.

The local player and an independent Aliyun referee loaded the same synthetic single-player save. The referee validated the selection through its own SDK. Direct approval took 13.12 ms over the test link and the player's game dispatched the move at 209.04 ms. The first loss control let the local wait expire. Repeating the click as a new request left the player at (7,7) with 120 movement and the referee at (7,6) with 60. The referee had already executed the action. A separate scripted replay of the original decision restored agreement.

In the automatic test the game continued updating after losing the successful reply. After two seconds it requested the same decision on its existing local socket. The authority returned the stored result in 11.28 ms. The controller sent the reply twice. The game dispatched one move at 2,022.92 ms, corrected an injected 59 to 60 in that update and made no native network send. Both games entered turn 1 at (7,6) with 120 movement and the same synchronized seed. The player issued no additional command.

This test uses a single in-memory decision in a living referee. The separate multiplayer tests above exercise a durable journal. Combining these properties in live retail games is still open. The stock-format add-in manifest was generated by ModBuddy. The private host loaded the DLL directly. Discovery by the retail executable, actual mouse input, rendering and the retail resync response remain unverified.

## Phase 8 · Correcting a value before it changes the outcome

### Movement before pathfinding

One extra point of movement can change the last tile a unit reaches this turn. Fixing movement after dispatch would leave the unit on the wrong tile. The authority now includes the starting tile and movement in each accepted route. The receiving SDK previews the path with the confirmed movement. If that path and the expected destination agree, it restores the starting movement just before dispatch and checks the arrival in the same update. A different starting tile or an invalid order fails validation.

Aliyun ran eight games with an error on either the mover's or the observer's copy. All 14 moves had matching first owner messages of 44 or 52 bytes. Connected clients dispatched the moves 200.13–200.89 ms from the window midpoint. With 61 movement instead of 60, a warrior heading for (7,8) needed to stop at (6,7). Both copies reached that waypoint. The rough terrain case also preserved a legitimate −60 balance. A local check sent six invalid pairs to each seat. Neither unit changed and the first valid pair still succeeded.

### Building completion

On Standard both capitals had ID 8192. The server checked the owner, city, turn, order type, selected item and observed production before sending the corrected amount. The receiving game checked the same active order again. The experiment covers one unchanged queue entry and whole production points.

On Aliyun a monument at 17 instead of 16 on turn 27 and a shrine at 19 instead of 18 on turn 38 both passed the SDK's 76-byte city check. The next turn exposed the difference when the shrine finished early. The affected client sent 124 bytes. The referee and healthy client both found two mismatching values. In the reverse direction the affected client accepted the referee's 84-byte message. Checking only that direction would miss the error.

With the correction before End Turn, the shrine stayed in the queue at 25/26 on turn 39. All three reads of the 84-byte messages agreed. The shrine completed on turn 40 and both original clients stayed in play. A direct comparison of active production caught the error before any completion or reward needed reversing.

## Phase 9 · Returning after a client has exited

In one Quick Duel on Aliyun, seven replacements of the second client used the same 421,012-byte turn-zero save. The original opponent, authority and room continued through turn 3. Each replacement replayed between one and ten recorded decisions in 3.10–4.72 seconds including transfer and launch. The recorded draft, move and lethal shot survived. The new client accepted the original winner's 44-byte SDK message. A server-held End Turn was restored and released once. An already committed completion required no new send. A click lost before submission required a new click.

When both the submitter and coordinator exited after a move committed, the new authority replayed four records in 3.91 seconds. The replacement client caught up in 8.71 seconds and both sides reached turn 1. A separate local interruption before commitment left the unit in place. A fresh move could then execute. Another local game let the original opponent verify first after the server restarted on turn 23. The returning player loaded turn 20 and replayed 11 orders. The held End Turn advanced once to turn 24.

A checkpoint preserves the units but loses temporary Lua variables. A client rejoining after turn 10 could lose its view of a surviving enemy archer. The game now derives the target from live units and current visibility. In the local test both replacements and the restarted coordinator replayed the turn-10 pick. Independent 2-to-1 HP corrections succeeded for the owner and the observer through turn 11. This view samples the lowest-ID visible enemy archer. It does not cover every enemy unit.

The private test transfers a complete game save to a trusted seat. It can contain hidden information. Public matchmaking, per-player access and the handling of hidden state remain open design decisions.

### A late restart and three client replacements on Standard

An isolated Aliyun game reached turn 155 with 490 decisions. Two players made 16 draft picks, queued routes and encountered a blocked destination. The returning player loaded turn 20 twice, once for each seat, and replayed 24 and 33 decisions on turns 26 and 28. A server interruption on turn 144 recovered the turn-140 checkpoint at sequence 445 and replayed 14 decisions in 10.38 seconds. Both games caught up in place. On turn 145 a replacement for the second game used the same checkpoint and 16 decisions in 7.89 seconds. All 75 sampled city and unit messages on turns 145, 146 and 154 matched.

### Checking the final End Turn and more than one city

The final click now causes both games to report again before the server releases the turn. An earlier comparison can predate a late change even when its command number is current. In four local tests the last player, the first player, simultaneous inputs and a lost reply all recovered in place. The first outgoing messages after repair matched the reference, including one 44-byte unit message.

In a local Standard game each player founded a second city with ID 16385. A receipt or rejection for one city leaves other pending choices intact. On turns 21 and 22 the server corrected shrine production for just the affected owner, from 1.98 to 0.98 and from 13 to 12. All 36 city reads agreed through turn 23. The fixture still supplies other actions such as choosing research.

## Phase 10 · A dedicated match with no player host

In dedicated mode, the supervisor assigns a room and starts the authoritative game before opening either seat socket. Both sockets offer the same operations. Neither player can create, reset, advance or close the room. The older scenario tests still use a privileged driver to set up their fixtures.

On Aliyun, player 1 joined first, picked a card and moved a warrior. Both seats were then empty. Player 0 joined, replayed those two decisions and made two more. Player 1 returned to the original private hand and both public picks. Player 0 left and player 1 founded a city. After a second empty interval both fresh clients recovered all five decisions from the same running game process. Both attempts to restart or close the room were refused on each visit. This test measures the life of a running match. The transient test unit deliberately discards its runtime directory when stopped.

### Direct game input

The standalone helper has no launcher window or gameplay command input. Each helper gets the server's opening save, then receives selections on a private loopback socket from one game DLL. The test driver performs a gesture in Civ V through `Game.SelectionListMove`. The DLL holds the native send, and `CvGame::update` applies the server's response. An idle client uses the same callback. The game acknowledges the next command number after the mission has actually been applied.

In a Quick Duel on Aliyun both games dispatched three selections in 192.30–203.23 ms from the game-side timestamp. The first game corrected 59 movement units to 60 within the approved move. The second already had 60. The return order spent the remaining movement. A repeated click produced no extra move. Both running processes still matched the authority after the helpers exited. The measurements include waiting for an SDK update and exclude rendering. This run used the actual link, without artificial delay.

With the Aliyun coordinator interrupted after recording the first move and before replying, both helpers recovered decision 1. The action reached the original clients after 4.71–4.72 seconds. Two subsequent moves took 199 and 222 ms. The nominal 200 ms target does not bound time spent in recovery or waiting for the next game update. In the local interruption before recording a move, both clients released the selection without moving and a fresh click worked.

### Native controls

The production test invokes the BNW production callback from local game files with rendering stubbed. Ten ordinary selections reached both games once each. An empty queue stayed empty until the decision. After one capital receipt went missing and the player chose production in another city while disconnected, both clients caught up to nine applications. Delivering a duplicate left both counts at nine.

Both MP automatic End Turn branches could send before the manual control hook. The private build holds these inputs too. Tests covered the normal button, Shift+Enter and both automatic branches. Duplicate and incorrect receipts produced no extra completion. An automatic completion with a late production error also exercised the fresh checks on both games, before either advanced to turn 1.

### Opening and reconnect checkpoint · 28 December 2026

Joining belongs in Civ V. The launcher starts the helper and game. No player runs the authority or needs to recreate a room. The dedicated Aliyun test reached turn 2 after 17 decisions. One player delayed settling until the next turn. The other moved while that player was finished. Reversing the roles also worked when the server received Move and End Turn in the opposite order. In a separate draft test, the Aliyun worker was interrupted just after recording a reroll. Both clients recovered the same result and completed seven decisions with one public pick per player.

On a local restart just after the first production choice, a new authority replayed nine decisions. Each original client caught up by one decision in about 2.54 seconds. Neither repeated the production request. The same clients reached turn 2 and sequence 17. This test uses the scripted opening driver. The standalone helper has separate end-to-end coverage for the draft and movement.

Game-side tests exercised Found City, Skip, the production popup, the technology popup and the tech tree. A server save could leave player 1 without a research notification. The private game DLL restores it when needed and preserves an existing research queue. The research screens still need their private binding packaged and checked in the actual game UI.

The server can also serialize an initial local load with a match marker and two human slots. Writing it left both authoritative views, turn and random seed unchanged. A private prototype matched the room, turn and seed before assigning a seat. A mismatched load stayed unbound. This approach still needs to prove that the retail executable can load the assigned game without opening a peer lobby. A running client should use the journal and corrections on reconnect. It should never need this file for a temporary interruption.

## Phase 11 · Two assigned clients and an interrupted turn check

The private launcher starts one helper before a game loads. The test harness supplies the game process ID in place of Steam's process discovery. A short-lived Windows mapping identifies the local seat, room, turn, random seed, next decision and two loopback ports. The game checks the save and mapping together. A wrong process, room, turn or seed left it unbound. The launcher removes the assignment and temporary join file on registration.

The executable sees a local load. Inside the private game DLL both slots stay human, multiplayer rules apply and the external authority decides the turn. A player who loads first cannot queue a click for priority. The server compares both game-thread views, then announces one opening time. Each game uses its local monotonic clock to unlock controls. After both End Turn clicks, the server requires two fresh comparisons before releasing the next turn. A correction for a supported difference goes to the affected game only. Its next frame must match before play advances.

On 29 December 2026 the isolated Aliyun service stopped its coordinator after the first completion and before the second player's final check. Recovery replayed 11 decisions in 3.84 seconds. On turn 0 player 1's monument had one extra point of production. On turn 1 player 0's warrior was missing one movement point in the SDK's internal units. Both errors were corrected on the original processes, with the other player unchanged. Opening checks matched at turns 1 and 2. All 16 decisions matched the authority, and neither client sent a native turn completion. The worker peaked at about 402 MiB. Both existing services kept their original processes and all four update routes returned HTTP 200 after shutdown.

The same Windows test also passed with interruptions immediately after committing production, after recording the turn advance and before announcing the next opening. Separate frame checks cover one discarded random draw and a surviving archer's HP. A hidden enemy stays outside the comparison. These repairs cover specific fields and preconditions. A different unit death, changed roster or mixed mismatch still requires further work.

### Retail boundary

The assigned clients run without a forced seat or forced network mode in the host. Both still use its headless frame pump. These tests do not establish whether two rendered Civ V clients can remain outside Steam's peer session or avoid a visible resync. The standalone helper still uses administrator-only test channels and trusted clients. A public service needs its own per-player access and handling of hidden game state.

## Phase 12 · Competing orders on the dedicated game

On 29 December 2026 the isolated Aliyun worker judged eight independent games. Two Windows game cores used their assigned human seats. Each sent an ordinary in-game selection through its own C# helper. The two clocks were calibrated independently. The test delayed both network directions after measuring the underlying link. Jitter varied each leg by up to 10 ms. A repeated gesture never received a second ticket.

| Contest | Nominal RTT of seats 0 / 1 in ms | Jitter | Winning seat | Arrival times after window midpoint in ms, earliest first | Click to DLL dispatch in ms, seats 0 / 1 |
| --- | --- | --- | --- | --- | --- |
| Ruin | 50 / 150 | None | 0 | 29.0 / 78.5 | 207.1 / 207.1 |
| Ruin | 150 / 50 | None | 0 | 28.4 / 76.7 | 216.6 / 217.7 |
| Ruin | 50 / 150 | ±10 | 0 | 22.7 / 80.7 | 206.3 / 206.3 |
| Ruin | 150 / 50 | ±10 | 1 | 30.7 / 70.7 | 207.2 / 207.2 |
| Lethal shot | 50 / 150 | None | 0 | 29.5 / 78.3 | 214.2 / 214.2 |
| Lethal shot | 150 / 50 | None | 0 | 28.7 / 78.2 | 218.0 / 218.0 |
| Lethal shot | 50 / 150 | ±10 | 1 | 24.2 / 81.4 | 208.0 / 208.0 |
| Lethal shot | 150 / 50 | ±10 | 0 | 30.1 / 69.3 | 210.0 / 210.0 |

Both inputs made the 100 ms cutoff in every game. The server shuffled eligible players within one 20 ms window, then asked the game core to apply each still-legal order. Each ping profile won four games. This small sample verifies that either profile can win. The larger paired clock experiment tests the distribution. The 200 ms target is measured from the window midpoint. Across 16 dispatches, the observed median was 209.0 ms. Frame scheduling, clock error, a late packet or a missed window can change actual delay. No graphics were rendered.

Each game included one extra synchronized draw on a single client after the clicks. The approved move carried the server's random seed from before the decision. The game restored its previous generator only when it could account for one discarded draw. The same decision and seed survived replay. A committed combat draw cannot be undone with a later repair. Both original clients matched the server in every run. Separate local tests covered a warrior upgraded by the ruin, a one-point movement error before shooting, and a slower connection clicking a full window earlier. The earlier click won the latter two contests even though the other packet arrived first.

### Keeping the match alive

Two local game processes played 20 turns and 108 decisions through the helpers. They founded both cities, selected production and research, picked again on turn 10, opened Tradition and adopted two more policies. The local and Aliyun authorities each restarted after recording the first turn 10 pick. They restored the opening checkpoint and replayed one decision. The Aliyun worker took 4.24 seconds to reload and replay, with a peak of 404 MiB over the match. Both original games continued. In another test a stale pre-reroll pick unlocked just the affected popup. The player could pick again without consuming a second choice or changing the opponent's hand.

A full game exit needs a new process. The assigned save now carries the current game state, and its per-process assignment identifies the completed seat and any pending final click. On both the local server and Aliyun, six local processes over two turns rejoined one worker. This covered both players leaving after the last click and leaving while one player could still act. The server recorded exactly four completions. A connection interruption alone still uses the original games and their journal.

### Joining from Civ V

The private package adds **Join CHM Server** to the stock Multiplayer menu or EUI's equivalent. The launcher places only the current save filename in the private menu file. When the game registers, the launcher clears the filename and deletes the temporary save. The HUD still owns the card choices. The starting hand included S04. After rerolling another slot and picking S04, the player clicked the warrior. One accepted use increased movement from 120 to 180 SDK units. Aliyun restarted immediately after committing the activation. It replayed the four decisions in 3.88 seconds and both games continued without a second charge.

The test loaded the packaged Lua and XML, gameplay DLL and SQL from two isolated game directories. It used the headless host's save-header checks and the ordinary load event with stand-ins for graphical controls. It did not test Steam ownership checks, rendered menus, or the absence of a retail resync screen.

## Phase 13 · Playing inside Civ V

The private launcher starts the helper, obtains an assigned save and launches an isolated copy of Civ V with a separate Windows profile. The Multiplayer menu shows **Join CHM Server** only when the private file can be loaded. The local loader reads the board. Inside the DLL, the current process, room marker, turn, synchronized seed and human slots must agree with the launcher's assignment. DX11 sets its loaded-game flag after the DLL reads the game. The DLL checks the assignment inside the save reader. A successful registration clears the file and menu pointer. There is no native player host or Steam lobby.

| Play path | Direct observation |
| --- | --- |
| Local dedicated game | EUI Carthage and a headless Rome confirmed both CHM picks, both cities, production, research, a skip, a map move and both completions. The server repaired an extra point of city production in Rome alone. The original games opened turn 1 at decision 12. |
| Aliyun, rendered Rome | Selecting Multiplayer and then the server entry loaded Rome. A click on the first card locked card 92. A test-only helper lowered warrior 16385 at (26, 13) from 120 movement units to 119 in the game. A fresh read reported 119. The ordinary server comparison authorized the correction, and a second fresh read found 120. The opponent received no repair. The game stayed on the map. |
| First turn after the repair | An ordinary click trained a Scout. Another added a Monument behind it. The warrior moved to (25, 13) with a confirmed starting budget of 120. Both clients passed the closing check and opened turn 1 at decision 13. |
| Transport interruption | The private transport closed both idle connections. Both original games rejoined at decision 13. Fortification and a change from Pottery to Archery reached the server. Both clients opened turn 2 at decision 18. The helper now allows quiet turns without an application-data timeout. |
| Full exit and rejoin | Both games closed. The same worker retained both seats and the journal. Two fresh processes joined at decision 18, with Carthage now rendered. Rome retained the card, fortified warrior, Archery and two queued items with eight production towards the Scout. A skip and both completions advanced to turn 3 at decision 21. |

The desktop run used one licensed Steam session and one headless opponent. It exercised visible controls through window input. The first local run automated the two menu callbacks. Both Aliyun launches used the visible menu in a clean private package. The fault was injected in the private helper after the pick. The original P2P lobby and native resync screen were outside this test. Two independent retail sessions, additional game actions and more kinds of divergence remain open.

The original Quick Duel test save converted an AI-controlled Rome into a human after initialization. Rome retained AI difficulty and Carthage already had one reroll. This is reproducible test data only. A playable match must initialize both humans with the same chosen difficulty and untouched hands. The stock player list in this run showed a host star and kick control supplied by the unused native lobby.

## Phase 14 · Joining a fresh game and recovering in place

The fresh Quick Duel creates Carthage and Rome as human players before initialization. Both have Prince difficulty, equal research costs and three untouched choices. The server waits for the opening city-state and barbarian actions to finish before saving. This gives the clients the same starting random state.

Each invitation contains the match address, certificate fingerprint, build and a private ticket for one seat. The server assigns the seat. Neither client can start, reset or shut down the match. A second use of an occupied seat is refused. The invitation stays usable after leaving. The player helper receives the ticket on its private input stream. Only the temporary save path reaches the Civ V menu, and the launcher clears it after joining.

### What happened on Aliyun

| Player action or interruption | Observed result |
| --- | --- |
| Rome joined from the Multiplayer menu and chose its first card | The diagnostic helper changed a warrior from 120 movement units to 119. Rome received a correction to 120. Carthage received none. A move from (26, 15) to (25, 15) spent 60. |
| Rome picked production focus, locked a food tile and queued a Monument after a Scout | Both clients confirmed the commands. The city screen showed the lock, queue and production after recovery. |
| The coordinator exited during the check before the final End Turn | The replacement worker replayed 15 commands. Both original client processes reconnected and verified the position. They opened turn 1 at decision 16 and turn 2 at decision 23. |
| Both players left after Carthage ended turn 2 | The private player launcher opened Rome’s invitation. Both new clients returned at decision 25. Carthage’s completion stood. Rome skipped its remaining unit and ended the turn. Both reached turn 3. |

The server used a private Unix socket and an administrator-managed loopback tunnel. The player programs used TLS invitations and needed no administrative credentials. The invitation test opened no public port. The operator stopped the match and forwarder afterwards. Both existing services kept their process IDs and all four update endpoints returned HTTP 200.

### What automatic repair covers

A live client checks its state after a settled action and during quiet play on the server’s three-second presence update. If the state and decision number still match the last confirmed sample, it skips the network report. A new click takes priority over the background check. A late reply cannot certify a different action or a turn boundary. The core checks the old value on the game thread, applies a supported correction and answers a new read. Both clients must still pass the turn boundary.

The original DX11 card experiment explicitly requested a check. The subsequent local test left both helpers in their ordinary mode and changed only the affected game. Movement, a treasury error after CHM card 71 and production corrected themselves before End Turn without a further click. The card issued one reward. A separate test confirmed a balance of 100.37 returned to 100.00 without repeating the grant. Mixed or unexplained differences remain unresolved until a supported repair is available.

The private builds also route city focus and tile assignments, unit promotions, owned land worker jobs, adjacent melee combat and capture decisions through the server. Only a private city with an outstanding conquest decision uses the additional save field. Other cities keep the standard version 6 layout. The player list gets presence from the match and drops the host and kick controls. Room chat uses the same connection and stays out of the gameplay journal.

## Phase 15 · A complete short game

The operator can set the turn limit when creating a match. The game core applies the ordinary Time victory rules. Leaving out the option keeps the normal game-speed limit.

| Environment | Result |
| --- | --- |
| Two local SDK clients | Carthage and Rome started on Prince with untouched hands. The players made 80 decisions over 12 turns. Rome won on time, 132–128 by team score. |
| Aliyun authority, Rome in DX11 with EUI, Carthage in a local SDK client | The player chose cards in Civ V, founded Rome, fortified both warriors, chose a Monument and Granary, selected Writing through Pottery, and adopted Tradition. Both games passed all 12 closing checks. All 58 receipts on each client matched the server log, including the second draft and two promotions. Carthage won on time with team scores 128–124. Rome showed the native defeat screen. |
| Prepared conquest position | The SDK awarded a Domination victory on the final capital. Both clients recovered the result after losing the connection during the attack. No later move was applied. With Domination disabled the same capture had no invented winner. |

The helper now releases the seat after the final check. In the packaged player run below, exiting the DX11 results screen returned zero and cleared the temporary save and menu assignment.

### Recovering a match

| Interruption | What survived |
| --- | --- |
| The game core on Aliyun stopped between committing a CHM reroll and delivering it | The service replaced the coordinator and core. Both original SDK clients received the decision once, then played through turn 1. |
| The entire saved Aliyun service and its listener stopped after Carthage ended the first turn | The operator restarted the same private match. The new process restored the opening and 11 decisions. Both games rejoined with the original invitations. Only Rome needed to finish the turn. |
| One local client's connection stopped carrying traffic for 65 seconds without closing | After five missed presence updates, the server released the stale connection. The other player ended their turn. Only the affected helper reconnected and caught up. Both original games reached turn 1. |

The [saved service option](../tests/mp_probe/REMOTE.md#keep-a-match-between-sessions) keeps the opening, journal, checkpoints and seat assignments in a private directory. The trial used a loopback listener with an administrator-managed tunnel. The worker ran in a private network namespace. All trial services stopped afterwards. The original launcher and reporting services retained their process IDs, and all four update endpoints returned HTTP 200.

### Supported corrections and commands

For an idle client with an extra coin, incorrect movement, 17 points of extra damage and extra city production at once, the server recognized all four discrepancies before granting any write. It required a fresh read after each repair. The client made no additional click, received the CHM award only once and took its next turn. A different identity, tile, experience, queue or other unexplained value prevents this repair. The DLL can restore fractional progress on the current item while preserving a longer queue.

Other SDK exercises cover contested pantheons and border purchases, spending gold in a city, unit upgrades, city bombardment, research prerequisites, Shift-click research queues, free technologies and unmodified two-party peace treaties. The server checks actual ownership, cost, eligibility and targets. An offer containing additional trade terms needs broader deal handling.

The server also resolves upgraded ranged attacks, siege setup and naval fire. Ships can sail along visible water and dock in a friendly city. A caravan established a route from Carthage to Bratislava. The original games and the returning player agreed on the route and its 1.62 gold per turn after the server lost the receipt and replayed the order. The Cargo Ship test changed home city, opened a sea route paying 4 gold per turn and verified the income after a fresh join. Work Boats connected one fish and four oil. Each improvement consumed its own boat once.

The client can restore nonlethal damage on a visible enemy unit. In separate SDK observations, a wounded warrior and a barbarian guarding a camp returned to the server's HP. The clients continued combat and collected the camp reward once. A previously approved archer correction failed after both sources of sight moved away. The client checks both visibility and the current war state before touching an enemy.

## Phase 16 · A full Quick Duel

The local headless server and two independent SDK clients ran from turn zero to Time victory. Both clients stayed open for all 330 turns, agreed on 1,168 decisions and passed all 330 closing checks. Neither needed a correction during this run. Carthage defeated Rome 2,496–1,742. Both games agreed with the server on the winner and final state.

A separate copy of the journal ended at the turn-320 checkpoint, after decision 1,122. The restarted server and replacement clients played the remaining ten turns. Both final reports exactly matched the uninterrupted game, including the random state and result.

The Aliyun worker then ran a fresh 330-turn game against two local Windows SDK clients. Both original processes verified all 330 closing checks and matched every one of the 1,108 commands in the server journal. Carthage won 2,470–1,758. Both games saw the same victory, with no reconnect or automatic repair required. The last checkpoint was turn 320 at decision 1,075. This time the scripted players spent their Great Writers and Artists, so the two matches followed different decisions. The private service and its loopback listener were stopped afterward. The launcher and reporting processes retained their IDs with zero restarts, and all four existing update endpoints returned HTTP 200.

The scripted players each built a capital. They chose cards, researched technologies, built improvements in their cities, settled crowded unit stacks, spent Great People and adopted policies. The run included 16 draft choices and 41 policy decisions. It covered little warfare or diplomacy. It does not establish how two human players would fare over a complete game.

The long game exposed two End Turn failures. Multi-tile movement sometimes left an animation timer running on the headless server. The server now advances the SDK until units settle, including on replay. When a unit woke because another unit had reached its destination first, Sleep could leave movement points unused. The server now accepts the finished waiting order.

Operators can choose both civilizations or let Civ V assign them. They can generate fresh Continents, Pangaea or Archipelago maps. On Pangaea, Egypt and China completed 12 turns with 45 decisions and China won 128–120. A fresh Archipelago game assigned Japan and Babylon and preserved both seats and initial hands across loading. The [local test instructions](../tests/mp_probe/PLAYER.md#play-a-full-local-test-game) cover setup and recovery.

### Additional SDK coverage

| Player action | Confirmed behavior and limits |
| --- | --- |
| Choose a religion | The game accepts founding, enhancement, reformation, manual faith purchases, conversion and removal of heresy. The founder can name the religion as in Civ V (see [Names](#names)). Both UI variants support selecting and cancelling an automatic faith purchase. The SDK completes it when the player can afford it. |
| Choose a Great Person | The Liberty reward survives reconnection. Scientists, Engineers and Merchants use their native abilities. A Writer's treatise survived a lost confirmation. An Artist's Golden Age and two Great Works survived fresh joins with their original slots. |
| Take a Long Count reward | After Theology was granted in the fixture, Maya earned two choices on turns 22 and 28. A restart after the first selection preserved the spent choice and the next menu excluded the first unit type. |
| Pillage and repair | An attack on an enemy farm earned 23 gold and healed 25 HP once. The road remained. A returning worker finished the repair and restored food from 1 to 2. |
| Make a city-state gift | Gold gifts of 250, 500 and 1,000 granted the displayed 30, 65 and 135 influence in the fixture. Both clients agreed on payments and the ally after rejoining. |
| Adopt an ideology | The server resolves simultaneous adoptions and grants the correct free tenets. A switch from Order to Freedom survived a restart with the correct tenets and one turn of anarchy. |
| Use the World Congress | Two human members contested one proposal. The other member could choose another. Split votes, abstention and a repeal went through the stock and EUI confirmation controls. A bad second allocation spent no delegates. A prepared game supplied Printing Press and contact. Both clients replay the ballot details, so the prototype assumes trusted players. |
| Deal with the other player | Both sides can agree to a plain peace treaty, reciprocal embassies or reciprocal open borders. [All other deals](#deals-between-players) followed in Phase 19. |
| Resolve a refused action | The affected player receives feedback and can choose a different order. Selecting the wrong target after a change in the visible escort cannot turn a move into an unintended attack. |

Two archers corrected their experience from 0 and 4 respectively to 2 each after combat, then exchanged another shot that took both to 4. Neither lost a promotion or earned extra Great General progress. A different training history or a promotion already due blocks this correction.

At the next state comparison the running game can also repair a difference in fractional research progress on the current technology, without changing the queue or completing the technology. Culture and faith repairs account for lifetime income, policy choices, purchases and free rewards. An unexplained lifetime difference, a changed entitlement or crossing the checked policy or religious threshold stops the repair. The match keeps the turn closed when a difference cannot be explained. These limits are part of the remaining release work.

## Phase 17 · Playing from the private ZIP

The [single-PC partner](../tests/mp_probe/PLAYER.md#play-against-a-scripted-partner-on-one-pc) plays Carthage in a separate SDK process. A player opens Rome’s invitation with CHM-Play, then plays normally in Civ V. The same partner works with an isolated server. It waits while the player returns after a quit.

The extracted kit for `9ba6e99` matched a normal installation of the CHM files on the test PC with both stock menus and EUI. The live trial used EUI, the packaged player and a fresh Aliyun Quick Duel. On the partner’s first card pick its diagnostic helper changed a warrior’s movement from 120 to 119. The server restored 120 on Carthage alone. The packaged Rome helper had no test controls.

| Player experience | Evidence |
| --- | --- |
| The connection failed during turn 1 | Both clients reconnected at decision 14. The same DX11 process fortified the second warrior and played through turn 2. |
| Rome quit to the desktop on turn 3 | The partner stayed connected. The same invitation opened a new DX11 session which caught up at decision 21. Carthage had already ended its turn. |
| Rome chose Tradition, rerolled one card and took the replacement | The server recorded the new hand revision, then exactly one pick from that revision. The latest checkpoint was turn 10 at decision 45. |
| Carthage won on time | Both games passed every closing check and reported the same result at decision 58. Both Rome helper sessions exited cleanly. The server had no pending End Turn. |

The operator stopped the private worker and its forwarder and expired the test invitations. The existing launcher and reporting services kept their process IDs and all four update endpoints returned HTTP 200. The two-seat retail test remains open.

The offline Windows x64 package includes its own Python runtime. Setup was exercised on this PC without relying on a system Python installation. The [report comparison tool](../tests/mp_probe/PLAYER.md#compare-both-players-reports-offline) compares closing decisions as well as final results. Each report header carries the server's stable room ID as `match`, and the tool refuses reports from different matches. Seat tickets and addresses stay out of the reports.

### Silent repair in DX11

The local control used the same packaged helper as the Aliyun trial. A temporary test copy of Rome’s in-game UI added one extra gold after a reroll and again after a pick. Carthage ran as a separate SDK game. The authority and Carthage retained their correct balances.

| When | What the player observed |
| --- | --- |
| Decision 7 | Rome returned from 1 gold to 0 in the same DX11 process before another click. The helper verified the repaired treasury. |
| Turn 0, decision 12 | With the second correction withheld, End Turn stayed pending for five checks. The server still read 1 gold on Rome and expected 0. |
| Same turn and decision, correction released | The affected game returned to 0. The closing check passed and the turn advanced without another End Turn. The two players passed all 12 closing checks and reached Carthage’s time victory at decision 58. |

Rome kept the same process and invitation throughout. The control measured a held turn in the dedicated game. It provides no measurement of the original peer lobby’s resync screen. The temporary UI that introduced the fault stayed out of the player ZIP.

### Early elimination

The surviving player can now continue without a defeated player’s End Turn. Either civilization can lose its last Settler before founding a city. The defeated game records the loss and releases its seat. The match ends when Civ V awards victory. The operator can restart the referee from a post-elimination checkpoint while the survivor stays in the game.

In one SDK game Carthage survived. In the reverse case Carthage lost at decision 57. A worker restored turn 10 at decision 68 with no replay and Rome earned a cultural victory on turn 11 at decision 73. The referee keeps checking for a winner when its first seat dies. A previously saved private checkpoint that already marked the whole game over remains unusable for this test.

### Further gameplay checks on the SDK clients

| Player action | Verified behavior |
| --- | --- |
| Interact with a city-state | A unit gift entered the delivery timer once. The SDK checked eligibility for gold and worker tribute, voluntary protection and withdrawal. |
| Restore a project | The game corrected stored Apollo production without replacing a later item in the queue. A different project, a changed value or enough progress to complete Apollo prevented the write. |
| Complete a dig | A completed excavation offers a landmark or an eligible artifact. If a rival captures the Archaeologist while the popup is open, that choice closes without a reward. A second completed dig still has its own choice. |
| Use aircraft | A fighter rebased to an owned city and intercepted a bomber. Losing a rebase confirmation did not spend the action again on reconnect. A jet fighter rebased to a carrier and went along when the carrier moved on. Air Sweep remains outside this test. |
| Launch the spaceship | Cities could produce Apollo. In a separate game with the first five parts staged, two final boosters raced within one window. Only the winning booster was consumed. Both clients recovered the same science victory after the coordinator restarted before confirming it. |
| Sign a friendship and sell a luxury | One Dyes trade for 30 gold survived an interruption during acceptance. Both returning games kept the same balances and one import and export. The server refused stale or altered terms. |

## Phase 18 · Reliable input during simultaneous turns

Civ V sends the player's action to a local helper. If the first message goes missing, the DLL repeats it with the original click time. A lost message gives neither a new contest window nor a second reward. When an order has already lost its window, the player can give the unit another order. The same delivery path handles both units in a swap and checks that both still occupy the expected tiles.

The helper asks for a missing End Turn request until it has the local control for that turn. Dropping six requests over two human turns still produced one completion per seat per turn. Both SDK clients reached turn 2 without reconnecting.

S66 can temporarily put either or both seats under the stock AI. The server waits for Civ V to finish processing those players before accepting their automatic completions. The assigned games remain open. Both configurations returned control on turn 4, including a coordinator restart after the first automatic completion in the single-seat case.

### Keeping the game moving

| Situation | Behavior verified |
| --- | --- |
| A player founds a city before choosing Voyage | The old card becomes ineligible. The player sees a replacement, keeps the reroll and can pick another card. The server and both clients accept the changed hand even though the first pick was refused. |
| One player is under S66 | The other can fortify and wake a unit while the AI controls its opponent. The same check determines whether it is time for a human command on both initial play and recovery. |
| A unit has exhausted its movement partway through a route | Cancel removes the last order and Cancel All clears the queue. A restart after the first cancellation kept both units on their current tiles at the start of the next turn. An uncancelled route resumed. |
| A route finishes on the next turn | The referee checks where the unit actually arrived. A client with −1 movement instead of 0 recovered after the server replayed the move. The correction granted no further movement. |
| A Pathfinder earns a choice of ruin reward | The player can close the game and rejoin before choosing. The SDK awarded 90 gold once on the test map. The saved choice also survived a server restart. |
| A player recovers another civilization’s civilian | The SDK can return the settler or convert it to a worker. In the retail DX11 client with EUI, clicking Return before the initial draft produced one order and the SDK partner received one settler. |

A unit with an outstanding reward or return decision uses the private v10 unit layout. All other units retain BNW’s v9 layout. Only the owner gets the popup. End Turn can reopen it. A recorded answer cannot be used a second time.

### Timing for competing choices

The helper sends the original click time for card picks and activations. They share the same 20 ms windows as other contested choices, including a card and a purchase that target the same plot. The referee decides priority and calls the existing SDK handlers in that order. Rerolls remain immediate.

Every live timed order carries a server deadline at the window midpoint plus 200 ms. An already recorded decision plays back without a second draw. In the latest two SDK games per scenario, with 50/150 ms RTT, swapped seats and up to 10 ms jitter per leg, both players saw one ruin winner or one surviving archer. The first SDK update that could apply the order arrived 214–233 ms after the click. The 200 ms target governs scheduling. Late packets and game frame timing still affect delivery.

## Phase 19 · Shared orders and city controls

Civ V runs the simulation on each machine. Relaying the same commands would leave a divergent client with its incorrect state. The private helper carries ordered commands and repairs. The server runs the gameplay DLL and decides which orders take effect. The DLL uses Civ V's existing mission and city handlers on the server and again on each client after approval. A separate UI adapter is needed where the screen sends a command through another interface or performs several actions per click. For instance, manually assigning a specialist can turn off automation and fill a slot in one click. These changes share a single server decision. Building sales use the SDK's eligibility and refund rules. In a server-core smoke test a market slot changed from empty to filled and back, automatic assignment resumed, and the same granary could only be sold once.

Two SDK games verified naval melee, city-state peace, capture, disband refunds and Great Work exchanges. Before capture, one game reported the visible guard at 2 HP and the capital at 3 HP. The server restored both to 1 HP in place. After a coordinator restart the captured city remained a puppet and the treasury kept exactly one reward. Both replacement seats also recovered the exchanged Great Works and the new listing.

The results in this phase come from SDK games and do not cover the retail DX11 client. Only the match under [Candidate checks](#candidate-checks) is a new Aliyun result. The earlier Aliyun and DX11 results above refer to their respective builds.

### Candidate checks

These checks used code revision `376cdd306c41`, build `0.1.0-376cdd306c41-mp-probe`.

| Check | Result |
| --- | --- |
| Match on the isolated Aliyun worker | Two local SDK games joined with private invitations and reached turn 12 through 48 accepted decisions. Team 1 won on time, with scores of 128 and 132. Both original games were verified at the end. |
| Private Windows package | `CHM-Player-0.1.0-376cdd306c41-mp-probe.zip` passed the offline installer file comparison, with 1,421 files for the stock UI and 1,420 for EUI. |
| Existing services | All four launcher and deployment endpoints stayed healthy. |

The isolated worker and its forwarder were stopped afterward and the invitations expired. A new session needs a newly staged match.

### Held turns and returning seats

The paired SDK control gave one game 1 extra gold and withheld the correction. End Turn stayed blocked until the reply was released. Both original games then advanced on their own.

The shared turn-opening retry now carries the latest settled sequence while retaining the original deadline. A server restart used to forget that the turn had opened. A seat returning later in that turn waited for its opponent to load again, and the opponent's orders were refused meanwhile. A reconnecting helper now reports its opened turn, which releases the returning seat. The Windows run restarted the coordinator and replaced one seat in the same turn while its rival stayed in the game. It covered two turns with seven game processes and four End Turns, and the research queue was retained.

Another run dropped every turn-opening acknowledgement from one game while both players gave orders. The announcement was renumbered after each order. Once the acknowledgements got through, the turn still opened once, at the agreed time, with no reconnect.

A connection that opens an invitation but never joins gives up its seat after three minutes. A loopback test without Civ V reclaimed such a seat while the other stayed connected. The report comparison also refused reports from unrelated matches.

### Shared unit missions

Paradrops, airlifts, air sweeps, nuclear strikes, trade-route plunder, an Admiral's change of port or fleet repair, exotic goods, concert tours and Venice's purchase of a city-state now use one `unitmission` order. It names the unit, mission, original tile and target. The server and both clients run the SDK's own mission check and handler. Missions outside this list are still refused with a notice.

Build orders now follow the SDK's territory and unit rules, so workers can lay roads outside their borders, use CHM's Atlantis platform and repair sea improvements while embarked. Naval pillaging and pillaging a road, including a neutral one, use the existing pillage order. The SDK has no working Garrison mission. The best defender standing in a city is its garrison.

Two SDK games landed paratroopers and started roads on neutral tiles. A nuclear strike sent through the UI callbacks also passed with a server outage. Venice and Portugal then ran the other listed missions through 14 orders in one match. Both games agreed on units, cities, gold, influence and the seed after each one. These runs did not cover the Atlantis platform, embarked repairs or pillaging a road.

### Queued moves

Route To and Shift-queued moves now go through the authority. A unit's movement queue holds up to nine orders in total. A worker can queue moves and roads behind a build. A civilian can add to its orders before it has used up its movement. A military unit has to use its movement first, because the SDK would let the added move attack in the same turn.

Civ V has no Shift-queued build buttons. `CvGame::handleAction` ignores Shift, and both unit panels hide the build buttons once a unit has no movement left.

A new order replaces whatever the unit was doing, as in Civ V. A sleeping worker can build, a fortified unit can pillage and a sleeping Great Person can be spent without waking first. A click on another tile takes a worker off its job. A plain click on a unit without movement sets its route for later turns. The keys for a build, Route To and Found City also work without movement, and the unit starts on its next turn. An order to an automated unit also ends its automation.

Two SDK games chained and cancelled waypoints and carried out road work. The coordinator restarted after one queued move, and both games reached turn 4 at decision 48. The earlier route and click-feedback tests also passed.

### Clock adjustment during play

The helper now keeps adjusting its estimate of the server clock after joining. It takes the quickest of every five presence replies and moves the estimate by at most 5 ms per group. The session test passed. Long games on independent PC clocks have not been tested.

### Worker and scout automation

One `automate` order turns worker automation or auto-explore on or off. The server never sends the individual moves. The server and both clients run Civ V's own automation at each turn opening, always for the first seat and then the second. New orders, state comparisons and End Turn wait until those units have moved, and the server's checkpoint includes the moves. A stop names the current automation and tile, so a late one is refused. When Civ V has nothing left for a scout to explore, it ends the automation on every copy and the unit asks for orders.

With Alt held, Civ V gives Wake, Cancel, Cancel All and Stop Automation to every unit of the selected unit's type. One `sametype` order now does the same. Alt has no effect on any other command in Civ V, including starting automation, so those act on the selected unit alone.

Two SDK games ran worker automation and auto-explore through turn 3, including a server restart while stopping one.

### City-state choices

Liberation shares the `capture` order with Annex, Puppet and Raze. Tile-improvement gifts and Austria's gold buyout each have their own order, which carries the price the player saw. The server refuses it if that price has changed.

Two SDK games liberated a city-state through a server restart. In a separate match one player gave a city-state a tile improvement, then Austria bought that city-state and annexed it.

A militaristic friend can be told to stop or resume its gift units.

### City screen

A `citytask` order annexes a puppet, starts or stops razing, puts unemployed citizens to work and switches EUI's automatic production. The capture popup keeps its own order, and a city still waiting for that choice refuses these. Both skins use their own buttons and confirmations.

### Names

A `rename` order names a city, a unit or the World Congress from either skin's own dialog. Cities and units take 15 characters and the Congress 48, as in Civ V. EUI cuts a name to 15 bytes, which can split a Chinese character, so matches count characters instead. The server refuses control characters, the marks either skin already filters, a name another of the player's cities has, and any change to the Congress except by its host between sessions. The journal holds the name in hexadecimal.

The name typed for a new religion, up to 16 characters, travels with the order that founds it: `duel religion SEAT RELIGION TILE FIRST LAST STAMP [NAME]`. The same characters are refused, already in Civ V's own name box. Without a name the religion keeps its ordinary one, which each game shows in its own language. As in Civ V, enhancing a religion does not rename it.

The SDK asks the engine to strip special characters before it stores a city or unit name. The headless host strips none, and we have not checked which ones the retail engine strips. An approved name therefore skips that call, so every copy stores the same text.

### Deals between players

One `deal` order carries every agreement between two players: gold, gold per turn, luxuries, strategic resources, cities, embassies, open borders, friendship, defensive pacts, research agreements, votes in the World Congress, war or peace with someone else, and the peace treaty that ends a war. Items can be mixed freely, both sides can pay, and a side can give something for nothing. It replaces the separate peace, embassy, borders, friendship, luxury and trade orders.

The order names the action, the other player and all terms, four integers an item, in one fixed order. The server first checks that the other player is alive and is not the sender. Accepting, refusing or withdrawing must repeat the exact proposal on the screen, so an offer replaced in the meantime is refused. On both offer and acceptance the server and every client rebuild the deal and check each item with the SDK before any of it applies. If one item is no longer possible, nothing changes hands and the proposal stays open. Changing an offer on the trade screen sends a `counter`, which declines theirs and makes the new one in a single step.

These limits come from Civ V and still apply:

| Refused | Reason |
| --- | --- |
| A lump sum without a declaration of friendship | BNW rule. A peace treaty may include one. Gold per turn is always allowed. |
| A luxury the other player already has, or a second copy | It would add no happiness. |
| Peace with a third player who is a person | Nobody can promise it for them. City-states work. |
| Peace soon after a paid war | Whoever is paid to declare war must fight for the turns shown on the trade screen. A partner drawn in by a defensive pact can make peace at once. |
| Maps, units, trade agreements, permanent alliances, embargoes, surrender | BNW has switched these off in deals. |
| A second open offer | BNW keeps one per player. Withdraw it first. |

A unit changes owner through its **Gift** button while it stands inside the other player's borders, as in BNW. The `unitpresent` order names the unit, its type, the tile and the receiver. The SDK refuses missionaries, inquisitors and a tile with an enemy unit on it, and the server refuses a loaded carrier. The same button now works inside a city-state's borders.

`denounce` names the other player. BNW only offers this against computer players, but its rule also works between people: it ends the friendship and closes both embassies. A button above the trade screen asks for a second click.

Every player's game receives every accepted order, because all of them run the whole match. The trade screens show only a player's own proposals, but someone who inspects their helper's traffic could read other players' offers.

### Chat

A line goes to everyone, to the sender's own side or to one player, chosen from the list beside the chat box. The server decides who receives it and sends a private line only to its reader and back to its sender. The sides exist once every player has founded a capital. Before that, a line to one's side is refused with a notice, and so is a private line to someone who is offline. Everything else works while players are disconnected. A command such as `/pause` is never repeated to anyone, whichever reader is selected. Chat has no journal entry, so a returning player does not see old lines.

### Feedback on refused clicks

The DLL shows a local notice in English or Traditional Chinese when it drops a player's click. One shared check covers clicks before the turn opens, once the turn is closing and while a failed receipt blocks input. City, unit, research, policy and war controls now report a failed local check too. The same notice appears at most once every two seconds.

Automatic route resumption, server corrections and repeated clicks on the same pending order stay quiet. So do clicks that change nothing, such as the current city focus.

### Clicks in quick succession

Civ V sends every click at once. Here the server settles one order of a player at a time. Clicks made before the answer has come, or while the unit still walks on screen, wait in the player's game and follow in their order. Clicks on units, production, staffing and research are worked out only when they are sent, because the order before them can move the unit or fill the queue. Every other click is sent as it was made. The same checks run again in the game and on the server. An End Turn pressed after them follows them all, and an order clicked after it takes it back. The game drops what still waits when the turn closes, with a notice.

Up to eight clicks wait. A ninth, a deal or a name is dropped with a notice. The same order to a unit repeated before its answer counts once. As in Civ V, every click on a specialist or on an item for the production queue counts, so two quick ones add two.

### When queued routes go on

As in Civ V, a unit on a long way stands still during the next turn and goes on when its owner presses End Turn or the clock runs out. Until then the player can change the order. Before, the match sent it on as soon as no other unit needed an order. `CvGame::updateTestEndTurn` asks for that with `sendAutoMoves`, but the game's handler of the resulting NetAutoMoves message is empty. Excavations and cities ordered on an earlier turn wait in the same way.

Each route is one `duel resume` in the journal. End Turn follows by itself after the last one. When a unit arrives with movement left, or Civ V asks for a choice such as a finished dig, the turn stays open. Civ V runs these moves only after every player has ended the turn. Here each player's own End Turn runs them, so no move can reopen a turn that others have closed. `CHM_TEST_TURNKEYS=walk` tests it.

### Going on after End Turn

As in Civ V, a player who has ended the turn can go on while another player is still playing. Their next order takes the turn back first, and so does a second click on End Turn. The journal records `duel reopen SEAT` before the order, so every copy, a restarted server and a new copy of the game agree. The server refuses it once everyone has finished, time is up, or Civ V or the server plays the seat. The player then sees that orders are closed. Queued routes, automated units and refused clicks leave End Turn alone. In Civ V a few orders, such as religion, spies, congress votes and names, do not take back End Turn. Here every order does. `launcher_live_reopen` and `launcher_live_zero` test this with two running games.

### After the AI has played for a player

A Deity AI plays for an absent player, and one card lets the AI play three turns. The AI leaves its units on routes that can carry its own permissions, such as attacking on the way, declaring war or ignoring danger. End Turn waits until every queued route has gone on. The player's next End Turn therefore continues these routes too, as if the player had ordered the walk, and drops the permissions on every copy. `launcher_live_augments` with card 266 tests this on a stage with city-states. The `leave` runs of `launcher_live_turnstorm` cover players who disconnect and return.

### When a copy can no longer follow

The server tests the result of an order with the same check the players' games use before it records it. A result they would refuse is undone. A player's game that refuses a recorded order, or stays different, loads the match again by itself. It may do so four times in ten minutes. After the fifth fault the player counts as absent and can return from the room.

A loaded game has to play on exactly like one that kept running. The save now holds what Civ V left out for the computer players: their count of aircraft, their battle plans and the starting land of an overseas settlement. Without computer players the barbarians used a map of the units that was left from another player, and a loaded game had none. Every copy now gives them the same empty one.

Each state report also carries four numbers for the whole map, all units, all cities and all players. The server compares them with its own game and logs when a copy differs where that player cannot see it. Nothing else happens then.

### Open gaps

[Deals between players](#deals-between-players) lists what Civ V itself refuses.

The current candidate has no rendered run. No second licensed PC is available, so the [two-PC session](../tests/mp_probe/TWO_PC.md) remains pending. Normal retail play, silent repair between two retail games and long games on independent clocks all depend on it.

## Work ahead

| Priority | Completion criterion |
| --- | --- |
| Playable game | Run both seats on separate licensed Civ V installations using their own invitations and an independently reachable private game endpoint. |
| Command coverage | Route normal city, unit, diplomacy and mod actions to the authority. Make missing actions explicit. Validate on the server before changing the game. |
| Silent repair | Compare the relevant values, restore supported differences on the affected seat and verify the next input and next turn. Cover genuinely independent retail sessions and a control that demonstrates the untreated mismatch. |
| Continuity | Exercise recovery on two independent rendered clients during a longer game and verify the surviving player can finish after an early elimination. |
| Release | Complete a normal-length game and verify supported match sizes and configurations before enabling public joins. Keep existing update services separate. |

Only the isolated test build includes fault injection. No production deployment is part of these experiments.
