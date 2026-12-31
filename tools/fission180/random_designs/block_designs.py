# SPDX-License-Identifier: LGPL-2.1-or-later
"""Random designs: a block with steps that pick its edges and faces, made and changed by chance (README.md).

What all the scripts of this folder share: build() makes a design, value() and near() draw its numbers, put() changes
them, state() says where every pick is and what the part is, wrong() which pick is on another edge than the one it was
put on, compare() holds two designs against each other and leave() ends the program with 1 when there was a fault.

The block is a step without element names (picks_renumbered_check.Block), as an imported part or a step in Python is:
the numbers of its edges and faces change with its outline, which is what picks have to survive.

Settings, all from the environment (run.sh sets the first three): SEED, DESIGNS, ONLY (numbers of cases, "3,17"),
OWN_PATTERN=1 (Fission 180's own pattern in place of FreeCAD's), REDRAWN=1 or 0 (the hole's circle is drawn anew, or
moved as a drag does), TELL=1 (every step of both designs at each difference), FAULT=1 (nobody looks after the picks:
the run has to find faults)."""

import collections
import json
import os
import random
import sys
import time
import traceback

import FreeCAD as App
import Part

from fission180.ai import headless

headless.HeadlessHost()

from fission180 import edit_rollback, picks, preview, timeline_ops, undo_fast  # noqa: E402
from Fission180Tests.headless import patterns_construct_hunt_check as patterns  # noqa: E402
from Fission180Tests.headless import picks_renumbered_check as renumbered  # noqa: E402

V = App.Vector
UP = V(0, 0, 1)
SEED = int(os.environ.get("SEED") or 1)
DESIGNS = int(os.environ.get("DESIGNS") or 40)
ONLY = [int(number) for number in (os.environ.get("ONLY") or "").split(",") if number.strip()]
OWN_PATTERN = bool(os.environ.get("OWN_PATTERN"))
TELL = bool(os.environ.get("TELL"))
FAULT = bool(os.environ.get("FAULT"))
KINDS = ["pattern", "chamfer", "rim", "fillet", "sketch", "inner", "outer", "attach", "bad"]
CORNERS = {  # the outline of the block: each has its edges and faces under other numbers
    "full": [V(0, 0, 0), V(60, 0, 0), V(60, 30, 0), V(0, 30, 0)],
    "cut": [V(0, 5, 0), V(5, 0, 0), V(60, 0, 0), V(60, 30, 0), V(0, 30, 0)],
    "two": [V(0, 5, 0), V(5, 0, 0), V(55, 0, 0), V(60, 5, 0), V(60, 30, 0), V(0, 30, 0)],
    "far": [V(0, 0, 0), V(60, 0, 0), V(60, 25, 0), V(55, 30, 0), V(0, 30, 0)],
}

rnd = random.Random()  # (each_case seeds it)
redrawn = [True]  # is the hole's circle drawn anew when it moves? (a script sets its own way; REDRAWN goes before)
pattern_name = ["Pattern"]
checks = []  # what a script looks at besides, in every compare(): called with (label, a, b, info)


# -- what a run says ---------------------------------------------------------------------------------
class Tally:
    compared = 0
    faults = 0
    seen = collections.Counter()  # what came up how often; a fault is in it too
    began = time.time()


def say(*words):
    """(On a line of its own: FreeCAD's progress goes on without one.)"""
    text = " ".join(str(word) for word in words)
    print("\n" + "\n".join("[random designs] " + line for line in text.split("\n")), flush=True)


def note(what):
    Tally.seen[what] += 1


def fault(what, *words):
    Tally.faults += 1
    note(what)
    say("FAULT", what, *words)


def keeper_left():
    """What the observer of the picks still has noted. Nothing may be, once all designs are closed."""
    keeper = picks._keeper["observer"]
    names = "_numbered _since _renamed _pending _patterned _whole _before _were_lost _aside _going_back".split()
    kept = {name: getattr(keeper, name) for name in names}
    kept.update(
        ("stopped." + name, getattr(keeper._stopped, name)) for name in ("waiting", "_at", "_before", "_last")
    )
    return {name: value for name, value in kept.items() if value}


