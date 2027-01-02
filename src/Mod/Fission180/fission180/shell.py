# SPDX-License-Identifier: LGPL-2.1-or-later
"""Turns the Fission 180 interface on and off as a whole.

The interface is not tied to the Fission 180 workbench being active: editing a
sketch makes FreeCAD switch to its Sketcher workbench, but Fusion keeps the
same window and just adds a SKETCH tab. So:

  * Fission 180 workbench activated          -> interface on (SOLID tab)
  * Sketcher activated while it is on     -> stays on, SKETCH tab shown
  * any other workbench activated         -> interface off, FreeCAD as before

Everything changed while on (theme, toolbars, menu bar, shortcuts, docks) is
put back when it turns off.
"""

from . import config, log, warn, wide_lists
from .compat import QtCore, QtGui, QtWidgets
from .i18n import tr

FISSION180_WB = "Fission180Workbench"
SKETCH_WB = "SketcherWorkbench"

_state = {
    "on": False,
    "connected": False,
    "ribbon": None,
    "hidden": [],
    "menubar": None,
    "panels": [],
    "due": 0,
}


def is_on():
    return _state["on"]


def settling():
    """True while window work Fission 180 set for a moment later (at start, after a workbench
    switch) has not run yet. The GUI tests wait for it instead of for a fixed time."""
    return _state["due"] > 0


def _soon(delay, fn):
    """fn after `delay` ms, counted until it has run (settling())."""
    _state["due"] += 1

    def run():
        _state["due"] -= 1
        fn()

    QtCore.QTimer.singleShot(delay, run)


def ribbon():
    return _state["ribbon"]


def _main():
    import FreeCADGui as Gui

    return Gui.getMainWindow()


def _connect():
    if _state["connected"]:
        return
    try:
        _main().workbenchActivated.connect(on_workbench)
        _state["connected"] = True
    except Exception as exc:
        warn("cannot follow workbench changes: %s" % exc)


def on_workbench(name):
    """Called for every workbench change (Qt signal) and from Fission 180's Activated()."""
    try:
        name = str(name)
        if (
            _state["on"]
            and name not in (FISSION180_WB, SKETCH_WB)
            and name != _state.get("chosen")
            and _for_an_edit()
        ):
            # FreeCAD switches to Part Design to edit one of its features (a User Coordinate
            # System, a datum, a native feature: PartDesignGui's setEdit) and back when the edit
            # ends. Fusion keeps its window for those: the interface stays on (it went off, keys
            # and ribbon with it, while such a dialog was open: Luca, 2026-11-10, "the switching
            # tool bug is STILL there"), only that workbench's toolbars are hidden.
            if config.USE_RIBBON:
                _safely(_hide_toolbars)
            _hide_toolbars_soon()
            log("%s for an edit: the interface stays on" % name)
            return
        # the bar Back to Fission 180: in FreeCAD's own interface only (freecad_tools_ui)
        _safely(lambda: __import__("fission180.freecad_tools_ui").freecad_tools_ui.follow(name))
        if name == FISSION180_WB:
            enable()
            _set_sketch_mode(False)
        elif name == SKETCH_WB and _state["on"]:
            # FreeCAD just put the Sketcher's toolbars up; hide them at once, before Qt lays
            # the window out and draws it with them (that layout, the 3D view resized and
            # drawn again, then the same once more when they went: part of the wait on
            # entering a sketch), and again after FreeCAD's own timers are done.
            if config.USE_RIBBON:
                _safely(_hide_toolbars)
            _hide_toolbars_soon()
            _set_sketch_mode(True)
        elif _state["on"]:
            disable()
        else:
            # Fission 180 is off: put back viewer and sketch settings and FreeCAD's keys a session
            # that ended with Fission 180 on left behind (FreeCAD's own cube, orbit, background,
            # sketch areas, L / C / D...). Nothing to do if none.
            from . import shortcuts, sketch_mode, theme, versions_ui

            theme.restore()
            sketch_mode.give_back_left_over()
            shortcuts.give_back_left_over()
            versions_ui.give_back_left_over()
            _safely(
                lambda: __import__("fission180.preferences_ui").preferences_ui.give_back_left_over()
            )
    except Exception as exc:
        warn("workbench change to %s: %s" % (name, exc))


def chosen(name):
    """The workbench the person chose (FreeCAD Tools) while it is activated, else None."""
    _state["chosen"] = name


def _for_an_edit():
    """True while a document is being edited or set up for an edit (FreeCAD names the edit
    document before the feature's setEdit switches the workbench)."""
    try:
        import FreeCADGui as Gui

        if Gui.editDocument() is not None:
            return True
        doc = Gui.ActiveDocument
        return doc is not None and doc.getInEdit() is not None
    except Exception:
        return False


