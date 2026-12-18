# SPDX-License-Identifier: LGPL-2.1-or-later
"""How a taper moves the holes of an extruded profile, in real FreeCAD without a window.

Fusion's taper is a mold's draft: every wall leans away from the material, so a hole's wall
leans the other way from the outline's (checked in Fusion by Luca, 2026-12-17: a ring
extruded up with a positive taper widens outside and its hole gets smaller; Autodesk
Community: "Extrude Taper option odd behavior!", "extrude taper strangeness"): a widening
taper narrows the holes, a narrowing one widens them, and a hole that would close is refused.
FreeCAD's Pad tapers a hole the same way as the outline; Fission 180 did too until 2026-12-17.
Extrudes made before keep their rule (hole_taper "legacy"), so an old design opens, and edits,
unchanged.

    freecadcmd -c "from Fission180Tests.headless import extrude_taper_holes_check as c; c.main()"

Prints "[Fission 180] taper holes <case>: <what> got <number> want <number>" (want worked
out here by hand: frustums, prismatoids), "[Fission 180] taper holes <case>: refused <words>"
or "... built" for a refusal expected, and "[Fission 180] taper holes done <cases>".
Fission180Tests/unit/test_extrude_taper_holes_freecad.py runs it and checks the lines.
"""

import math
import os
import shutil
import tempfile

import FreeCAD as App
import Part

V = App.Vector
T = lambda deg: math.tan(math.radians(deg))  # noqa: E731


def _say(text):
    print("[Fission 180] taper holes %s" % text, flush=True)


def _num(case, what, got, want):
    _say("%s: %s got %.9f want %.9f" % (case, what, got, want))


def cone(r0, r1, h):
    return math.pi * h / 3.0 * (r0 * r0 + r0 * r1 + r1 * r1)


def prismatoid(a, b, d, h):
    """An a x b rectangle whose sides all move out by d over h (Simpson: exact)."""
    return h / 6.0 * (a * b + 4.0 * (a + d) * (b + d) + (a + 2 * d) * (b + 2 * d))


# -- profiles -----------------------------------------------------------------------------------
def _poly(sk, pts):
    for i in range(len(pts)):
        sk.addGeometry(Part.LineSegment(V(*pts[i]), V(*pts[(i + 1) % len(pts)])))


def ring(sk):
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10))
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 4))


def square_hole(sk):
    _poly(sk, [(-15, -10, 0), (15, -10, 0), (15, 10, 0), (-15, 10, 0)])
    _poly(sk, [(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0)])


def _new(name="TaperHoles"):
    from fission180 import extrude  # noqa: F401 (the module the steps need)

    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    return doc, body


def _sketch(doc, body, make, z=0.0):
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.Placement = App.Placement(V(0, 0, z), App.Rotation())
    make(sk)
    doc.recompute()
    return sk


def _radii_at(shape, z):
    """The radii of the circles of the shape's edges at height z, smallest first."""
    found = set()
    for e in shape.Edges:
        if all(abs(v.Point.z - z) < 1e-6 for v in e.Vertexes) and hasattr(e.Curve, "Radius"):
            found.add(round(e.Curve.Radius, 9))
    return sorted(found)


def _build(doc, profiles, opts):
    from fission180 import extrude

    feat = extrude.build(profiles, dict({"operation": "new_body"}, **opts), hide=False)
    doc.recompute()
    return feat


def _kind(feat):
    from fission180 import extrude

    return "own feature" if extrude.is_intersect(feat) else feat.TypeId


def _refused(case, doc, profiles, opts):
    from fission180 import extrude, preview

    try:
        feat = _build(doc, profiles, opts)
        text = preview.failure(feat) if feat.Shape.isNull() else ""
    except extrude.ExtrudeError as exc:
        text = str(exc)
    _say("%s: %s" % (case, ("refused " + text) if text else "built"))


# -- the cases ----------------------------------------------------------------------------------
def ring_cases():
    n = 0
    for case, taper in (("ring +10", 10.0), ("ring -10", -10.0)):
        doc, body = _new()
        sk = _sketch(doc, body, ring)
        feat = _build(doc, [(sk, "")], {"distance": 10, "taper": taper})
        d = 10.0 * T(taper)
        hole, outer = _radii_at(feat.Shape, 10.0)
        _num(case, "the hole's far radius", hole, 4.0 - d)
        _num(case, "the outline's far radius", outer, 10.0 + d)
        _num(case, "volume", feat.Shape.Volume, cone(10, 10 + d, 10) - cone(4, 4 - d, 10))
        _say("%s: kind %s" % (case, _kind(feat)))
        App.closeDocument(doc.Name)
        n += 1
    doc, body = _new()
    sk = _sketch(doc, body, square_hole)
    feat = _build(doc, [(sk, "")], {"distance": 10, "taper": 8})
    d = 10.0 * T(8.0)
    want = prismatoid(30, 20, d, 10) - prismatoid(10, 10, -d, 10)
    _num("square hole +8", "volume", feat.Shape.Volume, want)
    App.closeDocument(doc.Name)
    doc, body = _new()
    sk = _sketch(doc, body, square_hole)
    feat = _build(doc, [(sk, "")], {"distance": 10, "taper": -8})
    want = prismatoid(30, 20, -d, 10) - prismatoid(10, 10, d, 10)
    _num("square hole -8", "volume", feat.Shape.Volume, want)
    App.closeDocument(doc.Name)
    return n + 2


