# SPDX-License-Identifier: LGPL-2.1-or-later
"""Faster code gives the same answers as the code it replaced, in real FreeCAD without a window
(Fission180Tests/unit/test_same_answers_g06_freecad.py runs it).

Each check builds a small design, runs today's (faster) function and a copy of the old one kept
here, and compares what they return: the same objects, in the same order, with the same values.
Where the speed-up is "do less work", the check also counts the work (how often a slow call ran).

Prints "same answers check BAD <what>" for a failure and "same answers check done <n>" at the
end."""

import traceback

import FreeCAD as App

V = App.Vector
COUNT = [0]


def check(name, ok, detail=""):
    COUNT[0] += 1
    if not ok:
        print("[Fission 180] same answers check BAD %s %s" % (name, detail), flush=True)


def new_doc(name):
    return App.newDocument(name)


def close(doc):
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


# --- sketch_mode._broken_after (Finish Sketch's message about features it broke) ------------


def _old_broken_after(sketch):
    broken = []
    for obj in sketch.Document.Objects:
        if obj is sketch or sketch not in obj.OutListRecursive:
            continue
        state = list(obj.State)
        if "Invalid" in state or "Error" in state:
            broken.append(obj.Label)
    return broken


def _rectangle(sketch, x0, y0, x1, y1):
    import Part

    pts = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    return [sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4])) for i in range(4)]


def check_broken_after():
    from fission180 import sketch_mode

    doc = new_doc("SameBroken")
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        base = body.newObject("Sketcher::SketchObject", "Base")
        _rectangle(base, 0, 0, 20, 10)
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = base
        pad.Length = 5
        hole = body.newObject("Sketcher::SketchObject", "Hole")
        hole.AttachmentSupport = [(pad, "Face6")]
        hole.MapMode = "FlatFace"
        lines = _rectangle(hole, 2, 2, 6, 6)
        pocket = body.newObject("PartDesign::Pocket", "Pocket")
        pocket.Profile = hole
        pocket.Length = 2
        other = doc.addObject("Part::Box", "Other")
        doc.recompute()
        for sketch in (base, hole):
            got = sketch_mode._broken_after(sketch)
            check("broken_after nothing broken %s" % sketch.Name, got == [], got)
        # The pocket's profile left open: the pocket and what follows break
        hole.delGeometry(lines[-1])
        doc.recompute()
        for sketch in (base, hole):
            old = _old_broken_after(sketch)
            new = sketch_mode._broken_after(sketch)
            check("broken_after %s" % sketch.Name, new == old, "%r != %r" % (new, old))
        check("broken_after finds the pocket", "Pocket" in sketch_mode._broken_after(hole))
        # The base profile open too: everything after it breaks, in the design's order
        base.delGeometry(0)
        doc.recompute()
        old = _old_broken_after(base)
        new = sketch_mode._broken_after(base)
        check("broken_after base", new == old and len(new) >= 1, "%r != %r" % (new, old))
        check("broken_after other", other.Label not in new)
    finally:
        close(doc)


# --- simulate_actions._contacts_at (Automatic Contacts at a tolerance) ----------------------


def _old_contacts_at(shapes, tolerance):
    rows = []
    for i, (a, sa) in enumerate(shapes):
        box = sa.BoundBox
        box.enlarge(tolerance + 1e-6)
        for b, sb in shapes[i + 1 :]:
            if not box.intersect(sb.BoundBox):
                continue
            try:
                gap = sa.distToShape(sb)[0]
            except Exception:
                continue
            if gap <= tolerance + 1e-9:
                rows.append(
                    {"bodies": [a.Label, b.Label], "type": "bonded", "gap_mm": round(gap, 4)}
                )
    return rows


