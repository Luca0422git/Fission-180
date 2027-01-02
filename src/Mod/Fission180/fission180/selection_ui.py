# SPDX-License-Identifier: LGPL-2.1-or-later
"""Selection like Fusion on the 3D view: box selection (window / crossing, freeform, paint),
Select Other on a long press, selection filters and priorities, Select Through, the
Fusion modifier keys. The rules and maths are in selection_core.py (no Qt, unit tested).

How it is built (Fission 180's own code; Fusion's behaviour, see parity/selection.md):

* A Qt event filter on each 3D view's drawing area sees the left button before FreeCAD
  (like orbit_ui.py for the middle button). The press goes on to FreeCAD and to Fission 180's
  handles untouched. When the mouse then moves more than a few pixels with the button
  down, Fission 180 draws its own box (a see-through widget over the view) and swallows the
  moves and the release: FreeCAD, which selects on the release, never selects anything
  for a drag. The box's contents are worked out from the model's geometry projected to
  the screen and selected through Gui.Selection, so every dialog's selection observer
  gets them as picks (and every dialog's selection gate still applies).
* A press that stays put for about a second opens the Select Other list (FreeCAD's own
  long-press "Clarify Selection" menu is turned off while Fission 180 is on): everything
  under the pointer, front to back; hovering a row shows it on the model.
* The selection filters are a FreeCAD selection gate, so a filtered kind does not even
  light up under the mouse. A dialog that installs its own gate gets it combined with the
  filters (Gui.Selection.addSelectionGate / removeSelectionGate are wrapped while Fission 180
  is on), as Fusion's filters also apply inside commands.
* Shift adds (FreeCAD's own Shift does nothing: a Shift click is handed on as a Ctrl
  click, except on something already selected, which Fusion keeps). Ctrl toggles, as in
  FreeCAD. With the Body priority, a click on a face selects the whole body.
* The whole body lights up under the pointer with the Body priority, and inside a command
  while its active selection box takes bodies (body_hover.py says which; a face or edge
  box keeps FreeCAD's own face / edge highlight). It is FreeCAD's own preselection of the
  whole body, set by a mouse callback that runs right after FreeCAD's preselection of the
  same move; it goes when the pointer leaves the body or the view, when the box changes
  and when the command closes.
* Esc with no command open clears the selection (Fusion); keys 1 / 2 / 3 choose the mode.
* In the VIEW workspace (view_ui) the design is only looked at: the mouse on the 3D view is
  FreeCAD's navigation alone (its selection is off there too): no click, box, Select Other,
  Component Drag or hover of Fission 180's. (Luca, 2026-12-14, in VR: "Clicking on a face will
  freeze the program for 3 seconds. You shouldn't be able to click faces": a trigger press that
  drifted was the box, which looked through all 6,518 faces, edges and corners of his
  turntable for 4 s, then selected what it found.)
"""

import math
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import busy, edge_kind, log, selection_core as core, warn
from .compat import QtCore, QtGui, QtWidgets
from . import pointer
from .i18n import tr, trn

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
KEY_MODE = "SelectionMode"
KEY_OFF = "SelectionFiltersOff"
KEY_THROUGH = "SelectThrough"
VIEW_PARAMS = "User parameter:BaseApp/Preferences/View"  # no-tr
BAND_NAME = "Fission180SelectionBand"
MENU_NAME = "Fission180SelectOther"
LEFT = QtCore.Qt.LeftButton
SHIFT = QtCore.Qt.ShiftModifier
CTRL = QtCore.Qt.ControlModifier
TELL_GAP_S = 2.0  # the "filtered out" note at most this often

_state = {
    "on": False,
    "filter": None,
    "widgets": [],
    "area": None,
    "filters": core.Filters(),
    "mode": core.DEFAULT_MODE,
    "gate": None,  # our FilterGate while it is the installed gate
    "inner": None,  # a dialog's own gate, combined with the filters
    "events": None,  # _EventCount: selection events, to tell a click that selected nothing
    "orig_add": None,
    "orig_remove": None,
    "menu": None,
    "told": 0.0,
    "last": None,  # what the last box or Select Other did (tests, Diagnostics)
    "hover_views": [],  # [(gl widget, view, callback)]: the whole-body hover
    "gate_restored": 0,  # how often the filters' gate came back after FreeCAD dropped it
    "lit": None,  # (document, object, sub) of the whole body the hover lit, or None
    "behind": None,  # (document, object, sub) the hover lit behind a plane (_behind_hover)
    "lit_watch": None,  # QTimer: puts the lit body out when it should not stay lit
    "tab_doc": None,  # the design in front (_tab_changed)
    "kept": {},  # design name -> its selection when it went to the back: [(object, sub)]
}
LIT_WATCH_MS = 120  # how often a lit body is looked at (only while one is lit)


# -- preferences ------------------------------------------------------------------------------


def _params():
    return App.ParamGet(PARAMS)


def load():
    """The remembered mode, filters and Select Through (a fresh install: Fusion's
    defaults)."""
    try:
        params = _params()
        _state["mode"] = params.GetString(KEY_MODE, core.DEFAULT_MODE)
        if _state["mode"] not in core.MODES:
            _state["mode"] = core.DEFAULT_MODE
        _state["filters"] = core.Filters.decode(
            params.GetString(KEY_OFF, ""), params.GetBool(KEY_THROUGH, core.DEFAULT_SELECT_THROUGH)
        )
    except Exception as exc:
        warn("selection settings: %s" % exc)
        _state["mode"], _state["filters"] = core.DEFAULT_MODE, core.Filters()


def _save():
    try:
        params = _params()
        params.SetString(KEY_MODE, _state["mode"])
        params.SetString(KEY_OFF, _state["filters"].encode())
        params.SetBool(KEY_THROUGH, _state["filters"].select_through)
    except Exception as exc:
        warn("selection settings: %s" % exc)


def reset():
    """Fusion's defaults again: window selection, every filter on, Select Through off.

    The tests call it before each scenario: the choices are remembered between sessions,
    and one scenario's Paint Selection or filter must not change how the next one picks."""
    try:
        _state["mode"] = core.DEFAULT_MODE
        _state["filters"] = core.Filters()
        _filters_changed()
    except Exception as exc:
        warn("selection reset: %s" % exc)


def mode():
    return _state["mode"]


def set_mode(name):
    if name not in core.MODES:
        warn("selection mode %r unknown" % (name,))
        return
    _state["mode"] = name
    _save()
    log("selection: %s" % core.MODE_LABELS[name].lower())


def is_window():
    return mode() == "window"


def is_freeform():
    return mode() == "freeform"


def is_paint():
    return mode() == "paint"


def filters():
    """The live Filters (change them through set_filter / toggle_filter / set_priority)."""
    return _state["filters"]


def filter_on(kind):
    return filters().allows(kind)


def set_filter(kind, on):
    filters().set(kind, on)
    _filters_changed()
    log("selection filter %s: %s" % (core.LABELS.get(kind, kind), "on" if on else "off"))


def toggle_filter(kind):
    set_filter(kind, not filter_on(kind))


def select_through():
    return filters().select_through


def set_select_through(on):
    filters().select_through = bool(on)
    _save()
    log("select through: %s" % ("on" if on else "off"))


def priority():
    return filters().priority()


def set_priority(name):
    """Fusion's Selection Priority entry: the one kind on; the active one again: all on."""
    filters().apply_priority(name)
    _filters_changed()
    now = priority()
    log(
        "selection priority: %s"
        % (core.PRIORITY_LABELS[now].lower() if now else "off (every filter on)")
    )


def _filters_changed():
    _save()
    _refresh_gate()
    try:
        Gui.Selection.clearPreselection()  # a highlight of a now-filtered kind goes
    except Exception:
        pass


def bodies_on():
    return filter_on("bodies")


def faces_on():
    return filter_on("faces")


def edges_on():
    return filter_on("edges")


def vertices_on():
    return filter_on("vertices")


def sketch_curves_on():
    return filter_on("sketch_curves")


def sketch_points_on():
    return filter_on("sketch_points")


def work_geometry_on():
    return filter_on("work_geometry")


def components_on():
    return filter_on("components")


def joint_origins_on():
    return filter_on("joint_origins")


def canvases_on():
    return filter_on("canvases")


def decals_on():
    return filter_on("decals")


def is_component_priority():
    return priority() == "component"


def is_body_priority():
    return priority() == "body"


def is_face_priority():
    return priority() == "face"


def is_edge_priority():
    return priority() == "edge"


def is_select_through():
    return select_through()


def last():
    """What the last box, paint stroke or Select Other did: {"kind", "mode", "plan",
    "picked": [(object name, element)], ...} (tests, Diagnostics)."""
    return _state["last"]


# -- the selection gate (filters on hover and click) ---------------------------------------------


def _in_body(obj):
    try:
        if obj.TypeId == core.BODY_TYPE:
            return True
        parent = obj.getParentGeoFeatureGroup()
        return parent is not None and parent.TypeId == core.BODY_TYPE
    except Exception:
        return False


def _own_type(obj):
    """The Fission180Type of a picked object; a joint origin's for one of its axes or planes."""
    try:
        own = getattr(obj, "Fission180Type", "")
        if not own and obj.TypeId in ("App::Plane", "App::Line", "App::Point"):
            for user in obj.InList:
                if getattr(user, "Fission180Type", "") in core.OWN_KINDS:
                    return user.Fission180Type
        return own
    except Exception:
        return ""


def _resolve(obj, sub):
    """(leaf object, element) of a gate question or a pick: FreeCAD names the top object
    (a Body) and a path ("Pad.Face6")."""
    leaf, short = obj, sub or ""
    if "." in short:
        path, short = short.rsplit(".", 1)
        try:
            inner = obj.getSubObject(path + ".", retType=1)
        except Exception:
            inner = None
        if inner is not None:
            leaf = inner
    return leaf, short


def kind_of_pick(obj, sub):
    """The filter kind of (object, element), or None when it is not filtered."""
    try:
        leaf, short = _resolve(obj, sub)
        if leaf is None:
            return None
        return core.kind_of(leaf.TypeId, short, _in_body(leaf), _own_type(leaf))
    except Exception:
        return None


WHOLE_KINDS = ("joint_origins", "canvases", "decals")  # selected as whole objects


def _refused_whole(info):
    """True (and it is said) for a click on a joint origin, canvas or decal filtered out."""
    kind = _kind_of_info(info)
    if kind not in WHOLE_KINDS or filters().allows(kind):
        return False
    _tell(core.filter_message(kind))
    return True


def _decal_at(info):
    """The decal lying where a face filtered out was clicked, while decals are not: with Body
    Faces off a click on the picture selects the decal. (With faces on it is the face's, which
    can then be worked on; Fusion takes the decal first, and its users look for a way past it.)"""
    if _kind_of_info(info) != "faces" or not filters().allows("decals"):
        return None
    try:
        from . import components, decal

        body, point = _solid_owner(_pick_object(info)), _point_of(info)
        if body is None or point is None:
            return None
        home = components.container_of(body)
        if home is not None:
            point = home.getGlobalPlacement().inverse().multVec(App.Vector(*point))
        # (on a component's copy: the decal is its original's, drawn on each)
        body, _face, point = decal.on_original(body, info["Component"], point)
        return decal.at_point(body, point)
    except Exception as exc:
        warn("selection: decals: %s" % exc)
        return None


def kind_of_whole(obj):
    """The filter kind of a whole object selected: "components", "bodies"..., or None."""
    from . import components

    if components.is_component(obj):
        return "components"
    if obj.TypeId == "Part::Feature" and _solid_owner(obj) is obj:
        return "bodies"
    return kind_of_pick(obj, "")


class FilterGate:
    """Refuses the kinds the selection filters have off. Whole objects picked anywhere
    but in the 3D view (the browser, the timeline) are never refused: Fusion's filters
    are about the canvas."""

    def allow(self, doc, obj, sub):
        try:
            if not _state["on"] or obj is None:
                return True
            if not sub:
                return True
            kind = kind_of_pick(obj, sub)
            return filters().allows(kind)
        except Exception:
            return True


class _Combined:
    """A dialog's own gate and the selection filters together."""

    def __init__(self, inner):
        self.inner = inner
        self.filters = FilterGate()

    def allow(self, doc, obj, sub):
        try:
            if not self.inner.allow(doc, obj, sub):
                return False
        except Exception:
            return False
        return self.filters.allow(doc, obj, sub)


def _has_allow(gate):
    return gate is not None and callable(getattr(gate, "allow", None))


def _add_gate(gate, *args, **kwargs):
    """Gui.Selection.addSelectionGate while Fission 180 is on: the dialog's gate is combined
    with the filters."""
    original = _state["orig_add"]
    _state["gate"] = None
    if _state["on"] and _has_allow(gate):
        _state["inner"] = gate
        return original(_Combined(gate), *args, **kwargs)
    _state["inner"] = None
    return original(gate, *args, **kwargs)


def _remove_gate(*args, **kwargs):
    """Gui.Selection.removeSelectionGate while Fission 180 is on: the filters come back."""
    original = _state["orig_remove"]
    _state["inner"] = None
    result = original(*args, **kwargs)
    _state["gate"] = None
    if _state["on"]:
        _refresh_gate()
    return result


def _patch_gate_api():
    if _state["orig_add"] is not None:
        return
    try:
        _state["orig_add"] = Gui.Selection.addSelectionGate
        _state["orig_remove"] = Gui.Selection.removeSelectionGate
        Gui.Selection.addSelectionGate = _add_gate
        Gui.Selection.removeSelectionGate = _remove_gate
    except Exception as exc:
        _state["orig_add"] = _state["orig_remove"] = None
        warn("selection filters cannot follow dialogs: %s" % exc)


def _unpatch_gate_api():
    try:
        if _state["orig_add"] is not None:
            Gui.Selection.addSelectionGate = _state["orig_add"]
        if _state["orig_remove"] is not None:
            Gui.Selection.removeSelectionGate = _state["orig_remove"]
    except Exception as exc:
        warn("selection filters: %s" % exc)
    _state["orig_add"] = _state["orig_remove"] = None


def _gate_lost():
    """True when the filters' gate is no longer FreeCAD's: a FreeCAD command written in C++
    puts in its own gate (which silently replaces ours) and takes it away when it ends,
    leaving none. Seen when something the filters refuse got preselected under the mouse
    while no command is open (a command's own gate may allow it)."""
    try:
        if not _state["on"] or _state["inner"] is not None or _state["gate"] is None:
            return False
        if _in_dialog() or _in_edit():
            return False
        pre = Gui.Selection.getPreselection()
        names = list(getattr(pre, "SubElementNames", []) or [])
        if not getattr(pre, "ObjectName", "") or not names or not names[0]:
            return False
        kind = kind_of_pick(pre.Object, names[0])
        return kind is not None and not filters().allows(kind)
    except Exception:
        return False


def _refresh_gate():
    """Our own gate is installed exactly when the filters restrict something and no
    dialog has a gate of its own (the combined gate reads the live filters). A gate
    FreeCAD dropped (_gate_lost) is put back."""
    if not _state["on"] or _state["inner"] is not None:
        return
    if _gate_lost():
        _state["gate"] = None
        _state["gate_restored"] += 1
        log("selection filters: FreeCAD dropped their gate; put back")
    add, remove = _state["orig_add"], _state["orig_remove"]
    if add is None or remove is None:
        return
    try:
        if filters().is_restrictive():
            if _state["gate"] is None:
                gate = FilterGate()
                add(gate)
                _state["gate"] = gate
        elif _state["gate"] is not None:
            _state["gate"] = None
            remove()
    except Exception as exc:
        warn("selection filters: %s" % exc)


# -- the view, the pointer and what is under it --------------------------------------------------


def _view_for(gl):
    from .orbit_ui import _view_for as view_for

    return view_for(gl)


def _coin_pixel(gl, pos):
    """Qt widget pixel -> Coin pixel (origin bottom-left, device pixels)."""
    ratio = gl.devicePixelRatioF()
    return pos.x() * ratio, (gl.height() - pos.y()) * ratio


