# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fit (F6, the navigation bar, the ViewCube's Home) frames the design, like Fusion.

FreeCAD's own "fit all" frames everything that is drawn, and that went wrong three ways
(book parity report, The Basics and the Classic Donut):

  * a design with nothing in it yet: FreeCAD zooms in on a point (4 mm across), or frames
    the origin planes off-centre. Fusion shows the same view whatever was there before: the
    origin in the middle, about the size of a hand. Here: a box of EMPTY mm round the origin.
  * a sketch being edited: the sketch's grid was framed too, so a 40 mm circle came out two
    pixels wide. Here: the sketch's own curves and points (an empty sketch: EMPTY mm round
    its origin, in its plane).
  * the layout grid (grid_ui) follows the size of the view, and the fit then framed the
    grid: each Fit doubled the view (24 m after a few). The grid is inside FreeCAD's
    SoSkipBoundingGroup now, which every fit leaves out.

after_sketch(sketch) frames the first sketches of a design when they would be out of the picture.

fit_objects(objs) frames some objects without selecting them (the browser's Find in Window
while a command waits for picks).
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import warn

ENDLESS = 1e9  # mm: a box larger than this is a shape without an end
EMPTY = 60.0  # mm each way from the origin: what an empty design or sketch shows
ORIGIN_TYPES = ("App::Origin", "App::Line", "App::Plane", "App::Point")
SLACK = 1.15  # room round what is framed
SPECK = 0.05  # a sketch smaller than this share of the view, both ways, is hardly seen


def skip_fit(coin, node):
    """`node` inside FreeCAD's SoSkipBoundingGroup: every fit leaves it out."""
    try:
        group = coin.SoType.fromName("SoSkipBoundingGroup").createInstance()
        group.addChild(node)
        return group
    except Exception:
        return node


def _view(view=None):
    if view is not None:
        return view
    try:
        view = Gui.ActiveDocument.ActiveView
    except Exception:
        return None
    return view if hasattr(view, "getCameraNode") else None


def _corners(box):
    return [
        App.Vector(x, y, z)
        for x in (box.XMin, box.XMax)
        for y in (box.YMin, box.YMax)
        for z in (box.ZMin, box.ZMax)
    ]


def _add(total, box, placement=None):
    if box is None or not box.isValid():
        return
    for corner in _corners(box):
        total.add(placement.multVec(corner) if placement is not None else corner)


def _shows(obj):
    """Whether an object is drawn: its own eye and the eye of everything it is in."""
    try:
        from . import body_visibility

        if body_visibility.is_body(obj):
            if not body_visibility.body_shown(obj):
                return False
        elif obj.ViewObject is None or not obj.ViewObject.Visibility:
            return False
        parent = obj.getParentGeoFeatureGroup()
        while parent is not None:
            if parent.TypeId == "App::Part" and (
                parent.ViewObject is None or not parent.ViewObject.Visibility
            ):
                return False
            parent = parent.getParentGeoFeatureGroup()
        return True
    except Exception:
        return False


def object_box(obj):
    """An object's box in the design's coordinates (a component: everything in it), or an
    invalid box."""
    total = App.BoundBox()
    try:
        if obj.TypeId == "App::Part":
            for inner in obj.OutListRecursive:
                if inner.TypeId in ORIGIN_TYPES or inner.TypeId == "App::Part":
                    continue
                parent = inner.getParentGeoFeatureGroup()
                if parent is not None and parent.TypeId == "PartDesign::Body":
                    continue  # a step of a body: the body's own shape has it
                _add(total, object_box(inner))
            return total
        if obj.isDerivedFrom("Mesh::Feature"):
            _add(total, obj.Mesh.BoundBox, _outer_placement(obj))
            return total
        shape = getattr(obj, "Shape", None)
        # (a construction plane's or axis's shape has no end, 1e100 mm: what is drawn of it is
        # framed; Find in Window on one only gave a warning)
        if shape is not None and not shape.isNull() and shape.BoundBox.DiagonalLength < ENDLESS:
            _add(total, shape.BoundBox, _outer_placement(obj))
            return total
        if obj.TypeId == "PartDesign::Body":
            # a body with no shape yet draws nothing of its own: its view provider's box is
            # the box of its Origin's planes once their eye is on, and Fit then framed those
            # little squares off-centre in an empty design (book parity report, The Basics)
            return total
        vp = obj.ViewObject
        if vp is not None and hasattr(vp, "getBoundingBox"):
            _add(total, vp.getBoundingBox())
    except Exception:
        pass
    return total


