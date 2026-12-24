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
    for one in [panel] + panel.findChildren(widgets.QScrollArea):
        if isinstance(one, widgets.QScrollArea):
            one.setHorizontalScrollBarPolicy(tp._qt()[0].Qt.ScrollBarAlwaysOff)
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


def scaled(s, box, panel, width, real=340, high=300):
    """The same with a wide panel made smaller: `real` points wide on the screen, `width` in the picture."""
    from PIL import Image

    _core, _gui, widgets = tp._qt()
    back = widgets.QFrame()
    back.setObjectName("Fission180TipBack")
    back.setStyleSheet("#Fission180TipBack { background: rgb(%d, %d, %d); }" % tp.PANEL)
    over = widgets.QVBoxLayout(back)
    over.setContentsMargins(0, 0, 0, 0)
    over.addWidget(panel)
    panel.show()
    back.resize(real, high)
    back.show()
    tp.wait(80)
    shot = tp.grab(back)
    out = beside(s.look(box), shot.resize((tp.px(width), round(shot.height * tp.px(width) / shot.width)), Image.LANCZOS))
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


# -- the 2D board ----------------------------------------------------------------------------------------------------------
MM = 1_000_000
PLACES = (("J1", 5, 10, 180), ("R1", 14, 6, 0), ("D1", 23, 10, 90))
WIDE = (-2, -0.6, 32, 20.6)


class Board2D:
    """The board editor's real page on the lamp of the schematic: 30 x 20 mm, J1, R1, D1. Places are mm from the board's upper left corner."""

    def __init__(self, routed=True, outline=True, placed=True):
        from fission180 import electronics, electronics_pcb_ui
        from fission180.ecad import board_ops, sync

        self.ops = board_ops
        self.sheet = tall()
        self.obj = self.sheet.obj
        with electronics.edit(self.obj, "Board") as design:
            sync.follow(design)
            if outline:
                board_ops.set_outline(design, board_ops.rectangle(0, 0, 30 * MM, 20 * MM, 2 * MM))
            for name, x, y, angle in PLACES if placed else ():
                board_ops.move_to(design, self.part(name, design).uid, x * MM, y * MM, angle)
        self.page = electronics_pcb_ui.PcbPage(self.obj)
        self.page.resize(1500, 900)
        self.page.show()
        self.canvas = self.page.canvas
        tp.wait(50)
        self.canvas.go_to(tuple(v * MM for v in WIDE), 0.9)
        if routed:
            self.route()

    @property
    def design(self):
        return self.page.design

    def part(self, name, design=None):
        return next(fp for fp in (design or self.design).board.footprints if fp.reference == name)

    def pad(self, name, number):
        from fission180.ecad import place

        fp = self.part(name)
        x, y = place.pad_position(fp, next(pad for pad in fp.pads if pad.number == str(number)))
        return x / MM, y / MM

    def net(self, name, number):
        return next(pad.net for pad in self.part(name).pads if pad.number == str(number))

    def do(self, function, *args, **more):
        got = self.page.edit("Picture", lambda design: function(design, *args, **more), None)
        if got is None:
            raise RuntimeError(self.page.refused)
        return got

    def tracks(self, points, net, layer="F.Cu"):
        return self.do(self.ops.add_track, [(round(x * MM), round(y * MM)) for x, y in points], layer, net=net)

    def route(self):
        """The three nets, by hand."""
        five, led, gnd = self.net("R1", 1), self.net("R1", 2), self.net("D1", 1)
        ends = {net: [self.pad(name, number) for name, number in (("J1", 1), ("J1", 2), ("R1", 1), ("R1", 2), ("D1", 1), ("D1", 2)) if self.net(name, number) == net]
                for net in (five, led, gnd)}
        (x1, y1), (x2, y2) = ends[five]
        self.tracks([(x1, y1), (x1 + abs(y2 - y1), y2), (x2, y2)], five)
        (x1, y1), (x2, y2) = ends[led]
        self.tracks([(x1, y1), (x2 - abs(y2 - y1), y1), (x2, y2)], led)
        (x1, y1), (x2, y2) = ends[gnd]
        self.tracks([(x1, y1), (x1 + 16 - y1, 16), (x2 - 16 + y2, 16), (x2, y2)], gnd, "B.Cu")

    # -- as a person does it: real mouse and key events
    def _event(self, kind, x, y, button, buttons, mods):
        QtCore, QtGui, QtWidgets = tp._qt()
        px, py = self.canvas.view.to_px(x * MM, y * MM)
        spot = QtCore.QPointF(px, py)
        event = QtGui.QMouseEvent(kind, spot, self.canvas.mapToGlobal(spot), button, buttons, mods)
        QtWidgets.QApplication.sendEvent(self.canvas, event)

    def move(self, x, y, mods=None):
        QtCore = tp._qt()[0]
        self._event(QtCore.QEvent.MouseMove, x, y, QtCore.Qt.NoButton, QtCore.Qt.NoButton, mods or QtCore.Qt.NoModifier)

    def click(self, x, y, right=False, mods=None):
        QtCore = tp._qt()[0]
        button = QtCore.Qt.RightButton if right else QtCore.Qt.LeftButton
        mods = mods or QtCore.Qt.NoModifier
        self.move(x, y, mods)
        self._event(QtCore.QEvent.MouseButtonPress, x, y, button, button, mods)
        self._event(QtCore.QEvent.MouseButtonRelease, x, y, button, QtCore.Qt.NoButton, mods)

    def key(self, name):
        if not self.canvas.key(name):
            raise RuntimeError("the key %s does nothing" % name)

    def choose(self, *names):
        self.canvas.choose([self.part(name).uid for name in names])

    def accept(self, window):
        """OK of one of the editor's windows, and what it leaves to do."""
        window._take()
        tp.wait(50)

    def look(self, box=WIDE, size=WHOLE):
        from fission180.electronics_canvas import View

        size = [tp.px(n) for n in size]
        old = self.canvas.view.copy()
        self.canvas.setFixedSize(*size)
        tp._qt()[2].QApplication.processEvents()
        if box is None:
            self.canvas.fit()
        else:
            self.canvas.view = View.around(tuple(v * MM for v in box), *size, 0)
        self.canvas._picture = None  # (not changed(): that would take what hangs on the pointer away)
        out = tp.to_pil(self.canvas.grab())
        self.canvas.setMinimumSize(1, 1)
        self.canvas.setMaximumSize(16777215, 16777215)
        tp._qt()[2].QApplication.processEvents()
        self.canvas.view = old
        self.canvas._picture = None
        return out

    def beside(self, panel, size, box=WIDE, begin=None):
        return panel_beside(self, box, panel, size, begin)


