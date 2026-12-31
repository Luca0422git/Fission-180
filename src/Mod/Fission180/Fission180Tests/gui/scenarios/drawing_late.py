# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sheet behind the design waits with its lines until it is needed (fission180/drawing_late.py).

The plate (drawing_fixtures.plate) with a sheet by script: Top view 1:1, the view below it, section A-A through the first
hole and a detail of that section; the plate's length, the first hole's size, the section's thickness; a centre mark on the
second hole, a hole table and a parts list. A second design, the same, is drawn at once as before (LATE off): after each
change both sheets must show the same.

A  Three changes of the design in a row, the sheet's tab behind it: nothing is drawn. To the sheet (its workspace menu):
   its views are drawn for all three at once, as on the other sheet; no undo step came of it, TechDraw's own setting is as it was. To the
   design and to the sheet again: nothing is drawn.
B  Ctrl+Z in the design right after the late drawing, and Ctrl+Y: the Undo builds and draws nothing, opened the sheet is as
   the other one. Then a dimension is made on the sheet, the design changed behind it, and both are undone and done again.
U  Of a sheet with views of two parts only those of the changed one are drawn, and TechDraw is asked for one view at a time.
   A design of some hundred faces with four views, opened and looked at, and the same after a change: each view has the lines
   it has when it is drawn alone.
C  While it waits it is read: PDF, DXF, the parts list's file, a dimension's value, a line of a view, an AI tool, the facts
   of an export: each has the new sizes, whoever asks.
D  Save and the recovery copy do not draw it and leave the open design as it is; in the file each of its views says that it is
   not up to date (for other programs). Opened, that is gone again, and looked at the sheet is right. A design that
   is exported has its sheets drawn.
E  The windows side by side: the sheet is seen, so it is drawn, and it follows the next change at once.
F  The second hole is deleted: nothing is said until the sheet is opened, then the sentence of today.
G  LATE off: each change draws all, as before.
H  (after D) Opening a design draws none of its sheets, not a Revert nor one opened hidden either: who looks at one, reads a
   line of it or asks for its PDF gets it right. Saved without that, its file is right as it was. One that is not ours is drawn.
