# SPDX-License-Identifier: LGPL-2.1-or-later
"""Bodies: small helpers every multi-body tool shares (no Qt, so the golden-model builder and
headless tests use them too).

A Fusion body is a PartDesign Body here. A design may hold any number of them; the "active"
body (bold in the browser) is where new sketches and features go.

    list_bodies(doc)            every body, in the order they were made
    new_body(doc, label)        a new, empty body ("Body3" unless a label is given)
    active_body(doc)            the active body (GUI), or None
    set_active_body(body)       make a body the active one
    find_body(doc)              the active body, else the first one (never creates one)
    is_empty(body)              no step that makes a shape yet (not listed in the browser)
    body_of(obj)                the body an object belongs to (a body is its own)
    global_shape(feature)       a feature's solid in design coordinates (a copy)
    to_local(shape, body)       design coordinates -> the body's own coordinates
    mass(body), density(body)   from the body's Physical Material (kg, kg/mm^3)

Tools that "use up" bodies (Combine without Keep Tools) hide them while that step is part of
the design, and show them again when the step is deleted, undone, suppressed or rolled back
(sync_consumed, run after every recompute/undo by bodies_gui.Watch). Fusion takes such a body
out of the design: it is not listed (unlisted, present_bodies, solid_bodies), and nothing shows
it again while it is used up (keep_hidden).
"""

import json

import FreeCAD as App
from . import change_log, log, merge_faces

BODY = "PartDesign::Body"
TOL = 1e-7


# -- finding bodies ------------------------------------------------------------------------
def alive(obj):
    """False for None and for objects an undo (or a closed document) took away."""
    if obj is None:
        return False
    try:
        if hasattr(obj, "isAttachedToDocument"):
            return bool(obj.isAttachedToDocument())
        return bool(obj.Name)
    except Exception:
        return False


def is_body(obj):
    try:
        return obj is not None and obj.TypeId == BODY
    except Exception:
        return False


def list_bodies(doc):
    """Every PartDesign body of the design, in the order they were made."""
    if doc is None:
        return []
    try:  # (FreeCAD's type filter: a robot of 300 parts has 6000 objects)
        found = [o for o in doc.findObjects(BODY) if o.TypeId == BODY]
    except Exception:
        found = [o for o in doc.Objects if o.TypeId == BODY]
    return sorted(found, key=lambda o: o.ID)


def body_of(obj):
    """The body `obj` belongs to (a body is its own body), or None."""
    if obj is None:
        return None
    if is_body(obj):
        return obj
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        return None
    while parent is not None and not is_body(parent):
        try:
            parent = parent.getParentGeoFeatureGroup()
        except Exception:
            return None
    return parent


# -- a body's name, with its component -------------------------------------------------------------
# Bodies are numbered per component, like Fusion's: the design's first body and every
# component's first body are all "Body1". Wherever a body is shown or asked for by name
# outside the browser (a dialog's list, a message, the AI tools' body argument, a script) it
# is "Body1 (Bracket)": the label with its component's. A body at the top of the design is
# plain "Body1".
def clear_name(body):
    """ "Body1 (Bracket)" for a body in a component, its plain label at the top level."""
    try:
        from . import components

        part = components.container_of(body)
        if part is not None:
            return "%s (%s)" % (body.Label, part.Label)
    except Exception:
        pass
    try:
        return body.Label
    except Exception:
        return ""


def named(doc, text, editing=None):
    """([the bodies `text` names], why not exactly one or ""): `text` is a body's object
    name ("Body003"), its name with its component ("Body1 (Bracket)") or its plain label
    ("Body1"). A plain label names the body at the top level of the design when there is
    one of that name there (that is its full name); when only bodies inside components
    have it and there are several, it is ambiguous and the answer says what to write.

    A body a step used up (a Combine's tool, Keep Tools off) is not in the design (Fusion), so
    it is not found: the answer says which step used it up. `editing`: the step being edited
    (a Combine): the bodies it uses up itself are found (its own tools, named to change them);
    those other steps used up are not."""
    text = str(text or "").strip()
    if doc is None or not text:
        return [], "No body is named."
    users = consumers(doc)
    own = getattr(editing, "Name", None)
    gone = {name: step for name, step in users.items() if step.Name != own}
    everyone = [b for b in list_bodies(doc) if b.Name not in gone]
    obj = doc.getObject(text)
    if obj is not None and is_body(obj):
        if obj.Name in gone:
            return [], used_up_text(obj, gone[obj.Name])
        return [obj], ""
    exact = [b for b in everyone if clear_name(b) == text]
    if len(exact) == 1:
        return exact, ""
    labelled = exact or [b for b in everyone if b.Label == text]
    if len(labelled) == 1:
        return labelled, ""
    if not labelled:
        used = [doc.getObject(n) for n in gone]
        used = [b for b in used if b is not None and text in (clear_name(b), b.Label)]
        if len(used) == 1:
            return [], used_up_text(used[0], gone[used[0].Name])
        return [], "There is no body called %s. The bodies are: %s." % (
            text,
            ", ".join(clear_name(b) for b in everyone) or "none",
        )
    return labelled, "%d bodies are called %s: write it with its component, %s." % (
        len(labelled),
        text,
        " or ".join(_told_apart(labelled)),
    )


def used_up_text(body, step):
    """Why a body that a step used up cannot be named: it is not in the design any more."""
    what = getattr(step, "Label", "") or "a step"
    if kind(step) in MAKERS:
        if is_suppressed(step):
            return "%s is not in the design now: %s, which made it, is suppressed." % (
                clear_name(body),
                what,
            )
        return "%s is not in the design now: %s does not make it any more." % (clear_name(body), what)
    if kind(step) == "Combine":
        back = "edit %s (Keep Tools, or its Tool Bodies) to bring it back" % what
    else:
        back = "delete or suppress %s to bring it back" % what
    return "%s is not in the design any more: %s used it up; %s." % (clear_name(body), what, back)


