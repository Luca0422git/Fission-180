# SPDX-License-Identifier: LGPL-2.1-or-later
"""The FORM workspace: Create Form, Finish Form, the picks, the dialogs of the tools in form_tools.

A form is open exactly while the design has a draft (form_draft): sync() looks for one after every
undo, redo, opening and change of design, and opens or closes the Session: the drawing (form_view),
the mouse (form_mouse) and the ribbon's FORM tab, which takes the place of the design's tabs as in
Fusion. Every tool is one undo step; its dialog (ToolPanel) comes from its form_tools entry.

Spec and sources: docs/fission180/parity/form-window.md."""

import FreeCAD as App
import FreeCADGui as Gui
import numpy as np

from . import busy, form_analysis
from . import bodies, commands, form, form_draft, form_look, form_mouse, form_pick, hole_common, log, taskui, warn
from . import form_cage as fc
from . import form_tools as ft
from .compat import QtCore, QtWidgets
from .number_box import WholeBox
from .i18n import tjoin, tr, trn

SESSIONS = {}  # document name -> Session
KINDS = form_pick.KINDS
_WATCH = {"observer": None, "due": False}


def _later(fn, *args):
    QtCore.QTimer.singleShot(0, lambda: fn(*args))


def current():
    """The Session of the design in front, or None."""
    doc = App.ActiveDocument
    return SESSIONS.get(doc.Name) if doc is not None else None


def is_open():
    return current() is not None


