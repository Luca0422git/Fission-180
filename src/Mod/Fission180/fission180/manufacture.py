# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's MANUFACTURE workspace in a design, the document side: no Qt. The rules (options,
heights, tools, the Fusion -> FreeCAD mapping, G-code reading and checking) are in
manufacture_core.py; FreeCAD's CAM runs in manufacture_engine.py; the dialogs are in
manufacture_*_ui.py. Spec: docs/fission180/parity/manufacture.md.

How it is kept (saved with the design, never a timeline step, never among the design's
bodies; nothing of FreeCAD's own CAM workbench is stored in the design):

- A **setup** is an App::FeaturePython (Fission180Type "CamSetup", proxy SetupProxy): its
  options as JSON (`Fission180CamSetup`: work coordinate system, stock, program), the bodies
  it machines (`CamModels`; empty = the design's solid bodies), the picks of its orientation
  and origin (`CamZ`, `CamX`, `CamPoint`), the body used as stock (`CamStockSolid`), and its
  operations in order (`CamOperations`).
- An **operation** is an App::FeaturePython (Fission180Type "CamOp", proxy OpProxy): its kind
  and options as JSON (`Fission180CamOp`), the faces and edges picked for it (`References`, on
  the design's bodies, so FreeCAD keeps them through edits), `Suppressed`, and its toolpath:
  the G-code in the setup's coordinates (`Fission180CamPath`, FreeCAD's own units: mm and
  mm/s) with what it was made from (`Fission180CamResult`: a fingerprint of the model, the
  setup and the options, the lengths and the machining time, or why it failed).
- **Generate** builds a FreeCAD CAM job outside the design (the model turned into the setup's
  coordinates, so any orientation of the work coordinate system works), lets FreeCAD's
  operations compute, and keeps their toolpaths. A toolpath whose fingerprint no longer
  matches "needs regenerating". Toolpaths are not part of the undo history (like a solve's
  results): after an undo they are simply out of date.
"""

import json
import math
import os
import shutil
import subprocess
import tempfile
import time

import FreeCAD as App

from . import (
    bodies,
    change_log,
    design_units,
    edge_faces,
    log,
    os_files,
    shape_box,
    shape_print,
    warn,
)
from . import manufacture_core as core
from . import manufacture_curves, manufacture_leads, manufacture_limits, manufacture_pocket
from . import manufacture_post, manufacture_regions, manufacture_side
from . import manufacture_thread as thread_mill
from . import manufacture_ocl, manufacture_surface
from . import manufacture_vcarve
from . import merge_faces
from .i18n import known_text, tfmt, tjoin, tr, trn

SETUP = "CamSetup"
OP = "CamOp"
NC = "CamNCProgram"
NC_PROP = "Fission180CamNCProgram"
SETUP_PROP = "Fission180CamSetup"
OP_PROP = "Fission180CamOp"
RESULT_PROP = "Fission180CamResult"
PATH_PROP = "Fission180CamPath"
# the program for the machine when it differs from the toolpath: 2D Contour with cutter
# compensation in the control (G41 / G42 words; In control: the part's own contour)
PROGRAM_PROP = "Fission180CamProgram"
TYPE_PROP = "Fission180Type"
ENGINE_TIMEOUT_S = 900.0
RAPID_RATE = 5000.0  # mm/min: for machining times (a hobby machine's rapids)

CamError = core.CamError
V = App.Vector


# -- the saved objects (module and class names are written into files: never rename) -------------
class SetupProxy:
    """A manufacturing setup. Saved as "fission180.manufacture.SetupProxy"."""

    def __init__(self, obj):
        obj.Proxy = self
        SetupProxy.ensure(obj)

    @staticmethod
    def ensure(obj):
        bodies.add_prop(obj, "App::PropertyString", SETUP_PROP, "Fission180")
        bodies.add_prop(obj, "App::PropertyLinkListHidden", "CamModels", "Fission180")
        bodies.add_prop(obj, "App::PropertyLinkListHidden", "CamOperations", "Fission180")
        bodies.add_prop(obj, "App::PropertyLinkHidden", "CamStockSolid", "Fission180")
        for name in ("CamZ", "CamX", "CamPoint"):
            if name not in obj.PropertiesList:
                obj.addProperty("App::PropertyLinkSubListGlobal", name, "Fission180", "", 4)
        bodies.add_prop(obj, "App::PropertyBool", "Suppressed", "Fission180", hidden=False)

    def onDocumentRestored(self, obj):
        SetupProxy.ensure(obj)

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


class OpProxy:
    """A machining operation of a setup. Saved as "fission180.manufacture.OpProxy"."""

    def __init__(self, obj):
        obj.Proxy = self
        OpProxy.ensure(obj)

    @staticmethod
    def ensure(obj):
        bodies.add_prop(obj, "App::PropertyString", OP_PROP, "Fission180")
        bodies.add_prop(obj, "App::PropertyString", RESULT_PROP, "Fission180")
        bodies.add_prop(obj, "App::PropertyString", PATH_PROP, "Fission180")
        if "References" not in obj.PropertiesList:
            obj.addProperty("App::PropertyLinkSubListGlobal", "References", "Fission180", "Picked")
        bodies.add_prop(obj, "App::PropertyBool", "Suppressed", "Fission180", hidden=False)

    def onDocumentRestored(self, obj):
        OpProxy.ensure(obj)

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


def _type(obj):
    try:
        return getattr(obj, TYPE_PROP, "") or ""
    except Exception:
        return ""


def is_setup(obj):
    return _type(obj) == SETUP


def is_op(obj):
    return _type(obj) == OP


def is_nc_program(obj):
    return _type(obj) == NC


_SETUPS = change_log.Chosen(is_setup)  # (asked for several times by each click in the workspace)
_NC_PROGRAMS = change_log.Chosen(is_nc_program)


def is_cam_object(obj):
    return _type(obj) in (SETUP, OP, NC)


def _clean(*objs):
    """Setups and operations compute nothing: a change leaves no recompute mark."""
    for obj in objs:
        try:
            obj.purgeTouched()
        except Exception:
            pass


def _note_picks(obj):
    """Where the edges and faces picked for a setup or an operation are is noted when they are picked: the steps
    of a part do that when they are computed (picks.py), and these never are. A contour lost its edge at the
    first change of the sketch (2026-12-29)."""
    from . import picks as keeper

    try:
        keeper.remember(obj)
    except Exception as exc:
        log("%s: where its picks are was not noted: %s" % (obj.Label, exc))


def _save(obj, prop, data):
    bodies.save_meta(obj, prop, data)
    _clean(obj)


def _links(refs):
    """[(obj, sub)] as a LinkSubList value, one object's elements together, in order."""
    grouped, order = {}, []
    for obj, sub in refs or []:
        if obj is None or not bodies.alive(obj):
            continue
        if obj.Name not in grouped:
            grouped[obj.Name] = (obj, [])
            order.append(obj.Name)
        if sub and sub not in grouped[obj.Name][1]:
            grouped[obj.Name][1].append(sub)
    # (a whole object: "" is its element; FreeCAD drops an entry with no element at all)
    return [(grouped[n][0], tuple(grouped[n][1]) or ("",)) for n in order]


def picks(value):
    """A LinkSubList property's value as [(obj, sub)]."""
    out = []
    for entry in value or []:
        obj, subs = entry[0], entry[1]
        if isinstance(subs, str):
            subs = [subs]
        for sub in subs or [""]:
            out.append((obj, sub))
    return out


def _still_there(value, what):
    """The picks of a setup's orientation or origin, or its error in plain words when one is gone."""
    found = picks(value)
    if any(sub.split(".")[-1].startswith("?") for _obj, sub in found):
        raise CamError(
            tr(
                "What was picked for the setup's origin is gone (the design changed): edit the setup "
                "and pick it again."
            )
            if what == "origin"
            else tr(
                "What was picked for the setup's orientation is gone (the design changed): edit the "
                "setup and pick it again."
            )
        )
    return found


def _next_label(doc, stem, skip=None):
    taken = {o.Label for o in doc.Objects if is_cam_object(o) and o is not skip}
    n = 1
    while "%s%d" % (stem, n) in taken:
        n += 1
    return "%s%d" % (stem, n)


# -- setups ------------------------------------------------------------------------------------
def setups(doc):
    if doc is None:
        return []
    return sorted(_SETUPS.of(doc), key=lambda o: o.ID)


def setup_options(setup):
    return core.setup_options(bodies.load_meta(setup, SETUP_PROP))


def design_bodies(doc, but=None):
    """The design's solid bodies (shown or hidden), without `but`."""
    return [b for b in bodies.solid_bodies(doc) if b is not but]


def models(setup):
    """The bodies the setup machines."""
    stock = getattr(setup, "CamStockSolid", None)
    chosen = [b for b in (setup.CamModels or []) if bodies.alive(b) and bodies.has_solid(b)]
    if chosen:
        return [b for b in chosen if b is not stock]
    return design_bodies(setup.Document, but=stock)


def create_setup(
    doc, options=None, model_bodies=None, label=None, z=None, x=None, point=None, stock=None
):
    """A new setup (Fusion: SETUP > New Setup). `model_bodies`: the bodies to machine
    (default: every solid body); `z`, `x`, `point`: (object, element) picks for the
    orientation and the origin; `stock`: the body used as stock ("From solid")."""
    if doc is None:
        raise CamError(tr("Open a design first."))
    opts = core.setup_options(options, design_units.length_unit(doc))
    obj = doc.addObject("App::FeaturePython", "CamSetup")
    SetupProxy(obj)
    bodies.mark(obj, SETUP)
    bodies.hide_from_timeline(obj)
    obj.Label = label or _next_label(doc, "Setup", obj)
    try:
        _apply_setup(obj, opts, model_bodies, z, x, point, stock)
        frame(obj)  # (refuses a setup without a model, a stock that leaves nothing...)
    except Exception:
        doc.removeObject(obj.Name)
        raise
    return obj


def _apply_setup(obj, opts, model_bodies, z, x, point, stock):
    if model_bodies is not None:
        obj.CamModels = [b for b in model_bodies if bodies.alive(b)]
    if z is not None:
        obj.CamZ = _links(z)
    if x is not None:
        obj.CamX = _links(x)
    if point is not None:
        obj.CamPoint = _links(point)
    if stock is not None or opts["stock"]["mode"] != "solid":
        obj.CamStockSolid = stock if opts["stock"]["mode"] == "solid" else None
    _note_picks(obj)
    _save(obj, SETUP_PROP, opts)
    _forget(obj.Document)


def update_setup(setup, options=None, model_bodies=None, z=None, x=None, point=None, stock=None):
    saved = bodies.load_meta(setup, SETUP_PROP)
    asked = (options or {}).get("machine") or {}
    if "kind" in asked and not any(k in asked for k in core.MACHINE_KEYS):
        saved.pop("machine", None)  # (another machine: its own limits, not the last one's)
    opts = core.setup_options(core.merge(saved, options))
    before = (
        setup.getPropertyByName(SETUP_PROP),
        list(setup.CamModels or []),
        setup.CamZ,
        setup.CamX,
        setup.CamPoint,
        setup.CamStockSolid,
    )
    try:
        _apply_setup(setup, opts, model_bodies, z, x, point, stock)
        frame(setup)
    except Exception:
        setattr(setup, SETUP_PROP, before[0])
        setup.CamModels, setup.CamZ, setup.CamX, setup.CamPoint = before[1:5]
        setup.CamStockSolid = before[5]
        _clean(setup)
        _forget(setup.Document)
        raise
    return setup


def delete_setup(setup):
    doc = setup.Document
    for op in operations(setup):
        doc.removeObject(op.Name)
    doc.removeObject(setup.Name)
    _forget(doc)


def duplicate_setup(setup):
    doc = setup.Document
    new = create_setup(
        doc,
        bodies.load_meta(setup, SETUP_PROP),
        list(setup.CamModels or []) or None,
        z=picks(setup.CamZ),
        x=picks(setup.CamX),
        point=picks(setup.CamPoint),
        stock=setup.CamStockSolid,
    )
    for op in operations(setup):
        duplicate_operation(op, new)
    return new


def set_suppressed(obj, on):
    obj.Suppressed = bool(on)
    _clean(obj)
    _forget(obj.Document)


# -- the setup's coordinates and stock ---------------------------------------------------------
def _direction(obj, sub):
    """The direction (design coordinates) a picked face (its normal, or a round face's axis)
    or edge (a straight one) gives."""
    shape = bodies.global_shape(obj, copy=False)
    element = shape.getElement(sub)
    if sub.startswith("Face"):
        surface = element.Surface
        if hasattr(surface, "Axis") and surface.TypeId != "Part::GeomPlane":
            axis = surface.Axis
            return [axis.x, axis.y, axis.z]
        u0, u1, v0, v1 = element.ParameterRange
        n = element.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        return [n.x, n.y, n.z]
    if sub.startswith("Edge"):
        curve = element.Curve
        if hasattr(curve, "Direction"):
            d = curve.Direction
            return [d.x, d.y, d.z]
        if hasattr(curve, "Axis"):
            return [curve.Axis.x, curve.Axis.y, curve.Axis.z]
        a, b = element.Vertexes[0].Point, element.Vertexes[-1].Point
        return [b.x - a.x, b.y - a.y, b.z - a.z]
    raise CamError(tr("Pick a face or a straight edge for the direction."))


def _pick_point(obj, sub):
    shape = bodies.global_shape(obj, copy=False)
    element = shape.getElement(sub)
    if sub.startswith("Vertex"):
        return element.Point
    if sub.startswith("Edge") and hasattr(element.Curve, "Center"):
        return element.Curve.Center
    return element.CenterOfMass


def _oriented(shape, rotation):
    """`shape` (design coordinates) turned into the setup's orientation."""
    matrix = App.Placement(V(0, 0, 0), rotation).inverse().toMatrix()
    return shape.transformed(matrix, True)


def _box_of(shapes):
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for shape in shapes:
        try:
            bb = shape.optimalBoundingBox(False, False)
        except Exception:
            bb = shape.BoundBox
        for i, (a, b) in enumerate(((bb.XMin, bb.XMax), (bb.YMin, bb.YMax), (bb.ZMin, bb.ZMax))):
            lo[i] = min(lo[i], a)
            hi[i] = max(hi[i], b)
    return [round(v, 6) for v in lo + hi]


def _model_box(models, axes):
    """The box round the models in the setup's coordinates (drawing_box: of a big design only the few that stick out are
    measured, and those once)."""
    from . import drawing_box

    box = drawing_box.seen_along(models, axes)
    if box is None:
        raise CamError(tr("There is no solid body to machine: model the part first."))
    return [round(v, 6) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)]


class _Turned:
    """The models in the setup's coordinates, each made when it is first asked for: a dialog
    needs their box, and the shape of what is picked."""

    def __init__(self, models, rotation, shift):
        self._bodies, self._rotation, self._shift = models, rotation, shift
        self._made = {}

    def __len__(self):
        return len(self._bodies)

    def __iter__(self):
        return (self[i] for i in range(len(self._bodies)))

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self[i] for i in range(len(self._bodies))[index]]
        index = range(len(self._bodies))[index]
        shape = self._made.get(index)
        if shape is None:
            body = bodies.global_shape(self._bodies[index], copy=False)
            shape = _oriented(body, self._rotation)
            shape.translate(self._shift)
            self._made[index] = shape
        return shape


