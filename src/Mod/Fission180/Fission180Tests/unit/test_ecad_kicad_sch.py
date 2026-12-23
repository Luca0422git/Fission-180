# SPDX-License-Identifier: LGPL-2.1-or-later
"""KiCad's schematics and symbol libraries: read, written, nothing lost (the texts here are our own)."""

import sys
import time
from pathlib import Path

import pytest

from fission180.ecad import model, place
from fission180.ecad.kicad import pieces, sch, sexpr, sym

REPO = Path(__file__).resolve().parents[5]
sys.path.append(str(REPO / "tools/fission180/ecad"))
kicad_files = pytest.importorskip("kicad_files")

MM = 1_000_000
LOOKS = "(effects (font (size 1.27 1.27)))"

DEVICE = """
(symbol "%s"
  (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes))
  (exclude_from_sim no) (in_bom yes) (on_board yes)
  (property "Reference" "R" (at 2.032 0 90) (effects (font (size 1.27 1.27)) (justify left)))
  (property "Value" "R" (at 0 0 90) (effects (font (size 1.27 1.5) (thickness 0.3) (bold yes))))
  (property "Footprint" "" (at -1.778 0 90) (effects (font (size 1.27 1.27)) (hide yes)))
  (property "ki_fp_filters" "R_*" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
  (symbol "%s_0_1"
    (rectangle (start -1.016 -2.54) (end 1.016 2.54) (stroke (width 0.254) (type default)) (fill (type none)))
    (text "R &" (at 1 2 900) (effects (font (size 1 1)) (hide yes))))
  (symbol "%s_1_1"
    (pin passive line (at 0 3.81 270) (length 1.27) (name "~" (effects (font (size 1.27 1.27))))
      (number "1" (effects (font (size 1.27 1.27)))))
    (pin %s line (at 0 -3.81 90) (length 1.27) (name "~" (effects (font (size 1.27 1.27) (italic yes))))
      (number "2" (effects (font (size 1.27 1.27)))) (alternate "OUT" output inverted)))
  (embedded_fonts no))
"""


def device(name="Device:R", kind="passive"):
    base = name.split(":")[-1]
    return DEVICE % (name, base, base, kind)


