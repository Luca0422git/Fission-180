# SPDX-License-Identifier: LGPL-2.1-or-later
"""Appearance (Modify > Appearance, A) with a Fusion-like dialog:

  Apply To        Bodies/Components / Faces
  In This Design  the looks the design has: its default look first, then the ones in use and
                  the ones kept (a duplicate). Click one to pick it again, double-click to
                  edit it (appearance_edit_ui.py), right-click: Edit, Duplicate, Rename,
                  Delete, Select Objects Applied To, Add to Favorites
  Library         a search box, a category list (All, Favorites, My Appearances, Metal,
                  Plastic, Wood, Paint, Glass...) and the looks with their names
                  (appearance_library.py); right-click: Add to / Remove from Favorites
  Custom          any colour: type #RRGGBB or move the R / G / B sliders
  Remove          a click then takes a look away again instead of giving one

Pick a look (click it), then click bodies (or faces) in the 3D view: each click gives it
that look at once. Or drag a look onto a body or a face, as in Fusion. Bodies or faces
selected before the command get the first look picked. OK keeps all of it as one undo step,
Cancel / Esc puts every look back. A face keeps its look through later steps while it is
still there.

Apply To Faces never colours a whole body: a drop or click that lands on an edge takes the
face next to the pointer, and says so when there is none. A look given to a body whose
faces have looks of their own asks first, as Fusion does: Keep them over the new look, or
Remove them.

The document side is appearance.py. This module also keeps the looks on screen: its watch
puts a body's stored look back whenever FreeCAD has rewritten the colours it draws the body
in (it does when the body's material is touched; book parity report, bug 16).
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import appearance, appearance_library, appearance_textures, bodies, bodies_gui
from . import ui_icon_path, warn
from .bodies_panel import BodyPanel, start as _start
from .compat import QtCore, QtGui, QtWidgets
from . import layout_items
from . import pointer
from .i18n import tfmt, tjoin, tr, trn

APPLY_TO = [(tr("Bodies/Components"), "bodies"), (tr("Faces"), "faces")]
SWATCH = 28
ALL, FAVORITES, MINE = tr("All", about="every look or material"), tr("Favorites"), tr("My Appearances")
_ICONS = {}


def swatch_pixmap(look, size=SWATCH):
    """A look's picture: its colour with its pattern, a highlight for a shiny one, a stroke
    for a see-through one."""
    key = (
        size,
        tuple(round(c, 3) for c in look["color"]),
        look.get("texture") or "",
        tuple(round(c, 3) for c in (look.get("pattern_color") or ())),
        round(float(look.get("shininess", 0.5)), 2),
        round(float(look.get("transparency", 0.0)), 2),
    )
    if key in _ICONS:
        return _ICONS[key]
    r, g, b = [int(round(c * 255)) for c in look["color"]]
    image = QtGui.QImage(size, size, QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor(r, g, b))
    name = look.get("texture")
    if name and appearance_textures.exists(name):
        # (half a repeat across the swatch, so the pattern can be told at this size), in
        # its colours as the 3D view draws it
        shade_at = appearance_textures.shader(name, look["color"], look.get("pattern_color"))
        for y in range(size):
            for x in range(size):
                shade = shade_at((x + 0.5) / size * 0.5, (y + 0.5) / size * 0.5)
                image.setPixelColor(
                    x, y, QtGui.QColor(*[max(0, min(255, int(round(c * 255)))) for c in shade])
                )
    pixmap = QtGui.QPixmap.fromImage(image)
    painter = QtGui.QPainter(pixmap)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        shine = float(look.get("shininess", 0.5))
        if shine > 0.3:  # a highlight, brighter for shinier looks
            light = QtGui.QColor(255, 255, 255, int(60 + 120 * shine))
            painter.setBrush(light)
            painter.setPen(QtCore.Qt.NoPen)
            painter.drawEllipse(size // 5, size // 6, size // 3, size // 4)
        if look.get("transparency", 0.0) > 0.2:
            painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 160), 1))
            painter.drawLine(0, size, size, 0)
        painter.setPen(QtGui.QPen(QtGui.QColor("#1b1f24"), 1))
        painter.setBrush(QtCore.Qt.NoBrush)
        painter.drawRect(0, 0, size - 1, size - 1)
    finally:
        painter.end()
    _ICONS[key] = pixmap
    return pixmap


def swatch_icon(look):
    return QtGui.QIcon(swatch_pixmap(look))


class _LookItem(QtWidgets.QListWidgetItem):
    """A look in a list, its picture made when it is first seen: the library's 200 pictures
    made the Appearance dialog open after 3 s, and eight of them show."""

    def data(self, role):
        if role == QtCore.Qt.DecorationRole:
            try:
                look = super().data(QtCore.Qt.UserRole)
                if look:
                    return swatch_icon(look)
            except Exception as exc:
                warn("appearance picture: %s" % exc)
                return None
        return super().data(role)


class _EnterTakes(QtCore.QObject):
    """Event filter: Enter / Return in a field runs `action` and goes no further."""

    def __init__(self, action):
        super().__init__()
        self.action = action

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.KeyPress and event.key() in (
                QtCore.Qt.Key_Return,
                QtCore.Qt.Key_Enter,
            ):
                self.action()
                return True
        except Exception as exc:
            warn("colour field: %s" % exc)
        return False


MIME = "application/x-fission180-look"


def look_of(mime):
    """The look carried by a drag (a swatch of the Appearance dialog), or None."""
    import json

    try:
        if mime is None or not mime.hasFormat(MIME):
            return None
        return json.loads(bytes(mime.data(MIME)).decode("utf-8"))
    except Exception:
        return None


def mime_of(look):
    import json

    mime = QtCore.QMimeData()
    mime.setData(MIME, QtCore.QByteArray(json.dumps(look).encode("utf-8")))
    return mime


class _SwatchList(QtWidgets.QListWidget):
    """Swatches; dragging one carries its look (drop it on a body or a face). In VR and on the
    Quest a press never starts a drag (pointer.drags_work): clicking a swatch still applies it."""

    def mousePressEvent(self, event):
        pointer.drags_follow_vr(self)
        super().mousePressEvent(event)

    def mimeTypes(self):
        return [MIME]

    def mimeData(self, items):
        look = items[0].data(QtCore.Qt.UserRole) if items else None
        return mime_of(dict(look)) if look else QtCore.QMimeData()


class _DropTaker(QtCore.QObject):
    """Event filter on the 3D view's drawing widget: accepts a swatch dragged from the
    Appearance dialog and hands the drop to the dialog."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
            if kind not in (QtCore.QEvent.DragEnter, QtCore.QEvent.DragMove, QtCore.QEvent.Drop):
                return False
            panel = self.panel
            if panel is None or panel._closed:
                return False
            look = look_of(event.mimeData())
            if look is None:
                return False
            if kind == QtCore.QEvent.Drop:
                position = event.position().toPoint()
                QtCore.QTimer.singleShot(
                    0, lambda: panel._guarded(lambda: panel.dropped(look, position))
                )
            event.setDropAction(QtCore.Qt.CopyAction)
            event.accept()
            return True
        except Exception as exc:
            warn("appearance drop: %s" % exc)
            return False


