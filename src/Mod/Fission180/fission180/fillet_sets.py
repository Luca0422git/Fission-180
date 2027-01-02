# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's own Fillet / Chamfer step, for what FreeCAD's PartDesign::Fillet / Chamfer cannot
hold (one constant size for every edge): several selection sets with their own size (Fusion's
"+" rows), Chord Length and Variable radius, Tangent Chain off, Rule Fillet, Full Round
Fillet, and chamfer sets. No Qt: the dialog (fillet_ui.py) and the golden-model builder use it.

A plain fillet / chamfer (one row, one constant size, Tangent Chain on) stays FreeCAD's
feature (blend.py), so Press Pull and the parameters table keep editing it; the dialog
swaps the step for this one the moment an option needs it.

The step: a PartDesign::FeaturePython with Fission180Type "FilletSets" / "ChamferSets":
  Picks          the picked edges / faces of every row, in row order (one link, so FreeCAD
                 and picks.py keep them through edits). Rule Fillet: the faces of the first
                 box; Full Round: side face, centre face, side face of each row
  Picks2         Rule Fillet, Between Faces/Features: the faces of the second box
  RuleFeatures, RuleFeatures2   Rule Fillet: whole steps picked in the two boxes
  Fission180Blend  the settings (fillet_core: rows, types, rule, corner...), JSON
  Size<i>        row i's radius / chord length / distance (a parameter can drive it)
  SizeB<i>, Angle<i>   chamfer row i's second distance / angle
  Refine         merge faces that end up in one plane

