# Local multiplayer tests

For a dedicated game, use the [private player and operator guide](PLAYER.md). It covers a fresh two-human start, joining from Civ V, and reproducing background correction on a single PC. The experiments below include older protocol and timing fixtures.

Run two independent Windows processes with the same CHM DLL, on one PC, without Steam matchmaking or another player. The host creates one Quick Duel save after a turn-zero reroll. The two processes load that save, select the same card and simulate the same warrior before founding a city. Both represent player 0's world.

The headless host switches the loaded game cores to `GAME_NETWORK_MULTIPLAYER` and sends orders through `ResponsePushMission`. A supplies the reference result. B loses one internal movement point after the first move. The experiment exchanges only the move result over loopback UDP. The declared delay is imposed after receipt while the simulation continues updating. The harness controls when to submit orders and when to request the SDK's `SyncUnits()` messages. It compares individual unit fields, both treasuries, draft state and the actual outgoing unit payloads.

| Case | Expected observation |
| --- | --- |
| Baseline | Both warriors have 60 movement units left and their sync messages agree. |
| Fault only | B has 59. The movement value differs in the messages before a turn reset can hide it. |
| Repair with 0, 50 or 150 ms added | B applies A's 60 using `CvUnit::setMoves` on the game thread. Both sync messages match. |
| Second order during the delay | The return move spends 60. B discards the first reply, then corrects −1 to 0 using the second result. |
| Early sync | An immediate check while a reply is pending still sees a mismatch. The next move matches after recovery. |
| Confirmed order | The harness holds B's input until the delayed result is available. B corrects within the move, before the first check, without another update. |

Every case except the fault-only control checks the return move and turn 1. Each captures a fresh delta once per move. Serializing a delta consumes changes, so a second sample of the same move can legitimately contain a different set of fields.

## Reproduce on Windows

Use a local BNW 1.0.3.279 installation with all DLC, the Firaxis SDK, VC9 SP1 x86, Windows SDK v6.0A, Git and Python 3.12. Set `$game` to the game folder, `$tools` to the toolchain root from [the build instructions](../../packaging/BUILD.md), and `$stockCache` to a stock BNW profile's cache folder containing `Civ5DebugDatabase.db` and `Localization-Merged.db`. Run from the repository root.

Build the standalone test host once, with a fresh output directory. The script patches a private copy of the pinned checkout.

```powershell
$source = "build/civ5-headless"
$work = "build/peer-test"
git clone https://github.com/ruskyandrei/civ5-headless.git $source
git -C $source checkout --detach 35f44e758de7609622d578d76e48e3e40db138ee
py -3.12 -B tests/mp_probe/build_host.py $source --game $game --toolchain $tools --cache $stockCache --output $work
```

Build the experiment in `build/mp-probe` and run it. The runner generates matching gameplay SQL beside the isolated DLL. Only this test build and the [optional single-player selection test](SP_SMOKE.md) include the experimental hooks. Their saves and DLLs are separate.

```powershell
$vc = Join-Path $tools "Microsoft Visual Studio 9.0/VC"
$win = Join-Path $tools "Microsoft SDKs/Windows/v6.0A"
py -3.12 -B tools/build.py --mp-probe --build-id 0.1.0-phase0 --vc $vc --windows-sdk $win
py -3.12 -B tests/mp_probe/run.py --work $work --game $game
```

The printed run directory holds `results.json`, the seed save, per-process logs and binary unit messages. Timing is measured in milliseconds using the Windows tick counter. All game assets, binaries, local databases and run outputs stay outside Git.

## Simultaneous ruin and ranged orders

Rebuild the host in a fresh directory if it predates the owner argument to `ProbeMission`. Use the same game and DLL as above. The first command runs the scheduling checks alone, without any Civ V files. The second includes those checks and runs the 16 game-core cases.

```powershell
py -3.12 -B tests/mp_probe/windows.py
py -3.12 -B tests/mp_probe/races.py --work $work --game $game
```

The host changes the second slot to a human and verifies both turns are active. For each contest, the runner reuses the draw while reversing the pings and adding independent jitter on each leg. It drives two copies of the world through the order picked by the virtual clock. Each `results.json` entry includes the modeled times and both mission outcomes. See the [multiplayer plan](../../design/multiplayer.md) for timing assumptions and release criteria.

## Independent match worker

Run the same matrix with three processes. The Python coordinator owns the command clock and sends the two ordered inputs to a separate headless game core. The replicas receive only the accepted mission and reference outcome. The coordinator compares the resulting game values after both clients apply it. All sockets bind to loopback. The input is a scripted seat action with a shared click time.

