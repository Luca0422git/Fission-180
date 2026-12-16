# SPDX-License-Identifier: LGPL-2.1-or-later
"""Several sizes of a Fillet / Chamfer edited before the preview caught up (the independent
verifier, 2026-12-16): Distance 50, Tab, and within 0.3 s Distance 2 = 2 in a Two Distances
chamfer of a 5 mm plate. The search for Distance's limit was cut off by the second edit, the
refusal of (50, 2) was then searched on Distance 2 alone with Distance still at 50 (nothing of
Distance 2 fits that), the refusal stayed ("Distance 50 mm is too big here"), the box kept 50
and OK did nothing.

The dialog (fillet_ui.BlendPanel._limit_refused) now looks at every size edited since the
last preview that worked, in the order they were edited, each with the others as they are
(value_limits.next_limit), then, when none can be held that way, each with the other edited
sizes back at the last sizes that worked. RaceDialog below is that flow without FreeCAD: the
same Limiter, next_limit and compose_note, a search that runs one build per step (Background)
and is cut off by another size's edit, as the dialog's is. Runs without FreeCAD."""

import collections
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import value_limits as vl  # noqa: E402

NAMES = {"d1": "Distance 1", "d2": "Distance 2", "angle": "Angle"}
SMALLEST = 0.1  # fillet_ui.MIN_DRAG


class RaceDialog:
    """The refusal flow of fillet_ui.BlendPanel with a made-up kernel `fits(sizes)`: type()
    is a number typed in a box, preview() the dialog's preview timer, step(n) n builds of the
    search running in the background, settle() the event loop until nothing is left to do."""

    def __init__(self, fits, sizes, units=None):
        self.fits = fits
        self.sizes = dict(sizes)
        self.ok = dict(sizes)  # the sizes of the last preview that worked
        self.units = units or {}
        self.edits = collections.OrderedDict()  # name -> source, in the order first edited
        self.held = collections.OrderedDict()  # name -> its note, since the last edit
        self.limits = vl.Limiter()
        self.job = None  # (generator, name, value, progress, inputs at its start, others)
        self.error = None
        self.last = None
        self.builds = 0
        assert self.fits(self.sizes)

    # -- what the person does ------------------------------------------------------------
    def type(self, name, value, source="typed"):
        self.sizes[name] = float(value)
        self.edits[name] = source
        self.last = name
        self.held.clear()
        self.error = None
        if self.job is not None:  # _limit_stale
            fails = self.job[3].get("fails", self.job[2])
            if not (self.job[1] == name and value - fails >= -1e-12):
                self.job = None  # cut off (another size: it was made with that one's old value)

    # -- the dialog ------------------------------------------------------------------------
    def unit(self, name):
        return self.units.get(name, "mm")

    def key(self, name, sizes, also=()):
        return vl.make_key(sorted((k, v) for k, v in sizes.items() if k != name and k not in also))

    def works_with(self, name, sizes):
        def works(value):
            trial = dict(sizes)
            trial[name] = value
            self.builds += 1
            return self.fits(trial)

        return works

    def preview(self):
        """True when it worked; None while a search runs; False for a refusal that stays."""
        if self.job is not None:
            return None
        if self.fits(self.sizes):
            self.edits.clear()
            self.ok = dict(self.sizes)
            self.error = None
            return True
        if self.refused():
            return None if self.job is not None else self.preview()
        self.error = "too big: %s" % ", ".join(
            "%s %g" % (n, self.sizes[n]) for n in sorted(self.sizes)
        )
        return False

    def refused(self):
        pending = [n for n, source in self.edits.items() if source != "formula"]
        if not pending:
            return False

        def look(name, back):
            sizes, others = dict(self.sizes), []
            if back:
                others = [n for n in pending if n != name]
                if not others:
                    return "skip", None
                for other in others:
                    sizes[other] = self.ok[other]
            value = self.sizes[name]
            key = self.key(name, sizes)
            if value <= SMALLEST:
                return "skip", None
            answered, limit = self.limits.cached(key, value, SMALLEST)
            if not answered:
                progress = {}
                steps = self.limits.find_steps(
                    key,
                    self.works_with(name, sizes),
                    value,
                    SMALLEST,
                    unit=self.unit(name),
                    progress=progress,
                )
                start = self.key(name, self.sizes, also=others)
                self.job = (steps, name, value, progress, start, others, key)
                return "search", None
            if limit is None or value - limit <= 1e-12:
                return "none", None
            return "hold", (key, value, limit)

        found = vl.next_limit(pending, look)
        if found is None:
            return False
        name, _back, answer, detail = found
        if answer == "hold":
            self.hold(name, *detail)
        return True

    def hold(self, name, key, value, limit):
        self.edits.pop(name, None)
        typed = True
        self.held[name] = self.limits.text(key, value, limit, typed, self.unit(name))
        self.sizes[name] = limit

    def note(self):
        return vl.compose_note([(NAMES.get(n, n), t, n == self.last) for n, t in self.held.items()])

    def step(self, count=1):
        """`count` builds of the search running (Background.step)."""
        for _ in range(count):
            if self.job is None:
                return
            try:
                next(self.job[0])
            except StopIteration as stop:
                self.ended(stop.value)

    def ended(self, limit):
        _steps, name, _value, _progress, start, others, key = self.job
        self.job = None
        if limit is not None and self.key(name, self.sizes, also=others) == start:
            now = self.sizes[name]
            if now - limit > 1e-12:
                self.hold(name, key, now, limit)
        self.preview()

    def settle(self):
        for _ in range(500):
            if self.job is not None:
                self.step()
                continue
            result = self.preview()
            if result is not None:
                return result
        raise AssertionError("never settled")


