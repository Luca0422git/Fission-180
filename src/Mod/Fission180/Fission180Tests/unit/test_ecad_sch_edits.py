# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawing a schematic, the later operations of sch_ops: net classes, another part in a part's place, breakouts, a sheet's name."""

import pytest

from fission180.ecad import board_ops, netlist, netrules, parts, sync
from fission180.ecad import model as m
from fission180.ecad import sch_ops as ops

G = 2_540_000


@pytest.fixture
def design():
    """J1 - R1 - D1, wired pin to pin."""
    made = m.Design(name="Lamp")
    made.schematic = m.Schematic(root="s.kicad_sch", sheets={"s.kicad_sch": m.Sheet(uid=m.new_uid())})
    for name, x, y, angle in (("Pin header 1x02", 20, 20, 0), ("Resistor 0805", 30, 15, 90), ("LED 0805", 40, 15, 180)):
        ops.place_part(made, name, x * G, y * G, angle=angle)
    for a, b in ((("J1", 1), ("R1", 1)), (("R1", 2), ("D1", 2)), (("D1", 1), ("J1", 2))):
        (x1, y1), (x2, y2) = (ops.pin_place(made, *one)[1:] for one in (a, b))
        ops.wire(made, [(x1, y1), (x2, y1), (x2, y2)])
    return made


def net_at(design, name, number):
    return netlist.build(design.schematic).pads[(name, str(number))]


def wire_at(design, name, number):
    spot = tuple(ops.pin_place(design, name, number)[1:])
    return next(one for one in ops.sheet_of(design).wires if spot in [tuple(p) for p in one.points])


def test_a_net_class_reaches_the_board_and_goes_again(design):
    sync.follow(design)
    uid = wire_at(design, "R1", 1).uid
    did = ops.net_class(design, uid, "Power")
    assert "new" in did.notes[0]
    net = net_at(design, "R1", 1)
    assert netlist.build(design.schematic).classes == {net: ["Power"]}
    sync.follow(design)
    assert netrules.NetRules(design.rules).classes(net) == ["Power", "Default"]
    did = ops.net_class(design, uid, "Signal")  # (the same flag, another word)
    assert not did.added and len([one for one in ops.sheet_of(design).labels if one.kind == "class"]) == 1
    sync.follow(design)
    assert design.rules.assignments == {net: ["Signal"]}
    ops.net_class(design, uid, "Default")
    assert not [one for one in ops.sheet_of(design).labels if one.kind == "class"]
    sync.follow(design)
    assert design.rules.assignments == {}
    assert "flagged_classes" not in design.extra


def test_a_renamed_net_keeps_its_class(design):
    sync.follow(design)
    net = net_at(design, "R1", 1)
    board_ops.set_class(design, "Wide", track=1_000_000)
    board_ops.assign_class(design, net, "Wide")
    sync.follow(design)
    assert design.rules.assignments == {net: ["Wide"]}  # (the person's own word at the board stays)
    ops.name_net(design, wire_at(design, "R1", 1).uid, "VIN")
    sync.follow(design)
    assert design.rules.assignments == {"VIN": ["Wide"]}


def test_nothing_changes_when_nothing_changed(design):
    sync.follow(design)
    ops.net_class(design, wire_at(design, "R1", 1).uid, "Power")
    sync.follow(design)
    again = sync.board_from_schematic(design)
    assert not again, again.texts


def test_the_flags_words_stand_beside_its_head(design):
    flag = ops.net_class(design, wire_at(design, "R1", 1).uid, "Power").added[0]
    words = flag.fields[0]
    assert words.y == flag.y - flag.length and words.x > flag.x and words.style.justify == "left"


def test_a_bus_has_no_class(design):
    ops.wire(design, [(60 * G, 20 * G), (60 * G, 40 * G)], bus=True)
    bus = next(one for one in ops.sheet_of(design).wires if one.bus)
    with pytest.raises(ops.NotPossible):
        ops.net_class(design, bus.uid, "Power")
    with pytest.raises(ops.NotPossible):
        ops.net_class(design, wire_at(design, "R1", 1).uid, "  ")


def test_another_part_in_its_place_keeps_the_nets(design):
    before = net_at(design, "R1", 1), net_at(design, "R1", 2)
    uid = ops.symbol_called(design, "R1")[0][2].uid
    ops.replace_part(design, uid, next(one for one in parts.library().parts if one.name == "Resistor 1206"))
    one = ops.symbol_called(design, "R1")[0][2]
    assert one.uid == uid and "1206" in m.field_value(one, "Footprint")
    assert (net_at(design, "R1", 1), net_at(design, "R1", 2)) == before


def test_a_net_breakout_names_the_open_pins(design):
    placed = ops.place_part(design, "Resistor 0805", 70 * G, 20 * G).thing
    ops.net_breakout(design, placed.uid)
    nets = netlist.build(design.schematic)
    assert all(nets.group_of(wire.uid) is not None for wire in ops.sheet_of(design).wires)
    assert not net_at(design, "R2", 1).startswith("unconnected-")


def test_a_bus_breakout_brings_the_members_out(design):
    ops.wire(design, [(60 * G, 20 * G), (60 * G, 40 * G)], bus=True)
    ops.label(design, "D[0..3]", 60 * G, 20 * G)
    bus = next(one for one in ops.sheet_of(design).wires if one.bus)
    ops.bus_breakout(design, bus.uid, 60 * G, 24 * G)
    here = ops.sheet_of(design)
    assert len(here.entries) == 4
    assert {"D0", "D1", "D2", "D3"} <= {one.text for one in here.labels}


def test_a_sheet_is_renamed_by_its_box(design):
    box = ops.add_sheet(design, "Power", 60 * G, 20 * G).thing
    ops.rename_sheet(design, box.uid, "Supply")
    assert box.name == "Supply"
