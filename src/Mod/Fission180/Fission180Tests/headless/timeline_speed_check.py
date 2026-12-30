# SPDX-License-Identifier: LGPL-2.1-or-later
"""The timeline's speed-ups give the answers they gave before, in real FreeCAD without a
window; run by Fission180Tests/unit/test_timeline_speed_freecad.py. Prints "timeline check BAD
<what>" for every failed check and "timeline check done <n>" at the end.

- _Twins (a step's edges / faces found again on a new base: the shape's lists and boxes read
  once) names the same elements as one _twin_name per element did (kept below as
  _old_twin_name), on a plate of 1,000 edges, its faces and an edge that moved;
- a timeline read's per-step answers (_step_label, _follower_problem, _locked) are those of
  the old way (kept below) for every object of a small design;
- a step switched off whose edges a later step picked: what stands behind both is computed once,
  after that later step went off too, not on the way there as well;
- the name of a step in an undo step's title, the marker sent to the end and a step deleted ask no step what it uses
  for that (they read the timeline as if to move one: a quarter of a second on a big design, up to four times);
- the steps of a design read a few at a time (read_some), however little time there is: it ends, no step is asked
  twice, and the timeline put together from it is the one read in one go.
"""

import FreeCAD as App
import Part

from fission180 import timeline_ops as ops

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("timeline check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def main():
    try:
        _twins()
        _per_step()
        _suppressed_once()
        _what_steps_use()
        _a_few_at_a_time()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "raised %s" % exc)
    print("timeline check done %d" % _count[0], flush=True)


def _old_twin_name(shape, element, tol=1e-6):
    """timeline_ops._twin_name as it was (lists and boxes read per element): the reference."""
    if element.ShapeType == "Edge":
        candidates, prefix = shape.Edges, "Edge"
    elif element.ShapeType == "Face":
        candidates, prefix = shape.Faces, "Face"
    else:
        return None
    box = element.BoundBox
    for i, c in enumerate(candidates):
        b = c.BoundBox
        if (
            abs(b.XMin - box.XMin) > tol
            or abs(b.XMax - box.XMax) > tol
            or abs(b.YMin - box.YMin) > tol
            or abs(b.YMax - box.YMax) > tol
            or abs(b.ZMin - box.ZMin) > tol
            or abs(b.ZMax - box.ZMax) > tol
        ):
            continue
        if prefix == "Edge":
            if abs(c.Length - element.Length) <= tol * 10:
                return "%s%d" % (prefix, i + 1)
        elif abs(c.Area - element.Area) <= tol * 100:
            return "%s%d" % (prefix, i + 1)
    return None


def _twins():
    plate = Part.makeBox(190, 210, 5)
    holes = [
        Part.makeCylinder(3, 5, V(5 + i * 10, 5 + j * 10, 0)) for i in range(18) for j in range(20)
    ]
    shape = plate.cut(Part.makeCompound(holes))
    edges = shape.Edges
    picked = [edges[i].copy() for i in range(0, len(edges), max(1, len(edges) // 20))][:20]
    picked += [face.copy() for face in shape.Faces[:6]]
    picked += [edges[3].translated(V(0.5, 0, 0)), shape.Vertexes[0], edges[7].copy()]
    old = [_old_twin_name(shape, e) for e in picked]
    twins = ops._Twins(shape)
    new = [twins.name(e) for e in picked]
    found = len(old) - old.count(None)
    _print(new == old, "the same names for %d elements (%d found)" % (len(old), found))
    _print(None in old and old.count(None) >= 2, "the moved edge and the vertex are not found")
    _print([ops._twin_name(shape, e) for e in picked] == old, "_twin_name alone as before")


def _old_step_label(obj):
    if ops.STEP_LABEL in obj.PropertiesList:
        return getattr(obj, ops.STEP_LABEL, "") or obj.Name
    return obj.Label


def _per_step():
    doc = App.newDocument("timeline_speed_check")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)))
    named = doc.addObject("App::FeaturePython", "Named")
    named.addProperty("App::PropertyString", ops.STEP_LABEL, "Fission180", "")
    named.Label = "Shown name"
    empty = doc.addObject("App::FeaturePython", "Empty")
    empty.addProperty("App::PropertyString", ops.STEP_LABEL, "Fission180", "")
    named.Fission180StepLabel = "Repair 2"
    doc.recompute()
    from fission180 import extrude_bodies

    for obj in doc.Objects:
        _print(ops._step_label(obj) == _old_step_label(obj), "%s: the same step label" % obj.Name)
        _print(
            ops._follower_problem(obj, extrude_bodies) == ops._follower_problem(obj),
            "%s: the same follower problem" % obj.Name,
        )
        _print(ops._follower_problem(obj, None) == ("", ""), "%s: no module, no problem" % obj.Name)
        kept = []
        first = ops._locked(obj, kept)
        same = first == ops._locked(obj) == ops._locked(obj, kept)
        _print(same, "%s: the same padlock" % obj.Name)
    own = ops._step_label(named) == "Repair 2" and ops._step_label(empty) == "Empty"
    _print(own, "own labels")
    _print(ops._step_label(box) == box.Label, "a step without its own label: its Label")
    App.closeDocument(doc.Name)


