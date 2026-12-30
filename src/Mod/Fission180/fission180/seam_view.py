# SPDX-License-Identifier: LGPL-2.1-or-later
"""No seam lines in the 3D view (known issue "Seam lines"): the edges seam_edges.hidden()
names (a round face's seam, the join of two faces of one surface) are not drawn, so they
cannot be hovered or picked either: the pointer there is on the face, as in Fusion.

FreeCAD draws a solid's edges as one Coin line set (SoBrepEdgeSet, in the "Edge" group of the
object's display), one polyline per edge in the shape's edge order, each ended by -1; a picked
line is named "EdgeN" from Coin's count of the lines before it. Each time FreeCAD redraws the
shape (after a change, when a hidden object is shown again, ...) it writes that list anew. A
Coin sensor on the list hears every such write: the hidden edges' polylines are then shrunk
to no length (seam_edges.collapse: twice their first point). Such a line draws nothing and is
picked only right on that point (the seam's end, on a round edge); every other line keeps its
number. No FreeCAD file is changed.

The sensors run before the view is drawn (Coin's delay queue, before the redraw), so a seam
never shows for a frame. Never lets an exception out.
"""

from . import change_log, doc_epoch, log, seam_edges, turns, warn

_WATCHED = change_log.Kept(errors=False)  # the parts looked at since they last changed (watch)
EDGE_SET = "SoBrepEdgeSet"
BIG = 300  # edges: a part with more gets its seams found a moment after its last change
LATER_MS = 300
_STATE = {
    "on": False,
    "observer": None,
    # (document, object) -> (sensor, the line set's address, the display's address). No node is
    # kept: a node of a deleted object would be gone under a kept reference; its sensor
    # detaches by itself.
    "sensors": {},
    "pending": set(),  # document names whose objects get sensors soon
    "armed": False,
    "warned": set(),
    "picks": None,  # the selection guard (_Picks)
    "later": set(),  # (document, object) whose seams are found when the timer fires
    "timer": None,
}
COUNTS = {"applied": 0, "lines_hidden": 0, "later": 0, "swapped": 0}  # (tests, diagnostics)


_KIND = {}  # Coin's type of the edge set


def _name(node):
    try:
        return node.getName().getString()
    except Exception:
        return ""


def line_set(vobj):
    """The line set FreeCAD draws the object's edges with (the SoBrepEdgeSet in its "Edge"
    group), or None. A body's display holds its steps' too: its own is the one nearest the
    top. (Found by Coin itself: a walk node by node from Python took 2 ms for each part, half
    of the first picture of an assembly of 500.)"""
    try:
        from pivy import coin

        kind = _KIND.get("edges")
        if kind is None or kind.isBad():  # (FreeCAD's Part display is loaded later)
            kind = _KIND["edges"] = coin.SoType.fromName(coin.SbName(EDGE_SET))
        if kind.isBad():
            return None
        search = coin.SoSearchAction()
        search.setType(kind)
        search.setInterest(coin.SoSearchAction.ALL)
        search.setSearchingAll(True)
        search.apply(vobj.RootNode)
        paths = search.getPaths()
        best = None
        for i in range(paths.getLength()):
            path = paths[i]
            size = path.getLength()
            if (best is None or size < best[0]) and _name(path.getNodeFromTail(1)) == "Edge":
                best = size, path.getTail()
        return best[1] if best is not None else None
    except Exception:
        return None


def _wanted(obj):
    """Objects drawn by FreeCAD's part display that can have faces (not sketches)."""
    try:
        if obj.TypeId.startswith("Sketcher::"):
            return False
        if "Shape" not in obj.PropertiesList:
            return False
        vobj = obj.ViewObject
        return vobj is not None and "LineColorArray" in vobj.PropertiesList
    except Exception:
        return False


