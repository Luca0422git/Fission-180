# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Pipe (SOLID > CREATE > Pipe) on PartDesign's AdditivePipe. No GUI code: the
Pipe dialog (pipe_ui.py) and the golden-model builder both call this module.

The path: edges the user clicked, a list of (object, "EdgeN") of sketches (sketch lines,
arcs, splines) or of bodies (model edges). Chain Selection adds the sketch curves joined to a
clicked one, round corners too, and the model edges that continue it smoothly, like Fusion.
The pipe starts at the end of the path nearest the start of the first clicked edge.

Options (dict, see DEFAULTS):
  distance      how far along the path the pipe goes, 0..1 (1 = the whole path)
  chain         Chain Selection (only used while picking)
  section       circular | square | triangular
  section_size  the section's size: the diameter of the circle round it (Fusion's coil
                and pipe sections are measured that way)
  hollow        True: a tube with walls `thickness` thick
  thickness     the wall of a hollow pipe
  operation     join | cut | intersect | new_body | new_component

What is built: PartDesign::AdditivePipe (join, new body) or SubtractivePipe (cut), or
Fission 180's PipeFeature (intersect), sweeping Fission 180's own section along Fission 180's own
path object (both hidden 2D objects in the body, computed from the dialog's values: the
pipe has no sketch of its own, like in Fusion). Options are kept as JSON in the hidden
property "Fission180Pipe"; the step reports itself to the timeline as "Pipe".
"""
import math
import re

import FreeCAD as App

from . import bodies, primitives, stood
from . import primitives_core as core
from .primitives import PrimitiveError
from . import merge_faces
from .i18n import known_text, tr

SECTIONS = core.PIPE_SECTIONS
OPERATIONS = primitives.OPERATIONS
META = "Fission180Pipe"
KIND = "Pipe"
PATH_ROLE = "PipePath"
SECTION_ROLE = "PipeSection"
FP_TYPE = "PartDesign::FeaturePython"
TANGENT_TOL = 1e-3  # radians: edges this close to tangent continue a chain
# Sharp corners of the path are mitred, like Fusion's pipe (the section is cut on the corner's
# bisecting plane: volume = section area x path length). FreeCAD's default "Transformed"
# failed on every sharp corner ("A fatal error occurred when making the pipe"), and
# OpenCASCADE's matching sweep mode silently swept only the first leg (found by the
# primitives QA: a pipe along two edges of a block).
CORNERS = "Right corner"  # no-tr
CORNER_MODE = 1  # makePipeShell's number for it (0 transformed, 1 right, 2 round)
JOIN_TOL = 1e-6

DEFAULTS = {
    "distance": 1.0,
    "chain": True,
    "section": "circular",
    "section_size": 2.0,
    "hollow": False,
    "thickness": 0.5,
    "operation": "join",
}


class FoldError(PrimitiveError):
    """The path bends tighter than the pipe is thick."""


def with_defaults(options):
    out = dict(DEFAULTS)
    out.update({k: v for k, v in (options or {}).items() if v is not None})
    return out


owner_body = primitives.owner_body


def _global_edge(obj, sub):
    edge = obj.Shape.getElement(sub).copy()
    place = primitives.body_placement(obj)
    if not place.isIdentity():
        edge.Placement = place.multiply(edge.Placement)
    return edge


def is_path_edge(obj, sub):
    """True if (obj, sub) is an edge a pipe can follow."""
    if obj is None or not (sub or "").startswith("Edge"):
        return False
    try:
        edge = obj.Shape.getElement(sub)
    except Exception:
        return False
    return edge.Length > 1e-7


# -- chains ----------------------------------------------------------------------------------------
def _ends(edge):
    a = edge.valueAt(edge.FirstParameter)
    b = edge.valueAt(edge.LastParameter)
    ta = edge.tangentAt(edge.FirstParameter)
    tb = edge.tangentAt(edge.LastParameter)
    return (a, ta), (b, tb)


def _tangent_joined(e1, e2):
    for p1, t1 in _ends(e1):
        for p2, t2 in _ends(e2):
            if (p1 - p2).Length < JOIN_TOL:
                cross = t1.cross(t2).Length
                if cross < math.sin(TANGENT_TOL):
                    return True
    return False


def chain(obj, sub, corners=True):
    """The edges of `obj` one click takes with Chain Selection on, `sub` first
    (curves.path_chain). corners=False: only those joined without a corner (what the AI's
    pipes of step rules 7 and before follow)."""
    if corners:
        from . import curves

        return [(obj, name) for name in curves.path_chain(obj, sub)]
    shape = obj.Shape
    edges = list(shape.Edges)
    try:
        start = int(sub[4:]) - 1
    except ValueError:
        return [(obj, sub)]
    if start < 0 or start >= len(edges):
        return [(obj, sub)]
    found = [start]
    queue = [start]
    while queue:
        i = queue.pop()
        for j, other in enumerate(edges):
            if j in found or other.Length < 1e-9:
                continue
            if _tangent_joined(edges[i], other):
                found.append(j)
                queue.append(j)
    return [(obj, "Edge%d" % (i + 1)) for i in found]


def expand(picks, use_chain=True, corners=True):
    """The path edges for what was clicked: each click with its chain (no duplicates)."""
    out, seen = [], set()
    for obj, sub in picks:
        group = chain(obj, sub, corners) if use_chain else [(obj, sub)]
        for ref in group:
            key = (ref[0].Name, ref[1])
            if key not in seen:
                seen.add(key)
                out.append(ref)
    return out


# -- the path ------------------------------------------------------------------------------------------
def ordered_path(edges):
    """(wire, start point, start tangent) of edges (global or local, as given), ordered
    into one run starting at the end nearest the first edge's start. Raises
    PrimitiveError when the edges do not make one connected path."""
    import Part

    if not edges:
        raise PrimitiveError(tr("Select a path: click sketch curves or edges of the model."))
    try:
        groups = Part.sortEdges(list(edges))
    except Exception:
        groups = [list(edges)]
    if len(groups) != 1:
        raise PrimitiveError(
            tr("The picked curves are not connected end to end, so they are no single path. "
            "Drop the ones that stand apart.")
        )
    try:
        wire = Part.Wire(groups[0])
    except Exception:
        raise PrimitiveError(tr("The picked curves do not make one path (they branch)."))
    if len(wire.Edges) != len(edges):
        raise PrimitiveError(tr("The picked curves do not make one path (they branch)."))
    first = edges[0]
    anchor = first.valueAt(first.FirstParameter)
    ordered = wire.OrderedEdges
    head = ordered[0]
    tail = ordered[-1]
    if head.Orientation == "Reversed":
        p_head, t_head = head.valueAt(head.LastParameter), -head.tangentAt(head.LastParameter)
    else:
        p_head, t_head = head.valueAt(head.FirstParameter), head.tangentAt(head.FirstParameter)
    if tail.Orientation == "Reversed":
        p_tail, t_tail = tail.valueAt(tail.FirstParameter), tail.tangentAt(tail.FirstParameter)
    else:
        p_tail, t_tail = tail.valueAt(tail.LastParameter), -tail.tangentAt(tail.LastParameter)
    if wire.isClosed() or (p_head - anchor).Length <= (p_tail - anchor).Length + 1e-9:
        return wire, p_head, _unit(t_head), False
    return wire, p_tail, _unit(t_tail), True


def _unit(v):
    v = App.Vector(v)
    if v.Length < 1e-12:
        return App.Vector(0, 0, 1)
    v.normalize()
    return v


def trim(wire, start, reversed_run, fraction):
    """The first `fraction` (0..1] of the path run from `start` (an Edge list)."""
    import Part

    edges = list(wire.OrderedEdges)
    if reversed_run:
        edges = list(reversed(edges))
    total = sum(e.Length for e in edges)
    goal = total * min(1.0, fraction)
    out, run, point = [], 0.0, App.Vector(start)
    for e in edges:
        a = e.valueAt(e.FirstParameter)
        b = e.valueAt(e.LastParameter)
        forward = (a - point).Length <= (b - point).Length
        length = e.Length
        if run + length <= goal + 1e-9:
            piece = Part.Edge(e.Curve, e.FirstParameter, e.LastParameter)
            run += length
            point = b if forward else a
        else:
            rest = goal - run
            if rest <= 1e-7:
                break
            if forward:
                piece = Part.Edge(e.Curve, e.FirstParameter, e.getParameterByLength(rest))
            else:
                piece = Part.Edge(e.Curve, e.getParameterByLength(length - rest), e.LastParameter)
            run = goal
        # Every piece runs the way the pipe goes: the sweep starts where the section is.
        out.append(piece if forward else piece.reversed())
        if run >= goal - 1e-9:
            break
    if not out:
        raise PrimitiveError(tr("The distance is too short to make a pipe."))
    return Part.Wire(out)


def sketch_normal(sources):
    """The global normal of the first sketch among `sources`, or None."""
    for obj in sources:
        if obj.isDerivedFrom("Sketcher::SketchObject"):
            return stood.place_of(obj).Rotation.multVec(App.Vector(0, 0, 1))
    return None


def up_vector(tangent, normal, wire):
    """A direction across the path at its start for the section's 'up': the sketch's
    normal for a sketch path, the path's plane for a flat path, else Z (or X)."""
    candidates = [normal] if normal is not None else []
    try:
        plane = wire.findPlane()
        if plane is not None:
            candidates.append(App.Vector(plane.Axis))
    except Exception:
        pass
    candidates += [App.Vector(0, 0, 1), App.Vector(1, 0, 0), App.Vector(0, 1, 0)]
    for c in candidates:
        up = c - tangent * c.dot(tangent)
        if up.Length > 1e-6:
            up.normalize()
            return up
    return App.Vector(0, 0, 1)