class _RowDropTaker(QtCore.QObject):
    """Event filter on the browser's rows: a swatch dropped on a body's or a component's row
    goes to that body, or to every body of the component (Fusion drops appearances onto
    browser rows too). Anything else dragged there is the browser's own business."""

    def __init__(self, panel, tree):
        super().__init__()
        self.panel = panel
        self.tree = tree

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
            if kind not in (QtCore.QEvent.DragEnter, QtCore.QEvent.DragMove, QtCore.QEvent.Drop):
                return False
            panel = self.panel
            if panel is None or panel._closed:
                return False
            look = look_of(event.mimeData())
            if look is None:
                return False
            if kind == QtCore.QEvent.Drop:
                item = self.tree.itemAt(event.position().toPoint())
                node = item.data(1, QtCore.Qt.UserRole) if item is not None else None
                name = (node or {}).get("object")
                QtCore.QTimer.singleShot(
                    0, lambda: panel._guarded(lambda: panel.dropped_on_row(look, name))
                )
            event.setDropAction(QtCore.Qt.CopyAction)
            event.accept()
            return True
        except Exception as exc:
            warn("appearance drop: %s" % exc)
            return False


class _ReplaceTaker(QtCore.QObject):
    """Event filter on In This Design's swatches: a look dropped on one replaces it wherever
    it is used in the design (Fusion's Replace)."""

    def __init__(self, panel, view):
        super().__init__()
        self.panel = panel
        self.view = view

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
            if kind not in (QtCore.QEvent.DragEnter, QtCore.QEvent.DragMove, QtCore.QEvent.Drop):
                return False
            panel = self.panel
            if panel is None or panel._closed:
                return False
            look = look_of(event.mimeData())
            if look is None:
                return False
            if kind == QtCore.QEvent.Drop:
                item = self.view.itemAt(event.position().toPoint())
                target = dict(item.data(QtCore.Qt.UserRole)) if item is not None else None
                QtCore.QTimer.singleShot(
                    0, lambda: panel._guarded(lambda: panel.replace_dropped(look, target))
                )
            event.setDropAction(QtCore.Qt.CopyAction)
            event.accept()
            return True
        except Exception as exc:
            warn("appearance replace: %s" % exc)
            return False


def _gl_widget():
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    if area is None:
        return None
    sub = area.activeSubWindow() or (area.subWindowList() or [None])[-1]
    if sub is None:
        return None
    for widget in sub.findChildren(QtWidgets.QWidget):
        if widget.metaObject().className() == "QOpenGLWidget":
            return widget
    return None


# Pixels round the pointer looked at, nearest first, for the face next to an edge.
_NEAR = [(0, 0)] + [
    (dx * radius, dy * radius)
    for radius in (3, 6, 10)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1))
]


