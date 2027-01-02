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
from .find_words import fits
from .i18n import tr, trn

KIND = "elec_library"
MM = 1_000_000
VIEWS = (("symbol", tr("Symbol", about="a part's sign in the schematic")), ("footprint", tr("Footprint")), ("model", tr("3D Model")))
SYMBOL_GRIDS = [("0.1 inch", 2_540_000, 1_270_000), ("50 mil", 1_270_000, 635_000), ("25 mil", 635_000, 127_000)]
PRINT_GRIDS = [("0.5 mm", 500_000, 50_000), ("0.25 mm", 250_000, 50_000), ("0.1 mm", 100_000, 10_000), ("0.05 mm", 50_000, 10_000), ("1.27 mm", 1_270_000, 635_000)]
DRAW_LAYERS = [("F.SilkS", tr("Silkscreen Top")), ("F.Fab", tr("Document Top")), ("F.CrtYd", tr("Courtyard Top")), ("F.Cu", tr("Top", about="side of a circuit board")), ("B.SilkS", tr("Silkscreen Bottom")),
               ("B.Fab", tr("Document Bottom")), ("B.CrtYd", tr("Courtyard Bottom")), ("B.Cu", tr("Bottom", about="side of a circuit board"))]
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
        self.list = self.add_panel(tr("Library"), panels.ListPanel(self))
        self.about = self.add_panel(tr("Part"), panels.PartPanel(self))
        self.pins, self.pads, self.model = panels.PinsPanel(self), panels.PadsPanel(self), panels.ModelPanel(self)
        self.things = QtWidgets.QStackedWidget()
        for one in (self.pins, self.pads, self.model):
            self.things.addWidget(one)
        self.add_panel(tr("Pins"), self.things)
        self.joins = self.add_panel(tr("Connect"), panels.ConnectPanel(self))
        self._late = QtCore.QTimer(self)
        self._late.setSingleShot(True)
        self._late.timeout.connect(self.refresh)
        electronics.watch(self._told)
        mine = next((one for one in lib_ops.entries(self.design, "", tr("In this design")) if one.kind == "part"), None)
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
        words = "" if part is None else part.name if self.is_own() else tr("{name}   Fission 180's own: Edit a Copy to change it", name=part.name)
        self.head.setText(words or tr("No part chosen"))
        self.panels.setTabText(self.panels.indexOf(self.things), {"symbol": tr("Pins"), "footprint": tr("Pads"), "model": tr("3D Model")}[self.view])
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
            raise ValueError(tr("This design is closed."))
        if not bare and self.part is not None and not self.is_own():
            self._refuse()
            raise lib_ops.NotPossible(tr("{name} is one of Fission 180's own parts: edit a copy of it.", name=self.name))
        if not bare and self.part is None:
            raise lib_ops.NotPossible(tr("Choose a part first, or make a new one."))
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
            self.tell(tr("{name} did not work: nothing was changed.", name=name))
        return None

    def _refuse(self):
        """Fission 180's own part: a copy is offered."""
        if self.part is not None:
            self.strip.ask(tr("{name} is one of Fission 180's own parts: they stay as they are.", name=self.name), [(tr("Edit a Copy"), self.edit_copy), (tr("Leave It"), None)])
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
            self.do(tr("Rotate") if name == "R" else tr("Mirror"), lib_ops.move, self.side, keys, turns=int(name == "R"), flip=name == "Y", about=self._middle(keys))
        else:
            step = canvas.grid.fine
            dx, dy = {"Left": (-step, 0), "Right": (step, 0), "Up": (0, -step), "Down": (0, step)}[name]
            self.do(tr("Move"), lib_ops.move, self.side, keys, dx=dx, dy=-dy if self.view == "symbol" else dy)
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
        if keys and self.do(tr("Delete"), lib_ops.delete, self.side, keys) is not None:
            self.canvas.choose([])

    def move_it(self):
        self.canvas.setFocus()
        if not self.is_own():
            return self._refuse()
        return self.canvas.start(tools.MoveTool(self, self.canvas.selection))

    def _menu(self, _x, _y, found):
        mine = self.is_own() or tr("Edit a copy of it first.")
        entries = []
        if found and self.view != "model":
            entries += [(tr("Move") + "\tM", self.move_it, mine), (tr("Rotate") + "\tR", lambda: self._key("R"), mine), (tr("Mirror") + "\tY", lambda: self._key("Y"), mine),
                        (tr("Delete") + "\tDel", self.delete, mine)]
        elif self.view == "symbol":
            entries += [(tr("Pin"), self.pin, mine), (tr("Line"), lambda: self.draw("line"), mine), (tr("Rectangle"), lambda: self.draw("rect"), mine), (tr("Circle"), lambda: self.draw("circle"), mine),
                        (tr("Arc"), lambda: self.draw("arc"), mine), (tr("Polygon Shape"), lambda: self.draw("poly"), mine), (tr("Text"), self.write, mine)]
        elif self.view == "footprint":
            entries += [(tr("SMD Pad") + "\tP", lambda: self.pad("smd"), mine), (tr("PTH Pad"), lambda: self.pad("thru"), mine), (tr("Hole"), lambda: self.pad("npth"), mine), None]
            entries += [(tr("Line"), lambda: self.draw("line"), mine), (tr("Rectangle"), lambda: self.draw("rect"), mine), (tr("Circle"), lambda: self.draw("circle"), mine),
                        (tr("Arc"), lambda: self.draw("arc"), mine), (tr("Text"), self.write, mine)]
        return entries

    def list_menu(self):
        """More, and the menu of the list."""
        entry = self.list.entry()
        part, mine = self.part is not None, self.is_own()
        own = mine or (tr("Fission 180's own parts stay as they are: edit a copy.") if part else tr("Choose a part first."))
        placed = any(lib_ops.entries(self.design, "", tr("In this design")))
        out = [
            (tr("Edit a Copy"), self.edit_copy, part or tr("Choose a part first.")),
            (tr("Rename..."), self.rename_it, own),
            (tr("New Variant..."), self.new_variant, own),
            (tr("Delete from Library"), self.delete_part, own),
        ]
        if entry is not None and entry[0] != "part":
            label = tr("Delete this Symbol") if entry[0] == "symbol" else tr("Delete this Footprint")
            out += [(label, lambda: self.do(tr("Delete"), lambda design: lib_ops.delete_drawing(design, entry[0], entry[1]), bare=True))]
        return out + [
            None, (tr("Place in Schematic"), self.place_it, part or tr("Choose a part first.")),
            (tr("Update Placed"), self.update_placed, own), (tr("Update All from Libraries"), self.update_all),
            None, (tr("Import Library..."), self.import_library), (tr("Import Library Folder..."), lambda: self.import_library(True)),
            (tr("Export as KiCad Library..."), self.export_library, bool(part or placed) or tr("There is no part yet.")),
            None, (tr("Copy to My Library..."), self.to_my_library, own), (tr("Libraries on This Computer..."), self.libraries_window),
        ]

    # -- parts ---------------------------------------------------------------------------------------------
    def ask_name(self, title, words, now, take, ok=tr("OK")):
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
            return [Row(tr("Name"), "text", how["name"], put("name"), hint=tr("As it is called: LM317, USB plug...")),
                    Row(tr("Prefix"), "text", how["prefix"], put("prefix"), hint=tr("The letters before the number: R, C, U, J, Q, D...")),
                    Row(tr("Description"), "text", how["description"], put("description"))]

        def make():
            did = self.step(tr("New Component", about="an electronic part in a library"), lambda design: lib_ops.new_part(design, how["name"], how["prefix"], how["description"]), bare=True)
            self.show_part(did.thing.name, view)
            self.list.choose(did.thing.name)
            self.show_panel(self.things)

        form = self.panels_.LibForm(self, "Fission180ElecLibNew", tr("New Component", about="an electronic part in a library"), rows, make, tr("Make It"))
        form.show_()
        form.box.boxes[0].setFocus()
        return form

    def edit_copy(self):
        part = self.part
        if part is None:
            return self.tell(tr("Choose a part first."))
        taken = {one.name.lower() for shelf in lib_ops.shelves(self.design) for one in shelf.parts}
        name, n = "%s mine" % part.name, 2  # no-tr (a name, kept in the design)
        while name.lower() in taken:
            name, n = "%s mine %d" % (part.name, n), n + 1  # no-tr

        def take(text):
            did = self.step(tr("Edit a Copy"), lambda design: lib_ops.copy_part(design, part.name, text), bare=True)
            self.show_part(did.thing.name)
            self.list.choose(did.thing.name)
            self.show_panel(self.about)

        return self.ask_name(tr("Edit a Copy"), tr("Name of the copy"), name, take, tr("Make Copy"))

    def rename_to(self, text):
        did = self.step("Rename", lib_ops.rename, text, sections=("library", "schematic"))
        self.name = did.thing.name
        self.refresh()

    def rename_it(self):
        return self.ask_name(tr("Rename"), tr("Name"), self.name, self.rename_to)

    def new_variant(self):
        def take(text):
            old = self.name
            did = self.step(tr("New Variant"), lib_ops.new_variant, text)
            self.show_part(did.thing.name, "footprint")
            self.list.choose(did.thing.name)
            self.tell(tr("{name} has the symbol of {other}: choose its package.", name=did.thing.name, other=old))

        return self.ask_name(tr("New Variant"), tr("Name"), "%s, another package" % self.name, take)  # no-tr if self.is_own() else self._refuse()

    def delete_part(self):
        if self.is_own():
            did = self.do(tr("Delete from Library"), lib_ops.delete_part)
            if did is not None:
                self.show_part(None)
        else:
            self._refuse()

    def add_attribute(self):
        def take(text):
            if not text.strip():
                raise ValueError(tr("The field needs a name."))
            self.step("Attribute", lib_ops.set_info, text.strip(), "-")
            self.about.look(text.strip())

        return self.ask_name(tr("Add Attribute"), tr("Name of the field"), "", take)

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
            return self.tell(tr("Choose a part first."))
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
        return self.do(tr("Update Placed"), lambda design: lib_ops.update_placed(design, [self.name]), bare=True, sections=None)

    def update_all(self):
        return self.do(tr("Update Design from All Libraries"), _all_new(self.design), bare=True, sections=None)

    # -- the symbol ----------------------------------------------------------------------------------------
    def _tool(self, view, make):
        """The tool `make()` in the view it belongs to."""
        if self.part is None:
            return self.tell(tr("Choose a part first, or make a new one."))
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
            self.do(tr("Pin"), lib_ops.add_pin, at=(x, -y), angle=angle(turns), unit=self.symbol_unit)

        def ghost(x, y, turns):
            symbol = self.symbol
            number = lib_ops.next_number(p.number for p in symbol.pins)
            alone = m.Symbol(pins=[m.Pin(number=number, name="~", x=x, y=-y, angle=angle(turns))])
            return lib_draw.symbol_items(alone)

        return self._tool("symbol", lambda: tools.PutTool(self, tr("Pin"), tr("Click where a wire will end; R turns it. In the table the box draws itself"), make, ghost))

    def pin_array(self):
        how = {"count": 8, "first": "", "kind": "passive", "side": "left"}
        kinds, sides = self.panels_.KINDS, self.panels_.SIDES
        if not self.is_own():
            return self._refuse()

        def rows():
            return [Row(tr("Count"), "number", how["count"], lambda v: how.__setitem__("count", int(v))),
                    Row(tr("First number"), "text", how["first"] or lib_ops.next_number(p.number for p in self.symbol.pins), lambda v: how.__setitem__("first", v)),
                    Row(tr("Kind"), "choice", how["kind"], lambda v: how.__setitem__("kind", v), [(value, text) for text, value in kinds]),
                    Row(tr("Side"), "choice", how["side"], lambda v: how.__setitem__("side", v), [(value, text) for text, value in sides])]

        def work(design, name):
            if not 1 <= how["count"] <= 200:
                raise lib_ops.NotPossible(tr("Between 1 and 200 pins."))
            did, number = sch_ops.Did(), how["first"]
            for _n in range(how["count"]):
                did.added += lib_ops.add_pin(design, name, number, kind=how["kind"], side=how["side"]).added
                number = lib_ops.next_number([did.added[-1].number])
            return did

        self.show_view("symbol")
        return self.panels_.LibForm(self, "Fission180ElecLibPinArray", tr("Pin Array"), rows, lambda: self.step(tr("Pin Array"), work)).show_()

    def redraw_box(self):
        return self.do(tr("Draw Box Again"), lib_ops.redraw_box)

    # -- the footprint -------------------------------------------------------------------------------------
    def new_footprint(self):
        """Create New Footprint: by the generator, one that is there, or pad by pad."""
        if self.part is None:
            return self.new_component("footprint")
        if not self.is_own():
            return self._refuse()
        self.show_view("footprint")
        self.show_panel(self.things)
        return self.strip.ask(tr("The footprint of {name}:", name=self.name), [(tr("Package Generator"), self.generator), (tr("One of the Library"), self.existing_footprint), (tr("Pad by Pad"), lambda: self.pad("smd"))])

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
            return self.tell(tr("Choose a part first, or make a new one."))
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

        return self._for_own(lambda: self.panels_.ChooseWindow(self, tr("Footprint from the Library"), rows, scene, use, now=self.part.footprint).show_())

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
            self.do(tr("Pad") if kind != "npth" else tr("Hole"), lib_ops.add_pad, x, y, kind=kind, angle=90 * turns, **how)

        def ghost(x, y, turns):
            footprint = self.footprint
            number = "" if kind == "npth" else lib_ops.next_number(p.number for p in footprint.pads) if footprint is not None else "1"
            try:
                return lib_draw.footprint_items(m.Footprint(pads=[one(x, y, turns, number)]))
            except lib_ops.NotPossible:
                return []

        names = {"smd": tr("SMD Pad"), "thru": tr("PTH Pad"), "npth": tr("Hole")}
        return self._tool("footprint", lambda: tools.PutTool(self, names[kind], tr("Click where it goes; R turns it. Its size: the panel on the right"), make, ghost))

    def pad_array(self, kind="smd"):
        base = self.pad_how[kind]
        how = {"count": 4, "pitch": 1_270_000 if kind == "smd" else 2_540_000, "rows": 1, "row_gap": 5_400_000 if kind == "smd" else 2_540_000,
               "order": "round" if kind == "smd" else "zigzag", "down": True, "number": "", "x": 0, "y": 0, "width": base["width"], "height": base["height"], "drill": base.get("drill", 0)}

        def put(key, sign=1):
            return lambda value: how.__setitem__(key, value if sign == 1 else -value)

        def rows():
            first = how["number"] or lib_ops.next_number(p.number for p in (self.footprint.pads if self.footprint is not None else ()))
            out = [
                Row(tr("Rows", about="rows of pins or pads"), "choice", how["rows"], put("rows"), [(1, tr("One", about="number of rows")), (2, tr("Two", about="number of rows"))]), Row(tr("Pads in a row"), "number", how["count"], lambda v: how.__setitem__("count", int(v))),
                Row(tr("Pitch", about="distance between two pins or pads"), "length", how["pitch"], put("pitch")),
            ]
            if how["rows"] == 2:
                out += [Row(tr("Between the rows"), "length", how["row_gap"], put("row_gap"), hint=tr("From the middle of one row to the middle of the other")),
                        Row(tr("Numbers"), "choice", how["order"], put("order"), [("round", tr("Down one, up the other (IC)")), ("zigzag", tr("From row to row (header)"))])]
            out += [Row(tr("Rows run"), "choice", how["down"], put("down"), [(True, tr("Down")), (False, tr("To the right"))]), Row(tr("First number"), "text", first, put("number")),
                    Row(tr("Pad width"), "length", how["width"], put("width")), Row(tr("Pad height"), "length", how["height"], put("height"))]
            if kind == "thru":
                out.append(Row(tr("Hole"), "length", how["drill"], put("drill")))
            return out + [Row(tr("Middle X"), "length", how["x"], put("x")), Row(tr("Middle Y"), "length", -how["y"], put("y", -1))]

        def make():
            given = dict(how, kind=kind)
            if kind == "thru" and how["height"] != how["width"]:
                given["shape"] = "oval"
            self.step(tr("Pad Array"), lib_ops.pad_row, given.pop("count"), given.pop("pitch"), **given)

        def open_():
            self.show_view("footprint")
            title = tr("SMD Pad Array") if kind == "smd" else tr("PTH Pad Array")
            return self.panels_.LibForm(self, "Fission180ElecLibPadArray", title, rows, make).show_()

        return self._for_own(open_)

    def outline(self):
        footprint = self.footprint
        box = lib_ops.pads_box(footprint) if footprint is not None else None
        if box is None:
            return self.tell(tr("There are no pads yet: put them first."))
        have = [board_ops.graphic_box(one, texts=False) for one in footprint.graphics if one.layer == "F.Fab" and one.kind not in ("text", "textbox")]
        have = [one for one in have if one]
        old = (min(b[0] for b in have), min(b[1] for b in have), max(b[2] for b in have), max(b[3] for b in have)) if have else box
        line = 100_000 if have else 0
        how = {"width": old[2] - old[0] - line, "length": old[3] - old[1] - line, "yard": 250_000, "silk": True}

        def put(key):
            return lambda value: how.__setitem__(key, value)

        def rows():
            return [Row(tr("Body, across"), "length", how["width"], put("width"), hint=tr("The part's body as the data sheet has it")), Row(tr("Body, down"), "length", how["length"], put("length")),
                    Row(tr("Courtyard, further out"), "length", how["yard"], put("yard")), Row(tr("Silkscreen, with a mark at pad 1"), "bool", how["silk"], put("silk"))]

        return self._for_own(lambda: self.panels_.LibForm(self, "Fission180ElecLibOutline", tr("Outline"), rows, lambda: self.step("Outline", lib_ops.draw_outline, **how)).show_())

    def courtyard(self):
        return self.do(tr("Courtyard"), lib_ops.draw_courtyard)

    # -- lines and texts -----------------------------------------------------------------------------------
    def draw(self, kind):
        """Line, Rectangle, Circle, Arc, Polygon: on the symbol, or on the footprint's silkscreen (another layer: in the panel)."""
        names = {"line": tr("Line"), "poly": tr("Polygon Shape"), "rect": tr("Rectangle"), "circle": tr("Circle"), "arc": tr("Arc")}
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

        hint = "" if kind not in ("line", "poly") else tr("Click the points; double click or Enter ends it")
        return self._tool(view, lambda: ShapeTool(self, kind, names[kind], make, hint))

    def write(self):
        view = "symbol" if self.view == "symbol" else "footprint"

        def make(x, y, turns):
            def take(words):
                if not words.strip():
                    return tr("A text needs at least one character.")
                size = 1_270_000 if view == "symbol" else 1_000_000
                style = m.TextStyle(height=size, width=0 if view == "symbol" else size, thickness=0 if view == "symbol" else 150_000, justify="left")
                one = m.Graphic("text", [(x, -y if view == "symbol" else y)], text=words, style=style, angle=(90 * turns) % 360, layer="" if view == "symbol" else "F.SilkS")
                return None if self.do(tr("Text"), lib_ops.add_graphic, view, one) is not None else tr("That did not work.")

            self.canvas.ask(x, y, "", take, width=200, hint=tr("Text"))

        return self._tool(view, lambda: tools.PutTool(self, tr("Text"), tr("Click where the text begins; R turns it"), make, lambda *_: []))

    def graphic_rows(self, owner, places):
        """The rows for chosen lines and texts."""
        many = [owner.graphics[n] for n in places if n < len(owner.graphics)]
        mine, shared = self.is_own(), self.panels_.shared
        side = self.side

        def put(key):
            return (lambda value: self.step("Drawing", lib_ops.set_graphic, side, places, **{key: value})) if mine else None

        rows = []
        if len(many) == 1 and many[0].kind == "text":
            rows.append(Row(tr("Text"), "text", many[0].text, put("text")))
        else:
            rows.append(Row(tr("Line width"), "length", shared(one.width for one in many), put("width")))
        if side == "footprint":
            layers = list(DRAW_LAYERS)
            now = shared(one.layer for one in many)
            if now is not MIXED and now not in dict(layers):
                layers.append((now, now))
            rows.append(Row(tr("Layer"), "choice", now, put("layer"), layers))
        if all(one.kind in ("rect", "circle", "poly") for one in many):
            fills = [("", tr("Empty", about="a drawn shape that is not filled")), ("solid", tr("Filled", about="a drawn shape: its inside is filled"))] + ([("background", tr("Light, like the box"))] if side == "symbol" else [])
            rows.append(Row(tr("Inside", about="how a shape is filled"), "choice", shared(one.fill for one in many), put("fill"), fills))
        return rows

    # -- the 3D model --------------------------------------------------------------------------------------
    def new_package(self):
        """Create New Package: the 3D model of the part."""
        if self.part is None:
            return self.tell(tr("Choose a part first, or make a new one."))
        self.show_view("model")
        return self.show_panel(self.things)

    def model_from_file(self, path=None):
        if not self.is_own():
            return self._refuse()
        if not path:
            path, _kind = QtWidgets.QFileDialog.getOpenFileName(self, tr("3D Model from a STEP File"), "", tr("STEP (*.step *.stp *.STEP *.STP)"))
        if not path:
            return None
        name = self.name
        try:
            shape, colours = electronics_library.read_step(path)
            electronics_library.set_shape(self.obj, name, shape, colours, os.path.basename(path), tr("from a STEP file"))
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
            electronics_library.set_shape(self.obj, self.name, shape, colours, one.Label, tr("a body of this design, as it was then"))
            self._model_set()

        if body is not None:
            return use(body.Name)
        if not found:
            return self.tell(tr("There is no body in this design yet: model one in the Design workspace, z up."))

        def rows(text):
            return [(one.Name, label, "") for label, one in found if fits(text, label)]

        return self.panels_.ChooseWindow(self, tr("3D Model from a Body"), rows, None, use).show_()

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

        return self.do(tr("3D Model"), work)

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
        return self.do(tr("Align Package"), lib_ops.set_model, offset=offset)

    def model_to_middle(self):
        if self.models is None or self.models.box is None:
            return self.tell(tr("There is no 3D model yet."))
        now, box = self.footprint.models[0].offset, self.models.box
        wanted = lib_ops.first_offset(box, self.footprint)
        return self.step(tr("Align Package"), lib_ops.set_model, offset=[a + b for a, b in zip(now, wanted)])

    # -- pins to pads --------------------------------------------------------------------------------------
    def connect_pads(self):
        """Connect: pins and pads side by side; click the pads one after the other."""
        if self.part is None:
            return self.tell(tr("Choose a part first."))
        self.show_panel(self.joins)
        if not self.is_own():
            return self._refuse()
        if self.footprint is None or not self.footprint.pads:
            return self.tell(tr("It has no footprint with pads yet."))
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
            return tr("Mark a pin in the table, then click its pad")
        name = next((pin.name for pin in self.symbol.pins if pin.number == number), "~")
        pin = number if name == "~" else "%s (%s)" % (number, name)
        return tr("Click the pad of pin {pin}; Shift: a further pad for it", pin=pin)

    def connect_pad(self, index, further=False):
        number, pad = self.joins.current(), self.footprint.pads[index].number
        if number is None or not pad:
            return
        pads = lib_ops.connections(self.part, self.symbol, self.footprint).get(number, []) if further else []
        pads = [one for one in pads if one != pad] if pad in pads and further else pads + [pad]
        if self.do(tr("Connect"), lib_ops.connect, number, pads) is not None and not further:
            self._next_open_after(number)

    def _next_open_after(self, number):
        gone = [text for serious, text in lib_ops.gaps(self.design, self.part) if serious]
        if gone:
            self._next_open()
        else:
            self.joins.go_to(number)

    def connect_by_name(self):
        return self.do(tr("Connect by Name"), lib_ops.connect_by_name)

    # -- files ---------------------------------------------------------------------------------------------
    def notes_window(self, title, notes):
        if notes:
            self.panels_.NotesWindow(self, title, notes).show_()

    def import_library(self, folder=False, path=None):
        """KiCad's .kicad_sym, .kicad_mod, .pretty or a folder of them, EAGLE's .lbr, a part website's zip: a person's own copy."""
        if path is None and folder:
            path = QtWidgets.QFileDialog.getExistingDirectory(self, tr("Import Library Folder"))
        elif path is None:
            path, _kind = QtWidgets.QFileDialog.getOpenFileName(self, tr("Import Library"), "", tr("Libraries of KiCad and EAGLE, zip files of part websites (*.kicad_sym *.kicad_mod *.lib *.lbr *.zip)"))
        if not path:
            return None
        try:
            opened, notes = electronics_library.open_files(path)
        except ValueError as exc:
            self.tell(str(exc))
            return None
        return self.panels_.ImportWindow(self, opened, notes, os.path.basename(path)).show_()

    def export_library(self, folder=None):
        own = [one.name for one in lib_ops.entries(self.design, "", tr("In this design")) if one.kind == "part"]
        choices = ([("this", tr("{name} alone", name=self.name))] if self.name else []) + ([("own", trn("All {n} of this design's own", "All {n} of this design's own", len(own)))] if own else [])
        how = {"which": choices[0][0], "name": lib_ops.clean(self.obj.Label).replace(" ", "_") or "library"}

        def put(key):
            return lambda value: how.__setitem__(key, value)

        def rows():
            return [Row(tr("Which"), "choice", how["which"], put("which"), choices), Row(tr("Library name"), "text", how["name"], put("name")),
                    Row("", "info", tr("A .kicad_sym file, a .pretty folder and the 3D models as STEP files. License and source go along."))]

        def make():
            place = folder or QtWidgets.QFileDialog.getExistingDirectory(self, tr("Export to Folder"))
            if not place:
                raise ValueError(tr("No folder was chosen."))
            there = os.path.join(place, electronics_library.export_name(how["name"]) + ".kicad_sym")
            if os.path.exists(there) and how.get("asked") != there:
                how["asked"] = there
                raise ValueError(tr("{file} is in that folder already. Give this library another name, or export once more to replace that one.", file=os.path.basename(there)))
            files, notes = electronics_library.export(self.obj, [self.name] if how["which"] == "this" else own, place, how["name"])
            self.notes_window(tr("Exported"), [trn("{n} file is in {folder}.", "{n} files are in {folder}.", len(files), folder=place)] + notes)

        return self.panels_.LibForm(self, "Fission180ElecLibExport", tr("Export as KiCad Library"), rows, make, tr("Export...")).show_()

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

    label = tr("Update Design from All Libraries")
    tip = tr("The placed parts get the symbol, the package and the data their library has now; place, name and value stay")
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
    "Fission180_ElecLibComponent": _command(tr("Create New Component"), tr("A part of your own: symbol, footprint, 3D model, data"), "elec_place", "new_component"),
    "Fission180_ElecLibSymbol": _command(tr("Create New Symbol"), tr("A part of your own, its symbol first: type the pins, the box draws itself"), "elec_symbol", "new_component"),
    "Fission180_ElecLibFootprint": _command(tr("Create New Footprint"), tr("The part's pads: by the generator, one of the library, or pad by pad"), "elec_footprint", "new_footprint"),
    "Fission180_ElecLibPackage": _command(tr("Create New Package"), tr("The part's 3D model: a STEP file, a body of this design, or the generator's"), "elec_package", "new_package"),
    "Fission180_ElecLibGenerator": _command(tr("Package Generator"), tr("Footprint and 3D shape from the package's sizes"), "elec_package", "generator"),
    "Fission180_ElecLibPin": _command(tr("Pin"), tr("Put a pin by hand"), "elec_pin", "pin"),
    "Fission180_ElecLibPinArray": _command(tr("Pin Array"), tr("Several pins, numbered on"), "elec_array", "pin_array"),
    "Fission180_ElecLibPadSMD": _command(tr("SMD Pad"), tr("Put pads by hand, numbered on"), "elec_pad_smd", "pad", "smd"),
    "Fission180_ElecLibPadSMDArray": _command(tr("SMD Pad Array"), tr("One or two rows of pads"), "elec_array", "pad_array", "smd"),
    "Fission180_ElecLibPadPTH": _command(tr("PTH Pad"), tr("Put pads with a plated hole"), "elec_pad_pth", "pad", "thru"),
    "Fission180_ElecLibPadPTHArray": _command(tr("PTH Pad Array"), tr("One or two rows of pads with holes"), "elec_array", "pad_array", "thru"),
    "Fission180_ElecLibHole": _command(tr("Hole"), tr("A hole without copper, for a peg or a screw"), "elec_hole", "pad", "npth"),
    "Fission180_ElecLibAlign": _command(tr("Align Package"), tr("Place and turn the 3D model on the pads"), "elec_package", "new_package"),
    "Fission180_ElecLibConnect": _command(tr("Connect"), tr("Which pin goes to which pad"), "elec_connect", "connect_pads"),
    "Fission180_ElecLibVariant": _command(tr("New Variant"), tr("The same symbol in another package"), "elec_replace", "new_variant"),
    "Fission180_ElecLibPrefix": _command(tr("Prefix"), tr("The letters before the number: R, U, J..."), "elec_name", "look_at_row", "Prefix"),
    "Fission180_ElecLibAttribute": _command(tr("Attribute"), tr("Manufacturer, part number, your own fields"), "elec_attribute", "look_at_row", "Manufacturer"),
    "Fission180_ElecLibUpdateAll": UpdateAllCommand,
}
