# SPDX-License-Identifier: LGPL-2.1-or-later
"""Showing a moment of a storyboard in the 3D view, without touching the design (ANIMATION
workspace, docs/fission180/parity/animation.md).

Nothing of the document changes: a component is *drawn* somewhere else by giving its view
another transform (ViewObject.setTransformation: the Placement stays), hidden by switching
its display off (its SwitchNode: Visibility stays), shown although the design hides it by
switching that display on (Visibility stays false), faded with a material of our own in front
of it; callouts and trail lines are nodes of our own over the model. restore() puts every
view back on its component's Placement and takes our nodes out, so the Design workspace finds
the design exactly as it left it and the design is not marked as changed.

    show(doc, board, t, camera=False)   the storyboard (animation_core data) at time t
    restore(doc)                        everything back as the design has it
    shown_placement(doc, name)          where a component is drawn now (read from the view)
    hidden_names(doc)                   the components we switched off
    camera_of(view) / set_camera(view, camera)
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import animation, pointer, warn
from . import animation_core as core
from .neon_scene_core import Live

V = App.Vector
FADE_NAME = "Fission180AnimationFade"
TRAIL = Live((0.20, 0.55, 0.95), "pick")
PIN_ON = (0.20, 0.75, 0.30)  # a callout tied to a component (Fusion: green pin)
PIN_FREE = (0.90, 0.25, 0.20)  # a callout in space (red pin)
SLACK, VR_SLACK = 1e-3, 0.2  # (_seen: on the desktop, in the headset)
LEADER_PX = (36.0, 28.0)  # a callout's text: this far right and up of its pin, on the screen

_STATE = {}  # document name -> _Shown


class _Shown:
    def __init__(self):
        self.moved = {}  # component name -> the matrix elements its view has now
        self.hidden = {}  # component name -> its switch's child before we hid it
        self.shown = set()  # components hidden in the design that we draw (switch on)
        self.inside = {}  # such a component -> [names of what in it we switched on too]
        self.faded = {}  # component name -> our material node
        self.solids = {}  # component name -> {see-through solid's name: our node} (fades)
        self.extras = {}  # sketch / plane / joint mark name -> its switch's child before
        self.extras_key = None
        self.overlay = None
        self.overlay_key = None
        self.last = None  # (storyboard, time) the overlay was drawn for (follow_view)
        self.seen = []  # _seen() of the callouts as they are drawn now
        self.callouts = []  # [(action id, text, point)] drawn now (tests)
        self.leaders = []  # [(action id, pin, text point)] the callouts' leader lines (tests)
        self.trails = 0
        self.homes = (None, {})  # (doc_epoch count, {component name: _key(its Placement)})
        self.drawn = (None, {})  # (doc_epoch count, {component name: (offset, opacity) as drawn})


def view_of(doc):
    """The design's 3D view (not a drawing's page), or None."""
    try:
        gdoc = Gui.getDocument(doc.Name)
        views = gdoc.mdiViewsOfType("Gui::View3DInventor")
        return views[0] if views else None
    except Exception:
        return None


def _vobj(comp):
    try:
        return comp.ViewObject
    except Exception:
        return None


def _key(placement):
    m = placement.toMatrix()
    return tuple(round(c, 9) for c in m.A)


# -- showing ---------------------------------------------------------------------------------
def show(doc, board, t, camera=False):
    """Draw the storyboard `board` at time t. camera True: the view goes where the
    storyboard's View actions put it at that time (when it has any)."""
    if doc is None or not App.GuiUp:
        return
    state = _STATE.setdefault(doc.Name, _Shown())
    try:
        t = float(t)
        offsets = core.offsets_at(board, t)
        opacity = animation.opacity_of(doc, board, t)
        epoch = _epoch()
        if epoch is None or state.drawn[0] != epoch:
            state.drawn = (epoch, {})
            for name in state.moved:  # (a Placement set again, even to what it was, drew it at home)
                state.moved[name] = None
        drawn = state.drawn[1]
        for comp in animation.movables(doc):
            # (what moves or fades now only: a playback of a big assembly asked every part's view
            # for its state at every picture, and the headset has a few ms for a picture)
            name = comp.Name
            now = (offsets.get(name), opacity.get(name, 1.0))
            was = drawn.get(name)
            if was == now:
                continue
            vobj = _vobj(comp)
            if vobj is None:
                continue
            if was is None or was[0] != now[0]:
                _place(state, comp, vobj, animation.placed(comp, now[0]))
            if was is None or was[1] != now[1]:
                _visible(state, comp, vobj, now[1])
            if epoch is not None:
                drawn[name] = now
        _hide_extras(doc, state)
        _overlay(doc, state, board, t)
        if camera:
            cam = core.camera_at(board, t)
            view = view_of(doc)
            if cam is not None and view is not None:
                set_camera(view, cam)
    except Exception as exc:
        warn("animation view: %s" % exc)