"""

import collections
import os
import shutil
import tempfile
import traceback
import zipfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import drawing_fixtures as fx
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.headless.drawing_hunt3_check import line_edge, round_edge

state = {"folder": tempfile.mkdtemp(), "drawn": {}, "who": []}
OWN = 'Plate <"1"> & co'  # a caption the person wrote
TECHDRAW = "User parameter:BaseApp/Preferences/Mod/TechDraw/General"


class Spy:
    """Which views TechDraw really drew."""

    def slotRecomputedObject(self, obj):
        from fission180 import drawing, drawing_late

        if drawing.is_view(obj) and not drawing_late.held():
            drawn = state["drawn"].setdefault(obj.Document.Name, {})
            drawn[obj.Name] = drawn.get(obj.Name, 0) + 1
            who = [f.name for f in traceback.extract_stack()[:-1]][-6:]
            state["who"].append((obj.Document.Name, obj.Name, " < ".join(reversed(who))))


def drawn(which="late"):
    return dict(state["drawn"].get(state[which], {}))


def forget_drawn():
    state["who"].clear()
    state["drawn"].clear()


def idle():
    from fission180 import drawing_ui

    h.wait_for(lambda: not drawing_ui.hlr_busy(), "TechDraw to be done")
    h.settle()


def doc_of(which):
    return App.getDocument(state[which])


def page_of(which):
    return doc_of(which).getObject("Drawing")


def make(label):
    from fission180 import drawing, drawing_annot, drawing_holetable, drawing_late

    doc = App.newDocument(label)
    body = fx.plate(doc)
    page = drawing.create_drawing(doc, [body], label=label)
    top = drawing.add_base_view(page, [body], 120.0, 200.0, orientation="Top", scale=1.0)
    doc.recompute()
    idle()
    top.Caption = OWN
    drawing.add_projected(top, "Bottom", 120.0, 250.0)
    section = drawing.add_section(top, (-60.0, -10.0), (60.0, -10.0), (0.0, -60.0), (120.0, 120.0))
    doc.recompute()
    idle()
    detail = drawing.add_detail(section, (-20.0, 0.0), 9.0, (260.0, 200.0), scale=2.0)
    doc.recompute()
    idle()
    add = drawing.add_dimension
    add(top, [line_edge(top, (-40, -25), (40, -25))], "DistanceX", (120, 160))
    size = add(top, [round_edge(top, (-20, -10))], "Diameter", (80, 170))
    upright = [
        (abs(i["p1"][1] - i["p2"][1]), n)
        for n, i in drawing_annot.elements(section)
        if i["kind"] == "line" and abs(i["p1"][0] - i["p2"][0]) < 1e-6
    ]
    add(section, [max(upright)[1]], "DistanceY", (175.0, 120.0))
    drawing.add_center_mark(top, round_edge(top, (20, 10)))
    start = drawing_holetable.corner_anchor(top, (-40.0, -25.0), 3.0)
    drawing_holetable.add_hole_table(page, top, start, (300.0, 280.0))
    drawing.add_parts_list(page, top, (300.0, 100.0))
    doc.recompute()
    drawing.refresh(page)
    doc.recompute()
    idle()
    drawing_late.ready(doc)
    return doc, size, detail


def new_designs():
    from fission180 import drawing_late

    App.addDocumentObserver(state.setdefault("spy", Spy()))
    old = make("AtOnce")[0]
    state.update(old=old.Name, awake=drawing_late.awake(old))
    state["awake"].__enter__()  # (this design's sheet follows at once from here on)
    doc, size, _detail = make("Late")
    state.update(late=doc.Name, size=size.Name, setting=sorted(App.ParamGet(TECHDRAW).GetContents() or []))
    from fission180 import drawing_ui

    drawing_ui.open_drawing(page_of("late"))
    drawing_ui.sync_mode()


def lines_of(view):
    out = []
    for edges in (view.getVisibleEdges(False), view.getHiddenEdges(False)):
        boxes = [e.BoundBox for e in edges]
        out.append(sorted(tuple(round(v, 4) + 0.0 for v in (b.XMin, b.YMin, b.XMax, b.YMax)) for b in boxes))
    return out


def picture(page):
    """All the sheet shows, read without asking for it (nothing here has it drawn)."""
    from fission180 import drawing, drawing_annot, drawing_export

    got = {}
    for view in drawing.all_views(page):
        got[view.Name] = (lines_of(view), len(view.CosmeticEdges), len(view.CosmeticVertexes), view.Caption)
        got[view.Name] += (round(float(view.X), 4), round(float(view.Y), 4))
    for obj in drawing.annotations(page):
        said = [bool(obj.Visibility), str(drawing_annot.annotation_data(obj) or "")]
        if obj.TypeId == drawing.DIMENSION:
            said += [round(float(obj.getRawValue()), 4) if obj.References2D else None, [r[1] for r in obj.References2D]]
        if drawing_export.is_table(obj):
            said += [drawing_export.table_cells(obj)]
        got[obj.Name] = said
    return got


def unlike(one, other):
    """What two pictures of a sheet do not share, short: of the lines only those that one of them has."""
    wrong = []
    for name in sorted(set(one) | set(other)):
        a, b = one.get(name), other.get(name)
        if a == b:
            continue
        if isinstance(a, tuple) and isinstance(b, tuple):
            for i, (some, others) in enumerate(zip(a[0], b[0])):
                a_only, b_only = (list((collections.Counter(p) - collections.Counter(q)).elements()) for p, q in ((some, others), (others, some)))
                if a_only or b_only:
                    wrong.append((name, "lines %d" % i, len(a_only), a_only[:3], len(b_only), b_only[:3]))
            a, b = a[1:], b[1:]
        if a != b:
            wrong.append((name, a, b))
    return wrong


def same_sheets(when):
    wrong = unlike(picture(page_of("late")), picture(page_of("old")))
    h.check("%s: the sheet is the one drawn at once" % when, not wrong, str(wrong)[:900])


def change(size=None, length=None, undo=None):
    """The same change of both designs, as one undo step each. The other sheet is right when this returns."""
    for which in ("old", "late"):
        doc = doc_of(which)
        if undo:
            getattr(doc, undo)()
        else:
            doc.openTransaction("Change")
            if size:
                doc.Hole1.Radius = size
            if length:
                doc.Box.Length = length
            doc.recompute()
            doc.commitTransaction()
        if undo:
            doc.recompute()
        if which == "old":
            idle()
            wait_right("old")


def wait_right(which):
    """The looks after a change are over."""
    from fission180 import drawing_late

    page = page_of(which)
    key = drawing_late._key(page)
    # (nothing to draw is left; a look at the sheet may still wait for it to be seen: an AI tool computes the design once)
    done = lambda: key in drawing_late._right or not drawing_late._waits.get(key, True)  # noqa: E731
    h.wait_for(lambda: done() and key not in drawing_late._drawing, "%s to be right" % page.Label)
    h.settle()


def waits():
    from fission180 import drawing_late

    return drawing_late.waiting(page_of("late"))


def to_design():
    d.workspace("Design")


def to_sheet():
    d.workspace("Drawing", "Late")


def sheet_there():
    from fission180 import drawing_ui

    page = drawing_ui.active_page()
    h.wait_for(lambda: drawing_ui.active_page() is not None and not waits(), "the sheet drawn")
    wait_right("late")
    h.check("the sheet is in front", page is not None and page.Name == "Drawing", page)


def design_front():
    from fission180 import drawing_late

    h.check("the sheet is behind the design", not drawing_late.seen(page_of("late")))
    App.setActiveDocument(state["late"])


# -- A ------------------------------------------------------------------------------------------
def a_changes():
    design_front()
    idle()
    forget_drawn()
    before = lines_of(page_of("late").Views[0])
    for size, length in ((6.0, None), (None, 90.0), (4.0, 84.0)):
        change(size, length)
    idle()
    h.check("nothing was drawn on the sheet behind", not drawn(), drawn())
    h.check("the other sheet was, at each change", min(drawn("old").values()) >= 3, drawn("old"))
    h.check("it waits, with its old lines", waits() and lines_of(page_of("late").Views[0]) == before)
    state["steps"] = (doc_of("late").UndoCount, doc_of("late").RedoCount)
    h.check("TechDraw draws again as it is set", App.ParamGet(TECHDRAW).GetBool("GlobalUpdateDrawings", True))


def a_drawn():
    sheet_there()
    views = [v.Name for v in views_late()]
    # (again where marks were taken off a view: TechDraw shows them until it has drawn it once more; a detail of a section
    # is drawn with its section, by TechDraw itself, and then for the hatching)
    once = set(drawn()) == set(views) and max(drawn().values()) <= 3 and drawn()["ProjectedView"] == 1
    h.check("each view was drawn for all three changes at once", once, (drawn(), [w for w in state["who"] if w[0] == state["late"]]))
    same_sheets("three changes")
    doc = doc_of("late")
    h.check("no undo step came of it", (doc.UndoCount, doc.RedoCount) == state["steps"], (doc.UndoCount, state["steps"]))
    now = sorted(App.ParamGet(TECHDRAW).GetContents() or [])
    h.check("TechDraw's setting is as it was", now == state["setting"], (now, state["setting"]))
    h.shot("a-drawn-late")
    forget_drawn()


def views_late():
    from fission180 import drawing

    return drawing.all_views(page_of("late"))


def a_again():
    sheet_there()
    h.check("nothing changed: nothing is drawn", not drawn(), drawn())
    from fission180 import drawing_ui

    # (TechDraw's own show() of a sheet builds the picture of all its views once more)
    h.check("a sheet that has its tab is only brought to the front", drawing_ui._bring_forward(page_of("late")) is True)


# -- B ------------------------------------------------------------------------------------------
def b_undo():
    from fission180 import undo_fast

    design_front()
    state["stats"] = dict(undo_fast.stats)
    s.undo()


def b_redo():
    s.redo()


def b_undone():
    from fission180 import undo_fast

    skipped = undo_fast.stats["skipped"] - state["stats"]["skipped"]
    h.check("the Undo built nothing again", skipped == 1 and undo_fast.stats["rebuilt"] == state["stats"]["rebuilt"])
    h.check("it draws nothing on the sheet behind", waits() and not drawn(), drawn())
    change_old("undo")


def b_right_undone():
    sheet_there()
    same_sheets("Ctrl+Z right after the late drawing")
    forget_drawn()


def b_redone():
    change_old("redo")


def b_right_redone():
    sheet_there()
    same_sheets("and Ctrl+Y")


def change_old(what):
    getattr(doc_of("old"), what)()
    doc_of("old").recompute()
    idle()
    wait_right("old")


def two_parts():
    """A sheet with a view of each of two parts, one of them changed; then both."""
    from unittest import mock

    from fission180 import drawing, drawing_late

    doc = App.newDocument("Two")
    state["two"] = doc.Name
    parts = [fx.plate(doc), fx.plate(doc)]
    page = drawing.create_drawing(doc, parts, label="Two")
    one, two = [drawing.add_base_view(page, [part], 120.0 + 150.0 * i, 200.0, orientation="Top", scale=1.0) for i, part in enumerate(parts)]
    doc.recompute()
    idle()
    drawing_late.ready(doc)
    asked, ask = [], drawing_late._draw_again

    def spied(objects):
        asked.append([obj.Name for obj in objects if drawing.is_view(obj)])
        ask(objects)

    boxes = [part.Group[0] for part in parts]
    with mock.patch.object(drawing_late, "_draw_again", spied):
        for changed in (boxes[:1], boxes):
            forget_drawn()
            asked.clear()
            for box in changed:
                box.Length = box.Length.Value + 5.0
            doc.recompute()
            idle()
            drawing_late.ready(doc)
            want = [view.Name for view in (one, two)][: len(changed)]
            h.check("%d of 2 parts changed: only its views are drawn, each in a turn of its own" % len(changed),
                    (drawn("two"), asked) == (dict.fromkeys(want, 1), [[name] for name in want]), (drawn("two"), asked))  # fmt: skip
    App.closeDocument(doc.Name)
    App.setActiveDocument(state["late"])


def many_faces(doc):
    """A plate with 12 x 8 pins and holes: some hundred faces, seconds of work for TechDraw's threads."""
    import Part

    box = Part.makeBox(130.0, 90.0, 8.0)
    pins, holes = [], []
    for i in range(12):
        for j in range(8):
            at = App.Vector(8.0 + 10.0 * i, 8.0 + 10.0 * j, 0.0)
            (pins if (i + j) % 2 else holes).append(Part.makeCylinder(2.0 + 0.1 * (i % 5), 8.0 + i, at))
    part = doc.addObject("Part::Feature", "Many")
    part.Shape = box.cut(Part.makeCompound(holes)).fuse(pins)
    return part


