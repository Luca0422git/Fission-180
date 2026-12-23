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
        self.page.show_layers("Frame", False)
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

        size = [tp.px(n) for n in size]
        self.canvas.setFixedSize(*size)  # (in the file's pixels: sharp; the page's layout gives it another size as soon as the window runs)
        _core, _gui, widgets = tp._qt()
        widgets.QApplication.processEvents()
        self.canvas.view = View.around(tuple(v * G for v in box), *size, 0)
        self.canvas.changed()
        self.canvas._picture = None  # (else the last picture stretched, as while zooming)
        out = tp.to_pil(self.canvas.grab())
        self.canvas.setMinimumSize(1, 1)
        self.canvas.setMaximumSize(16777215, 16777215)
        return out



def pair(left, right, labels=("Before", "After"), to=True):
    """Two halves with the arrow between."""
    from PIL import Image

    out = Image.new("RGB", tp.SIZE, right.getpixel((1, 1)))
    out.paste(left, (0, 0))
    out.paste(right, (tp.SIZE[0] - right.size[0], 0))
    if to:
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


def panel_beside(s, box, panel, size, begin=None):
    """The sheet with one of the editor's panels, on the window's colour. `begin`: the widget of the panel the picture starts at."""
    _core, _gui, widgets = tp._qt()
    back = widgets.QFrame()
    back.setObjectName("Fission180TipBack")
    back.setStyleSheet("#Fission180TipBack { background: rgb(%d, %d, %d); }" % tp.PANEL)
    over = widgets.QVBoxLayout(back)
    over.setContentsMargins(0, 0, 0, 0)
    over.addWidget(panel)
    panel.show()
    back.resize(*size)
    back.show()
    tp.wait(80)
    shot = tp.grab(back)
    if begin is not None:
        top = begin.mapTo(back, begin.rect().topLeft()).y() - 6
        shot = shot.crop((0, tp.px(top), shot.size[0], min(shot.size[1], tp.px(top + 184))))
    out = beside(s.look(box), shot)
    back.deleteLater()
    return out


def words(panel, text_):
    """The panel's label with these words."""
    return next(one for one in panel.findChildren(tp._qt()[2].QLabel) if one.text() == text_)


def lamp(joined=True):
    """The connector, the resistor and the LED."""
    s = Sheet(("Pin header 1x02", 6, 10, 180), ("Resistor 0805", 14, 6, 90, "330"), ("LED 0805", 22, 6, 180))
    if joined:
        s.join(("J1", 1), ("R1", 1))
        s.join(("R1", 2), ("D1", 2))
        s.join(("D1", 1), ("J1", 2))
    return s


LAMP = (2, 1, 28, 15)
TALL = (0, 1, 15, 21)


def tall(joined=True):
    """The same circuit, upright: readable in half a picture."""
    s = Sheet(("Pin header 1x02", 3, 11, 180), ("Resistor 0805", 9, 6, 0, "330"), ("LED 0805", 9, 14, 90))
    if joined:
        s.join(("J1", 2), ("R1", 1))
        s.join(("R1", 2), ("D1", 2))
        s.join(("D1", 1), ("J1", 1))
    return s


@tp.picture("elec_new.png")
def new():
    s = lamp()
    return s.look(LAMP)


def sheet_and_board():
    """The same circuit in both editors, half a picture each."""
    from fission180 import electronics_pcb_ui

    s = tall()
    sheet = s.look(TALL, HALF)
    electronics_pcb_ui._first_parts(s.obj)
    page = electronics_pcb_ui.PcbPage(s.obj)
    page.show()
    page.canvas.setFixedSize(*HALF)
    tp.wait(50)
    page.canvas.fit()
    board = tp.grab(page.canvas)
    page.deleteLater()
    return sheet, board


@tp.picture("elec_switch_pcb.png")
def switch_pcb():
    return pair(*sheet_and_board(), ("Schematic", "Board"))


@tp.picture("elec_switch_sch.png")
def switch_sch():
    sheet, board = sheet_and_board()
    return pair(board, sheet, ("Board", "Schematic"))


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
    panel.search.setText("led 0805")
    panel.fill()
    tp.wait(100)
    s.page.place_component("LED 0805")
    s.canvas.tool.move(10 * G, 8 * G)
    panel.symbol.hide()
    panel.footprint.hide()
    return panel_beside(s, (1, 2, 29, 16), panel, (170, 184))


