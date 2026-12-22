# SPDX-License-Identifier: LGPL-2.1-or-later
"""An early step edited from the timeline: the later steps keep their faces and edges
(known issue "A design file whose faces were renamed by a big edit", fixed 2026-12-18:
refind.py, picks.py).

A block 40 x 30 x 10 with a hole (Extrude), a fillet on its four upright edges, a fillet on
the hole's top edge, a sketch on the front face projecting the block's right upright edge
with a circle centred on it, a sketch on the top face projecting the hole's edge with a line
ending on its centre.

L1  The Extrude double-clicked in the timeline, its distance made 25, OK: both fillets still
    round their edges (the corners of the taller block, the hole), the projected edge is 25
    long and the circle still on it; no step of the timeline warns. (In this flow the names
    survive without refind.py's help; Fission180Tests/headless/lost_references_check.py
    covers the edits that lose them.)
L2  Undo: 10 high, everything as it was; Redo: 25 again.
L3  The first sketch double-clicked in the timeline, its width dimension made 60, Finish
    Sketch: the later steps follow the block's right side to 60 (the fillet's corners, the
    projected edge and the circle on it); no step warns.
L4  The hole replaced by two holes either side of where it was (one undo step): there is no
    telling which one was the hole, so nothing is guessed: the hole's fillet is red and says
    to pick its edges again (before, it moved onto one of the new holes without a word), the
    top sketch warns that its projected curve lost its edge (it stays where it was); the
    block's fillet and the front sketch are untouched.
"""

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher

from PySide import QtWidgets

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h

V = App.Vector
TOL = 1e-6
s = {}


def panel():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed else None


def closed():
    return panel() is None


def button(obj):
    """The timeline icon of `obj`."""
    return Gui.getMainWindow().findChild(QtWidgets.QToolButton, "Fission180Step_" + obj.Name)


def status(obj):
    """("ok" | "warning" | "error", tooltip) of `obj`'s timeline icon."""
    b = button(obj)
    return (b.property("status") or "", b.toolTip()) if b is not None else ("gone", "")


def _edges(shape, pred):
    return ["Edge%d" % i for i, e in enumerate(shape.Edges, 1) if pred(e)]


def _upright(e):
    b = e.BoundBox
    return (
        e.Curve.__class__.__name__ == "Line"
        and b.ZLength > 1
        and b.XLength < TOL
        and b.YLength < TOL
    )


def _hole_top(e, z):
    """The hole's edge at height z (not the rounded corners' arcs)."""
    if e.Curve.__class__.__name__ != "Circle":
        return False
    c = e.Curve.Center
    return (
        abs(e.Curve.Radius - 3) < TOL
        and abs(c.x - 20) < TOL
        and abs(c.y - 15) < TOL
        and abs(c.z - z) < TOL
    )


def _last_external(sketch):
    """The geometry number of the sketch's last projected curve (-1, -2: its axes)."""
    return -len(list(sketch.ExternalGeo))


def _face(shape, pred):
    return ["Face%d" % i for i, f in enumerate(shape.Faces, 1) if pred(f)][0]


def _externals(sketch):
    """What a sketch projects, for a failure's detail: its links, and each projected curve's
    reference and whether FreeCAD keeps it frozen (Missing)."""
    out = [str(sketch.ExternalGeometry), getattr(sketch, "Fission180PickedCurves", "")]
    for geo in list(sketch.ExternalGeo)[2:]:
        facade = Sketcher.ExternalGeometryFacade(geo)
        out.append((facade.Ref, facade.testFlag("Missing"), type(geo).__name__))
    return out


def _good(obj):
    return "Invalid" not in obj.State and "Error" not in obj.State