# ---------------------------------------------------------------- one open form
class Session:
    """visit: the bodies as they are in the draft. picks: what is picked while no tool is open.
    panel: the open tool's dialog, or None. shown: the visit drawn now (a tool's preview)."""

    def __init__(self, draft):
        self.doc, self.name = draft.Document, draft.Document.Name
        self.visit = self.shown = form_draft.visit_of(draft)
        self.text = draft.Visit
        self.picks = nothing()
        self.panel = None
        self.placement = form_draft.placement(draft)
        self.view3d = Gui.getDocument(self.name).ActiveView
        self.view = self.ghost = None
        self.mouse, self.kept = None, {}
        self.analysis = None  # (form_analysis_ui.Watch, while the clay is coloured)
        from . import form_view

        self.view = form_view.FormView(self.view3d, self.placement)
        self.ghost = form_view.FormView(self.view3d, self.placement, bare=True)
        self.show()
        self.mouse = form_mouse.Mouse(self)

    @property
    def draft(self):
        return form_draft.of(self.doc)

    @property
    def cage(self):
        return self.visit.cage

    def close(self):
        if self.analysis is not None:
            self.analysis.stop()
            self.analysis = None
        for part in (self.mouse, self.view, self.ghost):
            if part is not None:
                part.remove()
        self.mouse = self.view = self.ghost = None

    # -- the picture -----------------------------------------------------------------------
    def show(self, visit=None, picks=None):
        """Draw a visit (a preview; None: as it is). picks: numbers of that visit's cage."""
        self.shown = visit or self.visit
        self.view.show(self.shown.cage, self.shown.hidden_faces())
        same = self.shown is self.visit or self.shown.cage.faces == self.cage.faces
        if same:
            self.ghost.empty()
        else:  # (what is clicked belongs to the cage from before the tool: a look of its own)
            self.ghost.mode, self.ghost.quick = self.view.mode, self.view.quick
            self.ghost.show(self.cage, self.visit.hidden_faces())
        self.base = self.view if same else self.ghost
        if picks is None or same:
            picks = self.panel.picks() if self.panel is not None else self.picks
            self.base.pick(picks)
            if not same:
                self.view.pick({})
        else:
            self.view.pick(picks)
            self.ghost.pick({})
        if self.analysis is not None:
            self.analysis.again()
        elif self.view.painted:
            self.view.colour_by(None)
        self.redraw()

    def redraw(self):
        try:
            self.view3d.redraw()
        except Exception:
            pass

    def set_mode(self, mode):
        self.view.mode = mode
        self.show(self.shown if self.shown is not self.visit else None)
        log("Form: display mode %s" % mode)

    def set_quick(self, on):
        self.view.quick = bool(on)
        self.show(self.shown if self.shown is not self.visit else None)
        log("Form: better performance %s" % ("on" if on else "off"))

    def fit(self, faces=None):
        """These faces (or all that is shown) fill the view."""
        cage = self.cage if faces is None else ft.part(self.cage, faces)[0]
        look = form_look.Look(cage, self.view.mode, quick=True)
        box = look.box()
        if box is None:
            return
        from pivy import coin

        low, high = box
        found = App.BoundBox()
        for x in (low[0], high[0]):
            for y in (low[1], high[1]):
                for z in (low[2], high[2]):
                    found.add(self.placement.multVec(App.Vector(float(x), float(y), float(z))))
        cube, at, root = coin.SoCube(), coin.SoTranslation(), coin.SoSeparator()
        cube.width, cube.height, cube.depth = (max(v, 1e-3) for v in
                                               (found.XLength, found.YLength, found.ZLength))  # fmt: skip
        at.translation.setValue(*found.Center)
        root.ref()
        root.addChild(at)
        root.addChild(cube)
        self.view3d.getCameraNode().viewAll(root, self.view3d.getViewer().getSoRenderManager()
                                            .getViewportRegion())  # fmt: skip
        root.unref()

    # -- the picks --------------------------------------------------------------------------
    def kinds(self):
        return self.panel.kinds() if self.panel is not None else KINDS

    def set_picks(self, picks):
        self.picks = nothing(picks)
        self.base.pick(self.picks)
        self.redraw()

    def picked(self, found, add, whole=False):
        """The mouse's picks: {kind: [...]}. add: "set" (instead of what was), "add" or "toggle"."""
        if self.panel is not None:
            self.panel.picked(found, add, whole)
            return
        self.set_picks(merged(self.picks, found, add))

    def spread(self, name):
        """Grow, Shrink, Loop, Loop Grow, Ring, Invert, Next, Previous on what is picked now."""
        panel, cage = self.panel, self.cage
        picks = panel.picks() if panel is not None else self.picks
        kinds = [k for k in (panel.kinds() if panel is not None else KINDS) if k in KINDS]
        if name == "invert":
            found = form_pick.invert(cage, picks, kinds, self.visit.hidden_faces())
        elif name in ("loop", "loop_grow", "ring"):
            way = getattr(form_pick, name)
            edges = {e for one in picks["edges"] for e in way(cage, one)}
            if not edges:
                commands.tell(
                    tr("Pick an edge first: Loop follows it.") if name == "loop" else
                    tr("Pick an edge first: Loop Grow follows it.") if name == "loop_grow" else
                    tr("Pick an edge first: Ring follows it."))  # fmt: skip
                return
            found = nothing({"edges": sorted(edges)})
        elif name in ("grow", "shrink"):
            found = getattr(form_pick, name)(cage, picks)
        else:
            found = form_pick.after(cage, picks, back=name == "previous")
        self.picked(found, "set")

    def clear(self):
        self.picked({}, "set")

    # -- the document --------------------------------------------------------------------------
    def reload(self):
        """The draft changed (an undo, a redo, the AI connector)."""
        draft = self.draft
        if draft is None or draft.Visit == self.text:
            return
        if self.panel is not None:
            self.panel.reject()
        self.visit, self.text = form_draft.visit_of(draft), draft.Visit
        self.picks = nothing()
        self.show()
        _refresh_browser()

    def keep(self, cage, picks=None):
        """What a tool made, into the draft (inside the undo step that is open)."""
        self.visit = self.visit.with_cage(cage, form_draft.next_name(self.draft))
        form_draft.write(self.draft, self.visit)
        self.text = self.draft.Visit
        self.picks = nothing(picks)
        _later(_refresh_browser)

    def edit(self, title, cage, picks=None):
        """One change without a dialog, one undo step."""
        from . import transactions

        with transactions.undo_step(self.doc, title):
            self.keep(cage, picks)
        self.show()
        log("Form: %s" % title)

    def context(self):
        way = None
        try:
            look = self.placement.Rotation.inverted().multVec(self.view3d.getViewDirection())
            way = (look.x, look.y, look.z)
        except Exception:
            pass
        look = getattr(getattr(self, "view", None), "look", None)
        kind = "surface" if look is None or look.mode == "Smooth" else "control"
        return ft.Context(self.doc, [b.name for b in self.visit.bodies], way, self.placement, kind, self.kept)


def nothing(picks=None):
    out = ft.empty_picks()
    for kind, found in (picks or {}).items():
        if kind in out:
            out[kind] = list(found)
    return out


def need_filled(box):
    """Something is picked in this selection box."""
    return any(len(some) for some in box.values())


def merged(old, found, add):
    """Picks after a click or a box: "set", "add" or "toggle" (what is there goes, the rest comes)."""
    if add == "set":
        return nothing(found)
    out = nothing(old)
    for kind, some in found.items():
        for one in some:
            if one not in out[kind]:
                out[kind].append(one)
            elif add == "toggle":
                out[kind].remove(one)
    return out


# ---------------------------------------------------------------- opening and closing
def sync():
    """Make the workspace what the designs' drafts say."""
    _WATCH["due"] = False
    try:
        for name, session in list(SESSIONS.items()):
            if name not in App.listDocuments() or form_draft.of(App.getDocument(name)) is None:
                del SESSIONS[name]
                if name in App.listDocuments():
                    if session.panel is not None:
                        session.panel.gone()
                    session.close()
                elif session.mouse is not None:
                    session.mouse.remove()
        doc = App.ActiveDocument
        draft = form_draft.of(doc)
        if draft is not None:
            if doc.Name in SESSIONS:
                SESSIONS[doc.Name].reload()
            elif _has_view(doc):
                ft.load(warn)
                SESSIONS[doc.Name] = Session(draft)
                log("Form workspace open in %s" % doc.Label)
        inside = doc is not None and doc.Name in SESSIONS
        _show_tab(inside)
        if inside or _WATCH.get("inside"):
            # (every undo, every other tab and every design that is opened comes here: without a form,
            # now and the last time, the two show what they showed; 1.2 s in a large assembly)
            _refresh_browser()
            _refresh_timeline()
        _WATCH["inside"] = inside
    except Exception as exc:
        warn("Form workspace: %s" % exc)


