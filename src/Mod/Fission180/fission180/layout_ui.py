# SPDX-License-Identifier: LGPL-2.1-or-later
"""File > View: show or hide the browser, the timeline, the navigation bar, the ViewCube, the
Data Panel and the text commands, Reset to Default Layout, Enter Full Screen; File > Upload.

Each entry is ticked while its part shows (ribbon_config.FILE_VIEW_MENU). On Home and in a
drawing some parts are away whatever is ticked: what is chosen there counts once a design is in
front again. The navigation bar and the ViewCube stay as chosen at the next start; the browser and
the timeline are back then, as always."""

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, log, mirror, ui_icon_path, warn
from .compat import QtCore, QtWidgets
from .i18n import tr

CONSOLE = "Python console"  # no-tr (FreeCAD's panel where commands are typed (Fusion: Text Commands))
BROWSER_WIDTH = 260
_STATE = {"window": None}


def _dock(name):
    return Gui.getMainWindow().findChild(QtWidgets.QDockWidget, name)


def _home():
    from . import home_ui

    return home_ui if home_ui.is_active() else None


# -- the parts of the window ---------------------------------------------------------------------
def browser_shown():
    from . import browser_ui, home_ui

    dock = browser_ui._state.get("dock")
    if _home() is not None:  # (Home hides it: does it come back on a design?)
        return bool(home_ui._state.get("browser_hidden"))
    return dock is not None and not dock.isHidden()


def show_browser(on):
    from . import browser_ui

    home = _home()
    if home is not None:
        home._state["browser_hidden"] = on
    elif on:
        browser_ui.show()
    else:
        browser_ui._state["dock"].hide()


def timeline_shown():
    from . import timeline_ui

    if timeline_ui.held():
        return timeline_ui._SHOW_AFTER[0]
    return not timeline_ui._ensure_dock().isHidden()


def show_timeline(on):
    from . import timeline_ui

    if not on and timeline_ui.held():
        timeline_ui._SHOW_AFTER[0] = False
    elif on:
        timeline_ui.show()
    else:
        timeline_ui.hide()


def navigation_bar_shown():
    from . import navbar_ui

    return navbar_ui.wanted()


def show_navigation_bar(on):
    from . import navbar_ui

    navbar_ui.want(on)


def viewcube_shown():
    from . import viewcube_ui

    return viewcube_ui._state["shown"]


def show_viewcube(on):
    from . import viewcube_ui

    if viewcube_ui._state["shown"] != on:
        viewcube_ui.toggle()


def data_panel_shown():
    from . import versions_ui

    return versions_ui.panel_visible()


def text_commands_shown():
    dock = _dock(CONSOLE)
    return dock is not None and not dock.isHidden()


def show_text_commands(on):
    dock = _dock(CONSOLE)
    if dock is None:
        commands.tell(tr("The text commands panel could not be found."))
        return
    if not on:
        dock.hide()
        return
    dock.show()
    dock.raise_()
    for field in dock.findChildren(QtWidgets.QPlainTextEdit):
        field.setFocus()  # (typing goes there at once)
        break


def reset():
    """Reset to Default Layout: every part in its place, as Fission 180 starts."""
    from . import browser_ui, dialog_place, versions_ui

    dialog_place.reset()
    if versions_ui.panel_visible():
        versions_ui.hide_panel()
    show_text_commands(False)
    show_browser(True)
    main, dock = Gui.getMainWindow(), browser_ui._state.get("dock")
    if dock is not None:
        dock.setFloating(False)
        area = mirror.side(QtCore.Qt.LeftDockWidgetArea)
        if main.dockWidgetArea(dock) != area:
            main.addDockWidget(area, dock)
        main.resizeDocks([dock], [BROWSER_WIDTH], QtCore.Qt.Horizontal)
    show_timeline(True)
    from . import timeline_ui

    # (a taller panel beside it, the text commands, left it tall)
    main.resizeDocks([timeline_ui._ensure_dock()], [1], QtCore.Qt.Vertical)
    show_navigation_bar(True)
    show_viewcube(True)
    log("the window's layout is Fission 180's own again")


# -- full screen -----------------------------------------------------------------------------------
def full_screen():
    return Gui.getMainWindow().isFullScreen()


