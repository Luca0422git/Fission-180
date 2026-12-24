# SPDX-License-Identifier: LGPL-2.1-or-later
"""Gerber, drill, BOM and position files: worked out by hand on a small board, and read back by a reader of a few lines
that knows nothing of the writer. (Against kicad-cli on real boards: tools/fission180/ecad/fab_vs_kicad.py.)"""

import csv
import io
import json
import math
import re
import zipfile

import pytest

from fission180.ecad import bom, cut_in, drawings, drill, fab, gerber, gerber_read, items, positions, stroke_font, textvars
from fission180.ecad.model import (
    BoardFootprint, Graphic, Pad, PadLayer, SheetBox, SheetSymbol, Sheet, Symbol, TextStyle, Track, Via, Zone, new_design,
    set_field,
)  # fmt: skip

MM = 1_000_000
SMD = ["F.Cu", "F.Mask", "F.Paste"]


def board(copper=2):
    design = new_design("Blinker", copper)
    design.board.graphics.append(Graphic("rect", [(0, 0), (30 * MM, 20 * MM)], 100_000, layer="Edge.Cuts"))
    return design


def part(design, reference, x, y, pads, angle=0, value="", **more):
    made = BoardFootprint(name="Pack", library="Lib", x=x * MM, y=y * MM, angle=angle, pads=pads, **more)
    set_field(made, "Reference", reference, layer="F.SilkS", y=-2 * MM)
    set_field(made, "Value", value, layer="F.Fab")
    design.board.footprints.append(made)
    return made


def pad(number="1", shape="rect", w=2.0, h=1.0, **more):
    more.setdefault("layers", list(SMD))
    return Pad(number=number, shape=shape, width=round(w * MM), height=round(h * MM), **more)


# --------------------------------------------------------------------------- a small reader of the files
class Read:
    """What a Gerber file holds: flashes (aperture text, x, y), strokes (width, points), arcs, areas."""

    def __init__(self, text):
        self.apertures, self.macros, self.flashes, self.strokes, self.arcs, self.areas = {}, {}, [], [], [], []
        self.nets = []
        assert text.isascii() and text.endswith("M02*\n")
        for name, body in re.findall(r"%AM([^*]+)\*\n(.*?)%", text, re.S):
            self.macros[name] = [
                [float(n) for n in piece.replace("\n", "").split(",")] for piece in body.split("*") if piece.strip()
            ]
        now, at, mode, inside, net = None, None, "G01", None, None
        for line in re.sub(r"%AM.*?%", "", text, flags=re.S).split("\n"):
            define = re.match(r"%ADD(\d+)(.*)\*%", line)
            if define:
                assert define[1] not in self.apertures
                self.apertures[define[1]] = define[2]
            elif re.match(r"D\d\d+\*", line):
                now = self.apertures[line[1:-1]]
            elif line in ("G01*", "G02*", "G03*"):
                mode = line[:3]
            elif line == "G36*":
                inside = []
            elif line == "G37*":
                assert inside[0] == inside[-1]
                self.areas.append(inside[:-1])
                inside = None
            elif line.startswith("%TO.N,"):
                net = line[6:-2]
            elif line in ("%TD*%", "%TD.N*%"):
                net = None
            where = re.match(r"X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([123])\*", line)
            if not where:
                continue
            to = (int(where[1]), int(where[2]))
            if inside is not None:
                inside.append(to)
            elif where[5] == "3":
                self.flashes.append((now,) + to)
                self.nets.append(net)
            elif where[5] == "1" and mode != "G01":
                self.arcs.append((mode, at, to, (at[0] + int(where[3]), at[1] + int(where[4]))))
            elif where[5] == "1":
                self.strokes.append((float(now.partition(",")[2]), at, to))
            at = to


def layer(design, name, **options):
    return Read(gerber.layer_file(design, name, gerber.Options(**options)))


def area(ring):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) / 2


# ------------------------------------------------------------------------------------------------- Gerber
def test_pads_are_flashes_at_their_place_with_y_up():
    design = board()
    part(design, "D1", 10, 5, [pad("1", x=-MM, net="A"), pad("2", "circle", 1.5, 1.5, x=MM, net="B")], angle=90)
    got = layer(design, "F.Cu")
    # turned a quarter counter-clockwise on the screen: the pad on the left comes below
    assert got.flashes == [("R,1.000000X2.000000", 10 * MM, -6 * MM), ("C,1.500000", 10 * MM, -4 * MM)]
    assert got.nets == ["A", "B"]
    text = gerber.layer_file(design, "F.Cu")
    for line in ("%FSLAX46Y46*%", "%MOMM*%", "%TF.FileFunction,Copper,L1,Top*%", "%TO.P,D1,1*%"):
        assert line in text
    assert layer(design, "B.Cu").flashes == []


@pytest.mark.parametrize("shape", ["rect", "oval", "roundrect"])
def test_turned_pads_are_macros_of_the_right_size(shape):
    design = board()
    part(design, "U1", 0, 0, [pad("1", shape)], angle=30)
    ((name, x, y),) = layer(design, "F.Cu").flashes
    pieces = layer(design, "F.Cu").macros[name]
    c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
    # the farthest reach along the pad's own axes (y up: a turn counter-clockwise)
    reach = {"x": 0.0, "y": 0.0}
    for piece in pieces:
        kind = int(piece[0])
        half = 0 if kind == 4 else piece[2] / 2
        numbers = piece[3:-1] if kind in (4, 20) else piece[3:]
        for px, py in zip(numbers[::2], numbers[1::2]):
            reach["x"] = max(reach["x"], px * c + py * s + half)
            reach["y"] = max(reach["y"], -px * s + py * c + half)
    assert reach["x"] == pytest.approx(1.0, abs=2e-6) and reach["y"] == pytest.approx(0.5, abs=2e-6)


