# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design that changes after its drawing was made (drawings in depth, 2026-12-22): 20 changes,
each on a fresh design and sheet, in real FreeCAD without a window; run by
Fission180Tests/unit/test_drawing_changes_freecad.py. Prints "changes check BAD <case>: <what>" for
everything on the sheet that is wrong and does not say so, "changes check case <name> <right> of
<all>" for each case, and "changes check done <cases>" at the end.

The plate (drawing_fixtures.plate: 80 x 50 x 10, holes 10 across at (20, 15) and (60, 35), a
rounded corner) in a Top view 1:1 with its length and height, both holes' diameters, the distance
between them across, an ordinate, a leader, a hole note and a centre mark on the second hole, and
a hole table; a front view with the thickness; section A-A through the first hole, with the
thickness; detail B round the second hole, with its diameter.

Cut lines with bends are looked at by themselves (bent): each run goes through its hole.

What each must say after a change is worked out from the numbers of the design (Expected), not
read from the drawing. Something whose edge is gone may be hidden; it may not say a wrong thing.
"""

import sys

import FreeCAD as App

from Fission180Tests.gui import drawing_fixtures as fx
from fission180 import delete, drawing, drawing_annot, drawing_holenote, drawing_holetable
from fission180 import drawing_depth
from Fission180Tests.headless.drawing_hunt3_check import line_edge, round_edge

V = App.Vector
DIA = "\u2300"
GONE = "gone"
CASES = []


def out(text):
    print(text.encode("ascii", "backslashreplace").decode(), flush=True)


class Sheet:
    def __init__(self, name):
        self.doc = doc = App.newDocument(name)
        doc.UndoMode = 1
        self.body = fx.plate(doc)
        self.page = page = drawing.create_drawing(doc, [self.body], label=name)
        self.top = top = drawing.add_base_view(
            page, [self.body], 120.0, 200.0, orientation="Top", scale=1.0
        )
        doc.recompute()
        self.front = drawing.add_projected(top, "Bottom", 120.0, 250.0)
        self.section = drawing.add_section(
            top, (-60.0, -10.0), (60.0, -10.0), (0.0, -60.0), (120.0, 120.0)
        )
        self.detail = drawing.add_detail(top, (20.0, 10.0), 9.0, (260.0, 200.0), scale=2.0)
        drawing.wait_for_detail_cuts()
        doc.recompute()
        one, two = round_edge(top, (-20, -10)), round_edge(top, (20, 10))
        add = drawing.add_dimension
        centres = [drawing.center_vertex(top, c) for c in ((-20, -10), (20, 10))]
        self.dims = {
            "length": add(top, [line_edge(top, (-40, -25), (40, -25))], "DistanceX", (120, 160)),
            "height": add(top, [line_edge(top, (-40, -25), (-40, 25))], "DistanceY", (65, 200)),
            "hole 1": add(top, [one], "Diameter", (80, 170)),
            "hole 2": add(top, [two], "Diameter", (170, 225)),
            "pitch": add(top, centres, "DistanceX", (120, 235)),
            "front thickness": self._thick(self.front, 170.0),
            "section thickness": self._thick(self.section, 175.0),
            "detail hole": add(self.detail, [round_edge(self.detail, (0, 0))], "Diameter", (300, 220)),
        }  # fmt: skip
        drawing.add_center_mark(top, two)
        anchor = drawing_annot.make_anchor(top, two, (25, 10))
        corner = drawing_annot.vertex_at(top, (-40, -25))
        corner = corner if isinstance(corner, str) else corner[0]
        origin = drawing_annot.make_anchor(top, corner, (-40, -25))
        self.ordinate = drawing_annot.add_ordinate(top, origin, anchor, "x", (140, 240))
        self.leader = drawing_annot.add_annotation(
            page, {"kind": "leader", "anchor": anchor, "off": [50.0, 40.0], "lines": ["REAM"]}, top
        )
        self.note = drawing_holenote.add_note(page, top, anchor, (190.0, 180.0))
        start = drawing_holetable.corner_anchor(top, (-40.0, -25.0), 3.0)
        self.table = drawing_holetable.add_hole_table(page, top, start, (300.0, 280.0))
        self.settle()

    def _thick(self, view, x):
        upright = [
            (abs(i["p1"][1] - i["p2"][1]), n)
            for n, i in drawing_annot.elements(view)
            if i["kind"] == "line" and abs(i["p1"][0] - i["p2"][0]) < 1e-6
        ]
        name = max(upright)[1]
        return drawing.add_dimension(view, [name], "DistanceY", (x, drawing.view_position(view)[1]))

    def settle(self):
        for _ in range(2):
            self.doc.recompute()
            drawing.refresh(self.page)
            drawing.wait_for_detail_cuts()
        self.doc.recompute()

    def step(self, kind, name, pos, **sizes):
        made = self.body.newObject(kind, name)
        for key, value in sizes.items():
            setattr(made, key, value)
        made.Placement.Base = V(*pos)
        self.body.Tip = made

    def model(self, view, local):
        """(x, y) in the plate's own coordinates of a point of the Top view."""
        centre = drawing.centre_of(view)
        place = self.body.getGlobalPlacement().inverse()
        found = place.multVec(V(centre[0] + local[0], centre[1] + local[1], 0))
        return round(found.x, 2) + 0.0, round(found.y, 2) + 0.0

    def says(self):
        """{what: what the sheet says, or GONE}"""
        got = {}
        for key, dim in self.dims.items():
            shown = bool(dim.Visibility) and "Invalid" not in dim.State
            got[key] = drawing.dimension_text(dim) if shown else GONE
        value = drawing_annot.ordinate_value(self.ordinate) if self.ordinate.Visibility else None
        got["ordinate"] = GONE if value is None else round(value, 2)
        at = drawing_annot.annotation_data(self.leader)["anchor"]["sig"][:2]
        got["leader"] = self.model(self.top, at)
        text = drawing_annot.annotation_data(self.note).get("text")
        got["note"] = " / ".join(text) if self.note.Visibility else GONE
        got["marks"] = [self.model(self.top, m["c"]) for m in drawing.center_marks(self.top)]
        rows = drawing_holetable.rows_of(self.table)
        got["table"] = sorted((float(r["X"]), float(r["Y"]), r["Size"].split()[0]) for r in rows)
        place = self.body.getGlobalPlacement().inverse()
        origin = place.multVec(V(self.section.SectionOrigin))
        got["section"] = round(origin.y, 2)
        # (the line Fission 180 keeps for the DXF, on the same place of the part)
        got["cut line"] = self.model(self.top, drawing.section_points(self.section)[0])[1]
        got["section says"] = self.section.Caption
        got["section lines"] = len(drawing_depth.section_lines(self.section)) > 3
        got["detail"] = self.model(self.top, tuple(self.detail.AnchorPoint)[:2])
        got["detail says"] = self.detail.Caption
        got["broken"] = [o.Name for o in self.page.Views if "Invalid" in o.State]
        return got


