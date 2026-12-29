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
import Sketcher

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

    return _rows(doc), _steps(doc), profile_pick.used_sketches(doc), _said(doc)


def _said(doc):
    """What hangs on no shape: the steps in their order, what they are called, the names of their sizes. And what
    each step is made from."""
    from fission180 import bodies, model_names, timeline_ops

    names = {o.Name: timeline_ops.shown_label(o) for o in doc.Objects}
    given = {name: dict(enumerate(found)) for name, found in model_names._given(doc).items() if doc.getObject(name)}
    used = timeline_ops._uses_read(doc)
    used = {obj.Name: set(used(obj)) for obj, _body in timeline_ops.steps(doc)}
    return timeline_ops.placed(doc), names, given, [o.Name for o in bodies._MAY_USE_UP.of(doc)], used


def _anew(doc, work=_read):
    """The browser's rows, the timeline and the sketches that are used, nothing kept."""
    from fission180 import bodies, browser_ui, change_log, model_names, profile_pick, split_face, timeline_ops

    keepers = [(bodies, "_MAY_USE_UP"), (browser_ui, "_NAMES"), (model_names, "_GIVEN")]
    keepers += [(browser_ui, "_ROWS"), (split_face, "_LOOKED"), (profile_pick, "_USES")]
    keepers += [(timeline_ops, n) for n in ("_STEPS", "_USES", "_ARE_STEPS", "_TIMELINES", "_STEP_LIST", "_NAME_ROWS")]
    keepers += [(timeline_ops, n) for n in ("_LISTED", "_GIVEN", "_BUILT")]
    keepers += [(browser_ui, n) for n in ("_ROLLED", "_NAMED", "_COPIES")]
    held = [getattr(module, name) for module, name in keepers]
    try:
        for (module, name), old in zip(keepers, held):
            if isinstance(old, change_log.Same):
                again = ()
            else:
                again = (old.test,) if hasattr(old, "test") else (old.errors, old.eyes)
            setattr(module, name, type(old)(*again))
        return work(doc)
    finally:
        for (module, name), old in zip(keepers, held):
            setattr(module, name, old)


class _Counted:
    """How many steps and browser rows are read in the block."""

    def __enter__(self):
        from fission180 import browser_ui, timeline_ops

        self.steps = self.rows = self.uses = 0
        self.real = timeline_ops._read_step, browser_ui._object_row, timeline_ops.uses

        def step(*args):
            self.steps += 1
            return self.real[0](*args)

        def row(*args):
            self.rows += 1
            return self.real[1](*args)

        def uses(obj):
            self.uses += 1
            return self.real[2](obj)

        timeline_ops._read_step, browser_ui._object_row, timeline_ops.uses = step, row, uses
        return self

    def __exit__(self, *_exc):
        from fission180 import browser_ui, timeline_ops

        timeline_ops._read_step, browser_ui._object_row, timeline_ops.uses = self.real
        return False


def _numbers():
    """change_log.number: which changes raise which of its four numbers."""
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
            change_log.number(doc, errors=False, shapes=False),
        ]
        before = ask()
        act()
        return tuple(now != then for now, then in zip(ask(), before))

    def said(what, act, expected):
        got = raised(act)
        _say(got == expected, "numbers: %s" % what, (got, expected))

    everything, but_eyes = (True, True, True, True), (True, False, False, False)
    but_places, but_shapes = (True, True, False, True), (True, True, True, False)
    moved = App.Placement(V(1, 2, 3), App.Rotation())
    said("nothing", lambda: None, (False, False, False, False))
    said("a component moved", lambda: setattr(parts[1], "Placement", moved), but_places)
    turned = App.Placement(V(), App.Rotation(10, 0, 0))
    said("... and turned", lambda: setattr(parts[1], "Placement", turned), but_places)
    said("a component hidden", lambda: setattr(parts[1], "Visibility", False), but_eyes)
    said("a joint switched off", lambda: setattr(joint, "Suppressed", True), everything)
    said("a joint of another kind", lambda: setattr(joint, joints.PROPS["fusion"], "slider"), everything)
    said("a joint's offset", lambda: setattr(joint, joints.PROPS["offset"], "{}"), everything)
    said("a joint's frame", lambda: setattr(joint, "Placement1", moved), everything)
    said("a joint tied to something else", lambda: setattr(joint, "Reference2", joint.Reference1), everything)
    said("a step's size", lambda: setattr(doc.getObject("Box"), "Length", 12), everything)
    said("a step computed", lambda: doc.getObject("Box").recompute(), but_shapes)
    said("a body's other last step", lambda: setattr(body, "Tip", None), but_shapes)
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
    _idle_looks(doc, made)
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


