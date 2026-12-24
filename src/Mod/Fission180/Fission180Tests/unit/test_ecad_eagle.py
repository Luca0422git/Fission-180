# SPDX-License-Identifier: LGPL-2.1-or-later
"""EAGLE's files (fission180/ecad/eagle*.py). The files here are written by hand after EAGLE's published eagle.dtd; how whole designs of
others come out is checked by tools/fission180/ecad/compare_eagle.py (docs/fission180/dev/tracks/electronics-eagle.md)."""

import math

import pytest

from fission180.ecad import drc, eagle, eagle_lib, eagle_xml, items, model, netlist, place, sync
from fission180.ecad.units import nm

HEAD = '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE eagle SYSTEM "eagle.dtd">\n<eagle version="7.7.0"><drawing>%s</drawing></eagle>'
LAYERS = '<layers><layer number="1" name="Top" color="4" fill="1"/><layer number="16" name="Bottom" color="1" fill="1"/>' \
    '<layer number="150" name="Notes" color="1" fill="1"/></layers>'

PACKAGES = """
<package name="R0603"><description>&lt;b&gt;Resistor&lt;/b&gt;&lt;br&gt;0603</description>
 <smd name="1" x="-0.85" y="0" dx="1" dy="1.1" layer="1"/><smd name="2" x="0.85" y="0" dx="1" dy="1.1" layer="1" roundness="50"/>
 <text x="-0.889" y="0.762" size="1.27" layer="25" ratio="10">&gt;NAME</text>
 <text x="-0.889" y="-2.032" size="1.27" layer="27">&gt;VALUE</text>
 <wire x1="-0.5" y1="0.3" x2="0.5" y2="0.3" width="0.15" layer="21"/><wire x1="-0.5" y1="0" x2="0.5" y2="0" width="0.1" layer="51" curve="-180"/>
 <rectangle x1="-0.2" y1="-0.1" x2="0.2" y2="0.1" layer="35" rot="R45"/>
 <wire x1="-1" y1="-1" x2="1" y2="-1" width="0" layer="39"/><wire x1="1" y1="-1" x2="1" y2="1" width="0" layer="39"/>
 <wire x1="1" y1="1" x2="-1" y2="1" width="0" layer="39"/><wire x1="-1" y1="1" x2="-1" y2="-1" width="0" layer="39"/></package>
<package name="DIL"><pad name="1" x="-3.81" y="-2.54" drill="0.8" shape="square"/><pad name="2" x="-1.27" y="-2.54" drill="0.8"/>
 <pad name="3" x="1.27" y="-2.54" drill="0.8" diameter="2" shape="octagon"/><pad name="4" x="3.81" y="-2.54" drill="0.8" shape="long" rot="R90"/>
 <pad name="5" x="3.81" y="2.54" drill="0.8" shape="offset" rot="R90" stop="no"/><pad name="6" x="1.27" y="2.54" drill="0.8"/>
 <pad name="7" x="-1.27" y="2.54" drill="0.8"/><pad name="8" x="-3.81" y="2.54" drill="0.8"/>
 <hole x="0" y="0" drill="1.5"/><polygon width="0.2" layer="41"><vertex x="-1" y="-1"/><vertex x="1" y="-1"/><vertex x="1" y="1"/></polygon>
 <text x="0" y="4" size="1" layer="25" align="center">&gt;name</text></package>"""

SYMBOLS = """
<symbol name="R"><wire x1="-2.54" y1="-0.889" x2="2.54" y2="-0.889" width="0.254" layer="94"/>
 <text x="-3.81" y="1.4986" size="1.778" layer="95">&gt;NAME</text><text x="-3.81" y="-3.302" size="1.778" layer="96">&gt;VALUE</text>
 <pin name="1" x="-5.08" y="0" visible="off" length="short" direction="pas" swaplevel="1"/>
 <pin name="2" x="5.08" y="0" visible="off" length="short" direction="pas" swaplevel="1" rot="R180"/></symbol>
<symbol name="GND"><wire x1="-1.905" y1="0" x2="1.905" y2="0" width="0.254" layer="94"/><text x="-2.54" y="-2.54" size="1.778" layer="96">&gt;VALUE</text>
 <pin name="GND" x="0" y="2.54" visible="off" length="short" direction="sup" rot="R270"/></symbol>
<symbol name="OP"><circle x="0" y="0" radius="1" width="0" layer="94"/><text x="2" y="2" size="1.778" layer="95">&gt;NAME</text>
 <pin name="+" x="-5.08" y="2.54" length="short" direction="in"/><pin name="-" x="-5.08" y="-2.54" length="short" direction="in" function="dot"/>
 <pin name="!OUT" x="5.08" y="0" length="short" direction="out" rot="R180"/></symbol>
<symbol name="PWR"><pin name="V+" x="0" y="5.08" direction="pwr" length="short" rot="R270"/><pin name="GND" x="0" y="-5.08" direction="pwr" length="short" rot="R90"/></symbol>"""

