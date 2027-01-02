# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which language a start takes, what FreeCAD is told, and who has checked a language (fission180/language_choice.py),
with a stand-in for FreeCAD's settings."""

import locale
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, HERE)

from fission180 import i18n, i18n_po, language_choice as lc  # noqa: E402

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "tools", "fission180")


class Group(dict):
    def GetString(self, name, default=""):
        return self.get(name, default)

    def SetString(self, name, value):
        self[name] = value

    def RemString(self, name):
        self.pop(name, None)


class Settings(unittest.TestCase):
    def setUp(self):
        self.groups = {}
        program = types.ModuleType("FreeCAD")
        program.ParamGet = lambda path: self.groups.setdefault(path, Group())
        program.ConfigGet = lambda key: {"RunMode": self.mode}.get(key, "")
        self.mode = "Gui"
        self.system = ["en-US"]
        for patch in (
            mock.patch.dict(sys.modules, {"FreeCAD": program}),
            mock.patch.object(lc, "_system_names", lambda: self.system),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(i18n.use, "en")

    @property
    def ours(self):
        return self.groups.setdefault(lc.GROUP, Group())

    @property
    def freecad(self):
        return self.groups.setdefault(lc.FREECAD_GROUP, Group())

    def test_the_first_start_follows_the_computer_and_so_does_freecad(self):
        for names, code, theirs in (
            (["de-Latn-DE", "de-DE", "de"], "de", "German"),
            (["zh-Hans-CN", "zh-CN"], "zh-CN", "Chinese (Simplified)"),
            (["pt-PT", "en-US"], "pt-BR", "Portuguese (Brazilian)"),
            (["es-MX"], "es", "Spanish"),
            (["hi-Deva-IN"], "hi", "English"),
            (["en-GB"], "en", "English"),
        ):
            self.groups.clear()
            self.system = names
            self.assertEqual(lc.at_start(), code, names)
            self.assertEqual(self.freecad.get("Language"), theirs, names)
            self.assertNotIn("Language", self.ours)
            self.assertEqual(lc.at_start(), code)  # (what was written there is not taken for a person's choice)
            self.system = ["fr-FR"]
            self.assertEqual(lc.at_start(), "fr")
            self.assertEqual(self.freecad["Language"], "French")

    def test_a_language_that_is_not_offered(self):
        for names in (["zh-Hant-TW", "zh-TW"], ["pl-PL", "de-DE"], ["C"], []):
            self.groups.clear()
            self.system = names
            self.assertEqual(lc.at_start(), "en", names)
            self.assertNotIn("Language", self.freecad)  # (FreeCAD may have it: its windows as they were)
        self.system = ["de"]
        lc.at_start()
        self.system = ["pl"]
        self.assertEqual(lc.at_start(), "en")
        self.assertNotIn("Language", self.freecad)

    def test_chosen_in_freecad_before_fission_had_languages(self):
        self.system = ["de"]
        for theirs, code in (("English", "en"), ("French", "fr"), ("Spanish (Argentina)", "es"), ("Portuguese", "pt-BR")):
            self.groups.clear()
            self.freecad["Language"] = theirs
            self.assertEqual(lc.at_start(), code)
            self.assertEqual(self.ours["Language"], code)
            self.assertEqual(lc.at_start(), code)
        self.groups.clear()
        self.freecad["Language"] = "Polish"  # (not one of ours: left alone, and ours is the computer's)
        self.assertEqual(lc.at_start(), "de")
        self.assertEqual(self.freecad["Language"], "Polish")

    def test_chosen_in_preferences(self):
        self.system = ["de"]
        lc.at_start()
        lc.choose("hi")
        self.assertEqual((lc.now(), self.freecad["Language"]), ("hi", "English"))
        self.assertEqual(lc.at_start(), "hi")
        self.freecad["Language"] = "Italian"  # (later, in FreeCAD's own Preferences)
        self.assertEqual(lc.at_start(), "it")
        self.assertEqual(lc.chosen(), "it")
        lc.choose("")
        self.assertEqual((lc.chosen(), lc.at_start(), self.freecad["Language"]), ("", "de", "German"))
        self.freecad["Language"] = "Polish"
        lc.choose("en")
        self.assertEqual((lc.at_start(), self.freecad["Language"]), ("en", "English"))

    def test_without_a_window_it_is_english_and_nothing_is_written(self):
        self.mode, self.system = "Cmd", ["de"]
        self.assertEqual(lc.at_start(), "en")
        self.assertEqual(self.groups, {})

    def test_said_once(self):
        with mock.patch.object(i18n, "files", lambda code: ["x.po"]):
            i18n.use("de")
            self.assertEqual(lc.to_say(), "de")
            lc.said()
            self.assertEqual(lc.to_say(), "")
            i18n.use("fr")
            self.assertEqual(lc.to_say(), "fr")
            lc.choose("fr")  # (chosen by hand: they know)
            self.assertEqual(lc.to_say(), "")
            i18n.use("en")
            self.assertEqual(lc.to_say(), "")
        i18n.use("it")
        with mock.patch.object(i18n, "files", lambda code: []):  # (nothing is in Italian then)
            self.assertEqual(lc.to_say(), "")


class Names(unittest.TestCase):
    def test_windows_numbers(self):
        for number, code in (
            (0x0407, "de"), (0x0C07, "de"), (0x080A, "es"), (0x580A, "es"), (0x0416, "pt-BR"), (0x0816, "pt-BR"),
            (0x0804, "zh-CN"), (0x1004, "zh-CN"), (0x0404, ""), (0x0C04, ""), (0x0421, "id"), (0x0439, "hi"),
            (0x0409, "en"), (0x0411, "ja"), (0x0412, "ko"), (0x0419, "ru"), (0x0401, "ar"), (0x1000, ""),
        ):  # fmt: skip
            self.assertEqual(i18n.match(lc.from_windows(number, locale.windows_locale)), code, hex(number))

    def test_every_language_has_freecads_name(self):
        self.assertEqual(set(lc.FREECAD_NAMES), set(i18n.LANGUAGES))
        with open(os.path.join(HERE, "..", "..", "Gui", "Language", "Translator.cpp"), encoding="utf-8") as stream:
            source = stream.read()
        for name in lc.FREECAD_NAMES.values():
            self.assertIn('QT_TR_NOOP("%s"' % name, source)

    def test_name_of(self):
        self.assertEqual(lc.name_of("de"), "Deutsch (German)")
        self.assertEqual(lc.name_of("en"), "English")


class Files(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        patch = mock.patch.object(i18n, "folder", lambda: self.folder.name)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(lc._other.update, code=None, texts={})

    def write(self, name, state, said="Körper"):
        os.makedirs(os.path.join(self.folder.name, "de"), exist_ok=True)
        head = i18n_po.Entry("", said="Language: de\n" + ("%s: %s\n" % (lc.STATE_FIELD, state) if state else ""))
        head.own = ["Fission 180 in German"]
        path = os.path.join(self.folder.name, "de", name + ".po")
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(i18n_po.write([head, i18n_po.Entry("{n} body", said="{n} " + said)]))
        return path

    def test_unchecked(self):
        self.assertFalse(lc.unchecked("en"))
        self.assertFalse(lc.unchecked("de"))  # (no files)
        path = self.write("solid", lc.UNCHECKED)
        self.assertEqual(i18n_po.header(path), {"Language": "de", lc.STATE_FIELD: lc.UNCHECKED})
        self.assertTrue(lc.unchecked("de"))
        self.write("solid", "checked by a native speaker, 2027-01")
        self.assertFalse(lc.unchecked("de"))
        self.write("sketch", "")
        self.assertTrue(lc.unchecked("de"))

    def test_said_in(self):
        self.write("solid", "")
        self.assertEqual(lc.said_in("de", "{n} body", n=3), "3 Körper")
        self.assertEqual(lc.said_in("de", "another text"), "")
        self.assertEqual(lc.said_in("en", "{n} body", n=3), "3 body")

    def test_the_tool_writes_the_state_and_keeps_a_native_speakers(self):
        if not os.path.isdir(TOOLS):
            self.skipTest("not in the repository")
        sys.path.insert(0, TOOLS)
        self.addCleanup(sys.path.remove, TOOLS)
        import languages_files

        path = os.path.join(self.folder.name, "de", "solid.po")
        with mock.patch.object(languages_files, "FOLDER", self.folder.name):
            languages_files.save("de", {"solid": [i18n_po.Entry("Body", said="Körper")]})
            self.assertEqual(i18n_po.header(path)[lc.STATE_FIELD], lc.UNCHECKED)
            with open(path, encoding="utf-8") as stream:
                text = stream.read()
            with open(path, "w", encoding="utf-8") as stream:
                stream.write(text.replace(lc.UNCHECKED, "checked by a native speaker"))
            languages_files.save("de", {"solid": [i18n_po.Entry("Body", said="Bauteil")]})
            self.assertEqual(i18n_po.header(path)[lc.STATE_FIELD], "checked by a native speaker")

    def test_the_label_is_the_text_that_is_translated(self):
        with open(os.path.join(HERE, "fission180", "language_ui.py"), encoding="utf-8") as stream:
            self.assertIn('tr("%s")' % lc.UNCHECKED, stream.read())


if __name__ == "__main__":
    unittest.main()
