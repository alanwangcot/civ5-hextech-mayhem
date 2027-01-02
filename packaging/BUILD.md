# 构建文明海斗

从项目根目录执行。需要 Windows、Python 3.11+、Firaxis 的 Civilization V SDK，以及 VC++ 2008 SP1 x86 工具链和匹配的 Windows SDK。打包时使用 Pillow 从游戏 DDS 转换图鉴缩略图，可运行 `python -m pip install Pillow` 安装。SDK 副本、对象和 DLL 写入 `build/`，发行包写入 `dist/`。游戏安装只用于读取 BNW 原版资源。

## 编译

如已有 VC9，直接传入包含 `bin/cl.exe` 的 VC 目录和包含 `Include/Windows.h` 的 Windows SDK 目录。也可以从微软的 Express SP1 镜像提取工具到开发目录；此提取命令使用 Windows Python 3.10–3.12 和 7-Zip。镜像与工具链均留在本机。[微软官方镜像](https://download.microsoft.com/download/e/8/e/e8eeb394-7f42-4963-a2d8-29559b738298/VS2008ExpressWithSP1ENUX1504728.iso)

```powershell
$toolDir = Join-Path $env:TEMP 'CHM-vc90-toolchain/toolchain'
python tools/build_vc90_from_iso.py 'D:/Downloads/VS2008ExpressWithSP1ENUX1504728.iso' $toolDir
$vc = Join-Path $toolDir 'Microsoft Visual Studio 9.0/VC'
$sdk = Join-Path $toolDir 'Microsoft SDKs/Windows/v6.0A'
$game = "D:/SteamLibrary/steamapps/common/Sid Meier's Civilization V"
$build = "1.0.25-$(git rev-parse --short=12 HEAD)"
python tools/build.py --vc $vc --windows-sdk $sdk --mp-probe --build-id $build
python tools/match_package.py --game $game
```

正式版的单人游戏、普通多人游戏和网站房间共用这一份 DLL。版本号取自更新记录，末尾的提交号用于精确匹配。构建机的 `Assets/DLC/UI_bc1` 需包含兼容的 EUI。`dist/CHM-Match-*.zip` 同时包含原版界面和 EUI 适配文件，由启动器解出一种。玩家手动安装时使用启动器导出的 ZIP。

Firaxis SDK 安装在其他位置时，用 `--sdk` 指向其 `CvGameCoreSource`。要测试未改玩法的 SDK 构建，可单独传 `--stock`。固定首轮测试包使用以下命令。

```powershell
python tools/build.py --vc $vc --windows-sdk $sdk --fixture
python tools/package.py --game $game --fixture
```

开发面板包沿用普通局随机发牌，用下列命令独立编译。构建器会在 `build/dev/` 中定义 `CHM_DEV_PANEL`，并在 DLL 和 ZIP 的版本号末尾添加 `-dev`。各方需使用同一份开发包测试。

```powershell
python tools/build.py --vc $vc --windows-sdk $sdk --build-id 0.1.0-build74 --dev-panel
python tools/package.py --game $game --dev-panel
```

链接器在 `build/release/`、`build/fixture/` 或 `build/dev/` 对应目录中保留 `CvGameCore_<Build ID>.map`。收到异常报告时，先核对 DLL 构建版本和异常模块。若异常位于该游戏核心，可用本次链接的 MAP 将模块内偏移对应到附近的函数。

## 独立观战包

```powershell
python tools/build.py --vc $vc --windows-sdk $sdk --bnw-observer --build-id 0.1.0
python tools/package_observer.py --game $game --bnw-observer
python tools/package_observer.py --game $game
python tests/test_observer_package.py --game $game dist/CHMObserver-BNW-Core.zip
python tests/test_observer_package.py --game $game dist/CHMObserver-BNW.zip
$source = "C:/Program Files (x86)/Steam/steamapps/common/Sid Meier's Civilization V SDK/CvGameCoreSource"
python tests/test_observer_sync.py --sdk $source --game $game
python tests/test_observer_display.py --sdk $source --game $game
```

`--bnw-observer` 从原版 SDK 分开构建，统计保存在观战进程内，不写存档或联机消息。带核心包的目录名必须保留为 `GameObserver`。实测游戏选择同名 DLL 时还受目录顺序影响。应让 `Expansion2`、`GameObserver`、`HextechMayhem` 依次排列，清单优先级分别为 200、250、275。纯界面包沿用 `CHMObserver`。一次只安装其中一个观战包。

地块显示修复需要更新对局实际加载的核心。原版使用独立观战核心，海克斯对局使用海克斯核心。显示测试对两套核心分别模拟过期的地块记录，检查观察者看到的产出、改良、遗迹、道路与其他队伍的可见信息是否相互独立。

为匹配零售版 BNW 的外交冷却，独立核心会初始化 SDK 中 `CvDiplomacyAI::DoRequest` 的 `bRandPassed`。原版 SDK 在未实际掷骰时可能不写入该值。零售版实测会记一次请求失败，等待 15 回合后再检查。实际掷骰路径和海克斯核心保持原样。

比对零售版与补丁版时，从同一存档、同一时间片开始。核对 `Game.CalculateSyncChecksum()` 前应确认 `Game.GetTurnSlice() % 4` 相同。这个函数轮换统计字段，还可能刷新军力缓存。另核对 `RandCalls.csv` 中的回合、时间片、范围、随机结果、种子与调用位置，并对照存档中的外交记录。

用进程的已加载模块路径核对实际选择。原版观战应加载 `GameObserver` 下的 DLL，提供 `Game.ChmObserverLedger`。海克斯应加载 `HextechMayhem` 下的 DLL，开发版提供 `Game.ChmObserverSnapshot`。两者都只允许观察者读取。正式联机验收应让纯原版房主和带补丁的观察者分开运行，检查进房、交战、赤字解散、连续回合和重连。离线测试无法覆盖大厅准入和真实网络同步。

## 旧版 Windows 安装程序

以下命令用于复现旧版安装程序和测试升级。使用旧版单层 ZIP、WiX 3.14.1 和 Visual Studio 2022 的 x86 C++ 生成工具。

```powershell
python tools/build_msi.py dist/HextechMayhem-1.0.24.zip --wix 'C:/Tools/WiX314/bin'
```

输出在 ZIP 同目录。安装程序读取 Steam 的游戏注册表项和 `steamapps/libraryfolders.vdf`，通过游戏程序与 BNW 清单确认根目录。静默安装可用 `msiexec /i HextechMayhem-1.0.24.msi /qn`，或附加 `CIV5DIR="D:\Games\Sid Meier's Civilization V"` 指定根目录。普通双击安装可在向导中浏览和修改目录。

安装时比较目标目录 `Assets/DLC/HextechMayhem/build-id.txt` 和 MSI 的完整版本号。相同版本直接成功结束，保留目标文件。版本不同或找不到版本文件时，安装包覆盖同名模组文件。若另一个版本由 MSI 安装，Windows Installer 同时更新安装登记。主动卸载仍可从 Windows 的应用列表执行。

## 加载与验收

DLL 从同一目录读取 `CHM_Gameplay.sql`。在五代缓存单位晋升前，它将 386 张可抽取卡的规则和晋升写入当前游戏数据库。打包器从 `gameplay/` 下的 SQL 生成此文件，从项目的本地化 XML 生成卡面词表和晋升的中英文名称。

使用已由游戏生成的数据库核对卡池时可运行 `python tools/check_catalog.py --stock "<Civ5DebugDatabase.db>"`。使用 `python tools/check_effects.py --sdk "<CvGameCoreSource>"` 编译和运行卡牌效果测试。

跨端消息、存取及卡面可通过 `python tests/network/run.py --vc $vc --windows-sdk $sdk --game $game` 在本机运行。该命令使用五代的 Win32 Lua 库。若本机已有 EUI 1.29i，可在运行前将环境变量 `CHM_UI_TEST_EUI` 设为 `UI_bc1` 的完整路径，以实际的 EUI 实例管理器运行相同的卡面测试。要重放 alpha5 固定局存档，可追加 `--alpha-s11-saves "<该局未选时的开局自动档>" "<同局已选 S11 的存档>"`。

将联机包里的 `HextechMayhem` 文件夹解压到各测试安装的 `Assets/DLC/`，保持目录名。两端使用同一版本，从普通多人大厅开局。原版和 EUI 均由包内 `InGame.xml` 挂载 CHM 面板，保留客户端原有 `InGame.lua`。从该测试安装移出整个 `HextechMayhem` 文件夹即可卸载。

先核对两端面板读取的 DLL Build ID。第 0 回合各自观察三个私有牌槽。房主重抽一槽时，双方的总览都应仍只列各自已经确认的选牌。房主选择 S21 后，两端应看到同一条选择，选择当回合无金币到账，第 7、14、21、28 回合各增加 50 金币。再按包内说明比较读档、重返后的私有牌槽、公开选择和金额。

独立测试使用 DX11、1920×1080 窗口模式，跳过开场动画，并开启单人和多人快速移动。启动器将这些设置、存档和日志保存在测试用户目录。下面两个路径均指向测试用副本。

```powershell
& ./tools/start_test_dx11.ps1 -Game 'D:/CHM-DX11-Playtest/game' -Profile 'D:/CHM-DX11-Playtest/profile'
```

第 0 回合进图后，开发者可以在 FireTuner 的 InGame 上下文运行 [LoadedGame.lua](../tests/LoadedGame.lua)，读取当前游戏进程内三档卡池的数量、面板可见性、三个牌槽和国库。多人验收由各席位自行操作。
