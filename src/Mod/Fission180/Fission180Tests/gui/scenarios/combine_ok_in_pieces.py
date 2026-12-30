# SPDX-License-Identifier: LGPL-2.1-or-later
"""Combine's OK before the preview has come: the design is computed a few steps at a time with the small window up
(combine_ui.accept, as Extrude, Revolve and Hole in ok_in_pieces.py), and Stop leaves the dialog open.

Home, a block 40 x 40 x 40, and Rod, a cylinder that stands out of its top; twenty copies of Home beside each other,
each made from the one before. Combine with Home as the target and Rod as the tool, its Join previewed. Then:
  A  Cut chosen, OK at once: there are safe points before the steps and between them; the design is what one recompute
     makes of it, each step computed once; one Undo takes all of it back
  B  Stop in the middle: the dialog is open and says so, some steps wait, nothing is computed by itself. Cancel: all is
     as it was before the dialog
  C  Stop in the middle, then OK: as A
  D  Stop, then Intersect chosen: its preview is whole; OK: that everywhere
  E  Ctrl+Z in the middle: the dialog is closed and all is as it was before
  F  OK once the first pieces of the preview are done: it goes on from there, the bodies are combined once
"""

import FreeCAD as App
import FreeCADGui as Gui
from Fission180Tests.gui import blend_steps
from Fission180Tests.gui import harness as h
from PySide6 import QtCore, QtTest, QtWidgets

V = App.Vector
COPIES = 20
s = {"points": [], "computed": []}


def doc():
    return App.ActiveDocument


def panel():
    from fission180 import taskui

    return taskui.current()


class Computed:
    def slotRecomputedObject(self, obj):
        s["computed"].append(obj.Name)


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("CombineOkInPieces").UndoMode = 1
    home = doc().addObject("PartDesign::Body", "Home")
    box = home.newObject("PartDesign::AdditiveBox", "HomeBox")
    box.Length = box.Width = box.Height = 40.0
    rod = doc().addObject("PartDesign::Body", "Rod")
    cylinder = rod.newObject("PartDesign::AdditiveCylinder", "RodCylinder")
    cylinder.Radius, cylinder.Height, cylinder.Placement = 8.0, 40.0, App.Placement(V(20, 20, 20), App.Rotation())
    last = home
    for i in range(COPIES):
        copy = doc().addObject("Part::Mirroring", "Copy%d" % i)
        copy.Source, copy.Base, copy.Normal = last, V(50 * (i + 1) - 5, 0, 0), V(1, 0, 0)
        last = copy
    doc().recompute()
    h.fit()
    s["whole"], s["undo"] = design(), len(doc().UndoNames)
    App.addDocumentObserver(Computed())


def design():
    """What there is: the faces and the size of the body and of every copy."""
    shapes = [doc().getObject(name).Shape for name in ["Home"] + ["Copy%d" % i for i in range(COPIES)]]
    return tuple((len(shape.Faces), round(shape.Volume, 4)) for shape in shapes)


def waiting():
    from fission180 import in_pieces

    return in_pieces.waiting(doc())


# -- what a person does -----------------------------------------------------------------------------
def opened():
    Gui.Selection.clearSelection()
    for name in ("Home", "Rod"):
        Gui.Selection.addSelection(doc().getObject(name))
    Gui.runCommand("Fission180_Combine")


def preview_there():
    h.caught_up(panel())
    if h.check("the dialog is open", panel() is not None):
        picked = panel().options["target"], panel().options["tools"]
        h.check("Home is the target, Rod the tool", picked == (doc().Home, [doc().Rod]), picked)
    h.check("the preview: joined everywhere", all(faces > 6 for faces, _size in design()), design())


def ok(end=None, at=3):
    """OK, each step a piece of its own; end(window) at the safe point number `at`."""
    from fission180 import in_pieces, in_pieces_ui

    kept = in_pieces.FIRST, in_pieces.PIECE_S, in_pieces_ui.SHOW_MS
    s["points"], s["computed"] = [], []

    def safe(window, done, total):
        s["points"].append((done, total, window.dialog.isVisible()))
        if end is not None and len(s["points"]) == at:
            end(window.dialog)

    in_pieces.FIRST, in_pieces.PIECE_S, in_pieces_ui.SHOW_MS, in_pieces_ui.ON_SAFE_POINT = 1, 0.0, 0, safe
    try:
        panel().accept()
    finally:
        in_pieces.FIRST, in_pieces.PIECE_S, in_pieces_ui.SHOW_MS = kept
        in_pieces_ui.ON_SAFE_POINT = None
    s["then"] = list(s["computed"])


