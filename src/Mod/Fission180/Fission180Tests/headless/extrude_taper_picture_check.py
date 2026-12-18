# SPDX-License-Identifier: LGPL-2.1-or-later
"""The live picture of a tapered Extrude (fission180/live_shapes.ExtrudePicture) against the
extrusion Extrude really builds (extrude.build), in real FreeCAD without a window.

Luca, 2026-12-17: "The live view of dragging the angle on an extrude is reversed to the actual
end product": at +15.7 degrees the picture narrowed while the extrusion that came widened.
The older check (live_shapes_check) only asked whether the picture's points lie on the solid,
and a narrowed outline lies inside the wider top face: it passed. Here the picture's outline
must lie on the solid's edges (its far end on the far end's rim), its points on the solid's
faces (not inside it), and the picture's corner lines on its side faces (the middle of each
piece too: a taper on both sides turns at the profile's plane).

    freecadcmd -c "from Fission180Tests.headless import extrude_taper_picture_check as c; c.main()"

Prints per case "[Fission 180] taper picture <label>: fits <yes|no> want <yes|no> faces <mm>
edges <mm> rulings <mm> far <mm> over <n> points" (the worst distances; "far": the far end's
rim against the picture's far outline, both ways), "taper picture corners <label>: drawn <n>
want <n> twice <n>" (a line along the side at every corner, once) and at the end
"[Fission 180] taper picture done <cases>". Fission180Tests/unit/test_extrude_taper_picture_freecad.py
runs it and checks the lines. Older pictures without fits()/extrude_values (before
2026-12-17) are checked too, so the same run shows the old fault.

Two touching rectangles drawn in two sketches (TWO_SKETCHES, 2026-12-17) are built picked
whole and picked by their areas, each against the same two areas drawn in one sketch:
"taper picture two sketches <label> [<pick>]: built <yes|no> volume <mm3> one <mm3> faces
<n> one <n> apart <mm3> picture <mm>". Picked whole they failed with "taper angle too steep"
before (the profile binder made one face of both, its outline up the shared side and back).
"""

import math

import FreeCAD as App
import Part

V = App.Vector
OUT = []


def _say(text):
    print("[Fission 180] taper picture %s" % text, flush=True)


# -- profiles -----------------------------------------------------------------------------------
def _poly(sk, pts):
    for i in range(len(pts)):
        sk.addGeometry(Part.LineSegment(V(*pts[i]), V(*pts[(i + 1) % len(pts)])))


def circle(sk):  # Luca's: a circle, one side 19.41 mm
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10))


def rectangle(sk):
    _poly(sk, [(0, 0, 0), (30, 0, 0), (30, 20, 0), (0, 20, 0)])


def round_hole(sk):
    rectangle(sk)
    sk.addGeometry(Part.Circle(V(15, 10, 0), V(0, 0, 1), 4))


def square_hole(sk):
    rectangle(sk)
    _poly(sk, [(10, 5, 0), (20, 5, 0), (20, 15, 0), (10, 15, 0)])


def ell(sk):  # a corner that turns inward
    _poly(sk, [(0, 0, 0), (20, 0, 0), (20, 8, 0), (8, 8, 0), (8, 20, 0), (0, 20, 0)])


def slot(sk):  # arcs that meet the lines smoothly
    sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(20, 0, 0)))
    sk.addGeometry(
        Part.ArcOfCircle(Part.Circle(V(20, 5, 0), V(0, 0, 1), 5), -math.pi / 2, math.pi / 2)
    )
    sk.addGeometry(Part.LineSegment(V(20, 10, 0), V(0, 10, 0)))
    sk.addGeometry(
        Part.ArcOfCircle(Part.Circle(V(0, 5, 0), V(0, 0, 1), 5), math.pi / 2, 3 * math.pi / 2)
    )


def half_disc(sk):  # sharp corners where the arc meets the line: no picture with a taper
    sk.addGeometry(Part.LineSegment(V(-10, 0, 0), V(10, 0, 0)))
    sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10), 0, math.pi))


def touching(sk):
    """Two areas side by side, picked one by one (InternalFace1, 2): tapered as one outline."""
    _poly(sk, [(0, 0, 0), (25, 0, 0), (25, 10, 0), (0, 10, 0)])
    sk.addGeometry(Part.LineSegment(V(10, 0, 0), V(10, 10, 0)))