def halves(b, box, change, labels=("Before", "After")):
    """A piece of the board before and after `change()`."""
    before = b.look(box, HALF)
    change()
    return pair(before, b.look(box, HALF), labels)


def window_beside(b, box, window, width=190):
    """The board with one of its windows over it."""
    window.resize(width, max(window.sizeHint().height(), 60))
    tp.wait(80)
    shot = tp.grab(window)
    window.reject()
    tp.wait(30)
    return beside(b.look(box), shot)


@tp.picture("elec_update.png")
def update():
    from fission180 import electronics

    b = Board2D()
    with electronics.edit(b.obj, "Capacitor") as design:
        b.sheet.ops.place_part(design, "Capacitor 0805", 15 * G, 8 * G, value="100n")
    b.page.read()
    return window_beside(b, (-1, -1, 41, 25), b.page.update_from_schematic(), 200)


def files(names):
    """File names on the panel's colour, half a picture."""
    from PIL import Image

    out = Image.new("RGB", (HALF[0] * tp.K, HALF[1] * tp.K), tp.PANEL)
    for n, name in enumerate(names):
        tp.text(out, (tp.px(12), tp.px(40 + 22 * n)), name, color=tp.TEXT, px=12)
    return out


NAMES = ("Lamp.kicad_pro", "Lamp.kicad_sch", "Lamp.kicad_pcb")


@tp.picture("elec_import.png")
def import_():
    b = Board2D()
    return pair(files(NAMES), b.look((-1, -8, 31, 36), HALF), ("KiCad or EAGLE", "This design"))


@tp.picture("elec_export_kicad.png")
def export_kicad():
    b = Board2D()
    return pair(b.look((-1, -8, 31, 36), HALF), files(NAMES), ("This design", "KiCad project"))


@tp.picture("elec_board_shape.png")
def board_shape():
    b = Board2D(routed=False, outline=False)
    b.page.start_outline()
    b.click(0, 0)
    b.move(30, 20)
    return b.look((-2, -2, 38, 23))


@tp.picture("elec_pcb_move.png")
def pcb_move():
    b = Board2D(routed=False)
    b.page.start_move()
    b.click(*PLACES[2][1:3])
    b.move(24, 14)
    tp.wait(60)
    return b.look()


@tp.picture("elec_pcb_hole.png")
def pcb_hole():
    b = Board2D(routed=False)
    b.page.start_hole()
    b.click(4.5, 4)
    b.click(25.5, 4)
    b.move(4.5, 16)
    return b.look()


@tp.picture("elec_pcb_lock.png")
def pcb_lock():
    b = Board2D()
    b.choose("J1")
    b.page.lock_chosen_or_not()
    b.canvas.choose([])
    return b.look()


@tp.picture("elec_pcb_lock_all.png")
def pcb_lock_all():
    b = Board2D(routed=False)
    b.page.lock_all()
    return b.look()


@tp.picture("elec_route.png")
def route():
    b = Board2D(routed=False)
    b.page.start_route()
    b.click(*b.pad("R1", 2))
    b.move(19, 8)
    b.move(22, 9)
    tp.wait(150)
    return b.look()


