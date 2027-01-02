# SPDX-License-Identifier: LGPL-2.1-or-later
"""The schematic editor (docs/fission180/parity/electronics.md, section 3): a tab "<name> Schematic" of an electronics design.

    open_editor(obj) -> SchematicPage       its tab comes to the front
    page_of(obj)                            the open one, or None

A page shows one sheet at a time. What a person does goes through SchematicPage.do(name, function of ecad/sch_ops.py, ...): one undo
step; the board, once it has parts, is brought along in the same step. The picture follows every change, also those of the AI tools, an
undo and the other editor (electronics.watch).

Here: the page and the commands of the ribbon. The tools: electronics_sch_tools.py; the panels: electronics_sch_panels.py; the
picture: electronics_sch_draw.py."""

import json
import sys
import time

import FreeCAD as App

from . import commands, electronics, electronics_probe, electronics_tabs, electronics_ui, log, mirror, pointer, warn
from . import electronics_sch_draw as sch_draw
from . import electronics_sch_tools as tools
from .compat import QtCore, QtGui, QtWidgets
from .ecad import annotate, netlist, sch_ops, textvars
from .ecad import model as m
from .ecad.model import Fact, told
from .electronics_canvas import Canvas, EditorPage, design_unit, unswept
from .electronics_draw import Grid, Item, Scene
from .i18n import known_text, tjoin, tr, trn

KIND = "elec_schematic"
SLOW = 0.4  # s: an ERC that takes longer does not run by itself after each change
MIME = "application/x-fission180-schematic"
SIDE = {"schematic", "schematic_symbols", "design", "library", "rules"}  # the sections a schematic is drawn from
_keep = {"scope": "all"}  # what a tool was set to last


def page_of(obj):
    """The open page of a design, or None."""
    return electronics_tabs.page_of(obj, electronics_ui.EDITORS[KIND][1])


def open_editor(obj):
    """The schematic of an electronics design, in its tab. Returns the page."""
    return electronics_ui.open_tab(obj, KIND, lambda: SchematicPage(obj))


def current():
    """The page in front, or None."""
    page = electronics_ui.editor(KIND)
    return page if isinstance(page, SchematicPage) else None


