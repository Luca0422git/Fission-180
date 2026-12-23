# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Electronics workspace: the window's side (docs/fission180/parity/electronics.md; the document side is
electronics.py).

Chosen in the workspace menu, or by New Electronics Design. The Schematic, the 2D PCB and the Library are tabs of their
own beside the design's 3D view; the 3D view shows the board as a component (electronics_board3d). The ribbon shows the
tab of the window in front, also when an editor's tab is clicked from Design:

    the Schematic in front   elec_schematic     no timeline, none of the design's keys: the editor's own (KEYS below)
    the 2D PCB in front      elec_pcb           the same
    the Library in front     elec_library       the same
    the 3D view in front     elec_pcb3d         while the design is in the workspace; the design's timeline and keys

For the editors (electronics_sch_ui, electronics_pcb_ui, electronics_library_ui):

    open_editor(obj) of theirs is what Schematic / 2D PCB / Library call. In it:
        tab = electronics_ui.open_tab(obj, "elec_schematic", lambda: MyEditor(obj))
    makes the tab (or brings the one there is to the front, without calling the function), names it, closes it with the
    design, and runs the ribbon's commands on their keys while it is in front (a key the editor itself accepts in its
    keyPressEvent / ShortcutOverride, a tool's or a value box's, comes first). `tab.editor` is what the function made; it may have
    closing() (called once, before it goes) and in_front(bool).
    electronics_ui.editor("elec_pcb")            the editor in front when it is of that kind, else None
    electronics_ui.active_design()               the electronics design meant: of the tab in front, else the one used
                                                 last in the design in front, else its first one; None
Greying: class Command here: `needs` = "elec_pcb" (only with that editor in front), why() = a sentence or "".
"""

import importlib
import os

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, electronics, log, ui_icon, ui_icon_path, warn
from .compat import QtCore, QtGui, QtWidgets

NAME = "electronics"
THREE_D = "elec_pcb3d"
# the editors: the ribbon tab -> (its module, what its tab is called after the design's name, icon, what a person calls it)
EDITORS = {
    "elec_schematic": ("electronics_sch_ui", "Schematic", "elec_schematic", "The schematic editor"),
    "elec_pcb": ("electronics_pcb_ui", "PCB", "elec_pcb", "The board editor"),
    "elec_library": ("electronics_library_ui", "Library", "elec_library", "The library editor"),
}
TICK_MS = 500
STATE = {
    "on": False,  # the workspace shows
    "kind": None,  # the ribbon tab it shows
    "docs": {},  # document name -> its 3D view is in the Electronics workspace
    "used": {},  # document name -> the electronics design used last
    "connected": False,
    "watch": None,
    "timer": None,
}


def _doc():
    return App.ActiveDocument


def _later(call, ms=0):
    def run():
        try:
            call()
        except Exception as exc:
            warn("electronics: %s" % exc)

    QtCore.QTimer.singleShot(ms, run)


def _area():
    try:
        return Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    except Exception:
        return None


# -- the editors' tabs ----------------------------------------------------------------------------------
def _key_text(event):
    """The key of an event as the ribbon writes it ("Ctrl+D"), "" for a bare Shift or Ctrl."""
    key = event.key()
    if key in (QtCore.Qt.Key_Shift, QtCore.Qt.Key_Control, QtCore.Qt.Key_Alt, QtCore.Qt.Key_Meta, 0, -1):
        return ""
    held = event.modifiers()
    parts = [
        name
        for flag, name in (
            (QtCore.Qt.ControlModifier, "Ctrl"),
            (QtCore.Qt.AltModifier, "Alt"),
            (QtCore.Qt.ShiftModifier, "Shift"),
        )
        if bool(held & flag)
    ]
    name = QtGui.QKeySequence(int(key)).toString(QtGui.QKeySequence.PortableText)
    if name == "Backspace":
        name = "Del"
    return "+".join(parts + [name]) if name else ""


def keys_of(kind):
    """{key: (command name, label)} of an editor's ribbon tab: what its keys run while it is in front."""
    from . import ribbon_config as cfg

    found = {}
    for tab in cfg.TABS:
        if tab["id"] != kind:
            continue
        for grp in tab["groups"]:
            for entry in cfg.iter_items(grp["items"]):
                if entry.get("key") and entry.get("command"):
                    found.setdefault(entry["key"].upper(), (entry["command"], entry["label"]))
    return found


