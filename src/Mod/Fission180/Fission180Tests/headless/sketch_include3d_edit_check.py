# SPDX-License-Identifier: LGPL-2.1-or-later
"""Include 3D Geometry, second round (Luca's rule of 2026-12-17: every gap found gets fixed),
in real FreeCAD without a window. Run by
Fission180Tests/unit/test_sketch_include3d_edit_freecad.py. Prints "include3d-edit OK|BAD
<what>" per check and "include3d-edit done <n>" at the end.

The design: a body: Extrude1 (a 40 x 30 block, 10 high) -> Sketch2 on its top face (a
circle) -> Extrude2 (the circle 10 up) -> Chamfer (on an upright edge of the block). Beside
it: a cylinder (radius 4) and an ellipse edge (Part features), a construction point and a
construction axis in the body, and a sketch "Low" on the body's XY plane.

1 The timeline: Sketch2 edited again (Fusion rolls the timeline back to it, so only Extrude1
  exists there). A face of the newest step (the Chamfer, built on Sketch2 through Extrude2)
  that Extrude1 already had: included from Extrude1, at its place; the boss's round face
  (made by Extrude2): refused, with the reason; the body itself: Extrude1's face. The AI
  tool on Sketch2: its selectors see Extrude1 (4 upright edges, not the boss's seam line),
  include_3d links Extrude1. A sketch between Extrude1 and Extrude2 that nothing uses sees
  Extrude1 too: the AI's project takes Extrude1's edges (it took the newest step's).
2 One included curve deleted: a face's edge goes, its other three edges stay (linked one
  by one); a 3D point tied to the deleted edge keeps its place, one tied to another edge
  keeps its tie (new number) and follows the part; one undo step, undone, redone.
3 Break Link: a line, a circle (exactly), an arc, an ellipse edge (a spline through
  points along it, closed) and a corner become the sketch's own 3D curves where they are;
  they no longer follow (the cylinder made wider: the broken circle stays, the included
  ones move); a 3D point tied to a broken edge's end keeps its place and is shared with the
  new curve; one undo step.
4 Work geometry: a construction point and axis off the plane come in at their place (the
  axis across the body, a little past it); moved, they follow; the AI's include_3d takes
  them too (work), an origin axis in the sketch plane as the sketch's reference curve; a
  construction plane is refused; a point made from Sketch2's circle, into Sketch2: refused.
5 3D curves deleted one by one: a line goes, the points no other curve uses go with it, the
  others are renumbered with their ties; the last one deleted takes the object.
6 Saved and opened again: the broken arcs and circles, the point that stands alone, the
  included point and axis are there and still follow.
7 Project's flat curves: one edge of a projected face deleted, the other three stay projected
  (each linked on its own), the constraints on them kept; one broken from its link (Break
  Link): the sketch's own line where it was, the constraint on it moved over, it no longer
  follows; a reference curve of Include 3D Geometry in the plane broken: a construction curve.
"""

import os
import tempfile

import FreeCAD as App
import Part

V = App.Vector
EXACT = 1e-6
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "include3d-edit %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )
    return ok


def _plane(body, role):
    return [f for f in body.Origin.OriginFeatures if f.Role == role][0]


def _sketch(body, name, support):
    sk = body.newObject("Sketcher::SketchObject", name)
    sk.AttachmentSupport = support
    sk.MapMode = "FlatFace"
    return sk


def _zs(shape):
    return [v.Point.z for v in shape.Vertexes]


def _find(items, prefix, test):
    for i, item in enumerate(items, start=1):
        if test(item):
            return "%s%d" % (prefix, i)
    return None


def _global(obj):
    from fission180 import components

    shape = obj.Shape.copy()
    holder = components.container_of(obj)
    if holder is not None:
        shape.transformShape(holder.getGlobalPlacement().toMatrix())
    return shape


def _same_edge(a, b, tol=EXACT):
    if abs(a.Length - b.Length) > tol:
        return False
    for f in (0.0, 0.31, 0.5, 0.77, 1.0):
        p = a.valueAt(a.FirstParameter + (a.LastParameter - a.FirstParameter) * f)
        if b.distToShape(Part.Vertex(p))[0] > tol:
            return False
    return True