def plate(sizes):
    """A Two Distances chamfer on the top front edge of a 100 x 100 x 5 plate: Distance 1
    runs down the 5 mm front face, Distance 2 over the 100 mm deep top."""
    return 0 < sizes["d1"] <= 5.0 and 0 < sizes["d2"] <= 100.0


def shared(sizes):
    """Two sizes that share one 10 mm face (each fits only with the other small)."""
    return 0 < sizes["d1"] and 0 < sizes["d2"] and sizes["d1"] + sizes["d2"] <= 10.0


def angled(sizes):
    """Distance and Angle on the plate: the distance runs over the top, the bevel's other leg
    (distance x tan(angle)) down the 5 mm front face."""
    d, a = sizes["d1"], sizes["angle"]
    return 0 < d <= 100.0 and 0 < a < 90 and d * math.tan(math.radians(a)) <= 5.0 + 1e-9


class NextLimit(unittest.TestCase):
    def test_first_edited_first(self):
        seen = []

        def look(name, back):
            seen.append((name, back))
            return ("hold", 5.0) if name == "a" else ("none", None)

        self.assertEqual(vl.next_limit(["a", "b"], look), ("a", False, "hold", 5.0))
        self.assertEqual(seen, [("a", False)])

    def test_a_size_that_cannot_be_held_is_passed_over(self):
        seen = []

        def look(name, back):
            seen.append((name, back))
            return ("search", None) if name == "b" else ("none", None)

        self.assertEqual(vl.next_limit(["a", "b"], look), ("b", False, "search", None))
        self.assertEqual(seen, [("a", False), ("b", False)])

    def test_others_back_only_when_none_holds_as_they_are(self):
        seen = []

        def look(name, back):
            seen.append((name, back))
            return ("hold", 1.0) if back and name == "b" else ("none", None)

        self.assertEqual(vl.next_limit(["a", "b"], look), ("b", True, "hold", 1.0))
        self.assertEqual(seen, [("a", False), ("b", False), ("a", True), ("b", True)])

    def test_nothing_to_hold(self):
        self.assertIsNone(vl.next_limit(["a"], lambda n, b: ("skip", None)))
        self.assertIsNone(vl.next_limit([], lambda n, b: ("hold", 1.0)))


