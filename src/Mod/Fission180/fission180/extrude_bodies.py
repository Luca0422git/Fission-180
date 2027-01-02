# SPDX-License-Identifier: LGPL-2.1-or-later
"""One Extrude that acts on several bodies, like Fusion's (no GUI code; extrude.py calls it).

Fusion's Extrude cuts (joins, intersects) every body it passes through, and it is still one
step in the timeline. Fission 180 builds that from PartDesign pieces:

  the lead       the extrude's own feature (Pad / Pocket / Fission 180's ExtrudeFeature), in the
                 profile's body when that body takes part, else in the oldest body that does
  followers      hidden steps in the other bodies, driven by the lead (Fission180Role
                 "ExtrudeFollower", link "Source" to the lead; never a timeline step):
                   cut / intersect  an ExtrudeFollower per other body: that body cut with
                                    the lead's extrusion, or only what lies inside it kept
                   join             one CombineFeature right after the lead that merges the
                                    other bodies into the lead's body; they are then used up
                                    (hidden), like Combine's tool bodies

Revolve, Sweep and Loft act on several bodies the same way (wave 4; Fusion's "Objects To
Cut"): their feature is the lead, the followers take the lead's solid from lead_tool() and
their bodies list sits in their own meta (Fission180Revolve / Fission180Sweep / Fission180Loft);
participants_of() is their bodies_in_way() list.

The list of bodies is the lead's "bodies" (Fission180Extrude JSON): what the dialog's "Bodies
to Cut" row showed when OK was pressed. touched_bodies() finds the bodies in the way;
starts_in_material() is Fusion's automatic Cut. The timeline side (Tips, suppress, delete,
move) is in timeline_ops.py; the dialog row in extrude_ui.py; pure rules (row words, the
follower plan) in extrude_bodies_core.py.

Saved documents store "fission180.extrude_bodies.ExtrudeFollower": keep the name stable.
"""

import time

import FreeCAD as App

from . import bodies, failed_steps, log, shape_checks, stood, warn
from .extrude import (
    FOLLOWER_ROLE,
    INTERSECT_TYPE,
    ROLE,
    TOL,
    ExtrudeError,
    _mark,
    _ref_global,
    _sign1,
    extend_of,
    global_faces,
    normalize,
    options_with_defaults,
    side_two_within,
    owner_body,
    profile_normal,
    read,
    start_offset_of,
)
from . import change_log
from .piecewise import in_pieces
from .i18n import known_text, tjoin, tr

WARNING = "Fission180Warning"  # timeline_ops.WARNING: the timeline shows it in yellow
USED_UP = bodies.USED_UP  # a cut that takes all of a body: the body is used up (hidden)
VOLUME_TOL = 1e-6  # mm^3: less overlap than this is "only touching"
# Automatic Cut: at least this share of the extrusion's first 0.01 mm must lie in a body. A
# tapered column next to a face profile flares over its edge by a sliver (0.002 %), which
# turned an extrude of that face outwards into a Cut.
START_SHARE = 0.01


def _alive(obj):
    return bodies.alive(obj)


def is_follower(obj):
    return getattr(obj, ROLE, "") == FOLLOWER_ROLE


def is_merge(obj):
    """The follower of a Join: a Combine that merges the other bodies into the lead's."""
    return is_follower(obj) and getattr(obj, "Fission180Type", "") == "Combine"


def is_pieces(obj):
    """The hidden step after a New Body extrude of several separate solids
    (extrude_pieces.py): it sits right after the extrude in the extrude's own body."""
    return is_follower(obj) and getattr(obj, "Fission180Type", "") == "ExtrudePieces"


def sits_after_lead(obj):
    """A follower that sits right after its extrude in the extrude's own body: a Join's
    merge, or the pieces step of a New Body extrude of separate solids."""
    return is_merge(obj) or is_pieces(obj)


def followers_of(lead):
    """The hidden steps a multi-body extrude drives in its bodies (oldest first)."""
    if lead is None or not _alive(lead):
        return []
    found = []
    try:
        users = list(lead.InList)
    except Exception:
        return []
    for obj in users:
        if is_follower(obj) and getattr(obj, "Source", None) is lead and obj not in found:
            found.append(obj)
    return sorted(found, key=lambda o: o.ID)


def lead_of(follower):
    """The extrude a follower step belongs to (None once it was deleted)."""
    lead = getattr(follower, "Source", None)
    return lead if lead is not None and _alive(lead) else None


# -- the kinds of steps that act on several bodies ----------------------------------------
def lead_kind(obj):
    """Which Fission 180 step `obj` is when it can act on several bodies: "extrude", "revolve",
    "sweep", "loft", "hole", or "" for anything else."""
    if obj is None:
        return ""
    from . import extrude, hole, loft, revolve, sweep

    try:
        if revolve.is_revolve(obj):
            return "revolve"
        if sweep.is_sweep(obj):
            return "sweep"
        if loft.is_loft(obj):
            return "loft"
        if hole.is_hole(obj):
            return "hole"
        if extrude.is_extrude(obj):
            return "extrude"
    except Exception:
        return ""
    return ""


def _kind_module(obj):
    from . import extrude, hole, loft, revolve, sweep

    return {"revolve": revolve, "sweep": sweep, "loft": loft, "hole": hole}.get(lead_kind(obj), extrude)


def lead_meta(lead):
    return _kind_module(lead).load_meta(lead)


def _lead_save(lead, meta):
    _kind_module(lead)._save_meta(lead, meta)


def lead_operation(lead):
    """join | cut | intersect | new_body ... of a lead step."""
    kind = lead_kind(lead)
    if kind == "revolve":
        from . import revolve

        return revolve.read(lead)[2]["operation"]
    if kind == "hole":
        return "cut"
    if kind in ("sweep", "loft"):
        return _kind_module(lead).read(lead)[-1]["operation"]
    return read(lead)[1]["operation"]


def _placed_tool(lead, sub):
    """FreeCAD's tool solid of `lead` in design coordinates. It is kept in the feature's own
    coordinates: the body's placement AND the feature's own Placement (the step before it,
    e.g. a primitive that is not at the origin) go on it (wave 7, the book replay: the same
    mistake in pattern.add_sub_shape put the Geocache's coil 8 mm too high)."""
    out = bodies.baked(sub)
    place = lead.getGlobalPlacement() if owner_body(lead) is not None else lead.Placement
    if not place.isIdentity():
        out.transformShape(place.toMatrix(), True)
    return out


@stood.asked_for("lead")
def lead_tool(lead):
    """The solid a Revolve, Sweep or Loft lead adds or takes away, in design coordinates:
    FreeCAD's own tool solid (AddSubShape) when the lead is a PartDesign Revolution, Groove,
    Pipe or Loft, else the module's tool_shape from what the step was made with."""
    if "AddSubShape" in lead.PropertiesList:
        try:
            sub = lead.AddSubShape
        except Exception:
            sub = None
        if sub is not None and not sub.isNull() and sub.Solids:
            return _placed_tool(lead, sub)
    kind = lead_kind(lead)
    module = _kind_module(lead)
    if kind == "revolve":
        profiles, axis, options = module.read(lead)
        return module.tool_shape(profiles, axis, options)
    if kind == "sweep":
        profiles, path, rail, options = module.read(lead)
        return module.tool_shape(profiles, path, rail, options)
    if kind == "loft":
        profiles, rails, centerline, options = module.read(lead)
        return module.tool_shape(profiles, rails, centerline, options)
    raise ExtrudeError(tr("{step} cannot act on other bodies.", step=lead.Label))


def bodies_in_way(doc, tool, lead=None):
    """([bodies the solid `tool` (design coordinates) passes through], [bodies it passes
    through or only touches face to face]), oldest first, each body as it was before `lead`
    (the step being previewed or edited): the bodies a Revolve, Sweep or Loft acts on by
    itself, like Extrude's in_the_way."""
    if tool is None or tool.isNull() or not tool.Solids:
        return [], []
    return Way(candidate_bodies(doc, lead), tool, lead, lists=2)


SLIVER = 1e-6  # of the new solid's volume, or of the body's: a body that holds less is not gone through ...
SKIN = 1e-4  # ... nor one where what the two share is no thicker than this (mm): that is a rounding, no cut
ROUGHLY = 0.45  # how far off, at most, a volume counted along rays may be (reach_look.HELD) ...
SMALL = 0.02  # ... that is at least so much of the solid's own


def at_once(steps):
    """What a question asked in steps (a generator) returns, all steps now."""
    while True:
        try:
            next(steps)
        except StopIteration as end:
            return end.value


