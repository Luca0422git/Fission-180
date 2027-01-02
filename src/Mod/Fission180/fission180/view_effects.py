# SPDX-License-Identifier: LGPL-2.1-or-later
"""The lights and effects of Display Settings on the 3D views: the environments' lights,
Object Shadow, Ambient Occlusion, Ground Reflection and Anti-Aliasing.

Where they sit. A 3D view draws a small scene of its own (FreeCAD's lamps, the camera) with the
design's scene in it. Everything here goes into that outer scene, never into the design's:
- VR, the exports and FreeCAD's own preview pictures, which take the design's scene, see
  nothing of it (VR has its own light);
- picking, Fit and the selection do not meet it;
- with everything off nothing at all is attached: a frame costs what it always did.
Capture Image, videos and the AI's pictures ask for the lights and effects: in_pictures().

- lights: the rig of the environment (lighting_core) in place of FreeCAD's two lamps in the outer
  scene. Theme keeps FreeCAD's.
- effects: three callbacks per view (before the frame, after its solid parts, after it) hand
  over to view_effects_gl.Painter. The bodies are drawn a second time for the shadows and the
  reflection from the very nodes FreeCAD draws them with (no copy of their triangles), so a
  part being dragged takes its shadow along.

Graphics cards nobody here has. Each effect stands alone: the driver is asked what it can do,
the effect draws a small trial picture off screen that is looked at (Painter.ready), and in the
first frames OpenGL is asked for mistakes. One that fails, or takes a third of a second a
picture (effects_core.Budget), is switched off in the settings, with one sentence to the person,
and the frame goes on without it. So it stays off at the next start, and choosing it in the
menu again is the way to try again. A driver that takes Fission 180 down with it: before an
effect is drawn on a card it was not yet seen to work on, a mark is written to the settings;
found at the next start, those effects are switched off the same way.
"""

import contextlib

import FreeCAD as App

from . import effects_core, lighting_core as core
from . import log, warn
from .compat import QtCore
from .i18n import tr

LIGHTS_NAME = "Fission180Lights"
EFFECT_NAME = "Fission180Effects"
MARK = "EffectsTest"  # effects being drawn on this card for the first time
PROVED = "EffectsProved"  # "card|effects": seen to work
ZBUFFER_ON = 1  # Coin's SoRenderManager::Superimposition flag (not in pivy)
_STATE = {
    "views": [],
    "looked": False,  # for a mark a crash left
    "off": {},  # effect -> why it was switched off in this session
}


def _coin():
    from pivy import coin

    return coin


# -- can this computer do it -----------------------------------------------------------------
def _params():
    from . import display_ui

    return App.ParamGet(display_ui.PARAMS)


def _write(name, value):
    params = _params()
    if value:
        params.SetString(name, value)
    else:
        params.RemString(name)
    App.saveParameter()  # (FreeCAD writes its settings only when it closes)


def refused():
    """Why no effect is ever drawn in this Fission 180 (headset, phone), or None."""
    from . import flat_mode, quest_mode

    if quest_mode.active():  # (one OpenGL context there, VR's)
        return tr("the headset draws the design itself")
    if flat_mode.active():
        return tr("a phone's or tablet's graphics cannot draw it")
    return None


def look_for_mark():
    """Once a session: effects that were being tried when Fission 180 last went down."""
    if _STATE["looked"]:
        return
    _STATE["looked"] = True
    left = effects_core.names_in(_params().GetString(MARK, ""))
    if left:
        _write(MARK, "")
        switch_off({e: tr("Fission 180 stopped while it was first drawn on this computer") for e in left})


def switch_off(failed):
    """Effects that failed ({effect: why}): off in the settings, said once, the views drawn
    again without them."""
    from . import commands, display_ui

    on = [e for e in effects_core.EFFECTS if e in failed and display_ui.effect_on(e)]
    _STATE["off"].update(failed)
    for why in dict.fromkeys(failed[e] for e in on):
        same = [e for e in on if failed[e] == why]
        for effect in same:
            display_ui.put_effect(effect, False)
        text = effects_core.sentence(same, why)
        commands.tell(text)  # (and in the log)
    if on:
        display_ui.apply_all()


