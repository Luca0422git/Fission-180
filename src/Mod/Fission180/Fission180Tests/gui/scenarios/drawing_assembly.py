# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing of two components: Contents, the parts list (TABLES > Table) and balloons
(TABLES > Balloon), with real clicks.

drawing_fixtures.assembly: Plate (80 x 50 x 8) and Post (20 x 20 x 30) standing on it.

A  File > New Drawing, Contents Select, Post unticked, OK; the base view placed: the
   drawing shows the plate only (one body, 80 wide).
B  Workspace > Design; File > New Drawing, Full Assembly; base view Front at 1:1 at
   (150, 180) by a click: both components on it.
C  TABLES > Balloon before there is a parts list: it says to make the parts list first.
D  TABLES > Table: the table follows the mouse; a click at (290, 120): the parts list's top
   left corner is as high, its right side on the frame; rows 1 Plate and 2 Post, Qty 1 each; balloons 1 and 2 on the
   view, each pointing at its own component, outside the view. OK: no outline is left.
E  TABLES > Balloon: a click on empty paper says to click a component's edge; a click on
   the Post's top edge, then above it: balloon 2; on the Plate's bottom edge, then below
   it: balloon 1; Enter. Ctrl+Z removes both (one step); Ctrl+Y brings them back.
F  The Post renamed Pillar (by script): the parts list's row 2 says Pillar. A third
   component, Pin, added to the design (by script): the Full Assembly drawing's view shows
   it and the parts list has row 3 Pin; the plate-only drawing (Select) stays as it was.
   The Pillar moved 40 mm to the right (by script, one undo step): the view draws it
   there (90 wide), and every balloon's arrow is still on its own part (they stayed where
   they were put: known issue fixed 2026-12-17); Undo: back.
G  Table again: this drawing already has a parts list.
H  The browser's right-click menu of the first drawing (Open Drawing, Rename, Delete);
   Delete: that drawing, its view and its tab are gone, the other drawing (still the
   active tab) and the components stay; Undo (the quick-access button) brings it back
   with its view.
"""

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import drawing_fixtures as fx
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h

BASE = (150.0, 180.0)
TABLE_AT = (290.0, 120.0)
state = {}


def new_design():
    s.new_design("Asm")()
    (state["plate"], state["plate_body"]), (state["post"], state["post_body"]) = fx.assembly(
        App.ActiveDocument
    )
    h.fit()


def base():
    return d.bases()[0]


def at(u, v):
    from fission180 import drawing

    return drawing.local_to_page(base(), (u, v))


def balloons():
    from fission180 import drawing

    page = d.page()
    return [o for o in drawing.annotations(page) if o.TypeId == drawing.BALLOON] if page else []


def table():
    from fission180 import drawing

    return drawing.parts_list_of(d.page())


def rows():
    from fission180 import drawing

    t = table()
    return [(r["Item"], r["PartNumber"], r["Qty"]) for r in drawing.table_rows(t)] if t else []


def pointed_at(balloon):
    """The component a balloon's arrow is on."""
    from fission180 import components, drawing

    view = balloon.SourceView
    origin, _spot = drawing.balloon_page_points(balloon)
    body = drawing.component_at(view, drawing.page_to_local(view, origin))
    comp = components.component_of(body) if body is not None else None
    return comp.Label if comp is not None else None


# -- A ------------------------------------------------------------------------------------------
def a_check():
    from fission180 import drawing

    page = d.page()
    sources = [b.Name for b in page.Fission180Sources]
    h.check("the drawing shows one body", sources == [state["plate_body"].Name], sources)
    view = base()
    h.check("the view shows it", [b.Name for b in view.Source] == sources)
    w, _h = drawing.view_extent(view)
    h.check("80 wide", abs(2 * w - 80.0) < 1e-3, 2 * w)


def b_design():
    d.workspace("Design")


# -- C ------------------------------------------------------------------------------------------
def c_balloon():
    h.check("both components on the view", len(base().Source) == 2, base().Source)
    h.ribbon("Balloon")


def c_refused():
    tip = d.tooltip_text()
    h.check("make the parts list first", "parts list first" in tip, tip)
    h.check("no Balloon dialog", d.panel() is None, d.panel())


# -- D ------------------------------------------------------------------------------------------
def d_table():
    h.ribbon("Table")


def d_move():
    p = d.panel_of("TablePanel")
    if h.check("the Table dialog", p is not None, d.panel()):
        d.move_to(TABLE_AT[0] + 5, TABLE_AT[1] - 5)


def d_place():
    p = d.panel_of("TablePanel")
    h.check("its outline follows the mouse", p is not None and bool(p.overlay))
    d.click_at(*TABLE_AT)


