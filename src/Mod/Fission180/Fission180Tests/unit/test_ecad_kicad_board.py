# SPDX-License-Identifier: LGPL-2.1-or-later
"""KiCad's board, footprint and project files (fission180/ecad/kicad/pcb.py, mod.py, pro.py), without KiCad.

That KiCad itself sees the same board afterwards is checked by tools/fission180/ecad/board_through.py."""

import json
import re

import pytest

from fission180.ecad import model
from fission180.ecad.kicad import mod, pcb, pro, sexpr
from fission180.ecad.units import nm

LAYERS = """(layers (0 "F.Cu" signal) (4 "In1.Cu" power "GND") (6 "In2.Cu" signal) (2 "B.Cu" signal)
 (1 "F.Mask" user) (3 "B.Mask" user) (5 "F.SilkS" user "F.Silkscreen") (7 "B.SilkS" user) (25 "Edge.Cuts" user)
 (31 "F.CrtYd" user) (35 "F.Fab" user))"""


def board_file(inside, version=20241229, layers=LAYERS, nets='(net 0 "") (net 1 "GND") (net 2 "/A B")'):
    return '(kicad_pcb (version %d) (generator "pcbnew") (general (thickness 1.2)) (paper "A4") %s (setup) %s %s)' % (
        version, layers, nets, inside,
    )


FOOTPRINT = """(footprint "Lib:R_0402" (layer "F.Cu") (uuid "f0000000-0000-4000-8000-000000000001") (at 10 20 90)
 (descr "a \\"small\\" part") (tags "resistor")
 (property "Reference" "R1" (at 0 -1.5 90) (layer "F.SilkS") (uuid "f0000000-0000-4000-8000-000000000002")
  (effects (font (size 1 0.8) (thickness 0.15) (bold yes)) (justify left mirror)))
 (property "Value" "10k" (at 0 1.5 180) (unlocked yes) (layer "F.Fab" knockout) (hide yes) (effects (font (size 1 1))))
 (property "ki_fp_filters" "R_*")
 (path "/aaaa/bbbb") (sheetname "/Power/") (sheetfile "power.kicad_sch")
 (attr smd exclude_from_bom dnp allow_soldermask_bridges)
 (fp_line (start -1 0) (end 1 0) (stroke (width 0.12) (type dash)) (layer "F.SilkS"))
 (fp_text user "${REFERENCE}" (at 0 0 90) (layer "F.Fab") (effects (font (size 0.4 0.4))))
 (pad "1" smd roundrect (at -0.5 0 90) (size 0.54 0.64) (layers "F.Cu" "F.Mask") (roundrect_rratio 0.2)
  (net 1 "GND") (pinfunction "K") (pintype "passive") (solder_mask_margin 0) (solder_paste_margin -0.05)
  (teardrops (enabled yes)))
 (pad "2" thru_hole oval (at 0.5 0 135) (size 1 2) (drill oval 0.5 1.2 (offset 0.1 -0.2)) (layers "*.Cu" "*.Mask")
  (remove_unused_layers yes) (keep_end_layers yes) (net 2 "/A B"))
 (zone (net 0) (net_name "") (layers "F.Cu" "B.Cu") (hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.25)
  (keepout (tracks not_allowed) (vias allowed) (pads allowed) (copperpour not_allowed) (footprints allowed))
  (fill (thermal_gap 0.5) (thermal_bridge_width 0.5)) (polygon (pts (xy 10 20) (xy 12 20) (xy 12 23))))
 (model "${KICAD9_3DMODEL_DIR}/R.step" (offset (xyz 0 0.123456789 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 -90)))
)"""

