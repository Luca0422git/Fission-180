# SPDX-License-Identifier: LGPL-2.1-or-later
"""Whole parts (hard_parts.py) changed again and again at an early step, and what every later
step holds on to afterwards (gaps G-01, G-04; real FreeCAD, no window).

    freecadcmd -c "from Fission180Tests.headless import hard_edits as h; h.main()"
    FISSION180_HARD=bracket,box           only these parts
    FISSION180_HARD_EDITS=wide,no_rounds  only these edits
    FISSION180_HARD_WALK=20:7             a walk of 20 random edits in a row, seed 7, on every part
    FISSION180_HARD_SAY=1                 say every edit, not only what went wrong
    FISSION180_HARD_UNDO=0                without the undo and redo of every edit (quicker)
    FISSION180_HARD_ROLLED=1              the marker dragged to the step that is changed, and back
    FISSION180_HARD_AREAS=1               every Extrude by a click in each area of its sketch
    FISSION180_HARD_QUICK=1               only hard_parts.QUICK, as the tests on GitHub do
    FISSION180_HARD_PART=2/3              the second of every three parts
    FISSION180_HARD_EMPTY=1               only: every sketch wiped once, so its step fails (with_empty)
    FISSION180_HARD_CROSSED=1             only: steps switched on again before what they stand on (crossed)
    FISSION180_HARD_DELETED=1             only: steps deleted instead of switched off (deleted)
    FISSION180_HARD_BETWEEN=7             only: a hole put in between at four places, seed 7 (between)
    FISSION180_HARD_TURNED=1              only: the first sketch put on another origin plane (turned)

A part is `steps(p)`: its steps for the values `p`, each pick worked out from the values. An edit
gives some values another size (or draws an outline anew, switches a step off, drags one to
another place). After each edit the design is compared with the same part built from the start with
the new values, so what is right comes from building the part, not from the code that finds
faces and edges again:

  LOST    a step is red, or says that it lost something, that the fresh part has
  WRONG   a step says nothing, but holds another face or edge than in the fresh part
  SILENT  a step whose face or edge is not in the fresh part any more, and that does not say so
  WORDS   it says so in FreeCAD's words ("Invalid edge link: ?Edge59")
  SHAPE   nothing said and nothing found, but the part has another volume, area or middle

Then the edit is undone (the part must be as it was), redone, and edited back the way a person
does it. Prints "hard BAD <part>/<edit>: ..." and "hard done parts <n> edits <n> lost <n> wrong
<n> silent <n> shape <n>".
"""

import contextlib
import itertools
import json
import os
import random
import re
import shutil
import time
import traceback

import FreeCAD as App

KINDS = ("LOST", "WRONG", "SILENT", "SHAPE", "WORDS", "TEST")
TOL = 2e-4


class Part:
    """`steps(p)`, the values it begins with, `change`: {value's name: how a person changes it:
    f(builder, new values)}, `edits`: [(name, {value: new value})]."""

    def __init__(self, name, steps, values, change, edits):
        self.name, self.steps, self.values = name, steps, values
        self.change, self.edits = change, edits


# -- building ------------------------------------------------------------------------------------
def standing(part, p):
    """The steps of the part for the values p: in the order they are dragged to, without the ones
    switched off and what stands on them ("needs")."""
    steps = [dict(s) for s in part.steps(p)]
    for name, way, other in p.get("moved", ()):
        one = next(s for s in steps if s["id"] == name)
        steps.remove(one)
        at = next(i for i, s in enumerate(steps) if s["id"] == other)
        steps.insert(at + (way == "after"), one)
    gone = set(p.get("off", ()))
    out = []
    for s in steps:
        needs = set(s.pop("needs", ()))
        needs |= {s.get("profile"), s.get("sketch")} | set(s.get("features", ()))
        if s["id"] in gone or needs & (gone | set(p.get("empty", ()))):
            gone.add(s["id"])
            continue
        out.append(s)
    return out, gone


def with_empty(part):
    """[(name, values)]: each sketch a step before the last is made from, wiped. That step fails, and
    the part is what it is without it."""
    found = []
    steps, _gone = standing(part, dict(part.values))
    solid = [s for s in steps if s["op"] not in ("sketch", "sf_curves", "note", "use_body")]
    for step in solid:
        name = step.get("profile") or step.get("sketch")
        if step is solid[0] or not isinstance(name, str) or step.get("operation") == "new_body":
            continue
        found.append(("empty_" + name, {"empty": (name,)}))
    return found


def wipe(b, was, now):
    """The drawings of the sketches in "empty" deleted, or drawn again as they were."""
    kept = b.__dict__.setdefault("wiped", {})
    before, after = was.get("empty", ()), now.get("empty", ())
    for name in after:
        if name not in before:
            s = b.objects[name]
            kept[name] = (list(s.Geometry), list(s.Constraints))
            s.delGeometries(list(range(len(s.Geometry))))
    for name in before:
        if name not in after:
            s = b.objects[name]
            s.Geometry, s.Constraints = kept.pop(name)


