# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's orbit choice and mouse details on the 3D view.

What a person gets (Fusion's behaviour, Fission 180's own code and words):

* **Orbit choice** (navigation bar, Orbit drop-down): Constrained (default, never rolls) or
  Free (tumbles). Remembered in Fission 180's own preferences; applied as FreeCAD's
  OrbitStyle while Fission 180 is on, so the user's own FreeCAD setting comes back when
  Fission 180 is switched off (theme.keep_and_set / give_back).
* **Double-click of the middle button**: Fit. A single middle click does nothing (FreeCAD's
  "Revit" style, which Fission 180 uses for Fusion's mouse layout, would re-centre the view on
  the clicked point).
* **Ctrl + Shift + middle-drag**: zoom (up = in). The Revit style has nothing on it; FreeCAD
  gets the events as Ctrl + middle, its own zoom drag.
* **The orbit's pivot** (default_centre; docs/fission180/parity/ui-shell.md, "Orbit"): the
  middle of the design while all of it is on the screen, else the point of the model under the
  pointer. While the view is being turned, whatever turns it (the mouse, the ViewCube, a
  touchpad, a finger), a small green dot shows it (Turn).
* **Shift + a single middle click** on the model: the orbit centre (pivot) goes there and
  stays, with its dot. Shift + middle-drag stays the orbit. FreeCAD cannot be told a centre
  from Python: it turns the view as ever, and the camera is then put where the pivot is on
  the same pixel as before (Turn.hold).
* **Set Orbit Center / Reset Orbit Center** (right-click menu and commands): the next click
  on the model sets the pivot; Reset removes it and the dot.

How: a Qt event filter on each 3D view's drawing area sees the mouse before FreeCAD does
(like sketch_mode._ViewFilter). A middle press is held back until the mouse really moves;
then FreeCAD gets a copy of the press and the drag goes on as before (pan, orbit, or the
zoom with Ctrl only), so FreeCAD never sees a "quick middle click" to re-centre on. A press
that ends without a move is a click: nothing, Fit (double) or the pivot (Shift).
"""
import math

import FreeCAD as App
import FreeCADGui as Gui

from . import log, orbit, viewcube, warn
from .compat import QtCore, QtGui, QtWidgets
from .i18n import tr

RIM = (0.10, 0.35, 0.16)  # the orbit dot's darker rim

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
MODE_KEY = "OrbitMode"  # "constrained" or "free", Fission 180's own, kept across sessions
VIEW_PARAMS = "User parameter:BaseApp/Preferences/View"  # no-tr
CLICK_SLOP = 4  # pixels the mouse may move and still count as a click (a shaky hand)

MIDDLE = QtCore.Qt.MiddleButton
LEFT = QtCore.Qt.LeftButton
SHIFT = QtCore.Qt.ShiftModifier
CTRL = QtCore.Qt.ControlModifier
MODIFIERS = SHIFT | CTRL | QtCore.Qt.AltModifier | QtCore.Qt.MetaModifier
NONE = QtCore.Qt.NoButton
NO_KEYS = QtCore.Qt.NoModifier

_state = {
    "filter": None,
    "widgets": [],
    "area": None,
    "arming": False,
    "on": False,
    "observer": None,
    "turn": None,  # the Turn going on, or None
    "timer": None,  # ends a turn nobody says the end of (end_soon)
}
# document name -> {"doc": the App document, "point": (x, y, z), "marker": PivotMarker}.
# The entry goes when the design closes (_DocObserver), and is ignored for another design
# that happens to have the same name (the "doc" check).
_pivots = {}


# -- the orbit choice ----------------------------------------------------------------------


def mode():
    """The remembered orbit mode ("constrained" or "free")."""
    try:
        return orbit.normalise_mode(App.ParamGet(PARAMS).GetString(MODE_KEY, orbit.DEFAULT_MODE))
    except Exception as exc:
        warn("orbit mode: %s" % exc)
        return orbit.DEFAULT_MODE


def is_constrained():
    return mode() == orbit.CONSTRAINED


def is_free():
    return mode() == orbit.FREE


def apply_mode():
    """Set FreeCAD's OrbitStyle for the remembered mode. Called by theme.apply() right after
    the user's own value was kept, and by set_mode while Fission 180 is on."""
    App.ParamGet(VIEW_PARAMS).SetInt("OrbitStyle", orbit.freecad_style(mode()))


def set_mode(name):
    """Remember the orbit mode and, while Fission 180 is on, apply it to FreeCAD's orbit."""
    name = orbit.normalise_mode(name)
    App.ParamGet(PARAMS).SetString(MODE_KEY, name)
    from . import shell

    if shell.is_on():
        apply_mode()
    log("orbit: %s" % orbit.LABELS[name].lower())


# -- the orbit centre (pivot) ----------------------------------------------------------------


DOT = 11  # pixels across, the rim included