COPPER = """(segment (start 1 2) (end 3.000001 2) (width 0.25) (layer "F.Cu") (net 2) (uuid "s1"))
 (arc (start 0 0) (mid 1 1) (end 2 0) (width 0.2) (locked yes) (layer "In1.Cu") (net 1) (uuid "a1"))
 (via (at 5 5) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (free yes) (tenting front) (net 1) (uuid "v1"))
 (via blind (at 6 5) (size 0.6) (drill 0.3) (layers "In1.Cu" "In2.Cu") (net 1) (uuid "v2"))
 (zone (net 1) (net_name "GND") (layer "F.Cu") (uuid "z1") (name "pour") (hatch edge 0.5) (priority 3)
  (connect_pads yes (clearance 0.3)) (min_thickness 0.2) (filled_areas_thickness no)
  (fill yes (mode hatch) (thermal_gap 0.4) (thermal_bridge_width 0.45) (smoothing fillet) (radius 1)
   (island_removal_mode 2) (island_area_min 10) (hatch_thickness 1) (hatch_gap 1.5) (hatch_orientation 45) (hatch_new 7))
  (polygon (pts (xy 0 0) (xy 10 0) (arc (start 10 0) (mid 12 5) (end 10 10)) (xy 0 10)))
  (polygon (pts (xy 2 2) (xy 3 2) (xy 3 3)))
  (filled_polygon (layer "F.Cu") (island) (pts (xy 0 0) (xy 9 0) (xy 9 9))))
 (gr_circle (center 5 5) (end 6 5) (stroke (width 0.1) (type default)) (fill yes) (layers "F.Cu" "F.Mask") (net 1) (uuid "g1"))
 (gr_text "a (b)\\nc" (at 1 1 45) (layer "F.SilkS" knockout) (uuid "g2") (effects (font (size 1 1))))
 (dimension (type aligned) (layer "F.Fab") (uuid "d1") (pts (xy 0 0) (xy 5 0)) (height 2))
 (group "pair" (uuid "gr") (members "s1" "v1"))
 (generated (uuid "t1") (type tuning_pattern) (members "s1"))
 (from_the_future (a 1) "x y")"""


def test_a_board_is_read():
    found = pcb.load(board_file(FOOTPRINT + COPPER))
    board = found.board
    assert board.thickness == nm(1.2) and board.nets == ["GND", "/A B"] and found.rules is None
    assert board.copper == ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"] and board.layers[1].title == "GND"
    line, arc = sorted(board.tracks, key=lambda one: one.uid, reverse=True)
    assert (line.x2, line.net, line.width) == (3_000_001, "/A B", 250_000)
    assert arc.mid == [nm(1), nm(1)] and arc.locked and arc.layer == "In1.Cu"
    first, second = board.vias
    assert first.tented == {"front": True, "back": False} and first.free and second.kind == "buried"
    zone = board.zones[0]
    assert (zone.net, zone.name, zone.priority, zone.connect, zone.fill) == ("GND", "pour", 3, "solid", "hatch")
    assert zone.fresh and zone.filled == {"F.Cu": [[[(0, 0), (nm(9), 0), (nm(9), nm(9))]]]}
    assert zone.island_marks == {"F.Cu": [0]} and zone.islands == "below" and zone.hatch["gap"] == nm(1.5)
    assert len(zone.outline) == 1 and len(zone.outline[0]) == 2 and len(zone.outline[0][0]) > 20  # (the arc as a chain)
    assert 0 <= nm(12) - max(x for x, _y in zone.outline[0][0]) <= 5_000
    circle, text, dimension = board.graphics
    assert circle.mask and circle.net == "GND" and circle.fill == "solid"
    assert text.text == "a (b)\nc" and text.knockout and text.angle == 45
    assert dimension.kind == "other" and dimension.uid == "d1"
    assert board.groups[0].members == ["s1", "v1"]
    assert any("tuned" in note for note in found.notes)