def _info_at(view, gl, pos, radius=None, raw=False):
    """FreeCAD's pick at the widget pixel. An invisible line (a seam, seam_view: Coin can
    still meet it right at the spot it is shrunk to) is passed over: the next pick there
    (raw: FreeCAD's own pick as it is)."""
    x, y = _coin_pixel(gl, pos)
    try:
        if radius is None:
            info = view.getObjectInfo((int(round(x)), int(round(y))))
        else:
            info = view.getObjectInfo((int(round(x)), int(round(y))), float(radius))
    except Exception:
        return None
    if raw or not _hidden_info(info):
        return info
    found = _infos_at(view, gl, pos, _pick_radius() if radius is None else radius)
    return found[0] if found else None


def _infos_at(view, gl, pos, radius):
    """Every pick at the widget pixel, nearest first, without the invisible lines (seams)."""
    x, y = _coin_pixel(gl, pos)
    try:
        found = view.getObjectsInfo((int(round(x)), int(round(y))), float(radius))
    except Exception:
        found = None
    return [info for info in (found or []) if not _hidden_info(info)]


def _pick_radius():
    try:
        return float(App.ParamGet(VIEW_PARAMS).GetFloat("PickRadius", 5.0))
    except Exception:
        return 5.0


def _hidden_info(info):
    """True for a pick of a line the 3D view does not draw (seam_edges: a round face's seam,
    the join of two faces of one surface): it is no edge, nothing to select."""
    try:
        if not info or not str(info.get("Component", "")).startswith("Edge"):
            return False
        obj = _pick_object(info)
        if obj is None:
            return False
        from . import seam_edges

        return seam_edges.is_hidden(obj, str(info["Component"]))
    except Exception:
        return False


def _seam_curve_info(info):
    """The pick of the closed curve when `info` is the seam point of one (the one point of a
    circle, an ellipse, a closed spline; on a round edge, where its face's hidden seam meets
    it), else None. Fusion's closed curves have no point: a click there picks the curve
    (the surface bug hunt, 2026-12-18: Ruled refused "Vertex1" of a circle clicked at 0
    degrees). Not in an object being edited (a sketch's own points)."""
    try:
        short = str(info.get("Component", ""))
        if not short.startswith("Vertex"):
            return None
        obj = _pick_object(info)
        if obj is None or not hasattr(obj, "Shape"):
            return None
        try:
            gdoc = Gui.getDocument(obj.Document.Name)
            editing = gdoc.getInEdit() if gdoc is not None else None
            if editing is not None and getattr(editing, "Object", None) is obj:
                return None
        except Exception:
            pass
        edge = seam_curve(obj, short)
        if edge is None:
            return None
        out = dict(info)
        out["Component"] = edge
        sub = str(info.get("SubName", "") or "")
        if sub.endswith(short):
            out["SubName"] = sub[: -len(short)] + edge
        return out
    except Exception:
        return None


_CORNERS = []  # [(a shape, its corners' points)]: the last ones clicked


def _corner_points(shape):
    """[the point of Vertex1, of Vertex2, ...], remembered for the last shapes (0.1 s for
    3,400 corners, at every click on the part)."""
    for known, points in _CORNERS:
        if known.isSame(shape):
            return points
    points = [vertex.Point for vertex in shape.Vertexes]
    _CORNERS.insert(0, (shape, points))
    del _CORNERS[2:]
    return points


def _seam_click(view, gl, pos, info):
    """_seam_curve_info for what FreeCAD's click selects here. FreeCAD's click picks within its
    pick radius and points win there, while getObjectInfo at the pixel (even with that radius)
    gives the edge or face under it: a seam point of the object picked within the pick radius
    on the screen is what the click would select (a click right beside a circle's seam point
    selected the point, measured)."""
    if not info:
        return None
    curve = _seam_curve_info(info)
    if curve is not None:
        return curve
    try:
        short = str(info.get("Component", ""))
        if not short.startswith(("Edge", "Face")):
            return None
        obj = _pick_object(info)
        if obj is None or not hasattr(obj, "Shape"):
            return None
        x, y = _coin_pixel(gl, pos)
        reach = _pick_radius() * max(gl.devicePixelRatioF(), 1.0)
        outer = obj.getGlobalPlacement().multiply(obj.Placement.inverse())
        for i, point in enumerate(_corner_points(obj.Shape)):
            spot = view.getPointOnViewport(outer.multVec(point))
            if math.hypot(spot[0] - x, spot[1] - y) > reach:
                continue
            found = dict(info)
            name = "Vertex%d" % (i + 1)
            sub = str(info.get("SubName", "") or "")
            found["Component"] = name
            if sub.endswith(short):
                found["SubName"] = sub[: -len(short)] + name
            curve = _seam_curve_info(found)
            if curve is not None:
                return curve
    except Exception:
        return None
    return None


def seam_curve(obj, short):
    """"EdgeN" of the one closed curve whose seam point `short` ("VertexM") is on `obj`
    (edges FreeCAD does not draw, a round face's seam, left out), or None: a corner of two
    curves, a sketch point, a cone's tip."""
    try:
        shape = obj.Shape
        vertex = shape.Vertexes[int(short[6:]) - 1]
        try:
            from . import seam_edges

            unseen = set(seam_edges.hidden_of(obj, shape))
        except Exception:
            unseen = set()
        using = []
        for i, edge in enumerate(shape.Edges):
            if (i + 1) in unseen or edge.Length <= 1e-9:
                continue
            if any(v.isSame(vertex) for v in edge.Vertexes):
                using.append(i)
        if len(using) == 1 and shape.Edges[using[0]].isClosed():
            return "Edge%d" % (using[0] + 1)
    except Exception:
        pass
    return None


def _pick_target(info):
    """(document name, object name, sub name) to select for a pick dictionary of
    getObjectInfo: the Body with "Pad.Face6" when the element belongs to a body."""
    parent = info.get("ParentObject")
    if parent is not None and info.get("SubName"):
        return info["Document"], parent.Name, info["SubName"]
    return info["Document"], info["Object"], info.get("Component", "")


def _pick_object(info):
    """The object a pick dictionary names (the feature, not the body), or None."""
    try:
        return App.getDocument(info["Document"]).getObject(info["Object"])
    except Exception:
        return None


def _kind_of_info(info):
    obj = _pick_object(info)
    if obj is None:
        return None
    return core.kind_of(obj.TypeId, info.get("Component", ""), _in_body(obj), _own_type(obj))


def _solid_owner(obj):
    """The body, or the loose solid (a STEP import), `obj` is part of, also inside a
    component (analysis.body_of, plus a loose solid in a component), or None."""
    from . import analysis

    found = analysis.body_of(obj)
    if found is not None:
        return found
    try:
        parent = obj.getParentGeoFeatureGroup()
        if (
            parent is not None
            and parent.TypeId == "App::Part"
            and obj.isDerivedFrom("Part::Feature")
            and obj.Shape.Solids
            and not getattr(obj, "Fission180Type", "")
        ):
            return obj
    except Exception:
        pass
    return None


def _body_target(info):
    """(body, root, sub) for what is under the pointer: the body (or loose solid) the
    picked element belongs to, and how to select it so the 3D view shows it: the body
    itself with "", or for one inside a component the top object of the pick and the path
    down to the body ("Body001."). None when it is no body's."""
    if not info:
        return None
    obj = _pick_object(info)
    body = _solid_owner(obj) if obj is not None else None
    if body is None:
        return None
    parent = info.get("ParentObject")
    sub = info.get("SubName") or ""
    if isinstance(parent, str):
        parent = body.Document.getObject(parent)
    if parent is None or parent is body or not sub:
        return body, body, ""
    names = sub.split(".")
    for i, name in enumerate(names[:-1]):
        if name == body.Name:
            return body, parent, ".".join(names[: i + 1]) + "."
    return body, body, ""


def _body_of_info(info):
    found = _body_target(info)
    return found[0] if found else None


def _component_target(info):
    """(component, root, sub) for what is under the pointer: the component its body is in (the
    innermost one, as Fusion takes the occurrence that holds the body), and how to select it
    in the 3D view. None for a body of the design itself."""
    from . import components

    found = _body_target(info)
    comp = components.component_of(found[0]) if found else None
    return _whole_target(comp) if comp is not None else None


def _component_element(info):
    """The _Element a Component priority click or paint selects, or None."""
    found = _component_target(info)
    if found is None:
        return None
    comp, root, sub = found
    return _Element(comp.Document.Name, root.Name, sub, comp, "", "components")


def _components_of(elements, whole):
    """Component elements for the body elements a box took. `whole`: every shown body of the
    component must be among them (a box from left to right)."""
    from . import body_visibility, components

    taken = {el.feature.Name for el in elements}
    found = {}
    for el in elements:
        comp = components.component_of(el.feature)
        if comp is None or comp.Name in found:
            continue
        others = [
            b
            for b in comp.Group
            if b.TypeId == core.BODY_TYPE and body_visibility.body_shown(b)
        ]
        if whole and not all(b.Name in taken for b in others):
            continue
        _comp, root, sub = _whole_target(comp)
        found[comp.Name] = _Element(el.doc, root.Name, sub, comp, "", "components")
    return list(found.values())


def _body_element(info):
    """The _Element a Body priority click or paint selects, or None."""
    found = _body_target(info)
    if found is None:
        return None
    body, root, sub = found
    return _Element(body.Document.Name, root.Name, sub, body, "", "bodies")


class _EventCount:
    """Counts FreeCAD's selection events: a click that made none selected nothing (a dialog
    that takes a pick and clears the selection at once still made events)."""

    def __init__(self):
        self.count = 0

    def addSelection(self, doc, obj, sub, pnt):
        self.count += 1

    def removeSelection(self, doc, obj, sub):
        self.count += 1

    def setSelection(self, doc):
        self.count += 1

    def clearSelection(self, doc):
        self.count += 1


def _selection_keys():
    """A mark to compare after FreeCAD handled a click: the selection event count."""
    counter = _state.get("events")
    return counter.count if counter is not None else None


def _dialog_allows(info):
    """False when an open command's own selection gate refuses this pick (True without one)."""
    gate = _state["inner"]
    if gate is None:
        return True
    try:
        feature = _pick_object(info)
        if feature is None:
            return True
        return bool(gate.allow(feature.Document, feature, str(info.get("Component", ""))))
    except Exception:
        return True


def _element_of(info):
    """(doc, obj, sub, feature, short, kind) for _Element from a pick dictionary."""
    doc_name, obj_name, sub = _pick_target(info)
    return (
        doc_name,
        obj_name,
        sub,
        _pick_object(info),
        str(info.get("Component", "")),
        _kind_of_info(info),
    )


def _fall_through(view, gl, pos, refused, radius=None):
    """(doc, obj, sub, feature, short, kind) of what the open command takes under the mouse
    when it refused the nearest pick, or None. A refused corner or edge falls through to an
    edge or face of the same object (the user aimed at a short edge or the face beside an
    edge; never through to something behind): an edge first for a corner. Else a refused
    face, edge or corner falls through to a sketch's point or curve that lies on it
    (_sketch_on)."""
    short = str(refused.get("Component", ""))
    if radius is None:
        try:
            radius = float(App.ParamGet(VIEW_PARAMS).GetFloat("PickRadius", 5.0))
        except Exception:
            radius = 5.0
    if _is_glyph_info(refused):
        if _dialog_looks_through():
            return None  # (the dialog picks what is behind the plane itself)
        return _behind_glyphs(view, gl, pos, radius)
    if short.startswith(("Vertex", "Edge")):
        found = _same_object(view, gl, pos, refused, radius)
        if found is not None:
            return found
    if short.startswith(("Vertex", "Edge", "Face")):
        return _sketch_on(view, gl, pos, refused, radius)
    return None


def _dialog_looks_through():
    """The open command picks what is behind a plane or axis itself (its gate says
    `looks_through`: Fillet and Chamfer prefer the edge a few pixels away, on the press and
    the release of the click, fillet_ui.BlendPanel._behind_glyph). The fall-through here
    then stays out: both picked, the edge and the face behind it (CI 2026-12-18:
    replay_04_tensegrity's Chamfer through the XZ plane got ['Edge47', 'Face5'])."""
    return bool(getattr(_state["inner"], "looks_through", False))


def _is_glyph_info(info):
    """The pick is an origin or construction plane or axis (drawn over the parts)."""
    try:
        from . import profile_pick

        obj = _pick_object(info)
        return obj is not None and profile_pick.is_glyph(obj)
    except Exception:
        return False


def _behind_glyphs(view, gl, pos, radius):
    """_fall_through for a refused origin or construction plane or axis: what the open
    command takes behind it. Fusion's commands pick only what they take, so a plane or an
    axis drawn over the part lets the click through to the face, edge or corner behind it
    (known issue "Construction geometry can be in the way"; Project and Include 3D Geometry
    do the same in a sketch: sketch_tools_ui._GlyphClicks). Planes and axes are looked
    through; the first other thing under the mouse decides (a body in front still hides
    what is behind it): taken, or what the command takes on it (a refused corner's edge)."""
    for info in _infos_at(view, gl, pos, radius):
        if not info.get("Object"):
            continue
        if _is_glyph_info(info):
            continue
        if not info.get("Component"):
            return None
        kind = _kind_of_info(info)
        if _dialog_allows(info) and (kind is None or filters().allows(kind)):
            return _element_of(info) + (_point_of(info),)
        return _fall_through(view, gl, pos, info, radius)
    return None


def _point_of(info):
    """(x, y, z) where the pick met its element (None when not said): a command that takes
    the clicked point (Hole) gets it as from FreeCAD's own click."""
    try:
        return (float(info["x"]), float(info["y"]), float(info["z"]))
    except Exception:
        return None


def _same_object(view, gl, pos, refused, radius):
    """_fall_through for a refused corner or edge: an edge (first for a corner) or face of
    the same object under the mouse that the command takes, or None."""
    short = str(refused.get("Component", ""))
    taken = []
    for info in _infos_at(view, gl, pos, radius):
        if not info.get("Object") or not info.get("Component"):
            continue
        if (info.get("Document"), info.get("Object")) != (
            refused.get("Document"),
            refused.get("Object"),
        ):
            continue
        if not str(info["Component"]).startswith(("Edge", "Face")):
            continue
        if not _dialog_allows(info):
            continue
        kind = _kind_of_info(info)
        if kind is not None and not filters().allows(kind):
            continue
        taken.append(info)
    if not taken:
        return None
    best = taken[0]
    if short.startswith("Vertex"):
        edges = [i for i in taken if str(i.get("Component", "")).startswith("Edge")]
        if edges:
            best = edges[0]
    return _element_of(best)


def _sketch_on(view, gl, pos, refused, radius):
    """(doc, obj, sub, feature, short, kind) of a sketch point (else curve) under the mouse
    that the open command takes and that lies on the face, edge or corner it refused, or
    None.

    A sketch's point on a part's face, or inside the sketch's own shaded area, is as near
    the eye as the face (the picks' depths differ by the float rounding of a far camera):
    which of them FreeCAD's pick finds first depends on the camera and on where in the
    pixel the click lands. The face came first on GitHub's screen (one pixel taller), the
    sketch's own area one pixel beside the point here, a preview hole's rim once a hole was
    there. Hole From Sketch takes points and circles only and refused it: the click picked
    nothing (wave 7, fix-6: replay_manufacture, "Hole: two sketch points picked ([], '')").
    Fusion's pick goes to what the command takes there, as if the refused element were not
    drawn; only at its depth, never through it to something behind."""
    try:
        at = App.Vector(refused["x"], refused["y"], refused["z"])
        look = App.Vector(view.getViewDirection())
        if look.Length < 1e-12:
            return None
        look.normalize()
    except Exception:
        return None
    try:
        diag = _pick_object(refused).Shape.BoundBox.DiagonalLength
    except Exception:
        diag = 100.0
    reach = core.depth_tolerance(diag) + 2.0 * _pixel_mm(view, gl)
    best = {}
    for info in _infos_at(view, gl, pos, radius):
        component = str(info.get("Component", ""))
        if not info.get("Object") or not component.startswith(("Vertex", "Edge")):
            continue
        obj = _pick_object(info)
        if obj is None or obj.TypeId != core.SKETCH_TYPE:
            continue
        try:
            depth = (App.Vector(info["x"], info["y"], info["z"]) - at).dot(look)
        except Exception:
            continue
        if abs(depth) > reach:
            continue  # in front of what was refused or behind it: not on it
        if not _dialog_allows(info):
            continue
        kind = _kind_of_info(info)
        if kind is not None and not filters().allows(kind):
            continue
        best.setdefault(0 if component.startswith("Vertex") else 1, info)
    if not best:
        found = _drawn_on(refused)
        return None if found is None else _element_of(found)
    return _element_of(best[min(best)])