def is_extra(obj):
    """What the ANIMATION workspace does not draw: sketches, construction geometry, the
    origins and the joints' marks. Fusion shows the components' bodies only there (Autodesk
    forum: Animation, Simulation and CAM "do not display default construction geometry on
    the canvas"); a storyboard is what the published video shows, and an offset plane or a
    joint's mark standing in it was a hitch of the book's final project."""
    try:
        if obj.isDerivedFrom("Sketcher::SketchObject") or obj.isDerivedFrom("Part::Datum"):
            return True
        if obj.TypeId in ("App::Plane", "App::Line", "App::Point"):
            return True
        if obj.TypeId == "App::FeaturePython":
            from . import joints

            return (
                joints.is_joint(obj)
                or joints.is_helper(obj)
                or joints.is_joint_origin(obj)
                or "ObjectToGround" in obj.PropertiesList
            )
    except Exception:
        pass
    return False


def _hide_extras(doc, state):
    """Switch the display of every extra off (its Visibility stays: nothing of the design
    changes). Looked at again only when the design gained or lost an object."""
    key = len(doc.Objects)
    if state.extras_key == key:
        return
    state.extras_key = key
    for obj in doc.Objects:
        if obj.Name in state.extras or not is_extra(obj):
            continue
        try:
            switch = obj.ViewObject.SwitchNode
            child = int(switch.whichChild.getValue())
            if child >= 0:
                state.extras[obj.Name] = child
                switch.whichChild = -1
        except Exception:
            continue


def _show_extras(doc, state):
    for name, child in list(state.extras.items()):
        obj = doc.getObject(name)
        try:
            vobj = obj.ViewObject if obj is not None else None
            if vobj is not None and vobj.Visibility:
                vobj.SwitchNode.whichChild = child
        except Exception as exc:
            warn("animation view: %s" % exc)
    state.extras = {}
    state.extras_key = None


def hidden_extras(doc):
    """Names of the sketches, planes and joint marks switched off for the workspace (tests)."""
    state = _STATE.get(doc.Name) if doc is not None else None
    return set(state.extras) if state is not None else set()


def _epoch():
    """doc_epoch's count (it moves with every change of a design), or None without its watch."""
    try:
        from . import doc_epoch

        return doc_epoch.value() if doc_epoch.installed() else None
    except Exception:
        return None


def _home_key(state, comp):
    """_key(comp.Placement), kept per component while the design is unchanged: every frame
    of a playback asked it of every component. doc_epoch's count moves with any change of a
    Placement (and undo / redo); without that watch it is worked out every time."""
    epoch = _epoch()
    if epoch is None:
        return _key(comp.Placement)
    if state.homes[0] != epoch:
        state.homes = (epoch, {})
    homes = state.homes[1]
    home = homes.get(comp.Name)
    if home is None:
        home = homes[comp.Name] = _key(comp.Placement)
    return home


def _place(state, comp, vobj, placement):
    key = _key(placement)
    home = _home_key(state, comp)
    if state.moved.get(comp.Name, home) == key:
        return
    vobj.setTransformation(placement.toMatrix())
    if key == home:
        state.moved.pop(comp.Name, None)
    else:
        state.moved[comp.Name] = key