def _idle_looks(doc, made):
    """With the hands still nothing is asked of all the objects at each tick; a step that goes into error without a
    word is found all the same, and then what stands on it is read again as well."""
    import sys
    import types

    from fission180 import browser_ui, change_log, timeline_ops

    class Counted:
        """The design, and how often all of its objects were asked for."""

        def __init__(self):
            self.asked = 0

        def __getattr__(self, name):
            self.asked += name == "Objects"
            return getattr(doc, name)

    _read(doc)
    for name, look in (("browser", browser_ui.look_again), ("timeline", timeline_ops.look_again)):
        still = Counted()
        found = [look(still) for _ in range(5)]
        _say(still.asked == 0 and not any(found), "%s: a tick with the hands still asks not all objects" % name,
             still.asked)  # fmt: skip
    maps, real = [], timeline_ops.steps
    timeline_ops.steps = lambda doc: maps.append(1) or real(doc)
    try:
        for _ in range(5):
            timeline_ops.look_again(doc)
        _say(not maps, "timeline: the steps are not listed again at each tick", len(maps))
        made[0][0].Label = "Renamed"  # (a change: from now on another list)
        _read(doc)
        maps.clear()
        timeline_ops.look_again(doc)
        _say(len(maps) == 1, "... but after a change", len(maps))
    finally:
        timeline_ops.steps = real

    # (FreeCAD sets an error without a signal: here the log hears nothing of the whole compute)
    pad, heard = made[2][3], change_log.changed
    length = pad.Length.Value

    def unheard(work):
        change_log.changed = lambda *_args, **_more: None
        try:
            work()
        finally:
            change_log.changed = heard

    def silently(value):
        unheard(lambda: (setattr(pad, "Length", value), pad.recompute()))

    silently(0)
    _say(not pad.isValid(), "a step in error, and nobody was told")
    rows = timeline_ops._STEPS.values(doc, False)
    looks = next((n for n in range(len(rows) + 1) if timeline_ops.look_again(doc)), None)
    _say(looks is not None, "timeline: the look going round finds it", looks)
    shown = _steps(doc).find(pad.Name).status
    _say(shown != "ok" and _steps(doc) == _anew(doc)[1], "... and it shows what a whole read gives", shown)
    silently(length)
    change_log.number(doc)  # (another reader asks which steps are in error)
    _say(pad.isValid() and timeline_ops.look_again(doc), "timeline: well again, and another reader saw it first: found")
    _say(_steps(doc).find(pad.Name).status == "ok" and not timeline_ops.look_again(doc), "... once")
    pad.touch()
    doc.recompute()
    _read(doc)

    # (the browser shows it of a sketch: two sizes of one line that cannot both be)
    sketch = made[3][2]
    count = sketch.ConstraintCount

    def spoil():
        for size in (20, 25):
            sketch.addConstraint(Sketcher.Constraint("Distance", 0, size))
        sketch.recompute()

    def mend():
        while sketch.ConstraintCount > count:
            sketch.delConstraint(sketch.ConstraintCount - 1)
        sketch.recompute()

    says = lambda: next(({k: row[k] for k in ("error", "warning") if k in row} for row in _rows(doc)
                         if row["name"] == sketch.Name), None)  # fmt: skip
    _say(says() == {}, "browser: a sketch that is well", says())
    unheard(spoil)
    _say(not sketch.isValid(), "a sketch in error, and nobody was told", sketch.getStatusString())
    turns = range(len(browser_ui._ROWS.values(doc, False)) + 1)
    looks = next((n for n in turns if browser_ui.look_again(doc)), None)
    _say(looks is not None, "browser: the look going round finds it", looks)
    _say(says() and _rows(doc) == _anew(doc)[0], "... and it shows what a whole read gives", says())
    unheard(mend)
    change_log.number(doc)
    _say(sketch.isValid() and browser_ui.look_again(doc), "browser: well again, another reader saw it first: found")
    _say(says() == {} and not browser_ui.look_again(doc), "... once", says())

    # (half as long with the headset on or on Android)
    name = change_log.__package__ + ".vr_view"
    was, on = sys.modules.get(name), []
    sys.modules[name] = types.SimpleNamespace(running=lambda: bool(on))
    try:
        plain = change_log.look_time()
        on.append(1)
        whole, half = change_log.LOOK_S, change_log.LOOK_S / 2
        _say((plain, change_log.look_time()) == (whole, half), "a look: half as long with the headset on")
        on.clear()
        sys.getandroidapilevel = lambda: 32
        _say(change_log.look_time() == change_log.LOOK_S / 2, "... and on Android")
    finally:
        if hasattr(sys, "getandroidapilevel"):
            del sys.getandroidapilevel
        sys.modules.pop(name, None)
        if was is not None:
            sys.modules[name] = was


