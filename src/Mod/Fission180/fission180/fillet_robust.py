# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillets and chamfers the kernel refuses in one run, built another way. No Qt.

OpenCASCADE builds a fillet / chamfer of every picked edge in one run and gives up on all of
them when one spot does not work ("BRep_API: command not done"). Fusion's kernel is more
forgiving, and the book's steps rely on it (wave 7, book parity report, pattern 5). When the
one run fails, retry() tries, in this order, and takes the first that gives a sound solid:

  thread   the step before the blend is a modeled thread (the book: "drag the Thread before
           the Chamfer so the thread runs into the chamfer"; a face whose edges include a
           thread's). OpenCASCADE cannot blend an edge the thread's grooves cut through, at
           any size. The blend is built on the part as it is under the thread (its cylinders
           at the thread's diameter, without the grooves: thread.blank()), on the edges the
           picked ones are pieces of, and the grooves are cut again afterwards: exactly the
           solid a blend of the threaded part is (cutting the grooves and cutting the bevel
           are both removals; adding a round between the thread and a shoulder commutes
           with the grooves the same way). Edges only the thread made (the groove's own
           outline on the end face) are left as they are: there is nothing to bevel on
           them once the bevel is deeper than the thread, and Fusion's Tangent Chain and
           face picks do not mean them.
  refine   faces in one plane and edges in one line that an earlier step left split
           (a Combine or a pattern without Refine) are merged first; the blend is the same.
  chains   the picked edges fall into groups that do not touch each other. Each group is
           built on its own, one after the other. Groups that do not touch give the same
           solid whatever the order, so this is not another result: only another route.
           A group the kernel cannot build on its own either is built
  sections   from its cross-section swept along the edge (fillet_section.py: the bevel
             that runs past where a face narrows, the Tensegrity Tower's 20 mm chamfer), or
  turns      its inside corners first, then its outside edges (_in_turn: the kernel gives
             up where the two kinds meet at a point with a third, unpicked edge).
  runout   a picked edge ends on the flat end face of a tube (a cylinder with the material
           inside) that the blend runs past: the Tesla Turbine's inlet starts in the middle of
           the housing's top, and its 6.35 mm round is wider than the sliver of the tube's end
           face it would end on. OpenCASCADE gives up there at almost every size, the part
           clean or not. The blend is built on the tube's cylinder passed right through the
           other face's (or on the part with the tube made longer past its end) and ends
           flush with the end face's plane, as Fusion ends it (fillet_runout.py).
  tolerance  the part itself is not clean (an earlier boolean of faces that touch along a
           line left edges that do not lie on their faces: the Tesla Turbine's housing): the
           blend is built on a copy whose tolerances are widened to 0.001 mm (_loosened).
  overhang   (a group's last route) the round of its inside corners runs off a face next to
             its edge: Fusion builds it cut flush by the face it runs into (Luca, 2026-12-15:
             rounds on the foot of a prism standing on a cylinder's top, wider than the
             ledge, cut by the cylinder's wall). The face is made longer past its rim, the
             kernel's one run builds the group there (outside edges picked with it and
             their corners too), and it is cut back to the part's outline
             (fillet_section.extension); else, inside corners only, the fill is swept from
             the section, mitred at corners and trimmed (fillet_section.overhang).
             first() takes it too for an edge whose blend has nowhere to land
             (_past_faces), which it refused before.

A result the kernel calls valid but whose edges need millimetre tolerances is no result
(blown(): sound() and blend.trial() refuse it, and the routes build the blend instead); nor
is one that leaves the room a blend of its edges has (strays(): a round that ran off the face
it lands on and cut into one beyond, as OpenCASCADE's variable fillet does where its constant
one refuses; or a new face out of the box of the faces it changed). Every route's result is
checked so (sound()), and the search for the largest size that fits sees it.

What is never done: blending the edges of one group one by one (corners where blends of
one kind meet would come out differently from the one run, and from Fusion), or leaving
out the edges that do not work (Fusion fails the whole feature; so does Fission 180, but it
says how many edges are in the way and which: blockers()).

first() is asked BEFORE the kernel's one run: OpenCASCADE can take ten seconds and more to
give up on a blend (or to hand back a solid that is not one), and a dialog that looks for
the largest size that fits asks for many sizes. It refuses at once what has nowhere to land
(fillet_section.misses), tries first the group that was in the way at the last size, and
takes the other routes straight away where the one run is known to fail.

fillet_sets.kernel() calls retry() when its one run fails; blend.trial() (the plain Fillet /
Chamfer) goes through it too and remembers in used() that FreeCAD's own step cannot build
this (the dialog and the timeline then use Fission 180's step: fillet_sets).
"""

import contextlib
import math
import time

from . import blend, edge_kind, fillet_section, kernel_blend
from . import merge_faces, shape_read
from .i18n import tjoin, tr, trn

TOL = 1e-6
ON_TOL = 1e-5  # an edge lies on another one when its points are this near
# Finding the edges that cannot be blended even on their own (for the refusal's words only)
# is bounded by their number, so a slow computer says the same as a fast one; seconds are
# only a guard against a part on which every single try takes long.
ALONE_MOST = 16
CHAIN_BUDGET = 10.0

_STATE = {
    "source": None,
    "used": None,
    "blockers": [],
    "twins": [],
    "ungrooved": [],  # the part without its threads' grooves (_without_threads)
    "between": [],  # the part under a thread with the blends since it (_blank_with_blends)
    "told": [],  # what a program without the steps is told of a part's threads (thread_facts)
    "given": None,  # and in that program: (the part, what it was told)
    "refined": [],
    "fails": {},  # (part token, kind, sizes) -> True: groups that failed on their own
    "sections": 0,
    "turns": 0,
    "memo": [],
    "suspects": [],
    "tables": [],
    "clean": [],
    "why": "",
    "passed": [],
    "overhang": 0,
    "runout": 0,  # groups fillet_runout built in this blend
    "corners": {},  # (shape, kind, group) -> the one run builds that corner at a small size
    "plain": False,  # the group just built was the kernel's one run of it on the part itself
    "pick": None,
    "tokens": [],  # (hash, part, token): _shape_token
    "next_token": 0,  # (kind, shape, items) of the blend first() / retry() build (_picking)
}
_KEEP_CORNERS = 64
_KEEP_TOKENS = 16
_KEEP_TWINS = 3
_KEEP_FAILS = 400
_KEEP_MEMO = 6
_KEEP_SUSPECTS = 12
_KEEP_TABLES = 4
_KEEP_CLEAN = 6
_KEEP_PASSED = 4


class Refused(blend.BlendError):
    """No route builds it. `.blockers`: the edges (names on the blended shape) in the way,
    when building group by group found them."""

    def __init__(self, text, blockers=(), why=""):
        super().__init__(text)
        self.blockers = list(blockers)
        # "lands": the blend would run off the face next to these edges; "tangent": no
        # corner left at an end; "together": each builds alone, not with the others;
        # "corner": the picked edges meet at a corner where these blends do not fit together
        # (the kernel's one run builds that corner at a smaller size)
        self.why = why


@contextlib.contextmanager
def source(feature):
    """While a blend of `feature`'s shape is built: retry() can look at the step itself
    (is it a modeled thread?) and not only at its solid."""
    before = _STATE["source"]
    _STATE["source"] = feature
    try:
        yield
    finally:
        _STATE["source"] = before


def used():
    """The route the last successful retry() took ("thread", "refine", "chains", "sections",
    "turns", "overhang", "runout", "tolerance"; "seam": the one run's solid, mended), or None
    when the kernel's one run worked."""
    return _STATE["used"]


def mended():
    """The one run's solid had a fault that was put right (blend_seam)."""
    _STATE["used"] = "seam"


def reset():
    _STATE["used"] = None
    _STATE["blockers"] = []
    _STATE["passed"] = []


def blockers():
    """Edge names (on the blended shape) the last failed retry() found in the way."""
    return list(_STATE["blockers"])


@contextlib.contextmanager
def _picking(kind, shape, items):
    """While first() / retry() build the blend of `items` on `shape` by their routes:
    sound(result, shape) asks strays() about it (and only then: a check of a solid made
    after the blend, or by a caller of its own, is not this blend's)."""
    before = _STATE["pick"]
    _STATE["pick"] = (kind, shape, list(items or ()))
    try:
        yield
    finally:
        _STATE["pick"] = before


def _picked_for(base):
    pick = _STATE["pick"]
    if pick is None or not pick[2]:
        return None
    try:
        return pick if pick[1] is base or pick[1].isSame(base) else None
    except Exception:
        return None


# -- checks and matching ---------------------------------------------------------------------
def sound(result, base, kind=None, items=None):
    """A solid result worth keeping: closed, valid, and not more pieces than before; and,
    for the blend of `items` (of `kind`), or the one first() / retry() are building on
    `base` (every route's result is checked here), one strays() finds nothing wrong with."""
    try:
        if result is None or result.isNull() or not result.Solids:
            return False
        if len(result.Solids) > max(1, len(base.Solids)):
            return False
        if not all(shell.isClosed() for solid in result.Solids for shell in solid.Shells):
            return False
        valid = bool(result.isValid()) and not blown(result, base)
        if valid:
            pick = (kind, base, items) if items is not None else _picked_for(base)
            if pick is not None and pick[2] and strays(pick[0], result, base, pick[2]):
                valid = False
    except Exception:
        return False
    if not valid:
        kernel_blend.put_back(base)
    else:
        kernel_blend.used(base)
        # remembered (the object itself, so it cannot be mistaken for another) until the
        # next blend starts (reset): passed() spares the caller checking it again
        _STATE["passed"].insert(0, result)
        del _STATE["passed"][_KEEP_PASSED:]
    return valid


BLOWN = 0.1  # mm: a blend's result whose edges need a tolerance above this is not one


def blown(result, base):
    """True when `result` counts as valid but its edges and corners need tolerances far
    above the part's (more than BLOWN mm, and ten times the part's own): OpenCASCADE's
    blend that "succeeds" with a solid it cannot use itself. The three inside corners at the
    foot of Luca's prism on a cylinder's top (2 mm ledge), 1.5 to 3.59 mm: valid, but its
    edges at 6 to 14 mm, faces crossing (BOPCheck), and the part common with it was empty;
    the corners had bitten into the prism's unpicked upright edges. And True when a round
    face's edge runs past its seam (blend_seam.past_seam): the picture is right, the volume is
    not, and a cut through the solid gives nothing. False when it cannot be told."""
    from . import blend_seam

    try:
        if result.getTolerance(1) > max(BLOWN, 10.0 * own_tolerance(base)):
            return True
    except Exception:
        return False
    return blend_seam.past_seam(result)


def own_tolerance(base):
    """The largest tolerance of `base` as it was before a blend was tried on it: OpenCASCADE writes larger ones into
    corners the result shares with the part, and measured afterwards the part's own seemed as large as the result's (a
    bevel at a ball: 1.4 mm passed for sound)."""
    return kernel_blend.own_tolerance(base)


def passed(result):
    """True when `result` is the very solid sound() found valid during this blend (since the
    last reset): checking it again (isValid, a quarter of a second on a part of 150 faces,
    seconds on bigger ones) would give the same answer."""
    return any(kept is result for kept in _STATE["passed"])


# -- a blend stays where its edges' blend can be ----------------------------------------------
# A fillet / chamfer takes material off at outside edges and adds it in inside corners, next to
# the picked edges, landing on the edges' own faces. OpenCASCADE's variable fillet "succeeds"
# where its round runs off the face it should land on (a plate 5 thick, its front top edge
# rounded from 10 down to 1 mm: valid, its tolerances fine, but the round runs off the front
# face and cuts into the plate's bottom; the constant 6 mm round there is refused, the dialog's
# search took 10 as the largest that fits; independent check, 2026-12-16). strays() refuses
# such a result in sound(), so every route and the search for the largest size see it.

# A face away from the edges that lost more than this part of its area (and this many mm2) was
# cut into: the plate's round, 5.01 mm at its start on the 5 mm front face, cuts 2e-6 mm2 off
# its bottom (5 mm: nothing), so the largest start that fits comes out 5.00, as the constant
# radius's does; an unchanged face the kernel or a boolean made anew measures the same to
# about 1e-13 of its area.
STRAY_AREA = 1e-10
STRAY_AREA_MM2 = 1e-7
STRAY_MOST = 4000  # faces changed: past this many the check is not made (it would take long)
STRAY_SURFACE = 1e-5  # mm: two faces lie on one surface (_same_surface)
STRAY_GAP = 0.01  # mm (and 1e-4 of the box's diagonal) a box is made larger by
STRAY_TANGENT = math.cos(math.radians(1.0))  # an edge runs on smoothly (blend.tangent_chain)


def strays(kind, result, base, items):
    """Why `result` is not the blend of `items` ((edge index on `base`, size 1, size 2)) of
    `base`, in a few words ("" when nothing is wrong, or it cannot be told):

    - "runs off": a face of the part that touches none of the blended edges (neither lies
      along one nor meets one at its end) lost area: the blend ran off the face it lands on
      and cut into (or covered) one beyond it. Faces that only grow are fine (an inside
      corner's round past the rim of a ledge, cut flush by the wall it runs into: bug 5); so
      is a face cut only where a round ends (_round_end): past a free end of the blended
      edges (beyond the plane square to the edge there), by that end's round and within its
      reach. A round wider than the chamfer its end is on runs on past it into the top face,
      as in Fusion (book_params_units); beside the edges, between their ends, only the faces
      along them may lose area (the plate's round off its front face cuts the bottom there).
    - "too far": a face the result has anew reaches out of the box of the faces the blend
      changed (measured on the edges' curves, within STRAY_GAP).
    - "wrong way": the part is bigger with only outside edges blended, or smaller with only
      inside corners (_wrong_way).

    The blended edges are the picked ones and those OpenCASCADE carries the blend on to (edges
    of the changed faces that run on smoothly from them). Only faces the blend changed are
    looked at (the part's own faces are the result's own where it left them alone): 16-50 ms
    on a plate with 144 holes (150 faces; isValid of the same result 0.15-0.27 s), 0.15-0.5 s
    on one with 1500 (isValid 7-17 s; up to 500 of its holes' edges rounded at once)."""
    try:
        return _strays(kind, result, base, items)
    except Exception:
        return ""


def _strays(kind, result, base, items):
    table, code = _table(base), shape_read.of("hashCode")
    if "face_hash" not in table:
        faces = base.Faces
        by_hash = {}
        for face in faces:
            by_hash.setdefault(code(face), []).append(face)
        table["faces"], table["face_hash"] = faces, by_hash
    faces, by_hash = table["faces"], table["face_hash"]
    out_faces = result.Faces
    out_hash = {}
    for face in out_faces:
        out_hash.setdefault(code(face), []).append(face)
    gone = [f for f in faces if not _among(out_hash, f)]
    new = [g for g in out_faces if not _among(by_hash, g)]
    if not gone and not new:
        return ""
    if len(gone) + len(new) > STRAY_MOST:
        return ""
    ends, free = _blended_ends(base, items, gone)
    nears = {}

    def near(face):
        if id(face) not in nears:
            nears[id(face)] = any(_among(ends, v) for v in face.Vertexes)
        return nears[id(face)]

    keys, gone_on, new_on = {}, {}, {}
    for face in gone:
        keys[id(face)] = _surface_key(face)
        gone_on.setdefault(keys[id(face)], []).append(face)
    for face in new:
        keys[id(face)] = _surface_key(face)
        new_on.setdefault(keys[id(face)], []).append(face)

    def on(face, group):
        """The faces of `group` on `face`'s surface (its key's group)."""
        key = keys[id(face)]
        if key is None:
            return []  # (a face FreeCAD gives no surface for: on none)
        if len(key) > 1:
            return group  # (a key that says the surface: every face of the group is on it)
        return [f for f in group if _same_surface(face, f)]

    seen = set()
    for face in gone:
        if id(face) in seen or keys[id(face)] is None or near(face):
            continue
        lost = on(face, gone_on[keys[id(face)]])
        seen.update(id(f) for f in lost)
        if any(near(f) for f in lost):
            continue  # (one surface with a face the blend lands on: cannot be told apart)
        before = sum(f.Area for f in lost)
        kept = on(face, new_on.get(keys[id(face)], []))
        after = sum(g.Area for g in kept)
        if after < before - (STRAY_AREA * before + STRAY_AREA_MM2):
            try:
                ends_here = bool(free) and _round_end(
                    lost, kept, free, gone, new, keys, gone_on, new_on, on
                )
            except Exception:
                ends_here = False  # (cannot be told: it ran off, as the rule says)
            if ends_here:
                continue  # (cut where a round ends, past a narrow end face: book_params_units)
            return "runs off"  # no-tr
    import FreeCAD as App

    # What the result has anew lies among the faces the blend changed: an outside edge's
    # blend only takes material off; its round lies between its two faces, a corner's mitre
    # on the face both rounds land on, a round's end on the end face it cuts; an inside
    # corner's fills the corner between two of the part's faces, cut flush by the wall it runs
    # into past a rim (bug 5). (Not "within the size of the edges": where two inside rounds
    # meet round a 60 degree corner their mitre reaches twice the radius from it, past a
    # slanting end face further still.) The changed faces' box from their geometry: a shape
    # FreeCAD has shown carries its display mesh, and BoundBox is then the mesh's (a slot's
    # half circle of radius 5 came out 0.0016 mm short at the mesh's finest).
    around = App.BoundBox()
    for face in gone:
        around.add(face.optimalBoundingBox(False, False))
    if not around.isValid():
        return ""
    around.enlarge(STRAY_GAP + 1e-4 * around.DiagonalLength)
    # (by their edges: a face's own optimalBoundingBox is its surface's over the face's
    # parameter rectangle, past where the face is trimmed: a round cut off by the part's
    # bottom reached 0.01 mm below it where the solid did not. The part's own edges, left as
    # they were, are not measured: a plate's top face keeps its 144 holes' rims)
    if "edge_hash" not in table:
        by_edge = {}
        for edge in table["edges"]:
            by_edge.setdefault(edge.hashCode(), []).append(edge)
        table["edge_hash"] = by_edge
    done = set()
    for face in new:
        for edge in face.Edges:
            key = edge.hashCode()
            if key in done:
                continue
            done.add(key)
            if _among(table["edge_hash"], edge):
                continue
            try:
                box = edge.optimalBoundingBox(False, False)
            except Exception:
                continue  # (a degenerated edge: a point, on the faces around it)
            if not around.isInside(box):
                return "too far"  # no-tr
    return "wrong way" if _wrong_way(base, items, gone, new) else ""  # no-tr


def _wrong_way(base, items, gone, new):
    """True when the blend added material though each of its edges is an outside one, or took some though each is an
    inside corner: a bevel deeper than the hole its edge is the rim of filled the hole's rim up instead. The edges a
    blend runs on to count too, and an edge that changes from one to the other allows both."""
    import Part

    from . import blend

    # (the changed faces, the old ones turned over, close around what came and what went)
    change = Part.makeCompound(new + [face.reversed() for face in gone]).Volume
    if abs(change) <= 1e-9 * abs(base.Volume) + 1e-6:
        return False
    info, seen = blend.info_of(base), set()
    for item in items:
        for name in info.chain("Edge%d" % item[0]):
            if name in seen:
                continue
            seen.add(name)
            for place in (0.5, 0.05, 0.95):
                data = info.frame(name, place)
                if data is None or data["convex"] == (change < 0):
                    return False
    return bool(seen)


def _among(by_hash, shape):
    """True when `shape` is one of the shapes in `by_hash` ({hashCode: [shapes]})."""
    found = by_hash.get(shape_read.of("hashCode")(shape))
    return bool(found) and any(shape_read.of("isSame")(shape, other) for other in found)


def _blended_ends(base, items, gone):
    """({hashCode: [vertices]}, [(vertex, direction)]): the ends of the edges of `base` the
    blend of `items` acts on: theirs, and those of every edge of the changed faces `gone` that
    runs on smoothly from one of them (OpenCASCADE's fillet carries on along a tangent chain);
    and the free ends among them, where the blend stops (the end of one blended edge only),
    each with the unit tangent of its edge there pointing out of the edge."""
    from . import blend

    taken, ends, at = {}, {}, {}  # edges; their ends; vertex hash -> [(vertex, other edge)]
    queue, order = [], []

    def take(edge):
        taken.setdefault(edge.hashCode(), []).append(edge)
        queue.append(edge)
        order.append(edge)
        for vertex in edge.Vertexes:
            if not _among(ends, vertex):
                ends.setdefault(vertex.hashCode(), []).append(vertex)

    for item in items:
        edge = _edge(base, item[0])
        if not _among(taken, edge):
            take(edge)
    others = {}
    for face in gone:
        for edge in face.Edges:
            if _among(taken, edge) or _among(others, edge):
                continue
            others.setdefault(edge.hashCode(), []).append(edge)
            for vertex in edge.Vertexes:
                at.setdefault(vertex.hashCode(), []).append((vertex, edge))
    while queue:
        edge = queue.pop()
        for vertex in edge.Vertexes:
            here = None
            for point, other in at.get(vertex.hashCode(), ()):
                if not point.isSame(vertex) or _among(taken, other):
                    continue
                try:
                    if here is None:
                        here = blend._end_tangent(edge, vertex)
                    smooth = abs(here.dot(blend._end_tangent(other, vertex))) > STRAY_TANGENT
                except Exception:
                    smooth = False  # (a degenerated edge: no direction)
                if smooth:
                    take(other)
    return ends, _free_ends(order)


def _round_end(lost, kept, free, gone, new, keys, gone_on, new_on, on):
    """True when the faces `lost` (on one surface, touching no blended edge; `kept` is what
    the result has of them) lost area only where a round ends: cut off by the blend's own face
    at a free end of the blended edges, past that end (beyond the plane square to the edge
    there) and no further from the edge's line than that blend face reaches past it.

    A round of 1.27 mm on an upright edge whose top end is on a 0.508 mm chamfer of the top
    edge runs on past the chamfer and cuts the corner of the top face (as in Fusion; book
    scenario book_params_units, 0.1.0-beta.4.4.1 built it): the top face touches no blended
    edge, but what it lost lies above the upright edge's end, within the round. The plate's
    Variable round that runs off its 5 mm front face cuts the bottom beside the edge, between
    its ends: still refused. A cut far from the round, past an end or not: refused."""
    old = _unique_edges(lost)
    now = _unique_edges(kept)
    old_hash, now_hash = _hashed(old), _hashed(now)
    changed = [e for e in old if not _among(now_hash, e)]
    added = [e for e in now if not _among(old_hash, e)]
    # what cut the faces: new edges that are not what is left of one of their old ones
    trace = [e for e in added if not _on_any(e, changed)]
    if not trace:
        return False  # (a face the blend took whole, or cannot be told: not a round's end)
    points = []
    for edge in trace:
        points += [v.Point for v in edge.Vertexes] + _samples(edge)
    corners = [v.Point for v in _unique_vertices(kept)]
    for edge in changed:  # what is gone of the old edges
        for point in [v.Point for v in edge.Vertexes] + _samples(edge):
            if not _survives(point, corners, added):
                points.append(point)
    # the blend's own faces (on none of the changed faces' surfaces) that made the cut
    own = [g for g in new if not on(g, gone_on.get(keys[id(g)], []))]
    traced = _hashed(trace)
    cutters = [g for g in own if any(_among(traced, e) for e in g.Edges)]
    if not cutters:
        return False
    rules = []  # (end point, direction out of the edge, how far the round reaches there)
    for vertex, out in free:
        there = _faces_at(vertex, gone)
        if not there:
            continue
        beside = []  # edges of the result's faces on the surfaces of the faces at the end
        for face in there:
            for g in on(face, new_on.get(keys[id(face)], [])):
                beside += g.Edges
        beside_hash = _hashed(beside)
        at_end = [g for g in cutters if any(_among(beside_hash, e) for e in g.Edges)]
        reach = None
        for g in at_end:
            for v in g.Vertexes:
                offset = v.Point - vertex.Point
                along = offset.dot(out)
                if along >= -STRAY_SURFACE:
                    side = (offset - out * along).Length
                    reach = side if reach is None else max(reach, side)
        if reach is not None:
            rules.append((vertex.Point, out, reach + STRAY_GAP))
    if not rules:
        return False
    for point in points:
        if not any(_past(point, end, out, reach) for end, out, reach in rules):
            return False
    return True


def _past(point, end, out, reach):
    offset = point - end
    along = offset.dot(out)
    return along >= -STRAY_SURFACE and (offset - out * along).Length <= reach


def _hashed(shapes):
    by_hash = {}
    for shape in shapes:
        by_hash.setdefault(shape.hashCode(), []).append(shape)
    return by_hash


def _unique_edges(faces):
    seen, out = {}, []
    for face in faces:
        for edge in face.Edges:
            if not _among(seen, edge):
                seen.setdefault(edge.hashCode(), []).append(edge)
                out.append(edge)
    return out


def _unique_vertices(faces):
    seen, out = {}, []
    for face in faces:
        for vertex in face.Vertexes:
            if not _among(seen, vertex):
                seen.setdefault(vertex.hashCode(), []).append(vertex)
                out.append(vertex)
    return out


def _on_any(edge, edges):
    """True when `edge` lies on one of `edges` (a piece of it, or all of it)."""
    import Part

    try:
        points = [Part.Vertex(p) for p in _samples(edge)]
    except Exception:
        return False
    for other in edges:
        try:
            if all(other.distToShape(p)[0] <= ON_TOL for p in points):
                return True
        except Exception:
            continue
    return False


def _survives(point, corners, edges):
    """True when `point` is still on the boundary of the faces: at one of their `corners`,
    or on one of their new `edges`."""
    import Part

    if any((point - corner).Length <= ON_TOL for corner in corners):
        return True
    vertex = Part.Vertex(point)
    for edge in edges:
        try:
            if edge.distToShape(vertex)[0] <= ON_TOL:
                return True
        except Exception:
            continue
    return False


def _faces_at(vertex, faces):
    """The faces of `faces` that have `vertex` as a corner."""
    return [f for f in faces if any(v.isSame(vertex) for v in f.Vertexes)]


def _free_ends(edges):
    """[(vertex, direction)]: the ends of `edges` that are the end of only one of them (a
    closed edge has none), with the edge's unit tangent there pointing out of it."""
    count = {}  # vertex hash -> [[vertex, number of edge ends there, direction]]
    for edge in edges:
        try:
            if edge.isClosed():
                continue
            first, last = edge.FirstParameter, edge.LastParameter
            start, stop = edge.valueAt(first), edge.valueAt(last)
        except Exception:
            continue
        for vertex in edge.Vertexes:
            at_start = (vertex.Point - start).Length < (vertex.Point - stop).Length
            try:
                out = edge.tangentAt(first if at_start else last)
                if out.Length < 1e-12:
                    out = None
                else:
                    out.normalize()
                    if at_start:
                        out = out * -1.0
            except Exception:
                out = None  # (no direction: not an end the blend can be said to stop at)
            entries = count.setdefault(vertex.hashCode(), [])
            for entry in entries:
                if entry[0].isSame(vertex):
                    entry[1] += 1
                    break
            else:
                entries.append([vertex, 1, out])
    return [
        (vertex, out)
        for entries in count.values()
        for vertex, number, out in entries
        if number == 1 and out is not None
    ]


def _rounded(*values):
    return tuple(round(v, 6) + 0.0 for v in values)


def _canonical(direction):
    """A line's direction with the sign that makes its first clear component positive."""
    for c in (direction.x, direction.y, direction.z):
        if abs(c) > 1e-9:
            return direction * (1.0 if c > 0 else -1.0)
    return direction


def _surface_key(face):
    """A key two faces on one surface share (numbers rounded to 1e-6: faces on one surface
    carry the very same ones), (type,) for a surface the key does not say (then
    _same_surface tells), or None when FreeCAD gives the face no surface."""
    try:
        surface = face.Surface
    except Exception:
        return None
    kind = type(surface).__name__
    try:
        if kind == "Plane":
            n = _canonical(surface.Axis)
            return (kind,) + _rounded(n.x, n.y, n.z, n.dot(surface.Position))
        if kind == "Cylinder":
            n = _canonical(surface.Axis)
            c = surface.Center
            c = c - n * c.dot(n)  # (the axis's point nearest the origin)
            return (kind,) + _rounded(n.x, n.y, n.z, c.x, c.y, c.z, surface.Radius)
        if kind == "Sphere":
            c = surface.Center
            return (kind,) + _rounded(c.x, c.y, c.z, surface.Radius)
        if kind == "Toroid":
            n, c = _canonical(surface.Axis), surface.Center
            return (kind,) + _rounded(
                n.x, n.y, n.z, c.x, c.y, c.z, surface.MajorRadius, surface.MinorRadius
            )
        if kind == "Cone":
            n, c = _canonical(surface.Axis), surface.Apex
            return (kind,) + _rounded(n.x, n.y, n.z, c.x, c.y, c.z, abs(surface.SemiAngle))
        if kind in ("BSplineSurface", "BezierSurface"):
            nu, nv = surface.NbUPoles, surface.NbVPoles
            a, b = surface.getPole(1, 1), surface.getPole(nu, nv)
            return (kind, nu, nv) + _rounded(a.x, a.y, a.z, b.x, b.y, b.z)
    except Exception:
        pass
    return (kind,)


def _same_surface(a, b):
    """True when faces `a` and `b` lie on one surface (points of b's surface on a's, within
    STRAY_SURFACE): for the surfaces _surface_key does not say."""
    if a is b:
        return True
    sa, sb = a.Surface, b.Surface
    if type(sa).__name__ != type(sb).__name__:
        return False
    u0, u1, v0, v1 = b.ParameterRange
    for fu, fv in ((0.25, 0.25), (0.75, 0.3), (0.4, 0.75)):
        point = sb.value(u0 + (u1 - u0) * fu, v0 + (v1 - v0) * fv)
        u, v = sa.parameter(point)
        if (sa.value(u, v) - point).Length > STRAY_SURFACE:
            return False
    return True


def _shape_key(shape):
    try:
        return _hash(shape)
    except Exception:
        return None


def _hash(shape):
    """shape.hashCode(): a number from the shape's address in memory, so a part made after
    another one was freed can get the same number (a test makes them collide here)."""
    return shape.hashCode()


def _shape_token(shape):
    """A number for this very part (isSame) that no other part gets, ever: the key of what
    is remembered about a part's groups (_STATE "fails", "suspects", "corners"). Those were
    keyed by hashCode() alone, so a new part at a freed part's address would have been
    refused at sizes the old part failed at. The last _KEEP_TOKENS parts are held (so their
    addresses cannot be reused while they are); one that drops out takes its number with it.
    None when the shape gives no hash."""
    code = _shape_key(shape)
    if code is None:
        return None
    tokens = _STATE["tokens"]
    for i, (known_code, known, token) in enumerate(tokens):
        if known_code != code:
            continue
        try:
            same = known is shape or known.isSame(shape)
        except Exception:
            same = False
        if same:
            tokens.insert(0, tokens.pop(i))
            return token
    _STATE["next_token"] += 1
    token = _STATE["next_token"]
    tokens.insert(0, (code, shape, token))
    del tokens[_KEEP_TOKENS:]
    return token


def _samples(edge, count=5):
    first, last = edge.FirstParameter, edge.LastParameter
    return [edge.valueAt(first + (last - first) * (i + 0.5) / count) for i in range(count)]


def _table(shape):
    """What is asked of one part again and again while its blend is tried by several
    routes: its edges (FreeCAD builds the list anew at every `shape.Edges`), their boxes,
    and which are inside corners. Kept for the last few parts."""
    key = _shape_key(shape)
    for known_key, source_shape, table in _STATE["tables"]:
        try:
            if key is not None and known_key == key and source_shape.isSame(shape):
                return table
        except Exception:
            continue
    edges = shape.Edges
    boxes = []
    box_of = shape_read.of("BoundBox")
    for edge in edges:
        try:
            box = box_of(edge)
            boxes.append((box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax))
        except Exception:
            boxes.append(None)
    table = {"edges": edges, "boxes": boxes, "convex": {}, "by_hash": {}}
    if key is not None:
        _STATE["tables"].insert(0, (key, shape, table))
        del _STATE["tables"][_KEEP_TABLES:]
    return table


def _box_of(edge):
    box = edge.BoundBox
    return (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)


def _inside_box(inner, outer, tol):
    return not (
        inner[0] < outer[0] - tol
        or inner[1] < outer[1] - tol
        or inner[2] < outer[2] - tol
        or inner[3] > outer[3] + tol
        or inner[4] > outer[4] + tol
        or inner[5] > outer[5] + tol
    )


def carrier(shape, edge, tol=ON_TOL):
    """Index (1-based) of the edge of `shape` that `edge` lies on (the same edge, or one it
    is a piece of), or 0. The shortest such edge wins."""
    import Part

    try:
        box = _box_of(edge)
        points = [Part.Vertex(p) for p in _samples(edge)]
    except Exception:
        return 0
    table = _table(shape)
    best, best_length = 0, None
    for i, candidate in enumerate(table["edges"], start=1):
        try:
            other = table["boxes"][i - 1]
            if other is None or not _inside_box(box, other, tol):
                continue
            if any(candidate.distToShape(p)[0] > tol for p in points):
                continue
            length = candidate.Length
        except Exception:
            continue
        if best_length is None or length < best_length:
            best, best_length = i, length
    return best


def pieces(target, edge, tol=ON_TOL):
    """Indexes (1-based) of the edges of `target` that lie on `edge` (the same edge, or what
    is left of it after a blend beside it shortened or cut it)."""
    import Part

    found = []
    try:
        box = _box_of(edge)
    except Exception:
        return found
    table = _table(target)
    for i, candidate in enumerate(table["edges"], start=1):
        try:
            other = table["boxes"][i - 1]
            if other is None or not _inside_box(other, box, tol):
                continue
            if all(edge.distToShape(Part.Vertex(q))[0] <= tol for q in _samples(candidate)):
                found.append(i)
        except Exception:
            continue
    return found


def _edge(shape, index):
    return _table(shape)["edges"][index - 1]


def _convex(shape, index):
    """True for an outside (convex) edge, False for an inside corner, None when the edge
    is smooth or cannot be told."""
    table = _table(shape)
    if index not in table["convex"]:
        try:
            data = blend.frame(shape, table["edges"][index - 1])
        except Exception:
            data = None
        table["convex"][index] = None if data is None else bool(data["convex"])
    return table["convex"][index]


def _first_face_probe(shape, edge):
    """A point just inside the first of `edge`'s two faces (the face a two-distance
    chamfer measures its first distance on), or None."""
    try:
        data = blend.frame(shape, edge)
        if data is None:
            return None
        return data["point"] + data["into"][0] * 1e-3
    except Exception:
        return None


def _carry_item(shape, item, target, tol=ON_TOL):
    """`item` (edge index of `shape`, size 1, size 2) as an item of `target`, or None when
    the edge is not on it. The two sizes keep their face (chamfer) when they differ."""
    import Part

    index, a, b = item
    edge = _edge(shape, index)
    found = carrier(target, edge, tol)
    if not found:
        return None
    if abs(a - b) > 1e-12:
        probe = _first_face_probe(shape, edge)
        try:
            faces = blend.faces_of(target, _edge(target, found))
            if probe is not None and len(faces) == 2:
                near = [f.distToShape(Part.Vertex(probe))[0] for f in faces]
                if near[1] + 1e-9 < near[0]:
                    a, b = b, a
        except Exception:
            pass
    return (found, a, b)


def _merge(items):
    """One item per edge (pieces of one edge carried onto it name it several times)."""
    seen, out = set(), []
    for index, a, b in items:
        if index in seen:
            continue
        seen.add(index)
        out.append((index, a, b))
    return out


def groups(shape, items):
    """The items in groups whose edges touch each other (share a vertex); two groups never
    touch. Order: as picked."""
    found = []  # [items], [vertex points]
    for item in items:
        edge = _edge(shape, item[0])
        try:
            ends = [v.Point for v in edge.Vertexes]
        except Exception:
            ends = []
        hits = [g for g in found if any((p - q).Length < TOL for p in ends for q in g[1])]
        if not hits:
            found.append([[item], list(ends)])
            continue
        first = hits[0]
        first[0].append(item)
        first[1].extend(ends)
        for other in hits[1:]:
            first[0].extend(other[0])
            first[1].extend(other[1])
            found.remove(other)
    return [g[0] for g in found]


# -- the routes --------------------------------------------------------------------------------
THREAD_BLENDS = 8  # fillet / chamfer steps looked through between a blend and its thread


def _thread_source(shape):
    """The modeled Thread step whose solid `shape` is, or the one under the fillet / chamfer
    steps whose solid `shape` is (a thread chamfered at one end first, then filleted at the
    other: the independent verifier, 2026-12-16), or None."""
    from . import thread

    feature = _STATE["source"]
    if feature is not None:
        return _thread_under(feature)
    try:
        import FreeCAD as App

        doc = App.ActiveDocument
        for obj in doc.Objects if doc is not None else []:
            if thread.is_thread(obj) and obj.Modeled and obj.Shape.isSame(shape):
                return obj
        for obj in doc.Objects if doc is not None else []:
            if _blend_step(obj) and obj.Shape.isSame(shape):
                found = _thread_under(obj)
                if found is not None:
                    return found
    except Exception:
        pass
    return None


def _blend_step(obj):
    """True for a fillet / chamfer step (FreeCAD's or Fission 180's)."""
    try:
        from . import fillet_sets

        return blend.is_blend(obj) or fillet_sets.is_sets(obj)
    except Exception:
        return False


def _thread_under(step):
    """`step` when it is a modeled Thread step; the modeled Thread under it when only fillet /
    chamfer steps (THREAD_BLENDS at most) stand between them; else None."""
    from . import thread

    try:
        for _n in range(THREAD_BLENDS + 1):
            if step is None:
                return None
            if thread.is_thread(step):
                return step if step.Modeled else None
            if not _blend_step(step):
                return None
            step = getattr(step, "BaseFeature", None)
    except Exception:
        return None
    return None


def thread_twin(feature):
    """(blank, grooves) of a modeled Thread step (and the modeled threads right before it):
    the part with the threads' cylinders at their diameter but without grooves, and the
    grooves as a solid to cut again. None when it cannot be worked out."""
    from . import thread

    try:
        shape = feature.Shape
        key = (feature.Document.Name, feature.Name, shape.hashCode())
    except Exception:
        return None
    for known, source_shape, twin in _STATE["twins"]:
        try:
            if known == key and source_shape.isSame(shape):
                return twin
        except Exception:
            continue
    chain, step = [], feature
    while step is not None and thread.is_thread(step) and step.Modeled:
        chain.append(step)
        step = step.BaseFeature
    if not chain or step is None:
        return None
    try:
        blank = step.Shape
        tools = []
        for one in reversed(chain):
            tools.extend(thread.grooves(one, blank))
            blank = thread.blank(one, blank)
        if blank.isNull() or not blank.Solids:
            return None
        if any(thread.one_face_of(one) for one in chain):
            # A thread with one face per flank (thread.OneFacePerSide): "blank minus threaded
            # part" passed the volume check but put the grooves wrong under a fillet 1.5 at
            # the bottom of a thread chamfered at its top (13 of 90 points, 2026-12-18); the
            # threads' own cutting solids (thread.grooves: the Thread step's, kept by
            # thread.parts) cut them right, and are not built again.
            import Part

            grooves = tools[0] if len(tools) == 1 else Part.makeCompound(tools)
        else:
            grooves = _grooves_of(blank, shape, tools)
        if grooves is None:
            return None
    except Exception:
        return None
    twin = (blank, grooves)
    _STATE["twins"].insert(0, (key, shape, twin))
    del _STATE["twins"][_KEEP_TWINS:]
    return twin


def _grooves_of(blank, shape, tools):
    """The grooves of a modeled thread as a solid to cut again: the blank minus the threaded
    part when the kernel makes that difference (it is exactly what the threads took), else
    the threads' own cutting solids (`tools`, thread.grooves). The difference is not to be
    trusted when its volume is not the volume the threads took: on the Pizza Cutter's End
    Cap (1/4-20 on a quarter-inch shank) the kernel handed back the whole blank, and the
    chamfer dragged after its thread was refused ("would fail there")."""
    import Part

    took = blank.Volume - shape.Volume
    try:
        grooves = blank.cut(shape)
        if (
            not grooves.isNull()
            and grooves.Solids
            and abs(grooves.Volume - took) <= 1e-3 * max(abs(took), 1e-6) + 1e-6
        ):
            return grooves
    except Exception:
        pass
    if not tools:
        return None
    return tools[0] if len(tools) == 1 else Part.makeCompound(tools)


def _cut_grooves(result, grooves):
    """`result` with the grooves cut (a compound of cutting solids: one after the other)."""
    if grooves.ShapeType == "Compound":
        for tool in grooves.Solids:
            result = result.cut(tool)
        return result
    return result.cut(grooves)


# -- threads with cuts and holes made after them ----------------------------------------------
# A modeled thread's grooves only take material away, and so do the cuts, holes, bevels and
# rounds after it: the grooves can be cut last just as well. So the part is built again from
# before its first modeled thread without the grooves (a tapped hole drilled plain), the blend
# made on that, and everything the threads took is cut again. Checked before it is used: that
# part with its grooves cut is the part being blended (its volume). A step that adds
# material only counts when it adds none where a groove was cut (it would be cut again).
HISTORY = 40  # steps looked through
SEAM_TURN = 17.0  # degrees


def _history(shape):
    """The steps of `shape`'s body up to the one whose solid `shape` is, from the first one
    with a modeled thread on; [] when there is none."""
    from . import thread

    step = _STATE["source"]
    try:
        if step is None:
            import FreeCAD as App

            doc = App.ActiveDocument
            for obj in doc.Objects if doc is not None else []:
                if hasattr(obj, "BaseFeature") and obj.Shape.isSame(shape):
                    step = obj
                    break
        if step is None or not step.Shape.isSame(shape):
            return []
        steps, first = [], None
        while step is not None and len(steps) < HISTORY:
            steps.append(step)
            if getattr(step, "BaseFeature", None) is None:
                break
            if thread.is_thread(step):
                modeled = bool(step.Modeled)
            else:
                modeled = step.TypeId == "PartDesign::Hole" and _hole_threaded(step)
            if modeled and not getattr(step, "Suppressed", False):
                first = len(steps)
            step = step.BaseFeature
        return list(reversed(steps[:first])) if first else []
    except Exception:
        return []


def _hole_threaded(step):
    return bool(step.Threaded and step.ModelThread)


def _drilled(step):
    """What a modeled tapped Hole step drills without its thread (body coordinates): the
    tap drill's cylinder (a pipe thread's cone) and the countersink or counterbore at each centre. The drill's
    point is left out: the step's whole tool is cut again after the blend."""
    import Part

    from . import hole

    body = hole.owner_body(step)
    radius, depth = step.Diameter.Value / 2.0, step.Depth.Value
    solids = []
    for centre, direction in hole.centres(step):
        start = hole.to_local(body, centre)
        along = _unit_vector(hole.to_local(body, centre + direction) - start)
        if step.Tapered:  # (a modeled pipe thread)
            lean = math.tan(math.radians(step.TaperedAngle.Value))
            drill = Part.makeCone(radius, max(radius - depth / lean, 0.0), depth, start, along)
        else:
            drill = Part.makeCylinder(radius, depth, start, along)
        cut, wide = str(step.HoleCutType), step.HoleCutDiameter.Value / 2.0
        if cut == "Counterbore" and wide > radius:
            head = Part.makeCylinder(wide, step.HoleCutDepth.Value, start, along)
        elif cut == "Countersink" and wide > radius:
            half = math.radians(step.HoleCutCountersinkAngle.Value / 2.0)
            head = Part.makeCone(wide, radius, (wide - radius) / math.tan(half), start, along)
        elif cut == "None":
            head = None
        else:
            return []
        whole = drill if head is None else drill.fuse(head)
        # (turned about its axis: with its seam where Part puts it, the drill cut nothing out of
        # the Pizza Cutter's revolved Wheel Bracket, and no error; turned by any angle, right)
        whole.rotate(start, along, SEAM_TURN)
        solids.append(whole)
    return solids


def _unit_vector(vector):
    return vector * (1.0 / vector.Length)


def _boxes_meet(a, b, gap):
    return not (
        a.XMin > b.XMax + gap
        or b.XMin > a.XMax + gap
        or a.YMin > b.YMax + gap
        or b.YMin > a.YMax + gap
        or a.ZMin > b.ZMax + gap
        or b.ZMin > a.ZMax + gap
    )


def _repeated(step):
    """[(original step, transform)] for the copies a pattern or mirror of features makes, or
    None when it is of another kind (faces, bodies, built again where they land)."""
    from . import pattern

    kind, options = pattern.read(step)
    if options.get("pattern_type") != "features" or options.get("compute") == "adjust":
        return None
    originals = [obj for obj, _sub in options.get("objects") or []]
    if not originals or not all(pattern.is_add_sub(o) for o in originals):
        return None
    moves = pattern.placements(kind, options)
    return [(original, move) for move in moves for original in originals]


def _cut_by(step, move=None):
    """(what a step takes from the part without its threads, what is cut again after the
    blend), or None when it cannot be told. Both lists of solids; `move`: where a pattern
    puts a copy of the step."""
    from . import pattern

    tool = pattern.add_sub_shape(step).Solids
    again = []
    if step.TypeId == "PartDesign::Hole" and _hole_threaded(step):
        tool, again = _drilled(step), tool
    if not tool:
        return None
    if move is not None:
        tool = [pattern._moved(one, move) for one in tool]
        again = [pattern._moved(one, move) for one in again]
    return tool, again


def _thread_boxes(steps):
    """The boxes of what the modeled threads of `steps` take away."""
    from . import pattern, thread

    boxes = []
    for step in steps:
        if thread.is_thread(step):
            if step.Modeled:
                boxes.extend(tool.BoundBox for tool in thread.grooves(step))
        elif step.TypeId == "PartDesign::Hole" and _hole_threaded(step):
            boxes.extend(solid.BoundBox for solid in pattern.add_sub_shape(step).Solids)
        elif pattern.is_pattern(step):
            for original, move in _repeated(step) or []:
                if original.TypeId == "PartDesign::Hole" and _hole_threaded(original):
                    boxes.extend(solid.BoundBox for solid in _cut_by(original, move)[1])
    return boxes


def _reaches_thread(boxes, shape, items):
    """True when a picked edge, or the blend on it, comes near a modeled thread (_thread_boxes):
    elsewhere the threads are not in the blend's way."""
    for index, a, b in items:
        edge = _edge(shape, index).BoundBox
        if any(_boxes_meet(edge, box, max(a, b) + ON_TOL) for box in boxes):
            return True
    return False


def _apply(step, move, work, tools):
    """`work` with what `step` adds or takes (at `move`: a pattern's copy), without its thread,
    which goes to `tools`. None when it cannot be done, or when it adds material where a
    groove was cut (it would be cut again)."""
    from . import pattern

    found = _cut_by(step, move)
    if found is None:
        return None
    solids, again = found
    if pattern.is_subtractive(step):
        tools.extend(again)
        left = work.cut(solids)
        return left if left.Volume < work.Volume - 1e-9 else None
    for solid in solids:
        for one in tools:
            if _boxes_meet(solid.BoundBox, one.BoundBox, TOL) and solid.common(one).Volume > 1e-6:
                return None
    return work.fuse(solids)


def _without_threads(steps, shape):
    """(the part of `steps` without the grooves of its modeled threads, what to cut again as a
    list of solids), or None when a step between cannot be built again. Kept for the last
    parts (a groove cut takes a second)."""
    from . import pattern, thread

    key = _shape_key(shape)
    for known, source_shape, found in _STATE["ungrooved"]:
        try:
            if known == key and source_shape.isSame(shape):
                return found
        except Exception:
            continue
    found = None
    try:
        work, tools = steps[0].BaseFeature.Shape, []
        for step in steps:
            if getattr(step, "Suppressed", False):
                continue
            if thread.is_thread(step):
                if step.Modeled:
                    tools.extend(thread.grooves(step, work))
                    work = thread.blank(step, work)
                continue
            if _blend_step(step):
                work = _rebuilt(step, work)
            elif pattern.is_pattern(step):
                copies = _repeated(step)
                if copies is None:
                    work = None
                for original, move in copies or []:
                    work = _apply(original, move, work, tools)
                    if work is None:
                        break
            elif pattern.is_add_sub(step):
                work = _apply(step, None, work, tools)
            else:
                work = None
            if work is None or work.isNull() or len(work.Solids) != 1:
                work = None
                break
        if work is not None and tools and work.isValid():
            work = work.Solids[0]
            again = _cut_grooves(work, _compound(tools))
            change = abs(work.Volume - shape.Volume)
            if abs(again.Volume - shape.Volume) <= 1e-5 * shape.Volume + 0.02 * change:
                found = (work, tools)
    except Exception:
        found = None
    _STATE["ungrooved"].insert(0, (key, shape, found))
    del _STATE["ungrooved"][_KEEP_TWINS:]
    return found


def _compound(solids):
    import Part

    return Part.makeCompound(solids)


def _rim_of(shape, item, blank):
    """The item of `blank` for a picked edge a groove made on the rim of a hole or a shaft's
    end: the one edge of `blank` that every other edge of that rim lies on (the same loop of the
    face round it), or None when there is no such single edge."""
    edge, found = _edge(shape, item[0]), set()
    every = _table(shape)["edges"]
    for face in blend.faces_of(shape, edge):
        for wire in face.Wires:
            loop = wire.Edges
            if not any(edge.isSame(one) for one in loop):
                continue
            for one in loop:
                index = next((i for i, e in enumerate(every, 1) if e.isSame(one)), 0)
                carried = _carry_item(shape, (index, item[1], item[2]), blank) if index else None
                if carried is not None and _edge(blank, carried[0]).isClosed():
                    found.add(carried)
    return found.pop() if len(found) == 1 else None


def _under_threads(kind, shape, items, tag, once):
    """The blend of `items` on a part with modeled threads and other steps after them (or a
    modeled tapped hole), built on the part without the grooves, which are cut again. None
    when no thread is near the picked edges or it cannot be built so."""
    import Part

    given = _given(shape)
    steps = _history(shape) if given is None else ()
    if not steps and given is None:
        return None
    try:
        if not _reaches_thread(_thread_boxes(steps) if given is None else given["boxes"], shape, items):
            return None
    except Exception:
        return None
    if given is not None and given["under"] is UNSAID:
        from . import tries_outside

        raise tries_outside.CannotSay()
    found = _without_threads(steps, shape) if given is None else given["under"]
    if found is None:
        return None
    blank, tools = found
    carried, lost = [], []
    for item in items:
        one = _carry_item(shape, item, blank)
        if one is not None:
            carried.append(one)
            continue
        # an edge a groove made longer (it cut away the shank that stood on it): the piece of
        # it the part has without the groove
        inner = pieces(blank, _edge(shape, item[0]))
        if inner and abs(item[1] - item[2]) <= 1e-12:
            carried.extend((index, item[1], item[2]) for index in inner)
            continue
        # an edge a groove made (a turn of the thread running out): the blend of the edge it
        # runs through passes over it. Any other edge that is lost: not built this way.
        edge = _edge(shape, item[0])
        middle = Part.Vertex(edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0))
        near = [t for t in tools if _boxes_meet(t.BoundBox, middle.BoundBox, ON_TOL * 10)]
        if not any(tool.distToShape(middle)[0] <= ON_TOL * 10 for tool in near):
            return None
        lost.append(item)
    if not carried:
        # (a click on the rim of a tapped hole can land on a groove's edge alone: a person sees
        # one rim)
        carried = [one for one in (_rim_of(shape, item, blank) for item in lost) if one]
    return _blend_then_groove(kind, shape, blank, _compound(tools), _merge(carried), tag, once, True)


def _through_thread(kind, shape, items, tag, once):
    result = _on_thread(kind, shape, items, tag, once)
    if result is None:
        result = _under_threads(kind, shape, items, tag, once)
    return result


def _under_its_thread(shape):
    """(the part `shape` as it is under its modeled thread, the grooves to cut again), or None."""
    given = _given(shape)
    if given is not None:
        return given["on"]
    feature = _thread_source(shape)
    if feature is None:
        return None
    twin = thread_twin(feature)
    if twin is None:
        return None
    blank, grooves = twin
    try:
        direct = feature.Shape.isSame(shape)
    except Exception:
        return None
    if not direct:
        # fillet / chamfer steps stand between the thread and this blend (a bolt chamfered at
        # its other end first): they are built again on the blank, the blend after them
        blank = _blank_with_blends(feature, shape, blank, grooves)
        if blank is None:
            return None
    return blank, grooves


def _on_thread(kind, shape, items, tag, once):
    found = _under_its_thread(shape)
    if found is None:
        return None
    blank, grooves = found
    carried = [_carry_item(shape, item, blank) for item in items]
    carried = _merge([c for c in carried if c is not None])
    return _blend_then_groove(kind, shape, blank, grooves, carried, tag, once)


def _by_other_routes(kind, blank, items, tag, once):
    """The blend of `items` on `blank` group by group, as on any part without threads (the
    Wheel Bracket's flat: outside corners and the inside one at its shank), or None. What the
    routes note of a refusal is about `blank`: the caller's notes are put back."""
    kept = {key: _STATE[key] for key in ("why", "blockers", "used", "plain", "pick")}
    try:
        with source(None):
            _STATE["pick"] = (kind, blank, list(items))
            return _by_groups(kind, blank, items, tag, once)[0]
    finally:
        _STATE.update(kept)


def _blend_then_groove(kind, shape, blank, grooves, carried, tag, once, routes=False):
    """The blend of `carried` on `blank` (the part `shape` without its threads' grooves), the
    grooves cut again; None when it does not build or is not sound. `routes`: where the
    kernel's one run fails on `blank`, group by group is tried too."""
    if not carried:
        return None  # only edges the thread itself made
    if kind == "fillet" and any(abs(a - b) > 1e-12 for _i, a, b in carried):
        return None  # a radius that changes along the edge: its ends are not the blank's
    try:
        try:
            result = once(kind, blank, carried, tag)
        except Exception:
            result = _by_other_routes(kind, blank, carried, tag, once) if routes else None
            if result is None:
                return None
        # (the blend is judged where it is built, on the part under the thread: cut again,
        # the grooves' faces in the strip the bevel lands on lose area though no picked edge
        # touches them, the turns of a thread's flank 1 to 5 mm up a 3 mm chamfer's shaft)
        if strays(kind, result, blank, carried):
            return None
        result = _cut_grooves(result, grooves)
        if result.ShapeType != "Solid" and len(result.Solids) == 1:
            result = result.Solids[0]
        result = _crests_whole(result, shape)
    except Exception:
        return None
    pick, _STATE["pick"] = _STATE["pick"], None
    try:
        return result if sound(result, shape) else None
    finally:
        _STATE["pick"] = pick


def _crests_whole(result, shape):
    """`result` with each thread's crest one sound face again (thread.tidied). `shape`: the
    solid the blend was asked of; its step and those before it are looked through."""
    from . import thread

    try:
        given = _given(shape)
        return thread.tidied(result, _crests(shape) if given is None else given["bands"])
    except Exception as exc:
        from . import log

        log("the crest of the thread stays in pieces (%s)" % exc)
        return result


def _crests(shape):
    """What the crests of the modeled threads under `shape` lie on (thread.crest_bands)."""
    from . import thread

    steps, seen = [], set()
    step = _STATE["source"] or _step_of(shape) or _thread_source(shape)
    while step is not None and step.Name not in seen:
        seen.add(step.Name)
        if thread.is_thread(step) and step.Modeled and not getattr(step, "Suppressed", False):
            steps.append(step)
        step = getattr(step, "BaseFeature", None)
    return [band for step in steps for band in thread.crest_bands(step)]


# -- the same in a program that has the part and not its steps ----------------------------------------
UNSAID = "not looked for: no edge of the blend is near a thread"  # no-tr


def thread_facts(shape, names, reach):
    """What the routes read from the steps under `shape` (source()) about its modeled threads, for the program beside this
    one, which has only its solid (given): (shapes in one compound, the rest), or None without such a thread. (Without it that
    program knew no thread, and called each size on the rim of a tapped hole too big, 2026-12-31.) `names`: the edges and
    faces of the blend, `reach`: how far it goes at most; the part without grooves is made only where that is near."""
    if _history(shape):
        boxes = _thread_boxes(_history(shape))
    elif _thread_source(shape) is not None:
        boxes = []
    else:
        return None
    around = [blend.element(shape, name) for name in names]
    near = any(_boxes_meet(one.BoundBox, box, reach) for one in around if one is not None for box in boxes)
    key = (_shape_key(shape), near)
    for known, source_shape, found in _STATE["told"]:
        if known == key and source_shape.isSame(shape):
            return found
    import Part

    on, under = _under_its_thread(shape), _without_threads(_history(shape), shape) if near else UNSAID
    bands = _crests(shape)
    shapes = list(on or ())
    if near and under is not None:
        shapes += [under[0], _compound(under[1])]
    shapes += [Part.Face(band["surface"]) for band in bands]
    facts = {
        "on": on is not None,
        "under": near and under is not None,
        "near": near,
        "boxes": [[b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax] for b in boxes],
        "bands": [
            dict(band, surface=None, origin=list(band["origin"]), axis=list(band["axis"])) for band in bands
        ],
    }
    found = _compound(shapes), facts
    _STATE["told"].insert(0, (key, shape, found))
    del _STATE["told"][_KEEP_TWINS:]
    return found


@contextlib.contextmanager
def given(shape, shapes, facts):
    """In that program, while a blend of `shape` is tried: thread_facts() of it."""
    import FreeCAD as App

    parts = shapes.SubShapes
    on = (parts.pop(0), parts.pop(0)) if facts["on"] else None
    under = None if facts["near"] else UNSAID
    if facts["under"]:
        under = parts.pop(0), parts.pop(0).SubShapes
    boxes = [App.BoundBox(*box) for box in facts["boxes"]]
    bands = [
        dict(band, surface=face.Surface, origin=App.Vector(*band["origin"]), axis=App.Vector(*band["axis"]))
        for band, face in zip(facts["bands"], parts)
    ]
    _STATE["given"] = shape, {"on": on, "under": under, "boxes": boxes, "bands": bands}
    try:
        yield
    finally:
        _STATE["given"] = None


def _given(shape):
    known = _STATE["given"]
    return known[1] if known is not None and known[0].isSame(shape) else None


def _blank_with_blends(feature, shape, blank, grooves):
    """The part under the modeled Thread step `feature` (`blank`) with the fillet / chamfer
    steps between the thread and `shape` (their solid) built on it again, their picks carried
    to it; checked: its grooves cut, it is `shape` again (its volume). A blend after them
    is then built on it and the grooves cut, exactly as on the thread itself: a bolt chamfered
    at its top was rounded at its bottom at no size before (the independent verifier,
    2026-12-16). None when a step between cannot be built so (a Rule Fillet, a face picked,
    a Distance and Angle chamfer...). Kept for the last parts (a groove cut takes a second)."""
    key = (_shape_key(shape), _shape_key(blank))
    for known, pair, found in _STATE["between"]:
        try:
            if known == key and pair[0].isSame(shape) and pair[1].isSame(blank):
                return found
        except Exception:
            continue
    found = None
    try:
        steps, step = [], _STATE["source"] or _step_of(shape)
        while step is not None and step is not feature:
            steps.insert(0, step)
            step = getattr(step, "BaseFeature", None)
        if step is feature and steps and steps[-1].Shape.isSame(shape):
            work = blank
            for one in steps:
                work = _rebuilt(one, work)
                if work is None:
                    break
            if work is not None:
                # (the volume of a threaded part is integrated over its spline faces: the
                # same solid split into other faces measures a few millionths of it apart)
                again = _cut_grooves(work, grooves)
                change = abs(feature.Shape.Volume - shape.Volume)
                if abs(again.Volume - shape.Volume) <= 1e-5 * shape.Volume + 0.02 * change:
                    found = work
    except Exception:
        found = None
    _STATE["between"].insert(0, (key, (shape, blank), found))
    del _STATE["between"][_KEEP_TWINS:]
    return found


def _step_of(shape):
    """The fillet / chamfer step of the active design whose solid `shape` is, or None."""
    try:
        import FreeCAD as App

        doc = App.ActiveDocument
        for obj in doc.Objects if doc is not None else []:
            if _blend_step(obj) and obj.Shape.isSame(shape):
                return obj
    except Exception:
        pass
    return None


def _rebuilt(step, work):
    """The fillet / chamfer step `step` built again on `work` (the part under its thread with
    the steps before it), its picked edges carried there (each the piece of an edge of
    `work`), or None when that cannot be done."""
    from . import fillet_core, fillet_sets

    on = None  # (set below: the shape the step's picks are named on)

    def carried(names):
        out = []
        for name in names:
            if not name.startswith("Edge"):
                return None  # (a face: not carried)
            found = carrier(work, _edge(on, int(name[4:])))
            if not found:
                continue  # (a groove's own edge, as a whole end face picked has: the
                # caller checks that the grooves cut again give the part back)
            if "Edge%d" % found not in out:
                out.append("Edge%d" % found)
        return out or None

    with source(None):
        if fillet_sets.is_sets(step):
            base, spec, refs, refs2, features, features2 = fillet_sets.read(step)
            if refs2 or features or features2 or spec.get("mode", "fillet") != "fillet":
                return None
            on = base.Shape  # (what the picks are named on)
            groups = []
            for group in fillet_core.split_refs(spec, refs):
                names = carried(group)
                if names is None:
                    return None
                groups.append(names)
            spec = dict(spec, sets=[dict(row) for row in spec.get("sets", [])])
            flat, counts = fillet_core.join_refs(groups)
            for row, count in zip(spec["sets"], counts):
                row["count"] = count
            return fillet_sets.compute(work, spec, flat)
        if blend.is_blend(step):
            kind = blend.kind_of(step)
            base, names = blend.refs_of(step)
            on = base.Shape
            names = carried(names)
            if not names:
                return None
            return blend.trial(kind, blend.ShapeInfo(work), names, blend.read(step))
    return None


def _refined_shape(shape):
    """`shape` with the faces of one plane and the edges of one line merged, or None when
    nothing was split. Kept for the last few shapes: a search for the largest size that
    fits asks many times for the same part."""
    try:
        key = shape.hashCode()
    except Exception:
        key = None
    for known, source_shape, result in _STATE["refined"]:
        try:
            if key is not None and known == key and source_shape.isSame(shape):
                return result
        except Exception:
            continue
    result = None
    try:
        refined = merge_faces.refined(shape)
        if (
            not refined.isNull()
            and refined.Solids
            and (len(refined.Faces) < len(shape.Faces) or len(refined.Edges) < len(shape.Edges))
        ):
            result = refined
    except Exception:
        result = None
    if key is not None:
        _STATE["refined"].insert(0, (key, shape, result))
        del _STATE["refined"][_KEEP_TWINS:]
    return result


def _refined(kind, shape, items, tag, once):
    refined = _refined_shape(shape)
    if refined is None:
        return None
    carried = [_carry_item(shape, item, refined) for item in items]
    if any(c is None for c in carried):
        return None
    if kind == "fillet" and any(abs(a - b) > 1e-12 for _i, a, b in carried):
        return None
    try:
        result = once(kind, refined, _merge(carried), tag)
    except Exception:
        return None
    return result if sound(result, shape) else None


def _inside_outside(shape, items):
    """(inside, outside): the items on inside (concave) corners and on outside (convex)
    edges, or None when one cannot be told."""
    inside, outside = [], []
    for item in items:
        convex = _convex(shape, item[0])
        if convex is None:
            return None
        (outside if convex else inside).append(item)
    return inside, outside


def _edges_at(shape, vertex):
    """Indexes (1-based) of the edges of `shape` that end at `vertex`."""
    from . import edge_faces

    table = _table(shape)
    by_hash = table["by_hash"]
    if not by_hash:
        for i, candidate in enumerate(table["edges"], start=1):
            by_hash.setdefault(candidate.hashCode(), []).append((i, candidate))
    try:
        around = edge_faces.around(shape, vertex, "Edge")
    except Exception:
        around = []
    found = []
    for edge in around:
        for i, candidate in by_hash.get(edge.hashCode(), ()):
            if candidate.isSame(edge):
                found.append(i)
                break
    return found


def _mixed_open_corner(shape, items):
    """True when a point of the pick has a picked inside corner, a picked outside edge and
    one more sharp edge that is not picked: where OpenCASCADE's one run gives up (and
    takes many seconds to say so, or to give a broken solid)."""
    sides = _inside_outside(shape, items)
    if sides is None or not sides[0] or not sides[1]:
        return False
    inside = {item[0] for item in sides[0]}
    outside = {item[0] for item in sides[1]}
    seen = []
    for index in inside:  # (such a point is an end of an inside corner)
        for vertex in _edge(shape, index).Vertexes:
            if any((vertex.Point - p).Length < TOL for p in seen):
                continue
            seen.append(vertex.Point)
            around = _edges_at(shape, vertex)
            if not any(i in outside for i in around):
                continue
            for i in around:
                if i in inside or i in outside:
                    continue
                if _convex(shape, i) is not None:
                    return True
    return False


def _bridges(shape, half, carried, convex=True):
    """The new edges of `half` (made by the first run, on no edge of `shape`) that join two
    of the carried edges end to end, as items of their size: the top of a filled pocket
    corner between the two rim edges it shortened. With them the second run's bevel goes
    round the corner as one run's does; a new edge that touches only one carried edge is
    left (the bevel ends at the filled corner there). `convex`: the carried edges are
    outside edges, and so must the new ones be."""
    if not carried:
        return []
    ends = []  # (point, size 1, size 2) of every carried edge's ends
    for index, a, b in carried:
        if abs(a - b) > 1e-12:
            return []  # two distances: which face is the first one on a new edge?
        for vertex in _edge(half, index).Vertexes:
            ends.append((vertex.Point, a))
    taken = {index for index, _a, _b in carried}
    found = []
    for i, edge in enumerate(_table(half)["edges"], start=1):
        if i in taken:
            continue
        try:
            points = [v.Point for v in edge.Vertexes]
            if len(points) != 2:
                continue
            sizes = []
            for point in points:
                near = [size for q, size in ends if (q - point).Length < TOL * 10]
                if not near:
                    break
                sizes.append(near[0])
            if len(sizes) != 2 or abs(sizes[0] - sizes[1]) > 1e-12:
                continue
            if carrier(shape, edge, TOL * 10):
                continue  # an edge the part had before: not picked, so not blended
            if _convex(half, i) is not bool(convex):
                continue  # (the sides of a filled corner are inside edges: not the rim)
        except Exception:
            continue
        found.append((i, sizes[0], sizes[0]))
    return found


def _in_turn(kind, shape, items, tag, once):
    """A group with both inside corners and outside edges, built in two runs: the inside
    corners first, then the outside edges on what that left (the other order when that
    does not work). OpenCASCADE gives up where a filled inside corner and a cut outside
    edge meet at a point that has a third, unpicked edge (the far end of a pocket's
    corner when only the edges the view shows were window-picked: the Tensegrity). The
    two runs differ from one run only within one blend's size of such a point."""
    if kind == "fillet" and any(abs(a - b) > 1e-12 for _i, a, b in items):
        return None
    sides = _inside_outside(shape, items)
    if sides is None or not sides[0] or not sides[1]:
        return None
    for order, (first, second) in enumerate((sides, sides[::-1])):
        try:
            half = once(kind, shape, first, tag)
            if not sound(half, shape):
                continue
            carried = []
            for item in second:
                found = pieces(half, _edge(shape, item[0]), TOL * 10)
                if not found:
                    carried = None  # the first run used this edge up
                    break
                one = _carry_item(shape, item, half, TOL * 10)
                a, b = (one[1], one[2]) if one is not None else (item[1], item[2])
                carried.extend((index, a, b) for index in found)
            if not carried:
                continue
            carried = _merge(carried)
            tries = [carried]
            if order == 0:
                extra = _bridges(shape, half, carried)
                if extra:
                    tries.insert(0, carried + extra)
            for attempt in tries:
                try:
                    result = once(kind, half, attempt, tag)
                except Exception:
                    continue
                if sound(result, shape):
                    return result
        except Exception:
            continue
    return None


def _group(kind, shape, work, part, tag, once, alone):
    """One group of touching edges on `work` (`shape` with the groups before it done), or
    None. `alone`: it is the whole pick (the run that has just failed)."""
    if work is shape:
        here = list(part)
    else:
        here = [_carry_item(shape, item, work, TOL * 10) for item in part]
        if any(h is None for h in here):
            return None  # an earlier group changed these edges: they do touch
        here = _merge(here)
    routes = []
    if not alone:
        routes.append(("once", lambda: once(kind, work, here, tag)))
    # an edge that ends on a tube's end face the blend runs past (fillet_runout): right after
    # the one run, as in _retry, so that a size takes the same route whatever was tried
    # before it (a search for the largest size that fits went through here and refused
    # the Tesla Turbine's inlet at sizes _retry built)
    routes.append(("runout", lambda: _counted("runout", _run_out(kind, work, here, tag, once))))
    # the group's blend from its swept cross-section (fillet_section: straight edges and
    # circles on which the kernel's own blend runs off a face)
    routes.append(
        ("sections", lambda: _counted("sections", fillet_section.build(kind, work, here)))
    )
    in_turn = ("turns", lambda: _counted("turns", _turns(kind, work, here, tag, once)))
    if _mixed_open_corner(work, here) and not _corner_takes_one_run(kind, work, here, tag, once):
        routes.insert(0, in_turn)  # (the one run is likely to fail here, slowly)
    else:
        routes.append(in_turn)
    # the round of its inside corners runs off a face next to the edge: built cut flush by the
    # face it runs into (Fusion), last, so that nothing the routes above build changes
    routes.append(
        ("overhang", lambda: _counted("overhang", _overhang(kind, work, here, tag, once)))
    )
    _STATE["plain"] = False
    for name, route in routes:
        try:
            result = route()
        except Exception:
            result = None
        if result is not None and sound(result, shape):
            _STATE["plain"] = name == "once" and work is shape
            return result
    return None


def _overhang(kind, shape, items, tag, once):
    """A group whose inside corners' blend runs off a face next to the edge (past the rim of
    a ledge), built cut flush by the face it runs into, as Fusion does:

    - on the part with that face made longer past the rim (fillet_section.extension), by
      OpenCASCADE's one run, then cut back to the part's outline: the same blend, corners
      and all, as where the face is wide enough (an outside edge picked with them too:
      Luca's prism's vertical edge with its foot, the corner blended in that one run);
    - else, inside corners only, their fill swept from the section (fillet_section.overhang:
      corners mitred, trimmed to the outline). An outside edge is never built in a second
      run here: that corner would be each round on its own, cut flat.

    None when the group has no inside corner, or neither works."""
    if kind == "fillet" and any(abs(a - b) > 1e-12 for _i, a, b in items):
        return None
    sides = _inside_outside(shape, items)
    if sides is None or not sides[0]:
        return None
    result = _extended(kind, shape, items, tag, once)
    if result is not None or sides[1]:
        return result
    result = fillet_section.overhang(kind, shape, items)
    return result if result is not None and sound(result, shape) else None


def _extended(kind, shape, items, tag, once):
    """fillet_section.extension's wider part, blended in one run, cut back; or None."""
    made = fillet_section.extension(kind, shape, items)
    if made is None:
        return None
    wider, away = made
    carried = [_carry_item(shape, item, wider, TOL * 10) for item in items]
    if any(c is None for c in carried):
        return None
    try:
        built = once(kind, wider, _merge(carried), tag)
    except Exception:
        return None
    if not sound(built, wider):
        return None
    result = fillet_section.cut_back(built, away, shape)
    if result is None:
        return None
    try:
        # cut back, the part grows by no more than the blend on the wider part did (a cut
        # that left the plate on grew it by 2300 mm3 at 3.582 mm on the verifier's prism;
        # a removeSplitter'd face measures a few ten-thousandths of the fill apart)
        more = built.Volume - wider.Volume
        if result.Volume - shape.Volume > more + 0.01 * abs(more) + 1e-3:
            return None
    except Exception:
        return None
    return result if sound(result, shape) else None


def _turns(kind, shape, items, tag, once):
    """_in_turn(), only where the kernel's one run cannot build the group's corner at any
    size. Where it builds it at a smaller size (Luca, 2026-12-15: a triangular prism on a
    cylinder's top, its vertical edge and its foot picked, 3.59 mm each alone, 1.97 mm
    together), the two runs drew each round on its own, cut flat at the corner they share,
    and so a size that does not fit together looked as if it did: that corner is a limit
    of the size, refused, and the largest size that fits together is found as usual."""
    if _mixed_open_corner(shape, items) and _corner_takes_one_run(kind, shape, items, tag, once):
        _STATE["why"] = "corner"
        return None
    return _in_turn(kind, shape, items, tag, once)


def _corner_takes_one_run(kind, shape, items, tag, once):
    """True when the kernel's one run builds this group at a small size (0.1 mm, or half
    the smallest size asked): where its inside corner and outside edge meet is then a limit
    of the size, not a spot the one run cannot go at all. Asked once per part and group."""
    key = (_shape_token(shape), kind, tuple(sorted(int(i) for i, _a, _b in items)))
    memo = _STATE["corners"]
    if key[0] is not None and key in memo:
        return memo[key]
    found = False
    try:
        top = max(max(a, b) for _i, a, b in items)
        small = min(0.1, 0.5 * min(min(a, b) for _i, a, b in items))
        scale = small / top if top > 0 else 0.0
        if scale > 0:
            tiny = [(i, a * scale, b * scale) for i, a, b in items]
            found = sound(once(kind, shape, tiny, tag), shape)
    except Exception:
        found = False
    if key[0] is not None:
        if len(memo) > _KEEP_CORNERS:
            memo.clear()
        memo[key] = found
    return found


def _counted(name, result):
    if result is not None:
        _STATE[name] += 1
    return result


def _sizes_of(part):
    """A group's edges with their sizes, as a key: ((edge index, size 1, size 2), ...)."""
    return tuple(sorted((int(i), round(a, 9), round(b, 9)) for i, a, b in part))


def _suspect(shape_key, kind, part, add=False):
    """Is this group (of this part) one that was in the way a moment ago? `add`: it is now."""
    if shape_key is None:
        return False
    key = (shape_key, kind, frozenset(item[0] for item in part))
    known_ = key in _STATE["suspects"]
    if add and not known_:
        _STATE["suspects"].insert(0, key)
        del _STATE["suspects"][_KEEP_SUSPECTS:]
    return known_


def _by_groups(kind, shape, items, tag, once, ran=True):
    """(result or None, blockers). Group by group; the first group that cannot be built is
    in the way (its edges are the blockers) and ends the try: a refusal has to come
    quickly, and OpenCASCADE takes seconds to fail. A group that was in the way a moment
    ago (at another size: a search for the largest size that fits) is tried first.
    `ran`: the kernel's one run of the whole pick was tried and failed."""
    parts = groups(shape, items)
    work = shape
    shape_key = _shape_token(shape)
    parts.sort(key=lambda part: 0 if _suspect(shape_key, kind, part) else 1)  # (stable)
    fails = _STATE["fails"]
    for part in parts:
        # a group that failed on its own at these very sizes is not tried again (a dialog
        # asks for the same blend with other picks, its preview and OK). Only at these sizes:
        # a larger one can build where a smaller one does not (a round just past the rim of a
        # ledge, cut flush by the wall: Luca's prism's foot was refused at 3.59 mm once, and
        # then every size up to 4 mm, which all build; the independent verifier, 2026-12-16)
        key = (shape_key, kind, _sizes_of(part))
        blocked = ["Edge%d" % item[0] for item in part]
        if shape_key is not None and key in fails:
            return None, (blocked if len(parts) > 1 else [])
        result = _group(kind, shape, work, part, tag, once, ran and len(parts) == 1)
        if result is None:
            if shape_key is not None and work is shape:
                if len(fails) > _KEEP_FAILS:
                    fails.clear()
                fails[key] = True
            _suspect(shape_key, kind, part, add=True)
            if work is not shape and _group(kind, shape, shape, part, tag, once, False) is not None:
                # it builds on its own: it is the groups before it that left it no room
                # (four corners of a plate rounded by more than half its width). Saying
                # "1 of the 4 edges cannot be rounded; the other 3 can" was wrong there.
                _STATE["why"] = "together"
            return None, (blocked if len(parts) > 1 else [])
        work = result
    if len(parts) > 1:
        _STATE["plain"] = False
    return work, []


def _clean(shape):
    """False when the part itself is not clean: an earlier step left edges that do not lie
    on their faces within their tolerance (OpenCASCADE's check for booleans; the solid
    still counts as valid). Booleans of faces that touch along a line leave such edges (a
    tube as wide as the housing it is joined to, a hole that touches a bore: the Tesla
    Turbine's housing)."""
    table = _table(shape)
    if "clean" not in table:
        # (wave 7, the book replay) The verdict is kept apart from the table: the tables of
        # the last few parts are kept, the routes tried after this one ask for the tables
        # of their part-way solids, and the part's own table was gone at the next preview.
        # The check takes seconds on a part with a modeled thread (the Fire Piston's
        # chamfer on its threaded end face ran it at every second trial of a size).
        key = _shape_key(shape)
        verdict = None
        for i, (known_key, source_shape, clean) in enumerate(_STATE["clean"]):
            try:
                if key is not None and known_key == key and source_shape.isSame(shape):
                    verdict = clean
                    _STATE["clean"].insert(0, _STATE["clean"].pop(i))
                    break
            except Exception:
                continue
        if verdict is None:
            try:
                from .bop_check import bop_check

                bop_check(shape)  # (minutes on a one-face thread's faces)
                verdict = True
            except Exception:
                verdict = False
            if key is not None:
                _STATE["clean"].insert(0, (key, shape, verdict))
                del _STATE["clean"][_KEEP_CLEAN:]
        table["clean"] = verdict
    return table["clean"]


def _loosened(kind, shape, items, tag, once):
    """The blend on a copy of a part that is not clean (_clean), its tolerances widened to
    a thousandth of a millimetre (then five) so that the edges count as lying on their
    faces again. None when the part is clean, or it does not help."""
    if _clean(shape):
        return None
    for tolerance in (1e-3, 5e-3):
        try:
            loose = shape.copy()
            loose.fixTolerance(tolerance)
            result = once(kind, loose, items, tag)
            if sound(result, shape):
                return result
        except Exception:
            continue
    return None


def _run_out(kind, shape, items, tag, once):
    """fillet_runout.build(): a picked edge ends on a tube's end face that the blend runs
    past (the Tesla Turbine's inlet); None when that is not so or it does not work."""
    from . import fillet_runout

    try:
        return fillet_runout.build(kind, shape, items, tag, once)
    except Exception:
        return None


SMOOTH_END = math.radians(0.6)  # the faces count as running into each other below this


def _tangent_ends(shape, items):
    """Names of the picked edges at an end of which the two faces run into each other
    smoothly (no corner left) although they meet at a corner along the edge: a tube that
    leaves a round housing at a tangent. A blend of one size cannot end there, and
    OpenCASCADE builds none on such an edge at any size."""
    from . import edge_faces

    found = []
    for item in items:
        try:
            edge = _edge(shape, item[0])
            faces = blend.faces_of(shape, edge)
            if len(faces) != 2:
                continue
            first, last = edge.FirstParameter, edge.LastParameter
            for parameter in (first, last):
                point = edge.valueAt(parameter)
                normals = []
                for face in faces:
                    known = edge_faces.big(face)
                    if known is not None:
                        normals.append(known.normal(point))
                        continue
                    u, v = face.Surface.parameter(point)
                    normals.append(face.normalAt(u, v))
                if min(n.Length for n in normals) < 1e-9:
                    continue  # (a cone's tip, a sphere's pole: no direction there)
                if normals[0].getAngle(normals[1]) < SMOOTH_END:
                    found.append("Edge%d" % item[0])
                    break
        except Exception:
            continue
    return found


def _memo_key(kind, shape, items, tag):
    try:
        return (
            shape.hashCode(),
            kind,
            tag,
            tuple((int(i), round(a, 12), round(b, 12)) for i, a, b in items),
        )
    except Exception:
        return None


def known(kind, shape, items, tag=None):
    """What retry() made of this very blend a moment ago: ("built", solid),
    ("refused", Refused), or None. A dialog asks for the same blend several times (its
    preview, the step it becomes, OK) and a blend the kernel cannot build in one run can
    take it ten seconds to give up on: once is enough."""
    key = _memo_key(kind, shape, items, tag)
    if key is None:
        return None
    for known_key, source_shape, outcome, route in _STATE["memo"]:
        try:
            if known_key == key and source_shape.isSame(shape):
                if not isinstance(outcome, Refused):
                    _STATE["used"] = route
                    _STATE["blockers"] = []
                    return ("built", outcome)
                _STATE["used"] = None
                _STATE["blockers"] = list(outcome.blockers)
                return ("refused", outcome)
        except Exception:
            continue
    return None


def _remember(kind, shape, items, tag, outcome):
    key = _memo_key(kind, shape, items, tag)
    if key is None:
        return
    _STATE["memo"].insert(0, (key, shape, outcome, _STATE["used"]))
    del _STATE["memo"][_KEEP_MEMO:]


def first(kind, shape, items, tag, once):
    """What is known or quickly found about this blend BEFORE the kernel's one run, which
    can take ten seconds to give up (or to hand back a solid that is not one):

    - what retry() made of this very blend a moment ago;
    - an edge whose blend has nowhere to land (fillet_section.misses): an inside corner's
      round built cut flush by the face it runs into (_past_faces: overhang), else refused
      at once;
    - a group of the pick that was in the way a moment ago, at another size (a search for
      the largest size that fits): built alone first, and refused when it still fails;
    - a pick with a point where an inside corner, an outside edge and a third, unpicked
      edge meet (_mixed_open_corner): the one run fails on those, so the other routes are
      taken straight away.

    Returns the solid, None (nothing known: run the kernel) or raises Refused."""
    reset()
    before = known(kind, shape, items, tag)
    if before is not None:
        if before[0] == "built":
            return before[1]
        raise before[1]
    if not items:
        return None
    try:
        with _picking(kind, shape, items):
            result = _first(kind, shape, items, tag, once)
    except Refused as refused:
        _remember(kind, shape, items, tag, refused)
        raise
    if result is not None:
        _remember(kind, shape, items, tag, result)
    return result


def _first(kind, shape, items, tag, once):
    # Both edges of a flat band at half its width: a full round, which the kernel's one run
    # never builds (and the band's split edges look like tangent ends): built at once.
    result = _full_round_bands(kind, shape, items, tag, once)
    if result is not None:
        _STATE["used"] = "fullround"
        return result
    threaded = _thread_source(shape) is not None  # (its bevel lands on the part under it)
    shape_key = _shape_token(shape)
    # No size will do where the two faces run into each other at an end of the edge: said
    # at once (the kernel took 9 to 25 s to give up on the Tesla Turbine's inlet tube, and
    # a search for the largest size that fits would ask it a dozen times)
    tangent = _tangent_ends(shape, items)
    if tangent:
        result = _under_threads(kind, shape, items, tag, once)
        if result is not None:
            _STATE["used"] = "thread"
            return result
        _STATE["blockers"] = tangent
        raise Refused("command not done", tangent, "tangent")  # no-tr
    if not threaded:
        every = _table(shape)["edges"]
        missed = [
            "Edge%d" % item[0] for item in items if fillet_section.misses(kind, shape, item, every)
        ]
        if missed:
            # (the kernel builds none of them: their inside corners' rounds cut flush by the
            # face they run into, or refused at once)
            result = _under_threads(kind, shape, items, tag, once)
            if result is not None:
                # (a groove that runs out through the edge is not a face in the way)
                _STATE["used"] = "thread"
                return result
            result = _past_faces(kind, shape, items, tag, once, missed)
            if result is not None:
                _STATE["used"] = "overhang"
                return result
            # an inside corner whose round only runs past the rim of a ledge is not in the way
            # (built cut flush on its own): the words name the others (the vertical edge of
            # Luca's prism at 7 mm, its faces 6 mm long, and not its foot)
            missed = [
                name for name in missed if not _flush_alone(kind, shape, items, name, tag, once)
            ]
            if missed:
                # (an edge whose blend has nowhere to land even at the smallest size: no
                # smaller size helps, and the words must not say it does)
                never = [name for name in missed if _misses_at_any_size(kind, shape, items, name)]
                if never:
                    _STATE["blockers"] = never
                    raise Refused("command not done", never, "nowhere")  # no-tr
                _STATE["blockers"] = missed
                raise Refused("command not done", missed, "lands")  # no-tr
    if not threaded and _mixed_open_corner(shape, items):
        # (group by group, the groups that were in the way a moment ago first)
        return _retry(kind, shape, items, tag, once, "command not done", ran=False)  # no-tr
    if any(key[0] == shape_key and key[1] == kind for key in _STATE["suspects"]):
        # (a size too big for a thread's end was refused a moment ago: through the thread first
        # all the same, or every smaller size was refused too, "No smaller radius fits either")
        result = _through_thread(kind, shape, items, tag, once)
        if result is not None:
            _STATE["used"] = "thread"
            return result
        for part in groups(shape, items):
            if not _suspect(shape_key, kind, part):
                continue
            _STATE["why"] = ""
            built = _group(kind, shape, shape, part, tag, once, False)
            if built is None:
                blocked = ["Edge%d" % item[0] for item in part]
                _STATE["blockers"] = blocked if len(blocked) < len(items) else []
                corner = _STATE["why"] == "corner" and not _STATE["blockers"]
                raise Refused("command not done", _STATE["blockers"], "corner" if corner else "")  # no-tr
            if _STATE["plain"] and list(part) == list(items):
                # the whole pick, in its order, by the kernel's one run on the part itself and
                # found sound: the very solid the caller's own run would build next (blend.trial,
                # fillet_sets.kernel), checked the same way. Not built twice: a search for the
                # largest size that fits asks for a dozen sizes (the Tesla Turbine's inlet)
                return built
    return None


SMALLEST = 0.01  # mm: the smallest size the dialogs and the AI's search try (value_limits)


def _misses_at_any_size(kind, shape, items, name):
    """True when the blend of the picked edge `name` has nowhere to land even at SMALLEST (the
    face next to it ends right at the edge: a groove, a hole or another face comes up to it)."""
    for index, a, b in items:
        if "Edge%d" % index != name:
            continue
        top = max(a, b)
        if top <= 0:
            return False
        scale = min(1.0, SMALLEST / top)
        try:
            every = _table(shape)["edges"]
            return bool(fillet_section.misses(kind, shape, (index, a * scale, b * scale), every))
        except Exception:
            return False
    return False


def _flush_alone(kind, shape, items, name, tag, once):
    """True when the edge `name` of the pick is an inside corner whose blend _overhang builds
    on its own (cut flush past the rim of a ledge)."""
    for item in items:
        if "Edge%d" % item[0] != name:
            continue
        if _convex(shape, item[0]) is not False:
            return False
        try:
            return _overhang(kind, shape, [item], tag, once) is not None
        except Exception:
            return False
    return False


def _past_faces(kind, shape, items, tag, once, missed):
    """first(): a pick with edges whose blend would run past the end of a face next to them
    (`missed`, fillet_section.misses), built group by group: the groups with such an edge by
    _overhang only (the kernel's one run builds none of them, and takes seconds to say so),
    the others by the usual routes. None when a group cannot be built so."""
    work = shape
    _STATE["sections"] = _STATE["turns"] = _STATE["overhang"] = _STATE["runout"] = 0
    for part in groups(shape, items):
        if work is shape:
            here = list(part)
        else:
            here = [_carry_item(shape, item, work, TOL * 10) for item in part]
            if any(h is None for h in here):
                return None
            here = _merge(here)
        if any("Edge%d" % item[0] in missed for item in part):
            try:
                result = _overhang(kind, work, here, tag, once)
            except Exception:
                result = None
        else:
            result = _group(kind, shape, work, part, tag, once, False)
        if result is None or not sound(result, shape):
            return None
        work = result
    return work


def retry(kind, shape, items, tag, once, error):
    """The blend of `items` ((edge index, size 1, size 2)) on `shape` by another route, after
    the kernel's one run (`once(kind, shape, items, tag)`) failed with `error`. Returns the
    solid, or raises Refused (with the edges in the way when they were found)."""
    reset()
    before = known(kind, shape, items, tag)
    if before is not None:
        if before[0] == "built":
            return before[1]
        raise before[1]
    try:
        with _picking(kind, shape, items):
            result = _retry(kind, shape, items, tag, once, error)
    except Refused as refused:
        _remember(kind, shape, items, tag, refused)
        raise
    _remember(kind, shape, items, tag, result)
    return result


def _retry(kind, shape, items, tag, once, error, ran=True):
    result = _through_thread(kind, shape, items, tag, once)
    if result is not None:
        _STATE["used"] = "thread"
        return result
    result = _refined(kind, shape, items, tag, once)
    if result is not None:
        _STATE["used"] = "refine"
        return result
    tangent = _tangent_ends(shape, items)
    if tangent:
        _STATE["blockers"] = tangent
        raise Refused(str(error) or "command not done", tangent, "tangent")  # no-tr
    result = _run_out(kind, shape, items, tag, once)
    if result is not None:
        _STATE["used"] = "runout"
        return result
    result = _loosened(kind, shape, items, tag, once)
    if result is not None:
        _STATE["used"] = "tolerance"
        return result
    result = _full_round_bands(kind, shape, items, tag, once)
    if result is not None:
        _STATE["used"] = "fullround"
        return result
    _STATE["sections"] = _STATE["turns"] = _STATE["overhang"] = _STATE["runout"] = 0
    _STATE["why"] = ""
    result, blocked = _by_groups(kind, shape, items, tag, once, ran)
    if result is not None:
        if _STATE["plain"]:
            # the whole pick in the kernel's one run on the part itself (tried here first
            # because of a corner where the one run is often slow to fail): no other route
            _STATE["used"] = None
            return result
        _STATE["used"] = (
            "overhang"
            if _STATE["overhang"]
            else (
                "sections"
                if _STATE["sections"]
                else ("turns" if _STATE["turns"] else "runout" if _STATE["runout"] else "chains")
            )
        )
        return result
    why = _STATE["why"]
    if not blocked:
        blocked, every = _alone(kind, shape, items, tag, once)
        if every and len(groups(shape, items)) == 1:
            why = "corner"  # each edge builds on its own, they meet: not together
    _STATE["blockers"] = blocked
    if why == "corner" and not blocked:
        raise Refused(str(error) or "command not done", [], "corner")  # no-tr
    raise Refused(str(error) or "command not done", blocked, why if blocked else "")  # no-tr


# -- a flat band rounded at half its width along both its edges (a full round) -------------------
# Rounds of half a face's width on both its edges meet in its middle and take the face away: a
# full round. OpenCASCADE cannot build two rounds that leave nothing between them (the book's
# Carabiner: an 8 mm square swept round a loop, its top's two edges rounded 4 mm: "command not
# done"; Fusion builds it). Fission 180's Full Round handles a band between flat, parallel
# walls (fillet_sets.full_round); here a band of any shape that keeps its width (a ring round a
# loop): the part minus what lies over the round, i.e. the band's layer of half its width
# under it, less a tube of that radius along the band's middle line, sunk by the radius.
BAND_TOL = 1e-6  # mm: the band's width, and the walls' squareness (as a cosine)


def _band_faces(shape, picked):
    """[(faces, plane normal)]: each group of flat faces in one plane, joined along edges,
    whose every outside edge is picked (`picked`: edge hashes -> edges)."""
    import FreeCAD as App

    flats = []
    surface, edges = shape_read.of("Surface", "Face"), shape_read.of("Edges")
    for face in shape.Faces:
        try:
            if surface(face).__class__.__name__ != "Plane":
                continue
            if not any(_among(picked, e) for e in edges(face)):
                continue  # (only faces a picked edge bounds: cheap on a big part)
            u0, u1, v0, v1 = face.ParameterRange
            n = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
            flats.append((face, App.Vector(n), App.Vector(face.Surface.Position)))
        except Exception:
            continue
    used = [False] * len(flats)
    bands = []
    for i, (face, n, origin) in enumerate(flats):
        if used[i]:
            continue
        group, normal = [face], n
        used[i] = True
        grown = True
        while grown:
            grown = False
            for j, (other, m, o) in enumerate(flats):
                if used[j] or m.getAngle(normal) > 1e-9 or abs((o - origin).dot(normal)) > 1e-7:
                    continue
                if any(e.isSame(f) for g in group for e in g.Edges for f in other.Edges):
                    group.append(other)
                    used[j] = True
                    grown = True
        counted = {}
        for g in group:
            for e in g.Edges:
                if edge_kind.is_degenerate(e):
                    continue
                key = e.hashCode()
                found = counted.setdefault(key, [])
                if not any(e.isSame(x) for x in found):
                    found.append(e)
                else:
                    found.append(e)  # (an edge between two faces of the group: inside)
        outside = []
        for key, found in counted.items():
            if len(found) == 1:
                outside.append(found[0])
        if outside and all(
            any(e.isSame(x) for x in picked.get(e.hashCode(), ())) for e in outside
        ):
            bands.append((group, normal))
    return bands


def _full_round(shape, faces, normal, radius):
    """`shape` with the band `faces` (plane normal `normal`) fully rounded at `radius` (half
    its width), or None where that is not exact here: the band is one face with one hole
    (a ring) of that width everywhere, its edges meet walls square to it, deep enough."""
    import Part

    try:
        band = merge_faces.refined(Part.makeShell(faces), what="full round band").Faces  # no-tr (the log)
        if len(band) != 1 or len(band[0].Wires) != 2:
            return None
        band = band[0]
        outer = band.OuterWire
        inner = [w for w in band.Wires if not w.isSame(outer)][0]
        for edge in outer.Edges:  # the same width everywhere: twice the radius
            t0, t1 = edge.FirstParameter, edge.LastParameter
            for k in (0.0, 0.25, 0.5, 0.75, 1.0):
                point = edge.valueAt(t0 + (t1 - t0) * k)
                if abs(inner.distToShape(Part.Vertex(point))[0] - 2.0 * radius) > BAND_TOL:
                    return None
        for face in shape.Faces:  # the walls beside its edges stand square to it
            if any(face.isSame(f) for f in faces):
                continue
            touching = [e for e in face.Edges if any(e.isSame(b) for b in band.Edges)]
            for edge in touching:
                mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
                u, v = face.Surface.parameter(mid)
                if abs(face.normalAt(u, v).dot(normal)) > BAND_TOL:
                    return None
        middle = outer.makeOffset2D(-radius, 0, False, False, False)
        if middle is None or middle.isNull() or not middle.Edges:
            return None
        axis = middle.translated(normal * -radius)
        start = axis.Edges[0]
        circle = Part.Wire(
            Part.makeCircle(
                radius, start.valueAt(start.FirstParameter), start.tangentAt(start.FirstParameter)
            )
        )
        tube = Part.Wire(axis.Edges).makePipeShell([circle], True, False)
        if tube is None or tube.isNull() or not tube.isValid():
            return None
        layer = band.extrude(normal * -radius)
        if layer.cut(shape).Volume > 1e-6 * max(1.0, layer.Volume):
            return None  # (the walls are not that deep everywhere)
        rounded = shape.cut(layer.cut(tube))
        if rounded is None or rounded.isNull() or len(rounded.Solids) != len(shape.Solids):
            return None
        return rounded
    except Exception:
        return None


def _full_round_bands(kind, shape, items, tag, once):
    """The pick where it takes both edges of a flat band at half its width (a full round):
    those bands rounded (_full_round), the rest of the pick blended on that in one run. None
    when no band is picked so, or a step of it does not build."""
    if kind != "fillet" or not items:
        return None
    sizes = {(round(a, 9), round(b, 9)) for _i, a, b in items}
    if len(sizes) != 1:
        return None
    (radius, other), = sizes
    if radius != other or radius <= 0:
        return None
    picked = {}
    for index, _a, _b in items:
        edge = _edge(shape, index)
        picked.setdefault(edge.hashCode(), []).append(edge)
    bands = _band_faces(shape, picked)
    if not bands:
        return None
    work = shape
    on_band = set()
    for faces, normal in bands:
        rounded = _full_round(work, faces, normal, radius)
        if rounded is None:
            return None
        for f in faces:
            for e in f.Edges:
                on_band.add(e.hashCode())
        work = rounded
    rest = []
    for item in items:
        edge = _edge(shape, item[0])
        if edge.hashCode() in on_band and any(
            edge.isSame(e) for faces, _n in bands for f in faces for e in f.Edges
        ):
            continue
        carried = _carry_item(shape, item, work)
        if carried is None:
            return None
        rest.append(carried)
    if rest:
        try:
            work = once(kind, work, _merge(rest), tag)
        except Exception:
            return None
    return work if sound(work, shape) else None


def _alone(kind, shape, items, tag, once):
    """(blocked, every): the edges that cannot be blended even on their own (each tried
    alone, by the routes a pick of that one edge would take: the kernel's one run, its swept
    section, its round cut flush past the rim of a ledge (_overhang); for the refusal's words
    only, nothing is built from it), and whether every edge was tried and builds on its own
    (they do not fit together). blocked is [] when every edge works alone, when all fail, or
    when there is no time to try them all.
    (Only the one run was tried: an edge whose round runs past a narrowing face, which its
    swept section builds alone, was said to be "1 of the 2 edges that cannot be rounded"
    where the two only did not fit together at their corner; Luca, 2026-12-15.)"""
    if len(items) < 2 or len(items) > ALONE_MOST:
        return [], False
    start = time.time()
    blocked = []
    for item in items:
        if time.time() - start > CHAIN_BUDGET:
            return [], False
        try:
            result = once(kind, shape, [item], tag)
            if result is None or result.isNull() or not result.Solids:
                raise ValueError("nothing")
            if not sound(result, shape):
                raise ValueError("not sound")  # no-tr
        except Exception:
            try:
                result = fillet_section.build(kind, shape, [item])
            except Exception:
                result = None
            if result is None or not sound(result, shape):
                # (a round that runs past the rim of a ledge on its own: cut flush there)
                try:
                    result = _overhang(kind, shape, [item], tag, once)
                except Exception:
                    result = None
            if result is None or not sound(result, shape):
                blocked.append("Edge%d" % item[0])
    if len(blocked) >= len(items):
        return [], False
    return blocked, not blocked


def refusal_text(shape, refused, total, kind, reason):
    """The whole refusal for a dialog: `reason` (the caller's "Radius 5 mm is too big
    here...") with what retry() / first() found about the edges in the way; or, where no
    size would do, that instead (it must not read as "too big": a search for the largest
    size that fits would start)."""
    if refused.why == "tangent":
        fillet, count = kind == "fillet", len(refused.blockers)
        said = []
        if total > 1 and count < total:
            if fillet:
                said.append(
                    trn(
                        "{n} of the {total} edges cannot be rounded at any size: at one end the two faces run "
                        "into each other smoothly (a tube that leaves a round face at a tangent, for example), "
                        "and there is no corner left there for a round to end in.",
                        "{n} of the {total} edges cannot be rounded at any size: at one end the two faces run "
                        "into each other smoothly (a tube that leaves a round face at a tangent, for example), "
                        "and there is no corner left there for a round to end in.",
                        count,
                        total=total,
                    )
                )
            else:
                said.append(
                    trn(
                        "{n} of the {total} edges cannot be bevelled at any size: at one end the two faces run "
                        "into each other smoothly (a tube that leaves a round face at a tangent, for example), "
                        "and there is no corner left there for a bevel to end in.",
                        "{n} of the {total} edges cannot be bevelled at any size: at one end the two faces run "
                        "into each other smoothly (a tube that leaves a round face at a tangent, for example), "
                        "and there is no corner left there for a bevel to end in.",
                        count,
                        total=total,
                    )
                )
            said.append(
                trn("Leave them out: the other {n} can.", "Leave them out: the other {n} can.", total - count)
            )
        elif total == 1:
            said.append(
                tr(
                    "This edge cannot be rounded at any size: at one end the two faces run into each other "
                    "smoothly (a tube that leaves a round face at a tangent, for example), and there is no "
                    "corner left there for a round to end in."
                )
                if fillet
                else tr(
                    "This edge cannot be bevelled at any size: at one end the two faces run into each other "
                    "smoothly (a tube that leaves a round face at a tangent, for example), and there is no "
                    "corner left there for a bevel to end in."
                )
            )
        else:
            said.append(
                tr(
                    "These edges cannot be rounded at any size: at one end the two faces run into each other "
                    "smoothly (a tube that leaves a round face at a tangent, for example), and there is no "
                    "corner left there for a round to end in."
                )
                if fillet
                else tr(
                    "These edges cannot be bevelled at any size: at one end the two faces run into each other "
                    "smoothly (a tube that leaves a round face at a tangent, for example), and there is no "
                    "corner left there for a bevel to end in."
                )
            )
        said.append(
            tr("Or move one of the two features a little so that the faces meet at an angle everywhere.")
        )
        return tjoin(" ", said)
    if refused.why == "nowhere":
        # (not "too big": no smaller size helps, and a search for one must not start)
        return in_the_way(shape, refused.blockers, total, kind, refused.why)
    return reason + in_the_way(shape, refused.blockers, total, kind, refused.why)


def in_the_way(shape, blocked, total, kind, why=""):
    """The sentence added to a refusal when retry() found the edges in the way: how many,
    and how short the shortest is (a tiny edge an earlier step left is the usual cause).
    `why` "lands" (first()): the blend would run off the face next to these edges."""
    fillet, count = kind == "fillet", len(blocked)
    rest = total - count
    if why == "corner":
        # (never "1 of the 2 edges cannot be rounded": each of them can, on its own)
        return " " + (
            tr(
                "These edges meet at a corner where rounds of this size do not fit together, although each "
                "edge takes one on its own: use a smaller size, or leave an edge out."
            )
            if fillet
            else tr(
                "These edges meet at a corner where bevels of this size do not fit together, although each "
                "edge takes one on its own: use a smaller size, or leave an edge out."
            )
        )
    if not count:
        return ""
    if why == "nowhere":
        return _nowhere_words(fillet, count, total, "%g" % SMALLEST)
    if why == "lands":
        if count >= total:
            return " " + (
                tr(
                    "It would run past the end of a face next to its edge (or over a hole in that face): use "
                    "a smaller size."
                )
                if total == 1
                else tr(
                    "Each of them would run past the end of a face next to its edge (or over a hole in that "
                    "face): use a smaller size."
                )
            )
        if fillet:
            return " " + trn(
                "On {n} of the {total} edges the round would run past the end of a face next to the edge (or "
                "over a hole in that face); the other {rest} have room. Leave those {n} out, or use a "
                "smaller size.",
                "On {n} of the {total} edges the round would run past the end of a face next to the edge (or "
                "over a hole in that face); the other {rest} have room. Leave those {n} out, or use a "
                "smaller size.",
                count,
                total=total,
                rest=rest,
            )
        return " " + trn(
            "On {n} of the {total} edges the bevel would run past the end of a face next to the edge (or "
            "over a hole in that face); the other {rest} have room. Leave those {n} out, or use a "
            "smaller size.",
            "On {n} of the {total} edges the bevel would run past the end of a face next to the edge (or "
            "over a hole in that face); the other {rest} have room. Leave those {n} out, or use a "
            "smaller size.",
            count,
            total=total,
            rest=rest,
        )
    if count >= total:
        return ""
    if why == "together":
        return " " + _together_words(fillet, count, total)
    shortest = None
    for name in blocked:
        try:
            length = shape.getElement(name).Length
        except Exception:
            continue
        shortest = length if shortest is None else min(shortest, length)
    if shortest is not None and shortest < 1.0:
        # a tiny edge an earlier step left (pattern copies a hair apart) is the usual cause
        length = "%.3g" % shortest
        if fillet:
            text = trn(
                "{n} of the {total} edges cannot be rounded at this size (the shortest of them is {length} "
                "mm long); the other {rest} can.",
                "{n} of the {total} edges cannot be rounded at this size (the shortest of them is {length} "
                "mm long); the other {rest} can.",
                count,
                total=total,
                length=length,
                rest=rest,
            )
        else:
            text = trn(
                "{n} of the {total} edges cannot be bevelled at this size (the shortest of them is {length} "
                "mm long); the other {rest} can.",
                "{n} of the {total} edges cannot be bevelled at this size (the shortest of them is {length} "
                "mm long); the other {rest} can.",
                count,
                total=total,
                length=length,
                rest=rest,
            )
    elif fillet:
        text = trn(
            "{n} of the {total} edges cannot be rounded at this size; the other {rest} can.",
            "{n} of the {total} edges cannot be rounded at this size; the other {rest} can.",
            count,
            total=total,
            rest=rest,
        )
    else:
        text = trn(
            "{n} of the {total} edges cannot be bevelled at this size; the other {rest} can.",
            "{n} of the {total} edges cannot be bevelled at this size; the other {rest} can.",
            count,
            total=total,
            rest=rest,
        )
    cause = trn(
        "It sits where the faces leave no room for it (a tiny step or sliver an earlier feature left is the "
        "usual cause): leave it out, or use a smaller size.",
        "They sit where the faces leave no room for it (a tiny step or sliver an earlier feature left is the "
        "usual cause): leave them out, or use a smaller size.",
        count,
    )
    return " " + tjoin(" ", [text, cause])


def _nowhere_words(fillet, count, total, smallest):
    """in_the_way's words for edges that no size of round (`fillet`) or bevel fits on."""
    if count >= total and total == 1:
        if fillet:
            return tr(
                "This edge cannot be rounded at any size: the face next to it ends right at the edge (a "
                "groove, a hole or another face comes up to it), so a round has nowhere to land, however "
                "small (not even {smallest} mm).",
                smallest=smallest,
            )
        return tr(
            "This edge cannot be bevelled at any size: the face next to it ends right at the edge (a "
            "groove, a hole or another face comes up to it), so a bevel has nowhere to land, however "
            "small (not even {smallest} mm).",
            smallest=smallest,
        )
    if count >= total:
        if fillet:
            return tr(
                "These edges cannot be rounded at any size: the face next to each ends right at the edge (a "
                "groove, a hole or another face comes up to it), so a round has nowhere to land, however "
                "small (not even {smallest} mm).",
                smallest=smallest,
            )
        return tr(
            "These edges cannot be bevelled at any size: the face next to each ends right at the edge (a "
            "groove, a hole or another face comes up to it), so a bevel has nowhere to land, however "
            "small (not even {smallest} mm).",
            smallest=smallest,
        )
    if fillet:
        text = trn(
            "{n} of the {total} edges cannot be rounded at any size: the face next to each ends right at the "
            "edge (a groove, a hole or another face comes up to it), so a round has nowhere to land, however "
            "small (not even {smallest} mm).",
            "{n} of the {total} edges cannot be rounded at any size: the face next to each ends right at the "
            "edge (a groove, a hole or another face comes up to it), so a round has nowhere to land, however "
            "small (not even {smallest} mm).",
            count,
            total=total,
            smallest=smallest,
        )
    else:
        text = trn(
            "{n} of the {total} edges cannot be bevelled at any size: the face next to each ends right at the "
            "edge (a groove, a hole or another face comes up to it), so a bevel has nowhere to land, however "
            "small (not even {smallest} mm).",
            "{n} of the {total} edges cannot be bevelled at any size: the face next to each ends right at the "
            "edge (a groove, a hole or another face comes up to it), so a bevel has nowhere to land, however "
            "small (not even {smallest} mm).",
            count,
            total=total,
            smallest=smallest,
        )
    if count == 1:
        leave = trn(
            "Leave it out: the other one has room.", "Leave it out: the other {n} have room.", total - count
        )
    else:
        leave = trn(
            "Leave them out: the other one has room.", "Leave them out: the other {n} have room.", total - count
        )
    return tjoin(" ", [text, leave])


def _together_words(fillet, count, total):
    """in_the_way's words for edges that each take the blend, but not all of them at once."""
    rest = total - count
    if fillet and count == 1:
        return trn(
            "The rounds do not fit together: every edge can be rounded on its own, but once the other one is "
            "built there is no room left for the last of the {total} (two rounds on one face need its whole "
            "width between them). Use a smaller size, or leave edges out.",
            "The rounds do not fit together: every edge can be rounded on its own, but once the other {n} are "
            "built there is no room left for the last of the {total} (two rounds on one face need its whole "
            "width between them). Use a smaller size, or leave edges out.",
            rest,
            total=total,
        )
    if fillet:
        return trn(
            "The rounds do not fit together: every edge can be rounded on its own, but once the other one is "
            "built there is no room left for {count} of the {total} (two rounds on one face need its whole "
            "width between them). Use a smaller size, or leave edges out.",
            "The rounds do not fit together: every edge can be rounded on its own, but once the other {n} are "
            "built there is no room left for {count} of the {total} (two rounds on one face need its whole "
            "width between them). Use a smaller size, or leave edges out.",
            rest,
            count=count,
            total=total,
        )
    if count == 1:
        return trn(
            "The bevels do not fit together: every edge can be bevelled on its own, but once the other one is "
            "built there is no room left for the last of the {total} (two bevels on one face need its whole "
            "width between them). Use a smaller size, or leave edges out.",
            "The bevels do not fit together: every edge can be bevelled on its own, but once the other {n} are "
            "built there is no room left for the last of the {total} (two bevels on one face need its whole "
            "width between them). Use a smaller size, or leave edges out.",
            rest,
            total=total,
        )
    return trn(
        "The bevels do not fit together: every edge can be bevelled on its own, but once the other one is "
        "built there is no room left for {count} of the {total} (two bevels on one face need its whole "
        "width between them). Use a smaller size, or leave edges out.",
        "The bevels do not fit together: every edge can be bevelled on its own, but once the other {n} are "
        "built there is no room left for {count} of the {total} (two bevels on one face need its whole "
        "width between them). Use a smaller size, or leave edges out.",
        rest,
        count=count,
        total=total,
    )