touching.areas = True


def ring(sk):  # a circle with a round hole: the hole narrows under a widening taper (Fusion)
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10))
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 4))


def mouth(sk):
    """A square with a 20 x 20 room open to the left through an 8 mm mouth: widening, the
    mouth's walls meet at an offset of 4, before any side of the outline shrinks away."""
    _poly(
        sk,
        [
            (0, 0, 0),
            (40, 0, 0),
            (40, 40, 0),
            (0, 40, 0),
            (0, 24, 0),
            (10, 24, 0),
            (10, 30, 0),
            (30, 30, 0),
            (30, 10, 0),
            (10, 10, 0),
            (10, 16, 0),
            (0, 16, 0),
        ],
    )


def two_holes(sk):  # 8 mm apart: narrowing, they widen into each other at an offset of -4
    _poly(sk, [(0, 0, 0), (40, 0, 0), (40, 20, 0), (0, 20, 0)])
    sk.addGeometry(Part.Circle(V(12, 10, 0), V(0, 0, 1), 4))
    sk.addGeometry(Part.Circle(V(28, 10, 0), V(0, 0, 1), 4))


# (label, profile, options, the picture shows it (fits))
CASES = [
    ("circle +15.7", circle, {"distance": 19.41, "taper": 15.7}, True),
    ("circle +27.1", circle, {"distance": 19.41, "taper": 27.1}, True),
    ("circle -15.7", circle, {"distance": 19.41, "taper": -15.7}, True),
    ("circle down +10", circle, {"distance": -12, "taper": 10}, True),
    ("circle down -10", circle, {"distance": -12, "taper": -10}, True),
    ("rectangle +8", rectangle, {"distance": 10, "taper": 8}, True),
    ("rectangle -8", rectangle, {"distance": 10, "taper": -8}, True),
    (
        "rectangle symmetric +6",
        rectangle,
        {"direction": "symmetric", "distance": 12, "taper": 6},
        True,
    ),
    (
        "rectangle symmetric -6",
        rectangle,
        {"direction": "symmetric", "distance": 12, "taper": -6},
        True,
    ),
    (
        "rectangle symmetric half -6",
        rectangle,
        {"direction": "symmetric", "distance": 6, "measurement": "half", "taper": -6},
        True,
    ),
    (
        "circle two sides +6 / -9",
        circle,
        {"direction": "two_sides", "distance": 8, "distance2": 5, "taper": 6, "taper2": -9},
        True,
    ),
    (
        "rectangle two sides -6 / +9",
        rectangle,
        {"direction": "two_sides", "distance": 8, "distance2": 5, "taper": -6, "taper2": 9},
        True,
    ),
    (
        "rectangle two sides straight through",
        rectangle,
        {"direction": "two_sides", "distance": 8, "distance2": 5, "taper": 6, "taper2": -6},
        True,
    ),
    (
        "start offset +7",
        rectangle,
        {"start": "offset", "start_offset": 3, "distance": 6, "taper": 7},
        True,
    ),
    ("round hole +10", round_hole, {"distance": 12, "taper": 10}, True),
    ("round hole -10", round_hole, {"distance": 12, "taper": -10}, True),
    (
        "round hole symmetric -5",
        round_hole,
        {"direction": "symmetric", "distance": 12, "taper": -5},
        True,
    ),
    ("square hole +10", square_hole, {"distance": 12, "taper": 10}, True),
    ("square hole -10", square_hole, {"distance": 12, "taper": -10}, True),
    ("inward corner +10", ell, {"distance": 12, "taper": 10}, True),
    ("inward corner -10", ell, {"distance": 12, "taper": -10}, True),
    ("slot +10", slot, {"distance": 12, "taper": 10}, True),
    ("slot -10", slot, {"distance": 12, "taper": -10}, True),
    ("touching rectangles -8", touching, {"distance": 10, "taper": -8}, True),
    ("touching rectangles +8", touching, {"distance": 10, "taper": 8}, True),
    ("thin circle side1 +7", circle, {"thin": True, "distance": 6, "taper": 7}, True),
    (
        "thin circle centre -7",
        circle,
        {"thin": True, "distance": 6, "wall_location": "center", "taper": -7},
        True,
    ),
    ("thin round hole +7", round_hole, {"thin": True, "distance": 6, "taper": 7}, True),
    (
        "thin rectangle side2 -7",
        rectangle,
        {"thin": True, "distance": 6, "wall_location": "side2", "taper": -7},
        True,
    ),
    ("half disc untapered", half_disc, {"distance": 12}, True),
    ("half disc +10: no picture", half_disc, {"distance": 12, "taper": 10}, False),
    ("half disc -10: no picture", half_disc, {"distance": 12, "taper": -10}, False),
    # past where the 20 mm sides meet (10 tan 60 = 17.3 > 10): no picture
    ("rectangle -60: no picture", rectangle, {"distance": 10, "taper": -60}, False),
    # Fusion's holes (2026-12-17): every wall leans away from the material
    ("ring +10: the hole narrows", ring, {"distance": 10, "taper": 10}, True),
    ("ring -10: the hole widens", ring, {"distance": 10, "taper": -10}, True),
    ("ring +25: the hole would close, no picture", ring, {"distance": 10, "taper": 25}, False),
    ("ring symmetric +6", ring, {"direction": "symmetric", "distance": 12, "taper": 6}, True),
    (
        "ring two sides +6 / -9",
        ring,
        {"direction": "two_sides", "distance": 8, "distance2": 5, "taper": 6, "taper2": -9},
        True,
    ),
    ("thin ring side1 +7", ring, {"thin": True, "distance": 6, "taper": 7}, True),
    (
        "thin ring centre -7",
        ring,
        {"thin": True, "distance": 6, "wall_location": "center", "taper": -7},
        True,
    ),
    # far-apart parts of an outline growing into each other: no picture past where they meet
    ("mouth +16.7: still open", mouth, {"distance": 10, "taper": 16.7}, True),
    ("mouth +26.6: shut, no picture", mouth, {"distance": 10, "taper": 26.6}, False),
    ("two holes -16.7: apart", two_holes, {"distance": 10, "taper": -16.7}, True),
    (
        "two holes -26.6: into each other, no picture",
        two_holes,
        {"distance": 10, "taper": -26.6},
        False,
    ),
    (
        "round hole -21.8: into the outline, no picture",
        round_hole,
        {"distance": 10, "taper": -21.8},
        False,
    ),
    # an extrude made before 2026-12-17 keeps its rule (FreeCAD's Pad: the hole with the outline)
    (
        "ring +10 made before (Pad)",
        ring,
        {"distance": 10, "taper": 10, "hole_taper": "legacy"},
        True,
    ),
    (
        "thin ring +7 made before",
        ring,
        {"thin": True, "distance": 6, "taper": 7, "hole_taper": "legacy"},
        True,
    ),
]