def startup():
    """Called once FreeCAD runs (InitGui): follow workbench changes from the start, and when
    FreeCAD starts in another workbench, undo Fission 180's viewer settings left over from a
    session that ended with Fission 180 on."""
    try:
        import FreeCADGui as Gui

        _connect()
        # a design closed under one of its dialogs leaves no undo step open (undo_leftover)
        _safely(lambda: __import__("fission180.undo_leftover").undo_leftover.install())
        _safely(lambda: __import__("fission180.recompute_keys").recompute_keys.install())
        # an AI app set up for SciForge (the old name) is set up for Fission 180 (legacy.py)
        _safely(lambda: __import__("fission180.legacy").legacy.repoint_ai_apps())
        # the title says "Fission 180", not FreeCAD's version (window_title.py)
        _safely(lambda: __import__("fission180.window_title").window_title.apply())
        # ... and its icon has a simpler picture for the taskbar (app_icon.py)
        _safely(lambda: __import__("fission180.app_icon").app_icon.apply())
        # a VR session that ended in a crash left Qt's own file dialogs switched on: they are
        # the user's own choice again from this start, not only from the next VR start
        _safely(_vr_dialogs_back)
        workbench = Gui.activeWorkbench()
        name = workbench.name() if workbench is not None else ""
        if _state["on"] and config.USE_RIBBON:
            # FreeCAD opened in Fission 180 (start_in.py): it switched Fission 180 on before it
            # restored its window layout, which put its toolbars and menu bar back
            _hide_toolbars_soon()
            _hide_menubar()
            _hide_panels()
            # ... and hid Fission 180's own bars: the layout saved when Fission 180 last closed
            # has the ribbon and the timeline hidden (Luca, 2026-10-17: the second start
            # showed only the browser and an empty view, nothing to click)
            for delay in (0, 150, 600, 1500):
                _soon(delay, _show_own_bars)
            # ... and Fission 180's Home tab instead of an empty window (home_ui; Preferences >
            # General > Show Home at start)
            _soon(0, lambda: _safely(_home_at_start))
        if name and name != FISSION180_WB and not _state["on"]:
            from . import freecad_tools_ui, shortcuts, sketch_mode, theme, versions_ui

            freecad_tools_ui.follow(name)  # (FreeCAD started in another workbench)

            theme.restore()
            sketch_mode.give_back_left_over()
            shortcuts.give_back_left_over()
            versions_ui.give_back_left_over()
            _safely(
                lambda: __import__("fission180.preferences_ui").preferences_ui.give_back_left_over()
            )
    except Exception as exc:
        warn("startup check: %s" % exc)


def _vr_dialogs_back():
    """VR forces Qt's own file dialogs while it runs (vr_panels.native_dialogs_off) and keeps
    the user's choice until it ends; after a crash it is given back here, at the next start.
    Nothing happens (vr_panels is not even loaded) when no VR session left it switched on."""
    import FreeCAD as App

    # (vr_panels.KEEP_PARAMS: read here without loading VR's modules at every start)
    keep = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Fission180/VR")
    if not keep.GetBool("DialogKept", False):
        return
    from . import vr_panels

    if vr_panels.native_dialogs_back():
        log("VR ended unexpectedly last time: the file dialog setting is back as it was before VR")


def theme_changed():
    """The look was switched (theme.set_theme): every button and menu entry that names its
    icon (the ribbon's, the navigation bar's, the timeline's) drawn again in the new look,
    the timeline and browser listed again."""
    if not _state["on"]:
        return
    from . import ui_icon

    for widget in QtWidgets.QApplication.allWidgets():
        try:
            if isinstance(widget, QtWidgets.QAbstractButton):
                name = widget.property("fission180Icon")
                if name:
                    widget.setIcon(ui_icon(name))
            elif isinstance(widget, QtWidgets.QMenu):
                for action in widget.actions():
                    name = action.property("fission180Icon")
                    if name:
                        action.setIcon(ui_icon(name))
        except RuntimeError:
            pass
    _safely(lambda: __import__("fission180.timeline_ui").timeline_ui.widget().refresh(force=True))
    _safely(lambda: __import__("fission180.browser_ui").browser_ui.widget().refresh(force=True))
    # the sketch tools' pointers carry their ribbon picture: drawn again in the new look
    _safely(lambda: __import__("fission180.sketch_cursor").sketch_cursor.forget())
    _safely(_ribbon_bar_margins)


def _ribbon_bar_margins():
    """The ribbon's tool bar keeps no margin. Qt gives a QToolBar its style's margin again
    when the app's style sheet changes, so after Light -> Dark the whole window sat 4 px
    lower than at start (found by the look_unchanged scenario, 2026-11-20)."""
    holder = _main().findChild(QtWidgets.QToolBar, "Fission180RibbonBar")
    if holder is not None:
        holder.setContentsMargins(0, 0, 0, 0)
        holder.layout().setContentsMargins(0, 0, 0, 0)


def _set_sketch_mode(on):
    if _state["ribbon"] is not None:
        _state["ribbon"].set_sketch_mode(on)


