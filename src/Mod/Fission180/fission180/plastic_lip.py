# SPDX-License-Identifier: LGPL-2.1-or-later
"""Lip (PLASTIC > CREATE: Lip / Groove / Lip And Groove), the document side (FreeCAD, no Qt: the
dialog, the golden-model builder and headless tests use it). Numbers and checks:
plastic_lip_core.py.

One Lip is one timeline step, like Fusion's:

  the lead      LipFeature, a step of the body the picked edges are on: the lip joined on
                its rim (Lip, Lip And Groove) or the groove cut in it (Groove, or Lip And
                Groove with Swap)
  a follower    LipGrooveFollower (Lip And Groove only), a hidden step of the touching body
                (modify_bodies' ModifyFollower: it rolls back, is suppressed, moved and
                deleted with the lead): the groove cut there (or the lip, with Swap)

The section is built from the picked edges by 2D offsets in the rim's plane (the flat face
the edges bound, the parting face), extruded along the pull direction (the rim's outward
normal, or a picked plane's normal); drafted sides are ruled lofts between the offsets at
the bottom and at the top. Values linked to the plastic rule follow the component's rule
until a value is typed (meta "linked").

Saved documents store "fission180.plastic_lip.LipFeature" and
"fission180.plastic_lip.LipGrooveFollower": keep the names and the properties.
"""

import FreeCAD as App

from . import bodies, edge_faces, log, modify_bodies, plastic, stood
from . import plastic_lip_core as core
from .plastic_snap import assign_shape, follower_execute
from . import blend_beside, merge_faces, some_picks
from .i18n import tr, trn

V = App.Vector
FP_TYPE = "PartDesign::FeaturePython"
KIND = "Lip"
FOLLOWER_KIND = "LipGroove"
META = "Fission180Lip"
WARNING = "Fission180Warning"
# the flat face that carries the lip, where whoever made it said which one (option "rim_face"; an
# edge between two flat faces does not tell: the narrow one is taken then)
RIM_FACE = "RimFace"
FACE_GONE = tr("The face that carries the lip is gone after an earlier change: edit the Lip and pick the edges again.")
TOL = 1e-6

PROPS = [
    # no-tr: begin (property descriptions stay English)
    ("LipType", "type", core.TYPE_TITLES, "Lip, Groove or Lip And Groove"),
    ("GuideType", "guide", core.GUIDE_TITLES, "Pull Direction or Face Guide"),
    ("Swap", "swap", "bool", "Lip And Groove: the lip on the other body"),
    ("LipWidth", "lip_width", "length", "Width of the lip from the edges"),
    ("LipHeight", "lip_height", "length", "Height of the lip above the rim"),
    ("Clearance", "clearance", "length", "Groove wider than the lip on each side"),
    ("ClearanceHeight", "clearance_height", "length", "Groove deeper than the lip"),
    ("GrooveWidth", "groove_width", "length", "Groove: its width"),
    ("GrooveDepth", "groove_depth", "length", "Groove: its depth"),
    ("InnerDraft", "inner_draft", "angle", "Draft of the side at the edges"),
    ("OuterDraft", "outer_draft", "angle", "Draft of the side away from the edges"),
    ("TipRadius", "tip_radius", "length", "Round on the lip's top edges"),
    ("RootRadius", "root_radius", "length", "Blend where the lip meets the rim"),
    # no-tr: end
]
PROP_OF = {key: prop for prop, key, _k, _d in PROPS}


class LipError(ValueError):
    """A lip cannot be built; the message says why and what to try."""


class NotFlatError(LipError):
    """The picked edges are on no flat rim (they may be on a curved or stepped one)."""


def _edge_gone(edge):
    return tr("Edge {edge} is gone after an earlier change: edit the Lip and pick the edges again.", edge=edge)


def _not_one_chain(edges):
    """Why the picked edges are no rim: how many chains they make (the whole top of a shelled
    box: its outer and its inner outline)."""
    import Part

    text = tr("The picked edges must join end to end into one chain.")
    try:
        sizes = [len(chain) for chain in Part.sortEdges([e.copy() for e in edges])]
    except Exception:
        return text
    if len(sizes) < 2:
        return text
    edges_of = str(sizes[0])
    for size in sizes[1:6]:
        edges_of = tr("{first} and {second}", first=edges_of, second=size)
    return trn(
        "The picked edges must join end to end into one chain: these make {n} separate one (of {sizes} edges). Pick the outer or the inner outline.",
        "The picked edges must join end to end into one chain: these make {n} separate ones (of {sizes} edges). Pick the outer or the inner outline.",
        len(sizes), sizes=edges_of,
    )


