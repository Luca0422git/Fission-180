# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reading one thing off many faces, edges or corners, quickly.

`face.Surface` on a face fresh from `shape.Faces` costs 0.1 ms, and nine tenths of that is not the surface: FreeCAD first
looks whether "Surface" is the name of a sub-shape (`shape.Face3` works that way), and for that it copies the shape with
its element names. Asked through the type the same answer comes without that:

    surface = shape_read.of("Surface", "Face")     # surface(face) is face.Surface
    partner = shape_read.of("isPartner")           # partner(a, b) is a.isPartner(b)

For loops over all faces of a part; a single question may go on being asked the plain way. No GUI code."""


_FOUND = {}


def of(name, kind="Shape"):
    """The function that reads `name` (a property or a method) of a `kind` of shape: "Face", "Edge", "Vertex", "Solid",
    or "Shape" for what every shape has."""
    found = _FOUND.get((kind, name))
    if found is None:
        try:
            import Part
        except ImportError:  # (the unit tests' stand-ins, without FreeCAD)
            return lambda shape, *args: _plain(getattr(shape, name), args)
        cls = getattr(Part, kind)
        for one in cls.__mro__:
            if name in one.__dict__:
                break
        else:
            raise AttributeError("A %s has no %s." % (kind, name))  # no-tr
        held = one.__dict__[name]
        found = _FOUND[(kind, name)] = held if callable(held) else held.__get__
    return found


def _plain(found, args):
    return found(*args) if callable(found) else found
