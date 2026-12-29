# SPDX-License-Identifier: LGPL-2.1-or-later
"""The timeline and the browser read again only what a change reached (fission180/change_log.py),
and what they show is what a whole read gives: real FreeCAD, no window; run by
Fission180Tests/unit/test_change_log_freecad.py. Prints "change log check BAD <what>" for every
failed check and "change log check done <n>" at the end.

An assembly of made-up parts is changed in every way a person changes one; after each change the
rows kept are compared with rows read anew, and the steps read are counted: before 2026-12-28
each change (and each poll of the panels) read all of them.
"""

import traceback

import FreeCAD as App
import Part

V = App.Vector
PARTS = 12
_count = [0]


def _say(ok, what, detail=""):
    _count[0] += 1
    print("\nchange log check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _part(doc, components, extrude, number):
    comp = components.new_component(doc, "Part %d" % number)
    body = components.new_body_in(doc, comp)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    corners = [V(0, 0), V(20, 0), V(20, 10), V(0, 10)]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        sketch.addGeometry(Part.LineSegment(a, b))
    doc.recompute()
    pad = extrude.build([(sketch, "")], {"operation": "new_body", "distance": 5})
    comp.Placement.Base = V(0, 30 * number, 0)
    doc.recompute()
    return comp, body, sketch, pad


def _rows(doc):
    from fission180 import browser_ui

    return browser_ui._objects(doc)


def _steps(doc):
    from fission180 import timeline_core, timeline_ops

    tl = timeline_ops.timeline(doc, deps=False)
    assert isinstance(tl, timeline_core.Timeline)
    return tl


def _read(doc):
    from fission180 import profile_pick

    return _rows(doc), _steps(doc), profile_pick.used_sketches(doc)


def _anew(doc, work=_read):
    """The browser's rows, the timeline and the sketches that are used, nothing kept."""
    from fission180 import browser_ui, change_log, profile_pick, split_face, timeline_ops

    keepers = [(browser_ui, "_ROWS"), (split_face, "_LOOKED"), (profile_pick, "_USES")]
    keepers += [(timeline_ops, n) for n in ("_STEPS", "_ARE_STEPS", "_TIMELINES", "_STEP_LIST", "_NAME_ROWS")]
    keepers += [(browser_ui, n) for n in ("_ROLLED", "_NAMED", "_COPIES")]
    held = [getattr(module, name) for module, name in keepers]
    try:
        for (module, name), old in zip(keepers, held):
            again = (old.test,) if isinstance(old, change_log.Chosen) else (old.errors, old.eyes)
            setattr(module, name, type(old)(*again))
        return work(doc)
    finally:
        for (module, name), old in zip(keepers, held):
            setattr(module, name, old)


class _Counted:
    """How many steps and browser rows are read in the block."""

    def __enter__(self):
        from fission180 import browser_ui, timeline_ops

        self.steps = self.rows = 0
        self.real = timeline_ops._read_step, browser_ui._object_row

        def step(*args):
            self.steps += 1
            return self.real[0](*args)

        def row(*args):
            self.rows += 1
            return self.real[1](*args)

        timeline_ops._read_step, browser_ui._object_row = step, row
        return self

    def __exit__(self, *_exc):
        from fission180 import browser_ui, timeline_ops

        timeline_ops._read_step, browser_ui._object_row = self.real
        return False


def _numbers():
    """change_log.number: which changes raise which of its three numbers."""
    from fission180 import change_log, components, doc_epoch, joints

    doc_epoch.install()
    doc = App.newDocument("Numbers")
    doc.UndoMode = 1
    parts = []
    for n in range(2):
        parts.append(components.new_component(doc, "Part %d" % n))
        body = components.new_body_in(doc, parts[-1])
        body.newObject("PartDesign::AdditiveBox", "Box")
        parts[-1].Placement.Base = V(20 * n, 0, 0)
    doc.recompute()
    joint = joints.create_as_built_joint(doc, "rigid", parts[1], parts[0])
    change_log.number(doc)

    def raised(act):
        ask = lambda: [
            change_log.number(doc),
            change_log.number(doc, errors=False, eyes=False),
            change_log.number(doc, errors=False, places=False),
        ]
        before = ask()
        act()
        return tuple(now != then for now, then in zip(ask(), before))

    def said(what, act, expected):
        got = raised(act)
        _say(got == expected, "numbers: %s" % what, (got, expected))

    everything, but_eyes, but_places = (True, True, True), (True, False, False), (True, True, False)
    moved = App.Placement(V(1, 2, 3), App.Rotation())
    said("nothing", lambda: None, (False, False, False))
    said("a component moved", lambda: setattr(parts[1], "Placement", moved), but_places)
    said("... and turned", lambda: setattr(parts[1], "Placement", App.Placement(V(), App.Rotation(10, 0, 0))), but_places)
    said("a component hidden", lambda: setattr(parts[1], "Visibility", False), but_eyes)
    said("a joint switched off", lambda: setattr(joint, "Suppressed", True), everything)
    said("a joint of another kind", lambda: setattr(joint, joints.PROPS["fusion"], "slider"), everything)
    said("a joint's offset", lambda: setattr(joint, joints.PROPS["offset"], "{}"), everything)
    said("a joint's frame", lambda: setattr(joint, "Placement1", moved), everything)
    said("a joint tied to something else", lambda: setattr(joint, "Reference2", joint.Reference1), everything)
    said("a step's size", lambda: setattr(doc.getObject("Box"), "Length", 12), everything)
    said("a name", lambda: setattr(parts[0], "Label", "Plate"), everything)
    said("an object made", lambda: doc.addObject("App::FeaturePython", "New"), everything)
    said("an object deleted", lambda: doc.removeObject("New"), everything)
    said("a note of the design", lambda: setattr(doc, "Meta", {"Note": "1"}), everything)


def _looks():
    """The panels' looks while nothing happens (Kept.look): a few rows each, all of them in turn, and what
    was changed without a word is found."""
    from fission180 import browser_ui, change_log, components, doc_epoch, extrude, instances, timeline_ops

    doc_epoch.install()
    doc = App.newDocument("Looks")
    made = [_part(doc, components, extrude, n) for n in range(4)]
    instances.make_instance(made[1][0])
    doc.recompute()
    _read(doc)
    for name, look, kept in (
        ("browser", browser_ui.look_again, browser_ui._ROWS),
        ("timeline", timeline_ops.look_again, timeline_ops._STEPS),
    ):
        rows = kept.values(doc)
        first, before = list(rows), dict(rows)
        with _Counted() as calls:
            other = [look(doc) for _ in range(len(first) + 1)]
        _say(not any(other), "%s: nothing says anything else" % name, sum(other))
        _say(calls.steps + calls.rows >= 0.9 * sum(v != browser_ui._NO_ROW for v in before.values()),
             "%s: all are looked at in turn" % name, (calls.steps, calls.rows, len(first)))
        _say(dict(kept.values(doc)) == before, "%s: the same is kept" % name)
        # (as if FreeCAD had renamed it without a word)
        rows = kept.values(doc)
        wrong = next(n for n in reversed(list(rows)) if isinstance(rows[n], dict))
        rows[wrong] = dict(rows[wrong], label="As it was")
        looks = next((n for n in range(len(first) + 1) if look(doc)), None)
        _say(looks is not None, "%s: a change without a word is found" % name, looks)
        _say(kept.values(doc)[wrong] == before[wrong], "%s: and put right" % name)
        now = _steps(doc) == _anew(doc)[1] and _rows(doc) == _anew(doc)[0]
        _say(now, "%s: the panels show what a whole read gives" % name)
        # (one that can be read no more: the whole read is asked, which leaves it out)
        rows = kept.values(doc)
        rows["NoSuchThing"] = {"label": "gone"}
        found = [look(doc) for _ in range(len(first) + 2)]
        _say(any(found) and "NoSuchThing" not in kept.values(doc), "%s: what is no longer there goes" % name)
    # a look ends after its time: with a clock that a read moves by 1 ms, two in 2 ms
    ticks = [0.0]
    mine = change_log.Kept()
    mine.values(doc).update({str(n): n for n in range(9)})

    def read(name):
        ticks[0] += 0.001
        return int(name)

    asked = []
    for _ in range(3):
        mine.look(doc, lambda name: asked.append(name) or read(name), 0.0015, lambda: ticks[0])
    _say(asked == list("012345"), "a look ends after its time, the next goes on from there", asked)


def main():
    try:
        _looks()
        _run()
        _numbers()
    except Exception:
        _say(False, "ran", traceback.format_exc())
    print("\nchange log check done %d" % _count[0], flush=True)


def _run():
    from fission180 import bodies, components, direct, doc_epoch, extrude, timeline_ops

    doc_epoch.install()
    doc = App.newDocument("Changes")
    doc.UndoMode = 1
    made = [_part(doc, components, extrude, n) for n in range(PARTS)]
    comp, body, sketch, pad = made[4]
    other = made[7]
    _rows(doc), _steps(doc)

    with _Counted() as calls:
        _rows(doc), _steps(doc)
    _say(calls.steps == calls.rows == 0, "nothing changed: nothing read", (calls.steps, calls.rows))

    def change(what, act, steps=8, rows=40):
        """steps, rows: the most that may be read for it (None: whatever)."""
        doc.openTransaction(what)
        try:
            act()
            doc.recompute()
        except Exception:
            _say(False, what, traceback.format_exc())
        doc.commitTransaction()
        compare(what, steps, rows)

    def compare(what, steps=None, rows=None):
        with _Counted() as calls:
            kept = _read(doc)
        anew = _anew(doc)
        _say(kept[2] == anew[2], "%s: the sketches in use" % what, (kept[2], anew[2]))
        wrong = [(a, b) for a, b in zip(kept[0], anew[0]) if a != b][:2]
        _say(kept[0] == anew[0], "%s: the browser's rows" % what, (len(kept[0]), len(anew[0]), wrong))
        wrong = [(a, b) for a, b in zip(kept[1].items, anew[1].items) if a != b][:2]
        _say(kept[1] == anew[1], "%s: the timeline" % what, wrong or (kept[1].marker, anew[1].marker))
        if steps is not None:
            _say(calls.steps <= steps, "%s: steps read" % what, calls.steps)
        if rows is not None:
            _say(calls.rows <= rows, "%s: rows read" % what, calls.rows)

    def value(obj, prop, to):
        return lambda: setattr(obj, prop, to)

    # (a note kept with the design, which every Undo of a step writes, says nothing of its objects)
    change("a note of the design", lambda: setattr(doc, "Meta", dict(doc.Meta, Note="1")), 0, 0)
    change("a distance", value(pad, "Length", 9))
    change("a sketch renamed", value(sketch, "Label", "Outline"))
    change("a component renamed", value(comp, "Label", "Bracket"))
    change("a component moved", lambda: setattr(comp, "Placement", App.Placement(V(5, 5, 5), App.Rotation())))
    change("a body hidden", value(body, "Visibility", False))
    change("a body shown", value(body, "Visibility", True))
    chain = [body]

    def built_on():
        for n in range(12):
            chain.append(doc.addObject("Part::Compound", "Built"))
            chain[-1].Links = [chain[-2]]

    change("a chain built on a body", built_on, None, None)
    # (what is built on it says the same until it is computed itself: with the marker rolled to an early step all
    # that follows was read again, five times for each step opened)
    change("a body hidden that much is built on", value(body, "Visibility", False), 1, 8)
    change("and shown", value(body, "Visibility", True), 1, 8)
    # (a value typed in a dialog, the steps after it waiting: only its own step may say something new, and as it does
    # not, both panels have the timeline and the tree they had)
    was = _steps(doc)
    pad.Length = 7.5
    with _Counted() as calls:
        _rows(doc)
        now = _steps(doc)
    _say(calls.steps <= 4 and calls.rows <= 8, "a value typed: read", (calls.steps, calls.rows))
    _say(now is was, "a value typed: the timeline is the one it was")
    doc.recompute()
    compare("the value computed")
    change("a distance that the chain follows", value(pad, "Length", 8), None, None)
    change("the chain deleted", lambda: [doc.removeObject(o.Name) for o in reversed(chain[1:])], None, None)
    # (the marker's note makes the design's settings object: every step and every row was read again)
    before_it = other[3].Name
    change("the note of the marker", lambda: timeline_ops._set_marker_note(doc, before_it), 1, 1)
    doc.undo()
    compare("the note taken back", 1, 1)
    off = lambda: setattr(direct.settings(doc, create=True), "CaptureHistory", False)
    change("history is not captured", off, None, None)
    doc.undo()
    compare("history is captured again")
    change("a line more in a sketch", lambda: sketch.addGeometry(Part.LineSegment(V(5, 2), V(8, 2)), True))
    change("a step that fails", value(pad, "Length", 0))
    _say(any(i.status == "error" for i in _steps(doc).items), "the failed step is red")
    change("the step put right", value(pad, "Length", 6))
    _say(not any(i.status == "error" for i in _steps(doc).items), "no step is red any more")
    change("a step suppressed", lambda: timeline_ops.suppress_many(doc, [pad.Name], True), None, None)
    change("a step unsuppressed", lambda: timeline_ops.suppress_many(doc, [pad.Name], False), None, None)
    # (what says nothing itself when something around it changes)
    solid = []

    def loose():
        solid.append(doc.addObject("Part::Feature", "Loose"))
        solid[0].Shape = Part.makeBox(3, 3, 3)

    change("a loose solid", loose)
    change("the solid put into a component", lambda: comp.addObject(solid[0]))
    change("the solid taken out again", lambda: comp.removeObject(solid[0]))
    # (an Undo says of the component that a body left it, nothing of the body: its Origin is listed again)
    loose_body = doc.addObject("PartDesign::Body", "AtRoot")
    doc.recompute()
    compare("a body at the root")
    change("the body put into a component", lambda: comp.addObject(loose_body))
    doc.undo()
    compare("the body back at the root")
    _say(any(r["name"] == loose_body.Origin.Name for r in _rows(doc)), "its Origin is listed again")
    doc.redo()
    compare("the body in the component again")
    starts = components.new_body_in(doc, made[1][0])
    change("the solid is what a body starts with", lambda: setattr(starts, "BaseFeature", solid[0]))
    change("the body starts with nothing", lambda: setattr(starts, "BaseFeature", None))
    tips = lambda at: {**{b.Name: b.Tip.Name for _c, b, _s, _p in made}, body.Name: at}
    change("the marker before a step", lambda: timeline_ops.roll(doc, tips(None)), None, None)
    _say(not _steps(doc).at_end, "the marker is not at the end")
    change("the marker at the end again", lambda: timeline_ops.roll_to_end(doc), None, None)
    more = []
    change("a new component", lambda: more.append(_part(doc, components, extrude, 40)), 12, 60)
    change("a component into another", lambda: components.place(more[0][0], comp), 40, 120)
    change("a component deleted", lambda: components.remove(doc, other[0]), None, None)
    for n in range(4):
        doc.undo()
        compare("undo %d" % (n + 1))
    for n in range(4):
        doc.redo()
        compare("redo %d" % (n + 1))
    change("a body deleted", lambda: bodies.remove_body(made[2][1]), None, None)

    # a design closed, another opened under its name: nothing of the first one is shown
    App.closeDocument(doc.Name)
    doc = App.newDocument("Changes")
    doc.UndoMode = 1
    _part(doc, components, extrude, 1)
    compare("another design of the same name")