def test_a_footprint_on_a_board_is_in_its_own_frame():
    part = pcb.read(board_file(FOOTPRINT)).footprints[0]
    assert (part.id, part.x, part.y, part.angle, part.side) == ("Lib:R_0402", nm(10), nm(20), 90, "front")
    assert part.reference == "R1" and part.value == "10k" and part.path == "/aaaa/bbbb"
    assert not part.in_bom and not part.fitted and part.kind == "smd" and part.sheet_name == "/Power/"
    reference, value, filters = part.fields
    assert reference.angle == 0 and value.angle == 90 and value.hidden and not value.upright and value.knockout
    assert (reference.style.height, reference.style.width) == (nm(1), nm(0.8)) and reference.style.mirror
    assert filters.layer == ""
    one, two = part.pads
    assert one.angle == 0 and two.angle == 45  # (in the file 90 and 135)
    assert one.mask_margin == 0 and one.paste_margin == -1 and one.margins == {"paste": -50_000}
    assert (two.drill, two.drill_height, two.offset_x, two.offset_y) == (nm(0.5), nm(1.2), nm(0.1), nm(-0.2))
    assert two.unused_layers == "keep_ends" and one.extra == ["(teardrops (enabled yes))"]
    # the zone stands on the board in the file: (12, 20) is 2 to the right of (10, 20), which is "down" for a part
    # turned a quarter counter-clockwise
    zone = part.zones[0]
    assert zone.outline == [[[(0, 0), (0, nm(2)), (nm(-3), nm(2))]]]
    assert zone.keepout == {"tracks": True, "vias": False, "pads": False, "pour": True, "footprints": False}
    assert part.models[0].offset == [0, 0.123456789, 0]


def nodes(node):
    """The file as a bag: every (...) with its own values."""
    head = sexpr.name(node)
    found = [(head,) + tuple(str(x) for x in sexpr.values(node))]
    for one in sexpr.children(node):
        found += nodes(one)
    return found


@pytest.mark.parametrize("version", [20241229, 20260206])
def test_nothing_is_lost(version):
    text = board_file(FOOTPRINT + COPPER, version)
    if version > 20250000:
        text = text.replace('(net 0 "") (net 1 "GND") (net 2 "/A B")', "").replace('(net 1 "GND")', '(net "GND")')
        text = text.replace('(net 2 "/A B")', '(net "/A B")').replace("(net 1)", '(net "GND")').replace("(net 2)", '(net "/A B")')
        text = text.replace("(tenting front)", "(tenting (front yes) (back none))").replace('(net 0) (net_name "")', "")
        text = text.replace("(filled_areas_thickness no)", "").replace("via blind", "via buried").replace('(net_name "GND")', "")
    board = pcb.read(text)
    made = pcb.write(board)
    assert pcb.read(made).to_dict() == dict(board.to_dict(), source=pcb.read(made).source)
    assert pcb.write(pcb.read(made)) == made
    was, now = nodes(sexpr.parse(text)), nodes(sexpr.parse(made))
    missing = list(was)
    for one in now:
        if one in missing:
            missing.remove(one)
    # what means the same in another way
    assert sorted(missing) == sorted(
        [("generator", "pcbnew")] + [("island",)] * (version > 20250000)
    )
    assert ("from_the_future", "x y") in now and ("hatch_new", "7") in now and ("version", str(version)) in now
    assert ("at", "0.5", "0", "135") in now  # (the pad's angle with the footprint's)
    if version > 20250000:
        assert not re.search(r"\(net \d", made)


