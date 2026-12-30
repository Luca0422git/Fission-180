# SPDX-License-Identifier: LGPL-2.1-or-later
"""A size that does not fit, typed before the one that does, leaves nothing behind in the design (2026-12-29). Only real
input in the Fillet dialog; the part, and the cut at the end, are set up by code.

An oval disc 30 x 20, 10 high, both rims beveled 2 mm, a step cut into it (5 deep, from x = -7.5 on). Its beveled rim
ends at the step's wall in a short slanting edge. A round of 0.5 fits there, one of 2 does not: OpenCASCADE makes a solid
that is not valid, and FreeCAD's own step then forces the tolerances of the step before it down too, so that one was not
valid any more either, also after Cancel (kernel_blend).

1. F, that edge, "0.5", OK. The design is cut in half: the volume of what is left.
2. The same design anew: F, the same edge, "0.5", "2", then "0.5" again, OK, the same cut: the same volume.
3. Anew: "0.5", "2", Cancel: the step before is valid, each corner as loose as it was.
4. The same with "2" as the first thing typed.
5. Press Pull on that round, "2": the box says what fits, OK leaves a valid part (it took the part that was not valid).
"""

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h

V = App.Vector
s = {}
FITS, TOO_BIG = "0.5", "2"


def _blend(body, base, kind, names, name, size):
    from fission180 import fillet_core, fillet_sets

    spec, row = fillet_core.default_spec(kind), fillet_core.new_set(kind)
    row["count"] = len(names)
    row["radius" if kind == "fillet" else "distance"] = size
    spec["sets"] = [row]
    return fillet_sets.make(body, base, spec, names, name=name)


def disc(name):
    def make():
        from fission180 import extrude

        doc = App.newDocument(name)
        body = doc.addObject("PartDesign::Body", "Body")
        sketch = body.newObject("Sketcher::SketchObject", "Outline")
        sketch.addGeometry(Part.Ellipse(V(), 15, 10), False)
        doc.recompute()
        pad = extrude.make(body, sketch, {"operation": "new_body", "distance": 10.0})
        doc.recompute()
        rims = ["Edge%d" % i for i, e in enumerate(pad.Shape.Edges, 1) if len(e.Vertexes) == 1]
        _blend(body, pad, "chamfer", rims, "Bevel", 2.0)
        doc.recompute()
        sketch = body.newObject("Sketcher::SketchObject", "Step")
        sketch.Placement = App.Placement(V(0, 0, 5), App.Rotation())
        ring = [V(-7.5, -11, 0), V(22.5, -11, 0), V(22.5, 11, 0), V(-7.5, 11, 0)]
        for start, end in zip(ring, ring[1:] + ring[:1]):
            sketch.addGeometry(Part.LineSegment(start, end), False)
        doc.recompute()
        cut = extrude.make(body, sketch, {"operation": "cut", "distance": 10.0})
        doc.recompute()
        s["cut"] = cut
        s["loose"] = [part.Tolerance for part in cut.Shape.Vertexes + cut.Shape.Edges]
        s["volume"] = cut.Shape.Volume
        h.check("the disc", cut.Shape.isValid() and 2600 < s["volume"] < 2640, s["volume"])
        Gui.activateWorkbench("Fission180Workbench")
        h.fit()

    return make


def fillet_key():
    Gui.Selection.clearSelection()
    h.press("f")


def pick():
    short = [e for e in s["cut"].Shape.Edges if 2.9 < e.Length < 3.0 and e.CenterOfMass.y < 0]
    h.click_edge(max(short, key=lambda e: e.CenterOfMass.z).CenterOfMass)


def picked():
    panel = b.blend_panel()
    h.check(
        "Fillet with one pick", panel is not None and len(panel.refs) == 1, panel and panel.refs
    )


def typed(text):
    def type_it():
        panel = b.blend_panel()
        if h.check("the dialog to type %s in" % text, panel is not None):
            b.type_into(panel.radius.widget, text)

    type_it.__name__ = "type_" + text.replace(".", "_")
    return type_it


def ok():
    h.task_button("OK")


def cancel():
    h.task_button("Cancel")


def step_before(what):
    """The step the round stands on is what it was."""
    shape = s["cut"].Shape
    h.check("%s: the step before is valid" % what, shape.isValid())
    volume = shape.copy(True, False).Volume
    h.check("%s: its volume" % what, abs(volume - s["volume"]) < 1e-6, (volume, s["volume"]))


def rounds():
    from fission180 import fillet_sets

    return [
        o
        for o in h.body().Group
        if o.TypeId == "PartDesign::Fillet" or (fillet_sets.is_sets(o) and o.Label != "Bevel")
    ]


