# 自动发布

GitHub 的 [Deploy CHM](https://github.com/alanwangcot/civ5-hextech-mayhem/actions/workflows/deploy.yml) 在 `main` 更新后运行，也可从 `main` 手动运行。Windows 构建机检出该次提交，运行 Win32 联机及 Lua 验收，构建普通联机 ZIP。联机 Build ID 由工作流运行编号加 35 得出，跳过的运行会留下版本号空档。需要发布新版启动器时，在同一次提交中提高 `launcher/Brand.cs` 的版本号。

GitHub 的 `chm-production` 环境仅允许 `main` 和 `dev` 使用。其 `CHM_DEPLOY_KEY` 对应阿里云服务器上 `chm-deploy` 的专用 SSH key。服务器将此 key 限定到 [publish.py](../launcher/server/publish.py) 的发布命令。环境变量 `CHM_DEPLOY_HOST` 和 `CHM_DEPLOY_HOST_KEY` 分别填公网主机名和经管理员核对的完整 `known_hosts` 记录。

阿里云的 `/srv/chm/ci/inputs.zip` 保存现有 VC9/Windows SDK（`toolchain/`）、Firaxis SDK（`sdk/`）、构建和联机验收所需的 BNW 安装文件（`game/`）、三种已准备好的揭晓音效（`sounds/`）及启动器公钥（`public-key.xml`）。更新输入时在服务器同目录准备新版 ZIP，再用重命名替换。发布服务的私钥位于 `/srv/chm/ci/signing.pem`，由服务器读取。

阿里云在更新前检查构建提交是否仍是 GitHub `main`，并保留原来的更新清单。在同一把发布锁下，先放入带版本号的 ZIP 和 EXE，再切换 `latest.json` 和需要更新的 `launcher.json`。公开下载的文件名永久对应同一份内容。工作流通过公网下载并核对上线文件。回退时在同一把锁下把 `/srv/chm/release-history/` 中的对应清单恢复到 `/srv/chm/public/chm/updates/v1/`。

## dev 分支

新改动先合入 `dev`。[Deploy CHM dev](https://github.com/alanwangcot/civ5-hextech-mayhem/actions/workflows/deploy-dev.yml) 在 `dev` 更新后运行，也可从 `dev` 手动运行。它构建带开发面板的联机包，Build ID 为 `0.1.0-build{运行编号}-dev`，并额外运行开发面板的联机和界面验收。开发包和「文明海斗启动器开发版」发布到同一台服务器的 `/chm-dev/` 下：`/chm-dev/releases/`、`/chm-dev/updates/v1/` 和 `/chm-dev/v1/reports`。`main` 的正式版仍只走 `/chm/`。确认 `dev` 可以发布后，再将它合入 `main`。

从 Dev 47 起，开发渠道的签名 ZIP 包含两个独立根目录。常规更新只安装 `HextechMayhem`。开发版启动器可单独安装或更新 `GameObserver`。两者使用同一个工作流编号，观战核心从 BNW SDK 独立构建。发布前校验两个目录的版本号、DLL、界面挂载和加载顺序。构建输入还需包含原版 `Assets/UI/InGame/GenericWorldAnchor.xml`、`Expansion2.Civ5Pkg` 以及观战测试使用的原版界面脚本和 XML。

开发版启动器只安装开发包，正式版只安装正式包，两者都装进同一个 `Assets/DLC/HextechMayhem`。设置和下载分别保存在 `%LocalAppData%/HextechMayhem/LauncherDev` 和 `Launcher`，同一时间只能运行其中一个。开发版的诊断报告存放在 `/var/lib/chm-reports/dev`。

两个工作流共用 `chm-production` 环境和同一把部署 key。dev 工作流在发给 `publish.py` 的命令前加 `dev`，服务器据此选择开发渠道。每个渠道只接受自己的文件名，发布前还会核对对应分支在 GitHub 上的最新提交。

首次启用前在服务器和 GitHub 各做一次设置：

1. 服务器：建立 `/srv/chm/public/chm-dev/releases`、`/srv/chm/public/chm-dev/updates/v1` 和 `/srv/chm/release-history-dev`，属主和权限与 `/srv/chm/public/chm` 下的对应目录相同。把本仓库的 `publish.py`、`reports.py` 和 `chm.conf` 装到原位置，执行 `nginx -t` 后重载 nginx，并重启 `chm-reports`。
2. GitHub：在 `chm-production` 环境的部署分支中加入 `dev`。

第一次运行时 `/chm-dev/` 还没有清单，工作流会同时发布开发包和开发版启动器。之后提高 `launcher/Brand.cs` 的版本号时，两个渠道各自发布一次新版启动器。回退开发渠道时，使用 `/srv/chm/release-history-dev/` 中的清单。
