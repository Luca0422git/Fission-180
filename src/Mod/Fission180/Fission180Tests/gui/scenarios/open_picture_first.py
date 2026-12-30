# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design that is opened is on the screen before what takes a while and is not seen.

FreeCAD handles events all through the reading of a file, and once more before it makes the design the active one:
the lines of a big design were gone through again and again on the way, the timeline was read then and all of it again
afterwards, and what still waited to be computed held the window before its first picture (2026-12-30). Counted
here, from Home as a person opens a design:
- the line sets are looked at once the file is read, the timeline when it is open, neither while it is read;
- a picture of the 3D view comes before the computing and the names of the sizes, and these come after all;
- the line of the round face's seam is not in that picture, and what waited when the design was saved is computed;
- a Revert goes the same way;
- a design opened without a window (the source of an Insert) has nothing read ahead for its first step.
"""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from pivy import coin
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h

S = {"told": []}


class _Paint(QtCore.QObject):
    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.Paint and obj.metaObject().className() == "QOpenGLWidget":
                if App.ActiveDocument is not None and App.ActiveDocument.getObject("Pad") and not _reading():
                    coin.SoDB.getSensorManager().processDelayQueue(True)  # (as the paint itself does first)
                    S["told"].append(("picture", len(_seams())))
        except Exception:
            pass
        return False


class _Events:
    """FreeCAD handles events every now and then while it reads a file that takes a while: here at each object."""

    def slotCreatedObject(self, obj):
        if obj.Document.Restoring:
            QtWidgets.QApplication.processEvents()


def _reading():
    return any(doc.Restoring for doc in App.listDocuments().values())


def _seams():
    from fission180 import seam_view

    return seam_view.hidden_lines(App.ActiveDocument.Pad)


def _telling(module, name):
    real = getattr(module, name)

    def wrapped(*args, **more):
        from fission180 import doc_epoch

        S["told"].append((name, "while reading" if _reading() else "at its end" if doc_epoch.opening() else ""))
        return real(*args, **more)

    setattr(module, name, wrapped)
    S.setdefault("real", []).append((module, name, real))


def saved():
    Gui.activateWorkbench("Fission180Workbench")
    import Part

    doc = App.newDocument("PictureFirst")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.Circle(App.Vector(), App.Vector(0, 0, 1), 10), False)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, 10
    sketch.Visibility = False
    doc.recompute()
    pad.Length = 12  # (it waits to be computed when the design is saved)
    S["folder"] = tempfile.mkdtemp(prefix="picture-first-")
    S["path"] = os.path.join(S["folder"], "a.FCStd")
    doc.saveAs(S["path"])
    h.check("a step waits", "Touched" in pad.State, pad.State)
    App.closeDocument(doc.Name)


def home():
    from fission180 import home_ui

    home_ui.show()


def opened():
    from fission180 import doc_opened, model_names, seam_view, timeline_ops, timeline_ui

    for module, name in ((seam_view, "watch"), (timeline_ops, "snapshot"), (doc_opened, "_compute_what_waits")):
        _telling(module, name)
    _telling(model_names, "_nameless")
    _telling(timeline_ui.TimelineWidget, "start")
    S["paint"] = _Paint()
    QtWidgets.QApplication.instance().installEventFilter(S["paint"])
    h.check("Home is in front, without the timeline", timeline_ui.held() == {"home": True}, timeline_ui.held())
    S["events"] = _Events()
    App.addDocumentObserver(S["events"])
    try:
        App.openDocument(S["path"])
    finally:
        App.removeDocumentObserver(S["events"])


def looked():
    from fission180 import model_names, timeline_ops, timeline_ui

    doc, told = App.ActiveDocument, list(S["told"])
    names = [name for name, _more in told]
    early = [entry for entry in told if entry[0] != "start" and entry[1] == "while reading"]
    early += [entry for entry in told if entry == ("snapshot", "at its end")]
    h.check("nothing is looked through while the file is read", not early, told)
    h.check("the timeline is there", ("start", "while reading") in told and not timeline_ui.held(), told)
    h.check("the lines are, when it is read", ("watch", "at its end") in told, told)
    for name in ("_compute_what_waits", "_nameless", "snapshot"):
        after = "picture" in names and name in names and names.index(name) > names.index("picture")
        h.check("%s comes, after a picture" % name, after, told)
    first = next((more for name, more in told if name == "picture"), None)
    h.check("no line for the seam in the first picture", first == 1, told)
    h.check("what waited is computed", round(doc.Pad.Shape.BoundBox.ZMax, 6) == 12, doc.Pad.Shape.BoundBox)
    h.check("nothing waits", not [o.Name for o in doc.Objects if "Touched" in o.State])
    h.check("each size has its name", bool(model_names.stored(doc.Pad)), model_names.stored(doc.Pad))
    h.check("there is nothing to undo", not doc.UndoNames, doc.UndoNames)
    h.check("the design is as it was saved", not Gui.ActiveDocument.Modified)
    shown = [button.item.name for button in timeline_ui._dock.widget()._buttons]
    listed = [item.name for item in timeline_ops.timeline(doc).items]
    h.check("the timeline shows its steps", shown == listed and "Pad" in shown, (shown, listed))
    S["told"].clear()


def reverted():
    App.ActiveDocument.Pad.Length = 30
    App.ActiveDocument.restore()


def looked_again():
    doc, names = App.ActiveDocument, [name for name, _more in S["told"]]
    h.check("a Revert: computed after its picture", "_compute_what_waits" in names[names.index("picture"):], names)
    h.check("...as the file says", round(doc.Pad.Shape.BoundBox.ZMax, 6) == 12, doc.Pad.Shape.BoundBox)


def hidden():
    from fission180 import ahead

    S["ahead"], real = [], ahead._queue.opened
    S["real"].append((ahead._queue, "opened", real))
    ahead._queue.opened = lambda name, jobs: (S["ahead"].append(name), real(name, jobs))
    S["front"] = App.ActiveDocument.Name
    copy = os.path.join(S["folder"], "b.FCStd")
    shutil.copy(S["path"], copy)
    S["hidden"] = App.openDocument(copy, True).Name
    App.setActiveDocument(S["front"])


def nothing_ahead():
    from fission180 import doc_opened

    doc = App.getDocument(S["hidden"])
    h.check("opened without a window: its work is done", not doc_opened.at_work(doc) and not doc_opened.to_come(doc))
    h.check("...and nothing is read ahead", S["hidden"] not in S["ahead"], S["ahead"])
    App.closeDocument(doc.Name)


def cleanup():
    QtWidgets.QApplication.instance().removeEventFilter(S["paint"])
    for module, name, real in S["real"]:
        setattr(module, name, real)
    Gui.ActiveDocument.Modified = False
    App.closeDocument(App.ActiveDocument.Name)
    shutil.rmtree(S["folder"], ignore_errors=True)


h.run("open_picture_first", [saved, home, opened, looked, reverted, looked_again, hidden, nothing_ahead, cleanup], paced_by="state")