class EditorTab(QtWidgets.QWidget):
    """What stands in an editor's MDI window: the editor, with the keys of its ribbon tab."""

    def __init__(self, obj, kind, make):
        super().__init__()
        self.kind, self.doc_name, self.object_name = kind, obj.Document.Name, obj.Name
        self.setObjectName("Fission180Electronics_" + kind)
        self.setProperty("fission180Electronics", kind)
        self.setFocusPolicy(QtCore.Qt.ClickFocus)
        self.closed = False
        self.editor = make()
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.editor)
        self.setFocusProxy(self.editor)

    @property
    def design(self):
        """The electronics design's object, None once it is gone."""
        doc = App.listDocuments().get(self.doc_name)
        obj = doc.getObject(self.object_name) if doc is not None else None
        return obj if obj is not None and electronics.is_design(obj) else None

    def event(self, event):
        try:
            kind = event.type()
            if kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress):
                found = keys_of(self.kind).get(_key_text(event).upper())
                if found is not None:
                    event.accept()
                    if kind == QtCore.QEvent.KeyPress and not event.isAutoRepeat():
                        _run(found)
                    return True
        except Exception as exc:
            warn("electronics key: %s" % exc)
        return super().event(event)

    def tell_closing(self):
        """The editor lets go of everything, once."""
        if self.closed:
            return
        self.closed = True
        call = getattr(self.editor, "closing", None)
        if callable(call):
            try:
                call()
            except Exception as exc:
                warn("electronics editor: %s" % exc)

    def closeEvent(self, event):
        self.tell_closing()
        event.accept()
        _later(sync)


def _run(found):
    from . import ribbon_ui

    command, label = found
    resolved = ribbon_ui.resolve(command, set(Gui.listCommands()))
    if resolved and ribbon_ui.is_active(resolved):
        ribbon_ui.run(resolved, label)


def _tab_of(sub):
    """The EditorTab in an MDI window, or None."""
    try:
        widget = sub.widget() if sub is not None else None
        return widget if isinstance(widget, EditorTab) else None
    except RuntimeError:
        return None


def tabs(doc=None):
    """The editors' tabs that are open (of one design): [(MDI window, EditorTab)]."""
    area = _area()
    found = []
    for sub in area.subWindowList() if area is not None else []:
        tab = _tab_of(sub)
        if tab is not None and not tab.closed and (doc is None or tab.doc_name == doc.Name):
            found.append((sub, tab))
    return found


def open_tab(obj, kind, make):
    """The tab of the editor `kind` for the electronics design `obj` comes to the front; the first time make() gives its
    widget. Returns the EditorTab, or None."""
    area = _area()
    if area is None:
        return None
    _connect()
    STATE["used"][obj.Document.Name] = obj.Name
    for sub, tab in tabs(obj.Document):
        if tab.kind == kind and tab.object_name == obj.Name:
            break
    else:
        tab = EditorTab(obj, kind, make)
        sub = area.addSubWindow(tab)
        sub.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        sub.setWindowIcon(ui_icon(EDITORS[kind][2]))
        _name(sub, tab)
        sub.showMaximized()
        log("electronics: %s opened" % sub.windowTitle())
    area.setActiveSubWindow(sub)
    tab.editor.setFocus()
    sync()
    return tab


def _name(sub, tab):
    """ "<name> Schematic": the electronics design's name, which can change."""
    obj = tab.design
    if obj is not None:
        title = "%s %s" % (obj.Label, EDITORS[tab.kind][1])
        if sub.windowTitle() != title:
            sub.setWindowTitle(title)


def front():
    """The EditorTab of the window in front, or None."""
    area = _area()
    return _tab_of(area.activeSubWindow()) if area is not None else None


def editor_in_front(kind=None):
    """Without `kind`: which editor is in front ("elec_schematic", "elec_pcb", "elec_library") or None. With it: True when
    it is that one."""
    tab = front()
    shown = tab.kind if tab is not None and not tab.closed else None
    return shown if kind is None else shown == kind


def editor(kind=None):
    """The editor's own widget in front (of that kind), or None."""
    tab = front()
    if tab is None or tab.closed or kind is not None and tab.kind != kind:
        return None
    return tab.editor


def close_tabs(doc_name, object_name=None):
    """The tabs of a design (of one electronics design in it) go."""
    for sub, tab in tabs():
        if tab.doc_name == doc_name and object_name in (None, tab.object_name):
            try:
                tab.tell_closing()
                sub.hide()
                sub.close()
            except RuntimeError:
                pass  # (already gone)


def active_design(doc=None):
    """The electronics design a command is about, or None (see the module's text)."""
    tab = front() if doc is None else None
    if tab is not None and tab.design is not None:
        return tab.design
    doc = doc or _doc()
    if doc is None:
        return None
    found = electronics.designs(doc)
    last = STATE["used"].get(doc.Name)
    return next((one for one in found if one.Name == last), found[0] if found else None)


