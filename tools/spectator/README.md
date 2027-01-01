# CHM Observer

## 独立安装

使用开发版启动器 0.4.23 或更新版本时，先退出游戏，在「管理与支持」中打开「观战 DLC」，可以单独安装、更新或移除观战。更新海克斯不会自动更新观战。旧的观战目录会备份到游戏目录下的 `.chm-launcher`。

手动安装时，关闭游戏，选择一个版本，解压到文明 V 的 `Assets\DLC`。两个版本使用同一套界面，升级时请把旧版目录整个移出 DLC，保留压缩包里的目录名。

- `CHMObserver-BNW-Core.zip` 解压为 `GameObserver`。原版 BNW 对局只在观战电脑上安装。观战席从进入地图或读档起，累计主要文明之间的单位伤害、消灭和损失产能、赤字解散、单位升级、购买支出和实际生产投入。受伤不折算产能。因赤字解散的单位只记己方损失。中途进场或重载后不补算此前记录。
- `CHMObserver-BNW.zip` 解压为 `CHMObserver`，只含界面，沿用当前游戏核心。可用来回退或排查多人兼容性问题。

原版房主和玩家可保留原版安装。混合联机仍需用不同电脑实测进房、连续回合及读档重连。若出现版本不符或重复重同步，先退出游戏，把 `GameObserver` 移出 DLC，换用纯界面包。

海克斯对局让 `HextechMayhem` 和观战目录并列。保留原目录名，游戏会优先加载海克斯核心。海克斯开发版提供完整记录，普通版使用其已有接口。要观战原版，请把海克斯整个移出 DLC，单独改名仍会加载。EUI 的 `UI_bc1` 可独立保留。

- 在多人大厅进入观察者席位。进入地图后，点击「觀戰面板」。右下角的小地图以金色标出首都、浅色标出城市，灰色表示城邦。点地图可切换到手动镜头，视野框随平移和缩放更新。
- 普通地图从第 0 回合就显示全部战略资源。进入转播会自动打开资源图标，悬停可查看数量。退出时恢复原来的开关状态，转播中手动切换过则保留手动选择。此功能只对观战席生效，F10 战略视图仍由游戏绘制。
- 转播玩家卡、各国概况和文明详情都会显示遗迹拾取数、已开启的黄金时代次数、同盟城邦数量和名称。黄金时代期间显示剩余回合，平时显示进度和所需点数。悬停可查看完整的城邦名单。遗迹数保存在观战机本地，收起面板也会记录。读档时按玩家文明和起始位置匹配，保留读档回合之前的拾取记录。中途开始统计时会标出起始回合。缺少计数接口时显示「—」。
- 清屏后，把鼠标移到屏幕顶部正中，点击悬停时显示的「還原轉播」。也可以按退格键或 Esc 恢复。
- 原版有七个轮播主题。海克斯对局额外显示「符文」，列出各选手已选的符文、轮次和品级。悬停查看效果。未完成的选择不公开。
- 纯界面版和缺少完整记录接口的海克斯版本可直接读取当前状态，包括科技、城市、人口、产出、军力、信仰和伟人进度。军备占比显示当前生产项目的每回合产能分配。大预言家数量仅在信仰门槛与原版公式吻合时显示。国库只能读到整数，赤字时科技值可能有小数误差。
- 使用纯界面统计时，观战席从本次进入或读档开始记录主要文明之间的军事单位击杀、对应产能、付费升级与城市购买。费用按事件当时的游戏价格统计，不含购地、外交等支出。原版 Lua 不提供完整的伤害、解散原因和累计生产账本，未能确认的数值用横线表示。纯界面版的战损只统计已归因且生命值耗尽的军事单位，直接移除可能漏计，战后俘获可能计为击杀。
- 外部网页的实时日志仍由海克斯开发版生成。独立观战核心只向本机的游戏内观战席提供数据。

## 转播快捷键