def one_by_one(page):
    """What the views show when each is drawn alone, with nothing else at work."""
    from fission180 import drawing

    found = {}
    for view in drawing.all_views(page):
        view.touch()
        view.recompute()
        idle()
        found[view.Name] = lines_of(view)
    return found


def many_views():
    from fission180 import drawing, drawing_late, drawing_ui

    doc = App.newDocument("Many")
    part = many_faces(doc)
    doc.recompute()
    page = drawing.create_drawing(doc, [part], label="Many")
    for i, side in enumerate(("Front", "Top", "Right", "Isometric")):
        drawing.add_base_view(page, [part], 80.0 + 75.0 * i, 180.0, orientation=side, scale=0.4)
    doc.recompute()
    idle()
    drawing_late.ready(doc)
    h.check("a design of some hundred faces", len(part.Shape.Faces) > 150, len(part.Shape.Faces))
    doc.saveAs(path("many.FCStd"))
    App.closeDocument(doc.Name)
    idle()
    doc = App.openDocument(path("many.FCStd"))
    page = doc.getObject("Drawing")

    def looked_at(when):
        h.check("%s: the sheet waits" % when, drawing_late.waiting(page))
        drawing_ui.open_drawing(page)
        drawing_ui.sync_mode()
        key = drawing_late._key(page)
        h.wait_for(lambda: key not in drawing_late._waits and key not in drawing_late._drawing, "all views of it to be drawn", timeout_s=90)
        got = {view.Name: lines_of(view) for view in drawing.all_views(page)}
        h.check("%s: every view has its lines" % when, all(lines[0] for lines in got.values()))
        idle()
        alone = one_by_one(page)
        h.check("%s: ... the same as drawn alone" % when, got == alone, [name for name in got if got[name] != alone[name]])

    looked_at("opened")
    drawing_ui.show_design(doc)
    drawing_ui.sync_mode()
    doc.Many.Shape = doc.Many.Shape.cut(__import__("Part").makeBox(30.0, 30.0, 30.0))
    doc.recompute()
    idle()
    looked_at("after a change")
    App.closeDocument(doc.Name)
    App.setActiveDocument(state["late"])


