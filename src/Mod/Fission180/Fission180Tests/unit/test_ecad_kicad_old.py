# SPDX-License-Identifier: LGPL-2.1-or-later
"""The schematics and symbol libraries of KiCad 5 and older (the texts here are our own)."""

import pytest

from fission180.ecad import files, model, netlist, place
from fission180.ecad.kicad import old, pieces, project, sch

MIL = 25_400
HEAD = """EESchema Schematic File Version 4
EELAYER 30 0
EELAYER END
$Descr A4 11693 8268
encoding utf-8
Sheet 1 2
Title "A \\"lamp\\""
Date "2020-01-02"
Rev "B"
Comp ""
Comment1 "one"
Comment2 ""
$EndDescr
"""


def comp(name, ref, x, y, number, matrix="1    0    0    -1  ", more="", unit=1, value="1k"):
    return """$Comp
L %s %s
U %d 1 %s
P %d %d
%sF 0 "%s" V %d %d 50  0000 L CNN
F 1 "%s" H %d %d 50  0000 C BIB
F 2 "Lib:R_0603" H %d %d 50  0001 C CNN
F 3 "~" H %d %d 50  0001 C CNN
F 4 "say \\"hi\\"" H %d %d 50  0001 C CNN "Note"
\t%d    %d %d
\t%s
$EndComp
""" % ((name, ref, unit, number, x, y, more, ref) + (x + 80, y) + (value, x, y) + (x, y) * 3 + (unit, x, y, matrix))


ROOT = (
    HEAD
    + comp("Device:R", "R1", 1000, 1000, "5A000001")
    + comp("Device:R", "R2", 2000, 1000, "5A000002", "0    -1   -1   0   ")
    + comp("power:+3.3V", "#PWR01", 1000, 850, "5A000003", value="+3.3V")
    + """Wire Wire Line
\t1000 1150 1000 1500
Wire Wire Line
\t1000 1300 1300 1300
Connection ~ 1000 1300
Text Label 1000 1500 3    50   ~ 0
~RST~\\A
Text GLabel 1300 1300 2    50   Output ~ 0
OUT
Text Notes 500 500 0    100  Italic 20
Two\\nlines
Wire Notes Line style solid width 12 rgb(255, 0, 0)
\t100 100 200 100
Wire Bus Line
\t3000 3000 3000 3500
Entry Wire Bus
\t2900 3000 3000 3100
NoConn ~ 1850 1000
$Sheet
S 4000 1000 1500 800
U 5A0000AA
F0 "Power" 50
F1 "pwr.sch" 50
F2 "IN" I L 4000 1200 50
F3 "~EN" O R 5500 1200 50
$EndSheet
Kmarq B 100 200 "a thing of another time"
$EndSCHEMATC
"""
)
INNER = (
    HEAD.replace("Version 4", "Version 2").replace("A4 11693 8268", "User 7874 3937")
    + comp("LM/2", "U1", 1000, 1000, "5A000009", unit=2, more='AR Path="/5A0000AA/5A000009" Ref="U7"  Part="2" \n')
    + """Text HLabel 800 1000 0    50   Input ~ 0
IN
Wire Wire Line
\t800  1000 900 1000
$EndSCHEMATC
"""
)
CACHE = """EESchema-LIBRARY Version 2.4
#encoding utf-8
#
# Device_R
#
DEF Device_R R 0 0 N Y 1 F N
F0 "R" 80 0 50 V V C CNN
F1 "Device_R" 0 0 50 V V C CNN
F2 "" -70 0 50 V I C CNN
F3 "~" 0 0 50 H I C CNN
$FPLIST
 R_*
 Resistor_*
$ENDFPLIST
DRAW
S -40 -100 40 100 0 1 10 N
X ~ 1 0 150 50 D 50 50 1 1 P
X ~ 2 0 -150 50 U 50 50 1 1 P
ENDDRAW
ENDDEF
#
# power_+3.3V
#
DEF power_+3.3V #PWR 0 0 Y Y 1 F P
F0 "#PWR" 0 -150 50 H I C CNN
F1 "power_+3.3V" 0 140 50 H V C CNN
F2 "" 0 0 50 H I C CNN
F3 "" 0 0 50 H I C CNN
ALIAS +3.3V
DRAW
P 2 0 1 0 -30 50 0 100 N
X +3V3 1 0 0 0 U 50 50 1 1 W N
ENDDRAW
ENDDEF
#
# LM/2
#
DEF ~LM/2 U 0 40 Y N 2 L N
F0 "U" 0 100 50 H V C CNN
F1 "LM/2" 0 -100 50 H I C CNN
F2 "" 0 0 50 H I C CNN
F3 "" 0 0 50 H I C CNN
F4 "4 V" 0 0 50 H I C CNN "Supply"
DRAW
A 0 0 50 1799 -1 0 1 0 f -50 0 50 0
C 0 0 20 1 1 5 F
P 3 0 1 0 0 0 10 0 10 10 F
T 900 5 6 50 0 2 1 "a b" Italic 1 L B
T 0 5 6 50 0 2 1 c~d Normal 0 C C
X ~CS~/A 5 -100 0 50 R 40 30 2 1 I CI
X CK 6 -100 0 50 R 40 30 2 2 I NC
X V 8 0 100 50 D 40 30 0 1 W N
ENDDRAW
ENDDEF
#
#End Library
"""