@tp.picture("elec_move.png")
def move():
    s = tall()
    s.choose(s.uid("D1"))
    before = s.look(TALL, HALF)
    s.do(s.ops.move, [s.uid("D1")], 3 * G, 0)
    s.choose(s.uid("D1"))
    return pair(before, s.look(TALL, HALF))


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
    s = tall()
    net_ = s.page.nets.pads[("R1", "1")]
    uid = max((one for one in s.ops.sheet_of(s.page.design).wires if s.page.net_name(one.uid) == net_), key=lambda w: abs(w.points[0][0] - w.points[-1][0])).uid
    s.choose(uid)
    box = (0, 0, 12, 16)
    before = s.look(box, HALF)
    s.do(s.ops.name_net, uid, "+5V", "all", s.page.path)
    return pair(before, s.look(box, HALF))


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
    s = Sheet(("BC547B", 10, 10))
    s.choose(s.uid("Q1"))
    box = (1, 2, 17, 20)
    before = s.look(box, HALF)
    s.do(s.ops.net_breakout, s.uid("Q1"), s.page.sheet)
    s.choose()
    return pair(before, s.look(box, HALF))


def bus():
    s = Sheet()
    one = s.do(s.ops.wire, [(4 * G, 5 * G), (4 * G, 18 * G)], bus=True).thing
    s.do(s.ops.name_net, one.uid, "D[0..3]", "all", s.page.path)
    return s, next(w.uid for w in s.ops.sheet_of(s.page.design).wires if w.bus)


@tp.picture("elec_bus.png")
def bus_():
    s, uid = bus()
    s.do(s.ops.bus_breakout, uid, 4 * G, 8 * G, s.page.path)
    s.choose(uid)
    return s.look((-2, 0, 24, 17))


@tp.picture("elec_bus_breakout.png")
def bus_breakout():
    s, uid = bus()
    before = s.look((0, 0, 13, 19), HALF)
    s.do(s.ops.bus_breakout, uid, 4 * G, 8 * G, s.page.path)
    return pair(before, s.look((0, 0, 13, 19), HALF))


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
    s = Sheet()
    box = s.do(s.ops.add_sheet, "Power supply", 4 * G, 4 * G, 8 * G, 7 * G).thing
    s.do(s.ops.add_sheet_pin, box.uid, "+5V", "bidirectional", "right")
    right = s.look((2, 0, 14, 16), HALF)
    s.page.show_sheet(box.file)
    port_ = next(one for one in s.ops.sheet_of(s.page.design, box.file).labels if one.text == "+5V")
    x, y = port_.x + 4 * G, port_.y + 4 * G
    s.do(s.ops.place_part, "Capacitor 0805", x, y, box.file, value="10u")
    s.do(s.ops.wire, [s.pin("C1", 1), (x, port_.y), (port_.x, port_.y)], box.file)
    s.choose(port_.uid)
    at = (port_.x / G, port_.y / G)
    return pair(s.look((at[0] - 4, at[1] - 5, at[0] + 8, at[1] + 11), HALF), right, ("Its page", "Its box"))


@tp.picture("elec_class.png")
def class_():
    from fission180.electronics_canvas import fill_menu

    s = tall()
    net_ = s.page.nets.pads[("R1", "1")]
    wires = [one for one in s.ops.sheet_of(s.page.design).wires if s.page.net_name(one.uid) == net_]
    top = min(one.points[0][1] for one in wires)
    uid = max(wires, key=lambda w: abs(w.points[0][0] - w.points[-1][0])).uid
    s.do(s.ops.net_class, uid, "Power", s.page.path, (s.pin("R1", 1)[0] - 3 * G, top))
    s.choose(uid)
    picture = s.look((-1, 1, 31, 18))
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
    """Nine pieces in a row, their ends marked; afterwards one wire for each straight run."""
    from fission180 import electronics
    from fission180.ecad import model as m

    s = Sheet(("Resistor 0805", 4, 11), ("Resistor 0805", 11, 11))
    (x1, y1), (x2, _y) = s.pin("R1", 1), s.pin("R2", 1)
    top = y1 - 4 * G
    chain = [(x1, y) for y in (y1, y1 - G, y1 - 2 * G, top)] + [(x1 + n * G, top) for n in (2, 3, 5)] + [(x2, y) for y in (top, y1 - 2 * G, y1)]
    with electronics.edit(s.obj, "Pieces") as design:
        s.ops.sheet_of(design).wires.extend(m.Wire([a, b]) for a, b in zip(chain, chain[1:]))
    s.page.refresh()
    box = (0, 1, 15, 21)

    def look():
        wires = [one.uid for one in s.ops.sheet_of(s.page.design).wires]
        s.choose(*wires)
        return s.look(box, HALF), "%d wires" % len(wires)

    before = look()
    s.choose()
    s.page.optimize()
    after = look()
    return pair(before[0], after[0], (before[1], after[1]))