def b_dimension():
    from fission180 import drawing

    for which in ("old", "late"):
        doc = doc_of(which)
        top = page_of(which).Views[0]
        doc.openTransaction("Dimension")
        middle = 60.0 - doc.Box.Length.Value / 2.0
        drawing.add_dimension(top, [round_edge(top, (middle, 10))], "Diameter", (170, 225))
        doc.recompute()
        doc.commitTransaction()
    idle()


def b_behind():
    design_front()
    change(size=7.0)
    h.check("the sheet waits", waits())
    for count, undo in enumerate(("undo", "undo", "redo", "redo")):
        change(undo=undo)
        state["b%d" % count] = undo


def b_as_before():
    sheet_there()
    same_sheets("the change and the dimension undone and done again")
    h.check("the dimension is there", len(d.of_type("TechDraw::DrawViewDimension")) == 4, d.of_type("TechDraw::DrawViewDimension"))


# -- C ------------------------------------------------------------------------------------------
def path(name):
    return os.path.join(state["folder"], name)


def c_read():
    design_front()
    page = page_of("late")
    from fission180 import drawing, drawing_export, drawing_sheets, export_report
    from fission180.ai import bridge, executor

    def pdf():
        drawing_sheets.export_pdf(page, path("late.pdf"))

    def dxf():
        drawing_sheets.export_dxf(page, path("late.dxf"))

    def csv():
        drawing_export.export_csv(drawing.parts_list_of(page), path("late.csv"))

    def value():
        got = drawing.dimension_value(doc_of("late").getObject(state["size"]))
        h.check("the dimension's value is the new one", abs(got - 2 * state["r"]) < 1e-6, (got, state["r"]))

    def line():
        round_edge(page.Views[0], (-20, -10))

    def tool():
        answer = str(executor.run("get_drawing", {"drawing": page.Name}, bridge.host()))
        h.check("the AI tool reads the new size", "%g" % (2 * state["r"]) in answer, answer[:600])

    def facts():
        export_report.losses(doc_of("late"), page, "drawing_dxf")

    for number, read in enumerate((pdf, dxf, csv, value, line, tool, facts)):
        state["r"] = 3.0 + 0.25 * number
        change(size=state["r"])
        h.check("%s: the sheet waits before" % read.__name__, waits())
        read()
        h.check("%s: and is drawn after" % read.__name__, not waits())
        idle()
        wait_right("late")
        same_sheets("read by %s" % read.__name__)
    with open(path("late.dxf")) as handle:
        text = handle.read()
    h.check("the DXF has the size it had then", "%g" % (2 * 3.25) in text)