LUCA = ("circle +15.7", "circle +27.1", "circle -15.7", "circle down +10", "circle down -10")

# Cuts into a 40 x 30 x 10 box, the profile on its top (the picture: what is taken away)
CUTS = [
    ("cut circle +10", circle, {"distance": -6, "taper": 10}, True),
    ("cut circle -10", circle, {"distance": -6, "taper": -10}, True),
    ("cut round hole -8", round_hole, {"distance": -6, "taper": -8}, True),
    ("cut ring +10", ring, {"distance": -6, "taper": 10}, True),
]

# Two rectangles that share a side, drawn in two sketches (2026-12-17): taken together they
# must build what the same two areas drawn in one sketch build (Fusion: one region, the taper
# leans its outline), and the picture must be the one-sketch picture. Picked whole (a design
# step's more_profiles, a script) the hidden profile binder joined both sketches' lines into
# one face whose outline ran up the shared side and back down it, and every taper failed
# ("too steep"); picked by their areas (as the dialog picks) they built.
LEFT = [(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)]
RIGHT = [(10, 0, 0), (25, 0, 0), (25, 10, 0), (10, 10, 0)]


def both_areas(sk):
    """The reference: the same two areas in one sketch (a 25 x 10 rectangle cut at x = 10)."""
    _poly(sk, [(0, 0, 0), (25, 0, 0), (25, 10, 0), (0, 10, 0)])
    sk.addGeometry(Part.LineSegment(V(10, 0, 0), V(10, 10, 0)))