def build(name, steps):
    from fission180.ai import ops  # noqa: F401  (every step kind registered)
    from Fission180Tests.golden.builder import Builder

    builder = Builder(App.newDocument(name))
    builder.doc.UndoMode = 1
    for one in steps:
        special = one.get("run")
        try:
            if special is not None:
                special(builder, one)
            else:
                builder.run(_clicked(builder, one))
                _on_its_face(builder, one)
        except Exception as exc:
            App.closeDocument(builder.doc.Name)
            raise RuntimeError("step %s of %s: %s" % (one.get("id"), name, exc))
    return builder


def _clicked(b, step):
    """An Extrude of a whole sketch as an Extrude of each area of it, clicked one by one (AREAS)."""
    if not os.environ.get("FISSION180_HARD_AREAS") or step["op"] != "extrude":
        return step
    sketch = b.objects.get(step.get("profile"))
    if sketch is None or sketch.TypeId != "Sketcher::SketchObject" or "regions" in step:
        return step
    import Part as P

    from fission180 import extrude

    whole = P.makeFace(sketch.Shape.Wires, "Part::FaceMakerBullseye")
    points = []
    for _name, area in extrude.regions(sketch):
        corners, triangles = area.tessellate(0.1)
        a, b_, c = max(
            ([corners[i] for i in t] for t in triangles),
            key=lambda t: (t[1] - t[0]).cross(t[2] - t[0]).Length,
        )
        spot = (a + b_ + c) / 3.0
        if whole.isInside(spot, 1e-6, True):
            spot = sketch.Placement.inverse().multVec(spot)
            points.append([spot.x, spot.y])
    return dict(step, regions=points) if points else step


def shut(b):
    """Close a built part, and the other design it was derived from."""
    App.closeDocument(b.doc.Name)
    there = getattr(b, "there", None)
    if there is not None:
        there.close()
        shutil.rmtree(os.path.dirname(there.path), ignore_errors=True)


def _on_its_face(b, step):
    """A sketch drawn on a face must have got it (without one it stays on the plane)."""
    if step["op"] == "sketch" and "face" in step:
        support = b.objects[step["id"]].AttachmentSupport
        if not any(sub.startswith("Face") for _obj, subs in support for sub in subs):
            raise ValueError("the sketch is not on its face: %s" % (support,))


def switch(b, part, was, now):
    """Steps switched off and on, and dragged, from the values `was` to `now`."""
    off, on = set(was.get("off", ())), set(now.get("off", ()))
    for name in sorted(off - on):
        b.run({"op": "unsuppress", "target": name})
    before, after = list(was.get("moved", ())), list(now.get("moved", ()))
    if before != after:
        order = [s["id"] for s in part.steps(now) if s["id"] in b.objects]
        dragged = {name for name, _way, _other in before}
        for name, _way, _other in before[::-1]:  # (each back to where it was)
            stayed = [o for o in order[: order.index(name)] if o not in dragged]
            b.run({"op": "move", "target": name, "after": stayed[-1]})
            dragged.discard(name)
        for name, way, other in after:
            b.run({"op": "move", "target": name, way: other})
    for name in sorted(on - off):
        b.run({"op": "suppress", "target": name})


# -- looking -------------------------------------------------------------------------------------
def _alive(obj):
    try:
        return obj is not None and bool(obj.Name)
    except Exception:
        return False


def picks_of(obj):
    """[(property, kind, type, centre, size)] of what `obj` picked, or (property, "lost", name)."""
    from fission180 import curves, picks, refind

    found = []
    for prop in picks._link_props(obj):
        for linked, sub in picks._picks(obj, prop):
            short = curves._element(sub)
            if sub.startswith("?") or not curves._exists(linked, short):
                found.append((prop, "lost", short))
                continue
            kind = refind.kind_of(short)
            element = linked.Shape.getElement(short)
            shape, place = refind._shape_part(element, kind), refind._place_part(element, kind)
            c = place.get("c", [])
            found.append((prop, kind, shape.get("t", ""), c, place.get("s", 0.0), linked.Name,
                          _lies(shape, c)))  # fmt: skip
    return found


def _lies(shape, c):
    """The plane, line or circle an element lies on, whatever was cut off it: a sketch on a face
    keeps the step it was drawn on when another is dragged between the two."""
    d = shape.get("d")
    if d is None:
        return c
    n = App.Vector(*d)
    if n.x < -1e-9 or (abs(n.x) < 1e-9 and (n.y < -1e-9 or (abs(n.y) < 1e-9 and n.z < 0))):
        n = n * -1.0 if shape["k"] == "Edge" else n
    at_ = App.Vector(*c)
    along = at_.dot(n)
    if shape["k"] == "Face":
        return [n.x, n.y, n.z, along]
    if "r" in shape:
        return [n.x, n.y, n.z, along, shape["r"]]
    foot = at_ - n * along
    return [n.x, n.y, n.z, foot.x, foot.y, foot.z]