class Way:
    """The bodies a new step's solid (`tool`, design coordinates) meets, each asked only when it matters and
    only as much as it matters: way[0] the bodies it passes through, way[1] those of them and of the bodies it only
    touches that a Join may change, way[2] (an extrusion) those it really overlaps; all oldest first. Reads like
    the tuple of lists it was until 2026-12-29, when all three were worked out for every body with a boolean
    each: the dialog of a cut never asks which bodies are only touched, and a Join asks nothing of the bodies of
    other components."""

    def __init__(self, candidates, tool, lead=None, lists=3, curves=(), inner=None, real=None):
        self.tool = tool
        self.lead = lead
        self.curves = curves  # the profile's edges (_curve_contact), or what gives them
        self.enough = max(VOLUME_TOL, tool.Volume * SLIVER)  # (less is a sliver: it does not count)
        self._inner, self._inner_points = inner, None  # gives points inside the tool, asked for once
        self._real_fn, self._real = real, None
        self._count = lists
        self._lists = {}
        self.spent = 0.0  # seconds
        reach = tool.BoundBox
        self.near = []
        for body, shape in candidates:
            try:
                gap = _gap(shape, reach)
            except Exception:
                continue
            if gap >= -1e-4:  # (else apart)
                self.near.append(_Met(body, shape, gap))

    def __len__(self):
        return self._count

    def __iter__(self):
        return iter([self[k] for k in range(self._count)])

    def __getitem__(self, which):
        if which < 0:
            which += self._count
        if not 0 <= which < self._count:
            raise IndexError(which)
        if which not in self._lists:
            began = time.monotonic()
            try:
                self._lists[which] = (self._through, self._touching, self._overlapping)[which]()
            finally:
                self.spent += time.monotonic() - began
        return list(self._lists[which])

    def asking(self, which):
        """self[which] worked out by a generator that looks at one body at each step: it is there at once afterwards."""
        if which in self._lists:
            return
        question = (self.goes_through, self.touches, self.overlaps)[which]
        for met in self.near:
            if which == 1 and not may_join(met.body, lead=self.lead):
                continue
            began = time.monotonic()
            self._asked(question, met)
            self.spent += time.monotonic() - began
            yield

    # -- the lists
    def _through(self):
        return [met.body for met in self.near if self._asked(self.goes_through, met)]

    def _touching(self):
        own = [met for met in self.near if may_join(met.body, lead=self.lead)]
        found = [met.body for met in own if self._asked(self.touches, met)]
        if found:
            return found
        # A body met only along a curve is joined only when the solid meets nothing else: the
        # surfboard's fin, whose one contact is the board's outline; a boss that sits on its own
        # body and only meets the next body along an edge leaves that body alone (golden
        # extrude_multi_join_edge_touch)
        along = [met.body for met in own if self._asked(self.along, met)]
        if along and any(self._asked(self.touches, met) for met in self.near if met not in own):
            return []
        return along

    def _overlapping(self):
        return [met.body for met in self.near if self._asked(self.overlaps, met)]

    @staticmethod
    def _asked(question, met):
        try:
            return question(met)
        except Exception:
            return False

    def volumes(self, limit, ordered=False):
        """[(met, the volume the solid shares with it)] of the bodies it shares any with, oldest first: near it, but
        exact wherever that decides whether together they are more than `limit`, or (ordered) which is the most."""
        return at_once(self.volumes_in_steps(limit, ordered))

    def volumes_in_steps(self, limit, ordered=False):
        """volumes(), as a generator that looks at one body at each step."""
        found = []
        for met in self.near:
            try:
                about = None if met.known or met.gap < THIN else _about_shared(met.shape, self.tool, VOLUME_TOL, True)
                if about is None and not met.known:
                    yield  # (the kernel is asked: a step of its own)
                volume = self._exact(met) if about is None else about
            except Exception:
                continue
            if volume is not None and volume > VOLUME_TOL:
                found.append([met, volume])
            yield

        def exact(some):
            for one in some:
                if not one[0].known:
                    one[1] = self._exact(one[0]) or 0.0
                    yield

        if abs(sum(volume for _met, volume in found) - limit) <= ROUGHLY * limit:
            yield from exact(found)
        if ordered and len(found) > 1:
            most = max(volume for _met, volume in found)
            small = most < SMALL * self.tool.Volume  # (triangles know little about slivers)
            yield from exact([one for one in found if small or one[1] >= (1.0 - ROUGHLY) * most])
        return [(met, volume) for met, volume in found if volume > VOLUME_TOL]

    # -- one body
    def goes_through(self, met):
        if met.through is None:
            met.through = self.surely_in(met) or (
                met.gap >= THIN and (self._more(met, self.enough) or self._much_of_it(met))
            )
        return met.through

    def touches(self, met):
        if met.touches is None:
            if self.goes_through(met):
                met.touches = True
            else:
                shared = self._exact(met)
                met.touches = shared is not None and (shared > VOLUME_TOL or _face_contact(met.shape, self.tool))
        return met.touches

    def meets(self, body):
        """The solid goes through `body` or touches it, whichever component it is in."""
        return any(self._asked(self.touches, met) for met in self.near if met.body is body)

    def along(self, met):
        """Met along a curve only (asked of a body the solid does not touch)."""
        return self._exact(met) is not None and _curve_contact(met.shape, self.tool, self._edges())

    def overlaps(self, met):
        """A point well inside the solid lies in the body, or it holds enough of it (START_SHARE)."""
        if met.gap < THIN:
            return False
        real = self._real_volume()
        return self._surely_more(met, real) or self._holds_inner(met) or self._more(met, real)

    def surely_in(self, met):
        """Without a boolean: the solid surely goes through the body (else not known)."""
        if met.through is None and met.gap >= THIN:
            least = self.enough
            if not met.known:  # (_much_of_it: what surely is shared is as deep as the room both need, no rounding)
                least = min(least, _little(_box_volume(met.shape)))
            if self._surely_more(met, least) or self._holds_inner(met):
                met.through = True
        return bool(met.through)

    # -- what it takes to know
    def _edges(self):
        if callable(self.curves):
            self.curves = self.curves()
        return self.curves

    def _real_volume(self):
        if self._real is None:
            self._real = max(VOLUME_TOL, self._real_fn()) if self._real_fn is not None else self.enough
        return self._real

    def _holds_inner(self, met):
        if met.inner is None:
            if self._inner_points is None:
                self._inner_points = self._inner() if self._inner is not None else []
            met.inner = _holds_any(met.shape, self._inner_points)
        return met.inner

    def _surely_more(self, met, volume):
        """A quick look (reach_look.py): the solid surely shares more than `volume` with the body."""
        if met.known:
            return met.shared is not None and met.shared > volume
        if (met.about is None or met.about <= volume) and (met.asked is None or met.asked != volume):
            met.asked = volume
            met.about = _about_shared(met.shape, self.tool, volume) or met.about
        return met.about is not None and met.about > volume

    def _more(self, met, volume):
        shared = self._exact(met)
        return shared is not None and shared > volume

    def _much_of_it(self, met):
        """A small body in the way of a very long cut: all of it is less than a millionth of what the cut takes, and
        it stayed whole without a word."""
        shared = self._exact(met)
        if shared is None or shared <= _little(0.0) or shared > self.enough:
            return False
        return shared > _little(shape_checks.volume(met.shape)) and _thickness(met.shape, self.tool) > SKIN

    def _exact(self, met):
        """The volume shared, by the kernel; None: apart."""
        if not met.known:
            met.shared = _shared_volume(met.shape, self.tool)
            met.known = True
        return met.shared


class Names:
    """A Way (or a tuple of lists of bodies) by the bodies' names, each list worked out when it is read."""

    def __init__(self, way):
        self._found = way

    def __getitem__(self, which):
        return [body.Name for body in self._found[which]]

    def __len__(self):
        return len(self._found)

    def meets(self, body):
        """Way.meets; without a Way: one of the bodies gone through."""
        return self._found.meets(body) if isinstance(self._found, Way) else body in self._found[0]

    def one_by_one(self):
        """Asks which bodies the solid goes through, one at each step of this generator."""
        for met in getattr(self._found, "near", ()):
            self._found._asked(self._found.goes_through, met)
            yield met.body

    def asking(self, which):
        """The list worked out in steps (Way.asking)."""
        if isinstance(self._found, Way):
            yield from self._found.asking(which)

    @property
    def spent(self):
        """Seconds the lists read until now took."""
        return getattr(self._found, "spent", 0.0)


class Saved:
    """What the dialog of an edited step starts from: the bodies the step was saved with, and which of those in its
    way it left out. The saved ones need no test, and the others are asked a few at a time (advance), so the dialog
    of a step on a design with many bodies is open before all are told; left_out() is exact, whenever it is read."""

    HARD_POLES = 200  # a spline surface of more: its boolean can take seconds
    HARD_FACES = 60  # in the solid's box

    def __init__(self, names, operation, stored):
        self.names = names  # a Names
        self.way = names._found
        self.which = 1 if operation == "join" else 0
        self.stored = set(stored)
        self._skipped = set()  # ids of the bodies left for when the answer is needed
        self.near = getattr(self.way, "near", [])  # (no body there before the step: plain empty lists, no Way)
        if self.which:  # (_touching)
            self.near = [met for met in self.near if may_join(met.body, lead=self.way.lead)]

    def _told(self, met):
        """True, False, or None: not asked yet."""
        return met.through if self.which == 0 or met.through else met.touches

    def _hard(self, met):
        reach = self.way.tool.BoundBox
        near = [face for face, box in shape_checks.face_boxes(met.shape) if _enters(box, reach)]
        if len(near) > self.HARD_FACES:
            return True
        for face in near:
            surface = face.Surface
            if surface.TypeId == "Part::GeomBSplineSurface":
                if surface.NbUPoles * surface.NbVPoles > self.HARD_POLES:
                    return True
        return False

    def advance(self, seconds):
        """Asks about the bodies not told yet for about so long (at least one). True once there is no more to ask."""
        until = time.monotonic() + seconds
        for met in self.near:
            if self._told(met) is not None or met.body.Name in self.stored or id(met) in self._skipped:
                continue
            try:
                if not self.way.surely_in(met) and self._hard(met):
                    self._skipped.add(id(met))
                else:
                    (self.way.touches if self.which else self.way.goes_through)(met)
            except Exception:
                self._skipped.add(id(met))
            if time.monotonic() > until:
                return False
        return True

    def listed(self):
        """The names in the step's way as far as told: a saved body counts until it is asked."""
        return [
            met.body.Name
            for met in self.near
            if self._told(met) or (self._told(met) is None and met.body.Name in self.stored)
        ]

    def left_out(self):
        """The bodies in the step's way that its saved list leaves out (the person clicked them away)."""
        others = [met for met in self.near if met.body.Name not in self.stored]
        if not others:
            return set()
        if self.which == 0:
            return {met.body.Name for met in others if self.way._asked(self.way.goes_through, met)}
        found = {met.body.Name for met in others if self.way._asked(self.way.touches, met)}
        return found or {name for name in self.names[1] if name not in self.stored}


class _Met:
    """One body near the solid, and what is known of how the two meet (None: not asked yet)."""

    __slots__ = ("body", "shape", "gap", "through", "touches", "inner", "about", "asked", "shared", "known")

    def __init__(self, body, shape, gap):
        self.body, self.shape, self.gap = body, shape, gap
        self.through = self.touches = self.inner = self.shared = None
        self.about = self.asked = None  # so much it surely holds at the least; the volume that was asked for
        self.known = False  # is `shared` the kernel's answer?


def _box_volume(shape):
    box = shape_checks.box(shape)
    return box.XLength * box.YLength * box.ZLength


def _little(volume):
    """So much shared with a body of this volume does not count."""
    return max(VOLUME_TOL, volume * SLIVER)


def _thickness(shape, tool):
    """How thick, about, what the two share is (mm)."""
    shared = shape.common(tool)
    return 2.0 * shared.Volume / shared.Area if shared.Area > 0.0 else 0.0


def _within(solid, point):
    """The point lies in the solid itself, not on its skin."""
    return _inside(solid, point, 1e-7, False)


def _about_shared(shape, tool, least, steady=False):
    """A volume the two surely share at the least, where it is more than `least`; else None. steady: near all they
    share instead (reach_look.shared)."""
    from . import reach_look

    if not _reaches_in(shape, tool):
        return None  # (_shared_volume knows at once)
    return reach_look.shared(shape, tool, least, steady)


def _reaches_in(shape, tool):
    """Does a face of `shape` come into the tool's box?"""
    tbox = tool.BoundBox
    near = []
    for face, box in shape_checks.face_boxes(shape):
        if _enters(box, tbox):
            return True
        grown = App.BoundBox(box)
        grown.enlarge(shape_checks.BULGE * box.DiagonalLength)
        if _enters(grown, tbox):
            near.append(face)
    return any(not _is_flat_and_straight(face) and _enters(shape_checks.bare_box(face), tbox) for face in near)


