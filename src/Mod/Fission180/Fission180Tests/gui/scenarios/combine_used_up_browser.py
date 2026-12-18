# SPDX-License-Identifier: LGPL-2.1-or-later
"""Bodies a Combine used up are gone from the design, as in Fusion (known issue "Combine leaves
the bodies it used up in the browser, hidden"), only real input.

Body1 = -20..20 x -15..15 x 10, Body2 = 10..50 x -15..15 x 10 (New Body), Body3 = 70..100 x
-15..15 x 10 (New Body, apart). Combine Join Body1 + Body2 (Keep Tools off): Body2 is used up.

  U1 the browser's Bodies folder lists Body1 and Body3 only.
  U2 another dialog open (Move/Copy, a new Combine): Body2 stays out of the browser (it came back,
     hidden, while any body tool's dialog was open). In the new Combine, Body3 as the target and
     Body1 as a tool: Body1 stays listed while the dialog is open (its own tool); Esc.
  U3 right-click the design > Show All Bodies: Body2 stays hidden (it was shown). Hide Body3 with
     its eye; the 3D view's marking menu > Show All: Body3 shows, Body2 stays hidden, and no
     sketch, origin plane or step inside a body is turned on (FreeCAD's Show All Objects did).
  U4 double-click the Combine in the timeline: while it is edited Body2 is listed (Fusion rolls
     back to before the Combine, where it exists); Cancel: out again.
  U5 Roll History Marker to Body2's extrude: Body2 listed and shown; the timeline's end: gone.
  U6 Delete the Combine in the timeline: Body2 listed and shown; Ctrl+Z: gone, hidden.
  U7 save, close, open again: Body2 not listed, hidden; Show All Bodies leaves it hidden. The
     file is saved with Body2 on show, as Show All Bodies left a design before: hidden on opening
     (it has no row to hide it with).
  U8 edit the Combine, Keep Tools on, OK: Body2 listed and shown.
"""
import os
import tempfile

import FreeCAD as App
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import rebuild_steps as rs
from Fission180Tests.gui import timeline_input as ti
from Fission180Tests.gui import widget_input as w

V = App.Vector
state = {}


def body(i):
    found = s.bodies()
    return found[i] if len(found) > i else None


def combine():
    found = s.steps_of_kind("Combine")
    return found[0] if found else None


def listed():
    """The names in the rows of the browser's Bodies folder (without the active body's dot)."""
    return [row.split("  ")[0].strip() for row in (ti.children("Bodies") or [])]


def design_row():
    return App.ActiveDocument.Label


def extrude_of(b):
    found = [
        o
        for o in b.Group
        if "BaseFeature" in o.PropertiesList and o.TypeId != "PartDesign::FeatureBase"
    ]
    return found[0] if found else None


def timeline_menu(obj, entry):
    tl = ti.tl()
    tl.refresh(force=True)
    QtWidgets.QApplication.processEvents()
    for button in tl._buttons:
        if button.item.name == obj.Name:
            h.check("timeline menu %s > %s" % (obj.Label, entry), w.right_click(button, w.center(button), entry))
            return
    h.check("timeline shows %s" % obj.Name, False, tl.titles())


def solid_shown(b):
    from fission180 import body_visibility

    return body_visibility.body_shown(b)


# -- the part ---------------------------------------------------------------------------------
def combine_open():
    h.click_empty()
    h.fit()
    h.ribbon("Combine")


def combine_target():
    pl.click_on_plane(V(-10, 0, 10))


def combine_tool():
    pl.click_on_plane(V(40, 0, 10))


def combine_ok():
    h.task_button("OK")


def joined():
    h.check("joined: Body1 21000", s.close(s.volume(body(0)), 21000), s.volume(body(0)))
    h.check("Body2 used up (hidden)", not s.shown(body(1)))
    state["e2"] = extrude_of(body(1))


# -- U1 ---------------------------------------------------------------------------------------
def u1_listed():
    h.check("U1: Bodies lists Body1 and Body3", listed() == ["Body1", "Body3"], listed())


# -- U2 ---------------------------------------------------------------------------------------
def u2_move_open():
    h.click_empty()
    h.ribbon("Move/Copy")


def u2_move_listed():
    h.check("U2: Move/Copy open", s.panel() is not None, s.panel())
    h.check(
        "U2: Move/Copy open: Body2 is not back in the browser",
        listed() == ["Body1", "Body3"],
        listed(),
    )


def u2_move_escape():
    h.press(QtCore.Qt.Key_Escape)


def u2_combine_open():
    h.check("U2: Move/Copy closed", s.panel() is None)
    combine_open()


def u2_combine_listed():
    h.check("U2: Combine open", s.panel() is not None, s.panel())
    h.check(
        "U2: a new Combine open: Body2 is not back in the browser",
        listed() == ["Body1", "Body3"],
        listed(),
    )


