# SPDX-License-Identifier: LGPL-2.1-or-later
"""The expanded tooltip keeps only the last pictures it showed (fission180/tips_ui.py,
Card.picture_of): at most PICTURES_KEPT decoded pictures, the one shown longest ago goes
first, a kept one is not read again, a missing file is not kept. Runs without Qt: a stand-in
QPixmap counts the files read."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))


class _Pixmap:
    reads = []

    def __init__(self, path):
        _Pixmap.reads.append(path)
        self.path = path

    def isNull(self):
        return self.path.endswith("missing.png")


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
        self.card = types.SimpleNamespace(_pictures=self.ui.OrderedDict())
        self.picture_of = lambda path: self.ui.Card.picture_of(self.card, path)

    def test_at_most_the_last_ones_kept(self):
        kept = self.ui.PICTURES_KEPT
        self.assertEqual(kept, 8)
        for i in range(30):
            self.assertEqual(self.picture_of("tip%d.png" % i).path, "tip%d.png" % i)
        self.assertEqual(list(self.card._pictures), ["tip%d.png" % i for i in range(30 - kept, 30)])
        self.assertEqual(len(_Pixmap.reads), 30)

    def test_a_kept_picture_is_not_read_again_and_stays(self):
        first = self.picture_of("a.png")
        for i in range(self.ui.PICTURES_KEPT - 1):
            self.picture_of("b%d.png" % i)
        self.assertIs(self.picture_of("a.png"), first)  # used again: now the newest
        self.picture_of("c.png")  # one too many: b0 goes, not a
        self.assertIn("a.png", self.card._pictures)
        self.assertNotIn("b0.png", self.card._pictures)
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


if __name__ == "__main__":
    unittest.main()