ROOT = (
    """(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") (uuid "root-uid") (paper "User" 200 150.5)
  (title_block (title "A \\"title\\"") (date "2026-12-23") (rev "B") (company "Us") (comment 1 "one") (comment 4 "four"))
  (lib_symbols """
    + device()
    + device("R_1", "input")
    + device("Device:Unused")
    + """)
  (bus_alias "USB" (members "D+" "D-"))
  (rule_area (exclude_from_sim yes) (in_bom yes) (on_board yes) (dnp no)
    (polyline (pts (xy 1 1) (xy 9 1) (xy 9 9)) (stroke (width 0) (type dash)) (fill (type none)) (uuid area-uid)))
  (text "Two\\nlines" (exclude_from_sim no) (at 10 20 0) (effects (font (face "Arial") (size 2 2) (color 255 0 0 0.5))
    (justify left bottom) (href "https://example.org")) (uuid "t1"))
  (text_box "Box" (exclude_from_sim no) (at 10 30 0) (size 20 -5) (margins 1 1 1 1) (stroke (width -0.0001) (type solid))
    (fill (type color) (color 1 2 3 1)) """
    + LOOKS
    + """ (uuid "t2"))
  (arc (start 0 0) (mid 1 1) (end 2 0) (stroke (width 0.1) (type dot) (color 0 0 0 1)) (fill (type outline)) (uuid a1))
  (circle (center 5 5) (radius 2.5) (stroke (width 0) (type default)) (fill (type background)) (uuid c1))
  (bezier (pts (xy 0 0) (xy 1 0) (xy 1 1) (xy 2 1)) (stroke (width 0) (type default)) (fill (type none)) (uuid b1))
  (image (at 50 60) (scale 0.47244094488188976) (uuid "i1") (data "AAAABBBB" "CCCC"))
  (table (column_count 1) (border (external yes)) (cells (table_cell "x" (at 1 2 0) (uuid "cell"))))
  (junction (at 30 40) (diameter 0) (color 0 0 0 0) (uuid "j1"))
  (no_connect (at 31 40) (uuid "n1"))
  (bus_entry (at 40 40) (size 2.54 -2.54) (stroke (width 0) (type default)) (uuid "e1"))
  (wire (pts (xy 10 40) (xy 30 40)) (stroke (width 0) (type default)) (uuid "w1"))
  (bus (pts (xy 40 10) (xy 40 40)) (stroke (width 0.5) (type solid)) (uuid "w2"))
  (label "NET" (at 12 40 0) (fields_autoplaced yes) (effects (font (size 1.27 1.27)) (justify left bottom)) (uuid "l1"))
  (global_label "VBUS" (shape input) (at 13 40 180) (effects (font (size 1.27 1.27)) (justify right)) (uuid "l2")
    (property "Intersheetrefs" "${INTERSHEET_REFS}" (at 3 40 0) (effects (font (size 1.27 1.27)) (hide yes))))
  (netclass_flag "" (length 2.54) (shape round) (at 5 1 0) """
    + LOOKS
    + """ (uuid "l3")
    (property "Netclass" "Fast" (at 6 1 0) (effects (font (size 1.27 1.27)))))
  (symbol (lib_id "Device:R") (at 30 43.81 0) (unit 1) (exclude_from_sim no) (in_bom no) (on_board yes) (dnp yes)
    (fields_autoplaced yes) (uuid "s1")
    (property "Reference" "R1" (at 32 42 0) """
    + LOOKS
    + """) (property "Value" "10k" (at 32 45 0) """
    + LOOKS
    + """)
    (property "MPN" "X-1" (at 0 0 0) (show_name yes) (effects (font (size 1.27 1.27)) (hide yes)))
    (pin "1" (uuid "p1")) (pin "2" (uuid "p2") (alternate "OUT")) (pin "2" (uuid "p3"))
    (instances (project "Board" (path "/root-uid" (reference "R1") (unit 1)))
      (project "Other" (path "/other-uid" (reference "R77") (unit 1)))))
  (symbol (lib_name "R_1") (lib_id "Device:R") (at 60 40 90) (mirror y) (unit 1) (exclude_from_sim yes) (in_bom yes)
    (on_board yes) (dnp no) (uuid "s2") (property "Reference" "R2" (at 0 0 0) """
    + LOOKS
    + """)
    (instances (project "Board" (path "/root-uid" (reference "R2") (unit 1)))))
  (sheet (at 100 20) (size 30 20) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)
    (stroke (width 0.1524) (type solid) (color 1 2 3 1)) (fill (color 0 0 0 0)) (uuid "box1")
    (property "Sheetname" "left" (at 100 19 0) """
    + LOOKS
    + """) (property "Sheetfile" "sub/child.kicad_sch" (at 100 41 0) """
    + LOOKS
    + """)
    (pin "IN" input (at 100 30 180) (uuid "sp1") (effects (font (size 1.27 1.27)) (justify left)))
    (instances (project "Board" (path "/root-uid" (page "2")))))
  (sheet (at 140 20) (size 30 20) (stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0)) (uuid "box2")
    (property "Sheetname" "right" (at 140 19 0) """
    + LOOKS
    + """) (property "Sheetfile" "sub\\\\child.kicad_sch" (at 140 41 0) """
    + LOOKS
    + """)
    (instances (project "Board" (path "/root-uid" (page "3")))))
  (from_the_future (a 1 (b "two words")) yes)
  (sheet_instances (path "/" (page "1")))
  (embedded_fonts no))"""
)

CHILD = (
    '(kicad_sch (version 20231120) (generator "eeschema") (uuid "child-uid") (paper "A4" portrait) (lib_symbols '
    + device("Device:R", "output")
    + """)
  (hierarchical_label "IN" (shape input) (at 10 10 180) (effects (font (size 1.27 1.27)) (justify right)) (uuid "h1"))
  (symbol (lib_id "Device:R") (at 10 13.81 0) (unit 1) (in_bom yes) (on_board yes) (dnp no) (fields_autoplaced) (uuid "s3")
    (property "Reference" "R3" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (instances (project "Board" (path "/root-uid/box1" (reference "R3") (unit 1))
      (path "/root-uid/box2" (reference "R4") (unit 1))))))"""
)