def used_up_by(body):
    """The step that uses `body` up (it is not in the design), or None."""
    try:
        return consumers(body.Document).get(body.Name)
    except Exception:
        return None


def _told_apart(found):
    """Names that tell these bodies apart: with the component, and with the object name
    where even that is the same (two components of one name)."""
    names = [clear_name(b) for b in found]
    return [n if names.count(n) == 1 else "%s [%s]" % (n, b.Name) for n, b in zip(names, found)]


def shown_name(body):
    """The name to show for a body in a dialog's box or list: its plain label while no
    other body of the design has it, else with its component ("Body1 (Bracket)"; the body
    at the top of the design keeps the plain "Body1")."""
    try:
        same = [b for b in list_bodies(body.Document) if b.Label == body.Label]
        if len(same) <= 1:
            return body.Label
        return _told_apart(same)[[b.Name for b in same].index(body.Name)]
    except Exception:
        return clear_name(body)


def list_names(found):
    """shown_name of each of these bodies."""
    return [shown_name(b) for b in found]


def _next_label(doc, container=None):
    """Fusion numbers bodies per component: the bodies in the same container count."""
    from . import components

    taken = {b.Label for b in components.bodies_in(doc, container)}
    n = len(taken) + 1
    while "Body%d" % n in taken:
        n += 1
    return "Body%d" % n


def new_body(doc, label=None, like=None):
    """A new empty body. `like`: a body whose container (the component, an App::Part) the
    new one joins. The label follows Fusion's numbering (Body1, Body2... per component)
    unless one is given."""
    container = None
    if like is not None:
        try:
            container = like.getParentGeoFeatureGroup()
        except Exception:
            container = None
    label = label or _next_label(doc, container)  # before adding: the new body is not counted
    body = doc.addObject(BODY, "Body")
    if container is not None and hasattr(container, "addObject"):
        container.addObject(body)
    body.Label = label
    return body


def active_body(doc=None):
    """The active body of the 3D view (GUI only), if it belongs to `doc` (default: active)."""
    if not App.GuiUp:
        return None
    try:
        import FreeCADGui as Gui

        gdoc = Gui.ActiveDocument if doc is None else Gui.getDocument(doc.Name)
        if gdoc is None or gdoc.ActiveView is None:
            return None
        body = gdoc.ActiveView.getActiveObject("pdbody")
    except Exception:
        return None
    if body is None or (doc is not None and body.Document is not doc):
        return None
    return body


def set_active_body(body):
    """Make `body` the active body (bold in the browser): new features go there."""
    if not App.GuiUp or not alive(body):
        return False
    try:
        import FreeCADGui as Gui

        gdoc = Gui.getDocument(body.Document.Name)
        gdoc.ActiveView.setActiveObject("pdbody", body)
        return True
    except Exception:
        return False


def find_body(doc=None):
    """The active body; else the first body of the design with a step in it (a rebuilt part
    opened again has the empty body the design began with before it, and "there is no solid"
    was said of the part), else the first. Never creates one."""
    doc = doc if doc is not None else App.ActiveDocument
    body = active_body(doc)
    if body is not None:
        return body
    found = list_bodies(doc)
    return next((b for b in found if not is_empty(b)), found[0] if found else None)


def ensure_body(doc):
    """The active (or first) body, or a new one if the design has none."""
    body = find_body(doc)
    if body is None:
        body = new_body(doc)
        set_active_body(body)
    return body


def has_solid(body):
    try:
        return alive(body) and not body.Shape.isNull() and bool(body.Shape.Solids)
    except Exception:
        return False


def has_result(body, before=None):
    """True when `body` holds a solid or a surface where a new step goes (before: just before
    that step). A New Body never goes into such a body: a surface body has no solid, and was
    taken for an empty one (a box, an extrusion or a loft made as a new body while a surface
    body was the one worked in became its next step, and the surface was gone)."""
    try:
        tip = before.BaseFeature if before is not None else body.Tip
        if tip is None or not tip.isDerivedFrom("PartDesign::Feature") or tip.Shape.isNull():
            return False
        return bool(tip.Shape.Solids or tip.Shape.Faces)
    except Exception:
        return False


def is_empty(body):
    """True for a body with no step that makes a shape yet: only its origin, sketches and
    construction (the body Create Sketch makes for a new design's first sketch). Fusion has
    no body until the first solid feature, so the browser leaves such a body out. A body
    with steps counts as made even when its shape is empty right now (the history marker
    before them, a step in error, a surface)."""
    try:
        if not is_body(body) or getattr(body, "BaseFeature", None) is not None:
            return False
        for obj in body.Group:
            if obj.isDerivedFrom("PartDesign::Feature"):  # (also FeatureBase, FeaturePython)
                return False
        return body.Shape.isNull()
    except Exception:
        return False


def is_bare(body):
    """True for a body with nothing in it (is_empty, and not even a sketch): the one that holds
    the design's Origin (components.keep_root_origin), a new design's first body before its
    first sketch. It is no part of the design: no parts list or copy of the design takes it."""
    try:
        return is_empty(body) and not list(body.Group)
    except Exception:
        return False


def solid_bodies(doc, visible_only=False):
    """Bodies that hold a solid (optionally only those shown); not the ones a step uses up
    (present_bodies): a drawing, a parts list, a study or the AI's view of the design has no
    Combine's used-up tool body, as in Fusion."""
    found = []
    for body in present_bodies(doc):
        if not has_solid(body):
            continue
        if visible_only and not is_shown(body):
            continue
        found.append(body)
    return found