# (label, options[, the picture shows it]); join and cut go on a 40 x 30 x 10 box, the
# sketches on its top
TWO_SKETCHES = [
    ("one side +5", {"distance": 10, "taper": 5}),
    ("one side -5", {"distance": 10, "taper": -5}),
    ("symmetric +5", {"direction": "symmetric", "distance": 12, "taper": 5}),
    ("symmetric -5", {"direction": "symmetric", "distance": 12, "taper": -5}),
    (
        "two sides +5 / -5",
        {"direction": "two_sides", "distance": 8, "distance2": 5, "taper": 5, "taper2": -5},
    ),
    (
        "two sides -5 / +5",
        {"direction": "two_sides", "distance": 8, "distance2": 5, "taper": -5, "taper2": 5},
    ),
    ("join +5", {"operation": "join", "distance": 6, "taper": 5}),
    ("join -5", {"operation": "join", "distance": 6, "taper": -5}),
    ("cut +5", {"operation": "cut", "distance": -6, "taper": 5}),
    ("cut -5", {"operation": "cut", "distance": -6, "taper": -5}),
    # Thin walls (one per area, not joined): where a taper leans the two areas' walls into
    # each other (inside +5, centre +5 and -5, outside -5) the joined solid has no line where
    # each wall's own outline is, so there is no picture (ExtrudePicture.crossing: the
    # dialog's exact preview follows on pauses); until 2026-12-17 it drew those lines.
    ("thin -5", {"thin": True, "wall_thickness": 1, "distance": 6, "taper": -5}),
    ("thin +5 outside", {"thin": True, "wall_location": "side2", "distance": 6, "taper": 5}),
    ("thin +5: no picture", {"thin": True, "wall_thickness": 1, "distance": 6, "taper": 5}, False),
    (
        "thin +5 centre: no picture",
        {"thin": True, "wall_location": "center", "distance": 6, "taper": 5},
        False,
    ),
    (
        "thin -5 centre: no picture",
        {"thin": True, "wall_location": "center", "distance": 6, "taper": -5},
        False,
    ),
    (
        "thin -5 outside: no picture",
        {"thin": True, "wall_location": "side2", "distance": 6, "taper": -5},
        False,
    ),
]
PICKS = ("whole", "areas")  # how the two sketches are picked


# -- checking -----------------------------------------------------------------------------------
def _dist(shape, q):
    return shape.distToShape(Part.Vertex(V(*q)))[0]


def _picture(profiles, opts):
    from fission180 import extrude
    from fission180 import live_shapes as ls

    o = extrude.options_with_defaults(opts)
    merged = bool(extrude.tapers_as_one(profiles, o))
    if hasattr(ls, "extrude_picture"):
        return ls.extrude_picture(profiles, o, merged)
    # (before 2026-12-17)
    sign = extrude._sign1(profiles, o)
    start = extrude.start_offset_of(profiles, o) * sign
    pic = ls.ExtrudePicture(
        extrude.section_faces(profiles, o), extrude.profile_normal(profiles) * sign
    )
    return pic, {"ends": ls.extrude_ends(o, start)}


def _polylines(pic, values):
    """The picture's lines at the values: [(their groups, their points)]."""
    _faces, lines = pic.points_at(values)
    found, at = [], 0
    for count in pic.lines:
        found.append((set(pic.lg[at : at + count]), lines[at : at + count]))
        at += count
    return found


def _rulings(pic, values):
    """The middles of the pieces of the picture's corner lines (from one end to the other,
    through the profile's plane): on the side faces."""
    found = []
    for groups, line in _polylines(pic, values):
        if len(groups) > 1:
            for a, b in zip(line, line[1:]):
                found.append(tuple(0.5 * (a[i] + b[i]) for i in range(3)))
    return found


def _far_outline(pic, values):
    """The picture's outline at its far end (along its normal) as polygons."""
    found = []
    for groups, line in _polylines(pic, values):
        if groups == {pic.END1} and len(line) > 1:
            found.append(Part.makePolygon([V(*q) for q in line]))
    return Part.Compound(found)