SETS = """
<deviceset name="R-*" prefix="R" uservalue="yes"><gates><gate name="G$1" symbol="R" x="0" y="0"/></gates><devices><device name="0603" package="R0603">
 <connects><connect gate="G$1" pin="1" pad="1"/><connect gate="G$1" pin="2" pad="2"/></connects>
 <technologies><technology name="EU"><attribute name="MPN" value="RC0603"/></technology></technologies></device></devices></deviceset>
<deviceset name="GND" prefix="GND"><gates><gate name="1" symbol="GND" x="0" y="0"/></gates><devices><device name=""><technologies><technology name=""/></technologies></device></devices></deviceset>
<deviceset name="LM358" prefix="IC"><gates><gate name="A" symbol="OP" x="0" y="0" swaplevel="1"/><gate name="B" symbol="OP" x="20" y="0" swaplevel="1"/>
 <gate name="P" symbol="PWR" x="0" y="0" addlevel="request"/></gates><devices><device name="N" package="DIL"><connects>
 <connect gate="A" pin="!OUT" pad="1"/><connect gate="A" pin="-" pad="2"/><connect gate="A" pin="+" pad="3"/><connect gate="P" pin="GND" pad="4 5"/>
 <connect gate="B" pin="!OUT" pad="7"/><connect gate="B" pin="-" pad="6"/><connect gate="B" pin="+" pad="5X"/><connect gate="P" pin="V+" pad="8"/></connects>
 <technologies><technology name=""/></technologies></device></devices></deviceset>"""

LIBRARY = '<library name="lib">%s<packages>%s</packages><symbols>%s</symbols><devicesets>%s</devicesets></library>'
LIB = LIBRARY % ("", PACKAGES, SYMBOLS, SETS)


def sheet(instances, nets, plain="", busses="", more=""):
    return "<sheet><plain>%s</plain><instances>%s</instances>%s<busses>%s</busses><nets>%s</nets></sheet>" % (plain, instances, more, busses, nets)


def schematic(parts, *sheets, modules=""):
    return HEAD % (LAYERS + '<schematic><libraries>%s</libraries><attributes><attribute name="AUTHOR" value="Ann"/></attributes><variantdefs/>'
                   '<classes><class number="0" name="default" width="0" drill="0"/></classes>%s<parts>%s</parts><sheets>%s</sheets></schematic>'
                   % (LIB, modules, parts, "".join(sheets)))


def part(name, kind="R-*", device="0603", value="", more="", technology=""):
    return '<part name="%s" library="lib" deviceset="%s" device="%s"%s%s>%s</part>' % (
        name, kind, device, ' value="%s"' % value if value else "", ' technology="%s"' % technology if technology else "", more)


def put(name, x, y, rot="", gate="G$1", more=""):
    return '<instance part="%s" gate="%s" x="%s" y="%s"%s%s</instance>' % (name, gate, x, y, ' rot="%s"' % rot if rot else "", more or ">")


def net(name, *segments):
    return '<net name="%s" class="0">%s</net>' % (name, "".join("<segment>%s</segment>" % one for one in segments))


def pin(name, number, gate="G$1"):
    return '<pinref part="%s" gate="%s" pin="%s"/>' % (name, gate, number)


def wire(x1, y1, x2, y2):
    return '<wire x1="%s" y1="%s" x2="%s" y2="%s" width="0.1524" layer="91"/>' % (x1, y1, x2, y2)


def saved(folder, name, text):
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path


PARTS = part("R1", value="10k", technology="EU") + part("R2", value="1k") + part("R3") + part("GND1", "GND", "")
# R1 lies flat; R2 stands (turned over too); R3 hangs on the middle of a wire
SHEET = sheet(
    put("R1", 10.16, 20.32) + put("R2", 25.4, 15.24, "MR90") + put("R3", 20.32, 10.16, "R270", more=' smashed="yes">'
        '<attribute name="NAME" x="22.86" y="12.7" size="1.27" layer="95" rot="R180"/>') + put("GND1", 25.4, 5.08, gate="1"),
    net("N$1", pin("R1", 2) + wire(15.24, 20.32, 20.32, 20.32) + wire(20.32, 20.32, 25.4, 20.32) + pin("R2", 2))
    + net("GND", pin("R2", 1) + pin("GND1", "GND", "1") + wire(25.4, 10.16, 25.4, 7.62))
    + net("!SIG", pin("R1", 1) + wire(5.08, 20.32, 5.08, 25.4), pin("R3", 2) + wire(20.32, 5.08, 17.78, 5.08)
          + '<label x="17.78" y="5.5" size="1.778" layer="95" rot="R180" xref="yes"/>'),
    plain='<text x="1.27" y="1.27" size="1.778" layer="91">by &gt;AUTHOR</text><text x="1.27" y="5" size="1.778" layer="91">&gt;AUTHOR</text>'
          '<wire x1="0" y1="0" x2="50.8" y2="0" width="0.1524" layer="97" style="longdash"/>',
)
RULES = """<designrules name="x"><param name="layerSetup" value="(1*16)"/><param name="mdWireWire" value="6mil"/><param name="mdWirePad" value="8mil"/>
<param name="mdWireVia" value="6mil"/><param name="mdPadPad" value="6mil"/><param name="mdPadVia" value="6mil"/><param name="mdViaVia" value="6mil"/>
<param name="mdDrill" value="0.3mm"/><param name="msWidth" value="0.2mm"/><param name="msDrill" value="0.3mm"/><param name="rlMinPadTop" value="0.25mm"/><param name="mdCopperDimension" value="0.4mm"/>
<param name="mlMinStopFrame" value="0.1mm"/><param name="mlMaxStopFrame" value="0.1mm"/><param name="mlViaStopLimit" value="0.5mm"/><param name="rlMinViaOuter" value="0.15mm"/></designrules>"""


