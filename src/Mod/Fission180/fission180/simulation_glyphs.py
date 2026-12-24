# SPDX-License-Identifier: LGPL-2.1-or-later
"""The constraints and loads of the active study drawn on the model, like Fusion's glyphs
(research 3.12): small cones standing on a Fixed face (a ground symbol), cones pointing at the
axis of a Pin, balls rolling on a Frictionless face, arrows along a Prescribed Displacement,
arrows pushing on a Force's faces along its direction, a field of short arrows into a
Pressure's faces, a curved arrow around a Moment's axis, a big arrow for gravity. They keep
the same size on the screen whatever the zoom, and are only drawn: Coin nodes in the 3D view,
never document properties (nothing in the file, nothing in the undo history), never picked (a
click goes through them to the face behind). Shown only in the SIMULATION workspace.

A dialog that is open draws its preview with preview() (the same glyphs, lighter) and takes it
away with clear_preview(). sim-results can hide them while results show: set_visible(False).
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part

from . import bodies, warn
from . import simulation_setup_core as score

# colours (r, g, b) of each family of glyphs (Fission 180's own palette)
HOLD = (0.10, 0.62, 0.66)  # constraints: teal
HOLD_PART = (0.38, 0.78, 0.82)  # a Fixed that holds only some directions
JOIN = (0.45, 0.55, 0.62)  # bolt and rigid body connectors: steel grey
GONE = (0.90, 0.16, 0.12)  # faces Simplify takes off: red
STAND_IN = (0.25, 0.62, 0.86)  # what stands in for a body (Replace with Primitives): blue
PUSH = (0.96, 0.52, 0.10)  # forces, moments, bearing loads
PRESS = (0.90, 0.30, 0.22)  # pressure
WEIGHT = (0.58, 0.40, 0.88)  # gravity
LOST = (0.85, 0.15, 0.15)
MESH = (0.30, 0.80, 0.35)  # local mesh controls: green dots (Fusion previews them so)
DOF = (0.86, 0.26, 0.66)  # DOF View: the ways a body can still move
HEAT = (0.92, 0.20, 0.14)  # thermal loads: heat, a temperature
COOL = (0.20, 0.50, 0.92)  # air or a liquid that takes heat, a temperature below the room's
GLOW = (0.96, 0.74, 0.12)  # radiation
MELT = (0.95, 0.35, 0.75)  # where molten plastic comes in
ROOM = 20.0  # °C

STATE = {
    "root": None,  # SoSeparator in the view's scene graph
    "view": None,  # the view it is in
    "doc": None,
    "scale": None,  # the SoScale every glyph shares (screen size)
    "size": None,  # mm of a glyph now
    "key": None,  # what was drawn (the study and its items)
    "preview": None,  # SoSeparator of the open dialog's preview
    "visible": True,
    "counts": {},  # item name -> number of glyphs drawn (tests)
    "preview_count": 0,
    "dof": False,  # DOF View is on: the free movements are drawn too
}


def _coin():
    from pivy import coin

    return coin


# -- placing the root ------------------------------------------------------------------------
def _view(doc):
    try:
        gdoc = Gui.getDocument(doc.Name) if doc is not None else None
        view = gdoc.ActiveView if gdoc is not None else None
        if view is None or not hasattr(view, "getSceneGraph"):
            return None
        return view
    except Exception:
        return None


def _ensure_root(doc):
    coin = _coin()
    view = _view(doc)
    if view is None:
        return None
    if STATE["root"] is not None and STATE["view"] is view:
        return STATE["root"]
    clear()
    root = coin.SoSeparator()
    root.setName("Fission180SimGlyphs")
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE
    root.addChild(pick)
    switch = coin.SoSwitch()
    switch.whichChild = coin.SO_SWITCH_ALL if STATE["visible"] else coin.SO_SWITCH_NONE
    root.addChild(switch)
    STATE["scale"] = coin.SoScale()
    try:
        view.getSceneGraph().addChild(root)
    except Exception as exc:
        warn("simulation glyphs: %s" % exc)
        return None
    STATE["root"], STATE["view"], STATE["doc"] = root, view, doc.Name
    STATE["key"] = None
    _set_size(doc)
    return root


def _content():
    root = STATE["root"]
    return root.getChild(1) if root is not None else None


def clear():
    """Take every glyph away (leaving the workspace, another design in front)."""
    clear_preview()
    root, view = STATE["root"], STATE["view"]
    STATE["root"] = STATE["view"] = STATE["doc"] = None
    STATE["key"] = None
    STATE["counts"] = {}
    if root is None or view is None:
        return
    try:
        view.getSceneGraph().removeChild(root)
    except Exception:
        pass  # the view went with its document


def set_visible(on):
    """Show or hide the glyphs (sim-results hides them while results show, if it wants)."""
    STATE["visible"] = bool(on)
    content = _content()
    if content is not None:
        coin = _coin()
        content.whichChild = coin.SO_SWITCH_ALL if on else coin.SO_SWITCH_NONE


def visible():
    return bool(STATE["visible"])


# -- the size on the screen ----------------------------------------------------------------------
_CENTRE = {"key": None, "value": None}


def _model_centre(doc):
    """(centre, diagonal) of the design's shown solids, read again only after a change."""
    try:
        from . import doc_epoch

        epoch = doc_epoch.key()
        key = (doc.Name, epoch) if epoch is not None else None
    except Exception:
        key = None
    if key is not None and _CENTRE["key"] == key:
        return _CENTRE["value"]
    value = _measure_centre(doc)
    _CENTRE["key"], _CENTRE["value"] = key, value
    return value