def _has_view(doc):
    try:
        view = Gui.getDocument(doc.Name).ActiveView
        return view is not None and hasattr(view, "getSceneGraph") and taskui.view_widget() is not None
    except Exception:
        return False


def sync_soon(*_args):
    if App.GuiUp and not _WATCH["due"]:  # (without a window it never fired, and crashed PySide at the program's end)
        _WATCH["due"] = True
        QtCore.QTimer.singleShot(0, sync)


class _Observer:
    slotUndoDocument = slotRedoDocument = slotActivateDocument = slotFinishRestoreDocument = (
        lambda self, *_a: sync_soon())  # fmt: skip

    def slotDeletedDocument(self, doc):
        """The session goes with its design at once: the same file opened again right after has the same
        name, and Finish Form would ask the design that is gone."""
        try:
            session = SESSIONS.pop(doc.Name, None)
            if session is not None and session.mouse is not None:
                session.mouse.remove()
        except Exception as exc:
            warn("Form workspace: %s" % exc)
        sync_soon()


def _show_tab(on):
    try:
        from . import shell

        ribbon = shell.ribbon()
        if ribbon is not None:
            ribbon.set_form_mode(on)
    except Exception as exc:
        warn("Form tab: %s" % exc)


def _refresh_timeline():
    """An empty timeline says how to begin, in a form other than in a design."""
    from . import timeline_ui

    shown = timeline_ui.widget()
    if shown is not None:
        shown.refresh(force=True)


def _refresh_browser():
    from . import mesh_ui

    mesh_ui._refresh_browser()


def problem():
    """Why no form can be made now, or None: in the headset the hands cannot pull on one yet
    (Create Form is greyed there and says this: search_core.NEVER_HERE)."""
    from . import vr_view

    if not vr_view.running():
        return None
    return (tr("Forms are made with the mouse: use the Form workspace on a computer. A finished form is an "
            "ordinary body here."))  # fmt: skip


def _in_vr():
    """True (and it says why) in the headset."""
    why = problem()
    if why:
        commands.tell(why)
    return bool(why)


def create_form(doc=None):
    if _in_vr() or not commands.finish_open_dialog():
        return None
    doc = doc or App.ActiveDocument
    if doc is None:
        commands.ensure_body()
        doc = App.ActiveDocument
    form_draft.start(doc)
    sync()
    return current()


def edit_step(step):
    """Edit Feature on a finished form (timeline_ui, the browser)."""
    if _in_vr() or not commands.finish_open_dialog():
        return
    form_draft.open_step(step)
    sync()


@busy.says(tr("Finishing the form"))
def finish_form():
    session = current()
    if session is None or not commands.finish_open_dialog():
        return False
    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
    try:
        made = form_draft.finish(session.draft)
    finally:
        QtWidgets.QApplication.restoreOverrideCursor()
    sync()
    # (no solid came of it: said here too, not by the timeline's yellow step alone)
    trouble = next((text for text in map(form.problem, made) if text), "") or _open_words(made)
    if trouble:
        commands.tell(trouble)
    return True


def _open_words(made):
    """What to say of finished bodies with a hole or an open rim ('': all are closed)."""
    from . import bodies

    names = [bodies.body_of(step).Label for step in made if not form.cage_of(step).is_closed()]
    if not names:
        return ""
    return trn(
        "{bodies} is open, so it is a surface body, not a solid. To close: double-click the Form step, "
        "then Fill Hole, or Thicken for a sheet.",
        "{bodies} are open, so they are surface bodies, not solids. To close: double-click the Form step, "
        "then Fill Hole, or Thicken for a sheet.",
        len(names),
        bodies=", ".join(names),
    )


def cancel_form():
    session = current()
    if session is None:
        return
    if session.panel is not None:
        session.panel.reject()
    form_draft.cancel(session.draft)
    sync()


# What the FORM workspace refuses: the design's own tools (their tabs are not there either). What
# the FORM tab has too (Create Sketch, planes, Measure...) stays.
_REFUSED = {"names": None}