def board(elements, signals, plain="", rules=RULES, classes=""):
    return HEAD % (LAYERS + "<board><plain>%s</plain><libraries>%s</libraries><classes>%s</classes>%s<elements>%s</elements><signals>%s</signals></board>" % (
        plain, LIB, classes or '<class number="0" name="default" width="0" drill="0"/>', rules, elements, signals))


def element(name, x, y, rot="", package="R0603", value="", more=""):
    return '<element name="%s" library="lib" package="%s" value="%s" x="%s" y="%s"%s%s</element>' % (
        name, package, value, x, y, ' rot="%s"' % rot if rot else "", more or ">")


def signal(name, pads, more="", number=0):
    contacts = "".join('<contactref element="%s" pad="%s"/>' % one for one in pads)
    return '<signal name="%s" class="%d">%s%s</signal>' % (name, number, contacts, more)


EDGE = "".join('<wire x1="%s" y1="%s" x2="%s" y2="%s" width="0" layer="20"/>' % one for one in ((0, 0, 30, 0), (30, 0, 30, 20), (30, 20, 0, 20), (0, 20, 0, 0)))
BOARD = board(
    element("R1", 5, 10, value="10k") + element("R2", 15, 10, "MR90", value="1k") + element("R3", 25, 10, "R270", more=' smashed="yes">'
        '<attribute name="NAME" x="27" y="12" size="1" layer="25" ratio="15" rot="R180"/>'),
    signal("N$1", [("R1", 2), ("R2", 2)]) + signal("GND", [("R2", 1)]) + signal("!SIG", [("R1", 1), ("R3", 2)]),
    EDGE,
)


def both(tmp_path, sch=None, brd=None):
    return eagle.open_design(saved(tmp_path, "a.brd", brd or BOARD) if saved(tmp_path, "a.sch", sch or schematic(PARTS, SHEET)) else None)


# -------------------------------------------------------------------------------------------------- the file
def bad(text):
    with pytest.raises(eagle.EagleFileError) as said:
        eagle_xml.parse(text if isinstance(text, bytes) else text.encode(), "x.sch")
    return str(said.value)


def test_files_that_are_refused():
    assert "EAGLE 5 or older" in bad(b"\x10\x00\x14\x00" + bytes(50)) and "save it" in bad(b"\x10\x80" + bytes(50))
    assert "KiCad" in bad("EESchema Schematic File Version 4") and "empty" in bad("  ")
    assert "not <eagle>" in bad("<svg/>") and "damaged" in bad('<eagle version="7"><drawing></eagle>')
    laughs = '<!DOCTYPE eagle [<!ENTITY a "ha"><!ENTITY b "&a;&a;&a;">]><eagle>&b;</eagle>'
    assert "declares an entity" in bad(laughs)
    assert "declares an entity" in bad('<!DOCTYPE eagle [<!ENTITY x SYSTEM "file:///etc/passwd">]><eagle>&x;</eagle>')
    assert "declares an entity" in bad('<!DOCTYPE eagle [<!ENTITY % x SYSTEM "http://a.b/c">%x;]><eagle/>')
    assert "not declared" in bad('<!DOCTYPE eagle SYSTEM "eagle.dtd"><eagle>&x;</eagle>') or "damaged" in bad('<!DOCTYPE eagle SYSTEM "eagle.dtd"><eagle>&x;</eagle>')
    assert "unknown encoding" in bad('<?xml version="1.0" encoding="utf-9"?><eagle/>')
    assert "nested" in bad("<eagle>" + "<a>" * 100 + "</a>" * 100 + "</eagle>")


def test_numbers_that_are_none(tmp_path):
    for value in ("abc", "nan", "1e99", "inf"):
        with pytest.raises(eagle.EagleFileError, match="no usable number"):
            eagle.read_design(None, saved(tmp_path, "b.brd", BOARD.replace('x="5" y="10"', 'x="%s" y="10"' % value)))


@pytest.mark.parametrize("name, ours", [("!RESET", "~{RESET}"), ("R/!W", "R/~{W}"), ("!CS!/A", "~{CS}/A"), ("a\\!b", "a!b"), ("PLAIN", "PLAIN")])
def test_a_bar_over_a_name(name, ours):
    assert eagle_xml.barred(name) == ours