def _measure_centre(doc):
    try:
        box = None
        from . import simulation_lattice

        for body in simulation_lattice.solid_bodies(doc, shown=True):
            b = bodies.global_shape(body, copy=False).BoundBox
            if box is None:
                box = b
            else:
                box.add(b)
        if box is not None:
            _CENTRE["half"] = (box.XLength / 2.0, box.YLength / 2.0, box.ZLength / 2.0)
            return App.Vector(box.Center), box.DiagonalLength
    except Exception:
        pass
    _CENTRE["half"] = (50.0, 50.0, 50.0)
    return App.Vector(0, 0, 0), 100.0


def _set_size(doc):
    from . import taskui

    view = STATE["view"]
    if view is None:
        return False
    centre, _diag = _model_centre(doc)
    size = score.glyph_size(taskui.mm_per_pixel(view, centre))
    old = STATE["size"]
    if old is not None and abs(size - old) <= 0.03 * old:
        return False
    STATE["size"] = size
    if STATE["scale"] is not None:
        STATE["scale"].scaleFactor.setValue(size, size, size)
    return True


def follow_zoom():
    """The view zoomed: the glyphs keep their size on the screen."""
    try:
        if STATE["root"] is None:
            return
        doc = App.getDocument(STATE["doc"]) if STATE["doc"] else None
        if doc is not None:
            _set_size(doc)
    except Exception:
        pass


def size():
    """The length of a glyph now (mm)."""
    return STATE["size"]


# -- building glyphs (unit models; one shared SoScale gives them their size) ----------------------
def _material(color, transparency=0.0):
    coin = _coin()
    mat = coin.SoMaterial()
    mat.diffuseColor.setValue(*color)
    mat.emissiveColor.setValue(*[c * 0.45 for c in color])
    mat.transparency.setValue(transparency)
    return mat


def _place(point, direction, model, scaled=True):
    """A glyph `model` (drawn along local -Y, its tip at the origin) at `point` turned so local
    -Y runs along `direction`."""
    coin = _coin()
    sep = coin.SoSeparator()
    transform = coin.SoTransform()
    transform.translation.setValue(point.x, point.y, point.z)
    d = App.Vector(direction)
    if d.Length > 1e-12:
        d.normalize()
        transform.rotation.setValue(
            coin.SbRotation(coin.SbVec3f(0.0, -1.0, 0.0), coin.SbVec3f(d.x, d.y, d.z))
        )
    sep.addChild(transform)
    if scaled and STATE["scale"] is not None:
        sep.addChild(STATE["scale"])
    sep.addChild(model)
    return sep


def _cylinder(y0, y1, radius):
    coin = _coin()
    sep = coin.SoSeparator()
    t = coin.SoTranslation()
    t.translation.setValue(0.0, (y0 + y1) / 2.0, 0.0)
    cyl = coin.SoCylinder()
    cyl.radius.setValue(radius)
    cyl.height.setValue(abs(y1 - y0))
    sep.addChild(t)
    sep.addChild(cyl)
    return sep


def _cone_down(tip_y, height, radius):
    """A cone whose tip is at (0, tip_y, 0) pointing to -Y."""
    coin = _coin()
    sep = coin.SoSeparator()
    t = coin.SoTransform()
    t.translation.setValue(0.0, tip_y + height / 2.0, 0.0)
    t.rotation.setValue(coin.SbVec3f(1.0, 0.0, 0.0), math.pi)
    cone = coin.SoCone()
    cone.bottomRadius.setValue(radius)
    cone.height.setValue(height)
    sep.addChild(t)
    sep.addChild(cone)
    return sep


def _sphere(y, radius):
    coin = _coin()
    sep = coin.SoSeparator()
    t = coin.SoTranslation()
    t.translation.setValue(0.0, y, 0.0)
    ball = coin.SoSphere()
    ball.radius.setValue(radius)
    sep.addChild(t)
    sep.addChild(ball)
    return sep


_MODELS = {}


def _model(name):
    """The unit model of a glyph (made once, shared by every glyph of that kind)."""
    found = _MODELS.get(name)
    if found is not None:
        return found
    coin = _coin()
    model = coin.SoSeparator()
    if name == "arrow":  # length 1, tip at the origin
        model.addChild(_cone_down(0.0, 0.28, 0.09))
        model.addChild(_cylinder(0.26, 1.0, 0.03))
    elif name == "short_arrow":
        model.addChild(_cone_down(0.0, 0.2, 0.07))
        model.addChild(_cylinder(0.18, 0.55, 0.022))
    elif name == "big_arrow":
        model.addChild(_cone_down(0.0, 0.5, 0.16))
        model.addChild(_cylinder(0.45, 2.0, 0.06))
        model.addChild(_sphere(2.1, 0.16))
    elif name == "ground":  # Fixed: a cone standing on the face with a plate on top
        model.addChild(_cone_down(0.0, 0.42, 0.19))
        model.addChild(_cylinder(0.42, 0.48, 0.27))
    elif name == "pin":
        model.addChild(_cone_down(0.0, 0.26, 0.1))
        model.addChild(_cylinder(0.26, 0.42, 0.035))
        model.addChild(_sphere(0.46, 0.07))
    elif name == "ball":
        model.addChild(_sphere(0.0, 0.22))
    elif name == "dot":
        model.addChild(_sphere(0.0, 0.07))
    elif name == "dof_arrow":  # DOF View: a long arrow (length 2.2)
        model.addChild(_cone_down(0.0, 0.42, 0.14))
        model.addChild(_cylinder(0.4, 2.2, 0.045))
    elif name == "roller":  # Frictionless: a ball on the face with a plate on top
        model.addChild(_sphere(0.12, 0.12))
        model.addChild(_cylinder(0.24, 0.28, 0.2))
    model.ref()  # kept for the session (Coin deletes an unreferenced node)
    _MODELS[name] = model
    return model