def u2_target():
    pl.click_on_plane(V(85, 0, 10))  # Body3


def u2_tool():
    pl.click_on_plane(V(-10, 0, 10))  # Body1


def u2_own_tool_listed():
    p = s.panel()
    if h.check("U2: Body3 target, Body1 tool", p is not None and p.options["tools"] == [body(0)], p and p.options):
        h.check("U2: the preview joins Body1 to Body3", s.close(s.volume(body(2)), 9000 + 21000), s.volume(body(2)))
    h.check(
        "U2: the open Combine's own tool (Body1) stays listed, Body2 does not",
        listed() == ["Body1", "Body3"],
        listed(),
    )


def u2_combine_escape():
    h.press(QtCore.Qt.Key_Escape)


def u2_back():
    h.check("U2: Esc: no second Combine", len(s.steps_of_kind("Combine")) == 1, s.steps_of_kind("Combine"))
    h.check("U2: Body1 shown again", solid_shown(body(0)))
    h.check("U2: after the dialogs: Body1 and Body3", listed() == ["Body1", "Body3"], listed())
    h.check("U2: Body2 still hidden", not solid_shown(body(1)))


# -- U3 ---------------------------------------------------------------------------------------
def u3_show_all_bodies():
    ti.row_menu(design_row(), "Show All Bodies")


def u3_still_hidden():
    h.check("U3: Show All Bodies: Body1 and Body3 shown", solid_shown(body(0)) and solid_shown(body(2)))
    h.check("U3: Show All Bodies leaves the used-up Body2 hidden", not solid_shown(body(1)))
    h.check("U3: and out of the browser", listed() == ["Body1", "Body3"], listed())


def u3_hide_body3():
    ti.click_eye("Body3")


def _shown_insides():
    """Names of what Show All must leave as it is: sketches, origin planes and axes, and the
    steps of each body but its end (its Tip)."""
    doc = App.ActiveDocument
    found = set()
    for obj in doc.Objects:
        vobj = getattr(obj, "ViewObject", None)
        if vobj is None or not vobj.Visibility:
            continue
        if obj.TypeId == "Sketcher::SketchObject" or getattr(obj, "Role", None) in (
            "X_Axis", "Y_Axis", "Z_Axis", "XY_Plane", "XZ_Plane", "YZ_Plane", "Origin"
        ):
            found.add(obj.Name)
        elif obj.isDerivedFrom("PartDesign::Feature"):
            owner = obj.getParentGeoFeatureGroup()
            if owner is not None and getattr(owner, "Tip", None) is not obj:
                found.add(obj.Name)
    return found


def u3_marking_show_all():
    h.check("U3: Body3 hidden by its eye", not solid_shown(body(2)))
    state["insides"] = _shown_insides()
    h.fit()
    menu = rs.open_marking_menu(V(0, 70, 0))
    if menu is not None:
        rs.click_marking_row(menu, "Show All")


def u3_marking_done():
    h.check("U3: marking menu Show All shows the hidden Body3", solid_shown(body(2)))
    h.check("U3: marking menu Show All leaves the used-up Body2 hidden", not solid_shown(body(1)))
    h.check(
        "U3: marking menu Show All shows no sketch, origin plane or inner step (Fusion's shows "
        "bodies and components)",
        _shown_insides() == state["insides"],
        sorted(_shown_insides() - state["insides"]),
    )
    h.check("U3: Body1 still 21000", s.close(s.volume(body(0)), 21000), s.volume(body(0)))


# -- U4 ---------------------------------------------------------------------------------------
def u4_edit():
    s.timeline_double_click(combine())


def u4_editing():
    p = s.panel()
    h.check("U4: edit dialog open", p is not None and p.editing, p)
    h.check("U4: while the Combine is edited Body2 is listed", "Body2" in listed(), listed())


def u4_cancel():
    h.task_button("Cancel")


def u4_cancelled():
    h.check("U4: dialog closed", s.panel() is None)
    h.check("U4: Cancel: Body2 out again", listed() == ["Body1", "Body3"], listed())
    h.check("U4: Cancel: Body2 hidden", not solid_shown(body(1)))


# -- U5 ---------------------------------------------------------------------------------------
def u5_roll():
    timeline_menu(state["e2"], "Roll History Marker Here")


def u5_rolled():
    h.check("U5: rolled back: Body1 12000", s.close(s.volume(body(0)), 12000), s.volume(body(0)))
    h.check("U5: rolled back: Body2 listed", "Body2" in listed(), listed())
    h.check("U5: rolled back: Body2 shown", solid_shown(body(1)))


def u5_end():
    w.click(ti.tl().findChild(QtWidgets.QToolButton, "Fission180Timeline_end"))


