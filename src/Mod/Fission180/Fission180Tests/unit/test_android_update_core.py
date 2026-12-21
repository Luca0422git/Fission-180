# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Android app's update check (fission180/android_update_core.py): which file is the app, the
version it offers, Later until a newer one, the words. Runs without FreeCAD; the network part talks
to the GUI tests' fake GitHub (Fission180Tests/gui/fake_github.py) on this computer's own address,
never to the internet."""

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import android_update_core as core  # noqa: E402
from fission180 import update_core as uc  # noqa: E402
from Fission180Tests.gui.fake_github import FakeGitHub  # noqa: E402

APK = "Fission180_v%s-Android-arm64.apk"


def release(version, apk=True, prerelease=True, extra=()):
    names = ["Fission180_v%s-Windows-x86_64-py311-installer.exe" % version, "fission180-release.json"]
    names += [APK % version] if apk else []
    names += list(extra)
    return {
        "tag_name": "fission180-v" + version, "draft": False, "prerelease": prerelease,
        "html_url": "https://github.com/Luca0422git/Fission-180/releases/tag/fission180-v" + version,
        "assets": [{"name": n, "browser_download_url": "https://example.org/%s/%s" % (version, n), "size": 7}
                   for n in names],
    }  # fmt: skip


def getter(listing, manifests=None, fail_manifest=None):
    """A stand-in for update_core.http_get: the releases list, then each release's json."""
    asked = []

    def get(url, version="", **_kw):
        asked.append(url)
        if url == uc.releases_url():
            return json.dumps(listing).encode()
        if fail_manifest is not None:
            raise fail_manifest
        for version_, text in (manifests or {}).items():
            if "/%s/" % version_ in url:
                return text.encode()
        raise uc.UpdateError("http", "GitHub answered HTTP 404.")

    get.asked = asked
    return get


class WhichFile(unittest.TestCase):
    def test_the_app_file_by_its_name(self):
        r = uc.parse_releases([release("0.1.0-beta.5")])[0]
        self.assertEqual(core.apk_name(r), APK % "0.1.0-beta.5")
        self.assertEqual(core.apk_name(uc.parse_releases([release("0.1.0-beta.5", apk=False)])[0]), "")
        self.assertEqual(core.apk_name({}), "")
        self.assertEqual(core.apk_name(None), "")

    def test_arm64_first_and_the_json_name_when_the_release_lists_it(self):
        other = "Fission180_v0.1.0-beta.5-Android-x86_64.apk"
        r = uc.parse_releases([release("0.1.0-beta.5", extra=[other])])[0]
        self.assertEqual(core.apk_name(r), APK % "0.1.0-beta.5")
        self.assertEqual(core.apk_name(r, other), other)
        self.assertEqual(core.apk_name(r, "Fission180_not_listed.apk"), APK % "0.1.0-beta.5")
        self.assertEqual(core.apk_name(r, "evil.exe"), APK % "0.1.0-beta.5")

    def test_only_fission_apks(self):
        self.assertTrue(core.is_apk("Fission180_v1-Android-arm64.apk"))
        for name in ("fission180-fission.apk", "Fission180_v1.apk-SHA256.txt", "Other.apk", None, 3):
            self.assertFalse(core.is_apk(name), name)


class Choose(unittest.TestCase):
    def test_the_newest_newer_release_with_an_app(self):
        listing = [release("0.1.0-beta.7", apk=False), release("0.1.0-beta.6"), release("0.1.0-beta.5")]
        got = core.choose(uc.parse_releases(listing), "0.1.0-beta.5", uc.BETA)
        self.assertEqual(got["version"], "0.1.0-beta.6")  # (7 has no app: a patch without one)

    def test_none_when_nothing_newer_has_an_app(self):
        listing = [release("0.1.0-beta.7", apk=False), release("0.1.0-beta.5")]
        self.assertIsNone(core.choose(uc.parse_releases(listing), "0.1.0-beta.5", uc.BETA))
        self.assertIsNone(core.choose(uc.parse_releases([release("0.1.0-beta.4")]), "0.1.0-beta.5", uc.BETA))

    def test_version_order_and_channel(self):
        # (version_core orders: beta.10 after beta.9, a patch number after its release, 0.1.0 after betas)
        listing = [release("0.1.0-beta.9"), release("0.1.0-beta.10"), release("0.1.0-beta.4.5.3.1")]
        got = core.choose(uc.parse_releases(listing), "0.1.0-beta.4.5.3", uc.BETA)
        self.assertEqual(got["version"], "0.1.0-beta.10")
        got = core.choose(uc.parse_releases([release("0.1.0-beta.4.5.3.1")]), "0.1.0-beta.4.5.3", uc.BETA)
        self.assertEqual(got["version"], "0.1.0-beta.4.5.3.1")
        # Stable only: a pre-release is not offered to a stable install
        listing = [release("0.1.1-beta"), release("0.1.0", prerelease=False)]
        self.assertEqual(core.choose(uc.parse_releases(listing), "0.0.9", uc.STABLE)["version"], "0.1.0")


