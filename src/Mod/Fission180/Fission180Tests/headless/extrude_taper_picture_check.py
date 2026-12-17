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
rim against the picture's far outline, both ways) and at the end "[Fission 180] taper picture
done <cases>". Fission180Tests/unit/test_extrude_taper_picture_freecad.py runs it and checks
the lines. Older pictures without fits()/extrude_values (before 2026-12-17) are checked too,
so the same run shows the old fault.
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


def check(label, profiles, opts, exact, want):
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


def main():
    n = 0
    try:
        n = run_cases()
    except Exception as exc:
        _say("ERROR run: %s" % exc)
    _say("done %d" % n)
