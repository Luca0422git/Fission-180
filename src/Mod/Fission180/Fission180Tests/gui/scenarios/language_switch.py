# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window in another language: chosen in Preferences, there after a restart, and back.

A  Preferences > General > User Language: the computer's language first, then the 13 by their own names. German
   chosen: the line under the list says in German and in English that no native speaker has checked it, its button opens the
   guide; English chosen: no such line. German, OK: a note says in both languages to restart; both settings (Fission
   180's and FreeCAD's) are in the settings file.
B  Fission 180 started again with that profile (language_child.py): the ribbon and FreeCAD's own menus are in German,
   FreeCAD's Help menu is still known as Help (Report a Problem goes into it), Help > About says who checked the language, Home says
   nothing (the person chose it). There English is chosen, OK.
C  Started again: the ribbon and FreeCAD's menus are in English.
D  A new person on a German computer: the window is in German, Home says so in both languages; [English].
E  Started again: English.

The German is a small file of this scenario's own in the profile's languages folder, which wins over the program's."""

import os
import re
import shutil
import tempfile

import FreeCAD as App
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import another_start
from Fission180Tests.gui import harness as h

s = {"urls": [], "told": []}
UNCHECKED = "translated by AI, not yet checked by a native speaker"
WORDS = {
    "SOLID": "VOLUMEN",
    "Extrude": "Extrusion",
    "Preferences": "Einstellungen",
    UNCHECKED: "von einer KI übersetzt, noch von niemandem geprüft",
    "Restart Fission 180 to see it in the new language.": "Starte Fission 180 neu, um es in der neuen Sprache zu sehen.",
    "Fission 180 is now in {language}. Change it in Preferences.": "Fission 180 ist jetzt auf {language}. Ändern: Einstellungen.",
}


def words(folder):
    """The small German file, in `folder`/de."""
    from fission180 import i18n_po

    os.makedirs(os.path.join(folder, "de"), exist_ok=True)
    head = i18n_po.Entry("", said="Language: de\nX-Translation-State: %s\n" % UNCHECKED)
    with open(os.path.join(folder, "de", "zz_test.po"), "w", encoding="utf-8") as stream:
        stream.write(i18n_po.write([head] + [i18n_po.Entry(k, said=v) for k, v in WORDS.items()]))


def dialog():
    from fission180 import preferences_ui

    d = preferences_ui._state.get("dialog")
    try:
        return d if d is not None and d.isVisible() else None
    except RuntimeError:
        return None


def on_disk(name):
    """What the settings file says for each `name`d text (Fission 180's and FreeCAD's "Language" both)."""
    with open(App.ConfigGet("UserParameter"), encoding="utf-8") as handle:
        return sorted(re.findall(r'<FCText Name="%s">([^<]*)<' % name, handle.read()))


# -- A ------------------------------------------------------------------------------------------------
def a_open():
    from fission180 import commands, i18n, language_ui, preferences_ui

    h.check("the program to start again is found", another_start.program() is not None, App.getHomePath())
    s["before"] = tempfile.mkdtemp(prefix="language-new-")  # (as it is now, for D: nobody has chosen anything)
    App.saveParameter()
    shutil.copytree(another_start.profile(), s["before"], dirs_exist_ok=True, symlinks=True)
    words(i18n.own_folder())
    s["folder"], s["own"] = i18n.folder, tempfile.mkdtemp(prefix="language-files-")
    words(s["own"])
    i18n.folder = lambda: s["own"]  # (the program's files: only the header matters here)
    language_ui.OPEN_URL = s["urls"].append
    s["tell"] = commands.tell
    commands.tell = lambda text: s["told"].append(str(text))
    preferences_ui.show("general")


a_open.done = lambda: dialog() is not None
a_open.done_what = "Preferences is open"


def a_list():
    d = dialog()
    box = d.widgets["language"]
    names = [box.itemText(i) for i in range(box.count())]
    h.check("A the computer's language is first", names[0].startswith("Same as the computer ("), names)
    h.check("A then the 13, by their own names", len(names) == 14 and "Deutsch (German)" in names, names)
    h.check("A nothing chosen: the computer's", box.currentIndex() == 0)
    state = d.language_state
    h.check("A English: nothing about a check", not state.isVisible())
    box.setCurrentIndex(box.findData("de"))
    h.check("A German: the line in both languages", state.text.text() == WORDS[UNCHECKED] + "\n" + UNCHECKED, state.text.text())
    h.check("A ... is seen", state.isVisible())
    QtTest.QTest.mouseClick(state.help, QtCore.Qt.LeftButton)
    h.check("A Help correct it opens the guide", len(s["urls"]) == 1 and s["urls"][0].endswith("/languages.md"), s["urls"])
    box.setCurrentIndex(box.findData("en"))
    h.check("A English chosen: the line goes", not state.isVisible())
    box.setCurrentIndex(box.findData("de"))
    QtTest.QTest.mouseClick(d.ok_button, QtCore.Qt.LeftButton)


a_list.done = lambda: dialog() is None and on_disk("Language") == ["German", "de"]
a_list.done_what = "both settings on the disk"


def a_said():
    from fission180 import commands, i18n

    want = WORDS["Restart Fission 180 to see it in the new language."]
    h.check("A it says in both languages to restart", s["told"] and s["told"][-1].startswith(want + "\nRestart"), s["told"])
    commands.tell = s["tell"]
    i18n.folder = s["folder"]
    s["profile"] = tempfile.mkdtemp(prefix="language-")
    shutil.copytree(another_start.profile(), s["profile"], dirs_exist_ok=True, symlinks=True)


# -- B to E ---------------------------------------------------------------------------------------------
def start(key, folder, expect, **env):
    env = dict({"FISSION180_LANGUAGE": None, "FISSION180_LANGUAGE_EXPECT": expect}, **env)
    s[key] = another_start.Start("language_child_" + key, "language_child.py", s[folder], env)


def step(key, label, folder, expect, **env):
    def begin():
        start(key, folder, expect, **env)

    begin.__name__ = "start_" + key
    begin.done = lambda: key in s and s[key].finished()
    begin.done_what = "the other Fission 180 to finish its checks"
    begin.timeout_s = 300

    def report():
        s[key].report(label)

    report.__name__ = "report_" + key
    return [begin, report]


def d_words():
    words(os.path.join(s["before"], os.path.relpath(App.getUserAppDataDir(), another_start.profile()), "languages"))


def tidy():
    for key in ("profile", "before", "own"):
        shutil.rmtree(s[key], ignore_errors=True)


GERMAN = {"LANG": "de_DE.UTF-8", "LC_ALL": None, "LANGUAGE": None}
h.run(
    "language_switch",
    [a_open, a_list, a_said]
    + step("german", "B German", "profile", "chosen")
    + step("english", "C English again", "profile", "english")
    + [d_words]
    + step("new", "D a new person", "before", "new", **GERMAN)
    + step("stays", "E English, on the German computer", "before", "english", **GERMAN)
    + [tidy],
    paced_by="state",
)