def halved(what):
    def check():
        from fission180 import extrude

        step_before(what)
        h.check("%s: made" % what, len(rounds()) == 1 and b.blend_panel() is None, rounds())
        body = h.body()
        h.check(
            "%s: a valid round" % what,
            body.Shape.isValid() and body.Shape.Volume < s["volume"],
            body.Shape.Volume,
        )
        doc = App.ActiveDocument
        sketch = body.newObject("Sketcher::SketchObject", "Half")
        sketch.Placement = App.Placement(V(0, 0, -1), App.Rotation())
        ring = [V(-20, -20, 0), V(20, -20, 0), V(20, -7, 0), V(-20, -7, 0)]
        for start, end in zip(ring, ring[1:] + ring[:1]):
            sketch.addGeometry(Part.LineSegment(start, end), False)
        doc.recompute()
        extrude.make(body, sketch, {"operation": "cut", "distance": 20.0})
        doc.recompute()
        shape = h.body().Shape
        h.check("%s: a valid part after the cut" % what, shape.isValid() and len(shape.Solids) == 1)
        s.setdefault("halved", []).append(shape.Volume)
        first = s["halved"][0]
        h.check(
            "%s: the volume after the cut" % what,
            1000 < first and abs(shape.Volume - first) < 1e-6,
            s["halved"],
        )

    return check


def cancelled(what):
    def check():
        h.check("%s: nothing made" % what, not rounds() and b.blend_panel() is None, rounds())
        step_before(what)
        parts = s["cut"].Shape.Vertexes + s["cut"].Shape.Edges
        tight = [
            i
            for i, (part, was) in enumerate(zip(parts, s["loose"]))
            if part.Tolerance < was * 0.999
        ]
        h.check("%s: no corner or edge tighter than it was" % what, not tight, tight)

    return check


def round_made():
    made = rounds()
    if h.check("a round to press or pull", len(made) == 1, made):
        # (the smallest face with a curved surface: the short round itself)
        curved = [f for f in made[0].Shape.Faces if type(f.Surface).__name__ != "Plane"]
        s["round"] = min(curved, key=lambda f: f.Area)
        s["small"] = made[0].Shape.Volume
    Gui.Selection.clearSelection()
    h.click_empty()
    h.press("q")


def click_round():
    face = s["round"]
    first, last, low, high = face.ParameterRange
    h.click(face.valueAt((first + last) / 2, (low + high) / 2))


def press_pull():
    from fission180 import presspull_ui

    panel = presspull_ui.PressPullPanel.last
    return panel if panel is not None and not panel._closed else None


def pulled_too_far():
    panel = press_pull()
    if h.check("Press Pull changes the round", panel is not None and panel.mode == "edit_blend"):
        b.type_into(panel.field.widget, TOO_BIG)


def pulled():
    step_before("pulled too far")
    panel = press_pull()
    # (the step's: the box keeps what was typed while the keyboard is in it)
    size = panel.target.Radius.Value if panel is not None else 0.0
    h.check("held at a size that fits", 0.5 < size < 2.0, size)
    h.check(
        "and it says so",
        panel is not None and "does not fit" in panel.limits.note,
        panel and panel.limits.note,
    )
    h.task_button("OK")


def pulled_made():
    step_before("pulled, OK")
    shape = h.body().Shape
    h.check("pulled: a valid part", press_pull() is None and shape.isValid(), shape.isValid())
    h.check("pulled: a bigger round", 2000 < shape.Volume < s["small"], (shape.Volume, s["small"]))


START = [fillet_key, pick, picked]
h.run(
    "fillet_wrong_size_first",
    [disc("OnlyRight")]
    + START
    + [typed(FITS), ok, halved("only the right size")]
    + [disc("WrongFirst")]
    + START
    + [typed(FITS), typed(TOO_BIG), typed(FITS), ok, halved("a wrong one before it")]
    + [disc("Cancelled")]
    + START
    + [typed(FITS), typed(TOO_BIG), cancel, cancelled("cancelled")]
    + [disc("WrongAtOnce")]
    + START
    + [typed(TOO_BIG), cancel, cancelled("wrong at once, cancelled")]
    + [disc("WrongAtOnceRight")]
    + START
    + [typed(TOO_BIG), typed(FITS), ok, halved("wrong at once, then right")]
    + [disc("Pulled")]
    + START
    + [typed(FITS), ok, round_made, click_round, pulled_too_far, pulled, pulled_made],
    paced_by="state",
)