进入「觀戰面板」后可用。输入聊天文字、查看游戏弹窗或使用海克斯面板时，快捷键让给相应界面。使用主键盘数字行。鼠标悬停在按钮或选手信息上可查看快捷键。

| 按键 | 操作 |
| --- | --- |
| A / 方向键 | 开关自动导播 / 手动移动镜头 |
| C | 开关城市定位列表 |
| D | 查看城邦交战对象、公共任务、专属任务和事件，按玩家筛选 |
| 空格 / Shift + 空格 | 定位主要战场 / 循环到下一处交战热点 |
| Shift + 1–8 | 按西队从上到下、再东队从上到下的顺序定位当前首都。手动换边后编号随之改变 |
| 1–7 / 8 | 科技、城市、经济、信仰、军力、战损、伟人 / 海克斯清单（仅海克斯对局） |
| Q / E / R | 上一项 / 下一项 / 开关 10 秒轮播。手动选项会暂停轮播 |
| Tab / B / T | 开关总览 / 战斗统计 / 历史图表 |
| 退格 / Esc | 清屏或恢复 / 恢复清屏、关闭当前页面或退出转播 |

清屏状态下仍然可以操控镜头。手动按空格或 Shift + 空格仍可查看小规模对峙。没有可见的敌对接触时，这两个键会依次定位移民、斥候和城市。手动定位成功后会关闭自动导播，按 A 可重新开启。

每回合开头的 15 秒内，自动导播一旦发现主要文明的部队交锋或城市遭到围攻，就只拍前线。短暂失去接触时保留上一个前线镜头。只宣战、没有接触时照常轮播。首次发现对手领土、发现自然奇观和建成世界奇观会按检测顺序排队。满 15 秒后，在没有城市刚受击或易主时，每个事件展示约 3 秒。播放期间城市掉血或易主会立刻打断短镜头，下一次从队列里的下一条继续。仍有交战时，两个事件之间至少回到前线 6 秒。没有交战时可连续播放。新回合有交战时优先回到前线。手动接管随时生效。

野战按 4 格范围内交战双方互相可见的作战单位计数。合计不超过 4 个时，驻扎、移动、旧伤和回血都不会触发战场镜头。导播照常展示后方城市、移民和其他事件。当这些部队受到新伤害，或有作战单位被敌对主要文明击杀时，导播才会把该处列为战场。每次受击续时约 6 秒，每回合前 15 秒的前线保护仍有效。上回合的受击记录不会锁住新回合。合计达到 5 个时，双方集结本身就算前线。

围城判断贯穿整回合。交战双方能看见对方的城市和攻城单位时，受损城市周围 4 格内有敌军就算前线。满血空城进入任一方射程也算前线，最多检查 4 格。无需驻军或持续掉血。只要有这样的前线，移民和普通探索就不会抢镜。

有多处交战时，导播优先拍刚易主或刚受击的城市，再看其他受围城市和兵力密集的野战。不同前线通常每处约 6 秒。当前镜头中心 6 格内的野战单位和满血城市共用一个镜头，只有这一处前线时保持画面稳定。受围、刚受击或易主的城市仍分别展示。优先拍本轮还没拍过的前线。新受击或易主可将当前镜头缩短至约 3 秒，已拍过的城市易主后可以再次入镜。前线消失时直接转到仍在交战的地点。空格可随时定位主要战场，Shift + 空格可手动轮换。

两侧文明卡显示净幸福度、城市数、人口、粮食、已知科技、每回合科技、产能和军队产能。金币、信仰和累计文化旁是各自的每回合变化，悬停可看当前可用文化。基础旅游业绩大于零时才显示，未计入对特定文明的修正。每张卡按游戏政策树顺序最多列出六项，未开启的分支隐藏。数字只计分支内已选政策，开门为 0，点满为 5。意识形态按已选信条计数。政策下方列出该文明建成的世界奇观，最多三行。超过三行会标出剩余数量，悬停可查看完整名单。

