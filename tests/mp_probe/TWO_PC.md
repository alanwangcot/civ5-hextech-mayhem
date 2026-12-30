# Two-PC handoff

This is the remaining proof with two real players. It needs two Windows PCs, each with its own Steam account and licensed copy of Brave New World. The private Linux server owns the game. Neither player hosts.

**Status on 29 December 2026: pending.** No second licensed PC is available, and nothing below has been run on two retail PCs.

The candidate for this session is build `0.1.0-376cdd306c41-mp-probe`. Two local SDK games finished a 12-turn match on it against the isolated Aliyun worker, and the player ZIP passed the offline installer comparison. It has not been played in a rendered game. See [the candidate checks](../../design/multiplayer.md#candidate-checks) and [open gaps](../../design/multiplayer.md#open-gaps) before the session. The estimate of about 85% ready for this private trial is an engineering judgment and not release approval.

## Before the session

**Operator**

- [ ] Confirm both PCs already reach the server's private address. If they do not, stop. This handoff does not open ports or change a firewall.
- [ ] Use `CHM-Player-0.1.0-376cdd306c41-mp-probe.zip` and stage a new match from the same revision and Build ID. The worker from the last trial is stopped and its invitations have expired. If the code changes first, build a new ZIP. See [the player kit](PLAYER.md#prepare-a-second-players-kit) and [private staging](REMOTE.md#stage-one-match). An older staged payload does not have the seat release described below.
- [ ] For the first session use a short game.

  ```powershell
  py -3.12 -B tests/mp_probe/fresh_stage.py --work $work --game $game --turn-limit 12
  ```

- [ ] Start it on Linux from the staging directory. Replace the example address with the server's IP on the existing private network.

  ```sh
  python3 -B payload/host_match.py chm-mp-two-pc --listen 10.0.0.5 --port 45321
  ```

- [ ] Send each player the ZIP and, separately, only their own `.chmjoin` file from `/var/lib/chm-mp-two-pc`.

**Each player**

- [ ] Follow [the setup guide](KIT.md#set-up-once). Check that the Windows date and time are correct.
- [ ] Compare `game\Assets\DLC\HextechMayhem\build-id.txt` in the two player folders. They must match.

## The session

Call the players A and B. Note the turn and UTC time of each step.

| Step | Do this | Expect |
| --- | --- | --- |
| 1. Join | Start Steam and run `CHM-Play.exe`. Open your own invitation, then choose **Multiplayer → Join CHM Server**. | Both reach the map as different civilizations. |
| 2. Play | Pick cards, found cities, move and end two turns. | Both games open each turn together. |
| 3. Outage | Disconnect B's network for about a minute. Leave Civ V open on both PCs. A keeps playing. | B catches up in the same game with no reload. A is not interrupted. |
| 4. B returns | B quits to the desktop **before** ending the turn, then opens the same invitation. | B loads the current position. A's game stays open. |
| 5. A returns | Repeat step 4 with A. | The result is the same. Neither player is the host. |
| 6. Lost at the menu | B quits again and opens the invitation. At the Civ V main menu, before joining, disconnect B's network and close Civ V and the launcher. Reconnect and reopen the invitation. | B may be told the seat is still connected. It is available again within three minutes. |
| 7. Server restart | Leave both games open. The operator runs `systemctl stop chm-mp-two-pc`, then repeats the exact start command. | Both games reconnect without a reload. |
| 8. Finish | Play to the end, then exit Civ V. | Both show the same winner. |

After this passes, repeat with a new match name and without `--turn-limit` for the normal-length game. Include one outage and one return. Use Route To, Shift-queued moves, worker automation, auto-explore and a resource trade when the game allows. This longer game is also the first check of clock adjustment on two independent PCs, so note any late or lost contested clicks. Before that game, use a newer kit to [refresh one existing player](KIT.md#update-this-player) if an update is available. Both players and the new match need the new Build ID. A running match cannot change builds.

## Compare the reports

Copy only this match's `.jsonl` files from each player's `profile\MatchReports`. Every launch makes a new file, so a player who returned has several. Keep each player's files in a separate folder under `match-reports`. Pass all of them in one command, in any order. Each file starts with the server's `match` ID. It stays the same when a player returns or the operator restarts a saved match. The tool refuses files from different matches and lists the ID of each one.

```powershell
py -3.12 -B tests/mp_probe/compare_reports.py (Get-ChildItem .\match-reports -Recurse -Filter *.jsonl).FullName
$LASTEXITCODE
```

| Exit code | Meaning |
| --- | --- |
| 0 | Every closing check and the final result match. This is the pass. |
| 1 | The games disagree. Keep the files and note the first different turn it prints. |
| 2 | Evidence is missing or invalid. Check for a missing launch, another match's file or a report from an older kit without a match ID. An eliminated player also has no shared result. |

For B, also check that `reconnects` is at least 1. That is the outage in step 3 or the restart in step 7. `joined` can be lower than the number of launches because step 6 closes one before joining. `None pending` means no recheck was left open.

Keep the output, the reports, the Build ID and the noted times. Never collect the invitations.

## If something goes wrong

| Problem | What to do |
| --- | --- |
| The connection drops | Keep Civ V open. The helper keeps trying. |
| The launcher says to exit | Exit Civ V and reopen the same invitation. |
| The seat is still connected | Close any other copy. If there is none, wait up to three minutes and try again. |
| Refresh says the last session did not close cleanly | Open an invitation in `CHM-Play.exe` once, close Civ V, then refresh. |
| The session limit is reached (four hours by default) | The operator repeats the start command. Both games can stay open. |

## What this does not prove

- The match ID catches files mixed up by accident. Reports are plain, unsigned text and do not prove who played.
- A matching report covers the turn checks and result. It does not cover every action or how the game looked. Ask both players about reloads, lost clicks and refused orders.
- The player kit cannot inject a fault. The [held-turn control](HELD_TURN.md) passed with two SDK games. The same control on two retail PCs is a separate test and stays open, even if this session records a natural correction.
- The menu seat release in step 6 passed on loopback without Civ V. Replacing a seat after a server restart passed with SDK games. Neither result proves the retail steps.
- A saved match's certificate lasts 30 days. Start a new match after that.
- Results apply to two players on the tested build and map settings.
