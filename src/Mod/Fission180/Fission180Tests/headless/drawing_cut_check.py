# SPDX-License-Identifier: LGPL-2.1-or-later
"""Objects to Cut, a hatching per part and details of sections (parity round, 2026-12-22): real
FreeCAD, no window; run by Fission180Tests/unit/test_drawing_cut_freecad.py. Prints "cut check
BAD <what>" for every failed check and "cut check done <n>" at the end.

Two plates 40 x 20, Lower 10 and Upper 6 thick, a pin 6 across through both and 4 higher (z 0
to 20) at the middle, a gasket 0.5 thick on top of Upper's left half. Front section through the
middle of the pin (y = 10), 1:1.

1 All cut: every part has a hatching of its own (lines at 45 and 135 degrees among them), Lower's
  not Upper's; the gasket, 0.5 mm on the paper, has none. No two hatch lines leave their part.
2 The pin whole: none of its width is hatched; its sides stand at 3 mm from the middle, from its
  foot to its head; the plates' joint does not run through it. Ticked again: as before.
3 A detail at 4:1 on the pin: hatched on both sides of it only, lines 4 mm apart on the paper; a
  detail of a section with Slice leaves out what the section leaves out.
4 Leaving every part whole is refused. Saved and opened again: the same lines. One part alone
  keeps TechDraw's hatching. Lines added to a view and taken off again never count as the
  part's. Hatch lines are not offered to clicks. The DXF has them on HATCH.
"""

import os
import tempfile

import FreeCAD as App
import Part

from fission180 import drawing, drawing_annot, drawing_cut, drawing_depth

_count = [0]
V = App.Vector


def _print(ok, what, detail=""):
    _count[0] += 1
    print("cut check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _solid(doc, name, shape):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = shape
    return obj


def _hatch(view):
    """The hatch lines drawn on a view: (x1, y1, x2, y2)."""
    import json

    rows = json.loads(drawing._get(view, drawing_cut.KEY, "") or "[]")
    return [r[:4] for r in rows if abs(r[4] - drawing_cut.core_weight()) < 1e-6]


def _lines(view):
    import json

    rows = json.loads(drawing._get(view, drawing_cut.KEY, "") or "[]")
    return [r[:4] for r in rows if abs(r[4] - drawing_cut.OUTLINE) < 1e-6]


def _angles(rows):
    return sorted({round(drawing_cut.angle_of(r)) for r in rows})


class _Drawn:
    def __init__(self):
        self.names = []

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)


def _width(view):
    """How wide the drawn section is (mm on the paper)."""
    boxes = [edge.BoundBox for edge in view.getVisibleEdges(False)]
    return max(b.XMax for b in boxes) - min(b.XMin for b in boxes)


def _told(lines):
    return [None if i is None else [round(c, 6) for c in (*i["p1"], *i["p2"])] for i in lines]


