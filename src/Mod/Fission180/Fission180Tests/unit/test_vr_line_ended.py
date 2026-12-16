"""VR joined the main line, as a beta, in 0.1.0-beta.4.5.0, and the Experimental: VR update line
ended (version_core.RETIRED_LINES).

ShippedVrInstall / ShippedMainInstall: what installs in the field see once 0.1.0-beta.4.5.0 is
published, with the rules they run (Fission180Tests/fixtures/shipped_update_rules: every release
from 0.1.0-beta.4.3.2 to 4.4.1 and every VR-line release has exactly these). NewRules: what this
version and later ones do. The same answers in words: docs/fission180/quick-update.md, "The VR
line ended".
"""

import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import fission180  # noqa: E402
from fission180 import update_core as uc, version_core as vc  # noqa: E402
from Fission180Tests.fixtures.shipped_update_rules import (  # noqa: E402
    update_core as old_uc,
    version_core as old_vc,
)

VR = "experimental-vr"
VR4 = "0.1.0-beta.4.3.2.vr.4"
V450 = "0.1.0-beta.4.5.0"
WINDOWS = {"os": "windows", "kind": "installed", "home": "C:\\Program Files\\Fission180"}
APPIMAGE = {"os": "linux", "kind": "appimage", "home": "/tmp/.mount_x", "target": "/home/a/F.AppImage",
            "writable": True}  # fmt: skip
# the real core ids (tools/fission180/core_id.sh): vr.4's build, and the merge's (VR's last C++
# commit, after vr.4); 4.4.1's is 068554cd1d
CORE_VR4 = "e2eba5fef9"
CORE_450 = "cac9877a23"


def entry(tag):
    """A GitHub release entry with the files a release has (names as fake_github's)."""
    version = vc.canonical(tag)
    names = {
        "installer": "Fission180_v%s-Windows-x86_64-py311-installer.exe" % version,
        "module": "Fission180-quick-update-v%s.zip" % version,
        "appimage": "Fission180_v%s-Linux-x86_64-py311.AppImage" % version,
    }
    files = list(names.values()) + ["fission180-release.json"]
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": True,
        "html_url": "https://github.com/x/y/releases/tag/%s" % tag,
        "assets": [
            {"name": n, "browser_download_url": "https://example.org/%s/%s" % (tag, n), "size": 10} for n in files
        ],
    }


def manifest(tag, core):
    """The fission180-release.json of a release: for a VR-line copy of 4.5.0 (the bridge below)
    the very file of fission180-v0.1.0-beta.4.5.0, so its tag says the main one."""
    version = vc.canonical(tag)
    names = {
        "installer": "Fission180_v%s-Windows-x86_64-py311-installer.exe" % version,
        "module": "Fission180-quick-update-v%s.zip" % version,
        "appimage": "Fission180_v%s-Linux-x86_64-py311.AppImage" % version,
    }
    return json.dumps(
        {
            "version": version,
            "tag": "fission180-v" + version,
            "core": core,
            "date": "2026-12-20",
            "notes_url": "https://github.com/x/y/releases/tag/fission180-v" + version,
            "assets": names,
            "sha256": {n: "a" * 64 for n in names.values()},
        }
    ).encode()


VR_RELEASES = [entry("fission180-exp-vr-v0.1.0-beta.4.3.2.vr.4"), entry("fission180-exp-vr-v0.1.0-beta.4.3.2.vr.3.1"),
               entry("fission180-exp-vr-v0.1.0-beta.4.3.2.vr.3")]  # fmt: skip
MAIN_RELEASES = [entry("fission180-v0.1.0-beta.4.5.0"), entry("fission180-v0.1.0-beta.4.4.1"),
                 entry("fission180-v0.1.0-beta.4.4.0")]  # fmt: skip