def test_mask_and_paste():
    design = board()
    design.board.mask_margin = 50_000
    own = pad("3", x=5 * MM)
    own.mask_margin = 0
    inner = pad("4", x=9 * MM)
    inner.margins = {"mask": -100_000, "paste": -100_000}
    paste = pad("5", x=13 * MM)
    paste.paste_ratio = -0.1
    part(design, "U1", 0, 0, [pad("1"), pad("2", "circle", 1, 1, x=3 * MM), own, inner, paste])
    mask = layer(design, "F.Mask")
    assert mask.flashes[1][0] == "C,1.100000"  # 0.05 on every side
    assert mask.flashes[2][0] == "R,2.000000X1.000000" and mask.flashes[3][0] == "R,1.800000X0.800000"
    rounded = mask.macros[mask.flashes[0][0]]  # the opening of a square pad has round corners, as if drawn with a pen
    assert sum(1 for piece in rounded if piece[0] == 1 and piece[2] == 0.1) == 4
    put = layer(design, "F.Paste")
    assert put.flashes[3][0] == "R,1.800000X0.800000"
    assert put.flashes[4][0] == "R,1.600000X0.800000"  # a tenth of each size on each side
    assert "FilePolarity,Negative" in gerber.layer_file(design, "F.Mask")


def test_vias_tented_or_not():
    design = board()
    design.board.vias = [Via(MM, MM), Via(3 * MM, MM, tented={"front": False, "back": True})]
    assert [f[0] for f in layer(design, "F.Cu").flashes] == ["C,0.600000"] * 2
    assert layer(design, "F.Mask").flashes == [("C,0.600000", 3 * MM, -MM)]
    assert layer(design, "B.Mask").flashes == []
    assert len(layer(design, "F.Mask", tent_vias=False).flashes) == 2
    design.board.tented = []
    assert len(layer(design, "B.Mask").flashes) == 1


