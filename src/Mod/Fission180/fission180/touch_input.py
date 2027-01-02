# SPDX-License-Identifier: LGPL-2.1-or-later
"""Touch on a phone or tablet: flat mode, the Android app on a device with no VR runtime (the
normal Fission window on the screen, used with fingers). What the fingers do and why:
touch_input_core.py. Flat mode calls install(main_window) when it switches to flat and
remove() if it ever switches back; on a PC (desktop or PC VR) and on the Quest nothing calls
it and nothing here runs.

Built on what a PC touchscreen already has (touch_ui.py, touch_core.py: the 3D view takes Qt's
touch events, one finger orbits, two pan and pinch, a tap clicks, a long press right-clicks),
with what a phone needs on top:
- the limits in millimetres of the screen (its dots per inch), not in pixels: on a phone's
  sharp screen 8 pixels is under half a millimetre and every tap would orbit;
- a one-finger drag that starts on a drag handle (Extrude's arrow, a ball on a path, the angle
  disc: handles3d.SHOWN) drags it like the mouse; any other one-finger drag orbits, also while
  a command's panel is open (in a sketch one finger stays the mouse, as on a PC);
- while a finger drags a handle the left button counts as held (pointer.set_held): the
  handles end a drag when the button is up (pickpanel.Arrow), and a finger's mouse events,
  sent by Fission, never change Qt's own button state;
- a double tap on empty space fits the design in the view;
- finger scrolling (Qt's QScroller) on the scroll areas of every window: the browser, the
  timeline, a command's panel, Change Parameters, lists and drop-downs (never the 3D view nor
  text being typed); looked for again every SCAN_MS for windows that open later;
- FreeCAD's pick radius in millimetres too (touch_input_core.PICK_MM); the value before is
  kept in Fission's own preferences and given back by remove() (also after a crash: the next
  install keeps the first value kept).
No-op (install returns False) when this Qt has no touch support. Never lets an exception out
of a timer or event handler: one report line, Fission goes on.
"""

from . import layout_items, log, screens, warn
from . import touch_input_core as core
from .compat import QtCore, QtGui, QtWidgets

VIEW = "User parameter:BaseApp/Preferences/View"  # no-tr
OWN = "User parameter:BaseApp/Preferences/Mod/Fission180/FlatTouch"  # no-tr
SCAN_MS = 2000  # how often new scroll areas are looked for
SCROLLED = "fission180TouchScroll"  # (property: the scroll area has finger scrolling)
MODES = "fission180TouchScrollModes"  # (property: an item view's scroll modes before)

_state = {
    "on": False,
    "clock": core.Clock(),
    "filter": None,  # the flat _FlatFilter on the 3D views (touch_ui's filter while on)
    "before": None,  # touch_ui's filter before install
    "limits": None,  # touch_input_core.limits for this screen
    "pick": None,  # the pick radius set
    "dpi": None,  # (physical dpi, device pixel ratio) used
    "timer": None,
    "scrolled": 0,  # scroll areas given finger scrolling
    "window": None,
    "warned": set(),
}


def _warn_once(what, exc):
    key = "%s: %s" % (what, exc)
    if key not in _state["warned"]:
        _state["warned"].add(key)
        warn("touch: %s" % key)


def available():
    """Qt has touch support here (Qt 6's touch points and QScroller)."""
    return hasattr(QtGui, "QEventPoint") and hasattr(QtWidgets, "QScroller")


def installed():
    return _state["on"]


def clock():
    """The clock the gestures are timed by (tests drive it: touch_input_core.Clock)."""
    return _state["clock"]


def limits():
    return dict(_state["limits"] or {})


# -- the 3D view ---------------------------------------------------------------------------
def _in_sketch():
    try:
        import FreeCADGui as Gui

        doc = Gui.ActiveDocument
        edited = doc.getInEdit() if doc is not None else None
        obj = getattr(edited, "Object", None)
        return obj is not None and obj.isDerivedFrom("Sketcher::SketchObject")
    except Exception:
        return False


