# SPDX-License-Identifier: LGPL-2.1-or-later
"""Whose timeline a step is in (assembly context, 0.1.0-beta.4.5.1): real FreeCAD, no
window; run by Fission180Tests/unit/test_step_owner_freecad.py. Prints "step owner check BAD
<what>" for every failed check and "step owner check done <n>" at the end.

Fusion makes a feature in the ACTIVE component's timeline, also when it changes a body of
another component; the geometry stays in that body. Here (components.claim_steps,
step_home, timeline_ops.hidden_for):

1 A holds a block, B (and B's inner component C) a block each. A fillet on B's block made
  "while A is active" (claim_steps with A) is A's step: listed under A (snapshot's
  component), shown with A active, hidden with B active, shown with the design active; its
  geometry stays in B's body. A fillet on A's own block is not claimed; the steps made before
  the dialog are not either.
2 The design active: a fillet on B's block is the design's (hidden with B active).
3 A step of a component the command made (New Component) stays that component's.
4 Undo takes the claimed step away, Redo brings it back with its owner; the claim touches
  nothing (no recompute pending).
5 Saved and opened again: the owner is kept, the timeline lists it the same way.
6 A step saved before (no owner) stays its body's component's; a deleted owner gives the
  step back to its body's component.
7 Deleting the component whose timeline lists a step on another component's body deletes
  that step too (Fusion deletes a component's features), in the same undo step.
8 The same component with a pasted copy: the copy takes the component over, so the step stays
  and is listed under the copy; also when the component goes with the assembly around it while
  its copy stays outside. Deleting the last one takes the step.
"""

import os
import tempfile

import FreeCAD as App
import Part

from fission180 import components, timeline_ops