def test_a_board_made_here_has_all_that_kicad_needs():
    design = model.new_design("Mine", copper=4)
    board = design.board
    board.footprints.append(
        model.BoardFootprint(name="LED", library="Mine", x=nm(5), y=nm(5), angle=30, side="back", kind="smd",
                             pads=[model.Pad("1", x=nm(1), width=nm(1), height=nm(1), layers=["B.Cu"], net="NEW")])
    )
    board.tracks.append(model.Track(0, 0, nm(1), nm(1), net="ALSO NEW"))
    board.zones.append(model.Zone(net="NEW", layers=["F.Cu", "B.Cu"], outline=[[[(0, 0), (nm(9), 0), (nm(9), nm(9))]]]))
    node = sexpr.parse(pcb.write(board))
    assert [x[1:] for x in sexpr.children(node, "net")] == [["0", ""], ["1", "NEW"], ["2", "ALSO NEW"]]
    part = sexpr.child(node, "footprint")
    assert sexpr.value(part, "layer") == "B.Cu"
    names = [(x[1], sexpr.value(x, "layer")) for x in sexpr.children(part, "property")]
    assert names == [("Reference", "B.SilkS"), ("Value", "B.Fab")]
    pad = sexpr.child(part, "pad")
    assert sexpr.child(pad, "at")[3] == "30" and len(sexpr.value(pad, "uuid")) == 36
    assert len(sexpr.child(sexpr.child(node, "setup"), "stackup")) > 8
    again = pcb.read(pcb.write(board))
    assert again.footprints[0].side == "back" and again.stack == board.stack and again.layers == board.layers


def test_a_turned_footprint_keeps_its_places_to_the_nanometre():
    """Zones stand on the board in the file: there and back must not creep, whatever the angle."""
    import random

    rng = random.Random(3)
    for _ in range(200):
        frame = mod.Frame(rng.randrange(10**8), rng.randrange(10**8), rng.choice([0, 90, 270, 12.5, 33.333, 45]))
        x, y = rng.randrange(-(10**7), 10**7), rng.randrange(-(10**7), 10**7)
        there = frame.local(x, y)
        assert frame.local(*frame.board(*there)) == there


def test_a_locked_drawing_names_its_points_first():
    """KiCad does not open a board that says (locked yes) before them."""
    board = model.Board(layers=model.default_layers(2))
    board.graphics.append(model.Graphic("arc", [(0, 0), (nm(1), nm(1)), (nm(2), 0)], layer="F.SilkS", locked=True))
    drawn = sexpr.child(sexpr.parse(pcb.write(board)), "gr_arc")
    assert [x[0] for x in drawn[1:]] == ["start", "mid", "end", "stroke", "locked", "layer", "uuid"]
    assert pcb.read(pcb.write(board)).graphics[0].locked


def test_what_kicad_9_does_not_know_is_told():
    """KiCad 9 refuses a whole file for one word it does not know."""
    board = model.Board(layers=model.default_layers(2))
    box = model.Graphic("textbox", [(0, 0), (nm(9), nm(2))], text="x", layer="F.SilkS", knockout=True, uid="b")
    hidden = model.Graphic("text", [(0, 0)], text="y", layer="F.SilkS", hidden=True, uid="h")
    board.graphics = [box, hidden]
    text, notes = pcb.save(board)
    assert "knockout" not in text and '"y"' not in text and len(notes) == 2
    board.source = {"version": 20260206}
    assert pcb.read(pcb.write(board)).graphics[0].knockout


def test_embedded_files_stand_on_short_lines():
    """KiCad 9 does not open a board with a line of a million characters."""
    data = "|" + " ".join("%076d" % n for n in range(200)) + "|"
    text = board_file('(embedded_files (file (name "a  b.step") (type model) (data %s) (checksum "AB")))' % data)
    made = pcb.write(pcb.read(text))
    assert max(len(line) for line in made.splitlines()) < 200 and 'name "a  b.step"' in made
    assert pcb.write(pcb.read(made)) == made and pcb.read(made).extra == pcb.read(text).extra


def test_pieces_stored_on_the_board_move_with_the_footprint():
    text = FOOTPRINT[:-1] + '(dimension (type aligned) (layer "F.Fab") (uuid "dd") (pts (xy 10 20) (xy 10 18)) (height 1)' \
        ' (gr_text "2" (at 11 19 90) (layer "F.Fab"))))'
    board = pcb.read(board_file(text))
    part = board.footprints[0]
    kept = part.graphics[-1]
    assert kept.kind == "other" and "(pts (xy 0 0) (xy 2 0))" in kept.extra[0] and "(at 1 1 0)" in kept.extra[0]
    part.x, part.y, part.angle = 0, 0, 0
    assert "(pts (xy 0 0) (xy 2 0))" in pcb.write(board)