def size(r):
    return "%s%g" % (DIA, 2 * r)


class Expected:
    """The numbers of the design, and what the sheet must say of them."""

    def __init__(self, length=80.0, width=50.0, thick=10.0, one=(20, 15), two=(60, 35), r1=5, r2=5):
        self.length, self.width, self.thick = length, width, thick
        self.one, self.two, self.r1, self.r2 = one, two, r1, r2
        self.more, self.x0 = [], 0.0
        self.odd = {}  # what a case must say instead

    def says(self):
        one, two = self.one, self.two
        want = {
            "length": "%g" % self.length,
            "height": "%g" % self.width,
            "hole 1": size(self.r1) if one else GONE,
            "hole 2": size(self.r2) if two else GONE,
            "pitch": "%g" % (two[0] - one[0]) if one and two else GONE,
            "front thickness": "%g" % self.thick,
            "section thickness": "%g" % self.thick,
            "detail hole": size(self.r2) if two else GONE,
            "ordinate": float(two[0]) if two else GONE,
            "leader": None if not two else "on 2",
            "note": "%s%.2f THRU" % (DIA, 2 * self.r2) if two else GONE,
            "marks": [tuple(map(float, two))] if two else [],
            "section": float(one[1]) if one else 15.0,
            "cut line": float(one[1]) if one else 15.0,
            "section says": "SECTION A-A",
            "section lines": True,
            "detail": tuple(map(float, two)) if two else (60.0, 35.0),
            "detail says": "DETAIL B (2:1)",
            "broken": [],
        }
        holes = [(h, r) for h, r in ((one, self.r1), (two, self.r2)) if h] + self.more
        want["table"] = sorted(
            (float(h[0]), float(h[1]), "%s%.2f" % (DIA, 2 * r)) for h, r in holes
        )
        want.update(self.odd)
        return want

    def wrong(self, got):
        found = []
        for key, want in self.says().items():
            has = got[key]
            if key == "leader":
                if want is None:
                    continue  # (a note a person wrote stays where it was)
                away = abs(has[0] - self.two[0]) + abs(has[1] - self.two[1])
                if away > 1e-2:
                    found.append((key, self.two, has))
            elif key == "table":
                if [r[:2] for r in has] != [r[:2] for r in want] or len(has) != len(want):
                    found.append((key, want, has))
                elif any(
                    a[2].rstrip("0").rstrip(".") != b[2].rstrip("0").rstrip(".")
                    for a, b in zip(has, want)
                ):
                    found.append((key, want, has))
            elif has != want:
                found.append((key, want, has))
        return found