def toggle_full_screen():
    main = Gui.getMainWindow()
    if main.isFullScreen():
        was, _STATE["window"] = _STATE["window"], None
        if was is None or was & QtCore.Qt.WindowMaximized:
            main.showMaximized()
        else:
            main.showNormal()
        return
    from . import titlebar_win

    _STATE["window"] = main.windowState()
    main.showFullScreen()
    titlebar_win.full_screen_border(main)  # (Windows: menus would open behind it without one)


# -- commands --------------------------------------------------------------------------------------
def upload():
    """File > Upload: copies of the chosen files go into the folder the Data Panel shows."""
    from . import versions_ui

    versions_ui.show_panel()
    versions_ui.panel().upload_file()


def step_tab(by):
    from . import doc_tabs

    doc_tabs.step(by)


def step_workspace(by):
    """Ctrl+[ (-1) and Ctrl+] (1): the workspace above / below in the workspace menu's list (it
    ends there: no way round)."""
    from . import ribbon_ui, workspace_switch

    if App.ActiveDocument is None or _home() is not None:
        commands.tell(tr("Open a design first: a workspace shows a design."))
        return
    # (a greyed one is passed by, as its row in the menu cannot be clicked: Ctrl+] stayed in Design for good, 2026-12-24)
    names = [name for name, _label in ribbon_ui.WORKSPACES if name == workspace_switch.current() or not ribbon_ui.refused(name)]
    at = names.index(workspace_switch.current()) + by
    if 0 <= at < len(names):
        ribbon_ui.switch_workspace(names[at])


def _toggle(shown, show):
    return lambda: show(not shown())


def _command(title, tip, icon, run):
    class Command:
        def GetResources(self):
            return {"MenuText": title, "ToolTip": tip, "Pixmap": ui_icon_path(icon)}

        def IsActive(self):
            return True

        def Activated(self):
            try:
                run()
            except Exception as exc:
                warn("%s: %s" % (title, exc))
                commands.tell(tr("{command} did not work: {error}", command=title, error=exc))

    return Command


COMMANDS = {
    "Fission180_ToggleBrowser": _command(
        tr("Show/Hide Browser"),
        tr("Show or hide the browser, the list of the design's parts (Ctrl+Alt+B)"),
        "folder",
        _toggle(browser_shown, show_browser),
    ),
    "Fission180_ToggleNavigationBar": _command(
        tr("Show/Hide Navigation Bar"),
        tr("Show or hide the bar with Orbit, Pan and Zoom under the 3D view (Ctrl+Alt+N)"),
        "nav_orbit",
        _toggle(navigation_bar_shown, show_navigation_bar),
    ),
    "Fission180_TextCommands": _command(
        tr("Show/Hide Text Commands"),
        tr("Show or hide the panel where commands are typed in Python (Ctrl+Alt+C)"),
        "document",
        _toggle(text_commands_shown, show_text_commands),
    ),
    "Fission180_ResetLayout": _command(
        tr("Reset to Default Layout"),
        tr("Put the browser, the timeline and the bars back where they were at first (Ctrl+Alt+R)"),
        "nav_display",
        reset,
    ),
    "Fission180_FullScreen": _command(
        tr("Enter Full Screen"),
        tr("Fission 180 over the whole screen, or back to a window (Ctrl+Shift+F)"),
        "nav_fit",
        toggle_full_screen,
    ),
    "Fission180_NextTab": _command(
        tr("Next Tab"),
        tr("Bring the next open design to the front (Ctrl+Tab)"),
        "nav_display",
        lambda: step_tab(1),
    ),
    "Fission180_PreviousTab": _command(
        tr("Previous Tab"),
        tr("Bring the open design before this one to the front (Ctrl+Shift+Tab)"),
        "nav_display",
        lambda: step_tab(-1),
    ),
    "Fission180_NextWorkspace": _command(
        tr("Next Workspace"),
        tr("Go to the next workspace of the workspace menu (Ctrl+])"),
        "nav_display",
        lambda: step_workspace(1),
    ),
    "Fission180_PreviousWorkspace": _command(
        tr("Previous Workspace"),
        tr("Go to the workspace above this one in the workspace menu (Ctrl+[)"),
        "nav_display",
        lambda: step_workspace(-1),
    ),
    "Fission180_Upload": _command(
        tr("Upload"),
        tr("Copy designs or STEP / IGES files into the folder the Data Panel shows"),
        "folder",
        upload,
    ),
}