_count = [0]
V = App.Vector


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "step owner check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _block(doc, name, container, x=0.0):
    body = components.new_body_in(doc, container)
    sketch = body.newObject("Sketcher::SketchObject", name + "Sketch")
    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    pts = [V(x, 0, 0), V(x + 20, 0, 0), V(x + 20, 10, 0), V(x, 10, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", name + "Pad")
    pad.Profile = sketch
    pad.Length = 5
    body.Tip = pad
    return body, pad


def _fillet(body, base, name):
    fillet = body.newObject("PartDesign::Fillet", name)
    fillet.Base = (base, ["Edge1"])
    fillet.Radius = 1.0
    body.Tip = fillet
    return fillet


def _home_label(obj):
    home = components.step_home(obj, timeline_ops.body_of(obj))
    return home.Label if home is not None else "(design)"


def _listed(doc, name):
    """(component label the timeline gives, hidden with A, with B, with the design)."""
    tl = timeline_ops.timeline(doc, deps=False)
    item = tl.find(name)
    a = doc.getObjectsByLabel("A")[0]
    b = doc.getObjectsByLabel("B")[0]
    return (
        item.component if item is not None else None,
        name in timeline_ops.hidden_for(doc, tl, a),
        name in timeline_ops.hidden_for(doc, tl, b),
        name in timeline_ops.hidden_for(doc, tl, None),
    )


def main():
    doc = App.newDocument("StepOwner")
    doc.UndoMode = 1
    a = components.new_component(doc, "A")
    b = components.new_component(doc, "B")
    c = components.new_component(doc, "C", parent=b)
    a_body, a_pad = _block(doc, "A", a)
    b_body, b_pad = _block(doc, "B", b, 40)
    c_body, c_pad = _block(doc, "C", c, 80)
    doc.recompute()

    # 1 -- a fillet on B's block with A active is A's step
    since = components.last_id(doc)
    doc.openTransaction("Fillet")
    f_b = _fillet(b_body, b_pad, "FilletOnB")
    f_a = _fillet(a_body, a_pad, "FilletOnA")
    doc.recompute()
    claimed = components.claim_steps(doc, since, a)
    doc.commitTransaction()
    _print(claimed == [f_b], "1 only the step on B's body is claimed", [o.Name for o in claimed])
    _print(
        getattr(f_b, components.OWNER, None) == a.Name,
        "1 it remembers A",
        getattr(f_b, components.OWNER, None),
    )
    _print(not components.is_claimed(f_a), "1 A's own fillet has no owner")
    _print(not components.is_claimed(b_pad), "1 a step made before the dialog is not claimed")
    _print(_home_label(f_b) == "A", "1 step_home is A", _home_label(f_b))
    _print(f_b in b_body.Group, "1 the geometry stays in B's body")
    _print(components.container_of(b_body) is b, "1 B's body is still in B")
    listed = _listed(doc, f_b.Name)
    _print(listed == ("A", False, True, False), "1 listed under A, hidden with B active", listed)
    _print(
        _listed(doc, b_pad.Name) == ("B", True, False, False),
        "1 B's own pad stays B's",
        _listed(doc, b_pad.Name),
    )
    _print(990 < b_body.Shape.Volume < 999.99, "1 B's block is rounded", b_body.Shape.Volume)
    _print("Touched" not in list(f_b.State), "4 the claim touches nothing", list(f_b.State))

    # 2 -- the design active: a fillet on C's block (inside B) is the design's
    since = components.last_id(doc)
    doc.openTransaction("Fillet C")
    f_c = _fillet(c_body, c_pad, "FilletOnC")
    doc.recompute()
    components.claim_steps(doc, since, None)
    doc.commitTransaction()
    _print(
        getattr(f_c, components.OWNER, None) == components.ROOT_OWNER,
        "2 the design's step",
        getattr(f_c, components.OWNER, None),
    )
    tl = timeline_ops.timeline(doc, deps=False)
    _print(f_c.Name in timeline_ops.hidden_for(doc, tl, b), "2 hidden with B active")
    _print(f_c.Name in timeline_ops.hidden_for(doc, tl, c), "2 hidden with C active")
    _print(f_c.Name not in timeline_ops.hidden_for(doc, tl, None), "2 shown with the design")
    _print(tl.find(f_c.Name).component == "", "2 the timeline lists no component for it")

    # 3 -- a component the command made keeps its steps
    since = components.last_id(doc)
    doc.openTransaction("New Component")
    d = components.new_component(doc, "D")
    d_body, d_pad = _block(doc, "D", d, 120)
    doc.recompute()
    components.claim_steps(doc, since, a)
    doc.commitTransaction()
    _print(not components.is_claimed(d_pad), "3 the new component's step stays its own")
    _print(_home_label(d_pad) == "D", "3 listed under D", _home_label(d_pad))

    # 4 -- undo / redo
    name = f_b.Name
    doc.undo()  # New Component
    doc.undo()  # Fillet C
    doc.undo()  # Fillet (both)
    _print(doc.getObject(name) is None, "4 undo takes the claimed step away")
    doc.redo()
    back = doc.getObject(name)
    _print(back is not None, "4 redo brings it back")
    if back is not None:
        _print(
            getattr(back, components.OWNER, None) == a.Name,
            "4 with its owner",
            getattr(back, components.OWNER, None),
        )
        _print(_listed(doc, name)[:3] == ("A", False, True), "4 listed under A again",
               _listed(doc, name))
    doc.redo()
    doc.redo()
    doc.recompute()

    # 5 -- saved and opened again
    path = os.path.join(tempfile.mkdtemp(), "step_owner.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    f_b = doc.getObject(name)
    _print(f_b is not None and getattr(f_b, components.OWNER, None) is not None,
           "5 the owner is saved")
    if f_b is not None:
        _print(_listed(doc, name) == ("A", False, True, False), "5 listed under A after reopening",
               _listed(doc, name))
        _print(f_b.isValid(), "5 the step is valid", f_b.State)
        status = f_b.getTypeOfProperty(components.OWNER)
        _print("Hidden" in status and "Output" in status,
               "5 the owner is hidden and touches nothing", status)

    # 6 -- a step saved before (no owner); an owner that is gone
    b = doc.getObjectsByLabel("B")[0]
    b_pad = doc.getObject("BPad")
    _print(_home_label(b_pad) == "B", "6 a step without owner is its body's component's",
           _home_label(b_pad))
    if f_b is not None:
        setattr(f_b, components.OWNER, "NoSuchComponent")
        _print(_home_label(f_b) == "B", "6 an owner that is gone: its body's component",
               _home_label(f_b))
    # 7 -- deleting the component that lists a step on another component's body
    _deleting(doc)
    _taken_over(doc)
    print("step owner check done %d" % _count[0], flush=True)


def _deleting(doc):
    """7: E (a component of its own) makes a fillet on B's block; deleting E takes the
    fillet with it (one undo step: Undo brings both back, the fillet still E's)."""
    doc.UndoMode = 1
    b_body = doc.getObject("BPad").getParentGeoFeatureGroup()
    e = components.new_component(doc, "E")
    _block(doc, "E", e, 200)
    doc.recompute()
    before = b_body.Shape.Volume
    since = components.last_id(doc)
    doc.openTransaction("Fillet by E")
    tip = b_body.Tip
    f = _fillet(b_body, tip, "FilletByE")
    f.Base = (tip, ["Edge3"])
    doc.recompute()
    components.claim_steps(doc, since, e)
    doc.commitTransaction()
    name = f.Name
    rounded = b_body.Shape.Volume
    _print(rounded < before - 0.01, "7 E's fillet rounds B's block", (before, rounded))
    _print([o.Name for o in components.owned_elsewhere(doc, e)] == [name],
           "7 E lists the fillet as its step on another body")
    components.remove(doc, e)
    _print(doc.getObject(name) is None, "7 deleting E takes its fillet on B's body")
    _print(abs(b_body.Shape.Volume - before) < 1e-6, "7 B's block as before E's fillet",
           (b_body.Shape.Volume, before))
    _print(b_body.Tip is tip, "7 B's body ends where it did", b_body.Tip and b_body.Tip.Name)
    doc.undo()
    doc.recompute()
    back = doc.getObject(name)
    _print(back is not None and doc.getObjectsByLabel("E") != [],
           "7 one Undo brings E and its fillet back")
    if back is not None:
        _print(_home_label(back) == "E", "7 still E's step", _home_label(back))
        _print(abs(b_body.Shape.Volume - rounded) < 1e-6, "7 B's block rounded again",
               b_body.Shape.Volume)


def _taken_over(doc):
    """8: who the step belongs to when the component it was made with is deleted."""
    from fission180 import instances

    b_body = doc.getObject("BPad").getParentGeoFeatureGroup()
    plain = b_body.Shape.Volume

    def step_by(part, label):
        since = components.last_id(doc)
        doc.openTransaction("Fillet by " + label)
        tip = b_body.Tip
        f = _fillet(b_body, tip, "FilletBy" + label)
        f.Base = (tip, ["Edge3"])
        doc.recompute()
        components.claim_steps(doc, since, part)
        doc.commitTransaction()
        return f

    for what, nested in (("the component", False), ("the assembly around it", True)):
        outer = components.new_component(doc, "Around") if nested else None
        g = components.new_component(doc, "G", parent=outer)
        _block(doc, "G%d" % nested, g, 300)
        doc.recompute()
        copy = instances.make_instance(g, parent=None, placement=App.Placement(V(0, 90, 0), App.Rotation()))
        doc.recompute()
        f = step_by(g, "G%d" % nested)
        name, kept = f.Name, b_body.Shape.Volume
        components.remove(doc, outer if nested else g)
        f = doc.getObject(name)
        what = "8 %s deleted, its copy stays: " % what
        _print(f is not None and abs(b_body.Shape.Volume - kept) < 1e-6, what + "the fillet too",
               b_body.Shape.Volume)
        _print(f is not None and components.step_home(f) is copy, what + "it is the copy's now",
               f and _home_label(f))
        components.remove(doc, copy)
        _print(doc.getObject(name) is None and abs(b_body.Shape.Volume - plain) < 1e-6,
               what + "it goes with the last one", (b_body.Shape.Volume, plain))
        doc.undo()
        doc.undo()
        doc.recompute()
        f = doc.getObject(name)
        _print(f is not None and _home_label(f) == "G", what + "two Undos: G's again",
               f and _home_label(f))
        doc.redo()
        doc.redo()
        doc.recompute()
        _print(doc.getObject(name) is None and abs(b_body.Shape.Volume - plain) < 1e-6,
               what + "two Redos: gone again", (b_body.Shape.Volume, plain))


if __name__ == "__main__":
    main()