轮播按钮显示离下次切换还剩几秒。比较页列出双方数值与差额。信仰页按文明列出万神殿和宗教信条。伟人页每格显示累计获得数和现有数，包含自然生成、政策、奇观、海克斯等途径。中途加入或重新读档时，以当时持有的伟人为起点，表头注明统计起始回合。

世界奇观通知依次展示，每条 8 秒。建造时间按实际投入产能的回合统计。若加入时已在施工，只标出能确认的最少回合数。海克斯直接赠送或赶工时显示对应名称。主要文明间的宣战、议和、友好宣言、公开谴责、共同防御条约和研究协定，以及海克斯公开发动的消息会另行显示，每条 5 秒，最多同时两条。清屏会清掉通知，恢复时不补播。

观察者地图显示当前产出、改良、道路和遗迹。请更新当前对局使用的核心。原版对局使用独立观战核心，海克斯对局使用海克斯核心。纯界面包无法单独修复核心返回的旧数据。

从第 50 回合起，自动导播优先展示战场、城市和移民。只有没有其他目标时才跟随普通探索单位。手动按空格仍可切到斥候。

首次发现一处自然奇观或一个对手的领土时，自动导播会展示约 3 秒。对手包括观战分组的另一侧以及实际交战的主要文明。未宣战也能发现对面队伍的领土。按游戏内共享视野计算，大堡礁两格合计一次。清屏后仍会切镜，重新开导播时跳过已知地点。

自动导播会在主要文明建成世界奇观时切到建造城市约 3 秒，再根据当前局势选取镜头。多座奇观同时完工时逐个展示。读档、重新开启自动导播和城市易主不会重播已有奇观。

## Standalone installation

With the dev launcher 0.4.23 or later, close Civ V and use the observer DLC control in the management section. Install, update or remove the observer independently of CHM. Previous folders are backed up under `.chm-launcher`.

For a manual install, with Civ V closed, install one folder under `Assets/DLC`. Move the old version outside DLC first. Keep the folder name unchanged. `GameObserver` includes the BNW observer core. `CHMObserver` is the UI-only fallback. Only the observer needs the package. Mixed-client lobby entry, resync and rejoin need separate machines to verify.

After hiding the broadcast, move the pointer to the top center of the map and click **Restore broadcast**. You can also press Backspace or Esc.

While broadcasting, use **A** for auto camera, **C** for cities, **Space** for the main battle and **Shift + Space** for the next front. **Shift + 1–8** selects the current capital by roster order, west then east. Both Space shortcuts can show quiet standoffs. With no visible hostile contact, they cycle through settlers, scouts and cities. Arrow keys and successful jumps return to manual control. Camera shortcuts work with the overlay hidden.

During the first 15 seconds of each turn, the automatic camera stays on active fronts as soon as it detects fighting between major civilizations. It holds through brief breaks in visibility. With no contact the regular rotation continues. Border discoveries, natural wonders and world wonder completions wait in detection order during front coverage. After 15 seconds each highlight gets about three seconds. A city taking damage or changing hands delays the queue and interrupts a running highlight. When combat continues, the director returns to the front for at least six seconds before the next highlight. With no fighting, the queue plays continuously. A new turn with fighting takes priority. Manual controls always work.

In the field, the camera counts mutually visible combat units from both sides within four tiles. With four or fewer units, it continues showing cities, settlers and other events until a unit takes fresh damage or a hostile major civilization kills a combat unit. Moving, healing and old wounds do not trigger a shot. Each hit keeps the skirmish active for about six seconds. The opening 15-second hold still applies, and old hits do not lock the next turn. Five or more units count as a front even before the first shot.

Sieges count throughout the turn. Both sides must see the opposing city or attacker. A damaged city with a visible enemy within four tiles remains a front. A full-health city also qualifies within either side's firing range, up to four tiles. No garrison or fresh damage is required. Settlers and exploration never outrank a live front.

