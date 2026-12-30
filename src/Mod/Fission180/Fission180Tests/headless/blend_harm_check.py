# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillets and chamfers that count as valid and are wrong, and what a size that does not fit does to the part it was
tried on (blend_seam, fillet_robust, kernel_blend; 2026-12-29). Made-up parts.

Prints "[Fission 180] blend harm OK|BAD <what>" per check, then "[Fission 180] blend harm done <n>".
"""

import math

import FreeCAD as App
import Part

V = App.Vector
DONE = []


def check(what, ok, more=""):
    DONE.append(what)
    print("[Fission 180] blend harm %s %s %s" % ("OK" if ok else "BAD", what, more), flush=True)


def _harms():
    """The running program is one without core patch #67, in which a size that does not fit damages the shape it is
    tried on (kernel_blend mends it there)."""
    from Fission180Tests.headless.core_patches_check import built

    return not built("2026/12/30 01:11")


def _one(shape):
    return shape.removeSplitter().Solids[0]


def _edge(solid, kind, middle):
    """The name of the edge of this kind with its middle there."""
    names = [
        "Edge%d" % i
        for i, edge in enumerate(solid.Edges, 1)
        if not edge.Degenerated
        and type(edge.Curve).__name__ == kind
        and (edge.CenterOfMass - V(*middle)).Length < 1e-3
    ]
    return names[0]


def _volume(shape):
    return shape.copy(True, False).Volume


def _dialog(solid, kind, names, **options):
    """What the dialog's own check builds, or None when it refuses."""
    from fission180 import blend

    try:
        return blend.trial(kind, blend.info_of(solid), names, options)
    except blend.BlendError:
        return None


def _step(solid, kind, names, **options):
    """What Fission 180's own step builds, or None when it refuses."""
    from fission180 import blend, fillet_sets

    row = dict(options, count=len(names))
    if kind == "fillet":
        row["radius_type"] = "constant"
    try:
        return fillet_sets.compute(solid, {"kind": kind, "sets": [row]}, list(names))
    except blend.BlendError:
        return None


def post_plate(turned=0.0):
    """A plate with round ends and a groove in its top, a post at its long side; the post's own seam `turned` around it."""
    outline = Part.Wire(
        [
            Part.makeLine(V(0, -10, 0), V(40, -10, 0)),
            Part.Arc(V(40, -10, 0), V(50, 0, 0), V(40, 10, 0)).toShape(),
            Part.makeLine(V(40, 10, 0), V(0, 10, 0)),
            Part.Arc(V(0, 10, 0), V(-10, 0, 0), V(0, -10, 0)).toShape(),
        ]
    )
    plate = Part.Face(outline).extrude(V(0, 0, 4))
    plate = _one(plate.cut(Part.makeBox(62, 2, 4, V(-11, -1, 2))))
    post = Part.makeCylinder(3, 14, V(5, -10, 0))
    post.rotate(V(5, -10, 0), V(0, 0, 1), turned)
    return _one(plate.fuse(post))


def past_the_seam():
    """The round of the plate's lower rim bites into the post beside the post's seam: the same volume as with the seam
    elsewhere, and a cut through it leaves half of it."""
    from fission180 import blend_seam, fillet_robust

    rim = (-20.0 / math.pi, 0, 0)
    for kind, key, size in (("fillet", "radius", 0.5), ("chamfer", "distance", 1.0)):
        solid, other = post_plate(), post_plate(90)
        plain = (
            solid.makeFillet(size, [solid.getElement(_edge(solid, "Circle", rim))])
            if kind == "fillet"
            else solid.makeChamfer(size, [solid.getElement(_edge(solid, "Circle", rim))])
        )
        check(
            "%s: the kernel's own is wrong here" % kind,
            plain.isValid() and blend_seam.past_seam(plain),
        )
        right = _step(other, kind, [_edge(other, "Circle", rim)], **{key: size})
        low = Part.makeBox(200, 200, 101, V(-100, -100, -100))
        for how, build in (("dialog", _dialog), ("step", _step)):
            solid = post_plate()
            made = build(solid, kind, [_edge(solid, "Circle", rim)], **{key: size})
            what = "%s, %s: " % (kind, how)
            if made is None:
                check(what + "built", False)
                continue
            check(
                what + "the right volume",
                abs(made.Volume - right.Volume) < 1e-3,
                "%.4f and %.4f" % (made.Volume, right.Volume),
            )
            cut = [shape.common(low).Volume for shape in (made, right)]
            check(
                what + "a cut through it",
                abs(cut[0] - cut[1]) < 1e-3 and cut[0] > 100,
                "%.4f and %.4f" % tuple(cut),
            )
            check(
                what + "sound",
                made.isValid()
                and not blend_seam.past_seam(made)
                and len(made.Faces) == len(right.Faces),
            )
            if how == "dialog":
                check(what + "not left to FreeCAD's own step", fillet_robust.used() == "seam")
    # its names go along: each face and edge that has one keeps it
    solid = post_plate()
    solid.Tag = 7
    raw = solid.makeFillet(0.5, [solid.getElement(_edge(solid, "Circle", rim))])
    mended = blend_seam.mended(raw, solid)
    spots = {
        name: raw.getElement(number).CenterOfMass
        for name, number in dict(raw.ElementMap).items()
        if number.startswith("Edge")
    }
    after = dict(mended.ElementMap)
    lost = [name for name in spots if name not in after]
    wrong = [
        n
        for n in spots
        if n in after and (mended.getElement(after[n]).CenterOfMass - spots[n]).Length > 1e-6
    ]
    check(
        "the names of the edges",
        mended is not raw and len(lost) <= 1 and not wrong,
        "%d, lost %s" % (len(spots), len(lost)),
    )


