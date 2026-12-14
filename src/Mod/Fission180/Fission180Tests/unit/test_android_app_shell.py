# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Quest app's shell (tools/fission180/android/app/) keeps a few files in step that only a
full APK build (hours) would otherwise show wrong:

- the app's icon: the manifest names @mipmap/ic_launcher, and android/res/mipmap-*/ holds it in
  every density, at Android's sizes, the same mark tools/fission180/make_app_icons.py draws;
  check_apk.sh checks the built APK for it.

They read the repository and are skipped in an installed copy of the module.
"""

import ast
import os
import re
import struct
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
APP = os.path.join(REPO, "tools", "fission180", "android", "app")
MANIFEST = os.path.join(APP, "android", "AndroidManifest.xml")


def _read(*parts):
    with open(os.path.join(*parts), "r", encoding="utf-8") as handle:
        return handle.read()


def _png_size(path):
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


@unittest.skipUnless(os.path.isfile(MANIFEST), "needs the repository (not an installed copy)")
class AppIconTest(unittest.TestCase):
    # Android's launcher icon sizes: 48 px at mdpi (160 dpi), scaled by the density.
    SIZES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}

    def test_manifest_names_the_icon(self):
        manifest = _read(MANIFEST)
        application = re.search(r"<application\b[^>]*>", manifest, re.S)
        self.assertIsNotNone(application)
        self.assertIn('android:icon="@mipmap/ic_launcher"', application.group(0))

    def test_every_density_has_the_icon_at_its_size(self):
        for density, size in self.SIZES.items():
            path = os.path.join(APP, "android", "res", "mipmap-%s" % density, "ic_launcher.png")
            self.assertTrue(os.path.isfile(path), path)
            self.assertEqual(_png_size(path), (size, size), density)

    def test_the_generator_makes_them_from_the_mark(self):
        generator = _read(REPO, "tools", "fission180", "make_app_icons.py")
        match = re.search(r"ANDROID_LAUNCHER_SIZES = (\{[^}]*\})", generator)
        self.assertIsNotNone(match, "make_app_icons.py writes the Android icons")
        self.assertEqual(ast.literal_eval(match.group(1)), self.SIZES)
        self.assertIn('"android", "app", "android", "res"', generator)

    def test_check_apk_checks_the_icon(self):
        check = _read(APP, "check_apk.sh")
        self.assertIn("application-icon-", check)
        for dpi in ("160", "240", "320", "480", "640"):
            self.assertIn('"%s"' % dpi, check)


if __name__ == "__main__":
    unittest.main()
