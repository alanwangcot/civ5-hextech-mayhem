# 自动发布

GitHub 的 [Deploy CHM](https://github.com/alanwangcot/civ5-hextech-mayhem/actions/workflows/deploy.yml) 在 `main` 更新后运行，也可从 `main` 手动运行。Windows 构建机检出该次提交，运行 Win32 联机及 Lua 验收，构建普通联机 ZIP。联机 Build ID 由工作流运行编号加 35 得出，跳过的运行会留下版本号空档。需要发布新版启动器时，在同一次提交中提高 `launcher/Brand.cs` 的版本号。

GitHub 的 `chm-production` 环境仅允许 `main` 使用。其 `CHM_DEPLOY_KEY` 对应阿里云服务器上 `chm-deploy` 的专用 SSH key。服务器将此 key 限定到 [publish.py](../launcher/server/publish.py) 的发布命令。环境变量 `CHM_DEPLOY_HOST` 和 `CHM_DEPLOY_HOST_KEY` 分别填公网主机名和经管理员核对的完整 `known_hosts` 记录。

阿里云的 `/srv/chm/ci/inputs.zip` 保存现有 VC9/Windows SDK（`toolchain/`）、Firaxis SDK（`sdk/`）、构建和联机验收所需的 BNW 安装文件（`game/`）、三种已准备好的揭晓音效（`sounds/`）及启动器公钥（`public-key.xml`）。更新输入时在服务器同目录准备新版 ZIP，再用重命名替换。发布服务的私钥位于 `/srv/chm/ci/signing.pem`，由服务器读取。

阿里云在更新前检查构建提交是否仍是 GitHub `main`，并保留原来的更新清单。在同一把发布锁下，先放入带版本号的 ZIP 和 EXE，再切换 `latest.json` 和需要更新的 `launcher.json`。公开下载的文件名永久对应同一份内容。工作流通过公网下载并核对上线文件。回退时在同一把锁下把 `/srv/chm/release-history/` 中的对应清单恢复到 `/srv/chm/public/chm/updates/v1/`。