def _polyline(points, color, width=3.0):
    coin = _coin()
    sep = coin.SoSeparator()
    sep.addChild(_material(color))
    style = coin.SoDrawStyle()
    style.lineWidth.setValue(width)
    sep.addChild(style)
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(points), [tuple(p) for p in points])
    sep.addChild(coords)
    lines = coin.SoLineSet()
    lines.numVertices.setValue(len(points))
    sep.addChild(lines)
    return sep


# -- where the glyphs go -------------------------------------------------------------------------
def _element(obj, sub, shapes=None):
    """The picked element in design coordinates, or None. `shapes`: {(document, object name):
    its shape in design coordinates} kept by the caller for its loop over the picks, so a
    moved body is copied once, not once per pick (40 ms a copy of a 366-face plate, S12-06)."""
    try:
        if shapes is None:
            shape = bodies.global_shape(obj, copy=False)
        else:
            key = (obj.Document.Name, obj.Name)
            shape = shapes.get(key)
            if shape is None:
                shape = shapes[key] = bodies.global_shape(obj, copy=False)
        element = shape.getElement(sub.split(".")[-1])
        if element is None or element.isNull():
            return None
        return element
    except Exception:
        return None


def _length_along(face, fixed, along_u, a, b, steps=6):
    """Length of the curve on `face` from parameter a to b along u (or v) at `fixed`."""
    total = 0.0
    last = None
    for i in range(steps + 1):
        t = a + (b - a) * i / float(steps)
        point = face.valueAt(t, fixed) if along_u else face.valueAt(fixed, t)
        if last is not None:
            total += (point - last).Length
        last = point
    return total


def _face_samples(face, spacing, most=4):
    """[(point, outward normal)] spread over a face."""
    out = []
    try:
        u0, u1, v0, v1 = face.ParameterRange
        extent_u = _length_along(face, (v0 + v1) / 2.0, True, u0, u1)
        extent_v = _length_along(face, (u0 + u1) / 2.0, False, v0, v1)
        nu = score.samples_per_side(extent_u, spacing, most)
        nv = score.samples_per_side(extent_v, spacing, most)
        for fu in score.grid_fractions(nu):
            for fv in score.grid_fractions(nv):
                u, v = u0 + (u1 - u0) * fu, v0 + (v1 - v0) * fv
                if not face.isPartOfDomain(u, v):
                    continue
                out.append((face.valueAt(u, v), face.normalAt(u, v)))
    except Exception:
        pass
    if not out:
        try:
            centre = face.CenterOfMass
            u, v = face.Surface.parameter(centre)
            out.append((centre, face.normalAt(u, v)))
        except Exception:
            pass
    return out


def _edge_samples(edge, count=3):
    out = []
    try:
        a, b = edge.FirstParameter, edge.LastParameter
        for f in score.grid_fractions(count):
            out.append(edge.valueAt(a + (b - a) * f))
    except Exception:
        pass
    return out


def _anchors(refs, spacing, most=4):
    """[(point, normal or None, kind)] of every pick: faces give several points with their
    normals, edges a few points, corners one."""
    from . import simulation

    out = []
    shapes = {}
    for obj, sub in simulation._picks(refs):
        element = _element(obj, sub, shapes)
        if element is None:
            continue
        name = sub.split(".")[-1]
        if name.startswith("Face"):
            out += [(p, n, "face") for p, n in _face_samples(element, spacing, most)]
        elif name.startswith("Edge"):
            out += [(p, None, "edge") for p in _edge_samples(element)]
        elif name.startswith("Vertex"):
            out.append((element.Point, None, "vertex"))
    return out


def _round_axis(refs):
    """(centre, axis, radius) of the first cylindrical face picked, or None."""
    from . import simulation

    shapes = {}
    for obj, sub in simulation._picks(refs):
        face = _element(obj, sub, shapes)
        try:
            surface = face.Surface
            if "Cylinder" not in surface.TypeId:
                continue
            axis = App.Vector(surface.Axis)
            centre = App.Vector(surface.Center)
            # the middle of the face along the axis
            mid = face.CenterOfMass
            centre = centre + axis * (mid - centre).dot(axis)
            return centre, axis, surface.Radius
        except Exception:
            continue
    return None


def _centroid(refs):
    from . import simulation

    points = []
    shapes = {}
    for obj, sub in simulation._picks(refs):
        element = _element(obj, sub, shapes)
        if element is None:
            continue
        try:
            points.append(element.CenterOfMass)
        except Exception:
            try:
                points.append(element.Point)
            except Exception:
                pass
    if not points:
        return None
    total = App.Vector(0, 0, 0)
    for p in points:
        total = total + p
    return total * (1.0 / len(points))


def _spacing(doc):
    _centre, diag = _model_centre(doc)
    size = STATE["size"] or diag / 20.0
    return max(size * 1.4, diag / 14.0)