def try_again(effect):
    """The person chose the effect: what went wrong before is forgotten."""
    _STATE["off"].pop(effect, None)
    for look in _STATE["views"]:
        look.forgive(effect)


# -- one view -----------------------------------------------------------------------------------
class ViewLook:
    """What is attached to one 3D view."""

    def __init__(self, view):
        self.view = view
        self.manager = view.getViewer().getSoRenderManager()
        self.lights = None  # our rig's group in the outer scene
        self.front = None  # its lamp beside the camera
        self.lamps = []  # FreeCAD's lamps, taken out for it
        self.nodes = None  # {"before": , "scene": , "after": } while effects are on
        self.layers = []
        self.painter = None
        self.budget = effects_core.Budget()
        self.want = None
        self.bodies = None
        self.timer = None
        self.frames = 0
        self.risky = []  # effects under a mark in the settings
        self.giving_up = False
        self.skipped = 0  # frames without the effects: the view was moving on a weak card

    def alive(self):
        try:
            return self.view.getViewer() is not None
        except Exception:
            return False

    # -- lights ---------------------------------------------------------------------------------
    def set_lights(self, name):
        outer = self.manager.getSceneGraph()
        if outer is None:
            return
        rig = core.rig(name)
        if self.lights is not None:
            at = outer.findChild(self.lights)
            if rig and at >= 0:
                if self.lights.getName().getString() != _rig_name(name):
                    _fill_rig(self.lights, self.front, name)
                return
            for node in (self.lights, self.front):
                at = outer.findChild(node)
                if at >= 0:
                    outer.removeChild(at)
                node.unref()
            self.lights = self.front = None
        if not rig:
            for lamp in self.lamps:  # (in front of the camera: they go along with it)
                if outer.findChild(lamp) < 0:
                    outer.insertChild(lamp, max(0, outer.findChild(self.manager.getCamera())))
                lamp.unref()
            self.lamps = []
            return
        coin = _coin()
        kind = coin.SoDirectionalLight.getClassTypeId()
        for i in reversed(range(outer.getNumChildren())):
            lamp = outer.getChild(i)
            if lamp.isOfType(kind):
                lamp.ref()
                self.lamps.insert(0, lamp)
                outer.removeChild(i)
        self.lights, self.front = coin.SoGroup(), coin.SoDirectionalLight()
        self.lights.ref()
        self.front.ref()
        _fill_rig(self.lights, self.front, name)
        camera = outer.findChild(self.manager.getCamera())
        outer.insertChild(self.lights, camera + 1)  # after the camera: they stand still
        outer.insertChild(self.front, max(0, camera))  # before it: it goes along

    # -- effects ---------------------------------------------------------------------------------
    def set_effects(self, want, bodies):
        """want: what is on (None: nothing); bodies: the Bodies to cast and mirror."""
        if want is not None and not self._needs(want):
            want = None
        if want != self.want:
            self.budget = effects_core.Budget()  # other effects, another cost
        self.want, self.bodies = want, bodies
        if want is None:
            self.detach()
            return
        if self.nodes is None:
            self._attach()

    def _needs(self, want):
        """Smooth edges need nothing from us in a view made with them (while they are on)."""
        if want["shadow"] or want["occlusion"] or want["mirror"]:
            return True
        return bool(want["samples"]) != (own_samples(self.view) > 1)

    def _attach(self):
        coin = _coin()
        self.nodes = {}
        for name in ("before", "scene", "after"):
            node = coin.SoCallback()
            node.setName(coin.SbName(EFFECT_NAME))
            node.ref()
            node.setCallback(self._drawing, name)
            self.nodes[name] = node
        self.layers = [
            self.manager.addSuperimposition(self.nodes["after"], ZBUFFER_ON),
        ]
        outer = self.manager.getSceneGraph()
        outer.insertChild(self.nodes["before"], 0)
        outer.addChild(self.nodes["scene"])

    def detach(self):
        if self.nodes is None:
            return
        alive = self.alive()
        nodes, self.nodes = self.nodes, None
        if alive:
            for layer in self.layers:
                self.manager.removeSuperimposition(layer)
            outer = self.manager.getSceneGraph()
            for name in ("before", "scene"):
                at = outer.findChild(nodes[name]) if outer is not None else -1
                if at >= 0:
                    outer.removeChild(at)
        self.layers = []
        for node in nodes.values():
            node.unref()
        if self.timer is not None:
            self.timer.stop()
        painter, self.painter = self.painter, None
        if painter is not None:
            if not (alive and _with_context(self.view, painter.free)):
                painter.abandon()

    def _drawing(self, name, action):
        """Called by Coin in the middle of a frame."""
        if self.want is None or not _is_drawing(action):
            return
        try:
            if name == "before":
                self._before()
            elif self.painter is None:
                return
            elif name == "scene":
                self.painter.scene(self.frame)
            else:
                self.painter.after()
                self._drawn()
        except Exception as exc:
            self._give_up({e: str(exc) for e in effects_core.EFFECTS if self.want[e]})

    def _before(self):
        if self.painter is None:
            self.painter = _new_painter()
        camera = self.manager.getCamera()
        self.frame = _frame(self.want, self.bodies, self.manager, camera, self.lights)
        asked = [e for e in effects_core.EFFECTS if self.want[e] and e not in self.painter.tried]
        if asked:
            stored = _params().GetString(PROVED, "")
            self.risky = effects_core.proved(stored, self.painter.card, asked)
            if self.risky:
                _write(MARK, ",".join(self.risky))
        go = self.budget.wants(_camera_key(camera))
        if go:
            self.budget.frames += 1
        else:
            self.skipped += 1
            self._draw_at_rest()
        self.painter.measuring = go and self.budget.measure_now()
        self.painter.before(self.frame, go)

    def _drawn(self):
        """The frame is done: what it cost, and what went wrong in it."""
        self.frames += 1
        painter = self.painter
        if painter.measuring:
            self.budget.spent(painter.costs)
        for effect, ms in self.budget.hopeless():
            painter.failed.setdefault(
                effect, tr("this graphics card takes {seconds} seconds for one picture of it", seconds="%.1f" % ((ms / 1000.0,)))
            )
        if self.risky and (painter.tried | set(painter.failed)).issuperset(self.risky):
            good = [e for e in self.risky if e in painter.tried]
            self.risky = []
            _params().SetString(
                PROVED, effects_core.prove(_params().GetString(PROVED, ""), painter.card, good)
            )
            _write(MARK, "")
        bad = {e: why for e, why in painter.failed.items() if self.want[e]}
        if bad:
            self._give_up(bad)

    def _give_up(self, failed):
        """Not in the middle of a frame: a moment later."""
        if not self.giving_up:
            self.giving_up = True
            QtCore.QTimer.singleShot(0, lambda: self._gave_up(failed))

    def _gave_up(self, failed):
        self.giving_up = False
        try:
            switch_off(failed)
        except Exception as exc:
            warn("effects: %s" % exc)

    def forgive(self, effect):
        self.budget = effects_core.Budget()
        if self.painter is not None:
            self.painter.failed.pop(effect, None)

    def _draw_at_rest(self):
        if self.timer is None:
            self.timer = QtCore.QTimer()
            self.timer.setSingleShot(True)
            self.timer.timeout.connect(self._rested)
        self.timer.start(effects_core.REST_MS)

    def _rested(self):
        try:
            self.view.redraw()
        except Exception:
            pass  # (the view was closed meanwhile)