def _drawn_again():
    """Which bodies draw_cache looks at: after an Undo those it reached, for a component's eye those in it."""
    from fission180 import components, doc_epoch, draw_cache, extrude

    doc_epoch.install()
    doc = App.newDocument("Drawn")
    doc.UndoMode = 1
    made = [_part(doc, components, extrude, n) for n in range(4)]
    outer = components.new_component(doc, "Outer")
    outer.addObject(made[3][0])
    doc.recompute()
    held = draw_cache.set_roots, draw_cache._rules, draw_cache._arm, dict(draw_cache._STATE)
    looked, rules, watch = [], [(True, set())], draw_cache._Watch()
    draw_cache.set_roots = lambda doc, names=None: looked.append(names)
    draw_cache._rules, draw_cache._arm = lambda doc: rules[0], lambda: None
    draw_cache._STATE.update(on=True, pending={})
    App.addDocumentObserver(watch)
    bodies = {body.Name for _comp, body, _sketch, _pad in made}

    def now():
        looked.clear()
        draw_cache._run()
        return looked[0] & bodies if looked and looked[0] is not None else (looked or ["nothing"])[0]

    try:
        draw_cache.schedule(doc)
        _say(now() is None, "the graphics card: every body as the design opens", looked)
        body, pad = made[1][1], made[1][3]
        doc.openTransaction("Longer")
        pad.Length = 9
        doc.recompute()
        doc.commitTransaction()
        doc.undo()
        _say(now() == {body.Name}, "... after an Undo the one it changed", looked)
        doc.redo()
        _say(now() == {body.Name}, "... after its Redo too", looked)
        rules[0] = (False, set())
        doc.undo()
        _say(now() is None, "... and all when what holds for all is another", looked)
        doc.redo()
        _say(now() == {body.Name}, "... once", looked)
        outer.Visibility = not outer.Visibility
        _say(now() == {made[3][1].Name}, "a component shown again: the bodies in the components in it", looked)
    finally:
        App.removeDocumentObserver(watch)
        draw_cache.set_roots, draw_cache._rules, draw_cache._arm = held[:3]
        draw_cache._STATE.update(held[3])
        draw_cache._LOOKED.pop(doc.Name, None)
    App.closeDocument(doc.Name)


def _after_ok():
    """What follows a compute: the design is settled once, and the names of the sizes are asked of what has other
    values, not of all that a new shape reaches."""
    from fission180 import components, doc_epoch, extrude, model_names, parameters, preview, timeline_ops

    doc_epoch.install()
    doc = App.newDocument("AfterOK")
    doc.UndoMode = 1
    made = [_part(doc, components, extrude, n) for n in range(4)]
    _comp, body, sketch, pad = made[1]
    for _once in range(2):  # (the names it writes are a change as well)
        model_names.keep_all(doc)

    asked, whole, real = [], [], (parameters.feature_rows, model_names._given)
    parameters.feature_rows = lambda doc, objs=None: asked.append(len(real[0](doc, objs))) or real[0](doc, objs)
    model_names._given = lambda doc: whole.append(1) or real[1](doc)
    try:
        for tip in (None, pad):  # (the marker goes there and back as a dialog opens and closes)
            for _comp, one, _sketch, step in made:
                one.Tip = step if tip else None
                step.Visibility = bool(tip)
                one.recompute()
        model_names.keep_all(doc)
        _say(asked == [0], "the names of the sizes after other shapes: none asked", asked)
        pad.Length = 8
        doc.recompute()
        model_names.keep_all(doc)
        _say(len(asked) == 2 and 0 < asked[1] < 4, "... after a new distance: of its step", asked)
        _say(not whole, "... and as each size has its name, those of the design are not read", whole)
        setattr(pad, model_names.PROP, {})
        had = {n for found in real[1](doc).values() for part in found for n in part}
        _say(model_names.keep_all(doc) == 1 and whole, "a size without a name gets one", whole)
        new = set(model_names.stored(pad).values())
        _say(new and not new & had, "... that no other size has", (new, had))
    finally:
        parameters.feature_rows, model_names._given = real

    later, settled, now = [], [], timeline_ops.settle_now
    guard = timeline_ops.RecomputeGuard(lambda work, *_wait: later.append(work))
    timeline_ops.settle_now = lambda doc: settled.append(1) or now(doc)

    def run():
        while later:
            later.pop(0)()
        count = len(settled)
        settled.clear()
        return count

    App.addDocumentObserver(guard)
    try:
        pad.Length = 9
        doc.recompute()
        _say(run() == 1, "a compute of FreeCAD's own is settled a moment later")
        pad.Length = 10
        doc.recompute()
        timeline_ops.recompute(doc)
        _say(run() == 1, "settled with the marker's way back: not once more")
        pad.Length = 10.5
        preview._HELD[doc.Name] = frozenset((pad.Name,))  # (the dialog that rolls it back still holds what waits)
        doc.recompute()
        timeline_ops.recompute(doc)
        preview.release(doc)
        _say(run() == 1, "... nor when the dialog had not let go yet")
        preview._HELD[doc.Name] = frozenset((pad.Name,))
        timeline_ops.recompute(doc)
        preview.release(doc)
        pad.touch()
        doc.recompute()
        _say(run() == 2, "... but when what waited was computed after it")
        doc.recompute()
        timeline_ops.recompute(doc)
        pad.Length = 11
        _say(run() == 2, "... but when something changed since")
        doc.recompute()
        run()
        first, timeline_ops._FIRST[doc.Name] = timeline_ops._FIRST.get(doc.Name), {"errors": set(), "waits": True}
        try:
            doc.recompute()
            timeline_ops.settle(doc)
        finally:
            timeline_ops._FIRST.pop(doc.Name)
            if first is not None:
                timeline_ops._FIRST[doc.Name] = first
        _say(run() == 2, "... and when it was not settled to the end")
    finally:
        App.removeDocumentObserver(guard)
        timeline_ops.settle_now = now
        App.closeDocument(doc.Name)