# -- the part --------------------------------------------------------------------------------
def setup():
    from fission180 import blend, commands, extrude, picks, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("LostRefsEdit")
    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(sk, 0, 0, 40, 30)
    width = sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0))
    sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 30.0))
    sk.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
    hole = sk.addGeometry(Part.Circle(V(20, 15, 0), V(0, 0, 1), 3))
    doc.recompute()
    ext = extrude.build([(sk, "")], {"distance": 10.0, "operation": "new_body"})
    doc.recompute()
    fillet = blend.make(body, ext, _edges(ext.Shape, _upright), "fillet", {"radius": 2.0})
    doc.recompute()
    fillet2 = blend.make(
        body, fillet, _edges(fillet.Shape, lambda e: _hole_top(e, 10)), "fillet", {"radius": 1.0}
    )
    doc.recompute()
    front = sketch_ui.create_sketch(
        body, (ext, _face(ext.Shape, lambda f: abs(f.CenterOfMass.y) < TOL))
    )
    right = _edges(
        ext.Shape,
        lambda e: _upright(e) and abs(e.BoundBox.XMax - 40) < TOL and abs(e.BoundBox.YMax) < TOL,
    )[0]
    # (the sketch projected the face's edges itself: Fusion's auto project)
    front.addExternal(ext.Name, right)
    circle = front.addGeometry(Part.Circle(V(35, 5, 0), V(0, 0, 1), 2))
    front.addConstraint(Sketcher.Constraint("PointOnObject", circle, 3, _last_external(front)))
    top = sketch_ui.create_sketch(
        body,
        (
            ext,
            _face(
                ext.Shape,
                lambda f: f.Surface.__class__.__name__ == "Plane"
                and abs(f.BoundBox.ZMin - 10) < TOL,
            ),
        ),
    )
    top.addExternal(ext.Name, _edges(ext.Shape, lambda e: _hole_top(e, 10))[0])
    line = top.addGeometry(Part.LineSegment(V(0, 0, 0), V(5, 5, 0)))
    top.addConstraint(Sketcher.Constraint("Coincident", line, 2, _last_external(top), 3))
    doc.recompute()
    doc.recompute()  # (what each step picked is remembered after a good compute)
    s.update(
        doc=doc,
        body=body,
        sk=sk,
        width=width,
        hole=hole,
        ext=ext,
        fillet=fillet,
        fillet2=fillet2,
        front=front,
        circle=circle,
        top=top,
        line=line,
        errors=[],
    )
    h.check("the keeper of picked elements is on", picks._keeper["observer"] is not None)
    bad = [o.Label for o in doc.Objects if not _good(o)]
    h.check("the part is built", not bad and fillet2.Shape.isValid(), bad)
    Gui.Selection.clearSelection()
    h.fit()


setup.done = lambda: button(s["top"]) is not None
setup.done_what = "the timeline shows the last sketch"


def look(height, tag, width=40.0):
    """Every later step on its element of the block `width` wide and `height` high."""
    ext, fillet, fillet2, front, top = (s[k] for k in ("ext", "fillet", "fillet2", "front", "top"))
    corners = set()
    for sub in fillet.Base[1]:
        if not sub.startswith("?"):
            e = ext.Shape.getElement(sub)
            if _upright(e):
                corners.add((round(e.BoundBox.XMin, 6), round(e.BoundBox.YMin, 6)))
    h.check(
        "%s the block's fillet rounds its four upright edges" % tag,
        _good(fillet)
        and corners == {(0, 0), (width, 0), (width, 30), (0, 30)}
        and len(fillet.Base[1]) == 4
        and abs(fillet.Shape.BoundBox.ZMax - height) < TOL,
        (fillet.Base, sorted(corners), fillet.State),
    )
    subs = list(fillet2.Base[1])
    on_hole = [
        s_
        for s_ in subs
        if not s_.startswith("?") and _hole_top(fillet.Shape.getElement(s_), height)
    ]
    h.check(
        "%s the hole's fillet rounds the hole's top edge" % tag,
        _good(fillet2) and len(subs) == 1 and len(on_hole) == 1,
        (subs, fillet2.State),
    )
    # (the face's own projected edges follow the design too, sketch_external: the fillet's
    # face, 2 in from the sides)
    lines = [
        g
        for g in list(front.ExternalGeo)[2:]
        if isinstance(g, Part.LineSegment)
        and abs(g.StartPoint.x - width) < TOL
        and abs(g.EndPoint.x - width) < TOL
        and abs(abs(g.EndPoint.y - g.StartPoint.y) - height) < TOL
    ]
    centre = front.Geometry[s["circle"]].Center
    h.check(
        "%s the projected edge is the block's right edge, %g long, the circle on it"
        % (tag, height),
        lines and abs(centre.x - width) < TOL and _good(front),
        (front.ExternalGeometry, len(lines), centre, front.State),
    )
    end = top.Geometry[s["line"]].EndPoint
    h.check(
        "%s the top sketch's line still ends on the hole's centre" % tag,
        abs(end.x - 20) < TOL and abs(end.y - 15) < TOL and _good(top),
        (end, top.ExternalGeometry, top.State),
    )
    said = {o.Label: status(o) for o in (ext, fillet, fillet2, front, top)}
    h.check(
        "%s no step of the timeline warns" % tag,
        all(st == "ok" for st, _tip in said.values()),
        (said, _externals(front), _externals(top)),
    )


# -- L1 ----------------------------------------------------------------------------------------
def l1_before():
    look(10.0, "L1 before:")
    ui.double_click_timeline(button(s["ext"]).accessibleName())


l1_before.done = lambda: panel() is not None and panel().editing
l1_before.done_what = "the Extrude is open for editing"


def l1_taller():
    p = panel()
    ui.type_into(p.distance.widget, "25")
    h.caught_up(p)


def l1_ok():
    p = panel()
    h.caught_up(p)
    h.task_button("OK")