class Design:
    def __init__(self):
        self.doc = App.newDocument("Include3DEdit")
        self.doc.UndoMode = 1
        d = self.doc
        body = d.addObject("PartDesign::Body", "Body")
        self.body = body
        base = _sketch(body, "Base", [(_plane(body, "XY_Plane"), "")])
        pts = [V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 30, 0)]
        for i in range(4):
            base.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
        self.e1 = body.newObject("PartDesign::Pad", "Extrude1")
        self.e1.Profile = base
        self.e1.Length = 10
        d.recompute()
        # (the work point and axis before the sketches that include them: what is made
        # after a sketch does not exist where it is)
        self.point = body.newObject("PartDesign::Point", "WorkPoint")
        self.point.MapMode = "Deactivated"
        self.point.Placement = App.Placement(V(10, 40, 12), App.Rotation())
        self.axis = body.newObject("PartDesign::Line", "WorkAxis")
        self.axis.MapMode = "Deactivated"
        self.axis.Placement = App.Placement(V(45, 15, 5), App.Rotation(V(0, 1, 0), 90))
        top = _find(self.e1.Shape.Faces, "Face", lambda f: all(abs(z - 10) < 1e-6 for z in _zs(f)))
        self.sk2 = _sketch(body, "Sketch2", [(self.e1, top)])
        d.recompute()
        local = self.sk2.getGlobalPlacement().inverse().multVec(V(20, 15, 10))
        self.sk2.addGeometry(Part.Circle(V(local.x, local.y, 0), V(0, 0, 1), 5))
        # a sketch between Extrude1 and Extrude2 in the timeline that nothing uses
        self.mid = _sketch(body, "Mid", [(_plane(body, "XZ_Plane"), "")])
        self.e2 = body.newObject("PartDesign::Pad", "Extrude2")
        self.e2.Profile = self.sk2
        self.e2.Length = 10
        d.recompute()
        upright = _find(
            self.e2.Shape.Edges,
            "Edge",
            lambda e: len(e.Vertexes) == 2
            and all(abs(v.Point.x - 40) < 1e-6 and abs(v.Point.y - 30) < 1e-6 for v in e.Vertexes),
        )
        self.chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
        self.chamfer.Base = (self.e2, [upright])
        self.chamfer.Size = 2
        body.Tip = self.chamfer
        self.cyl = d.addObject("Part::Cylinder", "Cyl")
        self.cyl.Radius = 4
        self.cyl.Height = 6
        self.cyl.Placement = App.Placement(V(70, 10, 2), App.Rotation())
        self.ell = d.addObject("Part::Feature", "Ell")
        self.ell.Shape = Part.Ellipse(V(70, 40, 5), 6, 3).toShape()
        # (Low last: what is made after a sketch does not exist where it is)
        self.low = _sketch(body, "Low", [(_plane(body, "XY_Plane"), "")])
        body.Tip = self.chamfer
        d.recompute()


def check_timeline(d):
    from fission180 import sketch_external
    from fission180 import sketch_include3d as inc

    body, step = sketch_external.design_step(d.sk2)
    _print(step is d.e1, "1 Sketch2's place in the timeline shows Extrude1", step and step.Name)
    front = _find(
        d.chamfer.Shape.Faces,
        "Face",
        lambda f: all(abs(v.Point.y) < 1e-6 for v in f.Vertexes) and f.Area > 300,
    )
    count = inc.include(d.sk2, d.chamfer, front)
    obj = inc.curves_of(d.sk2)
    links = inc.links(obj) if obj is not None else []
    _print(
        count == 4 and len(links) == 1 and links[0][1] is d.e1,
        "1 a face of the newest step that Extrude1 had: included from Extrude1",
        (count, [(o.Name, s) for _k, o, s in links]),
    )
    want = d.e1.Shape.getElement(links[0][2]).Edges if links else []
    got = _global(obj).Edges if obj is not None else []
    _print(
        len(got) == 4 and all(any(_same_edge(w, g) for g in got) for w in want),
        "1 ...exactly where the front face is",
    )
    boss = _find(
        d.chamfer.Shape.Faces, "Face", lambda f: f.Surface.__class__.__name__ == "Cylinder"
    )
    try:
        inc.include(d.sk2, d.chamfer, boss)
        refused = None
    except ValueError as exc:
        refused = str(exc)
    _print(
        bool(refused) and "after this sketch in the timeline" in refused,
        "1 the boss's round face (made after Sketch2): refused with the reason",
        refused,
    )
    right = _find(
        d.chamfer.Shape.Faces,
        "Face",
        lambda f: all(abs(v.Point.x) < 1e-6 for v in f.Vertexes),
    )
    count = inc.include(d.sk2, d.body, right)
    links = inc.links(obj)
    _print(
        count == 4 and links[-1][1] is d.e1,
        "1 a face picked on the body: Extrude1's",
        [(o.Name, s) for _k, o, s in links],
    )
    return obj