def check_contacts_at():
    import Part

    from fission180 import bodies
    from fission180.ai.actions import simulate_actions

    doc = new_doc("SameContacts")
    try:
        found = []
        # Boxes in a row with gaps 0, 0.3, 0.8 and 2 mm, a box far away and one touching two
        x = 0.0
        for i, gap in enumerate((0.0, 0.3, 0.8, 2.0)):
            box = doc.addObject("Part::Feature", "B%d" % i)
            box.Shape = Part.makeBox(10, 10, 10, V(x, 0, 0))
            found.append(box)
            x += 10 + gap
        far = doc.addObject("Part::Feature", "Far")
        far.Shape = Part.makeBox(5, 5, 5, V(200, 200, 200))
        found.append(far)
        top = doc.addObject("Part::Feature", "Top")
        top.Shape = Part.makeCylinder(4, 3, V(10, 5, 10.2))
        found.append(top)
        doc.recompute()

        class FakeSim:
            def study_bodies(self, _study):
                return list(found)

        keep = simulate_actions._sim
        simulate_actions._sim = lambda: FakeSim()
        try:
            shapes = [(b, bodies.global_shape(b, copy=False)) for b in found]
            for tolerance in (0.0, 0.25, 0.5, 1.0, 5.0, 500.0):
                old = _old_contacts_at(shapes, tolerance)
                new = simulate_actions._contacts_at(None, tolerance)
                check("contacts_at %s" % tolerance, new == old, "%r != %r" % (new, old))
                if tolerance == 1.0:
                    check("contacts_at finds the near pairs", len(new) >= 4, new)
        finally:
            simulate_actions._sim = keep
    finally:
        close(doc)


# --- pattern: patterns of bodies found by type (settle after every recompute) ---------------


def _cube_body(doc, name, x, y, size=10.0):
    body = doc.addObject("PartDesign::Body", name)
    box = body.newObject("PartDesign::AdditiveBox", name + "Box")
    box.Length = box.Width = box.Height = size
    box.Placement = App.Placement(V(x, y, 0), App.Rotation())
    return body


def _origin(body, role):
    for feature in body.Origin.OriginFeatures:
        if getattr(feature, "Role", "") == role:
            return feature
    raise RuntimeError("no %s" % role)


def check_body_patterns_found():
    from fission180 import pattern

    doc = new_doc("SamePatterns")
    try:
        a = _cube_body(doc, "A", 0, 0)
        b = _cube_body(doc, "B", 0, 20)
        doc.recompute()
        plain = doc.addObject("Part::FeaturePython", "PlainPython")  # not a pattern
        rect = pattern.build(
            "rectangular",
            {
                "pattern_type": "bodies",
                "objects": [(a, ""), (b, "")],
                "direction": (_origin(a, "X_Axis"), ""),
                "quantity": 3,
                "distance": 15.0,
                "distribution": "spacing",
            },
        )
        doc.recompute()
        circ = pattern.build(
            "circular",
            {
                "pattern_type": "bodies",
                "objects": [(a, "")],
                "axis": (_origin(a, "Z_Axis"), ""),
                "quantity": 4,
                "circular_type": "full",
            },
        )
        doc.recompute()
        old = [o.Name for o in doc.Objects if pattern.is_body_pattern(o)]
        new = [o.Name for o in pattern._copy_typed(doc) if pattern.is_body_pattern(o)]
        check("body patterns found", new == old, "%r != %r" % (new, old))
        check("body patterns both", new == [rect.Name, circ.Name], new)
        check("body patterns plain", plain.Name not in new)
        check(
            "body patterns fewer objects",
            len(pattern._copy_typed(doc)) < len(doc.Objects),
            (len(pattern._copy_typed(doc)), len(doc.Objects)),
        )
        check("resolve_sources steady", pattern.resolve_sources(doc) is False)
        check("follow_counts steady", pattern.follow_counts(doc) is False)
    finally:
        close(doc)


CHECKS = [
    check_broken_after,
    check_contacts_at,
    check_body_patterns_found,
]


def main(only=None):
    for fn in CHECKS:
        if only and fn.__name__ not in only:
            continue
        try:
            fn()
        except Exception:
            check(fn.__name__, False, traceback.format_exc().replace("\n", " | "))
    print("[Fission 180] same answers check done %d" % COUNT[0], flush=True)
