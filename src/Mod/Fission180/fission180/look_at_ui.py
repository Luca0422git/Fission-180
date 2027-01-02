# SPDX-License-Identifier: LGPL-2.1-or-later
"""Navigation bar > Look At, Fusion-style.

With a face, a plane or a sketch selected, the view turns straight onto it (FreeCAD's Align to
Selection, as before). With nothing selected FreeCAD's tool did nothing at all (the bug hunt of
2026-12-18: a click on Look At in a sketch, then on a face, left the view as it was); Fusion's
Look At then waits for a pick: the next click on a face or a plane turns the view straight onto
it. In a sketch, a click on nothing (or on the sketch itself) looks at the sketch. Esc, a right
click or another command gives up. The click is Look At's: it selects nothing.

**Guess** (no Autodesk page reachable from here): Fusion's Look At with nothing selected asks
for a face; a click on empty space inside a sketch looking at the sketch is Fission 180's own.
"""

import FreeCADGui as Gui

from . import log, navigate_ui, warn
from .compat import QtCore, QtWidgets
from .i18n import tr

HINT = tr("Look At: click a face or a plane (Esc gives up)")
# "keys": the widget with the keyboard; "dialog": the command open at its start
_STATE = {"filter": None, "gl": None, "keys": None, "dialog": None}


def _keys_widget(gl):
    """The viewer widget round the drawing area: it has the keyboard, so Esc comes to it."""
    viewer = gl.parentWidget() if gl is not None else None
    while viewer is not None and viewer.metaObject().className() != "Gui::View3DInventorViewer":
        viewer = viewer.parentWidget()
    return viewer


def _active_gl():
    try:
        area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
        sub = area.activeSubWindow() if area is not None else None
        if sub is None:
            return None
        for widget in sub.findChildren(QtWidgets.QWidget):
            if widget.metaObject().className() == "QOpenGLWidget":
                return widget
    except Exception:
        return None
    return None


def _editing_sketch():
    try:
        vp = Gui.ActiveDocument.getInEdit() if Gui.ActiveDocument is not None else None
        obj = vp.Object if vp is not None else None
        return obj if obj is not None and obj.TypeId == "Sketcher::SketchObject" else None
    except Exception:
        return None


def _resolved(obj, path):
    """(the object `path` of `obj` leads to, its element's name or "")."""
    leaf = path.rsplit(".", 1)[-1]
    if "." in path:
        inner = obj.getSubObject(path[: len(path) - len(leaf)], retType=1)
        obj = inner if inner is not None else obj
    return obj, leaf


def _selected():
    """[(top object, path)] of what is selected, in the order it was picked."""
    found = []
    for sel in Gui.Selection.getSelectionEx("", 0):
        for name in list(sel.SubElementNames) or [""]:
            found.append((sel.Object, name))
    return found


def _looks(obj, path):
    """What looks straight at `path` of `obj`, as a function to call; None when it has no
    direction to look from (a body, a corner)."""
    import FreeCAD as App

    inner, leaf = _resolved(obj, path)
    if inner is None:
        return None
    if inner.TypeId == "Sketcher::SketchObject":
        if inner is _editing_sketch():
            return lambda: Gui.runCommand("Sketcher_ViewSketch")
        place = obj.getSubObject(path[: len(path) - len(leaf)], retType=3) if path else None
        if place is None:
            place = inner.getGlobalPlacement()
        return lambda: _turn(App.Placement(place).Rotation)
    if leaf.startswith(("Face", "Edge")):
        return lambda: _align_to(obj, path)
    if not leaf and any(inner.isDerivedFrom(kind) for kind in DATUMS):
        return lambda: _align_to(obj, path)
    return None


# what FreeCAD's Align to Selection turns to as a whole object: planes and axes
DATUMS = ("App::Plane", "App::Line", "PartDesign::Plane", "PartDesign::Line")


def _turn(rotation):
    Gui.ActiveDocument.ActiveView.setCameraOrientation(rotation.Q)


def look_at():
    """The command: turn to what is selected, or wait for the click on a face or a plane."""
    for obj, path in _selected():
        turn = _looks(obj, path)
        if turn is not None:
            stop()
            turn()
            return
    gl = _active_gl()
    if gl is None:
        return
    stop()
    filt = _Filter()
    gl.installEventFilter(filt)
    keys = _keys_widget(gl)
    if keys is not None:
        keys.installEventFilter(filt)
    _STATE.update(filter=filt, gl=gl, keys=keys, dialog=navigate_ui._dialog_key())
    gl.setCursor(QtCore.Qt.CrossCursor)
    from . import commands

    commands.tell(HINT)


def waiting():
    """True while Look At waits for its click (tests, diagnostics)."""
    return _STATE["filter"] is not None


