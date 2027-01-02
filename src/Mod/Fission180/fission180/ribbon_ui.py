# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Fusion-style ribbon: quick-access bar, workspace button, tabs, groups with
large icons and a drop-down menu under each group name. Layout comes from
ribbon_config.py; this module only turns that data into Qt widgets."""

import FreeCADGui as Gui

from . import busy, log, neon_shell_paint as neon_paint, registry, ribbon_config as cfg, ui_icon, warn
from .compat import QtCore, QtGui, QtWidgets
from . import layout_items, mirror
from .i18n import tjoin, tr

BIG = 36  # ribbon icon size (Fusion: about 36-40 px at 100% scaling)
SMALL = 18  # menu / quick-access icon size


# Tabs shown only in their own mode (never remembered as the tab to go back to).
CONTEXTUAL = ("sketch", "drawing", "mesh_direct", "form", "flat_pattern", "sim_setup", "sim_results")
# The SIMULATION workspace's tabs (simulation_ui): shown instead of the design's tabs.
SIMULATION_TABS = ("sim_setup", "sim_results")
# The MANUFACTURE workspace's tabs (manufacture_ui, wave 7 cam): shown instead of the design's.
MANUFACTURE_TABS = ("cam_milling",)
CONTEXTUAL += MANUFACTURE_TABS
# The ANIMATION workspace's tab (animation_ui, wave 7 animation): shown instead of the design's.
ANIMATION_TABS = ("anim_animation",)
CONTEXTUAL += ANIMATION_TABS
# The RENDER workspace's tab (render_ui, track F): shown instead of the design's.
RENDER_TABS = ("rnd_render",)
CONTEXTUAL += RENDER_TABS
# The ELECTRONICS workspace's tabs (electronics_ui): the one of the window in front, shown instead of the design's.
ELECTRONICS_TABS = ("elec_schematic", "elec_pcb", "elec_pcb3d", "elec_library")
CONTEXTUAL += ELECTRONICS_TABS
# The workspace button: its fixed size and every text it shows (each must fit it in every look)
WORKSPACE_SIZE = (136, 74)
MOST_ASKED = 1100  # px: the widest the ribbon may ask the program's window to be
WORKSPACE_LABELS = (tr("DESIGN ▾"), tr("DRAWING ▾"), tr("SIMULATION ▾"), tr("MANUFACTURE ▾"), tr("ANIMATION ▾"))
WORKSPACE_LABELS += (tr("RENDER ▾"),)  # (track F)
# The GENERATIVE DESIGN workspace's tab (generative_ui): shown instead of the design's.
GENERATIVE_TABS = ("gen_design",)
CONTEXTUAL += GENERATIVE_TABS
WORKSPACE_LABELS += (tr("GENERATIVE ▾"),)
WORKSPACE_LABELS += (tr("ELECTRONICS ▾"),)
# PHONE HOOK (fission180/quest_shell.py sets it to quest_shell_core.PHONE on a phone or tablet,
# flat mode; None on a PC, and on the Quest, whose VR reads this ribbon only as data): what the
# phone cannot do is not offered: its workspaces are not in the workspace menu (one line there says
# where they are: LEAVE_OUT.ON_THE_PC), its tabs are never made, its commands are not in the
# groups' menus nor big icons, nor in the File menu.
LEAVE_OUT = None
# QUEST HOOK (fission180/quest_shell.py sets it to quest_shell_core.QUEST; None on a PC): the workspaces that are on
# the PC, for refused() alone (Ctrl+] passes them by); the ribbon itself is not seen there, its tabs stay as they are.
ELSEWHERE = None


# The workspaces the workspace button's menu switches to with one choice, in its order (the
# Drawing entry is a submenu of the design's drawings: drawing_ui.fill_workspace_menu), and
# what choosing each runs, in order: (module of fission180, function). The VR menu (vr_menus)
# offers the same through switch_workspace.
WORKSPACES = (
    ("design", tr("Design", about="the workspace")),
    ("generative", tr("Generative Design")),
    ("render", tr("Render", about="the workspace")),
    ("animation", tr("Animation")),
    ("simulation", tr("Simulation")),
    ("manufacture", tr("Manufacture")),
    ("electronics", tr("Electronics")),
    ("view", tr("View", about="the workspace")),
)
WORKSPACE_STEPS = {
    # Design: every other workspace left (Manufacture first, so the others find the design's
    # own tabs to start from), back to the design's 3D view tab
    "design": (
        ("manufacture_ui", "leave_workspace"),
        ("animation_ui", "leave_workspace"),
        ("drawing_ui", "show_design"),
        ("view_ui", "leave_workspace"),
        ("simulation_ui", "leave_workspace"),
        ("render_ui", "leave_workspace"),
        ("generative_ui", "leave_workspace"),
        ("electronics_ui", "leave_workspace"),
    ),
    # Render (render_ui) and the others leave each other themselves (workspace_switch.leave_others)
    "render": (("render_ui", "enter_workspace"),),
    "generative": (("generative_ui", "enter_workspace"),),
    "simulation": (
        ("manufacture_ui", "leave_workspace"),
        ("animation_ui", "leave_workspace"),
        ("simulation_ui", "enter_workspace"),
    ),
    "manufacture": (("manufacture_ui", "enter_workspace"), ("animation_ui", "leave_workspace")),
    "animation": (("animation_ui", "enter_workspace"),),
    # Fusion's Electronics (electronics_ui): its Schematic and 2D PCB are tabs of their own
    "electronics": (("electronics_ui", "enter_workspace"),),
    # Fission 180's own VIEW workspace (view_ui); Animation, Simulation and Manufacture leave
    # it themselves (workspace_switch.leave_others)
    "view": (("view_ui", "enter_workspace"),),
}


def refused(name):
    """Why the workspace `name` cannot be entered at all (its row in the menu is grey or not there), "" when it can."""
    away = LEAVE_OUT or ELSEWHERE
    if away is not None and away.left_out_workspace(name):
        return away.ON_THE_PC
    if name != "generative":
        return ""
    try:
        from . import generative_ui

        return generative_ui.not_ready()
    except Exception as exc:
        warn("workspace menu: %s" % exc)
        return tr("It could not be loaded.")


def _opening(name):
    """What the busy line says while the workspace `name` opens."""
    names = dict(WORKSPACES, generative=tr("Generative"))
    return tr("Opening {workspace}", workspace=names.get(name, name.capitalize()))


@busy.says(_opening)
def switch_workspace(name):
    """The workspace menu's choice `name` (WORKSPACES): its steps, each on its own (one that
    fails is reported and the others still run, as the menu always did)."""
    import importlib

    for module_name, function_name in WORKSPACE_STEPS.get(name, ()):
        try:
            module = importlib.import_module("." + module_name, __package__)
            getattr(module, function_name)()
        except Exception as exc:
            warn("workspace menu: %s" % exc)


def resolve(command, available):
    """Command slot -> ("Name", index or None), or None when not available."""
    if command is None:
        return None
    if command == "__menu__":
        return ("__menu__", None)
    for name in registry.alternatives(command):
        base, _, index = name.partition("#")
        if base in available:
            return (base, int(index) if index else None)
    return None


def run(resolved, label):
    """Run a command; never let an exception escape into Qt."""
    if not resolved:
        return
    name, index = resolved
    from . import commands, recent

    try:
        if not commands.make_way_for(name):  # (the running command ends first, as in Fusion)
            return
    except Exception as exc:
        warn("'%s': %s" % (label, exc))
    recent.record(name, label, index)
    try:
        with busy.command(label):
            if index is None:
                Gui.runCommand(name)
            else:
                Gui.runCommand(name, index)
    except Exception as exc:
        warn("'%s' (%s) failed: %s" % (label, name, exc))


def _command_running():
    """A command panel is open or a sketch is being edited (FreeCAD's commands are greyed
    then, though a click would end the running one and start them)."""
    try:
        gdoc = Gui.ActiveDocument
        return bool(Gui.Control.activeDialog()) or (gdoc is not None and gdoc.getInEdit() is not None)
    except Exception:
        return False


def is_active(resolved):
    from . import search_core

    if resolved[0] in search_core.NEVER_ASK:
        return False  # (asking it crashes FreeCAD: search_core.NEVER_ASK)
    try:
        cmd = Gui.Command.get(resolved[0])
        return bool(cmd.isActive()) if cmd is not None and hasattr(cmd, "isActive") else True
    except Exception:
        return True


def shown_key(entry):
    """The key a menu shows for an entry: the current one (Change Keyboard Shortcut may have
    changed it), else the entry's own."""
    try:
        from . import command_options

        return command_options.key_for(entry)
    except Exception:
        return entry.get("key", "")


def _menu_text(entry):
    # Text after a tab is drawn right-aligned as the shortcut column, without binding the key.
    key = shown_key(entry)
    return entry["label"] + ("\t" + key if key else "")


def _is_freecad_menu(action, name):
    """True for FreeCAD's own File or Help menu in its (hidden) menu bar: MenuManager names a menu after
    its command, "&File"; its text is the translated "&File" ("&Datei")."""
    try:
        menu = action.menu()
        if menu is None:
            return False
        return menu.objectName() == "&" + name or action.text().replace("&", "").strip() == name
    except Exception:
        return False