def _sketch_mode_on():
    """Fusion's sketch environment (Esc, dimension box, palette, profiles, colours)."""
    from . import sketch_mode

    sketch_mode.enable()


def _sketch_mode_off():
    from . import sketch_mode

    sketch_mode.disable()


def _saved_designs():
    """The open designs FreeCAD has as saved (no unsaved changes)."""
    names = []
    try:
        import FreeCAD as App
        import FreeCADGui as Gui

        for name in App.listDocuments():
            gdoc = Gui.getDocument(name)
            if gdoc is not None and not gdoc.Modified:
                names.append(name)
    except Exception as exc:
        warn("saved designs: %s" % exc)
    return names


def _still_saved(names):
    """Switching the interface on or off changes only how designs look: FreeCAD's sketch
    settings go and come back (sketch_mode), and FreeCAD's sketches take the new colours into
    their own display settings, which FreeCAD counts as a change. A design that was saved
    stays saved (Luca, 2026-11-26: FreeCAD asked to save a design just saved when he quit)."""
    if not names:
        return
    try:
        import FreeCAD as App
        import FreeCADGui as Gui

        for name in names:
            if name in App.listDocuments():
                gdoc = Gui.getDocument(name)
                if gdoc is not None and gdoc.Modified:
                    gdoc.Modified = False
    except Exception as exc:
        warn("saved designs: %s" % exc)


def enable():
    saved = _saved_designs()
    try:
        _enable()
    finally:
        _still_saved(saved)


def disable():
    saved = _saved_designs()
    try:
        _disable()
    finally:
        _still_saved(saved)


def _enable():
    _connect()
    if not config.USE_RIBBON:  # legacy mode: plain toolbars, no theme
        if not _state["on"]:
            from . import shortcuts, timeline_ui

            _state["on"] = True
            shortcuts.apply()
            timeline_ui.show()
            _safely(_sketch_mode_on)
        return
    if _state["on"]:
        # back from the Sketcher (Finish Sketch): FreeCAD just put the Fission 180 workbench's
        # toolbars up; hidden at once as on entering (on_workbench), and again later
        _safely(_hide_toolbars)
        _hide_toolbars_soon()
        return
    from . import navbar_ui, shortcuts, theme, timeline_ui

    _state["on"] = True
    theme.apply()
    _show_ribbon()
    # Fusion's document tabs are at the top (the ribbon's application bar): FreeCAD's tab bar
    # under the 3D view hides while Fission 180 is on
    _safely(lambda: __import__("fission180.doc_tabs").doc_tabs.hide_mdi_tabs(True))
    _hide_toolbars()
    _hide_menubar()
    _safely(lambda: __import__("fission180.browser_ui").browser_ui.show())
    _install_close_guard()
    _hide_panels()
    _safely(_hide_overlay_titles)
    _safely(_empty_panel_on)
    shortcuts.apply()
    timeline_ui.show()
    navbar_ui.show()
    _safely(lambda: __import__("fission180.viewcube_ui").viewcube_ui.enable())
    _safely(lambda: __import__("fission180.marking_menu").marking_menu.enable())
    _safely(lambda: __import__("fission180.file_drop").file_drop.enable())
    _safely(lambda: __import__("fission180.orbit_ui").orbit_ui.enable())
    # Touchpad: two fingers pan, a pinch zooms (touchpad_ui; Preferences > Touchpad).
    _safely(lambda: __import__("fission180.touchpad_ui").touchpad_ui.enable())
    # Touchscreen: one finger orbits, two pan, a pinch zooms, taps click (touch_ui).
    _safely(lambda: __import__("fission180.touch_ui").touch_ui.enable())
    _safely(lambda: __import__("fission180.selection_ui").selection_ui.enable())
    # No seam lines on round faces (Fusion has none): not drawn, so not picked (seam_view).
    _safely(lambda: __import__("fission180.seam_view").seam_view.enable())
    # Big assemblies: the graphics card keeps each solid body's picture (draw_cache).
    _safely(lambda: __import__("fission180.draw_cache").draw_cache.enable())
    # A mesh body of many triangles orbits and is picked without waiting (mesh_fast).
    _safely(lambda: __import__("fission180.mesh_fast").mesh_fast.enable())
    # A finished sketch's lines seen on the dark view, not FreeCAD's near-black.
    _safely(lambda: __import__("fission180.sketch_line_look").sketch_line_look.enable())
    _safely(_sketch_mode_on)
    _safely(lambda: __import__("fission180.text_ui").text_ui.enable())  # sketch text
    # Drawings: the DRAWING ribbon while a drawing's tab is active, clicks on its sheet.
    _safely(lambda: __import__("fission180.drawing_ui").drawing_ui.enable())
    # Versions on save, recovery copies, the start-up "Recover unsaved work?" check.
    _safely(lambda: __import__("fission180.versions_ui").versions_ui.enable())
    # Preferences: the mouse preset, the zoom direction, new designs without history.
    _safely(lambda: __import__("fission180.preferences_ui").preferences_ui.enable())
    # Home: the designs opened and saved are remembered; the last design closed shows Home.
    _safely(lambda: __import__("fission180.home_ui").home_ui.enable())
    # Places (clouds, NAS): changed on another computer, open-elsewhere notes.
    _safely(lambda: __import__("fission180.locations_ui").locations_ui.enable())
    # AI apps: the bridge on when Preferences > AI allows it (off by default).
    _safely(lambda: __import__("fission180.ai_ui").ai_ui.enable())
    # Updates: what an earlier check found, the daily check a few seconds after the start.
    _safely(lambda: __import__("fission180.update_ui").update_ui.enable())
    # No dialog larger than the screen or partly off it (wave 7).
    _safely(lambda: __import__("fission180.dialog_fit").dialog_fit.enable())
    # Fission 180's own title bar: the window buttons in the top row (Preferences > Title bar).
    _safely(lambda: __import__("fission180.titlebar_ui").titlebar_ui.enable())
    # "Opening Drone (12 s)": what Fission 180 is doing while its window cannot answer.
    _safely(lambda: __import__("fission180.busy").busy.install())
    _safely(lambda: __import__("fission180.hands_off").hands_off.install())
    log("interface on")


