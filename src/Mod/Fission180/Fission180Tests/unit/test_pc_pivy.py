# SPDX-License-Identifier: LGPL-2.1-or-later
"""tools/fission180/pivy: the PC builds ship pivy with Fission 180's two fixes (build_pc_pivy.sh).
Runs without FreeCAD, pivy or rattler-build: the recipe and workflow as text, check_wrapper.py on
made-up wrappers, pivy_into_env.py on a made-up conda environment and package. The real build is
proved by the build workflow (its step "pivy with Fission 180's two fixes" and its last step)."""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = os.path.abspath(os.path.join(ROOT, "..", "..", ".."))
PIVY = os.path.join(REPO, "tools", "fission180", "pivy")
PINS = {
    "python": ("3.11.14", "hfe2f287_1_cpython"),
    "coin3d": ("4.0.3", "hd74d64a_2"),
    "qt6-main": ("6.8.3", "h75f3359_4"),
    "soqt6": ("1.6.3", "h23d7b0e_0"),
    "libgl": ("1.7.0", "ha4b6fd6_2"),
}
SITE = "lib/python3.11/site-packages/pivy/"
ISC = "Copyright (c) 2002-2007 Systems in Motion\n\nPermission to use, copy, modify, and distribute this software\n"


def need_tools():
    if not os.path.isdir(PIVY):
        raise unittest.SkipTest("tools/ is not here (an installed Fission 180)")


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as handle:
        return handle.read()


def run(*args, cwd=None):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, cwd=cwd)


class Recipe(unittest.TestCase):
    def setUp(self):
        need_tools()

    def test_conda_forge_source_and_both_fixes(self):
        recipe = read("tools", "fission180", "pivy", "recipe.yaml")
        # conda-forge's pivy 0.6.9 tarball (the one pixi.lock's pivy-0.6.9-py311qt6*_2 was built from)
        self.assertIn("url: https://github.com/coin3d/${{ name }}/archive/refs/tags/${{ version }}.tar.gz", recipe)
        self.assertIn("sha256: c207f5ed73089b2281356da4a504c38faaab90900b95639c80772d9d25ba0bbc", recipe)
        self.assertIn('version: "0.6.9"', recipe)
        for patch in ("windows_cmake_install_path_fix.patch", "pivy-typemaps-leak.patch", "pivy-cast-type-cache.patch"):
            self.assertIn("- " + patch, recipe)
            self.assertTrue(os.path.isfile(os.path.join(PIVY, patch)), patch)
        self.assertIn("_fission180", recipe)
        for name in ("python", "coin3d", "qt6-main", "soqt6"):
            self.assertIn('pin_compatible("%s", exact=true)' % name, recipe)
        self.assertIn("python tests/coin_tests.py", recipe)
        self.assertIn("python check_pivy.py", recipe)
        for script in ("build.sh", "build.bat"):
            self.assertIn("check_wrapper.py", read("tools", "fission180", "pivy", script))

    def test_the_patches_say_what_they_fix(self):
        leak = read("tools", "fission180", "pivy", "pivy-typemaps-leak.patch")
        self.assertIn("PyUnicode_AsUTF8", leak)
        self.assertIn("Against pivy 0.6.9", leak)
        cast = read("tools", "fission180", "pivy", "pivy-cast-type-cache.patch")
        self.assertIn("pivy_type_query", cast)
        self.assertIn("Against pivy 0.6.9", cast)

    def test_the_quest_build_applies_the_same_fixes(self):
        # experimental-vr's Quest build has its own copy (tools/fission180/android/deps/pivy): one fix,
        # two builds, never two versions of it
        quest = os.path.join(REPO, "tools", "fission180", "android", "deps", "pivy")
        if not os.path.isdir(quest):
            self.skipTest("no Quest build on this branch")
        for patch in ("pivy-typemaps-leak.patch", "pivy-cast-type-cache.patch"):
            with open(os.path.join(quest, patch), "rb") as a, open(os.path.join(PIVY, patch), "rb") as b:
                self.assertEqual(a.read(), b.read(), patch + " differs between the Quest and the PC builds")

    def test_workflow_builds_it_before_packing_and_checks_what_was_packed(self):
        workflow = read(".github", "workflows", "fission180-build.yml")
        step = workflow.index("- name: pivy with Fission 180's two fixes")
        package = workflow.index("- name: Package")
        compile_ = workflow.index("- name: Compile Fission 180")
        self.assertLess(compile_, step)
        self.assertLess(step, package)
        block = workflow[step:package]
        self.assertIn("continue-on-error: true", block)
        self.assertIn("tools/fission180/pivy/build_pc_pivy.sh --env package/rattler-build/.pixi/envs/default", block)
        check = workflow.index("- name: The packed pivy has Fission 180's two fixes")
        self.assertLess(workflow.index("- name: Upload test reports"), check)
        self.assertLess(check, workflow.index("  scenarios:"))
        block = workflow[check:workflow.index("  scenarios:")]
        self.assertIn("steps.package.outcome == 'success'", block)
        self.assertIn("linux/AppDir/usr/bin/python", block)
        self.assertIn("bin/python.exe", block)
        self.assertIn("check_pivy.py --installed", block, "the fixes and pivy's licence text")
        self.assertIn('check_pivy.py" --installed', read("tools", "fission180", "pivy", "build_pc_pivy.sh"))

    def test_the_bundles_package_list_names_the_shipped_pivy(self):
        for os_name, listed in (("linux", "AppDir/packages.txt"), ("windows", "${copy_dir}/packages.txt")):
            script = read("package", "rattler-build", os_name, "create_bundle.sh")
            pixi_list = script.index("pixi list -e default > " + listed)
            fix = script.index("pivy_into_env.py package-list --env ../.pixi/envs/default")
            self.assertLess(pixi_list, fix, os_name)
            self.assertIn("--file " + listed + " || echo", script, os_name + ": never stops the bundle")
            self.assertIn("FISSION180:", script[pixi_list:fix], os_name)


