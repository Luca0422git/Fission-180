# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillet (F) and Chamfer with Fusion's dialogs.

Picking works like inside a Fusion command:
  * click edges in the 3D view to add them, click a picked one again to drop it
    (no Ctrl needed; clicking empty space does not lose the picks);
  * click a face to round every sharp edge around it;
  * click a feature in the timeline to round the edges that feature made;
  * edges tangent to a picked edge are picked with it (Tangent Chain; it can be turned off);
  * press F with edges already selected and the fillet starts at once.
While picking, the part before the fillet is shown see-through with the picks
highlighted, and the result is previewed solid on top. A blue arrow on the first
edge drags the radius (chamfer: the distance; two arrows for two distances).
A size dragged or typed past what fits stops at the largest size that works (Luca,
2026-10-21; Fusion refuses it instead), and the dialog says so: "Largest that fits here: 3.47
mm" (value_limits.py). A size from a formula is not rewritten: it is reported in the dialog,
with that limit, and OK waits for a fix. Nothing is printed to the Report view.
While an arrow is dragged the round (or bevel) follows the mouse as a live picture
(fillet_live.py, a few milliseconds per move) and the exact solid is built once the mouse
rests or is let go, as Draft's does (2026-10-23).

Fusion's selection box has rows ("+" adds one): each row is a selection set with its own
size and type, one step in the timeline, one undo step. The Fillet dialog also has
Fusion's Type (Fillet / Rule Fillet / Full Round Fillet), Radius Type (Constant / Chord
Length / Variable with radius points) and Tangent Chain on/off; the Chamfer dialog has
chamfer sets. A plain fillet / chamfer (one row, one constant size, Tangent Chain on) is
FreeCAD's PartDesign::Fillet / Chamfer (refined), so Press Pull's fillet editing
(presspull_core.owning_fillet) keeps working on it; anything more is Fission 180's own step
(fillet_sets.py): the dialog turns FreeCAD's step into Fission 180's the moment it is needed.
"""

import collections
import contextlib
import copy
import math
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import blend, blend_beside, commands, failed_steps, fillet_core as core, fillet_sets, kernel_blend, log
from . import shape_checks, tries_outside, ui_icon
from . import design_units
from . import layout_items, ui_icon_path, value_limits, warn
from .blend_field import SaveFinishes, ValueField
from .fillet_sets import check_blend
from .compat import QtCore, QtGui, QtWidgets
from . import taskui
from .taskui import ArrowDragger, Panel, ValueBoxes, _end_transaction, handle_size_at
from . import pointer
from . import typed_number
from .i18n import shown, tfmt, tjoin, tr, trn

GHOST = 75  # transparency (%) of the part before the blend while the preview is shown
MIN_DRAG = 0.1  # mm: dragging an arrow back through its edge stops here (and it shows "mm")
# dialog value -> property of FreeCAD's feature that holds its formula
PROPS = {
    "radius": "Radius",
    "distance": "Size",
    "distance2": "Size2",
    "angle": "Angle",
}
NAMES = {
    "radius": tr("Radius"),
    "chord": tr("Chord Length"),
    "start": tr("Start Radius"),
    "end": tr("End Radius"),
    "distance": tr("Distance"),
    "distance2": tr("Distance 2"),
    "angle": tr("Angle"),
}
GREEDY = 1  # FreeCAD selection style where a click toggles a pick, like in Fusion's commands
NORMAL = 0
PICK_HELP = (
    tr("Click edges or faces of the part (or a feature in the timeline).\n"
    "Click a pick again to drop it.")
)
RULE_HELP = (
    tr("Click faces of the part or a feature in the timeline: every edge of them is rounded, "
    "also edges a later change adds (Rule).")
)
ROUND_HELP = (
    tr("Click the face to round: the top of a rib or a wall, also a curved or tapered one, or a "
    "rim. Its two side faces are found by themselves (Side Faces picks other ones).")
)
SIDES_HELP = tr("Click the two side faces the round should touch, one on each side of the center face.")
VARIABLE_HELP = (
    tr("Click on a picked edge to add a radius point there (or Add Point); click another edge "
    "to add it to the set. ✕ drops the set's edges.")
)
CLICK_SECONDS = 2.0  # a press on a Variable edge counts as "add a point" for this long


@contextlib.contextmanager
def quiet_errors():
    """While previewing, a failing step is explained in the dialog (Fusion does that)
    instead of in the Report view, the notification pop-ups and the console."""
    muted = []
    try:
        for name in App.Console.GetObservers():
            for kind in ("Err", "Wrn"):
                try:
                    if App.Console.GetStatus(name, kind):
                        App.Console.SetStatus(name, kind, False)
                        muted.append((name, kind))
                except Exception:
                    pass
    except Exception:
        pass
    try:
        yield
    finally:
        for name, kind in muted:
            try:
                App.Console.SetStatus(name, kind, True)
            except Exception:
                pass


def solid_base(body):
    """The feature a new fillet builds on: the body's current end, if it is a solid."""
    if body is None:
        return None
    tip = body.Tip
    if tip is None or not hasattr(tip, "Shape") or tip.Shape.isNull() or not tip.Shape.Solids:
        return None
    return tip


def _resolve(sel):
    """[(object, short element name)] of a selection entry ("" for a whole object)."""
    found = []
    subs = [s for s in sel.SubElementNames if s] or [""]
    for name in subs:
        found.append((sel.Object, name.split(".")[-1] if name else ""))
    return found


def picks_from_selection(body, info, base):
    """What is selected now, as refs on `base` (Fusion: F with edges already selected).
    Edges/faces of another step are matched by their geometry. A whole feature that is
    selected is not a pick: the timeline selects the item it was right-clicked on (to roll
    the marker there, say), and F then rounded every edge that feature made. Inside the
    dialog a click on a timeline feature still adds its edges."""
    refs = []
    if base is None or info is None:
        return refs
    for sel in Gui.Selection.getSelectionEx():
        for obj, name in _resolve(sel):
            if obj is None or not name:
                continue
            if obj.Name != base.Name:
                name = blend.same_element(obj, name, info)
            if name and info.pickable(name) and name not in refs:
                refs.append(name)
    return refs


def _combo(items, current=0):
    """Combo box; items are (label, value, enabled, tooltip). Disabled items are kinds
    Fusion has that Fission 180 cannot build yet: shown greyed with the reason."""
    box = QtWidgets.QComboBox()
    for label, value, enabled, tip in items:
        box.addItem(label, value)
        index = box.count() - 1
        if tip:
            box.setItemData(index, shown(tip), QtCore.Qt.ToolTipRole)
        if not enabled:
            item = box.model().item(index)
            if item is not None:
                item.setEnabled(False)
    box.setCurrentIndex(current)
    return box


def _select(box, value):
    """Show `value` in a combo without running its change handler."""
    index = box.findData(value)
    if index >= 0 and index != box.currentIndex():
        box.blockSignals(True)
        box.setCurrentIndex(index)
        box.blockSignals(False)


class _GlyphRelease(QtCore.QObject):
    """The release of a click whose press found an edge or face behind a construction plane
    (BlendPanel._behind_glyph): Qt's own event, seen before FreeCAD handles it; the pick is
    made once FreeCAD has (a timer of 0)."""

    def __init__(self, panel, widget):
        super().__init__()
        self.panel = panel
        self.widget = widget
        widget.installEventFilter(self)

    def remove(self):
        try:
            self.widget.removeEventFilter(self)
        except Exception:
            pass

    def eventFilter(self, obj, event):
        try:
            if (
                event.type() == QtCore.QEvent.MouseButtonRelease
                and event.button() == QtCore.Qt.LeftButton
            ):
                self.panel._released(pointer.global_pos())
        except Exception as exc:
            warn("fillet: %s" % exc)
        return False


class _Observer:
    """Selection events only queue work; the panel handles them a moment later, outside
    FreeCAD's click handling (feature guide rule 2)."""

    def __init__(self, panel):
        self.panel = panel

    def addSelection(self, doc, obj, sub, pnt):
        self.panel._selection_event(False)

    def removeSelection(self, doc, obj, sub):
        self.panel._selection_event(False)

    def setSelection(self, doc):
        self.panel._selection_event(False)

    def clearSelection(self, doc):
        self.panel._selection_event(True)


def _disabled_color():
    """The look's colour of greyed words (theme.py)."""
    try:
        from . import theme

        return theme.palette().get("disabled", "#7d8593")
    except Exception:
        return "#7d8593"


def _alive(obj):
    """False for None and for objects an undo (or a closed document) took away."""
    if obj is None:
        return False
    try:
        return (
            obj.isAttachedToDocument() if hasattr(obj, "isAttachedToDocument") else bool(obj.Name)
        )
    except Exception:
        return False


def _nodes(root, type_name):
    """Every Coin node of a type below `root` (pivy)."""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setType(getattr(coin, type_name).getClassTypeId())
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(root)
    paths = search.getPaths()
    return [paths[i].getTail() for i in range(paths.getLength())]


class _Looks:
    """Field changes on Coin nodes, remembered so restore() puts every old value back."""

    def __init__(self):
        self.saved = []  # (node, field name, old value or values)
        self.tags = set()
        # The nodes belong to FreeCAD's view providers, which may delete them (e.g. when a
        # recompute rebuilds a part's display). A Coin reference keeps each one alive until
        # restore(): writing to a deleted node crashes FreeCAD.
        self.held = []

    def done(self, tag):
        """True if `tag` was applied already (and marks it applied)."""
        if tag in self.tags:
            return True
        self.tags.add(tag)
        return False

    def set(self, node, field, value):
        if not any(node is n for n in self.held):
            node.ref()
            self.held.append(node)
        fld = getattr(node, field)
        if hasattr(fld, "getNum"):  # a multi-value field (per-face colours)
            old = [fld[i] for i in range(fld.getNum())]
        else:
            old = fld.getValue()
        self.saved.append((node, field, old))
        fld.setValue(value)

    def restore(self):
        for node, field, old in reversed(self.saved):
            try:
                fld = getattr(node, field)
                if isinstance(old, list):
                    fld.setValues(0, len(old), old)
                    fld.setNum(len(old))
                else:
                    fld.setValue(old)
            except Exception:
                pass
        for node in self.held:
            try:
                node.unref()
            except Exception:
                pass
        self.held = []
        self.saved = []
        self.tags = set()


class _DocumentWatch:
    """Undo/redo or closing the document while the dialog is open: FreeCAD lets Ctrl+Z run
    and it takes the dialog's own unfinished step away. The dialog then ends (cancelled)
    instead of working on objects that no longer exist; Ctrl+Y brings the step back."""

    def __init__(self, panel):
        self.panel = panel

    def slotUndoDocument(self, doc):
        self.panel._document_event(doc, False)

    def slotRedoDocument(self, doc):
        self.panel._document_event(doc, False)

    def slotDeletedDocument(self, doc):
        self.panel._document_event(doc, True)


class _Gate:
    """Only edges/faces that can be rounded (and whole features of the body) can be picked;
    everything else does not even light up under the mouse. Rule Fillet and Full Round take
    faces only."""

    # A click on a plane or axis drawn over the part is looked through by the dialog itself
    # (BlendPanel._behind_glyph: the edge near the pointer first): selection_ui's own
    # fall-through behind planes stays out, or the face behind was picked too
    looks_through = True

    def __init__(self, panel):
        self.panel = panel

    def allow(self, doc, obj, sub):
        try:
            panel = self.panel
            if panel._closed or panel.base is None or obj is None:
                return True
            if obj.Document.Name != panel._doc_name:
                return False  # another design (its own "Extrude" is not this part's)
            name = (sub or "").split(".")[-1]
            if obj.Name == panel.base.Name:
                return panel._pickable(name) if name else True
            if name:
                # (wave 7, components-2) an edge or face of ANOTHER body: while nothing is
                # picked yet the dialog moves to that body (Fusion rounds the edge you
                # click, whichever body or component it is on); with picks, it says why not
                return panel._other_body_pick(obj, name)
            return panel._is_body_feature(obj)  # a timeline click: round the edges it made
        except Exception:
            return False


class _PointPanel:
    """What a radius point's value box (blend_field.ValueField) talks to: the dialog, with
    the point's own key."""

    def __init__(self, panel):
        self.panel = panel

    @property
    def options(self):
        return {}

    @property
    def doc(self):
        return self.panel.doc

    @property
    def _closed(self):
        return self.panel._closed

    def _typed(self, key, value):
        self.panel._typed(key, value)

    def _formula_changed(self, key):
        self.panel._formula_changed(key)

    def _formula_failed(self, key, text):
        self.panel._formula_failed(key, text)


class PlaceBox(QtWidgets.QDoubleSpinBox):
    """The box of a radius point's position (0..1): a number, or a parameter or formula. `took`
    is told what a person typed there once it is done ("" for a plain number)."""

    def __init__(self, panel, took):
        super().__init__()
        self.panel = panel
        self.took = took  # took(text of a formula or "")
        self.failed = ""
        self.formula = None  # what was typed last (None: nothing since it was settled)
        self.setKeyboardTracking(False)  # a formula is read when it is done, not by the letter
        self.editingFinished.connect(self._done)

    def validate(self, text, pos):
        return QtGui.QValidator.Acceptable, text, pos

    def valueFromText(self, text):
        try:
            text = text.strip()
            self.failed = ""
            try:
                value = typed_number.plain(text)
                self.formula = ""
                return value
            except ValueError:
                pass
            from . import parameters

            value = float(parameters.read(self.panel.doc, text, "number").value)
            self.formula = text.lstrip("=").strip()
            return value
        except Exception as exc:
            self.failed, self.formula = str(exc), None
            return self.value()

    def _done(self):
        try:
            formula, self.formula = self.formula, None
            if self.failed:
                failed, self.failed = self.failed, ""
                self.panel._formula_failed("position", failed)
            elif formula is not None:
                self.took(formula)
        except Exception as exc:
            warn("Fillet radius point: %s" % exc)