def _is_drawing(action):
    """A frame being drawn: not a pick or a size, and not one of the extra walks Coin makes
    along the path to each see-through thing at the end of the frame (they meet our first
    callback again, which would start the frame afresh)."""
    coin = _coin()
    return (
        action.isOfType(coin.SoGLRenderAction.getClassTypeId())
        and action.getCurPathCode() == coin.SoAction.NO_PATH
    )


def _new_painter():
    from PySide6 import QtGui

    from . import view_effects_gl as gl

    context = QtGui.QOpenGLContext.currentContext()
    if context is None or context.isOpenGLES():
        raise gl.Unavailable(tr("the 3D view does not draw with desktop OpenGL"))
    everyone = QtGui.QOpenGLContext.globalShareContext()
    shared = everyone is not None and QtGui.QOpenGLContext.areSharing(context, everyone)
    return gl.Painter(context, shared)


def _with_context(view, run):
    """run() with the view's OpenGL context current; False when that cannot be."""
    try:
        from PySide6 import QtOpenGLWidgets  # noqa: F401  (makes the viewport's type known)

        widget = view.graphicsView().viewport()
        if not hasattr(widget, "makeCurrent"):
            return False
        widget.makeCurrent()
        try:
            run()
        finally:
            widget.doneCurrent()
        return True
    except Exception:
        return False