# One last release on the VR line: 4.5.0's own files (and its fission180-release.json) under a VR tag
BRIDGE = entry("fission180-exp-vr-v0.1.0-beta.4.5.0")
CORES = {"0.1.0-beta.4.5.1": CORE_450, "0.1.0-beta.4.5.0": CORE_450, "0.1.0-beta.4.4.1": "068554cd1d",
         "0.1.0-beta.4.4.0": "4c0re440", "0.1.0-beta.4.9.0.vr.1": "vrcore9", VR4: CORE_VR4,
         "0.1.0-beta.4.3.2.vr.3.1": "vrcore31", "0.1.0-beta.4.3.2.vr.3": "vrcore3"}  # fmt: skip


def check(rules, entries, installed, channel, line, installed_line):
    """``rules``.check against a GitHub that lists ``entries`` (newest first, main and VR mixed
    as GitHub lists them) and serves each release's fission180-release.json."""
    body = json.dumps(entries).encode()

    def get(url, **_kw):
        if url.endswith("/fission180-release.json"):
            tag = url.split("/")[-2]
            return manifest(tag, CORES[vc.canonical(tag)])
        return body

    return rules.check(installed, channel, get=get, line=line, installed_line=installed_line)


def mixed(*extra):
    """GitHub's list, newest first: 4.5.0, the VR releases, 4.4.x."""
    return [MAIN_RELEASES[0]] + list(extra) + VR_RELEASES + MAIN_RELEASES[1:]


class ShippedVrInstall(unittest.TestCase):
    """An installed 0.1.0-beta.4.3.2.vr.4 (LINE experimental-vr; Updates from: Experimental: VR,
    its own line, whether chosen or by default)."""

    def test_on_its_own_line_it_never_sees_main_releases(self):
        got = check(old_uc, mixed(), VR4, old_uc.BETA, VR, VR)
        self.assertEqual(got["status"], "current")  # "Experimental: VR ...vr.4 is up to date."
        self.assertEqual([r["line"] for r in old_uc.parse_releases(mixed(), VR)], [VR] * 3)

    def test_it_orders_its_version_and_main_versions_correctly(self):
        for rules in (old_vc, vc):
            self.assertTrue(rules.newer(V450, VR4))
            self.assertTrue(rules.newer("0.1.0-beta.4.4.1", VR4))
            self.assertTrue(rules.newer(VR4, "0.1.0-beta.4.3.2.1"))
            self.assertTrue(rules.newer(VR4, "0.1.0-beta.4.3.2.vr.3.1"))

    def test_updates_from_fission_180_offers_the_newest_main_release(self):
        # Preferences > General > Updates > Updates from: Fission 180 (shown on every VR build)
        got = check(old_uc, mixed(), VR4, old_uc.STABLE, "main", VR)
        self.assertEqual((got["status"], got["release"]["version"]), ("switch", V450))

    def test_the_switch_is_the_full_installer_or_the_appimage_never_the_quick_update(self):
        got = check(old_uc, mixed(), VR4, old_uc.BETA, "main", VR)
        installed = {"version": VR4, "core": CORE_450, "line": VR}  # (even with the same core)
        self.assertEqual(old_uc.plan(installed, got["release"], WINDOWS)["kind"], "installer")
        self.assertEqual(old_uc.plan(installed, got["release"], APPIMAGE)["kind"], "appimage")

    def test_one_last_vr_line_release_of_4_5_0_reaches_it_by_itself(self):
        got = check(old_uc, mixed(BRIDGE), VR4, old_uc.BETA, VR, VR)
        self.assertEqual((got["status"], got["release"]["version"]), ("newer", V450))
        self.assertIsNotNone(got["release"]["manifest"])  # (4.5.0's own json: its version matches)
        installed = {"version": VR4, "core": CORE_VR4, "line": VR}
        plan = old_uc.plan(installed, got["release"], WINDOWS)
        self.assertEqual(plan["kind"], "installer")  # the compiled part changed: the full installer
        self.assertTrue(plan["url"].startswith("https://example.org/fission180-exp-vr-v0.1.0-beta.4.5.0/"), plan)
        self.assertEqual(old_uc.plan(installed, got["release"], APPIMAGE)["kind"], "appimage")


