# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Library editor: a tab of an electronics design (docs/fission180/parity/electronics.md, section 5; the steps: ecad/lib_ops.py).

    open_editor(obj)            the tab of that design comes to the front (None: words say that a design is needed)
    page = current()            the page in front
    page.show_part("LM317")     page.show_view("symbol" / "footprint" / "model")

On the left the drawing of the part that shows, under it Symbol, Footprint, 3D Model; on the right the list, the part's data, its
pins or pads, and what is connected. Every change is one undo step of the design and is in its library at once: there is nothing to
save apart from the design. What is placed keeps its copy until Update Placed."""

import os

from . import electronics, electronics_library, electronics_tabs, electronics_ui, warn
from . import electronics_library_draw as lib_draw
from . import electronics_library_tools as tools
from .compat import QtCore, QtWidgets
from .ecad import board_ops, lib_ops, sch_ops
from .ecad import model as m
from .ecad.model import told
from .electronics_canvas import Canvas, EditorPage, design_unit
from .electronics_draw import Grid, Scene
from .electronics_pcb_panels import MIXED, Row
from .electronics_sch_tools import ShapeTool

KIND = "elec_library"
MM = 1_000_000
VIEWS = (("symbol", "Symbol"), ("footprint", "Footprint"), ("model", "3D Model"))
SYMBOL_GRIDS = [("0.1 inch", 2_540_000, 1_270_000), ("50 mil", 1_270_000, 635_000), ("25 mil", 635_000, 127_000)]
PRINT_GRIDS = [("0.5 mm", 500_000, 50_000), ("0.25 mm", 250_000, 50_000), ("0.1 mm", 100_000, 10_000), ("0.05 mm", 50_000, 10_000), ("1.27 mm", 1_270_000, 635_000)]
DRAW_LAYERS = [("F.SilkS", "Silkscreen Top"), ("F.Fab", "Document Top"), ("F.CrtYd", "Courtyard Top"), ("F.Cu", "Top"), ("B.SilkS", "Silkscreen Bottom"),
               ("B.Fab", "Document Bottom"), ("B.CrtYd", "Courtyard Bottom"), ("B.Cu", "Bottom")]
WIDTHS = {"F.CrtYd": 50_000, "B.CrtYd": 50_000, "F.Fab": 100_000, "B.Fab": 100_000}


def page_of(obj):
    return electronics_tabs.page_of(obj, electronics_ui.EDITORS[KIND][1])


def open_editor(obj):
    """The library of an electronics design, in its tab. Returns the page."""
    if obj is None:
        raise electronics.ElectronicsError(electronics_ui.NO_DESIGN)
    return electronics_ui.open_tab(obj, KIND, lambda: LibraryPage(obj))


def current():
    page = electronics_ui.editor(KIND)
    return page if isinstance(page, LibraryPage) else None


class LibraryPage(EditorPage):
    """The tab. `name`: the part that shows (None: none), `view`: "symbol", "footprint" or "model"."""

    def __init__(self, obj, parent=None):
        self.obj = obj
        self.doc_name, self.obj_name = obj.Document.Name, obj.Name
        self.name, self.view, self.symbol_unit, self.closed, self.dialog = None, "symbol", 1, False, None
        self.pad_how = {
            "smd": {"width": 1_500_000, "height": 600_000, "shape": "roundrect"}, "thru": {"width": 1_700_000, "height": 1_700_000, "drill": 1_000_000},
            "npth": {"drill": 3_200_000},
        }
        self.models, self.model_said, self._model_key, self._lit_pin = None, [], None, None
        canvas = Canvas(Scene(), None, Grid(2_540_000, 1_270_000))
        super().__init__(canvas, parent, design_unit(obj.Document), y_up=True, grids=SYMBOL_GRIDS)
        canvas.drag_tool = lambda keys, x, y: tools.MoveTool(self, keys, True) if self.is_own() else self._refuse()
        canvas.menu = self._menu
        canvas.on_key = self._key
        canvas.keys = {"Del", "Backspace", "Ctrl+A", "R", "Y", "M", "Left", "Right", "Up", "Down"}
        canvas.chosen.connect(self._chosen)
        canvas.overlays.append(self._paint_model)
        canvas.opening = self._opening
        from . import electronics_library_panels as panels
        from .electronics_sch_panels import Strip

        self.panels_ = panels
        self.strip = Strip(self)
        self.layout().insertWidget(1, self.strip)
        bar = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(bar)
        row.setContentsMargins(4, 0, 8, 0)
        self.views = QtWidgets.QTabBar()
        self.views.setObjectName("Fission180ElecLibViews")
        self.views.setExpanding(False)
        self.views.setDrawBase(False)
        self.views.setFocusPolicy(QtCore.Qt.NoFocus)
        for name, text in VIEWS:
            self.views.setTabData(self.views.addTab(text), name)
        self.views.currentChanged.connect(lambda n: self.show_view(self.views.tabData(n)))
        self.head = QtWidgets.QLabel("")
        self.head.setObjectName("Fission180ElecLibHead")
        row.addWidget(self.views)
        row.addWidget(self.head, 1)
        self.layout().insertWidget(1, bar)
        self.list = self.add_panel("Library", panels.ListPanel(self))
        self.about = self.add_panel("Part", panels.PartPanel(self))
        self.pins, self.pads, self.model = panels.PinsPanel(self), panels.PadsPanel(self), panels.ModelPanel(self)
        self.things = QtWidgets.QStackedWidget()
        for one in (self.pins, self.pads, self.model):
            self.things.addWidget(one)
        self.add_panel("Pins", self.things)
        self.joins = self.add_panel("Connect", panels.ConnectPanel(self))
        self._late = QtCore.QTimer(self)
        self._late.setSingleShot(True)
        self._late.timeout.connect(self.refresh)
        electronics.watch(self._told)
        mine = next((one for one in lib_ops.entries(self.design, "", "In this design") if one.kind == "part"), None)
        self.name = mine.name if mine is not None else None
        self.list.fill()
        self.refresh()
        self.show_panel(self.list)
        canvas.fit_first()

    # -- the design ----------------------------------------------------------------------------------------
    @property
    def design(self):
        return electronics.read(self.obj)

    @property
    def part(self):
        if self.name is None:
            return None
        try:
            return lib_ops.find(self.design, self.name)
        except lib_ops.NotPossible:
            return None

    @property
    def symbol(self):
        try:
            return lib_ops.symbol_of(self.design, self.part) if self.part is not None else None
        except lib_ops.NotPossible:
            return None

    @property
    def footprint(self):
        return lib_ops.footprint_of(self.design, self.part) if self.part is not None else None

    @property
    def side(self):
        return "symbol" if self.view == "symbol" else "footprint"

    @property
    def drawing(self):
        """The Symbol or Footprint that shows, or None."""
        return self.symbol if self.view == "symbol" else self.footprint

    def is_own(self):
        """The part that shows is the design's own: it can be changed."""
        part = self.part
        return part is not None and lib_ops.is_own(self.design, part)

    def alive(self):
        try:
            return not self.closed and self.obj.Document is not None and electronics.is_design(self.obj)
        except (ReferenceError, RuntimeError):
            return False

    def _told(self, obj, sections):
        if self.closed:
            return
        try:
            mine = obj.Document.Name == self.doc_name and obj.Name == self.obj_name
        except (ReferenceError, RuntimeError):
            return
        if mine and (sections is None or {"library", "design", "schematic"} & set(sections)):
            self._late.start(0)

    def say(self, text):
        self.tell(text)

    def _opening(self):
        """A small drawing is not blown up to the window's size: some room round it to work in."""
        box = self.canvas.scene.bounds() or (0, 0, 0, 0)
        least = 35_000_000 if self.view == "symbol" else 9_000_000
        wide, high = max(least, 1.15 * (box[2] - box[0])), max(least * 0.7, 1.15 * (box[3] - box[1]))
        x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        return x - wide / 2, y - high / 2, x + wide / 2, y + high / 2

    # -- drawing -------------------------------------------------------------------------------------------
    def refresh(self):
        self._late.stop()
        if not self.alive():
            return
        try:
            self._refresh()
        except electronics.ElectronicsError as exc:
            self.tell(str(exc))
        except Exception as exc:
            import traceback

            warn("electronics library: %s\n%s" % (exc, traceback.format_exc()))

    def _refresh(self):
        part, symbol, footprint = self.part, self.symbol, self.footprint
        if part is None:
            self.name = None
        if symbol is not None and self.symbol_unit > symbol.units:
            self.symbol_unit = 1
        self.canvas.changed(self._scene(symbol, footprint))
        words = "" if part is None else part.name + ("" if self.is_own() else "   Fission 180's own: Edit a Copy to change it")
        self.head.setText(words or "No part chosen")
        self.panels.setTabText(self.panels.indexOf(self.things), {"symbol": "Pins", "footprint": "Pads", "model": "3D Model"}[self.view])
        self.things.setCurrentIndex([name for name, _t in VIEWS].index(self.view))
        self.list.refresh()
        self.about.refresh()
        self.things.currentWidget().refresh()
        self.joins.refresh()
        self._light()

    def _scene(self, symbol, footprint):
        if self.view == "symbol":
            return lib_draw.symbol_scene(symbol, self.symbol_unit) if symbol is not None else Scene(lib_draw.sch_draw.layers())
        if footprint is None:
            self.models = self._model_key = None
            return Scene(lib_draw.footprint_layers([]))
        if self.view == "footprint":
            return lib_draw.footprint_scene(footprint)
        key = [one.to_dict() for one in footprint.models], [(p.x, p.y, p.width, p.height, p.angle, p.drill) for p in footprint.pads]
        if key != self._model_key or self.models is None:
            shape, colours, self.model_said = self._model_shape(footprint)
            self.models, self._model_key = lib_draw.ModelViews(footprint, shape, colours), key
        return self.models.scene()

    def _model_shape(self, footprint):
        """The 3D model as it would stand on the board: (shape, colours, what is wrong in words)."""
        if not any(not one.hidden for one in footprint.models):
            return None, [], []
        from .electronics_board3d import package_shape, resolve

        files = {one.path: resolve(one.path, self.obj.Document) for one in footprint.models if not one.path.startswith("fission:")}
        shape, colours, words = package_shape(footprint, files)
        return (None, [], words) if words else (shape, colours, [])

    def _paint_model(self, painter, view, palette):
        if self.view == "model" and self.models is not None:
            self.models.paint(painter, view, palette)

    def items_of(self, owner, keys):
        """The Items of these keys of a Symbol or Footprint (a tool's ghost)."""
        return lib_draw.symbol_items(owner, self.symbol_unit, 1, keys) if self.view == "symbol" else lib_draw.footprint_items(owner, keys)

    # -- what shows ----------------------------------------------------------------------------------------
    def show_part(self, name, view=None):
        if name == self.name and view in (None, self.view):
            return
        self.canvas.stop()
        self.canvas.choose([], quiet=True)
        self.strip.hide()
        self.name, self.symbol_unit, self._lit_pin = name, 1, None
        if view and view != self.view:
            self.show_view(view)
        else:
            self.refresh()
            self.canvas.fit_first()

    def show_view(self, view):
        """"symbol", "footprint" or "model"."""
        if view != self.view:
            self.canvas.stop()
            self.canvas.choose([], quiet=True)
            self.view = view
            self.y_up = True
            self.grids = SYMBOL_GRIDS if view == "symbol" else PRINT_GRIDS
            _name, step, fine = self.grids[0]
            self.set_grid(step, fine)
            self.views.blockSignals(True)
            self.views.setCurrentIndex([name for name, _t in VIEWS].index(view))
            self.views.blockSignals(False)
            self.refresh()
            self.canvas.fit_first()

    def show_unit(self, unit):
        self.symbol_unit = unit
        self.canvas.choose([], quiet=True)
        self.refresh()

    # -- changing ------------------------------------------------------------------------------------------
    def step(self, name, function, /, *args, bare=False, sections=("library",), **more):
        """One undo step: function(design, the part's name, *args) -> Did; a refusal is raised (a ValueError with words).
        `bare`: function(design)."""
        self.strip.hide()
        if not self.alive():
            raise ValueError("This design is closed.")
        if not bare and self.part is not None and not self.is_own():
            self._refuse()
            raise lib_ops.NotPossible("%s is one of Fission 180's own parts: edit a copy of it." % self.name)
        if not bare and self.part is None:
            raise lib_ops.NotPossible("Choose a part first, or make a new one.")
        try:
            with electronics.edit(self.obj, name, sections and list(sections)) as design:
                did = function(design, *args, **more) if bare else function(design, self.name, *args, **more)
        except Exception:
            self._late.start(0)
            raise
        self.refresh()
        notes = list(getattr(did, "notes", ()))
        if notes:
            self.tell(told(notes[:3]))
        return did

    def do(self, name, function, /, *args, **more):
        """step() for the picture and the tables: a refusal is told, None comes back."""
        try:
            return self.step(name, function, *args, **more)
        except ValueError as exc:
            self.tell(str(exc))
        except Exception as exc:
            warn("%s: %s" % (name, exc))
            self.tell("%s did not work: nothing was changed." % name)
        return None

    def _refuse(self):
        """Fission 180's own part: a copy is offered."""
        if self.part is not None:
            self.strip.ask("%s is one of Fission 180's own parts: they stay as they are." % self.name, [("Edit a Copy", self.edit_copy), ("Leave It", None)])
        return None

    # -- choosing ------------------------------------------------------------------------------------------
    def _chosen(self, keys):
        self.things.currentWidget().look_at(keys) if self.view != "model" else None
        if self.view == "symbol":
            self.pins.mark(keys)
            pins = [key[1] for key in keys if key[0] == "pin"]
            if len(pins) == 1:
                self.joins.go_to(self.symbol.pins[pins[0]].number)
        self._light()
        if keys and self.panels.currentWidget() is not self.things and self.panels.currentWidget() is not self.joins:
            self.show_panel(self.things)

    def light_pin(self, number):
        self._lit_pin = number
        self._light()

    def _light(self):
        """The pin that is marked in Connect lights up in the symbol, its pads in the footprint."""
        number, part, keys = self._lit_pin, self.part, []
        if number is not None and part is not None and self.panels.currentWidget() is self.joins:
            if self.view == "symbol" and self.symbol is not None:
                keys = [("pin", n) for n, pin in enumerate(self.symbol.pins) if pin.number == number]
            elif self.view == "footprint" and self.footprint is not None:
                pads = lib_ops.connections(part, self.symbol, self.footprint).get(number, ())
                keys = [("pad", n) for n, pad in enumerate(self.footprint.pads) if pad.number in pads]
        self.canvas.light([(key, "probe") for key in keys])

    def _key(self, name):
        canvas = self.canvas
        keys = list(canvas.selection)
        if name == "Ctrl+A":
            canvas.choose([key for key in dict.fromkeys(item.key for item in canvas.scene.items) if key is not None])
        elif name == "M":
            self.move_it()
        elif not keys:
            return False
        elif self.view == "model":
            step = canvas.grid.fine
            way = {"Left": (-step, 0), "Right": (step, 0), "Up": (0, -step), "Down": (0, step)}.get(name)
            if way is None:
                return False
            self.move_model("top", *way)
        elif name in ("Del", "Backspace"):
            self.delete()
        elif name in ("R", "Y"):
            self.do("Rotate" if name == "R" else "Mirror", lib_ops.move, self.side, keys, turns=int(name == "R"), flip=name == "Y", about=self._middle(keys))
        else:
            step = canvas.grid.fine
            dx, dy = {"Left": (-step, 0), "Right": (step, 0), "Up": (0, -step), "Down": (0, step)}[name]
            self.do("Move", lib_ops.move, self.side, keys, dx=dx, dy=-dy if self.view == "symbol" else dy)
        return True

    def _middle(self, keys):
        """The middle of the chosen things in the drawing's own frame, on the grid."""
        one = lib_ops.thing(self.drawing, keys[0]) if len(keys) == 1 else None
        if one is not None and hasattr(one, "x"):
            return one.x, one.y
        box = self.canvas.scene.box(keys)
        step = self.canvas.grid.fine
        x, y = (int(round((box[n] + box[n + 2]) / 2 / step)) * step for n in (0, 1))
        return x, -y if self.view == "symbol" else y

    def delete(self):
        keys = list(self.canvas.selection)
        if keys and self.do("Delete", lib_ops.delete, self.side, keys) is not None:
            self.canvas.choose([])

    def move_it(self):
        self.canvas.setFocus()
        if not self.is_own():
            return self._refuse()
        return self.canvas.start(tools.MoveTool(self, self.canvas.selection))

    def _menu(self, _x, _y, found):
        mine = self.is_own() or "Edit a copy of it first."
        entries = []
        if found and self.view != "model":
            entries += [("Move\tM", self.move_it, mine), ("Rotate\tR", lambda: self._key("R"), mine), ("Mirror\tY", lambda: self._key("Y"), mine), ("Delete\tDel", self.delete, mine)]
        elif self.view == "symbol":
            entries += [("Pin", self.pin, mine), ("Line", lambda: self.draw("line"), mine), ("Rectangle", lambda: self.draw("rect"), mine), ("Circle", lambda: self.draw("circle"), mine),
                        ("Arc", lambda: self.draw("arc"), mine), ("Polygon Shape", lambda: self.draw("poly"), mine), ("Text", self.write, mine)]
        elif self.view == "footprint":
            entries += [("SMD Pad\tP", lambda: self.pad("smd"), mine), ("PTH Pad", lambda: self.pad("thru"), mine), ("Hole", lambda: self.pad("npth"), mine), None]
            entries += [("Line", lambda: self.draw("line"), mine), ("Rectangle", lambda: self.draw("rect"), mine), ("Circle", lambda: self.draw("circle"), mine),
                        ("Arc", lambda: self.draw("arc"), mine), ("Text", self.write, mine)]
        return entries

    def list_menu(self):
        """More, and the menu of the list."""
        entry = self.list.entry()
        part, mine = self.part is not None, self.is_own()
        own = mine or ("Fission 180's own parts stay as they are: edit a copy." if part else "Choose a part first.")
        placed = any(lib_ops.entries(self.design, "", "In this design"))
        out = [
            ("Edit a Copy", self.edit_copy, part or "Choose a part first."),
            ("Rename...", self.rename_it, own),
            ("New Variant...", self.new_variant, own),
            ("Delete from Library", self.delete_part, own),
        ]
        if entry is not None and entry[0] != "part":
            out += [("Delete this %s" % entry[0].title(), lambda: self.do("Delete", lambda design: lib_ops.delete_drawing(design, entry[0], entry[1]), bare=True))]
        return out + [
            None, ("Place in Schematic", self.place_it, part or "Choose a part first."),
            ("Update Placed", self.update_placed, own), ("Update All from Libraries", self.update_all),
            None, ("Import Library...", self.import_library), ("Import Library Folder...", lambda: self.import_library(True)),
            ("Export as KiCad Library...", self.export_library, bool(part or placed) or "There is no part yet."),
            None, ("Copy to My Library...", self.to_my_library, own), ("Libraries on This Computer...", self.libraries_window),
        ]

    # -- parts ---------------------------------------------------------------------------------------------
    def ask_name(self, title, words, now, take, ok="OK"):
        """A little window with one line; take(text) raises a ValueError in words."""
        how = {"text": now}
        form = self.panels_.LibForm(self, "Fission180ElecLibName", title, lambda: [Row(words, "text", how["text"], lambda text: how.__setitem__("text", text))], lambda: take(how["text"]), ok)
        form.show_()
        box = next((one for one in form.box.boxes if isinstance(one, QtWidgets.QLineEdit)), None)
        if box is not None:
            box.setFocus()
            box.selectAll()
        return form

    def new_component(self, view="symbol"):
        how = {"name": "", "prefix": "U", "description": ""}

        def put(key):
            return lambda text: how.__setitem__(key, text)

        def rows():
            return [Row("Name", "text", how["name"], put("name"), hint="As it is called: LM317, USB plug..."),
                    Row("Prefix", "text", how["prefix"], put("prefix"), hint="The letters before the number: R, C, U, J, Q, D..."),
                    Row("Description", "text", how["description"], put("description"))]

        def make():
            did = self.step("New Component", lambda design: lib_ops.new_part(design, how["name"], how["prefix"], how["description"]), bare=True)
            self.show_part(did.thing.name, view)
            self.list.choose(did.thing.name)
            self.show_panel(self.things)

        form = self.panels_.LibForm(self, "Fission180ElecLibNew", "New Component", rows, make, "Make It")
        form.show_()
        form.box.boxes[0].setFocus()
        return form

    def edit_copy(self):
        part = self.part
        if part is None:
            return self.tell("Choose a part first.")
        taken = {one.name.lower() for shelf in lib_ops.shelves(self.design) for one in shelf.parts}
        name, n = "%s mine" % part.name, 2
        while name.lower() in taken:
            name, n = "%s mine %d" % (part.name, n), n + 1

        def take(text):
            did = self.step("Edit a Copy", lambda design: lib_ops.copy_part(design, part.name, text), bare=True)
            self.show_part(did.thing.name)
            self.list.choose(did.thing.name)
            self.show_panel(self.about)

        return self.ask_name("Edit a Copy", "Name of the copy", name, take, "Make Copy")

    def rename_to(self, text):
        did = self.step("Rename", lib_ops.rename, text, sections=("library", "schematic"))
        self.name = did.thing.name
        self.refresh()

    def rename_it(self):
        return self.ask_name("Rename", "Name", self.name, self.rename_to)

    def new_variant(self):
        def take(text):
            old = self.name
            did = self.step("New Variant", lib_ops.new_variant, text)
            self.show_part(did.thing.name, "footprint")
            self.list.choose(did.thing.name)
            self.tell("%s has the symbol of %s: choose its package." % (did.thing.name, old))

        return self.ask_name("New Variant", "Name", "%s, another package" % self.name, take) if self.is_own() else self._refuse()

    def delete_part(self):
        if self.is_own():
            did = self.do("Delete from Library", lib_ops.delete_part)
            if did is not None:
                self.show_part(None)
        else:
            self._refuse()

    def add_attribute(self):
        def take(text):
            if not text.strip():
                raise ValueError("The field needs a name.")
            self.step("Attribute", lib_ops.set_info, text.strip(), "-")
            self.about.look(text.strip())

        return self.ask_name("Add Attribute", "Name of the field", "", take)

    def look_at_row(self, label):
        """Prefix, Attribute: the line is ready to type in."""
        self.show_panel(self.about)
        self.about.refresh()
        if not self.is_own():
            return self._refuse()
        return self.about.look(label)

    def place_it(self):
        """The part hangs on the pointer in the schematic."""
        part = self.part
        if part is None:
            return self.tell("Choose a part first.")
        why = lib_ops.why_not(self.design, part)
        if why:
            return self.tell(why)
        if not electronics_ui.open_editor("elec_schematic", self.obj):
            return None
        page = electronics_ui.editor("elec_schematic")
        return page.place_component(part.name) if page is not None else None

    def to_my_library(self):
        """Every design can place it from there."""
        from . import electronics_my_library_ui

        try:
            return electronics_my_library_ui.copy_form(self)
        except ValueError as exc:
            return self.tell(str(exc))

    def libraries_window(self):
        from . import electronics_my_library_ui

        return electronics_my_library_ui.show_libraries(self)

    def update_placed(self):
        return self.do("Update Placed", lambda design: lib_ops.update_placed(design, [self.name]), bare=True, sections=None)

    def update_all(self):
        return self.do("Update Design from All Libraries", _all_new(self.design), bare=True, sections=None)

    # -- the symbol ----------------------------------------------------------------------------------------
    def _tool(self, view, make):
        """The tool `make()` in the view it belongs to."""
        if self.part is None:
            return self.tell("Choose a part first, or make a new one.")
        if not self.is_own():
            return self._refuse()
        self.show_view(view)
        self.show_panel(self.things)
        self.canvas.setFocus()
        return self.canvas.start(make())

    def pin(self):
        """Pin: put down by hand; the table in the panel lets the box draw itself."""
        def angle(turns):
            return (90 * turns) % 360

        def make(x, y, turns):
            self.do("Pin", lib_ops.add_pin, at=(x, -y), angle=angle(turns), unit=self.symbol_unit)

        def ghost(x, y, turns):
            symbol = self.symbol
            number = lib_ops.next_number(p.number for p in symbol.pins)
            alone = m.Symbol(pins=[m.Pin(number=number, name="~", x=x, y=-y, angle=angle(turns))])
            return lib_draw.symbol_items(alone)

        return self._tool("symbol", lambda: tools.PutTool(self, "Pin", "Click where a wire will end; R turns it. In the table the box draws itself", make, ghost))

    def pin_array(self):
        how = {"count": 8, "first": "", "kind": "passive", "side": "left"}
        kinds, sides = self.panels_.KINDS, self.panels_.SIDES
        if not self.is_own():
            return self._refuse()

        def rows():
            return [Row("Count", "number", how["count"], lambda v: how.__setitem__("count", int(v))),
                    Row("First number", "text", how["first"] or lib_ops.next_number(p.number for p in self.symbol.pins), lambda v: how.__setitem__("first", v)),
                    Row("Kind", "choice", how["kind"], lambda v: how.__setitem__("kind", v), [(value, text) for text, value in kinds]),
                    Row("Side", "choice", how["side"], lambda v: how.__setitem__("side", v), [(value, text) for text, value in sides])]

        def work(design, name):
            if not 1 <= how["count"] <= 200:
                raise lib_ops.NotPossible("Between 1 and 200 pins.")
            did, number = sch_ops.Did(), how["first"]
            for _n in range(how["count"]):
                did.added += lib_ops.add_pin(design, name, number, kind=how["kind"], side=how["side"]).added
                number = lib_ops.next_number([did.added[-1].number])
            return did

        self.show_view("symbol")
        return self.panels_.LibForm(self, "Fission180ElecLibPinArray", "Pin Array", rows, lambda: self.step("Pin Array", work)).show_()

    def redraw_box(self):
        return self.do("Draw Box Again", lib_ops.redraw_box)

    # -- the footprint -------------------------------------------------------------------------------------
    def new_footprint(self):
        """Create New Footprint: by the generator, one that is there, or pad by pad."""
        if self.part is None:
            return self.new_component("footprint")
        if not self.is_own():
            return self._refuse()
        self.show_view("footprint")
        self.show_panel(self.things)
        return self.strip.ask("The footprint of %s:" % self.name, [("Package Generator", self.generator), ("One of the Library", self.existing_footprint), ("Pad by Pad", lambda: self.pad("smd"))])

    def recipe(self):
        """(family, values) of our generator the footprint shows, or None."""
        from .ecad.parts import packages

        footprint = self.footprint
        path = next((one.path for one in footprint.models if one.path.startswith("fission:")), "") if footprint is not None else ""
        try:
            if not path:
                return None
            family, values = packages.read_recipe(path)
            return family.name, values
        except (ValueError, KeyError):
            return None

    def _for_own(self, make):
        if self.part is None:
            return self.tell("Choose a part first, or make a new one.")
        return make() if self.is_own() else self._refuse()

    def generator(self):
        return self._for_own(lambda: self.panels_.GeneratorWindow(self).show_())

    def existing_footprint(self):
        def scene(name):
            return lib_draw.footprint_scene(sch_ops.find_footprint(lib_ops.shelves(self.design), name))

        def rows(text):
            return [(name, name.split(":")[-1] if name.startswith(lib_ops.FISSION + ":") else name, words) for name, words in lib_ops.footprint_names(self.design, text)]

        def use(name):
            self.step("Footprint", lib_ops.use_footprint, name)
            self.show_view("footprint")

        return self._for_own(lambda: self.panels_.ChooseWindow(self, "Footprint from the Library", rows, scene, use, now=self.part.footprint).show_())

    def pad(self, kind):
        """SMD Pad, PTH Pad, Hole: each click puts one down, numbered on."""
        def one(x, y, turns, number):
            how = self.pad_how[kind]
            return lib_ops._pad(
                kind, number, x, y, how.get("width", how.get("drill")), how.get("height", 0), how.get("drill", 0), how.get("shape") or "circle", 0, 90 * turns)

        def make(x, y, turns):
            how = dict(self.pad_how[kind])
            if kind == "thru" and how["height"] != how["width"]:
                how["shape"] = "oval"
            self.do("Pad" if kind != "npth" else "Hole", lib_ops.add_pad, x, y, kind=kind, angle=90 * turns, **how)

        def ghost(x, y, turns):
            footprint = self.footprint
            number = "" if kind == "npth" else lib_ops.next_number(p.number for p in footprint.pads) if footprint is not None else "1"
            try:
                return lib_draw.footprint_items(m.Footprint(pads=[one(x, y, turns, number)]))
            except lib_ops.NotPossible:
                return []

        names = {"smd": "SMD Pad", "thru": "PTH Pad", "npth": "Hole"}
        return self._tool("footprint", lambda: tools.PutTool(self, names[kind], "Click where it goes; R turns it. Its size: the panel on the right", make, ghost))

    def pad_array(self, kind="smd"):
        base = self.pad_how[kind]
        how = {"count": 4, "pitch": 1_270_000 if kind == "smd" else 2_540_000, "rows": 1, "row_gap": 5_400_000 if kind == "smd" else 2_540_000,
               "order": "round" if kind == "smd" else "zigzag", "down": True, "number": "", "x": 0, "y": 0, "width": base["width"], "height": base["height"], "drill": base.get("drill", 0)}

        def put(key, sign=1):
            return lambda value: how.__setitem__(key, value if sign == 1 else -value)

        def rows():
            first = how["number"] or lib_ops.next_number(p.number for p in (self.footprint.pads if self.footprint is not None else ()))
            out = [
                Row("Rows", "choice", how["rows"], put("rows"), [(1, "One"), (2, "Two")]), Row("Pads in a row", "number", how["count"], lambda v: how.__setitem__("count", int(v))),
                Row("Pitch", "length", how["pitch"], put("pitch")),
            ]
            if how["rows"] == 2:
                out += [Row("Between the rows", "length", how["row_gap"], put("row_gap"), hint="From the middle of one row to the middle of the other"),
                        Row("Numbers", "choice", how["order"], put("order"), [("round", "Down one, up the other (IC)"), ("zigzag", "From row to row (header)")])]
            out += [Row("Rows run", "choice", how["down"], put("down"), [(True, "Down"), (False, "To the right")]), Row("First number", "text", first, put("number")),
                    Row("Pad width", "length", how["width"], put("width")), Row("Pad height", "length", how["height"], put("height"))]
            if kind == "thru":
                out.append(Row("Hole", "length", how["drill"], put("drill")))
            return out + [Row("Middle X", "length", how["x"], put("x")), Row("Middle Y", "length", -how["y"], put("y", -1))]

        def make():
            given = dict(how, kind=kind)
            if kind == "thru" and how["height"] != how["width"]:
                given["shape"] = "oval"
            self.step("Pad Array", lib_ops.pad_row, given.pop("count"), given.pop("pitch"), **given)

        def open_():
            self.show_view("footprint")
            title = "SMD Pad Array" if kind == "smd" else "PTH Pad Array"
            return self.panels_.LibForm(self, "Fission180ElecLibPadArray", title, rows, make).show_()

        return self._for_own(open_)

    def outline(self):
        footprint = self.footprint
        box = lib_ops.pads_box(footprint) if footprint is not None else None
        if box is None:
            return self.tell("There are no pads yet: put them first.")
        have = [board_ops.graphic_box(one, texts=False) for one in footprint.graphics if one.layer == "F.Fab" and one.kind not in ("text", "textbox")]
        have = [one for one in have if one]
        old = (min(b[0] for b in have), min(b[1] for b in have), max(b[2] for b in have), max(b[3] for b in have)) if have else box
        line = 100_000 if have else 0
        how = {"width": old[2] - old[0] - line, "length": old[3] - old[1] - line, "yard": 250_000, "silk": True}

        def put(key):
            return lambda value: how.__setitem__(key, value)

        def rows():
            return [Row("Body, across", "length", how["width"], put("width"), hint="The part's body as the data sheet has it"), Row("Body, down", "length", how["length"], put("length")),
                    Row("Courtyard, further out", "length", how["yard"], put("yard")), Row("Silkscreen, with a mark at pad 1", "bool", how["silk"], put("silk"))]

        return self._for_own(lambda: self.panels_.LibForm(self, "Fission180ElecLibOutline", "Outline", rows, lambda: self.step("Outline", lib_ops.draw_outline, **how)).show_())

    def courtyard(self):
        return self.do("Courtyard", lib_ops.draw_courtyard)

    # -- lines and texts -----------------------------------------------------------------------------------
    def draw(self, kind):
        """Line, Rectangle, Circle, Arc, Polygon: on the symbol, or on the footprint's silkscreen (another layer: in the panel)."""
        names = {"line": "Line", "poly": "Polygon Shape", "rect": "Rectangle", "circle": "Circle", "arc": "Arc"}
        view = "symbol" if self.view == "symbol" else "footprint"

        def make(points):
            if kind == "arc":
                points = [points[0], points[2], points[1]]
            if view == "symbol":
                one = m.Graphic("polyline" if kind == "line" else kind, [(x, -y) for x, y in points], width=254_000, unit=self.symbol_unit if self.symbol.units > 1 else 0)
                self.do(names[kind], lib_ops.add_graphic, "symbol", one)
                return
            many = [m.Graphic("line", [a, b], width=120_000, layer="F.SilkS") for a, b in zip(points, points[1:])] if kind == "line" else [
                m.Graphic(kind, points, width=120_000, layer="F.SilkS")]

            def work(design, name):
                did = sch_ops.Did()
                for one in many:
                    did.added += lib_ops.add_graphic(design, name, "footprint", one).added
                return did

            self.do(names[kind], work)

        hint = "" if kind not in ("line", "poly") else "Click the points; double click or Enter ends it"
        return self._tool(view, lambda: ShapeTool(self, kind, names[kind], make, hint))

    def write(self):
        view = "symbol" if self.view == "symbol" else "footprint"

        def make(x, y, turns):
            def take(words):
                if not words.strip():
                    return "A text needs at least one character."
                size = 1_270_000 if view == "symbol" else 1_000_000
                style = m.TextStyle(height=size, width=0 if view == "symbol" else size, thickness=0 if view == "symbol" else 150_000, justify="left")
                one = m.Graphic("text", [(x, -y if view == "symbol" else y)], text=words, style=style, angle=(90 * turns) % 360, layer="" if view == "symbol" else "F.SilkS")
                return None if self.do("Text", lib_ops.add_graphic, view, one) is not None else "That did not work."

            self.canvas.ask(x, y, "", take, width=200, hint="Text")

        return self._tool(view, lambda: tools.PutTool(self, "Text", "Click where the text begins; R turns it", make, lambda *_: []))

    def graphic_rows(self, owner, places):
        """The rows for chosen lines and texts."""
        many = [owner.graphics[n] for n in places if n < len(owner.graphics)]
        mine, shared = self.is_own(), self.panels_.shared
        side = self.side

        def put(key):
            return (lambda value: self.step("Drawing", lib_ops.set_graphic, side, places, **{key: value})) if mine else None

        rows = []
        if len(many) == 1 and many[0].kind == "text":
            rows.append(Row("Text", "text", many[0].text, put("text")))
        else:
            rows.append(Row("Line width", "length", shared(one.width for one in many), put("width")))
        if side == "footprint":
            layers = list(DRAW_LAYERS)
            now = shared(one.layer for one in many)
            if now is not MIXED and now not in dict(layers):
                layers.append((now, now))
            rows.append(Row("Layer", "choice", now, put("layer"), layers))
        if all(one.kind in ("rect", "circle", "poly") for one in many):
            fills = [("", "Empty"), ("solid", "Filled")] + ([("background", "Light, like the box")] if side == "symbol" else [])
            rows.append(Row("Inside", "choice", shared(one.fill for one in many), put("fill"), fills))
        return rows

    # -- the 3D model --------------------------------------------------------------------------------------
    def new_package(self):
        """Create New Package: the 3D model of the part."""
        if self.part is None:
            return self.tell("Choose a part first, or make a new one.")
        self.show_view("model")
        return self.show_panel(self.things)

    def model_from_file(self, path=None):
        if not self.is_own():
            return self._refuse()
        if not path:
            path, _kind = QtWidgets.QFileDialog.getOpenFileName(self, "3D Model from a STEP File", "", "STEP (*.step *.stp *.STEP *.STP)")
        if not path:
            return None
        name = self.name
        try:
            shape, colours = electronics_library.read_step(path)
            electronics_library.set_shape(self.obj, name, shape, colours, os.path.basename(path), "from a STEP file")
        except ValueError as exc:
            self.tell(str(exc))
            return None
        self._model_set()
        return True

    def model_from_body(self, body=None):
        if not self.is_own():
            return self._refuse()
        found = electronics_library.bodies_of(self.obj.Document)

        def use(name):
            one = next(two for _label, two in found if two.Name == name)
            shape, colours = electronics_library.shape_of_body(one)
            electronics_library.set_shape(self.obj, self.name, shape, colours, one.Label, "a body of this design, as it was then")
            self._model_set()

        if body is not None:
            return use(body.Name)
        if not found:
            return self.tell("There is no body in this design yet: model one in the Design workspace, z up.")

        def rows(text):
            return [(one.Name, label, "") for label, one in found if text.lower() in label.lower()]

        return self.panels_.ChooseWindow(self, "3D Model from a Body", rows, None, use).show_()

    def _model_set(self):
        self.show_view("model")
        self.refresh()
        self.canvas.fit_first()
        self.show_panel(self.things)

    def no_model(self):
        def work(design, name):
            did = lib_ops.remove_model(design, name)
            electronics_library.clear_unused(self.obj, design)
            return did

        return self.do("3D Model", work)

    def model_view_at(self, x, y):
        """Which view of the model is at a place: "top", "front", "side"."""
        spots = self.models.spots() if self.models is not None else {}
        return next((name for name, (x1, y1, x2, y2) in spots.items() if x1 <= x <= x2 and y1 <= y <= y2), "top")

    def move_model(self, view, dx, dy):
        """Moves the model as seen in a view: from above in x and y, from the front in x and z, from the right in z and y."""
        footprint = self.footprint
        if footprint is None or not footprint.models:
            return None
        x, y, z = footprint.models[0].offset
        dx, dy = dx / MM, dy / MM
        offset = {"top": [x + dx, y - dy, z], "front": [x + dx, y, z - dy], "side": [x, y - dy, z + dx]}[view]
        return self.do("Align Package", lib_ops.set_model, offset=offset)

    def model_to_middle(self):
        if self.models is None or self.models.box is None:
            return self.tell("There is no 3D model yet.")
        now, box = self.footprint.models[0].offset, self.models.box
        wanted = lib_ops.first_offset(box, self.footprint)
        return self.step("Align Package", lib_ops.set_model, offset=[a + b for a, b in zip(now, wanted)])

    # -- pins to pads --------------------------------------------------------------------------------------
    def connect_pads(self):
        """Connect: pins and pads side by side; click the pads one after the other."""
        if self.part is None:
            return self.tell("Choose a part first.")
        self.show_panel(self.joins)
        if not self.is_own():
            return self._refuse()
        if self.footprint is None or not self.footprint.pads:
            return self.tell("It has no footprint with pads yet.")
        self.show_view("footprint")
        self.show_panel(self.joins)
        if self.joins.current() is None:
            self._next_open()
        self.canvas.setFocus()
        return self.canvas.start(tools.ConnectTool(self))

    def _next_open(self):
        joined = lib_ops.connections(self.part, self.symbol, self.footprint)
        there = {pad.number for pad in self.footprint.pads}
        open_ = [number for number in self.joins.numbers if not set(joined.get(number, ())) & there]
        self.joins.go_to(open_[0] if open_ else (self.joins.numbers or [None])[0])

    def connect_hint(self):
        number = self.joins.current()
        if number is None:
            return "Mark a pin in the table, then click its pad"
        name = next((pin.name for pin in self.symbol.pins if pin.number == number), "~")
        return "Click the pad of pin %s%s; Shift: a further pad for it" % (number, "" if name == "~" else " (%s)" % name)

    def connect_pad(self, index, further=False):
        number, pad = self.joins.current(), self.footprint.pads[index].number
        if number is None or not pad:
            return
        pads = lib_ops.connections(self.part, self.symbol, self.footprint).get(number, []) if further else []
        pads = [one for one in pads if one != pad] if pad in pads and further else pads + [pad]
        if self.do("Connect", lib_ops.connect, number, pads) is not None and not further:
            self._next_open_after(number)

    def _next_open_after(self, number):
        gone = [text for serious, text in lib_ops.gaps(self.design, self.part) if serious]
        if gone:
            self._next_open()
        else:
            self.joins.go_to(number)

    def connect_by_name(self):
        return self.do("Connect by Name", lib_ops.connect_by_name)

    # -- files ---------------------------------------------------------------------------------------------
    def notes_window(self, title, notes):
        if notes:
            self.panels_.NotesWindow(self, title, notes).show_()

    def import_library(self, folder=False, path=None):
        """KiCad's .kicad_sym, .kicad_mod, .pretty or a folder of them, EAGLE's .lbr, a part website's zip: a person's own copy."""
        if path is None and folder:
            path = QtWidgets.QFileDialog.getExistingDirectory(self, "Import Library Folder")
        elif path is None:
            path, _kind = QtWidgets.QFileDialog.getOpenFileName(self, "Import Library", "", "Libraries of KiCad and EAGLE, zip files of part websites (*.kicad_sym *.kicad_mod *.lib *.lbr *.zip)")
        if not path:
            return None
        try:
            opened, notes = electronics_library.open_files(path)
        except ValueError as exc:
            self.tell(str(exc))
            return None
        return self.panels_.ImportWindow(self, opened, notes, os.path.basename(path)).show_()

    def export_library(self, folder=None):
        own = [one.name for one in lib_ops.entries(self.design, "", "In this design") if one.kind == "part"]
        choices = ([("this", "%s alone" % self.name)] if self.name else []) + ([("own", "All %d of this design's own" % len(own))] if own else [])
        how = {"which": choices[0][0], "name": lib_ops.clean(self.obj.Label).replace(" ", "_") or "library"}

        def put(key):
            return lambda value: how.__setitem__(key, value)

        def rows():
            return [Row("Which", "choice", how["which"], put("which"), choices), Row("Library name", "text", how["name"], put("name")),
                    Row("", "info", "A .kicad_sym file, a .pretty folder and the 3D models as STEP files. License and source go along.")]

        def make():
            place = folder or QtWidgets.QFileDialog.getExistingDirectory(self, "Export to Folder")
            if not place:
                raise ValueError("No folder was chosen.")
            there = os.path.join(place, electronics_library.export_name(how["name"]) + ".kicad_sym")
            if os.path.exists(there) and how.get("asked") != there:
                how["asked"] = there
                raise ValueError("%s is in that folder already. Give this library another name, or export once more to replace that one." % os.path.basename(there))
            files, notes = electronics_library.export(self.obj, [self.name] if how["which"] == "this" else own, place, how["name"])
            self.notes_window("Exported", ["%d files are in %s." % (len(files), place)] + notes)

        return self.panels_.LibForm(self, "Fission180ElecLibExport", "Export as KiCad Library", rows, make, "Export...").show_()

    # -- as a tab ------------------------------------------------------------------------------------------
    def front(self, yes):
        if yes and self.alive():
            self.unit = design_unit(self.obj.Document)
            self.refresh()

    def closing(self):
        if self.closed:
            return
        self.closed = True
        electronics.unwatch(self._told)
        self._late.stop()
        self.canvas.stop()


