# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parameters a dialog's value box makes (`Name=value`): retyped after a refusal, replaced, OK,
Cancel. Only real input: clicks on edges and faces, keys typed into the dialog's boxes.

Before: a value refused after its parameter was made (a radius too big here) kept the
parameter, and typing `Rad=2` in the same box said "A parameter named 'Rad' already exists":
the box was stuck; a parameter made in a box and then replaced by a number there stayed after
OK, unused. A dialog's boxes now share the rule of parameters.read_in_dialog / dialog_ended.

A 40 x 30 x 10 box (real input).

A  Fillet (blend_field's boxes), the front top edge: `Rad=50` + Tab (too big: kept as typed,
   the dialog explains the limit); `Rad=2` + Tab: no "already exists", Rad is 2, the preview
   follows; OK: Rad stays and the fillet follows it.
B  Fillet, the right top edge: `Tmp=1` + Tab, then `1.5` + Tab; OK: Tmp is gone (made and
   replaced in that box, nothing uses it); Rad still there.
C  Fillet, the back top edge: `Gone=1` + Tab; Cancel: no parameter Gone.
D  Shell (preview.FormulaInput's boxes), the top face: `Gone2=1` + Tab; Cancel: no Gone2. Shell
   again: `Wall=20` + Tab (too thick: kept as typed, explained); `Wall=1` + Tab: no "already
   exists", Wall is 1; OK: Wall stays and the shell follows it.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
s = {}
FRONT_TOP = V(20, 0, 10)
RIGHT_TOP = V(40, 15, 10)
BACK_TOP = V(20, 30, 10)
TOP = V(20, 15, 10)


def params():
    from fission180 import parameters

    return {r["name"]: round(r["value"], 6) for r in parameters.user_rows(App.ActiveDocument)}


def users(name):
    from fission180 import parameters

    return parameters.users_of(App.ActiveDocument, name)


def type_settled(widget, text):
    """Click into the box, select what is there, type, Tab: the box settles it."""
    b.type_into(widget, text)
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Tab)
    h.settle()


def said(panel):
    """What the dialog and the pointer's tooltip say."""
    from Fission180Tests.gui import sketch_input as si

    text = panel.message.text() if panel is not None else ""
    return "%s | %s" % (text, si.tooltip())


def closed():
    return not Gui.Control.activeDialog()


# == A: Fillet, refused then retyped ========================================================
def a_fillet():
    Gui.Selection.clearSelection()
    h.ribbon("Fillet")


def a_edge():
    h.fit()
    h.click_edge(FRONT_TOP)


def a_too_big():
    p = b.blend_panel()
    h.check("A Fillet open, one edge", p is not None and len(p.refs) == 1, p and p.refs)
    if p is not None:
        type_settled(p.radius.widget, "Rad=50")


def a_retype():
    p = b.blend_panel()
    h.check("A Rad=50 made Rad", params().get("Rad") == 50.0, params())
    s["said_50"] = said(p)
    if p is not None:
        type_settled(p.radius.widget, "Rad=2")


def a_retyped():
    p = b.blend_panel()
    words = said(p)
    h.check("A Rad=2 again: no 'already exists'", "already exists" not in words, words)
    h.check("A ...Rad is 2 now", params().get("Rad") == 2.0, params())
    h.check(
        "A ...and the box shows 2",
        p is not None and abs(p.radius.value() - 2.0) < 1e-6,
        p and p.radius.value(),
    )
    h.task_button("OK")


a_retyped.done = closed
a_retyped.done_what = "the Fillet dialog to close"


def a_kept():
    h.check("A OK: Rad stays", params().get("Rad") == 2.0, params())
    h.check("A ...and the fillet follows it", bool(users("Rad")), users("Rad"))


# == B: made, then replaced in its box ======================================================
def b_fillet():
    Gui.Selection.clearSelection()
    h.ribbon("Fillet")


def b_edge():
    h.click_edge(RIGHT_TOP)


