# SPDX-License-Identifier: LGPL-2.1-or-later
"""Two bodies in one form, in the browser, in a component that stands somewhere else, saved in the middle.

A  Two boxes in one visit: Body1 and Body2 in the Bodies folder; Body2's eye hides it (a click there
   finds nothing); a click on its row picks it; F2 renames it Wheel; Ctrl+Z.
B  Finish Form: two bodies, ONE step in the timeline. A double click on it: both again, no third row.
   Body2 deleted from the browser; Finish Form: one body left. Ctrl+Z, Ctrl+Z...: both again.
C  Saved in the middle of a form, closed and opened: the form is open, with its cage.
D  In a component moved 100 mm along X: a box made there, a point dragged: the form stands where the
   component stands, and so does the finished body."""

import os

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

V = App.Vector
keep = {}


def two():
    from fission180 import form_cage as fc
    from fission180 import form_tools as ft

    one = fc.box(30, 30, 30, (2, 2, 2), (-30, 0, 0))
    f.session().edit("Box", ft.join(one, fc.box(20, 20, 20, (2, 2, 2), (30, 0, 0))))


def a_rows():
    rows = i.browser_labels()
    h.check("both in the browser", rows.count("Body1") == 1 and rows.count("Body2") == 1, rows)
    h.fit()
    h.shot("rows")
    s.click_browser_row("Body2")


def a_picked():
    h.check("its row picks it", len(f.picked("faces")) == 24 and min(f.picked("faces")) == 24,
            f.picked("faces"))  # fmt: skip
    tree = s.browser()
    from fission180 import browser_core

    node = next(n for n in browser_core.walk(tree._tree) if n["label"] == "Body2")
    keep["key"] = node["key"]
    tree.toggle_eye(node["key"])


def a_hidden():
    h.check("hidden", not f.session().visit.bodies[1].shown and f.session().view.look.count == 24 * 64)
    f.session().clear()
    h.click(V(30, 0, 10))
    h.check("not there for a click", not any(f.session().picks.values()), f.session().picks)
    s.browser().toggle_eye(keep["key"])


def a_rename():
    h.check("shown again", f.session().visit.bodies[1].shown)
    s.browser()._renamed(keep["key"], "Wheel")


def a_renamed():
    h.check("Wheel", i.browser_labels().count("Wheel") == 1, i.browser_labels())
    i.undo()


def b_finish():
    h.check("Ctrl+Z: Body2", i.browser_labels().count("Body2") == 1, i.browser_labels())
    h.ribbon("Finish Form")


def b_done():
    h.check("two bodies, one step", len(f.steps_made()) == 2 and len(i.timeline_titles()) == 1,
            (len(f.steps_made()), i.timeline_titles()))  # fmt: skip
    h.check("their names", sorted(o.getParentGeoFeatureGroup().Label for o in f.steps_made())
            == ["Body1", "Body2"])  # fmt: skip
    s.timeline_double_click(f.steps_made()[0])


def b_open():
    rows = i.browser_labels()
    h.check("both, once each", rows.count("Body1") == 1 and rows.count("Body2") == 1, rows)
    s.browser().delete([{"kind": "form_body", "key": "form_body:Body2", "object": None}])


def b_deleted():
    h.check("one left", [b.name for b in f.session().visit.bodies] == ["Body1"] and len(f.cage().faces) == 24)
    h.ribbon("Finish Form")


def b_one():
    h.check("one body, one step", len(f.steps_made()) == 1 and len(i.timeline_titles()) == 1,
            (f.steps_made(), i.timeline_titles()))  # fmt: skip
    h.check("no Body2", "Body2" not in i.browser_labels(), i.browser_labels())
    i.undo()


def b_back():
    h.check("Ctrl+Z: in the form, one body", f.session() is not None and len(f.cage().faces) == 24)
    i.undo()


def b_back2():
    h.check("Ctrl+Z: both in the form", len(f.cage().faces) == 48, len(f.cage().faces))
    i.undo()


def b_end():
    h.check("Ctrl+Z: before Edit Form", f.session() is None and len(f.steps_made()) == 2)
    s.timeline_double_click(f.steps_made()[0])


def c_save():
    f.session().edit("Move", f.cage().copy(f.cage().points + (0.0, 0.0, 5.0)))
    keep["text"] = f.cage().to_text()
    keep["path"] = os.path.join(h.OUT_DIR, "form_middle.FCStd")
    App.ActiveDocument.saveAs(keep["path"])
    name = App.ActiveDocument.Name
    App.closeDocument(name)


def c_open():
    from fission180 import form_ui

    h.check("closed with its design", not form_ui.SESSIONS, form_ui.SESSIONS)
    App.openDocument(keep["path"])


def c_there():
    h.check("open in the middle of the form", f.session() is not None and f.cage().to_text() == keep["text"])
    h.check("FORM in front", f.tab()[0] == "form", f.tab())
    s.menu("FINISH FORM", "Cancel Form")


def c_cancelled():
    h.check("cancelled: the bodies as they were", f.session() is None and len(f.steps_made()) == 2
            and abs(min(o.Shape.BoundBox.ZMin for o in f.steps_made()) + 12) < 4)  # fmt: skip


def d_component():
    from fission180 import components

    doc = App.ActiveDocument
    part = components.new_component(doc)
    part.Placement = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 90))
    components.set_active(part)
    doc.recompute()
    keep["part"] = part.Name
    h.ribbon("Create Form")


def d_box():
    from fission180 import form_cage as fc

    f.session().edit("Box", fc.box(20, 20, 20))
    h.fit()
    h.ribbon("Edit Form")


def d_drag():
    top = f.nearest("points", 100, 0, 10)
    h.check("it stands at the component", (f.place("points", top) - V(100, 0, 8)).Length < 5,
            f.place("points", top))  # fmt: skip
    f.click("points", top)
    keep["top"] = top
    f.drag_arrow(0, 6)


def d_moved():
    way = f.cage().points[keep["top"]]
    h.check("X of the form is Y of the design", way[0] > 3 and abs(way[1]) < 1e-6, way)
    h.shot("component")
    h.task_button("OK")


def d_finish():
    h.ribbon("Finish Form")


def d_end():
    step = f.steps_made()[-1]
    body = step.getParentGeoFeatureGroup()
    h.check("in the component", body.getParentGeoFeatureGroup().Name == keep["part"])
    from fission180 import bodies

    x = bodies.global_shape(step).BoundBox.Center.x
    h.check("where it was drawn", abs(x - 100) < 4, x)
    h.press(QtCore.Qt.Key_Escape)


h.run("form_bodies",
      [i.new_design("FormBodies"), lambda: h.ribbon("Create Form"), two, a_rows, a_picked, a_hidden, a_rename,
       a_renamed, b_finish, b_done, b_open, b_deleted, b_one, b_back, b_back2, b_end, c_save, c_open,
       c_there, c_cancelled, d_component, d_box, d_drag, d_moved, d_finish, d_end], paced_by="state")  # fmt: skip
