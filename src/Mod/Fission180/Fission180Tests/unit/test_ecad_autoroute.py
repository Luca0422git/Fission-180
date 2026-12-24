# SPDX-License-Identifier: LGPL-2.1-or-later
"""The autorouter (ecad/autoroute.py). On real boards: tools/fission180/ecad/try_autoroute.py."""

import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[2]), str(pathlib.Path(__file__).resolve().parents[1])]
import ecad_lamp  # noqa: E402
from fission180.ecad import autoroute, board_ops, connect, drc, model, place, store  # noqa: E402
from fission180.ecad.parts import packages  # noqa: E402
from fission180.ecad.units import MM  # noqa: E402


def errors(design):
    return [one.text for one in drc.check(design) if one.severity == "error" and one.rule != "unconnected_items"]


def bare_lamp():
    design = ecad_lamp.lamp()
    design.board.tracks.clear()
    design.board.vias.clear()
    return design


def crossed(count=4, wide=40):
    """Two rows of pins whose nets run in opposite order: every trace has to cross every other."""
    design = model.new_design("Crossed")
    board_ops.set_outline(design, board_ops.rectangle(0, 0, wide * MM, 30 * MM))
    for reference, x, turn in (("J1", 6, 1), ("J2", wide - 6, -1)):
        board_ops.place_footprint(design, packages.make("PinHeader_1x%02d_2.54mm" % count), x * MM, 15 * MM, reference=reference)
        fp = design.board.footprints[-1]
        for pad in fp.pads:
            number = int(pad.number) if turn > 0 else count + 1 - int(pad.number)
            pad.net = "N%d" % number
    design.board.nets = [""] + ["N%d" % n for n in range(1, count + 1)]
    return design


def test_the_lamp():
    design = bare_lamp()
    before = store.dump(design)
    made = autoroute.propose(design)
    assert not made.left and made.joined == made.asked == 3
    assert store.dump(design) == before  # (only a proposal)
    made.apply(design)
    assert connect.Connections(design.board).open_count == 0 and not errors(design)


def test_what_is_drawn_stays():
    design = bare_lamp()
    first = autoroute.propose(design, nets=["GND"])
    first.apply(design)
    kept = [one.to_dict() for one in design.board.tracks]
    autoroute.propose(design).apply(design)
    assert [one.to_dict() for one in design.board.tracks][: len(kept)] == kept
    assert connect.Connections(design.board).open_count == 0


def test_crossing_nets_use_both_sides():
    design = crossed()
    made = autoroute.propose(design)
    assert not made.left, made.words()
    made.apply(design)
    assert {one.layer for one in design.board.tracks} == {"F.Cu", "B.Cu"}
    assert connect.Connections(design.board).open_count == 0 and not errors(design)


def test_what_cannot_be_is_said():
    design = crossed(3)
    wall(design, 1)
    made = autoroute.propose(design, layers=["F.Cu"])
    assert not made.runs and [net for net, _a, _b in made.left] == ["N1", "N2", "N3"]
    assert made.left[0] == ("N1", "J1.1", "J2.3") and "Still open: N1, N2, N3." in made.words()
    assert len(made.spots) == 3 and made.tips[0] == "Let it use every layer." and "Something is in between" in made.tips[1]


def test_a_pad_with_no_way_out_is_named():
    design = crossed(2)
    fp = design.board.footprints[0]
    x, y = (round(v) for v in place.pad_position(fp, fp.pads[0]))
    zone = model.Zone(net="", layers=["F.Cu", "B.Cu"], outline=[[[(x - 4 * MM, y - 4 * MM), (x + 4 * MM, y - 4 * MM), (x + 4 * MM, y + 4 * MM), (x - 4 * MM, y + 4 * MM)]]])
    zone.keepout = {"tracks": True, "vias": True, "pads": False, "pour": True, "footprints": False}
    design.board.zones.append(zone)
    made = autoroute.propose(design)
    assert sorted(made.closed) == ["J1.1", "J1.2"] and len(made.tips) == 1 and "No trace gets out of J1.1, J1.2" in made.tips[0]


def test_it_can_be_stopped():
    made = autoroute.propose(crossed(8), stopped=lambda: True)
    assert made.stopped and len(made.left) == 8 and "run it again" in made.tips[0]


def wall(design, margin):
    zone = model.Zone(net="", layers=["F.Cu"], outline=[[[(18 * MM, -margin * MM), (22 * MM, -margin * MM), (22 * MM, 31 * MM), (18 * MM, 31 * MM)]]])
    zone.keepout = {"tracks": True, "vias": True, "pads": False, "pour": True, "footprints": False}
    design.board.zones.append(zone)


def test_no_trace_in_a_keep_out():
    design = crossed(2)
    wall(design, 1)
    made = autoroute.propose(design)
    made.apply(design)
    assert not made.left and connect.Connections(design.board).open_count == 0 and not errors(design)
    for one in design.board.tracks:
        assert one.layer == "B.Cu" or max(one.x1, one.x2) <= 18 * MM or min(one.x1, one.x2) >= 22 * MM