def b_tmp():
    p = b.blend_panel()
    h.check("B Fillet open, one edge", p is not None and len(p.refs) == 1, p and p.refs)
    if p is not None:
        type_settled(p.radius.widget, "Tmp=1")


def b_replace():
    p = b.blend_panel()
    h.check("B Tmp=1 made Tmp", params().get("Tmp") == 1.0, params())
    if p is not None:
        type_settled(p.radius.widget, "1.5")


def b_ok():
    h.task_button("OK")


b_ok.done = closed
b_ok.done_what = "the Fillet dialog to close"


def b_gone():
    got = params()
    h.check("B OK: Tmp (replaced, unused) is gone", "Tmp" not in got, got)
    h.check("B ...Rad is still there", got.get("Rad") == 2.0, got)


# == C: Cancel ==============================================================================
def c_fillet():
    Gui.Selection.clearSelection()
    h.ribbon("Fillet")


def c_edge():
    h.click_edge(BACK_TOP)


def c_gone():
    p = b.blend_panel()
    if p is not None:
        type_settled(p.radius.widget, "Gone=1")


def c_cancel():
    h.check("C Gone=1 made Gone", params().get("Gone") == 1.0, params())
    h.task_button("Cancel")


c_cancel.done = closed
c_cancel.done_what = "the Fillet dialog to close"


def c_checked():
    h.check("C Cancel: no parameter Gone", "Gone" not in params(), params())


# == D: Shell ===============================================================================
def d_shell():
    Gui.Selection.clearSelection()
    h.ribbon("Shell")


def d_top():
    h.fit()
    h.click(TOP)


def d_gone():
    p = sd.shell_panel()
    h.check(
        "D Shell open, the top face (with the rounds along it: Tangent Chain)",
        p is not None and len(p.names()) >= 1,
        p and p.names(),
    )
    if p is not None:
        type_settled(p.inside.widget, "Gone2=1")


def d_cancel():
    h.check("D Gone2=1 made Gone2", params().get("Gone2") == 1.0, params())
    h.task_button("Cancel")


d_cancel.done = closed
d_cancel.done_what = "the Shell dialog to close"


def d_shell_again():
    h.check("D Cancel: no parameter Gone2", "Gone2" not in params(), params())
    Gui.Selection.clearSelection()
    h.ribbon("Shell")


def d_top_again():
    h.click(TOP)


def d_too_thick():
    p = sd.shell_panel()
    if p is not None:
        type_settled(p.inside.widget, "Wall=20")


def d_retype():
    p = sd.shell_panel()
    h.check("D Wall=20 made Wall", params().get("Wall") == 20.0, params())
    if p is not None:
        type_settled(p.inside.widget, "Wall=1")


def d_retyped():
    p = sd.shell_panel()
    words = said(p)
    h.check("D Wall=1 again: no 'already exists'", "already exists" not in words, words)
    h.check("D ...Wall is 1 now", params().get("Wall") == 1.0, params())
    h.task_button("OK")


d_retyped.done = closed
d_retyped.done_what = "the Shell dialog to close"


def d_kept():
    got = params()
    h.check("D OK: Wall stays", got.get("Wall") == 1.0, got)
    h.check("D ...and the shell follows it", bool(users("Wall")), users("Wall"))
    h.check("D the parameters at the end: Rad and Wall", sorted(got) == ["Rad", "Wall"], got)


h.run(
    "params_dialog_made",
    b.box_steps("ParamsDialogMade")
    + [a_fillet, a_edge, a_too_big, a_retype, a_retyped, a_kept]
    + [b_fillet, b_edge, b_tmp, b_replace, b_ok, b_gone]
    + [c_fillet, c_edge, c_gone, c_cancel, c_checked]
    + [d_shell, d_top, d_gone, d_cancel, d_shell_again, d_top_again, d_too_thick, d_retype]
    + [d_retyped, d_kept],
    paced_by="state",
)