# ------------------------------------------------------------------------------------------------- the commands
class _Command(electronics_ui.Command):
    """A command of the LIBRARY tab: `method` of the page in front."""

    needs = KIND
    method = ""
    args = ()

    def run(self):
        page = current()
        if page is not None:
            QtCore.QTimer.singleShot(0, lambda: self._do(page))  # (when the menu or button is gone: a window has the keys)

    def _do(self, page):
        try:
            getattr(page, self.method)(*self.args)
        except ValueError as exc:
            page.tell(str(exc))
        except Exception as exc:
            if not page.closed:
                warn("%s failed: %s" % (self.label, exc))


def _command(label_, tip_, icon_, method_, *args_):
    return type("Lib%sCommand" % label_.replace(" ", ""), (_Command,), dict(label=label_, tip=tip_, icon=icon_, method=method_, args=args_))


def _all_new(design):
    """The work of Update Design from All Libraries; what the libraries on this computer have now is read here, before the step."""
    from . import electronics_my_library

    loans = electronics_my_library.renewals(design)

    def work(design):
        renewed = lib_ops.renew(design, loans)
        did = lib_ops.update_placed(design)
        did.notes = renewed.notes + did.notes
        return did

    return work


class UpdateAllCommand(electronics_ui.Command):
    """In the schematic's and the board's LIBRARY panels."""

    label = "Update Design from All Libraries"
    tip = "The placed parts get the symbol, the package and the data their library has now; place, name and value stay"
    icon = "elec_update"

    def why(self):
        return "" if electronics_ui.active_design() is not None else electronics_ui.NO_DESIGN

    def run(self):
        obj = electronics_ui.active_design()
        work = _all_new(electronics.read(obj))
        with electronics.edit(obj, self.label) as design:
            did = work(design)
        now = electronics_ui.front()
        if now is not None and hasattr(now[2], "tell"):
            now[2].tell(told(did.notes))


