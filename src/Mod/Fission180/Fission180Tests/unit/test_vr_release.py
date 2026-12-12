"""tools/fission180/vr_release.py: which VR releases to delete, which build run to publish
(docs/superpowers/specs/2026-12-10-update-lines-design.md, step 5). A build run is published only
when it made both platforms: a build started with platforms windows or linux is green too, and
publishing it would ship a VR update without the Linux AppImage or the Windows installer."""

import contextlib
import importlib.util
import io
import json
import os
import tempfile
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


TAG = "0.1.0-beta.4.3.2.vr.%d-abc123"


def made(*platforms, expired=()):
    """A build run's artifacts as the API lists them (repos/.../actions/runs/{id}/artifacts)."""
    names = []
    if "windows" in platforms:
        names += ["Fission180-Windows-installer-" + TAG % 1, "Fission180-Windows-portable-" + TAG % 1,
                  "test-output-win-64"]
    if "linux" in platforms:
        names += ["Fission180-Linux-" + TAG % 1, "test-output-linux-64", "scenarios-linux-1"]
    names.append("release-files-fission180-exp-vr-v" + TAG % 1)
    return {"total_count": len(names),
            "artifacts": [{"name": n, "expired": n in expired} for n in names]}  # fmt: skip


BOTH = made("windows", "linux")


class PickRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def run_entry(self, rid, branch="experimental-vr", conclusion="success", created="2026-12-10T05:00:00Z"):
        return {"id": rid, "head_branch": branch, "conclusion": conclusion, "status": "completed",
                "head_sha": "%040d" % rid, "created_at": created}  # fmt: skip

    def files(self, **made_by):
        """{run id: [names of its artifacts that can still be downloaded]}."""
        return {str(k[1:]): self.tool.artifact_names([v]) for k, v in made_by.items()}

    def test_the_newest_green_run_on_the_vr_branch(self):
        runs = [
            self.run_entry(5, conclusion="failure", created="2026-12-11T00:00:00Z"),
            self.run_entry(4, branch="develop", created="2026-12-10T23:00:00Z"),
            self.run_entry(3, created="2026-12-10T20:00:00Z"),
            self.run_entry(2, created="2026-12-10T10:00:00Z"),
        ]
        files = self.files(r5=BOTH, r4=BOTH, r3=BOTH, r2=BOTH)
        self.assertEqual(self.tool.pick_run(runs, artifacts=files)["id"], 3)

    def test_a_named_run_must_be_green_and_on_the_vr_branch(self):
        runs = [self.run_entry(3), self.run_entry(4, branch="develop"), self.run_entry(5, conclusion="failure")]
        files = self.files(r3=BOTH, r4=BOTH, r5=BOTH)
        self.assertEqual(self.tool.pick_run(runs, wanted=3, artifacts=files)["id"], 3)
        for bad in (4, 5, 99):
            with self.assertRaises(self.tool.VrReleaseError):
                self.tool.pick_run(runs, wanted=bad, artifacts=files)

    def test_no_green_run(self):
        with self.assertRaises(self.tool.VrReleaseError):
            self.tool.pick_run([self.run_entry(5, conclusion="failure")], artifacts=self.files(r5=BOTH))

    # -- both platforms ----------------------------------------------------------------------
    def test_a_one_platform_build_is_skipped_for_the_newest_of_both(self):
        runs = [
            self.run_entry(7, created="2026-12-12T09:00:00Z"),  # platforms: linux
            self.run_entry(6, created="2026-12-12T08:00:00Z"),  # platforms: windows
            self.run_entry(5, created="2026-12-11T20:00:00Z"),  # both
            self.run_entry(4, created="2026-12-11T10:00:00Z"),  # both, older
        ]
        files = self.files(r7=made("linux"), r6=made("windows"), r5=BOTH, r4=BOTH)
        skipped = []
        self.assertEqual(self.tool.pick_run(runs, artifacts=files, skipped=skipped)["id"], 5)
        self.assertEqual(len(skipped), 2)
        self.assertIn("7", skipped[0])
        self.assertIn("Windows installer", skipped[0])
        self.assertIn("6", skipped[1])
        self.assertIn("Linux AppImage", skipped[1])

    def test_a_named_one_platform_build_is_refused_plainly(self):
        runs = [self.run_entry(7), self.run_entry(6)]
        files = self.files(r7=made("linux"), r6=made("windows"))
        with self.assertRaises(self.tool.VrReleaseError) as linux_only:
            self.tool.pick_run(runs, wanted=7, artifacts=files)
        text = str(linux_only.exception)
        self.assertIn("7", text)
        self.assertIn("Windows installer", text)
        self.assertIn("both", text)  # (what to do: a build of both platforms)
        with self.assertRaises(self.tool.VrReleaseError) as windows_only:
            self.tool.pick_run(runs, wanted="6", artifacts=files)
        self.assertIn("Linux AppImage", str(windows_only.exception))

    def test_no_build_of_both_platforms(self):
        runs = [self.run_entry(7), self.run_entry(6)]
        files = self.files(r7=made("linux"), r6=made("windows"))
        with self.assertRaises(self.tool.VrReleaseError) as caught:
            self.tool.pick_run(runs, artifacts=files)
        self.assertIn("both", str(caught.exception))

    def test_expired_files_count_as_missing(self):
        # (GitHub keeps a build's files 30 days: an expired installer cannot be published)
        runs = [self.run_entry(5, created="2026-12-11T00:00:00Z"), self.run_entry(4, created="2026-12-10T00:00:00Z")]
        old = made("windows", "linux", expired=("Fission180-Windows-installer-" + TAG % 1,))
        files = self.files(r5=old, r4=BOTH)
        self.assertEqual(self.tool.pick_run(runs, artifacts=files)["id"], 4)

    def test_files_not_looked_up_count_as_missing(self):
        runs = [self.run_entry(5)]
        with self.assertRaises(self.tool.VrReleaseError):
            self.tool.pick_run(runs, artifacts={})
        with self.assertRaises(self.tool.VrReleaseError):
            self.tool.pick_run(runs)
        with self.assertRaises(self.tool.VrReleaseError):
            self.tool.pick_run(runs, wanted=5, artifacts={})

    def test_missing_platforms(self):
        names = self.tool.artifact_names([BOTH])
        self.assertEqual(self.tool.missing_platforms(names), [])
        self.assertEqual(self.tool.missing_platforms(self.tool.artifact_names([made("linux")])),
                         ["the Windows installer"])
        self.assertEqual(self.tool.missing_platforms(self.tool.artifact_names([made("windows")])),
                         ["the Linux AppImage"])
        self.assertEqual(self.tool.missing_platforms([]), ["the Windows installer", "the Linux AppImage"])

    def test_candidates_are_the_newest_green_vr_builds(self):
        runs = [self.run_entry(9, conclusion="failure", created="2026-12-12T00:00:00Z"),
                self.run_entry(8, branch="develop", created="2026-12-11T23:00:00Z")]
        runs += [self.run_entry(n, created="2026-12-%02dT00:00:00Z" % n) for n in range(1, 8)]
        self.assertEqual(self.tool.candidates(runs, limit=3), [7, 6, 5])
        self.assertEqual(self.tool.candidates(runs, wanted="4"), [4])
        self.assertEqual(self.tool.candidates(runs, wanted=9), [])  # (pick-run says why)
        self.assertEqual(self.tool.candidates(runs, wanted=99), [])