def check_timeline_ai(d):
    from fission180 import sketch_include3d as inc
    from fission180.ai import headless

    # a fresh sketch on Extrude1's top face, before Extrude2 in the timeline: the same place
    # as Sketch2's (the AI sees the part as it is there)
    answer = headless.call(
        "sketch_project",
        {
            "sketch": d.sk2.Name,
            "kind": "include_3d",
            "edges": {"type": "line", "parallel": [0, 0, 1], "count": 4},
        },
    )
    obj = inc.curves_of(d.sk2)
    links = inc.links(obj) if obj is not None else []
    _print(
        not answer["is_error"] and "4 curves" in answer["text"],
        "1 AI include_3d on Sketch2: 4 upright edges (Extrude1 has no seam line)",
        answer["text"][:300],
    )
    _print(
        all(o is d.e1 for _k, o, _s in links[-4:]),
        "1 ...linked to Extrude1",
        [(o.Name, s) for _k, o, s in links],
    )
    from fission180 import sketch_external

    _body, step = sketch_external.design_step(d.mid)
    _print(
        step is d.e1,
        "1 a sketch between Extrude1 and Extrude2 (unused) sees Extrude1 too",
        step and step.Name,
    )
    before = len(d.mid.ExternalGeo)
    answer = headless.call(
        "sketch_project",
        {
            "sketch": d.mid.Name,
            "kind": "project",
            # (the two bottom edges along X: no new closed area for Extrude2's profile)
            "edges": {
                "type": "line",
                "parallel": [1, 0, 0],
                "at": {"axis": "z", "value": "min"},
                "count": 2,
            },
        },
    )
    refs = [o for o, _subs in d.mid.ExternalGeometry or []]
    _print(
        not answer["is_error"] and len(d.mid.ExternalGeo) > before and refs,
        "1 AI project on it (FreeCAD's projection) works",
        answer["text"][:300],
    )
    _print(
        refs and all(o is d.e1 for o in refs),
        "1 ...from Extrude1, the part as it is there (not the later Chamfer)",
        [o.Name for o in refs],
    )
    d.doc.recompute()
    bad = [o.Name for o in d.doc.Objects if "Invalid" in o.State]
    _print(not bad, "1 the design recomputes cleanly", bad)


