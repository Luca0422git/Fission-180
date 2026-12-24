# SPDX-License-Identifier: LGPL-2.1-or-later
"""ecad/board_ops.py: numbers worked out by hand."""

import math

import pytest
from fission180.ecad import board_ops as ops
from fission180.ecad import model, place

MM = 1_000_000


def chip(name="R", pads=((-1, 0), (1, 0)), ref="R1", **more):
    fp = model.Footprint(name=name, library="T", **more)
    for n, (x, y) in enumerate(pads, 1):
        fp.pads.append(model.Pad(str(n), "smd", "rect", int(x * MM), int(y * MM), 0, MM, MM // 2,
                                 layers=["F.Cu", "F.Mask", "F.Paste"]))
    fp.fields = [model.Field("Reference", ref, 0, -2 * MM, layer="F.SilkS"), model.Field("Value", "1k", 0, 2 * MM, layer="F.Fab")]
    fp.graphics = [model.Graphic("line", [(-MM, -MM), (MM, -MM)], 120_000, layer="F.SilkS")]
    return fp


@pytest.fixture
def design():
    d = model.new_design("T")
    ops.place_footprint(d, chip(), 10 * MM, 20 * MM, nets={"1": "A", "2": "B"})
    return d


def test_place_and_nets(design):
    fp = ops.footprint(design, "R1")
    assert (fp.x, fp.y, fp.side, [p.net for p in fp.pads]) == (10 * MM, 20 * MM, "front", ["A", "B"])
    assert design.board.nets == ["A", "B"]
    assert len({one.uid for one in fp.pads}) == 2 and all(p.uid for p in fp.pads)
    assert ops.free_reference(design, "R") == "R2"


def test_turn_is_counter_clockwise_on_the_screen(design):
    fp = design.board.footprints[0]
    ops.turn(design, [fp.uid], 90)
    # pad 2 was to the right; a quarter turn counter-clockwise puts it above: a smaller y
    assert place.pad_position(fp, fp.pads[1]) == (10 * MM, 19 * MM)
    ops.turn(design, [fp.uid], 45, about=(10 * MM, 19 * MM))
    assert fp.angle == 135
    # the part's place is 1 mm below the centre; 45 degrees on it is to the lower right
    assert (fp.x, fp.y) == (10 * MM + 707107, 19 * MM + 707107)


@pytest.mark.parametrize("angle", [0, 30, 90, 200])
def test_flip_mirrors_left_and_right_about_the_parts_place(angle):
    d = model.new_design("T")
    fp0 = chip(pads=((-1, 0.3), (1, 0), (0.5, 2)))
    fp0.pads[0].angle = 20
    ops.place_footprint(d, fp0, 5 * MM, 7 * MM, angle)
    fp = d.board.footprints[0]
    before = [place.pad_position(fp, p) for p in fp.pads]
    m = place.pad_matrix(fp, fp.pads[0])
    axis = place.apply(m, MM, 0)
    ops.flip(d, [fp.uid])
    assert fp.side == "back" and fp.pads[0].layers == ["B.Cu", "B.Mask", "B.Paste"]
    for (x, y), pad in zip(before, fp.pads):
        nx, ny = place.pad_position(fp, pad)
        assert abs(nx - (10 * MM - x)) <= 2 and abs(ny - y) <= 2
    # the pad's own long direction is mirrored too (a rectangle: either way along it)
    ax, ay = place.apply(place.pad_matrix(fp, fp.pads[0]), MM, 0)
    cx, cy = place.pad_position(fp, fp.pads[0])
    want = (10 * MM - axis[0] - cx, axis[1] - cy)
    assert abs((ax - cx) * want[1] - (ay - cy) * want[0]) < 1e-5 * MM * MM
    ops.flip(d, [fp.uid])
    assert fp.side == "front" and [place.pad_position(fp, p) for p in fp.pads] == before
    assert fp.angle == angle and fp.pads[0].angle == 20 and not fp.fields[0].style.mirror