# -- the rim the edges lie on ----------------------------------------------------------------------
class Rim:
    """The picked edges as one wire on the flat rim face (design coordinates): wire, closed,
    face (the rim), normal (out of the material), side (+1/-1: the offset sign towards the
    rim face), wall (about the rim's width). A rim that is not flat: plastic_lip_curved."""

    curved = False

    def __init__(self, shape, edges, wanted=None):
        """wanted: the face that is the rim, where the edges lie on two flat faces."""
        import Part

        self.wanted = wanted
        if not edges:
            raise LipError(tr("Pick the edges of the rim where the two halves meet."))
        try:
            sorted_edges = Part.__sortEdges__([e.copy() for e in edges])
            wire = Part.Wire(sorted_edges)
        except Exception:
            raise LipError(_not_one_chain(edges))
        if len(wire.Edges) != len(edges):
            raise LipError(_not_one_chain(edges))
        self.wire = wire
        self.shape = shape
        self.edges = list(edges)
        self.closed = wire.isClosed()
        self.faces = []
        first = self._rim_face(shape, edges)
        u0, u1, v0, v1 = first.ParameterRange
        n = first.normalAt(0.5 * (u0 + u1), 0.5 * (v0 + v1))
        self.face = first if len(self.faces) == 1 else _fused(self.faces)
        self.normal = V(n.x, n.y, n.z)
        self.normal.normalize()
        self.side = self._side()
        self.wall = self._wall()

    def _wall(self):
        """The rim's width across from the middle of the first edge (the wall thickness
        there), or None."""
        import Part

        try:
            edge = self.wire.Edges[0]
            t = 0.5 * (edge.FirstParameter + edge.LastParameter)
            mid = edge.valueAt(t)
            along = V(edge.tangentAt(t))
            along.normalize()
            across = self.normal.cross(along)
            best = None
            for direction in (across, across * -1.0):
                seg = Part.LineSegment(mid, mid + direction * 1000.0).toShape()
                for piece in self.face.common(seg).Edges:
                    ends = [v.Point for v in piece.Vertexes]
                    if any((q - mid).Length < 1e-6 for q in ends):
                        best = piece.Length if best is None else max(best, piece.Length)
            return best
        except Exception:
            return None

    def _rim_face(self, shape, edges):
        """The flat rim the edges bound: one face, or several faces in one plane (a rim split
        by a notch or a step of the same height). Sets self.faces; returns the face whose
        normal is the rim's (the others are in its plane)."""
        import Part

        def planar_faces(edge):
            return [
                f
                for f in shape.ancestorsOfType(edge, Part.Face)
                if type(f.Surface).__name__ == "Plane"
            ]

        def normal(face):
            u0, u1, v0, v1 = face.ParameterRange
            m = face.normalAt(0.5 * (u0 + u1), 0.5 * (v0 + v1))
            return V(m.x, m.y, m.z)

        rims = []
        for first in planar_faces(edges[0]):
            n0 = normal(first)
            origin = first.Vertexes[0].Point
            chosen = []
            for edge in edges:
                found = None
                for face in planar_faces(edge):
                    same = normal(face).dot(n0) > 1.0 - 1e-9
                    if same and abs((face.Vertexes[0].Point - origin).dot(n0)) < 1e-6:
                        found = face
                        break
                if found is None:
                    break
                if not any(found.isSame(f) for f in chosen):
                    chosen.append(found)
            else:
                rims.append((first, chosen))
        if self.wanted is not None:
            rims = [row for row in rims if any(f.isSame(self.wanted) for f in row[1])]
            if not rims:
                raise LipError(tr("The edges do not all lie on the flat face that is to carry the lip."))
        if rims:
            # a straight edge lies on the wall beside it as well: the rim is the narrow one
            # (the lip stood out of the wall when the part listed the wall first)
            areas = [sum(f.Area for f in chosen) for _first, chosen in rims]
            pick = 0 if areas[0] <= 1.5 * min(areas) else areas.index(min(areas))
            first, self.faces = rims[pick]
            return first
        raise NotFlatError(
            tr("The edges must all lie on the flat rim of the body (where the two halves meet), "
            "in one plane. Pick the inside edges of the rim.")
        )

    def slab(self, a, b, move):
        """The band (a, b) swept by the vector `move`."""
        return self.band(a, b).extrude(move)

    def height(self, point):
        """How far `point` is out of the rim's plane."""
        return (point - self.wire.Vertexes[0].Point).dot(self.normal)

    def far(self, point):
        """How far `point` is from the picked edges."""
        import Part

        return self.wire.distToShape(Part.Vertex(point))[0]

    def offset(self, d):
        """The chain offset by d in the rim's plane (d > 0: away from ... see band())."""
        if abs(d) < 1e-9:
            return self.wire
        return self.wire.makeOffset2D(d, 2, False, not self.closed)

    def _skin(self, d):
        """The flat face between the open chain and its offset by d (one side or the other
        by the sign). A straight chain has no plane of its own for the 2D offset: its band is
        the rectangle beside it in the rim's plane."""
        import Part

        try:
            return self.wire.makeOffset2D(d, 2, True, True)
        except Exception:
            pass
        start = self.wire.OrderedVertexes[0].Point
        end = self.wire.OrderedVertexes[-1].Point
        along = end - start
        if along.Length < TOL or any(
            type(e.Curve).__name__ not in ("Line", "LineSegment") for e in self.wire.Edges
        ):
            raise LipError(tr("These edges give no flat band: pick edges of the flat rim."))
        along.normalize()
        side = self.normal.cross(along) * d
        return Part.Face(Part.makePolygon([start, end, end + side, start + side, start]))

    def band(self, a, b):
        """The flat face between a and b mm from the edges, towards the rim (a < b)."""
        import Part

        s = self.side
        if self.closed:
            # which offset is the bigger loop depends on the wire's direction (a rectangle's
            # + offset grows, a circle's from a face's rim can shrink): the bigger face is
            # the outside of the band
            fa = Part.Face(self.offset(s * a))
            fb = Part.Face(self.offset(s * b))
            outer, inner = (fa, fb) if fa.Area > fb.Area else (fb, fa)
            return _one_face(outer.cut(inner))
        if a >= -1e-9:
            face = self._skin(s * b)
            if a > 1e-9:
                face = face.cut(self._skin(s * a))
            return _one_face(face)
        return _one_face(self._skin(s * b).fuse(self._skin(s * a)))

    def _side(self):
        """+1 when a positive offset grows towards the rim face, else -1."""
        try:
            probe = 0.01 * max(self.face.BoundBox.DiagonalLength, 1.0)
            probe = min(probe, 0.05)
            best = None
            for s in (1, -1):
                self.side = s
                band = self.band(0.0, probe)
                share = band.common(self.face).Area / max(band.Area, TOL)
                if best is None or share > best[1]:
                    best = (s, share)
            return best[0]
        except Exception:
            return 1

    def fits(self, a, b):
        """True when the band (a, b) lies on the rim face."""
        band = self.band(a, b)
        return band.common(self.face).Area >= band.Area * (1.0 - 1e-4) - 1e-6


