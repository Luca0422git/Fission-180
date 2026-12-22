# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a fresh reader still missed in a workshop drawing made through the AI connector
(2026-12-22): real FreeCAD, no window; run by
Fission180Tests/unit/test_ai_drawing_readers_freecad.py. Prints "finish check BAD <what>" for every
failed check and "finish check done <n>" at the end.

The part: a plate 100 x 60 x 12 with two holes 8 through at (20, 15) and (80, 15), one 8 across and
5 deep at (50, 40), and a counterbored Hole 6.6 / 11 deep 6 at (20, 45).

1 The automatic sizes: "2x 8 THRU", "8, depth 5", "6.6 THRU", "11, depth 6". A plate made 20 thick
  with the holes left 12 deep: they say 12 deep. Words a person wrote there stay.
2 No text of the automatic drawing touches an outline, another text or the frame. One put on the
  outline is named by edit_drawing_dimension and by modify_drawing, with where it stands.
3 Automatic views have a centre mark on each hole; edit_drawing_view says how many were made.
4 get_drawing picture_only: a picture and no JSON.
5 The answers say that the drawing is saved with the design, and whether that has changes.
6 The general tolerance and the surface finish: asked for once with a workshop drawing, written over
  the title block, changed, carried to a new sheet, taken away.
7 A design opened again: for a moment its views are drawn and its dimensions measure from (0, 0) to
  (0, 0) (the window; seen there step by step). A look at that moment moves no number (one moved by
  20, and the design just opened was "changed": drawing_reopen, now and then on GitHub).