def _visible(state, comp, vobj, opacity):
    name = comp.Name
    switch = vobj.SwitchNode
    if opacity <= 0.0:
        if name in state.shown:  # (hidden in the design: back to its own state, off)
            state.shown.discard(name)
            switch.whichChild = -1
            _inside_off(state, comp)
        elif int(switch.whichChild.getValue()) >= 0:  # (also one that the design showed again meanwhile)
            state.hidden[name] = int(switch.whichChild.getValue())
            switch.whichChild = -1
        _fade(state, comp, vobj, None)
        return
    if name in state.hidden:
        switch.whichChild = state.hidden.pop(name)
    if int(switch.whichChild.getValue()) < 0:
        # hidden in the design, shown by the storyboard: its display on, its eye unchanged
        switch.whichChild = _shown_child(vobj)
        state.shown.add(name)
    if name in state.shown:  # (and what the design hid along with it: its bodies)
        _inside_on(state, comp)
    _fade(state, comp, vobj, None if opacity >= 1.0 else opacity)


def _inside_on(state, comp):
    done = state.inside.setdefault(comp.Name, [])
    for obj in animation.hidden_with(comp):
        vobj = _vobj(obj)
        try:
            if vobj is not None and int(vobj.SwitchNode.whichChild.getValue()) < 0:
                vobj.SwitchNode.whichChild = _shown_child(vobj)
                if obj.Name not in done:
                    done.append(obj.Name)
        except Exception as exc:
            warn("animation view: %s" % exc)


def _inside_off(state, comp):
    doc = comp.Document
    for name in state.inside.pop(comp.Name, []):
        obj = doc.getObject(name)
        vobj = _vobj(obj) if obj is not None else None
        try:
            if vobj is not None and not vobj.Visibility:
                vobj.SwitchNode.whichChild = -1
        except Exception as exc:
            warn("animation view: %s" % exc)


def _shown_child(vobj):
    """The child of a view's switch that draws it (a component has one: "Group")."""
    try:
        switch = vobj.SwitchNode
        if switch.getNumChildren() > 1:
            modes = list(vobj.listDisplayModes())
            if vobj.DisplayMode in modes:
                return min(modes.index(vobj.DisplayMode), switch.getNumChildren() - 1)
    except Exception:
        pass
    return 0


def _fade(state, comp, vobj, opacity):
    node = state.faded.get(comp.Name)
    if opacity is None:
        if node is not None:
            _take_out(vobj, node)
            del state.faded[comp.Name]
        _solids_unfaded(state, comp)
        return
    try:
        solids = _solids(comp)
        if node is None:
            node = _fade_node()
            # Each solid gets a node of its own (its own see-through look kept: an override
            # higher up would win over it); a component without bodies is faded whole.
            if not solids:
                vobj.RootNode.insertChild(node, 0)
            state.faded[comp.Name] = node
        node.transparency.setValue(max(0.0, min(1.0, 1.0 - opacity)))
        _solids_faded(state, comp, opacity, solids)
    except Exception as exc:
        warn("animation fade: %s" % exc)


def _solids(comp):
    """[(view object, own see-through 0..1)] of the solids in `comp` (its bodies' results, at
    any depth)."""
    from . import components

    out = []
    try:
        for body in components.bodies_in(comp.Document, comp, recursive=True):
            tip = getattr(body, "Tip", None)
            vobj = _vobj(tip) if tip is not None else None
            if vobj is not None:
                out.append((vobj, float(getattr(vobj, "Transparency", 0) or 0) / 100.0))
    except Exception as exc:
        warn("animation fade: %s" % exc)
    return out


def _solids_faded(state, comp, opacity, solids):
    kept = state.solids.setdefault(comp.Name, {})
    for vobj, own in solids:
        name = vobj.Object.Name
        node = kept.get(name)
        if node is None:
            node = _fade_node()
            vobj.RootNode.insertChild(node, 0)
            kept[name] = node
        node.transparency.setValue(core.faded_amount(own, opacity))


def _solids_unfaded(state, comp):
    doc = comp.Document
    for name, node in state.solids.pop(comp.Name, {}).items():
        obj = doc.getObject(name)
        _take_out(_vobj(obj) if obj is not None else None, node)


def _fade_node():
    from pivy import coin

    node = coin.SoMaterial()
    node.setName(FADE_NAME)
    for field in (
        node.ambientColor,
        node.diffuseColor,
        node.specularColor,
        node.emissiveColor,
        node.shininess,
    ):
        field.setIgnored(True)
    node.setOverride(True)
    node.ref()  # ours: kept alive while it is out of the scene
    return node


