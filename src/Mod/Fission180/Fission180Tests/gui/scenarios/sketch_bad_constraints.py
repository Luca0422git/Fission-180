# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch whose constraints are redundant or conflict says which, with the constraint list's
numbers, and shows them (bug report 2026-11-23: the timeline passed on FreeCAD's message,
which counts from 1 and named a needed constraint; ideally the UI highlights them).

A  Redundant: an arc and a line joined end to end by a Tangent, then a Point on Curve of the
   same end on the arc (constraint 3, which the Tangent already says), then the join of the
   line's other end (constraint 4, needed). The timeline's message for the sketch names
   constraint 3 in words and by number, never 4. Opened: the Sketch Palette says "Redundant
   constraint #3" (get_sketch's number, from 0: Luca, 2026-12-15, FreeCAD's own line said 101
   where get_sketch said 100); a click on that note shows the same in words beside the
   pointer and highlights constraint 3 in the sketch.
B  Conflicting: a line with a 10 mm and, later, a 20 mm horizontal distance (constraints 2 and
   4). The timeline's message names both; the palette's note says "Conflicting constraints
   #2, #4" and, clicked, highlights both.
In A and B one numbering is on screen (2026-12-16: FreeCAD's own "Redundant constraints: (4)",
counted from 1, showed next to the palette's "#3"): FreeCAD's solver line in its Sketch Edit
box is hidden, its Update and settings buttons are not, and no label on screen says FreeCAD's
numbers.
C  Under-constrained: a free line: the note says "4 left to define"; clicked, what can still
   move (the line or its ends) is selected (as FreeCAD's line's link did).
"""

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

V = App.Vector
s = {}


def explain():
    from fission180 import sketch_explain

    return sketch_explain


def told():
    from fission180 import commands

    return commands._TOLD.get("msg") or ""


def note():
    pal = si.palette()
    return pal.findChild(QtWidgets.QLabel, "Fission180PaletteFreedom") if pal else None


def note_text():
    label = note()
    return label.text() if label is not None else None


def message(sketch):
    from fission180 import timeline_ops

    item = timeline_ops.timeline(sketch.Document).find(sketch.Name)
    return item.message if item is not None else ""


def new_sketch(name):
    from fission180 import commands, sketch_ui

    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    sk.Label = name
    return sk


# -- A -----------------------------------------------------------------------------------------
def a_setup():
    App.newDocument("BadConstraints")
    sk = new_sketch("Redundant")
    sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10), 0.0, 1.5707963267948966))
    sk.addGeometry(Part.LineSegment(V(0, 10, 0), V(-20, 10, 0)))
    sk.addGeometry(Part.LineSegment(V(-20, 10, 0), V(-20, -10, 0)))
    sk.addConstraint(Sketcher.Constraint("Coincident", 0, 3, -1, 1))  # 0
    sk.addConstraint(Sketcher.Constraint("Radius", 0, 10.0))  # 1
    sk.addConstraint(Sketcher.Constraint("Tangent", 1, 1, 0, 2))  # 2
    sk.addConstraint(Sketcher.Constraint("PointOnObject", 1, 1, 0))  # 3 said by 2 already
    sk.addConstraint(Sketcher.Constraint("Coincident", 1, 2, 2, 1))  # 4 needed
    sk.addConstraint(Sketcher.Constraint("Vertical", 2))  # 5
    App.ActiveDocument.recompute()
    s["a"] = sk


a_setup.done = lambda: [i - 1 for i in s["a"].RedundantConstraints] == [3]
a_setup.done_what = "the solver to find constraint 3 redundant"


def a_timeline():
    text = message(s["a"])
    h.check("A: the timeline's message names constraint 3", "(constraint 3)" in text, text)
    h.check("A: ... and never the needed constraint 4", "4" not in text, text)
    h.check("A: ... in words", "Coincident" in text, text)
    h.check("A: ... as one plain line", "\n" not in text and "Remove the following" not in text, text)


def a_open():
    Gui.ActiveDocument.setEdit(s["a"].Name)


a_open.done = lambda: note_text() == "Redundant constraint #3"
a_open.done_what = 'the Sketch Palette to say "Redundant constraint #3" (numbered as get_sketch)'


def a_click():
    label = note()
    h.check("A: the note can be clicked", label.cursor().shape() == QtCore.Qt.PointingHandCursor)
    pos = label.rect().center()
    h.pointer_to(label, pos)
    QtTest.QTest.mouseClick(label, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)


a_click.done = lambda: explain().highlighted() == [3]
a_click.done_what = "constraint 3 to be highlighted"


def a_shown():
    text = told()
    h.check("A: the message names constraint 3 in words and by number", "(constraint 3)" in text and "Coincident" in text, text)
    h.check("A: ... and says it is highlighted", "highlighted" in text, text)
    h.check("A: the rings show", bool(explain().highlight_rings()))
    one_numbering("A", "(4)", "Redundant constraints")


def freecad_line():
    """FreeCAD's Sketch Edit box: {name: widget} of its solver line and buttons."""
    main = Gui.getMainWindow()
    for box in main.findChildren(QtWidgets.QWidget):
        if box.metaObject().className() == "SketcherGui::TaskSketcherMessages":
            return {
                name: box.findChild(QtWidgets.QWidget, name)
                for name in ("labelStatus", "labelStatusLink", "manualUpdate", "settingsButton")
            }
    return {}


def one_numbering(tag, freecad_numbers, freecad_words):
    """Only the palette's numbers (from 0) are on screen: FreeCAD's solver line (from 1) is
    hidden, its buttons are not, and no label shows FreeCAD's words or numbers."""
    line = freecad_line()
    h.check("%s: FreeCAD's Sketch Edit box is there" % tag, bool(line), line)
    for name in ("labelStatus", "labelStatusLink"):
        widget = line.get(name)
        h.check(
            "%s: FreeCAD's solver line (%s, counted from 1) is hidden" % (tag, name),
            widget is not None and not widget.isVisible(),
            widget is not None and (widget.isVisible(), widget.text()),
        )
    update = line.get("manualUpdate")
    h.check(
        "%s: FreeCAD's Update button stays (the palette has none)" % tag,
        update is not None and update.isVisible(),
    )
    shown = [
        label.text()
        for label in Gui.getMainWindow().findChildren(QtWidgets.QLabel)
        if label.isVisible() and label.text()
    ]
    h.check(
        "%s: no label on screen says FreeCAD's %s or %r" % (tag, freecad_words, freecad_numbers),
        not [t for t in shown if freecad_numbers in t or freecad_words in t],
        [t for t in shown if freecad_numbers in t or freecad_words in t],
    )


def a_close():
    explain().clear_highlight()
    Gui.ActiveDocument.resetEdit()


a_close.done = lambda: h.in_sketch() is None
a_close.done_what = "the sketch to close"


# -- B -----------------------------------------------------------------------------------------
def b_setup():
    sk = new_sketch("Conflict")
    sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)))
    sk.addGeometry(Part.LineSegment(V(10, 0, 0), V(10, 5, 0)))
    sk.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))  # 0
    sk.addConstraint(Sketcher.Constraint("Horizontal", 0))  # 1
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10.0))  # 2
    sk.addConstraint(Sketcher.Constraint("Coincident", 0, 2, 1, 1))  # 3
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 20.0))  # 4 fights 2
    sk.addConstraint(Sketcher.Constraint("Vertical", 1))  # 5
    App.ActiveDocument.recompute()
    s["b"] = sk


