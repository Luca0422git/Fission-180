# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ELECTRONICS workspace in the window, with real input (docs/fission180/parity/electronics.md).

N  File menu's command New Electronics Design with a design open: its Schematic opens as a tab of its own; the ribbon
   shows SCHEMATIC, no design timeline, none of the design's keys.
K  Ctrl+2 and Ctrl+1 in the editors change between the Schematic and the 2D PCB; their tabs carry the name.
B  The browser: one Electronics row with Schematic, 2D PCB, 3D PCB; a double-click opens; Rename; the tabs follow.
T  Clicks on the document tabs: the design's 3D view shows the 3D PCB tab with timeline and keys; back again.
W  The workspace menu: Design hides it all, Electronics brings it back; a second design stays in Design.
U  Undo of New Electronics Design closes the tabs, Redo brings the row back.
S  Save, close, open: the row is there and opens the Schematic.

The editors of other files (electronics_sch_ui, electronics_pcb_ui) may be missing or not finished: this scenario uses
stand-ins for them, so that it checks the workspace alone."""

import os
import tempfile

import FreeCAD as App
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import workspaces_steps as ws

NAME = "Lamp"
OTHER = "Bracket"
FOLDER = tempfile.mkdtemp(prefix="fission180-electronics-scenario-")
keep = {"closed": 0, "keys": []}
ELEC_TABS = ("elec_schematic", "elec_pcb", "elec_pcb3d", "elec_library")


def eu():
    from fission180 import electronics_ui

    return electronics_ui


class StandIn(QtWidgets.QTextEdit):
    """An editor's widget as small as can be: it says what reaches it."""

    def __init__(self, obj):
        super().__init__()
        self.setReadOnly(True)
        self.setPlainText(obj.Name)

    def closing(self):
        keep["closed"] += 1

    def keyPressEvent(self, event):
        keep["keys"].append(event.text())
        event.ignore()


class Editors:
    """Stands for electronics_sch_ui / electronics_pcb_ui."""

    def __init__(self, kind):
        self.kind = kind

    def open_editor(self, obj):
        eu().open_tab(obj, self.kind, lambda: StandIn(obj))


def shown():
    """(the ribbon's electronics tabs shown, the design timeline, the design's keys that are on)."""
    s = ws.state()
    return [t for t in s["tabs"] if t in ELEC_TABS], s["design_timeline"], s["keys"], s["button"]


FLAT = lambda tab: ([tab], False, [], "ELECTRONICS")  # noqa: E731
THREE_D = (["elec_pcb3d"], True, list(ws.DESIGN_KEYS), "ELECTRONICS")
DESIGN = ([], True, list(ws.DESIGN_KEYS), "DESIGN")


def is_(want):
    return lambda: shown() == want


def tab_names():
    from fission180 import electronics_tabs

    return ["%s %s" % (obj.Label, kind) for obj, kind, _page in electronics_tabs.pages()]


# -- the steps ------------------------------------------------------------------------------------------
def designs():
    eu()._MODULES["electronics_sch_ui"] = Editors("elec_schematic")
    eu()._MODULES["electronics_pcb_ui"] = Editors("elec_pcb")
    doc = App.newDocument(OTHER)
    st.block(doc, "Block", (30, 20, 10), (0, 0, 0))
    doc = App.newDocument(NAME)
    st.block(doc, "Foot", (20, 20, 5), (0, 0, 0))
    doc.recompute()
    h.fit()


designs.done = is_(DESIGN)
designs.done_what = "two designs in Design"


def new_one():
    ws.run_command("New Electronics Design")


new_one.done = is_(FLAT("elec_schematic"))
new_one.done_what = "the Schematic's tab with its ribbon"


def first_seen():
    s = ws.state()
    h.check("only the SCHEMATIC tab", s["tabs"] == ["elec_schematic"] and s["current"] == "elec_schematic", s["tabs"])
    h.check("the tab's name", tab_names() == ["Electronics Schematic"], tab_names())
    h.check("one electronics design", eu().active_design().Label == "Electronics")
    h.check("editor_in_front", eu().editor_in_front() == "elec_schematic" and eu().editor_in_front("elec_schematic"))
    h.expect_no_errors("New Electronics Design")
    h.shot("schematic")
    h.keyboard("2", QtCore.Qt.ControlModifier)


first_seen.done = is_(FLAT("elec_pcb"))
first_seen.done_what = "Ctrl+2: the 2D PCB"


def pcb_seen():
    h.check("both tabs", tab_names() == ["Electronics Schematic", "Electronics PCB"], tab_names())
    h.keyboard("m")
    h.keyboard("1", QtCore.Qt.ControlModifier)