def bundled(multiple, name, count, nets):
    """Two connectors, and traces side by side from one to the other."""
    from fission180.ecad import parts

    b = Board2D(routed=False, placed=False, outline=False)

    def put(design):
        for reference, x, y in (("J5", 102, 6), ("J6", 126, 10)):
            b.ops.place_footprint(design, parts.footprint(name), x * MM, y * MM, 0, reference=reference)
            for pad in b.part(reference, design).pads:
                if pad.number in nets:
                    pad.net = nets[pad.number]
        b.ops.set_outline(design, b.ops.rectangle(98 * MM, 0, 130 * MM, 21 * MM, 2 * MM))
        return []

    b.do(put)
    b.canvas.choose([])
    b.page.start_bundle(multiple)
    for number in list(nets)[:count]:
        b.click(*b.pad("J5", number))
    if multiple:
        b.key("Enter")
    b.click(114, 10)
    b.click(*b.pad("J6", list(nets)[0]))
    if not b.design.board.tracks:
        raise RuntimeError("nothing was routed")
    b.page.select()
    b.canvas.choose([])
    return b.look((97.5, -1.5, 130.5, 20.5))


@tp.picture("elec_pcb_pair.png")
def pcb_pair():
    return bundled(False, "R_0805", 1, {"1": "D_P", "2": "D_N"})


@tp.picture("elec_pcb_multiple.png")
def pcb_multiple():
    return bundled(True, "PinHeader_1x04_2.54mm", 4, {str(n): "BUS%d" % n for n in (1, 2, 3, 4)})


@tp.picture("elec_via.png")
def via():
    b = Board2D()
    (x, y), net = b.pad("D1", 1), b.net("D1", 1)
    box = (18, 5, 28, 18.8)

    def change():
        b.tracks([(x, y), (x + 2, y + 2)], net)
        b.page.start_via()
        b.click(x + 2, y + 2)

    return halves(b, box, change)


def poured(b, layers=("F.Cu",), net=None):
    b.do(b.ops.pour_from_outline, list(layers), net or b.net("D1", 1))
    if not b.page.fill_pours():
        raise RuntimeError("the pours were not filled")


@tp.picture("elec_stitch.png")
def stitch():
    b = Board2D()
    poured(b, ("F.Cu", "B.Cu"))
    b.accept(b.page.stitching())
    return b.look()


@tp.picture("elec_ratsnest.png")
def ratsnest():
    b = Board2D(routed=False)
    b.page.ratsnest()
    return b.look()


def quick(whole):
    """A click on the airwire of the LED's net, and what comes of it."""
    b = Board2D(routed=False)
    (x1, y1), (x2, y2) = b.pad("R1", 2), b.pad("D1", 2)
    net = b.net("R1", 2)
    box = (11, 1, 27, 23)

    def change():
        b.page.quick_route(whole)
        b.click((x1 + x2) / 2, (y1 + y2) / 2)
        tp.wait_for(lambda: any(one.net == net for one in b.design.board.tracks), "the trace")
        b.page.select()

    return halves(b, box, change)


@tp.picture("elec_quick_wire.png")
def quick_wire():
    return quick(False)


@tp.picture("elec_quick_many.png")
def quick_many():
    """Two airwires clicked, then Enter: both signals are routed."""
    from fission180.ecad import parts

    b = Board2D(routed=False, placed=False, outline=False)
    spots = {"R5": (100, 4), "R6": (110, 7), "R7": (100, 12), "R8": (110, 15)}

    def put(design):
        got = []
        for name, (x, y) in spots.items():
            got += b.ops.place_footprint(design, parts.footprint("R_1206"), x * MM, y * MM, 0, reference=name) or []
            b.part(name, design).pads[1 if x == 100 else 0].net = "ONE" if name in ("R5", "R6") else "TWO"
        b.ops.set_outline(design, b.ops.rectangle(90 * MM, -9 * MM, 120 * MM, 31 * MM, 0))
        return got

    b.do(put)
    b.canvas.choose([])

    def change():
        b.page.quick_route_many()
        for a, c in (("R5", "R6"), ("R7", "R8")):
            (x1, y1), (x2, y2) = b.pad(a, 2), b.pad(c, 1)
            b.click((x1 + x2) / 2, (y1 + y2) / 2)
        b.canvas.key("Enter")
        tp.wait_for(lambda: {"ONE", "TWO"} <= {one.net for one in b.design.board.tracks}, "the traces")
        b.page.select()

    return halves(b, (97, 0, 113, 19), change)


@tp.picture("elec_quick_net.png")
def quick_net():
    """One click on one airwire of a signal with three parts: all of it is routed."""
    from fission180.ecad import parts

    b = Board2D(routed=False, placed=False, outline=False)
    spots = {"R5": (101, 5), "R6": (106, 11), "R7": (101, 17)}

    def put(design):
        got = []
        for name, (x, y) in spots.items():
            got += b.ops.place_footprint(design, parts.footprint("R_1206"), x * MM, y * MM, 0, reference=name) or []
            b.part(name, design).pads[1].net = "SIG"
        b.ops.set_outline(design, b.ops.rectangle(90 * MM, -9 * MM, 118 * MM, 31 * MM, 0))
        return got

    b.do(put)
    b.canvas.choose([])
    (x1, y1), (x2, y2) = b.pad("R5", 2), b.pad("R6", 2)

    def change():
        b.page.quick_route(True)
        b.click((x1 + x2) / 2, (y1 + y2) / 2)
        ends = [tuple(round(v * MM) for v in b.pad(name, 2)) for name in spots]
        tp.wait_for(lambda: all(any(end in ((t.x1, t.y1), (t.x2, t.y2)) for t in b.design.board.tracks) for end in ends), "the traces")
        b.page.select()

    return halves(b, (97, 1, 111, 21), change)