def refuses(name):
    """True (and it says why) when command `name` cannot run while a form is open."""
    if not is_open():
        return False
    from . import ribbon_config as cfg

    if _REFUSED["names"] is None:
        tabs = {t["id"]: t for t in cfg.TABS}

        def names(tab):
            for grp in tabs[tab]["groups"]:
                for entry in cfg.iter_items(grp["items"]):
                    yield from cfg.command_names(entry["command"])

        away = {n for tab in ("solid", "surface", "mesh", "sheet_metal", "plastic") for n in names(tab)}
        general = {n for e in cfg.iter_items(cfg.QUICK_ACCESS + cfg.NAV_BAR)
                   for n in cfg.command_names(e["command"])}  # fmt: skip
        _REFUSED["names"] = away - set(names("form")) - general
    if name not in _REFUSED["names"]:
        return False
    commands.tell(tr("A form is open: Finish Form first, then the design's own tools work again."))
    return True


def holds_design():
    """True (and it says why) while a form is open: the other workspaces and drawings need its body."""
    if not is_open():
        return False
    commands.tell(tr("A form is open: Finish Form first, then you can change to another workspace."))
    return True


# ---------------------------------------------------------------- the dialog of a tool
class ToolPanel(taskui.Panel):
    """What a form_tools entry looks like: a selection box for each need, a row for each option,
    the result shown as it is set up."""

    def __init__(self, session, key):
        self.session, self.key, self.tool = session, key, ft.TOOLS[key]
        self.title, self.icon = self.tool.title, icon_of(key)
        commands.hush()  # (an older hint would hang over the dialog)
        super().__init__(session.doc, self.tool.title)
        self.boxes = {n.name: nothing() for n in self.tool.needs}
        self.fields, self.rows = {}, {}
        self.touched, self.result, self.active = set(), None, None
        self.handles, self.arrows, self._still, self._long = None, {}, None, {}
        self.value_boxes = taskui.ValueBoxes(self)
        self._take_first_picks()
        for need in self.tool.needs:
            field = hole_common.SelectionField(self, need.name, need.prompt)
            field.button.setObjectName("Fission180Form_" + need.name.replace(" ", "_"))
            self.fields[need.name] = field
            field.label = QtWidgets.QLabel(need.label)
            self.layout.addRow(field.label, field.widget)
        self.values = self.tool.defaults()
        self._begin()
        for option in self.tool.options:
            self.rows[option.name] = self._row(option)
        self.finish_layout()
        session.panel = self
        self.outside = None
        if any(k not in ft.OWN_KINDS for n in self.tool.needs for k in n.kinds):
            from . import form_outside

            self.outside = form_outside.Picker(self)
        self.activate((self.tool.waiting(self.boxes) or self.tool.needs[0]).name if self.tool.needs else None)
        self._show_rows()
        self._recompute()
        if self.tool.handles is not None:
            self.handles = self.tool.handles(self)
            self._recompute()

    # -- its rows ------------------------------------------------------------------------------
    def _row(self, option):
        name, value = option.name, self.values[option.name]
        if option.kind == "number":
            field = taskui.DistanceField(value, option.unit, lambda _v: self.changed(name))
            widget, read, write = field.widget, field.value, field.set_value
        elif option.kind == "count":
            widget = WholeBox()
            widget.setRange(int(option.low or 0), int(option.high or 1000))
            widget.setValue(int(value))
            widget.valueChanged.connect(lambda *_: self.changed(name))
            read, write = widget.value, widget.setValue
        elif option.kind == "choice":
            widget = QtWidgets.QComboBox()
            widget.addItems(option.choices)
            widget.setCurrentText(value)
            widget.currentIndexChanged.connect(lambda *_: self.changed(name))
            read, write = widget.currentText, widget.setCurrentText
        else:
            widget = QtWidgets.QCheckBox(option.label)
            widget.setChecked(bool(value))
            widget.toggled.connect(lambda *_: self.changed(name))
            read, write = widget.isChecked, widget.setChecked
        widget.setObjectName("Fission180Form_" + name)
        if option.tip:
            widget.setToolTip(option.tip)
        label = None if option.kind == "check" else QtWidgets.QLabel(option.label)
        if label is None:
            self.layout.addRow(widget)
        else:
            self.layout.addRow(label, widget)
        return option, widget, label, read, write

    def _show_rows(self):
        for option, widget, label, _read, _write in self.rows.values():
            on = option.is_shown(self.values)
            widget.setVisible(on)
            if label is not None:
                label.setVisible(on)
        for need in self.tool.needs:
            if need.shown is None:
                continue
            field, on = self.fields[need.name], need.is_shown(self.values)
            if on == field.widget.isVisibleTo(self.form):
                continue
            field.widget.setVisible(on)
            field.label.setVisible(on)
            if on and not need_filled(self.boxes[need.name]) and self.tool.waiting(self.boxes) is None:
                self.activate(need.name)  # (what was just asked for is what the next click picks)
            elif not on and self.active == need.name:
                self.activate(self.tool.needs[0].name)

    def changed(self, name):
        """The person changed a value."""
        if self._closed or getattr(self, "_writing", False):
            return
        self.touched.add(name)
        self.values[name] = self.rows[name][3]()
        self._show_rows()
        self.schedule(settle=True) if self.tool.slow else self.schedule()

    def set_value(self, name, value):
        """A handle sets a value: its row shows it, the preview follows."""
        self._write(name, value)
        self.touched.add(name)
        self.schedule()

    def _write(self, name, value):
        self.values[name] = value
        if name in self.rows:
            self._writing = True
            try:
                self.rows[name][4](value)
            finally:
                self._writing = False

    def _begin(self):
        if self.tool.begin is None or self.tool.waiting(self.boxes) is not None:
            return
        try:
            found = self.tool.begin(self.session.cage, ft.together(self.boxes), self.session.context())
            for name, value in (found or {}).items():
                if name not in self.touched:
                    self._write(name, value)
        except fc.FormError:
            pass

    # -- its picks ---------------------------------------------------------------------------------
    def _take_first_picks(self):
        left = self.session.picks
        for need in self.tool.needs:
            for kind in need.kinds:
                some = left.get(kind, [])
                room = len(some) if need.most is None else need.most
                self.boxes[need.name][kind] = list(some[:room])
                left = dict(left, **{kind: some[room:]})

    def handles_clicks(self):
        """A tool's own handles take the clicks (a shape being placed, corners)."""
        return type(self.handles).clicked is not Handles.clicked if self.handles is not None else False

    def _say(self, text):
        """The line under the rows: a warning in red, what to do next in the plain colour."""
        from . import theme

        self.message.setStyleSheet("color: #ff8a80;" if text.startswith("⚠") else "color: %s;" % theme.TEXT_DIM)
        self.message.setText(text)
        wide = self.message.width()  # (else a longer sentence than the last one is cut off)
        self.message.setMinimumHeight(self.message.heightForWidth(wide) if text and wide > 50 else 0)

    def need(self):
        return next((n for n in self.tool.needs if n.name == self.active), None)

    def kinds(self):
        need = self.need()
        return need.kinds if need is not None else ()

    def picks(self):
        return ft.together(self.boxes)

    def activate(self, name):
        self.active = name
        for key, field in self.fields.items():
            field.set_active(key == name)
        if self.outside is not None:
            self.outside.offer()
        self._show_picks()

    def clear_field(self, name):
        self.boxes[name] = nothing()
        self.activate(name)
        if self.outside is not None:
            self.outside.show()
        self.schedule()

    def picked(self, found, add, whole=False):
        need = self.need()
        if need is None:
            return
        found = {k: v for k, v in found.items() if k in need.kinds and v}
        if not found:
            return  # (a click beside the body keeps the picks: Fusion)
        # Fusion: inside a command a plain click adds; clicked again it goes
        now = merged(self.boxes[need.name], found, "toggle" if add == "set" and not whole else add)
        for kind in need.kinds:
            if need.most is not None:
                now[kind] = now[kind][-need.most:]
        self.boxes[need.name] = now
        self._begin()
        if need.most is not None and sum(len(now[k]) for k in need.kinds) >= need.most:
            waiting = self.tool.waiting(self.boxes)
            if waiting is not None:
                self.activate(waiting.name)
        self._show_picks()
        self.schedule()

    def _show_picks(self):
        for need in self.tool.needs:
            parts = []
            for kind in need.kinds:
                some = self.boxes[need.name][kind]
                if some:
                    outside = kind not in ft.OWN_KINDS and len(some) == 1
                    parts.append(some[0].label if outside else ft.counted(kind, len(some)))
            self.fields[need.name].set_text(tjoin(", ", parts))
        self.session.base.pick(self.picks())
        self.session.redraw()

    # -- the result ----------------------------------------------------------------------------------
    def _recompute(self):
        """The preview (instead of a recompute of the design: nothing there changes)."""
        if self._closed:
            return
        self.result = None
        self._cover(())
        waiting = self.tool.waiting(self.boxes)
        if waiting is not None:
            # (a box that takes several keeps the clicks: the second side of a Bridge went into the first)
            other = waiting.name != self.active and any(self.picks().values())
            self._say(tr("Next: click the box {name}, then pick for it.", name=waiting.label) if other else "")
            self.session.show()
            self._place_arrows()
            return
        context, window = self.session.context(), self._bar()
        context.tick = window
        try:
            cage, after = self.tool(self.session.cage, self.boxes, self.values, context)
            wrong = cage.problems()
            if wrong:
                raise fc.FormError(wrong[0])
        except fc.FormError as exc:
            self._say("⚠ %s" % str(exc))
            self.session.show()
        except Exception as exc:
            from .mesh_boolean_core import Cancelled

            if isinstance(exc, Cancelled):
                self._say(tr("⚠ Stopped. Change a value to begin again."))
            else:
                warn("Form, %s: %s" % (self.title, exc))
                self._say(tr("⚠ {title} did not work here ({error}).", title=self.title, error=str(exc)))
            self.session.show()
        else:
            self.result = (cage, after)
            self._say(after.get("note", ""))
            self.session.show(self.session.visit.with_cage(cage), after)
            if after.get("paint"):
                self._paint(*after["paint"])
            self._cover(after.get("covers", ()))
        finally:
            if window is not None:
                window.close()
        self._place_arrows()
        if self.handles is not None:
            self.handles.update()

    def _cover(self, names):
        """These bodies are not drawn (nothing in the design changes): the clay lies in their very place."""
        for node, child in getattr(self, "_covered", ()):
            try:
                node.whichChild.setValue(child)
            except Exception as exc:
                log("Form: a body stays out of sight: %s" % exc)
        self._covered = []
        for name in names:
            obj = self.doc.getObject(name)
            node = getattr(getattr(obj, "ViewObject", None), "SwitchNode", None)
            if node is not None and node.whichChild.getValue() != -1:
                self._covered.append((node, node.whichChild.getValue()))
                node.whichChild.setValue(-1)

    def _paint(self, colours_of, faces):
        """The preview in the tool's own colours (Wrap Mesh: how far it is from the mesh)."""
        look = self.session.view.look
        if look is None or look.fine is None:
            return
        rows = np.tile(np.array(form_analysis.GREY), (len(look.fine.points), 1))
        mine = np.unique(look.fine.quads[np.isin(look.fine.source, faces)])
        rows[mine] = colours_of(look.fine.points[mine])
        self.session.view.pick({})  # (what is picked would lie over the colours)
        self.session.view.colour_by(rows)
        self.session.redraw()

    def _bar(self):
        """How far a slow tool is (Tool.slow): a small window with Cancel after a second, or None."""
        if not self.tool.slow:
            return None
        from .mesh_progress import _Run

        bar = _Run()
        bar.title = self.tool.slow
        return bar

    # -- its arrows (Option.handle) -------------------------------------------------------------------
    def _place_arrows(self):
        for option in self.tool.options:
            handle = option.handle
            if handle is None:
                continue
            at, arrow = None, self.arrows.get(option.name)
            if arrow is not None and arrow.dragging():
                continue  # (it stays where the hand has it)
            if self.tool.waiting(self.boxes) is None and option.is_shown(self.values):
                try:
                    at = self._arrow_at(handle)
                except Exception as exc:
                    log("Form, %s: no arrow (%s)" % (self.title, exc))
            if at is None:
                if arrow is not None:
                    arrow.remove()
                    del self.arrows[option.name]
                continue
            stand = self.session.placement
            origin = stand.multVec(App.Vector(*map(float, at[0])))
            way = stand.Rotation.multVec(App.Vector(*map(float, at[1])))
            self._long[option.name] = long = float(at[2]) if len(at) > 2 else 1.0
            if arrow is None:
                self.arrows[option.name] = self._arrow(option, origin, way)
            else:
                arrow.set_line(origin, way)
                if abs(arrow.value() - self.values[option.name] * long) > 1e-9 * long:
                    arrow.set_value(self.values[option.name] * long)

    def _arrow_at(self, handle):
        picks = self.picks()
        if callable(handle):
            return handle(self.session.cage, picks, self.values, self.session.context())
        from . import form_edit

        if self._still is None:  # (the picture may show the preview: the arrow starts from before it)
            self._still = form_look.Look(self.session.cage, self.session.view.mode, quick=True)
        look = self._still
        frame = form_edit.frame(self.session.cage, picks, form_edit.SELECTION, look.points[look.verts])
        return None if frame is None else (frame.centre, frame.axes[2])

    def _arrow(self, option, origin, way):
        from . import handles3d

        name, view = option.name, self.session.view3d

        def dragged(value):
            low, high, value = option.low, option.high, value / self._long[name]
            value = max(value, low) if low is not None else value
            self.set_value(name, round(min(value, high) if high is not None else value, 3))

        def typed(text):
            field = self.rows[name][3].__self__
            try:
                field.take(field.parse(text.strip().lstrip("=")))
                return True
            except ValueError as exc:
                self._say("⚠ %s" % str(exc))
                return False

        arrow = handles3d.LinearHandle(origin, way, self.values[name] * self._long[name],
                                       taskui.handle_size_at(view, origin), on_drag=dragged, view=view)  # fmt: skip
        self.value_boxes.attach(arrow, name, lambda: self.rows[name][1].text(), typed)
        return arrow

    def undo_inside(self):
        act = getattr(self.handles, "undo_inside", None)
        return act is not None and act()

    def on_handle(self, pixel):
        return any(arrow.hit(pixel) for arrow in self.arrows.values())

    def accept(self):
        self._timer.stop()
        self._recompute()
        if self.result is None:
            need = self.tool.waiting(self.boxes)
            if need is not None:
                self.activate(need.name)  # (the next click fills the box the words are about)
                self._say(tr("⚠ {do} first.", do=need.prompt))
            return False
        cage, after = self.result
        if self.outside is not None:  # (a body made only to show the origin's planes on)
            self.outside.release()
        self._cover(())
        if self.tool.changes and cage is not self.session.cage:
            self.session.keep(cage, after)
            for name in after.get("covers", ()):  # (in the same undo step)
                obj = self.doc.getObject(name)
                if obj is not None:
                    bodies.set_shown(obj, False)
        return super().accept()

    def cleanup(self):
        super().cleanup()
        self._cover(())
        for part in (self.handles, self.outside):
            if part is not None:
                part.remove()
        self.handles = self.outside = None
        for arrow in self.arrows.values():
            arrow.remove()
        self.arrows = {}
        self.value_boxes.discard()
        if self.session.panel is self:
            self.session.panel = None
            if self.session.view is not None and form_draft.of(self.doc) is not None:
                self.session.show()

    def gone(self):
        """The form was closed under the dialog."""
        self._timer.stop()
        self.cleanup()
        self._close()


