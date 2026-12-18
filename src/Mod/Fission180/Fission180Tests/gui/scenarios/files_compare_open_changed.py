# SPDX-License-Identifier: LGPL-2.1-or-later
"""Comparing a sync app's conflict copy with its original reads the original's file, also
while the original is open here with unsaved changes (files bug hunt, 2026-12-18).

Home lists a sync app's conflict copy ("Bracket (conflicted copy)") beside its design, and its
right-click Compare shows both files side by side (versions_ui.compare_files). The volume of a
design that is open was read from the open design: with unsaved changes the "file" column
showed what is only in the window, not what the file holds, and the two files could look
different (or the same) when they are not.

Setup (in code, as a sync app leaves it): Bracket.FCStd, 40 x 10 x 5 (2000), and
"Bracket (conflicted copy).FCStd", 45 x 10 x 5 (2250). Bracket is open here and made 50 long
(2500), not saved. Then Home's Compare (what its right-click runs): the volumes are the files'
2250 and 2000, and the design is still open, unchanged, with its unsaved 2500.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import versions_input as vi

s = {}


def _design(path, length):
    d = App.newDocument("Made")
    body = d.addObject("PartDesign::Body", "Body")
    box = d.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = length, 10, 5
    d.recompute()
    d.saveAs(path)
    App.closeDocument(d.Name)


def volume(doc):
    return sum(o.Shape.Volume for o in doc.Objects if o.TypeId == "PartDesign::Body")


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    folder = tempfile.mkdtemp(prefix="fission180-compare-")
    s["original"] = os.path.join(folder, "Bracket.FCStd")
    s["copy"] = os.path.join(folder, "Bracket (conflicted copy).FCStd")
    _design(s["original"], 40)
    _design(s["copy"], 45)
    doc = App.openDocument(s["original"])
    doc.getObject("Box").Length = 50  # unsaved here
    doc.recompute()
    s["doc"] = doc.Name
    h.fit()
    h.check("Bracket open with an unsaved change (2500)", abs(volume(doc) - 2500) < 1e-6, volume(doc))


def compare():
    from fission180 import versions_ui

    versions_ui.compare_files(s["copy"], s["original"])


def compared():
    d = vi.compare_dialog()
    h.check("the comparison is shown", d is not None, h.popups())
    rows = getattr(d, "rows", []) if d is not None else []
    found = [r for r in rows if "volume" in r[0].lower()]
    h.check(
        "the files' volumes: 2250 and 2000 (not the 2500 only in the window)",
        found and found[0][1] == "2250.00" and found[0][2] == "2000.00",
        found,
    )
    doc = App.getDocument(s["doc"])
    h.check("the open design still has its unsaved change", abs(volume(doc) - 2500) < 1e-6, volume(doc))
    h.check("and is still marked as changed", Gui.getDocument(s["doc"]).Modified)
    h.shot("compared")
    d.close()


h.run("files_compare_open_changed", [setup, compare, compared], paced_by="state")
