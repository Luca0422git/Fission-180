# SPDX-License-Identifier: LGPL-2.1-or-later
"""Things people make (person_parts.py), and their first sketch changed as a person changes it
(gaps G-01, G-04; real FreeCAD, no window): a line dragged, a corner cut off or deleted, a hole drawn in it, a side
swapped for an arc, the Extrude turned round, another count in a pattern, a step put in in the middle.

    freecadcmd -c "from Fission180Tests.headless import person_edits as h; h.main()"
    FISSION180_PERSON=hook,cup         only these parts
    FISSION180_PERSON_EDITS=drag,arc   only these edits
    FISSION180_PERSON_PART=2/3         the second of every three parts
    FISSION180_PERSON_PLANE=1          only: the first sketch put on another origin plane
    FISSION180_PERSON_FLIP=1           only: the first Extrude turned round
    FISSION180_PERSON_QUICK=1          a few of them, as the tests on GitHub do

Judged as hard_edits.py judges: by the same part built from the start as it is after the edit. An
Extrude turned round is judged by what must stay equal: the volume of every step, and that nothing is red.
"""

import itertools
import json
import math
import os
import re
import time
import traceback

import FreeCAD as App
import Part as P

from Fission180Tests.headless import hard_edits as hard

V = App.Vector


# -- the first sketch ------------------------------------------------------------------------------
class Outline:
    """Corners [(name of the side that starts there, x, y)] and what a person did to them: p["s1"] is a list of
    ("drag", side, dx, dy), ("cut", corner, size), ("drop", corner), ("arc", side, how far it bulges out),
    ("hole", x, y, r). A corner has the name of the side that starts there."""

    def __init__(self, corners, p):
        self.at = [[n, float(x), float(y), 0.0] for n, x, y in corners]
        self.holes = []
        for one in p.get("s1", ()):
            getattr(self, "_" + one[0])(*one[1:])

    def _index(self, name):
        return [c[0] for c in self.at].index(name)

    def _drag(self, side, dx, dy):
        i = self._index(side)
        for c in (self.at[i], self.at[(i + 1) % len(self.at)]):
            c[1] += dx
            c[2] += dy

    def _cut(self, corner, size):
        i = self._index(corner)
        here, before, after = self.at[i], self.at[i - 1], self.at[(i + 1) % len(self.at)]

        def toward(other):
            way = math.hypot(other[1] - here[1], other[2] - here[2])
            return [here[k] + (other[k] - here[k]) * size / way for k in (1, 2)]

        a, b = toward(before), toward(after)
        self.at[i : i + 1] = [["cut_" + corner, a[0], a[1], 0.0], [corner, b[0], b[1], here[3]]]

    def _drop(self, corner):
        del self.at[self._index(corner)]

    def _arc(self, side, bulge):
        self.at[self._index(side)][3] = float(bulge)

    def _hole(self, x, y, r):
        self.holes.append((x, y, r))

    def corner(self, name):
        i = self._index(name)
        return self.at[i][1], self.at[i][2]

    def sharp(self, *names):
        """The named corners that are still there as they were drawn: neither cut nor deleted."""
        have = [c[0] for c in self.at]
        return [self.corner(n) for n in names if n in have and "cut_" + n not in have]

    def pieces(self):
        """{name: the curve}"""
        out = {}
        for i, (name, x, y, bulge) in enumerate(self.at):
            _n, x2, y2, _b = self.at[(i + 1) % len(self.at)]
            a, z = V(x, y, 0), V(x2, y2, 0)
            if bulge:
                n = V(z.y - a.y, a.x - z.x, 0).normalize()  # (outwards: drawn counter-clockwise)
                out[name] = P.Arc(a, (a + z) * 0.5 + n * bulge, z)
            else:
                out[name] = P.LineSegment(a, z)
        for i, (x, y, r) in enumerate(self.holes):
            out["hole%d" % i] = P.Circle(V(x, y, 0), V(0, 0, 1), r)
        return out


def _tied(s):
    """The ends that meet joined, level and upright lines kept so, as the Line tool does."""
    from fission180.ai.ops import core

    core.join_curves(s, 0)


def first_sketch(corners, plane="XY"):
    """The step that draws s1 (corners(p): its corners)."""

    def step(p):
        def run(b, _step):
            s = b.body.newObject("Sketcher::SketchObject", "s1")
            b.place_sketch(s, {"plane": plane, "id": "s1"})
            names = []
            for name, curve in Outline(corners(p), p).pieces().items():
                s.addGeometry(curve, False)
                names.append(name)
            _tied(s)
            b.objects["s1"], b.ops["s1"] = s, "sketch"
            b.doc.recompute()
            b.__dict__["names"] = dict(zip(names, hard_ids(s)))

        return {"id": "s1", "op": "sketch", "run": run}

    return step