def _fused(faces):
    """Coplanar faces as one shape (one face where they join)."""
    try:
        out = faces[0]
        for face in faces[1:]:
            out = out.fuse(face)
        return _one_face(merge_faces.refined(out))
    except Exception:
        import Part

        return Part.makeCompound(faces)


def _one_face(shape):
    """A band as one face when it is one (a cut or fuse of faces gives a shell)."""
    try:
        if shape.ShapeType == "Face":
            return shape
        faces = shape.Faces
        if len(faces) > 1:
            faces = merge_faces.refined(shape).Faces
        if len(faces) == 1:
            return faces[0]
    except Exception:
        pass
    return shape


def section_solid(rim, bottom, top, height, vector):
    """The solid swept from the band `bottom` at the rim to the band `top` at `height`, along
    `vector` (unit; height measured along it)."""
    import Part

    if rim.curved:
        return rim.section(bottom, top, height, vector)
    move = vector * height
    if abs(bottom[0] - top[0]) < 1e-9 and abs(bottom[1] - top[1]) < 1e-9:
        return rim.band(*bottom).extrude(move)

    def lifted(wire):
        w = wire.copy()
        w.translate(move)
        return w

    s = rim.side
    if rim.closed:
        first = (s * bottom[0], s * top[0])
        second = (s * bottom[1], s * top[1])
        grows = Part.Face(rim.offset(second[0])).Area > Part.Face(rim.offset(first[0])).Area
        outer, inner = (second, first) if grows else (first, second)
        try:
            big = Part.makeLoft([rim.offset(outer[0]), lifted(rim.offset(outer[1]))], True, True)
            small = Part.makeLoft([rim.offset(inner[0]), lifted(rim.offset(inner[1]))], True, True)
            return big.cut(small)
        except Exception as exc:
            raise LipError(
                tr("The drafted section could not be built here ({error}): set the drafts to 0.", error=str(exc))
            )
    try:
        low = rim.band(*bottom)
        high = rim.band(*top)
        return Part.makeLoft([low.OuterWire, lifted(high.OuterWire)], True, True)
    except Exception as exc:
        raise LipError(
            tr("Drafts on an open chain could not be built ({error}): set the drafts to 0 or pick the "
            "whole loop.", error=str(exc))
        )


def round_tip(solid, rim, height, up, radius):
    """The lip with its top edges rounded (the edges `height` from the rim along `up`, the
    rim's normal on the lip's side); (shape, note)."""
    if radius <= 1e-9:
        return solid, ""
    top = []
    sign = 1.0 if up.dot(rim.normal) > 0 else -1.0

    def at_the_top(point):
        found = rim.height(point)
        return found is not None and abs(found * sign - height) < 1e-5 * (100 if rim.curved else 1)

    for edge in solid.Edges:
        if all(at_the_top(v.Point) for v in edge.Vertexes):
            if at_the_top(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))):
                top.append(edge)
    if rim.curved:  # (not the lines across the top where one rim face runs into the next)
        top = [e for e in top if _is_corner(solid, e)]
    try:
        out = solid.makeFillet(radius, top)
        if out.isValid():
            return out, ""
    except Exception:
        pass
    return solid, tr("the tip radius could not be made: try a smaller one")


def _is_corner(solid, edge):
    """The two faces at `edge` meet at an angle there."""
    import Part

    try:
        mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        normals = []
        for face in solid.ancestorsOfType(edge, Part.Face):
            u, v = face.Surface.parameter(mid)
            normals.append(V(face.normalAt(u, v)))
        return len(normals) == 2 and normals[0].dot(normals[1]) < 0.99
    except Exception:
        return True


def direction_of(rim, picked=None):
    """The unit pull vector: the rim's outward normal, or a picked direction turned to the
    same side."""
    if picked is None:
        return V(rim.normal)
    d = V(picked)
    if d.Length < TOL:
        return V(rim.normal)
    d.normalize()
    if d.dot(rim.normal) < 0:
        d = d * -1.0
    if d.dot(rim.normal) < 0.2:
        raise LipError(tr("The pull direction runs along the rim: pick a plane across it."))
    return d