@pytest.fixture
def folder(tmp_path):
    here = tmp_path / "Lamp"
    here.mkdir()
    for name, text in (("Lamp.pro", "version=1\n"), ("Lamp.sch", ROOT), ("pwr.sch", INNER), ("Lamp-cache.lib", CACHE)):
        (here / name).write_text(text, encoding="utf-8")
    return here


def test_what_stands_on_the_sheets(folder):
    design, report = project.open_project(folder)
    schematic = design.schematic
    top, inner = schematic.top, schematic.sheets["pwr.kicad_sch"]
    assert schematic.root == "Lamp.kicad_sch" and top.title.title == 'A "lamp"' and top.title.revision == "B"
    assert top.title.comments == {"1": "one"} and (top.paper, inner.paper) == ("A4", "User 200 100")
    r1, r2, power = top.symbols
    assert (r1.symbol, r1.x, r1.y, r1.angle, r1.mirror) == ("Device:R", 1000 * MIL, 1000 * MIL, 0, "")
    assert (r2.angle, r1.uid) == (90, "00000000-0000-0000-0000-00005a000001")
    fields = {one.name: one for one in r1.fields}
    assert fields["Note"].value == 'say "hi"' and fields["Note"].hidden and fields["Datasheet"].value == ""
    assert (fields["Reference"].angle, fields["Reference"].style.justify) == (90, "left")
    assert fields["Value"].style.italic and fields["Value"].style.bold and fields["Value"].style.vertical == "bottom"
    names = {one.text: (one.kind, one.angle, one.shape, one.style.justify) for one in top.labels}
    assert names == {"~{RST}\\A": ("local", 270, "passive", "right"), "OUT": ("global", 0, "output", "left")}
    assert [(one.kind, one.text) for one in inner.labels] == [("sheet", "IN")] and inner.labels[0].angle == 180
    text, line = top.graphics
    assert text.text == "Two\nlines" and text.style.bold and text.style.italic and text.style.height == 100 * MIL
    assert (line.line, line.width, line.color) == ("solid", 12 * MIL, "#ff0000ff")
    assert [one.bus for one in top.wires] == [False, False, True] and len(top.junctions) == len(top.no_connects) == 1
    assert (top.entries[0].dx, top.entries[0].dy) == (100 * MIL, 100 * MIL)
    box = top.sheets[0]
    assert (box.name, box.file, box.width) == ("Power", "pwr.kicad_sch", 1500 * MIL)
    assert [(pin.text, pin.shape, pin.angle) for pin in box.pins] == [("IN", "input", 180), ("~{EN}", "output", 0)]
    said = report.text()
    assert "KiCad 5 or older" in said and "2 new files" in said and '"Kmarq" (1)' in said and "Lamp.sch" in said


def test_its_nets_and_what_kicad_9_gets(folder, tmp_path):
    design, report = project.open_project(folder)
    pads = netlist.build(design.schematic).pads
    assert pads["R1", "1"] == "+3V3" and "+3.3V" in report.text()  # the hidden pin named the net, not the value
    assert pads["R1", "2"] == "OUT" and ("U7", "5") in pads
    project.save_project(design, tmp_path / "new")
    again, _report = project.open_project(tmp_path / "new")
    assert netlist.build(again.schematic).pads == pads
    # a wire goes on through a junction only until KiCad 5
    ends = [tuple(end) for wire in again.schematic.top.wires for end in wire.points]
    assert ends.count((1000 * MIL, 1300 * MIL)) == 3 and len(design.schematic.top.wires) == 3
    first = (tmp_path / "new/Lamp.kicad_sch").read_text()
    project.save_project(design, tmp_path / "more")
    assert first == (tmp_path / "more/Lamp.kicad_sch").read_text()


def test_every_way_a_symbol_can_lie():
    for mirror in ("", "x", "y"):
        for angle in (0, 90, 180, 270):
            asked = model.SheetSymbol(angle=angle, mirror=mirror)
            a, b, c, d = place.symbol_matrix(asked)[:4]
            got = model.SheetSymbol()
            old._turn(got, [a, c, b, d])
            assert place.symbol_matrix(got)[:4] == (a, b, c, d)
    with pytest.raises(ValueError):
        old._turn(model.SheetSymbol(), [1, 1, 0, 0])