def _is_flat_and_straight(face):
    """Its triangles fill it whole, so its box is the same drawn or not."""
    if face.Surface.TypeId != "Part::GeomPlane":
        return False
    return all(edge.Curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment") for edge in face.Edges)


TOUCH = 1e-6  # mm: a solid this near a body touches it (the tools' own rule for their body)


def into_bodies_in_steps(doc, tool, lead=None):
    """For the operation a Revolve, Sweep, Loft, Pipe, Box (Cylinder, Sphere, Torus) or Gear
    proposes by itself (extrude_bodies_core.operation_into): ([(body, the volume the solid
    `tool` (design coordinates) shares with it)] for every shown body of ANY component it
    goes into, [the bodies of the active component it overlaps or touches]), oldest first,
    each body as it was before `lead` (the step previewed). A hidden body never counts
    (Fusion leaves it alone: wave 7, fix-9), nor one a Combine used up. A generator: it looks at one body at each
    step and returns the two lists at its end."""
    if tool is None or tool.isNull() or not tool.Solids:
        return [], []
    from . import extrude_bodies_core as core

    shown = [
        (body, shape)
        for body, shape in candidate_bodies(doc, lead)
        if bodies.is_shown(body) and not bodies.solid_hidden(body)
    ]
    way = Way(shown, tool, lead, lists=2)
    yield
    shared = yield from way.volumes_in_steps(core.INTO_SHARE * tool.Volume, ordered=True)
    into = {id(met) for met, _volume in shared}
    touching = []
    for met in way.near:
        try:
            if not may_join(met.body, lead=lead):
                continue
            if id(met) in into:
                touching.append(met.body)
            elif way._exact(met) is not None and met.shape.distToShape(tool)[0] < TOUCH:
                touching.append(met.body)
        except Exception:
            continue
        yield
    return [(met.body, volume) for met, volume in shared], touching


def auto_into(doc, tool, lead=None):
    """(the operation proposed, [the bodies the solid `tool` goes into, most shared first],
    [the bodies of the active component it touches]): into_bodies_in_steps + operation_into. A Cut
    the person picks while the solid is less than half inside acts on the first of the
    second list too (extrude_bodies_core.one_body). Any trouble: ("new_body", [], [])."""
    return at_once(auto_into_in_steps(doc, tool, lead))


def auto_into_in_steps(doc, tool, lead=None):
    """auto_into(), as a generator that looks at one body at each step (proposed_operation.py: the window lives on
    in between)."""
    from . import extrude_bodies_core as core

    try:
        shared, joinable = yield from into_bodies_in_steps(doc, tool, lead)
        operation, _cut = core.operation_into(tool.Volume, shared, joinable)
        into = [b for b, _v in sorted(shared, key=lambda item: -item[1])]
        return operation, into, joinable
    except Exception as exc:
        warn("automatic operation: %s" % exc)
        return "new_body", [], []


def any_solid(doc, lead=None):
    """True when a shown body holds a solid (else every tool proposes New Body at once)."""
    try:
        return any(
            bodies.is_shown(b) and not bodies.solid_hidden(b)
            for b, _s in candidate_bodies(doc, lead)
        )
    except Exception:
        return True


def _joinable(touching, lead=None):
    """Of the bodies a solid touches, those a Join may change and that count for the
    operation proposed by itself: the active component's (components.may_change; wave 7,
    book parity report bug 10). A Cut still lists every body it passes through."""
    return [b for b in touching if may_join(b, lead=lead)]


def may_join(body, doc=None, lead=None):
    """components.may_change (a Join reaches the active component's bodies, an edited step's those of its own
    component), where a step the open dialog is only just making is no step being edited: its preview sits in
    another component's body once a Cut was picked, and a Join picked after that went into that body, while the same
    Join picked at once made a body of its own."""
    from . import components

    if lead is not None and App.GuiUp:
        from . import taskui

        dialog = taskui.current()
        if getattr(dialog, "target", None) is lead and not getattr(dialog, "editing", True):
            lead = None
    return components.may_change(body, doc, lead=lead)


def left_in_component(body, meets, lead=None):
    """What the dialog of a Join says when it leaves out `body`, the body of the face that was picked, because that
    is in another component than the active one ("Touches no body" is not true then); "" for a body it may join, or
    that meets(body) says the step does not touch."""
    from . import components

    try:
        if body is None or may_join(body, lead=lead) or not meets(body):
            return ""
        home = components.container_of(body)
        if home is None:
            return tr("{body} is in the design itself, outside the active component. Activate the design to join to it.", body=body.Label)
        return tr("{body} is in the component {component}. Activate it to join to it.", body=body.Label, component=home.Label)
    except Exception as exc:
        warn("the component of the face picked: %s" % exc)
        return ""


def row_text(labels, operation, passes, elsewhere="", hidden=False):
    """The words under the row of bodies: their names, or that there is none (`passes`: what a Cut says then), and
    left_in_component()'s sentence. `hidden`: it does reach hidden bodies."""
    from .extrude_bodies_core import names_text

    if labels:
        return names_text(labels) + ("\n" + elsewhere if elsewhere else "")
    if operation != "join":
        return passes
    if elsewhere:
        return tjoin(" ", [elsewhere, tr("A new body is made.")])
    if hidden:
        return tr("Touches no shown body: a new body is made.")
    return tr("Touches no body: a new body is made.")


def participants_of(feature, doc, options, tool_fn):
    """The bodies a Revolve, Sweep or Loft acts on, oldest first, from options["bodies"]: a
    list (the dialog's row), "auto" (every body the solid passes through; a Join also those
    it touches; tool_fn() gives the solid) or None (an existing step keeps its saved list;
    without one: None = the profile's body only, as before)."""
    op = options["operation"]
    if op not in ("join", "cut", "intersect"):
        return None
    wanted = options.get("bodies")
    if wanted is None and feature is not None:
        wanted = stored_bodies(feature)
    if wanted is None:
        return None
    if isinstance(wanted, str):
        found = bodies_in_way(doc, tool_fn(), lead=feature)
        wanted = found[1] if op == "join" else found[0]
    result = []
    for body in wanted:
        if _alive(body) and body.TypeId == "PartDesign::Body" and body not in result:
            result.append(body)
    return sorted(result, key=lambda b: b.ID)


def stored_bodies(feature):
    """The bodies an existing extrude (revolve, sweep, loft) acts on (its "Bodies to Cut"
    list), or None for a step made before it could act on several bodies (it acts on its
    own body)."""
    names = lead_meta(feature).get("bodies") if feature is not None else None
    if names is None:
        return None
    doc = feature.Document
    found = []
    for name in names:
        body = doc.getObject(name)
        if body is not None and body.TypeId == "PartDesign::Body" and body not in found:
            found.append(body)
    return found


def acted_on(feature):
    """Every body an extrude changes: its own and its followers' (oldest first)."""
    found = []
    for obj in [feature] + followers_of(feature):
        body = owner_body(obj)
        if body is not None and body not in found:
            found.append(body)
        if is_merge(obj):
            for tool in getattr(obj, "Tools", []) or []:
                tool_body = owner_body(tool)
                if tool_body is not None and tool_body not in found:
                    found.append(tool_body)
    return sorted(found, key=lambda b: b.ID)


def lead_body(src, participants):
    """Where the lead feature goes: the profile's body when it takes part, else the oldest
    body that does."""
    if src in participants:
        return src
    return sorted(participants, key=lambda b: b.ID)[0]


def participants_for(feature, profiles, options):
    """The bodies the extrude acts on, oldest first; None = the profile's body only (the
    first version's way, for callers that do not say)."""
    if options["operation"] == "new_body":
        return None
    wanted = options.get("bodies")
    if wanted is None and feature is not None:
        wanted = stored_bodies(feature)
    if wanted is None:
        return None
    if isinstance(wanted, str):  # "auto": every body the extrusion passes through
        found = touched_bodies(profiles, options, lead=feature)
        if found is None:
            return None
        wanted = found
    result = []
    for body in wanted:
        if _alive(body) and body.TypeId == "PartDesign::Body" and body not in result:
            result.append(body)
    return sorted(result, key=lambda b: b.ID)


# What a step is called in "The {what} does not go through any body" (the other shapes: their dialogs' titles).
_WHAT = {
    "extrusion": tr("extrusion"),
    "revolve": tr("revolve", about="noun: the solid a Revolve makes"),
    "sweep": tr("sweep", about="noun: the solid a Sweep makes"),
    "loft": tr("loft", about="noun: the solid a Loft makes"),
    "pipe": tr("pipe", about="noun: the solid a Pipe makes"),
    "part": tr("part", about="noun: the solid a script makes"),
    "shape": tr("shape", about="noun: the solid a step makes"),
}


def nothing_touched(options, what="extrusion", doc=None, hidden=None):
    """Why a Cut or Intersect that goes through no body is refused. `hidden`: the names of
    the hidden bodies the step reaches (hidden_reached); without it, with `doc`, every
    hidden body that holds a solid. The text then says that they are left out and which to
    show (hidden_note; wave 7, replay-d: the Hot End's bore revolved as a Cut with the
    Nozzle's body hidden read "does not go through any body", though the bore is drawn
    right in it; Fusion also leaves hidden bodies out of the bodies to cut, Autodesk Extrude
    reference: "Auto-Select re-computes the bodies to cut based on the current visibility
    state")."""
    what = _WHAT.get(what, what)
    if hidden is None:
        hidden = hidden_solids(doc) if doc is not None else []
    note = hidden_note(hidden, options["operation"])
    if not note:
        return _nothing_touched(options, what)
    # (fix-10) not "does not go through any body, change the profile": it may go right
    # through a hidden one, and showing that is the way out
    if options["operation"] == "intersect":
        text = tr("The {what} goes through no shown body, so Intersect would leave nothing.", what=what)
    else:
        text = tr("The {what} goes through no shown body, so it cuts nothing.", what=what)
    return tjoin(" ", [text, note])


def hidden_note(names, operation):
    """The one sentence for hidden bodies left out (extrude_bodies_core.hidden_note)."""
    from .extrude_bodies_core import hidden_note as note

    return note(names, operation)


def hidden_reached(doc, tool_fn, lead=None):
    """The names (as the browser shows them) of the hidden bodies a new step's solid passes
    through or touches face to face: those its Cut, Intersect or Join leaves out only
    because they are hidden (candidate_bodies). tool_fn(reach) gives the step's solid in
    design coordinates; `reach`: those bodies' solids (an extrusion "All" runs past them).
    [] when there are none or it cannot be told."""
    try:
        candidates = candidate_bodies(doc, lead, hidden=True)
        if not candidates:
            return []
        tool = tool_fn([shape for _body, shape in candidates])
        if tool is None or tool.isNull() or not tool.Solids:
            return []
        way = Way(candidates, tool, lists=2)
        found = [
            met.body
            for met in way.near
            if way._asked(way.goes_through, met) or way._asked(lambda met: _face_contact(met.shape, tool), met)
        ]
        return bodies.list_names(found)
    except Exception:
        return []


def hidden_solids(doc):
    """The names (as the browser shows them) of the hidden bodies that hold a solid."""
    found = []
    try:
        used = set(bodies.consumers(doc))  # combined into another: not a body any more
        for body in bodies.list_bodies(doc):
            if bodies.is_shown(body) or body.Name in used:
                continue
            try:
                if body.Shape.isNull() or not body.Shape.Solids:
                    continue
            except Exception:
                continue
            found.append(body.Label)
    except Exception:
        return []
    return found


def _nothing_touched(options, what="extrusion"):
    if what != "extrusion":
        # a revolve, sweep or loft
        if options["operation"] == "intersect":
            return (
                tr("The {what} does not go through any body, so Intersect would leave nothing. "
                "Change the profile or the operation.", what=what)
            )
        return (
            tr("The {what} does not go through any body, so it cuts nothing. Change the profile, "
            "or use Join or New Body.", what=what)
        )
    if options["operation"] == "intersect":
        return (
            tr("The extrusion does not go through any body, so Intersect would leave nothing. "
            "Change the distance or the direction.")
        )
    return tr("The cut does not go through any body. Flip it, change the distance or the direction.")


def step_times(doc):
    """{name: place in the design timeline} of every timeline step, of every follower (at
    the place of its extrude) and of every split-off piece (at the place of its Split Body):
    the order the timeline shows across all bodies."""
    return dict(_TIMES.ask(doc, lambda: _step_times(doc)))


_TIMES = change_log.Once(errors=False, eyes=False)  # step_times, until the design changes


def _step_times(doc):
    from . import split, timeline_ops

    try:
        names = timeline_ops.step_order(doc)
    except Exception:
        return {}
    times = {name: i for i, name in enumerate(names)}
    for obj in doc.Objects:
        if is_follower(obj):
            lead = getattr(obj, "Source", None)
            if lead is not None and lead.Name in times:
                times[obj.Name] = times[lead.Name]
        elif split.is_piece(obj):
            # A body split off later starts with this hidden step (and the body's own
            # FeatureBase holding it, below): without a time they read as older than every
            # step, so editing the first Extrude of the split body found its own later piece
            # "in the way" (journey_surface3: "Bodies to Join is empty", the edit refused).
            made_by = getattr(obj, "Split", None)
            if made_by is not None and made_by.Name in times:
                times[obj.Name] = times[made_by.Name]
    for obj in doc.Objects:
        if obj.TypeId == "PartDesign::FeatureBase" and obj.Name not in times:
            held = getattr(obj, "BaseFeature", None)
            if held is not None and held.Name in times:
                times[obj.Name] = times[held.Name]
    return times


def place_in(body, lead, times=None, at_marker=True, skip=()):
    """The step of `body` the extrude `lead` acts after: the last one that comes before the
    extrude in the timeline (an older extrude being edited changes each body as it was at
    that point, like Fusion rolls back to the step it edits), never past the body's Tip
    (where the marker stands) unless `at_marker` is False (a timeline move sets the Tips
    afterwards). `skip`: steps left out of the search (the follower being placed again).
    None: the body has no solid step before the extrude (it was made later)."""
    if times is None:
        times = step_times(lead.Document)
    at = times.get(lead.Name)
    tip = body.Tip
    found = None
    for obj in bodies.solid_steps(body):
        if obj is lead:
            break
        if any(obj is s for s in skip):
            continue
        t = times.get(obj.Name)
        if t is not None and at is not None and t >= at:
            break
        found = obj  # a step before the extrude (or a helper that goes with the one before)
        if at_marker and obj is tip:
            break
    return found


def insert_point(body, after, lead, times=None):
    """The object of `body` that a step moving there right after its solid step `after`
    (from place_in) goes in behind: past the sketches and planes that come before `lead` in
    the timeline too. The timeline keeps each body's own order, so a step put in ahead of an
    older sketch of that body would jump ahead of that sketch (and of the steps of other
    bodies made in between) in the timeline."""
    if after is None or lead is None:
        return after
    if times is None:
        times = step_times(lead.Document)
    at = times.get(lead.Name)
    if at is None:
        return after
    group = list(body.Group)
    try:
        start = group.index(after)
    except ValueError:
        return after
    point = after
    for obj in group[start + 1 :]:
        if obj is lead or "BaseFeature" in obj.PropertiesList:
            break  # never past a solid step (place_in chose the last one before the lead)
        t = times.get(obj.Name)
        if t is None:
            continue  # a helper: it goes with the step after it
        if t >= at:
            break
        point = obj
    return point


def _solid_of(obj, copy):
    return bodies.global_shape(obj) if copy else bodies.placed_shape(obj)


def before_shape(body, lead=None, times=None, copy=True, shown=False):
    """`body`'s solid (design coordinates) as it was before the extrude `lead` changed it:
    the step before the lead or before its follower in that body, else the body at the
    extrude's place in the timeline (an empty shape: the body did not exist yet). copy=False
    for a caller that only reads it (bodies.global_shape). Where it stood for the extrude, when
    it was moved since (stood.py); shown=True: where it stands now, for a picture."""
    import Part

    if lead is None or not _alive(lead):
        return _solid_of(body, copy)
    by, since = lead, None
    if owner_body(lead) is body:
        step = lead.BaseFeature
    else:
        own = [follower for follower in followers_of(lead) if owner_body(follower) is body and not is_merge(follower)]
        step = own[0].BaseFeature if own else place_in(body, lead, times)
        if own and not shown:
            since = bodies.moved_since(own[0], body, lead)
        elif not own:
            by = next((follower for follower in followers_of(lead) if is_merge(follower)), lead)
    if step is None:
        return Part.Shape()
    if since is not None:
        with stood.of(None):
            return bodies.moved_by(_solid_of(step, copy=False), since)
    with stood.of(None if shown else by):
        return _solid_of(step, copy)


def _merged_by(lead, body):
    for follower in followers_of(lead):
        if is_merge(follower) and any(
            owner_body(t) is body for t in (getattr(follower, "Tools", []) or [])
        ):
            return True
    return False


def _kept_when_hidden(lead):
    """Names of the bodies an existing extrude already acts on: they stay in its list when
    hidden (only a new extrude leaves hidden bodies alone)."""
    if lead is None or not _alive(lead):
        return set()
    names = {b.Name for b in acted_on(lead)}
    names |= {b.Name for b in stored_bodies(lead) or []}
    return names


def candidate_bodies(doc, lead=None, hidden=False, only=None):
    """[(body, its solid before the extrude)] for the bodies an extrude can act on: those
    shown and holding a solid, not used up by another step (Combine). A hidden body (its
    eye, or its component's, closed) is left out of a new extrude: Fusion's bodies to cut
    are "based on the current visibility state" (Autodesk Extrude reference); a body the
    extrude already acts on stays, hidden or not (hiding a body to see the others must not
    drop it from the extrude on the next edit). (wave 7, fix-9) A body kept on to draw a
    sketch of it, its solid hidden, is hidden here too (bodies.is_shown). hidden=True: the
    bodies left out only because they are hidden instead (hidden_reached). only=body: just that
    one is looked at (a circuit board brings hundreds of bodies)."""
    asked = (lead.Name if lead is not None and _alive(lead) else "", bool(hidden), only and only.Name)
    return list(_CANDIDATES.ask(doc, lambda: _candidate_bodies(doc, lead, hidden, only), asked))


_CANDIDATES = change_log.Once()  # (three questions of each preview ask for them)


def _candidate_bodies(doc, lead, hidden, only):
    own = {f.Name for f in followers_of(lead)} if lead is not None else set()
    used = {name for name, step in bodies.consumers(doc).items() if step.Name not in own}
    kept = _kept_when_hidden(lead)
    times = step_times(doc) if lead is not None and _alive(lead) else None
    found = []
    for body in bodies.list_bodies(doc) if only is None else [only]:
        if body.Name in used:
            continue
        left_out = body.Name not in kept and (
            not bodies.is_shown(body) or bodies.solid_hidden(body)
        )
        if left_out != bool(hidden):
            continue
        try:
            # (only read here and by the checks that use the candidates: not copied)
            shape = before_shape(body, lead, times, copy=False)
        except Exception:
            continue
        if shape.isNull() or not shape.countElement("Solid"):
            continue
        found.append((body, shape))
    return found


THIN = 1e-5  # mm: boxes overlapping less than this only touch (no shared volume)

# -- costly tests, counted and budgeted ----------------------------------------------------------
# A point-in-solid test (Shape.isInside) builds a classifier of the whole solid each time: 0.17 s
# on Luca's turntable platter (831 faces with engraved letters, 2026-12-13), and a point-in-face
# test (Face.isPartOfDomain) took 1 ms on a letter's spline wall. Extruding the platter's top
# face ran thousands of them and Fission froze for minutes. The checks below skip every test
# whose answer the boxes already give, count the rest in WORK (the same on every machine:
# Fission180Tests/headless/extrude_beside_check.py), and each stops at BUDGET, or after
# BUDGET_S seconds, with the answer it gives most designs (beside: no; face contact: yes, the
# Join the person asked for; curve contact: no).
WORK = {"inside": 0, "domain": 0}
BUDGET = {"inside": 60, "domain": 6000}
BUDGET_S = 4.0
CLOCK = time.monotonic
_RUNNING = []  # [(WORK at its start, CLOCK() at its start)] of the checks running, innermost last


class _OverBudget(BaseException):
    """A check ran out of its budget. Not an Exception: the checks' own `except Exception` must
    let it through to _within_budget, which always catches it."""


def _charge(kind):
    WORK[kind] += 1
    for counts, began in _RUNNING:
        if WORK[kind] - counts[kind] > BUDGET[kind] or CLOCK() - began > BUDGET_S:
            raise _OverBudget()


def _within_budget(check, fallback, *args):
    """check(*args), or `fallback` when it runs out of its budget."""
    _RUNNING.append((dict(WORK), CLOCK()))
    try:
        return check(*args)
    except _OverBudget:
        log("extrude: %s stopped at its budget, taken as %r" % (check.__name__.strip("_"), fallback))
        return fallback
    finally:
        _RUNNING.pop()


def _inside(shape, point, tol, on):
    """shape.isInside(point, tol, on), counted when the kernel is asked (point_inside)."""
    from . import point_inside

    return point_inside.inside(shape, point, tol, on, lambda: _charge("inside"))


def _in_domain(face, u, v):
    """face.isPartOfDomain(u, v), counted."""
    _charge("domain")
    return face.isPartOfDomain(u, v)


def _box_overlap(a, b):
    """How far two bounding boxes overlap (the thinnest axis); negative when apart."""
    return min(
        min(a.XMax, b.XMax) - max(a.XMin, b.XMin),
        min(a.YMax, b.YMax) - max(a.YMin, b.YMin),
        min(a.ZMax, b.ZMax) - max(a.ZMin, b.ZMin),
    )


def _gap(shape, tbox):
    """_box_overlap of a body and the new solid's box; where the triangles the body was drawn with could make a
    difference, of the body itself."""
    box = shape_checks.box(shape)
    gap = _box_overlap(box, tbox)
    if abs(gap) <= shape_checks.BULGE * box.DiagonalLength:
        gap = _box_overlap(shape_checks.bare_box(shape), tbox)
    return gap


def _enters(box, other):
    """The box reaches into the other one, more than to its skin (a flat box in it too)."""
    return (
        box.XMin < other.XMax - THIN
        and box.XMax > other.XMin + THIN
        and box.YMin < other.YMax - THIN
        and box.YMax > other.YMin + THIN
        and box.ZMin < other.ZMax - THIN
        and box.ZMax > other.ZMin + THIN
    )


def _shared_volume(shape, tool):
    """The volume `tool` shares with `shape`; None when they are apart. Boxes that only meet
    at a face (a profile on a body's top extruded upwards) share no volume: the costly
    boolean is skipped (it took 0.25 s on a plate with 144 holes). Nor is it needed when no
    face of the shape reaches into the tool's box (one more rib between the ribs of a bar:
    0.8 s): the tool is then all in the material or all outside, and one point tells."""
    from . import reach_look

    tbox = tool.BoundBox
    gap = _gap(shape, tbox)
    if gap < -1e-4:
        return None
    if gap < THIN:
        return 0.0
    if not _reaches_in(shape, tool):
        return tool.Volume if _inside(shape, tbox.Center, 1e-7, False) else 0.0
    if reach_look.apart(shape, tool, _within):
        return None  # (the boolean of two free-form solids is slow, also where they share nothing)
    return shape_checks.common_volume(shape, tool)


def _overlaps(shape, tool, contact=False, volume=VOLUME_TOL):
    """True when `tool` shares volume with `shape` (with contact: or shares a piece of a
    face with it, as a profile on a body's face extruded outwards does; touching along an
    edge or at a corner does not count)."""
    try:
        shared = _shared_volume(shape, tool)
        if shared is None:
            return False
        if shared > volume:
            return True
        return bool(contact) and _face_contact(shape, tool)
    except Exception:
        return False


# Quick tests before a costly boolean: a point strictly inside both solids (or inside one face
# and on another) answers at once; only when none is found does the exact boolean decide.
# The points sit at irrational fractions of a face's parameter range (a symmetric design puts
# edges at 1/2, 1/3, 1/4: a point on an edge next to a tapered neighbour said "inside") and
# keep a margin of 1 % of that range from the face's edges.
FRACTIONS = (
    (0.4142, 0.5858),
    (0.2929, 0.3820),
    (0.7071, 0.6180),
    (0.3820, 0.7071),
    (0.6180, 0.2929),
)
MARGIN = 0.01


def _face_samples(face, within=None):
    """A few points well inside a face (clear of its edges by a margin). With `within` (a
    BoundBox): only those inside it; the others are not tested (a point-in-face test is costly
    and a point outside the box cannot be in or on the other solid)."""
    return list(_each_face_sample(face, within))


def _each_face_sample(face, within=None):
    """_face_samples one at a time: a caller that needs only the first tests no more."""
    try:
        u0, u1, v0, v1 = face.ParameterRange
        du, dv = (u1 - u0) * MARGIN, (v1 - v0) * MARGIN
    except Exception:
        return
    for fu, fv in FRACTIONS:
        u, v = u0 + (u1 - u0) * fu, v0 + (v1 - v0) * fv
        try:
            point = face.valueAt(u, v)
            if within is not None and not within.isInside(point):
                continue
            inside = all(
                _in_domain(face, u + a, v + b)
                for a, b in ((0.0, 0.0), (du, 0.0), (-du, 0.0), (0.0, dv), (0.0, -dv))
            )
        except Exception:
            return
        if inside:
            yield point


class _Samples:
    """The sample points of the faces one check compares, each worked out once and only as far
    as asked (the face contact check compares a face with many others: the platter's letters
    asked for the same points hundreds of times). samples(face) gives them one at a time."""

    def __init__(self):
        self._kept = {}  # id(face): [face (kept: its id stays its own), points so far, more]

    def __call__(self, face):
        key = id(face)
        if key not in self._kept:
            self._kept[key] = [face, [], _each_face_sample(face)]
        return self._each(self._kept[key])

    @staticmethod
    def _each(entry):
        i = 0
        while True:
            if i < len(entry[1]):
                yield entry[1][i]
                i += 1
                continue
            if entry[2] is None:
                return
            try:
                point = next(entry[2])
            except StopIteration:
                entry[2] = None
                return
            entry[1].append(point)


def _on_face(face, point):
    """True when `point` (on the face's surface) lies on the face."""
    import math

    try:
        u, v = face.Surface.parameter(point)
        shifts = [0.0]
        if type(face.Surface).__name__ == "Cylinder":
            shifts += [2 * math.pi, -2 * math.pi]  # the face may use another turn of u
        return any(_in_domain(face, u + du, v) for du in shifts)
    except Exception:
        return False


def _inner_points(prism, faces, normal, limit=12):
    """Points strictly inside the extrusion: points inside the profile, carried along its
    direction to the middle, a fifth and four fifths of the extrusion's length."""
    try:
        heights = [v.Point.dot(normal) for v in prism.Vertexes]
    except Exception:
        return []
    if not heights:
        return []
    low, high = min(heights), max(heights)
    found = []
    for face in faces:
        for point in _face_samples(face):
            here = point.dot(normal)
            for t in (0.5, 0.21, 0.79):
                p = point + normal * (low + (high - low) * t - here)
                try:
                    if _inside(prism, p, 1e-7, False):
                        found.append(p)
                except Exception:
                    continue
                if len(found) >= limit:
                    return found
    return found


def _starts(profiles, options):
    """The faces the extrusion starts from (global): the profile, or a thin extrude's walls
    (the hollow inside a thin wall is no part of the extrusion)."""
    from .extrude import section_faces

    try:
        return section_faces(profiles, options)
    except ExtrudeError:
        return []


def _holds_any(shape, points):
    """True when one of `points` lies strictly inside the solid `shape`."""
    box = shape_checks.box(shape)
    for p in points:
        if not box.isInside(p):
            continue
        try:
            if _inside(shape, p, 1e-7, False):
                return True
        except Exception:
            continue
    return False


KNOWN_SURFACES = ("Plane", "Cylinder")


def _same_surface(a, b, tol, samples=_face_samples):
    """False when faces `a` and `b` surely do not lie on one surface (two planes that are
    not the same plane, two cylinders not on one axis and radius, a plane and a cylinder);
    True when they may (then their common area decides). samples(face): its points inside
    (_face_samples, or a _Samples that remembers them)."""
    try:
        sa, sb = a.Surface, b.Surface
    except Exception:
        return True
    ta, tb = type(sa).__name__, type(sb).__name__
    if ta in KNOWN_SURFACES and tb in KNOWN_SURFACES and ta != tb:
        return False
    if ta == tb == "Plane":
        if abs(abs(sa.Axis.dot(sb.Axis)) - 1.0) > 1e-9:
            return False
        return abs((sb.Position - sa.Position).dot(sa.Axis)) <= tol
    if ta == tb == "Cylinder":
        if abs(sa.Radius - sb.Radius) > tol or abs(abs(sa.Axis.dot(sb.Axis)) - 1.0) > 1e-9:
            return False
        offset = sb.Center - sa.Center
        across = offset - sa.Axis * offset.dot(sa.Axis)
        return across.Length <= tol
    # Any other surface (a loft's, an extrusion of a curve): one of the faces must lie on the
    # other's surface, which shows at points inside it. Two faces that only meet along a
    # curve (the surfboard's fin under the board) are told apart from points alone: the
    # distance between the faces (0 there too) and then a boolean of the two took 10 s.
    return _lies_on(a, sb, tol, samples) or _lies_on(b, sa, tol, samples)


def _lies_on(face, surface, tol, samples=_face_samples):
    """True when points inside `face` lie on `surface` (within tol; the surface may go on
    past the face it belongs to)."""
    for p in samples(face):  # (no points: cannot be told, the common area decides)
        try:
            u, v = surface.parameter(p)
            if (surface.value(u, v) - p).Length > max(tol, 1e-6) * 10:
                return False
        except Exception:
            return True
    return True


SPAN = 1e-4  # mm: a piece of area spans more than this along each of its face's _spans


def _spans(face):
    """Directions along which every piece of the face's area reaches some length: a plane's
    own two (a piece of a plane is flat in it), a cylinder's axis, an extrusion's direction;
    none known for other surfaces."""
    try:
        surface = face.Surface
        kind = type(surface).__name__
        if kind == "Plane":
            n = surface.Axis
            u = n.cross(App.Vector(1, 0, 0))
            if u.Length < 0.5:
                u = n.cross(App.Vector(0, 1, 0))
            u.normalize()
            return (u, n.cross(u))
        if kind == "Cylinder":
            return (surface.Axis,)
        if kind == "SurfaceOfExtrusion":
            return (surface.Direction,)
    except Exception:
        pass
    return ()


def _may_share_area(a, abox, b, bbox):
    """False when faces `a` and `b` surely share no area: the piece they shared would lie in
    both boxes and reach along every direction of each face's _spans, and the boxes' overlap
    does not (a wall of the platter's letters below its top face and a wall of the extrusion
    above it: their boxes meet only in the top face's plane). True when they may."""
    extent = (
        min(abox.XMax, bbox.XMax) - max(abox.XMin, bbox.XMin),
        min(abox.YMax, bbox.YMax) - max(abox.YMin, bbox.YMin),
        min(abox.ZMax, bbox.ZMax) - max(abox.ZMin, bbox.ZMin),
    )
    for face in (a, b):
        for d in _spans(face):
            if abs(d.x) * extent[0] + abs(d.y) * extent[1] + abs(d.z) * extent[2] <= SPAN:
                return False
    return True


def _face_contact(shape, tool, tol=1e-6):
    """True when a face of `tool` lies on a face of `shape` over some area: a profile on a
    body's top extruded upwards, a disc filling a round hole (its side on the hole's wall).
    Only faces whose boxes meet and that lie on one surface are compared (a distance from
    the whole body took 2 s on a plate with 144 holes). Out of budget: True (_within_budget)."""
    return _within_budget(_face_contact_faces, True, shape, tool, tol)


def _face_contact_faces(shape, tool, tol):
    sbox = App.BoundBox(shape_checks.box(shape))
    sbox.enlarge(1e-4)
    faces = None
    known = _Samples()
    for a in tool.Faces:
        abox = a.BoundBox
        box = a.BoundBox
        box.enlarge(1e-4)
        if not box.intersect(sbox):
            continue
        if faces is None:
            from .shape_checks import face_boxes

            faces = face_boxes(shape)
        for b, bbox in faces:
            if not box.intersect(bbox) or not _may_share_area(a, abox, b, bbox):
                continue
            if not _same_surface(a, b, tol, known):
                continue
            if _surface_kind(a) in KNOWN_SURFACES and _surface_kind(b) == _surface_kind(a):
                # One surface: a point inside `a` that is on `b` means they share area.
                if any(_on_face(b, p) for p in known(a)):
                    return True
            try:
                if a.common(b).Area > tol:
                    return True
            except Exception:
                continue
    return False


CURVE_TOUCH = 1e-3  # mm: a curve shorter than this is a point of contact
CURVE_TOL = 1e-4  # mm: a point this near a body's face is on it (an Intersect curve is fitted)
ALONG = (0.2929, 0.5, 0.7071)  # where an edge is looked at (never its ends)


def _edge_points(edge):
    a, b = edge.FirstParameter, edge.LastParameter
    return [edge.valueAt(a + (b - a) * f) for f in ALONG]


def _curve_contact(shape, tool, curves=()):
    """True when an edge of `tool`, or one of `curves` (the profile's edges: a symmetric
    extrude's profile lies inside the solid it sweeps), lies on `shape` along its length.
    Called once the two are known to share no volume, so "in or on" is "on". Only points
    are classified (no boolean: a section of a lofted board took 4 s).

    The book's surfboard fin: its profile is closed by the board's own outline
    (Intersect), so the fin, extruded to both sides, touches the board along that outline
    and nowhere else (the board's underside is round and rises away from the fin's top).
    The Extrude dialog said "Touches no body: a new body is made" with Join shown, and
    made a second body: replay-b, wave 7. Out of budget: False (_within_budget)."""
    return _within_budget(_curve_contact_points, False, shape, tool, curves)


ANALYTIC = ("Plane", "Cylinder", "Cone", "Sphere", "Toroid")


class _Near:
    """Can a point lie on one of a shape's faces? Asked before a costly point-in-solid test: a
    point no face's box holds, or that only analytic faces' boxes hold (their nearest points are
    exact) and whose surfaces pass farther away than tol, is on none (the turntable's base
    around the platter: hundreds of points in the air over its recess were tested at 25 ms
    each)."""

    def __init__(self, shape, tol):
        from .shape_checks import face_boxes

        self.tol = tol
        self.faces = [
            (face, (b.XMin - tol, b.YMin - tol, b.ZMin - tol, b.XMax + tol, b.YMax + tol, b.ZMax + tol))
            for face, b in face_boxes(shape)
        ]
        self._surfaces = {}

    def may_be_on(self, p):
        x, y, z = p.x, p.y, p.z
        for face, (x0, y0, z0, x1, y1, z1) in self.faces:
            if not (x0 <= x <= x1 and y0 <= y <= y1 and z0 <= z <= z1):
                continue
            try:
                key = id(face)
                surface = self._surfaces.get(key)
                if surface is None:
                    surface = self._surfaces[key] = face.Surface
                if type(surface).__name__ not in ANALYTIC:
                    return True
                u, v = surface.parameter(p)
                if (surface.value(u, v) - p).Length <= self.tol * 2:
                    return True
            except Exception:
                return True
        return False


def _curve_contact_points(shape, tool, curves):
    box = App.BoundBox(shape_checks.box(shape))
    box.enlarge(CURVE_TOL)
    near = None
    for edge in list(tool.Edges) + list(curves):
        try:
            if edge.Length < CURVE_TOUCH or not box.intersect(edge.BoundBox):
                continue
            points = _edge_points(edge)
            if not all(box.isInside(p) for p in points):
                continue  # a point outside the box is not on the shape (no costly test)
            if near is None:
                near = _Near(shape, CURVE_TOL)
            if not all(near.may_be_on(p) for p in points):
                continue  # nor is one that lies on none of its faces' surfaces
            # on the shape's faces: in it counting its faces, not in it without them
            if all(_inside(shape, p, CURVE_TOL, True) for p in points) and not any(
                _inside(shape, p, CURVE_TOL, False) for p in points
            ):
                return True
        except Exception:
            continue
    return False


def beside(shape, tool, curves=()):
    """True when the solid `tool` only lies against `shape` along a curve: no point inside
    one of them is in the other, no piece of a face is shared, and a curve of the tool (or
    of `curves`) lies on the shape. Points only, no boolean (it runs with every preview).

    OpenCASCADE's fuse of two such solids is wrong: the surfboard and its fin fused into the
    fin alone (4 faces; the board's deck was no longer drawn). A Join of them is the two
    solids side by side in one body (join_shape), the same set of points as their union.
    Out of budget: False, a plain fuse (_within_budget)."""
    return _within_budget(_beside, False, shape, tool, curves)


def _beside(shape, tool, curves):
    try:
        if _box_overlap(shape.BoundBox, tool.BoundBox) < -CURVE_TOL:
            return False
        # (only points in the other solid's box are tested: one outside is not in it)
        sbox = shape.BoundBox
        sbox.enlarge(1e-4)
        for face in tool.Faces:
            if any(_inside(shape, p, 1e-6, True) for p in _each_face_sample(face, sbox)):
                return False  # inside it, or on one of its faces
        tbox = tool.BoundBox
        tbox.enlarge(1e-4)
        from .shape_checks import face_boxes

        for face, fbox in face_boxes(shape):
            if not fbox.intersect(tbox):
                continue
            if any(_inside(tool, p, 1e-6, True) for p in _each_face_sample(face, tbox)):
                return False
        if not _curve_contact(shape, tool, curves):
            return False
        # a face in common that the few points above missed (a thin wall's ring, whose
        # sample points all fell into its hole: golden extrude_thin_tube)
        return not _face_contact(shape, tool)
    except Exception:
        return False


def join_shape(shape, tool, curves=()):
    """The solid(s) of a Join of `tool` to `shape`: their union, or, when the tool only
    lies against the shape along a curve (beside), both side by side in one body."""
    import Part

    if beside(shape, tool, curves):
        return Part.makeCompound(list(shape.Solids) + list(tool.Solids))
    from . import boolean_guard
    from .extrude import ExtrudeError

    # checked: a join keeps every input (tried again, else refused)
    try:
        return boolean_guard.run(
            shape, [tool], "join", what="Extrude", budget=boolean_guard.BUDGET // 2
        )
    except boolean_guard.BooleanRefused as exc:
        raise ExtrudeError(str(exc))


@stood.asked_for("lead")
def joins_beside(profiles, options, body, lead=None):
    """True when a Join of this extrusion to `body` (as it is before `lead`) is two solids
    side by side (beside): Fission 180's own extrude feature builds that; FreeCAD's Pad
    would fuse them."""
    try:
        profiles = normalize(profiles)
        options = options_with_defaults(options)
        for candidate, shape in candidate_bodies(body.Document, lead, only=body):
            if candidate is body:
                prism = tool_prism(profiles, options, [shape])
                edges = [e for f in global_faces(profiles) for e in f.Edges]
                return beside(shape, prism, edges)
    except Exception:
        return False
    return False


def _surface_kind(face):
    try:
        return type(face.Surface).__name__
    except Exception:
        return ""


def tool_prism(profiles, options, reach=()):
    """The solid the extrusion sweeps, in design coordinates (no boolean with any body).
    "All" goes past everything in `reach`; To Object ends at a plane, a face or a body the
    way Fission 180's own extrude feature ends there. Raises ExtrudeError when it cannot be
    built here."""
    from . import extrude_prism
    from .extrude import global_wires, hole_mode, thin_spec

    profiles = normalize(profiles)
    options = options_with_defaults(options)
    faces = global_faces(profiles)
    wires = global_wires(profiles) if options["thin"] else []
    if not faces and not wires:
        raise ExtrudeError(tr("The profile has no closed area to extrude."))
    normal = profile_normal(profiles)
    sign = _sign1(profiles, options)
    distance = float(options["distance"])
    if options["direction"] == "symmetric":
        length = abs(distance) if options["measurement"] == "whole" else 2.0 * abs(distance)
    else:
        length = abs(distance)
    kind = {"distance": "Length", "all": "ThroughAll", "to_object": "UpToFace"}

    def target(key, extent, side):
        ref = options.get(key)
        if options[extent] != "to_object" or not ref:
            return None
        if extend_of(options, side) == "adjacent" and ref[1].startswith("Face"):
            # the face and its neighbours, in design coordinates
            from .extrude import _side_target, _to_global

            return _to_global(_side_target(ref[0].Shape, ref[1], "adjacent"), ref[0])
        return _ref_global(ref)  # a plane, a face, or a whole body's solid

    def wide(key, extent, side):
        ref = options.get(key)
        if options[extent] != "to_object" or not ref or extend_of(options, side) != "adjacent":
            return None
        from .extrude import _to_global, _wide_target

        found = _wide_target(ref[0].Shape, ref[1], "adjacent")
        return None if found is None else tuple(_to_global(one, ref[0]) for one in found)

    spec = {
        "side_type": {"one_side": "One side", "two_sides": "Two sides", "symmetric": "Symmetric"}[  # no-tr
            options["direction"]
        ],
        "reversed": sign < 0,
        "start_offset": start_offset_of(profiles, options),
        "type": kind[options["extent"]],
        "length": length,
        "taper": float(options["taper"]),
        "target": target("extent_object", "extent", 1),
        "wide": lambda: wide("extent_object", "extent", 1),
        "wide2": lambda: wide("extent_object2", "extent2", 2),
        "extend": extend_of(options, 1),
        "offset": float(options.get("object_offset") or 0.0),
        "type2": kind[options["extent2"]],
        "length2": abs(float(options["distance2"])),
        "taper2": float(options["taper2"]),
        "target2": (
            target("extent_object2", "extent2", 2) if options["direction"] == "two_sides" else None
        ),
        "extend2": extend_of(options, 2),
        "offset2": float(options.get("object_offset2") or 0.0),
        "thin": thin_spec(options),
        "within": side_two_within(options, sign),
        "holes": hole_mode(options),
    }
    try:
        return extrude_prism.build(faces, normal, spec, reach=list(reach), wires=wires)
    except extrude_prism.PrismError as exc:
        raise ExtrudeError(str(exc))


def touched_bodies(profiles, options, lead=None, contact=None):
    """The bodies the extrusion passes through, oldest first: Fusion's automatic list of
    bodies to cut (or join, intersect). A Join also counts bodies it only touches (a
    profile on a face, extruded outwards). Each body is taken as it was before `lead` (the
    extrude being previewed or edited). None when it cannot be told here (an extrusion up
    to a whole body)."""
    options = options_with_defaults(options)
    if contact is None:
        contact = options["operation"] == "join"
    found = in_the_way(profiles, options, lead)
    if found is None:
        return None
    return found[1] if contact else found[0]


def _within_reach(prism, candidates):
    """The volume of `prism` inside the box round the bodies it could act on: the share a
    body takes of an extrusion is counted against that. "All" runs four times the design's
    size past everything, so a hole through the surfboard's 4 mm tail took 0.9 % of it and
    the dialog proposed Join instead of Cut after Flip (replay-b, wave 7)."""
    try:
        import Part

        box = None
        for _body, shape in candidates:
            bb = shape_checks.box(shape)
            if box is None:
                box = App.BoundBox(bb)
            else:
                box.add(bb)
        if box is None:
            return prism.Volume
        box.enlarge(1.0)
        pbox = prism.BoundBox
        if box.isInside(pbox):
            return prism.Volume
        clip = Part.makeBox(
            box.XLength, box.YLength, box.ZLength, App.Vector(box.XMin, box.YMin, box.ZMin)
        )
        inside = prism.common(clip).Volume
        return inside if inside > VOLUME_TOL else prism.Volume
    except Exception:
        return prism.Volume


def _later(lead, ask):
    """`ask`, called later: with the parts as they stood for `lead` then too."""

    def asked():
        with stood.for_dialog(lead):
            return ask()

    return asked


@stood.asked_for("lead")
def in_the_way(profiles, options, lead=None):
    """([bodies the extrusion passes through], [bodies it passes through or only touches],
    [bodies it really overlaps]), oldest first, each body as it was before `lead`; None when
    it cannot be told here. One extrusion solid for all lists (the dialog needs them all:
    Cut lists the first, Join the second, the automatic operation the second and third).

    "Really overlaps" (the automatic Cut): a point well inside the extrusion lies in the
    body, or they share at least START_SHARE of the extrusion's volume. A tapered column
    next to a face profile flares over its edge by a sliver (0.002 %): the first list has
    it (a Cut would take that sliver), but it must not turn an extrude of that face
    outwards into a Cut by itself."""
    profiles = normalize(profiles)
    if not profiles:
        return [], [], []
    options = options_with_defaults(options)
    doc = profiles[0][0].Document
    candidates = candidate_bodies(doc, lead)
    if not candidates:
        return [], [], []
    try:
        prism = tool_prism(profiles, options, [shape for _body, shape in candidates])
    except Exception:
        return None
    # (the Join list: only bodies a Join may change, the active component's; components'
    # _joinable, wave 7. The automatic Cut's own scope is the dialog's: auto_scope.)
    return Way(
        candidates,
        prism,
        lead,
        curves=_later(lead, lambda: [e for f in global_faces(profiles) for e in f.Edges]),
        inner=_later(lead, lambda: _inner_points(prism, _starts(profiles, options), profile_normal(profiles))),
        real=lambda: _within_reach(prism, candidates) * START_SHARE,
    )


def auto_scope(doc, lead=None):
    """(names inside, names direct) for extrude_bodies_core.scope: the bodies that decide
    the operation a dialog proposes by itself. Both are the bodies of the active component
    (components.may_change, the components builder's rule for the report's bug 10: "only
    bodies of the active component do"); a body of another component, or of a component
    inside the active one, never turns an extrude into a Cut or a Join by itself. The
    person can still pick Cut: the Bodies to Cut row then lists every body in the way."""
    try:
        names = [b.Name for b in bodies.present_bodies(doc) if may_join(b, doc, lead)]
        return names, names
    except Exception:
        return None, None  # (cannot be told: every body counts, as before components)


def inside_others(profiles, options, lead=None, own=None, names=None):
    """[the shown bodies of other components (not in `own`, the names auto_scope gives) that
    the extrusion lies mostly inside, together], oldest first; [] when it does not, or when
    `own` is None (the whole design is one component). `names`: only these bodies are
    tested (the ones in_the_way found the extrusion passing through).

    Fusion proposes Cut when "the new body's volume is mostly inside another visible body"
    (an observation Autodesk's J. Strater confirmed; forum: the automatic Cut goes "through
    all components in the assembly"), whichever component is active. That is told apart
    here from a new part that only overlaps another component's part a little (the book's
    Strandbeest link around a pin of the Pins component: New Body)."""
    return at_once(inside_others_in_steps(profiles, options, lead, own, names))


def inside_others_in_steps(profiles, options, lead=None, own=None, names=None):
    """inside_others(), as a generator that looks at one body at each step."""
    if own is None:
        return []
    from . import extrude_bodies_core as core

    try:
        profiles = normalize(profiles)
        if not profiles:
            return []
        options = options_with_defaults(options)
        own = set(own)
        candidates = [
            (body, shape)
            for body, shape in candidate_bodies(profiles[0][0].Document, lead)
            if body.Name not in own and (names is None or body.Name in names)
        ]
        if not candidates:
            return []
        with stood.for_dialog(lead):
            prism = tool_prism(profiles, options, [shape for _body, shape in candidates])
        yield
        shared = yield from Way(candidates, prism, lead).volumes_in_steps(core.OTHERS_SHARE * prism.Volume)
        if not core.mostly_inside([volume for _met, volume in shared], prism.Volume):
            return []
        return [met.body for met, _volume in shared]
    except Exception as exc:
        warn("extrude: bodies of other components: %s" % exc)
        return []


HEAVY_POLES = 100  # a curve with more is drawn lighter for start_state's slices
LIGHT_MM = 0.01  # how far the lighter curve may lie beside it
LIGHT_INSET = 0.05  # mm (at most 0.2 % of the profile's size): the slice's edges are pulled in


def _light_edge(edge):
    """The heavy curve through as few of its points as keep it within LIGHT_MM, or itself."""
    import Part

    checked = [Part.Vertex(p) for p in edge.discretize(Number=61)]
    for number in (60, 150, 400):
        curve = Part.BSplineCurve()
        curve.interpolate(edge.discretize(Number=number))
        light = curve.toShape()
        if all(light.distToShape(v)[0] <= LIGHT_MM for v in checked):
            return light
    return edge


def _light_face(face):
    """The profile for start_state's slices: `face`, or, when it has heavy curves (a lofted
    board's outline as Intersect draws it, a spline of 1000 points), one with lighter ones, a
    hair smaller. start_state asks for 1 % of a slice; one cut with the outline took 13 s, at
    every change in the dialog. A hair smaller: such a profile runs along the body's surface, and
    a curve almost on that surface makes FreeCAD's boolean slow or wrong (it gave all of the
    slice, and more, where they share nothing)."""
    import Part

    try:
        if not any(getattr(e.Curve, "NbPoles", 0) > HEAVY_POLES for e in face.Edges):
            return face
        wires = []
        for wire in face.Wires:
            edges = []
            for edge in wire.Edges:
                if getattr(edge.Curve, "NbPoles", 0) > HEAVY_POLES and not edge.isClosed():
                    edge = _light_edge(edge)
                edges.append(edge)
            wires.append(Part.Wire(Part.__sortEdges__(edges)))
        light = Part.Face(wires)
        inset = min(LIGHT_INSET, 0.002 * face.BoundBox.DiagonalLength)
        light = light.makeOffset2D(-inset).Faces[0]
        if light.isValid() and 0.9 * face.Area < light.Area < face.Area:
            same_way = light.normalAt(0, 0).dot(face.normalAt(0, 0)) > 0
            return light if same_way else light.reversed()
    except Exception as exc:
        log("extrude: the profile's curves stay as they are for the start test (%s)" % exc)
    return face


def start_state(profiles, options, lead=None, inside=None, on=None):
    """(starts inside, starts on) for the automatic operation (extrude_bodies_core):

    starts inside  the first 0.01 mm of the extrusion lies in a body's material (any body
                   it can act on, not only the profile's own; one point of the profile was
                   tested before, so a profile across a gap between two bodies stayed a
                   Join). At least 1 % of that slice must be inside (START_SHARE). One Side
                   and Two Sides: side one's slice; Symmetric: both ways (a profile on a
                   plane through the part; before wave 7 a symmetric extrude never counted,
                   so Symmetric turned a Cut into a Join).
    starts on      that slice lies on a face of a body (the profile is a face of the body,
                   or a sketch on it) without being inside one.

    inside / on: the names of the bodies that count for each (None: all)."""
    return at_once(start_state_in_steps(profiles, options, lead, inside, on))


def start_state_in_steps(profiles, options, lead=None, inside=None, on=None):
    """start_state(), as a generator that looks at one body at each step."""
    try:
        profiles = normalize(profiles)
        options = options_with_defaults(options)
        if not profiles:
            return False, False
        candidates = candidate_bodies(profiles[0][0].Document, lead)
        if not candidates:
            return False, False
        # (wave 7, bug 10: only material of the active component proposes a Cut; the
        # dialog passes those bodies as `inside` and `on`: auto_scope)
        inside = None if inside is None else set(inside)
        on = None if on is None else set(on)
        with stood.for_dialog(lead):
            if options["direction"] == "symmetric":
                signs = (1.0, -1.0)
            else:
                signs = (_sign1(profiles, options),)
            normal = profile_normal(profiles)
            offset = start_offset_of(profiles, options)
            starts = _starts(profiles, options)
        if options["extent"] == "distance" and side_two_within(options):
            # both sides go the same way: the extrusion starts where the nearer one ends
            offset += signs[0] * min(abs(float(options[k])) for k in ("distance", "distance2"))
        sides = []  # per side: (slices, points just past the profile)
        for sign in signs:
            pieces, points = [], []
            for face in starts:
                face = _light_face(face).copy()
                if abs(offset) > TOL:
                    face.translate(normal * offset)
                pieces.append(face.extrude(normal * (0.01 * sign)))
                # points inside the profile, just past it (a quick yes before the boolean)
                points += [p + normal * (0.005 * sign) for p in _face_samples(face)]
                yield
            sides.append((pieces, points))

        def side_inside(pieces, points):
            for body, shape in candidates:
                if inside is not None and body.Name not in inside:
                    continue
                if _holds_any(shape, points):
                    return True
                for piece in pieces:
                    if _overlaps(shape, piece, volume=max(1e-9, piece.Volume * START_SHARE)):
                        return True
                yield
            return False

        for pieces, points in sides:
            if not (yield from side_inside(pieces, points)):
                break
        else:
            return True, False
        for body, shape in candidates:
            if on is not None and body.Name not in on:
                continue
            for pieces, _points in sides:
                for piece in pieces:
                    try:
                        gap = _box_overlap(shape_checks.box(shape), piece.BoundBox)
                        if gap < -1e-4:
                            continue
                        if _face_contact(shape, piece):
                            return False, True
                    except Exception:
                        continue
            yield
    except Exception:
        return False, False
    return False, False


def starts_in_material(profiles, options, lead=None, only=None):
    """Fusion's automatic Cut, the quick part: start_state()'s "starts inside"."""
    return start_state(profiles, options, lead, inside=only)[0]


@stood.asked_for("lead")
def follower_tool(lead, reach=None):
    """The lead's extrusion as a solid in design coordinates, for its followers: FreeCAD's
    own tool solid (AddSubShape) when the lead has one, else built again with `reach` (the
    follower's body) as the end of "All": PartDesign sizes All from the lead's body only,
    which stopped short of a body further away. A Revolve, Sweep or Loft lead: lead_tool."""
    if lead_kind(lead) in ("revolve", "sweep", "loft"):
        return lead_tool(lead)
    if lead_kind(lead) == "hole":
        from . import hole_bodies

        return hole_bodies.tool(lead, [reach] if reach is not None else [])
    profiles, options = read(lead)
    options = options_with_defaults(dict(options, bodies=None))
    sides = [options["extent"]]
    if options["direction"] == "two_sides":
        sides.append(options["extent2"])
    sub = None
    if "AddSubShape" in lead.PropertiesList and "all" not in sides:
        try:
            sub = lead.AddSubShape
        except Exception:
            sub = None
    if sub is not None and not sub.isNull() and sub.Solids:
        return _placed_tool(lead, sub)
    return tool_prism(profiles, options, [reach] if reach is not None else [])


def _off(obj):
    return bodies.is_suppressed(obj) or not bodies.is_active_step(obj)


def _failed(obj):
    state = list(getattr(obj, "State", []))
    return "Invalid" in state or "Error" in state


class ExtrudeFollower:
    """A multi-body extrude's step in another body (hidden, Fission180Role ExtrudeFollower): it
    cuts that body with the lead's extrusion, or keeps only what lies inside it. It stores no
    sizes of its own; everything comes from the lead ("Source"), so dialog edits, Change
    Parameters, formulas and reopened files all flow through the lead. Saved in files as
    "fission180.extrude_bodies.ExtrudeFollower": keep the name and the properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        if "Source" not in obj.PropertiesList:
            obj.addProperty(
                "App::PropertyLinkGlobal", "Source", "Extrude", "The extrude this step follows"
            )
        if "Operation" not in obj.PropertiesList:
            obj.addProperty("App::PropertyEnumeration", "Operation", "Extrude", "Cut or Intersect")
            obj.Operation = ["Cut", "Intersect"]
            obj.Operation = "Cut"
        if "Refine" not in obj.PropertiesList:
            obj.addProperty("App::PropertyBool", "Refine", "Extrude", "Merge faces, like Fusion")
            obj.Refine = True
        if WARNING not in obj.PropertiesList:
            # 4 hidden, 16 setting it does not mark the step for recompute
            obj.addProperty(
                "App::PropertyString", WARNING, "Fission180", "Why the timeline warns", 4 | 16
            )
        if USED_UP not in obj.PropertiesList:
            obj.addProperty(
                "App::PropertyBool", USED_UP, "Fission180", "The cut takes all of the body", 4 | 16
            )

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.lays
    def execute(self, obj):
        try:
            self._build(obj)
        except ExtrudeError:
            bodies.pass_through(obj)  # the body as it was before it; the extrude shows red
            raise
        except Exception as exc:
            bodies.pass_through(obj)
            body = owner_body(obj)
            raise ExtrudeError(
                tr("The extrude cannot be applied to {body}: {error}", body=body.Label, error=str(exc))
                if body is not None
                else tr("The extrude cannot be applied to this body: {error}", error=str(exc))
            )

    def _build(self, obj):
        base = obj.BaseFeature
        body = owner_body(obj)
        label = body.Label if body is not None else tr("this body", about="in place of a body's name")
        _set_used_up(obj, False)
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            raise ExtrudeError(tr("{body} has no solid here for the extrude to act on.", body=label))
        lead = lead_of(obj)
        if lead is None or _off(lead) or _failed(lead) or getattr(obj, "Suppressed", False):
            # No lead any more (deleted), or it is off: the body stays as it was.
            obj.Shape = bodies.baked(base.Shape)
            _set_note(obj, "")
            return
        since = bodies.moved_since(obj, body, lead)  # (a pasted copy: the extrude goes through it where it did)
        shape, reaches = _worked_out(base, lead, obj.Operation, bool(obj.Refine), since=since)
        if shape is None:
            if obj.Operation == "Intersect":
                raise ExtrudeError(
                    tr("{body} does not overlap the extrusion, so Intersect would leave nothing of it.", body=label)
                )
            # The cut takes all of the body: it is used up, like a Combine's tool body
            # (hidden, out of the browser, back when the extrude is undone, suppressed or
            # rolled back). Its solid stays as it was, so nothing later fails on an empty
            # body. Fusion removes a body a cut swallows instead of refusing (guess).
            obj.Shape = bodies.baked(base.Shape)
            _set_note(obj, "")
            _set_used_up(obj, True)
            return
        _set_note(obj, "" if reaches else tr("The extrusion no longer reaches {body}; it stays as it was.", body=label))
        obj.Shape = bodies.to_local(shape, body)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


_AHEAD = []  # [(what it was made of, the base's shape (its key is its own while it lives), what came out)]


@in_pieces
def _worked_out(base, lead, operation, refine, ahead=False, since=None):
    """(what the lead leaves of `base`, a step of another body, in design coordinates, or None: nothing; does a cut
    reach it at all). A dialog may have worked it out already, of the same shapes (work_ahead). since: how the lead's
    part moved since (bodies.moved_since): the other body is laid where it stood for it, and what is left laid back."""
    before = bodies.global_shape(base)
    if since is not None:
        before = bodies.moved_by(before, since)
        shape, reaches = yield from _cut_or_kept.pieces(before, follower_tool(lead, before), operation, refine)
        return (None if shape is None else bodies.moved_by(shape, since.inverse())), reaches
    tool = follower_tool(lead, before)
    if not ahead and not _AHEAD:
        return (yield from _cut_or_kept.pieces(before, tool, operation, refine))
    kept, place = base.Shape, stood.frame_of(base).toMatrix().A  # (read once: the design may change between two pieces)
    key = (_shape_key(kept), place, tool.exportBrepToString(), operation, refine)
    for known, _kept, found in _AHEAD:
        if known == key:
            return found
    found = yield from _cut_or_kept.pieces(before, tool, operation, refine)
    if ahead:
        _AHEAD.append((key, kept, found))
    return found


def _shape_key(shape):
    return (shape.hashCode(), shape.ShapeType, shape.Placement.toMatrix().A)


@in_pieces
def _cut_or_kept(before, tool, operation, refine):
    from . import boolean_guard

    try:  # checked: a cut never adds material... (tried again, else refused)
        half = boolean_guard.BUDGET // 2  # (recomputed often: fewer points looked at)
        how = "intersect" if operation == "Intersect" else "cut"
        result = yield from boolean_guard.run.pieces(before, [tool], how, what="Extrude", pieces=False, budget=half)
    except boolean_guard.BooleanRefused as exc:
        raise ExtrudeError(str(exc))
    yield
    solids = bodies.solids_of(result)
    if not solids:
        return None, True
    shape = bodies.as_result(solids, refine=refine)
    if operation != "Cut":
        return shape, True
    yield
    changed = any(shape.countElement(what) != before.countElement(what) for what in ("Face", "Edge", "Vertex"))
    if changed and _shares(before, tool):
        return shape, True  # (measuring two big bodies took longer than cutting one)
    yield
    left = shape_checks.volume(shape)
    yield
    return shape, abs(left - shape_checks.volume(before)) >= 1e-9


def _shares(shape, tool):
    """True: they share some volume. False: hardly any, or it is not known."""
    try:
        if _about_shared(shape, tool, VOLUME_TOL) is not None:
            return True
        return shape_checks.common_volume(shape, tool) > VOLUME_TOL  # (remembered: a dialog's list of bodies asks too)
    except Exception:
        return False


@in_pieces
def work_ahead(lead, body, operation="Cut"):
    """What the lead's new step in `body` will come out as, worked out before the step is made: a dialog does it
    between two events, a piece at a time (work_ahead.pieces). The step finds it when it is computed (_worked_out);
    once the steps are there: forget_ahead()."""
    base = place_in(body, lead) or body.Tip
    if base is not None and not base.Shape.isNull() and base.Shape.Solids:
        try:
            yield from _worked_out.pieces(base, lead, operation, refine=True, ahead=True)
        except ExtrudeError:
            pass  # (said by the step itself)


def ahead_in_steps(lead):
    """The lead computed, then work_ahead() for each other body it already has a step in: a generator, a piece at each
    step. The recompute after it finds all of that done. Nothing at all where the lead stays in its own body, or is a
    shape whose steps in other bodies cut for themselves (primitive_bodies.py)."""
    if not lead_kind(lead):
        return
    others = [step for step in followers_of(lead) if not is_merge(step) and not is_pieces(step) and not _off(step)]
    if not others or not compute_alone(lead):
        return
    yield
    for step in others:
        body = owner_body(step)
        if body is not None:
            yield from work_ahead.pieces(lead, body, step.Operation)
            yield


def compute_alone(step):
    """`step` computed now, what it is made of first (an extrusion's profile), and nothing that hangs on it: that
    waits, as Document.recompute leaves it on its way through the design. False: something it is made of waits further
    back, or a step failed (the recompute tells it all)."""
    from . import preview

    for obj in step.OutList:
        if "Touched" in obj.State and not compute_alone(obj):
            return False
    if any("Touched" in obj.State for obj in step.OutListRecursive):
        return False
    if "Touched" not in step.State and not step.MustExecute:
        return True
    with preview.quiet():
        step.recompute()
    if not step.isValid():
        return False
    step.purgeTouched()
    for user in step.InList:
        user.enforceRecompute()
    return True


def forget_ahead():
    del _AHEAD[:]


def _set_used_up(obj, value):
    try:
        if USED_UP in obj.PropertiesList and bool(getattr(obj, USED_UP)) != bool(value):
            setattr(obj, USED_UP, bool(value))
    except Exception:
        pass


def used_up_by(lead):
    """The bodies the cut `lead` takes completely (they are used up), oldest first."""
    found = []
    for obj in followers_of(lead):
        body = owner_body(obj)
        if body is not None and getattr(obj, USED_UP, False) and body not in found:
            found.append(body)
    return found


def _set_note(obj, text):
    try:
        if getattr(obj, WARNING, "") != text:
            setattr(obj, WARNING, text)
    except Exception:
        pass


def _hide_helper(obj):
    if not App.GuiUp:
        return
    try:
        if "ShowInTree" in obj.ViewObject.PropertiesList:
            obj.ViewObject.ShowInTree = False
    except Exception:
        pass
    try:
        from .extrude_ui import FollowerViewProvider

        FollowerViewProvider(obj.ViewObject)
    except Exception:
        pass


def _add_source(obj, lead):
    if "Source" not in obj.PropertiesList:
        obj.addProperty(
            "App::PropertyLinkGlobal", "Source", "Extrude", "The extrude this step follows"
        )
    if obj.Source is not lead:
        obj.Source = lead


def _new_follower(body, lead, operation, times=None):
    """A follower in `body` at the extrude's place in time: after the body's last step that
    comes before the extrude in the timeline (editing an older extrude must not put its cut
    after that body's later steps), or at the marker for a new extrude."""
    place = place_in(body, lead, times)
    if place is None or place is body.Tip:
        obj = bodies.insert_after_tip(body, INTERSECT_TYPE, "ExtrudeFollower")
    else:
        obj = lead.Document.addObject(INTERSECT_TYPE, "ExtrudeFollower")
        body.insertObject(obj, place, True)
    ExtrudeFollower(obj)
    _mark(obj, FOLLOWER_ROLE)
    obj.Source = lead
    obj.Operation = operation
    _hide_helper(obj)
    return obj


def _new_merge(lead):
    """A Join's follower: a Combine right after the lead that merges the other bodies in."""
    from . import combine

    body = owner_body(lead)
    obj = lead.Document.addObject(INTERSECT_TYPE, "ExtrudeMerge")
    body.insertObject(obj, lead, True)
    combine.CombineFeature(obj)
    obj.Operation = "Join"
    obj.NewBody = False
    obj.KeepTools = False
    _mark(obj, FOLLOWER_ROLE)
    _add_source(obj, lead)
    _hide_helper(obj)
    return obj


def remove_follower(follower):
    if is_pieces(follower):
        from . import extrude_pieces

        extrude_pieces.remove(follower)  # with the bodies of its pieces
        return
    bodies.remove_step(follower)


def _show_only_tip(body):
    """The body is drawn through its Tip: show exactly that step (a step added or removed
    by code left the wrong one shown)."""
    if not App.GuiUp or body is None:
        return
    tip = body.Tip
    try:
        for obj in body.Group:
            if not obj.isDerivedFrom("PartDesign::Feature") or obj.ViewObject is None:
                continue
            want = obj is tip
            if obj.ViewObject.Visibility != want:
                obj.ViewObject.Visibility = want
    except Exception:
        pass


def merge_tip(lead):
    """A Join's merge comes right after the lead: when the lead is its body's end, the
    merge is."""
    body = owner_body(lead)
    if body is None or body.Tip is not lead:
        return
    for follower in followers_of(lead):
        if sits_after_lead(follower) and owner_body(follower) is body:
            body.Tip = follower
            _show_only_tip(body)
            return


def ends_body(body, step):
    """True when `step` is its body's end: the Tip, or followed only by its own Join's merge
    (an edited step rebuilt as another kind must become the end again)."""
    tip = getattr(body, "Tip", None) if body is not None else None
    if tip is None or step is None:
        return False
    if tip is step:
        return True
    return sits_after_lead(tip) and tip in followers_of(step)


def _save_bodies(lead, participants):
    meta = lead_meta(lead)
    if participants is None:
        if "bodies" not in meta:
            return
        meta.pop("bodies")
    else:
        meta["bodies"] = [b.Name for b in participants]
    _lead_save(lead, meta)


def sync_followers(lead, participants, options, old=None):
    """Make the follower steps match the bodies the extrude acts on: keep, update, remove,
    create (like move.build). `old`: the lead this one replaces (its followers move over).
    Cut / Intersect: one ExtrudeFollower per other body. Join: one merge after the lead."""
    from . import extrude_bodies_core as core

    op = options["operation"]
    home = owner_body(lead)
    others = []
    if participants and op in ("cut", "intersect", "join"):
        others = [b for b in participants if b is not home]
    have = []
    for obj in followers_of(lead) + (
        followers_of(old) if old is not None and old is not lead else []
    ):
        if is_pieces(obj):
            continue  # a New Body extrude's own pieces step: extrude_pieces.sync
        if obj not in have and owner_body(obj) is not None:
            have.append(obj)
    doc = lead.Document
    places = stood.known(lead if old is None else old)
    if old is not None:
        stood.hand_over(old, lead)
    plan = core.follower_plan(
        op,
        home.Name,
        [b.Name for b in others],
        [(o.Name, owner_body(o).Name, "merge" if is_merge(o) else "cut") for o in have],
    )
    for name in plan["remove"]:
        remove_follower(doc.getObject(name))
    kind = "Intersect" if op == "intersect" else "Cut"
    touched = set()
    times = None
    for body in others if op in ("cut", "intersect") else []:
        name = plan["keep"].get(body.Name)
        if name is None:
            if times is None:
                times = step_times(doc)
            obj = _new_follower(body, lead, kind, times)
            stood.enter(obj, places)
            touched.add(body.Name)
        else:
            obj = doc.getObject(name)
            if obj.Source is not lead:
                obj.Source = lead
            if obj.Operation != kind:
                obj.Operation = kind
        label = "%s (%s)" % (lead.Label, body.Label)
        if obj.Label != label:
            obj.Label = label
    if op == "join" and others:
        if plan["new_merge"]:
            merge = _new_merge(lead)
        else:
            merge = doc.getObject(plan["merge"])
            _add_source(merge, lead)
        tools = [t for t in merge.Tools if _alive(t) and owner_body(t) in others]
        taken = {owner_body(t).Name for t in tools}
        for body in others:
            if body.Name not in taken and body.Tip is not None:
                tools.append(body.Tip)
        if list(merge.Tools) != tools:
            merge.Tools = tools
        label = "%s (merge)" % lead.Label  # no-tr
        if merge.Label != label:
            merge.Label = label
    _save_bodies(lead, participants)
    merge_tip(lead)
    doc = lead.Document
    for name in touched:
        _show_only_tip(doc.getObject(name))


def preview_cuts(lead):
    """[(body, removed solid in design coordinates)] of what a Cut extrude takes away from
    each body it acts on (for a red "this goes" overlay while the dialog is open)."""
    found = []
    if lead is None or not _alive(lead):
        return found
    try:
        cut = lead_operation(lead) == "cut"
    except Exception:
        cut = False
    if not cut:
        return found
    for obj in [lead] + followers_of(lead):
        if is_merge(obj):
            continue
        body = owner_body(obj)
        try:
            base = obj.BaseFeature
            if base is None or base.Shape.isNull():
                continue
            removed = bodies.global_shape(base).cut(bodies.global_shape(obj))
            if removed.Solids:
                found.append((body, removed))
        except Exception:
            continue
    return found


def follower_problem(lead):
    """("error" | "warning", reason) of the first follower of `lead` with a problem, or
    ("", ""): the timeline shows it on the lead, the extrude's only step."""
    for obj in followers_of(lead):
        body = owner_body(obj)
        where = body.Label if body is not None else obj.Label
        if _failed(obj) and not getattr(obj, "Suppressed", False):
            try:
                text = failed_steps.why(obj)
            except Exception:
                text = ""
            # The follower's own messages name the body already.
            return "error", text or tr("{body} could not be changed.", body=where)
        note = getattr(obj, WARNING, "")
        if note:
            return "warning", known_text(note)
    return "", ""


def orphan_followers(doc):
    """Follower steps whose extrude is gone (deleted with FreeCAD's own Delete)."""
    return [o for o in doc.Objects if is_follower(o) and lead_of(o) is None]