def leave(work):
    """Runs `work` and ends the program: 0 no fault, 1 a fault was found, 2 the run itself is no good."""
    code = 2
    try:
        if FAULT:
            App.removeDocumentObserver(picks._keeper["observer"])
        only = "only %s" % ONLY if ONLY else ""
        say("seed", SEED, "designs", DESIGNS, only, "module", os.path.dirname(picks.__file__))
        work()
        left = keeper_left()
        if left:
            fault("left over", left)
        code = 1 if Tally.faults else 0 if Tally.compared else 2
        words = Tally.compared, Tally.faults, time.time() - Tally.began, dict(Tally.seen)
        say("end: %d compared, %d faults, %.0f s, seen %s" % words)
    except BaseException:
        say("the run broke off:", traceback.format_exc())
    sys.stdout.flush()
    os._exit(code)  # (FreeCAD may fall over in its own clean-up)


# -- the numbers of a design -------------------------------------------------------------------------
def value():
    return {
        "corners": rnd.choice(list(CORNERS)),
        "depth": rnd.choice([3, 5, 10]),  # 10 goes through
        "x": rnd.choice([8, 10, 3]),  # at 3 the hole breaks through the side
        "count": rnd.choice([2, 3, 4]),
        "high": rnd.choice([12, 15, 18]),
    }


def near(old):
    """One to three of the numbers drawn again."""
    new = dict(old)
    for key in rnd.sample(list(new), rnd.choice([1, 1, 2, 3])):
        new[key] = value()[key]
    return new


def some(kinds, share):
    return [kind for kind in kinds if rnd.random() < share]


def a_step(kinds):
    """The step whose dialog is opened."""
    steps = ["Pocket", "Pad"] + ["Pattern"] * ("pattern" in kinds) + ["Chamfer"] * ("chamfer" in kinds)
    return rnd.choice(steps)


def real(step):
    """The name in the document of a step called "Pattern" here."""
    return pattern_name[0] if step == "Pattern" else step


# -- the design --------------------------------------------------------------------------------------
def nearest(kind, shapes, point):
    if not shapes:
        raise ValueError("a step before a pick came to nothing")
    vertex = Part.Vertex(point)
    return "%s%d" % (kind, min(range(len(shapes)), key=lambda i: shapes[i].distToShape(vertex)[0]) + 1)


def edge(shape, point):
    return nearest("Edge", shape.Edges, point)


def face(shape, point):
    return nearest("Face", shape.Faces, point)


def circle(x, y, radius):
    return Part.Circle(V(x, y, 0), UP, radius)


