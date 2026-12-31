# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sign in a file on drawings that were not drawn yet when it was written (fission180/drawing_sign.py)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import drawing_sign as sign  # noqa: E402

VIEW = '<Object name="%s" Extensions="True">\n<Property name="Caption" type="App::PropertyString" status="1">\n  <String value="%s"/>\n</Property></Object>'


def document(**captions):
    views = "\n".join(VIEW % one for one in captions.items())
    text = '<Document><Objects><Object type="x" name="View"/></Objects><ObjectData Count="9">%s</ObjectData></Document>'
    return (text % ('<Object name="Pad"></Object>' + views)).encode()


class Captions(unittest.TestCase):
    def test_what_the_person_wrote_comes_back(self):
        for text in ("", "SECTION A-A", " | ", " | a", "|", 'Plate <"1"> & co', "Größe", sign.BETWEEN + "x" + sign.BETWEEN):
            self.assertEqual(sign.off(sign.on(text)), text)
        for text in ("", "SECTION A-A", "Not up to date", "a " + sign.SIGN):
            self.assertIsNone(sign.off(text))


class InTheFile(unittest.TestCase):
    def test_only_the_views_named(self):
        before = document(View="", View001="SECTION A-A", View002="Plate &lt;&quot;1&quot;&gt; &amp; co", Other="mine")
        for names in (["View", "View001", "View002"], ["View002", "View", "View001", "View"]):
            after = sign.put(before, names)
            self.assertEqual(
                after,
                document(
                    View=sign.on(""), View001=sign.on("SECTION A-A"),
                    View002=sign.on("Plate &lt;&quot;1&quot;&gt; &amp; co"), Other="mine",
                ),
            )  # fmt: skip
            self.assertEqual(sign.put(after, names), after)  # (an older Fission 180 kept it: not twice)

    def test_a_view_that_is_not_there(self):
        for names, text in ((["View", "None"], document(View="")), (["Pad"], document(View="")), (["View"], b"<Document/>")):
            self.assertRaises(ValueError, sign.put, text, names)

    def test_which_views(self):
        note = "FreeCAD Document; Fission 180, sheets to look at: Drawing" + sign.NOTE + "View,View001"
        self.assertEqual(sign.views_of(note), ["View", "View001"])
        self.assertEqual(sign.views_of("FreeCAD Document; Fission 180, sheets to look at: Drawing"), [])


if __name__ == "__main__":
    unittest.main()
