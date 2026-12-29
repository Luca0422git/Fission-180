# SPDX-License-Identifier: LGPL-2.1-or-later
"""A construction plane made on a face is drawn about the size of that face, as in Fusion.

FreeCAD draws a datum plane (PartDesign::Plane, ResizeMode Automatic) as large as the box of
everything shown in its body, plus a margin, and stretches the square to take in the plane's
own origin too (ViewProviderDatumPlane::setExtents). An Offset Plane on one small face covered
the whole part and more: from the home view it lay in front of other parts and took their
clicks (replay-d: the Piston Body's 38 mm plane in front of the End Cap; known issue
"Construction geometry can be in the way"). Fusion draws a plane made on a face about the size
of that face.

Here: a CONSTRUCT plane whose picks include a face, edge or corner of a part is drawn over the
outline of those picks seen square onto the plane, plus a margin (rect()). Only the drawing
changes: the plane is the same endless plane, and a sketch on it keeps its origin. FreeCAD
draws its own square again whenever the plane moves (its Placement) and when a design is
opened: the face-sized square is put back a moment after (a document observer), on the view's
own coordinates node (pCoords, the 4-point SoCoordinate3 of the plane's view).
A plane built only on other planes, axes or points keeps FreeCAD's size (Guess: Fusion draws
those at a size of their own; the known issue is about planes on faces).

A plane resized by dragging its edges (plane_resize.py, Fusion's July 2026 update) keeps the
size it was given: SIZE_PROP holds its square (x0, x1, y0, y1) in its own frame, saved with
the design and undone like any change; it then comes before the face's size.

    rect([(x, y), ...])   the square (x0, x1, y0, y1) round points in the plane's frame
    square([(x, y, z)])   rect(), or for picks that cross the plane (a path seen end-on), a
                          square half as wide as they are long, round where they cross it
    wanted(datum)         the square a plane is drawn at: its given size, else its face's
    fit(datum)            draw one plane at that size (True when it did)
    install()             keep every construction plane at that size
"""

PROP_KEY = "Fission180Construct"  # construct.PROP_KEY: a plane made by CONSTRUCT
PROP_REFS = "Fission180Refs"  # construct.PROP_REFS: what it is built on
SIZE_PROP = "Fission180PlaneSize"  # a size given by dragging its edges (plane_resize.py)
MARGIN = 0.1  # of the larger side, on every side (Guess: Fusion's square is a little larger)
MIN_MARGIN = 1.0  # mm
MIN_SIDE = 2.0  # mm: a plane on a point or a tiny edge still gets a square you can click
SAMPLES = 24  # points along each edge of a pick


def rect(points, margin=MARGIN, min_margin=MIN_MARGIN, min_side=MIN_SIDE):
    """(x0, x1, y0, y1): the square round `points` ((x, y) in the plane's own frame) with a
    margin of `margin` times its larger side (at least `min_margin`) on each side, and at
    least `min_side` across. None when there are no points."""
    pts = [(float(p[0]), float(p[1])) for p in points]
    if not pts:
        return None
    x0 = min(p[0] for p in pts)
    x1 = max(p[0] for p in pts)
    y0 = min(p[1] for p in pts)
    y1 = max(p[1] for p in pts)
    pad = max(max(x1 - x0, y1 - y0) * margin, min_margin)
    x0, x1, y0, y1 = x0 - pad, x1 + pad, y0 - pad, y1 + pad
    for lo, hi, axis in ((x0, x1, 0), (y0, y1, 1)):
        if hi - lo < min_side:
            mid = (lo + hi) / 2.0
            lo, hi = mid - min_side / 2.0, mid + min_side / 2.0
        if axis == 0:
            x0, x1 = lo, hi
        else:
            y0, y1 = lo, hi
    return x0, x1, y0, y1


def corners(box):
    """The 4 corners of rect()'s square in FreeCAD's order (ViewProviderDatumPlane)."""
    x0, x1, y0, y1 = box
    return [(x1, y1, 0.0), (x0, y1, 0.0), (x0, y0, 0.0), (x1, y0, 0.0)]


