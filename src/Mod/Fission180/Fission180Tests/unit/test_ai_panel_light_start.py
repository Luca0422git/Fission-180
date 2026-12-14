# SPDX-License-Identifier: LGPL-2.1-or-later
"""Home and the AI panel list the chat's AIs without loading the chat (S02-15): ai_panel_ui.entries
reads the chat's settings and key names from fission180/ai/chat_prefs.py, so start-up no longer
imports the chat, its tool catalogue and the documentation index (chat_core) for that. The list
is the same; chat_ui still offers the same names. Runs with a fake FreeCAD (no window)."""

import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

from test_smoke_fake_freecad import FakeParams, _anything_module  # noqa: E402


class LightStart(unittest.TestCase):
    def setUp(self):
        self._saved = dict(sys.modules)
        fc = types.ModuleType("FreeCAD")
        fc.GuiUp = False
        self.params = {}
        fc.ParamGet = lambda path: self.params.setdefault(path, FakeParams())
        fc.getUserAppDataDir = lambda: "/home/someone/.local/share/Fission180/"
        fc.Console = types.SimpleNamespace(
            PrintMessage=lambda *a: None, PrintWarning=lambda *a: None, PrintError=lambda *a: None
        )
        gui = types.ModuleType("FreeCADGui")
        sys.modules.update({"FreeCAD": fc, "FreeCADGui": gui, "PySide": _anything_module("PySide")})
        for sub in ("QtCore", "QtGui", "QtWidgets"):
            sys.modules["PySide"].__dict__[sub] = _anything_module("PySide." + sub)
            sys.modules["PySide." + sub] = sys.modules["PySide"].__dict__[sub]
        for name in list(sys.modules):
            if name == "fission180" or name.startswith("fission180."):
                del sys.modules[name]
        sys.path.insert(0, ROOT)

    def tearDown(self):
        sys.path.remove(ROOT)
        for name in list(sys.modules):
            if name not in self._saved:
                del sys.modules[name]
        sys.modules.update(self._saved)

    def test_the_chat_ais_listed_without_loading_the_chat(self):
        from fission180 import ai_panel_ui, secrets_store
        from fission180.ai import chat_prefs, providers

        keys = {}
        secrets_store.read = lambda name, folder: keys.get((name, folder))
        folder = chat_prefs.secrets_folder()
        self.assertEqual(
            folder, os.path.join("/home/someone/.local/share/Fission180/", "Fission180", "secrets")
        )
        # (the AI apps part is not what this test is about: no apps set up)
        apps = types.SimpleNamespace(configured=lambda: {}, APPS=())
        sys.modules["fission180.ai_ui"] = apps
        sys.modules["fission180"].ai_ui = apps
        self.assertEqual([e for e in ai_panel_ui.entries() if e["kind"] == "chat"], [])
        needs_key = [n for n in providers.ORDER if providers.get(n)["needs_key"]]
        keys[("ai.%s" % needs_key[0], folder)] = "sk-test"
        self.params[chat_prefs.PREFS] = FakeParams()
        self.params[chat_prefs.PREFS].SetString("ChatAddress", "http://localhost:11434")
        found = [e for e in ai_panel_ui.entries() if e["kind"] == "chat"]
        self.assertEqual([e["id"] for e in found][:1], [needs_key[0]])
        self.assertEqual(found[0]["status"], "Chat here, your key")
        local = [e for e in found if e["name"] == "Local model"]
        self.assertEqual([e["status"] for e in local], ["Chat here, http://localhost:11434"])
        for heavy in ("fission180.ai.chat_ui", "fission180.ai.chat_core", "fission180.ai.bridge"):
            self.assertNotIn(heavy, sys.modules)

    def test_chat_ui_offers_the_same_names(self):
        from fission180.ai import chat_prefs

        source = open(os.path.join(ROOT, "fission180", "ai", "chat_ui.py"), encoding="utf-8").read()
        self.assertIn("from .chat_prefs import PREFS, key_name, secrets_folder", source)
        self.assertEqual(chat_prefs.PREFS, "User parameter:BaseApp/Preferences/Mod/Fission180/AI")
        self.assertEqual(chat_prefs.key_name("anthropic"), "ai.anthropic")


if __name__ == "__main__":
    unittest.main()