def test_a_text_in_an_outline_font_brings_its_shape():
    text = """(gr_text "Hi" (at 10 10 0) (layer "F.SilkS") (uuid "t") (effects (font (face "Arial") (size 1 1)))
     (render_cache "Hi" 0 (polygon (pts (xy 10 10) (xy 11 10) (xy 11 11)))))"""
    board = pcb.read(board_file(text))
    one = board.graphics[0]
    assert one.style.face == "Arial" and one.shape.polygons == [[[(0, 0), (nm(1), 0), (nm(1), nm(1))]]]
    one.points = [(nm(20), nm(10))]
    assert "(xy 21 10)" in pcb.write(board)  # (moved: the shape goes with it)
    one.text = "Ho"
    assert "render_cache" not in pcb.write(board)  # (another text: it is no longer true)


FIVE = """(kicad_pcb (version 20171130) (host pcbnew 5.1.9)
 (general (thickness 1.6) (drawings 5) (tracks 2) (nets 3)) (page A3)
 (layers (0 Front signal) (31 B.Cu signal) (37 F.SilkS user hide) (39 F.Mask user) (44 Edge.Cuts user) (49 F.Fab user))
 (setup (last_trace_width 0.25) (trace_min 0.15) (via_min_size 0.4) (pad_to_mask_clearance 0.05) (aux_axis_origin 1 2)
  (pcbplotparams (layerselection 0x010fc_ffffffff) (usegerberextensions true) (viasonmask true) (linewidth 0.1)))
 (net 0 "") (net 1 GND) (net 2 /IN)
 (net_class Default "the default one" (clearance 0.2) (trace_width 0.25) (via_dia 0.8) (via_drill 0.4) (add_net /IN))
 (net_class Power "" (clearance 0.3) (trace_width 0.5) (via_dia 1) (via_drill 0.6) (add_net GND))
 (module Lib:R (layer Front) (tedit 5A) (tstamp 5B2C3D4E) (at 10 10 90) (path /5A1B2C3D/5A1B2C3E)
  (fp_text reference R1 (at 0 -2 90) (layer F.SilkS) (effects (font (size 1 1) (thickness 0.15))))
  (fp_text value 10k (at 0 2 90) (layer F.Fab) hide (effects (font (size 1 1) (thickness 0.15))))
  (fp_line (start 0 0) (end 1 0) (layer F.SilkS) (width 0.12))
  (pad 1 thru_hole circle (at 0 0 90) (size 1.5 1.5) (drill 0.8) (layers *.Cu *.Mask) (net 1 GND))
  (model ${KISYS3DMOD}/R.wrl (at (xyz 1 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0))))
 (gr_arc (start 0 0) (end 1 0) (angle 90) (layer Edge.Cuts) (width 0.1) (tstamp 5C00))
 (segment (start 0 0) (end 1 1) (width 0.25) (layer Front) (net 1) (tstamp 5C01))
 (segment (start 1 1) (end 2 1) (width 0.25) (layer Front) (net 1) (tstamp 5C01))
 (via (at 1 1) (size 1) (layers Front B.Cu) (net 1) (tstamp 5C02))
 (via (at 2 1) (size 0.8) (drill 0.35) (layers Front B.Cu) (net 2) (tstamp 5C03))
)"""