def cut_and_ok(end=None, at=3):
    # (set, not chosen by hand: on a busy machine the preview had begun before the list was closed)
    panel().operation.setCurrentIndex(panel().operation.findText("Cut"))
    h.check("the change waits when OK is pressed", panel().dirty)
    ok(end, at)


def stop(dialog):
    next(b for b in dialog.findChildren(QtWidgets.QPushButton) if b.text() == "Stop").click()


def ctrl_z(dialog):
    QtTest.QTest.keyClick(dialog, QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


# -- the steps of the scenario ------------------------------------------------------------------------
def a():
    cut_and_ok()


def a_done():
    h.check("A OK closes the dialog", panel() is None)
    before = sum(1 for done, _total, _shown in s["points"] if not done)
    h.check("A stops before the steps and between them", 1 <= before < len(s["points"]), s["points"])
    h.check("A the small window is there", s["points"] and s["points"][-1][2], s["points"][-1:])
    s["made"] = design()
    wrong = [obj.Name for obj in doc().Objects if not obj.isValid()]
    h.check("A nothing waits, nothing is in error", not waiting() and not wrong, (waiting(), wrong))
    often = {name: s["then"].count(name) for name in s["then"] if s["then"].count(name) > 1}
    h.check("A no step is computed twice", s["then"] and not often, often)
    for obj in doc().Objects:
        obj.touch()
    doc().recompute()
    h.check("A as one recompute makes it", design() == s["made"] != s["whole"], (design(), s["made"]))


def undone():
    doc().undo()


def as_before(which):
    def check():
        h.caught_up(panel())
        h.check(which + ": as before the dialog", design() == s["whole"], design())
        h.check(which + ": nothing waits", panel() is None and not waiting(), waiting())
        h.check(which + ": no undo step more", len(doc().UndoNames) == s["undo"], (s["undo"], doc().UndoNames))

    check.__name__ = which
    return check


def b():
    cut_and_ok(stop, at=8)


def b_stopped():
    from fission180 import proposed_operation

    h.caught_up(panel())
    text = panel().message.text() if panel() is not None else "closed"
    h.check("B the dialog says so and stays", proposed_operation.STOPPED in text, text)
    h.check("B some steps were computed, some wait", s["then"] and waiting(), (s["then"], waiting()))
    h.check("B nothing is computed by itself", s["computed"] == s["then"], s["computed"][len(s["then"]):])


def cancel():
    h.task_button("Cancel")


def c_ok():
    ok()


def c_done():
    h.check("C OK closes the dialog", panel() is None)
    h.check("C the design of A", design() == s["made"] and not waiting(), (design(), s["made"], waiting()))


def d_another():
    blend_steps.choose(panel().operation, "Intersect")


def d_preview():
    h.caught_up(panel())
    s["another"] = design()
    same = [one == other for one, other in zip(s["another"], s["made"])]
    h.check("D the preview is whole", not waiting() and not any(same), (waiting(), same))
    h.check("D nothing says stopped", "Stopped" not in panel().message.text(), panel().message.text())
    h.task_button("OK")


def d_done():
    h.check("D that everywhere", panel() is None and design() == s["another"], design())


def e():
    cut_and_ok(ctrl_z, at=8)


def f():
    from fission180 import boolean_guard, piecewise

    turns, run, ran = piecewise.in_turns, boolean_guard.run.pieces, []

    def each(work, first=0.0):
        for done, _piece in enumerate(work, 1):
            while done >= 3:  # (the preview comes no further by itself)
                yield
            yield

    def counted(*args, **kwargs):
        ran.append(1)
        return run(*args, **kwargs)

    piecewise.in_turns, boolean_guard.run.pieces = each, counted
    try:
        p = panel()
        blend_steps.choose(p.operation, "Cut")
        h.wait_for(lambda: p._work is not None and ran, "the first pieces of the preview")
        h.check("F half way: the step is as it was", p.dirty and design() != s["made"], design())
        ok()
    finally:
        piecewise.in_turns, boolean_guard.run.pieces = turns, run
    h.check("F the bodies are combined once", len(ran) == 1, ran)


def f_done():
    h.check("F OK closes the dialog", panel() is None)
    h.check("F the design of A", design() == s["made"] and not waiting(), (design(), s["made"], waiting()))


BEGIN = [opened, preview_there]
h.run(
    "combine_ok_in_pieces",
    [new_design]
    + BEGIN + [a, a_done, undone, as_before("A undone")]
    + BEGIN + [b, b_stopped, cancel, as_before("B cancelled")]
    + BEGIN + [b, b_stopped, c_ok, c_done, undone, as_before("C undone")]
    + BEGIN + [b, d_another, d_preview, d_done, undone, as_before("D undone")]
    + BEGIN + [e, as_before("E")]
    + BEGIN + [f, f_done, undone, as_before("F undone")],
    paced_by="state",
)  # fmt: skip