# -- which parts are there ------------------------------------------------------------------------------
_MODULES = {}


def _module(name, function):
    """The module when it is there and has the function, else None (looked for once)."""
    if name not in _MODULES:
        here = os.path.dirname(os.path.abspath(__file__))
        found = None
        if os.path.isfile(os.path.join(here, name + ".py")):
            try:
                found = importlib.import_module("." + name, __package__)
            except Exception as exc:
                warn("electronics: %s could not be loaded: %s" % (name, exc))
        _MODULES[name] = found
    found = _MODULES[name]
    return found if found is not None and callable(getattr(found, function, None)) else None


NO_DESIGN = "Needs an electronics design: click New Electronics Design first."


def _missing(kind):
    module, _title, _icon, words = EDITORS[kind]
    return "" if _module(module, "open_editor") else "%s is not in this copy of Fission 180." % words


def no_schematic():
    """Why the Schematic cannot open, "" when it can (search_core.NEVER_HERE)."""
    return _missing("elec_schematic")


def no_pcb():
    return _missing("elec_pcb")


def no_library():
    return _missing("elec_library")


def no_board3d():
    return "" if _module("electronics_board3d", "update") else "The 3D board is not in this copy of Fission 180."


def open_editor(kind, obj=None):
    """The editor of the electronics design `obj` (the active one) comes to the front. True when it did."""
    obj = obj or active_design()
    said = _missing(kind) or ("" if obj is not None or kind == "elec_library" else NO_DESIGN)
    if said:
        commands.tell(said)
        return False
    if not _finish_open():
        return False
    if obj is not None:
        STATE["used"][obj.Document.Name] = obj.Name
        STATE["docs"][obj.Document.Name] = True
    _module(EDITORS[kind][0], "open_editor").open_editor(obj)
    sync()
    return True


# -- entering and leaving -------------------------------------------------------------------------------
def active():
    """True while the workspace shows (one of its ribbon tabs)."""
    return bool(STATE["on"])


def three_d():
    """True while the workspace shows its 3D PCB: the design's own view, timeline and keys."""
    return STATE["on"] and STATE["kind"] == THREE_D


def in_workspace(doc=None):
    """The design is in the workspace: one of its editors is in front, or its 3D view was put in it."""
    doc = doc or _doc()
    if doc is None:
        return False
    tab = front()
    if tab is not None and not tab.closed and tab.doc_name == doc.Name:
        return True
    return bool(STATE["docs"].get(doc.Name))


def _finish_open():
    if not commands.finish_open_dialog():
        return False
    try:
        gdoc = Gui.ActiveDocument
        if gdoc is not None and gdoc.getInEdit() is not None:
            commands.leave_edit()
    except Exception as exc:
        warn("electronics workspace: %s" % exc)
    return True


def _show_3d(doc):
    """The design's own 3D view comes to the front, from an editor's or a drawing's tab."""
    from . import drawing_ui

    if front() is not None or drawing_ui.is_on():
        drawing_ui.show_design(doc)
        drawing_ui.sync_mode()


def enter_workspace():
    """The design in front goes to the Electronics workspace (the workspace menu): its Schematic opens; without an
    electronics design yet the 3D PCB tab shows, with New Electronics Design in it."""
    try:
        doc = _doc()
        if doc is None:
            commands.tell("Open a design first: the Electronics workspace works on a design.")
            return False
        if in_workspace(doc) and STATE["on"]:
            return True
        if not _finish_open():
            return False
        from . import workspace_switch

        if not workspace_switch.leave_others(NAME):  # one workspace at a time
            return False
        _connect()
        STATE["docs"][doc.Name] = True
        obj = active_design(doc)
        if obj is not None and not no_schematic():
            return open_editor("elec_schematic", obj)
        _show_3d(doc)
        sync()
        if obj is None:
            commands.tell(NO_DESIGN)
        return True
    except Exception as exc:
        warn("electronics workspace: %s" % exc)
        return False


def leave_workspace():
    """Back to the DESIGN workspace: the 3D view in front. The editors' tabs stay open."""
    try:
        doc = _doc()
        if doc is not None and not in_workspace(doc) and not STATE["on"]:
            return True
        if not _finish_open():
            return False
        if doc is not None:
            STATE["docs"][doc.Name] = False
            _show_3d(doc)
        sync()
        return True
    except Exception as exc:
        warn("electronics workspace: %s" % exc)
        return False