def glyphs_for(
    doc, category, kind, opts, refs, color=None, transparency=0.0, lost=False, roles=None
):
    """An SoSeparator with the glyphs of one constraint / load, and how many were drawn.
    roles: what each pick is for (simulation_extras: a bolt's head and nut)."""
    from . import simulation
    from . import simulation_core as core

    coin = _coin()
    sep = coin.SoSeparator()
    opts = core.options(category, kind, opts) if kind else dict(opts or {})
    spacing = _spacing(doc)
    count = 0
    if category == "mesh":
        # a local mesh control: green dots on its faces and edges, closer where it is finer
        sep.addChild(_material(LOST if lost else (color or MESH), transparency))
        for p, _n, _k in _anchors(refs, spacing * 0.5, most=6):
            sep.addChild(_place(p, App.Vector(0, 0, -1), _model("dot")))
            count += 1
        return sep, count
    if category == "preserve":
        from . import shape_study_view, simulation

        elements = [bodies.global_shape(o, copy=False).getElement(s) for o, s in simulation._picks(refs)]
        sep.addChild(shape_study_view.region_nodes(None, opts, elements))
        return sep, 1
    if kind == "injection_location":
        from . import simulation_molding

        look = LOST if lost else (color or MELT)
        for obj, sub in [] if lost else simulation._picks(refs):
            count += _melt_in(sep, simulation_molding.place_on(obj, sub, opts["at"]), obj, look)
        return sep, count
    if core.kind_info(category, kind).get("family") == "thermal":
        return _thermal(sep, kind, opts, refs, spacing, LOST if lost else color, transparency)
    if core.kind_info(category, kind).get("family") == "cooling":
        from . import cooling_view

        return cooling_view.glyphs(sep, doc, kind, opts, refs, LOST if lost else color, transparency)
    if core.kind_info(category, kind).get("family"):
        look = LOST if lost else (color or (JOIN if category == "constraint" else PUSH))
        sep.addChild(_material(look, transparency))
        return sep, _extra(sep, doc, kind, opts, refs, roles, look)
    if category == "constraint":
        base = HOLD
        if kind == "fixed" and not all(opts.get(a) for a in ("x", "y", "z")):
            base = HOLD_PART
        sep.addChild(_material(LOST if lost else (color or base), transparency))
        if kind == "pin":
            found = _round_axis(refs)
            if found is not None:
                centre, axis, radius = found
                for p, n, _k in _anchors(refs, spacing):
                    if n is None:
                        continue
                    sep.addChild(
                        _place(p, n * -1.0 if _inward(p, n, centre, axis) else n, _model("pin"))
                    )
                    count += 1
                count += _pin_rod(sep, centre, axis, refs)
        elif kind == "remote":
            at = App.Vector(*opts["point"])
            sep.addChild(_place(at, App.Vector(0, 0, -1), _model("ground")))
            count += 1
            for p, _n, _k in _anchors(refs, spacing, most=3):
                sep.addChild(_place(p, App.Vector(0, 0, -1), _model("dot")))
                sep.addChild(_polyline([tuple(at), tuple(p)], color or base, 1.5))
                count += 1
        else:
            model = {"fixed": "ground", "frictionless": "roller"}.get(kind, "ground")
            for p, n, _k in _anchors(refs, spacing):
                if kind == "displacement":
                    for axis_name, axis in (("x", (1, 0, 0)), ("y", (0, 1, 0)), ("z", (0, 0, 1))):
                        value = opts.get(axis_name)
                        if value is None:
                            continue
                        d = App.Vector(*axis) * (1.0 if float(value) >= 0 else -1.0)
                        sep.addChild(_place(p, d, _model("short_arrow")))
                        count += 1
                    continue
                d = n * -1.0 if n is not None else App.Vector(0, 0, -1)
                sep.addChild(_place(p, d, _model(model)))
                count += 1
        return sep, count
    # loads
    base = PRESS if kind == "pressure" else PUSH
    sep.addChild(_material(LOST if lost else (color or base), transparency))
    if kind == "pressure":
        pull = bool(opts.get("flip")) != (float(opts.get("magnitude") or 0) < 0)
        for p, n, _k in _anchors(refs, spacing * 0.7, most=5):
            if n is None:
                continue
            sep.addChild(_push(p, n, n if pull else n * -1.0, "short_arrow", 0.55))
            count += 1
        return sep, count
    if kind == "hydrostatic":
        # (longer the deeper it is, none above the surface)
        down = _load_direction(opts)
        top = App.Vector(*(opts.get("point") or [0, 0, 0]))
        found = [(p, n, (p - top).dot(down)) for p, n, _k in _anchors(refs, spacing * 0.7, most=5)]
        deepest = max([d for _p, n, d in found if n is not None] + [0.0])
        for p, n, depth in found:
            if n is None or depth <= 0:
                continue
            sep.addChild(_push(p, n, n * -1.0, "short_arrow", 0.25 + 0.45 * depth / deepest))
            count += 1
        return sep, count
    if kind in ("moment", "remote_moment"):
        centre = _centroid(refs)
        if centre is not None:
            axis = App.Vector(*(opts.get("vector") or [0, 0, 1]))
            if opts.get("direction") == "normal":
                normal = _first_normal(refs)
                if normal is not None:
                    axis = normal
            if opts.get("flip"):
                axis = axis * -1.0
            if float(opts.get("magnitude") or 0) < 0:
                axis = axis * -1.0
            count += _moment(sep, centre, axis)
        return sep, count
    if kind == "remote_force":
        point = App.Vector(*(opts.get("point") or [0, 0, 0]))
        d = _load_direction(opts)
        sep.addChild(_place(point, d, _model("arrow")))
        centre = _centroid(refs)
        if centre is not None:
            sep.addChild(_polyline([tuple(point), tuple(centre)], color or base, 1.5))
        return sep, 1
    # force, bearing and anything else that pushes along a direction
    d = None if opts.get("direction") == "normal" else _load_direction(opts)
    pull = bool(opts.get("flip")) != (float(opts.get("magnitude") or 0) < 0)
    if d is not None and float(opts.get("limit") or 0) > 0:  # (Limit Target: its circle)
        return _limited(sep, refs, opts, d, color or base), 1
    for p, n, _k in _anchors(refs, spacing):
        if d is None:
            if n is None:
                continue
            sep.addChild(_push(p, n, n if pull else n * -1.0, "arrow", 1.0))
        else:
            if kind == "bearing" and n is not None and n.dot(d) > -0.2:
                continue  # a bearing load only pushes on the side it presses on
            sep.addChild(_push(p, n, d, "arrow", 1.0))
        count += 1
    return sep, count