def section_frame(point, tangent, up):
    """Placement whose z is the path direction, y the section's up, at the start."""
    z = _unit(tangent)
    y = _unit(up - z * up.dot(z))
    x = y.cross(z)
    matrix = App.Matrix(x.x, y.x, z.x, point.x, x.y, y.y, z.y, point.y, x.z, y.z, z.z, point.z)
    return App.Placement(matrix)


def section_wires(options):
    """The section's outline(s) in its own plane (local xy): [outer] or [outer, inner]."""
    import Part

    size = float(options["section_size"])
    kind = options["section"]
    hollow = bool(options.get("hollow"))
    t = float(options.get("thickness", 0.0))

    def circle(r):
        return Part.Wire(Part.Circle(App.Vector(), App.Vector(0, 0, 1), r).toShape())

    def square(half):
        pts = [App.Vector(-half, -half), App.Vector(half, -half), App.Vector(half, half)]
        pts.append(App.Vector(-half, half))
        return Part.makePolygon(pts + [pts[0]])

    def triangle(r):  # circumradius r, a corner pointing up (+y)
        pts = [
            App.Vector(r * math.cos(math.radians(a)), r * math.sin(math.radians(a)))
            for a in (90.0, 210.0, 330.0)
        ]
        return Part.makePolygon(pts + [pts[0]])

    if kind == "square":
        half = size / (2.0 * math.sqrt(2.0))
        wires = [square(half)] + ([square(half - t)] if hollow else [])
    elif kind == "triangular":
        r = size / 2.0
        wires = [triangle(r)] + ([triangle(r - 2.0 * t)] if hollow else [])
    else:
        wires = [circle(size / 2.0)] + ([circle(size / 2.0 - t)] if hollow else [])
    return wires