def _outer_placement(obj):
    """What takes an object's own Shape (which holds its Placement) to the design's
    coordinates: the placements of what it is in."""
    try:
        return obj.getGlobalPlacement().multiply(obj.Placement.inverse())
    except Exception:
        return None


def _content_boxes(doc):
    """_contents' boxes, one object at a time."""
    for _obj, box in _contents(doc):
        yield box


def _contents(doc):
    """(object, its box) of each thing the design shows (bodies, sketches, meshes, pictures...
    without the origin planes and axes), one object at a time, in the design's order."""
    if doc is None:
        return
    for obj in doc.Objects:
        try:
            if obj.TypeId in ORIGIN_TYPES or obj.TypeId == "App::Part":
                continue
            if obj.TypeId == "App::DocumentObjectGroup" or obj.isDerivedFrom("App::Origin"):
                continue
            parent = obj.getParentGeoFeatureGroup()
            if parent is not None and parent.TypeId == "PartDesign::Body":
                if not obj.TypeId.startswith("Sketcher::"):
                    continue  # a step of a body: the body's own shape has it
            if not _shows(obj):
                continue
            box = object_box(obj)
        except Exception:
            continue
        yield obj, box


def content_box(doc):
    """The box of what the design shows (bodies, sketches, meshes, pictures... without the
    origin planes and axes), invalid when it shows nothing."""
    total = App.BoundBox()
    for box in _content_boxes(doc):
        try:
            _add(total, box)
        except Exception:
            continue
    return total


def has_content(doc):
    """Whether the design shows anything: content_box(doc).isValid(), but it stops at the
    first shown object with a box instead of measuring them all (the boxes' union is valid
    exactly when one of them is)."""
    for box in _content_boxes(doc):
        try:
            if box is not None and box.isValid():
                return True
        except Exception:
            continue
    return False


def _empty_box(placement=None, flat=False):
    box = App.BoundBox()
    depth = 0.0 if flat else EMPTY
    for corner in _corners(App.BoundBox(-EMPTY, -EMPTY, -depth, EMPTY, EMPTY, depth)):
        box.add(placement.multVec(corner) if placement is not None else corner)
    return box


def sketch_box(sketch):
    """What a sketch being edited is framed on: its curves and points in the design's
    coordinates; nothing drawn yet: EMPTY mm round its origin, in its plane."""
    try:
        placement = sketch.getGlobalPlacement()
    except Exception:
        placement = sketch.Placement
    total = App.BoundBox()
    try:
        import Part

        for geo in sketch.Geometry:
            try:
                if isinstance(geo, Part.Point):
                    point = App.Vector(geo.X, geo.Y, geo.Z)
                    _add(total, App.BoundBox(point, point), placement)
                else:
                    _add(total, geo.toShape().BoundBox, placement)
            except Exception:
                continue
    except Exception:
        pass
    if not total.isValid() or total.DiagonalLength < 1e-6:
        return _empty_box(placement, flat=True)
    return total


def fit_box(box, view=None, slack=SLACK):
    """Frame a box (design coordinates) in the view, the camera's direction kept. True when
    done."""
    view = _view(view)
    if view is None or box is None or not box.isValid():
        return False
    try:
        from pivy import coin

        cam = view.getCameraNode()
        pad = max(box.DiagonalLength * 1e-3, 1e-3)  # (a flat or a point-like box)
        sb = coin.SbBox3f(
            box.XMin - pad,
            box.YMin - pad,
            box.ZMin - pad,
            box.XMax + pad,
            box.YMax + pad,
            box.ZMax + pad,
        )
        width, height = view.getSize()
        aspect = float(width) / float(height) if height else 1.0
        cam.viewBoundingBox(sb, aspect, slack)
        try:
            view.redraw()
        except Exception:
            pass
        return True
    except Exception as exc:
        warn("fit: %s" % exc)
        return False


def fit_objects(objs, view=None):
    """Frame some objects (Find in Window) without touching the selection. False when none
    of them has anything to show."""
    total = App.BoundBox()
    for obj in objs:
        _add(total, object_box(obj))
    if not total.isValid():
        return False
    show_in_vr(total)
    return fit_box(total, view)


# QUEST HOOK (fission180/quest_shell.py sets it; None on a PC): function(BoundBox) that puts this part
# of the design in front of the person in the headset. The 3D view's camera, all that Fit moves, is
# one nobody sees there: Fit did nothing.
IN_VR = None