class BlendPanel(Panel):
    """Shared dialog of Fillet and Chamfer. Subclasses add their fields (_fields)."""

    kind = "fillet"
    title = tr("Fillet")
    icon = "fillet"
    last = None  # the most recent panel (tests and diagnostics)

    def __init__(self, doc, feature=None, refs=None, info=None):
        """info: (base feature, blend.ShapeInfo of its shape) start() already made: kept when
        this dialog builds on that same feature and shape (the edge map of a big part took
        0.3 s to make again)."""
        super().__init__(doc, self.title if feature is None else tr("Edit {title}", title=self.title))
        type(self).last = BlendPanel.last = self
        self.target = feature
        self.created = feature is None
        self.body = feature.getParentGeoFeatureGroup() if feature else commands.find_body()
        if feature is None and info is not None and solid_base(self.body) is None:
            # (the component in use has no solid: the one start() found, until the first click says
            # which body it is, _follow_other_body; without one no click was ever taken)
            self.body = info[0].getParentGeoFeatureGroup()
        self.base = None
        self.info = None
        # The selection box: one row (selection set) per entry of spec["sets"], its picks in
        # groups[row]. Rule Fillet: groups[0] and refs2 are the two boxes' faces, features /
        # features2 the steps picked in them.
        self.spec = design_units.start_values(core.default_spec(self.kind), ("radius",), doc)
        self.spec["sets"] = [self._new_set()]
        self.groups = [[]]
        self.active = 0
        self.refs2 = []
        self.features = []
        self.features2 = []
        self.rule_box = 0
        self.row_formulas = {}  # (row, or None for the rule radius; value name) -> formula
        self.error = None
        # A size past what fits stops at the largest that works (value_limits.py): the limits
        # found, the size edited last ((row, value name, "typed" / "dragged" / "formula")),
        # whether its preview is still to come, and the sizes whose preview worked.
        self.limits = value_limits.Limiter()
        self.limits.key_now = self._limit_key_now  # a note goes when its inputs change
        # a number typed past the size refused when a limit was found is built, not held:
        # the sizes a fillet builds need not be one interval (value_limits.build_typed_past)
        self.limits.build_typed_past = True
        # ... and its search past the limit stops at a few refusals (a refused fillet can take
        # OpenCASCADE seconds: the Tesla Turbine's inlet, value_limits.GAP_REFUSALS)
        self.limits.gap_refusals = value_limits.GAP_REFUSALS
        self._edit = None
        self._edit_pending = False
        # Every size edited since the last preview that worked ((row, value name) -> "typed" /
        # "dragged" / "formula", in the order first edited), not only the last one: a second
        # box typed in while the first one's limit was still being looked for cut that search
        # off, and the refusal was then searched on the second box alone, with the first still
        # past what fits (the independent verifier, 2026-12-16: Distance 50, Tab, Distance 2 =
        # 2 within 0.3 s; the box kept 50, "Distance 50 mm is too big here", OK did nothing).
        self._edits = collections.OrderedDict()
        self._sources = {}  # (row, value name) -> how it was set last (typed, dragged, formula)
        # the sizes held at their limits since the last edit, (row, value name) -> its note,
        # and the inputs (_limit_key) they were held for: their notes show together
        self._held_lines = collections.OrderedDict()
        self._held_key = None
        self._spec_ok = None  # the settings of the last preview that worked
        self._ok_greyed = None  # the OK button while it is greyed with a refusal's reason
        self._ok_tip = None  # ... and its own tooltip and style
        self._ok_style = None
        self._limiting = False
        self._good_values = {}
        self._typed_sizes = {}  # (row, value name) -> the number typed last (its note)
        # the sizes (_sizes_key) the error shown was about: an error is never shown for
        # other sizes than the boxes hold (Luca's screenshot, 2026-12-15: "Radius 4.39 mm is
        # too big here" under a box that held 4.03 mm)
        self._error_for = None
        self._built_for = None  # the sizes the step was built with last (its own words)
        # the sizes at which FreeCAD's own step failed although the check passed: Fission
        # 180's step holds them (it builds what was checked)
        self._plain_fails = set()
        # the size now is built only by another route than the kernel's one run
        # (fillet_robust), and the own step this dialog made only for that (_uses_step)
        self._robust = False
        self._for_route = False
        self.arrows = []  # (ArrowDragger, spot, origin, direction) in global coordinates
        from . import preview

        self.enter_key = preview.EnterKey(self._enter)
        self.value_boxes = ValueBoxes(self)  # the value box next to each arrow
        self.fields = {}  # option name -> ValueField
        self.point_rows = []  # (position box, radius ValueField, remove button) of Variable
        self.point_runs = []  # the label of each radius point's run (several runs only)
        self.formula_error = ""
        self.keep = None  # blend.References of the later steps (kept on their edges)
        self._saving = None
        self.observer = None
        self.gate = False
        self._style = None
        self._shown = []  # names on base FreeCAD shows selected (the picks + chains)
        self._cleared = False
        self._syncing = False
        self._accepted = False
        self._looks = _Looks()  # Coin-level look of the preview, undone at the end
        self._ghost = False  # the preview is shown (before-shape see-through)
        self.view = None
        self._keys = None
        self._mouse = None
        self._click = None  # (time, edge name, point) of a press on a Variable row's edge
        self._watch = None
        self._held = []  # QShortcuts switched off while the dialog is open
        self._doc_name = doc.Name
        self._events = QtCore.QTimer()
        self._events.setSingleShot(True)
        self._events.setInterval(30)
        self._events.timeout.connect(self._process_selection)
        self._hint = QtCore.QTimer()
        self._hint.setSingleShot(True)
        self._hint.setInterval(450)
        self._hint.timeout.connect(self._compute_hint)
        # the live picture while a size arrow is dragged (fillet_live.py)
        self._live = None  # its Overlay
        self._live_key = None  # the picks and options its picture was made for
        self._live_failed = None  # a key the picture could not be made for (not retried)
        self._live_hid = False  # the preview solid is hidden behind the picture

        if feature is not None:
            self._read(feature)
        else:
            self.base = solid_base(self.body)
        if self.base is not None and not self.base.Shape.isNull():
            self.info = _same_info(info, self.base) or blend.ShapeInfo(self.base.Shape)
            if feature is not None:
                self.row_formulas = fillet_sets.set_anew(
                    self.info, self.spec, self.groups, self.row_formulas
                )
        try:
            # what the later steps are attached to, before this dialog changes anything
            self.keep = blend.References(self.body, feature if feature is not None else self.base)
        except Exception as exc:
            warn("%s: later steps not tracked: %s" % (self.title, exc))

        self._build()
        self._load_row()
        self.finish_layout()
        self.limit_label = value_limits.note_label()  # "Largest that fits here: 3.47 mm"
        self.layout.addRow(self.limit_label)
        try:
            self._start(refs)
        except Exception as exc:  # never leave a half-open dialog without a reason
            self._say("⚠ " + str(exc))
            warn("%s could not start picking: %s" % (self.title, exc))

    def _read(self, feature):
        """An existing step's settings and picks (FreeCAD's or Fission 180's)."""
        from . import preview

        if fillet_sets.is_sets(feature):
            base, spec, flat, refs2, features, features2 = fillet_sets.read(feature)
            self.base, self.spec = base, spec
            self.groups = core.split_refs(spec, flat) or [[]]
            while len(self.groups) < len(spec["sets"]):
                self.groups.append([])
            if not spec["sets"]:
                spec["sets"].append(self._new_set(spec.get("mode", "fillet")))
            self.refs2, self.features, self.features2 = refs2, features, features2
            for prop in feature.PropertiesList:
                row, option = fillet_sets.prop_key(spec, prop)
                if option is not None:
                    formula = preview.formula_of(feature, prop)
                    if formula:
                        self.row_formulas[(row, option)] = formula
        else:
            self.base, flat = blend.refs_of(feature)
            self.spec["sets"][0].update(blend.read(feature))
            self.groups = [list(flat)]
            for key, prop in PROPS.items():
                formula = preview.formula_of(feature, prop)
                if formula:
                    self.row_formulas[(0, key)] = formula

    # -- the rows of the selection box ---------------------------------------------------------
    @property
    def mode(self):
        return self.spec.get("mode", "fillet")

    @property
    def refs(self):
        """The picks of the row (Rule Fillet: the box) that clicks go into now."""
        if self.mode == "rule":
            return self.refs2 if self.rule_box == 1 else self.groups[0]
        return self.groups[self.active]

    @refs.setter
    def refs(self, value):
        value = list(value)
        if self.mode == "rule" and self.rule_box == 1:
            self.refs2 = value
        elif self.mode == "rule":
            self.groups[0] = value
        else:
            self.groups[self.active] = value

    @property
    def options(self):
        """The values the dialog's boxes edit now: the active row (Rule Fillet: the step)."""
        if self.mode == "rule":
            return self.spec
        return self.spec["sets"][self.active]

    def _row_key(self):
        return None if self.mode == "rule" else self.active

    def _has_picks(self):
        if self.mode == "rule":
            return bool(self.groups[0] or self.features)
        return any(self.groups)

    def _needs_step(self):
        """Fission 180's own step is needed (FreeCAD's holds one row of one constant size)."""
        return core.needs_step(self.spec, self.groups)

    def _native_row(self):
        """The row a FreeCAD Fillet / Chamfer holds (the only row with picks)."""
        for i, group in enumerate(self.groups):
            if group:
                return i
        return self.active

    def _largest_size(self, row):
        """The size of fillet row `row` a "too big" is most likely about: the radius, the
        chord, the largest of a Variable row's radii, the larger of Asymmetric's distances
        (the limit the dialog then says is that one's)."""
        data = self.spec["sets"][row]
        rtype = data.get("radius_type", "constant")
        if rtype == "chord":
            return "chord"
        if rtype == "variable":
            sizes = [("start", float(data.get("start", 1.0))), ("end", float(data.get("end", 1.0)))]
            sizes += [("pt%d" % k, float(p[1])) for k, p in enumerate(data.get("points", []))]
            return max(sizes, key=lambda item: item[1])[0]
        if rtype == "asymmetric":
            d1, d2 = float(data.get("distance", 1.0)), float(data.get("distance2", 1.0))
            return "distance2" if d2 > d1 else "distance"
        return "radius"

    def _flat(self):
        """Every row's picks as one list (the step's Picks), with each row's count."""
        flat, counts = core.join_refs(self.groups)
        for row, count in zip(self.spec["sets"], counts):
            row["count"] = count
        return flat

    # -- layout -------------------------------------------------------------------------
    def _build(self):
        self._type_row()
        rows = QtWidgets.QWidget()
        line = QtWidgets.QHBoxLayout(rows)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(4)
        self.rows = QtWidgets.QListWidget()
        self.rows.setObjectName("Fission180BlendRows")
        self.rows.setToolTip(tr("The selection sets of this step: each has its own size"))
        self.rows.currentRowChanged.connect(self._row_clicked)
        buttons = QtWidgets.QVBoxLayout()
        buttons.setSpacing(2)
        self.add_row_button = QtWidgets.QToolButton()
        self.add_row_button.setText("+")
        self.add_row_button.setToolTip(tr("Add a selection set with its own size"))
        self.add_row_button.clicked.connect(self._add_row)
        self.remove_row_button = QtWidgets.QToolButton()
        self.remove_row_button.setText("−")
        self.remove_row_button.setToolTip(tr("Remove the selected set"))
        self.remove_row_button.clicked.connect(self._remove_row)
        buttons.addWidget(self.add_row_button)
        buttons.addWidget(self.remove_row_button)
        buttons.addStretch(1)
        line.addWidget(self.rows, 1)
        layout_items.add_layout(line, buttons)
        self.rows_widget = rows
        self.layout.addRow(tr("Sets"), rows)
        self.rule_rows()
        self.select_button, self.clear_button, row = self._select_row(0)
        self.select_label = QtWidgets.QLabel("Edges/Faces/Features")
        self.layout.addRow(self.select_label, row)
        self.select2_button, self.clear2_button, row2 = self._select_row(1)
        self.select2_label = QtWidgets.QLabel(tr("Faces/Features 2"))
        self.layout.addRow(self.select2_label, row2)
        self.select2_row = row2
        self.help = QtWidgets.QLabel(PICK_HELP)
        self.help.setWordWrap(True)
        self.help.setStyleSheet("color: #9aa4b1;")
        self.layout.addRow(self.help)
        self.chain = QtWidgets.QCheckBox()
        self.chain.setChecked(True)
        self.chain.setToolTip(
            tr("On: edges tangent to a picked edge are rounded with it. Off: only the picked "
            "edges (the round stops where a tangent edge begins).")
        )
        self.chain.toggled.connect(self._chain_toggled)
        self.chain_label = QtWidgets.QLabel(tr("Tangent Chain"))
        self.layout.addRow(self.chain_label, self.chain)
        self._fields()
        self.formulas = QtWidgets.QLabel("")  # values that follow a parameter / formula
        self.formulas.setWordWrap(True)
        self.formulas.setStyleSheet("color: #b8c7d9;")
        self.formulas.setVisible(False)  # shown when a box follows a formula
        self.layout.addRow(self.formulas)
        self._update_visible()
        self._refresh_rows()

    def _type_row(self):
        """Fusion's Type drop-down (the Fillet dialog has one)."""

    def rule_rows(self):
        """Rule Fillet's Rule drop-down (the Fillet dialog has one)."""

    def _select_row(self, box):
        row = QtWidgets.QWidget()
        line = QtWidgets.QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(4)
        button = QtWidgets.QPushButton(tr("Select"))
        button.setIcon(ui_icon("select"))
        button.setCheckable(True)
        button.setChecked(box == 0)
        button.setToolTip(PICK_HELP)
        button.setStyleSheet(
            "QPushButton:checked { background: #2f7fd1; color: white; border-radius: 3px; }"
        )
        button.clicked.connect(lambda *_a, b=box: self._choose_box(b))
        clear = QtWidgets.QToolButton()
        clear.setText("✕")
        clear.setToolTip(tr("Drop every pick of this set"))
        clear.clicked.connect(lambda *_a, b=box: self._clear_picks(b))
        line.addWidget(button, 1)
        line.addWidget(clear)
        return button, clear, row

    def _fields(self):
        raise NotImplementedError

    def _size_field(self, label, what, unit="mm"):
        field = ValueField(self, what, self.options.get(what, 1.0), unit=unit, minimum=0.0)
        self._ok_follows(field)
        self.fields[what] = field
        caption = QtWidgets.QLabel(label)
        self.layout.addRow(caption, field.widget)
        return field, caption

    def _ok_follows(self, field):
        """Typing in `field` gives a greyed OK back at once (OK takes what is typed)."""
        if field.edit is not None:
            field.edit.textEdited.connect(lambda *_a: self._ok_allow(True))

    def _show_row(self, widget, visible, label=None):
        widget.setVisible(visible)
        label = label or self.layout.labelForField(widget)
        if label is not None:
            label.setVisible(visible)

    def _update_visible(self):
        """Which rows of the dialog show (subclasses)."""
        rule = self.mode == "rule"
        self._show_row(self.rows_widget, not rule)
        self._show_row(self.select2_row, rule and self.spec.get("rule") == "between")
        self.select_label.setText(
            tr("Faces/Features")
            if rule
            else tr("Center Face") if self.mode == "full_round" else tr("Edges/Faces/Features")
        )
        self._show_row(self.chain, self.kind == "fillet" and self.mode == "fillet")

    def _row_text(self, i):
        row = self.spec["sets"][i]
        count = len(self.groups[i]) if i < len(self.groups) else 0
        if self.mode == "full_round":
            if count != 3:
                return tr("{set}: click a face", set=i + 1)
            size = self._round_radius(i)
            if size == 0.0:
                return tr("{set}: full round, r changes along it", set=i + 1)
            if size:
                return tr("{set}: full round, r {radius}", set=i + 1, radius=self._in_units(size))
            return tr("{set}: full round", set=i + 1)
        picks = trn("{n} pick", "{n} picks", count)
        if self.kind == "chamfer":
            ctype = row.get("chamfer_type", "equal")
            if ctype == "two":
                size = self._in_units(row.get("distance", 1.0), row.get("distance2", 1.0))
            elif ctype == "angle":
                size = "%s, %g°" % (
                    self._in_units(row.get("distance", 1.0)),
                    row.get("angle", 45.0),
                )
            else:
                size = self._in_units(row.get("distance", 1.0))
            return tfmt("{set}: {picks} · {size}", set=i + 1, picks=picks, size=size)
        rtype = row.get("radius_type", "constant")
        if rtype == "chord":
            size = tr("chord {size}", size=self._in_units(row.get("chord", 1.0)))
        elif rtype == "variable":
            sizes = self._in_units(row.get("start", 1.0), row.get("end", 1.0), joiner=" → ")
            size = tr("variable {sizes}", sizes=sizes)
        elif rtype == "asymmetric":
            sizes = self._in_units(row.get("distance", 1.0), row.get("distance2", 1.0))
            size = (
                tr("asymmetric {sizes}, flipped", sizes=sizes)
                if row.get("flip")
                else tr("asymmetric {sizes}", sizes=sizes)
            )
        else:
            size = self._in_units(row.get("radius", 1.0))
        return tfmt("{set}: {picks} · {size}", set=i + 1, picks=picks, size=size)

    def _in_units(self, *values, joiner=" / "):
        """Lengths (mm) as the dialog writes them: in the design's units ("0.02 in" in an
        inch design: the rows read millimetres there; wave 7, from builder params), several
        of them with the unit once ("1 / 2 mm")."""
        from . import design_units

        try:
            texts = [design_units.length_text(float(v), self.doc) for v in values]
            unit = texts[-1].rsplit(" ", 1)[-1]
            return joiner.join(t.rsplit(" ", 1)[0] for t in texts) + " " + unit
        except Exception:
            return joiner.join("%g" % float(v) for v in values) + " mm"

    def _round_radius(self, i):
        try:
            chain = bool(self.spec["sets"][i].get("chain", False))
            return fillet_sets.full_round_size(self.info.shape, self.groups[i], chain)
        except Exception:
            return None

    def _refresh_rows(self):
        if not hasattr(self, "rows"):
            return
        self.rows.blockSignals(True)
        try:
            while self.rows.count() > len(self.spec["sets"]):
                self.rows.takeItem(self.rows.count() - 1)
            for i in range(len(self.spec["sets"])):
                text = self._row_text(i)
                if i < self.rows.count():
                    if self.rows.item(i).text() != text:
                        self.rows.item(i).setText(text)
                else:
                    self.rows.addItem(text)
            self.rows.setCurrentRow(self.active)
        finally:
            self.rows.blockSignals(False)
        self.remove_row_button.setEnabled(len(self.spec["sets"]) > 1)
        # as tall as its rows (2 to 5), so no row hides half under the list's edge
        try:
            # (a row's size hint is not known before the list is shown: the font's height
            # with the theme's padding is the floor)
            line = max(self.rows.sizeHintForRow(0), self.rows.fontMetrics().height() + 6, 18)
            shown = min(max(self.rows.count(), 2), 5)
            self.rows.setFixedHeight(line * shown + 2 * self.rows.frameWidth() + 6)
            if self.rows.count() <= 5:
                self.rows.scrollToTop()
            else:
                self.rows.scrollToItem(self.rows.item(self.active))
        except Exception:
            pass

    def _row_clicked(self, index):
        try:
            if 0 <= index < len(self.spec["sets"]) and index != self.active:
                self._activate(index)
        except Exception as exc:
            warn("%s set: %s" % (self.title, exc))

    def _activate(self, index, rebuild=True):
        """Make row `index` the one clicks go into and the boxes edit."""
        self.active = index
        self._load_row()
        self._refresh_rows()
        if rebuild:
            self._refs_changed(recompute=False)

    def _new_set(self, mode="fillet"):
        """A selection set with the sizes a new one starts with, in the design's units."""
        lengths = ("radius", "chord", "start", "end", "distance", "distance2")
        return design_units.start_values(core.new_set(self.kind, mode), lengths, self.doc)

    def _add_row(self, *_):
        """Fusion's "+": a new, empty selection set with the sizes of the current one."""
        try:
            if self._closed:
                return
            like = self.spec["sets"][self.active]
            self.spec["sets"].append(core.new_set(self.kind, self.mode, like))
            self.groups.append([])
            for (row, key), formula in list(self.row_formulas.items()):
                if row == self.active:
                    self.row_formulas[(len(self.groups) - 1, key)] = formula
            self._activate(len(self.groups) - 1)
            self.help.setText(tr("Set {set}: click the edges for this size.", set=len(self.groups)))
        except Exception as exc:
            warn("%s +: %s" % (self.title, exc))

    def _remove_row(self, *_):
        try:
            if self._closed or len(self.spec["sets"]) < 2:
                return
            gone = self.active
            del self.spec["sets"][gone]
            del self.groups[gone]
            moved = {}
            for (row, key), formula in self.row_formulas.items():
                if row is None or row < gone:
                    moved[(row, key)] = formula
                elif row > gone:
                    moved[(row - 1, key)] = formula
            self.row_formulas = moved
            # (the sizes still to be built keep their sets' new numbers)
            self._edits = collections.OrderedDict(
                ((row if row is None or row < gone else row - 1, key), source)
                for (row, key), source in self._edits.items()
                if row != gone
            )
            self._held_lines.clear()
            self.active = max(0, gone - 1)
            self._load_row()
            self._refresh_rows()
            self._sync()
            self._refs_changed()
        except Exception as exc:
            warn("%s −: %s" % (self.title, exc))

    def _choose_box(self, box):
        """Rule Fillet's two selection boxes: clicks go into the one chosen."""
        self.rule_box = box if self.mode == "rule" else 0
        self.select_button.setChecked(self.rule_box == 0)
        self.select2_button.setChecked(self.rule_box == 1)

    def _load_row(self):
        """The boxes show the active row's values and formulas (subclasses add theirs)."""
        key = self._row_key()
        for what, field in self.fields.items():
            value = self.options.get(what)
            if value is not None:
                field.set_value(float(value))
            field.set_formula(self.row_formulas.get((key, what), ""))
        if hasattr(self, "formulas"):
            self.show_formulas()

    # -- starting -----------------------------------------------------------------------
    def _start(self, refs):
        if self.base is None or self.info is None:
            self._say(tr("⚠ Make a solid first (Create Sketch, then Extrude)."))
            return
        if self.target is not None:
            missing = 0
            for i, group in enumerate(self.groups):
                kept = [r for r in group if self._pickable(r)]
                if self.mode == "full_round" and len(kept) != len(group):
                    kept = []
                missing += len(group) - len(kept)
                self.groups[i] = kept
            kept2 = [r for r in self.refs2 if self._pickable(r)]
            missing += len(self.refs2) - len(kept2)
            self.refs2 = kept2
            if missing:
                self._say(
                    tr("⚠ {missing} picked edge(s) no longer exist after an earlier change. "
                    "Pick them again.", missing=missing)
                )
        elif refs:
            self.groups[0] = [r for r in refs if self.info.pickable(r)]
        self._prepare_display()
        Gui.Selection.clearSelection()
        self.observer = _Observer(self)
        Gui.Selection.addObserver(self.observer)
        self._watch = _DocumentWatch(self)
        App.addDocumentObserver(self._watch)
        try:
            Gui.Selection.addSelectionGate(_Gate(self))
            self.gate = True
        except Exception as exc:
            warn("selection filter unavailable: %s" % exc)
        try:
            self._style = NORMAL
            Gui.Selection.setSelectionStyle(GREEDY)
        except Exception:
            self._style = None
        try:
            self.view = Gui.ActiveDocument.ActiveView
            self._keys = self.view.addEventCallback("SoKeyboardEvent", self._key)
            self._mouse = self.view.addEventCallback("SoMouseButtonEvent", self._mouse_event)
        except Exception as exc:
            warn("%s: Esc key unavailable: %s" % (self.title, exc))
        self._hold_delete(True)
        try:
            self._saving = SaveFinishes(self)
        except Exception as exc:
            warn("%s: Ctrl+S guard unavailable: %s" % (self.title, exc))
        self._sync()
        self._refresh_rows()
        self._refs_changed()
        if self.target is not None:
            self._show_preview(self._has_picks())

    def _document_event(self, doc, closing):
        try:
            if self._closed or getattr(doc, "Name", None) != self._doc_name:
                return
            if closing:
                self._abandon()
            else:
                QtCore.QTimer.singleShot(0, self._undone)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _undone(self):
        """Ctrl+Z / Ctrl+Y ran while the dialog was open: end it, keeping what undo did."""
        if self._closed:
            return
        try:
            self._accepted = False
            self._timer.stop()
            self.cleanup()
            from . import transactions

            # (also when nothing was in it yet: its name stayed the open undo step, and the
            # next change anywhere was filed under "Fillet")
            transactions.close(self.doc, abort=True)
            self._close()
            log("%s ended by undo" % self.title)
        except Exception as exc:
            warn("%s could not end after undo: %s" % (self.title, exc))

    def _abandon(self):
        """The document is closing: let go of everything without touching it."""
        self.base = self.target = self.body = None
        self._looks = _Looks()
        self._live = None  # its view goes with the document
        self.cleanup()
        try:
            from . import taskui

            if taskui.current() is self:
                taskui.set_current(None)
            QtCore.QTimer.singleShot(0, Gui.Control.closeDialog)
        except Exception:
            pass

    def _hold_delete(self, hold):
        """The picks are a real FreeCAD selection: the Delete key would try to delete the part
        they belong to (with a pop-up), and FreeCAD's delete step would also close this
        dialog's own undo step, so Cancel could no longer take the fillet away. While the
        dialog is open the key does nothing (typing in a field still works)."""
        try:
            if hold:
                from . import shortcuts

                for key in ("Del", "Backspace"):
                    entry = shortcuts._bound.get(shortcuts.normalise(key))
                    if entry is not None and entry[1].isEnabled():
                        entry[1].setEnabled(False)
                        self._held.append(entry[1])
            else:
                for shortcut in self._held:
                    shortcut.setEnabled(True)
                self._held = []
        except Exception as exc:
            warn("%s: Delete key: %s" % (self.title, exc))

    def _key(self, info):
        """Keys pressed over the 3D view, like in Fusion: Esc cancels, Enter is OK (FreeCAD
        only listens to them while the task panel has the keyboard focus)."""
        try:
            key = info.get("Key")
            if self._closed or pointer.buttons() != QtCore.Qt.NoButton:
                return  # never while an arrow is being dragged
            if self.enter_key.seen(info) or info.get("State") != "UP":
                return
            if key == "ESCAPE":
                QtCore.QTimer.singleShot(0, self._escape)
        except Exception as exc:
            warn("%s key: %s" % (self.title, exc))

    def _mouse_event(self, info):
        """A press on the edge of a Variable row: remembered, so the click adds a radius point
        there instead of dropping the edge (nothing is built here: rule 2). A press on an
        origin or construction plane's square or axis: the edge or face behind it is picked
        (_behind_glyph)."""
        try:
            if self._closed or info.get("State") != "DOWN" or info.get("Button") != "BUTTON1":
                return
            self._behind_glyph(info.get("Position"))
            if self._variable_row() is None:
                return
            from . import joints_ui

            # (as the click takes it: of an edge in an inside corner getObjectInfo says one of the two faces)
            found = joints_ui.object_info(self.view, tuple(info.get("Position")))
            if not found or found.get("Object") != self.base.Name:
                return
            name = (found.get("Component") or "").split(".")[-1]
            if name not in self._variable_chain():
                return
            point = App.Vector(found["x"], found["y"], found["z"])
            placement = self.body.getGlobalPlacement() if self.body else App.Placement()
            self._click = (time.time(), name, placement.inverse().multVec(point))
        except Exception as exc:
            warn("%s click: %s" % (self.title, exc))

    def _behind_glyph(self, position):
        """Fusion lets a command pick only what it takes: a click on an edge or a face behind
        a construction plane's square reaches the edge (the surfboard's fin edges lay behind
        the offset planes, and every click took a plane: replay-b, wave 7). On the press the
        edge or face behind is found; FreeCAD's own click then selects the plane (or
        nothing); once the button is let go (_GlyphRelease) the edge or face is picked, or
        dropped when it was picked already."""
        self._behind = None
        try:
            from . import profile_pick

            pixel = tuple(position)
            hits = profile_pick.under(self.view, pixel)
            if not hits or not profile_pick.is_glyph(hits[0][0]):
                return
            base = self.base

            def usable(obj, short):
                return obj.Name == base.Name and short.startswith(("Edge", "Face"))

            found = profile_pick.behind_glyphs(self.view, pixel, usable)
            # an edge a few pixels away comes before the face it bounds (a person aims at
            # the edge; the pixel itself is often on the face beside it)
            near = [
                hit
                for hit in profile_pick.under(self.view, pixel, 4)
                if usable(hit[0], hit[1]) and hit[1].startswith("Edge")
            ]
            if near:
                found = near[0]
            if found is None:
                return
            if getattr(self, "_release", None) is None:
                widget = taskui.view_widget()
                if widget is not None:
                    self._release = _GlyphRelease(self, widget)
            self._behind = (pointer.global_pos(), base.Name, found[1])
        except Exception as exc:
            warn("%s click: %s" % (self.title, exc))

    def _released(self, at):
        behind, self._behind = getattr(self, "_behind", None), None
        if behind is None or self._closed:
            return
        pressed, obj_name, name = behind
        if (at - pressed).manhattanLength() > 4:
            return  # a drag (an orbit), not a click
        doc = self._doc_name

        def pick():
            if self._closed:
                return
            try:
                if name in self._shown:
                    Gui.Selection.removeSelection(doc, obj_name, name)
                else:
                    Gui.Selection.addSelection(doc, obj_name, name)
            except Exception as exc:
                warn("%s pick behind a plane: %s" % (self.title, exc))

        QtCore.QTimer.singleShot(0, pick)

    def _escape(self):
        try:
            if not self._closed:
                self.reject()
        except Exception as exc:
            warn("%s could not cancel: %s" % (self.title, exc))

    def _enter(self):
        """OK; if the fillet cannot be made yet the dialog stays open and says why."""
        try:
            if not self._closed:
                self.accept()
        except Exception as exc:
            warn("%s could not finish: %s" % (self.title, exc))

    # -- the picks ----------------------------------------------------------------------
    def _pickable(self, name):
        if self.info is None or not name:
            return False
        if self.mode in ("rule", "full_round") and not name.startswith("Face"):
            return False
        return self.info.pickable(name)

    def _row_chained(self, row):
        """Tangent Chain of set `row` (a setting of each set; always on for a chamfer and
        Rule Fillet)."""
        if self.kind != "fillet" or self.mode != "fillet" or row is None:
            return True
        rows = self.spec["sets"]
        return bool(rows[row].get("tangent_chain", True)) if row < len(rows) else True

    def _display_of(self, ref, chained=True):
        if ref.startswith("Edge") and chained:
            return self.info.chain(ref)
        return [ref]

    def _round_chain(self, i):
        """Full Round: the centre faces of row i (the ones joined smoothly to it too)."""
        from . import full_round

        group = self.groups[i] if i < len(self.groups) else []
        if self.mode != "full_round" or len(group) != 3:
            return []
        return full_round.used_centers(
            self.info.shape, *group, bool(self.spec["sets"][i].get("chain", False))
        )

    def _display_set(self):
        names = []
        lists = [(i, g) for i, g in enumerate(self.groups)]
        if self.mode == "rule":
            lists.append((None, self.refs2))
        for row, refs in lists:
            for ref in refs:
                for name in self._display_of(ref, self._row_chained(row)):
                    if name not in names:
                        names.append(name)
            if self.mode == "full_round" and row is not None:
                names += [n for n in self._round_chain(row) if n not in names]
        return names

    def _sync(self):
        """Make FreeCAD's selection show exactly the picks (and their tangent chains)."""
        if self.base is None:
            return
        want = self._display_set()
        shown = list(want)
        if self._events.isActive():
            # Clicks not handled yet (they came in while a preview was built): keep them as
            # they are for _process_selection, which compares the selection with _shown.
            # Wiping them lost a pick: seven edges clicked, six taken (CI's
            # inspect_analysis_curvature), a lid corner of the Pi 5 case.
            current = self._base_selection()
            want = [n for n in want if n in current or n not in self._shown]
            want += [n for n in current if n not in want and n not in self._shown]
        self._syncing = True
        try:
            Gui.Selection.clearSelection()
            if want:
                Gui.Selection.addSelection(self.base, want)
        finally:
            self._syncing = False
        self._shown = shown

    def _base_selection(self):
        """Element names of the part before the blend that FreeCAD has selected now."""
        names = []
        try:
            for sel in Gui.Selection.getSelectionEx(self._doc_name):
                for obj, name in _resolve(sel):
                    if obj is not None and name and obj.Name == self.base.Name:
                        names.append(name)
        except Exception as exc:
            warn("%s selection: %s" % (self.title, exc))
        return names

    def _selection_event(self, cleared):
        if self._syncing or self._closed:
            return
        self._cleared = self._cleared or cleared
        self._events.start()

    def _process_selection(self):
        try:
            if self._closed or self.base is None:
                return
            cleared, self._cleared = self._cleared, False
            self.help.setText(self._help_text())  # (a timeline click below says what it added)
            names, features = [], []
            picked = [
                (obj, name)
                for sel in Gui.Selection.getSelectionEx(self._doc_name)
                for obj, name in _resolve(sel)
            ]
            self._follow_other_body(picked)  # (wave 7, components-2) may change self.base
            for obj, name in picked:
                if obj is None:
                    continue
                if not name:
                    features.append(obj)
                elif obj.Name == self.base.Name:
                    names.append(name)
            changed = False
            if not cleared:  # a pick that is no longer selected was clicked again: drop it
                for name in self._shown:
                    if name not in names:
                        if self._point_click(name):
                            changed = True
                            continue
                        changed = self._drop(name) or changed
            for name in names:
                if name not in self._shown:
                    changed = self._add(name) or changed
            for obj in features:
                changed = self._add_feature(obj) or changed
            self._sync()
            if changed:
                self._refresh_rows()
                self._refs_changed()
        except Exception as exc:
            warn("%s pick: %s" % (self.title, exc))

    # -- an edge of another body (wave 7, components-2) ------------------------------------
    def _other_solid_body(self, obj):
        """The body whose current solid ``obj`` is, when that is another body than the
        dialog's; else None."""
        try:
            body = obj.getParentGeoFeatureGroup()
            if body is None or body is self.body or body.TypeId != "PartDesign::Body":
                return None
            return body if solid_base(body) is obj else None
        except Exception:
            return None

    def _other_body_pick(self, obj, name):
        """The selection gate's answer for an edge or face of another body: it can be
        clicked while this (new) fillet has no pick yet; the dialog then moves to that
        body. With picks it cannot, and the dialog says why (a click that did nothing, with
        no word, looked broken)."""
        body = self._other_solid_body(obj)
        if body is None or not (name.startswith("Edge") or name.startswith("Face")):
            return False
        if self.target is None and not self._has_picks() and not self.refs2:
            return True
        try:
            from . import components

            here = components.home_text(self.body, self.doc)
            there = components.home_text(body, self.doc)
            self.help.setText(
                tr("One chamfer step works on one body: this one on {body}. Press OK, then start Chamfer "
                "again for {other_body}.", body=here, other_body=there)
                if self.kind == "chamfer"
                else tr("One fillet step works on one body: this one on {body}. Press OK, then start Fillet "
                "again for {other_body}.", body=here, other_body=there)
            )
        except Exception:
            pass
        return False

    def _follow_other_body(self, picked):
        """A first click on an edge or face of another body: the dialog works on that body
        from now on (its part before the blend, its later steps), whichever component it is
        in; the active component stays as it is and the dialog says where the step goes."""
        if self.target is not None or self._has_picks() or self.refs2:
            return False
        for obj, name in picked:
            if obj is None or not name or obj.Name == self.base.Name:
                continue
            body = self._other_solid_body(obj)
            if body is None:
                continue
            base = solid_base(body)
            try:
                self._restore_display()
                self.body, self.base = body, base
                self.info = blend.ShapeInfo(base.Shape)
                self._shown = []
                try:
                    self.keep = blend.References(body, base)
                except Exception as exc:
                    warn("%s: later steps not tracked: %s" % (self.title, exc))
                self._prepare_display()
                try:  # the body the step goes into (the hook in taskui gives the active
                    # component its own body back when the dialog closes)
                    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
                except Exception:
                    pass
                from . import components

                note = components.outside_note(body, self.title.lower(), self.doc)
                if note:
                    self._say(note)
                log("%s moved to %s" % (self.title.lower(), body.Label))
                return True
            except Exception as exc:
                warn("%s: could not move to %s: %s" % (self.title, body.Label, exc))
                return False
        return False

    def _help_text(self):
        if self.mode == "rule":
            return RULE_HELP
        if self.mode == "full_round":
            return ROUND_HELP
        if self._variable_row() is not None:
            return VARIABLE_HELP
        return PICK_HELP

    def _add(self, name):
        if not self._pickable(name):
            return False
        if self.mode == "full_round" and self._hand is not None:
            return self._add_side(name)
        if self.mode == "full_round":
            try:
                side1, side2 = fillet_sets.side_faces(self.info.shape, name)
                self.spec["sets"][self.active]["chain"] = True
            except core.SetError as exc:
                self.help.setText(str(exc))
                return False
            for i, group in enumerate(self.groups):
                if i != self.active and name in group:
                    self.groups[i] = []
            self.groups[self.active] = [side1, name, side2]
            return True
        if name in self.refs:
            return False
        # an edge belongs to one set: picked into another set, it moves there
        for i, group in enumerate(self.groups):
            if group is not self.refs and name in group:
                group.remove(name)
        if self.mode == "rule":
            other = self.groups[0] if self.rule_box == 1 else self.refs2
            if name in other:
                other.remove(name)
        self.refs.append(name)
        return True

    # -- Full Round's side faces picked by hand (Fusion: for when the ones found are not meant)
    _hand = None  # {"center", "sides": [picked so far], "found": the set as it was}

    def _sides_toggled(self, on):
        try:
            group = self.refs
            if on and len(group) == 3:
                self._hand = {"center": group[1], "sides": [], "found": list(group)}
                self.groups[self.active] = [group[1]]
                self.help.setText(SIDES_HELP)
            else:
                if self._hand is not None and len(self.refs) != 3:
                    self.groups[self.active] = self._hand["found"]  # (not finished: as before)
                self._hand = None
                self.help.setText(self._help_text())
            self._sync()
            self._show_sides()
            self._refresh_rows()
            self._refs_changed(recompute=self._hand is None)
        except Exception as exc:
            warn("side faces: %s" % exc)

    def _add_side(self, name):
        hand = self._hand
        if name == hand["center"] or name in hand["sides"]:
            return False
        hand["sides"].append(name)
        if len(hand["sides"]) < 2:
            self.groups[self.active] = [hand["center"]] + hand["sides"]
        else:
            self.groups[self.active] = [hand["sides"][0], hand["center"], hand["sides"][1]]
            self._hand = None
            self.help.setText(self._help_text())
        self._show_sides()
        return True

    def _show_sides(self):
        button = getattr(self, "sides_button", None)
        if button is None:
            return
        ready = len(self.refs) == 3
        button.blockSignals(True)
        button.setEnabled(ready or self._hand is not None)
        button.setChecked(self._hand is not None)
        button.blockSignals(False)
        if self._hand is not None:
            button.setText(tr("{count} of 2 picked", count=len(self._hand["sides"])))
        else:
            button.setText(tr("2 selected") if ready else tr("Automatic"))

    def _drop(self, name):
        if self._hand is not None:
            if name not in self._hand["sides"]:
                return False  # (the center face stays)
            self._hand["sides"].remove(name)
            self.groups[self.active] = [self._hand["center"]] + self._hand["sides"]
            self._show_sides()
            return True
        changed = False
        for i, group in enumerate(self.groups):
            if self.mode == "full_round":
                if name in group or name in self._round_chain(i):
                    self.groups[i] = []
                    changed = True
                continue
            chained = self._row_chained(i)
            kept = [r for r in group if name not in self._display_of(r, chained)]
            if len(kept) != len(group):
                self.groups[i] = kept
                changed = True
        kept2 = [r for r in self.refs2 if name not in self._display_of(r)]
        if len(kept2) != len(self.refs2):
            self.refs2 = kept2
            changed = True
        return changed

    def _is_body_feature(self, obj):
        body = self.body
        return (
            body is not None
            and obj is not self.target
            and obj.isDerivedFrom("PartDesign::Feature")
            and any(o.Name == obj.Name for o in body.Group)
        )

    def _add_feature(self, obj):
        if not self._is_body_feature(obj):
            return False
        if self.mode == "full_round":
            self.help.setText(ROUND_HELP)
            return False
        if self.mode == "rule":
            box = self.features2 if self.rule_box == 1 else self.features
            if any(o.Name == obj.Name for o in box):
                return False
            box.append(obj)
            self.help.setText(tr("{step} added: the rule rounds its edges.", step=obj.Label))
            return True
        edges = blend.feature_edges(obj, self.info)
        added = [e for e in edges if e not in self.refs]
        if not added:
            self.help.setText(tr("{step} has no sharp edges left to round here.", step=obj.Label))
            return False
        for name in added:
            self._add(name)
        self.help.setText(tr("{count} edge(s) of {step} added.", count=len(added), step=obj.Label))
        return True

    def _clear_picks(self, box=0):
        self._choose_box(box)
        if self.mode == "rule":
            if box == 1:
                changed = bool(self.refs2 or self.features2)
                self.refs2, self.features2 = [], []
            else:
                changed = bool(self.groups[0] or self.features)
                self.groups[0], self.features = [], []
        else:
            changed = bool(self.refs)
            self.refs = []
        if changed:
            self._sync()
            self._refresh_rows()
            self._refs_changed()

    def _refs_changed(self, recompute=True):
        self._show_sides()
        count = len(self.groups[0] if self.mode == "rule" else self.refs)
        if self.mode == "rule":
            count += len(self.features)
            count2 = len(self.refs2) + len(self.features2)
            self.select2_button.setText(tr("{count} selected", count=count2) if count2 else tr("Select"))
        self.select_button.setText(tr("{count} selected", count=count) if count else tr("Select"))
        if hasattr(self, "_remap_points"):
            self._remap_points()
        if hasattr(self, "_rebuild_points"):
            self._rebuild_points()
        self._limit_cancel()  # a search for the old picks
        self.limits.note = ""  # a limit found for the old picks no longer applies
        self._hide_live()  # it shows the old picks
        self._update_arrows()
        if recompute:
            self.schedule()

    # -- Variable radius points --------------------------------------------------------------
    def _variable_row(self):
        """The active row when it is a Variable row with its edge picked, else None."""
        if self.kind != "fillet" or self.mode != "fillet":
            return None
        row = self.spec["sets"][self.active]
        if row.get("radius_type") != "variable" or not self.refs:
            return None
        return row

    def _chained(self):
        return self._row_chained(self.active)

    def _variable_chain(self):
        """The names of every edge the active Variable row rounds (all its runs)."""
        try:
            found = fillet_sets.chain_points(self.info, self.refs, self._chained())
            return [found_edge[0] for found_edge in found]
        except Exception:
            return []

    def _point_click(self, name):
        """A click on the edge of a Variable row (it would drop the edge): a radius point is
        added there instead, like Fusion's green dot on the edge."""
        click, self._click = self._click, None
        row = self._variable_row()
        if row is None or click is None or click[1] != name:
            return False
        if time.time() - click[0] > CLICK_SECONDS:
            return False
        found = fillet_sets.position_of(self.info, self.refs, click[2], self._chained())
        if found is None:
            return False
        run, position = found
        return self._add_point(round(position, 3), run)

    def _add_point(self, position=None, run=0):
        """A radius point at `position` (0..1) along run `run` of the set (fillet_core.runs:
        its connected edges) with the radius the law has there now. None: the middle of the
        widest gap of any run (in mm)."""
        row = self._variable_row()
        if row is None:
            self.help.setText(tr("Pick the edge first, then add radius points on it."))
            return False
        points = [list(p) for p in row.get("points", [])]
        chained = self._chained()
        if position is None:
            lengths = fillet_sets.run_lengths(self.info, self.refs, chained) or [1.0]
            best = None
            for k, length in enumerate(lengths):
                marks = sorted([0.0, 1.0] + [p[0] for p in points if core.point_run(p) == k])
                for a, b in zip(marks, marks[1:]):
                    gap = (b - a) * length
                    if best is None or gap >= best[0] - 1e-9:  # (equal gaps: the last)
                        best = (gap, k, (a + b) / 2.0)
            run, position = best[1], round(best[2], 3)
        marks = [0.0, 1.0] + [p[0] for p in points if core.point_run(p) == run]
        if any(abs(position - m) < 0.02 for m in marks):
            self.help.setText(tr("There is already a radius point there."))
            return False
        try:
            _layout, laws = fillet_sets.variable_laws(self.info, row, self.refs, chained)
            radius = round(core.law(laws[run], position), 2)
        except (core.SetError, IndexError):
            radius = float(row.get("start", 1.0))
        points.append([position, radius, run] if run else [position, radius])
        order = sorted(range(len(points)), key=lambda k: (core.point_run(points[k]), points[k][0]))
        row["points"] = [points[k] for k in order]
        came = [k if k < len(points) - 1 else None for k in order]
        self.row_formulas = core.moved_formulas(self.row_formulas, self._row_key(), came)
        self.help.setText(
            tr("Radius point added at {position} (radius {radius}).", position="%g" % position, radius=self._in_units(radius))
        )
        return True

    # -- values ---------------------------------------------------------------------------
    def _value(self, row, what):
        if row is None:
            return float(self.spec.get(what, 1.0))
        data = self.spec["sets"][row]
        if what.startswith("pt"):
            k = int(what[2:])
            points = data.get("points", [])
            return float(points[k][1]) if k < len(points) else 0.0
        return float(data.get(what, 1.0))

    def _set_value(self, row, what, value):
        if row is None:
            self.spec[what] = value
            return
        data = self.spec["sets"][row]
        if what.startswith("pt"):
            k = int(what[2:])
            if k < len(data.get("points", [])):
                data["points"][k][1] = value
            return
        data[what] = value

    def _field_for(self, what):
        if what.startswith("pt"):
            k = int(what[2:])
            return self.point_rows[k][1] if k < len(self.point_rows) else None
        return self.fields.get(what)

    def _typed(self, what, value):
        """A new value from a box (typed number, formula, the box's arrows). A plain number
        past the largest size that fits (found already for these picks) is held there."""
        self.formula_error = ""
        row = self._row_key()
        field = self._field_for(what)
        formula = field is not None and bool(field.formula)
        if (
            not formula
            and abs(value - self._value(row, what)) <= 1e-12
            and any(held != (row, what) for held in self._held_lines)
        ):
            # the number the step has now, given again (its box left with Tab or a click,
            # OK): no new edit. The note of another size held at its limit meanwhile stays.
            self._ok_state()
            return
        self._ok_allow(True)
        source = "formula" if formula else "typed"
        self._edit = (row, what, source)
        self._edit_pending = True
        self._edited(row, what, source)
        self._limit_stale(row, what, -1.0 if formula else value)
        if formula:
            self.limits.note = ""  # a formula is never held at the limit
        else:
            self._typed_sizes[(row, what)] = value
            value = self._hold(row, what, value, typed=True)
        self._set_value(row, what, value)
        self._place_arrows(row, what)
        self._refresh_rows()
        self._show_live()
        self.schedule()

    def _place_arrows(self, row, what):
        value = self._value(row, what)
        for dragger, spot, _origin, _direction in self.arrows:
            if spot["what"] == what and spot.get("row") == row:
                dragger.set_distance(max(value, 0.0) * spot["per_unit"])

    def _dragged(self, spot, distance, released=False):
        """An arrow moved: the size follows it. Dragged back through its edge the size stops
        at MIN_DRAG, dragged past the largest size that fits it stops there (the arrow too,
        like the end of a slider), and when the mouse is let go the arrow comes back to the
        size shown."""
        what, row = spot["what"], spot.get("row")
        if row is not None and row != self.active and row < len(self.groups):
            self._activate(row, rebuild=False)  # dragging a set's arrow makes it the current one
        value = max(MIN_DRAG, round(distance / spot["per_unit"], 2))
        self._edit = (row, what, "dragged")
        self._sources[(row, what)] = "dragged"
        self._held_lines.clear()  # (a new edit: the note is about it, _hold)
        self._limit_stale(row, what, value)
        held = self._hold(row, what, value, typed=False)
        if held != value:
            value = held
            self._place_arrows_now(row, what, value)
        changed = abs(value - self._value(row, what)) > 1e-12
        if changed:
            self._edit_pending = True
            self._edited(row, what, "dragged")
            self._ok_allow(True)
        self._set_value(row, what, value)
        field = self._field_for(what)
        if field is not None:
            field.set_value(value)
            if field.formula:  # a dragged size is a plain number again (Fusion)
                field.formula = ""
                self._formula_changed(what)
        if released:
            self._place_arrows(row, what)
        if changed:
            self.formula_error = ""
            self._refresh_rows()
            # the picture follows the arrow at once (a few ms); the exact solid waits for the
            # mouse to rest or be let go (schedule with settle), as Draft's does
            live = self._show_live()
            self.schedule(settle=live)
        elif self.limits.note and not self.error:
            self.show_status()

    # -- sizes past what fits (value_limits.py) -----------------------------------------------
    def _unit(self, what):
        return "deg" if what == "angle" else "mm"

    def _limit_key(self, row, what, spec=None, also=()):
        """The inputs the largest size of (row, what) depends on: the part before the blend,
        every set's picks and every other value (not the one being changed). `spec`: other
        settings than the dialog's now (others_back); `also`: more sizes left out [(row, value
        name)] (the inputs of several held sizes at once: their note)."""
        spec = copy.deepcopy(self.spec if spec is None else spec)
        self._put(spec, row, what, None)
        for other_row, other in also:
            self._put(spec, other_row, other, None)
        for one in spec.get("sets", []):
            # (how many picks a set has is in self.groups below; "count" is only written
            # when Fission 180's own step takes over, which can happen in the middle of a
            # search (fillet_robust), and the note made before it was then dropped)
            one.pop("count", None)
        parts = [
            self.kind,
            self.info.shape if self.info is not None else None,
            self.groups,
            self.refs2,
            [getattr(f, "Name", "") for f in self.features],
            [getattr(f, "Name", "") for f in self.features2],
            spec,
            row,
            what,
            # (not _uses_step(): that also turns True in the middle of a search, the moment
            # a size is built by another route than the kernel's one run (fillet_robust);
            # the note "50 mm does not fit: limited to 6 mm" was then dropped as made for
            # other inputs, and the size was held without a word)
            self._needs_step(),
        ]
        if also:
            parts.append(list(also))
        return value_limits.make_key(*parts)

    @staticmethod
    def _put(spec, row, what, value):
        """Set (value None: drop) value `what` of row `row` in a copy of the settings."""
        data = spec if row is None else spec["sets"][row]
        if what.startswith("pt"):
            k = int(what[2:])
            points = data.get("points", [])
            if k < len(points):
                points[k][1] = value
            return
        if value is None:
            data.pop(what, None)
        else:
            data[what] = value

    def _limit_key_now(self):
        """The inputs now of the sizes the note is about: the ones held at their limits since
        the last edit, else the size edited last (None: none edited)."""
        if self.info is None:
            return None
        fields = list(self._held_lines)
        if not fields:
            if self._edit is None:
                return None
            fields = [tuple(self._edit[:2])]
        for row, _what in fields:
            if row is not None and row >= len(self.spec["sets"]):
                return None
        return self._limit_key(fields[0][0], fields[0][1], also=fields[1:])

    def _limit_works(self, row, what, spec=None):
        """works(value): the blend builds with `what` set to value (nothing in the document),
        checked exactly as the preview's trial and OK check it (check_blend: the same picks
        with their tangent chain, the same step, the same part as the source of a thread).
        `spec`: other settings than the dialog's now (others_back)."""
        spec = copy.deepcopy(self.spec if spec is None else spec)
        route_only = self._route_only()  # (as _trial builds it)
        kind, info, base = self.kind, self.info, self.base
        groups = [list(g) for g in self.groups]
        refs2, features, features2 = list(self.refs2), list(self.features), list(self.features2)

        def works(value):
            self._put(spec, row, what, value)
            check_blend(kind, info, base, spec, groups, refs2, features, features2, route_only)
            return True

        def whole(value):
            self._put(spec, row, what, value)
            return blend_beside.question(
                kind, info.shape, base, copy.deepcopy(spec), groups, refs2, features, features2, route_only, True
            )

        works.whole = whole  # (all of it as one question to the program beside this one)
        return works

    def _sizes_key(self):
        """The picks and every size and option now (an error, or a built step, is about
        these)."""
        spec = copy.deepcopy(self.spec)
        for one in spec.get("sets", []):
            one.pop("count", None)
        return value_limits.make_key(
            spec,
            self.groups,
            self.refs2,
            [getattr(f, "Name", "") for f in self.features],
            [getattr(f, "Name", "") for f in self.features2],
        )

    def _set_error(self, text):
        """The dialog's error, for the sizes now (show_status never shows it for others)."""
        self.error = text or None
        self._error_for = self._sizes_key() if text else None

    def _edited(self, row, what, source):
        """The person gave (row, what) a new value: a refusal is about it (and the sizes
        edited before it) until a preview works; the note is about it now."""
        self._edits[(row, what)] = source  # (one edited before keeps its place)
        self._sources[(row, what)] = source
        self._held_lines.clear()

    def _sizes_used(self, row):
        """The value names the build of row `row` reads (None: Rule Fillet's radius)."""
        if row is None:
            return {"radius"}
        if row >= len(self.spec["sets"]):
            return set()
        data = self.spec["sets"][row]
        if self.kind == "chamfer":
            return {
                "two": {"distance", "distance2"},
                "angle": {"distance", "angle"},
            }.get(data.get("chamfer_type", "equal"), {"distance"})
        if self.mode != "fillet":
            return set()  # Full Round: no size of its own
        rtype = data.get("radius_type", "constant")
        if rtype == "variable":
            points = data.get("points", [])
            return {"start", "end"} | {"pt%d" % k for k in range(len(points))}
        return {
            "chord": {"chord"},
            "asymmetric": {"distance", "distance2"},
        }.get(rtype, {"radius"})

    def _pending_sizes(self):
        """[(row, value name, source)]: the sizes edited since the last preview that worked
        that the build uses now, in the order first edited; formulas are never held."""
        found = []
        for (row, what), source in self._edits.items():
            if source == "formula":
                continue
            if row is not None and row >= len(self.spec["sets"]):
                continue
            if what in self._sizes_used(row):
                found.append((row, what, source))
        return found

    def _ok_value(self, row, what):
        """The size (row, what) had in the last preview that worked (the smallest an arrow
        goes to when that is not known)."""
        smallest = MIN_DRAG if what != "angle" else 1.0
        spec = self._spec_ok
        try:
            if spec is None or (row is not None and row >= len(spec.get("sets", []))):
                return smallest
            data = spec if row is None else spec["sets"][row]
            if what.startswith("pt"):
                points = data.get("points", [])
                k = int(what[2:])
                value = float(points[k][1]) if k < len(points) else None
            else:
                value = data.get(what)
            return float(value) if value is not None and float(value) > 0 else smallest
        except Exception:
            return smallest

    def _others_back(self, row, what, pending):
        """The settings now with the other sizes of `pending` back at their sizes of the last
        preview that worked, or None when there is no other (value_limits.next_limit)."""
        others = [(r, w) for r, w, _s in pending if (r, w) != (row, what)]
        if not others:
            return None, []
        spec = copy.deepcopy(self.spec)
        for other_row, other in others:
            self._put(spec, other_row, other, self._ok_value(other_row, other))
        return spec, others

    def _hold(self, row, what, value, typed):
        """`value` held at the largest (or smallest) size known to fit for these picks; the
        note under the boxes says so. Nothing is built here: every drag step comes past."""
        if self.info is None:
            return value
        try:
            held = self.limits.clamp(self._limit_key(row, what), value, typed, self._unit(what))
        except Exception as exc:
            warn("%s size limit: %s" % (self.title, exc))
            return value
        if held != value:
            field = self._field_for(what)
            if field is not None and field.raw is None:  # not while a number is being typed
                field.set_value(held)
        return held

    def _place_arrows_now(self, row, what, value):
        """The dragged arrow stops at the limit (it is set back on every drag step)."""
        for dragger, spot, _origin, _direction in self.arrows:
            if spot["what"] == what and spot.get("row") == row:
                try:
                    dragger.set_distance(max(value, 0.0) * spot["per_unit"])
                except Exception:
                    pass

    def _good_size(self, row, what, key, value):
        """(good, known): the size whose preview worked last with these same inputs, when it
        is below `value`; else the smallest size (to be built first)."""
        found = self._good_values.get((row, what))
        if found is not None and found[0] == key and found[1] < value:
            return found[1], True
        return (MIN_DRAG if what != "angle" else 1.0), False

    def _limit_refused(self, reason):
        """A size just dragged or typed was refused as too big: find the largest that works
        (once for these picks), use it and preview again. True when that was done, or when the
        search runs in the background (one trial build per turn of the event loop, so a
        dragged arrow keeps moving; Luca, 2026-10-23): its end previews the held size. While
        OK runs, the search runs to its end at once (a wait cursor).

        Every size edited since the last preview that worked is looked at, in the order they
        were edited, each with the others as they are now (value_limits.next_limit): a size
        typed in another box while the first one's search was still running cut that search
        off, and the refusal was then searched on the second size alone, which cannot cure a
        first one still past what fits (the verifier's race, 2026-12-16). One size is held per
        refusal; the preview of it says whether another must be held too."""
        if self._limiting or self.info is None or not value_limits.is_limit_error(reason):
            return False
        pending = self._pending_sizes()
        if not pending:
            return False
        accepting = bool(getattr(self, "_accepting_limit", False))
        self._limiting = True
        try:

            def look(item, back):
                row, what, source = item
                spec, others = None, []
                if back:
                    spec, others = self._others_back(row, what, pending)
                    if spec is None:
                        return "skip", None
                value = self._value(row, what)
                key = self._limit_key(row, what, spec)
                good, good_known = self._good_size(row, what, key, value)
                if value <= good:
                    return "skip", None
                # (no `spec` argument when there is none: a test's stand-in for the check,
                # chamfer_limit_ok's model of a stricter step, takes (row, what))
                works = (
                    self._limit_works(row, what)
                    if spec is None
                    else self._limit_works(row, what, spec)
                )
                unit = self._unit(what)
                if accepting:
                    with value_limits._WaitCursor():
                        limit = self.limits.find(
                            key,
                            works,
                            value,
                            good,
                            good_known=good_known,
                            unit=unit,
                            keep=self.info.shape,
                        )
                else:
                    answered, limit = self.limits.cached(key, value, good)
                    if not answered:
                        self._limit_start(
                            row, what, source, key, works, value, good, good_known, others
                        )
                        return "search", None
                if limit is None or value - limit <= 1e-12:
                    return "none", None
                return "hold", (key, value, limit)

            found = value_limits.next_limit(pending, look)
            if found is None:
                return False
            (row, what, source), _back, answer, detail = found
            if answer == "search":
                return True
            key, value, limit = detail
            self._limit_hold(row, what, source, key, value, limit)
        except Exception as exc:
            warn("%s size limit: %s" % (self.title, exc))
            return False
        finally:
            self._limiting = False
        # The size held at the limit is built now; what happens there is about that size.
        # (This ran inside the try above: a failure building it was taken for a failure of
        # the search, and the refusal of the size before, "Radius 4.39 mm is too big here",
        # stayed under a box that showed 4.03 mm: Luca's screenshot, 2026-12-15.)
        self._preview()
        return True

    def _step_down(self, reason):
        """The size held at the largest that fits is refused by the step itself (the search
        builds a model of the step; a kernel can still refuse the size it found): the size is
        held a step below that limit instead, with the note, and built again (Luca's
        screenshot, 2026-12-15: OK refused a size the dialog showed as fitting). Called again
        while that is refused too, as often as value_limits.STEP_DOWN allows; then the
        refusal stays. True when the size was held lower and built. The sizes held since the
        last edit are looked at first (the one held last first), then the one edited last."""
        if self._limiting or self.info is None or not value_limits.is_limit_error(reason):
            return False
        order = list(reversed(list(self._held_lines)))
        if self._edit is not None and tuple(self._edit[:2]) not in order:
            order.append(tuple(self._edit[:2]))
        for row, what in order:
            source = self._sources.get((row, what), "typed")
            if source == "formula" or what not in self._sizes_used(row):
                continue
            try:
                value = self._value(row, what)
                key = self._limit_key(row, what)
                on = self.limits.cache.on_limit(key, value)
                if on is None:
                    continue
                toward = MIN_DRAG if what != "angle" else 1.0
                lower = self.limits.lower(key, on[0], toward, self._unit(what))
                if lower is None:
                    continue
                typed = self._typed_sizes.get((row, what)) if source == "typed" else None
                shown = typed if typed is not None and typed > lower else value
                self._limit_hold(row, what, source, key, shown, lower)
            except Exception as exc:
                warn("%s size limit: %s" % (self.title, exc))
                return False
            self._preview()
            return True
        return False

    def _note_name(self, row, what):
        """What the note calls the size (row, what) when it is not the only one it is about:
        the box's own label ("Distance 1", "End Radius", "Radius point 2"), with its set
        when the step has several ("Set 2 Radius")."""
        name = NAMES.get(what, what)
        if what.startswith("pt"):
            name = tr("Radius point {number}", number=int(what[2:]) + 1)
        elif row is not None and row < len(self.spec["sets"]):
            data = self.spec["sets"][row]
            if self.kind == "chamfer" and data.get("chamfer_type") == "two":
                name = tr("Distance 2") if what == "distance2" else tr("Distance 1")
            elif self.kind == "fillet" and data.get("radius_type") == "asymmetric":
                name = tr("Distance 2") if what == "distance2" else tr("Distance 1")
        if row is not None and len(self.spec["sets"]) > 1:
            name = tr("Set {set} {name}", set=row + 1, name=name)
        return name

    def _held_note(self):
        """The note of the sizes held since the last edit (value_limits.compose_note)."""
        last = tuple(self._edit[:2]) if self._edit is not None else None
        return value_limits.compose_note(
            [
                (self._note_name(row, what), text, (row, what) == last)
                for (row, what), text in self._held_lines.items()
            ]
        )

    def _limit_hold(self, row, what, source, key, value, limit):
        """`value` (refused) held at `limit`: the note, the size, its box, the arrows."""
        self._edit_pending = False
        self._edits.pop((row, what), None)  # (the others edited with it are still to come)
        self._set_error(None)  # the refusal was about the size before
        held = list(self._held_lines)
        if held and self._limit_key(held[0][0], held[0][1], also=held[1:]) != self._held_key:
            self._held_lines.clear()  # held for other inputs (picks, type, Flip changed)
        self._held_lines[(row, what)] = self.limits.text(
            key, value, limit, source == "typed", self._unit(what)
        )
        self._set_value(row, what, limit)
        field = self._field_for(what)
        if field is not None and field.raw is None:
            field.set_value(limit)
        self._place_arrows(row, what)
        self._refresh_rows()
        self._held_key = self._limit_key_now()
        self.limits.say(self._held_note(), self._held_key)

    def _limit_start(self, row, what, source, key, works, value, good, good_known, others=()):
        """Look for the largest size that fits in the background (value_limits.Background).
        `others`: the sizes put back at the last preview that worked for this search
        (others_back); they are left out of the inputs its end compares."""
        self._limit_cancel()
        progress = {}
        unit, keep = self._unit(what), self.info.shape
        others = list(others)

        whole = getattr(works, "whole", None) or (lambda _value: None)

        def beside(value):
            """One size of the search. Built here, or asked beside this one: when OpenCASCADE may not come back from it,
            and all of them once a build takes long, for the window to live."""
            wanted = whole(value) if job.slow else None
            asked = tries_outside.ask(*wanted[1]) if wanted is not None else None
            if asked is not None:
                return [(wanted[0], asked)]
            with tries_outside.no_wait(lambda: whole(value)) as asked:
                job.answers[value] = value_limits._safe(works)(value)
            return asked

        def said(about, answer):
            if about.startswith(blend_beside.WHOLE) and answer.fits is not None:
                job.answers[job.asked] = answer.fits
            return blend_beside.heard(about, answer)

        def built(value):
            return job.answers[value] if value in job.answers else works(value)

        def steps(clock):
            return self.limits.find_steps(
                key,
                built,
                value,
                good,
                good_known=good_known,
                unit=unit,
                keep=keep,
                clock=clock,
                progress=progress,
            )

        def inputs():
            return self._limit_key(row, what, also=others)

        start = inputs()

        def ended(limit):
            self._limit_job = None
            self._limit_ended(row, what, source, key, value, limit, start, inputs)

        job = value_limits.Background(steps, ended, key, self._limit_paused, slow=self._took_long, beside=beside, said=said)
        job.row, job.what, job.value, job.progress = row, what, value, progress
        self._limit_job = job
        self.error = None
        self.limits.note = (
            value_limits.SEARCHING_ANGLE if unit == "deg" else value_limits.SEARCHING_VALUE
        )
        self.show_status()
        job.start()

    def _limit_searching(self):
        job = getattr(self, "_limit_job", None)
        return job is not None and not job.done

    def _limit_cancel(self):
        job, self._limit_job = getattr(self, "_limit_job", None), None
        if job is not None:
            job.cancel()

    def _limit_stale(self, row, what, value):
        """A size back below the nearest one the running search found not to fit (or another
        size edited: the search was made with its old value; the refusal that comes next
        looks at every size edited since the last preview that worked, _limit_refused): the
        search is not needed for it any more."""
        job = getattr(self, "_limit_job", None)
        if job is None or job.done:
            return
        try:
            fails = job.progress.get("fails", job.value)
            if (job.row, job.what) == (row, what) and value - fails >= -1e-12:
                return
        except Exception:
            pass
        self._limit_cancel()

    def _limit_paused(self):
        """True while an arrow is being dragged: the search builds nothing then."""
        try:
            if self._closed or not taskui.button_held():
                return False
            return time.perf_counter() - self.last_moved() < self.PAUSE_MS / 1000.0
        except Exception:
            return False

    def _limit_ended(self, row, what, source, key, value, limit, start=None, inputs=None):
        """The background search ended: the size is held at the limit if it is still past it
        for the same picks and other sizes (`inputs()` still `start`), then previewed (now, or
        once the mouse rests). No limit: the preview's refusal looks at the next size edited
        (_limit_refused)."""
        try:
            if self._closed:
                return
            if self.limits.note in (value_limits.SEARCHING_VALUE, value_limits.SEARCHING_ANGLE):
                self.limits.note = ""
            same = (inputs() == start) if inputs is not None else key == self._limit_key(row, what)
            if limit is not None and same:
                now = self._value(row, what)
                if now - limit > 1e-12:
                    # (typed again meanwhile: the note says how it came)
                    source = self._edits.get((row, what), source)
                    self._limit_hold(row, what, source, key, now, limit)
            value_limits.busy(self)  # until the preview it asks for has run
            quiet = time.perf_counter() - self.last_moved()
            if quiet < self._rest_needed():
                self.schedule(settle=True)
            else:
                self._timer.stop()
                self._timer.setInterval(0)
                self._timer.start()
        except Exception as exc:
            value_limits.busy(self, False)
            warn("%s size limit: %s" % (self.title, exc))

    def _collect(self):
        """Read the dialog's choices into the settings (subclasses). The value boxes report
        their values themselves (ValueField), they are not read back here: FreeCAD's box can
        hold a half-read value while a number is being typed."""

    # -- formulas ----------------------------------------------------------------------------
    def show_formulas(self):
        """Fusion shows a formula in its box; FreeCAD's box can only show the number, so the
        values that follow a parameter are listed under the boxes."""
        rows = [
            tfmt("{name} = {formula}", name=NAMES.get(key, key), formula=field.formula)
            for key, field in self.fields.items()
            if field.formula and field.widget.isVisibleTo(self.form)
        ]
        here = self._row_key()
        for k in range(len(getattr(self, "point_rows", []))):
            formula = self.row_formulas.get((here, "at%d" % k), "")
            if formula:
                rows.append(tr("Point {number} Position = {formula}", number=k + 1, formula=formula))
            formula = self.row_formulas.get((here, "pt%d" % k), "")
            if formula:
                rows.append(tr("Point {number} Radius = {formula}", number=k + 1, formula=formula))
        self.formulas.setText(tjoin("\n", rows))
        self.formulas.setVisible(bool(rows))

    def _formula_changed(self, what):
        self.formula_error = ""
        field = self._field_for(what)
        if field is not None:
            key = (self._row_key(), what)
            if field.formula:
                self.row_formulas[key] = field.formula
            else:
                self.row_formulas.pop(key, None)
        self.show_formulas()
        self.schedule()

    def _formula_failed(self, what, text):
        self.formula_error = text
        self._say("⚠ " + text)

    def _sync_formulas(self):
        """The formulas typed in the boxes go onto the step as expressions (and a box that
        holds a plain number again drops its expression)."""
        from . import preview

        target = self.target
        if not _alive(target):
            return
        if fillet_sets.is_sets(target):
            for prop in target.PropertiesList:
                row, option = fillet_sets.prop_key(self.spec, prop)
                if option is not None:
                    preview.set_formula(target, prop, self.row_formulas.get((row, option), ""))
                elif fillet_sets.is_size_prop(prop):
                    preview.set_formula(target, prop, "")  # (a point taken away, another type)
            return
        row = self._native_row()
        for key in self.fields:
            prop = PROPS.get(key)
            if prop in target.PropertiesList:
                preview.set_formula(target, prop, self.row_formulas.get((row, key), ""))

    # -- arrows ---------------------------------------------------------------------------
    def _remove_arrows(self):
        for dragger, _spot, _origin, _direction in self.arrows:
            dragger.remove()
        self.arrows = []

    def _spots(self, toward):
        """[(row or None, spot)] of every arrow: one per row (Variable: one per radius point,
        Two Distances: one per distance); Rule Fillet: on its first edge."""
        info = self.info
        out = []
        if self.mode == "full_round":
            return out
        if self.mode == "rule":
            try:
                edges = fillet_sets.rule_edges(
                    info, self.spec, self.groups[0], self.features, self.refs2, self.features2
                )
            except Exception:
                edges = []
            if edges:
                spots = blend.arrow_spots("fillet", info, edges[:1], self.spec, toward)
                out += [(None, s) for s in spots]
            return out
        for i, (row, refs) in enumerate(zip(self.spec["sets"], self.groups)):
            if not refs:
                continue
            if self.kind == "chamfer":
                spots = blend.arrow_spots("chamfer", info, refs, row, toward)
            elif row.get("radius_type") == "variable":
                spots = fillet_sets.variable_spots(info, row, refs, toward, self._row_chained(i))
            elif row.get("radius_type") == "asymmetric":
                spots = fillet_sets.asymmetric_spots(info, row, refs, self._row_chained(i))
            else:
                spots = blend.arrow_spots("fillet", info, refs, row, toward)
                if row.get("radius_type") == "chord":
                    for spot in spots:
                        spot["what"] = "chord"
                        spot["per_unit"] = fillet_sets.chord_per_unit(info, refs)
            out += [(i, s) for s in spots]
        return out

    def _update_arrows(self):
        self._remove_arrows()
        if self.info is None or not self._has_picks():
            return
        try:
            view = Gui.ActiveDocument.ActiveView
            toward = -view.getViewDirection()
            placement = self.body.getGlobalPlacement() if self.body else App.Placement()
            local_toward = placement.Rotation.inverted().multVec(toward)
            diagonal = None  # the part's size, read once for every arrow
            for row, spot in self._spots(local_toward):
                spot["row"] = row
                refs = self.groups[row] if row is not None else self.groups[0]
                # The arrow looks the same size on the screen whatever the part is (about 75
                # px after Fit, like Extrude's), but never longer than about half the picked
                # edge (it would dwarf a short one) and never shorter than about 1 mm (a tiny
                # part): at 8 mm it was 16 px on a 400 mm part, and 1.5 mm put it off a 4 mm
                # part.
                if diagonal is None:
                    diagonal = self.info.shape.BoundBox.DiagonalLength
                longest = diagonal * 0.3
                if refs and refs[0].startswith("Edge"):
                    edge = blend.element(self.info.shape, refs[0])
                    if edge is not None and edge.Length > 1e-6:
                        longest = edge.Length
                size = handle_size_at(view, placement.multVec(spot["point"]), hi=longest / 6.0)
                if spot.get("diagonal"):
                    # On the line halfway between the faces, measured from the edge (where
                    # the sharp edge was), a little out of the material: the arrow stands on
                    # the blend's middle and points out of the part (blend.diagonal_spot).
                    local = spot["point"] + spot["direction"] * (0.25 * size)
                else:
                    # The arrow's inner tip sits on the line where the blend starts; it lies
                    # on the face (lifted a little) and points away from the edge.
                    local = (
                        spot["point"]
                        + spot["lift"] * (0.25 * size)
                        + spot["direction"] * (1.6 * size)
                    )
                origin = placement.multVec(local)
                direction = placement.Rotation.multVec(spot["direction"])
                value = self._value(row, spot["what"])
                dragger = ArrowDragger(
                    origin,
                    direction,
                    value * spot["per_unit"],
                    size,
                    on_drag=lambda d, s=spot: self._dragged(s, d),
                    on_release=lambda d, s=spot: self._dragged(s, d, True),
                    keep_pointing=bool(spot.get("diagonal")),
                )
                self.arrows.append((dragger, spot, origin, direction))
                self._attach_box(dragger, spot, len(self.arrows) - 1)
        except Exception as exc:
            warn("%s arrow unavailable: %s" % (self.title, exc))

    def _attach_box(self, dragger, spot, index):
        """The value box next to an arrow: the size it sets (radius, a chamfer distance, a
        radius point...), and a value or formula typed in it goes to that size. Each arrow has
        a box of its own; typing into the box of another set's arrow makes that set the
        current one."""
        what, row = spot["what"], spot.get("row")

        def text():
            field = self._field_for(what)
            if field is not None and (row is None or row == self.active):
                return field.widget.text()
            if what == "angle":
                return "%.2f°" % self._value(row, what)
            return self._in_units(self._value(row, what))

        return self.value_boxes.attach(
            dragger,
            "%s#%d" % (what, index),
            text,
            lambda typed: self._box_typed(row, what, typed),
        )

    def _box_typed(self, row, what, text):
        if self._closed:
            return
        if row is not None and row != self.active and row < len(self.groups):
            self._activate(row, rebuild=False)
        field = self._field_for(what)
        if field is not None:
            field.take_text(text)

    # -- display -------------------------------------------------------------------------
    # Nothing here changes a document or view property: FreeCAD records those in the undo
    # history (a Ctrl+Z / Ctrl+Y would replay a see-through or unclickable part). PartDesign
    # shows one feature of a body at a time; makeTemporaryVisible() shows or hides one
    # without touching its Visibility, and the see-through look is set on the Coin nodes.
    def _features(self):
        if self.body is None:
            return []
        return [
            o
            for o in self.body.Group
            if o.isDerivedFrom("PartDesign::Feature") and getattr(o, "ViewObject", None)
        ]

    def _prepare_display(self):
        """Show the part before the blend (the timeline rolled back to it while picking)."""
        for obj in self._features():
            if obj is not self.base:
                obj.ViewObject.makeTemporaryVisible(False)
        self.base.ViewObject.makeTemporaryVisible(self._base_drawn())

    def _base_drawn(self):
        """Not where the dialog only starts from the active body and that body's eye is off (pickpanel.base_drawn)."""
        from . import body_visibility

        return _alive(self.target) or not body_visibility.solid_off(self.body)

    def _show_preview(self, on):
        """on: the result solid (not clickable) with the part before the blend see-through
        around it, so its edges stay clickable and the picks stay highlighted.
        off: just the part before the blend."""
        if not _alive(self.target) or self.target.ViewObject is None:
            on = False
        try:
            if on:
                self.target.ViewObject.makeTemporaryVisible(True)
                self.base.ViewObject.makeTemporaryVisible(True)
                if not self._looks.done("preview"):
                    root = self.target.ViewObject.RootNode
                    for node in _nodes(root, "SoPickStyle"):
                        self._looks.set(node, "style", node.UNPICKABLE)
                    for node in _nodes(root, "SoPolygonOffset"):
                        # behind the see-through faces it shares: a picked face's highlight
                        # then shows cleanly instead of flickering stripes
                        self._looks.set(node, "factor", 3.0)
                        self._looks.set(node, "units", 8.0)
                    for node in _nodes(self.base.ViewObject.RootNode, "SoMaterial"):
                        if node.getName().getString() == "ShapeMaterial":
                            self._looks.set(node, "transparency", GHOST / 100.0)
            else:
                self._looks.restore()
                if _alive(self.target) and self.target.ViewObject is not None:
                    self.target.ViewObject.makeTemporaryVisible(False)
                self.base.ViewObject.makeTemporaryVisible(self._base_drawn())
            if on != self._ghost:
                self._ghost = on
                self._sync()  # the highlight follows the shape that is displayed now
        except Exception as exc:
            warn("%s preview display: %s" % (self.title, exc))

    def _restore_display(self):
        """Undo the look changes and show what the body's Visibility properties say."""
        self._looks.restore()
        for obj in self._features():
            try:
                obj.ViewObject.makeTemporaryVisible(bool(obj.ViewObject.Visibility))
            except Exception:
                pass

    # -- preview --------------------------------------------------------------------------
    def schedule(self, settle=False):
        if not self._closed:
            self._ok_clicked = False
            self._ok_allow(True)  # (something changed: a rebuild is coming)
            super().schedule(settle)

    @property
    def REST_FIRST(self):
        """Every rebuild waits for the changes to rest while the live picture can show them
        (taskui.Panel.schedule): the picture follows at once, the exact solid comes on the
        rest. Without a picture (Full Round, a pick it cannot draw) the dialog paces itself
        as before."""
        live = getattr(self, "_live", None)
        return live is not None and getattr(self, "_live_key", None) is not None

    def _recompute(self):
        try:
            self._preview()
        except Exception as exc:
            self._set_error(str(exc))
            self.show_status()
        finally:
            if self._beside is None:
                self._hide_live()  # the exact solid (or the reason it fails) replaces it

    # -- a size OpenCASCADE may not come back from ---------------------------------------------
    def _whole_question(self):
        """All of the sizes now as one question to the program beside this one, or None."""
        return blend_beside.question(
            self.kind,
            self.info.shape,
            self.base,
            copy.deepcopy(self.spec),
            [list(group) for group in self.groups],
            list(self.refs2),
            self.features,
            self.features2,
            self._route_only(),
        )

    _beside = None  # what the program beside this one is asked now (value_limits.Heard)
    _unsaid = False  # it could not say: it is made here, come what may
    _ok_clicked = False  # meanwhile
    _took_long = False  # a size took value_limits.SLOW_S

    def _without_waiting(self, work, again=None):
        """work(), which tries sizes. True when the program beside this one has to try one first: the window lives
        meanwhile (Cancel too, and another size ends it), and then all is made anew by again() (None: the preview, or OK
        when it was clicked)."""
        self._drop_beside()
        if self._unsaid or getattr(self, "_finishing", False):  # (finishing: another command starts)
            self._unsaid = False
            work()
            return False
        with tries_outside.no_wait(self._whole_question if again is None else None) as asked:
            work()
        if self._beside is not None:
            return True  # (a preview within it waits already)
        if not asked:
            return False
        about, question = asked[-1]
        if self._closed:
            question.drop()
            return True
        said = self.limits.note  # ("... does not fit: limited to ...", and that one is tried now)

        def heard(answer):
            self._beside = None
            self._unsaid = not blend_beside.heard(about, answer)
            self._took_long = self._took_long or answer.seconds > value_limits.SLOW_S
            if self.limits.note == value_limits.TRYING:
                self.limits.note = said
            clicked, self._ok_clicked = self._ok_clicked, False
            (self.accept if clicked else again or self._recompute)()

        self._beside = value_limits.Heard(question, heard, about)
        if again is None:
            self._set_error(None)
            self.limits.note = value_limits.TRYING
            self.show_status()
        return True

    def _drop_beside(self):
        beside, self._beside = self._beside, None
        if beside is not None:
            beside.cancel()

    def _uses_step(self):
        """Fission 180's own step builds this (or already holds it)."""
        if self._needs_step():
            return True
        if getattr(self, "_robust", False):
            return True  # only another route than the kernel's one run builds it
        # an own step opened for editing stays one; the one this dialog made only for a size
        # another route builds (_for_route) is FreeCAD's step again once the kernel builds
        # the size in one run (fix-1, wave 7)
        target = self.target
        return (
            target is not None
            and fillet_sets.is_sets(target)
            and not getattr(self, "_for_route", False)
        )

    def _route_only(self):
        """True when FreeCAD's own Fillet / Chamfer would hold these picks and settings, so
        that only the size decides which step holds them: one the kernel builds in one run
        is FreeCAD's, one only another route builds (fillet_robust: a modeled thread, a face
        used up exactly, a bevel past a narrowing face) is Fission 180's."""
        if self._needs_step():
            return False
        target = self.target
        return (
            target is None
            or not fillet_sets.is_sets(target)
            or bool(getattr(self, "_for_route", False))
        )

    def _trial(self):
        """Build the blend without touching the document; BlendError says why it fails.
        The same check as the search for the largest size that fits (check_blend)."""
        route_only = self._route_only()
        worked = time.thread_time()
        try:
            robust = check_blend(
                self.kind,
                self.info,
                self.base,
                self.spec,
                self.groups,
                self.refs2,
                self.features,
                self.features2,
                route_only,
            )
        finally:
            self._took_long = self._took_long or time.thread_time() - worked > value_limits.SLOW_S
        if route_only:
            # built by another route than the kernel's one run (fillet_robust), or a size
            # FreeCAD's own step failed at although the kernel built it: FreeCAD's step
            # cannot hold it, Fission 180's can. Decided again for every size (fix-1, wave
            # 7): this was set once and never cleared, made for a modeled thread (where
            # every size needs it); since modify-b's routes also build the size at the exact
            # limit (fillet_section), a search past the limit turned a plain fillet into
            # Fission 180's step for good, also once 2 mm was typed.
            self._robust = bool(robust) or self._sizes_key() in self._plain_fails

    def _preview(self):
        if self._limit_searching() and not self._closed:
            return  # the search of the largest size that fits previews when it ends
        self._without_waiting(self._preview_now)

    def _preview_now(self):
        value_limits.busy(self, False)  # the preview after a search: this one
        if self._closed:
            return
        self._collect()
        if not self._has_picks() or self.info is None:
            self.error = None
            self._show_preview(False)
            if self.created:
                self._discard_target()
            self.show_status()
            return
        # Speed: once a preview worked, FreeCAD's own Fillet/Chamfer is changed straight away
        # and checked afterwards (the round was built twice: a trial, then the feature); the
        # trial only runs first after a failure, and to explain one.
        optimistic = self._optimistic()
        if not optimistic:
            try:
                self._trial()
            except blend.BlendError as exc:
                self._failed(str(exc))
                return
        self.error = None
        with quiet_errors():
            if self._uses_step():
                flat = self._flat()
                if self.target is None:
                    self.target = fillet_sets.make(
                        self.body,
                        self.base,
                        self.spec,
                        flat,
                        self.refs2,
                        self.features,
                        self.features2,
                    )
                    self._for_route = not self._needs_step()
                elif not fillet_sets.is_sets(self.target):
                    self._swap(flat)
                    self._for_route = not self._needs_step()
                else:
                    fillet_sets.update(
                        self.target,
                        self.base,
                        self.spec,
                        flat,
                        self.refs2,
                        self.features,
                        self.features2,
                    )
                self._sync_formulas()
            else:
                row = self._native_row()
                refs, options = self.groups[row], self.spec["sets"][row]
                subs = blend.base_subs(self.info, refs)
                if self.target is None:
                    self.target = blend.make(self.body, self.base, refs, self.kind, options)
                    self._sync_formulas()
                elif fillet_sets.is_sets(self.target):
                    self._swap_back(refs, options)  # (only an own step made for a size)
                else:
                    blend.set_refs(self.target, self.base, subs)
                    self._sync_formulas()
                    blend.apply(self.target, options)
            kernel_blend.step_begins(self.target)
            # later steps (marker rolled back, or an earlier fillet edited) stay on their edges
            blend.recompute_keeping(self.doc, self.keep)
            tries_outside.end_if_later()  # (a step in error for that says nothing of the size)
            self._built_for = self._sizes_key()
            if optimistic and not self._whole(self._target_ok()):
                self._back_to_good()
                self._built_for = None  # (back to the sizes of the last preview that worked)
                was_plain = not self._uses_step()
                try:
                    self._trial()
                    reason = None
                except blend.BlendError as exc:
                    reason = str(exc)
                if reason is not None:
                    self._failed(reason)
                    return
                if was_plain and not self._uses_step():
                    # the kernel built it, FreeCAD's own step did not: it went back to the
                    # last size that worked (the size shown was not the size built, and OK
                    # made the old one). Fission 180's step builds what was checked.
                    self._plain_fails.add(self._sizes_key())
                    self._robust = True
                self._good, self._good_last = None, False
                self._preview()  # only Fission 180's own step builds this size: with it
                return
            if not optimistic and not self._whole(self._step_built()):
                if not self._uses_step():
                    # checked (the kernel built it) but FreeCAD's own step failed at this
                    # size: Fission 180's step holds it, it builds what was checked
                    self._plain_fails.add(self._sizes_key())
                    self._robust = True
                    self._good, self._good_last = None, False
                    self._preview()
                    return
                # Fission 180's step refused what the check built: a refusal like any
                # other (held a step lower when it is the limit: _step_down)
                self._failed(self._step_failure())
                return
            self._remember_good()
        sizes = list(self._edits)
        if self._edit is not None and tuple(self._edit[:2]) not in sizes:
            sizes.append(tuple(self._edit[:2]))
        for row, what in sizes:
            try:
                key = self._limit_key(row, what)
                self._good_values[(row, what)] = (key, self._value(row, what))
            except Exception:
                pass
        self._edits.clear()  # (every size edited is built now)
        self._spec_ok = copy.deepcopy(self.spec)
        self._edit_pending = False
        self._live_hid = False  # _show_preview shows the solid again
        self._show_preview(True)
        self._refresh_rows()
        self.show_status()
        self._live_soon()

    def _failed(self, reason):
        self._hide_live()  # no picture of a size that does not fit
        before = self._sizes_key()
        if self._step_down(reason):
            return  # the limit itself refused by the step: held a step below, and built
        if self._limit_refused(reason):
            return  # held at the largest size that fits, and previewed with it
        if self._sizes_key() != before:
            # the sizes changed while the refusal was looked at (held at the limit): it was
            # about the sizes before, never said under the ones now; those are built instead
            self._set_error(None)
            self.schedule()
            return
        self._good_last = False
        self._set_error(self._nothing_smaller(reason))
        self.show_status()
        self._hint.start()

    def _nothing_smaller(self, reason):
        """`reason`, a refusal of sizes as too big, once the search found that not even the
        smallest size builds for any size edited since the last preview that worked: without
        its advice to use a smaller size, saying that none fits (value_limits.no_smaller).
        The red text and the greyed OK's tooltip said "use a smaller size" where nothing
        smaller fitted (the independent verifier, 2026-12-16)."""
        try:
            if not value_limits.is_limit_error(reason):
                return reason
            pending = [(row, what) for row, what, _source in self._pending_sizes()]
            if not pending:
                return reason
            for row, what in pending:
                key = self._limit_key(row, what)
                value = self._value(row, what)
                good, _known = self._good_size(row, what, key, value)
                if value <= good or self.limits.cached(key, value, good) != (True, None):
                    return reason  # (a smaller size may fit, or it is not known yet)
            row, what = pending[-1]
            words = (
                "size"
                if len(pending) > 1
                else (self._size_name(row, what) or NAMES.get(what, what)).lower()
            )
            smallest = MIN_DRAG if what != "angle" else 1.0
            return value_limits.no_smaller(reason, words, smallest, self._unit(what))
        except Exception as exc:
            warn("%s size limit: %s" % (self.title, exc))
            return reason

    def _step_built(self):
        """The step built a sound solid at the sizes now (FreeCAD's keeps an invalid one,
        Fission 180's turns red and passes the part through)."""
        target = self.target
        try:
            state = list(target.State)
            if "Invalid" in state or "Error" in state:
                return False
            shape = target.Shape
            if shape.isNull() or not shape.Solids:
                return False
            if len(shape.Solids) > max(1, len(self.info.shape.Solids)):
                return False
            return shape_checks.is_valid_again(shape)
        except Exception:
            return False

    def _step_failure(self):
        """Why the step did not build, in plain words (its own words name its size)."""
        from . import preview

        text = preview.failure(self.target)
        if text:
            return blend.friendly(text)
        return tr("The result is not a valid solid. Try a smaller size.")

    def _optimistic(self):
        """The last preview worked and FreeCAD's own step holds it: change it directly."""
        good = getattr(self, "_good", None)
        if self.kind == "chamfer" and not self._uses_step():
            if self.spec["sets"][self._native_row()].get("chamfer_type") == "angle":
                # checked first (blend.check_build): FreeCAD's Distance and Angle builder
                # crashed (OpenCASCADE segfault) on some sizes that do not fit
                return False
        if self.kind == "fillet" and not self._uses_step():
            row = self._native_row()
            names = blend.blended_edges(self.info, self.groups[row])
            items = blend.plain_items(self.kind, self.info, names, self.spec["sets"][row])
            if fillet_sets.dead(self.info.shape, items):
                return False  # (never given to FreeCAD's own step)
        if not self._harmless():
            return False  # (tried first, beside this program: _trial)
        return (
            bool(getattr(self, "_good_last", False))
            and good is not None
            and good[0] is self.target
            and _alive(self.target)
            and not self._uses_step()
        )

    def _harmless(self):
        """OpenCASCADE surely comes back from the sizes now (FreeCAD's own step is about to be given them)."""
        if self._uses_step():
            return True  # (the step asks by itself)
        row = self._native_row()
        names = blend.blended_edges(self.info, self.groups[row])
        items = blend.plain_items(self.kind, self.info, names, self.spec["sets"][row])
        return not items or blend_beside.harmless(self.kind, self.info.shape, items)

    def _remember_good(self):
        target = self.target
        # the shape was checked already (by the trial, or by _target_ok): state only here
        if target is None or self._uses_step() or not self._target_ok(validate=False):
            self._good, self._good_last = None, False
            return
        props = {}
        for name in ("Radius", "ChamferType", "Size", "Size2", "Angle", "FlipDirection"):
            if hasattr(target, name):
                props[name] = getattr(target, name)
        base = (target.Base[0], list(target.Base[1])) if target.Base else None
        self._good = (target, base, props)
        self._good_last = True

    def _whole(self, ok):
        """`ok` again, and what FreeCAD's step did to the step before it is undone (kernel_blend)."""
        kernel_blend.step_ended(self.target, good=bool(ok))
        return ok

    def _target_ok(self, validate=True):
        """FreeCAD's Fillet/Chamfer built a sound result (it keeps an invalid one)."""
        target = self.target
        try:
            state = list(target.State)
            if "Invalid" in state or "Error" in state or "Touched" in state:
                return False
            shape = target.Shape
            if shape.isNull() or not shape.Solids:
                return False
            if len(shape.Solids) > max(1, len(self.info.shape.Solids)):
                return False
            if not validate:
                return True
            from . import fillet_robust

            # (valid, but edges at tolerances of millimetres: the trial refuses it too)
            return shape_checks.is_valid(shape) and not fillet_robust.blown(shape, self.info.shape)
        except Exception:
            return False

    def _back_to_good(self):
        """The direct change failed: the step goes back to the last preview that worked."""
        good = getattr(self, "_good", None)
        if good is None or good[0] is not self.target:
            return
        target, base, props = good
        try:
            if base is not None:
                target.Base = base
            for name, value in props.items():
                setattr(target, name, value)
            blend.recompute_keeping(self.doc, self.keep)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _swap(self, flat):
        """FreeCAD's Fillet / Chamfer becomes Fission 180's step (a second set, another type):
        the new step takes its place in the timeline, the steps after it stay on it."""
        old = self.target
        label = old.Label
        self._looks.restore()
        self._ghost = False

        def build(body):
            return fillet_sets.make(
                body, self.base, self.spec, flat, self.refs2, self.features, self.features2
            )

        name = old.Name
        new, _expressions = fillet_sets.replace(old, build)
        fillet_sets.carry_label(label, name, new)
        self.target = new
        log(
            "%s is now Fission 180's own step %s (more than FreeCAD's one size)" % (label, new.Name)
        )

    def _swap_back(self, refs, options):
        """The own step this dialog made only for a size another route builds (_for_route)
        becomes FreeCAD's Fillet / Chamfer again, now that the kernel builds the size in one
        run: a plain fillet is FreeCAD's step (Press Pull's fillet editing, the AI's
        edit_step work on it), in the same place of the timeline, under the name the person
        gave it (fillet_sets.carry_label)."""
        old = self.target
        label = old.Label
        self._looks.restore()
        self._ghost = False

        def build(body):
            return blend.make(body, self.base, refs, self.kind, options)

        name = old.Name
        new, _expressions = fillet_sets.replace(old, build)
        fillet_sets.carry_label(label, name, new)
        self.target = new
        self._for_route = False
        self._sync_formulas()
        log("%s is FreeCAD's own step %s again (the kernel builds this size)" % (label, new.Name))

    def _discard_target(self):
        """Every pick dropped (x, or the last edge clicked again) while making a new blend:
        the preview step goes away, so the body, the timeline and a measurement are back to
        the part as it was (it stayed in the body, hidden, and the body still measured it)."""
        target, self.target = self.target, None
        if not _alive(target):
            return
        self._looks.restore()  # its Coin nodes were changed for the preview
        self._ghost = False
        body = self.body
        try:
            with quiet_errors():
                if body is not None and any(o.Name == target.Name for o in body.Group):
                    body.removeObject(target)
                self.doc.removeObject(target.Name)
                if body is not None and _alive(self.base) and body.Tip is not self.base:
                    body.Tip = self.base
                blend.recompute_keeping(self.doc, self.keep)
        except Exception as exc:
            warn("%s: could not drop the preview: %s" % (self.title, exc))
        try:
            # FreeCAD hid the step before when the preview was added: the body shows its Tip
            self.base.ViewObject.Visibility = True
            self.base.ViewObject.makeTemporaryVisible(True)
        except Exception:
            pass

    def _compute_hint(self):
        """A size that does not fit and is not held at the limit (a formula, or picks that
        changed under it): the error also says the largest size that fits."""
        try:
            if self._closed or not self.error or not self._has_picks() or self.info is None:
                return
            if not value_limits.is_limit_error(self.error) or self._limit_searching():
                return
            if self._error_for is not None and self._error_for != self._sizes_key():
                return  # about sizes the boxes no longer hold (show_status drops it)
            if self._edit is not None and self._edit[0] == self._row_key():
                row, what = self._edit[0], self._edit[1]
            else:
                row = self._row_key()
                what = "radius" if self.kind == "fillet" else "distance"
                if row is not None and self.mode == "fillet" and self.kind == "fillet":
                    what = self._largest_size(row)
            size = self._value(row, what)
            key = self._limit_key(row, what)
            good, good_known = self._good_size(row, what, key, size)
            if size <= good:
                return
            found = []

            def find():
                found.append(
                    self.limits.find(
                        key,
                        self._limit_works(row, what),
                        size,
                        good,
                        good_known=good_known,
                        unit=self._unit(what),
                        keep=self.info.shape,
                    )
                )

            if self._without_waiting(find, self._compute_hint):
                return
            limit = found[0]
            if limit is not None and self.error and self._error_for == self._sizes_key():
                hint = value_limits.hint(limit, "hi", self._unit(what))
                which = self._size_name(row, what)
                if which:
                    hint = tfmt("{name}: {hint}", name=which, hint=hint)
                self._say(tfmt("⚠ {error}\n{hint}", error=self.error, hint=hint))
                self._ok_state()  # (a greyed OK's tooltip says it too)
            elif (
                limit is None
                and self.error
                and self._error_for == self._sizes_key()
                and self.limits.cached(key, size, good) == (True, None)
            ):
                # no smaller size builds either (the search tried down to `good`): the red
                # text and the greyed OK's tooltip must not say "use a smaller size"
                words = (self._size_name(row, what) or NAMES.get(what, what)).lower()
                self._set_error(value_limits.no_smaller(self.error, words, good, self._unit(what)))
                self.show_status()
        except Exception as exc:
            warn("%s size hint: %s" % (self.title, exc))

    def _size_name(self, row, what):
        """Which size a limit is about, when a row has several (Variable: "End Radius",
        "Radius point 2"; Asymmetric: "Distance 2"); "" for a row of one size."""
        if row is None or self.kind != "fillet" or self.mode != "fillet":
            return ""
        rtype = self.spec["sets"][row].get("radius_type", "constant")
        if rtype == "variable":
            if what.startswith("pt"):
                return tr("Radius point {number}", number=int(what[2:]) + 1)
            return NAMES.get(what, what)
        if rtype == "asymmetric":
            return tr("Distance 2") if what == "distance2" else tr("Distance 1")
        return ""

    def show_status(self):
        self._show_status_text()
        self._ok_state()

    def _show_status_text(self):
        if self.formula_error:
            self._say("⚠ " + self.formula_error)
            return
        if self._beside is not None and not self.error:
            self._say("")  # (the size is being tried: the note says so)
            return
        now = self._sizes_key()
        if self.error and self._error_for is not None and self._error_for != now:
            # a refusal of sizes the boxes no longer hold (held at the limit since): never
            # said under the sizes now ("Radius 4.39 mm is too big here" under a box that
            # held 4.03 mm, and OK refused: Luca's screenshot, 2026-12-15); those are built
            self._set_error(None)
            self._rebuild_soon()
        if self.error:
            self._say("⚠ " + self.error)
            return
        obj = self.target
        if obj is None or not self._has_picks():
            self._say("")
            return
        state = list(getattr(obj, "State", []))
        failed = "Invalid" in state or "Error" in state
        if failed or obj.Shape.isNull() or not shape_checks.is_valid(obj.Shape):
            if self._limit_searching():
                self._say("")  # the size is about to be held at the limit: the note says so
                return
            if self._built_for is not None and self._built_for != now:
                # the step's own words are about the sizes it was built with, not these
                self._say("")
                self._rebuild_soon()
                return
            if failed:
                self._say("⚠ " + blend.friendly(failed_steps.why(obj)))
            else:
                self._say(tr("⚠ The result is not a valid solid. Try a smaller size."))
            return
        broken = [
            o.Label
            for o in (self.body.Group if self.body else [])
            if o is not obj and "Invalid" in list(getattr(o, "State", []))
        ]
        if broken:
            self._say(tr("⚠ Later steps no longer work: {steps}", steps=", ".join(broken)))
            return
        self._say("")

    # -- OK greyed while a refusal stays ----------------------------------------------------
    def _unsettled_text(self):
        """True while a box holds typed text OK would still take (another number, a formula
        not taken yet, a value box next to an arrow being typed in)."""
        from .blend_field import parse_number

        fields = list(self.fields.values()) + [r[1] for r in self.point_rows if len(r) > 1]
        for field in fields:
            raw = getattr(field, "raw", None)
            if raw is None:
                continue
            try:
                number = parse_number(raw, field.unit)
                if number is None or abs(number - float(field.value())) > 1e-9:
                    return True
            except Exception:
                return True
        boxes = getattr(self.value_boxes, "boxes", {}) or {}
        return any(getattr(box, "edited", False) for box in list(boxes.values()))

    def _formula_sizes(self):
        """True when a size the step uses comes from a formula (never held at a limit)."""
        for (row, what), formula in self.row_formulas.items():
            if formula and what in self._sizes_used(row):
                return True
        return False

    def _ok_state(self):
        """OK is greyed, with the reason as its tooltip, while the refusal shown says that the
        sizes the boxes hold do not fit, no size could be held at a limit (each is a plain
        number: a formula is never rewritten, and OK keeps explaining it) and nothing is still
        to come (no search, no preview waiting, no text typed that OK would take): OK could
        only say the same again. Any change gives it back at once (_ok_allow). The verifier's
        race (2026-12-16): OK did nothing."""
        try:
            refused = (
                bool(self.error)
                and not self._closed
                and self._error_for == self._sizes_key()
                and value_limits.is_limit_error(self.error)
                and not self.formula_error
                and not self._formula_sizes()
                and not self._limit_searching()
                and not self._timer.isActive()
                and not self._unsettled_text()
            )
            if refused:
                self._ok_allow(False, self.message.text().strip())
            else:
                self._ok_allow(True)
        except Exception as exc:
            warn("%s OK button: %s" % (self.title, exc))

    def _ok_allow(self, on, reason=""):
        """OK clickable (on), or greyed with `reason` as its tooltip. (Giving it back is cheap:
        it runs on every change, every drag step included; only a greyed OK is looked at.)"""
        try:
            greyed = getattr(self, "_ok_greyed", None)
            if on:
                self._ok_greyed = None
                if greyed is not None and not greyed.isEnabled():
                    greyed.setEnabled(True)
                    greyed.setToolTip(self._ok_tip or "")
                    greyed.setStyleSheet(self._ok_style or "")
                self._ok_tip = self._ok_style = None
                return
            button = greyed
            if button is None:
                if taskui.current() is not self:
                    return
                button = taskui.dialog_button("accept", enabled_only=False)
                if button is None:
                    return
                self._ok_tip, self._ok_style = button.toolTip(), button.styleSheet()
                # (Dark and Light grey only the icon of a greyed push button: its words too)
                button.setStyleSheet(
                    (self._ok_style or "")
                    + " QPushButton:disabled { color: %s; }" % _disabled_color()
                )
            button.setEnabled(False)
            if button.toolTip() != reason:
                button.setToolTip(reason)
            self._ok_greyed = button
        except RuntimeError:
            self._ok_greyed = None  # (the panel's buttons went with it)
        except Exception as exc:
            warn("%s OK button: %s" % (self.title, exc))

    def value_box_edited(self):
        """Typing began in a value box next to an arrow (taskui.ValueBoxes): OK takes it."""
        self._ok_allow(True)

    def _rebuild_soon(self):
        """The sizes now are built soon (a search running builds them when it ends)."""
        if not self._closed and not self._limit_searching():
            self.schedule()

    def feature(self):
        return self.target

    def _say(self, text):
        """Show (or clear) the dialog's message, growing the panel so no line is cut off. The
        note of a size held at its limit shows under it while there is no error."""
        self.message.setText(text)
        limits = getattr(self, "limits", None)
        note = "" if text or limits is None else limits.note
        value_limits.show_note(getattr(self, "limit_label", None), note)
        width = max(self.message.width(), self.form.width() - 30, 260)
        self.message.setMinimumHeight(self.message.heightForWidth(width) if text else 0)

    # -- the live picture (fillet_live.py) ---------------------------------------------------
    def live_shown(self, spec):
        """Called each time the live picture shows new sizes (tests)."""

    def _live_key_now(self):
        """The picks and options the picture depends on (not the sizes: those come with each
        show)."""
        spec = copy.deepcopy(self.spec)
        for data in [spec] + list(spec.get("sets", [])):
            for key in ("radius", "chord", "start", "end", "distance", "distance2", "angle"):
                data.pop(key, None)
            data.pop("points", None)
            data.pop("count", None)
        return value_limits.make_key(
            "live",
            self.info.shape if self.info is not None else None,
            self.groups,
            self.refs2,
            [getattr(f, "Name", "") for f in self.features],
            [getattr(f, "Name", "") for f in self.features2],
            spec,
        )

    def _live_overlay(self):
        """The Overlay with the picture of the picks now (made once per set of picks), or
        None when there is nothing to show or it cannot be made."""
        if self._closed or self.info is None or not self._has_picks():
            return None
        key = self._live_key_now()
        if key == self._live_failed:
            return None
        if self._live is not None and key == self._live_key:
            return self._live
        from . import draft_ui, fillet_live

        try:
            placement = self.body.getGlobalPlacement() if self.body else None
            picture = fillet_live.Picture(
                self.info,
                self.spec,
                [list(g) for g in self.groups],
                list(self.refs2),
                list(self.features),
                list(self.features2),
                placement,
            )
            if self._live is None:
                color, line = draft_ui._colors(self.base)
                self._live = fillet_live.Overlay(Gui.ActiveDocument.ActiveView, color, line)
            self._live.hide()
            self._live.set_picture(picture)
            self._live_key = key
            return self._live
        except Exception as exc:
            self._live_failed = key
            self._live_key = None
            if self._live is not None:
                self._live.hide()
            if not isinstance(exc, ValueError):
                # a picture the picks cannot have (Full Round, smooth edges) is not news:
                # nothing goes to the Report view for it (the dialog's rule); a bug is
                log(
                    "%s: no live picture for these picks (%s); the preview follows on pauses"
                    % (self.title, exc)
                )
            return None

    def _live_soon(self):
        """Make the picture of new picks while nothing happens, so the first move of an arrow
        does not wait for it."""
        try:
            if self._live is not None and self._live_key == self._live_key_now():
                return
            QtCore.QTimer.singleShot(0, self._prepare_live)
        except Exception:
            pass

    def _prepare_live(self):
        try:
            if not self._closed and not getattr(self.doc, "Recomputing", False):
                self._live_overlay()
        except Exception as exc:
            warn("%s live picture: %s" % (self.title, exc))

    def _show_live(self):
        """The rounds at the dialog's sizes now (a few milliseconds): the preview solid is
        hidden behind the see-through part until the exact one is built. True when shown.
        A size the picture cannot draw (0, a bevel that never reaches the other face), a
        formula that does not work, or a size past the largest that fits (held there before
        this) shows nothing. A size past what the picture can show before that limit is
        known stops the picture (not the size) at the largest it can show (fillet_live)."""
        if self._closed or self.formula_error:
            self._hide_live()
            return False
        try:
            overlay = self._live_overlay()
            if overlay is None:
                return False
            try:
                overlay.show(self.spec, self._spec_ok)
            except ValueError:
                self._hide_live()
                return False
            self._hide_results()
            self.live_shown(overlay.spec)
            return True
        except Exception as exc:
            self._drop_live()
            warn("%s live picture: %s" % (self.title, exc))
            return False

    def _hide_results(self):
        """The preview solid out of the way of the live picture; the part before the step
        see-through around it (as with the preview)."""
        if self._live_hid:
            return
        if _alive(self.target) and self.target.ViewObject is not None:
            self.target.ViewObject.makeTemporaryVisible(False)
        if _alive(self.base) and self.base.ViewObject is not None:
            self.base.ViewObject.makeTemporaryVisible(True)
            if not self._looks.done("ghost"):
                for node in _nodes(self.base.ViewObject.RootNode, "SoMaterial"):
                    if node.getName().getString() == "ShapeMaterial":
                        self._looks.set(node, "transparency", GHOST / 100.0)
        self._live_hid = True

    def _hide_live(self):
        """The live picture away; the preview solid back where it was hidden for it."""
        live = getattr(self, "_live", None)
        if live is not None:
            try:
                live.hide()
            except Exception:
                pass
        if not getattr(self, "_live_hid", False):
            return
        self._live_hid = False
        try:
            if self._ghost and _alive(self.target) and self.target.ViewObject is not None:
                self.target.ViewObject.makeTemporaryVisible(True)
        except Exception as exc:
            warn("%s preview display: %s" % (self.title, exc))

    def _drop_live(self):
        self._hide_live()
        self._live = None
        self._live_key = None

    # -- OK / Cancel ------------------------------------------------------------------------
    def accept(self):
        closing = False
        try:
            # a size typed in the box next to an arrow and not taken yet (OK clicked, or
            # Enter over the view, while typing there): taken first, as its Enter would
            self.value_boxes.take_typed()
            for field in list(self.fields.values()):
                if hasattr(field, "settle"):
                    field.settle()  # typed, not settled yet: OK takes it (blend_field)
            for row in list(getattr(self, "point_rows", [])):
                if len(row) > 1 and hasattr(row[1], "settle"):
                    row[1].settle()
            self._timer.stop()
            if not self._has_picks() or self.info is None:
                self._say(
                    tr("⚠ Make a solid first (Create Sketch, then Extrude).")
                    if self.info is None
                    else tr("⚠ Select the edges or faces to chamfer first.")
                    if self.kind == "chamfer"
                    else tr("⚠ Select the edges or faces to fillet first.")
                )
                return self._ok_refused()
            if self.formula_error:  # a box holds text that is no value: fix it first
                self._say("⚠ " + self.formula_error)
                return self._ok_refused()
            self._accepting_limit = True  # a size past what fits is searched at once here
            try:
                if self._limit_searching():  # the search still running: its end now
                    with value_limits._WaitCursor():
                        if self._without_waiting(self._limit_job.finish):
                            self._limit_cancel()
                    self._timer.stop()
                if self._beside is None:
                    self._preview()
                for _ in range(3):
                    # a rebuild asked for meanwhile (sizes held at the limit after a
                    # refusal of the ones before): OK makes the sizes the boxes hold
                    stale = self._built_for is not None and self._built_for != self._sizes_key()
                    if self._beside is not None or not self._timer.isActive() and (self.error or not stale):
                        break
                    self._timer.stop()
                    self._preview()
            finally:
                self._accepting_limit = False
            if self._closed:
                return False  # (Esc, or another command, ended the dialog while OK computed)
            if self._beside is not None:
                self._ok_clicked = True  # (a size is tried beside this program first: OK then)
                return False
            self._show_sizes()
            obj = self.target
            if self.error or obj is None:
                self.show_status()
                return self._ok_refused()
            state = list(obj.State)
            if "Invalid" in state or "Error" in state or not shape_checks.is_valid(obj.Shape):
                self.show_status()
                return self._ok_refused()
            self._accepted = closing = True
            # Panel.accept() without its plain recompute: a later step this edit broke (and
            # the dialog named) would print its failure to the Report view once more.
            self.cleanup()
            # the steps after the marker waited (preview.hold): rebuilt now, and later blends
            # put back on their edges, in this undo step
            from . import edit_rollback, preview

            edit_rollback.restore(self.doc)
            if preview.catch_up(self.doc):
                blend.recompute_keeping(self.doc, self.keep)
            _end_transaction(self.doc)
            self._close()
            log("%s done" % self.title)
            return True
        except Exception as exc:
            if self._closed and not closing:
                return False  # (as above)
            self._accepted = False
            self._say("⚠ " + str(exc))
            return self._ok_refused()

    def _show_sizes(self):
        """The box of the size edited last shows the size used (a number typed past the
        largest that fits is held there; the box kept the number until it was left): what
        OK makes, or what the dialog stays open with, is what the box shows."""
        try:
            row = self._row_key()
            # (every size of the row: one held at its limit while another box was typed in
            # is not the size edited last; the verifier's race, 2026-12-16)
            for what in sorted(self._sizes_used(row)):
                if self._sources.get((row, what)) == "formula":
                    continue
                field = self._field_for(what)
                if field is None or field.formula or field.raw is not None:
                    continue
                value = self._value(row, what)
                if abs(float(field.value()) - value) > 1e-9:
                    field.set_value(value)
        except Exception as exc:
            warn("%s size box: %s" % (self.title, exc))

    def _ok_refused(self):
        """OK did not make the step: the dialog stays open and says why, in the dialog and
        next to the pointer, like a command that cannot start (commands.tell). A click on OK
        that changed nothing on the screen looked broken: the reason shown before OK was
        all there was, or nothing (wave 7, fix-8: the surfboard's fillet on GitHub, OK
        clicked and the dialog open for 240 s). False, for accept()."""
        try:
            text = self.message.text().strip()
            if not text:
                note = getattr(getattr(self, "limits", None), "note", "") or ""
                if self.kind == "chamfer":
                    text = (
                        tr("⚠ The chamfer cannot be made with these picks and this size: {reason}", reason=note)
                        if note
                        else tr("⚠ The chamfer cannot be made with these picks and this size. "
                        "Try a smaller size or fewer picks.")
                    )
                else:
                    text = (
                        tr("⚠ The fillet cannot be made with these picks and this size: {reason}", reason=note)
                        if note
                        else tr("⚠ The fillet cannot be made with these picks and this size. "
                        "Try a smaller size or fewer picks.")
                    )
                self._say(text)
            if not getattr(self, "_finishing", False):
                commands.tell(text.lstrip("⚠").strip())
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
        return False

    def finish(self):
        """Another command starts (Panel.finish: kept if it can be made, else dropped): no
        reason next to the pointer then, nobody clicked OK."""
        self._finishing = True
        try:
            return super().finish()
        finally:
            self._finishing = False

    def reject(self):
        self._accepted = False
        return super().reject()

    def cleanup(self):
        self._ok_allow(True)
        self._closed = True
        self._limit_cancel()
        self._drop_beside()
        value_limits.busy(self, False)
        for timer in (self._events, self._hint):
            try:
                timer.stop()
            except Exception:
                pass
        self._drop_live()
        self._remove_arrows()
        self.value_boxes.discard()
        for callback, kind in (
            (self._keys, "SoKeyboardEvent"),
            (self._mouse, "SoMouseButtonEvent"),
        ):
            if callback is not None:
                try:
                    self.view.removeEventCallback(kind, callback)
                except Exception:
                    pass
        self._keys = self._mouse = None
        release, self._release = getattr(self, "_release", None), None
        if release is not None:
            release.remove()
        if self.observer is not None:
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass
            self.observer = None
        self._hold_delete(False)
        if self._saving is not None:
            self._saving.remove()
            self._saving = None
        if self._watch is not None:
            try:
                App.removeDocumentObserver(self._watch)
            except Exception:
                pass
            self._watch = None
        if self.gate:
            try:
                Gui.Selection.removeSelectionGate()
            except Exception:
                pass
            self.gate = False
        if self._style is not None:
            try:
                Gui.Selection.setSelectionStyle(self._style)
            except Exception:
                pass
            self._style = None
        try:
            self._restore_display()
        except Exception as exc:
            warn("%s could not restore the view: %s" % (self.title, exc))
        super().cleanup()

    # -- shared handlers ------------------------------------------------------------------
    def _chain_toggled(self, on):
        try:
            if self.mode == "fillet":
                self.options["tangent_chain"] = bool(on)
            self._refresh_rows()
            self._sync()
            self._refs_changed()
        except Exception as exc:
            warn("%s tangent chain: %s" % (self.title, exc))