The camera covers newly captured or hit cities first, then ongoing sieges and concentrations of troops. It normally holds for six seconds and visits other fronts before repeating. Troops and undamaged cities within six tiles of the current camera center share one shot. The camera holds that view while it is the only front. Besieged, newly hit or captured cities still get individual shots. A new attack or capture can shorten a shot to three seconds. A change of ownership can bring a city back into the rotation immediately after that hold. If contact ends, the camera moves directly to another live front.

On the regular map, observers can see all strategic deposits from turn zero. Entering the broadcast turns on resource icons. Hover for quantities. Exiting restores the old setting unless you toggled resources yourself. The separate F10 strategic view still uses the game's rendering.

Player cards show allied and hostile city-states on a single line. In game, press **Tab** and hover over a player's quest count to preview their assignments, with personal requests first. Click the count to filter the quest list by player, or choose **Quests** at the top for all players. On the web, press **Tab** with the map focused to open the city-state panel.

Choose **City-states** or press **D** on the in-game or web map to see wars, global and personal quests, their recipients and current event requests. Filter by player or click a city-state to locate it. Quests include their targets and time limits where applicable. Contests show each participant’s score and the leading score. Older map logs lack these details. Update the observer UI and web map recorder and reload the match.

Player cards, standings and civilization details show ruins collected, golden ages started and allied city-states. During a golden age the countdown replaces the progress toward the next one. Hover for the full list of allies. Ruin pickups are recorded locally even when the panel is closed. On reload, the observer matches civilizations and starting plots and keeps pickups from turns before the loaded turn. A turn marker identifies the start of a partial count. A dash indicates that the game core does not report ruins.

Civilization cards show net happiness and the city count and pair gold, faith and lifetime culture with their rates. Hover for unspent culture. Base tourism appears only when positive, before modifiers against individual rivals. Up to six unlocked policy branches appear in game order. Zero means the opener alone. Counts exclude openers and finishers and include adopted ideology tenets. Up to three lines under the policies list world wonders built by that civilization. Hover for the complete list.

The rotation control counts down to the next page. Comparisons show both values and the difference. Faith lists pantheons and beliefs. The Great People table shows lifetime acquisitions and current holdings for each class, including free units from policies, wonders and augments. Joining late or reloading starts the count with surviving units. The header shows the first observed turn.

World wonders appear one at a time for eight seconds each. The duration counts turns with production invested. Projects already under way at join time show a lower bound when available. Direct grants and rushes identify the responsible augment when known. Public augment activations and major civilization announcements appear independently for five seconds each, up to two at once. These cover war, peace, friendship, denunciations, defensive pacts and research agreements. Clean view discards queued notices.

Live plot yields, improvements, roads and ruins require the updated core selected for the match. Update the standalone observer core for BNW or the CHM core for augment games. A UI-only install cannot correct stale values returned by an older core.

From turn 50, ordinary exploration is the auto camera's last choice. Manual Space still includes scouts. A newly discovered natural wonder or the first sighting of a rival's territory gets about three seconds. Rivals include players on the opposite broadcast side at peace and any major civilization at war with the discovering team. Shared vision and both halves of the Great Barrier Reef count once. Enabling auto camera skips known sites.

Auto camera shows a newly completed world wonder for about three seconds, then resumes live coverage. Simultaneous completions get separate shots. Loading a game, capturing a city or enabling auto camera skips existing wonders.

Use the top number row **1–8** for science, cities, economy, faith, army, combat, great people and CHM augments. **Q / E** move between topics. Manual selection pauses rotation. **R** toggles the 10-second rotation. **Tab / B / T** toggle standings, combat details and history.

The BNW core records damage, confirmed kills, deficit disbands, upgrades, purchases and production locally from the time the observer joins or loads. Damage alone earns no production credit. Deficit disbands count only against the owner. Each reload starts a new record. The UI-only fallback uses confirmed Lua events and current orders. Dashes indicate missing data.