class _MenuOptions(QtCore.QObject):
    """Fusion's three-dot button beside the command under the mouse in a drop-down, and the
    same options on a right-click (Pin to Toolbar / Unpin, Change Keyboard Shortcut)."""

    def __init__(self, menu, context):
        super().__init__(menu)
        self.menu = menu
        self.context = context
        self.entries = {}  # action -> entry
        self.current = None
        self.button = QtWidgets.QToolButton(menu)
        self.button.setObjectName("Fission180MenuOptions")
        self.button.setText("\u22ee")  # vertical ellipsis
        self.button.setAutoRaise(True)
        self.button.setToolTip(tr("Options: Pin to Toolbar, Change Keyboard Shortcut"))
        self.button.setCursor(QtCore.Qt.PointingHandCursor)
        self.button.hide()
        self.button.clicked.connect(self._button_clicked)
        menu.installEventFilter(self)
        menu.aboutToHide.connect(self.button.hide)

    def add(self, action, entry):
        self.entries[action] = entry

    def eventFilter(self, obj, event):
        try:
            if obj is not self.menu:
                return False
            kind = event.type()
            if kind == QtCore.QEvent.MouseMove:
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                self._hover(self.menu.actionAt(pos))
            elif kind == QtCore.QEvent.Leave:
                if not self.button.underMouse():
                    self.button.hide()
            elif kind in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonRelease) and (
                event.button() == QtCore.Qt.RightButton
            ):
                # Right-click on a command: its options (as the three dots), never the command
                # itself: Qt's menu runs a command on a right release too, and its
                # context-menu event comes before (Linux: on the press) or after (Windows: on
                # the release) that release (Luca, 2026-11-06: "i cant right click on the
                # tools in the dropdown to pin them")
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                action = self.menu.actionAt(pos)
                if action in self.entries:
                    if kind == QtCore.QEvent.MouseButtonPress:
                        self._right_down = True
                    else:
                        self._right_down = False
                        self._open_once(action, self.menu.mapToGlobal(pos))
                    return True
            elif kind == QtCore.QEvent.ContextMenu:
                action = self.menu.actionAt(event.pos())
                if action in self.entries:
                    # by the mouse: the right button's release opens them (once); by the
                    # keyboard's menu key or anything else: now
                    if not getattr(self, "_right_down", False):
                        self._open_once(action, self.menu.mapToGlobal(event.pos()))
                    return True
        except Exception as exc:
            warn("menu options: %s" % exc)
        return False

    def _hover(self, action):
        if action is None or action not in self.entries:
            if not self.button.underMouse():
                self.button.hide()
            return
        self.current = action
        rect = self.menu.actionGeometry(action)
        size = max(14, rect.height() - 4)
        self.button.setFixedSize(size, size)
        spot = QtCore.QRect(rect.right() - size - 2, rect.top() + (rect.height() - size) // 2, size, size)
        self.button.move(mirror.rect(self.menu, spot, rect).topLeft())
        self.button.show()
        self.button.raise_()

    def _open_once(self, action, at):
        """The options of `action`, once per right-click (its release and its context-menu
        event both ask)."""
        import time

        now = time.monotonic()
        if now - getattr(self, "_opened_at", 0.0) < 0.5:
            return
        self._opened_at = now
        self.current = action
        QtCore.QTimer.singleShot(0, lambda: _safely(self.open_options, at))

    def _button_clicked(self):
        self.open_options(self.button.mapToGlobal(QtCore.QPoint(0 if mirror.on() else self.button.width(), 0)))

    def open_options(self, at):
        entry = self.entries.get(self.current)
        if entry is None:
            return
        from . import command_options

        options = command_options.options_menu(self.menu, entry, self.context)
        if mirror.on():  # (from there to the left)
            at = at - QtCore.QPoint(options.sizeHint().width(), 0)
        chosen = options.exec_(at)
        if chosen is not None:
            self.menu.close()  # Fusion closes the drop-down after an option


def is_checked(spec):
    """Whether a "module:function" entry (ribbon_config.item(checked=...)) is the current
    choice. Never raises: a broken spec shows unticked."""
    try:
        import importlib

        module_name, function_name = spec.split(":", 1)
        module = importlib.import_module("." + module_name, __package__)
        return bool(getattr(module, function_name)())
    except Exception as exc:
        warn("menu tick %s: %s" % (spec, exc))
        return False


def build_menu(parent, entries, available, context=None):
    """QMenu for a list of config entries. Unavailable commands are greyed out. Each command
    has Fusion's options (three-dot button on hover, right-click): context = (tab id, group
    id, labels of the group's own big icons) for Pin to Toolbar, or None."""
    menu = QtWidgets.QMenu(parent)
    menu.setToolTipsVisible(True)
    options = _MenuOptions(menu, context)
    menu._sf_options = options  # kept with the menu
    checks = []  # (action, resolved, checked spec) re-checked each time the menu opens
    choices = None  # the ticked entries of one menu are one choice: exactly one tick
    for entry in entries:
        if entry is cfg.SEP:
            menu.addSeparator()
            continue
        if "submenu" in entry:
            submenu = build_menu(menu, entry["submenu"], available, context)
            submenu.setTitle(entry["label"])
            if entry.get("icon"):
                submenu.setIcon(ui_icon(entry["icon"]))
                submenu.menuAction().setProperty("fission180Icon", entry["icon"])
            menu.addMenu(submenu)
            # (wave 7, replay-f) kept with its menu: when nothing on the Python side held the
            # submenu, a garbage collection deleted it and CREATE > Pattern vanished from the
            # menu (the Robotic Hand: Rectangular Pattern, Mirror, then no Circular Pattern)
            menu._sf_submenus = getattr(menu, "_sf_submenus", []) + [submenu]
            continue
        action = menu.addAction(ui_icon(entry["icon"]), _menu_text(entry))
        action.setProperty("fission180Icon", entry["icon"] or "")  # (redrawn for a new look)
        resolved = resolve(entry["command"], available)
        options.add(action, entry)
        _fusion_tooltip(menu, action, entry)  # (wave 8, tips-ui: tips_ui.py)
        if resolved:
            action.setProperty("fission180Command", resolved[0])
            action.triggered.connect(lambda _=False, r=resolved, e=entry: run(r, e["label"]))
            if entry.get("note"):
                action.setToolTip(entry["note"])
            if entry.get("checked"):
                action.setCheckable(True)
                if choices is None:
                    # Exclusive: clicking the ticked entry again keeps its tick (without
                    # the group Qt unticked it until the menu was opened again).
                    choices = QtGui.QActionGroup(menu)
                    choices.setExclusive(True)
                choices.addAction(action)
                action.setChecked(is_checked(entry["checked"]))
            elif entry.get("toggle"):
                # On or off by itself (a selection filter): the command flips it and the
                # tick is read back from the module when the menu opens again.
                action.setCheckable(True)
                action.setChecked(is_checked(entry["toggle"]))
            checks.append((action, resolved, entry.get("checked") or entry.get("toggle")))
        else:
            action.setEnabled(False)
            action.setToolTip(entry.get("note") or tr("Not available in Fission 180 yet"))

    def refresh():
        busy = _command_running()
        for action, resolved, checked in checks:
            # a command that only waits for the running one is offered: a click ends that one
            # first (run: commands.make_way_for)
            action.setEnabled(busy or is_active(resolved))
            if checked:
                action.setChecked(is_checked(checked))

    menu.aboutToShow.connect(refresh)
    return menu


class _TabButton(QtWidgets.QToolButton):
    """A ribbon tab. In Neon Lights the active one gets a glowing underline with a chamfered
    end (painted here; Dark and Light draw only what the style sheet says)."""

    def paintEvent(self, event):
        super().paintEvent(event)
        if not (self.isChecked() and neon_paint.on()):
            return
        try:
            painter = QtGui.QPainter(self)
            try:
                painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
                w, h = self.width(), self.height()
                y = h - 2.0
                path = QtGui.QPainterPath(QtCore.QPointF(4.0, y))
                path.lineTo(QtCore.QPointF(w - 10.0, y))
                path.lineTo(QtCore.QPointF(w - 5.0, y - 4.0))  # the chamfered end
                neon_paint.glow_path(painter, path, neon_paint.colour("primary"), 2.0)
                # a small square tick at the start
                painter.fillRect(QtCore.QRectF(1.0, y - 1.5, 2.0, 3.0), neon_paint.colour("primary_hot"))
            finally:
                painter.end()
        except Exception as exc:
            _neon_warn("tab", exc)


class _GroupLabel(QtWidgets.QToolButton):
    """A group's name under its icons. In Neon Lights it sits between small bracket marks."""

    def _narrow(self):
        """The name drawn narrower, whole, where there is not room for it (150 % on a laptop): Qt cut
        it in the middle, "MATE...LS". True when it was drawn so."""
        text, room = self.text(), self.width() - 4
        font = self.font()
        need = QtGui.QFontMetrics(font).horizontalAdvance(text)
        if need + 12 <= self.width():  # (6 px of padding on each side: it fits)
            return False
        font.setLetterSpacing(QtGui.QFont.AbsoluteSpacing, 0.0)
        need = QtGui.QFontMetrics(font).horizontalAdvance(text)
        option = QtWidgets.QStyleOptionToolButton()
        self.initStyleOption(option)
        option.text = ""
        painter = QtWidgets.QStylePainter(self)
        painter.drawComplexControl(QtWidgets.QStyle.CC_ToolButton, option)
        painter.setFont(font)
        painter.setPen(option.palette.color(QtGui.QPalette.ButtonText))
        painter.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
        painter.translate(self.width() / 2.0, 0)
        painter.scale(min(1.0, room / float(max(need, 1))), 1.0)
        painter.drawText(QtCore.QRectF(-need, 0, 2 * need, self.height()), QtCore.Qt.AlignCenter, text)
        painter.end()
        return True

    def paintEvent(self, event):
        narrow = False
        try:
            narrow = self._narrow()
        except Exception as exc:
            _neon_warn("group name", exc)  # no-tr
        if not narrow:
            super().paintEvent(event)
        if not neon_paint.on():
            return
        try:
            painter = QtGui.QPainter(self)
            try:
                painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
                text = self.text()
                metrics = QtGui.QFontMetricsF(self.font())
                width = min(self.width() - 4.0, metrics.horizontalAdvance(text) + 14.0)
                height = min(self.height() - 4.0, metrics.height() + 2.0)
                left = (self.width() - width) / 2.0
                top = (self.height() - height) / 2.0
                rect = QtCore.QRectF(left, top, width, height)
                hot = self.underMouse() or self.property("open") == "true"
                neon_paint.glow_path(
                    painter,
                    neon_paint.side_brackets(rect, 3.0),
                    neon_paint.colour("primary_hot" if hot else "primary_dim"),
                    1.2,
                    0.7,
                )
            finally:
                painter.end()
        except Exception as exc:
            _neon_warn("group label", exc)  # no-tr


_NEON_WARNED = set()


def _neon_warn(what, exc):
    if what not in _NEON_WARNED:
        _NEON_WARNED.add(what)
        warn("ribbon: Neon Lights %s: %s" % (what, exc))


def theme_changed():
    """neon_shell_paint.theme_changed: the hand-painted parts again (tabs, group labels)."""
    try:
        from . import shell

        ribbon = shell.ribbon()
        if ribbon is not None:
            ribbon.update()
            for child in ribbon.findChildren(QtWidgets.QToolButton):
                child.update()
    except Exception as exc:
        _neon_warn("repaint", exc)


def big_entries(group, tab_id, report=True):
    """The commands with a big icon in a group's row, in order: [(label, entry, pinned)]. The
    group's own icons (but those taken off), then the pinned ones (ribbon_pins); a big icon of
    a submenu runs its first entry. The ribbon's rows and VR's Y palette (vr_menus) both use
    this, so they always show the same tools."""
    own = list(group["big"])
    labels = list(own)
    try:
        from . import ribbon_pins

        labels = ribbon_pins.shown(ribbon_pins.load(), tab_id, group["id"], own)
    except Exception as exc:
        warn("ribbon pins: %s" % exc)
    pinned = [x for x in labels if x not in own]
    out = []
    for label in labels:
        entry = cfg.find(group, label)
        if entry is None:
            if label not in pinned and report:
                warn("ribbon: '%s' is not in group %s" % (label, group["title"]))
            continue
        if "submenu" in entry:  # big icon of a submenu runs its first entry
            entry = next(cfg.iter_items(entry["submenu"]))
        out.append((label, entry, label in pinned))
    return out


class GroupWidget(QtWidgets.QWidget):
    """Large icons on top, 'NAME ▾' underneath; the name opens the full menu. Commands pinned
    to the toolbar (ribbon_pins) get a large icon after the group's own."""

    def __init__(self, group, available, parent=None, tab_id=""):
        super().__init__(parent)
        self.group = group
        self.tab_id = tab_id
        self.available = available
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(2, 2, 2, 0)
        outer.setSpacing(0)
        self.row = QtWidgets.QHBoxLayout()
        self.row.setContentsMargins(4, 0, 4, 0)
        self.row.setSpacing(4)
        self.buttons = []
        layout_items.add_layout(outer, self.row)

        self.label = _GroupLabel()
        self.label.setProperty("role", "group")
        self.label.setText(group["title"] + " ▾")
        self.label.setToolButtonStyle(QtCore.Qt.ToolButtonTextOnly)
        self.label.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self._menu = None  # built the first time it is wanted (the property menu)
        self.label.clicked.connect(self.open_menu)
        outer.addWidget(self.label)
        self.refresh()

    def context(self):
        return (self.tab_id, self.group["id"], tuple(self.group["big"]))

    @property
    def menu(self):
        """The group's full drop-down menu, built the first time it is opened or asked for:
        the 125 menus of the 13 tabs took about 0.16 s and 7.5 MB at start, and most are
        never opened in a session (the same menu as when it was built at start)."""
        if self._menu is None:
            items = self.group["items"]
            if LEAVE_OUT is not None:  # (a phone: PHONE HOOK)
                items = LEAVE_OUT.keep_items(items, cfg.SEP)
            self._menu = build_menu(self, items, self.available, self.context())
        return self._menu

    def refresh(self):
        """(Re)build the large icons (the group's own, then the pinned ones); a menu already
        built is dropped and built again when next wanted (its keys may have changed)."""
        for button in self.buttons:
            self.row.removeWidget(button)
            button.deleteLater()
        self.buttons = []
        for label, entry, pinned in big_entries(self.group, self.tab_id):
            if LEAVE_OUT is not None and LEAVE_OUT.left_out_entry(entry):
                continue  # (a phone: PHONE HOOK)
            button = self._big_button(entry, self.available)
            button.setProperty("pinned", pinned)
            self.row.addWidget(button)
        old, self._menu = self._menu, None
        if old is not None:
            old.deleteLater()

    def widths(self):
        """The group's width (pixels) with 0, 1, 2 ... of its big icons showing (never
        narrower than its name): for ribbon_fit."""
        label = self.label.sizeHint().width() + 4
        return [max(icons, label) for icons in self.icon_widths()]

    def icon_widths(self):
        """The same without its name: what the icons alone need."""
        margins = 4 + 4 + 2 + 2  # its row's and its own
        spacing = self.row.spacing()
        out = []
        for n in range(len(self.buttons) + 1):
            icons = n * (BIG + 12) + max(0, n - 1) * spacing
            out.append(icons + margins)
        return out

    def show_first(self, count):
        """Only the first `count` big icons show (the window is narrow); every command stays
        in the group's drop-down. Where one alone fits it is the group's "one" (SOLVE: Solve, not
        Pre-check)."""
        one = "Fission180Big_" + str(self.group.get("one", "")).replace(" ", "_")
        alone = [i for i, b in enumerate(self.buttons) if b.objectName() == one] if count == 1 else []
        for i, button in enumerate(self.buttons):
            want = i in alone if alone else i < count
            if button.isVisibleTo(self) != want:
                button.setVisible(want)

    def _options(self, button, entry):
        from . import command_options

        menu = command_options.options_menu(button, entry, self.context())
        menu.exec_(mirror.below(button, menu))

    def _big_button(self, entry, available):
        button = QtWidgets.QToolButton()
        button.setIcon(ui_icon(entry["icon"]))
        button.setProperty("fission180Icon", entry["icon"] or "")  # (redrawn for a new look)
        button.setIconSize(QtCore.QSize(BIG, BIG))
        button.setFixedSize(BIG + 12, BIG + 12)
        button.setAutoRaise(True)
        resolved = resolve(entry["command"], available)
        key = shown_key(entry)
        tip = entry["label"] + ("  (%s)" % key if key else "")
        if resolved:
            button.clicked.connect(lambda _=False, r=resolved, e=entry: run(r, e["label"]))
            button.setToolTip(tip + ("\n" + entry["note"] if entry.get("note") else ""))
        else:
            button.setEnabled(False)
            button.setToolTip(tip + "\n" + (entry.get("note") or tr("Not available in Fission 180 yet")))
        button.setObjectName("Fission180Big_" + entry["label"].replace(" ", "_"))
        button.setProperty("fission180Command", resolved[0] if resolved else "")
        _fusion_tooltip(None, button, entry)  # (wave 8, tips-ui: tips_ui.py)
        # right-click: the command's options (Unpin from Toolbar, Change Keyboard Shortcut)
        button.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        button.customContextMenuRequested.connect(
            lambda _pos, b=button, e=entry: _safely(self._options, b, e)
        )
        self.buttons.append(button)
        return button

    def open_menu(self):
        self.label.setProperty("open", "true")
        self.label.style().polish(self.label)
        try:  # (the menu is built here the first time: a failure stays in the log)
            self.menu.exec_(mirror.below(self.label, self.menu))
        except Exception as exc:
            warn("ribbon menu %s: %s" % (self.group.get("title"), exc))
        self.label.setProperty("open", "false")
        self.label.style().polish(self.label)


def _safely(function, *args):
    try:
        function(*args)
    except Exception as exc:
        warn("ribbon: %s" % exc)


def _fusion_tooltip(menu, widget, entry):
    """(wave 8, tips-ui) Fusion's small and expanded tooltip on a ribbon button (menu None)
    or a drop-down entry (widget: its QAction). Qt's own tooltip text set above stays: it is
    what the small tooltip says, and what shows if tips_ui cannot."""
    try:
        from . import tips_ui

        if menu is None:
            tips_ui.watch_button(widget, entry)
        else:
            tips_ui.watch_action(menu, widget, entry)
    except Exception as exc:
        if not _TOOLTIP_FAILED:
            _TOOLTIP_FAILED.append(exc)
            warn("ribbon tooltips: %s" % exc)


_TOOLTIP_FAILED = []


def _separator():
    line = QtWidgets.QFrame()
    line.setProperty("role", "separator")
    line.setFixedWidth(1)
    line.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Expanding)
    return line