def dimple():
    """An oval disc with half a ball taken out of its top."""
    disc = Part.Face(Part.Wire(Part.Ellipse(V(), 15, 6).toShape())).extrude(V(0, 0, 10))
    return _one(disc.cut(Part.makeSphere(3, V(0, 0, 10))))


def wrong_way():
    """A bevel deeper than the dimple whose rim it is on made the part bigger."""
    from fission180 import fillet_robust

    solid = dimple()
    rim = _edge(solid, "Circle", (0, 0, 10))
    item = (int(rim[4:]), 0.5, 4.0)
    plain = solid.makeChamfer(0.5, 4.0, [solid.getElement(rim)])
    grown = plain.isValid() and plain.Volume > solid.Volume + 1
    check("the kernel's own bevel adds material", grown, "%.2f" % (plain.Volume - solid.Volume))
    check("it is seen", fillet_robust.strays("chamfer", plain, solid, [item]) == "wrong way")
    for how, build in (("dialog", _dialog), ("step", _step)):
        made = build(dimple(), "chamfer", [rim], chamfer_type="two", distance=0.5, distance2=4.0)
        check("%s: not built that way" % how, made is None or made.Volume < solid.Volume)
        made = build(dimple(), "chamfer", [rim], chamfer_type="equal", distance=0.5)
        check(
            "%s: one that fits is" % how,
            made is not None and made.isValid() and made.Volume < solid.Volume - 1,
        )
        made = build(dimple(), "fillet", [rim], radius=1.0)
        check(
            "%s: a round too" % how,
            made is not None and made.isValid() and made.Volume < solid.Volume - 1,
        )
    # an inside corner adds, an outside edge takes: neither is refused
    step = _one(Part.makeBox(20, 20, 10).cut(Part.makeBox(20, 20, 10, V(10, 0, 5))))
    inside = _edge(step, "Line", (10, 10, 5))
    outside = _edge(step, "Line", (10, 10, 10))
    for names, sign in (([inside], 1), ([outside], -1), ([inside, outside], 0)):
        made = _dialog(step, "fillet", names, radius=2.0)
        moved = made.Volume - step.Volume if made else None
        want = (2 * 2 - math.pi) * 20 * sign
        check("edges %d" % len(names), made is not None and abs(moved - want) < 1e-6, moved)


def ball_block():
    """A block with a ball at its top edge, a blind hole beside it and a groove."""
    block = _one(Part.makeBox(20, 30, 10).fuse(Part.makeSphere(5, V(5, 0, 10))))
    block = _one(block.cut(Part.makeCylinder(4, 15, V(10, 3.75, 3.75))))
    return _one(block.cut(Part.makeBox(22, 4, 15, V(-1, 10.5, 11.25))))


def loose():
    """A bevel that runs into the ball: valid by a corner that is loose by more than a millimeter. The part's own
    tolerance counts, not what the kernel makes of it meanwhile."""
    solid = ball_block()
    own = solid.getTolerance(1)
    names = [_edge(solid, "Line", (0, 0, 5))]
    for how, build in (("dialog", _dialog), ("step", _step)):
        solid = ball_block()
        made = build(solid, "chamfer", names, chamfer_type="equal", distance=2.0)
        got = made.getTolerance(1) if made is not None else 0.0
        check("%s: nothing loose" % how, got < 0.1, "%.3g" % got)
        check(
            "%s: the part's corners as before" % how,
            solid.getTolerance(1) <= 10 * max(own, 1e-4),
            "%.3g" % solid.getTolerance(1),
        )


def oval():
    """An oval disc, both rims beveled 2 mm, and a step cut into it."""
    disc = Part.Face(Part.Wire(Part.Ellipse(V(), 15, 10).toShape())).extrude(V(0, 0, 10))
    rims = [edge for edge in disc.Edges if len(edge.Vertexes) == 1]
    disc = disc.makeChamfer(2, rims)
    return _one(disc.cut(Part.makeBox(30, 22, 10, V(-7.5, -11, 5))))


