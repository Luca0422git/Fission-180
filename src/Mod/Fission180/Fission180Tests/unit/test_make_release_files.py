# SPDX-License-Identifier: LGPL-2.1-or-later
"""tools/fission180/make_release_files.py: the release's notes, fission180-release.json and
SHA256SUMS.txt (brief beta-release.md R3). Runs without FreeCAD, on temp-folder fixtures: the real
CHANGELOG.md and docs/fission180/smartscreen.md are written by other work and may be absent."""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
REPO = os.path.abspath(os.path.join(ROOT, "..", "..", ".."))
TOOL = os.path.join(REPO, "tools", "fission180", "make_release_files.py")

from fission180 import __version__, update_core as uc  # noqa: E402


def load_tool():
    if not os.path.isfile(TOOL):
        raise unittest.SkipTest("tools/ is not here (an installed Fission 180)")
    spec = importlib.util.spec_from_file_location("make_release_files", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CHANGELOG = """# Changelog

Newest first.

## [0.1.0-beta.2] - 2026-11-01

### Fixed
- The thing that was broken.

## 0.1.0-beta - 2026-10-20

First public beta.

### Sketching
- Lines, circles, the palette.

## 0.0.9 (never released)

- Old.
"""

SMARTSCREEN = """# Windows protected your PC

Fission 180 is not signed with a paid certificate, so Windows is careful.

1. Click **More info**.
2. Click **Run anyway**.
"""


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tool = load_tool()
        self.tmp = tempfile.mkdtemp(prefix="fission180-release-")
        self.assets = os.path.join(self.tmp, "assets")
        self.contents = {}
        for sub, name, data in (
            ("a", "Fission180_0.1.0-beta-Windows-x86_64-py311-installer.exe", b"installer bytes"),
            ("a", "Fission180_0.1.0-beta-Windows-x86_64-py311-installer.exe-SHA256.txt", b"checksum file"),
            ("b", "Fission180_0.1.0-beta-Windows-x86_64-py311.7z", b"portable bytes"),
            ("b", "Fission180_0.1.0-beta-Windows-x86_64-py311.7z-SHA256.txt", b"checksum file"),
            ("c", "Fission180_0.1.0-beta-Linux-x86_64-py311.AppImage", b"appimage bytes"),
            ("d", "Fission180-quick-update-0.1.0-beta.zip", b"module bytes"),
        ):
            os.makedirs(os.path.join(self.assets, sub), exist_ok=True)
            with open(os.path.join(self.assets, sub, name), "wb") as handle:
                handle.write(data)
            self.contents[name] = data

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def build(self, tag="fission180-v0.1.0-beta", **kw):
        args = dict(
            tag=tag, core="abc1234", date="2026-10-20", repo="Luca0422git/Fission-180",
            files=self.tool.find_assets(self.assets), changelog=CHANGELOG,
            smartscreen=SMARTSCREEN, require_all=True,
        )  # fmt: skip
        args.update(kw)
        return self.tool.build_all(**args)


class Files(Fixture):
    def test_roles_by_name(self):
        c = self.tool.classify
        self.assertEqual(c("Fission180_x-installer.exe"), "installer")
        self.assertEqual(c("Fission180_x.7z"), "portable")
        self.assertEqual(c("Fission180_x.AppImage"), "appimage")
        # the packaging tool sits next to the AppImage in the build folder: never a release file
        self.assertEqual(c("appimagetool-x86_64.AppImage"), "")
        self.assertEqual(c("Fission180-quick-update-x.zip"), "module")
        for other in ("Fission180_x-installer.exe-SHA256.txt", "Fission180_x.7z-SHA256.txt", "other.zip", "README.md"):
            self.assertEqual(c(other), "", other)

    def test_find_assets_looks_in_every_subfolder_and_skips_checksum_files(self):
        found = self.tool.find_assets(self.assets)
        self.assertEqual(sorted(found), ["appimage", "installer", "module", "portable"])

    def test_the_android_app_is_an_optional_role(self):
        c = self.tool.classify
        self.assertEqual(c("Fission180_v0.1.0-beta.4.5.0-Android-arm64.apk"), "apk")
        self.assertEqual(c("fission180-fission.apk"), "")  # (the build machine's own name)
        self.assertEqual(c("Fission180_v0.1.0-beta.4.5.0-Android-arm64.apk-SHA256.txt"), "")
        self.assertIn("apk", self.tool.ROLES)
        self.assertNotIn("apk", self.tool.REQUIRED_ROLES)
        # a release from a tag without the app: nothing missing (require_all)
        made = self.build()
        self.assertNotIn("apk", json.loads(made["fission180-release.json"])["assets"])
        self.assertNotIn(".apk", made["release-notes.md"])

    def test_a_release_with_the_android_app(self):
        os.makedirs(os.path.join(self.assets, "e"))
        name = "Fission180_v0.1.0-beta-Android-arm64.apk"
        with open(os.path.join(self.assets, "e", name), "wb") as handle:
            handle.write(b"apk bytes")
        made = self.build()
        data = json.loads(made["fission180-release.json"])
        self.assertEqual(data["assets"]["apk"], name)
        self.assertEqual(data["sha256"][name], hashlib.sha256(b"apk bytes").hexdigest())
        self.assertIn(name, made["SHA256SUMS.txt"])
        notes = made["release-notes.md"]
        self.assertIn("**Meta Quest, Android phones and tablets:** `%s`" % name, notes)
        self.assertIn("in the headset's browser", notes)  # (installed in the headset: no PC)
        self.assertNotIn("adb", notes)
        self.assertIn("**Update now** has the browser download the new `.apk`", notes)
        # what an installed Fission 180's updater reads of it: the roles it knows, the app left out
        read = uc.parse_manifest(made["fission180-release.json"].encode())
        self.assertEqual(sorted(read["assets"]), ["appimage", "installer", "module", "portable"])
        self.assertEqual(read["version"], "0.1.0-beta")

    def test_two_files_of_one_role_is_an_error(self):
        with open(os.path.join(self.assets, "a", "other-installer.exe"), "wb") as handle:
            handle.write(b"x")
        with self.assertRaises(self.tool.ReleaseFilesError):
            self.tool.find_assets(self.assets)


class Changelog(Fixture):
    def test_the_section_of_a_version(self):
        text = self.tool.changelog_section(CHANGELOG, "0.1.0-beta")
        self.assertTrue(text.startswith("First public beta."))
        self.assertIn("### Sketching", text)
        self.assertIn("Lines, circles, the palette.", text)
        self.assertNotIn("The thing that was broken", text)
        self.assertNotIn("Old.", text)

    def test_beta_2_is_not_found_by_beta_and_the_other_way_round(self):
        text = self.tool.changelog_section(CHANGELOG, "0.1.0-beta.2")
        self.assertIn("The thing that was broken", text)
        self.assertNotIn("First public beta", text)
        only_beta_2 = "## [0.1.0-beta.2] - x\n\n- two\n"
        self.assertIsNone(self.tool.changelog_section(only_beta_2, "0.1.0-beta"))
        self.assertIsNone(self.tool.changelog_section("## 0.1.0-beta\n\n- x\n", "0.1.0"))
        self.assertIsNone(self.tool.changelog_section("## 0.1.0\n\n- x\n", "0.1.0-beta"))

    def test_heading_styles(self):
        for heading in ("## 0.1.0-beta", "## [0.1.0-beta]", "## v0.1.0-beta (2026-10-20)",
                        "## 0.1.0-beta - 2026-10-20", "##   [0.1.0-beta](https://x/y) - date",
                        "## fission180-v0.1.0-beta"):  # fmt: skip
            got = self.tool.changelog_section("%s\n\nbody text\n\n## 0.0.1\n\nold\n" % heading, "0.1.0-beta")
            self.assertEqual(got, "body text", heading)

    def test_windows_line_endings_work(self):
        text = CHANGELOG.replace("\n", "\r\n")
        self.assertIn("First public beta.", self.tool.changelog_section(text, "0.1.0-beta"))

    def test_no_section_junk_and_an_empty_section(self):
        self.assertIsNone(self.tool.changelog_section(CHANGELOG, "9.9.9"))
        self.assertIsNone(self.tool.changelog_section(CHANGELOG, "junk"))
        self.assertIsNone(self.tool.changelog_section(None, "0.1.0-beta"))
        self.assertIsNone(self.tool.changelog_section("## 0.1.0-beta\n\n## 0.0.1\n- x\n", "0.1.0-beta"))
        self.assertIsNone(self.tool.changelog_section("", "0.1.0-beta"))

    def test_a_third_level_heading_does_not_end_the_section(self):
        got = self.tool.changelog_section("## 0.1.0-beta\n### Added\n- a\n### Fixed\n- b\n", "0.1.0-beta")
        self.assertIn("### Fixed", got)

    def test_smartscreen_block_takes_its_title_as_a_section_heading(self):
        block = self.tool.smartscreen_block(SMARTSCREEN)
        self.assertTrue(block.startswith("## Windows protected your PC\n"))
        self.assertIn("Run anyway", block)
        plain = self.tool.smartscreen_block("Just text.\n")
        self.assertTrue(plain.startswith("## Windows protected your PC\n\nJust text."))


class Built(Fixture):
    def test_the_json_has_the_briefs_shape_and_the_right_hashes(self):
        made = self.build()
        data = json.loads(made["fission180-release.json"])
        self.assertEqual(list(data), ["version", "tag", "core", "date", "notes_url", "assets", "sha256", "summary"])
        self.assertEqual(data["summary"], "First public beta.")  # (the Android app's update box shows it)
        self.assertEqual(data["version"], "0.1.0-beta")
        self.assertEqual(data["tag"], "fission180-v0.1.0-beta")
        self.assertEqual(data["core"], "abc1234")
        self.assertEqual(data["date"], "2026-10-20")
        self.assertEqual(data["notes_url"], "https://github.com/Luca0422git/Fission-180/releases/tag/fission180-v0.1.0-beta")
        self.assertEqual(sorted(data["assets"]), ["appimage", "installer", "module", "portable"])
        self.assertEqual(data["assets"]["module"], "Fission180-quick-update-0.1.0-beta.zip")
        self.assertEqual(len(data["sha256"]), 4)
        for name, digest in data["sha256"].items():
            self.assertEqual(digest, hashlib.sha256(self.contents[name]).hexdigest(), name)

    def test_what_the_update_check_reads_comes_back_whole(self):
        # the json is what update_core reads: the same names, hashes and core
        manifest = uc.parse_manifest(self.build()["fission180-release.json"])
        self.assertIsNotNone(manifest)
        self.assertEqual(manifest["core"], "abc1234")
        self.assertEqual(len(manifest["sha256"]), 4)
        release = {
            "version": "0.1.0-beta", "tag": "fission180-v0.1.0-beta", "prerelease": True,
            "page": "https://example.org/r", "manifest": manifest, "sizes": {},
            "assets": {n: "https://example.org/dl/" + n for n in manifest["sha256"]},
        }  # fmt: skip
        layout = {"os": "windows", "kind": "installed", "home": "C:\\Program Files\\Fission180"}
        same = uc.plan({"version": "0.0.1", "core": "abc1234"}, release, layout)
        self.assertEqual((same["kind"], same["asset"]), ("module", "Fission180-quick-update-0.1.0-beta.zip"))
        other = uc.plan({"version": "0.0.1", "core": "zzz"}, release, layout)
        self.assertEqual(other["kind"], "installer")

    def test_the_summary_is_one_plain_line_of_what_changed(self):
        line = self.tool.summary_line
        self.assertEqual(line("**A VR patch for the Quest: the right-click menu.** All in Fission 180's own\nfiles."),
                         "A VR patch for the Quest: the right-click menu.")
        self.assertEqual(line("First public beta. More text\non two lines.\n\n### Sketching\n- Lines."), "First public beta.")
        self.assertEqual(line("### Fixed\n- The thing that was `broken`.\n- Another."), "The thing that was broken.")
        self.assertEqual(line("See [the docs](https://example.org) now."), "See the docs now.")
        # a bold label is not the news: the sentence after it is (0.1.0-beta.7.0.1 said "A small update:")
        self.assertEqual(line("**A small update:** Cancel always stops an import. Only Fission 180's own files changed."),
                         "Cancel always stops an import.")
        self.assertEqual(line("**A quick update:** only the\nmenu. More."), "Only the menu.")
        self.assertEqual(line("**A small update:**"), "A small update:")
        long = line("word " * 100)
        self.assertLessEqual(len(long), 160)
        self.assertTrue(long.endswith("..."))
        self.assertEqual(line(""), "")
        self.assertEqual(line(None), "")
        # no summary: the key is left out (what older updaters read stays the same)
        data = json.loads(self.tool.release_json("1.0", "fission180-v1.0", "c", "d", "o/r", {}, {}))
        self.assertNotIn("summary", data)

    def test_sha256sums_is_the_sha256sum_format(self):
        lines = self.build()["SHA256SUMS.txt"].splitlines()
        self.assertEqual(len(lines), 4)
        self.assertEqual(lines, sorted(lines, key=lambda l: l.split("  ", 1)[1]))
        for line in lines:
            digest, name = line.split("  ", 1)
            self.assertEqual(digest, hashlib.sha256(self.contents[name]).hexdigest())
        self.assertFalse(any("SHA256.txt" in line for line in lines))

    def test_the_notes_have_every_part(self):
        notes = self.build()["release-notes.md"]
        self.assertTrue(notes.startswith("First public beta."))  # the changelog section first
        self.assertIn("### Sketching", notes)
        self.assertNotIn("The thing that was broken", notes)  # not another version's
        self.assertIn("## Which file do I download?", notes)
        self.assertIn("-installer.exe` (the installer)", notes)
        self.assertIn("## Windows protected your PC", notes)
        self.assertIn("**Run anyway**", notes)  # the fixed text, whole
        self.assertIn("## How to update", notes)
        self.assertIn("Help > Check for Updates", notes)
        self.assertIn("## Checksums (SHA-256)", notes)
        self.assertIn(hashlib.sha256(self.contents["Fission180_0.1.0-beta-Windows-x86_64-py311.7z"]).hexdigest(), notes)
        self.assertIn("Get-FileHash", notes)
        self.assertTrue(notes.endswith("\n"))

    def test_a_release_without_a_build_says_so_first(self):
        plain = self.build()["release-notes.md"]
        self.assertNotIn("A patch release", plain)
        self.assertNotIn("program.**", plain)
        notes = self.build(patch_of="0.0.9-beta")["release-notes.md"]
        self.assertTrue(notes.startswith("**Built on 0.0.9-beta's program.**"))
        self.assertIn("since 0.0.9-beta", notes)
        self.assertIn("Update now", notes)
        self.assertIn("First public beta.", notes)  # the changelog section follows

    def test_only_a_patch_number_is_called_a_patch_release(self):
        note = self.tool.patch_note("0.1.0-beta.2.1", "0.1.0-beta.2")
        self.assertTrue(note.startswith("**A patch release.**"))
        self.assertIn("installs 0.1.0-beta.2.1", note)
        # a new beta with no change to the compiled program (0.1.0-beta.3)
        note = self.tool.patch_note("0.1.0-beta.3", "0.1.0-beta.2")
        self.assertTrue(note.startswith("**Built on 0.1.0-beta.2's program.**"))
        self.assertNotIn("patch release", note)
        self.assertIn("installs 0.1.0-beta.3", note)
        # 0.1.0-beta.20 is not a patch of 0.1.0-beta.2
        self.assertFalse(self.tool.patch_note("0.1.0-beta.20", "0.1.0-beta.2").startswith("**A"))

    def test_the_notes_of_the_smartscreen_text_come_from_the_file_given(self):
        notes = self.build(smartscreen="# Windows protected your PC\n\nA different sentence here.\n")["release-notes.md"]
        self.assertIn("A different sentence here.", notes)
        self.assertNotIn("Run anyway", notes)

    def test_a_dry_run_of_one_platform_leaves_out_what_is_missing(self):
        files = {k: v for k, v in self.tool.find_assets(self.assets).items() if k in ("installer", "portable")}
        made = self.build(files=files, require_all=False)
        data = json.loads(made["fission180-release.json"])
        self.assertEqual(sorted(data["assets"]), ["installer", "portable"])
        self.assertNotIn("Linux", made["release-notes.md"])
        with self.assertRaises(self.tool.ReleaseFilesError) as caught:
            self.build(files=files, require_all=True)
        self.assertIn("appimage", str(caught.exception))

    def test_a_beta_two_tag_uses_its_own_section(self):
        made = self.build(tag="fission180-v0.1.0-beta.2")
        self.assertIn("The thing that was broken", made["release-notes.md"])
        self.assertEqual(json.loads(made["fission180-release.json"])["version"], "0.1.0-beta.2")


class Problems(Fixture):
    def test_each_problem_says_what_is_wrong(self):
        cases = [
            (dict(changelog=None), "CHANGELOG.md is missing"),
            (dict(changelog="## 0.0.1\n- x\n"), "no section for 0.1.0-beta"),
            (dict(smartscreen=None), "smartscreen.md is missing"),
            (dict(core=""), "core id"),
            (dict(core="  "), "core id"),
            (dict(tag="v0.1.0-beta"), "not a release tag"),
            (dict(tag="nonsense"), "not a release tag"),
            (dict(files={}), "no release files"),
        ]
        for kw, words in cases:
            with self.assertRaises(self.tool.ReleaseFilesError, msg=words) as caught:
                self.build(**kw)
            self.assertIn(words, str(caught.exception))

    def run_main(self, *extra, changelog=CHANGELOG, smartscreen=SMARTSCREEN):
        paths = {}
        for name, text in (("CHANGELOG.md", changelog), ("smartscreen.md", smartscreen)):
            paths[name] = os.path.join(self.tmp, name)
            if os.path.exists(paths[name]):
                os.remove(paths[name])
            if text is not None:
                with open(paths[name], "w", encoding="utf-8") as handle:
                    handle.write(text)
        out = os.path.join(self.tmp, "out")
        argv = [
            "--tag", "fission180-v0.1.0-beta", "--core", "abc1234", "--assets", self.assets, "--out", out,
            "--date", "2026-10-20", "--changelog", paths["CHANGELOG.md"], "--smartscreen", paths["smartscreen.md"],
        ] + list(extra)  # fmt: skip
        err, text = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(text):
            code = self.tool.main(argv)
        return code, err.getvalue(), out

    def test_the_command_line_writes_the_three_files(self):
        code, err, out = self.run_main("--require-all")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(sorted(os.listdir(out)), ["SHA256SUMS.txt", "fission180-release.json", "release-notes.md"])
        with open(os.path.join(out, "fission180-release.json"), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["core"], "abc1234")

    def test_the_list_of_files_to_attach(self):
        listing = os.path.join(self.tmp, "attach.txt")
        code, err, out = self.run_main("--require-all", "--list-file", listing)
        self.assertEqual((code, err), (0, ""))
        with open(listing, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
        names = [os.path.basename(line) for line in lines]
        self.assertEqual(len(lines), 6)
        self.assertIn("fission180-release.json", names)
        self.assertIn("SHA256SUMS.txt", names)
        self.assertNotIn("release-notes.md", names)  # (the notes are the release's text)
        self.assertFalse(any(n.endswith("-SHA256.txt") and n != "SHA256SUMS.txt" for n in names))
        for line in lines:
            self.assertTrue(os.path.isfile(line), line)

    def test_the_command_line_stops_with_a_clear_message_when_a_text_is_missing(self):
        code, err, out = self.run_main(changelog=None)
        self.assertEqual(code, 1)
        self.assertIn("[Fission 180] make_release_files: CHANGELOG.md is missing", err)
        self.assertFalse(os.path.exists(out))
        code, err, _out = self.run_main(smartscreen=None)
        self.assertEqual(code, 1)
        self.assertIn("smartscreen.md is missing", err)
        code, err, _out = self.run_main(changelog="## 0.0.1\n- x\n")
        self.assertEqual(code, 1)
        self.assertIn("no section for 0.1.0-beta", err)


class RealFiles(unittest.TestCase):
    """The real CHANGELOG.md and smartscreen.md (written by the docs work): when they exist,
    the release job must be able to use them."""

    def test_the_changelog_has_a_section_for_this_version(self):
        tool = load_tool()
        path = os.path.join(REPO, "CHANGELOG.md")
        if not os.path.isfile(path):
            self.skipTest("CHANGELOG.md is not written yet")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIsNotNone(tool.changelog_section(text, __version__), "no section for %s" % __version__)

    def test_smartscreen_text_is_not_empty(self):
        tool = load_tool()
        path = os.path.join(REPO, "docs", "fission180", "smartscreen.md")
        if not os.path.isfile(path):
            self.skipTest("smartscreen.md is not written yet")
        with open(path, encoding="utf-8") as handle:
            self.assertGreater(len(tool.smartscreen_block(handle.read())), 80)


class CoreId(unittest.TestCase):
    """tools/fission180/core_id.sh in a throw-away git repository."""

    def test_the_id_is_the_last_commit_of_the_compiled_part_only(self):
        import subprocess

        script = os.path.join(REPO, "tools", "fission180", "core_id.sh")
        if not os.path.isfile(script) or shutil.which("git") is None:
            self.skipTest("no tools/ or no git here")
        tmp = tempfile.mkdtemp(prefix="fission180-core-")
        try:
            def git(*args):
                return subprocess.run(
                    ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"] + list(args),
                    cwd=tmp, check=True, capture_output=True, text=True,
                ).stdout.strip()  # fmt: skip

            def commit(path, text):
                full = os.path.join(tmp, path)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "a", encoding="utf-8") as handle:
                    handle.write(text)
                git("add", "-A")
                git("commit", "-q", "-m", "change " + path)
                return git("rev-parse", "--short", "HEAD")

            git("init", "-q")
            os.makedirs(os.path.join(tmp, "tools", "fission180"))
            shutil.copy(script, os.path.join(tmp, "tools", "fission180", "core_id.sh"))
            cpp = commit("src/Gui/Main.cpp", "int main(){}\n")

            def core():
                return subprocess.run(
                    ["bash", os.path.join(tmp, "tools", "fission180", "core_id.sh")],
                    cwd=tmp, capture_output=True, text=True,
                )  # fmt: skip

            self.assertEqual(core().stdout.strip(), cpp)
            commit("src/Mod/Fission180/fission180/x.py", "x = 1\n")
            commit("src/Mod/Fission180/VERSION", "0.1.0-beta.2\n")
            commit("docs/fission180/a.md", "text\n")
            self.assertEqual(core().stdout.strip(), cpp, "Fission 180's own files and docs do not change the core")
            commit("package/WindowsInstaller/x.nsi", "x\n")
            self.assertEqual(core().stdout.strip(), cpp, "the installer's scripts do not change the core")
            pkg = commit("package/rattler-build/recipe.yaml", "x\n")
            self.assertEqual(core().stdout.strip(), pkg)
            cmake = commit("CMakeLists.txt", "x\n")
            self.assertEqual(core().stdout.strip(), cmake)
            pivy = commit("tools/fission180/pivy/recipe.yaml", "x\n")
            self.assertEqual(core().stdout.strip(), pivy, "the full build compiles pivy from tools/fission180/pivy")
            commit("tools/fission180/run_tests.sh", "x\n")
            self.assertEqual(core().stdout.strip(), pivy, "other tools do not change the core")
            # a shallow clone cannot know: it must say so instead of printing a wrong id
            shallow = os.path.join(tmp, "shallow")
            subprocess.run(["git", "clone", "-q", "--depth", "1", "file://" + tmp, shallow], check=True, capture_output=True)
            result = subprocess.run(["bash", os.path.join(shallow, "tools", "fission180", "core_id.sh")], cwd=shallow, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("shallow", result.stderr)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()


class Lines(Fixture):
    """Update lines: a test line's tag has its own prefix, made with --line (a pretend test line:
    since VR joined the main line in 0.1.0-beta.4.5.0 Fission 180 is the only one); the VR line
    ended and nothing is released on it any more."""

    def setUp(self):
        super().setUp()
        lines = self.tool.version_core.LINES
        lines["experimental-test"] = {"prefix": "fission180-exp-test-v", "label": "Experimental: Test"}
        self.addCleanup(lines.pop, "experimental-test", None)

    def test_a_test_line_tag_with_its_line(self):
        made = self.build(tag="fission180-exp-test-v0.1.0-beta", line="experimental-test")
        self.assertIn('"tag": "fission180-exp-test-v0.1.0-beta"', made["fission180-release.json"])

    def test_a_test_line_tag_without_its_line_is_refused(self):
        with self.assertRaises(self.tool.ReleaseFilesError):
            self.build(tag="fission180-exp-test-v0.1.0-beta")

    def test_a_main_tag_on_the_test_line_is_refused(self):
        with self.assertRaises(self.tool.ReleaseFilesError):
            self.build(tag="fission180-v0.1.0-beta", line="experimental-test")

    def test_nothing_is_released_on_the_vr_line_any_more(self):
        for tag in ("fission180-exp-vr-v0.1.0-beta", "fission180-v0.1.0-beta"):
            with self.assertRaises(self.tool.ReleaseFilesError) as caught:
                self.build(tag=tag, line="experimental-vr")
            self.assertIn("ended", str(caught.exception))
        with self.assertRaises(self.tool.ReleaseFilesError):
            self.build(tag="fission180-exp-vr-v0.1.0-beta")
