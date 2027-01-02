# SPDX-License-Identifier: LGPL-2.1-or-later
"""Modify steps over several bodies in one timeline step (no Qt; the dialogs and the
golden-model builder both use it).

Fusion's Shell, Draft and Scale take faces (or bodies) of several bodies at once, and a
Pattern of an extrude that cut several bodies repeats the cut in each of them: one item in
the timeline. In FreeCAD a step belongs to one body, so the step the dialog makes (the
"lead") lives in the first body and every other body gets a hidden follower step:

  Fission180Role "ModifyFollower"   never a timeline step of its own (timeline_ops lists it
                                  with FOLLOWER_ROLES: rolling back, suppressing, moving and
                                  deleting the lead takes the followers along)
  Source                          the lead step; the follower reads every size from it, so
                                  dialog edits, Change Parameters, formulas and reopened
                                  files all flow through the lead
  its own picks                   the faces of its own body (Shell, Draft)

A follower keeps the body as it was (passes its solid through) when its lead is gone. The
follower kinds are the classes at the end of this file: ShellFollower, DraftFollower,
ScaleFollower, ScaleCopyFollower, MirrorFollower and PatternFollower. Saved files store "fission180.modify_bodies.<Class>":
keep the names and the properties.
"""

import FreeCAD as App

from . import bodies
from . import failed_steps
from . import merge_faces, stood
from .i18n import known_text, tr

ROLE_PROP = "Fission180Role"
ROLE = "ModifyFollower"
TYPE = "PartDesign::FeaturePython"
WARNING = "Fission180Warning"  # the timeline shows this text as the lead's warning


class FollowerError(ValueError):
    """A follower cannot be computed; the message says why and what to try."""


# -- finding followers ------------------------------------------------------------------------
def is_follower(obj):
    try:
        return getattr(obj, ROLE_PROP, "") == ROLE
    except Exception:
        return False


def lead_of(obj):
    """The step a follower follows (None once it was deleted)."""
    lead = getattr(obj, "Source", None)
    return lead if lead is not None and bodies.alive(lead) else None


def lead_or_self(obj):
    """The lead of a follower, else the object itself (a double-click on a follower edits
    its lead)."""
    if is_follower(obj):
        lead = lead_of(obj)
        if lead is not None:
            return lead
    return obj


def followers_of(lead):
    """The hidden steps `lead` drives in the other bodies, oldest first."""
    if lead is None or not bodies.alive(lead):
        return []
    found = []
    try:
        users = list(lead.InList)
    except Exception:
        return []
    for obj in users:
        if is_follower(obj) and getattr(obj, "Source", None) is lead and obj not in found:
            if bodies.alive(obj):
                found.append(obj)
    return sorted(found, key=lambda o: o.ID)


def follower_problem(lead):
    """("error" | "warning", reason) of the first follower of `lead` with a problem, or
    ("", ""): the timeline shows it on the lead, the only step a person sees. (A Shell, Draft,
    Scale, Lip or Snap Fit that no longer worked in another body than its own said nothing:
    that body just kept its old shape.)"""
    for obj in followers_of(lead):
        if getattr(obj, "Suppressed", False):
            continue
        state = list(getattr(obj, "State", []))
        if "Invalid" in state or "Error" in state:
            body = bodies.body_of(obj)
            where = body.Label if body is not None else obj.Label
            try:
                text = failed_steps.why(obj)
            except Exception:
                text = ""
            return "error", known_text(text) or tr("{body} could not be changed.", body=where)
        note = getattr(obj, WARNING, "")
        if note:
            return "warning", known_text(note)
    return "", ""


def follower_in(lead, body):
    """The follower of `lead` in `body`, or None."""
    for obj in followers_of(lead):
        if bodies.body_of(obj) is body:
            return obj
    return None


def bodies_of(lead):
    """The lead's body first, then the bodies of its followers."""
    found = []
    for obj in [lead] + followers_of(lead):
        body = bodies.body_of(obj)
        if body is not None and body not in found:
            found.append(body)
    return found


def orphans(doc):
    """Followers whose lead was deleted (by FreeCAD's own Delete, which knows nothing of
    them): they go too, a moment later."""
    found = []
    for obj in doc.Objects:
        if is_follower(obj) and lead_of(obj) is None:
            found.append(obj)
    return found


def remove_orphans(doc):
    for obj in orphans(doc):
        remove(obj)


