# SPDX-License-Identifier: LGPL-2.1-or-later
"""Bugs found by the drawings bug hunt of 2026-12-18, in real FreeCAD without a window; run by
Fission180Tests/unit/test_drawing_hunt_freecad.py. Prints "drawing hunt check BAD <what>" for
every failed check and "drawing hunt check done <n>" at the end.

1 The DXF of a view with hidden edges (the plate's Top view, its holes through it): no hidden
  edge lies right under a visible one (a through hole's far end, seen through it, was written
  again on HIDDEN), and hidden edges that are not under a visible one are still written.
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
    del view, side
    App.closeDocument(doc.Name)
    print("drawing hunt check done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