How it is built (OpenCASCADE through FreeCAD's Python API):
  * one BRepFilletAPI_MakeFillet run with a radius per edge: FreeCAD's Python makeFillet
    takes one radius for all edges, so a radius per edge goes through a Part::Fillet in a
    throw-away hidden document (kernel()); likewise Part::Chamfer for chamfer rows;
  * Chord Length: the radius that gives that chord at each end of each edge;
  * Variable: the edge (with its tangent chain) is cut at the radius points by a vertex
    (generalFuse), each piece gets its two end radii, and OpenCASCADE runs one smooth
    law through them;
  * Tangent Chain off: OpenCASCADE always rounds the whole tangent chain. The material it
    removes along the chain edges that were not picked is put back (cut at the corner where
    the picked edge meets them);
  * Full Round of a rib (others: full_round.py): the slab under the centre face, minus a cylinder of half the width between
    the side faces, is cut away;
  * Rule Fillet: the edges are found again from the faces / steps at every compute, so an
    edit that adds edges to them gets those rounded too (Fusion's "rule").
"""

import contextlib
import copy
import json
import math
import re

import FreeCAD as App

from . import blend, blend_beside, bodies, fillet_core as core
from . import kernel_blend, merge_faces
from .i18n import tjoin, tr

TYPE = "PartDesign::FeaturePython"
EQUAL = 1e-9  # mm: an Asymmetric set's two distances this close are one (_swept)
FISSION180_TYPES = {"fillet": "FilletSets", "chamfer": "ChamferSets"}
KIND_BY_TYPE = {v: k for k, v in FISSION180_TYPES.items()}
SPEC = "Fission180Blend"
WHOLE_SETS = "Fission180SetsAsBuilt"  # {number of a set: what it remembers of itself}: set_notes()
TOL = 1e-6


def kind_of(obj):
    """ "fillet" / "chamfer" for a Fission 180 fillet step, else None."""
    return KIND_BY_TYPE.get(bodies.kind(obj))


def is_sets(obj):
    return kind_of(obj) is not None


def _error(exc):
    return blend.BlendError(str(exc))


class KernelError(blend.BlendError):
    """OpenCASCADE could not build the blend (its own words; compute() says which set)."""


# -- the kernel ----------------------------------------------------------------------------
@contextlib.contextmanager
def _scratch(type_id):
    """A Part::Fillet / Part::Chamfer in a hidden throw-away document (FreeCAD's only Python
    route to a size per edge). The document is closed again at once; the design that was
    active stays active."""
    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    doc = App.newDocument("Fission180Kernel", "kernel", True, True)
    try:
        # FreeCAD writes a hidden document's units into the active design at every property
        # change in it (report bug 2: "units go back to mm after some Chamfer OKs"): with
        # the design's own units there is nothing to carry over
        same_units(doc, active)
        # No undo here: a dialog's undo step is the application's active transaction, and a
        # document that joined it and was closed ended it (the dialog's step was committed
        # half-way, its Cancel / Ctrl+Z then left a "Delete" step behind)
        doc.UndoMode = 0
        # Element names in plain text (not as references into this document's string table,
        # which goes away with it): renamed() makes them the part's own (see there)
        doc.UseHasher = False
        base = doc.addObject("Part::Feature", "Base")
        feature = doc.addObject(type_id, "Blend")
        feature.Base = base
        yield base, feature
    finally:
        try:
            App.closeDocument(doc.Name)
        except Exception:
            pass
        if (
            active
            and active in App.listDocuments()
            and (App.ActiveDocument is None or App.ActiveDocument.Name != active)
        ):
            try:
                App.setActiveDocument(active)
            except Exception:
                pass


def same_units(scratch, design_name):
    """Give a throw-away document the units of the design it works for (see _scratch)."""
    try:
        design = App.getDocument(design_name) if design_name else None
        if design is not None:
            from . import design_units

            design_units.same_units(scratch, design)
    except Exception:
        pass


def renamed(shape, scratch_tag, tag):
    """The throw-away document's result with element names of the part's own: they are
    built from the input's names plus the tag of the throw-away input object (a number that
    changes at every compute, so a step after this one would lose its edge every time).
    That tag is replaced by `tag`, the input shape's own, as FreeCAD's makeFillet names a
    result: stable, and FreeCAD still follows the history of every element."""
    import re

    out = shape.copy()
    try:
        names = dict(shape.ElementMap)
        if tag and names:
            pattern = re.compile(re.escape(":H%x" % scratch_tag) + r"(?=[,:;]|$)")
            mapping = {pattern.sub(":H%x" % tag, k): v for k, v in names.items()}
            out.ElementMap = {}
            out.ElementMap = mapping
        else:
            out.ElementMap = {}  # no names rather than names that change every time
        out.Tag = 0
    except Exception:
        pass
    return out


def kernel(kind, shape, items, tag=None):
    """`shape` blended along each (edge index, size 1, size 2) of `items`: in one OpenCASCADE
    run (kernel_once), and when that fails by another route that gives the same solid
    (fillet_robust.retry: through a modeled thread, on the refined part, group by group).
    Raises KernelError (fillet_robust.Refused, which names the edges in the way when they
    were found)."""
    from . import fillet_robust

    fillet_robust.reset()
    broken = None
    try:
        early = fillet_robust.first(kind, shape, items, tag, kernel_once) if items else None
        if early is not None:
            return early
        try:
            result = kernel_once(kind, shape, items, tag)
            # (sound: also that it stays where a blend of these edges can be: strays)
            if fillet_robust.sound(result, shape, kind, items):
                return result
            # OpenCASCADE also "succeeds" with a solid that is not one (open, or its faces
            # crossing: the Tensegrity's 40 mm chamfer): that is a failure like any other
            broken = result
            exc = KernelError("command not done")  # no-tr
        except KernelError as error:
            if not items:
                raise
            exc = error
        return fillet_robust.retry(kind, shape, items, tag, kernel_once, exc)
    except fillet_robust.Refused as refused:
        if broken is not None and len(broken.Solids) > max(1, len(shape.Solids)):
            return broken  # in pieces: compute() says so
        raise _refusal(kind, shape, items, refused)


def _refusal(kind, shape, items, refused):
    from . import fillet_robust

    error = KernelError(str(refused))
    error.way = fillet_robust.in_the_way(shape, refused.blockers, len(items), kind, refused.why)
    if refused.why in ("tangent", "nowhere"):  # no size would do: its own words, not "too big"
        error.instead = fillet_robust.refusal_text(shape, refused, len(items), kind, "")
    return error


_FAILED = []  # (shape, kind, items, message): the kernel's last few refused runs, newest first
_KEEP_FAILED = 16


DEAD = 1e-6  # mm: this near to an arc's own radius


def dead(shape, items):
    """True when a fillet of `items` is of the very radius of an arc it runs along, on the side of the arc's axis, and
    the arc ends at a sharp corner. The ball that rolls along the edge then turns on the spot, and OpenCASCADE refuses
    or crashes, and FreeCAD with it on Linux: of some 600 such rounds on made-up parts (all fit 0.001 mm smaller) 2
    were built. A whole circle and an arc that runs on smoothly (a slot's end) are fine at that size.
    """
    from . import edge_kind

    info, seen = None, set()
    for index, a, b in items:
        if abs(a - b) > DEAD:
            continue
        info = info or blend.info_of(shape)
        name = "Edge%d" % index
        if name in seen or not info.sharp(name):
            continue
        chain = {one: blend.element(shape, one) for one in info.chain(name)}
        seen.update(chain)
        for one, edge in chain.items():
            if edge_kind.type_id(edge) != "Part::GeomCircle" or abs(edge.Curve.Radius - a) > DEAD:
                continue
            if edge.isClosed() or not _ball_on_axis(info, one, edge, a):
                continue
            on = [v for other in chain if other != one for v in chain[other].Vertexes]
            if any(
                _stops_dead(info, one, edge, v)
                for v in edge.Vertexes
                if not any(v.isSame(w) for w in on)
            ):
                return True
    return False


def _stops_dead(info, name, arc, vertex):
    """True unless the walls at the arc's end lean: flat, and off its axis (the ball does not turn on their edge)."""
    own = info.faces_of(name)
    for face in info.faces_at(vertex):
        if any(face.isSame(f) for f in own):
            continue
        surface = face.Surface
        if surface.TypeId != "Part::GeomPlane":
            return True
        if abs((arc.Curve.Center - surface.Position).dot(surface.Axis)) < DEAD:
            return True
    return False


def _ball_on_axis(info, name, edge, radius):
    """True when a ball of `radius` rolling along the arc `edge` touches its round wall from the axis' side, and its flat
    face at the axis itself (a cone in the flat face's place: along a whole circle, which is fine).
    """
    middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
    faces = {face.Surface.TypeId: face for face in info.faces_of(name)}
    wall = faces.get("Part::GeomCylinder")
    if wall is None or "Part::GeomPlane" not in faces or abs(wall.Surface.Radius - radius) > DEAD:
        return False
    away = wall.normalAt(*wall.Surface.parameter(middle)).dot(middle - edge.Curve.Center) > 0
    return away == bool(info.frame(name)["convex"])


def _failed_before(kind, shape, items):
    """The words of this very run's refusal a moment ago, or None. A refused run can take the
    kernel seconds (11 s on one part), and a dialog asks for the same blend for its check, its
    preview and the step it makes (with another tag, which only names faces: not part of the
    key). One that never works (dead) is not asked for at all."""
    for i, (known, known_kind, known_items, message) in enumerate(_FAILED):
        try:
            if known_kind == kind and known_items == items and known.isSame(shape):
                _FAILED.insert(0, _FAILED.pop(i))
                return message
        except Exception:
            continue
    try:
        if kind == "fillet" and dead(shape, items):
            return "command not done"  # no-tr
    except Exception:
        pass  # (it cannot be told: the kernel is asked)
    return None


def kernel_once(kind, shape, items, tag=None):
    """`shape` blended along each (edge index, size 1, size 2) of `items` in one OpenCASCADE
    run. Fillet: radius 1 at the edge's first vertex, radius 2 at its last (a straight law in
    between, smoothed through every edge). Chamfer: distance 1 on the edge's first face,
    distance 2 on the other. Raises blend.BlendError. A run refused a moment ago is refused
    again at once (_failed_before)."""
    if not items:
        raise blend.BlendError(
            tr("Select the edges to round.") if kind == "fillet" else tr("Select the edges to chamfer.")
        )
    key = tuple((int(i), round(float(a), 12), round(float(b), 12)) for i, a, b in items)
    message = _failed_before(kind, shape, key)
    if message is not None:
        raise KernelError(message)

    def work():
        with kernel_blend.whole(shape):
            return _kernel_once(kind, shape, items, tag)

    try:
        return blend_beside.made(kind, shape, items, work)
    except KernelError as exc:
        _FAILED.insert(0, (shape, kind, key, str(exc) or "command not done"))  # no-tr
        del _FAILED[_KEEP_FAILED:]
        raise


def _kernel_once(kind, shape, items, tag=None):
    sizes = {(round(a, 12), round(b, 12)) for _i, a, b in items}
    every = shape.Edges  # (FreeCAD builds this list anew at every `shape.Edges`)
    edges = [every[i - 1] for i, _a, _b in items]
    try:
        if len(sizes) == 1:
            a, b = items[0][1], items[0][2]
            if kind == "fillet":
                result = (
                    shape.makeFillet(a, b, edges)
                    if abs(a - b) > 1e-12
                    else (shape.makeFillet(a, edges))
                )
            else:
                result = (
                    shape.makeChamfer(a, b, edges)
                    if abs(a - b) > 1e-12
                    else (shape.makeChamfer(a, edges))
                )
        else:
            type_id = "Part::Fillet" if kind == "fillet" else "Part::Chamfer"
            with blend.quiet(), _scratch(type_id) as (base, feature):
                base.Shape = shape
                feature.Edges = [(int(i), float(a), float(b)) for i, a, b in items]
                feature.recompute()
                state = list(feature.State)
                if "Invalid" in state or "Error" in state or feature.Shape.isNull():
                    raise KernelError(feature.getStatusString() or "command not done")  # no-tr
                import Part

                result = renamed(Part.Shape(feature.Shape), base.ID, tag or shape.Tag)
    except blend.BlendError as exc:
        raise KernelError(str(exc))
    except Exception as exc:
        raise KernelError(str(exc) or "command not done")  # no-tr
    if result is None or result.isNull() or not result.Solids:
        raise KernelError("command not done")  # no-tr
    from . import blend_seam

    return blend_seam.mended(result, shape)


# -- edges and their faces ------------------------------------------------------------------
def _index(name):
    """1 for "Edge1" / "Face1"."""
    return int(name[4:])


def turn_at(info, name, parameter):
    """The angle (radians) the normals of an edge's two faces turn by at `parameter` of the
    edge (90 degrees on a box edge), and the corner's material angle (gamma), or None."""
    edge = blend.element(info.shape, name)
    faces = info.faces_of(name)
    if edge is None or len(faces) != 2:
        return None
    point = edge.valueAt(parameter)
    normals = []
    for face in faces:
        try:
            u, v = face.Surface.parameter(point)
            normal = face.normalAt(u, v)
        except Exception:
            return None
        if normal.Length < TOL:
            return None
        normal.normalize()
        normals.append(normal)
    turn = normals[0].getAngle(normals[1])
    return turn, math.pi - turn


class _Vertices:
    """Ids for the end points of a set's edges: points within 1e-6 mm are one vertex."""

    def __init__(self):
        self.points = []

    def of(self, point, add=True):
        for i, known in enumerate(self.points):
            if (known - point).Length < 1e-6:
                return i
        if not add:
            return None
        self.points.append(point)
        return len(self.points) - 1


def set_edges(info, refs, chain=True):
    """The edges a Variable / Asymmetric set rounds: its picked edges (faces: their sharp
    edges) in the order they were picked, then the edges tangent to them (Tangent Chain on)."""
    names = list(blend.blended_edges(info, refs))
    if chain:
        for name in list(names):
            for member in info.chain(name):
                if member not in names:
                    names.append(member)
    return names


def _end_points(edge):
    return edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)


class Layout:
    """A Variable set's edges as runs (fillet_core.runs: edges that follow on end to end,
    as far as a free end or a fork): `names`, `shapes` (the edges), `runs`, `smooth` (ids of
    vertices where two of the set's edges go on smoothly), `vertices` (_Vertices)."""

    def __init__(self, info, refs, chain=True):
        self.names = set_edges(info, refs, chain)
        self.shapes = [blend.element(info.shape, n) for n in self.names]
        if any(e is None for e in self.shapes):
            raise core.SetError(tr("An edge of this set no longer exists. Pick it again."))
        self.vertices = _Vertices()
        data, ends = [], []
        for edge in self.shapes:
            a, b = _end_points(edge)
            ids = (self.vertices.of(a), self.vertices.of(b))
            ends.append(ids)
            data.append((ids[0], ids[1], edge.Length))
        self.runs = core.runs(data)
        self.smooth = set()
        meeting = {}
        for i, ids in enumerate(ends):
            for k, vertex in enumerate(ids):
                meeting.setdefault(vertex, []).append((i, k))
        for vertex, around in meeting.items():
            if len(around) != 2:
                continue
            tangents = []
            for i, k in around:
                edge = self.shapes[i]
                t = edge.tangentAt(edge.LastParameter if k else edge.FirstParameter)
                if t.Length < TOL:
                    break
                t.normalize()
                tangents.append(t)
            if len(tangents) == 2 and abs(tangents[0].dot(tangents[1])) > math.cos(
                math.radians(1.0)
            ):
                self.smooth.add(vertex)

    def edges_of(self, run):
        """[(name, edge, reversed)] of run `run` in its order."""
        return [(self.names[i], self.shapes[i], rev) for i, rev in self.runs[run]["edges"]]


def split_at(shape, points):
    """`shape` with a vertex put into its edges at `points` (no face changes)."""
    import Part

    if not points:
        return shape
    pieces = shape.generalFuse([Part.Vertex(p) for p in points])[0]
    solids = pieces.Solids
    if not solids:
        raise blend.BlendError(tr("The edge could not be cut at the radius points."))
    return solids[0] if len(solids) == 1 else Part.makeCompound(solids)


def _edge_on(shape, start, end, middle, every=None):
    """Index of the edge of `shape` running between `start` and `end` through `middle`,
    and True if it runs the other way; (None, False) if there is none. `every`: shape.Edges
    when the caller has listed them already (FreeCAD builds the list anew at every read)."""
    import Part

    probe = Part.Vertex(middle)
    for i, edge in enumerate(shape.Edges if every is None else every, start=1):
        a = edge.valueAt(edge.FirstParameter)
        b = edge.valueAt(edge.LastParameter)
        if (a - start).Length < 1e-5 and (b - end).Length < 1e-5:
            flipped = False
        elif (a - end).Length < 1e-5 and (b - start).Length < 1e-5:
            flipped = True
        else:
            continue
        try:
            if edge.distToShape(probe)[0] < 1e-5:
                return i, flipped
        except Exception:
            continue
    return None, False


def _point_on(edge, reversed_, fraction):
    """The point `fraction` of the way along `edge` from its chain-start end."""
    length = edge.Length
    along = (1.0 - fraction) * length if reversed_ else fraction * length
    try:
        parameter = edge.getParameterByLength(min(max(along, 0.0), length))
    except Exception:
        t0, t1 = edge.FirstParameter, edge.LastParameter
        parameter = t0 + (t1 - t0) * (along / length if length > TOL else 0.0)
    return edge.valueAt(parameter)


# -- the rows -------------------------------------------------------------------------------
def _expand(info, refs, chain=True):
    """Edge names a row's picks round (faces: their sharp edges), with their tangent chains
    when `chain` is set (OpenCASCADE rounds those anyway: each gets its size explicitly)."""
    names = blend.blended_edges(info, refs)
    if not chain:
        return names
    out = []
    for name in names:
        for member in info.chain(name):
            if member not in out:
                out.append(member)
    return out


def distances(row):
    """(Distance 1, Distance 2) of an Asymmetric row (Distance 2 is Distance 1 when the row
    has none: a row the dialog makes always has both)."""
    d1 = float(row.get("distance", 1.0))
    return d1, float(row.get("distance2", d1))


def _swept(row):
    """True for a row whose rounds are swept from their cross-section
    (fillet_section.asymmetric): Asymmetric with two different distances. With equal
    distances the Asymmetric round is the circular round of radius d tan(gamma / 2) (radius
    d on a 90 degree edge, fillet_core.conic): it is built as a Constant row is, by
    OpenCASCADE's own fillet, spherical corners, Tangent Chain off and all (the verifier,
    2026-12-16: 2 / 2 on a box's 12 edges was refused where Constant 2 builds)."""
    if row.get("radius_type") != "asymmetric":
        return False
    d1, d2 = distances(row)
    return abs(d1 - d2) > EQUAL


def _own_law(row):
    """True for a row _claims leaves alone: Variable and swept Asymmetric rows build their
    edges on their own."""
    return row.get("radius_type") == "variable" or _swept(row)


def _edge_item(info, row, name):
    """(edge index, r1, r2) of edge `name` in a Constant, Chord Length or equal-distance
    Asymmetric row: its radius at its first and last vertex."""
    rtype = row.get("radius_type", "constant")
    if rtype == "constant":
        r = float(row.get("radius", 1.0))
        if r <= 0:
            raise core.SetError(tr("The radius must be more than 0 mm."))
        return _index(name), r, r
    if rtype in ("chord", "asymmetric"):
        if rtype == "chord":
            size = float(row.get("chord", 1.0))
        else:
            size = distances(row)[0]
            if size <= 0:
                raise core.SetError(tr("A distance must be more than 0 mm."))
        edge = blend.element(info.shape, name)
        ends = []
        for t in (edge.FirstParameter, edge.LastParameter):
            found = turn_at(info, name, t)
            if found is None:
                raise core.SetError(tr("An edge of this set has no corner to round."))
            if rtype == "chord":
                ends.append(core.chord_radius(size, found[0]))
            else:
                # the round that meets each face `size` from the edge: d tan(gamma / 2)
                ends.append(core.equal_distance_radius(size, found[1]))
        return _index(name), ends[0], ends[1]
    raise core.SetError("unknown radius type %r" % (rtype,))  # no-tr


def _claims(info, rows, groups, taken):
    """[(edge name, row index, wanted)] of the Constant / Chord Length rows: first every
    edge picked on its own, then the edges of picked faces (an edge picked by itself beats a
    face that has it, whatever the order of the sets), then the edges tangent to them: those
    of a set with Tangent Chain on are rounded with it (wanted), those of a set with it off
    only get a size for OpenCASCADE (which rounds the whole chain) and are put back
    afterwards (_local). Otherwise an edge goes to the first set that claims it."""
    claimed, out = set(taken), []

    def claim(name, i, wanted):
        if name not in claimed:
            claimed.add(name)
            out.append((name, i, wanted))

    usable = [
        (i, row, refs)
        for i, (row, refs) in enumerate(zip(rows, groups))
        if refs and not _own_law(row)
    ]
    for faces in (False, True):
        for i, _row, refs in usable:
            picked = [ref for ref in refs if ref.startswith("Face") == faces]
            for name in blend.blended_edges(info, picked):
                claim(name, i, True)
    for chained in (True, False):
        for i, row, refs in usable:
            if bool(row.get("tangent_chain", True)) != chained:
                continue
            for name in blend.blended_edges(info, refs):
                for member in info.chain(name):
                    claim(member, i, chained)
    return out


def variable_laws(info, row, refs, chain=True):
    """(Layout, [law per run]) of a Variable row (fillet_core.run_laws; laws_kept for one that goes on
    without an edge that is gone). Raises SetError."""
    layout = Layout(info, refs, chain)
    if not layout.names:
        raise core.SetError(tr("Select the edges to round."))
    sizes = (row.get("start", 1.0), row.get("end", 1.0), [list(p) for p in row.get("points", [])])
    kept = _kept(row, refs, "picks")
    if kept:
        named = zip(refs, kept)
        mine = {layout.names.index(ref): one for ref, one in named if ref in layout.names}
        layout.runs, laws = core.laws_kept(*sizes, row["was"], mine, layout.runs, layout.smooth)
    else:
        laws = core.run_laws(*sizes, layout.runs, layout.smooth)
    return layout, laws


# -- a set that goes on without an edge that is gone (some_picks.py) --------------------------
def _kept(row, refs, what):
    """[what the set remembers of each of `refs`] of a set that goes on without some of its edges,
    else None. `what`: "picks" (Variable) or "sides" (Asymmetric)."""
    notes, here = (row.get("was") or {}).get(what), row.get("here") or []
    if not notes:
        return None
    if len(here) != len(refs) or any(i >= len(notes) for i in here):
        raise core.SetError(tr("This set lost one of its edges. Edit it and pick its edges again."))
    return [notes[i] for i in here]


def set_notes(info, spec, groups):
    """{number of the set: {"runs", "picks"} or {"sides"}} of the Variable and Asymmetric sets of a step
    that has just been built: what says how its other edges go on when one of them is gone."""
    out = {}
    for i, (row, refs) in enumerate(zip(spec.get("sets", []), groups)):
        rtype, chain = row.get("radius_type"), bool(row.get("tangent_chain", True))
        if rtype not in ("variable", "asymmetric") or len(refs) < 2 or row.get("was"):
            continue
        if list(blend.blended_edges(info, refs)) != list(refs):
            continue  # (a picked face: all its edges, as many as there are)
        if rtype == "variable":
            out[str(i)] = core.runs_note(Layout(info, refs, chain).runs, len(refs))
            continue
        flip = bool(row.get("flip"))
        faces, sides = asymmetric_faces(info, refs, chain, flip), []
        for name in refs:
            frame = info.frame(name)
            one = 0 if faces[name].isSame(frame["faces"][0]) else 1
            usual = one == blend.reference_face(info, name, flip)
            normals = [[round(x, 4) for x in frame["normals"][k]] for k in (one, 1 - one)]
            sides.append([usual] + normals)
        out[str(i)] = {"sides": sides}
    return out


def _side_kept(info, name, flip, side):
    """Which of the two faces of an edge (0 / 1 of its frame) has Distance 1, from what the set
    remembers of it: the one that looks the way it did; when both do as well (the part was
    turned), the one it was counted from the reference face."""
    from FreeCAD import Vector

    usual, one, other = side[0], Vector(*side[1]), Vector(*side[2])
    first, second = info.frame(name)["normals"]
    better = one.dot(first) + other.dot(second) - one.dot(second) - other.dot(first)
    if abs(better) > 1e-3:
        return 0 if better > 0 else 1
    index = blend.reference_face(info, name, flip)
    return index if usual else 1 - index


def _note_sets(obj, shape, spec, refs):
    """The step was built: its Variable and Asymmetric sets are remembered as they are."""
    if spec.get("mode", "fillet") != "fillet" or spec.get("kind") == "chamfer":
        return
    groups = core.split_refs(spec, refs)
    try:
        notes = set_notes(blend.info_of(shape), spec, groups)
    except Exception:
        notes = {}
    text = json.dumps(notes, sort_keys=True) if notes else ""
    if text == getattr(obj, WHOLE_SETS, ""):
        return
    if WHOLE_SETS not in obj.PropertiesList:  # (hidden, output, no recompute)
        obj.addProperty("App::PropertyString", WHOLE_SETS, "Fission180", "Its sets as built", 28)
    setattr(obj, WHOLE_SETS, text)


def set_anew(info, spec, groups, formulas):
    """The dialog of a step was opened: a set that went on without an edge is one of the edges it has
    from now on, and nothing on the part changes by that. A Variable set keeps its runs that are whole,
    with their radius points; every other run becomes a set of its own, with the radii it has. An
    Asymmetric set is flipped when that puts Distance 1 on the side it was on. `spec`, `groups` are
    changed; `formulas`: {(row, option): text} of the step. Returns the formulas as they go on."""
    rows, picks, told = [], [], {}
    for i, (row, refs) in enumerate(zip(spec.get("sets", []), groups)):
        mine = {key[1]: text for key, text in formulas.items() if key[0] == i}
        parts = None
        if "sides" in (row.get("was") or {}):
            _flip_anew(info, row, refs)
        elif row.get("was") and refs:
            try:
                parts = _runs_anew(info, row, refs, mine)
            except core.SetError:
                pass
        if refs and parts is None and "picks" in (row.get("was") or {}):
            row["points"] = []  # (it cannot be laid out: the red step says why)
        for new, some, texts in parts or [(row, refs, mine)]:
            new.pop("was", None)
            new.pop("here", None)
            told.update({(len(rows), option): text for option, text in texts.items()})
            rows.append(dict(new, count=len(some)))
            picks.append(some)
    told.update({key: text for key, text in formulas.items() if key[0] is None})
    spec["sets"], groups[:] = rows, picks
    return told


def _flip_anew(info, row, refs):
    chain, flip = bool(row.get("tangent_chain", True)), bool(row.get("flip"))
    try:
        now = asymmetric_faces(info, refs, chain, flip, _kept(row, refs, "sides"))
        other = asymmetric_faces(info, refs, chain, not flip)
        if refs and all(now[name].isSame(other[name]) for name in now):
            row["flip"] = not flip
    except Exception:
        pass


def _runs_anew(info, row, refs, formulas):
    """[(row, its picks, {option: formula})]: set_anew of a Variable set."""
    chain, was, here = bool(row.get("tangent_chain", True)), row["was"], row["here"]
    layout, laws = variable_laws(info, row, refs, chain)
    whole, broken = [], []  # the picks of the runs that are whole; (picks, run) of the others
    for k in range(len(layout.runs)):
        names = [name for name, _edge, _rev in layout.edges_of(k)]
        mine = [ref for ref in refs if ref in names]
        old = {was["picks"][here[refs.index(ref)]][0] for ref in mine}
        every = [n for n, pick in enumerate(was["picks"]) if pick[0] in old]
        if len(old) == 1 and set(every) == {here[refs.index(ref)] for ref in mine}:
            whole += mine
        elif mine:
            broken.append((mine, k))
    out = []
    if whole:
        some = [ref for ref in refs if ref in whole]
        places = [here[refs.index(ref)] for ref in some]
        points = row.get("points", [])
        left = core.points_anew(points, was, places, Layout(info, some, chain).runs)
        new = dict(row, points=[list(points[n][:2]) + ([run] if run else []) for n, run in left])
        moved = core.moved_formulas(
            {(0, o): f for o, f in formulas.items()}, 0, [n for n, _r in left]
        )
        out.append((new, some, {option: text for (_i, option), text in moved.items()}))
    for mine, k in broken:
        some = [ref for ref in refs if ref in mine]
        law, on = list(laws[k]), [(n, bool(rev)) for n, _edge, rev in layout.edges_of(k)]
        alone = [(n, bool(rev)) for n, _edge, rev in Layout(info, some, chain).edges_of(0)]
        if alone == [(name, not rev) for name, rev in reversed(on)]:  # (it begins at its other end)
            law = [(1.0 - position, r) for position, r in reversed(law)]
        ends = {"start": round(law[0][1], 6), "end": round(law[-1][1], 6)}
        points = [[round(position, 6), round(r, 6)] for position, r in law[1:-1]]
        texts = {}
        for option, size in ends.items():
            same = [o for o in ("start", "end") if abs(float(row.get(o, 1.0)) - size) < 1e-6]
            texts.update({option: formulas[o] for o in same[:1] if o in formulas})
        out.append((dict(row, points=points, **ends), some, texts))
    return out


def variable_plan(info, row, refs, chain=True):
    """(cut points, [(start point, end point, middle point, r at start, r at end)], rest) of
    a Variable row: where its edges are cut and the radius at each piece's ends. Its edges
    (any number, connected or not) fall into runs (fillet_core.runs): connected edges are
    one run, Start Radius at its start, End Radius at its end, the radius straight with
    length between them and its radius points, one radius at every corner; an edge on its
    own is a run of its own. Each edge is cut at the radius points on it (generalFuse) and
    every piece gets the radius at its two ends: OpenCASCADE runs its law between them.
    Tangent Chain off (`chain` False): only the picked edges carry the law; `rest` are the
    other edges of their chains (OpenCASCADE rounds them anyway; they are put back
    afterwards), each with the radius of the corner it touches. Raises SetError."""
    layout, laws = variable_laws(info, row, refs, chain)
    cut_points, out = [], []
    for k, law in enumerate(laws):
        run = layout.edges_of(k)
        lengths = [edge.Length for _n, edge, _r in run]
        cuts, pieces = core.split_plan(lengths, law)
        cut_points.extend(_point_on(run[i][1], run[i][2], f) for i, f in cuts)
        bounds = layout.runs[k]["bounds"]
        for i, s0, s1, r0, r1 in pieces:
            span = bounds[i + 1] - bounds[i]
            f0 = (s0 - bounds[i]) / span if span > TOL else 0.0
            f1 = (s1 - bounds[i]) / span if span > TOL else 1.0
            fm = (f0 + f1) / 2.0
            _name, edge, rev = run[i]
            out.append(
                (
                    _point_on(edge, rev, f0),
                    _point_on(edge, rev, f1),
                    _point_on(edge, rev, fm),
                    r0,
                    r1,
                )
            )
    rest = []
    if not chain:
        start = float(row.get("start", 1.0))
        for name in layout.names:
            for member in info.chain(name):
                if member in layout.names or any(member == r[5] for r in rest):
                    continue
                edge = blend.element(info.shape, member)
                a, b = _end_points(edge)
                m = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
                ra, rb = [
                    core.vertex_radius(layout.runs, laws, layout.vertices.of(p, add=False))
                    for p in (a, b)
                ]
                ra = ra if ra is not None else (rb if rb is not None else start)
                rb = rb if rb is not None else ra
                rest.append((a, b, m, ra, rb, member))
        rest = [r[:5] for r in rest]
    return cut_points, out, rest


def _relocate(old_shape, new_shape, index, old_every=None, new_every=None):
    """Index in `new_shape` of edge `index` of `old_shape` (same ends and middle), or None.
    `old_every` / `new_every`: the shapes' Edges lists when the caller has them already."""
    edge = (old_shape.Edges if old_every is None else old_every)[index - 1]
    a, b = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
    m = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
    found, flipped = _edge_on(new_shape, a, b, m, new_every)
    return found, flipped


def _local(base, result, wanted, chains):
    """Tangent Chain off: put back the material the round took off along chain edges that
    were not picked. `wanted`: picked edges; `chains`: every edge the round ran along (edges
    of `base`). The removed material is cut where a picked edge meets an unpicked one (a
    plane square to the picked edge there), and only the pieces along picked edges stay
    removed."""
    import Part

    unwanted = [e for e in chains if not any(e.isSame(w) for w in wanted)]
    if not unwanted:
        return result
    removed = base.cut(result)
    if removed.isNull() or not removed.Solids:
        return result
    size = base.BoundBox.DiagonalLength * 2.0 + 10.0
    discs = []
    for w in wanted:
        for t in (w.FirstParameter, w.LastParameter):
            p = w.valueAt(t)
            if not any(
                (u.valueAt(u.FirstParameter) - p).Length < 1e-6
                or (u.valueAt(u.LastParameter) - p).Length < 1e-6
                for u in unwanted
            ):
                continue
            d = w.tangentAt(t)
            if d.Length < TOL:
                continue
            d.normalize()
            discs.append(Part.Face(Part.Wire(Part.Circle(p, d, size).toShape())))
    if not discs:
        return result
    pieces = removed.generalFuse(discs)[0].Solids
    keep = []
    for piece in pieces:
        center = piece.CenterOfMass
        probe = Part.Vertex(center)
        near_w = min(w.distToShape(probe)[0] for w in wanted)
        near_u = min(u.distToShape(probe)[0] for u in unwanted)
        if near_w <= near_u:
            keep.append(piece)
    if not keep:
        raise core.SetError(
            tr("With Tangent Chain off nothing of the round is left on the picked edges here.")
        )
    cutter = keep[0] if len(keep) == 1 else keep[0].multiFuse(keep[1:])
    out = base.cut(cutter)
    return out


def _round_fillet_rows(shape, spec, groups):
    """The Fillet type: every row but the Asymmetric ones in one OpenCASCADE run (a variable
    row cuts its edges at its radius points first); the Asymmetric rows' rounds, which
    OpenCASCADE cannot make (they are not circular), from their swept cross-section on the
    part before the step, cut from / added to that result (fillet_section.asymmetric)."""
    info = blend.info_of(shape)
    rows = spec.get("sets", [])
    cut_points, variable, taken = [], [], set()
    asym, square, asym_rows = [], [], []
    for i, (row, refs) in enumerate(zip(rows, groups)):
        if refs and row.get("radius_type") == "variable":
            chain = bool(row.get("tangent_chain", True))
            points, plan, rest = variable_plan(info, row, refs, chain)
            cut_points.extend(points)
            variable.append((plan, rest))
            # its edges (and their chain) belong to the variable set: other sets skip them
            for name in blend.blended_edges(info, refs):
                taken.update(info.chain(name))
        elif refs and _swept(row):
            chain = bool(row.get("tangent_chain", True))
            found, ends = asymmetric_items(info, row, refs, chain)
            known = {item[0] for item in asym}
            asym.extend(item for item in found if item[0] not in known)
            square.extend(ends)
            asym_rows.append(i)
            taken.update(set_edges(info, refs, chain))
    try:
        work = split_at(shape, cut_points) if cut_points else shape
    except Exception as exc:
        raise core.SetError(tr("The edge could not be cut at its radius points ({error}).", error=str(exc)))

    listed = []  # [(shape, its Edges)]: FreeCAD builds shape.Edges anew at every read

    def edges(of):
        for known, every in listed:
            if known is of:
                return every
        every = of.Edges
        listed.append((of, every))
        return every

    def on_work(index, a, b):
        if work is shape:
            return index, a, b
        found, flipped = _relocate(shape, work, index, edges(shape), edges(work))
        if found is None:
            raise core.SetError(tr("An edge of a set was lost cutting the variable edge."))
        return (found, b, a) if flipped else (found, a, b)

    items, chains, wanted = [], [], []
    for name, i, keep in _claims(info, rows, groups, taken):
        index, a, b = on_work(*_edge_item(info, rows[i], name))
        items.append((index, a, b))
        edge = edges(work)[index - 1]
        chains.append(edge)
        if keep:
            wanted.append(edge)
    for plan, rest in variable:
        for pieces, picked in ((plan, True), (rest, False)):
            for start, end, middle, r0, r1 in pieces:
                index, flipped = _edge_on(work, start, end, middle, edges(work))
                if index is None:
                    raise core.SetError(tr("The variable edge could not be cut at its radius points."))
                items.append((index, r1, r0) if flipped else (index, r0, r1))
                chains.append(edges(work)[index - 1])
                if picked:
                    wanted.append(edges(work)[index - 1])
    if not items:
        result = shape  # (only Asymmetric rows)
    else:
        result = kernel("fillet", work, items, tag=shape.Tag)
    if items and any(
        refs and not row.get("tangent_chain", True) and not _swept(row)
        for row, refs in zip(rows, groups)
    ):
        try:
            result = _local(work, result, wanted, chains)
        except core.SetError:
            raise
        except Exception as exc:
            raise core.SetError(
                tr("With Tangent Chain off the round could not be stopped at the tangent edges "
                "here ({error}). Turn Tangent Chain on.", error=str(exc))
            )
    if asym:
        from . import fillet_section

        built, why = fillet_section.asymmetric(shape, asym, onto=result, square=square)
        if built is None:
            if why == "failed":
                # OpenCASCADE's booleans gave no sound solid (tried fuzzy too): not a size that
                # is too big, and a search for the largest one that fits could claim a wrong
                # one (the independent verifier, 2026-12-16: "0.78 mm", where 0.9 to 1.9 failed
                # this way and 2 to 3 built)
                error = KernelError("command not done")  # no-tr
                error.instead = _asymmetric_refusal(why, asym_rows, groups)
                error.booleans = True
                raise error
            if why == "size":
                raise KernelError("command not done")  # (_with_rows names the set)  # no-tr
            raise core.SetError(_asymmetric_refusal(why, asym_rows, groups))
        result = built
    return result


def _asymmetric_refusal(why, asym_rows, groups):
    """Why an Asymmetric round cannot be built here at any size (not "too big": no search for
    the largest size that fits starts)."""
    if why == "failed":
        text = (
            tr("OpenCASCADE could not cut the Asymmetric round into the part where it meets the "
            "other rounds at these sizes: its booleans gave no sound solid (also tried with a "
            "tolerance). Change a size a little, or give the edges where they meet one set.")
        )
    elif why == "corner":
        text = (
            tr("An Asymmetric round cannot make this corner: an outside edge and an inside corner "
            "of the set meet there, or a round would have to run on into the part past the "
            "corner (rounds of two sizes at an inner corner of the outline). Give those edges "
            "a set of their own (+) with Constant or equal distances, or the same distances "
            "where they meet.")
        )
    else:
        # (what stops it, fillet_section._Piece.why / _end_words: Luca's tapered prism, whose
        # flat walls OpenCASCADE's loft makes B-spline surfaces, was told only "of another
        # kind", 2026-12-18)
        detail = getattr(why, "detail", None)
        text = tjoin(
            " ",
            [
                tr("An Asymmetric round is built from its cross-section swept along the edge: on "
                "straight edges between flat faces, and on circular edges between flat, "
                "cylindrical or conical faces round one axis, ending on flat faces."),
                tr("An edge of this set is of another kind: {reason}.", reason=detail)
                if detail
                else tr("An edge of this set is of another kind."),
                tr("Use Constant or Chord Length for it."),
            ],
        )
    filled = [i for i, g in enumerate(groups) if g]
    if len(filled) > 1 and len(asym_rows) == 1:
        return tr("Set {number}: {problem}", number=asym_rows[0] + 1, problem=text)
    return text


# -- Asymmetric ---------------------------------------------------------------------------------
def _face_name(info, face):
    """ "FaceN" of a face of info's shape (a hash lookup kept on info)."""
    index = getattr(info, "_fission180_faces", None)
    if index is None:
        index = {}
        for i, candidate in enumerate(info.faces, start=1):
            index.setdefault(blend._hash(candidate), []).append(i)
        info._fission180_faces = index
    for i in index.get(blend._hash(face), []):
        if info.faces[i - 1].isSame(face):
            return "Face%d" % i
    return blend.face_name(info.shape, face)


def asymmetric_faces(info, refs, chain=True, flip=False, kept=None):
    """{edge name: the face Distance 1 is measured on} of every edge an Asymmetric set rounds
    (Distance 2: on the other face). The first picked edge measures it on its reference face,
    as a Two Distances chamfer does (Flip: on the other); it stays on the same side along
    edges that follow on, and two separate edges on one face have it on the same face
    (fillet_core.d1_faces). `kept`: what a set that goes on without an edge that is gone remembers of
    the side of each of `refs` (set_notes)."""
    names = set_edges(info, refs, chain)
    vertices = _Vertices()
    data, faces_of = [], {}
    for name in names:
        edge = blend.element(info.shape, name)
        faces = info.faces_of(name)
        if edge is None or len(faces) != 2:
            raise core.SetError(tr("An edge of this set has no corner to round."))
        keys = tuple(_face_name(info, f) for f in faces)
        faces_of.update(zip(keys, faces))
        a, b = _end_points(edge)
        data.append((vertices.of(a), vertices.of(b), keys))

    def reference(i):
        frame = info.frame(names[i])
        if frame is None:
            return data[i][2][0]
        return _face_name(info, frame["faces"][blend.reference_face(info, names[i], flip)])

    decided = {}
    for name, side in zip(refs, kept or ()):
        if name in names and info.frame(name) is not None:
            face = info.frame(name)["faces"][_side_kept(info, name, flip, side)]
            decided[names.index(name)] = _face_name(info, face)
    chosen = core.d1_faces(data, reference, decided)
    return {name: faces_of.get(key) for name, key in zip(names, chosen)}


def asymmetric_items(info, row, refs, chain=True):
    """([(edge index, distance on the edge's first face, on its other face)], [points])
    of an Asymmetric row for fillet_section.asymmetric (the faces in blend.faces_of's order,
    as it reads them); the points are the ends where an unpicked edge goes on smoothly
    (Tangent Chain off: the round is cut square there). Raises SetError."""
    d1, d2 = distances(row)
    if d1 <= 0 or d2 <= 0:
        raise core.SetError(tr("A distance must be more than 0 mm."))
    sides = asymmetric_faces(info, refs, chain, bool(row.get("flip")), _kept(row, refs, "sides"))
    items, square = [], []
    for name, face in sides.items():
        edge = blend.element(info.shape, name)
        first = blend.faces_of(info.shape, edge)
        a, b = (d1, d2) if face is not None and first[0].isSame(face) else (d2, d1)
        items.append((_index(name), a, b))
    if not chain:
        ends = [p for name in sides for p in _end_points(blend.element(info.shape, name))]
        for name in sides:
            for member in info.chain(name):
                if member in sides:
                    continue
                for p in _end_points(blend.element(info.shape, member)):
                    if any((p - q).Length < 1e-6 for q in ends):
                        square.append(p)
    return items, square


def asymmetric_spots(info, row, refs, chain=True):
    """The drag arrows of an Asymmetric row: on its first picked edge, one lying on each
    face, each setting the distance measured on that face (as a Two Distances chamfer's)."""
    names = blend.blended_edges(info, refs[:1]) or blend.blended_edges(info, refs)
    data = info.frame(names[0]) if names else None
    if data is None:
        return []
    try:
        kept = _kept(row, refs, "sides")
        face = asymmetric_faces(info, refs, chain, bool(row.get("flip")), kept).get(names[0])
    except core.SetError:
        face = None
    index = 1 if face is not None and data["faces"][1].isSame(face) else 0

    def side(i, what):
        return {
            "what": what,
            "point": data["point"],
            "direction": data["into"][i],
            "lift": data["normals"][i],
            "per_unit": 1.0,
        }

    return [side(index, "distance"), side(1 - index, "distance2")]


def _chamfer_rows(shape, spec, groups):
    info = blend.info_of(shape)
    items, taken = [], set()
    # an edge picked on its own belongs to its set even when another set has its face
    owner = {}
    for i, refs in enumerate(groups):
        for name in blend.blended_edges(info, [ref for ref in refs if ref.startswith("Edge")]):
            owner.setdefault(name, i)
    for i, (row, refs) in enumerate(zip(spec.get("sets", []), groups)):
        if not refs:
            continue
        ctype = row.get("chamfer_type", "equal")
        d1 = float(row.get("distance", 1.0))
        d2 = float(row.get("distance2", d1))
        if d1 <= 0 or (ctype == "two" and d2 <= 0):
            raise core.SetError(tr("A chamfer distance must be more than 0 mm."))
        flip = bool(row.get("flip"))
        for name in _expand(info, refs):
            if name in taken or owner.get(name, i) != i:
                continue
            taken.add(name)
            if ctype == "equal":
                a, b = d1, d1
            elif ctype == "two":
                a, b = d1, d2
            else:
                edge = blend.element(info.shape, name)
                found = turn_at(info, name, (edge.FirstParameter + edge.LastParameter) / 2.0)
                if found is None:
                    raise core.SetError(tr("An edge of this set has no corner to bevel."))
                a, b = d1, core.angle_distance2(d1, row.get("angle", 45.0), found[1])
            # Part::Chamfer measures size 1 on the edge's first face, like blend's reference
            # face; Flip measures the row's first distance on the other face.
            if flip:
                a, b = b, a
            items.append((_index(name), a, b))
    return kernel("chamfer", shape, items)


# -- Rule Fillet -----------------------------------------------------------------------------
def _same_face_quick(a, b):
    try:
        if not blend._same_surface(a.Surface, b.Surface, 1e-6):
            return False
        return a.distToShape(b)[0] < 1e-6
    except Exception:
        return False


def feature_faces(feature, info):
    """Faces of the shape in `info` that `feature` made (on a surface of its result that the
    step before it did not have)."""
    shape = getattr(feature, "Shape", None)
    if shape is None or shape.isNull():
        return []
    before = getattr(feature, "BaseFeature", None)
    old = before.Shape.Faces if before is not None and not before.Shape.isNull() else []
    made = [f for f in shape.Faces if not any(_same_face_quick(f, o) for o in old)]
    names = []
    for i, face in enumerate(info.faces, start=1):
        if any(_same_face_quick(face, m) for m in made):
            names.append("Face%d" % i)
    return names


def rule_edges(info, spec, faces, features, faces2=(), features2=()):
    """The edges Rule Fillet rounds now (found again at every compute)."""
    first = list(faces)
    for feature in features:
        first += [f for f in feature_faces(feature, info) if f not in first]
    rounds, fillets = spec.get("rounds", True), spec.get("fillets", True)
    if spec.get("rule", "all") == "between":
        second = list(faces2)
        for feature in features2:
            second += [f for f in feature_faces(feature, info) if f not in second]
        a, b = set(first), set(second)
        candidates = []
        for name in first:
            for edge in info.face_edges(name)[0]:
                around = [blend.face_name(info.shape, f) for f in info.faces_of(edge)]
                if len(around) == 2 and (
                    (around[0] in a and around[1] in b) or (around[1] in a and around[0] in b)
                ):
                    if edge not in candidates:
                        candidates.append(edge)
    else:
        candidates = blend.blended_edges(info, first)
    out = []
    for name in candidates:
        data = info.frame(name)
        if data is not None and core.rule_keeps(data["convex"], rounds, fillets):
            out.append(name)
    return out


# -- Full Round -----------------------------------------------------------------------------
def _plane_normal(face):
    from . import flat_faces

    if not flat_faces.flat(face):  # (a loft's or tapered extrude's B-spline wall is flat too)
        return None
    u0, u1, v0, v1 = face.ParameterRange
    n = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    if n.Length < TOL:
        return None
    n.normalize()
    return n


def _rib_sides(shape, center_name):
    """(side face name, side face name) next to the centre face: flat, square to it, facing
    away from each other, as far apart as the centre face is wide and at least half that
    tall (the walls of a rib). The pairs along the longest edges are tried first. Raises
    SetError when no pair fits, with the reason of the best one."""
    center = blend.element(shape, center_name)
    nc = _plane_normal(center) if center is not None else None
    if nc is None:
        raise core.SetError(
            tr("Full Round works on a flat face between two flat, parallel side faces (the top "
            "of a rib or a wall). Click such a face.")
        )
    found = []
    for edge in center.Edges:
        for face in blend.faces_of(shape, edge):
            if face.isSame(center):
                continue
            n = _plane_normal(face)
            if n is None or abs(n.dot(nc)) > 1e-6:
                continue
            name = blend.face_name(shape, face)
            known = [i for i, (f, _n, _l) in enumerate(found) if f == name]
            if known:
                f, fn, length = found[known[0]]
                found[known[0]] = (f, fn, length + edge.Length)
            elif name:
                found.append((name, n, edge.Length))
    pairs = []
    for i, (a, na, la) in enumerate(found):
        for b, nb, lb in found[i + 1 :]:
            if na.dot(nb) < -1 + 1e-9:
                pairs.append((la + lb, a, b))
    if not pairs:
        raise core.SetError(
            tr("This face has no two parallel side faces next to it, so there is nothing to "
            "make a full round between. Click the top face of a rib or a wall.")
        )
    pairs.sort(key=lambda p: -p[0])
    reason = None
    for _length, a, b in pairs:
        try:
            full_round_plan(shape, a, center_name, b)
            return a, b
        except core.SetError as exc:
            reason = reason or exc
    raise reason


def side_faces(shape, center_name, chain=True):
    """(side face name, side face name) of a centre face: a rib's two walls (_rib_sides), or
    what full_round.py can round (leaning, tapering and curved walls, rims; with `chain` the
    faces that carry on smoothly from it too). Raises SetError with the reason."""
    from . import full_round as wide

    if blend.element(shape, center_name) is None:
        raise core.SetError(tr("A face of this full round no longer exists. Pick it again."))
    if len(wide.centers_of(shape, center_name, chain)) == 1:
        try:
            pair = _rib_sides(shape, center_name)
        except core.SetError:
            pair = None
        # (a rib with leaning walls has parallel ends: its long sides are meant, where the face
        # is clearly a rib's, over three times as long between the ends as they are wide)
        if pair:
            longest = wide.Around(shape, [center_name]).sides()[:2]
            apart = 2.0 * full_round_plan(shape, pair[0], center_name, pair[1])["radius"]
            if (
                all(any(name in group for group in longest) for name in pair)
                or apart**2 <= 3.0 * blend.element(shape, center_name).Area
            ):
                return pair
    return wide.find_sides(shape, center_name, chain)


def _rib_plan(shape, side1, center, side2, chain):
    """full_round_plan where the faces are a rib's, or None (full_round.py's work)."""
    from . import full_round as wide

    if blend.element(shape, center) is not None and chain:
        if len(wide.centers_of(shape, center, True)) > 1:
            return None
    try:
        return full_round_plan(shape, side1, center, side2)
    except core.SetError:
        return None


def full_round_size(shape, names, chain=True):
    """The radius of a full round (half the width between its side faces), 0.0 when it changes
    along the face, or None."""
    from . import full_round as wide

    if len(names) != 3:
        return None
    try:
        plan = _rib_plan(shape, *names, chain)
        if plan is not None:
            return plan["radius"]
        return wide.radius(shape, *names, chain) or 0.0
    except Exception:
        return None


def full_round_plan(shape, side1, center, side2):
    """Where the half round goes: {"radius", "axis_point", "direction", "face"}. Raises
    SetError when the three faces are not a rib's top and walls."""
    faces = [blend.element(shape, n) for n in (side1, center, side2)]
    if any(f is None for f in faces):
        raise core.SetError(tr("A face of this full round no longer exists. Pick it again."))
    n1, nc, n2 = [_plane_normal(f) for f in faces]
    if None in (n1, nc, n2) or n1.dot(n2) > -1 + 1e-6 or abs(n1.dot(nc)) > 1e-6:
        raise core.SetError(
            tr("Full Round needs two flat, parallel side faces square to the centre face.")
        )
    p1 = faces[0].Vertexes[0].Point
    p2 = faces[2].Vertexes[0].Point
    width = abs((p2 - p1).dot(n1))
    radius = core.full_round_radius(width)
    across = max(abs(v.Point.sub(p1).dot(n1)) for v in faces[1].Vertexes)
    if across < width - 1e-4 or across > width + 1e-4:
        raise core.SetError(
            tr("This face does not reach from one side face to the other: Full Round rounds a "
            "face that spans the whole width of a rib or a wall.")
        )
    c = faces[1].CenterOfMass
    for side in (faces[0], faces[2]):
        depth = max((c - v.Point).dot(nc) for v in side.Vertexes)
        if depth < radius - 1e-4:
            raise core.SetError(
                tr("The side faces are lower than the round's radius ({radius} mm, half the width): "
                "the round would not fit. Full Round is for faces between tall side faces "
                "(the top of a rib or a wall).", radius="%g" % round(radius, 4))
            )
    mid = c - n1 * (c - p1).dot(n1) - n1 * (width / 2.0)
    direction = nc.cross(n1)
    direction.normalize()
    return {
        "radius": radius,
        "axis_point": mid - nc * radius,
        "direction": direction,
        "face": faces[1],
        "normal": nc,
    }


def full_round(shape, side1, center, side2, chain=False):
    """`shape` with the centre face replaced by a half cylinder tangent to both side faces:
    the slab under the centre face, half the width deep, minus that cylinder, is cut away.
    Anything but a rib's flat top between parallel walls: full_round.py."""
    import Part

    plan = _rib_plan(shape, side1, center, side2, chain)
    if plan is None:
        from . import full_round as wide

        return wide.build(shape, side1, center, side2, chain)
    radius, direction, face = plan["radius"], plan["direction"], plan["face"]
    length = face.BoundBox.DiagonalLength * 2.0 + 2.0
    slab = face.extrude(plan["normal"] * -radius)
    start = plan["axis_point"] - direction * length
    cylinder = Part.makeCylinder(radius, 2.0 * length, start, direction)
    cutter = slab.cut(cylinder)
    if cutter.isNull() or cutter.Volume < 1e-9:
        return shape
    return shape.cut(cutter)


# -- the whole step ----------------------------------------------------------------------------
_RESULTS = []  # (key, input shape, result) of the last few computes: the dialog's trial and
# the step's own compute that follows it build the same thing once. The input shape is kept
# (and compared as the same shape, not only by its hash): a freed shape's memory could be
# reused by another one with the same hash.
_KEEP = 4


def _key(shape, spec, refs, refs2, features, features2):
    try:
        return (
            shape.hashCode(),
            core.dumps(spec),
            tuple(refs),
            tuple(refs2),
            tuple(f.Name for f in features),
            tuple(f.Name for f in features2),
        )
    except Exception:
        return None


def compute(shape, spec, refs, refs2=(), features=(), features2=()):
    """The blended shape. `refs`: the step's picks (all rows, in order). Raises BlendError
    with a plain-language reason."""
    key = _key(shape, spec, refs, refs2, features, features2)
    for known, source, result in _RESULTS:
        try:
            if key is not None and known == key and source.isSame(shape):
                return result
        except Exception:
            continue
    result = _compute(shape, spec, refs, refs2, features, features2)
    if key is not None:
        _RESULTS.insert(0, (key, shape, result))
        del _RESULTS[_KEEP:]
    return result


def check_blend(kind, info, base, spec, groups, refs2, features, features2, route_only):
    """Build the blend a dialog's step will hold, without touching the document; BlendError
    says why it does not work. Returns True when only Fission 180's own step (fillet_sets) can
    hold it, False when FreeCAD's own Fillet / Chamfer can (`route_only`: the step is
    FreeCAD's unless only another route than the kernel's one run builds the size).

    The search for the largest size that fits, the preview's trial and OK all ask this, so
    the size found is a size the step builds (Luca's screenshot, 2026-12-15: 4.03 mm shown,
    OK refused). The trial of FreeCAD's step (blend.check_build) rounds the picked edges;
    the kernel's one run rounds their tangent chain with them, but another route
    (fillet_robust: the round swept along an edge...) builds what it is given: the picked
    edge alone. Fission 180's step, which then holds the size, gives the kernel the picked
    edges with their tangent chain (fillet_sets._claims): that is checked too."""
    from . import fillet_robust

    why = blend_beside.told(kind, info.shape, spec, groups, refs2, features, features2, route_only)
    if why:  # (the program beside this one tried it: never made here)
        raise blend.BlendError(why)
    spec = copy.deepcopy(spec)
    flat, counts = core.join_refs(groups)
    for row, count in zip(spec.get("sets", []), counts):
        row["count"] = count
    with fillet_robust.source(base):
        if not route_only:
            compute(info.shape, spec, flat, refs2, features, features2)
            return True
        native = next((i for i, group in enumerate(groups) if group), 0)
        # a Distance and Angle chamfer is built in a throw-away document (trial() cannot
        # build it); FreeCAD's own step kept the last good shape when it failed
        blend.check_build(kind, info, groups[native], spec["sets"][native])
        if not fillet_robust.used():
            return False
        # only another route built it: Fission 180's step holds it, with the picked edges'
        # tangent chain (a size the sweep along one edge built failed there). The same edges
        # (no chain beyond them: a thread's end, a closed circle) are the same build: not
        # built twice (a trial on a threaded part takes a second or two)
        names = blend.blended_edges(info, groups[native])
        if any(m not in names for n in names for m in info.chain(n)):
            compute(info.shape, spec, flat, refs2, features, features2)
        return True


def _compute(shape, spec, refs, refs2, features, features2):
    try:
        core.check_spec(spec)
        if shape is None or shape.isNull() or not shape.Solids:
            raise core.SetError(tr("Make a solid first (Create Sketch, then Extrude)."))
        groups = core.split_refs(spec, list(refs))
        mode = spec.get("mode", "fillet")
        if spec.get("kind") == "chamfer":
            if not any(groups):
                raise core.SetError(tr("Select the edges or faces to chamfer."))
            result = _with_rows(_chamfer_rows, shape, spec, groups)
        elif mode == "rule":
            info = blend.info_of(shape)
            edges = rule_edges(info, spec, list(refs), features, list(refs2), features2)
            if not edges:
                raise core.SetError(_rule_empty(spec, refs, refs2, features, features2))
            r = float(spec.get("radius", 1.0))
            if r <= 0:
                raise core.SetError(tr("The radius must be more than 0 mm."))
            try:
                result = kernel("fillet", shape, [(_index(n), r, r) for n in edges])
            except KernelError as exc:
                raise core.SetError(
                    getattr(exc, "instead", "")
                    or tr("Radius {radius} is too big here: the rounds do not fit on the faces next "
                    "to their edges.", radius=blend.size_text(r)) + getattr(exc, "way", "")
                )
        elif mode == "full_round":
            result = shape
            done = 0
            for row, group in zip(spec["sets"], groups):
                if len(group) != 3:
                    continue
                try:
                    chain = bool(row.get("chain", False))
                    result = full_round(result, *_carry(shape, result, group), chain)
                except core.SetError:
                    raise
                except Exception as exc:
                    raise core.SetError(tr("The full round could not be built here ({error}).", error=str(exc)))
                done += 1
            if not done:
                raise core.SetError(
                    tr("Click the face to round: the top of a rib or a wall (its two side faces "
                    "are found by themselves).")
                )
        else:
            if not any(groups):
                raise core.SetError(tr("Select the edges or faces to round."))
            result = _with_rows(_round_fillet_rows, shape, spec, groups)
    except core.SetError as exc:
        raise _error(exc)
    if result is None or result.isNull() or not result.Solids:
        raise blend.BlendError(tr("The kernel could not build this with these sizes."))
    if len(result.Solids) > max(1, len(shape.Solids)):
        raise blend.BlendError(tr("This would cut the part into pieces. Use a smaller size."))
    from . import fillet_robust

    # a solid the blend's own check (fillet_robust.sound) has just found valid is not checked
    # again; any other (Tangent Chain off, Full Round: made after it) is
    if not fillet_robust.passed(result) and not result.isValid():
        raise blend.BlendError(
            tr("The result is not a valid solid. Try a smaller size or fewer edges.")
        )
    return result


def _with_rows(build, shape, spec, groups):
    """build(shape, spec, groups); when OpenCASCADE fails, each set is tried on its own to
    say which one does not fit (Fusion names the selection set that fails)."""
    try:
        return build(shape, spec, groups)
    except KernelError as exc:
        together = exc
    filled = [i for i, g in enumerate(groups) if g]
    for i in filled:
        alone = [g if j == i else [] for j, g in enumerate(groups)]
        try:
            build(shape, spec, alone)
        except KernelError as exc:
            # (the edges in the way, when building group by group found them)
            text = getattr(exc, "instead", "") or _too_big(spec, i) + getattr(exc, "way", "")
            raise core.SetError(text if len(filled) == 1 else tr("Set {number}: {problem}", number=i + 1, problem=text))
        except (core.SetError, blend.BlendError) as exc:
            raise core.SetError(tr("Set {number}: {problem}", number=i + 1, problem=str(exc)))
    if getattr(together, "booleans", False):
        raise core.SetError(together.instead)  # (each set builds alone: not a size)
    raise core.SetError(tr("The sets do not fit together where they meet: make one of them smaller."))


def _too_big(spec, i):
    row = spec["sets"][i]
    if spec.get("kind") == "chamfer":
        return blend.too_big("chamfer", "distance", float(row.get("distance", 1.0)))
    rtype = row.get("radius_type", "constant")
    if rtype == "chord":
        return (
            tr("Chord length {length} is too big here: the round does not fit on the faces next to "
            "it.", length=blend.size_text(float(row.get("chord", 1.0))))
        )
    if rtype == "variable":
        return (
            tr("A radius of this variable round is too big here: the round does not fit on the "
            "faces next to the edge. Make the start, end or point radii smaller.")
        )
    if rtype == "asymmetric":
        d1, d2 = float(row.get("distance", 1.0)), float(row.get("distance2", 1.0))
        if abs(d1 - d2) < 1e-12:
            return blend.too_big("fillet", "distance", d1)
        return (
            tr("Distances {d1} and {d2} are too big here: the round does not fit on the faces next "
            "to it.", d1=blend.size_text(d1), d2=blend.size_text(d2))
        )
    return blend.too_big("fillet", "radius", float(row.get("radius", 1.0)))


def _rule_empty(spec, refs, refs2, features, features2):
    if not refs and not features:
        return tr("Select faces or features (a step in the timeline) to fillet by the rule.")
    if spec.get("rule") == "between" and not refs2 and not features2:
        return tr("Select the second faces or features: the edges between the two are rounded.")
    if not spec.get("rounds", True) and not spec.get("fillets", True):
        return tr("Turn on Rounds, Fillets or both.")
    return tr("No edge of the selection fits the rule (rounds / fillets, between the two sets).")


def _carry(original, current, names):
    """The names of faces of `original` on `current` (earlier full rounds changed it)."""
    if current is original:
        return names
    out = []
    for name in names:
        face = blend.element(original, name)
        found = [
            "Face%d" % i
            for i, f in enumerate(current.Faces, start=1)
            if face is not None and _same_face_quick(face, f)
        ]
        if not found:
            raise core.SetError(tr("Two full rounds share a face: make them one at a time."))
        out.append(found[0])
    return out


# -- the document step --------------------------------------------------------------------------
def _add(obj, kind, name, doc, hidden=False):
    if name not in obj.PropertiesList:
        obj.addProperty(kind, name, "Fillet", doc, 4 if hidden else 0)
        return True
    return False


def size_props(spec):
    """{property name: (property type, value)} of the values a parameter can drive."""
    out = {}
    kind = spec.get("kind")
    mode = spec.get("mode", "fillet")
    if kind == "fillet" and mode == "rule":
        out["Size1"] = ("App::PropertyLength", float(spec.get("radius", 1.0)))
        return out
    if mode == "full_round":
        return out
    for i, row in enumerate(spec.get("sets", []), start=1):
        if kind == "chamfer":
            out["Size%d" % i] = ("App::PropertyLength", float(row.get("distance", 1.0)))
            out["SizeB%d" % i] = ("App::PropertyLength", float(row.get("distance2", 1.0)))
            out["Angle%d" % i] = ("App::PropertyAngle", float(row.get("angle", 45.0)))
        elif row.get("radius_type") == "asymmetric":
            out["Size%d" % i] = ("App::PropertyLength", float(row.get("distance", 1.0)))
            out["SizeB%d" % i] = ("App::PropertyLength", float(row.get("distance2", 1.0)))
        else:
            key = "chord" if row.get("radius_type") == "chord" else "radius"
            out["Size%d" % i] = ("App::PropertyLength", float(row.get(key, 1.0)))
            if row.get("radius_type") == "variable":
                for name, option in (("StartRadius", "start"), ("EndRadius", "end")):
                    out["%s%d" % (name, i)] = ("App::PropertyLength", float(row.get(option, 1.0)))
                for k, point in enumerate(row.get("points", []), start=1):
                    out["PointRadius%d_%d" % (i, k)] = ("App::PropertyLength", float(point[1]))
                    out["PointPosition%d_%d" % (i, k)] = ("App::PropertyFloat", float(point[0]))
    return out


SIZE_NAMES = ("Size", "Angle", "StartRadius", "EndRadius", "PointRadius", "PointPosition")
_POINT_PROP = re.compile(r"^Point(Radius|Position)(\d+)_(\d+)$")


def is_size_prop(prop):
    """True for a property that holds one of the step's sizes (or could)."""
    return prop.startswith(SIZE_NAMES) and prop[-1:].isdigit()


def _variable_key(spec, prop):
    """prop_key for a Variable row's own sizes, None for another property."""
    if prop.startswith("Point"):
        found = _POINT_PROP.match(prop)
        if not found:
            return None
        i, k = int(found.group(2)) - 1, int(found.group(3)) - 1
        option = ("pt%d" if found.group(1) == "Radius" else "at%d") % k
    else:
        name = "StartRadius" if prop.startswith("StartRadius") else "EndRadius"
        if not (prop.startswith(name) and prop[len(name) :].isdigit()):
            return None
        i, k, option = int(prop[len(name) :]) - 1, -1, name[:-6].lower()
    rows = spec.get("sets", [])
    if spec.get("kind") != "fillet" or spec.get("mode", "fillet") != "fillet":
        return (None, None)
    if i >= len(rows) or rows[i].get("radius_type") != "variable":
        return (None, None)
    return (i, option) if k < len(rows[i].get("points", [])) else (None, None)


def prop_key(spec, prop):
    """(row index or None for the rule radius, option name) a size property drives."""
    kind = spec.get("kind")
    if kind == "fillet" and spec.get("mode") == "rule":
        return (None, "radius") if prop == "Size1" else (None, None)
    own = _variable_key(spec, prop)
    if own is not None:
        return own
    for prefix, option in (("SizeB", "distance2"), ("Angle", "angle"), ("Size", None)):
        if prop.startswith(prefix) and prop[len(prefix) :].isdigit():
            i = int(prop[len(prefix) :]) - 1
            rows = spec.get("sets", [])
            if i >= len(rows):
                return (None, None)
            rtype = rows[i].get("radius_type", "constant")
            if option is None:
                if kind == "chamfer" or rtype == "asymmetric":
                    option = "distance"
                else:
                    option = "chord" if rtype == "chord" else "radius"
            elif kind != "chamfer" and (option != "distance2" or rtype != "asymmetric"):
                return (None, None)  # (a chamfer's second size: not a fillet row's)
            return (i, option)
    return (None, None)


def read_spec(obj):
    """The step's settings, with the values the size properties hold now (a parameter may
    drive them)."""
    spec = core.loads(getattr(obj, SPEC, ""), kind_of(obj) or "fillet")
    for prop in obj.PropertiesList:
        if not is_size_prop(prop):
            continue
        row, option = prop_key(spec, prop)
        if option is None:
            continue
        value = getattr(obj, prop)
        value = float(getattr(value, "Value", value))
        if row is None:
            spec[option] = value
        else:
            core.set_option(spec["sets"][row], option, value)
    return spec


def write_spec(obj, spec):
    """Put the settings on the step (only what changed: an untouched step is not rebuilt)."""
    text = core.dumps(spec)
    if getattr(obj, SPEC, None) != text:
        setattr(obj, SPEC, text)
    for prop, (type_id, value) in size_props(spec).items():
        _add(obj, type_id, prop, "A size of this fillet / chamfer")  # no-tr
        if _has_expression(obj, prop):
            continue
        current = getattr(obj, prop)
        current = float(getattr(current, "Value", current))
        if abs(current - value) > 1e-12:
            setattr(obj, prop, value)
    used = _used_sizes(spec)
    for prop in obj.PropertiesList:
        if is_size_prop(prop):
            mode = [] if prop in used else ["Hidden"]
            try:
                if list(obj.getEditorMode(prop)) != mode:
                    obj.setEditorMode(prop, mode)
            except Exception:
                pass


def _used_sizes(spec):
    """The size properties the settings use now (the parameters table lists only those)."""
    if spec.get("mode") == "rule":
        return {"Size1"} if spec.get("kind") == "fillet" else set()
    if spec.get("mode") == "full_round":
        return set()
    used = set()
    for i, row in enumerate(spec.get("sets", []), start=1):
        if spec.get("kind") == "chamfer":
            used.add("Size%d" % i)
            ctype = row.get("chamfer_type", "equal")
            if ctype == "two":
                used.add("SizeB%d" % i)
            elif ctype == "angle":
                used.add("Angle%d" % i)
        elif row.get("radius_type", "constant") == "asymmetric":
            used.update(("Size%d" % i, "SizeB%d" % i))
        elif row.get("radius_type", "constant") != "variable":
            used.add("Size%d" % i)
        else:
            used.update(("StartRadius%d" % i, "EndRadius%d" % i))
            for k in range(1, len(row.get("points", [])) + 1):
                used.update(("PointRadius%d_%d" % (i, k), "PointPosition%d_%d" % (i, k)))
    return used


def _has_expression(obj, prop):
    try:
        return any(path in (prop, "." + prop) for path, _e in obj.ExpressionEngine)
    except Exception:
        return False


class FilletSetsFeature:
    """The step. Saved in files as "fission180.fillet_sets.FilletSetsFeature": keep the name."""

    def __init__(self, obj, kind="fillet"):
        obj.Proxy = self
        self.ensure_properties(obj, kind)

    @staticmethod
    def ensure_properties(obj, kind=None):
        kind = kind or kind_of(obj) or "fillet"
        # no-tr: begin
        _add(obj, "App::PropertyLinkSub", "Picks", "Picked edges / faces of every set")
        _add(obj, "App::PropertyLinkSub", "Picks2", "Rule Fillet: the second faces")
        _add(obj, "App::PropertyLinkList", "RuleFeatures", "Rule Fillet: picked steps")
        _add(obj, "App::PropertyLinkList", "RuleFeatures2", "Rule Fillet: second steps")
        if _add(obj, "App::PropertyString", SPEC, "The settings (sets, types)", hidden=True):
            setattr(obj, SPEC, core.dumps(core.default_spec(kind)))
        if _add(obj, "App::PropertyBool", "Refine", "Merge faces that end up in one plane"):
        # no-tr: end
            obj.Refine = True
        bodies.mark(obj, FISSION180_TYPES[kind])

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        try:
            self._build(obj)
        except Exception:
            bodies.pass_through(obj)  # the part as it was before this step; the step red
            raise

    def _build(self, obj):
        base = obj.BaseFeature
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            raise blend.BlendError(tr("There is no solid before this step."))
        spec = read_spec(obj)
        refs, refs2 = _subs(obj.Picks), _subs(obj.Picks2)
        if any(r.startswith("?") for r in refs + refs2):
            raise blend.BlendError(
                tr("An edge or face this step was built on no longer exists (an earlier step "
                "changed the model). Edit the step and pick it again.")
            )
        features = [f for f in (obj.RuleFeatures or []) if f is not None]
        features2 = [f for f in (obj.RuleFeatures2 or []) if f is not None]
        from . import fillet_robust

        with fillet_robust.source(base):
            result = compute(base.Shape, spec, refs, refs2, features, features2)
        if obj.Refine:
            try:
                refined = merge_faces.refined(result)
                # (nothing to merge: the very solid compute() has just found sound)
                if merge_faces.untouched(refined) or (refined.isValid() and refined.Solids):
                    result = refined
            except Exception:
                pass
        obj.Shape = result
        _note_sets(obj, base.Shape, spec, refs)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _subs(link):
    if not link:
        return []
    return [s.split(".")[-1] for s in (link[1] or []) if s]


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .bodies_gui import StepViewProvider

        StepViewProvider(obj.ViewObject)
    except Exception:
        pass


def set_picks(obj, base, refs, refs2=(), features=(), features2=()):
    """Point the step at its picks (only what changed)."""

    def put(prop, value):
        current = getattr(obj, prop)
        if value is None or not value[1]:
            if current:
                setattr(obj, prop, None)
            return
        if current and current[0] is value[0] and list(current[1]) == list(value[1]):
            return
        setattr(obj, prop, value)

    put("Picks", (base, list(refs)))
    put("Picks2", (base, list(refs2)))
    for prop, value in (("RuleFeatures", list(features)), ("RuleFeatures2", list(features2))):
        if [o.Name for o in getattr(obj, prop) or []] != [o.Name for o in value]:
            setattr(obj, prop, value)
    if obj.Refine is not True:
        obj.Refine = True


def make(body, base, spec, refs, refs2=(), features=(), features2=(), name=None):
    """A new step at the history marker of `body` (not recomputed). Returns it."""
    kind = spec.get("kind", "fillet")
    obj = bodies.insert_after_tip(body, TYPE, name or ("Fillet" if kind == "fillet" else "Chamfer"))
    FilletSetsFeature(obj, kind)
    _attach_view_provider(obj)
    write_spec(obj, spec)
    set_picks(obj, base, refs, refs2, features, features2)
    return obj


def update(obj, base, spec, refs, refs2=(), features=(), features2=()):
    from . import some_picks

    some_picks.forget(obj)  # (what was missing: the person has picked anew)
    write_spec(obj, spec)
    set_picks(obj, base, refs, refs2, features, features2)
    return obj


def read(obj):
    """(base, spec, refs, refs2, features, features2) of a step."""
    picks = obj.Picks
    base = picks[0] if picks else obj.BaseFeature
    return (
        base,
        read_spec(obj),
        _subs(picks),
        _subs(obj.Picks2),
        [f for f in obj.RuleFeatures or [] if f is not None],
        [f for f in obj.RuleFeatures2 or [] if f is not None],
    )


def told(obj):
    """read() for the AI: without what a set remembers of an edge that is gone (some_picks.py)."""
    base, spec, *rest = read(obj)
    for row in spec.get("sets", []):
        row.pop("was", None)
        row.pop("here", None)
    return (base, spec, *rest)


# -- FreeCAD's fillet becomes this step ------------------------------------------------------
def replace(old, build, follow=False):
    """Put a new step in the place of `old` in its body (the dialog's step turning from
    FreeCAD's Fillet into Fission 180's, when a second set or another type is chosen):
    `build(body)` makes the new step (at the history marker, which is moved right after
    `old` first). The steps after it are linked to the new one; `old` is deleted. Returns
    the new step. follow: what stands on a face or an edge of `old` (a sketch, a later blend) goes over to the same one
    of the new step (else picks and the dialog see to that)."""
    body = bodies.body_of(old)
    tip = body.Tip
    was_tip = tip is old
    body.Tip = old  # the new step goes in right after it
    new = build(body)
    from . import configurations, sketch_lies

    configurations.step_replaced(old, new)  # (its columns in the configuration table)
    sketch_lies.note(old.Document)
    if follow:
        from . import modify_bodies, shelling

        shelling._compute(new)  # (its faces must be there to point the later steps at them)
        shelling._repoint(old, new)
        modify_bodies.move_followers(old, new)
    expressions = []
    try:
        expressions = list(old.ExpressionEngine)
    except Exception:
        pass
    try:
        body.removeObject(old)
    except Exception:
        pass
    old.Document.removeObject(old.Name)
    body.Tip = new if (was_tip or tip is None) else tip
    return new, expressions


def carry_label(label, name, new):
    """The label of a step replaced by one of the other kind (FreeCAD's Fillet <-> Fission
    180's own step) goes to the new step when the person gave it, and when it is FreeCAD's
    label of that kind ("Chamfer" onto the new Chamfer001): the step keeps the name the
    Parameters dialog groups its sizes under and formulas reach it by, and the timeline
    still numbers it "Chamfer 1". A default label that is not one of the new step's kind
    ("f1" of a step named f1) does not go: the timeline would show "f1" instead of "Fillet
    1". (Copied always, a step named "f1" showed as "f1" after the swap: fix-1, wave 7;
    never copied when default, a chamfer given a second set was listed as Chamfer001 in
    Change Parameters: fix-6, book_params_units F.)"""
    try:
        from . import timeline_core

        if timeline_core.is_default_label(label, name) and not timeline_core.is_default_label(
            label, new.Name
        ):
            return
    except Exception:
        pass
    try:
        new.Label = label
    except Exception:
        pass


def rescue(feature):
    """A FreeCAD Fillet / Chamfer that fails where Fission 180's own step builds the same
    blend by another route than the kernel's one run (after a modeled thread, on a part
    with split faces: fillet_robust): replaced by that step, in the same place of the
    timeline and under the same label. Returns the new step, or None when the plain step
    is fine, or nothing builds it."""
    from . import fillet_robust, some_picks

    kind = blend.kind_of(feature)
    if kind is None:
        return None
    base = getattr(feature, "BaseFeature", None)
    link = feature.Base
    if base is None or not link or link[0] is not base or not link[1]:
        return None
    refs = [(s or "").split(".")[-1] for s in link[1]]
    if any(r.startswith("?") or not r for r in refs):
        return None
    options = blend.read(feature)
    info = blend.info_of(base.Shape)
    with fillet_robust.source(base):
        try:
            blend.check_build(kind, info, refs, options)
        except blend.BlendError:
            return None
        if not fillet_robust.used():
            return None
    spec = core.default_spec(kind)
    row = spec["sets"][0]
    row.update({k: v for k, v in options.items() if k in row})
    row["count"] = len(refs)
    label, name = feature.Label, feature.Name

    def build(body):
        new = make(body, base, spec, refs)
        some_picks.taken_over(new, feature)  # (the edges it goes on without)
        return new

    new, expressions = replace(feature, build, follow=True)
    for path, text in expressions:  # (the formulas of its sizes)
        own = {"Radius": "Size1", "Size": "Size1", "Size2": "SizeB1", "Angle": "Angle1"}.get(path.lstrip("."))
        if own is not None and own in new.PropertiesList:
            new.setExpression(own, text)
    carry_label(label, name, new)
    return new


# -- Press Pull on a face of the step -----------------------------------------------------------
def size_of_face(step, face):
    """(size property, label for the box) of the set whose round / bevel `face` is (Press
    Pull on a fillet face edits that fillet's size, in Fusion), or (None, None) when that
    set has no single size (Variable, Full Round)."""
    try:
        spec = read_spec(step)
        if spec.get("mode") == "full_round" or face is None:
            return None, None
        if spec.get("mode") == "rule":
            return "Size1", tr("Fillet radius")
        base = step.BaseFeature
        info = blend.info_of(base.Shape)
        groups = core.split_refs(spec, _subs(step.Picks))
        best = None
        for i, (row, refs) in enumerate(zip(spec["sets"], groups)):
            for name in _expand(info, refs):
                edge = blend.element(info.shape, name)
                if edge is None:
                    continue
                d = edge.distToShape(face)[0]
                if best is None or d < best[0]:
                    best = (d, i)
        if best is None:
            return None, None
        row = spec["sets"][best[1]]
        number = best[1] + 1
        if spec.get("kind") == "chamfer":
            return "Size%d" % number, tr("Chamfer distance (set {number})", number=number)
        if row.get("radius_type") == "variable":
            return None, None
        if row.get("radius_type") == "asymmetric":
            # (its Distance 1: Press Pull has one box; Distance 2 is edited in the dialog)
            return "Size%d" % number, tr("Distance 1 (set {number})", number=number)
        if row.get("radius_type") == "chord":
            return "Size%d" % number, tr("Chord length (set {number})", number=number)
        return "Size%d" % number, tr("Fillet radius (set {number})", number=number)
    except Exception:
        return None, None


# -- handles of the dialog -------------------------------------------------------------------
def _frame_at(info, name, point):
    """blend.frame()'s data at `point` on edge `name` (frame() looks at an edge's middle: a
    short piece of the edge around the point is handed to it)."""
    import Part

    edge = blend.element(info.shape, name)
    faces = info.faces_of(name)
    if edge is None or len(faces) != 2:
        return None
    orientations = [blend.orientation_in(face, edge) for face in faces]
    piece = edge
    try:
        parameter = edge.Curve.parameter(point)
        t0, t1 = edge.FirstParameter, edge.LastParameter
        parameter = min(max(parameter, t0), t1)
        step = (t1 - t0) * 1e-3
        lo, hi = max(t0, parameter - step), min(t1, parameter + step)
        if hi - lo > 1e-12:
            piece = Part.Edge(edge.Curve, lo, hi)
            if edge.Orientation == "Reversed":
                piece.reverse()
    except Exception:
        piece = edge
    return blend.frame(info.shape, piece, faces, orientations)


def chain_points(info, refs, chain=True):
    """[(edge name, reversed, start position, end position, run)] of a Variable row's edges
    (Tangent Chain on: with the edges tangent to them), positions 0..1 along their run
    (fillet_core.runs), as the radius points are measured; [] when they cannot be laid out."""
    try:
        layout = Layout(info, refs, chain)
    except Exception:
        return []
    out = []
    for k, run in enumerate(layout.runs):
        bounds = run["bounds"]
        for j, (name, _edge, rev) in enumerate(layout.edges_of(k)):
            out.append((name, rev, bounds[j], bounds[j + 1], k))
    return out


def run_count(info, refs, chain=True):
    """How many runs a Variable row's edges fall into (0 when they cannot be laid out)."""
    found = chain_points(info, refs, chain)
    return 1 + max(k for *_x, k in found) if found else 0


def run_lengths(info, refs, chain=True):
    """[length of each run] of a Variable row (mm)."""
    try:
        return [run["length"] for run in Layout(info, refs, chain).runs]
    except Exception:
        return []


def point_at(info, refs, position, chain=True, run=0):
    """(edge name, 3D point) at `position` (0..1) along run `run` of a Variable row, or None."""
    for name, rev, s0, s1, k in chain_points(info, refs, chain):
        if k == run and position <= s1 + 1e-9:
            edge = blend.element(info.shape, name)
            fraction = (position - s0) / (s1 - s0) if s1 - s0 > TOL else 0.0
            return name, _point_on(edge, rev, min(max(fraction, 0.0), 1.0))
    return None


def position_of(info, refs, point, chain=True):
    """(run, position 0..1 along it) of a Variable row nearest to a clicked 3D point, or
    None."""
    import Part

    best = None
    probe = Part.Vertex(point)
    for name, rev, s0, s1, run in chain_points(info, refs, chain):
        edge = blend.element(info.shape, name)
        try:
            dist, pairs, _info = edge.distToShape(probe)
            foot = pairs[0][0]
        except Exception:
            continue
        try:
            p_foot = edge.Curve.parameter(foot)
            lo, hi = edge.FirstParameter, min(max(p_foot, edge.FirstParameter), edge.LastParameter)
            from_first = Part.Edge(edge.Curve, lo, hi).Length if hi - lo > 1e-12 else 0.0
        except Exception:
            from_first = (foot - edge.valueAt(edge.FirstParameter)).Length
        along = edge.Length - from_first if rev else from_first
        fraction = along / edge.Length if edge.Length > TOL else 0.0
        position = s0 + (s1 - s0) * min(max(fraction, 0.0), 1.0)
        if best is None or dist < best[0]:
            best = (dist, run, position)
    return None if best is None else (best[1], best[2])


CLOSED_END = 0.02  # a loop's start and end arrows this far (of its length) from its start


def variable_spots(info, row, refs, toward=None, chain=True):
    """The drag arrows of a Variable row: one at its start and one at its end (on its first
    run: Start and End Radius are the same for every run), one at each radius point (on its
    run), each where the round starts at that place: [spot] as blend.arrow_spots gives,
    "what" = "start" / "end" / "pt<k>". A loop starts and ends at one spot: its two arrows
    stand a little apart (CLOSED_END), each on its own side."""
    closed = False
    try:
        layout = Layout(info, refs, chain)
        closed = bool(layout.runs and layout.runs[0]["closed"])
    except Exception:
        pass
    edge_at = CLOSED_END if closed else 0.0
    marks = [("start", 0, edge_at)]
    for k, point in enumerate(row.get("points", [])):
        marks.append(("pt%d" % k, core.point_run(point), float(point[0])))
    marks.append(("end", 0, 1.0 - edge_at))
    spots = []
    for what, run, position in marks:
        found = point_at(info, refs, min(max(position, 0.0), 1.0), chain, run)
        if found is None:
            continue
        name, point = found
        data = _frame_at(info, name, point)
        if data is None:
            continue
        spot = blend.diagonal_spot(dict(data, point=point), what, blend.fillet_per_unit(data))
        if spot is not None:
            spots.append(spot)
            continue
        index = 0
        if toward is not None:
            index = blend.toward_face(data["normals"], toward)
        half = max(data["gamma"] / 2.0, math.radians(5))
        spots.append(
            {
                "what": what,
                "point": point,
                "direction": data["into"][index],
                "lift": data["normals"][index],
                "per_unit": min(max(1.0 / math.tan(half), 0.2), 5.0),
            }
        )
    return spots


def chord_per_unit(info, refs):
    """How far the arrow of a Chord Length row moves for 1 mm of chord. The arrow is
    diagonal (blend.diagonal_spot): a chord c is a radius c / (2 cos(gamma / 2)), whose
    middle moves blend.fillet_per_unit per mm of radius. On a face arrow (faces nearly back
    to back): the round starts c / (2 sin(gamma / 2)) from the edge."""
    names = blend.blended_edges(info, refs[:1]) or blend.blended_edges(info, refs)
    data = info.frame(names[0]) if names else None
    if data is None:
        return 1.0
    half = max(data["gamma"], 1e-3) / 2.0
    if blend.diagonal(data) is not None:
        k = blend.fillet_per_unit(data) / (2.0 * max(math.cos(half), 0.1))
        return k if abs(k) >= 0.05 else math.copysign(0.05, k)
    return min(max(1.0 / (2.0 * math.sin(half)), 0.2), 5.0)
