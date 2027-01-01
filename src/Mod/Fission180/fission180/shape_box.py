# SPDX-License-Identifier: LGPL-2.1-or-later
"""The box round a part, the same however the part is drawn.

FreeCAD's `shape.BoundBox` is the box of the triangles a shape is drawn with, and only of a shape never drawn yet
that of its geometry. A ring 18 mm across is 18.0 x 18.0 mm, 17.95 x 17.98 once it is on the screen, 18.0 x 17.99
with a finer display detail; a free-form part not drawn yet has the box of its control points, up to half as large
again. So what was compared by it changed though nobody changed the part: study results and toolpaths went out of
date with another display detail, a linked part counted as changed. And a free-form part that had not been drawn
yet (hidden, or no window) got a coarser mesh than the same part in view (2026-12-24, headless/shape_box_check.py).

    plain(shape)   to compare: quick, of the geometry alone (for free-form faces that of their control points)
    exact(shape)   for a size: the true one
    roomy(shape)   to ask first whether a place can be on it at all: at no cost, and never too small
"""

import math

ROUND = ("Plane", "Cylinder", "Cone", "Sphere", "Toroid")  # surfaces whose box OpenCASCADE knows


def plain(shape, obj=None):
    """The box of the geometry alone. A copy, kept for the same shape. (obj: see LOOKS)"""
    import FreeCAD as App

    from .ai import geometry_facts

    facts = geometry_facts.shape_facts(shape)
    if "plain_box" not in facts:
        facts["plain_box"] = shape.copy(True, False).BoundBox  # (geometry copied, triangles not)
    return App.BoundBox(facts["plain_box"])


def exact(shape):
    """The true box. A copy: callers may change it. Kept for the same shape. Only free-form faces make the plain one
    too large, and the true one takes a while on a part with many faces (600 holes: 0.9 s, the plain one 0.05 s)."""
    import FreeCAD as App

    from .ai import geometry_facts

    facts = geometry_facts.shape_facts(shape)
    if "round" not in facts:
        facts["round"] = all(type(face.Surface).__name__ in ROUND for face in shape.Faces)
    return App.BoundBox(plain(shape) if facts["round"] else geometry_facts.tight_box(shape))


def roomy(shape):
    """A box that all of `shape` lies in, as quick as BoundBox: that one with a tenth of its size round it. (The triangles
    of a round part lie up to 3 % of its radius inside it: the guard of cuts took a wall that was right for one outside the
    part, only in the window and only when the part had been drawn. Random parts, 2026-12-31.)"""
    import FreeCAD as App

    from . import shape_read

    box = App.BoundBox(shape_read.of("BoundBox")(shape))
    if box.isValid():
        box.enlarge(0.1 * box.DiagonalLength + 1e-2)
    return box


def exact_of(shapes):
    """The true box round several shapes (None without one)."""
    whole = None
    for shape in shapes:
        box = exact(shape)
        if whole is None:
            whole = box
        else:
            whole.add(box)
    return whole


# -- values that versions before 0.1.0-beta.6.0.2 kept ---------------------------------------------
# They were worked out from the box as the part was drawn at that moment: as good as the plain one if it is the box
# of one of these. A value worked out from the plain box ends with NOW, so that it is never looked at this way (they
# are hexadecimal numbers: a letter that none of those has).
NOW = "p"


def _as_it_is(shape, obj=None):
    return shape.BoundBox


def _drawn(shape, deviation, degrees):
    """The box of `shape` as the 3D view draws it with this detail (ViewProviderPartExt, Part::Tools::getDeflection)."""
    import MeshPart

    one = shape.copy(True, False)
    box = one.BoundBox
    away = (box.XLength + box.YLength + box.ZLength) / 300.0 * deviation
    MeshPart.meshFromShape(
        Shape=one, LinearDeflection=max(away, 1e-7), AngularDeflection=math.radians(degrees), Relative=False
    )
    return one.BoundBox


def _as_shown(shape, obj=None):
    """With the detail its body has on the screen now (a body that is hidden has not been drawn yet)."""
    from . import display_detail

    view = getattr(obj, "ViewObject", None)
    try:
        return _drawn(shape, float(view.Deviation), float(view.AngularDeflection))
    except (AttributeError, TypeError):
        return _drawn(shape, *display_detail.adaptive())


def _as_seen(shape, obj=None):
    """The bodies on the screen as they are drawn, the hidden ones not drawn yet."""
    from . import bodies

    seen = obj is not None and bodies.is_shown(obj) and not bodies.hidden_by_component(obj)
    return _as_shown(shape, obj) if seen else plain(shape)


def _as_by_default(shape, obj=None):
    """With FreeCAD's own detail (bodies made from a form were drawn so until 0.1.0-beta.6.0.1)."""
    from . import display_detail

    return _drawn(shape, *display_detail.adaptive())


LOOKS = (_as_it_is, plain, _as_shown, _as_seen, _as_by_default)

_KEPT = {}  # {(whose, kept, now): was it right}


def was_right(whose, kept, now, older):
    """Is `kept`, of an older version, what older(look) gives for one of LOOKS? Asked once for each `now` (today's
    value: another one after every change), since drawing a part takes time."""
    if not isinstance(kept, str) or not kept or kept.endswith(NOW):
        return False
    key = (whose, kept, now)
    if key not in _KEPT:
        while len(_KEPT) >= 500:
            _KEPT.pop(next(iter(_KEPT)))
        _KEPT[key] = any(older(look) for look in LOOKS)
    return _KEPT[key]
