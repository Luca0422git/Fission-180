# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI's sketch tools used wrongly and at length (the bug hunt of 2026-12-21), through the
tool layer the way an AI app's calls arrive (fission180/ai/headless.py). In real FreeCAD without
a window; run by Fission180Tests/unit/test_ai_sketch_hunt_freecad.py, which gives the names of
the cases to run (they run side by side). Prints "ai sketch check BAD <what>" for every failed
check and "ai sketch check done <n>" at the end.

formulas: a formula on a dimension called with a dot (base.width, as create_sketch names them)
    was gone after save and open; a number given to a named dimension that has a formula was
    answered "Done" and changed nothing.
constraints: Fix on the sketch's axis ended FreeCAD (a crash); a fixed point could not be
    unfixed; tangent of a line and an arc that are joined was refused; pairs that mean nothing
    were taken or refused with "does not fit the sketch's other constraints"; a midpoint of an
    arc and two mirrored curves, promised by the tool's text, were refused.
dimensions, drawing, changing, bringing_in: what makes no sense is refused in words that say
    what to give, never in FreeCAD's or Python's; the answers say what really happened.
splits: Trim and Break of a line with an angle dimension ended FreeCAD (a crash).
long: long runs of right calls build the sketch they say.
"""

import json
import os
import re
import tempfile

import FreeCAD as App

_count = [0]
_HOST = []
RAW = re.compile(
    r"NoneType|object is not|has no attribute|unpack|index out of range|Standard_\w+|Geom_\w+|"
    r"BSplCLib|gce_|Both points are equal|Duplicate constraint|U1 == U2|Not able to add|"
    r"KeyError|TypeError|ValueError|Traceback|not a value here: Property|out of bound"
)


def _print(ok, what):
    _count[0] += 1
    print("ai sketch check %s %s" % ("ok" if ok else "BAD", ascii(what)[1:-1]), flush=True)


def call(tool, **args):
    from fission180.ai import headless

    if not _HOST:
        _HOST.append(headless.HeadlessHost())
    if "from_" in args:
        args["from"] = args.pop("from_")
    if tool.startswith(("sketch_", "set_sketch", "add_to", "get_sketch")):
        args.setdefault("sketch", "Sketch1")
    answer = headless.call(tool, args, _HOST[0])
    return answer["text"], bool(answer["is_error"])


def design(curves=None, geometry=None):
    """(the sketch left free: what is held in it is what the check itself puts on)"""
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    call("new_design", name="Hunt")
    if geometry:
        text, error = call("create_sketch", plane="XY", geometry=geometry, dimensions="none")
    else:
        text, error = call(
            "create_curve_sketch", plane="XY", curves=curves or MIXED, dimensions="none"
        )
    if error:
        _print(False, "the sketch to start from: %s" % text)


MIXED = [  # (no end on the origin, no level line: those are tied as they are drawn)
    {"line": [2, 3, 40, 5]},
    {"line": [0, 20, 40, 30]},
    {"circle": [60, 0, 5]},
    {"arc": [80, 0, 5, 0, 90]},
    {"point": [100, 0]},
]
RECT = [{"rect": [0, 0, 40, 20], "name": "base"}, {"circle": [80, 10, 5]}]


def at(curve, point=None):
    return {"curve": curve, "point": point} if point else {"curve": curve}


def sketch():
    return json.loads(call("get_sketch")[0])


def refused(words, tool, **args):
    """The call is refused with every one of `words`, in nobody's internal language, and
    the sketch is as it was."""
    obj = App.ActiveDocument.getObject("Sketch1")
    before = (len(obj.Geometry), len(obj.Constraints))
    text, error = call(tool, **args)
    words = (words,) if isinstance(words, str) else words
    after = (len(obj.Geometry), len(obj.Constraints))
    ok = error and all(w in text for w in words) and not RAW.search(text) and before == after
    _print(ok, "%s %s is refused with %s: %s" % (tool, json.dumps(args), list(words), text))


def done(tool, words=(), **args):
    text, error = call(tool, **args)
    words = (words,) if isinstance(words, str) else words
    _print(
        not error and all(w in text for w in words),
        "%s %s is done%s: %s" % (tool, json.dumps(args), " " + str(list(words)) if words else "", text),
    )
    return text


def dimension(name):
    return [c.get("value") for c in sketch()["constraints"] if c.get("name") == name]


# -- cases ----------------------------------------------------------------------------------------
def case_formulas():
    from fission180 import parameters

    parameters.watch_opened_designs()
    design(geometry=RECT)
    done("set_parameter", name="W", value=30)
    done("set_sketch_dimension", "30.00 mm", constraint="base.width", expression="W")
    done("set_parameter", name="W", value=50)
    _print(dimension("base.width") == [50.0], "base.width follows W: %s" % dimension("base.width"))
    done("sketch_delete", constraints=[0])  # (every constraint after it moves up)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-sketch-"), "formula.FCStd")
    doc = App.ActiveDocument
    doc.recompute()
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    App.setActiveDocument(doc.Name)
    row = [c for c in sketch()["constraints"] if c.get("name") == "base.width"][0]
    _print(row.get("expression") == "W", "after save and open base.width still has W: %s" % row)
    done("set_parameter", name="W", value=60)
    _print(dimension("base.width") == [60.0], "... and follows it: %s" % dimension("base.width"))
    # a number takes the formula's place, and is not undone by the next recompute
    done("set_sketch_dimension", "base.width = 33.00 mm", constraint="base.width", value=33)
    done("set_parameter", name="W", value=70)
    _print(dimension("base.width") == [33.0], "33 stays: %s" % dimension("base.width"))
    # what was taken away stays away: switching designs, saving and opening bring nothing back
    parameters.fix_document(doc)
    doc.save()
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    App.setActiveDocument(doc.Name)
    row = [c for c in sketch()["constraints"] if c.get("name") == "base.width"][0]
    _print("expression" not in row, "the formula taken away stays away: %s" % row)
    done("set_sketch_dimension", constraint="base.width", expression="W * 2")
    done("set_sketch_dimension", constraint="base.width", expression="")
    row = [c for c in sketch()["constraints"] if c.get("name") == "base.width"][0]
    _print("expression" not in row, "an empty expression takes the formula out: %s" % row)
    # a name with a dot in a formula: refused with what works; one without works
    refused(("base.width", "a name with a dot", "parameter"), "sketch_dimension",
            kind="radius", items=[at(4)], expression="base.width / 2", name="r")
    design()
    done("sketch_dimension", kind="distance", items=[at(0)], value=40, name="long_side")
    done("sketch_dimension", "20.00 mm", kind="distance", items=[at(1)], expression="long_side / 2")
    refused("called 'no.such'", "set_sketch_dimension", constraint="long_side", expression="no.such * 2")
    refused("division by 0", "set_sketch_dimension", constraint="long_side", expression="1/0")


def case_constraints():
    for index in (-1, -2):  # (this ended the program)
        design()
        refused("always fixed", "sketch_constraint", kind="fix", items=[at(index)])
    for item in (at(0), at(0, "start"), at(2, "center"), at(4), at(4, "start")):
        design()
        done("sketch_constraint", kind="fix", items=[item])
        done("sketch_constraint", kind="unfix", items=[item])
        _print(not sketch()["constraints"], "unfix of %s leaves nothing" % item)
    design()
    refused("not fixed", "sketch_constraint", kind="unfix", items=[at(0)])
    for kind, items, words in (
        ("tangent", [at(2), at(2)], "given twice"),
        ("tangent", [at(0), at(1)], ("two lines", "collinear")),
        ("tangent", [at(4), at(0)], "a point"),
        ("equal", [at(0), at(0)], "given twice"),
        ("equal", [at(0), at(2)], ("curve 0 (a line)", "curve 2 (a circle)")),
        ("equal", [at(0, "start"), at(1)], "leave point out"),
        ("collinear", [at(2), at(3)], ("two lines", "curve 2 (a circle)")),
        ("parallel", [at(0), at(2)], ("two lines", "curve 2 (a circle)")),
        ("perpendicular", [at(0), at(0)], "given twice"),
        ("concentric", [at(0), at(2)], ("circles", "curve 0 (a line)")),
        ("concentric", [at(3, "start"), at(2)], "leave point out"),
        ("horizontal", [at(2)], "not a line"),
        ("horizontal", [at(2, "center")], "second point"),
        ("horizontal", [at(0, "start")], "whole line"),
        ("horizontal", [at(-1)], "already"),
        ("vertical", [at(0), at(2)], "two points"),
        ("coincident", [at(0), at(2)], "at least one point"),
        ("coincident", [at(0, "start"), at(0, "end")], "shrink"),
        ("coincident", [at(2, "start"), at(0, "end")], ("no start", "center")),
        ("coincident", [at(-1, "end"), at(0, "end")], "curve -1 point start"),
        ("midpoint", [at(4), at(2)], "line or arc"),
        ("symmetric", [at(0), at(2), at(-1)], "do not mirror"),
        ("symmetric", [at(0, "start"), at(1), at(-1)], "not alike"),
        ("fix", [at(77)], "no curve 77"),
    ):
        design()
        refused(words, "sketch_constraint", kind=kind, items=items)
    design()
    done("sketch_constraint", kind="midpoint", items=[at(4), at(3)])
    row = sketch()["geometry"][4]["point"]
    arc = sketch()["geometry"][3]
    off = ((row[0] - arc["center"][0]) ** 2 + (row[1] - arc["center"][1]) ** 2) ** 0.5
    _print(abs(off - arc["radius"]) < 1e-4, "the point is on the arc: %s %s" % (row, arc))
    design(curves=[{"line": [0, 5, 10, 6]}, {"line": [0, -5, 10, -8]}])
    done("sketch_constraint", kind="symmetric", items=[at(0), at(1), at(-1)])
    a, b = sketch()["geometry"]
    _print(
        abs(a["start"][1] + b["start"][1]) < 1e-5 and abs(a["end"][1] + b["end"][1]) < 1e-5,
        "two lines mirrored about the x axis: %s %s" % (a, b),
    )
    for items in ([at(0), at(1)], [at(0, "end"), at(1, "start")]):
        design(curves=[{"line": [0, 0, 40, 0]}, {"arc": [40, 12, 12, -70, 45]}])
        done("sketch_constraint", kind="coincident", items=[at(0, "end"), at(1, "start")])
        done("sketch_constraint", kind="tangent", items=items)
        line, arc = sketch()["geometry"]
        d = [line["end"][i] - line["start"][i] for i in (0, 1)]
        r = [line["end"][i] - arc["center"][i] for i in (0, 1)]
        _print(
            abs(d[0] * r[0] + d[1] * r[1]) < 1e-3
            and max(abs(line["end"][i] - arc["start"][i]) for i in (0, 1)) < 1e-5,
            "a joined line and arc are tangent and still joined: %s %s" % (line, arc),
        )
    design(curves=[{"line": [0, 0, 40, 0]}])
    done("sketch_draw", kind="fit_point_spline", points=[[40, 0], [50, 10], [70, 0]])
    done("sketch_constraint", kind="tangent", items=[at(1), at(0)])
    # what is listed: no curve -2000; what a refusal names has its index
    design(curves=[{"circle": [60, 0, 5]}, {"line": [2, 3, 40, 5]}])
    done("sketch_constraint", kind="horizontal", items=[at(1)])
    _print(
        sketch()["constraints"][0]["items"] == [{"curve": 1, "point": "whole"}],
        "a Horizontal lists its one curve: %s" % sketch()["constraints"],
    )
    refused("Line 1 (curve 1)", "sketch_constraint", kind="horizontal", items=[at(1)])


def case_dimensions():
    for kind, items, words in (
        ("distance", [at(2)], "a circle"),
        ("distance", [at(-1)], "no length"),
        ("distance", [at(0), at(1)], '"point": "start"'),
        ("distance", [at(0, "start"), at(0, "start")], "given twice"),
        ("distance", [at(0, "start"), at(0)], "belongs to"),
        ("distance_x", [at(0, "start"), at(1)], "two points"),
        ("radius", [at(-1)], "circle or an arc"),
        ("angle", [at(-1)], "x axis"),
        ("angle", [at(2)], "curve 2 (a circle)"),
        ("angle", [at(0), at(0)], "given twice"),
        ("angle", [at(0), at(2)], "two lines"),
    ):
        design()
        refused(words, "sketch_dimension", kind=kind, items=items, value=7)
    design()
    refused("below 360", "sketch_dimension", kind="angle", items=[at(1)], value=400)
    refused("more than 0", "sketch_dimension", kind="distance", items=[at(0)], value=1e-9)
    refused("more than 0", "sketch_dimension", kind="distance", items=[at(0)], expression="2 - 7")
    refused("division by 0", "sketch_dimension", kind="distance", items=[at(0)], expression="1/0")
    refused("empty", "sketch_dimension", kind="distance", items=[at(0)], expression=" ")
    refused("start with a letter", "sketch_dimension", kind="distance", items=[at(0)], value=5, name="3x")
    done("sketch_dimension", kind="distance", items=[at(0)], value=40, name="side")
    refused(("'side' already", "constraint 0"), "sketch_dimension",
            kind="distance", items=[at(1)], value=40, name="side")
    # a formula on a distance to an axis, a circle; a curve before the point
    done("sketch_dimension", "7.00 mm", kind="distance", items=[at(4), at(-1)], expression="3 + 4")
    _print(abs(abs(sketch()["geometry"][4]["point"][1]) - 7) < 1e-5, "the point is 7 from the x axis")
    done("sketch_dimension", "12.00 mm", kind="distance", items=[at(2), at(1, "start")], expression="12")
    done("set_sketch_dimension", "side = 44.00 mm", constraint="side", value=44)
    refused("0 to 2", "set_sketch_dimension", index=99, value=3)


def case_drawing():
    design()
    p, q = [0, 50], [20, 50]
    for kind, points, more, words in (
        ("midpoint_line", [p, p], {}, "same place"),
        ("circle_2point", [p, p], {}, "same place"),
        ("rectangle_3point", [p, q, [30, 50]], {}, "no width"),
        ("conic", [[0, 0], [40, 0], [20, 0]], {}, "flat"),
        ("conic", [[0, 0], [40, 0], [0, 0]], {}, "flat"),
        ("conic", [p, p, q], {}, "same place"),
        ("control_point_spline", [p, p, p], {}, "same place"),
        ("fit_point_spline", [p, q, q, [30, 0]], {}, "points 2 and 3"),
        ("slot_overall", [p, p], {"width": 5}, "same place"),
        ("circle_2point", [p, q], {"radius": 5}, ("does not use radius", "diameter")),
        ("midpoint_line", [p, q], {"rho": 0.5}, "does not use rho"),
        ("circle_2tangent", [[10, 10]], {"lines": [0, 0], "radius": 3}, "different lines"),
        ("circle_2tangent", [[10, 10]], {"lines": [0, 2], "radius": 3}, "curve 2 (a circle)"),
        ("tangent_arc", [[78, 7]], {"from_": at(0, "end")}, "straight on"),
        ("arc_slot", [p, [10, 60], q], {"width": 50}, "twice the arc's radius"),
    ):
        refused(words, "sketch_draw", kind=kind, points=points, **more)
    for item, words in (
        ({"line": [1, 1, 1, 1]}, "no length"),
        ({"arc": [0, 0, 5, 0, 360]}, "circle"),
        ({"arc": [0, 0, 5, 30, 30]}, "same angle"),
        ({"arc": [0, 0, 5, 0, 400]}, "more than one turn"),
        ({"circle": [0, 0, 0]}, "above 0"),
        ({"circle": [0, 0, -5]}, "above 0"),
        ({"polyline": [[0, 0], [5, 0], [5, 0]]}, "points 2 and 3"),
    ):
        refused(words, "add_to_sketch", curves=[item])
    for item, words in (
        ({"line": [1, 1, 1, 1]}, "no length"),
        ({"polyline": [[0, 0], [1, 0], [2, 0]]}, "one line"),
        ({"polyline": [[0, 0], [9, 0], [9, 0], [0, 9]]}, "points 2 and 3"),
        ({"polygon": {"center": [0, 0], "radius": 5, "sides": 5000}}, "at most 360"),
        ({"spline_loop": [[0, 0], [0, 0], [0, 0]]}, "same place"),
        ({"control_spline": {"control_points": [[1, 1]] * 4}}, "same place"),
        ({"control_spline": {"control_points": [[0, 0], [1, 1], [2, 0]], "weights": [1, 0, 1]}}, "above 0"),
        ({"control_spline": {"control_points": [[0, 0], [1, 1], [2, 0]], "knots": [0, 1],
                             "multiplicities": [1, 1]}}, "add up to"),
        ({"segments": [{"line": [0, 0, 1]}, {"line": [5, 5, 6, 6]}]}, "four numbers"),
        ({"segments": [{"arc": [0, 0, 5, 0, 0]}, {"line": [5, 5, 6, 6]}]}, "same angle"),
        ({"segments": [{"spline": [[0, 0], [5, 5]], "tangents": [[1, 0]]}, {"line": [5, 5, 0, 0]}]},
         "two directions"),
    ):
        refused(words, "add_to_sketch", geometry=[item])
    refused("same name 'a'", "add_to_sketch",
            geometry=[{"circle": [0, 0, 5], "name": "a"}, {"circle": [20, 0, 5], "name": "a"}])
    done("add_to_sketch", geometry=[{"circle": [0, 100, 5], "name": "a"}])
    refused("another name", "add_to_sketch", geometry=[{"circle": [50, 100, 5], "name": "a"}])
    # an outline whose first corner is given again closes once; an open chain is said to be
    design(curves=[{"point": [90, 90]}])
    done("add_to_sketch", "1 to 3", geometry=[{"polyline": [[0, 0], [10, 0], [10, 10], [0, 0]]}])
    _print(len(sketch()["closed_areas"]) == 1, "a triangle: one area")
    done("add_to_sketch", ("do not close", "[50, 0]"),
         geometry=[{"segments": [{"line": [40, 0, 50, 0]}, {"line": [40, 0, 40, 9]}]}])
    # unnamed shapes drawn after some constraints were deleted
    design(geometry=[{"circle": [0, 0, 5]}])
    done("add_to_sketch", geometry=[{"circle": [20, 0, 5]}])
    done("sketch_delete", "3 constraint(s)", constraints=[0, 1, 2])
    done("add_to_sketch", geometry=[{"circle": [40, 0, 5]}])
    # polygons
    refused("at most 360", "sketch_polygon", center=[0, 60], point=[5, 60], sides=5000)
    refused("give diameter too", "sketch_polygon", center=[0, 60], point=[5, 60], sides=6, name="nut")
    done("sketch_polygon", ("New curves", "nut.diameter"),
         center=[0, 60], point=[5, 60], sides=6, diameter=10, name="nut")
    refused("another name", "sketch_polygon",
            center=[50, 60], point=[55, 60], sides=6, diameter=10, name="nut")


def case_changing():
    for args, words in (
        ({"kind": "fillet", "points": [[0, 0]], "radius": 3, "distance": 5}, "does not use distance"),
        ({"kind": "fillet", "points": [[0, 0]], "radius": 100}, "smaller"),
        ({"kind": "offset", "curves": [4], "distance": -9}, "smaller distance"),
    ):
        design(geometry=RECT)
        refused(words, "sketch_modify", **args)
    origin = at(-1, "start")
    for args, words in (
        ({"kind": "rectangular", "curves": [4], "quantity": 2, "distance": 9, "direction": 4}, "not a line"),
        ({"kind": "rectangular", "curves": [4], "quantity": 2, "distance": 9, "direction": 99}, "no curve 99"),
        ({"kind": "rectangular", "curves": [4], "quantity": 1, "distance": 9}, "2 or more"),
        ({"kind": "circular", "curves": [4], "quantity": 3, "center": at(0, "center")}, "no center"),
        ({"kind": "circular", "curves": [4], "quantity": 3, "center": at(4, "center")}, "own centre"),
        ({"kind": "circular", "curves": [4], "quantity": 3, "center": origin, "angle": 90}, "circular_type"),
        ({"kind": "move_copy", "curves": [4]}, "nothing would move"),
        ({"kind": "move_copy", "curves": [4], "copy": True}, "lie on the original"),
        ({"kind": "move_copy", "curves": [4], "dx": 5, "quantity": 5}, "does not use quantity"),
        ({"kind": "mirror", "curves": [0], "line": 4}, "not one"),
    ):
        design(geometry=RECT)
        refused(words, "sketch_pattern", **args)
    # one curve named twice counts once
    design(geometry=RECT)
    done("sketch_modify", "[0] now construction", kind="toggle_construction", curves=[0, 0])
    done("sketch_pattern", "New curves 5 in", kind="mirror", curves=[4, 4], line=-1)
    design(geometry=RECT)
    done("sketch_modify", "New curves 5 to 6 ", kind="fillet", points=[[0, 0], [0, 0]], radius=3)
    # a refused Extend leaves every curve where it was (the slot had moved by 0.1 mm)
    design(geometry=RECT)
    done("sketch_draw", kind="slot_center_point", points=[[20, -5], [10, -18.774457]],
         width=2.01, length=2.254446, angle=30)
    where = [g.get("start") for g in sketch()["geometry"]]
    refused("no curve passes", "sketch_modify", kind="extend",
            points=[[18.5500918, -6.9975789], [999, 999]])
    now = [g.get("start") for g in sketch()["geometry"]]
    far = max(abs(a[i] - b[i]) for a, b in zip(where, now) if a for i in (0, 1))
    _print(far < 1e-4, "no curve moved: %g mm" % far)
    # what a deleted curve takes along
    design(geometry=RECT)
    before = len(sketch()["constraints"])
    text = done("sketch_delete", curves=[0])
    gone = before - len(sketch()["constraints"])
    _print(gone > 0 and "%d constraint(s)" % gone in text, "the %d constraints gone are said" % gone)
    refused("0 to 3", "sketch_delete", curves=[99])


def case_bringing_in():
    top = {"normal": [0, 0, 1], "count": 1}
    design(geometry=RECT[:1])
    done("extrude", profile="Sketch1", distance=10)
    call("create_sketch", plane="XY", offset=10, geometry=[{"rect": [5, 5, 10, 10]}])
    done("sketch_project", sketch="Sketch2", kind="project", faces=top)
    for args, words in (
        ({"kind": "project", "faces": top}, "in the sketch already"),
        ({"kind": "project", "body": False}, "needs edges, faces or body"),
        ({"kind": "project_to_surface", "faces": top, "curves": [99]}, "no curve 99"),
        ({"kind": "isoparametric", "faces": top, "count": 3, "fraction": 0.2}, "not both"),
    ):
        refused(words, "sketch_project", sketch="Sketch2", **args)
    refused("no letter that shows", "sketch_text", sketch="Sketch2", text="\u200b")
    done("sketch_text", ("Nope Sans", "not installed"), sketch="Sketch2", text="Hi", font="Nope Sans")


def case_tied_to_projected_curves():
    """A sketch curve is tied to and measured from a projected edge (get_sketch: as_curve): the
    tools took only the sketch's own curves and its axes."""
    design(geometry=[{"rect": [0, 0, 60, 40]}])
    done("extrude", profile="Sketch1", distance=10)
    call("create_sketch", plane="XY", offset=10, dimensions="none", geometry=[{"circle": [30, 20, 3]}])
    done("sketch_project", sketch="Sketch2", kind="project", faces={"normal": [0, 0, 1], "count": 1})
    sk = App.ActiveDocument.getObject("Sketch2")
    rows = json.loads(call("get_sketch", sketch="Sketch2")[0])["projected"]
    right = [r["as_curve"] for r in rows if r["start"][0] == r["end"][0] == 60]
    _print([r["as_curve"] for r in rows] == [-3, -4, -5, -6] and len(right) == 1,
           "get_sketch says what each projected edge is called: %s" % rows)
    line = sk.GeometryCount
    done("add_to_sketch", sketch="Sketch2", curves=[{"line": [10, 5, 20, 9]}], dimensions="none")
    done("sketch_constraint", sketch="Sketch2", kind="parallel", items=[at(line), at(right[0])])
    g = sk.Geometry[line]
    _print(abs(g.StartPoint.x - g.EndPoint.x) < 1e-6, "a line made parallel to it")
    done("sketch_dimension", sketch="Sketch2", kind="distance",
         items=[at(line, "start"), at(right[0])], value=12)
    x = sk.Geometry[line].StartPoint.x
    _print(abs(x - 48) < 1e-6, "12 from the projected edge (at %.3f)" % x)
    refused(("no curve -7", "down to -6"), "sketch_constraint", sketch="Sketch2", kind="parallel",
            items=[at(line), at(-7)])