class FilletPanel(BlendPanel):
    kind = "fillet"
    title = tr("Fillet")
    icon = "fillet"

    def _type_row(self):
        self.type = _combo(
            [
                (tr("Fillet"), "fillet", True, tr("Round the picked edges")),
                (
                    tr("Rule Fillet"),
                    "rule",
                    True,
                    tr("Round every edge of the picked faces or features (also edges a later "
                    "change adds)"),
                ),
                (
                    tr("Full Round Fillet"),
                    "full_round",
                    True,
                    tr("Replace the top face of a rib or wall by a half round"),
                ),
            ]
        )
        _select(self.type, self.mode)
        self.type.currentIndexChanged.connect(self._mode_changed)
        self.layout.addRow(tr("Type"), self.type)

    def rule_rows(self):
        self.rule = _combo(
            [
                (tr("All Edges"), "all", True, tr("Every edge of the faces / features picked")),
                (
                    tr("Between Faces/Features"),
                    "between",
                    True,
                    tr("Only the edges where the first faces / features meet the second ones"),
                ),
            ]
        )
        _select(self.rule, self.spec.get("rule", "all"))
        self.rule.currentIndexChanged.connect(self._rule_changed)
        self.layout.addRow(tr("Rule"), self.rule)

    def _fields(self):
        self.radius_type = _combo(
            [
                (tr("Constant"), "constant", True, tr("The same radius along the whole edge")),
                (
                    tr("Chord Length"),
                    "chord",
                    True,
                    tr("The width of the round (from where it starts on one face to the other)"),
                ),
                (tr("Variable"), "variable", True, tr("Radius points along the edge")),
                (
                    tr("Asymmetric"),
                    "asymmetric",
                    True,
                    tr("A distance of its own on each of the edge's two faces (on a box edge "
                    "the round is a quarter of an ellipse)"),
                ),
            ]
        )
        self.radius_type.currentIndexChanged.connect(self._radius_type_changed)
        self.layout.addRow(tr("Radius Type"), self.radius_type)
        self.radius, self.radius_label = self._size_field(tr("Radius"), "radius")
        self.chord_field, self.chord_label = self._size_field(tr("Chord Length"), "chord")
        self.start_field, self.start_label = self._size_field(tr("Start Radius"), "start")
        self.end_field, self.end_label = self._size_field(tr("End Radius"), "end")
        self.distance1_field, self.distance1_label = self._size_field(tr("Distance 1"), "distance")
        self.distance2_field, self.distance2_label = self._size_field(tr("Distance 2"), "distance2")
        self.flip = QtWidgets.QToolButton()
        self.flip.setText(tr("⇄ Flip"))
        self.flip.setCheckable(True)
        self.flip.setObjectName("Fission180FilletFlip")
        self.flip.setToolTip(tr("Swap the faces Distance 1 and Distance 2 are measured on"))
        self.flip.toggled.connect(self._flip_toggled)
        self.flip_label = QtWidgets.QLabel(tr("Flip"))
        self.layout.addRow(self.flip_label, self.flip)
        self.points_box = QtWidgets.QWidget()
        self.points_layout = QtWidgets.QVBoxLayout(self.points_box)
        self.points_layout.setContentsMargins(0, 0, 0, 0)
        self.points_layout.setSpacing(2)
        self.add_point_button = QtWidgets.QPushButton(tr("Add Point"))
        self.add_point_button.setToolTip(tr("A radius point in the middle of the widest gap"))
        self.add_point_button.clicked.connect(self._add_point_clicked)
        self.points_layout.addWidget(self.add_point_button)
        self.layout.addRow(tr("Radius Points"), self.points_box)
        self.rounds = QtWidgets.QCheckBox(tr("Rounds (outside edges)"))
        self.rounds.setChecked(bool(self.spec.get("rounds", True)))
        self.fillets = QtWidgets.QCheckBox(tr("Fillets (inside edges)"))
        self.fillets.setChecked(bool(self.spec.get("fillets", True)))
        self.rounds.toggled.connect(self._rule_toggled)
        self.fillets.toggled.connect(self._rule_toggled)
        both = QtWidgets.QWidget()
        line = QtWidgets.QVBoxLayout(both)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(self.rounds)
        line.addWidget(self.fillets)
        self.rule_kinds = both
        self.layout.addRow("Rounds/Fillets", both)
        self.round_info = QtWidgets.QLabel("")
        self.round_info.setWordWrap(True)
        self.layout.addRow(tr("Radius"), self.round_info)
        self.sides_button = QtWidgets.QPushButton(tr("Automatic"))
        self.sides_button.setCheckable(True)
        self.sides_button.setToolTip(
            tr("The two faces beside the center face that the round touches: found by themselves; "
            "click here, then the two faces, to choose other ones")
        )
        self.sides_button.toggled.connect(self._sides_toggled)
        self.layout.addRow(tr("Side Faces"), self.sides_button)
        self.continuity = _combo(
            [
                (tr("Tangent (G1)"), "g1", True, tr("The round meets the faces smoothly (tangent)")),
                (
                    tr("Curvature (G2)"),
                    "g2",
                    False,
                    tr("Not available: OpenCASCADE builds circular (G1) rounds only"),
                ),
            ]
        )
        self.layout.addRow(tr("Continuity"), self.continuity)
        self.corner = _combo(
            [
                (tr("Rolling Ball"), "rolling_ball", True, tr("Corners where rounds meet are blended")),
                (
                    tr("Setback"),
                    "setback",
                    False,
                    tr("Not available: OpenCASCADE's fillet builder has no setback corners"),
                ),
            ]
        )
        self.layout.addRow(tr("Corner Type"), self.corner)

    def _update_visible(self):
        super()._update_visible()
        if not hasattr(self, "radius_type"):
            return
        mode = self.mode
        row = self.spec["sets"][min(self.active, len(self.spec["sets"]) - 1)]
        rtype = row.get("radius_type", "constant") if mode == "fillet" else "constant"
        self._show_row(self.radius_type, mode == "fillet")
        self._show_row(self.rule, mode == "rule")
        self._show_row(
            self.radius.widget, mode == "rule" or (mode == "fillet" and rtype == "constant")
        )
        self._show_row(self.chord_field.widget, mode == "fillet" and rtype == "chord")
        for field in (self.start_field, self.end_field):
            self._show_row(field.widget, mode == "fillet" and rtype == "variable")
        self._show_row(self.points_box, mode == "fillet" and rtype == "variable")
        for widget in (self.distance1_field.widget, self.distance2_field.widget, self.flip):
            self._show_row(widget, mode == "fillet" and rtype == "asymmetric")
        self._show_row(self.rule_kinds, mode == "rule")
        self._show_row(self.round_info, mode == "full_round")
        self._show_row(self.sides_button, mode == "full_round")
        self._show_row(self.continuity, mode != "full_round")
        self._show_row(self.corner, mode != "full_round")
        self.add_row_button.setToolTip(
            tr("Add another full round") if mode == "full_round" else tr("Add a selection set")
        )
        if hasattr(self, "formulas"):
            self.show_formulas()

    def _load_row(self):
        super()._load_row()
        if not hasattr(self, "radius_type"):
            return
        if self.mode == "fillet":
            _select(self.radius_type, self.options.get("radius_type", "constant"))
        _select(self.rule, self.spec.get("rule", "all"))
        _select(self.type, self.mode)
        for box, key in ((self.rounds, "rounds"), (self.fillets, "fillets")):
            box.blockSignals(True)
            box.setChecked(bool(self.spec.get(key, True)))
            box.blockSignals(False)
        self.chain.blockSignals(True)
        self.chain.setChecked(self._chained())
        self.chain.blockSignals(False)
        self.flip.blockSignals(True)
        self.flip.setChecked(bool(self.options.get("flip")) if self.mode == "fillet" else False)
        self.flip.blockSignals(False)
        self._rebuild_points()
        self._update_visible()

    def _preview(self):
        super()._preview()
        if self.mode == "full_round" and hasattr(self, "round_info"):
            sizes = [self._round_radius(i) for i, g in enumerate(self.groups) if len(g) == 3]
            changes = 0.0 in sizes
            sizes = [s for s in sizes if s]
            self.round_info.setText(
                tr("Touches the face and both side faces: the radius changes along the face.")
                if changes
                else tr("Touches the face and its side faces: {radii}", radii=", ".join(self._in_units(s) for s in sizes))
                if sizes
                else tr("Touches the face and its side faces (pick a face).")
            )

    # -- Fusion's Type and Rule ------------------------------------------------------------------
    def _mode_changed(self, *_):
        """Fillet / Rule Fillet / Full Round Fillet: each picks something else, so the picks
        start over (as in Fusion)."""
        try:
            mode = self.type.currentData()
            if mode == self.mode:
                return
            self._hand = None
            self.spec["mode"] = mode
            self.spec["sets"] = [self._new_set(mode)]
            self.groups = [[]]
            self.active = 0
            self.refs2, self.features, self.features2 = [], [], []
            self.row_formulas = {}
            self._choose_box(0)
            self.help.setText(self._help_text())
            self._load_row()
            self._refresh_rows()
            self._sync()
            self._refs_changed()
        except Exception as exc:
            warn("Fillet type: %s" % exc)

    def _rule_changed(self, *_):
        try:
            self.spec["rule"] = self.rule.currentData()
            if self.spec["rule"] != "between":
                self.refs2, self.features2 = [], []
                self._choose_box(0)
            self._update_visible()
            self._sync()
            self._refs_changed()
        except Exception as exc:
            warn("Fillet rule: %s" % exc)

    def _rule_toggled(self, *_):
        self.spec["rounds"] = self.rounds.isChecked()
        self.spec["fillets"] = self.fillets.isChecked()
        self._refs_changed()

    # -- Radius Type -----------------------------------------------------------------------------
    def _radius_type_changed(self, *_):
        try:
            rtype = self.radius_type.currentData()
            row = self.options
            if row.get("radius_type") == rtype:
                return
            if rtype == "variable" and not row.get("points"):
                row["start"] = row["end"] = float(row.get("radius", 1.0))
            if rtype == "asymmetric" and row.get("radius_type") == "constant":
                # (the same round on a box edge: it meets each face one radius away)
                row["distance"] = row["distance2"] = float(row.get("radius", 1.0))
            if rtype == "chord" and row.get("radius_type") == "constant":
                row["chord"] = round(core.radius_chord(row.get("radius", 1.0), math.pi / 2), 2)
            row["radius_type"] = rtype
            self._load_row()
            self._refresh_rows()
            self.help.setText(self._help_text())
            self._refs_changed()
        except Exception as exc:
            warn("Fillet radius type: %s" % exc)

    def _rebuild_points(self):
        """The Variable row's radius points: a position (0 = start of the edge, 1 = its end)
        and a radius each, and a button that removes the point."""
        if not hasattr(self, "points_layout"):
            return
        row = self.options if self.mode == "fillet" else {}
        points = row.get("points", []) if row.get("radius_type") == "variable" else []
        runs = 0
        if points and self.info is not None and self.refs:
            runs = fillet_sets.run_count(self.info, self.refs, self._chained())
        labels = getattr(self, "point_runs", [])
        if len(points) == len(self.point_rows) and len(labels) == len(points):
            for (spin, field, _button), label, point in zip(self.point_rows, labels, points):
                spin.blockSignals(True)
                spin.setValue(float(point[0]))
                spin.blockSignals(False)
                field.set_value(float(point[1]))
                k = points.index(point)
                field.set_formula(self.row_formulas.get((self._row_key(), "pt%d" % k), ""))
                self._show_run(label, point, runs)
            return
        for spin, field, button in self.point_rows:
            for widget in (spin, field.widget, button):
                widget.hide()
                widget.deleteLater()
        for label in labels:
            label.hide()
            label.deleteLater()
        self.point_runs = []
        # the rows' layouts out (their widgets go above), found as the layout's children: no
        # itemAt(), whose items PySide would keep after Qt deletes them (layout_items.py)
        for line in layout_items.sub_layouts(self.points_layout):
            index = self.points_layout.indexOf(line)
            if index >= 0:
                self.points_layout.takeAt(index)
        self.point_rows = []
        for k, point in enumerate(points):
            position, radius = point[0], point[1]
            line = QtWidgets.QHBoxLayout()
            line.setSpacing(4)
            label = QtWidgets.QLabel("")
            label.setObjectName("Fission180RadiusPointRun%d" % k)
            self._show_run(label, point, runs)
            line.addWidget(label)
            self.point_runs.append(label)
            spin = PlaceBox(self, lambda text, k=k: self._place_formula(k, text))
            spin.setObjectName("Fission180RadiusPointPosition%d" % k)
            spin.setDecimals(3)
            spin.setRange(0.001, 0.999)
            spin.setSingleStep(0.05)
            spin.setValue(float(position))
            spin.setToolTip(tr("Where the point is: 0 = start of the edge, 1 = its end"))
            spin.valueChanged.connect(lambda value, k=k: self._point_moved(k, value))
            field = ValueField(_PointPanel(self), "pt%d" % k, float(radius), minimum=0.0)
            field.set_formula(self.row_formulas.get((self._row_key(), "pt%d" % k), ""))
            self._ok_follows(field)
            button = QtWidgets.QToolButton()
            button.setText("✕")
            button.setToolTip(tr("Remove this radius point"))
            button.clicked.connect(lambda *_a, k=k: self._remove_point(k))
            line.addWidget(spin)
            line.addWidget(field.widget, 1)
            line.addWidget(button)
            layout_items.insert_layout(self.points_layout, self.points_layout.count() - 1, line)
            self.point_rows.append((spin, field, button))
        self.show_formulas()

    def _place_formula(self, k, text):
        """A radius point's position was typed: `text` is its formula, "" for a number."""
        if self._closed:
            return
        self.formula_error = ""
        key = (self._row_key(), "at%d" % k)
        if self.row_formulas.get(key, "") == text:
            return
        if text:
            self.row_formulas[key] = text
        else:
            self.row_formulas.pop(key, None)
        self.show_formulas()
        self.schedule()

    def _remap_points(self):
        """The radius points of each Variable row stay on the edges they were on when the
        set's edges change (a run is found again by its first edge; its number changes when
        an edge picked before it joins or splits the runs); a point whose edges went is
        dropped."""
        anchors = getattr(self, "_anchors", {})
        found = {}
        for i, (row, refs) in enumerate(zip(self.spec["sets"], self.groups)):
            if self.mode != "fillet" or row.get("radius_type") != "variable" or not refs:
                continue
            try:
                edges = fillet_sets.chain_points(self.info, refs, self._row_chained(i))
            except Exception:
                continue
            firsts = {}
            for name, _rev, _s0, _s1, run in edges:
                firsts.setdefault(run, name)
            now = [firsts[k] for k in sorted(firsts)]
            found[i] = now
            before = anchors.get(i)
            if not before or before == now or not row.get("points"):
                continue
            where = {name: run for name, _rev, _s0, _s1, run in edges}
            kept = []
            for at, point in enumerate(row["points"]):
                old = core.point_run(point)
                if old >= len(before) or before[old] not in where:
                    continue
                run = where[before[old]]
                kept.append((at, [point[0], point[1], run] if run else [point[0], point[1]]))
            kept.sort(key=lambda p: (core.point_run(p[1]), p[1][0]))
            row["points"] = [p for _at, p in kept]
            came = [at for at, _p in kept]
            self.row_formulas = core.moved_formulas(self.row_formulas, i, came)
        self._anchors = found

    @staticmethod
    def _show_run(label, point, runs):
        """The number of the run (connected edges of the set) a radius point is on, shown
        only when the set has more than one."""
        run = core.point_run(point)
        label.setText("%d:" % (run + 1) if runs > 1 else "")
        label.setToolTip(
            tr("On the edges of group {group} of this set (its connected edges: position 0 is where "
            "they start, 1 where they end)", group=run + 1)
        )
        label.setVisible(runs > 1)

    def _point_moved(self, k, value):
        try:
            points = self.options.get("points", [])
            if k < len(points):
                points[k][0] = float(value)
                self._update_arrows()
                self.schedule()
        except Exception as exc:
            warn("Fillet radius point: %s" % exc)

    def _remove_point(self, k):
        try:
            points = self.options.get("points", [])
            if k < len(points):
                came = [i for i in range(len(points)) if i != k]
                self.row_formulas = core.moved_formulas(self.row_formulas, self._row_key(), came)
                del points[k]
                QtCore.QTimer.singleShot(0, self._points_changed)
        except Exception as exc:
            warn("Fillet radius point: %s" % exc)

    def _points_changed(self):
        try:
            if self._closed:
                return
            self._rebuild_points()
            self._refresh_rows()
            self._refs_changed()
        except Exception as exc:
            warn("Fillet radius points: %s" % exc)

    def _flip_toggled(self, on):
        """Asymmetric's Flip: Distance 1 goes on the other face (of every edge of the set)."""
        try:
            if self.mode != "fillet":
                return
            self.options["flip"] = bool(on)
            self._refresh_rows()
            self._hide_live()  # (the picture of the other side)
            self._update_arrows()
            self.schedule()
        except Exception as exc:
            warn("Fillet flip: %s" % exc)

    def _add_point_clicked(self, *_):
        try:
            if self._add_point():
                self._points_changed()
        except Exception as exc:
            warn("Fillet add point: %s" % exc)


