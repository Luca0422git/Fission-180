# SPDX-License-Identifier: LGPL-2.1-or-later
"""The netlist against kicad-cli 10's own answers: every expected line below is what `kicad-cli sch export netlist` said of the
same little sheet (worked out with tools/fission180/ecad/compare_netlist.py's demos and sheets like these)."""

import pytest

from fission180.ecad import model as m
from fission180.ecad import netlist

G = 1_270_000


def symbol(name, reference, pins, units=1, power=""):
    made = m.Symbol(name=name, library="T", units=units, power=power)
    for number, text, kind, x, y, *more in pins:
        made.pins.append(m.Pin(number, text, x * G, y * G, 0, 2 * G, kind, unit=more[0] if more else 0, hidden=len(more) > 1))
    m.set_field(made, "Reference", reference)
    m.set_field(made, "Value", name)
    return made


SYMBOLS = [
    symbol("R", "R", [("1", "", "passive", 0, 3), ("2", "", "passive", 0, -3)]),
    symbol("D", "D", [("1", "K", "passive", -3, 0), ("2", "A", "passive", 3, 0)]),
    symbol("GND", "#PWR", [("1", "", "power_in", 0, 0)], power="global"),
    symbol("LOC", "#PWR", [("1", "", "power_in", 0, 0)], power="local"),
    symbol(
        "IC", "U",
        [("1", "IN", "input", -3, 0), ("2", "OUT", "output", 3, 0), ("4", "IN", "input", -3, 2), ("7", "HP", "power_in", 0, 3, 0, True)],
    ),
    symbol(
        "MU", "U",
        [("1", "A", "input", -3, 0, 1), ("2", "Y", "output", 3, 0, 1), ("3", "A", "input", -3, 0, 2), ("4", "Y", "output", 3, 0, 2),
         ("6", "", "passive", 0, -3, 3)],
        units=3,
    ),
    symbol("SK", "U", [("[1,3-5]", "A", "passive", -3, 0), ("2", "B", "passive", 3, 0)]),
]


class Page:
    """Places by the grid step of 1.27 mm."""

    def __init__(self, paths, schematic=None, name="top.kicad_sch"):
        self.sheet = m.Sheet()
        self.paths = paths or ["/" + self.sheet.uid]
        self.all = schematic or m.Schematic(root=name, symbols={"T:" + s.name: s for s in SYMBOLS})
        self.all.sheets[name] = self.sheet

    def part(self, name, reference, x, y, unit=1, value=None):
        one = m.SheetSymbol("T:" + name, x=x * G, y=y * G, unit=unit)
        m.set_field(one, "Reference", reference)
        m.set_field(one, "Value", value or name)
        self.sheet.symbols.append(one)

    def r(self, reference, *names, x=0):
        """A resistor whose pin 2 carries the names: "l:X" local, "g:X" global, "s:X" sheet label, "P:X", "L:X" power."""
        x = x or 10 * (len(self.sheet.symbols) + 1)
        self.part("R", reference, x, 17)
        for one in names:
            kind, text = one.split(":", 1)
            if kind in "PL":
                self.part("GND" if kind == "P" else "LOC", "#PWR1", x, 20, value=text)
            else:
                self.label(text, x, 20, {"l": "local", "g": "global", "s": "sheet"}[kind])

    def label(self, text, x, y, kind="local"):
        self.sheet.labels.append(m.Label(kind, text, x * G, y * G))

    def wire(self, *spots, bus=False):
        for a, b in zip(spots, spots[1:]):
            self.sheet.wires.append(m.Wire([(a[0] * G, a[1] * G), (b[0] * G, b[1] * G)], bus))

    def dot(self, x, y):
        self.sheet.junctions.append(m.Junction(x * G, y * G))

    def cross(self, x, y):
        self.sheet.no_connects.append(m.NoConnect(x * G, y * G))

    def entry(self, x, y):
        self.sheet.entries.append(m.BusEntry(x * G, y * G, 2 * G, 2 * G))

    def inside(self, name, file, y, pins):
        box = m.SheetBox(name, file, 10 * G, y * G)
        box.pins = [m.SheetPin(text, "input", 10 * G, py * G) for text, py in pins]
        self.sheet.sheets.append(box)
        return Page([path + "/" + box.uid for path in self.paths], self.all, file)

    def nets(self, all=False):
        found = netlist.build(self.all).nets
        return {
            name: " ".join("%s.%s" % pin[:2] for pin in pins)
            for name, pins in found.items()
            if all or not (name.startswith("unconnected") and pins[0][0].startswith("R"))
        }