def case_splits():
    """Trim and Break in the middle of a line whose angle is dimensioned (FreeCAD's split ended
    the program: alone, and between two lines), also of a new line that shares a stretch."""
    crossing = [{"line": [0, 0, 40, 20]}, {"line": [10, -9, 10, 30]}, {"line": [30, -9, 30, 30]}]
    for tool, args, pieces in (
        ("sketch_trim", {"points": [[20, 10]]}, 4),
        ("sketch_modify", {"kind": "break", "points": [[20, 10]]}, 5),
    ):
        design(curves=crossing)
        done("set_parameter", name="Tilt", value=26.565051, unit="deg")
        done("sketch_dimension", kind="angle", items=[at(0)], expression="Tilt", name="lean")
        done(tool, **args)
        info = sketch()
        row = [c for c in info["constraints"] if c.get("name") == "lean"]
        _print(
            len(info["geometry"]) == pieces and len(row) == 1 and row[0].get("expression") == "Tilt",
            "%s: %d curves, the angle and its formula are kept: %s" % (tool, pieces, row),
        )
        design(curves=crossing)
        done("sketch_dimension", kind="angle", items=[at(0), at(1)], value=63.434949)
        done(tool, **args)
        _print(sketch()["solver"] == "solved", "%s with an angle between two lines" % tool)
    # a spline's control points are no curves of their own
    done("sketch_draw", kind="control_point_spline", points=[[60, 0], [70, 10], [80, 0], [90, 10]])
    helper = [g["index"] for g in sketch()["geometry"] if g["type"] == "Circle"][0]
    refused("a helper of a spline", "sketch_modify", kind="toggle_construction", curves=[helper])


