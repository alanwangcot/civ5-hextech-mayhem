# 自动发布

`main` 更新后，[对局工作流](../.github/workflows/deploy-match.yml) 运行 Win32 联机和 Lua 验收，构建服务器和玩家共用的海斗核心。启动器 2.0.8 起从网站 `/api/builds` 读取当前海斗版本，用同一份签名包安装单人和多人游戏。包内含原版界面和 EUI 适配文件。

[Deploy CHM](../.github/workflows/deploy.yml) 等待服务器启用对应版本，再下载并验证同一份签名包。它为旧启动器提取原版界面和共用文件，沿用 `HextechMayhem-版本号.zip` 和 `latest.json`。旧包只有版本文件、图鉴和更新记录使用纯数字版本号，DLL、规则和原版界面与新版相同。需要更新启动器时，在同一次提交中提高 `launcher/Brand.cs` 的版本号。对局发布失败时，先修复对局发布，再重跑下载发布。

玩家会下载每一个新版本，所以只发布有变化的部分。[ci_sources.py](../tools/ci_sources.py) 为联机包的全部来源算出一个标识，服务器保存上次发布的标识。标识相同且启动器版本未提高时，工作流不发布任何内容。

玩家看到的版本取自 [PatchNotes.json](../launcher/assets/PatchNotes.json) 中最新一条 Beta 记录，例如 `Beta 1.0.25`。海斗的完整 Build ID 为 `1.0.25-提交号前12位-mp-probe`，用于房间、缓存和存档的精确匹配。游戏包有变化时，需先在更新记录中加入下一个 Beta 版本，否则工作流会报错并停止。

GitHub 的 `chm-production` 环境仅允许 `main` 和 `dev` 使用。其 `CHM_DEPLOY_KEY` 对应阿里云服务器上 `chm-deploy` 的专用 SSH key。服务器将此 key 限定到 [publish.py](../launcher/server/publish.py) 的发布命令。环境变量 `CHM_DEPLOY_HOST` 和 `CHM_DEPLOY_HOST_KEY` 分别填公网主机名和经管理员核对的完整 `known_hosts` 记录。

阿里云的 `/srv/chm/ci/inputs.zip` 保存现有 VC9/Windows SDK（`toolchain/`）、Firaxis SDK（`sdk/`）、构建和联机验收所需的 BNW 安装文件（`game/`）、三种已准备好的揭晓音效（`sounds/`）及启动器公钥（`public-key.xml`）。`match/` 保存对局服务器需要的游戏文件（`game/`，含 EUI）、两个缓存数据库（`cache/`）和网站图片（`art/`）。更新输入时在服务器同目录准备新版 ZIP，再用重命名替换。阿里云按发出的流量收费，因此工作流先比较校验值，平时使用 GitHub 缓存中的加密副本。仓库是公开的，任何人都能读取缓存，所以副本用部署 key 派生的密钥加密。发布服务的私钥位于 `/srv/chm/ci/signing.pem`，由服务器读取。

阿里云在更新前检查构建提交是否仍是 GitHub `main`，并保留原来的更新清单。在同一把发布锁下，先放入带版本号的 ZIP 和 EXE，再切换 `latest.json` 和需要更新的 `launcher.json`。公开下载的文件名永久对应同一份内容。工作流让服务器算出上线文件的校验值并核对，再确认公网地址可用，不重复下载。回退时在同一把锁下把 `/srv/chm/release-history/` 中的对应清单恢复到 `/srv/chm/public/chm/updates/v1/`。

## 对局服务器

[Deploy CHM match server](https://github.com/alanwangcot/civ5-hextech-mayhem/actions/workflows/deploy-match.yml) 在 `main` 更新后发布网站、对局服务和玩家的对局版本，也可手动运行。[ci_match.py](../tools/ci_match.py) 先运行服务器测试。对局 DLL、无界面主机或界面文件有变化时才重新构建，并用真实的游戏核心生成一张比赛地图、保存后重新读取。只改网站或对局脚本时沿用服务器上的对局版本，玩家无需下载。

`chm-publish` 只把发布包放进 `/srv/chm/ci/match`。随后由 root 的 `chm-match receive` 检查并安装，结果写入 `/srv/chm/ci/match-result`，工作流据此显示成功或失败。发布包只能包含一个服务器版本和最多两个玩家包。修改 `server/deploy/` 的版本会被拒绝，需按[服务器说明](../server/deploy/README.md)手动安装，因为这些文件以 root 身份运行。

更新时如有对局，服务器先在游戏聊天中通知并暂停，更新后等玩家重新连接再继续。对局和它的重开始终使用开始时的版本，新房间使用新版本。安装失败时自动恢复旧版本。服务器保留最近两个版本，以及未结束对局仍在使用的版本。

## dev 分支

新改动先合入 `dev`。[Deploy CHM dev](https://github.com/alanwangcot/civ5-hextech-mayhem/actions/workflows/deploy-dev.yml) 在 `dev` 更新后运行，也可从 `dev` 手动运行。它构建带开发面板的联机包，Build ID 为 `0.1.0-build{运行编号}-dev`，并额外运行开发面板的联机和界面验收。开发包和「文明海斗启动器开发版」发布到同一台服务器的 `/chm-dev/` 下：`/chm-dev/releases/`、`/chm-dev/updates/v1/` 和 `/chm-dev/v1/reports`。`main` 的正式版仍只走 `/chm/`。确认 `dev` 可以发布后，再将它合入 `main`。

从 Dev 47 起，开发渠道的签名 ZIP 包含两个独立根目录。常规更新只安装 `HextechMayhem`。开发版启动器可单独安装或更新 `GameObserver`。两者使用同一个工作流编号，观战核心从 BNW SDK 独立构建。发布前校验两个目录的版本号、DLL、界面挂载和加载顺序。构建输入还需包含原版 `Assets/UI/InGame/GenericWorldAnchor.xml`、`Expansion2.Civ5Pkg` 以及观战测试使用的原版界面脚本和 XML。

开发版启动器只安装开发包，正式版只安装正式包，两者都装进同一个 `Assets/DLC/HextechMayhem`。设置和下载分别保存在 `%LocalAppData%/HextechMayhem/LauncherDev` 和 `Launcher`，同一时间只能运行其中一个。开发版的诊断报告存放在 `/var/lib/chm-reports/dev`。

这些工作流共用 `chm-production` 环境和同一把部署 key。对局服务器安装新版本时，下载发布会等它完成。dev 工作流在发给 `publish.py` 的命令前加 `dev`，服务器据此选择开发渠道。每个渠道只接受自己的文件名，发布前还会核对对应分支在 GitHub 上的最新提交。

首次启用前在服务器和 GitHub 各做一次设置：

1. 服务器：建立 `/srv/chm/public/chm-dev/releases`、`/srv/chm/public/chm-dev/updates/v1` 和 `/srv/chm/release-history-dev`，属主和权限与 `/srv/chm/public/chm` 下的对应目录相同。把本仓库的 `publish.py`、`reports.py` 和 `chm.conf` 装到原位置，执行 `nginx -t` 后重载 nginx，并重启 `chm-reports`。
2. GitHub：在 `chm-production` 环境的部署分支中加入 `dev`。

第一次运行时 `/chm-dev/` 还没有清单，工作流会同时发布开发包和开发版启动器。之后提高 `launcher/Brand.cs` 的版本号时，两个渠道各自发布一次新版启动器。回退开发渠道时，使用 `/srv/chm/release-history-dev/` 中的清单。