Keep EUI in its own folder. Install `HextechMayhem` alongside the observer for CHM games. CHM takes precedence and adds completed picks to the Augments topic. The CHM developer core provides full statistics and the external log. Move CHM outside DLC for vanilla games.

## 外部观战面板

双击独立观战目录中的 `Observer/Open Broadcast.cmd` 直接进入地图转播，也可以从 `Open Observer.cmd` 打开统计页，在顶部选择 **地图转播**。第一次使用需要本机安装 Python 3.10 或更新版本和 Pillow。用配套的海克斯开发版开局或载入对局。本机参战和观战都可以使用，其他人可用同一玩法版本的普通海克斯。原版 BNW 的独立观战核心不输出网页地图。

网页用本机游戏素材绘制独立的斜俯视地图。拖动平移，滚轮缩放，点击小地图定位。按 A 切换自动导播，按 C 选择城市，空格查看近期前线。地块产出默认开启，按 Y 切换，U 切换资源，退格键清屏，F 全屏，Esc 返回。导播复用游戏内镜头脚本，网页手动换边只影响网页分组。镜头和快捷键不会控制游戏。右上角可回看本次加载以来的回合，按 [ 或 ] 前后切换，点击「回到最新」继续跟随。

玩家、电脑和城邦的城名横幅左侧，人口旁的绿色竖条从下往上显示存粮进度，小数字是预计增长一人口还需的回合数，最多显示 99。停滞、饥荒或锁定增长时保留进度条，隐藏数字。

横幅右侧显示生产项目图标，旁边的金色竖条从下往上填充。竖条左边的小数字是预计剩余回合数。新版直接读取游戏的预计回合数，溢出和砍树产能只计入第一回合。持续转换产能的项目只显示图标。悬停可查看项目名和具体进度。

城名横幅上方的飞机图标显示驻城飞机数量，航母图标旁单独显示舰载机数量。航母停靠城市时，舰载机仍只计入航母。悬停或点按飞机图标可查看每架飞机的机型和生命值。旧日志没有记录飞机的驻扎位置，无法显示这两个数字。

人口和城名之间显示多数宗教或万神殿的白色符号。悬停符号可查看圣城信息、多数宗教的信条，以及各宗教的信众人数和每回合压力。没有多数宗教时，悬停城市仍可查看信众分布。悬停地块可查看地块产出和自然奇观名称。

使用 build50 开发版的本机默认日志时，网页会只读匹配同回合的多人自动存档，按城市所属玩家、编号、坐标和名称核对。主要文明的增长取自回合快照。多人自动存档写入时，人类玩家通常还没结算生产。网页核对玩家状态和上一回合的生产项目、进度后，补算这一次结算。已结算的城邦不会重复计算。缺少对应自动存档时，城邦进度留空。

旧版观战地图还会从本机 `Logs/net_message_debug.log` 读取本回合收到的生产指令，按玩家、城市编号和名称更新项目。联机日志没有记录完整的队列位置，追加或重排项目时可能暂时显示错误。未开消息日志时只能根据回合快照和自动存档推算。回合中改分工、特殊加成也可能影响估算。新版直接读取城市的实时生产队列。

宗教提示标注存档回合。如果还保留上一回合的存档，提示会显示两次存档间的压力变化，其中可能包含传教等操作的影响。新版地图直接显示游戏提供的每回合压力。

两侧玩家卡把同盟城邦和交战状态放在同一行。游戏内按 **Tab** 打开总览，悬停在玩家右侧的任务数上可预览任务，专属任务排在最前。点击任务数可单独查看该玩家的任务，点击顶部「城邦任务」可查看全部玩家。网页版点一下地图后按 **Tab** 即可打开城邦面板。