WRAP_FIXED = """
  swig_type = pivy_type_query(ptr_type);
  swig_type = pivy_type_query(cast_name);
  b_pixels = PyUnicode_AsEncodedString(pixels, "latin-1", "strict");
  b_pixels = PyUnicode_AsEncodedString(pixels, "latin-1", "strict");
    if (b_pixels != pixels) { Py_XDECREF(b_pixels); }
  Py_XDECREF(keep4);
"""
WRAP_OLD = """
  if (!(swig_type = SWIG_TypeQuery(ptr_type))) {
  arg2 = new SbName(PyBytes_AsString(PyUnicode_AsEncodedString(obj1, "utf-8", "Error ~")));
"""


class Wrapper(unittest.TestCase):
    def setUp(self):
        need_tools()
        self.tmp = tempfile.mkdtemp(prefix="fission180-pivy-wrap-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def check(self, coin_text, soqt_text=""):
        os.makedirs(os.path.join(self.tmp, "pivy", "gui"), exist_ok=True)
        with open(os.path.join(self.tmp, "pivy", "coinPYTHON_wrap.cxx"), "w") as handle:
            handle.write(coin_text)
        with open(os.path.join(self.tmp, "pivy", "gui", "soqtPYTHON_wrap.cxx"), "w") as handle:
            handle.write(soqt_text)
        return run(os.path.join(PIVY, "check_wrapper.py"), self.tmp)

    def test_fixed_wrapper_passes(self):
        result = self.check(WRAP_FIXED)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("both fixes are in", result.stdout)

    def test_unpatched_wrapper_fails(self):
        result = self.check(WRAP_OLD)
        self.assertEqual(result.returncode, 1)
        self.assertIn("leaking str -> bytes", result.stdout)
        self.assertIn("pivy_type_query", result.stdout)

    def test_a_leak_in_the_soqt_wrapper_fails_too(self):
        result = self.check(WRAP_FIXED, 'x = PyBytes_AsString(PyUnicode_AsEncodedString(o, "utf-8", "Error ~"));')
        self.assertEqual(result.returncode, 1)
        self.assertIn("soqtPYTHON_wrap.cxx", result.stdout)


def record(name, version, build, files=()):
    return {"name": name, "version": version, "build": build, "build_number": 0, "depends": [],
            "files": list(files), "fn": "%s-%s-%s.conda" % (name, version, build),
            "requested_specs": [name]}


class IntoEnv(unittest.TestCase):
    """pivy_into_env.py on a made-up environment: conda-forge's pivy (two files) and a package."""

    def setUp(self):
        need_tools()
        self.tmp = tempfile.mkdtemp(prefix="fission180-pivy-env-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = os.path.join(self.tmp, "env")
        meta = os.path.join(self.env, "conda-meta")
        os.makedirs(meta)
        for name, (version, build) in PINS.items():
            self.write_json(os.path.join(meta, "%s-%s-%s.json" % (name, version, build)), record(name, version, build))
        old = [SITE + "__init__.py", SITE + "_coin.so", SITE + "gui/__init__.py", SITE + "gui/__pycache__/x.pyc"]
        for rel in old:
            self.write(os.path.join(self.env, rel), "conda-forge " + rel)
        self.write(os.path.join(self.env, "lib", "libCoin.so"), "Coin")
        self.write_json(os.path.join(meta, "pivy-0.6.9-py311qt6h646dae5_2.json"),
                        record("pivy", "0.6.9", "py311qt6h646dae5_2", old))
        self.recipe = os.path.join(self.tmp, "recipe.yaml")
        self.write(self.recipe, "requirements:\n  build:\n    - ninja\n    - swig>=4.3,<4.4\n  host:\n    - pivy\n")

    @staticmethod
    def write(path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    @staticmethod
    def write_json(path, data):
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)

    def package(self, files=None, pins=None, version="0.6.9", placeholder=False, licence=True):
        files = files if files is not None else {
            SITE + "__init__.py": "fixed init", SITE + "_coin.so": "fixed coin", SITE + "gui/__init__.py": "fixed gui"}
        pins = pins if pins is not None else PINS
        depends = ["%s ==%s %s" % (n, v, b) for n, (v, b) in pins.items() if n != "libgl"] + ["libgl >=1.7.0,<2.0a0"]
        index = {"name": "pivy", "version": version, "build": "py311qt6habc_2_fission180", "build_number": 2,
                 "depends": depends, "subdir": "linux-64"}
        paths = []
        for rel, text in files.items():
            entry = {"_path": rel, "path_type": "hardlink", "sha256": hashlib.sha256(text.encode()).hexdigest(),
                     "size_in_bytes": len(text)}
            if placeholder:
                entry.update({"prefix_placeholder": "/opt/placeholder", "file_mode": "text"})
            paths.append(entry)
        path = os.path.join(self.tmp, "out", "linux-64", "pivy-%s-py311qt6habc_2_fission180.tar.bz2" % version)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with tarfile.open(path, "w:bz2") as tar:
            members = dict(files)
            # rattler-build puts the test's files into the package; they are not installed
            members["etc/conda/test-files/pivy/1/check_pivy.py"] = "test"
            paths.append({"_path": "etc/conda/test-files/pivy/1/check_pivy.py", "path_type": "hardlink",
                          "sha256": hashlib.sha256(b"test").hexdigest(), "size_in_bytes": 4})
            members["info/index.json"] = json.dumps(index)
            members["info/paths.json"] = json.dumps({"paths": paths, "paths_version": 1})
            if licence:  # the recipe's license_file (not in paths.json: conda never installs it)
                members["info/licenses/LICENSE"] = ISC
            for rel, text in members.items():
                data = text.encode()
                info = tarfile.TarInfo(rel)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        return path

    def tool(self, *args):
        return run(os.path.join(PIVY, "pivy_into_env.py"), *args)

    def text(self, rel):
        with open(os.path.join(self.env, rel), encoding="utf-8") as handle:
            return handle.read()

    def metas(self):
        return sorted(f for f in os.listdir(os.path.join(self.env, "conda-meta")) if f.startswith("pivy-"))

    def test_pins_are_the_environments_exact_builds_and_freecads_swig(self):
        result = self.tool("pins", "--env", self.env, "--freecad-recipe", self.recipe)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for key, name in (("python", "python"), ("coin3d", "coin3d"), ("qt6_main", "qt6-main"),
                          ("soqt6", "soqt6"), ("libgl_devel", "libgl")):
            self.assertIn('%s:\n  - "%s %s"' % (key, *PINS[name]), result.stdout)
        self.assertIn('swig:\n  - ">=4.3,<4.4"', result.stdout)

    def test_pins_refuse_a_recipe_without_swig(self):
        self.write(self.recipe, "requirements:\n  build:\n    - ninja\n")
        result = self.tool("pins", "--env", self.env, "--freecad-recipe", self.recipe)
        self.assertEqual(result.returncode, 1)
        self.assertIn("no `swig` version range", result.stdout)

    def test_install_then_finish(self):
        result = self.tool("install", "--env", self.env, "--package", self.package())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.text(SITE + "_coin.so"), "fixed coin")
        self.assertEqual(self.text(SITE + "gui/__init__.py"), "fixed gui")
        self.assertFalse(os.path.exists(os.path.join(self.env, SITE, "gui", "__pycache__")), "old files and folders go")
        self.assertEqual(self.text("lib/libCoin.so"), "Coin", "nothing else is touched")
        self.assertFalse(os.path.exists(os.path.join(self.env, "etc", "conda", "test-files")), "test files are not installed")
        self.assertEqual(self.metas(), ["pivy-0.6.9-py311qt6habc_2_fission180.json"])
        with open(os.path.join(self.env, "conda-meta", self.metas()[0]), encoding="utf-8") as handle:
            meta = json.load(handle)
        self.assertEqual(sorted(meta["files"]), sorted([SITE + "__init__.py", SITE + "_coin.so", SITE + "gui/__init__.py",
                                                        SITE + "LICENSE"]))
        self.assertEqual(meta["requested_specs"], ["pivy"])
        # pivy's licence text (ISC: it goes with every copy) is shipped in pivy's folder
        self.assertEqual(self.text(SITE + "LICENSE"), ISC)
        self.assertIn("pivy's licence: " + SITE + "LICENSE", result.stdout)
        licence = [p for p in meta["paths_data"]["paths"] if p["_path"] == SITE + "LICENSE"]
        self.assertEqual(licence[0]["sha256"], hashlib.sha256(ISC.encode()).hexdigest())
        self.assertEqual(self.tool("finish", "--env", self.env).returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(self.env, ".fission180-pivy-old")))
        self.assertEqual(self.tool("undo", "--env", self.env).returncode, 1, "nothing to undo after finish")

    def test_install_then_undo_puts_conda_forges_pivy_back(self):
        self.assertEqual(self.tool("install", "--env", self.env, "--package", self.package()).returncode, 0)
        result = self.tool("undo", "--env", self.env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.text(SITE + "_coin.so"), "conda-forge " + SITE + "_coin.so")
        self.assertEqual(self.text(SITE + "gui/__pycache__/x.pyc"), "conda-forge " + SITE + "gui/__pycache__/x.pyc")
        self.assertFalse(os.path.exists(os.path.join(self.env, SITE, "LICENSE")), "the licence goes with the new pivy")
        self.assertEqual(self.metas(), ["pivy-0.6.9-py311qt6h646dae5_2.json"])
        self.assertFalse(os.path.exists(os.path.join(self.env, ".fission180-pivy-old")))

    def assert_refused(self, package, reason):
        result = self.tool("install", "--env", self.env, "--package", package)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(reason, result.stdout)
        # the environment keeps conda-forge's pivy, untouched
        self.assertEqual(self.text(SITE + "_coin.so"), "conda-forge " + SITE + "_coin.so")
        self.assertEqual(self.metas(), ["pivy-0.6.9-py311qt6h646dae5_2.json"])
        self.assertEqual(sorted(f for f in os.listdir(self.env) if f.startswith(".")), [], "no helper folders left")

    def test_refuses_a_file_that_is_not_what_the_package_lists(self):
        package = self.package()
        with tarfile.open(package, "r:bz2") as tar:
            members = {m.name: tar.extractfile(m).read() for m in tar.getmembers()}
        members[SITE + "_coin.so"] = b"changed after packing"
        with tarfile.open(package, "w:bz2") as tar:
            for name, data in members.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        self.assert_refused(package, "sha256 differs")

    def test_refuses_a_package_built_for_other_builds(self):
        pins = dict(PINS, coin3d=("4.0.10", "he84a68e_1"))
        self.assert_refused(self.package(pins=pins), "built for coin3d")

    def test_refuses_another_version(self):
        self.assert_refused(self.package(version="0.6.11"), "the environment has pivy 0.6.9")

    def test_refuses_files_outside_pivy(self):
        self.assert_refused(self.package(files={SITE + "_coin.so": "x", "lib/libCoin.so": "y"}), "outside site-packages/pivy")

    def test_refuses_prefix_rewriting(self):
        self.assert_refused(self.package(placeholder=True), "prefix rewritten")

    def test_refuses_a_package_that_lacks_a_module(self):
        self.assert_refused(self.package(files={SITE + "_coin.so": "x", SITE + "__init__.py": "y"}), "lacks files")

    def test_refuses_a_package_without_pivys_licence(self):
        self.assert_refused(self.package(licence=False), "has no info/licenses/LICENSE")

    def test_keeps_a_licence_the_package_already_installs(self):
        files = {SITE + "__init__.py": "i", SITE + "_coin.so": "c", SITE + "gui/__init__.py": "g", SITE + "LICENSE": "own"}
        self.assertEqual(self.tool("install", "--env", self.env, "--package", self.package(files=files)).returncode, 0)
        self.assertEqual(self.text(SITE + "LICENSE"), "own")

    # package-list: the bundle's packages.txt (`pixi list`, from pixi.lock) names the pivy it ships
    LIST = ("\nLIST OF PACKAGES:\n"
            "pivy                       0.6.9         py311qt6h646dae5_2    2.4 MiB     conda  https://conda.anaconda.org/conda-forge/\n"
            "pixman                     0.46.4        h54a6638_1            440.6 KiB   conda  https://conda.anaconda.org/conda-forge/\n")

    def package_list(self, text, newline="\n"):
        path = os.path.join(self.tmp, "packages.txt")
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text.replace("\n", newline))
        result = self.tool("package-list", "--env", self.env, "--file", path)
        with open(path, encoding="utf-8", newline="") as handle:
            return result, handle.read()

    def test_package_list_names_the_shipped_pivy(self):
        self.assertEqual(self.tool("install", "--env", self.env, "--package", self.package()).returncode, 0)
        size = os.path.getsize(os.path.join(self.tmp, "out", "linux-64", "pivy-0.6.9-py311qt6habc_2_fission180.tar.bz2"))
        result, text = self.package_list(self.LIST)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lines = text.split("\n")
        self.assertEqual(lines[:2], ["", "LIST OF PACKAGES:"])
        self.assertEqual(lines[2].split()[:6], ["pivy", "0.6.9", "py311qt6habc_2_fission180", "%.1f" % (size / 1024), "KiB", "conda"])
        self.assertIn("Fission 180's build (tools/fission180/pivy", lines[2])
        self.assertNotIn("py311qt6h646dae5_2", text)
        self.assertEqual(lines[3], self.LIST.split("\n")[3], "other lines are left alone")
        self.assertEqual(lines[3].index("0.46.4"), lines[2].index("0.6.9"), "same columns")

    def test_package_list_keeps_windows_line_ends(self):
        self.assertEqual(self.tool("install", "--env", self.env, "--package", self.package()).returncode, 0)
        result, text = self.package_list(self.LIST, "\r\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(text.count("\r\n"), 4)
        self.assertNotIn("\n", text.replace("\r\n", ""))
        self.assertIn("py311qt6habc_2_fission180", text)

    def test_package_list_is_right_with_conda_forges_pivy(self):
        result, text = self.package_list(self.LIST)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(text, self.LIST)

    def test_package_list_without_a_pivy_line_fails_and_changes_nothing(self):
        self.assertEqual(self.tool("install", "--env", self.env, "--package", self.package()).returncode, 0)
        text = self.LIST.replace("pivy ", "pivx ")
        result, after = self.package_list(text)
        self.assertEqual(result.returncode, 1)
        self.assertIn("0 pivy lines, expected 1", result.stdout)
        self.assertEqual(after, text)


if __name__ == "__main__":
    unittest.main()