def _disable():
    if not _state["on"]:
        return
    from . import navbar_ui, shortcuts, theme, timeline_ui

    _state["on"] = False
    # (the VIEW workspace first: it hid the window's parts the interface now takes away)
    _safely(lambda: __import__("fission180.view_ui").view_ui.leave_workspace())
    _safely(lambda: __import__("fission180.text_ui").text_ui.disable())
    _safely(_sketch_mode_off)
    if not config.USE_RIBBON:
        shortcuts.restore()
        timeline_ui.off()
        return
    for step in (
        lambda: __import__("fission180.busy").busy.uninstall(),
        lambda: __import__("fission180.titlebar_ui").titlebar_ui.disable(),
        lambda: __import__("fission180.dialog_fit").dialog_fit.disable(),
        lambda: __import__("fission180.home_ui").home_ui.disable(),
        lambda: __import__("fission180.locations_ui").locations_ui.disable(),
        lambda: __import__("fission180.ai_ui").ai_ui.disable(),
        lambda: __import__("fission180.update_ui").update_ui.disable(),
        lambda: __import__("fission180.preferences_ui").preferences_ui.disable(),
        lambda: __import__("fission180.drawing_ui").drawing_ui.disable(),
        lambda: __import__("fission180.versions_ui").versions_ui.disable(),
        lambda: __import__("fission180.selection_ui").selection_ui.disable(),
        lambda: __import__("fission180.seam_view").seam_view.disable(),
        lambda: __import__("fission180.draw_cache").draw_cache.disable(),
        lambda: __import__("fission180.mesh_fast").mesh_fast.disable(),
        lambda: __import__("fission180.sketch_line_look").sketch_line_look.disable(),
        lambda: __import__("fission180.touchpad_ui").touchpad_ui.disable(),
        lambda: __import__("fission180.touch_ui").touch_ui.disable(),
        lambda: __import__("fission180.orbit_ui").orbit_ui.disable(),
        lambda: __import__("fission180.marking_menu").marking_menu.disable(),
        lambda: __import__("fission180.file_drop").file_drop.disable(),
        shortcuts.restore,
        timeline_ui.off,
        navbar_ui.hide,
        lambda: __import__("fission180.viewcube_ui").viewcube_ui.disable(),
        _restore_panels,
        _restore_menubar,
        _restore_toolbars,
        lambda: __import__("fission180.doc_tabs").doc_tabs.hide_mdi_tabs(False),
        _hide_ribbon,
        lambda: __import__("fission180.browser_ui").browser_ui.hide(),
        theme.restore,
    ):
        try:
            step()
        except Exception as exc:
            warn("turning interface off: %s" % exc)
    log("interface off")


def _home_at_start():
    from . import home_ui

    home_ui.at_start()


# -- ribbon ------------------------------------------------------------
def _show_ribbon():
    from .ribbon_ui import RibbonWidget

    main = _main()
    holder = main.findChild(QtWidgets.QToolBar, "Fission180RibbonBar")
    if holder is None:
        holder = QtWidgets.QToolBar(tr("Fission 180 Ribbon"), main)
        holder.setObjectName("Fission180RibbonBar")
        holder.setMovable(False)
        holder.setFloatable(False)
        holder.setContentsMargins(0, 0, 0, 0)
        holder.layout().setContentsMargins(0, 0, 0, 0)
        holder.toggleViewAction().setVisible(False)  # not listed, never saved as hidden
        _state["ribbon"] = RibbonWidget(holder)
        holder.addWidget(_state["ribbon"])
        main.addToolBar(QtCore.Qt.TopToolBarArea, holder)
    holder.show()


