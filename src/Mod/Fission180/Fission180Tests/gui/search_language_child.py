# SPDX-License-Identifier: LGPL-2.1-or-later
"""The other starts of scenario search_language (not a scenario of its own): FISSION180_SEARCH_LANGUAGE is "de" or "ja".

A  A word of the language, as a keyboard without its accents (or its kana) has it: the command is the first row, by its
   translated name, nothing beside it.
B  The English name: the same command, its English name in grey behind.
C  The words for what a command does stay English: "cube" finds Box.
D  FreeCAD's own commands are found by FreeCAD's translation of them.
E  Enter runs the first row.
F  Preferences > Keyboard finds a command both ways."""

import os

from PySide import QtCore, QtGui, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import x_input as xi

CODE = os.environ.get("FISSION180_SEARCH_LANGUAGE", "de")
# typed, the English of the first row, its name as shown
HERE = {
    "de": [("flache vers", "Offset Face", "Fläche versetzen"), ("FLAECHE VERSETZ", "Offset Face", "Fläche versetzen"), ("verrund", "Fillet", "Verrundung")],
    "ja": [("ふぃれっと", "Fillet", "フィレット"), ("面をｵﾌｾｯﾄ", "Offset Face", "面をオフセット"), ("押し出し", "Extrude", "押し出し")],
}[CODE]
BOX = {"de": "Quader", "ja": "直方体"}[CODE]
FREECAD = {"de": ("achsenkr", "Std_AxisCross"), "ja": ("座標軸", "Std_AxisCross")}[CODE]
s = {}


def popup():
    from fission180 import search_ui

    for widget in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(widget, search_ui.CommandSearchDialog) and widget.isVisible():
            return widget
    return None


def rows():
    """[(the row as Qt draws it, the English beside it, the command)]"""
    from fission180 import search_ui

    model = popup()._list.model()
    cells = [model.index(k, 0) for k in range(model.rowCount())]
    return [
        (str(c.data()).split("\n")[0].split("    ")[0], c.data(search_ui.BESIDE), c.data(QtCore.Qt.UserRole)) for c in cells
    ]


def type_in(text):
    """What is in the box is replaced by `text` as an input method gives it (Japanese has no key per letter)."""
    edit = popup()._edit
    edit.selectAll()
    event = QtGui.QInputMethodEvent()
    event.setCommitString(text)
    QtWidgets.QApplication.sendEvent(edit, event)


def setup():
    from fission180 import home_ui, i18n

    h.check("the window's language", i18n.language() == CODE, i18n.language())
    home_ui.new_design()


def open_box():
    xi.tap("s")


open_box.done = lambda: popup() is not None and popup()._edit.hasFocus()
open_box.done_what = "the search box with the keyboard in it"


def a_here():
    for typed, english, there in HERE:
        type_in(typed)
        first = rows()[0] if rows() else None
        h.check("A '%s' finds %s" % (typed, english), first is not None and first[0] == there, rows()[:4])
        h.check("A ... with nothing beside it", first is not None and first[1] == "", first)


def b_english():
    for _typed, english, there in HERE:
        type_in(english.lower())
        h.check("B '%s' finds it too, the English beside it" % english, rows()[:1] and rows()[0][:2] == (there, english), rows()[:4])


def b_seen():
    """The English is on the screen: the row differs from the same one without it."""
    from fission180 import search_ui

    h.shot("search_language_%s" % CODE)
    listed = popup()._list
    rect = listed.visualItemRect(listed.item(0))
    seen = listed.viewport().grab(rect).toImage()
    listed.item(0).setData(search_ui.BESIDE, "")
    h.check("B ... is drawn", seen != listed.viewport().grab(rect).toImage())


def c_words():
    type_in("cube")
    h.check("C 'cube' finds the Box", rows()[:1] and rows()[0][:2] == (BOX, "Box"), rows()[:4])


def d_freecad():
    typed, command = FREECAD
    type_in(typed)
    found = [r for r in rows() if r[2] == command]
    h.check("D FreeCAD's own by its translation", bool(found) and found[0][1] == "", rows()[:8])


def e_type():
    type_in(BOX)
    h.check("E the Box is first", rows()[:1] and rows()[0][0] == BOX, rows()[:3])


def e_enter():
    xi.tap("Return")


def started():
    from fission180 import taskui

    return popup() is None and taskui.current() is not None


e_enter.done = started
e_enter.done_what = "Box started"


def e_box():
    from fission180 import taskui

    h.check("E Enter: it is Box", "Box" in type(taskui.current()).__name__, type(taskui.current()).__name__)
    xi.tap("Escape")


e_box.done = lambda: not started()
e_box.done_what = "Box closed"


def f_keyboard():
    from fission180 import preferences_ui

    page = preferences_ui.KeyboardPage()
    for typed, english, _there in HERE:
        for text in (typed, english):
            page.search.setText(text)
            left = [str(row[0]) for i, row in enumerate(page.rows) if not page.table.isRowHidden(i)]
            h.check("F Keyboard: '%s'" % text, english in left and len(left) < 15, left[:15])
    page.deleteLater()


h.run(
    "search_language_" + CODE,
    [setup, open_box, a_here, b_english, b_seen, c_words, d_freecad, e_type, e_enter, e_box, f_keyboard],
    paced_by="state",
)