def _drawn_on(refused):
    """The pick of what was drawn in a sketch that shows, in the very place of the corner of a part that the open command
    refused, or None. The pointer meets the part's corner from a few pixels further away than the sketch's point: a click
    there picked nothing, and Hole left a hole out without a word (random part 1000021 of seed 23, 2027-01-01)."""
    if not str(refused.get("Component", "")).startswith("Vertex"):
        return None
    from . import hole, hole_common, stood

    try:
        feature = _pick_object(refused)
        corner = hole_common.global_shape(feature, refused["Component"], copy=False)
        for sketch in feature.Document.findObjects(core.SKETCH_TYPE) if corner is not None else ():
            if hole.is_helper(sketch) or not sketch.ViewObject.isVisible():
                continue
            here, parent = corner, sketch.getParentGeoFeatureGroup()
            place = stood.place_of(parent) if parent is not None else None
            if place is not None and not place.isIdentity():
                here = corner.copy()
                here.transformShape(place.inverse().toMatrix())
            sub = hole.drawn_at(sketch, here)
            info = dict(refused, Object=sketch.Name, Component=sub, ParentObject=None, SubName=sub)
            if sub is not None and _dialog_allows(info):
                return info
    except Exception as exc:
        warn("a sketch's point under the part's corner: %s" % exc)
    return None


def _in_dialog():
    """A command is open (not the Sketcher's own task panel)."""
    try:
        from . import marking_menu

        return marking_menu._dialog_open()
    except Exception:
        try:
            return bool(Gui.Control.activeDialog())
        except Exception:
            return False


def _in_edit():
    """Something is in FreeCAD's edit mode (a sketch, a datum, a transform): FreeCAD or
    the Sketcher handles the mouse then, not Fission 180's selection."""
    try:
        gdoc = Gui.ActiveDocument
        if gdoc is not None and gdoc.getInEdit() is not None:
            return True
        from . import sketch_mode

        return sketch_mode.sketch_edited_anywhere()
    except Exception:
        return False


def _grabbed(view):
    """A Coin dragger (an arrow handle) holds the mouse, or one of Fission 180's own handles
    was pressed and is being dragged (Move's triad, the Insert Mesh manipulator, Scale's
    arrows, Revolve's angle handle...: handles3d.dragging), or was just used: the drag is
    theirs, not a box, and a long press on it is not Select Other."""
    try:
        from . import handles3d

        if handles3d.dragging() or handles3d.just_used():
            return True
    except Exception:
        pass
    try:
        from pivy import coin  # noqa: F401  (the event manager needs pivy loaded)

        action = view.getViewer().getSoEventManager().getHandleEventAction()
        return action.getGrabber() is not None
    except Exception:
        return False


HANDLE_MARGIN = 10.0  # pixels around a handle's drawn width that still count as the handle


def _handle_under(gl, pos):
    """One of the open dialog's drag handles (an arrow, an angle disc, a point handle) is
    under widget pixel `pos`: a press there is the start of its drag, never of a box.
    Decided at the press from the handles' own screen extents (every handle carries a
    value box that records where the handle is drawn, taskui.BoxCarrier): a dialog may
    replace its arrow while the drag runs (the preview recomputes), and then nothing
    holds the event grab any more although the person is still dragging; a Coin pick from
    Python was not dependable either."""
    try:
        from . import arrow_box_core, taskui

        point = (float(pos.x()), float(pos.y()))

        def near(pixels):
            if pixels is None:
                return False
            tail, tip, radius = pixels
            return (
                arrow_box_core._segment_point(tail, tip, point) <= max(radius, 0.0) + HANDLE_MARGIN
            )

        panel = taskui.current()
        boxes = getattr(getattr(panel, "value_boxes", None), "boxes", None) if panel else None
        for box in list((boxes or {}).values()):
            try:
                if near(box.handle_pixels):
                    return True
            except RuntimeError:
                continue
        # A handle without a value box (Draft's angle disc...) is a handle all the same.
        for handle in taskui.live_handles():
            if near(taskui.handle_pixels(handle, gl)):
                return True
    except Exception as exc:
        warn("selection: %s" % exc)
    return False


def _tell(msg):
    now = time.time()
    if now - _state["told"] < TELL_GAP_S:
        return
    _state["told"] = now
    try:
        from . import commands

        commands.tell(msg)
    except Exception:
        log(msg)


# -- the box over the view ------------------------------------------------------------------------


def _colour(rgba):
    return QtGui.QColor.fromRgbF(*rgba)


class RubberBand(QtWidgets.QWidget):
    """The window (solid, blue) or crossing (dashed, green) box drawn over the 3D view
    while the left button is down. A child of the view's drawing area, never in the way
    of the mouse."""

    def __init__(self, gl):
        super().__init__(gl)
        self.setObjectName(BAND_NAME)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)
        self.setAttribute(QtCore.Qt.WA_NoSystemBackground, True)
        self.setAutoFillBackground(False)
        self.setFocusPolicy(QtCore.Qt.NoFocus)
        self.points = []  # Qt widget pixels: 2 for a rectangle, more for a lasso
        self.crossing = False
        self.lasso = False
        self.hide()

    def start(self, pos):
        self.points = [QtCore.QPointF(pos)]
        self.crossing = False
        parent = self.parentWidget()
        if parent is not None:
            self.setGeometry(parent.rect())
        self.raise_()
        self.show()

    def follow(self, pos, crossing, lasso):
        self.crossing = bool(crossing)
        self.lasso = bool(lasso)
        if lasso:
            self.points.append(QtCore.QPointF(pos))
        else:
            self.points = self.points[:1] + [QtCore.QPointF(pos)]
        self.update()

    def stop(self):
        self.hide()
        self.points = []

    def shape(self):
        """The polygon as plain (x, y) widget pixels (what gets tested against the model)."""
        if not self.points:
            return []
        if self.lasso:
            pts = [(p.x(), p.y()) for p in self.points]
            return core.simplify_lasso(pts)
        a, b = self.points[0], self.points[-1]
        return core.rect_polygon(a.x(), a.y(), b.x(), b.y())

    def paintEvent(self, event):
        try:
            pts = self.shape()
            if len(pts) < 2:
                return
            painter = QtGui.QPainter(self)
            painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
            line = core.CROSSING_LINE if self.crossing else core.WINDOW_LINE
            fill = core.CROSSING_FILL if self.crossing else core.WINDOW_FILL
            pen = QtGui.QPen(_colour(line), 1.5)
            if self.crossing:
                pen.setDashPattern(list(core.CROSSING_DASH))
            painter.setPen(pen)
            painter.setBrush(QtGui.QBrush(_colour(fill)))
            polygon = QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in pts])
            painter.drawPolygon(polygon)
        except Exception as exc:
            warn("selection box: %s" % exc)


def band_of(gl):
    """The box widget of a view's drawing area, made the first time it is needed."""
    band = gl.findChild(QtWidgets.QWidget, BAND_NAME)
    if band is None:
        band = RubberBand(gl)
    return band


# -- what a box takes -----------------------------------------------------------------------------


class _Element:
    """One thing a box can select: how to select it and where it is on the screen."""

    __slots__ = (
        "doc",
        "obj",
        "sub",
        "feature",
        "short",
        "kind",
        "points",
        "segments",
        "outline",
        "samples",
        "faces",
    )

    def __init__(self, doc, obj, sub, feature, short, kind):
        self.doc, self.obj, self.sub = doc, obj, sub
        self.feature, self.short, self.kind = feature, short, kind
        self.points, self.segments, self.outline, self.samples = [], [], None, []
        self.faces = None  # faces whose sample points are worked out when asked (samples None)

    def sample_points(self):
        """The points the visibility test looks at, in order. A face's are worked out the first
        time they are asked: a box made them for every face of the design before its box test,
        though only the faces it takes are looked at, and only without Select Through or inside
        a dialog (290 ms of a 780 ms box on a part of 486 faces). A body's come face by face, in
        face order, so the test stops working them out at the first point that shows."""
        if self.samples is not None:
            return self.samples
        if len(self.faces) == 1:
            self.samples = _face_samples(self.faces[0])
            return self.samples
        return (point for face in self.faces for point in _face_samples(face))

    def key(self):
        return (self.feature.Name if self.feature is not None else self.obj, self.short)

    def is_selected(self):
        try:
            if self.short:
                return bool(Gui.Selection.isSelected(self.feature, self.short))
            if self.sub:  # a body inside a component, selected through its path
                for sel in Gui.Selection.getSelectionEx(self.doc, 0):
                    if sel.ObjectName == self.obj and self.sub in sel.SubElementNames:
                        return True
                return False
            return bool(Gui.Selection.isSelected(self.feature))
        except Exception:
            return False


def _project(view):
    """A function 3D point -> (x, y) Coin pixels for this view."""

    def to_screen(p):
        x, y = view.getPointOnViewport(App.Vector(p))
        return float(x), float(y)

    return to_screen


def _edge_points(edge):
    try:
        if edge_kind.is_line(edge):  # (never raises: a degenerated or unnamed curve is no line)
            return [edge.Vertexes[0].Point, edge.Vertexes[-1].Point]
        return edge.discretize(Number=core.FACE_SAMPLES)
    except Exception:
        try:
            return [v.Point for v in edge.Vertexes]
        except Exception:
            return []


def _polyline(points):
    return [(points[i], points[i + 1]) for i in range(len(points) - 1)]


def _face_geometry(face, to_screen):
    """points, segments, outline (the outer wire) of a face on screen (its sample points for
    the visibility test: _face_samples, when they are asked)."""
    points, segments, outline = [], [], []
    try:
        wires = face.Wires
        outer = face.OuterWire
    except Exception:
        wires, outer = [], None
    for wire in wires:
        try:
            edges = wire.OrderedEdges
        except Exception:
            edges = wire.Edges
        for edge in edges:
            screen = [to_screen(p) for p in _edge_points(edge)]
            points.extend(screen)
            segments.extend(_polyline(screen))
            if outer is not None and wire.isSame(outer):
                outline.extend(screen)
    return points, segments, outline


def _face_samples(face):
    """Sample points on a face for the visibility test (its middle, the middle of its
    parameters, else its first vertex)."""
    samples = []
    try:
        com = face.CenterOfMass
        if face.isInside(com, 1e-6, True):
            samples.append(com)
    except Exception:
        pass
    try:
        u0, u1, v0, v1 = face.ParameterRange
        mid = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        if face.isInside(mid, 1e-6, True):
            samples.append(mid)
    except Exception:
        pass
    if not samples:
        try:
            samples.append(face.Vertexes[0].Point)
        except Exception:
            pass
    return samples


def _placed(obj, shape):
    """The shape where the design shows it: a body's Shape has the body's own place, not that
    of the component it is in (a box round a part of a moved component missed it, and took
    it where the part would be without the move: found 2026-12-22)."""
    try:
        parent = obj.getParentGeoFeatureGroup()
        place = parent.getGlobalPlacement() if parent is not None else None
        if place is None or place.isIdentity():
            return shape
        return shape.transformed(place.toMatrix())
    except Exception:
        return shape


def _box_path(obj):
    """(object to select by, path down to `obj`): itself, or for a thing inside a component the
    top component and the way down ("Body001."), so that the 3D view lights it there."""
    from . import components

    try:
        if components.container_of(obj) is not None:
            _obj, root, sub = _whole_target(obj)
            return root.Name, sub
    except Exception:
        pass
    return obj.Name, ""


def _candidates(doc):
    """[(object to select by, feature with the shape, shape, selection path prefix)] of the
    visible things a box can take: bodies (their Tip's shape), loose Part features,
    sketches that are not being edited."""
    found = []
    try:
        objects = list(doc.Objects)
    except Exception:
        return found
    from . import bodies, body_visibility

    for obj in objects:
        try:
            if obj.TypeId == core.BODY_TYPE:
                tip = obj.Tip
                # by its solid: a body kept on only to draw a sketch of it (a hidden body, a
                # body a Combine used up) is not taken by a box, even with Select Through
                if tip is None or not body_visibility.body_shown(obj):
                    continue
                if bodies.hidden_by_component(obj):
                    continue
                shape = obj.Shape
                if shape.isNull():
                    continue
                found.append((obj, tip, shape, tip.Name + "."))
            elif obj.TypeId == core.SKETCH_TYPE:
                if not obj.ViewObject.Visibility or _is_edited(obj):
                    continue
                if bodies.hidden_by_component(obj):
                    continue
                shape = obj.Shape
                if shape.isNull():
                    continue
                found.append((obj, obj, shape, ""))
            elif obj.TypeId.startswith("Part::") and "Shape" in obj.PropertiesList:
                # (in a component too: the parts of an imported assembly; a step of a body
                # comes with its body)
                parent = obj.getParentGeoFeatureGroup()
                if parent is not None and parent.TypeId != "App::Part":
                    continue
                if not bodies.on_screen(obj):
                    continue
                if obj.TypeId in core.WORK_TYPES or getattr(obj, "Fission180Type", ""):
                    continue
                shape = obj.Shape
                if shape.isNull() or not (shape.Faces or shape.Edges):
                    continue
                found.append((obj, obj, shape, ""))
        except Exception:
            continue
    return found


def _camera_matrix(view):
    """(the camera's matrix, width, height) of what the view shows, as FreeCAD's
    getPointOnViewport uses them."""
    region = view.getViewer().getSoRenderManager().getViewportRegion()
    volume = view.getCameraNode().getViewVolume(region.getViewportAspectRatio())
    size = region.getViewportSizePixels().getValue()
    return [list(row) for row in volume.getMatrix().getValue()], size[0], size[1]