游戏内和网页版地图都可以点击「城邦」或按 **D**。列表显示每个存活城邦正在与谁交战、发给哪些玩家的公共任务和专属任务，以及蛮族入侵和援军请求。选择玩家可单独查看该玩家的关系和任务。任务会列出具体目标和适用的剩余回合，竞赛显示个人得分与最高分。点城邦名称可定位。旧地图日志不含这些数据，需要更新游戏中的观战界面和网页地图采集脚本，再载入对局。

网页玩家卡显示同盟城邦、拾取的遗迹数和开启过的黄金时代次数。黄金时代期间显示剩余回合，平时显示当前进度和所需点数。只要保留同一局的 `Logs/CHMSpectator.jsonl`，读档后网页会接续上一回合结束时的遗迹数。回退重玩会丢弃被覆盖回合的拾取记录。缺少读档前的记录时，悬停在遗迹数上可查看统计起始回合。仅安装界面时显示为「—」。

开发版初次写入 `Logs/CHMWorld.jsonl` 时记录整张地图，之后约每 0.25 秒检查单位与镜头变化，地块约 3 秒扫完一遍。玩家卡和宗教明细约每 3 秒更新，生产项目跟随城市更新。经济和生产汇总沿用每回合的 `CHMSpectator.jsonl`。每次新开对局或读档都会重建地图记录。网页可以显示其他文明的未探索区域，日志和包含对局的导出文件请留在本机。

外部面板默认使用简体中文。点击右上角的 **English** 或 **简体中文** 即可切换语言，已打开的日志和所选回合会保留。点击 **打开日志**，选择开发版生成的 `CHMSpectator.jsonl`。使用 Chrome 或 Edge 时，看到 **实时跟踪** 即表示会自动更新。游戏内的 **觀戰面板** 只对观战席开放，游戏设为繁体中文时会自动显示繁体中文。

在 **战斗** 页按本回合、近 10 回合或全部记录比较各文明的战损。点击文明可查看每个对手的战绩，点击 **升级花费** 一栏的金额可查看升级回合、目标兵种和实际扣款。战损比按摧毁敌方产能除以己方损失产能计算。摧毁产能只计算实际消灭的单位。因国库亏损被强制解散的单位按完整生产成本计入己方总损失，不归入任何对手的战果。点击 **亏损解散** 可查看单位和回合。双方都没有产能损失时显示「—」，仅敌方损失时显示「∞」。游戏内从 **觀戰面板** 进入 **戰鬥**。

The dashboard starts in Simplified Chinese. Select **English** at the top right to switch languages while following the same log and turn. The in-game panel automatically uses Traditional Chinese when Civ V is set to Traditional Chinese.

The development DLL records **all major civilizations** on this PC, including when the local seat is a player. This includes information normally hidden by fog or diplomacy. Agree on its use with the group before play. Keep the log private. Nothing is sent to a remote service.

Only the recording machine needs the developer build. Use the same CHM gameplay revision and DLC across seats. The observer tools add no network messages, simulation commands or saved fields. Keep EUI in its own DLC folder.

## Open the external dashboard

Open **Broadcast** in the local viewer to watch an independent map drawn from your Civ V installation. The CHM development build writes the complete starting map to CHMWorld.jsonl beside the statistics log, then records changes. The in-game camera and actions are unaffected. Reloading a save starts a fresh map timeline. The director uses the in-game camera rules and the original groups. Moving players between sides affects the browser display only.

Drag to pan, scroll to zoom or click the minimap. A resumes the director. C opens city selection. Y and U toggle yields and resources. F toggles full screen, Backspace hides or restores the overlay and Esc returns to the dashboard. Use [ and ] to step through recorded turns. Choose **Go live** to resume following.

The plane icon above a city banner counts aircraft based in the city. Aircraft aboard a carrier count toward the ship's badge even in port. Hover over or tap either badge to see each aircraft's type and HP. Older logs lack the basing information needed for these counts.