def d_made():
    t = table()
    if not h.check("a parts list", t is not None):
        return
    from fission180 import drawing

    # (150.2 mm wide, it would end at 440, on a sheet 420 wide whose frame is at 410: since
    # 2026-12-22 it is pulled in so far that it ends there; its height is where clicked)
    corner, (x0, _y0, x1, _y1) = list(t.Fission180Corner), drawing.view_rect_of_symbol(t)
    h.check(
        "its top left corner as high as clicked, its right side on the frame",
        abs(x1 - 410.0) < 1e-6 and x0 < TABLE_AT[0] and abs(corner[1] - TABLE_AT[1]) < 0.5,
        (corner, x0, x1),
    )
    h.check("rows 1 Plate, 2 Post", rows() == [(1, "Plate", 1), (2, "Post", 1)], rows())
    found = sorted(balloons(), key=lambda b: b.Text)
    h.check("balloons 1 and 2", [b.Text for b in found] == ["1", "2"], [b.Text for b in found])
    h.check(
        "each on its own component",
        [pointed_at(b) for b in found] == ["Plate", "Post"],
        [pointed_at(b) for b in found],
    )

    half_w, half_h = drawing.view_extent(base())
    outside = []
    for b in found:
        u, v = drawing.page_to_local(base(), drawing.balloon_page_points(b)[1])
        outside.append(abs(u) > half_w or abs(v) > half_h)
    h.check("outside the view", all(outside), outside)
    d.ok()


def d_done():
    h.check("OK closes it", d.panel() is None)
    h.check("no outline left on the sheet", d.previews_left() == 0, d.previews_left())
    h.shot("d-parts-list")


# -- E ------------------------------------------------------------------------------------------
def e_start():
    state["count"] = len(balloons())
    h.ribbon("Balloon")


def e_paper():
    if h.check("the Balloon dialog", d.panel_of("BalloonPanel") is not None, d.panel()):
        d.click_at(60, 250)


def e_said():
    p = d.panel_of("BalloonPanel")
    h.check(
        "click a component's edge",
        p is not None and "edge of a component" in p.message.text(),
        p and p.message.text(),
    )
    d.click_at(*at(0, 19))  # the Post's top edge


def e_place_post():
    d.move_to(*at(5, 35))
    d.click_at(*at(4, 34))


def e_plate():
    d.click_at(*at(-30, -19))  # the Plate's bottom edge


def e_place_plate():
    d.move_to(*at(-35, -35))
    d.click_at(*at(-36, -36))


def e_enter():
    d.key(QtCore.Qt.Key_Return)


def e_made():
    h.check("Enter ends", d.panel() is None, d.panel())
    h.check("no preview left on the sheet", d.previews_left() == 0, d.previews_left())
    found = balloons()[state["count"] :]
    h.check("two balloons more", len(found) == 2, [b.Text for b in found])
    h.check("2 then 1", [b.Text for b in found] == ["2", "1"], [b.Text for b in found])
    h.check(
        "on the Post, then the Plate",
        [pointed_at(b) for b in found] == ["Post", "Plate"],
        [pointed_at(b) for b in found],
    )
    d.undo()


def e_undone():
    h.check("Ctrl+Z: both gone", len(balloons()) == state["count"], len(balloons()))
    d.redo()


def e_redone():
    h.check("Ctrl+Y: both back", len(balloons()) == state["count"] + 2, len(balloons()))


# -- F ------------------------------------------------------------------------------------------
def f_rename():
    state["post"].Label = "Pillar"
    App.ActiveDocument.recompute()


def f_followed():
    h.check("row 2 says Pillar", rows() == [(1, "Plate", 1), (2, "Pillar", 1)], rows())
    from fission180 import components

    doc = App.ActiveDocument
    doc.openTransaction("Pin")
    part = components.new_component(doc, "Pin")
    body = components.new_body_in(doc, part, "Body1")
    box = body.newObject("PartDesign::AdditiveCylinder", "PinShape")
    box.Radius, box.Height = 3.0, 20.0
    box.Placement.Base = App.Vector(10, 10, 8)
    body.Tip = box
    doc.commitTransaction()
    doc.recompute()
    state["pin_body"] = body


def f_added():
    from fission180 import drawing

    h.check("row 3 Pin", rows() == [(1, "Plate", 1), (2, "Pillar", 1), (3, "Pin", 1)], rows())
    names = sorted(b.Name for b in base().Source)
    h.check("the view shows the pin", state["pin_body"].Name in names and len(names) == 3, names)
    plate_page = [p for p in drawing.drawings(App.ActiveDocument) if p.Label == "Asm Drawing"]
    plate_view = drawing.base_views(plate_page[0])[0] if plate_page else None
    h.check(
        "the plate-only drawing stays",
        plate_view is not None
        and [b.Name for b in plate_view.Source] == [state["plate_body"].Name],
        plate_view and plate_view.Source,
    )


