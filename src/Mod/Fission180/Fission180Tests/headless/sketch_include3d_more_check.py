# SPDX-License-Identifier: LGPL-2.1-or-later
"""Include 3D Geometry and the sketch's other kept curves, third round (2026-12-18), in real
FreeCAD without a window. Run by Fission180Tests/unit/test_sketch_include3d_more_freecad.py.
Prints "include3d-more OK|BAD <what>" per check and "include3d-more done <n>" at the end.

The design, in timeline order: Body: Extrude1 (a 40 x 30 block, 10 high); a body Early
(PadC, a 20 x 20 block at x 60) with a construction axis EarlyAxis beside it; a body Moved
(PadD); a construction axis WorkAxis beside the block; Sketch2 on the block's top (a
circle) -- the sketch these checks edit; then, made after it: a construction point
LatePoint, Extrude2 (Sketch2's circle 10 up), a body Later (PadB), a Chamfer on Early, a
component Comp with a body Inner in it, a component Wrap made from the body Moved, and a
sketch LateSketch.

1 The design at Sketch2's place (Fusion rolls the whole timeline back to a sketch edited
  from it): every body shows the step it had there (Early: PadC, not the later Chamfer;
  Later and Inner: nothing yet); what was made after it (Comp, LatePoint, LateSketch) goes
  away while the sketch is open, Wrap stays (the body in it was there before). Picks match:
  a face of Early's Chamfer that PadC had comes from PadC, a body made later is refused
  with the reason, so is a later construction point; the AI's include_3d on Early takes
  PadC's edges, on Later says nothing solid exists there yet.
2 Project to Surface and Isoparametric curves deleted one at a time: the others stay and
  follow; a curve Along Vector cut in two loses one piece; other settings bring every curve
  back; the last one deleted takes the object; Break Link makes one the sketch's own 3D
  curve where it is; one undo step each; saved and opened again they stay out.
3 The AI: get_sketch lists projected curves and kept curves; sketch_delete deletes one of
  each; sketch_break_link makes a projected curve the sketch's own line and a kept curve its
  own 3D curve; wrong names and indexes are refused with the reason.
4 An included axis is drawn across its body as it is at the sketch, and follows it: the block
  made taller (the sketch's own body) and Early made taller (another body: nothing else ties
  the curves to it) lengthen the included axes; Extrude2, made after the sketch, does not.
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
        "include3d-more %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail),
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


def _rect(sk, x0, y0, x1, y1):
    pts = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))


def _block(doc, name, rect, height, pad_name):
    body = doc.addObject("PartDesign::Body", name)
    base = _sketch(body, "Base" + name, [(_plane(body, "XY_Plane"), "")])
    _rect(base, *rect)
    pad = body.newObject("PartDesign::Pad", pad_name)
    pad.Profile = base
    pad.Length = height
    doc.recompute()
    return body, pad


def _find(items, prefix, test):
    for i, item in enumerate(items, start=1):
        if test(item):
            return "%s%d" % (prefix, i)
    return None


def _zs(shape):
    return [v.Point.z for v in shape.Vertexes]


def _axis_line(body, name, x, y):
    line = body.newObject("PartDesign::Line", name)
    line.MapMode = "Deactivated"
    line.Placement = App.Placement(V(x, y, 0), App.Rotation())  # (its z axis: upright)
    return line


class Design:
    def __init__(self):
        self.doc = App.newDocument("Include3DMore")
        self.doc.UndoMode = 1
        d = self.doc
        self.body, self.e1 = _block(d, "Body", (0, 0, 40, 30), 10, "Extrude1")
        self.early, self.padc = _block(d, "Early", (60, 0, 80, 20), 10, "PadC")
        self.early_axis = _axis_line(self.early, "EarlyAxis", 85, 10)
        self.early.Tip = self.padc
        self.moved, self.padd = _block(d, "Moved", (0, 50, 10, 60), 5, "PadD")
        self.target, self.padt = _block(d, "Target", (0, 80, 20, 100), 10, "PadT")
        self.tool, self.padtool = _block(d, "Tool", (10, 90, 30, 110), 10, "PadTool")
        # a body with nothing solid before Sketch2 (its pad comes after): its axis
        self.empty = d.addObject("PartDesign::Body", "Empty")
        self.empty_axis = _axis_line(self.empty, "EmptyAxis", 130, 10)
        self.work_axis = _axis_line(self.body, "WorkAxis", 45, 15)
        self.body.Tip = self.e1
        d.recompute()
        top = _find(self.e1.Shape.Faces, "Face", lambda f: all(abs(z - 10) < 1e-6 for z in _zs(f)))
        self.sk = _sketch(self.body, "Sketch2", [(self.e1, top)])
        d.recompute()
        local = self.sk.getGlobalPlacement().inverse().multVec(V(20, 15, 10))
        self.sk.addGeometry(Part.Circle(V(local.x, local.y, 0), V(0, 0, 1), 5))
        d.recompute()
        # -- made after Sketch2 --
        self.late_point = self.body.newObject("PartDesign::Point", "LatePoint")
        self.late_point.MapMode = "Deactivated"
        self.late_point.Placement = App.Placement(V(10, 40, 15), App.Rotation())
        self.e2 = self.body.newObject("PartDesign::Pad", "Extrude2")
        self.e2.Profile = self.sk
        self.e2.Length = 10
        self.body.Tip = self.e2
        d.recompute()
        self.later, self.padb = _block(d, "Later", (100, 0, 120, 20), 10, "PadB")
        base = _sketch(self.empty, "BaseEmpty", [(_plane(self.empty, "XY_Plane"), "")])
        _rect(base, 125, 5, 135, 15)
        self.pade = self.empty.newObject("PartDesign::Pad", "PadE")
        self.pade.Profile = base
        self.pade.Length = 10
        # (a bottom edge: FreeCAD 1.1.4 loses the name of an upright edge when the pad's
        # length changes, and check_axes makes PadC taller)
        back = _find(
            self.padc.Shape.Edges,
            "Edge",
            lambda e: all(abs(v.Point.z) < 1e-6 and abs(v.Point.y - 20) < 1e-6 for v in e.Vertexes),
        )
        self.chamfer = self.early.newObject("PartDesign::Chamfer", "Chamfer")
        self.chamfer.Base = (self.padc, [back])
        self.chamfer.Size = 2
        self.early.Tip = self.chamfer
        d.recompute()
        self.comp = d.addObject("App::Part", "Comp")
        self.inner, self.inner_pad = _block(d, "Inner", (0, -40, 10, -30), 5, "InnerPad")
        self.comp.addObject(self.inner)
        self.wrap = d.addObject("App::Part", "Wrap")
        self.wrap.addObject(self.moved)
        self.late_sketch = d.addObject("Sketcher::SketchObject", "LateSketch")
        self.late_sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(5, 5, 0)))
        from fission180 import combine

        # a Combine made after Sketch2 uses the body Tool up (hidden): at Sketch2 it is there
        self.combine = combine.build({"target": self.target, "tools": [self.tool]})
        d.recompute()


# -- 1 the design at the sketch's place ------------------------------------------------------
def check_rollback(d):
    from fission180 import sketch_external as ext

    place = ext.Place(d.sk)
    _print(place.at is not None, "1 Sketch2 is in the timeline", place.index)
    for obj in (d.late_point, d.e2, d.padb, d.chamfer, d.comp, d.inner_pad, d.wrap, d.late_sketch):
        _print(ext.later(d.sk, obj), "1 %s comes after Sketch2" % obj.Name, place.index)
    _print(ext.later(d.sk, d.combine), "1 the Combine comes after Sketch2", place.index)
    _print(ext.freed(d.sk, d.tool), "1 the body Tool, used up by it, is there at Sketch2")
    _print(not ext.freed(d.sk, d.early), "1 ...Early is not used up")
    for obj in (d.e1, d.padc, d.padd, d.padt, d.padtool, d.work_axis, d.early_axis):
        _print(not ext.later(d.sk, obj), "1 %s comes before Sketch2" % obj.Name, place.index)
    checks = [
        (d.body, d.e1),
        (d.early, d.padc),
        (d.moved, d.padd),
        (d.later, None),
        (d.inner, None),
        (d.target, d.padt),
        (d.tool, d.padtool),
        (d.empty, None),
    ]
    for body, want in checks:
        _b, step = ext.design_step(d.sk, body)
        _print(
            step is want,
            "1 %s at Sketch2's place: %s" % (body.Name, want.Name if want else "nothing yet"),
            step and step.Name,
        )
    # what the screen does (headless: "drawn" is what a window would show; the GUI scenario
    # sketch3d_include_more sees it for real)
    drawn = {
        o.Name
        for o in (
            d.e2,
            d.chamfer,
            d.padd,
            d.padb,
            d.inner_pad,
            d.late_point,
            d.late_sketch,
            d.comp,
            d.wrap,
            d.combine,
        )
    }
    saved = ext._drawn, ext._body_shown
    ext._drawn = lambda o: getattr(o, "Name", "") in drawn
    ext._body_shown = lambda b: b is not d.tool  # (the Combine hid it)
    try:
        show, hide = ext.rolled_away(d.sk, skip=d.body)
    finally:
        ext._drawn, ext._body_shown = saved
    shown = {o.Name for o in show}
    hidden = {o.Name for o in hide}
    _print(
        shown == {"PadC", "PadT", "Tool", "PadTool"},
        "1 shown while it is open: Early's PadC, Target's PadT, the body Tool (used up later)",
        (shown, hidden),
    )
    want = {"Chamfer", "PadB", "InnerPad", "LatePoint", "LateSketch", "Comp", d.combine.Name}
    _print(want <= hidden, "1 hidden while it is open: what was made after it", (want - hidden))
    keep = {"Wrap", "PadD", "Sketch2", "Extrude1", "Extrude2"}
    _print(
        not (keep & hidden),
        "1 not hidden: Wrap (Moved was there), Moved, the sketch, its own body (show_design_at)",
        keep & hidden,
    )


def check_rollback_picks(d):
    from fission180 import sketch_external as ext
    from fission180 import sketch_include3d as inc

    front = _find(
        d.chamfer.Shape.Faces,
        "Face",
        lambda f: all(abs(v.Point.y) < 1e-6 for v in f.Vertexes) and f.Area > 150,
    )
    obj, sub = ext.at_sketch(d.sk, d.chamfer, front)
    _print(obj is d.padc, "1 a face of Early's Chamfer that PadC had: PadC's", (obj.Name, sub))
    obj, sub = ext.at_sketch(d.sk, d.early, front)
    _print(obj is d.padc, "1 ...picked on the body Early: PadC's too", (obj.Name, sub))
    cut = _find(
        d.chamfer.Shape.Faces,
        "Face",
        lambda f: abs(f.normalAt(0, 0).y) > 0.5 and abs(f.normalAt(0, 0).z) > 0.5,
    )
    try:
        ext.at_sketch(d.sk, d.chamfer, cut)
        refused = None
    except ext.NotYet as exc:
        refused = str(exc)
    _print(bool(refused), "1 the Chamfer's own face: refused (not there yet)", refused)
    for target, sub in ((d.padb, "Edge1"), (d.later, "Edge1"), (d.inner_pad, "Edge1")):
        try:
            inc.include(d.sk, target, sub)
            refused = None
        except ValueError as exc:
            refused = str(exc)
        _print(
            bool(refused) and "where" in refused,
            "1 %s (made after Sketch2): refused with the reason" % target.Name,
            refused,
        )
    try:
        inc.include(d.sk, d.late_point, "")
        refused = None
    except ValueError as exc:
        refused = str(exc)
    _print(
        bool(refused) and "after this sketch" in refused,
        "1 LatePoint (made after Sketch2): refused",
        refused,
    )
    d.doc.openTransaction("include")
    count = inc.include(d.sk, d.chamfer, front)
    d.doc.commitTransaction()
    found = inc.curves_of(d.sk)
    links = inc.links(found)
    _print(
        count == 4 and links and links[-1][1] is d.padc,
        "1 included from PadC",
        (count, [(o.Name, s) for _k, o, s in links]),
    )


def check_rollback_ai(d):
    from fission180 import sketch_include3d as inc
    from fission180.ai import headless

    answer = headless.call(
        "sketch_project",
        {
            "sketch": d.sk.Name,
            "kind": "include_3d",
            "of": d.early.Name,
            "edges": {"type": "line", "parallel": [0, 0, 1], "count": 4},
        },
    )
    links = inc.links(inc.curves_of(d.sk))
    _print(
        not answer["is_error"] and all(o is d.padc for _k, o, _s in links[-4:]),
        "1 AI include_3d of Early's 4 upright edges: PadC's (no chamfer there yet)",
        answer["text"][:300],
    )
    answer = headless.call(
        "sketch_project",
        {
            "sketch": d.sk.Name,
            "kind": "include_3d",
            "of": d.later.Name,
            "edges": {"type": "line", "parallel": [0, 0, 1], "count": 4},
        },
    )
    _print(
        answer["is_error"] and "exists yet" in answer["text"],
        "1 AI include_3d of Later (made after Sketch2): nothing solid there yet",
        answer["text"][:300],
    )
    answer = headless.call(
        "sketch_project",
        {"sketch": d.sk.Name, "kind": "include_3d", "work": [d.late_point.Name]},
    )
    _print(
        answer["is_error"] and "after" in answer["text"],
        "1 AI include_3d of LatePoint: refused",
        answer["text"][:300],
    )


# -- 2 Project to Surface and Isoparametric, one curve at a time ------------------------------
def _ys(shape):
    return sorted(round(e.BoundBox.Center.y, 4) for e in shape.Edges)


def check_surface(d):
    from fission180 import sketch3d, sketch_project, sketch_surface_curves as ssc
    from fission180 import surface_iso

    doc = d.doc
    above = doc.addObject("Sketcher::SketchObject", "Above")
    above.Placement = App.Placement(V(0, 0, 40), App.Rotation())
    above.addGeometry(Part.LineSegment(V(5, 5, 0), V(35, 5, 0)))
    above.addGeometry(Part.LineSegment(V(5, 25, 0), V(35, 25, 0)))
    above.addGeometry(Part.LineSegment(V(5, 15, 0), V(15, 15, 0)))
    doc.recompute()
    d.above = above
    top = _find(d.e1.Shape.Faces, "Face", lambda f: all(abs(z - 10) < 1e-6 for z in _zs(f)))
    doc.openTransaction("Project to Surface")
    obj = sketch_project.make(above, [(d.e1, [top])], [(above, ["Edge1", "Edge2", "Edge3"])])
    doc.commitTransaction()
    _print(len(obj.Shape.Edges) == 3, "2 Project to Surface: 3 curves", len(obj.Shape.Edges))
    second = [i for i, e in enumerate(obj.Shape.SubShapes) if abs(e.BoundBox.Center.y - 25) < 1e-3]
    doc.openTransaction("Delete Sketch Curves")
    gone = ssc.remove(above, obj, second)
    doc.commitTransaction()
    doc.recompute()
    _print(
        gone == 1 and _ys(obj.Shape) == [5.0, 15.0],
        "2 one deleted: the other two stay",
        (gone, _ys(obj.Shape)),
    )
    names = [s for _o, subs in obj.Curves for s in subs]
    _print(len(names) == 2, "2 ...its sketch curve left the list (no gap)", obj.Curves)
    doc.undo()
    doc.recompute()
    _print(_ys(obj.Shape) == [5.0, 15.0, 25.0], "2 undone: all three", _ys(obj.Shape))
    doc.redo()
    doc.recompute()
    _print(_ys(obj.Shape) == [5.0, 15.0], "2 redone: two", _ys(obj.Shape))
    doc.openTransaction("move")
    above.moveGeometry(0, 1, V(5, 8, 0))
    above.moveGeometry(0, 2, V(35, 8, 0))
    doc.commitTransaction()
    doc.recompute()
    _print(
        _ys(obj.Shape) == [8.0, 15.0] and all(abs(z - 10) < 1e-6 for z in _zs(obj.Shape)),
        "2 the others still follow their sketch curves (one moved)",
        (_ys(obj.Shape), _zs(obj.Shape)),
    )
    # Break Link: the curve at y 15 becomes the sketch's own 3D curve, where it is
    at = [i for i, e in enumerate(obj.Shape.SubShapes) if abs(e.BoundBox.Center.y - 15) < 1e-3]
    piece = obj.Shape.SubShapes[at[0]].copy()
    doc.openTransaction("Break Link")
    made = ssc.break_links(above, obj, at)
    doc.commitTransaction()
    doc.recompute()
    cur = sketch3d.curves_of(above)
    edges = [e for e, _owner in sketch3d.built(cur, above)] if cur is not None else []
    _print(
        made == 1 and _ys(obj.Shape) == [8.0],
        "2 Break Link: one became the sketch's own, one stays projected",
        (made, _ys(obj.Shape)),
    )
    _print(
        len(edges) == 1
        and edges[0].distToShape(piece)[0] < 1e-3
        and abs(edges[0].Length - piece.Length) < 1e-3,
        "2 ...a 3D curve where it was",
        [(e.Length, e.BoundBox) for e in edges],
    )
    # Along Vector over a hole: one line lands in two pieces
    holey = doc.addObject("Part::Feature", "Holey")
    box = Part.makeBox(40, 30, 10, V(0, 70, 0))
    holey.Shape = box.cut(Part.makeCylinder(5, 10, V(20, 85, 0)))
    above.addGeometry(Part.LineSegment(V(2, 85, 0), V(38, 85, 0)))
    doc.recompute()
    face = _find(holey.Shape.Faces, "Face", lambda f: all(abs(z - 10) < 1e-6 for z in _zs(f)))
    line = sketch_project.sketch_edge_name(above, len(above.Geometry) - 1)
    along = sketch_project.make(
        above, [(holey, [face])], [(above, [line])], sketch_project.TYPES[1], V(0, 0, -1)
    )
    _print(
        len(along.Shape.Edges) == 2,
        "2 Along Vector over the hole: two pieces",
        len(along.Shape.Edges),
    )
    doc.openTransaction("Delete Sketch Curves")
    ssc.remove(above, along, [0])
    doc.commitTransaction()
    along.touch()
    doc.recompute()
    _print(
        len(along.Shape.Edges) == 1 and list(along.Dropped) == ["0:0"],
        "2 one piece deleted: the other stays (recomputed too)",
        (len(along.Shape.Edges), list(along.Dropped)),
    )
    d.along = along.Name
    # Isoparametric: three circles round a cylinder, the middle one deleted
    cyl = doc.addObject("Part::Cylinder", "Cyl")
    cyl.Radius = 4
    cyl.Height = 6
    cyl.Placement = App.Placement(V(70, 40, 0), App.Rotation())
    doc.recompute()
    side = _find(cyl.Shape.Faces, "Face", lambda f: f.Surface.__class__.__name__ == "Cylinder")
    iso = surface_iso.make(above, (cyl, side), "V", "Distributed", 0.0, 3)
    heights = sorted(round(e.BoundBox.Center.z, 4) for e in iso.Shape.Edges)
    _print(len(heights) == 3, "2 Isoparametric: three curves", heights)
    middle = [
        i for i, e in enumerate(iso.Shape.SubShapes) if abs(e.BoundBox.Center.z - heights[1]) < 1e-6
    ]
    doc.openTransaction("Delete Sketch Curves")
    ssc.remove(above, iso, middle)
    doc.commitTransaction()
    doc.recompute()
    now = sorted(round(e.BoundBox.Center.z, 4) for e in iso.Shape.Edges)
    _print(now == [heights[0], heights[2]], "2 the middle one deleted, two stay", now)
    cyl.Height = 12
    doc.recompute()
    now = sorted(round(e.BoundBox.Center.z, 4) for e in iso.Shape.Edges)
    _print(
        len(now) == 2
        and abs(now[0] - heights[0] * 2) < 1e-3
        and abs(now[1] - heights[2] * 2) < 1e-3,
        "2 ...and follow the face (the cylinder made taller)",
        now,
    )
    iso.Count = 4
    doc.recompute()
    _print(
        len(iso.Shape.Edges) == 4,
        "2 other settings (4 curves): every curve back",
        len(iso.Shape.Edges),
    )
    doc.openTransaction("Delete Sketch Curves")
    ssc.remove(above, iso, [0, 1, 2, 3])
    doc.commitTransaction()
    _print(doc.getObject("IsoparametricCurves") is None, "2 the last ones deleted: the object goes")
    doc.undo()
    found = doc.getObject("IsoparametricCurves")
    _print(found is not None and len(found.Shape.Edges) == 4, "2 ...undone: back")
    bad = [o.Name for o in doc.Objects if "Invalid" in o.State]
    _print(not bad, "2 the design recomputes cleanly", bad)


def check_surface_old_file(d):
    """An object saved before (no Pieces / Dropped): set up again when opened, works."""
    from fission180 import sketch_surface_curves as ssc

    obj = [o for o in d.doc.Objects if o.Label == "Projected Curves"][0]
    for name in (ssc.PIECES, ssc.DROPPED, ssc.DROPPED_FOR):
        obj.removeProperty(name)
    obj.Proxy.onDocumentRestored(obj)
    obj.touch()
    d.doc.recompute()
    _print(
        ssc.is_surface_curves(obj) and "Invalid" not in obj.State and len(obj.Shape.Edges) == 1,
        "2 Projected Curves from before: set up again and drawn",
        (obj.PropertiesList, obj.State),
    )


# -- 3 the AI -------------------------------------------------------------------------------
def check_ai(d):
    from fission180 import sketch3d, sketch_include3d as inc
    from fission180.ai import headless
    import json

    doc = d.doc
    flat = doc.addObject("Sketcher::SketchObject", "Flat")
    flat.Placement = App.Placement(V(0, 0, 50), App.Rotation())
    doc.recompute()
    answer = headless.call(
        "sketch_project",
        {
            "sketch": flat.Name,
            "kind": "project",
            "of": d.body.Name,
            "faces": {"normal": [0, 0, -1], "count": 1},
        },
    )
    _print(not answer["is_error"], "3 AI project: a face's outline into Flat", answer["text"][:200])

    def read(sketch):
        answer = headless.call("get_sketch", {"sketch": sketch.Name})
        text = answer["text"]
        return json.loads(text[text.find("{") :])

    info = read(flat)
    rows = info.get("projected", [])
    _print(
        len(rows) == 4 and all(".Face" in r.get("from", "") for r in rows),
        "3 get_sketch lists Flat's 4 projected curves and where they come from",
        rows,
    )
    info = read(d.sk)
    kept = [r for r in info.get("kept_curves", []) if r["kind"] == "included"]
    _print(
        len(kept) >= 8 and all(r["curve"].startswith("IncludedCurves") for r in kept),
        "3 get_sketch lists Sketch2's included curves by name",
        kept[:3],
    )
    info = read(d.above)
    kinds = {r["kind"] for r in info.get("kept_curves", [])}
    _print(
        {"project_to_surface", "isoparametric"} <= kinds,
        "3 ...and Above's Project to Surface and Isoparametric curves",
        info.get("kept_curves"),
    )
    obj = inc.curves_of(d.sk)
    before = len(obj.Shape.Edges)
    answer = headless.call("sketch_delete", {"sketch": d.sk.Name, "kept": [kept[0]["curve"]]})
    _print(
        not answer["is_error"] and len(obj.Shape.Edges) == before - 1,
        "3 sketch_delete kept: one included curve deleted",
        (answer["text"][:300], len(obj.Shape.Edges)),
    )
    answer = headless.call("sketch_delete", {"sketch": flat.Name, "projected": [0]})
    _print(
        not answer["is_error"] and len(flat.ExternalGeo) - 2 == 3,
        "3 sketch_delete projected: one projected curve deleted, three stay",
        (answer["text"][:300], len(flat.ExternalGeo)),
    )
    own = len(flat.Geometry)
    answer = headless.call("sketch_break_link", {"sketch": flat.Name, "projected": [0]})
    _print(
        not answer["is_error"] and len(flat.Geometry) == own + 1 and len(flat.ExternalGeo) - 2 == 2,
        "3 sketch_break_link projected: the sketch's own curve now, two stay projected",
        (answer["text"][:300], len(flat.Geometry), len(flat.ExternalGeo)),
    )
    info = read(d.sk)
    kept = [r for r in info.get("kept_curves", []) if r["kind"] == "included"]

    def lines():
        cur = sketch3d.curves_of(d.sk)
        built = sketch3d.built(cur, d.sk) if cur is not None else []
        return len([1 for _e, owner in built if owner[0] == "line"])

    count = lines()
    answer = headless.call("sketch_break_link", {"sketch": d.sk.Name, "kept": [kept[0]["curve"]]})
    _print(
        not answer["is_error"] and lines() == count + 1,
        "3 sketch_break_link kept: an included line becomes the sketch's own 3D line",
        answer["text"][:300],
    )
    answer = headless.call("sketch_break_link", {"sketch": d.sk.Name, "kept": ["Nope.Edge1"]})
    _print(
        answer["is_error"] and "no kept curve" in answer["text"],
        "3 a wrong name: refused with the reason",
        answer["text"][:300],
    )
    answer = headless.call("sketch_delete", {"sketch": flat.Name, "projected": [9]})
    _print(
        answer["is_error"] and "no projected curve 9" in answer["text"],
        "3 a wrong index: refused with the reason",
        answer["text"][:300],
    )
    answer = headless.call("sketch_break_link", {"sketch": flat.Name})
    _print(
        answer["is_error"], "3 sketch_break_link with nothing to do: refused", answer["text"][:200]
    )


# -- 4 included axes follow their body --------------------------------------------------------
def _span(obj, x, y):
    """(low, high) z of the included edge standing at (x, y)."""
    for e in obj.Shape.Edges:
        if all(abs(v.Point.x - x) < 1e-6 and abs(v.Point.y - y) < 1e-6 for v in e.Vertexes):
            zs = sorted(v.Point.z for v in e.Vertexes)
            return round(zs[0], 4), round(zs[-1], 4)
    return None


def check_axes(d):
    from fission180 import sketch_include3d as inc

    doc = d.doc
    doc.openTransaction("include")
    inc.include(d.sk, d.work_axis, "")
    inc.include(d.sk, d.early_axis, "")
    doc.commitTransaction()
    doc.recompute()
    obj = inc.curves_of(d.sk)
    _print(
        _span(obj, 45, 15) == (-1.0, 11.0),
        "4 WorkAxis across the block as it is at Sketch2 (Extrude1: 0..10), not Extrude2",
        _span(obj, 45, 15),
    )
    _print(
        _span(obj, 85, 10) == (-1.0, 11.0),
        "4 EarlyAxis across PadC (0..10)",
        _span(obj, 85, 10),
    )
    sized = [o.Name for o in getattr(obj, inc.SIZED_BY, [])]
    _print(sorted(sized) == ["Extrude1", "PadC"], "4 linked to the steps they are sized by", sized)
    doc.openTransaction("include")
    inc.include(d.sk, d.empty_axis, "")
    doc.commitTransaction()
    doc.recompute()
    _print(
        _span(obj, 130, 10) == (-50.0, 50.0),
        "4 EmptyAxis (its body has nothing solid at Sketch2): its default length, not PadE's",
        _span(obj, 130, 10),
    )
    sized = [o.Name for o in getattr(obj, inc.SIZED_BY, [])]
    _print(sorted(sized) == ["Extrude1", "PadC"], "4 ...nothing linked for it", sized)
    d.e1.Length = 20
    doc.recompute()
    _print(
        _span(obj, 45, 15) == (-2.0, 22.0),
        "4 the block made taller: WorkAxis follows",
        _span(obj, 45, 15),
    )
    d.padc.Length = 15
    doc.recompute()
    _print(
        _span(obj, 85, 10) == (-1.5, 16.5),
        "4 Early made taller (another body): EarlyAxis follows",
        _span(obj, 85, 10),
    )
    _print(not inc.follow_sizes(doc), "4 follow_sizes: nothing to change")
    setattr(obj, inc.SIZED_BY, [])
    _print(inc.follow_sizes(doc), "4 an older file (no links): follow_sizes links them")
    sized = [o.Name for o in getattr(obj, inc.SIZED_BY, [])]
    _print(sorted(sized) == ["Extrude1", "PadC"], "4 ...to the same steps", sized)
    doc.recompute()
    bad = [o.Name for o in doc.Objects if "Invalid" in o.State]
    _print(not bad, "4 the design recomputes cleanly (no loop)", bad)


def check_reopen(d):
    from fission180 import sketch_include3d as inc

    names = (d.sk.Name, inc.curves_of(d.sk).Name, d.along)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-include3d-more-"), "more.FCStd")
    d.doc.saveAs(path)
    App.closeDocument(d.doc.Name)
    doc = App.openDocument(path)
    _sk, obj, along = (doc.getObject(n) for n in names)
    for o in doc.Objects:
        o.touch()
    doc.recompute()
    _print(
        along is not None and len(along.Shape.Edges) == 1 and list(along.Dropped) == ["0:0"],
        "2 reopened: the deleted piece stays out",
        along and (len(along.Shape.Edges), list(along.Dropped)),
    )
    _print(
        _span(obj, 45, 15) == (-2.0, 22.0) and _span(obj, 85, 10) == (-1.5, 16.5),
        "4 reopened: the included axes as they were",
        (_span(obj, 45, 15), _span(obj, 85, 10)),
    )
    doc.getObject("PadC").Length = 20
    doc.recompute()
    _print(_span(obj, 85, 10) == (-2.0, 22.0), "4 ...and still follow", _span(obj, 85, 10))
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
        import traceback

        traceback.print_exc()
        _print(False, "the design was made", exc)
        print("include3d-more done %d" % _count[0], flush=True)
        return
    _section(check_rollback, d)
    _section(check_rollback_picks, d)
    _section(check_rollback_ai, d)
    _section(check_surface, d)
    _section(check_surface_old_file, d)
    _section(check_ai, d)
    _section(check_axes, d)
    _section(check_reopen, d)
    print("include3d-more done %d" % _count[0], flush=True)
