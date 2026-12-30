# SPDX-License-Identifier: LGPL-2.1-or-later
"""still_saved.Ledger: is a design what it was before all that a dialog wrote? With what FreeCAD tells, played here."""

import unittest

from fission180 import still_saved


class Design:
    """The values of a design, and FreeCAD's order: the ledger is told before a value is written."""

    def __init__(self):
        self.values = {("Pad", "Length"): "10", ("Pad", "Label"): "Pad", (("Pad", "look"), "Visibility"): "on"}
        self.undo, self.waiting = ["Extrude"], {"Red"}
        self.ledger = still_saved.Ledger({"an undo step": list(self.undo)}, self.waiting)

    def read(self, owner, prop):
        return self.values[owner, prop]

    def write(self, owner, prop, value):
        self.ledger.writes(owner, prop, lambda: self.read(owner, prop))
        self.values[owner, prop] = value

    def lose(self, name):
        self.ledger.deletes(name)
        self.values = {key: value for key, value in self.values.items() if key[0] != name}

    def make(self, name):
        self.write(name, "Label", name)  # (told before the object itself is)
        self.ledger.makes(name)
        self.write(name, "Length", "1")

    def differs(self):
        return self.ledger.differs({"an undo step": self.undo}, self.waiting, self.read)


class TestLedger(unittest.TestCase):
    def setUp(self):
        self.design = Design()

    def test_nothing_written(self):
        self.assertIsNone(self.design.differs())

    def test_a_value_there_and_back(self):
        for value in ("12", "15", "10"):
            self.design.write("Pad", "Length", value)
        self.assertIsNone(self.design.differs())

    def test_another_value(self):
        self.design.write("Pad", "Length", "10")
        self.design.write("Pad", "Length", "12")
        self.assertEqual(self.design.differs(), "Pad, Length")

    def test_an_eye(self):
        self.design.write(("Pad", "look"), "Visibility", "off")
        self.assertIn("Visibility", self.design.differs())

    def test_made_and_gone_again(self):
        self.design.make("Note")
        self.assertEqual(self.design.differs(), "made: 1, gone: 0")
        self.design.lose("Note")
        self.assertIsNone(self.design.differs())
        self.design.ledger.writes("Note", "Length", lambda: "2")
        self.assertIsNone(self.design.differs(), "what is written in it once it is gone")

    def test_what_was_written_in_the_look_of_one_made_and_gone(self):
        self.design.make("Marker")
        self.design.ledger.writes(("Marker", "shown"), "Label", lambda: "locked")
        self.design.lose("Marker")
        self.design.ledger.writes(("Marker", "shown"), "Length", lambda: "locked")
        self.assertIsNone(self.design.differs())

    def test_deleted_and_back(self):
        self.design.write("Pad", "Length", "12")
        self.design.ledger.deletes("Pad")
        self.assertEqual(self.design.differs(), "made: 0, gone: 1")
        self.design.ledger.makes("Pad")  # (the undo step is thrown away: the same object is there again)
        self.assertEqual(self.design.differs(), "Pad, Length", "what was written before it went still counts")
        self.design.write("Pad", "Length", "10")
        self.assertIsNone(self.design.differs())

    def test_an_undo_step(self):
        self.design.undo.append("Fillet")
        self.assertEqual(self.design.differs(), "an undo step")

    def test_what_waits_to_be_computed(self):
        self.design.waiting = {"Red", "Pad"}
        self.assertIn("Pad", self.design.differs())
        self.design.waiting = set()
        self.assertIsNone(self.design.differs(), "one step fewer to compute is no change")

    def test_a_written_step_waits_to_be_computed(self):
        self.design.write("Pad", "Length", "12")
        self.design.write("Pad", "Length", "10")
        self.design.waiting = {"Red", "Pad"}
        self.assertEqual(self.design.differs(), "to be computed: Pad", "also when its values are as they were")

    def test_what_cannot_be_told_counts_as_changed(self):
        def broken():
            raise ValueError("cannot be read")

        self.design.ledger.writes("Pad", "Mesh", broken)
        self.design.values["Pad", "Mesh"] = still_saved.UNKNOWN
        self.assertEqual(self.design.differs(), "Pad, Mesh")

    def test_a_value_that_cannot_be_read_any_more(self):
        self.design.write("Pad", "Length", "10")
        del self.design.values["Pad", "Length"]
        self.assertEqual(self.design.differs(), "Pad, Length")

    def test_what_could_not_be_noted(self):
        self.design.ledger.unknown = "an object"
        self.assertEqual(self.design.differs(), "an object")

    def test_another_kind_of_value(self):
        self.assertFalse(still_saved.same_value(b"1", "1"))
        self.assertFalse(still_saved.same_value(still_saved.ABSENT, b""))

    def test_only_the_first_value_is_asked_for(self):
        asked = []
        for _ in range(3):
            self.design.ledger.writes("Pad", "Shape", lambda: asked.append(1))
        self.assertEqual(asked, [1])


if __name__ == "__main__":
    unittest.main()