def check_delete_one(d):
    from fission180 import sketch3d
    from fission180 import sketch3d_core as core
    from fission180 import sketch_include3d as inc

    sk = d.low
    top = _find(
        d.e1.Shape.Faces, "Face", lambda f: all(abs(z - 10) < 1e-6 for z in _zs(f)) and f.Area > 900
    )
    d.doc.openTransaction("include")
    inc.include(sk, d.e1, top)
    d.doc.commitTransaction()
    obj = inc.curves_of(sk)
    spots = inc.spots(sk)

    def spot(j, which):
        for p, tie in spots:
            parsed = core.parse_include_tie(tie)
            if parsed[1] == 0 and parsed[2] == j and parsed[3] == which:
                return p, tie
        return None

    a, b = spot(1, "m"), spot(2, "m")
    d.doc.openTransaction("lines")
    made, _ = sketch3d.add_line(sk, a[0], (50.0, 50.0, 20.0), a[1], "")
    sketch3d.add_line(sk, b[0], (60.0, 50.0, 20.0), b[1], "")
    d.doc.commitTransaction()
    d.doc.recompute()
    name = inc.name_of(obj, 0, 1)
    gone_edge = obj.Shape.getElement(name).copy()
    undo_count = len(d.doc.UndoNames)
    d.doc.openTransaction("Delete Sketch Curves")
    gone = inc.remove_pieces(sk, obj, {inc.piece_of(obj, name)})
    d.doc.commitTransaction()
    d.doc.recompute()
    links = inc.links(obj)
    _print(gone == 1 and len(obj.Shape.Edges) == 3, "2 one edge of the face deleted, 3 left", gone)
    _print(
        len(links) == 3 and all(s.startswith("Edge") for _k, _o, s in links),
        "2 ...each linked on its own",
        [(o.Name, s) for _k, o, s in links],
    )
    _print(
        not any(_same_edge(gone_edge, e) for e in obj.Shape.Edges),
        "2 ...the deleted one is gone",
    )
    ties = list(made.PointTies)
    pts = sketch3d.resolved_points(made, sk)
    _print(
        ties[0] == "" and all(abs(pts[0][i] - a[0][i]) < EXACT for i in range(3)),
        "2 a 3D point tied to the deleted edge keeps its place, free",
        (ties, pts),
    )
    _print(
        core.is_include_tie(ties[2]) and all(abs(pts[2][i] - b[0][i]) < EXACT for i in range(3)),
        "2 one tied to another edge keeps its tie (new number)",
        (ties, pts),
    )
    _print(len(d.doc.UndoNames) == undo_count + 1, "2 one undo step", d.doc.UndoNames[:3])
    d.doc.undo()
    d.doc.recompute()
    _print(
        len(obj.Shape.Edges) == 4 and len(inc.links(obj)) == 1,
        "2 undone: the face's 4 edges, one link",
        (len(obj.Shape.Edges), [(o.Name, s) for _k, o, s in inc.links(obj)]),
    )
    _print(
        all(core.is_include_tie(t) for t in list(made.PointTies)[0::2]),
        "2 ...and both ties",
        list(made.PointTies),
    )
    d.doc.redo()
    d.doc.recompute()
    _print(len(obj.Shape.Edges) == 3, "2 redone: 3 edges", len(obj.Shape.Edges))
    d.e1.Length = 14
    d.doc.recompute()
    pts = sketch3d.resolved_points(made, sk)
    _print(
        abs(pts[2][2] - 14) < EXACT and abs(pts[0][2] - 10) < EXACT,
        "2 the part made taller: the still tied point follows, the free one stays",
        pts,
    )
    d.e1.Length = 10
    d.doc.recompute()
    # with the sketch open the design does not recompute as a whole: the part and its
    # included curves change, and follow_sketch (the open sketch's refresh) rebuilds the 3D
    # curves tied to included points
    d.e1.Length = 12
    d.e1.recompute()
    obj.recompute()
    moved = sketch3d.follow_sketch(sk)
    zs = sorted(round(v.Point.z, 6) for e in made.Shape.Edges for v in e.Vertexes)
    _print(
        moved and 12.0 in zs,
        "2 follow_sketch: the 3D line tied to an included point follows it while sketching",
        (moved, zs),
    )
    d.e1.Length = 10
    d.doc.recompute()
    return obj, made