# -- D ------------------------------------------------------------------------------------------
def lines_there(page):
    """How many lines TechDraw has of the views (asked for without ours, which has them drawn)."""
    from fission180 import drawing

    return sum(len(view.getVisibleEdges(False)) for view in drawing.all_views(page))


class Captions:
    """Whether a caption of the open design is ever anything else."""

    def __init__(self):
        self.changed = []

    def slotChangedObject(self, obj, prop):
        if prop == "Caption":
            self.changed.append((obj.Name, obj.Caption))


def d_files():
    from unittest import mock

    from fission180 import design_save, drawing, drawing_late, drawing_sign, drawing_ui, exchange, versions, versions_ui

    doc, page = doc_of("late"), page_of("late")
    views = drawing.all_views(page)

    def now():
        return [(view.Caption, view.State) for view in views], doc.UndoNames, doc.RedoNames

    def signs(name):
        return versions.read_design_xml(path(name + ".FCStd")).count(drawing_sign.SIGN)

    change(size=5.5)
    before, watch = now(), Captions()
    App.addDocumentObserver(watch)
    forget_drawn()
    design_save.write_copy(doc, path("recovery.FCStd"))
    with mock.patch.object(drawing, "annotations", return_value=[]):
        design_save.write_copy(doc, path("views_only.FCStd"))
    versions_ui._write_design(doc, path("late.FCStd"))
    App.removeDocumentObserver(watch)
    h.check("neither the recovery copy nor Save draws anything", waits() and not drawn(), drawn())
    h.check("the open design never has the sign of the file", (now(), watch.changed) == (before, []), (now(), before, watch.changed))
    h.check("Save leaves no star", not versions_ui.is_modified(doc))
    names = ("recovery", "late", "views_only")
    h.check("each view says so in the file, where the sheet has numbers", [signs(name) for name in names] == [4, 4, 0], [signs(name) for name in names])
    notes = [design_save.note(path(name + ".FCStd")) for name in names]
    h.check("the files name the sheet, and that the design was in front",
            notes == ["FreeCAD Document" + drawing_late.FRONT + drawing_late.NOTE + "Drawing"] * 3, notes)  # fmt: skip
    h.check("they are whole", not any(design_save.damage(path(name + ".FCStd")) for name in names))
    shutil.copy(path("late.FCStd"), path("older.FCStd"))
    with zipfile.ZipFile(path("older.FCStd"), "a") as archive:
        archive.comment = b"FreeCAD Document"  # (as an older Fission 180 leaves it, which keeps the captions)
    drawing_late.ready(doc)
    idle()
    late, captions = picture(page), [view.Caption for view in views]
    h.check("the person's own caption is among them", OWN in captions, captions)
    for name in (*names, "older"):
        shutil.copy(path(name + ".FCStd"), path("again.FCStd"))  # (the design itself is open under the name it was saved as)
        forget_drawn()
        opened = App.openDocument(path("again.FCStd"))
        page = opened.getObject("Drawing")
        h.check("%s.FCStd: opening draws nothing" % name, not lines_there(page) and not state["drawn"].get(opened.Name), state["drawn"])
        got = [view.Caption for view in drawing.all_views(page)]
        h.check("%s.FCStd: opened, the captions are the person's" % name, got == captions, got)
        h.check("... it waits, with no star and no step", (drawing_late.waiting(page), versions_ui.is_modified(opened), opened.UndoNames) == (True, False, []))
        drawing_ui.open_drawing(page)
        drawing_ui.sync_mode()
        idle()
        key = drawing_late._key(page)
        h.wait_for(lambda: key not in drawing_late._waits and key not in drawing_late._drawing, "the opened sheet to be right", timeout_s=30)
        wrong = unlike(picture(page), late)
        h.check("... looked at, the sheet is right", not wrong, str(wrong)[:900])
        App.closeDocument(opened.Name)
        idle()
    App.setActiveDocument(state["late"])
    drawing_ui.show_design(doc)
    drawing_ui.sync_mode()
    change(size=5.6)
    h.check("a design exported for somebody else: it waits before", waits())
    exchange.export_design(doc, path("export.FCStd"))
    note = design_save.note(path("export.FCStd"))
    h.check("... and its sheets are drawn in the file", not waits() and not signs("export") and drawing_late.NOTE not in note, note)


