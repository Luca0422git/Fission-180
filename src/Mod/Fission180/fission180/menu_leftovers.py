# SPDX-License-Identifier: LGPL-2.1-or-later
"""The menus FreeCAD leaves behind at every workbench switch, deleted.

FreeCAD builds its menu bar anew each time a workbench is activated (Gui/MenuManager.cpp:
menuBar->clear(), then new menus) and never deletes the old menus: they stay children of the
menu bar, 58 of them with their submenus, 3.5 MB. Opening a sketch and finishing it switches the
workbench twice (FreeCAD's Show module), so a day of sketching kept thousands of menus, and
everything that looks through the window's widgets or changes a command's state (each command
knows every menu it was ever in) got slower with each sketch (2026-12-21, performance hunt).

A little after a switch, the menus that FreeCAD made and that are no longer in the menu bar are
deleted. Two kinds are kept:
  * a menu FreeCAD did not make (an add-on's own, which it may put back): FreeCAD marks its own,
    the menu's name and its action's data are the same word;
  * the list of workbenches (View > Workbench): FreeCAD's WorkbenchGroup::addTo keeps a bare
    pointer to each one it ever made and writes to it when the workbenches are changed in the
    preferences. Those small menus move to a hidden widget instead.

Never lets an exception out."""

from . import warn

_state = {"on": False, "holder": None, "armed": False, "warned": False}
IN_BAR = "fission180InMenuBar"
COUNTS = {"deleted": 0, "kept": 0}  # (tests)


def _main():
    import FreeCADGui as Gui

    return Gui.getMainWindow()


def _is_freecads(menu):
    """True for a top menu FreeCAD's MenuManager made."""
    action = menu.menuAction()
    name = menu.objectName()
    return bool(name) and action is not None and action.data() == name


def _is_workbench_list(menu, workbenches):
    if menu.menuAction() is not None and menu.menuAction().data() == "Std_Workbench":
        return True
    return any(action.objectName() in workbenches for action in menu.actions())


def _holder():
    from .compat import QtWidgets

    if _state["holder"] is None:
        holder = QtWidgets.QWidget(_main())
        holder.setObjectName("Fission180OldWorkbenchLists")
        holder.hide()
        _state["holder"] = holder
    return _state["holder"]


def sweep():
    """Delete the menus left behind. Returns how many top menus went."""
    from .compat import QtCore, QtWidgets

    try:
        import FreeCADGui as Gui

        bar = _main().menuBar()
        menus = bar.findChildren(QtWidgets.QMenu, options=QtCore.Qt.FindDirectChildrenOnly)
        # (marked on the menus' own actions: never a comparison of two Python objects that could
        # call a menu in the bar an old one. Not action.menu(): PySide ends that Python object
        # with the action's, and hands it out again as "already deleted")
        for menu in menus:
            menu.menuAction().setProperty(IN_BAR, False)
        for action in bar.actions():
            action.setProperty(IN_BAR, True)
        workbenches = set(Gui.listWorkbenches())
        gone = 0
        for menu in menus:
            if menu.menuAction().property(IN_BAR) or not _is_freecads(menu):
                continue
            inner = menu.findChildren(QtWidgets.QMenu)
            if menu.isVisible() or any(m.isVisible() for m in inner):
                continue  # (open right now: the next sweep)
            for old in inner:
                if _is_workbench_list(old, workbenches):
                    old.setParent(_holder(), old.windowFlags())
                    COUNTS["kept"] += 1
            menu.deleteLater()
            gone += 1
        COUNTS["deleted"] += gone
        return gone
    except Exception as exc:
        if not _state["warned"]:
            _state["warned"] = True
            warn("old menus: %s" % exc)
        return 0


def _later(*_args):
    """A workbench was activated, perhaps from one of the menus: look once that is over."""
    try:
        if _state["armed"]:
            return
        _state["armed"] = True
        from .compat import QtCore

        QtCore.QTimer.singleShot(0, _fired)
    except Exception as exc:
        warn("old menus: %s" % exc)


def _fired():
    _state["armed"] = False
    sweep()


def install():
    if _state["on"]:
        return
    try:
        _main().workbenchActivated.connect(_later)
        _state["on"] = True
        _later()
    except Exception as exc:
        warn("old menus stay: %s" % exc)
