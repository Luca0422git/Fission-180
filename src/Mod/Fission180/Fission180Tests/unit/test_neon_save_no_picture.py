# SPDX-License-Identifier: LGPL-2.1-or-later
"""Neon Lights leaves its look on through a save that puts no preview picture into the file
(S08-11: FreeCAD's Document/SaveThumbnail off, as on the Quest): taking the look off every object
and putting it back was only for that picture. With the picture on, a save works as before.
Runs with a fake FreeCAD (no window)."""

import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

from test_smoke_fake_freecad import FakeParams  # noqa: E402


class NeonSave(unittest.TestCase):
    def setUp(self):
        self._saved = dict(sys.modules)
        fc = types.ModuleType("FreeCAD")
        self.params = {}
        fc.ParamGet = lambda path: self.params.setdefault(path, FakeParams())
        fc.Console = types.SimpleNamespace(
            PrintMessage=lambda *a: None, PrintWarning=lambda *a: None, PrintError=lambda *a: None
        )
        sys.modules["FreeCAD"] = fc
        for name in list(sys.modules):
            if name == "fission180" or name.startswith("fission180."):
                del sys.modules[name]
        sys.path.insert(0, ROOT)
        from fission180 import neon_scene, neon_view

        self.scene, self.view = neon_scene, neon_view
        self.done = []
        neon_view._to_normal = lambda docs, doc=None: self.done.append(("normal", doc.Name))
        neon_view._to_neon = lambda docs, doc=None: self.done.append(("neon", doc.Name))
        neon_view._after_failed_save = lambda name: self.done.append(("watch", name))
        theme = types.SimpleNamespace(
            normal_look=lambda on: self.done.append(("theme", on)),
            _rgba=lambda c: 0,
            DARK={"view": "#000000"},
        )
        sys.modules["fission180.theme"] = theme
        sys.modules["fission180"].theme = theme
        neon_scene._before_save = lambda doc: self.done.append(("scene before", doc.Name))
        neon_scene._after_save = lambda doc: self.done.append(("scene after", doc.Name))
        self.doc = types.SimpleNamespace(Name="Robot")

    def tearDown(self):
        sys.path.remove(ROOT)
        for name in list(sys.modules):
            if name not in self._saved:
                del sys.modules[name]
        sys.modules.update(self._saved)

    def _thumbnail(self, on):
        self.params.setdefault(self.scene.DOCUMENT, FakeParams()).SetBool("SaveThumbnail", on)

    def test_thumbnail_saved_reads_freecads_setting(self):
        self.assertTrue(self.scene.thumbnail_saved())  # FreeCAD's default: on
        self._thumbnail(False)
        self.assertFalse(self.scene.thumbnail_saved())
        self._thumbnail(True)
        self.assertTrue(self.scene.thumbnail_saved())

    def test_neon_view_save_without_picture_changes_nothing(self):
        self.view._state["on"] = True
        observer = self.view._Observer()
        self._thumbnail(False)
        observer.slotStartSaveDocument(self.doc, "label")
        observer.slotFinishSaveDocument(self.doc, "label")
        self.assertEqual(self.done, [])
        self.assertEqual(self.view._state["saving"], set())
        self._thumbnail(True)  # the picture: the normal look for it, as before
        observer.slotStartSaveDocument(self.doc, "label")
        observer.slotFinishSaveDocument(self.doc, "label")
        self.assertEqual(self.done, [("watch", "Robot"), ("normal", "Robot"), ("neon", "Robot")])

    def test_neon_scene_own_save_without_picture_changes_nothing(self):
        self.scene._state["on"] = True
        self.view._state["on"] = False  # (neon_view off: neon_scene's own observer does it)
        observer = self.scene._SaveObserver()
        self._thumbnail(False)
        observer.slotStartSaveDocument(self.doc, "label")
        observer.slotFinishSaveDocument(self.doc, "label")
        self.assertEqual(self.done, [])
        self._thumbnail(True)
        observer.slotStartSaveDocument(self.doc, "label")
        observer.slotFinishSaveDocument(self.doc, "label")
        self.assertEqual(
            self.done,
            [
                ("theme", True),
                ("scene before", "Robot"),
                ("theme", False),
                ("scene after", "Robot"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