def _dot_picture(ratio):
    """The dot as Coin wants a picture: (bytes, width, height). Round and smooth at any
    screen scale (`ratio`), solid in its colour, with the darker rim."""
    side = max(int(math.ceil((DOT + 2) * ratio)), 5)
    side += 1 - side % 2  # (odd: its middle is a pixel, the one the point falls on)
    image = QtGui.QImage(side, side, QtGui.QImage.Format_RGBA8888)
    image.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(image)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        rim = max(1.0, 1.5 * ratio)
        half = (DOT * ratio - rim) / 2.0
        painter.setPen(QtGui.QPen(QtGui.QColor.fromRgbF(*RIM), rim))
        painter.setBrush(QtGui.QColor.fromRgbF(*orbit.MARKER_COLOUR))
        painter.drawEllipse(QtCore.QPointF(side / 2.0, side / 2.0), half, half)
    finally:
        painter.end()
    line = image.bytesPerLine()
    data = bytes(image.constBits())
    return b"".join(data[y * line : y * line + side * 4] for y in range(side)), side, side


def _outer_scene(view):
    """The scene the 3D window draws: the camera, the lamps and the design's scene. What is
    added here is on the screen only: pictures FreeCAD saves (Capture Image, a video, a
    design's preview) and the headset take the design's scene inside it."""
    return view.getViewer().getSoRenderManager().getSceneGraph()


class PivotMarker:
    """The small green dot at the orbit's pivot: one Coin node beside the design's scene
    (_outer_scene), so nothing the graphics card keeps of the design is drawn again for it.
    On top of the model, the same size at every zoom, never picked, left out of every fit."""

    def __init__(self):
        self.view = None
        self.node = None

    def show(self, view, point):
        from pivy import coin

        from . import view_fit

        self.clear()
        node = coin.SoSeparator()
        node.setName(orbit.MARKER_NAME)
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE  # clicks go through to the model
        node.addChild(pick)
        top = coin.SoAnnotation()  # drawn after (over) everything else
        place = coin.SoTranslation()
        place.setName("point")
        place.translation.setValue(point.x, point.y, point.z)
        top.addChild(place)
        dot = coin.SoImage()
        dot.vertAlignment = coin.SoImage.HALF
        dot.horAlignment = coin.SoImage.CENTER
        data, width, height = _dot_picture(_pixel_ratio(view))
        dot.image.setValue(coin.SbVec2s(width, height), 4, data)
        top.addChild(dot)
        node.addChild(view_fit.skip_fit(coin, top))
        _outer_scene(view).addChild(node)
        self.view, self.node = view, node

    def clear(self):
        node, self.node = self.node, None
        view, self.view = self.view, None
        if node is None or view is None:
            return
        try:
            _outer_scene(view).removeChild(node)
        except Exception:
            pass  # the view closed with its design: the node went with it


def _pixel_ratio(view):
    try:
        return float(view.graphicsView().viewport().devicePixelRatioF()) or 1.0
    except Exception:
        return 1.0


def _doc_name():
    try:
        gdoc = Gui.ActiveDocument
        return gdoc.Document.Name if gdoc is not None else ""
    except Exception:
        return ""


def _active_view():
    try:
        view = Gui.ActiveDocument.ActiveView
        return view if hasattr(view, "getCameraNode") else None
    except Exception:
        return None


def _active_document():
    try:
        gdoc = Gui.ActiveDocument
        return gdoc.Document if gdoc is not None else None
    except Exception:
        return None


def _entry():
    """The active design's pivot entry, or None. An entry left by a closed design of the
    same name (the observer missed it) is dropped here."""
    name = _doc_name()
    entry = _pivots.get(name)
    if entry is None:
        return None
    try:
        if App.getDocument(name) is not entry["doc"]:
            _pivots.pop(name, None)
            return None
    except Exception:
        _pivots.pop(name, None)
        return None
    return entry


def pivot():
    """The orbit centre of the active design (App.Vector), or None when none is set."""
    entry = _entry()
    return App.Vector(*entry["point"]) if entry else None


def set_pivot(point, view=None):
    """Make `point` (App.Vector, global) the orbit centre of the active design: the dot
    shows there and Shift + middle-drag turns about it."""
    view = view if view is not None else _active_view()
    doc = _active_document()
    if view is None or doc is None:
        warn("orbit centre: no 3D view")
        return
    entry = _entry()
    if entry is None:
        entry = _pivots[doc.Name] = {"doc": doc, "marker": PivotMarker()}
    entry["point"] = (float(point.x), float(point.y), float(point.z))
    entry["marker"].show(view, point)
    log("orbit centre set to (%.2f, %.2f, %.2f)" % (point.x, point.y, point.z))


def clear_pivot():
    """Reset Orbit Center: the orbit turns about the design's middle again (default_centre)."""
    entry = _entry()
    if entry is not None:
        entry = _pivots.pop(_doc_name(), None)
    if entry is not None:
        entry["marker"].clear()
        log("orbit centre reset")
    else:
        log("orbit centre reset (none was set)")