@tp.picture("elec_delete.png")
def delete():
    s = tall()
    s.choose(s.uid("D1"))
    before = s.look(TALL, HALF)
    s.page.delete()
    return pair(before, s.look(TALL, HALF))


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
    return panel_beside(s, (1, 1, 29, 18), s.page.errors, (190, 184))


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
    tp.wait_for(lambda: panel.result is not None, "the simulation")
    tp.wait(100)
    plot = s.page.results().plot
    plot.setParent(None)
    plot.setMinimumSize(1, 1)
    plot.resize(320, 108)
    plot.show()
    tp.wait(50)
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
    s.page.show_panel(panel)
    s.choose(next(one.uid for one in s.ops.sheet_of(s.page.design).labels if one.text == "IN"))
    return panel_beside(s, (0, 3, 36, 16), panel, (210, 900), words(panel, "Supplies"))


@tp.picture("elec_model.png")
def model():
    s = Sheet(("NE555 SOIC-8", 9, 9))
    panel = s.page.simulation()
    s.page.show_panel(panel)
    panel.add_model(s.uid("U1"))
    s.choose(s.uid("U1"))
    return panel_beside(s, (2, 1, 34, 18), panel, (210, 1100), panel.model_head)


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
    return pair(halves[0], halves[1], ("Symbol", "Footprint"), to=False)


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


# -- the 3D board ----------------------------------------------------------------------------------------------------------
class Board:
    """A board in the 3D view: 50 x 30 mm, holes in its corners, a header at the left edge, a chip and small parts."""

    def __init__(self, move=(), back=()):
        from fission180 import electronics, electronics_board3d
        from fission180.ecad import board_ops, model
        from fission180.ecad.parts import packages

        mm = 1_000_000
        tp.new_design("Lamp")
        tp.doc().UndoMode = 1
        design = model.new_design("Lamp")
        board_ops.set_outline(design, board_ops.rectangle(0, 0, 50 * mm, 30 * mm, 3 * mm))
        for n, (x, y) in enumerate(((4, 4), (46, 4), (46, 26), (4, 26))):
            board_ops.place_footprint(design, packages.make("MountingHole_M3_3.2mm"), x * mm, y * mm, reference="H%d" % (n + 1))
        for name, reference, x, y, angle in (
            ("PinHeader_1x04_2.54mm", "J1", 2.3, 15, 0), ("SOIC-8", "U1", 20, 15, 0), ("R_1206", "R1", 32, 9, 0),
            ("C_1206", "C1", 32, 15, 0), ("LED_1206", "D1", 32, 21, 0),
        ):  # fmt: skip
            board_ops.place_footprint(design, packages.make(name), round(x * mm), y * mm, angle, reference=reference)
        self.obj = electronics.create(tp.doc(), "Lamp", design=design)
        self.b3d, self.ops, self.electronics = electronics_board3d, board_ops, electronics
        self.b3d.update(self.obj)
        self.ready()

    def ready(self):
        self.b3d.paint(tp.doc())
        tp.recompute()
        tp.settle()

    def body(self, reference=None):
        if reference is None:
            return next(one for one in self.b3d.component(self.obj).Group if one.TypeId == "PartDesign::Body")
        fp = self.ops.footprint(self.electronics.read(self.obj), reference)
        return self.b3d.part_of(self.obj, fp.uid).Group[0]

    def edit(self, change):
        with self.electronics.edit(self.obj, "Picture") as design:
            change(design)
        self.ready()

    def shot(self, *lit):
        return tp.render(highlight={self.body(one): ["Face%d" % (n + 1) for n in range(len(self.body(one).Shape.Faces))] for one in lit})

    def sheet(self, box):
        """The 2D board."""
        from fission180 import electronics_pcb_ui

        s = Sheet.__new__(Sheet)
        s.page = electronics_pcb_ui.PcbPage(self.obj)
        s.page.resize(1500, 900)
        s.page.show()
        s.canvas = s.page.canvas
        return s.look(tuple(v * 1_000_000 / G for v in box), HALF)