def _leaned(section, sign, lean):
    """A (bottom, top, height) section with its top moved along with a leaning wall."""
    import math

    bottom, top, h = section
    if abs(lean) < 1e-12:
        return section
    shift = sign * h * math.tan(math.radians(lean))
    return bottom, (top[0] + shift, top[1] + shift), h


def tools(rim, options, pull, lean=0.0):
    """{"lip": (solid, extrusion sign), "groove": (solid, sign)}: the lip and the groove of
    the options in design coordinates. Sign +1: on the out-of-material side of the rim (the
    picked body's lip, the other body's groove), -1: into the picked body."""
    o = options
    out = {}
    scale = 1.0 / max(pull.dot(rim.normal), 1e-6)
    if o["type"] in ("lip", "lip_and_groove"):
        sign = -1 if (o["type"] == "lip_and_groove" and o["swap"]) else 1
        bottom, top, h = _leaned(core.lip_section(o), sign, lean)
        vector = pull * sign
        solid = section_solid(rim, bottom, top, h * scale, vector)
        solid, note = round_tip(solid, rim, h, rim.normal * sign, o.get("tip_radius", 0.0))
        out["lip"] = (solid, sign, note)
    if o["type"] in ("groove", "lip_and_groove"):
        if o["type"] == "groove":
            sign = -1
        else:
            sign = 1 if not o["swap"] else -1
        bottom, top, d = _leaned(core.groove_section(o), sign, lean)
        vector = pull * sign
        out["groove"] = (section_solid(rim, bottom, top, d * scale, vector), sign, "")
    return out


SHOULDER = 0.01  # mm of rim the lip / groove must leave beside it


def check_fit(rim, options):
    """The refusal text when the lip / groove does not lie on the rim, or ""."""
    o = options
    groove = o["type"] == "groove"
    a, b = core.groove_section(o)[0] if groove else core.lip_section(o)[0]
    # strictly less: a lip as wide as the wall leaves no shoulder, and its groove would cut
    # the other body's wall right through
    if rim.fits(a, b + SHOULDER):
        return ""
    width = "%.2f" % (o["groove_width"] if groove else o["lip_width"])
    if not rim.wall:
        if groove:
            return tr("Groove Width ({width} mm) must be less than the wall at the selected edges.", width=width)
        return tr("Lip Width ({width} mm) must be less than the wall at the selected edges.", width=width)
    wall = "%.2f" % rim.wall
    if groove:
        return tr(
            "Groove Width ({width} mm) must be less than the wall ({wall} mm) at the selected edges.",
            width=width,
            wall=wall,
        )
    return tr(
        "Lip Width ({width} mm) must be less than the wall ({wall} mm) at the selected edges.", width=width, wall=wall
    )


def groove_trouble(shape, rim, options, groove, sign):
    """The refusal text when the groove would take the whole wall of `shape` away (the body it
    is cut in), or "": nothing of the wall left beside its mouth (the lip and the clearance
    together as wide as the wall), or nothing under its bottom (deeper than the part). The cut
    then left a lid without its rim, and the step said it was made."""
    into = rim.normal * (0.05 * sign)
    try:
        if groove.common(shape).Volume < 1e-9:
            return ""  # (they do not touch any more: nothing is cut)
        edge = core.groove_section(options)[0][1]
        beside = rim.slab(edge, edge + 0.05, into)
        left = beside.common(shape).Volume
        ahead = groove.copy()
        ahead.translate(into)
        under = ahead.cut(groove).common(shape).Volume
    except Exception:
        return ""  # (no band beside it: the lip's own checks speak)
    alone = options["type"] == "groove"
    if left < 1e-9:
        if alone:
            return ""  # (check_fit's words)
        return (
            tr("The groove is as wide as the other body's wall (Lip Width and Clearance, {width} mm "
            "together): make one of them smaller.", width="%.2f" % ((options["lip_width"] + options["clearance"],)))
        )
    if under < 1e-9:
        if alone:
            return tr("The groove would go right through the part: make Groove Depth smaller.")
        return tr("The groove would go right through the other body: make Lip Height smaller.")
    return ""


def inner_loop(shape, name):
    """["EdgeN", ...] of the inside edge of the face `name` (its one inner loop: a rim's
    inside edge), or None when it has no single inner loop."""
    try:
        face = shape.getElement(name)
        outer = face.OuterWire
        inner = [w for w in face.Wires if not w.isSame(outer)]
        if len(inner) != 1:
            return None
        names = []
        for edge in inner[0].Edges:
            number = edge_faces.edge_number(shape, edge)
            if number is not None:
                names.append("Edge%d" % number)
        return names or None
    except Exception:
        return None


def tangent_chain(shape, name):
    """The edge `name` and the edges joined to it end to end with no corner (tangent), as
    names: Fusion's tangent chain of a rim's edges."""
    import math

    edges = shape.Edges
    try:
        start = int(name[4:]) - 1
    except ValueError:
        return [name]
    limit = math.cos(math.radians(1.0))
    chain = [start]
    frontier = [start]

    def ends(edge):
        a, b = edge.FirstParameter, edge.LastParameter
        return [(edge.valueAt(a), edge.tangentAt(a)), (edge.valueAt(b), edge.tangentAt(b))]

    while frontier:
        i = frontier.pop()
        for p, t in ends(edges[i]):
            for j, other in enumerate(edges):
                if j in chain:
                    continue
                for q, u in ends(other):
                    if (p - q).Length > 1e-6:
                        continue
                    tn, un = V(t), V(u)
                    if tn.Length < 1e-12 or un.Length < 1e-12:
                        continue
                    tn.normalize()
                    un.normalize()
                    if abs(tn.dot(un)) >= limit:
                        chain.append(j)
                        frontier.append(j)
                    break
    return ["Edge%d" % (i + 1) for i in sorted(chain)]