class Handles:
    """Base of a tool's own handles (form_tools.Tool.handles). panel: the dialog: panel.values,
    panel.set_value(name, value), panel.boxes, panel.session (cage, placement, view3d).
    update() after every preview, clicked / moved with the mouse over the 3D view (a ray in the form's
    coordinates; True: the click is used up), remove() at the end."""

    def __init__(self, panel):
        self.panel = panel

    def update(self):
        pass

    def clicked(self, origin, way):
        return False

    def moved(self, origin, way):
        return False

    def remove(self):
        pass


# ---------------------------------------------------------------- the commands
def icon_of(key):
    return "form_" + "".join("_" + c.lower() if c.isupper() else c for c in key).strip("_")


def start_tool(key):
    """Open a tool's dialog. Returns it, or None."""
    session = current()
    if session is None:
        commands.tell(tr("Create Form first (SOLID > CREATE > Create Form)."))
        return None
    if key not in ft.TOOLS:
        commands.tell(tr("{command} is not in Fission 180 yet.", command=ft.TITLES.get(key, key)))
        return None
    if not commands.finish_open_dialog():
        return None
    tool = ft.TOOLS[key]
    if tool.needs_cage and not session.cage.faces:
        commands.tell(tr("The form is empty: make a body first (CREATE > Box, Cylinder...)."))
        return None
    panel = ToolPanel(session, key)
    Gui.Control.showDialog(panel)
    return panel


