import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.deleted_need import sentence  # noqa: E402


class SentenceTests(unittest.TestCase):
    def test_nothing_broke(self):
        self.assertEqual(sentence(["Sketch 1"], []), "")

    def test_one_and_many(self):
        self.assertEqual(
            sentence(["Sketch 1"], ["Extrude 1"]),
            "Extrude 1 cannot be built without Sketch 1 (red in the timeline). Ctrl+Z brings it back.",
        )
        self.assertIn("Extrude 1 and Hole 1 cannot", sentence(["Sketch 1"], ["Extrude 1", "Hole 1"]))
        text = sentence(["Sketch 1", "Sketch 2"], ["A", "B", "C"])
        self.assertEqual(text, "A and 2 more steps cannot be built without what was deleted "
                               "(red in the timeline). Ctrl+Z brings everything back.")


if __name__ == "__main__":
    unittest.main()
