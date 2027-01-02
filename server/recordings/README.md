# Recording backups

The **对局录像备份** switch in the SSH administrator panel starts off. The database still uses the existing 04:30 `chm-backup.timer` and its pre-release copies. Nothing in this directory is enabled by the normal match installer.

## Set up the data drive later

Mount a separate filesystem at `/mnt/chm-data` and make its mount persistent across boots. Use a root-owned mount point. To use another location, replace both occurrences of `/mnt/chm-data` in the service file and use that path below. The operator chooses the destination. The web form cannot change it.

After the release containing the worker is installed, run these commands on the server as root, only once the volume is available.

```sh
set -e
cd /opt/chm-match/current/server/recordings
mountpoint -q /mnt/chm-data
test "$(stat -c %d /mnt/chm-data)" != "$(stat -c %d /)"
install -d -m 0700 -o chm-panel -g chm-panel /mnt/chm-data/chm-recordings
runuser -u chm-panel -- mkdir -p -m 0700 /var/lib/chm-panel/private/recordings
install -m 0644 chm-recordings.service chm-recordings.timer /etc/systemd/system/
systemctl daemon-reload
systemctl start chm-recordings.service
```

The first run checks the drive and updates the panel. Refresh the panel and check the location and available space. Start the schedule with `systemctl enable --now chm-recordings.timer`. Tick **每日备份录像** and save to start archiving. The optional timer runs daily between 04:50 and 05:00 server time. Run `systemctl start chm-recordings.service` for an immediate backup. The panel shows the last 30 reports and warns after 36 hours without a report. Inspect errors with `journalctl --namespace=chm -u chm-recordings.service`.

To pause archives, clear the checkbox and save. This takes effect on the next run. To stop even the disk check, run `systemctl disable --now chm-recordings.timer`. Leave the database timer running.

## Contents and retention

Each numbered match folder has one private ZIP. It contains the opening save, baseline, game settings and civilizations, a consistent SQLite snapshot with the recorded orders and checkpoint, and the available spectator and map logs. Missing logs and the game's rolling map history limit what can be reconstructed. Active logs are copied up to their measured lengths. A later run refreshes changed files and records the final game once it ends. The worker omits connection settings, tickets, keys, certificates and diagnostic logs.

Every ZIP is checked before replacement and read back on subsequent runs. The worker checks both the mount point and the device before using the archive directory. If the drive is missing, it reports a failure and writes no archive. Each run keeps the previous archive until its replacement has passed verification.

By default the worker retains finished games indefinitely and reserves 1 GiB of free space. A nonzero day count expires finished archives by the time of the final match report. A nonzero GiB limit stops new writes at the chosen capacity. Retention applies only to the backup disk. The worker never prunes the original recordings. A second disk on the same server still shares the risk of losing the server.

## Verify and recover a recording

On the operator's machine or in a private staging directory, use a fresh output path for each restore. Replace `42` with the match number.

```sh
worker=/opt/chm-match/current/server/web/recording_backups.py
archive=/mnt/chm-data/chm-recordings/42.zip
python3 -B "$worker" verify "$archive"
python3 -B "$worker" restore "$archive" /root/recording-42
```

The restore command extracts the verified recording into a new private folder. It does not alter the match service or the website database. The journal identifies the original game build. Keep that build separately for replay. The recording contains hidden information and should stay private.