def _plane_of(obj):
    """Where a sketch lies: its normal and how far out its plane is."""
    if obj.TypeId != "Sketcher::SketchObject":
        return None
    n = obj.Placement.Rotation.multVec(App.Vector(0, 0, 1))
    return [n.x, n.y, n.z, obj.Placement.Base.dot(n)]


def _drawn_in(obj):
    """The middles of what a sketch draws itself (sizes to projected edges move it)."""
    if obj.TypeId != "Sketcher::SketchObject":
        return None
    return sorted([round(x, 3) + 0.0 for x in e.CenterOfMass] for e in obj.Shape.Edges)


def look(b):
    """What the design is now, in plain numbers: {"steps": {id: ...}, "bodies": {...}}."""
    from fission180 import bodies as all_bodies
    from fission180 import timeline_ops

    steps = {}
    for key, obj in b.objects.items():
        if not _alive(obj):
            continue
        kind, said = timeline_ops.problem(obj)
        off = timeline_ops.is_suppressed(obj)
        shape = getattr(obj, "Shape", None)
        solid = shape is not None and not shape.isNull() and bool(shape.Solids) and not off
        steps[key] = {
            "problem": kind,
            "said": said,
            "off": off,
            "picks": [] if off else picks_of(obj),
            "volume": shape.Volume if solid else None,
            "plane": None if off else _plane_of(obj),
            "drawn": None if off else _drawn_in(obj),
            "on": [
                k
                for k, o in b.objects.items()
                if _alive(o) and o in obj.OutList and o is not getattr(obj, "BaseFeature", None)
            ],
        }
    bodies = {}
    for body in all_bodies.present_bodies(b.doc):
        if body.Shape.isNull() or not body.Shape.Solids:
            continue
        shape = body.Shape
        c = App.Vector(shape.CenterOfGravity)
        bodies[body.Name] = (shape.Volume, shape.Area, [c.x, c.y, c.z], len(shape.Solids))
    return {"steps": steps, "bodies": bodies}


def _same(a, b, scale):
    if a[1:3] != b[1:3] or len(a[3]) != len(b[3]):
        return False
    if a[0] != b[0] and {a[0], b[0]} != {"Base", "Picks"}:  # (a round made one way or the other)
        return False
    if a[5] != b[5] and len(a[6]) == len(b[6]):
        return all(abs(x - y) <= TOL * scale for x, y in zip(a[6], b[6]))
    near = all(abs(x - y) <= TOL * scale for x, y in zip(a[3], b[3]))
    return near and abs(a[4] - b[4]) <= TOL * max(1.0, abs(b[4]))


def _pick_text(pick):
    if pick[1] == "lost":
        return "lost %s" % pick[2]
    where = ", ".join("%.4g" % (v + 0.0) for v in pick[3])
    return "%s %s at (%s) size %.5g" % (pick[1], pick[2].split("Geom")[-1], where, pick[4])


def _other_picks(got, want):
    """(picks of `got` not in `want`, picks of `want` not in `got`)."""
    scale = max([1.0] + [abs(v) for p in want for v in (p[3] if p[1] != "lost" else ())])
    left, more = list(want), []
    for pick in got:
        hit = next((w for w in left if pick[1] != "lost" and w[1] != "lost" and _same(pick, w, scale)),
                   None)  # fmt: skip
        if hit is None:
            more.append(pick)
        else:
            left.remove(hit)
    return more, left


def _not_plain(said):
    """FreeCAD's own words, or a number only the kernel knows: no help to the person reading."""
    return re.search(
        r"^\W*(Error|Invalid)?\W*$|\b(Face|Edge|Vertex)\d|BRep|TopoShape|xception|Standard_", said
    )