def recolour():
    """The orbit-centre dots drawn again in the colours of the look in use (Neon Lights was
    switched on or off, its colours changed, a save draws its preview picture)."""
    for entry in list(_pivots.values()):
        try:
            marker = entry["marker"]
            if marker.view is not None and "point" in entry:
                marker.show(marker.view, App.Vector(*entry["point"]))
        except Exception as exc:
            warn("orbit centre: %s" % exc)


def _clear_all_pivots():
    end_turn()
    for entry in _pivots.values():
        try:
            entry["marker"].clear()
        except Exception:
            pass
    _pivots.clear()


class _DocObserver:
    """Forgets a design's orbit centre when the design is closed: its view and the dot go
    with it, and the next design with the same name must not inherit the centre (the
    orbit would turn about an invisible point)."""

    def slotDeletedDocument(self, doc):
        try:
            _pivots.pop(doc.Name, None)
            turn = _state["turn"]
            if turn is not None and turn.doc_name == doc.Name:
                end_turn()
        except Exception as exc:
            warn("orbit centre: %s" % exc)


def marker_points(view=None):
    """Where orbit-centre dots are drawn in the view's scene (tests: the dot is at the
    clicked point, and gone after Reset)."""
    found = []
    try:
        view = view if view is not None else _active_view()
        root = _outer_scene(view)
        for i in range(root.getNumChildren()):
            node = root.getChild(i)
            if node.getName().getString() != orbit.MARKER_NAME:
                continue
            place = _find_place(node)
            if place is not None:
                found.append(App.Vector(*place.translation.getValue().getValue()))
    except Exception as exc:
        warn("orbit centre: %s" % exc)
    return found


def _find_place(node):
    """The SoTranslation inside a marker node (its point), searching the children."""
    from pivy import coin

    if isinstance(node, coin.SoTranslation):
        return node
    if node.isOfType(coin.SoGroup.getClassTypeId()):
        for i in range(node.getNumChildren()):
            found = _find_place(node.getChild(i))
            if found is not None:
                return found
    return None


# -- Set Orbit Center: waiting for a click -----------------------------------------------


def arm():
    """Set Orbit Center: the next click on the model sets the pivot."""
    _state["arming"] = True
    from . import commands

    commands.tell(tr("Click a point on the model to set the orbit centre (Esc cancels)"))


def disarm():
    _state["arming"] = False


def is_arming():
    return _state["arming"]


def _timed():
    """Whether the turn going on ends by itself (end_soon: a touchpad's)."""
    timer = _state["timer"]
    return timer is not None and timer.isActive()


# -- turning the camera -------------------------------------------------------------------


def _camera(view):
    from pivy import coin  # noqa: F401  (view.getCameraNode() fails before pivy is loaded)

    cam = view.getCameraNode()
    position = tuple(cam.position.getValue().getValue())
    rotation = tuple(cam.orientation.getValue().getValue())  # (x, y, z, w)
    return cam, position, rotation


def _place(view, cam, position, rotation):
    try:
        view.stopAnimating()  # a turn still under way (a ViewCube click) must not fight it
    except Exception:
        pass
    cam.orientation.setValue(*rotation)
    cam.position.setValue(*position)


# -- where the orbit turns about, and the turn going on -------------------------------------


def _node_box(view, nodes):
    """The box round what these Coin nodes draw (App.BoundBox, invalid for nothing). Coin
    keeps the box of every part of the scene and works out only what changed (every frame
    asks it for the same boxes, to place the near and far planes): no object or shape of the
    design is looked at."""
    from pivy import coin

    action = coin.SoGetBoundingBoxAction(
        view.getViewer().getSoRenderManager().getViewportRegion()
    )
    total = App.BoundBox()
    for node in nodes:
        action.apply(node)
        box = action.getBoundingBox()
        if not box.isEmpty():
            total.add(App.BoundBox(*box.getMin().getValue(), *box.getMax().getValue()))
    return total


def design_box(view):
    """The box round what the design shows in this view: its bodies and sketches; when none
    shows, what is drawn in their place (the sketch being drawn, a form, a study's results)."""
    from . import grid_ui, view_fit

    root = view.getSceneGraph()
    children = [root.getChild(i) for i in range(root.getNumChildren())]
    names = [child.getName().getString() for child in children]
    box = _node_box(view, [c for c, name in zip(children, names) if name == "ObjectGroup"])
    if box.isValid():
        return box
    sketch = view_fit.editing_sketch()
    if sketch is not None:
        return view_fit.sketch_box(sketch)
    ours = [
        c
        for c, name in zip(children, names)
        if name not in ("ObjectGroup", "EditingRoot", "RootDimensions", grid_ui.NODE_NAME)
    ]
    return _node_box(view, ours)


EDGE = 0.05  # of the window's width and height