def test_what_touches():
    page = Page(None)
    page.part("R", "R1", 10, 17), page.wire((10, 20), (30, 20)), page.part("R", "R2", 20, 27), page.wire((20, 20), (20, 24))
    page.part("R", "R3", 50, 17), page.wire((50, 20), (70, 20)), page.part("R", "R4", 60, 27), page.wire((60, 20), (60, 24))
    page.dot(60, 20)
    page.part("R", "R5", 90, 17), page.wire((90, 20), (110, 20)), page.part("R", "R6", 100, 23)  # a pin on the middle
    page.part("R", "R7", 130, 17), page.wire((130, 20), (150, 20)), page.part("R", "R8", 140, 23), page.dot(140, 20)
    page.part("R", "R9", 10, 47), page.wire((10, 50), (30, 50)), page.label("AA", 20, 50)
    page.part("R", "R16", 130, 47), page.part("R", "R17", 130, 53)
    assert page.nets() == {"/AA": "R9.2", "Net-(R3-Pad2)": "R3.2 R4.1", "Net-(R7-Pad2)": "R7.2 R8.1", "Net-(R16-Pad2)": "R16.2 R17.1"}


@pytest.mark.parametrize(
    "names, found",
    [
        ("l:A g:B", "B"), ("P:XX g:ZZ", "ZZ"), ("L:P1 l:A1", "/P1"), ("L:A9 P:B9", "B9"), ("s:A8 l:Z8", "/Z8"), ("s:Z11 L:A11", "/A11"),
        ("P:ZZ12 P:B12 l:Z12", "B12"), ("l:b13 l:A13", "/A13"), ("l:a14 l:A14", "/A14"), ("l:x/y", "/x{slash}y"), ("l:D[0..3]", "/D[0..3]"),
    ],
)
def test_the_strongest_name(names, found):
    page = Page(None)
    page.r("R1", *names.split())
    assert page.nets() == {found: "R1.2"}


def test_same_names():
    page = Page(None)
    page.r("R1", "l:SIG"), page.r("R2", "g:SIG"), page.r("R3", "l:PW"), page.r("R4", "P:PW"), page.r("R5", "s:H"), page.r("R6", "l:H")
    page.r("R7", "l:X1", "g:ZZ1"), page.r("R8", "l:X1"), page.r("R9", "g:ZZ1", "g:AA1")
    assert page.nets() == {"SIG": "R1.2 R2.2", "PW": "R3.2 R4.2", "/H": "R5.2 R6.2", "AA1": "R7.2 R8.2 R9.2"}


def test_names_from_pins():
    page = Page(None)
    page.part("IC", "U2", 20, 60), page.part("IC", "U1", 40, 60), page.wire((23, 60), (37, 60))
    page.part("IC", "U3", 20, 80), page.part("R", "R51", 17, 75)  # on U3's pin 4: two pins are called IN
    page.part("MU", "U5", 10, 30), page.part("MU", "U5", 30, 30, 2), page.part("MU", "U5", 50, 30, 3)
    page.wire((13, 30), (27, 30)), page.part("R", "R2", 50, 36)
    page.part("SK", "U7", 60, 60), page.label("S", 57, 60)
    page.part("D", "D1", 100, 40), page.part("D", "D2", 106, 40), page.cross(103, 40)
    found = page.nets()
    assert found.pop("HP") == "U1.7 U2.7 U3.7"  # (a hidden supply pin names its net)
    assert found.pop("/S") == "U7.1 U7.3 U7.4 U7.5"
    assert {k: v for k, v in found.items() if k.startswith("Net")} == {
        "Net-(U2-OUT)": "U1.1 U2.2", "Net-(U5A-Y)": "U5.2 U5.3", "Net-(R2-Pad1)": "R2.1 U5.6", "Net-(R51-Pad2)": "R51.2 U3.4",
    }
    assert found["unconnected-(D1-A-Pad2)"] == "D1.2 D2.1" and found["unconnected-(U1-IN-Pad4)"] == "U1.4"
    assert found["unconnected-(U5B-Y-Pad4)"] == "U5.4"
    assert ("D1", "2") in netlist.build(page.all).no_connects