def compare(got, want, off=()):
    """[(kind, step, text)]: what is not as in the fresh part."""
    bad = []
    warned = False
    for key, now in got["steps"].items():
        fresh = want["steps"].get(key)
        if now["problem"] and not (fresh and fresh["problem"]) and _not_plain(now["said"]):
            bad.append(("WORDS", key, "it says: %s" % now["said"][:200]))
        if fresh is None:
            if key in off or now["off"]:
                continue
            if any(got["steps"][k]["problem"] for k in now["on"] if k in got["steps"]):
                warned = True  # (the sketch it is made from says it)
            elif not now["problem"]:
                bad.append(("SILENT", key, "its pick is gone and it says nothing: %s"
                            % "; ".join(_pick_text(p) for p in now["picks"][:3])))  # fmt: skip
            else:
                warned = True
            continue
        if now["off"]:
            bad.append(("LOST", key, "it went off"))
            continue
        more, missing = _other_picks(now["picks"], fresh["picks"])
        said = now["problem"] and not fresh["problem"]
        if now["problem"] == "error" and not fresh["problem"]:
            bad.append(("LOST", key, "red: %s" % now["said"][:150]))
        elif more or missing:
            text = "%s instead of %s" % (
                "; ".join(_pick_text(p) for p in more[:3]) or "nothing",
                "; ".join(_pick_text(p) for p in missing[:3]) or "nothing",
            )
            bad.append(
                (
                    "LOST" if said else "WRONG",
                    key,
                    text + (" (says: %s)" % now["said"][:120] if said else ""),
                )
            )
        elif said:
            warned = True
        elif now["drawn"] is not None and _elsewhere(now["drawn"], fresh["drawn"]):
            bad.append(("WRONG", key, "the sketch draws at %s instead of %s" % (
                now["drawn"][:4], fresh["drawn"][:4])))  # fmt: skip
        elif _other_plane(now["plane"], fresh["plane"]):
            bad.append(("WRONG", key, "the sketch lies at %s instead of %s" % (
                now["plane"], fresh["plane"])))  # fmt: skip
    for key in want["steps"]:
        if key not in got["steps"]:
            bad.append(("LOST", key, "the step is not there"))
    shape = _bodies(got["bodies"], want["bodies"])
    if shape and not warned:  # (a step that lost its face and says so still cuts where it was)
        first = _first_other(got, want)
        if first:
            shape += "; first other step: %s" % first
        bad.append(("SHAPE", "", shape))
    return bad


def _elsewhere(a, b):
    return len(a) != len(b) or any(
        abs(x - y) > 3e-3 for one, two in zip(a, b) for x, y in zip(one, two)
    )


def _other_plane(a, b):
    if a is None or b is None:
        return a is not b
    return any(abs(x - y) > TOL for x, y in zip(a, b))


def _bodies(got, want):
    if len(got) != len(want):
        return "%d bodies, fresh %d" % (len(got), len(want))
    left = list(want.values())
    for one in got.values():
        fit = min(left, key=lambda w: abs(w[0] - one[0]) + App.Vector(*w[2]).distanceToPoint(App.Vector(*one[2])))  # fmt: skip
        left.remove(fit)
        size = max(1.0, abs(fit[1]) ** 0.5)
        if abs(one[0] - fit[0]) > 2e-5 * max(1.0, fit[0]) or abs(one[1] - fit[1]) > 2e-5 * fit[1]:
            return "volume %.3f, fresh %.3f; area %.3f, fresh %.3f" % (
                one[0],
                fit[0],
                one[1],
                fit[1],
            )
        off = App.Vector(*fit[2]).distanceToPoint(App.Vector(*one[2]))
        if off > 1e-4 * size:
            return "its middle is %.4f mm off" % off
        if one[3] != fit[3]:
            return "%d solids, fresh %d" % (one[3], fit[3])
    return ""


def _first_other(got, want):
    for key, fresh in want["steps"].items():
        now = got["steps"].get(key)
        if now is None or (now["volume"] is None) != (fresh["volume"] is None):
            return key
        if fresh["volume"] is not None:
            if abs(now["volume"] - fresh["volume"]) > 2e-5 * max(1.0, fresh["volume"]):
                return "%s (%.3f, fresh %.3f)" % (key, now["volume"], fresh["volume"])
    return ""


# -- editing -------------------------------------------------------------------------------------
class Bench:
    """One part: the design that is edited, and the fresh ones it is compared with."""

    def __init__(self, part):
        self.part = part
        self.fresh = {}
        self.b = None
        self.p = None

    def want(self, p):
        key = json.dumps(p, sort_keys=True, default=list)
        if key not in self.fresh:
            steps, gone = standing(self.part, p)
            b = build("Fresh", steps)
            self.fresh[key] = (look(b), gone)
            shut(b)
        return self.fresh[key]

    def start(self, p):
        self.close()
        steps, _gone = standing(self.part, dict(p, off=(), moved=()))
        self.b, self.p = build("Edited", steps), dict(p, off=(), moved=())
        if p.get("off") or p.get("moved"):
            self.edit(p, "start")

    def close(self):
        if self.b is not None:
            shut(self.b)
            self.b = None

    def edit(self, p, title):
        """The values made `p`, as one undo step."""
        from fission180 import timeline_ops

        b, was = self.b, self.p
        changes = [self.part.change[n] for n in p
                   if n not in ("off", "moved", "empty") and p[n] != was.get(n)]  # fmt: skip
        for f in dict.fromkeys(changes):
            if hasattr(f, "before"):
                f.before(b, p)  # (what is done elsewhere: in another design)
        with timeline_ops.joined(b.doc, title):
            for f in dict.fromkeys(changes):
                with rolled(b, f):
                    f(b, p)
            wipe(b, was, p)
            if changes or p.get("empty") != was.get("empty"):
                timeline_ops.recompute(b.doc)
            switch(b, self.part, was, p)
            if p.get("off") != was.get("off") or p.get("moved") != was.get("moved"):
                timeline_ops.recompute(b.doc)
        self.p = p

    def compare(self, p):
        want, gone = self.want(p)
        got = look(self.b)
        for name in p.get("empty", ()):  # (nothing drawn in it is what was done)
            want["steps"][name]["drawn"] = got["steps"][name]["drawn"]
        return compare(got, want, gone)

    def undo(self, redo=False):
        undo(self.b.doc, redo)


