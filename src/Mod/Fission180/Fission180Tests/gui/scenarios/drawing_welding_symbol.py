# SPDX-License-Identifier: LGPL-2.1-or-later
"""SYMBOLS > Welding Symbol with real input (known issue fixed 2026-12-18: drawings had no
welding symbols). The plate of the drawing2_* scenarios, its Top view at 1:1.

A  SYMBOLS > Welding Symbol: a click on empty paper is refused (click the joint's edge); the
   plate's bottom edge, then a place below right: a fillet weld, arrow side, its arrow on the
   edge; the size 5 and length 40 typed, Side Both: the symbol shows them; OK.
B  Ctrl+Z takes it away, Ctrl+Y brings it back; double-click it: its dialog with the values.
C  The DXF has its size and length (layer SYMBOLS).
"""

import os
import tempfile

from Fission180Tests.gui import drawing2_steps as w
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as wi


def welds():
    return w.annotations("weld")


def data(obj):
    from fission180 import drawing_annot

    return drawing_annot.annotation_data(obj)


# -- A ------------------------------------------------------------------------------------------
def a_command():
    w.menu("SYMBOLS", "Welding Symbol")


def a_paper():
    p = d.panel_of("WeldPanel")
    if h.check("the Welding Symbol dialog", p is not None, d.panel()):
        d.click_at(380, 250)


def a_refused():
    p = d.panel_of("WeldPanel")
    said = p.message.text() if p is not None else ""
    h.check("empty paper: it asks for an edge", "edge" in said, said)
    w.click(10.0, -25.0)  # the plate's bottom edge


def a_place():
    w.move(35.0, -40.0)
    w.click(40.0, -45.0)


def a_made():
    found = welds()
    if not h.check("a welding symbol was made", len(found) == 1, found):
        return
    weld = data(found[0]).get("weld") or {}
    h.check(
        "a fillet weld, arrow side", (weld.get("type"), weld.get("side")) == ("fillet", "arrow")
    )
    p = d.panel_of("WeldPanel")
    wi.type_text(p.size, "5")
    wi.type_text(p.length, "40")
    p.side_box.setCurrentIndex(2)  # Both sides


def a_values():
    from fission180 import drawing_annot

    obj = welds()[0]
    weld = data(obj).get("weld") or {}
    h.check(
        "size 5, length 40, both sides",
        (weld.get("size"), weld.get("length"), weld.get("side")) == ("5", "40", "both"),
        weld,
    )
    texts = [p[4] for p in drawing_annot.prims_of(obj) if p[0] == "text"]
    h.check("the symbol shows them on both sides", texts == ["5", "40", "5", "40"], texts)
    w.ok()


def a_closed():
    h.check("OK closes the dialog", d.panel() is None, d.panel())
    h.check("its label", welds()[0].Label == "Weld: Fillet", welds()[0].Label)
    d.undo()


# -- B ------------------------------------------------------------------------------------------
def b_undone():
    h.check("Ctrl+Z: it is gone", not welds(), welds())
    d.redo()


def b_redone():
    if h.check("Ctrl+Y: it is back", len(welds()) == 1, welds()):
        point = w.annotation_point(welds()[0])
        d.double_click_at(*point)


def b_dialog():
    p = d.panel_of("WeldPanel")
    if h.check("double-click: its dialog", p is not None, d.panel()):
        h.check("with its size", p.size.text() == "5", p.size.text())
        w.cancel()


# -- C ------------------------------------------------------------------------------------------
def c_dxf():
    from fission180 import drawing, drawing_core

    path = os.path.join(tempfile.mkdtemp(prefix="fission180_weld_"), "weld.dxf")
    drawing.export_dxf(d.page(), path)
    with open(path, encoding="utf-8") as handle:
        ents = drawing_core.read_dxf_entities(handle.read())
    texts = [(e[1].get(1, [""])[0], e[1].get(8, [""])[0]) for e in ents if e[0] == "TEXT"]
    h.check(
        "the DXF has 5 and 40 on SYMBOLS",
        ("5", "SYMBOLS") in texts and ("40", "SYMBOLS") in texts,
        texts,
    )


h.run(
    "drawing_welding_symbol",
    [w.new_design("Weld")]
    + w.sheet_steps()
    + [d.wait_geometry(1500), a_command, a_paper, a_refused, a_place, a_made, a_values]
    + [a_closed, b_undone, b_redone, b_dialog, c_dxf],
    paced_by="state",
)