section_area = core.pipe_section_area
check = core.pipe_check


# -- the helper objects -------------------------------------------------------------------------------
class PipePath:
    """The pipe's path in its body: the picked edges (any body, any sketch) joined into one
    run, cut at Distance. Also records where the run starts and its direction there
    (Start, Tangent, Up) for the section. Saved documents store
    "fission180.pipe.PipePath": keep the name stable."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Pipe path", doc)
                return True
            return False

        # no-tr: begin (property descriptions stay English)
        add("App::PropertyLinkSubListGlobal", "Edges", "The edges the pipe follows")
        if add("App::PropertyFloat", "Distance", "How far along the path (0..1)"):
            obj.Distance = 1.0
        for name in ("Start", "Tangent", "Up"):
            if add("App::PropertyVector", name, "Where the pipe starts"):
                obj.setEditorMode(name, 1)
        # no-tr: end

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.step
    def execute(self, obj):
        wire, start, tangent, reverse, up = path_run(obj)
        if not 1e-9 < obj.Distance <= 1.0 + 1e-9:  # (a parameter may drive it)
            raise PrimitiveError(
                tr("The pipe's Distance is {distance}: it is a share of the path, more than 0 and at most 1.", distance="%g" % obj.Distance)
            )
        path = trim(wire, start, reverse, float(obj.Distance))
        for prop, value in (("Start", start), ("Tangent", tangent), ("Up", up)):
            if (getattr(obj, prop) - value).Length > 1e-12:
                setattr(obj, prop, value)
        obj.Placement = App.Placement()
        obj.Shape = path

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def path_run(obj):
    """(wire, start, tangent, reversed, up) of the edges in `obj.Edges`, in the
    coordinates of `obj`'s body: the whole run of the path and how the pipe starts."""
    refs = []
    for linked, subs in obj.Edges:
        for sub in subs:
            refs.append((linked, sub))
    if not refs:
        raise PrimitiveError(tr("The pipe has no path. Edit it and select one."))
    inverse = primitives.body_placement(obj).inverse()
    edges = []
    for linked, sub in refs:
        try:
            edge = _global_edge(linked, sub)
        except Exception:
            raise PrimitiveError(
                tr("An edge of the pipe's path is gone ({element} of {name}). Edit the pipe and pick "
                "the path again.", element=sub, name=linked.Label)
            )
        edge.Placement = inverse.multiply(edge.Placement)
        edges.append(edge)
    wire, start, tangent, reverse = ordered_path(edges)
    normal = sketch_normal([o for o, _ in refs])
    if normal is not None:
        normal = inverse.Rotation.multVec(normal)  # into this body's coordinates
    return wire, start, tangent, reverse, up_vector(tangent, normal, wire)