def test_a_cross_shows_in_the_kind_of_a_pin_that_is_alone_on_its_net():
    page = Page(None)
    page.part("R", "R1", 10, 17), page.cross(10, 20), page.part("R", "R2", 30, 17), page.cross(30, 20), page.part("R", "R3", 30, 23)
    found = netlist.build(page.all)
    kinds = {pin[:2]: pin[2] for pins in found.nets.values() for pin in pins}
    assert kinds["R1", "2"] == "passive+no_connect" and kinds["R2", "2"] == kinds["R1", "1"] == "passive"
    assert found.no_connects == {("R1", "2"), ("R2", "2"), ("R3", "1")}


def test_the_unit_on_the_lowest_page_stands_for_the_part():
    top = Page(None)
    a, b = top.inside("A", "a", 0, []), top.inside("B", "b", 40, [])
    a.part("MU", "U1", 0, 0, 1), b.part("MU", "U1", 0, 0, 3), b.part("MU", "U1", 20, 0, 2)
    for box, page in zip(top.sheet.sheets, ("10", "2")):
        box.pages[top.paths[0]] = page
    part = netlist.build(top.all).parts["U1"]
    assert part.sheet_name == "/B/" and part.path.endswith(b.sheet.symbols[1].uid) and len(part.paths) == 3


def test_sheets():
    top = Page(None)
    a = top.inside("A", "a", 10, [("OUT", 12), ("IO", 14), ("LOC", 16), ("GG", 18)])
    b = top.inside("B", "b", 40, [("OUT2", 42), ("IO", 44), ("ZZ", 46)])
    a.r("R10", "s:OUT", x=10), a.r("R11", "s:IO", "l:INNER", x=20), a.r("R12", "s:LOC", x=30), a.r("R13", "s:GG", "g:GLOB", x=40)
    a.r("R19", "l:SIG", x=100), a.r("R18", "l:ROOTL", x=110)
    b.r("R20", "s:OUT2", x=10), b.r("R21", "s:IO", x=20), b.r("R22", "s:ZZ", x=30)
    top.wire((10, 12), (5, 12), (5, 42), (10, 42)), top.wire((10, 14), (3, 14), (3, 44), (10, 44))
    top.wire((10, 16), (0, 16)), top.label("PARENT", 0, 16)
    top.r("R1", "g:SIG", x=130), top.r("R2", "l:ROOTL", x=140), top.r("R3", "l:ZZ", x=150)
    assert top.nets() == {
        "/A/OUT": "R10.2 R20.2", "/A/INNER": "R11.2 R21.2", "/PARENT": "R12.2", "GLOB": "R13.2", "/A/SIG": "R19.2", "/A/ROOTL": "R18.2",
        "/B/ZZ": "R22.2", "SIG": "R1.2", "/ROOTL": "R2.2", "/ZZ": "R3.2",
    }


def test_a_slash_in_the_name_of_a_sheet_is_no_level():
    top = Page(None)
    top.inside("mcu/usb", "a", 10, []).r("R1", "l:VBUS", x=10)
    assert top.nets() == {"/mcu{slash}usb/VBUS": "R1.2"}
    assert [use.name for use in netlist.uses(top.all)] == ["/", "/mcu/usb/"]