def _mesh_elements(doc, view, to_screen, poly, crossing):
    """The mesh bodies that show and that the box takes, each one whole (a click takes one
    whole too), as Fusion's box takes them like other bodies (a box round one took
    nothing until 2026-12-22)."""
    from . import display_ui, mesh, mesh_fast
    from . import mesh_fast_core as fast

    found = []
    if not display_ui.kind_shown("Mesh Bodies"):  # no-tr
        return found  # (the Display menu hides them all)
    camera = None
    for obj in mesh.mesh_bodies(doc, include_hidden=False):
        try:
            if not _shown_in_view(doc, obj) or not _mesh_allowed(obj):
                continue
            numbers = mesh_fast.arrays(obj)
            if numbers is None or not len(numbers[1]):
                continue
            points, faces = numbers
            place = mesh.global_placement(obj)
            if camera is None:
                camera = _camera_matrix(view)
            a = place.toMatrix().A
            matrix = [  # the body's placement, then the camera
                [sum(a[4 * k + i] * camera[0][k][j] for k in range(4)) for j in range(4)]
                for i in range(4)
            ]
            some = points[faces[:: max(1, len(faces) // 60)]].mean(axis=1).tolist()
            samples = [place.multVec(App.Vector(*p)) for p in some]
            there, here = to_screen(samples[0]), fast.on_screen(some[:1], matrix, *camera[1:])[0]
            if max(abs(there[0] - here[0]), abs(there[1] - here[1])) > 1.5:
                warn("selection box: %s is not where it was expected" % obj.Label)
                continue
            # most often the box round the body tells; millions of points need no look then
            taken = fast.boxed_early(
                fast.on_screen(fast.corners(points), matrix, *camera[1:]), poly
            )
            if taken is None:
                screen = fast.on_screen(points, matrix, *camera[1:])
                taken = fast.boxed(screen, faces, poly, crossing)
            if not taken:
                continue
            el = _Element(doc.Name, obj.Name, "", obj, "", "bodies")
            el.samples = samples  # (seen if any of these shows)
            found.append(el)
        except Exception as exc:
            warn("selection box: %s: %s" % (obj.Label, exc))
    return found


def _mesh_allowed(obj):
    return _dialog_allows({"Document": obj.Document.Name, "Object": obj.Name, "Component": ""})


WORK_BOX_TYPES = (
    "App::Plane",
    "App::Line",
    "App::Point",
    "PartDesign::Plane",
    "PartDesign::Line",
    "PartDesign::Point",
    "Part::DatumPlane",
    "Part::DatumLine",
    "Part::DatumPoint",
)


def _shown_in_view(doc, obj):
    """The object is drawn: its own eye and those of the containers it sits in (an origin
    plane shows only while its origin does, a datum plane only with its body)."""
    try:
        if not obj.ViewObject.Visibility:
            return False
        for parent, sub in obj.Parents or [(None, "")]:
            chain = [parent] if parent is not None else []
            for name in [n for n in sub.split(".")[:-2] if n]:
                found = doc.getObject(name)
                if found is not None:
                    chain.append(found)
            if all(c.ViewObject is None or c.ViewObject.Visibility for c in chain):
                return True
        return False
    except Exception:
        return False


def _work_elements(doc, to_screen):
    """The construction planes, axes and points that are shown, as box elements: the
    corners of what the view draws of them (its bounding box), whole objects selected by
    their path (Body, "Origin.XY_Plane.") the way a click on one selects it."""
    found = []
    try:
        objects = list(doc.Objects)
    except Exception:
        return found
    shut = set()  # what sits in an origin that is not shown (six things for each body and component)
    for obj in objects:
        if obj.TypeId == "App::Origin":
            try:
                if not obj.ViewObject.Visibility:
                    shut.update(inner.Name for inner in obj.OriginFeatures)
            except Exception:
                pass
    for obj in objects:
        try:
            if obj.TypeId not in WORK_BOX_TYPES or obj.ViewObject is None:
                continue
            if obj.Name in shut or not _shown_in_view(doc, obj):
                continue
            box = obj.ViewObject.getBoundingBox()
            if not box.isValid():
                continue
            parents = obj.Parents or []
            holder, sub = (parents[0][0].Name, parents[0][1]) if parents else (obj.Name, "")
            el = _Element(doc.Name, holder, sub, obj, "", "work_geometry")
            corners = []
            for x in (box.XMin, box.XMax):
                for y in (box.YMin, box.YMax):
                    for z in (box.ZMin, box.ZMax):
                        corners.append((x, y, z))
            corners = sorted(set(corners))
            if obj.TypeId == "App::Plane" and getattr(obj, "Role", ""):
                corners = _origin_plane_corners(obj, corners)
            el.points = [to_screen(App.Vector(*c)) for c in corners]
            if "Plane" in obj.TypeId and len(corners) == 4:
                # the drawn square, in order round it (its outline makes a box inside it
                # a crossing pick)
                ring = _ring(corners)
                screen = [to_screen(App.Vector(*p)) for p in ring + ring[:1]]
                el.segments = _polyline(screen)
                el.outline = screen[:-1]
            elif len(el.points) >= 2:
                el.segments = _polyline(el.points)
            el.samples = [box.Center]
            found.append(el)
        except Exception:
            continue
    return found


def _origin_plane_corners(obj, corners):
    """The square an origin plane shows at rest. FreeCAD draws it as a square in the
    plane's first quadrant, set off from the origin (ViewProviderPlane::updatePlaneSize:
    corners at 8 and DatumPlaneSize), and as the whole square round the origin while it is
    lit up or selected: a box drag that passes over it lights it up, so the square is taken
    as it was before."""
    params = App.ParamGet("User parameter:BaseApp/Preferences/View")
    size = params.GetFloat("DatumPlaneSize", 62.0) * params.GetFloat("DatumScale", 100.0) / 100.0
    k = 8.0 / size if size > 8.0 else 0.0
    place = obj.getGlobalPlacement()
    inverse = place.inverse()
    local = [inverse.multVec(App.Vector(*c)) for c in corners]
    reach = max(max(abs(p.x), abs(p.y)) for p in local)
    rest = [(k * reach, k * reach), (reach, k * reach), (reach, reach), (k * reach, reach)]
    out = [place.multVec(App.Vector(x, y, 0)) for x, y in rest]
    return sorted((p.x, p.y, p.z) for p in out)


def _ring(corners):
    """The four corners of a rectangle in order round it: the corner across from the
    first is the one farthest from it."""

    def dist(p, q):
        return sum((p[i] - q[i]) ** 2 for i in range(3))

    first, others = corners[0], list(corners[1:])
    far = max(others, key=lambda q: dist(first, q))
    others.remove(far)
    return [first, others[0], far, others[1]]


def _is_edited(obj):
    try:
        edit = Gui.getDocument(obj.Document.Name).getInEdit()
        return edit is not None and edit.Object is not None and edit.Object.Name == obj.Name
    except Exception:
        return False


def _part_in_box(shape, to_screen, poly):
    """(wholly outside the drawn box, wholly inside it): told from the corners of the shape's
    own box, a hundredth larger (a shape on the screen is boxed by its display mesh, a
    little short of a round side)."""
    box = shape.BoundBox
    grow = 0.01 * box.DiagonalLength
    corners = [
        to_screen(App.Vector(x, y, z))
        for x in (box.XMin - grow, box.XMax + grow)
        for y in (box.YMin - grow, box.YMax + grow)
        for z in (box.ZMin - grow, box.ZMax + grow)
    ]
    if core.quick_reject(corners, poly):
        return True, False
    # (a lasso may cut through between corners that are all inside: rectangles only)
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    if len(poly) != 4 or not all(
        x in (min(xs), max(xs)) and y in (min(ys), max(ys)) for x, y in poly
    ):
        return False, False
    return False, all(
        min(xs) < x < max(xs) and min(ys) < y < max(ys) for x, y in corners
    )


class _Sorter:
    """Which faces and edges of a part lie wholly outside or wholly inside the drawn box, told from the boxes
    round them, all at once: only those at the box's own sides need their outlines worked out (a box over a
    part of a big assembly followed the outline of every face of each part it touched, seconds,
    2026-12-28)."""

    OUTSIDE, INSIDE, LOOK = -1, 1, 0

    def __init__(self, view, to_screen, poly):
        self.view, self.to_screen, self.poly = view, to_screen, poly
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        self.low, self.high = (min(xs), min(ys)), (max(xs), max(ys))
        # (a lasso may cut through between corners that are all inside: rectangles only)
        self.square = len(poly) == 4 and all(
            x in (self.low[0], self.high[0]) and y in (self.low[1], self.high[1]) for x, y in poly
        )
        self.camera = None

    def of(self, parts):
        """One of the three for each of the shapes."""
        import numpy as np

        from . import mesh_fast_core as fast

        look = [self.LOOK] * len(parts)
        if not parts:
            return look
        try:
            if self.camera is None:
                self.camera = _camera_matrix(self.view)
            boxes = [part.BoundBox for part in parts]
            ends = np.array([(b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax) for b in boxes])
            # (a hundredth larger, as _part_in_box)
            grow = 0.01 * np.linalg.norm(ends[:, 3:] - ends[:, :3], axis=1)[:, None] + 1e-6
            ends[:, :3] -= grow
            ends[:, 3:] += grow
            corners = np.stack([ends[:, [i, 1 + j, 2 + k]] for i in (0, 3) for j in (0, 3) for k in (0, 3)], axis=1)
            at = fast.on_screen(corners.reshape(-1, 3), *self.camera).reshape(len(parts), 8, 2)
            there = self.to_screen(corners[0, 0])
            if not np.abs(at[0, 0] - there).max() <= 1.5:
                return look  # (not where the view has it, or behind the eye)
            least, most = at.min(axis=1), at.max(axis=1)
            # (a pixel to spare: FreeCAD tells a place on the screen in whole pixels)
            low, high = np.array(self.low), np.array(self.high)
            outside = ((most < low - 1.0) | (least > high + 1.0)).any(axis=1)
            inside = ((least > low + 1.0) & (most < high - 1.0)).all(axis=1) & self.square
        except Exception:
            return look
        return np.where(outside, self.OUTSIDE, np.where(inside, self.INSIDE, self.LOOK)).tolist()


# FreeCAD looks through all that is selected for each thing added to it, so the time grows with the
# square of their number: 1,900 faces and edges take half a second, 7,000 took 8 s and the 27,000
# of 1,500 parts nearly five minutes, with the window frozen.
MANY = 4000


def _too_many(wholes, filters_, in_dialog, others=0):
    """Should the parts wholly in the box be taken as whole bodies, instead of by more than MANY
    faces and edges (with the `others` taken of parts that the box cuts)? Only for several parts, with the Bodies, Faces and Edges filters all on,
    and not for a command's box: that one asked for faces or edges."""
    if in_dialog or len(wholes) < 2:
        return False
    if not all(filters_.allows(kind) for kind in ("bodies", "faces", "edges")):
        return False
    count = sum(
        shape.countElement("Face") + shape.countElement("Edge") for _o, _f, shape, _p in wholes
    )
    return count + others > MANY


def _whole_part(held, feature, shape, prefix, kinds):
    """The elements of a part that lies wholly in the box: every one of the kinds asked for.
    held: (the part, what it is selected by, the path down to it: _box_path)."""
    obj, root, path = held
    doc_name = obj.Document.Name
    if "bodies" in kinds:
        el = _Element(doc_name, root, path, obj, "", "bodies")
        el.faces, el.samples = list(shape.Faces), None
        return [el]
    out = []
    if "faces" in kinds:
        for i, face in enumerate(shape.Faces, start=1):
            el = _Element(doc_name, root, "%sFace%d" % (prefix, i), feature, "Face%d" % i, "faces")
            el.faces, el.samples = [face], None
            out.append(el)
    if "edges" in kinds:
        from . import seam_edges

        seams = seam_edges.hidden_of(feature)  # no edge in Fusion, not drawn
        for i in range(1, shape.countElement("Edge") + 1):
            if i not in seams:
                short = "Edge%d" % i
                out.append(_Element(doc_name, root, prefix + short, feature, short, "edges"))
    if "vertices" in kinds:
        for i in range(1, shape.countElement("Vertex") + 1):
            short = "Vertex%d" % i
            out.append(_Element(doc_name, root, prefix + short, feature, short, "vertices"))
    return out


def _elements_in(view, gl, polygon_qt, crossing, filters_, in_dialog=False):
    """The elements a box takes: those of the kinds the filters allow that the box
    encloses (window) or touches (crossing), and, without Select Through, only the ones
    the view actually shows."""
    doc = App.ActiveDocument
    if doc is None or len(polygon_qt) < 3:
        return []
    ratio = gl.devicePixelRatioF()
    height = gl.height()
    poly = [(x * ratio, (height - y) * ratio) for x, y in polygon_qt]
    box_mode = "crossing" if crossing else "window"
    kinds = core.box_kinds(filters_)
    if "components" in kinds:
        bodies = core.Filters([k for k in core.KINDS if k != "bodies"], filters_.select_through)
        return _components_of(_elements_in(view, gl, polygon_qt, crossing, bodies), not crossing)
    to_screen = _project(view)
    found = []
    started = time.perf_counter()
    taken = []
    wholes = []
    sorter = _Sorter(view, to_screen, poly)
    through = filters_.select_through
    for obj, feature, shape, prefix in _candidates(doc):
        shape = _placed(obj, shape)
        is_sketch = obj.TypeId == core.SKETCH_TYPE
        doc_name = obj.Document.Name
        # The part's own box first: in an assembly most parts lie wholly outside the box, or
        # wholly inside it, and then not a line of them need be worked out.
        apart, inside = _part_in_box(shape, to_screen, poly)
        if apart:
            continue
        root, path = _box_path(obj)
        prefix = path + prefix
        if inside and filters_.select_through and not is_sketch:
            wholes.append(((obj, root, path), feature, shape, prefix))
            continue
        if is_sketch:
            if "sketch_curves" not in kinds:
                continue
            for i, edge in enumerate(shape.Edges, start=1):
                short = "Edge%d" % i
                el = _Element(doc_name, root, path + short, obj, short, "sketch_curves")
                el.points = [to_screen(p) for p in _edge_points(edge)]
                el.segments = _polyline(el.points)
                el.samples = [edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)]
                found.append(el)
            continue
        if "bodies" in kinds:
            el = _Element(doc_name, root, path, obj, "", "bodies")
            el.points = [to_screen(v.Point) for v in shape.Vertexes]
            faces = []
            el.faces, el.samples = [], None  # (their samples when asked: sample_points)
            for face in shape.Faces:
                pts, segs, outline = _face_geometry(face, to_screen)
                faces.append((pts, segs, outline))
                el.segments.extend(segs)
                el.faces.append(face)
            el.outline = faces  # every face's outline: the box inside any of them touches
            found.append(el)
            continue
        if "faces" in kinds:
            faces = shape.Faces
            for i, (face, where) in enumerate(zip(faces, sorter.of(faces)), start=1):
                if where == sorter.OUTSIDE:
                    continue
                short = "Face%d" % i
                el = _Element(doc_name, root, prefix + short, feature, short, "faces")
                if where == sorter.INSIDE:
                    el.points = None  # (taken, whatever its outline)
                else:
                    el.points, el.segments, el.outline = _face_geometry(face, to_screen)
                el.faces, el.samples = [face], None  # (its samples when asked: sample_points)
                found.append(el)
        if "edges" in kinds:
            from . import seam_edges

            seams = seam_edges.hidden_of(feature)  # no edge in Fusion, not drawn
            edges = shape.Edges
            for i, (edge, where) in enumerate(zip(edges, sorter.of(edges)), start=1):
                if i in seams or where == sorter.OUTSIDE:
                    continue
                short = "Edge%d" % i
                el = _Element(doc_name, root, prefix + short, feature, short, "edges")
                found.append(el)
                if where == sorter.INSIDE:
                    el.points = None
                    if through:
                        continue  # (nobody asks whether it shows)
                else:
                    el.points = [to_screen(p) for p in _edge_points(edge)]
                    el.segments = _polyline(el.points)
                try:
                    el.samples = [edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)]
                except Exception:
                    el.samples = [edge.Vertexes[0].Point]
        if "vertices" in kinds:
            for i, vertex in enumerate(shape.Vertexes, start=1):
                short = "Vertex%d" % i
                el = _Element(doc_name, root, prefix + short, feature, short, "vertices")
                el.points = [to_screen(vertex.Point)]
                el.samples = [vertex.Point]
                found.append(el)
    if "work_geometry" in kinds:
        found.extend(_work_elements(doc, to_screen))
    for el in found:
        if el.points is None:  # (wholly in the box: _Sorter)
            taken.append(el)
            continue
        if core.quick_reject(el.points, poly):
            continue
        if el.kind == "bodies":
            if box_mode == "window":
                hit = core.element_selected(el.points, el.segments, poly, "window")
            else:
                hit = any(
                    core.element_selected(pts, segs, poly, "crossing", outline)
                    for pts, segs, outline in el.outline
                )
        else:
            hit = core.element_selected(el.points, el.segments, poly, box_mode, el.outline)
        if hit:
            taken.append(el)
    others, taken = taken, []
    as_bodies = _too_many(wholes, filters_, in_dialog, len(others))
    for part in wholes:
        taken += _whole_part(*part, {"bodies"} if as_bodies else kinds)
    if as_bodies:
        _tell(
            trn(
                "{n} part selected as whole body: it has too many faces and edges to select one by one. For it, switch off Bodies in the Selection Filter.",
                "{n} parts selected as whole bodies: they have too many faces and edges to select one by one. For those, switch off Bodies in the Selection Filter.",
                len(wholes),
            )
        )
    taken += others
    if filters_.allows("bodies"):
        taken += _mesh_elements(doc, view, to_screen, poly, crossing)
    if not filters_.select_through and taken:
        # (planes and axes are drawn see-through: one that shows can be boxed: Guess)
        per_box = {}
        seen = _seen(doc, view, gl, taken, per_box)
        taken = [
            el
            for el, shows in zip(taken, seen)
            if el.kind == "work_geometry"
            or (_is_visible(view, gl, el, to_screen, per_box) if shows is None else shows)
        ]
    spent = time.perf_counter() - started
    if spent > 0.5:
        log("box selection took %.1f s on %d elements" % (spent, len(found)))
    return taken


def _pixel_mm(view, gl):
    """How many model units one screen pixel spans (at the view's focal plane)."""
    try:
        x, y = int(gl.width() / 2), int(gl.height() / 2)
        a = App.Vector(view.getPoint(x, y))
        b = App.Vector(view.getPoint(x + 1, y))
        return max(0.0, (a - b).Length)
    except Exception:
        return 0.0


FEW = 40  # places the 3D view itself is asked about without a second thought
MESHED = 0.5  # mm: how far from a part its triangles may be, at most


def _seen(doc, view, gl, elements, per_box):
    """For each element: True (it shows), False (it is behind something), None (ask the view:
    _is_visible). Told from the triangles of all the parts that show, in one go: a pick in the 3D view
    looks at the whole design and takes milliseconds, and a box takes thousands of things."""
    answer = [None] * len(elements)
    single = [i for i, el in enumerate(elements) if el.kind in ("faces", "edges", "vertices")]
    if len(single) < FEW:
        return answer
    try:
        import numpy as np
        import Part

        from . import mesh, mesh_fast_core, section_ui, sight_core

        if section_ui.visible_sections(doc):
            return answer  # (what is cut away hides nothing: the view knows)
        points, owner = [], []
        for i in single:
            for point in elements[i].sample_points():
                points.append(tuple(point))
                owner.append(i)
        eye = view.getCameraNode()
        at = np.array(eye.position.getValue().getValue(), dtype=float)
        look = np.array(tuple(view.getViewDirection()), dtype=float)
        look /= np.linalg.norm(look)
        matrix, width, height = _camera_matrix(view)
        perspective = "Perspective" in eye.getTypeId().getName().getString()
        corners, off, sure = [], [], not mesh.mesh_bodies(doc, include_hidden=False)
        for obj, _feature, shape, _prefix in _candidates(doc):
            if obj.TypeId == core.SKETCH_TYPE:
                continue
            places, faces = _placed(obj, shape).tessellate(MESHED)  # (what is drawn already, when that is finer)
            if faces:
                corners.append(np.array([tuple(p) for p in places], dtype=float)[np.array(faces)])
                # how far from the part itself its triangles may be: nothing where all is flat
                round_ = any(not isinstance(face.Surface, Part.Plane) for face in shape.Faces)
                off.append(np.full(len(faces), min(MESHED, 0.005 * shape.BoundBox.DiagonalLength) if round_ else 0.0))
        corners = np.concatenate(corners) if corners else np.zeros((0, 3, 3))
        off = np.concatenate(off) if off else np.zeros(0)
        corner_far = (corners - at) @ look
        if perspective:
            ahead = (corner_far > 1e-6).all(axis=1)
            # (one that reaches behind the eye is left out: what seems to show is then asked of the view)
            sure = sure and not ((corner_far > 1e-6).any(axis=1) & ~ahead).any()
            corners, corner_far, off = corners[ahead], corner_far[ahead], off[ahead]
        points = np.array(points, dtype=float).reshape(-1, 3)
        far = (points - at) @ look
        spots = mesh_fast_core.on_screen(points, matrix, width, height)
        on_view = np.isfinite(spots).all(axis=1) & (spots >= 0).all(axis=1) & (spots < (width, height)).all(axis=1)
        front = np.full(len(points), -np.inf)
        at_least = front.copy()  # (the triangles as far back as the parts themselves can be)
        flat = mesh_fast_core.on_screen(corners.reshape(-1, 3), matrix, width, height).reshape(-1, 3, 2)
        front[on_view] = sight_core.nearest(spots[on_view], flat, corner_far, perspective)
        at_least[on_view] = sight_core.nearest(spots[on_view], flat, corner_far + off[:, None], perspective)
        shows, hidden = set(), {}
        for i, here, first, last in zip(owner, far.tolist(), front.tolist(), at_least.tolist()):
            tol = _depth_tol(elements[i], per_box)
            if first >= here - tol:
                shows.add(i)
            hidden[i] = hidden.get(i, True) and last < here - tol
        for i in single:
            if i in shows:
                answer[i] = True if sure else None
            elif hidden.get(i):
                answer[i] = False
    except Exception as exc:
        warn("selection box: what shows is asked of the view: %s" % exc)
        return [None] * len(elements)
    return answer


def _depth_tol(el, per_box):
    """core.depth_tolerance of the element's part, read once for the elements of one box."""
    feature = getattr(el.feature, "Name", None)
    tol = per_box.get(("tol", feature)) if feature is not None else None
    if tol is None:
        try:
            diag = el.feature.Shape.BoundBox.DiagonalLength
        except Exception:
            diag = 100.0
        tol = core.depth_tolerance(diag)
        if feature is not None:
            per_box[("tol", feature)] = tol
    return tol


def _is_visible(view, gl, el, to_screen, per_box=None):
    """Without Select Through: the element shows at one of its sample points (the pick
    there lands on it, not on something in front of it).

    "In front" is measured along the line of sight: a sketch curve lying on a face is
    seen, though the pick at its pixel may land on the face a pixel's width beside the
    curve's own point (graphics drivers break that depth tie differently).

    per_box: a dict kept for the elements of one box (the view does not change meanwhile):
    the line of sight, a pixel's size and each part's depth tolerance are read once."""
    per_box = {} if per_box is None else per_box
    tol = _depth_tol(el, per_box)
    if "look" not in per_box:
        try:
            look = App.Vector(view.getViewDirection())
            look = App.Vector(look).normalize() if look.Length > 1e-12 else None
        except Exception:
            look = None
        per_box["look"] = look
        per_box["slack"] = 2.0 * _pixel_mm(view, gl)
        per_box["ratio"] = gl.devicePixelRatioF()
    look, slack, ratio = per_box["look"], per_box["slack"], per_box["ratio"]
    for point in el.sample_points():
        x, y = to_screen(point)
        if not (0 <= x < gl.width() * ratio and 0 <= y < gl.height() * ratio):
            continue
        try:
            info = view.getObjectInfo((int(round(x)), int(round(y))))
        except Exception:
            info = None
        if not info:
            continue
        if info.get("Object") == el.feature.Name and info.get("Component") == el.short:
            return True
        picked = App.Vector(info["x"], info["y"], info["z"])
        offset = picked - App.Vector(point)
        if offset.Length <= tol:
            return True
        if look is not None and slack > 0:
            depth = offset.dot(look)  # below zero: what the pick hit is nearer the eye
            beside = (offset - look * depth).Length
            if beside <= slack and depth >= -(tol + slack):
                return True
    return False


def _shown_faces_first(view, gl, elements):
    """The box's elements with the faces the view shows ahead of the hidden ones (the order
    otherwise kept). With Select Through on (Fusion's default) a window inside a command
    also takes faces hidden behind the one the person sees, and a dialog that builds on
    one face (Extrude's profile) takes the first it is given: the window round a box's top
    face in Extrude gave it the hidden back face (wave 7, fix-6; selection_dialogs B).
    Only faces are tested: one pick per sample point, few faces in a window."""
    hidden = []
    shown = []
    to_screen = _project(view)
    per_box = {}
    for el, shows in zip(elements, _seen(App.ActiveDocument, view, gl, elements, per_box)):
        if el.kind == "faces" and shows is None:
            shows = _is_visible(view, gl, el, to_screen, per_box)
        if el.kind == "faces" and not shows:
            hidden.append(el)
        else:
            shown.append(el)
    return shown + hidden


def _apply(elements, plan, doc_name=None, point=None):
    """Select the elements as the plan says; returns [(object name, element)] selected.
    `point`: (x, y, z) the click met the (single) element at, kept with the selection as
    FreeCAD's own click keeps it."""
    picked = []
    if plan == "replace":
        try:
            if doc_name:
                Gui.Selection.clearSelection(doc_name)
            else:
                Gui.Selection.clearSelection()
        except Exception:
            pass
    # (just emptied: asking FreeCAD about each one again cost a quarter of a big box)
    empty = bool(plan == "replace" and doc_name and not Gui.Selection.hasSelection(doc_name))
    for el in elements:
        try:
            selected = not empty and el.is_selected()
            if plan == "toggle" and selected:
                Gui.Selection.removeSelection(el.doc, el.obj, el.sub)
            elif not selected:
                if point is not None:
                    Gui.Selection.addSelection(el.doc, el.obj, el.sub, *point)
                else:
                    Gui.Selection.addSelection(el.doc, el.obj, el.sub)
                picked.append(el.key())
            else:
                picked.append(el.key())
        except Exception as exc:
            warn("selection: %s %s: %s" % (el.obj, el.sub, exc))
    return picked


# -- Select Other ---------------------------------------------------------------------------------


class _Row:
    __slots__ = ("doc", "obj", "sub", "feature", "short", "kind", "label", "icon")

    def __init__(self, doc, obj, sub, feature, short, kind, label, icon):
        self.doc, self.obj, self.sub = doc, obj, sub
        self.feature, self.short, self.kind = feature, short, kind
        self.label, self.icon = label, icon


ROW_ICONS = {
    "faces": "select_face",
    "edges": "select_edge",
    "vertices": "select_vertex",
    "bodies": "select_body",
    "sketch_curves": "select_sketch",
    "sketch_points": "select_sketch",
    "work_geometry": "select_work",
    "joint_origins": "joint_origin",
    "canvases": "canvas",
    "decals": "decal",
}


def _rows_under(view, gl, pos):
    """Everything under the pointer the filters allow, nearest first, then the bodies they
    belong to (Fusion's Parents tab, as rows)."""
    try:
        radius = float(view.getViewer().getPickRadius()) * 2.0
    except Exception:
        radius = 10.0
    infos = _infos_at(view, gl, pos, radius)
    if not infos:
        return []
    cam = None
    try:
        cam_node = view.getCameraNode()
        cam = tuple(cam_node.position.getValue().getValue())
        direction = tuple(view.getViewDirection())
    except Exception:
        direction = None
    items = []
    for info in infos:
        obj = _pick_object(info)
        if obj is None:
            continue
        short = info.get("Component", "")
        kind = core.kind_of(obj.TypeId, short, _in_body(obj), _own_type(obj))
        if not filters().allows(kind):
            continue
        doc_name, obj_name, sub = _pick_target(info)
        owner = _body_of_info(info)
        owner_label = owner.Label if owner is not None else obj.Label
        label = core.row_label(short, owner_label)
        if short.startswith("InternalFace"):
            label = tr("Profile  ·  {sketch}", sketch=obj.Label)
        row = _Row(doc_name, obj_name, sub, obj, short, kind, label, ROW_ICONS.get(kind, "select"))
        items.append(((obj.Name, short), (row, (info["x"], info["y"], info["z"]))))
    items = core.dedupe(items)
    items = _with_adjacent_faces(items)
    payloads = [payload for _, payload in items]
    if cam is not None and direction is not None:
        rows = core.order_front_to_back(payloads, cam, direction)
    else:
        rows = [row for row, _ in payloads]
    parents = []
    if filters().allows("bodies"):
        seen = set()
        for info in infos:
            body = _body_of_info(info)
            if body is None or body.Name in seen:
                continue
            seen.add(body.Name)
            parents.append(
                _Row(
                    body.Document.Name, body.Name, "", body, "", "bodies", body.Label, "select_body"
                )
            )
    if filters().allows("components"):
        seen = set()
        for info in infos:
            found = _component_target(info)
            if found is None or found[0].Name in seen:
                continue
            comp, root, sub = found
            seen.add(comp.Name)
            row = (comp.Document.Name, root.Name, sub, comp, "", "components", comp.Label)
            parents.append(_Row(*row, "new_component"))
    return rows + ([None] + parents if parents else [])


def _with_adjacent_faces(items):
    """An edge under the pointer brings the faces it bounds into the list (the pointer is
    on them too; a ray through the very edge may miss one of them)."""
    extra = []
    keys = {key for key, _ in items}
    beside = {}  # {object: core.FacesBeside}
    for (obj_name, short), (row, point) in items:
        if row.kind != "edges" or not filters().allows("faces"):
            continue
        try:
            if obj_name not in beside:
                beside[obj_name] = core.FacesBeside(row.feature.Shape)
            for face_short in beside[obj_name].of(short):
                if (obj_name, face_short) in keys:
                    continue
                keys.add((obj_name, face_short))
                sub = row.sub[: -len(short)] + face_short if row.sub.endswith(short) else face_short
                owner = row.label.split("\u00b7")[-1].strip() if "\u00b7" in row.label else ""
                face_row = _Row(
                    row.doc,
                    row.obj,
                    sub,
                    row.feature,
                    face_short,
                    "faces",
                    core.row_label(face_short, owner),
                    ROW_ICONS["faces"],
                )
                extra.append(((obj_name, face_short), (face_row, point)))
        except Exception as exc:
            warn("Select Other: %s" % exc)
    return items + extra


class SelectOtherMenu(QtWidgets.QMenu):
    """Fusion's Select Other list: what is under the pointer, front to back. Hovering a
    row shows it on the model; a click selects it (with the modifiers of the press);
    Esc or a click elsewhere closes it."""

    def __init__(self, parent, rows, plan):
        super().__init__(parent)
        from . import ui_icon

        self.setObjectName(MENU_NAME)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, False)
        self.plan = plan
        self.rows = []
        self.chosen = None
        for row in rows:
            if row is None:
                self.addSeparator()
                continue
            # (wave 7, shell) a name with "&" is drawn whole (Qt would drop the &)
            action = self.addAction(ui_icon(row.icon), str(row.label).replace("&", "&&"))
            action.setData(len(self.rows))
            self.rows.append(row)
        self.hovered.connect(self._hover)
        self.triggered.connect(self._pick)
        self.aboutToHide.connect(self._hidden)

    def _row(self, action):
        try:
            index = action.data()
            return self.rows[index] if index is not None else None
        except Exception:
            return None

    def _hover(self, action):
        row = self._row(action)
        if row is None:
            return
        try:
            obj = App.getDocument(row.doc).getObject(row.obj)
            Gui.Selection.setPreselection(obj, row.sub)
        except Exception as exc:
            warn("Select Other: %s" % exc)

    def _pick(self, action):
        row = self._row(action)
        if row is None:
            return
        self.chosen = row
        QtCore.QTimer.singleShot(0, lambda: _select_row(row, self.plan))

    def _hidden(self):
        try:
            Gui.Selection.clearPreselection()
        except Exception:
            pass
        QtCore.QTimer.singleShot(0, lambda: _safely(_end_listed_press))

    def leaveEvent(self, event):
        try:
            Gui.Selection.clearPreselection()
        except Exception:
            pass
        super().leaveEvent(event)