def own_samples(view):
    """Samples per pixel of the buffer the view was made with (0: jagged edges)."""
    try:
        from PySide6 import QtOpenGLWidgets  # noqa: F401

        return max(0, view.graphicsView().viewport().format().samples())
    except Exception:
        return 0


def _camera_key(camera):
    size = camera.getField("height") or camera.getField("heightAngle")
    return (
        camera.position.getValue().getValue(),
        camera.orientation.getValue().getValue(),
        size.getValue(),
    )


# -- the rig --------------------------------------------------------------------------------------
def _rig_name(name):
    return LIGHTS_NAME + name.replace(" ", "")


def _fill_rig(group, front, name):
    coin = _coin()
    front.direction.setValue(*core.FRONT)
    front.intensity.setValue(core.front(name))
    group.removeAllChildren()
    group.setName(coin.SbName(_rig_name(name)))
    for direction, strength, colour in core.rig(name):
        lamp = coin.SoDirectionalLight()
        lamp.direction.setValue(*direction)
        lamp.intensity.setValue(strength)
        lamp.color.setValue(*colour)
        group.addChild(lamp)


# -- the bodies, drawn a second time ----------------------------------------------------------------
class Bodies:
    """The shown bodies of a design as a scene of their own: the nodes FreeCAD draws them with,
    under the transforms of what holds them (shared too: a component moved live moves here)."""

    def __init__(self):
        coin = _coin()
        self.group = coin.SoSeparator()
        self.group.ref()
        self.kept = []
        self.names = None
        self._box = (None, None)
        self.ground = 0.0

    def fill(self, doc, owners, extra=()):
        """extra: nodes drawn over the bodies in the view (component colours, an analysis)."""
        coin = _coin()
        parts = []
        for owner in owners:
            moves = moves_of(owner)
            for shown in shown_of(owner):
                parts.append((moves, shown.ViewObject.RootNode))
        names = [tuple(int(n.this) for n in m) + (int(r.this),) for m, r in parts]
        names.append(tuple(int(n.this) for n in extra))
        if names == self.names:
            return
        self.names = names
        self.group.removeAllChildren()
        for moves, root in parts:
            one = coin.SoSeparator()
            for node in moves:
                one.addChild(node)
            one.addChild(root)
            self.group.addChild(one)
        for node in extra:
            self.group.addChild(node)

    def stamp(self):
        return self.group.getNodeId()

    def ball(self):
        """(centre, radius) round the bodies as they are drawn now; None without any."""
        stamp = self.stamp()
        if self._box[0] != stamp:
            coin = _coin()
            action = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(100, 100))
            action.apply(self.group)
            box = action.getBoundingBox()
            ball = None
            if not box.isEmpty():
                low, high = box.getMin().getValue(), box.getMax().getValue()
                size = sum((b - a) ** 2 for a, b in zip(low, high)) ** 0.5
                ball = (tuple((a + b) / 2.0 for a, b in zip(low, high)), max(1e-6, size * 0.505))
            self._box = (stamp, ball)
        return self._box[1]

    def free(self):
        self.group.unref()