def is_shown(obj):
    """True when `obj` is on the screen. A body counts by its solid, as its eye in the
    browser does (body_visibility.body_shown): a hidden body is kept on, its solid off,
    while one of its sketches shows (3.3.8), and was then taken for a shown body by every
    tool asking here (wave 7, fix-9: Extrude proposed Cut, listed the hidden Body1 under
    Bodies to Cut and drew it being cut, red)."""
    try:
        if is_body(obj) and App.GuiUp:
            # (with the GUI only: without it nothing is on a screen, and a step's own
            # Visibility is whatever PartDesign left it, so the solid's eye means nothing;
            # golden tl_insert_before_fillet: a boss added with the marker rolled back went
            # into a new body because the rolled-back Tip's Visibility was off)
            from . import body_visibility

            return body_visibility.body_shown(obj)
        if App.GuiUp and obj.ViewObject is not None:
            return bool(obj.ViewObject.Visibility)
        return bool(obj.Visibility)
    except Exception:
        return True


def hidden_by_component(obj, within=None):
    """True when a component around `obj` has its eye off: Fusion draws nothing that is in a
    hidden component, and its export and 3D Print take the visible bodies only. A body in such
    a component keeps its own eye on, so is_shown(body) alone took it for a shown one: an STL,
    3MF, OBJ, USDZ or IGES of the design held it, and 3D Print ticked it, while STEP left it
    out (insert / export hunt, 2026-12-18). `within`: look only inside this component (the
    export of a component takes what is shown inside it)."""
    try:
        parent = obj.getParentGeoFeatureGroup()
        while parent is not None and parent is not within:
            if not is_shown(parent):
                return True
            parent = parent.getParentGeoFeatureGroup()
    except Exception:
        return False
    return False


def on_screen(obj, within=None):
    """is_shown(obj), and no component around it is hidden (hidden_by_component)."""
    return is_shown(obj) and not hidden_by_component(obj, within)


def solid_hidden(body):
    """True for a body that holds a solid the person does not see (hidden with its eye, or
    with its component's): Fusion leaves such a body alone. It is not proposed by a tool's
    automatic operation (Cut, Join), not listed in a dialog's bodies to change, not drawn
    by a preview, and new work made on an origin plane does not go into it."""
    try:
        if not is_body(body) or not has_solid(body):
            return False
        if not is_shown(body):
            return True
        if not App.GuiUp:
            return False
        parent = body.getParentGeoFeatureGroup()
        while parent is not None:  # a hidden component hides what is in it
            vobj = parent.ViewObject
            if vobj is not None and not vobj.Visibility:
                return True
            parent = parent.getParentGeoFeatureGroup()
    except Exception:
        return False
    return False


def set_shown(obj, shown):
    try:
        if App.GuiUp and obj.ViewObject is not None:
            if bool(obj.ViewObject.Visibility) != bool(shown):
                obj.ViewObject.Visibility = bool(shown)
        elif bool(obj.Visibility) != bool(shown):
            obj.Visibility = bool(shown)
    except Exception:
        pass


# -- shapes ----------------------------------------------------------------------------------
def baked(shape):
    """A copy of `shape` with its Placement built into the geometry. What a step that changes
    nothing gives as its own shape: FreeCAD drops the placement of a shape set while a step
    is computed, and a part that starts with a box or cylinder placed off the origin
    jumped to the origin (hunt of 2026-12-21)."""
    out = shape.copy()
    place = shape.Placement
    if not place.isIdentity():
        out.Placement = App.Placement()
        out.transformShape(place.toMatrix(), True)
    return out


AT_ORIGIN = "Fission180AtOrigin"  # hidden number of a step whose part can jump to its origin (set_shape)
RIGHT, OLDER, AWAY = 0, 1, 2  # this program's / an older one's / and its part stands somewhere else because of that
AT_ORIGIN_TEXT = (
    "Made with an earlier version, which put the part at its origin. It stays there, for what was made on it since. "
    "To put it right, delete this step and make it again."
)


def set_shape(obj, shape):
    """Give the step `obj` its shape (in its body's coordinates), where it is. While a step is computed FreeCAD puts
    the step's own Placement in the place of the one the shape carries, and a solid that a boolean hands back whole
    carries one: a Box put away from the origin that lies all in what an Intersect keeps, or a tool that lies all
    inside the part. The part jumped to its origin (2026-12-30). A Join always makes a new solid, and never did."""
    place = obj.Placement
    if _older(obj):
        _note(obj, OLDER if shape.Placement.isSame(place, 1e-9) else AWAY)
        shape = _with_place(shape, place)
    elif not (shape.Placement.isIdentity() and place.isIdentity()):
        from . import timeline_ops

        shape = timeline_ops.shape_at(shape, place)
    obj.Shape = shape


def shape_before(obj):
    """A copy of the shape before the step `obj`, where it is, no Placement on it: what the step is made from."""
    shape = obj.BaseFeature.Shape
    if not _older(obj):
        return baked(shape)
    _note(obj, OLDER if shape.Placement.isIdentity() else AWAY)
    return _with_place(shape, App.Placement())


