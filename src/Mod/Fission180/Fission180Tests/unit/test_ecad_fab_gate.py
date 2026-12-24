# SPDX-License-Identifier: LGPL-2.1-or-later
"""Files for a factory: what would make a dead board is said before they are saved (fab.look_over)."""

import pytest

from fission180.ecad import bom, drc, fab, fab_view, gerber, model as m, netlist, parts, positions, sch_ops, script_board, script_sch, swap_footprint, sync

MM = 1_000_000


def part(name, ref, nets, **more):
    return dict({"do": "place", "part": name, "ref": ref, "nets": nets}, **more)


LED = [
    part("Pin header 1x02", "J1", {"1": "+5V", "2": "GND"}),
    part("Resistor 0805", "R1", {"1": "+5V", "2": "LED_A"}, value="330"),
    part("LED 0805", "D1", {"A": "LED_A", "K": "GND"}),
]


@pytest.fixture(scope="module")
def routed():
    design = m.new_design("Lamp")
    script_sch.run(design, LED)
    script_board.run(design, [{"do": "outline", "size": [30, 20]}, {"do": "arrange"}, {"do": "autoroute"}])
    return design


@pytest.fixture
def lamp(routed):
    return routed.copy()


def on_board(design, reference):
    return next(one for one in design.board.footprints if one.reference == reference)


def symbol(design, reference):
    return next(one for one in design.schematic.top.symbols if m.field_value(one, "Reference") == reference)


def second(design, reference, called, footprint=None):
    """One more part like `reference`, on the sheet only."""
    one = symbol(design, reference).copy(fresh=True)
    one.x += 50 * MM
    m.set_field(one, "Reference", called)
    one.instances = {key: [called, 1] for key in one.instances}
    if footprint is not None:
        m.set_field(one, "Footprint", footprint)
    design.schematic.top.symbols.append(one)


def said(design):
    report = fab.make_all(design)[1]
    return " ".join(report.problems), " ".join(report.notes), report


def test_a_board_as_its_schematic_has_no_problems(lamp):
    assert said(lamp)[0] == "" and sync.differences(lamp) == []


def test_a_diode_the_other_way_round_than_in_the_schematic(lamp):
    one, two = on_board(lamp, "D1").pads[:2]
    one.number, two.number = two.number, one.number
    problems, _notes, report = said(lamp)
    assert "of D1 is on" in problems and report.differences == 2


def test_a_part_that_never_came_to_the_board(lamp):
    second(lamp, "R1", "R2", footprint="")
    sync.follow(lamp)
    assert "R2 (330) is in the schematic, but not on the board" in said(lamp)[0]


def test_two_parts_of_one_name(lamp):
    second(lamp, "R1", "R1")
    sync.follow(lamp)
    assert "Two parts of the schematic are called R1" in said(lamp)[0]


def test_another_package_than_the_parts_list_buys(lamp):
    m.set_field(symbol(lamp, "R1"), "Footprint", "Resistor_SMD:R_0402_1005Metric")
    assert "R1 is a" in said(lamp)[0] and "asks for R_0402_1005Metric" in said(lamp)[0]


def test_another_value_is_a_note(lamp):
    m.set_field(on_board(lamp, "R1"), "Value", "33")
    problems, notes, _report = said(lamp)
    assert problems == "" and "R1: the value is 33 and the schematic says 330" in notes


def test_a_supply_that_nothing_feeds():
    design = m.new_design("Blink")
    script_sch.run(design, [
        part("Pin header 1x02", "J1", {"1": "+5V", "2": "GND"}),
        part("NE555 SOIC-8", "U1", {"8": "VCC", "4": "VCC", "1": "GND"}), part("Capacitor 0603", "C1", {"1": "VCC", "2": "GND"})])
    assert "Nothing feeds VCC: " in said(design)[0]


def short(design):
    """The first track of a net, twenty times as wide."""
    design.board.tracks[0].width = 6 * MM


def test_a_short_counts_whatever_the_project_calls_it(lamp):
    short(lamp)
    lamp.rules.severities = {rule: "warning" for rule in drc.SEVERITIES}
    assert "The rule check finds" in said(lamp)[0]


def test_rules_that_are_off_are_named(lamp):
    lamp.rules.severities["clearance"] = "ignore"
    assert "not looked for: clearance" in said(lamp)[1]


def test_accepted_errors_are_told_of(lamp):
    short(lamp)
    lamp.rules.exclusions = [one.key() for one in drc.check(lamp)]
    problems, notes, report = said(lamp)
    assert "The rule check finds" not in problems and report.rule_errors == 0 and "somebody accepted" in notes


def test_an_accepted_error_that_got_worse_counts_again(lamp):
    lamp.board.tracks[0].width = 100_000
    lamp.rules.track = 200_000
    for one in drc.check(lamp):
        drc.accept(lamp.rules, one)
    assert "The rule check finds" not in said(lamp)[0]
    lamp.board.tracks[0].width = 40_000
    assert "Accepted at 0.1 mm, now 0.04 mm" in said(lamp)[0] and said(lamp)[2].rule_errors == 1


def test_the_window_and_the_assistant_get_the_same(lamp):
    second(lamp, "R1", "R2", footprint="")
    order = fab_view.Order(lamp, "Lamp")
    order.look_over()
    report = order.files()[1]
    assert report.differences == 1 and "R2 (330)" in " ".join(report.problems)


def test_a_hole_that_is_not_drilled_and_vias_few_makers_make(lamp):
    on_board(lamp, "R1").pads[0].drill = 400_000
    lamp.board.vias.append(m.Via(2 * MM, 2 * MM, kind="micro", net="GND"))
    notes = said(lamp)[1]
    assert "Pad 1 of R1 has a hole" in notes and "do not go through the whole board" in notes


