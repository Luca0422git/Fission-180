# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the first step in an opened design would read is read before it (fission180/ahead.py), and what the picks of a
step stand on is looked at again only where a change reached it (picks._known_right). Counted, not timed.

    freecadcmd -c "from Fission180Tests.headless import ahead_check; ahead_check.main()"
"""

import io
import json
import os
import tempfile
import traceback
import zipfile

import FreeCAD as App
import Part

_count = [0]


def _say(ok, what, detail=""):
    _count[0] += 1
    detail = "" if ok else str(detail).replace("\n", " | ")
    print("\nahead check %s %s %s" % ("ok" if ok else "BAD", what, detail), flush=True)


def _content(objects):
    """What each object holds. (dumpContent is a zip file: it has the time in it, in steps of two seconds.)"""
    found = {}
    for obj in objects:
        with zipfile.ZipFile(io.BytesIO(bytes(obj.dumpContent()))) as packed:
            found[obj.Name] = {name: packed.read(name) for name in packed.namelist()}
    return found


def _part(doc, name, at):
    """A plate with a round on one edge and a second plate on its top."""
    body = doc.addObject("PartDesign::Body", name)
    sketch = body.newObject("Sketcher::SketchObject", name + "Sketch")
    points = [App.Vector(at, 0), App.Vector(at + 20, 0), App.Vector(at + 20, 10), App.Vector(at, 10)]
    for one, other in zip(points, points[1:] + points[:1]):
        sketch.addGeometry(Part.LineSegment(one, other))
    pad = body.newObject("PartDesign::Pad", name + "Pad")
    pad.Profile, pad.Length = sketch, 5
    doc.recompute()
    fillet = body.newObject("PartDesign::Fillet", name + "Fillet")
    fillet.Base, fillet.Radius = (pad, ["Edge1"]), 1
    doc.recompute()
    return pad, fillet


class _Counted:
    """How often `name` of `module` is called."""

    def __init__(self, module, name):
        self.module, self.name, self.calls = module, name, []

    def __enter__(self):
        self.was = was = getattr(self.module, self.name)

        def counted(*args, **kwargs):
            self.calls.append(args)
            return was(*args, **kwargs)

        setattr(self.module, self.name, counted)
        return self.calls

    def __exit__(self, *_exc):
        setattr(self.module, self.name, self.was)


def _asked(refind, work):
    """The names of the objects whose elements were compared with what is remembered in `work`."""
    with _Counted(refind, "another_now") as calls:
        work()
    return sorted({pool.owner.Name for pool, _name, _rec in calls})


def _picks_check(doc, path):
    from fission180 import lineage, picks, refind, timeline_ops

    doc.UndoMode = 1
    a_pad, a_round = _part(doc, "A", 0)
    _b_pad, b_round = _part(doc, "B", 50)
    c_pad, _c_round = _part(doc, "C", 100)

    timeline_ops.suppress(doc, [b_round.Name])
    asked = _asked(refind, lambda: timeline_ops.unsuppress(doc, [b_round.Name]))
    ok = not {"APad", "CPad"} & set(asked)
    _say(ok, "an operation leaves the picks alone that it did not reach", asked)

    def longer():
        a_pad.Length = 7
        doc.recompute()
        timeline_ops.suppress(doc, [b_round.Name])

    asked = _asked(refind, longer)
    _say("APad" in asked and "CPad" not in asked, "picks on a part that changed are looked at again", asked)

    # another element under the same name: seen although nothing else was changed
    doc.openTransaction("Wrong edge")
    text = json.loads(a_round.Fission180Picks)
    away = next(i for i in range(1, 13) if "Edge%d" % i != text["Base"][0][1])
    with picks.paused():
        text["Base"][0][1] = "Edge%d" % away
        a_round.Base = (a_pad, ["Edge%d" % away])
        a_round.Fission180Picks = json.dumps(text, sort_keys=True)
    doc.commitTransaction()
    records = picks._records(a_round)["Base"]
    _say(not picks._known_right(a_round, "Base", records), "a step that changed is not known")
    for _step in picks.ahead(doc):
        pass
    _say(not picks._known_right(a_round, "Base", records), "a wrong pick is left to the operation")
    doc.undo()

    doc.recompute()
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    refind._POOLS.clear()
    doc = App.openDocument(path)
    before = _content((doc.APad, doc.AFillet, doc.CFillet))
    asked = _asked(refind, lambda: [None for _step in picks.ahead(doc)])
    _say({"APad", "CPad"} <= set(asked), "an opened design: all picks looked at", asked)
    _say(before == _content(map(doc.getObject, before)), "and nothing changed by it")

    def off_and_on():
        timeline_ops.suppress(doc, ["BFillet"])
        timeline_ops.unsuppress(doc, ["BFillet"])

    with _Counted(lineage, "origin") as read:
        asked = _asked(refind, off_and_on)
        owners = {owner.Name for owner, *_rest in read}
    ok = not {"APad", "CPad"} & (owners | set(asked))
    _say(ok, "the first operation reads only what it reaches", (owners, asked))
    return doc


def _names_check(doc):
    from fission180 import model_names, parameters

    def looked(work):
        with _Counted(parameters, "_object_rows") as calls:
            work()
        return {args[0].Name for args in calls}

    model_names.keep_all(doc)
    model_names._LOOKED.forget(doc.Name)
    model_names._GIVEN.forget(doc.Name)
    for _step in model_names.ahead(doc):
        pass
    found = looked(lambda: model_names.keep_all(doc))
    _say(not found, "the names of all sizes are known before the first step", sorted(found)[:5])
    doc.APad.Length = 9
    found = looked(lambda: model_names.keep_all(doc))
    _say("APad" in found and "CPad" not in found, "then only those of what changed", sorted(found)[:5])

    model_names._LOOKED.forget(doc.Name)
    numbers = dict(model_names.stored(doc.CPad))
    _say(bool(numbers), "a size has its name", numbers)
    setattr(doc.CPad, model_names.PROP, {})
    for _step in model_names.ahead(doc):
        pass
    _say(not model_names.stored(doc.CPad), "reading ahead gives no names")
    model_names.keep_all(doc)
    _say(set(model_names.stored(doc.CPad)) == set(numbers), "a size without a name gets it all the same")


def _round_shape():
    """A shape whose box is another one as it was drawn (of its triangles)."""
    curve = Part.BSplineCurve()
    points = [(0, 0, 0), (10, 8, 0), (25, -3, 0), (30, 12, 0), (12, 22, 0)]
    curve.interpolate([App.Vector(*p) for p in points], PeriodicFlag=True)
    return Part.Face(Part.Wire(curve.toShape())).extrude(App.Vector(0, 3, 14))


def _boxes_check(doc):
    """The boxes of the bodies, which the squares of Create Sketch are placed by."""
    from fission180 import ahead, bodies

    part = doc.addObject("App::Part", "Turned")
    part.Placement = App.Placement(App.Vector(300, -40, 7), App.Rotation(App.Vector(1, 2, 3), 33))
    made = {}
    loose = Part.makeCompound([_round_shape(), Part.makeLine((0, 0, 0), (0, 0, 90))])
    for name, shape in (("Round", _round_shape()), ("Loose", loose), ("Plain", _round_shape())):
        body = doc.addObject("PartDesign::Body", name)
        if name != "Plain":
            part.addObject(body)
        step = body.newObject("PartDesign::Feature", name + "Step")
        step.Shape = shape
        made[name] = body
    off = doc.addObject("PartDesign::Body", "Off")
    off.newObject("PartDesign::Feature", "OffStep").Shape = Part.makeBox(1, 1, 1)
    doc.recompute()
    off.Visibility = False
    body = made["Round"]
    seen = [one for one in doc.findObjects("PartDesign::Body") if one is not off]
    for one in seen:
        one.Shape.tessellate(1.0)

    def read(which):
        with _Counted(bodies, "global_shape") as calls:
            box = bodies.global_box(which)
        return [getattr(box, k) for k in ("XMin", "XMax", "YMin", "YMax", "ZMin", "ZMax")], len(calls)

    def far(one, other):
        return max(abs(a - b) for a, b in zip(one, other))

    bodies._BOXES.clear()
    want = {one.Name: read(one)[0] for one in seen}
    drawn = bodies.placed_shape(body).BoundBox
    drawn = [getattr(drawn, k) for k in ("XMin", "XMax", "YMin", "YMax", "ZMin", "ZMax")]
    _say(far(want["Round"], drawn) > 0.1, "a box is not of the triangles", (want["Round"], drawn))

    bodies._BOXES.clear()
    before = _content(doc.Objects)
    kept = [(doc.Name, "Round") in bodies._BOXES for _step in bodies.boxes_ahead(doc)]
    _say(len(kept) > len(body.Shape.Faces), "the boxes are worked out a face at a time", kept)
    _say(before == _content(doc.Objects), "and nothing changed by it")
    for one in seen:
        if one is not made["Loose"]:
            box, asked = read(one)
            ok = not asked and far(box, want[one.Name]) < 1e-9
            _say(ok, "the first Create Sketch finds the box of %s" % one.Name, (asked, box, want[one.Name]))
    box, asked = read(made["Loose"])
    _say(asked == 1 and far(box, want["Loose"]) < 1e-9, "a loose line counts too", (asked, box, want["Loose"]))
    _say((doc.Name, "Off") not in bodies._BOXES, "a body that is off is left", list(bodies._BOXES))

    bodies._BOXES.clear()
    job = bodies.boxes_ahead(doc)
    for _step in range(kept.index(True) - 1):
        next(job)
    part.Placement = App.Placement(App.Vector(-300, 0, 0), App.Rotation())  # (while its faces are being read)
    for _step in job:
        pass
    box, asked = read(body)
    _say(asked == 1 and abs(box[0] - want["Round"][0]) > 100, "a body moved since is read again", (asked, box))

    bodies._BOXES.clear()
    ahead._queue.opened(doc.Name, [bodies.boxes_ahead(doc)])
    for _step in range(kept.index(True) - 1):
        ahead._queue.work(doc.Name, 0)
    waited = ahead._queue.first() == doc.Name
    App.closeDocument(doc.Name)
    _say(waited and ahead._queue.first() is None, "a design closed in the middle of it is read no further")


def main():
    from fission180 import doc_epoch, picks

    try:
        doc_epoch.install()
        picks.install()
        doc = App.newDocument("Ahead")
        with tempfile.TemporaryDirectory() as folder:
            doc = _picks_check(doc, os.path.join(folder, "Ahead.FCStd"))
            _names_check(doc)
            _boxes_check(doc)  # (closes it)
    except Exception:
        _say(False, "the check runs to its end", traceback.format_exc())
    print("\nahead check done %d" % _count[0], flush=True)
