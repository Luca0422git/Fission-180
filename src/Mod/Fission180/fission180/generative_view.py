# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the GENERATIVE DESIGN workspace draws in the 3D view: the bodies to keep in green, the ones to avoid in red, the
starting shape in yellow, the space the part may use, and the outcomes (one in its place, or up to four side by side).

Coin nodes only, never objects of the design: nothing of it is in the file or the undo history, and a click goes through to
the faces behind. Which of it shows is up to generative_ui.py (and the Explore window)."""

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, warn
from . import generative as gen
from . import generative_core as core
from . import view_words
from .i18n import shown as shown_text

ROOT_NAME = "Fission180Generative"
KEEP = (0.20, 0.72, 0.32)
AVOID = (0.88, 0.22, 0.18)
START = (0.93, 0.76, 0.18)
SPACE = (0.45, 0.68, 0.95)
PART = (0.70, 0.74, 0.79)
WEAK = (0.86, 0.60, 0.30)  # an outcome below the limits, or one that cannot be made as asked
STALE = (0.42, 0.42, 0.45)  # one that is out of date: what it says holds no longer
MOST = 4  # side by side

STATE = {
    "root": None,
    "view": None,
    "doc": None,  # name
    "key": None,  # what the coats show
    "space": False,  # Preview Space is on
    "space_key": None,
    "shown": [],  # names of the outcomes drawn
    "shown_key": None,
    "hidden": {},  # object name -> whichChild before the outcomes were drawn
    "live": None,  # the density drawn while the shape is being found
    "places": [],  # the shift of each outcome drawn (tests)
}


def _coin():
    from pivy import coin

    return coin


# -- the root --------------------------------------------------------------------------------------
def _view(doc):
    try:
        view = Gui.getDocument(doc.Name).ActiveView
        return view if hasattr(view, "getSceneGraph") else None
    except Exception:
        return None


def _parts(doc):
    """[coats, space, outcomes, live]: four separators of the root in the design's view, or None."""
    view = _view(doc)
    if view is None:
        return None
    if STATE["root"] is None or STATE["view"] is not view or STATE["doc"] != doc.Name:
        clear()
        coin = _coin()
        root = coin.SoSeparator()
        root.setName(ROOT_NAME)
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        root.addChild(pick)
        for _i in range(4):
            root.addChild(coin.SoSeparator())
        view.getSceneGraph().addChild(root)
        STATE.update(root=root, view=view, doc=doc.Name)
    root = STATE["root"]
    return [root.getChild(i) for i in range(1, 5)]


def clear():
    """All of it away, the design's own bodies back."""
    _show_design()
    root, view = STATE["root"], STATE["view"]
    STATE.update(root=None, view=None, doc=None, key=None, space_key=None, shown=[], shown_key=None, live=None, places=[])
    if root is not None and view is not None:
        try:
            view.getSceneGraph().removeChild(root)
        except Exception:
            pass  # (the view went with its design)


def forget(name):
    """The design is closed: nothing of its view is touched any more."""
    if STATE["doc"] == name:
        STATE.update(root=None, view=None, doc=None, key=None, space_key=None, shown=[], shown_key=None, live=None, hidden={})


# -- drawing ---------------------------------------------------------------------------------------
def _skin(points, triangles, color, transparency=0.0, over=False, crease=0.5, back=False):
    from .simulation_results_view import _faces, _floats, _ints

    coin = _coin()
    sep = coin.SoSeparator()
    hints = coin.SoShapeHints()
    hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
    hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE if not back else coin.SoShapeHints.SOLID
    hints.creaseAngle = crease
    sep.addChild(hints)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*color)
    material.ambientColor.setValue(*[0.4 * c for c in color])
    material.specularColor.setValue(0.14, 0.14, 0.14)
    material.shininess.setValue(0.3)
    material.transparency.setValue(transparency)
    sep.addChild(material)
    if over:  # (a coat on faces that are there: a hair in front of them)
        offset = coin.SoPolygonOffset()
        offset.factor = -1.5
        offset.units = -1.5
        sep.addChild(offset)
    coords = coin.SoCoordinate3()
    _floats(coords.point, points, 3)
    sep.addChild(coords)
    faces = coin.SoIndexedFaceSet()
    _ints(faces.coordIndex, _faces(triangles))
    sep.addChild(faces)
    return sep