def case_long():
    """A plate as an AI builds it, thirty calls on one sketch: each answer true, the numbers
    right at the end, every change undone and redone in one step."""
    design(geometry=[{"rect": [0, 0, 80, 50], "name": "plate"}])
    done("set_parameter", name="Wall", value=6)
    done("add_to_sketch", geometry=[{"circle": [10, 10, 3], "name": "bolt"}])
    done("sketch_pattern", kind="rectangular", curves=[4], quantity=2, distance=60,
         quantity2=2, distance2=30)
    done("set_sketch_dimension", constraint="bolt.diameter", expression="Wall")
    radii = [g["radius"] for g in sketch()["geometry"] if g["type"] == "Circle"]
    _print(radii == [3.0] * 4, "four holes of 6 mm: %s" % radii)
    done("sketch_modify", kind="fillet", points=[[0, 0], [80, 0], [80, 50], [0, 50]], radius=8)
    done("sketch_draw", kind="slot_center_to_center", points=[[30, 25], [50, 25]], width=8)
    done("set_parameter", name="Wall", value=5)
    done("set_sketch_dimension", constraint="plate.width", value=90)
    info = sketch()
    _print(info["solver"] == "solved", "the sketch solves: %s" % info["solver"])
    radii = sorted(g["radius"] for g in info["geometry"] if g["type"] == "Circle")
    _print(radii == [2.5] * 4, "the holes follow Wall: %s" % radii)
    import math

    slot = 20 * 8 + math.pi * 16
    plate = 90 * 50 - (4 - math.pi) * 64 - 4 * math.pi * 2.5**2 - slot
    areas = [a["area_mm2"] for a in info["closed_areas"]]
    _print(any(abs(a - plate) < 0.01 for a in areas), "the plate's area %.3f: %s" % (plate, areas))
    doc = App.ActiveDocument
    doc.undo()
    _print(dimension("plate.width") == [80.0], "Undo takes the last change back")
    doc.redo()
    doc.recompute()
    _print(dimension("plate.width") == [90.0], "Redo brings it again")


CASES = (
    case_formulas, case_constraints, case_dimensions, case_drawing, case_changing,
    case_bringing_in, case_tied_to_projected_curves, case_splits, case_long,
)


def main(names=()):
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    import fission180  # noqa: F401  (the module as the app loads it)

    for case in CASES:
        if names and case.__name__[len("case_") :] not in names:
            continue
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("ai sketch check done %d" % _count[0], flush=True)