class _Computed:
    """Counts how often each object is computed."""

    def __init__(self):
        self.of = {}

    def slotRecomputedObject(self, obj):
        self.of[obj.Name] = self.of.get(obj.Name, 0) + 1


def _suppressed_once():
    doc = App.newDocument("timeline_once_check")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")

    def block(name, at, size):
        step = body.newObject("PartDesign::AdditiveBox", name)
        step.Length, step.Width, step.Height = size
        step.Placement = App.Placement(V(*at), App.Rotation())
        doc.recompute()
        return step

    block("Plate", (0, 0, 0), (100, 40, 5))
    boss = block("Boss", (5, 5, 5), (20, 20, 10))
    top = [
        "Edge%d" % (i + 1)
        for i, edge in enumerate(boss.Shape.Edges)
        if all(abs(v.Z - 15) < 1e-6 for v in edge.Vertexes)
    ]
    rounded = body.newObject("PartDesign::Fillet", "Rounded")
    rounded.Base, rounded.Radius = (boss, top), 2
    doc.recompute()
    later = [block("Later%d" % i, (30 + 8 * i, 5, 5), (5, 5, 5)) for i in range(8)]
    fine = body.Shape.Volume
    _print(rounded.isValid() and len(top) == 4, "the boss's four top edges are rounded")

    count = _Computed()
    App.addDocumentObserver(count)
    try:
        ops.suppress(doc, ["Boss"])
        off = {o.Name for o in doc.Objects if ops.is_suppressed(o)}
        _print(
            off == {"Boss", "Rounded"}, "the boss and its fillet are off, nothing else: %s" % off
        )
        times = [count.of.get(step.Name, 0) for step in later]
        _print(max(times) == 1, "each of the 8 steps behind them is computed once: %s" % times)
        want = 100 * 40 * 5 + 8 * 125
        _print(abs(body.Shape.Volume - want) < 1e-6, "the part without the boss")
        _print(all(o.isValid() for o in doc.Objects), "nothing is in error")
        ops.unsuppress(doc, ["Boss", "Rounded"])
        _print(abs(body.Shape.Volume - fine) < 1e-6, "both back on: the part as it was")
    finally:
        App.removeDocumentObserver(count)
    App.closeDocument(doc.Name)


def _what_steps_use():
    doc = App.newDocument("timeline_uses_check")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    steps = []
    for i in range(4):
        step = body.newObject("PartDesign::AdditiveBox", "Block%d" % i)
        step.Placement = App.Placement(V(5 * i, 0, 0), App.Rotation())
        steps.append(step)
    doc.recompute()
    asked, real = [], ops.uses

    def counted(obj):
        asked.append(obj.Name)
        return real(obj)

    ops.uses = counted
    try:
        full = [i.display for i in ops.timeline(doc).items]
        _print(len(asked) == len(full) == 4, "to move a step each is asked what it uses: %s" % asked)
        del asked[:]
        _print(ops._label(doc, "Block2") == full[2], "the name of a step as the whole timeline has it")
        ops.roll(doc, {"Body": "Block1"})
        ops.roll_to_end(doc)
        _print(body.Tip is steps[3], "the marker at the end")
        _print(not asked, "a name and the marker: no step was asked what it uses: %s" % asked)
        ops.delete(doc, ["Block3"])
        # (each of the four at most once, for what stands on the deleted one)
        _print(max(asked.count(n) for n in set(asked) | {"Block0"}) <= 1, "a step deleted: %s" % asked)
        _print(body.Tip is steps[2] and abs(body.Shape.Volume - 2000) < 1e-6, "the part without it: %s" % body.Shape.Volume)
    finally:
        ops.uses = real
    App.closeDocument(doc.Name)


def _a_few_at_a_time():
    from fission180 import doc_epoch

    doc_epoch.install()
    doc = App.newDocument("FewAtATime")
    asked, real = [], ops._read_step

    def counted(obj, *args):
        asked.append(obj.Name)
        return real(obj, *args)

    def turns(seconds):
        n = 1
        while not ops.read_some(doc, seconds) and n < 50:
            n += 1
        return n

    try:
        for i in range(6):
            doc.addObject("Part::Box", "Block%d" % i)
        doc.recompute()
        whole = ops.snapshot(doc)
        ops._read_step = counted
        ops._STEPS.forget(doc.Name)
        n = turns(0.0)  # (no time at all: still one of them each time)
        _print(n == 6 and len(asked) == len(set(asked)) == 6, "six steps in six turns, each once: %s %s" % (n, asked))
        _print(ops.snapshot(doc) == whole and len(asked) == 6, "the timeline from it, no step asked again: %s" % asked)
        del asked[:]
        doc.Block3.Label = "Another"
        _print(turns(60.0) == 1 and asked == ["Block3"], "a step changed: that one alone is asked: %s" % asked)
        ops._STEPS.forget(doc.Name)
        installed, doc_epoch.installed = doc_epoch.installed, lambda: False
        try:  # (nothing can be kept of the design: it must not go on for ever)
            _print(turns(0.0) == 1, "without the watch on changes: read in one go")
        finally:
            doc_epoch.installed = installed
    finally:
        ops._read_step = real
        App.closeDocument(doc.Name)
