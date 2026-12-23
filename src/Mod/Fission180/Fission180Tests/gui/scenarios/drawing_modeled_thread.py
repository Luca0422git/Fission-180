# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stud with a modeled thread on a drawing, in the window: the base view placed with clicks shows it 21 high and with
its thread; the note on the sheet that says what takes long while FreeCAD works out lines comes after two seconds (by a
clock the test drives), names the modeled thread, and goes when the lines are there. The copy the view draws from shows
neither in the design nor in the browser."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import project_steps as ps
from Fission180Tests.headless import drawing_threads_check as threads

s = {"clock": 100.0}


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    s["doc"] = App.newDocument("Stud")
    s["part"], _step = threads.stud(s["doc"], "Stud")
    s["doc"].recompute()
    h.fit()


def sheet(view):
    from fission180 import drawing, drawing_light

    wide, high = ps.extent(view)
    h.check("21 high and 16 wide", abs(high - 21) < 0.05 and abs(wide - 16) < 0.05, (wide, high))
    h.check("with the thread's lines", len(view.getVisibleEdges()) > 40, len(view.getVisibleEdges()))
    h.check("drawn from the light copy, showing the part", drawing_light.is_copy(view.Source[0])
            and drawing._view_sources(view) == [s["part"]])  # fmt: skip
    note()


def note():
    from fission180 import drawing_ui, drawing_wait

    viewport = drawing_ui.STATE["input"].gv.viewport()
    drawing_wait.clock = lambda: s["clock"]
    name = s["doc"].Name

    def shown():
        found = [w for w in viewport.children() if w.objectName() == drawing_wait.NAME and w.isVisible()]
        return found[0].text() if found else ""

    try:
        drawing_wait.look(name, True, viewport)
        s["clock"] += 1.5
        drawing_wait.look(name, True, viewport)
        h.check("nothing is said in the first moments", not shown(), shown())
        s["clock"] += 6
        drawing_wait.look(name, True, viewport)
        h.check("then what takes long", "7 s so far" in shown() and "modeled thread of a part" in shown(), shown())
        QtWidgets.QApplication.processEvents()  # (painted)
        picture = viewport.grab().toImage()
        label = next(w for w in viewport.children() if w.objectName() == drawing_wait.NAME)
        at = label.geometry()
        inside = {picture.pixelColor(x, at.center().y()).name() for x in range(at.left() + 2, at.right() - 2)}
        h.check("its words can be read", len(inside) > 5 and viewport.rect().contains(at), (at, len(inside)))
        # (not h.shot: while it waits the drawing looks again, is not busy, and takes the note away)
        picture.save(os.path.join(h.OUT_DIR, "drawing_modeled_thread-note.png"))
        drawing_wait.look(name, False, viewport)
        h.check("and it goes when the lines are there", not shown(), shown())
    finally:
        import time

        drawing_wait.clock = time.monotonic


def no_copies_shown():
    from fission180 import drawing_light

    copies = [o for o in s["doc"].Objects if drawing_light.is_copy(o)]
    h.check("one copy, and it does not show", len(copies) == 1 and not copies[0].ViewObject.Visibility, copies)
    h.shot("design")


h.run("drawing_modeled_thread", [setup] + ps.drawing("A", sheet, orientation="Front") + [no_copies_shown], paced_by="state")
