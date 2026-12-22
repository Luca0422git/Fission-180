# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing's Document Settings, its logo and its own title block fields (drawings in depth,
2026-12-22): real FreeCAD, no window; run by Fission180Tests/unit/test_drawing_settings_freecad.py.
Prints "settings check BAD <what>" for every failed check and "settings check done <n>" at the end.

A box 25.4 x 12.7 x 20.5, front view 2:1, a width (25.4), a height (20.5), a corner angle (90).

1 A new drawing: 3.5 mm text, first angle, TechDraw's own format; 25.4 reads "25.4".
2 Two decimals, trailing zeros, alternate units: "25.40 [1.000]" (trailing zeros in inches: 3
  decimals); units shown: "25.40 mm [1.000 in]"; an ordinate reads the same way. The dimension's
  own Hide beats the drawing's Show.
3 Text 5 mm: a note of 3.5 grows, one a person made 7 stays, a leader's text is 5.
4 Third angle on an ISO drawing: both sheets, the title block says so, the right view changes
  sides; the sheet's size changed later keeps it.
5 A drawing without settings (an older one) keeps its look; impossible values are refused.
6 Kept for new drawings: the next drawing has them; forgotten again.
7 A logo: on both sheets, inside its field, its proportions kept; typed fields stay; removed: the
  original title block. A field a person added can be filled in, and stays after a size change.