def test_blind_vias_and_inner_layers():
    design = board(4)
    design.board.vias = [Via(MM, MM, layers=["F.Cu", "In1.Cu"], kind="blind"), Via(2 * MM, MM)]
    assert [len(layer(design, name).flashes) for name in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")] == [2, 2, 1, 1]
    names = gerber.files(design)
    assert "Blinker-In1_Cu.g1" in names and "Blinker-In2_Cu.g2" in names
    assert "Copper,L2,Inr" in names["Blinker-In1_Cu.g1"]


def test_arcs_go_the_right_way():
    design = board()
    # over the top from left to right: clockwise, on the screen and in the file
    design.board.tracks = [Track(0, 5 * MM, 10 * MM, 5 * MM, layer="F.Cu", mid=[5 * MM, 0])]
    assert layer(design, "F.Cu").arcs == [("G02", (0, -5 * MM), (10 * MM, -5 * MM), (5 * MM, -5 * MM))]
    design.board.tracks[0].mid = [5 * MM, 10 * MM]
    assert layer(design, "F.Cu").arcs[0][0] == "G03"
    design.board.tracks[0].mid = [4 * MM, 5 * MM]  # not an arc at all: straight
    assert layer(design, "F.Cu").strokes == [(0.2, (0, -5 * MM), (10 * MM, -5 * MM))]


def test_outline_with_round_corners_and_a_circle():
    design = board()
    design.board.graphics[0].radius = 2 * MM
    design.board.graphics.append(Graphic("circle", [(15 * MM, 10 * MM), (18 * MM, 10 * MM)], 100_000, layer="Edge.Cuts"))
    got = layer(design, "Edge.Cuts")
    assert len(got.arcs) == 6 and len(got.strokes) == 4
    for mode, start, end, centre in got.arcs:
        r = 2 * MM if len({abs(start[0] - end[0]), 2 * MM}) == 1 else 3 * MM
        assert mode == ("G02" if r == 2 * MM else "G03") and math.dist(start, centre) == pytest.approx(r, abs=2)
        assert math.dist(end, centre) == pytest.approx(r, abs=2)
    assert gerber.board_size(design) == (30 * MM, 20 * MM)


def test_silkscreen_text_and_lines():
    design = board()
    made = part(design, "R1", 10, 10, [pad()])
    made.graphics = [Graphic("line", [(-MM, 0), (MM, 0)], 120_000, layer="F.SilkS"),
                     Graphic("text", [(0, 3 * MM)], text="${REFERENCE}", layer="F.Fab")]  # fmt: skip
    got = layer(design, "F.SilkS")
    assert (0.12, (9 * MM, -10 * MM), (11 * MM, -10 * MM)) in got.strokes
    letters = [s for s in got.strokes if s[0] != 0.12]
    assert letters and all(-9 * MM < s[1][1] < -7 * MM for s in letters)
    assert "%TO.C,R1*%" in gerber.layer_file(design, "F.SilkS")
    made.fields[0].hidden = True
    assert len(layer(design, "F.SilkS").strokes) == 1
    assert len(layer(design, "F.Fab").strokes) > 10  # the reference stands there


def test_silkscreen_cut_where_the_mask_is_open():
    design = board()
    part(design, "R1", 10, 10, [pad()])
    text = gerber.layer_file(design, "F.SilkS", gerber.Options(subtract_mask=True))
    before, after = text.split("%LPC*%")
    assert "D01*" in before and "D03*" in after and "D01*" not in after


def test_dashed_lines():
    # pen 0.2: 2.2 on, 0.8 off (KiCad's own numbers, read from a file it exported)
    got = gerber.dashes([(0, 0), (5 * MM, 0)], "dash", 200_000)
    assert got == [[(0, 0), (2_200_000, 0)], [(3 * MM, 0), (5 * MM, 0)]]
    assert gerber.dashes([(0, 0), (5, 0)], "", 200_000) == [[(0, 0), (5, 0)]]


def test_areas_with_holes_are_one_contour():
    design = board()
    outer = [(0, 0), (10 * MM, 0), (10 * MM, 10 * MM), (0, 10 * MM)]
    holes = [[(x * MM, 2 * MM), ((x + 1) * MM, 3 * MM), (x * MM, 4 * MM)] for x in (1, 4, 7)]
    zone = Zone(net="GND", layers=["B.Cu"], filled={"B.Cu": [[outer] + holes]})
    design.board.zones = [zone]
    (ring,) = layer(design, "B.Cu").areas
    assert abs(area(ring)) == 100 * MM * MM - 3 * MM * MM
    notes = []
    zone.filled = {}
    gerber.files(design, notes=notes)
    assert any("not filled" in one for one in notes)


def test_cut_in_many_holes_in_holes_shadow():
    """Holes behind each other, at the same height, touching the outline: the area is what it must be, and every edge
    of the contour is an edge of the shape or a level cut that is walked both ways."""
    outer = [(0, 0), (1000, 0), (1000, 1000), (0, 1000)]
    holes = [[(x, y), (x + 40, y), (x + 40, y + 40), (x, y + 40)] for x in range(50, 950, 100) for y in range(50, 950, 90)]
    holes.append([(960, 500), (990, 520), (960, 540)])
    ((ring),) = cut_in.contours([outer] + holes)
    assert abs(area(ring)) == 1_000_000 - 90 * 1600 - 600
    edges = list(zip(ring, ring[1:] + ring[:1]))
    real = {frozenset(e) for r in [outer] + holes for e in zip(r, r[1:] + r[:1])}
    cuts = [e for e in edges if frozenset(e) not in real and not (e[0][0] == e[1][0])]
    for a, b in cuts:
        assert a[1] == b[1]
    assert cut_in.contours([outer]) == [outer] and cut_in.contours([[(0, 0), (1, 1)]]) == []


def test_attributes_are_escaped():
    assert gerber.escaped("A,B*%\\µ") == "A\\u002CB\\u002A\\u0025\\u005C\\u00B5"
    design = board()
    part(design, "R1", 1, 1, [pad(net="A,B")])
    assert "%TO.N,A\\u002CB*%" in gerber.layer_file(design, "F.Cu")
    assert "TO.N" not in gerber.layer_file(design, "F.Cu", gerber.Options(netlist=False))
    old = gerber.layer_file(design, "F.Cu", gerber.Options(x2=False))
    assert "%TO" not in old and "G04 #@! TO.N," in old


def test_job_file_lists_every_file():
    design = board()
    made = gerber.files(design)
    job = json.loads(made["Blinker-job.gbrjob"])
    assert {one["Path"] for one in job["FilesAttributes"]} == set(made) - {"Blinker-job.gbrjob"}
    assert job["GeneralSpecs"]["Size"] == {"X": 30.0, "Y": 20.0} and job["GeneralSpecs"]["LayerNumber"] == 2
    assert "Blinker-F_Cu.gtl" in made and "Blinker-Edge_Cuts.gm1" in made
    assert all(name.endswith((".gbr", ".gbrjob")) for name in gerber.files(design, gerber.Options(protel=False)))


# -------------------------------------------------------------------------------------------------- drill files
def drilled():
    design = board()
    design.board.vias = [Via(5 * MM, 5 * MM), Via(2 * MM, 5 * MM)]
    part(design, "J1", 10, 10, [
        pad("1", "circle", 1.8, 1.8, kind="thru", drill=MM, layers=["*.Cu", "*.Mask"]),
        pad("2", "oval", 3, 2, kind="thru", x=5 * MM, drill=2 * MM, drill_height=MM, layers=["*.Cu", "*.Mask"]),
        pad("", "circle", 3, 3, kind="npth", y=5 * MM, drill=3 * MM, layers=["*.Cu", "*.Mask"]),
    ], angle=90)  # fmt: skip
    return design


def test_excellon():
    made = drill.files(drilled(), drill.Options(date="2026-12-24T00:00:00+00:00"))
    assert set(made) == {"Blinker-PTH.drl", "Blinker-NPTH.drl"}
    body = made["Blinker-PTH.drl"].split("%\n")[1].split("\n")
    # turned a quarter: the second pad is 5 mm above the first, its slot stands upright
    assert body == ["G90", "G05", "T1", "X2.0Y-5.0", "X5.0Y-5.0", "T2", "X10.0Y-10.0", "X10.0Y-5.5G85X10.0Y-4.5", "G05",
                    "M30", ""] or body[7] == "X10.0Y-4.5G85X10.0Y-5.5"  # fmt: skip
    assert "T1C0.300" in made["Blinker-PTH.drl"] and "METRIC" in made["Blinker-PTH.drl"]
    assert "T1C3.000" in made["Blinker-NPTH.drl"] and "X15.0Y-10.0" in made["Blinker-NPTH.drl"]


def test_drill_choices():
    design = drilled()
    merged = drill.files(design, drill.Options(merge=True, unit="inch", slots="route"))
    text = merged["Blinker.drl"]
    assert "INCH" in text and "M15" in text and "G85" not in text and "MixedPlating,1,2" in text
    assert "X0.07874Y-0.19685" in text
    design.board.origin = [5 * MM, 5 * MM]
    assert "\nX0.0Y0.0\n" in drill.files(design, drill.Options(origin="drill"))["Blinker-PTH.drl"]
    x2 = Read(drill.files(design, drill.Options(format="gerber"))["Blinker-PTH-drl.gbr"])
    assert len(x2.flashes) == 3 and x2.strokes[0][0] == 1.0
    assert "Drillmap" in drill.files(design, drill.Options(map="gerber"))["Blinker-drl_map.gbr"]


def test_blind_holes_have_files_of_their_own():
    design = board(4)
    design.board.vias = [Via(MM, MM, layers=["F.Cu", "In1.Cu"], kind="blind"), Via(2 * MM, MM),
                         Via(MM, MM, layers=["In2.Cu", "In1.Cu"], kind="buried")]  # fmt: skip
    made = drill.files(design)
    assert set(made) == {"Blinker-PTH.drl", "Blinker-NPTH.drl", "Blinker-L1-L2.drl", "Blinker-L2-L3.drl"}
    assert "Plated,1,2,Blind" in made["Blinker-L1-L2.drl"] and "Plated,2,3,Buried" in made["Blinker-L2-L3.drl"]
    notes = []
    design.board.vias[0].drill = 0
    drill.files(design, notes=notes)
    assert len(notes) == 1 and "no drill size" in notes[0]


# -------------------------------------------------------------------------------------- the list of parts
def schematic():
    design = board()
    sheet = design.schematic.top
    design.schematic.symbols = {"Device:R": Symbol("R", "Device"), "power:GND": Symbol("GND", "power", power="global")}

    def add(where, reference, value, symbol="Device:R", footprint="R:R_0603", **more):
        one = SheetSymbol(symbol=symbol, **more)
        for name, text in (("Reference", reference), ("Value", value), ("Footprint", footprint)):
            set_field(one, name, text)
        where.symbols.append(one)
        return one

    add(sheet, "R10", "10k")
    add(sheet, "R2", "10k")
    add(sheet, "R3", "4k7")
    add(sheet, "R4", "10k", fitted=False)
    add(sheet, "TP1", "test", in_bom=False)
    add(sheet, "#PWR1", "GND", "power:GND")
    set_field(add(sheet, "U1", "op amp"), "MPN", "=cmd|' /C calc'!A0")
    set_field(add(sheet, "U1", "op amp", unit=2), "Datasheet", 'a "b", c')
    return design, add


def test_bom_groups_equal_parts():
    design, _add = schematic()
    got = [(row.references, row.quantity, row.fitted) for row in bom.rows(design)]
    assert got == [(["R2", "R10"], 2, True), (["R3"], 1, True), (["R4"], 1, False), (["U1"], 1, True)]
    lines = list(csv.reader(io.StringIO(bom.text(design))))
    assert lines[0][:4] == ["Reference", "Qty", "Value", "Footprint"] and lines[1][:3] == ["R2,R10", "2", "10k"]
    assert lines[3][-1] == "DNP" and lines[4][6] == "'=cmd|' /C calc'!A0" and lines[4][7] == 'a "b", c'
    house = list(csv.reader(io.StringIO(bom.text(design, bom.Options(preset="jlcpcb")))))
    assert house[0] == ["Comment", "Designator", "Footprint", "JLCPCB Part #"]
    assert [line[1] for line in house[1:]] == ["R2,R10", "R3", "U1"] and house[1][2] == "R_0603"
    assert len(bom.rows(design, bom.Options(group=(), excluded=True))) == 6
    assert "R2,R10" in bom.text(design, bom.Options(format="text"))


def test_parts_with_other_order_numbers_have_lines_of_their_own():
    """(1 uF for 6 V and 1 uF for 50 V: "C1; C2" in one cell is a guess for the factory.)"""
    design, add = schematic()
    design.schematic.top.symbols = []
    for number, code in enumerate(("C15849", "C15849", "C28323", ""), 1):
        set_field(add(design.schematic.top, "C%d" % number, "1u"), "LCSC", code)
    house = bom.table(design, bom.Options(preset="jlcpcb"))[1:]
    assert [(line[1], line[3]) for line in house] == [("C1,C2", "C15849"), ("C3", "C28323"), ("C4", "")]
    assert len(bom.rows(design, bom.Options(preset="kicad"))) == 1  # (no such column there)
    set_field(design.schematic.top.symbols[2], "LCSC", "C15849")
    assert [line[1] for line in bom.table(design, bom.Options(preset="jlcpcb"))[1:]] == ["C1,C2,C3,C4"]


def test_bom_does_not_mind_a_blank_after_a_value():
    design, add = schematic()
    add(design.schematic.top, "R11", "10k ")
    assert [row.references for row in bom.rows(design)][0] == ["R2", "R10", "R11"]


def test_bom_of_a_sheet_used_twice():
    design, add = schematic()
    top = design.schematic.top
    top.symbols = []
    inner = design.schematic.sheets["inner.kicad_sch"] = Sheet()
    boxes = [SheetBox("A", "inner.kicad_sch"), SheetBox("B", "inner.kicad_sch", fitted=False)]
    top.sheets = boxes
    one = add(inner, "R1", "1k")
    one.instances = {"/%s/%s" % (top.uid, boxes[0].uid): ["R1", 1], "/%s/%s" % (top.uid, boxes[1].uid): ["R2", 1]}
    assert [(row.references, row.fitted) for row in bom.rows(design)] == [(["R1"], True), (["R2"], False)]


def test_bom_from_the_board_alone():
    design = board()
    part(design, "R1", 1, 1, [pad()], value="1k")
    assert [(row.references, row.get("Value"), row.get("Footprint")) for row in bom.rows(design)] == [(["R1"], "1k", "Lib:Pack")]


def test_ranges_and_safe_cells():
    assert bom.ranges(["R1", "R2", "R3", "R5", "R6", "C1"]) == "R1-R3,R5,R6,C1"
    assert [bom.safe_cell(t) for t in ("-5", "+3V3", "-12 V", "=1+1", "@x", "+SUM(A1)", "", "-1+cmd|'/C'!A0")] == [
        "-5", "+3V3", "-12 V", "'=1+1", "'@x", "'+SUM(A1)", "", "'-1+cmd|'/C'!A0"]  # fmt: skip


def test_a_line_end_at_the_end_of_a_text_moves_nothing():
    style = TextStyle(height=MM, width=MM)
    assert stroke_font.strokes("HH\n", style) == stroke_font.strokes("HH", style)
    assert stroke_font.strokes("HH\n\n", style) != stroke_font.strokes("HH", style)


def test_the_minimum_web_between_openings_of_every_direction():
    design = board()
    design.board.mask_min_width = MM // 4
    for name, x, y, w, h in (("R1", 5, 5, 1.0, 0.3), ("R2", 5, 5.5, 1.0, 0.3), ("R3", 15, 5, 0.3, 1.0), ("R4", 15.5, 5, 0.3, 1.0)):
        part(design, name, x, y, [pad(shape="roundrect", w=w, h=h, corner=0.25)])
    ops = gerber.Layers(design).ops("F.Mask")
    assert sum(1 for op in ops if op.kind == "area") == 2  # one bridge for each pair


def test_a_check_that_was_stopped_is_told():
    design = board()
    part(design, "R1", 5, 5, [pad(net="A")])
    _made, report = fab.make_all(design, cancel=lambda: True)
    assert report.check_stopped and any("stopped before its end" in one for one in report.notes)
    assert not fab.make_all(design)[1].check_stopped


def test_the_smallest_gap_is_far_or_near():
    for x, gap in ((7.1, 0.1), (9, 2)):
        design = board()
        part(design, "R1", 5, 5, [pad(net="A")])
        part(design, "R2", x, 5, [pad(net="B")])
        found = fab.smallest_gap(design)
        assert found[0] == round(gap * MM) and abs(found[2][0] - (6 + gap / 2) * MM) < 2


def test_a_field_dnp_counts_as_not_fitted():
    design = board()
    for name, field in (("R1", "DNP"), ("R2", "0"), ("R3", "")):
        set_field(part(design, name, 5, 5, [pad()], value="1k"), "DNP", field)
    assert [(row.references, row.fitted) for row in bom.rows(design)] == [(["R1"], False), (["R2", "R3"], True)]
    assert "R1" not in positions.text(design, positions.Options(preset="jlcpcb"))
    _made, report = fab.make_all(design, fab.Options(check=False))
    assert [one for one in report.notes if "not fitted" in one and one.endswith(": R1.")]


def test_positions():
    design = board()
    part(design, "R2", 10, 5, [pad()], angle=270, value="1k")
    part(design, "R1", 3, 4, [pad()], angle=180, side="back", fitted=False)
    part(design, "H1", 3, 4, [pad()], in_positions=False)
    part(design, "J1", 1, 1, [pad(kind="thru", drill=MM)], kind="through_hole")
    got = list(csv.reader(io.StringIO(positions.text(design))))
    assert got == [["Ref", "Val", "Package", "PosX", "PosY", "Rot", "Side"],
                   ["J1", "", "Pack", "1.000000", "-1.000000", "0.000000", "top"],
                   ["R1", "", "Pack", "3.000000", "-4.000000", "180.000000", "bottom"],
                   ["R2", "1k", "Pack", "10.000000", "-5.000000", "-90.000000", "top"]]  # fmt: skip
    house = positions.text(design, positions.Options(preset="jlcpcb", smd_only=True)).split("\r\n")
    assert house[:2] == ["Designator,Mid X,Mid Y,Layer,Rotation", "R2,10.0000mm,-5.0000mm,Top,-90.0000"]
    design.board.origin = [0, 20 * MM]
    row = positions.rows(design, positions.Options(origin="drill", negate_x=True, side="back"))[0]
    assert (row.x, row.y) == (-3 * MM, 16 * MM)
    assert set(positions.files(design, positions.Options(side="split"))) == {"Blinker-top-pos.csv", "Blinker-bottom-pos.csv"}
    assert "## End" in positions.text(design, positions.Options(format="text", unit="inch"))


# ------------------------------------------------------------------------------------------------- all of it
def test_write_all(tmp_path):
    design = drilled()
    design.board.tracks = [Track(MM, MM, 5 * MM, MM, 180_000)]
    before = design.to_dict()
    report = fab.write_all(design, str(tmp_path / "out"), fab.Options(house="jlcpcb"))
    assert design.to_dict() == before
    assert sorted(report.files) == sorted(p.name for p in (tmp_path / "out").iterdir())
    with zipfile.ZipFile(tmp_path / "out" / report.zip) as pack:
        names = pack.namelist()
        assert pack.testzip() is None
    assert "Blinker-F_Cu.gtl" in names and "Blinker-PTH.drl" in names and not [n for n in names if n.endswith(".csv")]
    facts = dict(report.summary)
    assert facts["Size"] == "30 mm x 20 mm" and facts["Narrowest track"] == "0.18 mm" and facts["Copper layers"] == "2"
    assert facts["Holes"] == "5 (4 plated, 1 not plated, 1 of them slots)"
    assert "30 mm x 20 mm" in report.text()


def test_an_export_that_fails_leaves_the_one_before(tmp_path, monkeypatch):
    """Old and new files mixed in one folder would be made as a wrong board."""
    from fission180.ecad import together

    design = board()
    fab.write_all(design, str(tmp_path))
    before = {one.name: one.read_bytes() for one in tmp_path.iterdir()}
    design.board.graphics[0].points[1] = (50 * MM, 20 * MM)
    replace, count = together.os.replace, []

    def full(src, dst):
        count.append(dst)
        if len(count) == 6:
            raise PermissionError(13, "held by another program", dst)
        replace(src, dst)

    monkeypatch.setattr(together.os, "replace", full)
    with pytest.raises(OSError):
        fab.write_all(design, str(tmp_path))
    assert {one.name: one.read_bytes() for one in tmp_path.iterdir()} == before
    monkeypatch.undo()
    fab.write_all(design, str(tmp_path))
    after = {one.name: one.read_bytes() for one in tmp_path.iterdir()}
    assert set(after) == set(before) and after != before


def test_what_is_wrong_is_said(tmp_path):
    design = new_design("x")
    report = fab.write_all(design, str(tmp_path))
    assert any("no outline" in one for one in report.problems)
    with pytest.raises(ValueError, match="no such board house"):
        fab.make_all(design, fab.Options(house="nobody"))


def test_the_check_before_the_files():
    design = board()
    for n, x in enumerate((5, 7.05, 20)):
        part(design, "R%d" % n, x, 5, [pad(net="A" if n != 1 else "B")])
    zone = Zone(net="A", layers=["B.Cu"], outline=[[[(MM, MM), (29 * MM, MM), (29 * MM, 19 * MM), (MM, 19 * MM)]]],
                islands="keep")
    design.board.zones.append(zone)
    made, report = fab.make_all(design)
    assert report.open_connections == 1 and report.rule_errors >= 1
    assert "1 connection is" in report.problems[0] and "0.05 mm apart" in report.problems[-1]
    assert dict(report.summary)["Smallest gap"] == "0.05 mm"
    assert not zone.filled and "G36*" in made["Blinker-B_Cu.gbl"]  # (filled for the files only)
    assert any("filled anew" in one for one in report.notes)


def test_text_variables():
    design = board()
    design.board.title.title = "Lamp"
    one = part(design, "R1", 1, 1, [pad()], value="1k")
    assert textvars.expand("${TITLE} ${VALUE} ${NOPE} ${R1:Value}", design, one) == "Lamp 1k ${NOPE} 1k"



# ------------------------------------------------------------------- what is made of several strokes; mask and paste
def test_openings_without_copper_are_as_drawn():
    design = board()
    design.board.mask_margin, design.board.paste_margin, design.board.paste_ratio = -100_000, -50_000, -0.1
    part(design, "U1", 5, 5, [pad(layers=["F.Mask", "F.Paste"], mask_margin=200_000)])
    part(design, "U2", 15, 5, [pad()])
    assert [f[0] for f in layer(design, "F.Mask").flashes] == ["R,2.000000X1.000000", "R,1.800000X0.800000"]
    assert [f[0] for f in layer(design, "F.Paste").flashes] == ["R,2.000000X1.000000", "R,1.500000X0.700000"]


def test_text_box_breaks_lines_and_draws_its_border():
    style = TextStyle(height=MM, width=MM, justify="left", vertical="top")
    text = drawings.box_lines("HHH HHH HHH\nH", style, 8 * MM)
    assert text == "HHH HHH\nHHH\nH"
    assert drawings.box_lines("HHHHHHHHHHHHHH H", style, 3 * MM) == "HHHHHHHHHHHHHH\nH"  # (a long word stands out)
    # KiCad: 3/4 of the letters without margins of its own, else the margin less half the border
    assert drawings.text_box("H", style, [(0, 0), (10 * MM, 10 * MM)])[1:] == (750_000, 750_000)
    assert drawings.text_box("H", style, [(0, 0), (10 * MM, 10 * MM)], 0, [MM] * 4, 200_000)[1:] == (900_000, 900_000)
    design = board()
    box = Graphic("textbox", [(MM, MM), (9 * MM, 5 * MM)], 100_000, layer="F.SilkS", text="H", style=style)
    design.board.graphics.append(box)
    assert len(layer(design, "F.SilkS").strokes) == 4 + 3
    box.border = False
    assert len(layer(design, "F.SilkS").strokes) == 3


DIMENSION = """(dimension (type aligned) (layer "Dwgs.User") (pts (xy 10 50) (xy 30 50)) (height -5)
 (gr_text "HHH" (at 20 %s 0) (layer "Dwgs.User") (effects (font (size 1 1) (thickness 0.15))))
 (format (units 2) (units_format 0) (precision 4))
 (style (thickness 0.2) (arrow_length 1.27) (text_position_mode 2) (extension_height 0.58642) (extension_offset 0.5)))"""


def test_a_dimension_of_kicad_5_is_drawn_from_its_lines():
    pieces = [("feature1", 30, 50, 30, 44), ("feature2", 10, 50, 10, 44), ("crossbar", 10, 45, 30, 45),
              ("arrow1a", 30, 45, 29, 46), ("arrow1b", 30, 45, 29, 44), ("arrow2a", 10, 45, 11, 46)]  # fmt: skip
    text = '(dimension 20 (width 0.15) (layer Cmts.User) (gr_text "20 mm" (at 20 43 -90) (layer Cmts.User) (effects (font (size 1 1)))) %s)'
    drawn = drawings.dimension(text % " ".join("(%s (pts (xy %d %d) (xy %d %d)))" % one for one in pieces))
    assert drawn.lines == [(150_000, [(a * MM, b * MM), (c * MM, d * MM)]) for _, a, b, c, d in pieces]
    assert drawn.layer == "Cmts.User" and drawn.texts[0][0] == "20 mm" and drawn.texts[0][2:] == (20 * MM, 43 * MM, -90)


def test_a_dimension_is_drawn_and_its_line_leaves_room_for_the_text():
    drawn = drawings.dimension(DIMENSION % "43")
    lines = [points for _, points in drawn.lines]
    # the numbers are those of kicad-cli's file
    assert lines[:3] == [
        [(10 * MM, 49_500_000), (10 * MM, 44_413_580)], [(30 * MM, 49_500_000), (30 * MM, 44_413_580)],
        [(10 * MM, 45 * MM), (30 * MM, 45 * MM)],
    ]  # fmt: skip
    assert [abs(a - b) <= 2 for a, b in zip(lines[3][1], (11_126_504, 45_586_421))] == [True, True]
    cut = [points for _, points in drawings.dimension(DIMENSION % "45").lines][2:4]
    assert cut == [[(10 * MM, 45 * MM), (17_803_572, 45 * MM)], [(22_196_429, 45 * MM), (30 * MM, 45 * MM)]]
    design = board()
    design.board.graphics.append(Graphic("other", layer="Dwgs.User", text="dimension", extra=[DIMENSION % "43"]))
    design.board.graphics.append(Graphic("other", layer="Dwgs.User", text="barcode", extra=["(barcode)"]))
    layers = gerber.Layers(design)
    assert len(layers.ops("Dwgs.User")) == 7 + 9
    assert "barcode" in " ".join(layers.notes)


def test_letters_that_the_font_does_not_have_are_told():
    design = board()
    design.board.graphics.append(
        Graphic("text", [(5 * MM, 5 * MM)], layer="F.SilkS", text="Фреза", style=TextStyle(height=MM))
    )
    notes = []
    gerber.files(design, notes=notes)
    assert notes == []
    design.board.graphics[-1].text = "漢 5 字"
    gerber.files(design, notes=notes)
    assert len(notes) == 1 and "字漢" in notes[0] and "F.SilkS" in notes[0]


def test_text_cut_out_of_a_box():
    design = board()
    text = Graphic("text", [(5 * MM, 5 * MM)], layer="F.SilkS", text="H", style=TextStyle(), knockout=True)
    design.board.graphics.append(text)
    (op,) = gerber.Layers(design).ops("F.SilkS")
    covered = sum(cut_area(ring) for ring in op.rings)
    solid = abs(cut_area(drawings.knockout_box("H", text.style, 5 * MM, 5 * MM)))
    assert op.kind == "area" and 0.5 * solid < abs(covered) < 0.85 * solid


def cut_area(ring):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) / 2