"""

import json
import os
import tempfile

import FreeCAD as App

from Fission180Tests.headless.drawing_workshop_check import _Ai
from fission180 import drawing, drawing_check, drawing_core, drawing_general

_count = [0]
DIA, DEEP = "\u2300", "\u21a7"


def _print(ok, what, detail=""):
    _count[0] += 1
    print("finish check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _part(ai):
    ai("new_design", name="Plate")
    ai("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 100, 60]}])
    ai("extrude", profile="Sketch1", distance=12, name="Plate")
    ai("create_sketch", plane="XY", geometry=[{"circle": [20, 15, 4]}, {"circle": [80, 15, 4]}])
    ai("extrude", profile="Sketch2", distance=12, operation="cut", name="Through")
    ai("create_sketch", plane="XY", offset=12, geometry=[{"circle": [50, 40, 4]}])
    ai("extrude", profile="Sketch3", distance=-5, operation="cut", name="Blind")
    top = {"normal": [0, 0, 1], "near": [90, 50, 12], "count": 1}
    ai(
        "hole", face=top, at=[20, 45, 12], diameter=6.6, extent="all",
        hole_type="counterbore", cbore_diameter=11, cbore_depth=6,
    )  # fmt: skip


def _page():
    return drawing.drawings(App.ActiveDocument)[-1]


def _texts(page):
    return {
        drawing.dimension_text(o): o
        for o in drawing.annotations(page)
        if o.TypeId == drawing.DIMENSION
    }


def holes(ai):
    said = ai("create_drawing", automatic=True, dimensions=True, sheet="A3")
    page = _page()
    want = {"2x %s8 THRU" % DIA, "%s8 %s 5" % (DIA, DEEP), DIA + "6.6 THRU"}
    want |= {"%s11 %s 6" % (DIA, DEEP)}
    got = _texts(page)
    plain = {"100", "60", "12", "20", "50", "80", "15", "40", "45"}
    _print(set(got) == want | plain, "3 no size to a hidden edge", sorted(set(got) - want - plain))
    _print(want <= set(got), "1 the holes say how deep they go", sorted(got))
    _print("Look at the sheet" not in said, "2 nothing to correct is told", said)
    _print(not drawing_check.problems(page), "2 a clean sheet", drawing_check.problems(page))
    top = next(v for v in drawing.all_views(page) if v.Label.startswith("Top"))
    x0, y0, x1, y1 = drawing.view_rect(top)
    for text in want & set(got):
        dim = got[text]
        x, y = drawing.view_position(dim.References2D[0][0])
        x, y = x + drawing._value(dim.X), y + drawing._value(dim.Y)
        _print(not (x0 < x < x1 and y0 < y < y1), "2 beside the view: %s" % text, (x, y))
    return said, page, top


def outline(ai, page, top):
    dim = next(o for t, o in _texts(page).items() if "2x" in t)
    was = drawing.view_position(top)
    was = [was[0] + drawing._value(dim.X), was[1] + drawing._value(dim.Y)]
    x0, y0, x1, _y1 = drawing.view_rect(top)
    edge = [(x0 + x1) / 2.0 + 12.0, y0]
    said = ai("edit_drawing_dimension", dimensions=[dim.Name], at=edge)
    _print("lies across an edge of Top" in said, "2 a text on the outline is told", said)
    _print("at [%g, %g]" % tuple(round(v, 1) for v in edge) in said, "2 with its place", said)
    found = json.loads(ai("get_drawing"))["drawings"][-1]
    _print("lies across an edge" in str(found.get("to_correct")), "2 get_drawing too", found)
    said = ai("modify_drawing", kind="move", items=[dim.Name], by=[1, 0])
    _print("lies across an edge of Top" in said, "2 and a move", said)
    said = ai("edit_drawing_dimension", dimensions=[dim.Name], at=was)
    _print("Look at the sheet" not in said, "2 back on free paper", said)


def marks(ai, page, top):
    made = drawing.auto_marks_of(top).get("marks", [])
    _print(len({(m[0], m[1]) for m in made}) == 4, "3 a centre mark on each hole", made)
    said = ai("edit_drawing_view", view=top.Name, center_marks={"holes": False, "cuts": False})
    _print("are gone" in said, "3 taken away is told", said)
    said = ai("edit_drawing_view", view=top.Name, center_marks={"holes": True})
    _print("5 automatic centre marks" in said, "3 made is told", said)


def reading(ai, folder):
    from fission180.ai import catalog

    page = _page()
    got = ai.run("get_drawing", {"drawing": page.Name, "picture_only": True, "width": 600}, ai.host)
    text = str(got.get("text"))
    _print("{" not in text and got.get("image_png_base64"), "4 only the picture", text[:300])
    kept = json.loads(ai("get_drawing"))["kept"]
    _print("saved with the design" in kept and "unsaved changes (save)" in kept, "5 kept", kept)
    ai("save", path=os.path.join(folder, "plate.FCStd"))
    said = ai("export_drawing", format="dxf", path=os.path.join(folder, "plate.dxf"))
    _print("saved with the design, which has no unsaved changes" in said, "5 after a save", said)
    _print("pdf (needs" not in str(catalog.mcp_tools()), "5 a PDF needs no window")


def general(ai, said, page):
    ask = "The sheet gives no general tolerance and no surface finish"
    _print(said.count(ask) == 1, "6 asked for once", said)
    again = ai("edit_title_block", general_tolerance="ISO 2768-mK", surface_finish="Ra 3.2")
    note = drawing_general.note_of(page)
    want = ["GENERAL TOLERANCES ISO 2768-mK", "SURFACE FINISH Ra 3.2 UNLESS STATED"]
    _print(note is not None and list(note.Text) == want, "6 the note", again)
    _print("Look at the sheet" not in again, "6 on free paper", again)
    block = drawing_core.title_block_rect("ISO", "A3", drawing.layout_of(page))
    _print(0 < drawing._value(note.Y) - block[3] < 25, "6 over the title block", note.Y)
    note.Text = [want[0], "BREAK ALL EDGES"]
    ai("edit_title_block", surface_finish="Ra 1.6")
    now = list(drawing_general.note_of(page).Text)
    want = [want[0], "SURFACE FINISH Ra 1.6 UNLESS STATED", "BREAK ALL EDGES"]
    _print(now == want, "6 a person's line stays", now)
    body = drawing._view_sources(drawing.all_views(page)[0])[0].Name
    added = ai("drawing_sheet", action="add", bodies=[body], dimensions=True)
    from fission180 import drawing_sheets

    new = drawing_sheets.sheets(page)[-1]
    _print(drawing_general.read(new)["surface_finish"] == "Ra 1.6", "6 on a new sheet", added)
    _print("The sheet gives no" not in added, "6 not asked for again", added)
    ai("drawing_sheet", action="delete", drawing=new.Name)
    drawing_general.note_of(page).Text = want[:2]
    ai("edit_title_block", general_tolerance="", surface_finish="")
    _print(drawing_general.note_of(page) is None, "6 taken away")


def followed(ai, page):
    dims = _texts(page)
    mine = next(o for t, o in dims.items() if DEEP + " 5" in t)
    ai("edit_drawing_dimension", dimensions=[mine.Name], suffix=" DEEP 5")
    said = ai("edit_step", step="Extrude1", set={"distance": 20})
    _print("Done" in said, "1 the plate is thicker", said)
    ai("get_drawing")
    got = sorted(_texts(page))
    _print("2x %s8 %s 12" % (DIA, DEEP) in got, "1 no longer through", got)
    _print(DIA + "8 DEEP 5" in got, "1 a person's words stay", got)


class _Unmeasured:
    """A dimension as TechDraw has it before it has measured it."""

    def __init__(self, dim):
        self.__dict__["dim"] = dim

    def __getattr__(self, name):
        return getattr(self.dim, name)

    def __setattr__(self, name, value):
        setattr(self.dim, name, value)

    def getLinearPoints(self):
        return [App.Vector(), App.Vector()]


def opened_again(ai, folder):
    from fission180 import drawing_dim_place

    path = os.path.join(folder, "again.FCStd")
    ai("save", path=path)
    name = App.ActiveDocument.Name
    known = [k for k in drawing_dim_place._LAST if k[0] == name]
    App.closeDocument(name)
    left = [k for k in drawing_dim_place._LAST if k[0] == name]
    _print(known and not left, "7 a closed design's places are forgotten", (len(known), left))
    App.openDocument(path)
    dim = next(o for t, o in _texts(_page()).items() if t == "100")
    was = (dim.X.Value, dim.Y.Value)
    seen = [drawing_dim_place.follow(one) for one in (_Unmeasured(dim), dim, _Unmeasured(dim), dim)]
    now = (dim.X.Value, dim.Y.Value)
    _print(not any(seen) and now == was, "7 its numbers stay", (seen, was, now))


def main():
    ai = _Ai()
    folder = tempfile.mkdtemp(prefix="fission180_finish_")
    try:
        _part(ai)
        said, page, top = holes(ai)
        outline(ai, page, top)
        marks(ai, page, top)
        general(ai, said, page)
        reading(ai, folder)
        followed(ai, page)
        opened_again(ai, folder)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "stopped", exc)
    print("finish check done %d" % _count[0], flush=True)