def _far_rim(exact, normal):
    """Points along the edges of the exact prism's far end (the furthest along the normal)."""
    n = V(*normal)
    top = max(v.Point.dot(n) for v in exact.Vertexes)
    found = []
    for e in exact.Edges:
        pts = e.discretize(24)
        if all(abs(p.dot(n) - top) < 1e-6 for p in pts):
            found += [(p.x, p.y, p.z) for p in pts]
    return found


def radius(label, profiles, opts, exact):
    """Luca's circle (radius 10, one side): the far end's radius in the picture and in the
    extrusion, against 10 + distance x tan(taper) worked out here (positive widens)."""
    pic, values = _picture(profiles, opts)
    _faces, lines = pic.points_at(values)
    n = V(*pic.normal)
    far = [V(*q) for q in lines if abs(V(*q).dot(n) - abs(opts["distance"])) < 1e-6]
    drawn = max([math.hypot(q.x, q.y) for q in far] or [0.0])
    top = [f for f in exact.Faces if abs(f.CenterOfMass.dot(n) - abs(opts["distance"])) < 1e-6]
    built = max(
        [e.Curve.Radius for f in top for e in f.Edges if hasattr(e.Curve, "Radius")] or [0.0]
    )
    want = 10.0 + abs(opts["distance"]) * math.tan(math.radians(opts["taper"]))
    _say("radius %s: picture %.9f built %.9f want %.9f" % (label, drawn, built, want))


def corners(label, profiles, opts):
    """The picture's lines along the sides, face by face: one at every corner of the face
    (an edge that runs against its loop, as in FreeCAD's sketch areas, gave one corner two
    lines and the corner at its other end none until 2026-12-17). Prints "taper picture
    corners <label>: drawn <n> want <n> twice <n>" (want: the faces' corners)."""
    from fission180 import extrude, extrude_prism
    from fission180 import live_shapes as ls

    o = extrude.options_with_defaults(opts)
    faces = extrude.section_faces(profiles, o)
    if extrude.tapers_as_one(profiles, o) and len(faces) > 1:
        faces = extrude_prism.merged_faces(faces)
    normal = extrude.profile_normal(profiles) * extrude._sign1(profiles, o)
    values = ls.extrude_picture_values(profiles, o)
    drawn = want = twice = 0
    for face in faces:
        pic = ls.ExtrudePicture([face], normal)
        found = [
            tuple(round(c, 7) for q in line for c in q)
            for groups, line in _polylines(pic, values)
            if len(groups) > 1
        ]
        drawn += len(found)
        twice += len(found) - len(set(found))
        points = []
        for v in face.Vertexes:
            if all((v.Point - p).Length > 1e-6 for p in points):
                points.append(v.Point)
        want += len(points)
    _say("corners %s: drawn %d want %d twice %d" % (label, drawn, want, twice))


def check(label, profiles, opts, exact, want):
    if want:
        corners(label, profiles, opts)
    pic, values = _picture(profiles, opts)
    fits = pic.fits(values) if hasattr(pic, "fits") else True
    if fits and hasattr(pic, "trouble"):
        fits = pic.trouble(values) is None  # (what live_stop stops the picture for)
    faces, lines = pic.points_at(values)
    surface = Part.Compound(exact.Faces)
    edges = Part.Compound(exact.Edges)
    w_faces = w_edges = w_rule = w_far = 0.0
    if fits:
        w_faces = max([_dist(surface, q) for q in faces + lines] or [1e9])
        w_edges = max([_dist(edges, q) for q in lines] or [1e9])
        w_rule = max([_dist(surface, q) for q in _rulings(pic, values)] or [1e9])
        outline = _far_outline(pic, values)
        rim = _far_rim(exact, pic.normal)
        w_far = max([_dist(outline, q) for q in rim] or [1e9]) if outline.Edges else 1e9
    _say(
        "%s: fits %s want %s faces %.9f edges %.9f rulings %.9f far %.9f sag %.9f over %d points"
        % (
            label,
            "yes" if fits else "no",
            "yes" if want else "no",
            w_faces,
            w_edges,
            w_rule,
            w_far,
            pic.deflection,
            len(faces) + len(lines),
        )
    )