def test_dashes_run_on_round_an_arc():
    straight = gerber.dashes([(0, 0), (10 * MM, 0), (10 * MM, 10 * MM)], "dash", 200_000)
    assert straight[0] == [(0, 0), (2_200_000, 0)] and [(10 * MM, 0), (10 * MM, 2_200_000)] in straight
    fine = [(n * 100_000, 0) for n in range(101)]
    assert [(p[0], p[-1]) for p in gerber.dashes(fine, "dash", 200_000, True)][:2] == [
        ((0, 0), (2_200_000, 0)), ((3 * MM, 0), (5_200_000, 0)),
    ]  # fmt: skip


def test_custom_pad_shrinks_as_a_whole():
    made = pad(shape="custom", w=1, h=1, anchor="rect")
    made.primitives = [Graphic("poly", [(0, -500_000), (2 * MM, -500_000), (2 * MM, 500_000), (0, 500_000)], 0, fill="solid")]
    (ring,) = [shape[0] for shape in gerber.pad_shapes(made, -100_000, -100_000)]
    assert abs(abs(cut_area(ring)) - 2.3 * 0.8 * MM * MM) < 0.01 * MM * MM


def test_narrow_bridges_of_the_mask_are_taken_away():
    design = board()
    design.board.mask_min_width = 100_000
    for number, gap in enumerate((50_000, 100_000)):  # (less than the minimum; just enough)
        x = 5 + 10 * number
        part(design, "A%d" % number, x, 5, [pad()])
        part(design, "B%d" % number, x + 2 + gap / MM, 5, [pad()])
    layers = gerber.Layers(design)
    ops = layers.ops("F.Mask")
    assert [op.kind for op in ops] == ["flash"] * 4 + ["area"]
    xs = [p[0] for ring in ops[4].rings for p in ring]
    ys = [p[1] for ring in ops[4].rings for p in ring]
    assert 5_998_000 <= min(xs) <= 6 * MM and 6_050_000 <= max(xs) <= 6_052_000
    assert abs(min(ys) - 4_500_000) < 2 and abs(max(ys) - 5_500_000) < 2
    design.board.mask_min_width = 0
    assert len(gerber.Layers(design).ops("F.Mask")) == 4