The green bar beside the population shows stored food. The gold bar beside the production icon shows progress on the current order. The small numbers give turns until growth and completion. New logs use the game's own countdowns. On build 50 the local viewer can supplement turn reports from matching multiplayer autosaves, including overflow, chops and city-state orders. For human cities still awaiting production at save time, it estimates one production step and follows received orders from the local `Logs/net_message_debug.log` if available. Queue edits, special modifiers and worker reassignments can affect these estimates.

Start or load a match using the developer build. It writes UTF-8 JSON lines to `Documents\My Games\Sid Meier's Civilization 5\Logs\CHMSpectator.jsonl` without requiring Civ V's optional logging switch.

The web dashboard and map carry ruin counts across reloads using the previous turn's report in the same match log. Replaying a turn replaces its pickups. If the earlier history is missing, hover over the count to see when tracking began.

- **Standalone HTML** — Open a locally exported CHM Observer HTML in Chrome or Edge. Choose **Open log** and select the file above. **Watching** means the browser follows the file every 1.5 seconds. A plain file upload gives a single snapshot. Reopen the log if you replace or move it.
- **Automatic local viewer** — With Python 3.10+ and Pillow installed, double-click **Open Observer.cmd** for the dashboard or **Open Broadcast.cmd** to start on the map. It opens a loopback-only page in your browser, follows the log automatically and reads icons from your own installation. Leave the console running while you watch. Close it to stop.
- **Demo** always uses a fictional eight-player match. It is available from the data menu. The standalone export embeds game art and a demo, with no actual match data. Keep that HTML on your PC.

To specify a custom location or make your own HTML, run these commands from the folder containing `spectator.py`.

```powershell
python -m pip install Pillow
python spectator.py --help
python spectator.py --export "$HOME\Desktop\CHM Observer.html"
# Include private game data and the latest interactive map snapshot.
python spectator.py --export-map "$HOME\Desktop\Private map.html"
```

If needed, supply `--game` with the game directory, `--db` with the path to the cached Civ5DebugDatabase.db, and `--log` with a custom log path. Run the game with the same DLC and mod once to populate the cache.

## Follow a game

Select a column to sort, a civilization for its cities and empire, or a number to jump to the relevant category. Expand technologies, combat history or a unit type for details. **Trends** compares players over time. Toggle lines in the legend. Use the slider or arrow keys to review an earlier turn. **Latest** resumes following the game.

Open **Combat** to compare production destroyed and lost for one turn, the last ten turns, or all recorded turns. Select a civilization to break down its losses by opponent. Select its upgrade cost to review each payment, turn and destination unit.

## In-game broadcast

在多人大厅选择观战席，进图后点「觀戰面板」开始转播。繁体中文游戏自动显示繁体中文，其他语言显示英文。玩家席没有转播入口。观战席沿用游戏的地图视野。

- 全部选手建都后，按初始首都的横坐标从小到大平分西队和东队。奇数局西队多一人。分界处横坐标相同，按席位号暂分并提示。点「換邊」，再点任意选手即可移到对侧，可连续调整。「復原」恢复初始分组，「完成」结束调整。分组仅供本机转播，不改变游戏队伍。调整保留到读档或切换席位。
- 顶栏显示回合、双方军队产能和歼敌数。转播布局以 2560×1440 为基准。两侧的文明卡显示玩家名、产能和军队产能。第一行并列显示人口与每回合粮食总产出（未扣除人口消耗），第二行显示已知科技数与每回合科技值。点选手打开相应的文明详情。底栏每 10 秒轮换一次。点分类可固定，点「已固定」恢复轮播。「總覽」「戰鬥」「圖表」打开完整面板。
- 点底栏「戰損」查看两队总计和文明对阵表。每行对应一个西队文明，每列对应一个东队文明。格内左侧是西队对东队的战损比，右侧是东队对西队的战损比。悬停查看双方摧毁和损失的产能。无产能损失的对阵以短横线表示。队伍总计保留对所有对手的战绩和国库赤字解散损失。单独对阵只计算这两个文明相互消灭的单位。
- 点「定位城市」查看所有城市，也可按文明筛选或只看城邦。所有首都置顶，其余城市按文明分组，人口多的排在前面。点击城市立即跳转。
- 镜头默认手动。点「手動鏡頭」开启自动导播，跟随移民和探索单位，优先关注受袭、易主的主要文明城市和双方能互相看见的密集战场。再次点击、按方向键或手动定位城市和单位都会切回手动。查看数据或选城市期间导播暂停。
- 按退格键切换清屏，保留地图上的城市旗帜和单位图标，自动导播可继续运行。清屏时按 Esc 也能还原。「退出轉播」恢复游戏界面。读档后，游戏内累计开销、伤害和产能占比会重新统计。

