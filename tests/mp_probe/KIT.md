# CHM private server duel

Use this kit on a 64-bit Windows PC with your own Steam copy of Civilization V and Brave New World. Each player needs the same kit version and a separate `.chmjoin` invitation from the match operator. Only the operator starts the match. The operator sends your invitation separately.

## Set up once

1. Start your ordinary Civ V DX11 game once so it creates its settings, then close Civ V. Leave Steam running.
2. Setup includes its own offline runtime. Review the bundled terms below before using it. You do not need to install Python or NumPy.
3. Extract the **entire ZIP** to a new folder, then double-click **CHM-Setup.exe**. If the Civ V path is empty or incorrect, use **Browse**. Steam’s **Manage → Browse local files** opens the folder containing `CivilizationV_DX11.exe`.
4. Keep the suggested private player folder or choose a new, empty folder outside Steam and the extracted kit with about 9 GiB free. Select **Install player**. After setup finishes, choose **Open player folder**.

Setup copies DX11 and the required game files into your player folder. A separate profile keeps your DX11 resolution and display mode, enables quick movement and disables advisor interruptions. Your regular game settings and saves stay untouched. It reads your own BNW files and audio to assemble the mod. It also detects an existing `Assets\DLC\UI_bc1` installation and adapts the EUI menus locally. Leave the finished player folder on this PC. It contains licensed game data.

## Play and reconnect

1. With Civ V closed and Steam running, open `CHM-Play.exe` in the new player folder.
2. Choose **Open invitation**, then select your private `.chmjoin` file. Anyone with the file can use your seat, so keep it outside the kit and do not share it.
3. In Civ V, select **Multiplayer → Join CHM Server** or **多人模式 → 加入文明海斗伺服器**. Play from the map, drafts, city screens and turn controls in Civ V.

The launcher starts the network helper. Leave it running during the match. For a brief disconnect, keep Civ V open while the helper reconnects. If you exited, open the same invitation again. A seat already in use cannot connect a second time. After a PC crash or lost connection, the server can take up to three minutes to release your seat.

## Update this player

Close the private game and launcher, then extract the matching new ZIP into a new folder. Open **CHM-Setup.exe**, choose the existing player folder containing `CHM-Play.exe`, and select **Refresh player**. Refresh keeps the private game copy and profile. To switch between standard menus and EUI, prepare a new player folder from the desired local installation.

## Optional PowerShell setup

From the extracted folder, substitute your own paths. Add `--refresh` to update an existing player.

```powershell
$game = "D:\SteamLibrary\steamapps\common\Sid Meier's Civilization V"
$playerRoot = "D:\CHM-Private-Player"
& .\Runtime\python.exe -I -B -X utf8 .\setup.py --game $game --home $playerRoot
```

## Compare a private playtest

Each launch writes a small local file in `profile\MatchReports` inside the private player folder. To report a problem, note the turn and what you clicked, then compare the two players' files for that game. The same turn and decision number should appear on both closing checks. A second join in one file means the helper reconnected. A new file means the game started again. A correction records the affected fields after the server accepted the updated state. A `rechecking` entry means the server is still waiting for matching state. Look for the next `verified` entry to see when it cleared.

If Civ V eliminates you before selecting a winner, your last decision is marked `eliminated`. You can leave the game. The surviving player can continue without your End Turn. Your invitation cannot reclaim a defeated seat.

The files contain UTC times, a random match ID, build, seat, turn and decision numbers, check results and the helper exit code. The match ID shows that both players' files belong to the same game. It cannot be used to join. They omit invitation details, network addresses, chat, unit positions and card choices. Nothing uploads them. You can delete them after the test.

## Credits and terms

Copyright (c) 2026 Alan Wang ([Hextech Mayhem](https://github.com/alanwangcot/civ5-hextech-mayhem)). See [LICENSE](LICENSE) for the project terms. The launcher includes OpenCC dictionaries with [attribution](OpenCC/README.md) and the [Apache 2.0 license](OpenCC/LICENSE). Civilization V, the Firaxis SDK and EUI retain their respective terms.

Setup uses the unmodified files from the [CPython 3.12.10 Windows embeddable package](Runtime/LICENSE.txt) and the [NumPy 2.3.2 wheel](Runtime/numpy-2.3.2.dist-info/LICENSE.txt). Both include third-party code. Review the additional conditions for the Windows binary build in the CPython license, including the terms for Microsoft Distributable Code. The runtime stays in the extracted kit.