def side_cases():
    n = 0
    doc, body = _new()
    sk = _sketch(doc, body, ring)
    feat = _build(doc, [(sk, "")], {"direction": "symmetric", "distance": 12, "taper": 6})
    d = 6.0 * T(6.0)
    _num(
        "ring symmetric +6",
        "volume",
        feat.Shape.Volume,
        2 * (cone(10, 10 + d, 6) - cone(4, 4 - d, 6)),
    )
    App.closeDocument(doc.Name)
    n += 1
    doc, body = _new()
    sk = _sketch(doc, body, ring)
    opts = {"direction": "two_sides", "distance": 8, "distance2": 5, "taper": 6, "taper2": -9}
    feat = _build(doc, [(sk, "")], opts)
    d1, d2 = 8.0 * T(6.0), 5.0 * T(-9.0)
    want = cone(10, 10 + d1, 8) - cone(4, 4 - d1, 8) + cone(10, 10 + d2, 5) - cone(4, 4 - d2, 5)
    _num("ring two sides +6 / -9", "volume", feat.Shape.Volume, want)
    App.closeDocument(doc.Name)
    n += 1
    # thin: the wall along the outline leans out, the one along the hole into the hole
    doc, body = _new()
    sk = _sketch(doc, body, ring)
    feat = _build(doc, [(sk, "")], {"thin": True, "distance": 6, "wall_thickness": 1, "taper": 7})
    d = 6.0 * T(7.0)
    radii = _radii_at(feat.Shape, 6.0)
    _num("thin ring +7", "the hole's wall, inside, far radius", radii[0], 4.0 - d)
    _num("thin ring +7", "the hole's wall, outside, far radius", radii[1], 5.0 - d)
    _num("thin ring +7", "the outline's wall, inside, far radius", radii[2], 9.0 + d)
    _num("thin ring +7", "the outline's wall, outside, far radius", radii[3], 10.0 + d)
    want = cone(10, 10 + d, 6) - cone(9, 9 + d, 6) + cone(5, 5 - d, 6) - cone(4, 4 - d, 6)
    _num("thin ring +7", "volume", feat.Shape.Volume, want)
    App.closeDocument(doc.Name)
    n += 1
    # a cut into a 40 x 40 x 10 block, from its top, widening as it goes down
    doc, body = _new()
    base = _sketch(
        doc, body, lambda s: _poly(s, [(-20, -20, 0), (20, -20, 0), (20, 20, 0), (-20, 20, 0)])
    )
    _build(doc, [(base, "")], {"distance": 10})
    sk = _sketch(doc, body, ring, z=10.0)
    feat = _build(doc, [(sk, "")], {"operation": "cut", "distance": -6, "taper": 10})
    d = 6.0 * T(10.0)
    want = 16000.0 - (cone(10, 10 + d, 6) - cone(4, 4 - d, 6))
    _num("cut ring +10 into a block", "volume", feat.Shape.Volume, want)
    App.closeDocument(doc.Name)
    n += 1
    return n


def limit_cases():
    """A hole that closes is refused (Length), also on the way to an object; one that closes
    only past the object is built (the sweep to the object is longer than the extrusion)."""
    n = 0
    doc, body = _new()
    sk = _sketch(doc, body, ring)
    _refused("ring +25 over 10: the hole closes", doc, [(sk, "")], {"distance": 10, "taper": 25})
    App.closeDocument(doc.Name)
    n += 1
    for case, z, works in (
        ("ring +10 to a block 10 above", 10.0, True),
        ("ring +10 to a block 30 above: the hole closes", 30.0, False),
    ):
        doc, body = _new()
        sk = _sketch(doc, body, ring)
        other = doc.addObject("PartDesign::Body", "Block")
        bs = other.newObject("Sketcher::SketchObject", "BlockSketch")
        bs.Placement = App.Placement(V(0, 0, z), App.Rotation())
        _poly(bs, [(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)])
        doc.recompute()
        from fission180 import extrude

        extrude.build([(bs, "")], {"operation": "new_body", "distance": 5}, hide=False)
        doc.recompute()
        block = doc.getObject("Block")
        bottom = [
            "Face%d" % i
            for i, f in enumerate(block.Shape.Faces, 1)
            if abs(f.CenterOfMass.z - z) < 1e-6
        ][0]
        opts = {
            "distance": 10,
            "taper": 10,
            "extent": "to_object",
            "extent_object": (block, bottom),
        }
        if works:
            feat = _build(doc, [(sk, "")], opts)
            d = z * T(10.0)
            hole, outer = _radii_at(feat.Shape, z)
            _num(case, "the hole's far radius", hole, 4.0 - d)
            _num(case, "volume", feat.Shape.Volume, cone(10, 10 + d, z) - cone(4, 4 - d, z))
        else:
            _refused(case, doc, [(sk, "")], opts)
        App.closeDocument(doc.Name)
        n += 1
    return n