def _all_seen(view, box, position, rotation):
    """Whether the whole of `box` is inside the view's window, or as good as (EDGE: a corner of
    the box has more room than the model in it, and a Fit in perspective leaves one just outside)."""
    from . import view_fit

    corners = view_fit._corners(box)
    if any(
        orbit.in_camera(position, rotation, (c.x, c.y, c.z))[2] >= 0.0 for c in corners
    ) and _in_perspective(view):
        return False  # (beside or behind the eye)
    width, height = view.getSize()
    for corner in corners:
        x, y = view.getPointOnViewport(corner)
        if abs(x / max(width, 1) - 0.5) > 0.5 + EDGE or abs(y / max(height, 1) - 0.5) > 0.5 + EDGE:
            return False
    return True


def _in_perspective(view):
    from pivy import coin

    return view.getCameraNode().isOfType(coin.SoPerspectiveCamera.getClassTypeId())


def default_centre(view, gl=None, pos=None):
    """The point the orbit turns about while no centre is set, as Fusion chooses it: the
    middle of the design while all of it is on the screen, else the point of the model under
    the pointer (widget pixel `pos` of the drawing area `gl`; None: the ViewCube is dragged).
    With nothing there, what is in the middle of the window, or that spot at the design's depth."""
    cam, position, rotation = _camera(view)
    focal = orbit.focal_point(position, rotation, cam.focalDistance.getValue())
    box = design_box(view)
    if not box.isValid():
        return App.Vector(*focal)
    middle = box.Center
    if _all_seen(view, box, position, rotation):
        return middle
    if gl is None:
        gl = view.graphicsView().viewport()
    spots = [pos] if pos is not None else []
    spots.append(QtCore.QPointF(gl.width() / 2.0, gl.height() / 2.0))
    for spot in spots:
        point = _picked_point(gl, spot, view)
        if point is not None:
            return point
    depth = -orbit.in_camera(position, rotation, (middle.x, middle.y, middle.z))[2]
    if depth <= 0.0 and _in_perspective(view):
        return App.Vector(*focal)
    return App.Vector(*orbit.focal_point(position, rotation, depth))


class Turn:
    """One turn of a view, from its first movement until it is let go: the pivot, chosen
    once, and the dot that shows it."""

    def __init__(self, view, gl=None, pos=None):
        self.view = view
        self.scene = _scene_id(view)
        self.doc_name = _doc_name()
        self.point = pivot() or default_centre(view, gl, pos)
        self.held = None  # the pivot as the camera sees it (see())
        self.see()
        self.marker = PivotMarker()
        self.marker.show(view, self.point)

    def see(self):
        """Remember where the pivot is in the camera's eyes: hold() keeps it there."""
        _cam, position, rotation = _camera(self.view)
        self.held = orbit.in_camera(position, rotation, tuple(self.point))

    def hold(self):
        """The camera was turned about another point: move it to where the pivot is on the
        same pixel of the screen (and as far away) as when the turn began."""
        from pivy import coin

        cam, _position, rotation = _camera(self.view)
        x, y, z = self.held
        if cam.isOfType(coin.SoOrthographicCamera.getClassTypeId()):
            # (how far away the eye is shows nowhere; FreeCAD keeps it this near, for precision)
            z = -cam.focalDistance.getValue()
        cam.position.setValue(*orbit.camera_position(rotation, tuple(self.point), (x, y, z)))


def _scene_id(view):
    """Which view it is (FreeCAD can hand out more than one Python object for a view)."""
    return int(view.getSceneGraph().this)


def begin_turn(view, gl=None, pos=None):
    """The Turn of this view: the one going on, or a new one (default_centre's arguments)."""
    turn = _state["turn"]
    if turn is not None and turn.scene != _scene_id(view):
        end_turn()
        turn = None
    if turn is None:
        turn = _state["turn"] = Turn(view, gl, pos)
    return turn


def end_turn():
    """The view was let go: its dot goes."""
    turn, _state["turn"] = _state["turn"], None
    if _state["timer"] is not None:
        _state["timer"].stop()
    if turn is not None:
        turn.marker.clear()


def turning():
    """Whether a view is being turned now (a button or a finger is still down)."""
    return _state["turn"] is not None


REST_MS = 400


def end_soon():
    """End the turn REST_MS after the last call: a touchpad does not always say when the
    fingers leave it."""
    timer = _state["timer"]
    if timer is None:
        timer = _state["timer"] = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.setInterval(REST_MS)
        timer.timeout.connect(lambda: _safely(end_turn))
    timer.start()


def _sensitivity():
    """FreeCAD's orbit sensitivity (View preference "Sensitivity", 2 by default): its own
    orbit multiplies the turn by it when it is above 1."""
    try:
        return App.ParamGet(VIEW_PARAMS).GetFloat("Sensitivity", 2.0)
    except Exception:
        return 2.0


