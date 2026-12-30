# SPDX-License-Identifier: LGPL-2.1-or-later
"""Two values of a size-limited dialog (value_limits.LimitedValues: Extrude, Shell, Draft,
Primitives, Pipe, Thicken, Press Pull) typed one right after the other: the race the Fillet /
Chamfer dialog had (blend_race_steps, 0.1.0-beta.4.4.2), in the dialogs that share
value_limits.LimitedValues.

The time between the two values is driven here, never waited for: the dialog's own timers run
when the test says (a clock the test drives, docs/fission180/dev/gui-tests.md):

  gap 0  the second value typed before the dialog's first preview ran (0 s);
  gap 1  that preview refused the first value and the search for its largest value that fits
         has started in the background (0.1 - 0.3 s: the search rests while keys come);
  gap 2  the search two builds in;
  gap 3  the search ended: the first value held at its limit and previewed (1 s and more).

A dialog that looks for the limit at once, inside its preview (Extrude: its search builds in
the document), has no gap 1 or 2: its gap 3 is "that preview ran" (the search ended with it).

case_round(case, gap) gives the steps of one race: open the dialog, set it up, the race, the
checks and OK, the result, Ctrl+Z. A Case says what is typed and what the dialog must show
after it (the expected values come from the geometry the scenario built, never from the
dialog's own reading of it)."""

from PySide import QtCore, QtWidgets
from PySide6 import QtTest

import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

BACKGROUND_GAPS = (0, 1, 2, 3)
AT_ONCE_GAPS = (0, 3)
s = {}


# -- input --------------------------------------------------------------------------------
def type_now(widget, text):
    """Type into a box at once: no click (a click waits for the pace of a hand) and no turn of
    the event loop between the keys, so the box gets its text in the state the test drove the
    dialog to."""
    widget.setFocus()
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(widget, text)


def tab(widget):
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Tab)


def drive(panel, gap, background, tag):
    """Bring the dialog to the moment of the second value (see the module's gaps): its preview
    timer is fired now, its search stepped here. Nothing waits for time."""
    if gap == 0:
        return h.check(
            "%s: the preview is still to come" % tag,
            panel._timer.isActive() and not panel.limit_searching(),
            (panel._timer.isActive(), panel.limit_searching()),
        )
    panel.settle_now()  # the preview waiting for the typing to rest runs now
    QtWidgets.QApplication.processEvents()
    work = getattr(panel, "_work", None)
    if work is not None and not work.done:  # (Draft makes a long one in pieces before it previews)
        work.finish()
        panel.settle_now()
        QtWidgets.QApplication.processEvents()
    if not background:
        # the search ran inside the preview: there is nothing in between
        h.check(
            "%s: the preview ran and its search ended with it" % tag,
            not panel._timer.isActive() and not panel.limit_searching(),
            (panel._timer.isActive(), panel.limit_searching()),
        )
        h.caught_up(panel, "the first value held at its limit and previewed")
        return True
    if not h.check(
        "%s: the preview refused the first value and its search started" % tag,
        panel.limit_searching(),
        (panel.message.text(), panel.limits.note),
    ):
        return False
    job = panel._limit_job
    if gap == 2:
        for _ in range(3):  # (a step stops before each build: two builds)
            job.step()
        if job.done:
            job.finish()  # (its end reported, as the dialog's timer does)
        return True
    if gap == 3:
        job.finish()  # the search to its end (as OK does)
        h.caught_up(panel, "the first value held at its limit to be previewed")
    return True


# -- what the dialog shows -------------------------------------------------------------------
def note(panel):
    label = getattr(panel, "limit_label", None)
    return label.text() if label is not None and label.isVisible() else ""


def red(panel):
    return panel.message.text()


def ok_button():
    from fission180 import taskui

    return taskui.dialog_button("accept", enabled_only=False)


def ok_enabled():
    button = ok_button()
    return button is not None and button.isEnabled()


def typed_note(typed, limit, unit):
    """What value_limits says of a typed number held at `limit` (the scenario's own number)."""
    from fission180 import value_limits

    return value_limits.note_typed(float(typed), limit, unit)


# -- the cases ----------------------------------------------------------------------------------
class Case:
    """One pair of values typed one after the other.

    a, b: (value name, how the dialog names it, field(panel), text typed, unit); b may be the
    same value as a (typed twice). panel(): the dialog. limit(name, values): the largest value
    of `name` that fits with the other values `values` ({name: value}), worked out from the
    geometry (None: the value has no limit, it stays as typed). opening(tag): the steps that
    open the dialog and set it up (the last one leaves it settled). made(tag, values): checks
    of the finished step (its values and its volume). undone(tag): the check after Ctrl+Z.
    background: the dialog looks for a limit in the background (False: inside its preview)."""

    def __init__(self, tag, a, b, panel, limit, opening, made, undone, background=True):
        self.tag, self.a, self.b = tag, a, b
        self.panel, self.limit = panel, limit
        self.opening, self.made, self.undone = opening, made, undone
        self.background = background

    @property
    def same(self):
        return self.a[0] == self.b[0]

    @property
    def gaps(self):
        return BACKGROUND_GAPS if self.background else AT_ONCE_GAPS