def case(name):
    def wrap(fn):
        CASES.append((name, fn))
        return fn

    return wrap


@case("longer")
def _longer(s):
    s.doc.Box.Length = 100
    return Expected(length=100.0)


@case("wider")
def _wider(s):
    s.doc.Box.Width = 70
    return Expected(width=70.0)


@case("thicker")
def _thicker(s):
    s.doc.Box.Height = 15
    s.doc.Hole1.Height = s.doc.Hole2.Height = 15
    return Expected(thick=15.0)


@case("thinner")
def _thinner(s):
    s.doc.Box.Height = 4
    return Expected(thick=4.0)


@case("second hole moved")
def _second(s):
    s.doc.Hole2.Placement.Base = V(55, 30, 0)
    return Expected(two=(55, 30))


@case("first hole moved")
def _first(s):
    s.doc.Hole1.Placement.Base = V(25, 20, 0)
    return Expected(one=(25, 20))


@case("second hole bigger")
def _bigger(s):
    s.doc.Hole2.Radius = 7
    return Expected(r2=7)


@case("longer and the hole moved")
def _both(s):
    s.doc.Box.Length = 100
    s.doc.Hole2.Placement.Base = V(80, 35, 0)
    return Expected(length=100.0, two=(80, 35))


@case("an ear on the left")
def _ear(s):
    s.step("PartDesign::AdditiveBox", "Ear", (-20, 20, 0), Length=20, Width=10, Height=10)
    want = Expected()
    want.odd["height"] = "50"
    return want


@case("a notch in the bottom edge")
def _notch(s):
    s.step("PartDesign::SubtractiveBox", "Notch", (35, 0, 0), Length=10, Width=8, Height=10)
    return Expected()


@case("a boss on top")
def _boss(s):
    s.step("PartDesign::AdditiveCylinder", "Boss", (40, 25, 10), Radius=3, Height=6)
    want = Expected()
    # (the table lists what the view shows end on: a boss is no hole; the end faces are 10 still)
    return want


@case("second hole deleted")
def _deleted(s):
    delete.delete_steps(s.doc, [s.doc.Hole2])
    want = Expected(two=None)
    return want


@case("first hole deleted")
def _first_deleted(s):
    delete.delete_steps(s.doc, [s.doc.Hole1])
    return Expected(one=None)


@case("deleted and undone")
def _undone(s):
    s.doc.openTransaction("Delete")
    delete.delete_steps(s.doc, [s.doc.Hole2])
    s.doc.recompute()
    s.doc.commitTransaction()
    s.settle()
    s.doc.undo()
    return Expected()


@case("a bigger corner radius")
def _radius(s):
    s.doc.Fillet.Radius = 12
    return Expected()


@case("the corner no longer rounded")
def _sharp(s):
    delete.delete_steps(s.doc, [s.doc.Fillet])
    return Expected()


@case("the body moved")
def _moved(s):
    s.body.Placement.Base = V(50, -30, 5)
    return Expected()


@case("a third hole")
def _third(s):
    s.step("PartDesign::SubtractiveCylinder", "Hole3", (40, 25, 0), Radius=4, Height=10)
    want = Expected()
    want.more = [((40, 25), 4)]
    return want


@case("smaller all round")
def _smaller(s):
    s.doc.Box.Length, s.doc.Box.Width = 72, 46
    return Expected(length=72.0, width=46.0)