class SchematicPage(EditorPage):
    """The tab. `sheet`: the file name of the sheet that shows, `path`: at which use of it."""

    changed = QtCore.Signal() if hasattr(QtCore, "Signal") else None

    def __init__(self, obj, parent=None):
        self.obj = obj
        self.doc_name, self.obj_name = obj.Document.Name, obj.Name
        design = electronics.read(obj)
        self.sheet, self.path = design.schematic.root, "/" + design.schematic.top.uid
        self.findings, self.keep_moving, self.closed = [], True, False
        self._things, self._nets, self._targets, self._views = {}, None, None, {}
        self.erc_seconds, self.erc_notes = 0.0, []
        self.checked = False  # the ERC has run once
        self._ready = None  # the netlist the step just made has worked with
        self.hidden = set()  # layers of the picture that do not show (Display Layers)
        self.sim, self._results, self.net_values = None, None, {}  # (the simulation: electronics_sim_ui.py)
        canvas = Canvas(Scene(sch_draw.layers()), None, Grid(2_540_000, 1_270_000))
        super().__init__(canvas, parent, design_unit(obj.Document))
        canvas.drag_tool = self._drag
        canvas.opening = self.drawing_box
        canvas.closest = 1.3e-5  # (a symbol and what is around it)
        canvas.menu = self._menu
        canvas.on_key = self._key
        canvas.keys = {
            "Del", "Backspace", "Ctrl+C", "Ctrl+X", "Ctrl+V", "Ctrl+A", "Space", "Left", "Right", "Up", "Down", "Ctrl+F", "F2", "Enter",
        }
        canvas.chosen.connect(self._chosen)
        canvas.opened.connect(self._opened)
        canvas.hovered.connect(self._hovered)
        from . import electronics_sch_panels as panels

        self.sheets_bar = panels.SheetsBar(self)
        self.layout().insertWidget(1, self.sheets_bar)
        self.strip = panels.Strip(self)
        self.layout().insertWidget(1, self.strip)
        self.place_panel = self.add_panel(tr("Place"), panels.PlacePanel(self))
        self.inspector = self.add_panel(tr("Inspector"), panels.InspectorPanel(self))
        self.errors = self.add_panel(tr("Errors"), panels.ErrorsPanel(self))
        self.finder = self.add_panel(tr("Find"), panels.FindPanel(self))
        self._late = QtCore.QTimer(self)
        self._late.setSingleShot(True)
        self._late.timeout.connect(self.refresh)
        self._check_late = QtCore.QTimer(self)
        self._check_late.setSingleShot(True)
        self._check_late.setInterval(500)
        self._check_late.timeout.connect(self._live_check)
        electronics.watch(self._told)
        electronics_probe.hear(self._probed)
        self.refresh()
        canvas.fit_first()
        self.show_panel(self.inspector if design.schematic.top.symbols else self.place_panel)

    def drawing_box(self):
        """What is drawn, with a margin; None on an empty sheet (then all of it shows)."""
        box = self.box_of(list(self._things)) if self._things else None
        if box is None:
            return None
        edge = 4 * 2_540_000
        wide, high = max(box[2] - box[0] + 2 * edge, 40 * 2_540_000), max(box[3] - box[1] + 2 * edge, 25 * 2_540_000)
        x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        return x - wide / 2, y - high / 2, x + wide / 2, y + high / 2

    # -- the design ----------------------------------------------------------------------------------------
    @property
    def design(self):
        return electronics.read(self.obj)

    @property
    def nets(self):
        """The netlist of the design as it is now."""
        design = self.design
        if self._nets is None or self._nets[0] is not design:
            self._nets = (design, netlist.build(design.schematic))
        return self._nets[1]

    @property
    def targets(self):
        """Where a net can join on this sheet."""
        design = self.design
        if self._targets is None or self._targets[0] is not design:
            self._targets = (design, tools.Targets(design, self.sheet))
        return self._targets[1]

    def alive(self):
        try:
            return not self.closed and self.obj.Document is not None and electronics.is_design(self.obj)
        except (ReferenceError, RuntimeError):
            return False

    def said(self, text):
        """A text of this sheet with its ${...} filled in."""
        use = next((one for one in netlist.uses(self.design.schematic) if one.path == self.path), None)
        return textvars.expand(text, self.design, sheet=textvars.of_sheet(self.design, use) if use is not None else None)

    def thing(self, key):
        """The thing of a key on this sheet, or None."""
        if isinstance(key, tuple):
            key = key[1] if key and key[0] == "field" else None
        return self._things.get(key)

    def _told(self, obj, sections):
        """The design changed (this editor, the other one, an undo, the AI tools)."""
        if self.closed:
            return
        try:
            mine = obj.Document.Name == self.doc_name and obj.Name == self.obj_name
        except (ReferenceError, RuntimeError):
            return
        if mine and (sections is None or SIDE & set(sections)):
            self._nets = self._targets = None
            if self.sim is not None and (sections is None or {"schematic", "schematic_symbols"} & set(sections)):
                self.sim.stale()
            self._late.start(0)

    def refresh(self):
        """Draws the sheet anew."""
        self._late.stop()
        if not self.alive():
            return
        try:
            with unswept():
                self._refresh()
        except electronics.ElectronicsError as exc:
            self.tell(str(exc))
        except Exception as exc:
            warn("schematic: %s" % exc)

    def _refresh(self):
        design = self.design
        self._nets, self._targets = (design, self._ready) if self._ready is not None else None, None
        self._ready = None
        uses = netlist.uses(design.schematic)
        if not any(use.path == self.path and use.file == self.sheet for use in uses):
            use = next((one for one in uses if one.file == self.sheet), uses[0])
            self.sheet, self.path = use.file, use.path
            self.canvas.stop()
        here = sch_ops.sheet_of(design, self.sheet)
        self._things = {one.uid: one for one in sch_ops.everything(design, self.sheet)}
        for box in here.sheets:
            self._things.update((pin.uid, pin) for pin in box.pins)
        found = [one for one in self.findings if set(one.items) or one.place]
        scene = sch_draw.sheet_scene(design, self.sheet, self.path, found, set(design.rules.exclusions))
        if self.net_values:
            scene.replace((), self._value_items())
        if self.hidden:
            self._veil(scene)
        self.canvas.changed(scene)
        self._light()
        self.sheets_bar.refresh()
        if self.sim is not None:
            self.sim.refresh()
        self.inspector.refresh()
        self.finder.refresh()
        self.place_panel.renew()
        self._check_late.start()

    def do(self, name, function, *args, connects=False, quiet=False, **more):
        """One undo step: function(design, *args, **more) -> Did. None when it was refused (the reason is told).
        `connects`: it can change what is connected or which parts there are: the board follows."""
        self.strip.hide()
        if not self.alive():
            return None
        try:
            with unswept(), electronics.edit(self.obj, name, SIDE) as design:
                did = function(design, *args, **more)
                self._board_follows(design, did, name, connects or _counts(did))
        except (sch_ops.NotPossible, electronics.ElectronicsError) as exc:
            self._ready = None
            self.tell(str(exc))
            self.refresh()
            return None
        except Exception as exc:
            self._ready = None
            warn("%s: %s" % (name, exc))
            self.tell(tr("{name} did not work: nothing was changed.", name=name))
            self.refresh()
            return None
        self.refresh()
        notes = list(getattr(did, "notes", ()))
        if notes and not quiet:
            self.tell(told(notes))
        return did

    def _board_follows(self, design, did, name, connects=True):
        """A board that has parts already gets the change in the same undo step (parity D2, D6). Only when it is another one then is it
        written again: a big board is most of the design."""
        board = getattr(did, "board", None)
        if board is None and connects and design.board.footprints:
            from .ecad import sync

            self._ready = netlist.build(design.schematic)
            board = sync.follow(design, nets=self._ready)
            if hasattr(did, "board"):
                did.board = board
                did.notes += [note for note in board.notes if note not in did.notes]
        if board is not None and board.touched:
            with electronics.edit(self.obj, name):  # (this step writes all sections)
                pass

    # -- choosing ------------------------------------------------------------------------------------------
    def uids(self, texts=False):
        """The things that are chosen (without marks). `texts`: a chosen text stands for its part."""
        found = [key if isinstance(key, str) else key[1] for key in self.canvas.selection if isinstance(key, str) or texts and key[0] == "field"]
        return list(dict.fromkeys(found))

    def movable(self, key):
        return isinstance(key, str) and key in self._things or (isinstance(key, tuple) and key[0] == "field")

    def box_of(self, keys):
        return self.canvas.scene.box(keys)

    def _chosen(self, keys):
        self._light()
        if keys and self.canvas.tool is self.canvas.idle and self.panels.currentWidget() is self.place_panel and not self.place_panel.instead:
            self.show_panel(self.inspector)
        self.inspector.refresh()
        self._speak(keys)

    def _light(self):
        """The net of what is chosen lights up, all of it."""
        keys, nets = [], self.nets if self.canvas.selection else None
        for key in self.canvas.selection:
            one = self.thing(key) if isinstance(key, str) else None
            if isinstance(one, (m.Wire, m.Label, m.Junction, m.BusEntry, m.SheetPin)):
                group = nets.group_of(key, self.path)
                if group is None:
                    continue
                many = group.uids() if group.bus or not group.net else nets.uids(group.net, self.path)
                keys += [(uid, "hover") for uid in many if uid not in self.canvas.selection]
        self.canvas.light(list(dict.fromkeys(keys)) + self._probe_keys())

    def net_name(self, key):
        """The name of the net a wire, label... is on, "" for none."""
        return self.nets.net_of(key, self.path) if isinstance(key, str) else ""

    def _speak(self, keys):
        """Cross-probe: the board is told what is chosen here."""
        parts, nets = [], []
        prefix = "/" + self.path.split("/", 2)[2] + "/" if self.path.count("/") > 1 else "/"
        for key in keys:
            one = self.thing(key)
            if isinstance(one, m.SheetSymbol):
                parts.append(prefix + one.uid)
            elif isinstance(one, (m.Wire, m.Label, m.Junction, m.BusEntry, m.SheetPin)):
                name = self.net_name(key)
                if name:
                    nets.append(name)
        try:
            electronics_probe.say(self.obj, "schematic", parts, (), nets)
        except (ReferenceError, RuntimeError):
            pass

    def _probe_keys(self):
        """What the board has chosen, on this sheet: parts, and the nets' wires."""
        chosen = getattr(self, "_probe", None)
        if not chosen:
            return []
        prefix = "/" + self.path.split("/", 2)[2] + "/" if self.path.count("/") > 1 else "/"
        keys = []
        for path in list(chosen.parts) + [pin[0] for pin in chosen.pins]:
            if path.startswith(prefix) and path[len(prefix):] in self._things:
                keys.append((path[len(prefix):], "probe"))
        for net in chosen.nets:
            keys += [(uid, "probe") for uid in self.nets.uids(net, self.path)]
        return list(dict.fromkeys(keys))

    def _probed(self, obj, source, chosen):
        """The board (or the AI) chose something."""
        if source == "schematic" or self.closed:
            if source == "schematic":
                self._probe = None
            return
        try:
            if obj.Document.Name != self.doc_name or obj.Name != self.obj_name:
                return
        except (ReferenceError, RuntimeError):
            return
        self._probe = chosen
        self.canvas.choose([], quiet=True)
        if chosen.parts and not self._probe_keys():
            self._go_to_path(chosen.parts[0])
        self._light()
        keys = [key for key, _role in self._probe_keys()]
        if keys:
            box = self.box_of(keys)
            view = self.canvas.view.box(self.canvas.width(), self.canvas.height())
            if chosen.zoom or box is not None and not (view[0] <= box[0] and box[2] <= view[2] and view[1] <= box[1] and box[3] <= view[3]):
                self.canvas.go_to(box)
        self.inspector.refresh()

    def _go_to_path(self, path):
        """Shows the sheet a part ("/<box>/<symbol>") is on."""
        root = "/" + self.design.schematic.top.uid
        full = root + path.rsplit("/", 1)[0]
        for use in netlist.uses(self.design.schematic):
            if use.path == full:
                self.show_sheet(use.file, use.path)
                return

    def go_to(self, uid=None, place=None, path=None, choose=True):
        """Brings a thing (or a place) into view, on whichever sheet it is."""
        if uid is not None and uid not in self._things:
            found = sch_ops.find(self.design, uid)
            if found is None:
                return False
            if path is None or not any(use.path == path for use in netlist.uses(self.design.schematic)):
                path = sch_ops.paths_of(self.design, found[0])[0]
            self.show_sheet(found[0], path)
        elif path is not None and path != self.path:
            use = next((one for one in netlist.uses(self.design.schematic) if one.path == path), None)
            if use is not None:
                self.show_sheet(use.file, use.path)
        box = self.box_of([uid]) if uid is not None else None
        if place is not None:
            box = (place[0] - 6_000_000, place[1] - 4_000_000, place[0] + 6_000_000, place[1] + 4_000_000)
        if box is None:
            return False
        self.canvas.go_to(box)
        if uid is not None and choose:
            self.canvas.choose([uid])
        return True

    def _hovered(self, key):
        words = ""
        one = self.thing(key) if key is not None else None
        if isinstance(one, (m.Wire, m.Label, m.Junction, m.BusEntry, m.SheetPin)):
            name = self.net_name(key)
            words = tr("Net {net}", net=name) if name else (tr("Bus") if getattr(one, "bus", False) else "")
        elif key is not None and self.canvas.at is not None:
            words = self.canvas.scene.tip(*self.canvas.at, self.canvas.reach / self.canvas.view.scale)
        if isinstance(key, tuple) and key[0] == "finding":
            words = next((one.text for one in self.findings if one.key() == key[1]), words)
        if self.canvas.tool is self.canvas.idle:
            self._hint(words)

    # -- the mouse and the keys -----------------------------------------------------------------------------
    def _drag(self, keys, x, y):
        keys = [key for key in keys if self.movable(key)]
        return tools.MoveTool(self, keys, drag=True) if keys else None

    def _opened(self, key):
        """A double click: what one most likely wants to change."""
        if isinstance(key, tuple) and key[0] == "finding":
            self.show_errors()
            return
        one = self.thing(key)
        if isinstance(key, tuple) and key[0] == "field":
            self.edit_field(key[1], key[2])
        elif isinstance(one, m.SheetSymbol):
            self.edit_field(key, "Value")
        elif isinstance(one, m.SheetBox):
            self.enter(one)
        elif isinstance(one, (m.Wire, m.Label, m.Junction, m.SheetPin)):
            self.edit_name(key)
        elif isinstance(one, m.Graphic) and one.kind in ("text", "textbox"):
            self.edit_text(one)

    def _key(self, name):
        chosen = self.uids()
        if name in ("Del", "Backspace"):
            return self.delete() if self.canvas.selection else False
        if name == "Ctrl+C":
            return self.copy()
        if name == "Ctrl+X":
            return self.copy() and self.delete()
        if name == "Ctrl+V":
            return self.paste()
        if name == "Ctrl+A":
            self.canvas.choose([key for key in self.canvas.scene.keys if isinstance(key, str)])
            return True
        if name == "Ctrl+F":
            self.show_find()
            return True
        if name == "Space" and chosen:
            return self.rotate()
        if name in ("Left", "Right", "Up", "Down"):
            if not self.canvas.selection:
                return False
            step = self.canvas.grid.step
            dx, dy = {"Left": (-step, 0), "Right": (step, 0), "Up": (0, -step), "Down": (0, step)}[name]
            keys = [key for key in self.canvas.selection if self.movable(key)]
            if keys:
                self.do(tr("Move"), tools.move_step, keys, dx, dy, 0, "", self.sheet)
            return True
        if name in ("F2", "Enter") and len(self.canvas.selection) == 1:
            self._opened(self.canvas.selection[0])
            return True
        return False

    def _menu(self, _x, _y, found):
        """The menu of a right click."""
        chosen = self.uids()
        things = [self.thing(key) for key in chosen]
        fields = [key for key in self.canvas.selection if isinstance(key, tuple) and key[0] == "field"]
        marks = [key for key in self.canvas.selection if isinstance(key, tuple) and key[0] == "finding"]
        entries = []
        if marks:
            accepted = marks[0][1] in self.design.rules.exclusions
            entries += [
                (tr("Disapprove") if accepted else tr("Approve"), lambda: self.accept([marks[0][1]], not accepted)),
                (tr("Show in Errors"), self.show_errors), None,
            ]
        parts = [one for one in things if isinstance(one, m.SheetSymbol)]
        nets = [one for one in things if isinstance(one, (m.Wire, m.Label, m.Junction, m.SheetPin))]
        if len(parts) == 1 and len(things) == 1:
            entries += [(tr("Value...") + "\tV", lambda: self.edit_field(parts[0].uid, "Value")), (tr("Name...") + "\tN", lambda: self.edit_field(parts[0].uid, "Reference"))]
            drawn = netlist.drawing(self.design.schematic, parts[0])
            if drawn is not None and drawn.units > 1:
                now = netlist.unit_of(parts[0], self.path)
                entries.append((tr("Unit", about="one of several alike gates in a chip"), [
                    (sch_draw.unit_name(n, drawn), lambda n=n: self.do(tr("Gate Swap"), sch_ops.swap_unit, parts[0].uid, n, self.path, connects=True), True, n == now)
                    for n in range(1, drawn.units + 1)
                ]))
        if len(nets) == 1 and len(things) == 1:
            entries += [
                (tr("Name...") + "\tN", lambda: self.edit_name(nets[0].uid)),
                (tr("Label..."), lambda: self.start_label(_x, _y)),
            ]
            if self.net_name(nets[0].uid):
                entries.append((tr("Class", about="net class"), self.class_entries(nets[0].uid)))
        if len(things) == 1 and isinstance(things[0], m.SheetBox):
            box = things[0]
            entries += [(tr("Open Sheet"), lambda: self.enter(box)), (tr("Update Sheet Pins"), lambda: self.update_sheet_pins(box.uid))]
        if fields and not things:
            entries += [(tr("Edit..."), lambda: self.edit_field(fields[0][1], fields[0][2])), (tr("Hide"), lambda: self.hide_field(*fields[0][1:]))]
        if things or fields:
            entries += [None, (tr("Move") + "\tM", self.move_chosen)]
        if things:
            entries += [
                (tr("Rotate") + "\tSpace", self.rotate), (tr("Mirror"), self.mirror), None,
                (tr("Cut", about="clipboard: cut and paste") + "\tCtrl+X", lambda: self.copy() and self.delete()), (tr("Copy") + "\tCtrl+C", self.copy), (tr("Delete") + "\tDel", self.delete),
            ]
        entries += [None, (tr("Paste") + "\tCtrl+V", self.paste, True if self.clip() else tr("Nothing from a schematic was copied"))]
        if not things:
            entries += [(tr("Place Component") + "\tA", self.place_component), (tr("Net") + "\tR", self.net)]
            above = self._above()
            if above is not None:
                entries += [None, (tr("Leave Sheet"), lambda: self.show_sheet(above.file, above.path))]
        entries += [None, (tr("Properties"), lambda: self.show_panel(self.inspector))]
        return entries

    # -- what the commands do --------------------------------------------------------------------------------
    def place_component(self, what=None, **more):
        """Place Component: the panel, or a part right on the pointer."""
        self.place_panel.replace(())
        if what is None:
            self.show_panel(self.place_panel)
            self.place_panel.look()
            return None
        try:
            tool = tools.PlaceTool(self, what, **more)
        except sch_ops.NotPossible as exc:
            self.tell(str(exc))
            return None
        self.canvas.setFocus()
        return self.canvas.start(tool)

    def power(self, name):
        return self.place_component(sch_ops.power_symbol(name) if not self._has_symbol(name) else name)

    def _has_symbol(self, name):
        from .ecad import parts

        symbol, _library = sch_ops.find_symbol([self.design.library, parts.library()], name)
        return symbol is not None and bool(symbol.power)

    def net(self, bus=False):
        self.canvas.setFocus()
        self.canvas.choose([])
        return self.canvas.start(tools.WireTool(self, bus))

    def join_net(self, points, bus=False, kind=""):
        """A net (or bus) along the points. Two nets that both have a name: the person says which one stays."""
        first, last = self.names_at(points[0]), self.names_at(points[-1])
        did = self.do(tr("Bus") if bus else tr("Net"), sch_ops.wire, points, self.sheet, bus=bus, free=True, connects=True)
        if did is None or bus:
            return did
        if first and last and not set(first) & set(last):
            one, two = first[0], last[0]
            self.strip.ask(
                tr("{net} and {other} are one net now. Which name stays?", net=one, other=two),
                [(one, lambda: self._one_name(two, one)), (two, lambda: self._one_name(one, two)), (tr("Both", about="both names stay"), None)],
            )
        return did

    def names_at(self, spot):
        """The names a person gave to the net at a place on this sheet ([] for none)."""
        targets = self.targets
        uids = [one.uid for kind, one in targets.ends.get(tuple(spot), ()) if kind in ("wire", "label", "junction", "sheet_pin")]
        uids += [one.uid for one in targets.through(*spot)]
        found = []
        for uid in uids:
            group = self.nets.group_of(uid, self.path)
            if group is None or group.bus:
                continue
            for other in self.nets.groups:
                if other.net == group.net and not other.bus:
                    found += [label.text for label in other.labels if label.kind != "class"]
        return list(dict.fromkeys(found))

    def _one_name(self, old, new):
        """All labels `old` of that net say `new`."""

        def rename(design):
            did = sch_ops.Did(self.sheet)
            for sheet in design.schematic.sheets.values():
                for label in sheet.labels:
                    if label.kind in ("global", "local") and label.text == old:
                        label.text = new
                        did.changed.append(label)
            return did

        return self.do(tr("Name"), rename, connects=True)

    def move_chosen(self, *_):
        keys = [key for key in self.canvas.selection if self.movable(key)]
        self.canvas.setFocus()
        return self.canvas.start(tools.MoveTool(self, keys))

    def _on_chosen(self, name, hint, work, may=None):
        """`work(uids)` on what is chosen; nothing is chosen: a tool that takes one after the other."""
        uids = self.uids()
        if uids:
            return work(uids)
        self.canvas.setFocus()
        return self.canvas.start(
            tools.PickTool(self, name, hint, lambda key, _x, _y: work([key]), may or (lambda key: isinstance(key, str) and key in self._things))
        )

    def rotate(self):
        tool = self.canvas.tool
        if getattr(tool, "_turn", None) and tool is not self.canvas.idle:  # (what hangs on the pointer)
            tool.key("Space")
            self.canvas.update()
            return True
        return self._on_chosen(
            tr("Rotate"), tr("Rotate: click what to turn"), lambda uids: self.do(tr("Rotate"), sch_ops.turn, uids, 90, self.sheet, connects=True) is not None
        )

    def mirror(self):
        tool = self.canvas.tool
        if hasattr(tool, "_flip"):
            tool.key("Y")
            self.canvas.update()
            return True
        return self._on_chosen(
            tr("Mirror"), tr("Mirror: click what to turn over"),
            lambda uids: self.do(tr("Mirror"), sch_ops.mirror, uids, "y", self.sheet, connects=True) is not None,
        )

    def delete(self):
        """What is chosen goes. A chosen text is hidden: its part keeps it."""
        uids = self.uids()
        texts = [key for key in self.canvas.selection if isinstance(key, tuple) and key[0] == "field" and key[1] not in uids]
        if not uids and not texts:
            self.canvas.setFocus()
            self.canvas.start(tools.PickTool(
                self, tr("Delete"), tr("Delete: click what goes away"), lambda key, _x, _y: self.do(tr("Delete"), sch_ops.delete, [key], self.sheet),
                lambda key: isinstance(key, str) and key in self._things,
            ))
            return True

        def away(design):
            did = sch_ops.delete(design, uids, self.sheet) if uids else sch_ops.Did(self.sheet)
            for _kind, uid, name in texts:
                found = sch_ops.find(design, uid)
                if found:
                    m.find_field(found[1], name).hidden = True
                    did.changed.append(found[1])
            return did

        self.canvas.choose([])
        return self.do(tr("Delete"), away) is not None

    def hide_field(self, uid, name):
        def hide(design):
            _file, one, _many = sch_ops.find(design, uid)
            m.find_field(one, name).hidden = True
            return sch_ops.Did(self.sheet, changed=[one])

        return self.do(tr("Hide Text"), hide)

    # -- typing
    def edit_field(self, uid, name):
        """A box at the text to type another one."""
        one = self.thing(uid)
        if one is None:
            return None
        text = m.find_field(one, name)
        symbol = isinstance(one, m.SheetSymbol)
        reference = name.lower() == "reference" and symbol
        value = netlist.reference_of(one, self.path) if reference else (text.value if text is not None else "")
        if isinstance(one, m.SheetBox) and name.lower() == "sheetname":
            value = one.name
        x, y = (text.x, text.y) if text is not None and not text.hidden else self._beside(uid)
        drawn = netlist.drawing(self.design.schematic, one) if symbol else None
        power = drawn is not None and bool(drawn.power)

        def take(words):
            words = words.strip()
            if words == value:
                return None
            if power and name.lower() == "value" and not words:
                return tr("A power symbol needs the net's name.")
            return self._refused(tr("Name") if reference else tr("Value"), sch_ops.set_field, uid, name, words)

        return self.canvas.ask(x, y, value, take, width=150, hint=known_text(name))

    def _refused(self, name, function, *args, **more):
        """do(), for a box that stays open with the reason: "" when it worked."""
        try:
            with electronics.edit(self.obj, name, SIDE) as design:
                did = function(design, *args, **more)
                self._board_follows(design, did, name)
        except (sch_ops.NotPossible, electronics.ElectronicsError) as exc:
            self._ready = None
            return str(exc)
        except Exception as exc:
            self._ready = None
            warn("%s: %s" % (name, exc))
            return tr("That did not work: nothing was changed.")
        self.refresh()
        if did.notes:
            self.tell(told(did.notes))
        return None

    def _beside(self, uid):
        box = self.box_of([uid])
        return (box[2], (box[1] + box[3]) / 2) if box else self.canvas.view.to_nm(self.canvas.width() / 2, self.canvas.height() / 2)

    def edit_name(self, key):
        """Name: of a net (this piece, this sheet, everywhere) or a part."""
        one = self.thing(key)
        if isinstance(one, m.SheetSymbol):
            return self.edit_field(key, "Reference")
        if isinstance(one, m.SheetBox):
            return self.edit_field(key, "Sheetname")
        if not isinstance(one, (m.Wire, m.Label, m.Junction, m.SheetPin, m.BusEntry)):
            return None
        group = self.nets.group_of(key, self.path)
        if group is None:
            return None
        given = [label.text for label in group.labels if label.kind != "class"]
        before = given[0] if given else ""
        if isinstance(one, m.Label):
            before = one.text
            x, y = one.x, one.y
        elif isinstance(one, m.Wire):
            x, y = self.canvas.at or one.points[0]
        else:
            x, y = one.x, one.y

        def take(words):
            words = words.strip()
            if words == before:
                return None
            scope = "all" if isinstance(one, m.Label) and one.kind != "global" else _keep["scope"]
            return self._refused(tr("Name"), sch_ops.name_net, key, words, scope, self.path)

        return self.canvas.ask(x, y, before, take, width=170, hint=tr("Net name"))

    def edit_text(self, one):
        def take(words):
            def change(design):
                _file, text, _many = sch_ops.find(design, one.uid)
                text.text = words.replace("\\n", "\n")
                return sch_ops.Did(self.sheet, changed=[text])

            return None if words == one.text else tr("A text needs at least one character.") if not words.strip() else self._refused(tr("Text"), change)

        return self.canvas.ask(*one.points[0], one.text.replace("\n", "\\n"), take, width=240, hint=tr("Text; \\n begins a new line"))

    def value_it(self):
        """Value (V): of the chosen part, or one after the other."""
        parts = [uid for uid in self.uids(True) if isinstance(self.thing(uid), m.SheetSymbol)]
        if len(parts) == 1:
            return self.edit_field(parts[0], "Value")
        if parts:
            self.show_panel(self.inspector)
            self.inspector.look("Value")
            return self.inspector
        self.canvas.setFocus()
        return self.canvas.start(tools.PickTool(
            self, tr("Value"), tr("Value: click a part"), lambda key, _x, _y: self.edit_field(key, "Value"),
            lambda key: isinstance(self.thing(key), m.SheetSymbol),
        ))

    def name_it(self):
        """Name (N): of the chosen net or part, or one after the other."""
        named = [uid for uid in self.uids(True) if not isinstance(self.thing(uid), (m.Graphic, m.NoConnect))]
        if len(named) == 1:
            return self.edit_name(named[0])
        self.canvas.setFocus()
        return self.canvas.start(tools.PickTool(
            self, tr("Name"), tr("Name: click a net or a part"), lambda key, _x, _y: self.edit_name(key),
            lambda key: isinstance(self.thing(key), (m.Wire, m.Label, m.Junction, m.SheetPin, m.SheetSymbol, m.SheetBox)),
        ))

    def class_of(self, uid):
        """The net class of a net: as a flag says, else as the rules say, else the first one."""
        rules, name = self.design.rules, self.net_name(uid)
        return (self.nets.classes.get(name) or rules.assignments.get(name) or [rules.classes[0].name])[0]

    def net_class(self):
        """Class: the net class of the chosen net, or of one after the other."""
        def may(key):
            return isinstance(self.thing(key), (m.Wire, m.Label, m.Junction, m.SheetPin)) and bool(self.net_name(key))

        named = [uid for uid in self.uids() if may(uid)]
        if len({self.net_name(uid) for uid in named}) == 1:
            return self.ask_class(named[0])
        self.canvas.setFocus()
        return self.canvas.start(tools.PickTool(self, tr("Class", about="net class"), tr("Class: click a net"), lambda key, x, y: self.ask_class(key, x, y), may))

    def class_entries(self, uid, spot=None):
        """The menu's lines: every class, the net's own one ticked, and New Class."""
        now = self.class_of(uid)
        put = lambda name: self.do(tr("Net Class"), sch_ops.net_class, uid, name, self.path, spot, connects=True)  # noqa: E731
        entries = [(one.name, lambda name=one.name: put(name), True, one.name == now) for one in self.design.rules.classes]

        def new():
            x, y = spot or self.box_of([uid])[:2]
            self.canvas.ask(x, y, "", lambda typed: self._refused(tr("Net Class"), sch_ops.net_class, uid, typed, self.path, spot), hint=tr("name of the class"))

        return entries + [None, (tr("New Class..."), new)]

    def ask_class(self, uid, x=None, y=None):
        """The classes as a menu at the pointer."""
        from .electronics_canvas import fill_menu

        spot = None
        one = self.thing(uid)
        if x is not None and isinstance(one, m.Wire):
            spot = min(one.points, key=lambda p: abs(p[0] - x) + abs(p[1] - y))
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("Fission180ElecClassMenu")
        menu.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        fill_menu(menu, [(tr("Net {net}", net=self.net_name(uid).strip("/")), None, False), None] + self.class_entries(uid, spot))
        at = self.canvas.view.to_px(*(spot or (x, y) if x is not None else self.box_of([uid])[:2]))
        menu.popup(self.canvas.mapToGlobal(QtCore.QPoint(round(at[0]), round(at[1]))))
        return True

    # -- a script
    def run_script(self, path=None):
        """Run Script: a JSON file with a list of operations (ecad/script_sch.py: the ones the AI tools work with) in one undo step, all of
        them or none."""
        if path is None:
            path, _kind = QtWidgets.QFileDialog.getOpenFileName(self, tr("Run Script"), "", tr("Schematic operations (*.json)"))
            if not path:
                return False
        from .ecad import script_sch

        try:
            with open(path, encoding="utf-8") as handle:
                ops = json.load(handle)
            if isinstance(ops, dict):
                ops = ops.get("ops") or ops.get("operations")
            if not isinstance(ops, list) or not all(isinstance(one, dict) for one in ops):
                raise ValueError(tr('it is no list of operations such as [{"do": "place", "part": "Resistor 0805"}]'))
        except (OSError, ValueError) as exc:
            self.tell(tr("The script cannot be read: {error}", error=str(exc)))
            return False
        self.strip.hide()
        try:
            with electronics.edit(self.obj, tr("Run Script")) as design:
                done = script_sch.run(design, ops)
        except script_sch.Refused as exc:
            self.refresh()
            at = getattr(exc, "at", None)
            why = str(exc).rstrip(".")
            self.tell(tr("Operation {number}: {error}. Nothing was changed.", number=at + 1, error=why) if isinstance(at, int)
                      else tr("{error}. Nothing was changed.", error=why))
            return False
        except Exception as exc:
            warn("Run Script: %s" % exc)
            self.refresh()
            self.tell(tr("The script did not work: nothing was changed."))
            return False
        self.refresh()
        placed = len(done.report().get("placed", {}))
        self.tell(Fact(
            tr("Script done: {operations}, {parts}.", operations=trn("{n} operation", "{n} operations", len(ops)), parts=trn("{n} part placed", "{n} parts placed", placed))
            if placed else trn("Script done: {n} operation.", "Script done: {n} operations.", len(ops))))
        return True

    # -- the wires in order, and what shows
    def optimize(self):
        """Optimize: needless corners go, pieces in one line become one wire, dots stand where three ends meet. No net changes."""
        def work(design):
            before = netlist.build(design.schematic).pads
            did = sch_ops.tidy(design, self.sheet)
            if netlist.build(design.schematic).pads != before:
                raise sch_ops.NotPossible(tr("Some wires only lie on a pin without being joined to it: putting them in order would join them. Move them first."))
            return did

        did = self.do(tr("Optimize"), work)
        if did is not None:
            count = len(did.added) + len(did.removed) + len(did.changed)
            self.tell(Fact(tr("The wires of this sheet are in order: {count} changed.", count=count) if count else tr("The wires of this sheet are in order already.")))
        return did is not None

    LAYERS = (
        (tr("Symbols", about="a part's sign in the schematic"), ("symbols", "fill", "pins")), (tr("Names, Values and Labels"), ("texts",)), (tr("Nets"), ("wires", "joints")), (tr("Sheets"), ("boxes",)),
        (tr("Lines and Texts"), ("notes",)), (tr("Frame"), ("frame",)), (tr("Errors and Open Ends"), ("marks",)), (tr("Voltages"), ("values",)),
    )

    def show_layers(self, name, on):
        """One of LAYERS shows or not: in this window only, nothing of the design changes."""
        for one in dict(self.LAYERS)[name]:
            (self.hidden.discard if on else self.hidden.add)(one)
        self._veil(self.canvas.scene)
        self.canvas.changed()

    def _veil(self, scene):
        for one in scene.layers:
            scene.show_layer(one.name, one.name not in self.hidden)

    def layer_entries(self):
        return [
            (name, lambda name=name, on=layers[0] in self.hidden: self.show_layers(name, on), True, layers[0] not in self.hidden)
            for name, layers in self.LAYERS
        ] + [None, (tr("Show All"), lambda: [self.show_layers(name, True) for name, _layers in self.LAYERS], True if self.hidden else tr("Nothing is hidden."))]

    def display_layers(self):
        """Display Layers: a menu with a tick for each kind of thing."""
        from .electronics_canvas import fill_menu

        menu = QtWidgets.QMenu(self)
        menu.setObjectName("Fission180ElecLayersMenu")
        menu.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        fill_menu(menu, self.layer_entries())
        menu.popup(self.canvas.mapToGlobal(QtCore.QPoint(12, 12)))
        return True

    # -- labels and marks
    def start_label(self, x=None, y=None, kind="global", text="", shape="passive"):
        """Label: a click on a net shows its name there; a net without one is given one first."""
        state = {"angle": 0, "kind": kind}

        def turn():
            state["angle"] = (state["angle"] + 90) % 360

        def put(spot, _kind, _x, _y):
            names = self.names_at(spot)
            words = text or (names[0] if names else "")
            angle = state["angle"]
            if words:
                self.do(tr("Label"), sch_ops.label, words, *spot, self.sheet, state["kind"], angle, shape, connects=True)
                return

            def take(typed):
                if not typed.strip():
                    return tr("A net name needs at least one character.")
                why = self._refused(tr("Label"), sch_ops.label, typed, *spot, self.sheet, state["kind"], angle, shape)
                return why

            self.canvas.ask(*spot, "", take, width=170, hint=tr("Net name"))

        def items(spot):
            names = self.names_at(spot)
            words = text or (names[0] if names else "NAME")
            one = m.Label(state["kind"], words, *spot, state["angle"], shape)
            return sch_draw.Sheet(self.design, self.sheet, self.path).of(one)

        self.canvas.setFocus()
        tool = tools.PointTool(self, tr("Label"), tr("Click a net to show its name there; right click or R turns the label"), put, items, turn=turn)
        tool.state = state
        self.canvas.start(tool)
        if x is not None:
            tool.press(x, y)
        return tool

    def junction(self):
        self.canvas.setFocus()
        return self.canvas.start(tools.PointTool(
            self, tr("Junction"), tr("Click where two nets cross: they become one net"),
            lambda spot, _k, _x, _y: self.do(tr("Junction"), sch_ops.junction, *spot, self.sheet, connects=True),
        ))

    def no_connect(self):
        self.canvas.setFocus()

        def put(spot, kind, _x, _y):
            if kind != "pin" and not any((one.x, one.y) == spot for one in sch_ops.sheet_of(self.design, self.sheet).no_connects):
                self.tell(tr("No Connect goes on a pin: it says that the pin stays open on purpose."))
                return
            self.do(tr("No Connect"), sch_ops.no_connect, *spot, self.sheet, connects=True)

        return self.canvas.start(tools.PointTool(
            self, tr("No Connect"), tr("Click the pins that stay open on purpose; once more takes the mark away"), put,
            lambda spot: sch_draw.Sheet(self.design, self.sheet, self.path).of(m.NoConnect(*spot)),
        ))

    # -- drawing
    def shape(self, kind):
        """Line, Rectangle, Circle, Arc...: decoration that connects nothing."""
        names = {"line": tr("Line"), "poly": tr("Polygon Shape"), "rect": tr("Rectangle"), "circle": tr("Circle"), "arc": tr("Arc")}

        def make(points):
            if kind == "arc":
                points = [points[0], points[2], points[1]]
            drawn = "polyline" if kind == "line" else kind
            self.do(names[kind], add_graphic, m.Graphic(kind=drawn, points=points, uid=m.new_uid()), self.sheet)

        self.canvas.setFocus()
        return self.canvas.start(tools.ShapeTool(self, kind, names[kind], make))

    def write(self):
        self.canvas.setFocus()

        def put(spot, _kind, _x, _y):
            def take(words):
                if not words.strip():
                    return tr("A text needs at least one character.")
                one = m.Graphic(kind="text", points=[spot], text=words.replace("\\n", "\n"), style=m.TextStyle(justify="left"), uid=m.new_uid())
                return self._refused(tr("Text"), add_graphic, one, self.sheet)

            self.canvas.ask(*spot, "", take, width=240, hint=tr("Text; \\n begins a new line"))

        return self.canvas.start(tools.PointTool(self, tr("Text"), tr("Click where the text goes"), put, wires=False))

    # -- the rest of the ribbon
    def module(self):
        """Module: a box on this sheet with a page of its own behind it."""

        def make(points):
            (x1, y1), (x2, y2) = points
            x, y, w, h = min(x1, x2), min(y1, y2), max(abs(x2 - x1), 10_160_000), max(abs(y2 - y1), 7_620_000)
            here = {box.name.lower() for box in sch_ops.sheet_of(self.design, self.sheet).sheets}
            name = next(n for n in ("Module %d" % k for k in range(1, 9999)) if n.lower() not in here)  # no-tr (stored in the design)
            did = self.do(tr("Module"), sch_ops.add_sheet, name, x, y, w, h, sheet=self.sheet, connects=True)
            if did is not None:
                self.canvas.stop()
                self.canvas.choose([did.thing.uid])
                self.edit_field(did.thing.uid, "Sheetname")

        self.canvas.setFocus()
        return self.canvas.start(tools.ShapeTool(self, "rect", tr("Module"), make, tr("Click two opposite corners of the module's box; a double click on it opens its page")))

    def port(self):
        """Port: a net of this page gets a pin on the box above."""
        if self._above() is None:
            self.tell(tr("A port leads out of a module: open a module or another sheet first. On this page nets join by their names."))
            return None
        state = {"angle": 0}

        def put(spot, _kind, _x, _y):
            def take(text):
                def work(design):
                    did = sch_ops.label(design, text, *spot, self.sheet, "sheet", state["angle"], "bidirectional")
                    for sheet in list(design.schematic.sheets.values()):
                        for box in sheet.sheets:
                            if box.file == self.sheet and all(pin.text != text.strip() for pin in box.pins):
                                sch_ops.add_sheet_pin(design, box.uid, text.strip(), "bidirectional")
                    return did

                return self._refused(tr("Port"), work)

            names = self.names_at(spot)
            self.canvas.ask(*spot, names[0] if names else "", take, width=170, hint=tr("Port name"))

        self.canvas.setFocus()
        return self.canvas.start(tools.PointTool(
            self, tr("Port"), tr("Click a net: it gets a pin on this module's box; right click or R turns the port"), put,
            lambda spot: sch_draw.Sheet(self.design, self.sheet, self.path).of(m.Label("sheet", "PORT", *spot, state["angle"], "bidirectional")),
            turn=lambda: state.update(angle=(state["angle"] + 90) % 360),
        ))

    def _is_part(self, key):
        one = self.thing(key)
        drawn = netlist.drawing(self.design.schematic, one) if isinstance(one, m.SheetSymbol) else None
        return isinstance(one, m.SheetSymbol) and not (drawn is not None and drawn.power)

    def attribute(self):
        """Attribute: the table of the chosen parts."""

        def work(uids):
            self.canvas.choose([uid for uid in uids if self._is_part(uid)])
            self.show_panel(self.inspector)
            self.inspector.look("Attributes")

        return self._on_chosen(tr("Attribute"), tr("Attribute: click a part"), work, self._is_part)

    def replace(self):
        """Replace: another part from the library in the place of the chosen ones."""

        def work(uids):
            uids = [uid for uid in uids if self._is_part(uid)]
            if not uids:
                self.tell(tr("Replace works on parts: choose one first."))
                return
            self.canvas.stop()
            self.canvas.choose(uids)
            self.place_panel.replace(uids)
            self.show_panel(self.place_panel)
            self.place_panel.look()

        return self._on_chosen(tr("Replace"), tr("Replace: click a part"), work, self._is_part)

    def replace_with(self, uids, what):
        def work(design):
            did, done = sch_ops.Did(self.sheet), set()
            for uid in uids:
                if uid in done:
                    continue
                more = sch_ops.replace_part(design, uid, what)
                done.update(one.uid for one in more.changed)
                tools._join(did, more)
            return did

        return self.do(tr("Replace"), work, connects=True)

    def gate_swap(self):
        """Gate Swap: two equal units change places."""
        state = {}

        def take(key, _x, _y):
            first = state.pop("first", None)
            one = self.thing(key)
            if first is None or self.thing(first) is None:
                state["first"] = key
                self.canvas.choose([key])
                self.tell(Fact(tr("Click the unit it changes places with.")))
                return
            other = self.thing(first)
            self.canvas.choose([])
            if other is one:
                return
            if netlist.reference_of(one, self.path) != netlist.reference_of(other, self.path):
                self.tell(tr("Gate Swap works between two units of one part."))
                return
            self.do(tr("Gate Swap"), sch_ops.swap_unit, first, netlist.unit_of(one, self.path), self.path, connects=True)

        def may(key):
            one = self.thing(key)
            drawn = netlist.drawing(self.design.schematic, one) if isinstance(one, m.SheetSymbol) else None
            return drawn is not None and drawn.units > 1

        self.canvas.choose([])
        self.canvas.setFocus()
        return self.canvas.start(tools.PickTool(self, tr("Gate Swap"), tr("Click two units of the same part: they change places"), take, may))

    def pin_swap(self):
        """Pin Swap: two pins of one part that do the same change places, and their nets with them."""
        state = {}

        def take(spot, kind, _x, _y):
            found = [(one, pin.number) for one in sch_ops.sheet_of(self.design, self.sheet).symbols for pin, x, y in sch_ops.pin_places(self.design, one) if (x, y) == spot]
            if not found:
                self.tell(tr("Click the end of a pin."))
                return
            first = state.pop("first", None)
            if first is None or self.thing(first[0]) is None:
                state["first"] = found[0][0].uid, found[0][1], spot
                self.tell(Fact(tr("Click the pin it changes places with.")))
                return
            same = next((number for one, number in found if one.uid == first[0]), None)
            if same is None:
                self.tell(tr("Pin Swap works between two pins of one part."))
                return
            if same != first[1]:
                self.do(tr("Pin Swap"), sch_ops.swap_pins, first[0], first[1], same, self.path, connects=True)

        def items(_spot):
            first = state.get("first")
            return [Item(None, "marks", [("disc", *first[2], tools.G // 3, "select")])] if first else []

        self.canvas.choose([])
        self.canvas.setFocus()
        return self.canvas.start(tools.PointTool(self, tr("Pin Swap"), tr("Click two pins of the same part: they change places, and so do their nets"), take, items))

    def start_split(self):
        """Split: a wire gets a corner."""
        self.canvas.choose([])
        self.canvas.setFocus()
        return self.canvas.start(tools.SplitTool(self))

    def split_wire(self, uid, at, side, free):
        return self.do(tr("Split"), sch_ops.split, uid, *at, self.sheet, side, free) is not None

    def miter(self):
        """Miter: a click cuts a corner off; a click on such a piece makes the corner again."""
        def take(spot, _kind, x, y):
            for key in self.canvas.pick(x, y):
                one = self.thing(key)
                if isinstance(one, m.Wire) and not sch_ops._flat(one):
                    self.do(tr("Miter"), sch_ops.sharpen, key)
                    return
            self.do(tr("Miter"), sch_ops.miter, *spot, sheet=self.sheet)

        self.canvas.choose([])
        self.canvas.setFocus()
        return self.canvas.start(tools.PointTool(self, tr("Miter"), tr("Click a corner of a wire: it is cut off; click the slanted piece to get the corner back"), take))

    def align(self):
        """Align: a small menu for what is chosen."""
        uids = [uid for uid in self.uids() if isinstance(self.thing(uid), (m.SheetSymbol, m.SheetBox, m.Label, m.Graphic))]
        ready = True if len(uids) > 1 else tr("Choose two or more parts first")
        menu = QtWidgets.QMenu(self)
        from .electronics_canvas import fill_menu

        sides = [
            (tr("Left"), "left"), (tr("Middle"), "middle"), (tr("Right"), "right"), None, (tr("Top"), "top"), (tr("Centre"), "centre"), (tr("Bottom"), "bottom"),
        ]
        entries = [None if one is None else (one[0], lambda side=one[1]: self.align_to(uids, side), ready) for one in sides]
        entries += [None, (tr("To the Grid"), lambda: self.to_grid(self.uids()), True if self.uids() else tr("Choose something first"))]
        fill_menu(menu, entries)
        spot = pointer.global_pos()
        vr = sys.modules.get("fission180.vr_view")
        if vr is not None and vr.running() and not pointer.in_event():  # (chosen on VR's palette: the mouse is anywhere)
            spot = self.canvas.mapToGlobal(self.canvas.rect().center())
        menu.popup(spot)
        return menu

    def align_to(self, uids, side):
        step = self.canvas.grid.fine

        def work(design):
            did = sch_ops.Did(self.sheet)
            spots = {}
            for uid in uids:
                one = sch_ops.find(design, uid)[1]
                if isinstance(one, m.SheetSymbol):  # (by its place: so parts of one kind come to lie in line exactly)
                    pins = [(x, y) for _p, x, y in sch_ops.pin_places(design, one)] or [(one.x, one.y)]
                    box = (min(p[0] for p in pins), min(p[1] for p in pins), max(p[0] for p in pins), max(p[1] for p in pins))
                else:
                    box = sch_ops.bounds_of(design, one)
                spots[uid] = {"left": box[0], "right": box[2], "middle": (box[0] + box[2]) / 2, "top": box[1], "bottom": box[3], "centre": (box[1] + box[3]) / 2}[side]
            many = list(spots.values())
            goal = min(many) if side in ("left", "top") else max(many) if side in ("right", "bottom") else spots[uids[0]]
            for uid in uids:
                by = round((goal - spots[uid]) / step) * step
                if by:
                    dx, dy = (by, 0) if side in ("left", "middle", "right") else (0, by)
                    tools._join(did, sch_ops.move(design, [uid], dx, dy, self.sheet))
            return did

        return self.do(tr("Align"), work, connects=True)

    def to_grid(self, uids):
        step = self.canvas.grid.step

        def work(design):
            did = sch_ops.Did(self.sheet)
            for uid in uids:
                found = sch_ops.find(design, uid)
                spots = sch_ops._anchors(design, found[1]) if found else []
                if spots:
                    x, y = spots[0]
                    dx, dy = round(x / step) * step - x, round(y / step) * step - y
                    if dx or dy:
                        tools._join(did, sch_ops.move(design, [uid], dx, dy, self.sheet))
            if not did.changed:
                did.notes.append(tr("Everything lies on the grid already."))
            return did

        return self.do(tr("Align"), work, connects=True)

    def net_breakout(self):
        def work(uids):
            for uid in uids:
                if self._is_part(uid):
                    self.do(tr("Net Breakout"), sch_ops.net_breakout, uid, self.sheet, connects=True)

        return self._on_chosen(tr("Net Breakout"), tr("Net Breakout: click a part; its open pins get short nets with names"), work, self._is_part)

    def bus_breakout(self):
        self.canvas.setFocus()
        return self.canvas.start(tools.PickTool(
            self, tr("Bus Breakout"), tr("Bus Breakout: click a bus where its first net comes out"),
            lambda key, x, y: self.do(tr("Bus Breakout"), sch_ops.bus_breakout, key, *self.canvas.grid.put(x, y), self.path, connects=True),
            lambda key: isinstance(self.thing(key), m.Wire) and self.thing(key).bus,
        ))

    def info(self):
        self.show_panel(self.inspector)

    def select(self):
        self.canvas.stop()
        self.canvas.setFocus()

    def grid_settings(self):
        self._grid_entries()
        self.grid_menu.popup(mirror.below(self.grid_button, self.grid_menu, -self.grid_menu.sizeHint().height()))

    # -- simulating (electronics_sim_ui.py)
    def simulation(self):
        """The Simulate panel, made when it is first wanted."""
        if self.sim is None:
            from .electronics_sim_ui import SimPanel

            self.sim = self.add_panel(tr("Simulate"), SimPanel(self))
        return self.sim

    def results(self):
        """The place of the results, under the sheet."""
        if self._results is None:
            from .electronics_sim_ui import ResultPane

            over = self.layout()
            at = over.indexOf(self.split)
            over.removeWidget(self.split)
            self.stack = QtWidgets.QSplitter(QtCore.Qt.Vertical)
            self.stack.setChildrenCollapsible(False)
            self._results = ResultPane(self.simulation())
            self.stack.addWidget(self.split)
            self.stack.addWidget(self._results)
            self.stack.setStretchFactor(0, 1)
            self.stack.setStretchFactor(1, 0)
            high = max(self.height(), 500)
            self.stack.setSizes([high - 260, 260])
            over.insertWidget(at, self.stack, 1)
        return self._results

    def sheet_things(self):
        return sch_ops.sheet_of(self.design, self.sheet)

    def show_net_values(self, values, draw=True):
        """{net: "5 V"} as tags at the nets; {}: none."""
        self.net_values = dict(values)
        if draw:
            scene = self.canvas.scene
            scene.replace({key for key in scene.keys if isinstance(key, tuple) and key[0] == "value"}, self._value_items())
            self.canvas.changed()

    def _value_items(self):
        if not self.net_values:
            return []
        from .electronics_sim_ui import value_items

        return value_items(self, self.net_values)

    def probe_tool(self, phase=False):
        panel = self.simulation()

        def take(key, _x, _y):
            one = self.thing(key)
            if isinstance(one, m.SheetSymbol):
                if phase:
                    self.tell(tr("Phase Probe reads nets: click a wire."))
                    return
                name = "I(%s)" % netlist.reference_of(one, self.path)
            else:
                net = self.net_name(key)
                if not net:
                    return
                name = "V(%s)" % net.strip("/")
                if phase:
                    name = "P(%s)" % name
            panel.probe(name)
            have = panel.result is not None and panel.result.axis
            if have and name not in panel.result.values and name[2:-1] not in panel.result.values:
                self.tell(tr("{name} is not in this result: simulate again.", name=name))
            else:
                self.tell(Fact(tr("{name} shows with the curves.", name=name)))

        def may(key):
            return self._is_part(key) or isinstance(self.thing(key), (m.Wire, m.Label, m.Junction, m.SheetPin))

        self.canvas.setFocus()
        name = tr("Phase Probe") if phase else tr("Voltage Probe")
        words = tr("Click nets whose phase you want to see") if phase else tr("Click nets for their voltage, parts for their current")
        return self.canvas.start(tools.PickTool(self, name, words, take, may))

    def source_tool(self):
        panel = self.simulation()

        def take(key, _x, _y):
            net = self.net_name(key)
            if net:
                panel.supply_at(net)

        self.canvas.setFocus()
        return self.canvas.start(tools.PickTool(
            self, tr("Source Setup"), tr("Click the net that is supplied"), take,
            lambda key: isinstance(self.thing(key), (m.Wire, m.Label, m.Junction, m.SheetPin)),
        ))

    def model_tool(self):
        def work(uids):
            panel = self.simulation()
            self.show_panel(panel)
            panel.add_model(uids[0])

        return self._on_chosen(tr("Add Model"), tr("Add Model: click a part"), work, self._is_part)

    # -- the clipboard
    def copy(self):
        uids = self.uids()
        if not uids:
            return False
        clip = sch_ops.copy(self.design, uids, self.sheet)
        data = QtCore.QMimeData()
        text = json.dumps(clip, ensure_ascii=False)
        data.setData(MIME, text.encode("utf-8"))
        data.setText(", ".join(self.words_of(uid) for uid in uids[:40] if self.words_of(uid)))
        QtWidgets.QApplication.clipboard().setMimeData(data)
        return True

    def words_of(self, uid):
        """What a person calls a thing."""
        one = self.thing(uid)
        if isinstance(one, m.SheetSymbol):
            return ("%s %s" % (netlist.reference_of(one, self.path), m.field_value(one, "Value"))).strip()
        if isinstance(one, m.Label):
            return one.text
        if isinstance(one, m.SheetBox):
            return one.name
        if isinstance(one, m.Graphic):
            return one.text if one.kind in ("text", "textbox") else ""
        return ""

    @staticmethod
    def clip():
        data = QtWidgets.QApplication.clipboard().mimeData()
        if data is None or not data.hasFormat(MIME):
            return None
        try:
            return json.loads(bytes(data.data(MIME)).decode("utf-8"))
        except ValueError:
            return None

    def paste(self):
        clip = self.clip()
        if clip is None:
            self.tell(tr("Nothing from a schematic was copied."))
            return False
        try:
            tool = tools.PasteTool(self, clip)
        except sch_ops.NotPossible as exc:
            self.tell(str(exc))
            return False
        self.canvas.setFocus()
        self.canvas.start(tool)
        return True

    # -- units and numbers
    def free_units(self, reference):
        """The units of a part that are not on any sheet yet."""
        placed = sch_ops.symbol_called(self.design, reference)
        drawn = netlist.drawing(self.design.schematic, placed[0][2]) if placed else None
        if drawn is None:
            return []
        there = {netlist.unit_of(one, path) for _file, path, one in placed}
        return [n for n in range(1, drawn.units + 1) if n not in there]

    def renumber(self, again=True, order="x"):
        """Renumber Designators."""

        def work(design):
            done = annotate.annotate(design, again=again, order=order)
            did = sch_ops.Did(self.sheet)
            did.changed = [one.symbol for one in done if hasattr(one, "symbol")]
            did.notes = [trn("{n} part got a new number.", "{n} parts got a new number.", len(done)) if done else tr("Every part has its number already.")]
            return did

        return self.do(tr("Renumber Designators"), work, connects=True)

    # -- sheets ----------------------------------------------------------------------------------------------
    def show_sheet(self, file, path=None, fit=True):
        """Another sheet; each keeps its own part of the picture."""
        uses = netlist.uses(self.design.schematic)
        use = next((one for one in uses if one.file == file and path in (None, one.path)), None)
        if use is None or (use.file == self.sheet and use.path == self.path):
            return
        self.canvas.stop()
        self.canvas.choose([])
        self._views[self.path] = self.canvas.view
        self.sheet, self.path = use.file, use.path
        self._hint("")  # (it spoke of the other sheet)
        self.refresh()
        if self.path in self._views:
            self.canvas.set_view(self._views[self.path])
        elif fit:
            self.canvas.fit_first()

    def _above(self):
        use = next((one for one in netlist.uses(self.design.schematic) if one.path == self.path), None)
        return use.parent if use is not None else None

    def enter(self, box):
        self.show_sheet(box.file, self.path + "/" + box.uid)

    def new_sheet(self, name=None):
        """New Sheet: a page of its own; its box goes to a free place on the first page."""
        design = self.design
        taken = {box.name.lower() for sheet in design.schematic.sheets.values() for box in sheet.sheets}
        name = name or next(n for n in ("Sheet %d" % k for k in range(2, 9999)) if n.lower() not in taken)  # no-tr (stored in the design)
        x, y = free_place(design, 25_400_000, 15_240_000)
        did = self.do(tr("New Sheet"), sch_ops.add_sheet, name, x, y, 25_400_000, 15_240_000, connects=True)
        if did is not None:
            box = did.thing
            self.show_sheet(box.file, "/%s/%s" % (self.design.schematic.top.uid, box.uid))
        return did

    def rename_sheet(self, path, name):
        use = next((one for one in netlist.uses(self.design.schematic) if one.path == path), None)
        if use is None:
            return tr("It is not there any more.")
        if use.box is None:

            def change(design):
                design.schematic.top.title.title = name
                return sch_ops.Did(design.schematic.root, changed=[design.schematic.top])

            return self._refused(tr("Rename Sheet"), change)
        return self._refused(tr("Rename Sheet"), sch_ops.rename_sheet, use.box.uid, name)

    def delete_sheet(self, path):
        use = next((one for one in netlist.uses(self.design.schematic) if one.path == path), None)
        if use is None or use.box is None:
            self.tell(tr("The first sheet cannot be deleted."))
            return None
        parent = use.parent
        if self.path.startswith(path):
            self.show_sheet(parent.file, parent.path)
        parts = len(use.sheet.symbols)
        did = self.do(tr("Delete Sheet"), sch_ops.delete, [use.box.uid], parent.file)
        if did is not None:
            self.tell(Fact(trn(
                "The sheet {sheet} is gone with {n} part. Undo brings it back.", "The sheet {sheet} is gone with {n} parts. Undo brings it back.", parts, sheet=use.box.name)
                if parts else tr("The sheet {sheet} is gone. Undo brings it back.", sheet=use.box.name)))
        return did

    def update_sheet_pins(self, uid):
        """The box gets a pin for every sheet label on its page."""

        def work(design):
            _file, box, _many = sch_ops.find(design, uid)
            page = design.schematic.sheets.get(box.file)
            did = sch_ops.Did(self.sheet)
            have = {pin.text for pin in box.pins}
            for label in page.labels if page is not None else ():
                if label.kind == "sheet" and label.text not in have:
                    have.add(label.text)
                    side = "right" if label.shape == "output" else "left"
                    did.added += sch_ops.add_sheet_pin(design, uid, label.text, label.shape, side).added
            names = {label.text for label in page.labels if label.kind == "sheet"} if page is not None else set()
            lost = [pin.text for pin in box.pins if pin.text not in names]
            did.notes = [trn("{n} pin added.", "{n} pins added.", len(did.added)) if did.added else tr("Every label has its pin already.")]
            if lost:
                did.notes.append(tr("Without a label on the page: {pins}.", pins=", ".join(lost[:8])))
            return did

        return self.do(tr("Update Sheet Pins"), work, connects=True)

    # -- the rule check --------------------------------------------------------------------------------------
    @staticmethod
    def _erc():
        try:
            from .ecad import erc

            return erc
        except ImportError:
            return None

    def check(self, show=True):
        """ERC: runs at once and lists what it found."""
        erc = self._erc()
        if erc is None:
            self.tell(tr("The rule check is not in this copy of Fission 180."))
            return []
        self.findings = self._found(erc)
        self.refresh()
        self.errors.refresh()
        if show:
            self.show_panel(self.errors)
            accepted = set(self.design.rules.exclusions)
            open_ = [one for one in self.findings if one.key() not in accepted and one.severity != "ignore"]
            self.tell(Fact(tr("ERC: nothing found.")) if not open_ else tr("ERC: {count} to look at.", count=len(open_)))
        return self.findings

    def _found(self, erc):
        """All findings, the accepted ones with them; what could not be checked goes into `erc_notes`."""
        began = time.monotonic()
        found = erc.check(self.design)
        self.checked = True
        self.erc_seconds, self.erc_notes = time.monotonic() - began, list(getattr(found, "notes", ()))
        return list(found) + [one for one in getattr(found, "accepted", ()) if one not in found]

    def _live_check(self):
        """The marks follow the drawing, while the check has been asked for once and is quick: a slow one waits for Run ERC."""
        if self.closed or not self.errors.live or self._erc() is None or not self.alive():
            return
        if self.erc_seconds > SLOW:
            self.errors.old()
            return
        try:
            found = self._found(self._erc())
            if [one.key() for one in found] != [one.key() for one in self.findings] or [one.place for one in found] != [one.place for one in self.findings]:
                self.findings = found
                items = sch_draw.finding_items(found, set(self.design.rules.exclusions), self.path)
                scene = self.canvas.scene
                scene.replace({key for key in scene.keys if isinstance(key, tuple) and key[0] == "finding"}, items)
                self.canvas.changed()
                self.errors.refresh()
        except Exception as exc:
            warn("live ERC: %s" % exc)

    def accept(self, keys, yes=True):
        """Approve (or Disapprove) findings: kept in the design."""

        def work(design):
            have = design.rules.exclusions
            design.rules.exclusions = [k for k in have if k not in keys] + (list(keys) if yes else [])
            return sch_ops.Did(self.sheet)

        did = self.do(tr("Approve") if yes else tr("Disapprove"), work)
        self.errors.refresh()
        return did

    def fix_of(self, one):
        """(words, what it does) where one click can put a finding right, else None."""
        if one is None or not one.place:
            return None
        file = next((use.file for use in self.nets.uses if one.sheet in (use.path, use.name)), None)
        if file is None:
            return None
        if one.rule == "power_pin_not_driven":
            return tr("Add Power Flag"), lambda: self._fix(tr("Power Flag"), sch_ops.power_flag, one, file)
        if one.rule == "pin_not_connected" and any(kind == "pin" for kind, _o in sch_ops.attached(self.design, file).get(tuple(one.place), ())):
            return tr("Mark as Unused"), lambda: self._fix(tr("No Connect"), sch_ops.no_connect, one, file)
        return None

    def _fix(self, name, function, one, file):
        did = self.do(name, function, one.place[0], one.place[1], file, connects=True)
        self.check(show=False)
        if did is not None:
            words = tjoin(" ", [
                tr("A power flag was placed.") if function is sch_ops.power_flag else tr("The cross for an unused pin was placed."),
                tr("{count} left to look at.", count=len(self.findings)) if self.findings else tr("The rules are followed now."),
            ])
            self.tell(words if self.findings else Fact(words))
        return did

    def show_errors(self):
        self.show_panel(self.errors)
        if not self.findings:
            self.check(show=False)
        self.errors.refresh()

    def show_find(self):
        self.show_panel(self.finder)
        self.finder.look()

    # -- as a tab --------------------------------------------------------------------------------------------
    def front(self, yes):
        """The tab came to the front, or went behind."""
        if yes and self.alive():
            self.unit = design_unit(self.obj.Document)
            self.refresh()

    def closing(self):
        if self.closed:
            return
        self.closed = True
        electronics.unwatch(self._told)
        electronics_probe.deaf(self._probed)
        self._late.stop()
        self._check_late.stop()
        self.place_panel.closing()
        self.canvas.stop()
        if self.sim is not None:
            self.sim.closing()


def _counts(did):
    """The step touched something the board knows of."""
    things = getattr(did, "added", []) + getattr(did, "changed", []) + getattr(did, "removed", [])
    return any(not isinstance(one, (m.Graphic, m.Sheet)) for one in things)


def add_graphic(design, one, sheet=None):
    did = sch_ops.Did(sheet or design.schematic.root)
    sch_ops.sheet_of(design, sheet).graphics.append(one)
    did.added.append(one)
    return did


def free_place(design, width, height, sheet=None):
    """A free place for a box of that size on a sheet, from the right edge of the paper."""
    here = sch_ops.sheet_of(design, sheet)
    wide, high = sch_draw.paper_size(here.paper)
    step, edge = 2_540_000, 15_240_000
    boxes = list(sch_ops.bounds(design, sheet).values())
    x = (wide - edge - width) // step * step
    while x > edge:
        y = edge // step * step
        while y + height < high - edge:
            if not any(x - step < b[2] and b[0] < x + width + step and y - 2 * step < b[3] and b[1] < y + height + 2 * step for b in boxes):
                return x, y
            y += step
        x -= 2 * step
    return edge, high + edge


# ------------------------------------------------------------------------------------------------- the commands
class _Command(electronics_ui.Command):
    """A command of the SCHEMATIC tab: `method` of the page in front."""

    needs = KIND
    method = ""
    args = ()

    def run(self):
        page = current()
        if page is not None:
            getattr(page, self.method)(*self.args)


def _command(label_, tip_, icon_, method_, *args_):
    return type("Sch%sCommand" % label_.replace(" ", ""), (_Command,), dict(label=label_, tip=tip_, icon=icon_, method=method_, args=args_))


COMMANDS = {
    "Fission180_ElecSchPlace": _command(tr("Place Component"), tr("Find a part and place it on the sheet"), "elec_place", "place_component"),
    "Fission180_ElecSchMove": _command(tr("Move"), tr("Move what is chosen; its nets follow"), "move", "move_chosen"),
    "Fission180_ElecSchNet": _command(tr("Net"), tr("Connect pins: click corner by corner, a click on a pin or a net ends it"), "elec_net", "net"),
    "Fission180_ElecSchName": _command(tr("Name"), tr("Name a net or a part. Nets of the same name are one net, on every sheet"), "elec_name", "name_it"),
    "Fission180_ElecSchLabel": _command(tr("Label"), tr("Show a net's name on the sheet"), "elec_label", "start_label"),
    "Fission180_ElecSchJunction": _command(tr("Junction"), tr("Join two nets where they cross"), "elec_junction", "junction"),
    "Fission180_ElecSchNoConnect": _command(tr("No Connect"), tr("Mark a pin that stays open on purpose"), "elec_no_connect", "no_connect"),
    "Fission180_ElecSchBus": _command(tr("Bus"), tr("Several nets as one thick line"), "elec_bus", "net", True),
    "Fission180_ElecSchRotate": _command(tr("Rotate"), tr("Turn by 90 degrees"), "elec_rotate", "rotate"),
    "Fission180_ElecSchMirror": _command(tr("Mirror"), tr("Turn over, left to right"), "mirror", "mirror"),
    "Fission180_ElecSchValue": _command(tr("Value"), tr("Change a part's value"), "elec_value", "value_it"),
    "Fission180_ElecSchDelete": _command(tr("Delete"), tr("Take away what is chosen; from the board too"), "delete", "delete"),
    "Fission180_ElecSchRenumber": _command(tr("Renumber Designators"), tr("Number all parts anew, from the left to the right"), "elec_renumber", "renumber"),
    "Fission180_ElecSchLine": _command(tr("Line"), tr("Draw a line: decoration, it connects nothing"), "sk_line", "shape", "line"),
    "Fission180_ElecSchText": _command(tr("Text"), tr("Write on the sheet"), "sk_text", "write"),
    "Fission180_ElecSchArc": _command(tr("Arc"), tr("Draw an arc: decoration"), "sk_arc", "shape", "arc"),
    "Fission180_ElecSchCircle": _command(tr("Circle"), tr("Draw a circle: decoration"), "sk_circle", "shape", "circle"),
    "Fission180_ElecSchRectangle": _command(tr("Rectangle"), tr("Draw a rectangle: decoration"), "sk_rectangle", "shape", "rect"),
    "Fission180_ElecSchPolygon": _command(tr("Polygon Shape"), tr("Draw a closed shape: decoration"), "sk_polygon", "shape", "poly"),
    "Fission180_ElecSchERC": _command(tr("ERC"), tr("Check the schematic: open pins, outputs joined together, missing supplies"), "elec_erc", "check"),
    "Fission180_ElecSchErrors": _command(tr("Errors"), tr("Show what the check found"), "elec_errors", "show_errors"),
    "Fission180_ElecSchModule": _command(tr("Module"), tr("A box with a page of its own behind it"), "elec_module", "module"),
    "Fission180_ElecSchPort": _command(tr("Port"), tr("Lead a net out of a module, to a pin on its box"), "elec_port", "port"),
    "Fission180_ElecSchAttribute": _command(tr("Attribute"), tr("The further fields of a part: MPN, manufacturer, your own"), "elec_attribute", "attribute"),
    "Fission180_ElecSchReplace": _command(tr("Replace"), tr("Put another part from the library in the place of one"), "elec_replace", "replace"),
    "Fission180_ElecSchGateSwap": _command(tr("Gate Swap"), tr("Two units of one part change places"), "elec_gate_swap", "gate_swap"),
    "Fission180_ElecSchPinSwap": _command(tr("Pin Swap"), tr("Two pins of a part that do the same change places, and their nets with them"), "elec_pin_swap", "pin_swap"),
    "Fission180_ElecSchMiter": _command(tr("Miter"), tr("Cut a wire's corner off, or make it a corner again"), "elec_miter", "miter"),
    "Fission180_ElecSchSplit": _command(tr("Split"), tr("Put a corner into a wire and lead it another way"), "elec_split", "start_split"),
    "Fission180_ElecSchAlign": _command(tr("Align"), tr("Bring parts into line, or onto the grid"), "elec_align", "align"),
    "Fission180_ElecSchNetBreakout": _command(tr("Net Breakout"), tr("Short nets with names on the open pins of a part"), "elec_net_breakout", "net_breakout"),
    "Fission180_ElecSchBusBreakout": _command(tr("Bus Breakout"), tr("Bring the single nets out of a bus, each with its name"), "elec_bus_breakout", "bus_breakout"),
    "Fission180_ElecSchScript": _command(tr("Run Script"), tr("Runs a file with a list of operations: parts, nets and connections in one step"), "elec_script", "run_script"),
    "Fission180_ElecSchOptimize": _command(tr("Optimize"), tr("Puts this sheet's wires in order: needless corners and pieces go, no net changes"), "elec_optimize", "optimize"),
    "Fission180_ElecSchLayers": _command(tr("Display Layers"), tr("Which kinds of things show on the sheet"), "elec_layers", "display_layers"),
    "Fission180_ElecSchClass": _command(tr("Class", about="net class"), tr("Puts a net into a net class: its own widths and clearances on the board"), "elec_classes", "net_class"),
    "Fission180_ElecSchInfo": _command(tr("Info"), tr("What is chosen: its name, its value, its pins and their nets"), "elec_info", "info"),
    "Fission180_ElecSchSelect": _command(tr("Select"), tr("Leave the tool and choose things"), "select", "select"),
    "Fission180_ElecSchGrid": _command(tr("Grid Settings"), tr("The grid that things snap to"), "elec_grid", "grid_settings"),
    "Fission180_ElecSchSheet": _command(tr("New Sheet"), tr("Another page of this schematic"), "elec_module", "new_sheet"),
    "Fission180_ElecSchFind": _command(tr("Show", about="find a part or a net and light it up"), tr("Find a part or a net and light it"), "elec_find", "show_find"),
}