def check_break(d, obj, made):
    from fission180 import sketch3d
    from fission180 import sketch3d_core as core
    from fission180 import sketch_include3d as inc

    sk = d.low
    side = _find(d.cyl.Shape.Faces, "Face", lambda f: f.Surface.__class__.__name__ == "Cylinder")
    inc.include(sk, d.cyl, side)  # two circles
    inc.include(sk, d.ell, "Edge1")  # an ellipse
    corner = _find(
        d.e1.Shape.Vertexes,
        "Vertex",
        lambda v: (v.Point - V(40, 30, 10)).Length < 1e-6,
    )
    inc.include(sk, d.e1, corner)
    links = inc.links(obj)
    k_cyl = [k for k, o, _s in links if o is d.cyl][0]
    k_ell = [k for k, o, _s in links if o is d.ell][0]
    k_corner = [k for k, o, s in links if o is d.e1 and s.startswith("Vertex")][0]
    k_line = 0  # the first of the face's edges left
    before = {
        "line": inc._built_pieces(obj)[k_line][0].copy(),
        "circle": inc._built_pieces(obj)[k_cyl][1].copy(),
        "ellipse": inc._built_pieces(obj)[k_ell][0].copy(),
    }
    # a 3D point tied to the end of the line that is broken
    line_end = [
        (p, t)
        for p, t in inc.spots(sk)
        if core.parse_include_tie(t)[1] == k_line and core.parse_include_tie(t)[3] == "e"
    ][0]
    sketch3d.add_line(sk, line_end[0], (0.0, 60.0, 30.0), line_end[1], "")
    d.doc.recompute()
    lines_before = len(made.Lines) // 2
    count = len(d.doc.UndoNames)
    d.doc.openTransaction("Break Link")
    n = inc.break_links(sk, obj, {(k_line, 0), (k_cyl, 1), (k_ell, 0), (k_corner, 0)})
    d.doc.commitTransaction()
    d.doc.recompute()
    _print(n == 4, "3 Break Link made 4 curves", n)
    _print(len(d.doc.UndoNames) == count + 1, "3 one undo step")
    edges = _global(made).Edges
    _print(
        any(_same_edge(before["line"], e) for e in edges),
        "3 the line is the sketch's own line, where it was",
    )
    circles = [e for e in edges if e.Curve.__class__.__name__ == "Circle"]
    _print(
        any(_same_edge(before["circle"], e) for e in circles),
        "3 the circle is an exact circle, where it was",
        [round(e.Length, 6) for e in circles],
    )
    splines = [e for e in edges if e.Curve.__class__.__name__ == "BSplineCurve"]
    near = [
        max(before["ellipse"].distToShape(Part.Vertex(s.valueAt(t)))[0] for t in _params(s, 40))
        for s in splines
        if s.isClosed()
    ]
    _print(
        near and min(near) < 1e-4,
        "3 the ellipse: a closed spline within a ten-thousandth of a mm of it",
        near,
    )
    lone = list(getattr(made, sketch3d.LONE, []) or [])
    pts = sketch3d.resolved_points(made, sk)
    _print(
        len(lone) == 1 and (V(*pts[lone[0]]) - V(40, 30, 10)).Length < EXACT,
        "3 the corner is a 3D point that stands alone",
        lone,
    )
    left = inc.links(obj)
    _print(
        all(o is not d.ell for _k, o, _s in left)
        and sum(1 for _k, o, _s in left if o is d.cyl) == 1,
        "3 the broken curves are no longer included (the cylinder's other circle is)",
        [(o.Name, s) for _k, o, s in left],
    )
    shared = sketch3d.resolved_points(made, sk)
    end_point = line_end[0]
    hits = [i for i, p in enumerate(shared) if (V(*p) - V(*end_point)).Length < EXACT]
    _print(
        len(hits) == 1,
        "3 the 3D line's point at the broken line's end is shared with the new line",
        hits,
    )
    _print(
        len(made.Lines) // 2 == lines_before + 1,
        "3 one more 3D line: the broken one",
        list(made.Lines),
    )
    d.cyl.Radius = 6
    d.doc.recompute()
    edges = _global(made).Edges
    circles = [e for e in edges if e.Curve.__class__.__name__ == "Circle"]
    included = [e for e in _global(obj).Edges if e.Curve.__class__.__name__ == "Circle"]
    _print(
        circles and all(abs(e.Curve.Radius - 4) < EXACT for e in circles),
        "3 the cylinder made wider: the broken circle stays (no link)",
        [e.Curve.Radius for e in circles],
    )
    _print(
        included and all(abs(e.Curve.Radius - 6) < EXACT for e in included),
        "3 ...the still included circle follows",
        [e.Curve.Radius for e in included],
    )
    d.cyl.Radius = 4
    d.doc.recompute()


def _params(edge, n):
    return [
        edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) * i / n for i in range(n)
    ]