def turn_about_pivot(view, centre, dx, dy, width, height, settings=None):
    """Shift + middle-drag with the ViewCube set another way up: the view turns about `centre`
    and the cube's own up axis (FreeCAD's orbit knows only the design's Z) for a mouse move
    of (dx, dy) pixels, as much per pixel as FreeCAD's own orbit on a view this size.
    `settings`: (sensitivity, mode) read once for a whole drag, else read now."""
    sensitivity, how = settings if settings is not None else (_sensitivity(), mode())
    cam, position, rotation = _camera(view)
    deg_x, deg_y = orbit.degrees_per_pixel(width, height, sensitivity)
    new_position, new_rotation = orbit.orbit_camera(
        position, rotation, (centre.x, centre.y, centre.z), dx, dy, how, deg_x, deg_y, _frame()
    )
    _place(view, cam, new_position, new_rotation)


def _frame():
    """How the design's ViewCube is turned (Set Current View as Front)."""
    from . import viewcube_ui

    return viewcube_ui.frame_of(App.ActiveDocument)


def drag_camera(view, dx, dy, deg_per_pixel=viewcube.ORBIT_DEG_PER_PIXEL, deg_y=None, gl=None, pos=None):
    """The ViewCube's drag: the same orbit as Shift + middle-drag, in the chosen mode and
    about the same pivot, with its dot; whoever calls it says when it is over (end_turn, or
    end_soon). `deg_y`: another rate for up/down moves (the touchscreen's, FreeCAD's own
    orbit's per view size). `gl`, `pos`: the pointer's place in the view, where it has one."""
    centre = begin_turn(view, gl, pos).point
    cam, position, rotation = _camera(view)
    new_position, new_rotation = orbit.orbit_camera(
        position, rotation, (centre.x, centre.y, centre.z), dx, dy, mode(), deg_per_pixel, deg_y, _frame()
    )
    _place(view, cam, new_position, new_rotation)


def fit_view():
    try:
        from . import view_fit

        view_fit.fit()  # (wave 7: the design or the open sketch, never a grid)
    except Exception as exc:
        warn("fit: %s" % exc)


# -- the mouse filter -----------------------------------------------------------------------


def _is_valid(widget):
    """The widget still exists (a closed view leaves Python wrappers of deleted widgets,
    whose old address can be reused by a new view)."""
    try:
        import shiboken6

        return widget is not None and shiboken6.isValid(widget)
    except Exception:
        try:
            widget.objectName()
            return True
        except Exception:
            return False


def _same(a, b):
    """The same live Qt object (Python wrappers of one widget are not always the same)."""
    if not _is_valid(a) or not _is_valid(b):
        return False
    try:
        import shiboken6

        return shiboken6.getCppPointer(a)[0] == shiboken6.getCppPointer(b)[0]
    except Exception:
        return a is b


def _view_for(gl):
    """The 3D view whose drawing area is the widget `gl`."""
    views = []
    active = _active_view()
    if active is not None:
        views.append(active)
    try:
        for name in App.listDocuments():
            gdoc = Gui.getDocument(name)
            views.extend(gdoc.mdiViewsOfType("Gui::View3DInventor"))
    except Exception:
        pass
    for view in views:
        try:
            if _same(view.graphicsView().viewport(), gl):
                return view
        except Exception:
            continue
    return active


def _picked_point(gl, pos, view=None):
    """The point of the model under widget pixel `pos` (App.Vector), or None."""
    view = view if view is not None else _view_for(gl)
    if view is None:
        return None
    ratio = gl.devicePixelRatioF()
    x = int(round(pos.x() * ratio))
    y = int(round((gl.height() - pos.y()) * ratio))
    info = view.getObjectInfo((x, y))
    if not info:
        return None
    return App.Vector(info["x"], info["y"], info["z"])


def _fusion_mouse():
    """Fusion's Pan, Zoom, Orbit layout chosen (Preferences); another preset (SolidWorks) is
    FreeCAD's own navigation style, which handles the middle button itself."""
    try:
        from . import preferences_ui

        return preferences_ui.fusion_mouse()
    except Exception:
        return True


def _plan(modifiers):
    """What a middle press with these modifiers means, or None for FreeCAD's own handling
    (Ctrl + middle is FreeCAD's zoom drag already)."""
    if not _fusion_mouse():
        return None
    held = modifiers & MODIFIERS
    if held == QtCore.Qt.NoModifier:
        return "pan"
    if held == SHIFT:
        return "orbit"
    if held == (CTRL | SHIFT):
        return "zoom"
    return None


def _distance(a, b):
    return math.hypot(a.x() - b.x(), a.y() - b.y())