def opened(obj, tool=None, sheet=False):
    """A step read from a file. One of an older program whose part jumped to its origin (set_shape) stays so: what was
    made on it since, a hole or a sketch, stands where the part was seen, and would be left in the air. That is told
    here, where the shapes before and after the step are both as they were saved: the step's is the whole part, or the
    whole `tool` (a function that makes it), without its place. `sheet`: the step added to the sheet before it, so more
    corners of that are where it stood without its place. (As many, on a sheet that is even about the jump: not told,
    and it goes to its right place.) Nothing is looked at where nothing carries a place."""
    try:
        import Part

        base = obj.BaseFeature
        if base is None or AT_ORIGIN in obj.PropertiesList or getattr(obj, "Suppressed", False) or not _can_jump(obj):
            return
        for whole in (lambda: base.Shape, tool):
            whole = whole() if whole is not None else None
            if whole is None or whole.isNull() or whole.Placement.isSame(obj.Placement, 1e-9):
                continue
            jumped = Part.Shape(whole)
            jumped.Placement = obj.Placement
            if sheet:
                gone = _corners_of(whole, obj.Shape) < _corners_of(jumped, obj.Shape)
            else:
                gone = _same_place(jumped, obj.Shape) and not _same_place(whole, obj.Shape)
            _note(obj, AWAY if gone else RIGHT)
            if gone:
                return
    except Exception as exc:
        log("%s: where an earlier version put its part is not known (%s)" % (obj.Label, exc))


def at_origin_words(obj):
    """What the timeline says (in yellow) of a step whose part stands where an older program put it, or "". (Only the
    step's own properties are asked: timeline_ops.problem keeps the answer until the step changes.)"""
    return AT_ORIGIN_TEXT if getattr(obj, AT_ORIGIN, RIGHT) == AWAY and _can_jump(obj) else ""


def _with_place(shape, place):
    out = shape.copy()
    out.Placement = place
    return out


def _older(obj):
    """False for each step but those opened() found. One that this program computes is noted as right, for good."""
    if not _can_jump(obj):
        return False
    if AT_ORIGIN not in obj.PropertiesList:
        _note(obj, RIGHT)
    return getattr(obj, AT_ORIGIN) != RIGHT


def _can_jump(obj):
    return str(getattr(obj, "Operation", "Intersect")).lower() in ("intersect", "cut")  # (sheet metal steps have none)


def _note(obj, number):
    if AT_ORIGIN not in obj.PropertiesList:  # (hidden, and no reason to compute the step again)
        obj.addProperty("App::PropertyInteger", AT_ORIGIN, "Fission180", "Where its part stands", 4 | 8 | 16)
    if getattr(obj, AT_ORIGIN) != number:
        setattr(obj, AT_ORIGIN, number)


def _same_place(one, other):
    """The same solid in the same place: ends, volume, middle and how it is turned. (Not the number of faces: a step
    merges those that lie in one plane.)"""
    boxes = [shape.BoundBox for shape in (one, other)]
    ends = [(b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax) for b in boxes]
    if any(abs(a - b) > 1e-5 for a, b in zip(*ends)) or len(one.Solids) != 1 or len(other.Solids) != 1:
        return False  # (nearly always, and it costs little)
    told = []
    for shape, box in zip((one, other), boxes):
        solid = shape.Solids[0]
        size = max(solid.Volume, 1e-12)
        turned = [v / (size * max(box.DiagonalLength, 1e-9)) for v in list(solid.MatrixOfInertia.A)[:11]]
        told.append([*solid.CenterOfMass, size ** (1.0 / 3.0)] + turned)
    return all(abs(a - b) < 1e-5 for a, b in zip(*told))


def _corners_of(whole, shape):
    """How many corners of `whole` are corners of `shape` too."""
    at = {tuple(round(v, 4) for v in corner.Point) for corner in shape.Vertexes}
    return sum(tuple(round(v, 4) for v in corner.Point) in at for corner in whole.Vertexes)


def global_shape(obj, copy=True):
    """The solid of a feature (or a body: its Tip) in design coordinates, as a copy.

    A body's Shape carries the body's own placement but not that of the component
    (App::Part) it sits in; a feature's carries neither (its parent is the body). Both get
    their parent's global placement, so a body in a moved component is where it shows.

    copy=False, for a caller that only reads the shape (measures, booleans): a shape that
    needs no move is handed back as FreeCAD gives it, not copied (a copy of a part of 1700
    faces took 0.2 s, for each body, on every check of what an extrusion runs into)."""
    shape = obj.Shape
    if shape.isNull():
        return shape.copy() if copy else shape
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        parent = None
    place = parent.getGlobalPlacement() if parent is not None else None
    if not copy and shape.Placement.isIdentity() and (place is None or place.isIdentity()):
        return shape
    out = baked(shape)
    if place is not None and not place.isIdentity():
        out.transformShape(place.toMatrix(), True)
    return out


def placed_shape(obj):
    """global_shape for a caller that only reads it and draws nothing with it: the same faces put
    at their place, nothing copied. (The copy of each body of a large assembly took 0.3 s,
    three times at each value typed for an Extrude; and as every copy is another shape, nothing
    worked out about a body could be kept.) The same body at the same place gives the same shape
    (isSame) again."""
    shape = obj.Shape
    if shape.isNull():
        return shape
    parent = obj.getParentGeoFeatureGroup()
    place = parent.getGlobalPlacement() if parent is not None else None
    if place is None or place.isIdentity():
        return shape
    matrix = place.toMatrix()
    key = (obj.Document.Name, obj.Name)
    kept = _PLACED.get(key)
    if kept is not None and kept[0].isSame(shape) and kept[1] == matrix.A:
        return kept[2]
    try:
        out = shape.transformed(matrix)  # (copy=False: a placement, no new faces)
        if out.isNull() or not out.isPartner(shape):
            out = global_shape(obj, copy=False)
    except Exception:
        out = global_shape(obj, copy=False)
    _PLACED[key] = (shape, matrix.A, out)
    return out


_PLACED = {}  # (document, object) -> (its shape, its parent's placement, placed_shape)


_BOXES = {}  # (document, object) -> (its shape, its parent's placement, its box)