class ComposeNote(unittest.TestCase):
    def test_the_size_just_edited_reads_as_always(self):
        self.assertEqual(
            vl.compose_note([("Distance 1", "50 mm does not fit: limited to 5.00 mm", True)]),
            "50 mm does not fit: limited to 5.00 mm",
        )

    def test_another_size_is_named(self):
        self.assertEqual(
            vl.compose_note([("Distance 1", "50 mm does not fit: limited to 5.00 mm", False)]),
            "Distance 1: 50 mm does not fit: limited to 5.00 mm",
        )

    def test_several_one_line_each(self):
        self.assertEqual(
            vl.compose_note(
                [
                    ("Distance 1", "50 mm does not fit: limited to 5.00 mm", False),
                    ("Distance 2", "150 mm does not fit: limited to 100.00 mm", True),
                ]
            ),
            "Distance 1: 50 mm does not fit: limited to 5.00 mm\n"
            "Distance 2: 150 mm does not fit: limited to 100.00 mm",
        )
        self.assertEqual(vl.compose_note([]), "")

    def test_limiter_text_and_say(self):
        limiter = vl.Limiter()
        key = vl.make_key("plate")
        text = limiter.text(key, 50.0, 5.0, True)
        self.assertEqual(text, "50 mm does not fit: limited to 5.00 mm")
        self.assertEqual(limiter.text(key, 5.0, 5.0, False), "Largest that fits here: 5.00 mm")
        self.assertEqual(limiter.note, "")  # text() shows nothing
        limiter.key_now = lambda: key
        limiter.say("Distance 1: " + text, key)
        self.assertEqual(limiter.note, "Distance 1: " + text)
        limiter.key_now = lambda: vl.make_key("plate", "flipped")
        self.assertEqual(limiter.note, "")  # made for other inputs