def test_names_that_kicad_opens():
    assert [eagle_lib.clean(one) for one in ('10UF"', 'A:B/C\\D', "<x>", '""', "0.1UF-25V(+80/-20%)")] == ["10UF", "A_B_C_D", "_x_", "_", "0.1UF-25V(+80_-20%)"]


@pytest.mark.parametrize("one, owner", [("R90", "R0"), ("MR90", "R30"), ("R45", "MR90"), ("MR30", "MR60"), ("R0", "MR270")])
def test_turns_inside_turns(one, owner):
    a, b = (eagle_xml.turn_of(eagle_xml.Node("x", {"rot": text})) for text in (one, owner))
    want, got = b.apply(*a.apply(3.0, 1.0)), a.on(b).apply(3.0, 1.0)
    assert math.dist(want, got) < 1e-9
    after = a.on(b)
    flipped = eagle_xml.Turn(after.after).apply(-3.0 if after.mirror else 3.0, 1.0)
    assert math.dist(want, flipped) < 1e-9


# --------------------------------------------------------------------------------------------- the schematic
def pads(design):
    found = netlist.build(design.schematic)
    return {name: sorted("%s.%s" % one[:2] for one in pins) for name, pins in found.nets.items()}, found


def test_nets_of_a_sheet(tmp_path):
    design, report = eagle.read_design(saved(tmp_path, "a.sch", schematic(PARTS, SHEET)))
    nets, found = pads(design)
    assert nets == {
        "GND": ["R2.1"], "Net-(R1-Pad2)": ["R1.2", "R2.2"], "~{SIG}": ["R1.1", "R3.2"], "unconnected-(R3-Pad1)": ["R3.1"],
    }
    assert design.extra["eagle"]["nets"] == {"Net-(R1-Pad2)": "N$1", "~{SIG}": "!SIG"}
    assert set(found.parts) == {"R1", "R2", "R3"} and found.parts["R1"].fields == {"MPN": "RC0603"}
    assert found.parts["R1"].value == "10k" and found.parts["R3"].value == "" and found.parts["R1"].footprint == "lib:R0603"
    assert not any("joined to another net" in one for one in report.notes)
    texts = [one.text for one in design.schematic.top.graphics if one.kind == "text"]
    assert texts == ["by >AUTHOR", "${AUTHOR}"] and design.rules.project["text_variables"] == {"AUTHOR": "Ann"}
    by = {one.fields[0].value: one for one in design.schematic.top.symbols}
    r3 = by["R3"].fields[0]  # (moved: it stands upright, reading to the left of its place)
    assert place.symbol_text(by["R3"], r3.angle, r3.style.justify, r3.style.vertical) == (0, "right", "top") and not r3.hidden
    assert by["R3"].fields[1].hidden and not by["R1"].fields[1].hidden and by["#GND1"].instances
    assert {one.fill for one in design.library.footprints[0].graphics} == {"", "solid"}


def test_a_wire_on_the_middle_of_another_one(tmp_path):
    parts = part("R1") + part("R2") + part("R3")
    page = sheet(put("R1", 10.16, 0) + put("R2", 30.48, 0) + put("R3", 20.32, -5.08, "R90"), net("A", pin("R1", 2) + wire(15.24, 0, 25.4, 0) + pin("R2", 1) + pin("R3", 2)))
    design, report = eagle.read_design(saved(tmp_path, "a.sch", schematic(parts, page)))
    assert pads(design)[0]["A"] == ["R1.2", "R2.1", "R3.2"] and len(design.schematic.top.junctions) == 1


def test_a_bus_and_a_net_that_end_on_one_place(tmp_path):
    parts = part("R1") + part("R2") + part("R3")
    bus = '<bus name="D[0..2]"><segment><wire x1="0" y1="0" x2="20.32" y2="0" width="0.7" layer="92"/></segment></bus>'
    page = sheet(put("R1", 5.08, 5.08) + put("R2", 25.4, 5.08) + put("R3", 15.24, 10.16), busses=bus, nets=net("D0", pin("R1", 1) + wire(0, 5.08, 0, 0) + wire(0, 0, 0, -5.08) + '<junction x="0" y="0"/>')
                 + net("D1", pin("R2", 1) + wire(20.32, 5.08, 20.32, -5.08) + '<junction x="20.32" y="0"/>')
                 + net("D2", pin("R3", 1) + wire(10.16, 10.16, 10.16, 0) + '<junction x="10.16" y="0"/>'))
    design, _report = eagle.read_design(saved(tmp_path, "a.sch", schematic(parts, page)))
    nets = pads(design)[0]
    assert (nets["D0"], nets["D1"], nets["D2"]) == (["R1.1"], ["R2.1"], ["R3.1"]) and not design.schematic.top.junctions
    wires = design.schematic.top.wires
    assert len(wires) == 6  # (R2's line is cut at the bus, the bus stays whole)
    assert [round(math.dist(*wire.points) / 1e4) for wire in wires if wire.bus] == [2032]