@contextlib.contextmanager
def rolled(b, change):
    """The history marker at the step that is changed meanwhile, and back at the end afterwards, as
    the window does it while a step's dialog is open (ROLLED)."""
    from fission180 import edit_rollback, timeline_core, timeline_ops

    target = getattr(change, "target", None)
    step = b.objects.get(target) if os.environ.get("FISSION180_HARD_ROLLED") else None
    back = step is not None and edit_rollback.roll_to(step)
    yield
    if back:
        (count, note), _now = back
        timeline = timeline_ops.timeline(b.doc, deps=False)
        timeline_ops.set_marker_untracked(
            b.doc, timeline_core.tips_for_count(timeline, count), note
        )


def undo(doc, redo=False):
    """As the window does it (timeline_ui.after_undo)."""
    from fission180 import picks, timeline_ops, undo_fast

    (doc.redo if redo else doc.undo)()
    stale = bool(undo_fast.touched(doc))
    if (stale and not undo_fast.settle_without_rebuild(doc)) or picks.waiting(doc):
        timeline_ops.recompute_kept(doc)
    timeline_ops.remember_references(doc)


class Count:
    def __init__(self):
        self.parts = self.edits = self.looks = 0
        self.bad = {}  # (part, edit) -> {kinds}

    def add(self, where, bad):
        self.looks += 1
        if bad:
            self.bad.setdefault(where, set()).update(kind for kind, _s, _t in bad)

    def of(self, kind):
        return sum(kind in kinds for kinds in self.bad.values())


SAY = [os.environ.get("FISSION180_HARD_SAY", "") == "1"]


def _say(count, part, edit, moment, bad, since):
    count.add((part, edit), bad)
    if bad:
        for kind, step, text in bad:
            print(
                "\nhard BAD %s/%s %s %s %s: %s" % (part, edit, moment, kind, step, text), flush=True
            )
    elif SAY[0]:
        print("\nhard ok %s/%s %s %.1f s" % (part, edit, moment, time.time() - since), flush=True)


def there_and_back(part, count, only=(), undo=True):
    """Every edit of the part by itself: made, undone, redone, and made back."""
    bench = Bench(part)
    base = dict(part.values)
    try:
        bench.start(base)
        _say(count, part.name, "built", "built", bench.compare(base), time.time())
    except Exception as exc:
        print("\nhard BAD %s TEST: %s" % (part.name, exc), flush=True)
        count.add((part.name, "built"), [("TEST", "", "")])
        bench.close()
        return
    count.parts += 1
    print("\nhard part %s" % part.name, flush=True)
    for name, values in part.edits:
        if only and name not in only:
            continue
        count.edits += 1
        p, since = dict(base, **values), time.time()
        ok = True
        try:
            bench.want(p)
        except Exception as exc:
            print("\nhard BAD %s/%s TEST: %s" % (part.name, name, exc), flush=True)
            count.add((part.name, name), [("TEST", "", "")])
            continue
        try:
            for moment, values_then, act in (
                ("edited", p, lambda: bench.edit(p, name)),
                ("undone", base, bench.undo),
                ("redone", p, lambda: bench.undo(True)),
                ("back", base, lambda: bench.edit(base, name + " back")),
            ):
                if not undo and moment in ("undone", "redone"):
                    continue
                since = time.time()
                act()
                bench.p = values_then
                bad = bench.compare(values_then)
                _say(count, part.name, name, moment, bad, since)
                if bad:
                    ok = False
                    if moment != "edited":
                        break
        except Exception as exc:
            traceback.print_exc()
            _say(count, part.name, name, "edit", [("LOST", "", "%s: %s" % (type(exc).__name__, exc))], since)  # fmt: skip
            ok = False
        if not ok:
            bench.start(base)  # (what went wrong is not carried into the next edit)
    bench.close()