Join a multiplayer **Observer** slot, then select **Spectator** near the top of the screen. The HUD checks the active seat. Playing seats retain normal map visibility.

- Once everyone has founded a capital, the western half goes on the left. Original capital X positions determine the split. The west gets the extra seat in odd games. Seat order breaks boundary ties, with an on-screen prompt. Choose **Move**, click players to change sides, then **Done**. **Reset** restores the geographical split. These local changes last until a reload or seat change. They have no effect on actual teams, diplomacy or vision.
- The scoreboard compares army production value and kills. The broadcast layout targets 2560×1440. Each player card pairs population with gross food per turn and known technologies with science per turn. The card also shows production and army value. The bottom panel rotates every ten seconds. Select a topic to pin it or **Pinned** to resume. Select a player for the matching detail page. **Details**, **Combat** and **Graphs** open the full reports.
- Choose **Combat** in the topic row to compare team totals and individual matchups. Each west row intersects each east column. Read each cell as west's ratio followed by east's. Hover for the full production values. Team totals include losses to all opponents and deficit disbands. Each matchup includes only units destroyed by the other player.
- **Cities** filters live locations by civilization or city-state. Capitals come first, followed by each civilization's cities in descending population order. Select a city to jump there.
- **Manual camera** enables the automatic director. It follows settlers and explorers, prioritizing fresh sieges, ownership changes and clusters of mutually visible enemy units at war. Toggle it again, use the arrow keys or jump to a city or unit to take control.
- **Backspace** hides and restores the interface. City banners, unit flags and automatic direction can remain active. **Esc** restores the overlay or closes the current panel. **Exit HUD** restores the original game interface.

## What the numbers mean with the development core

- The external viewer takes the state at game start or load and at the end of each turn. Purchases and combat events appear between those snapshots. The latest treasury, HP and other snapshot values catch up when the turn closes. Timers assume current rates. Great Person forecasts use city specialist progress. Prophets use the game's spawned count.
- Production split uses production actually applied to military units versus other orders, including processes. Overflow counts when applied. Purchased and free units contribute no production. Army value uses the current production cost of each combat unit. Strength reflects wounds and general combat modifiers before a specific target is chosen.
- Damage is recorded in HP only. A confirmed kill adds the unit's full production cost to **Destroyed**. Direct losses such as a garrison removed during capture can count even without a final HP change. Captures, damage to cities and kills without an identified opposing major civilization are excluded.
- The combat ratio divides enemy production destroyed by own production lost. Forced unit disbands due to a treasury deficit increase total losses at full cost, without crediting an opponent. Click the deficit subtotal to review the disbanded units. Voluntary disbands are excluded.
- Upgrade spending counts actual gold debits once within total spending. Free upgrades do not increase the paid upgrade count.
- Spending lists instrumented transactions including purchases, upgrades, tiles, several diplomacy payments, CHM payments and faith charges. Recurring maintenance appears in net income. The transaction list does not reconstruct every treasury change.
- The external log appends across reloads. It discards abandoned turns after a rewind, resets on turn zero or a new civilization roster and cannot reconstruct unrecorded turns. For an unrelated midgame save with an identical roster, archive the old log before loading it. In-game spending, damage and production totals start again on load. Graphs there use the game's own historical datasets.