def _outline_sketch():
    """A board's outline as a sketch: a corner cut off, a round hole."""
    from fission180 import bodies

    sk = tp.sketch("XY", into=bodies.new_body(tp.doc(), "Outline"))
    spots = [(0, 0), (50, 0), (50, 20), (40, 30), (0, 30)]
    for a, b in zip(spots, spots[1:] + spots[:1]):
        tp.line(sk, a, b)
    tp.circle(sk, 10, 15, 4)
    tp.recompute()
    return sk


def _create_pcb(sketch, linked):
    from fission180 import electronics, electronics_board3d, electronics_sketch

    obj = electronics.create(tp.doc(), "Lamp")
    (electronics_sketch.link if linked else electronics_sketch.copy)(obj, sketch)
    electronics_board3d.update(obj)
    electronics_board3d.paint(tp.doc())
    tp.recompute()
    tp.settle()
    return obj


@tp.picture("elec_pcb_associative.png")
def pcb_associative():
    tp.new_design("Lamp")
    sk = _outline_sketch()
    tp.show(sk)
    tp.camera()
    before = tp.render()
    _create_pcb(sk, True)
    return tp.before_after(before, tp.render(), ("Sketch", "Board"))


@tp.picture("elec_pcb_independent.png")
def pcb_independent():
    from fission180 import electronics_sketch

    tp.new_design("Lamp")
    block = tp.box(50, 30, 8)
    tp.camera()
    face = tp.face_at(block, (25, 15, 8))
    before = tp.render(highlight={block: [face]})
    sketch = electronics_sketch.sketch_of_face(block, face)
    tp.recompute()
    _create_pcb(sketch, False)
    tp.hide(tp.body(), block, sketch)
    return tp.before_after(before, tp.render(), ("Face", "Board"))


@tp.picture("elec_link_outline.png")
def link_outline():
    from fission180 import electronics_sketch, electronics_board3d

    b = Board()
    tp.camera()
    before = b.shot()
    sk = _outline_sketch()
    tp.hide(sk)
    electronics_sketch.link(b.obj, sk)
    electronics_board3d.update(b.obj)
    b.ready()
    return tp.before_after(before, b.shot(), ("Before", "Linked"))


@tp.picture("elec_push2d.png")
def push2d():
    b = Board()
    b.edit(lambda d: b.ops.move(d, [b.ops.footprint(d, "R1").uid], 8_000_000, 0))
    tp.camera()
    shot = b.shot("R1")
    left = tp._frame(shot, shot.box, tuple(tp.px(n) for n in HALF))
    return pair(left, b.sheet((-2, -3, 52, 33)), ("3D PCB", "2D PCB"))


@tp.picture("elec_settings3d.png")
def settings3d():
    from fission180 import electronics_board3d_ui

    b = Board()
    tp.camera()
    shot = b.shot()
    electronics_board3d_ui._dialog(lambda: electronics_board3d_ui.SettingsPanel(tp.doc(), b.obj))
    return tp.with_dialog(shot, tp.grab(tp.wait_for_panel()))


@tp.picture("elec_hole3d.png")
def hole3d():
    mm = 1_000_000
    b = Board()
    tp.camera()
    before = b.shot()
    b.edit(lambda d: b.ops.add_mounting_hole(d, 41 * mm, 15 * mm, 5 * mm, 8 * mm))
    return tp.before_after(before, b.shot())


@tp.picture("elec_enclosure.png")
def enclosure():
    from fission180 import electronics_enclosure

    b = Board()
    tp.camera()
    before = b.shot()
    part = electronics_enclosure.make(b.obj)
    data = electronics_enclosure._load(part)
    tp.hide(tp.doc().getObject(data["lid"]))
    b.ready()
    return tp.before_after(before, b.shot(), ("Board", "Lid hidden"))


@tp.picture("elec_part_move.png")
def part_move():
    b = Board()
    tp.camera()
    before = b.shot("U1")
    b.edit(lambda d: b.ops.move(d, [b.ops.footprint(d, "U1").uid], -8_000_000, 0))
    return tp.before_after(before, b.shot("U1"))


@tp.picture("elec_part_flip.png")
def part_flip():
    b = Board()
    tp.camera((0.6, 1, 0.55))  # (from below: the back shows)
    before = b.shot()
    b.edit(lambda d: b.ops.flip(d, [b.ops.footprint(d, "U1").uid]))
    return tp.before_after(before, b.shot("U1"), ("Back, before", "Back, after"))
