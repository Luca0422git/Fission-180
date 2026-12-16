# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's Passthrough setting as fission180/vr_settings.py keeps it in FreeCAD's parameters (Luca,
2026-12-15, Fission on the Quest itself: "make sure that pass-through on the Quest is working"):
on by default, remembered (VRPassthrough), and keying and passthrough exclude each other: turning
one on turns the other off. A broken parameter file gives the default and never raises. Runs with
a fake FreeCAD (no window)."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
from test_smoke_fake_freecad import FakeParams, _anything_module, _purge_fission180  # noqa: E402

GROUP = "User parameter:BaseApp/Preferences/Mod/Fission180"


class _FakeFreeCAD:
    """FreeCAD and FreeCADGui stand-ins in sys.modules; broken=True: ParamGet raises."""

    def __init__(self, broken=False):
        self.broken = broken

    def __enter__(self):
        self._saved_modules = dict(sys.modules)
        self.params = {}
        self.warnings = []
        fc = types.ModuleType("FreeCAD")
        fc.Console = types.SimpleNamespace(
            PrintMessage=lambda m: None,
            PrintWarning=lambda m: self.warnings.append(m),
            PrintError=lambda m: None,
            PrintLog=lambda m: None,
        )

        def param_get(path):
            if self.broken:
                raise RuntimeError("the parameter file cannot be read")
            return self.params.setdefault(path, FakeParams())

        fc.ParamGet = param_get
        fc.ActiveDocument = None
        fc.getUserAppDataDir = lambda: "/nonexistent"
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


class PassthroughSetting(unittest.TestCase):
    def test_on_by_default(self):
        with _FakeFreeCAD():
            from fission180 import vr_settings

            self.assertIs(vr_settings.passthrough(), True)

    def test_remembered(self):
        with _FakeFreeCAD() as fake:
            from fission180 import vr_settings

            self.assertIs(vr_settings.set_passthrough(False), False)
            self.assertIs(vr_settings.passthrough(), False)
            self.assertIs(fake.params[GROUP].GetBool(vr_settings.PASSTHROUGH_KEY, True), False)
            vr_settings.set_passthrough(True)
            self.assertIs(vr_settings.passthrough(), True)

    def test_keying_on_turns_passthrough_off(self):
        with _FakeFreeCAD():
            from fission180 import vr_settings

            vr_settings.set_passthrough(True)
            vr_settings.set_keying(True)
            self.assertIs(vr_settings.keying(), True)
            self.assertIs(vr_settings.passthrough(), False)
            vr_settings.set_keying(False)  # (keying off leaves passthrough as it is)
            self.assertIs(vr_settings.passthrough(), False)

    def test_passthrough_on_turns_keying_off(self):
        with _FakeFreeCAD():
            from fission180 import vr_settings

            vr_settings.set_background("green")  # a preset: keying on
            self.assertIs(vr_settings.keying(), True)
            vr_settings.set_passthrough(True)
            self.assertIs(vr_settings.keying(), False)
            self.assertEqual(vr_settings.background_rgb(), (0, 255, 0), "the key colour is kept")
            vr_settings.set_passthrough(False)  # (off leaves keying as it is)
            self.assertIs(vr_settings.keying(), False)

    def test_a_broken_parameter_file_never_raises(self):
        with _FakeFreeCAD(broken=True) as fake:
            from fission180 import vr_settings

            self.assertIs(vr_settings.passthrough(), True)  # the default
            self.assertIs(vr_settings.set_passthrough(False), False)
            self.assertTrue(any("passthrough" in w for w in fake.warnings), fake.warnings)
            self.assertTrue(all("[Fission 180]" in w for w in fake.warnings), fake.warnings)


if __name__ == "__main__":
    unittest.main()