class Frame:
    """A setup's geometry: its bodies, its work coordinate system (`placement`: setup ->
    design coordinates), the model's and the stock's boxes and the shapes, all in the setup's
    coordinates (X, Y, Z as the machine sees the part)."""

    def __init__(self, setup):
        self.setup = setup
        opts = setup_options(setup)
        self.options = opts
        self.bodies = models(setup)
        if not self.bodies:
            raise CamError(tr("There is no solid body to machine: model the part first."))
        wcs = opts["wcs"]
        z = _still_there(setup.CamZ, "orientation")
        x = _still_there(setup.CamX, "orientation")
        z_dir = _direction(*z[0]) if z and wcs["orientation"] in ("z_x", "z_y") else None
        x_dir = y_dir = None
        if x:
            if wcs["orientation"] == "z_x":
                x_dir = _direction(*x[0])
            elif wcs["orientation"] == "z_y":
                y_dir = _direction(*x[0])
        if wcs["orientation"] == "x_y":
            x_dir = _direction(*z[0]) if z else None
            y_dir = _direction(*x[0]) if x else None
        xa, ya, za = core.wcs_axes(
            wcs["orientation"], z_dir, x_dir, y_dir, wcs["flip_z"], wcs["flip_x"]
        )
        self.axes = (xa, ya, za)
        matrix = App.Matrix(
            xa[0], ya[0], za[0], 0, xa[1], ya[1], za[1], 0, xa[2], ya[2], za[2], 0, 0, 0, 0, 1
        )
        self.rotation = App.Rotation(matrix)
        model_box = _model_box(self.bodies, self.axes)
        stock = opts["stock"]
        self.stock_solid = None
        self.rest = False  # the stock is what the preceding setup left (Fusion's rest material)
        self.rest_note = None
        if stock["mode"] == "preceding":
            # Fusion's "From preceding setup": what the preceding setup's operations left of
            # its stock (its simulation, made a solid: rest_stock), as it lies now that the
            # part was turned. While that setup's toolpaths are not all up to date it is
            # that setup's whole stock (the safe side for the tool), and the setup says so.
            before = preceding(setup)
            if before is None:
                raise CamError(
                    tr(
                        "Stock From preceding setup: this is the first setup, there is none "
                        "before it. Pick another stock mode, or make the first setup first."
                    )
                )
            try:
                rest, why = rest_stock(before)
                if rest is not None:
                    self.stock_solid = _oriented(rest, self.rotation)
                    self.rest = True
                else:
                    self.stock_solid = _oriented(_frame_of(before).stock_shape(), self.rotation)
                    self.rest_note = why
            except RecursionError:
                raise CamError(
                    tr("Stock From preceding setup: the setups take their stock in a circle.")
                )
            stock_box = _box_of([self.stock_solid])
        elif stock["mode"] in core.CYLINDER_MODES:
            import Part

            # round stock along the setup's Z, X or Y: as far round as the model reaches from
            # that axis through the middle of its box (every corner of the model's edges)
            axis = core.AXES[stock.get("axis") or "z"]
            oriented = _Turned(self.bodies, self.rotation, V(0, 0, 0))
            others = [i for i in range(3) if i != axis]
            mid = [(model_box[i] + model_box[i + 3]) / 2.0 for i in range(3)]
            reach = 0.0
            for shape in oriented:
                points = [v.Point for v in shape.Vertexes]
                for edge in shape.Edges:
                    if edge.Degenerated:  # a sphere's or a cone's pole: a point, no curve
                        continue
                    try:
                        points += edge.discretize(24)
                    except Exception:
                        points += [edge.Vertexes[0].Point] if edge.Vertexes else []
                for q in points:
                    reach = max(reach, math.hypot(*[q[i] - mid[i] for i in others]))
            direction = V(*[1.0 if i == axis else 0.0 for i in range(3)])
            reach = max(reach, _reach_from_axis(oriented, model_box, axis, mid, reach))
            rs = core.round_stock(model_box, stock, reach)
            base = V(*[rs["lo"] if i == axis else rs["centre"][i] for i in range(3)])
            length = rs["hi"] - rs["lo"]
            self.stock_solid = Part.makeCylinder(rs["radius"], length, base, direction)
            if rs["inner"] > 0:
                bore = Part.makeCylinder(
                    rs["inner"], length + 2.0, base - direction * 1.0, direction
                )
                self.stock_solid = self.stock_solid.cut(bore)
                try:
                    into = sum(s.common(bore).Volume for s in oriented)
                except Exception:
                    into = 0.0
                if into > 1e-3:
                    self.bore_note = tr(
                        "The model reaches into the tube's bore ({volume} mm3 of it): make the "
                        "Inner Diameter smaller.",
                        volume=core.fmt(into, 1),
                    )
                else:
                    # touching the bore (a ring as wide inside as the tube): nothing is left
                    # there to finish, and the smallest error cuts air or the part
                    try:
                        gap = min(s.distToShape(bore)[0] for s in oriented)
                    except Exception:
                        gap = None
                    if gap is not None and gap < BORE_TOUCH:
                        self.bore_note = tr(
                            "The model touches the tube's bore: nothing is left there to "
                            "machine. Make the Inner Diameter a little smaller."
                        )
            stock_box = core.round_box(rs)
        elif stock["mode"] == "solid":
            solid = getattr(setup, "CamStockSolid", None)
            if solid is None or not bodies.alive(solid) or not bodies.has_solid(solid):
                raise CamError(tr("Stock From solid: pick the body that is the stock."))
            self.stock_solid = _oriented(bodies.global_shape(solid), self.rotation)
            stock_box = _box_of([self.stock_solid])
        else:
            stock_box = core.stock_box(model_box, stock)
        origin_mode = wcs["origin"]
        if origin_mode == "stock_point":
            origin = core.box_point(stock_box, wcs["box_point"])
        elif origin_mode == "model_point":
            origin = core.box_point(model_box, wcs["box_point"])
        elif origin_mode == "selected":
            point = _still_there(setup.CamPoint, "origin")
            if not point:
                raise CamError(
                    tr("Origin Selected point: click a corner, an edge or a face for the origin.")
                )
            p = self.rotation.inverted().multVec(_pick_point(*point[0]))
            origin = [p.x, p.y, p.z]
        else:
            origin = [0.0, 0.0, 0.0]
        self.origin = origin
        shift = V(-origin[0], -origin[1], -origin[2])
        self.placement = App.Placement(self.rotation.multVec(V(*origin)), self.rotation)
        self.shapes = _Turned(self.bodies, self.rotation, shift)
        if self.stock_solid is not None:
            self.stock_solid.translate(shift)
        self.model_box = [model_box[i] - origin[i % 3] for i in range(6)]
        self.stock_box = [stock_box[i] - origin[i % 3] for i in range(6)]
        self.warnings = core.stock_warnings(self.model_box, self.stock_box)
        if self.rest_note:
            self.warnings.append(tr("Stock From preceding setup: {note}", note=self.rest_note))
        if getattr(self, "bore_note", None):
            self.warnings.append(self.bore_note)

    def stock_shape(self, design=True):
        """The stock as a solid, in design coordinates (or the setup's)."""
        import Part

        if self.stock_solid is not None:
            shape = self.stock_solid.copy()
        else:
            b = self.stock_box
            shape = Part.makeBox(b[3] - b[0], b[4] - b[1], b[5] - b[2], V(b[0], b[1], b[2]))
        if design:
            shape = shape.transformed(self.placement.toMatrix(), True)
        return shape

    def index_of(self, body):
        for i, b in enumerate(self.bodies):
            if b is body:
                return i
        return None

    def to_design(self, point):
        return self.placement.multVec(V(*point))


def preceding(setup):
    """The setup before this one in the browser (the one "From preceding setup" means)."""
    found = setups(setup.Document)
    index = found.index(setup) if setup in found else -1
    return found[index - 1] if index > 0 else None


def _frame_of(setup):
    """A setup's Frame for another setup's use (always its own stock, worked out now)."""
    return Frame(setup)


_REST = {}  # (design, rest_key) -> the material a setup leaves, design coordinates


def rest_key(setup, look=shape_box.plain):
    """What the material `setup` leaves depends on: its stock and its toolpaths."""
    parts = [setup.Name, setup_signature(setup, look)]
    for op in postable(setup):
        res = result(op)
        kept = shape_print.without(res.get("fingerprint"))
        parts.append([op.Name, kept, res.get("generated"), state(op, setup)])
    return core.digest(parts)


def rest_stock(setup):
    """The material `setup`'s operations leave of its stock (Fusion's rest material, for
    the next setup's Stock From preceding setup): its simulation played to the end
    (manufacture_sim.rest_boxes: never less than there is), as a solid in design
    coordinates. Returns (solid, None), or (None, why) while it cannot be known: the setup has
    no operation, or a toolpath is missing or out of date."""
    chosen = postable(setup)
    if not chosen:
        return None, tr(
            "{setup} has no operation yet, so its whole stock is used.", setup=setup.Label
        )
    stale = [o.Label for o in chosen if state(o, setup) != "valid"]
    if stale:
        return None, (
            tr(
                "{setup}'s toolpaths are not all up to date ({operations}), so its whole stock is used: "
                "generate them to start from what they leave.",
                setup=setup.Label,
                operations=", ".join(stale),
            )
        )
    key = (setup.Document.Name, rest_key(setup))
    found = _REST.get(key)
    if found is not None:
        return found.copy(), None
    import Part

    from . import manufacture_sim

    play = playback(setup, chosen)
    play.finish()
    boxes = manufacture_sim.rest_boxes(play.stock)
    if not boxes:
        return None, tr(
            "{setup} cuts its whole stock away, so its whole stock is used.", setup=setup.Label
        )
    solids = [
        Part.makeBox(b[3] - b[0], b[4] - b[1], b[5] - b[2], V(b[0], b[1], b[2])) for b in boxes
    ]
    shape = solids[0] if len(solids) == 1 else solids[0].multiFuse(solids[1:])
    try:
        shape = merge_faces.refined(shape)
    except Exception:
        pass
    fr = frame(setup)
    if fr.stock_solid is not None:
        # seen from above the simulation cannot know what was already gone underneath: the
        # setup's own stock (what a setup before it left, cut from another side, or a stock
        # solid) takes that away
        try:
            common = shape.common(fr.stock_solid)
            if common.isValid() and common.Volume > 1e-6:
                shape = common
        except Exception as exc:
            warn("manufacture: the material %s leaves: %s" % (setup.Label, exc))
    shape = shape.transformed(fr.placement.toMatrix(), True)
    if len(_REST) > 16:
        _REST.clear()
    _REST[key] = shape
    log(
        "the material %s leaves: %d boxes, %.0f of %.0f mm3"
        % (setup.Label, len(boxes), shape.Volume, play.stock.start_volume())
    )
    return shape.copy(), None


_FRAMES = {}


def _forget(doc=None):
    _FRAMES.clear()
    _SIGS.clear()


def frame(setup):
    """The setup's Frame (kept until the design changes)."""
    from . import doc_epoch

    key = (setup.Document.Name, setup.Name)
    epoch = doc_epoch.value() if doc_epoch.installed() else None
    found = _FRAMES.get(key)
    if found is not None and epoch is not None and found[0] == epoch:
        return found[1]
    made = Frame(setup)
    if epoch is not None:
        _FRAMES[key] = (doc_epoch.value(), made)
    return made


# -- operations --------------------------------------------------------------------------------
def operations(setup):
    """The setup's operations in machining order."""
    if setup is None:
        return []
    return [o for o in (setup.CamOperations or []) if bodies.alive(o) and is_op(o)]


def setup_of(op):
    try:  # (the setup's list is a hidden link: FreeCAD keeps no back reference for it)
        for obj in setups(op.Document):
            if op in (obj.CamOperations or []):
                return obj
    except Exception:
        pass
    return None


def op_data(op):
    data = bodies.load_meta(op, OP_PROP)
    data.setdefault("kind", "contour2d")
    if data["kind"] == "engrave":
        # (an Engrave made before there was a V-carve follows its lines, as it was made)
        data.setdefault("options", {}).setdefault("passes", {}).setdefault("v_carve", False)
    data["options"] = core.op_options(data["kind"], data.get("options"))
    return data


def operation_data(op):
    """op_data under a name the AI step files can use (their own steps are named op_...)."""
    return op_data(op)


def op_picks(op):
    return picks(op.References)


def engine_info():
    """What FreeCAD's CAM on this computer can do (manufacture_engine.engine_info)."""
    if not _INFO:
        try:
            from . import manufacture_engine

            _INFO.update(manufacture_engine.engine_info())
            if not _INFO["ocl"]:  # (the Quest's app: manufacture_ocl stands in for it)
                _INFO["ocl"] = manufacture_ocl.np is not None
        except Exception as exc:
            _INFO.update({"ocl": False, "posts": [], "error": str(exc)})
    return _INFO


_INFO = {}


def available(kind):
    """(True, "") when the operation can be made here, else (False, why)."""
    if kind in core.NOT_BUILT:
        return False, core.NOT_BUILT[kind][2]
    info = core.OPERATIONS.get(kind)
    if info is None:
        return False, tr("Unknown operation.")
    if info.get("ocl") and not engine_info().get("ocl"):
        return False, core.OCL_MISSING
    return True, ""


def add_operation(setup, kind, refs=None, options=None, label=None):
    """A new operation of `kind` at the end of `setup` (no toolpath yet: generate())."""
    ok, why = available(kind)
    if not ok:
        raise CamError(
            tr(
                "{operation} is not available. {reason}",
                operation=core.op_title(kind) if kind in core.OPERATIONS else kind,
                reason=why,
            )
        )
    doc = setup.Document
    opts = core.op_options(kind, options, design_units.length_unit(doc))
    if opts.get("tool"):
        opts["tool"] = core.fit_tool(opts["tool"], setup_options(setup)["machine"])
    obj = doc.addObject("App::FeaturePython", "CamOp")
    OpProxy(obj)
    bodies.mark(obj, OP)
    bodies.hide_from_timeline(obj)
    stem = core.op_title(kind).replace("Clearing", "").strip()
    obj.Label = label or _next_label(doc, stem, obj)
    obj.References = _links(refs)
    _note_picks(obj)
    _save(obj, OP_PROP, {"kind": kind, "options": opts})
    setup.CamOperations = list(setup.CamOperations or []) + [obj]
    _clean(setup, obj)
    _forget(doc)
    return obj


def update_operation(op, refs=None, options=None):
    data = bodies.load_meta(op, OP_PROP)
    kind = data.get("kind", "contour2d")
    if options is not None:
        data["options"] = core.op_options(kind, options)
    if refs is not None:
        op.References = _links(refs)
        _note_picks(op)
    _save(op, OP_PROP, data)
    _forget(op.Document)
    return op


def delete_operation(op):
    doc = op.Document
    setup = setup_of(op)
    if setup is not None:
        setup.CamOperations = [o for o in (setup.CamOperations or []) if o is not op]
        _clean(setup)
    doc.removeObject(op.Name)
    _forget(doc)


def duplicate_operation(op, setup=None):
    setup = setup or setup_of(op)
    data = op_data(op)
    return add_operation(setup, data["kind"], op_picks(op), data["options"])


def move_operation(op, delta):
    """Move the operation up (-1) or down (+1) in its setup's order."""
    setup = setup_of(op)
    if setup is None:
        return False
    order = list(setup.CamOperations or [])
    i = order.index(op)
    j = i + int(delta)
    if j < 0 or j >= len(order):
        return False
    order[i], order[j] = order[j], order[i]
    setup.CamOperations = order
    _clean(setup)
    _forget(op.Document)
    return True


# -- the picked geometry, in the setup's coordinates ------------------------------------------
def _horizontal(face, tol=1e-6):
    """The Z of a flat face at right angles to the tool axis, or None."""
    try:
        if face.Surface.TypeId != "Part::GeomPlane":
            return None
        if abs(abs(face.Surface.Axis.z) - 1.0) > tol:
            return None
        return face.CenterOfMass.z
    except Exception:
        return None


def find_holes(shape, bosses=False):
    """The round holes along the tool axis in `shape` (setup coordinates): [{"center": (x,
    y), "diameter", "top", "bottom", "faces": [names], "edge": a circular edge's name}].
    bosses: the round bosses instead."""
    import math

    groups = {}
    for index, face in enumerate(shape.Faces, 1):
        surface = face.Surface
        if surface.TypeId != "Part::GeomCylinder":
            continue
        axis = surface.Axis
        if abs(abs(axis.z) - 1.0) > 1e-6:
            continue
        u0, u1, v0, v1 = face.ParameterRange
        u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
        point = face.valueAt(u, v)
        normal = face.normalAt(u, v)
        centre = surface.Center
        radial = V(point.x - centre.x, point.y - centre.y, 0)
        if (radial.dot(normal) > 0) != bosses:
            continue  # (outwards: the material is inside, a round boss, not a hole)
        key = (round(centre.x, 4), round(centre.y, 4), round(surface.Radius, 4))
        group = groups.setdefault(key, {"span": 0.0, "top": -1e99, "bottom": 1e99, "faces": []})
        group["span"] += abs(u1 - u0)
        bb = face.BoundBox
        group["top"] = max(group["top"], bb.ZMax)
        group["bottom"] = min(group["bottom"], bb.ZMin)
        group["faces"].append("Face%d" % index)
    out = []
    for (x, y, r), group in sorted(groups.items()):
        if group["span"] < 2.0 * math.pi - 1e-3:
            continue  # a rounded corner, not a full hole
        edge = None
        for name in group["faces"]:
            face = shape.getElement(name)
            for candidate in face.Edges:
                curve = candidate.Curve
                if curve.TypeId == "Part::GeomCircle" and abs(curve.Radius - r) < 1e-4:
                    number = edge_faces.edge_number(shape, candidate)
                    if number is not None:
                        edge = "Edge%d" % number
                if edge:
                    break
            if edge:
                break
        out.append(
            {
                "center": (x, y),
                "diameter": 2.0 * r,
                "top": round(group["top"], 6),
                "bottom": round(group["bottom"], 6),
                "faces": group["faces"],
                "edge": edge,
            }
        )
    return out


def chain(shape, edge_name):
    """Fusion's chain selection: the names of the edges of the closed loop the picked edge
    belongs to, at its height (the boundary of the flat face at right angles to the tool
    axis it bounds, else the edges joined to it end to end at the same height). Just the
    edge when it is no part of such a loop."""
    try:
        edge = shape.getElement(edge_name)
    except Exception:
        return [edge_name]
    bb = edge.BoundBox
    if abs(bb.ZMax - bb.ZMin) > 1e-6:
        return [edge_name]

    def names_of(edges):
        out = []
        for wanted in edges:
            for i, other in enumerate(shape.Edges, 1):
                if other.isSame(wanted):
                    out.append("Edge%d" % i)
                    break
        return out

    best = None
    for face in shape.Faces:
        if _horizontal(face) is None:
            continue
        for wire in face.Wires:
            if any(e.isSame(edge) for e in wire.Edges):
                found = names_of(wire.Edges)
                # the outer loop of the lower of the two faces is the contour to walk
                if best is None or len(found) > len(best):
                    best = found
    if best:
        return best
    z = bb.ZMin
    level = [
        (i, e)
        for i, e in enumerate(shape.Edges, 1)
        if abs(e.BoundBox.ZMin - z) < 1e-6 and abs(e.BoundBox.ZMax - z) < 1e-6
    ]
    taken = {edge_name}
    ends = [v.Point for v in edge.Vertexes]
    grew = True
    while grew:
        grew = False
        for i, other in level:
            name = "Edge%d" % i
            if name in taken:
                continue
            if any((v.Point - p).Length < 1e-6 for v in other.Vertexes for p in ends):
                taken.add(name)
                ends.extend(v.Point for v in other.Vertexes)
                grew = True
    return sorted(taken, key=lambda n: int(n[4:]))