def test_buses():
    page = Page(None)

    def bus(y, name, names):
        page.wire((10, y), (60, y), bus=True)
        page.label(name, 10, y)
        for index, one in enumerate(names):
            x = 20 + 10 * index
            page.entry(x, y), page.wire((x + 2, y + 2), (x + 2, y + 5)), page.part("R", "R%d%d" % (y, index), x + 2, y + 8)
            page.label(one, x + 2, y + 5)

    bus(60, "P{A}", ["P.A", "A"])
    bus(80, "Q[0..3]", ["Q0", "Q3", "Q4"])
    bus(140, "Q[0..3]", ["Q0"])
    page.part("R", "R70", 100, 60), page.label("Q3", 100, 63)
    assert page.nets() == {"/P.A": "R600.1", "/A": "R601.1", "/Q0": "R800.1 R1400.1", "/Q3": "R70.2 R801.1", "/Q4": "R802.1"}


@pytest.mark.parametrize(
    "one, nets_one, two, nets_two, name, found",
    [
        ("D[0..2]", "D0 D1 D2", "E[2..0]", "E0 E1 E2", "", {"/A/D0": "R10.2 R20.2", "/A/D1": "R11.2 R21.2", "/A/D2": "R12.2 R22.2"}),
        ("D[0..2]", "D0 D1 D2", "D[1..3]", "D1 D2 D3", "", {"/A/D0": "R10.2 R20.2", "/A/D1": "R11.2 R21.2", "/A/D2": "R12.2 R22.2"}),
        ("X{A B C}", "X.A X.B X.C", "Y{C B A}", "Y.A Y.B Y.C", "",
         {"/A/X.A": "R10.2 R20.2", "/A/X.B": "R11.2 R21.2", "/A/X.C": "R12.2 R22.2"}),
        ("X{A B C}", "X.A X.B X.C", "Y{A B D}", "Y.A Y.B Y.D", "",
         {"/A/X.A": "R10.2 R20.2", "/A/X.B": "R11.2 R21.2", "/A/X.C": "R12.2", "/B/Y.D": "R22.2"}),
        ("D[0..2]", "D0 D1 D2", "E[4..6]", "E4 E5 E6", "Z[0..2]", {"/Z0": "R10.2 R20.2", "/Z1": "R11.2 R21.2", "/Z2": "R12.2 R22.2"}),
        ("D[0..2]", "D0 D1 D2", "E[0..5]", "E0 E1 E5", "D[0..5]",
         {"/D0": "R10.2 R20.2", "/D1": "R11.2 R21.2", "/D2": "R12.2", "/D5": "R22.2"}),
        ("X{A}", "X.A", "Y{ONE}", "Y.A", "", {"/A/X.A": "R10.2 R20.2"}),
    ],
)
def test_a_bus_through_two_sheets(one, nets_one, two, nets_two, name, found):
    top = Page(None)
    a, b = top.inside("A", "a", 10, [(one, 12)]), top.inside("B", "b", 40, [(two, 42)])
    a.sheet.bus_aliases["ONE"] = ["A"]
    top.wire((10, 12), (5, 12), (5, 42), (10, 42), bus=True)
    if name:
        top.label(name, 5, 20)
    for page, text, nets, letter in ((a, one, nets_one, "R1"), (b, two, nets_two, "R2")):
        page.wire((10, 60), (60, 60), bus=True), page.label(text, 10, 60, "sheet")
        for index, net in enumerate(nets.split()):
            page.r("%s%d" % (letter, index), "l:" + net, x=100 + 10 * index)
    assert top.nets() == found


