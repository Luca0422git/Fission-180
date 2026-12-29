# SPDX-License-Identifier: LGPL-2.1-or-later
"""The names of the bodies in a STEP file (fission180/step_names.py, G-10), plain Python."""

import os
import tempfile
import unittest
from unittest import mock

from fission180 import exchange_core, step_names


def _part(first, product, solids, plain=False):
    """The entities of one product with `solids` [(name, face count)], numbered from `first`."""
    n = first
    lines = [
        "#%d = PRODUCT('%s','%s','',(#1));" % (n, product, product),
        "#%d = PRODUCT_DEFINITION_FORMATION('','',#%d);" % (n + 1, n),
        "#%d = PRODUCT_DEFINITION('design','',#%d,#1);" % (n + 2, n + 1),
        "#%d = PRODUCT_DEFINITION_SHAPE('','',#%d);" % (n + 3, n + 2),
        "#%d = SHAPE_DEFINITION_REPRESENTATION(#%d,#%d);" % (n + 4, n + 3, n + 5),
    ]
    refs = []
    at = n + 10
    for name, faces in solids:
        refs.append("#%d" % at)
        lines.append("#%d = MANIFOLD_SOLID_BREP('%s',#%d);" % (at, name, at + 1))
        listed = ",".join("#%d" % (900 + i) for i in range(faces))
        lines.append("#%d = CLOSED_SHELL('',(%s));" % (at + 1, listed))
        at += 2
    if plain:  # as SolidWorks and others do: the solids in a second representation
        lines.append("#%d = SHAPE_REPRESENTATION('%s',(#1),#1);" % (n + 5, product))
        lines.append(
            "#%d = ADVANCED_BREP_SHAPE_REPRESENTATION('%s',(%s),#1);" % (n + 6, product, ",".join(refs))
        )
        lines.append(
            "#%d = SHAPE_REPRESENTATION_RELATIONSHIP('','',#%d,\n #%d);" % (n + 7, n + 5, n + 6)
        )
    else:
        lines.append("#%d = SHAPE_REPRESENTATION('',(#1,%s),#1);" % (n + 5, ",".join(refs)))
    return "\n".join(lines) + "\n"


class StepNames(unittest.TestCase):
    def test_strings_there_and_back(self):
        for text in ("Lid", "it's", "a\\b", "Dose \u00f6", "\u65e5\u672c", "ok \U0001f600"):
            raw = step_names.encode(text).encode("ascii")
            self.assertEqual(step_names.decode(raw), text)
        self.assertEqual(step_names.encode("\u00f6"), "\\X2\\00F6\\X0\\")
        self.assertEqual(step_names.decode(b"D\\X\\F6se"), "D\u00f6se")
        self.assertEqual(step_names.decode("D\u00f6se".encode("utf-8")), "D\u00f6se")

    def test_written_into_the_right_solids(self):
        data = _part(100, "Case", [("", 6), ("", 8)]) + _part(200, "Case", [("", 10), ("", 6)])
        data += _part(300, "Pin; it''s", [("", 3)])
        path = os.path.join(tempfile.mkdtemp(), "a.step")
        with open(path, "w", encoding="ascii") as handle:
            handle.write(data)
        parts = [  # (the two called Case in the other order: told apart by their faces)
            ("Case", [("Knob", 10), ("Foot", 6)]),
            ("Case", [("Lid", 6), ("Box", 8)]),
            ("Pin; it's", [("Tip's", 3)]),
        ]
        self.assertEqual(step_names.write_names(path, parts), 5)
        names = step_names.read_names(path)
        self.assertEqual(names.of("Case", [6, 8]), ["Lid", "Box"])
        self.assertEqual(names.of("Case", [10, 6]), ["Knob", "Foot"])
        self.assertEqual(names.of("Pin; it's", [3]), ["Tip's"])
        self.assertEqual(names.of("Case001", [6, 8]), ["Lid", "Box"])
        self.assertEqual(names.of("Other", [6, 8]), ["", ""])

    def test_parts_alike_take_turns(self):
        names = step_names.Names(
            (_part(100, "A", [("One", 6)]) + _part(200, "A", [("Two", 6)])).encode()
        )
        self.assertEqual([names.of("A", [6]), names.of("A", [6])], [["One"], ["Two"]])

    def test_solids_in_a_second_representation(self):
        names = step_names.Names(_part(100, "Rib", [("Boss-Extrude1", 6)], plain=True).encode())
        self.assertEqual(names.of("Rib", [6]), ["Boss-Extrude1"])

    def test_the_names_of_the_parts(self):
        data = (_part(100, "Rib", []) + _part(200, "Pin; it''s", [("Tip", 6)])).encode()
        self.assertEqual(set(step_names.product_names(data)), {"Rib", "Pin; it's"})

    def test_the_file_is_gone_through_once(self):
        # (once for each kind of entity before: seconds on a file of some megabytes)
        data = (_part(100, "Rib", [("Lid", 6)]) + _part(200, "Pin", [("Tip", 3)], plain=True)).encode()
        with mock.patch.object(step_names.re, "finditer", wraps=step_names.re.finditer) as through:
            found = step_names.products(data)
        self.assertEqual(found, [("Rib", [(110, "Lid", 6)]), ("Pin", [(210, "Tip", 3)])])
        self.assertEqual(through.call_count, 1)

    def test_nothing_to_say(self):
        for data in (b"", b"no step at all", _part(100, "A", [("", 6), ("NONE", 6)]).encode()):
            self.assertEqual(step_names.Names(data).of("A", [6, 6]), ["", ""])

    def test_labels(self):
        labels = exchange_core.body_labels
        self.assertEqual(labels(3, names=["Lid", "", "Lid"]), ["Lid", "Body2", "Body3"])
        self.assertEqual(labels(3, names=["", "Body1", "x"]), ["Body2", "Body1", "x"])
        self.assertEqual(labels(1, True, "Case", ["Body1"]), ["Case"])
        self.assertEqual(labels(2), ["Body1", "Body2"])


if __name__ == "__main__":
    unittest.main()
