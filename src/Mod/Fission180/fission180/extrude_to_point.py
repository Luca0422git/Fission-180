# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extrude > To Object on a point (Fusion: "To Object supports only Face, Body and Vertex"): a
corner of a part, a sketch point or the end of a 3D curve. The extrusion ends level with the
point, square to its profile, and follows it when it moves later.

FreeCAD's Pad and Pocket end on faces only, so a hidden helper in the body, just before the
extrude, is a flat face through the point, parallel to the profile, made again at every
recompute; the extrude ends on that face.
"""

import FreeCAD as App

from . import stood, warn
from .i18n import tr

ROLE_NAME = "ExtrudeRef"  # (extrude.py's role of what an extrude ends on)
REACH = 10.0  # mm: the helper's face reaches this many times past the profile (it is endless)


class PointLevel:
    """Proxy of the helper. Saved documents store "fission180.extrude_to_point.PointLevel": keep
    the name and the property names stable."""

    def __init__(self, obj):
        obj.Proxy = self
        for kind, name, doc in (
            ("App::PropertyLinkSubListGlobal", "Point", "The point the extrusion ends level with"),  # no-tr
            ("App::PropertyLinkSubListGlobal", "Profiles", "The profiles that are extruded"),  # no-tr
        ):
            obj.addProperty(kind, name, "Extrude To Point", doc)

    @stood.lays  # (it keeps where the point's part stood by itself: sketch_places)
    def execute(self, obj):
        import Part

        from . import curves, extrude, sketch_places

        if any(sub.startswith("?") for _o, subs in obj.Point for sub in subs):
            curves.refind(obj, ("Point",))
        profiles = [(o, sub) for o, subs in obj.Profiles for sub in (subs or [""])]
        point = None
        if obj.Point:
            linked, subs = obj.Point[0]
            point = where(linked, subs[0]) if subs else None
            moved = sketch_places.correction(obj, linked, subs[0]) if point is not None else None
            if moved is not None:
                point = moved.multVec(point)  # (its part was moved since it was picked)
        if point is None or not profiles:
            raise extrude.ExtrudeError(
                tr("The point the extrusion ends on is gone. Edit the extrude and pick one.")
            )
        normal = extrude.profile_normal(profiles)
        first = extrude.profile_point(profiles)
        middle = first + normal * (point - first).dot(normal)
        side = 10.0
        for shape in extrude.global_faces(profiles):
            side = max(side, shape.BoundBox.DiagonalLength + (shape.CenterOfMass - first).Length)
        side *= 2 * REACH
        x = normal.cross(App.Vector(1, 0, 0))
        if x.Length < 1e-3:
            x = normal.cross(App.Vector(0, 1, 0))
        x.normalize()
        y = normal.cross(x)
        face = Part.makePlane(side, side, middle - (x + y) * (side / 2), normal, x)
        body = extrude.owner_body(obj)
        if body is not None:
            # (built into the face: FreeCAD drops the place of a shape that is set while it computes)
            face.transformShape(stood.place_of(body).inverse().toMatrix(), True)
        obj.Shape = face
        curves.remember(obj, ("Point",))

    def dumps(self):
        return None

    def loads(self, state):
        return None


def is_point(ref):
    """A To Object pick that is a corner or a point."""
    return bool(ref and ref[0] is not None and (ref[1] or "").startswith("Vertex"))


def where(obj, sub):
    """The point `sub` of `obj` in design coordinates, or None."""
    try:
        from . import hole_common

        return App.Vector(hole_common.global_shape(obj, sub.lstrip("?")).Point)
    except Exception:
        return None


def is_level(obj):
    return isinstance(getattr(obj, "Proxy", None), PointLevel)


def frames_now(obj):
    """The point is taken from where its part stands now (stood.use_now)."""
    from . import sketch_places

    if is_level(obj):
        for linked, subs in obj.Point:
            for sub in subs:
                sketch_places.picked(obj, linked, sub)


def level(body, feature, ref, profiles, existing=None):
    """The helper for an extrude `feature` that ends on point `ref` (made, or `existing`)."""
    from . import extrude, sketch_places

    obj, sub = ref
    if obj is feature or feature in obj.OutListRecursive:
        raise extrude.ExtrudeError(tr("That point is made from this extrude itself. Pick another."))
    if where(obj, sub) is None:
        raise extrude.ExtrudeError(tr("That point is gone. Pick another one."))
    helper = existing
    if helper is None:
        helper = body.Document.addObject(extrude.START_TYPE, "ExtrudePoint")
        PointLevel(helper)
        body.insertObject(helper, feature, False)
        extrude._mark(helper, ROLE_NAME)
        if App.GuiUp:
            try:
                helper.ViewObject.Visibility = False
                if "ShowInTree" in helper.ViewObject.PropertiesList:
                    helper.ViewObject.ShowInTree = False
            except Exception as exc:
                warn("extrude: %s" % exc)
    helper.Label = "%s target" % feature.Label
    same = [(o, list(subs)) for o, subs in helper.Point] == [(obj, [sub])]
    helper.Point = [(obj, [sub])]
    links, order = {}, []
    for o, s in profiles:
        if o.Name not in links:
            links[o.Name] = (o, [])
            order.append(o.Name)
        if s:
            links[o.Name][1].append(s)
    if not same:  # (OK in the dialog of an extrude whose point's part was moved since leaves it as it is)
        sketch_places.picked(helper, obj, sub)
    helper.Profiles = [(links[n][0], links[n][1] or [""]) for n in order]
    helper.recompute()
    if "Invalid" in helper.State:
        raise extrude.ExtrudeError(tr("The extrusion cannot end on that point."))
    return helper
