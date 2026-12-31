"""fission180/techdraw_threads.py makes every settings group TechDraw's background projection
reads, so that thread never creates one (FreeCAD's settings are not thread-safe: a crash in
the tests, run #85). A FreeCAD update that reads a new group must add it here."""

import glob
import os
import re
import unittest

from fission180 import techdraw_threads as tt

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
TECHDRAW_APP = os.path.join(REPO, "src", "Mod", "TechDraw", "App")


class GroupsTest(unittest.TestCase):
    def test_every_group_techdraw_reads_is_made(self):
        files = glob.glob(os.path.join(TECHDRAW_APP, "*.cpp")) + glob.glob(os.path.join(TECHDRAW_APP, "*.h"))
        if not files:
            self.skipTest("FreeCAD's TechDraw sources are not in this tree")
        read = set()
        for path in files:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                read.update(re.findall(r'getPreferenceGroup\("([^"]+)"\)', handle.read()))
        self.assertTrue(read)
        self.assertEqual(sorted(read - set(tt.GROUPS)), [])

    def test_paths_start_at_techdraws_root(self):
        paths = tt.paths()
        self.assertEqual(paths[0], tt.ROOT)
        self.assertIn(tt.ROOT + "/debug", paths)
        self.assertEqual(len(paths), len(tt.GROUPS) + 1)

    def test_init_makes_them_at_start(self):
        with open(os.path.join(REPO, "src", "Mod", "Fission180", "Init.py"), "r", encoding="utf-8") as handle:
            self.assertIn("techdraw_threads.prepare()", handle.read())

    def test_the_window_lets_its_jobs_run_one_after_the_other(self):
        with open(os.path.join(REPO, "src", "Mod", "Fission180", "InitGui.py"), "r", encoding="utf-8") as handle:
            self.assertIn("techdraw_threads.one_at_a_time()", handle.read())

    def test_a_program_that_can_work_them_out_side_by_side(self):
        from types import SimpleNamespace
        from unittest import mock

        for part, can in ((None, False), (SimpleNamespace(HLRBRep=SimpleNamespace()), False), (SimpleNamespace(), False),
                          (SimpleNamespace(HLRBRep=SimpleNamespace(SideBySide=True)), True)):  # fmt: skip
            with mock.patch.dict(tt.sys.modules, {"Part": part}):
                self.assertIs(tt.side_by_side(), can)

    def test_while_a_design_closes_its_jobs_run_side_by_side(self):
        from types import SimpleNamespace
        from unittest import mock

        class Pool:
            size, jobs = 1, 1

            def setMaxThreadCount(self, size):
                self.size = size

            def activeThreadCount(self):
                return self.jobs

        def closed(jobs=1, others=False):
            pool, later = Pool(), []
            pool.jobs = jobs
            closing = tt._Closing(pool, 4, later.append)
            with mock.patch.object(tt, "_others_with_a_drawing", lambda name: others):
                closing.slotDeletedDocument(SimpleNamespace(Name="Design"))
            return closing, pool, later

        closing, pool, later = closed()
        self.assertEqual((pool.size, later), (4, [closing.one]))
        later[0]()
        self.assertEqual(pool.size, 1)
        closing, pool, _later = closed()
        closing.slotCreatedDocument(None)  # (opened again in the same go)
        self.assertEqual(pool.size, 1)
        self.assertEqual(closed(others=True)[1].size, 1)
        self.assertEqual(closed(jobs=0)[1].size, 1)

    def test_every_job_goes_through_qts_own_pool(self):
        """QtConcurrent::run(work): with a pool as its first argument, one_at_a_time() would not reach that job."""
        files = glob.glob(os.path.join(TECHDRAW_APP, "*.cpp"))
        if not files:
            self.skipTest("FreeCAD's TechDraw sources are not in this tree")
        jobs = 0
        for path in files:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
            calls = re.findall(r"QtConcurrent::\w+\(([^;]*)\);", text)
            jobs += len(calls)
            self.assertEqual([c for c in calls if c != "std::move(lambda)"], [], path)
            self.assertNotRegex(text, r"new QThread\b|QThreadPool|std::thread|std::async")
        self.assertGreater(jobs, 0)


if __name__ == "__main__":
    unittest.main()
