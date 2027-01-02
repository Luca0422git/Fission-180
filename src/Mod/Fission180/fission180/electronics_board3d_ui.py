# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 3D PCB tab's commands (docs/fission180/parity/electronics.md, section 6) and Create PCB: the window side of
electronics_board3d.py and electronics_sketch.py.

Create Associative / Independent PCB  a sketch or a flat face becomes the board's outline, linked or copied
Link to 2D PCB                        the same for the board there is already; Break Link in the same dialog
Push to 2D PCB                        opens the 2D board (it has followed already: nothing to push)
Move / Flip 3D PCB Component          the parts picked in the 3D view; the footprints go along
PCB Hole                              a hole for a screw, by its place from the board's lower left corner
3D PCB Settings                       the folder of KiCad's 3D models, small vias"""

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, commands, components, electronics, electronics_board3d, electronics_sketch, electronics_ui, taskui, warn
from .compat import QtCore, QtWidgets
from .ecad import board_ops, outline
from .i18n import tjoin, tr

MM = 1_000_000
PICK_PART = tr("Click a part of the board in the 3D view first.")


def _design():
    return electronics_ui.active_design()


def _no_board():
    obj = _design()
    if obj is None:
        return electronics_ui.NO_DESIGN
    return "" if electronics_board3d.component(obj) is not None else tr("Make the 3D board first: 3D PCB.")


# ---------------------------------------------------------------------------------------------- what is picked
def part_around(obj):
    """The part of a board (a component) an object picked in the 3D view or the browser belongs to, or None."""
    part = obj if components.is_component(obj) else components.container_of(obj)
    for _ in range(20):
        if part is None:
            return None
        if electronics_board3d.footprint_at(part) is not None:
            return part
        part = part.getParentGeoFeatureGroup()
    return None


def picked_parts(doc):
    found = []
    for sel in Gui.Selection.getSelectionEx(doc.Name, 0):
        for obj in _along(sel):
            part = part_around(obj)
            if part is not None and part not in found:
                found.append(part)
    return found


def _along(sel):
    """The object of a pick and what its path names, the innermost last."""
    out = [sel.Object]
    for name in sel.SubElementNames or ():
        for piece in name.split("."):
            obj = sel.Object.Document.getObject(piece) if piece else None
            if obj is not None:
                out.append(obj)
    return out


def _outline_picks(doc):
    """[(label, object, face name or "")] what is picked now and can be an outline."""
    out = []
    for sel in Gui.Selection.getSelectionEx(doc.Name, 0):
        whole = [one for one in _along(sel) if electronics_sketch.is_sketch(one)]
        if whole:
            out.append((whole[-1].Label, whole[-1], ""))
            continue
        for name in sel.SubElementNames or ():
            short = name.split(".")[-1]
            inside = [one for one in _along(sel) if hasattr(one, "Shape") and one.TypeId != "App::Part"]
            if short.startswith("Face") and inside:
                body = bodies.body_of(inside[-1]) or inside[-1]
                face = bodies.global_shape(body).getElement(short)
                if face.Surface.TypeId == "Part::GeomPlane":
                    out.append((tr("{face} of {body}", face=short, body=body.Label), body, short))
    return out


class _Picks:
    """Clicks in the 3D view while a dialog is open."""

    def __init__(self, panel):
        self.panel = panel
        Gui.Selection.addObserver(self)

    def addSelection(self, *_args):
        QtCore.QTimer.singleShot(0, self.told)

    def told(self):
        try:
            if self.panel is not None:
                self.panel.picked()
        except RuntimeError:
            pass
        except Exception as exc:
            warn("board outline: %s" % exc)

    def stop(self):
        self.panel = None
        Gui.Selection.removeObserver(self)


