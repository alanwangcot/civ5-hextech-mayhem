#!/bin/sh
# Start one bounded, transient Linux test. Run from the private staging directory.
set -eu
unit=$1
shift
case "$unit" in
    *[!a-z0-9-]*) exit 2 ;;
    chm-mp-?*) ;;
    *) exit 2 ;;
esac
stage=$(pwd -P)/payload
test -f "$stage/coordinator.py"
test -f "$stage/Probe.Civ5Save"
minutes=35
case "${1:-}" in
    --saved)
        test "$#" = 1 && test -n "${CHM_INVITE_PORT:-}" && test "${CHM_TEST_OUTAGE:-0}" = 0 || exit 2
        minutes=${CHM_MATCH_MINUTES:-35}
        case "$minutes" in *[!0-9]*|0) exit 2 ;; esac
        set -- -p "StateDirectory=$unit" -p StateDirectoryMode=0700 ;;
    "") test "$#" = 0 || exit 2 ;;
    *) exit 2 ;;
esac
exec systemd-run --quiet --collect --service-type=exec --unit="$unit" \
    "$@" \
    -p DynamicUser=yes -p RuntimeDirectory="$unit" -p RuntimeDirectoryMode=0700 \
    -p PrivateNetwork=yes -p PrivateTmp=yes -p PrivateDevices=yes -p NoNewPrivileges=yes -p UMask=0077 \
    -p ProtectSystem=strict -p ProtectHome=yes -p ProtectControlGroups=yes -p ProtectKernelTunables=yes \
    -p 'InaccessiblePaths=-/srv/chm -/var/lib/chm-reports -/etc/nginx -/etc/ssh' \
    -p "BindReadOnlyPaths=$stage:/opt/chm-mp-probe" \
    -p CPUQuota=65% -p CPUQuotaPeriodSec=20ms -p CPUWeight=15 -p Nice=10 -p IOWeight=10 \
    -p TasksMax=120 -p MemoryHigh=400M -p MemoryMax=512M -p MemorySwapMax=0 \
    -p "RuntimeMaxSec=${minutes}min" -p TimeoutStopSec=12 \
    --setenv=HOME=/var/tmp/chm --setenv=WINEPREFIX=/var/tmp/chm/prefix --setenv=WINEARCH=wow64 \
    --setenv=WINEDEBUG=-all --setenv=WINEDLLOVERRIDES=mscoree,mshtml= --setenv=TMPDIR=/var/tmp \
    --setenv=CHM_TEST_OUTAGE="${CHM_TEST_OUTAGE:-0}" \
    --setenv=CHM_TEST_ROOM="${CHM_TEST_ROOM:-}" \
    --setenv=CHM_MATCH_RULES="${CHM_MATCH_RULES:-}" \
    --setenv=CHM_INVITE_PORT="${CHM_INVITE_PORT:-}" \
    --setenv=CHM_INVITE_HOST="${CHM_INVITE_HOST:-localhost}" \
    --setenv=CHM_TEST_STALL="${CHM_TEST_STALL:-0}" \
    --setenv=PATH=/opt/chm-mp-probe/opt/wine-stable/bin:/usr/local/bin:/usr/bin:/bin \
    --setenv=LD_LIBRARY_PATH=/opt/chm-mp-probe \
    /bin/sh -ec '
        test ! -r /srv/chm && test ! -r /var/lib/chm-reports || exit 1
        mkdir -p "$HOME"
        cd "$HOME"
        if [ -n "${STATE_DIRECTORY:-}" ]; then export CHM_MATCH_DATA="$STATE_DIRECTORY"; fi
        wineboot --init >boot.log 2>&1 || { tail -8 boot.log; exit 1; }
        if [ "$CHM_TEST_OUTAGE" = restore ]; then
            cp /opt/chm-mp-probe/handoff.sqlite "$RUNTIME_DIRECTORY/duel.sqlite"
            chmod 600 "$RUNTIME_DIRECTORY/duel.sqlite"
            unset CHM_TEST_OUTAGE
        elif [ "$CHM_TEST_OUTAGE" != 0 ] && [ "$CHM_TEST_OUTAGE" != worker ]; then
            # Exit after an accepted command, before its reply. Restart once.
            fault=$CHM_TEST_OUTAGE
            if [ "$fault" = handoff ]; then fault=1; fi
            CHM_TEST_OUTAGE=$fault python3 -B -u /opt/chm-mp-probe/coordinator.py && exit 0
            code=$?
            [ "$code" = 70 ] || exit "$code"
            if [ "$CHM_TEST_OUTAGE" = handoff ]; then
                # No writer remains. Give the operator time to copy the committed log.
                touch "$RUNTIME_DIRECTORY/handoff-ready"
                exec sleep 120
            fi
            unset CHM_TEST_OUTAGE
        fi
        if [ -n "$CHM_TEST_ROOM" ] || [ -n "${CHM_MATCH_DATA:-}" ]; then
            # A lost core or coordinator closes both streams. Reuse this
            # private unit, journal and invitations, with a bounded retry count.
            for attempt in 1 2; do
                python3 -B -u /opt/chm-mp-probe/coordinator.py && exit 0
                code=$?
                echo "Dedicated coordinator stopped ($code), recovery $attempt"
                unset CHM_TEST_OUTAGE
            done
        fi
        exec python3 -B -u /opt/chm-mp-probe/coordinator.py'