def _show_own_bars():
    """The ribbon, the timeline and the browser shown again (Fission 180 on)."""
    if not _state["on"]:
        return
    try:
        holder = _main().findChild(QtWidgets.QToolBar, "Fission180RibbonBar")
        if holder is None or holder.isHidden():
            _show_ribbon()
        from . import timeline_ui

        dock = timeline_ui._ensure_dock()
        if dock.isHidden():
            timeline_ui.show()
        _safely(lambda: __import__("fission180.browser_ui").browser_ui.show())
        # ... except what Home hides while it is in front (the browser, the ribbon's
        # commands): these passes come after Home was shown at start, and the browser
        # stayed open on Home (Luca, 2026-10-19)
        _safely(lambda: __import__("fission180.home_ui").home_ui._follow_active())
    except Exception as exc:
        warn("showing Fission 180's bars at start: %s" % exc)


def _hide_ribbon():
    holder = _main().findChild(QtWidgets.QToolBar, "Fission180RibbonBar")
    if holder is not None:
        holder.hide()


# -- FreeCAD's own toolbars and menu bar ----------------------------------
def _hide_toolbars_soon():
    """FreeCAD (re)shows a workbench's toolbars after announcing the switch, partly
    from its own timers, so hide again once it is done."""
    for delay in (0, 150, 600):
        _soon(delay, lambda: _state["on"] and _hide_toolbars())


WATCHED = "fission180Watched"  # on a toolbar of FreeCAD's: _toolbar_shown hears of it


def _toolbar_shown(shown):
    """One of FreeCAD's toolbars came up, whenever that is: hidden again at once. FreeCAD's
    ToolBarManager shows them from a timer of its own, 100 ms after the last toolbar preference
    was written; on a busy computer that came after the last look at a fixed time (600 ms), the
    bar stayed beside the ribbon and squeezed it, and icons went from its groups (Rectangular
    Pattern and Mirror: value_box_dialogs_2, 2026-12-23)."""
    if shown and _state["on"] and config.USE_RIBBON and not _state.get("bar_due"):
        _state["bar_due"] = True

        def hide():
            _state["bar_due"] = False
            if _state["on"]:
                _safely(_hide_toolbars)

        _soon(0, hide)


def _hide_toolbars():
    """Hide every other toolbar. Hiding the toggle action first makes FreeCAD's
    ToolBarManager::saveState() skip the toolbar, so the hidden state is never
    written to the user's preferences."""
    known = {id(bar) for bar, _ in _state["hidden"]}
    for bar in _main().findChildren(QtWidgets.QToolBar):
        if bar.objectName() != "Fission180RibbonBar" and not bar.property(WATCHED):
            bar.setProperty(WATCHED, True)
            bar.visibilityChanged.connect(_toolbar_shown)
        # isHidden, not isVisible: when FreeCAD opens in Fission 180 the main window is not
        # shown yet and no toolbar counts as visible (start_in.py); FreeCAD then showed them
        # all when it restored its window layout
        if bar.objectName() == "Fission180RibbonBar" or bar.isHidden():
            continue
        action = bar.toggleViewAction()
        if id(bar) not in known:  # remember the state from before Fission 180 only
            _state["hidden"].append((bar, action.isVisible()))
        action.setVisible(False)
        bar.hide()


# Toolbars FreeCAD shows in every workbench.
GLOBAL_TOOLBARS = {
    "File",
    "Edit",
    "Workbench",
    "View",
    "Structure",
    "Help",
    "Macro",
    "Clipboard",
    "Individual views",  # no-tr
    "Navigation",
}


def _restore_toolbars():
    """Give the toolbars back. Show only those that belong to the workbench being
    switched to; FreeCAD already decided the rest while Fission 180 had them hidden."""
    import FreeCADGui as Gui

    try:
        wanted = set(Gui.activeWorkbench().listToolbars()) | GLOBAL_TOOLBARS
    except Exception:
        wanted = GLOBAL_TOOLBARS
    for bar, action_visible in _state["hidden"]:
        try:
            bar.toggleViewAction().setVisible(action_visible)
            if bar.objectName() in wanted:
                bar.show()
        except RuntimeError:  # toolbar deleted by FreeCAD meanwhile
            pass
    _state["hidden"] = []


def _hide_menubar():
    bar = _main().menuBar()
    if _state["menubar"] is None:  # (again at start: keep what it was before Fission 180)
        _state["menubar"] = not bar.isHidden()  # (the window may not be shown yet)
    bar.hide()


def _restore_menubar():
    if _state["menubar"]:
        _main().menuBar().show()
    _state["menubar"] = None