class PipeSection:
    """The pipe's section at the start of its path, square to it (circle, square or
    triangle, hollow or not). Saved documents store "fission180.pipe.PipeSection": keep the
    name stable."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Pipe section", doc)
                return True
            return False

        # no-tr: begin (property descriptions stay English)
        add("App::PropertyLink", "Path", "The pipe's path object (pipes made before Edges)")
        # The path's edges themselves (where the pipe starts): linking the path object
        # made it used by the section too, so a timeline Delete of the pipe left it behind.
        add("App::PropertyLinkSubListGlobal", "Edges", "The edges the pipe follows")
        if add("App::PropertyEnumeration", "Section", "Shape of the section"):
            obj.Section = list(SECTIONS)
        if add("App::PropertyLength", "SectionSize", "Diameter of the circle round it"):
            obj.SectionSize = 2.0
        add("App::PropertyBool", "Hollow", "A tube")
        if add("App::PropertyLength", "Thickness", "Wall of a hollow pipe"):
            obj.Thickness = 0.5
        # no-tr: end

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)
        if obj.Path is not None:  # saved before the QA fixes (upgrade.py)
            from . import upgrade

            upgrade.mark(obj, "pipe")

    @stood.step
    def execute(self, obj):
        import Part

        if obj.Edges:
            _wire, start, tangent, _reverse, up = path_run(obj)
        elif obj.Path is not None:
            start, tangent, up = obj.Path.Start, obj.Path.Tangent, obj.Path.Up
        else:
            raise PrimitiveError(tr("The pipe's path is gone. Edit the pipe and pick it again."))
        place = section_frame(start, tangent, up)
        options = {
            "section": obj.Section,
            "section_size": obj.SectionSize.Value,
            "hollow": obj.Hollow,
            "thickness": obj.Thickness.Value,
        }
        wires = section_wires(options)
        shape = Part.Compound(wires)
        obj.Placement = place
        shape.Placement = place
        obj.Shape = shape

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _ring_in_space(wire):
    """A path that ends at its start and lies in no plane: round it the section comes back turned a little."""
    return wire.isClosed() and wire.findPlane(1e-6) is None


def _in_two(path_wire, w):
    """A round pipe along a ring that is not flat, swept in two halves: in one piece its two ends, turned against each
    other, make a broken solid (2026-12-24)."""
    import Part

    edges = list(path_wire.OrderedEdges)
    if len(edges) == 1:
        first, last = edges[0].ParameterRange
        middle = (first + last) / 2.0
        halves = [[edges[0].Curve.toShape(first, middle)], [edges[0].Curve.toShape(middle, last)]]
    else:
        halves = [edges[: len(edges) // 2], edges[len(edges) // 2 :]]
    radius, out = w.Edges[0].Curve.Radius, None
    for half in halves:
        head = half[0]
        back = head.Orientation == "Reversed"
        u = head.LastParameter if back else head.FirstParameter
        circle = Part.Wire(Part.makeCircle(radius, head.valueAt(u), head.tangentAt(u)))
        solid = Part.Wire(half).makePipeShell([circle], True, False, CORNER_MODE)
        if solid.Volume < 0:
            solid.reverse()
        out = solid if out is None else out.fuse(solid)
    if len(out.Solids) != 1 or not out.isValid():
        raise PrimitiveError(tr("The pipe cannot be closed along this path."))
    return out.Solids[0]


def sweep(path_wire, section_shape):
    """The pipe's solid: the section's outer wire swept along the path, minus the inner
    one (hollow). The same sweep PartDesign's pipe makes (corrected Frenet, mitred
    corners: see CORNERS)."""
    wires = list(section_shape.Wires)
    if not wires:
        raise PrimitiveError(tr("The pipe has no section."))

    def swept(w):
        solid = path_wire.makePipeShell([w], True, False, CORNER_MODE)
        if solid.Volume < 0:
            solid.reverse()
        return solid

    def one(w):
        from . import curves, sweep as sweep_core

        if sweep_core.is_round(w) and _ring_in_space(path_wire):
            return _in_two(path_wire, w)
        if not sweep_core.is_round(w) or not curves.curved_corner(path_wire.Edges):
            return swept(w)
        try:
            whole = swept(w)
            if whole.isValid():
                return whole
        except Exception:
            pass
        for cuts in sweep_core.ROUND_CUTS:  # (broken in one piece there: sweep._pipe)
            try:
                solid = swept(sweep_core.cut_round(w, *cuts))
                if solid.isValid():
                    return solid
            except Exception:
                continue
        raise PrimitiveError(sweep_core.CORNER.replace("profile", "pipe"))

    tool = one(wires[0])
    for inner in wires[1:]:
        tool = tool.cut(one(inner))
    return tool


class PipeFeature:
    """Fission 180's own pipe step: Intersect (the body keeps what lies inside the pipe), and
    a hollow pipe round a closed path for every operation. FreeCAD's pipe builds each wire
    of the section into its own closed shell there and makes each a solid: the inner tube
    vanished into the outer one and the ring came out solid, without a message (found by
    the primitives QA). Saved documents store "fission180.pipe.PipeFeature": keep the name
    stable."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        if "Spine" not in obj.PropertiesList:
            obj.addProperty("App::PropertyLink", "Spine", "Pipe", "The path object")
        if "Profile" not in obj.PropertiesList:
            obj.addProperty("App::PropertyLink", "Profile", "Pipe", "The section object")
        if "Refine" not in obj.PropertiesList:
            obj.addProperty("App::PropertyBool", "Refine", "Pipe", "Merge coplanar faces")
            obj.Refine = True
        if "Operation" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Operation", "Pipe", "join, cut, intersect")
            obj.Operation = "intersect"  # what every pipe of this kind was before
        primitives.mark_type(obj, KIND)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)
        bodies.opened(obj)

    def execute(self, obj):
        operation = obj.Operation or "intersect"
        base = obj.BaseFeature
        solid = base is not None and not base.Shape.isNull() and bool(base.Shape.Solids)
        if operation in ("cut", "intersect") and not solid:
            raise PrimitiveError(
                tr("Cut needs a solid before it in the timeline.")
                if operation == "cut"
                else tr("Intersect needs a solid before it in the timeline.")
            )
        tool = self.tool(obj)
        if not solid:
            result = tool
        elif operation == "cut":
            result = base.Shape.cut(tool)
        elif operation == "intersect":
            result = base.Shape.common(tool)
        else:
            result = base.Shape.fuse(tool)
        if obj.Refine:
            result = merge_faces.refined(result)
        if result.isNull() or not result.Solids or result.Volume < 1e-7:
            if operation == "intersect":
                raise PrimitiveError(
                    tr("The pipe does not overlap the body, so Intersect leaves nothing.")
                )
            raise PrimitiveError(tr("Nothing is left: the pipe takes the whole body away."))
        bodies.set_shape(obj, result.Solids[0] if len(result.Solids) == 1 else result)

    @staticmethod
    def tool(obj):
        """The pipe's solid in its body's coordinates (primitive_bodies.lead_tool: the other
        bodies it acts on)."""
        if obj.Spine is None or obj.Profile is None:
            raise PrimitiveError(tr("The pipe has no path or section."))
        return sweep(obj.Spine.Shape.Wires[0], obj.Profile.Shape)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .pipe_ui import ViewProviderPipe

        ViewProviderPipe(obj.ViewObject)
    except Exception:
        pass


