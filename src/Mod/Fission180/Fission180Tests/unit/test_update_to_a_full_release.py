# SPDX-License-Identifier: LGPL-2.1-or-later
"""From 0.1.0-beta.5.0 to a full release that brings a program of its own (0.1.0-beta.6.0, the renderer):
"Update now" must take the whole installer or AppImage, never the small update, which holds Mod/Fission180
only. The release's data has the shape of the real 0.1.0-beta.5.0 one (its files, its core id). What decides
is the core id, so tools/fission180/core_id.sh is run on a small repository too: what it must count, and
what it must not."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

from fission180 import android_update_core, update_core

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), *[".."] * 5))
SCRIPT = os.path.join(ROOT, "tools", "fission180", "core_id.sh")
OLD = {"version": "0.1.0-beta.5.0", "core": "5e77b15822"}


def release(version, core):
    names = {
        "installer": "Fission180_v%s-Windows-x86_64-py311-installer.exe" % version,
        "portable": "Fission180_v%s-Windows-x86_64-py311.7z" % version,
        "appimage": "Fission180_v%s-Linux-x86_64-py311.AppImage" % version,
        "module": "Fission180-quick-update-v%s.zip" % version,
        "apk": "Fission180_v%s-Android-arm64.apk" % version,
    }
    tag = "fission180-v" + version
    page = "https://github.com/Luca0422git/Fission-180/releases/"
    manifest = {
        "version": version, "tag": tag, "core": core, "date": "2026-12-25", "notes_url": page + "tag/" + tag,
        "assets": names, "sha256": {name: "ab" * 32 for name in names.values()}, "summary": "Forms and pictures.",
    }  # fmt: skip
    listed = [{"name": n, "size": 7, "browser_download_url": page + "download/%s/%s" % (tag, n)}
              for n in list(names.values()) + ["fission180-release.json"]]  # fmt: skip
    return {"tag_name": tag, "prerelease": True, "draft": False, "html_url": page + "tag/" + tag,
            "assets": listed}, manifest, names  # fmt: skip


def offered(version, core):
    data, manifest, names = release(version, core)

    def get(url, *_args, **_kwargs):
        return json.dumps(manifest if url.endswith("fission180-release.json") else [data]).encode()

    return update_core.check(OLD["version"], "beta", get=get), names, get


WINDOWS = [{"os": "windows", "kind": k, "home": "C:\\Fission180"} for k in ("installed", "portable")]
APPIMAGE = {"os": "linux", "kind": "appimage", "home": "/tmp/m", "target": "/home/a/F.AppImage", "writable": True}


class FromBeta5(unittest.TestCase):
    def found(self, version, core):
        result, names, get = offered(version, core)
        return result.get("release") if isinstance(result, dict) and "release" in result else result, names, get

    def test_a_new_program_is_the_whole_download(self):
        entry, names, _get = self.found("0.1.0-beta.6.0", "0123456789")
        for layout in WINDOWS:
            plan = update_core.plan(OLD, entry, layout)
            self.assertEqual((plan["kind"], plan["asset"]), ("installer", names["installer"]), layout)
        plan = update_core.plan(OLD, entry, APPIMAGE)
        self.assertEqual((plan["kind"], plan["asset"]), ("appimage", names["appimage"]))

    def test_so_is_a_later_patch_of_it(self):
        """Who skipped beta.6.0 and is offered its patch, beta.6.0.1, lacks the renderer as well."""
        entry, names, _get = self.found("0.1.0-beta.6.0.1", "0123456789")
        for layout in WINDOWS:
            self.assertEqual(update_core.plan(OLD, entry, layout)["asset"], names["installer"])

    def test_the_same_program_is_still_the_small_one(self):
        entry, names, _get = self.found("0.1.0-beta.5.1", OLD["core"])
        self.assertEqual(update_core.plan(OLD, entry, WINDOWS[0])["asset"], names["module"])

    def test_the_headset_gets_the_app(self):
        _entry, names, get = self.found("0.1.0-beta.6.0", "0123456789")
        got = android_update_core.check(OLD["version"], "beta", get=get)
        self.assertIn(names["apk"], json.dumps(got))
        self.assertNotIn("AppImage", json.dumps(got))


@unittest.skipIf(os.name == "nt", "the script runs on the release's Linux machine only")
@unittest.skipUnless(shutil.which("git") and shutil.which("bash") and os.path.isfile(SCRIPT), "no git here")
class CoreId(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo, True)
        self.git("init", "-q")
        self.start = self.change("src/App/x.cpp")

    def git(self, *args):
        who = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "-C", self.repo] + who + list(args), check=True, capture_output=True)

    def change(self, path):
        """A commit that changes `path`; the core id after it."""
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "a", encoding="utf-8") as handle:
            handle.write("x\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", path)
        return subprocess.run(["bash", SCRIPT], cwd=self.repo, check=True, capture_output=True, text=True).stdout

    def test_what_only_a_full_build_brings_changes_it(self):
        now = self.start
        for path in ("package/rattler-build/windows/create_bundle.sh", "package/rattler-build/linux/create_bundle.sh",
                     "tools/fission180/render/build_renderer.py", "tools/fission180/pivy/a.patch",
                     "src/Mod/Part/a.cpp", "pixi.lock"):  # fmt: skip
            new = self.change(path)
            self.assertNotEqual(new, now, path)
            now = new

    def test_what_a_patch_brings_does_not(self):
        for path in ("src/Mod/Fission180/fission180/a.py", "src/Mod/Fission180/VERSION", "docs/a.md",
                     "package/WindowsInstaller/setup/install.nsh"):  # fmt: skip
            self.assertEqual(self.change(path), self.start, path)


if __name__ == "__main__":
    unittest.main()