def _material_outside(shape, wire_edges, z):
    """True when the model has material just outside the closed loop `wire_edges` at its
    height (a pocket or a hole: the tool stays inside), False for an outer contour."""
    import Part

    try:
        wire = Part.Wire(Part.__sortEdges__(list(wire_edges)))
        face = Part.Face(wire)
    except Exception:
        return False
    for edge in wire_edges:
        try:
            first, last = edge.ParameterRange
            mid = (first + last) / 2.0
            point = edge.valueAt(mid)
            tangent = edge.tangentAt(mid)
        except Exception:
            continue
        normal = V(tangent.y, -tangent.x, 0)
        if normal.Length < 1e-9:
            continue
        normal.normalize()
        out, inn = None, None
        for sign in (1.0, -1.0):
            probe = point + normal * (0.05 * sign)
            if face.distToShape(Part.Vertex(V(probe.x, probe.y, z)))[0] > 1e-4:
                out = probe
            else:
                inn = probe
        if out is None:
            continue
        if shape.isInside(V(out.x, out.y, z + 0.05), 1e-5, False):
            return True
        # nothing above the loop: a pocket's rim when the part is outside it, not inside, just
        # below (before: the tool went round the outside of the rim, through the part)
        under = [
            bool(p is not None and shape.isInside(V(p.x, p.y, z - 0.05), 1e-5, False))
            for p in (out, inn)
        ]
        return under == [True, False]
    return False


def resolve(op, fr=None):
    """What the operation's picks mean, in its setup's coordinates: {"parts": [...] (see
    manufacture_core.engine_plan), "selection": the height of what is picked or None,
    "counts": {"faces", "edges", "holes"}, "holes": [...], "warnings": [...]}."""
    setup = setup_of(op)
    if setup is None:
        raise CamError(tr("The operation has no setup any more."))
    fr = fr or frame(setup)
    data = op_data(op)
    kind = data["kind"]
    info = core.op_info(kind)
    options = data["options"]
    chosen = []
    curves = []  # sketch curves and texts (manufacture_curves)
    lost = 0
    for obj, sub in op_picks(op):
        if manufacture_curves.is_curves(obj) and not (sub or "").startswith("?"):
            curves.append((obj, sub))
            continue
        index = fr.index_of(bodies.body_of(obj) or obj)
        if index is None or not sub or sub.startswith("?"):
            lost += 1
            continue
        try:
            element = fr.shapes[index].getElement(sub)
        except Exception:
            lost += 1
            continue
        chosen.append((index, sub, element))
    out = {
        "parts": [],
        "selection": None,
        "counts": {"faces": 0, "edges": 0, "holes": 0},
        "warnings": [],
        "lost": lost,
    }
    if lost:
        out["warnings"].append(
            trn(
                "{n} of the picks is gone (the design changed): pick again on the Geometry tab.",
                "{n} of the picks are gone (the design changed): pick again on the Geometry tab.",
                lost,
            )
        )
    if kind in core.BOUNDARY_KINDS:
        return _bounded(kind, options, fr, chosen, curves, out)
    drawn = []
    if curves:
        if not info.get("curves"):
            raise CamError(
                tr(
                    "{operation} does not take sketch curves: pick holes of the part.",
                    operation=info["title"],
                )
                if "holes" in info["geometry"]
                else tr(
                    "{operation} does not take sketch curves: pick faces of the part.",
                    operation=info["title"],
                )
            )
        drawn, gone = manufacture_curves.parts_of(
            kind, curves, fr.placement, info["title"], _sideways(kind, options)
        )
        out["counts"]["open"] = sum(1 for p in drawn if p.get("open"))
        if gone:
            out["lost"] += gone
            out["warnings"].append(
                trn(
                    "{n} of the picked sketch curves is gone (the sketch changed): pick again on the "
                    "Geometry tab.",
                    "{n} of the picked sketch curves are gone (the sketch changed): pick again on the "
                    "Geometry tab.",
                    gone,
                )
            )
    out["counts"]["faces"] = sum(1 for _i, s, _e in chosen if s.startswith("Face"))
    out["counts"]["edges"] = sum(1 for _i, s, _e in chosen if s.startswith("Edge")) + len(drawn)
    heights = [e.BoundBox.ZMin for _i, _s, e in chosen] + [p["bottom"] for p in drawn]
    if "holes" in info["geometry"]:
        said = list(out["warnings"])  # (the gone picks: kept, the holes' own added)
        out.update(_resolve_holes(kind, options, fr, chosen))
        out["warnings"] = said + out["warnings"]
        return out
    if heights:
        out["selection"] = round(min(heights), 6)
    if kind == "face":
        _faces_up(kind, chosen)
        base = _group(chosen)
        if not base:
            base = _top_faces(fr)
        out["parts"] = [{"base": base}]
    elif kind == "contour2d":
        out["parts"] = _contour_parts(fr, chosen, _diameter(options))
    elif kind in ("adaptive2d", "pocket2d", "pocket3d"):
        _faces_up(kind, chosen)
        parts = {}
        for index, sub, element in chosen:
            if sub.startswith("Face"):
                z = _horizontal(element)
                if z is None and kind != "pocket3d":
                    raise CamError(
                        tr(
                            "{face} is not a flat face at right angles to the tool: pick the pocket's "
                            "floor "
                            "or its top edge.",
                            face=sub,
                        )
                    )
                bottom = round(z if z is not None else element.BoundBox.ZMin, 6)
            else:
                bottom = round(element.BoundBox.ZMin, 6)
            part = parts.setdefault(bottom, {"base": {}, "bottom": bottom, "side": "inside"})
            if sub.startswith("Face") and kind != "pocket3d":
                grown, opened = _open_pocket(fr, element.OuterWire, _diameter(options))
                if grown is not None and opened:
                    part.setdefault("areas", []).append(grown)
                    continue
            elif sub.startswith("Edge") and kind != "pocket3d":
                part.setdefault("loose", {}).setdefault(index, []).append((sub, element))
                continue
            part["base"].setdefault(index, []).append(sub)
        for bottom, part in parts.items():
            # picked edges: the floor inside each closed loop of them, whole where it is open
            # (FreeCAD's pocket made nothing of a step's edges)
            lowest = options["heights"]["bottom"]
            deep = bottom + float(lowest["offset"]) if lowest["from"] == "selection" else None
            for index, items in part.pop("loose", {}).items():
                wires, left = _loops(items)
                if left:
                    raise CamError(
                        trn(
                            "{edges} is no closed loop: click the pocket's floor, or one edge of its "
                            "outline (the click takes the whole loop).",
                            "{edges} are no closed loop: click the pocket's floor, or one edge of its "
                            "outline (the click takes the whole loop).",
                            len(left),
                            edges=core.and_list(left[:3]),
                        )
                    )
                for wire in wires:
                    face, _opened = _open_pocket(fr, wire, _diameter(options), deep)
                    if face is not None:
                        part.setdefault("areas", []).append(face)
        for bottom in sorted(parts, reverse=True):
            part = parts[bottom]
            part["base"] = [[i, subs] for i, subs in sorted(part["base"].items())]
            out["parts"].append(part)
    else:  # slot, trace, engrave, 2D chamfer: the picks as they are
        if kind == "chamfer2d":
            _check_chamfer_edges(fr, chosen)
        if kind == "slot":
            # FreeCAD's Slot reads only the first two picks (one: along it; two: from the
            # middle of one to the middle of the other) and drops the rest: four edges of a
            # loop gave one diagonal cut. Each pick is its own slot, along it
            out["parts"] = [
                {"base": _group([item]), "bottom": round(item[2].BoundBox.ZMin, 6)}
                for item in chosen
            ]
        elif core.v_carve(kind, options):
            out["parts"] = _carved(chosen)
        elif _sideways(kind, options):
            out["parts"] = [
                {"base": [], "curve": curve, "bottom": z}
                for curve, z in manufacture_curves.ways([e for _i, _s, e in chosen], info["title"])
            ]
        else:
            out["parts"] = [{"base": _group(chosen), "bottom": out["selection"]}] if chosen else []
    if core.v_carve(kind, options):  # (the areas inside the curves, not the curves)
        for part in drawn:
            part["areas"] = part["letters"]
            if not part["areas"]:
                raise CamError(OPEN_CARVE)
    out["parts"] += drawn
    if kind == "pocket2d":
        _rest_and_islands(fr, options, out)
    if kind == "adaptive2d" and options["geometry"].get("rest"):
        for part in out["parts"]:
            part["floors"] = [_loops_of(f) for f in _floors_of(fr, part)]
    return out


def _sideways(kind, options):
    """Does Trace run beside its curves (Sideways Compensation), not on them?"""
    return kind == "trace" and options["passes"].get("sideways", "center") != "center"


def _floors_of(fr, part):
    """The flat faces a pocket's part clears."""
    faces = list(part.get("areas") or [])
    for index, subs in part.get("base") or []:
        faces += [fr.shapes[index].getElement(s) for s in subs if s.startswith("Face")]
    return faces


def _bounded(kind, options, fr, chosen, curves, out):
    """A 3D strategy's one part: the whole model, inside its Machining Boundary."""
    how = options["geometry"]["boundary"]
    part = {"base": []}
    out["parts"] = [part]
    if how == "none":
        return out
    title = core.op_title(kind)
    if how == "selection":
        out["counts"]["faces"] = sum(1 for _i, s, _e in chosen if s.startswith("Face"))
        out["counts"]["edges"] = len(chosen) - out["counts"]["faces"] + len(curves)
        drawn, gone = manufacture_curves.collect(curves, fr.placement, title)
        if gone:
            out["lost"] += gone
            out["warnings"].append(
                trn(
                    "{n} of the picked sketch curves is gone (the sketch changed): pick again on the "
                    "Geometry tab.",
                    "{n} of the picked sketch curves are gone (the sketch changed): pick again on the "
                    "Geometry tab.",
                    gone,
                )
            )
        if not chosen and not drawn:
            return out
        area = manufacture_regions.picked_area([(s, e) for _i, s, e in chosen], drawn.values())
    elif how == "box":
        area = manufacture_regions.box_area(fr.model_box)
    else:
        area = manufacture_regions.shadow(fr.shapes)
    part["boundary"] = [loop for face in area.Faces for loop in _loops_of(face)]
    if kind == "adaptive3d" and options["tool"]:
        # (its engine takes the area itself, and keeps the whole tool in it)
        stock = (
            float(options["passes"]["radial_stock"])
            if options["passes"].get("stock_to_leave")
            else 0.0
        )
        by = _diameter(options) / 2.0 + stock - core.boundary_off(options)
        part["areas"] = manufacture_regions.moved_out(area, by)
        if not part["areas"]:
            raise CamError(
                tr(
                    "The Machining Boundary has no room for this tool: make it bigger, or set the Tool "
                    "Containment to Tool Center On It."
                )
            )
    return out


def _loops_of(face, tolerance=0.005):
    """A flat face's outline and islands, each as points no further than `tolerance` off it."""
    wires = [face.OuterWire] + [w for w in face.Wires if not w.isSame(face.OuterWire)]
    return [[(p.x, p.y) for p in w.discretize(QuasiDeflection=tolerance)] for w in wires]


def _rest_and_islands(fr, options, out):
    """2D Pocket's parts: with Rest Machining only what a bigger tool left of their floors, and
    which of them have islands (their walls are finished too)."""
    rest = bool(options["geometry"].get("rest"))
    before, now = float(options["geometry"].get("rest_diameter") or 0.0), _diameter(options)
    if rest and before <= now:
        raise CamError(
            tr(
                "Rest Machining is for a smaller tool than the one before: that was {before} mm and this "
                "one is {now} mm (Geometry tab).",
                before=core.fmt(before),
                now=core.fmt(now),
            )
        )
    parts = []
    for part in out["parts"]:
        faces = _floors_of(fr, part)
        if rest:
            left, cleared = [], []
            for face in faces:
                more, free = manufacture_regions.rest_region(face, before, now)
                left += more
                cleared += free
            if not left:
                continue
            part = dict(part, base=[], areas=left, cleared=[_loops_of(f) for f in cleared])
            faces = left
        part["islands"] = any(len(f.Wires) > 1 for f in faces)
        part["floors"] = [_loops_of(f) for f in faces]
        parts.append(part)
    if rest and out["parts"] and not parts:
        raise CamError(
            tr(
                "A {before} mm tool leaves nothing there that this tool could take: there is no rest to "
                "machine.",
                before=core.fmt(before),
            )
        )
    out["parts"] = parts


OPEN_CARVE = tr(
    "V-Carve needs closed outlines, and the picked curves close none: close them in the "
    "sketch, or untick V-Carve (Passes tab) to follow the lines as they are."
)


def _carved(chosen):
    """Engrave with V-Carve on the part's own faces and edges: the areas inside them."""
    parts = {}
    loose = {}
    for _index, sub, element in chosen:
        if element.BoundBox.ZLength > 1e-4:
            raise CamError(
                tr(
                    "{pick} is not level (at right angles to the tool): V-Carve needs a flat area.",
                    pick=sub,
                )
            )
        z = round(element.BoundBox.ZMin, 4)
        if sub.startswith("Face"):
            parts.setdefault(z, []).append(element)
        else:
            loose.setdefault(z, []).append((sub, element))
    for z, items in loose.items():
        wires, left = _loops(items)
        if left:
            raise CamError(OPEN_CARVE)
        parts.setdefault(z, []).extend(manufacture_regions._faces_of(wires))
    return [
        {"base": [], "areas": faces, "bottom": z}
        for z, faces in sorted(parts.items(), reverse=True)
    ]


def _inside_corner(shape, edge, step=0.05):
    """True when `edge` (level, in the setup's coordinates) is an inside corner: just over it,
    on one side or the other, there is material (a pocket's floor meets its wall there). A
    chamfer mill cannot chamfer such an edge: following it, it cuts into the wall."""
    if edge.BoundBox.ZLength > 1e-6 or edge.Length < 1e-6:
        return False
    a, b = edge.FirstParameter, edge.LastParameter
    for u in (a + 0.5 * (b - a), a + 0.25 * (b - a), a + 0.75 * (b - a)):
        point = edge.valueAt(u)
        tangent = edge.tangentAt(u)
        side = V(-tangent.y, tangent.x, 0.0)
        if side.Length < 1e-9:
            continue
        side.normalize()
        for sign in (1.0, -1.0):
            probe = point + side * (sign * step) + V(0, 0, step)
            if shape.isInside(probe, 1e-7, False):
                return True
    return False


def _check_chamfer_edges(fr, chosen):
    """2D Chamfer chamfers the outer (top) edges it is given; refuse an inside corner (the
    edges of a pocket's floor, a step's foot) with why (before: the chamfer ran along the
    floor's edge at the floor's depth and cut the walls)."""
    bad = []
    for index, sub, element in chosen:
        shape = fr.shapes[index]
        if sub.startswith("Face"):
            if _horizontal(element) is None:
                continue  # (an angled face: FreeCAD lifts its lower edge to its upper one)
            edges = element.Edges
        elif sub.startswith("Edge"):
            edges = [element]
        else:
            continue
        if any(_inside_corner(shape, e) for e in edges):
            bad.append(tr("the edges of {face}", face=sub) if sub.startswith("Face") else sub)
    if bad:
        raise CamError(
            trn(
                "2D Chamfer cannot follow {edges}: that is an inside corner (where a floor meets a "
                "wall), and a chamfer mill there would cut into the wall. Pick the top edge of the "
                "pocket or the outside edge you want chamfered.",
                "2D Chamfer cannot follow {edges}: those are an inside corner (where a floor meets a "
                "wall), and a chamfer mill there would cut into the wall. Pick the top edge of the "
                "pocket or the outside edge you want chamfered.",
                len(bad),
                edges=core.and_list(bad),
            )
        )


def _diameter(options):
    return float((options.get("tool") or {}).get("diameter") or 6.0)


def _group(chosen):
    grouped = {}
    for index, sub, _element in chosen:
        grouped.setdefault(index, []).append(sub)
    return [[i, subs] for i, subs in sorted(grouped.items())]


def _top_faces(fr):
    """The model's highest flat faces: what Face machines when nothing is picked."""
    top = fr.model_box[5]
    base = []
    for index, shape in enumerate(fr.shapes):
        names = []
        for i, face in enumerate(shape.Faces, 1):
            z = _horizontal(face)
            if z is not None and abs(z - top) < 1e-4:
                names.append("Face%d" % i)
        if names:
            base.append([index, names])
    if not base:  # a model without a flat top: its highest face stands for the outline
        best = None
        for index, shape in enumerate(fr.shapes):
            for i, face in enumerate(shape.Faces, 1):
                if best is None or face.BoundBox.ZMax > best[0]:
                    best = (face.BoundBox.ZMax, index, "Face%d" % i)
        if best is not None:
            base = [[best[1], [best[2]]]]
    return base


def _half_open(fr, wire, z, diameter):
    """2D Contour round a floor with a wall on some of its sides and none on others (a step
    along the part's edge): its contour part, or None for any other loop. The tool follows the
    walls from inside and goes round outside the open sides, clear of the part and, with little
    stock there, of the stock (before: it went round the outside of the whole floor, through the
    wall behind it)."""
    if wire.BoundBox.ZLength > 1e-6:
        return None
    gap = _side_stock(fr)
    reach = float(diameter) + 0.5 + (gap if gap <= 2.0 * diameter else 0.0)
    try:
        face, opened, walled = manufacture_regions.open_region(fr.shapes, wire, reach)
    except Exception as exc:
        log("manufacture: the open sides of a floor were not found: %s" % exc)
        return None
    if face is None or walled < 0.05 or opened < 0.05:
        return None
    return {
        "base": [],
        "areas": [face],  # (made for the toolpath: the engine gets it as a shape of its own)
        "side": "inside",
        "bottom": round(z, 6),
        "closed": True,
    }


def _side_stock(fr):
    """How far the stock stands out beside the part (mm), at most."""
    m, s = fr.model_box, fr.stock_box
    return max(0.0, m[0] - s[0], m[1] - s[1], s[3] - m[3], s[4] - m[4])


def _open_pocket(fr, wire, diameter, bottom=None):
    """A pocket's floor inside the loop `wire`, grown over its open sides so that the tool comes
    in from outside and leaves nothing there: (the floor, True when a side is open)."""
    gap = _side_stock(fr)
    # (half a millimetre more: 2D Adaptive finds a way in from outside, also into a narrow groove)
    reach = diameter / 2.0 + 0.5 + min(gap, float(diameter))
    try:
        face, opened, _walled = manufacture_regions.open_region(fr.shapes, wire, reach, bottom)
    except Exception as exc:
        log("manufacture: the open sides of a floor were not found: %s" % exc)
        return None, False
    return face, opened >= 0.05


