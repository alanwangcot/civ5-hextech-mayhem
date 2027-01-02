# Continuing a server match in Civ V

Sign in as a participant and open a completed game in Match history. Administrators can use the same controls in the scores panel. Live games, remakes and voided results have no download. An imported result without a recording has no save.

| Position | Contents |
| --- | --- |
| Opening | The original map at its first playable turn |
| Checkpoint | The most recent stored turn opening, if available |
| Start of a specific turn | The game before orders on that turn |
| Last playable position | Every recorded order up to a concession or stop. For a victory in the game, the position immediately before the winning order |

1. Check **Required build**. Use **Get matching build in launcher** to obtain that exact version on every PC. Close the game before changing versions. For older versions, start Civ V fresh after leaving a server room.
2. Choose the position. Stored saves are available immediately. For another position, choose **Prepare save**. The match server processes one reconstruction at a time while idle. A live game interrupts the work and the request stays queued. Return to the match page to check it.
3. Choose **Download .Civ5Save**. A generated file is available for one hour from completion or until you request a different reconstruction. The host places the file in `Documents\My Games\Sid Meier's Civilization 5\Saves\multi`.
4. The host loads the game through Multiplayer. Join the host and choose the original civilizations. The local game runs independently of the room, server clock and standings. It contains the full game state, so share it only with the intended players.

## Retaining the required game

The [web service](../server/web/match_exports.py) checks access on every request. It reads the native opening and checkpoint from the match's `duel.sqlite`. The [replay worker](../server/multiplayer/save_replay.py) copies the journal, removes later orders from the copy, then uses the original release's recovery code to play through the selected position. It checks the build, turn, sequence and multiplayer save header before returning the file. No launcher invitation or room credentials are needed for the export.

The [release retention list](../server/web/hold.py) includes original packages referenced by eligible completed matches. Check disk usage as more builds accumulate. An older match whose package was already removed can still supply stored saves. Playing those files requires a copy of the matching mod. Reconstructing other positions requires restoring the original server release as well.

## Single-player compatibility

Beta 1.0.25 loads existing single-player CHM saves through the regular Civ V load menu. Offline play keeps the earlier AI save format. Network games and the match server keep their additional AI state. The shared DLL reads both formats. An exported server game still needs the multiplayer lobby and its matching build.

Use the [SDK host](../tests/mp_probe/README.md) with a previous Beta archive to exercise an interrupted opening draft, a settled city and a second save after upgrading. The test generates its own saves. It also checks that Beta 1.0.24 can reopen an offline save written by the unified game.

```powershell
py -3.12 -B tests/mp_probe/single_player_saves.py --work build/peer-test --previous dist/HextechMayhem-1.0.24.zip --unified build/mp-probe
```

## Verification

Run `python tests/test_match_exports.py` for participant and admin downloads, retention, turn bounds, queue interruption and expiry. Run `python tests/mp_probe/export_roundtrip.py --stage PATH` with a fresh SDK host, the matching DLL and a tournament map covering at least 16 turns. The test checks the saved network type, human slots, recorded state, continued play in two SDK copies and another save and reload.

A retail check needs two Civ V clients. Load a reconstructed turn in a multiplayer lobby on the host, join from the second PC with the matching build, verify the two civilizations and augment picks, advance several turns and reload a fresh local save. Check that commands work without a server connection and that the old room has no influence on the local game.