def _lines(shape, color, width=1.5, step=1.0):
    """The edges of a Part shape."""
    from .simulation_results_view import _floats, _ints

    coin = _coin()
    points, index = [], []
    for edge in shape.Edges:
        try:
            row = edge.discretize(2) if edge.Curve.TypeId == "Part::GeomLine" else edge.discretize(Deflection=0.1 * step)
        except Exception:
            continue
        for p in row:
            index.append(len(points))
            points.append((p.x, p.y, p.z))
        index.append(-1)
    sep = coin.SoSeparator()
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    sep.addChild(light)
    paint = coin.SoBaseColor()
    paint.rgb.setValue(*color)
    sep.addChild(paint)
    style = coin.SoDrawStyle()
    style.lineWidth.setValue(width)
    sep.addChild(style)
    if points:
        coords = coin.SoCoordinate3()
        _floats(coords.point, points, 3)
        sep.addChild(coords)
        lines = coin.SoIndexedLineSet()
        _ints(lines.coordIndex, index)
        sep.addChild(lines)
    return sep


def _label(text, place, color=(1.0, 1.0, 1.0)):
    coin = _coin()
    sep = coin.SoSeparator()
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    sep.addChild(light)
    paint = coin.SoBaseColor()
    paint.rgb.setValue(*color)
    sep.addChild(paint)
    move = coin.SoTranslation()
    move.translation.setValue(*[float(c) for c in place])
    sep.addChild(move)
    if not view_words.plain(shown_text(text)):
        sep.addChild(view_words.node(coin, shown_text(text).split("\n"), 15, color))
        return sep
    font = coin.SoFont()
    font.name.setValue("sans:bold")
    font.size.setValue(15)
    sep.addChild(font)
    words = coin.SoText2()
    words.justification = coin.SoText2.CENTER
    words.spacing.setValue(-1.1)  # (the lines go up from the place, away from the part)
    lines = shown_text(text).split("\n")[::-1]
    for i, line in enumerate(lines):
        words.string.set1Value(i, line)
    sep.addChild(words)
    return sep


def _mesh(shape, size):
    from .generative import _tessellated

    return _tessellated(shape, max(size / 60.0, 0.05))


# -- the bodies' parts in the study, and the space -------------------------------------------------
def _visible(body):
    try:
        return bool(body.ViewObject.Visibility)
    except Exception:
        return True


def _coat_key(study):
    if study is None:
        return None
    sim = gen._sim()
    rows = []
    for role, found in (("keep", gen.kept(study)), ("avoid", gen.avoided(study)), ("start", [gen.starting(study)])):
        for body in found:
            if body is not None and _visible(body):
                rows.append((role, body.Name, sim._shape_key(sim._shape_facts(body))))
    return (study.Name, tuple(rows))


def refresh(doc, study, force=False):
    """The coats of the active study's bodies (drawn again only when something changed), and the space when it is on."""
    try:
        parts = _parts(doc) if doc is not None else None
        if parts is None:
            clear()
            return
        if STATE["shown"]:  # (outcomes: they have coats of their own)
            parts[0].removeAllChildren()
            STATE["key"] = None
            _draw_space(parts[1], study, force)
            _hide_design()
            return
        key = _coat_key(study)
        if force or key != STATE["key"]:
            STATE["key"] = key
            parts[0].removeAllChildren()
            for role, name, _key in key[1] if key is not None else ():
                shape = bodies.global_shape(doc.getObject(name), copy=False)
                color = {"keep": KEEP, "avoid": AVOID, "start": START}[role]
                points, triangles = _mesh(shape, shape.BoundBox.DiagonalLength)
                parts[0].addChild(_skin(points, triangles, color, 0.35 if role != "start" else 0.6, over=True))
        _draw_space(parts[1], study, force)
    except Exception as exc:
        warn("generative view: %s" % exc)


def show_space(on):
    STATE["space"] = bool(on)


def space_on():
    return bool(STATE["space"])


