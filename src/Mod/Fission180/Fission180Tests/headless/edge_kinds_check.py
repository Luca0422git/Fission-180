# SPDX-License-Identifier: LGPL-2.1-or-later
"""Edges FreeCAD has no curve type for never stop an edge query or a selector (fission180/
edge_kind.py), in real FreeCAD without a window; run by Fission180Tests/unit/
test_edge_kinds_freecad.py. Prints "edge kinds ok|BAD <what>" per check and
"edge kinds done <n>".

Luca's Body1 (2026-12-15): revolved from a sketch with 0.02-0.04 mm stub lines, ends 1.5e-4 mm
apart and slivers (a ~7 mm2 flat ring, a 0.04 mm tall cylinder, a ring face), its profile
running into the axis. query_geometry(of=Body1, element=edges) and every fillet edge selector
with parallel / type failed with "undefined curve type": reading edge.Curve of the
degenerated edge at the pole (a point kept as an edge) raises TypeError. Checked here:
  A. that body, built through the AI tools as an AI would: query_geometry of all edges, with
     parallel, with type + radius, the faces; a fillet picked by type + radius and one by
     parallel (on a prism standing on the body), both done;
  B. a sphere (two poles) and a cone's tip (a degenerated edge whose curve FreeCAD does name,
     a circle of radius 0): left out, the rest classified;
  C. B-spline edges (an extruded closed spline): type bspline, a selector picks them;
  D. edges with no 3D curve of their own (only their trace on a face: some imported or
     repaired shapes), whose curve FreeCAD cannot name either: a straight one is a line with
     its direction, a helix "other", each with a note; selectors and query_geometry work;
  E. Measure's snap points of a sphere's face and blend.frame of a pole (the fillet dialog's
     Tangent Chain) do not raise.
"""

import json
import math
import os
import re

os.environ.setdefault("FISSION180_AI_NAMES", "off")

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("edge kinds %s %s" % ("ok" if ok else "BAD", what), flush=True)


class _Calls:
    def __init__(self):
        from fission180.ai import headless, reply

        self.headless, self.reply = headless, reply
        self.host = headless.HeadlessHost()

    def call(self, tool, args):
        answer = self.headless.call(tool, args, self.host)
        text = answer["text"]
        data = None
        start = text.find("{")
        if start >= 0 and not answer["is_error"]:
            try:
                data = json.loads(text[start:])
                if "elements" in data:  # (a long list says its keys once)
                    data["elements"] = self.reply.rows_of(data["elements"], "type")
            except ValueError:
                data = None
        return answer["is_error"], text, data


def _no_curve_error(label, error, text):
    _print(not error and "undefined curve type" not in text, "%s: %s" % (label, text[:300]))


def _throwing(shape):
    bad = []
    for i, edge in enumerate(shape.Edges, start=1):
        try:
            edge.Curve
        except Exception:
            bad.append("Edge%d" % i)
    return bad