def _loops(items):
    """Picked edges [(name, edge)] as closed loops: ([wire], [the names that close none])."""
    import Part

    wires, left = [], []
    for edges in Part.sortEdges([e for _n, e in items]):
        wire = Part.Wire(edges)
        if wire.isClosed() and wire.BoundBox.ZLength < 1e-6:
            wires.append(wire)
        else:
            left += [n for n, e in items if any(e.isSame(o) for o in edges)]
    return wires, left


def _contour_parts(fr, chosen, diameter=6.0):
    import Part

    parts = []
    loose = {}
    for index, sub, element in chosen:
        shape = fr.shapes[index]
        if sub.startswith("Face"):
            z = _horizontal(element)
            if z is None:
                raise CamError(
                    tr(
                        "{face} is not a flat face at right angles to the tool: for a contour pick a flat "
                        "face or the edges to follow.",
                        face=sub,
                    )
                )
            half = _half_open(fr, element.OuterWire, z, diameter)
            if half is not None:
                parts.append(half)
                continue
            inside = _material_outside(shape, element.OuterWire.Edges, z)
            parts.append(
                {
                    "base": [[index, [sub]]],
                    "side": "inside" if inside else "outside",
                    "bottom": round(z, 6),
                    "closed": True,
                }
            )
        elif sub.startswith("Edge"):
            loose.setdefault(index, []).append((sub, element))
    for index, items in sorted(loose.items()):
        shape = fr.shapes[index]
        left = list(items)
        while left:
            group = [left.pop(0)]
            grew = True
            while grew:
                grew = False
                for item in list(left):
                    if any(
                        (a.Point - b.Point).Length < 1e-6
                        for _n, e in group
                        for a in e.Vertexes
                        for b in item[1].Vertexes
                    ):
                        group.append(item)
                        left.remove(item)
                        grew = True
            edges = [e for _n, e in group]
            z = min(e.BoundBox.ZMin for e in edges)
            side = "outside"
            closed = False
            try:
                wire = Part.Wire(Part.__sortEdges__(edges))
                closed = wire.isClosed()
                half = _half_open(fr, wire, z, diameter) if closed else None
                if half is not None:
                    parts.append(half)
                    continue
                if closed and _material_outside(shape, edges, z):
                    side = "inside"
            except Exception:
                pass
            parts.append(
                {
                    "base": [[index, [n for n, _e in group]]],
                    "side": side,
                    "bottom": round(z, 6),
                    "closed": closed,
                }
            )
    return parts


def holes_of(setup, fr=None):
    """Every round hole along the tool axis in the setup's bodies: find_holes() per body with
    "model": the body's index."""
    fr = fr or frame(setup)
    out = []
    for index, shape in enumerate(fr.shapes):
        for hole in find_holes(shape):
            hole["model"] = index
            out.append(hole)
    return out


def _hole_open(fr, hole):
    """True when nothing of the part closes the hole just over its top."""
    x, y = hole["center"]
    probe = V(x, y, float(hole["top"]) + 0.05)
    try:
        return not fr.shapes[hole["model"]].isInside(probe, 1e-7, False)
    except Exception:
        return True


def _check_boss_open(fr, boss, sub):
    """A boss's thread is reached from above, all round: refused where the part is wider just
    over the boss (a bolt's shank seen from its head)."""
    r = boss["diameter"] / 2.0 + 0.05
    x, y = boss["center"]
    for dx, dy in ((r, 0.0), (-r, 0.0), (0.0, r), (0.0, -r)):
        if fr.shapes[boss["model"]].isInside(V(x + dx, y + dy, boss["top"] + 0.05), 1e-7, False):
            raise CamError(
                tr(
                    "The part is wider just above the {diameter} mm boss ({face}): the tool cannot reach it from "
                    "this side. Machine it in a setup from the other side (Setup > Flip Z).",
                    diameter=core.fmt(boss["diameter"]),
                    face=sub,
                )
            )


def _check_hole_open(fr, hole, sub):
    """A hole is machined from its top: refused with why when its top is closed (a blind hole
    that opens on the other side of the part: in a setup turned over, Drill went 20 mm through
    the part to reach it)."""
    if not _hole_open(fr, hole):
        raise CamError(
            tr(
                "The {diameter} mm hole ({face}) opens on the other side of the part: from this setup's side "
                "the tool would go through the part to reach it. Machine it in a setup from that "
                "side (Setup > Flip Z).",
                diameter=core.fmt(hole["diameter"]),
                face=sub,
            )
        )


def _faces_up(kind, chosen):
    """Floors picked for a pocket must face the tool: refused with why when one faces away
    (a pocket seen from below, in a setup turned over: the clearing cut 12 mm through the part
    to reach it)."""
    for _index, sub, element in chosen:
        if not sub.startswith("Face") or _horizontal(element) is None:
            continue
        try:
            u0, u1, v0, v1 = element.ParameterRange
            up = element.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0).z
        except Exception:
            continue
        if up < 0:
            raise CamError(
                tr(
                    "{face} faces away from the tool (it is seen from below in this setup): {operation} cannot "
                    "reach it from this side. Pick a floor that faces up, or machine it in a setup "
                    "from the other side (Setup > Flip Z).",
                    face=sub,
                    operation=core.op_title(kind),
                )
            )


def _resolve_holes(kind, options, fr, chosen):
    found = [dict(h, internal=True) for h in holes_of(fr.setup, fr)]
    if core.op_info(kind).get("bosses"):
        for index, shape in enumerate(fr.shapes):
            for boss in find_holes(shape, bosses=True):
                found.append(dict(boss, model=index, internal=False))
    picked = []
    strangers = 0
    for index, sub, element in chosen:
        match = None
        for hole in found:
            if hole["model"] != index:
                continue
            if sub in hole["faces"]:
                match = hole
                break
            if sub.startswith("Edge"):
                curve = element.Curve
                if (
                    curve.TypeId == "Part::GeomCircle"
                    and abs(curve.Center.x - hole["center"][0]) < 1e-4
                    and abs(curve.Center.y - hole["center"][1]) < 1e-4
                    and abs(2.0 * curve.Radius - hole["diameter"]) < 1e-4
                ):
                    match = hole
                    break
        if match is None:
            strangers += 1
        elif match not in picked:
            (_check_hole_open if match["internal"] else _check_boss_open)(fr, match, sub)
            picked.append(match)
    if options["geometry"].get("same_diameter") and picked:
        sizes = {(round(h["diameter"], 3), h["internal"]) for h in picked}
        for hole in found:
            if (round(hole["diameter"], 3), hole["internal"]) in sizes and hole not in picked:
                try:  # (one that is not reached from this side is left)
                    (_check_hole_open if hole["internal"] else _check_boss_open)(fr, hole, "")
                except CamError:
                    continue
                picked.append(hole)
    out = {
        "parts": [],
        "holes": picked,
        "counts": {"faces": 0, "edges": 0, "holes": len(picked)},
        "warnings": [],
    }
    if strangers:
        out["warnings"].append(
            trn(
                "{n} of the picks is no round hole along the tool axis and is left out.",
                "{n} of the picks are no round hole along the tool axis and are left out.",
                strangers,
            )
        )
    groups = {}
    for hole in picked:
        key = (hole["top"], hole["bottom"])
        if kind == "thread":  # (each size takes a thread of its own)
            key += (round(hole["diameter"], 6), hole["internal"])
        groups.setdefault(key, []).append(hole)
    for (top, bottom, *_size), holes in sorted(groups.items(), reverse=True):
        part = {"top": top, "bottom": bottom, "diameter": min(h["diameter"] for h in holes)}
        if kind == "thread":
            part["internal"] = holes[0]["internal"]
            part["singles"] = [  # (several threads in a hole: hole by hole)
                {
                    "base": [[h["model"], [h["edge"] or h["faces"][0]]]],
                    "center": [h["center"][0], h["center"][1]],
                }
                for h in holes
            ]
        if kind == "drill":
            part["locations"] = [[h["center"][0], h["center"][1]] for h in holes]
            part["base"] = []
        else:
            base = {}
            for hole in holes:
                base.setdefault(hole["model"], []).append(hole["edge"] or hole["faces"][0])
            part["base"] = [[i, subs] for i, subs in sorted(base.items())]
        out["parts"].append(part)
    if picked:
        out["selection"] = min(h["bottom"] for h in picked)
        out["hole_top"] = max(h["top"] for h in picked)
        out["hole_bottom"] = min(h["bottom"] for h in picked)
    else:
        out["selection"] = None
    return out


def chosen_count(resolved):
    """How many picks of an operation are still there (faces, edges, holes)."""
    return sum(int(resolved["counts"].get(k, 0)) for k in ("faces", "edges", "holes"))


def height_refs(fr, resolved):
    return {
        "model_top": fr.model_box[5],
        "model_bottom": fr.model_box[2],
        "stock_top": fr.stock_box[5],
        "stock_bottom": fr.stock_box[2],
        "selection": resolved.get("selection"),
        "hole_top": resolved.get("hole_top"),
        "hole_bottom": resolved.get("hole_bottom"),
    }


def op_heights(op, fr=None, resolved=None):
    """The operation's five heights as Z in its setup's coordinates."""
    setup = setup_of(op)
    fr = fr or frame(setup)
    resolved = resolved or resolve(op, fr)
    return core.resolve_heights(op_data(op)["options"]["heights"], height_refs(fr, resolved))


def plan(op, fr=None):
    """Everything FreeCAD's CAM needs for the operation: {"parts": engine_plan(),
    "heights", "warnings"}. Raises CamError with the reason it cannot be made."""
    setup = setup_of(op)
    fr = fr or frame(setup)
    data = op_data(op)
    kind, options = data["kind"], data["options"]
    ok, why = available(kind)
    if not ok:
        raise CamError(why)
    resolved = resolve(op, fr)
    if resolved.get("lost") and not chosen_count(resolved):
        # (before: "Nothing is selected: click a face" when the person had picked and a design
        # change took the picks away)
        raise CamError(
            tr(
                "What was picked for this operation is gone (the design changed): pick again on "
                "the Geometry tab."
            )
        )
    problems = core.op_problems(kind, options, resolved["counts"])
    if problems:
        raise CamError(tjoin(" ", problems))
    if core.op_info(kind)["needs"] and not resolved["parts"]:
        raise CamError(tjoin(" ", resolved["warnings"]) or tr("Nothing usable is selected."))
    heights = core.resolve_heights(options["heights"], height_refs(fr, resolved))
    tool = options["tool"]
    warnings = list(resolved["warnings"])
    if setup is not None:
        warnings += core.machine_problems(core.feeds(options), setup_options(setup)["machine"])
    if kind in core.EXPERIMENTAL:
        warnings.append(core.EXPERIMENTAL[kind])
    if kind in ("bore", "circular"):
        for part in resolved["parts"]:
            if tool["diameter"] >= part["diameter"] - 1e-6:
                raise CamError(
                    tr(
                        "The tool ({tool} mm) does not fit into the {hole} mm hole: pick a smaller tool.",
                        tool=core.fmt(tool["diameter"]),
                        hole=core.fmt(part["diameter"]),
                    )
                )
    notes = []
    if kind == "thread":
        notes = _check_thread(op, setup_of(op), options, heights, resolved["parts"], warnings)
    if kind == "drill":
        _check_drill_fits(tool, options, heights, resolved["parts"])
    if kind == "contour2d":
        _check_contour_sides(options, heights, resolved["parts"])
    depth = heights["top"] - heights["bottom"]
    stock_top = _stock_top_for(op, setup, fr)
    inside = core.heights_inside(kind, heights, stock_top)
    if inside:  # (first: it breaks a tool)
        warnings.insert(0, core.heights_inside_text(inside, heights, stock_top))
    if kind == "drill":
        start = core.drill_start(heights, fr.stock_box)
        if not inside and start > heights["feed"] + 1e-6:
            warnings.append(
                tr(
                    "The Feed Height ({height} mm) is inside the stock (its top is at {top} mm): each hole "
                    "is drilled from {start} mm, so the drill does not go down into material at rapid "
                    "speed. Face the stock first and lower the Feed Height to drill faster.",
                    height=core.fmt(heights["feed"]),
                    top=core.fmt(fr.stock_box[5]),
                    start=core.fmt(start),
                )
            )
        hs = options["heights"]
        deepest = heights["top"] - heights["bottom"]
        if start > heights["feed"] + 1e-6:
            deepest = fr.stock_box[5] - heights["bottom"]
        for p in resolved["parts"]:  # (each depth group as engine_plan drills it)
            top, bottom = heights["top"], heights["bottom"]
            if p.get("top") is not None and hs["top"]["from"] == "hole_top":
                top = float(p["top"]) + float(hs["top"]["offset"])
            if p.get("bottom") is not None and hs["bottom"]["from"] in ("hole_bottom", "selection"):
                bottom = float(p["bottom"]) + float(hs["bottom"]["offset"])
            if start > heights["feed"] + 1e-6:  # (drilled from over the stock: all of it)
                top = max(top, fr.stock_box[5])
            deepest = max(deepest, top - bottom)
        if options["passes"].get("tip_through"):
            deepest += float(options["passes"].get("break_through") or 0.0)
        if tool["type"] == "spot" and deepest > tool["flute_length"] + 1e-6:
            warnings.append(
                tr(
                    "A spot drill only marks where a hole begins: pick a drill for a hole {depth} mm deep "
                    "(Tool tab), or raise the Bottom Height.",
                    depth=core.fmt(deepest),
                )
            )
        elif deepest > tool["flute_length"] + 1e-6:
            warnings.append(
                tr(
                    "The tap goes {depth} mm deep into material but its flutes are {length} mm long: "
                    "chips cannot get out and its shank rubs the hole. Pick a longer tap.",
                    depth=core.fmt(deepest),
                    length=core.fmt(tool["flute_length"]),
                )
                if tool["type"] == "tap"
                else tr(
                    "The drill goes {depth} mm deep into material but its flutes are {length} mm long: "
                    "chips cannot get out and its shank rubs the hole. Pick a longer drill.",
                    depth=core.fmt(deepest),
                    length=core.fmt(tool["flute_length"]),
                )
            )
    # (Face in steps: nothing stands beside the tool above the step)
    stepped = kind == "face" and options["passes"].get("multiple_depths")
    if stepped:
        depth = min(depth, core.stepdown(options))
    if kind not in ("drill", "chamfer2d", "thread") and depth > tool["flute_length"] + 1e-6:
        warnings.append(
            tr(
                "The cut is {depth} mm deep but the tool's flutes are {length} mm long.",
                depth=core.fmt(depth),
                length=core.fmt(tool["flute_length"]),
            )
        )
    if heights["bottom"] < fr.stock_box[2] - 1e-6 and kind != "drill":
        warnings.append(
            tr(
                "The Bottom Height is {depth} mm below the stock: the tool would cut into what the stock "
                "lies on.",
                depth=core.fmt(fr.stock_box[2] - heights["bottom"]),
            )
        )
    env = {
        "heights": heights,
        "parts": resolved["parts"],
        "stock": fr.stock_box,
        "model": fr.model_box,
    }
    tabs = options["geometry"]["tabs"]
    if kind == "contour2d" and tabs.get("on") and tabs.get("positioning") == "points":
        inverse = fr.placement.inverse()  # (clicked on the model: design -> setup coordinates)
        env["tab_points"] = [list(inverse.multVec(V(*p)))[:2] for p in tabs.get("points") or []]
        _check_tab_points(fr, resolved["parts"], env["tab_points"])
    entries = options["linking"].get("entry_points") or []
    if kind == "contour2d" and entries:
        inverse = fr.placement.inverse()  # (clicked on the model: design -> setup coordinates)
        env["entry_points"] = [list(inverse.multVec(V(*p)))[:2] for p in entries]
        _check_tab_points(fr, resolved["parts"], env["entry_points"], entry=True)
    if options["geometry"]["center"]:
        middle = fr.placement.inverse().multVec(V(*options["geometry"]["center"][0]))
        env["center"] = [middle.x, middle.y]
    return {
        "parts": _beside_curves(core.engine_plan(kind, options, env)),
        "heights": heights,
        "inside": inside,
        "warnings": warnings,
        "notes": notes,
    }


def _stock_top_for(op, setup, fr):
    """The top of the stock when the operation starts: what a Face before it left (one with
    nothing picked: it takes the whole top), else the stock's."""
    top = fr.stock_box[5]
    for before in operations(setup):
        if before == op:
            break
        data = op_data(before)
        if data["kind"] != "face" or getattr(before, "Suppressed", False) or op_picks(before):
            continue
        try:
            top = min(top, op_heights(before, fr)["bottom"])
        except core.CamError:
            pass  # (it makes no toolpath)
    return top


def heights_inside(op):
    """The sentence about heights the tool goes to at rapid speed inside the stock, or ""."""
    try:
        planned = plan(op)
    except core.CamError:
        return ""
    return planned["warnings"][0] if planned["inside"] else ""


def _beside_curves(parts):
    """The parts whose path runs beside a curve get it here (manufacture_side)."""
    for part in parts:
        spec = part.get("own")
        if not spec:
            continue
        levels = manufacture_side.levels(spec["top"], spec["bottom"], spec["down"])
        part["gcode"] = manufacture_side.path(dict(spec, levels=levels))
        if not part["gcode"]:
            raise CamError(
                tr(
                    "The tool does not fit beside a picked curve on this side: use the other side or a "
                    "smaller tool."
                )
            )
    return parts


def _thread_span(options, heights, part):
    """(top, bottom) of the thread in this group of holes."""
    hs = options["heights"]
    top, bottom = heights["top"], heights["bottom"]
    if hs["top"]["from"] == "hole_top":
        top = float(part["top"]) + float(hs["top"]["offset"])
    if hs["bottom"]["from"] in ("hole_bottom", "selection"):
        bottom = float(part["bottom"]) + float(hs["bottom"]["offset"])
    return top, bottom