def show_in_vr(box):
    """A Fit someone asked for, in the headset too (IN_VR). Never raises."""
    if IN_VR is None or box is None or not box.isValid():
        return
    try:
        IN_VR(box)
    except Exception as exc:
        warn("Fit in VR: %s" % exc)


def shown_box():
    """What Fit frames now: the sketch being edited, else the design, else the origin."""
    sketch = editing_sketch()
    if sketch is not None:
        return sketch_box(sketch)
    doc = App.ActiveDocument
    box = content_box(doc) if has_content(doc) else None
    return box if box is not None and box.isValid() else _empty_box()


def editing_sketch():
    try:
        gdoc = Gui.ActiveDocument
        edit = gdoc.getInEdit() if gdoc is not None else None
        obj = edit.Object if edit is not None else None
        return obj if obj is not None and obj.TypeId == "Sketcher::SketchObject" else None
    except Exception:
        return None


def _fit_form():
    """An open form alone in the design: no object of the design has its shape yet, so F6 showed the
    place round the origin and a form beside it was gone. (Beside other bodies everything is framed,
    the form drawn there too.)"""
    try:
        from . import form_ui

        session = form_ui.current()
        if session is None or not session.cage.faces or has_content(App.ActiveDocument):
            return False
        session.fit()
        return True
    except Exception as exc:
        warn("fit of the open form: %s" % exc)
        return False


def fit(view=None):
    """Fit: the sketch being edited, else the design, else (nothing to show) the origin."""
    view = _view(view)
    if view is None:
        return False
    sketch = editing_sketch()
    if sketch is not None:
        return fit_box(sketch_box(sketch), view)
    if _fit_form():
        return True
    doc = App.ActiveDocument
    if has_content(doc):
        view.fitAll()  # FreeCAD's own: what is drawn (the layout grid is left out)
        return True
    return fit_box(_empty_box(), view, slack=1.0)


def _seen(box, view):
    """Whether a box is wholly in the view's picture and not a speck there."""
    width, height = view.getSize()
    spots = [view.getPointOnViewport(corner) for corner in _corners(box)]
    across = [x / float(max(width, 1)) for x, _y in spots]
    up = [y / float(max(height, 1)) for _x, y in spots]
    if min(across) < 0.0 or max(across) > 1.0 or min(up) < 0.0 or max(up) > 1.0:
        return False
    return max(max(across) - min(across), max(up) - min(up)) >= SPECK


def bring_into_view(objs, view=None):
    """Something came into the design without a click in the view (a paste from another design):
    when it stands outside the picture, the whole design is framed, the camera's direction
    kept. Never raises."""
    try:
        view = _view(view)
        total = App.BoundBox()
        for obj in objs:
            _add(total, object_box(obj))
        if view is None or not total.isValid() or _seen(total, view):
            return False
        return fit(view)
    except Exception as exc:
        warn("fit: %s" % exc)
        return False


def after_sketch(sketch, view=None):
    """The sketch was closed. FreeCAD puts the camera back where it was before the sketch: in a
    design that shows nothing else yet that is a look at nothing, far too close to an area drawn
    large (or too far from a small one). What was drawn is framed then, the camera's direction
    kept; with a body in the design the camera is the person's own. Never raises."""
    try:
        view = _view(view)
        if view is None or sketch is None or not sketch.Geometry:
            return False
        for obj, box in _contents(sketch.Document):
            if not obj.TypeId.startswith("Sketcher::") and box is not None and box.isValid():
                return False
        box = sketch_box(sketch)
        if _seen(box, view):
            return False
        return fit_box(box, view)
    except Exception as exc:
        warn("the view after a sketch: %s" % exc)
        return False


def show_new_design(doc=None, view=None):
    """A new design as Fusion opens one: the Home view (isometric: top, front and right
    seen), the origin in the middle. FreeCAD opens a document made by a script looking
    straight down (TOP) at nothing (book parity report, The Basics)."""
    try:
        if view is None:
            gdoc = Gui.getDocument(doc.Name) if doc is not None else Gui.ActiveDocument
            view = gdoc.ActiveView if gdoc is not None else None
        view = _view(view)
        if view is None:
            return False
        from . import viewcube_ui

        home = viewcube_ui.home_of(doc if doc is not None else App.ActiveDocument)
        viewcube_ui.set_orientation_now(view, home["rotation"])  # (no turn to watch)
        return fit(view)
    except Exception as exc:
        warn("new design view: %s" % exc)
        return False