def global_box(obj):
    """global_shape(obj).BoundBox (None without a shape), remembered while the object and its
    place stay the same: Create Sketch, Box, Text... ask for every body when they open, and
    the copy took 0.2 s for a body of 1700 faces. The box is shared: callers only read it."""
    shape = obj.Shape
    if shape.isNull():
        return None
    place = _place_of(obj)
    kept = _kept_box(obj, shape, place)
    if kept is None:
        # (of a copy, which has no triangles: the box of a round shape as it was drawn is another one)
        kept = global_shape(obj).BoundBox
        _keep_box(obj, shape, place, kept)
    return kept


def _place_of(obj):
    parent = obj.getParentGeoFeatureGroup()
    return parent.getGlobalPlacement().toMatrix().A if parent is not None else None


def _kept_box(obj, shape, place):
    kept = _BOXES.get((obj.Document.Name, obj.Name))
    return kept[2] if kept is not None and kept[0].isSame(shape) and kept[1] == place else None


def _keep_box(obj, shape, place, box):
    key = (obj.Document.Name, obj.Name)
    _BOXES.pop(key, None)
    there = App.listDocuments()
    for gone in [k for k in _BOXES if k[0] not in there]:
        _BOXES.pop(gone)  # (a closed design's shapes are let go)
    while len(_BOXES) >= BOXES_KEPT:
        _BOXES.pop(next(iter(_BOXES)))  # (the oldest)
    _BOXES[key] = (shape, place, box)


def boxes_ahead(doc):
    """global_box of every body to be seen, a face at a time while nobody waits for it (ahead.py): the first Create
    Sketch in a big design just opened waited for all of them."""
    from . import body_visibility

    for name in [o.Name for o in doc.findObjects("PartDesign::Body")]:
        yield
        body = doc.getObject(name)
        if body is None or not body_visibility.body_shown(body) or body.Shape.isNull():
            continue
        shape, place = body.Shape, _place_of(body)
        if _kept_box(body, shape, place) is not None or not _only_faces(shape):
            continue
        box, matrix = App.BoundBox(), App.Matrix(*(place or ()))
        for face in shape.Faces:
            yield
            face = baked(face)  # (as global_shape)
            if not matrix.isUnity():
                face.transformShape(matrix, True)
            box.add(face.BoundBox)
        if doc.getObject(name) is body:
            _keep_box(body, shape, place, box)  # (if it changed since, it is not what is asked for)


def _only_faces(shape):
    """Whether all of `shape` is in its faces: no loose edge or point."""
    if shape.ShapeType == "Compound":
        return all(_only_faces(one) for one in shape.SubShapes)
    return shape.ShapeType in ("CompSolid", "Solid", "Shell", "Face")


# one box and one shape (the design's own) per body. More than a big design has bodies: read one
# after the other, with 64 kept, a design of 105 bodies found none of them (0.4 s each time)
BOXES_KEPT = 4096


def to_local(shape, body):
    """A shape in design coordinates moved into `body`'s own coordinates (a copy)."""
    out = baked(shape)
    place = body.getGlobalPlacement() if body is not None else App.Placement()
    if not place.isIdentity():
        out.transformShape(place.inverse().toMatrix(), True)
    return out


def solids_of(shape):
    try:
        return list(shape.Solids)
    except Exception:
        return []


def as_result(solids, refine=True):
    """One solid, or a compound of several (a Fusion body may hold several lumps)."""
    import Part

    solids = [s for s in solids if s is not None and not s.isNull()]
    if not solids:
        return Part.Shape()
    shape = solids[0] if len(solids) == 1 else Part.makeCompound(solids)
    if refine:
        try:
            shape = merge_faces.refined(shape)
        except Exception:
            pass
    return shape


def center_of(objects):
    """Middle of the bounding box of several bodies/features (design coordinates)."""
    box = None
    for obj in objects:
        try:
            shape = global_shape(obj)
        except Exception:
            continue
        if shape.isNull():
            continue
        if box is None:
            box = shape.BoundBox
        else:
            box.add(shape.BoundBox)
    return box.Center if box is not None else App.Vector()


# -- PartDesign housekeeping --------------------------------------------------------------------
def add_prop(obj, kind, name, group="Fission180", doc="", hidden=True):
    """Add a property once; returns True when it was added now."""
    if name in obj.PropertiesList:
        return False
    obj.addProperty(kind, name, group, doc, 4 if hidden else 0)
    return True


def mark(obj, fission180_type):
    """Fission180Type tells the timeline and the browser which Fusion step this is."""
    add_prop(obj, "App::PropertyString", "Fission180Type", "Base")
    obj.Fission180Type = fission180_type


def kind(obj):
    try:
        return getattr(obj, "Fission180Type", "") or ""
    except Exception:
        return ""


def hide_from_timeline(obj):
    add_prop(obj, "App::PropertyBool", "Fission180Timeline", "Base")
    obj.Fission180Timeline = False


def load_meta(obj, prop):
    try:
        return json.loads(getattr(obj, prop, "") or "{}")
    except Exception:
        return {}


def save_meta(obj, prop, meta):
    add_prop(obj, "App::PropertyString", prop, "Base")
    text = json.dumps(meta, sort_keys=True)
    if getattr(obj, prop) != text:
        setattr(obj, prop, text)


def show_tip(body):
    """FreeCAD draws a body through its Tip; a step removed by code leaves the new Tip hidden
    (the part seemed to vanish). Show it again."""
    tip = getattr(body, "Tip", None) if body is not None else None
    if tip is None:
        return
    set_shown(tip, True)