def _on_handle(gl, x, y):
    """A drag handle under the finger: one of Fission's own (handles3d.SHOWN: grabbed by
    where they are on the screen) or a Coin dragger (Extrude's arrows and taper disc:
    profile_pick.handle_at, within the pick radius)."""
    from . import handles3d, profile_pick
    from .touchpad_ui import _parts

    position = core.coin_position(x, y, gl.height(), gl.devicePixelRatioF())
    if handles3d.under(position) is not None:
        return True
    view = _parts(gl)[0]
    radius = int(round(_state["pick"] or core.PICK_RANGE[0]))
    return view is not None and profile_pick.handle_at(view, position, radius=radius)


def _on_model(view, gl, x, y):
    position = core.coin_position(x, y, gl.height(), gl.devicePixelRatioF())
    return bool(view.getObjectInfo((int(position[0]), int(position[1]))))


def _held(buttons):
    try:
        from . import pointer

        pointer.set_held(buttons)
    except Exception as exc:
        _warn_once("button state", exc)  # no-tr


def _filter_class():
    from . import touch_core, touch_ui

    class _FlatFilter(touch_ui._Filter):
        """touch_ui's filter with a phone's limits, the handle test, the held button and
        the double tap's fit (touch_ui._Filter's now / mouse_like_at / _do)."""

        def __init__(self, tracker_limits):
            super().__init__()
            self.tracker = touch_core.Tracker(limits=tracker_limits)
            self.holding = False

        def now(self):
            return _state["clock"].now()

        def mouse_like_at(self, widget, down):
            try:
                if _in_sketch():
                    return True
                if not down:
                    return False
                x, y = down[min(down)]
                return core.one_finger_is_mouse(False, _on_handle(widget, x, y))
            except Exception as exc:
                _warn_once("what is under the finger", exc)  # no-tr
                return touch_ui._mouse_like()

        def _do(self, actions):
            for action in actions or []:
                what = action[0]
                if what == "double_click" and self._fit(action[1], action[2]):
                    continue
                if what == "press":
                    self.holding = True
                    _held(QtCore.Qt.LeftButton)
                try:
                    super()._do([action])
                finally:
                    if what == "release" and self.holding:
                        self.holding = False
                        _held(None)

        def _fit(self, x, y):
            """A double tap on empty space: the design fits the view (True when done)."""
            try:
                from .touchpad_ui import _parts

                view, gl, _viewer = _parts(self.widget)
                if view is None or core.double_tap(_on_model(view, gl, x, y)) != "fit":
                    return False
                from . import orbit_ui

                orbit_ui.fit_view()
                if not _state.get("fit_told"):
                    _state["fit_told"] = True
                    log("touch: a double tap on empty space fits the design in the view")
                return True
            except Exception as exc:
                _warn_once("double tap", exc)  # no-tr
                return False

    return _FlatFilter


def _swap_filter(new):
    """touch_ui's filter on the 3D views becomes `new` (now if touch_ui is on, else when
    Fission's interface turns it on). Returns the one it replaced."""
    from . import touch_ui, view_hooks

    old = touch_ui._state["filter"]
    if old is not None and old is not new:
        view_hooks.remove(old, touch_ui.PROPERTY)
    touch_ui._state["filter"] = new
    if touch_ui._state["on"]:
        touch_ui._install()
    return old


# -- the pick radius ---------------------------------------------------------------------
def _set_pick_radius(radius):
    import FreeCAD as App

    view, own = App.ParamGet(VIEW), App.ParamGet(OWN)
    if not own.GetBool("PickRadiusKept", False):
        own.SetFloat("PickRadiusBefore", view.GetFloat("PickRadius", 5.0))
        own.SetBool("PickRadiusKept", True)
    view.SetFloat("PickRadius", float(radius))