# -- making and removing followers ------------------------------------------------------------
def step_times(doc):
    """{name: place in the timeline} of every step, followers at their lead's place."""
    from . import extrude_bodies

    times = extrude_bodies.step_times(doc)
    for obj in doc.Objects:
        if is_follower(obj):
            lead = getattr(obj, "Source", None)
            if lead is not None and lead.Name in times:
                times[obj.Name] = times[lead.Name]
    return times


def _place(body, lead):
    """The step of `body` a follower of `lead` comes after: the body's last step before the
    lead in the timeline (an older step being edited acts on each body as it was then), or
    its Tip for a new step at the marker. None: nothing of the body exists there yet."""
    from . import extrude_bodies

    try:
        return extrude_bodies.place_in(body, lead, step_times(lead.Document))
    except Exception:
        return body.Tip


def add(body, lead, proxy, name):
    """A new follower step of `lead` in `body` (proxy: one of the classes below). Not
    recomputed. Raises FollowerError when the body has no solid at the lead's place."""
    place = _place(body, lead)
    if place is None or place.Shape.isNull() or not place.Shape.Solids:
        raise FollowerError(tr("{body} has no solid at this point of the timeline.", body=body.Label))
    doc = lead.Document
    if place is body.Tip:
        obj = bodies.insert_after_tip(body, TYPE, name)
    else:
        obj = doc.addObject(TYPE, name)
        body.insertObject(obj, place, True)
    proxy(obj)
    bodies.add_prop(obj, "App::PropertyString", ROLE_PROP, "Fission180")
    setattr(obj, ROLE_PROP, ROLE)
    obj.Source = lead
    if hasattr(obj, "Refine"):
        obj.Refine = True
    _hide(obj)
    return obj


def base_for(lead, body):
    """The step a follower of `lead` in `body` builds on (where its faces are picked): the
    follower's own base when it exists, else where a new one would go."""
    follower = follower_in(lead, body) if lead is not None else None
    if follower is not None and follower.BaseFeature is not None:
        return follower.BaseFeature
    if lead is None:
        return body.Tip
    return _place(body, lead)


def sync(lead, members, proxy, name, as_it_stood=True):
    """Make `lead`'s followers match `members`, [(body, face names or None)] for the bodies
    other than the lead's: existing ones keep their place and get the new picks, missing
    ones are made, the others removed. Returns the followers (members' order). A new one takes
    the lead's part from where the others do (stood.py); as_it_stood=False: from where it is now
    (a groove, in a body that was found because it touches now)."""
    wanted = [(b, n) for b, n in members if b is not None and b is not bodies.body_of(lead)]
    keep = {b.Name for b, _n in wanted}
    places = stood.known(lead) if as_it_stood else {}
    for obj in followers_of(lead):
        body = bodies.body_of(obj)
        if body is None or body.Name not in keep or not isinstance(obj.Proxy, proxy):
            remove(obj)
    out = []
    for body, names in wanted:
        obj = follower_in(lead, body)
        if obj is None:
            obj = add(body, lead, proxy, name)
            stood.enter(obj, places)
        if names is not None and "Faces" in obj.PropertiesList:
            base = obj.BaseFeature or base_for(lead, body)
            set_faces(obj, base, names)
        out.append(obj)
    return out


def remove(follower):
    bodies.remove_step(follower)


def remove_all(lead):
    for obj in followers_of(lead):
        remove(obj)


def move_followers(old, new):
    """`new` replaces the step `old` (the dialog rebuilt it as the other kind of feature):
    its followers follow `new`."""
    for obj in followers_of(old):
        try:
            obj.Source = new
        except Exception:
            pass


def _hide(obj):
    if not App.GuiUp:
        return
    try:
        if "ShowInTree" in obj.ViewObject.PropertiesList:
            obj.ViewObject.ShowInTree = False
    except Exception:
        pass
    try:
        from .modify_bodies_gui import FollowerViewProvider

        FollowerViewProvider(obj.ViewObject)
    except Exception:
        pass


# -- coordinates -------------------------------------------------------------------------------
def placement_of(obj):
    """The global placement of the body `obj` belongs to; outside a body, of its component (a
    component's own origin plane), identity at the top of the design."""
    body = bodies.body_of(obj)
    try:
        if body is None:
            body = obj.getParentGeoFeatureGroup()
        return stood.place_of(body) if body is not None else stood.frame_of(obj)
    except Exception:
        return App.Placement()


