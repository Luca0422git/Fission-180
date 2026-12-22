# SPDX-License-Identifier: LGPL-2.1-or-later
"""S finds a command by what it does, with the keyboard only.

A  "round": Fillet is in the list, no command that only has the letters in order.
B  "cube", Enter: Box starts (the first row is the best match).
C  Esc in the box: nothing starts.
"""

from PySide import QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import x_input as xi


def popup():
    from fission180 import search_ui

    for widget in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(widget, search_ui.CommandSearchDialog) and widget.isVisible():
            return widget
    return None


def rows():
    from PySide import QtCore

    listed = popup()._list
    items = [listed.item(k) for k in range(listed.count())]
    return [i.text().split("\n")[0].split("    [")[0] for i in items if i.data(QtCore.Qt.UserRole)]


def setup():
    from fission180 import home_ui

    home_ui.new_design()


def open_box():
    xi.tap("s")


open_box.done = lambda: popup() is not None and popup()._edit.hasFocus()
open_box.done_what = "the search box with the keyboard in it"


def typing(word):
    def step():
        for letter in word:
            xi.tap(letter)

    step.__name__ = "type_" + word
    step.done = lambda: popup() is not None and popup()._edit.text() == word
    step.done_what = "'%s' in the box" % word
    return step


def a_round():
    h.check("A round: Fillet", "Fillet" in rows()[:3], rows()[:8])


def esc():
    xi.tap("Escape")


esc.done = lambda: popup() is None
esc.done_what = "the box closed"


def c_nothing():
    from fission180 import taskui

    h.check("C Esc: nothing started", taskui.current() is None, taskui.current())


def b_cube():
    h.check("B cube: Box comes first", rows()[:1] == ["Box"], rows()[:5])


def enter():
    xi.tap("Return")


def b_box():
    from fission180 import taskui

    h.check("B Enter: it is Box", "Box" in type(taskui.current()).__name__, type(taskui.current()).__name__)


def started():
    from fission180 import taskui

    return popup() is None and taskui.current() is not None


def esc_box():
    xi.tap("Escape")


esc_box.done = lambda: not started()
esc_box.done_what = "Box closed"
enter.done = started
enter.done_what = "Box started"

h.run(
    "search_by_use",
    [setup, open_box, typing("round"), a_round, esc, c_nothing, open_box, typing("cube"), b_cube, enter, b_box, esc_box],
    paced_by="state",
)