def check_work(d):
    from fission180 import sketch_include3d as inc

    sk = d.low
    _print(inc.leaves_plane(sk, d.point, "") is True, "4 the construction point leaves the plane")
    count = inc.include(sk, d.point, "")
    count += inc.include(sk, d.axis, "Edge1")  # (a sub-element name given: the whole axis)
    obj = inc.curves_of(sk)
    links = inc.links(obj)
    _print(
        count == 2 and (d.point, "") in [(o, s) for _k, o, s in links],
        "4 point and axis included whole",
        [(o.Name, s) for _k, o, s in links],
    )
    shape = _global(obj)
    _print(
        any((v.Point - V(10, 40, 12)).Length < EXACT for v in shape.Vertexes),
        "4 the point at its place",
    )
    axis = [
        e
        for e in shape.Edges
        if e.Curve.__class__.__name__ == "Line"
        and all(abs(v.Point.y - 15) < EXACT and abs(v.Point.z - 5) < EXACT for v in e.Vertexes)
    ]
    xs = sorted(v.Point.x for v in axis[0].Vertexes) if axis else []
    # the body's box along X: 0..40 -> 10% more each way
    _print(
        xs and abs(xs[0] + 4) < EXACT and abs(xs[1] - 44) < EXACT,
        "4 the axis: a line across the body, a tenth past each end",
        xs,
    )
    d.point.Placement = App.Placement(V(12, 44, 15), App.Rotation())
    d.axis.Placement = App.Placement(V(45, 20, 8), App.Rotation(V(0, 1, 0), 90))
    d.doc.recompute()
    shape = _global(obj)
    _print(
        any((v.Point - V(12, 44, 15)).Length < EXACT for v in shape.Vertexes),
        "4 the point moved: the included point follows",
    )
    _print(
        any(
            all(abs(v.Point.y - 20) < EXACT and abs(v.Point.z - 8) < EXACT for v in e.Vertexes)
            for e in shape.Edges
        ),
        "4 the axis moved: the included line follows",
    )
    from fission180.ai import headless

    answer = headless.call(
        "sketch_project",
        {"sketch": d.sk2.Name, "kind": "include_3d", "work": [d.point.Name, "X_Axis"]},
    )
    links = [(o, s) for _k, o, s in inc.links(inc.curves_of(d.sk2))]
    _print(
        not answer["is_error"] and (d.point, "") in links,
        "4 AI include_3d work: the construction point comes in whole",
        answer["text"][:300],
    )
    x_axis = d.doc.getObject("X_Axis")
    flat = [o for o, subs in d.sk2.ExternalGeometry or [] if o is x_axis]
    _print(
        x_axis is not None and (x_axis, "") in links and not flat,
        "4 ...the origin's X axis too (off Sketch2's plane, 10 up: a 3D line)",
        [(o.Name, s) for o, s in links],
    )
    answer = headless.call(
        "sketch_project", {"sketch": d.low.Name, "kind": "include_3d", "work": ["Y_Axis"]}
    )
    y_axis = d.doc.getObject("Y_Axis")
    flat = [o for o, subs in d.low.ExternalGeometry or [] if o is y_axis]
    _print(
        not answer["is_error"] and flat,
        "4 ...the Y axis in Low's plane: the sketch's own reference curve",
        answer["text"][:300],
    )
    plane = d.body.newObject("PartDesign::Plane", "WorkPlane")
    plane.MapMode = "Deactivated"
    d.doc.recompute()
    try:
        inc.include(sk, plane, "")
        refused = None
    except ValueError as exc:
        refused = str(exc)
    _print(bool(refused) and "planes" in refused, "4 a construction plane: refused", refused)
    late = d.body.newObject("PartDesign::Point", "LatePoint")
    late.AttachmentSupport = [(d.sk2, "Edge1")]
    late.MapMode = "CenterOfCurvature"
    d.doc.recompute()
    try:
        inc.include(d.sk2, late, "")
        refused = None
    except ValueError as exc:
        refused = str(exc)
    _print(
        bool(refused) and "after this sketch" in refused,
        "4 a point built on Sketch2's circle, included into Sketch2: refused",
        refused,
    )


