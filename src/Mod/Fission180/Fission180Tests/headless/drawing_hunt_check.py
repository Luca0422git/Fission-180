# SPDX-License-Identifier: LGPL-2.1-or-later
"""Bugs found by the drawings bug hunt of 2026-12-18, in real FreeCAD without a window; run by
Fission180Tests/unit/test_drawing_hunt_freecad.py. Prints "drawing hunt check BAD <what>" for
every failed check and "drawing hunt check done <n>" at the end.

1 The DXF of a view with hidden edges (the plate's Top view, its holes through it): no hidden
  edge lies right under a visible one (a through hole's far end, seen through it, was written
  again on HIDDEN), and hidden edges that are not under a visible one are still written.
2 A section line beside the part (it cut nothing: an empty section view) and a detail
  circle off the part (an invalid detail view, red, an error in the Report view) are refused
  with the reason; a line across the part, a circle over a plain face or round a hole work.
3 A section on a second sheet gets a letter no view of the drawing has (it was A again), and
  a letter in use is refused.
"""

import os
import tempfile

import FreeCAD as App

from Fission180Tests.gui import drawing_fixtures as fx
from fission180 import drawing, drawing_core

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "drawing hunt check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _entities(page):
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_hunt_"), "hunt.dxf")
    drawing.export_dxf(page, path)
    with open(path, encoding="utf-8", errors="replace") as handle:
        return drawing_core.read_dxf_entities(handle.read())


def _key(ent):
    kind, codes = ent
    num = lambda c: round(float(codes[c][0]), 3)  # noqa: E731
    if kind == "CIRCLE":
        return ("CIRCLE", num(10), num(20), num(40))
    if kind == "ARC":
        return ("ARC", num(10), num(20), num(40), num(50), num(51))
    if kind == "LINE":
        ends = sorted([(num(10), num(20)), (num(11), num(21))])
        return ("LINE", tuple(ends))
    return None


def main():
    doc = App.newDocument("DrawingHunt")
    body = fx.plate(doc)
    doc.recompute()
    page = drawing.create_drawing(doc, [body], label="Hunt")
    view = drawing.add_base_view(page, [body], 150.0, 170.0, orientation="Top", scale=1.0)
    side = drawing.add_base_view(page, [body], 300.0, 170.0, orientation="Front", scale=1.0)
    doc.recompute()
    ents = _entities(page)
    layer = lambda e: e[1].get(8, [""])[0]  # noqa: E731
    visible = {_key(e) for e in ents if layer(e) == "VISIBLE"}
    hidden = [_key(e) for e in ents if layer(e) == "HIDDEN"]
    under = [k for k in hidden if k in visible]
    _print(not under, "no hidden edge right under a visible one", under)
    _print(len(hidden) >= 2, "the holes' hidden sides in the Front view are still there", hidden)

    # 2 a section line beside the part, a detail circle off it: refused with the reason
    bad = [o.Label for o in doc.Objects if "Invalid" in o.State]
    try:
        drawing.add_section(view, (-45.0, 40.0), (45.0, 40.0), (0.0, 60.0), (150.0, 90.0))
        refused = ""
    except drawing.DrawingError as exc:
        refused = str(exc)
    _print("does not cross the part" in refused, "a cut line beside the part is refused", refused)
    sections = [o for o in doc.Objects if drawing.is_section(o)]
    _print(not sections, "and no empty section view is left", [o.Label for o in sections])
    cut = drawing.add_section(view, (-45.0, -10.0), (45.0, -10.0), (0.0, -60.0), (150.0, 90.0))
    doc.recompute()
    _print(drawing.has_geometry(cut), "a line across the part makes its section")
    try:
        drawing.add_detail(view, (60.0, 60.0), 5.0, (330.0, 90.0))
        refused = ""
    except drawing.DrawingError as exc:
        refused = str(exc)
    _print(
        "shows nothing of the part" in refused, "a detail circle off the part is refused", refused
    )
    detail = drawing.add_detail(view, (0.0, 0.0), 4.0, (330.0, 90.0))  # (inside the top face)
    doc.recompute()
    _print("Invalid" not in detail.State, "a circle over a plain face is a detail", detail.State)
    edge = drawing.add_detail(view, (-20.0, -10.0), 7.0, (330.0, 40.0))  # (round a hole)
    doc.recompute()
    _print(drawing.has_geometry(edge), "a circle round a hole is a detail")
    now = [o.Label for o in doc.Objects if "Invalid" in o.State]
    _print(now == bad, "nothing invalid is left in the design", now)

    # 3 letters are the drawing's: a section on sheet 2 is not lettered A again
    from fission180 import drawing_sheets

    sheet2 = drawing_sheets.add_sheet(page)
    other = drawing.add_base_view(sheet2, [body], 150.0, 170.0, orientation="Top", scale=1.0)
    doc.recompute()
    cut2 = drawing.add_section(other, (-45.0, 10.0), (45.0, 10.0), (0.0, -60.0), (150.0, 90.0))
    taken = [
        str(getattr(v, prop, "") or "")
        for v in drawing.all_views(page)
        for prop in ("SectionSymbol", "Reference")
        if getattr(v, prop, "")
    ]
    _print(
        cut2.SectionSymbol not in taken,
        "a section on sheet 2 gets a letter of its own",
        (cut2.SectionSymbol, taken),
    )
    try:
        drawing.add_detail(other, (-20.0, -10.0), 7.0, (330.0, 90.0), label=cut.SectionSymbol)
        refused = ""
    except drawing.DrawingError as exc:
        refused = str(exc)
    _print("already has the letter" in refused, "a letter in use is refused", refused)
    del side
    App.closeDocument(doc.Name)
    print("drawing hunt check done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