def harm():
    """A round that does not fit, tried on the oval disc: the disc stays what it was, and the next size is right."""
    from fission180 import kernel_blend

    solid = oval()
    short = [
        i for i, e in enumerate(solid.Edges, 1) if 2.9 < e.Length < 3.0 and e.CenterOfMass.z > 5
    ]
    before = _volume(solid)
    solid.makeFillet(2.0, [solid.Edges[short[0] - 1]])
    hurt = _volume(solid)
    numbers = "%.2f, was %.2f" % (hurt, before)
    if _harms():
        check("OpenCASCADE alone damages the part", abs(hurt - before) > 1 and not solid.isValid(), numbers)
    else:
        check("OpenCASCADE alone leaves the part as it was", abs(hurt - before) < 1e-6 and solid.isValid(), numbers)
    names = ["Edge%d" % short[0]]
    right = _step(oval(), "chamfer", names, chamfer_type="equal", distance=0.5)
    for how, build in (("dialog", _dialog), ("step", _step)):
        solid = oval()
        made = build(solid, "fillet", names, radius=2.0)
        check(
            "%s: too big is refused" % how,
            made is None or (made.isValid() and made.Volume < before),
        )
        check(
            "%s: the part is as it was" % how,
            solid.isValid() and abs(_volume(solid) - before) < 1e-6,
            "%.4f" % _volume(solid),
        )
        made = build(solid, "chamfer", names, chamfer_type="equal", distance=0.5)
        check(
            "%s: the next one is right" % how,
            made is not None and abs(made.Volume - right.Volume) < 1e-6,
        )
    # corners made loose are set back when the blend is refused, and stay when it is used
    for used in (False, True):
        solid = Part.makeBox(10, 10, 10)
        own = solid.getTolerance(1)
        with kernel_blend.whole(solid):
            solid.Vertexes[0].fixTolerance(0.05)
        if used:
            kernel_blend.used(solid)
        kernel_blend.put_back(solid)
        got = solid.getTolerance(1)
        check(
            "a loose corner, the blend %s" % ("used" if used else "refused"),
            (got > 0.04) if used else abs(got - own) < 1e-9,
            got,
        )
    solid = Part.makeBox(10, 10, 10)
    try:
        with kernel_blend.whole(solid):
            solid.Vertexes[0].fixTolerance(0.05)
            raise ValueError("command not done")
    except ValueError:
        pass
    check("a loose corner after an error", solid.getTolerance(1) < 1e-3, solid.getTolerance(1))


def native_step():
    """FreeCAD's own step with a size that does not fit, as the dialog looks at it afterwards."""
    from fission180 import kernel_blend

    doc = App.newDocument("Harm")
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        base = doc.addObject("PartDesign::Feature", "Base")
        base.Shape = oval()
        body.addObject(base)
        body.Tip = base
        doc.recompute()
        before = _volume(base.Shape)
        corners = [v.Tolerance for v in base.Shape.Vertexes]
        short = [
            i
            for i, e in enumerate(base.Shape.Edges, 1)
            if 2.9 < e.Length < 3.0 and e.CenterOfMass.z > 5
        ]
        step = body.newObject("PartDesign::Fillet", "Round")
        step.Base = (base, ["Edge%d" % short[0]])
        step.Radius = 0.5
        kernel_blend.step_begins(step)
        doc.recompute()
        check("a size that fits is taken", kernel_blend.step_ended(step) and step.Shape.isValid())
        step.Radius = 2.0
        kernel_blend.step_begins(step)
        doc.recompute()
        up_to_date = "Invalid" not in step.State and not step.Shape.isValid()
        check("FreeCAD calls a result that is not valid up to date", up_to_date, step.State)
        hurt = not base.Shape.isValid()
        if _harms():
            check("FreeCAD's own step damages the step before it", hurt)
        else:
            check("FreeCAD's own step leaves the step before it as it was", not hurt)
        check("2 mm is not taken", not kernel_blend.step_ended(step))
        after = base.Shape
        check(
            "the step before it is whole again",
            after.isValid() and abs(_volume(after) - before) < 1e-6,
            "%.4f" % _volume(after),
        )
        check("each corner as it was", [v.Tolerance for v in after.Vertexes] == corners)
        step.Radius = 0.5
        kernel_blend.step_begins(step)
        doc.recompute()
        check(
            "the right size after it is taken",
            kernel_blend.step_ended(step) and step.Shape.isValid(),
        )
    finally:
        App.closeDocument(doc.Name)


def main():
    past_the_seam()
    wrong_way()
    loose()
    harm()
    native_step()
    print("[Fission 180] blend harm done %d" % len(DONE), flush=True)