# ------------------------------------------------------------------------------------------------- Create PCB
class CreatePCBPanel(taskui.Panel):
    title = tr("Create PCB")
    icon = "elec_outline_link"
    last = None

    def __init__(self, doc, obj=None, linked=True):
        super().__init__(doc, tr("Create PCB"))
        CreatePCBPanel.last = self
        self.obj = obj
        self.outline = QtWidgets.QComboBox()
        self.outline.setObjectName("Fission180PCBOutline")
        self.outline.setToolTip(tr("Click a sketch or a flat face in the 3D view, or choose a sketch here. Closed curves inside it become cut-outs."))
        self.found, self.drawn = [], {}
        for sketch in doc.findObjects("Sketcher::SketchObject"):
            if not electronics_sketch.problem(sketch):
                self._offer(sketch.Label, sketch, "")
        self.layout.addRow(tr("Outline"), self.outline)
        self.kind = QtWidgets.QComboBox()
        self.kind.setObjectName("Fission180PCBKind")
        self.kind.addItem(tr("Associative (follows the sketch)"), True)
        self.kind.addItem(tr("Independent (a copy)"), False)
        self.kind.setCurrentIndex(0 if linked else 1)
        self.layout.addRow(tr("Type"), self.kind)
        self.thickness = taskui.DistanceField(self._thickness(), "mm")
        self.layout.addRow(tr("Thickness"), self.thickness.widget)
        if obj is not None and electronics_sketch.linked(obj) is not None:
            self.unlink = QtWidgets.QPushButton(tr("Break Link to {sketch}", sketch=electronics_sketch.linked(obj).Label))
            self.unlink.setObjectName("Fission180PCBUnlink")
            self.unlink.clicked.connect(self._break)
            self.layout.addRow("", self.unlink)
        self.finish_layout()
        self.picks = _Picks(self)
        self.picked()
        if not self.found:
            self.message.setText(tr("Click a flat face, or cancel and draw the outline as a sketch first."))

    def _thickness(self):
        return electronics.read(self.obj).board.thickness / MM if self.obj is not None else 1.6

    def _offer(self, label, thing, face):
        for n, (one, name) in enumerate(self.found):
            if one is thing and name == face:
                return n
        self.found.append((thing, face))
        self.outline.addItem(label)
        return len(self.found) - 1

    def picked(self):
        for label, thing, face in _outline_picks(self.doc):
            self.outline.setCurrentIndex(self._offer(label, thing, face))
            self.message.setText(electronics_sketch.problem(thing) if not face else "")

    def feature(self):
        return None

    def _break(self):
        electronics_sketch.unlink(self.obj)
        self._finish()

    def accept(self):
        self._timer.stop()
        index = self.outline.currentIndex()
        if index < 0:
            self.message.setText(tr("⚠ Click a sketch or a flat face for the board's outline."))
            return False
        thing, face = self.found[index]
        try:
            if face:  # (what is made here stays for the next OK when this one is refused)
                if (thing.Name, face) not in self.drawn:
                    self.drawn[thing.Name, face] = electronics_sketch.sketch_of_face(thing, face)
                    self.doc.recompute([self.drawn[thing.Name, face]])
                sketch = self.drawn[thing.Name, face]
            else:
                sketch = thing
            why = electronics_sketch.problem(sketch)
            if why:
                raise electronics_sketch.OutlineError(why)
            obj = self.obj = self.obj or _new_design(self.doc)
            thick = round(self.thickness.value() * MM)
            with electronics.edit(obj, "Create PCB") as design:
                if thick != design.board.thickness:
                    board_ops.set_thickness(design, thick)
            (electronics_sketch.link if self.kind.currentData() else electronics_sketch.copy)(obj, sketch)
        except ValueError as exc:
            self.message.setText("⚠ %s" % str(exc))
            return False
        self._finish()
        electronics_ui.show_board3d(obj)
        return True

    def _finish(self):
        self.cleanup()
        taskui._end_transaction(self.doc)
        self._close()

    def cleanup(self):
        self.picks.stop()
        super().cleanup()