TEXTS = {"Board.kicad_sch": ROOT, "sub/child.kicad_sch": CHILD}


@pytest.fixture()
def design():
    return sch.read(TEXTS, "Board.kicad_sch")


def test_what_is_read(design):
    top = design.top
    assert (design.project, design.page, top.uid, top.paper) == ("Board", "1", "root-uid", "User 200 150.5")
    assert (top.title.title, top.title.revision, top.title.comments) == ('A "title"', "B", {"1": "one", "4": "four"})
    assert top.bus_aliases == {"USB": ["D+", "D-"]}
    assert [w.bus for w in top.wires] == [False, True] and top.wires[0].points == [(10 * MM, 40 * MM), (30 * MM, 40 * MM)]
    r1, r2 = top.symbols
    assert (r1.symbol, r1.drawn_as, r1.in_bom, r1.fitted) == ("Device:R", "", False, False)
    assert r1.instances == {"/root-uid": ["R1", 1]} and r1.alternates == {"2": "OUT"}
    assert (r2.symbol, r2.drawn_as, r2.mirror, r2.angle, r2.in_simulation) == ("Device:R", "R_1", "y", 90, False)
    assert {label.kind for label in top.labels} == {"local", "global", "class"}
    assert [box.file for box in top.sheets] == ["sub/child.kicad_sch"] * 2
    assert [box.pages for box in top.sheets] == [{"/root-uid": "2"}, {"/root-uid": "3"}]
    kinds = {g.kind for g in top.graphics}
    assert kinds == {"rule_area", "text", "textbox", "arc", "circle", "curve", "image", "other"}
    text = next(g for g in top.graphics if g.kind == "text")
    assert text.text == "Two\nlines" and text.style.face == "Arial" and text.style.color == "#ff000080"
    circle = next(g for g in top.graphics if g.kind == "circle")
    assert circle.points == [(5 * MM, 5 * MM), (7_500_000, 5 * MM)] and circle.fill == "background"
    assert next(g for g in top.graphics if g.kind == "rule_area").points == [(MM, MM), (9 * MM, MM), (9 * MM, 9 * MM)]


def test_two_sheets_with_different_symbols_of_one_name(design):
    child = design.sheets["sub/child.kicad_sch"].symbols[0]
    assert child.drawn_as == "Device:R@2"
    assert design.symbols["Device:R"].pins[1].kind == "passive"
    assert design.symbols[child.drawn_as].pins[1].kind == "output"
    text = sch.write(design)["sub/child.kicad_sch"]
    assert '(symbol "Device:R"' in text and "lib_name" not in text and "@2" not in text
    # the part moves to the sheet that has the other one: both get on, under two names
    design.top.symbols.append(child)
    again = sch.read(sch.write(design), "Board.kicad_sch")
    assert [again.symbols[s.drawn_as or s.symbol].pins[1].kind for s in again.top.symbols] == ["passive", "input", "output"]


def test_a_symbol(design):
    r = design.symbols["Device:R"]
    assert (r.name, r.library, r.id, r.units, r.bodies) == ("R", "Device", "Device:R", 1, 1)
    assert r.pin_numbers_hidden and r.pin_names_hidden and r.pin_name_offset == 0
    assert (r.pins[0].x, r.pins[0].y, r.pins[0].angle, r.pins[0].length) == (0, 3_810_000, 270, 1_270_000)
    assert r.pins[1].alternates == [["OUT", "output", "inverted"]]
    text = next(g for g in r.graphics if g.kind == "text")
    assert text.angle == 90 and text.hidden and text.unit == 0
    value = model.find_field(r, "Value").style
    assert (value.height, value.width, value.thickness, value.bold) == (1_270_000, 1_500_000, 300_000, True)
    placed = design.top.symbols[0]
    assert [(x, y) for _pin, x, y in place.pins_of(placed, r)] == [(30 * MM, 40 * MM), (30 * MM, 47_620_000)]


def test_nothing_is_lost(design):
    notes = []
    texts = sch.write(design, notes=notes)
    assert notes == []
    assert set(texts) == set(TEXTS)
    own = design.project, {where for where, _file, _name in sch.paths(design)}
    for name, before in TEXTS.items():
        assert kicad_files.missing(sexpr.parse(before), sexpr.parse(texts[name]), own) == []


