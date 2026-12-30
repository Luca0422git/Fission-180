# SPDX-License-Identifier: LGPL-2.1-or-later
"""A closed design leaves none of its shapes behind, and none of our parts of its objects (real FreeCAD, no window; run by
Fission180Tests/unit/test_closed_design_freecad.py). One kept face was enough to hold the names of a whole design, a big one
opened and closed left 0.2 GB every time (2026-12-30).

Prints "closed design OK <what>" or "closed design BAD <what>: <who still keeps how many>", at the end "closed design done <n>".
Who keeps something new of the last shapes names it in fission180/let_go.py."""

import os
import tempfile
import traceback

import FreeCAD as App

from Fission180Tests import left_alive

V = App.Vector
_count = [0]


def check(what, ok, found=""):
    _count[0] += 1
    print("\nclosed design %s %s%s" % ("OK" if ok else "BAD", what, "" if ok else ": %s" % (found,)), flush=True)


def made_up():
    """A plate and a post with rounds, the post copied twice, two joints: our own steps, and shapes with names."""
    from fission180 import components, fillet_core, fillet_sets, instances, joints

    doc = App.newDocument("Closed")
    doc.UndoMode = 1
    plate, post = (components.new_component(doc, name) for name in ("Plate", "Post"))
    bodies = []
    for part, size in ((plate, (80, 50, 8)), (post, (20, 20, 30))):
        body = components.new_body_in(doc, part, "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = size
        body.Tip = box
        doc.recompute()
        spec, row = fillet_core.default_spec("fillet"), fillet_core.new_set("fillet")
        row["count"], row["radius"] = 4, 2.0
        spec["sets"] = [row]
        fillet_sets.make(body, box, spec, ["Edge%d" % i for i in (1, 3, 5, 7)], name="Round")
        bodies.append(body)
    doc.recompute()
    for x in (0, 60):
        copy = instances.make_instance(post, placement=App.Placement(V(x, 90, 0), App.Rotation()))
        doc.recompute()
        sides = [joints.Pick(plate, bodies[0], "Face6"), joints.Pick(copy, instances.copy_features(copy)[0][1], "Face5")]
        snaps = [joints.snap_candidates(side)[0] for side in sides]
        joints.create_joint(doc, "rigid", sides[0], snaps[0], sides[1], snaps[1])
    doc.recompute()
    return doc


def used(doc):
    """What asks for shapes and remembers them: a size changed and undone, faces found again, measured, a drawing."""
    from fission180 import drawing, mass_exact, refind, shape_checks

    box = next(o for o in doc.Objects if o.TypeId == "PartDesign::AdditiveBox")
    doc.openTransaction("Longer")
    box.Length = float(box.Length) + 5
    doc.commitTransaction()
    doc.recompute()
    doc.undo()
    doc.recompute()
    for body in [o for o in doc.Objects if o.TypeId == "PartDesign::Body" and not o.Shape.isNull()]:
        refind.pool_of(body.Shape, body)
        mass_exact.volume(body.Shape)
        shape_checks.face_boxes(body.Shape)
        shape_checks.volume(body.Shape)
        body.Shape.tessellate(0.1)
    page = drawing.create_drawing(doc, [body], label="Sheet")
    drawing.add_base_view(page, [body], 100.0, 100.0, orientation="Front", scale=1.0)
    doc.recompute()


def frees_what_it_reads():
    """Whether this program frees the Python part of an object it has read from a file (core patch #90)."""
    from fission180 import extrude

    doc = App.newDocument("Read")
    doc.addObject("App::FeaturePython", "One").Proxy = extrude.ExtrudeFeature.__new__(extrude.ExtrudeFeature)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-closed-"), "read.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    parts = left_alive.Proxies(doc)
    known = len(parts.refs)
    App.closeDocument(doc.Name)
    return known == 1 and not parts.left()


def closed(doc, what, before, frees=True):
    parts = left_alive.Proxies(doc)
    check("%s: it has parts of ours" % what, len(parts.refs) > 4, len(parts.refs))
    App.closeDocument(doc.Name)
    left = left_alive.left(before)
    check("%s and closed: none of its shapes is kept" % what, not left, left)
    if frees:
        left = parts.left()
        check("%s and closed: none of our parts is kept" % what, not left, left)


def main():
    try:
        _all()
    except Exception:
        check("every check ran", False, traceback.format_exc()[-1500:])
    print("closed design done %d" % _count[0], flush=True)


def _all():
    import Part

    from fission180 import doc_epoch, refind

    doc_epoch.install()  # (as in the window: it hears of a closed design)
    frees = frees_what_it_reads()
    if not frees:
        print("closed design SKIP our parts of what it reads: this program is from before core patch 90", flush=True)
    before = left_alive.shapes()
    doc = made_up()
    named = [o.Name for o in doc.Objects if getattr(o, "Shape", None) is not None and o.Shape.ElementMapSize]
    check("its shapes have names", len(named) > 5, named)
    refind.HELD_BY_THE_CHECK = [(Part.makeBox(1, 1, 1).Faces[0], 1.0)]  # (what a new list of the last faces would do)
    left = left_alive.left(before)
    check("the look names who keeps a face", left.get("fission180.refind.HELD_BY_THE_CHECK") == 1, left)
    del refind.HELD_BY_THE_CHECK
    used(doc)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-closed-"), "closed.FCStd")
    doc.saveAs(path)
    closed(doc, "made", before)
    for turn in ("opened", "opened again"):
        doc = App.openDocument(path)
        used(doc)
        closed(doc, turn, before, frees)
