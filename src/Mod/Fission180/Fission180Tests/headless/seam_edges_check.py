# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which edges are seams Fusion draws no line for (fission180/seam_edges.py; known issue "Seam
lines"), in real FreeCAD without a window; run by Fission180Tests/unit/
test_seam_edges_freecad.py. Prints "seam edges ok|BAD <what>" per check and
"seam edges done <n>".

  A. round solids: a cylinder's, a cone's and a sphere's seam (the sphere's poles are no line
     at all), a torus's two;
  B. the Saturn V's thruster: a circle drawn as two half arcs, extruded with a taper (two half
     cones FreeCAD's Refine cannot merge): both joins; the same pair of boxes side by side
     without Refine: the joins of their coplanar faces;
  C. real edges stay: a box with a fillet (the fillet's tangent edges, Fusion draws them),
     and a cylinder whose top circle is filleted through Fission 180's own Fillet (it still
     works): the fillet's two boundaries and the bottom circle are kept, the cylinder's and
     the round's seams are not;
  D. lines a Split Face drew stay (the Saturn V's band): on the split face itself, after a
     later Extrude built without Refine, and repeated by a feature pattern;
  E. Project's "edges not in the sketch yet" of a cylinder's face leave the seam out (P on a
     round face added its seam to the sketch);
  G. free-form joins (parity sweep-loft-rib "Centerline loft may show a seam line"): the two
     half tubes of a centerline loft of two circles meet without a line; a round made on
     NURBS faces keeps its boundaries (curvature changes there), only its seam goes;
  H. Combine, Split Body, Mirror and Pattern of round bodies: Combine and Split leave no
     seam line (the kernel drops it), the mirrored and patterned copies' seams are found;
  I. outline(): the edges Project brings in for one of the Saturn V's two half cones are the
     whole cone's circles, not the joins (P projected each half with its join);
  L. the throw-away design a file is read into, which nobody sees, is not looked through for seams;
  F. Coin itself (the 3D view's picking) on a line list collapse() made: a line after a hidden
     one keeps its number, the hidden one is not hit in its middle. (A line of ONE point is
     not counted by Coin: every later edge was named one too low, and the Saturn V's top
     face clicked in the Extrude dialog picked an earlier stage's seam.)
"""

import json
import os

os.environ.setdefault("FISSION180_AI_NAMES", "off")

_count = [0]
HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(os.path.dirname(HERE), "golden", "models")


def _print(ok, what):
    _count[0] += 1
    print("seam edges %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _kinds(shape, numbers):
    from fission180 import edge_kind

    return sorted(edge_kind.kind(shape.Edges[n - 1]) for n in numbers)


def _build(steps, name):
    import FreeCAD as App

    from Fission180Tests.golden.builder import Builder

    doc = App.newDocument(name)
    builder = Builder(doc)
    for step in steps:
        if step["op"] != "check":
            builder.run(step)
    doc.recompute()
    return doc, builder


def _model(name):
    with open(os.path.join(MODELS, name + ".json"), encoding="utf-8") as handle:
        return json.load(handle)["steps"]


def throw_away():
    import FreeCAD as App

    from fission180 import seam_view

    state = seam_view._STATE
    was = {"pending": set(state["pending"]), "armed": state["armed"]}
    state["armed"] = True  # (no timer: there is no window here)
    try:
        for hidden, name in ((True, "SeamScratch"), (False, "SeamShown")):
            doc = App.newDocument(name, name, hidden, hidden)
            seam_view.schedule(doc)
            waits = doc.Name in state["pending"]
            _print(waits != hidden, "L: a %s design's seams are %slooked for" % (name, "not " if hidden else ""))
            App.closeDocument(doc.Name)
    finally:
        state.update(was)


def _close(doc):
    import FreeCAD as App

    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def round_solids():
    import Part

    from fission180 import seam_edges as se

    cyl = Part.makeCylinder(10, 20)
    found = se.hidden(cyl)
    _print(_kinds(cyl, found) == ["line"], "A a cylinder: its seam only %r" % _kinds(cyl, found))
    cone = Part.makeCone(10, 2, 20)
    found = se.hidden(cone)
    _print(_kinds(cone, found) == ["line"], "A a cone: its seam only %r" % _kinds(cone, found))
    ball = Part.makeSphere(10)
    found = se.hidden(ball)
    poles = {n for n, e in enumerate(ball.Edges, start=1) if e.Degenerated}
    _print(
        _kinds(ball, found) == ["circle"] and not (found & poles),
        "A a sphere: its seam (a half circle), not its poles %r" % _kinds(ball, found),
    )
    ring = Part.makeTorus(10, 2)
    found = se.hidden(ring)
    _print(len(found) == 2, "A a torus: both its seams %r" % sorted(found))


def joins():
    import FreeCAD as App
    import Part

    from fission180 import seam_edges as se

    steps = [
        {
            "op": "sketch",
            "id": "s1",
            "plane": "XY",
            "geometry": [
                {"segments": [{"arc": [0, 0, 12.5, 0, 180]}, {"arc": [0, 0, 12.5, 180, 360]}]}
            ],
        },
        {"op": "extrude", "id": "e1", "profile": "s1", "distance": 52, "taper": -11},
    ]
    doc, b = _build(steps, "SeamThruster")
    try:
        shape = b.body.Shape
        cones = [f for f in shape.Faces if f.Surface.TypeId == "Part::GeomCone"]
        _print(len(cones) == 2, "B the thruster is two half cones (%d)" % len(cones))
        found = se.hidden_of(b.body)
        upright = {
            n
            for n, e in enumerate(shape.Edges, start=1)
            if abs(e.Vertexes[0].Point.z - e.Vertexes[-1].Point.z) > 1.0
        }
        _print(
            len(upright) == 2 and found == upright,
            "B the thruster: its two joins, nothing else %r %r" % (sorted(found), sorted(upright)),
        )
        _print(se.is_hidden(b.body, "Edge%d" % min(upright)), "B is_hidden names a join")
        se.forget(doc.Name)  # (one edge read alone, as a click does before the part is known)
        alone = [se.is_hidden(b.body, "Edge%d" % n) for n in range(1, len(shape.Edges) + 1)]
        _print(
            {n for n, h in enumerate(alone, start=1) if h} == upright,
            "B one edge at a time says the same %r" % alone,
        )
        face = se.face_of(b.body, "Edge%d" % min(upright))
        _print(
            bool(face) and shape.getElement(face).Surface.TypeId == "Part::GeomCone",
            "B a join's face is a half cone (%s)" % face,
        )
    finally:
        _close(doc)
    pair = Part.makeBox(10, 10, 10).fuse(Part.makeBox(10, 10, 10, App.Vector(10, 0, 0)))
    found = se.hidden(pair)
    on_x10 = {
        n
        for n, e in enumerate(pair.Edges, start=1)
        if all(abs(v.Point.x - 10) < 1e-9 for v in e.Vertexes)
    }
    _print(
        found == on_x10 and len(found) == 4,
        "B two boxes without Refine: the 4 joins at x = 10 %r %r" % (sorted(found), sorted(on_x10)),
    )


def real_edges():
    import Part

    from fission180 import seam_edges as se

    box = Part.makeBox(10, 10, 10)
    rounded = box.makeFillet(2, [box.Edges[0]])
    _print(
        not se.hidden(rounded), "C a box with a fillet: every edge drawn %r" % se.hidden(rounded)
    )

    steps = [
        {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"circle": [0, 0, 10]}]},
        {"op": "extrude", "id": "e1", "profile": "s1", "distance": 20},
    ]
    doc, b = _build(steps, "SeamFillet")
    try:
        before = b.body.Shape.Volume
        b.run(
            {
                "op": "fillet",
                "id": "f1",
                "radius": 2,
                "edges": {"type": "circle", "at": [{"axis": "z", "value": "max"}], "count": 1},
            }
        )
        doc.recompute()
        shape = b.body.Shape
        ok = shape.isValid() and before - shape.Volume > 1.0
        _print(
            ok,
            "C Fillet on the cylinder's top circle works (%.3f -> %.3f)" % (before, shape.Volume),
        )
        found = se.hidden_of(b.body)
        circles = {
            n
            for n, e in enumerate(shape.Edges, start=1)
            if e.Curve.TypeId == "Part::GeomCircle"
            and abs(e.Curve.Radius - 10) < 1e-6
            or (e.Curve.TypeId == "Part::GeomCircle" and abs(e.Curve.Radius - 8) < 1e-6)
        }
        _print(
            len(circles) == 3 and not (found & circles),
            "C the fillet's two boundaries and the bottom circle are drawn %r %r"
            % (sorted(circles), sorted(found)),
        )
        seams = {n for n in found}
        kinds = _kinds(shape, seams)
        _print(
            kinds == ["circle", "line"],
            "C the cylinder's seam and the round's seam are not %r" % kinds,
        )
    finally:
        _close(doc)


def split_faces():
    from fission180 import seam_edges as se

    for name in (
        "direct_split_face_yz",
        "book_split_face_kept_by_later_extrude",
        "book_pattern_repeats_split_face",
    ):
        doc, b = _build(_model(name), "Seam_" + name)
        try:
            shape = b.body.Shape
            plain = se.hidden(shape)  # (no lines kept)
            kept = se.hidden_of(b.body)
            _print(
                bool(plain) and not kept,
                "D %s: the split lines stay drawn (%d would go without)" % (name, len(plain)),
            )
        finally:
            _close(doc)


def project():
    from fission180 import sketch_auto_project

    steps = [
        {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"circle": [0, 0, 10]}]},
        {"op": "extrude", "id": "e1", "profile": "s1", "distance": 20},
        {"op": "sketch", "id": "s2", "plane": "XZ", "geometry": [{"rect": [40, 0, 50, 5]}]},
    ]
    doc, b = _build(steps, "SeamProject")
    try:
        tip = b.body.Tip
        shape = tip.Shape
        side = None
        for i, face in enumerate(shape.Faces, start=1):
            if face.Surface.TypeId == "Part::GeomCylinder":
                side = "Face%d" % i
        sketch = b.objects["s2"]
        missing, have = sketch_auto_project.missing_edges(sketch, tip, side)
        kinds = sorted(shape.getElement(n).Curve.TypeId.split("::")[-1] for n in missing)
        _print(
            kinds == ["GeomCircle", "GeomCircle"],
            "E Project of a cylinder's face: its two circles, not its seam %r" % kinds,
        )
    finally:
        _close(doc)


def coin_picks():
    from pivy import coin

    from fission180 import seam_edges as se

    root = coin.SoSeparator()
    camera = coin.SoOrthographicCamera()
    camera.position = (1, 0.5, 10)
    camera.height = 4
    root.addChild(camera)
    coords = coin.SoCoordinate3()
    points = [(0, 0, 0), (0, 1, 0), (1, 0, 0), (1, 1, 0), (2, 0, 0), (2, 1, 0)]
    coords.point.setValues(0, len(points), points)
    root.addChild(coords)
    lines = coin.SoIndexedLineSet()
    index = se.collapse([0, 1, -1, 2, 3, -1, 4, 5, -1], {1})  # the middle line hidden
    lines.coordIndex.setValues(0, len(index), index)
    root.addChild(lines)

    def line_at(x, y):
        pick = coin.SoRayPickAction(coin.SbViewportRegion(200, 200))
        pick.setRay(coin.SbVec3f(x, y, 10), coin.SbVec3f(0, 0, -1))
        pick.apply(root)
        picked = pick.getPickedPoint()
        if picked is None or picked.getDetail() is None:
            return None
        return coin.cast(picked.getDetail(), "SoLineDetail").getLineIndex()

    found = (line_at(0, 0.5), line_at(1, 0.5), line_at(2, 0.5))
    _print(
        found == (0, None, 2),
        "F Coin: the line after a hidden one keeps its number, the hidden one is not hit %r"
        % (found,),
    )


def free_form():
    import Part

    from fission180 import seam_edges as se

    doc, b = _build(_model("surface2_loft_centerline"), "SeamLoft")
    try:
        loft = [o for o in doc.Objects if o.TypeId == "PartDesign::Body" and o.Shape.Faces][-1]
        shape = loft.Shape
        kinds = [f.Surface.TypeId for f in shape.Faces]
        joins = se.hidden_of(loft)
        _print(
            kinds.count("Part::GeomBSplineSurface") == 2 and len(joins) == 2,
            "G a centerline loft of two circles: its two half tubes join without a line %r %r"
            % (kinds, sorted(joins)),
        )
    finally:
        _close(doc)
    box = Part.makeBox(10, 10, 10).toNurbs()
    rounded = box.makeFillet(2, [box.Edges[0]])
    _print(
        not se.hidden(rounded),
        "G a round on NURBS faces keeps its boundaries %r" % sorted(se.hidden(rounded)),
    )
    tube = Part.makeCylinder(5, 20).toNurbs()
    top = [e for e in tube.Edges if e.Length > 30][0]
    rounded = tube.makeFillet(1.5, [top])
    found = se.hidden(rounded)
    _print(
        sorted(round(rounded.Edges[n - 1].Length, 2) for n in found) == [2.36, 18.5],
        "G a NURBS tube with its top rounded: only its seam and the round's (%r)"
        % sorted(round(rounded.Edges[n - 1].Length, 2) for n in found),
    )


def body_steps():
    from fission180 import seam_edges as se

    def cyl(i, x, y, new=True):
        return [
            {"op": "sketch", "id": "s%d" % i, "plane": "XY", "geometry": [{"circle": [x, y, 10]}]},
            {
                "op": "extrude",
                "id": "e%d" % i,
                "profile": "s%d" % i,
                "distance": 20,
                "operation": "new_body" if new else "join",
            },
        ]

    steps = (
        cyl(1, 0, 0, False)
        + cyl(2, 15, 0)
        + [{"op": "combine", "id": "c1", "target": "e1", "tools": ["e2"], "operation": "join"}]
        + cyl(3, 0, 60)
        + [{"op": "split_body", "id": "x1", "body": "e3", "tools": ["YZ"]}]
        + cyl(4, 40, 60)
        + [
            {
                "op": "fusion_mirror",
                "id": "m1",
                "body": True,
                "plane": "YZ",
                "operation": "new_body",
            }
        ]
        + cyl(5, 0, -60)
        + [
            {
                "op": "rectangular_pattern",
                "id": "p1",
                "body": True,
                "direction": "X",
                "quantity": 2,
                "distance": 30,
                "distribution": "spacing",
            }
        ]
    )
    doc, b = _build(steps, "SeamBodies")
    try:
        lines, seams = [], []
        for obj in doc.Objects:
            if obj.TypeId == "App::Plane" or not obj.isDerivedFrom("Part::Feature"):
                continue
            if obj.TypeId.startswith("PartDesign::") and obj.TypeId != "PartDesign::Body":
                continue
            shape = obj.Shape
            if shape.isNull() or not shape.Faces:
                continue
            for n in se.hidden_of(obj):
                seams.append(obj.Name)
            for n, edge in enumerate(shape.Edges, start=1):
                if n in se.hidden_of(obj) or edge.Degenerated:
                    continue
                # a drawn straight line up a round face, apart from its ends: a seam left
                if abs(edge.Vertexes[0].Point.z - edge.Vertexes[-1].Point.z) > 1:
                    faces = [f for f in shape.Faces if f.Surface.TypeId == "Part::GeomCylinder"]
                    for face in faces:
                        if edge.isSeam(face):
                            lines.append((obj.Name, n))
        copies = [o.Name for o in doc.Objects if o.Name in ("m1",) or o.Name.startswith("BodyCopy")]
        _print(
            not lines, "H no seam is drawn on Combine / Split / Mirror / Pattern results %r" % lines
        )
        _print(
            all(name in seams for name in copies) and len(copies) >= 2,
            "H the mirrored and patterned copies' seams are found %r %r" % (copies, seams),
        )
    finally:
        _close(doc)


def outline_of_half_cone():
    from fission180 import seam_edges as se

    steps = [
        {
            "op": "sketch",
            "id": "s1",
            "plane": "XY",
            "geometry": [
                {"segments": [{"arc": [0, 0, 12.5, 0, 180]}, {"arc": [0, 0, 12.5, 180, 360]}]}
            ],
        },
        {"op": "extrude", "id": "e1", "profile": "s1", "distance": 52, "taper": -11},
        {"op": "sketch", "id": "s2", "plane": "YZ", "geometry": [{"rect": [40, 0, 50, 5]}]},
    ]
    doc, b = _build(steps, "SeamOutline")
    try:
        tip = b.body.Tip
        shape = tip.Shape
        half = [
            "Face%d" % i
            for i, f in enumerate(shape.Faces, start=1)
            if f.Surface.TypeId == "Part::GeomCone"
        ][0]
        names = se.outline(tip, half) or []
        kinds = sorted(type(shape.getElement(n).Curve).__name__ for n in names)
        _print(kinds == ["Circle"] * 4, "I the half cone's outline: the cone's 4 arcs %r" % kinds)
        sketch = b.objects["s2"]
        for name in names:
            sketch.addExternal(tip.Name, name, True, False)
        doc.recompute()
        middle = [
            g
            for g in list(sketch.ExternalGeo)[2:]
            if g.TypeId == "Part::GeomLineSegment"
            and abs(g.StartPoint.x) < 1e-6
            and abs(g.EndPoint.x) < 1e-6
            and (g.EndPoint - g.StartPoint).Length > 1
        ]
        _print(not middle, "I projected, it has no line where the halves meet")
        cylinder = _build(
            [
                {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"circle": [0, 0, 5]}]},
                {"op": "extrude", "id": "e1", "profile": "s1", "distance": 9},
            ],
            "SeamOutline2",
        )
        try:
            tip2 = cylinder[1].body.Tip
            side = [
                "Face%d" % i
                for i, f in enumerate(tip2.Shape.Faces, start=1)
                if f.Surface.TypeId == "Part::GeomCylinder"
            ][0]
            _print(
                se.outline(tip2, side) is None,
                "I a face with only its own seam is projected whole (outline None)",
            )
        finally:
            _close(cylinder[0])
    finally:
        _close(doc)


def main():
    for part in (
        round_solids,
        joins,
        real_edges,
        split_faces,
        project,
        coin_picks,
        free_form,
        body_steps,
        outline_of_half_cone,
        throw_away,
    ):
        try:
            part()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (part.__name__, type(exc).__name__, exc))
    print("seam edges done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
