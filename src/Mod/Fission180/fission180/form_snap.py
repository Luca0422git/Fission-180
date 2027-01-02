# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: Object Snap (numpy only): points of the form are set onto the other bodies in sight.

Snap Direction World Space: each to the nearest place on them. View Space: straight along the view, onto
what the person sees in front; a point with nothing behind or before it stays. Offset: that far out of
the body. The targets are form_modify.BodyTarget, as for Pull; edit_form is form_edit_ui's.
Face, Insert Edge, Subdivide and Insert Point have the box too (ROWS, settle): the points they add
go to the nearest place on those bodies, so a form can be drawn over a scan.
Spec: docs/fission180/parity/form-window.md."""

import numpy as np

from . import form_cage as fc
from . import form_modify_shape as shape
from . import form_tools as ft
from .i18n import tr

WORLD, VIEW = WAYS = (tr("World Space"), tr("View Space"))
ROWS = [
    ft.check("object_snap", tr("Object Snap"), tip=tr("The new points go onto the nearest body in sight")),
    ft.number("snap_offset", tr("Offset"), 0.0, tip=tr("How far out of the body they stay: a little keeps the form in sight"),
              shown=lambda v: v["object_snap"]),
]  # fmt: skip


def targets_in_sight(context):
    """The bodies the person sees beside the form, to snap to."""
    from . import form_modify

    return form_modify.targets_in_sight(context)


def settle(before, after, values, context):
    """form_tools.Tool.settle: the points a tool added (their numbers follow the old ones) snapped."""
    new = range(len(before.points), len(after.points))
    if not values["object_snap"] or not len(new):
        return after
    return snap(after, list(new), targets_in_sight(context), context.kind, values["snap_offset"])[0]


def along(triangles, place, way):
    """Where the line through `place` along `way` (from the eye into the picture) first meets the
    triangles, and the direction out of them there; None when it does not."""
    corners, normals = triangles.corners, triangles.normals
    a, u, v = corners[:, 0], corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
    p = np.cross(way, v)
    det = (u * p).sum(axis=1)
    good = abs(det) > 1e-12 * np.linalg.norm(u, axis=1) * np.linalg.norm(v, axis=1)
    if not good.any():
        return None
    inverse = np.divide(1.0, det, out=np.zeros_like(det), where=good)
    s = place - a
    one = (s * p).sum(axis=1) * inverse
    q = np.cross(s, u)
    two = (q @ way) * inverse
    hit = good & (one >= -1e-9) & (two >= -1e-9) & (one + two <= 1 + 1e-9)
    if not hit.any():
        return None
    far = np.where(hit, (v * q).sum(axis=1) * inverse, np.inf)
    first = int(np.argmin(far))
    return place + far[first] * way, normals[first]


def goals(places, targets, offset=0.0, way=None):
    """[a place on the targets, or None] for each of the places. way: the view's, for View Space."""
    places, out = np.asarray(places, dtype=float).reshape(-1, 3), []
    if way is None:
        found = [target.closest(places) for target in targets]
        for i, place in enumerate(places):
            spot, normal = min(((np.asarray(s[i]), np.asarray(n[i])) for s, n in found),
                               key=lambda one: float(((one[0] - place) ** 2).sum()))  # fmt: skip
            out.append(spot + offset * normal)
        return out
    way = np.asarray(way, dtype=float) / np.linalg.norm(way)
    for place in places:
        hits = [along(getattr(target, "triangles", target), place, way) for target in targets]
        hits = [one for one in hits if one is not None]
        if not hits:
            out.append(None)
            continue
        spot, normal = min(hits, key=lambda one: float((one[0] - place) @ way))
        out.append(spot + offset * (normal if normal @ way < 0 else -normal))
    return out


def snap(cage, points, targets, kind="surface", offset=0.0, way=None):
    """(the cage with these points on the targets, how many went). kind: "surface": the surface is there
    at the points, "control": the points of the cage themselves. The other sides of a symmetry follow."""
    if not targets:
        raise fc.FormError(tr("There is no other body in sight to snap to."))
    points = [p for p in points if p not in cage.frozen]
    now = shape._kind(cage, kind)[points]
    going = {p: spot for p, spot in zip(points, goals(now, targets, offset, way)) if spot is not None}
    if not going:
        return cage, 0
    from .form_edit import _sides

    made = shape._move(cage, going, kind)
    places = made.points
    for side, leader in _sides(cage, list(going)):
        places = side.places(places, leader)
    out = cage.copy(places)
    if out.symmetry:
        from . import form_symmetry

        out = form_symmetry.settled(cage, out)
    return out, len(going)