class _Press:
    """One middle-button press being handled."""

    def __init__(self, event, plan, double):
        self.pos = QtCore.QPointF(event.position())
        self.global_pos = QtCore.QPointF(event.globalPosition())
        self.modifiers = event.modifiers()
        self.buttons = event.buttons()
        self.plan = plan  # "pan", "orbit" or "zoom"
        self.double = double  # the press of a double-click
        self.forwarded = False  # FreeCAD got the press (the mouse moved)
        self.turning = False  # Fission 180 turns the camera itself (turn_about_pivot)
        self.done = False  # acted on already (a double-click): only its release is left
        self.last = QtCore.QPointF(event.position())
        # Found when the turn starts and kept for the drag (neither changes during it):
        self.settings = None  # (orbit sensitivity, orbit mode) from the preferences


class _ViewFilter(QtCore.QObject):
    """The mouse on a 3D view's drawing area (and Esc on the view) for the middle button and
    for Set Orbit Center. Never blocks FreeCAD's own handling except as described above."""

    def __init__(self):
        super().__init__()
        self.busy = False  # our own copy of an event is being handled
        self.press = None  # the middle button's press, while it is down
        self.left = None  # a left press while Set Orbit Center waits for a click
        self.view = None  # the 3D view of the middle button's drag

    def eventFilter(self, obj, event):
        try:
            if self.busy:
                return False
            kind = event.type()
            if kind == QtCore.QEvent.KeyPress:
                if (
                    _state["arming"]
                    and event.key() == QtCore.Qt.Key_Escape
                    and not event.isAutoRepeat()
                ):
                    disarm()
                    log("Set Orbit Center cancelled")
                return False
            if kind in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick):
                return self._pressed(obj, event, kind == QtCore.QEvent.MouseButtonDblClick)
            if kind == QtCore.QEvent.MouseMove:
                return self._moved(obj, event)
            if kind == QtCore.QEvent.MouseButtonRelease:
                return self._released(obj, event)
        except Exception as exc:
            self.press = None
            self.left = None
            _safely(end_turn)
            warn("orbit: %s" % exc)
        return False

    def _really_up(self, button):
        try:
            from . import pointer

            return not (pointer.buttons() & button)
        except Exception:
            return False

    def _lost_release(self, obj, event):
        """The middle button went up where the view never saw it: the drag ends here.
        FreeCAD gets the release it missed (its pan, orbit or zoom ends, with its pointer),
        then a move with no button and no key (it takes the keys of an event as held)."""
        press, self.press = self.press, None
        end_turn()
        if press is None or not press.forwarded:
            return
        pos, global_pos = QtCore.QPointF(event.position()), event.globalPosition()
        modifiers = CTRL if press.plan == "zoom" else press.modifiers
        self._forward(
            obj, QtCore.QEvent.MouseButtonRelease, pos, global_pos, MIDDLE, NONE, modifiers
        )
        self._forward(obj, QtCore.QEvent.MouseMove, pos, global_pos, NONE, NONE, NO_KEYS)
        log("middle-drag: its release went elsewhere (a dialog?); ended here")

    def _pressed(self, obj, event, double):
        button = event.button()
        if self.press is not None and button != MIDDLE and self._really_up(MIDDLE):
            self._lost_release(obj, event)  # (a press after a drag whose release was lost)
        if button == MIDDLE:
            end_turn()  # (one whose release never came)
            self.view = None
            plan = _plan(event.modifiers())
            if plan is None:
                return False
            self.press = _Press(event, plan, double)
            if double:
                # The second press of a double-click (Qt: press, release, double-click,
                # release). Acted on here, not at its release: Fit, or the pivot with Shift.
                self.press.done = True
                if plan == "pan":
                    QtCore.QTimer.singleShot(0, fit_view)
                elif plan == "orbit":
                    self._pivot_at(obj, self.press.pos)
            return True  # held back: a click does nothing, a move hands it on
        if button == LEFT and _state["arming"] and not double:
            self.left = QtCore.QPointF(event.position())
            return True  # the click is for the orbit centre, not a selection
        if button == LEFT and double:
            from . import view_edit_ui  # (the step that made what is under the mouse)

            return obj.metaObject().className() == "QOpenGLWidget" and view_edit_ui.pressed(
                obj, event
            )
        return False

    def _moved(self, obj, event):
        press = self.press
        if press is None:
            if event.buttons() & MIDDLE:  # another preset (SolidWorks): FreeCAD's own orbit
                return self._carry(obj, event, QtCore.QPointF(event.position()))
            if _state["turn"] is not None and event.buttons() == NONE and not _timed():
                end_turn()  # (its release went elsewhere)
            return False
        if not (event.buttons() & MIDDLE):
            # A move that says no button is down, in the middle of a drag: Qt sends such
            # moves of its own (a widget shown or hidden under the mouse), and dropping the
            # drag there lost the rest of it (the zoom drag did not zoom, the orbit did not
            # turn: CI #145, #148). The drag ends at its release or a new press; FreeCAD
            # does not get that move either (it ended its pan or orbit there).
            # Unless the button really is up (Qt's own record of it, hunt_navigation D): the
            # release went elsewhere (a dialog opened in the middle of the drag and took the
            # mouse). The drag ended there: FreeCAD stayed in its pan with its pan pointer,
            # and this filter kept every move from the view (nothing lit up under the mouse)
            # until the next middle press.
            if self._really_up(MIDDLE):
                self._lost_release(obj, event)
                return False
            return True
        if press.done:
            # The second press of a double-click was acted on (Fit, the pivot): a move
            # with the button still down must not start a drag that FreeCAD never sees
            # the end of (it would go on panning / orbiting / zooming by itself).
            return True
        pos = QtCore.QPointF(event.position())
        if not press.forwarded and not press.turning:
            if _distance(pos, press.pos) <= CLICK_SLOP:
                return True  # still a click
            if press.plan == "orbit":
                self.view = _view_for(obj)
                if self.view is not None:
                    begin_turn(self.view, obj, press.pos)
            if self.view is not None and is_constrained() and _frame() != viewcube.STRAIGHT:
                press.turning = True
                # From here, not from the press: FreeCAD's own orbit drops the first move
                # of a drag too, so the two turn the same amount for the same drag.
                press.last = pos
                press.settings = (_sensitivity(), mode())
            else:
                modifiers = CTRL if press.plan == "zoom" else press.modifiers
                self._forward(
                    obj,
                    QtCore.QEvent.MouseButtonPress,
                    press.pos,
                    press.global_pos,
                    MIDDLE,
                    press.buttons,
                    modifiers,
                )
                press.forwarded = True
        if press.turning:
            dx, dy = pos.x() - press.last.x(), pos.y() - press.last.y()
            press.last = pos
            centre = begin_turn(self.view, obj, pos).point
            turn_about_pivot(
                self.view, centre, dx, dy, obj.width(), obj.height(), press.settings
            )
            return True
        if press.plan == "zoom":
            self._forward(
                obj,
                QtCore.QEvent.MouseMove,
                pos,
                event.globalPosition(),
                QtCore.Qt.NoButton,
                event.buttons(),
                CTRL,
            )
            return True
        if press.plan == "orbit" or event.buttons() & (LEFT | QtCore.Qt.RightButton):
            # (a second button pressed during a pan makes FreeCAD orbit)
            return self._carry(obj, event, press.pos)
        return False  # pan: the real move goes on to FreeCAD

    def _carry(self, obj, event, start):
        """Hand FreeCAD a move that may turn the view, and when it did, put the camera back to
        where the pivot has not moved on the screen. FreeCAD turns about the middle of the
        window; the picture is drawn once, after both. `start`: where the drag began, for the
        choice of the pivot when nobody knew that this drag turns the view."""
        view = self.view = self.view or _view_for(obj)
        if view is None:
            return False
        cam, position, rotation = _camera(view)
        self._forward(
            obj,
            QtCore.QEvent.MouseMove,
            event.position(),
            event.globalPosition(),
            NONE,
            event.buttons(),
            event.modifiers(),
        )
        _cam, new_position, new_rotation = _camera(view)
        turn = _state["turn"]
        if new_rotation == rotation:
            if turn is not None and new_position != position:
                end_turn()  # (Shift let go in the middle of the drag: FreeCAD pans now)
            return True
        if turn is None:
            cam.position.setValue(*position)
            cam.orientation.setValue(*rotation)
            turn = begin_turn(view, obj, start)
            cam.orientation.setValue(*new_rotation)
        turn.hold()
        return True

    def _released(self, obj, event):
        button = event.button()
        if button == MIDDLE:
            end_turn()
        if button == MIDDLE and self.press is not None:
            press, self.press = self.press, None
            if press.turning or press.done:
                return True
            if press.forwarded:
                if press.plan == "zoom":
                    self._forward(
                        obj,
                        QtCore.QEvent.MouseButtonRelease,
                        event.position(),
                        event.globalPosition(),
                        MIDDLE,
                        event.buttons(),
                        CTRL,
                    )
                    return True
                return False
            # A click: the button went up without a move to speak of. Nothing for a plain
            # one (Fusion); with Shift, the orbit centre.
            if press.plan == "orbit":
                self._pivot_at(obj, press.pos)
            return True
        if button == LEFT and self.left is not None:
            start, self.left = self.left, None
            if not _state["arming"]:
                return False
            disarm()
            if _distance(QtCore.QPointF(event.position()), start) <= CLICK_SLOP:
                if not self._pivot_at(obj, event.position()):
                    from . import commands

                    commands.tell(tr("Nothing under the mouse: the orbit centre was not changed"))
            return True
        if button == LEFT:
            from . import view_edit_ui

            return view_edit_ui.released()
        return False

    def _pivot_at(self, obj, pos):
        """The orbit centre goes to the model point under widget pixel `pos` (from a timer,
        never inside the event). False when nothing of the model is there."""
        point = _picked_point(obj, pos)
        if point is None:
            return False
        view = _view_for(obj)
        QtCore.QTimer.singleShot(0, lambda: _safely(set_pivot, point, view))
        return True

    def _forward(self, obj, kind, pos, global_pos, button, buttons, modifiers):
        """Hand FreeCAD a copy of a mouse event (it comes back through this filter, which
        lets it pass)."""
        copy = QtGui.QMouseEvent(
            kind, QtCore.QPointF(pos), QtCore.QPointF(global_pos), button, buttons, modifiers
        )
        self.busy = True
        try:
            QtWidgets.QApplication.sendEvent(obj, copy)
        finally:
            self.busy = False


