# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch's projected (purple) curves follow when the step they come from is replaced.

Many Fission 180 edits replace a step by another one, or delete it and keep what was built on
it: Delete (later steps re-linked to the step before), Delete Face / Move Face (the base
feature), a Pattern whose kind changes, a Shell that becomes a Draft, a Revolve that turns
from Join to Cut, a Sweep or Loft rebuilt in its own body. Each moves the later steps'
links to the new step, on the same faces and edges found again by place.

A sketch's projected curves cannot be moved that way: in FreeCAD 1.1.4 its
ExternalGeometry is read-only ("Object attribute 'ExternalGeometry' is read-only"), so the
old `setattr` failed in silence. The sketch's attachment moved, its projected curves stayed
linked to the old step, and when that step went FreeCAD kept them as frozen "missing
reference" copies: the constraints on them held, but to a dead copy, and the curves no
longer followed the part. Fusion finds projected geometry again on what remains; so does
relink() here: each link of the old step is projected again from the new one (addExternal,
same Defining / intersection), the constraints on the old curves move to the new ones in
the same order, the old curves are deleted, and Auto project's record of its curves
(sketch_auto_project.PROPERTY) follows.
"""

import collections

from . import log, warn
from .i18n import tr


def is_sketch(obj):
    try:
        return obj is not None and obj.TypeId.startswith("Sketcher::SketchObject")
    except Exception:
        return False


def _sub_of(ref, owner_name):
    """The sub-element part of an external curve's reference ("Pad.Edge4", or the mapped
    ";#24:1;:H325,E") when it comes from `owner_name`, else None."""
    if not ref or not owner_name:
        return None
    prefix = owner_name + "."
    if ref.startswith(prefix):
        return ref[len(prefix) :] or None
    at = ref.find("." + prefix)
    if at >= 0:
        return ref[at + len(prefix) + 1 :] or None
    return None


def plain_sub(obj, sub):
    """ "FaceN" / "EdgeN" for a sub-element name FreeCAD keeps in its mapped form
    (";Face6;:M(...)", what a projection made with the topological naming records)."""
    if sub and (sub.startswith(";") or ":" in sub):
        try:
            name = obj.Shape.getElementName(sub, 0)
            if name and not name.startswith(";"):
                return name
        except Exception:
            pass
    return (sub or "").split(".")[-1]


def _types(sketch):
    """{(object name, sub): ExternalTypes value} (1: an intersection curve)."""
    out = {}
    try:
        types = list(getattr(sketch, "ExternalTypes", []) or [])
        k = 0
        for obj, subs in sketch.ExternalGeometry or []:
            for sub in [subs] if isinstance(subs, str) else list(subs):
                if k < len(types):
                    out[(obj.Name, sub)] = types[k]
                k += 1
    except Exception:
        pass
    return out


def _links(sketch, old):
    """The plain sub-element names of `old` that `sketch` projects, in order."""
    out = []
    try:
        for obj, subs in sketch.ExternalGeometry or []:
            if obj is old:
                for sub in [subs] if isinstance(subs, str) else list(subs):
                    if sub and sub not in out:
                        out.append(sub)
    except Exception:
        pass
    return out


def _point_curves(sketch, old, missing, geos, taken):
    """{sub: index in ExternalGeo} for links of `old` projected as one point (a vertex, an
    edge seen end-on). FreeCAD 1.1.4 hands a point to Python without its sketch data
    (Part's GeomPoint::getPyObject), so its reference cannot be read: the point is found
    where the element projects onto the sketch plane."""
    import Part

    found = {}
    try:
        inverse = sketch.Placement.inverse()
    except Exception:
        return found
    loose = [
        index
        for index, geo in enumerate(geos)
        if index >= 2 and index not in taken and isinstance(geo, Part.Point)
    ]
    for sub in missing:
        try:
            element = old.Shape.getElement(sub)
            points = [inverse.multVec(v.Point) for v in element.Vertexes]
        except Exception:
            continue
        if not points or any(
            abs(p.x - points[0].x) > 1e-6 or abs(p.y - points[0].y) > 1e-6 for p in points
        ):
            continue  # not one point in the sketch
        for index in loose:
            geo = geos[index]
            if abs(geo.X - points[0].x) < 1e-6 and abs(geo.Y - points[0].y) < 1e-6:
                found[sub] = index
                loose.remove(index)
                break
    return found


def relink(sketch, old, new, rename, drop_lost=False):
    """Project the curves `sketch` takes from `old` again from `new`.

    rename(name): the sub-element of `new` that is `old`'s "EdgeN" / "FaceN" / "VertexN"
    (found by place), or None / "" when it is not there. A curve whose element is not found
    stays as it is (FreeCAD then keeps a frozen copy, as before), or, with `drop_lost`, is
    taken out of the sketch with its constraints. The constraints on each re-found curve
    move to its new copy. Returns True when something changed. Never raises."""
    try:
        import Sketcher

        if not is_sketch(sketch) or old is None or new is None or old is new:
            return False
        geos = list(sketch.ExternalGeo)
    except Exception:
        return False
    try:
        if new.Shape.isNull():
            new.recompute()
        if new.Shape.isNull():
            return False
    except Exception:
        return False
    types = _types(sketch)
    groups = {}  # sub of `old` -> [(geo id, persistent id or None, defining)]
    order = []
    for index, geo in enumerate(geos):
        if index < 2:
            continue  # the sketch's own axes
        try:
            facade = Sketcher.ExternalGeometryFacade(geo)
            sub = _sub_of(facade.Ref, old.Name)
        except Exception:
            continue
        if not sub:
            continue
        if sub not in groups:
            groups[sub] = []
            order.append(sub)
        groups[sub].append((-(index + 1), facade.Id, bool(facade.testFlag("Defining"))))
    covered = {plain_sub(old, sub) for sub in order}
    missing = [sub for sub in _links(sketch, old) if sub not in covered]
    if missing:
        taken = {-(item[0]) - 1 for items in groups.values() for item in items}
        for sub, index in _point_curves(sketch, old, missing, geos, taken).items():
            groups[sub] = [(-(index + 1), None, False)]
            order.append(sub)
    if not groups:
        return False
    remap, ids, done, lost = {}, {}, [], []
    try:
        for sub in order:
            items = groups[sub]
            plain = plain_sub(old, sub)
            try:
                mapped = rename(plain)
            except Exception:
                mapped = None
            if mapped:
                try:
                    new.Shape.getElement(mapped)
                except Exception:
                    mapped = None
            if not mapped:
                lost.append(sub)
                continue
            intersection = types.get((old.Name, plain), 0) == 1
            before = len(sketch.ExternalGeo)
            sketch.addExternal(new.Name, mapped, items[0][2], intersection)
            sketch.recompute()  # (the new curves exist after it, at the end)
            made = list(sketch.ExternalGeo)[before:]
            if not made:
                continue  # nothing projected: the old curves stay
            done.append(sub)
            for k, (geo_id, persistent, _defining) in enumerate(items):
                if k < len(made):
                    remap[geo_id] = -(before + k + 1)
                    if persistent is not None:
                        ids[persistent] = Sketcher.ExternalGeometryFacade(made[k]).Id
        if remap:
            moved = []
            for constraint in sketch.Constraints:
                for attr in ("First", "Second", "Third"):
                    value = getattr(constraint, attr)
                    if value in remap:
                        setattr(constraint, attr, remap[value])
                moved.append(constraint)
            sketch.Constraints = moved
        # FreeCAD deletes every curve of a link with one of them: once per old link, from
        # the link whose first curve comes last (a delete renumbers only the curves after)
        gone = done + (lost if drop_lost else [])
        firsts = sorted(max(geo_id for geo_id, _p, _d in groups[sub]) for sub in gone)
        for geo_id in firsts:
            sketch.delExternal(geo_id)
        _follow_auto_ids(sketch, ids)
        if lost and not drop_lost:
            log(
                "sketch: %d projected edge(s) of %s not found on %s; kept as they are"
                % (len(lost), sketch.Label, new.Label)
            )
        return bool(done) or (drop_lost and bool(lost))
    except Exception as exc:
        warn("could not re-link the projected edges of %s: %s" % (sketch.Label, exc))
        return False


def _follow_auto_ids(sketch, ids):
    from . import sketch_auto_project as auto

    if not ids or auto.PROPERTY not in sketch.PropertiesList:
        return
    try:
        kept = [ids.get(i, i) for i in getattr(sketch, auto.PROPERTY)]
        setattr(sketch, auto.PROPERTY, kept)
    except Exception as exc:
        log("sketch: Auto project ids not kept: %s" % exc)


# -- Project from another body or component (wave 7, the book parity report) -----------------
def needs_reference(sketch, obj):
    """True when `obj` (a step, a body) cannot be an external reference of `sketch` as it
    is: FreeCAD's sketch links only inside its own body (SketchObject::isExternalAllowed:
    "This object belongs to another body / another part"), and its Project tool shows a
    no-entry pointer and does nothing."""
    from . import components

    try:
        mine = components.body_of(sketch)
        theirs = components.body_of(obj)
        if mine is None:
            return components.container_of(sketch) is not components.container_of(obj)
        return theirs is not mine
    except Exception:
        return False


def project_across(sketch, obj, sub, defining=True, intersection=False):
    """Project the face, edge or corner `sub` of `obj`, which belongs to another body or
    component, onto `sketch`: Fusion's Project (P) takes any component's geometry; FreeCAD's
    takes only the sketch's own body's (Hot End, Pizza Cutter, Tesla Turbine: "project the
    previous part's face" did nothing, with no message).

    A hidden reference to the element is made inside the sketch's body, before the sketch
    (components.reference_binder: a copy that follows the other part when it changes and
    keeps the place the two components had when it was made, as a Fusion projection does),
    and the sketch projects that. A face gives all its edges, as FreeCAD's own Project
    does. `defining` False: reference curves that make no profile (Include 3D Geometry).
    `intersection`: where the element cuts the sketch plane instead (Intersect).

    Returns the number of curves it added (0: it was projected already). Raises ValueError
    with a sentence for the person when it cannot be done. No undo step of its own."""
    from . import components

    if not is_sketch(sketch):
        raise ValueError(tr("Open a sketch first."))
    body = components.body_of(sketch)
    if body is None:
        raise ValueError(tr("This sketch is in no body, so it cannot reference another component."))
    kind = "".join(c for c in (sub or "") if c.isalpha())
    if kind not in ("Face", "Edge", "Vertex"):
        raise ValueError(tr("Project takes faces, edges and corners."))
    if built_on(obj, sketch):
        # (the reference would be made, then FreeCAD refuses it with "Reference is not
        # allowed as external geometry of this sketch": the same cycle, in other words)
        raise NotYet(made_after(obj))
    try:
        obj.Shape.getElement(sub)
    except Exception:
        raise ValueError(tr("{body} has no {element} any more.", body=obj.Label, element=sub))
    name = kind + "1"
    binder = components.find_reference(body, obj, [sub])
    if binder is not None and _projects(sketch, binder, name):
        return 0  # projected already: nothing is touched (no empty undo step)
    binder = components.reference_binder(body, obj, [sub], before=sketch)
    try:
        binder.recompute()
    except Exception:
        sketch.Document.recompute()
    try:
        if binder.Shape.isNull():
            raise ValueError("empty")
        binder.Shape.getElement(name)
    except Exception:
        raise ValueError(tr("{element} of {body} could not be referenced.", element=sub, body=obj.Label))
    if _projects(sketch, binder, name):
        return 0
    before = len(sketch.ExternalGeo)
    try:
        sketch.addExternal(binder.Name, name, bool(defining), bool(intersection))
    except Exception as exc:
        raise ValueError(tr("{element} of {body} cannot be projected here: {error}", element=sub, body=obj.Label, error=str(exc)))
    added = len(sketch.ExternalGeo) - before
    log(
        "sketch %s: %d curve(s) projected from %s.%s through %s"
        % (sketch.Label, added, obj.Label, sub, binder.Label)
    )
    return added


def _projects(sketch, obj, name):
    for linked, subs in sketch.ExternalGeometry or []:
        if linked is obj and name in ([subs] if isinstance(subs, str) else list(subs)):
            return True
    return False


def source_of_reference(obj):
    """(object, [subs]) a hidden reference (components.reference_binder) stands for, else
    (obj, None): what a projected curve really comes from, for labels and messages."""
    from . import components

    if components.is_reference(obj):
        source, subs = components.reference_source(obj)
        if source is not None:
            return source, subs
    return obj, None


# -- the design at a sketch's place in the timeline (2026-12-17) ------------------------------
Stand = collections.namedtuple("Stand", "index name body")  # one step of Place.items


class Place:
    """Where a sketch stands in the timeline, read once: `index` {step name: place},
    `at` the sketch's own place (None: not in the timeline), `users` the names of what uses
    the sketch (an extrude of it, anything built on that), `used_up()` bodies.consumers."""

    def __init__(self, sketch):
        from . import timeline_ops

        self.sketch = sketch
        self.users = {o.Name for o in sketch.InListRecursive}
        try:
            order = timeline_ops.placed(sketch.Document)  # (no step's state is read: 0.2 s of it)
            self.items = [Stand(i, name, body) for i, (name, body) in enumerate(order)]
        except Exception:
            self.items = []
        self._used_up = None
        self.index = {item.name: item.index for item in self.items}
        self.at = self.index.get(sketch.Name)

    def used_up(self):
        """bodies.consumers of the design, read once (it looks at every object)."""
        if self._used_up is None:
            from . import bodies

            self._used_up = bodies.consumers(self.sketch.Document)
        return self._used_up

    def where(self, obj):
        """The timeline place of step `obj` (a multi-body extrude's hidden step in another
        body: its extrude's), or None."""
        name = getattr(obj, "Name", "")
        if name in self.index:
            return self.index[name]
        lead = getattr(obj, "Source", None)
        if getattr(obj, "Fission180Role", "") in ("ExtrudeFollower", "ModifyFollower"):
            return self.index.get(getattr(lead, "Name", ""))
        return None

    def after(self, obj):
        """True when `obj` comes after the sketch in the timeline, or uses it."""
        if getattr(obj, "Name", "") in self.users:
            return True
        where = self.where(obj)
        return self.at is not None and where is not None and where > self.at


def design_step(sketch, body=None, place=None):
    """(body, step): a body (the sketch's own when `body` is None) and the step whose solid
    it shows while the sketch is open: the design as it is at the sketch's place in the
    timeline (timeline_core.shown_while_sketching; Fusion rolls the whole timeline back to a
    sketch edited from it). step None: nothing solid there yet. body None: not in a body, or
    its Tip is no solid step (FreeCAD's own "Set tip" on a sketch): left as it is drawn.
    No Qt (the AI tools use it)."""
    from . import timeline_core

    if body is None:
        body = sketch.getParentGeoFeatureGroup()
    if body is None or body.TypeId != "PartDesign::Body":
        return None, None
    step = body.Tip
    # (asked for the property itself: a list of all of a step's properties, for every step of every body, took longer
    # than the rest of this)
    if step is not None and not hasattr(step, "BaseFeature"):
        return None, None
    place = place or Place(sketch)
    seen = set()
    while step is not None and step.Name not in seen and hasattr(step, "BaseFeature"):
        if step.getParentGeoFeatureGroup() is not body:
            break  # a copied body starts from a step outside it
        seen.add(step.Name)
        here = (step.Name, place.where(step), step.Name in place.users)
        if timeline_core.shown_while_sketching([here], place.at):  # (from the Tip back: the first is the newest)
            return body, step
        step = step.BaseFeature
    return body, None


def later(sketch, obj, place=None):
    """True when `obj` (a step, a construction point or axis, a component) is made after
    the sketch's place in the timeline or uses the sketch: it does not exist yet where the
    sketch is (Fusion rolls the timeline back to a sketch edited from it)."""
    try:
        return built_on(obj, sketch) or (place or Place(sketch)).after(obj)
    except Exception:
        return False


def freed(sketch, body, place=None):
    """True when `body` is hidden only because a step after the sketch's place uses it up
    (a later Combine took it as a tool): at the sketch it is still there."""
    try:
        place = place or Place(sketch)
        user = place.used_up().get(body.Name)
        return user is not None and place.after(user)
    except Exception:
        return False


def _drawn(obj):
    try:
        view = obj.ViewObject
        return bool(view is not None and view.Visibility)
    except Exception:
        return False


def _solids(body):
    try:
        return [o for o in body.Group if o.isDerivedFrom("PartDesign::Feature")]
    except Exception:
        return []


def rolled_away(sketch, skip=None, place=None):
    """What changes on the screen while `sketch` is open, Fusion's timeline rolled back to
    it: (show, hide), the objects to show and to hide (only those shown now are hidden).
    Every body but `skip` (the sketch's own: sketch_ui.show_design_at does it) shows the step
    it had at the sketch's place, nothing when it had none yet; a body a later step uses up
    shows again. Components, sketches, construction geometry and other steps made after the
    sketch are hidden; the sketch, its own curve objects and what holds it stay.
    sketch_ui.show_design_at puts these through the sketch's TempoVis, so Finish Sketch puts
    every one back as it was. `place`: Place(sketch) when the caller has it. No Qt."""
    from . import sketch_companions, timeline_ops

    place = place or Place(sketch)
    doc = sketch.Document
    keep = {sketch.Name} | {o.Name for o in sketch_companions.companions(sketch)}
    try:
        from . import components

        keep |= {o.Name for o in components.ancestors(sketch)}
    except Exception:
        pass
    show, hide, noted = [], [], set()

    def hidden(obj):
        if obj is not None and obj.Name not in noted and obj.Name not in keep and _drawn(obj):
            noted.add(obj.Name)
            hide.append(obj)

    for body in timeline_ops.bodies(doc):
        if body is skip:
            continue
        on = _body_shown(body)
        if not on and not freed(sketch, body, place):
            continue  # hidden by the person (or its component): left alone
        _body, step = design_step(sketch, body, place)
        if _body is None:
            continue
        if not on and step is not None:
            if not _drawn(body):
                show.append(body)
        for obj in _solids(body):
            if obj is step:
                if not _drawn(obj):
                    show.append(obj)
            else:
                hidden(obj)
    if place.at is None:
        return show, hide
    early = {item.body for item in place.items if item.body and item.index <= place.at}
    for item in place.items:
        if item.index <= place.at or item.name in keep:
            continue
        obj = doc.getObject(item.name)
        if obj is None:
            continue
        try:
            if item.body is not None and obj.isDerivedFrom("PartDesign::Feature"):
                continue  # a body's solid steps: above (the sketch's own body: show_design_at)
            if timeline_ops.is_component(obj):
                if not _holds(doc, obj, early):
                    hidden(obj)  # (one made from a body that was there before stays)
                continue
            hidden(obj)
            for part in _rolling_parts(doc, obj):
                hidden(part)
        except Exception:
            continue
    return show, hide


def _holds(doc, component, names):
    """True when a body named in `names` lies in `component`."""
    from . import components

    for name in names:
        body = doc.getObject(name)
        holder = components.container_of(body) if body is not None else None
        if holder is not None and components.is_inside(holder, component):
            return True
    return False


def _rolling_parts(doc, obj):
    """What a step outside the bodies brings with it: a pattern's copies (components and
    bodies), a mesh step's pieces."""
    from . import timeline_ops

    found = []
    try:
        if timeline_ops.is_mesh_step(obj):
            found += timeline_ops._mesh_pieces(obj)
        elif getattr(obj, timeline_ops.ROLLS, False):
            found += timeline_ops._pattern_parts(doc, obj) + timeline_ops._pattern_bodies(obj)
    except Exception:
        pass
    return found


def _body_shown(body):
    """Its eye is on, and so is the eye of each component around a body that has a solid (bodies.solid_hidden: the solid
    is asked for last, which counts all its faces)."""
    try:
        import FreeCAD as App

        from . import bodies

        if not bodies.is_shown(body):
            return False
        return not (App.GuiUp and bodies.hidden_by_component(body) and bodies.has_solid(body))
    except Exception:
        return True


def built_on(obj, sketch):
    """True when `obj` uses `sketch` (it comes after the sketch in the timeline: an extrude
    of it, or anything built on that): it does not exist yet at the sketch's place."""
    target = obj
    if getattr(obj, "TypeId", "") == "PartDesign::Body":
        target = getattr(obj, "Tip", None)
        if target is None or target is sketch:
            return False
    try:
        return target is sketch or sketch in target.OutListRecursive
    except Exception:
        return False


def same_element(shape, element, kind):
    """Name of the element of `shape` that is geometrically `element` (same place, same size),
    or ''."""
    from . import delete

    try:
        return delete._same_element(shape, element, kind)
    except Exception:
        return ""


class NotYet(ValueError):
    """The element is made after the sketch in the timeline (a sentence for the person)."""


def made_after(obj):
    """The sentence for `obj` that uses the sketch (built_on): it is not there yet."""
    return (
        tr("{feature} is made after this sketch in the timeline (it uses the sketch), so it does not "
        "exist yet where the sketch is.", feature=getattr(obj, "Label", "?"))
    )


def _later_steps(body, step):
    """Names of the body's solid steps after `step` (from its Tip back to `step`); every
    solid step when `step` is None."""
    later, seen = set(), set()
    current = getattr(body, "Tip", None)
    while current is not None and current is not step and current.Name not in seen:
        if "BaseFeature" not in current.PropertiesList:
            break
        seen.add(current.Name)
        later.add(current.Name)
        current = current.BaseFeature
    return later


def at_sketch(sketch, obj, sub):
    """(object, sub-element) of element `sub` of `obj` as it is at the sketch's place in the
    timeline. Fusion rolls the timeline back to a sketch edited from it, so only what was
    made before the sketch exists and can be projected or included. A step of any body made
    after that place (one that uses the sketch, or comes later in the timeline), or a body
    itself: the same element of the step that body shows at the sketch (design_step), when
    it is there unchanged. Anything else made after the sketch (a component, a step outside
    the bodies, a step built on the sketch): refused. Raises NotYet with a sentence for the
    person."""
    place = Place(sketch)
    label = getattr(obj, "Label", "?")
    is_body = getattr(obj, "TypeId", "") == "PartDesign::Body"
    body = obj if is_body else None
    if body is None:
        try:
            parent = obj.getParentGeoFeatureGroup()
        except Exception:
            parent = None
        if parent is not None and parent.TypeId == "PartDesign::Body":
            body = parent
    solid_step = "BaseFeature" in getattr(obj, "PropertiesList", [])
    if body is None or not (is_body or solid_step):
        # a step outside the bodies (or no solid step): there or not
        if built_on(obj, sketch):
            raise NotYet(made_after(obj))
        if place.after(obj):
            raise NotYet(
                tr("{feature} is made after this sketch in the timeline, so it does not exist yet where "
                "the sketch is.", feature=label)
            )
        return obj, sub
    _body, step = design_step(sketch, body, place)
    source = (obj.Tip if obj.Tip is not None else obj) if is_body else obj
    later = _later_steps(body, step)
    if source.Name not in later and not built_on(source, sketch):
        return source, sub
    if step is None:
        raise NotYet(tr("Nothing of {body} exists yet where this sketch is in the timeline.", body=label))
    kind = "".join(c for c in (sub or "") if c.isalpha())
    try:
        element = source.Shape.getElement(sub)
    except Exception:
        element = None
    name = same_element(step.Shape, element, kind) if element is not None else ""
    if not name:
        raise NotYet(
            tr("{element} of {body} is made or changed after this sketch in the timeline, so it does not "
            "exist yet where the sketch is.", element=sub, body=label)
        )
    log(
        "sketch %s: %s.%s taken from %s (the part where the sketch is in the timeline)"
        % (sketch.Label, label, sub, step.Label)
    )
    return step, name


# -- one projected curve taken out, or its link broken (2026-12-17) ---------------------------
def take_curves(sketch, indexes, keep_as_own=False):
    """Take projected (purple) curves out of `sketch`, the other curves of the same reference
    staying projected (Fusion deletes one projected curve; FreeCAD's own delete removes the
    whole reference: every edge of a projected face; sketch_auto_project.delete_projected
    splits a face's link into one link per edge first). indexes: their places in the
    projected list ("ExternalEdgeN" is N - 1).

    keep_as_own: Fusion's Break Link: each taken curve stays as the sketch's own curve where
    it is (a construction curve when it made no profile: Include 3D Geometry's reference
    curves), with the constraints on it, and no longer follows the part.

    Returns (how many projected curves went, [geometry numbers of the curves made]). No undo
    step of its own."""
    import Sketcher

    from . import sketch_auto_project as auto

    def ids_now():
        return [Sketcher.ExternalGeometryFacade(g).Id for g in list(sketch.ExternalGeo)[2:]]

    now = ids_now()
    ids = {now[j] for j in indexes if 0 <= j < len(now)}
    if not ids:
        return 0, []
    made = []
    if keep_as_own:
        # each taken curve its own link first (a face's link split), so that it alone goes
        refs = {}
        for _index, ident, ref in auto._rows(sketch):
            refs.setdefault(ref, set()).add(ident)
        for ref, members in refs.items():
            taken = members & ids
            if not taken or taken == members:
                continue
            twins = auto.split_link(sketch, ref)
            if twins is None:
                ids |= members  # (it cannot be split: all its curves are broken)
            else:
                ids = (ids - taken) | {twins[i] for i in taken if i in twins}
        now = ids_now()
        geos = list(sketch.ExternalGeo)
        remap = {}
        for j, ident in enumerate(now):
            if ident not in ids:
                continue
            geo = geos[j + 2]
            construction = not Sketcher.ExternalGeometryFacade(geo).testFlag("Defining")
            number = sketch.addGeometry(geo.copy(), construction)
            # (the copy keeps the projected curve's own construction flag: set it)
            if bool(sketch.getConstruction(number)) != construction:
                sketch.setConstruction(number, construction)
            remap[-(j + 3)] = number
            made.append(number)
        moved = []
        for constraint in sketch.Constraints:
            for attr in ("First", "Second", "Third"):
                value = getattr(constraint, attr)
                if value in remap:
                    setattr(constraint, attr, remap[value])
            moved.append(constraint)
        sketch.Constraints = moved
    gone = auto.delete_projected(sketch, ids)
    sketch.solve()
    log(
        "sketch %s: %d projected curve(s) %s, the others of their references kept"
        % (sketch.Label, gone, "made the sketch's own" if keep_as_own else "taken out")
    )
    return gone, made


def external_index(name):
    """The place in the projected list of "ExternalEdgeN" (N - 1), or None."""
    if not name.startswith("ExternalEdge"):
        return None
    try:
        return int(name[len("ExternalEdge") :]) - 1
    except ValueError:
        return None