def test_pads_and_vias_that_differ_by_layer():
    design = board(4)
    round_, long = PadLayer("Inner", "circle", MM, MM), PadLayer("B.Cu", "oval", 3 * MM, MM)
    thru = pad(layers=["*.Cu", "*.Mask"], kind="thru", drill=600_000, stack_mode="front_inner_back", stack=[round_, long])
    part(design, "J1", 5, 5, [thru])
    small = PadLayer("Inner", width=500_000, height=500_000)
    design.board.vias = [Via(MM, MM, size=900_000, stack_mode="front_inner_back", stack=[small])]
    seen = {name: [f[0] for f in layer(design, name).flashes] for name in ("F.Cu", "In1.Cu", "B.Cu", "B.Mask")}
    assert seen == {
        "F.Cu": ["R,2.000000X1.000000", "C,0.900000"], "In1.Cu": ["C,1.000000", "C,0.500000"],
        "B.Cu": ["O,3.000000X1.000000", "C,0.900000"], "B.Mask": ["O,3.000000X1.000000"],
    }  # fmt: skip


def test_hatched_areas_have_kicads_lines():
    square = [(0, 0), (4 * MM, 0), (4 * MM, 4 * MM), (0, 4 * MM)]
    lines = gerber.hatched(square, "hatch", 100_000, {})
    assert sorted(sum(op.points[0]) for op in lines) == [n * MM for n in range(1, 9)][:7]
    bars = gerber.hatched(square, "cross_hatch", 100_000, {})
    assert {op.kind for op in bars} == {"area"}
    design = board()
    design.board.graphics.append(Graphic("rect", [(0, 0), (4 * MM, 4 * MM)], 100_000, fill="hatch", layer="Dwgs.User"))
    assert len(layer(design, "Dwgs.User").strokes) >= 7 + 1