def _sketch(doc, body, make, z=0.0):
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.Placement = App.Placement(V(0, 0, z), App.Rotation())
    make(sk)
    doc.recompute()
    return sk


def run_cases():
    from fission180 import extrude

    n = 0
    for label, make, opts, want in CASES:
        doc = App.newDocument("TaperPicture")
        try:
            body = doc.addObject("PartDesign::Body", "Body")
            sk = _sketch(doc, body, make)
            profiles = [(sk, "")]
            if getattr(make, "areas", False):
                profiles = [(sk, name) for name, _face in extrude.regions(sk)]
            opts = dict({"operation": "new_body"}, **opts)
            if want:
                feat = extrude.build(profiles, opts, hide=False)
                doc.recompute()
                exact = feat.Shape
            else:
                exact = Part.makeBox(1, 1, 1)  # (not drawn: nothing to compare)
            check(label, profiles, opts, exact, want)
            if label in LUCA:
                radius(label, profiles, opts, exact)
            n += 1
        except Exception as exc:
            _say("ERROR %s: %s" % (label, exc))
        finally:
            App.closeDocument(doc.Name)
    for label, make, opts, want in CUTS:
        doc = App.newDocument("TaperPictureCut")
        try:
            body = doc.addObject("PartDesign::Body", "Body")
            base = _sketch(
                doc,
                body,
                lambda s: _poly(s, [(-20, -15, 0), (20, -15, 0), (20, 15, 0), (-20, 15, 0)]),
            )
            extrude.build([(base, "")], {"operation": "new_body", "distance": 10}, hide=False)
            doc.recompute()
            sk = _sketch(doc, body, make, z=10.0)
            if make is round_hole:  # (centred on the box)
                sk.Placement = App.Placement(V(-15, -10, 10), App.Rotation())
                doc.recompute()
            profiles = [(sk, "")]
            opts = dict({"operation": "cut"}, **opts)
            feat = extrude.build(profiles, opts, hide=False)
            doc.recompute()
            exact = extrude.tool_shape(feat)  # (a Pocket's AddSubShape, or the own feature's)
            check(label + " [%s]" % feat.TypeId.split("::")[-1], profiles, opts, exact, want)
            n += 1
        except Exception as exc:
            _say("ERROR %s: %s" % (label, exc))
        finally:
            App.closeDocument(doc.Name)
    return n


def _tool(feat, body):
    """The solid an extrude sweeps (global coordinates): Fission 180's own feature keeps it
    (Proxy.tool), a Pad / Pocket in AddSubShape; None when it was not built."""
    shape = getattr(getattr(feat, "Proxy", None), "tool", None)
    if shape is None and "AddSubShape" in feat.PropertiesList:
        shape = feat.AddSubShape
    if shape is None or shape.isNull():
        return None
    shape = shape.copy()
    shape.Placement = body.getGlobalPlacement().multiply(shape.Placement)
    return shape


def _outline(pic, values):
    """All the picture's lines at the values, as one compound of polylines."""
    return Part.Compound(
        [
            Part.makePolygon([V(*q) for q in line])
            for _groups, line in _polylines(pic, values)
            if len(line) > 1
        ]
    )


def _outlines_apart(a, b):
    """How far apart two pictures' lines are: the largest distance from a point of either
    to the other (mm; 1e9 when one has none)."""
    if not a.Edges or not b.Edges:
        return 1e9
    worst = 0.0
    for one, other in ((a, b), (b, a)):
        for edge in one.Edges:
            for p in edge.discretize(6):
                worst = max(worst, other.distToShape(Part.Vertex(p))[0])
    return worst


def _two_sketch_build(label, opts, pick):
    """Builds the case with the two areas in one sketch (pick "one") or in two sketches
    picked whole / by their areas: (result shape or None, swept solid or None, profiles,
    options, a note, the document: the caller closes it)."""
    doc = App.newDocument("TwoSketches")
    try:
        return _two_sketch_steps(doc, opts, pick) + (doc,)
    except Exception:
        App.closeDocument(doc.Name)
        raise


