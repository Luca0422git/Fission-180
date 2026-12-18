# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rest: a thickness past what the profile takes stops at the largest that fits (bug hunt,
2026-12-18; Luca's rule for values past what fits, value_limits), real input only.

The cover of plastic_rest (a half cylinder R 20 x 60 shelled 2 mm, open at the bottom) and its
20 x 12 rectangle 2 mm above the crown. PLASTIC > Rest, Draft 0, click inside the rectangle.
Thickness 8 typed: the rest's walls would leave no room inside the 12 mm wide profile (it
was refused, "The profile is too small for this thickness"): held at 5.99 mm, the note says
"8 mm does not fit: limited to 5.99 mm", the rest is built. Thickness 3: the note goes. The
thickness arrow dragged far out: it stops at 5.99 ("Largest that fits here: 5.99 mm"). OK:
the rest is 5.99 thick. Ctrl+Z.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plastic2_steps as p2
from Fission180Tests.gui import plastic_steps as ps

V = App.Vector
s = {}


def setup():
    from fission180 import bodies, extrude, shelling

    ps.clear_library_prefs()
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("PlasticRestLimit")
    body = bodies.new_body(doc, "Cover")
    sk = body.newObject("Sketcher::SketchObject", "Arch")
    sk.MapMode = "Deactivated"
    sk.Placement = App.Placement(V(0, 0, 0), App.Rotation(0.5, 0.5, 0.5, 0.5))  # YZ
    sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 20), 0.0, math.pi))
    sk.addGeometry(Part.LineSegment(V(-20, 0, 0), V(20, 0, 0)))
    doc.recompute()
    ext = extrude.make(body, sk, {"distance": 60})
    doc.recompute()
    bottom = ps.face_named(ext, V(0, 0, -1), 0)
    shelling.make(body, ext, [bottom], {"inside": 2.0, "shell_type": "rounded"})
    doc.recompute()
    landing = ps.rect_sketch(body, 22, 20, -6, 40, 6, "Landing")
    landing.Label = "Landing"
    doc.recompute()
    s["body"] = body.Name
    s["v0"] = ps.volume(body)
    bodies.set_active_body(body)
    h.fit()
    ps.plastic_tab()


def body():
    return App.ActiveDocument.getObject(s["body"])


def start():
    Gui.Selection.clearSelection()
    h.ribbon("Rest")


def zero_draft():
    p = ps.rest_panel()
    if h.check("Rest open", p is not None):
        ps.type_into(p.draft.widget, "0")


def click_profile():
    h.fit()
    h.click(V(30, 0, 22))


def previewed():
    p = ps.rest_panel()
    ps.settle(p)
    h.check("the profile picked", p is not None and len(p.refs) == 1, p and p.refs)
    h.check("built: no error", p is not None and p.message.text() == "", p and p.message.text())
    s["v1"] = ps.volume(body())


def too_thick():
    ps.type_into(ps.rest_panel().thickness.widget, "8")


def held():
    p = ps.rest_panel()
    ps.settle(p)
    h.check("8 mm: no refusal", p is not None and "⚠" not in p.message.text(), p and p.message.text())
    h.check(
        "held at the largest that fits: 5.99",
        p is not None and abs(p.options["thickness"] - 5.99) < 1e-9,
        p and p.options["thickness"],
    )
    note = p.limit_note.text() if p else ""
    h.check("the note says so", "8 mm does not fit: limited to 5.99 mm" in note and p.limit_note.isVisible(), note)
    h.check("the rest built thicker", ps.volume(body()) > s["v1"] + 10, (ps.volume(body()), s["v1"]))
    h.check("one valid solid", body().Shape.isValid() and len(body().Shape.Solids) == 1)


def three():
    ps.type_into(ps.rest_panel().thickness.widget, "3")


def three_done():
    p = ps.rest_panel()
    ps.settle(p)
    h.check("3 mm: the note goes", p is not None and not p.limit_note.isVisible(), p and p.limit_note.text())
    h.check("3 mm used", p is not None and abs(p.options["thickness"] - 3.0) < 1e-9)


def drag_far():
    p = ps.rest_panel()
    arrow = p.arrow if p is not None else None
    if not h.check("the thickness arrow shown", arrow is not None):
        return
    holder = type("Holder", (), {"arrows": {"thickness": arrow}})()
    p2.drag_arrow(holder, "thickness", 15.0)


def dragged():
    p = ps.rest_panel()
    ps.settle(p)
    h.check(
        "the arrow stops at 5.99",
        p is not None and abs(p.options["thickness"] - 5.99) < 1e-9,
        p and p.options["thickness"],
    )
    h.check("no refusal", p is not None and "⚠" not in p.message.text(), p and p.message.text())
    note = p.limit_note.text() if p else ""
    h.check("Largest that fits here", "Largest that fits here: 5.99 mm" in note, note)


def ok():
    ps.ok()


def done():
    from fission180 import plastic_rest

    h.check("dialog closed", ps.rest_panel() is None)
    rests = [o for o in App.ActiveDocument.Objects if plastic_rest.is_rest(o)]
    h.check(
        "a Rest 5.99 thick",
        len(rests) == 1 and abs(plastic_rest.options_of(rests[0])["thickness"] - 5.99) < 1e-9,
        [plastic_rest.options_of(r)["thickness"] for r in rests],
    )


def undo():
    ps.undo()


def undone():
    h.check("Ctrl+Z: the cover as it was", ps.near(ps.volume(body()), s["v0"], 1e-6), ps.volume(body()))


h.run(
    "plastic_hunt_rest",
    [
        setup,
        start,
        zero_draft,
        click_profile,
        previewed,
        too_thick,
        held,
        three,
        three_done,
        drag_far,
        dragged,
        ok,
        done,
        undo,
        undone,
    ],
    paced_by="state",
)