TABLE = """(table (column_count 2) (uuid "t") (locked no) %s
 (border (external yes) (header yes) (stroke (width 0.3) (type solid)))
 (separators (rows yes) (cols yes) (stroke (width 0.1) (type %s)))
 (column_widths 10 20) (row_heights 3 4 5)
 (cells %s))"""


def table_cells(form, spans=None, texts=("A", "", "", "", "", "F")):
    found = []
    for number, text in enumerate(texts):
        row, column = divmod(number, 2)
        x, wide, y, high = (0, 10)[column], (10, 20)[column], (0, 3, 7)[row], (3, 4, 5)[row]
        where = (x, y, wide, high) if form.startswith("(at") else (x, y, x + wide, y + high)
        found.append('(table_cell "%s" %s (margins 1 1 1 1) (span %s) (effects (font (size 1 1) (thickness 0.1)) (justify left top)))'
                     % (text, form % where, (spans or {}).get(number, "1 1")))
    return " ".join(found)


def test_a_table_is_drawn():
    for form in ("(at %d %d 0) (size %d %d)", "(start %d %d) (end %d %d)"):  # (of a sheet; of a board)
        made = drawings.table(TABLE % ('(layer "F.SilkS")', "solid", table_cells(form)))
        thick = [points for width, points in made.lines if width == 300_000]
        thin = [points for width, points in made.lines if width == 100_000]
        assert thick[0] == [(10 * MM, 3 * MM), (0, 3 * MM)] and thick[1] == [(30 * MM, 3 * MM), (10 * MM, 3 * MM)]  # (the header)
        assert thick[2] == [(0, 0), (30 * MM, 0), (30 * MM, 12 * MM), (0, 12 * MM), (0, 0)]
        assert len(thin) == 5 and [(10 * MM, 7 * MM), (0, 7 * MM)] in thin and [(10 * MM, 7 * MM), (10 * MM, 12 * MM)] in thin
        assert [(text, x, y) for text, _style, x, y, _angle in made.texts] == [("A", MM, MM), ("F", 11 * MM, 8 * MM)]


