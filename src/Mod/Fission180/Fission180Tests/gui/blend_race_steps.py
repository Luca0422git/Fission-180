# SPDX-License-Identifier: LGPL-2.1-or-later
"""Two sizes of a Fillet / Chamfer typed one right after the other (the independent verifier,
2026-12-16): Distance 50, Tab, and within 0.3 s Distance 2 = 2 in a Two Distances chamfer on the
front top edge of a 100 x 100 x 5 plate. The box kept 50, the red text said "Distance 50 mm is
too big here", no blue note, and OK did nothing. With a pause of a second or more it was held
at 5.00 and OK made it.

The time between the two sizes is driven here, never waited for: the dialog's own timers run
when the test says (a clock the test drives, docs/fission180/dev/gui-tests.md):

  gap 0  the second size typed before the dialog's first preview ran (0 s);
  gap 1  that preview refused the first size and the search for its largest size that fits
         has started (0.1 - 0.3 s: the search rests while keys come);
  gap 2  the search two builds in;
  gap 3  the search ended: the first size held at its limit and previewed (1 s and more);
  gap 4  (TRIED, a case that has it) the first size is still being tried in the program beside this one, as one that
         OpenCASCADE may never come back from is, and the dialog says so (gap 1 comes after that).

Then, whatever the gap: every size past what fits is held at the largest that fits (each found
with the others as they are now), the blue note names what was held, no red text, OK is not
greyed and makes the sizes the boxes show. The plate's sizes are independent of each other (one
runs down the 5 mm front face, the other over the 100 mm deep top), so each limit found is the
largest whatever the other size is.

round_of(case, gap) gives the steps of one race: open the dialog, pick the front top edge, set
the type up, the race, the checks and OK, the result, Ctrl+Z."""

import math
import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import fillet2_steps as f2
from Fission180Tests.gui import harness as h
from fission180 import blend_beside, fillet_sets, tries_outside, value_limits

V = App.Vector
THICK = 5.0
DEEP = 100.0  # the plate is 100 x 100 x 5: every picked edge is 100 long
PLATE = 100.0 * 100.0 * THICK
FRONT = V(50, 0, THICK)
BACK = V(50, 100, THICK)
GAPS = (0, 1, 2, 3)
TRIED = 4
s = {}


def plate_steps(name):
    def profile(sketch):
        h.draw_rectangle(sketch, 0, 0, 100, 100)

    def plate_made():
        s["v0"] = h.solid_volume()
        h.check("the 100 x 100 x 5 plate", b.close(s["v0"], PLATE), s["v0"])

    return b.box_steps(name, height=THICK, profile=profile) + [plate_made]


# -- input --------------------------------------------------------------------------------
def type_now(widget, text):
    """Type into a box at once: no click (a click waits for the pace of a hand) and no turn of
    the event loop between the keys, so the box gets its text in the state the test drove the
    dialog to."""
    widget.setFocus()
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(widget, text)


def choose_set(panel, index):
    """Make selection set `index` the current one with the keyboard (the list takes Up / Down
    as a person's arrow keys; a click would wait for the pace of a hand)."""
    rows = panel.rows
    rows.setFocus()
    key = QtCore.Qt.Key_Up if index < rows.currentRow() else QtCore.Qt.Key_Down
    for _ in range(abs(index - rows.currentRow())):
        QtTest.QTest.keyClick(rows, key)