def test_a_bus_that_ends_on_a_pin(tmp_path):
    bus = '<bus name="D[0..1]"><segment><wire x1="0" y1="0" x2="20.32" y2="0" width="0.7" layer="92"/></segment></bus>'
    page = sheet(put("R1", 5.08, 0) + put("R2", 25.4, 0), busses=bus, nets=net("D0", pin("R1", 1)) + net("D1", pin("R2", 1)))
    design, _report = eagle.read_design(saved(tmp_path, "a.sch", schematic(part("R1") + part("R2"), page)))
    assert [round(math.dist(*wire.points)) for wire in design.schematic.top.wires if wire.bus] == [21_590_000]  # KiCad would join them


def test_a_pin_that_is_not_connected_but_joined(tmp_path):
    was = 'direction="pas" swaplevel="1"/>'
    text = schematic(PARTS, SHEET).replace(was, 'direction="nc"/>', 1)
    design, report = eagle.read_design(saved(tmp_path, "a.sch", text))
    symbol = next(one for one in design.schematic.symbols.values() if any(pin.name == "1" for pin in one.pins))
    assert [pin.kind for pin in symbol.pins if pin.name == "1"] == ["passive"] and any("passive now" in one for one in report.notes)


def test_two_sheets_a_bus_and_gates(tmp_path):
    parts = part("IC1", "LM358", "N") + part("R1") + part("R2") + part("GND1", "GND", "")
    one = sheet(put("IC1", 20.32, 20.32, gate="A") + put("R1", 40.64, 20.32), net("D0", pin("IC1", "!OUT", "A") + wire(25.4, 20.32, 35.56, 20.32) + pin("R1", 1)),
                busses='<bus name="X:D[0..1],!E"><segment><wire x1="30.48" y1="25.4" x2="30.48" y2="20.32" width="0.7" layer="92"/></segment></bus>')
    two = sheet(put("IC1", 20.32, 20.32, gate="B") + put("R2", 40.64, 20.32) + put("GND1", 45.72, 17.78, gate="1"),
                net("D0", pin("IC1", "!OUT", "B") + wire(25.4, 20.32, 35.56, 20.32) + pin("R2", 1)) + net("GND", pin("GND1", "GND", "1") + pin("R2", 2)))
    design, report = eagle.read_design(saved(tmp_path, "a.sch", schematic(parts, one, two)))
    nets, found = pads(design)
    assert nets["D0"] == ["IC1.1", "IC1.7", "R1.1", "R2.1"]
    assert nets["GND"] == ["IC1.4", "IC1.5", "R2.2"]  # (the supply gate is on no sheet: joined by its pin's name)
    assert found.buses == {"{D[0..1] ~{E}}": ["D0", "D1", "~{E}"]}
    assert [box.name for box in design.schematic.top.sheets] == ["Sheet 1", "Sheet 2"]
    assert any("Supply gates" in one for one in report.notes) and any("label now" in one for one in report.notes)
    symbol = design.schematic.symbols["lib:LM358N"]
    assert symbol.units == 3 and symbol.unit_names == {"1": "A", "2": "B", "3": "P"}
    pins = {(one.unit, one.name): one for one in symbol.pins}
    assert pins[1, "~{OUT}"].kind == "output" and pins[1, "-"].shape == "inverted" and pins[3, "V+"].kind == "power_in"


def test_a_module_used_twice(tmp_path):
    inner = sheet(put("R1", 10.16, 0) + put("GND1", 15.24, -2.54, gate="1"), net("IN", pin("R1", 1) + wire(5.08, 0, 0, 0)) + net("GND", pin("R1", 2) + pin("GND1", "GND", "1")))
    module = '<modules><module name="M" prefix="" dx="20.32" dy="10.16"><ports><port name="IN" side="left" coord="2.54" direction="in"/></ports><variantdefs/>' \
        "<parts>%s</parts><sheets>%s</sheets></module></modules>" % (part("R1", value="5") + part("GND1", "GND", ""), inner)
    boxes = '<moduleinsts><moduleinst name="M1" module="M" x="40.64" y="0"/><moduleinst name="M2" module="M" x="40.64" y="-20.32" offset="100"/></moduleinsts>'
    page = sheet(put("R9", 20.32, 2.54), net("S", pin("R9", 2) + wire(25.4, 2.54, 30.48, 2.54) + '<portref moduleinst="M1" port="IN"/>')
                 + net("T", '<portref moduleinst="M2" port="IN"/>' + wire(30.48, -17.78, 20.32, -17.78)), more=boxes)
    design, report = eagle.read_design(saved(tmp_path, "a.sch", schematic(part("R9"), page, modules=module)))
    nets, found = pads(design)
    assert nets["S"] == ["M1:R1.1", "R9.2"] and set(found.parts) == {"R9", "M1:R1", "R101"}
    assert found.pads["M1:R1", "2"] != found.pads["R101", "2"]  # (a module's nets are its own)
    assert not any("joined to another" in one or "touch" in one for one in report.notes)


