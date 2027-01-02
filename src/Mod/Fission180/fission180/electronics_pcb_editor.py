# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 2D board editor as a widget: the picture, the panels, and everything a person can do to a board. It knows no
FreeCAD: `hold` gives it the design and does the undo steps (electronics_pcb_ui.Held in the program, a plain one in the tests).

    hold.design()                    the model.Design; look, do not change
    hold.edit(name, sections)        a context: change the Design inside, one undo step
    hold.unit                        "mm" or "inch"
    hold.say_chosen(parts, nets)     cross-probe (may do nothing)

    editor.edit(name, change)        change(design) -> uids; None and words in the foot line when it was refused
    editor.look_at(design or None)   a Draft while something moves (electronics_pcb_tools)
"""

import math

from . import electronics_draw as draw
from . import electronics_pcb_draw as picture_
from . import electronics_pcb_tools as tools
from . import warn
from .compat import QtCore, QtWidgets
from .ecad import board_ops, drc, model, outline, place, tidy
from .ecad.model import Fact
from .electronics_canvas import Canvas, EditorPage, length_text
from .electronics_pcb_draw import title
from .electronics_pcb_panels import MIXED, Errors, Inspector, Layers, Row
from .i18n import known_text, tfmt, tjoin, tr, trn

MM = 1_000_000
SECTIONS = ("board", "board_footprints", "board_tracks", "board_vias", "board_zones", "board_graphics")
GRIDS_MM = [("1 mm", MM, 500_000), ("0.5 mm", 500_000, 100_000), ("0.25 mm", 250_000, 50_000), ("0.1 mm", 100_000, 25_000),
            ("50 mil", 1_270_000, 635_000), ("25 mil", 635_000, 127_000)]
GRIDS_INCH = [("100 mil", 2_540_000, 1_270_000), ("50 mil", 1_270_000, 254_000), ("25 mil", 635_000, 127_000), ("10 mil", 254_000, 25_400),
              ("5 mil", 127_000, 25_400), ("0.5 mm", 500_000, 100_000)]
KINDS = {"footprint": tr("Part"), "track": tr("Trace"), "via": tr("Via"), "zone": tr("Pour"), "graphic": tr("Drawing", about="something drawn"), "field": tr("Text")}


def many(count, kind):
    """ "1 part", "3 traces"."""
    return {
        "footprint": trn("{n} part", "{n} parts", count), "track": trn("{n} trace", "{n} traces", count), "via": trn("{n} via", "{n} vias", count),
        "zone": trn("{n} pour", "{n} pours", count), "graphic": trn("{n} drawing", "{n} drawings", count), "field": trn("{n} text", "{n} texts", count),
    }[kind]


class BoardEditor(EditorPage):
    ahead = None  # (the design, its drc.Live): worked out before the editor is made, beside the window; used once

    def __init__(self, hold, look=None, parent=None):
        inch = hold.unit == "inch"
        grids = GRIDS_INCH if inch else GRIDS_MM
        canvas = Canvas(grid=draw.Grid(grids[1][1], grids[1][2]), look=look)
        super().__init__(canvas, parent, unit="mil" if inch else "mm", y_up=True, grids=grids)
        self.setObjectName("Fission180PcbEditor")
        self.hold = hold
        self.look = picture_.Look()
        self.dimensions = {"way": "parallel", "layer": "Dwgs.User"}
        self.slicing = {"gap": 0}
        self.bundles = {False: {"width": 0, "gap": 0}, True: {"width": 0, "gap": 0}}  # Route Differential Pair, Route Multiple
        self.routing = {"mode": "walk", "corner": "45", "loops": True, "width": 0, "via": 0, "drill": 0, "via_net": ""}
        self.filtered = set()  # kinds a click does not take
        self.live_on = True
        self.own_change = False
        self.refused = ""  # why the last edit did not go
        self._wrong_said = ""  # by the live check, in the line under the picture
        self.marks, self.found, self.at_finding = [], None, None  # live findings, the last whole check, the one gone to
        self.changed_since = False
        self.remembered = False  # measures of accepted findings that are not written yet (drc.remember)
        self.net = ""  # the net that is lit up
        self._net_items = []
        self._draft = None
        self._table = None
        self.picture = None
        self.copied = None
        self.on_open = None  # (kind, thing): a double click
        self.on_edited = None  # (design): inside every undo step, last (pours that are filled quickly)
        self.commands = {}  # what the menu calls that is not the editor's own (electronics_pcb_ui)
        self._checks = QtCore.QTimer(self)
        self._checks.setSingleShot(True)
        self._checks.setInterval(25)
        self._checks.timeout.connect(self._check_moving)
        self._resting = QtCore.QTimer(self)  # a big part on the pointer: its airwires, when it does not move for a moment
        self._resting.setSingleShot(True)
        self._resting.setInterval(150)
        self._resting.timeout.connect(self._rested)
        self._reloads = QtCore.QTimer(self)
        self._reloads.setSingleShot(True)
        self._reloads.setInterval(0)
        self._reloads.timeout.connect(self._reload_now)
        self.count = QtWidgets.QLabel("", self.foot)
        self.count.setObjectName("Fission180PcbUnrouted")
        self.on_layer = QtWidgets.QComboBox(self.foot)
        self.on_layer.setObjectName("Fission180PcbActiveLayer")
        self.on_layer.setFocusPolicy(QtCore.Qt.NoFocus)
        self.on_layer.setToolTip(tr("The active layer: new traces and pours go there"))
        self.on_layer.activated.connect(lambda _n: self.set_active(self.on_layer.currentData()))
        self.line.insertWidget(1, self.on_layer)
        self.line.addWidget(self.count)
        self.read()
        self.canvas.overlays.append(self._overlay)
        self.canvas.may_pick = self.may_take
        self.canvas.drag_tool = self._drag
        self.canvas.menu = self.menu_at
        self.canvas.on_key = self.key
        self.canvas.keys = {"Del", "Backspace", "Ctrl+A", "Ctrl+C", "Ctrl+V", "Ctrl+X", "Ctrl+Up", "Ctrl+Down", "Tab", "Enter"}
        self.canvas.cancel = self._cancel
        self.canvas.over_alpha = 0.55  # (the pads' names are read through it)
        self.canvas.chosen.connect(self._chosen)
        self.canvas.opened.connect(self._opened)
        self.canvas.tool_changed.connect(lambda _tool: (self.canvas.hover(None), self.options_changed()))
        self.canvas.hovered.connect(self._hovered)
        self.inspector = self.add_panel(tr("Inspector"), Inspector(self))
        self.layers = self.add_panel(tr("Layers"), Layers(self))
        self.errors = self.add_panel(tr("Errors"), Errors(self))
        self.show_panel(self.layers)
        self.options_changed()

    # --------------------------------------------------------------------------------------------- the design
    @property
    def design(self):
        """The real one."""
        return self.hold.design()

    @property
    def board(self):
        return self.design.board

    @property
    def nets(self):
        from .ecad.netrules import NetRules

        return NetRules(self.design.rules)

    def read(self):
        """Everything anew from the design (opened, undone, changed by somebody else)."""
        design = self.design
        self._draft = self._table = None
        self.zero = tuple(design.link.origin or (0, 0))
        ahead, BoardEditor.ahead = BoardEditor.ahead, None
        if ahead is not None and ahead[0] is design:
            self.live = ahead[1]
        else:
            self.live = drc.Live(design, "mm" if self.unit == "mm" else "in")
        if self.look.active not in design.board.copper:
            self.look.active = design.board.copper[0]
        self.look.many = len(design.board.copper) > 2
        fresh = self.picture is None
        if fresh:
            self.picture = picture_.Picture(design.board, self.look, self.live.state)
        else:
            self.picture.set_board(design.board, self.live.state)
        self.canvas.changed(self.picture.scene)
        if fresh:
            self.canvas.opening, self.canvas.fit_opening = self.outline_box, True  # (notes beside the board come second)
            self.canvas.fit_first()
        self.marks = []
        self._unsay()
        self._lights()
        self._counted()
        self._layer_box()

    def outline_box(self):
        """The board's own box, with the parts that wait beside it; None without an outline."""
        try:
            found = [outline.box(one) for one in outline.loops(self.board) if one.closed]
        except ValueError:
            found = []
        if not found:
            return None
        waiting = [self.picture.scene.box([fp.uid]) for fp in self._waiting(draw.join(found))]
        return draw.join(found + [box for box in waiting if box])

    def _waiting(self, box):
        """The parts that stand outside the board's box with nothing routed to them yet: they are still to be placed."""
        x1, y1, x2, y2 = box
        joined = {one.net for one in self.board.tracks}
        return [fp for fp in self.board.footprints if not (x1 <= fp.x <= x2 and y1 <= fp.y <= y2)
                and any(pad.net for pad in fp.pads) and not any(pad.net in joined for pad in fp.pads)]

    def reload(self):
        """Somebody else changed the design: read it as soon as the program is idle."""
        if not self.own_change:
            self._reloads.start()

    def _reload_now(self):
        try:
            self._changed_since()
            self.read()
            self.layers.refresh()
            self.options_changed()
        except RuntimeError:
            pass  # (closed meanwhile)
        except Exception as exc:
            warn("electronics, the board could not be read again: %s" % exc)

    def edit(self, name, change, sections=SECTIONS, quiet=False):
        """change(design) -> uids it changed, as one undo step. Returns what it gave (True for nothing), None: refused."""
        self.drop_draft()
        before = self._things()
        self.own_change = True
        try:
            with self.hold.edit(name, tuple(sections) + ("rules",) if self.remembered and sections is not None else sections) as design:
                got = change(design)
                self.remembered = False
                if self.on_edited is not None and (sections is None or "board_zones" in sections):
                    self.on_edited(design)
        except ValueError as exc:
            self.own_change, self.refused = False, str(exc)
            if not quiet:
                self.say(self.refused)
            self.read()
            return None
        except Exception:
            self.own_change = False
            self.read()
            raise
        try:
            uids = {one for one in got if isinstance(one, str)} if isinstance(got, (list, tuple, set)) else set()
            after = self._things()
            changed = {uid for uid in uids if uid in before or uid in after}
            changed |= {uid for uid in before.keys() | after.keys() if before.get(uid) is not after.get(uid)}
            if sections is None or "rules" in sections or self.live.state.copper != self.design.board.copper:
                self.read()
                self.layers.refresh()
                self._changed_since()
            else:
                self._table = None
                self._unsay()
                self.live.update(changed)
                self._freshen(changed)
                self._changed_since()
                if self.live_on and changed:
                    self._check_live(changed)
            self.options_changed()
        finally:
            self.own_change = False
        return got if got is not None else True

    def _things(self):
        return {one.uid: one for _kind, one in board_ops.everything(self.design.board)}

    def _freshen(self, changed):
        self.picture.update(changed)
        self.canvas.changed()
        self._lights()
        self._counted()

    def _changed_since(self):
        if self.found is not None and not self.changed_since:
            self.changed_since = True
            self.errors.stale(True)

    # -- a draft over the design
    def look_at(self, design):
        """The shapes, airwires and live check look at this design (a tools.Draft's); None: at the real one again."""
        self._draft = design
        design = design or self.design
        live = self.live
        live.design = live._base.design = design
        live._base.board = live.wires.board = live.state.board = design.board
        live._base._edges = None

    def drop_draft(self):
        if self._draft is not None:
            self.look_at(None)

    def moving(self, draft):
        """Something is on the pointer (None: no more): the airwires are new, and the check follows."""
        self._moving = draft
        if draft is None:
            self._checks.stop()
            self._resting.stop()
            self.marks = []
        elif draft.heavy:
            self._resting.start()  # (anew with every step)
        elif self.live_on and not self._checks.isActive():
            self._checks.start()
        self._net_items = []
        self._counted()
        self.options_changed()

    def _rested(self):
        try:
            draft = getattr(self, "_moving", None)
            if draft is not None:
                self.live.update(draft.touched)
                self._net_items = []
                self._counted()
                self.canvas.update()
        except Exception as exc:
            warn("electronics, airwires: %s" % exc)

    def _check_moving(self):
        try:
            draft = getattr(self, "_moving", None)
            if draft is not None:
                self.marks = self.live.moved(draft.touched, update=False)
                self.canvas.update()
        except Exception as exc:
            warn("electronics, live check: %s" % exc)

    def _check_live(self, changed):
        """After an edit: what is wrong with what was changed."""
        if len(changed) > tools.HEAVY:  # (a second and more: Check Design Rules says it)
            self.marks = []
            return
        self.marks = self.live.moved(changed, update=False)
        errors = [one for one in self.marks if one.severity == "error"]
        if errors:
            self._wrong_said = tfmt("{error}   {more}", error=errors[0].text, more=tr("(and {count} more)", count=len(errors) - 1)) if len(errors) > 1 else errors[0].text
            self.say(self._wrong_said)

    def _unsay(self):
        """What the live check said is about the board before this: its line goes."""
        said, self._wrong_said = self._wrong_said, ""
        if said and self.words.text() == said:
            self._said.stop()
            self._hint_back()

    # --------------------------------------------------------------------------------------------- what is where
    def table(self):
        """{uid: (kind, thing)} of the design."""
        if self._table is None:
            self._table = board_ops.table(self.design.board)
        return self._table

    def kind_of(self, key):
        """ "footprint", "track", "via", "zone", "graphic", "field" or None."""
        if isinstance(key, tuple):
            return key[0]
        found = self.table().get(key)
        return found[0] if found else None

    def thing(self, key):
        found = self.table().get(key[1] if isinstance(key, tuple) else key)
        return found[1] if found else None

    def uids_of(self, keys):
        """The things behind keys: a part's text stands for the part."""
        return list(dict.fromkeys(key[1] if isinstance(key, tuple) else key for key in keys))

    def keys_of(self, uids):
        """All keys in the picture that belong to these."""
        uids = set(uids)
        return uids | {key for key in self.picture.scene._by_key if isinstance(key, tuple) and len(key) > 1 and key[1] in uids}

    def chosen_uids(self):
        return self.uids_of(self.canvas.selection)

    def may_take(self, key):
        """The Selection Filter."""
        kind = self.kind_of(key)
        if kind is None or kind in ("fill", "body"):
            return False
        thing = self.thing(key)
        if kind == "graphic" and thing.layer == board_ops.EDGE:
            kind = "edge"
        if kind in self.filtered:
            return False
        return not ("locked" in self.filtered and thing is not None and thing.locked)

    def can_move(self, key):
        return self.may_take(key)

    def airwire_at(self, x, y, reach):
        """The airwire under the pointer: (net, a, b, uid, uid)."""
        best = None
        if not self.look.airwires:
            return None
        for wire in self.live.wires.airwires():
            if wire[0] in self.look.quiet_nets:
                continue
            far = draw._segment_distance(x, y, *wire[1], *wire[2])
            if far <= reach and (best is None or far < best[0]):
                best = far, wire
        return best[1] if best else None

    def exact_places(self, x, y, reach):
        """Places worth hitting exactly near (x, y): middles of pads and vias, ends of traces, corners of the outline."""
        out = []
        for kind, one in board_ops.everything(self.design.board):
            if kind == "footprint":
                box = board_ops.footprint_box(one, texts=False)
                if box[0] - reach <= x <= box[2] + reach and box[1] - reach <= y <= box[3] + reach:
                    matrix = place.footprint_matrix(one)
                    out += [(one.x, one.y)] + [place.apply(matrix, pad.x, pad.y) for pad in one.pads]
            elif kind == "via":
                out.append((one.x, one.y))
            elif kind == "track":
                out += [(one.x1, one.y1), (one.x2, one.y2)]
            elif kind == "graphic" and one.kind not in ("text", "textbox"):
                if one.kind == "rect" and len(one.points) == 2:
                    (x1, y1), (x2, y2) = one.points
                    out += [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
                else:
                    out += [tuple(p) for p in one.points]
                    if one.kind == "line":
                        (x1, y1), (x2, y2) = one.points[:2]
                        out.append(((x1 + x2) // 2, (y1 + y2) // 2))
        return out

    def net_names(self):
        board = self.design.board
        names = set(board.nets) | {pad.net for fp in board.footprints for pad in fp.pads}
        return sorted((name for name in names if name), key=board_ops.natural)

    def shown_place(self, x, y):
        """A place as the person reads it: from the zero, y up."""
        return x - self.zero[0], self.zero[1] - y

    def real_place(self, x=None, y=None):
        return (None if x is None else x + self.zero[0]), (None if y is None else self.zero[1] - y)

    @property
    def open_count(self):
        return self.live.wires.open_count

    def _counted(self):
        count = self.open_count
        self.count.setText(tr("{count} unrouted", count=count) if count else tr("All routed") if self.live.wires.nets() else "")
        self.count.setToolTip(self.count.text())  # (a narrow panel cuts it off)

    def say(self, text):
        self.canvas.tell(text)

    # --------------------------------------------------------------------------------------------- over the picture
    def _overlay(self, painter, view, palette):
        width, height = self.canvas.width(), self.canvas.height()
        if self.net and not self._net_items:
            self._net_items = self._items_of_net(self.net)
        if self._net_items:
            shown = [one for one in self._net_items if self.look.shows(one.layer)]
            draw.paint_items(painter, shown, palette, view.scale, "probe", 1.0, 0.6)
        painter.save()
        self.picture.paint_names(painter, view, palette, width, height, self.canvas.lifted)
        painter.restore()
        strong = (self.net,) if self.net else ()
        self.picture.paint_airwires(painter, view, palette, self.live.wires.airwires(), strong=strong)
        self.picture.paint_findings(painter, view, palette, (self.found or []) if not self.changed_since else [], self.at_finding)
        self.picture.paint_findings(painter, view, palette, self.marks)

    def _items_of_net(self, net):
        out, state = [], self.live.state
        for layer in state.copper:
            for one in state.on(layer):
                if one.net == net and one.kind != "zone":
                    out.append(draw.Item(None, layer, picture_._shape_prims(one.shape)))
        return out

    def _cancel(self):
        """Esc; with nothing in hand and nothing chosen it puts the lit net and the live marks out."""
        if self.canvas.tool is self.canvas.idle and self.canvas.box is None and not self.canvas.selection:
            self.light_net("")
            self.marks, self.at_finding = [], None
        Canvas.cancel(self.canvas)

    def light_net(self, net):
        """All copper of the net lit up; "": none."""
        if net != self.net:
            self.net, self._net_items = net, []
            self.canvas.update()

    def _lights(self):
        self._net_items = []

    # --------------------------------------------------------------------------------------------- how it is shown
    def _arrange(self):
        self.picture.arrange()
        self.canvas.update()
        self.layers.refresh()

    def show_layer(self, name, on):
        (self.look.hidden.discard if on else self.look.hidden.add)(name)
        self._arrange()

    def set_hidden(self, names):
        self.look.hidden = set(names)
        self._arrange()

    def set_look(self, key, on):
        if key == "live":
            self.live_on = bool(on)
            if not on:
                self.marks = []
            self.canvas.update()
            return
        setattr(self.look, key, bool(on))
        self._arrange()

    def set_colour(self, name, colour):
        self.look.colours[name] = colour
        self._arrange()

    def set_filter(self, kind, on):
        (self.filtered.discard if on else self.filtered.add)(kind)
        self.canvas.choose([key for key in self.canvas.selection if self.may_take(key)])

    def set_active(self, name):
        """The layer new traces and pours go on."""
        if name not in self.design.board.copper:
            return
        self.look.active = name
        self.look.hidden.discard(name)
        self._layer_box()
        self._arrange()
        self.options_changed()

    def next_layer(self, step=1):
        copper = self.design.board.copper
        self.set_active(copper[max(0, min(len(copper) - 1, copper.index(self.look.active) + step))])

    def _layer_box(self):
        copper, box = self.design.board.copper, self.on_layer
        box.blockSignals(True)
        if [box.itemData(n) for n in range(box.count())] != copper:
            box.clear()
            for name in copper:
                box.addItem(title(self.design.board, name), name)
        box.setCurrentIndex(copper.index(self.look.active))
        box.blockSignals(False)

    def turn_over(self, below=None):
        """The view from below, or from above again."""
        below = not self.look.below if below is None else below
        if below != self.look.below:
            self.look.below = below
            copper = self.design.board.copper
            if self.look.active in (copper[0], copper[-1]):
                self.look.active = copper[-1] if below else copper[0]
            self.canvas.turn_over(below)
            self._layer_box()
            self._arrange()
            self.say(Fact(tr("The board from below.") if below else tr("The board from above.")))

    # --------------------------------------------------------------------------------------------- selection
    def _chosen(self, keys):
        try:
            net = ""
            things = [(self.kind_of(key), self.thing(key)) for key in keys]
            nets = {one.net for kind, one in things if kind in ("track", "via", "zone")}
            if len(nets) == 1 and len(things) == sum(kind in ("track", "via", "zone") for kind, _o in things):
                net = next(iter(nets))
            self.light_net(net)
            parts = [one.path for kind, one in things if kind in ("footprint", "field") and one is not None and one.path]
            self.hold.say_chosen(parts, [net] if net else [])
            if keys:
                self.show_panel(self.inspector)
            self.options_changed()
        except Exception as exc:
            warn("electronics, chosen: %s" % exc)

    def hear(self, parts, nets, zoom=False):
        """The schematic chose something: it is chosen or lit here too."""
        paths = set(parts)
        keys = [fp.uid for fp in self.design.board.footprints if fp.path and fp.path in paths]
        self.canvas.choose(keys, quiet=True)
        self.light_net(nets[0] if len(nets) == 1 else "")
        self.options_changed()
        if zoom and (keys or self.net):
            box = self.picture.scene.box(keys) if keys else draw.join([one.box for one in self._items_of_net(self.net)])
            self.canvas.go_to(box)

    def _hovered(self, key):
        if self.canvas.tool is not self.canvas.idle:
            return
        words = self.words_of(key) if key is not None else ""
        self.canvas.hint_changed.emit(words)

    def words_of(self, key):
        kind, one = self.kind_of(key), self.thing(key)
        if one is None:
            return ""
        if kind == "footprint":
            words = "%s   %s   %s" % (one.reference, one.value, one.name)
            at = self.canvas.at
            found = board_ops.pad_at(self.design, *at) if at else None
            if found and found[0] is one:
                words = tfmt("{part}   {pad}", part=words, pad=tr("pad {number}", number=found[1].number))
                words = tfmt("{pad}, {net}", pad=words, net=found[1].net) if found[1].net else words
            return words
        if kind == "track":
            return tr("Trace   {net}   {width} wide   {layer}", net=one.net or tr("no net"), width=self._length(one.width), layer=title(self.board, one.layer))
        if kind == "via":
            return tr("Via   {net}   {size}, hole {drill}", net=one.net or tr("no net"), size=self._length(one.size), drill=self._length(one.drill))
        if kind == "zone":
            return tr("Keep-out {name}", name=one.name) if one.keepout else tr(
                "Pour   {net}   {layers}", net=one.net or tr("no net"), layers=tjoin(", ", [title(self.board, n) for n in one.layers]))
        if kind == "field":
            return tr("{field} of {part}", field=known_text(key[2]), part=one.reference)
        return title(self.board, one.layer)

    def _length(self, nm):
        return length_text(nm, self.unit)

    def _opened(self, key):
        """A double click: a text is typed over, a pour's settings open, a trace takes all of it."""
        try:
            kind, one = self.kind_of(key), self.thing(key)
            if kind == "track":
                self.canvas.choose(board_ops.connected(self.design, one.uid))
            elif kind in ("field", "footprint") or kind == "graphic" and one.kind == "text":
                self.edit_text(key)
            elif kind == "zone" and self.on_open:
                self.on_open(kind, one)
        except Exception as exc:
            warn("electronics, a double click: %s" % exc)

    def choose_all(self):
        self.canvas.choose([key for key in self.picture.scene.keys if not isinstance(key, tuple) and self.may_take(key)])

    # --------------------------------------------------------------------------------------------- keys and menu
    def key(self, name):
        if name in ("Del", "Backspace"):
            self.delete_chosen()
        elif name == "Ctrl+A":
            self.choose_all()
        elif name == "Ctrl+C":
            self.copy_chosen()
        elif name == "Ctrl+X":
            if self.copy_chosen():
                self.delete_chosen()
        elif name == "Ctrl+V":
            self.paste()
        elif name in ("Ctrl+Up", "Ctrl+Down"):
            self.next_layer(-1 if name == "Ctrl+Up" else 1)
        elif name == "Enter":
            return False
        else:
            return False
        return True

    def _drag(self, keys, x, y):
        """What a drag of these moves: None: nothing here can be dragged (a window opens instead)."""
        keys = [key for key in keys if self.kind_of(key) not in (None, "fill")]
        if not keys:
            return None
        return tools.MoveTool(self, keys, (x, y), drag=True)

    def menu_at(self, x, y, found):
        keys = list(self.canvas.selection)
        kinds = {self.kind_of(key) for key in keys}
        out = []
        command = self.commands.get

        def add(text, name, run, may=True):
            out.append((text, run, may))

        if self.canvas.tool is not self.canvas.idle:
            return []
        if keys:
            add(tr("Move") + "\tM", "", lambda: self.start_move())
            parts = bool(kinds & {"footprint", "field"})
            add(tr("Rotate 90\u00b0"), "", lambda: self.turn_chosen(90))
            if parts:
                add(tr("Turn Over to the Other Side"), "", self.flip_chosen)
                if command("replace"):
                    add(tr("Replace..."), "", command("replace"))
            if kinds <= {"track", "via"}:
                add(tr("Ripup") + "\tU", "", lambda: self.rip_up(self.chosen_uids()))
                add(tr("Ripup from Pad to Pad"), "", lambda: self.rip_up(self.chosen_uids(), "path"))
                add(tr("Ripup the Whole Net"), "", lambda: self.rip_up(self.chosen_uids(), "net"))
            if kinds == {"track"} and len(keys) == 1:
                add(tr("Split Here"), "", lambda: self.split_at(keys[0], x, y))
            if kinds == {"zone"} and len(keys) == 1 and self.on_open:
                add(tr("Pour Settings..."), "", lambda: self.on_open("zone", self.thing(keys[0])))
            things = [self.thing(key) for key in keys]
            locked = all(one is not None and one.locked for one in things)
            add(tr("Unlock") if locked else tr("Lock"), "", lambda: self.lock_chosen(not locked))
            if len(self.chosen_uids()) > 1:
                out.append((tr("Align"), [
                    (tr("Left Edges"), lambda: self.align("left")), (tr("Right Edges"), lambda: self.align("right")),
                    (tr("Top Edges"), lambda: self.align("top")), (tr("Bottom Edges"), lambda: self.align("bottom")),
                    (tr("Middles in a Column"), lambda: self.align("middle_x")), (tr("Middles in a Row"), lambda: self.align("middle_y")), None,
                    (tr("Spread Evenly Across"), lambda: self.distribute("x")), (tr("Spread Evenly Down"), lambda: self.distribute("y")),
                ]))
                add(tr("Group"), "", self.group_chosen)
            if any(set(self.chosen_uids()) & set(one.members) for one in self.board.groups):
                add(tr("Ungroup"), "", self.ungroup_chosen)
            out.append(None)
            add(tr("Copy") + "\tCtrl+C", "", self.copy_chosen)
            add(tr("Delete") + "\tDel", "", self.delete_chosen)
            if parts and command("show_in_schematic"):
                add(tr("Show in the Schematic"), "", command("show_in_schematic"))
        else:
            add(tr("Route Manual") + "\tR", "", self.start_route)
            add(tr("Paste") + "\tCtrl+V", "", self.paste, bool(self.copied) or tr("Copy something on the board first."))
        out.append(None)
        add(tr("View from Above") + "\tF" if self.look.below else tr("View from Below") + "\tF", "", self.turn_over)
        return out

    # --------------------------------------------------------------------------------------------- the commands
    def start_move(self):
        self.canvas.setFocus()
        self.canvas.start(tools.MoveTool(self, list(self.canvas.selection)))

    def start_route(self):
        self.canvas.setFocus()
        self.show_panel(self.inspector)
        return self.canvas.start(tools.RouteTool(self))

    def start_bundle(self, multiple=False):
        """Route Differential Pair, Route Multiple."""
        from .electronics_pcb_bundle import BundleTool

        self.canvas.setFocus()
        self.show_panel(self.inspector)
        return self.canvas.start(BundleTool(self, multiple))

    def start_via(self):
        self.show_panel(self.inspector)
        return self.canvas.start(tools.ViaTool(self))

    def start_ripup(self, whole=""):
        """With traces chosen: those; else a tool."""
        uids = [uid for uid in self.chosen_uids() if self.kind_of(uid) in ("track", "via")]
        if uids:
            return self.rip_up(uids, whole)
        return self.canvas.start(tools.RipupTool(self, whole))

    def start_measure(self):
        return self.canvas.start(tools.MeasureTool(self))

    def start_dimension(self):
        from .electronics_pcb_dimension import DimensionTool

        self.canvas.setFocus()
        self.show_panel(self.inspector)
        return self.canvas.start(DimensionTool(self))

    def start_slice(self):
        """Slice: a line across traces cuts them."""
        from .electronics_pcb_slice import SliceTool

        self.canvas.setFocus()
        self.show_panel(self.inspector)
        return self.canvas.start(SliceTool(self))

    def _needs(self, words=tr("Choose something on the board first.")):
        uids = self.chosen_uids()
        if not uids:
            self.say(words)
        return uids

    def turn_chosen(self, degrees=90):
        tool = self.canvas.tool
        if isinstance(tool, tools.MoveTool) and tool.draft is not None:
            return tool._turn(degrees)
        uids = self._needs()
        return bool(uids) and self.edit(tr("Rotate"), lambda design: board_ops.turn(design, board_ops.with_groups(design, uids), degrees))

    def flip_chosen(self):
        tool = self.canvas.tool
        if isinstance(tool, tools.MoveTool) and tool.draft is not None:
            return tool._over()
        uids = self._needs()
        return bool(uids) and self.edit(tr("Flip", about="turn a part over to the other side of the board"), lambda design: board_ops.flip(design, board_ops.with_groups(design, uids)))

    def align(self, how):
        uids = self._needs()
        return bool(uids) and self.edit(tr("Align"), lambda design: board_ops.align(design, uids, how))

    def distribute(self, way):
        uids = self._needs()
        return bool(uids) and self.edit(tr("Spread Evenly"), lambda design: board_ops.distribute(design, uids, way))

    def lock_chosen(self, on=True):
        uids = self._needs()
        return bool(uids) and self.edit(tr("Lock") if on else tr("Unlock"), lambda design: board_ops.lock(design, uids, on))

    def group_chosen(self):
        uids = self._needs()
        return bool(uids) and self.edit(tr("Group"), lambda design: board_ops.group(design, uids))

    def ungroup_chosen(self):
        uids = self._needs()
        return bool(uids) and self.edit(tr("Ungroup"), lambda design: board_ops.ungroup(design, uids))

    def delete_chosen(self):
        """Del. A trace is ripped up; a part of the schematic stays, with why."""
        keys = list(self.canvas.selection)
        if not keys:
            return self.say(tr("Choose something on the board first."))
        fields = [key for key in keys if self.kind_of(key) == "field"]
        if len(fields) == len(keys):  # a part's text: it is hidden
            def hide(design):
                return [uid for _f, uid, name in fields for uid in board_ops.set_text(design, uid, field=name, hidden=True)]

            return self.edit(tr("Hide Text"), hide)
        uids = self.uids_of([key for key in keys if key not in fields])
        table = self.table()
        if all(table[uid][0] in ("track", "via") for uid in uids):
            return self.rip_up(uids)

        def change(design):
            return board_ops.delete(design, uids)

        held = [table[uid][1] for uid in uids if table[uid][0] == "footprint" and board_ops.symbol_uid(self.design, table[uid][1])]
        got = self.edit(tr("Delete"), change, quiet=bool(held))
        if got is None and held:
            names = ", ".join(one.reference for one in held[:4])
            if len(held) > 4:
                names = tr("{names} and more", names=names)
            self.say(trn("{names} is in the schematic: delete it there (Ctrl+1), and the board follows.", "{names} are in the schematic: delete them there (Ctrl+1), and the board follows.", len(held), names=names))
        return got

    def rip_up(self, uids, whole=""):
        design = self.design
        if whole == "path":
            uids = [one for uid in uids for one in board_ops.connected(design, uid)]
        elif whole == "net":
            nets = {self.table()[uid][1].net for uid in uids}

            def of_nets(design):
                return [one for net in nets for one in board_ops.rip_up(design, net=net)]

            return self.edit(tr("Ripup"), of_nets)
        return self.edit(tr("Ripup"), lambda design: board_ops.rip_up(design, uids))

    def unroute_all(self):
        count = len(self.board.tracks) + len(self.board.vias)
        if not count:
            return self.say(tr("There is nothing routed."))
        return self.edit(tr("Unroute All"), lambda design: board_ops.rip_up(design, all=True))

    def split_at(self, key, x, y):
        return self.edit(tr("Split"), lambda design: board_ops.split_track(design, key, x, y))

    def lock_all(self):
        """Every part is locked, or, when all are, none."""
        uids = [one.uid for one in self.board.footprints]
        if not uids:
            return self.say(tr("There are no parts on the board yet."))
        on = not all(one.locked for one in self.board.footprints)
        if self.edit(tr("Lock All") if on else tr("Unlock All"), lambda design: board_ops.lock(design, uids, on)):
            self.say(Fact(tr("All parts are locked.") if on else tr("All parts can be moved again.")))

    def lock_chosen_or_not(self):
        things = [self.thing(uid) for uid in self.chosen_uids()]
        return self.lock_chosen(not (things and all(one.locked for one in things)))

    def start_split(self):
        """A corner in a trace: the piece becomes two."""
        def put(x, y):
            for key in self.canvas.pick(x, y):
                if self.kind_of(key) == "track":
                    return self.split_at(key, x, y)
            return self.say(tr("Click on a trace."))

        return self.canvas.start(tools.SpotTool(self, tr("Split"), tr("Click on a trace where it gets a corner"), put))

    def start_miter(self):
        """Corners of traces are cut off or rounded, one click each."""
        how = self.corner_kind = getattr(self, "corner_kind", None) or {"size": MM, "rounded": False}

        def put(x, y):
            if self.edit(tr("Miter"), lambda design: tidy.miter(design, x, y, how["size"], how["rounded"], self.canvas.tool.reach * 2)):
                self.say(Fact(tr("Click the next corner.")))

        def rows():
            return [Row(tr("Corner", about="how a trace turns"), "choice", how["rounded"], lambda v: how.update(rounded=v), [(False, tr("Straight", about="how a corner is cut")), (True, tr("Rounded", about="how a corner is cut"))]),
                    Row(tr("Size"), "length", how["size"], lambda v: how.update(size=v), hint=tr("From the corner to where the cut begins"))]

        self.show_panel(self.inspector)
        return self.canvas.start(tools.SpotTool(self, tr("Miter"), tr("Click a corner of a trace"), put, rows=rows, exact=True))

    def optimize(self):
        """Pieces of traces that go straight on become one: of the chosen ones, or everywhere."""
        chosen = [uid for uid in self.chosen_uids() if self.table()[uid][0] == "track"]
        nets = {self.thing(uid).net for uid in chosen}
        uids = [one.uid for one in self.board.tracks if one.net in nets] if chosen else None
        if not self.board.tracks:
            return self.say(tr("There is nothing routed yet."))
        trial = self.design.copy()
        if not tidy.optimize(trial, uids):
            return self.say(Fact(tr("There is no needless joint in these traces.") if chosen else tr("There is no needless joint in the traces.")))
        told = []

        def change(design):
            before = {one.uid: (one.x1, one.y1, one.x2, one.y2) for one in design.board.tracks}
            told.append(tidy.optimize(design, uids))
            return [one.uid for one in design.board.tracks if before[one.uid] != (one.x1, one.y1, one.x2, one.y2)]

        self.edit(tr("Optimize"), change)
        if told:
            self.say(Fact(trn("{n} piece of traces taken together. The copper is as it was.", "{n} pieces of traces taken together. The copper is as it was.", told[0])))

    def name_chosen(self, value=False):
        """Name (N) and Value (V)."""
        uids = self.chosen_uids()
        if len(uids) != 1:
            return self.say(tr("Choose one part or one trace first."))
        kind, one = self.table()[uids[0]]
        if kind == "footprint":
            fields = [("field", one.uid, "Value" if value else "Reference")]
            return self.edit_text(fields[0]) if model.find_field(one, fields[0][2]) else None
        if value:
            return self.say(tr("Only parts have a value."))
        if kind == "graphic":
            return self.edit_text(one.uid) if one.kind == "text" else self.say(tr("A drawing has no name."))
        self.show_panel(self.inspector)
        return self.say(Fact(tr("Its net is {net}: choose another one beside Signal.", net=one.net) if one.net else tr("Its net is not named: choose another one beside Signal.")))

    def show_by_name(self):
        """Show: a part or a net by its name."""
        def take(text):
            words = text.strip().lower()
            parts = [fp.uid for fp in self.board.footprints if fp.reference.lower() == words]
            nets = [net for net in self.net_names() if net.lower() in (words, "/" + words)]
            if not parts and not nets:
                return tr("There is no part and no net {name} on this board.", name=text.strip())
            self.canvas.choose(parts)
            if parts:
                self.canvas.go_to(self.picture.scene.box(parts))
            else:
                self.light_net(nets[0])
                box = draw.join([one.box for one in self._items_of_net(nets[0])])
                if box:
                    self.canvas.go_to(box)
                self.say(Fact(tr("{net} is lit up. Esc puts it out.", net=nets[0])))
            return None

        x1, y1, x2, y2 = self.canvas.view.box(self.canvas.width(), self.canvas.height())
        return self.canvas.ask((x1 + x2) / 2, (y1 + y2) / 2, "", take, width=180, hint=tr("Part or net, for example R1 or GND"))

    def copy_chosen(self):
        uids = self._needs()
        if not uids:
            return False
        try:
            held = board_ops.copies(self.design, uids)
        except ValueError as exc:
            self.say(str(exc))
            return False
        self.copied = held, board_ops.centre(self.design, uids)
        self.say(Fact(trn("Copied {n} thing.", "Copied {n} things.", len(uids))))
        return True

    def paste(self):
        if not self.copied:
            return self.say(tr("Copy something on the board first."))
        held, middle = self.copied

        def make():
            design = tools.copy.copy(self.design)
            design.board = tools.copy.copy(design.board)
            for name in ("footprints", "tracks", "vias", "zones", "graphics", "nets", "groups"):
                setattr(design.board, name, list(getattr(design.board, name)))
            there = {one.uid for _k, one in board_ops.everything(design.board)}
            board_ops.paste(design, held, 0, 0)
            return [one for _k, one in board_ops.everything(design.board) if one.uid not in there]

        try:
            return self.canvas.start(tools.PlaceTool(self, make, tr("Paste"), once=True))
        except ValueError as exc:
            self.say(str(exc))

    # -- drawing
    def start_outline(self, shape="rectangle", radius=0, cutout=False):
        """The board's edge, or a hole through the board: "rectangle", "circle", "polygon"."""
        if self.design.link.outline and self.design.link.options.get("outline_uids") is None:
            self.edit(tr("Board Outline"), lambda design: board_ops._outline_free(design, (), force=True))
            return None
        how = {"radius": radius}
        name = tr("Cutout") if cutout else tr("Board Outline")

        def put(pieces):
            change = board_ops.add_cutout if cutout else board_ops.set_outline
            if self.edit(name, lambda design: change(design, pieces)) and not cutout:
                self.canvas.stop()
                self.canvas.fit()

        def rows():
            def again(**new):
                new = dict(dict(shape=shape, radius=how["radius"], cutout=cutout), **new)
                QtCore.QTimer.singleShot(0, lambda: self.start_outline(**new))  # (not from inside the row's own signal)

            out = [Row(tr("Makes", about="what the tool makes: the outline or a cutout"), "choice", cutout, lambda v: again(cutout=v), [(False, tr("The board's outline")), (True, tr("A cutout"))]),
                   Row(tr("Shape"), "choice", shape, lambda v: again(shape=v), [("rectangle", tr("Rectangle")), ("circle", tr("Circle")), ("polygon", tr("Polygon"))])]
            if shape == "rectangle":
                out.append(Row(tr("Corner radius"), "length", how["radius"], lambda v: how.update(radius=v), hint=tr("0: sharp corners")))
            linked = self.commands.get("outline_linked") if self.design.link.outline else None
            if linked:
                return out + [Row(tr("Follows a sketch"), "info", self.design.link.options.get("sketch_label") or tr("yes")), Row(tr("Break Link..."), "button", None, linked)]
            call = self.commands.get("outline_from_sketch")
            return out + ([Row(tr("From a Sketch..."), "button", None, call)] if call and not cutout else [])

        if shape == "circle":
            tool = tools.RoundTool(self, name, lambda x, y, r: put(board_ops.circle(x, y, r)), "Edge.Cuts", rows)
        elif shape == "polygon":
            tool = tools.ShapeTool(self, name, lambda points: put(board_ops.polygon(points)), True, "Edge.Cuts", rows)
        else:
            tool = tools.BoxTool(self, name, lambda *box: put(board_ops.rectangle(*box, how["radius"])), "Edge.Cuts", rows)
        self.show_panel(self.inspector)
        return self.canvas.start(tool)

    def start_pour(self, settings=None, keepout=()):
        """A pour's or a keep-out's corners."""
        settings = dict(settings or {})
        layers = settings.pop("layers", None)
        net = settings.pop("net", "")

        def done(points):
            on = layers or [self.look.active]
            if keepout:
                self.edit(tr("Keep-out"), lambda design: board_ops.add_keepout(design, points, on, keepout))
            elif self.edit(tr("Copper Pour"), lambda design: board_ops.add_zone(design, points, on, net, **settings)):
                self.poured()

        return self.canvas.start(tools.ShapeTool(self, tr("Keep-out") if keepout else tr("Copper Pour"), done, True, (layers or [self.look.active])[0]))

    def poured(self):
        """A pour is new or was changed: electronics_pcb_ui fills it."""
        call = self.commands.get("pour")
        if call:
            call()

    def start_text(self, text="", layer=None, height=MM):
        how = {"layer": layer or ("B.SilkS" if self.look.below else "F.SilkS"), "height": height, "angle": 0}

        def put(x, y):
            def take(words):
                if not words.strip():
                    return tr("Type the text.")
                self.edit(tr("Text"), lambda design: board_ops.add_text(design, words, x, y, how["layer"], how["height"], angle=how["angle"]))
                return None

            self.canvas.ask(x, y, text, take, width=200, hint=tr("Text"))

        def rows():
            return [self._layer_row(how), Row(tr("Height"), "length", how["height"], lambda v: how.update(height=v)),
                    Row(tr("Angle"), "angle", how["angle"], lambda v: how.update(angle=v))]

        self.show_panel(self.inspector)
        return self.canvas.start(tools.SpotTool(self, tr("Text"), tr("Click where the text goes"), put, rows=rows))

    def _layer_row(self, how):
        names = [one.name for one in self.board.layers if one.name != "Edge.Cuts"] or ["F.SilkS", "B.SilkS"]
        return Row(tr("Layer"), "choice", how["layer"], lambda v: (how.update(layer=v), self.look.hidden.discard(v), self._arrange()),
                   [(n, title(self.board, n)) for n in names])

    def start_drawing(self, kind="line", layer=None):
        """Lines, a rectangle or a circle on the silkscreen or another layer."""
        how = {"layer": layer or ("B.SilkS" if self.look.below else "F.SilkS"), "width": 150_000, "fill": False}

        def add(name, shape, points):
            self.edit(name, lambda design: board_ops.add_graphic(design, shape, points, how["layer"], how["width"], "solid" if how["fill"] else ""))

        def rows():
            out = [self._layer_row(how), Row(tr("Line width"), "length", how["width"], lambda v: how.update(width=v))]
            return out + ([Row(tr("Filled", about="a drawn shape: its inside is filled"), "bool", how["fill"], lambda v: how.update(fill=v))] if kind not in ("line", "arc") else [])

        def on():
            return how["layer"]

        if kind == "circle":
            tool = tools.RoundTool(self, tr("Circle"), lambda x, y, r: add(tr("Circle"), "circle", [(x, y), (x + r, y)]), on, rows)
        elif kind == "rectangle":
            tool = tools.BoxTool(self, tr("Rectangle"), lambda *b: add(tr("Rectangle"), "rect", [b[:2], b[2:]]), on, rows)
        elif kind == "arc":
            tool = tools.ShapeTool(self, tr("Arc"), lambda points: add(tr("Arc"), "arc", points), False, on, rows,
                                   tr("Click where the arc starts, then a point on it, then its end"), most=3)
        elif kind == "polygon":
            tool = tools.ShapeTool(self, tr("Polygon"), lambda points: add(tr("Polygon"), "poly", points), True, on, rows)
        else:
            tool = tools.ShapeTool(self, tr("Line"), lambda points: add(tr("Line"), "polyline" if len(points) > 2 else "line", points), False, on, rows)
        self.show_panel(self.inspector)
        return self.canvas.start(tool)

    def start_hole(self, drill=3_200_000, pad=0):
        """Holes for screws."""
        how = {"drill": drill, "pad": pad, "net": ""}

        def put(x, y):
            self.edit(tr("Hole"), lambda design: board_ops.add_mounting_hole(design, x, y, how["drill"], how["pad"], how["net"]))

        def ghost(x, y):
            ring = [("disc", x, y, how["pad"] / 2, "pad")] if how["pad"] else []
            return ring + [("ring", x, y, how["drill"] / 2, 60_000, "npth")]

        def rows():
            return [Row(tr("Hole"), "length", how["drill"], lambda v: how.update(drill=v), hint=tr("M3 screws: 3.2 mm")),
                    Row(tr("Copper ring"), "length", how["pad"], lambda v: how.update(pad=v), hint=tr("0: a bare hole")),
                    Row(tr("Signal"), "choice", how["net"], lambda v: how.update(net=v), [("", tr("none", about="no signal"))] + [(n, n) for n in self.net_names()])]

        self.show_panel(self.inspector)
        return self.canvas.start(tools.SpotTool(self, tr("Hole"), tr("Click where the hole goes"), put, ghost, rows))

    def edit_text(self, key):
        """A text is typed over where it stands."""
        kind, one = self.kind_of(key), self.thing(key)
        if kind == "graphic":
            uid, name, (x, y), text = one.uid, None, one.points[0], one.text
        else:
            name = key[2] if kind == "field" else "Value"
            found = model.find_field(one, name)
            if name == "Reference" and board_ops.symbol_uid(self.design, one):
                return self.say(tr("{reference} is named in the schematic (Ctrl+1): the board follows.", reference=one.reference))
            if found is None:
                return None
            uid, text = one.uid, found.value
            x, y = place.apply(place.footprint_matrix(one), found.x, found.y) if kind == "field" else (one.x, one.y)

        def take(words):
            if not words.strip():
                return tr("Type the text.")
            self.edit(tr("Text"), lambda design: board_ops.set_text(design, uid, words, name))
            return None

        return self.canvas.ask(x, y, text, take, width=160, hint=known_text(name) or tr("Text"))

    # --------------------------------------------------------------------------------------------- the check
    def check(self, progress=None, cancel=None):
        """DRC of everything."""
        self.drop_draft()
        found = drc.check(self.design, progress=progress, cancel=cancel, unit="mm" if self.unit == "mm" else "in")
        if drc.remember(self.design.rules, found):
            self.remembered = True  # (no step of the person's: it is written along with the next one)
        self.found, self.changed_since, self.at_finding, self.marks = found, False, None, []
        self._unsay()
        self.errors.show_found(found)
        self.show_panel(self.errors)
        self.canvas.update()
        return found

    def go_to_finding(self, one, near=False):
        self.at_finding = one
        keys = [uid for uid in one.items if uid in self.table()]
        pads = {uid.split("/")[0] for uid in one.items if "/" in uid}
        owners = {pad.uid: fp.uid for fp in self.board.footprints for pad in fp.pads if pad.uid}
        keys += [owners[uid] for uid in one.items if uid in owners] + [uid for uid in pads if uid in self.table()]
        self.canvas.choose(list(dict.fromkeys(keys)), quiet=True)
        if one.layer in self.look.hidden:
            self.show_layer(one.layer, True)
        if one.place:
            x, y = one.place
            half = 4 * MM if near else 6 * MM
            self.canvas.go_to((x - half, y - half, x + half, y + half))
        self.canvas.update()

    def accept(self, one, on=True):
        def change(design):
            drc.accept(design.rules, one, on)
            return []

        if self.edit(tr("Accept Finding") if on else tr("Report Finding Again"), change, ("rules",)) is not None:
            self.check()

    def set_severity(self, rule, level):
        def change(design):
            design.rules.severities[rule] = level
            return []

        if self.edit(tr("Design Rules"), change, ("rules",)) is not None:
            self.check()

    # --------------------------------------------------------------------------------------------- the Inspector
    def options_changed(self):
        """The Inspector shows the tool in hand, or what is chosen."""
        inspector = getattr(self, "inspector", None)
        if inspector is None:
            return
        try:
            tool = self.canvas.tool
            rows = tool.options() if hasattr(tool, "options") else []
            if rows:
                uids = list(tool.draft.uids) if getattr(tool, "draft", None) is not None else []
                inspector.show_rows(self._name_of(uids, tool.draft.design) if uids else tool.name, rows)
                return
            uids = self.chosen_uids()
            if uids and tool is self.canvas.idle:
                inspector.show_rows(self._name_of(uids, self.design), self.inspector_rows(uids))
            else:
                inspector.show_rows(tr("Board") if tool is self.canvas.idle else tool.name, self._board_rows() if tool is self.canvas.idle else [])
        except (RuntimeError, board_ops.BoardError):
            pass  # (closed, or an undo took away what was chosen: the board is read again in a moment)
        except Exception as exc:
            warn("electronics, the Inspector: %s" % exc)

    def _name_of(self, uids, design):
        found = board_ops.named(design, uids)
        if len(found) == 1:
            kind, one = found[0]
            return one.reference or one.name if kind == "footprint" else tr("Keep-out") if kind == "zone" and one.keepout else KINDS[kind]
        kinds = {}
        for kind, _one in found:
            kinds[kind] = kinds.get(kind, 0) + 1
        return tjoin(", ", [many(count, kind) for kind, count in kinds.items()])

    def _board_rows(self):
        board = self.board
        found = [outline.box(one) for one in outline.loops(board) if one.closed]
        box = draw.join(found) if found else None  # (the edge is the middle of its line)
        size = "%s x %s" % (self._length(box[2] - box[0]), self._length(box[3] - box[1])) if box else tr("none yet: draw one with Board Shape")
        waiting = sum(1 for wire in self.live.wires.airwires())
        return [
            Row(tr("Outline"), "info", size), Row(tr("Thickness"), "info", self._length(board.thickness)),
            Row(tr("Copper layers"), "info", str(len(board.copper))), Row(tr("Parts"), "info", str(len(board.footprints))),
            Row(tr("Nets"), "info", str(len(self.net_names()))), Row(tr("Traces, vias"), "info", "%d, %d" % (len(board.tracks), len(board.vias))),
            Row(tr("Unrouted"), "info", str(waiting)),
        ]

    def inspector_rows(self, uids, design=None):
        """What can be seen and changed of these things."""
        found = board_ops.named(design or self.design, uids)
        kinds = {kind for kind, _one in found}
        things = [one for _kind, one in found]
        draft = design is not None and design is not self.design

        def same(read):
            values = [read(one) for one in things]
            return values[0] if all(value == values[0] for value in values) else MIXED

        def put(name, change):
            """An `apply` for the real design (None while the thing hangs on the pointer)."""
            return None if draft else lambda value: self._apply(name, lambda design: change(design, value))

        rows = []
        if kinds == {"footprint"}:
            rows += self._part_rows(found, same, put)
        elif kinds <= {"track", "via"}:
            rows += self._copper_rows(found, kinds, same, put)
        elif kinds == {"zone"}:
            rows += self._zone_rows(found, same, put)
        elif kinds == {"graphic"}:
            rows += self._graphic_rows(found, same, put)
        rows.append(Row(tr("Locked"), "bool", same(lambda one: one.locked), put("Lock", lambda design, on: board_ops.lock(design, uids, on))))
        return rows

    def _apply(self, name, change, sections=SECTIONS):
        """An Inspector's change; a refusal goes back to the row as a ValueError."""
        if self.edit(name, change, sections, quiet=True) is None:
            raise ValueError(self.refused)

    def _part_rows(self, found, same, put):
        things = [one for _k, one in found]
        uids = [one.uid for one in things]
        rows = []
        if len(things) == 1:
            one = things[0]
            x, y = self.shown_place(one.x, one.y)
            linked = board_ops.symbol_uid(self.design, one)
            rows += [
                Row(tr("Name"), "text", one.reference, None if linked else put("Name", lambda d, v: board_ops.set_text(d, one.uid, v, "Reference")),
                    hint=tr("Named in the schematic") if linked else ""),
                Row(tr("Value"), "text", one.value, None if linked else put("Value", lambda d, v: board_ops.set_text(d, one.uid, v, "Value")),
                    hint=tr("Given in the schematic") if linked else ""),
                Row(tr("Package"), "info", one.name),
                Row("X", "length", x, put("Move", lambda d, v: board_ops.move_to(d, one.uid, self.real_place(x=v)[0], one.y))),
                Row("Y", "length", y, put("Move", lambda d, v: board_ops.move_to(d, one.uid, one.x, self.real_place(y=v)[1]))),
            ]
        rows += [
            Row(tr("Angle"), "angle", same(lambda one: one.angle), put("Rotate", self._set_angle(uids))),
            Row(tr("Side"), "choice", same(lambda one: one.side), put("Flip", self._set_side(uids)), [("front", tr("Top", about="side of a circuit board")), ("back", tr("Bottom", about="side of a circuit board"))]),
        ]
        rows += [Row(tr("Name shown"), "bool", same(lambda one: self._shown(one, "Reference")), put(tr("Show Name"), self._show_field(uids, "Reference"))),
                 Row(tr("Value shown"), "bool", same(lambda one: self._shown(one, "Value")), put(tr("Show Value"), self._show_field(uids, "Value")))]
        if len(things) == 1 and 0 < len(things[0].pads) <= 64:
            rows.append(Row(tr("Pads"), "head"))
            seen = set()
            for pad in things[0].pads:
                if pad.number and (pad.number, pad.net) not in seen:
                    seen.add((pad.number, pad.net))
                    rows.append(Row(pad.number, "info", pad.net or tr("not connected")))
        return rows

    @staticmethod
    def _shown(one, name):
        found = model.find_field(one, name)
        return found is not None and not found.hidden

    @staticmethod
    def _show_field(uids, name):
        def change(design, on):
            for uid in uids:
                board_ops.set_text(design, uid, field=name, hidden=not on)
            return uids

        return change

    @staticmethod
    def _set_angle(uids):
        def change(design, value):
            return [u for uid in uids for u in board_ops.turn(design, [uid], value - board_ops.named(design, [uid])[0][1].angle)]

        return change

    @staticmethod
    def _set_side(uids):
        def change(design, side):
            return [u for uid in uids if board_ops.named(design, [uid])[0][1].side != side for u in board_ops.flip(design, [uid])]

        return change

    def _copper_rows(self, found, kinds, same, put):
        uids = [one.uid for _k, one in found]
        nets = [("", tr("none", about="no signal"))] + [(n, n) for n in self.net_names()]
        rows = [Row(tr("Signal"), "choice", same(lambda one: one.net), put("Signal", lambda d, v: board_ops.set_net(d, uids, v)), nets)]
        if kinds == {"track"}:
            copper = self.board.copper
            total = sum(board_ops.track_length(one) for _k, one in found)
            rows += [
                Row(tr("Width"), "length", same(lambda one: one.width), put("Width", lambda d, v: board_ops.set_width(d, uids, v))),
                Row(tr("Layer"), "choice", same(lambda one: one.layer), put("Layer", lambda d, v: board_ops.set_layer(d, uids, v)),
                    [(n, title(self.board, n)) for n in copper]),
                Row(tr("Length"), "info", self._length(round(total))),
            ]
            net = same(lambda one: one.net)
            if net is not MIXED and net:
                whole = sum(board_ops.track_length(one) for one in self.board.tracks if one.net == net)
                rows.append(Row(tr("Length of the net"), "info", self._length(round(whole))))
        elif kinds == {"via"}:
            rows += [
                Row(tr("Diameter"), "length", same(lambda one: one.size), put("Via", lambda d, v: board_ops.set_via(d, uids, size=v))),
                Row(tr("Hole"), "length", same(lambda one: one.drill), put("Via", lambda d, v: board_ops.set_via(d, uids, drill=v))),
            ]
        return rows

    def _zone_rows(self, found, same, put):
        uids = [one.uid for _k, one in found]
        if any(one.keepout for _k, one in found):
            one = found[0][1]
            no = {"tracks": tr("traces"), "vias": tr("vias"), "pads": tr("pads"), "pour": tr("pours"), "footprints": tr("parts")}
            return [Row(tr("Layers"), "info", tjoin(", ", [title(self.board, n) for n in one.layers])),
                    Row(tr("Not allowed"), "info", tjoin(", ", [no[k] for k, on in (one.keepout or {}).items() if on and k in no]))]

        def setting(name, words=None):
            def change(design, value):
                return [u for uid in uids for u in board_ops.set_zone(design, uid, **{name: value})]

            apply = put(words or "Pour", change)
            return None if apply is None else lambda value: (apply(value), self.poured())[0]

        ranks = [(n, tr("1 (the strongest)") if n == 1 else str(n)) for n in range(1, 7)]
        rank = setting("priority")
        return [
            Row(tr("Signal"), "choice", same(lambda one: one.net), setting("net"), [("", tr("none", about="no signal"))] + [(n, n) for n in self.net_names()]),
            Row(tr("Layers"), "info", tjoin(", ", [title(self.board, n) for n in found[0][1].layers])),
            Row(tr("Rank"), "choice", same(lambda one: board_ops.rank_of(one.priority)),
                None if rank is None else lambda v: rank(board_ops.priority_of(v)), ranks, tr("Where pours overlap the one with the low rank has the copper")),
            Row(tr("Isolate", about="free room round a copper pour"), "length", same(lambda one: one.clearance), setting("clearance"), hint=tr("The least distance to other copper; the rules can ask for more")),
            Row(tr("Width"), "length", same(lambda one: one.min_width), setting("min_width"), hint=tr("Nothing thinner than this is filled")),
            Row(tr("Pads"), "choice", same(lambda one: one.connect), setting("connect"),
                [("thermal", tr("Thermals")), ("thru_thermal", tr("Thermals for holes, SMD solid")), ("solid", tr("Solid", about="pads joined to a pour all round")), ("none", tr("Not joined"))]),
            Row(tr("Thermal gap"), "length", same(lambda one: one.thermal_gap), setting("thermal_gap")),
            Row(tr("Thermal spokes"), "length", same(lambda one: one.thermal_width), setting("thermal_width")),
            Row(tr("Orphans"), "bool", same(lambda one: one.islands == "keep"), None if put("", None) is None else lambda on: setting("islands")("keep" if on else "remove"),
                hint=tr("Keep pieces of copper that reach no pad")),
        ]

    def _graphic_rows(self, found, same, put):
        uids = [one.uid for _k, one in found]
        rows = [Row(tr("Layer"), "info", title(self.board, same(lambda one: one.layer)) if same(lambda one: one.layer) is not MIXED else tr("(different)"))]
        things = [one for _k, one in found]
        if len(things) == 1 and things[0].kind == "text":
            one = things[0]
            x, y = self.shown_place(*one.points[0])
            rows += [
                Row(tr("Text"), "text", one.text, put("Text", lambda d, v: board_ops.set_text(d, one.uid, v))),
                Row(tr("Height"), "length", one.style.height if one.style else MM, put("Text", lambda d, v: board_ops.set_text(d, one.uid, height=v))),
                Row(tr("Angle"), "angle", one.angle, put("Text", lambda d, v: board_ops.set_text(d, one.uid, angle=v))),
                Row("X", "length", x, put("Move", lambda d, v: board_ops.move(d, uids, self.real_place(x=v)[0] - one.points[0][0], 0))),
                Row("Y", "length", y, put("Move", lambda d, v: board_ops.move(d, uids, 0, self.real_place(y=v)[1] - one.points[0][1]))),
            ]
        elif all(one.kind not in ("text", "textbox", "other") for one in things):
            def width(design, value):
                if value <= 0:
                    raise board_ops.BoardError(tr("A line's width is more than 0."))
                for _kind, one in board_ops.named(design, uids):
                    one.width = int(value)
                return uids

            rows.append(Row(tr("Line width"), "length", same(lambda one: one.width), put(tr("Line Width"), width)))
            if len(things) == 1 and things[0].kind == "line":
                rows.append(Row(tr("Length"), "info", self._length(round(math.dist(*things[0].points[:2])))))
        return rows

    # --------------------------------------------------------------------------------------------- closing
    def closing(self):
        """The tab goes: nothing half done may stay."""
        self._resting.stop()
        self._checks.stop()
        self._reloads.stop()
        self.canvas.start(self.canvas.idle.__class__(self.canvas))
        self.drop_draft()