def u5_at_end():
    h.check("U5: at the end: 21000", s.close(s.volume(body(0)), 21000), s.volume(body(0)))
    h.check("U5: at the end: Body2 out", listed() == ["Body1", "Body3"], listed())
    h.check("U5: at the end: Body2 hidden", not solid_shown(body(1)))


# -- U6 ---------------------------------------------------------------------------------------
def u6_delete():
    timeline_menu(combine(), "Delete")


def u6_deleted():
    h.check("U6: no Combine", combine() is None)
    h.check("U6: deleted: Body2 listed", "Body2" in listed(), listed())
    h.check("U6: deleted: Body2 shown", solid_shown(body(1)))


def u6_undo():
    s.undo()


def u6_undone():
    h.check("U6: undo: Combine back, 21000", s.close(s.volume(body(0)), 21000), s.volume(body(0)))
    h.check("U6: undo: Body2 out", listed() == ["Body1", "Body3"], listed())
    h.check("U6: undo: Body2 hidden", not solid_shown(body(1)))


# -- U7 ---------------------------------------------------------------------------------------
def u7_save_close():
    from fission180 import body_visibility, bodies

    doc = App.ActiveDocument
    state["path"] = os.path.join(tempfile.mkdtemp(), "combine_used_up_browser.FCStd")
    # saved as an earlier version left it after Show All Bodies: the used-up Body2 on show
    # (paused, so this version does not hide it again first)
    bodies.pause(doc)
    try:
        body_visibility.show_body(body(1), True)
        h.check("U7: saved with Body2 on show", solid_shown(body(1)))
        doc.saveAs(state["path"])
    finally:
        bodies.resume(doc)
    App.closeDocument(doc.Name)


def u7_open():
    App.openDocument(state["path"])
    QtWidgets.QApplication.processEvents()


def _opened_and_settled():
    doc = App.ActiveDocument
    if doc is None or getattr(doc, "Restoring", False) or len(s.bodies()) != 3:
        return False
    return not solid_shown(body(1))


u7_open.done = _opened_and_settled  # (the design opened and its used-up body hidden)


def u7_reopened():
    h.check("U7: reopened: three bodies in the file", len(s.bodies()) == 3, [b.Label for b in s.bodies()])
    h.check("U7: reopened: Body2 out of the browser", listed() == ["Body1", "Body3"], listed())
    h.check("U7: reopened: Body2 (saved on show) hidden", not solid_shown(body(1)))
    h.check("U7: reopened: Body1 and Body3 shown", solid_shown(body(0)) and solid_shown(body(2)))
    h.fit()


def u7_show_all_bodies():
    ti.row_menu(design_row(), "Show All Bodies")


def u7_still_hidden():
    h.check("U7: Show All Bodies after reopening leaves Body2 hidden", not solid_shown(body(1)))


# -- U8 ---------------------------------------------------------------------------------------
def u8_edit():
    s.timeline_double_click(combine())


def u8_keep_tools():
    p = s.panel()
    if h.check("U8: edit dialog open", p is not None):
        s.toggle(p.keep_tools)
        h.check("U8: Keep Tools ticked", p.keep_tools.isChecked())


def u8_ok():
    h.task_button("OK")


def u8_kept():
    h.check("U8: dialog closed", s.panel() is None)
    h.check("U8: Keep Tools: Body2 listed", listed() == ["Body1", "Body2", "Body3"], listed())
    h.check("U8: Keep Tools: Body2 shown", solid_shown(body(1)))
    h.check("U8: Body1 still 21000", s.close(s.volume(body(0)), 21000), s.volume(body(0)))


h.run(
    "combine_used_up_browser",
    [s.new_design("UsedUp")]
    + s.box_steps("body1", (-20, -15, 20, 15), 10, V(12, -22, 0))
    + s.box_steps("body2", (10, -15, 50, 15), 10, V(5, -24, 0), new_body=True)
    + s.box_steps("body3", (70, -15, 100, 15), 10, V(5, -24, 0), new_body=True)
    + [
        combine_open,
        combine_target,
        combine_tool,
        combine_ok,
        joined,
        u1_listed,
        u2_move_open,
        u2_move_listed,
        u2_move_escape,
        u2_combine_open,
        u2_combine_listed,
        u2_target,
        u2_tool,
        u2_own_tool_listed,
        u2_combine_escape,
        u2_back,
        u3_show_all_bodies,
        u3_still_hidden,
        u3_hide_body3,
        u3_marking_show_all,
        u3_marking_done,
        u4_edit,
        u4_editing,
        u4_cancel,
        u4_cancelled,
        u5_roll,
        u5_rolled,
        u5_end,
        u5_at_end,
        u6_delete,
        u6_deleted,
        u6_undo,
        u6_undone,
        u7_save_close,
        u7_open,
        u7_reopened,
        u7_show_all_bodies,
        u7_still_hidden,
        u8_edit,
        u8_keep_tools,
        u8_ok,
        u8_kept,
    ],
    paced_by="state",
)