def show_board3d(obj=None):
    """The 3D view with the board made or brought up to date."""
    obj = obj or active_design()
    said = no_board3d() or ("" if obj is not None else NO_DESIGN)
    if said:
        commands.tell(said)
        return False
    doc = obj.Document
    STATE["docs"][doc.Name] = True
    _module("electronics_board3d", "update").update(obj)
    _show_3d(doc)
    sync()
    return True


def _apply(kind):
    """Show the ribbon tab `kind` (None: the workspace is off) for the window in front."""
    from . import navbar_ui, shell, workspace_switch

    was = STATE["kind"]
    STATE["on"], STATE["kind"] = kind is not None, kind
    ribbon = shell.ribbon()
    if ribbon is not None and hasattr(ribbon, "set_electronics_mode"):
        try:
            ribbon.set_electronics_mode(kind)
        except Exception as exc:
            warn("electronics ribbon: %s" % exc)
    flat = kind is not None and kind != THREE_D
    workspace_switch.hold_timeline(NAME, flat)
    workspace_switch.hold_design_keys(NAME, flat)
    navbar_ui.hold(NAME, flat)  # (orbit and look-at are not for a flat sheet)
    if kind is not None:
        _start_timer()
    elif STATE["timer"] is not None:
        STATE["timer"].stop()
    if was != kind:
        log("electronics workspace: %s" % (kind or "off"))


def sync():
    """Another window came to the front, a design closed, another workspace was entered: show what is in front."""
    try:
        from . import workspace_switch

        tab = front()
        if tab is not None and not tab.closed:
            doc = App.listDocuments().get(tab.doc_name)
            if doc is None:
                return
            if App.ActiveDocument is not doc:
                App.setActiveDocument(doc.Name)
                area = _area()  # (FreeCAD brings that design's 3D view to the front with it)
                mine = next((sub for sub, one in tabs(doc) if one is tab), None)
                if mine is not None and area.activeSubWindow() is not mine:
                    area.setActiveSubWindow(mine)
            STATE["used"][doc.Name] = tab.object_name
            if workspace_switch.other(NAME, doc) is not None:
                workspace_switch.leave_others(NAME)
            want = tab.kind
        else:
            doc = _doc()
            want = THREE_D if doc is not None and STATE["docs"].get(doc.Name) else None
            if want and workspace_switch.other(NAME, doc) is not None:
                STATE["docs"][doc.Name] = False  # one workspace at a time
                want = None
            if want:  # a drawing's tab or Home in front: the workspace waits behind it
                from . import drawing_ui, home_ui

                if drawing_ui.is_on() or home_ui.is_active():
                    want = None
        for _sub, one in tabs():
            call = getattr(one.editor, "in_front", None)
            if callable(call) and getattr(one, "_told", None) != (one is tab):
                one._told = one is tab
                call(one is tab)
        if want != STATE["kind"]:
            _apply(want)
    except Exception as exc:
        warn("electronics workspace: %s" % exc)


class _Watch:
    def slotDeletedDocument(self, doc):
        try:
            name = doc.Name
            STATE["docs"].pop(name, None)
            STATE["used"].pop(name, None)
            close_tabs(name)
            _later(sync, 50)
        except Exception as exc:
            warn("electronics workspace: %s" % exc)

    def slotActivateDocument(self, doc):
        _later(sync)

    def slotDeletedObject(self, obj):
        try:
            if electronics.is_design(obj):
                name, doc_name = obj.Name, obj.Document.Name
                _later(lambda: _gone(doc_name, name))
        except Exception as exc:
            warn("electronics workspace: %s" % exc)

    def slotChangedObject(self, obj, prop):
        try:
            if prop == "Label" and electronics.is_design(obj):
                _later(_rename)
        except Exception as exc:
            warn("electronics workspace: %s" % exc)


def _gone(doc_name, name):
    """An electronics design was deleted (or its making undone): its tabs go."""
    doc = App.listDocuments().get(doc_name)
    if doc is None or doc.getObject(name) is None:
        close_tabs(doc_name, name)
        sync()


def _rename():
    for sub, tab in tabs():
        _name(sub, tab)


def _window_changed(sub=None):
    if sub is not None:
        _later(sync)


def _connect():
    if STATE["connected"]:
        return
    area = _area()
    if area is not None:
        area.subWindowActivated.connect(_window_changed)
    STATE["watch"] = _Watch()
    App.addDocumentObserver(STATE["watch"])
    STATE["connected"] = True


