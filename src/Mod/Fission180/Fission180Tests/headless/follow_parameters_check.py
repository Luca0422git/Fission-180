# SPDX-License-Identifier: LGPL-2.1-or-later
"""Move/Copy and patterns of components follow a parameter, as in Fusion (known issue: "The
Move dialog and a pattern of components take a parameter's value once and do not follow it
later"). Real FreeCAD, no window; run by
Fission180Tests/unit/test_follow_parameters_freecad.py. Prints "follow params check BAD
<what>" for every failed check and "follow params check done <n>" at the end.

User parameters: Shift = 15 mm, Turn = 30 deg, Count = 3, Gap = 25 mm.

1 Move (Translate) of a 10 mm cube, X Distance "Shift", Y Distance "Shift * 2", Z a plain
  5: the cube at (15, 30, 5). Shift = 20: at (20, 40, 5) (the plain Z stays). The dialog's
  options read back the formulas and the values they give now.
2 Move (Rotate) about Z of a second cube at x 20..30, Angle "Turn": its centre turned 30 deg;
  Turn = 90: 90 deg. A formula left in X Distance (Rotate does not use it) is not kept.
3 Move with Create Copy of a third cube, X Distance "Shift": the copy follows Shift too.
4 Rebuilt with a plain number in X: the expression goes, a later change of Shift moves
  nothing. A Move of faces (the top face of a cube up by "Shift") follows Shift too.
5 Pattern of components (Rectangular), Quantity "Count", Distance "Gap", Spacing: 2 copies
  25 and 50 mm along X; Count = 5: 4 copies; Count = 2: 1 copy; Gap = 40: the copy at 40.
6 A captured Move of a component, X Distance "Shift": the component at Shift; Shift = 33:
  at 33.
7 Undo of a parameter change: the move and the pattern back as they were.
8 Saved and opened again: the formulas are there, and a parameter change still moves them.
"""

import math
import os
import tempfile

import FreeCAD as App

from fission180 import (
    bodies,
    component_move,
    component_pattern,
    components,
    move,
    move_face,
    parameters,
    pattern,
    timeline_ops,
)

_count = [0]
V = App.Vector
TOL = 1e-6


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "follow params check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _cube(doc, name, x=0.0, y=0.0, container=None):
    body = components.new_body_in(doc, container) if container is not None else (
        doc.addObject("PartDesign::Body", name)
    )
    box = body.newObject("PartDesign::AdditiveBox", name + "Box")
    box.Length = box.Width = box.Height = 10.0
    box.Placement = App.Placement(V(x, y, 0), App.Rotation())
    return body


def _corner(body):
    box = body.Shape.BoundBox
    return (round(box.XMin, 6), round(box.YMin, 6), round(box.ZMin, 6))


def _set(doc, name, text):
    """A parameter changed the way Change Parameters does it (one undo step), then the
    design settled as after any recompute (timeline_ops.settle: copies matched)."""
    doc.openTransaction("Change Parameters")
    parameters.set_user(doc, name, text)
    doc.commitTransaction()
    timeline_ops.recompute(doc)


def _close(a, b, tol=TOL):
    return all(abs(x - y) < tol for x, y in zip(a, b))


def _copies_x(doc, step):
    out = []
    for part in component_pattern.copies(step):
        shapes = [bodies.global_shape(b) for b in components.bodies_in(doc, part, True)]
        if shapes:
            out.append(round(shapes[0].BoundBox.XMin, 6))
    return sorted(out)


