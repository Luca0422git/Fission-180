# SPDX-License-Identifier: LGPL-2.1-or-later
"""Convert Mesh, Prismatic, with true round faces: the solid built from mesh_fit_core's fitted
surfaces and outlines (patch 0.1.0-beta.4.5.1, known issue "Convert Mesh (Prismatic) merges
flat faces only"). Needs FreeCAD; the fitting itself is mesh_fit_core (unit tested without it).

    solid(mesh, tolerance, progress) -> (Part.Solid or None, stats)

None when the mesh has no round area to fit (the flat-faces build then gives exactly what it
gave before) or when anything about the fitted solid is not right: it must be one closed,
valid solid whose volume is the mesh's within what the round areas' facets account for. The
caller (insert.solid_from_mesh) then builds flat faces, as before, and says why in the log.

The faces: a flat region is a plane bounded by its outline; a round one (cylinder, cone,
sphere, torus) is made by OpenCASCADE's face fixer from the surface and its outline (it adds
the seam a whole cylinder needs); a single triangle stays a triangle. The edges: one per
chain of the outline, shared by the two faces on it (a line, an arc or a whole circle, a curve
through points on both surfaces, or straight pieces along a triangle). The faces are sewn,
made a solid and given the tolerances their meeting edges need (ShapeFix)."""

import math

from . import log, typed_number
from .i18n import tr

# progress(fraction) -> False to stop: given by the caller, else the window's own (below)
PROGRESS = None
PROGRESS_FROM = 300  # triangles: a mesh this big is fitted beside the window, which stays alive (a scan of 800 took
# 3 seconds); the progress window with Cancel shows itself when it takes longer than a moment
STATE = {"last": None, "windows": 0, "cancelled": False}  # what the tests look at
MAX_REBUILDS = 10  # times a solid is built again with the regions that spoiled it as triangles
BIG_SHARE = 0.1  # of the part's area: a region this big is not given back to its triangles
MANY_FACES = 5000  # to build: so many only for more round area than HARDLY_ROUND of the part
HARDLY_ROUND = 0.005
AREA_SLACK = 0.06  # a fitted face's area may be this share off its triangles' (and the noise's)
# the face fixer's repairs that would take loops out of a round face (a small inner loop, a
# loop it reads as the wrong way round): the loops are given as the mesh has them
FIXER_OFF = ("FixSmallAreaWireMode", "FixOrientationMode", "FixSplitFaceMode",
             "FixIntersectingWiresMode", "FixLoopWiresMode")


class _Window:
    """The small window of a long conversion: how far it is, and Cancel (nothing is converted
    then). Modal, so nothing else in the window can change the design meanwhile; it shows
    itself only when the conversion takes longer than a moment (Qt's own timer)."""

    def __init__(self, triangles):
        from .progress_window import ProgressWindow

        self.window = ProgressWindow(
            tr("Convert Mesh: {triangles} triangles...", triangles=typed_number.counted(triangles)),
            name="Fission180ConvertMeshProgress",
            after_ms=700,
        )
        self.window.set(0.0)
        self.far = 0.0
        self.dialog = self.window.dialog
        STATE["windows"] += 1
        STATE["window"] = self

    def __call__(self, fraction):
        try:
            self.far = max(self.far, fraction)  # (a part tried again does not turn it back)
            self.window.set(self.far)
            self.window.pump()
            return not self.window.cancelled()
        except Exception:
            return True  # (a window that went away: go on)

    def close(self):
        STATE["window"] = None
        self.window.close()


class Share:
    """progress for a part of the work: 0 to 1 of it is `start` to `end` of the whole."""

    def __init__(self, whole, start, end):
        self.whole, self.start, self.end = whole, start, end
        self.window = getattr(whole, "window", None)

    def __call__(self, fraction):
        part = max(0.0, min(1.0, fraction))
        return self.whole(self.start + part * (self.end - self.start))


def beside(work, progress):
    """work(report) of plain numbers on a worker thread while the window of a long conversion
    keeps answering; at once where there is no window. Cancel counts at once (Cancelled): the
    thread ends by itself, at the next time it says how far it is."""
    if getattr(progress, "window", None) is None:
        return work(progress)
    import threading

    from . import mesh_fit_core as fc

    state = {"fraction": 0.0, "go on": True}

    def report(fraction):
        state["fraction"] = fraction
        return state["go on"]

    def target():
        try:
            state["value"] = work(report)
        except BaseException as exc:  # (raised below, on the window's thread)
            state["error"] = exc

    worker = threading.Thread(target=target, name="Fission180MeshFit", daemon=True)
    worker.start()
    while worker.is_alive():
        worker.join(0.03)  # (until it is done, at most; then the window's turn)
        if progress(state["fraction"]) is False:
            state["go on"] = False
            raise fc.Cancelled("Convert Mesh was cancelled")  # no-tr
    if "error" in state:
        raise state["error"]
    return state["value"]