def main():
    doc = App.newDocument("Cut")
    hole = Part.makeCylinder(3, 16, V(20, 10, 0))
    lower = _solid(doc, "Lower", Part.makeBox(40, 20, 10).cut(hole))
    upper = _solid(doc, "Upper", Part.makeBox(40, 20, 6, V(0, 0, 10)).cut(hole))
    pin = _solid(doc, "Pin", Part.makeCylinder(3, 20, V(20, 10, 0)))
    gasket = _solid(doc, "Gasket", Part.makeBox(15, 20, 0.5, V(0, 0, 16)))
    page = drawing.create_drawing(doc, [lower, upper, pin, gasket], label="Cut")
    top = drawing.add_base_view(
        page, [lower, upper, pin, gasket], 150, 220, orientation="Top", scale=1.0
    )
    doc.recompute()
    section = drawing.add_section(top, (-30.0, 0.0), (30.0, 0.0), (0.0, -80.0), (150.0, 120.0))
    doc.recompute()
    drawing.follow_placements(page)  # (without a window the first look has every view drawn again)
    doc.recompute()
    _print("Touched" not in section.State, "the section is up to date", section.State)
    drawn = _Drawn()
    App.addDocumentObserver(drawn)
    drawing.refresh(page)
    # (finding the hidden lines of a section of a big design takes most of a minute)
    _print(section.Name not in drawn.names, "new hatch lines have no view drawn again", drawn.names)
    _print("Touched" not in section.State, "nor does the view wait for it", section.State)
    shown = [i for i in range(400) if drawing.cosmetic_of(section, "Edge%d" % i) is not None]
    _print(len(shown) == len(_hatch(section)) > 4, "and they are in its drawing", (len(shown), len(_hatch(section))))
    before = [drawing.edge_info(section, "Edge%d" % i) for i in shown]
    section.recompute()
    after = [drawing.edge_info(section, "Edge%d" % i) for i in shown]
    _print(_told(before) == _told(after), "as they are once it is drawn again", (before[:2], after[:2]))
    drawing.refresh(page)
    # -- hidden lines switched on, or another scale, and hatch lines added in one go: the view has its change to draw
    for what, change, seen in (
        ("hidden lines switched on", lambda: setattr(section, "HardHidden", True), lambda: bool(section.getHiddenEdges(False))),
        ("another scale", lambda: setattr(section, "Scale", 2.0), lambda: abs(_width(section) - 80.0) < 1e-3),
    ):
        drawing_cut.set_hatched(section, False)
        doc.recompute()
        _print(not _hatch(section) and not seen(), what + ": not yet", section.State)
        del drawn.names[:]
        change()
        drawing._add(section, "App::PropertyBool", drawing_cut.HATCHED, True)
        _print(not seen(), what + ": waits", section.State)
        drawing.refresh_depth(section)
        _print(section.Name in drawn.names and seen() and _hatch(section), what + " with new hatch lines: drawn", drawn.names)
    # -- and what waits for another reason goes on waiting, whatever is added to the view
    drawing_cut.set_hatched(section, False)
    doc.recompute()
    section.touch()
    drawing._add(section, "App::PropertyBool", drawing_cut.HATCHED, True)
    drawing.refresh_depth(section)
    _print("Touched" in section.State and _hatch(section), "a view touched before stays so", section.State)
    section.HardHidden, section.Scale = False, 1.0
    section.recompute()
    drawing.refresh(page)
    App.removeDocumentObserver(drawn)
    del drawn.names[:]

    faces = {name: f for _k, name, f in drawing_cut.cut_faces(section)}
    _print(sorted(faces) == ["Gasket", "Lower", "Pin", "Upper"], "four parts are cut", faces)
    rows = _hatch(section)
    _print(_angles(rows) == [45, 135], "parts are hatched differently", _angles(rows))

    def on(name):
        box = faces[name].BoundBox
        out = []
        for r in rows:
            x, y = (r[0] + r[2]) / 2.0, (r[1] + r[3]) / 2.0
            if box.XMin < x < box.XMax and box.YMin < y < box.YMax:
                if name in ("Pin",) or abs(x) > 3.0:
                    out.append(r)
        return out

    kinds = {n: _angles(on(n)) for n in ("Lower", "Upper", "Pin")}
    _print(
        all(len(k) == 1 for k in kinds.values()) and kinds["Lower"] != kinds["Upper"],
        "one hatching each, touching parts not alike",
        kinds,
    )
    _print(not on("Gasket"), "a face of 0.5 mm on the paper has none", on("Gasket"))
    outside = [r for r in rows if max(abs(r[0]), abs(r[2])) > 20.0 + 1e-3]
    _print(not outside, "every line stays on its part", outside)
    before = sorted(map(tuple, rows))

    # -- the pin whole
    drawing_cut.set_uncut(section, ["Pin"])
    doc.recompute()
    drawing.refresh(page)
    rows = _hatch(section)
    inside = [r for r in rows if min(abs(r[0]), abs(r[2])) < 3.0 - 1e-3]
    _print(not inside and rows, "a whole part is not hatched", inside)
    near = drawing_depth._Near(
        Part.makeCompound(
            [e for i, e in drawing_depth.section_lines(section)
             if i not in {o[0] for o in drawing_depth.stored(section)}]
            + [Part.makeLine(V(r[0], r[1], 0), V(r[2], r[3], 0)) for r in _lines(section)]
        )
    )  # fmt: skip
    box = section_box(section)
    across = [
        near.gap(0.0, y) for y in (box[1] + 10.0, box[1] + 16.0, box[3] - 10.0, box[3] - 16.0)
    ]
    _print(min(across) > 0.5, "no line of the plates runs through it", across)
    sides = [near.gap(x, y) for x in (-3.0, 3.0) for y in (box[1] + 1.0, 0.0, box[3] - 1.0)]
    _print(max(sides) < 0.05, "its sides show from foot to head", sides)

    # -- a detail
    detail = drawing.add_detail(section, (0.0, 0.0), 6.0, (320.0, 200.0), scale=4.0)
    drawing.wait_for_detail_cuts()
    doc.recompute()
    drawing.refresh(page)
    rows = _hatch(detail)
    _print(bool(rows), "a detail of a section is hatched")
    _print(
        all(min(abs(r[0]), abs(r[2])) > 3.0 - 1e-3 for r in rows)
        and all(max(r[0] ** 2 + r[1] ** 2, r[2] ** 2 + r[3] ** 2) <= 36.0 + 1e-3 for r in rows),
        "inside its circle, not on the whole pin",
        rows,
    )
    gaps = sorted(
        {round((r[1] - r[0]) * 0.70710678 * 4.0, 2) for r in rows if _angles([r]) == [45]}
    )
    steps = {round(b - a, 1) for a, b in zip(gaps, gaps[1:])}
    _print(bool(steps) and steps <= {4.0, 8.0, 12.0}, "4 mm apart on the paper", (gaps, steps))

    # -- again cut, refused, saved
    drawing_cut.set_uncut(section, [])
    doc.recompute()
    drawing.refresh(page)
    _print(sorted(map(tuple, _hatch(section))) == before, "ticked again: as before")
    try:
        drawing_cut.set_uncut(section, ["Lower", "Upper", "Pin", "Gasket"])
        _print(False, "leaving everything whole is refused")
    except drawing.DrawingError as exc:
        _print("at least one" in str(exc), "leaving everything whole is refused", exc)
    names = {n for n, _i in drawing_annot.elements(section)}
    tags = drawing_cut.hatch_tags(section)
    hit = []
    for i in range(400):
        cosmetic = drawing.cosmetic_of(section, "Edge%d" % i)
        if cosmetic is not None and str(cosmetic.Tag) in tags and "Edge%d" % i in names:
            hit.append(i)
    _print(bool(tags) and not hit, "hatch lines are nothing to click on", hit[:5])
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "cut.dxf")
    drawing.export_dxf(page, path)
    with open(path) as handle:
        words = [line.strip() for line in handle]
    layers = [c for a, b, c in zip(words, words[1:], words[2:]) if (a, b) == ("LINE", "8")]
    _print(layers.count("HATCH") >= len(before), "the DXF has them on HATCH", layers.count("HATCH"))
    drawing_cut.set_uncut(section, ["Pin"])
    doc.recompute()
    drawing.refresh(page)
    kept = drawing._get(section, drawing_cut.KEY, "")
    name = section.Name
    path = os.path.join(folder, "cut.FCStd")
    drawing.wait_for_detail_cuts()
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    section = doc.getObject(name)
    doc.recompute()
    drawing.refresh(drawing.page_of(section))
    _print(drawing_cut.uncut_names(section) == ["Pin"], "opened again: the pin still whole")
    _print(drawing._get(section, drawing_cut.KEY, "") == kept, "opened again: the same lines")
    drawing.wait_for_detail_cuts()
    App.closeDocument(doc.Name)

    # -- one part, and a slice's detail
    doc = App.newDocument("One")
    shape = Part.makeBox(40, 20, 10).fuse(Part.makeCylinder(2, 5, V(10, 4, 10)))
    one = _solid(doc, "One", shape)
    page = drawing.create_drawing(doc, [one], label="One")
    top = drawing.add_base_view(page, [one], 150, 220, orientation="Top", scale=1.0)
    doc.recompute()
    section = drawing.add_section(
        top, (-30.0, -2.0), (30.0, -2.0), (0.0, -80.0), (150.0, 120.0), depth=("Slice", 0.0)
    )
    doc.recompute()
    drawing.refresh(page)
    _print(section.CutSurfaceDisplay == "PatHatch", "one part keeps TechDraw's hatching")
    off = len(drawing_depth.stored(section))
    detail = drawing.add_detail(section, (0.0, 0.0), 18.0, (320.0, 200.0), scale=1.0)
    drawing.wait_for_detail_cuts()
    doc.recompute()
    drawing.refresh(page)
    _print(off > 0 and len(drawing_depth.stored(detail)) > 0, "a slice's detail is a slice", off)
    # lines taken off a view that TechDraw has not drawn again are not lines of the part
    own = len(drawing_depth.section_lines(section))
    make = [(section.makeCosmeticCircle, V(1, 3, 0), 2.0, 1, 0.18)]
    make += [(section.makeCosmeticCircleArc, V(-1, 3, 0), 2.5, 90.0, 360.0, 1, 0.18)]
    tags = [drawing.cosmetic_line(section, V(1, 2, 0), V(5, 7, 0), 1, 0.18)]
    tags = [str(t) for t in tags + [drawing.cosmetic(1, *one) for one in make]]
    on = len(drawing_depth.section_lines(section))
    drawing_depth.take_off(section, tags)
    off = len(drawing_depth.section_lines(section))
    _print(
        own > 0 and (on, off) == (own, own), "lines taken off are not the part's", (own, on, off)
    )
    drawing_depth.draw_again(section, True)
    drawing_cut.set_hatched(section, False)
    drawing.refresh(page)
    _print(
        section.CutSurfaceDisplay == "Hide" and not _hatch(detail), "Hatch off: the detail's too"
    )
    drawing.wait_for_detail_cuts()
    App.closeDocument(doc.Name)
    print("cut check done %d" % _count[0], flush=True)


def section_box(section):
    xs, ys = [], []
    for _i, edge in drawing_depth.section_lines(section):
        box = edge.BoundBox
        xs += [box.XMin, box.XMax]
        ys += [box.YMin, box.YMax]
    return min(xs), min(ys), max(xs), max(ys)