# ------------------------------------------------------------------------------------------------- the board
def where(design, reference):
    one = next(one for one in design.board.footprints if one.reference == reference)
    ox, oy = design.board.origin
    return one, {pad.number: tuple(round(v / 1e6, 3) for v in (place.pad_position(one, pad)[0] - ox, oy - place.pad_position(one, pad)[1])) for pad in one.pads}


def test_a_board_with_its_schematic(tmp_path):
    design, report = both(tmp_path)
    r1, spots = where(design, "R1")
    assert spots == {"1": (4.15, 10), "2": (5.85, 10)} and r1.side == "front" and r1.description == "Resistor\n0603"
    r2, spots = where(design, "R2")  # MR90: turned, then turned over
    assert spots == {"1": (15, 9.15), "2": (15, 10.85)} and r2.side == "back" and r2.pads[0].layers == ["B.Cu", "B.Paste", "B.Mask"]
    r3, spots = where(design, "R3")
    assert spots == {"1": (25, 10.85), "2": (25, 9.15)}
    name = r3.fields[0]
    assert (name.x, name.y) == place.apply(place.turn(-270), nm(2), nm(-2)) and (r3.angle + name.angle) % 360 == 0
    assert (name.style.justify, name.style.vertical, name.style.thickness) == ("right", "top", 150_000)
    assert r3.fields[1].hidden and not r2.fields[1].hidden and r2.fields[0].style.mirror
    assert {pad.net for pad in r1.pads} == {"~{SIG}", "Net-(R1-Pad2)"}
    assert not sync.board_from_schematic(design).texts
    outline, problems = items.outline(design.board)
    assert not problems and len(outline) == 1 and sum(one.layer == "F.CrtYd" for one in r1.graphics) == 4
    assert r1.graphics[1].kind == "arc" and r1.graphics[1].points[1] == (0, -500_000)  # (clockwise from the left: over the top)
    assert report.counts["footprints"] == 3 and report.counts["nets"] == 3


@pytest.mark.parametrize("with_schematic", (False, True))
def test_the_variant_that_counts(tmp_path, with_schematic):
    """(a board alone had every part fitted, without a word: the parts of the other variant were placed)"""
    given = '<variant name="A" populate="no"/><variant name="B"/>', '<variant name="A" value="4k7"/><variant name="B" populate="no"/>'
    defined = '<variantdefs><variantdef name="A"%s/><variantdef name="B"/></variantdefs>'
    parts = part("R1", value="10k", more=given[0]) + part("R2", value="1k", more=given[1]) + part("R3") + part("GND1", "GND", "")
    elements = element("R1", 5, 10, value="10k", more=">" + given[0]) + element("R2", 15, 10, value="1k", more=">" + given[1])
    for current, unfitted, value in ((' current="yes"', ["R1"], "4k7"), ("", [], "1k")):
        sch = saved(tmp_path, "a.sch", schematic(parts, SHEET).replace("<variantdefs/>", defined % current)) if with_schematic else None
        text = board(elements, signal("N$1", [("R1", 2), ("R2", 2)]), EDGE).replace("<libraries>", defined % current + "<libraries>")
        design, report = eagle.read_design(sch, saved(tmp_path, "a.brd", text))
        parts_ = {one.reference: one for one in design.board.footprints}
        assert sorted(name for name, one in parts_.items() if not one.fitted) == unfitted and parts_["R2"].value == value
        assert sum("assembly variants (A, B)" in one for one in report.notes) == 1


def test_a_name_that_is_shown_twice(tmp_path):
    names = "".join('<attribute name="NAME" x="%d" y="12" size="1" layer="%d"/>' % one for one in ((5, 25), (7, 27)))
    design, report = eagle.read_design(None, saved(tmp_path, "a.brd", board(element("R1", 5, 10, more=' smashed="yes">' + names), "", EDGE)))
    one = design.board.footprints[0]
    again = [(g.text, g.layer, g.points) for g in one.graphics if g.kind == "text" and g.text == "${REFERENCE}"]
    assert again == [("${REFERENCE}", "F.Fab", [(nm(2), nm(-2))])] and (one.fields[0].x, one.fields[0].layer) == (0, "F.SilkS")
    assert not any("could not be shown" in one for one in report.notes)


def test_pads_and_design_rules(tmp_path):
    design, _report = eagle.read_design(None, saved(tmp_path, "a.brd", board(element("IC1", 0, 0, package="DIL"), "", EDGE)))
    one = design.board.footprints[0]
    pads = {pad.number: pad for pad in one.pads}
    assert (pads["1"].shape, pads["1"].width) == ("rect", 1_300_000)  # 0.8 mm and twice the smallest ring
    assert (pads["2"].shape, pads["2"].width, pads["2"].drill) == ("circle", 1_300_000, 800_000)
    assert (pads["3"].shape, pads["3"].width, len(pads["3"].chamfers)) == ("roundrect", 2_000_000, 4)
    assert (pads["4"].shape, pads["4"].width, pads["4"].height, pads["4"].angle) == ("oval", 2_600_000, 1_300_000, 90)
    assert pads["5"].offset_x == 650_000 and pads["5"].layers == ["*.Cu"] and pads["1"].layers == ["*.Cu", "*.Mask"]
    assert (pads[""].kind, pads[""].drill) == ("npth", 1_500_000)
    assert one.zones[0].keepout == {"tracks": True, "vias": False, "pads": False, "pour": True, "footprints": False}
    rules = design.rules
    assert (rules.clearance, rules.track, rules.drill, rules.hole_to_hole, rules.edge_clearance) == (152_400, 200_000, 300_000, 300_000, 400_000)
    assert "A.Type == 'Track' && B.Type == 'Pad'" in rules.custom and "0.2032mm" in rules.custom
    assert design.board.mask_margin == 100_000 and design.extra["eagle"]["designrules"]["mdWirePad"] == "8mil"
    square = items.pad_shapes(pads["3"])[0]  # an octagon: 2 mm from side to side
    assert square.bounds == (-1_000_000, -1_000_000, 1_000_000, 1_000_000) and len(square.points) == 8


