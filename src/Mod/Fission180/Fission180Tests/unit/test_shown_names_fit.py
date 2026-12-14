# SPDX-License-Identifier: LGPL-2.1-or-later
"""shown_names.fit_names finds the most names that fit by halving the range (S12-11): the
text it gives is exactly what the old one-count-at-a-time scan gave, for 1, 2, 50 and 500
names, short and long names, narrow and wide buttons, and fonts of uneven letter widths.
It also measures far fewer texts. Runs without FreeCAD."""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import shown_names  # noqa: E402


def old_fit_names(text, width, measure, separator=", "):
    """fit_names as it was before S12-11 (every count from n - 1 down)."""
    text = str(text)
    if width <= 0 or measure(text) <= width:
        return text
    names = text.split(separator)
    if len(names) > 1:
        for count in range(len(names) - 1, 0, -1):
            short = "%s + %d more" % (separator.join(names[:count]), len(names) - count)
            if measure(short) <= width:
                return short
        tail = " + %d more" % (len(names) - 1)
        head = names[0]
    else:
        tail, head = "", text
    while len(head) > 1 and measure(head + "…" + tail) > width:
        head = head[:-1]
    return head.rstrip() + "…" + tail


def even(text):
    return 7 * len(text)


_WIDTHS = {"i": 3, "l": 3, " ": 3, ",": 3, "W": 12, "M": 11, "m": 11, "…": 9, "+": 7}


def uneven(text):
    return sum(_WIDTHS.get(ch, 7 if ch.islower() else 9) for ch in text)


class FitNamesSame(unittest.TestCase):
    def _texts(self, rng):
        for count in (1, 2, 3, 50, 500):
            for kind in ("Face%d", "Body %d", "Mill %d Wide", "x%d"):
                yield ", ".join(kind % (i + 1) for i in range(count))
            yield ", ".join(
                "".join(rng.choice("abcdefghijklmnopqrstuvwxyzWMi ") for _ in range(rng.randint(1, 30)))
                for _ in range(count)
            )

    def test_same_text_as_before(self):
        rng = random.Random(12)
        for text in self._texts(rng):
            for measure in (even, uneven):
                for width in (0, 1, 20, 60, 140, 260, 700, 5000):
                    self.assertEqual(
                        shown_names.fit_names(text, width, measure),
                        old_fit_names(text, width, measure),
                        (text[:60], width, measure.__name__),
                    )

    def test_far_fewer_measures_with_many_names(self):
        text = ", ".join("Face%d" % (i + 1) for i in range(500))
        counts = {"new": 0, "old": 0}

        def counted(key):
            def measure(t):
                counts[key] += 1
                return even(t)

            return measure

        self.assertEqual(
            shown_names.fit_names(text, 260, counted("new")),
            old_fit_names(text, 260, counted("old")),
        )
        self.assertLess(counts["new"], 30)
        self.assertGreater(counts["old"], 400)


if __name__ == "__main__":
    unittest.main()