def stop():
    filt, gl, keys = _STATE["filter"], _STATE["gl"], _STATE["keys"]
    _STATE.update(filter=None, gl=None, keys=None, dialog=None)
    if filt is None:
        return
    for widget in (gl, keys):
        try:
            if widget is not None:
                widget.removeEventFilter(filt)
        except RuntimeError:
            pass
    try:
        gl.unsetCursor()
    except RuntimeError:
        pass


def _picked(gl, pos):
    """(document object, "FaceN" / "" ) under widget pixel `pos`: the top object and the
    path to the element, as FreeCAD selects it; or None for nothing there. On an edge or a
    corner of a part: the face the pointer is over there (Look At asks for a face)."""
    try:
        view = Gui.ActiveDocument.ActiveView
        ratio = gl.devicePixelRatioF()
        spot = (pos.x() * ratio, (gl.height() - pos.y()) * ratio)
        info = view.getObjectInfo(spot)
        if not info or not info.get("Object"):
            return None
        found = _named(info)
        if found is None or _resolved(*found)[0].TypeId == "Sketcher::SketchObject":
            return found
        if str(info.get("Component", "")).startswith(("Edge", "Vertex")):
            for other in view.getObjectsInfo(tuple(int(c) for c in spot)) or []:
                if str(other.get("Component", "")).startswith("Face"):
                    return _named(other) or found
        return found
    except Exception as exc:
        warn("Look At: %s" % exc)
        return None


def _named(info):
    """(top object, path) of what FreeCAD's view found."""
    import FreeCAD as App

    parent = info.get("ParentObject")
    if parent is not None and info.get("SubName"):
        return parent, str(info["SubName"])
    obj = App.getDocument(str(info["Document"])).getObject(str(info["Object"]))
    return (obj, str(info.get("Component", ""))) if obj is not None else None


def _align_to(obj, sub):
    """Turn the view straight onto `sub` of `obj` (FreeCAD's Align to Selection, which takes
    the selection when it is one thing; anything else selected is put back)."""
    before = _selected()
    if before == [(obj, sub)]:
        Gui.runCommand("Std_AlignToSelection")
        return
    try:
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(obj, sub)
        Gui.runCommand("Std_AlignToSelection")
    finally:
        Gui.Selection.clearSelection()
        for old, name in before:
            Gui.Selection.addSelection(old, name)


def _clicked(gl, pos):
    stop()
    found = _picked(gl, pos)
    sketch = _editing_sketch()
    turn = _looks(*found) if found is not None else None
    if turn is not None:
        turn()
        log("Look At: %s %s" % (found[0].Label, found[1]))
        return
    if sketch is not None:
        Gui.runCommand("Sketcher_ViewSketch")
        log("Look At: the sketch")
        return
    from . import commands

    commands.tell(tr("Look At: nothing there to look at"))


class _Filter(QtCore.QObject):
    """The click Look At waits for (left button); Esc or a right click gives up."""

    def __init__(self):
        super().__init__()
        self.press = None

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
            if kind == QtCore.QEvent.KeyPress and event.key() == QtCore.Qt.Key_Escape:
                QtCore.QTimer.singleShot(0, stop)
                return True
            if obj is not _STATE["gl"]:
                return False  # (the viewer: only for its keys)
            if kind in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick):
                if event.button() == QtCore.Qt.RightButton:
                    QtCore.QTimer.singleShot(0, stop)
                    return True
                if event.button() != QtCore.Qt.LeftButton:
                    return False  # (the middle button still pans and orbits)
                if navigate_ui._dialog_key() != _STATE["dialog"]:
                    # a command was started (or ended) meanwhile: this click is its pick
                    QtCore.QTimer.singleShot(0, stop)
                    return False
                self.press = QtCore.QPoint(event.position().toPoint())
                return True
            if kind == QtCore.QEvent.MouseButtonRelease and event.button() == QtCore.Qt.LeftButton:
                if self.press is None:
                    return False
                pos, self.press = QtCore.QPoint(event.position().toPoint()), None
                QtCore.QTimer.singleShot(0, lambda: _safely(_clicked, obj, pos))
                return True
        except Exception as exc:
            warn("Look At: %s" % exc)
            QtCore.QTimer.singleShot(0, stop)
        return False


def _safely(step, *args):
    try:
        step(*args)
    except Exception as exc:
        warn("Look At: %s" % exc)


class LookAtCommand:
    def GetResources(self):
        from . import ui_icon_path

        return {
            "MenuText": tr("Look At"),
            "ToolTip": tr("Turn the view straight onto the selected face, plane or sketch; with "
            "nothing selected, click one"),
            "Pixmap": ui_icon_path("nav_lookat"),
        }

    def IsActive(self):
        return Gui.ActiveDocument is not None

    def Activated(self):
        try:
            look_at()
        except Exception as exc:
            warn("Look At: %s" % exc)


COMMANDS = {"Fission180_LookAt": LookAtCommand}
