# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft's Angle Mode (Fusion, October 2026; Fixed Plane only): Relative (the default) turns a
face from how it leans now, Absolute sets its lean from the pull direction whatever it was.

The block: 40 wide at its foot, 20 high, 30 long; its left wall is upright, its right wall leans
10 degrees in. Drafted by a about its foot, a wall that leans by b ends at a + b (Relative) or a
(Absolute), so the section is 40 x 20 less 20 x 20 / 2 x (tan(left) + tan(right)).
Prints "draft angle mode check BAD ..." for each failure and "... done N" at the end.
"""

import math
import os
import tempfile

import FreeCAD as App
import Part

from fission180 import bodies, drafting

V = App.Vector
_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("draft angle mode check BAD %s %s" % (what, detail), flush=True)


def near(got, wanted, what):
    check(abs(got - wanted) < 1e-4 * max(1.0, abs(wanted)), what, "%r, not %r" % (got, wanted))


def tan(degrees):
    return math.tan(math.radians(degrees))


def volume(left, right):
    return 30 * (40 * 20 - 200 * (tan(left) + tan(right)))


def block(doc, right=10.0):
    """(body, its base step, the names of its left and right wall)."""
    top = 40 - 20 * tan(right)
    points = [V(0, 0, 0), V(40, 0, 0), V(top, 0, 20), V(0, 0, 20), V(0, 0, 0)]
    body = bodies.new_body(doc)
    base = body.newObject("PartDesign::Feature", "Block")
    base.Shape = Part.Face(Part.makePolygon(points)).extrude(V(0, 30, 0))
    body.Tip = base
    doc.recompute()
    return body, base, walls(base.Shape)


def walls(shape):
    found = {}
    for i, face in enumerate(shape.Faces, 1):
        u, v = face.Surface.parameter(face.CenterOfMass)
        normal = face.normalAt(u, v)
        if normal.x < -0.9:
            found["left"] = "Face%d" % i
        elif normal.x > 0.9:
            found["right"] = "Face%d" % i
    return found


def options(**changed):
    return dict(drafting.default_options(), **changed)


def draft(body, base, names, **changed):
    xy = [o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
    feature = drafting.make(body, base, (xy, ""), names, options(**changed))
    body.Document.recompute()
    return feature


def fixed_plane():
    check(drafting.default_options()["angle_mode"] == "relative", "Relative is the default")
    for mode, angle, picked, wanted in (
        ("relative", 2, ("left", "right"), (2, 12)),
        ("absolute", 2, ("left", "right"), (2, 2)),
        ("relative", 2, ("right",), (0, 12)),
        ("relative", -4, ("right",), (0, 6)),
        ("relative", -10, ("right",), (0, 0)),  # upright
        ("relative", -13, ("left", "right"), (-13, -3)),
        ("relative", 5, ("left",), (5, 10)),
        ("absolute", 5, ("right",), (0, 5)),
    ):
        doc = App.newDocument("Mode")
        body, base, at = block(doc)
        what = "%s %g on %s" % (mode, angle, " and ".join(picked))
        step = draft(body, base, [at[p] for p in picked], angle=angle, angle_mode=mode)
        near(step.Shape.Volume, volume(*wanted), what)
        check(step.Shape.isValid(), "%s: a sound solid" % what)
        own = mode == "relative" and "right" in picked
        check(drafting.is_own(step) == own, "%s: the kind of step" % what, step.TypeId)
        check(drafting.read(step)[3]["angle_mode"] == mode, "%s: read back" % what)
        xy = drafting.read(step)[1]
        near(
            drafting.trial(base.Shape, xy, [at[p] for p in picked], drafting.read(step)[3]).Volume,
            volume(*wanted),
            "%s: the dialog's trial is the same" % what,
        )
        App.closeDocument(doc.Name)


def too_far():
    doc = App.newDocument("Far")
    body, base, at = block(doc)
    xy = [o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
    try:
        drafting.trial(base.Shape, (xy, ""), [at["right"]], options(angle=85))
        check(False, "10 + 85 degrees is refused")
    except drafting.DraftError as exc:
        check("89.9" in str(exc), "10 + 85 degrees is refused with the reason", exc)
    App.closeDocument(doc.Name)


def two_sides():
    """About the plane half way up: the lower half drafted away from it the other way. The right
    wall leans 10 in toward the top, so 10 out toward the foot: from there 3 more is -7."""
    doc = App.newDocument("Sides")
    body, base, at = block(doc)
    middle = body.newObject("PartDesign::Plane", "Middle")
    middle.MapMode = "Deactivated"
    middle.Placement = App.Placement(V(0, 0, 10), App.Rotation())
    doc.recompute()
    step = drafting.make(body, base, (middle, ""), [at["right"]], options(angle=3, sides="symmetric"))
    doc.recompute()
    wide = 40 - 10 * tan(10)  # half way up
    upper = wide * 10 - 50 * tan(13)
    lower = wide * 10 - 50 * tan(3 - 10)
    near(step.Shape.Volume, 30 * (upper + lower), "Symmetric from how the wall leans")
    App.closeDocument(doc.Name)


def cone():
    doc = App.newDocument("Cone")
    body = bodies.new_body(doc)
    base = body.newObject("PartDesign::Feature", "Cone")
    base.Shape = Part.makeCone(10, 10 - 20 * tan(5), 20)
    body.Tip = base
    doc.recompute()
    side = [i for i, f in enumerate(base.Shape.Faces, 1) if f.Surface.TypeId == "Part::GeomCone"][0]
    step = draft(body, base, ["Face%d" % side], angle=2)
    near(step.Shape.Volume, Part.makeCone(10, 10 - 20 * tan(7), 20).Volume, "a cone of 5 + 2")
    App.closeDocument(doc.Name)


def saved():
    """A draft of a design made before Angle Mode keeps its shape; a new one its mode."""
    doc = App.newDocument("Saved")
    body, base, at = block(doc)
    step = draft(body, base, [at["right"]], angle=4, angle_mode="absolute")
    meta = drafting.load_meta(step)
    meta.pop("angle_mode")
    drafting._save_meta(step, meta)
    path = os.path.join(tempfile.mkdtemp(), "Saved.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    step = doc.getObject("Draft")
    step.touch()
    doc.recompute()
    near(step.Shape.Volume, volume(0, 4), "an older draft stays as it was")
    base, plane, names, found, _formula = drafting.read(step)
    check(found["angle_mode"] == "absolute", "and shows Absolute", found["angle_mode"])
    new = drafting.update(step, base, plane, names, dict(found, angle_mode="relative"))
    doc.recompute()
    near(new.Shape.Volume, volume(0, 14), "changed to Relative")
    doc.save()
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    step = [o for o in doc.Objects if drafting.is_draft(o)][0]
    step.touch()
    doc.recompute()
    near(step.Shape.Volume, volume(0, 14), "saved and opened again")
    App.closeDocument(doc.Name)


def leaning_later():
    """The wall was upright when it was drafted (FreeCAD's own step), an earlier step then makes
    it lean: Relative still counts from the wall as it is now."""
    doc = App.newDocument("Later")
    body, base, at = block(doc, right=0.0)
    step = draft(body, base, [at["right"]], angle=3)
    check(not drafting.is_own(step), "an upright wall: FreeCAD's step")
    near(step.Shape.Volume, volume(0, 3), "from upright")
    top = 40 - 20 * tan(10)
    points = [V(0, 0, 0), V(40, 0, 0), V(top, 0, 20), V(0, 0, 20), V(0, 0, 0)]
    base.Shape = Part.Face(Part.makePolygon(points)).extrude(V(0, 30, 0))
    doc.recompute()
    drafting.mend(doc)
    doc.recompute()
    step = [o for o in doc.Objects if drafting.is_draft(o)][0]
    near(step.Shape.Volume, volume(0, 13), "the wall leans by 10 now")
    check(step.Name == "Draft", "the step keeps its name", step.Name)
    App.closeDocument(doc.Name)


def picture():
    """The live picture's arithmetic agrees with the exact lean."""
    from fission180 import draft_live_core as core

    for lean in (0.0, 10.0, -7.0):
        for angle in (3.0, -4.0):
            k = core.k_factor(angle, tan(lean), relative=True)
            near(k + tan(lean), tan(angle + lean), "picture %g from %g" % (angle, lean))
            k = core.k_factor(angle, tan(lean), "symmetric", "fixed", True, None, relative=True)
            near(k + tan(lean), -tan(angle - lean), "picture, far side, %g from %g" % (angle, lean))


def main():
    for part in (fixed_plane, too_far, two_sides, cone, saved, leaning_later, picture):
        try:
            part()
        except Exception as exc:
            import traceback

            check(False, part.__name__, "%s\n%s" % (exc, traceback.format_exc()))
        for name in list(App.listDocuments()):
            try:
                App.closeDocument(name)
            except Exception:
                pass
    print("draft angle mode check done %d" % _count[0], flush=True)