def _panel_rows():
    """The browser's rows, one tree after the other: what is shown, chosen and open is as with all rows made anew, and
    only the rows that say something else are filled."""
    import os
    import random

    os.environ["QT_QPA_PLATFORM"] = "offscreen"  # (FreeCAD's start script says xcb: a screen is asked for)
    from fission180 import browser_core, browser_ui
    from fission180.compat import QtCore, QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    real, filled = browser_ui.BrowserWidget, []

    class Rows(QtWidgets.QTreeWidget):
        _hover = _doc = _top = _top_of = None
        _building = _syncing = _resting = False
        _synced, _chosen = None, 0
        for name in ("_rebuild", "_make_all", "_select_keys", "_follow_all", "_follow", "_match", "_list_rows", "_add",
                     "_sync_selection", "_select_rows", "_other_chosen"):  # fmt: skip
            locals()[name] = real.__dict__[name]

        def __init__(self):
            super().__init__()
            self.setColumnCount(2)
            self.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
            self.closed = set()
            self.selectionModel().selectionChanged.connect(self._other_chosen)
            self.selected = lambda: {row[3] for row in self._row_list if row[0].isSelected()}

        def _fill(self, row, node):
            filled.append(node["key"])
            real._fill(self, row, node)

        def _starts_open(self, key):
            return key not in self.closed

        def _hover_soon(self):
            pass

        _hover_out = _hover_soon

        def shows(self):
            found = []
            for item in browser_core.tree_items(self):
                node = item.data(1, QtCore.Qt.UserRole)
                opened = item.childCount() > 0 and item.isExpanded()
                look = item.text(1), item.toolTip(1), item.font(1).bold(), item.icon(1).cacheKey()
                found.append((node, look, opened, item.childCount()))
            return found, [row[1:] for row in self._row_list], sorted(self._rows)

    def node(key, inside=(), **more):
        found = browser_core._node(key, "Body " + key, "not_available", "body")
        found.update({"visible": True, "object": key}, **more)
        found["children"] = list(inside)
        return found

    def grown(rng, keys, depth=0):
        """A tree of some of the rows `keys`, in their order."""
        inside, at = [], 0
        while at < len(keys):
            size = rng.randint(1, 6) if depth < 3 else 1
            more = {"label": "Named %d" % rng.randint(0, 3)} if rng.random() < 0.2 else {}
            more.update(visible=rng.random() < 0.8, active=rng.random() < 0.1, tip=rng.choice(("", "", "Red")))
            inside.append(node(keys[at], grown(rng, keys[at + 1 : at + size], depth + 1), **more))
            at += size
        return inside

    def compared(kept, tree, what, **more):
        kept._rebuild(tree, **more)
        anew = Rows()
        anew.closed = kept.closed
        anew._rebuild(tree)
        a, b = kept.shows(), anew.shows()
        wrong = [(x, y) for x, y in zip(a[0], b[0]) if x != y][:1]
        _say(a == b, "the browser's rows: " + what, wrong or (len(a[0]), len(b[0]), a[1:] == b[1:]))

    kept, rng = Rows(), random.Random(7)
    kept.show()  # (Qt chooses another current row for one that goes only in a panel that is shown)
    keys = ["%03d" % n for n in range(120)]
    kept._rebuild(node("design", grown(rng, keys)))
    for turn in range(40):
        some = [k for k in keys if rng.random() < 0.9]
        if turn % 5 == 4:
            rng.shuffle(some)
        for item, _object, _kind, key in kept._row_list:
            if rng.random() < 0.1:
                item.setSelected(not item.isSelected())
        chosen = kept.selected() & (set(some) | {"design"})
        tree = node("design", grown(rng, some))
        compared(kept, tree, "tree %d" % turn)
        _say(kept.selected() <= chosen, "... and none more is chosen", sorted(kept.selected() - chosen))

    kinds = [node("%02d" % n, [node("%02d.%d" % (n, m)) for m in range(5)]) for n in range(20)]
    tree = lambda: node("design", [dict(k, children=[dict(c) for c in k["children"]]) for k in kinds])
    kept._rebuild(tree())
    kept.clearSelection()
    items = {key: item for item, _object, _kind, key in kept._row_list}
    items["07"].setSelected(True)
    kept.setCurrentItem(items["07.2"], 0, QtCore.QItemSelectionModel.NoUpdate)
    for what, change, fills in (
        ("nothing", lambda: None, []),
        ("an eye", lambda: kinds[3].update(visible=False), ["03"]),
        ("a row more", lambda: kinds.insert(5, node("new")), ["new"]),
        ("a row less", lambda: kinds.pop(5), []),
        ("a row in another", lambda: kinds[2]["children"].append(kinds[2]["children"].pop(0)), None),
    ):
        filled.clear()
        change()
        kept._rebuild(tree())
        _say(fills is None or filled == fills, "the browser's rows: %s: filled" % what, filled)
        _say(kept.selected() == {"07"}, "... what is chosen stays chosen", kept.selected())
        compared(kept, tree(), what)
    _say(kept._rows["07"] is items["07"] and kept.currentItem() is items["07.2"], "... in the same row")
    app.processEvents()
    for gone in (lambda: kinds[7]["children"].pop(2), lambda: kinds.pop(7)):
        gone()
        kept._rebuild(tree())
        app.processEvents()
        current = kept.currentItem()
        _say(current is None, "the current row deleted: no other one is it", current and current.text(1))
    # (a folder that should be open now, and the icons of another look)
    kept.closed = {"04"}
    compared(kept, tree(), "a row closed", force=True)
    kept.closed = set()
    compared(kept, tree(), "... and open again", force=True)
    icon, other = browser_ui.ui_icon, {}
    from fission180.compat import QtGui

    def drawn(name):
        if name not in other:
            picture = QtGui.QPixmap(8, 8)
            picture.fill(QtCore.Qt.red)
            other[name] = QtGui.QIcon(picture)
        return other[name]

    browser_ui.ui_icon = drawn
    try:
        compared(kept, tree(), "other icons", force=True)
    finally:
        browser_ui.ui_icon = icon
    _follows_selection(kept, tree, kinds)
    del app