def test_the_library():
    said = old.read_descriptions("EESchema-DOCLIB  Version 2.0\n#\n$CMP LM/2\nD An amplifier\nK opamp dual\nF http://x\n$ENDCMP\n")
    resistor, power, alias, chip = old.read_symbols(CACHE, "Lib", said)
    assert resistor.id == "Lib:Device_R" and resistor.pin_numbers_hidden and not resistor.pin_names_hidden
    assert model.field_value(resistor, "ki_fp_filters") == "R_* Resistor_*"
    assert [(pin.name, pin.y, pin.angle, pin.kind) for pin in resistor.pins][0] == ("", 150 * MIL, 270, "passive")
    assert power.power == "global" and power.pins[0].hidden and (alias.name, alias.extends) == ("+3.3V", power.name)
    assert chip.name == "LM{slash}2" and chip.units == 2 and chip.units_locked and chip.bodies == 2 and chip.pin_names_hidden
    fields = {one.name: one.value for one in chip.fields}
    assert fields["Description"] == "An amplifier" and fields["Datasheet"] == "http://x" and fields["Supply"] == "4 V"
    pins = {pin.number: pin for pin in chip.pins}
    assert (pins["5"].name, pins["5"].shape, pins["5"].unit) == ("~{CS}/A", "inverted_clock", 2)
    assert (pins["6"].shape, pins["6"].hidden, pins["6"].body) == ("clock", True, 2) and pins["8"].shape == "line"
    kinds = {one.kind: one for one in chip.graphics}
    assert kinds["arc"].points[1] == (0, 50 * MIL) or kinds["arc"].points[1][1] > 0
    assert (kinds["arc"].fill, kinds["circle"].fill, kinds["circle"].unit) == ("background", "solid", 1)
    assert [(one.text, one.angle) for one in chip.graphics if one.kind == "text"] == [("a b", 90), ("c d", 0)]


def test_a_library_file_opens(tmp_path):
    (tmp_path / "Own.lib").write_text(CACHE)
    (tmp_path / "Own.dcm").write_text("$CMP Device_R\nD A resistor\n$ENDCMP\n")
    assert files.kind_of(tmp_path / "Own.lib") == "kicad"
    library, _report = project.open_library(tmp_path / "Own.lib")
    assert len(library.symbols) == 4 and model.field_value(library.symbols[0], "Description") == "A resistor"
    (tmp_path / "bad.lib").write_text("EESchema-LIBRARY Version 2.4\nDEF A U 0 1 Y\n")
    with pytest.raises(pieces.KiCadFileError, match="bad.lib, near line 2"):
        project.open_library(tmp_path / "bad.lib")


def test_a_projects_own_old_library_becomes_todays(folder, tmp_path):
    (folder / "own.lib").write_text(CACHE.replace("Device_R", "R"))
    (folder / "sym-lib-table").write_text('(sym_lib_table (lib (name "Device")(type "Legacy")(uri "${KIPRJMOD}/own.lib")(options "")(descr "x")))')
    (folder / "Lamp-cache.lib").unlink()
    design, report = project.open_project(folder)
    assert len(design.library.symbols) == 4 and "power:+3.3V (1)" in report.text()  # (found nowhere, and said so)
    assert netlist.build(design.schematic).pads["R1", "2"] == "OUT"
    made = project.save_project(design, tmp_path / "new").files
    assert "own.kicad_sym" in made
    (row,) = project.read_table((tmp_path / "new/sym-lib-table").read_text())
    assert (row["type"], row["uri"], row["descr"]) == ("KiCad", "${KIPRJMOD}/own.kicad_sym", "x")


def test_a_board_beside_it(folder):
    board = '(kicad_pcb (version %s) (host pcbnew 5.1.5) (layers (0 F.Cu signal) (31 B.Cu signal)) (net 0 "") (net 1 "/~RST~\\\\A"))'
    (folder / "Lamp.kicad_pcb").write_text(board % 20171130)
    design, _report = project.open_project(folder)
    assert "/~{RST}\\A" in design.board.nets
    (folder / "Lamp.kicad_pcb").write_text(board % 4)
    design, report = project.open_project(folder)
    assert "KiCad 4 or older" in report.text() and len(design.schematic.sheets) == 2 and not design.board.footprints


def test_damaged_files_say_where(folder):
    text = ROOT.replace("P 1000 1000", "P 1000 x")
    (folder / "Lamp.sch").write_text(text)
    with pytest.raises(pieces.KiCadFileError, match="Lamp.sch, near line 25"):
        project.open_project(folder)
    (folder / "Lamp.sch").write_text(ROOT[: ROOT.index("$EndSheet")])
    with pytest.raises(pieces.KiCadFileError, match="ends in the middle"):
        project.open_project(folder)
    (folder / "Lamp.sch").write_text(ROOT)
    (folder / "pwr.sch").unlink()
    design, report = project.open_project(folder)
    assert "pwr.sch" in report.text() and len(sch.paths(design.schematic)) == 1


def test_bars_over_names():
    for text, wanted in (("~RST", "~{RST}"), ("A~B~C", "A~{B}C"), ("~~", "~"), ("~{X}", "~{X}"), ("plain", "plain"), ("~", "")):
        assert old.bars(text) == wanted