def _take_out(vobj, node):
    try:
        root = vobj.RootNode if vobj is not None else None
        if root is not None:
            index = root.findChild(node)
            if index >= 0:
                root.removeChild(index)
    except Exception as exc:
        warn("animation fade: %s" % exc)
    try:
        node.unref()
    except Exception:
        pass


def _text_colour():
    """Dark text on a light view, light text on a dark one."""
    try:
        value = App.ParamGet("User parameter:BaseApp/Preferences/View").GetUnsigned(
            "BackgroundColor", 0x3A3A3AFF
        )
        r, g, b = (value >> 24) & 255, (value >> 16) & 255, (value >> 8) & 255
        return (0.05, 0.05, 0.05) if (r + g + b) / 3.0 > 140 else (1.0, 1.0, 1.0)
    except Exception:
        return (1.0, 1.0, 1.0)


def _overlay(doc, state, board, t):
    """Callouts (a pin and its text) and trail lines, drawn over the model."""
    callouts = animation.callout_points(doc, board, t)
    trails = bool(board.get("trails"))
    view = view_of(doc)
    if view is None:
        return
    key = (
        tuple(
            (a["id"], a["text"], round(p.x, 4), round(p.y, 4), round(p.z, 4)) for a, p in callouts
        ),
        _trail_key(doc, board) if trails else None,
    )
    state.last = (board, t)
    seen = _seen(view, [point for _act, point in callouts])
    if key == state.overlay_key and not _looks_other(seen, state.seen):
        return
    state.overlay_key, state.seen = key, seen
    if not callouts and not trails:
        _drop_overlay(state)
        return
    from . import handles3d

    if state.overlay is None:
        state.overlay = handles3d.Overlay(view)
    overlay = state.overlay
    overlay.clear()
    state.callouts = []
    state.trails = 0
    if trails:
        for points in animation.trail_lines(doc, board):
            overlay.polyline(points, TRAIL, 2.0)
            state.trails += 1
    colour = _text_colour()
    state.leaders = []
    for (act, point), (size, right, up, _slack) in zip(callouts, seen):
        pin = PIN_ON if act.get("target") else PIN_FREE
        overlay.dot(point, 5.0 * size, pin)
        # Fusion's callout: the pin, a leader line up and out, the text at its end
        label = V(point) + right * (LEADER_PX[0] * size) + up * (LEADER_PX[1] * size)
        overlay.polyline([V(point), label], pin, 1.5)
        overlay.text(label, " " + act["text"], colour)
        state.leaders.append((act["id"], V(point), label))
        state.callouts.append((act["id"], act["text"], V(point)))


def _seen(view, points):
    """[(mm of one pixel there, the screen's right, its up, slack)] for the callouts at `points`:
    in VR as the headset sees them (the hidden desktop camera made them a speck or a wall there).
    slack: how far that may change, relative and in radians, before they are drawn again."""
    from . import taskui

    out = []
    for point in points:
        axes = pointer.drawn_axes(view, point)
        right, up = (V(*axis) for axis in axes) if axes else _screen_axes(view)
        # (a head never rests: nothing is drawn again for a nod)
        slack = VR_SLACK if axes else SLACK
        out.append((taskui.drawn_mm_per_pixel(view, point), right, up, slack))
    return out


def _looks_other(seen, drawn):
    """The callouts drawn as `drawn` (_seen) would now look wrong: another size, other axes."""
    if len(seen) != len(drawn):
        return True
    for (size, right, up, slack), (size0, right0, up0, slack0) in zip(seen, drawn):
        if slack != slack0 or abs(size - size0) > slack * max(size0, 1e-12):
            return True
        if (right - right0).Length > slack or (up - up0).Length > slack:
            return True
    return False


def follow_view(doc):
    """The workspace's tick: the view was zoomed or turned, or in VR the head or the design moved,
    so the callouts are drawn again at their size on the screen."""
    state = _STATE.get(doc.Name) if doc is not None else None
    if state is None or state.last is None or not state.callouts:
        return
    try:
        view = view_of(doc)
        if view is None or not _looks_other(
            _seen(view, [c[2] for c in state.callouts]), state.seen
        ):
            return
        _overlay(doc, state, *state.last)
    except Exception as exc:
        warn("animation view: %s" % exc)