@tp.picture("elec_autorouter.png")
def autorouter():
    b = Board2D(routed=False)

    def change():
        window = b.page.autorouter()
        window._take()
        tp.wait_for(lambda: not b.page.open_count, "the autorouter")

    return halves(b, (-1, -12, 31, 32), change)


def ripped(whole, at, box=(-1, -12, 31, 32), first=()):
    b = Board2D()
    b.canvas.choose(list(first))

    def change():
        b.page.start_ripup(whole)
        b.click(*at)
        b.page.select()

    return halves(b, box, change)


@tp.picture("elec_ripup.png")
def ripup():
    return ripped("", (16, 6))


@tp.picture("elec_ripup_net.png")
def ripup_net():
    return ripped("net", (15, 16))


@tp.picture("elec_ripup_path.png")
def ripup_path():
    return ripped("path", (16, 6))


@tp.picture("elec_ripup_all.png")
def ripup_all():
    b = Board2D()
    return halves(b, (-1, -12, 31, 32), b.page.unroute_all)


@tp.picture("elec_pour.png")
def pour():
    b = Board2D()
    window = b.page.pour()
    next(row for row in window.box.rows if row.label == "Signal").apply(b.net("D1", 1))
    b.accept(window)
    for spot in ((1, 1), (29, 1), (29, 19), (1, 19), (1, 1)):
        b.click(*spot)
    b.page.select()
    return b.look()


@tp.picture("elec_pour_outline.png")
def pour_outline():
    b = Board2D()
    def change():
        window = b.page.pour_outline()
        next(row for row in window.box.rows if row.label == "Signal").apply(b.net("D1", 1))
        b.accept(window)

    return halves(b, (-1, -12, 31, 32), change)


@tp.picture("elec_keepout.png")
def keepout():
    b = Board2D()
    b.accept(b.page.keepout())
    for spot in ((24, 1), (29, 1), (29, 19), (26, 19), (26, 6), (24, 6), (24, 1)):
        b.click(*spot)
    b.page.select()
    poured(b)
    return b.look()


@tp.picture("elec_pcb_rotate.png")
def pcb_rotate():
    b = Board2D(routed=False)
    b.choose("R1")
    return halves(b, (9, 0.7, 19, 14.5), b.page.turn_chosen)


@tp.picture("elec_pcb_flip.png")
def pcb_flip():
    b = Board2D(routed=False)
    b.choose("R1")
    return halves(b, (9, 0.7, 19, 14.5), b.page.flip_chosen)


def lined(how, spread=False):
    """Three resistors that are out of line."""
    from fission180.ecad import parts

    b = Board2D(routed=False, placed=False, outline=False)
    down = how in ("left", "right", "middle_x", "y")
    spots = [(0, 0), (3, 6), (1, 11)] if down else [(0, 0), (5, 3), (12, 1)]
    if spread:
        spots = [(0, 0), (0, 3.5), (0, 12)] if down else [(0, 0), (4, 0), (13, 0)]

    def put(design):
        out = []
        for n, (x, y) in enumerate(spots):
            found = parts.footprint("R_0805" if n != 1 or spread else "R_1206")
            out += b.ops.place_footprint(design, found, (60 + x) * MM, y * MM, 0 if down else 90, reference="H%d" % (n + 1))
        return out

    uids = b.do(put)
    b.canvas.choose(uids)
    box = (56, -4.5, 67.5, 15.5) if down else (57, -8, 75, 16.8)
    if spread and not down:
        box = (57, -9, 76, 17.2)
    return halves(b, box, (lambda: b.page.distribute(how)) if spread else (lambda: b.page.align(how)))


def _line(name, how, spread=False):
    tp.picture("elec_%s.png" % name)(lambda: lined(how, spread))


_line("align_left", "left")
_line("align_right", "right")
_line("align_top", "top")
_line("align_bottom", "bottom")
_line("align_column", "middle_x")
_line("align_row", "middle_y")
_line("spread_x", "x", True)
_line("spread_y", "y", True)


@tp.picture("elec_array.png")
def array():
    b = Board2D(routed=False, placed=False)
    made = b.do(b.ops.add_mounting_hole, 4 * MM, 4 * MM, 2_200_000, 0, "")
    b.canvas.choose(list(made))
    box = (0, -2, 20, 25)

    def change():
        window = b.page.array()
        for one, value in (("columns", 3), ("rows", 3)):
            row = next(r for r in window.box.rows if r.label == one.capitalize())
            row.apply(value)
        b.accept(window)

    return halves(b, box, change)


@tp.picture("elec_pcb_name.png")
def pcb_name():
    b = Board2D()
    five = b.net("R1", 1)
    b.canvas.choose([one.uid for one in b.design.board.tracks if one.net == five][:1])
    b.page.name_chosen()
    tp.wait(50)
    return scaled(b, (1, -7, 49, 23), b.page.inspector, 180, 300, 290)