def _two_sketch_steps(doc, opts, pick):
    from fission180 import extrude

    body = doc.addObject("PartDesign::Body", "Body")
    z = 0.0
    if opts.get("operation") in ("join", "cut"):
        base = _sketch(
            doc, body, lambda s: _poly(s, [(-10, -10, 0), (30, -10, 0), (30, 20, 0), (-10, 20, 0)])
        )
        extrude.build([(base, "")], {"operation": "new_body", "distance": 10}, hide=False)
        doc.recompute()
        z = 10.0
    if pick == "one":
        sk = _sketch(doc, body, both_areas, z=z)
        profiles = [(sk, name) for name, _face in extrude.regions(sk)]
    else:
        a = _sketch(doc, body, lambda s: _poly(s, LEFT), z=z)
        b = _sketch(doc, body, lambda s: _poly(s, RIGHT), z=z)
        if pick == "whole":
            profiles = [(a, ""), (b, "")]
        else:
            profiles = [(a, "InternalFace1"), (b, "InternalFace1")]
    opts = dict({"operation": "new_body"}, **opts)
    feat = extrude.build(profiles, opts, hide=False)
    doc.recompute()
    shape = feat.Shape
    if shape.isNull() or not shape.Solids or not shape.isValid():
        return None, None, profiles, opts, "not built (%s)" % ", ".join(feat.State)
    return shape.copy(), _tool(feat, body), profiles, opts, feat.TypeId


def run_two_sketches():
    """Each TWO_SKETCHES case three ways: the two areas in one sketch (the reference) and the
    two sketches picked whole and by their areas. Prints per two-sketch build "taper picture
    two sketches <label> [<pick>]: built <yes|no> volume <mm3> one <mm3> faces <n> one <n>
    apart <mm3> picture <mm>" (apart: what the result and the reference do not share;
    picture: how far its live picture's lines are from the reference's), and checks every
    picture against the solid swept (the usual case line). Returns the number of those."""
    n = 0
    for label, opts, *shown in TWO_SKETCHES:
        want = shown[0] if shown else True
        ref = None
        try:
            ref = _two_sketch_build(label, opts, "one")
            shape0, tool0, profiles0, opts0, _kind0, _doc0 = ref
            if shape0 is None:
                _say("ERROR two sketches %s: the one-sketch build failed" % label)
                continue
            check("two sketches %s [one sketch]" % label, profiles0, opts0, tool0, want)
            n += 1
            pic0, values0 = _picture(profiles0, opts0)
            outline0 = _outline(pic0, values0)
            for pick in PICKS:
                built = None
                try:
                    built = _two_sketch_build(label, opts, pick)
                    shape, tool, profiles, full, kind, _doc = built
                    what = "two sketches %s [%s]" % (label, pick)
                    if shape is None:
                        _say(
                            "%s: built no volume 0 one %.9f faces 0 one %d apart 1e9 "
                            "picture 1e9 (%s)" % (what, shape0.Volume, len(shape0.Faces), kind)
                        )
                        continue
                    apart = shape.cut(shape0).Volume + shape0.cut(shape).Volume
                    pic, values = _picture(profiles, full)
                    drawn = _outlines_apart(_outline(pic, values), outline0)
                    _say(
                        "%s: built yes volume %.9f one %.9f faces %d one %d apart %.9f "
                        "picture %.9f (%s)"
                        % (
                            what,
                            shape.Volume,
                            shape0.Volume,
                            len(shape.Faces),
                            len(shape0.Faces),
                            apart,
                            drawn,
                            kind,
                        )
                    )
                    check(what, profiles, full, tool, want)
                    n += 1
                except Exception as exc:
                    _say("ERROR two sketches %s [%s]: %s" % (label, pick, exc))
                finally:
                    if built is not None:
                        App.closeDocument(built[-1].Name)
        except Exception as exc:
            _say("ERROR two sketches %s: %s" % (label, exc))
        finally:
            if ref is not None:
                App.closeDocument(ref[-1].Name)
    return n


def main():
    n = 0
    try:
        n = run_cases()
    except Exception as exc:
        _say("ERROR run: %s" % exc)
    try:
        n += run_two_sketches()
    except Exception as exc:
        _say("ERROR two sketches: %s" % exc)
    _say("done %d" % n)