def _check_thread(op, setup, options, heights, parts, warnings):
    """Thread: refused with why where the thread mill cannot cut it; a warning when nothing
    made the hole (or cleared round the boss) before it. Returns what it cuts, in words."""
    notes = []
    for part in parts:
        found = core.thread_cut(options, part["diameter"], part["internal"])
        core.thread_depths(options, found["depth"])
        top, bottom = _thread_span(options, heights, part)
        said = thread_mill.problems(found, options["tool"], part["diameter"], top - bottom)
        if said:
            raise CamError(tjoin(" ", said))
        starts = thread_mill.starts(options["passes"])
        name = found["label"]
        if starts > 1 and name:
            name = trn("{n} thread side by side, {thread}", "{n} threads side by side, {thread}", starts, thread=name)
        elif starts > 1:
            name = trn("{n} thread side by side, custom", "{n} threads side by side, custom", starts)
        sizes = {
            "thread": name or tr("Custom thread"),
            "pitch": core.fmt(found["pitch"]),
            "depth": core.fmt(found["depth"]),
            "length": core.fmt(top - bottom),
        }
        if found["left"]:
            note = tr(
                "{thread}: pitch {pitch} mm, left hand, {depth} mm deep, {length} mm long.", **sizes
            )
        else:
            note = tr(
                "{thread}: pitch {pitch} mm, right hand, {depth} mm deep, {length} mm long.",
                **sizes,
            )
        if note not in notes:
            notes.append(note)
    order = operations(setup)
    # (stock taken from a solid or the preceding setup may have the hole already)
    raw = setup_options(setup)["stock"]["mode"] not in ("solid", "preceding")
    if raw and op in order and order.index(op) == 0:
        warnings.append(
            tr(
                "A thread mill cuts only the thread: make the hole (Drill, Bore), or clear round "
                "the boss, with an operation before this one."
            )
        )
    return notes


def _check_contour_sides(options, heights, parts):
    """2D Contour: refused with why where FreeCAD would fail without a word a person can use,
    or where the tool would run through the part.
    - An open edge (not a whole loop) FreeCAD follows only from above it: with the Bottom Height
      at the edge it said "Profile.ERROR: Check edge selection and Final Depth requirements".
    - Machine the Other Side on a whole loop of the part puts the tool on the part's side of
      it (Fission 180 finds the waste side from the solid): before, a 20 mm deep cut all round
      the part's outline, or round a hole's wall."""
    hs = options["heights"]
    for part in parts:
        if part.get("closed") or part.get("curve"):  # (a sketch's open curve: manufacture_side)
            continue
        bottom = heights["bottom"]
        if part.get("bottom") is not None and hs["bottom"]["from"] == "selection":
            bottom = float(part["bottom"]) + float(hs["bottom"]["offset"])
        if part.get("bottom") is not None and bottom > float(part["bottom"]) - 0.01:
            raise CamError(
                tr(
                    "The picked edges are not a whole loop, and FreeCAD's 2D Contour follows an "
                    "open edge only down from it: set the Bottom Height lower than the edge (Heights "
                    "tab: Selected contour(s) with an offset of, say, -2 mm), or pick the whole loop "
                    "(one click on an edge takes its loop)."
                )
            )
    if options["geometry"].get("flip_side") and any(
        p.get("closed") and not p.get("curves") for p in parts  # (a sketch's: either side is fine)
    ):
        raise CamError(
            tr(
                "Machine the Other Side puts the tool on the part's side of the picked loop: it would "
                "cut into the part. Fission 180 already keeps the tool on the waste side (outside an "
                "outline, inside a hole or pocket): untick Machine the Other Side."
            )
        )


def _check_drill_fits(tool, options, heights, parts):
    """A drill wider than a hole makes the hole wider: refused with why. A spot drill
    wider than the hole only chamfers the hole's mouth while its point is in it; deeper, its
    full width cuts the hole wider (before: a 10 mm spot drill sent to the bottom of a 6 mm
    hole made it 10 mm wide all the way down)."""
    import math

    hs = options["heights"]
    d = float(tool["diameter"])
    if tool["type"] == "tap":
        return  # (a tap is wider than its hole by design: it cuts the thread into the wall)
    for part in parts:
        hole = float(part.get("diameter") or 0.0)
        if hole <= 0.0 or d <= hole + 1e-3:
            continue
        if tool["type"] != "spot":
            raise CamError(
                tr(
                    "The drill ({drill} mm) is wider than the {hole} mm hole: it would make the hole {drill} mm "
                    "wide. Pick a drill of {hole} mm or less.",
                    drill=core.fmt(d),
                    hole=core.fmt(hole),
                )
            )
        top, bottom = heights["top"], heights["bottom"]
        if part.get("top") is not None and hs["top"]["from"] == "hole_top":
            top = float(part["top"]) + float(hs["top"]["offset"])
        if part.get("bottom") is not None and hs["bottom"]["from"] in ("hole_bottom", "selection"):
            bottom = float(part["bottom"]) + float(hs["bottom"]["offset"])
        half = math.radians(max(1.0, min(179.0, float(tool.get("tip_angle") or 90.0))) / 2.0)
        point = (d / 2.0) / math.tan(half)  # (the length of its point)
        if top - bottom > point + 1e-3:
            raise CamError(
                tr(
                    "The spot drill ({drill} mm) is wider than the {hole} mm hole and goes {depth} mm into it: "
                    "past its {point} mm point it cuts the hole {drill} mm wide. A spot drill only marks "
                    "where the hole starts: set the Bottom Height from the Hole top, about {down} mm "
                    "down (Heights tab), or pick a narrower spot drill.",
                    drill=core.fmt(d),
                    hole=core.fmt(hole),
                    depth=core.fmt(top - bottom),
                    point=core.fmt(point),
                    down=core.fmt(min(point, (hole / 2.0) / math.tan(half) + 0.5), 1),
                )
            )


BORE_TOUCH = 0.01  # mm: a part this close to a tube stock's bore touches it


def _reach_from_axis(shapes, model_box, axis, mid, guess):
    """How far `shapes` reach from the line along `axis` (0 / 1 / 2) through `mid`, from
    their exact surfaces (a sphere's or a slanted cylinder's widest point lies on no edge):
    a round face well outside them, round that line, less the shapes' distance to it. 0 when
    that cannot be measured (the caller keeps what its points gave)."""
    import Part

    try:
        big = 2.0 * guess + 10.0
        direction = App.Vector(*[1.0 if i == axis else 0.0 for i in range(3)])
        lo = model_box[axis] - big
        length = model_box[axis + 3] - model_box[axis] + 2.0 * big
        base = App.Vector(*[lo if i == axis else mid[i] for i in range(3)])
        solid = Part.makeCylinder(big, length, base, direction)
        face = [f for f in solid.Faces if "Cylinder" in type(f.Surface).__name__][0]
        reach = 0.0
        for shape in shapes:
            reach = max(reach, big - shape.distToShape(face)[0])
        return reach
    except Exception as exc:
        warn(
            "round stock: the model's reach from the axis was measured from its edges only (%s)"
            % exc
        )
        return 0.0


def _check_tab_points(fr, parts, points, reach=1.0, entry=False):
    """Tabs "At points" (and Entry positions): every point must lie on a picked contour,
    seen from above (within `reach` mm), or CamError naming the one that does not and how
    far off it is."""
    import Part

    outline = []
    for part in parts:
        for area in part.get("areas") or []:
            outline += area.Edges
        for index, names in part.get("base") or []:
            shape = fr.shapes[int(index)]
            for name in names:
                try:
                    element = shape.getElement(name)
                    outline += element.OuterWire.Edges if name.startswith("Face") else [element]
                except Exception:
                    continue
    if not outline:
        return
    for number, (x, y) in enumerate(points, 1):
        away = min(  # (a contour lies at one height: the point is brought to it)
            edge.distToShape(Part.Vertex(V(x, y, edge.BoundBox.ZMin)))[0] for edge in outline
        )
        if away > reach:
            raise CamError(
                tr(
                    "Entry position {number} is not on the picked contour (it is {distance} mm away): "
                    "click on the contour's edge, or take the positions away with the X of Entry "
                    "Positions.",
                    number=number,
                    distance=core.fmt(away, 1),
                )
                if entry
                else tr(
                    "Tab position {number} is not on the picked contour (it is {distance} mm away): "
                    "click on the contour's edge, or take the positions away with the X of Tab "
                    "Positions.",
                    number=number,
                    distance=core.fmt(away, 1),
                )
            )


# -- fingerprints: is a toolpath still good? ---------------------------------------------------
_SIGS = {}


def _centre(shape):
    """The centre of mass of a shape (a body's shape is often a compound, which has none of
    its own)."""
    try:
        return shape.CenterOfMass
    except Exception:
        pass
    total = 0.0
    centre = V(0, 0, 0)
    for solid in shape.Solids:
        volume = solid.Volume
        centre = centre + solid.CenterOfMass * volume
        total += volume
    if total > 0:
        return centre * (1.0 / total)
    return shape.BoundBox.Center


def _shape_sig(shape, look=shape_box.plain, obj=None):
    try:
        com = _centre(shape)
        bb = look(shape, obj)  # (never shape.BoundBox: that changes with how the body is drawn)
        return [
            round(shape.Volume, 3),
            round(shape.Area, 3),
            round(com.x, 4),
            round(com.y, 4),
            round(com.z, 4),
            round(bb.XMin, 4),
            round(bb.YMin, 4),
            round(bb.ZMin, 4),
            round(bb.XMax, 4),
            round(bb.YMax, 4),
            round(bb.ZMax, 4),
            len(shape.Faces),
        ]
    except Exception as exc:
        return ["?", str(exc), time.time()]  # (never "unchanged" by mistake)


_BODY_SIGS = {}  # (design, body) -> (its placed shape, its _shape_sig)


def _body_sig(body, look):
    """_shape_sig of a body in design coordinates, kept while it and its place are the same (a
    change of anything in the design asks for that of every body again)."""
    if look is not shape_box.plain:  # (the others look at how the body is drawn as well)
        return _shape_sig(bodies.global_shape(body, copy=False), look, body)
    placed = bodies.placed_shape(body)
    key = (body.Document.Name, body.Name)
    kept = _BODY_SIGS.get(key)
    if kept is not None and kept[0].isSame(placed):
        return list(kept[1])
    sig = _shape_sig(bodies.global_shape(body, copy=False), look, body)
    if sig[0] != "?":
        there = App.listDocuments()
        for gone in [k for k in _BODY_SIGS if k[0] not in there]:
            _BODY_SIGS.pop(gone)
        _BODY_SIGS[key] = (placed, list(sig))
    return sig


def setup_signature(setup, look=shape_box.plain):
    """What every toolpath of the setup depends on: the bodies' shapes and places, the
    setup's options and picks. look: how the boxes are measured (shape_box.LOOKS, for what an
    older version kept)."""
    from . import doc_epoch

    key = (setup.Document.Name, setup.Name, look.__name__)
    epoch = doc_epoch.value() if doc_epoch.installed() else None
    found = _SIGS.get(key)
    if found is not None and epoch is not None and found[0] == epoch:
        return found[1]
    data = {"options": bodies.load_meta(setup, SETUP_PROP), "models": [], "picks": []}
    data["options"].pop("post", None)  # (the program's name does not change a toolpath)
    data["options"].pop("machine", None)  # (nor what the machine can do)
    try:
        for body in models(setup):
            data["models"].append([body.Name] + _body_sig(body, look))
        solid = getattr(setup, "CamStockSolid", None)
        if solid is not None and bodies.alive(solid):
            data["stock"] = _shape_sig(bodies.global_shape(solid, copy=False), look, solid)
        if data["options"].get("stock", {}).get("mode") == "preceding":
            before = preceding(setup)  # (its stock is this setup's: a change there counts,
            # and so does every toolpath of it: they take the material away)
            data["stock"] = (
                [round(c, 5) for c in _box_of([_frame_of(before).stock_shape()])]
                + [rest_key(before, look)]
                if before is not None
                else "none"
            )
        for name in ("CamZ", "CamX", "CamPoint"):
            for obj, sub in picks(getattr(setup, name)):
                try:
                    value = (
                        _pick_point(obj, sub) if name == "CamPoint" else V(*_direction(obj, sub))
                    )
                    data["picks"].append(
                        [name, round(value.x, 5), round(value.y, 5), round(value.z, 5)]
                    )
                except Exception:
                    data["picks"].append([name, "lost"])
    except Exception as exc:
        data["error"] = str(exc)
    sig = core.digest(data)
    if epoch is not None:
        _SIGS[key] = (doc_epoch.value(), sig)
    return sig


_CURVES = {}  # (design, sketch or text) -> (design epoch, its signature)


def _curves_signature(obj):
    from . import doc_epoch

    key = (obj.Document.Name, obj.Name)
    epoch = doc_epoch.value() if doc_epoch.installed() else None
    found = _CURVES.get(key)
    if found is not None and epoch is not None and found[0] == epoch:
        return found[1]
    sig = manufacture_curves.signature(obj)
    if epoch is not None:
        _CURVES[key] = (epoch, sig)
    return sig


_MARKS = {}  # (design, setup) -> (design epoch, its shape_mark)


def shape_mark(setup):
    """Where the corners of the setup's bodies and stock are, in a few letters. setup_signature did not see a
    change that is the same on both sides of the middle: two holes moved apart, a bolt circle turned, and the
    toolpath went on drilling the old places (2026-12-24)."""
    from . import doc_epoch

    if setup is None:
        return "none"
    key = (setup.Document.Name, setup.Name)
    epoch = doc_epoch.value() if doc_epoch.installed() else None
    found = _MARKS.get(key)
    if found is not None and epoch is not None and found[0] == epoch:
        return found[1]
    said = []
    try:
        solid = getattr(setup, "CamStockSolid", None)
        for body in list(models(setup)) + (
            [solid] if solid is not None and bodies.alive(solid) else []
        ):
            said.append([body.Name] + shape_print.marks(bodies.global_shape(body, copy=False)))
        if bodies.load_meta(setup, SETUP_PROP).get("stock", {}).get("mode") == "preceding":
            before = preceding(setup)
            said.append(shape_mark(before) if before is not None else "none")
    except Exception as exc:
        said.append("error: %s" % exc)  # no-tr (only for the digest)
    mark = core.digest(said)
    if epoch is not None:
        _MARKS[key] = (doc_epoch.value(), mark)
    return mark


def fingerprint(op, setup=None):
    """What an operation's toolpath depends on: "<all of it but the marks>.<the marks>.p" (is_fresh compares: a
    toolpath an older version saved has no marks, or no "p", shape_box.NOW)."""
    setup = setup or setup_of(op)
    return shape_print.joined(
        shape_print.joined(_fingerprint(op, setup), shape_mark(setup)), shape_box.NOW
    )


def is_fresh(op, setup, kept):
    """Is `kept`, the fingerprint saved with a toolpath, today's, or what an older version wrote for the same?"""
    now = fingerprint(op, setup)
    if shape_print.same(kept, now):
        return True
    if setup is None:
        return False
    older = lambda look: shape_print.same(  # noqa: E731
        kept, shape_print.joined(_fingerprint(op, setup, look), shape_mark(setup))
    )
    return shape_box.was_right((op.Document.Name, op.Name), kept, now, older)


def catch_up(doc):
    """A design was opened: toolpaths of an older version that are up to date now are kept with today's fingerprint."""
    right = (
        []
    )  # (all of them first: a setup that starts from what the one before leaves counts its fingerprints)
    for setup in setups(doc):
        for op in operations(setup):
            kept = result(op).get("fingerprint")
            if kept and not kept.endswith(shape_box.NOW) and is_fresh(op, setup, kept):
                right.append((op, setup))
    for op, setup in right:
        bodies.save_meta(op, RESULT_PROP, dict(result(op), fingerprint=fingerprint(op, setup)))
        _SIGS.clear()  # (what the setups after it start from)


def _fingerprint(op, setup, look=shape_box.plain):
    data = bodies.load_meta(op, OP_PROP)
    try:  # (the presets its tool has beside the one in use change no toolpath)
        tool = data["options"]["tool"]
        if "presets" in tool:
            tool = {k: v for k, v in tool.items() if k != "presets"}
            data = dict(data, options=dict(data["options"], tool=tool))
    except (KeyError, TypeError, AttributeError):
        pass
    refs = []
    for o, s in op_picks(op):
        refs.append([o.Name, s])
        if manufacture_curves.is_curves(o):  # (the sketch as it is drawn now)
            refs[-1].append(_curves_signature(o))
    parts = [
        setup_signature(setup, look) if setup is not None else "",
        data,
        refs,
        "engine-%d" % ENGINE_VERSION,
    ]
    kind = data.get("kind") if isinstance(data, dict) else None
    if kind in KIND_VERSIONS:
        parts.append("%s-%d" % (kind, KIND_VERSIONS[kind]))
    if kind in core.RAMP_KINDS:
        # (Fission 180's own ramps, 2026-12-22: only the toolpaths that have one are made again)
        options = core.op_options(kind, data.get("options"))
        if options["linking"].get("ramp") != "plunge" and not core.own_leads(kind, options):
            parts.append("ramp-2")
        if kind in core.HELIX_KINDS and options["linking"].get("keep_down"):
            parts.append("links-2")  # (across at the cutting depth at a feed, no rapid move)
    if setup is not None and _from_operations(kind, data.get("options")):
        # (Rest Machining from the operations before: when one of them changes, this one does)
        parts.append(_before_key(op, setup))
    return core.digest(parts)


def _from_operations(kind, options):
    """Does the operation cut only what the operations before it really left?"""
    geometry = (options or {}).get("geometry") or {}
    return bool(
        kind in core.REST_KINDS
        and kind not in ("pocket2d", "adaptive2d")
        and geometry.get("rest")
        and geometry.get("rest_source") == "operations"
    )