def _end_listed_press():
    """The Select Other list closed: the press it opened on is over. The list opens while
    the button is still held, so a person's release goes to the list (a popup takes the
    mouse), never to the 3D view: FreeCAD's navigation went on thinking the left button was
    held (its pointing hand stayed). FreeCAD gets the release it missed (one that selects
    nothing, as after a box), and the press is forgotten."""
    filt = _state["filter"]
    press = getattr(filt, "press", None) if filt is not None else None
    if press is None or not press.listed:
        return
    filt.press = None
    filt.timer.stop()
    event = QtGui.QMouseEvent(
        QtCore.QEvent.MouseButtonRelease,
        press.pos,
        press.global_pos,
        LEFT,
        QtCore.Qt.NoButton,
        QtCore.Qt.NoModifier,
    )
    filt._release_for_freecad(press.gl, event)
    log("Select Other: the list closed; FreeCAD got the release of its press")


def press_used():
    """Something drawn over the part (an origin square, an axis, a dot of a pattern) took the
    press that is being handled now, on the press itself: that click is over. FreeCAD must not
    also select the part behind it on the release, and holding on opens no Select Other.
    The commands told that second pick by the clock (0.6 or 0.8 s after the press): when what
    the click started took longer (Split Body's preview of a pulley: 3 s), the face behind the
    square came as a second splitting tool, or Select Other opened and swallowed the next click
    (replay_solid_belt_pulley, 2026-12-23). Never raises."""
    try:
        filt = _state["filter"]
        press = getattr(filt, "press", None) if filt is not None else None
        if press is not None:
            press.used = True
            filt.timer.stop()
    except Exception as exc:
        warn("selection: %s" % exc)