class CommandLine(unittest.TestCase):
    """What the VR release workflow runs (.github/workflows/fission180-vr-release.yml)."""

    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        runs = {"total_count": 2, "workflow_runs": [
            {"id": 7, "head_branch": "experimental-vr", "conclusion": "success", "head_sha": "7" * 40,
             "created_at": "2026-12-12T09:00:00Z"},
            {"id": 5, "head_branch": "experimental-vr", "conclusion": "success", "head_sha": "5" * 40,
             "created_at": "2026-12-11T09:00:00Z"}]}  # fmt: skip
        self.runs = self.write("runs.json", runs)
        self.artifacts = os.path.join(self.folder, "artifacts")
        os.makedirs(self.artifacts)
        self.write(os.path.join("artifacts", "7.json"), made("linux"))
        self.write(os.path.join("artifacts", "5.json"), BOTH)
        self.output = os.path.join(self.folder, "github-output")

    def tearDown(self):
        import shutil

        shutil.rmtree(self.folder, ignore_errors=True)

    def write(self, name, value):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(value, handle)
        return path

    def main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.tool.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_candidates_then_pick_run(self):
        code, out, _err = self.main("candidates", "--runs", self.runs)
        self.assertEqual((code, out.split()), (0, ["7", "5"]))
        code, out, _err = self.main("pick-run", "--runs", self.runs, "--artifacts", self.artifacts,
                                    "--github-output", self.output)
        self.assertEqual(code, 0, out)
        self.assertIn("build run 5", out)
        self.assertIn("skipped build run 7", out)
        with open(self.output, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "run=5\nsha=%s\n" % ("5" * 40))

    def test_a_named_one_platform_run_fails_with_a_plain_message(self):
        code, out, err = self.main("pick-run", "--runs", self.runs, "--artifacts", self.artifacts, "--run", "7",
                                   "--github-output", self.output)
        self.assertEqual(code, 1)
        self.assertIn("::error::", out)
        self.assertIn("Windows installer", out)
        self.assertFalse(os.path.exists(self.output))