def expected(case, gap, start):
    """{name: value} the dialog must hold after the race, the values that were held at their
    limits (in the order they were held), from the geometry (case.limit). `start`: the values
    before the race."""
    name_a, _label_a, _field_a, typed_a, _unit_a = case.a
    name_b, _label_b, _field_b, typed_b, _unit_b = case.b
    values = dict(start)
    if case.same:
        values[name_a] = float(typed_b)
        limit = case.limit(name_a, values)
        held = []
        if limit is not None and _past(values[name_a], limit, start[name_a]):
            values[name_a] = limit
            held.append(name_a)
        return values, held
    held = []
    values[name_a] = float(typed_a)
    if gap == 3:
        # the first value was held (with the second as it was) before the second was typed
        limit = case.limit(name_a, values)
        if limit is not None and _past(values[name_a], limit, start[name_a]):
            values[name_a] = limit
            held.append(name_a)
        values[name_b] = float(typed_b)
        limit = case.limit(name_b, values)
        if limit is not None and _past(values[name_b], limit, start[name_b]):
            values[name_b] = limit
            held.append(name_b)
        return values, held
    values[name_b] = float(typed_b)
    # the first value held with the second as it is now; when it cannot fit with it, with the
    # second as it was (each limit is the one of its own side: the scenarios' values are
    # independent of each other or say so in their limit())
    limit = case.limit(name_a, values)
    if limit is not None and _past(values[name_a], limit, start[name_a]):
        values[name_a] = limit
        held.append(name_a)
    limit = case.limit(name_b, values)
    if limit is not None and _past(values[name_b], limit, start[name_b]):
        values[name_b] = limit
        held.append(name_b)
    return values, held


def _past(value, limit, start):
    """True when `value` lies past `limit` seen from `start` (a value that worked)."""
    sign = 1.0 if limit >= start else -1.0
    return (value - limit) * sign > 1e-9


def expected_note(case, gap, values, held):
    name_a, label_a, _fa, typed_a, unit_a = case.a
    name_b, label_b, _fb, typed_b, unit_b = case.b
    if not held:
        return ""
    if case.same:
        return typed_note(typed_b, values[name_a], unit_a)
    lines = {
        name_a: typed_note(typed_a, values[name_a], unit_a),
        name_b: typed_note(typed_b, values[name_b], unit_b),
    }
    labels = {name_a: label_a, name_b: label_b}
    if gap == 3:
        # held before the second value was typed: its note went with that edit (a note is
        # about the edit it was made for); the second, held after it, is the one edited last
        return lines[name_b] if name_b in held else ""
    if held == [name_b]:
        return lines[name_b]  # the one value held is the one edited last: its note as always
    # otherwise each note names its value, one line each, in the order they were held
    return "\n".join("%s: %s" % (labels[n], lines[n]) for n in held)


def case_round(case, gap):
    tag = "%s, gap %d" % (case.tag, gap)
    name_a, _label_a, field_a, typed_a, _unit_a = case.a
    name_b, _label_b, field_b, typed_b, _unit_b = case.b

    def race():
        p = case.panel()
        if p is None:
            h.check("%s: the dialog" % tag, False)
            return
        s["start"] = {name_a: p.limit_value(name_a), name_b: p.limit_value(name_b)}
        s["searches"] = p.limits.searches
        type_now(field_a(p).widget, typed_a)
        tab(field_a(p).widget)
        if not drive(p, gap, case.background, tag):
            return
        if gap == 3:
            values, held = expected(case, 3, s["start"])
            if name_a in held:
                h.check(
                    "%s: held before the second value, and said" % tag,
                    abs(p.limit_value(name_a) - values[name_a]) < 1e-9
                    and note(p) == typed_note(typed_a, values[name_a], case.a[4])
                    and red(p) == "",
                    (p.limit_value(name_a), values[name_a], note(p), red(p)),
                )
        type_now(field_b(p).widget, typed_b)

    # Two values that do not fit are up to five searches in a row, some seconds of computing: on a
    # machine shared by many programs that came close to the usual 30 s. No speed is checked here,
    # the bound only ends a test that hangs.
    race.timeout_s = 90

    def look():
        p = case.panel()
        if p is None:
            h.check("%s: the dialog after the race" % tag, False)
            return
        values, held = expected(case, gap, s["start"])
        now = {name_a: p.limit_value(name_a), name_b: p.limit_value(name_b)}
        s["shown"] = now
        h.check("%s: no red text" % tag, red(p) == "", red(p))
        for name in (name_a, name_b):
            h.check(
                "%s: %s %s"
                % (tag, name, "held at the largest that fits" if name in held else "as typed"),
                abs(now[name] - values[name]) < 1e-9,
                (now[name], values[name]),
            )
        want = expected_note(case, gap, values, held)
        h.check("%s: what the note says" % tag, note(p) == want, (note(p), want))
        boxes = []
        for name, field in ((name_a, field_a), (name_b, field_b)):
            # (a box still being typed in keeps what is typed until it is left: OK, Tab)
            if getattr(field(p), "_typed", None) is None:
                boxes.append((name, field(p).value(), now[name]))
        h.check(
            "%s: the boxes show the values used" % tag,
            all(abs(x - y) < 1e-9 for _n, x, y in boxes),
            boxes,
        )
        h.check("%s: OK is not greyed" % tag, ok_enabled())
        h.shot("race-%s-%d" % (case.tag.replace(" ", "-"), gap))
        h.task_button("OK")

    def made():
        p = case.panel()
        h.check(
            "%s: OK made it" % tag,
            p is None and not Gui.Control.activeDialog(),
            p and (red(p), note(p)),
        )
        if p is None:
            case.made(tag, s["shown"])
        h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)

    def undone():
        case.undone(tag)

    for fn, name in ((race, "race"), (look, "look"), (made, "made"), (undone, "undone")):
        fn.__name__ = "%s_%s_%d" % (name, case.tag.replace(" ", "_"), gap)
    return list(case.opening(tag)) + [race, look, made, undone]