def _step_buttons():
    """A step's button is dressed again only when the step says something else or the icons are others."""
    import dataclasses
    import types

    from fission180 import timeline_core, timeline_ui
    from fission180.compat import QtGui, QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    real = next(c for c in vars(timeline_ui).values() if isinstance(c, type) and "_dress_row" in vars(c))
    asked, icons, was = [], {}, timeline_ui.ui_icon
    bar = types.SimpleNamespace(_look=lambda item: asked.append(item.name) or real._look(item))

    def icon(name):
        if name not in icons:
            picture = QtGui.QPixmap(8, 8)
            picture.fill(QtGui.QColor("red"))
            icons[name] = QtGui.QIcon(picture)
        return icons[name]

    item = timeline_core.Item(
        0, "Pad", "Pad", "PartDesign::Pad", "extrude", "Extrude 1", "Extrude 1", None, True, "done"
    )  # fmt: skip
    button = QtWidgets.QToolButton()

    def dressed(what, step, want, state="done", tip="Extrude 1"):
        asked.clear()
        real._dress(bar, button, step)
        shown = button.property("state"), button.toolTip().split("\n")[0]
        _say((len(asked), shown) == (want, (state, tip)), "a step's button: " + what, (asked, shown))

    timeline_ui.ui_icon = icon
    try:
        dressed("new", item, 1)
        dressed("read again, the same", dataclasses.replace(item), 0)
        dressed("after the marker", dataclasses.replace(item, state="rolled_back"), 1, "rolled_back")
        dressed("... and before it again", dataclasses.replace(item), 1)
        foot = dataclasses.replace(item, display="Foot", title="Foot")
        dressed("another name", foot, 1, tip="Foot")
        icons.clear()
        dressed("other icons", foot, 1, tip="Foot")
        _say(button.icon().cacheKey() == icon(item.icon).cacheKey(), "... are shown")
    finally:
        timeline_ui.ui_icon = was
    del app