def _draw_space(part, study, force=False):
    """The room the part may use (Preview Space): see-through, with its edges."""
    if not STATE["space"] or study is None or STATE["shown"]:
        if STATE["space_key"] is not None:
            part.removeAllChildren()
            STATE["space_key"] = None
        return
    try:
        key = (study.Name, gen.fingerprint(study))
    except Exception:
        key = (study.Name, None)
    if key == STATE["space_key"] and not force:
        return
    STATE["space_key"] = key
    part.removeAllChildren()
    try:
        # (each way of making has free room of its own shape in front of the bolts: the first one ticked is shown)
        space = gen.Space(study, next(iter(core.makings(gen.settings(study))), None))
    except core.GenerativeError:
        return  # (Pre-check says why)
    size = space.shape.BoundBox.DiagonalLength
    points, triangles = _mesh(space.shape, size)
    part.addChild(_lines(space.shape, SPACE, 1.6, size / 100.0))
    part.addChild(_skin(points, triangles, SPACE, 0.82))


# -- the design's own bodies, off while outcomes show ------------------------------------------------
def _hide_design():
    try:
        doc = App.getDocument(STATE["doc"])
    except Exception:
        return
    for obj in doc.Objects:
        try:
            switch = obj.ViewObject.SwitchNode
            which = switch.whichChild.getValue()
            if which != -1:
                STATE["hidden"][obj.Name] = which
                switch.whichChild = -1
        except Exception:
            continue


def _show_design():
    hidden, STATE["hidden"] = STATE["hidden"], {}
    try:
        doc = App.getDocument(STATE["doc"]) if STATE["doc"] else None
    except Exception:
        doc = None
    for name, which in hidden.items() if doc is not None else ():
        try:
            vo = doc.getObject(name).ViewObject
            if vo.Visibility and vo.SwitchNode.whichChild.getValue() == -1:
                vo.SwitchNode.whichChild = which
        except Exception:
            continue


# -- outcomes --------------------------------------------------------------------------------------
def shown():
    return list(STATE["shown"])


def _across(view, box):
    """How far the next one stands: along the screen's right hand (so a row of them fills a wide view), a little more than
    the part is wide that way."""
    try:
        from pivy import coin

        right = view.getCameraNode().orientation.getValue().multVec(coin.SbVec3f(1, 0, 0)).getValue()
    except Exception:
        right = (1.0, 0.0, 0.0)
    sizes = [box[i + 3] - box[i] for i in range(3)]
    wide = sum(abs(c) * s for c, s in zip(right, sizes))
    return [1.12 * max(wide, 0.4 * max(sizes)) * float(c) for c in right]


def show_outcomes(doc, names, say=None, fit=False):
    """Draw these outcomes instead of the design ([] = the design again). say(row) -> the label's text."""
    try:
        names = [n for n in names if doc.getObject(n) is not None][:MOST]
        parts = _parts(doc)
        if parts is None:
            return False
        rows = {}
        for name in names:
            obj = doc.getObject(name)
            study = getattr(obj, gen.STUDY_LINK, None)
            for row in gen.rows(study) if study is not None else ():
                rows[row["name"]] = row
        names = [n for n in names if n in rows and gen.mesh_of(doc.getObject(n)) is not None]
        key = tuple((n, rows[n]["mass"], rows[n]["state"], rows[n]["stale"]) for n in names)
        if key == STATE["shown_key"] and names == STATE["shown"]:
            return bool(names)
        parts[2].removeAllChildren()
        STATE.update(shown=names, shown_key=key, places=[])
        if not names:
            _show_design()
            parts[0].removeAllChildren()
            STATE["key"] = None
            return False
        _hide_design()
        parts[1].removeAllChildren()
        STATE["space_key"] = None
        parts[0].removeAllChildren()  # (the kept bodies are coated on each outcome instead)
        STATE["key"] = None
        coin = _coin()
        meshes = [gen.mesh_of(doc.getObject(n)) for n in names]
        box = [min(float(p[:, i].min()) for p, _t in meshes) for i in range(3)]
        box += [max(float(p[:, i].max()) for p, _t in meshes) for i in range(3)]
        across = _across(STATE["view"], box)
        coats = []
        study = getattr(doc.getObject(names[0]), gen.STUDY_LINK)
        for body in gen.kept(study):
            shape = bodies.global_shape(body, copy=False)
            coats.append(_mesh(shape, shape.BoundBox.DiagonalLength))
        for number, (name, (points, triangles)) in enumerate(zip(names, meshes)):
            row = rows[name]
            sep = coin.SoSeparator()
            move = coin.SoTranslation()
            shift = [number * c for c in across]
            move.translation.setValue(*shift)
            sep.addChild(move)
            sep.addChild(_skin(points, triangles, STALE if row["stale"] else PART if row["state"] == core.MEETS else WEAK, crease=0.7))
            for coat in coats if not row["stale"] else ():
                sep.addChild(_skin(coat[0], coat[1], KEEP, 0.45, over=True))
            if say is not None:
                top = [0.5 * (box[0] + box[3]), 0.5 * (box[1] + box[4]), box[5] + 0.12 * max(box[i + 3] - box[i] for i in range(3))]
                sep.addChild(_label(say(row), top))
            parts[2].addChild(sep)
            STATE["places"].append(shift)
        if fit:
            fit_view()
        return True
    except Exception as exc:
        warn("generative view: %s" % exc)
        return False


