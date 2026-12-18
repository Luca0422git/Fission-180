# SPDX-License-Identifier: LGPL-2.1-or-later
"""Include 3D Geometry keeps what it brings at its place in space (Fusion), in real FreeCAD
without a window. Run by Fission180Tests/unit/test_sketch_include3d_freecad.py. Prints
"include3d OK|BAD <what>" per check and "include3d done <n>" at the end.

Luca, 2026-12-17: "when I'm making a 3D sketch, it would be cool to be able to project a
surface that's outside the original sketch plane. That way I can connect two faces together
in a sketch." Until then Include 3D Geometry ran FreeCAD's Project tool, which flattens every
edge onto the sketch plane (a top edge 10 mm up came in at z = 0, a slanted face as its
shadow). Fusion keeps included geometry where it is in space.

The design: a component "Comp" standing at (100, 50, 0), turned 30 degrees about Z, holds a
body: a 30 x 20 block 10 high (Pad) with its front top edge chamfered 4 mm (a slanted face),
and beside it a cylinder of radius 5, 10 high (a round face with a seam). A sketch "Sketch"
on the body's XY plane (z = 0).

1 leaves_plane: the top edge, the slanted face, an upright edge, a top corner leave the
  plane; a bottom edge, the bottom face and a bottom corner lie in it.
2 include: the top edge (1 curve), the slanted face (its 4 edges), a top corner (a point),
  the cylinder's top face (its circle, no seam), the cylinder's side face (2 circles, no
  seam line): every curve exactly where its source edge is in space (the component's place
  and turn included); nothing flattened into the sketch (its external geometry unchanged);
  the same element again adds nothing; an element made after the sketch (a pocket of it) is
  refused with the reason; the
  "Included Curves" object belongs to the sketch, is listed as projected geometry
  (Fission180Type ProjectedCurves) and sits in the sketch's component.
3 A 3D line of the sketch (sketch3d) from the top edge's start to a corner of the slanted
  face, both points tied to them (sketch_include3d.spots): the line joins them.
4 The block made 15 high: the included curves follow (the top edge is now 15 up, the slanted
  face's edges where the new face's are) and so does the 3D line.
5 A sketch on the slanted face itself: its own edges lie in that plane (left to FreeCAD's
  tool), the block's bottom edge does not; included, it is exactly where the edge is.
6 The AI tool (sketch_project, kind include_3d): upright edges (off a sketch 30 up) come in
  at their place (4 curves, the answer says where); in-plane bottom edges of a sketch on XY
  still come in as the sketch's reference curves (FreeCAD's, no profile).
7 Saved and opened again: the included curves and the 3D line are there, still the sketch's,
  and still follow the part (made 12 high).
   FreeCAD 1.1.4 loses the names of a pad's top corner and upright edges when it is made
  taller (its own projections lose them too): found again where they were (refind.py, 4,
  7), so picking the corner again adds nothing. One not found for sure (nothing remembered
  about it), picked again, is linked again in its place (7).
8 A lost element nothing is remembered about (here its number names another kind of element
  now) keeps its curves where they were; one remembered is found again (the only one like
  it).
9 A design saved before (a sketch with an old flattened Include 3D Geometry and 3D curves
  without ties) opens the same: nothing added, no Included Curves made.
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
    print("include3d %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail), flush=True)
    return ok


def _vnear(a, b, tol=EXACT):
    return (V(*a) - V(*b)).Length <= tol


def _plane(body, role):
    return [f for f in body.Origin.OriginFeatures if f.Role == role][0]


def _sketch(body, name, support, mode="FlatFace"):
    sk = body.newObject("Sketcher::SketchObject", name)
    sk.AttachmentSupport = support
    sk.MapMode = mode
    return sk


def _rect(sk, x0, y0, x1, y1):
    pts = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))


def _global_edges(obj):
    """The edges of a companion in global coordinates."""
    from fission180 import components

    shape = obj.Shape.copy()
    holder = components.container_of(obj)
    if holder is not None:
        shape.transformShape(holder.getGlobalPlacement().toMatrix())
    return shape


def _same_edge(a, b, tol=EXACT):
    """Two edges that run between the same points along the same curve (either way)."""
    if abs(a.Length - b.Length) > tol:
        return False
    for f in (0.0, 0.31, 0.5, 0.77, 1.0):
        p = a.valueAt(a.FirstParameter + (a.LastParameter - a.FirstParameter) * f)
        if b.distToShape(Part.Vertex(p))[0] > tol:
            return False
    return True


def _covers(found, wanted):
    """Every wanted edge has its twin among the found ones, and as many."""
    if len(found) != len(wanted):
        return False
    return all(any(_same_edge(w, f) for f in found) for w in wanted)


def _find_edge(shape, test):
    for i, e in enumerate(shape.Edges):
        if test(e):
            return "Edge%d" % (i + 1)
    return None


def _find_face(shape, test):
    for i, f in enumerate(shape.Faces):
        if test(f):
            return "Face%d" % (i + 1)
    return None


def _zs(shape):
    return [v.Point.z for v in shape.Vertexes]


class Design:
    def __init__(self):
        from fission180 import components

        self.doc = App.newDocument("Include3D")
        self.comp = self.doc.addObject("App::Part", "Comp")
        self.comp.Placement = App.Placement(V(100, 50, 0), App.Rotation(V(0, 0, 1), 30))
        body = components.new_body_in(self.doc, self.comp)
        self.body = body
        base = _sketch(body, "Base", [(_plane(body, "XY_Plane"), "")])
        _rect(base, 0, 0, 30, 20)
        self.cyl = self.doc.addObject("Part::Cylinder", "Cyl")
        self.cyl.Radius = 5
        self.cyl.Height = 10
        self.cyl.Placement = App.Placement(V(50, 10, 0), App.Rotation())
        self.comp.addObject(self.cyl)
        self.pad = body.newObject("PartDesign::Pad", "Pad")
        self.pad.Profile = base
        self.pad.Length = 10
        self.doc.recompute()
        top = _find_edge(
            self.pad.Shape,
            lambda e: all(abs(z - 10) < 1e-6 for z in _zs(e))
            and all(abs(v.Point.y) < 1e-6 for v in e.Vertexes),
        )
        self.chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
        self.chamfer.Base = (self.pad, [top])
        self.chamfer.Size = 4
        body.Tip = self.chamfer
        self.sketch = _sketch(body, "Sketch", [(_plane(body, "XY_Plane"), "")])
        self.doc.recompute()

    def names(self):
        """{key: (object, sub-element)} the checks pick, found by place."""
        out = {k: (self.chamfer, sub) for k, sub in self._block_names().items()}
        c = self.cyl.Shape
        out["cyl_top"] = (
            self.cyl,
            _find_face(
                c,
                lambda f: f.Surface.__class__.__name__ == "Plane"
                and all(abs(z - 10) < 1e-6 for z in _zs(f)),
            ),
        )
        out["cyl_side"] = (
            self.cyl,
            _find_face(c, lambda f: f.Surface.__class__.__name__ == "Cylinder"),
        )
        return out

    def _block_names(self):
        s = self.chamfer.Shape
        h = float(self.pad.Length.Value)
        out = {}
        out["top"] = _find_edge(  # the back top edge (y = 20, z = h)
            s,
            lambda e: all(abs(z - h) < 1e-6 for z in _zs(e))
            and all(abs(v.Point.y - 20) < 1e-6 for v in e.Vertexes),
        )
        out["slant"] = _find_face(
            s,
            lambda f: len(f.Vertexes) == 4
            and min(_zs(f)) > 1.0
            and max(_zs(f)) - min(_zs(f)) > 1.0
            and max(v.Point.y for v in f.Vertexes) < 4.5,
        )
        out["upright"] = _find_edge(
            s,
            lambda e: len(e.Vertexes) == 2
            and abs(e.Vertexes[0].Point.x - 30) < 1e-6
            and abs(e.Vertexes[1].Point.x - 30) < 1e-6
            and abs(e.Vertexes[0].Point.y - 20) < 1e-6
            and abs(e.Vertexes[1].Point.y - 20) < 1e-6,
        )
        out["bottom"] = _find_edge(
            s,
            lambda e: all(abs(z) < 1e-6 for z in _zs(e))
            and len(e.Vertexes) == 2
            and all(abs(v.Point.y) < 1e-6 for v in e.Vertexes),
        )
        out["bottom_face"] = _find_face(
            s, lambda f: all(abs(z) < 1e-6 for z in _zs(f)) and f.Area > 500
        )
        for i, v in enumerate(s.Vertexes):
            p = v.Point
            if abs(p.x - 30) < 1e-6 and abs(p.y - 20) < 1e-6 and abs(p.z - h) < 1e-6:
                out["top_corner"] = "Vertex%d" % (i + 1)
            if abs(p.x - 30) < 1e-6 and abs(p.y - 20) < 1e-6 and abs(p.z) < 1e-6:
                out["bottom_corner"] = "Vertex%d" % (i + 1)
        return out


def _source_edges(ref):
    from fission180 import sketch_include3d

    return sketch_include3d.pieces(sketch_include3d.element(*ref))


def _wanted(n, keys=("top", "slant", "cyl_top", "cyl_side")):
    out = []
    for key in keys:
        out += _source_edges(n[key])
    return out


def check_leaves_plane(d):
    from fission180 import sketch_include3d as inc

    n = d.names()
    _print(all(r[1] for r in n.values()) and len(n) == 9, "1 every element found by place", n)
    for key in ("top", "slant", "upright", "top_corner", "cyl_top", "cyl_side"):
        got = inc.leaves_plane(d.sketch, *n[key])
        _print(got is True, "1 %s leaves the sketch plane" % key, got)
    for key in ("bottom", "bottom_face", "bottom_corner"):
        got = inc.leaves_plane(d.sketch, *n[key])
        _print(got is False, "1 %s lies in the sketch plane" % key, got)
    return n


def check_include(d, n):
    from fission180 import components, sketch_companions
    from fission180 import sketch_include3d as inc

    sk = d.sketch
    ext = len(sk.ExternalGeo)
    counts = {}
    for key in ("top", "slant", "top_corner", "cyl_top", "cyl_side"):
        counts[key] = inc.include(sk, *n[key])
    _print(
        counts == {"top": 1, "slant": 4, "top_corner": 1, "cyl_top": 1, "cyl_side": 2},
        "2 the curves each element brings (a face: its outline, no seam)",
        counts,
    )
    obj = inc.curves_of(sk)
    _print(obj is not None and obj.Label == inc.LABEL, "2 the sketch's Included Curves")
    if obj is None:
        return None
    _print(sketch_companions.owner(obj) is sk, "2 ...belong to the sketch")
    _print(
        obj.Fission180Type == "ProjectedCurves", "2 ...as projected geometry", obj.Fission180Type
    )
    _print(
        components.container_of(obj) is d.comp,
        "2 ...in the sketch's component",
        components.container_of(obj),
    )
    _print(len(sk.ExternalGeo) == ext, "2 nothing flattened into the sketch", len(sk.ExternalGeo))
    shape = _global_edges(obj)
    wanted = _wanted(n)
    _print(
        _covers(shape.Edges, wanted),
        "2 every included curve is where its source edge is in space",
        (len(shape.Edges), len(wanted)),
    )
    corner = inc.element(*n["top_corner"]).Point
    _print(
        any((v.Point - corner).Length < EXACT for v in shape.Vertexes),
        "2 the included corner is where the corner is",
        corner,
    )
    tops = [e for e in shape.Edges if all(abs(v.Point.z - 10) < EXACT for v in e.Vertexes)]
    _print(bool(tops), "2 the top edge is 10 up, not flattened", [_zs(e) for e in shape.Edges])
    again = inc.include(sk, *n["top"])
    _print(again == 0, "2 the same edge again adds nothing", again)
    _print(len(inc.links(obj)) == 5, "2 five elements linked", inc.links(obj))
    # an element built on the sketch: a pocket of a circle drawn in it
    sk.addGeometry(Part.Circle(V(15, 10, 0), V(0, 0, 1), 3))
    pocket = d.body.newObject("PartDesign::Pocket", "Pocket")
    pocket.Profile = sk
    pocket.Length = 2
    pocket.Reversed = True
    d.doc.recompute()
    face = _find_face(
        pocket.Shape,
        lambda f: f.Surface.__class__.__name__ == "Cylinder" and abs(f.Surface.Radius - 3) < 1e-6,
    )
    try:
        inc.include(sk, pocket, face)
        refused = None
    except ValueError as exc:
        refused = str(exc)
    _print(
        bool(refused) and "after this sketch in the timeline" in refused,
        "2 refused: made after the sketch (a pocket of it), with the reason",
        refused,
    )
    d.doc.removeObject(pocket.Name)
    sk.delGeometry(len(sk.Geometry) - 1)
    d.body.Tip = d.chamfer
    d.doc.recompute()
    return obj


def check_line(d, obj):
    from fission180 import sketch3d
    from fission180 import sketch3d_core as core
    from fission180 import sketch_include3d as inc

    sk = d.sketch
    spots = inc.spots(sk)
    _print(len(spots) >= 10, "3 points to snap to", len(spots))
    n = d.names()
    top = _source_edges(n["top"])[0]
    start = sk.getGlobalPlacement().inverse().multVec(top.valueAt(top.FirstParameter))
    a = [(p, t) for p, t in spots if _vnear(p, start) and t.split(":")[4] == "s"]
    # a corner of the slanted face low down (z = 6)
    b = [(p, t) for p, t in spots if abs(p[2] - 6) < EXACT and core.parse_include_tie(t)[1] == 1]
    _print(bool(a) and bool(b), "3 the top edge's start and a low corner of the slant", (a, b))
    if not (a and b):
        return None
    made, _edge = sketch3d.add_line(sk, a[0][0], b[0][0], a[0][1], b[0][1])
    d.doc.recompute()
    ties = list(made.PointTies)
    _print(
        all(core.is_include_tie(t) for t in ties[:2]),
        "3 both ends tied to the included points",
        ties,
    )
    tied = list(getattr(made, sketch3d.TIED, []))
    _print(tied == [obj], "3 the 3D curves link the Included Curves (recomputed after them)", tied)
    line = _global_edges(made).Edges[0] if made.Shape.Edges else None
    ends = [top.valueAt(top.FirstParameter)]
    low = [v.Point for v in inc.element(*n["slant"]).Vertexes if abs(v.Point.z - 6) < EXACT]
    _print(
        line is not None
        and (line.Vertexes[0].Point - ends[0]).Length < EXACT
        and any((line.Vertexes[1].Point - p).Length < EXACT for p in low),
        "3 the 3D line joins the two faces' points",
        line and [v.Point for v in line.Vertexes],
    )
    return made


def check_follow(d, obj, made, height, step):
    from fission180 import sketch3d
    from fission180 import sketch_include3d as inc

    d.pad.Length = height
    d.doc.recompute()
    n = d.names()
    _print(all(n[k][1] for k in ("top", "slant")), "%s the elements found again" % step, n)
    shape = _global_edges(obj)
    wanted = _wanted(n)
    _print(
        _covers(shape.Edges, wanted),
        "%s the included curves followed the part (%g high)" % (step, height),
        (len(shape.Edges), len(wanted)),
    )
    _print(
        any(all(abs(v.Point.z - height) < EXACT for v in e.Vertexes) for e in shape.Edges),
        "%s the top edge is %g up" % (step, height),
    )
    # FreeCAD 1.1.4 loses the name of the top corner of a pad made taller ("?Vertex10"), for
    # its own projections too: found again where it was (refind.py)
    corner = inc.element(*n["top_corner"]).Point
    _print(
        abs(corner.z - height) < EXACT
        and any((v.Point - corner).Length < EXACT for v in shape.Vertexes),
        "%s the included top corner followed (%g up)" % (step, height),
        [inc.links(obj)[2][2], corner],
    )
    up = d.doc.getObject("Up")
    upc = inc.curves_of(up) if up is not None else None
    if upc is not None:
        zs = sorted(round(v.Point.z, 6) for e in _global_edges(upc).Edges for v in e.Vertexes)
        _print(
            zs and abs(zs[-1] - height) < EXACT,
            "%s the AI's included upright edges followed to the top (%g)" % (step, height),
            (inc.links(upc), zs),
        )
    if made is None:
        return
    top = _source_edges(n["top"])[0]
    low = [
        v.Point for v in inc.element(*n["slant"]).Vertexes if abs(v.Point.z - (height - 4)) < EXACT
    ]
    line = _global_edges(made).Edges[0] if made.Shape.Edges else None
    _print(
        line is not None
        and (line.Vertexes[0].Point - top.valueAt(top.FirstParameter)).Length < EXACT
        and any((line.Vertexes[1].Point - p).Length < EXACT for p in low),
        "%s the 3D line followed both points" % step,
        line and [v.Point for v in line.Vertexes],
    )
    pts = [V(*p) for p in sketch3d.resolved_points(made, d.sketch)]
    _print(len(pts) == 2, "%s its points resolve" % step, pts)


def check_slanted_sketch(d):
    from fission180 import sketch_include3d as inc

    n = d.names()
    sk = _sketch(d.body, "OnSlant", [(d.chamfer, n["slant"][1])])
    d.doc.recompute()
    s = d.chamfer.Shape
    own = [
        "Edge%d" % (i + 1)
        for i, e in enumerate(s.Edges)
        if any(e.isSame(f) for f in s.getElement(n["slant"][1]).Edges)
    ]
    flat = [inc.leaves_plane(sk, d.chamfer, name) for name in own]
    _print(
        len(flat) == 4 and all(f is False for f in flat),
        "5 the slanted face's own edges lie in its plane",
        flat,
    )
    got = inc.leaves_plane(sk, *n["bottom"])
    _print(got is True, "5 the bottom edge leaves it", got)
    count = inc.include(sk, *n["bottom"])
    obj = inc.curves_of(sk)
    _print(
        count == 1
        and obj is not None
        and _covers(_global_edges(obj).Edges, _source_edges(n["bottom"])),
        "5 included exactly where the bottom edge is",
        count,
    )
    return sk


def check_ai(d):
    from fission180 import sketch_include3d as inc
    from fission180.ai import headless

    doc = d.doc
    body = d.body
    up = _sketch(body, "Up", [(_plane(body, "XY_Plane"), "")])
    up.AttachmentOffset = App.Placement(V(0, 0, 30), App.Rotation())
    d.doc.recompute()
    answer = headless.call(
        "sketch_project",
        {
            "sketch": up.Name,
            "kind": "include_3d",
            "edges": {"type": "line", "parallel": [0, 0, 1], "count": 4},
        },
    )
    text = str(answer)
    obj = inc.curves_of(up)
    _print("4 curves" in text and "in space" in text, "6 the AI's answer", text[:400])
    _print(
        obj is not None and len(obj.Shape.Edges) == 4 and len(up.ExternalGeo) == 2,
        "6 four upright edges at their place, nothing flattened",
        obj and len(obj.Shape.Edges),
    )
    if obj is not None:
        zs = sorted(round(v.Point.z, 6) for e in _global_edges(obj).Edges for v in e.Vertexes)
        _print(
            zs and zs[0] == 0 and abs(zs[-1] - d.pad.Length.Value) < EXACT,
            "6 ...from the floor to the top",
            zs,
        )
    flat = _sketch(body, "Flat", [(_plane(body, "XY_Plane"), "")])
    d.doc.recompute()
    answer = headless.call(
        "sketch_project",
        {
            "sketch": flat.Name,
            "kind": "include_3d",
            "faces": {"normal": [0, 0, -1], "count": 1, "at": {"axis": "z", "value": "min"}},
        },
    )
    import Sketcher

    refs = list(flat.ExternalGeo)[2:]
    _print(
        len(refs) >= 4 and inc.curves_of(flat) is None,
        "6 a bottom face in the plane: the sketch's own reference curves",
        (len(refs), str(answer)[:300]),
    )
    _print(
        refs and not any(Sketcher.ExternalGeometryFacade(g).testFlag("Defining") for g in refs),
        "6 ...that make no profile",
    )
    doc.recompute()


def check_reopen(d, height):
    from fission180 import sketch3d, sketch_companions
    from fission180 import sketch_include3d as inc

    path = os.path.join(tempfile.mkdtemp(prefix="fission180-include3d-"), "include3d.FCStd")
    names = (d.sketch.Name, inc.curves_of(d.sketch).Name, sketch3d.curves_of(d.sketch).Name)
    d.doc.saveAs(path)
    App.closeDocument(d.doc.Name)
    doc = App.openDocument(path)
    sk, obj, made = (doc.getObject(n) for n in names)
    _print(
        obj is not None and inc.is_included(obj) and sketch_companions.owner(obj) is sk,
        "7 reopened: the Included Curves are the sketch's",
    )
    _print(
        obj is not None and len(obj.Shape.Edges) == 8,
        "7 ...with their 8 curves",
        obj and len(obj.Shape.Edges),
    )
    _print(
        list(getattr(obj, inc.PIECES, [])) == [1, 4, 1, 1, 2],
        "7 ...and what each element gave",
        obj and list(getattr(obj, inc.PIECES, [])),
    )
    d.doc = doc
    d.sketch = sk
    d.pad = doc.getObject("Pad")
    d.chamfer = doc.getObject("Chamfer")
    d.cyl = doc.getObject("Cyl")
    d.body = d.chamfer.getParentGeoFeatureGroup()
    check_follow(d, obj, made, height, "7")
    # the elements FreeCAD lost the names of were found again where they were: picking the
    # corner again adds nothing
    from fission180 import curves

    n = d.names()
    count = len(obj.Shape.Edges)
    _print(
        not any(s.startswith("?") for _k, _o, s in inc.links(obj)),
        "7 the elements FreeCAD lost the names of: found again where they were",
        inc.links(obj),
    )
    again = inc.include(sk, *n["top_corner"])
    _print(
        again == 0 and len(obj.Shape.Edges) == count and len(inc.links(obj)) == 5,
        "7 the corner picked again: in already",
        (inc.links(obj), again),
    )
    # one not found for sure (nothing remembered about it), picked again: linked again in its
    # place, not brought in twice
    corner = inc.links(obj)[2][2]
    obj.Elements = [(o, "?" + s if k == 2 else s) for k, o, s in inc.links(obj)]
    setattr(obj, curves.MEMORY, "")
    obj.recompute()
    lost = [s for _k, _o, s in inc.links(obj) if s.startswith("?")]
    again = inc.include(sk, *n["top_corner"])
    _print(
        lost == ["?" + corner]
        and again == 1
        and len(obj.Shape.Edges) == count
        and len(inc.links(obj)) == 5,
        "7 a corner not found for sure, picked again: linked again in its place",
        (lost, inc.links(obj), again),
    )
    _print(
        not inc.links(obj)[2][2].startswith("?"),
        "7 ...FreeCAD follows it by name again",
        inc.links(obj)[2],
    )


def check_lost():
    """An element whose name FreeCAD lost and whose number now names something else (here:
    a face with one edge where there were two): its curves stay where they were."""
    from fission180 import sketch_include3d as inc

    doc = App.newDocument("Include3DLost")
    body = doc.addObject("PartDesign::Body", "Body")
    # (the cylinder first: what is made after a sketch does not exist where it is)
    cyl = doc.addObject("Part::Cylinder", "Cyl")
    cyl.Radius, cyl.Height = 4, 9
    sk = _sketch(body, "Sketch", [(_plane(body, "XY_Plane"), "")])
    doc.recompute()
    side = _find_face(cyl.Shape, lambda f: f.Surface.__class__.__name__ == "Cylinder")
    top = _find_face(
        cyl.Shape,
        lambda f: f.Surface.__class__.__name__ == "Plane"
        and all(abs(z - 9) < 1e-6 for z in _zs(f)),
    )
    inc.include(sk, cyl, side)
    obj = inc.curves_of(sk)
    before = [e.copy() for e in obj.Shape.Edges]
    # what FreeCAD leaves when it loses a name: "?<old name>" (here pointing at the top face)
    obj.Elements = [(cyl, "?" + top)]
    obj.recompute()
    after = obj.Shape.Edges
    _print(
        len(after) == 2 and all(any(_same_edge(a, b) for b in after) for a in before),
        "8 a lost element nothing is remembered about: kept where it was",
        (len(after), list(obj.Pieces)),
    )
    # remembered (the only one like it): found again
    obj.Elements = [(cyl, "?" + side)]
    cyl.Height = 12
    doc.recompute()
    _print(
        any(all(abs(v.Point.z - 12) < EXACT for v in e.Vertexes) for e in obj.Shape.Edges),
        "8 ...one remembered: found again (the only one like it)",
        [_zs(e) for e in obj.Shape.Edges],
    )
    App.closeDocument(doc.Name)


def check_old_design():
    """A design as an older Fission 180 saved it: Include 3D Geometry flattened (FreeCAD's
    external geometry), 3D curves without ties to included geometry."""
    from fission180 import sketch3d
    from fission180 import sketch_include3d as inc

    doc = App.newDocument("OldInclude")
    body = doc.addObject("PartDesign::Body", "Body")
    base = _sketch(body, "Base", [(_plane(body, "XY_Plane"), "")])
    _rect(base, 0, 0, 20, 20)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = base
    pad.Length = 8
    sk = _sketch(body, "Sketch", [(_plane(body, "XY_Plane"), "")])
    doc.recompute()
    top = _find_edge(pad.Shape, lambda e: all(abs(z - 8) < 1e-6 for z in _zs(e)))
    sk.addExternal(pad.Name, top, False, False)  # what the old Include 3D Geometry did
    sketch3d.add_line(sk, (0, 0, 0), (0, 0, 12))
    doc.recompute()
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-include3d-old-"), "old.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    sk = doc.getObject("Sketch")
    curves = sketch3d.curves_of(sk)
    _print(
        len(sk.ExternalGeo) == 3, "9 the old flattened curve is still there", len(sk.ExternalGeo)
    )
    _print(inc.curves_of(sk) is None, "9 no Included Curves made")
    _print(
        curves is not None and sketch3d.TIED not in curves.PropertiesList,
        "9 the 3D curves are as they were",
    )
    doc.recompute()
    _print(
        curves is not None and len(curves.Shape.Edges) == 1 and "Invalid" not in sk.State,
        "9 they recompute as before",
    )
    App.closeDocument(doc.Name)


def main():
    try:
        d = Design()
        n = check_leaves_plane(d)
        obj = check_include(d, n)
        made = check_line(d, obj) if obj is not None else None
        if obj is not None:
            check_follow(d, obj, made, 15.0, "4")
        check_slanted_sketch(d)
        check_ai(d)
        if obj is not None:
            check_reopen(d, 12.0)
        check_lost()
        check_old_design()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "the checks ran to the end", exc)
    print("include3d done %d" % _count[0], flush=True)
