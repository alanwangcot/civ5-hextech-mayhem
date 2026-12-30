# Private Linux worker test

Use the [host and probe DLL build steps](README.md) on Windows. Rebuild the host in a fresh directory after changing `Probe.inl` or `build_host.py`. Use a private Linux machine you administer, with systemd, Python 3, SSH, socat and a Wine runtime that supports the x86 host. The launcher and published mod packages are independent of this experiment.

## Stage one match

Run the following from the Windows repository. Set `$work` and `$game` as in the build steps. The runner creates a fresh save, a baseline and a private archive. Keep the archive, DLLs, databases and game files out of distribution packages and out of Git.

```powershell
py -3.12 -B tests/mp_probe/stage.py --work $work --game $game
```

Use the printed directory as `$stage`. For a playable match use [fresh_stage.py](PLAYER.md#start-a-match) instead of the scenario setup above. Both commands include the exact coordinator, Lua reports, invitation tools, build ID and startup scripts in the private archive.

On the Linux machine create an administrator-only directory outside all web roots, for example with `mktemp -d /var/tmp/chm-mp-test.XXXXXXXX`. Transfer `game.tar.gz` there and verify it against the local SHA-256. From that directory run the following commands.

```sh
mkdir -m 755 payload
tar --no-same-owner -xzf game.tar.gz -C payload
```

The Aliyun trial unpacked the Wine 11 stable amd64 and i386 packages under `payload/opt/wine-stable` and placed the required `libunwind.so.8` and its notice in `payload`. The worker used Wine's WoW64 mode with no display. The test made no changes to system packages. Use the same DLL, SQL, seed, host and Lua files on both ends. Verify transferred files and make the staging tree writable only by its administrator.

## Run the worker

Choose a unique test unit name beginning with `chm-mp-`. From the private directory on Linux, start the transient service and check for the two Unix sockets after Wine initializes.

```sh
unit=chm-mp-example
sh payload/isolate.sh "$unit"
systemctl show "$unit" -p ActiveState -p MemoryCurrent -p MemoryPeak -p TasksCurrent
ls -l "/run/$unit"
```

The service runs under a dynamic user with a private network namespace. Its only game endpoints are Unix sockets in its mode-0700 runtime directory. The two local processes use SSH sessions with verified host keys and remote `socat` to reach those sockets. The administrator account needs permission to open them. Seat 0 controls the older scenario tests. The dedicated variant below gives the two seats equal privileges. This private harness assumes trusted inputs and must stay off public sockets.

The service has a 35 minute lifetime, a 512 MiB memory limit and a CPU quota of 65% of one CPU. Its private Wine prefix needs about 1.4 GiB of disk in addition to the staged files. Confirm free space and check existing services before and after testing. Keep deployed data, signing keys and HTTP routes outside the worker's view.

### Dedicated match

Start the following variant with a fresh unit and the Quick Duel seed. It opens the game before admitting either player. The supervisor supplies the room ID for its entire lifetime, including coordinator replacement. The ID is a journal identifier. Access is controlled by the private sockets and SSH.

```sh
unit=chm-mp-example
CHM_TEST_ROOM="$(tr -d - </proc/sys/kernel/random/uuid)" sh payload/isolate.sh "$unit"
```

Wait for both sockets. On Windows build the private helpers, then run **one** test per fresh unit. The supervisor owns shutdown. See [Finish](#finish) before reusing the same unit name. A game remains open after both clients exit.

```powershell
& .\tests\mp_probe\build_launcher.ps1
$remote = @("--stage", $stage, "--host", $hostAlias, "--unit", $unit)
py -3.12 -B tests/mp_probe/launcher_dedicated.py @remote
# Use a separate fresh dedicated unit for this next command.
py -3.12 -B tests/mp_probe/launcher_live.py @remote
# For the assigned-client trial, start one more fresh dedicated unit.
py -3.12 -B tests/mp_probe/launcher_live_bound.py @remote
```

The first test covers joining and leaving in either order. The second runs a pair of background helpers and sends gestures only to the two game cores. For the latter, set `CHM_TEST_OUTAGE=step` on both the service launch and Windows test process to interrupt the coordinator after committing a move. Use `uncommitted` for the earlier interruption. Clear the variable after the test. The other scenarios in this document use the original driver-enabled service.

The third test needs the updated headless host on both sides. Its independent clients use marked initial saves and the network helper's assigned ports. For the interrupted final check set `CHM_TEST_OUTAGE=barrier` on both sides when starting this test. Expect the replacement to recover 11 decisions. Both original clients must reach turn 2 at sequence 16 and match the server. No save is transferred on reconnect.

### Direct player invitations

Players can join a dedicated match without SSH. The host needs OpenSSL, `systemd-socket-activate` and `/usr/lib/systemd/systemd-socket-proxyd`. Use [the saved match command](#keep-a-match-between-sessions) for normal play. For a disposable test, start with a new unit. The example uses loopback only.

```sh
unit=chm-mp-invites
export CHM_INVITE_HOST=127.0.0.1 CHM_INVITE_PORT=45321
CHM_TEST_ROOM="$(tr -d - </proc/sys/kernel/random/uuid)" sh payload/isolate.sh "$unit"
```

Wait for the match to report ready. The isolated coordinator listens only on `/run/$unit/game.sock`. To enable TCP, the operator runs this separate command on the host.

```sh
python3 -B payload/forward_invites.py "$unit" 127.0.0.1 "$CHM_INVITE_PORT"
```

For remote play, set `CHM_INVITE_HOST` to the DNS name or IP address used by the players before starting the match. Replace the forwarder's loopback address with one explicit local IP and use the advertised port. The forwarder runs as the match user and passes encrypted bytes to the game socket. It stops with the match. The command makes no firewall changes.

Privately give each player only their own `/run/$unit/seat0.chmjoin` or `seat1.chmjoin`. These files grant access to a seat for this match, including reconnects. Keep `game.key` on the server. Leave the invitation endpoint unchanged when restarting the coordinator.

### Keep a match between sessions

Choose a unique unit name for each retained match. Use the same name, build and address for every session of that game. From the private staging directory, start or resume the game with a single command. The default listener is local to the server.

```sh
python3 -B payload/host_match.py chm-mp-private-duel --port 45321
```

For two PCs on a private network, pass `--listen` with the server's IP on that network. If players use a different address, set `--host` to their DNS name or IP. Both must reach the port. The command starts the isolated worker and forwarder, verifies the TLS listener without claiming either seat and prints only the invitation paths. It makes no firewall or web service changes.

Give each player their respective invitation from `/var/lib/chm-mp-private-duel`. The supervisor creates private state with mode 0700 for this match. It holds the original opening, room ID, build, decisions, checkpoints, certificate, key and both tickets. The saved game's test certificate is valid for 30 days. Keep the entire directory private. Only the two invitation files leave the host for normal play.

Stop the example session with `systemctl stop chm-mp-private-duel`. The listener follows the service. The saved match command defaults to four hours per session. Use `--minutes 35` for a bounded trial. Repeating the command resumes the saved game even if a different opening has since been staged. A player who has quit can reopen the same invitation. Opening a new invitation waits up to 45 seconds for an available service. A game already joined keeps trying while Civ V is open. If the network silently stops passing data, five missed three-second presence updates release the stale connection. The reconnecting helper catches up from the last received command.

For the two-client interruption check use `launcher_live_saved.py` on a fresh retained Quick Duel with the two private invitations and public certificate in the driver's `RUNTIME_DIRECTORY`. At `Ready for a complete service stop`, stop and restart the service and forwarder. Keep both games running. They should return to the first player's completed turn and advance after the other player ends it. The separate `worker` outage on a transient invitation game runs with `launcher_live_idle.py`. It interrupts the game core at the first committed reroll. The coordinator and game core should both change, and each client should apply the decision once.

## Run the Windows clients

Use a verified SSH alias for `$hostAlias`. Set `$unit` to the name chosen above. Run one test at a time. Each starts two game processes locally. The results JSON and per-client logs stay in a fresh directory under `$stage`.

```powershell
$remote = @("--stage", $stage, "--host", $hostAlias, "--unit", $unit)
py -3.12 -B tests/mp_probe/online.py @remote
py -3.12 -B tests/mp_probe/cutoff.py @remote
py -3.12 -B tests/mp_probe/repair.py @remote
py -3.12 -B tests/mp_probe/resume.py @remote
py -3.12 -B tests/mp_probe/duel.py @remote
```

* `online.py` records two draws per scenario at real latency and the four mirrored ping profiles. Each client selects its own unit in the DLL. Neither native transmission nor a unit sync delta is allowed while waiting. Only the confirmed winner reaches the other client. The best of seven clock measurements estimates the offset for each client. The results distinguish readiness from actual application of the mission.
* `cutoff.py` drops, delays, repeats or changes the owner or target of a competing order. Each client also receives a stale confirmation and a wrong-target confirmation before the valid response. No missing client can hold a completed window open.
* `repair.py` records each client's SDK message before reading the reference message for comparison. The control case deliberately withholds a correction. A mismatch is expected only for that client. Movement uses the DLL's real 28-byte response. The city case models a single extra production point. The archer case repairs a surviving unit before its return shot and checks health and XP again on turn 1.
* `resume.py` restarts the game process twice from a mid-draft checkpoint. The coordinator keeps the action log. This tests reconnect and replay with the same two local processes.
* `duel.py` plays 30 turns as two different humans with simultaneous turns. Both submit picks using their own revisions. Cities, research and unit skips follow a fixed script. Each client reports only its own view and checks that the other hand and offer history are hidden by the CHM API. The server compares each view at the current action number. The test adds one production point to one capital on turn 3 and the other on turn 13, repairs each in place and checks each subsequent turn. Both humans must finish before the AI can move.

For the Standard map test, use the printed directory from [scale.py](README.md#standard-map-and-checkpoint-replay) as `$stage`. With the private unit stopped, replace its `payload/Probe.Civ5Save` with the exact `$stage/seed/saves/Probe.Civ5Save` used locally. Start the unit and run `duel.py` with the new stage and `--turns 100`. Restore the small seed on both ends before running the contest tests.

On turns 1, 3, 13 and the last playable turn, each human core records its outgoing SDK unit and city messages before requesting the server's reference bytes. The two repairs must match before another player finishes the turn. The server samples each active seat separately and retains all AI messages locally. The test records per-object byte counts in `results.json`.

Rebuild the headless host for random checks. Its `GetSeed` signature must match the BNW DLL's 32-bit return value. The driver discards one random draw on seat 0 at turn 5 and on seat 1 at turn 11. It checks the SDK's own mismatch response in the first case and repairs before the first check in the second. Both continue into the following turns. The test does not replace the generator after a different outcome has already changed the world.

### Interrupt a duel after recording a pick

For this test start a fresh unit with `CHM_TEST_OUTAGE=1 sh payload/isolate.sh "$unit"`. The coordinator exits once on turn 10 between committing the first pick and sending its acknowledgment. The supervising shell starts one replacement in the same isolated unit. Run the client test with the matching expectation.

```powershell
$env:CHM_TEST_OUTAGE = '1'
try { py -3.12 -B tests/mp_probe/duel.py @remote }
finally { Remove-Item Env:CHM_TEST_OUTAGE }
```

Both local game processes must survive. The test requires a new coordinator and a new game process, exactly one unacknowledged action on each channel and six recorded picks by turn 30. The SQLite log in the private runtime directory disappears when the service stops.

The worker saves every tenth turn after all AI activity and records the save with the advancing order in a single SQLite transaction. It keeps earlier orders for a client that was already behind. The coordinator loads the most recent checkpoint and replays only its suffix. The two clients stay in place. To test a later interruption on the Standard fixture, set `CHM_TEST_OUTAGE=late` on both sides and use `duel.py` with `--turns 100`. The server will exit on the first completion on turn 84. After recovery the first player must still be marked ready and only the other player can advance the turn.

### Replace the entire service

Start the private service with `CHM_TEST_OUTAGE=handoff` and the same Windows client command as the turn-10 interruption. The supervisor creates `/run/$unit/handoff-ready` after the writer exits. Within the next 120 seconds, verify there is no live writer, SQLite journal or WAL. Copy the closed `duel.sqlite` to the administrator-only staging directory and check it with `PRAGMA quick_check`.

Stop that test unit and verify its runtime directory is gone. Install the copy as a read-only `payload/handoff.sqlite` inside the private staging directory, then run `CHM_TEST_OUTAGE=restore sh payload/isolate.sh "$unit"`. Check that the systemd invocation ID changed. The two local games allow 90 seconds for this cold start and must receive the missing action only once. After stopping the replacement worker, remove both handoff copies. Never stage a personal save for this experiment.

### Run two launcher instances

Compile the private console entry point and the normal C# launcher sources together. The build goes to `build/mp-session`. It uses no release keys or installer and does not change the existing launcher. Each instance starts a local game, opens one of the test SSH streams and reads the seat's private hand from the game. Python supplies scripted input and checks the results. The launcher handles order sequencing, duplicate suppression, reports, corrections and recovery of the recorded pick.

```powershell
& ./tests/mp_probe/test_session.ps1
& ./tests/mp_probe/build_launcher.ps1
py -3.12 -B tests/mp_probe/launcher.py @remote
py -3.12 -B tests/mp_probe/launcher_mission.py @remote
py -3.12 -B tests/mp_probe/launcher_timing.py @remote
py -3.12 -B tests/mp_probe/launcher_moves.py @remote
py -3.12 -B tests/mp_probe/launcher_repair.py @remote
py -3.12 -B tests/mp_probe/launcher_retry.py @remote
py -3.12 -B tests/mp_probe/launcher_encounter.py @remote
py -3.12 -B tests/mp_probe/launcher_opening.py @remote
py -3.12 -B tests/mp_probe/launcher_stagger.py @remote
py -3.12 -B tests/mp_probe/launcher_draft_move.py @remote
py -3.12 -B tests/mp_probe/launcher_archer.py @remote
py -3.12 -B tests/mp_probe/launcher_observer.py @remote
py -3.12 -B tests/mp_probe/launcher_exchange.py @remote
py -3.12 -B tests/mp_probe/launcher_prior.py @remote
py -3.12 -B tests/mp_probe/launcher_rejoin.py @remote
```

The first script tests the launcher with local callbacks. The live probe submits both picks together. It places an opponent's order ahead of the first capital comparison and closes one player's channel before the second. Each launcher must apply missing orders once and recheck the current state before accepting a repair. A pending pick can be retried only if the original hand is still open at the same revision after reconnecting.

On turns 20 and 23 both players finish before the last repair. The driver delays the second report by more than 200 ms. The worker must hold the last completion until both seats agree, then advance once. On turn 20 a spent warrior incorrectly has one movement point. On turn 23 a city's production is one point ahead. The client captures the first outgoing SDK messages after correction, before it releases the native completion. All must match the server. The Python-driven match tests held city repairs on turns 4 and 14.

Use `launcher.py @remote --early-sync` on the same Duel seed as a negative control. It deliberately sends the SDK check before each repair. It expects only the affected value to differ in the first message and a shorter second message after correction. The control tests why the first send must wait. A normal run must pass without that option. For a longer session use `launcher.py @remote --turns 100`.

On turns 22 and 23 each player moves a warrior out and back through the game's selection handler. Both orders in a window share one recorded decision. The second client disconnects after the return steps were committed. It must apply the missed decision once. On the Standard seed, also check the signed terrain cost on a separate warrior before the production fault.

Use `CHM_TEST_OUTAGE=held` on both ends with `launcher.py` to restart the coordinator after acknowledging that final completion. The worker records the request separately until it commits the turn advance. After restart, both launchers must verify their state again. The test requires the same order number on reconnect, a successful city correction and one advance without another press of End Turn. The turn-20 checkpoint and the next 13 orders include the two movement windows. The server replays accepted steps in their original order without another priority draw.

`launcher_mission.py` runs both contest types over the real connection and the four mirrored RTT profiles. The script starts the fixtures and measures results. A separate loopback socket connects each launcher to its own game, carries the actual selected order and delivers the winning order for the next game update. A pick of random priority is fixed for each pair of mirrored profiles. Add `ipc_ms` and `applied_ms` for the interval from a scripted selection trigger to its observed resolution. This includes local dispatch and excludes rendering.

To test a coordinator interruption, use the same server and client environment settings as for `duel.py` above. To check concurrency, run the two scripts at the same time against separate unit names and separate runtime directories. Each unit needs its own private Wine prefix. Check available disk and memory before starting the second one.

`launcher_timing.py` removes the preset clock and priority seed from the ruin and archer trials. Each launcher measures its selection using its estimated server time. The referee waits for the earliest eligible 20 ms window, even if a later window arrived first. The runner distinguishes a tie, a later click, a missed admission and a late result. Spaced races give the higher-ping player a 25 or 28 ms head start. Check the measured timestamps and arrival order before counting a reversal.

`launcher_moves.py` keeps both launchers open across two moves by each player and one window with no input. It then runs two contests for an empty hex with opposite draws. The server receives the destination from the selecting player. A watching client receives the result without submitting a competing move.

The paired cases move both units in the same window under mirrored 50/150 ms profiles with jitter. They test independent moves, following into the first unit's former hex and a one-point movement fault. A single local datagram carries the server's ordered decisions and movement counts. Both clients must apply the steps in the same update. Compare each moving player's own SDK message to the corresponding server sample. Use `march_rules.py --work $work --save "$stage/seed/saves/Probe.Civ5Save"` locally to test invalid, stale and exhausted moves.

`launcher_repair.py` injects a one-point movement error on the acting or watching client. It compares the actor's first outgoing unit message to the server's after each step. Each negative control withholds the server value and must produce a different message. Every corrected run must also complete the return step with identical state.

`launcher_retry.py` disconnects one launcher after the server applies the move and before it sends the result. The mover, watcher, contest winner, contest loser and second mover in a pair each reconnect once. The held game must receive the same decision as the other seat, apply it once, and keep playing. A read for an old room or window must fail. The worker retains only its latest movement decision, until the next window starts. Recovery time can exceed the normal 200 ms target.

### Replace one client

Use the Quick Duel seed for `launcher_rejoin.py`. The second launcher's process and game exit seven times in the same room. The first player stays connected. Check the draft, selected move and lethal shot through turn 3. A held End Turn must release once. A click that never left the old process must stay unsubmitted. A committed completion applies immediately with zero fresh native sends.

The player returning to the same seat needs the room and gameplay build. The private authority sends the most recent settled opening or the room's turn-zero seed if there is no checkpoint yet. Only the replacement writes `Rejoin.Civ5Save` in its new working directory and starts a game. Ordinary connection recovery reuses the existing local game. The private connection carries a complete save with information for both sides. Keep the SSH credentials and saves restricted to the test environment.

For simultaneous loss of the client and the authority, run `launcher_rejoin.py` again with one of the following `CHM_TEST_OUTAGE` values on both ends. Use a fresh worker for each interruption and clear the variable afterward.

| Value | Expected result |
| --- | --- |
| `exchange` | The server committed a move before losing the client. The live opponent and newly loaded mover receive the same result once. |
| `uncommitted` | A cancellation leaves both copies in place. A fresh click can still move. |
| `held` | The original opponent verifies first. The replacement loads turn 20, catches up to turn 23 and releases the held completion once. |
| `1` | The authority restarts after the first pick on turn 10. Replace the surviving archer's owner and its observer. Each must still repair the survivor and reach turn 11. |

### Continue a queued order on Standard

Use the Standard seed at both ends and run `launcher.py @remote --turns 30 --route 0` or `launcher.py @remote --turns 30 --route 1 --blocked`. At turn 26 the owner selects a destination that takes two turns. The other client observes it. On turn 27 the blocked variant moves a second warrior into the selected hex. Both cases require a new player choice before End Turn. Compare the owner's first SDK messages and verify turn 28.

Use `launcher.py @remote --turns 30 --route both` to give each seat an independent route on turn 26. Each journal entry begins with the window midpoint, followed by eleven integers per accepted move. They give owner, unit ID, mission, requested x and y, actual x and y, remaining movement, starting x and y and starting movement. Both warriors have the same ID. One arrives on turn 27, the other on turn 28. Repeat with `--blocked` and check that the blocked unit keeps its 120 movement until the owner chooses Skip. The host waits for busy human units to settle. The first extra update on an otherwise idle client must produce no late unit activity delta.

Add `--replace` to exit one client on turn 26 and the other on turn 28. Each loads turn 20 and catches up to its actual position in the journal. In a 155-turn run the test also replaces a client on turn 145 after comparing the first SDK messages from the interrupted turn. Check the next turn and the last playable turn.

On the same Standard seed, `launcher_building.py @remote` uses two capitals with the same ID. It perturbs a monument on turn 27 and a shrine on turn 38. At first the affected city's SDK message matches even with the fault present. If the last correction is withheld the shrine completes a turn early. Read the city's original message on both other SDKs. After repair the queue must stay open on turn 39 and complete on turn 40.

To interrupt the clear-path order, set `CHM_TEST_OUTAGE=resume` on the worker and the Windows driver. This stops the coordinator after logging the auto-move. Both clients must replay one decision. Check the owner's message at the server and the server's message at both local units before requesting status. A status request can itself advance a frame and conceal a busy unit. Clear the variable after this test.

For a longer trial, set `CHM_TEST_OUTAGE=turn144` on both ends and run `launcher.py @remote --turns 155 --route both`. The first End Turn on turn 144 is committed before the restart. Both launchers must replay one order, suppress a repeat and wait for the second player. On turn 145 and the last playable turn, compare the actual outgoing human city and unit messages. Clear the variable after the test.

### Continue a match after a contested opening

Use the original Quick Duel seed. `launcher_encounter.py` starts fourteen games. Each begins with both human picks, then either a single ruin or two archers on 1 HP. Both ping assignments run without jitter, with jitter, and with both jitter and a dropped receipt. For each encounter one control delays both inputs past the cutoff. The remaining games must have one winner. Check the public outcome, the actual reward or survivor, first outgoing SDK messages and the next two manual turns. The driver records admission misses even if the games finish.

`launcher_opening.py` starts without a reservation. The second seat must be able to play with the other seat offline. Check the loss of the only input, the loss of one input with the other in flight, and a second shot submitted after the ruling but before its display. A lost lone click must be released without a reward. A fresh winning click earns 13 culture once. All three games must reach turn 1.

`launcher_exchange.py` starts with two healthy archers. Both shots can be legal. Check both priority orders, moving out of the targeted tile, moving after injury and two four-turn exchanges ending with a lethal shot. The last duel puts the 150 ms player in the earlier window. Compare each owner's first SDK message on the authority and both clients. Set `CHM_TEST_OUTAGE=exchange` on both ends to add a restart after committing both shots, before either launcher has the receipt.

`launcher_prior.py` perturbs a warrior on the mover's or observer's client between selection and dispatch. Both clients must use the correct starting movement to plan the route. The local `step_rules.py --stage $stage` test sends an invalid two-order reply and checks that neither unit moves and neither emits an SDK message. A valid reply must still work. A confirmed multi-turn move carries 15 integers on the game socket, including the original nine input fields and the ending and starting positions and movement.

`launcher_stagger.py` keeps an independent move from each player in separate windows. The second input arrives before the first ruling, after the ruling but before presentation, or first on the wire despite a later click. The reversed case models the two uplinks only. Verify both original SDK archives and the next turn. Set `CHM_TEST_OUTAGE=between` at both ends for a restart between the two decisions. The committed move must replay once, the uncommitted selection must close without executing, and a new click must succeed.

The same script holds back one client's incoming messages while the other player moves out and back. The second player selects during the return window or after both moves. Check the original local selection number, both SDK messages, and recovery when the second player's submission never reached the server.

To hold the first handshake open after a restart, set `CHM_TEST_STALL=1` alongside `CHM_TEST_OUTAGE=between` on both ends. Seat 0 must replace that connection after 12 seconds, receive both records once, keep its game and finish turn 1. The limit covers the opening clock samples only. Unset both variables afterward.

`launcher_draft_move.py` exercises a turn-zero move while the other player picks or rerolls. Check both arrival orders, a lost draft reply and an unread draft ahead of a movement receipt. The reroll must change only the chosen slot and its hand revision. The common random seed, mover's hand and eventual picks must agree.

Read `decisions[i].native.dispatch` for game-thread timings. Each sample ends with milliseconds from the winning midpoint, following turn, player, unit, mission and target coordinates. `applied_ms` includes the time for the game to return its response. Exclude intentionally dropped receipts and expired controls when estimating normal response time.

For a restart, set `CHM_TEST_OUTAGE` to the same value in the isolated worker and in the Windows test environment. Start a fresh worker for each interruption. The first encounter triggers it once. Unset the variable after the test.

| Value | Point of interruption | Expected outcome |
| --- | --- | --- |
| `arm` | Before the server replies with the reserved sequence | Both idle launchers consume a cancellation. |
| `uncommitted` | After one selection, before the decision reaches SQLite | The held client releases the order. Both can select again. |
| `race` | After the decision reaches SQLite, before either client receives it | Both apply the same winner once. |

Use `launcher_archer.py` without an outage. The script gives the surviving archer 2 HP instead of 1 on its owner's client. It sends the original SDK check through the private test channel to Aliyun and copies it into the observer's isolated game folder. The live SDK compares it with each recipient's own unit. The two early controls must each report one mismatch, and both first sends after repair must report zero. The separate unmodified contest cases still compare bytes exactly.

In the same four games, the losing player also tests a one-point error on the visible enemy. The fixture checks whether the losing team still has line of sight. Only a visible archer can be reported and corrected. The observer's own unit archive must stay empty. The private harness sends raw archive samples to verify the recipient, separately from the player's comparison request.

Use `launcher_observer.py` on the Quick Duel seed to test a player who enters no order. The observer must apply the published decision without registering a local selection. Its movement trials inject one wrong movement point on seat 0 as actor or observer. Check the correction within the same update, first SDK bytes, two further turns and the cases that disconnect the actor or observer before the receipt.

### Assigned game tests

Use the same isolated two-seat service as for `launcher_live_bound.py`. The dedicated service must start before either seat connects. Use a fresh service for each test and the same private DLL and seed on Windows and Linux. The [local scenarios](README.md#assigned-game-scenarios) give the stage preparation and per-test environment.

| Client driver | Server seed | Interruption |
| --- | --- | --- |
| `launcher_live_turns.py` | Quick Duel | `1` after the second draft opens |
| `launcher_live_replace.py` | Quick Duel | None. Six game processes join in succession |
| `launcher_live_menu.py` | Output of `use_live.py --prepare` | `use` on acceptance of S04 |
| `launcher_live_race.py` | Corresponding `contest_stage.py` output | None. Run each profile with its own fresh match |

Set the same outage value on both the isolated unit and the client driver. For simultaneous orders, check that the service journal contains a shared window, the two arrival offsets, a single priority draw and the number of accepted actions. The client-side JSON records measured RTT, local click times, fault injection and the final comparison. No SSH or service-management access should be distributed to players.

## Finish

Stop the specific temporary unit with `systemctl stop "$unit"`. Confirm the sockets, private prefix and unit processes are gone. Remove only the test staging directory you created, after verifying its full path and contents. Recheck the original services and both launcher update channels. No merge, publication or launcher update is involved.