def _safely(step, *args):
    try:
        step(*args)
    except Exception as exc:
        warn("orbit: %s" % exc)


# -- turning it on and off ------------------------------------------------------------------


def _view_widgets():
    """(drawing area, viewer) of every open 3D view: the mouse goes to the drawing area
    (a QOpenGLWidget), the keyboard to the viewer around it."""
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    if area is None:
        return []
    found = []
    for sub in area.subWindowList():
        for widget in sub.findChildren(QtWidgets.QWidget):
            if widget.metaObject().className() != "QOpenGLWidget":
                continue
            viewer = widget.parentWidget()
            while viewer is not None:
                if viewer.metaObject().className() == "Gui::View3DInventorViewer":
                    break
                viewer = viewer.parentWidget()
            found.append(widget)
            if viewer is not None:
                found.append(viewer)
    return found


def _install():
    if _state["filter"] is None:
        return
    try:
        widgets = _view_widgets()
    except RuntimeError:
        return
    _state["widgets"] = [w for w in _state["widgets"] if _is_valid(w)]  # closed views go
    for widget in widgets:
        try:
            if not any(_same(widget, w) for w in _state["widgets"]):
                widget.installEventFilter(_state["filter"])
                _state["widgets"].append(widget)
        except RuntimeError:
            pass  # the view of a design being closed