def _give_back_pick_radius():
    import FreeCAD as App

    view, own = App.ParamGet(VIEW), App.ParamGet(OWN)
    if own.GetBool("PickRadiusKept", False):
        view.SetFloat("PickRadius", own.GetFloat("PickRadiusBefore", 5.0))
        own.SetBool("PickRadiusKept", False)


# -- finger scrolling in panels and lists ------------------------------------------------------
def _classes(widget):
    names = []
    meta = widget.metaObject()
    while meta is not None:
        names.append(meta.className())
        meta = meta.superClass()
    return names


def _editable(widget):
    try:
        return not widget.isReadOnly()
    except Exception:
        return False


def _per_pixel(area):
    """An item view scrolls by pixels (a finger needs the list to follow it); its modes before
    are kept on it for remove()."""
    view = QtWidgets.QAbstractItemView
    mode = view.ScrollMode.ScrollPerPixel
    area.setProperty(MODES, "%d,%d" % (_value(area.verticalScrollMode()), _value(area.horizontalScrollMode())))
    area.setVerticalScrollMode(mode)
    area.setHorizontalScrollMode(mode)


def _value(enum):
    return int(getattr(enum, "value", enum))


def _calm(viewport):
    """No bounce past the ends (a CAD panel, not a photo gallery)."""
    try:
        props_type = QtWidgets.QScrollerProperties
        scroller = QtWidgets.QScroller.scroller(viewport)
        props = scroller.scrollerProperties()
        off = props_type.OvershootPolicy.OvershootAlwaysOff
        for metric in (
            props_type.ScrollMetric.HorizontalOvershootPolicy,
            props_type.ScrollMetric.VerticalOvershootPolicy,
        ):
            props.setScrollMetric(metric, off)
        scroller.setScrollerProperties(props)
    except Exception as exc:
        _warn_once("scroll overshoot", exc)  # no-tr


def _scroll(area):
    """Finger scrolling on one scroll area (True when given now)."""
    if area.property(SCROLLED):
        return False
    classes = _classes(area)
    if not core.wants_scroller(classes, _editable(area)):
        area.setProperty(SCROLLED, "never")
        return False
    viewport = area.viewport()
    if viewport is None:
        return False
    QtWidgets.QScroller.grabGesture(viewport, QtWidgets.QScroller.ScrollerGestureType.TouchGesture)
    if core.is_item_view(classes):
        _per_pixel(area)
    _calm(viewport)
    area.setProperty(SCROLLED, "yes")
    return True


def _windows():
    app = QtWidgets.QApplication.instance()
    if app is None:
        return []
    # (is_widget: Qt can hand over a layout item's Python object for a window, layout_items.py)
    return [
        w
        for w in app.topLevelWidgets()
        if layout_items.is_widget(w) and (w.isVisible() or w is _state["window"])
    ]


def scan():
    """Finger scrolling on every scroll area not seen yet (each window shown now). Returns
    how many got it."""
    added = 0
    if not _state["on"]:
        return 0
    for window in _windows():
        try:
            areas = window.findChildren(QtWidgets.QAbstractScrollArea)
            if isinstance(window, QtWidgets.QAbstractScrollArea):
                areas.append(window)
            for area in areas:
                try:
                    if _scroll(area):
                        added += 1
                except RuntimeError:
                    pass  # (a window being closed)
                except Exception as exc:
                    _warn_once("finger scrolling on %s" % area.metaObject().className(), exc)  # no-tr
        except RuntimeError:
            pass
        except Exception as exc:
            _warn_once("finger scrolling", exc)  # no-tr
    _state["scrolled"] += added
    return added


def _scan_tick():
    try:
        scan()
    except Exception as exc:
        _warn_once("finger scrolling", exc)  # no-tr


