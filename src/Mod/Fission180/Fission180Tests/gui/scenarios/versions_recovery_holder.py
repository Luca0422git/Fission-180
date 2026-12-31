# SPDX-License-Identifier: LGPL-2.1-or-later
"""A recovery copy of a design that is inserted in another open one leaves that one's mark alone (versions_ui.Recovery).

FreeCAD marks the designs a design is inserted in as changed whenever it writes that design, a copy too: a star too many
on a design nobody touched, and a question about saving it when it is closed. The recovery timer is stopped and the
copies are written by hand:
1. Wheel is changed, Cart, which holds it, is not: Wheel's copy is written, Cart stays unmarked, Wheel stays marked;
2. both are changed: both stay marked;
3. Cart is changed while Wheel's copy is written (an AI's work): it is marked;
4. Wheel is exported as a design: Cart stays unmarked.
"""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

S = {}


def rec():
    from fission180 import versions_ui

    return versions_ui.recovery()


def marks():
    from fission180 import versions_ui

    return versions_ui.is_modified(S["wheel"]), versions_ui.is_modified(S["cart"])


def mark(wheel, cart):
    from fission180 import versions_ui

    versions_ui.set_modified(S["wheel"], wheel)
    versions_ui.set_modified(S["cart"], cart)


def setup():
    from Fission180Tests.golden.builder import Builder
    from fission180 import design_insert

    Gui.activateWorkbench("Fission180Workbench")
    rec().timer.stop()  # the copies are written by hand below
    S["folder"] = tempfile.mkdtemp(prefix="fission180-holder-")
    for name in ("Wheel", "Cart"):
        doc = S[name.lower()] = App.newDocument(name)
        b = Builder(doc)
        b.run({"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 40, 30]}]})
        b.run({"op": "extrude", "id": "e1", "profile": "s1", "distance": 10})
        S["pad_" + name] = b.objects["e1"]
        doc.recompute()
        doc.saveAs(os.path.join(S["folder"], name + ".FCStd"))
    design_insert.insert_linked(S["cart"], S["wheel"])
    S["cart"].recompute()
    S["cart"].save()
    h.check("Cart holds Wheel", len(design_insert.linked_components(S["cart"])) == 1)


def written():
    r = rec()
    before = r.written
    r.save_all(forced=False)
    return r.written - before


def holder_unchanged():
    S["pad_Wheel"].Length = 12
    S["wheel"].recompute()
    mark(True, False)
    h.check("only Wheel is marked", marks() == (True, False), marks())
    h.check("its copy is written, and no other", written() == 1)
    h.check("Wheel is still marked, Cart is not", marks() == (True, False), marks())


def both_changed():
    S["pad_Wheel"].Length = 14
    S["wheel"].recompute()
    mark(True, True)
    written()
    h.check("both were marked and are", marks() == (True, True), marks())


class ByAnother:
    """Changes Cart when FreeCAD begins to write Wheel."""

    def slotStartSaveDocument(self, doc, _file):
        if doc.Name == S["wheel"].Name:
            S["pad_Cart"].Length = 11


def changed_meanwhile():
    S["pad_Wheel"].Length = 16
    S["wheel"].recompute()
    mark(True, False)
    other = ByAnother()
    App.addDocumentObserver(other)
    try:
        written()
    finally:
        App.removeDocumentObserver(other)
    h.check("Cart was changed while the copy was written", S["pad_Cart"].Length.Value == 11, S["pad_Cart"].Length)
    h.check("... and is marked", marks() == (True, True), marks())


def exported():
    from fission180 import exchange

    S["cart"].recompute()
    mark(True, False)
    path = exchange.export_design(S["wheel"], os.path.join(S["folder"], "Out.FCStd"))
    h.check("Wheel is exported as a design", os.path.isfile(path), path)
    h.check("... and no mark changed", marks() == (True, False), marks())


def cleanup():
    from fission180 import versions

    r = rec()
    for entry in versions.list_recovery(r.folder):
        try:
            versions.discard_recovery(r.folder, entry["key"])
        except Exception:
            pass
    for name in ("cart", "wheel"):
        try:
            App.closeDocument(S[name].Name)
        except Exception:
            pass
    shutil.rmtree(S["folder"], ignore_errors=True)
    r.start()


h.run(
    "versions_recovery_holder",
    [setup, holder_unchanged, both_changed, changed_meanwhile, exported, cleanup],
    paced_by="state",
)
