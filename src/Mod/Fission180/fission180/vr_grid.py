# SPDX-License-Identifier: LGPL-2.1-or-later
"""The open sketch's adaptive grid in VR: the lines you see are the lines the laser snaps to, and
they follow VR's own zoom.

FreeCAD works the grid's spacing out from the 3D view's camera. In VR that camera is not what you
look through: the desktop's stays where it was however far VR is zoomed (the grid never got finer
or coarser), and during a pointer event it is the laser's own (vr_pointer.swapped_camera), for
which the same sum gave another spacing. At true size the grid drew a line every 10 mm and the
laser snapped to every 50 mm: a 23 x 37 mm rectangle came out 50 x 50.

Each VR frame, while a sketch with the adaptive grid is open: the spacing that suits VR's zoom
(vr_grid_core.spacing); when it is not the one drawn, FreeCAD draws its grid again while the
view's camera holds one that gives that spacing (nobody is told of the camera, as for a pointer
event), and pointer.grid_step() answers it to the snap (sketch_infer._grid_size). When the sketch
closes or VR ends the grid is FreeCAD's own again.

The sketch's two axis lines are FreeCAD's sum over that camera too: here they run past the
sketch's origin and the laser, however VR is zoomed (sketch_axes.run). Never lets an exception out.
"""

import FreeCAD as App

from . import pointer, warn
from . import vr_grid_core as core
from . import vr_math as m

GENERAL = "User parameter:BaseApp/Preferences/Mod/Sketcher/General"  # no-tr
NODE = "GridRoot"  # FreeCAD's name for the grid's node
OFF_CENTRE = 0.3  # the grid is drawn again round the laser once that is this part of it off its middle

AXES_EVERY = 10  # the axis lines are looked at every so many frames (they reach twice as far as needed)

_AXES = {"session": None, "box": None, "nodes": {}, "frame": 0}
_KEPT = {}  # (sketch_mode.edit_root)
_STATE = {"session": None, "root": None, "step": None, "first": None, "centre": None, "span": None, "told": set()}


def _once(exc):
    text = "VR grid: %s" % exc  # no-tr
    if text not in _STATE["told"]:
        _STATE["told"].add(text)
        warn(text)


def _find_root(view):
    """The node FreeCAD hangs the open sketch's grid lines in, or None (every sketch has one; only the open one's is
    filled). Looked for where FreeCAD keeps what is being edited: a big design has very many nodes."""
    from . import sketch_mode

    edited = sketch_mode.edit_root(view, _KEPT)
    return _grid_in(edited) or _grid_in(view.getSceneGraph())


def _grid_in(top):
    from pivy import coin

    search = coin.SoSearchAction()
    search.setName(coin.SbName(NODE))
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(top)
    paths = search.getPaths()
    for i in range(paths.getLength()):
        node = paths[i].getTail()
        if node.getNumChildren():
            return node
    return None


def _hold_first():
    """Remembers which drawing of the grid is on show: its first node, held (a node FreeCAD let go
    of must not give its address to the next drawing's: the two then looked the same)."""
    root, old = _STATE["root"], _STATE["first"]
    first = root.getChild(0) if root is not None and root.getNumChildren() else None
    if first is not None:
        first.ref()
    _STATE["first"] = first
    if old is not None:
        old.unref()


def _still_ours():
    """The grid on show is the one drawn for VR (FreeCAD draws it again when the 3D view's own
    camera changes: a fit, the first solid)."""
    root, first = _STATE["root"], _STATE["first"]
    return first is not None and root.getNumChildren() > 0 and int(root.getChild(0).this) == int(first.this)


def _redraw():
    """FreeCAD draws the open sketch's grid again: one of its settings written as it is (the
    design is not touched: no undo step, not changed)."""
    group = App.ParamGet(GENERAL)
    group.SetInt("GridLineWidth", group.GetInt("GridLineWidth", 1))


def _camera(view, placement, centre, span, from_side):
    """A camera looking straight at the sketch point `centre` whose view's longer side is `span` mm."""
    from . import vr_pointer, vr_pointer_core

    node = view.getCameraNode()
    width, height = view.getSize()
    aspect = float(width) / max(float(height), 1.0)
    tall = span / aspect if aspect > 1.0 else span
    normal = placement.Rotation.multVec(App.Vector(0, 0, 1)) * (1.0 if from_side >= 0.0 else -1.0)
    kind = "perspective" if vr_pointer._is_perspective(node) else "orthographic"
    focal = span
    half = tall / 2.0 / focal if kind == "perspective" else tall / 2.0
    position = centre + normal * focal
    return vr_pointer_core.Camera(kind, tuple(position), m.between((0.0, 0.0, 1.0), tuple(normal)), half, aspect,
                                  focal * 0.01, focal * 10.0, focal)