def _thermal(sep, kind, opts, refs, spacing, color, transparency):
    """A thermal load: balls where a temperature is kept, arrows in where heat goes in, arrows
    out where air or radiation takes it, dots all over a body that makes heat."""
    from . import simulation

    look, model, inwards, count = HEAT, "short_arrow", True, 0
    if kind == "applied_temperature":
        model = "ball"
        look = COOL if opts["temperature"] < ROOM else HEAT
    elif kind == "internal_heat":
        model = "dot"
    elif kind == "heat_source":
        inwards = opts["flux" if opts["spread"] == "area" else "magnitude"] >= 0
    else:
        look, inwards = COOL if kind == "convection" else GLOW, False
    sep.addChild(_material(color or look, transparency))
    spots = _anchors(refs, spacing)
    for obj, sub in simulation._picks(refs):
        if not sub:  # (a whole body: the middle of its faces)
            for face in bodies.global_shape(obj, copy=False).Faces[:60]:
                spots += [(p, n, "face") for p, n in _face_samples(face, spacing, 1)]
    for p, n, _k in spots:
        if model == "short_arrow" and n is not None:
            sep.addChild(_push(p, n, n * (-1.0 if inwards else 1.0), model, 0.55))
        else:
            sep.addChild(_place(p, App.Vector(0, 0, -1), _model(model)))
        count += 1
    return sep, count


def _melt_in(sep, point, body, color):
    """An Injection Location: a ball where the melt comes in, and an arrow into the part."""
    shape = bodies.global_shape(body, copy=False)
    try:
        face = shape.getElement("Face%d" % _nearest_face(shape, point))
        normal = face.normalAt(*face.Surface.parameter(point))
    except Exception:
        normal = App.Vector(0, 0, 1)
    sep.addChild(_material(color))
    sep.addChild(_place(point, normal * -1.0, _model("ball")))
    sep.addChild(_place(point, normal * -1.0, _model("arrow")))
    return 1


def _nearest_face(shape, point):
    spot = Part.Vertex(point)
    return min(range(1, len(shape.Faces) + 1), key=lambda k: shape.Faces[k - 1].distToShape(spot)[0])


def _limited(sep, refs, opts, d, color):
    """A Force with a Limit Target: its circle on the face and one arrow at its middle."""
    middle, normal = App.Vector(*opts["point"]), _first_normal(refs) or App.Vector(0, 0, 1)
    ring = score.arc_points(tuple(middle), tuple(normal), float(opts["limit"]), 360.0, 48)
    sep.addChild(_polyline([tuple(p) for p in ring], color, 2.0))
    sep.addChild(_push(middle, normal, d, "arrow", 1.0))
    return sep


def _extra(sep, doc, kind, opts, refs, roles, color):
    """The glyphs of a global load (an arrow at the model; the axis it turns about), a point
    mass (a ball, with a line to its faces), a rigid connector (a ball at the anchor, lines to
    what it joins) or a bolt (its size)."""
    from . import simulation, simulation_extras

    picks = simulation._picks(refs)
    roles = list(roles or [])
    roles = roles if len(roles) == len(picks) else ["to"] * len(picks)
    of = lambda role: [p for p, r in zip(picks, roles) if r == role]  # noqa: E731
    size = STATE["size"] or 5.0
    if kind == "linear_global":
        _point, d = simulation_extras.reference_of(opts, picks)
        return _gravity(sep, doc, d, color)
    if kind == "angular_global":
        point, d = simulation_extras.reference_of(opts, picks)
        point, d = App.Vector(*point), App.Vector(*d)
        # the axis through the model, the turn's arrow just outside it
        centre, diag = _model_centre(doc)
        half = _CENTRE.get("half") or (diag / 2.0,) * 3
        reach = abs(d.x) * half[0] + abs(d.y) * half[1] + abs(d.z) * half[2] + size * 0.4
        middle = point + d * (centre - point).dot(d)
        ends = (middle - d * reach, middle + d * reach)
        sep.addChild(_polyline([tuple(p) for p in ends], color, 1.5))
        return _moment(sep, ends[1], d)
    if kind in ("point_mass", "point_mass_auto"):
        if kind == "point_mass":
            at = App.Vector(*opts["point"])
        else:
            at = _centroid(of("body"))
        if at is None:
            return 0
        sep.addChild(_place(at, App.Vector(0, 0, -1), _model("ball")))
        for p, _n, _k in _anchors(of("to"), 1e9, most=1):
            sep.addChild(_polyline([tuple(at), tuple(p)], color, 1.5))
        return 1
    if kind == "rigid_connector":
        at = None
        if of("anchor"):
            element = simulation_extras.pick_element(*of("anchor")[0])
            at = element.Point if element.ShapeType == "Vertex" else simulation_extras.anchor_place(
                element
            )
            sep.addChild(_place(at, App.Vector(0, 0, -1), _model("ball")))
        count = int(at is not None)
        for p, _n, _k in _anchors(of("to"), _spacing(doc), most=3):
            sep.addChild(_place(p, App.Vector(0, 0, -1), _model("dot")))
            if at is not None:
                sep.addChild(_polyline([tuple(at), tuple(p)], color, 1.5))
            count += 1
        return count
    if kind in ("prescribed_translation", "linear_velocity"):
        return _movement(sep, doc, kind, opts, picks)
    if kind in ("prescribed_rotation", "angular_velocity"):
        return _turn(sep, kind, opts, picks, color, size)
    if kind == "bolt_connector" and of("head") and of("nut"):
        frame = simulation_extras.frame_of(opts, of("head"), of("nut"))
        coin = _coin()
        d, length = frame["diameter"], frame["length"]
        head = frame["head_diameter"] / 2.0
        model = coin.SoSeparator()
        model.addChild(_cylinder(0.0, length, d / 2.0))
        model.addChild(_cylinder(length, length + 0.65 * d, head))
        if opts.get("subtype") != "threaded":
            model.addChild(_cylinder(-0.8 * d, 0.0, head))
        end, axis = App.Vector(*frame["nut"]), App.Vector(*frame["axis"])
        sep.addChild(_place(end, axis, model, scaled=False))
        return 1
    return 0


