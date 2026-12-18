# SPDX-License-Identifier: LGPL-2.1-or-later
"""An extrude keeps the profile it was made from when the sketch gets more curves (Fusion
keeps the profiles picked), only real input for the picks and the lines.

A sketch on XY with two rectangles (left 0..40 x 0..30, right 60..100 x 0..30). E, click
inside the left one, 10, OK: one block, 40 x 30 x 10. Double-click the sketch in the
timeline, L, a line from above the RIGHT rectangle to below it, Esc, Finish Sketch: the
block is as it was (the right one is not extruded, nothing fails). Again with a line across
the LEFT rectangle, the one extruded: still the same block (before, only one of the two
pieces the line made was kept, silently: 6000). Saved, closed, opened again: the same; a
line across it after opening: still the same.

Hand-derived: 40 * 30 * 10 = 12000.
"""
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import arrow_input as arrows
from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import x_input as x

V = App.Vector
s = {}
BLOCK = 12000.0


def panel():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed else None


def near(a, b, tol=1e-6):
    return abs(a - b) <= tol * max(1.0, abs(b))


def failing():
    return [o.Name for o in App.ActiveDocument.Objects if "Invalid" in o.State or "Error" in o.State]


def extrude_feature():
    from fission180 import extrude

    found = [o for o in App.ActiveDocument.Objects if extrude.is_extrude(o)]
    return found[0] if found else None


def profile_subs():
    feature = extrude_feature()
    if feature is None or "Profile" not in feature.PropertiesList or not feature.Profile:
        return []
    subs = feature.Profile[1]
    return [subs] if isinstance(subs, str) else list(subs)


def sketch_title():
    for title in ui.timeline_titles():
        if title.startswith("Sketch"):
            return title
    return None


def unchanged(what):
    h.check("%s: the block is as it was" % what, near(h.solid_volume(), BLOCK), h.solid_volume())
    h.check("%s: nothing fails" % what, not failing(), failing())


# -- the block from the left rectangle ---------------------------------------------------------
def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("KeepsProfile")
    h.check("the X server takes test input (XTEST)", x.available())
    h.fit()


def create_sketch():
    h.ribbon("Create Sketch")


def pick_xy():
    pl.click_square("XY_Plane")


def draw():
    sk = h.in_sketch()
    h.check("sketch open on XY", sk is not None)
    if sk:
        h.draw_rectangle(sk, 0, 0, 40, 30)
        h.draw_rectangle(sk, 60, 0, 100, 30)
        s["sk"] = sk


def finish_sketch():
    h.ribbon("Finish Sketch")


def after_finish():
    h.check("left the sketch", h.in_sketch() is None)
    h.fit()


def press_e():
    h.press("e")


def two_profiles():
    p = panel()
    h.check("E opens the Extrude dialog", p is not None)
    regions = len(p.picker.regions) if p and p.picker else 0
    h.check("the sketch shows two profiles", regions == 2, regions)


def click_left():
    pl.click_on_plane(V(10, 10, 0))
    arrows.type_distance("10")


def left_extruded():
    p = panel()
    h.check("one profile picked", p is not None and len(p.profiles) == 1, p and p.profiles)
    h.check("the left block: 12000", near(h.solid_volume(), BLOCK), h.solid_volume())
    h.task_button("OK")


def after_ok():
    h.check("OK closed the dialog", panel() is None)
    unchanged("OK")
    h.check("the extrude names one sketch area", len(profile_subs()) == 1, profile_subs())


# -- a line across the other rectangle, then across the extruded one -------------------------
def line_steps(tag, x_mm):
    """Double-click the sketch in the timeline, L, a line from above the rectangles to below
    them at x = x_mm, Esc twice, Finish Sketch."""

    def edit():
        title = sketch_title()
        h.check("%s: the sketch is in the timeline" % tag, title is not None, ui.timeline_titles())
        ui.double_click_timeline(title or "?")

    def line_tool():
        sk = h.in_sketch()
        h.check("%s: the sketch is open" % tag, sk is not None and sk is s["sk"], sk)
        st.s["sk"] = sk
        s["count"] = sk.GeometryCount if sk is not None else 0
        h.fit()
        h.press("l")

    def first():
        x.click(h.screen_point(st.g(V(x_mm, 45, 0))))
        h.settle()

    def second():
        x.click(h.screen_point(st.g(V(x_mm, -15, 0))))
        h.settle()

    def stop():
        st.esc()
        st.esc()
        Gui.Selection.clearSelection()

    def drawn():
        sk = h.in_sketch()
        added = (sk.GeometryCount - s["count"]) if sk is not None else 0
        h.check("%s: one line drawn across" % tag, added == 1, added)
        h.ribbon("Finish Sketch")

    def finished():
        h.check("%s: left the sketch" % tag, h.in_sketch() is None)
        h.fit()
        unchanged(tag)

    for fn, name in ((edit, "edit"), (line_tool, "line_tool"), (first, "first"),
                     (second, "second"), (stop, "stop"), (drawn, "drawn"), (finished, "finished")):
        fn.__name__ = "%s_%s" % (tag.replace(" ", "_"), name)
    return [edit, line_tool, first, second, stop, drawn, finished]


def picked_kept():
    h.check(
        "the line across the extruded area: the extrude takes both pieces of it",
        len(profile_subs()) == 2,
        profile_subs(),
    )
    h.shot("1-kept")


# -- saved and opened again ---------------------------------------------------------------------
def save_close():
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-keeps-"), "keeps.FCStd")
    s["path"] = path
    App.ActiveDocument.saveAs(path)
    App.closeDocument(App.ActiveDocument.Name)


def reopen():
    App.openDocument(s["path"])
    s["sk"] = [o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject"][0]
    h.fit()


def reopened():
    unchanged("opened again")


h.run(
    "extrude_keeps_profile",
    [new_design, create_sketch, pick_xy, draw, finish_sketch, after_finish, press_e,
     two_profiles, click_left, left_extruded, after_ok]
    + line_steps("other area", 80)
    + line_steps("picked area", 20)
    + [picked_kept, save_close, reopen, reopened]
    + line_steps("after opening", 30),
    paced_by="state",
)
