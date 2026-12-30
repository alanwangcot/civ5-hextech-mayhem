#!/usr/bin/env python3
# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Count what the server sends to the internet, by purpose. Received data and the cloud's own network are free.

    traffic.py FILE --site PORT --game PORT

A timer runs this every five minutes. The kernel counts in a table of its own, which never stops a packet.
This adds the growth to today's numbers in FILE. GitHub's workflows and the administrator both use SSH, so
their connections are told apart by the account in sshd's log.
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import time

TABLE = "chm_traffic"
RULES = """table inet %(table)s
delete table inet %(table)s
table inet %(table)s {
    counter download { }
    counter game { }
    counter site { }
    counter rest { }
    set ssh { type ipv4_addr . inet_service; size 65535; flags dynamic,timeout; timeout 1h; counter; }
    chain sent {
        type filter hook output priority 300; policy accept;
        oifname "lo" return
        ip daddr { 10.0.0.0/8, 100.64.0.0/10, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16, 224.0.0.0/4 } return
        tcp sport 80 counter name "download" return
        tcp sport %(game)d counter name "game" return
        tcp sport %(site)d counter name "site" return
        tcp sport 22 update @ssh { ip daddr . tcp dport }
        counter name "rest"
    }
}
"""
LOGIN = re.compile(r"Accepted \S+ for chm-deploy from (\S+) port (\d+) ")
CHINA = timezone(timedelta(hours=8))


def grown(now, before):
    # The kernel forgets a quiet connection after an hour. If it comes back, it starts at zero.
    return now - before if now >= before else now


def parse(text):
    """The counters, and the bytes of every recent SSH connection."""
    counters, peers = {}, {}
    for entry in json.loads(text)["nftables"]:
        if "counter" in entry:
            counters[entry["counter"]["name"]] = entry["counter"]["bytes"]
        for item in entry.get("set", {}).get("elem", ()):
            address, port = item["elem"]["val"]["concat"]
            peers[f"{address} {port}"] = item["elem"]["counter"]["bytes"]
    return counters, peers


def add(state, counters, peers, workflows, now):
    """Add what was sent since the last time to the day it was sent on."""
    sent = {name: grown(value, state["counters"].get(name, 0)) for name, value in counters.items()}
    rest = sent.pop("rest")
    sent["workflow"] = min(rest, sum(grown(value, state["peers"].get(peer, 0)) for peer, value in peers.items() if peer in workflows))
    sent["other"] = rest - sent["workflow"]
    # A count just after midnight belongs to the day before.
    middle = (state["updated"] + now) / 2 if now - state["updated"] < 3600 else now
    day = state["days"].setdefault(datetime.fromtimestamp(middle, CHINA).date().isoformat(), {})
    for name, value in sent.items():
        day[name] = day.get(name, 0) + value
    state.update(counters=counters, peers=peers)


def nft(*command, **options):
    return subprocess.run(["nft", *command], text=True, capture_output=True, **options)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("--site", type=int, required=True)
    parser.add_argument("--game", type=int, required=True)
    args = parser.parse_args()
    now = int(time.time())
    boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    rules = RULES % dict(table=TABLE, site=args.site, game=args.game)
    state = json.loads(args.file.read_text(encoding="utf-8")) if args.file.exists() else dict(since=now, updated=now, days={})
    listed = nft("-j", "list", "table", "inet", TABLE)
    counting = listed.returncode == 0 and state.get("boot") == boot
    if counting:
        log = subprocess.run(["journalctl", "-u", "sshd", "--since", "-3 hours", "-g", "^Accepted ", "-o", "cat", "-q", "--no-pager"],
                             text=True, capture_output=True).stdout
        add(state, *parse(listed.stdout), {" ".join(login) for login in LOGIN.findall(log)}, now)
    if not counting or state["rules"] != rules:
        # After a start of the server, or with another port, the count begins at zero.
        loaded = nft("-f", "-", input=rules)
        if loaded.returncode:
            raise SystemExit(f"Nothing is counted: {loaded.stderr}")
        state.update(boot=boot, rules=rules, counters={}, peers={})
    state["updated"] = now
    draft = args.file.with_suffix(".partial")
    draft.write_text(json.dumps(state), encoding="utf-8")
    os.replace(draft, args.file)


if __name__ == "__main__":
    main()