def pass_through(obj):
    """A step that cannot be built shows the body as it was before it, the way Fusion skips a
    failed step (red in the timeline) instead of showing the result it had before the change
    that broke it. Steps call this right before raising their error."""
    if keeps_pieces(obj):
        return
    try:
        import Part

        base = getattr(obj, "BaseFeature", None)
        if base is not None and not base.Shape.isNull():
            obj.Shape = baked(base.Shape)
        else:
            obj.Shape = Part.Shape()
    except Exception:
        pass


def keeps_pieces(obj):
    """True for a split whose other pieces are bodies of their own: in error it keeps what it made. (With the whole
    body given back to it, as any other step in error has it, that lay over the pieces in the other bodies.)"""
    try:
        return not obj.OtherPieces.isNull() and not obj.Shape.isNull()
    except AttributeError:
        return False


def solid_steps(body):
    """The steps of a body that make its solid (sketches and planes left out)."""
    return [o for o in body.Group if "BaseFeature" in o.PropertiesList]


def is_suppressed(obj):
    return bool(getattr(obj, "Suppressed", False)) or bool(
        getattr(obj, "Fission180Suppressed", False)
    )


def is_active_step(obj):
    """True when a step is part of the design now: not suppressed and not rolled back (at or
    before its body's Tip, the timeline's history marker)."""
    if not alive(obj) or is_suppressed(obj):
        return False
    body = body_of(obj)
    if body is None:
        # a step outside the bodies the marker stands before (a mesh step: timeline_ops.
        # follow_mesh_steps) uses nothing up there
        return not getattr(obj, "Fission180RolledBack", False)
    tip = body.Tip
    if tip is None:
        return False
    group = list(body.Group)
    try:
        return group.index(obj) <= group.index(tip)
    except ValueError:
        return False


def check_editable(body):
    """ValueError with the reason in a body of a component linked to another design."""
    try:
        from . import design_insert

        reason = design_insert.locked_reason(body)
    except Exception:
        reason = ""
    if reason:
        raise ValueError(reason)


def insert_after_tip(body, type_id, name):
    """A new step at the history marker (the end, or where the timeline is rolled back to),
    made the body's Tip, like a Fusion command adds its step at the marker. Refused (ValueError
    with the reason) in a body of a component linked to another design (design_insert)."""
    check_editable(body)
    obj = body.newObject(type_id, name)
    body.Tip = obj  # newObject() does not move the Tip for every feature type
    return obj


def remove_step(obj):
    """Take a step out of its body and the document; the body's history is re-linked around
    it by PartDesign and the new Tip shown again."""
    if not alive(obj):
        return
    doc = obj.Document
    body = body_of(obj)
    was_tip = body is not None and body.Tip is obj
    try:
        if body is not None and obj in body.Group:
            body.removeObject(obj)
    except Exception:
        pass
    try:
        doc.removeObject(obj.Name)
    except Exception:
        pass
    if was_tip:
        show_tip(body)


#: on a step that takes its shape from a step of another body: where that body stood for this one's
STOOD = "Fission180OtherStood"


def note_stood(step, place):
    """`step` remembers where the body it takes its shape from stood, seen from its own body."""
    if STOOD not in step.PropertiesList:  # 4 hidden, 16 setting it does not mark the step for recompute
        step.addProperty("App::PropertyPlacement", STOOD, "Fission180", "Where the other body stood", 4 | 16)
    setattr(step, STOOD, place)


def stood(step):
    """What note_stood kept, or None: that body is taken where it stands now."""
    return getattr(step, STOOD) if step is not None and STOOD in step.PropertiesList else None


def moved_since(step, body, other):
    """The movement (in the design) from where the body of the step `other` stood for `step`, a step of `body`, to
    where it stands now; None: it did not move, or `step` does not remember."""
    place = stood(step)
    if place is None:
        return None
    try:
        home = other.getParentGeoFeatureGroup()
    except Exception:
        home = None
    now = home.getGlobalPlacement() if home is not None else App.Placement()
    then = (body.getGlobalPlacement() if body is not None else App.Placement()).multiply(place)
    return None if now.isSame(then, 1e-9) else now.multiply(then.inverse())


def moved_by(shape, move):
    """A copy of `shape` (design coordinates), moved."""
    out = baked(shape)
    out.transformShape(move.toMatrix(), True)
    return out


def stood_on(step):
    """True while something is made from `step`. What only has it in its list (a component, a group) is not."""
    return any(step not in (getattr(user, "Group", None) or []) for user in step.InList)


def remove_body(body):
    """Delete a body with everything in it."""
    if not alive(body):
        return
    doc = body.Document
    for obj in reversed(list(body.Group)):
        if alive(obj):
            try:
                body.removeObject(obj)
            except Exception:
                pass
            try:
                doc.removeObject(obj.Name)
            except Exception:
                pass
    try:
        doc.removeObject(body.Name)
    except Exception:
        pass


# -- physical material -------------------------------------------------------------------------
def density(body):
    """Density of the body's Physical Material in kg/mm^3, or None if it has none. Read from
    FreeCAD's library copy of the material: a value read from the body's own material object
    marks the body as changed (the design then asked to be recomputed and looked unsaved)."""
    try:
        material = body.ShapeMaterial
        try:
            import Materials

            material = Materials.MaterialManager().getMaterial(material.UUID)
        except Exception:
            pass  # (a material only this file has: the body's own)
        value = material.getPhysicalValue("Density")
    except Exception:
        return None
    try:
        return float(value.getValueAs("kg/mm^3"))
    except Exception:
        try:
            return float(App.Units.Quantity(str(value)).getValueAs("kg/mm^3"))
        except Exception:
            return None


def material_name(body):
    try:
        return body.ShapeMaterial.Name or ""
    except Exception:
        return ""