def test_the_comparison_sees_a_loss(design):
    design.top.extra = [text for text in design.top.extra if "from_the_future" not in text]
    design.top.symbols[0].fields.pop()
    found = kicad_files.missing(sexpr.parse(ROOT), sexpr.parse(sch.write(design)["Board.kicad_sch"]))
    assert any("from_the_future" in one for one in found) and any("MPN" in one for one in found)


def test_read_write_read(design):
    again = sch.read(sch.write(design), "Board.kicad_sch")
    design.sheets["sub/child.kicad_sch"].version = pieces.KICAD_9  # (was KiCad 8's)
    assert again == design
    assert sch.write(again) == sch.write(design)
    assert model.Schematic.from_dict(design.to_dict()) == design


def test_paths(design):
    assert sch.paths(design) == [
        ("/root-uid", "Board.kicad_sch", "/"),
        ("/root-uid/box1", "sub/child.kicad_sch", "/left/"),
        ("/root-uid/box2", "sub/child.kicad_sch", "/right/"),
    ]
    assert design.sheets["sub/child.kicad_sch"].symbols[0].instances == {
        "/root-uid/box1": ["R3", 1], "/root-uid/box2": ["R4", 1]
    }  # fmt: skip


def test_kicad_10_keeps_its_notation():
    new = ROOT.replace("20250114", "20260306").replace("(dnp yes)", '(in_pos_files no) (dnp yes) (body_style 1)')
    new = new[:-1] + '(group "G" (uuid "g1") (members "s1" "w1")))'
    new = new.replace('"/root-uid" (reference "R2") (unit 1)', '"/root-uid" (reference "R2") (unit 1) (variant (name "V") (dnp yes))')
    schematic = sch.read({**TEXTS, "Board.kicad_sch": new}, "Board.kicad_sch")
    assert not schematic.top.symbols[0].in_positions
    notes = []
    texts = sch.write(schematic, notes=notes)
    assert notes == [] and "(version 20260306)" in texts["Board.kicad_sch"] and "(version 20250114)" in texts["sub/child.kicad_sch"]
    own = "Board", {"/root-uid"}
    assert kicad_files.missing(sexpr.parse(new), sexpr.parse(texts["Board.kicad_sch"]), own) == []
    assert "in_pos_files" not in sch.write(schematic, version=pieces.KICAD_9, notes=notes)["Board.kicad_sch"]
    assert "variants" in notes[0] and "place files" in notes[0]


def test_kicad_9_unless_something_needs_10():
    design = model.new_design("New").schematic
    symbol = design.symbols["Device:R"] = sym.read_symbol(sexpr.parse(device()))
    part = model.SheetSymbol(symbol="Device:R")
    design.top.symbols.append(part)
    notes = []

    def number(**more):
        del notes[:]
        return sexpr.value(sexpr.parse(sch.write(design, notes=notes, **more)["New.kicad_sch"]), "version")

    assert number() == "20250114" and notes == []
    box = model.Graphic("rect", [(0, 0), (MM, MM)])
    for owner, name, value, words in (
        (part, "in_positions", False, "place files"), (symbol, "power", "local", "one sheet"),
        (symbol, "extra", ["(body_styles a b)"], "body styles"), (box, "radius", 1000, "rounded"), (box, "fill", "hatch", "hatched"),
    ):  # fmt: skip
        before = getattr(owner, name)
        design.top.graphics = [box] if owner is box else []
        setattr(owner, name, value)
        assert number() == str(pieces.KICAD_10) and words in notes[0], words
        assert number(version=pieces.KICAD_9) == "20250114" and words in notes[0] and "left out" in notes[0]
        setattr(owner, name, before)
    design.top.graphics, part.locked = [], True
    assert number() == "20250114" and "locked" in notes[0]


