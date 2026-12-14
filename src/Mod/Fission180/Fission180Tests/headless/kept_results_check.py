# SPDX-License-Identifier: LGPL-2.1-or-later
"""Work kept for later gives the same answers as working it out again (the efficiency fixes
of 2026-12, docs/fission180/quest-native/efficiency). Real FreeCAD, no window; run by
Fission180Tests/unit/test_kept_results_freecad.py. Prints "kept check BAD <what>" for every
failed check and "kept check done <n>" at the end.

com           Center of Mass of every body (analysis.measure_com keeps each body's volumes and
              centres while its solid is the same): three bodies, one in a moved component;
              one box made longer, the component moved, a body deleted, an analysis of picked
              bodies: every time exactly (bit for bit) the numbers of a fresh measure, and the
              unchanged bodies were not measured again
interference  analysis.interference with each box worked out once: the same pairs and volumes
flat          flatpattern._bend_axis reads one face by its name: the same axis as from the list
              of every face, for every face of a bent part (and none past the last face)
"""

import FreeCAD as App

from fission180 import analysis

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("kept check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _vec(v):
    return (v.x, v.y, v.z)


# -- Center of Mass -------------------------------------------------------------------------------
def _box_body(doc, name, size, at, parent=None):
    body = doc.addObject("PartDesign::Body", name)
    if parent is not None:
        parent.addObject(body)
    box = body.newObject("PartDesign::AdditiveBox", name + "Box")
    box.Length, box.Width, box.Height = size
    body.Placement = App.Placement(V(*at), App.Rotation(V(0, 0, 1), 15))
    return body, box


def _fresh(obj):
    """What measure_com gave before it kept anything: every body copied and measured."""
    targets = analysis._targets(obj)
    return analysis.center_of_mass(
        [analysis.solid_of(o) for o in targets], [analysis.density_of(o) for o in targets]
    )


def _same(obj, what):
    proxy = obj.Proxy
    centre, volume = analysis.measure_com(obj)
    proxy._measured = None  # forget, then the old way
    fresh_centre, fresh_volume = _fresh(obj)
    ok = _vec(centre) == _vec(fresh_centre) and volume == fresh_volume
    _print(
        ok,
        "com %s: %r %r == %r %r" % (what, _vec(centre), volume, _vec(fresh_centre), fresh_volume),
    )
    analysis.measure_com(obj)  # (kept again for the next step)


def com():
    doc = App.newDocument("KeptCom")
    try:
        part = doc.addObject("App::Part", "Part")
        part.Placement = App.Placement(V(5, -7, 3), App.Rotation(V(1, 0, 0), 30))
        a, box_a = _box_body(doc, "A", (10, 20, 30), (0, 0, 0))
        b, box_b = _box_body(doc, "B", (5, 5, 5), (40, 0, 0))
        c, _box_c = _box_body(doc, "C", (7, 3, 11), (0, 50, 0), parent=part)
        obj = analysis.make_com(doc)
        doc.recompute()
        _print(analysis.all_bodies(obj), "com of every body")
        _same(obj, "first")
        kept = dict(obj.Proxy._measured)
        _print(len(kept) == 3, "com keeps three bodies: %s" % sorted(kept))
        # One body changes: the two others are not measured again
        box_a.Length = 12
        doc.recompute()
        analysis.follow(doc)
        now = obj.Proxy._measured
        _print(
            now[(doc.Name, "B")][2] is kept[(doc.Name, "B")][2]
            and now[(doc.Name, "C")][2] is kept[(doc.Name, "C")][2]
            and now[(doc.Name, "A")][2] is not kept[(doc.Name, "A")][2],
            "com measures only the changed body again",
        )
        fresh_centre, fresh_volume = _fresh(obj)
        _print(
            _vec(obj.Position) == _vec(fresh_centre) and obj.Volume == fresh_volume,
            "com follow after a change: %r == %r" % (_vec(obj.Position), _vec(fresh_centre)),
        )
        _same(obj, "a box longer")
        # The component moves: its body is measured again, where it now is
        kept = dict(obj.Proxy._measured)
        part.Placement = App.Placement(V(-20, 4, 0), App.Rotation(V(0, 1, 0), 45))
        doc.recompute()
        analysis.follow(doc)
        now = obj.Proxy._measured
        _print(
            now[(doc.Name, "C")][2] is not kept[(doc.Name, "C")][2]
            and now[(doc.Name, "A")][2] is kept[(doc.Name, "A")][2],
            "com measures the body of a moved component again",
        )
        _same(obj, "component moved")
        # A body moved by its own placement
        b.Placement = App.Placement(V(3, 3, 3), App.Rotation())
        doc.recompute()
        _same(obj, "body moved")
        # A body deleted: it is gone from the kept numbers too
        doc.removeObject(b.Name)
        doc.recompute()
        analysis.follow(doc)
        _print((doc.Name, "B") not in obj.Proxy._measured, "com forgets a deleted body")
        _same(obj, "body deleted")
        # An analysis of picked bodies
        picked = analysis.make_com(doc, [a])
        doc.recompute()
        _same(picked, "picked")
        box_a.Height = 3
        doc.recompute()
        _same(picked, "picked, changed")
        _same(obj, "every body, changed")
        # A body without a solid: the same error as before
        empty = doc.addObject("PartDesign::Body", "Empty")
        analysis.set_bodies(picked, [empty])
        doc.recompute()
        try:
            analysis.measure_com(picked)
            error = None
        except analysis.AnalysisError as exc:
            error = str(exc)
        _print(error == "Empty has no solid.", "com error unchanged: %r" % error)
    finally:
        App.closeDocument(doc.Name)


def interference():
    import Part

    boxes = [
        ("a", Part.makeBox(10, 10, 10)),
        ("b", Part.makeBox(10, 10, 10, V(5, 5, 5))),
        ("c", Part.makeBox(4, 4, 4, V(30, 0, 0))),
        ("d", Part.makeBox(4, 4, 4, V(34, 0, 0))),  # touches c
        ("e", Part.makeBox(2, 2, 2, V(8, 8, 8))),  # inside a and b
    ]
    for coincident in (False, True):
        found = analysis.interference(boxes, coincident)
        got = [(la, lb, round(v, 9)) for la, lb, v, _s in found]
        want = [("a", "b", 125.0), ("a", "e", 8.0), ("b", "e", 8.0)]
        if coincident:
            want.append(("c", "d", 0.0))
        _print(got == want, "interference %s: %r" % (coincident, got))


def flat():
    import Part

    from fission180 import flatpattern

    part = Part.makeBox(40, 30, 2).fuse(Part.makeCylinder(3, 30, V(40, 0, 3), V(0, 1, 0)))
    part = part.cut(Part.makeCylinder(4, 10, V(10, 10, -2)))
    count = len(part.Faces)
    for number in range(1, count + 2):
        try:  # the old way: the list of every face
            surface = part.Faces[number - 1].Surface
            c, a = surface.Center, surface.Axis
            old = (c.x, c.y, c.z), (a.x, a.y, a.z)
        except Exception:
            old = None
        new = flatpattern._bend_axis(part, {"face": number})
        _print(new == old, "flat face %d of %d: %r == %r" % (number, count, new, old))


def main():
    for case in (com, interference, flat):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s" % (case.__name__, exc))
    print("kept check done %d" % _count[0], flush=True)
