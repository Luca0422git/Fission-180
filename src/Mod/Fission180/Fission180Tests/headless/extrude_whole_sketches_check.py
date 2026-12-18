# SPDX-License-Identifier: LGPL-2.1-or-later
"""Whole sketches whose loops share a side, extruded together (2026-12-17), in real FreeCAD
without a window: two sketches side by side, an L of three sketches, and the same loops drawn
in one sketch, each taken whole (as a design step's more_profiles takes them), against the
same areas of one sketch picked one by one (the reference).

FreeCAD's hidden profile binder chained the lines of all the whole sketches it carried into
one outline before making the face, so the face ran up a shared side and back down it, and
FreeCAD's Pad / Pocket extruded it as it was: 10 faces instead of 6 and self-intersecting,
invalid for Symmetric and Two Sides, a Pocket that cut nothing (16000 mm3 left of 16000). One
sketch whose own loops share a side made the same face. Now the binder keeps each sketch's
own lines (MakeFace off) and the Pad / Pocket stay, built from proper faces; one sketch whose
own loops share a side is built by Fission 180's own extrude feature (extrude.split_profiles).

    freecadcmd -c "from Fission180Tests.headless import extrude_whole_sketches_check as c; c.main()"

Prints per case "[Fission 180] whole sketches <label>: built <yes|no> kind <type> volume
<mm3> ref <mm3> faces <n> ref <n> apart <mm3> check <ok|fails>" (apart: what the two solids
do not share; check: OpenCASCADE's full check), and for the design saved before the fix
(fixtures/extrude_whole_sketches_v1.FCStd) "[Fission 180] whole sketches file <body>
<stage>: volume <mm3> faces <n> solids <n> check <ok|fails> makeface <yes|no|->" at the
stages opened, recomputed, rebuilt (built again through Fission 180, as a design step's
edit does), reopened (saved and opened again); then "[Fission 180] whole sketches done <n>".
Fission180Tests/unit/test_extrude_whole_sketches_freecad.py runs it and checks the lines.
"""

import os
import tempfile

import FreeCAD as App
import Part

V = App.Vector
HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(os.path.dirname(HERE), "fixtures", "extrude_whole_sketches_v1.FCStd")

A = [(0, 0), (10, 0), (10, 10), (0, 10)]
B = [(10, 0), (25, 0), (25, 10), (10, 10)]
C = [(0, 10), (10, 10), (10, 20), (0, 20)]
LAYOUTS = [("two", [A, B]), ("L", [A, B, C])]
# (label, options); join, cut and intersect go on a 40 x 40 x 10 box (x, y -10 .. 30)
CASES = [
    ("new body", {"operation": "new_body"}),
    ("join", {"operation": "join"}),
    ("cut", {"operation": "cut", "distance": -4}),
    ("intersect", {"operation": "intersect"}),
    ("symmetric", {"operation": "new_body", "direction": "symmetric", "distance": 12}),
    ("two sides", {"operation": "new_body", "direction": "two_sides", "distance2": 4}),
    ("taper +5", {"operation": "new_body", "taper": 5}),
    ("thin", {"operation": "new_body", "thin": True, "wall_thickness": 1}),
]
PICKS = ("sketches", "one sketch")  # each loop its own sketch, or all loops in one sketch


def _say(text):
    print("[Fission 180] whole sketches %s" % text, flush=True)


def _poly(sk, pts):
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))


def _sketch(body, rects, z):
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.Placement = App.Placement(V(0, 0, z), App.Rotation())
    for rect in rects:
        _poly(sk, rect)
    return sk


def _checked(shape):
    try:
        shape.check(True)
        return "ok"
    except Exception:
        return "fails"