def _screen_axes(view):
    """(right, up) unit vectors of the screen in design coordinates."""
    try:
        direction = V(*view.getViewDirection())
        up = V(*view.getUpDirection())
        right = direction.cross(up)
        if right.Length > 1e-9 and up.Length > 1e-9:
            return right.normalize(), up.normalize()
    except Exception:
        pass
    return V(1, 0, 0), V(0, 0, 1)


def _trail_key(doc, board):
    names = tuple(board.get("trails", []))
    acts = tuple(
        (
            a["id"],
            a["start"],
            a["end"],
            tuple(a["move"]),
            a["angle"],
            tuple(a["axis"]),
            tuple(a["pivot"]),
            a.get("order"),
            bool(a.get("trail_hidden")),
            tuple(a.get(key) for key in animation.core.TRAIL_ENDS),
        )
        for a in board["actions"]
        if a["kind"] == "transform"
    )
    starts = tuple(sorted((k, tuple(v)) for k, v in board["start"]["poses"].items()))
    return (names, acts, starts)


def _drop_overlay(state):
    if state.overlay is not None:
        try:
            state.overlay.remove()
        except Exception as exc:
            warn("animation overlay: %s" % exc)
    state.overlay = None
    state.callouts = []
    state.leaders = []
    state.seen = []
    state.trails = 0


# -- putting everything back -----------------------------------------------------------------
def restore(doc):
    """Every component drawn where the design has it again; our nodes out of the view."""
    if doc is None:
        return
    state = _STATE.pop(doc.Name, None)
    if state is None:
        return
    for name in list(state.moved):
        comp = doc.getObject(name)
        vobj = _vobj(comp) if comp is not None else None
        try:
            if vobj is not None:
                vobj.setTransformation(comp.Placement.toMatrix())
        except Exception as exc:
            warn("animation view: %s" % exc)
    for name, child in list(state.hidden.items()):
        comp = doc.getObject(name)
        vobj = _vobj(comp) if comp is not None else None
        try:
            if vobj is not None:
                # (a component hidden in the design meanwhile stays hidden: its own switch)
                vobj.SwitchNode.whichChild = child if vobj.Visibility else -1
        except Exception as exc:
            warn("animation view: %s" % exc)
    for name in list(state.shown):
        comp = doc.getObject(name)
        vobj = _vobj(comp) if comp is not None else None
        try:
            if vobj is not None and not vobj.Visibility:
                vobj.SwitchNode.whichChild = -1
            if comp is not None:
                _inside_off(state, comp)
        except Exception as exc:
            warn("animation view: %s" % exc)
    for name, node in list(state.faded.items()):
        comp = doc.getObject(name)
        _take_out(_vobj(comp) if comp is not None else None, node)
        if comp is not None:
            _solids_unfaded(state, comp)
    _drop_overlay(state)
    _show_extras(doc, state)


def invalidate(doc):
    """Something may have put a view back behind our back (an undo that touched a
    component): the next show() sets every view again."""
    state = _STATE.get(doc.Name) if doc is not None else None
    if state is not None:
        for name in list(state.moved):
            state.moved[name] = None
        state.drawn = (None, {})
        state.overlay_key = None
    if doc is not None:
        animation.forget_eyes(doc.Name)


def put_back(doc):
    """True when the design drew a component again behind our back: a Placement set again, even to what it was (a design
    that settles after it was opened, its joints), takes the component's view home, and the exploded view looks closed."""
    state = _STATE.get(doc.Name) if doc is not None else None
    if state is None:
        return False
    for name, key in state.moved.items():
        place = shown_placement(doc, name) if key is not None else None
        # (the view's numbers are single precision)
        if place is not None and any(abs(a - b) > 1e-4 + 1e-6 * abs(b) for a, b in zip(_key(place), key)):
            return True
    for name in state.hidden:
        vobj = _vobj(doc.getObject(name))
        if vobj is not None and int(vobj.SwitchNode.whichChild.getValue()) >= 0:
            return True
    return False


def forget(doc_name):
    """The design was closed: its views are gone with it."""
    state = _STATE.pop(doc_name, None)
    if state is not None:
        state.overlay = None