def _outside(pick, way):
    """Where the line from a body's middle along `way` (length 1) leaves its box."""
    from . import bodies

    centre = _centroid([pick])
    if centre is None:
        return None
    box = bodies.global_shape(pick[0], copy=False).BoundBox
    half = (box.XLength / 2.0, box.YLength / 2.0, box.ZLength / 2.0)
    reach = min([h / abs(c) for h, c in zip(half, way) if abs(c) > 1e-9] or [0.0])
    return centre + way * reach


def _movement(sep, doc, kind, opts, picks):
    """Arrows the way a Prescribed Translation or a starting speed goes; where it only holds (0), the
    ground of a Fixed. A whole body has one long arrow, behind it."""
    if kind == "linear_velocity":
        way = App.Vector(*opts["vector"])
    else:
        way = App.Vector(*[float(opts.get(a) or 0.0) for a in "xyz"])
    moves = way.Length > 0
    way = way.normalize() if moves else App.Vector(0, 0, -1)
    count = 0
    for pick in (p for p in picks if not p[1]):
        at = _outside(pick, way * -1.0)
        if at is not None:
            sep.addChild(_place(at, way, _model("big_arrow" if moves else "ground")))
            count += 1
    for at, normal, _k in _anchors([p for p in picks if p[1]], _spacing(doc)):
        if moves:
            sep.addChild(_push(at, normal, way, "arrow", 1.0))
        else:
            sep.addChild(_place(at, normal * -1.0 if normal else way, _model("ground")))
        count += 1
    return count


def _turn(sep, kind, opts, picks, color, size):
    """The axis a body turns about, and the way it turns, at both its ends (the body hides one)."""
    axis = App.Vector(*opts["axis"])
    whole = [p for p in picks if not p[1]]
    if axis.Length == 0 or not whole:
        return 0
    axis.normalize()
    out, back = _outside(whole[0], axis), _outside(whole[0], axis * -1.0)
    if out is None:
        return 0
    if opts.get("point"):  # (beside the body: as long as the body is along it)
        point, half = App.Vector(*opts["point"]), (out - back).Length / 2.0
        middle = (out + back) * 0.5
        point = point + axis * (middle - point).dot(axis)
        out, back = point + axis * half, point - axis * half
    turns = opts["angle"] if kind == "prescribed_rotation" and opts["by"] == "angle" else opts["velocity"]
    ends = (back - axis * size * 0.4, out + axis * size * 0.4)
    sep.addChild(_polyline([tuple(p) for p in ends], color, 1.5))
    way = axis if float(turns or 0) >= 0 else axis * -1.0
    radius = min(1.25 * _girth(whole[0], axis), 3.0 * size)
    return sum(_moment(sep, end, way, radius) for end in ends)


def _girth(pick, axis):
    """How far a body reaches sideways from an axis through its middle (its box's half size)."""
    from . import bodies

    box = bodies.global_shape(pick[0], copy=False).BoundBox
    sides = zip((box.XLength, box.YLength, box.ZLength), axis)
    return max(0.5 * long * (1.0 - min(1.0, c * c)) ** 0.5 for long, c in sides)


def _inward(point, normal, centre, axis):
    """True when the face normal at `point` points away from the axis (an outer cylinder)."""
    radial = point - centre
    radial = radial - axis * radial.dot(axis)
    return radial.dot(normal) > 0


def _pin_rod(sep, centre, axis, refs):
    """A rod along the pin's axis through the picked hole."""
    from . import simulation

    length = 0.0
    shapes = {}
    for obj, sub in simulation._picks(refs):
        face = _element(obj, sub, shapes)
        if face is None:
            continue
        try:
            for v in face.Vertexes:
                length = max(length, abs((v.Point - centre).dot(axis)) * 2.0)
        except Exception:
            pass
    length = max(length, 1.0)
    a = centre - axis * (length * 0.6)
    b = centre + axis * (length * 0.6)
    sep.addChild(_polyline([tuple(a), tuple(b)], HOLD, 4.0))
    return 1


def _push(point, normal, direction, model, length):
    """An arrow along `direction` touching the face at `point`: its tip on the face when it
    pushes in, its tail on the face when it pulls out."""
    d = App.Vector(direction)
    if d.Length < 1e-12:
        d = App.Vector(0, 0, -1)
    d.normalize()
    if normal is not None and d.dot(normal) > 1e-9 and STATE["size"]:
        point = point + d * (STATE["size"] * length)  # pulling: the tail on the face
    return _place(point, d, _model(model))


def _load_direction(opts):
    from . import simulation_core as core

    try:
        d = App.Vector(*core.unit_vector(opts.get("vector") or [0, 0, -1]))
    except Exception:
        d = App.Vector(0, 0, -1)
    if opts.get("flip"):
        d = d * -1.0
    if float(opts.get("magnitude") or 0) < 0:
        d = d * -1.0
    return d


def _first_normal(refs):
    for p, n, _k in _anchors(refs, 1e9, most=1):
        if n is not None:
            return n
    return None