def _new_design(doc):
    have = {one.Label for one in electronics.designs(doc)}
    return electronics.create(doc, next(n for n in ["Electronics"] + ["Electronics %d" % k for k in range(2, 999)] if n not in have))  # no-tr


def create_pcb(linked=True, obj=None):
    doc = App.ActiveDocument
    if doc is None or not electronics_ui._finish_open():
        return None
    panel = CreatePCBPanel(doc, obj, linked)
    Gui.Control.showDialog(panel)
    return panel


# --------------------------------------------------------------------------------------------- 3D PCB Settings
class SettingsPanel(taskui.Panel):
    title = tr("3D PCB Settings")
    icon = "elec_settings"
    last = None

    def __init__(self, doc, obj):
        super().__init__(doc, tr("3D PCB Settings"))
        SettingsPanel.last = self
        self.obj = obj
        design = electronics.read(obj)
        self.folder = QtWidgets.QLineEdit(electronics_board3d.model_folder())
        self.folder.setObjectName("Fission180PCBModelFolder")
        self.folder.setPlaceholderText(tr("where KiCad's 3dmodels folder is"))
        self.folder.setToolTip(tr("Parts from KiCad's libraries name their 3D models as files in this folder. Fission 180's own parts need none."))
        choose = QtWidgets.QPushButton(tr("Choose..."))
        choose.clicked.connect(self._choose)
        box = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.folder, 1)
        row.addWidget(choose)
        self.layout.addRow(tr("3D models"), box)
        self.look = QtWidgets.QCheckBox(tr("Traces, pads and print"))
        self.look.setObjectName("Fission180PCBPrint")
        self.look.setToolTip(tr("A picture on both sides of the board, not bodies: it costs nothing, and is not exported"))
        self.look.setChecked(not design.link.options.get("plain"))
        self.layout.addRow(tr("Show"), self.look)
        self.vias = QtWidgets.QCheckBox(tr("Holes of small vias"))
        self.vias.setObjectName("Fission180PCBVias")
        self.vias.setToolTip(tr("Vias with a hole under 0.5 mm are left out of the board's body, which keeps it light"))
        self.vias.setChecked(bool(design.link.options.get("vias")))
        self.layout.addRow("", self.vias)
        self.copper = QtWidgets.QCheckBox(tr("Copper as bodies"))
        self.copper.setObjectName("Fission180PCBCopper")
        self.copper.setToolTip(tr("Traces and pours as thin bodies: for a picture, or to measure to them. Slow on a big board."))
        self.copper.setChecked(design.link.copper)
        self.layout.addRow("", self.copper)
        notes = electronics_board3d.notes(obj)
        if notes:
            what = QtWidgets.QLabel(tjoin("\n", notes))
            what.setObjectName("Fission180PCBNotes")
            what.setWordWrap(True)
            self.layout.addRow(tr("Missing"), what)
        self.finish_layout()

    def _choose(self):
        path = QtWidgets.QFileDialog.getExistingDirectory(Gui.getMainWindow(), tr("Folder of the 3D models"), self.folder.text())
        if path:
            self.folder.setText(path)

    def feature(self):
        return None

    def accept(self):
        self._timer.stop()
        electronics_board3d.set_model_folder(self.folder.text().strip())
        with electronics.edit(self.obj, "3D PCB Settings", ["design"]) as design:
            electronics_board3d.shows(design, [name for name, box in (("print", self.look), ("vias", self.vias), ("copper", self.copper)) if box.isChecked()])
        self.cleanup()
        taskui._end_transaction(self.doc)
        self._close()
        electronics_ui.show_board3d(self.obj)
        return True


