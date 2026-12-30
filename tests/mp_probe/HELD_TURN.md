# Held-turn control on two PCs

This developer test shows that one wrong gold holds a shared turn, and that the same two games continue once the repair arrives. **It has not been run on two retail PCs yet.** Use a new, disposable match, never a real one.

Both players use the normal player kit. The fault and the hold exist only in the test referee, `held_turn.py`. It sends one seat the ordinary treasury correction in reverse, then withholds the real correction. The server's own balance never changes. The operator controls it with one file on the host. No player message can trigger it, and neither the kit nor the normal server archive includes the script.

## Check the script on one PC

This short check uses the Windows host below on loopback, two SDK games and the test build of the network helper. It holds one gold on seat 1 through End Turn, releases it and expects both games to verify turn 1. It does not replace the session on two retail PCs.

```powershell
& .\tests\mp_probe\build_launcher.ps1
py -3.12 -B tests/mp_probe/held_turn_smoke.py --stage $stage
```

`$stage` is the directory printed by `fresh_stage.py --turn-limit 12`. The same stage can be used again.

## Prepare

1. Build one kit, and stage a short match from the same revision with `fresh_stage.py --turn-limit 12`. See [the two-PC handoff](TWO_PC.md#before-the-session).
2. On each PC, [install the kit](KIT.md#set-up-once) into a new folder such as `D:\CHM-Held-Turn`. This keeps the test reports apart from real games.
3. Start **one** of the hosts below. Both PCs must already reach its private address. Nothing here changes a firewall or opens a public port. If a PC cannot connect, stop.
4. Send each player only their own `.chmjoin` file.

### Linux host

[Extract the match](REMOTE.md#stage-one-match) into a new staging directory, including the Wine runtime. Copy `held_turn.py` next to `payload`, then run these as the administrator. Replace the example address.

```sh
install -m 644 held_turn.py payload/held_turn.py
python3 -B payload/held_turn.py prepare
python3 -B payload/host_match.py chm-mp-held-1 --listen 10.0.0.5 --port 45321 --minutes 120
journalctl -fu chm-mp-held-1 -o cat | tee held-turn.log
```

The match name must start with `chm-mp-held-`. Invitations are in `/var/lib/chm-mp-held-1`. In a second shell in the same directory, these commands hold and release seat 1.

```sh
touch payload/hold-seat1
rm payload/hold-seat1
```

### Windows host

Use the PC that built the stage. `$stage` is the directory printed by `fresh_stage.py`.

```powershell
py -3.12 -B tests/mp_probe/held_turn.py host --stage $stage --listen 10.0.0.5 --port 45321 | Tee-Object held-turn.log
```

It prints both invitation paths. In a second PowerShell window with the same `$stage`, these commands hold and release seat 1.

```powershell
New-Item "$stage\hold-seat1"
Remove-Item "$stage\hold-seat1"
```

## Run

B is the player in seat 1. To test the other PC, use `hold-seat0` and swap the roles. Leave both games open throughout.

| Step | Do this | Expect |
| --- | --- | --- |
| 1. Join | Both players join and reach the map. | Two different civilizations. |
| 2. Fault | Create the hold file. B makes one choice, such as a card reroll, then waits. | The log shows `sent extra gold`, then `withheld` with `client` 100 above `server`. B sees one extra gold. |
| 3. Idle repair | Delete the hold file. Nobody clicks. | `repair sent`, then `verified` with `closing` false. B's gold returns to normal. |
| 4. Fault again | Create the hold file. B makes another choice and waits for `withheld`. | As in step 2. |
| 5. Held turn | Both finish their orders and press End Turn once. | `withheld` repeats with `closing` true. The turn number stays the same on both PCs. |
| 6. Wait | Wait for at least five of those lines, about 15 seconds. Nobody clicks. | Neither game advances. |
| 7. Release | Delete the hold file. Nobody clicks. | `repair sent`, then `verified` with `closing` true. Both games open the next turn. |
| 8. Continue | Both give an order and end another turn, then play to the end. | Turns advance normally and both show the same winner. |

If `sent extra gold` does not appear within ten seconds, B makes another choice. Do not end the turn before `withheld` appears. If B quits during a hold, the reloaded game has the correct gold, so start again from step 2.

## Check the result

Run [the report comparison](TWO_PC.md#compare-the-reports) on this match's files. The test passes when all of these are true.

- The comparison exits with 0.
- B's seat shows at least `treasury 2`, one mid-turn repair and one recheck, with none pending.
- Both seats show one launch and `reconnects 0`.
- `held-turn.log` has at least five closing `withheld` lines on one turn and decision, followed by `repair sent` and `verified`.
- Both players confirm there was no reload and no extra click in steps 6 and 7.

Keep the log, reports and Build ID. Never collect the invitations.

## Clean up

On Linux, run `systemctl stop chm-mp-held-1`, then follow [Finish](REMOTE.md#finish). This match also keeps its journal in `/var/lib/private/chm-mp-held-1`. On Windows, press Enter in the host window, which deletes the match and its invitations. Delete any remaining hold file and the two test player folders. Do not reuse the converted payload for a normal match.

## Limits

- This covers one extra gold on one seat at a time. Other corrections have their own SDK tests.
- The referee introduces the fault on purpose. It does not reproduce a natural cause of divergence.
- The Windows host keeps nothing after it stops and does not restart a lost game core. Use Linux to combine this with a server restart.
- Timing on a Windows host that is also rendering a game is not representative.
