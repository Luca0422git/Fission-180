# SPDX-License-Identifier: LGPL-2.1-or-later
"""tools/fission180/tested_build.py: which finished build may be published as a release without
compiling it again (docs/fission180/patch-release.md, "A full release from a tested build"). Only
a green build of both platforms whose every GUI scenario part ran and passed, with its files still
there. Runs without FreeCAD or the network."""

import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", ".."))
TOOL = os.path.join(ROOT, "tools", "fission180", "tested_build.py")

SHA = "02eebfcdf26ec74135780cb3fd3bed277602ca22"
BUILD_TAG = "20261216-02eebfcd"


def load_tool():
    if not os.path.isfile(TOOL):
        raise unittest.SkipTest("tools/ is not here (an installed Fission 180)")
    spec = importlib.util.spec_from_file_location("tested_build", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(**changes):
    """A build run as `gh api repos/.../actions/runs/<id>` gives it."""
    data = {
        "id": 49829013696,
        "path": ".github/workflows/fission180-build.yml",
        "status": "completed",
        "conclusion": "success",
        "head_sha": SHA,
        "event": "workflow_dispatch",
    }
    data.update(changes)
    return data


def jobs(parts=9, skip=(), fail=(), scenarios=True):
    """The run's jobs (one page of `.../runs/<id>/jobs`)."""
    names = ["core", "check", "check-windows", "matrix", "build (win-64, windows-2022)",
             "build (linux-64, self-hosted, fission180-build)", "release"]
    if scenarios:
        names += ["scenarios (%d/%d)" % (n, parts) for n in range(1, parts + 1) if n not in skip]
    else:
        names.append("scenarios")
    out = []
    for name in names:
        if name == "scenarios":
            conclusion = "skipped"
        else:
            conclusion = "failure" if name in fail else "success"
        out.append({"name": name, "conclusion": conclusion})
    return [{"total_count": len(out), "jobs": out}]


def artifacts(missing=(), expired=(), tag=BUILD_TAG, extra=()):
    names = ["Fission180-Windows-installer-" + tag, "Fission180-Windows-portable-" + tag,
             "Fission180-Linux-" + tag, "release-files-fission180-v0.1.0-beta.4.5.0",
             "test-output-linux-64", "test-output-win-64", "scenarios-linux-1"] + list(extra)
    return [{"artifacts": [{"name": n, "expired": n in expired} for n in names if n not in missing]}]


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def refused(self, *args, says=""):
        with self.assertRaises(self.tool.TestedBuildError) as caught:
            self.tool.check(*args)
        self.assertIn(says, str(caught.exception))
        return str(caught.exception)

    def test_a_green_build_of_both_platforms_with_every_scenario_part(self):
        found = self.tool.check(run(), jobs(), artifacts())
        self.assertEqual(found, {"run": "49829013696", "sha": SHA, "build_tag": BUILD_TAG,
                                 "release_files": "release-files-fission180-v0.1.0-beta.4.5.0"})

    def test_not_finished_or_not_green(self):
        self.refused(run(status="in_progress", conclusion=None), jobs(), artifacts(), says="not finished")
        self.refused(run(conclusion="failure"), jobs(), artifacts(), says="did not pass")
        self.refused(run(conclusion="cancelled"), jobs(), artifacts(), says="did not pass")

    def test_another_workflow(self):
        self.refused(run(path=".github/workflows/fission180-tests.yml"), jobs(), artifacts(),
                     says="not a Fission 180 build")
        self.refused(None, jobs(), artifacts(), says="not found")

    def test_one_platform_only(self):
        one = jobs()
        one[0]["jobs"] = [j for j in one[0]["jobs"] if not j["name"].startswith("build (win-64")]
        self.refused(run(), one, artifacts(), says="Windows")

    def test_skipped_scenarios_are_no_release(self):
        self.refused(run(), jobs(scenarios=False), artifacts(), says="every GUI scenario part")

    def test_a_missing_or_failed_scenario_part(self):
        self.refused(run(), jobs(skip=(4,)), artifacts(), says="every GUI scenario part")
        self.refused(run(), jobs(fail=("scenarios (4/9)",)), artifacts(), says="part 4/9 did not pass")

    def test_a_failed_job_besides(self):
        self.refused(run(), jobs(fail=("release",)), artifacts(), says="release did not pass")

    def test_files_gone_or_of_two_builds(self):
        self.refused(run(), jobs(), artifacts(missing=("Fission180-Linux-" + BUILD_TAG,)),
                     says="Linux AppImage")
        self.refused(run(), jobs(), artifacts(expired=("Fission180-Windows-installer-" + BUILD_TAG,)),
                     says="Windows installer")
        self.refused(run(), jobs(), artifacts(missing=("release-files-fission180-v0.1.0-beta.4.5.0",)),
                     says="release files")
        self.refused(run(), jobs(), artifacts(extra=("Fission180-Linux-20261215-aaaaaaaa",)),
                     says="Linux AppImage")

    def test_jobs_on_two_pages(self):
        pages = jobs()
        half = len(pages[0]["jobs"]) // 2
        two = [{"jobs": pages[0]["jobs"][:half]}, {"jobs": pages[0]["jobs"][half:]}]
        self.assertEqual(self.tool.check(run(), two, artifacts())["sha"], SHA)


class Names(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def test_the_names_a_tag_build_gives(self):
        name = self.tool.release_name
        v = "0.1.0-beta.4.5.0"
        self.assertEqual(name("Fission180_%s-Windows-x86_64-py311-installer.exe" % BUILD_TAG, BUILD_TAG, v),
                         "Fission180_v0.1.0-beta.4.5.0-Windows-x86_64-py311-installer.exe")
        self.assertEqual(name("Fission180_%s-Windows-x86_64-py311.7z" % BUILD_TAG, BUILD_TAG, v),
                         "Fission180_v0.1.0-beta.4.5.0-Windows-x86_64-py311.7z")
        self.assertEqual(name("Fission180_%s-Linux-x86_64-py311.AppImage" % BUILD_TAG, BUILD_TAG, v),
                         "Fission180_v0.1.0-beta.4.5.0-Linux-x86_64-py311.AppImage")
        self.assertEqual(name("Fission180-quick-update-v0.1.0-beta.4.5.0.zip", BUILD_TAG, v),
                         "Fission180-quick-update-v0.1.0-beta.4.5.0.zip")
        self.assertEqual(name("SHA256SUMS.txt", BUILD_TAG, v), "SHA256SUMS.txt")

    def test_the_next_patch_release_finds_its_version_in_them(self):
        # patch_release.renamed replaces _v<base version>- in the base release's names
        spec = importlib.util.spec_from_file_location(
            "patch_release", os.path.join(ROOT, "tools", "fission180", "patch_release.py"))
        patch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(patch)
        built = self.tool.release_name("Fission180_%s-Linux-x86_64-py311.AppImage" % BUILD_TAG,
                                       BUILD_TAG, "0.1.0-beta.4.5.0")
        self.assertEqual(patch.renamed(built, "0.1.0-beta.4.5.0", "0.1.0-beta.4.5.1", ".AppImage"),
                         "Fission180_v0.1.0-beta.4.5.1-Linux-x86_64-py311")

    def test_rename_a_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            sub = os.path.join(folder, "Fission180-Linux-" + BUILD_TAG)
            os.makedirs(sub)
            for name in ("Fission180_%s-Linux-x86_64-py311.AppImage" % BUILD_TAG, "other.txt"):
                open(os.path.join(sub, name), "w").close()
            done = self.tool.rename_all(folder, BUILD_TAG, "0.1.0-beta.4.5.0")
            self.assertEqual(len(done), 1)
            self.assertEqual(sorted(os.listdir(sub)),
                             ["Fission180_v0.1.0-beta.4.5.0-Linux-x86_64-py311.AppImage", "other.txt"])


class Core(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def test_same_core_takes_abbreviations(self):
        self.tool.same_core({"core": "7222acf2bd"}, "7222acf")
        self.tool.same_core({"core": "7222ACF"}, "7222acf2bd")

    def test_another_core_or_none(self):
        for manifest in ({"core": "068554cd1d"}, {}, None, []):
            with self.assertRaises(self.tool.TestedBuildError):
                self.tool.same_core(manifest, "7222acf2bd")


class CommandLine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def test_check_writes_the_outputs(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = {}
            for key, value in (("run", run()), ("jobs", jobs()[0]), ("artifacts", artifacts()[0])):
                paths[key] = os.path.join(folder, key + ".json")
                with open(paths[key], "w", encoding="utf-8") as handle:
                    json.dump(value, handle)
            out = os.path.join(folder, "out")
            with contextlib.redirect_stdout(io.StringIO()):
                code = self.tool.main(["check", "--run", paths["run"], "--jobs", paths["jobs"],
                                       "--artifacts", paths["artifacts"], "--github-output", out])
            self.assertEqual(code, 0)
            with open(out, encoding="utf-8") as handle:
                written = handle.read()
            self.assertIn("sha=%s\n" % SHA, written)
            self.assertIn("build_tag=%s\n" % BUILD_TAG, written)
            self.assertIn("release_files=release-files-fission180-v0.1.0-beta.4.5.0\n", written)

    def test_a_refusal_is_a_red_line_and_exit_1(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = {}
            for key, value in (("run", run(conclusion="failure")), ("jobs", jobs()[0]),
                               ("artifacts", artifacts()[0])):
                paths[key] = os.path.join(folder, key + ".json")
                with open(paths[key], "w", encoding="utf-8") as handle:
                    json.dump(value, handle)
            printed, errors = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(errors):
                code = self.tool.main(["check", "--run", paths["run"], "--jobs", paths["jobs"],
                                       "--artifacts", paths["artifacts"]])
            self.assertEqual(code, 1)
            self.assertIn("::error::", printed.getvalue())
            self.assertIn("[Fission 180]", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
