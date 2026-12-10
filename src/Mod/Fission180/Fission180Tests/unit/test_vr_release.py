"""tools/fission180/vr_release.py: which VR releases to delete, which build run to publish
(docs/superpowers/specs/2026-12-10-update-lines-design.md, step 5)."""

import importlib.util
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", ".."))
TOOL = os.path.join(ROOT, "tools", "fission180", "vr_release.py")


def load_tool():
    if not os.path.isfile(TOOL):
        raise unittest.SkipTest("tools/ is not here (an installed Fission 180)")
    spec = importlib.util.spec_from_file_location("vr_release", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VR = "fission180-exp-vr-v0.1.0-beta.4.3.%s.vr.%s"


class Prune(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def test_keeps_the_three_newest_vr_releases(self):
        tags = [VR % (2, n) for n in (1, 2, 3, 4)] + [VR % (3, 1)]
        self.assertEqual(sorted(self.tool.prune(tags)), sorted([VR % (2, 1), VR % (2, 2)]))

    def test_never_a_normal_release_or_junk(self):
        tags = ["fission180-v0.1.0-beta.%d" % n for n in range(1, 9)] + ["junk", "", None]
        tags += [VR % (2, n) for n in (1, 2, 3, 4)]
        self.assertEqual(self.tool.prune(tags), [VR % (2, 1)])

    def test_three_or_fewer_keeps_all(self):
        self.assertEqual(self.tool.prune([VR % (2, 1), VR % (2, 2)]), [])
        self.assertEqual(self.tool.prune([]), [])


class PickRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def run_entry(self, rid, branch="experimental-vr", conclusion="success", created="2026-12-10T05:00:00Z"):
        return {"id": rid, "head_branch": branch, "conclusion": conclusion, "status": "completed",
                "head_sha": "%040d" % rid, "created_at": created}  # fmt: skip

    def test_the_newest_green_run_on_the_vr_branch(self):
        runs = [
            self.run_entry(5, conclusion="failure", created="2026-12-11T00:00:00Z"),
            self.run_entry(4, branch="develop", created="2026-12-10T23:00:00Z"),
            self.run_entry(3, created="2026-12-10T20:00:00Z"),
            self.run_entry(2, created="2026-12-10T10:00:00Z"),
        ]
        self.assertEqual(self.tool.pick_run(runs)["id"], 3)

    def test_a_named_run_must_be_green_and_on_the_vr_branch(self):
        runs = [self.run_entry(3), self.run_entry(4, branch="develop"), self.run_entry(5, conclusion="failure")]
        self.assertEqual(self.tool.pick_run(runs, wanted=3)["id"], 3)
        for bad in (4, 5, 99):
            with self.assertRaises(self.tool.VrReleaseError):
                self.tool.pick_run(runs, wanted=bad)

    def test_no_green_run(self):
        with self.assertRaises(self.tool.VrReleaseError):
            self.tool.pick_run([self.run_entry(5, conclusion="failure")])