def test_kicad_5():
    found = pcb.load(FIVE)
    board, rules = found.board, found.rules
    assert board.layers[0].name == "F.Cu" and board.layers[0].title == "Front" and board.paper == "A3"
    part = board.footprints[0]
    assert part.reference == "R1" and part.value == "10k" and part.fields[1].hidden
    assert part.uid == "00000000-0000-0000-0000-00005b2c3d4e"
    assert part.path == "/00000000-0000-0000-0000-00005a1b2c3d/00000000-0000-0000-0000-00005a1b2c3e"
    assert part.models[0].offset == [25.4, 0, 0]
    # clockwise on the screen from (1, 0) round (0, 0): with y down that is over (0.7, 0.7) to (0, 1)
    assert board.graphics[0].points == [(nm(1), 0), (707107, 707107), (0, nm(1))]
    assert [via.drill for via in board.vias] == [nm(0.6), nm(0.35)]  # (from the class, or said)
    assert len({track.uid for track in board.tracks}) == 2  # (KiCad 5 gave copies the same number)
    assert board.tented == [] and board.origin == [nm(1), nm(2)]
    assert [one.name for one in rules.classes] == ["Default", "Power"] and rules.classes[1].track == nm(0.5)
    assert rules.assignments == {"GND": ["Power"]} and rules.track == nm(0.15)
    made = pcb.write(board)
    assert "0x00000000_00000000_55555555_5755f5ff" in made and "viasonmask" not in made and "tstamp" not in made
    assert pcb.read(made).to_dict() == dict(board.to_dict(), source=pcb.read(made).source)


def test_older_than_kicad_5_is_said_plainly():
    with pytest.raises(mod.BoardFileError, match="KiCad 4 or older"):
        pcb.read("(kicad_pcb (version 4) (host pcbnew 4.0.7))")


BAD = {
    "empty": ("", "empty"),
    "blank": ("  \n", "empty"),
    "half": (board_file(COPPER)[:-200], "still open"),
    "no board": ('(kicad_sch (version 20241229))', "begins with"),
    "no brackets": ("PK\x03\x04 something", "no board file"),
    "no layers": ("(kicad_pcb (version 20241229))", "no list of layers"),
    "unknown layer": (board_file('(segment (start 0 0) (end 1 1) (width 1) (layer "Q.Cu") (net 1))'), "no layer 'Q.Cu'"),
    "track on silk": (board_file('(segment (start 0 0) (end 1 1) (width 1) (layer "F.SilkS") (net 1))'), "no copper"),
    "nan": (board_file('(segment (start nan 0) (end 1 1) (width 1) (layer "F.Cu") (net 1))'), "no length"),
    "far away": (board_file('(via (at 1e30 0) (size 1) (drill 0.5) (layers "F.Cu" "B.Cu") (net 1))'), "no length"),
    "a word for a number": (board_file('(via (at x 0) (size 1) (drill 0.5) (layers "F.Cu" "B.Cu") (net 1))'), "length should"),
    "net without a name": (board_file('(segment (start 0 0) (end 1 1) (width 1) (layer "F.Cu") (net 77))'), "net number '77'"),
    "no end": (board_file('(segment (start 0 0) (width 1) (layer "F.Cu") (net 1))'), "without its ends"),
    "empty start": (board_file('(segment (start) (end 1 1) (width 1) (layer "F.Cu") (net 1))'), "not whole"),
    "odd pad": (board_file('(footprint "L:X" (layer "F.Cu") (at 0 0) (pad "1" smd star (at 0 0) (size 1 1) (layers "F.Cu")))'), "shape 'star'"),
    "deep": ("(" * 100000 + ")" * 100000, "inside each other"),
}


@pytest.mark.parametrize("case", sorted(BAD))
def test_damaged_files_are_refused_with_a_sentence(case):
    text, says = BAD[case]
    with pytest.raises(ValueError, match=re.escape(says)) as caught:
        pcb.read(text)
    assert type(caught.value) is not ValueError and len(str(caught.value)) < 400


