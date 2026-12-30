# Putting the match website on the server

Written for the server's owner. Every command runs as root on the server unless it says **PC**. Each one can be repeated safely. `SERVER` is the server's address and `NAME` is the release name.

## What the server gets

| Part | Account | Can be reached |
|---|---|---|
| Website | `chm-site` | from the internet, through nginx, on port 8080 |
| Matches (one at a time) | `chm-match` | from the internet, on port 26900 only |
| Admin panel | `chm-panel` | only through SSH, with a key made just for it |
| Nightly database copy | temporary | not at all |
| Traffic counter, every five minutes | temporary | not at all |

- The three accounts have no password and cannot read SSH keys, the update service or each other's private files. The website and the panel can read running matches for the live map, but not change them. The website and the matches run in a closed network of their own. They cannot connect out, or reach the panel or the update service.
- Matches may use at most 768 MB of memory and one and a half processor cores. If memory runs out, the match stops first, never the update service.
- The update service (`chm-launcher.conf`, `/srv/chm`, `chm-reports`, `chm-publish`, `chm-deploy`) is not changed. `install` only adds the folders `match` and `match-result` in `/srv/chm/ci` for releases from GitHub. The script compares it before and after every change and undoes the change if anything differs.
- The traffic counter adds a table named `chm_traffic` to the kernel's packet filter. It counts what is sent to the internet by purpose and never stops a packet. It needs `nft`. Without it only the costs in the panel are missing. The price is `PRICE` in `server/web/panel_server.py`, the numbers are in `/var/lib/private/chm-traffic`.
- Passwords travel without encryption, because the site has no HTTPS yet. Tell players to use a password they use nowhere else.

## First time

1. **Open two ports.** In the Alibaba Cloud console, open the server's security group and allow TCP 8080 and TCP 26900 from anywhere. Do not add 8090 or 8091.
   *Undo:* delete the two rules.

2. **Copy the release to the server and look at it.**
   ```
   scp chm-match-NAME.tar.gz root@SERVER:/root/        (PC)
   tar xzf chm-match-NAME.tar.gz && cd chm-match-NAME
   bash deploy/chm-match check
   ```
   `check` only reads. It says what is missing.

3. **Fill in the settings.**
   ```
   bash deploy/chm-match install
   nano /etc/chm-match/settings
   ```
   The first `install` only writes the settings file. Set `HOST=` to the server's public address.
   *Undo:* delete that file.

4. **Install.**
   ```
   bash deploy/chm-match install
   bash deploy/chm-match wine
   bash deploy/chm-match install
   ```
   The first command adds the accounts and copies the release to `/opt/chm-match`. The second downloads Wine 11 (225 MB) from winehq.org and debian.org, checks it and unpacks it into `/opt/chm-match` (1.4 GB). It is not installed system-wide. If the server cannot reach those sites, the command names the four files. Put them in `/opt/chm-match/downloads` and repeat it. It then starts Wine once under the same limits a match gets, which takes about a minute and another 1.4 GB. The third command starts everything.
   If anything fails, the script puts the old state back and says why.
   *Undo:* `chm-match remove`.

5. **Make the key for the panel.** Copy the folder `server/deploy/windows` to the PC and double-click **CHM Panel**. It asks for the server address, makes the key and shows two commands to run once with your normal access:
   ```
   scp "%USERPROFILE%\.ssh\chm-panel.pub" root@SERVER:/root/chm-panel.pub        (PC)
   ssh root@SERVER chm-match key /root/chm-panel.pub                             (PC)
   ```
   The window shows them with your own paths. The key can open the panel and nothing else: no commands, no files, no other port. Your other keys keep working as before.
   *Undo:* `chm-match key none`.

6. **Double-click CHM Panel again.** The panel opens in the browser. Keep the black window open while you use it. Closing it closes the connection.

7. **Offer the match build to players' launchers.**
   ```
   scp CHM-Match-BUILD.zip root@SERVER:/root/        (PC)
   chm-match publish-game /root/CHM-Match-BUILD.zip
   ```
   This adds two new files to `/srv/chm/public/chm/releases`, signed with the key the update service already uses. The current version for everyone else (`latest.json`) stays the same.
   *Undo:* `mv /srv/chm/public/chm/releases/CHM-Match-BUILD.* /root/`

`chm-match status` shows whether all parts are running, the memory they use, free disk space and the newest database copy.

## Later

| To do this | Run |
|---|---|
| Update | Steps 2, `install` and 7 with the new files. The database is copied first |
| Go back to the release before | `chm-match rollback` |
| Update during a match | add `--interrupt`. The match stops for about a minute and continues on the version it began with |
| Update from GitHub | Nothing. The workflow for `main` does it, see [DEPLOY.md](../../packaging/DEPLOY.md). It asks for an update by hand when this folder has changed |
| Copy the database now | `chm-match backup NAME` |
| List the copies / put one back | `chm-match restore` / `chm-match restore NAME` |
| Keep a copy on the PC | `scp root@SERVER:/var/lib/chm-backup/day-01.db .` (PC) |
| Read the logs | `journalctl --namespace=chm -n 100` |
| Turn everything off | `chm-match remove` |

- A match and its remakes stay on their own version, so that version's folder must stay while the match is unfinished. `receive`, which the workflow starts, removes the other old ones.
- A copy is made every night and kept for a month. Another is made before every update.
- Logs are limited to 100 MB and 30 days. The website does not log visitors' addresses.
- `remove` turns the services off and takes the nginx, SSH and systemd files out again. It keeps accounts, results and copies, and prints where they are.
- Restoring puts back everything from that day. Results and accounts made later are gone, but the replaced database is kept in `/opt/chm-match/history`.

## The website's address

The default is `http://SERVER:8080/`. Port 80 on the bare address belongs to the update service, which every launcher uses. With a domain name of its own the site can use port 80: set `SITE_PORT=80` and `SITE_NAME=` to that name, then run `install`. A domain on a server in mainland China usually needs an ICP filing first.

The launcher contains the website's address, so decide this before you give players a new launcher.

## Making the files

```
python tests/mp_probe/fresh_stage.py ...            the server's game package, see tests/mp_probe/REMOTE.md
python server/web/build_art.py ...                  the pictures
python server/deploy/bundle.py --game game.tar.gz --art FOLDER
python tools/match_package.py --game "CIV V FOLDER"
python tools/match_package.py --game "CIV V FOLDER" --build build/mp-bnw
```

One server package plays both CHM and plain Brave New World. `bundle.py` prints the build of each and says so if the plain one is missing. Build it with `tools/build.py --mp-bnw` before `fresh_stage.py`. Players need one `CHM-Match-….zip` for each game, so do step 7 for both.

The new launcher, in one PowerShell line. `-From` is any launcher you already have. The build takes the update address and public key from it and downloads the current mod package for the encyclopedia:

```
powershell -ExecutionPolicy Bypass -File tools\launcher.ps1 build -From "文明海斗启动器.exe" -Site http://SERVER:8080/
```

It writes `dist\文明海斗启动器-0.5.0.exe` and publishes nothing. Players receive it only when it is uploaded, or when GitHub builds `main`. GitHub needs the repository variable `CHM_SITE` for that.

These packages hold game files. Keep them private. Only `CHM-Match-….zip` is meant for players, and their launcher fetches it.