def test_a_flipped_part_holds_what_kicad_writes():
    """R_0402 of KiCad's CM5 demo: front pads (-0.51, 0), name above (y -1.17); on the back at 180 the pads keep their x and
    the name is at y +1.17, mirrored."""
    d = model.new_design("T")
    ops.place_footprint(d, chip(pads=((-0.51, 0), (0.51, 0))), 0, 0)
    fp = d.board.footprints[0]
    fp.fields[0].y = -1_170_000
    ops.flip(d, [fp.uid])
    assert fp.angle == 180 and [p.x for p in fp.pads] == [-510_000, 510_000]
    ref = fp.fields[0]
    assert (ref.y, ref.angle, ref.layer, ref.style.mirror) == (1_170_000, 0, "B.SilkS", True)


def test_a_pad_that_differs_by_layer_turns_over_with_all_its_copper():
    """The wide pad for the solder joint was on the back; on the turned part it is on the front."""
    from fission180.ecad import items

    d = model.new_design("T", 4)
    ops.place_footprint(d, chip(pads=((0, 0),)), 0, 0)
    fp = d.board.footprints[0]
    pad = fp.pads[0]
    pad.kind, pad.shape, pad.drill, pad.layers, pad.stack_mode = "thru", "circle", MM // 2, ["*.Cu", "*.Mask"], "front_inner_back"
    pad.width = pad.height = MM
    pad.stack = [model.PadLayer("Inner", "circle", MM, MM), model.PadLayer("B.Cu", "rect", 4 * MM, 2 * MM, 500_000, 300_000)]

    def box(layer):
        shapes = items.pad_shapes(pad, place.pad_matrix(fp, pad), layer=layer)
        return tuple(round(v / 1000) for v in shapes[0].bounds)

    front, back = box("F.Cu"), box("B.Cu")
    ops.flip(d, [fp.uid], about=(0, 0))
    assert box("F.Cu") == (-back[2], back[1], -back[0], back[3]) and box("B.Cu") == front
    ops.flip(d, [fp.uid], about=(0, 0))
    assert (box("F.Cu"), box("B.Cu")) == (front, back)


def test_a_via_turns_over_with_its_mask(design):
    design.board.vias.append(model.Via(0, 0, 600_000, stack=[model.PadLayer("B.Cu", width=900_000, height=900_000)], tented={"front": True, "back": False}))
    via = design.board.vias[0]
    ops.flip(design, [via.uid])
    assert (via.size, via.stack[0].width, via.tented) == (900_000, 600_000, {"front": False, "back": True})


def test_inner_layers_turn_over():
    names = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    assert [ops.opposite(n, names) for n in names] == names[::-1]
    assert ops.opposite("F.SilkS", names) == "B.SilkS" and ops.opposite("Edge.Cuts", names) == "Edge.Cuts"
    assert ops.opposite("*.Cu", names) == "*.Cu"


def test_tracks_follow_a_moved_part(design):
    t = ops.add_track(design, [(11 * MM, 20 * MM), (15 * MM, 20 * MM), (15 * MM, 25 * MM)], "F.Cu")
    tracks = design.board.tracks
    assert [one.net for one in tracks] == ["B", "B"] and tracks[0].width == 250_000
    other = ops.add_track(design, [(11 * MM, 20 * MM), (11 * MM, 30 * MM)], "B.Cu", net="B")
    ops.move(design, [design.board.footprints[0].uid], 0, -2 * MM)
    assert (tracks[0].x1, tracks[0].y1, tracks[0].x2, tracks[0].y2) == (11 * MM, 18 * MM, 15 * MM, 20 * MM)
    assert ops.find(design, other[0])[1].y1 == 20 * MM  # (an SMD pad has nothing on the back)
    ops.move(design, [t[0]], MM, 0)
    assert (tracks[1].x1, tracks[1].x2) == (16 * MM, 15 * MM)


def test_locked_and_in_the_schematic(design):
    fp = design.board.footprints[0]
    ops.lock(design, [fp.uid])
    with pytest.raises(ops.BoardError, match="R1 is locked"):
        ops.move(design, [fp.uid], 1, 1)
    ops.lock(design, [fp.uid], False)
    symbol = model.SheetSymbol(symbol="Device:R")
    design.schematic.top.symbols.append(symbol)
    fp.path = "/" + symbol.uid
    with pytest.raises(ops.BoardError, match="R1 is in the schematic"):
        ops.delete(design, [fp.uid])
    design.schematic.top.symbols.clear()
    ops.delete(design, [fp.uid])
    assert not design.board.footprints