def hard_ids(s):
    import Sketcher

    return [Sketcher.GeometryFacade(g).Id for g in s.Geometry]


def redraw(corners):
    """s1 changed to what it is for the new values: a side that is still there is dragged, one that is gone
    or of another kind is deleted, a new one drawn."""

    def change(b, p):
        s, names = b.objects["s1"], b.__dict__["names"]
        want = Outline(corners(p), p).pieces()
        for i in reversed(range(len(s.Constraints))):
            s.delConstraint(i)
        for name in list(names):
            index = hard_ids(s).index(names[name])
            new = want.get(name)
            if new is None or type(s.Geometry[index]) is not _kind(new):
                s.delGeometry(index)
                del names[name]
        geos, ids = list(s.Geometry), hard_ids(s)
        for name, id_ in names.items():
            geo, new = geos[ids.index(id_)], want[name]
            if isinstance(geo, P.LineSegment):
                geo.StartPoint, geo.EndPoint = V(-9e3, -9e3, 0), new.EndPoint
                geo.StartPoint = new.StartPoint
            elif isinstance(geo, P.Circle):
                geo.Center, geo.Radius = new.Center, new.Radius
            else:
                new = new.toShape().Curve, new.FirstParameter, new.LastParameter
                geo.Center, geo.Radius = new[0].Center, new[0].Radius
                geo.setParameterRange(new[1], new[2])
        s.Geometry = geos
        for name, curve in want.items():
            if name not in names:
                index = s.addGeometry(curve, False)
                names[name] = hard_ids(s)[index]
        _tied(s)

    return change


def _kind(curve):
    return P.ArcOfCircle if isinstance(curve, P.Arc) else type(curve)


# -- a step put in in the middle -------------------------------------------------------------------
def middle(after, *steps):
    """What a person does with it: the history marker dragged behind the step `after`, the new steps made, the
    marker back to the end. The other way round they are deleted."""

    def change(b, p):
        from fission180 import timeline_ops

        if p["mid"]:
            b.run({"op": "roll", "after": after})
            for one in steps:
                b.run(dict(one))
            b.run({"op": "roll", "end": True})
        else:
            timeline_ops.delete(b.doc, [b.objects[one["id"]].Name for one in steps])
            for one in steps:
                b.objects.pop(one["id"])

    return change


def put_in(all_steps, p, after, *steps):
    """`all_steps` with `steps` behind the one called `after` when p says so."""
    if not p.get("mid"):
        return all_steps
    at = next(i for i, s in enumerate(all_steps) if s["id"] == after)
    return all_steps[: at + 1] + [dict(s) for s in steps] + all_steps[at + 1 :]


class Thing(hard.Part):
    """A part whose first sketch is corners(p) on `plane`, whose steps after it are rest(p, outline).
    `mid`: (the step it goes behind, the steps); `also`: other changes {value: change}."""

    def __init__(self, name, corners, rest, values, edits, plane="XY", mid=None, also=None, turn=("XZ",)):
        draw = first_sketch(corners, plane)

        def steps(p):
            made = [draw(p)] + rest(p, Outline(corners(p), p))
            return put_in(made, p, *mid) if mid else made

        change = {"s1": redraw(corners), "mid": middle(*mid) if mid else None}
        base = dict({"s1": (), "mid": False}, **values)
        named = [(n, v) for n, v in edits] + ([("middle", {"mid": True})] if mid else [])
        super().__init__(name, steps, base, dict(change, **(also or {})), named)
        self.turn, self.corners, self.plane = turn, corners, plane


# -- running it --------------------------------------------------------------------------------------
def fresh(part, p):
    """(the part built from the start for the values p, the steps that are switched off). A step that cannot be
    made, its face is not there any more, is left out."""
    without = []
    while True:
        steps, gone = hard.standing(part, dict(p, off=tuple(p.get("off", ())) + tuple(without)))
        try:
            return hard.build("Fresh", steps), gone - set(without)
        except RuntimeError as exc:
            name = re.match(r"step (\S+) of", str(exc)).group(1)
            if name in ("s1", "e1", "r1", "f1") or len(without) > 4:
                raise
            print("\nhard gone %s: %s" % (part.name, exc), flush=True)
            without.append(name)
            for doc in list(App.listDocuments()):
                if doc.startswith("Fresh"):
                    App.closeDocument(doc)


