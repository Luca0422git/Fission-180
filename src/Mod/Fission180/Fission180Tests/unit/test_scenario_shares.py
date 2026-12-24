# SPDX-License-Identifier: LGPL-2.1-or-later
"""CI divides the GUI scenarios over its test jobs (tools/fission180/scenario_shares.py): every
scenario runs in exactly one of them, and none takes much longer than another.

    cd src/Mod/Fission180 && python3 -m unittest Fission180Tests.unit.test_scenario_shares
"""

import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5))
sys.path.insert(0, os.path.join(ROOT, "tools", "fission180"))
import scenario_shares as sh  # noqa: E402

WORKFLOW = os.path.join(ROOT, ".github", "workflows", "fission180-tests.yml")


class Shares(unittest.TestCase):
    def test_every_scenario_runs_once(self):
        there = sh.names()
        self.assertGreater(len(there), 1000)
        run = [n for _t, chosen in sh.shares(there, sh.seconds(), 11) for n in chosen]
        self.assertEqual(sorted(run), there)

    def test_the_shares_take_about_as_long(self):
        totals = [t for t, _c in sh.shares(sh.names(), sh.seconds(), 11)]
        self.assertLess(max(totals) - min(totals), 60)

    def test_the_seconds_are_not_too_old(self):
        """Learn them again (--learn) when many scenarios are not in the list."""
        there, known = sh.names(), sh.seconds()
        new = [n for n in there if n not in known]
        self.assertLess(len(new), len(there) // 4, new[:20])

    def test_without_the_seconds_every_scenario_still_runs(self):
        for known in ({}, {"gone": 900.0}):
            parts = sh.shares(list("abcdefg"), known, 3)
            self.assertEqual(sorted(n for _t, c in parts for n in c), list("abcdefg"))

    def test_the_workflow_runs_all_the_shares(self):
        if not os.path.isfile(WORKFLOW):
            self.skipTest("no workflows here")
        with open(WORKFLOW, "r", encoding="utf-8") as handle:
            text = handle.read()
        for kind in ("scenarios", "unit"):  # (each split over machines of its own)
            found = re.findall(r"--only %s --shard (\d+)/(\d+)" % kind, text)
            self.assertTrue(found, kind)
            count = int(found[0][1])
            self.assertEqual(found, [(str(k), str(count)) for k in range(1, count + 1)], kind)

    def test_seconds_are_read_from_a_log(self):
        log = (
            "2026-12-22T06:38:00.0000000Z == [Fission 180] GUI scenarios\n"
            "2026-12-22T06:38:30.5000000Z   one_thing: PASS (12 checks)\n"
            "2026-12-22T06:39:00.5000000Z   other_thing: FAIL (12 checks)\n"
            "2026-12-22T06:39:20.5000000Z   other_thing: PASS (12 checks)\n"
        )
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "job.log")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(log)
            self.assertEqual(sh.learn([path]), {"one_thing": 30, "other_thing": 30})


if __name__ == "__main__":
    unittest.main()