# -- options on a feature --------------------------------------------------------------------------
def options_of(obj):
    meta = bodies.load_meta(obj, META)
    out = core.defaults()
    for prop, key, kind, _doc in PROPS:
        if prop not in obj.PropertiesList:
            continue
        value = getattr(obj, prop)
        if isinstance(kind, dict):
            titles = {v: k for k, v in kind.items()}
            out[key] = titles.get(value, out[key])
        elif kind in ("length", "angle"):
            out[key] = float(value.Value if hasattr(value, "Value") else value)
        else:
            out[key] = bool(value)
    out["linked"] = list(meta.get("linked", out["linked"]))
    if meta.get("direction"):
        out["direction"] = tuple(meta["direction"])
    link = getattr(obj, RIM_FACE, None)
    if link and link[1]:
        out["rim_face"] = link[1][0].lstrip("?")
    return out


def _set(obj, prop, value):
    try:
        current = getattr(obj, prop)
        current = current.Value if hasattr(current, "Value") else current
        if current == value:
            return
    except Exception:
        pass
    setattr(obj, prop, value)


def write_options(obj, options):
    for prop, key, kind, _doc in PROPS:
        if key not in options:
            continue
        value = options[key]
        if isinstance(kind, dict):
            _set(obj, prop, kind[value])
        elif kind in ("length", "angle"):
            _set(obj, prop, float(value))
        else:
            _set(obj, prop, bool(value))
    meta = bodies.load_meta(obj, META)
    meta["linked"] = list(options.get("linked", []))
    meta["direction"] = list(options["direction"]) if options.get("direction") else None
    bodies.save_meta(obj, META, meta)
    if options.get("rim_face") or getattr(obj, RIM_FACE, None):
        bodies.add_prop(obj, "App::PropertyLinkSub", RIM_FACE, "Lip")
        face = options.get("rim_face")
        setattr(obj, RIM_FACE, (obj.BaseFeature or obj.Edges[0], [face]) if face else None)


def rule_of(body):
    try:
        return plastic.rule_for_body(body)
    except Exception:
        return None


def assigned_rule(body):
    """The rule the body's component has, or None. A finished step follows only that one: with
    none assigned it followed the default rule of whoever opened the design, and changed shape
    when another was set as default (2026-12-22; Boss and Rest did not)."""
    try:
        return plastic.rule_for_body(body, fallback=False)
    except Exception:
        return None


def current_options(obj):
    options = options_of(obj)
    rule = assigned_rule(bodies.body_of(obj))
    return options if rule is None else core.follow_rule(options, rule)


def sync_linked(obj, options):
    for key in options.get("linked", []):
        prop = PROP_OF.get(key)
        if prop is None:
            continue
        try:
            current = getattr(obj, prop)
            current = float(current.Value if hasattr(current, "Value") else current)
            if abs(current - options[key]) > 1e-9:
                setattr(obj, prop, options[key])
        except Exception:
            pass


def _note(obj, text):
    try:
        if WARNING not in obj.PropertiesList:
            if not text:
                return
            obj.addProperty(
                "App::PropertyString", WARNING, "Fission180", "Timeline warning", 4 | 16
            )
        if getattr(obj, WARNING) != text:
            setattr(obj, WARNING, text)
    except Exception:
        pass


def picked_edges(obj):
    """The picked edges (design coordinates) and the shape they are on."""
    link = obj.Edges
    if not link or link[0] is None:
        raise LipError(tr("The Lip's edges are gone: edit the Lip and pick the rim's edges again."))
    gone = some_picks.lost_pick(obj, "Edges")
    if gone:
        raise LipError(_edge_gone(gone))
    if some_picks.lost_pick(obj, RIM_FACE):
        raise LipError(FACE_GONE)
    source, names = link[0], [n.lstrip("?") for n in link[1] if n]
    shape = bodies.global_shape(source)
    edges = []
    for name in names:
        try:
            edges.append(shape.getElement(name))
        except Exception:
            raise LipError(_edge_gone(name))
    return shape, edges


def make_rim(shape, edges, options=None, body=None):
    """The rim the edges lie on: flat (Rim), or curved or stepped (plastic_lip_curved)."""
    from .plastic_lip_curved import rim_on

    direction = (options or {}).get("direction") if (options or {}).get("guide") != "face" else None
    turns = []
    if (options or {}).get("rim_face"):
        try:
            wanted = shape.getElement(options["rim_face"])
        except Exception:
            raise LipError(FACE_GONE)
        return Rim(shape, edges, wanted)
    if body is not None:
        place = stood.place_of(body)
        if not place.Rotation.isIdentity():
            turns.append(place.Rotation)
    try:
        rim = Rim(shape, edges)
    except NotFlatError:
        return rim_on(shape, edges, direction, turns)
    if not rim.closed and not _one_line(edges):
        # edges that run up and down along a flat wall lie in the wall's plane too: the lip
        # stands on the curved rim, the narrow one of the two
        try:
            other = rim_on(shape, edges, direction, turns)
        except Exception:
            return rim
        if other.wall and rim.wall and rim.wall > 1.5 * other.wall:
            return other
    return rim