class _WorkspaceButton(QtWidgets.QToolButton):
    """The workspace switcher: as wide as its longest English word, wider where a translation is longer."""

    def sizeHint(self):
        text = self.text()
        need = self.fontMetrics().horizontalAdvance(str.__str__(getattr(text, "shown", text)))
        return QtCore.QSize(max(WORKSPACE_SIZE[0], need + 26), WORKSPACE_SIZE[1])

    def minimumSizeHint(self):
        return self.sizeHint()


class RibbonWidget(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Fission180Ribbon")
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        available = registry.available_commands()
        self._sketch_mode = False
        self._user_tab = "solid"

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._doc_bar(available))

        # The commands under the top bar: hidden while the Home tab is in front (set_home)
        self.command_area = QtWidgets.QWidget()
        self.command_area.setObjectName("Fission180RibbonCommands")
        body = QtWidgets.QHBoxLayout(self.command_area)
        body.setContentsMargins(10, 4, 6, 4)
        body.setSpacing(10)
        body.addWidget(self._workspace_button(), 0, QtCore.Qt.AlignVCenter)

        right = QtWidgets.QVBoxLayout()
        right.setSpacing(2)
        tabs_row = QtWidgets.QHBoxLayout()
        tabs_row.setSpacing(0)
        self.tab_buttons = {}
        self.group_widgets = []
        self.page_groups = {}  # tab id -> its GroupWidgets, in order (_fit)
        self.pages = QtWidgets.QStackedWidget()
        self.page_index = {}
        for tab in cfg.TABS:
            if LEAVE_OUT is not None and LEAVE_OUT.left_out_tab(tab["id"]):
                continue  # (a phone: PHONE HOOK)
            button = _TabButton()
            button.setProperty("role", "tab")
            button.setText(tab["title"])
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, t=tab["id"]: self.select_tab(t, user=True))
            tabs_row.addWidget(button)
            self.tab_buttons[tab["id"]] = button
            page = QtWidgets.QWidget()
            row = QtWidgets.QHBoxLayout(page)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(6)
            for i, grp in enumerate(tab["groups"]):
                if i:
                    row.addWidget(_separator())
                widget = GroupWidget(grp, available, tab_id=tab["id"])
                self.group_widgets.append(widget)
                self.page_groups.setdefault(tab["id"], []).append(widget)
                row.addWidget(widget)
            row.addStretch(1)
            self.page_index[tab["id"]] = self.pages.addWidget(page)
        tabs_row.addStretch(1)
        layout_items.add_layout(right, tabs_row)
        # Let the ribbon clip instead of forcing the window wider (Fusion clips too).
        self.pages.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.pages.setMinimumWidth(0)
        # ... and each group shows as many of its icons as fit (ribbon_fit)
        self.pages.installEventFilter(self)
        right.addWidget(self.pages)
        layout_items.add_layout(body, right, 1)
        outer.addWidget(self.command_area)

        self.tab_buttons["sketch"].setVisible(False)
        # The DRAWING tab shows only while a drawing's tab is active (drawing_ui).
        self._drawing_mode = False
        if "drawing" in self.tab_buttons:
            self.tab_buttons["drawing"].setVisible(False)
        # The DIRECT MESH EDITING tab shows only while Direct Edit is open (mesh_direct_ui).
        self._mesh_direct_mode = False
        if "mesh_direct" in self.tab_buttons:
            self.tab_buttons["mesh_direct"].setVisible(False)
        # The FORM tab shows alone while a form is open (form_ui).
        self._form_mode = False
        if "form" in self.tab_buttons:
            self.tab_buttons["form"].setVisible(False)
        # The FLAT PATTERN tab shows only while a flat pattern is open (sheet metal).
        if "flat_pattern" in self.tab_buttons:
            self.tab_buttons["flat_pattern"].setVisible(False)
        # The SETUP and RESULTS tabs show only in the SIMULATION workspace (simulation_ui).
        self._sim_mode = False
        for tid in SIMULATION_TABS:
            if tid in self.tab_buttons:
                self.tab_buttons[tid].setVisible(False)
        # The MILLING tab shows only in the MANUFACTURE workspace (manufacture_ui).
        self._cam_mode = False
        for tid in MANUFACTURE_TABS:
            if tid in self.tab_buttons:
                self.tab_buttons[tid].setVisible(False)
        # The ANIMATION tab shows only in the ANIMATION workspace (animation_ui).
        self._anim_mode = False
        for tid in ANIMATION_TABS:
            if tid in self.tab_buttons:
                self.tab_buttons[tid].setVisible(False)
        self._generative_mode = False  # (generative_ui: its tab only in GENERATIVE DESIGN)
        for tid in GENERATIVE_TABS:
            if tid in self.tab_buttons:
                self.tab_buttons[tid].setVisible(False)
        # The RENDER tab shows only in the RENDER workspace (render_ui).
        self._render_mode = False
        for tid in RENDER_TABS:
            if tid in self.tab_buttons:
                self.tab_buttons[tid].setVisible(False)
        # The ELECTRONICS tabs show only in that workspace (electronics_ui).
        self._elec_mode = None
        for tid in ELECTRONICS_TABS:
            if tid in self.tab_buttons:
                self.tab_buttons[tid].setVisible(False)
        self.select_tab("solid")

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(700)
        self._timer.timeout.connect(self._refresh_title)
        self._timer.start()
        try:  # a new or activated window shows in the tabs at once (not at the next tick)
            area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
            if area is not None:
                area.subWindowActivated.connect(
                    lambda *_a: QtCore.QTimer.singleShot(0, self._sync_tabs)
                )
        except Exception as exc:
            warn("document tabs: %s" % exc)

    def set_home(self, on):
        """Home in front: only the top bar (Home, File, Save, the document tabs) shows, like
        Fusion's Home; a design in front: the commands too."""
        try:
            self.command_area.setVisible(not on)
        except RuntimeError:
            pass

    def _sync_tabs(self):
        try:
            if self.isVisible():
                self.doc_tabs.sync()
        except RuntimeError:
            pass
        except Exception as exc:
            warn("document tabs: %s" % exc)

    # -- pieces ---------------------------------------------------------
    def _doc_bar(self, available):
        bar = QtWidgets.QWidget()
        bar.setProperty("role", "docbar")
        bar.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        row = QtWidgets.QHBoxLayout(bar)
        row.setContentsMargins(8, 3, 8, 3)
        row.setSpacing(6)
        for entry in cfg.QUICK_ACCESS:
            button = QtWidgets.QToolButton()
            button.setIcon(ui_icon(entry["icon"]))
            button.setProperty("fission180Icon", entry["icon"] or "")  # (redrawn for a new look)
            button.setIconSize(QtCore.QSize(SMALL, SMALL))
            button.setAutoRaise(True)
            button.setToolTip(
                entry["label"] + ("  (%s)" % entry["key"] if entry.get("key") else "")
            )
            if entry["command"] == "__menu__":
                button.clicked.connect(lambda _=False, b=button: self._show_app_menu(b))
            else:
                resolved = resolve(entry["command"], available)
                button.setEnabled(bool(resolved))
                button.clicked.connect(lambda _=False, r=resolved, e=entry: run(r, e["label"]))
            row.addWidget(button)
        # Fusion's document tabs, at the top (FreeCAD's own tab bar under the 3D view is
        # hidden while Fission 180 is on: doc_tabs)
        from .doc_tabs import DocumentTabs

        self.doc_tabs = DocumentTabs()
        row.addWidget(self.doc_tabs, 0)
        # Fusion's "+" at the end of the design tabs: a new design (wave 7)
        self.new_tab = QtWidgets.QToolButton()
        self.new_tab.setObjectName("Fission180NewTab")
        self.new_tab.setIcon(ui_icon("qa_plus"))
        self.new_tab.setProperty("fission180Icon", "qa_plus")
        self.new_tab.setIconSize(QtCore.QSize(SMALL - 4, SMALL - 4))
        self.new_tab.setAutoRaise(True)
        self.new_tab.setToolTip(tr("New Design  (Ctrl+N)"))
        new_design = resolve(("Fission180_NewDesign", "Std_New"), available)
        self.new_tab.clicked.connect(lambda _=False, r=new_design: run(r, tr("New Design")))
        row.addWidget(self.new_tab)
        self.title = QtWidgets.QLabel("")  # (the active document's name; the tabs show it)
        self.title.setProperty("role", "document")
        self.title.hide()
        row.addWidget(self.title)
        # Fusion's Out-of-Date icon: something of the design has a newer saved version
        # (versions_ui.out_of_date); its menu has Get Latest.
        self.out_of_date = QtWidgets.QToolButton()
        self.out_of_date.setObjectName("Fission180OutOfDate")
        self.out_of_date.setAutoRaise(True)
        self.out_of_date.setToolTip(tr("Out of date: a newer version exists. Click for Get Latest"))
        self.out_of_date.clicked.connect(self._out_of_date_menu)
        self.out_of_date.hide()
        self._out_of_date_ticks = 0
        row.addWidget(self.out_of_date)
        row.addStretch(1)
        # The update icon (top right, before the search): shown while a newer Fission 180 is known
        # (update_ui.pending); its menu has Update now and What's new.
        self.update_icon = QtWidgets.QToolButton()
        self.update_icon.setObjectName("Fission180UpdateIcon")
        self.update_icon.setIcon(ui_icon("update_available"))
        self.update_icon.setProperty("fission180Icon", "update_available")
        self.update_icon.setIconSize(QtCore.QSize(SMALL, SMALL))
        self.update_icon.setAutoRaise(True)
        self.update_icon.clicked.connect(self._update_menu)
        self.update_icon.hide()
        row.addWidget(self.update_icon)
        search = QtWidgets.QToolButton()
        search.setIcon(ui_icon("nav_zoom"))
        search.setProperty("fission180Icon", "nav_zoom")
        search.setIconSize(QtCore.QSize(SMALL, SMALL))
        search.setAutoRaise(True)
        search.setToolTip(tr("Search commands  (S)"))
        search.clicked.connect(lambda: run(("Fission180_CommandSearch", None), tr("Search")))
        row.addWidget(search)
        # Fusion's profile button at the far right: its menu is where Preferences live
        # (no account here; wave 7: Preferences were only on Home and in UTILITIES)
        self.profile = QtWidgets.QToolButton()
        self.profile.setObjectName("Fission180Profile")
        self.profile.setIcon(ui_icon("qa_profile"))
        self.profile.setProperty("fission180Icon", "qa_profile")
        self.profile.setIconSize(QtCore.QSize(SMALL, SMALL))
        self.profile.setAutoRaise(True)
        self.profile.setToolTip(tr("Preferences"))
        self.profile.clicked.connect(self._profile_menu)
        row.addWidget(self.profile)
        self.refresh_update()
        return bar

    def _profile_menu(self):
        try:
            menu = QtWidgets.QMenu(self.profile)
            menu.setObjectName("Fission180ProfileMenu")
            available = set(Gui.listCommands())
            prefs = resolve(("Fission180_Preferences", None), available)
            action = menu.addAction(tr("Preferences"))
            action.setEnabled(bool(prefs))
            action.triggered.connect(lambda _=False, r=prefs: run(r, tr("Preferences")))
            menu.exec_(mirror.below(self.profile, menu))
        except Exception as exc:
            warn("profile menu: %s" % exc)

    def refresh_update(self):
        """Show the update icon while a newer Fission 180 is known."""
        try:
            from . import update_ui

            version = update_ui.pending()
            self.update_icon.setToolTip(
                tr("{version} is available. Click to update.", version=update_ui.offer_name(version)) if version else ""
            )
            self.update_icon.setVisible(bool(version))
        except Exception as exc:
            warn("update icon: %s" % exc)

    def _update_menu(self):
        try:
            from . import update_ui

            version = update_ui.pending()
            if not version:
                self.refresh_update()
                return
            menu = QtWidgets.QMenu(self.update_icon)
            menu.setObjectName("Fission180UpdateMenu")
            title = menu.addAction(tr("{version} is available", version=update_ui.offer_name(version)))
            title.setEnabled(False)
            menu.addSeparator()
            menu.addAction(tr("Update now"), lambda: QtCore.QTimer.singleShot(0, update_ui.install_now))
            menu.addAction(
                tr("What's new"),
                lambda: QtCore.QTimer.singleShot(0, lambda: update_ui.whats_new(version)),
            )
            menu.exec_(mirror.below(self.update_icon, menu))
        except Exception as exc:
            warn("update icon: %s" % exc)

    def _workspace_button(self):
        button = _WorkspaceButton()
        button.setProperty("role", "workspace")
        button.setText(tr("DESIGN ▾"))
        self.workspace = button
        button.clicked.connect(lambda: self._workspace_menu(button))
        return button

    def _workspace_menu(self, button):
        """Fusion's workspace switcher: Design, or Drawing (a new one from the design, or
        one of the design's drawings)."""
        menu = QtWidgets.QMenu(button)
        menu.setObjectName("Fission180WorkspaceMenu")
        menu.setToolTipsVisible(True)
        design = menu.addAction(ui_icon("workspace_design"), tr("Design", about="the workspace"))
        design.setCheckable(True)
        design.setChecked(not self._drawing_mode and not self._sim_mode and not self._cam_mode)
        simulation = menu.addAction(ui_icon("workspace_simulation"), tr("Simulation"))
        simulation.setObjectName("Fission180WorkspaceSimulation")
        simulation.setCheckable(True)
        simulation.setChecked(self._sim_mode and not self._drawing_mode)
        # Fusion's MANUFACTURE workspace (wave 7 cam, manufacture_ui). Its leaving runs
        # first (WORKSPACE_STEPS), so Design / Simulation find the design's own tabs.
        manufacture = menu.addAction(ui_icon("workspace_manufacture"), tr("Manufacture"))
        manufacture.setObjectName("Fission180WorkspaceManufacture")
        manufacture.setCheckable(True)
        manufacture.setChecked(self._cam_mode and not self._drawing_mode)
        # Fusion's ANIMATION workspace (wave 7 animation, animation_ui): before Simulation in
        # the list, as in Fusion. Picking another workspace leaves it (animation_ui also
        # notices one entered some other way).
        animation = menu.addAction(ui_icon("workspace_animation"), tr("Animation"))
        animation.setObjectName("Fission180WorkspaceAnimation")
        animation.setCheckable(True)
        animation.setChecked(getattr(self, "_anim_mode", False) and not self._drawing_mode)
        design.setChecked(design.isChecked() and not animation.isChecked())
        menu.removeAction(animation)
        menu.insertAction(simulation, animation)
        # Fusion's RENDER workspace (track F, render_ui): after Design in the list, as in Fusion.
        rendering = menu.addAction(ui_icon("workspace_render"), tr("Render", about="the workspace"))
        rendering.setObjectName("Fission180WorkspaceRender")
        rendering.setCheckable(True)
        rendering.setChecked(getattr(self, "_render_mode", False) and not self._drawing_mode)
        rendering.setProperty("fission180Icon", "workspace_render")  # (redrawn for a new look)
        design.setChecked(design.isChecked() and not rendering.isChecked())
        menu.removeAction(rendering)
        menu.insertAction(animation, rendering)
        rendering.triggered.connect(lambda *_a: switch_workspace("render"))
        # Fusion's GENERATIVE DESIGN workspace (generative_ui): after Design; greyed with the reason.
        generative = menu.addAction(ui_icon("workspace_generative"), tr("Generative Design"))
        generative.setObjectName("Fission180WorkspaceGenerative")
        generative.setCheckable(True)
        generative.setChecked(getattr(self, "_generative_mode", False) and not self._drawing_mode)
        generative.setProperty("fission180Icon", "workspace_generative")
        design.setChecked(design.isChecked() and not generative.isChecked())
        menu.removeAction(generative)
        menu.insertAction(rendering, generative)
        generative.triggered.connect(lambda *_a: switch_workspace("generative"))
        try:
            from . import generative_ui

            reason = generative_ui.not_ready()
            generative.setEnabled(not reason)
            generative.setToolTip(reason or tr("Parts worked out from what they must hold and carry"))
        except Exception as exc:
            generative.setEnabled(False)
            warn("workspace menu: %s" % exc)
        # Fusion's Electronics (electronics_ui): after Manufacture.
        electronics = menu.addAction(ui_icon("workspace_electronics"), tr("Electronics"))
        electronics.setObjectName("Fission180WorkspaceElectronics")
        electronics.setCheckable(True)
        electronics.setChecked(bool(getattr(self, "_elec_mode", None)) and not self._drawing_mode)
        electronics.setProperty("fission180Icon", "workspace_electronics")
        design.setChecked(design.isChecked() and not electronics.isChecked())
        electronics.triggered.connect(lambda *_a: switch_workspace("electronics"))
        drawings = menu.addMenu(ui_icon("dw_base_view"), tr("Drawing"))
        try:
            from . import drawing_ui

            drawing_ui.fill_workspace_menu(drawings)
        except Exception as exc:
            warn("workspace menu: %s" % exc)
        # Fission 180's own VIEW workspace (view_ui: nothing but the visible bodies on black,
        # for see-through XR glasses). Design and a drawing picked leave it; Animation,
        # Simulation and Manufacture leave it themselves (workspace_switch.leave_others).
        view = menu.addAction(ui_icon("workspace_view"), tr("View", about="the workspace"))
        view.setObjectName("Fission180WorkspaceView")
        view.setCheckable(True)
        try:
            from . import view_ui

            view.setChecked(view_ui.active())
            if view_ui.active():
                for other in (design, simulation, manufacture, animation, rendering, generative, electronics):
                    other.setChecked(False)
            drawings.triggered.connect(lambda *_a: view_ui.leave_workspace())
        except Exception as exc:
            warn("workspace menu: %s" % exc)
        if LEAVE_OUT is not None:  # (a phone: what it cannot do is not offered, one line says where)
            for action, name in ((simulation, "simulation"), (manufacture, "manufacture"), (generative, "generative"),
                                 (rendering, "render"), (animation, "animation"), (electronics, "electronics")):  # fmt: skip
                if LEAVE_OUT.left_out_workspace(name):
                    menu.removeAction(action)
            menu.addSeparator()
            note = menu.addAction(LEAVE_OUT.ON_THE_PC)
            note.setObjectName("Fission180WorkspaceElsewhere")
            note.setEnabled(False)
        # what each choice runs: switch_workspace (the VR menu runs the same, vr_menus)
        for action, name in (
            (design, "design"),
            (animation, "animation"),
            (simulation, "simulation"),
            (manufacture, "manufacture"),
            (view, "view"),
        ):
            action.triggered.connect(lambda *_a, n=name: switch_workspace(n))
        for action, icon in (
            (design, "workspace_design"),
            (simulation, "workspace_simulation"),
            (manufacture, "workspace_manufacture"),
            (animation, "workspace_animation"),
            (drawings.menuAction(), "dw_base_view"),
            (view, "workspace_view"),
        ):
            action.setProperty("fission180Icon", icon)  # (redrawn for a new look)
        menu.exec_(mirror.below(button, menu))

    def _show_app_menu(self, button):
        """Fusion's File menu (ribbon_config.FILE_MENU) on top, then FreeCAD's other menus,
        since the menu bar is hidden like in Fusion. FreeCAD's own File menu is left out: the
        menu showed "File" twice (a phone-size test pass). What only FreeCAD's has (Save a Copy,
        Save All, Revert, Merge Project, Project Information, Print, Quit...) stays in FreeCAD's
        interface (FreeCAD Tools); the rest has a place of Fission 180's own (Home's Recent, a
        design tab's close button, Version History, the Insert commands, the window's close)."""
        menu = QtWidgets.QMenu(button)
        menu.setObjectName("Fission180AppMenu")
        own_file = False
        try:
            file_menu = menu.addMenu(ui_icon("document"), tr("File"))
            file_menu.menuAction().setProperty("fission180Icon", "document")
            self._fill_file_menu(file_menu)
            own_file = True
            from . import freecad_tools_ui

            menu.addMenu(freecad_tools_ui.menu(menu))  # FreeCAD's workbenches (pass-through)
            menu.addSeparator()
        except Exception as exc:
            warn("file menu: %s" % exc)
        for action in Gui.getMainWindow().menuBar().actions():
            if own_file and _is_freecad_menu(action, "File"):
                continue
            if action.menu() is not None and action.text():
                if _is_freecad_menu(action, "Help"):
                    try:  # Help > Report a Problem... (report_ui)
                        __import__("fission180.report_ui").report_ui.add_help_entry(action.menu())
                        __import__("fission180.update_ui").update_ui.add_help_entry(action.menu())
                    except Exception as exc:
                        warn("help menu: %s" % exc)
                menu.addMenu(self._without_freecad_preferences(menu, action.menu()))
        menu.exec_(mirror.below(button, menu))

    def _without_freecad_preferences(self, parent, source):
        """A FreeCAD menu as the application menu shows it: "Preferences..." there opens
        Fission 180's Preferences, not FreeCAD's own dialog (a different, confusing one: book
        parity report; FreeCAD's stays under UTILITIES > FreeCAD Tools). FreeCAD's menu itself
        is left as it is: a copy with that one entry replaced."""
        try:
            found = [a for a in source.actions() if a.objectName() == "Std_DlgPreferences"]
            if not found or "Fission180_Preferences" not in Gui.listCommands():
                return source
            copy = QtWidgets.QMenu(source.title(), parent)
            copy.setIcon(source.icon())
            copy.setObjectName("Fission180" + (source.objectName() or "Menu").replace("&", ""))
            for action in source.actions():
                if action in found:
                    own = copy.addAction(ui_icon("tl_settings"), tr("Preferences"))
                    own.setProperty("fission180Icon", "tl_settings")
                    own.setObjectName("Fission180_Preferences")
                    own.triggered.connect(
                        lambda _=False: run(("Fission180_Preferences", None), tr("Preferences"))
                    )
                else:
                    copy.addAction(action)
            return copy
        except Exception as exc:
            warn("application menu: %s" % exc)
            return source

    def _fill_file_menu(self, menu):
        menu.setObjectName("Fission180FileMenu")
        available = set(Gui.listCommands())
        entries = cfg.FILE_MENU
        if LEAVE_OUT is not None:  # (a phone: PHONE HOOK)
            entries = LEAVE_OUT.keep_items(entries, cfg.SEP)
        for entry in entries:
            if entry is cfg.SEP:
                menu.addSeparator()
                continue
            resolved = resolve(entry["command"], available)
            action = menu.addAction(ui_icon(entry["icon"]), _menu_text(entry))
            action.setProperty("fission180Icon", entry["icon"] or "")
            action.setEnabled(bool(resolved) and is_active(resolved))
            action.triggered.connect(lambda _=False, r=resolved, e=entry: run(r, e["label"]))
        view = cfg.FILE_VIEW_MENU
        menu.addSeparator()
        panels = build_menu(menu, view["submenu"], available)
        panels.setTitle(view["label"])
        panels.setIcon(ui_icon(view["icon"]))
        panels.menuAction().setProperty("fission180Icon", view["icon"])
        menu.addMenu(panels)
        return menu

    # -- customization (Pin to Toolbar, Change Keyboard Shortcut) ------
    def refresh_customization(self):
        """Pins or keys changed: rebuild every group's large icons and menu."""
        for widget in self.group_widgets:
            try:
                widget.refresh()
            except Exception as exc:
                warn("ribbon group %s: %s" % (widget.group.get("title"), exc))
        self._fit()

    def eventFilter(self, obj, event):
        try:
            if obj is self.pages and event.type() == QtCore.QEvent.Resize:
                self._fit()
        except Exception as exc:
            warn("ribbon fit: %s" % exc)
        return False

    def _fit(self):
        """Each group of the tab in front shows as many of its big icons as the ribbon has
        room for; the rest come off from the end of the fullest groups first (Fusion's
        toolbar on a narrow window; Luca, 2026-11-06: "the tools are bunched up")."""
        try:
            from . import ribbon_fit

            groups = [g for g in self.page_groups.get(self.current_tab(), []) if not g.isHidden()]
            if not groups:
                return
            room = self.pages.width()
            if room <= 0:
                return  # not laid out yet: the first resize fits it
            # separators (1 px) and the page row's spacing (6 px) between groups and separators
            fixed = (len(groups) - 1) * 1 + (2 * len(groups) - 2) * 6
            counts = ribbon_fit.fit(
                [g.widths() for g in groups], room, fixed, [g.icon_widths() for g in groups]
            )
            for widget, count in zip(groups, counts):
                widget.show_first(count)
        except RuntimeError:
            pass
        except Exception as exc:
            warn("ribbon fit: %s" % exc)

    def contextMenuEvent(self, event):
        """Right-click on the ribbon (not on a command): Reset All Toolbar Customization."""
        try:
            menu = QtWidgets.QMenu(self)
            menu.setObjectName("Fission180RibbonMenu")
            reset = menu.addAction(tr("Reset All Toolbar Customization"))
            from . import command_options

            reset.triggered.connect(lambda: command_options.reset_all_toolbar(self))
            menu.exec_(event.globalPos())
            event.accept()
        except Exception as exc:
            warn("ribbon menu: %s" % exc)

    def minimumSizeHint(self):
        """Entering a workspace has the tabs of several in the row for a moment: the window grew to 1950 px for them
        (2300 in a longer language) and stayed so, its right side off a smaller screen."""
        hint = super().minimumSizeHint()
        return QtCore.QSize(min(hint.width(), MOST_ASKED), hint.height())

    # -- behaviour ------------------------------------------------------
    def select_tab(self, tab_id, user=False):
        for tid, button in self.tab_buttons.items():
            button.setChecked(tid == tab_id)
        self.pages.setCurrentIndex(self.page_index[tab_id])
        self._fit()
        if user and tab_id not in CONTEXTUAL:
            self._user_tab = tab_id

    def set_sketch_mode(self, on):
        """While a sketch is open, show and select the contextual SKETCH tab."""
        if on == self._sketch_mode:
            return
        self._sketch_mode = on
        drawing = getattr(self, "_drawing_mode", False)  # (a drawing's tab keeps DRAWING)
        self.tab_buttons["sketch"].setVisible(on and not drawing)
        if not drawing:
            back = "flat_pattern" if getattr(self, "_flat_mode", False) else self._user_tab
            back = "form" if self._form_mode else back
            self.select_tab("sketch" if on else back)
            self._keep_electronics_tabs()  # (a board's outline sketch, in the 3D PCB)
        log("ribbon: sketch mode %s" % ("on" if on else "off"))

    def set_mesh_direct_mode(self, on):
        """While Direct Edit of a mesh body is open, show and select the contextual DIRECT MESH
        EDITING tab beside the others (as the SKETCH tab), then the tab from before."""
        if on == self._mesh_direct_mode or "mesh_direct" not in self.tab_buttons:
            return
        self._mesh_direct_mode = on
        self.tab_buttons["mesh_direct"].setVisible(on)
        if on:
            self.select_tab("mesh_direct")
        elif self.current_tab() == "mesh_direct":
            self.select_tab("sketch" if self._sketch_mode else self._user_tab)
        log("ribbon: direct mesh editing %s" % ("on" if on else "off"))

    def set_form_mode(self, on):
        """While a form is open Fusion shows its FORM tab instead of the design's tabs (a sketch
        opened meanwhile adds its own); the tab from before comes back after."""
        if on == self._form_mode or "form" not in self.tab_buttons:
            return
        self._form_mode = on
        if on:
            self._keep_form_tab()
        else:
            self._redraw_design_tabs()
        log("ribbon: form mode %s" % ("on" if on else "off"))

    def _keep_form_tab(self):
        """After any mode drew the tabs: the FORM tab alone while a form is open in the design."""
        busy = [getattr(self, "_%s_mode" % m, False) for m in ("drawing", "sim", "cam", "anim", "flat", "render", "generative", "elec")]
        if "form" not in self.tab_buttons:
            return
        on = self._form_mode and not any(busy)
        self.tab_buttons["form"].setVisible(on)
        if not on:
            return
        for tid, button in self.tab_buttons.items():
            if tid != "form":
                button.setVisible(tid == "sketch" and self._sketch_mode)
        self.select_tab("sketch" if self._sketch_mode else "form")

    def _redraw_design_tabs(self):
        for tid, button in self.tab_buttons.items():
            button.setVisible(self._sketch_mode if tid == "sketch" else tid not in CONTEXTUAL)
        back = self._user_tab if self._user_tab in self.page_index else "solid"
        self.select_tab("sketch" if self._sketch_mode else back)

    def set_drawing_mode(self, on):
        """While a drawing's tab is active, Fusion's DRAWING toolbar is the only one shown
        (the workspace button says DRAWING); back to the design's tabs after."""
        if on == self._drawing_mode or "drawing" not in self.tab_buttons:
            return
        self._drawing_mode = on
        sim = getattr(self, "_sim_mode", False)
        cam = getattr(self, "_cam_mode", False)
        for tid, button in self.tab_buttons.items():
            if tid == "drawing":
                button.setVisible(on)
            elif tid in SIMULATION_TABS:
                button.setVisible(sim and not on)
            elif tid in MANUFACTURE_TABS:
                button.setVisible(cam and not on)
            elif tid == "sketch":
                button.setVisible(self._sketch_mode and not on and not sim and not cam)
            elif tid == "flat_pattern":
                button.setVisible(
                    getattr(self, "_flat_mode", False) and not on and not sim and not cam
                )
            else:
                button.setVisible(
                    not on and not getattr(self, "_flat_mode", False) and not sim and not cam
                )
        self.workspace.setText(
            tr("DRAWING ▾")
            if on
            else (tr("SIMULATION ▾") if sim else (tr("MANUFACTURE ▾") if cam else tr("DESIGN ▾")))
        )
        if on:
            self.select_tab("drawing")
        elif cam:
            self.select_tab(MANUFACTURE_TABS[0])
        elif sim:
            self.select_tab("sim_setup")
        elif getattr(self, "_flat_mode", False):
            self.select_tab("flat_pattern")
        else:
            self.select_tab("sketch" if self._sketch_mode else self._user_tab)
        log("ribbon: drawing mode %s" % ("on" if on else "off"))
        self._keep_animation_tabs()  # (wave 7 animation)
        self._keep_form_tab()

    def set_flat_pattern_mode(self, on):
        """While a flat pattern is open (sheet metal), Fusion shows its FLAT PATTERN tab
        alone (Export DXF, Finish Flat Pattern); back to the design's tabs after.
        FISSION180 wave 6 (sm-flat)."""
        if on == getattr(self, "_flat_mode", False) or "flat_pattern" not in self.tab_buttons:
            return
        self._flat_mode = on
        drawing = getattr(self, "_drawing_mode", False)
        for tid, button in self.tab_buttons.items():
            if tid == "flat_pattern":
                button.setVisible(on and not drawing)
            elif tid == "drawing":
                button.setVisible(drawing)
            elif tid in SIMULATION_TABS or tid in MANUFACTURE_TABS:
                button.setVisible(False)
            elif tid == "sketch":
                button.setVisible(self._sketch_mode and not on and not drawing)
            else:
                button.setVisible(not on and not drawing)
        if drawing:
            return
        if on:
            self.select_tab("flat_pattern")
        else:
            back = self._user_tab if self._user_tab in self.page_index else "solid"
            self.select_tab("sketch" if self._sketch_mode else back)
        log("ribbon: flat pattern mode %s" % ("on" if on else "off"))
        self._keep_animation_tabs()  # (wave 7 animation)
        self._keep_form_tab()

    def set_simulation_mode(self, on, tab=None):
        """Fusion's SIMULATION workspace (simulation_ui): its SETUP and RESULTS tabs are the only
        ones shown (the workspace button says SIMULATION); back to the design's tabs after.
        `tab`: the simulation tab to select ("sim_setup" / "sim_results"). FISSION180 beta 3."""
        if "sim_setup" not in self.tab_buttons:
            return
        if on == getattr(self, "_sim_mode", False):
            if on and tab in self.tab_buttons:
                self.select_tab(tab)
            return
        self._sim_mode = on
        drawing = getattr(self, "_drawing_mode", False)
        flat = getattr(self, "_flat_mode", False)
        for tid, button in self.tab_buttons.items():
            if tid in SIMULATION_TABS:
                button.setVisible(on and not drawing)
            elif tid in MANUFACTURE_TABS:
                button.setVisible(False)
            elif tid == "drawing":
                button.setVisible(drawing)
            elif tid == "flat_pattern":
                button.setVisible(flat and not on and not drawing)
            elif tid == "sketch":
                button.setVisible(self._sketch_mode and not on and not drawing)
            else:
                button.setVisible(not on and not drawing and not flat)
        log("ribbon: simulation mode %s" % ("on" if on else "off"))
        if drawing:
            return
        self.workspace.setText(tr("SIMULATION ▾") if on else tr("DESIGN ▾"))
        if on:
            self.select_tab(tab if tab in SIMULATION_TABS else "sim_setup")
        elif flat:
            self.select_tab("flat_pattern")
        else:
            back = self._user_tab if self._user_tab in self.page_index else "solid"
            self.select_tab("sketch" if self._sketch_mode else back)
        self._keep_animation_tabs()  # (wave 7 animation)
        self._keep_form_tab()

    def set_manufacture_mode(self, on):
        """Fusion's MANUFACTURE workspace (manufacture_ui): its MILLING tab is the only one
        shown (the workspace button says MANUFACTURE); back to the design's tabs after.
        FISSION180 wave 7 (cam)."""
        if MANUFACTURE_TABS[0] not in self.tab_buttons or on == getattr(self, "_cam_mode", False):
            return
        self._cam_mode = on
        drawing = getattr(self, "_drawing_mode", False)
        flat = getattr(self, "_flat_mode", False)
        sim = getattr(self, "_sim_mode", False)
        for tid, button in self.tab_buttons.items():
            if tid in MANUFACTURE_TABS:
                button.setVisible(on and not drawing)
            elif tid in SIMULATION_TABS:
                button.setVisible(sim and not on and not drawing)
            elif tid == "drawing":
                button.setVisible(drawing)
            elif tid == "flat_pattern":
                button.setVisible(flat and not on and not drawing and not sim)
            elif tid == "sketch":
                button.setVisible(self._sketch_mode and not on and not drawing and not sim)
            else:
                button.setVisible(not on and not drawing and not flat and not sim)
        log("ribbon: manufacture mode %s" % ("on" if on else "off"))
        if drawing:
            return
        self.workspace.setText(
            tr("MANUFACTURE ▾") if on else (tr("SIMULATION ▾") if sim else tr("DESIGN ▾"))
        )
        if on:
            self.select_tab(MANUFACTURE_TABS[0])
        elif sim:
            self.select_tab("sim_setup")
        elif flat:
            self.select_tab("flat_pattern")
        else:
            back = self._user_tab if self._user_tab in self.page_index else "solid"
            self.select_tab("sketch" if self._sketch_mode else back)
        self._keep_animation_tabs()  # (wave 7 animation)
        self._keep_form_tab()

    def set_animation_mode(self, on):
        """Fusion's ANIMATION workspace (animation_ui): its ANIMATION tab is the only one
        shown (the workspace button says ANIMATION); back to the tabs of whatever is shown
        after (the design's, or another workspace's when that was entered meanwhile).
        FISSION180 wave 7 (animation)."""
        if ANIMATION_TABS[0] not in self.tab_buttons or on == getattr(self, "_anim_mode", False):
            return
        self._anim_mode = on
        log("ribbon: animation mode %s" % ("on" if on else "off"))
        if on:
            self._keep_animation_tabs()
            return
        self._tabs_of_the_mode_left(ANIMATION_TABS)

    def _tabs_of_the_mode_left(self, gone):
        """The workspace whose tabs are `gone` was left (ANIMATION, RENDER)."""
        # the tabs as the mode that is left wants them: its own setter draws them again
        for tid in gone:
            self.tab_buttons[tid].setVisible(False)
        if getattr(self, "_drawing_mode", False):
            self._drawing_mode = False
            self.set_drawing_mode(True)
        elif getattr(self, "_cam_mode", False):
            self._cam_mode = False
            self.set_manufacture_mode(True)
        elif getattr(self, "_sim_mode", False):
            self._sim_mode = False
            self.set_simulation_mode(True)
        elif getattr(self, "_flat_mode", False):
            self._flat_mode = False
            self.set_flat_pattern_mode(True)
        else:
            for tid, button in self.tab_buttons.items():
                if tid == "sketch":
                    button.setVisible(self._sketch_mode)
                else:
                    button.setVisible(tid not in CONTEXTUAL)
            self.workspace.setText(tr("DESIGN ▾"))
            back = self._user_tab if self._user_tab in self.page_index else "solid"
            self.select_tab("sketch" if self._sketch_mode else back)
        self._keep_form_tab()

    def _keep_animation_tabs(self):
        """After any mode drew the tabs: in the ANIMATION workspace only its tab shows
        (a drawing's tab in front keeps DRAWING); outside it its tab is hidden."""
        on = getattr(self, "_anim_mode", False)
        drawing = getattr(self, "_drawing_mode", False)
        if "mesh_direct" in self.tab_buttons:  # (the modes draw every tab of the design's)
            self.tab_buttons["mesh_direct"].setVisible(
                self._mesh_direct_mode and not on and self.tab_buttons["mesh"].isVisibleTo(self)
            )
        for tid in ANIMATION_TABS:
            if tid in self.tab_buttons:
                self.tab_buttons[tid].setVisible(on and not drawing)
        self._keep_render_tabs()  # (track F)
        self._keep_generative_tabs()
        if not on or drawing or ANIMATION_TABS[0] not in self.tab_buttons:
            return
        for tid, button in self.tab_buttons.items():
            if tid not in ANIMATION_TABS:
                button.setVisible(False)
        self.workspace.setText(tr("ANIMATION ▾"))
        self.select_tab(ANIMATION_TABS[0])

    def set_render_mode(self, on):
        """Fusion's RENDER workspace (render_ui): its RENDER tab is the only one shown (the
        workspace button says RENDER); back to the tabs of whatever is shown after. Track F."""
        if RENDER_TABS[0] not in self.tab_buttons or on == getattr(self, "_render_mode", False):
            return
        self._render_mode = on
        log("ribbon: render mode %s" % ("on" if on else "off"))
        if on:
            self._keep_render_tabs()
        else:
            self._tabs_of_the_mode_left(RENDER_TABS)

    def set_generative_mode(self, on):
        """Fusion's GENERATIVE DESIGN workspace (generative_ui): its tab is the only one shown."""
        if GENERATIVE_TABS[0] not in self.tab_buttons or on == getattr(self, "_generative_mode", False):
            return
        self._generative_mode = on
        log("ribbon: generative design mode %s" % ("on" if on else "off"))
        if on:
            self._keep_generative_tabs()
        else:
            self._tabs_of_the_mode_left(GENERATIVE_TABS)

    def _keep_generative_tabs(self):
        """After any mode drew the tabs: in GENERATIVE DESIGN only its tab shows, elsewhere it is hidden."""
        on = getattr(self, "_generative_mode", False) and not getattr(self, "_drawing_mode", False)
        for tid, button in self.tab_buttons.items():
            if tid in GENERATIVE_TABS:
                button.setVisible(on)
            elif on:
                button.setVisible(False)
        if on and GENERATIVE_TABS[0] in self.tab_buttons:
            self.workspace.setText(tr("GENERATIVE ▾"))
            self.select_tab(GENERATIVE_TABS[0])

    def _keep_render_tabs(self):
        """After any mode drew the tabs: in the RENDER workspace only its tab shows (a
        drawing's tab in front keeps DRAWING); outside it its tab is hidden."""
        on = getattr(self, "_render_mode", False) and not getattr(self, "_drawing_mode", False)
        for tid, button in self.tab_buttons.items():
            if tid in RENDER_TABS:
                button.setVisible(on)
            elif on:
                button.setVisible(False)
        if on and RENDER_TABS[0] in self.tab_buttons:
            self.workspace.setText(tr("RENDER ▾"))
            self.select_tab(RENDER_TABS[0])
        self._keep_electronics_tabs()

    def set_electronics_mode(self, tab):
        """Fusion's Electronics (electronics_ui): `tab` (ELECTRONICS_TABS), the one of the window
        in front, is the only one shown; None: back to the tabs of whatever is shown after."""
        if tab is not None and tab not in self.tab_buttons or tab == getattr(self, "_elec_mode", None):
            return
        self._elec_mode = tab
        log("ribbon: electronics %s" % (tab or "off"))
        if tab:
            self._keep_electronics_tabs()
        else:
            self._tabs_of_the_mode_left(ELECTRONICS_TABS)

    def _keep_electronics_tabs(self):
        """After any mode drew the tabs: in the Electronics workspace the tab of its window in front
        alone (with a sketch open in the 3D PCB the SKETCH tab too); outside it its tabs are hidden."""
        on = getattr(self, "_elec_mode", None)
        if getattr(self, "_drawing_mode", False):
            on = None
        sketch = on == "elec_pcb3d" and self._sketch_mode
        for tid, button in self.tab_buttons.items():
            if tid in ELECTRONICS_TABS:
                button.setVisible(tid == on)
            elif on:
                button.setVisible(tid == "sketch" and sketch)
        if on:
            self.workspace.setText(tr("ELECTRONICS ▾"))
            self.select_tab("sketch" if sketch else on)

    def current_tab(self):
        for tid, button in self.tab_buttons.items():
            if button.isChecked():
                return tid
        return None

    def _refresh_title(self):
        try:
            if self.isVisible():
                self.doc_tabs.sync()
        except Exception as exc:
            warn("document tabs: %s" % exc)
        try:
            import FreeCAD as App

            doc = App.ActiveDocument
            text = ""
            if doc is not None:
                modified = Gui.ActiveDocument is not None and Gui.ActiveDocument.Modified
                text = doc.Label + ("*" if modified else "")
            if self.title.text() != text:
                self.title.setText(text)
        except Exception:
            pass
        self._out_of_date_ticks += 1
        if self._out_of_date_ticks % 3 == 0:  # every 2 s: it reads files' dates
            self.refresh_out_of_date()

    # The 700 ms ticks run only while the ribbon shows (it is hidden while FreeCAD's own
    # interface is on, and in VR): hidden, they woke the app 1.4 times a second to update a
    # title and tabs nobody saw and to read linked files' dates. Shown again, it catches up
    # at once. (A window only minimized keeps its ticks: Qt still counts it as shown.)
    def showEvent(self, event):
        super().showEvent(event)
        try:
            if not self._timer.isActive():
                self._timer.start()
                QtCore.QTimer.singleShot(0, self._catch_up)
        except Exception as exc:
            warn("ribbon ticks: %s" % exc)

    def hideEvent(self, event):
        super().hideEvent(event)
        try:
            if not self.isVisible():
                self._timer.stop()
        except Exception as exc:
            warn("ribbon ticks: %s" % exc)

    def _catch_up(self):
        """What the ticks missed while the ribbon was hidden: tabs, title, Out-of-Date."""
        try:
            self._refresh_title()
            self.refresh_out_of_date()
        except RuntimeError:
            pass  # (the ribbon was deleted meanwhile)
        except Exception as exc:
            warn("ribbon ticks: %s" % exc)

    def refresh_out_of_date(self):
        """Show the Out-of-Date button while the active design has something newer."""
        try:
            import FreeCAD as App

            from . import versions_ui

            items = versions_ui.out_of_date(App.ActiveDocument) if App.ActiveDocument else []
            if items and self.out_of_date.icon().isNull():
                self.out_of_date.setIcon(versions_ui.out_of_date_icon())
            self.out_of_date.setToolTip(
                tr("Out of date: {changes}. Click for Get Latest.", changes=tjoin("; ", [w for _k, _n, w in items]))
                if items
                else ""
            )
            self.out_of_date.setVisible(bool(items))
            seen = tuple((k, n) for k, n, _w in items)
            if seen != getattr(self, "_out_of_date_seen", ()):
                # an inserted design saved again (or taken): the browser's link icons follow
                self._out_of_date_seen = seen
                from . import browser_ui

                browser = browser_ui.widget()
                if browser is not None:
                    browser.refresh(force=True)
        except Exception as exc:
            warn("out of date: %s" % exc)

    def _out_of_date_menu(self):
        try:
            import FreeCAD as App

            from . import versions_ui

            menu = QtWidgets.QMenu(self.out_of_date)
            menu.setObjectName("Fission180OutOfDateMenu")
            versions_ui.out_of_date_menu(menu, App.ActiveDocument)
            menu.exec_(mirror.below(self.out_of_date, menu))
            self.refresh_out_of_date()
        except Exception as exc:
            warn("out of date: %s" % exc)