@tp.picture("elec_pcb_value.png")
def pcb_value():
    b = Board2D()
    b.choose("R1")
    b.do(b.ops.set_text, b.part("R1").uid, "330", "Value", hidden=False, layer="F.SilkS", x=0, y=2 * MM)
    return halves(b, (9, 0.7, 19, 14.5), lambda: b.do(b.ops.set_text, b.part("R1").uid, "1k", "Value"))


@tp.picture("elec_split.png")
def split():
    b = Board2D(routed=False, placed=False)
    b.tracks([(4, 10), (16, 10)], "A")
    uid = b.design.board.tracks[0].uid
    b.canvas.choose([uid])
    box = (3, 1.5, 17, 18.5)

    def change():
        b.page.start_split()
        b.click(10, 10)
        b.page.select()
        b.do(b.ops.move, [b.design.board.tracks[-1].uid], 0, -4 * MM)

    return halves(b, box, change)


@tp.picture("elec_pcb_replace.png")
def pcb_replace():
    b = Board2D(routed=False)
    b.choose("R1")

    def change():
        window = b.page.replace()
        window.search.setText("r_1206")
        if not window.choose("R_1206"):
            raise RuntimeError("no such footprint")
        b.accept(window)
        b.choose("R1")

    return halves(b, (8, -2, 20, 14), change)


@tp.picture("elec_pcb_dimension.png")
def pcb_dimension():
    b = Board2D()
    b.page.start_dimension()
    for x, y in ((0, 10), (30, 10), (15, 23.5)):
        b.click(x, y)
    b.page.select()
    b.canvas.choose([])
    return b.look((-4, -1.5, 34, 26))


@tp.picture("elec_pcb_slice.png")
def pcb_slice():
    b = Board2D(routed=False, placed=False)
    for y, net in ((5, "A"), (8, "B"), (11, "C")):
        b.tracks([(4, y), (16, y)], net)

    def change():
        b.page.start_slice()
        b.canvas.tool.options()[0].apply(2 * MM)
        b.click(11, 3)
        b.click(9, 13)
        b.page.select()

    return halves(b, (3, 1.5, 17, 14.5), change)


@tp.picture("elec_pcb_miter.png")
def pcb_miter():
    b = Board2D(routed=False, placed=False)
    b.tracks([(4, 5), (15, 5), (15, 16)], "A")
    box = (3, 1.5, 17, 18.5)

    def change():
        b.page.start_miter()
        next(row for row in b.canvas.tool.options() if row.label == "Size").apply(4 * MM)
        b.click(15, 5)
        b.page.select()

    return halves(b, box, change)


@tp.picture("elec_pcb_optimize.png")
def pcb_optimize():
    """A trace of six pieces, two of them chosen; afterwards it is one."""
    b = Board2D(routed=False, placed=False)
    for x in range(4, 16, 2):
        b.tracks([(x, 8), (x + 2, 8)], "A")
    b.canvas.choose([one.uid for one in b.design.board.tracks[1::2]])
    box = (3, 1.5, 17, 14.5)

    def change():
        b.page.optimize()
        b.canvas.choose([one.uid for one in b.design.board.tracks])

    return halves(b, box, change, ("6 traces", "1 trace"))


def fanned(signal):
    """A small chip whose pads get vias."""
    from fission180.ecad import parts

    b = Board2D(routed=False, placed=False, outline=False)

    def put(design):
        got = b.ops.place_footprint(design, parts.footprint("SOIC-8"), 100 * MM, 10 * MM, 0, reference="U1")
        for pad in b.part("U1", design).pads:
            pad.net = "GND" if pad.number in "1458" else "S%s" % pad.number
        return got

    b.canvas.choose(b.do(put))

    def change():
        window = b.page.fanout(signal)
        if signal:
            next(row for row in window.box.rows if row.label == "Signal").apply("GND")
        b.accept(window)
        b.canvas.choose([])

    return halves(b, (94, 1.5, 106, 16.5), change)


@tp.picture("elec_fanout.png")
def fanout():
    return fanned(False)


@tp.picture("elec_fanout_net.png")
def fanout_net():
    return fanned(True)


@tp.picture("elec_pcb_grid.png")
def pcb_grid():
    b = Board2D(routed=False)
    b.canvas.grid.style = "lines"
    return b.look((8, 0.7, 24, 10.7))


@tp.picture("elec_pcb_delete.png")
def pcb_delete():
    b = Board2D()
    made = b.do(b.ops.add_mounting_hole, 15 * MM, 12 * MM, 3_200_000, 0, "")
    b.canvas.choose(list(made))
    return halves(b, (9.3, 1.2, 20.7, 17), b.page.delete_chosen)


def drawing(kind, *spots, end=False):
    b = Board2D()
    b.page.start_drawing(kind)
    for spot in spots:
        b.click(*spot)
    if end:
        b.key("Enter")
    b.page.select()
    b.canvas.choose([b.design.board.graphics[-1].uid])
    return b.look()