def _before(op, setup):
    """The operations that cut before this one in its setup."""
    found = []
    for other in operations(setup):
        if other is op:
            break
        if state(other, setup) != "suppressed":
            found.append(other)
    return found


def _before_key(op, setup):
    return [
        [
            o.Name,
            shape_print.without(result(o).get("fingerprint")),
            result(o).get("generated"),
            state(o, setup),
        ]
        for o in _before(op, setup)
    ]


ENGINE_VERSION = 2
# Operations whose engine changed on its own: their saved toolpaths need regenerating, the
# others' do not (a new ENGINE_VERSION would make every toolpath stale). contour3d 2:
# 0.1.0-beta.4.0.3, the scan round the part, a finer grid and every depth (manufacture_core
# waterline_margin / waterline_sample; before: none on a tight stock, the whole wall at once).
# contour2d 2: the patch after 0.1.0-beta.4.5.0, Fission 180's own leads (with tabs too; G41 / G42).
# bore / circular 2: no rapid move below the Feed Height (FreeCAD's Helix rapids down to the
# hole's top and across: into the stock above it).
# chamfer2d 2: the chamfer mill's whole angle given to FreeCAD (it was driven as a 45 degree
# mill: too deep). drill 2: the cycle starts over the stock when the Feed Height is inside it.
# parallel 3: its heights found every d / 12 (d / 6 cut a dish's rim; manufacture_core
# parallel_sample). slot 2: each pick its own slot (FreeCAD's Slot read the first two only).
# contour2d 3, pocket2d 2, adaptive2d 2: floors open on a side and pockets picked at their rim
# (manufacture_regions). bore / circular 3: Stock to Leave leaves stock (it cut into the wall).
# parallel 4, contour3d 3: down into the stock at the Plunge Feedrate (it was the cutting feed);
# parallel goes on to the next row without going up, contour3d's Climb is climb milling (it was
# conventional round a boss: FreeCAD's rounds turn alike whichever side the material is on).
# face 3: the cutter goes down beside the stock (it went straight down into the stock's edge).
KIND_VERSIONS = {
    "chamfer2d": 2,
    "drill": 2,
    "parallel": 4,
    "slot": 2,
    "contour3d": 3,
    "contour2d": 3,
    "bore": 3,
    "circular": 3,
    "face": 3,
    "pocket2d": 2,
    "adaptive2d": 2,
}


def result(op):
    return bodies.load_meta(op, RESULT_PROP)


def toolpath(op):
    """The operation's toolpath as G-code (FreeCAD's units: mm, mm/s), "" without one."""
    return getattr(op, PATH_PROP, "") or ""


def program(op):
    """What Post Process sends the machine for the operation: its toolpath, or (2D Contour
    with compensation in the control) the program with G41 / G42 made beside it."""
    return getattr(op, PROGRAM_PROP, "") or toolpath(op)


def machine_comp(op):
    """Does the operation's program ask the machine for cutter compensation (G41 / G42)?"""
    return bool(getattr(op, PROGRAM_PROP, ""))


def state(op, setup=None):
    """ "suppressed" | "empty" | "stale" | "error" | "valid" (manufacture_core.STATE_TEXT)."""
    setup = setup or setup_of(op)
    if getattr(op, "Suppressed", False) or (
        setup is not None and getattr(setup, "Suppressed", False)
    ):
        return "suppressed"
    res = result(op)
    if not res:
        return "empty"
    if not is_fresh(op, setup, res.get("fingerprint")):
        return "stale"
    if res.get("error"):
        return "error"
    return "valid" if toolpath(op) else "empty"


def segments(op):
    """The operation's moves (manufacture_core.moves, feeds in mm/min), setup coordinates."""
    text = toolpath(op)
    if not text:
        return []
    key = (op.Document.Name, op.Name)
    # (the text itself: when it was generated is known to the second only, and a Face cut 1 mm
    # deep has a text as long as one cut 2 mm deep: generated again within the second, the old
    # moves were simulated and left 11 mm of stock for 10)
    stamp = (len(text), hash(text))
    found = _SEGMENTS.get(key)
    if found is not None and found[0] == stamp:
        return found[1]
    made = core.moves(core.iter_gcode(text), feed_scale=60.0)  # (parsed as it is read)
    if op_data(op)["kind"] in ("parallel",) + core.SURFACE_KINDS:
        for move in made:  # (up and down over the part is its cut, not a lead-in or a ramp)
            if move["kind"] == "lead":
                move["kind"] = "cut"
    if len(_SEGMENTS) > 64:
        _SEGMENTS.clear()
    _SEGMENTS[key] = (stamp, made)
    return made


_SEGMENTS = (
    {}
)  # (design, operation) -> (its toolpath text's stamp, its moves): read once per toolpath


def _engine_tool(options):
    tool = options["tool"]
    f = core.feeds(options)
    return {
        "fctb": core.to_fctb(tool),
        "number": tool["number"],
        "spindle": f["spindle_speed"],
        # (a left-hand tap turns the spindle backwards: M4, FreeCAD's G74)
        "spindle_dir": (
            "Reverse" if tool["type"] == "tap" and tool.get("hand") == "left" else "Forward"
        ),
        "hfeed": f["cutting_feed"],
        "vfeed": f["plunge_feed"],
        "rapid": RAPID_RATE,
    }


# -- generating --------------------------------------------------------------------------------
_APP_CMD = "libfission180_cmd.so"  # (the Quest app's; its name: only lib*.so files are installed)
_app_cmd_stopped = []  # (why the app's own program could not start: from then on the engine runs here)


def _app_libraries():
    """The app's library folder on the Quest, None on a PC."""
    return os.environ.get("F180_NATIVE_LIBS") or None


def _freecad_cmd():
    """The command-line FreeCAD next to this one (the engine runs in it), or None."""
    if _app_libraries():
        own = os.path.join(_app_libraries(), _APP_CMD)
        return own if os.path.isfile(own) and not _app_cmd_stopped else None
    home = App.getHomePath()
    names = ("Fission180Cmd", "fission180cmd", "FreeCADCmd", "freecadcmd")
    for folder in ("bin", "", os.path.join("..", "MacOS")):
        for name in names:
            candidate = os.path.join(home, folder, name + (".exe" if os.name == "nt" else ""))
            if os.path.isfile(candidate):
                return candidate
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


def _engine_file():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "manufacture_engine.py")


class Run:
    """One run of FreeCAD's CAM for operations of one setup (and / or a post-processed
    program). start() writes the job; with a window the engine runs in a command-line FreeCAD
    of its own and poll() (from a timer) picks its results up; without a window it runs at
    once. state: "running" | "done" | "failed" | "cancelled"; `errors`: {operation name:
    sentence}; cancel() stops it and leaves every toolpath as it was."""

    def __init__(self, setup, ops, post=None, background=None):
        self.setup = setup
        self.doc = setup.Document
        self.ops = [o for o in ops if bodies.alive(o)]
        self.post_spec = post
        self.posted = None
        self.state = "running"
        self.message = tr("Preparing")
        self.errors = {}
        self.started = time.time()
        self.folder = tempfile.mkdtemp(prefix="fission180_cam_")
        self.background = App.GuiUp if background is None else bool(background)
        self._process = None
        self._log = None
        self._planned = {}
        self._keys = {}

    # -- the job folder ------------------------------------------------------------------
    def _write(self):
        fr = self._frame = Frame(self.setup)
        job = {"version": 1, "models": [], "tools": {}, "operations": [], "post": None}
        job["drop_cutter"] = manufacture_ocl.__file__  # (for a FreeCAD without OpenCAMLib)
        for index, shape in enumerate(fr.shapes):
            name = "model_%d.brep" % index
            shape.exportBrep(os.path.join(self.folder, name))
            job["models"].append(name)
        job["stock"] = {"box": fr.stock_box}
        if fr.stock_solid is not None:
            fr.stock_solid.exportBrep(os.path.join(self.folder, "stock.brep"))
            job["stock"]["file"] = "stock.brep"
        files = []
        for op in self.ops:
            data = op_data(op)
            self._keys[op.Name] = fingerprint(op, self.setup)
            try:
                planned = plan(op, fr)
            except CamError as exc:
                self.errors[op.Name] = str(exc)
                continue
            key = "t%d" % len(job["tools"])
            job["tools"][key] = _engine_tool(data["options"])
            self._planned[op.Name] = planned
            for part in planned["parts"]:  # (areas and curves made for the toolpath: files)
                if part.get("vcarve"):
                    part["vcarve"]["code"] = manufacture_vcarve.__file__
                if part.get("surface"):
                    part["surface"]["code"] = manufacture_surface.__file__
                names = []
                for shape in part.get("areas") or []:
                    if shape not in files:
                        files.append(shape)
                        shape.exportBrep(os.path.join(self.folder, "area_%d.brep" % len(files)))
                    names.append("area_%d.brep" % (files.index(shape) + 1))
                part["areas"] = names
            job["operations"].append({"id": op.Name, "tool": key, "parts": planned["parts"]})
        if self.post_spec is not None:
            items = []
            for op in self.post_spec["ops"]:
                data = op_data(op)
                key = "p%d" % len(job["tools"])
                job["tools"][key] = _engine_tool(data["options"])
                text = program(op)
                if self.post_spec["post"] == "linuxcnc" and core.has_tapping(text):
                    # (LinuxCNC has no G84: its rigid tapping, G33.1, with the tap's pitch)
                    text = core.tap_to_g331(text, data["options"]["tool"]["pitch"])
                if self.post_spec["post"] == "fanuc" and core.has_tapping(text):
                    # (FreeCAD's Fanuc post multiplies a G84's F by the spindle speed)
                    text = core.tap_pitch_feeds(text, data["options"]["tool"]["pitch"])
                if self.post_spec["post"] in core.EXPAND_CYCLES_POSTS:
                    # (a controller without G73 / G85: the cycles as plain moves)
                    text = core.expand_cycles(text)
                text = manufacture_post.short_arcs(manufacture_post.start_high(text))
                # (before it: another setup's work offset, a stop, the coolant; after it: off)
                before = (self.post_spec.get("prefix") or {}).get(op.Name) or []
                after = (self.post_spec.get("suffix") or {}).get(op.Name) or []
                text = "\n".join(before + [text.strip("\n")] + after)
                items.append({"label": op.Label, "tool": key, "gcode": text})
            job["post"] = {
                "post": self.post_spec["post"],
                "args": self.post_spec.get("args") or "--no-show-editor",
                "fixture": self.post_spec.get("fixture") or "G54",
                "operations": items,
            }
        with open(os.path.join(self.folder, "job.json"), "w", encoding="utf-8") as handle:
            json.dump(job, handle)
        return job

    def start(self):
        try:
            job = self._write()
        except CamError as exc:
            self._fail(str(exc))
            return self
        except Exception as exc:
            warn("manufacture: preparing the job failed: %s" % exc)
            self._fail(tr("The setup could not be prepared: {error}", error=exc))
            return self
        if not job["operations"] and not job["post"]:
            self._finish({"ok": True, "operations": {}})
            return self
        self.message = tr("Generating")
        command = _freecad_cmd() if self.background else None
        if not self.background or (command is None and _app_libraries()):
            return self._run_here()
        if command is None:
            self._fail(
                tr(
                    "Fission 180 could not find its command-line program (FreeCADCmd), which makes the "
                    "toolpaths. Reinstall Fission 180."
                )
            )
            return self
        env = dict(os.environ)
        env["FISSION180_CAM_JOB"] = self.folder
        if _app_libraries():
            env["LD_LIBRARY_PATH"] = _app_libraries()
        try:
            self._log = open(os.path.join(self.folder, "engine.log"), "w")
            self._process = subprocess.Popen(
                [command, _engine_file()],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=self._log,
                stderr=subprocess.STDOUT,
                cwd=self.folder,
                **os_files.no_window(),
            )
        except Exception as exc:
            if _app_libraries():
                return self._app_cmd_failed(exc)
            self._fail(tr("The toolpath engine could not start: {error}", error=exc))
        return self

    def _run_here(self):
        """The engine in this program: Fission waits for it."""
        from . import manufacture_engine

        self._finish(manufacture_engine.run(self.folder))
        return self

    def _app_cmd_failed(self, why):
        """The Quest's own program did not start: this toolpath and the next ones are made here."""
        _app_cmd_stopped.append(str(why))
        warn("manufacture: the app's own program did not start, toolpaths are made in Fission 180 itself: %s" % why)
        return self._run_here()

    def progress(self):
        """(operations done, of how many) while it runs."""
        try:
            with open(os.path.join(self.folder, "progress.txt")) as handle:
                done, total = handle.read().split()
            return int(done), int(total)
        except Exception:
            return 0, len(self._planned)

    def poll(self):
        """Look whether the engine is done; returns the state."""
        if self.state != "running" or self._process is None:
            return self.state
        code = self._process.poll()
        if code is None:
            if time.time() - self.started > ENGINE_TIMEOUT_S:
                self.cancel()
                self._fail(
                    tr(
                        "The toolpath engine did not finish in {minutes} minutes and was stopped.",
                        minutes=int(ENGINE_TIMEOUT_S / 60),
                    )
                )
            return self.state
        self._process = None
        path = os.path.join(self.folder, "result.json")
        if not os.path.isfile(path):
            tail = ""
            try:
                self._log.close()
                with open(os.path.join(self.folder, "engine.log"), errors="replace") as handle:
                    tail = handle.read()[-600:].strip()
            except Exception:
                pass
            if _app_libraries() and not os.path.isfile(os.path.join(self.folder, "progress.txt")):
                self._app_cmd_failed("code %s: %s" % (code, tail))  # (it never got to the first operation)  # no-tr
                return self.state
            log("manufacture engine ended without a result (code %s): %s" % (code, tail))
            self._fail(
                tr(
                    "FreeCAD's toolpath engine stopped without a result (it may have crashed on this "
                    "shape)."
                )
            )
            return self.state
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except Exception as exc:
            self._fail(tr("The engine's result could not be read: {error}", error=exc))
            return self.state
        self._finish(data)
        return self.state

    def wait(self, timeout=ENGINE_TIMEOUT_S):
        """Block until it ends (scripts, tests, the AI tools)."""
        end = time.time() + timeout
        while self.state == "running" and time.time() < end:
            if self._process is not None:
                try:
                    self._process.wait(timeout=0.2)
                except Exception:
                    pass
            self.poll()
        return self.state

    def cancel(self):
        if self._process is not None:
            try:
                self._process.kill()
                self._process.wait(timeout=5)
            except Exception:
                pass
            self._process = None
        if self.state == "running":
            self.state = "cancelled"
            self.message = tr("Cancelled")
            self._cleanup()

    def _fail(self, text):
        self.state = "failed"
        self.message = text
        self._cleanup()

    def _cleanup(self):
        try:
            if self._log is not None:
                self._log.close()
        except Exception:
            pass
        shutil.rmtree(self.folder, ignore_errors=True)

    def _finish(self, data):
        try:
            if not data.get("ok"):
                log("manufacture engine: %s %s" % (data.get("error"), data.get("trace", "")))
                self._fail(
                    tr(
                        "FreeCAD's toolpath engine failed: {reason}",
                        reason=known_text(data.get("error")) or tr("no reason given"),
                    )
                )
                return
            if data.get("info"):
                _INFO.update(data["info"])
            _close_step(self.doc)
            for op in self.ops:
                if not bodies.alive(op):
                    continue
                name = op.Name
                if name in self.errors:
                    _store(op, self._keys.get(name), "", self.errors[name], [], None)
                    continue
                found = (data.get("operations") or {}).get(name)
                if found is None:
                    continue
                planned = self._planned[name]
                data_now = op_data(op)
                if _from_operations(data_now["kind"], data_now["options"]):
                    # (the operations before it may have been made in this same run)
                    self._keys[name] = fingerprint(op, self.setup)
                if found.get("error"):
                    text = _engine_sentence(found)
                    if data_now["options"]["geometry"].get(
                        "boundary"
                    ) != "none" and "no toolpath" in (found.get("error") or ""):
                        text = tr(
                            "No room for this tool inside the Machining Boundary: make the boundary "
                            "bigger (Additional Offset), let the tool stand outside it, or take a "
                            "smaller tool."
                        )
                    self.errors[name] = text
                    # (one line: the row turns red with this as its tip; FreeCAD's own
                    # trace stays in the engine's log)
                    log("manufacture: %s has no toolpath: %s" % (op.Label, found.get("error")))
                    _store(op, self._keys[name], "", text, planned["warnings"], None)
                    continue
                try:
                    made, program, more = _with_feeds(
                        found,
                        planned["parts"],
                        lambda text, spec, op=op: _limited(op, self.setup, self._frame, text, spec),
                    )
                except (manufacture_leads.LeadError, CamError) as exc:
                    text = str(exc)
                    if isinstance(exc, manufacture_leads.LeadError):
                        text = (
                            tr("The toolpath could not be made: {reason}", reason=text.rstrip("."))
                            + "."
                        )
                    self.errors[name] = text
                    log("manufacture: %s has no toolpath: %s" % (op.Label, exc))
                    _store(op, self._keys[name], "", text, planned["warnings"], None)
                    continue
                gcode = core.with_clearance(
                    made,
                    planned["heights"]["clearance"],
                    planned["heights"]["retract"],
                )
                if program is not None:
                    program = core.with_clearance(
                        program,
                        planned["heights"]["clearance"],
                        planned["heights"]["retract"],
                    )
                stats = core.path_stats(
                    core.moves(core.iter_gcode(gcode), feed_scale=60.0), RAPID_RATE
                )
                stats["heights"] = planned["heights"]
                _store(
                    op,
                    self._keys[name],
                    gcode,
                    None,
                    list(planned["warnings"])
                    + [ENGINE_NOTES[n] for n in found.get("notes") or [] if n in ENGINE_NOTES]
                    + more,
                    stats,
                    program,
                )
            if data.get("post") is not None:
                self.posted = data["post"]
            _forget(self.doc)
            self.state = "done"
            self.message = tr("Done")
        finally:
            if self.state != "running":
                self._cleanup()


