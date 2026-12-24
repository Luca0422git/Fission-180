# SPDX-License-Identifier: LGPL-2.1-or-later
"""The electrical rule check: what is expected here is what kicad-cli 10 said of the same little sheets (compare_erc.py)."""

import pytest

from fission180.ecad import advice, erc
from fission180.ecad import model as m
from Fission180Tests.unit.test_ecad_netlist import G, Page, symbol

PINS = [symbol("P_" + kind, "U", [("1", "X", kind, 0, 0)]) for kind in erc.KINDS]
DUAL = symbol(
    "DUAL", "U",
    [("1", "A", "input", -3, 0, 1), ("2", "Y", "output", 3, 0, 1), ("3", "A", "input", -3, 0, 2), ("4", "Y", "output", 3, 0, 2),
     ("5", "V", "power_in", 0, 3, 3), ("6", "B", "bidirectional", 0, -3, 3)],
    units=3,
)
SHARE = symbol("SHARE", "U", [("9", "EN", "passive", 0, 3, 0), ("1", "A", "passive", -3, 0, 1), ("2", "A", "passive", -3, 0, 2)], units=2)
TWICE = symbol("TWICE", "U", [("1", "A", "output", 0, 0), ("2", "A", "output", 0, 0)])
GROUND = symbol("GROUND", "U", [("1", "GND", "power_in", 0, 0), ("2", "GNDA", "power_in", 9, 0)])
FLAG = symbol("FLAG", "#FLG", [("1", "", "power_out", 0, 0)], power="global")


class Sheet(Page):
    def __init__(self, paths=None, schematic=None, name="top.kicad_sch"):
        super().__init__(paths, schematic, name)
        for one in PINS + [DUAL, SHARE, TWICE, GROUND, FLAG]:
            self.all.symbols["T:" + one.name] = one
        self.count = 0

    def pin(self, kind, x, y):
        self.count += 1
        self.part("P_" + kind, "U%d" % self.count, x, y)

    def row(self, *kinds, y=0):
        """Pins 4 steps from one another on one net."""
        for index, kind in enumerate(kinds):
            self.pin(kind, 4 * index, y)
            if index:
                self.wire((4 * index - 4, y), (4 * index, y))

    def check(self, **rules):
        design = m.Design(schematic=self.all)
        for name, value in rules.items():
            setattr(design.rules, name, value)
        return erc.check(design)

    def rules(self, **rules):
        return sorted(one.rule for one in self.check(**rules))


def said(draw, **rules):
    page = Sheet()
    draw(page)
    return page.rules(**rules)


def test_every_pair_of_pins():
    """The whole table, as kicad-cli reports it: pairs that meet, and who drives an input and a supply pin."""
    for i, one in enumerate(erc.KINDS):
        for j, two in enumerate(erc.KINDS[: i + 1]):
            page = Sheet()
            page.row(one, two)
            found = {f.rule: f.severity for f in page.check()}
            both = {one, two}
            want = {}
            if "no_connect" in both:
                want["no_connect_connected"] = "warning"
                if both == {"no_connect"}:
                    want["wire_dangling"] = "error"
                elif "free" not in both:
                    want["pin_not_connected"] = "error"
            elif erc.PIN_MAP[i][j]:
                want["pin_to_pin"] = ("warning", "error")[erc.PIN_MAP[i][j] - 1]
            if "power_in" in both and "power_out" not in both:
                want["power_pin_not_driven"] = "error"
            if both in ({"input", "input"}, *({"input", other} for other in ("free", "unspecified", "open_collector", "open_emitter", "no_connect"))):
                want["pin_not_driven"] = "error"
            assert found == want, both
            assert erc.PIN_MAP[i][j] == erc.PIN_MAP[j][i]


@pytest.mark.parametrize(
    "kinds, pairs",
    [
        ("output output output", ["U1.1 U2.1", "U2.1 U3.1"]),
        ("output power_out output", ["U1.1 U2.1", "U3.1 U2.1"]),
        ("open_collector open_collector output", ["U1.1 U3.1", "U2.1 U3.1"]),
        ("unspecified input unspecified passive", ["U1.1 U2.1", "U3.1 U2.1"]),
    ],
)
def test_each_pin_is_named_once_with_its_nearest_enemy(kinds, pairs):
    page = Sheet()
    page.row(*kinds.split())
    assert sorted(f.about for f in page.check() if f.rule == "pin_to_pin") == pairs


