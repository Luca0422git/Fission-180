# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which way up a sketch on a face lies (no Qt): on a wall its Y points up, on a level face its X
is the design's X. FreeCAD turns it as the face's surface was made: on a part drawn on the Front
or Right plane it lay sideways or on its head (sketch_ui._set_upright); a Hole on such a part
showed X = -45 for a hole at +45, and a typed 45 sent it to the other end (hole._attach)."""

import math

import FreeCAD as App


def turn(rotation):
    """The angle in degrees about its normal that brings a sketch lying with `rotation` upright."""
    x, y, normal = (rotation.multVec(App.Vector(*v)) for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))
    if abs(normal.z) > 1.0 - 1e-6:
        wanted = App.Vector(1, 0, 0)
    else:
        up = App.Vector(0, 0, 1) - normal * normal.z
        wanted = up.cross(normal)
    angle = math.degrees(math.atan2(wanted.dot(y), wanted.dot(x)))
    return 0.0 if abs(angle) < 1e-6 else angle


def offset(rotation):
    """The AttachmentOffset for it."""
    return App.Placement(App.Vector(), App.Rotation(App.Vector(0, 0, 1), turn(rotation)))


def turned_in_plane(sketch, lay):
    """Does the sketch lie in the plane it had with `lay`, but turned or slid in it?"""
    now, normal = sketch.Placement, lay.Rotation.multVec(App.Vector(0, 0, 1))
    return (
        not now.isSame(lay, 1e-7)
        and now.Rotation.multVec(App.Vector(0, 0, 1)).dot(normal) > 1.0 - 1e-9
        and abs((now.Base - lay.Base).dot(normal)) < 1e-6  # (else the face moved: the sketch goes with it)
        and not any("AttachmentOffset" in path for path, _text in sketch.ExpressionEngine)
    )


def lay_back(sketch, lay):
    """As it lay before, on the same face."""
    face = sketch.Placement.multiply(sketch.AttachmentOffset.inverse())
    sketch.AttachmentOffset = face.inverse().multiply(lay)


def only_turned(placement):
    """True for an offset that moves nothing and turns about the normal at most."""
    normal = placement.Rotation.multVec(App.Vector(0, 0, 1))
    return placement.Base.Length < 1e-9 and abs(normal.z - 1.0) < 1e-9