def _start_timer():
    if STATE["timer"] is None:
        timer = QtCore.QTimer()
        timer.setInterval(TICK_MS)
        timer.timeout.connect(_tick)
        STATE["timer"] = timer
    if not STATE["timer"].isActive():
        STATE["timer"].start()


def _tick():
    """While the workspace shows: notice another workspace entered some other way."""
    try:
        if not STATE["on"]:
            STATE["timer"].stop()
            return
        sync()
        if STATE["on"] and STATE["kind"] != THREE_D:
            from . import workspace_switch

            workspace_switch.hold_timeline(NAME, True)
    except Exception as exc:
        warn("electronics workspace: %s" % exc)


# -- the commands ---------------------------------------------------------------------------------------
class Command:
    """The base of the workspace's commands. `needs`: the editor that must be in front ("" none, THREE_D the 3D view)."""

    label = ""
    tip = ""
    icon = "workspace_electronics"
    needs = ""

    def why(self):
        """Why it cannot run now, as a sentence; "" when it can."""
        return ""

    def GetResources(self):
        return {"MenuText": self.label, "ToolTip": self.tip, "Pixmap": ui_icon_path(self.icon)}

    def IsActive(self):
        try:
            if self.needs and STATE["kind"] != self.needs:
                return False
            return App.ActiveDocument is not None and not self.why()
        except Exception as exc:
            warn("%s: %s" % (self.label, exc))
            return False

    def Activated(self):
        try:
            said = self.why()
            if said:
                commands.tell(said)
                return
            self.run()
        except ValueError as exc:  # (ElectronicsError and the core's refusals: words for the person)
            commands.tell(str(exc))
        except Exception as exc:
            warn("%s failed: %s" % (self.label, exc))

    def run(self):
        pass


class WorkspaceCommand(Command):
    label = "Electronics Workspace"
    tip = "Switch to the Electronics workspace: schematic and circuit board"

    def run(self):
        enter_workspace()


def new_design(name=None):
    """New Electronics Design: in the design in front (a new design when there is none); its Schematic opens."""
    if not _finish_open():
        return None
    doc = _doc()
    if doc is None:
        from . import home_ui

        home_ui.new_design()
        doc = _doc()
        if doc is None:
            return None
    from . import workspace_switch

    if not workspace_switch.leave_others(NAME):
        return None
    _connect()
    if name is None:
        have = {one.Label for one in electronics.designs(doc)}
        name = next(n for n in ["Electronics"] + ["Electronics %d" % k for k in range(2, 999)] if n not in have)
    obj = electronics.create(doc, name)
    STATE["docs"][doc.Name], STATE["used"][doc.Name] = True, obj.Name
    if no_schematic():
        _show_3d(doc)
        sync()
        commands.tell("%s is in the browser. %s" % (name, no_schematic()))
    else:
        open_editor("elec_schematic", obj)
    return obj


class NewDesignCommand(Command):
    label = "New Electronics Design"
    tip = "A schematic and a circuit board, linked, in this design"
    icon = "elec_new"

    def IsActive(self):
        return True

    def run(self):
        new_design()


class SwitchSchematicCommand(Command):
    label = "Switch to Schematic Document"
    tip = "Show the schematic of this electronics design"
    icon = "elec_schematic"

    def why(self):
        return no_schematic() or ("" if active_design() is not None else NO_DESIGN)

    def run(self):
        open_editor("elec_schematic")


class SwitchPCBCommand(Command):
    label = "Switch to PCB Document"
    tip = "Show the circuit board of this electronics design"
    icon = "elec_pcb"

    def why(self):
        return no_pcb() or ("" if active_design() is not None else NO_DESIGN)

    def run(self):
        open_editor("elec_pcb")


class LibraryCommand(Command):
    label = "Open Library Manager"
    tip = "Symbols, footprints and parts, to look at and to edit"
    icon = "elec_library"

    def why(self):
        return no_library()

    def run(self):
        open_editor("elec_library")


class Board3DCommand(Command):
    label = "3D PCB"
    tip = "Show the board with its parts in the design's 3D view"
    icon = "elec_pcb3d"

    def why(self):
        return no_board3d() or ("" if active_design() is not None else NO_DESIGN)

    def run(self):
        show_board3d()


COMMANDS = {
    "Fission180_ElectronicsWorkspace": WorkspaceCommand,
    "Fission180_NewElectronicsDesign": NewDesignCommand,
    "Fission180_ElecSwitchSchematic": SwitchSchematicCommand,
    "Fission180_ElecSwitchPCB": SwitchPCBCommand,
    "Fission180_ElecLibrary": LibraryCommand,
    "Fission180_Elec3DPCB": Board3DCommand,
}