def test_arc_track_split_and_length():
    d = model.new_design("T")
    # a quarter circle of radius 1 mm about (0, 0) from (1, 0) to (0, 1)
    k = round(MM * math.sqrt(0.5))
    uid, = ops.add_track(d, [(MM, 0), (k, k, 0, MM)], "F.Cu", 200_000, "A")
    track = d.board.tracks[0]
    assert abs(ops.track_length(track) - MM * math.pi / 2) < 3
    halves = ops.split_track(d, uid, 2 * MM, 2 * MM)
    assert halves[0] == uid and (track.x2, track.y2) == (k, k)
    assert sum(ops.track_length(t) for t in d.board.tracks) == pytest.approx(MM * math.pi / 2, abs=5)
    for t in d.board.tracks:
        assert abs(math.hypot(*t.mid) - MM) < 2
    pts = ops.arc_points((MM, 0), (k, k), (0, MM), 1000)
    for p, q in zip(pts, pts[1:]):
        assert MM - math.hypot((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) <= 1001
    with pytest.raises(ops.BoardError):
        ops.split_track(d, uid, 5 * MM, -MM)


def test_outline_and_cutouts(design):
    ops.set_outline(design, ops.rectangle(0, 0, 50 * MM, 30 * MM, 3 * MM))
    loops = ops.edge_loops(design.board)
    assert len(loops) == 1 and loops[0][2] and len(loops[0][0]) == 8
    assert abs(ops.area(loops[0][1])) / 2 / MM**2 == pytest.approx(1500 - (4 - math.pi) * 9, abs=0.07)
    assert ops.outline_box(design) == (-25_000, -25_000, 50 * MM + 25_000, 30 * MM + 25_000)
    hole = ops.add_cutout(design, ops.slot(10 * MM, 15 * MM, 20 * MM, 15 * MM, 4 * MM))
    loops = ops.edge_loops(design.board)
    assert [closed for _u, _p, closed in loops] == [True, True]
    assert abs(ops.area(loops[1][1])) / 2 / MM**2 == pytest.approx(40 + 4 * math.pi, abs=0.05)
    ops.set_outline(design, ops.circle(25 * MM, 15 * MM, 30 * MM))
    assert len(design.board.graphics) == 1 + len(hole)
    with pytest.raises(ops.BoardError, match="not closed.*starts at"):
        ops.set_outline(design, [("line", (0, 0), (MM, 0)), ("line", (MM, 0), (MM, MM))])
    assert len(design.board.graphics) == 1 + len(hole)
    with pytest.raises(ops.BoardError, match="crosses"):
        ops.add_cutout(design, ops.circle(56 * MM, 15 * MM, 5 * MM))
    design.link.outline = "Sketch"
    with pytest.raises(ops.BoardError, match="follows the sketch"):
        ops.set_outline(design, ops.circle(0, 0, MM))
    with pytest.raises(ops.BoardError, match="follows the sketch"):
        ops.delete(design, [design.board.graphics[0].uid])


def test_layers_two_and_four(design):
    names = ops.set_layer_count(design, 4)
    assert names == ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"] == design.board.copper
    assert sum(one.thickness for one in design.board.stack) == design.board.thickness == 1_600_000
    ops.add_track(design, [(0, 0), (MM, 0)], "In1.Cu", net="A")
    with pytest.raises(ops.BoardError, match="1 things on In1.Cu and In2.Cu"):
        ops.set_layer_count(design, 2)
    ops.rip_up(design, all=True)
    assert ops.set_layer_count(design, 2) == ["F.Cu", "B.Cu"]
    ops.set_thickness(design, 800_000)
    assert design.board.thickness == 800_000 == sum(one.thickness for one in design.board.stack)
    with pytest.raises(ops.BoardError):
        ops.set_layer_count(design, 3)


def test_classes(design):
    ops.set_class(design, "Power", track=1_000_000, via=900_000, via_drill=400_000)
    ops.assign_class(design, ["B"], "Power")
    design.rules.patterns.append(["+*", "Power"])
    assert ops.class_of(design, "+5V").name == "Power" and ops.class_of(design, "A").name == "Default"
    ops.add_track(design, [(11 * MM, 20 * MM), (15 * MM, 20 * MM)], "F.Cu")
    assert design.board.tracks[0].width == 1_000_000
    ops.add_via(design, 15 * MM, 20 * MM)
    assert (design.board.vias[0].size, design.board.vias[0].net) == (900_000, "B")
    with pytest.raises(ops.BoardError):
        ops.set_class(design, "Power", via_drill=900_000)
    with pytest.raises(ops.BoardError):
        ops.remove_class(design, "Default")
    ops.remove_class(design, "Power")
    assert ops.class_of(design, "+5V").name == "Default" and not design.rules.assignments


def test_rip_up_and_what_hangs_together(design):
    ops.place_footprint(design, chip(ref="R2"), 20 * MM, 20 * MM, nets={"1": "B", "2": "C"})
    a = ops.add_track(design, [(11 * MM, 20 * MM), (14 * MM, 20 * MM)], "F.Cu")
    v = ops.add_via(design, 14 * MM, 20 * MM)
    b = ops.add_track(design, [(14 * MM, 20 * MM), (16 * MM, 22 * MM), (16 * MM, 20 * MM)], "B.Cu", net="B")
    w = ops.add_via(design, 16 * MM, 20 * MM, "B")
    c = ops.add_track(design, [(16 * MM, 20 * MM), (19 * MM, 20 * MM)], "F.Cu")
    other = ops.add_track(design, [(19 * MM, 20 * MM), (19 * MM, 25 * MM)], "F.Cu")
    assert set(ops.connected(design, a[0])) == set(a + v + b + w + c)
    ops.lock(design, a)
    assert set(ops.rip_up(design, ops.connected(design, b[0]))) == set(v + b + w + c)
    assert set(ops.rip_up(design, net="B")) == set(other)
    with pytest.raises(ops.BoardError, match="locked"):
        ops.rip_up(design, a)


def test_align_distribute_array(design):
    for n, x in enumerate((13, 30, 31), 2):
        ops.place_footprint(design, chip(ref="R%d" % n), x * MM, (20 + n) * MM)
    uids = [fp.uid for fp in design.board.footprints]
    ops.align(design, uids, "top")
    assert {fp.y for fp in design.board.footprints} == {20 * MM}
    ops.distribute(design, uids)
    assert [fp.x for fp in design.board.footprints] == [10 * MM, 17 * MM, 24 * MM, 31 * MM]
    via = ops.add_via(design, 0, 0, "A")
    made = ops.array(design, via, 3, 2, 2 * MM, MM)
    assert sorted((v.x, v.y) for v in design.board.vias) == [(x * 2 * MM, y * MM) for x in range(3) for y in range(2)]
    assert len(set(made)) == 5
    ops.rip_up(design, all=True)
    via = ops.add_via(design, MM, 0, "A")
    ops.array_round(design, via, 4, 0, 0)
    assert sorted((v.x, v.y) for v in design.board.vias) == [(-MM, 0), (0, -MM), (0, MM), (MM, 0)]


def test_zones(design):
    with pytest.raises(ops.BoardError, match="no closed outline"):
        ops.pour_from_outline(design, ["F.Cu"], "GND")
    ops.set_outline(design, ops.rectangle(0, 0, 50 * MM, 30 * MM))
    uid, = ops.pour_from_outline(design, ["F.Cu", "B.Cu"], "GND")
    zone = design.board.zones[0]
    assert zone.layers == ["F.Cu", "B.Cu"] and len(zone.outline[0][0]) == 4 and zone.net in design.board.nets
    zone.fresh = True
    ops.move(design, [design.board.footprints[0].uid], MM, 0)
    assert not zone.fresh
    assert [ops.rank_of(ops.priority_of(n)) for n in range(1, 7)] == [1, 2, 3, 4, 5, 6]
    assert ops.priority_of(1) > ops.priority_of(2)
    ops.add_keepout(design, [(0, 0), (MM, 0), (MM, MM)], "F.Cu", ("vias",))
    assert design.board.zones[1].keepout["vias"] and not design.board.zones[1].keepout["tracks"]
    with pytest.raises(ops.BoardError):
        ops.add_zone(design, [(0, 0), (MM, 0), (2 * MM, 0)], "F.Cu")
    with pytest.raises(ops.BoardError):
        ops.set_zone(design, uid, clearance=-1)


def test_picking(design):
    fp = design.board.footprints[0]
    t, = ops.add_track(design, [(11 * MM, 20 * MM), (15 * MM, 20 * MM)], "F.Cu")
    assert ops.pick(design, 14 * MM, 20 * MM)[0] == t
    assert ops.pick(design, 14 * MM, 20 * MM + 126_000) == []
    assert ops.pick(design, 14 * MM, 20 * MM + 126_000, 10_000) == [t]
    assert ops.pick(design, 9 * MM, 20 * MM) == [fp.uid]
    assert ops.pick(design, 14 * MM, 20 * MM, layers=["B.Cu"]) == []
    assert ops.pad_at(design, 11 * MM, 20 * MM)[1].number == "2"
    assert ops.pad_at(design, 11 * MM, 20 * MM, "B.Cu") is None
    assert set(ops.in_box(design, (0, 0, 30 * MM, 30 * MM))) == {fp.uid, t}
    assert ops.in_box(design, (14 * MM, 19 * MM, 30 * MM, 30 * MM)) == []
    assert ops.in_box(design, (14 * MM, 19 * MM, 30 * MM, 30 * MM), crossing=True) == [t]


def test_waiting_parts_do_not_lie_on_each_other(design):
    ops.set_outline(design, ops.rectangle(0, 0, 20 * MM, 10 * MM))
    new = [ops.place_footprint(design, chip(ref="C%d" % n), 0, 0)[0] for n in range(1, 40)]
    ops.lay_out_waiting(design, new)
    boxes = [ops.footprint_box(ops.find(design, uid)[1], texts=False) for uid in new]
    assert all(b[2] < 0 for b in boxes)
    for i, a in enumerate(boxes):
        for b in boxes[:i]:
            assert a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1]