@tp.picture("elec_pcb_line.png")
def pcb_line():
    return drawing("line", (12, 13), (20, 13), (20, 18), end=True)


@tp.picture("elec_pcb_text.png")
def pcb_text():
    b = Board2D()
    b.do(b.ops.add_text, "LAMP v1", 14 * MM, 12 * MM, "F.SilkS", 1_600_000)
    b.canvas.choose([b.design.board.graphics[-1].uid])
    return b.look()


@tp.picture("elec_pcb_arc.png")
def pcb_arc():
    return drawing("arc", (11, 15), (15, 11), (19, 15))


@tp.picture("elec_pcb_circle.png")
def pcb_circle():
    return drawing("circle", (15, 13), (18, 13))


@tp.picture("elec_pcb_rectangle.png")
def pcb_rectangle():
    return drawing("rectangle", (11, 10), (19, 15))


@tp.picture("elec_pcb_polygon.png")
def pcb_polygon():
    return drawing("polygon", (15, 9), (19, 12), (17, 15), (13, 15), (11, 12), end=True)


def window_picture(window, width, height, area=None):
    window.resize(width, height)
    tp.wait(100)
    shot = tp.grab(window)
    window.reject()
    return tp.dialog_picture(shot, area)


@tp.picture("elec_rules.png")
def rules():
    b = Board2D()
    return window_picture(b.page.rules(), 330, 420)


@tp.picture("elec_classes.png")
def classes():
    b = Board2D()
    b.do(b.ops.set_class, "Power", track=500_000, clearance=200_000)
    b.do(b.ops.assign_class, b.net("R1", 1), "Power")
    return window_picture(b.page.rules(1), 480, 420)


@tp.picture("elec_stack.png")
def stack():
    b = Board2D()
    window = b.page.stack()
    window.count.setCurrentIndex(window.count.findData(4))
    window._other_count()
    return window_picture(window, 400, 320)


def wrong():
    """A trace that runs too close to a pad, and a connection that is open."""
    b = Board2D()
    b.page.rip_up([one.uid for one in b.design.board.tracks if one.net == b.net("R1", 2)])
    x, y = b.pad("R1", 2)
    b.tracks([(x + 0.75, y - 3), (x + 0.75, y + 4)], b.net("D1", 1))
    b.page.drc()
    b.canvas.choose([])
    return b


@tp.picture("elec_drc.png")
def drc():
    return wrong().look((8, 0.7, 24, 10.7))


@tp.picture("elec_pcb_errors.png")
def pcb_errors():
    b = wrong()
    return scaled(b, (8, -1, 34, 15.25), b.page.errors, 190, 380, 340)


@tp.picture("elec_pcb_select.png")
def pcb_select():
    b = Board2D()
    b.choose("R1", "D1")
    return b.look()


@tp.picture("elec_pcb_info.png")
def pcb_info():
    b = Board2D()
    b.choose("R1")
    b.page.show_info()
    tp.wait(50)
    return scaled(b, (8, 0, 38, 19), b.page.inspector, 180, 300, 290)


@tp.picture("elec_pcb_show.png")
def pcb_show():
    b = Board2D()
    b.page.light_net(b.net("R1", 1))
    return b.look()


@tp.picture("elec_measure.png")
def measure():
    b = Board2D()
    b.page.start_measure()
    b.click(*b.pad("R1", 1))
    b.click(*b.pad("D1", 1))
    return b.look()


@tp.picture("elec_pcb_layers.png")
def pcb_layers():
    b = Board2D()
    b.page.show_layers()
    tp.wait(50)
    return scaled(b, (1, -7, 49, 23), b.page.layers, 180, 330, 330)


@tp.picture("elec_below.png")
def below():
    b = Board2D()
    left = b.look((-1, -12, 31, 32), HALF)
    b.page.turn_over()
    b.page.canvas.setFixedSize(*[tp.px(n) for n in HALF])
    tp.wait(50)
    b.canvas.fit()
    b.canvas._picture = None
    return pair(left, tp.to_pil(b.canvas.grab()), ("From above", "From below"))


# -- the maker's files -----------------------------------------------------------------------------------------------------
def fabrication_window():
    from fission180 import electronics_fab_ui

    b = Board2D()
    poured(b)
    window = electronics_fab_ui.open_fabrication(b.obj)
    tp.wait_for(lambda: window.list.count() > 2, "the files")
    return window


@tp.picture("elec_cam_preview.png")
def cam_preview():
    window = fabrication_window()
    window.list.setCurrentRow(0)
    for n in range(window.list.count()):
        if "Top" in window.list.item(n).text():
            window.list.setCurrentRow(n)
            break
    window.canvas.setParent(None)
    window.canvas.setFixedSize(*[tp.px(n) for n in tp.POINTS])
    window.canvas.show()
    tp.wait(100)
    window.canvas.fit()
    window.canvas._picture = None
    out = tp.to_pil(window.canvas.grab())
    window.canvas.deleteLater()
    window.reject()
    return out


