# SPDX-License-Identifier: LGPL-2.1-or-later
"""MODIFY > Fillet and Chamfer by a size FreeCAD's geometry kernel never comes back from, real input.

The end of a turned shaft with two steps, 8 across, rounded by 4.0001 mm (4 mm uses the whole of it up): OpenCASCADE
goes round for ever, and the window stood still with it. The program beside this one tries it: the dialog says so, its
clock goes on, and Cancel closes it at once. Again: held at 4 mm. OK clicked while a size is tried: made once it is
known.

Then Change Parameters, for the fillet's own size and for the rod before it (3.9999 with a fillet of 4 mm): not changed,
with the reason. In a design where it is so already the fillet is in error with that reason, right again after Ctrl+Z."""

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import blend_race_steps as r
from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import params_steps
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import widget_input as w

V = App.Vector
S = {}
RIM = V(4 * math.cos(-0.7), 4 * math.sin(-0.7), 18)
FULL = math.pi * (16 * 8 + 36 * 5 + 64 * 5)
ROUND = math.pi * 4**3 / 3  # (a cylinder 4 high and wide without the half ball in it)


def setup():
    from fission180 import parameters

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("NeverEnds")
    parameters.add_user(doc, "Rod", "mm", "4")
    parameters.add_user(doc, "Round", "mm", "4")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = (next(f for f in body.Origin.OriginFeatures if f.Role == "XZ_Plane"), [""])
    sketch.MapMode = "FlatFace"
    corners = [V(*at) for at in ((0, 0), (0, 18), (4, 18), (4, 10), (6, 10), (6, 5), (8, 5), (8, 0))]
    after = [*range(1, len(corners)), 0]
    for number, there in enumerate(after):
        sketch.addGeometry(Part.LineSegment(corners[number], corners[there]))
    for number, there in enumerate(after):
        upright = corners[number].x == corners[there].x
        sketch.addConstraint(Sketcher.Constraint("Coincident", number, 2, there, 1))
        sketch.addConstraint(Sketcher.Constraint("Vertical" if upright else "Horizontal", number))
    sketch.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, 2, 1, 4.0))
    sketch.renameConstraint(sketch.ConstraintCount - 1, "Rod")
    sketch.setExpression("Constraints.Rod", "Parameters.Rod")
    turned = body.newObject("PartDesign::Revolution", "Shaft")
    turned.Profile, turned.ReferenceAxis, turned.Angle = sketch, (sketch, ["V_Axis"]), 360
    body.Tip = turned
    sketch.Visibility = False
    doc.recompute()
    h.check("the shaft", b.close(h.solid_volume(), FULL), h.solid_volume())
    h.fit()


def fillet():
    Gui.Selection.clearSelection()
    h.ribbon("Fillet")


def pick():
    h.click_edge(RIM)


def tried_beside():
    from fission180 import blend_beside, tries_outside, value_limits

    p = b.blend_panel()
    h.check("one edge picked", p is not None and len(p.refs) == 1, p and p.refs)
    real = tries_outside.ask

    def ask(module, function, shapes, arguments, limit=None):
        """(a try that nothing but Cancel ends, on a quick computer too)"""
        S["asked"] = (module, function, arguments[0])
        return real("Fission180Tests.headless.shell_tries_check", "never_ends", shapes, [], 600.0)

    tries_outside.ask = ask
    try:
        b.type_into(p.radius.widget, "4.0001")
        h.wait_for(lambda: r.note(p) == value_limits.TRYING, "the dialog to say that it tries this size")
    finally:
        tries_outside.ask = real
    h.check("all of the size is asked at once", S["asked"] == (blend_beside.__name__, "checked", "fillet"), S["asked"])
    ticks, clock = [], QtCore.QTimer()
    clock.timeout.connect(lambda: ticks.append(1))
    clock.start(0)
    h.wait_for(lambda: len(ticks) >= 50, "the window to live while the try runs")
    clock.stop()
    h.check("it is still tried", r.note(p) == value_limits.TRYING, r.note(p))
    h.check("no red text meanwhile", "⚠" not in r.red(p), r.red(p))
    h.shot("1-trying")
    S["dropped"] = tries_outside.STATE["dropped"]
    h.task_button("Cancel")


def cancelled():
    from fission180 import tries_outside

    h.check("Cancel closes it at once", b.blend_panel() is None and not Gui.Control.activeDialog())
    h.check("the try ends with it", tries_outside.STATE["dropped"] == S["dropped"] + 1, tries_outside.STATE)
    h.check("no step is left", not b.blends(), b.blends())
    h.check("the shaft as it was", b.close(h.solid_volume(), FULL), h.solid_volume())
    fillet()


def too_far():
    from fission180 import blend_beside

    blend_beside.PATIENCE[0] = 2.0  # (what never ends is given up sooner here)
    p = b.blend_panel()
    b.type_into(p.radius.widget, "4.0001")


def settled():
    p = b.blend_panel()
    h.wait_for(lambda: p._beside is None and not p._limit_searching() and not p._timer.isActive(), "the size to be known")