def test_renumber_reaches_the_schematic():
    d = model.new_design("T")
    root = d.schematic.top
    places = {"R7": (30, 0), "R3": (0, 0), "R5": (10, 10), "C9": (5, 0)}
    for ref, (x, y) in places.items():
        symbol = model.SheetSymbol(symbol="Device:R", instances={"/" + root.uid: [ref, 1]})
        model.set_field(symbol, "Reference", ref)
        root.symbols.append(symbol)
        ops.place_footprint(d, chip(ref=ref), x * MM, y * MM, path="/" + symbol.uid)
    assert ops.renumber(d) == {"R3": "R1", "R7": "R2", "R5": "R3", "C9": "C1"}
    for symbol, fp in zip(root.symbols, d.board.footprints):
        assert symbol.instances["/" + root.uid][0] == model.field_value(symbol, "Reference") == fp.reference


def test_copy_paste_and_groups(design):
    ops.add_track(design, [(0, 0), (MM, 0)], "F.Cu", net="A")
    ops.add_text(design, "Hi", 0, 0, "B.SilkS")
    uids = [design.board.tracks[0].uid, design.board.graphics[0].uid]
    ops.group(design, uids, "G")
    assert ops.with_groups(design, uids[:1]) == uids
    new = ops.paste(design, ops.copies(design, uids), 0, 5 * MM)
    assert len(set(new + uids)) == 4 and design.board.tracks[1].y1 == 5 * MM
    assert design.board.graphics[0].style.mirror
    ops.delete(design, uids)
    assert not design.board.groups


def test_mounting_hole_and_text_moves(design):
    uid, = ops.add_mounting_hole(design, 3 * MM, 3 * MM)
    fp = ops.footprint(design, "H1")
    assert fp.pads[0].drill == 3_200_000 and fp.pads[0].kind == "npth" and fp.board_only
    with pytest.raises(ops.BoardError):
        ops.add_mounting_hole(design, 0, 0, 3 * MM, 2 * MM)
    r1 = ops.footprint(design, "R1")
    ops.turn(design, [r1.uid], 90)
    ops.move_field(design, r1.uid, "Reference", 10 * MM, 25 * MM)
    ref = model.find_field(r1, "Reference")
    assert place.apply(place.footprint_matrix(r1), ref.x, ref.y) == (10 * MM, 25 * MM)


def test_a_flipped_drawing_and_text_are_the_mirror_image():
    d = model.new_design("T")
    text, = ops.add_text(d, "R", 2 * MM, 3 * MM, angle=30)
    ops.flip(d, [text], about=(0, 0))
    one = d.board.graphics[0]
    assert (one.points[0], one.angle, one.style.mirror, one.layer) == ((-2 * MM, 3 * MM), 330, True, "B.SilkS")
