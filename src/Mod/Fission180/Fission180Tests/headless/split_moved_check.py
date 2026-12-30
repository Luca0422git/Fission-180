# SPDX-License-Identifier: LGPL-2.1-or-later
"""A split body in a component that was moved: computed again, each body has the piece it had (found 2026-12-30), in
real FreeCAD without a window.

    freecadcmd -c "from Fission180Tests.headless import split_moved_check as c; c.main()"

  halves       the pieces of a Split Body, of a Silhouette Split and of an extrude of several shapes stay with their
               bodies wherever the component goes, also when the step is built anew (its dialog, OK) and in a copy
  halves_kept  a step saved before it kept where its body stood: the same, by the piece its body has. Nothing changes
               for a design whose component was never moved

Prints "split moved BAD <what>" for each failed check and "split moved done <n>" at the end.
"""

import FreeCAD as App

from . import paste_new_check as made_up

V = App.Vector
_count = [0]
#: moves that bring one half to where the other one was, or beside it, and turns
WAYS = (
    App.Placement(V(-10, 0, 0), App.Rotation()),
    App.Placement(V(10, 0, 0), App.Rotation()),
    App.Placement(V(-7, 3, 40), App.Rotation()),
    App.Placement(V(20, 20, 0), App.Rotation(V(0, 0, 1), 180)),
    App.Placement(V(0, 0, 0), App.Rotation(V(0, 1, 0), 90)),
)


def check(ok, what, more=""):
    _count[0] += 1
    print("split moved %s %s %s" % ("ok" if ok else "BAD", what, more if not ok else ""), flush=True)


def _near(a, b):
    return all(abs(x - y) < 1e-4 for x, y in zip(a, b))


def _look(body):
    """Volume, middle and size of what the last step of `body` gives, in the body's coordinates."""
    from fission180 import shape_box

    shape = body.Tip.Shape
    box, solids = shape_box.plain(shape), shape.Solids
    middle = sum((s.CenterOfMass * s.Volume for s in solids), V()) * (1 / shape.Volume)
    return [shape.Volume, *middle, box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax]


def _compute_all(doc):
    from fission180 import timeline_ops

    for obj in doc.Objects:
        obj.touch()
    timeline_ops.recompute(doc)
    timeline_ops.settle(doc)


def _halves(kind):
    """(design, component, the split step, how to build it anew) with a part 20 x 20 x 10 in equal pieces."""
    from fission180 import components, extrude, extrude_pieces, silhouette, split

    from . import copied_names_check

    doc = App.newDocument("Halves")
    holder = components.new_component(doc, "Holder")
    block = made_up._box(doc, holder, "Block", (20, 20, 10), (0, 0, 0))
    doc.recompute()
    if kind == "Split Body":
        options = {"body": block, "tool": (made_up._middle(doc, block), "")}
        step = split.build(options)
        again = lambda: split.build(options, step)  # noqa: E731
    elif kind == "Split Body in four":
        across = block.newObject("PartDesign::Plane", "Across")
        side = [o for o in block.Origin.OriginFeatures if o.Role == "XZ_Plane"][0]
        across.AttachmentSupport, across.MapMode = [(side, "")], "FlatFace"
        across.AttachmentOffset.Base = V(0, 0, -10)
        doc.recompute()
        options = {"body": block, "tools": [(made_up._middle(doc, block), ""), (across, "")]}
        step = split.build(options)
        again = lambda: split.build(options, step)  # noqa: E731
    elif kind == "Silhouette Split":
        round_ = block.newObject("PartDesign::AdditiveCylinder", "Round")
        round_.Radius, round_.Height = 6, 10
        block.removeObject(block.Group[0])
        round_.BaseFeature = None
        block.Tip = round_
        doc.recompute()
        way = [o for o in block.Origin.OriginFeatures if o.Role == "X_Axis"][0]
        options = {"body": block, "direction": (way, ""), "operation": "body"}
        step = silhouette.build(options)
        again = lambda: silhouette.build(options, step)  # noqa: E731
    else:  # an extrude of two squares: a body for each
        body = components.new_body_in(doc, holder, "First")
        sketch = body.newObject("Sketcher::SketchObject", "Two")
        copied_names_check._square(sketch, 40, 0, 6)
        copied_names_check._square(sketch, 50, 0, 6)
        doc.recompute()
        options = {"operation": "new_body", "distance": 5.0}
        lead = extrude.make(body, sketch, options, "Two")
        doc.recompute()
        step = extrude_pieces.step_of(lead)
        again = lambda: extrude.update(lead, sketch, options)  # noqa: E731
    doc.recompute()
    return doc, holder, step, again


KINDS = {"Split Body": 2, "Split Body in four": 4, "Silhouette Split": 2, "Extrude of two": 2}


def _old(step):
    """`step` as it was saved until 2026-12-30: it does not know where its body stood."""
    from fission180 import bodies

    for prop in ("Fission180Split", "Fission180Pieces"):
        meta = bodies.load_meta(step, prop)
        if meta:
            meta.pop("at", None)
            bodies.save_meta(step, prop, meta)


def halves():
    from fission180 import bodies, components, instances, split

    for kind, number in KINDS.items():
        doc, holder, step, again = _halves(kind)
        parts = [bodies.body_of(step)] + split.piece_bodies(step)
        check(len(parts) == number, "%s: a body for each piece" % kind, len(parts))
        first = [_look(b) for b in parts]
        for way in WAYS:
            what = "%s moved to %s, %g degrees" % (kind, tuple(way.Base), way.Rotation.Angle * 57.29578)
            holder.Placement = way
            _compute_all(doc)
            now = [_look(b) for b in parts]
            check(all(map(_near, now, first)), "%s: each body has its piece" % what, (now, first))
            again()
            doc.recompute()
            now = [_look(b) for b in parts]
            check(all(map(_near, now, first)), "... its dialog and OK: too", (now, first))
        copy = instances.paste_new(holder)
        doc.recompute()
        copy.Placement = App.Placement(V(-10, 0, 0), App.Rotation()).multiply(copy.Placement)
        _compute_all(doc)
        rows = [components.bodies_in(doc, holder).index(b) for b in parts]
        now = [_look(components.bodies_in(doc, copy)[i]) for i in rows]
        check(all(map(_near, now, first)), "%s: a copy, moved: too" % kind, (now, first))
        App.closeDocument(doc.Name)


def halves_kept():
    from fission180 import bodies, split

    for kind, number in KINDS.items():
        for way in WAYS:
            doc, holder, step, _again = _halves(kind)
            _old(step)
            parts = [bodies.body_of(step)] + split.piece_bodies(step)
            first = [_look(b) for b in parts]
            _compute_all(doc)
            now = [_look(b) for b in parts]
            check(all(map(_near, now, first)), "%s, saved before: as it was" % kind, (now, first))
            holder.Placement = way
            _compute_all(doc)
            now = [_look(b) for b in parts]
            what = "%s, saved before, moved to %s, %g degrees" % (kind, tuple(way.Base), way.Rotation.Angle * 57.29578)
            if number == 2 or way.Rotation.isIdentity():
                check(all(map(_near, now, first)), "%s: each body has its piece" % what, (now, first))
            else:  # (turned, only its own body is sure)
                check(_near(now[0], first[0]), "%s: its body has its piece" % what, (now[0], first[0]))
            App.closeDocument(doc.Name)


CASES = [halves, halves_kept]


def main():
    import traceback

    for case in CASES:
        try:
            case()
        except Exception:
            check(False, case.__name__, traceback.format_exc())
    print("split moved done %d" % _count[0], flush=True)