@tp.picture("elec_fabrication.png")
def fabrication():
    window = fabrication_window()
    window.resize(700, 520)
    tp.wait(150)
    shot = tp.grab(window)
    window.reject()
    return tp.dialog_picture(shot, (0, 0, tp.widget_px(700), tp.widget_px(430)))


def parts_list(kind, width=560, height=300):
    from fission180 import electronics_fab_ui

    b = Board2D()
    window = electronics_fab_ui.open_list(b.obj, kind)
    window.resize(width, height)
    tp.wait(100)
    shot = tp.grab(window)
    window.reject()
    return tp.dialog_picture(shot)


@tp.picture("elec_bom.png")
def bom():
    return parts_list("bom")


@tp.picture("elec_positions.png")
def positions():
    return parts_list("positions")


# -- the library -----------------------------------------------------------------------------------------------------------
PINS = [
    {"number": "1", "name": "VIN", "kind": "power_in", "side": "left"}, {"number": "2", "name": "EN", "kind": "input", "side": "left"},
    {"number": "3", "name": "GND", "kind": "power_in", "side": "bottom"}, {"number": "4", "name": "FB", "kind": "input", "side": "right"},
    {"number": "5", "name": "VOUT", "kind": "power_out", "side": "right"},
]


class Library(Board2D):
    """The library editor's real page, with a part of one's own made in it."""

    def __init__(self, pins=PINS, family="", sizes=None, name="Regulator", view="symbol"):
        from fission180 import electronics, electronics_library_ui
        from fission180.ecad import lib_ops

        self.lib = lib_ops
        tp.new_design()
        self.obj = electronics.create(tp.doc(), "Radio")
        self.page = electronics_library_ui.LibraryPage(self.obj)
        self.page.resize(1500, 900)
        self.page.show()
        self.canvas = self.page.canvas
        tp.wait(50)
        form = self.page.new_component()
        for label, value in (("Name", name), ("Prefix", "U")):
            self.row(form, label).apply(value)
        form._take()
        tp.wait(30)
        if pins:
            self.page.step("Pins", lib_ops.set_pins, pins)
        if family:
            self.page.step("Footprint", lib_ops.use_family, family, sizes)
        self.page.show_view(view)
        tp.wait(50)

    @staticmethod
    def row(form, label):
        return next(one for one in form.box.rows if one.label == label)

    @staticmethod
    def form(window, width=180):
        """A window of the page as a picture, `width` points wide."""
        from PIL import Image

        tp.wait(100)
        shot = tp.grab(window)
        window.reject()
        return shot.resize((tp.px(width), round(shot.height * tp.px(width) / shot.width)), Image.LANCZOS)


SYMBOL = (-17, -11, 17, 10.25)
CHIP = (-5, -3.2, 5, 3.05)


@tp.picture("elec_lib_component.png")
def lib_component():
    b = Library()
    form = b.page.new_component()
    b.row(form, "Name").apply("LM317")
    tp.wait(50)
    return beside(b.look((-13, -11, 27, 14)), b.form(form, 190))


@tp.picture("elec_lib_symbol.png")
def lib_symbol():
    b = Library()
    return scaled(b, (-11, -13, 37, 17), b.page.things, 200)


@tp.picture("elec_lib_footprint.png")
def lib_footprint():
    b = Library(family="soic")
    b.page.show_view("footprint")
    return b.look((-5.6, -4, 5.6, 3))


@tp.picture("elec_lib_package.png")
def lib_package():
    return Library(family="soic", view="model").look(None)


@tp.picture("elec_lib_generator.png")
def lib_generator():
    b = Library()
    return window_picture(b.page.generator(), 700, 440)


@tp.picture("elec_lib_pin.png")
def lib_pin():
    b = Library()
    b.page.pin()
    b.move(-15.24, 7.62)
    return b.look(SYMBOL)


@tp.picture("elec_lib_pin_array.png")
def lib_pin_array():
    b = Library(pins=None)
    shown = b.form(b.page.pin_array(), 170)
    b.page.pin_array()._take()
    return beside(b.look((-12, -13, 32, 14.5)), shown)


def pads(kind, *spots, box=(-6, -4, 6, 3.5)):
    """Pads put down by hand; the last still hangs on the pointer."""
    b = Library(view="footprint")
    b.page.pad(kind)
    for spot in spots[:-1]:
        b.click(*spot)
    b.move(*spots[-1])
    return b.look(box)


@tp.picture("elec_lib_pad_smd.png")
def lib_pad_smd():
    return pads("smd", (-2, 0), (2, 0))


@tp.picture("elec_lib_pad_pth.png")
def lib_pad_pth():
    return pads("thru", (-2.54, 0), (0, 0), (2.54, 0))


@tp.picture("elec_lib_hole.png")
def lib_hole():
    b = Library(view="footprint")
    b.page.pad("thru")
    for x in (-2.54, 0, 2.54):
        b.click(x, 0)
    b.page.pad("npth")
    b.click(-6, 0)
    b.move(6, 0)
    return b.look((-8, -5, 8, 5))