def test_a_table_without_a_header_line_has_a_plain_line_there():
    text = TABLE % ('(layer "F.SilkS")', "solid", table_cells("(start %d %d) (end %d %d)"))
    made = drawings.table(text.replace("(header yes)", "(header no)"))
    assert (100_000, [(10 * MM, 3 * MM), (0, 3 * MM)]) in made.lines  # (as kicad-cli draws it)


def test_a_cell_that_covers_its_neighbour_has_no_line_through_it():
    cells = table_cells("(start %d %d) (end %d %d)", {0: "2 1", 1: "0 0"}, ("A", "covered", "", "", "", ""))
    made = drawings.table(TABLE % ('(layer "F.SilkS")', "dash", cells))
    assert [text for text, *_ in made.texts] == ["A"]
    assert not [points for _, points, _ in made.dashed if points[0] == (10 * MM, 0)] and len(made.dashed) == 4


def test_a_table_and_a_dimension_on_copper_are_in_the_gerber_file_and_in_the_rule_check():
    design = board()
    text = TABLE % ('(layer "F.Cu")', "solid", table_cells("(start %d %d) (end %d %d)"))
    design.board.graphics.append(Graphic("other", layer="F.Cu", text="table", extra=[text], uid="t"))
    layers = gerber.Layers(design)
    ops = [op for op in layers.ops("F.Cu") if op.owner == "t"]
    assert len([op for op in ops if op.width in (100_000, 300_000)]) >= 8 and not layers.notes
    found = [one for one in items.copper(design.board, "F.Cu") if one.uid == "t"]
    assert found and {one.kind for one in found} == {"graphic"}
    assert not items.on(design.board, "B.Cu")
    design.board.graphics[-1].layer = "F.SilkS"  # (printed: it may run over a pad)
    assert [one for one in items.on(design.board, "F.SilkS") if one.uid == "t"]