pcb_seen.done = is_(FLAT("elec_schematic"))
pcb_seen.done_what = "Ctrl+1: the Schematic"


def browser_rows():
    h.check("a letter goes to the editor, not to Design", "m" in keep["keys"] and not h.busy(), keep["keys"])
    labels = st.browser_labels()
    h.check("the browser's rows", all(x in labels for x in ("Electronics", "Schematic", "2D PCB", "3D PCB")), labels)
    item, tree = st.browser_row("Electronics"), st.browser()
    tree.rename(item)
    h.keyboard_text("Lamp board\n")


browser_rows.done = lambda: tab_names() == ["Lamp board Schematic", "Lamp board PCB"]
browser_rows.done_what = "the tabs carry the new name"


def open_by_row():
    st.browser()._double_clicked(st.browser_row("2D PCB"), 1)


open_by_row.done = is_(FLAT("elec_pcb"))
open_by_row.done_what = "the row's double-click opens the 2D PCB"


def to_3d():
    h.check("no second tab was made", len(tab_names()) == 2, tab_names())
    bl.click_tab(NAME)


to_3d.done = is_(THREE_D)
to_3d.done_what = "the 3D view: the 3D PCB tab, the timeline and the design's keys"


def seen_3d():
    s = ws.state()
    h.check("only the 3D PCB tab", s["tabs"] == ["elec_pcb3d"], s["tabs"])
    h.check("the electronics design is no step of the timeline", "Lamp board" not in timeline(), timeline())
    h.expect_no_errors("the 3D view")
    h.shot("3d pcb")
    bl.click_tab("Lamp board Schematic")


def timeline():
    from fission180 import timeline_ops

    return [obj.Label for obj, _body in timeline_ops.steps(App.ActiveDocument)]


seen_3d.done = is_(FLAT("elec_schematic"))
seen_3d.done_what = "the Schematic by its tab"


def to_other():
    bl.click_tab(OTHER)


to_other.done = is_(DESIGN)
to_other.done_what = "the other design is in Design"


def back():
    bl.click_tab("Lamp board PCB")


back.done = is_(FLAT("elec_pcb"))
back.done_what = "the 2D PCB by its tab, from another design"


def to_design():
    h.check("its design is the active one", App.ActiveDocument.Name == NAME, App.ActiveDocument.Name)
    ws.menu("design")


to_design.done = is_(DESIGN)
to_design.done_what = "the workspace menu's Design"


def in_design():
    h.check("the tabs stay open", len(tab_names()) == 2, tab_names())
    h.expect_no_errors("Design")
    st.workspace("Electronics")


in_design.done = is_(FLAT("elec_schematic"))
in_design.done_what = "the workspace menu's Electronics opens the Schematic"


def undo_all():
    doc = App.getDocument(NAME)
    keep["was"] = keep["closed"]
    doc.undo()  # the name
    doc.undo()  # New Electronics Design


undo_all.done = lambda: tab_names() == [] and shown()[0] in ([], ["elec_pcb3d"])
undo_all.done_what = "Undo of New Electronics Design closes its tabs"


def redo_all():
    h.check("the editors were told", keep["closed"] == keep["was"] + 2, keep["closed"])
    h.expect_no_errors("Undo")
    App.getDocument(NAME).redo()
    App.getDocument(NAME).redo()


redo_all.done = lambda: "Lamp board" in st.browser_labels()
redo_all.done_what = "Redo brings the electronics design back"


def save_and_open():
    doc = App.getDocument(NAME)
    doc.recompute()
    path = os.path.join(FOLDER, "lamp.FCStd")
    doc.saveAs(path)
    eu().open_editor("elec_schematic")
    App.closeDocument(NAME)
    h.check("closing the design closes its tabs", tab_names() == [], tab_names())
    App.openDocument(path)


save_and_open.done = lambda: "Lamp board" in st.browser_labels()
save_and_open.done_what = "the opened design has its electronics"


def reopened():
    st.browser()._double_clicked(st.browser_row("Schematic"), 1)


reopened.done = is_(FLAT("elec_schematic"))
reopened.done_what = "the Schematic opens from the browser"


def finished():
    h.expect_no_errors("the end")
    ws.menu("design")


finished.done = is_(DESIGN)
finished.done_what = "back in Design"

steps = [
    designs,
    new_one,
    first_seen,
    pcb_seen,
    browser_rows,
    open_by_row,
    to_3d,
    seen_3d,
    to_other,
    back,
    to_design,
    in_design,
    undo_all,
    redo_all,
    save_and_open,
    reopened,
    finished,
]

h.run("electronics_workspace", steps, paced_by="state")
