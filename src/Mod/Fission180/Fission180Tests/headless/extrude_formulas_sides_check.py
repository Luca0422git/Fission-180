# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extrude and Revolve edited again and again keep their formula and their shape, and Two Sides
follows both arrows (the bug hunt of 2026-12-21, features-create). Real FreeCAD, no window; run
by Fission180Tests/unit/test_extrude_formulas_sides_freecad.py. Prints "formulas check BAD
<what>" for every failed check and "formulas check done <n>" at the end.

An extrude by "-w" went to the other side of its sketch each time it was edited, one by
"2 * (w + 2)" halved, a symmetric one by "w" doubled: the sign and the 2 that FreeCAD's Length
needs were not taken off the formula again (FreeCAD drops the brackets they were written with).
Two Sides, 10 and -5: the arrows showed 5 to 10, the part went from -5 to 10."""

import math

import FreeCAD as App
import Part

from fission180 import extrude, parameters, revolve

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("formulas check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _design(name, x0=0.0):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    pts = [App.Vector(x, y, 0) for x, y in ((x0, 0), (x0 + 40, 0), (x0 + 40, 30), (x0, 30))]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)
    parameters.add_user(doc, "w", "mm", "8")
    parameters.add_user(doc, "a", "deg", "40")
    doc.recompute()
    return doc, body, sk


def _ends(body, axis="Z"):
    box = body.Shape.BoundBox
    return round(getattr(box, axis + "Min"), 4), round(getattr(box, axis + "Max"), 4)


def _options(**more):
    # what the dialog gives (extrude_ui.ExtrudePanel)
    return dict({"measurement": "half", "signed_sides": True, "operation": "new_body"}, **more)


def formulas():
    for text, value, direction, want in (
        ("-w", -8, "one_side", (-8, 0)),
        ("-(w + 2)", -10, "one_side", (-10, 0)),
        ("w - 10", -2, "one_side", (-2, 0)),
        ("-(w - 10)", 2, "one_side", (0, 2)),
        ("2 * (w + 2)", 20, "one_side", (0, 20)),
        ("w", 8, "symmetric", (-8, 8)),
        ("2 * w", 16, "symmetric", (-16, 16)),
        ("w + 1", 9, "symmetric", (-9, 9)),
        ("-w", -8, "symmetric", (-8, 8)),
    ):
        doc, body, sk = _design("formulas")
        options = _options(
            distance=float(value), direction=direction, expressions={"distance": text}
        )
        step = extrude.build([(sk, "")], options)
        doc.recompute()
        ends, shown = [_ends(body)], []
        for _edit in range(3):  # opened in its dialog and OK
            profiles, options = extrude.read(step)
            shown.append(options["expressions"].get("distance"))
            step = extrude.build(profiles, options, feature=step)
            doc.recompute()
            ends.append(_ends(body))
        _print(ends == [want] * 4, "%s by '%s', edited 3 times: %s" % (direction, text, ends))
        _print(len(set(shown)) == 1, "...the formula stays: %s" % shown)
        App.closeDocument(doc.Name)


def revolved():
    for direction, angle in (("one_side", -40), ("symmetric", 40), ("symmetric", -40)):
        doc, body, sk = _design("revolved", x0=5.0)
        axis = body.newObject("PartDesign::Line", "Axis")
        axis.Placement = App.Placement(App.Vector(), App.Rotation(App.Vector(1, 0, 0), -90))
        doc.recompute()
        text = "-a" if angle < 0 else "a"
        options = {
            "type": "angle",
            "direction": direction,
            "angle": float(angle),
            "expressions": {"angle": text},
        }
        step = revolve.build([(sk, "")], (axis, ""), options)
        doc.recompute()
        first = _ends(body)
        for _edit in range(3):
            profiles, axis_ref, options = revolve.read(step)
            step = revolve.build(profiles, axis_ref, options, feature=step)
            doc.recompute()
        _print(_ends(body) == first, "revolve %s by '%s', edited 3 times" % (direction, text))
        _print(
            revolve.read(step)[2]["expressions"].get("angle") == text,
            "...the formula stays: %s" % revolve.read(step)[2]["expressions"],
        )
        App.closeDocument(doc.Name)


def start_offset():
    """Start: Offset by a parameter follows it, and a plain number again does not."""
    doc, body, sk = _design("offset")
    options = _options(distance=5.0, start="offset", start_offset=8.0)
    options["expressions"] = {"start_offset": "w"}
    step = extrude.build([(sk, "")], options)
    doc.recompute()
    _print(_ends(body) == (8, 13), "start offset by 'w': %s" % (_ends(body),))
    parameters.set_user(doc, "w", "3")
    doc.recompute()
    _print(_ends(body) == (3, 8), "...w = 3: %s" % (_ends(body),))
    profiles, options = extrude.read(step)
    _print(
        (options["start_offset"], options["expressions"].get("start_offset")) == (3.0, "w"),
        "...read back: %s, %s" % (options["start_offset"], options["expressions"]),
    )
    options["expressions"], options["start_offset"] = {}, 4.0
    step = extrude.build(profiles, options, feature=step)
    parameters.set_user(doc, "w", "6")
    doc.recompute()
    _print(_ends(body) == (4, 9), "...4 typed instead: %s" % (_ends(body),))
    App.closeDocument(doc.Name)


def sides():
    for one, two, want in (
        (10, 5, (-5, 10)),
        (10, -5, (5, 10)),
        (10, -15, (10, 15)),
        (-10, 5, (-10, -5)),
        (-10, -5, (-10, 5)),
    ):
        doc, body, sk = _design("sides")
        options = _options(direction="two_sides", distance=float(one), distance2=float(two))
        step = extrude.build([(sk, "")], options)
        doc.recompute()
        volume = 1200.0 * (want[1] - want[0])
        _print(
            _ends(body) == want and abs(body.Shape.Volume - volume) < 1e-6,
            "two sides %s and %s: %s" % (one, two, _ends(body)),
        )
        profiles, read = extrude.read(step)
        _print(
            (read["distance"], read["distance2"]) == (one, two),
            "...read back: %s and %s" % (read["distance"], read["distance2"]),
        )
        App.closeDocument(doc.Name)
    doc, body, sk = _design("same")
    try:
        extrude.build([(sk, "")], _options(direction="two_sides", distance=10.0, distance2=-10.0))
        _print(False, "both sides ending in one place are refused")
    except extrude.ExtrudeError as exc:
        _print("same place" in str(exc), "both sides ending in one place: %s" % exc)
    # the longer side's taper: the frustum from 0 to 10 without its part from 0 to 5
    options = _options(direction="two_sides", distance=10.0, distance2=-5.0, taper=-10.0)
    extrude.build([(sk, "")], options)
    doc.recompute()
    import math

    t = 2.0 * math.tan(math.radians(10.0))

    def frustum(z):  # the integral of (40 - t z)(30 - t z)
        return 1200.0 * z - 35.0 * t * z * z + t * t * z**3 / 3.0

    want = frustum(10.0) - frustum(5.0)
    _print(abs(body.Shape.Volume - want) < 1e-4, "10 and -5 tapered: %.4f, %.4f" % (body.Shape.Volume, want))
    App.closeDocument(doc.Name)


def crossing_loops():
    """A whole sketch whose loops cross or lie side by side: two overlapping squares were taken
    as one with the other for a hole (an empty solid from a script), and the dialog took one
    square of two."""

    def rect(sk, x, y, w, h):
        pts = [App.Vector(x + a, y + b, 0) for a, b in ((0, 0), (w, 0), (w, h), (0, h))]
        for i in range(4):
            sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)

    for name, rects, area, areas in (
        ("two overlapping squares", [(0, 0, 20, 20), (10, 10, 20, 20)], 700, 3),
        ("a small one over the corner", [(0, 0, 30, 30), (25, 25, 10, 10)], 975, 3),
        ("side by side", [(0, 0, 20, 20), (20, 0, 20, 20)], 800, 2),
        ("a hole", [(0, 0, 30, 30), (10, 10, 10, 10)], 800, 1),
        ("two holes that cross", [(0, 0, 40, 30), (5, 5, 10, 10), (10, 10, 10, 10)], 1025, 1),
        ("a plus", [(0, 10, 30, 10), (10, 0, 10, 30)], 500, 5),
    ):
        doc = App.newDocument("loops")
        body = doc.addObject("PartDesign::Body", "Body")
        sk = body.newObject("Sketcher::SketchObject", "Sketch")
        for r in rects:
            rect(sk, *r)
        doc.recompute()
        extrude.make(body, sk, {"distance": 10.0, "operation": "new_body"})
        doc.recompute()
        volume = body.Shape.Volume
        _print(
            abs(volume - 10.0 * area) < 1e-6 and body.Shape.isValid(),
            "%s, the whole sketch: %.3f (%d)" % (name, volume, 10 * area),
        )
        taken = extrude.expand_whole([(sk, "")])
        _print(len(taken) == areas, "...the dialog takes %d areas (%d)" % (len(taken), areas))
        App.closeDocument(doc.Name)


def crossing_loops_turned_and_swept():
    """The same sketches in Revolve and Sweep, which handed the whole sketch to FreeCAD: two
    overlapping squares revolved to minus one square, and swept to nothing."""
    from fission180 import revolve, sweep

    for name, second, area, moment in (
        ("two overlapping squares", (10, 10), 700, 14000),
        ("side by side", (20, 0), 800, 20000),
    ):
        doc = App.newDocument("turned")
        body = doc.addObject("PartDesign::Body", "Body")
        sk = body.newObject("Sketcher::SketchObject", "Sketch")
        for x, y in ((0, 0), second):
            pts = [App.Vector(x + a, y + b, 0) for a, b in ((0, 0), (20, 0), (20, 20), (0, 20))]
            for i in range(4):
                sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)
        axis = body.newObject("PartDesign::Line", "Axis")
        up = App.Rotation(App.Vector(1, 0, 0), -90)
        axis.Placement = App.Placement(App.Vector(-5, 0, 0), up)
        path = body.newObject("Sketcher::SketchObject", "Path")
        path.Placement = App.Placement(App.Vector(1, 1, 0), App.Rotation(App.Vector(1, 0, 0), 90))
        path.addGeometry(Part.LineSegment(App.Vector(), App.Vector(0, 30, 0)), False)
        doc.recompute()
        turn = {"type": "angle", "angle": 90.0, "operation": "new_body"}
        step = revolve.build([(sk, "")], (axis, ""), turn)
        doc.recompute()
        want = moment * math.pi / 2
        _print(
            abs(step.Shape.Volume - want) < 1e-3 and step.Shape.isValid(),
            "%s, revolved: %.3f (%.3f)" % (name, step.Shape.Volume, want),
        )
        step = sweep.build([(sk, "")], [(path, "Edge1")], [], {"operation": "new_body"})
        doc.recompute()
        _print(
            abs(step.Shape.Volume - 30 * area) < 1e-3 and step.Shape.isValid(),
            "%s, swept: %.3f (%d)" % (name, step.Shape.Volume, 30 * area),
        )
        App.closeDocument(doc.Name)


def scripts_and_old_designs():
    """Without signed_sides (a script, an AI's call, a design saved before) side two still goes
    away from side one; its dialog shows the numbers that keep the shape."""
    doc, body, sk = _design("old")
    step = extrude.build(
        [(sk, "")],
        {"operation": "new_body", "direction": "two_sides", "distance": -10.0, "distance2": 5.0},
    )
    doc.recompute()
    _print(_ends(body) == (-10, 5), "a script's -10 and 5: %s" % (_ends(body),))
    profiles, options = extrude.read(step)
    _print(options["distance2"] == 5.0, "...read back as given")
    options = extrude.signed_sides(options)
    _print(options["distance2"] == -5.0, "...the dialog shows -10 and -5")
    extrude.build(profiles, options, feature=step)
    doc.recompute()
    _print(_ends(body) == (-10, 5), "...and OK keeps the shape: %s" % (_ends(body),))
    App.closeDocument(doc.Name)


def main():
    for part in (
        formulas,
        revolved,
        start_offset,
        sides,
        crossing_loops,
        crossing_loops_turned_and_swept,
        scripts_and_old_designs,
    ):
        try:
            part()
        except Exception as exc:
            import traceback

            _print(False, "%s: %s %s" % (part.__name__, exc, traceback.format_exc()[-600:]))
    print("formulas check done %d" % _count[0], flush=True)
