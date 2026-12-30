# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Use the mod's in-game draft callback with two independent background helpers."""
from concurrent.futures import ThreadPoolExecutor

from draft_live import DraftClient
from launcher_live import play
from online import arguments


def draft(games, receipt, report, outage):
    def views():
        return [g.send(f"duel view {i}") for i, g in enumerate(games)]

    def hands():
        return [g.send("duel view hand") for g in games]

    def collect(count):
        decisions = []
        for _ in range(count):
            entries = [receipt(i) for i in range(2)]
            n = len(report["decisions"]) + 1
            assert all(e["settled"] == n for e in entries) and entries[0]["command"] == entries[1]["command"]
            report["decisions"].append(dict(receipts=entries))
            decisions.append(entries[0]["command"])
        print("Applied", *decisions, flush=True)
        return decisions

    def actions(requests):
        # Each player's callback receives the exact hand that game displayed.
        before = views()
        ui = hands()
        expected = []
        inputs = {}
        for i, action in requests.items():
            hand = before[i]["player"]["draft"]
            if action == "move":
                choice = games[i].send("duel choices")[0]
                inputs[i] = "duel click {unit} {toX} {toY}".format(**choice)
                continue
            slot = 2 - i if action == "pick" else next(j for j, (_, used) in enumerate(hand["slots"], 1) if not used)
            inputs[i] = f"duel view hand {action} {slot}"
            expected.append(f"duel draft {i} {action} {hand['round']} {slot} {hand['revision']}")
        with ThreadPoolExecutor(2) as pool:
            futures = {i: pool.submit(games[i].send, text) for i, text in inputs.items()}
            for i, result in futures.items():
                value = result.result()
                if requests[i] == "move":
                    assert value["sent"] == 0 and value["order"][1] == i
                else:
                    assert value == dict(ui[i], pending=True, notice="")
        decisions = collect(len(requests))
        assert sorted(d for d in decisions if d.startswith("duel draft ")) == sorted(expected)
        current = views()
        now = hands()
        for i in (0, 1):
            action = requests.get(i)
            if action == "move":
                decision, = [d for d in decisions if d.startswith("duel steps ")]
                fields = list(map(int, decision.split()[3:]))
                assert fields[0] == i and len(fields) == 11
                unit = next(u for u in current[i]["player"]["units"] if u["id"] == fields[1])
                assert [unit["x"], unit["y"], unit["moves"]] == fields[5:8]
            if not action or action == "move":
                assert now[i] == ui[i]
                continue
            old, new = [state[i]["player"]["draft"] for state in (before, current)]
            cmd = 1171 if action == "pick" else 1172
            slot = int(inputs[i].split()[-1])
            event = [i, cmd, old["round"], slot, old["revision"], 0, True]
            assert now[i]["events"] == ui[i]["events"] + [event]
            assert not now[i]["pending"] and now[i]["sounds"] == ui[i]["sounds"] + 1
            assert new["revision"] == old["revision"] + 1
            if action == "pick":
                assert new["locked"] == old["slots"][slot-1][0]
            else:
                assert new["slots"][slot-1][1] and not new["locked"]
        report["clicks"].append(dict(before=before, inputs=inputs, after=current, ui=now))

    if outage == "draft":
        actions({1: "reroll"})
        assert all(len(rows) == 1 and rows[0]["joined"] == 1 for rows in report["recoveries"])
    else:
        actions({0: "reroll", 1: "reroll"})
    actions({0: "reroll", 1: "move"})
    actions({0: "move", 1: "reroll"})
    actions({0: "pick", 1: "pick"})
    first, second = views()
    assert first["picks"] == second["picks"]
    assert sorted(row[0] for row in first["picks"]) == [0, 1]


if __name__ == "__main__":
    play(arguments(__doc__), draft, DraftClient)
