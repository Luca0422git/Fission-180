# SPDX-License-Identifier: LGPL-2.1-or-later
"""The fonts of the window's language (fission180/language_fonts.py). With Qt in a program of its own, on a made-up
computer that has DejaVu Sans only: in FreeCAD without a window (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
if MODULE not in sys.path:
    sys.path.insert(0, MODULE)

from fission180 import i18n, language_fonts as fonts  # noqa: E402

FOLDER = os.path.join(MODULE, "fission180", "fonts")
CMD = shlex.split(os.environ.get("FISSION180_FC_CMD", "").strip())
CODE = """
import json, sys
sys.path.insert(0, %r)
from PySide import QtGui, QtWidgets
app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["test", "-platform", "offscreen"])
from fission180 import language_fonts as fonts
said = {}
for code in %r:
    said[code] = fonts.apply(code)
    said[code + " drawn"] = all(fonts.drawable(fonts.SAMPLES[code], QtGui.QFont(name)) for name in ("Sans Serif", "Chakra Petch"))
    said[code + " said"] = fonts.lacking()
print("FONTS" + json.dumps(said))
"""


class Lists(unittest.TestCase):
    def test_every_language_that_needs_a_list_has_one(self):
        self.assertEqual(set(fonts.LISTS), {"zh-CN", "ja", "ko", "hi", "ar", "ru", "xr"})
        for code in set(fonts.LISTS) - {"xr"}:
            self.assertIn(code, i18n.LANGUAGES)
            self.assertTrue(fonts.SAMPLES[code])
            self.assertTrue(fonts.PACKAGES[code])

    def test_no_font_of_another_language(self):
        """Chinese drawn with Japanese shapes, or the other way round, looks wrong to its readers."""
        marks = {"zh-CN": ("SC", "CN"), "ja": ("JP",), "ko": ("KR",)}
        for code, own in marks.items():
            for name in fonts.LISTS[code]:
                for other in {m for ms in marks.values() for m in ms} - set(own):
                    self.assertFalse(name.endswith(" " + other), "%s in %s" % (name, code))

    def test_the_fonts_we_bring_are_there_with_their_licence(self):
        for name in fonts.OURS.values():
            self.assertTrue(os.path.isfile(os.path.join(FOLDER, name)), name)
        self.assertTrue(os.path.isfile(os.path.join(FOLDER, "OFL-NotoSansDevanagari.txt")))

    def test_latin_languages_change_nothing(self):
        for code in ("en", "de", "es", "xx"):
            self.assertTrue(fonts.apply(code))
        self.assertEqual(fonts.lacking(), "")


class WordsInTheView(unittest.TestCase):
    def test_what_coin_can_write(self):
        from fission180 import view_words

        for text in ("Ergebnis 2\n0,35 kg", "Чертёж", "10 mm ⌀ – 3 %".replace("⌀", "")):
            self.assertTrue(view_words.plain(text), text)
        for text in ("结果 2", "النتيجة", "परिणाम", "결과"):
            self.assertFalse(view_words.plain(text), text)


@unittest.skipUnless(CMD, "FreeCAD not given (FISSION180_FC_CMD)")
class BareComputer(unittest.TestCase):
    def test_our_own_fonts_or_a_word_about_it(self):
        with tempfile.TemporaryDirectory() as folder:
            os.mkdir(os.path.join(folder, "fonts"))
            os.symlink(os.path.join(FOLDER, "DejaVuSans.ttf"), os.path.join(folder, "fonts", "DejaVuSans.ttf"))
            conf = os.path.join(folder, "fonts.conf")
            with open(conf, "w") as handle:
                handle.write(
                    '<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig>'
                    "<dir>%s/fonts</dir><cachedir>%s/cache</cachedir></fontconfig>" % (folder, folder)
                )
            env = dict(os.environ, FONTCONFIG_FILE=conf, FISSION180_LANGUAGE="en")
            run = subprocess.run(
                CMD + ["-c", CODE % (MODULE, ["ru", "ar", "hi", "zh-CN"])], capture_output=True, text=True, timeout=300, env=env
            )
        lines = [line for line in run.stdout.splitlines() if "FONTS{" in line]
        self.assertTrue(lines, (run.stdout + run.stderr)[-3000:])
        said = json.loads(lines[-1].split("FONTS", 1)[1])
        for code in ("ru", "ar", "hi"):
            self.assertTrue(said[code], code)
            self.assertTrue(said[code + " drawn"], code)
            self.assertEqual(said[code + " said"], "")
        self.assertFalse(said["zh-CN"])
        self.assertIn("fonts-noto-cjk", said["zh-CN said"])


if __name__ == "__main__":
    unittest.main()
