# SPDX-License-Identifier: LGPL-2.1-or-later
"""The work after opening a design also runs after File > Revert (doc_opened.py).

FreeCAD 1.1.4 calls no Python slotFinishRestoreDocument, so the observers that had one never
ran it: the fast-undo ledger was not started afresh when a design was read again from its
file, and the coil's section showed again. Revert reads the file into the same design (no
new design, no activation: App.ActiveDocument.restore(), what Std_Revert runs).

Setup (in code): a coil on XY (its section hidden), saved. Then a change in an undo step
(the body renamed): the fast-undo ledger holds that step.
  R  Revert: the design is as saved (the body's old name, nothing to undo), the ledger holds
     no step any more (FreeCAD's undo stack is empty), the coil's section is still hidden.
  O  The file opened again (closed first): the same, through the opening.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

st = {}


def doc():
    return App.ActiveDocument


def section():
    from fission180 import coil

    found = [o for o in doc().Objects if isinstance(getattr(o, "Proxy", None), coil.CoilSection)]
    return found[0] if found else None


def hidden(obj):
    return obj is not None and not obj.Visibility and not obj.ViewObject.Visibility


def ledger_steps():
    from fission180 import undo_fast

    return len(undo_fast.ledger(doc().Name).undo)


def setup():
    from fission180 import coil

    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("Revert")
    body = d.addObject("PartDesign::Body", "Body")
    xy = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    options = {
        "diameter": 20,
        "type": "rev_height",
        "revolutions": 3,
        "height": 15,
        "section": "tri_ext",
        "section_position": "inside",
        "section_size": 2,
    }
    coil.make((xy, ""), options)
    d.recompute()
    h.fit()
    h.check("the section is hidden", hidden(section()))
    st["folder"] = tempfile.mkdtemp(prefix="fission180-revert-")
    st["path"] = os.path.join(st["folder"], "Revert.FCStd")
    d.saveAs(st["path"])
    st["label"] = body.Label
    d.openTransaction("Rename")
    body.Label = "Renamed"
    d.commitTransaction()


def r_before():
    h.check("an undo step", doc().UndoCount >= 1, doc().UndoCount)
    h.check("the fast-undo ledger holds it", ledger_steps() >= 1, ledger_steps())


def r_revert():
    doc().restore()  # File > Revert (Std_Revert runs this after its question)


def r_reverted():
    body = doc().getObject("Body")
    h.check("as saved: the body's name", body is not None and body.Label == st["label"])
    h.check("nothing to undo", doc().UndoCount == 0, doc().UndoCount)
    h.check("the fast-undo ledger starts afresh", ledger_steps() == 0, ledger_steps())
    sec = section()
    h.check("the coil's section is still hidden", hidden(sec), sec and sec.ViewObject.Visibility)
    h.shot("R-reverted")


def o_close_open():
    App.closeDocument(doc().Name)
    App.openDocument(st["path"])
    h.fit()


def o_opened():
    h.check("opened: the fast-undo ledger is empty", ledger_steps() == 0, ledger_steps())
    h.check("opened: the section is hidden", hidden(section()))


h.run(
    "construction_revert",
    [setup, r_before, r_revert, r_reverted, o_close_open, o_opened],
    paced_by="state",
)