def test_the_second_name_is_the_first_other_one():
    page = Sheet()
    page.row("passive", "passive")
    [page.label(text, x, 0) for x, text in ((1, "C3"), (2, "C1"), (3, "C2"))]
    (one,) = page.check()
    assert one.items == [page.sheet.labels[1].uid, page.sheet.labels[0].uid]


CASES = {
    # pins and crosses
    "a pin alone": (lambda p: p.pin("passive", 0, 0), "pin_not_connected"),
    "a pin that may stay open": (lambda p: (p.pin("free", 0, 0), p.pin("no_connect", 9, 0)), ""),
    "a cross on it": (lambda p: (p.pin("power_in", 0, 0), p.cross(0, 0)), ""),
    "a cross at the end of its wire": (lambda p: (p.pin("passive", 0, 0), p.wire((0, 0), (6, 0)), p.cross(6, 0)), ""),
    "a cross on two pins": (lambda p: (p.row("passive", "passive"), p.cross(4, 0)), "no_connect_connected"),
    "a cross on a pin with a supply": (
        lambda p: (p.pin("passive", 0, 0), p.wire((0, 0), (6, 0)), p.part("GND", "#PWR1", 6, 0), p.cross(0, 0)), "no_connect_connected"),
    "a cross on nothing": (lambda p: p.cross(0, 0), "no_connect_dangling"),
    "a cross on the middle of a wire": (lambda p: (p.row("passive", "passive"), p.cross(2, 0)), "no_connect_dangling"),
    "a supply symbol alone": (lambda p: p.part("GND", "#PWR1", 0, 0), "pin_not_connected power_pin_not_driven"),
    "a supply symbol on a part": (lambda p: (p.pin("passive", 0, 0), p.part("GND", "#PWR1", 0, 0)), "power_pin_not_driven"),
    "and a flag": (lambda p: (p.pin("power_in", 0, 0), p.part("GND", "#PWR1", 0, 0), p.part("FLAG", "#FLG1", 0, 0)), ""),
    "inputs only": (lambda p: p.row("input", "input", "input"), "pin_not_driven"),
    "two supply pins": (lambda p: p.row("power_in", "passive", "power_in"), "power_pin_not_driven"),
    "a cross on a wire with a name": (lambda p: (p.wire((0, 0), (4, 0)), p.cross(0, 0), p.label("A", 4, 0)), "label_dangling"),
    "two pins of one part at one place": (lambda p: p.part("TWICE", "U9", 0, 0), "pin_not_connected"),
    "two supply symbols of a name": (lambda p: [p.part("GND", "#PWR%d" % x, x, 0) for x in (1, 9)],
                                     "pin_not_connected pin_not_connected power_pin_not_driven"),
    "a ground pin on another net": (
        lambda p: (p.part("GROUND", "U9", 0, 0), p.part("GND", "#PWR1", 0, 0, value="AGND"), p.label("VEE", 9, 0)),
        "ground_pin_not_ground isolated_pin_label power_pin_not_driven power_pin_not_driven"),
    # labels
    "a label with one pin": (lambda p: (p.pin("passive", 0, 0), p.label("A", 0, 0)), "isolated_pin_label"),
    "a label on nothing": (lambda p: p.label("A", 0, 0), "label_dangling"),
    "a global label on nothing": (lambda p: p.label("A", 0, 0, "global"), "label_dangling"),
    "a label on two pins far apart": (lambda p: [(p.pin("passive", x, 0), p.label("A", x, 0)) for x in (0, 9)], ""),
    "one with a pin, one without": (lambda p: (p.pin("passive", 0, 0), p.label("A", 0, 0), p.label("A", 9, 0)), "label_dangling"),
    "a label where wires cross": (
        lambda p: (p.row("passive", "passive"), p.wire((2, -4), (2, 4)), p.pin("passive", 2, 4), p.pin("passive", 2, -4), p.label("A", 2, 0)),
        "label_multiple_wires",
    ),
    # wires
    "a wire alone": (lambda p: p.wire((0, 0), (6, 0)), "unconnected_wire_endpoint unconnected_wire_endpoint wire_dangling"),
    "a wire to nowhere": (lambda p: (p.pin("passive", 0, 0), p.wire((0, 0), (6, 0))), "pin_not_connected unconnected_wire_endpoint"),
    "off the grid": (lambda p: (p.pin("passive", 0.5, 0), p.pin("passive", 4, 0), p.wire((0.5, 0), (4, 0))), "endpoint_off_grid endpoint_off_grid"),
    "a pin on a wire": (lambda p: (p.row("passive", "passive"), p.pin("passive", 2, 0)), "pin_not_connected pin_on_wire"),
    "a pin on a wire with a dot": (lambda p: (p.row("passive", "passive"), p.pin("passive", 2, 0), p.dot(2, 0)), ""),
    "a drawn line": (
        lambda p: (p.row("passive", "passive"), p.sheet.graphics.append(m.Graphic("line", [(0, 0), (0, 9 * G)]))), "line_on_pin"),
    # names
    "two names": (lambda p: (p.row("passive", "passive"), p.label("A", 1, 0), p.label("B", 2, 0), p.label("C", 3, 0)), "multiple_net_names"),
    "one name, here and everywhere": (
        lambda p: (p.row("passive", "passive"), p.label("A", 0, 0), p.row("passive", "passive", y=9), p.label("A", 0, 9, "global")),
        "same_local_global_label"),
    "alike": (lambda p: (p.row("passive", "passive"), p.label("Ab", 0, 0), p.row("passive", "passive", y=9), p.label("AB", 0, 9)), "similar_labels"),
    # parts
    "one unit of three": (
        lambda p: (p.part("DUAL", "U9", 0, 0), p.cross(-3, 0), p.cross(3, 0)),
        "missing_bidi_pin missing_input_pin missing_power_pin missing_unit"),
    "a shared pin on two nets": (
        lambda p: [(p.part("SHARE", "U9", x, 0, u), p.cross(x - 3, 0), p.row("passive", "passive", y=30 * u), p.label("N%d" % u, 0, 30 * u),
                    p.label("N%d" % u, x, -3)) for u, x in ((1, 0), (2, 20))],
        "different_unit_net"),
    "two of a name": (lambda p: [p.part("P_free", "U9", x, 0) for x in (0, 9)], "duplicate_reference"),
    "no number": (lambda p: p.part("P_free", "U?", 0, 0), "unannotated"),
    "an unknown variable": (lambda p: p.part("P_free", "U9", 0, 0, value="${NOTHING}"), "unresolved_variable"),
    "an unknown variable in a text": (lambda p: p.sheet.graphics.append(m.Graphic("text", [(0, 0)], text="by ${NOBODY}")), "unresolved_variable"),
    "KiCad's own variables": (lambda p: p.sheet.graphics.append(m.Graphic("text", [(0, 0)], text="${TITLE} ${#} ${R9:Value}")), ""),
    "a footprint of no library": (
        lambda p: (p.part("P_free", "U9", 0, 0), m.set_field(p.sheet.symbols[0], "Footprint", "Nowhere:Nothing")), "footprint_link_issues"),
    "a known variable": (lambda p: p.part("P_free", "U9", 0, 0, value="${Footprint}"), ""),
    # buses
    "a net that is not of the bus": (
        lambda p: (p.wire((0, 0), (20, 0), bus=True), p.label("D[0..3]", 0, 0), p.entry(4, 0), p.wire((6, 2), (6, 5)), p.pin("passive", 6, 5), p.pin("passive", 6, 5),
                   p.label("D7", 6, 2)),
        "net_not_bus_member"),
    "a net of the bus": (
        lambda p: (p.wire((0, 0), (20, 0), bus=True), p.label("D[0..3]", 0, 0), p.entry(4, 0), p.wire((6, 2), (6, 5)), p.pin("passive", 6, 5), p.pin("passive", 6, 5),
                   p.label("D3", 6, 2)),
        ""),
    "a net's name on a bus": (lambda p: (p.wire((0, 0), (20, 0), bus=True), p.label("D", 0, 0)), "bus_to_net_conflict label_dangling"),
    "a bus's name on a wire": (lambda p: (p.row("passive", "passive"), p.label("D[0..3]", 2, 0)), "bus_to_net_conflict"),
    "a wire on a bus": (
        lambda p: (p.wire((0, 0), (20, 0), bus=True), p.wire((9, 0), (9, 9)), p.pin("passive", 9, 9), p.pin("passive", 9, 9)),
        "unconnected_wire_endpoint"),
    "a wire and a bus with a dot": (
        lambda p: (p.wire((0, 0), (20, 0), bus=True), p.wire((9, 0), (9, 9)), p.pin("passive", 9, 9), p.pin("passive", 9, 9), p.dot(9, 0)),
        "bus_to_net_conflict"),
    "a name that leaves a bus and goes nowhere": (
        lambda p: (p.wire((0, 0), (20, 0), bus=True), p.label("D[0..3]", 0, 0), p.entry(4, 0), p.wire((6, 2), (6, 5)), p.label("D3", 6, 3)),
        "label_dangling unconnected_wire_endpoint"),
    "a bus entry off the grid": (
        lambda p: (p.wire((0, 0), (20, 0), bus=True), p.label("D[0..3]", 0, 0), p.entry(4.5, 0), p.wire((6.5, 2), (7, 5)), p.label("D3", 7, 5),
                   p.pin("passive", 7, 5), p.pin("passive", 7, 5)),
        "endpoint_off_grid endpoint_off_grid endpoint_off_grid"),
    "ground on a wire that leaves a bus": (
        lambda p: (p.wire((0, 0), (20, 0), bus=True), p.label("D[0..3]", 0, 0), p.entry(4, 0), p.wire((6, 2), (6, 5)), p.pin("passive", 6, 5),
                   p.part("GND", "#PWR1", 6, 5)),
        "power_pin_not_driven"),
    "a net that leaves a bus twice": (
        lambda p: (p.wire((0, 0), (40, 0), bus=True), p.label("D[0..3]", 0, 0),
                   [(p.entry(x, 0), p.wire((x + 2, 2), (x + 2, 5)), p.pin("passive", x + 2, 5), p.label("D7", x + 2, 2)) for x in (4, 24)]),
        "net_not_bus_member"),
}  # fmt: skip