def _follows_selection(rows, tree, kinds):
    """The rows chosen are those of what the 3D view has selected, whoever chose it and whatever became of the rows;
    a tick with nothing new asks no row at all."""
    import types

    from fission180 import browser_ui

    class Asked(list):
        times = 0

        def __iter__(self):
            Asked.times += 1
            return super().__iter__()

    picked, was = [], browser_ui.Gui
    view = lambda name, *subs: types.SimpleNamespace(ObjectName=name, SubElementNames=subs)
    browser_ui.Gui = types.SimpleNamespace(Selection=types.SimpleNamespace(getSelectionEx=lambda: list(picked)))

    def ticks(what, want, asked):
        rows._row_list = rows._row_list if isinstance(rows._row_list, Asked) else Asked(rows._row_list)
        Asked.times = 0
        for _ in range(3):
            rows._sync_selection()
        times = Asked.times
        _say(rows.selected() == want and times == asked, "the rows follow the selection: " + what,
             (sorted(rows.selected()), times))  # fmt: skip

    try:
        rows.clearSelection()
        rows._synced = None
        ticks("nothing", set(), 1)
        ticks("... and no row asked after that", set(), 0)
        picked[:] = [view("03"), view("04.1")]
        ticks("chosen in the view", {"03", "04.1"}, 1)
        ticks("... once", {"03", "04.1"}, 0)
        picked[:] = [view("03"), view("04.1", "Face1")]
        ticks("a face lights up no row", {"03"}, 1)
        rows._rows["05"].setSelected(True)
        ticks("a row chosen that the view does not know", {"03"}, 1)
        rows.clearSelection()
        ticks("the rows' selection taken away", {"03"}, 1)
        rows._make_all(tree())
        rows._row_list, rows._rows = [], {}
        rows._list_rows(rows._top)
        rows.clearSelection()
        ticks("other rows", {"03"}, 1)
        rows._rebuild(tree())
        ticks("the rows read again", {"03"}, 1)
        kinds.insert(0, dict(kinds[0], key="more", object="more", children=[]))
        picked.append(view("more"))
        ticks("the view chose what has no row yet", {"03"}, 1)
        rows._rebuild(tree())
        ticks("... and then it has one", {"03", "more"}, 1)
        picked.clear()
        ticks("nothing chosen any more", set(), 1)
    finally:
        browser_ui.Gui = was


def _kept_lists():
    """The decals, sections, drawings... of a design: kept, and right again as soon as one comes or goes."""
    from fission180 import bodies, change_log, decal, drawing

    doc = App.newDocument("Lists")
    doc.UndoMode = 1
    looked = []

    def look():
        looked.append(1)
        return [o for o in doc.findObjects("App::FeaturePython") if o.Label.startswith("Decal")]

    def same(when, count):
        found = decal.decals(doc)
        now = [o for o in doc.findObjects("App::FeaturePython") if bodies.kind(o) == decal.TYPE]
        _say(found == now and len(found) == count, "%s: %d decals" % (when, count), [o.Name for o in found])

    same("none", 0)
    doc.openTransaction("one")
    one = doc.addObject("App::FeaturePython", "One")
    same("made, not a decal yet", 0)
    bodies.mark(one, decal.TYPE)
    doc.commitTransaction()
    same("it is one now", 1)
    box = doc.addObject("Part::Box", "Box")
    change_log.listed(doc, "test", look)
    for x in range(5):
        box.Placement = App.Placement(App.Vector(x, 0, 0), App.Rotation())
        box.Visibility = bool(x % 2)
        change_log.listed(doc, "test", look)
    _say(len(looked) == 1, "a part that moves: not looked for again", len(looked))
    decal.decals(doc).clear()
    same("the answer is the asker's own", 1)
    doc.openTransaction("gone")
    doc.removeObject(one.Name)
    same("deleted", 0)
    doc.commitTransaction()
    doc.undo()
    same("undo", 1)
    _waits(doc, box)
    _chosen(doc, box)
    while decal.decals(doc):
        doc.undo()
    same("undo of its making", 0)
    doc.redo()
    same("redo", 1)
    _say(drawing.all_pages(doc) == [], "no drawing")
    pages = [doc.addObject("TechDraw::DrawPage", "Page") for _ in range(2)]
    _say(drawing.all_pages(doc) == pages, "two sheets", len(drawing.all_pages(doc)))
    doc.removeObject(pages[0].Name)
    _say(drawing.all_pages(doc) == pages[1:], "one sheet left", len(drawing.all_pages(doc)))
    App.closeDocument(doc.Name)


def _waits(doc, box):
    """Which steps go on without a pick (asked after every Undo), and formulas that lost their link."""
    from fission180 import picks, some_picks, undo_links

    asked, real = [], picks._WAITS.test

    def right(when, waits, most):
        asked.clear()
        _say(picks.waiting(doc) is waits, "a pick is waited for, %s: %s" % (when, waits))
        _say(len(asked) <= most, "... asked of %d" % most, asked)

    picks._WAITS.test = lambda obj: asked.append(obj.Name) or real(obj)
    try:
        right("at first", False, len(doc.Objects))
        box.addProperty("App::PropertyString", some_picks.MISSING)
        right("none yet", False, 1)
        doc.openTransaction("lost")
        setattr(box, some_picks.MISSING, "Edge1")
        doc.commitTransaction()
        right("one lost", True, 1)
        doc.undo()
        right("undone", False, 1)
        doc.redo()
        right("and again", True, 1)
        setattr(box, some_picks.MISSING, "")
        right("found", False, 1)
    finally:
        picks._WAITS.test = real
    other = doc.addObject("Part::Box", "Other")
    box.setExpression("Length", "%s.Width" % other.Name)
    _say(undo_links.broken(box) == [] and undo_links.broken(other) == [], "a formula that is linked")
    box.setExpression("Length", None)
    doc.removeObject(other.Name)