def _as_it_stood(source, target):
    """From the coordinates of the body of `source` to those of the body of `target`, a step pasted by
    0.1.0-beta.7.1.1 (bodies.other_stood) whose lead stands in no body. None: as placement_of says."""
    if bodies.body_of(source) is not None or stood.read(target):
        return None
    return bodies.other_stood(target)


def point_between(point, source, target):
    """A point in `source`'s body coordinates as `target`'s body coordinates."""
    way = _as_it_stood(source, target)
    if way is not None:
        return way.multVec(point)
    glob = placement_of(source).multVec(point)
    return placement_of(target).inverse().multVec(glob)


def vector_between(vector, source, target):
    way = _as_it_stood(source, target)
    if way is not None:
        return way.Rotation.multVec(vector)
    glob = placement_of(source).Rotation.multVec(vector)
    return placement_of(target).Rotation.inverted().multVec(glob)


def shape_between(shape, source, target):
    """A copy of a shape in `source`'s body coordinates in `target`'s body coordinates."""
    out = bodies.baked(shape)
    move = _as_it_stood(source, target) or placement_of(target).inverse().multiply(placement_of(source))
    if not move.isIdentity():
        out.transformShape(move.toMatrix(), True)
    return out


def placement_between(move, source, target):
    """A move (App.Placement acting on `source`'s body coordinates) as the same move acting
    on `target`'s body coordinates."""
    way = _as_it_stood(source, target)
    if way is not None:
        return way.multiply(move).multiply(way.inverse())
    a, b = placement_of(source), placement_of(target)
    return b.inverse().multiply(a).multiply(move).multiply(a.inverse()).multiply(b)


# -- the follower steps ------------------------------------------------------------------------
def _set_note(obj, text):
    try:
        if WARNING not in obj.PropertiesList:
            if not text:
                return
            obj.addProperty("App::PropertyString", WARNING, "Fission180", "Timeline warning", 4 | 16)
        if getattr(obj, WARNING) != text:
            setattr(obj, WARNING, text)
    except Exception:
        pass


class _Follower:
    """What every follower shares: the Source link, Refine, and an execute that passes the
    body through when the lead is gone."""

    KIND = "Follower"

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    def ensure_properties(self, obj):
        if "Source" not in obj.PropertiesList:
            obj.addProperty("App::PropertyLinkGlobal", "Source", "Follower", "The step it follows")
        if "Refine" not in obj.PropertiesList:
            obj.addProperty("App::PropertyBool", "Refine", "Follower", "Merge faces, like Fusion")
            obj.Refine = True
        bodies.mark(obj, self.KIND)
        self.extra_properties(obj)

    def extra_properties(self, obj):
        pass

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.step
    def execute(self, obj):
        base = obj.BaseFeature
        body = bodies.body_of(obj)
        label = body.Label if body is not None else tr("this body", about="in place of a body's name")
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            bodies.pass_through(obj)
            raise FollowerError(tr("{body} has no solid here for the step to act on.", body=label))
        lead = lead_of(obj)
        if lead is None or getattr(obj, "Suppressed", False):
            obj.Shape = base.Shape.copy()  # no lead any more: the body stays as it was
            return
        try:
            shape = self.build(obj, lead, base.Shape.copy())
        except Exception as exc:
            bodies.pass_through(obj)
            raise FollowerError(tr("{step} cannot be applied to {body}: {error}", step=lead.Label, body=label, error=exc))
        if bool(getattr(obj, "Refine", True)):
            try:
                shape = merge_faces.refined(shape)
            except Exception:
                pass
        obj.Shape = shape

    def build(self, obj, lead, base_shape):
        return base_shape

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _face_names(obj, no_longer):
    """The follower's own picked faces. `no_longer`: what the step says of one that is gone."""
    from . import some_picks

    gone = some_picks.lost_pick(obj, "Faces")
    if gone:
        raise FollowerError(no_longer % gone)
    link = getattr(obj, "Faces", None)
    return [s.lstrip("?") for s in (link[1] if link else []) if s]


def set_faces(obj, base, names):
    """The follower's own picked faces (on `base`, the step before it)."""
    names = list(names or [])
    old = obj.Faces
    if not names:
        if old:
            obj.Faces = None
        return
    if not (old and old[0] is base and [s for s in old[1] if s] == names):
        obj.Faces = (base, names)


