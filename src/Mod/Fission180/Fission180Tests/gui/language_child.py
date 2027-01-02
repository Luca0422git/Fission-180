# SPDX-License-Identifier: LGPL-2.1-or-later
"""The other starts of scenario language_switch (scenarios/language_switch.py starts it; not a scenario of its own).
FISSION180_LANGUAGE_EXPECT: "chosen" (German, chosen in Preferences; goes back to English there), "new" (German, from
the computer; goes back with Home's button), "english"."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

EXPECT = os.environ.get("FISSION180_LANGUAGE_EXPECT", "english")
GERMAN = EXPECT != "english"
s = {}


def seen(button):
    """The text on a button as Qt has it (its text() gives the English back)."""
    text = QtWidgets.QAbstractButton.text
    return getattr(text, "fission180_old", text)(button)


def notice():
    from fission180 import home_ui

    page = home_ui.view()
    return page.notices.language.line if page is not None else None


def fission():
    Gui.activateWorkbench("Fission180Workbench")  # (the tests' profile opens in FreeCAD's own)


def _ribbon():
    from fission180 import shell

    return shell.ribbon()


fission.done = lambda: _ribbon() is not None and _ribbon().isVisible()
fission.done_what = "the ribbon"


def start():
    from fission180 import i18n, ribbon_ui, shell

    want = "de" if GERMAN else "en"
    h.check("the window's language", i18n.language() == want, i18n.language())
    ribbon = shell.ribbon()
    solid = seen(ribbon.tab_buttons["solid"])
    h.check("the ribbon's first tab", solid == ("VOLUMEN" if GERMAN else "SOLID"), solid)
    h.check("... is SOLID to the program", ribbon.tab_buttons["solid"].text() == "SOLID")
    freecad = App.ParamGet("User parameter:BaseApp/Preferences/General").GetString("Language", "")
    h.check("FreeCAD was told", freecad == ("German" if GERMAN else "English"), freecad)
    menus = {a.menu().objectName(): a for a in Gui.getMainWindow().menuBar().actions() if a.menu() is not None}
    s["help"] = menus.get("&Help")
    text = s["help"].text() if s["help"] is not None else sorted(menus)
    h.check("FreeCAD's Help menu", text == ("&Hilfe" if GERMAN else "&Help"), text)
    h.check("... is known as Help", s["help"] is not None and ribbon_ui._is_freecad_menu(s["help"], "Help"))
    from fission180 import home_ui

    home_ui.show()


start.done = lambda: notice() is not None and notice().parentWidget().isVisible()
start.done_what = "Home"


def home():
    line = notice()
    if EXPECT != "new":
        h.check("Home says nothing about the language", not line.isVisible())
        return
    want = "Fission 180 ist jetzt auf Deutsch. Ändern: Einstellungen.\nFission 180 is now in German. Change it in Preferences."
    h.check("Home says it in both languages", line.isVisible() and line.text.text() == want, line.text.text())
    h.check("... without stopping anything", QtWidgets.QApplication.activeModalWidget() is None)


def about():
    from fission180 import i18n

    h.state["allow_native_dialogs"] = True  # (FreeCAD's own About window is what is looked at)
    s["folder"] = i18n.folder
    i18n.folder = i18n.own_folder  # (its header is what the program's files say)
    QtCore.QTimer.singleShot(0, lambda: Gui.runCommand("Std_About"))


def about_window():
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if widget.metaObject().className() == "Gui::Dialog::AboutDialog" and widget.isVisible():
            return widget
    return None


about.done = lambda: about_window() is not None and bool(about_window().property("fission180LookedAt"))
about.done_what = "Help > About"


def about_says():
    from fission180 import i18n

    labels = about_window().findChildren(QtWidgets.QLabel, "Fission180AboutLanguage")
    if GERMAN:
        text = labels[0].text() if labels else ""
        ok = "geprüft" in text and "not yet checked by a native speaker" in text and text.startswith("Deutsch (German)")
        h.check("About says once who has checked the language", len(labels) == 1 and ok, text)
    else:
        h.check("About says nothing about it", not labels)
    i18n.folder = s["folder"]
    about_window().close()


about_says.done = lambda: about_window() is None


def after_about():
    h.state["allow_native_dialogs"] = False


def back():
    from fission180 import preferences_ui

    if EXPECT == "new":
        button = notice().findChild(QtWidgets.QPushButton, "Fission180HomeLanguageEnglish")
        QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
    elif EXPECT == "chosen":
        d = preferences_ui.show("general")
        box = d.widgets["language"]
        h.check("Preferences: German is chosen", box.currentData() == "de", box.currentData())
        box.setCurrentIndex(box.findData("en"))
        QtTest.QTest.mouseClick(d.ok_button, QtCore.Qt.LeftButton)


def _english():
    from fission180 import language_choice

    return language_choice.now() == "en"


back.done = _english
back.done_what = "English chosen"

h.run(os.environ.get("FISSION180_SCENARIO", "language_child"), [fission, start, home, about, about_says, after_about, back], paced_by="state")