def held():
    settled()
    p = b.blend_panel()
    h.check("held at the largest that fits", abs(p.radius.value() - 4.0) < 0.011, (p.radius.value(), r.note(p)))
    h.check("in words", "does not fit: limited to" in r.note(p), (r.note(p), r.red(p)))
    h.check("no red text", "⚠" not in r.red(p), r.red(p))
    h.shot("2-held")
    b.type_into(p.radius.widget, "3.9")
    h.task_button("OK")  # (3.9 is tried beside this program too: OK waits for it)


def made():
    h.wait_for(lambda: b.blend_panel() is None, "OK to be done once the size is known")
    steps = b.blends()
    h.check("one fillet", len(steps) == 1, steps)
    h.check("of 3.9 mm", b.close(steps[0].Radius.Value, 3.9), steps[0].Radius)
    S["small"] = h.solid_volume()
    h.check("it is on the part", 0 < FULL - S["small"] < ROUND, FULL - S["small"])


def by_formula():
    step = b.blends()[0]
    S["step"] = (step.Name, step.Label, list(step.Base[1]))
    step.setExpression("Radius", "Parameters.Round")
    App.ActiveDocument.recompute()
    h.check("4 mm by a parameter: made", step.isValid() and b.close(FULL - h.solid_volume(), ROUND, 1e-3), step.State)
    S["whole"] = h.solid_volume()


def _refused(tag, name, value, size):
    """Steps: the parameter `name` typed: the dialog says why not, and OK."""
    steps = params_steps.change(tag, (name, value))[:-1]

    def said():
        text = params_steps.dialog().message.text()
        want = "Not changed: with %s = %s, %s would break" % (name, value, t.titles()[-1])
        h.check("%s: not changed, in words" % value, want in text, text)
        h.check("%s: with the reason" % value, "never finishes this fillet of %s" % size in text, text)
        h.shot("3-%s" % tag)
        w.click(_button("OK"))

    said.done = lambda: params_steps.dialog() is None
    said.done_what = "the Parameters dialog closed"

    def right():
        step = b.blends()[0]
        now = (step.Name, step.Label, list(step.Base[1]))
        h.check("%s: the step keeps its name and its edge" % value, now == S["step"], now)
        h.check("%s: the part as it was" % value, b.close(h.solid_volume(), S["whole"]), h.solid_volume())
        h.check("%s: nothing is in error" % value, "Invalid" not in step.State, step.State)

    for step in (said, right):
        step.__name__ = "%s_%s" % (step.__name__, tag)
    return steps + [said, right]


def _button(text):
    found = params_steps.dialog().findChildren(QtWidgets.QPushButton)
    return next(button for button in found if button.text().replace("&", "") == text)


class _Events:
    """Events between two steps of a recompute, as FreeCAD's progress bar lets them through."""

    def slotRecomputedObject(self, _obj):
        S["between"].append(len(b.blends()[0].Base[1]))
        QtWidgets.QApplication.processEvents()


def round_smaller():
    step = b.blends()[0]
    h.check("Round 3 mm: made", step.isValid() and h.solid_volume() > S["whole"], (step.State, h.solid_volume()))
    # a design in which it is so already (saved by another version, or changed by a program)
    S["smaller"] = h.solid_volume()
    doc = App.ActiveDocument
    doc.openTransaction("Round")
    doc.Parameters.Round = 4.0001
    S["between"], S["timer"], S["clock"], events = [], [], QtCore.QTimer(), _Events()
    S["clock"].setSingleShot(True)
    S["clock"].timeout.connect(lambda: S["timer"].append(len(b.blends()[0].Base[1])))
    S["clock"].start(0)  # (as FreeCAD's recovery copy: a timer)
    App.addDocumentObserver(events)
    try:
        doc.recompute()
    finally:
        App.removeDocumentObserver(events)
    doc.commitTransaction()


def in_error():
    from fission180 import failed_steps

    step = b.blends()[0]
    h.check("a timer waits until the step has its edge again", 0 in S["between"] and S["timer"] == [1], (S["between"], S["timer"]))
    why = failed_steps.why(step)
    h.check("in error, with the reason", "Invalid" in step.State and "never finishes" in why, (step.State, why))
    tip = t.button(t.titles()[-1]).toolTip()
    h.check("the timeline says it", "never finishes" in tip, tip)
    now = (step.Name, step.Label, list(step.Base[1]))
    h.check("the step keeps its name and its edge", now == S["step"], now)
    h.shot("4-in-error")
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def right_again():
    step = b.blends()[0]
    right = step.isValid() and b.close(h.solid_volume(), S["smaller"])
    h.check("one Ctrl+Z: right again", right, (step.State, h.solid_volume()))


h.run(
    "fillet_never_ends",
    [
        setup,
        fillet,
        pick,
        tried_beside,
        cancelled,
        pick,
        too_far,
        held,
        made,
        by_formula,
        *_refused("round", "Round", "4.0001 mm", "4.0001 mm"),
        *_refused("rod", "Rod", "3.9999 mm", "4 mm"),
        *params_steps.change("smaller", ("Round", "3 mm")),
        round_smaller,
        in_error,
        right_again,
    ],
    paced_by="state",
)