def apply(obj, node=None, now=False):
    """Cut the hidden edges of `obj` out of its drawn lines. Returns how many lines were
    cut now (0: none, already cut, put off, or the lines and the shape's edges do not
    match). A part with many edges whose seams are not known yet gets them a moment after
    its last change (later), unless `now`: a dialog's live preview changes it at every
    step of a drag, and finding a big part's seams takes a while (0.5 s for 2,700 edges)."""
    try:
        node = node if node is not None else line_set(obj.ViewObject)
        if node is None:
            return 0
        shape = obj.Shape
        if shape.isNull() or shape.countElement("Face") == 0:
            return 0
        index = list(node.coordIndex.getValues())
        if max(index, default=-1) < 0:
            # nothing is drawn (a step hidden since the design was opened: every step but the
            # last): its lines come when it is shown, and the sensor hears them. Finding the
            # seams of every step held the window 8 s after opening a design of 210 steps.
            return 0
        edges = shape.countElement("Edge")
        if not now and edges > BIG and not seam_edges.known(obj, shape):
            later(obj)
            return 0
        hidden = seam_edges.hidden_of(obj, shape, index)
        if not hidden:
            return 0
        if seam_edges.count_lines(index) != edges:
            key = (obj.Document.Name, obj.Name)
            if key not in _STATE["warned"]:
                _STATE["warned"].add(key)
                log(
                    "seam lines: %s draws %d lines for %d edges; its seams are left drawn"
                    % (obj.Label, seam_edges.count_lines(index), edges)
                )
            return 0
        new = seam_edges.collapse(index, {n - 1 for n in hidden})
        if new is None:
            return 0
        sunk = _sink_corners(obj, shape, hidden)
        if sunk:
            new = _sunk_lines(new, shape, hidden, sunk)
        node.coordIndex.setValues(0, len(new), new)
        node.coordIndex.setNum(len(new))
        COUNTS["applied"] += 1
        COUNTS["lines_hidden"] += len(hidden)
        return len(hidden)
    except Exception as exc:
        warn("seam lines: %s" % exc)
        return 0


def _sink_corners(obj, shape, hidden):
    """The corners of a finished form where only hidden lines meet are dots on a smooth body: their
    places in the picture go a little inside it. Returns {number of such a corner from 0: the number of
    its place in the picture}."""
    if not seam_edges._form_stamp(obj):
        return {}
    from pivy import coin

    from . import form_lines

    def nearest_top(kind):
        search = coin.SoSearchAction()
        search.setType(coin.SoType.fromName(coin.SbName(kind)))
        search.setInterest(coin.SoSearchAction.ALL)
        search.setSearchingAll(True)
        search.apply(obj.ViewObject.RootNode)
        paths = [search.getPaths()[i] for i in range(search.getPaths().getLength())]
        return min(paths, key=lambda p: p.getLength()).getTail() if paths else None

    places, points = nearest_top("Coordinate3"), nearest_top("SoBrepPointSet")
    if places is None or points is None:
        return {}
    first, corners = points.startIndex.getValue(), shape.Vertexes
    if places.point.getNum() != first + len(corners):
        return {}  # (not the picture of this shape)
    back, sunk, spots = shape.Placement.inverse(), {}, form_lines.sunk_corners(shape, hidden)
    deep = _deep_spot(places, nearest_top("SoBrepFaceSet"), {
        n: (back.multVec(corners[n].Point), spot) for n, spot in spots.items()})  # fmt: skip
    for n, spot in spots.items():
        drawn, own = places.point[first + n].getValue(), back.multVec(corners[n].Point)
        if max(abs(a - b) for a, b in zip(drawn, own)) < 1e-2:
            places.point.set1Value(first + n, *(deep or spot))
            sunk[n] = first + n
    return sunk