def _window_closed():
    """FreeCAD's mainWindowClosed: the close was accepted (every design is closed, after
    FreeCAD's or Fission 180's own question about unsaved changes) and FreeCAD saves its window
    layout next. Fission 180 goes off now, so only FreeCAD's own layout is saved.

    (Until 0.1.0-beta.4.3.1 it went off on the window's Close event, before FreeCAD asked
    anything, and a timer switched it all on again while the question was up: every quit
    switched the whole interface off and on before FreeCAD could ask, and switching off put
    FreeCAD's own sketch settings back, which marked every open design as changed. Luca: "if i
    exit out of the app with a design open, no matter if ive saved or not, it freezes for 10
    seconds, then gives me a 'unsaved document. would you like to save' window".)"""
    try:
        from . import titlebar_ui

        titlebar_ui.window_closing()
    except Exception as exc:
        warn("closing: %s" % exc)
    try:
        if _state["on"]:
            disable()
    except Exception as exc:
        warn("closing: %s" % exc)


_guard = {"hooked": False}


def _install_close_guard():
    """_window_closed on FreeCAD's mainWindowClosed signal (MainWindow::closeEvent, once the
    close is accepted, before saveWindowSettings)."""
    if _guard["hooked"]:
        return
    try:
        QtCore.QObject.connect(_main(), QtCore.SIGNAL("mainWindowClosed()"), _window_closed)
        _guard["hooked"] = True
    except Exception as exc:
        warn("close hook: %s" % exc)


def _hide_panels():
    """Fusion has no property editor under the browser and no status bar."""
    main = _main()
    panels = [
        w
        for w in main.findChildren(QtWidgets.QWidget)
        if w.metaObject().className() == "Gui::PropertyView"
    ]
    panels.append(main.statusBar())
    for widget in panels:
        # isHidden, not isVisible: the window is not shown yet when FreeCAD opens in
        # Fission 180 (start_in.py), and the status bar stayed (31 px less 3D view)
        if not widget.isHidden():
            if widget not in _state["panels"]:
                _state["panels"].append(widget)
            widget.hide()


def _restore_panels():
    for widget in _state["panels"]:
        try:
            widget.show()
        except RuntimeError:
            pass
    _state["panels"] = []
    _overlay_titles_off()


def _hide_overlay_titles():
    """FreeCAD 1.1 floats the Tasks panel over the 3D view (its "overlay") with a title bar
    of its own: "Tasks" and three small buttons stayed over the view when no command was
    open (FreeCAD only auto-hides an overlay holding two panels or more), and a white strip
    sat above every command dialog. Fusion shows just the dialog, with its own header.
    FreeCAD shows these title bars again on every state change and builds new ones when a
    panel changes, so each one is kept at zero height, also the ones made later."""
    watcher = _state.get("overlay_watcher")
    if watcher is None:
        watcher = _state["overlay_watcher"] = _OverlayTitleWatcher()
    for widget in _main().findChildren(QtWidgets.QWidget):
        name = widget.metaObject().className()
        if name == "Gui::OverlayTitleBar":
            watcher.flatten(widget)
        elif name == "Gui::OverlayTabWidget" or isinstance(widget, QtWidgets.QDockWidget):
            watcher.watch(widget)


def _overlay_titles_off():
    watcher = _state.pop("overlay_watcher", None)
    if watcher is not None:
        watcher.release()
    _empty_panel_off()


# -- the empty Tasks panel lets the mouse through to the 3D view --------------------------------
# FreeCAD's Tasks panel floats over the right of the 3D view (its "overlay") even when no
# command is open: empty and see-through, but it still took the mouse wheel, so zooming did
# nothing over a strip on the right of the view (Luca, 2026-11-23: "in the area circled red, i
# cant zoom in and out with my scroll wheel"). FreeCAD's own pass-through of see-through parts
# did not take the wheel there. While no command dialog is open (and nothing shows in the
# panel), the panel ignores the mouse. While one is open, the mouse over the panel's empty
# part (below the dialog) goes on to the 3D view the way FreeCAD forwards it
# (OverlayManager::Private::interceptEvent: the wheel to the View3DInventorViewer itself), so
# the wheel zooms and a click picks there, as in Fusion. (A mask on the panel did the same
# but clipped a dialog's new parts for a moment: the sketch palette's title was not drawn.)
EMPTY_PANEL_MS = 150
_TASK_CONTENT = ("Gui::TaskView::TaskBox", "QSint::ActionGroup", "Gui::TaskView::TaskWatcher")
_FORWARDED = None  # the event types passed on (set once QtCore is there)


def _right_overlay():
    """FreeCAD's right overlay (the Tasks panel over the 3D view). Found once and kept: the
    150 ms check asked for it every tick, and each look walks the whole main window; it is
    looked for again only once Qt has deleted the one kept (or none was found yet)."""
    kept = _state.get("right_overlay")
    if kept is not None and _alive(kept):
        return kept
    found = None
    try:
        main = _main()
        for widget in main.findChildren(QtWidgets.QTabWidget, "OverlayRight"):
            if widget.metaObject().className() == "Gui::OverlayTabWidget":
                found = widget
                break
    except RuntimeError:
        pass
    _state["right_overlay"] = found
    return found


def _alive(widget):
    """The Qt widget behind this Python wrapper still exists."""
    try:
        import shiboken6

        return shiboken6.isValid(widget)
    except Exception:
        return False


