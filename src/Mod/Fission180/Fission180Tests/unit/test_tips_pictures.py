# SPDX-License-Identifier: LGPL-2.1-or-later
"""The expanded tooltip keeps only the last pictures it showed (fission180/tips_ui.py,
Card.picture_of): at most PICTURES_KEPT decoded pictures, the one shown longest ago goes
first, a kept one is not read again, a missing file is not kept; each in the pixels of the
screen it shows on (the 640 x 400 file as it is at 200 % display scaling, scaled down below). Runs without Qt: a stand-in QPixmap
counts the files read and the enlargements."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))


class _Pixmap:
    reads = []
    scalings = []

    def __init__(self, path, size=None):
        if size is None:  # (a file read: the pictures are 640 x 400 files)
            size = (640, 400)
            _Pixmap.reads.append(path)
        self.path = path
        self.size = size
        self.ratio = 1.0

    def isNull(self):
        return self.path.endswith("missing.png")

    def width(self):
        return self.size[0]

    def height(self):
        return self.size[1]

    def scaled(self, width, height, aspect, how):
        _Pixmap.scalings.append((self.path, width, height, aspect, how))
        return _Pixmap(self.path, (width, height))

    def setDevicePixelRatio(self, ratio):
        self.ratio = ratio


class _Names:
    """Qt's enums as plain names (only read while the module loads)."""

    def __getattr__(self, name):
        return name


def _tips_ui():
    """fission180.tips_ui imported over a stand-in fission180.compat (no Qt here); the
    stand-in is taken away again so no other test sees it."""
    import fission180

    fake = types.ModuleType("fission180.compat")
    fake.QtCore = types.SimpleNamespace(QObject=object, QEvent=_Names(), Qt=_Names())
    fake.QtGui = types.SimpleNamespace(QPixmap=_Pixmap)
    fake.QtWidgets = types.SimpleNamespace(QFrame=object)
    saved = {name: sys.modules.get(name) for name in ("fission180.compat", "fission180.tips_ui")}
    sys.modules["fission180.compat"] = fake
    sys.modules.pop("fission180.tips_ui", None)
    try:
        import fission180.tips_ui as module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old
        if getattr(fission180, "compat", None) is fake:
            delattr(fission180, "compat")
        if saved["fission180.tips_ui"] is None and hasattr(fission180, "tips_ui"):
            delattr(fission180, "tips_ui")
    return module


class TipPictures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ui = _tips_ui()

    def setUp(self):
        _Pixmap.reads = []
        _Pixmap.scalings = []
        self.card = types.SimpleNamespace(_pictures=self.ui.OrderedDict())
        self.picture_of = lambda path, ratio=1.0: self.ui.Card.picture_of(self.card, path, ratio)

    def test_at_most_the_last_ones_kept(self):
        kept = self.ui.PICTURES_KEPT
        self.assertEqual(kept, 8)
        for i in range(30):
            self.assertEqual(self.picture_of("tip%d.png" % i).path, "tip%d.png" % i)
        self.assertEqual(
            list(self.card._pictures), [("tip%d.png" % i, 1.0) for i in range(30 - kept, 30)]
        )
        self.assertEqual(len(_Pixmap.reads), 30)

    def test_a_kept_picture_is_not_read_again_and_stays(self):
        first = self.picture_of("a.png")
        for i in range(self.ui.PICTURES_KEPT - 1):
            self.picture_of("b%d.png" % i)
        self.assertIs(self.picture_of("a.png"), first)  # used again: now the newest
        self.picture_of("c.png")  # one too many: b0 goes, not a
        self.assertIn(("a.png", 1.0), self.card._pictures)
        self.assertNotIn(("b0.png", 1.0), self.card._pictures)
        self.assertEqual(_Pixmap.reads.count("a.png"), 1)
        self.picture_of("b0.png")  # gone: read from its file again
        self.assertEqual(_Pixmap.reads.count("b0.png"), 2)

    def test_nothing_and_missing_files(self):
        self.assertIsNone(self.picture_of(""))
        self.assertIsNone(self.picture_of(None))
        self.assertIsNone(self.picture_of("missing.png"))
        self.assertIsNone(self.picture_of("missing.png"))
        self.assertEqual(_Pixmap.reads, ["missing.png", "missing.png"])
        self.assertEqual(len(self.card._pictures), 0)

    def test_in_the_screens_pixels(self):
        """At 200 % the 640 x 400 file's own pixels, marked with the ratio (Qt draws it 320 x
        200 in size, pixel for pixel: sharp); at 100 % scaled down once, smoothly."""
        sharp = self.picture_of("a.png", 2.0)
        self.assertEqual((sharp.width(), sharp.height(), sharp.ratio), (640, 400, 2.0))
        self.assertEqual(_Pixmap.scalings, [])  # not enlarged, not changed at all
        plain = self.picture_of("a.png", 1.0)
        self.assertEqual((plain.width(), plain.height(), plain.ratio), (320, 200, 1.0))
        self.assertEqual(_Pixmap.scalings, [("a.png", 320, 200, "IgnoreAspectRatio", "SmoothTransformation")])
        at_150 = self.picture_of("a.png", 1.5)
        self.assertEqual((at_150.width(), at_150.height(), at_150.ratio), (480, 300, 1.5))
        # one kept per screen size; each read again only when it is gone
        self.assertIs(self.picture_of("a.png", 2.0), sharp)
        self.assertEqual(_Pixmap.reads, ["a.png", "a.png", "a.png"])

    def test_a_ratio_that_cannot_be_read(self):
        pixmap = self.picture_of("a.png", None)
        self.assertEqual((pixmap.width(), pixmap.height(), pixmap.ratio), (320, 200, 1.0))


if __name__ == "__main__":
    unittest.main()