class Bench(hard.Bench):
    """hard_edits' Bench that finds its steps again by name after an Undo and a Redo. A step that cannot be
    made on the fresh part (its face is not there any more) has to say so on the edited one."""

    def want(self, p):
        key = json.dumps(p, sort_keys=True, default=list)
        if key not in self.fresh:
            b, gone = fresh(self.part, p)
            self.fresh[key] = (hard.look(b), gone)
            hard.shut(b)
        return self.fresh[key]

    def edit(self, p, title):
        super().edit(p, title)
        self.b.__dict__.setdefault("called", {}).update(
            {k: o.Name for k, o in self.b.objects.items() if hard._alive(o)}
        )

    def undo(self, redo=False):
        super().undo(redo)
        for key, name in self.b.__dict__.get("called", {}).items():
            obj = self.b.doc.getObject(name)
            if obj is not None:
                self.b.objects[key] = obj


def flipped(part, count):
    """The first Extrude turned round: every step keeps its volume, none is red; and back again."""
    from fission180 import timeline_ops
    from fission180.extrude import read
    from Fission180Tests.headless.edits_kept_check import edit_extrude

    bench = Bench(part)
    bench.start(dict(part.values))
    b = bench.b
    if b.ops.get("e1") != "extrude":
        bench.close()
        return
    count.parts += 1
    count.edits += 1
    was = hard.look(b)
    distance = read(b.objects["e1"])[1]["distance"]
    for moment, act in (
        ("edited", lambda: edit_extrude("e1", distance=-distance)(b, None)),
        ("undone", lambda: bench.undo()),
        ("redone", lambda: bench.undo(True)),
        ("back", lambda: edit_extrude("e1", distance=distance)(b, None)),
    ):
        since, bad = time.time(), []
        if moment in ("edited", "back"):
            with timeline_ops.joined(b.doc, "flip"):
                act()
                timeline_ops.recompute(b.doc)
        else:
            act()
        now = hard.look(b)
        if moment in ("undone", "back"):
            bad = hard.compare(now, was)
        else:
            before = since_ = None
            for key, had in was["steps"].items():
                has = now["steps"].get(key)
                cuts = had["volume"] and abs(had["volume"] - (before or 0.0)) > 1e-3
                still = has is not None and has["volume"] and abs(has["volume"] - (since_ or 0.0)) > 1e-3
                of = now["steps"].get(b.objects[key].Originals[0].Name, {}) if hasattr(
                    b.objects[key], "Originals") and b.objects[key].Originals else {}  # fmt: skip
                if cuts and has is not None and not still and not has["problem"] and not of.get("problem"):
                    bad.append(("SILENT", key, "it does nothing any more and says nothing"))
                before = had["volume"] or before
                since_ = (has and has["volume"]) or since_
                if has is None or has["problem"] == "error" or has["off"] != had["off"]:
                    bad.append(("LOST", key, has["said"] if has else "gone"))
                elif had["volume"] and abs(has["volume"] - had["volume"]) > 2e-5 * had["volume"]:
                    kind = "LOST" if any(s["problem"] for s in now["steps"].values()) else "SHAPE"
                    bad.append((kind, key, "volume %.3f instead of %.3f" % (has["volume"], had["volume"])))
        hard._say(count, part.name, "flip", moment, bad, since)
        if bad and moment != "edited" and moment != "redone":
            break
    bench.close()


def main():
    from fission180 import doc_epoch, picks, undo_fast
    from Fission180Tests.headless import person_parts

    picks.install()
    doc_epoch.install()  # (as in the program: it tells what a change reached)
    undo_fast.install()
    hard.Bench = Bench
    count, since = hard.Count(), time.time()
    names, edits = hard._list("FISSION180_PERSON"), hard._list("FISSION180_PERSON_EDITS")
    quick = os.environ.get("FISSION180_PERSON_QUICK")
    part, parts = (int(x) for x in os.environ.get("FISSION180_PERSON_PART", "1/1").split("/"))
    chosen = [q for q in person_parts.PARTS if not names or q.name in names]
    if quick:
        chosen = [q for q in chosen if q.name in person_parts.QUICK]
    for one in itertools.islice(chosen, part - 1, None, parts):
        began = time.time()
        try:
            if os.environ.get("FISSION180_PERSON_PLANE"):
                if one.name not in person_parts.TIED:
                    hard.turned(one, count, one.turn)
            elif os.environ.get("FISSION180_PERSON_FLIP"):
                flipped(one, count)
            else:
                hard.there_and_back(one, count, person_parts.QUICK[one.name] if quick else edits, not quick)
        except Exception as exc:
            traceback.print_exc()
            print("\nhard BAD %s TEST: %s" % (one.name, exc), flush=True)
            count.add((one.name, "all"), [("TEST", "", "")])
        for doc in list(App.listDocuments()):
            App.closeDocument(doc)
        print("\nhard time %s %.0f s" % (one.name, time.time() - began), flush=True)
    print("\nhard done parts %d edits %d looks %d %s in %.0f s" % (
        count.parts, count.edits, count.looks,
        " ".join("%s %d" % (k.lower(), count.of(k)) for k in hard.KINDS), time.time() - since),
        flush=True)  # fmt: skip