def build(kinds, start, name):
    """A new document `name` with a design of these `kinds` of steps and the numbers `start`."""
    doc = App.newDocument(name)
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    side, back = V(60, 15, 5), V(0, 15, 5)  # places on two sides of the block

    def step(kind, called, into=body, **values):
        obj = into.newObject("PartDesign::" + kind, called)
        for prop, content in values.items():
            setattr(obj, prop, content)
        doc.recompute()
        return obj

    block = body.newObject("PartDesign::FeaturePython", "Block")
    renumbered.Block(block)
    block.Corners = CORNERS[start["corners"]]
    body.Tip = block
    doc.recompute()
    hole = body.newObject("Sketcher::SketchObject", "Hole")
    hole.Geometry = [circle(start["x"], 9, 3)]
    pocket = step("Pocket", "Pocket", Profile=hole, Length=start["depth"], Reversed=True)
    if "pattern" in kinds and OWN_PATTERN:
        pattern_name[0] = patterns._linear(body, pocket, quantity=start["count"], distance=15.0).Name
        doc.recompute()
    elif "pattern" in kinds:
        pattern = body.newObject("PartDesign::LinearPattern", "Pattern")
        pattern.Originals, pattern.Direction = [pocket], (hole, ["H_Axis"])
        pattern.Length, pattern.Occurrences = 45, start["count"]
        body.Tip = pattern
        doc.recompute()
    ring = body.newObject("Sketcher::SketchObject", "Ring")
    ring.Geometry = [circle(33, 20, 4)]
    last = step("Pad", "Pad", Profile=ring, Length=start["high"])
    if "chamfer" in kinds:  # on a straight edge of the block
        last = step("Chamfer", "Chamfer", Base=(last, [edge(last.Shape, V(30, 30, 10))]), Size=2)
    if "rim" in kinds:  # on the rim of the (last) hole
        far = 0
        if "pattern" in kinds:
            far = 15 * (start["count"] - 1) if OWN_PATTERN else 45.0 / (start["count"] - 1)
        last = step("Chamfer", "Rim", Base=(last, [edge(last.Shape, V(start["x"] + far, 6, 0))]), Size=0.5)
    if "fillet" in kinds:  # on an upright corner
        last = step("Fillet", "Fillet", Base=(last, [edge(last.Shape, V(60, 0, 5))]), Radius=3)
    if "sketch" in kinds:  # on a side, and a pad from it
        sketch = body.newObject("Sketcher::SketchObject", "Side")
        sketch.AttachmentSupport, sketch.MapMode = [(last, face(last.Shape, side))], "FlatFace"
        doc.recompute()
        there = sketch.Placement.inverse().multVec(side)
        sketch.Geometry = [Part.Circle(there, UP, 2)]
        last = step("Pad", "Peg", Profile=sketch, Length=6)
    other = doc.addObject("PartDesign::Body", "Other")  # a second body that picks on the first
    if "inner" in kinds:
        other.newObject("PartDesign::SubShapeBinder", "Inner").Support = [(doc.Pad, (face(doc.Pad.Shape, side),))]
    if "outer" in kinds:
        other.newObject("PartDesign::SubShapeBinder", "Outer").Support = [(body, (face(body.Shape, back),))]
    if "attach" in kinds:
        sketch = other.newObject("Sketcher::SketchObject", "Attach")
        sketch.AttachmentSupport, sketch.MapMode = [(body, face(body.Shape, back))], "FlatFace"
        if "far" in kinds:  # with a pad and a chamfer of its own
            doc.recompute()
            sketch.Geometry = [Part.Circle(sketch.Placement.inverse().multVec(back), UP, 2)]
            pad = step("Pad", "Far", into=other, Profile=sketch, Length=6)
            step("Chamfer", "FarRim", into=other, Base=(pad, [edge(pad.Shape, V(-6, 17, 5))]), Size=0.5)
    doc.recompute()
    if "bad" in kinds:  # one step in error, by a size that is too big
        named = [kind.capitalize() for kind in kinds]
        blend = next((doc.getObject(name) for name in ("Rim", "Chamfer", "Fillet") if name in named), None)
        if blend is not None:
            doc.recompute()
            setattr(blend, "Radius" if blend.Name == "Fillet" else "Size", 45)
            timeline_ops.recompute(doc)
    return doc


def made(kinds, start, name):
    """build(), or None for a start that is no good itself: nothing can be said of what comes after it."""
    try:
        doc = build(kinds, start, name)
    except Exception as exc:
        note("no such design: %s" % exc)  # (a place for a pick is gone, say)
        close_all()
        return None
    if wrong(doc) or "bad" not in kinds and any("Invalid" in obj.State for obj in doc.Objects):
        note("start in error")
        close_all()
        return None
    return doc


def close_all():
    for name in list(App.listDocuments()):
        App.closeDocument(name)


def put(doc, new):
    """The numbers `new` in the design, only where they are others. Nothing is computed yet."""
    corners, pocket, pad = CORNERS[new["corners"]], doc.getObject("Pocket"), doc.getObject("Pad")
    hole, pattern = doc.getObject("Hole"), doc.getObject(pattern_name[0])
    if [tuple(point) for point in doc.Block.Corners] != [tuple(point) for point in corners]:
        doc.Block.Corners = corners
    if pocket is not None and pocket.Length.Value != new["depth"]:
        pocket.Length = new["depth"]
    if hole is not None and abs(hole.Geometry[0].Center.x - new["x"]) > 1e-9:
        if os.environ.get("REDRAWN", "1" if redrawn[0] else "0") == "1":
            hole.Geometry = [circle(new["x"], 9, 3)]
        elif hasattr(hole, "moveGeometry"):
            hole.moveGeometry(0, 3, V(new["x"], 9, 0), False)
        else:
            hole.movePoint(0, 3, V(new["x"], 9, 0), False)
    if pattern is not None and OWN_PATTERN and pattern.Originals:
        row = patterns._row(doc, pattern, "Quantity")
        if new["count"] != int(round(float(row["value"]))):
            patterns.parameters.set_model(doc, row, str(new["count"]))
    elif pattern is not None and not OWN_PATTERN and pattern.Occurrences != new["count"]:
        pattern.Occurrences = new["count"]
    if pad is not None and pad.Length.Value != new["high"]:
        pad.Length = new["high"]