def listed_choices():
    """How many rows were chosen in the Select Other list so far: what comes of a press that
    opened the list is the row's element, not what was under the pointer (joints_ui)."""
    return _state.get("choices", 0)


def _select_row(row, plan):
    try:
        _state["choices"] = listed_choices() + 1
        el = _Element(row.doc, row.obj, row.sub, row.feature, row.short, row.kind)
        picked = _apply([el], plan, row.doc)
        _state["last"] = {"kind": "other", "plan": plan, "picked": picked, "row": row.label}
        log("Select Other: %s" % row.label)
    except Exception as exc:
        warn("Select Other: %s" % exc)


def select_other_menu():
    """The open Select Other list (tests), or None."""
    menu = _state["menu"]
    try:
        if menu is not None and menu.isVisible():
            return menu
    except RuntimeError:
        pass
    return None


def _close_menu():
    menu, _state["menu"] = _state["menu"], None
    if menu is not None:
        try:
            menu.close()
            menu.deleteLater()
        except RuntimeError:
            pass


def show_select_other(gl, pos, global_pos, plan, spot=None):
    """Open the Select Other list for widget pixel `pos` of the drawing area `gl`. False
    when nothing is under the pointer. spot: what the press was seen with (pointer.spot():
    the VR pointer's camera; None for the real mouse)."""
    view = _view_for(gl)
    if view is None:
        return False
    with pointer.looking_as(spot):
        rows = _rows_under(view, gl, pos)
    if not rows:
        return False
    _close_menu()
    menu = SelectOtherMenu(gl, rows, plan)
    _state["menu"] = menu
    _state["last"] = {"kind": "other-list", "rows": [r.label for r in rows if r is not None]}
    menu.popup(QtCore.QPoint(global_pos.x() + 2, global_pos.y() + 2))
    return True


# -- the mouse and the keys on the view -----------------------------------------------------------


class _Press:
    """One left-button press being followed."""

    def __init__(self, event, gl):
        self.pos = QtCore.QPointF(event.position())
        self.global_pos = QtCore.QPointF(event.globalPosition())
        # what the position was seen with: the long press picks there later, from a timer
        # (a VR pointer press: its own camera, not the desktop's; the real mouse: None)
        self.spot = pointer.spot()
        self.modifiers = event.modifiers()
        self.time = time.time()
        self.gl = gl
        self.on_handle = False  # the press landed on a drag handle: its drag, not a box
        self.boxing = False  # a box or paint stroke is under way
        self.cancelled = False  # Esc: the release does nothing
        self.listed = False  # the Select Other list opened on this press
        self.used = False  # something drawn over the part took it (press_used)
        self.mode = mode()
        self.painted = set()
        self.cleared = False  # paint: the selection was replaced at the first stroke
        self.in_dialog = _in_dialog()
        self.dragging = None  # joints_drag: the press moves a component (Component Drag)


def _distance(a, b):
    return math.hypot(a.x() - b.x(), a.y() - b.y())


_MOUSE = (
    QtCore.QEvent.MouseButtonPress,
    QtCore.QEvent.MouseButtonDblClick,
    QtCore.QEvent.MouseMove,
    QtCore.QEvent.MouseButtonRelease,
)


def _is_gl(obj):
    try:
        return obj.metaObject().className() == "QOpenGLWidget"
    except Exception:
        return False


def _only_looking():
    """The VIEW workspace shows (view_ui): the design is only looked at, nothing in it is
    picked (the mouse is FreeCAD's navigation alone)."""
    try:
        from . import view_ui

        return view_ui.active()
    except Exception:
        return False


class _ViewFilter(QtCore.QObject):
    def __init__(self):
        super().__init__()
        self.press = None
        self.busy = False
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._long_press)
        self.due, self.looked = 0.0, False  # when it should come (perf_counter), the last part
        self.last_escape = 0.0

    # -- dispatch ------------------------------------------------------------------------
    def eventFilter(self, obj, event):
        try:
            if self.busy or not _state["on"]:
                return False
            kind = event.type()
            if kind == QtCore.QEvent.MouseMove:
                busy.alive()
            if kind == QtCore.QEvent.ShortcutOverride:
                # FreeCAD's own 1 / 2 / 3 (front, top, right view) would take the key as a
                # shortcut before the view ever sees it; Fusion's 1 / 2 / 3 pick the
                # selection mode. Accepted here, the key comes back as a KeyPress below.
                if self._mode_key(event) is not None:
                    event.accept()
                    return True
                return False
            if kind == QtCore.QEvent.KeyPress:
                return self._key(obj, event)
            if kind == QtCore.QEvent.Leave:
                if _state["lit"] is not None and _is_gl(obj):
                    put_out_lit()  # the pointer left the view: the whole body goes dark
                return False
            if kind in _MOUSE and not _is_gl(obj):
                return False  # an event Quarter ignored, handed on to the viewer widget
            if kind in _MOUSE and _only_looking():
                if self.press is not None:
                    self._drop()  # (a press from before View came on: forgotten)
                return False  # VIEW: FreeCAD's navigation only (no click, box, list or drag)
            if kind == QtCore.QEvent.MouseButtonPress:
                return self._pressed(obj, event)
            if kind == QtCore.QEvent.MouseButtonDblClick:
                if event.button() == LEFT:
                    self._drop()
                return False
            if kind == QtCore.QEvent.MouseMove:
                return self._moved(obj, event)
            if kind == QtCore.QEvent.MouseButtonRelease:
                return self._released(obj, event)
        except Exception as exc:
            self._drop()
            warn("selection: %s" % exc)
        return False

    def _drop(self):
        press, self.press = self.press, None
        self.timer.stop()
        if press is not None and press.dragging is not None:
            _safely(press.dragging.finish)  # a component drag keeps where it got to
        if press is not None and press.boxing and press.mode != "paint":
            try:
                band_of(press.gl).stop()
            except RuntimeError:
                pass

    # -- press ---------------------------------------------------------------------------
    def _pressed(self, obj, event):
        if event.button() != LEFT:
            if self.press is not None:
                self._drop()  # another button joined in: not a box any more
            return False
        try:
            from . import orbit_ui

            if orbit_ui.is_arming():
                return False  # Set Orbit Center waits for this click
        except Exception:
            pass
        if _in_edit() or App.ActiveDocument is None:
            return False
        self.press = _Press(event, obj)
        view = _view_for(obj)
        try:
            from . import handles3d

            just_used = handles3d.just_used()
        except Exception:
            just_used = False
        if view is None or just_used or _handle_under(obj, self.press.pos):
            self.press.on_handle = True
            return False  # the handle's drag: no box, no Select Other
        try:
            seconds = App.ParamGet(VIEW_PARAMS).GetFloat("LongPressTimeout", core.LONG_PRESS_S)
        except Exception:
            seconds = core.LONG_PRESS_S
        self._hold_for(max(0.2, seconds) - core.LOOK_AGAIN_S, False)
        return False  # FreeCAD and the handles get the press as always

    # -- move ----------------------------------------------------------------------------
    def _moved(self, obj, event):
        press = self.press
        if press is None:
            if event.buttons() == QtCore.Qt.NoButton:
                self._hover(obj, event)
            return False
        if not (event.buttons() & LEFT):
            # A move without the button: the button went up somewhere else, or a move Qt
            # made up (a widget shown under the pointer, a tooltip): the real state decides.
            try:
                held = bool(pointer.buttons() & LEFT)
            except Exception:
                held = False
            if held:
                # a made-up move: nothing changes
                return press.boxing or press.listed or press.dragging is not None
            self._drop()
            # The release went where the view never saw it (a dialog opened in the middle
            # of a box and took the mouse, hunt_navigation E): FreeCAD's navigation got the
            # press and went on thinking the left button was held (its pointing hand stayed,
            # a middle-drag neither panned nor orbited). It gets the release it missed.
            release = QtGui.QMouseEvent(
                QtCore.QEvent.MouseButtonRelease,
                QtCore.QPointF(event.position()),
                QtCore.QPointF(event.globalPosition()),
                LEFT,
                QtCore.Qt.NoButton,
                QtCore.Qt.NoModifier,
            )
            self._release_for_freecad(obj, release)
            return False
        if press.listed:
            return True  # the list is open: the move is not a drag
        pos = QtCore.QPointF(event.position())
        if press.cancelled:
            return True
        if press.used:
            return False  # (no box and no Component Drag starts on an origin square)
        if press.dragging is not None:
            press.dragging.follow(pos)  # Component Drag (joints_drag)
            return True
        if not press.boxing:
            if press.on_handle:
                self.press = None  # a handle's drag: FreeCAD's and the handle's business
                return False
            if _distance(pos, press.pos) <= core.CLICK_SLOP:
                return False
            self.timer.stop()
            view = _view_for(obj)
            if view is None or _in_edit() or _grabbed(view):
                self.press = None
                return False
            # Fusion's Component Drag: a plain drag that starts on a component moves it
            # (outside commands; Shift / Ctrl still draw a box). joints_drag.py does it.
            drag = self._component_drag(obj, view, press)
            if drag is not None:
                press.dragging = drag
                drag.follow(pos)
                return True
            press.boxing = True
            if press.mode != "paint":
                band_of(obj).start(press.pos)
        if press.mode == "paint":
            self._paint(obj, press, pos)
        else:
            crossing = core.box_mode(press.pos.x(), pos.x()) == "crossing"
            band_of(obj).follow(pos, crossing, press.mode == "freeform")
        return True

    def _component_drag(self, gl, view, press):
        if press.mode == "paint" or press.modifiers & (SHIFT | CTRL):
            return None
        try:
            if press.in_dialog:
                # a joint dialog showing its limits: the moving part drags the joint
                from . import joints_limit_drag

                return joints_limit_drag.part_drag(gl, view, press.pos)
            from . import joints_drag

            return joints_drag.start(gl, view, press.pos)
        except Exception as exc:
            warn("selection: %s" % exc)
            return None

    def _hover(self, gl, event):
        """With the Body priority, the whole body lights up under the mouse (FreeCAD's own
        highlight of the face is refused by the filter gate). The work is done by a mouse
        callback of the view (_watch_hover), which FreeCAD runs right after its own
        preselection of the same move: the body is lit again before the view is drawn, so
        it stays lit steadily (a timer after the move let it blink off and on)."""
        if _state["on"]:
            _watch_hover(gl)

    def _paint(self, obj, press, pos):
        view = _view_for(obj)
        if view is None:
            return
        info = _info_at(view, obj, pos)
        if not info:
            return
        kind = _kind_of_info(info)
        box_kinds = core.box_kinds(filters())
        if "bodies" in box_kinds:
            el = _body_element(info)
            if el is None:
                return
        elif "components" in box_kinds:
            el = _component_element(info)
            if el is None:
                return
        else:
            if kind not in box_kinds:
                return
            doc_name, obj_name, sub = _pick_target(info)
            feature = _pick_object(info)
            el = _Element(doc_name, obj_name, sub, feature, info.get("Component", ""), kind)
        if el.key() in press.painted:
            return
        press.painted.add(el.key())
        plan = core.plan(
            bool(press.modifiers & SHIFT), bool(press.modifiers & CTRL), press.in_dialog
        )
        if plan == "replace":
            plan = "add" if press.cleared else "replace"
            press.cleared = True

        def go():
            picked = _apply([el], plan, el.doc)
            previous = (
                _state["last"] if _state["last"] and _state["last"].get("kind") == "paint" else None
            )
            if previous is not None and previous.get("press") is press:
                previous["picked"].extend(picked)
            else:
                _state["last"] = {
                    "kind": "paint",
                    "plan": plan,
                    "picked": list(picked),
                    "press": press,
                }

        QtCore.QTimer.singleShot(0, lambda: _safely(go))

    # -- release -------------------------------------------------------------------------
    def _released(self, obj, event):
        if event.button() != LEFT:
            return False
        press, self.press = self.press, None
        self.timer.stop()
        if press is None:
            return False
        if press.on_handle:
            return False
        if press.used:
            self._release_for_freecad(obj, event)
            return True  # (press_used: the part behind it is not picked as well)
        if press.dragging is not None:
            _safely(press.dragging.finish)  # Component Drag: kept, one undo step
            self._release_for_freecad(obj, event)
            return True  # FreeCAD must not select on this release
        if press.cancelled or press.listed:
            self._release_for_freecad(obj, event)
            return True  # FreeCAD must not select on this release
        if press.boxing:
            self._release_for_freecad(obj, event)
            if press.mode == "paint":
                log("paint selection: %d picked" % len(press.painted))
                return True
            band = band_of(obj)
            polygon = band.shape()
            crossing = band.crossing
            band.stop()
            spot = pointer.spot()  # the box is looked into later, as the release saw it
            QtCore.QTimer.singleShot(
                0, lambda: _safely(self._finish_box, obj, press, polygon, crossing, spot)
            )
            return True
        return self._click(obj, event, press)

    def _finish_box(self, gl, press, polygon, crossing, spot=None):
        view = _view_for(gl)
        if view is None or App.ActiveDocument is None:
            return
        plan = core.plan(
            bool(press.modifiers & SHIFT), bool(press.modifiers & CTRL), press.in_dialog
        )
        filters_ = filters()
        # the box's pixels mean something only with the camera they were seen with (a VR
        # pointer's own; the desktop's for the real mouse: spot None changes nothing)
        with pointer.looking_as(spot):
            elements = _elements_in(view, gl, polygon, crossing, filters_, press.in_dialog)
            if press.in_dialog and filters_.select_through:
                elements = _shown_faces_first(view, gl, elements)
        picked = _apply(elements, plan, App.ActiveDocument.Name)
        _state["last"] = {
            "kind": "box",
            "mode": "crossing" if crossing else "window",
            "shape": press.mode,
            "plan": plan,
            "found": [el.key() for el in elements],
            "picked": picked,
        }
        log(
            "%s selection (%s): %d found, %s"
            % ("crossing" if crossing else "window", press.mode, len(elements), plan)
        )

    def _click(self, gl, event, press):
        """A click (no drag, no long press). FreeCAD selects on this release; Fission 180
        steps in only for Fusion's Shift, for the Body priority and to say why a filtered
        element did not take."""
        view = _view_for(gl)
        if view is None:
            return False
        shift = bool(event.modifiers() & SHIFT)
        ctrl = bool(event.modifiers() & CTRL)
        pos = QtCore.QPointF(event.position())
        info = _info_at(view, gl, pos)
        components_only = core.only_components(filters())
        if components_only or core.only_bodies(filters()):
            find = _component_element if components_only else _body_element
            el = find(info) if info else None
            if el is None:
                if info and components_only and _body_of_info(info) is not None:
                    _tell(tr("This body is in no component (Select Component Priority is on)."))
                    return True
                if info and _refused_whole(info):
                    return True
                if info:
                    return False  # not a body's element: FreeCAD's own click
                if shift or ctrl:
                    return True  # empty space with a modifier: nothing changes (Fusion)
                return False  # empty space: FreeCAD clears the selection
            plan = core.click_plan(shift, ctrl, press.in_dialog, el.is_selected())
            if plan != "keep":
                QtCore.QTimer.singleShot(0, lambda: _safely(_apply, [el], plan, el.doc))
            return True
        curve = _seam_click(view, gl, pos, info)
        if curve is not None:
            # a closed curve's seam point (FreeCAD gives every circle one, at 0 degrees, and a
            # round edge one where its face's seam meets it; Fusion's circles have none):
            # a click there is a click on the curve, in every command and outside them
            if (
                press.in_dialog
                and _state["inner"] is not None
                and not _dialog_allows(curve)
            ):
                if self._take_instead(view, gl, pos, curve, shift, ctrl, press.in_dialog):
                    return True
                return False
            self._take_instead(
                view, gl, pos, curve, shift, ctrl, press.in_dialog, other=_element_of(curve)
            )
            return True  # FreeCAD must not select the seam point
        raw = _info_at(view, gl, pos, raw=True)
        if raw and _hidden_info(raw):
            # FreeCAD's own pick met an invisible line (a seam is shrunk to one spot: it can
            # be met right there): it would select it on this release. What is there instead
            # is selected (the round edge or the corner the seam ends on, else the face).
            if (
                info
                and press.in_dialog
                and _state["inner"] is not None
                and not _dialog_allows(info)
            ):
                self._take_instead(view, gl, pos, info, shift, ctrl, press.in_dialog)
            elif info and (_kind_of_info(info) is None or filters().allows(_kind_of_info(info))):
                self._take_instead(
                    view, gl, pos, raw, shift, ctrl, press.in_dialog, other=_element_of(info)
                )
            return True  # FreeCAD must not select the invisible line
        if info and press.in_dialog and _state["inner"] is not None:
            # The open command does not take what FreeCAD's own pick finds nearest (a corner
            # of a 2 mm edge in Fillet: FreeCAD picks corners first, the command refuses
            # them, and the click selected nothing). Fusion's pick goes to what the command
            # takes there instead, as if the refused kind were not drawn.
            if not _dialog_allows(info):
                if self._take_instead(view, gl, pos, info, shift, ctrl, press.in_dialog):
                    return True  # FreeCAD must not select on this release
            else:
                before = _selection_keys()
                spot = pointer.spot()  # (later, as this release saw it: a VR pointer's camera)
                QtCore.QTimer.singleShot(
                    0,
                    lambda: _safely(
                        self._unless_taken, view, gl, pos, info, before, shift, ctrl, spot
                    ),
                )
        if info:
            kind = _kind_of_info(info)
            if kind is not None and not filters().allows(kind):
                sticker = None if press.in_dialog else _decal_at(info)
                if sticker is not None:
                    root, sub = _box_path(sticker)  # (through the component it is in)
                    el = _Element(sticker.Document.Name, root, sub, sticker, "", "decals")
                    plan = core.click_plan(shift, ctrl, press.in_dialog, el.is_selected())
                    if plan != "keep":
                        QtCore.QTimer.singleShot(0, lambda: _safely(_apply, [el], plan, el.doc))
                    return True
                _tell(core.filter_message(kind))
                # (a canvas: picked whole, where the gate does not look)
                return kind in WHOLE_KINDS
        if shift and not ctrl:
            if not info:
                return True  # Shift on empty space keeps the selection
            doc_name, obj_name, sub = _pick_target(info)
            feature = _pick_object(info)
            el = _Element(doc_name, obj_name, sub, feature, info.get("Component", ""), None)
            if el.is_selected():
                return True  # Fusion's Shift never removes
            self._forward_release(gl, event, CTRL)  # FreeCAD's Ctrl adds
            return True
        return False

    def _take_instead(self, view, gl, pos, info, shift, ctrl, in_dialog, other=None):
        """Select what the open command takes under the mouse, as a click would; False if
        there is nothing it takes there."""
        if other is None:
            other = _fall_through(view, gl, pos, info)
        if other is None:
            return False
        point = other[6] if len(other) > 6 else None  # (_behind_glyphs: where it was hit)
        el = _Element(*other[:6])
        selected = el.is_selected()
        plan = core.click_plan(shift, ctrl, in_dialog, selected)
        if plan == "add" and selected and not shift:
            plan = "toggle"  # a plain click on a pick drops it, as FreeCAD's does
        if plan != "keep":
            QtCore.QTimer.singleShot(0, lambda: _safely(_apply, [el], plan, el.doc, point))
        return True

    def _unless_taken(self, view, gl, pos, info, before, shift, ctrl, spot=None):
        """After FreeCAD's own click in a command: when it changed nothing (its pick met a
        corner the command refuses, while the edge the mouse is over is taken, or the point
        of a sketch in the corner's very place), select what the command takes there. spot:
        what the release was seen with (pointer.spot())."""
        if before is None or _selection_keys() != before or not _state["on"]:
            return
        if not str(info.get("Component", "")).startswith(("Vertex", "Edge", "Face")):
            return
        with pointer.looking_as(spot):
            self._take_instead(view, gl, pos, info, shift, ctrl, True, other=_element_of(info))

    def _release_for_freecad(self, gl, event):
        """FreeCAD's navigation got this press (every drag starts as one: a click, a box or
        a Component Drag cannot be told apart yet) but not the release Fission 180 keeps. It
        would go on thinking the left button is held, and in the Revit style Fission 180 uses a
        middle-drag (pan) and Shift + middle-drag (orbit) did nothing until the next left
        click (Luca, 2026-10-29). It gets a release that selects nothing: FreeCAD's selection
        node switched off for that one event, and Ctrl, so a "click on nothing" does not
        clear the selection either."""
        field = mode = None
        try:
            view = _view_for(gl)
            root = view.getSceneGraph() if view is not None else None
            field = root.getField("selectionMode") if root is not None else None
            if field is not None:
                mode = field.getValue()
                field.setValue(2)  # SoFCUnifiedSelection::OFF (AUTO 0, ON 1, OFF 2)
        except Exception as exc:
            field = None
            warn("selection: %s" % exc)
        try:
            self._forward_release(gl, event, CTRL)
        except Exception as exc:
            warn("selection: %s" % exc)
        finally:
            if field is not None and mode is not None:
                try:
                    field.setValue(mode)
                except Exception as exc:
                    warn("selection: %s" % exc)
        try:
            self._forward_move(gl, event)
        except Exception as exc:
            warn("selection: %s" % exc)

    def _forward_move(self, gl, event):
        """A move with no button and no key held, after the release above: that release
        carries Ctrl, and FreeCAD's navigation takes the Ctrl of an event as held until an
        event without it comes. It kept the pointing hand of a held button, and a sketch
        tool started next was not seen running (its pointer never showed): after a Select
        Other list closed with Esc, Project (P) did nothing (select_other_then_project)."""
        copy = QtGui.QMouseEvent(
            QtCore.QEvent.MouseMove,
            QtCore.QPointF(event.position()),
            QtCore.QPointF(event.globalPosition()),
            QtCore.Qt.NoButton,
            QtCore.Qt.NoButton,
            QtCore.Qt.NoModifier,
        )
        self.busy = True
        try:
            QtWidgets.QApplication.sendEvent(gl, copy)
        finally:
            self.busy = False

    def _forward_release(self, gl, event, modifiers):
        copy = QtGui.QMouseEvent(
            QtCore.QEvent.MouseButtonRelease,
            QtCore.QPointF(event.position()),
            QtCore.QPointF(event.globalPosition()),
            LEFT,
            event.buttons(),
            modifiers,
        )
        self.busy = True
        try:
            QtWidgets.QApplication.sendEvent(gl, copy)
        finally:
            self.busy = False

    # -- the long press ------------------------------------------------------------------
    def _hold_for(self, seconds, looked):
        self.due, self.looked = time.perf_counter() + seconds, looked
        self.timer.start(int(seconds * 1000))

    def _long_press(self):
        try:
            press = self.press
            if press is None or press.boxing or press.cancelled or press.listed or press.used:
                return
            if core.look_again(self.looked, self.due, time.perf_counter()):
                self._hold_for(core.LOOK_AGAIN_S, True)  # (a waiting release is read first)
                return
            gl = press.gl
            view = _view_for(gl)
            if view is None or _in_edit() or _grabbed(view):
                return
            plan = core.click_plan(
                bool(press.modifiers & SHIFT), bool(press.modifiers & CTRL), press.in_dialog, False
            )
            if show_select_other(gl, press.pos, press.global_pos.toPoint(), plan, press.spot):
                press.listed = True
        except Exception as exc:
            warn("Select Other: %s" % exc)

    # -- keys ----------------------------------------------------------------------------
    def _key(self, obj, event):
        key = event.key()
        if key == QtCore.Qt.Key_Escape:
            if event.isAutoRepeat():
                return False
            press = self.press
            if press is not None and press.dragging is not None and not press.cancelled:
                press.cancelled = True
                _safely(press.dragging.cancel)  # Component Drag: everything goes back
                return True
            if press is not None and press.boxing:
                press.cancelled = True
                if press.mode != "paint":
                    band_of(press.gl).stop()
                log("selection box cancelled")
                return True
            if _in_dialog() or _in_edit():
                return False
            now = time.time()
            if now - self.last_escape < 0.05:
                return False  # the same key seen on the view and its drawing area
            self.last_escape = now
            try:
                if Gui.Selection.hasSelection():
                    Gui.Selection.clearSelection()
                    log("selection cleared (Esc)")
            except Exception:
                pass
            return False
        mode_name = self._mode_key(event)
        if mode_name is not None:
            set_mode(mode_name)
            _tell(core.MODE_LABELS[mode_name])
            return True
        return False

    def _mode_key(self, event):
        """The selection mode a key event asks for (Fusion's 1 / 2 / 3), or None. Not
        while a command or a sketch is open: digits typed there are values."""
        try:
            text = event.text()
            if (
                text not in core.MODE_KEYS
                or event.modifiers() not in (QtCore.Qt.NoModifier, QtCore.Qt.KeypadModifier)
                or event.isAutoRepeat()
            ):
                return None
            if _in_dialog() or _in_edit():
                return None
            return core.MODE_KEYS[text]
        except Exception:
            return None