def test_scrambled_files_never_fail_in_another_way():
    """Pieces lost, doubled and swapped (seeded): read, or refused with a sentence; what was read can be written."""
    import random

    rng = random.Random(180)
    whole = [board_file(FOOTPRINT + COPPER), FIVE]
    for _ in range(300):
        pieces = re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+|\s+', rng.choice(whole))
        for _ in range(rng.choice([1, 1, 3])):
            spot = rng.randrange(len(pieces))
            what = rng.randrange(3)
            if what == 0:
                pieces[spot] = rng.choice(["", "()", "((a))", "nan", "1e99", "-1", '"x"', "(at)", "yes", "(x (y))"])
            elif what == 1:
                pieces[spot] = rng.choice(pieces)
            else:
                del pieces[spot : spot + rng.randrange(1, 20)]
        try:
            pcb.write(pcb.read("".join(pieces)))
        except (mod.BoardFileError, sexpr.SexprError):
            pass


def test_every_cut_file_is_refused():
    text = board_file(FOOTPRINT + COPPER)
    for end in range(0, len(text) - 1, 37):
        with pytest.raises(ValueError):
            pcb.read(text[:end])


def test_a_pad_without_a_size_is_told():
    text = board_file('(footprint "L:X" (layer "F.Cu") (at 0 0) (pad "7" smd rect (at 0 0) (size 0 0) (layers "F.Cu")))')
    assert pcb.load(text).notes == ["Pad '7' of L:X has no size: it has no copper."]


def test_a_library_footprint():
    text = """(footprint "R_0402" (version 20260206) (generator "pcbnew") (generator_version "10.0") (layer "F.Cu")
     (descr "d") (attr smd) (duplicate_pad_numbers_are_jumpers no) (solder_paste_margin_ratio -0.1)
     (property "Reference" "REF**" (at 0 -1 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
     (property "Value" "R_0402" (at 0 1 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
     (point (at 1 2) (size 1) (layer "F.Fab") (uuid "p1"))
     (pad "1" smd custom (at 1 0 45) (size 0.2 0.2) (layers "F.Cu") (options (clearance convexhull) (anchor rect))
      (primitives (gr_poly (pts (xy 0 0) (xy 1 0) (xy 1 1)) (width 0.1) (fill yes)) (gr_circle (center 0 0) (end 1 0) (width 0.2)))))"""
    one = mod.read(text)
    assert one.source["version"] == 20260206 and one.pads[0].angle == 45 and one.paste_ratio == -0.1
    assert [x.kind for x in one.pads[0].primitives] == ["poly", "circle"] and one.pads[0].zone_shape == "convexhull"
    assert mod.read(mod.write(one)).to_dict() == dict(one.to_dict(), source=mod.read(mod.write(one)).source)
    # on a board for KiCad 9: what KiCad 9 cannot read is left out, and said where it meant something
    board = model.Board(layers=model.default_layers(2))
    board.footprints.append(model.BoardFootprint.from_dict(one.to_dict()))
    made, notes = pcb.save(board)
    assert "duplicate_pad" not in made and "(point" not in made
    assert notes == ["KiCad 9 has no 'point': it is left out of the file."]


# ----------------------------------------------------------------------------------------------- the project file
PROJECT = {
    "board": {"design_settings": {
        "rules": {"min_clearance": 0.15, "min_track_width": 0.12700000000000003, "min_resolved_spokes": 1, "allow_microvias": True},
        "rule_severities": {"clearance": "error", "silk_overlap": "ignore"}, "track_widths": [0.0, 0.5],
        "drc_exclusions": ["clearance|1000|2000|u1|u2", ["silk_overlap|1|2|u3|u4", "a comment"]]}},
    "erc": {"rule_severities": {"pin_not_connected": "warning"}, "pin_map": [[0, 1]]},
    "net_settings": {
        "classes": [
            {"name": "Default", "clearance": 0.2, "track_width": 0.3, "via_diameter": 0.8, "via_drill": 0.4, "wire_width": 6,
             "microvia_diameter": 0.3, "microvia_drill": 0.1, "diff_pair_width": 0.2, "diff_pair_gap": 0.25,
             "diff_pair_via_gap": 0.25, "priority": 2147483647, "pcb_color": "rgba(0, 0, 0, 0.000)"},
            {"name": "Power", "track_width": 1.0, "priority": 1, "pcb_color": "rgba(255, 0, 0, 0.502)"},
            {"name": "HV", "clearance": 2.0, "priority": 0}],
        "netclass_assignments": {"/IN": ["Power", "HV"]},
        "netclass_patterns": [{"netclass": "Power", "pattern": "+*"}]},
    "something_new": {"kept": [1, 2]},
}


