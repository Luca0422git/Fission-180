# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tooltip pictures of the ELECTRONICS workspace: tools/fission180/make_tip_pictures.sh electronics [picture ...].

SCHEMATIC: small circuits of Fission 180's own library in the schematic editor's real page (electronics_sch_ui.SchematicPage), made and
changed by its own commands; what a tool works on is chosen (blue), what hangs on the pointer is the tool's own picture. The other
tabs of the workspace add their pictures below."""

import tip_pictures as tp

G = 2_540_000  # a step of the schematic's grid
WHOLE = tp.POINTS
HALF = ((tp.POINTS[0] - 30) // 2, tp.POINTS[1])


# -- the schematic ---------------------------------------------------------------------------------------------------------
class Sheet:
    """A page of its own with a new design. `box`: what a picture shows, in steps of the grid (x1, y1, x2, y2)."""

    def __init__(self, *parts):
        from fission180 import electronics, electronics_sch_ui
        from fission180.ecad import sch_ops

        tp.new_design("Lamp")
        tp.doc().UndoMode = 1
        self.ops = sch_ops
        self.obj = electronics.create(tp.doc(), "Lamp")
        self.page = electronics_sch_ui.SchematicPage(self.obj)
        self.page.resize(1500, 900)
        self.page.show()
        self.canvas = self.page.canvas
        for name, x, y, *more in parts:
            self.place(name, x, y, *more)

    def do(self, function, *args, **more):
        did = self.page.do("Picture", function, *args, connects=True, **more)
        if did is None:
            raise RuntimeError(self.page.words.text())
        return did

    def place(self, name, x, y, angle=0, value=None, reference=None):
        return self.do(self.ops.place_part, name, x * G, y * G, angle=angle, value=value, reference=reference).thing

    def pin(self, name, number):
        return self.ops.pin_place(self.page.design, name, number)[1:]

    def wire(self, *points):
        """From ends (("R1", 2) or steps of the grid) with right angles."""
        spots = [self.pin(*one) if isinstance(one[0], str) else (one[0] * G, one[1] * G) for one in points]
        return self.do(self.ops.wire, spots).thing

    def join(self, one, two):
        return self.do(self.ops.connect, one, two)

    def uid(self, name):
        return self.ops.symbol_called(self.page.design, name)[0][2].uid

    def choose(self, *keys):
        self.canvas.choose(list(keys))

    def look(self, box, size=WHOLE):
        """The sheet itself, `size` in points."""
        from fission180.electronics_canvas import View

        self.canvas.setMinimumSize(1, 1)
        old = self.canvas.size()
        self.canvas.resize(*size)
        self.canvas.view = View.around(tuple(v * G for v in box), *size, 0)
        self.canvas.changed()
        out = tp.grab(self.canvas)
        self.canvas.resize(old)
        return out

    def widget(self, thing, width=None, height=None):
        if width:
            thing.resize(width, height or thing.height())
        return tp.grab(thing)


def pair(left, right, labels=("Before", "After")):
    """Two halves with the arrow between."""
    from PIL import Image

    out = Image.new("RGB", tp.SIZE, tp.BACKGROUND)
    out.paste(left, (0, 0))
    out.paste(right, (tp.SIZE[0] - right.size[0], 0))
    tp.arrow(out, left.size[0] + tp.px(6), tp.SIZE[0] - right.size[0] - tp.px(6), tp.SIZE[1] // 2)
    for x, words in zip((left.size[0] // 2, tp.SIZE[0] - right.size[0] // 2), labels or ()):
        tp.text(out, (x, tp.SIZE[1] - tp.px(6)), words, px=11, anchor="mb")
    return out


def beside(picture, panel):
    """The sheet, and over its right side a panel of the editor."""
    out = picture.copy()
    high = min(panel.size[1], out.size[1] - tp.px(16))
    panel = panel.crop((0, 0, panel.size[0], high))
    out.paste(panel, (out.size[0] - panel.size[0] - tp.px(8), tp.px(8)))
    return out


def lamp(joined=True):
    """The connector, the resistor and the LED."""
    s = Sheet(("Pin header 1x02", 6, 10, 180), ("Resistor 0805", 14, 6, 90, "330"), ("LED 0805", 22, 6, 180))
    if joined:
        s.join(("J1", 1), ("R1", 1))
        s.join(("R1", 2), ("D1", 2))
        s.join(("D1", 1), ("J1", 2))
    return s


LAMP = (2, 1, 28, 15)


@tp.picture("elec_new.png")
def new():
    s = lamp()
    return s.look(LAMP)


@tp.picture("elec_switch_pcb.png")
def switch_pcb():
    from fission180 import electronics_pcb_ui

    s = lamp()
    left = s.look((3, 1, 27, 15), HALF)
    electronics_pcb_ui._first_parts(s.obj)
    page = electronics_pcb_ui.PcbPage(s.obj)
    page.show()
    page.canvas.setMinimumSize(1, 1)
    page.canvas.resize(*HALF)
    tp.wait_for(lambda: True, "the board")
    page.canvas.fit()
    right = tp.grab(page.canvas)
    page.deleteLater()
    return pair(left, right, ("Schematic", "Board"))


@tp.picture("elec_board3d.png")
def board3d():
    from fission180 import electronics, electronics_board3d
    from fission180.ecad import board_ops, sync
    from fission180.ecad import model as m

    s = lamp()
    with electronics.edit(s.obj, "Board") as design:
        sync.follow(design)
        design.board.graphics.append(m.Graphic("rect", [(0, 0), (30_000_000, 20_000_000)], layer="Edge.Cuts", uid=m.new_uid()))
        for name, x, y, angle in (("J1", 4, 9, 0), ("R1", 14, 6, 0), ("D1", 23, 12, 0)):
            one = next(fp for fp in design.board.footprints if fp.reference == name)
            board_ops.move_to(design, one.uid, x * 1_000_000, y * 1_000_000, angle)
    electronics_board3d.update(s.obj)
    tp.recompute()
    tp.settle()
    tp.camera()
    return tp.finish(tp.render())


@tp.picture("elec_place.png")
def place():
    s = Sheet(("Pin header 1x02", 4, 9, 180))
    panel = s.page.place_panel
    s.page.show_panel(panel)
    panel.search.setText("led 0805")
    panel.fill()
    tp.wait(100)
    s.page.place_component("LED 0805")
    s.canvas.tool.move(9 * G, 8 * G)
    return beside(s.look((1, 2, 27, 15)), tp.grab(s.page.panels).crop((0, 0, tp.px(170), tp.px(184))))


@tp.picture("elec_move.png")
def move():
    s = lamp()
    left_box = (3, 0, 27, 15)
    s.choose(s.uid("R1"))
    before = s.look(left_box, HALF)
    s.do(s.ops.move, [s.uid("R1")], 0, 5 * G)
    s.choose(s.uid("R1"))
    return pair(before, s.look(left_box, HALF))


@tp.picture("elec_net.png")
def net():
    s = lamp(False)
    s.join(("R1", 2), ("D1", 2))
    tool = s.page.net()
    tool.press(*s.pin("J1", 1))
    tool.release(*s.pin("J1", 1))
    tool.move(*s.pin("R1", 1))
    return s.look(LAMP)


@tp.picture("elec_name.png")
def name():
    s = lamp()
    wire = s.page._things[next(one.uid for one in s.ops.sheet_of(s.page.design).wires if s.page.net_name(one.uid) == s.page.nets.pads[("R1", "1")])]
    s.choose(wire.uid)
    before = s.look((3, 1, 21, 13), HALF)
    s.do(s.ops.name_net, wire.uid, "+5V", "all", s.page.path)
    return pair(before, s.look((3, 1, 21, 13), HALF))


@tp.picture("elec_label.png")
def label():
    s = Sheet(("Resistor 0805", 8, 7, 90, "330"), ("LED 0805", 22, 7, 180))
    s.wire(("R1", 2), (12, 7))
    s.wire(("D1", 2), (18, 7))
    s.do(s.ops.label, "LED_A", 12 * G, 7 * G)
    s.page.start_label(text="LED_A").move(18 * G, 7 * G)
    s.canvas.tool.state["angle"] = 180
    s.canvas.tool.move(18 * G, 7 * G)
    return s.look((4, 2, 26, 12))


def cross():
    s = Sheet()
    s.wire((2, 5), (12, 5))
    s.wire((7, 1), (7, 9))
    return s


@tp.picture("elec_junction.png")
def junction():
    s = cross()
    before = s.look((2.6, 1, 11.4, 10), HALF)
    s.do(s.ops.junction, 7 * G, 5 * G)
    return pair(before, s.look((2.6, 1, 11.4, 10), HALF), ("Two nets", "One net"))


CHIP = (4, 2, 28, 18)


def chip(*more):
    return Sheet(("LM358 SOIC-8", 12, 9), *more)


@tp.picture("elec_no_connect.png")
def no_connect():
    s = Sheet(("NE555 SOIC-8", 14, 10))
    s.do(s.ops.no_connect, *s.pin("U1", 5))
    s.page.no_connect().move(*s.pin("U1", 7))
    return s.look((4, 3, 24, 17))


@tp.picture("elec_net_breakout.png")
def net_breakout():
    s = Sheet(("NE555 SOIC-8", 14, 11))
    s.choose(s.uid("U1"))
    box = (4, 1, 24, 21)
    before = s.look(box, HALF)
    s.do(s.ops.net_breakout, s.uid("U1"), s.page.sheet)
    s.choose()
    return pair(before, s.look(box, HALF))


def bus():
    s = Sheet()
    one = s.do(s.ops.wire, [(4 * G, 2 * G), (4 * G, 15 * G)], bus=True).thing
    s.do(s.ops.name_net, one.uid, "D[0..3]", "all", s.page.path)
    return s, next(w.uid for w in s.ops.sheet_of(s.page.design).wires if w.bus)


@tp.picture("elec_bus.png")
def bus_():
    s, uid = bus()
    s.do(s.ops.bus_breakout, uid, 4 * G, 5 * G, s.page.path)
    s.choose(uid)
    return s.look((0, 1, 18, 14))


@tp.picture("elec_bus_breakout.png")
def bus_breakout():
    s, uid = bus()
    before = s.look((0, 1, 12, 16), HALF)
    s.do(s.ops.bus_breakout, uid, 4 * G, 5 * G, s.page.path)
    return pair(before, s.look((0, 1, 12, 16), HALF))


def module_sheet():
    s = Sheet()
    box = s.do(s.ops.add_sheet, "Power supply", 7 * G, 4 * G, 10 * G, 7 * G).thing
    for n, (text, side) in enumerate((("VIN", "left"), ("+5V", "right"), ("GND", "right"))):
        s.do(s.ops.add_sheet_pin, box.uid, text, "bidirectional", side)
    return s, box


@tp.picture("elec_module.png")
def module():
    s, box = module_sheet()
    s.choose(box.uid)
    return s.look((2, 1, 22, 13))


@tp.picture("elec_port.png")
def port():
    s, box = module_sheet()
    right = s.look((4, 2, 20, 13), HALF)
    s.page.show_sheet(box.file)
    s.place("Capacitor 0805", 8, 10)
    s.wire(("C1", 1), (8, 6), (14, 6))
    s.do(s.ops.label, "+5V", 14 * G, 6 * G, s.page.sheet, "sheet", 0, "bidirectional")
    return pair(s.look((3, 2, 19, 14), HALF), right, ("The module's page", "Its box"))


@tp.picture("elec_class.png")
def class_():
    from fission180.electronics_canvas import fill_menu

    s = lamp()
    uid = next(one.uid for one in s.ops.sheet_of(s.page.design).wires if s.page.net_name(one.uid) == s.page.nets.pads[("R1", "1")])
    s.do(s.ops.net_class, uid, "Power", s.page.path, None)
    s.choose(uid)
    picture = s.look(LAMP)
    _core, _gui, widgets = tp._qt()
    menu = widgets.QMenu(s.page)
    fill_menu(menu, s.page.class_entries(uid))
    menu.resize(menu.sizeHint())
    return beside(picture, tp.grab(menu))


@tp.picture("elec_rotate.png")
def rotate():
    s = Sheet(("Resistor 0805", 8, 7, 0, "330"), ("LED 0805", 16, 10, 90))
    s.join(("R1", 2), ("D1", 2))
    s.choose(s.uid("R1"))
    box = (3, 2, 21, 14)
    before = s.look(box, HALF)
    s.do(s.ops.turn, [s.uid("R1")])
    return pair(before, s.look(box, HALF))


@tp.picture("elec_mirror.png")
def mirror():
    s = Sheet(("BC547B", 9, 7))
    s.choose(s.uid("Q1"))
    box = (3, 2, 15, 12)
    before = s.look(box, HALF)
    s.page.mirror()
    return pair(before, s.look(box, HALF))


@tp.picture("elec_align.png")
def align():
    s = Sheet(("Resistor 0805", 5, 4), ("Resistor 0805", 9, 7), ("Resistor 0805", 13, 5))
    uids = [s.uid(n) for n in ("R1", "R2", "R3")]
    s.choose(*uids)
    box = (2, 0, 18, 12)
    before = s.look(box, HALF)
    s.page.align_to(uids, "top")
    return pair(before, s.look(box, HALF))


@tp.picture("elec_value.png")
def value():
    s = Sheet(("Resistor 0805", 8, 6))
    s.choose(s.uid("R1"))
    box = (3, 1, 15, 11)
    before = s.look(box, HALF)
    s.do(s.ops.set_field, s.uid("R1"), "Value", "330")
    return pair(before, s.look(box, HALF))


def inspected(s, box, *uids):
    """The sheet with the Inspector over it."""
    s.choose(*uids)
    s.page.show_panel(s.page.inspector)
    tp.wait(50)
    s.page.inspector.refresh()
    s.page.split.setSizes([1180, 320])
    tp.wait(50)
    return beside(s.look(box), s.widget(s.page.inspector.widget(), 176, 184))


@tp.picture("elec_attribute.png")
def attribute():
    s = Sheet(("BC547B", 6, 7))
    s.do(s.ops.set_field, s.uid("Q1"), "MPN", "BC547BTA")
    s.do(s.ops.set_field, s.uid("Q1"), "Manufacturer", "onsemi")
    s.choose(s.uid("Q1"))
    s.page.show_panel(s.page.inspector)
    s.page.inspector.refresh()
    tp.wait(50)
    _core, _gui, widgets = tp._qt()
    table = s.page.inspector.widget().findChild(widgets.QTableWidget)
    table.resize(180, 170)
    return beside(s.look((1, 2, 27, 15)), tp.grab(table))


@tp.picture("elec_replace.png")
def replace():
    s = Sheet(("LED 0805", 9, 6, 0))
    s.wire(("D1", 1), (5, 6))
    s.wire(("D1", 2), (13, 6))
    s.choose(s.uid("D1"))
    box = (3, 1, 15, 11)
    before = s.look(box, HALF)
    s.page.replace_with([s.uid("D1")], "1N4148")
    return pair(before, s.look(box, HALF))


@tp.picture("elec_gate_swap.png")
def gate_swap():
    s = Sheet()
    one = s.place("LM358 SOIC-8", 8, 6)
    two = s.do(s.ops.place_part, "LM358 SOIC-8", 8 * G, 15 * G, unit=2, reference="U1").thing
    s.choose(one.uid, two.uid)
    box = (1, 1, 16, 20)
    before = s.look(box, HALF)
    s.do(s.ops.swap_unit, one.uid, 2, s.page.path)
    return pair(before, s.look(box, HALF))


@tp.picture("elec_renumber.png")
def renumber():
    s = Sheet()
    for n, (name_, x) in enumerate((("R7", 4), ("R3", 9), ("R12", 14))):
        s.place("Resistor 0805", x, 6, 0, None, name_)
    box = (1, 1, 19, 11)
    before = s.look(box, HALF)
    s.page.renumber()
    return pair(before, s.look(box, HALF))


@tp.picture("elec_optimize.png")
def optimize():
    s = Sheet(("Resistor 0805", 4, 9), ("Resistor 0805", 14, 9))
    x1, y1 = s.pin("R1", 1)
    x2, _y = s.pin("R2", 1)
    from fission180 import electronics
    from fission180.ecad import model as m

    with electronics.edit(s.obj, "Pieces") as design:
        wires = s.ops.sheet_of(design).wires
        chain = [(x1, y1), (x1, y1 - 2 * G), (x1 + 3 * G, y1 - 2 * G), (x1 + 3 * G, y1 - 4 * G), (x1 + 6 * G, y1 - 4 * G), (x1 + 6 * G, y1 - 2 * G), (x2, y1 - 2 * G), (x2, y1)]
        wires += [m.Wire([a, b]) for a, b in zip(chain, chain[1:])]
    s.page.refresh()
    box = (1, 0, 18, 13)
    s.choose(*[one.uid for one in s.ops.sheet_of(s.page.design).wires])
    before = s.look(box, HALF)
    s.choose()
    s.page.optimize()
    return pair(before, s.look(box, HALF))


@tp.picture("elec_delete.png")
def delete():
    s = lamp()
    s.choose(s.uid("D1"))
    box = (3, 1, 27, 15)
    before = s.look(box, HALF)
    s.page.delete()
    return pair(before, s.look(box, HALF))


def drawn(kind, points, **more):
    """A sheet with a small circuit and a drawing on it."""
    from fission180.ecad import model as m
    from fission180.electronics_sch_ui import add_graphic

    s = Sheet(("Resistor 0805", 8, 7, 0, "330"), ("LED 0805", 14, 7, 90))
    s.join(("R1", 1), ("D1", 2))
    one = m.Graphic(kind=kind, points=[(round(x * G), round(y * G)) for x, y in points], uid=m.new_uid(), **more)
    s.do(add_graphic, one, s.page.sheet)
    if kind != "text":
        s.choose(one.uid)
    return s.look((1, 0, 23, 14))


@tp.picture("elec_line.png")
def line():
    return drawn("polyline", [(4, 11.5), (18, 11.5), (18, 2.5)])


@tp.picture("elec_text.png")
def text():
    from fission180.ecad import model as m

    return drawn("text", [(4, 12)], text="Status light, 9 mA", style=m.TextStyle(height=2_000_000, justify="left"))


@tp.picture("elec_arc.png")
def arc():
    return drawn("arc", [(4, 11), (11, 13), (18, 11)])


@tp.picture("elec_circle.png")
def circle():
    return drawn("circle", [(11.5, 7), (17, 7)])


@tp.picture("elec_rectangle.png")
def rectangle():
    return drawn("rect", [(4.5, 1.5), (18.5, 12.5)])


@tp.picture("elec_polygon.png")
def polygon():
    return drawn("poly", [(11.5, 0.8), (20, 7), (11.5, 13.2), (3, 7)])


def unfinished():
    s = Sheet(("NE555 SOIC-8", 9, 9), ("+5V", 9, 3))
    s.join(("U1", 8), (9 * G, 3 * G))
    s.page.check()
    return s


@tp.picture("elec_erc.png")
def erc():
    s = unfinished()
    s.page.show_panel(s.page.errors)
    s.page.canvas.choose([])
    return s.look((1, 1, 23, 16))


@tp.picture("elec_errors.png")
def errors():
    s = unfinished()
    s.page.show_panel(s.page.errors)
    s.page.split.setSizes([1180, 320])
    tp.wait(50)
    panel = s.page.errors
    panel.setParent(None)
    panel.resize(200, 184)
    panel.show()
    tp.wait(50)
    out = beside(s.look((1, 1, 27, 16)), tp.grab(panel))
    panel.deleteLater()
    return out


def filter_(kind="time"):
    """A square wave through a resistor into a capacitor."""
    s = Sheet(("Resistor 0805", 9, 6, 90, "1k"), ("Capacitor 0805", 14, 9, 0, "1u"), ("GND", 14, 13))
    s.wire(("R1", 1), (4, 6))
    s.do(s.ops.label, "IN", 4 * G, 6 * G, angle=180)
    s.join(("R1", 2), ("C1", 1))
    s.join(("C1", 2), (14 * G, 13 * G))
    wire = next(one.uid for one in s.ops.sheet_of(s.page.design).wires if s.page.net_name(one.uid) == s.page.nets.pads[("R1", "2")])
    s.do(s.ops.name_net, wire, "OUT", "all", s.page.path)
    return s


@tp.picture("elec_simulate.png")
def simulate():
    return simulated(["V(IN)", "V(OUT)"])


def simulated(probes, kind="tran"):
    """The page after the real simulation: the sheet above, its curves below."""
    from PIL import Image

    from fission180 import electronics
    from fission180.ecad import sim_setup

    s = filter_()
    with electronics.edit(s.obj, "Setup") as design:
        setup = sim_setup.of(design)
        setup.update(kind=kind, probes=list(probes))
        setup["tran"]["stop"] = "10 ms"
        setup["supplies"]["IN"] = {"kind": "square", "low": "0", "high": "5", "rate": "200", "share": "50"} if kind == "tran" else {
            "kind": "sine", "middle": "0", "height": "1", "rate": "1k"}
        design.simulation = setup
    s.page.refresh()
    panel = s.page.simulation()
    s.page.show_panel(panel)
    panel.run()
    tp.wait_for(lambda: s.page.results().result is not None, "the simulation")
    tp.wait(100)
    plot = s.page.results().plot
    plot.setParent(None)
    plot.setMinimumSize(1, 1)
    plot.resize(320, 108)
    plot.show()
    out = Image.new("RGB", tp.SIZE, tp.BACKGROUND)
    out.paste(s.look((-1, 3, 24, 11), (320, 92)), (0, 0))
    out.paste(tp.grab(plot), (0, tp.px(92)))
    plot.deleteLater()
    return out


@tp.picture("elec_probe_v.png")
def probe_v():
    return simulated(["V(OUT)"])


@tp.picture("elec_probe_phase.png")
def probe_phase():
    return simulated(["P(V(OUT))"], "ac")


def panel_beside(s, box, panel, size):
    panel.setParent(None)
    panel.resize(*size)
    panel.show()
    tp.wait(50)
    out = beside(s.look(box), tp.grab(panel))
    panel.deleteLater()
    return out


@tp.picture("elec_source.png")
def source():
    from fission180 import electronics
    from fission180.ecad import sim_setup

    s = filter_()
    with electronics.edit(s.obj, "Setup") as design:
        setup = sim_setup.of(design)
        setup.update(kind="tran")
        setup["supplies"]["IN"] = dict(sim_setup.FIRST["sine"])
        design.simulation = setup
    s.page.refresh()
    panel = s.page.simulation()
    panel.refresh()
    s.choose(next(one.uid for one in s.ops.sheet_of(s.page.design).labels if one.text == "IN"))
    return panel_beside(s, (0, 3, 36, 16), panel, (196, 184))


@tp.picture("elec_model.png")
def model():
    s = Sheet(("NE555 SOIC-8", 9, 9))
    panel = s.page.simulation()
    s.page.show_panel(panel)
    panel.add_model(s.uid("U1"))
    s.choose(s.uid("U1"))
    return panel_beside(s, (2, 1, 34, 18), panel, (196, 184))


@tp.picture("elec_script.png")
def script():
    """The file on the left, what it made on the right."""
    import json
    import os
    import tempfile

    s = Sheet()
    ops = [{"do": "place", "part": "Resistor 0805", "ref": "R1", "nets": {"1": "+5V", "2": "LED"}}, {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED", "K": "GND"}}]
    path = os.path.join(tempfile.mkdtemp(), "lamp.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(ops, handle)
    if not s.page.run_script(path):
        raise RuntimeError(s.page.words.text())
    from PIL import Image

    left = Image.new("RGB", (HALF[0] * tp.K, HALF[1] * tp.K), tp.PANEL)
    for n, words in enumerate(("[", ' {"do": "place",', '  "part": "Resistor', '           0805",', '  "ref": "R1",', '  "nets": {', '    "1": "+5V",', '    "2": "LED"}},', " ...", "]")):
        tp.text(left, (tp.px(8), tp.px(12 + 15 * n)), words, color=tp.TEXT, px=11)
    s.canvas.fit()
    b = s.canvas.scene.box(list(s.page._things))
    m_ = 2 * G
    return pair(left, s.look(tuple(v / G for v in (b[0] - m_, b[1] - m_, b[2] + m_, b[3] + m_)), HALF), ("The file", "The circuit"))


@tp.picture("elec_library.png")
def library():
    """The symbol and the footprint of one part, as the Place panel shows them."""
    s = Sheet()
    panel = s.page.place_panel
    s.page.show_panel(panel)
    panel.search.setText("USB-C receptacle")
    panel.fill()
    tp.wait(150)
    views = [one for one in panel.findChildren(tp._qt()[2].QWidget) if one.objectName().startswith("Fission180ElecPreview")] or [panel.symbol, panel.footprint]
    halves = []
    for one in views[:2]:
        one.setParent(None)
        one.setMinimumSize(1, 1)
        one.setMaximumSize(9999, 9999)
        one.resize(*HALF)
        one.show()
        tp.wait(50)
        halves.append(tp.grab(one))
        one.deleteLater()
    return pair(halves[0], halves[1], ("Symbol", "Footprint"))


@tp.picture("elec_select.png")
def select():
    s = lamp()
    s.choose(s.uid("R1"), s.uid("D1"))
    return s.look(LAMP)


@tp.picture("elec_info.png")
def info():
    s = lamp()
    s.choose(s.uid("R1"))
    s.page.show_panel(s.page.inspector)
    s.page.inspector.refresh()
    tp.wait(50)
    return panel_beside(s, (9, 0, 37, 17), s.page.inspector.takeWidget(), (188, 184))


@tp.picture("elec_find.png")
def find():
    s = lamp()
    s.page.show_panel(s.page.finder)
    s.page.finder.look()
    s.choose(s.uid("D1"))
    tp.wait(50)
    return panel_beside(s, (17, 0, 45, 17), s.page.finder, (170, 150))


@tp.picture("elec_grid.png")
def grid():
    s = Sheet(("Resistor 0805", 6, 5), ("LED 0805", 11, 5))
    s.canvas.grid.style = "lines"
    return s.look((2, 0, 18, 10))


@tp.picture("elec_layers.png")
def layers():
    from fission180.electronics_canvas import fill_menu

    s = lamp()
    s.page.show_layers("Names, Values and Labels", False)
    picture = s.look((2, 1, 34, 18))
    _core, _gui, widgets = tp._qt()
    menu = widgets.QMenu(s.page)
    fill_menu(menu, s.page.layer_entries())
    menu.resize(menu.sizeHint())
    return beside(picture, tp.grab(menu))