class TypingRace(unittest.TestCase):
    """Distance 1 = 50 then Distance 2 = 2 at each gap the verifier tried: before the first
    preview (0 s), while its search waits for the typing to rest (0.1, 0.3 s), part-way
    through it, after it (1 s). Always: Distance 1 held at 5.00, Distance 2 as typed, the
    note names what was held, no refusal left."""

    def race(self, gap):
        dialog = RaceDialog(plate, {"d1": 1.0, "d2": 1.0})
        dialog.type("d1", 50)
        if gap >= 1:
            self.assertIsNone(dialog.preview())  # refused: its search starts
            self.assertIsNotNone(dialog.job)
        if gap == 2:
            dialog.step(2)
            self.assertIsNotNone(dialog.job)
        if gap == 3:
            self.assertTrue(dialog.settle())
            self.assertEqual(dialog.sizes["d1"], 5.0)
        dialog.type("d2", 2)
        self.assertTrue(dialog.settle(), dialog.error)
        return dialog

    def test_every_gap(self):
        for gap in range(4):
            dialog = self.race(gap)
            self.assertEqual(dialog.sizes, {"d1": 5.0, "d2": 2.0}, gap)
            self.assertIsNone(dialog.error, gap)
            self.assertFalse(dialog.edits, gap)
            if gap < 3:
                self.assertEqual(
                    dialog.note(), "Distance 1: 50 mm does not fit: limited to 5.00 mm", gap
                )
            else:
                # held before Distance 2 was typed: its note went with that edit (a note is
                # about the inputs it was made for, review finding L5)
                self.assertEqual(dialog.note(), "", gap)

    def test_the_first_search_cut_off_by_the_second_size(self):
        dialog = RaceDialog(plate, {"d1": 1.0, "d2": 1.0})
        dialog.type("d1", 50)
        dialog.preview()
        job = dialog.job
        dialog.type("d2", 2)
        self.assertIsNone(dialog.job)  # cut off: it was made with Distance 2 at 1
        self.assertIsNot(job, None)
        self.assertTrue(dialog.settle())
        self.assertEqual(dialog.sizes["d1"], 5.0)

    def test_the_size_typed_second_is_the_one_too_big(self):
        dialog = RaceDialog(plate, {"d1": 1.0, "d2": 1.0})
        dialog.type("d1", 2)
        dialog.type("d2", 150)
        self.assertTrue(dialog.settle())
        self.assertEqual(dialog.sizes, {"d1": 2.0, "d2": 100.0})
        self.assertEqual(dialog.note(), "150 mm does not fit: limited to 100.00 mm")

    def test_both_too_big_both_held(self):
        dialog = RaceDialog(plate, {"d1": 1.0, "d2": 1.0})
        dialog.type("d1", 50)
        dialog.type("d2", 150)
        self.assertTrue(dialog.settle())
        self.assertEqual(dialog.sizes, {"d1": 5.0, "d2": 100.0})
        self.assertEqual(
            dialog.note(),
            "Distance 1: 50 mm does not fit: limited to 5.00 mm\n"
            "Distance 2: 150 mm does not fit: limited to 100.00 mm",
        )

    def test_a_pair_where_each_is_past_what_fits_with_the_other(self):
        # one at a time, as if typed with a pause: Distance 1 with Distance 2 as it was,
        # then Distance 2 with Distance 1 held
        dialog = RaceDialog(shared, {"d1": 1.0, "d2": 1.0})
        dialog.type("d1", 50)
        dialog.type("d2", 50)
        self.assertTrue(dialog.settle())
        self.assertEqual(dialog.sizes, {"d1": 9.0, "d2": 1.0})
        self.assertTrue(shared(dialog.sizes))
        self.assertIn("Distance 1: 50 mm does not fit: limited to 9.00 mm", dialog.note())
        self.assertIn("Distance 2: 50 mm does not fit: limited to 1.00 mm", dialog.note())

    def test_each_limit_with_the_others_now(self):
        # Distance and Angle: 50 then 80 degrees: the distance's limit with the angle typed
        dialog = RaceDialog(angled, {"d1": 1.0, "angle": 45.0}, units={"angle": "deg"})
        dialog.type("d1", 50)
        dialog.type("angle", 80)
        self.assertTrue(dialog.settle())
        self.assertEqual(dialog.sizes["angle"], 80.0)
        self.assertEqual(dialog.sizes["d1"], 0.88)  # 5 / tan(80 deg) = 0.8816...
        self.assertTrue(angled(dialog.sizes))
        self.assertEqual(dialog.note(), "Distance 1: 50 mm does not fit: limited to 0.88 mm")

    def test_nothing_fits_the_refusal_stays_with_the_sizes_shown(self):
        state = {"armed": False}

        def nothing(sizes):
            return not state["armed"]

        dialog = RaceDialog(nothing, {"d1": 1.0, "d2": 1.0})
        state["armed"] = True
        dialog.type("d1", 50)
        dialog.type("d2", 2)
        self.assertFalse(dialog.settle())
        self.assertEqual(dialog.sizes, {"d1": 50.0, "d2": 2.0})  # never another size
        self.assertEqual(dialog.error, "too big: d1 50, d2 2")
        self.assertEqual(dialog.note(), "")
        builds = dialog.builds
        self.assertFalse(dialog.preview())  # again: answered from the cache, nothing built
        self.assertEqual(dialog.builds, builds)

    def test_a_formula_is_never_held(self):
        dialog = RaceDialog(plate, {"d1": 1.0, "d2": 1.0})
        dialog.type("d1", 50, source="formula")
        dialog.type("d2", 2)
        self.assertFalse(dialog.settle())
        self.assertEqual(dialog.sizes, {"d1": 50.0, "d2": 2.0})


if __name__ == "__main__":
    unittest.main()