# -- building -------------------------------------------------------------------------------------------
def type_id(operation, own=False):
    """The step's type: Fission 180's own pipe for Intersect and when `own` (see
    needs_own_step), else FreeCAD's."""
    if operation == "intersect" or own:
        return FP_TYPE
    if operation == "cut":
        return "PartDesign::SubtractivePipe"
    return "PartDesign::AdditivePipe"


def needs_own_step(path, options):
    """True for a hollow pipe that runs round a closed path (the whole of it): FreeCAD's
    pipe loses the hole there (see PipeFeature); and for a round pipe past a sharp corner
    where a curve meets another (FreeCAD's comes out broken: sweep._pipe) or round a closed
    path that is not flat (_in_two)."""
    if options.get("section") == "circular":
        from . import curves

        try:
            edges = [_global_edge(obj, sub) for obj, sub in path]
            whole = float(options.get("distance", 1.0)) > 1.0 - 1e-9
            if curves.curved_corner(edges) or (whole and _ring_in_space(ordered_path(edges)[0])):
                return True
        except Exception:
            pass
    if not options.get("hollow") or float(options.get("distance", 1.0)) < 1.0 - 1e-9:
        return False
    try:
        wire = ordered_path([_global_edge(obj, sub) for obj, sub in path])[0]
        return bool(wire.isClosed())
    except Exception:
        return False


def is_pipe(obj):
    return obj is not None and getattr(obj, "Fission180Type", "") == KIND


