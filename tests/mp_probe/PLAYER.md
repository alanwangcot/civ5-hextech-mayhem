# Playing a private CHM server duel

The private launcher starts a network helper and Civ V. Both players use the map, drafts, city screens and turn controls in Civ V. An operator starts the game before either seat connects. Each player needs their own licensed BNW installation and their own invitation. This build supports two human seats. The public launcher and update channels remain separate.

## Join or return

1. Start Steam and close Civ V. Run `CHM-Play.exe` from the prepared player folder.
2. Choose **Open invitation** and select the `.chmjoin` file issued to you by the operator. Keep it private. The same file lets you reclaim that seat while this match is running.
3. In Civ V, choose **Multiplayer → Join CHM Server**. In Traditional Chinese, choose **多人模式 → 加入文明海斗伺服器**. Wait for the two players to enter the match.

The launcher can stay minimized. When the connection drops briefly, keep the game open while the helper reconnects. If you have exited the game, reopen your invitation to load the server’s current position. The other player can stay in the game. A ticket already in use cannot start another session.

## Compare both players’ reports offline

Collect only the `.jsonl` files for this game from each player’s `profile\MatchReports` folder. Include every relaunch. Each report starts with the server's match ID, which survives a return or a restart of the saved match. The tool refuses reports from different matches and older reports without an ID.

```powershell
py -3.12 -B tests/mp_probe/compare_reports.py .\seat0.jsonl .\seat1-start.jsonl .\seat1-return.jsonl
```

The tool orders launches by each seat’s UTC timestamps and compares closing checks by turn. Extra joins within a launch count as reconnects. Corrections appear after verification. An outstanding recheck has no later confirmation in the supplied files. A `finished` entry records the decision, team and victory code. Use the closing checks for turns. Exit code 0 means the supplied closing checks and both results match, 1 indicates disagreement and 2 means incomplete or invalid evidence. An eliminated player can leave before a shared result.

## Prepare a Windows player