@pytest.mark.parametrize("name, said_of_it", [("SDA ", "blanks"), ("S DA", "blanks"), ("S\u200bDA", "not seen"), ("sda", "case")])
def test_a_name_that_only_looks_the_same(name, said_of_it):
    design = m.new_design("Bus")
    script_sch.run(design, [part("Resistor 0805", ref, {"1": net, "2": "GND"}) for ref, net in (("R1", "SDA"), ("R2", "SDA"), ("R3", "SCL"), ("R4", "SCL"))])
    for label in design.schematic.top.labels:
        if label.text == "SCL":
            label.text = name
    assert said_of_it in said(design)[1]


def test_a_mistyped_name():
    design = m.new_design("Bus")
    script_sch.run(design, [part("Resistor 0805", ref, {"1": net, "2": "GND"}) for ref, net in (("R1", "SDA"), ("R2", "SDL"))])
    assert "goes to one pin only" in said(design)[1]


def away(lamp):
    on_board(lamp, "R1").x += 100 * MM


def in_a_cut_out(lamp):
    one = on_board(lamp, "R1")
    lamp.board.graphics.append(m.Graphic("rect", [(one.x - 3 * MM, one.y - 3 * MM), (one.x + 3 * MM, one.y + 3 * MM)], 100_000, layer="Edge.Cuts"))


def no_width(lamp):
    lamp.board.tracks[0].width = 0


def no_size(lamp):
    on_board(lamp, "R1").pads[0].width = 0


def covered(lamp):
    pad = on_board(lamp, "R1").pads[0]
    pad.layers = [one for one in pad.layers if not one.endswith(".Mask")]


@pytest.mark.parametrize("change, words", [
    (away, "R1: pads lie beside the board"), (in_a_cut_out, "R1: pads lie beside the board or in a cut-out"),
    (no_width, "1 track has no width"), (no_size, "size is 0: pad 1 of R1"), (covered, "Under the solder mask, so nothing can be soldered to it: pad 1 of R1")])
def test_what_a_factory_would_make_without_a_word(lamp, change, words):
    change(lamp)
    assert words in said(lamp)[0]


def test_two_layers_of_one_name_are_two_files():
    design = m.new_design("T", 4)
    for layer in design.board.layers:
        if layer.name in ("In1.Cu", "In2.Cu"):
            layer.title = "GND" if layer.name == "In1.Cu" else "Gnd"
    made = gerber.files(design, gerber.Options(protel=False))
    assert len(made) == len(gerber.default_layers(design.board)) + 1


def test_a_transistor_in_a_package_with_another_order_of_pins():
    design = m.new_design("T")
    script_sch.run(design, [part("2N3904", "Q1", {"1": "GND", "2": "B", "3": "C"}), part("MMBT3904", "Q2", {"1": "B", "2": "GND", "3": "C"})])
    assert "Look into the data sheet" not in said(design)[1]
    swap_footprint.replace(design, [on_board(design, "Q1").uid], parts.footprint("SOT-23"))
    notes = said(design)[1]
    assert "Q1 (2N3904) is in the package SOT-23; the order of its pins was compared for TO-92 only" in notes and "Q2 (" not in notes


def test_a_chip_whose_supply_pins_are_not_drawn():
    design = m.new_design("T")
    script_sch.run(design, [part("LM358 SOIC-8", "U1", {"3": "A", "1": "B", "2": "B"})])
    assert "Unit C of U1 has power pins and is not on a sheet" in said(design)[0]


def test_a_short_does_not_hide_behind_other_errors(lamp):
    one = on_board(lamp, "J1")
    on_board(lamp, "D1").x, on_board(lamp, "D1").y = one.x, one.y  # (their courtyards overlap, and more)
    short(lamp)
    line = next(text for text in said(lamp)[2].problems if text.startswith("The rule check"))
    assert "the worst one: A short:" in line and "courtyards overlap" in line and " shorting items" in line


def test_a_part_that_does_not_belong_on_the_board_is_told_of(lamp):
    symbol(lamp, "R1").on_board = False
    assert "R1 is on the board; the schematic says it does not belong there." in said(lamp)[1]


def test_a_box_says_it_for_all_that_is_inside():
    """(KiCad's netlist does the same. The parts list always did; the board and the placing file did not.)"""
    design = m.new_design("T")
    kinds = ("fitted", "in_bom", "on_board", "in_simulation")
    for index, kind in enumerate(kinds):
        file = kind + ".kicad_sch"
        design.schematic.sheets[file] = m.Sheet()
        sch_ops.place_part(design, "Resistor 0805", 0, 0, sheet=file)
        setattr(sch_ops.add_sheet(design, kind, 50 * MM * index, 0, file=file).added[0], kind, False)
    nets = netlist.build(design.schematic)
    assert [[getattr(one, kind) for kind in kinds[:3]] for one in nets.parts.values()] == [
        [False, True, True], [True, False, True], [True, True, False], [True, True, True]]
    sync.board_from_schematic(design).apply()
    placed = {one.reference for one in positions.rows(design, positions.Options(unfitted=False))}
    assert placed == {"R3", "R5"} and {one.reference for one in bom.parts(design) if one.fitted and one.on_board} == placed


def test_several_outlines_are_told_of(lamp):
    assert "separate outlines" not in said(lamp)[1]
    for size in (10, 0.5):  # (a second board; a small ring that was forgotten)
        x = (40 + size) * MM
        lamp.board.graphics.append(m.Graphic("rect", [(40 * MM, 0), (int(x), int(size * MM))], 50_000, layer="Edge.Cuts"))
        assert "There are 2 separate outlines (30 x 20 mm, %g x %g mm)" % (size, size) in said(lamp)[1]
        lamp.board.graphics.pop()