def go(doc, new):
    """The change in one go, which everything else is held against."""
    doc.openTransaction("Go")
    put(doc, new)
    timeline_ops.recompute(doc)
    doc.commitTransaction()


# -- what became of it -------------------------------------------------------------------------------
PLACES = [  # what is picked where: step, property, axis, the place on it
    ("Side", "AttachmentSupport", 0, 60),
    ("Inner", "Support", 0, 60),
    ("Outer", "Support", 0, 0),
    ("Attach", "AttachmentSupport", 0, 0),
    ("Chamfer", "Base", 1, 30),
    ("Fillet", "Base", 0, 60),
]


def wrong(doc):
    """The picks that are on another edge or face than the one they were made on, told by their place alone."""
    out = []
    for name, prop, axis, at in PLACES:
        obj = doc.getObject(name)
        if obj is None or picks._off(obj):
            continue  # (suppressed: its number is old, what it remembers is not)
        content = getattr(obj, prop)
        source, subs = content[0] if isinstance(content, list) else content
        sub = subs[0] if isinstance(subs, (list, tuple)) else subs
        if sub == "":
            out.append((name, "emptied"))
        elif not sub.startswith("?"):  # (lost, and in error: that is no wrong one)
            try:
                middle = source.Shape.getElement(sub).CenterOfMass
            except Exception:
                out.append((name, "gone"))
                continue
            off = abs(middle[axis] - at)
            if off > 1e-3 and not (name == "Fillet" and off < 6):
                out.append((name, sub, tuple(round(number, 2) for number in middle)))
    return out


def _picking(obj):
    """The property that holds the picks of a step, if it is one that picks."""
    if obj.TypeId in ("PartDesign::Chamfer", "PartDesign::Fillet"):
        return "Base"
    if obj.TypeId.endswith("ShapeBinder"):
        return "Support"
    return "AttachmentSupport" if obj.Name in ("Side", "Attach") else None


def state(doc):
    """{step: (in error?, the places of its picks, are they what it remembers?)}, and the part's volume and faces."""
    out = {}
    for obj in doc.Objects:
        prop = _picking(obj)
        if prop is None:
            continue
        content, places = getattr(obj, prop), []
        for source, subs in content if isinstance(content, list) else [content]:
            for sub in subs:
                if sub[:1] == "?":
                    places.append("lost")
                    continue
                try:
                    middle = source.Shape.getElement(sub).CenterOfMass
                    places.append(tuple(round(number, 3) for number in middle))
                except Exception:
                    places.append("gone")
        red, memory = "Invalid" in obj.State, "remembered"
        remembered = json.loads(getattr(obj, picks.PICKS, "") or "{}").get(prop) or []
        if [row[1] for row in remembered] != [sub for _source, sub in picks._picks(obj, prop)]:
            memory = "red" if red or places[:1] == ["lost"] else "other names"
        out[obj.Name] = red, places, memory
    shape = doc.Body.Shape
    out["body"] = round(shape.Volume, 3), len(shape.Faces)
    return out


def steps_of(doc):
    """One line for each step of the design: its state, its volume, where its picks are."""
    lines = []
    for obj in doc.Objects:
        if not hasattr(obj, "Shape") or obj.TypeId.startswith("App::"):
            continue
        prop, places = _picking(obj), []
        for source, sub in picks._picks(obj, prop) if prop and getattr(obj, prop) else []:
            try:
                middle = source.Shape.getElement(sub.lstrip("?")).CenterOfMass
                places.append((source.Name, sub, [round(number, 1) for number in middle]))
            except Exception:
                places.append((source.Name, sub, "none"))
        error = repr(obj.getStatusString())[:90] if "Invalid" in obj.State else ""
        volume = "no shape" if obj.Shape.isNull() else round(obj.Shape.Volume, 1)
        lines.append(" ".join(map(str, ("   ", obj.Name, "off" if picks._off(obj) else "", volume, error, places))))
    return "\n".join(["  %s:" % doc.Name] + lines)


