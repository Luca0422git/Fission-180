# SPDX-License-Identifier: LGPL-2.1-or-later
"""After a change of the design each thing that follows it runs in a turn of the event loop of its own (turns.py):
the steps are settled, then the bodies' looks, the timeline and the browser. In one turn they were one block on a big
design: no key, no mouse and in VR no movement of the head came through.

  A  a box is made longer and the two panels' timers tick in the same moment: four turns, the steps settled first
  B  an Undo: the same
  C  with a dialog open that computes its preview again and again the panels do not read the design; once it
     stands still they do"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h

st = {"undo": [], "turn": 0, "ran": []}


def panels():
    from fission180 import browser_ui, timeline_ui

    return {"timeline": timeline_ui.widget(), "browser": browser_ui.widget()}


def told(owner, name, word):
    """Notes in which turn of the event loop owner.name() runs."""
    real = getattr(owner, name)
    st["undo"].append((owner, name, real, name in vars(owner)))

    def noted(*args, **kwargs):
        st["ran"].append((word, st["turn"]))
        return real(*args, **kwargs)

    setattr(owner, name, noted)


def make():
    from fission180 import components

    doc = App.newDocument("Turns")
    doc.UndoMode = 1
    body = components.new_body_in(doc, components.new_component(doc, "Part"))
    body.newObject("PartDesign::AdditiveBox", "Box")
    doc.recompute()


def next_turn():
    st["turn"] += 1


def watch():
    from fission180 import bodies_gui, timeline_ops

    QtCore.QAbstractEventDispatcher.instance().awake.connect(next_turn)
    told(timeline_ops, "settle", "settled")
    told(bodies_gui, "sync", "bodies")
    for word, panel in panels().items():
        told(panel, "refresh", word)
    told(timeline_ops, "show_marker_state", "undone")


def longer(size):
    doc = App.ActiveDocument
    doc.openTransaction("Longer")
    doc.Box.Length = size
    st["ran"] = []
    doc.recompute()
    doc.commitTransaction()


def tick():
    for panel in panels().values():
        panel._tick()


def a_longer():
    longer(20)
    tick()


def apart(where, first):
    ran = [(word, turn) for word, turn in st["ran"] if word in (first, "bodies", "timeline", "browser")]
    once = dict(reversed(ran))  # (the first time each of them ran)
    h.check("%s: all of them ran" % where, len(once) == 4, ran)
    h.check("%s: each in a turn of its own" % where, len(set(once.values())) == len(once), ran)
    h.check("%s: %s first" % (where, first), ran and ran[0][0] == first, ran)


def b_undo():
    apart("A", "settled")
    st["ran"] = []
    App.ActiveDocument.undo()
    tick()


def c_dialog():
    from fission180 import taskui

    apart("B", "undone")
    taskui.edit_object(App.ActiveDocument.Box)


c_dialog.done = lambda: Gui.Control.activeDialog()
c_dialog.done_what = "the box's dialog to open"


def c_preview():
    """The clock of the previews stands still: as long as the test says."""
    from fission180 import doc_epoch

    real = doc_epoch.previewing
    st["undo"].append((doc_epoch, "previewing", real, True))
    doc = App.ActiveDocument
    for on, word in ((True, "computes"), (False, "stands still")):
        doc_epoch.previewing = lambda on=on: on
        doc.Box.Length = 30 if on else 31
        doc.recompute()
        st["ran"] = []
        for panel in panels().values():
            panel._gate.since = None
            panel._poll()
        ran = sorted(w for w, _turn in st["ran"] if w in panels())
        h.check("C the preview %s" % word, ran == ([] if on else ["browser", "timeline"]), ran)
    doc_epoch.previewing = real


def end():
    QtCore.QAbstractEventDispatcher.instance().awake.disconnect(next_turn)
    while st["undo"]:
        owner, name, real, own = st["undo"].pop()
        if own:
            setattr(owner, name, real)
        else:
            delattr(owner, name)
    h.task_button("Cancel")


end.done = lambda: not Gui.Control.activeDialog()
end.done_what = "the dialog to close"

h.run("one_in_a_turn", [make, watch, a_longer, b_undo, c_dialog, c_preview, end], paced_by="state")
