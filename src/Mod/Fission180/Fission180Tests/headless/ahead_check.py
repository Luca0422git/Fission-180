# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the first step in an opened design would read is read before it (fission180/ahead.py), and what the picks of a
step stand on is looked at again only where a change reached it (picks._known_right). Counted, not timed.

    freecadcmd -c "from Fission180Tests.headless import ahead_check; ahead_check.main()"
"""

import json
import os
import tempfile
import traceback

import FreeCAD as App
import Part

_count = [0]


def _say(ok, what, detail=""):
    _count[0] += 1
    detail = "" if ok else str(detail).replace("\n", " | ")
    print("\nahead check %s %s %s" % ("ok" if ok else "BAD", what, detail), flush=True)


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
    before = {o.Name: o.dumpContent() for o in (doc.APad, doc.AFillet, doc.CFillet)}
    asked = _asked(refind, lambda: [None for _step in picks.ahead(doc)])
    _say({"APad", "CPad"} <= set(asked), "an opened design: all picks looked at", asked)
    _say(before == {name: doc.getObject(name).dumpContent() for name in before}, "and nothing changed by it")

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


def main():
    from fission180 import doc_epoch, picks

    try:
        doc_epoch.install()
        picks.install()
        doc = App.newDocument("Ahead")
        with tempfile.TemporaryDirectory() as folder:
            doc = _picks_check(doc, os.path.join(folder, "Ahead.FCStd"))
            _names_check(doc)
            App.closeDocument(doc.Name)
    except Exception:
        _say(False, "the check runs to its end", traceback.format_exc())
    print("\nahead check done %d" % _count[0], flush=True)