def crossed(part, count, only=()):
    """Each step switched off after the steps that stand on it, one by one, and those switched on again
    first, while what they stand on is not there: they may only be red then, and all is as it was
    once it is back."""
    from fission180 import timeline_ops

    bench = Bench(part)
    base = dict(part.values)
    bench.start(base)
    count.parts += 1
    print("\nhard part %s" % part.name, flush=True)
    for step in [s["id"] for s in standing(part, base)[0]][1:]:
        if only and step not in only:
            continue
        since, doc = time.time(), bench.b.doc
        name = getattr(bench.b.objects.get(step), "Name", None)
        if name is None or not timeline_ops.can_suppress(doc.getObject(name)):
            continue
        try:
            with_it = timeline_ops.suppress(doc, [name])
            timeline_ops.unsuppress(doc, [name])
            order = [obj.Name for obj, _body in timeline_ops.steps(doc) if obj.Name in with_it]
            order = [n for n in order if timeline_ops.can_suppress(doc.getObject(n))][:5]
            if not order:
                continue
            count.edits += 1
            for n in order[::-1] + [name]:
                timeline_ops.suppress(doc, [n])
            for n in order + [name]:
                timeline_ops.unsuppress(doc, [n])
            bad = bench.compare(base)
        except Exception as exc:
            traceback.print_exc()
            bad = [("LOST", "", "%s: %s" % (type(exc).__name__, exc))]
        _say(count, part.name, "crossed " + step, "back", bad, since)
        if bad:
            bench.start(base)
    bench.close()


def deleted(part, count, only=()):
    """The steps an edit switches off are deleted instead; what stood on them has to say so, and is
    deleted then too; and all of that is undone."""
    from fission180 import timeline_ops

    bench = Bench(part)
    base = dict(part.values)
    bench.start(base)
    count.parts += 1
    print("\nhard part %s" % part.name, flush=True)
    for name, values in part.edits:
        if set(values) != {"off"} or (only and name not in only):
            continue
        since, p = time.time(), dict(base, **values)
        try:
            want, gone = bench.want(p)
            count.edits += 1
            names = {k: o.Name for k, o in bench.b.objects.items() if _alive(o)}
            doc = bench.b.doc
            timeline_ops.delete(doc, [names[n] for n in values["off"]])
            rest = [names[n] for n in gone if n in names and doc.getObject(names[n]) is not None]
            bad = []
            if rest:
                # (an edge that was there before the deleted step too is kept: that is no fault)
                bad = [x for x in compare(look(bench.b), want, values["off"])
                       if x[0] == "WORDS" or (x[0] == "SILENT" and "lost " in x[2])]  # fmt: skip
                timeline_ops.delete(doc, rest)
            bad += bench.compare(p)
            _say(count, part.name, "deleted " + name, "edited", bad, since)
            if not bad:
                since, bench.p = time.time(), base
                for _one in range(2 if rest else 1):
                    bench.undo()
                bench.b.objects = {k: bench.b.doc.getObject(n) for k, n in names.items()}
                bad = bench.compare(base)
                _say(count, part.name, "deleted " + name, "undone", bad, since)
        except Exception as exc:
            traceback.print_exc()
            bad = [("LOST", "", "%s: %s" % (type(exc).__name__, exc))]
            _say(count, part.name, "deleted " + name, "edit", bad, since)
        if bad:
            bench.start(base)
    bench.close()


def _hole_for(b, rnd):
    """(x, y, radius, lowest, highest) of a small hole straight down through the part as it is, well
    inside a flat face that looks up; None when there is no such face."""
    shape = b.doc.getObject(b.body.Name).Shape
    box = shape.BoundBox
    tops = [f for f in shape.Faces if f.Surface.TypeId == "Part::GeomPlane"
            and f.normalAt(0, 0).z > 0.999 and f.Area > 30.0]  # fmt: skip
    if not tops:
        return None
    r = 0.004 * box.DiagonalLength
    points, triangles = rnd.choice(tops).tessellate(0.5)
    rnd.shuffle(triangles)
    for t in triangles:
        a, b_, c = (points[i] for i in t)
        rim = (b_ - a).Length + (c - b_).Length + (a - c).Length
        if (b_ - a).cross(c - a).Length / rim > r + 0.4:  # (the circle that fits in it)
            spot = (a * (b_ - c).Length + b_ * (c - a).Length + c * (a - b_).Length) / rim
            return spot.x, spot.y, r, box.ZMin - 5.0, box.ZMax + 5.0
    return None