def check_delete_3d(d, made):
    from fission180 import sketch3d

    sk = d.low
    lines = len(made.Lines) // 2
    points = len(made.Points)
    owner = sketch3d.owner_of_edge(made, sk, 1)
    gone = sketch3d.remove_curves(made, [owner])
    _print(gone == 1 and len(made.Lines) // 2 == lines - 1, "5 one 3D line deleted", gone)
    _print(len(made.Points) < points, "5 its points no other curve uses went too", len(made.Points))
    used = set(made.Lines)
    for text in list(made.Splines) + list(getattr(made, sketch3d.ARCS, [])):
        from fission180 import sketch3d_core as core

        used.update(core.parse_spline(text))
    used.update(getattr(made, sketch3d.LONE, []))
    _print(
        used == set(range(len(made.Points))) and len(made.PointTies) == len(made.Points),
        "5 the others renumbered: every point used, a tie per point",
    )
    d.doc.recompute()
    _print("Invalid" not in made.State, "5 the 3D curves recompute", made.State)


def _ext_curves(sk):
    return list(sk.ExternalGeo)[2:]


def _ends(geo):
    return sorted((round(p.x, 6), round(p.y, 6)) for p in (geo.StartPoint, geo.EndPoint))


def check_projected(d):
    """7: Project's flat curves: one deleted, one broken from its link (Fusion), the face's
    other edges staying projected; Include 3D Geometry's reference curves in the plane: a
    broken one is a construction curve."""
    import Sketcher

    from fission180 import sketch_external

    sk = _sketch(d.body, "Proj", [(_plane(d.body, "XY_Plane"), "")])
    d.doc.recompute()
    top = _find(
        d.e1.Shape.Faces, "Face", lambda f: all(abs(z - 10) < 1e-6 for z in _zs(f)) and f.Area > 900
    )
    sk.addExternal(d.e1.Name, top, True, False)  # (what Project does: defining curves)
    line = sk.addGeometry(Part.LineSegment(V(-10, -10, 0), V(5, 5, 0)))
    d.doc.recompute()
    ext = _ext_curves(sk)
    at = {tuple(_ends(g)): j for j, g in enumerate(ext)}
    front = at[((0.0, 0.0), (40.0, 0.0))]
    right = at[((40.0, 0.0), (40.0, 30.0))]
    back = at[((0.0, 30.0), (40.0, 30.0))]
    # the line's end on the back edge's left end; its start on the right edge
    sk.addConstraint(Sketcher.Constraint("PointOnObject", line, 1, -(right + 3)))
    sk.addConstraint(
        Sketcher.Constraint(
            "Coincident",
            line,
            2,
            -(back + 3),
            1 if (ext[back].StartPoint - V(0, 30, 0)).Length < 1e-6 else 2,
        )
    )
    d.doc.recompute()
    _print(sk.solve() == 0, "7 a line tied to two projected edges solves")
    count = len(d.doc.UndoNames)
    d.doc.openTransaction("Delete Projected Curves")
    gone, _made = sketch_external.take_curves(sk, [front])
    d.doc.commitTransaction()
    d.doc.recompute()
    ext = _ext_curves(sk)
    _print(
        gone == 1 and len(ext) == 3,
        "7 one projected edge of a face deleted: the other 3 stay projected",
        (gone, [_ends(g) for g in ext]),
    )
    _print(
        ((0.0, 0.0), (40.0, 0.0)) not in [tuple(_ends(g)) for g in ext],
        "7 ...the deleted one is gone",
    )
    links = [(o.Name, s) for o, subs in sk.ExternalGeometry for s in subs]
    _print(
        len(links) == 3 and all(s.startswith("Edge") for _o, s in links),
        "7 ...each linked on its own",
        links,
    )
    kinds = sorted(c.Type for c in sk.Constraints)
    _print(kinds == ["Coincident", "PointOnObject"], "7 ...the constraints on them kept", kinds)
    sk.solve()
    p1, p2 = sk.getPoint(line, 1), sk.getPoint(line, 2)
    _print(
        abs(p1.x - 40) < 1e-6 and (p2 - V(0, 30, 0)).Length < 1e-6,
        "7 ...and still hold the line on the right edge and the back corner",
        (p1, p2),
    )
    _print(len(d.doc.UndoNames) == count + 1, "7 one undo step")
    d.doc.undo()
    d.doc.recompute()
    _print(len(_ext_curves(sk)) == 4, "7 undone: the face's 4 edges", len(_ext_curves(sk)))
    d.doc.redo()
    d.doc.recompute()
    ext = _ext_curves(sk)
    at = {tuple(_ends(g)): j for j, g in enumerate(ext)}
    right = at[((40.0, 0.0), (40.0, 30.0))]
    before = len(sk.Geometry)
    d.doc.openTransaction("Break Link")
    _gone, made = sketch_external.take_curves(sk, [right], keep_as_own=True)
    d.doc.commitTransaction()
    d.doc.recompute()
    own = sk.Geometry[made[0]] if made else None
    _print(
        len(made) == 1
        and len(sk.Geometry) == before + 1
        and _ends(own) == [(40.0, 0.0), (40.0, 30.0)],
        "7 Break Link: the right edge is the sketch's own line, where it was",
        made,
    )
    _print(own is not None and not sk.getConstruction(made[0]), "7 ...a profile curve (it was)")
    _print(len(_ext_curves(sk)) == 2, "7 ...no longer projected (2 left)", len(_ext_curves(sk)))
    on = [c for c in sk.Constraints if c.Type == "PointOnObject"]
    _print(
        on and on[0].Second == made[0],
        "7 ...the line's point stays on it (the constraint moved to the new line)",
        [(c.Type, c.First, c.Second) for c in sk.Constraints],
    )
    d.e1.Length = 12
    d.doc.recompute()
    _print(
        _ends(sk.Geometry[made[0]]) == [(40.0, 0.0), (40.0, 30.0)] and sk.solve() == 0,
        "7 ...the part changed: it stays (no link) and the sketch solves",
    )
    d.e1.Length = 10
    d.doc.recompute()
    # Include 3D Geometry in the plane: reference curves; broken: construction
    bottom = _find(
        d.e1.Shape.Edges,
        "Edge",
        lambda e: all(abs(v.Point.z) < 1e-6 and abs(v.Point.x) < 1e-6 for v in e.Vertexes),
    )
    sk.addExternal(d.e1.Name, bottom, False, False)
    d.doc.recompute()
    index = len(_ext_curves(sk)) - 1
    _gone, made = sketch_external.take_curves(sk, [index], keep_as_own=True)
    d.doc.recompute()
    _print(
        len(made) == 1 and sk.getConstruction(made[0]),
        "7 a reference curve (Include 3D Geometry in the plane) broken: a construction curve",
    )


def check_reopen(d):
    from fission180 import sketch3d
    from fission180 import sketch_include3d as inc

    names = (d.low.Name, inc.curves_of(d.low).Name, sketch3d.curves_of(d.low).Name)
    arcs = list(getattr(sketch3d.curves_of(d.low), sketch3d.ARCS, []))
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-include3d-edit-"), "edit.FCStd")
    d.doc.saveAs(path)
    App.closeDocument(d.doc.Name)
    doc = App.openDocument(path)
    sk, obj, made = (doc.getObject(n) for n in names)
    _print(
        made is not None and list(getattr(made, sketch3d.ARCS, [])) == arcs,
        "6 reopened: the broken circle is there",
        made and list(getattr(made, sketch3d.ARCS, [])),
    )
    doc.recompute()
    edges = made.Shape.Edges if made is not None else []
    _print(
        any(e.Curve.__class__.__name__ == "Circle" for e in edges) and "Invalid" not in made.State,
        "6 ...drawn as a circle",
    )
    _print(len(getattr(made, sketch3d.LONE, [])) == 1, "6 the point that stands alone too")
    point = doc.getObject("WorkPoint")
    point.Placement = App.Placement(V(5, 45, 18), App.Rotation())
    doc.recompute()
    _print(
        any((v.Point - V(5, 45, 18)).Length < EXACT for v in _global(obj).Vertexes),
        "6 the included construction point still follows",
    )
    App.closeDocument(doc.Name)


def _section(check, *args):
    """One part of the checks; one that cannot run to its end says so and the next runs."""
    try:
        return check(*args)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "%s ran to the end" % check.__name__, exc)
        return None


def main():
    try:
        d = Design()
    except Exception as exc:
        _print(False, "the design was made", exc)
        print("include3d-edit done %d" % _count[0], flush=True)
        return
    _section(check_timeline, d)
    _section(check_timeline_ai, d)
    found = _section(check_delete_one, d)
    obj, made = found if found else (None, None)
    if obj is not None:
        _section(check_break, d, obj, made)
    _section(check_work, d)
    _section(check_projected, d)
    if made is not None:
        _section(check_delete_3d, d, made)
        _section(check_reopen, d)
    print("include3d-edit done %d" % _count[0], flush=True)