def through_cases():
    """A ring cut through All from a block's top, widening as it goes down: the sweep runs
    past the block, its hole closing out there is no matter; in a block deeper than where
    the hole closes it is refused."""
    n = 0
    for case, depth, works in (
        ("ring +10 cut through All of a 10 mm block", 10.0, True),
        ("ring +10 cut through All of a 30 mm block: the hole closes", 30.0, False),
    ):
        doc, body = _new()
        base = _sketch(
            doc, body, lambda s: _poly(s, [(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)])
        )
        _build(doc, [(base, "")], {"distance": depth})
        sk = _sketch(doc, body, ring, z=depth)
        opts = {"operation": "cut", "distance": -1, "extent": "all", "taper": 10}
        if works:
            feat = _build(doc, [(sk, "")], opts)
            d = depth * T(10.0)
            want = 3600.0 * depth - (cone(10, 10 + d, depth) - cone(4, 4 - d, depth))
            _num(case, "volume", feat.Shape.Volume, want)
        else:
            _refused(case, doc, [(sk, "")], opts)
        App.closeDocument(doc.Name)
        n += 1
    return n


def _save_reopen(doc, folder, name):
    path = os.path.join(folder, name + ".FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    return App.openDocument(path)


def _make_old(feat):
    """The extrude as a version before 2026-12-17 saved it: no hole rule in its stored
    options, and Fission 180's own feature without its HoleTaper property."""
    from fission180 import extrude

    meta = extrude.load_meta(feat)
    meta.pop("hole_taper", None)
    extrude._save_meta(feat, meta)
    if "HoleTaper" in feat.PropertiesList:
        feat.removeProperty("HoleTaper")


def old_file_cases():
    """An old design opens unchanged, and editing one of its extrudes keeps its rule; a new
    one keeps the new rule after a save too."""
    from fission180 import extrude

    folder = tempfile.mkdtemp(prefix="fission180-taper-holes-")
    n = 0
    try:
        for case, opts in (
            ("old Pad, ring +10", {"distance": 10, "taper": 10, "hole_taper": "legacy"}),
            ("old thin ring +7", {"thin": True, "distance": 6, "taper": 7, "hole_taper": "legacy"}),
            ("new ring +10", {"distance": 10, "taper": 10}),
        ):
            doc, body = _new("TaperHolesFile%d" % n)
            sk = _sketch(doc, body, ring)
            feat = _build(doc, [(sk, "")], opts)
            new_rule = opts.get("hole_taper", "fusion") == "fusion"
            if not new_rule:
                _make_old(feat)
                doc.recompute()
            before = feat.Shape.Volume
            name = feat.Name
            doc = _save_reopen(doc, folder, "case%d" % n)
            feat = doc.getObject(name)
            doc.recompute()
            _num(case, "volume after reopening", feat.Shape.Volume, before)
            profiles, read = extrude.read(feat)
            _say("%s: rule %s" % (case, read["hole_taper"]))
            _say("%s: kind %s" % (case, _kind(feat)))
            # edited (as the dialog's OK does): only the distance changes
            read["distance"] = 12.0 if not read.get("thin") else 8.0
            feat = extrude.build(profiles, read, feature=feat, hide=False)
            doc.recompute()
            length = read["distance"]
            d = length * T(read["taper"])
            if read.get("thin"):
                # (the old rule: each loop as OpenCASCADE offsets it; the same steps built now)
                doc2, body2 = _new("TaperHolesRef%d" % n)
                sk2 = _sketch(doc2, body2, ring)
                ref = _build(doc2, [(sk2, "")], dict(opts, distance=length))
                want = ref.Shape.Volume
                App.closeDocument(doc2.Name)
            elif new_rule:
                want = cone(10, 10 + d, length) - cone(4, 4 - d, length)
            else:
                want = cone(10, 10 + d, length) - cone(4, 4 + d, length)  # (with the outline)
            _num(case, "volume after an edit", feat.Shape.Volume, want)
            _say("%s: edited rule %s" % (case, extrude.read(feat)[1]["hole_taper"]))
            App.closeDocument(doc.Name)
            n += 1
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return n


def main():
    n = 0
    for part in (ring_cases, side_cases, limit_cases, through_cases, old_file_cases):
        try:
            n += part()
        except Exception as exc:
            import traceback

            _say("ERROR %s: %s %s" % (part.__name__, exc, traceback.format_exc()))
    _say("done %d" % n)