def _safely(step, *args):
    try:
        step(*args)
    except Exception as exc:
        warn("selection: %s" % exc)


def _preselect_body(target):
    """Light the body of `target` ((body, root, sub) or None: unlight a body lit before)."""
    try:
        pre = Gui.Selection.getPreselection()
        names = list(getattr(pre, "SubElementNames", []) or [])
        if target is None:
            if pre.ObjectName and (not names or names[0].endswith(".") or not names[0]):
                Gui.Selection.clearPreselection()
            _forget_lit()
            return
        _body, root, sub = target
        if pre.ObjectName == root.Name and (names[0] if names else "") == sub:
            _remember_lit(root, sub)
            return  # lit already
        Gui.Selection.setPreselection(root, sub)
        _remember_lit(root, sub)
    except Exception:
        pass  # the body went (deleted, undone) between the move and this moment


def _whole_bodies_wanted():
    """Why the hover lights whole bodies now: "priority" (the Body priority), "dialog"
    (the open command's active selection box takes bodies) or None (FreeCAD's own face /
    edge highlight)."""
    if core.only_bodies(filters()) or core.only_components(filters()):
        return "priority"
    from . import body_hover

    if body_hover.takes_bodies():
        return "dialog"
    return None


def _preselected_info():
    """What FreeCAD lit under the pointer on this very move, as getObjectInfo would say it
    (its own pick, read back: no second pick of the part), or None when it lit no face,
    edge or corner (nothing there, the open command's gate refused it, or a whole object
    such as a plane or a body lit before)."""
    pre = Gui.Selection.getPreselection()
    if not getattr(pre, "ObjectName", ""):
        return None  # (pre.Object of an empty preselection raises "Object already deleted")
    names = list(getattr(pre, "SubElementNames", []) or [])
    sub = names[0] if names else ""
    if not sub or sub.endswith("."):
        return None
    top = pre.Object
    path, short = sub.rsplit(".", 1) if "." in sub else ("", sub)
    leaf = top.getSubObject(path + ".", retType=1) if path else top
    if leaf is None:
        return None
    found = {
        "Document": pre.DocumentName,
        "Object": leaf.Name,
        "Component": short,
        "ParentObject": top,
        "SubName": sub,
    }
    try:
        point = pre.PickedPoints[0]
        found["x"], found["y"], found["z"] = point.x, point.y, point.z
    except Exception:
        pass  # (no point: a dialog's hover_body gets None)
    return found


def _whole_target(body):
    """(body, root, sub) that preselects `body` whole: the body itself, or its top
    component with the path down to it ("Arm.Body001.")."""
    names = []
    top = body
    parent = body.getParentGeoFeatureGroup()
    while parent is not None:
        names.insert(0, top.Name)
        top = parent
        parent = top.getParentGeoFeatureGroup()
    if top is body:
        return body, body, ""
    return body, top, ".".join(names) + "."


def _dialog_target(info, target):
    """(body, root, sub) the open command takes for a click on what `info` names (an element
    of a solid, not a sketch or a plane, allowed by the command's own gate; the body the
    command means there, and would take), or None."""
    from . import body_hover

    if _kind_of_info(info) not in ("faces", "edges", "vertices"):
        return None
    if not _dialog_allows(info):
        return None
    body = target[0]
    point = App.Vector(info["x"], info["y"], info["z"]) if "x" in info else None
    meant = body_hover.meant_body(body, point)
    if meant is None or not body_hover.takes_body(meant):
        return None
    return target if meant is body else _whole_target(meant)


def _remember_lit(root, sub):
    """The hover lit this body: watched until it should go dark (_check_lit)."""
    try:
        _state["lit"] = (root.Document.Name, root.Name, sub)
    except Exception:
        _state["lit"] = None
        return
    timer = _state["lit_watch"]
    if timer is None:
        timer = QtCore.QTimer()
        timer.setInterval(LIT_WATCH_MS)
        timer.timeout.connect(_check_lit)
        _state["lit_watch"] = timer
    if not timer.isActive():
        timer.start()


def _forget_lit():
    _state["lit"] = None
    timer = _state["lit_watch"]
    if timer is not None:
        try:
            timer.stop()
        except RuntimeError:
            _state["lit_watch"] = None


def _lit_is_shown():
    """True while FreeCAD's preselection is still the whole body the hover lit."""
    lit = _state["lit"]
    if lit is None:
        return False
    try:
        pre = Gui.Selection.getPreselection()
        names = list(getattr(pre, "SubElementNames", []) or [])
        return (pre.DocumentName, pre.ObjectName, names[0] if names else "") == lit
    except Exception:
        return False


def put_out_lit():
    """Put out the whole body the hover lit (the pointer left the view, the box changed,
    the command closed). FreeCAD's preselection of anything else is left alone."""
    try:
        if _lit_is_shown():
            Gui.Selection.clearPreselection()
    except Exception as exc:
        warn("selection hover: %s" % exc)
    _forget_lit()


def _check_lit():
    """Timer, while a body is lit: put it out once nothing wants whole bodies any more (the
    command closed, its box changed to faces or edges, the Body priority went, a sketch
    opened). Moves over the view are handled by _hover_moved."""
    try:
        if _state["lit"] is None:
            _forget_lit()
            return
        if not _lit_is_shown():
            _forget_lit()  # FreeCAD lit something else since (or nothing)
            return
        if not _state["on"] or _whole_bodies_wanted() is None or _sketch_edit():
            put_out_lit()
    except Exception as exc:
        _forget_lit()
        warn("selection hover: %s" % exc)


def lit_body():
    """(document, object, sub) of the whole body lit under the pointer, or None (tests)."""
    return _state["lit"] if _lit_is_shown() else None


def _sketch_edit():
    """A sketch is open: the Sketcher handles the mouse (other edit modes, like Coil's,
    Pipe's or a construction's, still get the Body priority's hover)."""
    try:
        from . import sketch_mode

        if sketch_mode.sketch_edited_anywhere():
            return True
        gdoc = Gui.ActiveDocument
        vp = gdoc.getInEdit() if gdoc is not None else None
        obj = getattr(vp, "Object", None)
        return obj is not None and obj.TypeId.startswith("Sketcher::")
    except Exception:
        return False


def _hover_moved(view, info):
    """A mouse move over a 3D view, after FreeCAD's own preselection of it: the Body
    priority, and a command whose active box takes bodies, light the whole body (nested in
    a component, or a loose solid, too); a gate FreeCAD dropped is noticed and put back.

    Inside a command the body is found from what FreeCAD lit on this move (no second pick
    of the part: a big part costs no more than a face); the Body priority's gate refuses
    faces, so FreeCAD lit nothing and the view is asked what is under the pointer."""
    try:
        if not _state["on"] or pointer.buttons() != QtCore.Qt.NoButton:
            return
        if _state["gate"] is not None and _gate_lost():
            _refresh_gate()
        wanted = _whole_bodies_wanted()
        if wanted is None or _sketch_edit() or _only_looking():
            if _state["lit"] is not None:
                put_out_lit()
            if wanted is None and not _sketch_edit() and not _only_looking():
                _behind_hover(view, info)
            return
        if wanted == "dialog":
            found = _preselected_info()
            target = _body_target(found) if found else None
            if target is not None:
                target = _dialog_target(found, target)
        else:
            position = info.get("Position")
            under = view.getObjectInfo(tuple(position)) if position else None
            by_component = core.only_components(filters())
            target = _component_target(under) if by_component else _body_target(under)
        _preselect_body(target)
    except Exception as exc:
        warn("selection hover: %s" % exc)