def window_for(triangles):
    """The progress window of Convert Mesh for a big mesh in the program with its window, else
    None. (insert.solid_from_mesh opens it, over the whole conversion.)"""
    try:
        import FreeCAD as App

        if not App.GuiUp or triangles < PROGRESS_FROM:
            return None
        return _Window(triangles)
    except Exception as exc:
        log("Convert Mesh: no progress window (%s)" % exc)
        return None


def _vec(p):
    import FreeCAD as App

    return App.Vector(float(p[0]), float(p[1]), float(p[2]))


def surface(face):
    """The OpenCASCADE surface of a fitted face (its own orientation; the face is turned
    to face out afterwards)."""
    import Part

    from . import mesh_fit_core as fc

    m = face["model"]
    if isinstance(m, fc.Plane):
        return Part.Plane(_vec(m.point), _vec(m.normal_ * face["sense"]))
    if isinstance(m, fc.Cylinder):
        s = Part.Cylinder()
        s.Radius = m.radius
        s.Center = _vec(m.center)
        s.Axis = _vec(m.axis)
        return s
    if isinstance(m, fc.Sphere):
        s = Part.Sphere()
        s.Radius = m.radius
        s.Center = _vec(m.center)
        return s
    if isinstance(m, fc.Torus):
        s = Part.Toroid()
        s.MajorRadius = m.major
        s.MinorRadius = m.minor
        s.Center = _vec(m.center)
        s.Axis = _vec(m.axis)
        return s
    if isinstance(m, fc.Cone):
        t = math.tan(m.angle)
        return Part.Cone(_vec(m.apex + m.axis), _vec(m.apex + 2.0 * m.axis), t, 2.0 * t)
    if m.kind == "bspline":  # (mesh_organic_core.Patch: uniform knots, each once)
        poles = m.poles()
        uk, vk = m.knots()
        s = Part.BSplineSurface()
        s.buildFromPolesMultsKnots(
            [[_vec(p) for p in row] for row in poles],
            [1] * len(uk),
            [1] * len(vk),
            uk,
            vk,
            False,
            False,
            3,
            3,
        )
        return s
    raise ValueError("no surface for %s" % m.kind)  # no-tr