def enable():
    """Fission 180's interface turned on: the filter on every 3D view, now and later ones."""
    _state["on"] = True
    if _state["filter"] is None:
        _state["filter"] = _ViewFilter()
    _install()
    try:
        area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
        if area is not None and _state["area"] is None:
            area.subWindowActivated.connect(lambda *_: _state["on"] and _install())
            _state["area"] = area
    except Exception as exc:
        warn("orbit: %s" % exc)
    try:
        if _state["observer"] is None:
            _state["observer"] = _DocObserver()
            App.addDocumentObserver(_state["observer"])
    except Exception as exc:
        _state["observer"] = None
        warn("orbit centre: cannot follow closing designs: %s" % exc)


def disable():
    """Fission 180's interface turned off: FreeCAD's own mouse, no dots left in any view."""
    _state["on"] = False
    disarm()
    filt, _state["filter"] = _state["filter"], None
    for widget in _state["widgets"]:
        try:
            if filt is not None and _is_valid(widget):
                widget.removeEventFilter(filt)
        except RuntimeError:
            pass
    _state["widgets"] = []
    observer, _state["observer"] = _state["observer"], None
    if observer is not None:
        try:
            App.removeDocumentObserver(observer)
        except Exception:
            pass
    _clear_all_pivots()


# -- commands -------------------------------------------------------------------------------


class _Command:
    title = ""
    tip = ""

    def GetResources(self):
        return {"MenuText": self.title, "ToolTip": self.tip}

    def IsActive(self):
        return True

    def Activated(self):
        try:
            self.run()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))


class OrbitConstrainedCommand(_Command):
    title = tr("Constrained Orbit")
    tip = tr("Shift + middle-drag turns the model about its up axis and tilts it; it never rolls")

    def run(self):
        set_mode(orbit.CONSTRAINED)


class OrbitFreeCommand(_Command):
    title = tr("Free Orbit")
    tip = tr("Shift + middle-drag tumbles the model in any direction, rolling included")

    def run(self):
        set_mode(orbit.FREE)


def _has_view():
    """The two centre commands need a design with a 3D view (Set would otherwise wait for
    a click that can never come)."""
    try:
        return _active_view() is not None
    except Exception:
        return False


class SetOrbitCenterCommand(_Command):
    title = tr("Set Orbit Center")
    tip = tr("The next click on the model sets the point the orbit turns about")

    def IsActive(self):
        return _has_view()

    def run(self):
        arm()


class ResetOrbitCenterCommand(_Command):
    title = tr("Reset Orbit Center")
    tip = (
        tr("The orbit turns about the middle of the design again, or about the point under the "
        "pointer when part of the design is out of view")
    )

    def IsActive(self):
        return _has_view()

    def run(self):
        disarm()
        clear_pivot()


COMMANDS = {
    "Fission180_OrbitConstrained": OrbitConstrainedCommand,
    "Fission180_OrbitFree": OrbitFreeCommand,
    "Fission180_SetOrbitCenter": SetOrbitCenterCommand,
    "Fission180_ResetOrbitCenter": ResetOrbitCenterCommand,
}
