# SPDX-License-Identifier: LGPL-2.1-or-later
"""A tool key held down starts its tool once, also when Qt does not say that it repeats.

On Linux (X11) a held key arrives as release + press, again and again. Qt marks the pair as a
repeat only when both are in its queue at the moment it looks: with an idle window it often reads
the release alone, and the press after it looks like a new one (measured 2026-12-21: 465 of 572).
Extrude then opened a second time and lost the face picked for it (hunt_undo on GitHub, run
50865912305). Both halves of such a pair carry the same time; a finger's never do
(fission180/held_key.py).

A  E held on an idle window until Qt has passed five repeats off as new presses: Extrude is
   asked for once. (The tool itself is held off, so the window stays idle.)
B  E let go and pressed again, twice, quickly: asked for each time (a guard by time alone
   swallowed these on 2026-12-21).
"""

import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import x_input as xi

NAME = "Fission180_Extrude"
st = {"asked": 0, "since": None}


class _Presses(QtCore.QObject):
    """Counts the key presses the window gets: those Qt marks as repeats, and the others."""

    marked = 0
    plain = 0

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.ShortcutOverride:
                if event.isAutoRepeat():
                    self.marked += 1
                else:
                    self.plain += 1
        except Exception:
            pass
        return False


def setup():
    from fission180 import commands

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("KeysHeld")
    h.fit()
    h.check("X input is available", xi.available())
    st["make_way_for"] = commands.make_way_for

    def asked(name):
        if name == NAME:
            st["asked"] += 1
            return False  # (not started: the window stays idle)
        return st["make_way_for"](name)

    commands.make_way_for = asked
    st["presses"] = _Presses()
    st["window"] = QtWidgets.QApplication.focusWindow()
    st["window"].installEventFilter(st["presses"])


def a_hold():
    st["since"] = time.monotonic()
    xi.key("e", True)


# (a machine where Qt marks every repeat has nothing to show: 200 of them are enough)
a_hold.done = lambda: st["presses"].plain >= 6 or st["presses"].marked >= 200
a_hold.done_what = "the held E to repeat"


def a_let_go():
    xi.key("e", False)
    p = st["presses"]
    h.check(
        "A E held: Extrude is asked for once",
        st["asked"] == 1,
        "%d times (%d presses not marked as repeats, %d marked)" % (st["asked"], p.plain, p.marked),
    )
    st["asked"] = 0


def b_twice():
    xi.tap("e")
    xi.tap("e")


b_twice.done = lambda: st["asked"] >= 2
b_twice.done_what = "Extrude to be asked for at each press"


def b_check():
    h.check("B E pressed twice: asked for twice", st["asked"] == 2, st["asked"])


def end():
    from fission180 import commands

    st["window"].removeEventFilter(st["presses"])
    commands.make_way_for = st["make_way_for"]


h.run("keys_held", [setup, a_hold, a_let_go, b_twice, b_check, end], paced_by="state")