def test_kicad_6_files_references_in_the_root():
    child = CHILD.replace("20231120", "20211123").split("(instances")[0] + "))"
    root = ROOT.replace("20250114", "20211123").replace("Sheetname", "Sheet name").replace("Sheetfile", "Sheet file")
    root = root.replace('(sheet_instances (path "/" (page "1")))', """(sheet_instances (path "/" (page "1")) (path "/box1" (page "7")))
      (symbol_instances (path "/s1" (reference "R9") (unit 1) (value "10k") (footprint ""))
        (path "/box1/s3" (reference "R5") (unit 1) (value "") (footprint ""))
        (path "/box2/s3" (reference "R6") (unit 1) (value "") (footprint "")))""")
    root = "".join(root.split('(instances (project "Board" (path "/root-uid" (page "2"))))'))
    schematic = sch.read({"a.kicad_sch": root, "sub/child.kicad_sch": child}, "a.kicad_sch")
    assert schematic.sheets["sub/child.kicad_sch"].symbols[0].instances == {
        "/root-uid/box1": ["R5", 1], "/root-uid/box2": ["R6", 1]
    }  # fmt: skip
    assert schematic.top.sheets[0].pages == {"/root-uid": "7"} and schematic.top.sheets[0].name == "left"


def test_a_missing_sheet_file():
    notes = []
    schematic = sch.read({"Board.kicad_sch": ROOT}, "Board.kicad_sch", notes=notes)
    assert "sub/child.kicad_sch" in notes[0] and list(schematic.sheets) == ["Board.kicad_sch"]
    assert len(sch.paths(schematic)) == 1 and sch.write(schematic)["Board.kicad_sch"].count("child.kicad_sch") == 2


def test_renaming_a_sheet_file(design):
    design.sheets["deep/new.kicad_sch"] = design.sheets.pop("sub/child.kicad_sch")
    design.top.sheets[0].file = design.top.sheets[1].file = "deep/new.kicad_sch"
    design.top.sheets[0].name = "links"
    again = sch.read(sch.write(design), "Board.kicad_sch")
    assert [(b.name, b.file) for b in again.top.sheets] == [("links", "deep/new.kicad_sch"), ("right", "deep/new.kicad_sch")]


def test_a_design_made_here():
    design = model.new_design("New").schematic
    design.symbols["Device:R"] = sym.read_symbol(sexpr.parse(device()))
    design.top.symbols.append(model.SheetSymbol(symbol="Device:R", instances={"/" + design.top.uid: ["R1", 1]}))
    design.top.graphics.append(model.Graphic("line", [(0, 0), (MM, 0)]))
    design.top.graphics.append(model.Graphic("poly", [(0, 0), (MM, 0), (MM, MM)], fill="solid"))
    design.top.sheets.append(model.SheetBox(name="Sub", file="Sub.kicad_sch"))
    design.sheets["Sub.kicad_sch"] = model.Sheet()
    again = sch.read(sch.write(design), design.root)
    assert again.top.symbols[0].instances == design.top.symbols[0].instances
    assert again.top.sheets[0].name == "Sub" and len(again.top.graphics[1].points) == 4


