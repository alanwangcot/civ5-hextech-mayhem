# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The website's scores against the scorekeeper's own JavaScript.

    python3 -B tests/test_scoring.py [EXPORT.json]
"""
import json
from pathlib import Path
from random import Random
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server/web"))
from scoring import BadRecord, odds, replay

NODE = """
const S = require(process.argv[1]);
const lines = require("fs").readFileSync(0, "utf8").trim().split("\\n").map(JSON.parse);
for (const data of lines) console.log(JSON.stringify(S.replay(data)));
"""
KEYS = ("id", "name", "host", "removed", "score", "wins", "losses", "played", "teamWins", "duels", "teamPlayed",
        "rank", "prize", "lastDelta")


def javascript(cases):
    done = subprocess.run([shutil.which("node"), "-e", NODE, ROOT / "tools/scorekeeper/scoring.js"], check=True,
                          input="\n".join(json.dumps(c) for c in cases).encode(), stdout=subprocess.PIPE)
    return [json.loads(line) for line in done.stdout.splitlines()]


def compare(test, data, expected):
    actual = replay(data)
    for group in ("rows", "removed"):
        test.assertEqual([{k: row[k] for k in KEYS} for row in actual[group]],
                         [{k: row[k] for k in KEYS} for row in expected[group]])
    for a, b in zip(actual["games"], expected["games"], strict=True):
        test.assertEqual((a["id"], a["time"], a["winner"]), (b["id"], b["time"], b["winner"]))
        for side in ("left", "right"):
            test.assertEqual([[p[k] for k in ("id", "before", "delta", "after")] for p in a[side]],
                             [[p[k] for k in ("id", "before", "delta", "after")] for p in b[side]])
    return actual


def tournament(random):
    players = [dict(id=f"p{i}", name=f"P{i}", host=random.random() < .1, removed=random.random() < .1)
               for i in range(random.randint(8, 16))]
    ids = [p["id"] for p in players]
    clock = lambda: f"2026-12-{random.randint(26, 28):02}T{random.choice((11, 11, 20)):02}:{random.randint(26, 32):02}"
    matches = []
    for n in range(random.randint(0, 60)):
        size = random.randint(1, 4)
        chosen = random.sample(ids, size * 2)
        # A few strong players make large gaps, where the limits apply.
        winner = "left" if min(chosen[:size]) < min(chosen[size:]) or random.random() < .2 else "right"
        matches.append(dict(id=str(n), time=clock(), winner=winner, left=chosen[:size], right=chosen[size:]))
    resets = [dict(playerId=random.choice(ids), time=clock(), after=random.randint(0, len(matches)))
              for _ in range(random.randint(0, 6))]
    return dict(players=players, matches=matches, resets=resets)


@unittest.skipUnless(shutil.which("node"), "Node.js runs the original rules")
class SameScores(unittest.TestCase):
    def test_random_tournaments(self):
        cases = [tournament(Random(seed)) for seed in range(3000)]
        for case, expected in zip(cases, javascript(cases), strict=True):
            compare(self, case, expected)


class Changes(unittest.TestCase):
    """The administrator's score changes, which only the website has."""

    @staticmethod
    def play(changes=(), resets=(), matches=2):
        return replay(dict(players=[dict(id=i, name=i, host=False) for i in "AB"], resets=list(resets), changes=[
            dict(dict(id=n, playerId="A", reason="", at=n), **c) for n, c in enumerate(changes)],
            matches=[dict(id=str(n), time=f"2026-12-28T20:0{n}", winner="left", left=["A"], right=["B"]) for n in range(matches)]))

    def scores(self, *args, **more):
        return {row["id"]: row["score"] for row in self.play(*args, **more)["rows"]}

    def test_later_matches_use_the_new_score(self):
        self.assertEqual(self.scores(), dict(A=1019, B=981))
        middle = dict(time="2026-12-28T20:00", after=1, amount=200)
        # The second win now starts from 1210 against 990 and is worth nothing.
        self.assertEqual(self.scores([middle]), dict(A=1210, B=990))
        result = self.play([middle])
        self.assertEqual(result["changes"], [dict(id=0, player="A", time="2026-12-28T20:00", amount=200, reason="", before=1010, after=1210, games=1)])
        self.assertEqual(result["games"][1]["left"], [dict(id="A", before=1210, delta=0, after=1210)])
        last = dict(time="2026-12-28T20:01", after=2, amount=-30.5)
        self.assertEqual(self.scores([last]), dict(A=988.5, B=981))
        self.assertEqual((result["rows"][0]["wins"], result["rows"][0]["played"]), (2, 2), "Only the score changes")

    def test_minimum_and_reset(self):
        # Points taken by hand stop at the minimum too. The change shows what it really took.
        low = dict(playerId="B", time="2026-12-28T19:00", after=0, amount=-100)
        result = self.play([low])
        self.assertEqual({row["id"]: row["score"] for row in result["rows"]}["B"], 950)
        self.assertEqual([(c["amount"], c["before"], c["after"]) for c in result["changes"]], [(-50, 1000, 950)])
        self.assertEqual([g["right"][0]["delta"] for g in result["games"]], [0, 0])
        reset = dict(playerId="A", time="2026-12-28T20:01", after=2)
        change = dict(time="2026-12-28T20:01", after=2, amount=50)
        # Both within one minute: the exact time decides.
        self.assertEqual(self.scores([dict(change, at=5)], [dict(reset, at=9)])["A"], 1000)
        self.assertEqual(self.scores([dict(change, at=9)], [dict(reset, at=5)])["A"], 1050)

    def test_bad_changes(self):
        good = dict(time="2026-12-28T20:00", after=1, amount=1)
        for wrong in (dict(amount=float("nan")), dict(amount=float("inf")), dict(playerId="C"), dict(after=3), dict(time="now")):
            with self.assertRaises(BadRecord, msg=wrong):
                self.play([dict(good, **wrong)])


class Rules(unittest.TestCase):
    def test_published_examples(self):
        self.assertEqual(odds([1300, 1100], [1200, 1200])[0], ([15, 25], [-20, -20]))
        self.assertEqual(odds([1065, 1135], [1100, 1100])[1][0], [-18.3, -21.8])
        self.assertEqual(odds([955.3], [950])[1], ([-5.3], [10.3]))

    def test_bad_records(self):
        good = dict(players=[dict(id=i, name=i, host=False) for i in "AB"],
                    matches=[dict(id="1", time="2026-12-28T20:00", winner="left", left=["A"], right=["B"])])
        self.assertEqual(replay(good)["rows"][0]["score"], 1010)
        for change in (dict(time="2026-13-28T20:00"), dict(time="2026-12-28T20:0"), dict(winner="A"), dict(left=["C"]),
                       dict(left=["B"]), dict(left=["A", "B"]), dict(id="")):
            with self.assertRaises(BadRecord, msg=change):
                replay(dict(good, matches=[dict(good["matches"][0], **change)]))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1].endswith(".json"):
        data = json.loads(Path(sys.argv.pop(1)).read_text(encoding="utf-8"))
        result = compare(unittest.TestCase(), data, javascript([data])[0])
        for row in result["rows"] + result["removed"]:
            print(row["rank"] or "-", row["name"], row["score"], f"{row['wins']}-{row['losses']}", row["prize"], sep="\t")
        print("Both versions agree on every player and match")
    unittest.main()
