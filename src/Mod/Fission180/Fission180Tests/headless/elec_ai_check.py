# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ELECTRONICS workspace's AI tools in real FreeCAD without a window: a whole small board only through them (circuit, rule
checks, board, tracks, 3D, files for the maker, a KiCad project), each call one undo step, save and reopen, and what is
refused. Run by unit/test_electronics_freecad.py; by hand (FISSION180_ELEC_KEEP=<folder> keeps the files):

    FreeCADCmd -c "import sys; sys.path.insert(0, '<module folder>'); from Fission180Tests.headless import elec_ai_check as c; c.main()"
"""

import json
import os
import shutil
import sys
import tempfile
import traceback
import zipfile

WORDS = "electronics ai"
CIRCUIT = [
    {"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}},
    {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}},
    {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}},
    {"do": "place", "part": "PWR_FLAG", "nets": {"1": "+5V"}},
    {"do": "place", "part": "PWR_FLAG", "nets": {"1": "GND"}},
]


class Checks:
    def __init__(self):
        self.count, self.host = 0, None

    def ok(self, good, words):
        self.count += 1
        if not good:
            sys.stdout.write("%s BAD %s\n" % (WORDS, words))

    def answer(self, tool, **args):
        from fission180.ai import headless

        if self.host is None:
            self.host = headless.HeadlessHost()
        return headless.call(tool, args, self.host)

    def call(self, tool, **args):
        """(the text, the data in it) of a call that has to work."""
        got = self.answer(tool, **args)
        if got["is_error"]:
            self.ok(False, "%s refused: %s" % (tool, got.get("text")))
        text = got["text"]
        start = min([n for n in (text.find("{"), text.find("[")) if n >= 0] or [-1])
        data = None
        if start >= 0:
            try:
                data = json.loads(text[start:])
            except ValueError:
                data = None
        self.last = got
        return text, data

    def refused(self, words, tool, **args):
        got = self.answer(tool, **args)
        self.ok(got["is_error"] and all(w.lower() in got["text"].lower() for w in words.split("|")),
                "%s should be refused with %r: %s" % (tool, words, got["text"][:400]))


def same(doc):
    """What undo has to bring back."""
    from fission180 import electronics

    return [electronics.texts_of(obj) for obj in electronics.designs(doc)]


def unlike(one, other):
    """Where two states differ first (for the words of a failed check)."""
    for a, b in zip(one, other):
        for key in a:
            if a[key] != b.get(key):
                at = next((n for n, (x, y) in enumerate(zip(a[key], b[key])) if x != y), min(len(a[key]), len(b[key])))
                return "%s: %r -> %r" % (key, a[key][max(0, at - 60):at + 60], b[key][max(0, at - 60):at + 60])
    return "%d designs, %d" % (len(one), len(other))


def path(c, folder):
    import FreeCAD as App

    from fission180 import electronics

    text, _ = c.call("electronics_design", action="new", name="Lamp")
    c.ok("Lamp is there" in text, "a design is made: %s" % text)
    doc = App.ActiveDocument

    def step(tool, **args):
        """A call is one undo step: undo brings the design back, redo what was done."""
        before, steps = same(doc), doc.UndoCount
        text, data = c.call(tool, **args)
        after = same(doc)
        c.ok(doc.UndoCount == steps + 1, "%s is one undo step, not %d" % (tool, doc.UndoCount - steps))
        doc.undo()
        c.ok(same(doc) == before, "undo of %s" % tool)
        doc.redo()
        c.ok(same(doc) == after, "redo of %s: %s" % (tool, unlike(after, same(doc))))
        return text, data

    _text, found = c.call("electronics_library", words="led 0805")
    c.ok(any(row["part"] == "LED 0805" for row in found), "the LED is found")
    _text, shown = c.call("electronics_library", action="show", part="LED 0805")
    c.ok({p.get("name") for p in shown["pins"]} == {"A", "K"} and len(shown["footprint"]["pads"]) == 2, "its pins and pads: %s" % shown)
    _text, data = step("electronics_schematic", ops=CIRCUIT)
    c.ok(data["nets"] == {"+5V": ["J1.1", "R1.1"], "LED_A": ["D1.2", "R1.2"], "GND": ["D1.1", "J1.2"]}, "the nets: %s" % data["nets"])
    c.ok(sorted(data["new_on_board"]) == ["D1", "J1", "R1"], "the board follows: %s" % data)
    names = {t for t in _tools()}
    if "erc" in _kinds():
        text, data = c.call("electronics_check", which="erc")
        c.ok(text.startswith("Nothing to complain"), "ERC: %s" % text)
    _text, data = step("electronics_board", ops=[{"do": "outline", "size": [30, 20], "radius": 2}, {"do": "arrange"}])
    c.ok(data["board"]["size"] == [30, 20] and len(data["not_routed"]) == 3 and "outside_the_board" not in data, "placed: %s" % data)
    text, data = c.call("electronics_check", which="drc")
    c.ok({f["rule"] for f in data["findings"]} == {"unconnected_items"} and data["what_helps"], "DRC before the tracks: %s" % text)
    _text, data = step("electronics_board", ops=[
        {"do": "pour", "net": "GND", "layers": ["B.Cu"]}, {"do": "net_class", "name": "Power", "nets": ["+5V", "GND"], "width": 0.5},
        {"do": "autoroute"}])
    c.ok(str(data["not_routed"]).startswith("nothing"), "routed: %s" % data)
    text, _data = c.call("electronics_check")
    c.ok(text.startswith("Nothing to complain"), "no finding is left: %s" % text)
    for view in ("schematic", "board"):
        c.call("electronics_picture", view=view, path=os.path.join(folder, view + ".png"))
        c.ok(len(c.last.get("image_png_base64") or "") > 4000 and os.path.getsize(os.path.join(folder, view + ".png")) > 3000, "a picture of the " + view)
    _text, data = c.call("electronics_info", show=["parts", "nets", "pins", "board", "routing", "rules", "sheets"], refs=["R1", "D1", "J1"])
    c.ok(data["parts"]["R1"]["value"] == "330" and data["pins"]["D1"][0]["pad_at"] and data["routing"]["nets"], "info: %s" % data)
    if "electronics_simulate" in names:
        _text, data = c.call("electronics_simulate")
        c.ok(1.5 < data["rest"]["V(LED_A)"] < 2.5 and abs(data["rest"]["I(R1)"] - (5 - data["rest"]["V(LED_A)"]) / 330) < 1e-5, "at rest: %s" % data)
        _text, data = c.call("electronics_simulate", analysis="dc +5V 0 5 0.1", curves=["I(R1)"], points=10)
        c.ok(data["over"] == "+5V, V" and 3 < len(data["curves"]["I(R1)"]["points"]) <= 10, "a supply swept: %s" % data)
        with electronics.edit(electronics.designs(doc)[0], "Source Setup") as design:  # (as the window's panel keeps it)
            design.simulation = {"supplies": {"+5V": {"kind": "dc", "v": "3"}}}
        _text, data = c.call("electronics_simulate")
        c.ok(data["supplies"] == {"+5V": "DC 3"} and abs(data["rest"]["I(R1)"] - (3 - data["rest"]["V(LED_A)"]) / 330) < 1e-5, "the person's source: %s" % data)
        doc.undo()
        with electronics.edit(electronics.designs(doc)[0], "Blinker") as design:  # (what the window's panel says of a blinker, word for word)
            from fission180.ecad import model, script_sch, spice_design, spice_verdict
            from Fission180Tests.unit.test_ecad_script import BLINK

            design.schematic.sheets, design.simulation = {design.schematic.root: model.Sheet()}, {}
            script_sch.run(design, BLINK)
        for asked, words in (("op", "At rest cannot show whether D1 blinks"), ("tran 0.015 3", "D1 blinks: 1.4 times a second")):
            said = spice_verdict.verdict(design, *spice_design.simulate(design, asked)).told()
            text, data = c.call("electronics_simulate", analysis=asked)
            c.ok(all(data.get(name) == one for name, one in said.items()) and said["verdict"] in text and words in str(said), "the verdict on a blinker: %s, %s" % (text, said))
            c.ok(data["not_simulated"] == ["J1: a connector, nothing to simulate."], "the connector: %s" % data["not_simulated"])
        _text, data = c.call("electronics_simulate")
        c.ok(data["to"] == 3 and "D1 blinks." in data["verdict"], "by itself it looks at a blinker over time: %s" % data["verdict"])
        doc.undo()
    if "electronics_to_design" in names:
        steps = doc.UndoCount
        _text, data = c.call("electronics_to_design")
        c.ok(data["parts"] == 3 and doc.UndoCount == steps + 1, "the board in 3D: %s, %d steps" % (data, doc.UndoCount - steps))
    _text, data = c.call("electronics_export", folder=os.path.join(folder, "maker"), zip=True)
    names_ = data["files"]
    c.ok(any(n.endswith(".gbr") or n.endswith(".gtl") for n in names_) and any(n.endswith(".drl") for n in names_)
         and any(n.endswith(".csv") for n in names_) and not data.get("problems"), "the files: %s" % data)
    zips = [n for n in names_ if n.endswith(".zip")]
    c.ok(len(zips) == 1 and len(zipfile.ZipFile(os.path.join(folder, "maker", zips[0])).namelist()) >= 8, "the zip: %s" % zips)
    c.refused("already exist|overwrite", "electronics_export", folder=os.path.join(folder, "maker"))
    _text, data = c.call("electronics_export", folder=os.path.join(folder, "jlc"), what=["positions", "drawing"], maker="jlcpcb")
    c.ok(sorted(n.rpartition(".")[2] for n in data["files"]) == ["csv", "pdf"], "two kinds for one maker: %s" % data)
    with open(os.path.join(folder, "jlc", next(n for n in data["files"] if n.endswith("csv")))) as made:
        c.ok(made.readline().startswith("Designator,Mid X"), "the maker's own columns")
    if "kicad" in _kinds("electronics_export"):
        _text, data = c.call("electronics_export", folder=os.path.join(folder, "kicad"), what=["kicad"])
        c.ok(sum(n.endswith((".kicad_pro", ".kicad_sch", ".kicad_pcb")) for n in data["files"]) == 3, "a KiCad project: %s" % data)
        main = next(n for n in data["files"] if n.endswith(".kicad_pro"))
        _text, data = c.call("electronics_design", action="open", path=os.path.join(folder, "kicad", main), name="Again")
        c.ok(data["parts"] == 3 and not data.get("not_routed"), "it opens again: %s" % data)
        c.refused("2 electronics designs|Lamp", "electronics_check")
        doc.undo()
    before = same(doc)
    c.call("save_as", path=os.path.join(folder, "lamp.FCStd"))
    name = doc.Name
    App.closeDocument(name)
    c.call("open_design", path=os.path.join(folder, "lamp.FCStd"))
    c.ok(same(App.ActiveDocument) == before, "saved and opened again: the same")
    return App.ActiveDocument


def more(c, folder):
    """The other operations, and a part of one's own."""
    _text, data = c.call("electronics_schematic", ops=[{"do": "set", "refs": ["R1"], "value": "470", "fields": {"MPN": "RC0805FR-07470RL"}}, {"do": "arrange"}])
    _text, data = c.call("electronics_info", show=["parts"], refs=["R1"])
    c.ok(data["parts"]["R1"]["value"] == "470" and data["parts"]["R1"]["fields"]["MPN"] == "RC0805FR-07470RL", "a value: %s" % data)
    _text, data = c.call("electronics_library", action="families", words="soic")
    c.ok("SOIC" in str(data), "the families: %s" % str(data)[:200])
    family = next(name for name in data if "SOIC" in name.upper())
    pins = [{"number": str(n + 1), "name": x, "kind": k} for n, (x, k) in enumerate((
        ("IN", "input"), ("GND", "power_in"), ("EN", "input"), ("NC1", "passive"), ("OUT", "output"), ("NC2", "passive"), ("NC3", "passive"), ("VCC", "power_in")))]
    _text, data = c.call("electronics_library", action="make", name="MYAMP", package={"family": family}, pins=pins, prefix="U", source="a made-up part for the check")
    c.ok(data["pins"] == 8 and data["footprint"]["pads"], "a part of one's own: %s" % data)
    _text, data = c.call("electronics_schematic", ops=[{"do": "place", "part": "MYAMP", "nets": {"VCC": "+5V", "GND": "GND", "IN": "LED_A"}}])
    c.ok("U1.8" in data["nets"]["+5V"] and "U1" in data["new_on_board"], "it is placed: %s" % data)
    _text, data = c.call("electronics_board", ops=[{"do": "arrange"}, {"do": "route", "from": "U1.8", "to": "J1.1"}])
    c.ok(data["routed"]["nets"] == ["+5V"], "one way from pad to pad: %s" % data)
    c.call("electronics_design", action="rename", name="Lampe")
    _text, data = c.call("electronics_info")
    c.ok(data["name"] == "Lampe", "renamed")