def _behind_at(view, spot):
    """(doc, obj, sub, feature, short, kind) of what a click at the Coin pixel `spot` takes
    behind an origin or construction plane or axis the open command refuses (as
    _behind_glyphs: the first other thing under the pointer, when the command takes it),
    or None."""
    try:
        radius = float(App.ParamGet(VIEW_PARAMS).GetFloat("PickRadius", 5.0))
    except Exception:
        radius = 5.0
    try:
        infos = list(view.getObjectsInfo((int(spot[0]), int(spot[1])), radius) or [])
    except Exception:
        return None
    if not infos or not _is_glyph_info(infos[0]) or _dialog_allows(infos[0]):
        return None
    for info in infos:
        if not info.get("Object") or _is_glyph_info(info):
            continue
        if not info.get("Component") or not _dialog_allows(info):
            return None
        kind = _kind_of_info(info)
        if kind is not None and not filters().allows(kind):
            return None
        return _element_of(info)
    return None


def _behind_hover(view, info):
    """In a command whose selection gate refuses the origin or construction plane or axis
    under the pointer, light the face, edge or corner a click there takes behind it
    (_behind_glyphs), as FreeCAD lights what is under the pointer (Joint lights it itself:
    its planes are put aside). Called right after FreeCAD's own preselection of the move,
    which lit nothing there (its gate refused the plane), so it stays lit until the
    pointer leaves it."""
    try:
        if _state["inner"] is None or not _in_dialog() or _dialog_looks_through():
            _state["behind"] = None
            return
        pre = Gui.Selection.getPreselection()
        names = list(getattr(pre, "SubElementNames", []) or [])
        shown = (getattr(pre, "DocumentName", ""), getattr(pre, "ObjectName", ""))
        shown += (names[0] if names else "",)
        if _preselected_info() is not None and shown != _state["behind"]:
            _state["behind"] = None  # FreeCAD lit something itself
            return
        position = info.get("Position")
        found = _behind_at(view, tuple(position)) if position else None
        if found is None:
            if _state["behind"] is not None and shown == _state["behind"]:
                Gui.Selection.clearPreselection()
            _state["behind"] = None
            return
        doc_name, obj_name, sub = found[:3]
        if shown != (doc_name, obj_name, sub):
            root = App.getDocument(doc_name).getObject(obj_name)
            Gui.Selection.setPreselection(root, sub)
        _state["behind"] = (doc_name, obj_name, sub)
    except Exception as exc:
        _state["behind"] = None
        warn("selection hover: %s" % exc)


def lit_behind():
    """(document, object, sub) the hover lit behind a plane, or None (tests)."""
    return _state["behind"]


def _watch_hover(gl):
    """The hover callback on the view of GL widget `gl` (once per view)."""
    from .orbit_ui import _is_valid, _same

    views = [entry for entry in _state["hover_views"] if _is_valid(entry[0])]
    _state["hover_views"] = views
    if any(_same(gl, entry[0]) for entry in views):
        return
    view = _view_for(gl)
    if view is None:
        return
    try:
        callback = view.addEventCallback("SoLocation2Event", lambda info: _hover_moved(view, info))
    except Exception as exc:
        warn("selection hover: %s" % exc)
        return
    views.append((gl, view, callback))


def _unwatch_hover():
    for _gl, view, callback in _state["hover_views"]:
        try:
            view.removeEventCallback("SoLocation2Event", callback)
        except Exception:
            pass  # the view was closed
    _state["hover_views"] = []


def active_press():
    """The press being followed (tests): None, or an object with .boxing / .listed."""
    filt = _state["filter"]
    return filt.press if filt is not None else None


# -- turning it on and off ---------------------------------------------------------------------


def _install():
    if _state["filter"] is None:
        return
    from .orbit_ui import _is_valid, _same, _view_widgets

    try:
        widgets = _view_widgets()
    except RuntimeError:
        return
    _state["widgets"] = [w for w in _state["widgets"] if _is_valid(w)]
    for widget in widgets:
        try:
            if not any(_same(widget, w) for w in _state["widgets"]):
                widget.installEventFilter(_state["filter"])
                _state["widgets"].append(widget)
        except RuntimeError:
            pass
    # An open sketch keeps its own filter in front (marking_menu does the same).
    try:
        from . import sketch_mode

        session = sketch_mode.current()
        if session is not None and session.gl is not None and session.filter is not None:
            session.gl.installEventFilter(session.filter)
    except Exception:
        pass


def enable():
    """Fission 180's interface turned on: the mouse filter on every 3D view, the selection
    filters as FreeCAD's gate, the remembered mode."""
    _state["on"] = True
    load()
    if _state.get("events") is None:
        try:
            _state["events"] = _EventCount()
            Gui.Selection.addObserver(_state["events"])
        except Exception as exc:
            _state["events"] = None
            warn("selection: %s" % exc)
    _patch_gate_api()
    _refresh_gate()
    if _state["filter"] is None:
        _state["filter"] = _ViewFilter()
    _install()
    try:
        area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
        if area is not None and _state["area"] is None:
            area.subWindowActivated.connect(lambda *_: _state["on"] and _install())
            area.subWindowActivated.connect(lambda *_: _safely(_tab_changed))
            _state["area"] = area
    except Exception as exc:
        warn("selection: %s" % exc)


# -- each design keeps its selection ------------------------------------------------------------
def _selection_of(doc_name):
    """[(object name, sub name)] selected in design `doc_name`."""
    out = []
    for sel in Gui.Selection.getSelectionEx(doc_name, 0):
        subs = list(sel.SubElementNames) or [""]
        out += [(sel.ObjectName, sub) for sub in subs]
    return out


def _tab_changed():
    """Another design came to the front. Each design keeps its own selection, as Fusion's
    tabs do (hunt_navigation_2 F): FreeCAD's click clears what is selected in EVERY open
    design, so picking in one tab emptied the selection of the others. The design going to
    the back has its selection kept; one coming to the front with nothing selected (lost
    that way) gets its kept selection back."""
    if not _state["on"]:
        return
    doc = App.ActiveDocument
    name = doc.Name if doc is not None else None
    last = _state["tab_doc"]
    if name == last:
        return
    _state["tab_doc"] = name
    if last is not None and last in App.listDocuments():
        _state["kept"][last] = _selection_of(last)
    for gone in [k for k in _state["kept"] if k not in App.listDocuments()]:
        _state["kept"].pop(gone, None)
    kept = _state["kept"].pop(name, None) if name is not None else None
    if not kept or _selection_of(name):
        return
    for obj_name, sub in kept:
        try:
            if doc.getObject(obj_name) is not None:
                Gui.Selection.addSelection(name, obj_name, sub)
        except Exception:
            continue  # (an element that is gone: the rest still comes back)
    log("selection: %d of %s's kept again (its tab is in front)" % (len(kept), doc.Label))


def disable():
    """Fission 180's interface turned off: FreeCAD's own selection again."""
    _state["on"] = False
    counter, _state["events"] = _state.get("events"), None
    if counter is not None:
        try:
            Gui.Selection.removeObserver(counter)
        except Exception:
            pass
    _close_menu()
    filt, _state["filter"] = _state["filter"], None
    if filt is not None:
        filt._drop()
    for widget in _state["widgets"]:
        try:
            if filt is not None:
                widget.removeEventFilter(filt)
            band = widget.findChild(QtWidgets.QWidget, BAND_NAME)
            if band is not None:
                band.stop()
        except RuntimeError:
            pass
    _state["widgets"] = []
    try:
        if _state["gate"] is not None and _state["orig_remove"] is not None:
            _state["gate"] = None
            _state["orig_remove"]()
    except Exception as exc:
        warn("selection filters: %s" % exc)
    _state["inner"] = None
    put_out_lit()
    _unwatch_hover()
    _unpatch_gate_api()


# -- commands -----------------------------------------------------------------------------------


class _Command:
    title = ""
    tip = ""
    icon = ""

    def GetResources(self):
        from . import ui_icon_path

        res = {"MenuText": self.title, "ToolTip": self.tip}
        if self.icon:
            res["Pixmap"] = ui_icon_path(self.icon)
        return res

    def IsActive(self):
        return True

    def Activated(self):
        try:
            self.run()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))


class SelectCommand(_Command):
    title = tr("Select")
    tip = (
        tr("Click to select; drag a box from left to right for what is fully inside, from "
        "right to left for what it touches; hold the button on the model for Select Other")
    )
    icon = "select"

    def run(self):
        from . import commands

        try:
            from . import sketch_mode

            session = sketch_mode.current()
            if (
                session is not None
                and not session.closed
                and sketch_mode.editing_sketch() is not None
            ):
                # In a sketch Fusion's Select ends the sketch tool that runs (what it drew
                # stays) and the sketch stays open. (It closed the sketch and went back to
                # the SOLID tab: Luca, 2026-11-05.)
                session.finish_tool()
                try:
                    from . import sketch_pick_ui

                    sketch_pick_ui.stop_waiting()
                except Exception:
                    pass
                return
        except Exception as exc:
            warn("Select: %s" % exc)
        commands.finish_open_dialog()  # Fusion: the Select tool ends the running command


class _ModeCommand(_Command):
    mode = "window"

    def run(self):
        set_mode(self.mode)


class SelectWindowCommand(_ModeCommand):
    title = tr("Window Selection")
    tip = tr("Drag a box: left to right takes what is fully inside, right to left what it touches (1)")
    icon = "select_window"
    mode = "window"


class SelectFreeformCommand(_ModeCommand):
    title = tr("Freeform Selection")
    tip = tr("Draw a free shape around things; the drag direction works like the box (2)")
    icon = "select_freeform"
    mode = "freeform"


class SelectPaintCommand(_ModeCommand):
    title = tr("Paint Selection")
    tip = tr("Drag over things to select everything the pointer passes (3)")
    icon = "select_paint"
    mode = "paint"


class SelectThroughCommand(_Command):
    title = tr("Select Through")
    tip = tr("A box also takes what is hidden behind other faces (off: only what the view shows)")
    icon = "select_through"

    def run(self):
        set_select_through(not select_through())


class _FilterCommand(_Command):
    kind = "bodies"

    def run(self):
        toggle_filter(self.kind)


class FilterBodiesCommand(_FilterCommand):
    title = tr("Bodies")
    tip = tr("Whole bodies can be selected")
    icon = "select_body"
    kind = "bodies"


class FilterFacesCommand(_FilterCommand):
    title = tr("Body Faces")
    tip = tr("Faces of bodies can be selected")
    icon = "select_face"
    kind = "faces"


class FilterEdgesCommand(_FilterCommand):
    title = tr("Body Edges")
    tip = tr("Edges of bodies can be selected")
    icon = "select_edge"
    kind = "edges"


class FilterVerticesCommand(_FilterCommand):
    title = tr("Body Vertices")
    tip = tr("Corner points of bodies can be selected")
    icon = "select_vertex"
    kind = "vertices"


class FilterSketchCurvesCommand(_FilterCommand):
    title = tr("Sketch Curves")
    tip = tr("Lines and curves of sketches can be selected")
    icon = "select_sketch"
    kind = "sketch_curves"


class FilterSketchPointsCommand(_FilterCommand):
    title = tr("Sketch Points")
    tip = tr("Points of sketches can be selected")
    icon = "select_sketch"
    kind = "sketch_points"


class FilterWorkGeometryCommand(_FilterCommand):
    title = tr("Work Geometry")
    tip = tr("Construction planes, axes and points can be selected")
    icon = "select_work"
    kind = "work_geometry"


class FilterComponentsCommand(_FilterCommand):
    title = tr("Components")
    tip = tr("Whole components can be selected in the 3D view (Select Component Priority)")
    icon = "new_component"
    kind = "components"


class FilterJointOriginsCommand(_FilterCommand):
    title = tr("Joint Origins")
    tip = tr("Joint origins can be selected")
    icon = "joint_origin"
    kind = "joint_origins"


class FilterCanvasesCommand(_FilterCommand):
    title = tr("Canvases")
    tip = tr("Canvases (pictures to draw over) can be selected")
    icon = "canvas"
    kind = "canvases"


class FilterDecalsCommand(_FilterCommand):
    title = tr("Decals")
    tip = tr("Decals (pictures on a face) can be selected")
    icon = "decal"
    kind = "decals"


class _PriorityCommand(_Command):
    name = "body"

    def run(self):
        set_priority(self.name)


class PriorityBodyCommand(_PriorityCommand):
    title = tr("Select Body Priority")
    tip = tr("Only whole bodies: a click on a face selects its body (again: every filter on)")
    icon = "select_body"
    name = "body"


class PriorityFaceCommand(_PriorityCommand):
    title = tr("Select Face Priority")
    tip = tr("Only faces of bodies (again: every filter on)")
    icon = "select_face"
    name = "face"


class PriorityEdgeCommand(_PriorityCommand):
    title = tr("Select Edge Priority")
    tip = tr("Only edges of bodies (again: every filter on)")
    icon = "select_edge"
    name = "edge"


class PriorityComponentCommand(_PriorityCommand):
    title = tr("Select Component Priority")
    tip = tr("Only whole components: a click on a body selects its component (again: every filter on)")
    icon = "new_component"
    name = "component"


class SelectOtherCommand(_Command):
    title = tr("Select Other")
    tip = tr("A list of everything under the pointer, front to back (or hold the left button)")
    icon = "select_other"

    def IsActive(self):
        try:
            return Gui.ActiveDocument is not None and Gui.ActiveDocument.ActiveView is not None
        except Exception:
            return False

    def run(self):
        from .orbit_ui import _active_view

        view = _active_view()
        if view is None:
            return
        from . import marking_menu

        gl = view.graphicsView().viewport()
        global_pos = marking_menu.asked_at() or pointer.global_pos()
        pos = gl.mapFromGlobal(global_pos)
        if not gl.rect().contains(pos):
            pos = gl.rect().center()
            global_pos = gl.mapToGlobal(pos)
        if not show_select_other(
            gl,
            QtCore.QPointF(pos),
            global_pos,
            "add" if _in_dialog() else "replace",
            marking_menu.asked_spot(),
        ):
            _tell(tr("Nothing under the pointer to choose from."))


COMMANDS = {
    "Fission180_Select": SelectCommand,
    "Fission180_SelectWindow": SelectWindowCommand,
    "Fission180_SelectFreeform": SelectFreeformCommand,
    "Fission180_SelectPaint": SelectPaintCommand,
    "Fission180_SelectThrough": SelectThroughCommand,
    "Fission180_SelectFilterBodies": FilterBodiesCommand,
    "Fission180_SelectFilterFaces": FilterFacesCommand,
    "Fission180_SelectFilterEdges": FilterEdgesCommand,
    "Fission180_SelectFilterVertices": FilterVerticesCommand,
    "Fission180_SelectFilterSketchCurves": FilterSketchCurvesCommand,
    "Fission180_SelectFilterSketchPoints": FilterSketchPointsCommand,
    "Fission180_SelectFilterWorkGeometry": FilterWorkGeometryCommand,
    "Fission180_SelectFilterComponents": FilterComponentsCommand,
    "Fission180_SelectFilterJointOrigins": FilterJointOriginsCommand,
    "Fission180_SelectFilterCanvases": FilterCanvasesCommand,
    "Fission180_SelectFilterDecals": FilterDecalsCommand,
    "Fission180_SelectPriorityComponent": PriorityComponentCommand,
    "Fission180_SelectPriorityBody": PriorityBodyCommand,
    "Fission180_SelectPriorityFace": PriorityFaceCommand,
    "Fission180_SelectPriorityEdge": PriorityEdgeCommand,
    "Fission180_SelectOther": SelectOtherCommand,
}