def between(part, count, seed, places=4):
    """The history marker dragged back, a small hole put in there right through the part, and the
    marker back to the end: it is the part built with that hole in its place. And undone again."""
    from fission180 import timeline_ops
    from Fission180Tests.headless.edits_kept_check import disc, extrude, sketch

    rnd = random.Random("%s %s" % (part.name, seed))
    base = dict(part.values)
    steps, _gone = standing(part, base)
    solid = [
        i for i, s in enumerate(steps) if s["op"] not in ("sketch", "sf_curves", "note", "use_body")
    ]
    if any(
        s["op"] == "use_body" or s.get("operation") == "new_body" for s in steps[solid[0] + 1 :]
    ):
        return  # (more bodies: which one the hole is for is another matter)
    count.parts += 1
    print("\nhard part %s" % part.name, flush=True)
    b = build("Before", steps)
    before = look(b)
    shut(b)
    for at in sorted(rnd.sample(solid[:-1], min(places, len(solid) - 1))):
        since, after = time.time(), steps[at]["id"]
        b = build("Early", steps[: at + 1])
        hole = _hole_for(b, rnd)
        shut(b)
        if hole is None:
            continue
        x, y, r, low, high = hole
        more = [
            sketch("hs", "XY", [disc("hh", x, y, r)], low),
            extrude("he", "hs", high - low, "cut"),
        ]
        try:
            b = build("Fresh", steps[: at + 1] + more + steps[at + 1 :])
        except Exception:
            continue  # (it goes through an edge another step picks: nobody's fault)
        want = look(b)
        shut(b)
        count.edits += 1
        b, way = build("Edited", steps), "edited"
        try:
            names, done = {k: o.Name for k, o in b.objects.items() if _alive(o)}, b.doc.UndoCount
            b.run({"op": "roll", "after": after})
            for one in more:
                with timeline_ops.joined(b.doc, one["op"]):  # (each its own undo step)
                    b.run(one)
            b.run({"op": "roll", "end": True})
            bad = compare(look(b), want)
            _say(count, part.name, "a hole after " + after, way, bad, since)
            since, way = time.time(), "undone"
            for _one in range(b.doc.UndoCount - done):
                undo(b.doc)
            b.objects = {k: b.doc.getObject(n) for k, n in names.items()}
            bad = compare(look(b), before)
        except Exception as exc:
            traceback.print_exc()
            bad = [("LOST", "", "%s: %s" % (type(exc).__name__, exc))]
        _say(count, part.name, "a hole after " + after, way, bad, since)
        shut(b)


def _measures(b):
    """What does not change when a part is turned as a whole: of each step the volume, of each body the
    volume, the area, the number of faces and the three main moments of inertia; and what is said. Also
    where the sketches draw, for when it is back."""
    from fission180 import bodies as all_bodies
    from fission180 import timeline_ops

    steps, whole, drawn = {}, {}, {}
    for key, obj in b.objects.items():
        if _alive(obj):
            drawn[key] = _drawn_in(obj) or []
            shape = getattr(obj, "Shape", None)
            solid = shape is not None and not shape.isNull() and shape.Solids
            steps[key] = (timeline_ops.problem(obj), shape.Volume if solid else 0.0)
    for body in all_bodies.present_bodies(b.doc):
        solids = body.Shape.Solids if not body.Shape.isNull() else ()
        if solids:
            moments = [sum(ms) for ms in zip(*(s.PrincipalProperties["Moments"] for s in solids))]
            whole[body.Name] = [body.Shape.Volume, body.Shape.Area, float(len(body.Shape.Faces))]
            whole[body.Name] += sorted(moments)
    return steps, whole, drawn


def turned(part, count, planes):
    """The first sketch put on another origin plane (Redefine Sketch Plane): the part turns as a whole,
    and is the same part. Nothing is built fresh here: what has to stay equal needs no other part.
    """
    from fission180 import sketch_plane

    def differs(was, now, back):
        bad = [
            ("WRONG", key, "the sketch draws at %s instead of %s" % (now[2].get(key), place))
            for key, place in was[2].items()
            if back and _elsewhere(now[2].get(key, []), place)
        ]
        for key, (said, volume) in was[0].items():
            says, there = now[0].get(key, (("", "gone"), 0.0))
            if says != said:
                bad.append(("LOST", key, "%s: %s" % says))
            elif abs(there - volume) > 2e-6 * abs(volume) and not any(
                k == "SHAPE" for k, _s, _t in bad
            ):
                bad.append(("SHAPE", key, "volume %.3f instead of %.3f" % (there, volume)))
        for name, numbers in was[1].items():
            new = now[1].get(name)
            if new is None or any(abs(x - y) > 2e-5 * abs(x) for x, y in zip(numbers, new)):
                bad.append(("SHAPE", "", "%s: %s instead of %s" % (name, new, numbers)))
        return bad

    count.parts += 1
    print("\nhard part %s" % part.name, flush=True)
    bench = Bench(part)
    for plane in planes:
        bench.start(dict(part.values))
        count.edits += 1
        b = bench.b
        first = next(o for o in b.objects.values() if o.TypeId == "Sketcher::SketchObject")
        home, was = first.AttachmentSupport[0][0], _measures(b)
        origin = next(o for o in home.InList if o.TypeId == "App::Origin")
        other = next(o for o in origin.OutList if getattr(o, "Role", "") == plane + "_Plane")
        for moment, act in (
            ("edited", lambda: sketch_plane.redefine(first, (other, ""))),
            ("undone", lambda: undo(b.doc)),
            ("redone", lambda: undo(b.doc, True)),
            ("back", lambda: sketch_plane.redefine(first, (home, ""))),
        ):
            since = time.time()
            try:
                act()
                bad = differs(was, _measures(b), moment in ("undone", "back"))
            except Exception as exc:
                traceback.print_exc()
                bad = [("LOST", "", "%s: %s" % (type(exc).__name__, exc))]
            _say(count, part.name, "on " + plane, moment, bad, since)
            if bad:
                break
    bench.close()