def every_command(c, folder):
    """The operations for what is left of the ribbon and the menus (unit/test_ai_electronics_commands.py), one undo step each."""
    import FreeCAD as App

    from fission180 import electronics, electronics_board3d

    c.call("new_design", name="Rest")
    doc = App.ActiveDocument
    c.call("electronics_design", action="new", name="Rest")
    c.call("electronics_schematic", ops=CIRCUIT)

    def step(tool, **args):
        before, steps = same(doc), doc.UndoCount
        text, data = c.call(tool, **args)
        after = same(doc)
        words = [one["do"] for one in args.get("ops", ())] or sorted(args)
        c.ok(after != before and doc.UndoCount == steps + 1, "%s %s: one undo step, not %d" % (tool, words, doc.UndoCount - steps))
        doc.undo()
        c.ok(same(doc) == before, "undo of %s %s" % (tool, words))
        doc.redo()
        c.ok(same(doc) == after, "redo of %s %s" % (tool, words))
        return text, data

    def design():
        return electronics.read(electronics.designs(doc)[0])

    for op in (
        {"do": "replace", "refs": ["R1"], "part": "Resistor 0603"}, {"do": "swap", "pins": ["R1.1", "R1.2"]}, {"do": "bus", "points": [[200, 150], [200, 100]], "net": "D[0..3]"},
        {"do": "breakout", "at": [200, 140]}, {"do": "wire", "points": [[25.4, 25.4], [50.8, 25.4], [50.8, 12.7]]}, {"do": "miter", "at": [50.8, 25.4]},
        {"do": "split", "points": [[38.1, 25.4], [38.1, 33.02]]}, {"do": "draw", "shape": "rect", "points": [[12.7, 12.7], [76.2, 38.1]]}, {"do": "delete", "at": [25.4, 25.4]},
        {"do": "sheet", "name": "Power"}, {"do": "sheet", "sheet": "Power", "name": "Supply"}, {"do": "delete", "sheet": "Supply"},
        {"do": "set", "refs": ["J1"], "fields": {"Sim.Device": "-"}}, {"do": "place", "part": "NE555 SOIC-8", "ref": "U1"}, {"do": "breakout", "refs": ["U1"]},
        {"do": "delete", "refs": ["U1"]},
    ):
        step("electronics_schematic", ops=[op])
    c.ok(netlist_of(design())["+5V"] == ["J1.1", "R1.2"], "the pins changed places: %s" % netlist_of(design()))
    c.call("electronics_schematic", ops=[{"do": "wire", "points": [[25.4, 50.8], [38.1, 50.8]]}, {"do": "wire", "points": [[63.5, 50.8], [38.1, 50.8]]}])
    text, _data = c.call("electronics_schematic", ops=[{"do": "optimize"}])
    c.ok("ops" not in text, "optimize of the wires: %s" % text)
    c.call("electronics_board", ops=[{"do": "outline", "size": [60, 40]}, {"do": "arrange"}])
    for op in (
        {"do": "route", "net": "GND", "points": [[40, 5], [50, 5], [50, 15]]}, {"do": "split", "at": [45, 5]}, {"do": "optimize"}, {"do": "miter", "at": [50, 5], "radius": 2, "way": "round"},
        {"do": "slice", "points": [[44, 0], [44, 10]], "width": 1}, {"do": "lock", "nets": ["GND"]}, {"do": "lock", "nets": ["GND"], "on": False}, {"do": "unroute", "at": [50, 10]},
        {"do": "lock", "everything": True}, {"do": "fanout", "net": "LED_A"}, {"do": "pour", "net": "GND", "layers": ["F.Cu", "B.Cu"]}, {"do": "stitch", "net": "GND", "pitch": 5},
        {"do": "draw", "shape": "circle", "points": [[30, 35], [32, 35]], "fill": True},
    ):
        step("electronics_board", ops=[op])
    c.ok(len(design().board.vias) > 20 and all(fp.locked for fp in design().board.footprints), "stitched and locked: %d vias" % len(design().board.vias))
    step("electronics_part", ops=[{"do": "copy", "part": "LED 0805", "name": "Status"}])
    step("electronics_part", ops=[{"do": "draw_symbol", "part": "Status", "shape": "circle", "points": [[0, 0], [3.81, 0]]}])
    step("electronics_part", ops=[{"do": "draw_footprint", "part": "Status", "text": "ST", "points": [[0, 2]]}])
    c.call("electronics_part", ops=[{"do": "update"}])
    c.call("electronics_to_design")
    step("electronics_to_design", show=["vias", "copper"])
    obj = electronics.designs(doc)[0]
    group = electronics_board3d.component(obj)
    c.ok(design().link.copper and design().link.options == {"vias": True, "plain": True} and any("opper" in one.Name + one.Label for one in group.Group), "copper in 3D: %s" % [one.Label for one in group.Group])
    step("electronics_to_design", show=["print"])
    c.ok(not design().link.copper and not design().link.options, "and as it was")
    steps = doc.UndoCount
    _text, data = c.call("electronics_to_design", enclosure={"split": 4})
    c.ok(doc.UndoCount == steps + 1 and data["enclosure"]["bodies"], "where the lid begins: %s" % data["enclosure"])
    before, steps, board = same(doc), doc.UndoCount, group.Name
    c.call("electronics_design", action="delete", design="Rest")
    c.ok(not electronics.designs(doc) and doc.UndoCount == steps + 1 and doc.getObject(board) is None, "deleted, with its board")
    doc.undo()
    c.ok(same(doc) == before and electronics_board3d.component(electronics.designs(doc)[0]) is not None, "and back")


