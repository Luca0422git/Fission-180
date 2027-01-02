# SPDX-License-Identifier: LGPL-2.1-or-later
"""Room for words longer than the English ones (fission180/wide_lists.py), with Qt in a program of its own: FreeCAD
without a window (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import json
import os
import shlex
import subprocess
import unittest

MODULE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CMD = shlex.split(os.environ.get("FISSION180_FC_CMD", "").strip())
CODE = """
import json, sys
sys.path.insert(0, %r)
from PySide import QtCore, QtWidgets
app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["test", "-platform", "offscreen"])
from fission180 import wide_lists as wide
LONG = "Rohmaterial an den Seiten sowie oben und unten"
said = {}
box = QtWidgets.QComboBox()
box.addItems(["Kurz", LONG])
form = QtWidgets.QWidget()
QtWidgets.QVBoxLayout(form).addWidget(box)
before = form.minimumSizeHint().width()
wide.narrow(box)
said["asks for less"] = form.minimumSizeHint().width() < before
said["list"] = wide.width(box) > wide.words(box, LONG)
box.setParent(None)
box.resize(130, 24)
said["short"] = wide.cut(box)
box.setCurrentIndex(1)
said["long"] = wide.cut(box)
box.resize(900, 24)
said["room"] = wide.cut(box)
area, inner = QtWidgets.QScrollArea(), QtWidgets.QWidget()
area.setWidgetResizable(True)
row = QtWidgets.QVBoxLayout(inner)
row.addWidget(QtWidgets.QPushButton("Kurz"))
area.setWidget(inner)
wide.whole(area)
first = area.minimumWidth()
row.addWidget(QtWidgets.QPushButton(LONG))
area.show()
app.processEvents()
said["area"] = [first, area.minimumWidth(), inner.minimumSizeHint().width()]
print("WIDE" + json.dumps(said))
"""


@unittest.skipUnless(CMD, "FreeCAD not given (FISSION180_FC_CMD)")
class Room(unittest.TestCase):
    def test_boxes_and_scroll_areas(self):
        env = dict(os.environ, FISSION180_LANGUAGE="en")
        run = subprocess.run(CMD + ["-c", CODE % MODULE], capture_output=True, text=True, timeout=300, env=env)
        lines = [line for line in run.stdout.splitlines() if "WIDE{" in line]
        self.assertTrue(lines, (run.stdout + run.stderr)[-3000:])
        said = json.loads(lines[-1].split("WIDE", 1)[1])
        self.assertTrue(said["asks for less"])
        self.assertTrue(said["list"])
        self.assertEqual(said["short"], "")
        self.assertEqual(said["long"], "Rohmaterial an den Seiten sowie oben und unten")
        self.assertEqual(said["room"], "")
        first, now, inside = said["area"]
        self.assertGreater(now, first)
        self.assertGreater(now, inside)


if __name__ == "__main__":
    unittest.main()