def walk(part, count, length, seed):
    """`length` random edits on top of each other, now and then undone, or saved and reopened."""
    rnd = random.Random("%s %s" % (part.name, seed))
    bench = Bench(part)
    p = dict(part.values)
    try:
        bench.start(p)
    except Exception as exc:
        print("\nhard BAD %s TEST: %s" % (part.name, exc), flush=True)
        count.add((part.name, "built"), [("TEST", "", "")])
        bench.close()
        return
    count.parts += 1
    for k in range(length):
        name, values = rnd.choice(part.edits)
        if all(p.get(n) == v for n, v in values.items()):
            values = {n: part.values.get(n, ()) for n in values}  # (it is so already: back)
            name += " back"
        new = dict(p, **values)
        where = "walk %s:%d %s" % (seed, k, name)
        try:
            bench.want(new)
        except Exception:
            continue  # (these values do not go together: nobody's fault)
        count.edits += 1
        since, was = time.time(), p
        try:
            if rnd.random() < 0.15:
                bench.b.run({"op": "reopen"})
                where += " (reopened)"
            bench.edit(new, name)
            p = new
            bad = bench.compare(p)
            _say(count, part.name, where, "edited", bad, since)
            if not bad and rnd.random() < 0.3:
                bench.undo()
                bench.p = was
                bad = bench.compare(was)
                _say(count, part.name, where, "undone", bad, since)
                if not bad:
                    bench.undo(True)
                    bench.p = p
                    bad = bench.compare(p)
                    _say(count, part.name, where, "redone", bad, since)
        except Exception as exc:
            traceback.print_exc()
            bad = [("LOST", "", "%s: %s" % (type(exc).__name__, exc))]
            _say(count, part.name, where, "edit", bad, since)
        if bad:
            print("\nhard at %s: %s" % (part.name, json.dumps(was, default=list)), flush=True)
            p = dict(part.values)
            bench.start(p)
    bench.close()


def _list(name):
    return [n for n in os.environ.get(name, "").split(",") if n]


def main():
    from Fission180Tests.headless import hard_parts, hard_parts_more
    from fission180 import doc_epoch, picks, undo_fast

    picks.install()
    doc_epoch.install()  # (as in the program: it tells what a change reached)
    undo_fast.install()  # (as in the window: an Undo that FreeCAD did right builds nothing again)
    quick = {**hard_parts.QUICK, **hard_parts_more.QUICK}
    count, since = Count(), time.time()
    names, edits = _list("FISSION180_HARD"), _list("FISSION180_HARD_EDITS")
    walks = os.environ.get("FISSION180_HARD_WALK", "")
    part, parts = (int(x) for x in os.environ.get("FISSION180_HARD_PART", "1/1").split("/"))
    chosen = [q for q in hard_parts.PARTS + hard_parts_more.PARTS if not names or q.name in names]
    for one in itertools.islice(chosen, part - 1, None, parts):
        began = time.time()
        if os.environ.get("FISSION180_HARD_QUICK"):
            edits = quick[one.name]
        if os.environ.get("FISSION180_HARD_EMPTY"):
            one.edits = with_empty(one)
        elif any(name.startswith("empty_") for name in edits):
            one.edits = list(one.edits) + with_empty(one)
        if os.environ.get("FISSION180_HARD_CROSSED"):
            crossed(one, count, edits)
        elif os.environ.get("FISSION180_HARD_DELETED"):
            deleted(one, count, edits)
        elif os.environ.get("FISSION180_HARD_BETWEEN"):
            between(one, count, os.environ["FISSION180_HARD_BETWEEN"])
        elif os.environ.get("FISSION180_HARD_TURNED"):
            if one.name in hard_parts_more.TURNED:
                turned(one, count, hard_parts_more.TURNED[one.name])
        elif walks:
            length, _colon, seeds = walks.partition(":")
            for seed in (seeds or "1").split("+"):
                walk(one, count, int(length), int(seed))
        else:
            there_and_back(one, count, edits, os.environ.get("FISSION180_HARD_UNDO", "1") == "1")
        for doc in list(App.listDocuments()):
            App.closeDocument(doc)
        print("\nhard time %s %.0f s" % (one.name, time.time() - began), flush=True)
    print("\nhard done parts %d edits %d looks %d %s in %.0f s" % (
        count.parts, count.edits, count.looks,
        " ".join("%s %d" % (k.lower(), count.of(k)) for k in KINDS), time.time() - since),
        flush=True)  # fmt: skip
    print(
        "\nhard undone without building %(skipped)d, built again %(rebuilt)d" % undo_fast.stats,
        flush=True,
    )
