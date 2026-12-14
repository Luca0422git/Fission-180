# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ANIMATION workspace's speed-ups give the same answers as before, in real FreeCAD
without a window; run by Fission180Tests/unit/test_animation_speed_freecad.py. Prints
"animation check BAD <what>" for every failed check and "animation check done <n>" at the end.

- Trail lines (fission180/animation.py trail_lines) work out only the placements of the
  components a trailed component lies in; the points must be exactly those of the old way,
  which placed every component of the design for every point (kept below as _old_trail_lines).
- store / movables / the stored storyboards are kept while doc_epoch's count stands still;
  every change (a component made, deleted, undone, redone, the storyboards written or undone,
  the store deleted) must give the fresh answer at once.
"""

import json

import FreeCAD as App

from fission180 import animation, animation_core as core, bodies, components, doc_epoch

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("animation check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def main():
    try:
        _trails()
        _kept_answers()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "raised %s" % exc)
    print("animation check done %d" % _count[0], flush=True)


# -- trail lines -------------------------------------------------------------------------------
def _old_trail_lines(doc, board, t=None, steps=12):
    """animation.trail_lines as it was before the chain-only speed-up (the reference)."""
    names = [n for n in board.get("trails", []) if animation.component(doc, n) is not None]
    if not names:
        return []
    lines = []
    centres = {}
    for name in names:
        comp = animation.component(doc, name)
        inner = animation.local_box(doc, comp)
        if inner is not None:
            centres[name] = V(*core.box_centre(inner))
    for name, centre in centres.items():
        comp = animation.component(doc, name)
        for act in core.ordered(board, "transform", name):
            start, end = float(act["start"]), float(act["end"])
            if t is not None and start >= t:
                continue
            stop = end if t is None else min(end, t)
            count = steps if abs(float(act.get("angle") or 0.0)) > 1e-9 else 1
            points = []
            for i in range(count + 1):
                at = start + (stop - start) * i / float(count)
                world = animation.global_of(doc, animation.placements_of(doc, board, at))
                points.append(world[comp.Name].multVec(centre))
            if (points[0] - points[-1]).Length > 1e-6 or count > 1:
                lines.append(points)
    return lines


def _same(a, b):
    if len(a) != len(b):
        return False
    for la, lb in zip(a, b):
        if len(la) != len(lb):
            return False
        for p, q in zip(la, lb):
            if (p.x, p.y, p.z) != (q.x, q.y, q.z):
                return False
    return True


def _nested(doc):
    """Components three levels deep (4 x 3 x 2), each holding a box, at turned placements."""
    parts = []
    for i in range(4):
        top = doc.addObject("App::Part", "Top%d" % i)
        top.Placement = App.Placement(V(i * 50, 0, 0), App.Rotation(V(0, 0, 1), 7 * i))
        parts.append(top)
        for j in range(3):
            mid = doc.addObject("App::Part", "Mid%d_%d" % (i, j))
            top.addObject(mid)
            mid.Placement = App.Placement(V(0, j * 12, 3), App.Rotation(V(1, 0, 0), 11 * j))
            body = doc.addObject("PartDesign::Body", "MB%d_%d" % (i, j))
            mid.addObject(body)
            body.newObject("PartDesign::AdditiveBox", "MBx%d_%d" % (i, j))
            parts.append(mid)
            for k in range(2):
                low = doc.addObject("App::Part", "Low%d_%d_%d" % (i, j, k))
                mid.addObject(low)
                low.Placement = App.Placement(V(k * 4, 1, 0), App.Rotation(V(0, 1, 0), 13 * k))
                body = doc.addObject("PartDesign::Body", "B%d_%d_%d" % (i, j, k))
                low.addObject(body)
                box = body.newObject("PartDesign::AdditiveBox", "Bx%d_%d_%d" % (i, j, k))
                box.Length, box.Width, box.Height = 2 + k, 3, 4
                parts.append(low)
    doc.recompute()
    return parts


def _trails():
    doc = App.newDocument("animation_trails")
    parts = _nested(doc)

    def run(data):
        board = animation._board(data, animation.FIRST)
        for n, p in enumerate(parts):
            angle = 40.0 if n % 2 else 0.0
            at = 1.0 + n * 0.05
            core.record_transform(board, p.Name, (3, 1, 0), (0, 0, 1), angle, (1, 2, 0), at)
            if n % 3 == 0:
                core.record_transform(board, p.Name, (0, 0, 2), (1, 0, 0), 25.0, (0, 0, 0), at + 1)
            if n % 5 == 0:  # a start pose (made in the scratch zone)
                core.record_transform(board, p.Name, (1, 0, 0.5), (0, 1, 0), 15.0, (0, 0, 0), 0.0)
            if n % 7 == 0:  # the other order (move, then turn)
                act = core.record_transform(
                    board, p.Name, (0, 2, 0), (0, 0, 1), 10.0, (2, 0, 0), 3.0 + n * 0.02
                )
                if act is not None:
                    act["order"] = "mr"
        names = [p.Name for p in parts]
        # every level, a repeated name and one that is no component
        board["trails"] = names[::2] + ["Mid0_1", "Top3", "Mid0_1", "Nothing"]

    animation.change(doc, "Setup", run)
    board = animation.storyboard(doc, animation.FIRST)
    _print(bool(board["start"]["poses"]), "the storyboard has start poses")
    total = 0
    for t in (None, 0.0, 1.5, 2.7, 4.0, 9.0):
        old, new = _old_trail_lines(doc, board, t), animation.trail_lines(doc, board, t)
        total += sum(len(line) for line in old)
        _print(_same(old, new), "trail lines at t=%s: %d lines, the same points" % (t, len(old)))
    _print(total > 100, "trail lines have points (%d)" % total)
    doc.removeObject("Low0_0_0")
    old, new = _old_trail_lines(doc, board), animation.trail_lines(doc, board)
    _print(_same(old, new), "trail lines after a component was deleted")
    App.closeDocument(doc.Name)


# -- kept answers ------------------------------------------------------------------------------
def _fresh_store(doc):
    for obj in doc.findObjects("App::FeaturePython"):
        if obj.TypeId == "App::FeaturePython" and bodies.kind(obj) == animation.STORE_TYPE:
            return obj
    return None


def _fresh_movables(doc):
    return [c for c in components.list_components(doc) if components.alive(c)]


def _fresh_names(doc):
    obj = _fresh_store(doc)
    text = getattr(obj, animation.PROP, "") if obj is not None else ""
    return core.names(core.normalise(json.loads(text)) if text else core.empty())


def _same_answers(doc, what):
    store = animation.store(doc)
    fresh = _fresh_store(doc)
    same = store is fresh or (store is not None and fresh is not None and store.Name == fresh.Name)
    _print(same, "%s: the store" % what)
    names = [c.Name for c in animation.movables(doc)]
    _print(names == [c.Name for c in _fresh_movables(doc)], "%s: the components" % what)
    _print(animation.storyboards(doc) == _fresh_names(doc), "%s: the storyboards" % what)


def _kept_answers():
    doc_epoch.install()
    _print(doc_epoch.installed(), "doc_epoch watches the documents")
    doc = App.newDocument("animation_kept")
    doc.UndoMode = 1
    _same_answers(doc, "an empty design")
    for i in range(3):
        doc.openTransaction("Part %d" % i)
        doc.addObject("App::Part", "Comp%d" % i)
        doc.commitTransaction()
    _same_answers(doc, "three components made")

    # kept: asked again with nothing changed, the design is not read again
    calls = {"of_type": 0, "list": 0}
    of_type, list_components = components.of_type, components.list_components

    def counted_of_type(*args):
        calls["of_type"] += 1
        return of_type(*args)

    def counted_list(*args):
        calls["list"] += 1
        return list_components(*args)

    components.of_type, components.list_components = counted_of_type, counted_list
    try:
        for _ in range(5):
            animation.store(doc)
            animation.movables(doc)
            animation.storyboards(doc)
    finally:
        components.of_type, components.list_components = of_type, list_components
    _print(calls == {"of_type": 0, "list": 0}, "not read again while nothing changed %s" % calls)
    mine = animation.movables(doc)
    mine.append("changed by the caller")
    _print(len(animation.movables(doc)) == 3, "a caller changing its list does not change the next")

    animation.new_storyboard(doc)
    _same_answers(doc, "a storyboard made (the store made)")
    _print(animation.storyboards(doc) == ["Storyboard1"], "the new storyboard is read")
    animation.new_storyboard(doc)
    _same_answers(doc, "a second storyboard")
    doc.undo()
    _same_answers(doc, "Undo of the second storyboard")
    _print(animation.storyboards(doc) == ["Storyboard1"], "Undo: one storyboard again")
    doc.undo()
    _same_answers(doc, "Undo of the first storyboard (the store gone)")
    _print(animation.store(doc) is None, "Undo: no store again")
    doc.redo()
    _same_answers(doc, "Redo of the first storyboard")
    _print(animation.store(doc) is not None, "Redo: the store is back")

    obj = animation.store(doc)
    data = json.loads(getattr(obj, animation.PROP))
    data["storyboards"][0]["name"] = "Renamed"
    data["active"] = "Renamed"
    setattr(obj, animation.PROP, json.dumps(data))
    _same_answers(doc, "the stored text changed directly")
    _print(animation.storyboards(doc) == ["Renamed"], "the changed text is read")

    doc.openTransaction("Delete")
    doc.removeObject("Comp1")
    doc.commitTransaction()
    _same_answers(doc, "a component deleted")
    _print(len(animation.movables(doc)) == 2, "the deleted component is gone")
    doc.removeObject("Comp2")  # (outside any undo step)
    _same_answers(doc, "a component deleted outside an undo step")
    doc.undo()
    _same_answers(doc, "Undo of a delete")

    doc.removeObject(obj.Name)
    _same_answers(doc, "the store deleted")
    nothing = animation.store(doc) is None and animation.storyboards(doc) == []
    _print(nothing, "no store, no storyboards")
    animation.new_storyboard(doc)
    _same_answers(doc, "the store made again")

    name = doc.Name
    App.closeDocument(name)
    animation.forget(name)
    again = App.newDocument(name)
    _same_answers(again, "a new design of the same name")
    empty = animation.store(again) is None and animation.movables(again) == []
    _print(empty, "the new design is empty")
    App.closeDocument(again.Name)