def netlist_of(design):
    from fission180.ecad import netlist

    return {name.rsplit("/", 1)[-1]: sorted("%s.%s" % pin[:2] for pin in pins) for name, pins in netlist.build(design.schematic).nets.items()}


def in_3d(c, folder):
    """The board's edge from a sketch, in a design where the board stands elsewhere; what a case needs to know."""
    import FreeCAD as App

    c.call("new_design", name="Case")
    doc = App.ActiveDocument
    c.call("electronics_design", action="new", name="Lamp")
    c.call("electronics_schematic", ops=CIRCUIT)
    c.refused("no outline yet", "electronics_to_design")
    c.refused("follows no sketch", "electronics_to_design", outline="own")
    c.call("create_sketch", plane="XY", name="Edge", geometry=[{"rect": [10, 5, 50, 30]}, {"circle": [15, 25, 1.6]}])
    before, steps = same(doc), doc.UndoCount
    _text, data = c.call("electronics_to_design", outline="Edge")
    box = data["for_a_case"]
    c.ok(doc.UndoCount == steps + 1, "an outline from a sketch is one undo step, not %d" % (doc.UndoCount - steps))
    doc.undo()
    c.ok(same(doc) == before, "its undo")
    doc.redo()
    _text, data = c.call("electronics_board", ops=[{"do": "arrange"}, {"do": "hole", "at": [45, 9], "diameter": 3.2}])
    c.ok(data["board"]["size"] == [40, 25] and "outside_the_board" not in data, "the sketch's size: %s" % data)
    _text, data = c.call("electronics_to_design")
    case = data["for_a_case"]
    c.ok(set(case["connectors"]) == {"J1"} and abs(case["all"][3] - case["all"][0] - 40) < 0.1 and case["all"][5] > 8
         and abs(case["screw_holes"][0]["diameter"] - 3.2) < 1e-6, "for a case: %s, before %s" % (case, box))
    x, y, _z = case["screw_holes"][0]["at"]
    c.ok(case["all"][0] < x < case["all"][3] and case["all"][1] < y < case["all"][4], "the hole is in the board: %s" % case)
    steps = doc.UndoCount
    _text, data = c.call("electronics_to_design", enclosure={"wall": 3, "openings": {"J1": True}})
    base, lid = (doc.getObject(name) for name in data["enclosure"]["bodies"])
    c.ok(doc.UndoCount == steps + 1 and data["enclosure"]["openings"] == ["J1"] and len(base.Shape.Solids) == len(lid.Shape.Solids) == 1
         and abs(base.Shape.BoundBox.XLength - (40 + 2 + 6)) < 1e-6, "a box round it: %s, %d steps" % (data["enclosure"], doc.UndoCount - steps))
    _text, data = c.call("electronics_to_design", enclosure={"clearance": 2, "openings": {"J1": False}})
    c.ok(data["enclosure"]["openings"] == [] and abs(base.Shape.BoundBox.XLength - (40 + 4 + 6)) < 1e-6 and doc.UndoCount == steps + 2, "changed: %s, %.3f, %d steps: %s" % (data["enclosure"], base.Shape.BoundBox.XLength, doc.UndoCount - steps, doc.UndoNames[:4]))
    c.refused("not at the board's edge", "electronics_to_design", enclosure={"openings": {"R77": True}})
    _text, data = c.call("electronics_to_design", outline="own")
    from fission180 import electronics

    c.ok(not electronics.read(electronics.designs(doc)[0]).link.outline, "the link is broken")


