# SPDX-License-Identifier: LGPL-2.1-or-later
"""A round whose face starts on its own seam (blend_seam, 2026-12-24): a paddle, two curved sides and a straight end,
all its edges rounded in one go. The kernel's own result is right at some places and wrong at others."""

import FreeCAD as App
import Part

SIZE, THICK = 1.5, 8.0
PLACES = [(0, 0, 0), (0.001, 0, 0), (100, 50, 20), (-70.6, -80, 0), (3, 4, 5), (12.3, -4.56, 7.89), (0, 33.3, 0), (1e-4, 2e-4, 3e-4)]


DONE = []


def check(what, ok, more=""):
    DONE.append(what)
    print("seam %s %s %s" % ("OK" if ok else "BAD", what, more), flush=True)


def paddle():
    V = App.Vector
    top, low = Part.BSplineCurve(), Part.BSplineCurve()
    top.interpolate([V(0, 11, 0), V(40, 12, 0), V(75, 9, 0), V(98, 1, 0), V(110, -14, 0)])
    low.interpolate([V(110, -14, 0), V(92, -9, 0), V(60, -3, 0), V(25, -4.5, 0), V(0, -3, 0)])
    wire = Part.Wire([top.toShape(), low.toShape(), Part.makeLine(V(0, -3, 0), V(0, 11, 0))])
    solid = Part.Face(wire).extrude(V(0, 0, THICK))
    solid.Placement = App.Placement(App.Vector(20, 0, 0), App.Rotation(90, 0, 90))
    return solid


def rims(solid):
    """The numbers of the edges around its two flat sides."""
    flat = max(f.Area for f in solid.Faces if type(f.Surface).__name__ == "Plane")
    caps = [f for f in solid.Faces if abs(f.Area - flat) < 1e-6]
    return [i for i, e in enumerate(solid.Edges, 1) if any(e.isSame(x) for f in caps for x in f.Edges)]


def main():
    from fission180 import blend_seam, fillet_robust, fillet_sets, mass_exact

    start = paddle()
    edges = rims(start)
    check("six edges", len(edges) == 6, edges)
    real, plain, volumes = blend_seam.mended, 0, []
    for place in PLACES:
        solid = start.copy()
        solid.translate(App.Vector(*place))
        items = [(i, SIZE, SIZE) for i in edges]
        seen = []
        blend_seam.mended = lambda result, base: seen.append(result) or real(result, base)
        try:
            made = fillet_sets.kernel_once("fillet", solid, items)
        finally:
            blend_seam.mended = real
        raw = seen[0]
        right = raw.isValid() and not blend_seam._suspects(raw)
        plain += right
        volumes.append(mass_exact.volume(made))
        ok = made.isValid() and fillet_robust.sound(made, solid, "fillet", items) and not blend_seam._suspects(made)
        check("at %s: a sound solid" % (place,), ok, "%.5f mm3, the kernel's own %s" % (volumes[-1], "right" if right else "wrong"))
        check("at %s: as many faces and names" % (place,), len(made.Faces) == len(raw.Faces) and dict(made.ElementMap) == dict(raw.ElementMap))
        check("at %s: a right one stays as it is" % (place,), (made is raw) == right)
    check("the kernel's own is wrong at some of the places", plain < len(PLACES), "%d of %d right" % (plain, len(PLACES)))
    check("the same volume everywhere", max(volumes) - min(volumes) < 1e-3, "%.2e" % (max(volumes) - min(volumes)))
    # the same solid another way: each side rounded alone, and what both have in common
    sides = []
    for low in (True, False):
        some = [i for i in edges if (start.Edges[i - 1].CenterOfMass.x < 20 + THICK / 2) == low]
        sides.append(fillet_sets.kernel_once("fillet", start, [(i, SIZE, SIZE) for i in some]))
    both = mass_exact.volume(sides[0].common(sides[1]))
    check("as with each side rounded alone", abs(both - volumes[0]) < 1e-2, "%.5f and %.5f" % (both, volumes[0]))
    step_in_a_design(start, edges, volumes[0])
    print("seam done %d" % len(DONE), flush=True)


def step_in_a_design(solid, edges, volume):
    """Fission's own Fillet step on it: made, saved, opened, another size and back."""
    import os
    import tempfile

    from fission180 import fillet_core, fillet_sets, mass_exact

    doc = App.newDocument("Paddle")
    body = doc.addObject("PartDesign::Body", "Body")
    base = doc.addObject("PartDesign::Feature", "Base")
    base.Shape = solid
    body.addObject(base)
    body.Tip = base
    doc.recompute()
    names = ["Edge%d" % i for i in rims(base.Shape)]
    spec, row = fillet_core.default_spec("fillet"), fillet_core.new_set("fillet")
    row["count"], row["radius"] = len(names), SIZE
    spec["sets"] = [row]
    step = fillet_sets.make(body, base, spec, names, name="Round")
    doc.recompute()
    check("the step", step.Shape.isValid() and abs(mass_exact.volume(step.Shape) - volume) < 1e-3, step.State)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-seam-"), "Paddle.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    step = doc.getObject("Round")
    size = "Size1"
    check("saved and opened", abs(mass_exact.volume(step.Shape) - volume) < 1e-3)
    setattr(step, size, 1.0)
    doc.recompute()
    other = mass_exact.volume(step.Shape)
    setattr(step, size, SIZE)
    doc.recompute()
    check("another size and back", other > volume and abs(mass_exact.volume(step.Shape) - volume) < 1e-3, "%.3f" % other)
    App.closeDocument(doc.Name)