def _chain_edges(ch, pos, vertex):
    """The OpenCASCADE edges of one outline chain, in its own direction."""
    import Part
    import numpy as np

    kind = ch.get("kind")
    X = ch["points"]
    ids = ch["ids"]
    if kind == "line":
        if np.linalg.norm(pos[ids[0]] - pos[ids[-1]]) < 1e-9:
            return []
        return [Part.Edge(vertex(ids[0]), vertex(ids[-1]))]
    if kind == "circle":
        c = np.asarray(ch["center"])
        e = np.asarray(ch["normal"])
        if ch["closed"]:
            turn = sum(
                float(np.cross(X[i] - c, X[(i + 1) % len(X)] - c) @ e) for i in range(len(X))
            )
            if turn < 0:
                e = -e
            return [Part.Edge(Part.Circle(_vec(c), _vec(e), float(ch["radius"])))]
        a, b = X[0], X[-1]
        middle = X[len(X) // 2] if len(X) > 2 else (a + b) / 2.0
        d = middle - c
        d = d - (d @ e) * e
        size = np.linalg.norm(d)
        if size > 1e-12:
            middle = c + float(ch["radius"]) * d / size
            try:
                long_arc = _long_arc(a, middle, b, c, e, float(ch["radius"]))
                if long_arc:
                    return long_arc
                return [Part.Edge(Part.Arc(_vec(a), _vec(middle), _vec(b)))]
            except Exception:
                pass  # (three points in a line: the arc is tiny) a curve through them
        kind = "spline"
    if kind == "spline":
        pts = X
        if len(pts) > 40:  # a smooth curve, not every point a scan's noise put there
            if ch["closed"]:
                pts = pts[np.linspace(0, len(pts), 40, endpoint=False).round().astype(int)]
            else:
                pts = pts[np.linspace(0, len(pts) - 1, 40).round().astype(int)]
        keep = [0] + [
            i for i in range(1, len(pts)) if np.linalg.norm(pts[i] - pts[i - 1]) > 1e-6
        ]
        pts = pts[keep]
        try:
            if len(pts) < (3 if ch["closed"] else 2):
                raise ValueError("too few points")  # no-tr
            curve = Part.BSplineCurve()
            if ch["closed"]:
                curve.interpolate([_vec(p) for p in pts], PeriodicFlag=True)
            else:
                curve.interpolate([_vec(p) for p in pts])
            return [Part.Edge(curve)]
        except Exception:
            pass  # (points too close or doubling back: straight pieces along the mesh)
    seq = list(ids) + ([ids[0]] if ch["closed"] else [])
    return [
        Part.Edge(vertex(a), vertex(b))
        for a, b in zip(seq, seq[1:])
        if np.linalg.norm(pos[a] - pos[b]) > 1e-9
    ]


def _long_arc(a, middle, b, c, e, radius, most=2.0 * math.pi / 3.0):
    """An arc of more than `most` (120 degrees) as pieces of at most that, from a to b by way
    of middle, with the points between them on the fitted circle (centre c, normal e), or
    None for a shorter arc. One arc through three points whose ends are close (an arc almost
    all round, its two ends a triangle's corners off the circle by a scan's noise) is tipped
    and swollen by that noise: on a noisy turned scan such an arc stood 0.46 mm off the part
    and the solid was not valid."""
    import Part
    import numpy as np

    u = a - c
    u = u - (u @ e) * e
    if np.linalg.norm(u) < 1e-12:
        return None
    u = u / np.linalg.norm(u)
    v = np.cross(e, u)

    def angle(p):
        q = p - c
        return math.atan2(float(q @ v), float(q @ u)) % (2.0 * math.pi)

    sweep, through = angle(b), angle(middle)
    if not (0.0 < through < sweep):  # (the other way round)
        v = -v
        sweep, through = angle(b), angle(middle)
    if sweep <= most:
        return None
    n = int(math.ceil(sweep / most))
    on = [c + radius * (math.cos(t) * u + math.sin(t) * v) for t in np.linspace(0.0, sweep, 2 * n + 1)]
    on[0], on[-1] = a, b
    return [Part.Edge(Part.Arc(_vec(on[2 * k]), _vec(on[2 * k + 1]), _vec(on[2 * k + 2]))) for k in range(n)]


def _face(f, wires, outline_areas):
    """One face of the solid from its surface and wires (the outer one first for a plane)."""
    import Part

    from . import mesh_fit_core as fc

    m = f["model"]
    if isinstance(m, fc.Plane) and f["exact"]:
        if len(wires) > 1:
            order = sorted(range(len(wires)), key=lambda i: -outline_areas[i])
            wires = [wires[i] for i in order]
        face = Part.Face(surface(f), wires[0])
        if len(wires) > 1:
            face.cutHoles(wires[1:])
        return face
    if isinstance(m, fc.Plane):
        face = Part.Face(wires[0])
        u0, u1, v0, v1 = face.ParameterRange
        if face.normalAt((u0 + u1) / 2, (v0 + v1) / 2).dot(_vec(m.normal_)) < 0:
            face.reverse()
        return face
    # a round face: the face fixer builds it from the surface and its wires (adding the seam
    # of a whole cylinder), on the surface's own side; turned to face out afterwards
    surf = surface(f)
    if m.kind == "sphere" and len(wires) == 1 and len(wires[0].Edges) == 1:
        # (a dome on a flat face: its axis square to its rim. Of a part standing askew the rim
        # crossed the ball's seam once and the face came out not valid)
        rim = wires[0].Edges[0].Curve
        if rim.TypeId == "Part::GeomCircle":
            surf.Axis = rim.Axis
    if m.kind in ("cylinder", "cone", "sphere", "torus"):
        if not _seam_away(surf, wires):
            wires = _split_at_seam(surf, wires)
    probe = wires[0].Vertexes[0].Point if wires[0].Vertexes else wires[0].Edges[0].valueAt(0)
    u, v = surf.parameter(probe)
    natural = surf.normal(u, v)
    import numpy as np

    outward = m.normal(np.array([[probe.x, probe.y, probe.z]]))[0] * f["sense"]
    same = natural.dot(_vec(outward)) > 0
    given = [w if same else Part.Wire([e.reversed() for e in reversed(w.OrderedEdges)]) for w in wires]
    want = sum(len(w.Edges) for w in given)

    def fixed(keep_loops):
        fixer = Part.ShapeFix.Face(surf, 1e-7, True)
        if m.kind in ("cone", "torus", "bspline"):
            # (the repair that looks for a cone's apex or a torus's pinch inside the face
            # crashed FreeCAD on a flat cone fitted over a free-form bump: off, it cannot; a
            # face that then does not cover its triangles goes back to triangles)
            try:
                fixer.FixPeriodicDegeneratedMode = False
            except Exception:
                pass
        if keep_loops:
            for mode in FIXER_OFF:
                try:
                    setattr(fixer, mode, False)
                except Exception:
                    pass
        for w in given:
            fixer.add(w)
        fixer.perform()
        return fixer.face()

    face = fixed(False)
    # the fixer's own repairs can drop a loop (a noisy region's small inner loop) or spoil the
    # face: then the loops are given as they are
    if _outline_edges(face) < want or not face.isValid():
        again = fixed(True)
        if _outline_edges(again) >= want and (again.isValid() or not face.isValid()):
            face = again
    if not same:
        face.reverse()
    return face


def _seam_away(surf, wires, least=math.radians(8.0)):
    """Turn a round surface about its axis so that its seam (where its angle starts again)
    lies in the middle of the widest gap its outline leaves. False when the outline goes all
    the way round (a hole). With the seam across the piece the face fixer gave a knob's flute
    the wrong side out, and a noisy scan's fillet too much area: both stayed triangles."""
    try:
        centre, axis = surf.Center, surf.Axis
        x = surf.value(0.0, 0.0) - centre
        x = x - axis * x.dot(axis)
        x.normalize()
        y = axis.cross(x)
        angles = []
        for w in wires:
            for e in w.Edges:
                t0, t1 = e.FirstParameter, e.LastParameter
                for k in range(17):
                    q = e.valueAt(t0 + (t1 - t0) * k / 16.0) - centre
                    along, across = q.dot(x), q.dot(y)
                    if math.hypot(along, across) < 1e-6 * max(q.Length, 1e-9):
                        return False  # (through a pole or an apex: every angle)
                    angles.append(math.atan2(across, along) % (2.0 * math.pi))
        angles.sort()
        gaps = [(b - a, a) for a, b in zip(angles, angles[1:] + [angles[0] + 2.0 * math.pi])]
        gap, start = max(gaps)
        if gap < least:
            return False
        import FreeCAD as App

        turn = App.Rotation(axis, math.degrees(start + gap / 2.0))
        surf.rotate(App.Placement(centre, turn))
        return True
    except Exception as err:
        log("Convert Mesh: a round face's seam was not moved (%s)" % err)
        return False


def _split_at_seam(surf, wires):
    """The wires with each open edge that crosses the round surface's seam (where its angle
    starts again) cut exactly there. Left to the face fixer, such an edge (an arc to a step,
    a straight edge to a triangle of a noisy scan) was cut at a point a little off it, and
    sewing then did not join the pieces to the neighbour's edge: the part stayed open."""
    import Part

    try:
        centre = surf.Center
        axis = surf.Axis
        # (where the angle starts: the surface's point at angle 0, off its axis)
        x = surf.value(0.0, 0.0) - centre
        x = x - axis * x.dot(axis)
        x.normalize()
        y = axis.cross(x)
        out = []
        for w in wires:
            edges = []
            for e in w.OrderedEdges:
                cuts = _seam_crossings(e, centre, x, y)
                if not cuts:
                    edges.append(e)
                    continue
                piece = e
                for t in cuts:
                    try:
                        parts = piece.split(t).Edges
                    except Exception:
                        parts = [piece]
                    if len(parts) != 2:
                        break
                    edges.append(parts[0])
                    piece = parts[1]
                edges.append(piece)
            out.append(Part.Wire(Part.__sortEdges__(edges)) if len(edges) > len(w.Edges) else w)
        return out
    except Exception as err:  # (left whole, the edge is only less sure to sew)
        log("Convert Mesh: an edge across a round face's seam was not cut (%s)" % err)
        return wires


def _seam_crossings(edge, centre, x, y, samples=24):
    """The parameters (rising) where an open edge crosses the half-plane of a round
    surface's seam (through `centre`, along `x`; `y` across it), its ends excepted."""
    if edge.isClosed() or len(edge.Vertexes) != 2:
        return []
    t0, t1 = edge.FirstParameter, edge.LastParameter
    end = 1e-6 * max(edge.Length, 1e-9)

    def side(t):
        q = edge.valueAt(t) - centre
        return q.dot(y), q.dot(x)

    out = []
    ts = [t0 + (t1 - t0) * i / samples for i in range(samples + 1)]
    for a, b in zip(ts, ts[1:]):
        ya, xa = side(a)
        yb, xb = side(b)
        if ya * yb >= 0 or (xa <= 0 and xb <= 0):
            continue
        for _ in range(60):
            mid = 0.5 * (a + b)
            ym = side(mid)[0]
            if ya * ym <= 0:
                b, yb = mid, ym
            else:
                a, ya = mid, ym
        t = 0.5 * (a + b)
        if side(t)[1] > 0 and edge.Curve.length(t0, t) > end and edge.Curve.length(t, t1) > end:
            out.append(t)
    return out


def _outline_edges(face):
    """A face's edges less its seams (an edge a whole cylinder's face runs both ways)."""
    count = {}
    for e in face.Edges:
        key = e.hashCode()
        count[key] = count.get(key, 0) + 1
    return sum(1 for n in count.values() if n == 1)


def build(found, mesh_points, progress=None):
    """The faces of mesh_fit_core.outline's answer: (faces, regions, failed):
    faces[i] is region regions[i]'s face; failed: the regions whose face could not be made."""
    import Part

    from . import mesh_fit_core as fc

    pos = found["points"]
    vertices = {}

    def vertex(i):
        v = vertices.get(i)
        if v is None:
            v = vertices[i] = Part.Vertex(_vec(pos[i]))
        return v

    def look():
        if progress is not None and progress(0.9) is False:
            raise fc.Cancelled("Convert Mesh was cancelled")  # no-tr

    edges = []
    failed = set()
    broken = set()  # regions with an edge that could not be made: they wait for the next try
    for ch in found["chains"]:
        if len(edges) % 500 == 0:
            look()
        try:
            edges.append(_chain_edges(ch, pos, vertex))
        except Exception:
            edges.append(None)
            failed.update(_smaller(ch["faces"], found))
            broken.update(ch["faces"])
    faces, regions = [], []
    for n, r in enumerate(sorted(found["faces"])):
        if n % 250 == 0:
            look()
        f = found["faces"][r]
        try:
            wires = []
            for items in f["loops"]:
                loop = []
                for c, forward in items:
                    if edges[c] is None:
                        raise ValueError("an edge could not be made")  # no-tr
                    if forward:
                        loop.extend(edges[c])
                    else:
                        loop.extend(e.reversed() for e in reversed(edges[c]))
                wires.append(Part.Wire(loop))
            areas = [fc.convert._loop_area(mesh_points, lp) for lp in f["outline"]]
            face = _face(f, wires, areas)
            if face.isNull():
                raise ValueError("no face")  # no-tr
        except Exception:
            if r not in broken:
                failed.add(r)
            continue
        faces.append(face)
        regions.append(r)
    return faces, regions, failed


def sew(faces, tolerance=0.0):
    """The faces joined where their edges meet."""
    import Part

    joined = Part.Compound(faces)
    joined.sewShape()
    for share in (0.1, 0.5):
        if not tolerance > 0 or (len(joined.Shells) == 1 and joined.Shells[0].isClosed()):
            break
        # (on a noisy mesh a face fixed onto its surface can move an edge by a little of the
        # fitting tolerance, an edge ending where triangles were left most: sewn again with
        # a tenth of it, then half)
        joined = Part.Compound(faces)
        joined.sewShape(max(1e-6, share * tolerance))
    return joined


def _smaller(pair, found):
    """The region to give back as triangles for an edge two regions share that could not be
    made: the smaller fitted one (a scan's plane of 7,286 triangles went back for a plane of 2
    beside it, and with it every chance of a good solid)."""
    fitted = [r for r in pair if found["faces"].get(r, {}).get("exact")]
    if len(fitted) < 2:
        return set(pair)
    areas = found.get("areas") or {}
    return {min(fitted, key=lambda r: areas.get(r, 0.0))}


def _narrow(bad, faces, regions, found):
    """Of the regions near a gap or a fault, the ones to give back as triangles: the round
    and free-form ones (a flat face is the surest), else all of them; none bigger than
    BIG_SHARE of the part."""
    if not bad:
        return bad
    # a big face is never given back to its triangles to mend a small fault: those are
    # thousands of faces (the conversion falls back whole instead)
    areas = found.get("areas") or {}
    total = sum(areas.values()) or 1.0
    small = {r for r in bad if areas.get(r, 0.0) <= BIG_SHARE * total}
    curved = {r for r in small if found["faces"][r]["model"].kind != "plane"}
    # (when the round faces there are big, their small flat neighbours go back instead)
    return curved or small


def _near_regions(points, faces, regions, tolerance):
    """The regions whose faces pass within the tolerance of any of `points` (FreeCAD
    vectors): where a sewn shell stayed open or a solid is not valid."""
    import Part

    out = set()
    reach = max(tolerance, 1e-6) * 2.0
    for p in points:
        for face, r in zip(faces, regions):
            box = face.BoundBox
            box.enlarge(reach)
            if not box.isInside(p):
                continue
            try:
                if face.distToShape(Part.Vertex(p))[0] <= reach:
                    out.add(r)
            except Exception:
                pass
    return out


def solid(mesh, tolerance=None, progress=None, organic=False):
    """The solid of a closed mesh with its round areas fitted (see the module's docstring):
    (Part.Solid or None, stats). Raises mesh_fit_core.Cancelled when the person stopped it
    (progress returned False)."""
    import numpy as np

    from . import mesh_convert_core as convert
    from . import mesh_fit_core as fc

    from . import mesh as mesh_steps

    points, facets = mesh_steps._arrays(mesh)
    stats = {"triangles": len(facets)}
    STATE["last"] = stats
    if not convert.closed_two_manifold(facets):
        stats["why"] = "not a closed mesh"  # no-tr
        return None, stats
    if not organic:
        scan = beside(lambda progress: _scan(points, facets, progress, stats), progress)
        if scan is not None:
            return _sharp(scan, progress, stats), stats

    def regions(progress):
        region, models, tol, m = fc.segment(points, facets, tolerance, progress, organic=organic)
        # the share of the area where nothing flat or round fits
        stats["free_form"] = m.free_form
        if organic:  # the free-form areas left: smooth B-spline patches
            from . import mesh_organic_core

            region, models = mesh_organic_core.patches(m, region, models, tol, progress)
        return region, models, tol, m

    region, models, tol, m = beside(regions, progress)
    kinds = {}
    for info in models:
        if info is not None:
            kinds[info["kind"]] = kinds.get(info["kind"], 0) + 1
    stats.update(tolerance=tol, regions=len(models), kinds=kinds)
    if not any(k != "plane" for k in kinds):
        stats["why"] = "no round area found"  # no-tr
        return None, stats
    if _hardly_round(m, region, models):
        stats.update(why="next to nothing of it is round", hardly_round=True)  # no-tr
        log("Convert Mesh: thousands of faces and next to nothing round: flat faces instead")
        return None, stats
    models = beside(lambda _progress: fc.tidy(m, region, models, tol), progress)
    points = list(map(tuple, points.tolist()))
    # built; a region whose face cannot be made, does not close with the others or spoils
    # the solid goes back to its triangles (only that region: the rest keeps its fitted
    # faces), and the solid is built again
    demoted = set()
    out = None
    for attempt in range(MAX_REBUILDS):
        if progress is not None and progress(0.9) is False:
            raise fc.Cancelled("Convert Mesh was cancelled")  # no-tr
        found = beside(lambda _progress: fc.outline(m, region, models, tol), progress)
        out, bad, why = _assemble(found, points, m, tol, mesh, progress)
        if out is not None:
            break
        bad = {r for r in bad if found["faces"].get(r, {}).get("exact")} - demoted
        if not bad:
            stats["why"] = why
            return None, stats
        # (from the outline's own regions: slivers it joined to a neighbour stay joined, and a
        # region it made of them is the one given back)
        region = np.asarray(found["region"])
        counts = np.bincount(region, minlength=int(max(bad)) + 1)
        named = ", ".join(
            "%s of %d triangles" % (found["faces"][r]["model"].kind, counts[r]) for r in sorted(bad)  # no-tr (the log)
        )
        region, models = fc.demote(region, models, bad)
        demoted |= bad
        log("Convert Mesh: %s; left as triangles: %s" % (why, named))
    else:
        stats["why"] = why
        return None, stats
    stats.update(found["stats"])
    stats["demoted"] = len(demoted)
    stats["faces"] = len(out.Faces)
    stats["round_faces"] = sum(1 for f in out.Faces if f.Surface.TypeId != "Part::GeomPlane")
    if not stats["round_faces"]:
        stats["why"] = "no round face could be fitted"  # no-tr
        return None, stats
    log(
        "Convert Mesh: %d triangles -> %d faces (%s), %d of them round%s"
        % (
            len(facets),
            stats["faces"],
            ", ".join("%d %s" % (n, k) for k, n in sorted(kinds.items())),
            stats["round_faces"],
            (", %d region(s) left as triangles" % len(demoted)) if demoted else "",
        )
    )
    return out, stats


def _hardly_round(m, region, models):
    """Whether thousands of faces would be sewn for a few round ones that are only chance (a free
    form reduced to 21,742 triangles: 16,443 faces, 13 round ones with 0.0 % of its area; over
    4 minutes for each try, the flat faces take 20 s)."""
    import numpy as np

    areas = np.bincount(region, weights=m.area, minlength=len(models))
    if np.count_nonzero(np.bincount(region)) <= MANY_FACES:
        return False
    round_ = sum(areas[r] for r, one in enumerate(models) if one is not None and one["kind"] != "plane")
    return round_ < HARDLY_ROUND * areas.sum()


def _scan(points, facets, progress, stats):
    """A dense noisy scan (mesh_ai_core.is_scan) with its noise taken out (mesh_denoise_core),
    its big faces and holes found and its narrow rounded edges left sharp (mesh_scan_core):
    {"mesh", "found" (mesh_fit_core.outline) or None, "why", ...}; None for a mesh that is no
    scan. Numbers only. 0.05 mm of noise on triangles of 1.2 mm tilts them by 4 degrees and the
    fitting copes; on 0.3 mm by 15, and fillets broke into pieces."""
    import numpy as np

    from . import mesh_ai_core, mesh_denoise_core, mesh_fit_core as fc, mesh_scan_core

    P, F = np.asarray(points, float), np.asarray(facets, int)
    rough = fc.roughness(P, F)
    if not mesh_ai_core.is_scan(len(F), rough):
        return None

    def part(start, end):
        def tell(fraction):
            if progress is not None:
                if progress(start + (end - start) * min(max(fraction, 0.0), 1.0)) is False:
                    raise fc.Cancelled("Convert Mesh was cancelled")  # no-tr

        return tell

    edge = float(np.median(np.linalg.norm(P[F[:, 1]] - P[F[:, 0]], axis=1)))
    off = 0.02 * rough * edge  # (how far the scan's points lie off the part, typically)
    out = {"found": None, "why": "", "edge": edge, "off": off}
    clean = mesh_denoise_core.denoised(P, F, part(0.0, 0.2))
    # (strong noise hides itself from roughness, which looks at smooth places only: 0.15 mm was
    # taken for 0.08. What the cleaning took off says it)
    off = max(off, 1.4826 * float(np.median(np.abs(((P - clean) * mesh_denoise_core.point_normals(clean, F)).sum(axis=1)))))
    P, out["off"] = clean, off
    region, models, tol, m = fc.segment(
        fc.Mesh(P, F, None, 0.2 * off), None, 1.4 * off, part(0.2, 0.7)
    )
    out.update(tol=tol, triangles=len(F), free_form=m.free_form)
    try:
        made = mesh_scan_core.sharpened(m, region, models, tol, part(0.7, 0.85))
        if made is None:
            out["why"] = "a part of the scan lies on no flat or round face"  # no-tr
            return out
        points, region, models, info = made
        flat = fc.Mesh(points, F, region)
        # (a triangle folded over where points were moved onto an edge counts against the others
        # it lies on: what is left is the face's true area)
        for r, one in enumerate(models):
            i = np.flatnonzero(region == r)
            way = one["sense"] * (one["model"].normal(flat.centroid[i]) * flat.normal[i]).sum(axis=1)
            flat.area[i] *= np.where(way < 0.0, -1.0, 1.0)
        part(0.85, 0.9)(0.0)
        out.update(mesh=flat, models=models, info=info, points=list(map(tuple, points.tolist())))
        out["found"] = fc.outline(flat, region, models, tol)
    except (fc.OutlineError, ValueError, ArithmeticError) as exc:
        out["why"] = str(exc)
    return out


def _sharp(scan, progress, stats):
    """The solid of a scan (_scan's answer), or None. stats["rounded"]: what the user is told
    about its rounded edges."""
    log(
        "Convert Mesh: a noisy scan (%.3g mm on triangles of %.3g mm): cleaned first"
        % (scan["off"], scan["edge"])
    )
    stats.update(noise=scan["off"], tolerance=scan["tol"], free_form=scan["free_form"])
    out, found, why = None, scan["found"], scan["why"]
    if found is not None:
        flat = scan["mesh"]
        try:
            out, _bad, why = _assemble(found, scan["points"], flat, scan["tol"], _volume(flat), progress)
        except ValueError as exc:
            why = str(exc)
    if out is None:  # (fitting its narrow rounds too took minutes and ended in triangles)
        log("Convert Mesh: the scan's big faces alone make no solid: %s" % why)
        stats["why"] = "a noisy scan with areas that are neither flat nor round"  # no-tr
        return None
    kinds, info = {}, scan["info"]
    for one in scan["models"]:
        kinds[one["kind"]] = kinds.get(one["kind"], 0) + 1
    stats.update(found["stats"])
    stats.update(regions=len(scan["models"]), kinds=kinds, demoted=0, rounded=info)
    stats["faces"] = len(out.Faces)
    stats["round_faces"] = sum(1 for f in out.Faces if f.Surface.TypeId != "Part::GeomPlane")
    log(
        "Convert Mesh: a noisy scan of %d triangles -> %d faces (%s)%s"
        % (
            scan["triangles"],
            stats["faces"],
            ", ".join("%d %s" % (n, k) for k, n in sorted(kinds.items())),
            "" if info["radius"] is None else ", edges rounded by about %.2g mm left sharp" % info["radius"],
        )
    )
    return out


def _volume(m):
    """The volume inside the triangles of an fc.Mesh (mm3), right far from the origin too."""
    import numpy as np

    P = m.P - m.P.mean(axis=0)
    a, b, c = P[m.F[:, 0]], P[m.F[:, 1]], P[m.F[:, 2]]
    return float((a * np.cross(b, c)).sum() / 6.0)


def _assemble(found, points, m, tol, mesh, progress=None):
    """(solid, None, "") or (None, regions to blame, why). mesh: the mesh, or its volume."""

    from . import mesh_fit_core as fc

    areas = fc.region_areas(m, found)
    found["areas"] = areas
    faces, regions, failed = build(found, points, progress)
    if failed:
        return None, failed, "%d face(s) could not be made" % len(failed)  # no-tr
    # each fitted face must cover what its triangles cover (a face made on the wrong side of
    # its outline, or a sliver squeezed between two surfaces, does not)
    chords = fc.chord_slack(found)
    swept = fc.outline_shift(m, found)
    off = set()
    for face, r in zip(faces, regions):
        f = found["faces"][r]
        if not f["exact"] or r not in areas:
            continue
        mine = areas[r]
        slack = (
            AREA_SLACK * mine + 4.0 * tol * math.sqrt(max(mine, 0.0)) + chords.get(r, 0.0) + 1e-9
            + swept.get(r, 0.0)
        )
        if abs(face.Area - mine) > slack:
            off.add(r)
    if off:
        return None, off, "%d fitted face(s) do not cover their triangles" % len(off)  # no-tr
    # (sewn only now: on a big mesh that takes far longer than every check before it)
    joined = sew(faces, tol)
    shells = joined.Shells
    if len(shells) != 1 or not shells[0].isClosed() or len(shells[0].Faces) != len(faces):
        free = []
        for sh in shells:
            try:
                free += [e.valueAt((e.FirstParameter + e.LastParameter) / 2.0) for e in sh.getFreeEdges().Edges]
            except Exception:
                pass
        if len(shells) > 1:  # the small pieces are what did not join
            biggest = max(shells, key=lambda sh: len(sh.Faces))
            for sh in shells:
                if sh is not biggest:
                    free += [f.CenterOfMass for f in sh.Faces]
        bad = _narrow(_near_regions(free, faces, regions, tol), faces, regions, found)
        return None, bad, "the fitted faces do not close into one shell (%d shells)" % len(shells)  # no-tr
    from .shell_solid import solid_of

    out = solid_of(shells[0])
    raw_wrong = []
    if not out.isValid():
        raw_wrong = [f.CenterOfMass for f in out.Faces if not f.isValid()]
        try:
            out.fix(1e-7, 1e-7, max(10.0 * tol, 1e-5))
        except Exception:  # (the fixer gave up: blamed like a solid it leaves not valid)
            out = solid_of(shells[0])
    if not out.isValid() or len(out.Solids) != 1:
        try:
            wrong = [f.CenterOfMass for f in out.Faces if not f.isValid()] or raw_wrong
        except Exception:
            wrong = raw_wrong
        bad = _narrow(_near_regions(wrong, faces, regions, tol), faces, regions, found)
        if not bad:  # (its faces each valid: the round faces that were not, alone)
            bad = {
                r
                for f, r in zip(faces, regions)
                if found["faces"][r]["model"].kind != "plane" and not f.isValid()
            }
        return None, bad, "the fitted solid is not valid"  # no-tr
    from . import mesh as mesh_steps

    volume = mesh if isinstance(mesh, float) else mesh_steps.volume(mesh)  # (right far from the origin too)
    allowed = fc.volume_allowance(m, found, tol, volume)
    found["stats"].update(volume=out.Volume, mesh_volume=volume, allowed=allowed)
    if abs(out.Volume - volume) > allowed:
        return (
            None,
            set(fc.volume_suspects(m, found)[:1]),
            "volume %.6g instead of the mesh's %.6g (allowed %.3g)" % (out.Volume, volume, allowed),  # no-tr
        )
    return out, None, ""