def _one_line(edges):
    """True when the edges make one straight line."""
    ends = [v.Point for e in edges for v in e.Vertexes]
    if not all(type(e.Curve).__name__ in ("Line", "LineSegment") for e in edges):
        return False
    far = max(ends, key=lambda p: (p - ends[0]).Length)
    way = far - ends[0]
    return all((p - ends[0]).cross(way).Length < 1e-6 * way.Length for p in ends)


def rim_of(obj, options=None):
    shape, edges = picked_edges(obj)
    return make_rim(shape, edges, options or options_of(obj), bodies.body_of(obj))


def rim_of_names(feature, names=None, options=None):
    """The rim of the feature's edges, or of other edge names on the same step."""
    if names is None:
        return rim_of(feature, options)
    shape = bodies.global_shape(feature.BaseFeature)
    edges = [shape.getElement(n) for n in names]
    return make_rim(shape, edges, options or options_of(feature), bodies.body_of(feature))


def pull_of(rim, options):
    """The unit pull vector of the options: Face Guide follows the walls (checked here; the
    section is extruded along the rim's normal and leaned by lean_of); Pull Direction takes
    a picked direction (meta "direction") or the rim's normal."""
    if options.get("guide") == "face":
        wall_lean(rim)
        return V(rim.normal)
    return direction_of(rim, V(*options["direction"]) if options.get("direction") else None)


def lean_of(rim, options):
    """Degrees the section leans towards the rim per unit of height (Face Guide), else 0."""
    return wall_lean(rim) if options.get("guide") == "face" else 0.0


def wall_lean(rim, tol=0.05):
    """The angle (degrees) the wall beside the picked edges leans by: going away from the
    material along the rim's normal, the wall's face moves towards the rim by tan(angle) per
    mm (a cavity drafted wider at its opening: positive). Face Guide keeps the section at
    that angle. Refused when the walls along the chain lean by different angles."""
    import math

    import Part

    n = rim.normal
    found = []
    for edge in rim.edges:
        try:
            faces = rim.shape.ancestorsOfType(edge, Part.Face)
            mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        except Exception:
            continue
        for face in faces:
            if any(face.isSame(f) for f in rim.faces):
                continue
            try:
                u, v = face.Surface.parameter(mid)
                m = face.normalAt(u, v)
            except Exception:
                continue
            m = V(m.x, m.y, m.z)
            if m.Length < 1e-12:
                continue
            m.normalize()
            found.append(math.degrees(math.asin(max(-1.0, min(1.0, m.dot(n))))))
    if not found:
        raise LipError(tr("Face Guide needs the wall beside the edges: use Pull Direction."))
    if max(found) - min(found) > tol:
        raise LipError(
            tr("Face Guide follows the wall beside the edges, and these walls lean by different "
            "angles ({least} to {most} degrees): use Pull Direction, or pick edges along walls of "
            "one draft.", least="%.2f" % (min(found),), most="%.2f" % (max(found),))
        )
    return sum(found) / len(found)