COMMANDS = {
    "Fission180_ElecLibComponent": _command("Create New Component", "A part of your own: symbol, footprint, 3D model, data", "elec_place", "new_component"),
    "Fission180_ElecLibSymbol": _command("Create New Symbol", "A part of your own, its symbol first: type the pins, the box draws itself", "elec_symbol", "new_component"),
    "Fission180_ElecLibFootprint": _command("Create New Footprint", "The part's pads: by the generator, one of the library, or pad by pad", "elec_footprint", "new_footprint"),
    "Fission180_ElecLibPackage": _command("Create New Package", "The part's 3D model: a STEP file, a body of this design, or the generator's", "elec_package", "new_package"),
    "Fission180_ElecLibGenerator": _command("Package Generator", "Footprint and 3D shape from the package's sizes", "elec_package", "generator"),
    "Fission180_ElecLibPin": _command("Pin", "Put a pin by hand", "elec_pin", "pin"),
    "Fission180_ElecLibPinArray": _command("Pin Array", "Several pins, numbered on", "elec_array", "pin_array"),
    "Fission180_ElecLibPadSMD": _command("SMD Pad", "Put pads by hand, numbered on", "elec_pad_smd", "pad", "smd"),
    "Fission180_ElecLibPadSMDArray": _command("SMD Pad Array", "One or two rows of pads", "elec_array", "pad_array", "smd"),
    "Fission180_ElecLibPadPTH": _command("PTH Pad", "Put pads with a plated hole", "elec_pad_pth", "pad", "thru"),
    "Fission180_ElecLibPadPTHArray": _command("PTH Pad Array", "One or two rows of pads with holes", "elec_array", "pad_array", "thru"),
    "Fission180_ElecLibHole": _command("Hole", "A hole without copper, for a peg or a screw", "elec_hole", "pad", "npth"),
    "Fission180_ElecLibAlign": _command("Align Package", "Place and turn the 3D model on the pads", "elec_package", "new_package"),
    "Fission180_ElecLibConnect": _command("Connect", "Which pin goes to which pad", "elec_connect", "connect_pads"),
    "Fission180_ElecLibVariant": _command("New Variant", "The same symbol in another package", "elec_replace", "new_variant"),
    "Fission180_ElecLibPrefix": _command("Prefix", "The letters before the number: R, U, J...", "elec_name", "look_at_row", "Prefix"),
    "Fission180_ElecLibAttribute": _command("Attribute", "Manufacturer, part number, your own fields", "elec_attribute", "look_at_row", "Manufacturer"),
    "Fission180_ElecLibUpdateAll": UpdateAllCommand,
}
