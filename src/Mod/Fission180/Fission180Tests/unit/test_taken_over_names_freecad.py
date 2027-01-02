# SPDX-License-Identifier: LGPL-2.1-or-later
"""The names of faces taken over from another design (taken_over._call) come back from FreeCAD as they were given,
whatever they end with. FreeCAD keeps the digits at the end of a name as a number: a long row of them, or one that
starts with 0, was another one afterwards (2027-01-02). Skipped when FreeCAD is not found (FISSION180_FC_CMD)."""

import os
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))

CODE = r"""
import hashlib, re, sys
sys.path.insert(0, %r)
import FreeCAD as App, Part
from fission180 import lineage, taken_over
V = App.Vector
for name, changed in (
    ("tF652cb242f8423e", False), ("tF652cb242f84231", False), ("tF652cb242f84230", False), ("tFa123456789", False),
    ("tFfaffdd04727803", True), ("tFdb681033707814", True), ("tF14547527720405", True), ("tF652cb242f8ab07", True),
):  # (only what FreeCAD mixes up is called otherwise than before)
    assert bool(taken_over._MIXED_UP.search(name)) == changed, name
found = 0
for n in range(3000):  # (a design of before is read: its names are without the letter, or what FreeCAD made of them)
    text = "face %%d" %% n
    plain = "tF" + hashlib.sha1(text.encode()).hexdigest()[:14]
    assert taken_over._is_called(plain, text) and taken_over._is_called(taken_over._call("tF", text), text), plain
    assert not taken_over._is_called(plain, text + "x"), plain
    tail = re.search(r"(?<=[a-f])0+([1-9]\d*)$", plain)
    if tail:
        found += 1
        assert taken_over._is_called(plain[: tail.start()] + tail.group(1), text), plain
assert found > 50, found
print("\nnames of before are read", flush=True)
hard, n = [], 0
while len(hard) < 240:  # (texts whose plain names end with many digits, or with digits that start with 0)
    n += 1
    plain = taken_over._called("tF", "face %%d" %% n)
    digits = plain[len(plain.rstrip("0123456789")):]
    if len(digits) >= 9 or (len(digits) > 1 and digits[0] == "0" and n %% 3 == 0):
        hard.append("face %%d" %% n)
doc = App.newDocument("T", hidden=True)
body = doc.addObject("PartDesign::Body", "B")
first = body.newObject("PartDesign::Feature", "F")
sketch = body.newObject("Sketcher::SketchObject", "S")
sketch.addGeometry(Part.Circle(V(5, 5, 0), V(0, 0, 1), 2))
hole = body.newObject("PartDesign::Pocket", "Q")
hole.Profile, hole.Type, hole.Midplane = sketch, "ThroughAll", True
lost = []
for at in range(0, len(hard), 6):
    names = [taken_over._call("tF", text) for text in hard[at:at + 6]]
    box = Part.Solid(Part.makeBox(10, 10, 10))
    box.ElementMap = {name: "Face%%d" %% i for i, name in enumerate(names, 1)}
    first.Shape = box
    doc.recompute()
    got = {lineage.history(hole.Shape, "Face%%d" %% i)[1] for i in range(1, len(hole.Shape.Faces) + 1)}
    lost += [name for name in names if name not in got]
print("\nnames tried %%d lost %%d %%s" %% (len(hard), len(lost), lost[:5]), flush=True)
"""


@unittest.skipUnless(os.environ.get("FISSION180_FC_CMD", "").strip(), "FreeCAD not given (FISSION180_FC_CMD)")
class Names(unittest.TestCase):
    def test_they_come_back_as_given(self):
        done = subprocess.run(
            shlex.split(os.environ["FISSION180_FC_CMD"]) + ["-c", CODE % MODULE],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300, text=True, errors="replace",
        )  # fmt: skip
        said = done.stdout.replace("\r", "\n")
        self.assertIn("names of before are read", said, said[-1500:])
        self.assertIn("names tried 240 lost 0 ", said, said[-1500:])


if __name__ == "__main__":
    unittest.main()