def showing(doc):
    return doc is not None and doc.Name in _STATE


def untouched(doc):
    """True when no view of the design is drawn away from its component (tests)."""
    state = _STATE.get(doc.Name) if doc is not None else None
    return state is None or not (
        state.moved or state.hidden or state.shown or state.faded or state.overlay
    )


# -- reading the view (tests, the dialogs) ---------------------------------------------------
def shown_placement(doc, name):
    """Where the 3D view draws a component now: read from its view's own transform node."""
    comp = doc.getObject(name)
    vobj = _vobj(comp) if comp is not None else None
    if vobj is None:
        return None
    from pivy import coin

    root = vobj.RootNode
    for i in range(root.getNumChildren()):
        node = root.getChild(i)
        if node.isOfType(coin.SoTransform.getClassTypeId()):
            x, y, z = node.translation.getValue().getValue()
            q = node.rotation.getValue().getValue()
            return App.Placement(V(x, y, z), App.Rotation(*q))
    return None


def hidden_names(doc):
    state = _STATE.get(doc.Name) if doc is not None else None
    return set(state.hidden) if state is not None else set()


def drawn_hidden(doc, name):
    """True when the component's display is switched off in the view right now."""
    comp = doc.getObject(name)
    vobj = _vobj(comp) if comp is not None else None
    try:
        return vobj is None or int(vobj.SwitchNode.whichChild.getValue()) < 0
    except Exception:
        return False


def solid_fade_of(doc, name):
    """The see-through amount our fade gives a see-through solid (by its name) now, or None."""
    state = _STATE.get(doc.Name) if doc is not None else None
    for kept in (state.solids.values() if state is not None else ()):
        node = kept.get(name)
        if node is not None:
            return float(node.transparency.getValues()[0])
    return None


def fade_of(doc, name):
    """The see-through amount (0..1) our fade gives a component now, or None."""
    state = _STATE.get(doc.Name) if doc is not None else None
    node = state.faded.get(name) if state is not None else None
    try:
        return float(node.transparency.getValues()[0]) if node is not None else None
    except Exception:
        return None


def drawn_callouts(doc):
    state = _STATE.get(doc.Name) if doc is not None else None
    return list(state.callouts) if state is not None else []


def drawn_leaders(doc):
    """[(action id, pin, text point)] of the callouts' leader lines drawn now (tests)."""
    state = _STATE.get(doc.Name) if doc is not None else None
    return list(state.leaders) if state is not None else []


def drawn_trails(doc):
    state = _STATE.get(doc.Name) if doc is not None else None
    return state.trails if state is not None else 0


# -- the camera ------------------------------------------------------------------------------
def camera_of(view):
    """The view's camera as animation_core's dict (None when it cannot be read)."""
    try:
        from pivy import coin

        cam = view.getCameraNode()
        ortho = cam.isOfType(coin.SoOrthographicCamera.getClassTypeId())
        return {
            "type": "Orthographic" if ortho else "Perspective",
            "position": [float(c) for c in cam.position.getValue().getValue()],
            "orientation": [float(c) for c in cam.orientation.getValue().getValue()],
            "focal": float(cam.focalDistance.getValue()),
            "height": float(cam.height.getValue()) if ortho else 1.0,
            "angle": 0.785398 if ortho else float(cam.heightAngle.getValue()),
        }
    except Exception as exc:
        warn("animation camera: %s" % exc)
        return None


def set_camera(view, camera):
    try:
        from pivy import coin

        cam = view.getCameraNode()
        ortho = cam.isOfType(coin.SoOrthographicCamera.getClassTypeId())
        if ortho != (camera["type"] == "Orthographic"):
            view.setCameraType(camera["type"])
            cam = view.getCameraNode()
            ortho = camera["type"] == "Orthographic"
        cam.orientation.setValue(coin.SbRotation(*[float(c) for c in camera["orientation"]]))
        cam.position.setValue(*[float(c) for c in camera["position"]])
        cam.focalDistance.setValue(float(camera["focal"]))
        if ortho:
            cam.height.setValue(float(camera["height"]))
        else:
            cam.heightAngle.setValue(float(camera["angle"]))
    except Exception as exc:
        warn("animation camera: %s" % exc)