class ShippedMainInstall(unittest.TestCase):
    """An installed 0.1.0-beta.4.4.1 (LINE main)."""

    def test_it_is_offered_4_5_0_as_the_full_installer(self):
        got = check(old_uc, mixed(BRIDGE), "0.1.0-beta.4.4.1", old_uc.BETA, "main", "main")
        self.assertEqual((got["status"], got["release"]["version"]), ("newer", V450))
        self.assertEqual(got["release"]["tag"], "fission180-v0.1.0-beta.4.5.0")
        installed = {"version": "0.1.0-beta.4.4.1", "core": "068554cd1d", "line": "main"}
        self.assertEqual(old_uc.plan(installed, got["release"], WINDOWS)["kind"], "installer")

    def test_vr_line_releases_are_never_on_its_main_line(self):
        tags = [r["tag"] for r in old_uc.parse_releases(mixed(BRIDGE), "main")]
        self.assertEqual(tags, [e["tag_name"] for e in MAIN_RELEASES])

    def test_one_that_chose_the_vr_line_gets_the_newest_vr_line_release(self):
        # (only with Diagnostics > Experimental update lines on and Updates from: Experimental: VR):
        # without the last VR-line release that is vr.4, an older program than its own 4.4.1
        got = check(old_uc, mixed(), "0.1.0-beta.4.4.1", old_uc.BETA, VR, "main")
        self.assertEqual((got["status"], got["release"]["version"]), ("switch", VR4))
        got = check(old_uc, mixed(BRIDGE), "0.1.0-beta.4.4.1", old_uc.BETA, VR, "main")
        self.assertEqual((got["status"], got["release"]["version"]), ("switch", V450))


class NewRules(unittest.TestCase):
    """0.1.0-beta.4.5.0 and later."""

    def test_fission_180_is_the_only_line_and_vr_tags_still_read(self):
        self.assertEqual(list(vc.LINES), ["main"])
        self.assertIn(VR, vc.RETIRED_LINES)
        self.assertEqual(vc.line_of("fission180-exp-vr-v" + VR4), VR)
        self.assertEqual(vc.canonical("fission180-exp-vr-v" + VR4), VR4)
        self.assertIsNone(vc.tag_for(V450, VR))  # nothing new is tagged on the VR line
        self.assertTrue(vc.retired(VR) and not vc.retired("main") and not vc.retired(None))

    def test_vr_line_releases_are_never_offered_even_with_higher_numbers(self):
        later_vr = entry("fission180-exp-vr-v0.1.0-beta.4.9.0.vr.1")
        got = check(uc, [later_vr] + mixed(BRIDGE), V450, uc.BETA, "main", "main")
        self.assertEqual(got["status"], "current")
        self.assertEqual({r["line"] for r in uc.parse_releases([later_vr] + mixed(BRIDGE))}, {"main"})

    def test_the_vr_line_named_anywhere_is_fission_180(self):
        # a LINE file or Updates from left saying experimental-vr (an install that came from vr.4)
        self.assertEqual(vc.clean_line(VR), "main")
        self.assertEqual(vc.line_label(VR), "Fission 180")
        newer = entry("fission180-v0.1.0-beta.4.5.1")
        got = check(uc, [newer] + mixed(BRIDGE), V450, uc.BETA, VR, VR)
        self.assertEqual((got["status"], got["release"]["version"]), ("newer", "0.1.0-beta.4.5.1"))
        self.assertEqual(got["release"]["line"], "main")
        # ... and a quick update of the main line applies (same line, same core)
        installed = {"version": V450, "core": CORE_450, "line": VR}
        self.assertEqual(uc.plan(installed, got["release"], WINDOWS)["kind"], "module")

    def test_a_line_file_saying_experimental_vr_is_the_main_line(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "LINE")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("experimental-vr\n")
        self.assertEqual(fission180.program_line(path), "main")

    def test_this_tree_is_on_the_main_line(self):
        with open(os.path.join(os.path.dirname(fission180.ROOT), "LINE"), "r", encoding="utf-8") as handle:
            self.assertEqual(handle.read().strip(), "main")
        self.assertEqual(fission180.program_line(), "main")


if __name__ == "__main__":
    unittest.main()