def _chosen(doc, box):
    """What a test says yes to: it is asked again only of what a change reached, and the list keeps the order."""
    from fission180 import change_log

    asked = []
    chosen = change_log.Chosen(lambda o: asked.append(o.Name) or o.Label.startswith("Box"))

    def right(when, most):
        asked.clear()
        found = chosen.of(doc)
        _say(found == [o for o in doc.Objects if o.Label.startswith("Box")], "chosen, %s" % when, found)
        _say(len(asked) <= most, "... asked of %d" % most, asked)

    for n in range(5):
        doc.addObject("Part::Box", "Box")
    right("the first time", len(doc.Objects))
    box.Label = "Case"
    right("one renamed", 1)
    box.Label = "Box again"
    right("and back", 1)
    more = doc.addObject("Part::Box", "Box")
    right("one more", 1)
    doc.removeObject(more.Name)
    right("one less", 0)


class _Bends:
    """A step in error while its Bend is over 90."""

    def __init__(self, obj):
        obj.addProperty("App::PropertyAngle", "Bend")
        obj.Proxy = self

    def execute(self, obj):
        if float(obj.Bend) > 90:
            raise ValueError("cannot be bent by %d" % float(obj.Bend))


def _errors():
    """Which steps are in error is looked up after something was computed, and only then: no signal of FreeCAD names
    one that failed. What a reader kept of it is as if it had been looked up each time."""
    from fission180 import change_log

    doc = App.newDocument("Errors")
    doc.UndoMode = 1
    one, two = [doc.addObject("Part::FeaturePython", name) for name in ("One", "Two")]
    for obj in (one, two):
        _Bends(obj)
    doc.recompute()
    real, looks = change_log.Log.in_error, []
    kept = change_log.Kept()

    def right(when, most, who=""):
        looks.clear()
        for _reader in range(3):
            seen = kept.values(doc)
            for obj in doc.Objects:
                seen.setdefault(obj.Name, obj.getStatusString())
        _say(seen == {o.Name: o.getStatusString() for o in doc.Objects}, "%s: what each says" % when, seen)
        wrong = change_log._LOGS[doc.Name].wrong
        now = {o.Name: o.getStatusString() for o in doc.Objects if not o.isValid()}
        _say(wrong == now and " ".join(sorted(now)) == who, "%s: in error %s" % (when, who or "none"), (wrong, now))
        _say(len(looks) <= most, "... looked up %d times" % most, len(looks))

    def bend(obj, by, compute=doc.recompute):
        doc.openTransaction("bend")
        obj.Bend = by
        compute()
        doc.commitTransaction()

    change_log.Log.in_error = lambda log, now: looks.append(1) or real(log, now)
    try:
        right("made", 1)
        for x in range(3):
            one.Placement.Base.x = x
            one.Visibility = bool(x % 2)
        right("moved, hidden", 0)
        bend(one, 100)
        right("one fails", 1, "One")
        bend(one, 110)
        right("it says something else", 1, "One")
        two.Label = "Second"
        right("the other renamed", 0, "One")
        bend(two, 120, two.recompute)
        right("the other computed alone, and fails", 1, "One Two")
        bend(one, 80, one.recompute)
        right("the first is right again", 1, "Two")
        doc.undo()
        doc.undo()
        right("two Undos", 1, "Two")  # (FreeCAD takes no step out of its error for that)
        doc.recompute()
        right("computed after them", 1, "One")
        doc.openTransaction("gone")
        doc.removeObject("One")
        doc.commitTransaction()
        right("deleted", 1)
        doc.undo()
        right("and back", 1, " ".join(o.Name for o in doc.Objects if not o.isValid()))
    finally:
        change_log.Log.in_error = real
        App.closeDocument(doc.Name)


