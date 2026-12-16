# SPDX-License-Identifier: LGPL-2.1-or-later
"""Settings that survive an unclean end (2026-12-14, Luca's Moto G: the interface size chosen in
Preferences was gone after closing and reopening Fission 180).

FreeCAD writes its settings file (user.cfg) only when it closes cleanly; a crash, a forced close,
a computer switched off and Android ending an app in the background skip that. So:
- the Preferences window writes the settings file when OK / Apply keeps a change (as FreeCAD's
  own Preferences window does), on every system;
- flat mode (a phone or tablet) writes the settings and the recovery copies when Fission 180
  leaves the front, as Quest mode does.
Runs with a fake FreeCAD and Qt (no window)."""

import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
from test_smoke_fake_freecad import (  # noqa: E402
    FakeParams,
    _anything_module,
    _purge_fission180,
)


class _FakeFreeCAD:
    """FreeCAD and FreeCADGui stand-ins in sys.modules; saveParameter() calls are counted."""

    def __enter__(self):
        self._saved_modules = dict(sys.modules)
        self.params = {}
        self.saved = []
        fc = types.ModuleType("FreeCAD")
        fc.Console = types.SimpleNamespace(
            PrintMessage=lambda m: None,
            PrintWarning=lambda m: None,
            PrintError=lambda m: None,
            PrintLog=lambda m: None,
        )
        fc.ParamGet = lambda path: self.params.setdefault(path, FakeParams())
        fc.ActiveDocument = None
        fc.getUserAppDataDir = lambda: "/nonexistent"
        fc.saveParameter = lambda *args: self.saved.append(args)
        gui = types.ModuleType("FreeCADGui")
        gui.ActiveDocument = None
        _purge_fission180()
        sys.modules.update({"FreeCAD": fc, "FreeCADGui": gui, "PySide": _anything_module("PySide")})
        for sub in ("QtCore", "QtGui", "QtWidgets"):
            sys.modules["PySide"].__dict__[sub] = _anything_module("PySide." + sub)
            sys.modules["PySide." + sub] = sys.modules["PySide"].__dict__[sub]
        return self

    def __exit__(self, *exc):
        _purge_fission180()
        for name in list(sys.modules):
            if name not in self._saved_modules:
                del sys.modules[name]
        sys.modules.update(self._saved_modules)
        return False


class PreferencesWriteTheFile(unittest.TestCase):
    def test_a_kept_change_is_written_at_once(self):
        with _FakeFreeCAD() as fake:
            from fission180 import preferences_ui

            restart = preferences_ui.save({"interface_size": "60"})
            self.assertEqual(restart, ["interface_size"])
            self.assertEqual(
                fake.params["User parameter:BaseApp/Preferences/Mod/Fission180"].GetString("InterfaceSize", ""),
                "60")
            self.assertEqual(len(fake.saved), 1, "the settings file was not written")

    def test_nothing_changed_writes_nothing(self):
        with _FakeFreeCAD() as fake:
            from fission180 import preferences_ui

            fake.params.setdefault("User parameter:BaseApp/Preferences/Mod/Fission180",
                                   FakeParams()).SetString("InterfaceSize", "60")
            self.assertEqual(preferences_ui.save({"interface_size": "60"}), [])
            self.assertEqual(fake.saved, [])

    def test_freecads_own_switch_is_respected(self):
        # Preferences > General: "Save user parameter" off (FreeCAD's own window then keeps the
        # file as it is too)
        with _FakeFreeCAD() as fake:
            from fission180 import preferences_ui

            fake.params.setdefault("User parameter:BaseApp/Preferences/General",
                                   FakeParams()).SetBool("SaveUserParameter", False)
            preferences_ui.save({"interface_size": "60"})
            self.assertEqual(fake.saved, [])

    def test_a_failed_write_never_escapes(self):
        with _FakeFreeCAD() as fake:
            from fission180 import preferences_ui

            def broken(*args):
                raise OSError("disk full")

            sys.modules["FreeCAD"].saveParameter = broken
            self.assertEqual(preferences_ui.save({"interface_size": "60"}), ["interface_size"])
            self.assertEqual(fake.saved, [])


class FlatModeSavesWhenLeaving(unittest.TestCase):
    """flat_mode._app_state: Qt's application state (Android: the activity resumed, paused,
    stopped). Numbers as Qt's: 0 suspended, 1 hidden, 2 inactive, 4 active."""

    def setUp(self):
        from fission180 import flat_mode

        self.flat_mode = flat_mode
        self.saves = []
        self._saved_state = dict(flat_mode.STATE)
        flat_mode.STATE["app_state"] = None

    def tearDown(self):
        self.flat_mode.STATE.clear()
        self.flat_mode.STATE.update(self._saved_state)

    def _state(self, value):
        with mock.patch("fission180.quest_mode.save_work",
                        side_effect=lambda why, **kw: self.saves.append((why, kw))), \
                mock.patch.object(self.flat_mode, "log"):
            self.flat_mode._app_state(value)

    def test_leaving_the_front_saves(self):
        self._state(4)
        self.assertEqual(self.saves, [])
        self._state(2)  # (another app over Fission, the recent apps list)
        self.assertEqual(len(self.saves), 1)
        self.assertEqual(self.saves[0][1].get("who"), "Flat mode")

    def test_one_save_per_change(self):
        self._state(4)
        self._state(1)
        self._state(1)
        self.assertEqual(len(self.saves), 1)
        self._state(4)
        self._state(0)
        self.assertEqual(len(self.saves), 2)

    def test_never_raises(self):
        with mock.patch("fission180.quest_mode.save_work", side_effect=RuntimeError("boom")), \
                mock.patch.object(self.flat_mode, "log"), \
                mock.patch.object(self.flat_mode, "_warn_once") as warned:
            self.flat_mode._app_state(2)
        warned.assert_called_once()

    def test_the_window_start_listens(self):
        """at_gui_init connects Qt's applicationStateChanged to _app_state."""
        flat_mode = self.flat_mode
        app = mock.MagicMock()
        qtwidgets = mock.MagicMock()
        qtwidgets.QApplication.instance.return_value = app
        compat = types.ModuleType("fission180.compat")
        compat.QtCore, compat.QtWidgets = mock.MagicMock(), qtwidgets
        quiet = {name: mock.DEFAULT for name in (
            "_keep_vr_off", "_install_hook", "_hide_freecad_gl", "_open_in_fission",
            "_one_gl_context", "log")}
        with mock.patch.dict(sys.modules, {"fission180.compat": compat, "FreeCADGui": mock.MagicMock()}), \
                mock.patch.object(flat_mode, "choose", return_value=flat_mode.core.FLAT), \
                mock.patch.multiple(flat_mode, **quiet):
            self.assertTrue(flat_mode.at_gui_init())
        app.applicationStateChanged.connect.assert_called_once_with(flat_mode._app_state)


if __name__ == "__main__":
    unittest.main()