def source_body(path):
    """The body the pipe goes into: the first model edge's body, else the sketch's."""
    for obj, _ in path:
        if not obj.isDerivedFrom("Sketcher::SketchObject"):
            body = owner_body(obj)
            if body is not None:
                return body
    for obj, _ in path:
        body = owner_body(obj)
        if body is not None:
            return body
    return None


def check_path(path):
    if not path:
        raise PrimitiveError(tr("Select a path: click sketch curves or edges of the model."))
    for obj, sub in path:
        if not is_path_edge(obj, sub):
            raise PrimitiveError(tr("{element} of {name} is no curve to follow.", element=sub, name=obj.Label))
    edges = [_global_edge(obj, sub) for obj, sub in path]
    ordered_path(edges)
    return list(path)


def check_bends(path, options):
    """Raise PrimitiveError when the path bends tighter than the pipe is thick: the pipe would
    run through itself (OpenCASCADE builds it folded over, and it was taken)."""
    import Part

    from . import curves
    from . import sweep as sweeping

    edges = [_global_edge(obj, sub) for obj, sub in path]
    wire, start, tangent, reverse = ordered_path(edges)
    up = up_vector(tangent, sketch_normal([o for o, _ in path]), wire)
    run = trim(wire, start, reverse, float(options["distance"]))
    outer = section_wires(dict(options, hollow=False))[0]
    outer.Placement = section_frame(start, tangent, up)
    try:
        spine = curves.Path(run.Edges, start_near=start)
        plain = dict(sweeping.DEFAULTS)
        sweeping.check_bends([Part.Face(outer)], spine, plain, 0.0)
    except sweeping.SweepError:
        raise PrimitiveError(
            tr("The path bends tighter than the pipe is thick, so the pipe would run through "
            "itself. Make the section smaller or the bend wider.")
        )
    except curves.CurveError:
        pass  # (the sweep itself says what is wrong with the path)


@stood.asked_for("feature")
def build(path, options, feature=None, name="Pipe", body=None):
    """Create the pipe, or rebuild `feature`. `body`: where it goes when the path has no
    body of its own. Returns the step."""
    options = with_defaults(options)
    check(options)
    path = check_path(path)
    check_bends(path, options)
    src = primitives.work_body(source_body(path) or body, options, path[0][0].Document)
    if src is None:
        raise PrimitiveError(tr("The path must belong to a body. Use Create Sketch first."))
    if feature is not None and any(obj is feature for obj, _ in path):
        raise PrimitiveError(tr("The pipe cannot follow its own edges. Pick other edges."))
    try:
        tool_shape(path, options)
    except FoldError:
        raise  # (before anything is made)
    except Exception:
        pass  # (the step itself says what is wrong)
    src, found, options = primitives.bodies_for(
        feature, src, options, lambda: tool_shape(path, options), META, "pipe"
    )
    if options["operation"] == "join" and found is None:
        try:
            tool = tool_shape(path, options)
        except Exception:
            tool = None
        if primitives.joins_nothing(src, feature, tool):
            options = dict(options, operation="new_body")  # Fusion: a new body, not a lump
    operation = options["operation"]
    # Fission 180's own step does every operation: a pipe that is one stays one (swapping
    # the step for another kind is refused once later steps use it).
    own = needs_own_step(path, options) or (feature is not None and feature.TypeId == FP_TYPE)
    tid = type_id(operation, own)

    def setup(new):
        if tid == FP_TYPE:
            PipeFeature(new)
            _attach_view_provider(new)
        primitives.mark_type(new, KIND)

    def update(step, target):
        _update(step, target, path, options)

    return primitives.build_step(
        feature, src, operation, tid, name, update, setup, prop=META, participants=found
    )


def _helper(body, feature, old, cls, type_name, role):
    for helper in list(old):
        if isinstance(getattr(helper, "Proxy", None), cls):
            old.remove(helper)
            return helper
    obj = primitives.insert_helper(body, feature, "Part::Part2DObjectPython", type_name, role)
    cls(obj)
    return obj


