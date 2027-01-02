# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Flat Pattern of a sheet metal body (FreeCAD, no Qt).

CREATE > Create Flat Pattern lays a sheet metal body flat from a stationary face (a top or
bottom face of a wall): the face lies on the XY plane facing up (z = 0, the sheet below it),
every bend developed by the rule's K-factor. Fusion keeps one flat pattern per component; it
follows later edits of the folded body. It is shown only in the FLAT PATTERN environment
(flatpattern_ui), which exports it as DXF.

The flat pattern is a ``Part::FeaturePython`` beside the body (in its component), never in
the body's history: its shape is the flat solid plus the bend lines (centre and extent
lines). BendsJson keeps every bend (up/down, angle, inner radius, allowance, lines in the
flat's XY coordinates) for the DXF and the browser.

    create(body, face)           -> the flat pattern (face: 'FaceN' of the body's Tip)
    of_body(body), of_component(doc, component), all_of(doc)
    bends(fp)                    the bend dicts
    dxf_entities(fp, options)    (outer, interior, bends) for flatpattern_dxf.write
    export_dxf(fp, path, options)
"""

import json
import math

import FreeCAD as App
import Part

from . import bodies, components, curves, log, turns, warn
from .failed_steps import why
from . import flatpattern_dxf as fdxf
from . import sheetmetal, sheetmetal_flat, sheetmetal_pockets
from . import sheetmetal_unfold as unfolder
from . import merge_faces
from .i18n import known_text, tfmt, tjoin, tr, trn

FP_KIND = "FlatPattern"
FINE = 1e-3  # mm: how close a DXF curve stays when no conversion to polylines is asked for


class FlatPatternError(ValueError):
    """A refusal with the reason."""


def _vec(values):
    return App.Vector(*values)


def face_memo(face):
    p = unfolder.inner_point(face)
    n = unfolder.normal_at(face, p)
    return {"p": [p.x, p.y, p.z], "n": [n.x, n.y, n.z]}


def refind(shape, name, memo):
    """The face name on shape that is the stationary face remembered in memo (the name can
    change when the folded body is edited)."""
    if not memo:
        return name
    p = _vec(memo["p"])
    n = _vec(memo["n"])

    def fits(face):
        if not unfolder.is_planar(face):
            return None
        fn = unfolder.normal_at(face, unfolder.inner_point(face))
        if fn.dot(n) < 1 - 1e-6:
            return None
        plane = face.Surface
        off = abs((p - plane.Position).dot(plane.Axis))
        if off > 1e-3:
            return None
        return face.distToShape(Part.Vertex(p))[0]

    try:
        face = shape.getElement(name)
        d = fits(face)
        if d is not None and d < 1e-3:
            return name
    except Exception:
        pass
    best = None
    for i, face in enumerate(shape.Faces):
        d = fits(face)
        if d is not None and (best is None or d < best[0]):
            best = (d, "Face%d" % (i + 1))
    if best is None:
        best = _moved(shape, p, n)
    if best is None:
        # moved some other way (a Move step that turned the part): the face of that name
        # while it is still a flat face (the unfolder refuses it if it became an edge face)
        try:
            if unfolder.is_planar(shape.getElement(name)):
                return name
        except Exception:
            pass
    if best is None:
        raise FlatPatternError(
            tr("the stationary face is gone after an edit: lay the flat pattern from another top or "
            "bottom face (right-click it in the browser > Edit Flat Pattern)")
        )
    return best[1]


def _moved(shape, p, n):
    """(offset, 'FaceN') of the face that is the remembered stationary face moved along its
    normal (QA: a new rule thickness moved the plate's top face up and the flat pattern said
    the face was gone; Fusion's follows): a flat face facing the same way that holds the
    remembered point seen along the normal, the nearest one first. None when there is none."""
    moved = None
    for i, face in enumerate(shape.Faces):
        try:
            if not unfolder.is_planar(face):
                continue
            if unfolder.normal_at(face, unfolder.inner_point(face)).dot(n) < 1 - 1e-6:
                continue
            axis = App.Vector(face.Surface.Axis).normalize()
            off = (p - face.Surface.Position).dot(axis)
            seen = p - axis * off  # the remembered point moved onto this face's plane
            if face.distToShape(Part.Vertex(seen))[0] > 1e-3:
                continue
        except Exception:
            continue
        if moved is None or abs(off) < moved[0]:
            moved = (abs(off), "Face%d" % (i + 1))
    return moved


def _xy(v):
    return (round(v.x, 9), round(v.y, 9))


SQUARE = "LaidSquare"


class FlatPatternFeature:
    """Saved files store "fission180.flatpattern.FlatPatternFeature": never rename."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)
        # laid square to its longest fold; one saved before 2026-12-22 has no note and keeps lying
        # along its longest edge (its drawings and DXFs are made that way)
        obj.addProperty("App::PropertyBool", SQUARE, "Flat Pattern", "Square to the folds", 4)
        setattr(obj, SQUARE, True)

    @staticmethod
    def ensure_properties(obj):
        # no-tr: begin (property descriptions stay English)
        def add(kind, name, doc, mode=0, group="Flat Pattern"):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, group, doc, mode)
                return True
            return False

        add("App::PropertyLink", "Body", "The sheet metal body")
        add("App::PropertyString", "Face", "Stationary face of the body")
        add("App::PropertyString", "FaceMemo", "Where the stationary face is", 4)
        add("App::PropertyString", "BendsJson", "The bends (flat coordinates)", 4)
        add("App::PropertyString", "FoldBack", "Why the piece may not bend up into the part", 4)
        if add("App::PropertyBool", "ShowBendLines", "Show the bend centre lines"):
            obj.ShowBendLines = True
        if add("App::PropertyBool", "ShowBendExtents", "Show the bend extent lines"):
            obj.ShowBendExtents = True
        if add(
            "App::PropertyBool",
            "CornerReliefs",
            "Kept for older files: a Flange cuts its corner reliefs into the part itself",
        ):
            obj.CornerReliefs = True
        for name, doc in (
            ("Thickness", "Sheet thickness"),
            ("FlatLength", "Length of the flat (X)"),
            ("FlatWidth", "Width of the flat (Y)"),
        ):
            if add("App::PropertyLength", name, doc):
                obj.setEditorMode(name, 1)
        if add("App::PropertyFloat", "KFactor", "K-factor used"):
        # no-tr: end
            obj.setEditorMode("KFactor", 1)
        if add("App::PropertyInteger", "BendCount", "Bends"):
            obj.setEditorMode("BendCount", 1)
        bodies.mark(obj, FP_KIND)
        bodies.hide_from_timeline(obj)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        body = obj.Body
        if body is None or not bodies.alive(body):
            raise FlatPatternError(tr("the flat pattern's body is gone"))
        shape = folded_shape(body)
        if shape.isNull() or not shape.Solids:
            raise FlatPatternError(tr("{body} has no solid to lay flat", body=body.Label))
        memo = json.loads(obj.FaceMemo or "{}")
        name = refind(shape, obj.Face, memo)
        if name != obj.Face:
            obj.Face = name
        k = sheetmetal_flat.k_factor(body)
        try:
            shape, result = unfolded(body, name)
        except unfolder.UnfoldError as exc:
            raise FlatPatternError(sheetmetal_flat.why_not_flat(body, str(exc)))
        frame = unfolder.flat_frame(result, getattr(obj, SQUARE, False))
        flat = result.shape.copy()
        flat.transformShape(frame)
        bends = []
        lines = []
        for bend in result.bends:
            d = bend.as_dict()
            for key in ("start", "centre", "end"):
                a, b = getattr(bend, key)
                a, b = frame.multiply(a), frame.multiply(b)
                d[key] = [_xy(a), _xy(b)]
                shown = obj.ShowBendLines if key == "centre" else obj.ShowBendExtents
                if shown:  # the lines drawn: line_kinds() says which is which
                    lines.append(Part.makeLine(App.Vector(a.x, a.y, 0), App.Vector(b.x, b.y, 0)))
            bends.append(d)
        if obj.CornerReliefs:
            flat = with_corner_reliefs(flat, bends, body, result.thickness, folded=shape)
        text = json.dumps(bends, sort_keys=True)
        if obj.BendsJson != text:
            obj.BendsJson = text
        if obj.FoldBack != result.clash:
            obj.FoldBack = result.clash
            if result.clash:
                warn("%s: %s" % (obj.Label, result.clash))
        obj.Shape = Part.makeCompound([flat] + lines)  # after BendsJson: the view colours
        face = result.stationary
        obj.FaceMemo = json.dumps(face_memo(face))
        bb = flat.BoundBox
        obj.Thickness = result.thickness
        obj.FlatLength = bb.XLength
        obj.FlatWidth = bb.YLength
        obj.KFactor = k
        obj.BendCount = len(bends)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


CLOSURE_KIND = "SheetMetalCornerClosure"  # sm-more's Corner Closure step


def _bend_axis(folded, bend):
    """(centre, direction) of a bend's axis in the folded part, or None."""
    try:
        # (the one face by its name, Face<n>: listing every face of the part took longer)
        surface = folded.getElement("Face%d" % bend["face"]).Surface
        c, a = surface.Center, surface.Axis
    except Exception:
        return None
    return (c.x, c.y, c.z), (a.x, a.y, a.z)


def corner_settings(body):
    """What the body's own steps say about its 2-bend corners: (closures, flanges).
    closures: [(edge, edge)] the two flange ends of each Corner Closure step (sm-more): that
    corner keeps the Corner Closure's own relief (already in the folded part, or none).
    flanges: [((x, y, z), corner)] the corners an edge Flange (sm-forming) mitres, with the
    relief it asks for there (its Override Corner Relief, else the rule's)."""
    closures, flanges = [], []
    try:
        from . import sheetmetal_flange as flange
    except ImportError:
        flange = None
    try:
        steps = list(body.Group)
    except Exception:
        steps = []
    for obj in steps:
        try:
            if bodies.kind(obj) == CLOSURE_KIND:
                edges = []
                for link in (obj.DominantEdge, obj.SubmissiveEdge):
                    if link and link[1]:
                        edge = curves.edge_of(link[0], link[1][0])
                        if edge is not None:
                            edges.append(edge)
                if len(edges) == 2:
                    closures.append(tuple(edges))
            elif flange is not None and flange.is_flange(obj):
                for corner in flange.corner_reliefs(obj):
                    p = corner["point"]
                    flanges.append(((p.x, p.y, p.z), corner))
        except Exception as exc:
            warn("flat pattern: the corner settings of %s not read: %s" % (obj.Label, exc))
    return closures, flanges


def _closed(closures, meet, reach):
    point = Part.Vertex(App.Vector(*meet))
    for pair in closures:
        try:
            if all(edge.distToShape(point)[0] <= reach for edge in pair):
                return True
        except Exception:
            continue
    return False


def with_corner_reliefs(flat, bends, body, thickness, folded=None):
    """The flat with a 2-bend corner relief (Round: a hole of the Size's diameter, Square: a
    square of that side) where two bends meet at a corner, at the Relief Placement
    (Intersection: where their centre lines cross; Tangent: reaching the far side of both
    bend zones). With `folded` (the folded part, whose bend faces the bends name) a relief
    goes only at the corners an edge Flange mitred, the Flange's own (its Override Corner
    Relief, else the rule's); a corner a Corner Closure step closed keeps the closure's
    relief, and corners made otherwise (sm-more's Bend lines or Hems, a converted part) keep
    what the folded part has. Since 2026-12-18 an edge Flange cuts its corners' relief into
    the folded part itself (sheetmetal_relief), so with `folded` nothing is cut here any more:
    every corner's relief is in the folded part (or the Corner Closure's). Without `folded`:
    the rule's relief at every corner (a preview of what the rule asks for)."""
    from . import flatpattern_core as core

    if len(bends) < 2 or folded is not None:
        return flat
    thickness = float(thickness)
    try:
        rule = sheetmetal.rule_for_body(body)
    except Exception:
        return flat
    rule_shape, rule_size = core.relief_size(rule)
    rule_place = rule.get("corner_relief_2bend_placement", "intersection")
    reach = max(b["allowance"] for b in bends) + 2 * thickness + rule_size
    tools = []
    for x, y, i, j in core.corner_points(bends, reach):
        shape, size, place = rule_shape, rule_size, rule_place
        if shape not in core.RELIEF_SHAPES or size <= 0:
            continue
        centre = core.relief_centre(
            place, core.bend_frame(bends[i]), core.bend_frame(bends[j]), size
        )
        cx, cy = centre if centre is not None else (x, y)
        base = App.Vector(cx, cy, -thickness - 1.0)
        if shape == "round":
            tools.append(Part.makeCylinder(size / 2.0, thickness + 2.0, base))
        else:
            (x1, y1), (x2, y2) = [p[:2] for p in bends[i]["centre"]]
            angle = math.degrees(math.atan2(y2 - y1, x2 - x1))
            box = Part.makeBox(size, size, thickness + 2.0, App.Vector(-size / 2, -size / 2, 0))
            box.rotate(App.Vector(), App.Vector(0, 0, 1), angle)
            box.translate(base)
            tools.append(box)
    if not tools:
        return flat
    try:
        cut = merge_faces.refined(flat.cut(tools))
    except Exception as exc:
        warn("corner reliefs not cut: %s" % exc)
        return flat
    if len(cut.Solids) != 1:
        warn("corner reliefs would cut the flat apart: left out")
        return flat
    return cut.Solids[0]


def is_flat_pattern(obj):
    return bodies.alive(obj) and bodies.kind(obj) == FP_KIND


def all_of(doc):
    return [o for o in doc.Objects if is_flat_pattern(o)] if doc is not None else []


def of_body(body):
    if body is None:
        return None
    for obj in all_of(body.Document):
        if obj.Body is body:
            return obj
    return None


_FOLLOWED = {}  # {(document, flat pattern): the body's shape it was laid flat from by follow()}


def follow(body):
    """The flat patterns of a body whose steps fail, laid flat as the body is without them (as
    the window shows it: timeline_ops). FreeCAD computes nothing that rests on a failed step, so
    the flat stayed the one from before the change that broke the step, and nothing said so."""
    for obj in {o.Name: o for o in body.InList if is_flat_pattern(o)}.values():
        try:
            source = _folded_source(body)
            if source.isNull() or not source.Solids:
                continue
            box = source.BoundBox
            now = [source.Volume, source.Area, len(source.Faces), box.XMin, box.YMin, box.ZMin]
            now += [box.XMax, box.YMax, box.ZMax, bool(obj.ShowBendLines)]
            now += [bool(obj.ShowBendExtents), sheetmetal_flat.k_factor(body), obj.Face]
            key = (obj.Document.Name, obj.Name)
            if _FOLLOWED.get(key) == now and "Invalid" not in obj.State:
                continue
            obj.touch()
            obj.recompute()
            now[-1] = obj.Face
            _FOLLOWED[key] = now
        except Exception as exc:
            warn("%s could not follow %s: %s" % (obj.Label, body.Label, exc))


def failed_steps(body):
    """The steps of a body that fail (they add nothing to it), in order."""
    from . import timeline_ops

    found = []
    for step in getattr(body, "Group", None) or []:
        state = list(step.State)
        if ("Invalid" in state or "Error" in state) and not timeline_ops.is_suppressed(step):
            found.append(step)
    return found


def trouble(fp):
    """What is wrong with a flat pattern, a sentence; "" when it can be cut out and bent up."""
    if "Invalid" in list(fp.State) or not fp.Shape.Solids:
        reason = known_text(why(fp).replace("Exception: ", "").strip()).rstrip(".")
        if not reason:
            return tr("{flat} cannot be computed: it has no shape.", flat=fp.Label)
        return tr("{flat} cannot be computed: {error}.", flat=fp.Label, error=reason)
    said = []
    red = failed_steps(fp.Body) if bodies.alive(fp.Body) else []
    if red:
        said.append(
            trn(
                "{flat} is laid flat without {steps}, which fails: put that right before you cut it out.",
                "{flat} is laid flat without {steps}, which fail: put that right before you cut it out.",
                len(red),
                flat=fp.Label,
                steps=", ".join(s.Label for s in red),
            )
        )
    if getattr(fp, "FoldBack", ""):
        clash = known_text(fp.FoldBack).rstrip(".")
        said.append(tfmt("{flat}: {error}.", flat=fp.Label, error=clash))
    return tjoin(" ", said)


def of_component(doc, component):
    """Fusion: one flat pattern per component (component None: the root)."""
    for obj in all_of(doc):
        if components.container_of(obj) is component:
            return obj
    return None


_LAST = {}  # the last unfold: {"source", "key", "folded", "result"}


def unfolded(body, face, source=None):
    """(folded shape, unfolder.Result) of the body laid flat from its face; UnfoldError when
    it cannot be. `source`: the shape to lay flat (default: the body's, _folded_source). The
    last one is kept: the dialog's preview, the check at OK, the flat pattern and the design's
    recompute laid the same part flat each (6 s for a chassis of 150 faces, 2 s since)."""
    source = _folded_source(body) if source is None else source
    key = (face, sheetmetal_flat.k_factor(body), sheetmetal_flat.sharp_folds(body))
    if _LAST.get("key") == key and source.isSame(_LAST["source"]):
        return _LAST["folded"], _LAST["result"]
    folded = source.copy()
    result = unfolder.unfold(folded, face, key[1], sharp_radius=key[2], square=True)
    _LAST.update(source=source, key=key, folded=folded, result=result)
    return folded, result


def _folded_source(body):
    unfold = sheetmetal_flat.open_unfold(body)
    base = getattr(unfold, "BaseFeature", None) if unfold is not None else None
    source = base if base is not None and not base.Shape.isNull() else body.Tip
    return body.Shape if source is None else source.Shape


def folded_shape(body):
    """The body's shape to lay flat, in the body's own frame (QA: a body moved after its flat
    pattern was made lost its stationary face, remembered where the body was; the flat lies on
    XY wherever the body is). While an Unfold has no Refold yet, the body as it was before that
    Unfold (QA: the flat pattern followed the half-unfolded body and lost the bend lines of the
    bends already laid flat, so its DXF had none there); cuts made in the unfolded state come
    into the flat pattern with the Refold."""
    # (a step's shape is in its body's frame, body.Shape is moved)
    return _folded_source(body).copy()


def check_folded(body):
    """Raise FlatPatternError while the body has an Unfold with no Refold yet (QA: the flat
    pattern of a body left unfolded lost the bend lines of the bends already laid flat, so
    the DXF had no bend lines there and nothing said so)."""
    unfold = sheetmetal_flat.open_unfold(body)
    if unfold is not None:
        raise FlatPatternError(
            tr(
                "{body} is unfolded ({unfold}): Refold it first, a flat pattern is made of the folded part",
                body=body.Label,
                unfold=unfold.Label,
            )
        )


def check_face(body, face):
    """Raise FlatPatternError when face cannot be the stationary face of body's flat."""
    if body is None or not sheetmetal.is_sheet_metal_body(body):
        raise FlatPatternError(
            tr("a flat pattern is made of a sheet metal body: use Convert to Sheet Metal first")
        )
    check_folded(body)
    try:
        unfolded(body, face)
    except unfolder.UnfoldError as exc:
        raise FlatPatternError(sheetmetal_flat.why_not_flat(body, str(exc)))


def create(body, face, name="FlatPattern"):
    """A flat pattern of body from its face 'FaceN' (of its Tip), in the body's component.
    Raises FlatPatternError (nothing made) when it cannot be laid flat."""
    doc = body.Document
    component = components.container_of(body)
    other = of_component(doc, component)
    if other is not None:
        raise FlatPatternError(
            tr("this component already has a flat pattern ({other}): Fusion keeps one per component; "
            "delete it to make a new one", other=other.Label)
        )
    check_face(body, face)
    obj = doc.addObject("Part::FeaturePython", name)
    FlatPatternFeature(obj)
    obj.Label = "Flat Pattern"
    obj.Body = body
    obj.Face = face
    obj.FaceMemo = json.dumps(face_memo(folded_shape(body).getElement(face)))
    if component is not None:
        try:
            component.addObject(obj)
        except Exception as exc:
            warn("flat pattern not put in %s: %s" % (component.Label, exc))
    if App.GuiUp:
        try:
            from .flatpattern_ui import ViewProviderFlatPattern

            ViewProviderFlatPattern(obj.ViewObject)
        except Exception as exc:
            warn("flat pattern view: %s" % exc)
    obj.recompute()
    log("flat pattern of %s from %s" % (body.Label, face))
    return obj


def current_face(fp):
    """'FaceN' of its body's last step the flat pattern lies on now; FlatPatternError when that
    face is gone."""
    return refind(folded_shape(fp.Body), fp.Face, json.loads(fp.FaceMemo or "{}"))


def lies_on(fp, face):
    """True when the flat pattern is laid from this face already, and computed."""
    try:
        return "Invalid" not in fp.State and current_face(fp) == face
    except Exception:
        return False


def set_face(fp, face):
    """Lay the flat pattern from another face 'FaceN' of its body (raises FlatPatternError, and
    nothing changed)."""
    check_face(fp.Body, face)
    fp.Face = face
    fp.FaceMemo = json.dumps(face_memo(folded_shape(fp.Body).getElement(face)))
    fp.recompute()


def line_kinds(fp):
    """'up' / 'down' / 'extent' of the bend lines drawn after the flat solid's edges, in
    the order execute() adds them."""
    kinds = []
    for bend in bends(fp):
        if fp.ShowBendExtents:
            kinds.append("extent")
        if fp.ShowBendLines:
            kinds.append("up" if bend.get("up") else "down")
        if fp.ShowBendExtents:
            kinds.append("extent")
    return kinds


def bends(fp):
    try:
        return json.loads(fp.BendsJson or "[]")
    except Exception:
        return []


def flat_solid(fp):
    solids = fp.Shape.Solids
    return solids[0] if solids else None


# -- DXF ------------------------------------------------------------------------------------
def _edge_entity(edge, opts):
    curve = edge.Curve
    a = edge.valueAt(edge.FirstParameter)
    b = edge.valueAt(edge.LastParameter)
    if isinstance(curve, (Part.Line, Part.LineSegment)):
        return ("line", a.x, a.y, b.x, b.y)
    if isinstance(curve, Part.Circle):
        c = curve.Center
        if edge.isClosed():
            return ("circle", c.x, c.y, curve.Radius)
        s = math.degrees(math.atan2(a.y - c.y, a.x - c.x))
        e = math.degrees(math.atan2(b.y - c.y, b.x - c.x))
        if curve.Axis.z < 0:
            s, e = e, s
        return ("arc", c.x, c.y, curve.Radius, s, e)
    if not opts["splines_to_polylines"]:
        try:
            nurbs = edge.toNurbs().Edges[0].Curve
            if isinstance(nurbs, Part.BSplineCurve) and not nurbs.isRational():
                poles = [(p.x, p.y) for p in nurbs.getPoles()]
                return ("spline", nurbs.Degree, list(nurbs.KnotSequence), poles)
            # a rational curve (an ellipse where a slanted hole meets a wall): a plain spline
            # within FINE of it (QA: it became a polyline at the greyed-out Tolerance, 0.1 mm,
            # a hole's curved side cut in two or three straight pieces)
            fit = Part.BSplineCurve()
            fit.approximate(Points=edge.discretize(Deflection=FINE), DegMax=3, Tolerance=FINE)
            poles = [(p.x, p.y) for p in fit.getPoles()]
            return ("spline", fit.Degree, list(fit.KnotSequence), poles)
        except Exception:
            pass
        pts = edge.discretize(Deflection=FINE)  # no conversion was asked for: stay close
        return ("polyline", [(p.x, p.y) for p in pts], False)
    pts = edge.discretize(Deflection=max(float(opts["tolerance"]), 1e-4))
    return ("polyline", [(p.x, p.y) for p in pts], False)


def hole_wires(solid, thickness):
    """(through, up, down): the openings of a flat solid, as wires. through: what is cut out of
    the sheet, a countersunk or counterbored hole at its narrowest; up / down: what is only
    worked into the top / the underside (its mouth, a pocket, engraved text)."""
    top = unfolder.flat_top_face(solid)
    found = sheetmetal_pockets.profiles(solid, top, thickness)
    return found.through, found.near, found.far


def dxf_profiles(fp, options=None):
    """{"outer", "interior", "up", "down"} entities of the flat pattern: the outline, what is
    cut through the sheet, and what is only worked into its top / underside."""
    opts = dict(fdxf.DEFAULT_OPTIONS, **(options or {}))
    solid = flat_solid(fp)
    if solid is None:
        raise FlatPatternError(tr("the flat pattern has no shape: it could not be computed"))
    top = unfolder.flat_top_face(solid)
    if top is None:
        raise FlatPatternError(tr("the flat pattern has no top face"))
    through, up, down = hole_wires(solid, float(fp.Thickness))

    def entities(wires):
        return [_edge_entity(e, opts) for wire in wires for e in wire.OrderedEdges]

    outline, only_up, only_down = sheetmetal_pockets.outline(solid, top, float(fp.Thickness))
    return {
        "outer": entities([outline]),
        "interior": entities(through),
        "up": entities(up) + [_edge_entity(e, opts) for e in only_up],
        "down": entities(down) + [_edge_entity(e, opts) for e in only_down],
    }


def dxf_entities(fp, options=None):
    """(outer, interior, bends) of the flat pattern, for flatpattern_dxf.write."""
    found = dxf_profiles(fp, options)
    return found["outer"], found["interior"], bends(fp)


def export_step(fp, path):
    """Write the flat pattern's solid (laid on XY as the FLAT PATTERN tab shows it, full size,
    millimetres) as a STEP file; returns the path written. Fusion's flat pattern STEP export
    (A[R36]) writes the flat body; the bend lines are the DXF's (they are not part of a
    solid)."""
    turns.finish()
    if not path.lower().endswith((".step", ".stp")):
        path += ".step"
    solids = fp.Shape.Solids if fp is not None and not fp.Shape.isNull() else []
    if len(solids) != 1:
        raise FlatPatternError(tr("the flat pattern has no solid to export"))
    solid = solids[0].copy()
    from . import export

    with export.whole(path, FlatPatternError) as part:
        solid.exportStep(part)
    log("flat pattern STEP: %s (%.3f mm3)" % (path, solid.Volume))
    return path


def export_dxf(fp, path, options=None):
    """Write the flat pattern as DXF in the design's units; returns the path written."""
    turns.finish()
    if not path.lower().endswith(".dxf"):
        path += ".dxf"
    found = dxf_profiles(fp, options)
    outer, interior, bend_list = found["outer"], found["interior"], bends(fp)
    from . import design_units, export

    # the design's units, as a sketch's Save As DXF (exchange.dxf_unit): a cutter's program
    # reads the plain numbers, and an inch part was written in millimetres (inch walk)
    unit = design_units.length_unit(fp.Document)
    text = fdxf.write(
        outer, interior, bend_list, options, up=found["up"], down=found["down"], unit=unit
    )

    with export.whole(path, FlatPatternError) as part:
        with open(part, "w", encoding="ascii", errors="replace") as handle:
            handle.write(text)
    log(
        "flat pattern DXF: %s (%d outline, %d interior, %d bends, in %s)"
        % (path, len(outer), len(interior), len(bend_list), unit)
    )
    return path
