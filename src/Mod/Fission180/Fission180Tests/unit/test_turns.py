# SPDX-License-Identifier: LGPL-2.1-or-later
"""turns.Line: what follows a change of the design, one in each turn of the event loop."""

import unittest

from fission180 import turns


class Loop:
    """An event loop: what was asked for in one turn runs in the next."""

    def __init__(self):
        self.next, self.said, self.open = [], [], {"A", "B"}  # (open: the designs)
        self.busy = False  # (a design is computed, undone, or has an undo step open)
        self.inside, self.later = False, []  # (the loop runs in the middle of a recompute; what is asked for later)
        self.line = turns.Line(
            self.next.append, self.open.__contains__, lambda: self.busy, lambda: self.inside, self.later.append
        )

    def says(self, word):
        return lambda: self.said.append(word)

    def turn(self):
        now, self.next[:] = list(self.next), []
        for fn in now:
            fn()
        said, self.said = self.said, []
        return said


class TestTurns(unittest.TestCase):
    def setUp(self):
        self.loop = Loop()
        self.soon = self.loop.line.soon

    def test_one_in_each_turn(self):
        for word in "abc":
            self.soon(self.loop.says(word))
        self.assertTrue(self.loop.line.waiting())
        self.assertEqual([self.loop.turn() for _ in range(4)], [["a"], ["b"], ["c"], []])
        self.assertEqual((self.loop.next, self.loop.line.waiting()), ([], False))

    def test_nothing_in_the_middle_of_a_recompute(self):
        """FreeCAD lets the event loop run there: what waits is done when the design is computed, in the same order."""
        self.soon(self.loop.says("a"))
        self.soon(self.loop.says("b"))
        self.loop.inside = True
        self.assertEqual([self.loop.turn(), self.loop.turn()], [[], []])
        self.assertEqual((len(self.loop.later), self.loop.next), (1, []))
        self.soon(self.loop.says("c"))
        self.assertEqual((len(self.loop.later), self.loop.next), (1, []))  # (one timer, however many ask)
        self.loop.later.pop()()
        self.assertEqual((self.loop.said, len(self.loop.later)), ([], 1))
        self.loop.inside = False
        self.loop.later.pop()()
        self.assertEqual(self.loop.said, ["a"])
        self.loop.said = []
        self.assertEqual([self.loop.turn(), self.loop.turn(), self.loop.turn()], [["b"], ["c"], []])

    def test_what_the_others_build_on_comes_first(self):
        self.soon(self.loop.says("browser"))
        self.soon(self.loop.says("settle"), first=True)
        self.assertEqual([self.loop.turn(), self.loop.turn()], [["settle"], ["browser"]])

    def test_those_that_are_first_keep_their_order(self):
        """Two designs settle, and an Undo in between: each in the order it was asked for, all before the panels."""
        self.soon(self.loop.says("browser"), shows=True)
        self.soon(self.loop.says("settle A"), first=True, doc="A")
        self.soon(self.loop.says("after the Undo"), first=True)
        self.soon(self.loop.says("settle B"), first=True, doc="B")
        self.soon(self.loop.says("looks"))
        found = [self.loop.turn() for _ in range(6)]
        self.assertEqual(found, [["settle A"], ["after the Undo"], ["settle B"], ["browser"], ["looks"], []])

    def test_first_after_one_of_them_ran(self):
        self.soon(self.loop.says("settle A"), first=True)
        self.soon(self.loop.says("browser"))
        self.loop.turn()
        self.soon(self.loop.says("settle B"), first=True)
        self.assertEqual([self.loop.turn(), self.loop.turn()], [["settle B"], ["browser"]])

    def test_a_box_that_one_opens_does_not_stop_the_others(self):
        """(nobody asks for anything meanwhile: with both panels hidden no timer of theirs moves the line)"""
        inside = []

        def box():
            inside.extend(self.loop.turn() for _ in range(3))

        self.soon(box)
        self.soon(self.loop.says("looks"))
        self.soon(self.loop.says("browser"), shows=True)
        self.loop.turn()
        self.assertEqual((inside, self.loop.line.waiting()), ([["looks"], ["browser"], []], False))

    def test_the_same_key_waits_once_in_its_place(self):
        self.soon(self.loop.says("old"), key="timeline")
        self.soon(self.loop.says("browser"), key="browser")
        self.soon(self.loop.says("new"), key="timeline")
        self.assertEqual([self.loop.turn() for _ in range(3)], [["new"], ["browser"], []])

    def test_asked_for_while_one_runs(self):
        def again():
            self.loop.said.append("first")
            self.soon(self.loop.says("second"))

        self.soon(again)
        self.assertEqual([self.loop.turn() for _ in range(3)], [["first"], ["second"], []])

    def test_a_loop_inside_one_goes_on_with_the_line(self):
        """(FreeCAD runs Qt's events from inside a long recompute)"""

        inside = []

        def long():
            self.soon(self.loop.says("browser"))
            inside.append(self.loop.turn())

        self.soon(long)
        self.loop.turn()
        self.assertEqual((inside, self.loop.turn()), ([["browser"]], []))

    def test_all_of_it_at_once(self):
        """A save, a command of the AI connector: the design as it will be. The panels go on waiting."""

        def bodies():
            self.loop.said.append("bodies")
            self.soon(self.loop.says("asked for by them"))

        self.soon(self.loop.says("browser"), shows=True)
        self.soon(bodies)
        self.soon(self.loop.says("settle"), first=True)
        self.loop.line.finish()
        self.assertEqual(self.loop.said, ["settle", "bodies", "asked for by them"])
        self.loop.said = []
        self.assertEqual([self.loop.turn(), self.loop.turn()], [["browser"], []])

    def test_two_that_ask_each_other_for_ever_are_left(self):
        def again():
            self.loop.said.append("again")
            self.soon(again)

        self.soon(again)
        self.loop.line.finish()
        self.assertEqual(len(self.loop.said), 100)

    def test_one_that_fails_does_not_stop_the_line(self):
        self.soon(lambda: 1 / 0)
        self.soon(self.loop.says("next"))
        self.loop.turn()
        self.assertEqual(self.loop.turn(), ["next"])

    def test_nothing_that_goes_wrong_comes_out_of_finish(self):
        """(a save, an export must not fail over it)"""

        def shut():
            raise RuntimeError("the design is gone")

        self.soon(shut)
        self.soon(self.loop.says("next"))
        self.loop.line.finish()
        self.assertEqual((self.loop.said, self.loop.line.waiting()), (["next"], False))
        line = turns.Line(shut, shut)  # (no event loop any more, no list of designs)
        line.soon(self.loop.says("no design"))
        line.soon(self.loop.says("a design"), doc="A")
        line.finish()
        self.assertEqual((self.loop.said, line.waiting()), (["next", "no design"], False))

    def test_finish_waits_for_the_undo_step_of_whoever_asks(self):
        """(an export the AI makes inside its own undo step: what waits must not become a part of that)"""
        self.soon(self.loop.says("looks"))
        self.loop.busy = True
        self.loop.line.finish()
        self.assertEqual((self.loop.said, self.loop.line.waiting()), ([], True))
        self.loop.busy = False
        self.assertEqual(self.loop.turn(), ["looks"])

    def test_no_event_loop(self):
        """(a script without a window: finish does it; and the first turn there is, once there are some)"""
        line = turns.Line(lambda fn: False)
        line.soon(self.loop.says("a"))
        line.finish()
        self.assertEqual(self.loop.said, ["a"])
        line._later = self.loop.next.append
        line.soon(self.loop.says("b"))
        self.assertEqual(self.loop.turn(), ["a", "b"])

    def test_finish_from_inside_one_of_them(self):
        """The one that runs is not cut in two by those behind it."""

        def settle():
            self.loop.line.finish()
            self.loop.said.append("settled")

        self.soon(settle)
        self.soon(self.loop.says("looks"))
        self.loop.line.finish()
        self.assertEqual(self.loop.said, ["settled", "looks"])

    def test_a_design_that_is_closed_takes_its_own_with_it(self):
        self.soon(self.loop.says("A"), doc="A")
        self.soon(self.loop.says("B"), doc="B")
        self.soon(self.loop.says("panel"), shows=True)
        self.loop.line.closed("A")
        self.assertEqual([self.loop.turn() for _ in range(3)], [["B"], ["panel"], []])
        self.soon(self.loop.says("A"), doc="A")
        self.loop.line.closed("A")
        self.assertEqual((self.loop.line.waiting(), self.loop.turn(), self.loop.turn()), (False, [], []))
        self.soon(self.loop.says("next"))
        self.assertEqual(self.loop.turn(), ["next"])

    def test_closed_without_a_word(self):
        for name in "AB":
            self.soon(self.loop.says(name), doc=name)
        self.loop.open.discard("A")
        self.assertEqual([self.loop.turn(), self.loop.turn()], [[], ["B"]])
        self.soon(self.loop.says("A"), doc="A")
        self.loop.line.finish()
        self.assertEqual((self.loop.said, self.loop.line.waiting()), ([], False))

    def test_the_program_ends(self):
        self.soon(self.loop.says("old"))
        self.soon(self.loop.says("panel"), shows=True)
        self.loop.line.end()
        self.soon(self.loop.says("new"))
        self.loop.line.finish()
        self.assertEqual((self.loop.line.waiting(), self.loop.turn(), self.loop.next), (False, [], []))


if __name__ == "__main__":
    unittest.main()