def test_signals(tmp_path):
    copper = ('<wire x1="1" y1="1" x2="3" y2="1" width="0.25" layer="1" curve="180"/><wire x1="3" y1="1" x2="9" y2="1" width="0.25" layer="16"/>'
              '<wire x1="3" y1="1" x2="9" y2="5" width="0" layer="19" extent="1-16"/><via x="3" y="1" extent="1-16" drill="0.4"/>'
              '<via x="9" y="1" extent="1-16" drill="0.6" diameter="1.2" shape="octagon"/>'
              '<polygon width="0.4" layer="16" isolate="0.3" rank="2" thermals="no" orphans="yes"><vertex x="1" y="1"/><vertex x="9" y="1"/><vertex x="9" y="9"/><vertex x="1" y="9"/></polygon>')
    classes = '<class number="0" name="default" width="0" drill="0"/><class number="1" name="power" width="0.5" drill="0.4"><clearance class="0" value="0.5"/><clearance class="1" value="0.3"/></class>'
    text = '<text x="2" y="18" size="1" layer="22" rot="MR0">back</text><hole x="3" y="17" drill="3.2"/><rectangle x1="1" y1="1" x2="2" y2="2" layer="150"/>'
    design, report = eagle.read_design(None, saved(tmp_path, "a.brd", board("", signal("VCC", [], copper, 1), EDGE + text, classes=classes)))
    made, (ox, oy) = design.board, design.board.origin
    arc, back = made.tracks
    assert (arc.mid[0] - ox, oy - arc.mid[1]) == (2_000_000, 0) and (back.layer, back.net, back.mid) == ("B.Cu", "VCC", None)
    small, large = made.vias
    assert (small.size, small.drill, small.tented, large.size, large.tented) == (700_000, 400_000, {}, 1_200_000, {"front": False, "back": False})
    pour = made.zones[0]
    assert (pour.net, pour.priority, pour.clearance, pour.min_width, pour.connect, pour.islands) == ("VCC", 4, 300_000, 400_000, "solid", "keep")
    xs = [x - ox for x, _y in pour.outline[0][0]]
    assert (min(xs), max(xs)) == pytest.approx((800_000, 9_200_000), abs=2)  # (EAGLE's pen runs on the outline)
    power = design.rules.classes[1]
    assert (power.name, power.track, power.via_drill, power.clearance) == ("power", 500_000, 400_000, 300_000)
    assert design.rules.assignments == {"VCC": ["power"]} and "A.NetClass == 'Default' && B.NetClass == 'power'" in design.rules.custom
    word = next(one for one in made.graphics if one.kind == "text")
    assert word.layer == "B.SilkS" and word.style.mirror and word.style.justify == "left" and word.angle == 0
    assert next(one for one in made.layers if one.name == "User.1").title == "Notes"
    hole = made.footprints[0]
    assert hole.board_only and (hole.x - ox, oy - hole.y, hole.pads[0].drill) == (3_000_000, 17_000_000, 3_200_000)
    assert report.counts["not routed"] == 1 and any("octagonal" in one for one in report.notes) and any("pour them" in one for one in report.notes)


@pytest.mark.parametrize("line, joined", (("0.2", -1), ("2.5", 2)))
def test_a_pad_thinner_than_the_line_of_its_pour(tmp_path, line, joined):
    pour = '<polygon width="%s" layer="1"><vertex x="1" y="1"/><vertex x="29" y="1"/><vertex x="29" y="19"/><vertex x="1" y="19"/></polygon>' % line
    design, report = eagle.read_design(None, saved(tmp_path, "a.brd", board(element("R1", 5, 10), signal("GND", [("R1", 1)], pour), EDGE)))
    pads = {pad.number: pad.zone_connect for pad in design.board.footprints[0].pads}
    assert pads == {"1": joined, "2": -1}
    assert any("joined to it whole" in one for one in report.notes) == (joined == 2)


def test_an_edge_that_is_drawn_twice(tmp_path):
    again = '<wire x1="30" y1="20" x2="30" y2="0" width="0.1" layer="20"/>'
    design, report = eagle.read_design(None, saved(tmp_path, "a.brd", board("", "", EDGE + again)))
    assert len(design.board.graphics) == 4 and any("drawn twice" in one for one in report.notes)


