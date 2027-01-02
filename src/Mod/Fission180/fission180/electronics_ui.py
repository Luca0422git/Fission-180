# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Electronics workspace: the window's side (docs/fission180/parity/electronics.md; the document side is
electronics.py).

Chosen in the workspace menu, or by New Electronics Design. The Schematic, the 2D PCB and the Library are tabs of their
own beside the design's 3D view; the 3D view shows the board as a component (electronics_board3d). The ribbon shows the
tab of the window in front, also when an editor's tab is clicked from Design:

    the Schematic in front   elec_schematic     no timeline, none of the design's keys: the editor's own (keys_of)
    the 2D PCB in front      elec_pcb           the same
    the Library in front     elec_library       the same
    the 3D view in front     elec_pcb3d         while the design is in the workspace; the design's timeline and keys

For the editors (electronics_sch_ui, electronics_pcb_ui, electronics_library_ui):

    open_editor(obj) of theirs is what Schematic / 2D PCB / Library call; it opens its tab with electronics_tabs.open_tab.
    The ribbon's commands run on their keys while the tab is in front; a key the page itself accepts (ShortcutOverride and
    keyPressEvent: a tool's, a value box's) comes first.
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
from .i18n import tjoin, tr

NAME = "electronics"
THREE_D = "elec_pcb3d"
# the editors: the ribbon tab -> (its module, what its tab is called after the design's name, icon, what is said when the module is not there)
EDITORS = {
    "elec_schematic": ("electronics_sch_ui", tr("Schematic"), "elec_schematic", tr("The schematic editor is not in this copy of Fission 180.")),
    "elec_pcb": ("electronics_pcb_ui", tr("PCB"), "elec_pcb", tr("The board editor is not in this copy of Fission 180.")),
    "elec_library": ("electronics_library_ui", tr("Library"), "elec_library", tr("The library editor is not in this copy of Fission 180.")),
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


class _Keys(QtCore.QObject):
    """On FreeCAD's view round an editor: a key nobody inside it wanted runs the command of the ribbon's tab."""

    def __init__(self, view, kind):
        super().__init__(view)
        self.kind = kind
        view.installEventFilter(self)

    def eventFilter(self, _view, event):
        try:
            what = event.type()
            if what in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress):
                found = keys_of(self.kind).get(_key_text(event).upper())
                if found is not None:
                    event.accept()
                    if what == QtCore.QEvent.KeyPress and not event.isAutoRepeat():
                        _run(found)
                    return True
        except Exception as exc:
            warn("electronics key: %s" % exc)
        return False


def _run(found):
    from . import ribbon_ui

    command, label = found
    resolved = ribbon_ui.resolve(command, set(Gui.listCommands()))
    if resolved and ribbon_ui.is_active(resolved):
        ribbon_ui.run(resolved, label)


def _kind_of(title):
    """The ribbon tab of an electronics_tabs kind ("Schematic", "PCB", "Library"...)."""
    return next((kind for kind, (_m, name, _i, _w) in EDITORS.items() if title.startswith(name)), None)


def open_tab(obj, kind, make):
    """electronics_tabs.open_tab with the workspace's names: `kind` "elec_schematic", "elec_pcb", "elec_library"."""
    from . import electronics_tabs

    return electronics_tabs.open_tab(obj, EDITORS[kind][1], make, ui_icon(EDITORS[kind][2]))


def front():
    """(electronics design, "elec_schematic" / "elec_pcb" / "elec_library", page) of the editor in front, or None."""
    from . import electronics_tabs

    found = electronics_tabs.in_front()
    if found is None or _kind_of(found[1]) is None:
        return None
    return found[0], _kind_of(found[1]), found[2]


def editor_in_front(kind=None):
    """Without `kind`: which editor is in front ("elec_schematic", "elec_pcb", "elec_library") or None. With it: True when
    it is that one."""
    now = front()
    shown = now[1] if now is not None else None
    return shown if kind is None else shown == kind


def editor(kind=None):
    """The editor's own page in front (of that kind), or None."""
    now = front()
    return None if now is None or kind is not None and now[1] != kind else now[2]


def active_design(doc=None):
    """The electronics design a command is about, or None (see the module's text)."""
    now = front() if doc is None else None
    if now is not None:
        return now[0]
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


NO_DESIGN = tr("Needs an electronics design: click New Electronics Design first.")


def _missing(kind):
    module, _title, _icon, why = EDITORS[kind]
    return "" if _module(module, "open_editor") else why


def no_schematic():
    """Why the Schematic cannot open, "" when it can (search_core.NEVER_HERE)."""
    return _missing("elec_schematic")


def no_pcb():
    return _missing("elec_pcb")


def no_library():
    return _missing("elec_library")


def no_board3d():
    return "" if _module("electronics_board3d", "update") else tr("The 3D board is not in this copy of Fission 180.")


def open_editor(kind, obj=None):
    """The editor of the electronics design `obj` (the active one) comes to the front. True when it did."""
    obj = obj or active_design()
    said = _missing(kind) or ("" if obj is not None or kind == "elec_library" else NO_DESIGN)
    if said:
        commands.tell(said)
        return False
    if not _finish_open():
        return False
    try:
        obj is not None and electronics.read(obj)
    except electronics.Unreadable as exc:
        commands.tell(str(exc))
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
    now = front()
    if now is not None and now[0].Document is doc:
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
            commands.tell(tr("Open a design first: the Electronics workspace works on a design."))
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