l1_ok.done = closed
l1_ok.done_what = "OK finished the edit"


def l1_after():
    look(25.0, "L1 25 high:")


l1_after.done = lambda: abs(s["ext"].Shape.BoundBox.ZMax - 25) < TOL
l1_after.done_what = "the block is 25 high"


# -- L2 ----------------------------------------------------------------------------------------
def l2_undo():
    Gui.runCommand("Std_Undo")


l2_undo.done = lambda: abs(s["ext"].Shape.BoundBox.ZMax - 10) < TOL
l2_undo.done_what = "Undo made the block 10 high again"


def l2_redo():
    look(10.0, "L2 Undo:")
    Gui.runCommand("Std_Redo")


l2_redo.done = lambda: abs(s["ext"].Shape.BoundBox.ZMax - 25) < TOL
l2_redo.done_what = "Redo made the block 25 high again"


def l2_after():
    look(25.0, "L2 Redo:")


# -- L3 ----------------------------------------------------------------------------------------
def l3_edit_sketch():
    ui.double_click_timeline(button(s["sk"]).accessibleName())


l3_edit_sketch.done = lambda: getattr(h.in_sketch(), "Name", None) == s["sk"].Name
l3_edit_sketch.done_what = "the first sketch is open for editing"


def l3_wider():
    """Its width dimension made 60 (what typing 60 into it does)."""
    s["sk"].setDatum(s["width"], App.Units.Quantity("60 mm"))
    s["doc"].recompute()


def l3_finish():
    h.ribbon("Finish Sketch")


l3_finish.done = lambda: h.in_sketch() is None and abs(s["ext"].Shape.BoundBox.XMax - 60) < TOL
l3_finish.done_what = "the sketch is closed, the block 60 wide"


def l3_after():
    look(25.0, "L3 60 wide:", width=60.0)


# -- L4 ----------------------------------------------------------------------------------------
def l4_two_holes():
    doc, sk = s["doc"], s["sk"]
    doc.openTransaction("Two holes")
    sk.delGeometry(s["hole"])
    sk.addGeometry(Part.Circle(V(12, 15, 0), V(0, 0, 1), 3))
    sk.addGeometry(Part.Circle(V(28, 15, 0), V(0, 0, 1), 3))
    doc.recompute()
    doc.commitTransaction()


def _expected(line):
    """FreeCAD's own Report view lines for what L4 breaks: the hole's fillet's lost edge,
    the top sketch's lost projection."""
    return (
        "Invalid edge link" in line
        or ("Failed to project external geometry" in line and "#%s:" % s["top"].Name in line)
        or "Invalid shape name ?Edge" in line
    )


def _marked():
    """The hole's fillet marked red in the timeline, and FreeCAD's own lines about it in the
    Report view read (expected; l4_asks checks there are no others). Its line of the
    recompute's end ("Fillet001: Invalid edge link") comes last."""
    if status(s["fillet2"])[0] != "error":
        return False
    s["errors"] += h.new_errors()
    return any(line.find("%s: Invalid edge link" % s["fillet2"].Name) >= 0 for line in s["errors"])


l4_two_holes.done = _marked
l4_two_holes.done_what = "the timeline marks the hole's fillet red, FreeCAD says why"


def l4_asks():
    fillet, fillet2, front, top = (s[k] for k in ("fillet", "fillet2", "front", "top"))
    errors = s["errors"]
    h.check(
        "L4 FreeCAD's lines are about the hole's fillet and the top sketch's projection alone",
        errors and all(_expected(line) for line in errors),
        errors,
    )
    kind, tip = status(fillet2)
    h.check(
        "L4 the hole's fillet is red: pick its edges again",
        kind == "error"
        and "Its edge is gone, last at (17, 15, 25)" in tip
        and "pick it again" in tip
        and fillet2.Base[1][0].startswith("?"),
        (kind, tip, fillet2.Base),
    )
    kind, tip = status(top)
    end = top.Geometry[s["line"]].EndPoint
    h.check(
        "L4 the top sketch warns: its projected curve lost its edge, stays where it was",
        kind == "warning"
        and "project the edge again" in tip
        and abs(end.x - 20) < TOL
        and abs(end.y - 15) < TOL,
        (kind, tip, end),
    )
    h.check(
        "L4 the block's fillet and the front sketch are untouched",
        _good(fillet) and status(fillet)[0] == "ok" and status(front)[0] == "ok",
        (status(fillet), status(front)),
    )


steps = [
    setup,
    l1_before,
    l1_taller,
    l1_ok,
    l1_after,
    l2_undo,
    l2_redo,
    l2_after,
    l3_edit_sketch,
    l3_wider,
    l3_finish,
    l3_after,
    l4_two_holes,
    l4_asks,
]

h.run("lost_references_edit", steps, paced_by="state")