def _build(rects, opts, pick):
    """(document, feature): the loops extruded with `opts`; pick "areas" (the reference: one
    sketch, its areas), "sketches" (one whole sketch per loop) or "one sketch" (whole)."""
    from fission180 import extrude

    doc = App.newDocument("WholeSketches")
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        z = 0.0
        if opts["operation"] in ("join", "cut", "intersect"):
            base = _sketch(body, [[(-10, -10), (30, -10), (30, 30), (-10, 30)]], 0.0)
            doc.recompute()
            extrude.build([(base, "")], {"operation": "new_body", "distance": 10}, hide=False)
            doc.recompute()
            z = 5.0 if opts["operation"] == "intersect" else 10.0
        if pick == "sketches":
            profiles = [(_sketch(body, [rect], z), "") for rect in rects]
            doc.recompute()
        else:
            sk = _sketch(body, rects, z)
            doc.recompute()
            if pick == "areas":
                profiles = [(sk, name) for name, _face in extrude.regions(sk)]
            else:
                profiles = [(sk, "")]
        feat = extrude.build(profiles, dict({"distance": 10}, **opts), hide=False)
        doc.recompute()
        return doc, feat
    except Exception:
        App.closeDocument(doc.Name)
        raise


def run_cases():
    n = 0
    for layout, rects in LAYOUTS:
        for label, opts in CASES:
            ref_doc = None
            try:
                ref_doc, ref_feat = _build(rects, opts, "areas")
                ref = ref_feat.Shape.copy()
                for pick in PICKS:
                    what = "%s %s [%s]" % (layout, label, pick)
                    doc = None
                    try:
                        doc, feat = _build(rects, opts, pick)
                        shape = feat.Shape
                        kind = feat.TypeId.split("::")[-1]
                        if shape.isNull() or not shape.Solids:
                            _say(
                                "%s: built no kind %s volume 0 ref %.9f faces 0 ref %d apart "
                                "1e9 check fails" % (what, kind, ref.Volume, len(ref.Faces))
                            )
                        else:
                            apart = shape.cut(ref).Volume + ref.cut(shape).Volume
                            _say(
                                "%s: built yes kind %s volume %.9f ref %.9f faces %d ref %d "
                                "apart %.9f check %s"
                                % (
                                    what,
                                    kind,
                                    shape.Volume,
                                    ref.Volume,
                                    len(shape.Faces),
                                    len(ref.Faces),
                                    apart,
                                    _checked(shape),
                                )
                            )
                        n += 1
                    except Exception as exc:
                        _say("ERROR %s: %s" % (what, exc))
                    finally:
                        if doc is not None:
                            App.closeDocument(doc.Name)
            except Exception as exc:
                _say("ERROR %s %s: %s" % (layout, label, exc))
            finally:
                if ref_doc is not None:
                    App.closeDocument(ref_doc.Name)
    return n


# -- a design saved before the fix ----------------------------------------------------------
def _report(doc, stage):
    from fission180 import extrude

    for name in ("PadTwo", "PocketTwo", "TaperTwo"):
        body = doc.getObject(name)
        feats = [o for o in body.Group if extrude.is_extrude(o)] if body is not None else []
        feat = feats[-1] if feats else None
        shape = body.Shape if body is not None else None
        binders = [
            o
            for o in (body.Group if body is not None else [])
            if o.TypeId == "PartDesign::SubShapeBinder" and getattr(o, extrude.ROLE, "")
        ]
        makeface = "-"
        if feat is not None and binders:
            makeface = "yes" if binders[-1].MakeFace else "no"
        if shape is None or shape.isNull() or not shape.Solids:
            _say(
                "file %s %s: volume 0 faces 0 solids 0 check fails makeface %s"
                % (name, stage, makeface)
            )
            continue
        _say(
            "file %s %s: volume %.9f faces %d solids %d check %s makeface %s"
            % (
                name,
                stage,
                shape.Volume,
                len(shape.Faces),
                len(shape.Solids),
                _checked(shape),
                makeface,
            )
        )