class Check(unittest.TestCase):
    def test_newer_with_its_address_and_the_line_of_what_changed(self):
        manifest = json.dumps({"version": "0.1.0-beta.6", "assets": {"apk": APK % "0.1.0-beta.6"},
                               "summary": "**The radial menu** opens with `A`."})
        get = getter([release("0.1.0-beta.6"), release("0.1.0-beta.5")], {"0.1.0-beta.6": manifest})
        got = core.check("0.1.0-beta.5", uc.BETA, get)
        self.assertEqual(got["status"], "newer")
        offer = got["offer"]
        self.assertEqual(offer["version"], "0.1.0-beta.6")
        self.assertEqual(offer["apk"], APK % "0.1.0-beta.6")
        self.assertEqual(offer["url"], "https://example.org/0.1.0-beta.6/" + APK % "0.1.0-beta.6")
        self.assertEqual(offer["size"], 7)
        self.assertEqual(offer["summary"], "The radial menu opens with A.")

    def test_a_json_without_a_summary_or_for_another_version_or_missing(self):
        listing = [release("0.1.0-beta.6")]
        for manifests, fail in (({"0.1.0-beta.6": json.dumps({"version": "0.1.0-beta.6"})}, None),
                                ({"0.1.0-beta.6": json.dumps({"version": "0.1.0-beta.2", "summary": "Old."})}, None),
                                ({"0.1.0-beta.6": "not json"}, None),
                                ({}, None),
                                ({}, uc.UpdateError("offline", "Could not reach GitHub (x)."))):
            got = core.check("0.1.0-beta.5", uc.BETA, getter(listing, manifests, fail))
            self.assertEqual((got["status"], got["offer"]["summary"]), ("newer", ""), manifests)
            self.assertEqual(got["offer"]["apk"], APK % "0.1.0-beta.6")

    def test_up_to_date(self):
        got = core.check("0.1.0-beta.6", uc.BETA, getter([release("0.1.0-beta.6")]))
        self.assertEqual(got, {"status": "current", "offer": None})

    def test_problems_are_update_errors(self):
        def fails(code):
            def get(url, version="", **_kw):
                raise uc.UpdateError(code, "x")

            return get

        for code in ("offline", "rate", "http"):
            with self.assertRaises(uc.UpdateError) as caught:
                core.check("0.1.0-beta.5", uc.BETA, fails(code))
            self.assertEqual(caught.exception.code, code)
        for junk in (b"{", b'{"a": 1}'):
            with self.assertRaises(uc.UpdateError) as caught:
                core.check("0.1.0-beta.5", uc.BETA, lambda url, version="", body=junk: body)
            self.assertEqual(caught.exception.code, "data")

    def test_against_the_fake_github(self):
        fake = FakeGitHub()
        old = uc.API_BASE
        try:
            uc.API_BASE = fake.base
            fake.publish("0.1.0-beta.6", apk=False)
            self.assertEqual(core.check("0.1.0-beta.5", uc.BETA)["status"], "current")
            names = fake.publish("0.1.0-beta.7", apk=True, summary="A line of what changed.")
            offer = core.check("0.1.0-beta.5", uc.BETA)["offer"]
            self.assertEqual(offer["url"], fake.base + "/dl/" + names["apk"])
            self.assertEqual(offer["summary"], "A line of what changed.")
            fake.stop()
            with self.assertRaises(uc.UpdateError) as caught:
                core.check("0.1.0-beta.5", uc.BETA)
            self.assertEqual(caught.exception.code, "offline")
        finally:
            uc.API_BASE = old
            fake.stop()


class Later(unittest.TestCase):
    def test_later_keeps_that_version_away_until_a_newer_one(self):
        self.assertTrue(core.should_offer("0.1.0-beta.6", "", False))
        self.assertFalse(core.should_offer("0.1.0-beta.6", "0.1.0-beta.6", False))
        self.assertFalse(core.should_offer("0.1.0-beta.6", "0.1.0-beta.7", False))
        self.assertTrue(core.should_offer("0.1.0-beta.7", "0.1.0-beta.6", False))
        self.assertTrue(core.should_offer("0.1.0-beta.6.1", "0.1.0-beta.6", False))

    def test_check_for_updates_always_offers_it(self):
        self.assertTrue(core.should_offer("0.1.0-beta.6", "0.1.0-beta.6", True))

    def test_a_junk_setting_does_not_hide_it(self):
        self.assertTrue(core.should_offer("0.1.0-beta.6", "junk", False))


class Words(unittest.TestCase):
    def test_the_box(self):
        text = core.offer_text("0.1.0-beta.6", "0.1.0-beta.5", "The radial menu opens with A.")
        self.assertTrue(text.startswith("Fission 180 0.1.0-beta.6 is out.\nThe radial menu opens with A."))
        self.assertIn("0.1.0-beta.5", text)
        self.assertNotIn("\n\n\n", core.offer_text("0.1.0-beta.6", "0.1.0-beta.5"))
        said = core.downloading_text("0.1.0-beta.6")
        self.assertIn("The browser is downloading Fission 180 0.1.0-beta.6", said)
        self.assertIn("Your designs and settings stay.", said)

    def test_one_line_answers_and_never_a_pc(self):
        texts = [core.up_to_date_text("0.1.0-beta.5"), core.BUSY_TEXT, core.downloading_text("1"),
                 core.offer_text("1", "0")] + [core.problem_text(c) for c in ("rate", "offline", "http", None)]
        for text in texts[:2] + texts[4:]:
            self.assertNotIn("\n", text)
        for text in texts:  # (installed in the headset, never from a PC: Luca, 2026-12-21)
            self.assertNotIn("adb", text)
            self.assertNotIn("PC", text)
            for word in ("error", "exception", "traceback", "failed", "invalid"):  # (the GUI tests' scan)
                self.assertNotIn(word, text.lower())

    def test_one_line_of_what_changed(self):
        self.assertEqual(core.one_line("  two\nlines  "), "two lines")
        self.assertEqual(core.one_line(None), "")
        self.assertLessEqual(len(core.one_line("word " * 100)), core.SUMMARY_LIMIT)


if __name__ == "__main__":
    unittest.main()