# ------------------------------------------------------------------------------------------------- PCB Hole
class HolePanel(taskui.Panel):
    title = tr("PCB Hole")
    icon = "elec_hole"
    last = None

    def __init__(self, doc, obj):
        super().__init__(doc, tr("PCB Hole"))
        HolePanel.last = self
        self.obj, self.uid = obj, ""
        x, y = self._start()
        self.x = taskui.DistanceField(x, "mm", self._changed)
        self.y = taskui.DistanceField(y, "mm", self._changed)
        self.diameter = taskui.DistanceField(3.2, "mm", self._changed)
        self.ring = taskui.DistanceField(0.0, "mm", self._changed)
        for label, field, name, tip in (
            ("X", self.x, "X", tr("From the board's origin, its lower left corner when it was made")),
            ("Y", self.y, "Y", tr("From the board's origin, its lower left corner when it was made")),
            (tr("Diameter"), self.diameter, "Diameter", tr("3.2 mm for an M3 screw, 2.7 for M2.5, 2.2 for M2")),
            (tr("Copper ring"), self.ring, "Ring", tr("Outer diameter of a ring of copper; 0: a bare hole")),
        ):
            widget = field.widget
            widget.setObjectName("Fission180PCBHole" + name)
            widget.setToolTip(tip)
            self.layout.addRow(label, widget)
        self.finish_layout()
        self._changed()

    def _start(self):
        """Where the board was clicked, else its middle."""
        board = electronics_board3d.component(self.obj)
        place = board.getGlobalPlacement().inverse()
        for sel in Gui.Selection.getSelectionEx(self.doc.Name, 0):
            if board in _along(sel) and sel.PickedPoints:
                p = place.multVec(sel.PickedPoints[0])
                return round(p.x, 2), round(p.y, 2)
        design = electronics.read(self.obj)
        box = board_ops.join_boxes(outline.box(one) for one in outline.loops(design.board))
        p = electronics_board3d.spot(design, (box[0] + box[2]) / 2, (box[1] + box[3]) / 2) if box else App.Vector()
        return round(p.x, 2), round(p.y, 2)

    def feature(self):
        return None

    def _changed(self, *_args):
        self.schedule()

    def _tick(self):
        try:
            self._put()
        except Exception as exc:
            warn("PCB Hole: %s" % exc)

    def _put(self):
        try:
            with electronics.edit(self.obj, "PCB Hole", ["board", "board_footprints"]) as design:
                if self.uid:
                    board_ops.delete(design, [self.uid])
                x, y = electronics_board3d.board_point(design, App.Vector(self.x.value(), self.y.value(), 0))
                self.uid = board_ops.add_mounting_hole(design, x, y, round(self.diameter.value() * MM), round(self.ring.value() * MM))[0]
        except ValueError as exc:
            self.message.setText("⚠ %s" % str(exc))
            return False
        self.message.setText("")
        return True

    def accept(self):
        self._timer.stop()
        if not self._put():
            return False
        self.cleanup()
        taskui._end_transaction(self.doc)
        self._close()
        electronics_board3d.paint(self.doc)
        return True


# --------------------------------------------------------------------------------------------------- commands
def _dialog(make):
    if electronics_ui._finish_open():
        Gui.Control.showDialog(make())


class AssociativeCommand(electronics_ui.Command):
    label = tr("Create Associative PCB")
    tip = tr("A circuit board whose outline follows a sketch: change the sketch and the board changes")
    icon = "elec_outline_link"

    def run(self):
        create_pcb(True)


class IndependentCommand(electronics_ui.Command):
    label = tr("Create Independent PCB")
    tip = tr("A circuit board with a sketch's outline as it is now; later changes of the sketch do not reach it")
    icon = "elec_board_shape"

    def run(self):
        create_pcb(False)


class LinkCommand(electronics_ui.Command):
    label = tr("Link to 2D PCB")
    tip = tr("The board's outline follows a sketch or a flat face; or break that link")
    icon = "elec_outline_link"

    def why(self):
        return "" if _design() is not None else electronics_ui.NO_DESIGN

    def run(self):
        create_pcb(True, _design())