def mass(body):
    """Mass of a body in kg (volume x the density of its Physical Material), or None."""
    rho = density(body)
    if rho is None or not has_solid(body):
        return None
    return body.Shape.Volume * rho


# -- bodies used up by a step (Combine without Keep Tools) ---------------------------------------
CONSUMERS = {}  # Fission180Type -> function(step) -> [bodies it uses up while active]
MAKERS = {}  # Fission180Type -> function(step, active) -> [bodies it made that are not there now]
# A step that uses up its own body (a multi-body extrude's cut that takes all of a body,
# extrude_bodies.py) says so in this hidden property.
USED_UP = "Fission180UsedUp"


def consumed(doc):
    """{body name} of the bodies some active step uses up (they are not shown)."""
    return set(consumers(doc))


COPY_KIND = "InstanceCopy"  # a body's copy in a copy of a component (instances.py)


def _may_use_up(obj):
    # (every named kind: MAKERS and CONSUMERS are filled as the modules are loaded)
    return bool(getattr(obj, USED_UP, False)) or kind(obj) != ""


_MAY_USE_UP = change_log.Chosen(_may_use_up, shapes=False)  # the few objects consumers() asks


def consumers(doc):
    """{body name: the step that uses it up} for the bodies active steps use up, and for those a
    step made that is off (a suppressed Split Body: its other piece stayed, a second time over the
    whole body)."""
    found = {}
    copies = []
    for obj in _MAY_USE_UP.of(doc):
        if getattr(obj, USED_UP, False):
            try:
                body = body_of(obj)
                if body is not None and is_active_step(obj):
                    found.setdefault(body.Name, obj)
            except Exception:
                pass
            continue
        k = kind(obj)
        if k == COPY_KIND:
            copies.append(obj)
            continue
        if k in MAKERS:
            try:
                for body in MAKERS[k](obj, is_active_step(obj)):
                    found.setdefault(body.Name, obj)
            except Exception as exc:
                log("%s: its bodies: %s" % (getattr(obj, "Label", "?"), exc))
            continue
        user = CONSUMERS.get(k)
        if user is None:
            continue
        try:
            if not is_active_step(obj):
                continue
            for body in user(obj) or []:
                if alive(body):
                    found.setdefault(body.Name, obj)
        except Exception:
            continue
    if copies and found:
        _copies_used_up(copies, found)
    return found


def _copies_used_up(copies, found):
    """A copy of a component (Paste New, a component pattern) repeats the bodies of its
    original: the copy of a body a step uses up is used up with it (Fusion: the occurrences of
    a component all have the body, or none has). A copy of a copy too."""
    changed = True
    while changed:
        changed = False
        for feature in copies:
            try:
                source = getattr(feature, "Source", None)
                step = found.get(source.Name) if source is not None else None
                if step is None:
                    continue
                for user in feature.InList:
                    if is_body(user) and user.BaseFeature is feature and user.Name not in found:
                        found[user.Name] = step
                        changed = True
            except Exception:
                continue


_CONSUMED_BEFORE = {}  # document name -> {body names} at the last sync
_WAS_HIDDEN = {}  # document name -> {those a suppressed step's MAKERS took that were hidden before}
PAUSED = set()  # documents with a body-tool dialog open: it shows the bodies it works on
_OWN = {}  # document name -> function giving the open dialog's own steps (pause)


def pause(doc, own=None):
    """A body tool's dialog opened: used-up bodies are neither hidden nor shown while it is
    open (it shows the ones it works on). `own`: a function giving the dialog's own steps
    (its preview, the step it edits): the bodies those use up stay listed while it is open
    (unlisted); every other used-up body stays out of the browser."""
    PAUSED.add(doc.Name)
    if own is not None:
        _OWN[doc.Name] = own
    else:
        _OWN.pop(doc.Name, None)


def resume(doc):
    PAUSED.discard(doc.Name)
    _OWN.pop(doc.Name, None)


def forget(doc_name):
    for kept in (_PLACED, _BOXES):
        for key in [k for k in kept if k[0] == doc_name]:
            del kept[key]
    _CONSUMED_BEFORE.pop(doc_name, None)
    _WAS_HIDDEN.pop(doc_name, None)
    _OWN.pop(doc_name, None)


def _own_steps(doc):
    """Names of the steps of the body-tool dialog open in `doc` (pause's `own`)."""
    get = _OWN.get(doc.Name)
    if get is None:
        return set()
    try:
        return {step.Name for step in (get() or []) if alive(step)}
    except Exception:
        return set()


def unlisted(doc):
    """{name} of the bodies the design does not have now: Fusion takes a body a Combine used
    up (without Keep Tools) out of the design, so it is not listed in the browser, counted,
    drawn, exported or offered by any tool. While a body tool's dialog is open (pause), the
    bodies its own steps use up stay listed: it shows them, see-through, to be clicked again
    (a new Combine's tools; editing a Combine rolls the design back to before it, where its
    tools exist). Bodies an earlier step used up stay out then too."""
    if doc is None:
        return set()
    users = consumers(doc)
    if users and doc.Name in PAUSED:
        own = _own_steps(doc)
        users = {name: step for name, step in users.items() if step.Name not in own}
    return set(users)


def present_bodies(doc):
    """Every body the design has now, as the browser lists it: list_bodies without the bodies
    a step uses up (unlisted), those that are no body to a person (is_placeholder) and those
    of a suppressed component."""
    off = suppressed_components(doc)
    found = [
        b for b in list_bodies(doc) if not is_placeholder(b) and not in_suppressed_component(b, off)
    ]
    if not found:
        return found
    gone = unlisted(doc)
    return [b for b in found if b.Name not in gone] if gone else found


