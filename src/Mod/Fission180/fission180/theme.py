# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's look (dark, its own, or light like Fusion's default) and Fusion-like viewer
settings.

Dark colours were measured from screenshots of Fusion's stock dark theme
(docs/fission180/parity/ui-shell.md); the light ones follow Fusion's default white look
(Luca, 2026-10-19: "people like the blinding white of default fusion"), chosen in
Preferences > General > Look (Home's Preferences button). Everything changed here is
remembered and put back by restore(), so leaving Fission 180 returns FreeCAD exactly as it was.

The light look changes the app's style sheet, the style sheets Fission 180's panels set
themselves (written with the dark colours: translate() swaps them, a hook on setStyleSheet
does it as they are set), the icons' light strokes (ui_icon), the 3D view's background and
the sketch colours. Switching is live; a few icons of FreeCAD's own menus change at the next
start.
"""

import re

from . import log, ui_icon_path, undo_depth, warn

PREF = ("User parameter:BaseApp/Preferences/Mod/Fission180", "Theme")  # no-tr
# "neon": Neon Lights, the cyberpunk look (docs/fission180/neon-lights-design.md). Its colours
# come from neon_palette / neon_settings; Dark and Light below are untouched by it.
THEMES = ("dark", "light", "neon")

DARK = dict(
    chrome="#3b4453",  # ribbon, panels, timeline
    menu="#454f61",  # drop-down menus
    view="#2a2a2a",  # 3D view background
    text="#f5f5f5",
    text_dim="#c3cad4",
    disabled="#7d8593",
    hover="#56647a",
    active="#354a63",  # pressed / open group label
    line="#56606f",  # separators
    accent="#3fa9f5",
    field="#2f3540",  # text boxes
    button="#4a5568",
    header="#2f3643",
    alternate="#303030",  # every other row
    tree_hover="#3a4252",
    handle="#5d6778",  # scroll bars
    check="#2b313b",
    check_line="#8a94a3",
    marker="#e8e8e8",  # the timeline's history marker
    bright="#ffffff",
)
LIGHT = dict(
    chrome="#f0f2f5",
    menu="#ffffff",
    view="#f7f8fa",
    text="#1f2329",
    text_dim="#5b6573",
    disabled="#9aa3ae",
    hover="#dde5ef",
    active="#cde2f7",
    line="#c9ced6",
    accent="#3fa9f5",
    field="#ffffff",
    button="#e6eaf0",
    header="#e3e7ec",
    alternate="#f4f6f8",
    tree_hover="#e8eef5",
    handle="#b8bfc9",
    check="#ffffff",
    check_line="#8a94a3",
    marker="#3b4453",
    bright="#000000",
)

# The dark colours Fission 180's own panels write in their style sheets, and their light ones.
# White and black are never swapped (text on blue buttons, a drawing's paper).
_EXTRA = {
    "#343a46": "#e3e8ef",
    "#3b4250": "#d5dae1",
    "#2f3540": "#ffffff",
    "#b8c7d9": "#4a5a70",
    "#8cc4ff": "#1f6fbf",
    "#9aa4b1": "#5f6977",
    "#9aa4b2": "#5f6977",
    "#9aa4b5": "#5f6977",
    "#8a94a6": "#5f6977",
    "#9fb3c8": "#4f6378",
    "#b8c4d0": "#4f5b68",
    "#b9bec6": "#5f6977",
    "#9fb4cc": "#3d5f85",
    "#ff8a80": "#c62828",
    "#ef6f6c": "#c62828",
    "#ff6b6b": "#c62828",
    "#ff5c5c": "#c62828",
    "#ffb74d": "#a35f00",
    "#ffcc66": "#8a6100",
    "#9fe0a0": "#2e7d32",
    "#9fe0a8": "#2e7d32",
    "#7fd18b": "#2e7d32",
    "#63b3ff": "#1f78c8",
    "#4da3ff": "#1f78c8",
    "#5aa0e6": "#1f78c8",
    "#5a4a2a": "#fff1d6",
    "#dfe3e8": "#3b4453",
}
TO_LIGHT = dict(_EXTRA)
for _key, _dark in DARK.items():
    if _dark not in ("#ffffff", "#000000") and DARK[_key] != LIGHT[_key]:
        TO_LIGHT.setdefault(_dark, LIGHT[_key])
# ... and back: a panel made while the light look was on keeps light colours in its style
# (a light colour the dark look uses too is left alone: the light marker is the dark
# chrome #3b4453, and swapping it turned every dark panel light grey, the sketch palette
# on Luca's screen, 2026-10-19)
TO_DARK = {
    LIGHT[_key]: _dark
    for _key, _dark in DARK.items()
    if LIGHT[_key] != _dark
    and LIGHT[_key] not in ("#ffffff", "#000000")
    and LIGHT[_key] not in DARK.values()
    and LIGHT[_key] not in TO_LIGHT
}
_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


def current():
    """The look chosen in Preferences: "dark" (Fission 180's own), "light" or "neon"."""
    try:
        import FreeCAD as App

        name = App.ParamGet(PREF[0]).GetString(PREF[1], "dark")
    except Exception:
        name = "dark"
    return name if name in THEMES else "dark"


def is_light():
    return _state["name"] == "light"


def is_neon():
    return _state["name"] == "neon"


def name():
    """The look in use: "dark", "light" or "neon"."""
    return _state["name"]


def palette():
    """The colours of the look in use (theme.DARK's keys; Neon Lights adds its own)."""
    if is_neon():
        return _neon["palette"]
    return LIGHT if is_light() else DARK


def neon(role, otherwise):
    """`otherwise` as given unless Neon Lights is on; then the neon colour of `role` (a key of
    palette()). The way painted code gets a neon colour while Dark and Light keep their own
    literal values exactly."""
    if not is_neon() or _neon.get("normal"):
        return otherwise
    return _neon["palette"].get(role, otherwise)


def neon3d(rgb, role):
    """neon() for a 3D colour (r, g, b) in 0..1 (the normal colour while a save draws the
    preview picture, normal_look())."""
    if not is_neon() or _neon.get("normal"):
        return rgb
    value = _neon["palette"].get(role)
    if not value:
        return rgb
    from . import neon_palette

    return neon_palette.rgb01(value)


def normal_look(on):
    """While on, neon() and neon3d() give the normal colours (neon_view turns it on while a
    save draws the preview picture kept in the file)."""
    _neon["normal"] = bool(on)


def translate(text, light=None):
    """A style sheet in the colours of the look in use (written with the dark colours, or
    with the light or a neon palette's by a panel made while that look was on)."""
    if not text:
        return text
    if light is None and is_neon():
        table = _neon["to_neon"]
    elif is_light() if light is None else light:
        table = TO_LIGHT if not _neon["back_light"] else dict(TO_LIGHT, **_neon["back_light"])
    else:
        table = TO_DARK if not _neon["back_dark"] else dict(TO_DARK, **_neon["back_dark"])
    return _HEX.sub(lambda m: table.get(m.group(0).lower(), m.group(0)), text)


_state = {"name": "dark", "hook": None}
# Neon Lights: the palette in use, its translation table, and every neon colour used in this
# session with the dark colour it stands for (so a panel styled while neon was on comes back
# in Dark, Light or another preset; tests: test_neon_theme.py).
_neon = {"palette": {}, "to_neon": {}, "seen": {}, "back_dark": {}, "back_light": {}}
LISTENERS = ("form_ui", "sketch_mode", "shell", "home_ui", "neon_scene", "neon_shell_paint")  # modules whose theme_changed() runs on a switch
LISTENERS += ("neon_prefs_ui",)  # Neon Lights B10: the settings page
LISTENERS += ("electronics_canvas",)  # the schematic's and the board's picture
LISTENERS += ("data_panel_ui", "ai_panel_ui", "neon_qss_panels")  # Neon Lights B3: panels
# Colours that are the same in Dark and Light but turn into neon ones (white boxes with
# near-black text): literal -> palette key.
NEON_SWAP = {"#fafafa": "field", "#111111": "text"}


def _neon_palette():
    """The neon colours from the stored preset and a person's own colours."""
    from . import neon_palette

    try:
        from . import neon_settings

        r = neon_settings.current_roles()
    except Exception:
        r = neon_palette.roles(neon_palette.DEFAULT)
    return neon_palette.derive(r)


def _neon_tables(p):
    """Fill _neon for palette `p`: dark, light and earlier neon colours -> p."""
    from . import neon_palette

    dark_values = set(DARK.values())
    extra = neon_palette.extras(p, sorted(_EXTRA))
    seen = _neon["seen"]
    for key, dark in DARK.items():
        if dark not in ("#ffffff", "#000000"):
            seen[p[key]] = dark
    for dark_hex, value in extra.items():
        seen[value] = dark_hex
    to_neon = {}
    for key, dark in DARK.items():
        if dark not in ("#ffffff", "#000000"):
            to_neon[dark] = p[key]
    for dark_hex, value in extra.items():
        to_neon.setdefault(dark_hex, value)
    for key, light in LIGHT.items():
        if light not in ("#ffffff", "#000000") and light not in dark_values:
            to_neon.setdefault(light, p[key])
    for dark_hex, light in _EXTRA.items():
        if light not in dark_values and dark_hex in to_neon:
            to_neon.setdefault(light, to_neon[dark_hex])
    # Boxes that are white with near-black text in every look (the value boxes in the 3D
    # view): dark fields with light text in Neon Lights, each with its own exact way back.
    used = set(p.values()) | set(extra.values())
    for literal, key in NEON_SWAP.items():
        value = neon_palette._free(neon_palette.mix(p[key], p["primary"], 0.02), used)
        used.add(value)
        to_neon[literal] = value
        seen[value] = literal
    for old, dark in seen.items():
        if dark in to_neon:
            to_neon.setdefault(old, to_neon[dark])
    _neon["palette"] = p
    _neon["to_neon"] = to_neon
    _neon["back_dark"] = dict(seen)
    _neon["back_light"] = {
        old: TO_LIGHT.get(dark, dark) for old, dark in seen.items()
    }


def own_background(widget):
    """The background a panel's own style sheet gives it ("#Name { background: #..." for
    its object name), in the look in use; None if it gives none."""
    try:
        match = re.search(
            r"#%s\s*(?:,[^{]*)?\{[^}]*?background(?:-color)?\s*:\s*(#[0-9a-fA-F]{6})"
            % re.escape(widget.objectName()),
            widget.styleSheet() or "",
        )
        return match.group(1) if match else None
    except RuntimeError:
        return None


def _make_opaque(widget):
    """Undo what FreeCAD's overlay does to every widget in it but its own task boxes
    (Gui/OverlayWidgets.cpp, OverlayTabWidget::_setOverlayMode: WA_TranslucentBackground
    and WA_NoSystemBackground): on Windows a Fission 180 panel in the Tasks overlay came out
    white, or see-through on hover (Luca, 2026-10-19, the sketch palette)."""
    from PySide import QtCore, QtGui, QtWidgets

    try:
        colour = own_background(widget)
        for each in [widget] + widget.findChildren(QtWidgets.QWidget):
            each.setAttribute(QtCore.Qt.WA_TranslucentBackground, False)
            each.setAttribute(QtCore.Qt.WA_NoSystemBackground, False)
        if colour:
            palette = widget.palette()
            palette.setColor(QtGui.QPalette.Window, QtGui.QColor(colour))
            widget.setPalette(palette)
            widget.setAutoFillBackground(True)
        widget.update()
    except RuntimeError:
        pass


def in_overlay(widget):
    """Whether `widget` is inside one of FreeCAD's overlay panels (Gui::Overlay...)."""
    try:
        parent = widget.parentWidget()
        while parent is not None:
            if parent.metaObject().className().startswith("Gui::Overlay"):
                return True
            parent = parent.parentWidget()
    except RuntimeError:
        pass
    return False


def keep_opaque(widget):
    """Keep `widget` (and what is in it) opaque: FreeCAD's overlay applies its see-through
    settings again whenever it changes (hover, transparency, layout); each time it also
    re-parents the widgets (setWindowFlags), which is when this undoes them again."""
    from PySide import QtWidgets

    watch = _watch_class()(widget)
    for each in [widget] + widget.findChildren(QtWidgets.QWidget):
        each.installEventFilter(watch)
    _make_opaque(widget)
    return watch


_WATCH = []  # keep_opaque's event filter class, made on first use (Qt loads late here)


def _watch_class():
    """The class of keep_opaque's event filter. Made once, with its widget as an attribute:
    a class made inside keep_opaque (it used to be) kept every such panel's Python side
    alive for the rest of the session, as PySide never frees a reference loop that goes
    through a Qt class made in a function (E8-01)."""
    if not _WATCH:
        from PySide import QtCore

        class Watch(QtCore.QObject):
            def __init__(self, widget):
                super().__init__(widget)
                self.widget = widget

            def eventFilter(self, obj, event):
                try:
                    kind = event.type()
                    if kind == QtCore.QEvent.ChildAdded:
                        child = event.child()
                        if child is not None and child.isWidgetType():
                            child.installEventFilter(self)
                    if kind in (
                        QtCore.QEvent.ParentChange,
                        QtCore.QEvent.Show,
                        QtCore.QEvent.ChildAdded,
                    ):
                        widget = self.widget
                        QtCore.QTimer.singleShot(0, lambda: _make_opaque(widget))
                except RuntimeError:
                    pass
                return False

        _WATCH.append(Watch)
    return _WATCH[0]


class OwnBackground:
    """Mix-in for a panel (a QFrame) whose style sheet gives it a background: it paints
    that background itself and stays opaque (keep_opaque). On Luca's Windows such panels
    came out white, or see-through on hover, inside FreeCAD's Tasks overlay (the sketch
    palette): FreeCAD's overlay makes every widget in it translucent but its own task
    boxes."""

    def paintEvent(self, event):
        from PySide import QtCore

        if not getattr(self, "_sf_opaque", None):
            # only inside FreeCAD's overlay (a floating box, the sketch's dimension box,
            # sets its own window attributes and must keep them); looked at again on later
            # paints, as a panel can be painted once before it is in the overlay
            self._sf_opaque = keep_opaque(self) if in_overlay(self) else False
        elif self.testAttribute(QtCore.Qt.WA_TranslucentBackground):
            # the overlay made it see-through again without re-parenting it (its hover and
            # transparency changes): opaque again once this paint is done (the Text panel's
            # boxes were see-through, Luca 2026-10-27)
            if not getattr(self, "_sf_reopaque", False):
                self._sf_reopaque = True

                def again(widget=self):
                    try:
                        widget._sf_reopaque = False
                    except RuntimeError:
                        return
                    _make_opaque(widget)

                QtCore.QTimer.singleShot(0, again)
        colour = own_background(self)
        if colour:
            from PySide import QtGui

            painter = QtGui.QPainter(self)
            try:
                painter.fillRect(self.rect(), QtGui.QColor(colour))
            finally:
                painter.end()
        super().paintEvent(event)


def _use(name):
    """The module's colours (CHROME, TEXT...: read by the panels) for the look `name`."""
    global CHROME, MENU, VIEW, TEXT, TEXT_DIM, TEXT_DISABLED, HOVER, ACTIVE, LINE, ACCENT, FIELD
    global QSS
    _state["name"] = name if name in THEMES else "dark"
    if _state["name"] == "neon":
        try:
            p = _neon_palette()
            _neon_tables(p)
        except Exception as exc:
            warn("theme: Neon Lights colours: %s" % exc)
            _state["name"] = "dark"
    if _state["name"] == "neon":
        p = _neon["palette"]
    else:
        p = LIGHT if _state["name"] == "light" else DARK
    CHROME, MENU, VIEW, TEXT = p["chrome"], p["menu"], p["view"], p["text"]
    TEXT_DIM, TEXT_DISABLED, HOVER = p["text_dim"], p["disabled"], p["hover"]
    ACTIVE, LINE, ACCENT, FIELD = p["active"], p["line"], p["accent"], p["field"]
    if _state["name"] == "neon":
        try:
            from . import neon_style

            QSS = neon_style.qss(p)
            return
        except Exception as exc:
            warn("theme: Neon Lights style: %s" % exc)
    QSS = _QSS.format(**p).replace("CHECK_ICON", ui_icon_path("palette_check").replace("\\", "/"))


_QSS = """
QMainWindow, QMainWindow > QWidget {{ background: {chrome}; color: {text}; }}
QWidget {{ color: {text}; }}
QToolTip {{ background: {menu}; color: {text}; border: 1px solid {line}; padding: 4px 6px; }}

QMenuBar {{ background: {chrome}; color: {text}; }}
QMenuBar::item:selected {{ background: {hover}; }}
QMenu {{ background: {menu}; color: {text}; border: 1px solid {line}; padding: 3px 0px; }}
QMenu::item {{ padding: 4px 26px 4px 8px; }}
QMenu::item:selected {{ background: {hover}; }}
QMenu::item:disabled {{ color: {disabled}; }}
QMenu::separator {{ height: 1px; background: {text_dim}; margin: 3px 4px; }}
QMenu::icon {{ padding-left: 6px; }}

QDockWidget {{ color: {text}; titlebar-close-icon: none; }}
QDockWidget::title {{ background: {chrome}; padding: 6px 8px; text-align: left; }}
QTreeView, QTreeWidget, QListView, QListWidget, QTableView {{
    background: {view}; color: {text}; border: none; alternate-background-color: {alternate};
    selection-background-color: {hover}; selection-color: {text}; }}
QTreeView::item:hover {{ background: {tree_hover}; }}
QHeaderView::section {{ background: {chrome}; color: {text}; border: none; padding: 4px; }}

QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: {chrome}; color: {text_dim}; padding: 6px 14px; border: none; }}
QTabBar::tab:selected {{ color: {text}; border-bottom: 2px solid {text}; }}
QTabBar::tab:hover {{ color: {text}; }}

QStatusBar {{ background: {chrome}; color: {text_dim}; }}
QScrollBar:vertical, QScrollBar:horizontal {{ background: {chrome}; border: none; width: 10px; height: 10px; }}
QScrollBar::handle {{ background: {handle}; border-radius: 4px; min-height: 24px; min-width: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QAbstractSpinBox, QTextEdit, QPlainTextEdit {{
    background: {field}; color: {text}; border: 1px solid {line}; border-radius: 2px; padding: 2px 4px;
    selection-background-color: {accent}; }}
QComboBox QAbstractItemView {{ background: {menu}; color: {text}; selection-background-color: {hover}; }}
QPushButton {{ background: {button}; color: {text}; border: 1px solid {line}; border-radius: 2px;
    padding: 4px 14px; }}
QPushButton:hover {{ background: {hover}; }}
QPushButton:default {{ border: 1px solid {accent}; }}
/* Every dialog has the theme's ground. A dialog made as a child of the main window had it
   already (the rule at the top); one made without a parent (FreeCAD's SVG importer's
   question, add-ons' boxes) kept the system's light ground under the theme's light text:
   "white on a white background" (book parity report). */
QDialog, QMessageBox, QInputDialog {{ background: {chrome}; color: {text}; }}
/* A plain tool button in a dialog (Parameters' "+" and "-", Save's "..."): without a rule it
   kept the system's light button under the theme's light text, a blank white square (book
   parity report, bug 1). The bars with rules of their own (the ribbon, the timeline, the
   navigation bar, a command dialog's rows) are named further down and win. */
QDialog QToolButton {{ background: {button}; color: {text}; border: 1px solid {line};
    border-radius: 2px; padding: 2px 6px; }}
QDialog QToolButton:hover {{ background: {hover}; }}
QDialog QToolButton:pressed, QDialog QToolButton:checked {{ background: {active}; }}
QDialog QToolButton:disabled {{ color: {disabled}; }}
QDialog QToolButton[autoRaise="true"] {{ background: transparent; border: none; }}
QDialog QToolButton[autoRaise="true"]:hover {{ background: {hover}; }}
QCheckBox, QRadioButton, QLabel, QGroupBox {{ color: {text}; background: transparent; }}
/* An unticked box must be visible on the dark panels (it was only visible once ticked) */
QCheckBox::indicator {{ width: 13px; height: 13px; border: 1px solid {check_line}; border-radius: 2px;
    background: {check}; }}
QCheckBox::indicator:hover {{ border-color: {accent}; }}
QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent};
    image: url(CHECK_ICON); }}
QCheckBox::indicator:disabled {{ background: {chrome}; border-color: {handle}; }}
QGroupBox {{ border: 1px solid {line}; margin-top: 8px; padding-top: 6px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 6px; padding: 0 3px; }}

/* FreeCAD task panels (command dialogs, the sketch's side panel) */
/* The Tasks area's own scroll box: no frame. FreeCAD keeps the empty Tasks area over the 3D
   view after a dialog closes, and its 1-pixel frame stayed there as a thin outline (Luca,
   2026-11-06, on Linux); Fission 180's dialogs have frames of their own. */
Gui--TaskView--TaskView > QScrollArea {{ border: none; background: transparent; }}
QSint--ActionPanel, QSint--ActionPanel QScrollArea, QSint--ActionPanel QScrollArea > QWidget > QWidget {{
    background: {chrome}; }}
QSint--ActionGroup {{ background: {chrome}; }}
QSint--ActionGroup QFrame[class="header"] {{ background: {header}; border: 1px solid {line};
    border-top-left-radius: 2px; border-top-right-radius: 2px; }}
QSint--ActionGroup QToolButton[class="header"] {{ color: {text}; font-weight: bold; text-align: left;
    border: none; background: transparent; }}
QSint--ActionGroup QFrame[class="header"] QLabel {{ color: {text}; background: transparent; }}
QSint--ActionGroup QFrame[class="content"] {{ background: {chrome}; border: 1px solid {line};
    border-top: none; }}
QSint--ActionGroup QFrame[class="content"] QTreeView, QSint--ActionGroup QFrame[class="content"] QListView,
QSint--ActionGroup QFrame[class="content"] QTableView {{ background: {field}; }}
QSint--ActionGroup QFrame[class="content"] QToolButton {{ background: {button}; color: {text};
    border: 1px solid {line}; border-radius: 2px; padding: 1px; min-height: 16px; }}
QSint--ActionGroup QFrame[class="content"] QToolButton:checked {{ background: {active}; border-color: {accent}; }}
QSint--ActionGroup QFrame[class="content"] QToolButton:hover {{ background: {hover}; }}
QSint--ActionGroup QFrame[class="separator"] {{ background: transparent; }}

/* Fission 180 ribbon */
#Fission180Ribbon {{ background: {chrome}; border: none; }}
#Fission180Ribbon QToolButton {{ background: transparent; border: none; color: {text}; }}
#Fission180Ribbon QToolButton:hover {{ background: {hover}; border-radius: 2px; }}
#Fission180Ribbon QToolButton:pressed {{ background: {active}; }}
#Fission180Ribbon QToolButton:disabled {{ color: {disabled}; }}
#Fission180Ribbon QToolButton[role="tab"] {{ color: {text}; padding: 3px 18px 4px 18px; font-size: 13px;
    letter-spacing: 0.5px; border-bottom: 2px solid transparent; }}
#Fission180Ribbon QToolButton[role="tab"]:checked {{ border-bottom: 2px solid {text}; }}
#Fission180Ribbon QToolButton[role="tab"]:hover {{ background: transparent; color: {bright}; }}
#Fission180Ribbon QToolButton[role="group"] {{ color: {text_dim}; font-size: 12px; letter-spacing: 0.5px;
    padding: 1px 6px; }}
#Fission180Ribbon QToolButton[role="group"]:hover, #Fission180Ribbon QToolButton[role="group"]:pressed,
#Fission180Ribbon QToolButton[role="group"][open="true"] {{ background: {active}; color: {text}; }}
#Fission180Ribbon QToolButton[role="workspace"] {{ border: 1px solid {line}; border-radius: 3px;
    font-weight: bold; font-size: 12px; padding: 4px 10px; }}
#Fission180Ribbon QFrame[role="separator"] {{ background: {line}; }}
#Fission180Ribbon QLabel[role="document"] {{ color: {text}; font-size: 13px; }}
#Fission180Ribbon QWidget[role="docbar"] {{ background: {chrome}; border-bottom: 1px solid {header}; }}

/* browser */
#Fission180Browser {{ font-size: 13px; background: {view}; }}
#Fission180Browser::item {{ height: 26px; }}
#Fission180Browser::item:selected {{ background: {hover}; }}

/* timeline and navigation bar */
#Fission180Timeline, #Fission180Timeline QWidget {{ background: {chrome}; }}
#Fission180Timeline QToolButton {{ background: transparent; border: none; border-radius: 2px; padding: 2px; }}
#Fission180Timeline QToolButton:hover {{ background: {hover}; }}
#Fission180Timeline QToolButton[state="tip"] {{ background: {active}; }}
#Fission180Timeline QFrame[role="marker"] {{ background: {marker}; border-radius: 1px; }}
#Fission180NavBar {{ background: {chrome}; border-radius: 3px; }}
#Fission180NavBar QToolButton {{ background: transparent; border: none; padding: 3px; }}
#Fission180NavBar QToolButton:hover {{ background: {hover}; border-radius: 2px; }}
"""
CHROME = MENU = VIEW = TEXT = TEXT_DIM = TEXT_DISABLED = HOVER = ACTIVE = LINE = ACCENT = ""
FIELD = QSS = ""
_use(current())

_VIEW_PARAMS = "User parameter:BaseApp/Preferences/View"  # no-tr


def _rgba(hex_color):
    """'#2a2a2a' -> FreeCAD's packed RRGGBBAA unsigned colour."""
    value = int(hex_color.lstrip("#"), 16)
    return (value << 8) | 0xFF


_NAVICUBE_PARAMS = "User parameter:BaseApp/Preferences/NaviCube"  # no-tr
_TECHDRAW_COLORS = "User parameter:BaseApp/Preferences/Mod/TechDraw/Colors"  # no-tr

# (parameter group, kind, name, Fission 180 value). Fusion: flat dark background; middle
# button pans, Shift+middle orbits, wheel zooms at the cursor (FreeCAD's "Revit" style);
# the orbit is Fusion's Constrained Orbit: it turns about the up axis and tilts, never
# rolls (FreeCAD's "Free Turntable", 2; FreeCAD 1.1's default "Rounded Arcball", 4, rolls
# the model off axis). OrbitStyle comes after NavigationStyle: a new style re-reads it.
# The Orbit drop-down of the navigation bar (orbit_ui.py) may change OrbitStyle to the
# Free orbit afterwards; the user's own value kept here still comes back.
# FreeCAD's orbit turns about the middle of the window (RotationMode 0); orbit_ui.py makes that
# Fusion's pivot (the design's middle, the point under the pointer, or a centre a person set)
# and draws its green dot; FreeCAD's red dot stays hidden.
# FreeCAD's own cube (the NaviCube) is hidden: Fission 180 draws Fusion's ViewCube itself
# (viewcube_ui.py). Its colours below only matter if someone turns it back on.
# A light ViewCube with dark labels and a blue hover.
VIEWER_SETTINGS = [
    (_VIEW_PARAMS, "Bool", "Gradient", False),
    (_VIEW_PARAMS, "Bool", "RadialGradient", False),
    (_VIEW_PARAMS, "Unsigned", "BackgroundColor", _rgba(VIEW)),  # (set_theme updates it)
    (_VIEW_PARAMS, "String", "NavigationStyle", "Gui::RevitNavigationStyle"),
    (_VIEW_PARAMS, "Int", "OrbitStyle", 2),
    (_VIEW_PARAMS, "Int", "RotationMode", 0),
    (_VIEW_PARAMS, "Bool", "ShowRotationCenter", False),
    (_VIEW_PARAMS, "Bool", "ZoomAtCursor", True),
    (_VIEW_PARAMS, "Bool", "ShowNaviCube", False),
    # FreeCAD's own long-press "Clarify Selection" menu is off: Fission 180 shows Fusion's
    # Select Other list on a long press instead (selection_ui.py).
    (_VIEW_PARAMS, "Bool", "EnableLongPressClarifySelection", False),
    (_NAVICUBE_PARAMS, "Unsigned", "BaseColor", (0xF0F0F0 << 8) | 0xE6),
    (_NAVICUBE_PARAMS, "Unsigned", "EmphaseColor", _rgba("#4a4f57")),
    (_NAVICUBE_PARAMS, "Unsigned", "HiliteColor", _rgba("#6fb7f0")),
    # Components (Fusion): every component has its own Body1, and Create Components from
    # Bodies names the component after its body. FreeCAD would rename the second "Body1"
    # to "Body1001" unless duplicate labels are allowed (its own tree copes with them).
    ("User parameter:BaseApp/Preferences/Document", "Bool", "DuplicateLabels", True),  # no-tr
    # Drawings (drawing_ui.py): opening a drawing keeps Fission 180's window; FreeCAD would
    # switch to its TechDraw workbench and turn the Fission 180 interface off.
    ("User parameter:BaseApp/Preferences/Mod/TechDraw/General", "Bool", "SwitchToWB", False),  # no-tr
    # A drawing's sheet is white, like the paper it is printed on (Fusion), and so are the
    # cut faces under a section's hatching; FreeCAD's light theme makes both grey, and the
    # grey went into the exported PDF as well.
    (_TECHDRAW_COLORS, "Unsigned", "PageColor", _rgba("#ffffff")),
    (_TECHDRAW_COLORS, "Unsigned", "FaceColor", _rgba("#ffffff")),
    # Joints (joints.py): Fission 180 solves the assembly itself (nested components, free
    # groups of jointed parts held while solving). FreeCAD's own solve on every recompute
    # knows neither and would move a nested component to the wrong place.
    ("User parameter:BaseApp/Preferences/Mod/Assembly", "Bool", "SolveOnRecompute", False),  # no-tr
    # A dimension's tolerances (drawing_annot.py) at 0.7 of its text, not half: Fusion
    # writes them nearly as large as the value, so they stay readable on paper.
    ("User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions", "Float", "TolSizeAdjust", 0.7),  # no-tr
]

# Kept and given back like VIEWER_SETTINGS, but no part of the look (theme_identity compares
# that list). Undo goes back a whole session's work, as in Fusion: FreeCAD keeps 20 steps, a
# small part's worth (a design takes the number when it is made or opened; without a window:
# undo_depth.install).
DOCUMENT_SETTINGS = [
    ("User parameter:BaseApp/Preferences/Document", "Int", "MaxUndoSize", undo_depth.STEPS),  # no-tr
]

_saved_qss = None

# The user's own values of VIEWER_SETTINGS, kept until Fission 180 is switched off. In
# FreeCAD's preferences, not in memory: FreeCAD saves its preferences when it quits, so
# quitting while Fission 180 was on left Fission 180's values as "the user's", and memory alone
# then restored Fission 180's values the next time (FreeCAD's own cube never came back).
BACKUP = "User parameter:BaseApp/Preferences/Mod/Fission180/ViewerBackup"  # no-tr
_ABSENT = "absent"  # the user had never set it: removed again, FreeCAD's default applies


def _backup_key(path, name):
    return "%s.%s" % (path.split("Preferences/")[-1].replace("/", "."), name)


def _encode(kind, value):
    if kind == "Bool":
        return "=1" if value else "=0"
    return "=%s" % value


def _decode(kind, text):
    text = text[1:]
    if kind == "Bool":
        return text == "1"
    if kind in ("Int", "Unsigned"):
        return int(text)
    if kind == "Float":
        return float(text)
    return text


def keep_and_set(settings, backup_path=BACKUP):
    """Set Fission 180's values of `settings` [(path, kind, name, value)], after keeping the
    user's own values in FreeCAD's preferences under `backup_path` (a value kept from a
    session that ended with Fission 180 on is the user's and stays)."""
    import FreeCAD as App

    backup = App.ParamGet(backup_path)
    saved = backup.GetStrings()
    for path, kind, name, _ in settings:
        key = _backup_key(path, name)
        if key in saved:
            continue  # kept from a session that ended with Fission 180 on: the user's value
        try:
            group = App.ParamGet(path)
            # Whether the user had set it at all: if not, give_back() removes it again so
            # FreeCAD falls back to its own default (not to 0/False).
            if name in getattr(group, "Get" + kind + "s")():
                backup.SetString(key, _encode(kind, getattr(group, "Get" + kind)(name)))
            else:
                backup.SetString(key, _ABSENT)
        except Exception as exc:
            warn("cannot keep %s: %s" % (name, exc))
    for path, kind, name, value in settings:
        try:
            getattr(App.ParamGet(path), "Set" + kind)(name, value)
        except Exception as exc:
            warn("cannot set %s: %s" % (name, exc))


def give_back(settings, backup_path=BACKUP):
    """Put back the user's own values kept by keep_and_set (nothing when none is kept)."""
    import FreeCAD as App

    backup = App.ParamGet(backup_path)
    saved = backup.GetStrings()
    for path, kind, name, _ in settings:
        key = _backup_key(path, name)
        if key not in saved:
            continue
        try:
            text = backup.GetString(key)
            group = App.ParamGet(path)
            if text == _ABSENT:
                getattr(group, "Rem" + kind)(name)
            else:
                getattr(group, "Set" + kind)(name, _decode(kind, text))
            backup.RemString(key)
        except Exception as exc:
            warn("cannot give back %s: %s" % (name, exc))


def _install_hook():
    """Style sheets Fission 180's panels set (with the dark colours) come out in the colours of
    the look in use; the original is kept on the widget (property fission180Qss) for a later
    switch. Only Python callers pass here: FreeCAD's own widgets follow the app's style."""
    from PySide import QtWidgets

    if _state["hook"] is not None:
        return
    original = QtWidgets.QWidget.setStyleSheet

    def set_style_sheet(widget, text):
        try:
            if text and "#" in text:
                widget.setProperty("fission180Qss", text)
                text = translate(text)
        except Exception:
            pass
        try:
            # Qt re-styles and repaints a shown widget on every call, even with the same text
            # (panels refresh on every drag step or timer tick): left out when the widget
            # already has exactly this style sheet (in the colours of the look in use).
            if widget.styleSheet() == text:
                return None
        except Exception:
            pass
        return original(widget, text)

    QtWidgets.QWidget.setStyleSheet = set_style_sheet
    _state["hook"] = original


def set_style(widget, text):
    """widget.setStyleSheet(text), left out when the widget already has exactly what that call
    would give it (the same style sheet, in the colours of the look in use, and the same
    original kept for a switch): Qt re-styles and repaints a shown widget on every call, even
    with the same text, and some panels refresh on every drag step."""
    try:
        coloured = bool(text) and "#" in text
        hooked = coloured and _state["hook"] is not None  # (what set_style_sheet does)
        if widget.styleSheet() == (translate(text) if hooked else text) and (
            not hooked or widget.property("fission180Qss") == text
        ):
            return
    except Exception:
        pass
    widget.setStyleSheet(text)


def _remove_hook():
    from PySide import QtWidgets

    if _state["hook"] is not None:
        QtWidgets.QWidget.setStyleSheet = _state["hook"]
        _state["hook"] = None


def _restyle_widgets():
    """Every panel Fission 180 styled, in the colours of the look in use."""
    from PySide import QtWidgets

    from .layout_items import is_widget

    original = _state["hook"] or QtWidgets.QWidget.setStyleSheet
    for widget in QtWidgets.QApplication.allWidgets():
        try:
            if not is_widget(widget):  # (a layout item's Python object: layout_items.py)
                continue
            text = widget.property("fission180Qss")
            if text:
                original(widget, translate(text))
        except RuntimeError:
            pass


def _view_background():
    """The 3D view's background for the look in use (open views follow FreeCAD's setting)."""
    import FreeCAD as App

    value = _rgba(VIEW)
    for i, entry in enumerate(VIEWER_SETTINGS):
        if entry[2] == "BackgroundColor":
            VIEWER_SETTINGS[i] = (entry[0], entry[1], entry[2], value)
    App.ParamGet(_VIEW_PARAMS).SetUnsigned("BackgroundColor", value)


def _neon_part(action):
    """neon.enable() / disable() / refresh(), never raising."""
    try:
        from . import neon as neon_parts

        getattr(neon_parts, action)()
    except Exception as exc:
        warn("theme: Neon Lights %s: %s" % (action, exc))


def _restyle_all():
    """The app's style, every styled panel, icons, the 3D view and the listeners in the
    colours of the look in use."""
    try:
        from PySide import QtWidgets

        from . import _ICON_CACHE

        _ICON_CACHE.clear()
        QtWidgets.QApplication.instance().setStyleSheet(QSS)
        _restyle_widgets()
        _view_background()
    except Exception as exc:
        warn("theme: %s" % exc)
    for step in LISTENERS:
        try:
            module = __import__("fission180." + step, fromlist=["x"])
            getattr(module, "theme_changed", lambda: None)()
        except Exception as exc:
            warn("theme: %s: %s" % (step, exc))


def set_theme(name):
    """Switch Fission 180's look now (Preferences > General > Look): colours, panels, icons,
    3D view, sketch colours. Returns the look in use."""
    import FreeCAD as App

    was_neon = is_neon()
    to_neon = (name if name in THEMES else "dark") == "neon"
    if to_neon and not was_neon:
        _state["dock_sizes"] = _dock_sizes()  # put back when leaving Neon Lights
    leaving = None
    if was_neon and not to_neon:
        leaving = _docks_neon_widened()
    App.ParamGet(PREF[0]).SetString(PREF[1], name if name in THEMES else "dark")
    if was_neon and current() != "neon":
        _neon_part("disable")  # Neon Lights' own parts go before the look changes
    _use(current())
    _restyle_all()
    if is_neon() and not was_neon:
        _state["switched"] = True  # switched to it during the run: no boot screen (neon_boot)
        _neon_part("enable")
    if leaving:
        _later(lambda: _resize_docks(leaving))
    log("look: %s" % _state["name"])
    return _state["name"]


# -- the panels beside the 3D view keep their size through Neon Lights -------------------------
# Neon's wider font makes a docked panel need more room (the Data Panel: 292 -> 298 pixels), and
# Qt widens the dock; back in Dark it kept the Neon width (neon_panels on CI, 2026-11-21).
def _main_window():
    try:
        import FreeCADGui as Gui

        return Gui.getMainWindow()
    except Exception:
        return None


def _dock_side(main, dock):
    """(orientation, size, least size) of a docked, visible panel along the side it grows on;
    None for a floating or hidden one."""
    from PySide import QtCore

    if dock.isFloating() or not dock.isVisible():
        return None
    area = main.dockWidgetArea(dock)
    if area in (QtCore.Qt.LeftDockWidgetArea, QtCore.Qt.RightDockWidgetArea):
        return QtCore.Qt.Horizontal, dock.width(), dock.minimumWidth()
    if area in (QtCore.Qt.TopDockWidgetArea, QtCore.Qt.BottomDockWidgetArea):
        return QtCore.Qt.Vertical, dock.height(), dock.minimumHeight()
    return None


def _dock_sizes():
    """{dock: (size, least size)} of the docked panels now (before Neon Lights)."""
    out = {}
    try:
        from PySide import QtWidgets

        main = _main_window()
        if main is None:
            return out
        for dock in main.findChildren(QtWidgets.QDockWidget):
            side = _dock_side(main, dock)
            if side is not None:
                out[dock] = side[1:]
    except Exception as exc:
        warn("theme: panel sizes: %s" % exc)
    return out


def _docks_neon_widened():
    """[(dock, orientation, size, least size)] from before Neon Lights of the panels it made
    bigger, while it is still on: a panel at no more than the size Neon needed (its old size or
    Neon's least one) grew only because of Neon; one a person made bigger keeps its size."""
    out = []
    try:
        from PySide import QtCore

        main = _main_window()
        kept = _state.pop("dock_sizes", None) or {}
        for dock, (before, least_before) in kept.items():
            try:
                side = _dock_side(main, dock)
            except RuntimeError:
                continue  # (the panel was closed for good)
            if side is None:
                continue
            orientation, now, least = side
            hint = dock.minimumSizeHint()
            least = max(least, hint.width() if orientation == QtCore.Qt.Horizontal else hint.height())
            if before < now <= max(before, least):
                out.append((dock, orientation, before, least_before))
    except Exception as exc:
        warn("theme: panel sizes: %s" % exc)
    return out


def _later(action):
    try:
        from PySide import QtCore

        QtCore.QTimer.singleShot(0, action)
    except Exception as exc:
        warn("theme: %s" % exc)


def _resize_docks(docks):
    """The panels Neon Lights widened back at their size from before it (after the new look's
    style is in place, so they may be that small again)."""
    try:
        from PySide import QtCore

        main = _main_window()
        if main is None:
            return
        for dock, orientation, size, least in docks:
            try:
                if not dock.isFloating() and dock.isVisible():
                    # Neon's wider content raised the dock's least size (Data Panel: 292 ->
                    # 298), and nothing lowers it again: the one it had before
                    if orientation == QtCore.Qt.Horizontal and dock.minimumWidth() > least:
                        dock.setMinimumWidth(least)
                    elif orientation == QtCore.Qt.Vertical and dock.minimumHeight() > least:
                        dock.setMinimumHeight(least)
                    main.resizeDocks([dock], [size], orientation)
            except RuntimeError:
                pass
    except Exception as exc:
        warn("theme: panel sizes: %s" % exc)


def refresh_neon():
    """Neon Lights' colours changed (preset, a person's own colours) while it is on: the
    whole window again in the new colours."""
    if not is_neon():
        return
    _use("neon")
    _restyle_all()
    _neon_part("refresh")
    log("look: neon colours changed")


def apply():
    global _saved_qss
    _use(current())
    try:
        from PySide import QtWidgets

        app = QtWidgets.QApplication.instance()
        if _saved_qss is None:
            _saved_qss = app.styleSheet()
        _install_hook()
        app.setStyleSheet(QSS)
    except Exception as exc:
        warn("theme: could not apply stylesheet: %s" % exc)
    try:
        _view_background_entry()
        keep_and_set(VIEWER_SETTINGS)
        keep_and_set(DOCUMENT_SETTINGS)
    except Exception as exc:
        warn("theme: could not apply viewer settings: %s" % exc)
    try:
        # The remembered orbit choice (Constrained or Free) replaces the OrbitStyle above;
        # the user's own value is already kept.
        from . import orbit_ui

        orbit_ui.apply_mode()
    except Exception as exc:
        warn("theme: could not apply the orbit choice: %s" % exc)
    if is_neon():
        _neon_part("enable")
    log("theme applied")


def _view_background_entry():
    for i, entry in enumerate(VIEWER_SETTINGS):
        if entry[2] == "BackgroundColor":
            VIEWER_SETTINGS[i] = (entry[0], entry[1], entry[2], _rgba(VIEW))


def restore():
    global _saved_qss
    if is_neon():
        _neon_part("disable")
    try:
        _remove_hook()
    except Exception as exc:
        warn("theme: %s" % exc)
    try:
        from PySide import QtWidgets

        if _saved_qss is not None:
            QtWidgets.QApplication.instance().setStyleSheet(_saved_qss)
            _saved_qss = None
    except Exception as exc:
        warn("theme: could not restore stylesheet: %s" % exc)
    try:
        give_back(VIEWER_SETTINGS)
        give_back(DOCUMENT_SETTINGS)
    except Exception as exc:
        warn("theme: could not restore viewer settings: %s" % exc)