# -- A. Luca's body ----------------------------------------------------------------------------
def luca_body(calls):
    import FreeCAD as App
    import Part

    from fission180 import seam_edges

    V = App.Vector
    calls.call("new_design", {"name": "EdgeKinds"})
    doc = App.ActiveDocument
    calls.call("create_sketch", {"plane": "XZ", "geometry": [{"line": [0, 0, 1, 0]}]})
    sketch = [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    sketch.deleteAllGeometry()

    def line(a, b):
        sketch.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))

    line((0, 0), (24, 0))
    line((24, 0), (24, 113))
    line((24, 113), (23.954, 113))  # 0.046 mm stub: a ~7 mm2 flat ring
    line((23.954, 113), (23.954, 113.04))  # 0.04 mm stub: a 0.04 mm tall cylinder
    r = 1.980075  # (the round clamped to R1.980075 instead of R2)
    c = (23.954 - r, 113.04)
    sketch.addGeometry(
        Part.ArcOfCircle(Part.Circle(V(c[0], c[1], 0), V(0, 0, 1), r), 0.0, math.pi / 2)
    )
    top = c[1] + r
    line((c[0], top), (c[0] - 0.02, top))  # 0.02 mm stub
    low = top - 0.000151  # (an end 1.5e-4 mm low: 219.999849 against 220.0)
    line((c[0] - 0.02, top), (2.0, low))
    centre = V(2.0, low + 2.0, 0)  # a round that runs into the axis: a pole
    sketch.addGeometry(
        Part.ArcOfCircle(Part.Circle(centre, V(0, 0, 1), 2.0), math.pi, 1.5 * math.pi)
    )
    line((0, low + 2.0), (0, 0))
    line((5, top - 0.0001), (8, top + 0.0001))  # a sliver
    line((8, top + 0.0001), (8, top - 0.0003))
    doc.recompute()
    error, text, _ = calls.call(
        "revolve", {"profile": sketch.Name, "axis": "Z", "operation": "new_body"}
    )
    _print(not error, "A revolve of the stubbed profile: %s" % text[:200])
    body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][-1]
    shape = body.Shape
    tiny = sorted(round(f.Area, 2) for f in shape.Faces if f.Area < 10)
    _print(len(tiny) >= 2, "A tiny faces like Luca's (flat ring, 0.04 mm cylinder): %s" % tiny)
    throwing = _throwing(shape)
    _print(bool(throwing), "A the body has edges whose curve FreeCAD cannot name: %s" % throwing)
    degenerated = ["Edge%d" % i for i, e in enumerate(shape.Edges, 1) if e.Degenerated]

    error, text, data = calls.call("query_geometry", {"of": body.Name, "element": "edges"})
    _no_curve_error("A query_geometry edges", error, text)
    if data is not None:
        skipped = [s["name"] for s in data.get("skipped", [])]
        _print(skipped == degenerated, "A skipped %s = degenerated %s" % (skipped, degenerated))
        why = " ".join(s.get("why", "") for s in data.get("skipped", []))
        _print("degenerated" in why and "no length" in why, "A skipped says why: %s" % why[:120])
        listed = [row["name"] for row in data["elements"]]
        # (nor the seam lines of its round faces, which nobody sees: seam_edges.py)
        seams = {"Edge%d" % i for i in seam_edges.hidden(shape)} - set(degenerated)
        _print(
            data["count"] == len(shape.Edges) - len(degenerated) - len(seams)
            and not set(listed) & (set(degenerated) | seams),
            "A every other edge listed (%d of %d, %d seam lines)"
            % (data["count"], len(shape.Edges), len(seams)),
        )
        _print(
            "Left out" in text.splitlines()[0], "A the first line says: %s" % text.splitlines()[0]
        )
        no_ref = [
            row["name"]
            for row in data["elements"]
            if row.get("type") in ("line", "circle") and not row.get("ref")
        ]
        _print(not no_ref, "A lines and circles have refs (missing: %s)" % no_ref)
    for spec in ({"parallel": [0, 0, 1]}, {"type": "line"}, {"type": "circle", "radius": 24}):
        error, text, data = calls.call(
            "query_geometry", {"of": body.Name, "element": "edges", "select": spec}
        )
        _no_curve_error("A query_geometry %s" % json.dumps(spec), error, text)
        if data is not None and "radius" in spec:
            _print(data["count"] == 2, "A two circles of R24 (top and bottom): %d" % data["count"])
    error, text, _ = calls.call("query_geometry", {"of": body.Name, "element": "faces"})
    _no_curve_error("A query_geometry faces", error, text)

    volume = body.Shape.Volume
    spec = {"type": "circle", "radius": 24, "at": {"axis": "z", "value": "min"}, "count": 1}
    error, text, _ = calls.call("fillet", {"edges": spec, "radius": 1})
    _no_curve_error("A fillet by type + radius", error, text)
    _print(body.Shape.Volume < volume - 1e-3, "A the fillet took material off")

    # a triangular prism under the bottom face (the pole at the top stays): its upright edges
    # are found with "parallel"
    calls.call(
        "create_sketch",
        {"plane": "XY", "offset": -5.0, "geometry": [{"polyline": [[10, -3], [18, 0], [10, 3]]}]},
    )
    prism = [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    error, text, _ = calls.call(
        "extrude", {"profile": prism.Name, "distance": 6, "operation": "join"}
    )
    _print(not error, "A the prism joined: %s" % text[:160])
    _print(bool(_throwing(body.Shape)), "A the pole is still there after the prism")
    volume = body.Shape.Volume
    spec = {
        "parallel": [0, 0, 1],
        "at": [{"axis": "z", "value": "min"}, {"axis": "x", "value": "max"}],
        "count": 1,
    }
    error, text, _ = calls.call("fillet", {"edges": spec, "radius": 0.5})
    _no_curve_error("A fillet by parallel", error, text)
    _print(body.Shape.Volume < volume - 1e-6, "A the parallel fillet took material off")
    error, text, _ = calls.call(
        "fillet", {"edges": {"type": "line", "parallel": [0, 0, 1], "count": 99}, "radius": 0.2}
    )
    _print(
        error and "never picked" in text and "undefined curve type" not in text,
        "A a wrong count names the left-out edges: %s" % text[:300],
    )


# -- B. poles and a cone's tip -----------------------------------------------------------------
def poles(calls):
    import FreeCAD as App
    import Part

    from fission180.ai import geometry_facts as gf
    from fission180.ai.ops import selectors

    error, text, _ = calls.call(
        "primitive",
        {
            "kind": "sphere",
            "plane": "XY",
            "x": 200,
            "y": 0,
            "diameter": 20,
            "operation": "new_body",
        },
    )
    _print(not error, "B a sphere: %s" % text[:120])
    doc = App.ActiveDocument
    body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][-1]
    shape = body.Shape
    poles_ = ["Edge%d" % i for i, e in enumerate(shape.Edges, 1) if e.Degenerated]
    _print(len(poles_) == 2, "B the sphere has two poles: %s" % poles_)
    for element in ("edges", "faces"):
        error, text, data = calls.call("query_geometry", {"of": body.Name, "element": element})
        _no_curve_error("B query_geometry %s of the sphere" % element, error, text)
        if element == "edges" and data is not None:
            _print(
                # (its seam is a line nobody sees: seam_edges.py)
                data["count"] == 0 and [s["name"] for s in data.get("skipped", [])] == poles_,
                "B no edge anybody sees, the poles skipped: %d, %s"
                % (data["count"], data.get("skipped")),
            )
        if element == "faces" and data is not None:
            box = data["elements"][0].get("bbox_mm", [])
            _print(
                len(box) == 6 and abs(box[5] - box[2] - 20.0) < 1e-6,
                "B the sphere face's box is exact (20 mm tall): %s" % box,
            )
    _print(
        selectors.select(shape, {"all": True})
        == [n for n in ("Edge1", "Edge2", "Edge3") if n not in poles_],
        "B all leaves out the poles",
    )

    cone = Part.makeCone(5, 0, 10)  # (its tip: a degenerated edge whose curve is a circle, r 0)
    tip = ["Edge%d" % i for i, e in enumerate(cone.Edges, 1) if e.Degenerated]
    _print(len(tip) == 1, "B the cone has a degenerated tip edge: %s" % tip)
    circles = selectors.select(cone, {"type": "circle"})
    _print(
        circles and not set(circles) & set(tip),
        "B the tip is no circle to a selector: %s" % circles,
    )
    facts = gf.edge_facts(cone.getElement(tip[0]))
    _print(facts["type"] == "degenerate" and "note" in facts, "B the tip's facts: %s" % facts)
    refs = gf.stable_refs(cone, "edges")
    _print(refs[tip[0]] is None, "B no ref for the tip")
    feature = doc.addObject("Part::Feature", "ConeTip")
    feature.Shape = cone
    doc.recompute()
    error, text, data = calls.call("query_geometry", {"of": feature.Name, "element": "edges"})
    _no_curve_error("B query_geometry of the cone", error, text)