def test_blind_vias_and_inner_layers(tmp_path):
    rules = RULES.replace("(1*16)", "[2:1+(2*15)+16]")
    copper = '<via x="1" y="1" extent="1-2" drill="0.4"/><via x="2" y="1" extent="2-15" drill="0.4"/><wire x1="1" y1="1" x2="9" y2="1" width="0.25" layer="15"/>'
    design, _report = eagle.read_design(None, saved(tmp_path, "a.brd", board("", signal("A", [], copper), EDGE, rules)))
    assert design.board.copper == ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    assert [(one.kind, one.layers) for one in design.board.vias] == [("blind", ["F.Cu", "In1.Cu"]), ("buried", ["In1.Cu", "In2.Cu"])]
    assert design.board.tracks[0].layer == "In2.Cu"
    assert [one.kind for one in design.board.stack if one.name.startswith("diel")] == ["prepreg", "core", "prepreg"]


def test_what_differs_is_said(tmp_path):
    brd = BOARD.replace(signal("GND", [("R2", 1)]), signal("GND", [("R3", 1)])).replace('name="R1" library', 'name="R7" library').replace('element="R1"', 'element="R7"')
    design, report = both(tmp_path, brd=brd)
    said = " ".join(report.notes)
    assert "not on the board: R1" in said and "not on the schematic: R7" in said and "R2 pad 1, R3 pad 1" in said
    assert next(one for one in design.board.footprints if one.reference == "R7").board_only


def test_names_without_a_number_and_later_versions_of_a_package(tmp_path):
    parts = part("PWR") + part("R2")
    page = sheet(put("PWR", 10.16, 0) + put("R2", 30.48, 0), net("A", pin("PWR", 2) + wire(15.24, 0, 25.4, 0) + pin("R2", 1)))
    brd = board(element("PWR", 5, 10) + element("R2", 15, 10, package="R0603@1"), signal("A", [("PWR", 2), ("R2", 1)]), EDGE)
    later = PACKAGES.split("</package>")[0].replace("R0603", "R0603@1") + "</package>"
    design, _report = both(tmp_path, schematic(parts, page), brd.replace("<packages>", "<packages>" + later))
    assert netlist.build(design.schematic).parts["R2"].footprint == "lib:R0603@1"
    assert not sync.board_from_schematic(design).texts


def test_a_jumper_that_is_closed_on_the_board(tmp_path):
    closed = PACKAGES.replace('<rectangle x1="-0.2"', '<wire x1="-0.8" y1="0" x2="0.8" y2="0" width="0.2" layer="1"/><rectangle x1="-0.2"')
    brd = BOARD.replace(PACKAGES, closed)
    pour_ = '<polygon width="0.2" layer="1"><vertex x="1" y="1"/><vertex x="29" y="1"/><vertex x="29" y="19"/><vertex x="1" y="19"/></polygon></signal>'
    design, report = both(tmp_path, brd=brd.replace('pad="2"/></signal><signal name="GND"', 'pad="2"/>%s<signal name="GND"' % pour_))
    r1, _spots = where(design, "R1")
    assert r1.net_ties == ["1, 2"] and any("net ties" in one for one in report.notes)
    r3, _spots = where(design, "R3")  # (its pad 1 is on no net)
    assert {one.net for one in r3.graphics if one.layer == "F.Cu"} == {"~{SIG}"} and not r3.net_ties
    assert design.board.zones[0].filled and not any("pour them" in one for one in report.notes)  # (open_design has poured)
    assert not [one for one in drc.check(design) if one.rule in ("clearance", "shorting_items") and "R1" in one.text]


# ----------------------------------------------------------------------------------------------- the library
def test_a_library(tmp_path):
    about = "<description>&lt;p&gt;Parts&lt;p&gt;License: CC-BY 4.0</description>"
    library, report = eagle.read_library(saved(tmp_path, "mine.lbr", HEAD % (LAYERS + LIBRARY.replace('<library name="lib">', "<library>") % (about, PACKAGES, SYMBOLS, SETS))))
    assert (library.name, library.license) == ("mine", "License: CC-BY 4.0")
    assert [one.name for one in library.footprints] == ["R0603", "DIL"]
    assert {one.name for one in library.symbols} == {"R-0603", "GND", "LM358N"}
    resistor = library.parts[0]
    assert (resistor.name, resistor.symbol, resistor.footprint, resistor.fields) == ("R-EU0603", "mine:R-0603", "mine:R0603", {"MPN": "RC0603"})
    ground = next(one for one in library.symbols if one.name == "GND")
    assert ground.power == "global" and ground.pins[0].kind == "power_in" and ground.pin_names_hidden
    chip = next(one for one in library.symbols if one.name == "LM358N")
    assert [(one.number, one.hidden) for one in chip.pins if one.name == "GND"] == [("4", False), ("5", True)]
    assert model.Library.from_dict(library.to_dict()).to_dict() == library.to_dict()
