# SPDX-License-Identifier: LGPL-2.1-or-later
"""The changed keys (shortcuts.json) are read once, not at every ribbon entry (E1-12: building
the ribbon asked 1,200 times): the same map as reading the file every time, read again when the
file changes or is written by Change Keyboard Shortcut, a copy for every caller, and the same
warning for a broken file. Runs with a fake FreeCAD (no window)."""

import json
import os
import shutil
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class KeptShortcuts(unittest.TestCase):
    def setUp(self):
        self._saved = dict(sys.modules)
        self.folder = tempfile.mkdtemp()
        fc = types.ModuleType("FreeCAD")
        fc.getUserAppDataDir = lambda: self.folder
        self.messages = []
        fc.Console = types.SimpleNamespace(
            PrintMessage=lambda m: self.messages.append(m),
            PrintWarning=lambda m: self.messages.append(m),
            PrintError=lambda m: self.messages.append(m),
        )
        sys.modules["FreeCAD"] = fc
        for name in list(sys.modules):
            if name == "fission180" or name.startswith("fission180."):
                del sys.modules[name]
        sys.path.insert(0, ROOT)
        from fission180 import config, shortcuts

        self.config, self.shortcuts = config, shortcuts
        self.path = os.path.join(self.folder, "Fission180", "shortcuts.json")
        self.reads = 0
        real_load = json.load

        def counted(handle):
            self.reads += 1
            return real_load(handle)

        shortcuts.json = types.SimpleNamespace(load=counted, dump=json.dump)

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)
        sys.path.remove(ROOT)
        for name in list(sys.modules):
            if name not in self._saved:
                del sys.modules[name]
        sys.modules.update(self._saved)

    def _write(self, data, raw=None):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(raw if raw is not None else json.dumps(data))

    def _expected(self, overrides):
        merged = dict(self.config.SHORTCUTS)
        merged.update(overrides)
        return merged

    def test_no_file(self):
        for _ in range(5):
            self.assertEqual(self.shortcuts.current_map(), dict(self.config.SHORTCUTS))
        self.assertEqual(self.reads, 0)

    def test_read_once_and_again_when_the_file_changes(self):
        name = sorted(self.config.SHORTCUTS)[0]
        self._write({name: "Ctrl+Shift+F9"})
        for _ in range(1200):
            self.assertEqual(self.shortcuts.current_map(), self._expected({name: "Ctrl+Shift+F9"}))
        self.assertEqual(self.reads, 1)
        # another program (or a person) edits the file: a new stamp, read again
        self._write({name: "Ctrl+Alt+F10", "Std_New": "Ctrl+Alt+N"})
        os.utime(self.path, ns=(10**18, 10**18))
        self.assertEqual(
            self.shortcuts.current_map(),
            self._expected({name: "Ctrl+Alt+F10", "Std_New": "Ctrl+Alt+N"}),
        )
        self.assertEqual(self.reads, 2)
        # Change Keyboard Shortcut writes the file and says so (forget_overrides)
        self._write({name: "Ctrl+Alt+F11"})
        os.utime(self.path, ns=(10**18, 10**18))
        self.shortcuts.forget_overrides()
        self.assertEqual(self.shortcuts.current_map(), self._expected({name: "Ctrl+Alt+F11"}))
        os.remove(self.path)
        self.assertEqual(self.shortcuts.current_map(), dict(self.config.SHORTCUTS))

    def test_every_caller_gets_its_own_copy(self):
        self._write({"Std_New": "Ctrl+Alt+N"})
        first = self.shortcuts._overrides()
        first["Std_New"] = "changed by a caller"
        self.assertEqual(self.shortcuts._overrides(), {"Std_New": "Ctrl+Alt+N"})

    def test_a_broken_file_warns_every_time_as_before(self):
        self._write(None, raw="{not json")
        for _ in range(3):
            self.assertEqual(self.shortcuts.current_map(), dict(self.config.SHORTCUTS))
        warnings = [m for m in self.messages if "could not read shortcuts.json" in m]
        self.assertEqual(len(warnings), 3)


if __name__ == "__main__":
    unittest.main()