def _moment(sep, centre, axis, radius=0.0):
    """A turning arrow about an axis; radius: at least this wide (round a body)."""
    size = STATE["size"] or 5.0
    pts = score.arc_points(tuple(centre), tuple(axis), max(size * 0.8, radius), 270.0, 24)
    sep.addChild(_polyline(pts, PUSH, 3.0))
    end = App.Vector(*pts[-1])
    tangent = App.Vector(*(score.arc_tangent(tuple(axis), pts[-1], tuple(centre)) or (1, 0, 0)))
    sep.addChild(_place(end + tangent * (size * 0.18), tangent, _model("short_arrow")))
    sep.addChild(
        _place(
            centre + App.Vector(axis).normalize() * (size * 0.7),
            App.Vector(axis),
            _model("short_arrow"),
        )
    )
    return 1


def _gravity(sep, doc, direction, color=None):
    centre, diag = _model_centre(doc)
    d = App.Vector(*direction)
    if d.Length < 1e-12:
        return 0
    d.normalize()
    size = STATE["size"] or diag / 10.0
    # standing on the model's box, on the side the weight comes from, pointing at it
    half = _CENTRE.get("half") or (diag / 2.0,) * 3
    reach = abs(d.x) * half[0] + abs(d.y) * half[1] + abs(d.z) * half[2]
    point = centre - d * (reach + size * 0.15)
    sep.addChild(_material(color or WEIGHT))
    sep.addChild(_place(point, d, _model("big_arrow")))
    return 1


# -- drawing the study ---------------------------------------------------------------------------
def _study_key(doc, study):
    from . import shape_id, simulation

    if study is None:
        return (doc.Name if doc else None,)
    parts = [doc.Name, study.Name, getattr(study, simulation.STUDY_PROP, "")]
    try:  # the bodies' shapes: an undo of a design step moves the glyphs too
        parts.append(tuple((b.Name, shape_id.of(b.Shape)) for b in simulation.study_bodies(study)))
    except Exception:
        pass
    parts.append(simulation.active_case(study))
    for item in simulation.items(study, case="active") + simulation.items(study, "simplify"):
        refs = [(o.Name, s) for o, s in simulation._picks(item.References)]
        parts.append(
            (item.Name, getattr(item, simulation.ITEM_PROP, ""), tuple(refs), item.Suppressed)
        )
    return tuple(parts)


def refresh(doc, study, force=False):
    """Draw the glyphs of `study` (the active study of the design `doc`): every constraint and
    load that is not suppressed, and gravity when it is on."""
    try:
        if doc is None:
            clear()
            return
        root = _ensure_root(doc)
        if root is None:
            return
        _set_size(doc)
        key = (_study_key(doc, study), STATE["size"])
        if not force and key == STATE["key"]:
            return
        STATE["key"] = key
        content = _content()
        content.removeAllChildren()
        STATE["counts"] = {}
        if study is None:
            return
        from . import simulation, simulation_extras, simulation_print, simulation_simplify

        lost = {i.Name for i in simulation.lost_items(study)}
        for item in simulation.items(study, case="active"):
            if item.Suppressed:
                continue
            data = simulation.item_data(item)
            try:
                sep, count = glyphs_for(
                    doc,
                    data["category"],
                    data["kind"],
                    data["options"] if item.Name in lost else simulation.current_options(item),
                    item.References,
                    lost=item.Name in lost,
                    roles=simulation_extras.roles_of(item),
                )
            except Exception as exc:
                warn("glyphs of %s: %s" % (item.Label, exc))
                continue
            sep.setName("SimGlyph_" + item.Name)
            content.addChild(sep)
            STATE["counts"][item.Name] = count
        away = simulation_simplify.plan(study)
        if away:
            content.addChild(_removed(away))
            STATE["counts"]["simplify"] = sum(len(names) for _b, names, _g in away.values())
        rows = simulation_simplify.replacements(study)
        if rows:
            content.addChild(_primitives(doc, rows))
            STATE["counts"]["primitives"] = len(rows)
        prints = simulation_print.printed_bodies(study)
        if prints:
            from . import simulation_print_ui

            sep, STATE["counts"]["layers"] = simulation_print_ui.draw(prints)
            content.addChild(sep)
        gravity = simulation.settings(study)["gravity"]
        if gravity.get("on"):
            coin = _coin()
            sep = coin.SoSeparator()
            STATE["counts"]["gravity"] = _gravity(sep, doc, gravity.get("direction") or [0, 0, -1])
            content.addChild(sep)
        if STATE["dof"]:
            from . import simulation_dialogs

            STATE["counts"]["dof"] = _dof(content, simulation_dialogs.free_motions(study))
    except Exception as exc:
        warn("simulation glyphs: %s" % exc)


def set_dof(on):
    """DOF View on or off: the free movements of the study's bodies drawn with its glyphs."""
    STATE["dof"] = bool(on)
    STATE["key"] = None


def _dof(parent, motions):
    """DOF View: two arrows for each direction a piece can still slide along, a turning arrow
    about each axis it can still turn about (with the axis); drawn over the model, so a body
    does not hide its own arrows."""
    coin = _coin()
    sep = coin.SoSeparator()
    sep.setName("SimGlyph_dof")
    try:
        depth = coin.SoDepthBuffer()
        depth.test.setValue(False)
        sep.addChild(depth)
    except Exception:
        pass  # (an old Coin: drawn like the other glyphs)
    sep.addChild(_material(DOF))
    size = STATE["size"] or 5.0
    count = 0
    for _piece, centre, modes in motions:
        middle = App.Vector(*centre)
        for kind, direction, through in modes:
            d = App.Vector(*direction)
            if d.Length < 1e-12:
                continue
            d.normalize()
            if kind == "slide":
                for sign in (1.0, -1.0):
                    sep.addChild(
                        _place(middle + d * (sign * size * 2.4), d * sign, _model("dof_arrow"))
                    )
            else:
                p = App.Vector(*(through or centre))
                sep.addChild(
                    _polyline([tuple(p - d * (size * 2.6)), tuple(p + d * (size * 2.6))], DOF, 2.0)
                )
                pts = score.arc_points(tuple(p), tuple(d), size * 1.5, 270.0, 32)
                sep.addChild(_polyline(pts, DOF, 4.0))
                end = App.Vector(*pts[-1])
                tangent = App.Vector(
                    *(score.arc_tangent(tuple(d), pts[-1], tuple(p)) or (1.0, 0.0, 0.0))
                )
                sep.addChild(_place(end + tangent * (size * 0.18), tangent, _model("short_arrow")))
            count += 1
    parent.addChild(sep)
    return count