def part_picks(datum):
    """[(object, "FaceN" / "EdgeN" / "VertexN")] of a construction plane's picks that are
    elements of a part (not planes, axes or points)."""
    try:
        if PROP_KEY not in datum.PropertiesList or PROP_REFS not in datum.PropertiesList:
            return []
        from . import construct

        refs = construct.expand(getattr(datum, PROP_REFS))
    except Exception:
        return []
    return [(o, s) for o, s in refs if o is not None and s.startswith(("Face", "Edge", "Vertex"))]


def local_points(datum, picks=None):
    """Points of the picks' outlines in the plane's own frame (x, y, z: z off the plane), or
    []."""
    import FreeCAD as App

    from . import construct

    picks = part_picks(datum) if picks is None else picks
    if not picks:
        return []
    try:
        to_local = datum.getGlobalPlacement().inverse()
    except Exception:
        return []
    out = []
    for obj, sub in picks:
        try:
            item = construct.element(obj, sub)
        except Exception:
            continue
        points = [v.Point for v in item.Vertexes]
        for edge in item.Edges:
            try:
                points.extend(edge.discretize(SAMPLES))
            except Exception:
                continue
        for p in points:
            q = to_local.multVec(App.Vector(p))
            out.append((q.x, q.y, q.z))
    return out


def stored(datum):
    """The square (x0, x1, y0, y1) the plane was given by dragging its edges, or None."""
    try:
        if SIZE_PROP not in datum.PropertiesList:
            return None
        values = [float(v) for v in getattr(datum, SIZE_PROP)]
        if len(values) != 4 or values[1] <= values[0] or values[3] <= values[2]:
            return None
        return tuple(values)
    except Exception:
        return None


def store(datum, box):
    """Give the plane the square `box` (x0, x1, y0, y1; None: back to its face's size). The
    caller opens the undo step."""
    if SIZE_PROP not in datum.PropertiesList:
        datum.addProperty(
            "App::PropertyFloatList", SIZE_PROP, "Fission180", "Drawn size (dragged)", 0
        )
        datum.setEditorMode(SIZE_PROP, 2)
    setattr(datum, SIZE_PROP, [float(v) for v in box] if box is not None else [])


def wanted(datum):
    """The square the plane is drawn at: the size it was given, else its face's; None when
    FreeCAD's own size stays."""
    given = stored(datum)
    if given is not None:
        return given
    return square(local_points(datum))


CROSSING = 0.25  # picks seen square onto the plane this small against their own size cross it


def square(points):
    """The square a plane is drawn at, from its picks' points (x, y, z) in its own frame:
    rect() round them as seen square onto the plane; but picks that cross the plane rather
    than lie on it (a Plane Along Path or a plane at a point of an edge: the path seen
    end-on is a dot) get a square half as wide as the picks are long, round the point where
    they cross it (CI 2026-12-18: a plane along a 40 mm line was drawn 2 mm wide, and
    Create Sketch could not be clicked on it). None without points."""
    pts = [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in points]
    if not pts:
        return None
    spans = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
    extent = max(spans)
    if extent > 0 and max(spans[0], spans[1]) < CROSSING * extent:
        half = max(extent / 4.0, MIN_SIDE / 2.0)
        cx = (max(p[0] for p in pts) + min(p[0] for p in pts)) / 2.0
        cy = (max(p[1] for p in pts) + min(p[1] for p in pts)) / 2.0
        return cx - half, cx + half, cy - half, cy + half
    return rect(pts)


def _coords(vobj):
    """The plane's own SoCoordinate3 (the 4 points of its square), or None."""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setType(coin.SoCoordinate3.getClassTypeId())
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(vobj.RootNode)
    paths = search.getPaths()
    for i in range(paths.getLength()):
        node = paths[i].getTail()
        if node.point.getNum() == 4:
            return node
    return None