class AppearancePanel(BodyPanel):
    title = tr("Appearance")
    icon = "appearance"
    needs_pick = ()
    planes_aside = True  # a look dropped on a body behind a construction plane lands on it

    def picks_bodies(self):
        """Apply To Bodies: the body under the pointer lights up whole (body_hover); Faces:
        the face."""
        try:
            return self.apply_to.currentData() == "bodies"
        except Exception:
            return False

    def __init__(self, doc):
        self.look = None
        self.removing = False
        self.editor = None
        self.pending = []  # selection made before the command, waiting for the first look
        super().__init__(doc, tr("Appearance"))
        self.pending = [(o, s) for o, s, _p in bodies_gui.selection_entries() if o.Document is doc]
        bodies_gui.clear_selection()
        # Faces clicked first: Apply To Faces. A box round bodies also brings their edges:
        # that means the bodies (each gets the look once), not the faces it happened to see.
        if (
            self.pending
            and any(s.startswith("Face") for _o, s in self.pending)
            and not any(s.startswith(("Edge", "Vertex")) for _o, s in self.pending)
        ):
            from . import hole_common

            hole_common.set_combo(self.apply_to, "faces")
        self._fill_design()
        self._drop_widget = None
        self._install_drop()
        self.info.setText(
            tr("Pick a look, then click bodies (or faces) to give them that look (or drag it "
            "onto them).")
            if not self.pending
            else tr("Pick a look for the selection.")
        )

    # -- form --------------------------------------------------------------------------------------
    def build_form(self):
        self.apply_to, _ = self.combo(tr("Apply To"), APPLY_TO, "bodies", self._apply_to_changed)
        self.remove = QtWidgets.QPushButton(tr("Remove"))
        self.remove.setObjectName("Fission180LookRemove")
        self.remove.setCheckable(True)
        self.remove.setToolTip(
            tr("Take a look away again: click a body to show its material's look, or (Apply To "
            "Faces) a face to show the body's look")
        )
        self.remove.toggled.connect(lambda on: self._guarded(lambda: self._remove_toggled(on)))
        self.layout.addRow("", self.remove)
        self._build_question()
        self.layout.addRow(QtWidgets.QLabel(tr("<b>In This Design</b>")))
        self.design = self._list(rows=2)
        self.design.setObjectName("Fission180LooksInDesign")
        self.design.itemDoubleClicked.connect(
            lambda item: self._guarded(lambda: self.edit_look(item.data(QtCore.Qt.UserRole)))
        )
        self.design.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.design.customContextMenuRequested.connect(
            lambda pos: self._guarded(lambda: self._design_menu(pos))
        )
        self.design.setToolTip(
            tr("The looks in this design. Drag a look from the library onto one of them to "
            "replace it everywhere it is used.")
        )
        self._replace_filter = _ReplaceTaker(self, self.design)
        self.design.viewport().setAcceptDrops(True)
        self.design.viewport().installEventFilter(self._replace_filter)
        self.layout.addRow(self.design)
        self.layout.addRow(QtWidgets.QLabel(tr("<b>Library</b>")))
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("Fission180LookSearch")
        self.search.setPlaceholderText(tr("Search"))
        self.search.setClearButtonEnabled(True)
        self.search.setToolTip(
            tr('Type part of a name ("oak", "anod red"): the list shows the matches')
        )
        self.search.textChanged.connect(lambda *_: self._guarded(self._fill_library))
        # Enter in the search box must not reach the task panel (it would press OK).
        self._search_enter = _EnterTakes(lambda: self._guarded(self._fill_library))
        self.search.installEventFilter(self._search_enter)
        self.category = QtWidgets.QComboBox()
        self.category.setObjectName("Fission180LookCategory")
        for name in [ALL, FAVORITES, MINE] + appearance_library.CATEGORIES:
            self.category.addItem(name, name)
        self.category.currentIndexChanged.connect(lambda *_: self._guarded(self._fill_library))
        row = QtWidgets.QWidget()
        line = QtWidgets.QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(self.search, 1)
        line.addWidget(self.category)
        self.layout.addRow(row)
        self.library = self._list(rows=6, names=True)
        self.library.setObjectName("Fission180LookLibrary")
        self.library.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.library.customContextMenuRequested.connect(
            lambda pos: self._guarded(lambda: self._library_menu(pos))
        )
        self.layout.addRow(self.library)
        self.found = QtWidgets.QLabel("")
        self.found.setStyleSheet("color: #b8c7d9;")
        self.layout.addRow(self.found)
        self._fill_library()
        self.layout.addRow(QtWidgets.QLabel(tr("<b>Custom</b>")))
        row = QtWidgets.QWidget()
        line = QtWidgets.QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        self.hex = QtWidgets.QLineEdit("#808080")
        self.hex.setMaxLength(7)
        self.hex.setToolTip(tr("Type a colour as #RRGGBB, then Enter"))
        self.hex.editingFinished.connect(lambda: self._guarded(self._hex_typed))
        # Enter in the colour field takes the colour; it must not reach the task panel,
        # which would take it as OK and close the dialog.
        self._enter_filter = _EnterTakes(lambda: self._guarded(self._hex_typed))
        self.hex.installEventFilter(self._enter_filter)
        self.preview_swatch = QtWidgets.QLabel()
        self.preview_swatch.setFixedSize(SWATCH, SWATCH)
        self.use_custom = QtWidgets.QPushButton(tr("Use"))
        self.use_custom.setToolTip(tr("Pick this colour as the look"))
        self.use_custom.clicked.connect(lambda *_: self._guarded(self._custom_picked))
        line.addWidget(self.preview_swatch)
        line.addWidget(self.hex, 1)
        line.addWidget(self.use_custom)
        self.layout.addRow(tr("Colour"), row)
        self.sliders = []
        for name in ("R", "G", "B"):
            slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
            slider.setRange(0, 255)
            slider.setValue(128)
            slider.valueChanged.connect(lambda *_: self._guarded(self._slid))
            self.layout.addRow(name, slider)
            self.sliders.append(slider)
        self._paint_custom()
        self.chosen = QtWidgets.QLabel("")
        self.chosen.setStyleSheet("color: #b8c7d9;")
        self.layout.addRow(tr("Look"), self.chosen)

    def _list(self, rows, names=False):
        view = _SwatchList()
        view.setIconSize(QtCore.QSize(SWATCH, SWATCH))
        if names:  # the library: a list with the names, as long as it gets
            view.setViewMode(QtWidgets.QListView.ListMode)
            view.setUniformItemSizes(True)
            view.setFixedHeight(rows * (SWATCH + 6) + 8)
        else:
            view.setViewMode(QtWidgets.QListView.IconMode)
            view.setGridSize(QtCore.QSize(SWATCH + 14, SWATCH + 14))
            view.setResizeMode(QtWidgets.QListView.Adjust)
            view.setFixedHeight(rows * (SWATCH + 14) + 8)
        view.setMovement(QtWidgets.QListView.Static)
        view.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        view.itemClicked.connect(lambda item: self._guarded(lambda: self._swatch_clicked(item)))
        view.setDragEnabled(True)  # Fusion: drag a look onto a body or a face
        view.setDragDropMode(QtWidgets.QAbstractItemView.DragOnly)
        return view

    def _add(self, view, look, named=False):
        name = appearance_library.name_of(look)
        item = _LookItem(name if named else "")
        item.setToolTip(name)
        item.setData(QtCore.Qt.UserRole, look)
        view.addItem(item)
        return item

    def _fill_design(self):
        self.design.clear()
        for look, used in appearance.looks_in_design(self.doc):
            item = self._add(self.design, look)
            where = bodies_gui.body_text(used) if used else tr("not on anything")
            item.setToolTip(tfmt("{look} ({bodies})", look=appearance_library.name_of(look), bodies=where))

    def library_looks(self):
        """The looks the library list shows now: the category's, narrowed by the search."""
        category = self.category.currentData() if hasattr(self, "category") else ALL
        if category == FAVORITES:
            source = appearance.favorite_looks()
        elif category == MINE:
            source = appearance.my_looks()
        elif category == ALL:
            source = appearance.library() + appearance.my_looks()
        else:
            source = appearance_library.in_category(category)
        return appearance_library.search(self.search.text(), source)

    def _fill_library(self):
        looks = self.library_looks()
        self.library.clear()
        for look in looks:
            self._add(self.library, look, named=True)
        text = self.search.text().strip()
        if not looks:
            where = self.category.currentText()
            if text:
                self.found.setText(
                    tr('No look called "{name}" in {category}. Try fewer letters, or All.', name=text, category=where)
                )
            elif where == FAVORITES:
                self.found.setText(tr("No favourites yet: right-click a look > Add to Favorites."))
            elif where == MINE:
                self.found.setText(tr("None yet: right-click a look of the design > Add to Favorites."))
            else:
                self.found.setText("")
        else:
            self.found.setText(trn("{n} look", "{n} looks", len(looks)) if text else "")

    def items(self, view=None):
        view = view or self.library
        return [view.item(i) for i in range(view.count())]

    def item_for(self, label):
        """The library swatch with this name, among the ones listed now (tests)."""
        for item in self.items():
            if item.data(QtCore.Qt.UserRole)["label"] == label:
                return item
        return None

    # -- picking a look --------------------------------------------------------------------------
    def _swatch_clicked(self, item):
        look = item.data(QtCore.Qt.UserRole)
        if look:
            self._choose(dict(look))

    def _choose(self, look):
        self.look = look
        if self.remove.isChecked():
            self.remove.setChecked(False)
        self.chosen.setText(appearance_library.name_of(look))
        self.info.setText(tr("Click bodies (or faces) to give them this look."))
        if self.pending:
            pending, self.pending = self.pending, []
            whole = self.picks_bodies()
            given = []
            for obj, short in pending:
                if whole:  # Apply To Bodies: each body once, however many of its faces came
                    body = bodies.body_of(obj)
                    if any(body is b for b in given):
                        continue
                    given.append(body)
                self._give(obj, short)

    def _remove_toggled(self, on):
        self.removing = bool(on)
        if on:
            self.look = None
            self.chosen.setText(tr("(remove)"))
            self.info.setText(
                tr("Click a face to take its own look away.")
                if self.apply_to.currentData() == "faces"
                else tr("Click a body to take its Appearance away (its material's look shows).")
            )
        elif self.look is None:
            self.chosen.setText("")
            self.info.setText(tr("Pick a look, then click bodies (or faces)."))

    def _rgb(self):
        return [s.value() / 255.0 for s in self.sliders]

    def _paint_custom(self):
        r, g, b = [int(round(c * 255)) for c in self._rgb()]
        pixmap = QtGui.QPixmap(SWATCH, SWATCH)
        pixmap.fill(QtGui.QColor(r, g, b))
        self.preview_swatch.setPixmap(pixmap)

    def _slid(self):
        r, g, b = [int(round(c * 255)) for c in self._rgb()]
        self.hex.blockSignals(True)
        self.hex.setText("#%02X%02X%02X" % (r, g, b))
        self.hex.blockSignals(False)
        self._paint_custom()

    def _hex_typed(self):
        text = self.hex.text().strip().lstrip("#")
        try:
            if len(text) != 6:
                raise ValueError
            values = [int(text[i : i + 2], 16) for i in (0, 2, 4)]
        except ValueError:
            self.message.setText(tr("⚠ Type a colour as #RRGGBB (for example #3366CC)."))
            return
        self.message.setText("")
        self._quiet = True
        try:
            for slider, value in zip(self.sliders, values):
                slider.setValue(value)
        finally:
            self._quiet = False
        self._paint_custom()

    def _custom_picked(self):
        self._choose(appearance.custom(self._rgb()))

    def _apply_to_changed(self):
        if self.removing:
            self._remove_toggled(True)

    # -- clicks ------------------------------------------------------------------------------------
    def picked(self, obj, short, point):
        if self.removing:
            self.message.setText("")
            self._take_away(obj, short)
            return
        if self.look is None:
            self.pending.append((obj, short))
            self.message.setText(tr("Pick a look first (click one), then click."))
            return
        self.message.setText("")
        self._give(obj, short)

    def _pointer(self):
        """Where the pointer is on the 3D view (widget pixels), or None."""
        widget = self._drop_widget or _gl_widget()
        if widget is None:
            return None
        return widget.mapFromGlobal(pointer.global_pos())

    def _hit(self, widget, x, y):
        """(object, short element name) drawn at a pixel of the 3D view, or None."""
        ratio = widget.devicePixelRatioF()
        pixel = (x * ratio, (widget.height() - y) * ratio)
        info = self.view.getObjectInfo(pixel)
        if not info or not info.get("Object"):
            return None
        obj = self.doc.getObject(info["Object"])
        if obj is None:
            return None
        from . import hole_common

        if bodies.body_of(obj) is None:
            # Something that is no body is drawn on top there (a joint's glyph, a
            # construction plane, a sketch): the look goes to the body behind it, as in
            # Fusion, where only bodies and faces light up under a dragged appearance. (The
            # book's Pizza Cutter: Mahogany dropped on the handle next to the End Cap landed
            # on the glyph of the joint there: "Rigid 1 is not a body".)
            try:
                behind = list(self.view.getObjectsInfo((int(pixel[0]), int(pixel[1]))) or [])
            except Exception:
                behind = []
            for other in behind:
                found = self.doc.getObject(other.get("Object") or "")
                if found is not None and bodies.body_of(found) is not None:
                    return hole_common.resolve(found, other.get("Component", "") or "")
        return hole_common.resolve(obj, info.get("Component", "") or "")

    def face_near(self, position, body=None):
        """(object, "FaceN") of the face at the pointer, or next to it within a few pixels
        (the pointer is on an edge or a corner): Apply To Faces takes that face, as Fusion,
        where only faces can be hit, does. None when there is no face of `body` there."""
        widget = self._drop_widget or _gl_widget()
        if widget is None or position is None:
            return None
        for dx, dy in _NEAR:
            hit = self._hit(widget, position.x() + dx, position.y() + dy)
            if hit is None or not hit[1].startswith("Face"):
                continue
            if body is not None and bodies.body_of(hit[0]) is not body:
                continue
            return hit
        return None

    def _face_of(self, obj, short, position):
        """The face a click or drop in Faces mode means: the face itself, or the face next
        to the edge or corner it landed on. (object, name) or None (said in the dialog)."""
        if short.startswith("Face"):
            return obj, short
        if not short:  # a whole body (a row of the browser): which face is not said
            self.message.setText(
                tr("⚠ Apply To is Faces: click a face in the 3D view, or set Apply To to "
                "Bodies/Components to give the whole body the look. No look was changed.")
            )
            return None
        found = self.face_near(
            position if position is not None else self._pointer(), bodies.body_of(obj)
        )
        if found is None:
            self.message.setText(
                tr("⚠ That landed on an edge, not on a face, and no look was changed. Drop (or "
                "click) inside the face; zoom in when the face is small.")
            )
        return found

    def _tip_face(self, body, obj, short):
        """The face as the body's end step names it (a face of an earlier step is found on
        the body as it is now), or (None, None)."""
        feature = obj if not bodies.is_body(obj) else body.Tip
        if feature is not body.Tip:
            from . import profile_pick

            face = profile_pick.global_face(obj, short)
            name = profile_pick.face_name_in(body.Tip, face) if face is not None else None
            if not name:
                self.message.setText(
                    tr("⚠ That face is no longer on the body as it is now: click the body itself.")
                )
                return None, None
            feature, short = body.Tip, name
        return feature, short

    def _give(self, obj, short, position=None):
        body = bodies.body_of(obj)
        if self.look is None:
            return False
        if body is None:
            self.message.setText(
                tr("⚠ {obj} is not a body: looks go on bodies and their faces. No look was changed.", obj=obj.Label)
                if hasattr(obj, "Label")
                else tr("⚠ That is not a body: looks go on bodies and their faces. No look was changed.")
            )
            return False
        look = appearance.adopt(self.doc, self.look)
        if self.apply_to.currentData() == "faces":
            found = self._face_of(obj, short, position)
            if found is None:
                return False
            feature, name = self._tip_face(body, *found)
            if feature is None:
                return False
            appearance.set_faces(body, feature, [name], look)
            appearance.share(body)
            what = tr("a face of {body}", body=body.Label)
        else:
            if appearance.face_count(body):
                # some of its faces have looks of their own: Keep / Remove / Cancel decides
                # (answer_faces); nothing changes before
                self._ask_faces(body, look)
                return False
            self._look_on(body, look, False)
            what = body.Label
        # (force: a look dropped on something that has it already is put on again)
        appearance.apply(body, force=True)
        self.look = look
        self._fill_design()
        self.note.setText(tfmt("{what}: {look}", what=what, look=appearance_library.name_of(look)))
        return True

    def _look_on(self, body, look, keep_faces):
        """A body's look goes on every copy of its component; one given to a component's row on
        that copy alone (Fusion)."""
        if self._one_copy:
            appearance.set_occurrence(body, look, keep_faces)
        else:
            appearance.set_body(body, look, keep_faces=keep_faces)
            appearance.share(body)

    def _take_away(self, obj, short):
        body = bodies.body_of(obj)
        if body is None:
            self.message.setText(
                tr("⚠ {obj} is not a body: there is no look to take away.", obj=obj.Label)
                if hasattr(obj, "Label")
                else tr("⚠ That is not a body: there is no look to take away.")
            )
            return
        if self.apply_to.currentData() == "faces":
            found = self._face_of(obj, short, None)
            if found is None:
                return
            feature, name = self._tip_face(body, *found)
            if feature is None:
                return
            gone = appearance.remove_faces(body, feature, [name])
            appearance.share(body)
            self.note.setText(
                tr("a face of {body}: its own look taken away", body=body.Label)
                if gone
                else tr("a face of {body}: that face has no look of its own", body=body.Label)
            )
        else:
            data = appearance.get(body)
            if data.get("body"):
                if data.get(appearance.OWN):
                    appearance.set_occurrence(body, None, keep_faces=True)
                else:
                    appearance.set_body(body, None, keep_faces=True)
                    appearance.share(body)
                self.note.setText(tr("{body}: Appearance taken away", body=body.Label))
            else:
                self.note.setText(tr("{body} has no Appearance of its own", body=body.Label))
        appearance.apply(body, force=True)
        bodies_gui.sync(self.doc)
        self._fill_design()

    # -- the faces' own looks under a body's new look: Keep / Remove / Cancel -------------------
    # Fusion asks this in a box of its own. Here the question is a row of the Appearance
    # dialog (no modal box: nothing waits inside FreeCAD's event handling, so a script, a
    # remote hand or the AI is never frozen by it). One drop or click asks once, however
    # many bodies it gave the look to (a component's row); until it is answered nothing is
    # changed.
    def _build_question(self):
        self._one_copy = False  # the look goes on a component's row: on that copy alone
        self.asking = None  # {"look": the look, "bodies": [bodies waiting for the answer]}
        self.asked = 0  # how many questions were put (tests: one per drop)
        self.ask_row = QtWidgets.QFrame()
        self.ask_row.setObjectName("Fission180KeepFaceLooks")
        self.ask_row.setStyleSheet(
            "QFrame#Fission180KeepFaceLooks { border: 1px solid #f2c440; border-radius: 3px; }"
        )
        box = QtWidgets.QVBoxLayout(self.ask_row)
        box.setContentsMargins(6, 6, 6, 6)
        self.ask_text = QtWidgets.QLabel("")
        self.ask_text.setWordWrap(True)
        box.addWidget(self.ask_text)
        line = QtWidgets.QHBoxLayout()
        self.ask_buttons = {}
        for key, text, tip in (
            ("keep", tr("Keep"), tr("Those faces keep their looks over the new one")),
            ("remove", tr("Remove", about="answer to a question: the faces lose their own looks"), tr("The whole body gets the new look")),
            (None, tr("Cancel"), tr("Nothing changes")),
        ):
            button = QtWidgets.QPushButton(text)
            button.setObjectName("Fission180KeepFaceLooks_%s" % text)
            button.setToolTip(tip)
            button.setAutoDefault(False)
            button.clicked.connect(
                lambda _checked=False, k=key: self._guarded(lambda: self.answer_faces(k))
            )
            line.addWidget(button)
            self.ask_buttons[text] = button
        layout_items.add_layout(box, line)
        self.layout.addRow(self.ask_row)
        self.ask_row.hide()

    def question_open(self):
        return self.asking is not None

    def _ask_faces(self, body, look):
        """Put Fusion's question for a look that goes on a body whose faces have looks of
        their own (or add the body to the question that is open for the same look)."""
        asking = self.asking
        if asking is not None and appearance.identical(asking["look"], look):
            if not any(body is b for b in asking["bodies"]):
                asking["bodies"].append(body)
        else:
            if asking is not None:
                self.note.setText(tr("{bodies}: nothing changed", bodies=self._ask_names(asking)))
            asking = self.asking = {"look": look, "bodies": [body]}
            self.asked += 1
        self._show_question()

    @staticmethod
    def _ask_names(asking):
        names = [b.Label for b in asking["bodies"] if bodies.alive(b)]
        return ", ".join(names) if names else tr("the body")

    def _show_question(self):
        asking = self.asking
        waiting = [b for b in asking["bodies"] if bodies.alive(b)]
        if len(waiting) == 1:
            count = appearance.face_count(waiting[0])
            text = trn("{body} has {n} face with a look of its own.", "{body} has {n} faces with a look of their own.", count, body=waiting[0].Label)
        else:
            text = trn(
                "{n} body ({bodies}) has faces with looks of its own.",
                "{n} bodies ({bodies}) have faces with looks of their own.",
                len(waiting) if len(waiting) != 1 else 2,
                bodies=self._ask_names(asking),
            )
        self.ask_text.setText(
            tjoin(
                " ",
                [
                    text,
                    tr("<b>Keep</b>: those faces keep their looks over {look}. <b>Remove</b>: the whole "
                    "body gets it.", look=appearance_library.name_of(asking["look"])),
                ],
            )
        )
        self.ask_row.show()
        self.message.setText("")

    def answer_faces(self, answer):
        """The question's answer: "keep", "remove" or None (Cancel). True when a look was
        given."""
        asking, self.asking = self.asking, None
        self.ask_row.hide()
        one_copy = self._one_copy
        try:
            return self._answered(asking, answer)
        finally:
            if one_copy:
                self._one_copy = False

    def _answered(self, asking, answer):
        if asking is None:
            return False
        waiting = [b for b in asking["bodies"] if bodies.alive(b)]
        if answer not in ("keep", "remove") or not waiting:
            self.note.setText(tr("{bodies}: nothing changed", bodies=self._ask_names(asking)))
            return False
        look = asking["look"]
        for body in waiting:
            self._look_on(body, look, answer == "keep")
            appearance.apply(body, force=True)
        self.look = look
        self._fill_design()
        self.note.setText(
            tr(
                "{bodies}: {look} (the faces keep their looks)",
                bodies=self._ask_names(asking),
                look=appearance_library.name_of(look),
            )
            if answer == "keep"
            else tfmt("{bodies}: {look}", bodies=self._ask_names(asking), look=appearance_library.name_of(look))
        )
        return True

    def can_finish(self):
        if self.asking is not None:
            return (
                tr("Answer the question first: Keep (the faces keep their looks), Remove "
                "(the whole body gets the new look) or Cancel.")
            )
        return ""

    # -- the looks of the design: edit, duplicate, rename, delete ----------------------------------
    def _look_at(self, view, pos):
        item = view.itemAt(pos)
        return dict(item.data(QtCore.Qt.UserRole)) if item is not None else None

    def _design_menu(self, pos):
        look = self._look_at(self.design, pos)
        if look is None:
            return
        menu = QtWidgets.QMenu(self.design)
        menu.setObjectName("Fission180LookMenu")
        menu.addAction(tr("Edit"), lambda: self._guarded(lambda: self.edit_look(look)))
        menu.addAction(tr("Duplicate"), lambda: self._guarded(lambda: self.duplicate_look(look)))
        menu.addAction(tr("Rename"), lambda: self._guarded(lambda: self.edit_look(look, True)))
        menu.addAction(tr("Delete"), lambda: self._guarded(lambda: self.delete_look(look)))
        menu.addSeparator()
        menu.addAction(
            tr("Select Objects Applied To"), lambda: self._guarded(lambda: self.select_users(look))
        )
        menu.addAction(tr("Add to Favorites"), lambda: self._guarded(lambda: self.favorite(look)))
        menu.exec(self.design.viewport().mapToGlobal(pos))

    def _library_menu(self, pos):
        look = self._look_at(self.library, pos)
        if look is None:
            return
        menu = QtWidgets.QMenu(self.library)
        menu.setObjectName("Fission180LookMenu")
        if look["key"] in appearance.favorites():
            menu.addAction(
                tr("Remove from Favorites"), lambda: self._guarded(lambda: self.unfavorite(look))
            )
        else:
            menu.addAction(tr("Add to Favorites"), lambda: self._guarded(lambda: self.favorite(look)))
        menu.exec(self.library.viewport().mapToGlobal(pos))

    def favorite(self, look):
        appearance.add_favorite(look)
        self._fill_library()
        self.note.setText(tr("{look}: added to Favorites", look=appearance_library.name_of(look)))

    def unfavorite(self, look):
        appearance.set_favorite(look["key"], False)
        self._fill_library()
        self.note.setText(tr("{look}: removed from Favorites", look=appearance_library.name_of(look)))

    def edit_look(self, look, rename=False):
        """Open the look editor on a look of the design (double-click, Edit, Rename)."""
        if not look:
            return None
        from . import appearance_edit_ui

        if self.editor is not None:
            self.editor.finish(True)
        self.editor = appearance_edit_ui.LookEditor(self, look, rename)
        self.editor.show()
        self.editor.raise_()
        self.editor.activateWindow()
        return self.editor

    def look_changed(self, key, new):
        """The editor changed a look: every body and face that has it follows at once."""
        appearance.replace_look(self.doc, key, new)
        if self.look is not None and self.look.get("key") == key:
            self.look = dict(new)
            self.chosen.setText(appearance_library.name_of(new))
        appearance.sync(self.doc)
        self._fill_design()

    def editor_closed(self, editor):
        if self.editor is editor:
            self.editor = None

    def duplicate_look(self, look):
        made = appearance.duplicate(self.doc, look["key"])
        if made is None:
            return None
        self._fill_design()
        self.note.setText(tr("{look} made: it is in In This Design", look=appearance_library.name_of(made)))
        return made

    def delete_look(self, look):
        try:
            changed = appearance.delete_look(self.doc, look["key"])
        except appearance.LookInUse as exc:
            self.message.setText("⚠ %s" % str(exc))
            return False
        self.message.setText("")
        if self.look is not None and self.look.get("key") == look["key"]:
            self.look = None
            self.chosen.setText("")
        bodies_gui.sync(self.doc)
        self._fill_design()
        name = appearance_library.name_of(look)
        self.note.setText(
            tr("{look} deleted (taken off {bodies})", look=name, bodies=", ".join(b.Label for b in changed))
            if changed
            else tr("{look} deleted", look=name)
        )
        return True

    def select_users(self, look):
        """Select Objects Applied To: the bodies that show the look are selected (and lit
        up) in the 3D view and the browser. Not taken as picks."""
        found = appearance.users(self.doc, look["key"])
        self._syncing = True
        try:
            Gui.Selection.clearSelection()
            for body, _faces, _whole in found:
                Gui.Selection.addSelection(body)
        finally:
            QtCore.QTimer.singleShot(60, self._selection_shown)
        if found:
            self.note.setText(
                tr("{look} is on {bodies}", look=appearance_library.name_of(look), bodies=", ".join(b.Label for b, _f, _w in found))
            )
        else:
            self.note.setText(tr("{look} is not on anything", look=appearance_library.name_of(look)))

    def _selection_shown(self):
        self._syncing = False

    # -- drag and drop -------------------------------------------------------------------------
    def _install_drop(self):
        """The 3D view takes a swatch dropped on it (Fusion drags looks onto the part)."""
        try:
            widget = _gl_widget()
            if widget is None:
                return
            self._drop_widget = widget
            self._drop_filter = _DropTaker(self)
            self._drop_accepted = widget.acceptDrops()
            widget.setAcceptDrops(True)
            widget.installEventFilter(self._drop_filter)
        except Exception as exc:
            warn("appearance drag and drop unavailable: %s" % exc)
        self._row_filter = None
        try:  # the browser's rows take a swatch too
            from . import browser_ui

            tree = browser_ui.widget()
            if tree is not None:
                self._row_tree = tree
                self._row_accepted = tree.viewport().acceptDrops()
                tree.viewport().setAcceptDrops(True)
                self._row_filter = _RowDropTaker(self, tree)
                tree.viewport().installEventFilter(self._row_filter)
        except Exception as exc:
            warn("appearance: no drop on the browser's rows (%s)" % exc)

    def remove_handles(self):
        if self.editor is not None:
            try:
                self.editor.finish(True)
            except Exception:
                pass
            self.editor = None
        widget = getattr(self, "_drop_widget", None)
        if widget is not None:
            try:
                widget.removeEventFilter(self._drop_filter)
                widget.setAcceptDrops(self._drop_accepted)
            except Exception:
                pass
            self._drop_widget = None
        if getattr(self, "_row_filter", None) is not None:
            try:
                self._row_tree.viewport().removeEventFilter(self._row_filter)
                self._row_tree.viewport().setAcceptDrops(self._row_accepted)
            except Exception:
                pass
            self._row_filter = None

    def dropped_on_row(self, look, name):
        """A swatch dropped on a browser row: its body takes the look, or every body of its
        component."""
        from . import components

        obj = self.doc.getObject(name) if name else None
        if components.is_component(obj):
            targets = components.bodies_in(self.doc, obj, recursive=True)
            what = obj.Label
        else:
            body = bodies.body_of(obj)
            targets = [body] if body is not None else []
            what = body.Label if body is not None else ""
        if not targets:
            self.message.setText(
                tr("⚠ Drop the look on a body's or a component's row (or on the part in the 3D "
                "view): that row has no body.")
            )
            return False
        if self.apply_to.currentData() == "faces":
            self.message.setText(
                tr("⚠ Apply To is Faces: drop the look on a face in the 3D view. A row of the "
                "browser is a whole body. No look was changed.")
            )
            return False
        self.message.setText("")
        self._choose(look)
        self._one_copy = components.is_component(obj)
        try:
            given = [body for body in targets if self._give(body, "")]
        finally:
            if self.asking is None:  # (else the answer to the question gives the looks)
                self._one_copy = False
        if given and components.is_component(obj):
            self.note.setText(
                trn(
                    "{component}: {look} on {n} body",
                    "{component}: {look} on {n} bodies",
                    len(given),
                    component=what,
                    look=appearance_library.name_of(self.look),
                )
            )
        return bool(given)

    def replace_dropped(self, look, target):
        """A look dropped on one under In This Design: every body and face showing `target`
        shows `look` instead (Fusion's Replace). Part of the dialog's step (OK keeps it)."""
        if target is None:
            self.message.setText(
                tr("⚠ Drop the look on a look under In This Design to replace that one everywhere.")
            )
            return False
        if look.get("key") == target.get("key"):
            self.message.setText("")
            return False
        new = appearance.adopt(self.doc, look)
        changed, faces = appearance.replace_everywhere(self.doc, target["key"], new)
        self.message.setText("")
        self._choose(new)
        appearance.sync(self.doc)
        self._fill_design()
        if not changed:
            self.note.setText(tr("{look} was not on anything: nothing to replace", look=appearance_library.name_of(target)))
            return False
        old, new = appearance_library.name_of(target), appearance_library.name_of(new)
        self.note.setText(
            trn(
                "{old} replaced by {new} on {n} body ({faces})",
                "{old} replaced by {new} on {n} bodies ({faces})",
                changed,
                old=old,
                new=new,
                faces=trn("{n} face", "{n} faces", faces),
            )
            if faces
            else trn(
                "{old} replaced by {new} on {n} body", "{old} replaced by {new} on {n} bodies", changed, old=old, new=new
            )
        )
        return True

    def dropped(self, look, position):
        """A swatch dropped at widget pixel `position`: the body or face there takes it."""
        widget = self._drop_widget
        if widget is None:
            return False
        hit = self._hit(widget, position.x(), position.y())
        if hit is None and self.apply_to.currentData() == "faces":
            hit = self.face_near(position)
        if hit is None:
            self.message.setText(tr("⚠ Drop the look on a body or a face: nothing was there."))
            return False
        self.message.setText("")
        self._choose(look)
        return self._give(hit[0], hit[1], position)


class AppearanceCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Appearance"),
            "ToolTip": tr("Give bodies or faces a look: metals, plastics, woods, paints, glass, "
            "leather, carbon fibre or any colour"),
            "Pixmap": ui_icon_path("appearance"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            _start(AppearancePanel)
        except Exception as exc:
            warn("Appearance could not start: %s" % exc)


COMMANDS = {"Fission180_Appearance": AppearanceCommand}


# -- the looks stay on screen ---------------------------------------------------------------------
class _Watch:
    """FreeCAD rewrites the colours it draws a body's steps in on its own: whenever the
    body's material is written, or a physical value of it is only read through Python, every
    step goes back to the material's grey. Whenever a body with a stored look had its
    material touched, the look is put back a moment later; a step that comes into view gets
    its pattern. Every slot only schedules work (nothing is done inside FreeCAD's callbacks).

    Only the design side is watched (App.addDocumentObserver). A Python observer of the
    views (Gui.addDocumentObserver with slotChangedObject) must not be used: FreeCAD 1.1 then
    builds a view's Python object while the view is still being made, and it stays an object
    of the base type for good ("Gui.ViewProviderGeometryObject"): every step made afterwards
    has lost PartDesign's makeTemporaryVisible, and reading such a view's Object crashes."""

    def __init__(self):
        self.pending = {}  # document name -> names of the bodies to look at

    slotChangedObjectProperties = ("ShapeMaterial", "Visibility")

    def slotChangedObject(self, obj, prop):
        try:
            if prop not in ("ShapeMaterial", "Visibility"):
                return
            body = bodies.body_of(obj)
            if body is None or (obj is body and prop == "Visibility" and not body.Visibility):
                return  # (shown again, FreeCAD writes the material's colours on a body whose opacity was changed
                # while it was hidden)
            if _has_look(body):
                self.later(body)
        except Exception:
            pass

    def slotCreatedDocument(self, doc):
        try:
            name = doc.Name
            QtCore.QTimer.singleShot(0, lambda: _opened(name))
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            appearance.forget(doc.Name)
            self.pending.pop(doc.Name, None)
        except Exception:
            pass

    def later(self, body):
        doc_name = body.Document.Name
        names = self.pending.setdefault(doc_name, set())
        first = not names
        names.add(body.Name)
        if first:
            QtCore.QTimer.singleShot(0, lambda: self._run(doc_name))

    def _run(self, doc_name):
        names = self.pending.pop(doc_name, set())
        try:
            if doc_name not in App.listDocuments():
                return
            doc = App.getDocument(doc_name)
            if getattr(doc, "Recomputing", False) or getattr(doc, "Restoring", False):
                return  # (bodies_gui's sync follows the recompute; _opened the restore)
            gdoc = Gui.getDocument(doc_name)
            was = bool(gdoc.Modified) if gdoc is not None else True
            for name in list(names):
                body = doc.getObject(name)
                if body is not None and bodies.alive(body):
                    appearance.follow(body)
            if not was:
                gdoc.Modified = False  # (the look it has is on the screen again: a design opened where its materials
                # are missing asked to be saved)
        except Exception as exc:
            warn("appearance: %s" % exc)


def _has_look(body):
    try:
        if appearance.managed(body):
            return True
        return bool(getattr(body, appearance.PROP, "")) or (
            appearance.edited_default(body.Document) is not None
        )
    except Exception:
        return False


def _opened(name):
    """A design just opened: its looks (and their patterns, which are not in the file) are
    put on once it has loaded."""
    try:
        if name not in App.listDocuments():
            return
        doc = App.getDocument(name)
        if getattr(doc, "Restoring", False) or getattr(doc, "Recomputing", False):
            # (however long it takes: a limit of a few seconds left big designs half set up)
            QtCore.QTimer.singleShot(100, lambda: _opened(name))
            return
        gdoc = Gui.getDocument(name)
        was = bool(gdoc.Modified) if gdoc is not None else False
        if any(getattr(b, appearance.PROP, "") for b in bodies.list_bodies(doc)) or (
            appearance.edited_default(doc) is not None
        ):
            appearance.sync(doc)
        # (library-2) bodies without a look saved in FreeCAD's old grey show the default look
        appearance.adopt_default(doc)
        if gdoc is not None and not was:
            gdoc.Modified = False  # the design is as it was saved
    except Exception as exc:
        warn("appearance: %s" % exc)


_WATCH = {"observer": None}
_LATER = {}  # key -> the timer that lays a big part's pattern after its last change


def _pattern_later(key, fn):
    """appearance_draw.LATER: run `fn` 0.4 s after the last call for `key`."""
    timer = _LATER.get(key)
    if timer is None:
        timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.setInterval(400)
        _LATER[key] = timer
    else:
        timer.stop()
        try:
            timer.timeout.disconnect()
        except Exception:
            pass

    def run():
        _LATER.pop(key, None)
        try:
            fn()
        except Exception as exc:
            warn("appearance: %s" % exc)

    timer.timeout.connect(run)
    timer.start()


def install_watch():
    if _WATCH["observer"] is None and App.GuiUp:
        from . import appearance_draw

        appearance_draw.LATER = _pattern_later
        _WATCH["observer"] = _Watch()
        App.addDocumentObserver(_WATCH["observer"])


try:
    install_watch()
    if App.GuiUp:
        appearance.use_default_look()
except Exception as _exc:  # pragma: no cover - only without a GUI
    warn("appearance watch not installed: %s" % _exc)
