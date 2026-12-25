# CHM Observer

外部面板默认使用简体中文。点击右上角的 **English** 或 **简体中文** 即可切换语言，已打开的日志和所选回合会保留。点击 **打开日志**，选择开发版生成的 `CHMSpectator.jsonl`。使用 Chrome 或 Edge 时，看到 **实时跟踪** 即表示会自动更新。游戏内的 **觀戰面板** 只对观战席开放，游戏设为繁体中文时会自动显示繁体中文。

在 **战斗** 页按本回合、近 10 回合或全部记录比较各文明的战损。点击文明可查看每个对手的战绩，点击 **升级花费** 一栏的金额可查看升级回合、目标兵种和实际扣款。战损比按摧毁敌方产能除以己方损失产能计算。摧毁产能只计算实际消灭的单位。因国库亏损被强制解散的单位按完整生产成本计入己方总损失，不归入任何对手的战果。点击 **亏损解散** 可查看单位和回合。双方都没有产能损失时显示「—」，仅敌方损失时显示「∞」。游戏内从 **觀戰面板** 进入 **戰鬥**。

The dashboard starts in Simplified Chinese. Select **English** at the top right to switch languages while following the same log and turn. The in-game panel automatically uses Traditional Chinese when Civ V is set to Traditional Chinese.

The development DLL records **all major civilizations** on this PC, including when the local seat is a player. This includes information normally hidden by fog or diplomacy. Agree on its use with the group before play. Keep the log private. Nothing is sent to a remote service.

Only the recording machine needs the developer build. Use the same CHM gameplay revision and DLC across seats. The observer tools add no network messages, simulation commands or saved fields. Keep EUI in its own DLC folder.

## Open the external dashboard

Start or load a match using the developer build. It writes UTF-8 JSON lines to `Documents\My Games\Sid Meier's Civilization 5\Logs\CHMSpectator.jsonl` without requiring Civ V's optional logging switch.

- **Standalone HTML** — Open a locally exported CHM Observer HTML in Chrome or Edge. Choose **Open log** and select the file above. **Watching** means the browser follows the file every 1.5 seconds. A plain file upload gives a single snapshot. Reopen the log if you replace or move it.
- **Automatic local viewer** — With Python 3.10+ and Pillow installed, double-click **Open Observer.cmd**. It opens a loopback-only page in your browser, follows the log automatically and reads icons from your own installation. Leave the console running while you watch. Close it to stop.
- **Demo** always uses a fictional eight-player match. It is available from the data menu. The standalone export embeds game art and a demo, with no actual match data. Keep that HTML on your PC.

To specify a custom location or make your own HTML, run these commands from this folder.

```powershell
python -m pip install Pillow
python spectator.py --help
python spectator.py --export "$HOME\Desktop\CHM Observer.html"
```

If needed, supply `--game` with the game directory, `--db` with the path to the cached Civ5DebugDatabase.db, and `--log` with a custom log path. Run the game with the same DLC and mod once to populate the cache.

## Follow a game

Select a column to sort, a civilization for its cities and empire, or a number to jump to the relevant category. Expand technologies, combat history or a unit type for details. **Trends** compares players over time. Toggle lines in the legend. Use the slider or arrow keys to review an earlier turn. **Latest** resumes following the game.

Open **Combat** to compare production destroyed and lost for one turn, the last ten turns, or all recorded turns. Select a civilization to break down its losses by opponent. Select its upgrade cost to review each payment, turn and destination unit.

**In game**, join a real Observer slot in the multiplayer lobby. Select **Spectator** near the CHM button. Choose a civilization and a category or open **Graphs** for Civ V replay history. Select a city or unit to center the camera. **Minimize** returns to the map. The panel checks the active seat in both Lua and the DLL. It uses the game's existing observer vision. Playing seats retain normal map visibility.

## What the numbers mean

- The external viewer takes the state at game start or load and at the end of each turn. Purchases and combat events appear between those snapshots. The latest treasury, HP and other snapshot values catch up when the turn closes. Timers assume current rates. Great Person forecasts use city specialist progress. Prophets use the game's spawned count.
- Production split uses production actually applied to military units versus other orders, including processes. Overflow counts when applied. Purchased and free units contribute no production. Army value uses the current production cost of each combat unit. Strength reflects wounds and general combat modifiers before a specific target is chosen.
- Damage is recorded in HP only. A confirmed kill adds the unit's full production cost to **Destroyed**. Direct losses such as a garrison removed during capture can count even without a final HP change. Captures, damage to cities and kills without an identified opposing major civilization are excluded.
- The combat ratio divides enemy production destroyed by own production lost. Forced unit disbands due to a treasury deficit increase total losses at full cost, without crediting an opponent. Click the deficit subtotal to review the disbanded units. Voluntary disbands are excluded.
- Upgrade spending counts actual gold debits once within total spending. Free upgrades do not increase the paid upgrade count.
- Spending lists instrumented transactions including purchases, upgrades, tiles, several diplomacy payments, CHM payments and faith charges. Recurring maintenance appears in net income. The transaction list does not reconstruct every treasury change.
- The external log appends across reloads. It discards abandoned turns after a rewind, resets on turn zero or a new civilization roster and cannot reconstruct unrecorded turns. For an unrelated midgame save with an identical roster, archive the old log before loading it. In-game spending, damage and production totals start again on load. Graphs there use the game's own historical datasets.
