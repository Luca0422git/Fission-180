# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Pipe's Distance, the Start Point of a Pattern on Path and a text's Character Spacing take a
parameter or a formula, with real input (the parity round of 2026-12-22).

P  A pipe d 2 along a 40 mm line: Distance `Share / 2` (Share = 1) is half of it (20 pi mm3), listed;
   "2 * Share" (2) is refused in words; OK; Share = 0.5: a quarter; opened again: the formula is
   listed, 0.5 typed over it: Share does nothing any more.
S  Bosses along a line of 38 mm: Start Point `Share`, Share 0 -> 0.02: the step follows; Share = -1
   fails the step in words (it does not start "nearest the objects"); back: it is right again.
T  A text: Character Spacing `Gap * 2` (Gap = 10): 20 %, listed; OK; Gap = 50: the text is wider.
   Its dialog opened again lists the formula; the arrow keys make it a number again.
"""

import json
import math
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import inspect_steps as ins
from Fission180Tests.gui import pattern_steps as ps
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import primitive_input as pi
from Fission180Tests.gui import text_input as ti

V = App.Vector
s = {}


def doc():
    return App.ActiveDocument


def put(name, value):
    from fission180 import parameters

    parameters.set_user(doc(), name, value)
    doc().recompute()


def near(a, b, tol=1e-5):
    return abs(a - b) <= tol * max(1.0, abs(b))


def failed(words):
    """The Report view says why the step failed, and nothing else."""
    QtWidgets.QApplication.processEvents()  # (the Report view writes its lines then)
    said = [line for line in h.new_errors() if "Error'>" in line]
    h.check("the reason in words", said and all(words in line for line in said), said)


# -- P -------------------------------------------------------------------------------------------
def pipe_of(share):
    return near(pi.total_volume(), 40.0 * share * math.pi)


def p_setup():
    from fission180 import parameters, pipe
    from Fission180Tests.golden.builder import Builder

    Gui.activateWorkbench("Fission180Workbench")
    builder = Builder(App.newDocument("SharePipe"))
    parameters.add_user(doc(), "Share", "", "1")
    line = {"line": [0, 0, 40, 0], "name": "l"}
    builder.run({"op": "sketch", "id": "s1", "plane": "XY", "geometry": [line]})
    sketch = doc().findObjects("Sketcher::SketchObject")[0]
    s["pipe"] = pipe.make([(sketch, "Edge1")], {"section_size": 2.0, "operation": "new_body"})
    doc().recompute()
    h.fit()
    h.check("P: the whole pipe", pipe_of(1.0), pi.total_volume())
    ins.double_click_timeline(s["pipe"])


p_setup.done = lambda: pi.pipe_panel() is not None
p_setup.done_what = "the pipe opened for editing"


def p_half():
    di.type_into(pi.pipe_panel().distance, "Share / 2")


p_half.done = lambda: pipe_of(0.5)
p_half.done_what = "half of the pipe"


def p_too_far():
    p = pi.pipe_panel()
    h.check("P: listed", "Distance = Share / 2" in p.formulas.text(), p.formulas.text())
    h.check("P: 0.5 in the box", near(p.distance.value(), 0.5), p.distance.value())
    h.shot("P-formula")
    di.type_into(p.distance, "2 * Share")


p_too_far.done = lambda: "to 1" in pi.pipe_panel().message.text()
p_too_far.done_what = "2 is refused in words"


def p_ok():
    di.type_into(pi.pipe_panel().distance, "Share / 2")
    h.task_button("OK")


p_ok.done = lambda: pi.no_dialog()
p_ok.done_what = "the dialog closed"


def p_follows():
    h.check("P: OK keeps the half", pipe_of(0.5), pi.total_volume())
    put("Share", "0.5")
    h.check("P: Share = 0.5: a quarter", pipe_of(0.25), pi.total_volume())
    put("Share", "3")
    h.check("P: 1.5 of the path fails the step", "Invalid" in helper().State, helper().State)
    failed("a share of the path")
    put("Share", "0.5")
    h.check("P: and back", pipe_of(0.25), pi.total_volume())
    ins.double_click_timeline(s["pipe"])


def helper():
    return next(o for o in doc().Objects if getattr(o, "Edges", None) and hasattr(o, "Distance"))


p_follows.done = lambda: pi.pipe_panel() is not None
p_follows.done_what = "the pipe opened again"


def p_number():
    p = pi.pipe_panel()
    h.check("P: the formula is still listed", "Distance = Share / 2" in p.formulas.text())
    di.type_into(p.distance, "0.5")


p_number.done = lambda: pipe_of(0.5)
p_number.done_what = "a number typed over it"


def p_number_ok():
    h.check("P: no formula listed", "Distance" not in pi.pipe_panel().formulas.text())
    h.task_button("OK")


p_number_ok.done = lambda: pi.no_dialog()
p_number_ok.done_what = "the dialog closed"


def p_free():
    put("Share", "0.2")
    h.check("P: Share does nothing any more", pipe_of(0.5), pi.total_volume())


# -- S -------------------------------------------------------------------------------------------
def pattern():
    from fission180 import pattern as pt

    return next(o for o in doc().Objects if pt.is_pattern(o))


def middles():
    return sorted(round(x, 3) for x, _y in ps.circle_centres(pattern().Shape, 2.0, z=14))


def s_setup():
    from fission180 import parameters
    from Fission180Tests.golden.builder import Builder

    builder = Builder(App.newDocument("ShareStart"))
    parameters.add_user(doc(), "Share", "", "0")
    folder = os.path.join(os.path.dirname(h.__file__), "..", "golden", "models")
    with open(os.path.join(folder, "pattern_path_bosses.json"), encoding="utf-8") as file:
        for step in json.load(file)["steps"]:
            builder.run(step)
    doc().recompute()
    s["at"] = middles()
    h.fit()
    ins.double_click_timeline(pattern())


s_setup.done = lambda: ps.panel() is not None
s_setup.done_what = "the pattern opened for editing"


def s_type():
    di.type_into(ps.panel().start_point, "Share")


s_type.done = lambda: "Start Point = Share" in ps.panel().formulas.text()
s_type.done_what = "the formula is listed"


def s_ok():
    h.shot("S-formula")
    h.task_button("OK")


s_ok.done = lambda: pi.no_dialog()
s_ok.done_what = "the dialog closed"


def s_follows():
    step = pattern()
    h.check("S: bound to Share", "StartPoint" in dict(step.ExpressionEngine), step.ExpressionEngine)
    start = middles()
    h.check("S: from the path's start", len(start) == 4, start)
    put("Share", "-1")
    h.check("S: -1 fails the step", "Invalid" in pattern().State, pattern().State)
    said = pattern().getStatusString()
    h.check("S: in words", "0 (its start) to 1" in said, said)
    failed("0 (its start) to 1")
    put("Share", "0.02")
    h.check("S: 0.02 computes", "Invalid" not in pattern().State, pattern().State)
    h.check("S: StartPoint follows", near(pattern().StartPoint, 0.02), pattern().StartPoint)
    put("Share", "0")
    h.check("S: back", middles() == start, (middles(), start))
    ins.double_click_timeline(step)


s_follows.done = lambda: ps.panel() is not None
s_follows.done_what = "the pattern opened again"


def s_number():
    p = ps.panel()
    h.check("S: listed again", "Start Point = Share" in p.formulas.text(), p.formulas.text())
    di.type_into(p.start_point, "0.05")


s_number.done = lambda: "Start Point" not in ps.panel().formulas.text()
s_number.done_what = "a number typed over it"


def s_number_ok():
    h.task_button("OK")


s_number_ok.done = lambda: pi.no_dialog()
s_number_ok.done_what = "the dialog closed"


def s_free():
    step = pattern()
    h.check("S: a number again", "StartPoint" not in dict(step.ExpressionEngine))
    h.check("S: 0.05 kept", near(step.StartPoint, 0.05), step.StartPoint)


# -- T -------------------------------------------------------------------------------------------
def t_new():
    from fission180 import parameters

    App.newDocument("ShareText")
    parameters.add_user(doc(), "Gap", "", "10")
    h.fit()
    h.ribbon("Create Sketch")


def t_xy():
    pl.click_square("XY_Plane")


t_xy.done = lambda: h.in_sketch() is not None
t_xy.done_what = "a sketch on XY"


def t_open():
    s["sketch"] = h.in_sketch()
    h.view().viewTop()
    cam = h.view().getCameraNode()
    cam.height.setValue(160.0)
    cam.position.setValue(40.0, 20.0, 100.0)


def t_edit():
    s["wide"] = ti.letters_box(s["text"])
    h.double_click(ti.at(s["sketch"], *ti.middle_of_first_letter(s["text"])))


t_edit.done = lambda: ti.dialog() is not None
t_edit.done_what = "the Text dialog opened"


def t_wrong():
    di.type_into(ti.dialog().spacing, "Gab * 2")
    d = ti.dialog()
    h.check("T: a name that is none is refused", "Gab" in d.spacing.refused, d.spacing.refused)
    h.check("T: the box keeps 0", d.spacing.value() == 0.0, d.spacing.value())
    di.type_into(d.spacing, "Gap * 2")


t_wrong.done = lambda: ti.dialog().spacing.value() == 20.0
t_wrong.done_what = "20 % in the box"


def t_listed():
    text = ti.dialog().spacing_formula.text()
    h.check("T: listed", text == "Character Spacing = Gap * 2", text)
    h.shot("T-formula")
    ti.ok()


t_listed.done = lambda: ti.dialog() is None
t_listed.done_what = "the dialog closed"


def width(box):
    return box[2] - box[0]


def t_follows():
    at_20 = ti.letters_box(s["text"])
    h.check("T: 20 % is wider than 0", width(at_20) > width(s["wide"]) + 1, (at_20, s["wide"]))
    put("Gap", "50")
    now = ti.letters_box(s["text"])
    h.check("T: Gap = 50: wider still", width(now) > width(at_20) + 1, (now, at_20))
    h.double_click(ti.at(s["sketch"], *ti.middle_of_first_letter(s["text"])))


t_follows.done = lambda: ti.dialog() is not None
t_follows.done_what = "the Text dialog opened again"


def t_arrows():
    d = ti.dialog()
    h.check("T: listed again", d.spacing.formula == "Gap * 2", d.spacing.formula)
    h.check("T: 100 % in the box", d.spacing.value() == 100.0, d.spacing.value())
    di._step(d.spacing, -1)
    h.check("T: the arrows make it a number", not d.spacing.formula, d.spacing.formula)
    ti.ok()


t_arrows.done = lambda: ti.dialog() is None
t_arrows.done_what = "the dialog closed"


def t_free():
    engine = dict(s["text"].ExpressionEngine)
    h.check("T: a number again", "CharacterSpacing" not in engine, engine)
    h.check("T: 101 %", s["text"].CharacterSpacing == 101.0, s["text"].CharacterSpacing)


h.run(
    "params_share_boxes",
    [
        p_setup, p_half, p_too_far, p_ok, p_follows, p_number, p_number_ok, p_free,
        s_setup, s_type, s_ok, s_follows, s_number, s_number_ok, s_free,
        t_new, t_xy, t_open,
    ]
    + ti.text_steps(s, (5, 5), (65, 25), "Hello", 8)
    + [t_edit, t_wrong, t_listed, t_follows, t_arrows, t_free],
    paced_by="state",
)  # fmt: skip