def right_soon(page, when):
    from fission180 import drawing_late

    key = drawing_late._key(page)
    h.wait_for(lambda: key not in drawing_late._waits and key not in drawing_late._drawing, "the sheet to be drawn: %s" % when, timeout_s=30)
    idle()
    wrong = unlike(picture(page), state["right"])
    h.check("%s: the sheet is right" % when, not wrong, str(wrong)[:900])


def h_opening():
    """The file of a sheet that was right."""
    from fission180 import design_save, drawing, drawing_late, drawing_sheets, drawing_ui, exchange, versions_ui

    doc, page = doc_of("late"), page_of("late")
    drawing_late.ready(doc)
    idle()
    state["right"] = picture(page)
    design_save.write_copy(doc, path("right.FCStd"))
    drawing_ui.open_drawing(page)
    drawing_ui.sync_mode()
    idle()
    design_save.write_copy(doc, path("in_front.FCStd"))
    drawing_ui.show_design(doc)
    idle()
    setting = sorted(App.ParamGet(TECHDRAW).GetContents() or [])

    forget_drawn()
    opened = App.openDocument(path("right.FCStd"))
    sheet = opened.getObject("Drawing")
    idle()
    drawn_then = state["drawn"].get(opened.Name)
    h.check("opening a design draws no sheet", drawing_late.waiting(sheet) and not lines_there(sheet) and not drawn_then, drawn_then)
    h.check("the design is in front, as it was, the sheet's tab behind it", drawing_ui.active_page() is None and len(Gui.getDocument(opened.Name).mdiViewsOfType(drawing_ui.PAGE_VIEW)) == 1)
    h.check("TechDraw is switched on again", not drawing_late.held() and sorted(App.ParamGet(TECHDRAW).GetContents() or []) == setting)
    h.check("no star and no step", (versions_ui.is_modified(opened), opened.UndoNames) == (False, []))
    design_save.write_copy(opened, path("again.FCStd"))
    exchange.export_design(opened, path("export.FCStd"))
    notes = [design_save.note(path(name)) for name in ("again.FCStd", "export.FCStd")]
    h.check("saved without a look at it: the file is right as it was, and nothing was drawn for it",
            notes == ["FreeCAD Document" + drawing_late.FRONT] * 2 and not lines_there(sheet), notes)  # fmt: skip
    drawing_sheets.export_pdf(sheet, path("opened.pdf"))
    h.check("its PDF is asked for: it is drawn", lines_there(sheet) and os.path.getsize(path("opened.pdf")) > 5000)
    right_soon(sheet, "after the PDF")
    opened.restore()
    h.check("read again (Revert): nothing is drawn", not lines_there(opened.getObject("Drawing")))
    h.check("... but who reads a line gets it", drawing.has_geometry(opened.getObject("Drawing").Views[0]))
    right_soon(opened.getObject("Drawing"), "after the Revert")
    App.closeDocument(opened.Name)
    idle()

    hidden = App.openDocument(path("right.FCStd"), True)
    h.check("opened hidden: who reads a line gets it", drawing.has_geometry(hidden.getObject("Drawing").Views[0]))
    right_soon(hidden.getObject("Drawing"), "opened hidden")
    App.closeDocument(hidden.Name)
    idle()

    opened = App.openDocument(path("in_front.FCStd"))
    sheet = opened.getObject("Drawing")
    h.wait_for(lambda: drawing_late.seen(sheet), "the sheet that was in front when the design was saved to be in front")
    right_soon(sheet, "in front")
    App.closeDocument(opened.Name)
    idle()

    plain = App.newDocument("Plain")
    fx.plate(plain)
    page = plain.addObject("TechDraw::DrawPage", "Page")  # (as FreeCAD alone makes one)
    page.Template = plain.addObject("TechDraw::DrawSVGTemplate", "Paper")
    page.Template.Template = page_of("late").Template.Template
    view = plain.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [plain.Fillet]
    plain.recompute()
    idle()
    plain.saveAs(path("plain.FCStd"))
    App.closeDocument(plain.Name)
    plain = App.openDocument(path("plain.FCStd"))
    idle()
    h.check("a sheet that is none of ours is drawn as ever", len(plain.View.getVisibleEdges(False)) > 3)
    App.closeDocument(plain.Name)
    App.setActiveDocument(state["late"])
    drawing_ui.show_design(doc)
    drawing_ui.sync_mode()


