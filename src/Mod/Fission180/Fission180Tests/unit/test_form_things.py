# SPDX-License-Identifier: LGPL-2.1-or-later
"""A mouse, a bottle with a handle, a mask and a cup made step by step with FORM > MODIFY
(Fission180Tests/form_things.py): every step is a sound form that does not cross itself."""

import unittest

from fission180 import form_check, form_knots, form_modify as fm, form_modify_base as fb  # noqa: F401
from fission180 import form_subdiv as fs, form_tools as ft
from Fission180Tests import form_things


class Things(unittest.TestCase):
    def test_every_step(self):
        for name, make in form_things.THINGS.items():
            for what, cage in make():
                with self.subTest(thing=name, step=what):
                    self.assertEqual(fb.unsound(cage), [])
                    self.assertEqual(form_check.crossings(cage), [])
                    self.assertFalse(form_knots.plain(cage).nearly)

    def test_what_comes_out(self):
        last = {name: list(make())[-1][1] for name, make in form_things.THINGS.items()}
        self.assertEqual({n: c.is_closed() for n, c in last.items()},
                         {"mouse": True, "bottle": True, "mask": True, "ear": False})  # fmt: skip
        self.assertEqual({n: len(c.bodies()) for n, c in last.items()}, dict.fromkeys(last, 1))
        # points - edges + faces: 2 for a ball. The wall of a bottle whose handle is a hollow ring: twice
        # that ring less the opening on each side, (2 - 2 - 1) * 2 = -2; the mask, two holes: 2 - 2 * 2
        # (a side with T points is among the edges whole and in pieces: once too often)
        ways = {n: len(c.points) - len(c.edges()) + len(c.split_sides()) + len(c.faces)
                for n, c in last.items()}  # fmt: skip
        self.assertEqual((ways["mouse"], ways["bottle"], ways["mask"]), (2, -2, -2))
        # 2 mm of wall: about the outside's surface times 2
        self.assertTrue(40e3 < fs.Refined(last["bottle"], 2).volume() < 90e3)

    def test_a_wall_too_thick_is_said(self):
        bottle = list(form_things.bottle())[-2][1]
        run = ft.TOOLS["Thicken"]
        for thickness, said in ((-2, False), (-16, True)):
            _cage, after = run(bottle, {"bodies": bottle.bodies()}, {"thickness": thickness})
            self.assertEqual("run through each other" in after.get("note", ""), said, thickness)


if __name__ == "__main__":
    unittest.main()