Use the [private Windows build prerequisites](README.md#reproduce-on-windows). Start Civ V DX11 once to create the normal configuration files. Use the same mod revision and Build ID on both players and the server. Choose a new folder outside Steam with space for a private copy of the game. The tested installation required about 8 GiB. The commands below assume that `$game` points to the licensed Civ V directory and `$tools` points to the local toolchain.

```powershell
$vc = Join-Path $tools "Microsoft Visual Studio 9.0/VC"
$win = Join-Path $tools "Microsoft SDKs/Windows/v6.0A"
$version = "0.1.0-" + (git rev-parse --short=12 HEAD)
py -3.12 -B tools/build.py --mp-probe --build-id $version --vc $vc --windows-sdk $win
$player = "D:\CHM-Private-Player"
py -3.12 -B tests/mp_probe/prepare_player.py --game $game --home $player
```

The preparation step builds the invitation-only player, copies DX11 and local game data, copies the owner’s DX11 display settings into a separate profile and generates the server menu for stock BNW or the installed EUI. The player folder includes licensed game data and must remain on the owner’s machine. Close the private game and launcher before using `--refresh` to update the mod and launcher in a prepared folder. Rebuild the DLL first if the code changed.

## Prepare a second player's kit

The operator builds the private DLL once as above, then builds the setup window, player and network helper and packs them with the matching CHM files. The build reads the BNW promotion schema. The ZIP excludes game data, EUI, recorded audio, invites, credentials and the SDK test programs.

Supply two original files from the official releases. The builder verifies both SHA-256 checksums before unpacking them. It never downloads software.

* [CPython 3.12.10 Windows embeddable ZIP, x64](https://www.python.org/downloads/release/python-31210/) and its [published checksum](https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip.spdx.json)
* [NumPy 2.3.2 cp312 Windows x64 wheel and checksum](https://pypi.org/project/numpy/2.3.2/#files)

Before sharing, confirm the [Microsoft runtime redistribution requirements](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files?view=msvc-170) and recipient terms for the bundled DLLs. The kit keeps each upstream package’s notices, including the Windows conditions in `Runtime/LICENSE.txt` and the NumPy dependencies in `Runtime/numpy-2.3.2.dist-info/LICENSE.txt`.

```powershell
& .\tests\mp_probe\build_launcher.ps1 -Player
$pythonZip = "D:\Inputs\python-3.12.10-embed-amd64.zip"
$numpyWheel = "D:\Inputs\numpy-2.3.2-cp312-cp312-win_amd64.whl"
$kit = py -3.12 -B tests/mp_probe/player_kit.py --game $game --runtime $pythonZip $numpyWheel
Write-Output $kit
```

Keep the ZIP separate from the invitation. The recipient follows [the included setup guide](KIT.md) on 64-bit Windows using their licensed game. The extracted ZIP includes the setup runtime and needs no Python installation. Setup regenerates the five draft sounds and assembles stock or EUI menus on their PC. The extracted kit stays reusable. The finished player folder contains game assets and must stay on that PC.

To verify a locally built ZIP against ordinary staging, run the following with the same inputs and binaries. The check uses temporary mod folders, leaves the game closed and checks EUI too when installed. Ordinary staging needs the three locally generated reveal WAVs in `sounds/Interface`. If missing, run `py -3.12 -B tools/make_chm_sounds.py --game $game` first.

```powershell
py -3.12 -B tests/mp_probe/check_player_kit.py --game $game --runtime $pythonZip $numpyWheel $kit
```

## Start a match

Use the [headless host build](README.md#reproduce-on-windows) for `$work`. The following creates a private Quick Duel with Carthage and Rome, two equal human slots on Prince and three fresh card choices for each player.

```powershell
py -3.12 -B tests/mp_probe/fresh_stage.py --work $work --game $game
```

For a different opening, choose two BNW civilization types in invitation order. Use `random` in either slot for the game's own selection. The examples below use fresh map and game seeds. Omitting `--new-map` keeps the repeatable test seeds. The operator's `seed/spec.json` records both values.

```powershell
py -3.12 -B tests/mp_probe/fresh_stage.py --work $work --game $game --map Pangaea --new-map --civs CIVILIZATION_EGYPT CIVILIZATION_CHINA
py -3.12 -B tests/mp_probe/fresh_stage.py --work $work --game $game --map Archipelago --new-map --civs random random
```

The available maps are Continents, Pangaea and Archipelago. Each command creates a separate game. Use a new match name on the server when switching openings. A saved match always uses its original map and players.

For a short game, add `--turn-limit 12` to the command. The current BNW rules require at least 11 turns for Time victory. Leaving the option out uses the normal limit for Quick speed. Civ V determines the winner from the scores.

Keep the printed directory as `$stage`. Follow [private Linux staging](REMOTE.md#stage-one-match) using this fresh archive, then [start or resume the saved match](REMOTE.md#keep-a-match-between-sessions). The operator supplies a private address reachable by both PCs and gives each player their own invitation. Players never need the server key, SSH access or a player acting as host.

## Play against a scripted partner on one PC

Use the private player built above, Steam and a fresh default Carthage–Rome stage created with `--turn-limit 12`. This test starts a server on this PC and plays Carthage through a separate SDK process. The script builds one city and waits for each decision to come back. It is intended for a short test of normal controls.

```powershell
& .\tests\mp_probe\build_launcher.ps1
$env:CHM_INVITE_PORT = "45321"
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_partner
```

Leave PowerShell open. Open the printed `seat1.chmjoin` file in the private launcher. Choose **Multiplayer → Join CHM Server** in Civ V and play Rome normally. You can quit and reopen your invitation while the partner waits. When the game ends, the local server stops and the temporary invitations expire.

The same partner can connect to an isolated server. Set `RUNTIME_DIRECTORY` to the operator folder containing the matching seat invitations and `CHM_INVITE_PORT` to the forwarded port. Start `launcher_partner.py` directly with the same `--stage`, `--host` and `--unit` as the other [remote tests](REMOTE.md#run-the-windows-clients). With invitations, the helper connects to the address in its seat file. To introduce a controlled movement error on Carthage, set `CHM_TEST_PICK_DRIFT` to `0` in the partner's test shell only. The distributed private player has no fault injection code.

## Reproduce silent correction on a single PC

Two independent SDK games can exercise the same decisions without opening a second Steam session. Build the console harness in addition to the player. Set `CHM_INVITE_PORT` to a free loopback port in this PowerShell session.

```powershell
& .\tests\mp_probe\build_launcher.ps1
$env:CHM_INVITE_PORT = "45321"
$env:CHM_TEST_OUTAGE = "barrier"
py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_live_idle
```

The test introduces movement, treasury, unit health, food, production and research errors in the game cores. It waits for each correction without asking the helpers for a check. One seat receives five corrections for a single inconsistent report. Each client verifies the next turn after the coordinator restarts. The [release checklist](../../design/multiplayer.md#two-player-release-checklist) distinguishes this SDK exercise from a full game with two rendered clients.

## Play a full local test game

Use a fresh Quick Duel from the default `fresh_stage.py` command above. Start the two SDK games and the server in one PowerShell session. A new match folder keeps the journal and checkpoints separate from other runs.

```powershell
Remove-Item Env:CHM_TEST_OUTAGE -ErrorAction SilentlyContinue
$match = New-Item -ItemType Directory -Path (Join-Path $stage ([guid]::NewGuid().ToString("N")))
$env:CHM_MATCH_DATA = $match.FullName
try {
    py -3.12 -B tests/mp_probe/local_launcher.py --dedicated --stage $stage launcher_live_limit
} finally {
    Remove-Item Env:CHM_MATCH_DATA
}
```

The script chooses cards, founds cities, orders construction, moves units, selects research and policies, and plays to the normal 330-turn limit. Each client compares the final decision list and game state with the authority. The second printed path contains `results.json`. To continue an interrupted run before either player has ended the current turn, reuse the same build, stage and `$match` directory. A completed match stays finished.
