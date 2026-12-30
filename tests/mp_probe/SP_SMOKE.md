# Optional single-player movement test

Use a private Windows SDK build and the local headless host from [the probe setup](README.md). This variant is confined to `build/sp-smoke`. The Firaxis SDK must include ModBuddy and its metadata task. From the repo root run

```powershell
py -3.12 -B tools/build.py --sp-smoke --build-id 0.1.0-phase0 --vc $vc --windows-sdk $win
py -3.12 -B tests/mp_probe/sp_smoke.py --work $work --game $game
```

The second command makes the matching SQL beside the DLL, creates a local test package under `build/sp-smoke/local` and writes a fresh `run-*/results.json`. The isolated MSBuild project calls only ModBuddy's metadata generator. It never installs a mod or launches the retail client. Use a new world or this build's own saves. Its DLL identity differs from the ordinary probe.

The test exercises the compiled SDK game loop. A private UI callback can explicitly pick draft slot 2 and arm a selected seat 0 warrior. An ordinary adjacent step to empty visible land is held. A matching denial or a lost reply leaves the unit in place. Approval enters the game through `ResponsePushMission` exactly once. The test also checks normal unarmed movement, the next turn, save and reload, hidden controls in network mode, and the ordinary 12-integer multiplayer reply.

`py -3.12 -B tests/mp_probe/sp_controller.py` prints an ephemeral loopback port for one test. The Arm button accepts that port and can cancel the hold. The controller waits 200 ms then echoes the nine original little-endian signed integers. `--deny` returns owner -1. In Arm mode the game disarms after 15 seconds without a click or 2 seconds without an approval. The controller has no server connection and no durable recovery.

The host loads the private DLL by path. It uses stand-ins for the panel widgets and executes the packaged Lua callbacks. A generated manifest and a successful SDK test leave retail DLL discovery, UI rendering and physical mouse input unverified. The XML and Lua use the stock add-in format with both import flags off.

The separate Receipt button requires a controller that retains the last decision. Once a move is pending the SDK waits for its original order and approved endpoint, encoded as twelve 32-bit integers, or an explicit denial. After 2 seconds it displays an unknown outcome and requests that same receipt once more. Stop test ends the local wait only. It cannot revoke an accepted decision. The simple echo controller is for Arm only.

Run `py -3.12 -B tests/mp_probe/sp_roundtrip.py --work $work` to test two warm SDK cores. The receipt case drops the first approval and corrects one movement point through the SDK update loop. The authority caches only the last decision in memory. The test requires the same session to remain alive.

## Use a private Linux referee

Use the [isolated worker setup](REMOTE.md#stage-one-match) with the same host and private game databases. Stop the test unit before replacing any files. Set `$stage` to the directory printed by `sp_roundtrip.py`. Replace the worker's DLL and SQL with the pair in `build/sp-smoke` and its `Probe.Civ5Save` with `$stage/seed/saves/Probe.Civ5Save`. Add `sp_controller.py`, `sp_roundtrip.py` and `sp_roundtrip.lua` alongside the other worker scripts. Start the unit and use its existing SSH alias.

```powershell
py -3.12 -B tests/mp_probe/sp_remote.py --stage $stage --host $hostAlias --unit $unit
```

Each run uses a new local game and an independent remote copy of the same single-player world. The normal approval must execute once. The deliberately lost approval followed by a fresh click must leave the two games apart. The scripted replay and SDK receipt recovery must each restore the original decision and agree through turn 1. Only the last test asks the gameplay DLL to request the decision again on its own. Its first local movement value must be 59, its approved and final values 60. Stop the worker before switching back to multiplayer fixtures.

## Private launcher controller

Use only a disposable single-player authority stage. Starting this controller resets the selected test match. The stage must have the same single-player DLL and the same turn-zero save as the player. Build the private console executable and run both local cases from the repository root.

```powershell
& tests/mp_probe/build_launcher.ps1
py -3.12 -B tests/mp_probe/launcher_receipt.py --stage $stage
```

Add `--host $hostAlias --unit $unit` to the test script to use a prepared private worker. Without both options the entire experiment stays on Windows loopback. The script drives the SDK gesture and checks the resulting position, random seed and remaining movement. The compiled launcher receives the original datagram, requests the seat-zero decision and sends the reply.

For a manual controller session, `build/mp-session/CHM-Match-Test.exe --sp-controller HOST UNIT` opens only the private test channel. It prints a local port when the worker is ready. In a fresh copy of the prepared world, select the starting warrior at (7,7), enter the port, choose Receipt and move to (7,6). The port waits 60 seconds for the first selection. `--drop-first` tests a lost approval. The controller accepts only the first sequence and an identical retry from the same endpoint. The nine-word input cannot identify a different save. The command neither starts nor installs the retail game.