class ChamferPanel(BlendPanel):
    kind = "chamfer"
    title = tr("Chamfer")
    icon = "chamfer"

    def _fields(self):
        types = [(label, value, True, "") for value, _freecad, label in blend.CHAMFER_TYPES]
        current = [v for v, _f, _l in blend.CHAMFER_TYPES].index(
            self.options.get("chamfer_type", "equal")
        )
        self.ctype = _combo(types, current)
        self.layout.addRow(tr("Chamfer Type"), self.ctype)
        self.distance, self.distance_label = self._size_field(tr("Distance"), "distance")
        self.distance2, self.distance2_label = self._size_field(tr("Distance 2"), "distance2")
        self.angle, self.angle_label = self._size_field(tr("Angle"), "angle", unit="deg")
        self.flip = QtWidgets.QToolButton()
        self.flip.setText(tr("⇄ Flip"))
        self.flip.setCheckable(True)
        self.flip.setChecked(bool(self.options.get("flip")))
        self.flip.setToolTip(tr("Swap the faces the two sizes are measured on"))
        self.flip_label = QtWidgets.QLabel(tr("Flip"))
        self.layout.addRow(self.flip_label, self.flip)
        self.corner = _combo(
            [
                (tr("Chamfer"), "chamfer", True, tr("Corners where chamfers meet get a flat face")),
                (
                    tr("Miter", about="a corner where two chamfers meet in a sharp edge"),
                    "miter",
                    False,
                    tr("Not available: OpenCASCADE's chamfer builder makes flat corners only"),
                ),
                (
                    tr("Blend"),
                    "blend",
                    False,
                    tr("Not available: OpenCASCADE's chamfer builder makes flat corners only"),
                ),
            ]
        )
        self.layout.addRow(tr("Corner Type"), self.corner)
        self.ctype.currentIndexChanged.connect(self._type_changed)
        self.flip.toggled.connect(self._flip_toggled)
        self._update_rows()

    def _update_rows(self):
        ctype = self.ctype.currentData()
        two, angle = ctype == "two", ctype == "angle"
        self.distance_label.setText(tr("Distance 1") if two else tr("Distance"))
        for widget in (self.distance2.widget, self.distance2_label):
            widget.setVisible(two)
        for widget in (self.angle.widget, self.angle_label):
            widget.setVisible(angle)
        for widget in (self.flip, self.flip_label):
            widget.setVisible(two or angle)
        if hasattr(self, "formulas"):
            self.show_formulas()

    def _load_row(self):
        super()._load_row()
        if not hasattr(self, "ctype"):
            return
        _select(self.ctype, self.options.get("chamfer_type", "equal"))
        self.flip.blockSignals(True)
        self.flip.setChecked(bool(self.options.get("flip")))
        self.flip.blockSignals(False)
        self._update_rows()

    def _type_changed(self, *_):
        self.limits.note = ""
        self._update_rows()
        self._collect()
        self._refresh_rows()
        self._update_arrows()
        self.schedule()

    def _flip_toggled(self, *_):
        self._collect()
        self._update_arrows()
        self.schedule()

    def _collect(self):
        self.options["chamfer_type"] = self.ctype.currentData()
        self.options["flip"] = self.flip.isChecked()