8 Undo of a change is one step; saved and opened again: all there.
"""

import base64
import os
import struct
import tempfile
import zlib

import FreeCAD as App
import Part

from fission180 import drawing, drawing_annot, drawing_settings, drawing_sheets
from fission180 import drawing_core as core

_count = [0]
V = App.Vector


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "settings check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True
    )


def png(width, height):
    """A grey picture of that size."""

    def part(kind, data):
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    rows = (b"\0" + b"\x80" * width) * height
    head = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    body = part(b"IHDR", head) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + body


def refused(what, call, words):
    try:
        call()
        _print(False, what, "not refused")
    except ValueError as exc:
        _print(words in str(exc), what, exc)


def main():
    kept = App.ParamGet(drawing_settings.PREFS).GetString("NewDrawings", "")
    drawing_settings.forget_for_new()
    try:
        _main()
    finally:
        if kept:
            App.ParamGet(drawing_settings.PREFS).SetString("NewDrawings", kept)
        else:
            drawing_settings.forget_for_new()
    print("settings check done %d" % _count[0], flush=True)


def _main():
    doc = App.newDocument("Settings")
    doc.UndoMode = 1
    box = doc.addObject("Part::Feature", "Box")
    box.Shape = Part.makeBox(25.4, 12.7, 20.5)
    page = drawing.create_drawing(doc, [box], label="Settings")
    front = drawing.add_base_view(page, [box], 120, 180, orientation="Front", scale=2.0)
    doc.recompute()
    right = drawing.add_projected(front, "Right", 40, 180)
    doc.recompute()
    lines = [(n, i) for n, i in drawing_annot.elements(front) if i["kind"] == "line"]
    flat = [n for n, i in lines if abs(i["p1"][1] - i["p2"][1]) < 1e-6]
    up = [n for n, i in lines if abs(i["p1"][0] - i["p2"][0]) < 1e-6]
    wide = drawing.add_dimension(front, [flat[0]], "DistanceX", (120, 215))
    high = drawing.add_dimension(front, [up[0]], "DistanceY", (160, 180))
    corner = drawing.add_dimension(front, [flat[0], up[0]], "Angle", (150, 210))
    note = drawing.add_text(page, ["A note"], (60, 80))
    title = drawing.add_text(page, ["A title"], (60, 100), size=7.0)
    leader = drawing_annot.add_annotation(
        page, {"kind": "leader", "lines": ["Look"], "off": [30.0, 30.0]}, front
    )
    doc.recompute()
    two = drawing_sheets.add_sheet(page)

    def said(dim=wide):
        drawing.refresh_dimensions(page)
        return drawing.dimension_text(dim)

    # -- 1
    _print(
        (drawing_settings.text_height(page), page.ProjectionType) == (3.5, "First angle"),
        "a new drawing: 3.5 mm, first angle",
        drawing_settings.settings(page),
    )
    _print(said() == "25.4" and not wide.Arbitrary, "25.4 as TechDraw writes it", said())

    # -- 2
    drawing_settings.set_settings(page, {"linear": "0.12", "trailing": True, "alternate": True})
    _print(said() == "25.40 [1.000]", "two decimals, zeros, inches in brackets", said())
    _print(wide.FormatSpec == said() and wide.Arbitrary, "on the sheet too", wide.FormatSpec)
    drawing_settings.set_settings(page, {"units_shown": True})
    _print(said() == "25.40 mm [1.000 in]", "units after both", said())
    _print(said(corner) == "90.00°", "an angle has no inches", said(corner))
    _print(
        drawing_annot.value_text(page, 12.7) == "12.70 mm [0.500 in]",
        "an ordinate's value the same way",
        drawing_annot.value_text(page, 12.7),
    )
    own = dict(drawing_annot.dimension_settings(high), alternate="Hide", units_shown="Hide")
    drawing_annot.set_dimension_settings(high, own)
    _print(said(high) == "20.50", "a dimension's own settings go first", said(high))
    drawing_settings.set_settings(
        page, {"trailing": False, "units_shown": False, "alternate": False, "linear": "Default"}
    )
    _print(said() == "25.4" and not wide.Arbitrary, "back to the plain value", wide.FormatSpec)

    # -- 3
    drawing_settings.set_settings(page, {"text": 5.0})
    sizes = (drawing._value(note.TextSize), drawing._value(title.TextSize))
    _print(sizes == (5.0, 7.0), "notes grow, one of its own height stays", sizes)
    texts = [p for p in drawing_annot.prims_of(leader) if p[0] == "text"]
    _print(texts and texts[0][3] == 5.0, "a leader's text too", texts)

    # -- 4
    before = drawing.view_position(right)[0]
    drawing_settings.set_settings(page, {"projection": "Third angle"})
    after = drawing.view_position(right)[0]
    _print(
        page.ProjectionType == two.ProjectionType == "Third angle"
        and abs(before - 40.0) < 1e-6
        and abs(after - 200.0) < 1e-6,
        "third angle: both sheets, the right view on the right",
        (page.ProjectionType, two.ProjectionType, before, after),
    )

    def svg(sheet):
        with open(sheet.Template.Template, encoding="utf-8") as handle:
            return handle.read()

    _print("ISO  3rd angle" in svg(page), "the title block says 3rd angle")
    drawing_sheets.set_sheet_settings(page, sheet="A2")
    _print(
        page.ProjectionType == "Third angle" and "ISO  3rd angle" in svg(page),
        "another size keeps it",
        page.ProjectionType,
    )
    drawing_sheets.set_sheet_settings(page, sheet="A3")

    # -- 5
    refused("no text of 0 mm", lambda: drawing_settings.set_settings(page, {"text": 0}), "between")
    refused(
        "no unknown precision",
        lambda: drawing_settings.set_settings(page, {"linear": "fine"}),
        "precision",
    )
    _print(drawing_settings.text_height(page) == 5.0, "a refused change changes nothing")
    old = drawing.create_drawing(doc, [box], label="Old")
    old.removeProperty(drawing_settings.PROP)
    now = drawing_settings.settings(old)
    _print(now["text"] is None and now["line"] is None, "an older drawing keeps its look", now)
    _print(drawing_settings.text_height(old) == 3.5, "its notes 3.5 mm")

    # -- 6
    drawing_settings.keep_for_new(page)
    new = drawing.create_drawing(doc, [box], label="New")
    start = drawing_settings.new_defaults()
    _print(
        drawing_settings.text_height(new) == 5.0
        and new.ProjectionType == "Third angle"
        and (start["standard"], start["sheet"]) == ("ISO", "A3"),
        "new drawings start like it",
        (drawing_settings.settings(new), start),
    )
    drawing_settings.forget_for_new()
    _print(drawing_settings.new_defaults() == drawing_settings.DEFAULTS, "forgotten again")

    # -- 7
    drawing_sheets.set_title_everywhere(page, {"Description": "A box"})
    logo = core.logo_of(png(60, 20))
    drawing_sheets.set_logo(page, logo)
    pictures = [
        p
        for p in core.template_primitives("ISO", "A3", {}, True, drawing.layout_of(page))
        if p[0] == "image"
    ]
    # (its field is 34 x 36 with 1 mm round it: 32 wide, 32 / 3 = 10.667 high)
    _print(
        len(pictures) == 1
        and abs(pictures[0][3] - 32.0) < 1e-6
        and abs(pictures[0][4] - 32.0 / 3) < 1e-6,
        "the logo in its proportions",
        [p[:5] for p in pictures],
    )
    _print("data:image/png" in svg(page) and "data:image/png" in svg(two), "on both sheets")
    _print(drawing.title(page).get("Description") == "A box", "typed fields stay")
    refused("a text file is no logo", lambda: core.logo_of(b"hello"), "PNG or JPEG")
    layout = drawing.layout_of(page)
    layout["height"] = 45.0
    layout["cells"].append(["Project", "PROJECT", 34.0, 36.0, 60.0, 9.0, 3.5])
    drawing.set_layout(page, layout)
    drawing_sheets.set_title_everywhere(page, {"Project": "P-42"})
    _print(drawing.title(page).get("Project") == "P-42", "a field of one's own is filled in")
    drawing_sheets.set_sheet_settings(page, sheet="A2")
    _print(drawing.title(page).get("Project") == "P-42", "and stays on another size")
    drawing_sheets.set_logo(two, None)
    _print(drawing.layout_of(two) is None, "no logo: the original title block again")

    # -- the AI does the same, and the DXF's report names what it leaves out
    from fission180 import export_report
    from fission180.ai import headless

    host = headless.HeadlessHost(allow_overwrite=True)
    picture = os.path.join(tempfile.mkdtemp(), "logo.png")
    with open(picture, "wb") as handle:
        handle.write(png(30, 30))
    args = {"drawing": page.Name, "fields": {"Project": "P-43"}, "logo": picture}
    answer = headless.call("edit_title_block", args, host)
    logo_now = (drawing.layout_of(page) or {}).get("logo") or {}
    _print(
        drawing.title(page).get("Project") == "P-43" and logo_now.get("w") == 30.0,
        "the AI fills an own field and sets a logo",
        answer["text"][:300],
    )
    answer = headless.call("edit_title_block", {"fields": {"Colour": "red"}}, host)
    _print(
        answer.get("is_error") and "Colour" in answer["text"],
        "an unknown field is refused",
        answer["text"][:300],
    )
    lost = [i["key"] for i in export_report.losses(doc, page, "drawing_dxf", which="current")]
    _print("logo" in lost, "the DXF's report names the logo", lost)
    headless.call("edit_title_block", {"drawing": page.Name, "logo": ""}, host)
    _print(not (drawing.layout_of(page) or {}).get("logo"), "and takes it out")
    values = {"alternate": False, "units_shown": False, "linear": "Default"}
    drawing_settings.set_settings(page, values)

    # -- 8
    doc.openTransaction("Document Settings")
    drawing_settings.set_settings(page, {"linear": "0"})
    doc.commitTransaction()
    one = said()
    doc.undo()
    _print((one, said()) == ("25", "25.4"), "one undo step", (one, said()))
    drawing_sheets.set_logo(page, logo)
    drawing_settings.set_settings(page, {"alternate": True})
    path = os.path.join(tempfile.mkdtemp(), "settings.FCStd")
    doc.recompute()
    names = page.Name, wide.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    page, wide = (doc.getObject(n) for n in names)
    drawing.refresh(page)
    _print(drawing.dimension_text(wide) == "25.4 [1]", "opened again", drawing.dimension_text(wide))
    raw = base64.b64decode(drawing.layout_of(page)["logo"]["data"].split(",")[1])
    _print(raw == png(60, 20), "the logo came along")
    App.closeDocument(doc.Name)