def _update(feature, body, path, options):
    meta = primitives.load_meta(feature, META)
    doc = feature.Document
    old_names = list(meta.get("helpers", []))
    old = [doc.getObject(n) for n in old_names]
    old = [h for h in old if h is not None]
    spine = _helper(body, feature, old, PipePath, "PipePath", PATH_ROLE)
    section = _helper(body, feature, old, PipeSection, "PipeSection", SECTION_ROLE)
    helpers = [spine, section]
    primitives.drop_helpers(doc, old_names, {h.Name for h in helpers})
    spine.Label = "%s path" % feature.Label
    section.Label = "%s section" % feature.Label
    grouped, order = {}, []
    for obj, sub in path:
        if obj.Name not in grouped:
            grouped[obj.Name] = (obj, [])
            order.append(obj.Name)
        grouped[obj.Name][1].append(sub)
    links = [(grouped[n][0], tuple(grouped[n][1])) for n in order]
    if [(o.Name, tuple(s)) for o, s in spine.Edges] != [(o.Name, s) for o, s in links]:
        spine.Edges = links
    primitives.let_go(meta, options, spine, ("Distance",))
    if abs(spine.Distance - float(options["distance"])) > 1e-12:
        spine.Distance = float(options["distance"])
    if section.Path is not None:
        section.Path = None  # a pipe made before: it reads the edges now (path_run)
    if [(o.Name, tuple(s)) for o, s in section.Edges] != [(o.Name, s) for o, s in links]:
        section.Edges = links
    if section.Section != options["section"]:
        section.Section = options["section"]
    primitives.let_go(meta, options, section, ("SectionSize", "Thickness"))
    for prop, value in (
        ("SectionSize", float(options["section_size"])),
        ("Thickness", float(options["thickness"])),
    ):
        if abs(getattr(section, prop).Value - value) > 1e-12:
            setattr(section, prop, value)
    if section.Hollow != bool(options["hollow"]):
        section.Hollow = bool(options["hollow"])
    for helper in helpers:
        primitives.hide(helper)
    spine.recompute()
    section.recompute()
    if "Invalid" in list(spine.State) or spine.Shape.isNull():
        raise PrimitiveError(known_text(spine.getStatusString()) or tr("The path cannot be followed."))
    if feature.TypeId == FP_TYPE:
        if feature.Spine is not spine:
            feature.Spine = spine
        if feature.Profile is not section:
            feature.Profile = section
        if feature.Operation != options["operation"]:
            feature.Operation = options["operation"]
    else:
        if feature.Spine is None or feature.Spine[0] is not spine:
            feature.Spine = (spine, [])
        if feature.Profile is None or feature.Profile[0] is not section:
            feature.Profile = (section, [""])
        if feature.Mode != "Standard":
            feature.Mode = "Standard"
        if feature.Transition != CORNERS:
            feature.Transition = CORNERS
        if not feature.Refine:
            feature.Refine = True
    meta.update(
        {
            "v": 1,
            "kind": "pipe",
            "path": [[obj.Name, sub] for obj, sub in path],
            "options": {k: v for k, v in options.items() if k != "expressions"},
            "formulas": {k: v for k, v in (options.get("expressions") or {}).items() if v},
            "helpers": [h.Name for h in helpers],
        }
    )
    primitives.save_meta(feature, meta, META)
    formulas = options.get("expressions") or {}
    primitives.set_formulas(
        [
            (section, "SectionSize", formulas.get("section_size", "")),
            (section, "Thickness", formulas.get("thickness", "") if options["hollow"] else ""),
            (spine, "Distance", formulas.get("distance", "")),
        ]
    )


def hide_sketches(path):
    """Fusion hides a sketch once a feature uses it."""
    if not App.GuiUp:
        return
    for obj, _ in path:
        if obj.isDerivedFrom("Sketcher::SketchObject"):
            try:
                obj.ViewObject.Visibility = False
            except Exception:
                pass


# -- reading back ----------------------------------------------------------------------------------------
def read(feature):
    """(path, options) of an existing pipe, as the dialog shows them."""
    meta = primitives.load_meta(feature, META)
    options = with_defaults(meta.get("options", {}))
    path = []
    for name, sub in meta.get("path", []):
        obj = feature.Document.getObject(name)
        if obj is not None:
            path.append((obj, sub))
    if feature.TypeId == FP_TYPE:
        options["operation"] = getattr(feature, "Operation", "") or "intersect"
    elif feature.TypeId == "PartDesign::SubtractivePipe":
        options["operation"] = "cut"
    else:
        saved = meta.get("options", {}).get("operation")
        options["operation"] = saved if saved in ("new_body", "new_component") else "join"
    # The values as they are now (a parameter may drive them), not as last typed.
    section = spine = None
    for name in meta.get("helpers", []):
        helper = feature.Document.getObject(name)
        if helper is not None and isinstance(getattr(helper, "Proxy", None), PipeSection):
            section = helper
        elif helper is not None and isinstance(getattr(helper, "Proxy", None), PipePath):
            spine = helper
            options["distance"] = float(helper.Distance)
    options["expressions"] = {}
    if section is not None:
        options["section_size"] = section.SectionSize.Value
        options["thickness"] = section.Thickness.Value
        # (each size has a property of its own: its formula as it is now, also one given in
        # Change Parameters)
        from . import preview

        for holder, prop, key in (
            (section, "SectionSize", "section_size"),
            (section, "Thickness", "thickness"),
            (spine, "Distance", "distance"),
        ):
            text = preview.formula_of(holder, prop) if holder is not None else ""
            if text:
                options["expressions"][key] = text
    return path, options


