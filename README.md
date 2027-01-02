<div align="center">

# 文明海斗 · Hextech Mayhem · Beta 1.0.23

**在《文明 5：美丽新世界》的对局中，每隔数回合从候选海克斯里选一张。**

支持单人和联机。用启动器安装海斗、查看海克斯百科，或从 Steam 直接开局。

[![License: Noncommercial + NO CLAUDE](https://img.shields.io/badge/license-Noncommercial%20%2B%20NO%20CLAUDE-blue.svg)](LICENSE)
[![Steam on Windows](https://img.shields.io/badge/platform-Windows%20%2B%20Steam-187795)](#快速开始)
[![Launcher download](https://img.shields.io/badge/launcher-2.0.7-blue.svg)](http://8.163.92.76/chm/releases/%E6%96%87%E6%98%8E%E6%B5%B7%E6%96%97%E5%90%AF%E5%8A%A8%E5%99%A8-2.0.7.exe)

[快速开始](#快速开始) · [特色](#特色) · [怎么玩](#怎么玩) · [常见问题](#常见问题) · [开发](#开发) · [English](#english)

</div>

## 快速开始

稳定版为 **Beta 1.0.23**，单独启动时的 Build ID 为 `1.0.23`。

需要 Windows Steam 版《文明 5》1.0.3.279、《美丽新世界》和全部 DLC。

1. 从阿里云 [下载文明海斗启动器 2.0.7](http://8.163.92.76/chm/releases/%E6%96%87%E6%98%8E%E6%B5%B7%E6%96%97%E5%90%AF%E5%8A%A8%E5%99%A8-2.0.7.exe)。
2. 打开启动器，确认 Steam 游戏目录。网站房间使用专门的联机模组。可以先点「启动游戏」进入文明 5 主菜单，再回启动器选房。同一联机版本的房间之间无需重启。旧对局恢复时需要开局时的版本，切换到原版《美丽新世界》也可能需要重启。
3. 自动安装的联机模组默认会保留。在「联机模组」取消勾选「退出游戏后保留联机模组」，可在每次退出游戏时恢复原来的模组。退出游戏后，点「联机模组」→「恢复原来的 Mod」可还原此前的模组。用「模组与设置」中的单独启动也会还原。

**手动安装。** Windows 拒绝安装时，点「联机模组」，选择所需版本和「原版界面」或「EUI」，再点「下载模组 ZIP」。关闭游戏，先还原启动器代管的模组，将现有的 `HextechMayhem` 和冲突模组移出 `Assets/DLC`。把 ZIP 中的 `HextechMayhem` 文件夹解压到 `Assets/DLC`，再点「验证安装」。EUI 版需要已有的兼容 `UI_bc1`，原版界面则需要将它移出。手动安装的文件由玩家保管，切换版本前请自行移出。

## 特色

- **415 张海克斯。** 白银 126 张、黄金 148 张、棱彩 141 张。「库佩的远行」现为黄金 G160，只有在第 0 回合建都前才能抽到。在启动器的「更新记录」中可查看自 Alpha 58 起的改动。
- **奇观完工卡。** 金字塔、紫禁城和长城与其他世界奇观一样使用原版静态插图，保留旁白、引文和效果提示。按 Esc 或点击关闭即可返回地图。
- **一局八轮选牌。** 白银、黄金、棱彩三档海克斯可以改变城市经营、科技、外交和战斗。每人独立抽牌，每个候选槽可刷新一次。
- **联机公开记录。** 候选只对自己可见。选定的海克斯会出现在所有人的总览里，存档重载或掉线重返后可继续选择。
- **内置海克斯百科。** 可按编号、中英文牌名或效果搜索，也可按品级、分类和轮次筛选。搜索 P56 可查看「万箭齐发」的限制。中国和英格兰均无法抽到这张牌。
- **便携启动器。** 支持通过 Steam 启动、安装和移除模组、恢复上一版，以及导出崩溃诊断 ZIP。

## 怎么玩

海克斯赠送的非军事单位在获得当回合即可使用全部移动力。赠送的军事单位当回合移动力为零，享有在首都购买同类单位时的初始经验和晋升，海克斯额外提供的经验会叠加。

战斗预览按攻守双方列出本次生效的海克斯及其加成。给队友赠送部队时，单位自身的永久晋升会保留，依赖持有者的加成则按接收方的海克斯重新计算。固定首都产出可在宫殿查看，市中心地块加成直接显示在地图上。

快速速度下，选牌安排在第 **0、10、25、40、60、85、110、130** 回合。每轮看自己的候选，按需刷新，再点选一张。总览记录已选海克斯。「我的符文」里可以为有主动效果的牌指定目标。

**多人战时通知。** 与主要文明交战时，选牌和世界奇观完工会在右下角显示通知。点击通知即可查看。奇观通知可右键关闭，也会在 12 秒后消失。选牌通知会保留到选定为止。尚未选牌时点击「结束回合」会打开选牌界面。为防止误点，即使已看过这手牌，也要等 2 秒才能选牌或重抽。

在启动器的海克斯百科中点击「品级概率」，可按游戏速度查看八轮的回合数和各品级概率。游戏中将鼠标悬停在海克斯按钮上，可查看下一轮的概率。打开「品级概率」页，「本局」会根据已揭晓的品级更新预测，「整体」显示开局时的概率。每轮所有玩家的品级相同，前两轮都没出棱彩时，第三轮必出棱彩。

每轮的三张起始牌和三次重抽合计六张。只要两组都有符合条件的新牌，六张中至少一张来自「经济与生产」「城市与地块」或「科研与文化」，至少一张来自「军事与机动」或「外交与探索」。已被换掉的牌也算在内。如果前五张都来自同一组，第六张就从另一组抽取。

每张牌通常只出现一次。若该品级在本轮已没有未见过的牌，先前轮次见过但未选的牌会重新出现，重抽、质变和潘朵拉的魔盒也适用。已拥有、被移除或本轮已出现的牌不会重新出现。

在同一品级内，符合地形条件的 S31、S32、S34、G32、G38、G54、G60、P04 和 P37 抽取权重为普通牌的 2 倍。城市或初始移民 3 格内已探索的己方或无主地块也会影响抽牌。丛林使 G18 权重翻倍，未改良丛林也使 S13 翻倍。沙漠资源对应 P38，种植园奢侈资源对应 S49 和 G162，猎场奢侈资源对应 G135。多格符合时只加权一次。文明专属牌必定出现在第一手能容纳它的牌中，即品级、轮次和牌面条件都符合的第一轮。额外奖励抽到它的权重为普通牌的 3 倍。G40 和 P04 不会出现在高地地图。

原生电脑文明每轮从最多 6 张不重复的候选中选 1 张。电脑结合领袖偏好、胜利战略和当前经济、军事需求评分，也会考虑城市数量、收支、快乐度、周边已探索的地形与改良，以及已选符文的搭配。建城前以移民周围的地块为准。分数接近时，少量随机变化可能改变选择，最终同分则选先抽到的牌。单人开启「读档时使用新随机种子」后，电脑尚未确认的选择也可能改变，已确认的选择保留。所有候选都计入已见记录，额外候选不消耗手动重抽次数。电脑可抽取 202 张海克斯（白银 58 张、黄金 75 张、棱彩 69 张），额外随机奖励也沿用这份白名单。读入旧档时保留已获效果，选牌前替换失效候选。真人仍用完整卡池，断线期间保留手牌和重抽状态。

| 快捷键 | 操作 |
| --- | --- |
| `Ctrl+Shift+H` | 打开海克斯界面 |
| `Ctrl+Shift+1` 至 `Ctrl+Shift+8` | 打开对应轮次的主动符文 |
| `Esc` | 返回上一层或取消地图目标选择 |

## 常见问题

**队友装了 EUI，可以一起玩吗？** 可以。EUI 放在自己的 `UI_bc1` 目录里，全桌使用同一个海斗 Build ID。

**旧存档用哪个版本继续？** 用开局时的完整 Build ID。启动器可恢复上一版，也可固定当前版本。

**怎么切回原版？** 退出游戏后，在启动器里点「移除模组」。手动安装的玩家可移出 `Assets/DLC/HextechMayhem`。

**卡死时会发送什么？** 用启动器启动文明 5 并保持启动器运行。游戏窗口持续无响应至少 30 秒时，启动器会把最近一次小型转储保存在 `%LocalAppData%\HextechMayhem\Launcher\last-hang.mdmp`（开发版使用 `LauncherDev`）。首次启动游戏时会询问是否自动发送。你可以在「报告问题」下更改「自动发送卡死转储」。这与崩溃日志开关分开。

同意后，启动器会发送转储和版本信息。转储可能含个人信息，当前服务器使用未加密的 HTTP，收到的报告保留 30 天。超过 4 MiB 的转储只留在本机。上传失败后，启动器在 7 天内重新打开时会重试。

**闪退后怎么反馈？** 打开「报告问题」，预览日志并导出 ZIP。报告里附上回合和闪退前的最后一个操作，便于与日志对照。

## 离线赛事记分台

在仓库根目录运行 `python tools/scorekeeper/build.py`，然后在浏览器中打开 `dist/文明海斗记分台.html`。可离线录入和更正比赛、查看赛史、导出排行榜图片。[记分台源码](tools/scorekeeper/)可独立使用。

## 开发

GitHub 的 main 更新后会自动构建和发布普通联机包。见[自动发布说明](packaging/DEPLOY.md)。

仓库包含玩法补丁、Lua 界面、卡牌数据、测试和 WinForms 启动器。编译需要 Steam 中的 Civilization V SDK、Visual C++ 2008 SP1 x86、配套 Windows SDK 和 Python 3.10 或更新版本。启动器使用 .NET Framework 4.8。

<details>
<summary><b>构建联机包并运行测试</b></summary>

在仓库根目录运行 PowerShell，将路径改成你的本机路径。

```powershell
python -m pip install Pillow NumPy
$game = 'C:/Games/Steam/steamapps/common/Sid Meier''s Civilization V'
$vc = 'C:/Toolchains/Visual Studio 9.0/VC'
$windowsSdk = 'C:/Toolchains/Windows SDK/v6.0A'
python tools/build.py --vc $vc --windows-sdk $windowsSdk --build-id 0.1.0
python tools/package.py --game $game
python tests/network/run.py --vc $vc --windows-sdk $windowsSdk --game $game
```

若 SDK 位于非默认 Steam 库，传入 `--sdk <CvGameCoreSource>`。制作开发面板包或固定首轮包时，给编译和打包命令同时加上 `--dev-panel` 或 `--fixture`。设置 `CHM_UI_TEST_EUI` 可用本机 `UI_bc1` 目录测试 EUI。

打包器从本机游戏读取基础界面、音频定义和揭晓音效所需的录音，产物写到 `dist/`。手动安装和开发面板用法见[试玩说明](packaging/PLAYTEST.md)。

</details>

<details>
<summary><b>构建启动器和发布清单</b></summary>

将密钥路径指向仓库外已有目录。以下地址和版本为示例。

```powershell
$privateKey = 'C:/Keys/chm-private.xml'
$publicKey = 'C:/Keys/chm-public.xml'
$package = 'dist/HextechMayhem-0.1.0.zip'
.\tools\launcher.ps1 key -PrivateKey $privateKey -PublicKey $publicKey
.\tools\launcher.ps1 build -PublicKey $publicKey -Origin 'http://chm.example.test' -Site 'http://chm.example.test:8080' -Archive $package
.\tools\launcher.ps1 release -PrivateKey $privateKey -Archive $package
.\tools\launcher.ps1 release-launcher -PrivateKey $privateKey -Executable 'dist/文明海斗启动器-2.0.7.exe'
```

发布源先在 `/chm/releases/` 放置版本化的 ZIP 和 EXE，再在 `/chm/updates/v1/` 切换 `latest.json` 和 `launcher.json`。诊断上传可使用 [`launcher/server/`](launcher/server/) 中的接收服务及 Nginx 示例配置。私钥由发布者保管，启动器只嵌入公钥。

</details>

## English

**Beta 1.0.23** is the stable release. Its multiplayer Build ID is the same number, `1.0.23`.

Hextech Mayhem adds eight augment drafts to single-player and multiplayer games in Civilization V: Brave New World. Choose one augment each round, reroll individual slots, and view your table's confirmed picks. The launcher includes all 415 augments (126 Silver, 148 Gold and 141 Prismatic) and patch notes from Alpha 58 onward. Search by code, English or Chinese name, or effect. For example, P56 Rain of Bolts is unavailable to England and China. Wonder completion cards use still illustrations and the original narration.

**Wartime notifications.** In multiplayer, while at war with a major civilization, click the bottom-right notices to open a draft or view a completed World Wonder. Right-click a wonder notice to dismiss it or let it expire after 12 seconds. The draft reminder stays until you choose. Pressing End Turn with a pending pick opens the draft. To prevent accidental clicks, you have two seconds to read before selecting or rerolling, even if you’ve seen this hand before.

Open **Tier odds** in the launcher encyclopedia to see all eight rounds at your chosen game speed. In game, hover over **Augments** for the next round or open **Tier odds** for the full table. **This match** updates as tiers are revealed. **Overall** shows the starting odds. Players share a tier each round. If neither of the first two rounds is Prismatic, the third is guaranteed to be Prismatic.

Each round counts the three starting offers and up to three rerolls, including cards you discard. When both groups have eligible, unseen cards, the six offers include at least one from Economy & Production, Cities & Terrain, or Science & Culture, and at least one from Military & Mobility or Diplomacy & Exploration. If the first five all come from one group, the sixth comes from the other.

A card normally appears once per match. When the tier has no unseen card left for the round, cards you passed over in earlier rounds return. The same goes for rerolls, Transmute and Pandora’s Box. Cards you own, cards you lost and cards already shown this round don’t return.

Within a tier, eligible terrain cards S31, S32, S34, G32, G38, G54, G60, P04 and P37 have twice the normal draw weight. Revealed tiles you own or can claim within three tiles of a city or your starting Settler can also double a card’s weight. Jungle favors G18, unimproved Jungle also favors S13, and Desert resources favor P38. Plantation luxuries favor S49 and G162. Camp luxuries favor G135. Multiple matches count once. A civilization’s own card is always in the first hand that can hold it, which means the right tier, a round the card allows and any condition on it met. Bonus augments draw it at triple weight. G40 and P04 aren’t offered on Highlands maps.

Free military units from augments receive the same starting XP and promotions as units purchased in your capital. Any XP from the augment stacks with that training.

Combat previews show active augment bonuses for both sides. Units gifted to a teammate keep their own permanent promotions. Owner bonuses depend on the recipient’s augments.

For the standalone [tournament scorekeeper](tools/scorekeeper/), run `python tools/scorekeeper/build.py` and open `dist/文明海斗记分台.html` in a browser. You can record matches and export leaderboard images offline.

Download the Windows launcher from [the download server](http://8.163.92.76/chm/releases/%E6%96%87%E6%98%8E%E6%B5%B7%E6%96%97%E5%90%AF%E5%8A%A8%E5%99%A8-2.0.7.exe). It requires the Steam version of Civilization V, Brave New World, and all DLC. Multiplayer seats should use the same Build ID.

**Website rooms.** Launch from the Play tab to load the current multiplayer build before choosing a room. Stay at the Civ V menu between matches and join other rooms using that build without restarting. Older matches may need an earlier build. Switching between CHM and plain Brave New World requires a different game core. The launcher keeps the multiplayer installation by default. Clear **Keep multiplayer installed after exiting Civ V** to restore your previous mods on exit. Close Civ V and choose Multiplayer mod → Restore my mods to return to your previous setup.

**Manual installation.** If Windows blocks the install, open Multiplayer mod, choose the build and Stock or EUI and select Download ZIP. Exit Civ V and restore any launcher-managed mods first. Move the old HextechMayhem folder and conflicting mods out of Assets/DLC. Extract the ZIP's HextechMayhem folder into Assets/DLC and select Verify installation. EUI needs a compatible UI_bc1 folder. Move UI_bc1 out for Stock. The launcher leaves manual installs in place. Move yours out before switching builds. The launcher still needs write access to your Civ V profile and local application data.

**Game hangs.** Keep the launcher open after starting Civ V through it. If the game window stops responding for at least 30 seconds, the launcher saves the latest minidump in `%LocalAppData%\HextechMayhem\Launcher\last-hang.mdmp` (`LauncherDev` for dev). On first launch, choose whether to send hang dumps automatically. Change this later under **Report a problem → Auto-send hang dumps**, independently of crash logs.

With permission, the launcher sends the dump and version information. Dumps may contain personal information. The current server uses unencrypted HTTP and keeps reports for 30 days. Dumps over 4 MiB stay on your PC. If an upload fails, reopening the launcher within seven days retries it.

The [Hextech Mayhem Noncommercial + NO CLAUDE License](LICENSE) permits noncommercial use of the original code, documentation and artwork. It excludes Anthropic, its affiliates and parties acting on their behalf. Third-party components retain their own licenses.

## 许可

本项目的原创代码、文档和美术素材采用 [Hextech Mayhem Noncommercial + NO CLAUDE 1.0 许可证](LICENSE)。该许可证允许非商业使用，但不向 Anthropic、其关联方及代表它们行事的人员授予使用权。启动器附带的 [OpenCC 字形字典](launcher/assets/opencc/README.md) 保留 [Apache 2.0 许可证](launcher/assets/opencc/LICENSE)。启动器内含微软的 [WebView2](https://www.nuget.org/packages/Microsoft.Web.WebView2) 组件，其许可证可在启动器的「许可证」中查看。游戏、Firaxis SDK、EUI 及本机安装提供的第三方素材分别适用各自许可。