def _deep_spot(places, faces, corners, tries=12):
    """One place well inside the body for all of them: half way through it at the corner where it is
    thickest. A little under the skin they still showed where the skin is seen aslant (it is drawn
    a pixel's slope further back). corners: {number: (its place, a place straight under it)}. None when
    there is no picture to measure on."""
    import numpy as np

    if faces is None or not corners:
        return None
    index = np.array(faces.coordIndex.getValues(), dtype=np.int64)
    if len(index) < 4 or len(index) % 4 or (index[3::4] != -1).any():
        return None
    rows = index.reshape(-1, 4)[:, :3]
    points = np.array([p.getValue() for p in places.point.getValues()], dtype=float)
    a, b, c = points[rows[:, 0]], points[rows[:, 1]], points[rows[:, 2]]
    u, v, best = b - a, c - a, (0.0, None)
    numbers = sorted(corners)
    for n in numbers[:: max(1, len(numbers) // tries)]:
        start, under = (np.array(tuple(x), dtype=float) for x in corners[n])
        way = under - start
        h = np.cross(way, v)
        det = np.einsum("ij,ij->i", u, h)
        some = np.abs(det) > 1e-300
        det = np.where(some, det, 1.0)
        off = start - a
        x = np.einsum("ij,ij->i", off, h) / det
        q = np.cross(off, u)
        y = (q @ way) / det
        far = np.einsum("ij,ij->i", v, q) / det  # (1: as far as `under`)
        far = far[some & (x >= 0) & (y >= 0) & (x + y <= 1) & (far > 0.5)]
        if len(far) and far.min() * np.linalg.norm(way) > best[0]:
            best = far.min() * np.linalg.norm(way), start + way * far.min() / 2
    return None if best[1] is None else tuple(float(x) for x in best[1])


def _sunk_lines(index, shape, hidden, sunk):
    """The shrunk lines of a form drawn at the sunk corner they end in: a line of no length is a dot on
    the screen all the same, and a smooth body was sprinkled with them. (One that ends in two corners
    where a drawn line begins has its dot on that line.)"""
    corners, vertexes = {}, shape.Vertexes
    for n in sunk:
        vertex = vertexes[n]
        corners.setdefault(vertex.hashCode(), []).append((vertex, sunk[n]))
    edges, out = shape.Edges, []
    for k, line in enumerate(seam_edges.polylines(index)):
        if k + 1 in hidden:
            ends = [place for vertex in edges[k].Vertexes for other, place in corners.get(vertex.hashCode(), ())
                    if other.isSame(vertex)]  # fmt: skip
            line = ends[:1] * 2 or line
        out += line + [-1]
    return out


def hidden_lines(obj):
    """The numbers N ("EdgeN") of the edges of `obj` the 3D view does not draw now (tests)."""
    node = line_set(getattr(obj, "ViewObject", None)) if obj is not None else None
    if node is None:
        return set()
    lines = seam_edges.polylines(list(node.coordIndex.getValues()))
    return {k + 1 for k, line in enumerate(lines) if seam_edges.shrunk(line)}


def later(obj):
    """Find obj's seams LATER_MS after the last call (for any part), then cut them out."""
    try:
        _STATE["later"].add((obj.Document.Name, obj.Name))
        COUNTS["later"] += 1
        timer = _STATE["timer"]
        if timer is None:
            from .compat import QtCore

            timer = QtCore.QTimer()
            timer.setSingleShot(True)
            timer.timeout.connect(_later_fired)
            _STATE["timer"] = timer
        timer.start(LATER_MS)
    except Exception as exc:
        warn("seam lines: %s" % exc)


def _later_fired():
    """Each part in a turn of its own. (Those of a big design in one go held the window a third of a second, a moment
    after it was opened.)"""
    keys, _STATE["later"] = _STATE["later"], set()
    for key in sorted(keys):
        turns.soon(lambda key=key: _late(*key), key=("seams",) + key, shows=True, doc=key[0])


def _late(doc_name, name):
    try:
        import FreeCAD as App

        if not _STATE["on"] or doc_name not in App.listDocuments():
            return
        doc = App.getDocument(doc_name)
        if getattr(doc, "Recomputing", False):
            _STATE["later"].add((doc_name, name))  # (once it is done)
            _STATE["timer"].start(LATER_MS)
            return
        obj = doc.getObject(name)
        if obj is not None:
            apply(obj, now=True)
    except Exception as exc:
        warn("seam lines: %s" % exc)


# -- sensors ---------------------------------------------------------------------------------------
def _changed(key, sensor):
    """FreeCAD wrote an object's lines anew: cut its seams out again (before the redraw)."""
    try:
        if not _STATE["on"]:
            return
        if key not in _STATE["sensors"]:
            return
        import FreeCAD as App

        if key[0] not in App.listDocuments():
            return
        obj = App.getDocument(key[0]).getObject(key[1])
        if obj is None:
            return
        try:
            node = sensor.getAttachedField().getContainer()  # (the line set itself)
        except Exception:
            node = None
        apply(obj, node)
    except Exception as exc:
        warn("seam lines: %s" % exc)


def _address(node):
    try:
        return int(node.this)
    except Exception:
        return id(node)


def _root_address(vobj):
    """The address of an object's whole display, or None."""
    try:
        return _address(vobj.RootNode)
    except Exception:
        return None


def _attached(sensor):
    try:
        return sensor.getAttachedField() is not None
    except Exception:
        return False


def _attach(obj):
    key = (obj.Document.Name, obj.Name)
    held = _STATE["sensors"].get(key)
    root = _root_address(obj.ViewObject)
    if held is not None and root is not None and held[2] == root and _attached(held[0]):
        return  # the same display, its line set still there: no need to look for it again
        # (3 ms for each object: 0.2 s after every change of a design of 120 steps)
    node = line_set(obj.ViewObject)
    if node is None:
        return
    if held is not None:
        if held[1] == _address(node) and _attached(held[0]):
            _STATE["sensors"][key] = (held[0], held[1], root)
            return
        _detach(key)
    from pivy import coin

    sensor = coin.SoFieldSensor(_changed, key)
    sensor.attach(node.coordIndex)
    _STATE["sensors"][key] = (sensor, _address(node), root)
    apply(obj, node)


def _detach(key):
    held = _STATE["sensors"].pop(key, None)
    if held is None:
        return
    try:
        held[0].detach()
    except Exception:
        pass


def watch(doc):
    """Sensors on every part of `doc` (once each), its seams cut out now."""
    for obj in _WATCHED.due(doc, doc.Objects):
        try:
            if _wanted(obj):
                _attach(obj)
                if (doc.Name, obj.Name) not in _STATE["sensors"]:
                    _WATCHED.forget(doc.Name, [obj.Name])  # (not drawn yet: looked at again)
        except Exception as exc:
            warn("seam lines: %s" % exc)


def schedule(doc):
    try:
        if getattr(doc, "Temporary", False):
            return  # (a file being read into a design nobody sees: its parts get another one)
        _STATE["pending"].add(doc.Name)
    except Exception:
        return
    if not _STATE["armed"]:
        _STATE["armed"] = True
        # (while a file is opened: as soon as it is read, before FreeCAD shows the design)
        if not doc_epoch.held(_run):
            from .compat import QtCore

            QtCore.QTimer.singleShot(0, _run)


def _run():
    if doc_epoch.held(_run):
        return
    _STATE["armed"] = False
    names, _STATE["pending"] = _STATE["pending"], set()
    if not _STATE["on"]:
        return
    import FreeCAD as App

    for name in names:
        try:
            if name not in App.listDocuments():
                continue
            doc = App.getDocument(name)
            if getattr(doc, "Restoring", False) or getattr(doc, "Recomputing", False):
                schedule(doc)
                continue
            watch(doc)
        except Exception as exc:
            warn("seam lines: %s" % exc)


def _forget(doc_name):
    for key in [k for k in _STATE["sensors"] if k[0] == doc_name]:
        _detach(key)
    _STATE["warned"] = {k for k in _STATE["warned"] if k[0] != doc_name}
    seam_edges.forget(doc_name)


class _Watch:
    def slotCreatedObject(self, obj):
        try:
            schedule(obj.Document)
        except Exception:
            pass

    def slotRecomputedDocument(self, doc):
        schedule(doc)

    def slotFinishRestoreDocument(self, doc):
        schedule(doc)

    def slotCreatedDocument(self, doc):
        schedule(doc)

    def slotDeletedObject(self, obj):
        try:
            _detach((obj.Document.Name, obj.Name))
            seam_edges.forget_object(obj.Document.Name, obj.Name)
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            _forget(doc.Name)
        except Exception:
            pass


# -- a seam is never selected -----------------------------------------------------------------------
class _Picks:
    """A last guard: an invisible line picked anyway (the selection's own click paths take
    the next thing there, selection_ui._click; a click FreeCAD handles alone, as in a sketch,
    can still meet the spot a seam is shrunk to) is swapped for its face. Only picks made in
    the 3D view (they carry the point clicked); a script may select any edge."""

    def addSelection(self, doc, obj, sub, pnt=None):
        try:
            if not _STATE["on"] or not sub or "Edge" not in str(sub):
                return
            if not pnt or all(abs(float(c)) < 1e-12 for c in pnt):
                return
            from .compat import QtCore

            QtCore.QTimer.singleShot(0, lambda: unselect_seam(doc, obj, str(sub)))
        except Exception as exc:
            warn("seam lines: %s" % exc)


def unselect_seam(doc_name, obj_name, sub):
    """If `sub` of the selected object is an invisible line, select its face instead.
    True when it was swapped."""
    try:
        import FreeCAD as App
        import FreeCADGui as Gui

        top = App.getDocument(doc_name).getObject(obj_name)
        if top is None:
            return False
        path, _dot, leaf = sub.rpartition(".")
        owner = top.getSubObject(path + ".", retType=1) if path else top
        if owner is None or not leaf.startswith("Edge"):
            return False
        if not seam_edges.is_hidden(owner, leaf):
            return False
        if not Gui.Selection.isSelected(top, sub):
            return False
        face = seam_edges.face_of(owner, leaf)
        Gui.Selection.removeSelection(top, sub)
        if face:
            Gui.Selection.addSelection(top, (path + "." if path else "") + face)
        COUNTS["swapped"] += 1
        log("seam lines: %s.%s is no edge (a seam): %s selected" % (top.Label, sub, face))
        return True
    except Exception as exc:
        warn("seam lines: %s" % exc)
        return False


def enable():
    """Fission 180's interface is on: no seam lines in any design's 3D view."""
    try:
        import FreeCAD as App
        import FreeCADGui as Gui

        _STATE["on"] = True
        if _STATE["observer"] is None:
            _STATE["observer"] = _Watch()
            App.addDocumentObserver(_STATE["observer"])
        if _STATE["picks"] is None:
            _STATE["picks"] = _Picks()
            Gui.Selection.addObserver(_STATE["picks"])
        for doc in App.listDocuments().values():
            schedule(doc)
    except Exception as exc:
        warn("seam lines: %s" % exc)


def disable():
    """Off: the sensors go (FreeCAD draws the seams again at its next redraw of a part)."""
    _STATE["on"] = False
    _WATCHED.forget()
    for key in list(_STATE["sensors"]):
        _detach(key)