def _wanted(ctx):
    """(session, base, sub) of the open sketch whose grid is VR's to space, or None."""
    from . import sketch_mode

    session = sketch_mode.current()
    if session is None or session.closed or ctx.view is None or session.view is None:
        return None
    vp = session.sketch.ViewObject
    if not vp.ShowGrid or not vp.GridAuto:
        return None
    base = float(getattr(vp.GridSize, "Value", vp.GridSize))
    return session, base, App.ParamGet(GENERAL).GetInt("GridNumberSubdivision", 10)


def _spot(ctx, placement):
    """(where the laser meets the sketch's plane, or None; which side of it the head is on)."""
    side = 1.0
    frame, laser, world = ctx.frame, ctx.laser, ctx.world
    if frame is not None and frame.head is not None:
        side = placement.inverse().multVec(App.Vector(*world.to_design(frame.head[0]))).z
    if laser is None or laser.origin is None or laser.claimed is not None:
        return None, side
    back = placement.inverse()
    start = back.multVec(App.Vector(*world.to_design(laser.origin)))
    along = back.Rotation.multVec(App.Vector(*world.dir_to_design(laser.direction)))
    if abs(along.z) < 0.05 or -start.z / along.z <= 0.0:
        return None, side
    return placement.multVec(start + along * (-start.z / along.z)), side


def _axes(ctx):
    """The open sketch's axis lines, long enough for what VR shows of it."""
    from . import sketch_axes, sketch_mode

    session = sketch_mode.current()
    if session is None or session.closed or session.view is None or ctx.view is None:
        _AXES.update(session=None, box=None, nodes={})
        return
    if _AXES["session"] is not session:
        _AXES.update(session=session, box=None, nodes={}, frame=0)
    _AXES["frame"] += 1
    if _AXES["frame"] % AXES_EVERY != 1:
        return
    placement = session.sketch.getGlobalPlacement()
    spot, _side = _spot(ctx, placement)
    if spot is not None:
        spot = placement.inverse().multVec(spot)
    box = core.axis_box(ctx.world.scale, spot, _AXES["box"])
    if box is not None:
        _AXES["box"] = box
        sketch_axes.run(session.view, box, _AXES["nodes"])


def update(ctx):
    """One VR frame (vr_view, before the layers)."""
    try:
        _axes(ctx)
    except Exception as exc:
        _once(exc)
    try:
        wanted = _wanted(ctx)
        if wanted is None:
            release()
            return
        session, base, sub = wanted
        same = _STATE["session"] is session
        step = core.spacing(ctx.world.scale, base, sub, _STATE["step"] if same else None)
        if step is None:
            release()
            return
        placement = session.sketch.getGlobalPlacement()
        spot, side = _spot(ctx, placement)
        centre = _STATE["centre"] if same else None
        if centre is None:
            centre = placement.multVec(App.Vector(0, 0, 0))
        moved = spot is not None and _STATE["span"] and (spot - centre).Length > OFF_CENTRE * _STATE["span"]
        if same and step == _STATE["step"] and not moved and _still_ours():
            return
        if moved:
            centre = spot
        _draw(session, placement, step, centre, side)
    except Exception as exc:
        _once(exc)
        pointer.set_grid_step(None)


def _draw(session, placement, step, centre, side):
    from . import vr_pointer

    view = session.view
    width, height = view.getSize()
    threshold = App.ParamGet(GENERAL).GetInt("GridSizePixelThreshold", 15)
    span = core.camera_span(step, width, height, threshold)
    if span is None:
        return
    with vr_pointer.swapped_camera(view, _camera(view, placement, centre, span, side)):
        _redraw()
    if _STATE["session"] is not session or _STATE["root"] is None:
        _STATE["root"] = _find_root(view)
    _STATE.update(session=session, step=step, centre=centre, span=span)
    _hold_first()
    pointer.set_grid_step(step)


def leave():
    """VR ended: the open sketch's grid and axis lines are measured for the desktop's camera again."""
    session = _AXES["session"]
    _AXES.update(session=None, box=None, nodes={})
    try:
        if session is not None and not session.closed:
            session.view.getCameraNode().touch()  # (FreeCAD's own sum follows the camera)
    except Exception as exc:
        _once(exc)
    release()


def release():
    """The grid is FreeCAD's own again (the sketch closed, or VR ended)."""
    if _STATE["session"] is None:
        return
    session = _STATE["session"]
    _STATE.update(session=None, root=None, step=None, centre=None, span=None)
    _hold_first()
    pointer.set_grid_step(None)
    try:
        if not session.closed:
            _redraw()  # (VR ended with the sketch open: spaced for the desktop's camera)
    except Exception as exc:
        _once(exc)