def _unscroll_all():
    app = QtWidgets.QApplication.instance()
    if app is None:
        return
    for window in app.topLevelWidgets():
        try:
            if not layout_items.is_widget(window):
                continue
            for area in window.findChildren(QtWidgets.QAbstractScrollArea):
                if area.property(SCROLLED) != "yes":
                    if area.property(SCROLLED):
                        area.setProperty(SCROLLED, None)
                    continue
                QtWidgets.QScroller.ungrabGesture(area.viewport())
                modes = area.property(MODES)
                if modes:
                    vertical, horizontal = (int(v) for v in str(modes).split(","))
                    mode = QtWidgets.QAbstractItemView.ScrollMode
                    area.setVerticalScrollMode(mode(vertical))
                    area.setHorizontalScrollMode(mode(horizontal))
                    area.setProperty(MODES, None)
                area.setProperty(SCROLLED, None)
        except RuntimeError:
            pass
        except Exception as exc:
            _warn_once("finger scrolling off", exc)  # no-tr


# -- on and off ------------------------------------------------------------------------------
def _screen_of(window):
    try:
        return screens.of(window)
    except Exception:
        return QtGui.QGuiApplication.primaryScreen()


def _step(what, fn, *args):
    try:
        return fn(*args)
    except Exception as exc:
        warn("touch: %s: %s" % (what, exc))
        return None


def install(main_window=None, dpi=None):
    """Flat mode on a phone or tablet: touch as described above. `dpi`: the screen's physical
    dots per inch (tests pretend to be a phone; default: the screen's own). Returns True when
    on (False: this Qt has no touch support, nothing changed)."""
    try:
        if _state["on"]:
            return True
        if not available():
            log("touch: this Qt has no touch support: flat mode keeps the mouse only")
            return False
        if main_window is None:
            import FreeCADGui as Gui

            main_window = Gui.getMainWindow()
        _state["window"] = main_window
        screen = _screen_of(main_window)
        physical = dpi if dpi is not None else (screen.physicalDotsPerInch() if screen else None)
        ratio = screen.devicePixelRatio() if screen is not None else 1.0
        _state["dpi"] = (core.screen_dpi(physical), ratio)
        _state["limits"] = core.limits(physical, ratio)
        _state["pick"] = core.pick_radius(physical)
        _state["on"] = True
        _state["filter"] = _step("3D view gestures", lambda: _filter_class()(_state["limits"]))  # no-tr
        if _state["filter"] is not None:
            _state["before"] = _step("3D view gestures", _swap_filter, _state["filter"])  # no-tr
        _step("pick radius", _set_pick_radius, _state["pick"])  # no-tr
        _step("finger scrolling", scan)  # no-tr
        timer = _state["timer"]
        if timer is None:
            timer = _state["timer"] = QtCore.QTimer()
            timer.setInterval(SCAN_MS)
            timer.timeout.connect(_scan_tick)
        timer.start()
        log(
            "touch: phone/tablet gestures on (%.0f dpi, ratio %.2f: a drag starts after %.0f px, "
            "pick radius %.0f px; %d scroll areas)"
            % (_state["dpi"][0], ratio, _state["limits"]["drag_px"], _state["pick"], _state["scrolled"])
        )
        return True
    except Exception as exc:
        warn("touch: install: %s" % exc)
        return _state["on"]


def remove():
    """Back to the PC's touch handling: touch_ui's own filter, the pick radius kept before,
    no finger scrolling."""
    try:
        if not _state["on"]:
            return
        _state["on"] = False
        if _state["timer"] is not None:
            _state["timer"].stop()
        from . import touch_ui

        before = _state["before"]
        if before is None or before is _state["filter"]:
            before = touch_ui._Filter()
        _step("3D view gestures", _swap_filter, before)  # no-tr
        flt = _state["filter"]
        if flt is not None and getattr(flt, "holding", False):
            _held(None)
        _state["filter"] = _state["before"] = None
        _step("pick radius", _give_back_pick_radius)  # no-tr
        _step("finger scrolling", _unscroll_all)  # no-tr
        _state["scrolled"] = 0
        log("touch: phone/tablet gestures off")
    except Exception as exc:
        warn("touch: remove: %s" % exc)