def pad_rows(kind, rows, box):
    b = Library(view="footprint")
    form = b.page.pad_array(kind)
    for label, value in rows:
        b.row(form, label).apply(value)
        tp.wait(30)
    shown = b.form(form, 170)
    form = b.page.pad_array(kind)
    for label, value in rows:
        b.row(form, label).apply(value)
        tp.wait(30)
    form._take()
    return beside(b.look(box), shown)


@tp.picture("elec_lib_pad_smd_array.png")
def lib_pad_smd_array():
    return pad_rows("smd", (("Rows", 2),), (-5, -7, 19, 8))


@tp.picture("elec_lib_pad_pth_array.png")
def lib_pad_pth_array():
    return pad_rows("thru", (("Pads in a row", 5),), (-6, -9, 26, 11))


@tp.picture("elec_lib_align.png")
def lib_align():
    b = Library(family="soic", view="model")
    tp.wait(50)
    return scaled(b, (-5, -8, 27, 12), b.page.things, 170)


@tp.picture("elec_lib_connect.png")
def lib_connect():
    from fission180.ecad.parts import packages

    five = packages.FAMILIES["sot23"].presets["SOT-23-5"]
    b = Library(pins=[dict(one, number=letter) for one, letter in zip(PINS, "ABCDE")], family="sot23", sizes=five, view="footprint")
    b.page.connect_pads()
    tp.wait(50)
    return scaled(b, (-3, -3.2, 7, 3.05), b.page.joins, 170)


@tp.picture("elec_lib_variant.png")
def lib_variant():
    b = Library(family="soic", view="footprint")
    left = b.look((-5, -7, 5, 6.8), HALF)
    form = b.page.new_variant()
    form._take()
    b.page.step("Footprint", b.lib.use_family, "qfn", None)
    return pair(left, b.look((-5, -7, 5, 6.8), HALF), ("Regulator", "Another package"))


def about(label):
    b = Library(family="soic")
    b.page.look_at_row(label)
    tp.wait(80)
    return scaled(b, (-11, -13, 42, 20), b.page.about, 200)


@tp.picture("elec_lib_prefix.png")
def lib_prefix():
    return about("Prefix")


@tp.picture("elec_lib_attribute.png")
def lib_attribute():
    return about("Manufacturer")


@tp.picture("elec_pin_swap.png")
def pin_swap():
    """The two pins of the connector change places: the wires stay, 1 and 2 go to the other one."""
    s = tall()
    s.choose(s.uid("J1"))
    box = (0, 1, 15, 21)
    before = s.look(box, HALF)
    s.do(s.ops.swap_pins, s.uid("J1"), 1, 2)
    s.choose(s.uid("J1"))
    return pair(before, s.look(box, HALF))


def wire_changed(change):
    s = Sheet()
    first = s.wire((2, 5), (12, 5))
    s.choose(first.uid)
    box = (0, 1, 14, 20)
    before = s.look(box, HALF)
    change(s, first)
    s.choose(*[one.uid for one in s.ops.sheet_of(s.page.design).wires])
    return pair(before, s.look(box, HALF))


@tp.picture("elec_sch_split.png")
def sch_split():
    return wire_changed(lambda s, one: s.page.split_wire(one.uid, (7 * G, 11 * G), "b", False))


@tp.picture("elec_sch_miter.png")
def sch_miter():
    s = Sheet()
    s.wire((2, 5), (12, 5), (12, 14))
    box = (0, 1, 14, 20)
    before = s.look(box, HALF)
    s.page.miter()
    s.canvas.click(12 * G, 5 * G)
    s.canvas.cancel()
    return pair(before, s.look(box, HALF))


@tp.picture("elec_lib_update_all.png")
def lib_update_all():
    b = Library(pins=PINS[:3], family="soic")
    from fission180 import electronics
    from fission180.ecad import sch_ops

    with electronics.edit(b.obj, "Place") as design:
        sch_ops.place_part(design, "Regulator", 10 * G, 10 * G)
    from fission180 import electronics_sch_ui

    s = Sheet.__new__(Sheet)
    s.ops, s.obj, s.page = sch_ops, b.obj, electronics_sch_ui.SchematicPage(b.obj)
    s.page.resize(1500, 900)
    s.page.show()
    s.canvas = s.page.canvas
    s.page.show_layers("Frame", False)
    box = (2, 1, 18, 21)
    before = s.look(box, HALF)
    b.page.step("Pins", b.lib.set_pins, [dict(one, was=one["number"]) if one["number"] in "123" else one for one in PINS])
    if b.page.update_all() is None:
        raise RuntimeError("the placed part was not changed")
    s.page.refresh()
    return pair(before, s.look(box, HALF))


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


@tp.picture("elec_push3d_options.png")
def push3d_options():
    b = Board()
    flat = b.sheet((-2, -3, 52, 33))
    tp.camera()
    shot = b.shot()
    return pair(flat, tp._frame(shot, shot.box, tuple(tp.px(n) for n in HALF)), ("2D PCB", "3D PCB"))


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
    tp.camera("bottom")
    before = b.shot()
    b.edit(lambda d: b.ops.flip(d, [b.ops.footprint(d, "U1").uid]))
    return tp.before_after(before, b.shot("U1"), ("Back, before", "Back, after"))