def drive(panel, gap):
    """Bring the dialog to the moment of the second size (see the module's gaps): its preview
    timer is fired now, its search stepped here. Nothing waits for time."""
    if gap == 0:
        return True
    if gap == TRIED:
        _forget_tries()
    panel.settle_now()  # the preview waiting for the typing to rest runs now
    QtWidgets.QApplication.processEvents()
    if gap == TRIED:
        waits = panel._beside is not None and panel.limits.note == value_limits.TRYING
        return h.check("gap %d: the first size is being tried" % gap, waits, (red(panel), panel.limits.note))
    until = time.monotonic() + 60  # (against a hang of the other program)
    while panel._beside is not None and time.monotonic() < until:
        panel._beside._look()  # (no turn of the event loop: the search it starts is not to run on)
        time.sleep(0.002)  # wait primitive: until the program beside this one has answered
    if not h.check(
        "gap %d: the preview refused the first size and its search started" % gap,
        panel._limit_searching(),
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
        h.caught_up(panel, "the first size held at its limit to be previewed")
    return True


def _forget_tries():
    """No size was tried in the program beside this one yet."""
    for known in (tries_outside._FATE, blend_beside._TOLD, fillet_sets._FAILED, fillet_sets._RESULTS):
        known.clear()


# -- what the dialog shows -------------------------------------------------------------------
def note(panel):
    return panel.limit_label.text() if panel.limit_label.isVisible() else ""


def red(panel):
    return panel.message.text()


def ok_button():
    from fission180 import taskui

    return taskui.dialog_button("accept", enabled_only=False)


def ok_enabled():
    button = ok_button()
    return button is not None and button.isEnabled()


def size(panel, row, what):
    data = panel.spec["sets"][row]
    if what.startswith("pt"):
        return float(data["points"][int(what[2:])][1])
    return float(data[what])


def fits(panel, row, what, value):
    """The step builds with (row, what) at `value` and every other size as the dialog has it
    (the dialog's own check: the one its preview, its search and OK use)."""
    try:
        return bool(panel._limit_works(row, what)(value))
    except Exception:
        return False


def mm(value):
    return "%.2f mm" % value


def step_sizes(step):
    """[set] of the finished step's sizes (FreeCAD's step or Fission 180's own)."""
    if f2.is_sets(step):
        return f2.spec_of(step)["sets"]
    if step.TypeId == "PartDesign::Chamfer":
        return [
            {"distance": step.Size.Value, "distance2": step.Size2.Value, "angle": step.Angle.Value}
        ]
    return [{"radius": step.Radius.Value}]


def step_size(sets, row, what):
    data = sets[row]
    if what.startswith("pt"):
        return float(data["points"][int(what[2:])][1])
    return float(data[what])


# -- the cases ----------------------------------------------------------------------------------
class Case:
    """One pair of sizes typed one after the other.

    a, b: (set, value name, how the dialog names it, the field of the panel, text typed);
    b may be the same size as a (typed twice). `both`: the second is past what fits too.
    setup(panel): the type chosen (and more picks) once the front edge is picked; more(panel):
    a step after it (the second set's edge). removed(sizes): the volume the step takes, or
    None (only "less than the plate")."""

    def __init__(self, tag, command, a, b, setup, removed=None, more=None, both=False, gaps=GAPS):
        self.tag, self.command, self.a, self.b = tag, command, a, b
        self.setup, self.more, self.removed, self.both, self.gaps = setup, more, removed, both, gaps

    @property
    def same(self):
        return self.a[:2] == self.b[:2]


def round_of(case, gap):
    tag = "%s, gap %d" % (case.tag, gap)
    (row_a, what_a, name_a, field_a, typed_a) = case.a
    (row_b, what_b, name_b, field_b, typed_b) = case.b

    def start():
        Gui.Selection.clearSelection()
        h.fit()
        h.ribbon(case.command)

    def pick():
        h.click_edge(FRONT)

    def setup():
        p = b.blend_panel()
        if h.check("%s: the front edge picked" % tag, p is not None and len(p.refs) == 1):
            case.setup(p)

    def more():
        p = b.blend_panel()
        if p is not None and case.more is not None:
            case.more(p)

    def race():
        p = b.blend_panel()
        if p is None:
            h.check("%s: the dialog" % tag, False)
            return
        s["before_b"] = size(p, row_b, what_b)
        if p.active != row_a:
            choose_set(p, row_a)
        b.type_into(field_a(p).widget, typed_a)
        QtTest.QTest.keyClick(field_a(p).widget, QtCore.Qt.Key_Tab)
        if not drive(p, gap):
            return
        if gap == 3:
            held = size(p, row_a, what_a)
            s["held_before"] = held
            h.check(
                "%s: held before the second size, and said" % tag,
                held < float(typed_a)
                and note(p) == "%s mm does not fit: limited to %s" % (typed_a, mm(held))
                and red(p) == "",
                (held, note(p), red(p)),
            )
        if p.active != row_b:
            choose_set(p, row_b)
        type_now(field_b(p).widget, typed_b)

    def look():
        p = b.blend_panel()
        if p is None:
            h.check("%s: the dialog after the race" % tag, False)
            return
        a_now, b_now = size(p, row_a, what_a), size(p, row_b, what_b)
        s["shown"] = (a_now, b_now)
        h.check("%s: no red text" % tag, red(p) == "", red(p))
        if case.same:
            h.check("%s: held below the number typed" % tag, a_now < float(typed_b), a_now)
        else:
            h.check("%s: the first size held below 50" % tag, a_now < float(typed_a), a_now)
            if case.both:
                h.check("%s: the second held too" % tag, b_now < float(typed_b), b_now)
            else:
                h.check("%s: the second as typed" % tag, b_now == float(typed_b), b_now)
        if gap == 3 and not case.same:
            h.check(
                "%s: the first stays where it was held" % tag,
                a_now == s.get("held_before"),
                (a_now, s.get("held_before")),
            )
        else:
            # the largest that fits with the other size as it is now
            step = 0.1 if what_a == "angle" else 0.01
            h.check(
                "%s: the largest that fits" % tag,
                fits(p, row_a, what_a, a_now) and not fits(p, row_a, what_a, a_now + 10 * step),
                a_now,
            )
        if case.both:
            h.check(
                "%s: the second the largest that fits" % tag,
                fits(p, row_b, what_b, b_now) and not fits(p, row_b, what_b, b_now + 0.1),
                b_now,
            )
        h.check("%s: what the note says" % tag, note(p) == expected_note(a_now, b_now), note(p))
        boxes = []
        for row, what, field in ((row_a, what_a, field_a), (row_b, what_b, field_b)):
            # (a box still being typed in keeps what is typed until it is left: OK, Tab)
            if row == p.active and field(p).raw is None:
                boxes.append((field(p).value(), size(p, row, what)))
        h.check(
            "%s: the boxes show the sizes used" % tag,
            all(abs(x - y) < 1e-9 for x, y in boxes),
            boxes,
        )
        h.check("%s: OK is not greyed" % tag, ok_enabled())
        h.shot("race-%s-%d" % (case.tag.replace(" ", "-"), gap))
        h.task_button("OK")

    def expected_note(a_now, b_now):
        if case.same:
            return "%s mm does not fit: limited to %s" % (typed_b, mm(a_now))
        line_a = "%s mm does not fit: limited to %s" % (typed_a, mm(a_now))
        line_b = "%s mm does not fit: limited to %s" % (typed_b, mm(b_now))
        if gap == 3:
            # held before the second size was typed: its note went with that edit (a note is
            # about the inputs it was made for), unless the second size kept its value
            if case.both:
                return line_b
            return line_a if float(typed_b) == s.get("before_b") else ""
        if case.both:
            return "%s: %s\n%s: %s" % (name_a, line_a, name_b, line_b)
        return "%s: %s" % (name_a, line_a)

    def made():
        p = b.blend_panel()
        h.check(
            "%s: OK made it" % tag,
            p is None and not Gui.Control.activeDialog(),
            p and (red(p), note(p)),
        )
        steps = f2.steps()
        if not h.check("%s: one step" % tag, len(steps) == 1, steps):
            return
        sets = step_sizes(steps[0])
        made_sizes = (step_size(sets, row_a, what_a), step_size(sets, row_b, what_b))
        h.check(
            "%s: the sizes the dialog showed" % tag,
            all(abs(x - y) < 1e-9 for x, y in zip(made_sizes, s["shown"])),
            (made_sizes, s["shown"]),
        )
        v = h.solid_volume()
        if case.removed is not None:
            want = s["v0"] - case.removed(*s["shown"])
            h.check("%s: the volume" % tag, b.close(v, want, 1e-5), (v, want))
        else:
            h.check("%s: smaller than the plate" % tag, v < s["v0"] - 1.0, v)
        h.check("%s: valid solid" % tag, h.body().Shape.isValid())
        h.check("%s: nothing in the Report view" % tag, not b.report_has_kernel_errors())
        h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)

    def undone():
        h.check(
            "%s: Ctrl+Z" % tag, b.close(h.solid_volume(), s["v0"]) and not f2.steps(), f2.steps()
        )

    steps = [start, pick, setup] + ([more] if case.more is not None else [])
    for fn, name in ((race, "race"), (look, "look"), (made, "made"), (undone, "undone")):
        fn.__name__ = "%s_%s_%d" % (name, case.tag.replace(" ", "_"), gap)
    return steps + [race, look, made, undone]


def spandrel_area(d1, d2=None):
    """The cross-section a round on a 90 degree edge takes (a quarter ellipse for two
    distances)."""
    return (1.0 - math.pi / 4.0) * d1 * (d1 if d2 is None else d2)