def test_a_bus_names_its_nets_before_the_labels_on_the_wires():
    """(cynthion: the sheet that holds the wires' labels is not the one whose bus names the nets.)"""
    top = Page(None)
    a, b = top.inside("A", "a", 10, [("P{X}", 12)]), top.inside("B", "b", 40, [("P{X}", 42)])
    top.wire((10, 12), (5, 12), (5, 42), (10, 42), bus=True)
    a.wire((0, 0), (10, 0), bus=True), a.label("P{X}", 0, 0, "sheet")
    c = a.inside("C", "c", 0, [("Q{X}", 0)])
    for page, bus, net, name in ((b, "P{X}", "P.X", "R1"), (c, "Q{X}", "Q.X", "R2")):
        page.wire((10, 60), (60, 60), bus=True), page.label(bus, 10, 60, "sheet"), page.entry(98, 15)
        page.wire((60, 60), (60, 15), (98, 15), bus=True), page.wire((100, 17), (100, 20))
        page.r(name, "l:" + net, x=100)
    assert top.nets() == {"/A/P.X": "R1.2 R2.2"}


def test_a_hidden_supply_pin_is_weaker_than_a_supply_symbol():
    """(glasgow: AVDD is a hidden pin, VDDA the symbol.)"""
    for name, want in (("GND", "ZZ"), ("LOC", "HP")):
        page = Page(None)
        page.part("IC", "U1", 0, 0), page.part(name, "#PWR1", 0, -3, value="ZZ")
        assert list(page.nets(all=True)).count(want) == 1


def test_a_space_after_a_value_does_not_count():
    page = Page(None)
    page.part("R", "R1", 0, 0, value="10k ")
    assert netlist.build(page.all).parts["R1"].value == "10k"


def test_a_net_is_called_after_the_pin_not_after_the_function_it_was_given():
    """(glasgow: Net-(U5-~{FLT}), though the pin does PGTH.)"""
    page = Page(None)
    page.all.symbols["T:ALT"] = symbol("ALT", "U", [("4", "FLT", "output", 0, 3)])
    page.all.symbols["T:ALT"].pins[0].alternates.append(("PGTH", "input", "line"))
    page.part("ALT", "U1", 0, 0), page.part("R", "R1", 0, -6)
    page.sheet.symbols[0].alternates["4"] = "PGTH"
    (pins,) = (pins for name, pins in netlist.build(page.all).nets.items() if name == "Net-(U1-FLT)")
    assert ("U1", "4", "input", "PGTH") in [tuple(pin) for pin in pins]


def test_classes_from_the_sheet_and_lookups():
    page = Page(None)
    page.r("R1", "l:FAST", x=10)
    page.wire((10, 20), (40, 20))
    flag = m.Label("class", "", 30 * G, 20 * G)
    flag.fields.append(m.Field("Netclass", "Wide"))
    page.sheet.labels.append(flag)
    found = netlist.build(page.all)
    assert found.classes == {"/FAST": ["Wide"]}
    wire = page.sheet.wires[0].uid
    assert found.net_of(wire) == "/FAST" and wire in found.uids("/FAST") and found.net_of("nothing") == ""


def test_numbers_of_stacked_pins_and_units():
    assert netlist.pin_numbers("[1,3-5]") == ["1", "3", "4", "5"] and netlist.pin_numbers("[A1-A3]") == ["A1", "A2", "A3"]
    assert netlist.pin_numbers("7") == ["7"] and netlist.pin_numbers("[]") == ["[]"]
    assert [netlist.unit_letters(n) for n in (1, 26, 27, 52, 53)] == ["A", "Z", "AA", "AZ", "BA"]


def test_a_big_design_is_quick():
    """20 sheets with 200 parts each: well under two seconds, also on a busy machine."""
    import time

    top = Page(None)
    for n in range(20):
        page = top.inside("S%d" % n, "s%d" % n, 100 * n, [])
        for i in range(200):
            x, y = 10 * (i % 20), 40 * (i // 20)
            page.part("R", "R%d" % (n * 200 + i), x, y), page.wire((x, y + 3), (x, y + 10), (x + 10, y + 10), (x + 10, y + 33))
            if i % 3 == 0:
                page.label("N%d" % i, x, y + 5)
    start = time.process_time()
    found = netlist.build(top.all)
    assert len(found.parts) == 4000 and time.process_time() - start < 3