def flat_in_front():
    """True while a schematic, a board or the library is looked at: what is only for the 3D view can wait."""
    return STATE["kind"] not in (None, THREE_D)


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


def _repaint_board():
    """What the 3D board's print waited for while a flat editor was in front."""
    import sys

    board3d = sys.modules.get(__package__ + ".electronics_board3d")
    doc = _doc()
    if board3d is not None and doc is not None:
        board3d._late_paint(doc)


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
    if was not in (None, THREE_D) and not flat:
        _repaint_board()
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

        now = front()
        if now is not None:
            doc = now[0].Document
            STATE["used"][doc.Name] = now[0].Name
            if workspace_switch.other(NAME, doc) is not None:
                workspace_switch.leave_others(NAME)
            want = now[1]
            _give_keys(want)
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
        if want != STATE["kind"]:
            _apply(want)
    except Exception as exc:
        warn("electronics workspace: %s" % exc)


def _give_keys(kind):
    """The view of the editor in front runs its ribbon tab's keys (once for each view)."""
    area = _area()
    sub = area.activeSubWindow() if area is not None else None
    view = sub.widget() if sub is not None else None
    if view is not None and not view.property("fission180ElectronicsKeys"):
        view.setProperty("fission180ElectronicsKeys", True)
        _Keys(view, kind)


class _Watch:
    def slotDeletedDocument(self, doc):
        try:
            STATE["docs"].pop(doc.Name, None)
            STATE["used"].pop(doc.Name, None)
            _later(sync, 50)
        except Exception as exc:
            warn("electronics workspace: %s" % exc)

    def slotActivateDocument(self, doc):
        _later(sync)


def _window_changed(*_):
    _later(sync)


def _connect():
    if STATE["connected"]:
        return
    from . import electronics_tabs

    electronics_tabs.LISTENERS.append(_window_changed)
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
IN_FRONT = {
    "elec_schematic": tr("Works in the schematic: bring its tab to the front first."),
    "elec_pcb": tr("Works in the 2D PCB: bring its tab to the front first."),
    "elec_library": tr("Works in the library: bring its tab to the front first."),
    THREE_D: tr("Works in the 3D PCB: bring its tab to the front first."),
}


def waits_for(name):
    """Why the electronics command `name` is greyed, as a sentence; "" when it is not, or cannot say."""
    import sys

    for key, module in list(sys.modules.items()):
        if key.startswith(__package__ + ".electronics_") and key.endswith("_ui"):
            command = getattr(module, "COMMANDS", {}).get(name)
            if command is not None:
                if not issubclass(command, Command):
                    return "" if command.IsActive(command()) else NO_DESIGN
                command = command()
                return IN_FRONT[command.needs] if command.needs and STATE["kind"] != command.needs else command.why()
    return ""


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
            canvas = getattr(editor(), "canvas", None)
            if canvas is not None:
                canvas.make_way(getattr(self, "method", ""))
            self.run()
        except ValueError as exc:  # (ElectronicsError and the core's refusals: words for the person)
            commands.tell(str(exc))
        except Exception as exc:
            warn("%s failed: %s" % (self.label, exc))

    def run(self):
        pass


class WorkspaceCommand(Command):
    label = tr("Electronics Workspace")
    tip = tr("Switch to the Electronics workspace: schematic and circuit board")

    def run(self):
        enter_workspace()


def show_design(obj, kind="elec_schematic"):
    """The Electronics workspace with this design's editor in front (a file was opened or imported). True when it shows."""
    from . import workspace_switch

    if not _finish_open() or not workspace_switch.leave_others(NAME):
        return False
    _connect()
    STATE["docs"][obj.Document.Name], STATE["used"][obj.Document.Name] = True, obj.Name
    return open_editor(kind, obj)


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
        name = next(n for n in ["Electronics"] + ["Electronics %d" % k for k in range(2, 999)] if n not in have)  # no-tr (a name in the design)
    obj = electronics.create(doc, name)
    STATE["docs"][doc.Name], STATE["used"][doc.Name] = True, obj.Name
    if no_schematic():
        _show_3d(doc)
        sync()
        commands.tell(tjoin(" ", [tr("{name} is in the browser.", name=name), no_schematic()]))
    else:
        open_editor("elec_schematic", obj)
    return obj


class NewDesignCommand(Command):
    label = tr("New Electronics Design")
    tip = tr("A schematic and a circuit board, linked, in this design")
    icon = "elec_new"

    def IsActive(self):
        return True

    def run(self):
        new_design()


class SwitchSchematicCommand(Command):
    label = tr("Switch to Schematic Document")
    tip = tr("Show the schematic of this electronics design")
    icon = "elec_schematic"

    def why(self):
        return no_schematic() or ("" if active_design() is not None else NO_DESIGN)

    def run(self):
        open_editor("elec_schematic")


class SwitchPCBCommand(Command):
    label = tr("Switch to PCB Document")
    tip = tr("Show the circuit board of this electronics design")
    icon = "elec_pcb"

    def why(self):
        return no_pcb() or ("" if active_design() is not None else NO_DESIGN)

    def run(self):
        open_editor("elec_pcb")


class LibraryCommand(Command):
    label = tr("Open Library Manager")
    tip = tr("Symbols, footprints and parts, to look at and to edit")
    icon = "elec_library"

    def why(self):
        return no_library()

    def run(self):
        open_editor("elec_library")


class Board3DCommand(Command):
    label = tr("3D PCB")
    tip = tr("Show the board with its parts in the design's 3D view")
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
