# SPDX-License-Identifier: LGPL-2.1-or-later
"""Several values of a size-limited dialog edited before its preview caught up (the Fillet /
Chamfer dialog's race of 2026-12-16, test_blend_typing_race, in the dialogs that share
value_limits.LimitedValues: Extrude, Shell, Draft, Primitives, Pipe, Thicken, Press Pull).

Shell, Both: Inside 50, Tab, and Outside 2 within a moment. The search for the inside wall's
limit was dropped once the outside wall changed (its inputs had changed), and the refusal of
(50, 2) was then looked at on the outside wall alone, typed last, with the inside wall still
at 50: no outside wall fits that, "no limit" was kept, the red text stayed ("A 50 mm inside
wall is too thick"), the box kept 50 and OK did nothing. Extrude, Two Sides: Taper Angle -60,
Tab, the other side's 5 before the preview ran: the same, at once ("BRep_API: command not
done" in red).

LimitedValues now keeps every value edited since the last preview that worked and looks at
them in the order they were edited (value_limits.next_limit), each with the others as they are,
then each with the other values edited back at the last preview that worked. TwoValues below is
a dialog with two values and a made-up kernel: type() is a number typed in a box, preview() its
preview timer (Shell's way: the search in the Background, one build per step; Extrude's way:
at_once, the search inside the preview), settle() the event loop until nothing is left to do.
Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import value_limits as vl  # noqa: E402

NAMES = {"a": "Inside Thickness", "b": "Outside Thickness", "c": "Taper Angle"}
GAPS = (0, 1, 2, 3)


class FakeTimer:
    """A QTimer run by hand."""

    def __init__(self):
        self.running = False
        self.interval = 0

    def setInterval(self, ms):
        self.interval = ms

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def isActive(self):
        return self.running


class FakeLabel:
    def __init__(self):
        self._text = ""

    def setText(self, text):
        self._text = text

    def text(self):
        return self._text


def start_by_hand(job):
    """Background.start() without Qt: the test steps the job itself."""
    job.timer = FakeTimer()
    vl.busy(job)
    job.timer.start()


class TwoValues(vl.LimitedValues):
    """A dialog with values "a" and "b" (and more), a made-up kernel `fits(values)`, and
    Shell's preview (Background search) or, `at_once`, Extrude's (the search in the preview)."""

    PAUSE_MS = 200

    def __init__(self, fits, values, at_once=False, in_use=None):
        self.limit_init()
        self.fits = fits
        self.at_once = at_once
        self.options = dict(values)
        self.picks = ("Face6",)
        self.in_use = in_use or (lambda what: True)
        self._timer = FakeTimer()
        self._closed = False
        self.error = None
        self.message = FakeLabel()
        self.builds = 0
        self.previews = 0
        self.ok_calls = []  # limit_ok_allow(on, reason) as the dialog's OK saw it
        self.formulas = set()
        assert fits(self.options)
        self.preview()  # the dialog opens with a preview that works

    # -- what the dialog gives LimitedValues ----------------------------------------------
    def limit_key(self, what):
        others = {k: v for k, v in self.options.items() if k != what}
        return vl.make_key("two", self.picks, others, what)

    def limit_works(self, what):
        options = dict(self.options)

        def works(value):
            trial = dict(options)
            trial[what] = value
            self.builds += 1
            if not self.fits(trial):
                raise ValueError("too thick")
            return True

        return works

    def limit_value(self, what):
        return float(self.options[what])

    def limit_set(self, what, value):
        self.options[what] = value

    def limit_name(self, what):
        return NAMES[what]

    def limit_in_use(self, what):
        return self.in_use(what)

    def limit_unit(self, what):
        return "deg" if what == "c" else "mm"

    def last_moved(self):
        return -1e9

    def _rest_needed(self):
        return 0.2

    def schedule(self, settle=False):
        self.limit_ok_allow(True)
        self._timer.start()

    def show_status(self):
        self.message.setText("⚠ " + self.error if self.error else "")
        self.limit_ok_state()

    def limit_ok_allow(self, on=True, reason=""):
        self.ok_calls.append((on, reason))

    # -- what the person does --------------------------------------------------------------
    def type(self, what, value, source="typed"):
        """A number typed in a box (or dragged, or a formula's value)."""
        if source == "formula":
            self.formulas.add(what)
        else:
            self.formulas.discard(what)
        self.options[what] = self.limit_edit(what, float(value), source)
        self.schedule()

    # -- the dialog ------------------------------------------------------------------------
    def reason(self):
        return "A wall of %s is too thick for this part." % ", ".join(
            "%s %g" % (k, self.options[k]) for k in sorted(self.options)
        )

    def preview(self):
        """The preview timer fired: "ok", "error", "later" (a search runs), "waits"."""
        self._timer.stop()
        if self.limit_waits():
            return "waits"
        self.previews += 1
        for _ in range(10):
            if self.fits(self.options):
                self.error = None
                self.limit_good()
                self.show_status()
                return "ok"
            reason = self.reason()
            if self.at_once:
                held = "again" if self.limit_refused(reason) else None
            else:
                held = self.limit_refuse(reason)
            if held == "again":
                continue  # one value held: preview again (Shell: _preview_exact again)
            if held == "later":
                return "later"
            self.error = reason
            self.show_status()
            return "error"
        raise AssertionError("the preview never settled")

    def job(self):
        return self._limit_job if self.limit_searching() else None

    def settle(self):
        """The event loop until nothing is left: the search's builds, then its preview."""
        for _ in range(500):
            job = self.job()
            if job is not None:
                job._tick()
                continue
            if self._timer.running:
                self.preview()
                continue
            return
        raise AssertionError("never settled")

    def ok(self):
        """OK: a search still running ends now, a refused value is searched at once."""
        self.limit_accept()
        try:
            self._timer.stop()
            return self.preview()
        finally:
            self.limit_accepted()


def independent(edge_a=9.99, edge_b=None):
    """Each value fits up to its own edge whatever the other one is (Shell: the inside wall
    stops at the bottom; Extrude: each side's taper)."""

    def fits(values):
        if values["a"] > edge_a + 1e-9:
            return False
        return edge_b is None or values["b"] <= edge_b + 1e-9

    return fits


def typed_note(typed, limit, unit="mm"):
    return vl.note_typed(typed, limit, unit)


class Base(unittest.TestCase):
    def setUp(self):
        self._start = vl.Background.start
        vl.Background.start = start_by_hand
        self._input = vl.Background._typing
        vl.Background._typing = lambda job: False  # (no keys pressed: the clock never waits)

    def tearDown(self):
        vl.Background.start = self._start
        vl.Background._typing = self._input
        vl._WORKING.clear()

    def race(self, dialog, first, second, gap):
        """`first` (name, value) typed, the gap, `second` typed (see the module)."""
        dialog.type(*first)
        if gap >= 1:
            answer = dialog.preview()
            if dialog.at_once:
                self.assertIn(answer, ("ok", "error"))  # the search ran in the preview
            else:
                self.assertEqual(answer, "later")  # the search started in the background
                if gap == 2:
                    job = dialog.job()
                    for _ in range(3):
                        job.step()
                    self.assertFalse(job.done)
                if gap == 3:
                    dialog.settle()
        dialog.type(*second)
        dialog.settle()


class Independent(Base):
    """Inside 50, then Outside 2 (Shell, Both); Taper -60, then the other side's 5 (Extrude)."""

    def check(self, at_once, gaps):
        for gap in gaps:
            with self.subTest(gap=gap, at_once=at_once):
                d = TwoValues(independent(), {"a": 1.0, "b": 1.0}, at_once=at_once)
                self.race(d, ("a", 50.0), ("b", 2.0), gap)
                self.assertEqual(d.options, {"a": 9.99, "b": 2.0})
                self.assertIsNone(d.error)
                self.assertEqual(d.message.text(), "")
                if gap == 3 and not at_once:
                    # held before the second value was typed: its note went with that edit
                    self.assertEqual(d.limits.note, "")
                elif gap == 3:
                    self.assertEqual(d.limits.note, "")
                else:
                    self.assertEqual(d.limits.note, "Inside Thickness: " + typed_note(50.0, 9.99))
                self.assertFalse(d.limit_searching())
                self.assertFalse(vl.working())
                self.assertEqual(d.ok(), "ok")  # OK makes what the boxes show
                self.assertEqual(d.options, {"a": 9.99, "b": 2.0})
                self.assertNotIn(False, [on for on, _r in d.ok_calls])  # OK never greyed

    def test_background(self):
        self.check(False, GAPS)

    def test_at_once(self):
        self.check(True, (0, 3))

    def test_the_old_flow_lost_it(self):
        """What the dialog did before: the refusal looked at the value typed last alone (the
        outside wall, with the inside one still at 50), which no value of it cures."""
        d = TwoValues(independent(), {"a": 1.0, "b": 1.0})
        d.type("a", 50.0)
        d.type("b", 2.0)
        key = d.limit_key("b")
        self.assertEqual(
            vl.run_steps(d.limits.find_steps(key, d.limit_works("b"), 2.0, 0.01, unit="mm")),
            None,
        )

    def test_the_search_is_cut_off_by_the_other_value(self):
        """The search of the inside wall was made with the outside wall's old value: it ends
        when the outside wall is typed, and the refusal that comes next looks at both."""
        d = TwoValues(independent(), {"a": 1.0, "b": 1.0})
        d.type("a", 50.0)
        self.assertEqual(d.preview(), "later")
        job = d.job()
        d.type("b", 2.0)
        self.assertTrue(job.done)
        self.assertIsNone(d.job())
        self.assertEqual(d.preview(), "later")  # a new search, with the outside wall now
        self.assertEqual(d.job().what, "a")
        d.settle()
        self.assertEqual(d.options, {"a": 9.99, "b": 2.0})

    def test_ok_in_the_race(self):
        """OK pressed right after the second value (no preview yet): one press makes it."""
        for at_once in (False, True):
            d = TwoValues(independent(), {"a": 1.0, "b": 1.0}, at_once=at_once)
            d.type("a", 50.0)
            d.type("b", 2.0)
            self.assertEqual(d.ok(), "ok")
            self.assertEqual(d.options, {"a": 9.99, "b": 2.0})


class Both(Base):
    """Both values past what fits (Extrude: Taper -60 and the other side's -70): each held, one
    after the other, the note names both."""

    def test_both_held(self):
        for at_once, gaps in ((False, GAPS), (True, (0, 3))):
            for gap in gaps:
                with self.subTest(gap=gap, at_once=at_once):
                    d = TwoValues(independent(9.99, 7.5), {"a": 1.0, "b": 1.0}, at_once)
                    self.race(d, ("a", 50.0), ("b", 150.0), gap)
                    self.assertEqual(d.options, {"a": 9.99, "b": 7.5})
                    self.assertIsNone(d.error)
                    if gap == 3:
                        self.assertEqual(d.limits.note, typed_note(150.0, 7.5))
                    else:
                        self.assertEqual(
                            d.limits.note,
                            "Inside Thickness: %s\nOutside Thickness: %s"
                            % (typed_note(50.0, 9.99), typed_note(150.0, 7.5)),
                        )
                    self.assertEqual(d.ok(), "ok")

    def test_the_second_typed_first_in_the_note(self):
        d = TwoValues(independent(9.99, 7.5), {"a": 1.0, "b": 1.0})
        self.race(d, ("b", 150.0), ("a", 50.0), 0)
        self.assertEqual(
            d.limits.note,
            "Outside Thickness: %s\nInside Thickness: %s"
            % (typed_note(150.0, 7.5), typed_note(50.0, 9.99)),
        )


class SameBox(Base):
    def test_typed_twice(self):
        for at_once, gaps in ((False, GAPS), (True, (0, 3))):
            for gap in gaps:
                with self.subTest(gap=gap, at_once=at_once):
                    d = TwoValues(independent(), {"a": 1.0, "b": 1.0}, at_once)
                    self.race(d, ("a", 50.0), ("a", 40.0), gap)
                    self.assertEqual(d.options["a"], 9.99)
                    self.assertEqual(d.limits.note, typed_note(40.0, 9.99))


class Dependent(Base):
    """A limit that depends on the other value (a torus: its diameter under the inner one):
    the value typed first is held with the other one as it is now."""

    @staticmethod
    def fits(values):
        return values["a"] < values["b"] - 1e-9

    def test_held_with_the_other_as_it_is(self):
        for at_once, gaps in ((False, GAPS), (True, (0, 3))):
            for gap in gaps:
                with self.subTest(gap=gap, at_once=at_once):
                    d = TwoValues(self.fits, {"a": 10.0, "b": 20.0}, at_once)
                    self.race(d, ("a", 50.0), ("b", 30.0), gap)
                    if gap == 3:
                        # held at 19.99 (with 20) before 30 was typed: it fits with 30 too
                        self.assertEqual(d.options, {"a": 19.99, "b": 30.0})
                    else:
                        self.assertEqual(d.options, {"a": 29.99, "b": 30.0})
                    self.assertIsNone(d.error)


class NotTheCause(Base):
    """A value edited that fits is never held lower: the refusal is about the other one."""

    def test_no_made_up_limit_with_the_others_put_back(self):
        # b's own limit: 7.5; a fits up to 9.99, typed 5 (fits). b typed 150: held at 7.5,
        # a stays 5 (it was looked at with b put back: it fits there, nothing to hold)
        for at_once in (False, True):
            d = TwoValues(independent(9.99, 7.5), {"a": 1.0, "b": 1.0}, at_once)
            self.race(d, ("a", 5.0), ("b", 150.0), 0)
            self.assertEqual(d.options, {"a": 5.0, "b": 7.5})
            self.assertEqual(d.limits.note, typed_note(150.0, 7.5))

    def test_a_value_within_its_known_limit_is_not_raised(self):
        # a's limit with these inputs is known (9.99); a = 5 typed with b refused: a is
        # within what fits, never "held" at a limit above it
        d = TwoValues(independent(9.99, 7.5), {"a": 1.0, "b": 1.0})
        d.type("a", 50.0)
        d.settle()
        self.assertEqual(d.options["a"], 9.99)
        d.type("a", 5.0)
        d.type("b", 150.0)
        d.settle()
        self.assertEqual(d.options, {"a": 5.0, "b": 7.5})

    def test_a_value_not_in_use_is_never_held(self):
        # side two's taper edited, then the extrude made one-sided: never "held" for side one
        use = {"b": True}
        d = TwoValues(independent(9.99), {"a": 1.0, "b": 1.0}, in_use=lambda w: use.get(w, True))
        d.type("b", 3.0)
        use["b"] = False
        d.type("a", 50.0)
        d.settle()
        self.assertEqual(d.options, {"a": 9.99, "b": 3.0})


class CountTypedAfter(Base):
    """A value with no limit (a gear's Number of Teeth: a whole number, never held) typed right
    after a value that does not fit: the first is still held, found with the count as it is
    now (Gear: Hole Diameter 60, Tab, Number of Teeth 30; the hole of a 2 mm module gear may
    reach the root circle less a module: 2 (teeth - 3.5))."""

    @staticmethod
    def fits(values):
        return values["a"] <= 2.0 * (values["n"] - 3.5) + 1e-9

    def count(self, d, value):
        """The count typed: never held (primitives_ui._typed: NO_LIMIT_KEYS)."""
        d.options["n"] = float(value)
        d.limit_forget()
        d.schedule()

    def test_held_with_the_count_as_it_is(self):
        for at_once, gaps in ((False, GAPS), (True, (0, 3))):
            for gap in gaps:
                with self.subTest(gap=gap, at_once=at_once):
                    d = TwoValues(self.fits, {"a": 10.0, "n": 24.0}, at_once)
                    d.type("a", 60.0)
                    if gap >= 1:
                        d.preview()
                        if gap == 2:
                            for _ in range(3):
                                d.job().step()
                        if gap == 3:
                            d.settle()
                    self.count(d, 30)
                    self.assertIsNone(d.job())  # a search with the old count is cut off
                    d.settle()
                    if gap == 3:
                        # held at 41 (24 teeth) before the count was typed: it fits 30 too
                        self.assertEqual(d.options, {"a": 41.0, "n": 30.0})
                        self.assertEqual(d.limits.note, "")
                    else:
                        self.assertEqual(d.options, {"a": 53.0, "n": 30.0})
                        # (the count was typed last: the hole's note names it)
                        self.assertEqual(
                            d.limits.note, "Inside Thickness: " + typed_note(60.0, 53.0)
                        )
                    self.assertIsNone(d.error)

    def test_a_count_that_fits_nothing(self):
        # 3 teeth: no hole fits (a spur gear needs more): the refusal stays, OK greyed
        d = TwoValues(self.fits, {"a": 10.0, "n": 24.0})
        d.type("a", 60.0)
        self.count(d, 3)
        d.settle()
        self.assertEqual(d.options, {"a": 60.0, "n": 3.0})
        self.assertTrue(d.message.text().startswith("⚠ "))
        self.assertEqual(d.ok_calls[-1][0], False)

    def test_a_count_alone_keeps_ok(self):
        # nothing edited before the count: the refusal is about it alone (explained, OK kept)
        d = TwoValues(self.fits, {"a": 10.0, "n": 24.0})
        self.count(d, 3)
        d.settle()
        self.assertTrue(d.message.text().startswith("⚠ "))
        self.assertNotIn(False, [on for on, _r in d.ok_calls])


class NothingFits(Base):
    """A kernel that fits nothing once the values change: the refusal stays, the values are
    never changed, OK is greyed with the reason (limit_ok_state) until something changes."""

    def test_refusal_stays_and_ok_greyed(self):
        for at_once in (False, True):
            with self.subTest(at_once=at_once):
                d = TwoValues(
                    lambda v: v["a"] <= 1.0 and v["b"] <= 1.0, {"a": 1.0, "b": 1.0}, at_once
                )
                d.fits = lambda v: v == {"a": 1.0, "b": 1.0}  # only the start fits
                self.race(d, ("a", 50.0), ("b", 2.0), 0)
                self.assertEqual(d.options, {"a": 50.0, "b": 2.0})  # never changed
                self.assertEqual(d.limits.note, "")
                self.assertEqual(d.message.text(), "⚠ " + d.reason())
                self.assertEqual(d.ok_calls[-1], (False, "⚠ " + d.reason()))
                # OK pressed anyway (Enter): the same refusal, nothing changed
                self.assertEqual(d.ok(), "error")
                self.assertEqual(d.options, {"a": 50.0, "b": 2.0})
                self.assertEqual(d.ok_calls[-1][0], False)
                # a value typed gives OK back at once
                d.type("a", 1.0)
                self.assertEqual(d.ok_calls[-1], (True, ""))

    def test_not_greyed_while_something_is_still_to_come(self):
        d = TwoValues(lambda v: v == {"a": 1.0, "b": 1.0}, {"a": 1.0, "b": 1.0})
        self.race(d, ("a", 50.0), ("b", 2.0), 0)
        self.assertEqual(d.ok_calls[-1][0], False)
        d._timer.start()  # a preview waiting (a change came)
        d.limit_ok_state()
        self.assertEqual(d.ok_calls[-1][0], True)
        d._timer.stop()
        d.limit_ok_state()
        self.assertEqual(d.ok_calls[-1][0], False)
        d.options["b"] = 3.0  # (another input now: that refusal was about the one before)
        d.limit_ok_state()
        self.assertEqual(d.ok_calls[-1][0], True)

    def test_a_formula_keeps_ok(self):
        # a value from a formula is never rewritten: OK keeps explaining why it waits
        d = TwoValues(lambda v: v == {"a": 1.0, "b": 1.0}, {"a": 1.0, "b": 1.0})
        d.type("a", 50.0)
        d.type("b", 2.0, "formula")
        d.settle()
        self.assertEqual(d.message.text(), "⚠ " + d.reason())
        self.assertNotIn(False, [on for on, _r in d.ok_calls])

    def test_a_refusal_with_nothing_edited_keeps_ok(self):
        # (Extrude: the distance dragged under a taper typed before: not held, explained)
        d = TwoValues(independent(), {"a": 5.0, "b": 1.0})
        d.picks = ("Face6", "Face2")
        d.fits = independent(4.0)
        d._timer.start()
        d.settle()
        self.assertTrue(d.message.text().startswith("⚠ "))
        self.assertNotIn(False, [on for on, _r in d.ok_calls])


class Unchanged(Base):
    """The flows of one value are what they were (test_value_limits has the rest)."""

    def test_one_value_typed(self):
        for at_once in (False, True):
            d = TwoValues(independent(), {"a": 1.0, "b": 1.0}, at_once)
            d.type("a", 50.0)
            d.settle()
            self.assertEqual(d.options["a"], 9.99)
            self.assertEqual(d.limits.note, typed_note(50.0, 9.99))
            d.type("a", 2.0)
            d.settle()
            self.assertEqual(d.limits.note, "")

    def test_the_note_goes_with_its_inputs(self):
        d = TwoValues(independent(), {"a": 1.0, "b": 1.0})
        self.race(d, ("a", 50.0), ("b", 2.0), 0)
        self.assertTrue(d.limits.note)
        d.picks = ("Face6", "flipped")
        self.assertEqual(d.limits.note, "")

    def test_no_note_left_for_another_edit(self):
        # both held, then a third edit (a again, fits): the note is about it (none)
        d = TwoValues(independent(9.99, 7.5), {"a": 1.0, "b": 1.0})
        self.race(d, ("a", 50.0), ("b", 150.0), 0)
        d.type("a", 3.0)
        d.settle()
        self.assertEqual(d.limits.note, "")
        self.assertEqual(d.options, {"a": 3.0, "b": 7.5})


class Compose(unittest.TestCase):
    def test_limit_with_puts_the_values_back(self):
        d = TwoValues.__new__(TwoValues)
        d.options = {"a": 1.0, "b": 2.0}
        seen = d.limit_with({"a": 5.0, "z": 3.0}, lambda: dict(d.options))
        self.assertEqual(seen, {"a": 5.0, "b": 2.0, "z": 3.0})
        self.assertEqual(d.options, {"a": 1.0, "b": 2.0})

    def test_limit_with_puts_them_back_after_an_error(self):
        d = TwoValues.__new__(TwoValues)
        d.options = {"a": 1.0}

        def fails():
            raise ValueError("no")

        with self.assertRaises(ValueError):
            d.limit_with({"a": 5.0}, fails)
        self.assertEqual(d.options, {"a": 1.0})


if __name__ == "__main__":
    unittest.main()