def test_no_trace_that_lies_in_a_keep_out_as_a_whole():
    """(it touches no line of it)"""
    design = crossed(2)
    for pad in design.board.footprints[0].pads:
        pad.net = "N1"
    design.board.footprints[1].pads[1].net = ""
    wall(design, 1)
    zone = design.board.zones[0]
    zone.layers, zone.outline = ["F.Cu", "B.Cu"], [[[(2 * MM, 8 * MM), (10 * MM, 8 * MM), (10 * MM, 22 * MM), (2 * MM, 22 * MM)]]]
    zone.keepout["vias"] = False
    done = autoroute.route(design)
    assert not errors(design) and not design.board.tracks and len(done.left) == 1
    zone.layers = ["F.Cu"]
    assert not autoroute.route(design).left and {one.layer for one in design.board.tracks} == {"B.Cu"} and not errors(design)


def test_two_vias_of_one_way_keep_their_distance():
    design = crossed(2)
    design.rules.hole_to_hole = MM // 2
    made = autoroute._Board(design, ["N1"], None, lambda net: 250_000)

    def way(apart):
        first, second = (20 * MM, 5 * MM), (20 * MM + apart, 5 * MM)
        return autoroute.Run("N1", [("B.Cu", [first, second])], [first, second], 250_000)

    drill = made.kind_of["N1"].drill
    assert autoroute._keeps_the_rules(made, way(drill + MM // 2)) and not autoroute._keeps_the_rules(made, way(drill + MM // 2 - 1000))


def test_the_assistant_hears_of_thinner_traces():
    from fission180.ecad import script_board

    design = crossed(3)
    board_ops.set_class(design, "Power", track=3 * MM)
    board_ops.assign_class(design, ["N2"], "Power")
    done = script_board.run(design, [{"do": "autoroute"}])
    assert min(one.width for one in design.board.tracks if one.net == "N2") < 3 * MM
    assert any("Thinner than their net class" in one and "N2" in one for one in done.notes), done.notes


def test_only_from_one_pad_to_another():
    design = bare_lamp()
    pads = {(fp.reference, pad.number): (fp, pad) for fp in design.board.footprints for pad in fp.pads}
    done = autoroute.route(design, ends=([pads["R1", "1"]], [pads["J1", "2"]]))
    assert done.uids and not done.left and {one.net for one in design.board.tracks} == {"Net-(J1-Pin_2)"}


def test_a_pour_joins_its_pads():
    design = crossed(3)
    board_ops.pour_from_outline(design, ["B.Cu"], "N2")
    done = autoroute.route(design)
    assert not done.left and not errors(design) and connect.Connections(design.board).open_count == 0
    assert "N2" not in {one.net for one in design.board.tracks}


def test_it_costs_more_where_a_pour_holds_a_pad():
    """(so that traces do not cut the spokes off: of five such pads on a real board two are left)"""
    from .test_ecad_route import board

    design = board((10, 14, "A"), (30, 14, "A"), (20, 15, "GND"))
    board_ops.set_outline(design, board_ops.rectangle(0, 0, 40 * MM, 30 * MM))

    def dear(x, y):
        made = autoroute._Board(design, ["A"], None, lambda net: 250_000)
        return made.past[0][round((y * MM - made.y0) / made.pitch) * made.columns + round((x * MM - made.x0) / made.pitch)]

    assert dear(20, 14.1) == 0
    board_ops.pour_from_outline(design, ["F.Cu"], "GND")
    assert dear(20, 14.1) == dear(20.9, 15) == autoroute.SPOKE and dear(20, 12) == dear(10, 13.1) == 0


def test_a_pour_that_new_traces_cut_off_a_pad_is_told_of():
    design = crossed(3)
    board_ops.pour_from_outline(design, ["B.Cu"], "N2")
    made = autoroute.propose(design)
    assert not made.starved and "cut into" not in made.words()
    first, asked = drc.check, []

    def check(what, only=None, **more):  # (such a place cannot be ordered: the rule check says there is one, once the traces are in)
        found = first(what, only=only, **more)
        if only == {"starved_thermal"} and what.board.tracks:
            asked.append(1)
            found.append(drc.Finding("starved_thermal", "error", "Pad 2 of J1 (N2) is held by 1 thermal spoke on B.Cu; 2 are needed."))
        return found

    drc.check = check
    try:
        done = autoroute.route(design)
    finally:
        drc.check = first
    assert asked and any("Pad 2 of J1 (N2) is held by 1" in one for one in done.notes)


def test_no_outline_is_said():
    design = bare_lamp()
    design.board.graphics.clear()
    try:
        autoroute.route(design)
    except autoroute.NoWay as problem:
        assert "outline" in str(problem)
    else:
        raise AssertionError("it routed a board without an outline")