# -- commands ------------------------------------------------------------------------------
class _BlendCommand:
    panel = FilletPanel
    menu = tr("Fillet")
    tip = ""

    def GetResources(self):
        return {
            "MenuText": self.menu,
            "ToolTip": self.tip,
            "Pixmap": ui_icon_path(self.panel.icon),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            start(self.panel)
        except Exception as exc:
            warn("%s could not start: %s" % (self.menu, exc))


def _selected_body():
    """The body the selected edges/faces belong to (it may not be the active one)."""
    for sel in Gui.Selection.getSelectionEx():
        parent = sel.Object.getParentGeoFeatureGroup()
        if parent is not None and parent.TypeId == "PartDesign::Body":
            return parent
    return None


def _same_info(given, base):
    """The ShapeInfo start() made, when it is of `base` and of the shape `base` has now."""
    try:
        if given is None:
            return None
        feature, info = given
        if feature is None or info is None or feature.Name != base.Name:
            return None
        if feature.Document is not base.Document or not info.shape.isEqual(base.Shape):
            return None
        return info
    except Exception:
        return None


def start(panel_class):
    """Run Fillet/Chamfer: with edges/faces already selected it starts with them."""
    selection, picked_body = [], None
    if not Gui.Control.activeDialog():
        # (with a dialog open, the selection is that dialog's picks, not the user's: F
        # pressed inside a Fillet finishes it and starts a new one with nothing picked)
        selection = [(s.Object, list(s.SubElementNames)) for s in Gui.Selection.getSelectionEx()]
        picked_body = _selected_body()
    surface_picks = _surface_handover_picks()
    if not commands.finish_open_dialog():
        return None
    if _to_surface(panel_class, surface_picks):
        return None  # edges of a surface body: SURFACE > MODIFY's Fillet / Chamfer (surfmod)
    doc = App.ActiveDocument
    if picked_body is not None and picked_body is not commands.active_body():
        try:  # Fusion rounds the edges you picked, whichever body they are on
            Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", picked_body)
        except Exception as exc:
            warn("could not activate %s: %s" % (picked_body.Label, exc))
    body = commands.find_body()
    base = solid_base(body)
    if base is None:
        # (the active component's body holds only a sketch, say, while the design has solids: the
        # first click moves the dialog to the body it is on, _follow_other_body)
        body = _shown_solid_body(doc)
        base = solid_base(body)
    if base is None:
        commands.tell(
            tr("{command} needs a solid to round: make one first (Create Sketch, then Extrude).", command=panel_class.title)
        )
        return None
    info = blend.ShapeInfo(base.Shape)
    _reselect(selection)
    refs = picks_from_selection(body, info, base)
    panel = None
    try:
        panel = panel_class(doc, refs=refs, info=(base, info))
        Gui.Control.showDialog(panel)
    except Exception:
        if panel is not None and not panel._closed:
            try:
                panel.reject()
            except Exception:
                pass
        raise
    log("%s started with %d pick(s)" % (panel_class.title.lower(), len(refs)))
    return panel


def _shown_solid_body(doc):
    """The first body with a solid that is in view, or None."""
    from . import bodies

    try:
        used_up = bodies.consumed(doc)
        for body in bodies.list_bodies(doc):
            if body.Name not in used_up and bodies.on_screen(body) and solid_base(body) is not None:
                return body
    except Exception as exc:
        warn("bodies in view: %s" % exc)
    return None


def _surface_handover_picks():
    """The selection as [(object, element, point)] (read before a dialog closes), for the
    surface hand-over below."""
    try:
        from . import pickpanel

        if Gui.Control.activeDialog():
            return []
        return pickpanel.selection_entries(App.ActiveDocument)
    except Exception:
        return []


def _to_surface(panel_class, picks):
    """Fillet / Chamfer of edges of a surface body (Fusion's SURFACE > MODIFY > Fillet,
    Chamfer) is a step of its own (surfmod.py; FreeCAD's PartDesign::Fillet needs a solid):
    hand over when the edges picked are on a surface body, or nothing is picked while the
    SURFACE tab shows one (or there is no solid to round). surface-4."""
    try:
        from . import surfmod_ui

        kind = "surface_chamfer" if panel_class.title == "Chamfer" else "surface_fillet"
        solid_ready = solid_base(commands.find_body()) is not None or bool(
            _shown_solid_body(App.ActiveDocument)
        )
        return surfmod_ui.take_blend(kind, picks, solid_ready)
    except Exception as exc:
        warn("surface fillet: %s" % exc)
        return False


def _reselect(selection):
    """finish_open_dialog() clears the selection; put back what the user had picked."""
    if Gui.Selection.getSelectionEx() or not selection:
        return
    for obj, subs in selection:
        try:
            if subs:
                Gui.Selection.addSelection(obj, subs)
            else:
                Gui.Selection.addSelection(obj)
        except Exception:
            pass


class FilletCommand(_BlendCommand):
    panel = FilletPanel
    menu = tr("Fillet")
    tip = (
        tr("Round edges: click edges or faces, drag the arrow or type a radius, "
        "with a live preview (F)")
    )


class ChamferCommand(_BlendCommand):
    panel = ChamferPanel
    menu = tr("Chamfer")
    tip = tr("Bevel edges: equal distance, two distances or distance and angle, " "with a live preview")


def edit_fillet(obj):
    """Timeline double-click: the Fillet dialog with the feature's edges picked."""
    Gui.Control.showDialog(FilletPanel(obj.Document, feature=obj))


def edit_chamfer(obj):
    Gui.Control.showDialog(ChamferPanel(obj.Document, feature=obj))


COMMANDS = {"Fission180_Fillet": FilletCommand, "Fission180_Chamfer": ChamferCommand}
EDITORS = {
    blend.FILLET: edit_fillet,
    blend.CHAMFER: edit_chamfer,
    "Fission180::" + fillet_sets.FISSION180_TYPES["fillet"]: edit_fillet,
    "Fission180::" + fillet_sets.FISSION180_TYPES["chamfer"]: edit_chamfer,
}