# -- C. B-spline edges -------------------------------------------------------------------------
def bsplines(calls):
    import FreeCAD as App

    error, text, _ = calls.call(
        "create_sketch",
        {"plane": "XY", "geometry": [{"spline_loop": [[400, 0], [420, 5], [425, 20], [405, 25]]}]},
    )
    _print(not error, "C a closed spline: %s" % text[:120])
    doc = App.ActiveDocument
    sketch = [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    error, text, _ = calls.call(
        "extrude", {"profile": sketch.Name, "distance": 10, "operation": "new_body"}
    )
    _print(not error, "C extruded: %s" % text[:120])
    body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][-1]
    error, text, data = calls.call(
        "query_geometry", {"of": body.Name, "element": "edges", "select": {"type": "bspline"}}
    )
    _no_curve_error("C query_geometry bspline edges", error, text)
    if data is not None:
        _print(data["count"] >= 2, "C B-spline edges found: %d" % data["count"])
        _print(
            all(row["type"] == "bspline" and "note" not in row for row in data["elements"]),
            "C named B-splines carry no note",
        )


# -- D. edges with no 3D curve -----------------------------------------------------------------
def _without_3d_curve(edge):
    """The edge with its 3D curve taken out of its BREP (only its trace on the surface left):
    the kind of edge FreeCAD cannot name the curve of."""
    import Part

    lines, out, in_edge = edge.exportBrepToString().split("\n"), [], False
    for text in lines:
        if text.strip() == "Ed":
            in_edge = True
        elif in_edge and re.match(r"^1\s+\d+\s+\d+\s+[-+\d.eE]+\s+[-+\d.eE]+$", text.strip()):
            continue  # (the 3D curve's line: "1 <curve> <location> <first> <last>")
        out.append(text)
    shape = Part.Shape()
    shape.importBrepFromString("\n".join(out))
    return shape.Edges[0]