def main():
    doc = App.newDocument("FollowParams")
    doc.UndoMode = 1
    parameters.add_user(doc, "Shift", "mm", "15")
    parameters.add_user(doc, "Turn", "deg", "30")
    parameters.add_user(doc, "Count", "", "3")
    parameters.add_user(doc, "Gap", "mm", "25")
    a = _cube(doc, "A")
    b = _cube(doc, "B", x=20)
    c = _cube(doc, "C", y=40)
    doc.recompute()

    # 1 Translate with formulas
    options = {
        "bodies": [a],
        "move_type": "translate",
        "dx": 15.0,
        "dy": 30.0,
        "dz": 5.0,
        "expressions": {"dx": "Shift", "dy": "Shift * 2"},
    }
    steps_a = move.build(options)
    timeline_ops.recompute(doc)
    _print(_close(_corner(a), (15, 30, 5)), "Move: the cube at (15, 30, 5)", _corner(a))
    _set(doc, "Shift", "20")
    _print(_close(_corner(a), (20, 40, 5)), "Shift = 20: the cube follows to (20, 40, 5)", _corner(a))
    read, _steps = move.read(steps_a[0])
    _print(
        read["expressions"] == {"dx": "Shift", "dy": "Shift * 2"},
        "the dialog reads the formulas back",
        read["expressions"],
    )
    _print(
        abs(read["dx"] - 20) < TOL and abs(read["dy"] - 40) < TOL and abs(read["dz"] - 5) < TOL,
        "and the values they give now",
        (read["dx"], read["dy"], read["dz"]),
    )

    # 2 Rotate with a formula
    steps_b = move.build(
        {
            "bodies": [b],
            "move_type": "rotate",
            "axis_point": [0, 0, 0],
            "axis_dir": [0, 0, 1],
            "axis_label": "Z Axis",
            "angle": 30.0,
            "expressions": {"angle": "Turn"},
        }
    )
    timeline_ops.recompute(doc)

    def turned():
        centre = b.Shape.BoundBox.Center
        return math.degrees(math.atan2(centre.y, centre.x)) - math.degrees(math.atan2(5, 25))

    _print(abs(turned() - 30) < 1e-6, "Rotate: turned 30 deg", turned())
    _set(doc, "Turn", "90")
    _print(abs(turned() - 90) < 1e-6, "Turn = 90: turned 90 deg", turned())
    options, _steps = move.read(steps_b[0])
    options["expressions"]["dx"] = "Shift"  # left in a field Rotate does not use
    move.build(options, steps_b)
    _print(
        set(move.formula_values(steps_b[0])) == {"angle"},
        "a formula in a field the move type does not use is not kept",
        move.formula_values(steps_b[0]),
    )

    # 3 Create Copy with a formula
    steps_c = move.build(
        {"bodies": [c], "move_type": "translate", "dx": 20.0, "copy": True,
         "expressions": {"dx": "Shift"}}
    )
    timeline_ops.recompute(doc)
    copy = move.copy_body(steps_c[0])
    _print(copy is not None and _close(_corner(copy), (20, 40, 0)), "the copy at Shift", copy and _corner(copy))
    _set(doc, "Shift", "12")
    _print(copy is not None and _close(_corner(copy), (12, 40, 0)), "Shift = 12: the copy follows", copy and _corner(copy))
    _print(_close(_corner(c), (0, 40, 0)), "the original stays", _corner(c))
    _print(_close(_corner(a), (12, 24, 5)), "and the first move follows too", _corner(a))

    # 4 a plain number again: no expression left
    move.build(
        {"bodies": [a], "move_type": "translate", "dx": 7.0, "dy": 0.0, "dz": 0.0},
        steps_a,
    )
    timeline_ops.recompute(doc)
    _print(not move.formula_values(steps_a[0]), "a plain number: the expression is gone")
    _set(doc, "Shift", "14")
    _print(_close(_corner(a), (7, 0, 0)), "Shift changed: the plain move stays", _corner(a))

    # 4b a Move of faces: the top face of a cube up by "Shift"
    d = _cube(doc, "D", x=-40)
    doc.recompute()
    tip = d.Tip
    top = max(
        range(len(tip.Shape.Faces)), key=lambda i: tip.Shape.Faces[i].CenterOfMass.z
    )
    face_step = move_face.build(
        {
            "faces": (tip, ["Face%d" % (top + 1)]),
            "move_type": "translate",
            "dz": 14.0,
            "expressions": {"dz": "Shift"},
        }
    )
    timeline_ops.recompute(doc)
    _print(abs(d.Shape.Volume - 2400.0) < 1e-6, "Move of faces: the top up by Shift (14)", d.Shape.Volume)
    _set(doc, "Shift", "6")
    _print(abs(d.Shape.Volume - 1600.0) < 1e-6, "Shift = 6: the face follows", d.Shape.Volume)
    read_faces = move_face.read(face_step)
    _print(
        read_faces["expressions"] == {"dz": "Shift"} and abs(read_faces["dz"] - 6) < TOL,
        "its dialog reads Z Distance = Shift (6 now)",
        (read_faces["expressions"], read_faces["dz"]),
    )
    _set(doc, "Shift", "14")

    # 5 pattern of components with a quantity and a distance from parameters
    part = components.new_component(doc, "Spoke")
    spoke = _cube(doc, "S", y=-40, container=part)
    doc.recompute()
    x_axis = [f for f in a.Origin.OriginFeatures if f.Role == "X_Axis"][0]
    options = pattern.with_defaults(
        {
            "pattern_type": "components",
            "objects": [(part, "")],
            "direction": (x_axis, ""),
            "quantity": 3,
            "distance": 25.0,
            "distribution": "spacing",
            "expressions": {"quantity": "Count", "distance": "Gap"},
        }
    )
    step = component_pattern.build("rectangular", options)
    timeline_ops.recompute(doc)
    _print(_copies_x(doc, step) == [25, 50], "pattern: copies at 25 and 50", _copies_x(doc, step))
    _set(doc, "Count", "5")
    _print(
        _copies_x(doc, step) == [25, 50, 75, 100],
        "Count = 5: 4 copies follow",
        _copies_x(doc, step),
    )
    _set(doc, "Count", "2")
    _print(_copies_x(doc, step) == [25], "Count = 2: 1 copy", _copies_x(doc, step))
    _set(doc, "Gap", "40")
    _print(_copies_x(doc, step) == [40], "Gap = 40: the copy at 40", _copies_x(doc, step))
    read = component_pattern.read(step)
    _print(
        read["expressions"].get("quantity") == "Count" and read["quantity"] == 2,
        "the dialog reads Quantity = Count (2 now)",
        (read["expressions"], read["quantity"]),
    )

    # 6 a captured move of a component
    hub = components.new_component(doc, "Hub")
    _cube(doc, "H", y=80, container=hub)
    doc.recompute()
    before = {hub.Name: App.Placement(hub.Placement)}
    moved = component_move.record(
        move.with_defaults(
            {"components": [hub], "move_type": "translate", "dx": 14.0,
             "expressions": {"dx": "Shift"}}
        ),
        before,
    )
    component_move.apply_history(doc)
    timeline_ops.recompute(doc)
    _print(abs(hub.Placement.Base.x - 14) < TOL, "captured move: the component at Shift", hub.Placement)
    _set(doc, "Shift", "33")
    _print(abs(hub.Placement.Base.x - 33) < TOL, "Shift = 33: the component follows", hub.Placement)
    options, _found = component_move.read(moved[0])
    _print(options["expressions"] == {"dx": "Shift"}, "its dialog reads X Distance = Shift", options)

    # 7 undo of a parameter change
    _set(doc, "Gap", "30")
    _set(doc, "Count", "3")
    _print(_copies_x(doc, step) == [30, 60], "Gap 30, Count 3: copies at 30, 60", _copies_x(doc, step))
    doc.undo()
    timeline_ops.recompute(doc)
    _print(_copies_x(doc, step) == [30], "undo of Count = 3: one copy again", _copies_x(doc, step))
    doc.undo()
    timeline_ops.recompute(doc)
    _print(_copies_x(doc, step) == [40], "undo of Gap = 30: at 40 again", _copies_x(doc, step))
    doc.undo()  # Shift 33 -> 14
    timeline_ops.recompute(doc)
    _print(abs(hub.Placement.Base.x - 14) < TOL, "undo of Shift = 33: the component back at 14", hub.Placement)
    _print(copy is not None and _close(_corner(copy), (14, 40, 0)), "and the copy at 14", copy and _corner(copy))

    # 8 saved and opened again
    path = os.path.join(tempfile.mkdtemp(), "follow_params.FCStd")
    names = [o.Name if o is not None else "" for o in (copy, hub, step, b, d)]
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    timeline_ops.recompute(doc)
    copy, hub, step, b, d = [doc.getObject(n) if n else None for n in names]
    _print(copy is not None and _close(_corner(copy), (14, 40, 0)), "reopened: the copy where it was", copy and _corner(copy))
    _set(doc, "Shift", "18")
    _print(copy is not None and _close(_corner(copy), (18, 40, 0)), "reopened, Shift = 18: the copy follows", copy and _corner(copy))
    _print(abs(hub.Placement.Base.x - 18) < TOL, "reopened: the component follows", hub.Placement)
    _print(abs(d.Shape.Volume - 2800.0) < 1e-6, "reopened: the moved face follows", d.Shape.Volume)
    _set(doc, "Count", "4")
    _print(_copies_x(doc, step) == [40, 80, 120], "reopened, Count = 4: 3 copies", _copies_x(doc, step))
    _set(doc, "Turn", "45")

    def turned_again():
        centre = b.Shape.BoundBox.Center
        return math.degrees(math.atan2(centre.y, centre.x)) - math.degrees(math.atan2(5, 25))

    _print(abs(turned_again() - 45) < 1e-6, "reopened, Turn = 45: turned 45 deg", turned_again())
    print("follow params check done %d" % _count[0], flush=True)
    App.closeDocument(doc.Name)
