# SPDX-License-Identifier: LGPL-2.1-or-later
"""Is a shape still the one it was? For everything that is worked out from a part and kept: study results,
toolpaths, copies in other designs, drawings of a configuration.

Volume, area, box, middle and the number of faces are the same for a plate whose two holes were moved apart, or
whose bolt circle was turned: a study went on showing its old safety factor and a toolpath went on drilling the old
places (2026-12-24). How far the material lies from its middle tells the first, not the second (four holes at 0 or
at 45 degrees weigh the same about every axis).

So: where the corners are. marks() adds up, over every corner point, waves that run across the design in directions
that no symmetry of a part has. A corner that moves by a thousandth of a mm changes a sum, and no corner has to be
told from another one: their order does not matter. (A round hole has corners too: the ends of its seam.)

Waves of three lengths, about 27, 4 and 0.7 mm: over a ring of many corners (24 holes, a gear's teeth) a wave longer
than the way from one to the next adds up to the same however the ring is turned.
"""

import math

# (radians per mm along x, y, z: no simple ratio among them)
WAYS = ((0.0731, 0.1129, 0.1907), (0.2113, -0.0877, 0.0613), (-0.0541, 0.1787, 0.1019))
# (how much shorter the waves are, and the digits kept: each length sees a corner move by about 0.001 mm, and what is
# left of rounding, 1e-9 mm, is far below that)
LENGTHS = ((1.0, 4), (6.93, 3), (41.7, 2))


def raw_marks(shape):
    """[[sums of the first length], [of the second], [of the third]]"""
    import numpy as np  # (here: this module is there from FreeCAD's start on, numpy only once it is needed)

    points = np.array([(p.x, p.y, p.z) for p in (corner.Point for corner in shape.Vertexes)], dtype=float).reshape(-1, 3)
    out = []
    for shorter, _digits in LENGTHS:
        turns = points @ (np.array(WAYS).T * shorter)
        out.append([float(v) for v in np.concatenate([np.sin(turns).sum(axis=0), np.cos(turns).sum(axis=0)])])
    return out


def steady(value, digits=4):
    """`value` rounded so that rounding noise cannot change it where numbers really are (a half or a tenth of the
    last digit lies in the middle of a step, not on its edge); no "-0.0"."""
    grid = 10.0**digits
    return math.floor(value * grid + 0.7887) / grid + 0.0


def marks(shape):
    """The sums of a shape's corners, rounded: other ones, another shape. A shape that cannot be read: ["?"]."""
    try:
        return [steady(v, digits) for sums, (_s, digits) in zip(raw_marks(shape), LENGTHS) for v in sums]
    except Exception:
        return ["?"]


def alike(one, other):
    """Do the corners of two shapes lie in the same places? (Compare volume, area and box beside it.)"""
    try:
        pairs = zip(raw_marks(one), raw_marks(other), LENGTHS)
        return all(abs(a - b) <= 10.0**-digits for these, those, (_s, digits) in pairs for a, b in zip(these, those))
    except Exception:
        return False


# -- a kept value that older versions wrote without the marks --------------------------------------
# "<what it always was>.<the marks' digest>": read by older versions as another value (made again), and here a
# value without the second part is compared by its first.
def joined(old, more):
    return "%s.%s" % (old, more)


def without(kept):
    """The part that versions before 0.1.0-beta.6.0 wrote too."""
    return kept.split(".", 1)[0] if isinstance(kept, str) else kept


def same(kept, now):
    """Is `kept` (of a file) what is worked out `now`? One without marks is compared without them."""
    if kept == now:
        return True
    return isinstance(kept, str) and isinstance(now, str) and "." not in kept and kept != "" and kept == without(now)


def catch_up(kept, now):
    """The value to keep from now on for one of an older version that is right at this moment (when a design is
    opened), None: leave it. (Else it went on being right after the next change that only the marks tell.)"""
    return now if kept != now and same(kept, now) else None


# -- when a design is opened -----------------------------------------------------------------------
KEPT_IN = (("Fission180SimResult", "simulation"), ("Fission180SimMesh", "simulation"), ("Fission180CamResult", "manufacture"))


def opened(doc):
    """Results and toolpaths of an older version, right as the design is opened: kept as today's from now on. No step
    to undo, and the design does not count as changed."""
    from . import warn

    has = {prop for obj in doc.Objects for prop in obj.PropertiesList if prop.startswith("Fission180")}
    owners = {name for prop, name in KEPT_IN if prop in has}
    if not owners:
        return
    try:
        import FreeCAD as App

        gdoc, was = None, True
        if App.GuiUp:
            import FreeCADGui as Gui

            gdoc = Gui.getDocument(doc.Name)
            was = gdoc.Modified
        for name in sorted(owners):
            module = __import__("fission180." + name, fromlist=[name])
            module.catch_up(doc)
        if gdoc is not None and not was and gdoc.Modified:
            gdoc.Modified = False
    except Exception as exc:
        warn("results of an older version: %s" % exc)


def install():
    """After every design that is opened (once)."""
    from . import doc_opened

    doc_opened.on_opened(opened)