# ---------------------------------------------------------------------------------------------- broken files
def _broken():
    yield "empty", ""
    yield "blank", "  \n"
    yield "words", "hello there"
    yield "cut off", ROOT[: len(ROOT) // 2]
    yield "cut in a text", ROOT[: ROOT.index("Two") + 1]
    yield "a bracket too many", ROOT + ")"
    yield "a board", "(kicad_pcb (version 20241229))"
    yield "too deep", "(kicad_sch " + "(a " * 100_000 + ")" * 100_001
    yield "huge", ROOT.replace("(at 30 40)", "(at 1e300 40)")
    yield "endless", ROOT.replace("(at 30 40)", "(at inf 40)")
    yield "no number", ROOT.replace("(at 30 40)", "(at nan 40)")
    yield "a word for a number", ROOT.replace("(at 30 40)", "(at here 40)")
    yield "half a place", ROOT.replace("(at 30 40)", "(at 30)")
    yield "a list for a word", ROOT.replace('(lib_id "Device:R")', '(lib_id ("Device:R"))', 1)
    yield "a wire with one end", ROOT.replace("(xy 10 40) (xy 30 40)", "(xy 10 40)")
    yield "a wire without points", ROOT.replace("(pts (xy 10 40) (xy 30 40))", "")
    yield "units without end", ROOT.replace("R_1_1", "R_999999999_1")
    yield "no unit", ROOT.replace("R_0_1", "R")
    yield "unit", ROOT.replace("(unit 1)", "(unit x)", 1)
    yield "version", ROOT.replace("20250114", "(new)", 1)
    yield "nulls", ROOT.replace("(junction", "(\0junction (", 1)


@pytest.mark.parametrize("text", [pytest.param(text, id=name) for name, text in _broken()])
def test_broken_files_are_refused_in_words(text):
    start = time.monotonic()
    with pytest.raises(ValueError) as problem:
        sch.read({"a.kicad_sch": text}, "a.kicad_sch")
    assert "a.kicad_sch" in str(problem.value) and len(str(problem.value)) < 400
    assert isinstance(problem.value, pieces.KiCadFileError) and time.monotonic() - start < 5


def test_a_sheet_inside_itself():
    inside = CHILD[:-1] + '(sheet (at 0 0) (size 9 9) (uuid "me") (property "Sheetname" "x" (at 0 0 0)) %s))'
    for file in ("child.kicad_sch", "../Board.kicad_sch"):
        child = inside % ('(property "Sheetfile" "%s" (at 0 0 0))' % file)
        with pytest.raises(pieces.KiCadFileError, match="inside itself"):
            sch.read({**TEXTS, "sub/child.kicad_sch": child}, "Board.kicad_sch")


def test_sheets_that_multiply():
    box = '(sheet (at 0 0) (size 9 9) (uuid "%s") (property "Sheetname" "x" (at 0 0 0)) (property "Sheetfile" "%d.kicad_sch" (at 0 0 0)))'
    texts = {}
    for n in range(40):  # each uses the next one twice: 2^40 places
        texts["%d.kicad_sch" % n] = '(kicad_sch (version 20250114) (uuid "u%d") %s %s)' % (n, box % ("a", n + 1), box % ("b", n + 1))
    with pytest.raises(pieces.KiCadFileError, match="more than"):
        sch.read(texts, "0.kicad_sch")


# ---------------------------------------------------------------------------------------------- libraries
LIBRARY = """(kicad_symbol_lib (version 20241209) (generator "kicad_symbol_editor") (generator_version "9.0") %s
(symbol "GATE" (exclude_from_sim no) (in_bom yes) (on_board yes)
  (property "Reference" "U" (at 0 0 0) %s) (property "Value" "GATE" (at 0 0 0) %s)
  (property private "Note" "for us" (at 0 0 0) %s) (property "ki_locked" "" (at 0 0 0) %s)
  (symbol "GATE_2_1" (unit_name "Power") (pin power_in line (at 0 5 270) (length 2) hide
      (name "VCC" (effects (font (size 1 1)))) (number "14" (effects (font (size 1 1))))))
  (symbol "GATE_1_1" (arc (start 0 -1) (mid 1 0) (end 0 1) (stroke (width 0) (type default)) (fill (type none))))
  (symbol "GATE_1_2" (polyline private (pts (xy 0 0) (xy 1 1)) (stroke (width 0) (type default)) (fill (type none))))
  (symbol "GATE_3_1") (embedded_fonts yes) (embedded_files (file (name "x") (data |QUJD\nREVG|))))
(symbol "GATE2" (extends "GATE") (property "Reference" "U" (at 0 0 0) %s) (property "Value" "GATE2" (at 1 0 0) %s))
(symbol "VCC" (power) (exclude_from_sim no) (in_bom yes) (on_board yes) (property "Value" "VCC" (at 0 0 0) %s))
(news "of tomorrow"))""" % ((device("R"),) + (LOOKS,) * 7)


def test_a_library():
    library = sym.read(LIBRARY, "Mine")
    r, gate, gate2, vcc = library.symbols
    assert (r.id, r.name, gate.id) == ("Mine:R", "R", "Mine:GATE")
    assert (gate.units, gate.bodies, gate.units_locked, gate.unit_names) == (3, 2, True, {"2": "Power"})
    assert gate.pins[0].hidden and gate.pins[0].name_size == MM and gate.unit_extra == {"3_1": []}
    assert vcc.power == "global" and not r.power and gate2.extends == "GATE"
    text = sym.write(library)
    assert kicad_files.missing(sexpr.parse(LIBRARY), sexpr.parse(text)) == []
    assert sym.read(text, "Mine") == library and model.Library.from_dict(library.to_dict()) == library
    assert "|QUJD\n" in text


def test_drawn_as_another():
    library = sym.read(LIBRARY, "Mine")
    gate2 = sym.resolved(library.symbols, library.symbols[2])
    assert (gate2.name, gate2.extends, gate2.units, len(gate2.pins)) == ("GATE2", "", 3, 1)
    assert model.field_value(gate2, "Value") == "GATE2" and model.field_value(gate2, "Note") == "for us"
    library.symbols[1].extends = "GATE2"
    with pytest.raises(pieces.KiCadFileError, match="drawn as itself"):
        sym.resolved(library.symbols, library.symbols[2])
    library.symbols[1].extends = "gone"
    with pytest.raises(pieces.KiCadFileError, match="not in the library"):
        sym.resolved(library.symbols, library.symbols[2])


def test_colours_come_back():
    for a in range(256):
        node = pieces.color("#010203%02x" % a)
        assert pieces.read_color(node) == "#010203%02x" % a
    assert pieces.color("#ff000080")[1:] == ["255", "0", "0", "0.5"] and pieces.color("") == ["color", "0", "0", "0", "0"]


def test_an_arc_that_says_its_centre():
    node = sexpr.parse("(arc (start 0 1) (end 0 -1) (radius (at 0 0) (length 1) (angles 89.9 -89.9)) (stroke (width 0)))")
    assert pieces.read_graphic(node).points == [(0, MM), (MM, 0), (0, -MM)]


def test_wires_and_lines_stand_in_one_row_as_in_kicad():
    lines = "".join('(%s (pts (xy 0 0) (xy 1 1)) (stroke (width 0) (type default)) (uuid "%s"))' % one
                    for one in (("wire", "a"), ("polyline", "b"), ("bus", "c"), ("polyline", "d")))  # fmt: skip
    text = '(kicad_sch (version 20250114) (generator "eeschema") (uuid "t") (paper "A4") (lib_symbols) %s)' % lines
    tree = sexpr.parse(sch.write(sch.read({"t": text}, "t"))["t"])
    assert [node[0] for node in tree[1:] if node[0] in ("wire", "bus", "polyline")] == ["wire", "polyline", "bus", "polyline"]


def test_a_damaged_embedded_file_is_kept():
    text = '(kicad_sch (version 20250114) (uuid "t") (paper "A4") (lib_symbols) (embedded_files (file (data (x) |aa| |bb| |cc|))))'
    made = sch.write(sch.read({"t": text}, "t"))["t"]
    assert "|aa|" in made and "|cc|" in made


def test_a_tables_cells_can_be_drawn():
    cell = '(table_cell "%s" (at %d 2 0) (size 5 3) (margins 1 1 1 1) (span %s) (effects (font (size 1.27 1.27))) (uuid "%s"))'
    text = '(kicad_sch (version 20250114) (uuid "t") (paper "A4") (lib_symbols) (table (column_count 2) (cells %s %s (table_cell))))' % (
        cell % ("a", 1, "2 1", "u1"), cell % ("b", 6, "0 0", "u2"))  # fmt: skip
    sheet = sch.read({"t": text}, "t").top
    (found,) = pieces.table_cells(sheet.graphics[0])
    assert (found.kind, found.text, found.points, found.margins) == ("textbox", "a", [(MM, 2 * MM), (6 * MM, 5 * MM)], [MM] * 4)


@pytest.mark.parametrize("version, hidden, value", [(20230121, "hide", "GND"), (20230221, "hide", "ground"), (20230121, "", "ground")])
def test_an_old_power_symbol_stays_on_its_pins_net(version, hidden, value):
    text = """(kicad_sch (version %d) (uuid "t") (paper "A4") (lib_symbols (symbol "power:GND" (power)
      (property "Reference" "#PWR" (at 0 0 0)) (property "Value" "GND" (at 0 0 0)) (symbol "GND_1_1"
      (pin power_in line (at 0 0 270) (length 0) %s (name "GND") (number "1")))))
      (symbol (lib_id "power:GND") (at 1 1 0) (unit 1) (uuid "a") (property "Value" "ground" (at 0 0 0))))""" % (version, hidden)
    notes = []
    schematic = sch.read({"t": text}, "t", notes=notes)
    assert model.field_value(schematic.top.symbols[0], "Value") == value
    assert ("ground" in "".join(notes)) == (value == "GND")