def run_file():
    from fission180 import extrude

    doc = App.openDocument(FIXTURE)
    try:
        _report(doc, "opened")
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        _report(doc, "recomputed")
        for name in ("PadTwo", "PocketTwo", "TaperTwo"):
            body = doc.getObject(name)
            feat = [o for o in body.Group if extrude.is_extrude(o)][-1]
            profiles, options = extrude.read(feat)
            extrude.build(profiles, options, feature=feat, hide=False)
            doc.recompute()
        _report(doc, "rebuilt")
        path = os.path.join(tempfile.mkdtemp(), "whole_sketches_resaved.FCStd")
        doc.saveAs(path)
    finally:
        App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    try:
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        _report(doc, "reopened")
    finally:
        App.closeDocument(doc.Name)


# -- a whole sketch beside another sketch's area (a script) ----------------------------------
def _prismoid(a, b, h, taper):
    import math

    d = h * math.tan(math.radians(taper))
    return h / 6.0 * (a * b + 4.0 * (a + d) * (b + d) + (a + 2 * d) * (b + 2 * d))


def run_mixed():
    """A 10 x 10 sketch taken whole and a 15 x 10 area of another sketch (30 mm away), in one
    extrude: FreeCAD's Pad used only the area (the binder held its face and the whole
    sketch's lines; a profile with a face is its faces). Prints "whole sketches mixed <label>:
    volume <mm3> want <mm3>" (want worked out here: both blocks)."""
    from fission180 import extrude

    for label, taper in (("no taper", 0.0), ("taper +5", 5.0)):
        doc = App.newDocument("WholeAndArea")
        try:
            body = doc.addObject("PartDesign::Body", "Body")
            a = _sketch(body, [A], 0.0)
            b = _sketch(body, [[(30, 0), (45, 0), (45, 10), (30, 10)]], 0.0)
            doc.recompute()
            area = extrude.regions(b)[0][0]
            opts = {"operation": "new_body", "distance": 10, "taper": taper}
            feat = extrude.build([(a, ""), (b, area)], opts, hide=False)
            doc.recompute()
            shape = feat.Shape
            want = _prismoid(10, 10, 10, taper) + _prismoid(15, 10, 10, taper)
            got = 0.0 if shape.isNull() else shape.Volume
            _say("mixed %s: volume %.9f want %.9f" % (label, got, want))
        except Exception as exc:
            _say("ERROR mixed %s: %s" % (label, exc))
        finally:
            App.closeDocument(doc.Name)


def run_one_sketch_l():
    """The L of three rectangles drawn in one sketch: FreeCAD's area maker gives up on it
    (lines over each other) and printed an error on every compute; Fission 180 makes its
    areas (sketch_area_fill). Prints "whole sketches L areas <n> fission <yes|no>"."""
    from fission180 import sketch_area_fill

    doc = App.newDocument("OneSketchL")
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        sk = body.newObject("Sketcher::SketchObject", "Sketch")
        sk.MakeInternals = True  # (Fission 180 turns the areas on for every new sketch)
        for rect in (A, B, C):
            _poly(sk, rect)
        doc.recompute()
        sk.touch()
        doc.recompute()
        shape = sk.InternalShape
        _say(
            "L areas %d fission %s"
            % (
                0 if shape.isNull() else len(shape.Faces),
                "yes" if sketch_area_fill.own_areas(sk) else "no",
            )
        )
    finally:
        App.closeDocument(doc.Name)


def main():
    from fission180 import sketch_area_fill

    sketch_area_fill.install()  # (as Fission 180 does when it starts)
    n = 0
    for extra in (run_mixed, run_one_sketch_l):
        try:
            extra()
        except Exception as exc:
            _say("ERROR %s: %s" % (extra.__name__, exc))
    try:
        n = run_cases()
    except Exception as exc:
        _say("ERROR cases: %s" % exc)
    try:
        run_file()
    except Exception as exc:
        _say("ERROR file: %s" % exc)
    _say("done %d" % n)