def _told(one, two):
    """Do the designs say themselves that something is not right? (The first counts: it is the one on trial.)"""
    steps = [name for name in one if name != "body"]
    others = [name for name, _one, _two in _apart(one, two) if name != "body"]

    def red(*designs):
        """Every step that differs is in error; where only the part does, any step."""
        found = [any(name in design and design[name][0] for design in designs) for name in others or steps]
        return all(found) if others else any(found)

    return "in error" if red(one) else "in error in the second only" if red(one, two) else "without a word"


def _apart(now, other):
    return [(key, now.get(key), other.get(key)) for key in {**now, **other} if now.get(key) != other.get(key)]


def compare(label, a, b, info, end=None, kinds=None):
    """`a` came to its numbers on the way that is tried, `b` in one go. `info` is the case. With `end` (the numbers) and
    `kinds` a third design is built with them from the start, to say which of the two is off."""
    Tally.compared += 1
    for doc, way in ((b, "in one go"), (a, "on the way tried")):
        off = wrong(doc)
        if off:
            fault("wrong edge", way, label, info, "\n  ", off)
    one, two = state(a), state(b)
    if one != two:
        fault("apart %s: %s" % (_told(one, two), label), info, "\n  ", _apart(one, two))
        if end is not None:
            _fresh(one, two, end, kinds)
        if TELL:
            say(steps_of(a))
            say(steps_of(b))
    for check in checks:
        check(label, a, b, info)


def _fresh(one, two, end, kinds):
    try:
        fresh = state(build(kinds, end, "Fresh"))
        say("   built like that from the start: as the first %s, as the second %s" % (fresh == one, fresh == two))
    except Exception as exc:
        say("   no such design can be built from the start:", exc)
    if "Fresh" in App.listDocuments():
        App.closeDocument("Fresh")


def unchanged(label, doc, before, info):
    """`doc` was put back: is all as it was (state() then)? The answer too."""
    Tally.compared += 1
    now = state(doc)
    if now != before:
        fault("not as before: " + label, info, "\n  ", _apart(now, before))
    return now == before


def each_case(case):
    """case(number) for every design of the run. Each has numbers of its own, so one case is the same alone (--only) and
    among the others, whatever these came to."""
    for number in ONLY or range(DESIGNS):
        rnd.seed(1000 * SEED + number)
        try:
            case(number)
        except Exception:
            fault("ran into an error", number, traceback.format_exc()[-900:])
        close_all()


# -- a dialog as the program has one -----------------------------------------------------------------
def dialog_open(doc, step):
    """On a step, with the design held at it."""
    edit_rollback.request(doc.getObject(real(step)))
    preview.dialog_opened(doc)
    doc.openTransaction("Edit")
    edit_rollback.take(doc)
    preview.hold(doc)


def dialog_ok(doc):
    preview.recompute_changed(doc)
    preview.end_transaction(doc)
    settled(doc)


def dialog_cancel(doc):
    preview.end_transaction(doc, abort=True)
    if not undo_fast.after_cancel(doc) and not preview.nothing_changed(doc):
        doc.recompute()


def settled(doc):
    """What a timer does in the program."""
    if not timeline_ops._settled_already(doc):
        timeline_ops.settle(doc)


def dialog(doc, step, values, ok=True):
    """Opened, all the values one after the other, OK or Cancel."""
    dialog_open(doc, step)
    for new in values:
        put(doc, new)
        preview.recompute(doc)
    dialog_ok(doc) if ok else dialog_cancel(doc)


def undo(doc, how="undo"):
    getattr(doc, how)()
    timeline_ops.recompute(doc)


def marker_at(doc, step):
    """The marker right behind a step, or with None at the end."""
    if step is None:
        timeline_ops.roll_to_end(doc)
        return
    timeline = timeline_ops.timeline(doc, deps=False)
    tips, before = timeline_ops.core.marker_for_slot(timeline, timeline.find(real(step)).index + 1)
    timeline_ops.roll(doc, tips, before=before)