def _ramped(text, spec):
    return manufacture_pocket.ramped(text, dict(spec, feed=float(spec["feed"]) / 60.0))


def _limited(op, setup, fr, text, spec):
    """A finished 3D toolpath cut down to its Machining Boundary and to what Rest Machining
    leaves of it (manufacture_limits)."""
    options = op_data(op)["options"]
    tool = options["tool"]
    d = float(tool["diameter"])
    spec = dict(spec, diameter=d)
    for key in ("plunge", "ramp_feed"):
        spec[key] = float(spec[key]) / 60.0  # (mm/s, as the path)
    boundary = rest = surface = None
    if spec["loops"] or spec["under"] is not None:
        boundary = manufacture_limits.Boundary(spec["loops"], spec["off"], spec["under"])
    wanted = spec["rest"]
    if wanted or spec["hop"] or spec["climb"] is not None:
        before = None
        if wanted and wanted["source"] == "tool":
            before = manufacture_limits.round_tool(wanted["diameter"], wanted["corner"])
        tools = [tool] + ([before] if before else [])
        if wanted and wanted["floors"]:
            field = manufacture_limits.Field.of_floor(
                [loop for floor in wanted["floors"] for loop in floor],
                float(wanted["bottom"]),
                max(spec["top"], float(wanted["bottom"]) + 1.0),
                tools,
                max(float(t["diameter"]) for t in tools),
            )
        else:
            points, triangles = [], []
            for shape in fr.shapes:
                some, faces = shape.tessellate(max(0.01, d / 200.0))
                triangles += [tuple(i + len(points) for i in face) for face in faces]
                points += [(p.x, p.y, p.z) for p in some]
            field = manufacture_limits.Field.of_part(points, triangles, tools, d)
        if spec["hop"]:
            surface = (field, field.tips(tool, 1.0))
        if spec["climb"] is not None:
            text = manufacture_limits.sided(text, field, tool, spec["climb"])
    if wanted:
        stands, ignore = None, 0.0
        if before is not None:
            left = field.left_by(before)
        else:
            chosen = _before(op, setup)
            if not chosen:
                raise CamError(
                    tr(
                        "Rest Machining From Operations Before: there is no operation before this one. "
                        "Pick From Tool (Geometry tab), or move it down in the browser."
                    )
                )
            play = playback(setup, chosen, REST_CELLS)
            play.finish()
            left = field.taken_from(play.stock)
            stands = field.taken_from(play.stock, True)
            ignore = wanted["ignore"]
        rest = manufacture_limits.Rest(
            field, field.within(left, fr.stock_box), tool, ignore, stands
        )
    text, was, cut = manufacture_limits.kept(text, spec, boundary, rest, surface)
    if not text:
        raise CamError(
            tr("Nothing is left there that this tool could take: there is no rest to machine.")
            if rest is not None and not (boundary is not None and rest.any)
            else (
                tr(
                    "No cut of this operation lies inside its Machining Boundary: make it bigger, or "
                    "look at the Bottom Height."
                )
                if spec["loops"]
                else tr("Nothing of the part lies below the Top Height: raise it (Heights tab).")
            )
        )
    if cut < was - 0.5:
        log("%s: %.0f of %.0f mm of cuts kept" % (op.Label, cut, was))
    return text


REST_CELLS = 150000  # how fine the operations before are played for Rest Machining


def _with_feeds(found, planned_parts, limited=None):
    """An operation's toolpath as the engine made it, with the Lead-In and Ramp Feedrates
    written onto their moves (manufacture_core.with_feeds; FreeCAD's units: mm/s), and 2D
    Contour's own leads (manufacture_leads). Returns (toolpath, program for the machine or
    None, warnings); raises manufacture_leads.LeadError."""
    parts = found.get("parts")
    if not parts:
        return found["gcode"], None, []
    chunks = []
    programs = []
    warnings = []
    for item in parts:
        planned = planned_parts[item["index"]] if item["index"] < len(planned_parts) else {}
        lead = None
        for spec in planned.get("dressups") or []:
            if spec.get("lead_feed") is not None:
                lead = float(spec["lead_feed"]) / 60.0
        ramp = planned.get("ramp_feed")
        text, _counts = core.with_feeds(
            item["gcode"],
            ramp=float(ramp) / 60.0 if ramp is not None else None,
            leadin=lead,
            before_leads=item.get("before_leads"),
        )
        if planned.get("from_outside"):
            spec = planned["from_outside"]
            text = manufacture_leads.from_outside(text, spec["box"], spec["reach"])
        if planned.get("wall_steps"):
            # (parallel: no straight cut across a wall's edge between two samples)
            text = core.wall_steps(text, planned["wall_steps"])
        if planned.get("limits") and limited is not None:
            text = limited(text, planned["limits"])
        if planned.get("turned"):
            # (the second thread of a double one: turned on round the hole)
            text = core.turn_path(text, planned["turned"]["center"], planned["turned"]["angle"])
        if planned.get("feed_below"):
            # (bore, circular: no rapid move below the Feed Height)
            below = planned["feed_below"]
            text = core.feeds_below(text, below["z"], below["plunge"] / 60.0, below["cut"] / 60.0)
        if planned.get("fed_links"):
            # (adaptive, Keep Tool Down: across at the cutting depth at the cutting feed)
            links = planned["fed_links"]
            text = core.feeds_below(text, links["z"], None, links["cut"] / 60.0)
        if planned.get("rapids_above") is not None:
            # (tapping: FreeCAD's rapid to 3 mm over the hole, whatever the heights)
            text = core.lift_rapids(text, float(planned["rapids_above"]))
        if planned.get("tap"):
            # (FreeCAD puts the tool controller's feed on the tapping cycle: one pitch a turn)
            text = core.tap_feeds(text, float(planned["tap"]["feed"]) / 60.0)
        if planned.get("link"):
            spec = dict(planned["link"])
            spec["ramp"] = dict(spec["ramp"], feed=float(spec["ramp"]["feed"]) / 60.0)
            text = manufacture_pocket.link(text, spec)
        # (beside an open curve the ramp runs along the lead-in too: after the leads)
        late = bool(planned.get("own") and planned.get("leads"))
        if planned.get("ramped") and not late:
            text = _ramped(text, planned["ramped"])
        program = None
        leads = planned.get("leads")
        if leads is not None:
            spec = dict(leads)
            spec["lead_feed"] = float(spec["lead_feed"]) / 60.0  # (mm/s, as the path)
            if spec.get("ramp"):
                spec["ramp"] = dict(spec["ramp"], feed=float(spec["ramp"]["feed"]) / 60.0)
            text, program, said = manufacture_leads.add_leads(text, spec)
            for sentence in said:
                if sentence not in warnings:
                    warnings.append(sentence)
        if planned.get("ramped") and late:
            text = _ramped(text, planned["ramped"])
        chunks.append(text)
        programs.append(program if program is not None else text)
    # (to its beginning at the Clearance Height, not at the Retract Height)
    joined = manufacture_post.start_high("\n".join(c.strip("\n") for c in chunks if c.strip()))
    if not any(p is not c for p, c in zip(programs, chunks)):
        return joined, None, warnings
    own = "\n".join(p.strip("\n") for p in programs if p.strip())
    return joined, manufacture_post.start_high(own), warnings


# what the engine found out about a toolpath while it made it
ENGINE_NOTES = {
    "wide": (
        tr(
            "Some strokes are wider than this tool cuts at the Bottom Height: their sides are "
            "carved and the middle is left standing. Clear it with a 2D Pocket, lower the Bottom "
            "Height or take a bigger chamfer mill."
        )
    ),
}


def _engine_sentence(found, post=None):
    reason = str(found.get("error") or "").strip()
    extra = [m for m in (found.get("messages") or []) if m and m not in reason]
    reason = known_text(reason)
    if post:
        text = tr(
            "The {post} post processor failed: {reason}", post=core.post_title(post), reason=reason
        )
    else:
        text = tr("The toolpath could not be made: {reason}", reason=reason)
    if extra:
        text = tjoin(" ", [text, tr("(FreeCAD says: {messages})", messages="; ".join(extra[:3]))])
    return text.rstrip(".") + "."


def _close_step(doc):
    """Toolpaths are no part of the undo history: an undo step someone left open is closed
    before they are stored."""
    try:
        if App.getActiveTransaction():
            App.closeActiveTransaction(False)
    except Exception:
        pass


def _store(op, key, gcode, error, warnings, stats, program=None):
    setattr(op, PATH_PROP, gcode or "")
    if program or PROGRAM_PROP in op.PropertiesList:
        if PROGRAM_PROP not in op.PropertiesList:
            bodies.add_prop(op, "App::PropertyString", PROGRAM_PROP, "Fission180")
        setattr(op, PROGRAM_PROP, program or "")
    bodies.save_meta(
        op,
        RESULT_PROP,
        {
            "fingerprint": key,
            "error": error,
            "warnings": list(warnings or []),
            "stats": stats,
            "generated": int(time.time()),
        },
    )
    _clean(op)


def generate(ops, background=False):
    """Make the toolpaths of `ops` now and wait for them (scripts, tests, the AI tools).
    Returns {operation name: error sentence} for the ones that failed. Suppressed operations
    are left out."""
    errors = {}
    by_setup = {}
    for op in ops:
        setup = setup_of(op)
        if setup is None or state(op, setup) == "suppressed":
            continue
        by_setup.setdefault(setup.Name, (setup, []))[1].append(op)
    for setup, group in by_setup.values():
        run = Run(setup, group, background=background).start()
        run.wait()
        if run.state != "done":
            raise CamError(run.message)
        errors.update(run.errors)
    return errors


def needing(setup):
    """The setup's operations whose toolpath is missing or out of date."""
    return [o for o in operations(setup) if state(o, setup) in ("empty", "stale", "error")]


# -- post processing ---------------------------------------------------------------------------
def postable(setup, ops=None):
    """The operations a program is made of (not suppressed), in order."""
    chosen = operations(setup) if ops is None else [o for o in operations(setup) if o in ops]
    return [o for o in chosen if state(o, setup) != "suppressed"]


def post_expect(setup, ops, units="mm"):
    """What the posted program must stay within (manufacture_core.check_gcode's `expect`),
    in the program's units."""
    fr = frame(setup)
    scale = 1.0 / core.MM_PER_IN if units == "in" else 1.0
    lo_z, box = None, None
    for op in ops:
        stats = result(op).get("stats") or {}
        b = stats.get("bounds")
        if not b:
            continue
        if machine_comp(op):
            # (compensation in the control: the program may follow the part's own edge, the
            # tool's radius off the toolpath, which is where the tool's centre goes)
            r = float(op_data(op)["options"]["tool"]["diameter"]) / 2.0
            b = [b[0] - r, b[1] - r, b[2], b[3] + r, b[4] + r, b[5]]
        lo_z = b[2] if lo_z is None else min(lo_z, b[2])
        box = (
            list(b)
            if box is None
            else [min(box[i], b[i]) if i < 3 else max(box[i], b[i]) for i in range(6)]
        )
    expect = {"units": units, "safe_z": fr.stock_box[5] * scale}
    if any(op_data(o)["options"]["linking"].get("keep_down") for o in ops):
        expect["stay_down"] = True
    if lo_z is not None:
        expect["min_z"] = lo_z * scale
        expect["bounds"] = [box[0] * scale, box[1] * scale, box[3] * scale, box[4] * scale]
    return expect


def _header(label, post, program, comment, tools=()):
    """The program's first lines: its name, comment and setups, and each tool with how deep it
    goes (as Fusion's posts list them), to check against what is on the machine."""
    if post in ("heidenhain", "opensbp"):
        return ""
    mark = "; %s" if post in manufacture_post.SEMICOLON else "(%s)"
    # no-tr: begin (a program for the machine: English)
    lines = ["Program %s" % program]
    if comment:
        lines.append(comment)
    lines.append("Setup %s - check before running" % label)
    lines += manufacture_post.tool_lines(tools)
    lines.append("Made by Fission 180 with FreeCAD's %s post" % post)
    # no-tr: end
    return "\n".join(mark % _comment_text(line) for line in lines) + "\n"


def post_process(
    setup,
    post=None,
    units="mm",
    ops=None,
    program=None,
    comment=None,
    path=None,
    background=False,
    retract="clearance",
    split="none",
):
    """Fusion's Post Process for `setup` (or some of its operations): the toolpaths through
    FreeCAD's post processor `post` (manufacture_core.POSTS) as one program. Toolpaths that
    are missing or out of date are generated first. Returns {"gcode", "file" (written when
    `path` is given), "check": manufacture_core.check_gcode(), "operations": [labels]}."""
    chosen = postable(setup, ops)
    if not chosen:
        raise CamError(
            tr(
                "There is no operation to post: add one to {setup} first (or unsuppress them).",
                setup=setup.Label,
            )
        )
    return post_groups(
        [(setup, chosen)],
        post,
        units,
        program,
        comment,
        path,
        background=background,
        retract=retract,
        split=split,
    )


def turn_stop(label, tool, speed):
    """The lines that stop the machine before a setup that uses the same work offset as the
    one before it (the part is turned or moved in the same vise between them): the spindle
    off too (M0 leaves it turning, with a hand at the vise) and on again after it."""
    left = tool.get("type") == "tap" and tool.get("hand") == "left"
    turn = "M4" if left else "M3"
    return [
        "M5",
        "(Stop: set up the part for %s, then Cycle Start)" % _comment_text(label),  # no-tr
        "M0",
        "%s S%d" % (turn, round(float(speed))),
    ]


def _comment_text(text):
    return "".join(c for c in str(text) if c not in "()\r\n;")[:60]


def split_names(groups, path):
    """The files Split File > By tool writes for `path`."""
    parts = manufacture_post.by_tool(groups, _tool_number)
    if len(parts) == 1:
        return [path]
    base, ext = os.path.splitext(path)
    return ["%s_%d_T%d%s" % (base, i + 1, number, ext) for i, (number, _p) in enumerate(parts)]


def _tool_number(op):
    return int(op_data(op)["options"]["tool"]["number"])


def _split_files(groups, path, give):
    """Fusion's Split File > By tool: a program for each tool, in the order they are cut
    ("1001_1_T1.nc", "1001_2_T3.nc"...), answered as one (post_groups' answer and "files")."""
    parts = manufacture_post.by_tool(groups, _tool_number)
    if len(parts) == 1:
        return give(parts[0][1], path)
    names = split_names(groups, path) if path else [None] * len(parts)
    done = [give(part, name) for (_number, part), name in zip(parts, names)]
    out = dict(done[0], files=[p["file"] for p in done if p["file"]])
    out["gcode"] = "\n".join(p["gcode"] for p in done)
    out["operations"] = [label for p in done for label in p["operations"]]
    checks = [p["check"] for p in done]
    check = out["check"] = dict(checks[0])
    for key in ("problems", "notes"):
        check[key] = []
        for (number, _part), one in zip(parts, checks):
            said = [
                tfmt("T{number}: {text}", number=number, text=text) if key == "problems" else text
                for text in one[key]
            ]
            check[key] += [text for text in said if text not in check[key]]
    check["lines"] = sum(c["lines"] for c in checks)
    check["tools"] = [t for c in checks for t in c["tools"]]
    check["ended"] = all(c["ended"] for c in checks)
    for key, pick in (("min_z", min), ("max_z", max)):
        found = [c[key] for c in checks if c.get(key) is not None]
        check[key] = pick(found) if found else None
    boxes = [c["bounds"] for c in checks if c.get("bounds") and None not in c["bounds"]]
    if boxes:
        check["bounds"] = [
            f(b[i] for b in boxes) for i, f in enumerate((min, min, max, max)[: len(boxes[0])])
        ]
    return out