def unnamed(calls):
    import FreeCAD as App
    import Part
    from FreeCAD import Base

    from fission180 import edge_kind
    from fission180.ai import geometry_facts as gf
    from fission180.ai.ops import selectors

    V = App.Vector
    flat = Part.BSplineSurface()
    flat.interpolate([[V(0, 0, 0), V(0, 10, 0)], [V(10, 0, 0), V(10, 10, 0)]])
    straight = _without_3d_curve(
        Part.Geom2d.Line2dSegment(Base.Vector2d(0.1, 0.1), Base.Vector2d(0.9, 0.7)).toShape(flat)
    )
    helix = _without_3d_curve(
        Part.Geom2d.Line2dSegment(Base.Vector2d(0, 0), Base.Vector2d(math.pi, 3)).toShape(
            Part.Cylinder()
        )
    )
    _print(
        bool(_throwing(Part.Compound([straight, helix])))
        and len(_throwing(Part.Compound([straight, helix]))) == 2,
        "D both edges have no curve FreeCAD can name",
    )
    found = edge_kind.describe(straight)
    d = found.direction()
    _print(
        found.kind == "line"
        and found.guessed
        and d is not None
        and abs(d[0] - 0.8) < 1e-6
        and abs(d[1] - 0.6) < 1e-6,
        "D the straight one is a line along (0.8, 0.6, 0): %s %s" % (found.kind, d),
    )
    _print(
        edge_kind.describe(helix).kind == "other",
        "D the helix is other: %s" % edge_kind.kind(helix),
    )
    _print(
        not edge_kind.is_line(straight) and edge_kind.curve(straight) is None,
        "D the strict readings say no curve",
    )
    facts = gf.edge_facts(straight)
    _print(
        facts["type"] == "line" and "note" in facts and abs(facts["length_mm"] - 10.0) < 1e-6,
        "D facts of the straight one: %s"
        % {k: facts.get(k) for k in ("type", "length_mm", "direction")},
    )
    both = Part.Compound([straight, helix])
    picked = selectors.select(both, {"type": "line", "parallel": [0.8, 0.6, 0], "count": 1})
    _print(picked == ["Edge1"], "D a selector picks the straight one: %s" % picked)
    _print(selectors.select(both, {"type": "other"}) == ["Edge2"], "D and the helix as other")
    refs = gf.stable_refs(both, "edges")
    _print(
        refs["Edge1"] is not None and selectors.select(both, refs["Edge1"]) == ["Edge1"],
        "D the straight one's ref picks it: %s" % refs["Edge1"],
    )
    doc = App.ActiveDocument
    feature = doc.addObject("Part::Feature", "NoCurves")
    feature.Shape = both
    doc.recompute()
    error, text, data = calls.call("query_geometry", {"of": feature.Name, "element": "edges"})
    _no_curve_error("D query_geometry of edges with no 3D curve", error, text)
    if data is not None:
        _print(
            all("note" in row for row in data["elements"]) and "typed from points" in text,
            "D each row has a note and the answer says so: %s" % text.splitlines()[0],
        )


# -- E. GUI helpers --------------------------------------------------------------------------
def gui_helpers():
    import Part

    from fission180 import blend, measure

    sphere = Part.makeSphere(4)
    face = measure.Entity("face", shape=sphere.Faces[0])
    try:
        points = measure.snap_points(face)
        ok = True
    except Exception as exc:  # (what it did before: TypeError undefined curve type)
        points, ok = exc, False
    _print(ok, "E Measure's snap points of a sphere's face: %s" % (points,))
    pole = [e for e in sphere.Edges if e.Degenerated][0]
    try:
        ok = blend.frame(sphere, pole) is None and not blend.ShapeInfo(sphere).sharp("Edge1")
    except Exception as exc:
        ok = False
        print("edge kinds: frame raised %s" % exc)
    _print(ok, "E the fillet's edge frame of a pole is None (no corner to round)")
    edge = measure.Entity("edge", shape=pole)
    try:
        rows = measure.properties(edge)
        ok = True
    except Exception as exc:
        rows, ok = exc, False
    _print(ok, "E Measure's properties of a pole: %s" % (rows,))


def main():
    calls = _Calls()
    for case in (luca_body, poles, bsplines, unnamed):
        try:
            case(calls)
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
    try:
        gui_helpers()
    except Exception as exc:
        _print(False, "gui_helpers raised %s: %s" % (type(exc).__name__, exc))
    print("edge kinds done %d" % _count[0], flush=True)