def moves_of(owner):
    """What the body's display is under, outermost first: the transform of the body and of
    each component round it, and the see-through look of one outside the active component."""
    coin = _coin()
    kind, look = coin.SoTransform.getClassTypeId(), coin.SoMaterial.getClassTypeId()
    found = []
    step = owner if owner.TypeId == "PartDesign::Body" else owner.getParentGeoFeatureGroup()
    for _depth in range(50):
        if step is None:
            break
        root = step.ViewObject.RootNode
        here = [root.getChild(i) for i in range(root.getNumChildren())]
        here = [n for n in here if n.isOfType(kind) or (n.isOfType(look) and n.isOverride())]
        found = here + found
        step = step.getParentGeoFeatureGroup()
    return found


def shown_of(owner):
    from . import surface_analysis_ui as ui

    if owner.TypeId != "PartDesign::Body":
        return [owner]
    return [o for o in ui._displays(owner) if o.ViewObject is not None and o.ViewObject.Visibility]


def owners(doc):
    """The bodies on the screen, mesh bodies too."""
    from . import bodies, display_ui
    from . import surface_analysis as sa

    found = list(display_ui._owners(doc))
    if display_ui.kind_shown("Mesh Bodies"):  # no-tr
        for obj in doc.Objects:
            try:
                if sa.is_mesh_owner(obj) and sa.owner_of(obj) is obj and bodies.on_screen(obj):
                    found.append(obj)
            except Exception:
                continue
    return found


# -- a frame's wishes ---------------------------------------------------------------------------------
def _frame(want, bodies, manager, camera, lights, context=None):
    """context: Coin's number of the OpenGL context that is drawn in, for a picture off the
    screen (None: the view's own). The bodies' display lists (draw_cache) belong to one context:
    the view's, called in a picture's, drew nothing or crashed."""
    if context is None:
        context = manager.getGLRenderAction().getCacheContext()
    ball = bodies.ball() if bodies is not None else None
    frame = dict(want)
    if ball is None:
        frame.update(occlusion=False, shadow=False, mirror=False)
        return frame
    if frame["mirror"] and camera.position.getValue().getValue()[2] <= bodies.ground:
        frame["mirror"] = False  # from under the ground there is nothing to see in it
    frame["ball"] = ball
    frame["ground"] = bodies.ground
    frame["stamp"] = (bodies.stamp(), frame["key"], ball)
    frame["draw_light"] = lambda size: _draw_light(
        manager, context, bodies, frame["key"], ball, size
    )
    frame["draw_mirror"] = lambda size: _draw_mirror(
        manager, context, bodies, camera, lights, ball, size
    )
    return frame


def _filled():
    """Faces drawn whatever covers them in the view (component colours switch them off)."""
    coin = _coin()
    style = coin.SoDrawStyle()
    style.style = coin.SoDrawStyle.FILLED
    for field in (style.lineWidth, style.pointSize, style.linePattern):
        field.setIgnored(True)
    style.setOverride(True)
    return style


def _apply(manager, context, root, size):
    """Draw `root` into the bound picture, leaving OpenGL as it was."""
    coin = _coin()
    outer = manager.getGLRenderAction()
    action = coin.SoGLRenderAction(coin.SbViewportRegion(*_pair(size)))
    action.setCacheContext(context)  # the bodies' own buffers are used again
    action.setTransparencyType(outer.getTransparencyType())
    root.ref()
    try:
        action.apply(root)
    finally:
        root.unref()


def _pair(size):
    return size if isinstance(size, tuple) else (size, size)