```powershell
py -3.12 -B tests/mp_probe/authority.py --work $work --game $game
```

The console and `results.json` report elapsed milliseconds. The harness delays UDP traffic in real time on both legs. Readiness includes applying the accepted mission to a replica. Release is when the test makes that result available after waiting for the common deadline. Neither time measures rendering. The Windows worker's peak working set includes loading the map. Successful processes discard their two private database copies and retain the seed, logs and results.

### Use a Linux worker with Windows replicas

The headless host runs the CHM gameplay DLL without the Civ V graphical client. Both binaries are Windows x86. Wine runs that same pair in Linux. The local trial used WSL 2, Ubuntu 24.04, a private Wine 11 prefix with `WINEARCH=wow64`, and no display server.

1. Run the Windows test first to generate the DLL, SQL, host, game assets and matching databases. Use a Linux account with Wine on its path, x86 support and access to the Windows work directory through WSL. Keep Wine's default mapping of `Z:` to the Linux filesystem.
2. Stage the following files in a private directory in the default WSL distribution. Copy `civ5headless.exe` from the folder named in `$work/host/out/latest.txt`, `CvGameCore_Expansion2.dll` and `CHM_Gameplay.sql` from `build/mp-probe`, and `wine_worker.py` from this directory. Copy both `.db` files and the `game` directory from `$work`, and `profiles` from `$work/host`. Keep the two directory names. Make the Python 3 script executable. Keep all staged game files local.
3. Initialize the private Wine prefix with `wineboot --init` in Linux. The script defaults to `prefix` under the staging directory. If needed, point the variable below to an executable Linux wrapper that sets `PATH`, `WINEARCH` and `WINEPREFIX` and runs the script without changing directories.
4. Set the Linux path for this PowerShell session. The runner passes each fresh save and the scenario through the process working directory. Only the authoritative game process changes platforms.

```powershell
$env:CHM_TEST_WSL_WORKER = "/var/tmp/chm-worker/wine_worker.py"
try {
    py -3.12 -B tests/mp_probe/authority.py --work $work --game $game
} finally {
    Remove-Item Env:CHM_TEST_WSL_WORKER
}
```

The worker's stdin and stdout travel through `wsl.exe`. The coordinator and delayed loopback traffic stay on Windows. The worker uses Linux temporary storage while playing and copies its reports back after exit. Its peak memory measurement is Linux's maximum child resident set size. This excludes the combined cost of Wine services, coordinator, operating system and other matches. This test does not contact the launcher service or Aliyun.

See [private Linux worker tests](REMOTE.md) for two independent SSH connections, late orders, targeted repair and interrupted drafts against a remote server.

## A dedicated match on one Windows PC

Use a freshly built host, private DLL and Quick Duel stage with `baseline.json` and `seed/saves/Probe.Civ5Save`. These tests are independent of the published launcher.

```powershell
& .\tests\mp_probe\build_launcher.ps1
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_dedicated
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_live
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_assignment
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_human
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_live_draft
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_live_opening
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_live_bound
```

`launcher_dedicated` starts the game before either connection and exercises two periods with no players. Neither seat can reset the game. `launcher_live` runs two copies of `CHM-Network-Test.exe`. Each receives a save from the running server and attaches to one game's loopback endpoint. The Python test supplies ordinary SDK selections to the game and reads evidence after the DLL confirms application. The helper never receives gameplay commands from its parent. The first move injects a one-point movement error in one game only.

`launcher_assignment` requires a private headless host rebuilt with the current `Probe.inl`. It checks that creating a marked local join file for either player leaves the same game running. `launcher_human` uses the scripted driver for a two-turn opening. `launcher_live_draft` sends CHM's own draft callbacks through the standalone network helper. The separate `unit_live.py`, `production_live.py` and `research_live.py` tests take `--stage` directly. Use the Duel fixture for unit actions and Standard for the two popup tests.