def _command(name, text, tip, run, active):
    class Command:
        def GetResources(self):
            from . import ui_icon_path

            return {"MenuText": text, "ToolTip": tip, "Pixmap": ui_icon_path(icon_of(name))}

        def IsActive(self):
            try:
                return bool(active())
            except Exception:
                return False

        def Activated(self):
            try:
                run()
            except fc.FormError as exc:
                commands.tell(str(exc))
            except Exception as exc:
                warn("%s: %s" % (text, exc))

    Command.__name__ = "Form" + name
    return Command


def _tool(key):
    tip = next(e[3] for e in ft.ENTRIES if e[0] == key)
    return _command(key, ft.TITLES[key], tip, lambda: start_tool(key),
                    lambda: is_open() and key in ft.TOOLS)  # fmt: skip


def _edit_form():
    from . import form_edit_ui

    form_edit_ui.start(current())


def _analysis():
    from . import form_analysis_ui

    form_analysis_ui.start(current())


def _sculpt():
    from . import form_brush_ui

    form_brush_ui.start(current())


COMMANDS = {
    "Fission180_CreateForm": _command(
        "Create", tr("Create Form"), tr("Push and pull a body like clay: the FORM workspace"),
        create_form, lambda: not problem() and (App.ActiveDocument is None or not is_open())),
    "Fission180_FormBox": _tool("Box"),
    "Fission180_FormPlane": _tool("Plane"),
    "Fission180_FormCylinder": _tool("Cylinder"),
    "Fission180_FormSphere": _tool("Sphere"),
    "Fission180_FormTorus": _tool("Torus"),
    "Fission180_FormQuadball": _tool("Quadball"),
    "Fission180_FormPipe": _tool("Pipe"),
    "Fission180_FormFace": _tool("Face"),
    "Fission180_FormExtrude": _tool("Extrude"),
    "Fission180_FormRevolve": _tool("Revolve"),
    "Fission180_FormSweep": _tool("Sweep"),
    "Fission180_FormLoft": _tool("Loft"),
    "Fission180_FormWrapMesh": _tool("WrapMesh"),
    "Fission180_FormEditForm": _command(
        "EditForm", tr("Edit Form"), tr("Push, pull, turn and scale faces, edges and points"),
        _edit_form, is_open),
    "Fission180_FormSculpt": _command(
        "Sculpt", tr("Sculpt"), tr("Brushes for the clay: grab, inflate, smooth, flatten, pinch"),
        _sculpt, is_open),
    "Fission180_FormInsertEdge": _tool("InsertEdge"),
    "Fission180_FormSubdivide": _tool("Subdivide"),
    "Fission180_FormInsertPoint": _tool("InsertPoint"),
    "Fission180_FormMergeEdge": _tool("MergeEdge"),
    "Fission180_FormBridge": _tool("Bridge"),
    "Fission180_FormFillHole": _tool("FillHole"),
    "Fission180_FormEraseFill": _tool("EraseFill"),
    "Fission180_FormWeldVertices": _tool("WeldVertices"),
    "Fission180_FormUnweldEdges": _tool("UnweldEdges"),
    "Fission180_FormCrease": _tool("Crease"),
    "Fission180_FormUnCrease": _tool("UnCrease"),
    "Fission180_FormBevelEdge": _tool("BevelEdge"),
    "Fission180_FormSlideEdge": _tool("SlideEdge"),
    "Fission180_FormSmooth": _tool("Smooth"),
    "Fission180_FormCylindrify": _tool("Cylindrify"),
    "Fission180_FormPull": _tool("Pull"),
    "Fission180_FormFlatten": _tool("Flatten"),
    "Fission180_FormStraighten": _tool("Straighten"),
    "Fission180_FormMatch": _tool("Match"),
    "Fission180_FormInterpolate": _tool("Interpolate"),
    "Fission180_FormThicken": _tool("Thicken"),
    "Fission180_FormFreeze": _tool("Freeze"),
    "Fission180_FormUnFreeze": _tool("UnFreeze"),
    "Fission180_FormDelete": _tool("Delete"),
    "Fission180_FormMirrorInternal": _tool("MirrorInternal"),
    "Fission180_FormCircularInternal": _tool("CircularInternal"),
    "Fission180_FormMirrorDuplicate": _tool("MirrorDuplicate"),
    "Fission180_FormCircularDuplicate": _tool("CircularDuplicate"),
    "Fission180_FormClearSymmetry": _tool("ClearSymmetry"),
    "Fission180_FormIsolateSymmetry": _tool("IsolateSymmetry"),
    "Fission180_FormDisplayBox": _command(
        "DisplayBox", tr("Box", about="how a form is drawn"), tr("The cage itself (Alt+1)"),
        lambda: current().set_mode(form_look.BOX), is_open),
    "Fission180_FormDisplayFrame": _command(
        "DisplayFrame", tr("Control Frame"), tr("The smooth body with the cage round it (Alt+2)"),
        lambda: current().set_mode(form_look.FRAME), is_open),
    "Fission180_FormDisplaySmooth": _command(
        "DisplaySmooth", tr("Smooth", about="how a form is drawn"), tr("The smooth body (Alt+3)"),
        lambda: current().set_mode(form_look.SMOOTH), is_open),
    "Fission180_FormAnalysis": _command(
        "Analysis", tr("Clay Analysis"), tr("Colours for thin walls, tight bends or the distance from a mesh, while you shape"),
        _analysis, is_open),
    "Fission180_FormRepairBody": _tool("RepairBody"),
    "Fission180_FormMakeUniform": _tool("MakeUniform"),
    "Fission180_FormConvert": _tool("Convert"),
    "Fission180_FormBetterPerformance": _command(
        "BetterPerformance", tr("Enable Better Performance"), tr("Quicker, less exact drawing (on / off)"),
        lambda: current().set_quick(not current().view.quick), is_open),
    "Fission180_FormFinish": _command(
        "Finish", tr("Finish Form"), tr("The clay becomes ordinary bodies, one step in the timeline"),
        finish_form, is_open),
    "Fission180_FormCancel": _command(
        "Cancel", tr("Cancel Form"), tr("The design as it was before this form was opened"),
        cancel_form, is_open),
}  # fmt: skip
EDITORS = {"Fission180::Form": edit_step}


