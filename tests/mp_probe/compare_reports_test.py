# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Check that paired reports must come from one match. No game or server needed."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from compare_reports import compare

MATCH, OTHER = "a" * 32, "b" * 32


class CompareReports(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(prefix="chm-reports-")
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def report(self, seat, match=MATCH, *, launch=0, closes=((0, 4), (1, 9)), finished=True):
        header = dict(build="test-mp-probe", seat=seat, turn=closes[0][0], next=1,
                      utc=f"2026-12-29T0{launch}:00:00.0000000Z")
        if match is not None:
            header["match"] = match
        rows = [header, dict(joined=0)]
        rows += [dict(verified=turn, settled=decision, closing=True, correction=None) for turn, decision in closes]
        if finished:
            rows.append(dict(finished=dict(team=1, victory=0), settled=12))
        rows.append(dict(exit=0))
        path = self.folder / f"{len(list(self.folder.iterdir()))}.jsonl"
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        return path

    def compare(self, *paths):
        with redirect_stdout(io.StringIO()):
            return compare(paths)

    def test_same_match_with_a_return(self):
        # Pass the later launch first. A return or server restart keeps the match ID.
        returned = self.report(1, launch=1, closes=((1, 9),))
        first = self.report(1, closes=((0, 4),), finished=False)
        self.assertEqual(self.compare(returned, self.report(0), first), 0)

    def test_disagreement_in_one_match(self):
        self.assertEqual(self.compare(self.report(0), self.report(1, closes=((0, 4), (1, 8)))), 1)

    def test_unrelated_games_that_look_identical(self):
        mine, theirs = self.report(0), self.report(1, OTHER)
        with self.assertRaisesRegex(ValueError, "different matches") as refused:
            self.compare(mine, theirs)
        for text in (MATCH, OTHER, str(mine), str(theirs)):
            self.assertIn(text, str(refused.exception))

    def test_stray_launch_from_another_match(self):
        stray = self.report(1, OTHER, closes=((0, 4),), finished=False)
        with self.assertRaisesRegex(ValueError, "different matches"):
            self.compare(self.report(0), stray, self.report(1, launch=1, closes=((1, 9),)))

    def test_missing_or_malformed_match(self):
        for match in (None, "", "A" * 32, MATCH + "\n", 7):
            with self.subTest(match=match), self.assertRaisesRegex(ValueError, "no valid match ID"):
                self.compare(self.report(0, match), self.report(1, match))


if __name__ == "__main__":
    unittest.main()