def drawn(datum):
    """(x0, x1, y0, y1) of the square the view draws now, or None (tests)."""
    try:
        node = _coords(datum.ViewObject)
        if node is None:
            return None
        pts = [node.point[i].getValue() for i in range(4)]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return min(xs), max(xs), min(ys), max(ys)
    except Exception:
        return None


def draw(datum, box):
    """Draw the plane's square at `box` (x0, x1, y0, y1 in its own frame). False when it has
    no view."""
    vobj = datum.ViewObject
    if vobj is None:
        return False
    node = _coords(vobj)
    if node is None:
        return False
    want = corners(box)
    have = [node.point[i].getValue() for i in range(4)]
    if all(abs(a - b) < 1e-9 for p, q in zip(want, have) for a, b in zip(p, q)):
        return True
    for i, p in enumerate(want):
        node.point.set1Value(i, *p)
    return True


def fit(datum):
    """Draw `datum` at the size it was given, else at the size of the face (edges, corners)
    it was made on. False when it is not such a plane or has no view. Never raises."""
    try:
        if getattr(datum, "TypeId", "") != "PartDesign::Plane":
            return False
        if getattr(datum, "ResizeMode", "Automatic") != "Automatic":
            return False  # a size typed in FreeCAD's properties is kept
        if datum.ViewObject is None:
            return False
        box = wanted(datum)
        if box is None:
            return False
        return draw(datum, box)
    except Exception as exc:
        from . import warn

        warn("plane size: %s" % exc)
        return False


def fit_all(doc):
    """fit() every construction plane of `doc`; how many were fitted."""
    count = 0
    for obj in list(getattr(doc, "Objects", []) or []):
        try:
            props = obj.PropertiesList if obj.TypeId == "PartDesign::Plane" else ()
            if PROP_KEY in props or SIZE_PROP in props:
                count += bool(fit(obj))
        except Exception:
            continue
    return count


class _Watch:
    """Puts the face-sized squares back after FreeCAD drew its own: when a plane moves or
    is resized, after a recompute (the face it was made on may have changed), an undo or a
    redo; after a design is opened or reverted (doc_opened)."""

    def __init__(self):
        self.pending = set()

    def later(self, doc):
        try:
            name = doc.Name
        except Exception:
            return
        if name in self.pending:
            return
        self.pending.add(name)
        from .compat import QtCore

        QtCore.QTimer.singleShot(0, lambda: self._run(name))

    def _run(self, name):
        self.pending.discard(name)
        try:
            import FreeCAD as App

            doc = App.listDocuments().get(name)
            if doc is not None:
                fit_all(doc)
                for callback in list(AFTER_FIT):
                    callback(doc)
        except Exception as exc:
            from . import warn

            warn("plane size: %s" % exc)

    slotChangedObjectProperties = ("Placement", SIZE_PROP)

    def slotChangedObject(self, obj, prop):
        try:
            if prop in ("Placement", SIZE_PROP) and obj.TypeId == "PartDesign::Plane":
                self.later(obj.Document)
        except Exception:
            pass

    def slotRecomputedDocument(self, doc):
        try:
            self.later(doc)
        except Exception:
            pass

    def slotUndoDocument(self, doc):
        self.slotRecomputedDocument(doc)  # (a size undone: an undo may skip the recompute)

    def slotRedoDocument(self, doc):
        self.slotRecomputedDocument(doc)

    def slotDeletedDocument(self, doc):
        try:
            self.pending.discard(doc.Name)
        except Exception:
            pass


AFTER_FIT = []  # callback(doc) after the planes of `doc` were drawn again (plane_resize)
_observer = {"app": None}


def install():
    """Keep construction planes at their faces' size (once). Never raises."""
    try:
        import FreeCAD as App

        if _observer["app"] is None and App.GuiUp:
            _observer["app"] = _Watch()
            App.addDocumentObserver(_observer["app"])
            from . import doc_opened

            doc_opened.on_opened(_observer["app"].later)
    except Exception as exc:
        from . import warn

        warn("plane size: %s" % exc)