class LipFeature:
    """The Lip step (in the body of the picked edges). Saved documents store
    "fission180.plastic_lip.LipFeature": keep the name stable."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Lip", doc)
                return True
            return False

        add("App::PropertyLinkSub", "Edges", "The rim's edges")  # no-tr
        defaults = core.defaults()
        for prop, key, kind, doc in PROPS:
            if isinstance(kind, dict):
                if add("App::PropertyEnumeration", prop, doc):
                    setattr(obj, prop, list(kind.values()))
                    setattr(obj, prop, kind[defaults[key]])
            elif kind == "length":
                if add("App::PropertyLength", prop, doc):
                    setattr(obj, prop, defaults[key])
            elif kind == "angle":
                if add("App::PropertyAngle", prop, doc):
                    setattr(obj, prop, defaults[key])
            elif add("App::PropertyBool", prop, doc):
                setattr(obj, prop, defaults[key])
        if add("App::PropertyBool", "Refine", "Merge coplanar faces, like Fusion"):  # no-tr
            obj.Refine = True
        bodies.mark(obj, KIND)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.step
    def execute(self, obj):
        base = obj.BaseFeature
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            bodies.pass_through(obj)
            raise LipError(tr("A Lip needs a part: make the part first."))
        try:
            options = current_options(obj)
            sync_linked(obj, options)
            shape, note = build_own(obj, options, base)
        except Exception:
            bodies.pass_through(obj)
            raise
        _note(obj, note)
        assign_shape(obj, shape)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def build_own(obj, options, base):
    """(the picked body's new solid in body coordinates, note)."""
    problems = core.validate(options)
    if problems:
        raise LipError(problems[0])
    rim = rim_of(obj)
    refusal = check_fit(rim, options)
    if refusal:
        raise LipError(refusal)
    pull = pull_of(rim, options)
    made = tools(rim, options, pull, lean_of(rim, options))
    result, note = apply(bodies.global_shape(base), rim, options, made, own=True)
    if not result.Solids:
        raise LipError(tr("The lip could not be joined to the part."))
    return bodies.to_local(result, bodies.body_of(obj)), note


def apply(shape, rim, options, made, own):
    """`shape` (design coordinates) with its share of the lip and groove: the picked body's
    (own) or the touching body's; then the Root Radius on a lip's root and, on a groove's
    mouth, the round that keeps the clearance to it. (shape, note)."""
    result = shape
    note = ""
    roles = []
    for role, (solid, sign, extra) in made.items():
        mine = (
            (sign > 0 if role == "lip" else sign < 0)
            if own
            else (sign < 0 if role == "lip" else sign > 0)
        )
        if not mine:
            continue
        if role == "groove":
            refusal = groove_trouble(shape, rim, options, solid, sign)
            if refusal:
                raise LipError(refusal)
        result = result.fuse(solid) if role == "lip" else result.cut(solid)
        note = extra or note
        roles.append(role)
    try:
        result = merge_faces.refined(result)
    except Exception:
        pass
    r = options.get("root_radius", 0.0)
    if r > 1e-9 and options["type"] != "groove":
        b = options["lip_width"]
        if "lip" in roles:
            result, extra = _round_at(result, rim, b, r)
            note = extra or note
        if "groove" in roles:
            result, extra = _round_at(result, rim, b + options["clearance"], r, mouth=True)
            note = extra or note
    return result, note


def _round_at(shape, rim, offset, radius, mouth=False):
    """Round the edges of `shape` lying in the rim's plane `offset` mm from the picked chain
    (the lip's root, a groove's `mouth`); (shape, note)."""

    level = 1e-3 if rim.curved else 1e-5
    even = 1e-2 if rim.curved else 1e-4

    def on_the_rim(point):
        found = rim.height(point)
        return found is not None and abs(found) < level

    edges = []
    for edge in shape.Edges:
        try:
            mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
            points = [v.Point for v in edge.Vertexes] + [mid]
            if not all(on_the_rim(q) for q in points):
                continue
            # the middle at that offset; the ends at least that far (a sharp corner of the
            # offset loop lies offset / sin(half its angle) from the chain's corner)
            far = [rim.far(q) for q in points]
            if abs(far[-1] - offset) < even and all(f > offset - even for f in far[:-1]):
                edges.append(edge)
        except Exception:
            continue
    if not edges:
        return shape, ""
    try:
        out = blend_beside.round_edges(shape, edges, radius)
        if out.isValid() and out.Solids:
            return out, ""
    except Exception:
        pass
    if mouth:
        return shape, tr("the groove's mouth could not be rounded: try a smaller Root Radius")
    return shape, tr("the root radius could not be rounded: try a smaller Root Radius")


class LipGrooveFollower(modify_bodies._Follower):
    """The groove (or, with Swap, the lip) a Lip And Groove makes in the touching body. Saved
    documents store "fission180.plastic_lip.LipGrooveFollower": keep the name stable."""

    KIND = FOLLOWER_KIND

    @stood.step
    def execute(self, obj):
        follower_execute(self, obj)

    def build(self, obj, lead, base_shape):
        options = current_options(lead)
        problems = core.validate(options)
        if problems:
            raise LipError(problems[0])
        if options["type"] != "lip_and_groove":
            return base_shape
        rim = rim_of(lead)
        pull = pull_of(rim, options)
        made = tools(rim, options, pull, lean_of(rim, options))
        body = bodies.body_of(obj)
        place = stood.place_of(body) if body is not None else App.Placement()
        shape = bodies.baked(base_shape)
        if not place.isIdentity():
            shape.transformShape(place.toMatrix(), True)
        result, note = apply(shape, rim, options, made, own=False)
        modify_bodies._set_note(obj, note)
        if not place.isIdentity():
            result = result.copy()
            result.transformShape(place.inverse().toMatrix(), True)
        return result


def find_mate(doc, own_body, rim, options, lead=None):
    """The body touching the rim (for Lip And Groove): the one a thin slab on the rim's band
    on the far side cuts most, or None. A body that already has `lead`'s groove (or lip) is
    looked at as it was before it."""
    a, b = core.lip_section(options)[0]
    probe = rim.slab(a, b, rim.normal * 0.05)
    best, best_value = None, 1e-9
    for body in bodies.solid_bodies(doc):
        if body is own_body:
            continue
        try:
            shape = bodies.global_shape(_before(lead, body))
            value = probe.common(shape).Volume
        except Exception:
            continue
        if value > best_value:
            best, best_value = body, value
    return best


def _before(lead, body):
    """`body`, or the step before `lead`'s follower in it (the body without its change)."""
    if lead is None:
        return body
    follower = modify_bodies.follower_in(lead, body)
    if follower is not None and follower.BaseFeature is not None:
        return follower.BaseFeature
    return body


# -- making and editing ----------------------------------------------------------------------
def is_lip(obj):
    try:
        return (
            obj is not None and getattr(obj, "Fission180Type", "") == KIND and obj.TypeId == FP_TYPE
        )
    except Exception:
        return False


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .plastic_lip_ui import ViewProviderLip

        ViewProviderLip(obj.ViewObject)
    except Exception:
        pass


def _face_still_fits(shape, names, options):
    """The options, without the face that was to carry the lip when other edges were picked since."""
    if options.get("rim_face"):
        try:
            face = shape.getElement(options["rim_face"])
            on = [any(e.isSame(shape.getElement(n)) for e in face.Edges) for n in names]
        except Exception:
            on = [False]
        if not all(on):
            options = {k: v for k, v in options.items() if k != "rim_face"}
    return options


def _merge(options, given, rule):
    opts = core.defaults(rule)
    opts.update(options or {})
    opts.update(given or {})
    if "linked" not in (given or {}):
        for key in given or {}:
            if key in core.RULE_FIELDS:
                opts = core.unlink(opts, key)
    return opts


def preflight(source, names, options, mate=None):
    """Check what make() would build without making anything: (rim, mate body, options).
    Raises LipError with the reason."""
    body = bodies.body_of(source)
    opts = _merge(None, options, rule_of(body))
    problems = core.validate(opts)
    if problems:
        raise LipError(problems[0])
    shape = bodies.global_shape(source)
    edges = [shape.getElement(n) for n in names]
    opts = _face_still_fits(shape, names, opts)
    rim = make_rim(shape, edges, opts, body)
    refusal = check_fit(rim, opts)
    if refusal:
        raise LipError(refusal)
    pull = pull_of(rim, opts)
    if opts["type"] == "lip_and_groove" and mate is None:
        mate = find_mate(source.Document, body, rim, opts)
        if mate is None:
            raise LipError(
                tr("Lip And Groove needs the other half touching the rim along the selected "
                "edges: no body touches it there (or use Lip alone).")
            )
    _check_groove(shape, mate, rim, opts, pull)
    return rim, mate, opts


def _check_groove(own, mate, rim, options, pull):
    """Raise LipError when the groove would take the wall it is cut in away (own: the picked
    body's shape before the lip; mate: the touching body, or the step before the groove)."""
    if options["type"] == "lip":
        return
    solid, sign, _note_text = tools(rim, options, pull, lean_of(rim, options))["groove"]
    if sign > 0 and mate is None:
        return
    cut_in = own if sign < 0 else bodies.global_shape(mate)
    refusal = groove_trouble(cut_in, rim, options, solid, sign)
    if refusal:
        raise LipError(refusal)


def make(source, names, options=None, mate=None, name="Lip"):
    """A new Lip on the edges `names` of `source` (the body's step the edges were picked on,
    usually its Tip). Not recomputed. Returns the lead feature."""
    body = bodies.body_of(source)
    if body is None:
        raise LipError(tr("The edges must belong to a body."))
    rim, mate, opts = preflight(source, names, options, mate)
    feature = bodies.insert_after_tip(body, FP_TYPE, name)
    LipFeature(feature)
    _attach_view_provider(feature)
    feature.Edges = (feature.BaseFeature or source, list(names))
    write_options(feature, opts)
    set_mate(feature, mate, opts)
    log("lip '%s' made in %s" % (feature.Label, body.Label))
    return feature


def set_mate(feature, mate, options=None):
    options = options or options_of(feature)
    members = [(mate, None)] if mate is not None and options["type"] == "lip_and_groove" else []
    modify_bodies.sync(feature, members, LipGrooveFollower, feature.Name + "Groove", as_it_stood=False)


def mate_of(feature):
    followers = modify_bodies.followers_of(feature)
    return bodies.body_of(followers[0]) if followers else None


def update(feature, names=None, options=None, mate=False):
    """Change an existing Lip. mate False: keep the touching body; None: find it again."""
    merged = options_of(feature)
    merged.update(options or {})
    if names is not None:
        feature.Edges = (feature.BaseFeature, list(names))
        merged = _face_still_fits(feature.BaseFeature.Shape, names, merged)
    if "linked" not in (options or {}):
        for key in options or {}:
            if key in core.RULE_FIELDS:
                merged = core.unlink(merged, key)
    problems = core.validate(merged)
    if problems:
        raise LipError(problems[0])
    rim = rim_of_names(feature, names, merged)
    refusal = check_fit(rim, merged)
    if refusal:
        raise LipError(refusal)
    pull = pull_of(rim, merged)
    if mate is False:
        mate = mate_of(feature)
    groove = modify_bodies.follower_in(feature, mate) if mate is not None else None
    with stood.of(groove):  # (the touching body touches it where it stood)
        there, way = rim, pull
        if groove is not None and stood.read(groove):
            there = rim_of_names(feature, names, merged)
            way = pull_of(there, merged)
        touching = _before(feature, mate) if mate is not None else None
        _check_groove(bodies.global_shape(feature.BaseFeature), touching, there, merged, way)
    write_options(feature, merged)
    if mate is None and merged["type"] == "lip_and_groove":
        try:
            mate = find_mate(feature.Document, bodies.body_of(feature), rim, merged, feature)
        except Exception:
            mate = None
    set_mate(feature, mate, merged)
    return feature


def read(feature):
    """(edge names, options, touching body) of an existing Lip."""
    link = feature.Edges
    names = [n.lstrip("?") for n in link[1]] if link else []
    return names, options_of(feature), mate_of(feature)


def remove(feature):
    modify_bodies.remove_all(feature)
    bodies.remove_step(feature)