def fit_view():
    try:
        STATE["view"].fitAll()
    except Exception as exc:
        warn("generative view: %s" % exc)


def camera(back=None):
    """The camera as text; with `back`, put that one back."""
    try:
        view = STATE["view"] or Gui.ActiveDocument.ActiveView
        if back:
            view.setCamera(back)
        return view.getCamera()
    except Exception as exc:
        warn("generative view: %s" % exc)
        return None


# -- the shape while it is being found --------------------------------------------------------------
def show_live(doc, picture):
    """picture: (grid, density) of the task that works now, or None. A quick look: the outer faces of the filled cubes."""
    try:
        parts = _parts(doc)
        if parts is None:
            return
        if picture is None:
            if STATE["live"] is not None:
                parts[3].removeAllChildren()
                STATE["live"] = None
            return
        if picture is STATE["live"] or STATE["shown"]:
            return
        STATE["live"] = picture
        points, triangles = cube_faces(*picture)
        parts[3].removeAllChildren()
        if len(triangles):
            parts[3].addChild(_skin(points, triangles, PART, crease=0.0))
    except Exception as exc:
        warn("generative view, live: %s" % exc)


def cube_faces(grid, density, level=0.5):
    """(points, triangles) of the outer faces of the cubes that are at least `level` full."""
    import numpy as np

    full = np.pad(np.asarray(density) >= level, 1)
    origin, h = np.asarray(grid.origin, float), float(grid.step)
    points, triangles, count = [], [], 0
    for axis in range(3):
        for side in (0, 1):
            beside = np.roll(full, 1 if side == 0 else -1, axis)
            cells = np.argwhere(full & ~beside) - 1
            if not len(cells):
                continue
            a, b = (axis + 1) % 3, (axis + 2) % 3
            base = cells.astype(float)
            base[:, axis] += side
            corners = np.repeat(base[:, None, :], 4, axis=1)
            corners[:, 1, a] += 1
            corners[:, 2, a] += 1
            corners[:, 2, b] += 1
            corners[:, 3, b] += 1
            if side == 0:  # (seen from outside: the other way round)
                corners = corners[:, ::-1]
            points.append(origin + h * corners.reshape(-1, 3))
            first = count + 4 * np.arange(len(cells))[:, None]
            triangles.append(np.concatenate([first + [0, 1, 2], first + [0, 2, 3]]))
            count += 4 * len(cells)
    if not points:
        return np.zeros((0, 3)), np.zeros((0, 3), int)
    return np.concatenate(points), np.concatenate(triangles)


# -- little pictures for the lists ------------------------------------------------------------------
_PICTURES = {}


def thumbnail(obj, width=220, height=160):
    """PNG bytes of an outcome, drawn without the 3D view (ai/render_core), kept until the outcome changes."""
    text = getattr(obj, gen.MESH_PROP, "")
    key = (hash(text), width, height)
    if key not in _PICTURES:
        from .ai import render_core

        mesh = gen.mesh_of(obj)
        if mesh is None:
            return None
        png, _info = render_core.render(
            [{"points": mesh[0], "triangles": mesh[1], "color": tuple(255 * c for c in PART)}], (), width, height, "iso", triad=False
        )
        if len(_PICTURES) > 60:
            _PICTURES.clear()
        _PICTURES[key] = png
    return _PICTURES[key]