def _panel_shows_something(overlay):
    """A task box (a command's dialog or one of FreeCAD's task watchers) is visible in it."""
    for widget in overlay.findChildren(QtWidgets.QWidget):
        if widget.metaObject().className() in _TASK_CONTENT and widget.isVisible():
            if widget.height() > 2:
                return True
    return False


def _task_views(widget):
    """FreeCAD's task views inside `widget` (the overlay), in the order findChildren gives
    them, found by walking the widgets around them only: overlay.findChildren(QWidget) also
    went through every widget of the open dialog, and PySide makes each widget findChildren
    returns a child of the overlay's Python side, which is kept for the session, so the
    Python side of every dialog's widgets stayed in memory after the dialog closed (E8-01's
    second holder). A task view holds no task view.
    A child whose Python side is no QObject is skipped: PySide can hand back the Python side of
    a deleted layout item (a QWidgetItem) still held somewhere, when Qt reused its address for
    this child (2026-12-15, once in sketch_move_dialog: "'QWidgetItem' object has no attribute
    'isWidgetType'" at every tick). It is new, so it holds no task view."""
    found = []
    for child in widget.children():
        is_widget = getattr(child, "isWidgetType", None)
        if is_widget is None:
            continue
        if is_widget() and child.metaObject().className() == "Gui::TaskView::TaskView":
            found.append(child)
        else:
            found.extend(_task_views(child))
    return found


def _empty_parts(overlay):
    """The panel's own background widgets: the task panel holding the boxes and the scroll
    area's viewport (an event that lands on one of them landed on no dialog)."""
    found = []
    for view in _task_views(overlay):
        for area in view.findChildren(QtWidgets.QScrollArea):
            found.append(area.viewport())
            if area.widget() is not None:
                wide_lists.whole(area)
                found.append(area.widget())
    return found


def _view_at(point):
    """(the widget a forwarded mouse event goes to, the 3D viewer for the wheel) under the
    global `point`, or (None, None) when no 3D view is there."""
    try:
        mdi = _main().findChild(QtWidgets.QMdiArea)
        if mdi is None:
            return None, None
        target = mdi.childAt(mdi.mapFromGlobal(point))
        if target is None:
            return None, None
        if isinstance(target, QtWidgets.QAbstractScrollArea):
            target = target.viewport()
        viewer = target
        while viewer is not None and viewer.metaObject().className() != "Gui::View3DInventorViewer":
            viewer = viewer.parentWidget()
        if viewer is None:
            return None, None
        return target, viewer
    except RuntimeError:
        return None, None


class _PanelForward(QtCore.QObject):
    """On the Tasks panel's empty parts: the mouse goes on to the 3D view under it."""

    def __init__(self):
        super().__init__()
        self.watched = []
        self.pressed = None  # the view a press went to: the drag's moves and release follow

    def watch(self, widgets):
        for widget in widgets:
            if all(w is not widget for w in self.watched):
                widget.installEventFilter(self)
                self.watched.append(widget)

    def release(self):
        for widget in self.watched:
            try:
                widget.removeEventFilter(self)
            except RuntimeError:
                pass
        self.watched, self.pressed = [], None

    def eventFilter(self, obj, event):
        try:
            if not isinstance(event, QtCore.QEvent):
                return False  # (see _OverlayTitleWatcher.eventFilter)
            kind = event.type()
            if kind == QtCore.QEvent.ChildAdded:
                _panel_filled()
            if kind not in _FORWARDED:
                return False
            point = event.globalPosition().toPoint()
            if self.pressed is None:
                if kind == QtCore.QEvent.MouseButtonRelease:
                    return False
                under = QtWidgets.QApplication.widgetAt(point)
                if under is None or all(under is not w for w in self.watched):
                    return False  # (over the dialog: passed up from one of its controls)
            target, viewer = _view_at(point)
            if target is None:
                return False
            if kind == QtCore.QEvent.Wheel:
                receiver = viewer
                forwarded = QtGui.QWheelEvent(
                    QtCore.QPointF(receiver.mapFromGlobal(point)),
                    QtCore.QPointF(point),
                    event.pixelDelta(),
                    event.angleDelta(),
                    event.buttons(),
                    event.modifiers(),
                    event.phase(),
                    event.inverted(),
                    event.source(),
                )
            else:
                receiver = self.pressed if self.pressed is not None else target
                forwarded = QtGui.QMouseEvent(
                    kind,
                    QtCore.QPointF(receiver.mapFromGlobal(point)),
                    QtCore.QPointF(point),
                    event.button(),
                    event.buttons(),
                    event.modifiers(),
                )
                if kind in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick):
                    self.pressed = receiver
                elif kind == QtCore.QEvent.MouseButtonRelease and event.buttons() == QtCore.Qt.NoButton:
                    self.pressed = None
            QtWidgets.QApplication.sendEvent(receiver, forwarded)
            event.accept()
            return True
        except Exception as exc:
            self.pressed = None
            warn("interface: the Tasks panel: %s" % exc)
            return False