b_setup.done = lambda: sorted(i - 1 for i in s["b"].ConflictingConstraints) == [2, 4]
b_setup.done_what = "the solver to find constraints 2 and 4 in conflict"


def b_timeline():
    text = message(s["b"])
    h.check("B: the timeline's message names constraints 2 and 4", "(constraints 2 and 4)" in text, text)


def b_open():
    Gui.ActiveDocument.setEdit(s["b"].Name)


b_open.done = lambda: note_text() == "Conflicting constraints #2, #4"
b_open.done_what = 'the Sketch Palette to say "Conflicting constraints #2, #4" (as get_sketch)'


def b_click():
    label = note()
    pos = label.rect().center()
    h.pointer_to(label, pos)
    QtTest.QTest.mouseClick(label, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)


b_click.done = lambda: sorted(explain().highlighted()) == [2, 4]
b_click.done_what = "constraints 2 and 4 to be highlighted"


def b_shown():
    text = told()
    h.check("B: the message names both dimensions by number", "(constraints 2 and 4)" in text, text)
    one_numbering("B", "(3, 5)", "Over-constrained")


def b_close():
    explain().clear_highlight()
    Gui.ActiveDocument.resetEdit()


b_close.done = lambda: h.in_sketch() is None
b_close.done_what = "the sketch to close"


# -- C -----------------------------------------------------------------------------------------
def c_setup():
    sk = new_sketch("Loose")
    sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 5, 0)))
    App.ActiveDocument.recompute()
    s["c"] = sk
    Gui.ActiveDocument.setEdit(sk.Name)


c_setup.done = lambda: note_text() == "4 left to define"
c_setup.done_what = 'the Sketch Palette to say "4 left to define"'


def c_click():
    label = note()
    h.check("C: the note can be clicked", label.cursor().shape() == QtCore.Qt.PointingHandCursor)
    line = freecad_line().get("labelStatus")
    h.check("C: FreeCAD's solver line is hidden", line is not None and not line.isVisible())
    Gui.Selection.clearSelection()
    pos = label.rect().center()
    h.pointer_to(label, pos)
    QtTest.QTest.mouseClick(label, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)


def _selected():
    """The selected elements' own names ("Edge1"; in a body the selection names the sketch
    from the body: "Sketch002.Edge1")."""
    out = []
    for resolve in (1, 0):
        for sel in Gui.Selection.getSelectionEx("", resolve):
            out += [sub.split(".")[-1] for sub in sel.SubElementNames]
    return out


c_click.done = lambda: "can still move" in told()
c_click.done_what = "the click to be answered by the pointer"


def c_shown():
    # (FreeCAD's Sketcher_SelectElementsWithDoFs selects the line, or its ends, by how the
    # solver found them free)
    selected = _selected()
    h.check(
        "C: what can still move is selected (the line or its ends)",
        bool({"Edge1", "Vertex1", "Vertex2"} & set(selected)),
        (selected, [(sel.ObjectName, sel.SubElementNames) for sel in Gui.Selection.getSelectionEx("", 0)]),
    )


def c_close():
    Gui.Selection.clearSelection()
    Gui.ActiveDocument.resetEdit()


c_close.done = lambda: h.in_sketch() is None
c_close.done_what = "the sketch to close"


h.run(
    "sketch_bad_constraints",
    [a_setup, a_timeline, a_open, a_click, a_shown, a_close, b_setup, b_timeline, b_open, b_click, b_shown, b_close,
     c_setup, c_click, c_shown, c_close],
    paced_by="state",
)