def f_move():
    from fission180 import drawing

    state["width"] = 2 * drawing.view_extent(base())[0]
    doc = App.ActiveDocument
    doc.openTransaction("Move")
    state["post"].Placement = App.Placement(App.Vector(40, 0, 0), App.Rotation())
    doc.commitTransaction()
    doc.recompute()


def arrows_off():
    """[(balloon, its row's part, the part under its arrow)] of the balloons whose arrow is
    not on their own row's part."""
    names = {str(item): number for item, number, _qty in rows()}
    return [
        (b.Text, names.get(b.Text), pointed_at(b))
        for b in balloons()
        if pointed_at(b) != names.get(b.Text)
    ]


def f_moved():
    from fission180 import drawing

    width = 2 * drawing.view_extent(base())[0]
    h.check("the view draws the Pillar moved: 90 wide", abs(width - 90.0) < 1e-3, width)
    h.check(
        "every balloon's arrow is still on its own part",
        not arrows_off() and len(balloons()) == 4,
        (arrows_off(), len(balloons())),
    )
    d.undo()


def f_moved_back():
    from fission180 import drawing

    width = 2 * drawing.view_extent(base())[0]
    h.check("Undo: the Pillar back, 80 wide", abs(width - state["width"]) < 1e-3, width)
    h.check("the arrows went back with it", not arrows_off(), arrows_off())


# -- G ------------------------------------------------------------------------------------------
def g_table():
    h.ribbon("Table")


def g_refused():
    tip = d.tooltip_text()
    h.check("already has a parts list", "already has a parts list" in tip, tip)
    h.check("no Table dialog", d.panel() is None, d.panel())


# -- H ------------------------------------------------------------------------------------------
def drawing_names():
    from fission180 import drawing

    return sorted(p.Label for p in drawing.drawings(App.ActiveDocument))


def part_views():
    from fission180 import drawing

    return [o.Name for o in App.ActiveDocument.Objects if o.TypeId in drawing.VIEW_TYPES]


def h_menu():
    from Fission180Tests.gui import timeline_input as t

    state["views"] = part_views()
    entries = [e for e, _on in t.row_menu_entries("Asm Drawing")]
    h.check(
        "Open Drawing, Rename, Delete",
        all(x in entries for x in ("Open Drawing", "Rename", "Delete")),
        entries,
    )
    t.row_menu("Asm Drawing", "Delete")


def h_gone():
    h.check("the drawing is gone", drawing_names() == ["Asm Drawing 2"], drawing_names())
    from fission180 import drawing_ui

    tabs = [sub.windowTitle().replace("[*]", "") for sub in drawing_ui._area().subWindowList()]
    h.check("its tab closed", "Asm Drawing" not in tabs, tabs)
    h.check("its view too", len(part_views()) == len(state["views"]) - 1, part_views())
    h.check(
        "the components stay",
        abs(state["plate_body"].Shape.Volume - 80 * 50 * 8) < 1e-6
        and abs(state["post_body"].Shape.Volume - 20 * 20 * 30) < 1e-6
        and state["pin_body"].Shape.Volume > 0,
    )
    h.check(
        "the other drawing's tab stays", d.page() is not None and d.page().Label == "Asm Drawing 2"
    )
    from Fission180Tests.gui import timeline_input as t

    t.undo()


def h_back():
    h.check("Undo: the drawing is back", drawing_names() == ["Asm Drawing", "Asm Drawing 2"])
    h.check("with its view", sorted(part_views()) == sorted(state["views"]), part_views())


h.run(
    "drawing_assembly",
    [new_design]
    + d.drawing_steps(
        "plate",
        contents="Select",
        untick=("Post / Body1",),
        base_at=BASE,
        scale="1:1",
        orientation="Top",
    )
    + [a_check, b_design]
    + d.drawing_steps("asm", base_at=BASE, scale="1:1", orientation="Front")
    + [c_balloon, c_refused, d_table, d_move, d_place, d_made, d_done]
    + [e_start, e_paper, e_said, e_place_post, e_plate, e_place_plate, e_enter]
    + [e_made, e_undone, e_redone, f_rename, f_followed, f_added, f_move, f_moved]
    + [f_moved_back, g_table, g_refused]
    + [h_menu, h_gone, h_back],
    paced_by="state",
)