# -- E ------------------------------------------------------------------------------------------
def e_side_by_side():
    from fission180 import drawing_late, drawing_ui

    design_front()
    change(size=5.0)
    h.check("the sheet waits", waits())
    drawing_ui._area().tileSubWindows()
    h.wait_for(lambda: not waits(), "the sheet beside the design to be drawn")
    wait_right("late")
    same_sheets("side by side")
    h.check("it is seen, the design is in front", drawing_late.seen(page_of("late")) and drawing_ui.active_page() is None)
    change(size=4.5)
    idle()
    wait_right("late")
    same_sheets("side by side, after a change")
    drawing_ui._area().activeSubWindow().showMaximized()


# -- F ------------------------------------------------------------------------------------------
def said_hidden():
    from fission180 import RECENT

    return [t for t in RECENT if "on Late" in t and "hidden" in t]


def f_delete():
    from fission180 import delete

    design_front()
    for which in ("old", "late"):
        doc = doc_of(which)
        doc.openTransaction("Delete")
        delete.delete_steps(doc, [doc.Hole2])
        doc.recompute()
        doc.commitTransaction()
        idle()
    wait_right("old")
    h.check("nothing is said while it waits", waits() and not said_hidden(), said_hidden())


def f_said():
    sheet_there()
    h.check("the dimension without its hole is said", len(said_hidden()) == 1, said_hidden())
    same_sheets("a hole deleted")


# -- G ------------------------------------------------------------------------------------------
def g_off():
    from fission180 import drawing_late

    design_front()
    forget_drawn()
    drawing_late.LATE = False
    try:
        doc = doc_of("late")
        doc.Hole1.Radius = 6.5
        doc.recompute()
        idle()
        h.check("LATE off: drawn at once", len(drawn()) == len(views_late()) and not waits(), drawn())
    finally:
        drawing_late.LATE = True
    App.removeDocumentObserver(state["spy"])


h.run(
    "drawing_late",
    [new_designs, to_design, a_changes, to_sheet, a_drawn, to_design, to_sheet, a_again]
    + [to_design, b_undo, b_undone, to_sheet, b_right_undone, to_design, b_redo, b_redone, to_sheet, b_right_redone]
    + [to_design, to_sheet, two_parts, many_views, to_sheet]
    + [b_dimension, to_design, b_behind, to_sheet, b_as_before]
    + [to_design, c_read, d_files, h_opening, e_side_by_side, f_delete, to_sheet, f_said, to_design, g_off],
    paced_by="state",
)