def _panel_filled():
    """A command's dialog is being put into the Tasks panel: it takes the mouse from its first
    moment. With the timer alone a click on it in the first 150 ms (longer on a busy computer)
    went through to the 3D view and picked what was behind OK."""
    overlay = _right_overlay()
    if overlay is not None and overlay.testAttribute(QtCore.Qt.WA_TransparentForMouseEvents):
        overlay.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, False)
    QtCore.QTimer.singleShot(0, empty_panel_lets_mouse_through)  # (room for the dialog before it is seen)


def empty_panel_lets_mouse_through():
    """(the timer) The right overlay ignores the mouse while it is empty; while a dialog is
    open its empty part passes the mouse on to the 3D view."""
    try:
        import FreeCADGui as Gui

        overlay = _right_overlay()
        if overlay is None:
            return
        dialog = bool(Gui.Control.activeDialog())
        empty = not dialog and not _panel_shows_something(overlay)
        if overlay.testAttribute(QtCore.Qt.WA_TransparentForMouseEvents) != empty:
            overlay.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, empty)
        forward = _state.get("panel_forward")
        if forward is None:
            forward = _state["panel_forward"] = _PanelForward()
        parts = _empty_parts(overlay)
        forward.watch(parts)
        if dialog:  # (its title drags it: dialog_place.py)
            from . import dialog_place

            dialog_place.watch(overlay, [t for part in parts for t in dialog_place.titles_in(part)])
    except Exception as exc:
        warn("interface: the Tasks panel: %s" % exc)


def _empty_panel_on():
    global _FORWARDED
    if _FORWARDED is None:
        E = QtCore.QEvent
        _FORWARDED = (
            E.Wheel, E.MouseButtonPress, E.MouseButtonRelease, E.MouseButtonDblClick, E.MouseMove
        )
    timer = _state.get("empty_panel_timer")
    if timer is None:
        timer = _state["empty_panel_timer"] = QtCore.QTimer()
        timer.setInterval(EMPTY_PANEL_MS)
        timer.timeout.connect(empty_panel_lets_mouse_through)
    timer.start()
    empty_panel_lets_mouse_through()


def _empty_panel_off():
    timer = _state.get("empty_panel_timer")
    if timer is not None:
        timer.stop()
    forward = _state.pop("panel_forward", None)
    if forward is not None:
        forward.release()
    try:
        from . import dialog_place

        dialog_place.release()
        overlay = _right_overlay()
        if overlay is not None:
            overlay.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, False)
    except Exception as exc:
        warn("interface: the Tasks panel: %s" % exc)


def _in_overlay(widget):
    parent = widget.parentWidget()
    while parent is not None:
        if parent.metaObject().className() in ("Gui::OverlayTabWidget", "Gui::OverlaySplitter"):
            return True
        parent = parent.parentWidget()
    return False


class _OverlayTitleWatcher(QtCore.QObject):
    """Flattens FreeCAD's overlay title bars: the ones there now and the ones FreeCAD makes
    later inside a watched overlay or panel (they are made as children of those)."""

    def __init__(self):
        super().__init__()
        self.flat = []  # (title bar, its old maximum height)
        self.watched = []

    def watch(self, widget):
        if widget not in self.watched:
            widget.installEventFilter(self)
            self.watched.append(widget)

    def flatten(self, widget):
        """Only title bars over the 3D view: docked panels (the BROWSER) keep theirs."""
        if _in_overlay(widget) and all(w is not widget for w, _ in self.flat):
            self.flat.append((widget, widget.maximumHeight()))
            widget.setMaximumHeight(0)

    def eventFilter(self, obj, event):
        try:
            # (PySide can hand back a deleted layout item's Python object as the event:
            #  "'QWidgetItem' object has no attribute 'type'", sketch_close_design once)
            if not isinstance(event, QtCore.QEvent):
                return False
            if event.type() in (QtCore.QEvent.ChildAdded, QtCore.QEvent.ChildPolished):
                child = event.child()
                if (
                    isinstance(child, QtWidgets.QWidget)
                    and child.metaObject().className() == "Gui::OverlayTitleBar"
                ):
                    self.flatten(child)
            elif event.type() == QtCore.QEvent.Show and obj is _state.get("right_overlay"):
                # FreeCAD shows its panel again when it likes: not over Home, nor a sketch's
                # palette over another design
                from . import behind

                if behind._state["panel"]:
                    QtCore.QTimer.singleShot(0, behind.follow)
        except Exception as exc:
            warn("interface: %s" % exc)
        return False

    def release(self):
        for widget in self.watched:
            try:
                widget.removeEventFilter(self)
            except RuntimeError:
                pass
        for widget, height in self.flat:
            try:
                widget.setMaximumHeight(height)
            except RuntimeError:
                pass
        self.watched, self.flat = [], []


def _safely(step):
    try:
        step()
    except Exception as exc:
        warn("interface: %s" % exc)