def _draw_light(manager, context, bodies, key, ball, size):
    coin = _coin()
    centre, radius = ball
    right, up, back = core.axes(key)
    root = coin.SoSeparator()
    camera = coin.SoOrthographicCamera()
    camera.viewportMapping = coin.SoCamera.LEAVE_ALONE
    camera.position.setValue(*[c + 2.0 * radius * b for c, b in zip(centre, back)])
    turn = coin.SbMatrix(*right, 0.0, *up, 0.0, *back, 0.0, 0.0, 0.0, 0.0, 1.0)
    camera.orientation.setValue(coin.SbRotation(turn))
    camera.height = 2.0 * radius
    camera.aspectRatio = 1.0
    camera.nearDistance = radius
    camera.farDistance = 3.0 * radius
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    light.setOverride(True)
    for node in (camera, light, _filled(), bodies.group):
        root.addChild(node)
    _apply(manager, context, root, size)


def _draw_mirror(manager, context, bodies, camera, lights, ball, size):
    coin = _coin()
    root = coin.SoSeparator()
    eye = camera.copy()
    _reach(eye, ball, bodies.ground)
    outer = manager.getSceneGraph()
    lamp = coin.SoDirectionalLight.getClassTypeId()
    for i in range(outer.getNumChildren()):
        if outer.getChild(i).isOfType(lamp):
            root.addChild(outer.getChild(i))
    root.addChild(eye)
    if lights is not None:
        root.addChild(lights)
    hints = coin.SoShapeHints()  # a mirrored triangle runs the other way round
    hints.vertexOrdering = coin.SoShapeHints.CLOCKWISE
    hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE
    hints.creaseAngle.setIgnored(True)
    hints.setOverride(True)
    mirror = coin.SoMatrixTransform()
    mirror.matrix.setValue(
        coin.SbMatrix(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, -1, 0, 0, 0, 2.0 * bodies.ground, 1)
    )
    for node in (hints, mirror, _filled(), bodies.group):
        root.addChild(node)
    _apply(manager, context, root, size)


def _reach(eye, ball, ground):
    """The camera's near and far distance round the mirrored bodies."""
    centre, radius = ball
    below = (centre[0], centre[1], 2.0 * ground - centre[2])
    ahead = eye.orientation.getValue().multVec(_coin().SbVec3f(0, 0, -1)).getValue()
    at = eye.position.getValue().getValue()
    middle = sum((b - a) * d for a, b, d in zip(at, below, ahead))
    far = middle + radius * 1.05
    near = middle - radius * 1.05
    if eye.getField("height") is None:
        far = max(far, 1e-3)
        near = max(near, far * 1e-4)
    eye.nearDistance = near
    eye.farDistance = far


# -- for display_ui ---------------------------------------------------------------------------------
def look_of(view, make=True):
    for look in _STATE["views"]:
        if look.view is view:
            return look
    if not make:
        return None
    look = ViewLook(view)
    _STATE["views"].append(look)
    return look


def apply_lights(view, name):
    """The environment's lights on one view."""
    look = look_of(view, make=bool(core.rig(name)))
    if look is not None:
        look.set_lights(name)


_BODIES = {}  # document name -> Bodies


def update(doc, want, ground, extra=()):
    """The effects of every view of `doc` as `want` says (None: off, everything taken away)."""
    from . import display_ui

    prune()
    look_for_mark()
    if want is not None and refused():
        want = None
    held = _BODIES.get(doc.Name)
    if want is None and held is None and not any(l.nodes for l in _STATE["views"]):
        return
    if want is not None and (want["shadow"] or want["occlusion"] or want["mirror"]):
        if held is None:
            held = _BODIES[doc.Name] = Bodies()
        held.fill(doc, owners(doc), extra)
        held.ground = ground
    elif held is not None:
        _BODIES.pop(doc.Name).free()
        held = None
    for view in display_ui.views(doc):
        look = look_of(view, make=want is not None)
        if look is not None:
            look.set_effects(want, held)


def prune():
    """Views closed since the last time."""
    for look in list(_STATE["views"]):
        if not look.alive():
            _STATE["views"].remove(look)
            look.detach()
            for node in look.lamps + [n for n in (look.lights, look.front) if n is not None]:
                node.unref()