def wrong(c, folder):
    """Nothing that is refused leaves a trace."""
    import FreeCAD as App

    doc = App.ActiveDocument
    before, steps = same(doc), doc.UndoCount
    sch, pcb = "electronics_schematic", "electronics_board"
    c.refused("ops[1]|R9|nothing was changed", sch, ops=[{"do": "place", "part": "Resistor 0805"}, {"do": "move", "refs": ["R9"], "by": [1, 1]}])
    c.refused("no part|Resistor", sch, ops=[{"do": "place", "part": "Resistor 0805x"}])
    c.refused("no pin Q|2 A", sch, ops=[{"do": "connect", "pins": ["D1.Q", "R1.1"]}])
    c.refused("needs part", sch, ops=[{"do": "place", "ref": "R5"}])
    c.refused("does not take", sch, ops=[{"do": "arrange", "value": "1"}])
    c.refused("ops", sch)
    c.refused("LED_A|+5V", sch, ops=[{"do": "connect", "pins": ["J1.1", "D1.A"]}])
    c.refused("no net", pcb, ops=[{"do": "pour", "net": "NOPE"}])
    c.refused("ops[1]", pcb, ops=[{"do": "place", "refs": ["R1"], "at": [5, 5]}, {"do": "place", "refs": ["R1"], "at": [5, 5], "side": "left"}])
    c.refused("one net", pcb, ops=[{"do": "route", "from": "J1.1", "to": "J1.2"}])
    c.refused("In1.Cu", pcb, ops=[{"do": "route", "from": "J1.1", "to": "R1.1", "layer": "In1.Cu"}])
    c.refused("2, 4, 6", pcb, ops=[{"do": "layers", "count": 3}])
    c.refused("no rule", "electronics_check", rules=["clearence"])
    c.refused("op, tran, dc or ac", "electronics_simulate", analysis="noise")
    c.refused("ac|DC 0 AC 1", "electronics_simulate", analysis="ac dec 10 10 1k")
    c.refused("no net", "electronics_simulate", supplies={"VIN": 5})
    c.refused("There is no V(X)", "electronics_simulate", analysis="tran 1m 5m", curves=["V(X)"])
    c.refused("no part", "electronics_library", action="show", part="LED 0806")
    c.refused("package family", "electronics_library", action="make", name="X1", symbol="R", package={"family": "NOPE"})
    c.refused("no pad for pin", "electronics_library", action="make", name="X2", pins=[{"number": "7"}], footprint="R_0805")
    c.refused("no electronics design", "electronics_info", design="Radio")
    c.refused("nothing at|there is", pcb, ops=[{"do": "delete", "at": [500, 500]}])
    if "path" in _tools()["electronics_design"]["input_schema"]["properties"]:
        c.refused("no file", "electronics_design", action="open", path=os.path.join(folder, "nothing.kicad_pro"))
        bad = os.path.join(folder, "bad.kicad_pcb")
        with open(bad, "w", encoding="utf-8") as handle:
            handle.write("(kicad_pcb (version 1")
        c.refused("could not be opened", "electronics_design", action="open", path=bad)
    c.ok(same(doc) == before and doc.UndoCount == steps, "a refusal leaves no trace: %s, %d steps" % (unlike(before, same(doc)), doc.UndoCount - steps))
    App.newDocument("Empty")
    c.refused("no electronics", "electronics_info")
    c.refused("electronics_design", sch, ops=CIRCUIT)


def _tools():
    from fission180.ai.catalog import registry

    return registry.BY_NAME


def _kinds(tool="electronics_check"):
    entry = _tools().get(tool)
    key = {"electronics_check": "which", "electronics_export": "what"}[tool]
    if entry is None:
        return ()
    one = entry["input_schema"]["properties"][key]
    return one.get("enum") or one["items"]["enum"]


def main():
    c = Checks()
    keep = os.environ.get("FISSION180_ELEC_KEEP")
    folder = keep or tempfile.mkdtemp(prefix="fission180-elec-ai-")
    os.makedirs(folder, exist_ok=True)
    try:
        path(c, folder)
        more(c, folder)
        wrong(c, folder)
        in_3d(c, folder)
        every_command(c, folder)
    except Exception:
        sys.stdout.write("%s BAD %s\n" % (WORDS, traceback.format_exc().replace("\n", " | ")))
    finally:
        if not keep:
            shutil.rmtree(folder, ignore_errors=True)
    sys.stdout.write("%s done %d\n" % (WORDS, c.count))
    sys.stdout.flush()
    os._exit(0)