def test_the_project_file():
    rules = pro.read(json.dumps(PROJECT), custom="(version 1)")
    assert (rules.clearance, rules.track, rules.spokes) == (nm(0.15), 127_000, 1) and rules.custom == "(version 1)"
    assert rules.severities["silk_overlap"] == "ignore" and rules.erc_severities == {"pin_not_connected": "warning"}
    default, power, high = rules.classes
    assert power.track == nm(1) and power.clearance == nm(0.2) and power.color == "#ff000080" and "clearance" in power.inherits
    assert rules.assignments == {"/IN": ["Power", "HV"]} and rules.patterns == [["+*", "Power"]]
    assert pro.class_of(rules, "+5V") is not default and pro.class_of(rules, "+5V").track == nm(1)
    both = pro.class_of(rules, "/IN")
    assert (both.name, both.clearance, both.track, both.via) == ("HV,Power", nm(2), nm(1), nm(0.8))
    assert pro.class_of(rules, "GND") is default
    text = pro.write(rules, "mine")
    again = json.loads(text)
    assert again["something_new"] == {"kept": [1, 2]} and again["meta"]["filename"] == "mine.kicad_pro"
    assert "clearance" not in again["net_settings"]["classes"][1]
    assert again["board"]["design_settings"]["rules"]["allow_microvias"] is True
    assert again["board"]["design_settings"]["drc_exclusions"] == PROJECT["board"]["design_settings"]["drc_exclusions"]
    back = pro.read(text, "(version 1)")
    back.project = rules.project = {}
    assert back == rules


def test_accepted_findings():
    from fission180.ecad.finding import Finding

    rules = pro.read(json.dumps(PROJECT))
    mine = Finding("clearance", "error", "", ["u2", "u1"], layer="F.Cu")
    other = Finding("clearance", "error", "", ["u1", "u9"])
    assert pro.excluded(rules, mine) and not pro.excluded(rules, other)
    rules.exclusions.append(other.key())
    rules.measured = {mine.key(): 180_000}
    back = pro.read(pro.write(rules))
    assert back.measured == rules.measured and back.exclusions == rules.exclusions
    assert pro.excluded(back, other) and pro.excluded(back, mine)


@pytest.mark.parametrize("pattern, net, yes", [
    ("+*", "+5V", True), ("+*", "5V", False), ("*", "", True), ("/D?", "/D1", True), ("/D?", "/D12", False), ("GND", "gnd", False),
    ("*a*b", "xxaxxb", True), ("*" * 40 + "z", "a" * 5000, False),
])
def test_patterns(pattern, net, yes):
    assert pro.matches(pattern, net) is yes


@pytest.mark.parametrize("text, says", [
    ("", "empty"), ("{", "line 1"), ("[]", "no project file"), ('{"board": 3}', "'board'"),
    ('{"board": {"design_settings": {"rules": {"min_clearance": NaN}}}}', "NaN"),
    ('{"board": {"design_settings": {"rules": {"min_clearance": "x"}}}}', "no length"),
    ('{"net_settings": {"classes": [{}]}}', "without a name"), ("[" * 100000, "each other"),
])
def test_damaged_project_files(text, says):
    with pytest.raises(pro.ProjectFileError, match=re.escape(says)):
        pro.read(text)


def test_rules_made_here():
    text = pro.write(model.Rules(), "new")
    assert pro.read(text).to_dict() == dict(model.Rules().to_dict(), project=pro.read(text).project)