@pytest.mark.parametrize("name", CASES)
def test_case(name):
    draw, want = CASES[name]
    assert said(draw) == want.split()


def test_sheets():
    top = Sheet()
    a = top.inside("A", "a", 0, [("X", 2), ("GONE", 4)])
    a.r("R1", "s:X", x=10), a.r("R2", "s:LOST", x=30)
    found = top.check()
    texts = sorted("%s %s" % (f.rule, erc.sheet_name(m.Design(schematic=top.all), f.sheet)) for f in found if not f.about.startswith("R"))
    assert texts == ["hier_label_mismatch /", "hier_label_mismatch /A/", "isolated_pin_label /A/", "isolated_pin_label /A/", "pin_not_connected /",
                     "pin_not_connected /"]  # fmt: skip
    top.inside("a", "b", 40, [])
    assert "duplicate_sheet_names" in top.rules()


def test_severities_the_table_and_what_was_accepted():
    page = Sheet()
    page.row("output", "output")
    page.pin("passive", 0, 30)
    found = page.check()
    assert [f.rule for f in found] == ["pin_not_connected", "pin_to_pin"] and all(f.severity == "error" for f in found)
    assert found[0].text == "Pin 1 (X) of U3 is not connected." and found[0].place == (0, 30 * G)
    assert page.rules(erc_severities={"pin_not_connected": "ignore"}) == ["pin_to_pin"]
    assert page.rules(pin_map=[[0] * 12] * 12) == ["pin_not_connected"]
    after = page.check(exclusions=[found[0].key()])
    assert [f.rule for f in after] == ["pin_to_pin"] and [f.rule for f in after.accepted] == ["pin_not_connected"]
    page.sheet.symbols[2].x += 3 * G  # (it stays accepted when the part is moved)
    assert len(page.check(exclusions=[found[0].key()]).accepted) == 1
    pin = page.sheet.symbols[2].pin_uids["1"] = m.new_uid()  # as KiCad writes it into the project file
    assert len(page.check(project={"erc": {"erc_exclusions": ["pin_not_connected|1|2|%s|%s" % (pin, "0" * 8 + "-0000-0000-0000-" + "0" * 12)]}}).accepted) == 1


def test_two_pins_of_one_part_are_two_findings():
    page = Sheet()
    page.part("R", "R1", 0, 0)
    one, two = page.check()
    assert one.items == two.items == [page.sheet.symbols[0].uid] and one.key() != two.key()


def test_every_rule_has_a_severity_and_none_is_forgotten():
    assert not set(erc.SEVERITIES) & set(erc.NOT_CHECKED)
    assert set(erc.SEVERITIES.values()) <= {"error", "warning", "ignore"}
    assert all(advice.words(rule) for rule in erc.SEVERITIES if rule not in ("four_way_junction", "single_global_label"))