def forget(doc_name):
    held = _BODIES.pop(doc_name, None)
    if held is not None:
        for look in _STATE["views"]:
            if look.bodies is held:
                look.bodies = look.want = None
        held.free()
    QtCore.QTimer.singleShot(0, _prune_later)  # (its views are closed after this)


def _prune_later():
    try:
        prune()
    except Exception as exc:
        warn("effects: %s" % exc)


def all_off():
    """Fission 180's interface is off: every view as FreeCAD made it."""
    prune()
    for look in _STATE["views"]:
        look.set_effects(None, None)
        look.set_lights("Theme")
    _STATE["views"] = []
    for name in list(_BODIES):
        _BODIES.pop(name).free()


@contextlib.contextmanager
def in_pictures(view):
    """Inside it view.saveImage() draws the view with its lights and effects: FreeCAD makes a
    saved picture from the design's scene with its own lamps, so ours are put into that scene
    for as long as it takes. A section that is still being cut is cut to the end first."""
    from . import section_ui

    section_ui.complete()
    look = look_of(view, make=False)
    added, dimmed, helper = [], [], None
    scene = None
    try:
        if look is not None and (look.lights is not None or look.nodes is not None):
            scene = view.getSceneGraph()
            if look.lights is not None:
                for lamp in look.lamps:
                    if lamp.on.getValue():
                        lamp.on.setValue(False)
                        dimmed.append(lamp)
                front = _coin().SoDirectionalLight()  # (there the camera comes first)
                turn = look.manager.getCamera().orientation.getValue()
                front.direction.setValue(turn.multVec(look.front.direction.getValue()))
                front.intensity.setValue(look.front.intensity.getValue())
                for node in (look.lights, front):
                    scene.insertChild(node, 0)
                    added.append(node)
            if look.nodes is not None and look.bodies is not None:
                helper = _PictureLook(look)
                scene.insertChild(helper.first, 0)
                scene.addChild(helper.last)
                added += [helper.first, helper.last]
    except Exception as exc:
        warn("picture with the view's effects: %s" % exc)
    try:
        yield
    finally:
        try:
            for node in added:
                scene.removeChild(node)
            for lamp in dimmed:
                lamp.on.setValue(True)
            if helper is not None:
                helper.free()
        except Exception as exc:
            warn("picture with the view's effects: %s" % exc)


class _PictureLook:
    """The effects for a picture being saved: in FreeCAD's off-screen OpenGL context, so with a
    Painter of its own. (Smooth edges are the picture's own setting.)"""

    def __init__(self, look):
        coin = _coin()
        self.look = look
        self.painter = None
        self.first, self.last = coin.SoCallback(), coin.SoCallback()
        for node, name in ((self.first, "first"), (self.last, "last")):
            node.ref()
            node.setCallback(self._drawing, name)

    def _drawing(self, name, action):
        if not _is_drawing(action):
            return
        try:
            look = self.look
            if name == "first":
                if self.painter is None:
                    self.painter = _new_painter()
                want = dict(look.want, samples=0)
                manager = look.manager
                context = _coin().SoGLCacheContextElement.get(action.getState())
                self.frame = _frame(
                    want, look.bodies, manager, manager.getCamera(), look.lights, context
                )
                self.painter.before(self.frame)
            elif self.painter is not None:
                self.painter.scene(self.frame)
                self.painter.free()  # (while the picture's own context is there)
                self.painter = None
        except Exception as exc:
            self.painter = None
            warn("picture with the view's effects: %s" % exc)

    def free(self):
        for node in (self.first, self.last):
            node.unref()


def state(view):
    """What is attached to a view now (tests, diagnostics)."""
    look = look_of(view, make=False)
    if look is None:
        return {"lights": 0, "effects": False, "cost_ms": None, "frames": 0}
    return {
        "lights": look.lights.getNumChildren() if look.lights is not None else 0,
        "effects": look.nodes is not None,
        "cost_ms": look.budget.cost,
        "frames": look.frames,
        "shadows_drawn": look.painter.shadows_drawn if look.painter is not None else 0,
    }