def test_a_damaged_drawing_is_told_and_stops_nothing():
    from fission180.ecad.kicad import kept

    design = board()
    design.board.graphics.append(Graphic("other", layer="F.SilkS", text="table", extra=["(table (column_count x) (cells (table_cell)))"]))
    layers = gerber.Layers(design)
    assert layers.ops("F.SilkS") == [] and "table on F.SilkS" in layers.notes[0]
    assert "1 dimension, table or mark that cannot be read" in kept.notes(design)[0]


def test_a_text_that_would_stand_on_its_head_keeps_the_side_it_hangs_on():
    """Measured with KiCad 9 and 10: only the letters turn; "left" still means that they stand to the right of the place."""
    for turned, own in ((180, 0), (0, 180), (90, 90)):  # on the board they all stand at 180 degrees
        design = board()
        made = part(design, "R12", 15, 10, [], angle=turned)
        name = next(one for one in made.fields if one.name == "Reference")
        name.x = name.y = 0
        name.angle, name.upright = own, True
        name.style = TextStyle(height=MM, width=MM, thickness=150_000, justify="left", vertical="top")
        x1, y1, x2, y2 = gerber_read.read(gerber.layer_file(design, "F.SilkS")).bounds()
        assert 14.9 * MM < x1 and x2 > 17 * MM and -9.9 * MM > y2 and -11.5 * MM < y1 < -10.8 * MM, (turned, x1, y1, x2, y2)
        boxes = [one.bounds for one in items.of_footprint(made, design.board, ["F.Cu", "B.Cu"]) if one.layer == "F.SilkS"]
        assert min(one[0] for one in boxes) > 14.9 * MM and min(one[1] for one in boxes) > 9.9 * MM  # (for the checks too)


@pytest.mark.parametrize("other, step, kept", [
    ("via", 0.75, True), ("via", 0.8, False), ("via", 0.81, False), ("pad", 0.75, True), ("full pad", 0.75, True), ("other net", 0.75, False),
])  # fmt: skip
def test_unused_rings_stay_where_vias_touch(other, step, kept):
    """Measured with KiCad 10 (vme-wren has such rows of vias): the files and the checks see the same rings."""
    design = board(4)
    via = lambda x, net="A": Via(x=round(x * MM), y=10 * MM, size=800_000, drill=400_000, net=net, unused_layers="keep_ends", uid="v%g" % x)  # noqa: E731
    design.board.vias.append(via(10))
    if other in ("via", "other net"):
        design.board.vias.append(via(10 + step, "A" if other == "via" else "B"))
    else:
        hole = pad("1", "circle", 0.8, 0.8, kind="pth", drill=400_000, net="A", layers=["*.Cu", "*.Mask"])
        hole.unused_layers = "" if other == "full pad" else "keep_ends"
        part(design, "J1", 10 + step, 10, [hole])
    layer = gerber_read.read(gerber.layer_file(design, "In1.Cu"))
    rings = {round(one.x / MM, 2) for one in layer.items if hasattr(one, "aperture")}
    assert (10.0 in rings) is kept
    inner = [one for one in items.Items(design.board).near("In1.Cu", (0, 0, 30 * MM, 20 * MM)) if one.uid == "v10"]
    assert bool(inner) is kept


def test_two_pads_that_both_drop_their_rings_do_not_keep_each_other():
    design = board(4)
    for number, x in enumerate((10, 10.5)):
        part(design, "J%d" % number, x, 10, [pad("1", "circle", 0.8, 0.8, kind="pth", drill=400_000, net="A", layers=["*.Cu"],
                                                 unused_layers="keep_ends")])
    assert not gerber_read.read(gerber.layer_file(design, "In1.Cu")).items