Set `$env:CHM_TEST_OUTAGE` to `'step'` or `'uncommitted'` with `launcher_live`, `'production'` with `launcher_human`, or `'draft'` with `launcher_live_draft`. Clear it with `Remove-Item Env:CHM_TEST_OUTAGE` before other tests. [The isolated Linux worker](REMOTE.md#dedicated-match) accepts the same experiments.

`launcher_live_opening` covers ten game-side choices on turn 0. `launcher_live_bound` loads two private marked saves with no forced seat or game type. Both games must keep running through turn 2, each repairing one fault. Check the events under `checks` and the three common opening times under `openings` in the generated `results.json`. Run again with one of `'production'`, `'barrier'`, `'advance'` or `'opening'` for a coordinator interruption. Each fresh test should use a new server unit. The command driver only supplies the game process ID to the private launcher. All choices, including End Turn, go through Civ V.

Run `bound_journal.py`, `view_live.py` and `view_ranged.py` directly with `--stage $stage` for the individual native controls. These cover incorrect assignments, simultaneous opening, late grants, fresh frame reads, one-shot corrections and line of sight.

### Assigned game scenarios

Use the private Quick Duel stage and freshly built test executables. Keep the game installation read-only. The following commands run independent matches. The policy and menu tests can use the local Enhanced User Interface files.

```powershell
$env:CHM_TEST_EUI = Join-Path $game 'Assets/DLC/UI_bc1'
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_live_refusal
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_live_burst
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_live_replace
$env:CHM_TEST_OUTAGE = '1'
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_live_turns
Remove-Item Env:CHM_TEST_OUTAGE
```

The first test clicks a pre-reroll hand, checks that only the sender sees a refusal and retries. The second chooses production twice and presses End Turn before the first answer, and expects all three to follow in order. It also checks one notice for a declined click and for one after End Turn, which stays ended. The third test closes and replaces both games twice while End Turn is pending. The fourth keeps the same games through turn 20 and restarts the authority after the turn 10 pick. Check both policy lists and the opening and closing reports in `results.json`.

To restart the coordinator during turn 0 and then replace one seat while the other keeps playing, set `CHM_TEST_OUTAGE` to `'production'` and run `launcher_live_replace` again. `py -3.12 -B tests/mp_probe/reopen_rules.py` checks the server's side of that handshake without a game or stage.

Confirming war from a movement or ranged popup submits just the declaration. Wait for approval and target again to attack. This fixture checks both popups, the leader event and the stock diplomacy list before a separate ranged attack.

```powershell
$war = py -3.12 -B tests/mp_probe/launcher_live_war.py --prepare $stage
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $war launcher_live_war
```

All deals share the `deal` order. This fixture offers iron and gold per turn for Dyes through both trade screens, without a friendship. It covers refusal, withdrawal, a stale offer and a one-sided request. The coordinator restarts after recording the acceptance, then both seats rejoin from fresh processes. Leave `CHM_TEST_EUI` unset to use the stock screen for both seats.

```powershell
$deals = py -3.12 -B tests/mp_probe/launcher_live_deals.py --prepare $stage
$env:CHM_TEST_OUTAGE = 'deal'
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $deals launcher_live_deals
Remove-Item Env:CHM_TEST_OUTAGE
```

`launcher_live_diplomacy` signs everything else two players can agree on: gifts, treaties mixed with goods, a counter-offer, research and defensive pacts, a paid war on a city-state and a city. It then gives away a unit, denounces and rejoins. Its `--prepare` step checks what the server refuses. `launcher_live_pairs` does this with four players who also chat in private. Prepare it from a four-player stage and add `--seats 4` to `local_launcher.py`. `python3 -B tests/mp_probe/chat_test.py` checks who receives each chat line with up to eight seats, without a game.

Six checks need only a game core and two new folders. `turn_order_test.py WORK RUN` lets two and four players finish the same wonder and send automated scouts to the same ruin, turn after turn, and compares the winners with the drawn order. `congress_test.py WORK RUN` covers the introduction of all players without the World Congress. `augment_order_test.py WORK RUN` covers the administrator's changes to augments and what the game refuses. `balance_test.py WORK RUN` covers P25's buildings and the upkeep of Canals. `transmute_test.py WORK RUN` transmutes until nothing is left in each draft round and checks that every augment could also have been offered. `policy_test.py WORK RUN` ends turns with a policy due, with Policy Saving on and off.

`launcher_live_crowd` moves the units of every player for several turns and compares the whole world, with city-states and barbarians, in all games after each one. Run it on a four-player stage with `--seats 4`. `CHM_TEST_TURNS` sets the number of turns.

`launcher_live_drift` makes one player's game use three more random numbers than the server on three turns. The server puts it right without a reload. `python3 -B tests/mp_probe/random_repair_test.py` checks when it may do so, without a game. `hidden_ratings_test.py WORK SAVE [TURNS]` changes what the players' civilizations secretly think of each other in one of two copies, which must not move the random numbers. It needs a save in which players have met.

`launcher_live_hang` freezes one player's game. 20 seconds change nothing, 30 count as a disconnect, and the player gets the seat back once the game runs steadily. Run it on a two-player stage with `CHM_MATCH_RULES` set to `{"timer":300,"remakeBefore":15,"wait":12}`.

`launcher_live_empire` plays a turn with a player whose state no longer fits in one network packet. Prepare it from a two-player stage and run it with `CHM_MATCH_RULES` set to `{"timer":20,"remakeBefore":15}`.

Unit missions which finish in one step share the `unitmission` order. This fixture lands one paratrooper per seat, refuses stale and unlisted missions, and starts a road outside each player's borders. The coordinator restarts after accepting the first landing.

```powershell
$missions = py -3.12 -B tests/mp_probe/launcher_live_missions.py --prepare $stage
$env:CHM_TEST_OUTAGE = 'unitmission'
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $missions launcher_live_missions
Remove-Item Env:CHM_TEST_OUTAGE
```

The rarer missions need Venice in seat 0 and Portugal in seat 1. This fixture runs an airlift, an intercepted air sweep, both Admiral actions, exotic goods and a concert tour for each seat, then a trade-route plunder and Venice's purchase of a city-state. Both games must agree on units, cities, gold, influence and the seed after each one.

```powershell
py -3.12 -B tests/mp_probe/fresh_stage.py --work $work --civs CIVILIZATION_VENICE CIVILIZATION_PORTUGAL
$venice = '<directory printed on the first line>'
$rarities = py -3.12 -B tests/mp_probe/launcher_live_rarities.py --prepare $venice
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $rarities launcher_live_rarities
```

`launcher_live_standing` replaces, extends and stops orders that units already have: a new build over a running one, a move for a unit without movement, Shift legs behind a farm, and Wake, Cancel All and Stop Automation with Alt held. The preparation step also checks refused orders. The coordinator restarts after accepting the first Alt command.

```powershell
$standing = py -3.12 -B tests/mp_probe/launcher_live_standing.py --prepare $stage
$env:CHM_TEST_OUTAGE = 'sametype'
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $standing launcher_live_standing
Remove-Item Env:CHM_TEST_OUTAGE
```

`launcher_live_cityscreen` annexes, razes, keeps, staffs and automates cities and stops a city-state's gift units. With `CHM_TEST_EUI` set, seat 1 uses EUI's own dialogs. Make its stage with `fresh_stage.py --city-states MINOR_CIV_BUDAPEST`, a militaristic city-state. The preparation step also checks refused orders. Set `CHM_TEST_OUTAGE` to `'citytask'` to restart the coordinator after the first order.

```powershell
$cities = py -3.12 -B tests/mp_probe/launcher_live_cityscreen.py --prepare $stage
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $cities launcher_live_cityscreen
```

`launcher_live_names` is prepared and run the same way. It names cities, units and the Congress from both skins' dialogs, including the longest Chinese names. `CHM_TEST_OUTAGE` can be `'rename'`.

`launcher_live_orders` is prepared and run the same way. It gives each seat about 40 kinds of units and presses their usable buttons and map clicks in random order. After every order it compares units, tiles, cities, trade routes and the random seed of both games with the server's. It reports orders that a panel offers and the server refuses, and refused orders that still changed the server's game. `CHM_TEST_SEED`, `CHM_TEST_STEPS` and `CHM_TEST_TURNS` set the length. `CHM_TEST_ONLY` limits the buttons to names containing one of the given words, and `CHM_TEST_UNITS` sets the units when preparing. `CHM_TEST_RUINS` prepares ancient ruins around the capitals and prints what each one gave.

`launcher_live_ended` clicks End Turn a second time. Its preparation step opens a popup in the end-of-turn pass, first without a match room to show that Civ V would reopen the recorded turn and stall.

`launcher_live_localgame` runs the debug keys, the loading screen, EUI's leader ribbon and the players' names in a live match, each as Civ V or EUI ships it and as patched. Set `CHM_TEST_EUI` for EUI on the second seat.

These need a fresh assigned stage and no preparation:

- `launcher_live_turnkeys` covers Shift+Enter with idle units (`CHM_TEST_TURNKEYS=idle`), End Turn right after an order (`pending`), clicks made before the last one was answered (`clicks`), clicks that meet the last End Turn on its way (`late`), a unit on a long way (`walk`) and a due policy (`policy`, with `CHM_MATCH_RULES='{"timer":20,"remakeBefore":15}'`).
- `launcher_live_reopen` goes on after End Turn. `CHM_TEST_REOPEN` is `orders`, `race`, `slow`, `crossing` or `lost`. `restart` also needs `CHM_TEST_OUTAGE=reopen`.
- `launcher_live_turnstorm` presses, takes back and gives orders at random while connections fail. `CHM_TEST_STORM` is a seed, or `'SEED TURNS DELAY'` with the seconds player 2's line takes each way. A failure prints what was pressed. The same seed repeats the presses, not their exact timing. `CHM_TEST_COPIES` adds games that close and load again (`1`), players who stay away (`leave`) or losses in turn zero and during a pause (`zero`).

`launcher_live_start` drops one game's turn-opening acknowledgements while both players give orders. It needs a fresh assigned stage and no preparation.

```powershell
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_live_start
```

City-state buyouts and tile-improvement gifts need Austria in seat 0. Rome improves a tile through the stock or EUI map click, then Austria buys the city-state and annexes it. The preparation step also checks refused orders and reloads a save with the annex or puppet choice still open. The coordinator restarts after accepting the buyout.

```powershell
py -3.12 -B tests/mp_probe/fresh_stage.py --work $work --civs CIVILIZATION_AUSTRIA CIVILIZATION_ROME
$austria = '<directory printed on the first line>'
$buyout = py -3.12 -B tests/mp_probe/launcher_live_buyout.py --prepare $austria
$env:CHM_TEST_OUTAGE = 'buyout'
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $buyout launcher_live_buyout
Remove-Item Env:CHM_TEST_OUTAGE
```

A nuclear strike uses the same order. This fixture refuses a strike while war is impossible, then lets one bomb start the war through the map click and the other seat answer. Each striking game makes one stray random draw while its click is held. Damage, fallout and the seed must still match, and the pending friendship offer must be gone. The coordinator restarts after recording the first strike. Set `CHM_TEST_EUI` to use the EUI click for the second seat.

```powershell
$nuke = py -3.12 -B tests/mp_probe/launcher_live_nuke.py --prepare $stage
$env:CHM_TEST_OUTAGE = 'unitmission'
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $nuke launcher_live_nuke
Remove-Item Env:CHM_TEST_OUTAGE
```

Worker and scout automation share the `automate` order, which only turns it on or off. This fixture automates one of each per seat and compares both games after every turn opening. The coordinator restarts after recording the first stop. A second stop follows the reconnect, and the match must still reach turn 3. A worker's order also carries the player's own two options for automated workers. `launcher_live_options`, prepared and run the same way, gives each seat other options and checks that both games build alike.

```powershell
$automation = py -3.12 -B tests/mp_probe/launcher_live_automation.py --prepare $stage
$env:CHM_TEST_OUTAGE = 'automate'
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $automation launcher_live_automation
Remove-Item Env:CHM_TEST_OUTAGE
```

City capture shares one `capture` order for Annex, Puppet, Raze and Liberate. This fixture loads both games with an undecided city which Carthage took from Rome and Rome took from a city-state. Carthage clicks Liberate in the stock popup, which EUI also uses. The coordinator restarts after recording the choice. The script prepares its own save and sets the outage itself.

```powershell
py -3.12 -B tests/mp_probe/launcher_live_liberation.py --stage $stage
```

A Shift click sends an idle unit at once. After the unit has used its movement, each further click adds a leg through `queuemove`. Route To uses `routeto`. Later turns of a road run in the SDK's end-of-turn pass, like an ordinary build. This fixture queues, cancels and replaces legs, checks two legs in one resume, and finishes a road with movement to spare. The match must still reach turn 4. The coordinator restarts after recording the first queued leg.

```powershell
$waypoints = py -3.12 -B tests/mp_probe/launcher_live_waypoints.py --prepare $stage
$env:CHM_TEST_OUTAGE = 'queuemove'
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $waypoints launcher_live_waypoints
Remove-Item Env:CHM_TEST_OUTAGE
```

Use the equal-difficulty Quick Duel directory from `fresh_stage.py --work $work` as `$fresh`. Carthage takes card 49 on turn 10 and spends both promotions before the turn can close. Set `CHM_TEST_EUI` to the private UI_bc1 folder for the EUI unit panel. This run restarts the coordinator after accepting the first promotion.

```powershell
$env:CHM_TEST_OUTAGE = 'promote'
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $fresh launcher_live_promotion
Remove-Item Env:CHM_TEST_OUTAGE
```

To play a complete short match in two assigned SDK games, run `fresh_stage.py --work $work --turn-limit 12` with the matching gameplay SQL. Set `$short` to the printed directory. Both games pick from untouched hands, found cities, choose production, research and policies, and spend promotions. The test compares the SDK scores, both final receipts and each game's position with the authority.

```powershell
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $short launcher_live_limit
```

For simultaneous contests, prepare a fresh save for each scenario. A helper measures its underlying RTT and the test delays each leg to approach the selected profile. The game clocks and the server priority draw are independent.

```powershell
foreach ($scenario in 'ruin','ranged') {
    $env:CHM_TEST_CONTEST = $scenario
    $contest = py -3.12 -B tests/mp_probe/contest_stage.py --stage $stage --kind $scenario
    foreach ($n in 0,1,2,3) {
        $env:CHM_TEST_PROFILE = "$n"
        py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $contest launcher_live_race
    }
}
Remove-Item Env:CHM_TEST_PROFILE, Env:CHM_TEST_CONTEST
```

Profiles 0 and 1 use 50/150 ms and 150/50 ms RTT. Profiles 2 and 3 add independent jitter of up to 10 ms on each leg. With `CHM_TEST_NEXT_WINDOW=1`, the faster link clicks one full window later and must lose. The test consumes a discarded synchronized draw on one client while the clicks are held. Verify the result against the server and the original process IDs. Times end at mission dispatch in the DLL.

Stage the menu packages **without a save**. The private launcher supplies a new one in each game directory. Use a private host built with the same checkout.

```powershell
$env:CHM_TEST_STOCK_PACKAGE = py -3.12 -B tests/mp_probe/join_ui.py --game $game
$env:CHM_TEST_EUI_PACKAGE = py -3.12 -B tests/mp_probe/join_ui.py --game $game --eui $env:CHM_TEST_EUI
$card = py -3.12 -B tests/mp_probe/use_live.py --stage $stage --prepare
$env:CHM_TEST_OUTAGE = 'use'
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $card launcher_live_menu
Remove-Item Env:CHM_TEST_OUTAGE
```

This uses the packaged CHM HUD with recorded control callbacks and the stock or EUI loaders. The server restarts between accepting the warrior's S04 card activation and sending its decision. Both games must remain open, use one charge, and continue to the other player's pick. Set `CHM_TEST_EUI_SEAT` to `0` to exchange the two menus.

## Two launchers on one Windows PC

Build the private console launcher after changing its C# sources. Set `$stage` to the Quick Duel directory printed by `run.py` or `stage.py`. For Standard, use the directory printed by `scale.py` as `$standard`. Each directory must contain `seed/saves/Probe.Civ5Save` under the same host build as the two clients.

```powershell
& .\tests\mp_probe\build_launcher.ps1
py -3.12 -B tests/mp_probe/local_launcher.py --stage $stage launcher_encounter
py -3.12 -B tests/mp_probe/local_launcher.py --stage $stage launcher_opening
py -3.12 -B tests/mp_probe/local_launcher.py --stage $stage launcher_observer
py -3.12 -B tests/mp_probe/local_launcher.py --stage $stage launcher_exchange
py -3.12 -B tests/mp_probe/local_launcher.py --stage $stage launcher_prior
py -3.12 -B tests/mp_probe/step_rules.py --stage $stage
py -3.12 -B tests/mp_probe/local_launcher.py --stage $stage launcher_rejoin
py -3.12 -B tests/mp_probe/local_launcher.py --stage $stage launcher_ready
py -3.12 -B tests/mp_probe/local_launcher.py --stage $stage launcher_barrier
py -3.12 -B tests/mp_probe/local_launcher.py --stage $stage launcher_auto_turn
py -3.12 -B tests/mp_probe/local_launcher.py --stage $standard launcher_expansion
py -3.12 -B tests/mp_probe/local_launcher.py --stage $standard launcher --turns 30 --route both --blocked --replace
py -3.12 -B tests/mp_probe/local_launcher.py --stage $standard launcher_building
```

The driver starts two copies of `CHM-Match-Test.exe` and a separate referee. All three game cores use the private Windows host. The two launchers connect to the coordinator on separate loopback ports. This needs no SSH, Steam matchmaking or second player. Each test retains its reports in the printed directory. The [remote test descriptions](REMOTE.md#run-two-launcher-instances) give the same tests' expected decisions, corrections and SDK checks.

To interrupt the coordinator after it commits the first of two staggered clicks, run the following test. For a restart during a queued move, set `CHM_TEST_OUTAGE` to `resume` and run the Standard command above. The replacement coordinator opens the same SQLite journal, with fault injection disabled. The driver removes the temporary runtime directory on exit.

```powershell
$env:CHM_TEST_OUTAGE = "between"
try {
    py -3.12 -B tests/mp_probe/local_launcher.py --stage $stage launcher_stagger
} finally {
    Remove-Item Env:CHM_TEST_OUTAGE
}
```

Use `launcher_rejoin` with the same temporary environment setting, choosing `exchange`, `uncommitted` or `held` for the [separate replacement tests](REMOTE.md#replace-one-client). A replacement process fetches a server save. Only use this path when the player has already left the game. An ordinary connection loss must preserve the running game.

## Selected units

Use the seed from the private worker staging step to compare normal selection with the held move and ranged attack for each seat.

```powershell
py -3.12 -B tests/mp_probe/selection.py --work $work --save "$stage/seed/saves/Probe.Civ5Save"
py -3.12 -B tests/mp_probe/gate_udp.py --work $work --save "$stage/seed/saves/Probe.Civ5Save"
```

The host loops the normal SDK send back through the mission handler. The probe measures those sends, holds both test selections and compares the winner's outgoing unit message with the normal control. The server tests in [REMOTE.md](REMOTE.md) submit the actual held payload from each client.

The second test uses a private loopback socket per game. The DLL sends the order when the active player selects it and polls for a decision during the game update. The same clients first receive a window with no winner, then a valid result. The test also checks duplicate and stale decisions, an unrelated sender and a subsequent unarmed move. Only the private launcher probe supplies `CHM_PROBE_GATE_PORT` to its child process.

## Manual End Turn controls

Run `py -3.12 -B tests/mp_probe/turn_gate.py --work $work --save "$stage/seed/saves/Probe.Civ5Save"` with the test DLL and a new host build. One seat uses the ordinary End Turn control, the other resolves Shift+Enter through the game's action table. With a CHM hand open, both must remain blocked even when the base game would allow the turn to end.

Once eligible, the control is held before the achievements, autosave, turn-complete send and forced-end effects. Its confirmation must match the local turn, seat, request and control. The game checks eligibility again. A repeated click or a stale confirmation must produce no additional send. Compare both clients' first SDK messages while they wait. The host counts calls to `sendTurnComplete` and separately models the other player's ready message and the final all-ready barrier. The retail engine owns delivery of these messages.

### A queued move across End Turn

Run `py -3.12 -B tests/mp_probe/auto_move.py --work $work --save "$standard/seed/saves/Probe.Civ5Save"` on the Standard seed described below, with the AutoMoves callbacks in both the private DLL and host. Each seat in turn selects a route for a warrior on turn 26 that needs a second turn to finish. Test a clear destination and a destination occupied by another warrior first.

In the untreated clear-path cases the owner reopens turn 27 after the other player has advanced. The test checks the actual late `sendTurnUnready` calls. With the hold enabled, the DLL intercepts the queued move before enabling End Turn. Shift+Enter must leave it pending. Verify the unit and its destination against the server's current mission, deliver the SDK auto-mission to all three games and wait for the unit to finish. Let its owner explicitly choose Skip, compare the owner's first SDK messages to the server and use the ordinary End Turn button. Both players must send once and all three games must agree on turn 28. This local regression supplies the network callbacks directly.

## Standard map and checkpoint replay

Use a fresh host build and the same probe DLL for all three cores.

```powershell
py -3.12 -B tests/mp_probe/scale.py --work $work --turns 100 --checkpoint 80
py -3.12 -B tests/mp_probe/scale.py --work $work --turns 180 --checkpoint 139 --inspect-world
```

Two simultaneous human players, six major AIs and 16 city-states start on Standard Continents at Quick speed. The test records the time from the last human ending a turn until both humans can act again. It compares each seat's private view with the server every turn. At the checkpoint it saves the authoritative game, continues playing, then reloads the save into three new processes and checks the loaded maps and the replayed views against the original run. The printed directory contains the seed, logs and `results.json`. Omit `--checkpoint` for a single uninterrupted run.

The second command checks synchronized random seeds and adds server-only snapshots of all living players, units, cities and spies to the replay comparison. It reports the first differing field. Keep these private records on the test machine. Only the local simulation acting as referee loads `scale.lua`.

## Local sequential save

Run `py -3.12 -B tests/mp_probe/retail_save.py --work $work --save $copy` on a private copy of a two-human sequential multiplayer autosave between turns. Use the matching private DLL and game data. This case expects both humans in slots 0 and 1 waiting for the AI to finish, with existing production queues. Keep personal saves local. The script removes its scratch directory and prints aggregate results.

The host preserves each human's activation state on load. After the AI finishes, the test restores both outstanding turn-complete acknowledgments. Wait one more game update after activation for the units to refresh before sampling. A local turn-51 save reached turn 62 with the original options. All 98 unit and 20 city samples agreed across three processes. Three fresh processes reproduced the final seven turns from a turn-55 checkpoint. This exercises the saved world and SDK messages without running the retail network.

## Comparing a received SDK message

Run `py -3.12 -B tests/mp_probe/archive_compare.py --work $work --save "$stage/seed/saves/Probe.Civ5Save"` on the Quick Duel seed. Use the latest private DLL. The test passes unchanged unit and city messages into the live receiver's `FAutoArchive::findMismatchedVariables` and checks that the SDK read the whole message. It never applies the incoming values. Check the number of mismatches before and after the correction. The winning archer's own 44-byte message omits unchanged health. An owner that gained and then lost a spurious point of health includes the corrected value in 52 bytes.

Run `py -3.12 -B tests/mp_probe/visible_opponent.py --work $work --save "$stage/seed/saves/Probe.Civ5Save"` on the same seed. The first winner must disappear from the opponent's report when sight is lost. For the other winner, correct one visible HP, then move the losing player's two sources of sight away. Repeating the correction in the same turn must fail after sight is lost.

## Limits

For timing evidence from an existing retail session with message logging enabled, run `py -3.12 -B tests/mp_probe/retail_timing.py "$logs/net_message_debug.log"`. The read-only report groups outgoing sync packets by completed network barrier. It records observed packet timings and omits names, addresses and message bodies.

A headless run cannot establish when the retail executable checks incoming data or decides to reload. The next live test needs two independent retail clients and a control fault that actually triggers the visible resync. Keep the built-in checks enabled, then repeat with the confirmed move and observe both clients through the following turn. The combat cases exercise ordering and health correction on a surviving archer. Recovery after divergent unit deaths or a machine restart remains untested.

The pinned host reports a database warning about a missing `Type` column during new-game creation with the tested stock cache. The paired loads do not report it. Both peers start from one saved world.

The host uses [civ5-headless by ruskyandrei](https://github.com/ruskyandrei/civ5-headless/tree/35f44e758de7609622d578d76e48e3e40db138ee). The private build keeps its [GPLv3 license](https://github.com/ruskyandrei/civ5-headless/blob/35f44e758de7609622d578d76e48e3e40db138ee/LICENSE) and source notices. The test host extensions are copyright 2026 Alan Wang, GPL-3.0-only.

## Eight seats without a match

Two checks need only the compiled C# programs and Windows Python. They stand in for the server and Civ V, with this player in seat 5 of eight. `helper_seats.py` covers other players' choices, contested windows, End Turns, a silent correction and an elimination. `room_seats.py` covers the launcher's room for eight players, an elimination and a remake after it. Without OpenSSL, pass it a folder holding `game.crt` and `game.key`.

`lua5.1 tests/RoomScreen.lua` checks the room screen. `lua5.1 tests/TurnClock.lua PACKAGE/UI/MPTurnPanel.lua tests/mp_probe` checks the turn clock, notices, names and connection marks.

## Website to result

`tests/test_match_site.py` and `tests/test_match_service.py` need no game. The complete path runs the website and match service on Linux with an unpacked package from `fresh_stage.py` and Windows Python under Wine for the two players.

```sh
CHM_TEST_ROOM_STEP=remake python3 -B tests/match_from_website.py PAYLOAD NEW_FOLDER \
    WINDOWS_PYTHON tests/mp_probe/room_play.py --stage STAGE --host 127.0.0.1 --unit local
```

`room_play.py` uses the launcher's own `RoomPlay.cs` through `RoomPlayTest.exe`. Use `return` for a player who leaves and comes back, `rescue` for a player whose game goes wrong five times, and `next` for a second room in the same running games. `website_match.py` covers the same path with the older test launcher. Set `CHM_TEST_CUSTOM='{"map": "Archipelago"}'` to play a custom room with those changes.

With `CHM_TEST_MOD=bnw` and `plain_match.py`, the same path plays plain Brave New World from `build/mp-bnw`. Build that core before `fresh_stage.py`, so the package holds both. The players vote for a new map, found cities, lose and regain a connection, fight, return in a new game and concede. It takes about a minute and a half on Oval, a custom room.

`tests/test_live_view.py` looks for hidden information in the live map without a game. `live_view_test.py WORK NEW_FOLDER --save SAVE` plays the same turns with and without the server's recorder, compares the saves and prints how long each step held the game.

`tests/ledger_from_website.py PAYLOAD NEW_FOLDER COMMAND` with `website_ledger.py` checks the numbers saved with a match. The game is killed on turn 10, just after its checkpoint, and the match is set aside on turn 11. The saved numbers must equal one uninterrupted run of the same orders. It takes about two and a half minutes.

`custom_maps.py` creates real maps from custom settings on Linux and reads the settings back from the game. `tests/test_custom_rooms.py` checks the same lists without a game.