def size_holders(feature):
    """The hidden section and path that keep the pipe's sizes (Change Parameters)."""
    if not is_ours(feature):
        return []
    found = [
        feature.Document.getObject(name)
        for name in primitives.load_meta(feature, META).get("helpers", [])
    ]
    kinds = (PipeSection, PipePath)
    held = [h for h in found if h is not None and isinstance(getattr(h, "Proxy", None), kinds)]
    return sorted(held, key=lambda h: isinstance(h.Proxy, PipePath))


def is_ours(feature):
    return is_pipe(feature) and bool(primitives.load_meta(feature, META).get("path"))


def make(path, options, name="Pipe"):
    return build(path, options, name=name)


def update(feature, path=None, options=None):
    old_path, old_options = read(feature)
    merged = dict(old_options)
    merged.update(options or {})
    return build(path if path is not None else old_path, merged, feature=feature)


def remove(feature):
    body = owner_body(feature)
    primitives.remove_step(feature, keep_body=False, prop=META)
    primitives.show_tip(body)


def _check_folds(edges, start, section):
    """Refuse a path that bends tighter than the pipe is thick: its inside would run back
    through itself (sweep.check_folds)."""
    from . import curves, sweep as sweep_core

    try:
        spine = curves.Path(edges, start_near=start)
        wires = section.Wires[:1]
    except Exception:
        return  # (the pipe's own checks speak)
    try:
        sweep_core.check_folds(spine, wires)
    except sweep_core.SweepError as exc:
        sizes = dict(zip(("radius", "reach"), re.findall(r"([\d.]+) mm", str(exc))))
        error = FoldError(
            tr("The path bends tighter than the pipe is wide: its radius is {radius} mm there and the pipe "
            "reaches {reach} mm to the inside of the bend, so the pipe would run through itself. Make the "
            "bend rounder or the pipe smaller.", **sizes)
        )
        error.of_a_step = tr(
            "The path bends tighter than the pipe is wide: its radius is {radius} mm there and the pipe "
            "reaches {reach} mm to the inside of the bend, so the pipe now runs through itself. Make the "
            "bend rounder or the pipe smaller.", **sizes
        )
        raise error


def folded(feature):
    """Why a pipe that is there runs through itself now, or "": its path was made tighter, or
    the pipe thicker by a parameter, in an earlier step (sweep.folded says the rest)."""
    spine, section = feature.Spine, feature.Profile
    spine = spine[0] if isinstance(spine, (tuple, list)) else spine
    section = section[0] if isinstance(section, (tuple, list)) else section
    if spine is None or section is None or not hasattr(spine, "Start"):
        return ""
    try:
        _check_folds(list(spine.Shape.Edges), spine.Start, section.Shape)
    except FoldError as exc:
        return exc.of_a_step
    except Exception:
        return ""  # (what else is wrong is the step's own error)
    return ""


def tool_shape(path, options):
    """The pipe's solid in global coordinates (for picking the operation)."""
    options = with_defaults(options)
    check(options)
    edges = [_global_edge(obj, sub) for obj, sub in check_path(path)]
    wire, start, tangent, reverse = ordered_path(edges)
    up = up_vector(tangent, sketch_normal([o for o, _ in path]), wire)
    run = trim(wire, start, reverse, float(options["distance"]))
    import Part

    section = Part.Compound(section_wires(options))
    section.Placement = section_frame(start, tangent, up)
    _check_folds(list(run.Edges), start, section)
    return sweep(run, section)


def path_length(path):
    edges = [_global_edge(obj, sub) for obj, sub in path]
    return sum(e.Length for e in edges)


def path_points(path, options=None, count=64):
    """(points along the whole path from its start, the point where the pipe ends), global."""
    edges = [_global_edge(obj, sub) for obj, sub in path]
    wire, start, tangent, reverse = ordered_path(edges)
    full = trim(wire, start, reverse, 1.0)
    points = _points_from(full, start, count)
    end = None
    if options is not None:
        run = trim(wire, start, reverse, float(with_defaults(options)["distance"]))
        end = _points_from(run, start, 2)[-1]
    return points, end, start, tangent


def _points_from(wire, start, count):
    """Points along a wire from the end at `start`."""
    pts = wire.discretize(max(2, count))
    if (pts[0] - start).Length > (pts[-1] - start).Length:
        pts = list(reversed(pts))
    return pts