def _order_kept():
    """The steps' order is worked out again when a step comes, goes or moves, not when one says something else."""
    from fission180 import components, timeline_core, timeline_ops

    timeline_ops.install_marker_inserts()
    doc = App.newDocument("Order")
    doc.UndoMode = 1
    body = components.new_body_in(doc, components.new_component(doc, "Part"))
    boxes = [body.newObject("PartDesign::AdditiveBox", "Box") for _ in range(4)]
    doc.recompute()
    read = lambda doc: (timeline_ops.steps(doc), timeline_ops.timeline(doc, deps=False), timeline_ops.placed(doc))
    worked, real = [], (timeline_ops._put_together, timeline_core.merge, timeline_core.Item)

    def right(when, lists, merges, items):
        worked.clear()
        steps, tl, placed = read(doc)
        did = tuple(worked.count(word) for word in ("list", "merge", "item"))
        _say(did <= (lists, merges, items) and all(a <= b for a, b in zip(did, (lists, merges, items))),
             "%s: put together %d, merged %d, %d steps" % (when, lists, merges, items), did)
        now = _anew(doc, read)
        _say((steps, tl, placed) == now, "... as worked out anew", (tl, now[1]))

    timeline_ops._put_together = lambda *args: worked.append("list") or real[0](*args)
    timeline_core.merge = lambda *args: worked.append("merge") or real[1](*args)
    timeline_core.Item = lambda *args, **said: worked.append("item") or real[2](*args, **said)
    try:
        right("the first time", 1, 2, 5)
        boxes[0].Length = 20
        doc.recompute()
        right("a size", 0, 0, 1)
        timeline_ops.roll(doc, {body.Name: boxes[1].Name})
        right("the marker goes back", 0, 0, 5)
        boxes[1].Label = "Mine"
        right("a new name", 0, 1, 2)
        timeline_ops.roll_to_end(doc)
        right("the marker at the end", 0, 0, 5)
        timeline_ops.suppress(doc, [boxes[3].Name])
        right("one suppressed", 0, 0, 1)
        doc.openTransaction("one more")
        body.newObject("PartDesign::AdditiveBox", "Box")
        doc.commitTransaction()
        doc.recompute()
        right("one more", 1, 2, 6)
        doc.undo()
        right("undo", 1, 2, 6)
        last = body.newObject("Sketcher::SketchObject", "Sketch")  # (the last step: the marker goes before it)
        doc.recompute()
        timeline_ops.roll(doc, {body.Name: boxes[3].Name}, before=last.Name)
        doc.openTransaction("one at the marker")
        new = body.newObject("Sketcher::SketchObject", "Sketch")
        doc.commitTransaction()
        names = [obj.Name for obj, _body in timeline_ops.steps(doc) if _body is not None]
        _say(names[-2:] == [new.Name, last.Name] and timeline_ops.steps(doc) == _anew(doc, timeline_ops.steps),
             "a sketch made at the marker goes in there", names)
    finally:
        timeline_ops._put_together, timeline_core.merge, timeline_core.Item = real
        App.closeDocument(doc.Name)


def main():
    try:
        _looks()
        _kept_lists()
        _errors()
        _order_kept()
        _panel_rows()
        _step_buttons()
        _run()
        _numbers()
        _after_ok()
        _drawn_again()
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
    _read(doc)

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
        wrong = [(a, b) for a, b in zip(kept[3], anew[3]) if a != b][:1]
        _say(kept[3] == anew[3], "%s: the order and the names" % what, wrong)
        wrong = [(a, b) for a, b in zip(kept[0], anew[0]) if a != b][:2]
        _say(kept[0] == anew[0], "%s: the browser's rows" % what, (len(kept[0]), len(anew[0]), wrong))
        wrong = [(a, b) for a, b in zip(kept[1].items, anew[1].items) if a != b][:2]
        _say(kept[1] == anew[1], "%s: the timeline" % what, wrong or (kept[1].marker, anew[1].marker))
        if steps is not None:
            _say(calls.steps <= steps, "%s: steps read" % what, calls.steps)
            _say(calls.uses <= steps, "%s: steps asked what they are made from" % what, calls.uses)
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
    # (a click in the open sketch: what is built on it waits until it is closed)
    line = Part.LineSegment(V(5, 2), V(8, 2))
    level = lambda: Sketcher.Constraint("Horizontal", sketch.GeometryCount - 1)
    clicks = [("a line drawn", lambda: sketch.addGeometry(line, True))]
    clicks += [("a constraint put", lambda: sketch.addConstraint(level()))]
    for what, click in clicks:
        click()
        compare("%s in the open sketch" % what, 4, 8)
    doc.recompute()
    compare("the sketch closed")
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
    # (what a step is made from: a size that follows another step's, and a face of another body)
    used = lambda name: name in timeline_ops._uses_read(doc)(pad)
    change("a size follows another step", lambda: pad.setExpression("Length", other[3].Name + ".Length"), 8, 40)
    _say(used(other[3].Name), "it is made from that step now")
    change("it follows no more", lambda: pad.setExpression("Length", None), 8, 40)
    _say(not used(other[3].Name), "it is not made from it any more")
    change("up to a face of another body", lambda: setattr(pad, "UpToFace", (made[2][3], ["Face6"])))
    _say(used(made[2][3].Name), "it is made from that body's step")
    doc.undo()
    compare("the face taken back")
    _say(not used(made[2][3].Name), "and not made from it again")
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
    comp = _part(doc, components, extrude, 1)[0]
    compare("another design of the same name")
    # (FreeCAD says that the design is being read while it makes copies: nothing was heard of them, 2026-12-29)
    change("a component copied", lambda: doc.copyObject(comp, True), None, None)
    doc.undo()
    compare("the copy undone")
    doc.redo()
    compare("the copy back")
    doc.copyObject(comp, True)
    compare("a copy that no undo step holds, nothing computed")
