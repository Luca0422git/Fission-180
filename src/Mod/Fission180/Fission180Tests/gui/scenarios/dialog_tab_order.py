# SPDX-License-Identifier: LGPL-2.1-or-later
"""The keyboard in the dialogs of SOLID > CREATE and MODIFY: with a dialog open and nothing picked
yet, or its first thing picked before, Tab goes through its boxes from top to bottom, and Esc
ends it and leaves nothing behind.

The part: a 40 x 30 x 10 box with a top without holes, and a sketch with a circle on its top.
Each dialog is opened from its menu; the Tab key is pressed through its boxes, which is compared
with where they stand (boxes side by side: from left to right).
"""

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

V = App.Vector
s = {}
# menu, entry, what is picked before it opens
DIALOGS = (
    ("CREATE", "Extrude", "sketch"),
    ("CREATE", "Revolve", "sketch"),
    ("CREATE", "Sweep", None),
    ("CREATE", "Loft", None),
    ("CREATE", "Rib", None),
    ("CREATE", "Web", None),
    ("CREATE", "Emboss", None),
    ("CREATE", "Hole", "face"),
    ("CREATE", "Thread", None),
    ("CREATE", "Box", None),
    ("CREATE", "Cylinder", None),
    ("CREATE", "Sphere", None),
    ("CREATE", "Torus", None),
    ("CREATE", "Coil", None),
    ("CREATE", "Gear", None),
    ("CREATE", "Pipe", None),
    ("CREATE", "Rectangular Pattern", None),
    ("CREATE", "Circular Pattern", None),
    ("CREATE", "Pattern on Path", None),
    ("CREATE", "Mirror", None),
    ("CREATE", "Thicken", None),
    ("CREATE", "Boundary Fill", None),
    ("MODIFY", "Press Pull", "face"),
    ("MODIFY", "Fillet", "edge"),
    ("MODIFY", "Chamfer", "edge"),
    ("MODIFY", "Shell", "face"),
    ("MODIFY", "Draft", None),
    ("MODIFY", "Scale", None),
    ("MODIFY", "Combine", None),
    ("MODIFY", "Offset Face", "face"),
    ("MODIFY", "Replace Face", None),
    ("MODIFY", "Split Face", None),
    ("MODIFY", "Split Body", None),
    ("MODIFY", "Silhouette Split", None),
    ("MODIFY", "Move/Copy", "face"),
    ("MODIFY", "Align", None),
)


def panel():
    from fission180 import taskui

    return taskui.current()


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Tabs")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.Placement = App.Placement(V(0, 0, 10), App.Rotation())
    sketch.addGeometry(Part.Circle(V(20, 15, 0), V(0, 0, 1), 5))
    doc.recompute()
    s["pick"] = {"sketch": (sketch, "Edge1"), "face": (box, "Face6"), "edge": (box, "Edge1")}
    h.fit()


def tab_boxes(root):
    """The boxes of the dialog the Tab key goes to, one after the other, from the first one."""
    # (the real key: walking Qt's focus chain by script goes through the whole window, and
    # PySide then forgets the entries of the ribbon's menus)
    boxes = [
        b
        for b in root.findChildren(QtWidgets.QWidget)
        if b.isVisibleTo(root)
        and b.isEnabled()
        and b.focusPolicy() & QtCore.Qt.TabFocus
        and b.focusProxy() is None
    ]
    if not boxes:
        return []
    first = [b for b in boxes if not any(before(root, other, b) for other in boxes if other is not b)][0]
    first.setFocus(QtCore.Qt.TabFocusReason)
    found = [first]
    for _ in boxes:
        QtTest.QTest.keyClick(found[-1], QtCore.Qt.Key_Tab)
        at = QtWidgets.QApplication.focusWidget()
        if at is None or not root.isAncestorOf(at) or at in found:
            break
        found.append(at)
    s["reached"] = (len(found), len(boxes))
    return found


def before(root, one, two):
    """`one` comes first for the eye: it stands higher, or in the same row further left."""
    a = QtCore.QRect(one.mapTo(root, QtCore.QPoint(0, 0)), one.size())
    b = QtCore.QRect(two.mapTo(root, QtCore.QPoint(0, 0)), two.size())
    if a.top() < b.center().y() < a.bottom() or b.top() < a.center().y() < b.bottom():
        return a.left() < b.left()
    return a.top() < b.top()


def name(widget):
    text = widget.text() if hasattr(widget, "text") else ""
    return "%s %s %s" % (type(widget).__name__, widget.objectName(), text[:20])


def tested(group, label, pick):
    def start():
        Gui.Selection.clearSelection()
        s["objects"] = [o.Name for o in App.ActiveDocument.Objects]
        s["undo"] = App.ActiveDocument.UndoCount
        if pick is not None:
            obj, sub = s["pick"][pick]
            Gui.Selection.addSelection(obj, sub)
        si.menu_item(group, label)

    start.done = lambda: panel() is not None
    start.done_what = "the dialog is open"

    def look():
        root = panel().form
        if isinstance(root, (list, tuple)):
            root = root[0]
        boxes = tab_boxes(root)
        wrong = []
        for one, two in zip(boxes, boxes[1:]):
            if not before(root, one, two):
                wrong.append("%s -> %s" % (name(one), name(two)))
        h.check("%s: Tab goes from top to bottom" % label, not wrong, wrong)
        h.check("%s: Tab reaches every box" % label, s["reached"][0] == s["reached"][1], (s["reached"], [name(b) for b in boxes]))
        h.press(QtCore.Qt.Key_Escape)

    look.done = lambda: panel() is None
    look.done_what = "Esc closed the dialog"

    def after():
        doc = App.ActiveDocument
        now = [o.Name for o in doc.Objects]
        h.check("%s: Esc leaves nothing" % label, now == s["objects"], set(now) ^ set(s["objects"]))
        h.check("%s: and no undo step" % label, doc.UndoCount == s["undo"], doc.UndoNames[:2])

    for step, word in ((start, "start"), (look, "look"), (after, "after")):
        step.__name__ = "%s_%s" % (label.replace(" ", "_").replace("/", "_"), word)
    return [start, look, after]


steps = [setup]
for entry in DIALOGS:
    steps += tested(*entry)

h.run("dialog_tab_order", steps, paced_by="state")