class AgainCommand(electronics_ui.Command):
    label = tr("Re-associate Derived Outline")
    tip = tr("The board's outline follows the sketch again whose link was broken")
    icon = "elec_outline_link"

    def why(self):
        obj = _design()
        if obj is None:
            return electronics_ui.NO_DESIGN
        return "" if electronics_sketch.before(obj) is not None else tr("No link of this board to a sketch was broken.")

    def run(self):
        sketch = electronics_sketch.link_again(_design())
        commands.tell(tr("The board's outline follows {sketch} again.", sketch=sketch.Label))


class PushCommand(electronics_ui.Command):
    label = tr("Push to 2D PCB")
    tip = tr("Show the 2D board: it has followed already what was moved here")
    icon = "elec_push2d"

    def why(self):
        return electronics_ui.no_pcb() or ("" if _design() is not None else electronics_ui.NO_DESIGN)

    def run(self):
        electronics_ui.open_editor("elec_pcb")


class MoveCommand(electronics_ui.Command):
    label = tr("Move 3D PCB Component")
    tip = tr("Move or turn the picked parts on the board; the 2D board and its traces follow")
    icon = "elec_part_move"

    def why(self):
        return _no_board()

    def run(self):
        found = picked_parts(App.ActiveDocument)
        if not found:
            return commands.tell(PICK_PART)
        from . import component_move_ui

        component_move_ui.start(found)


class FlipCommand(electronics_ui.Command):
    label = tr("Flip 3D PCB Component")
    tip = tr("Put the picked parts on the other side of the board, in place")
    icon = "elec_part_flip"

    def why(self):
        return _no_board()

    def run(self):
        found = picked_parts(App.ActiveDocument)
        if not found:
            return commands.tell(PICK_PART)
        flip(found)


def flip(parts):
    """These parts (components) to the other side of their boards, each about its own place. One undo step."""
    owners = {}
    for part in parts:
        obj, uid = electronics_board3d.footprint_at(part)
        owners.setdefault(obj.Name, (obj, []))[1].append(uid)
    for obj, uids in owners.values():
        with electronics.edit(obj, tr("Flip 3D PCB Component"), electronics_board3d.BOARD) as design:
            for uid in uids:
                board_ops.flip(design, [uid])


class HoleCommand(electronics_ui.Command):
    label = tr("PCB Hole")
    tip = tr("A hole through the board for a screw, in 3D and on the 2D board")
    icon = "elec_hole"

    def why(self):
        return _no_board()

    def run(self):
        _dialog(lambda: HolePanel(App.ActiveDocument, _design()))


class SettingsCommand(electronics_ui.Command):
    label = tr("3D PCB Settings")
    tip = tr("Where the parts' 3D models are, and what the 3D board shows")
    icon = "elec_settings"

    def why(self):
        return "" if _design() is not None else electronics_ui.NO_DESIGN

    def run(self):
        _dialog(lambda: SettingsPanel(App.ActiveDocument, _design()))


class PushOptionsCommand(electronics_ui.Command):
    label = tr("Push to 3D PCB with Options")
    tip = tr("Show the 3D board and choose what is on it: traces, small vias, copper as bodies")
    icon = "elec_settings"

    def why(self):
        return electronics_ui.no_board3d() or ("" if _design() is not None else electronics_ui.NO_DESIGN)

    def run(self):
        obj = _design()
        if electronics_ui.show_board3d(obj):
            _dialog(lambda: SettingsPanel(obj.Document, obj))


COMMANDS = {
    "Fission180_ElecPush3DOptions": PushOptionsCommand,
    "Fission180_ElecAssociativePCB": AssociativeCommand,
    "Fission180_ElecIndependentPCB": IndependentCommand,
    "Fission180_ElecLinkOutline": LinkCommand,
    "Fission180_ElecLinkAgain": AgainCommand,
    "Fission180_ElecPush2D": PushCommand,
    "Fission180_ElecMovePart": MoveCommand,
    "Fission180_ElecFlipPart": FlipCommand,
    "Fission180_ElecHole3D": HoleCommand,
    "Fission180_Elec3DSettings": SettingsCommand,
}
