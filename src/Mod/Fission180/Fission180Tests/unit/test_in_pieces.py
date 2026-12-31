# SPDX-License-Identifier: LGPL-2.1-or-later
"""A long recompute in pieces (in_pieces.py), without FreeCAD. With it: test_finish_pieces_freecad.py."""

import unittest

from fission180 import in_pieces


class NextSize(unittest.TestCase):
    def test_grows_by_two_at_most(self):
        self.assertEqual(in_pieces.next_size(4, 0.01, 0.01), 8)
        self.assertEqual(in_pieces.next_size(4, 0.0, 0.0), 8)  # (a clock that is not that fine)

    def test_by_the_work(self):
        self.assertEqual(in_pieces.next_size(10, in_pieces.PIECE_S * 2, in_pieces.PIECE_S * 2), 4)
        self.assertEqual(in_pieces.next_size(3, 60.0, 60.0), 1)

    def test_a_busy_computer_does_not_cut_smaller(self):
        """The same work took twice as long on the clock, for other programs ran: not more pieces."""
        work = in_pieces.PIECE_S * 0.7
        self.assertEqual(in_pieces.next_size(10, work, work), in_pieces.next_size(10, work, 2 * work))

    def test_a_very_busy_one_does(self):
        self.assertEqual(in_pieces.next_size(10, 0.5, in_pieces.CLOCK_S * 5), 2)

    def test_smaller_pieces_of_a_preview(self):
        self.assertEqual(in_pieces.next_size(8, 0.16, 0.16, 0.08), 3)
        self.assertEqual(in_pieces.next_size(8, 0.04, 0.32, 0.08), 4)


class Ahead(unittest.TestCase):
    """ahead() and steps() with a design in which each step takes no time."""

    class Step:
        def __init__(self, name, good=True):
            self.Name, self.good, self.InListRecursive = name, good, []

        def isValid(self):
            return self.good

    class Design:
        Name = "Design"

        def __init__(self, names, bad=()):
            self.names, self.calls = {name: Ahead.Step(name, name not in bad) for name in names}, []

            self.done = []

        def getObject(self, name):
            return self.names.get(name)

        def recompute(self, those):
            assert those
            self.done += [step.Name for step in those]
            self.calls.append((len(those), in_pieces.unfinished(self), in_pieces.later(self)))

    def test_steps_and_ahead(self):
        names = ["S%d" % i for i in range(20)]
        one, other = self.Design(names), self.Design(names)
        self.assertEqual(list(in_pieces.steps(one, names, first=1)), [(0, 20), (1, 20), (3, 20), (7, 20), (15, 20)])
        self.assertEqual([call[0] for call in one.calls], [1, 2, 4, 8, 5])
        self.assertEqual([call[2] for call in one.calls], [False, True, True, True, True])
        seen = []
        self.assertTrue(in_pieces.ahead(other, names, lambda *at: seen.append(at)))
        self.assertEqual(seen, [(0, 20), (4, 20), (12, 20)])
        self.assertFalse(in_pieces.unfinished(other))

    def test_false_ends_it_before_the_next_piece(self):
        names = ["S%d" % i for i in range(20)]
        design = self.Design(names)
        self.assertFalse(in_pieces.ahead(design, names, lambda done, _total: done < 4))
        self.assertEqual([call[0] for call in design.calls], [4])

    def test_what_stands_on_a_step_in_error_is_left_out(self):
        """The others are computed in pieces all the same."""
        names = ["S%d" % i for i in range(20)]
        design, seen = self.Design(names, bad=("S6",)), []
        design.names["S6"].InListRecursive = [design.names[name] for name in names[12:18]]
        self.assertTrue(in_pieces.ahead(design, names, lambda *at: seen.append(at)))
        self.assertEqual(design.done, names[:12] + names[18:])
        self.assertEqual(seen, [(0, 20), (4, 20), (12, 14)])

    def test_steps_that_are_gone(self):
        design = self.Design(["S19"])
        self.assertTrue(in_pieces.ahead(design, ["S%d" % i for i in range(20)], lambda *_at: True))
        self.assertEqual([call[0] for call in design.calls], [1])


if __name__ == "__main__":
    unittest.main()