def suppressed_components(doc):
    """{names} of the components whose own step is suppressed (timeline_ops), and of the copies
    of a suppressed pattern of components: such a component is not in the design then
    (Fusion), nor anything in it."""
    try:
        return {
            o.Name
            for o in doc.findObjects("App::Part")
            if is_suppressed(o) or is_suppressed(getattr(o, "Fission180Pattern", None))
        }
    except Exception:
        return set()


def in_suppressed_component(body, off=None):
    """True for a body inside a suppressed component (``off``: suppressed_components, when
    known)."""
    try:
        off = suppressed_components(body.Document) if off is None else off
        if not off:
            return False
        from . import components

        return any(c.Name in off for c in components.ancestors(body))
    except Exception:
        return False


def is_placeholder(body):
    """True for a body that is no body to a person or the AI: a bare body (is_bare: the empty
    body that holds the design's Origin, components.keep_root_origin; a new design's first
    body before anything is in it: Fusion has no body yet), and an occurrence's copy of a
    body that is suppressed away (instances.emptied). The browser does not list them; no
    list, count, export or offer takes them (2026-12-18: the Origin's body was in the AI's
    design, the Properties panel's list and Animation's offer to make components from
    bodies)."""
    try:
        if getattr(body, "BaseFeature", None) is not None:
            from . import instances

            return instances.emptied(body)
        return is_bare(body)
    except Exception:
        return False


def keep_hidden(doc):
    """A used-up body is not in the design (Fusion): whatever showed it since (Show All, the
    marking menu's Show All, a script) it is hidden again, its solid only: a sketch of it
    shown stays (Fusion keeps the sketches). Not while a body tool's dialog is open (it shows
    the bodies it works on). Returns the names hidden."""
    if doc is None or doc.Name in PAUSED:
        return []
    hidden = []
    for name in consumers(doc):
        obj = doc.getObject(name)
        if obj is None:
            continue
        try:
            if is_body(obj):
                from . import body_visibility

                if body_visibility.body_shown(obj):
                    body_visibility.show_body(obj, False)
                    hidden.append(name)
            elif is_shown(obj):  # (a mesh body: MESH > Combine's tools, a step's source)
                set_shown(obj, False)
                hidden.append(name)
        except Exception:
            continue
    return hidden


def follows_steps(doc, users=None):
    """{names} of the used-up bodies that show and hide with the step that uses them up or made them
    (the new bodies of a step that rolls back with the marker are hidden with it:
    timeline_ops._follow_root_steps)."""
    users = consumers(doc) if users is None else users
    return {n for n, step in users.items() if kind(step) not in MAKERS or body_of(step) is not None}


def _follow_consumed(doc, before, now, users):
    was_hidden = _WAS_HIDDEN.setdefault(doc.Name, set())
    for name in now - before:
        body = doc.getObject(name)
        if body is not None:
            if kind(users[name]) in MAKERS and not is_shown(body):
                was_hidden.add(name)  # (the user hid it: it comes back with its step, hidden)
            set_shown(body, False)
    for name in before - now:
        body = doc.getObject(name)
        if name in was_hidden:
            was_hidden.discard(name)
            continue
        # a pattern's copy hidden by the history marker (timeline_ops.hide_by_marker) stays
        # hidden: the marker shows it again when it passes the pattern
        if body is not None and not getattr(body, "Fission180RolledHidden", False):
            set_shown(body, True)
            show_tip(body)


def follow_used_up(doc, before):
    """After steps were turned off or on (`before`: follows_steps(doc) as it was): a body no step
    uses up any more shows again, one that gets used up is hidden, in the same undo step and in
    every design: the window's watch (sync_consumed) does not look at a hidden design (a
    configuration being exported), and without a window there is none. (An export takes what is
    shown: a suppressed lattice left its solid hidden, and nothing to export.)"""
    if doc.Name in PAUSED:
        return
    users = consumers(doc)
    now = follows_steps(doc, users)
    if now != before:
        _follow_consumed(doc, before, now, users)
        _CONSUMED_BEFORE[doc.Name] = now  # (done: not a second time by sync_consumed)


def sync_consumed(doc, initial=False):
    """Hide bodies that just got used up, show bodies that are free again. Only changes
    are acted on, so a body the user showed on purpose is left alone. `initial`: record
    the state of a design just opened without touching it."""
    if doc is None or doc.Name in PAUSED:
        return
    users = consumers(doc)
    now = follows_steps(doc, users)
    before = _CONSUMED_BEFORE.get(doc.Name)
    _CONSUMED_BEFORE[doc.Name] = now
    if before is None and initial:
        return
    _follow_consumed(doc, before or set(), now, users)
    leave_used_up(doc, users)


def leave_used_up(doc, users=None):
    """A used-up body must not stay the active one: new sketches and extrudes would go into
    a body nobody sees (Fusion has no such body any more). The body of the step that used it
    up becomes the active one (the Combine's result)."""
    active = active_body(doc)
    if active is None:
        return
    users = consumers(doc) if users is None else users
    seen = set()
    while active is not None and active.Name in users and active.Name not in seen:
        seen.add(active.Name)
        active = body_of(users[active.Name])
    if active is None:
        # used up by a step that is no body's (MESH > Tessellate made a mesh body of it):
        # no body is active, so new work goes into a body that is shown
        clear_active_body(doc)
    elif active is not active_body(doc):
        set_active_body(active)


def clear_active_body(doc):
    """No active body in `doc` (GUI only)."""
    if not App.GuiUp or doc is None:
        return False
    try:
        import FreeCADGui as Gui

        gdoc = Gui.getDocument(doc.Name)
        gdoc.ActiveView.setActiveObject("pdbody", None)
        return True
    except Exception:
        return False