def post_groups(
    groups,
    post=None,
    units="mm",
    program=None,
    comment=None,
    path=None,
    background=False,
    retract="clearance",
    split="none",
):
    """One program of the operations of one or more setups (Fusion's NC Program): `groups`
    [(setup, [operations])] in the order they are cut. Each setup's operations run in its
    own work offset (WCS Offset: G54, G55...); where a setup uses the same offset as the one
    before it, the program stops (M0) with what to do first. `retract`: how the tool goes up
    at the start, before a tool change and at the end (manufacture_post.SAFE_RETRACTS);
    `split`: "tool" writes a file for each tool. Same answer as post_process."""
    post = post or core.DEFAULT_POST
    if post not in core.POSTS:
        raise CamError(
            tr(
                "Unknown post processor {name}.",
                name="%r" % (post,),
            )
        )
    refused = core.units_refusal(post, units)
    if refused:
        raise CamError(refused)
    refused = manufacture_post.retract_refusal(post, retract)
    if refused:
        raise CamError(refused)
    groups = [(setup, list(ops)) for setup, ops in groups if ops]
    if not groups:
        raise CamError(tr("There is no operation to post: pick at least one."))
    if split == "tool":
        return _split_files(
            groups,
            path,
            lambda part, to: post_groups(
                part, post, units, program, comment, to, background, retract, "each"
            ),
        )
    for setup, ops in groups:
        todo = [o for o in ops if state(o, setup) != "valid"]
        if todo:
            errors = generate(todo, background=background)
            if errors:
                first = [o for o in todo if o.Name in errors][0]
                raise CamError(
                    tr(
                        "{operation} has no toolpath: {reason}",
                        operation=first.Label,
                        reason=errors[first.Name],
                    )
                )
    chosen = [o for _setup, ops in groups for o in ops]
    clashes = core.tool_number_clashes([(op_data(o)["options"]["tool"], o.Label) for o in chosen])
    if clashes:
        raise CamError(tjoin(" ", clashes))
    taps = [o.Label for o in chosen if core.has_tapping(toolpath(o))]
    refused = core.tap_refusal(post) if taps else None
    if refused:
        raise CamError(
            trn(
                "{operations} taps, but {reason}. Post it with Fanuc, Centroid or LinuxCNC (which taps with G33.1).",
                "{operations} tap, but {reason}. Post it with Fanuc, Centroid or LinuxCNC (which taps with G33.1).",
                len(taps),
                operations=", ".join(taps),
                reason=refused,
            )
        )
    comp = [o.Label for o in chosen if machine_comp(o)]
    refused = manufacture_leads.post_refusal(post) if comp else None
    if refused:
        raise CamError(
            trn(
                "{operations} uses cutter compensation in the control (G41 / G42), but {reason}. Post it with "
                "LinuxCNC, Mach3 / Mach4 or Fanuc, or set its Compensation Type to In computer.",
                "{operations} use cutter compensation in the control (G41 / G42), but {reason}. Post it with "
                "LinuxCNC, Mach3 / Mach4 or Fanuc, or set its Compensation Type to In computer.",
                len(comp),
                operations=", ".join(comp),
                reason=refused,
            )
        )
    first_setup = groups[0][0]
    opts = setup_options(first_setup)["post"]
    program = str(program or opts["program"])
    comment = opts["comment"] if comment is None else comment
    fixtures = ["G%d" % (53 + int(setup_options(st)["post"]["wcs_offset"])) for st, _o in groups]
    prefix, suffix = {}, {}
    steps = []
    for index, (setup, ops) in enumerate(groups):
        same = index and fixtures[index] == fixtures[index - 1] and setup != groups[index - 1][0]
        for k, op in enumerate(ops):
            options = op_data(op)["options"]
            cutting = core.feeds(options)
            stop = bool(same and k == 0)
            lines = (
                turn_stop(setup.Label, options["tool"], cutting["spindle_speed"]) if stop else []
            )
            # (FreeCAD's post puts the job's offset before every operation)
            own = [fixtures[index]] if fixtures[index] != fixtures[0] else []
            prefix[op.Name] = lines + own
            steps.append((cutting["coolant"], int(options["tool"]["number"]), stop))
    for op, (on, off) in zip(chosen, manufacture_post.coolant(steps)):
        prefix[op.Name] += on
        suffix[op.Name] = off
    spec = {
        "post": post,
        "args": core.post_args(post, units),
        "ops": chosen,
        "fixture": fixtures[0],  # WCS Offset 1 is G54
        "prefix": prefix,
        "suffix": suffix,
    }
    run = Run(first_setup, [], post=spec, background=background).start()
    run.wait()
    if run.state != "done" or not run.posted:
        raise CamError(
            run.message if run.state != "done" else tr("The post processor gave nothing back.")
        )
    if run.posted.get("error"):
        raise CamError(_engine_sentence(run.posted, post))
    gcode = run.posted["gcode"]
    scale = 1.0 / core.MM_PER_IN if units == "in" else 1.0
    names, lowest = {}, {}
    for o in chosen:
        t = core.tool(op_data(o)["options"]["tool"])
        number = int(t["number"])
        names.setdefault(number, t.get("name") or core.tool_size_name(t))
        bounds = (result(o).get("stats") or {}).get("bounds")
        if bounds:
            lowest[number] = min(lowest.get(number, bounds[2] * scale), bounds[2] * scale)
    if post in core.NO_TOOL_CHANGE_POSTS:
        gcode = core.tool_change_stops(gcode, names)
    rapid = float(setup_options(first_setup)["machine"].get("max_feed") or 0.0)
    gcode = manufacture_post.dress(gcode, post, units, names, retract, rapid or None)
    if comp:
        gcode = manufacture_leads.fix_posted(gcode)  # (G1 and the D register on G41 / G42)
    if taps and post == "linuxcnc":
        # (FreeCAD's LinuxCNC post leaves out G33.1's K: each tapped hole's pitch, in order)
        pitches = []
        for o in chosen:
            p = float(op_data(o)["options"]["tool"].get("pitch") or 0.0)
            for c, _prm, _n in core.iter_gcode(toolpath(o)):
                if c in ("G84", "G74"):
                    pitches.append(p * scale)
        gcode = core.fix_g331(gcode, pitches)
    label = ", ".join(st.Label for st, _o in groups)
    tools = [(number, name, lowest.get(number)) for number, name in names.items()]
    header = _header(label, post, program, comment, tools)
    if gcode.lstrip().startswith("%"):  # (a tape start: the comments go after it)
        first, _nl, rest = gcode.lstrip().partition("\n")
        gcode = first + "\n" + header + rest
    else:
        gcode = header + gcode
    expect = None
    for setup, ops in groups:
        one = post_expect(setup, ops, units)
        if expect is None:
            expect = one
            continue
        expect["safe_z"] = max(expect["safe_z"], one["safe_z"])
        if one.get("stay_down"):
            expect["stay_down"] = True
        if "min_z" in one:
            if "min_z" not in expect:
                expect["min_z"], expect["bounds"] = one["min_z"], one["bounds"]
            else:
                expect["min_z"] = min(expect["min_z"], one["min_z"])
                a, b = expect["bounds"], one["bounds"]
                expect["bounds"] = [
                    min(a[0], b[0]),
                    min(a[1], b[1]),
                    max(a[2], b[2]),
                    max(a[3], b[3]),
                ]
    check = core.check_gcode(gcode, expect)
    if post == "marlin":  # (it has no end word: its M30 deletes a file from the card)
        check["notes"] = [n for n in check["notes"] if "end word" not in n]
    check["notes"] += manufacture_post.notes(
        post, [t for _c, t, _s in steps], [c for c, _t, _s in steps], split
    )
    out = {
        "gcode": gcode,
        "file": None,
        "post": post,
        "units": units,
        "operations": [o.Label for o in chosen],
        "check": check,
    }
    if path:
        folder = os.path.dirname(os.path.abspath(path))
        if not os.path.isdir(folder):
            raise CamError(tr("The output folder does not exist: {folder}", folder=folder))
        from . import export

        # (whole or not at all: half a program would stop, or crash, a machine half-way)
        with export.whole(path, CamError) as part:
            with open(part, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(gcode)
        out["file"] = os.path.abspath(path)
        log("posted %s (%s, %d lines) to %s" % (label, post, out["check"]["lines"], out["file"]))
    return out


# -- NC programs (Fusion: an NC Program in the browser: the operations of one or more setups,
# a post, an output folder and a file, posted again whenever they change) -------------------
class NCProgramProxy:
    """An NC Program. Saved as "fission180.manufacture.NCProgramProxy"."""

    def __init__(self, obj):
        obj.Proxy = self
        NCProgramProxy.ensure(obj)

    @staticmethod
    def ensure(obj):
        bodies.add_prop(obj, "App::PropertyString", NC_PROP, "Fission180")

    def onDocumentRestored(self, obj):
        NCProgramProxy.ensure(obj)

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


def nc_programs(doc):
    if doc is None:
        return []
    return sorted(_NC_PROGRAMS.of(doc), key=lambda o: o.ID)


def nc_options(obj):
    return core.nc_options(bodies.load_meta(obj, NC_PROP))


def create_nc_program(doc, options=None, ops=None, label=None):
    """A new NC Program (Fusion: Post Process makes one). `ops`: its operations (default:
    every operation of every setup that is not suppressed)."""
    if doc is None:
        raise CamError(tr("Open a design first."))
    if ops is None:
        ops = [o for st in setups(doc) for o in postable(st)]
    opts = core.nc_options(core.merge(options or {}, {"operations": [o.Name for o in ops]}))
    obj = doc.addObject("App::FeaturePython", "CamNCProgram")
    NCProgramProxy(obj)
    bodies.mark(obj, NC)
    bodies.hide_from_timeline(obj)
    obj.Label = label or _next_label(doc, "NC Program", obj)
    bodies.save_meta(obj, NC_PROP, opts)
    return obj


def update_nc_program(obj, options=None, ops=None):
    opts = core.merge(nc_options(obj), options or {})
    if ops is not None:
        opts["operations"] = [o.Name for o in ops]
    opts = core.nc_options(opts)
    bodies.save_meta(obj, NC_PROP, opts)
    return opts


def nc_operations(obj):
    """The NC Program's operations that are still there, in browser order."""
    names = set(nc_options(obj)["operations"])
    return [o for st in setups(obj.Document) for o in operations(st) if o.Name in names]


def nc_groups(obj):
    """[(setup, [operations])] the NC Program posts: browser order, suppressed ones left out
    (as Fusion's NC Program does)."""
    names = set(nc_options(obj)["operations"])
    out = []
    for st in setups(obj.Document):
        if getattr(st, "Suppressed", False):
            continue
        ops = [o for o in postable(st) if o.Name in names]
        if ops:
            out.append((st, ops))
    return out


def post_nc_program(obj, background=False):
    """Post the NC Program into its output folder (post_groups' answer, "file" set)."""
    opts = nc_options(obj)
    groups = nc_groups(obj)
    if not groups:
        raise CamError(
            tr(
                "{program} has no operation to post: pick some in its Operations tab (suppressed ones are "
                "left out).",
                program=obj.Label,
            )
        )
    folder = opts["folder"]
    if not folder or not os.path.isdir(folder):
        raise CamError(
            tr("The output folder of {program} does not exist: choose one.", program=obj.Label)
        )
    path = os.path.join(folder, core.nc_file_name(opts))
    return post_groups(
        groups,
        opts["post"],
        opts["units"],
        program=opts["name"],
        comment=opts["comment"],
        path=path,
        background=background,
        retract=opts["retract"],
        split=opts["split"],
    )


def delete_nc_program(obj):
    obj.Document.removeObject(obj.Name)


# -- simulate ----------------------------------------------------------------------------------
# operations that cut into the part's edges on purpose (a chamfer, a line traced or engraved)
INTENDED_CUTS = ("chamfer2d", "trace", "engrave")


def part_heights(setup, stock):
    """The part's top over a simulation's stock grid (setup coordinates), for comparing what
    Simulate left with the part (ai/workspaces_core.model_heights)."""
    from .ai import workspaces_core as wc

    fr = frame(setup)
    triangles = []
    tolerance = max(0.01, 0.25 * stock.cell)
    for shape in fr.shapes:
        points, faces = shape.tessellate(tolerance)
        triangles += [[tuple(points[i]) for i in face] for face in faces]
    return wc.model_heights(stock.box, stock.cell, stock.nx, stock.ny, triangles)


def compare_with_part(stock, model, before=None):
    """What a simulation left against the part (ai/workspaces_core.compare_stock): gouges
    (the tool cut into the part) and the stock left on it."""
    from .ai import workspaces_core as wc

    return wc.compare_stock(
        stock.heights, model, stock.box, stock.cell, max(0.05, 0.25 * stock.cell), before
    )


def _way_in(op, before, box):
    """How the tool gets to an operation's first place: from where the operation `before` it
    ended; without one from high over the middle of the stock (the machine may stand anywhere:
    a program that goes down inside the stock before it goes sideways is a crash)."""
    made = segments(before) if before is not None else []
    if made:
        start = made[-1]["points"][-1]
    else:
        start = ((box[0] + box[3]) / 2.0, (box[1] + box[4]) / 2.0, box[5] + 50.0)
    return core.way_in(core.iter_gcode(toolpath(op)), start)


def _sim_tool(op, data, fr):
    """The cutter Simulate uses. A thread's groove lies under material, which Simulate's
    stock (heights seen from above) cannot show: the thread mill is taken narrower by the
    thread's depth, so it runs along the hole's wall instead of taking the thread's whole
    ring away; the groove itself is manufacture_sim_thread's."""
    tool = data["options"]["tool"]
    threads = _sim_threads(op, data, fr)
    if not threads:
        return tool
    return dict(tool, diameter=float(tool["diameter"]) - 2.0 * max(t["depth"] for t in threads))


def _sim_threads(op, data, fr):
    """The holes and bosses a Thread operation threads, as Simulate shows them (the arguments
    of manufacture_sim_thread.Wall)."""
    if data["kind"] != "thread":
        return []
    options = data["options"]
    resolved = resolve(op, fr)
    heights = op_heights(op, fr)
    out = []
    for part in resolved["parts"]:
        found = core.thread_cut(options, part["diameter"], part["internal"])
        top, bottom = _thread_span(options, heights, part)
        for one in part["singles"]:
            out.append(
                {
                    "center": one["center"],
                    "radius": part["diameter"] / 2.0,
                    "internal": part["internal"],
                    "bottom": bottom,
                    "top": top,
                    "depth": found["depth"],
                    "pitch": found["pitch"],
                    "diameter": float(options["tool"]["diameter"]),
                    "tip_width": float(options["tool"].get("tip_width") or 0.0),
                }
            )
    return out


def playback(setup, ops=None, max_cells=None, before=None):
    """Fusion's Simulate for `setup` (or some of its operations): a manufacture_sim.Playback
    of their toolpaths against the setup's stock. Operations without an up-to-date toolpath
    are refused by name (generate them first). `before`: the operation the program did just
    before `ops`, when they are the rest of one."""
    from . import manufacture_sim

    chosen = postable(setup, ops)
    if not chosen:
        raise CamError(tr("There is no operation to simulate in {setup}.", setup=setup.Label))
    bad = [o.Label for o in chosen if state(o, setup) != "valid"]
    if bad:
        raise CamError(
            trn(
                "{operations} has no up-to-date toolpath: generate it first.",
                "{operations} have no up-to-date toolpath: generate them first.",
                len(bad),
                operations=", ".join(bad),
            )
        )
    fr = frame(setup)
    items = []
    for op in chosen:
        data = op_data(op)
        items.append(
            {
                "label": op.Label,
                "name": op.Name,
                "tool": _sim_tool(op, data, fr),
                "threads": _sim_threads(op, data, fr),
                "segments": segments(op),
                "way_in": _way_in(op, before, fr.stock_box),
            }
        )
        before = op
    kwargs = {"max_cells": max_cells} if max_cells else {}
    round_stock = fr.options["stock"]["mode"] in core.CYLINDER_MODES
    if (fr.rest or round_stock) and fr.stock_solid is not None:
        # (Stock From preceding setup: the simulation starts from what that setup left;
        # a round stock: from the cylinder, not its box)
        points, tris = fr.stock_solid.tessellate(0.1)
        kwargs["surface"] = ([(p.x, p.y, p.z) for p in points], tris)
    return manufacture_sim.Playback(fr.stock_box, items, RAPID_RATE, **kwargs)


# -- the setup sheet ---------------------------------------------------------------------------
SHEET_STATE = {  # (an operation's state in the table; an up-to-date one: nothing)
    "stale": tr("Needs regenerating"),
    "empty": tr("No toolpath yet"),
    "error": tr("The toolpath could not be made"),
    "suppressed": tr("suppressed"),
    "running": tr("Generating the toolpath..."),
}


def setup_sheet(setup, path=None):
    """Fusion's Setup Sheet for `setup` as HTML (written to `path` when given)."""
    fr = frame(setup)
    opts = setup_options(setup)
    tools, rows = {}, []
    for op in operations(setup):
        data = op_data(op)
        options = data["options"]
        tool = options.get("tool")
        res = result(op)
        stats = res.get("stats") or {}
        current = state(op, setup)
        row = {
            "label": op.Label,
            "strategy": core.op_title(data["kind"]),
            "tool": core.tool_title(tool) if tool else tr("(no tool)"),
            "state": SHEET_STATE.get(current, ""),
        }
        if tool:
            f = core.feeds(options)
            tools.setdefault((tool["number"], tool["name"]), tool)
            row.update(
                spindle=f["spindle_speed"],
                feed=f["cutting_feed"],
                plunge=f["plunge_feed"],
                stepdown=core.stepdown(options),
                stepover=core.stepover(options),
            )
        if current == "valid":
            row.update(
                min_z=stats.get("min_cut_z"),
                cut_length=stats.get("cut_length"),
                rapid_length=stats.get("rapid_length"),
                time_s=stats.get("time_s"),
            )
        rows.append(row)
    origin = dict(core.ORIGINS)[opts["wcs"]["origin"]]
    data = {
        "design": setup.Document.Label,
        "setup": setup.Label,
        "program": opts["post"]["program"],
        "comment": opts["post"]["comment"],
        "units": "mm",
        "wcs": tr(
            "G{number}, origin: {origin}",
            number=int(53 + opts["post"]["wcs_offset"]),
            origin=origin.lower(),
        ),
        "stock": core.box_size(fr.stock_box),
        "model": core.box_size(fr.model_box),
        "tools": [
            {
                "number": t["number"],
                "name": core.tool_name(t),
                "type": core.TOOL_TYPES[t["type"]][0],
                "diameter": t["diameter"],
                "flute_length": t["flute_length"],
                "flutes": t["flutes"],
            }
            for _key, t in sorted(tools.items())
        ],
        "operations": rows,
    }
    text = core.setup_sheet_html(data)
    if path:
        from . import export

        with export.whole(path, CamError) as part:
            with open(part, "w", encoding="utf-8") as handle:
                handle.write(text)
        log("setup sheet of %s written to %s" % (setup.Label, path))
    return text


def summary(setup):
    """Numbers for the browser, the AI tools and the tests: per operation its state, lengths,
    time and box; the setup's stock and model boxes."""
    fr = frame(setup)
    ops = []
    for op in operations(setup):
        data = op_data(op)
        res = result(op)
        ops.append(
            {
                "name": op.Name,
                "label": op.Label,
                "kind": data["kind"],
                "state": state(op, setup),
                "error": res.get("error"),
                "warnings": res.get("warnings") or [],
                "stats": res.get("stats"),
                "tool": (
                    core.tool_title(data["options"]["tool"])
                    if data["options"].get("tool")
                    else None
                ),
            }
        )
    return {
        "name": setup.Name,
        "label": setup.Label,
        "stock_box": fr.stock_box,
        "model_box": fr.model_box,
        "origin": [round(c, 6) for c in fr.placement.Base],
        "warnings": fr.warnings,
        "operations": ops,
    }