def counts():
    """{item name (or "gravity"): number of glyphs drawn} (tests)."""
    return dict(STATE["counts"])


def shown_in(doc):
    """True when glyphs are in the 3D view of `doc` now."""
    return STATE["root"] is not None and doc is not None and STATE["doc"] == doc.Name


# -- a dialog's preview --------------------------------------------------------------------------
def preview(doc, category, kind, opts, refs, roles=None):
    """The glyphs of what an open dialog would make (lighter), replacing its previous preview."""
    try:
        clear_preview()
        from . import simulation_core as core

        if doc is None or not kind:
            return 0
        if not refs and not core.kind_info(category, kind).get("family"):
            return 0
        root = _ensure_root(doc)
        if root is None:
            return 0
        _set_size(doc)
        try:
            sep, count = glyphs_for(doc, category, kind, opts, refs, transparency=0.25, roles=roles)
        except core.SimulationError:
            return 0  # (a bolt or a direction not picked yet: the dialog says so)
        coin = _coin()
        holder = coin.SoSeparator()
        holder.setName("Fission180SimPreview")
        holder.addChild(sep)
        root.addChild(holder)
        STATE["preview"] = holder
        STATE["preview_count"] = count
        return count
    except Exception as exc:
        warn("glyph preview: %s" % exc)
        return 0


def preview_locations(doc, rows):
    """The injection locations of an open dialog; rows: [((body, element name), shares)]."""
    from . import simulation_molding

    clear_preview()
    root = _ensure_root(doc) if doc is not None and rows else None
    if root is None:
        return 0
    _set_size(doc)
    holder, count = _coin().SoSeparator(), 0
    holder.setName("Fission180SimPreview")
    for (body, sub), at in rows:
        try:
            count += _melt_in(holder, simulation_molding.place_on(body, sub, at), body, MELT)
        except Exception as exc:
            warn("injection location preview: %s" % exc)
    root.addChild(holder)
    STATE["preview"], STATE["preview_count"] = holder, count
    return count


def _removed(plan):
    """The faces Simplify takes off (simulation_simplify.plan_of), red over the model."""
    from . import cut_preview

    sep = _coin().SoSeparator()
    sep.setName("SimGlyph_simplify")
    for body, names, _groups in plan.values():
        shape = bodies.global_shape(body, copy=False)
        faces = Part.makeCompound([shape.getElement(n) for n in names])
        sep.addChild(
            cut_preview._mesh_node(_coin(), faces, "SimRemoved_" + body.Name, GONE, GONE, 0.4, GONE)
        )
    return sep


def _primitives(doc, rows):
    """The primitives a study has for its bodies (Replace with Primitives), see-through."""
    from . import cut_preview, simulation_simplify

    sep = _coin().SoSeparator()
    sep.setName("SimGlyph_primitives")
    for row in rows:
        solid = simulation_simplify.primitive(doc, row)
        name = "SimPrimitive_" + row["bodies"][0]
        sep.addChild(
            cut_preview._mesh_node(_coin(), solid, name, STAND_IN, STAND_IN, 0.55, STAND_IN)
        )
    return sep


def preview_primitive(doc, row):
    """What an open Replace with Primitives dialog would put in, replacing its preview."""
    clear_preview()
    root = _ensure_root(doc) if doc is not None else None
    if root is None or row is None:
        return 0
    holder = _primitives(doc, [row])
    root.addChild(holder)
    STATE["preview"], STATE["preview_count"] = holder, 1
    return 1


def preview_removed(doc, plan):
    """What an open Simplify dialog would take off, replacing its previous preview."""
    clear_preview()
    root = _ensure_root(doc) if doc is not None else None
    count = sum(len(names) for _b, names, _g in plan.values())
    if root is None or not count:
        return 0
    holder = _removed({k: v for k, v in plan.items() if v[1]})
    root.addChild(holder)
    STATE["preview"], STATE["preview_count"] = holder, count
    return count


def preview_layers(doc, rows):
    """The layers of 3D-printed bodies an open Study Materials would make; rows: [(body, settings)]."""
    from . import simulation_print_ui

    clear_preview()
    content = _content()
    for k in reversed(range(content.getNumChildren() if content is not None else 0)):
        if content.getChild(k).getName().getString() == "SimGlyph_layers":
            content.removeChild(k)  # (what the study has now: drawn again when the dialog closes)
            STATE["key"] = None
    root = _ensure_root(doc) if doc is not None and rows else None
    if root is None:
        return 0
    _set_size(doc)
    holder, count = simulation_print_ui.draw(rows)
    root.addChild(holder)
    STATE["preview"], STATE["preview_count"] = holder, count
    return count


def clear_preview():
    holder, STATE["preview"] = STATE["preview"], None
    STATE["preview_count"] = 0
    root = STATE["root"]
    if holder is None or root is None:
        return
    try:
        root.removeChild(holder)
    except Exception:
        pass


def preview_count():
    """How many glyphs the open dialog's preview shows (tests)."""
    return STATE["preview_count"] if STATE["preview"] is not None else 0