@case("both holes moved, narrower")
def _two(s):
    s.doc.Box.Width = 40
    s.doc.Hole1.Placement.Base = V(15, 12, 0)
    s.doc.Hole2.Placement.Base = V(50, 25, 0)
    return Expected(width=40.0, one=(15, 12), two=(50, 25))


def bent():
    """Cut lines with bends (2026-12-22): an offset one through both holes, one with a run beside
    them, and an aligned one that folds at the first hole."""
    sheet = Sheet("ChangesBent")
    top, doc = sheet.top, sheet.doc
    offset = drawing.add_section(
        top, None, None, (0.0, -90.0), (120.0, 60.0),
        points=[(-60.0, -10.0), (0.0, -10.0), (0.0, 10.0), (60.0, 10.0)],
    )  # fmt: skip
    folded = drawing.add_section(
        top, None, None, (0.0, 90.0), (300.0, 60.0),
        points=[(-60.0, -10.0), (-20.0, -10.0), (10.0, 20.0)],
    )  # fmt: skip
    sheet.settle()

    def runs(section):
        """The line in the plate's own coordinates, and the cutting sketch's."""
        said = [sheet.model(top, p) for p in drawing.section_points(section)]
        profile = section.CuttingToolWireObject
        cut = []
        for i, line in enumerate(profile.Geometry):
            ends = [line.StartPoint, line.EndPoint] if i == 0 else [line.EndPoint]
            for p in ends:
                at = profile.Placement.multVec(p)
                at = sheet.body.getGlobalPlacement().inverse().multVec(at)
                cut.append((round(at.x, 2) + 0.0, round(at.y, 2) + 0.0))
        return said, cut

    def expect(what, section, want):
        said, cut = runs(section)
        wide = abs(section.SectionNormal.x) + abs(section.SectionNormal.y) > 0
        ok = said == want and cut == want and wide and len(drawing_depth.section_lines(section)) > 3
        out(
            "changes check %s bent line: %s %s"
            % ("ok" if ok else "BAD", what, "" if ok else (said, cut))
        )
        return ok

    good = [expect("as drawn", offset, [(-20, 15), (40, 15), (40, 35), (100, 35)])]
    doc.Hole2.Placement.Base = V(60, 30, 0)
    sheet.settle()
    good.append(
        expect("its run follows its hole", offset, [(-20, 15), (40, 15), (40, 30), (100, 30)])
    )
    doc.Box.Length = 100
    sheet.settle()
    good.append(expect("a longer plate", offset, [(-20, 15), (40, 15), (40, 30), (100, 30)]))
    good.append(expect("the folded one stays", folded, [(-20, 15), (20, 15), (50, 45)]))
    doc.Hole1.Placement.Base = V(25, 18, 0)
    sheet.settle()
    good.append(expect("both runs", offset, [(-20, 18), (40, 18), (40, 30), (100, 30)]))
    good.append(expect("the fold on its hole", folded, [(-15, 18), (25, 18), (55, 48)]))
    sheet.body.Placement.Base = V(50, -30, 5)
    sheet.settle()
    good.append(expect("the plate moved", offset, [(-20, 18), (40, 18), (40, 30), (100, 30)]))
    drawing.wait_for_detail_cuts()
    App.closeDocument(doc.Name)
    return good


def main(only=None):
    if not only:
        bent()
    right = total = 0
    for name, change in CASES:
        if only and only not in name:
            continue
        sheet = Sheet("Changes%d" % (len(App.listDocuments()) + 1))
        try:
            before = Expected().wrong(sheet.says())
            if before:
                out("changes check BAD %s: before the change: %s" % (name, before))
            want = change(sheet)
            sheet.settle()
            wrong = want.wrong(sheet.says())
            count = len(want.says())
            for key, wanted, got in wrong:
                out("changes check BAD %s: %s says %s, not %s" % (name, key, got, wanted))
            out("changes check case %s: %d of %d" % (name, count - len(wrong), count))
            right, total = right + count - len(wrong), total + count
        except Exception as exc:
            import traceback

            traceback.print_exc(file=sys.stdout)
            out("changes check BAD %s: %s" % (name, exc))
        finally:
            drawing.wait_for_detail_cuts()
            App.closeDocument(sheet.doc.Name)
    out("changes check right %d of %d" % (right, total))
    out("changes check done %d" % len(CASES))


if __name__ == "__main__":
    main()