class ShellFollower(_Follower):
    """Shell in another body: its own faces taken away (none: the body becomes hollow), the
    lead's thicknesses, direction and shell type."""

    KIND = "ShellFollower"

    def extra_properties(self, obj):
        if "Faces" not in obj.PropertiesList:
            obj.addProperty("App::PropertyLinkSub", "Faces", "Follower", "The faces taken away")

    # (its own faces and the lead's numbers: where another part stood is nothing to it, and nothing to ask about)
    execute = _Follower.execute.__wrapped__

    def build(self, obj, lead, base_shape):
        from . import shelling

        _base, _names, options, _formulas = shelling.read(lead)
        return shelling.build(base_shape, _face_names(obj, shelling.NO_LONGER), options)


class DraftFollower(_Follower):
    """Draft in another body: its own faces, the lead's plane, pull direction, parting tool,
    sides and angles (read in this body's coordinates)."""

    KIND = "DraftFollower"

    def extra_properties(self, obj):
        if "Faces" not in obj.PropertiesList:
            obj.addProperty("App::PropertyLinkSub", "Faces", "Follower", "The faces drafted")

    def build(self, obj, lead, base_shape):
        from . import drafting

        spec = drafting.spec_of(lead, obj)
        return drafting.draft_shape(base_shape, _face_names(obj, drafting.NO_LONGER), spec)


class ScaleFollower(_Follower):
    """Scale in another body: the lead's point and factors (the point in this body's
    coordinates)."""

    KIND = "ScaleFollower"

    def extra_properties(self, obj):
        # Where a point of the lead's body is in this body's coordinates, as the two stood when
        # the step was made (scale.sync_bodies). Read live, a component moved later was scaled
        # about another point at the next recompute, and jumped.
        if "Frame" not in obj.PropertiesList:
            obj.addProperty("App::PropertyMatrix", "Frame", "Follower", "From the lead's body")
            obj.addProperty("App::PropertyBool", "FrameSet", "Follower", "Frame is worked out")

    def build(self, obj, lead, base_shape):
        from . import scale

        if not obj.FrameSet:  # (made before the frame was kept)
            point, factors = scale.spec_of(lead, obj)
        else:
            point, factors = scale.spec_of(lead)
            point = obj.Frame.multVec(point)
        return scale.scaled(base_shape, point, factors)


class ScaleCopyFollower(ScaleFollower):
    """Scale of a component that holds a linked copy ("Screw:2") and its original: the copy
    already shows the original's scaled solid (instances.InstanceCopy), about the original's
    point; this step takes it to where the scale about the step's own point puts it."""

    KIND = "ScaleCopyFollower"

    def extra_properties(self, obj):
        super().extra_properties(obj)
        if "Carried" not in obj.PropertiesList:
            obj.addProperty(
                "App::PropertyMatrix", "Carried", "Follower", "The original's point on this copy"
            )

    def build(self, obj, lead, base_shape):
        from . import scale

        point, factors = scale.spec_of(lead)
        if max(factors) - min(factors) > 1e-12:
            raise FollowerError(tr("a component with linked copies in it scales Uniform only"))
        shift = (obj.Frame.multVec(point) - obj.Carried.multVec(point)) * (1.0 - factors[0])
        move = App.Matrix()
        move.move(shift)
        out = bodies.baked(base_shape)
        out.transformShape(move, True)
        return out


class MirrorFollower(_Follower):
    """Mirror (Operation Join) of several bodies, in another body: the body joined with its
    own mirror image in the lead's plane (read in this body's coordinates), as the lead
    (FreeCAD's Mirrored, Whole shape) does in the first body."""

    KIND = "MirrorFollower"

    def build(self, obj, lead, base_shape):
        from . import pattern

        link = getattr(lead, "MirrorPlane", None)
        if not link or link[0] is None:
            raise FollowerError(tr("the mirror plane is missing"))
        ref = (link[0], (list(link[1]) or [""])[0])
        if (pattern.load_meta(lead).get("frames") or {}).get("plane"):
            # a plane of another component: where it stood when it was picked, as the lead
            point, normal = pattern.option_plane(pattern.read(lead)[1], pattern.owner_body(lead))
            source = lead
        else:
            point, normal = pattern.plane_of(ref)
            source = ref[0]
        point = point_between(point, source, obj)
        normal = vector_between(normal, source, obj)
        return base_shape.fuse(base_shape.mirror(point, normal))


class PatternFollower(_Follower):
    """Pattern of a multi-body extrude in another body: the extrusion copies cut from this
    body too (Fusion repeats the change in every body the extrude changed)."""

    KIND = "PatternFollower"

    def build(self, obj, lead, base_shape):
        from . import pattern_adjust

        return pattern_adjust.follower_result(obj, lead, base_shape)