def open_marking_menu(global_pos):
    """The right-click ring of the FORM workspace (marking_menu)."""
    from . import marking_menu, recent, ribbon_config as cfg

    ring, listing, last = cfg.MARKING_MENU, cfg.MARKING_LIST, recent.last

    def form_last():
        found = last()
        return found if found and str(found[0]).startswith("Fission180_Form") else None

    cfg.MARKING_MENU, cfg.MARKING_LIST = cfg.FORM_MARKING_MENU, cfg.FORM_MARKING_LIST
    recent.last = form_last
    try:
        return marking_menu.open_at(global_pos)
    finally:
        cfg.MARKING_MENU, cfg.MARKING_LIST, recent.last = ring, listing, last


def shows(mode):
    """For the ribbon's ticks: whether this display mode is on."""
    session = current()
    return session is not None and session.view.mode == mode


def shows_box():
    return shows(form_look.BOX)


def shows_frame():
    return shows(form_look.FRAME)


def shows_smooth():
    return shows(form_look.SMOOTH)


def is_quick():
    session = current()
    return session is not None and session.view.quick


def theme_changed():
    for session in SESSIONS.values():
        session.view.colours()


try:
    _WATCH["observer"] = _Observer()
    App.addDocumentObserver(_WATCH["observer"])
except Exception as _exc:  # never let an import fail the commands
    warn("Form workspace: no watch on the designs: %s" % _exc)
