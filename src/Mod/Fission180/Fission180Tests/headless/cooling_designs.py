# SPDX-License-Identifier: LGPL-2.1-or-later
"""Small designs for the Electronics Cooling tests: a case of walls with a board and a chip."""

import FreeCAD as App
import Part

from Fission180Tests.headless.sim_benchmarks import make_body

V = App.Vector


def set_material(body, key):
    from fission180 import material

    material.assign(body, key)


def boxed(doc, vents=False, fan=False, size=(120.0, 80.0, 40.0), wall=2.0, turn=None, lid=True):
    """{"case", "lid", "board", "chip"}: a case standing on Z = 0, its board on four posts' height,
    a chip on the board. vents: three slots in each end (X); fan: a round hole of 30 in the X- end."""
    x, y, z = size
    outer = Part.makeBox(x, y, z - wall)
    inner = Part.makeBox(x - 2 * wall, y - 2 * wall, z, V(wall, wall, wall))
    case = outer.cut(inner)
    if vents:
        for end in ((x - wall - 1,) if fan else (-1, x - wall - 1)):
            for k in range(3):
                case = case.cut(Part.makeBox(wall + 2, 40.0, 4.0, V(end, y / 2 - 20, 12.0 + 8 * k)))
    if fan:
        case = case.cut(Part.makeCylinder(12.0, wall + 2, V(-1, y / 2, z / 2), V(1, 0, 0)))
    shapes = {
        "case": case,
        "lid": Part.makeBox(x, y, wall, V(0, 0, z - wall)),
        "board": Part.makeBox(80.0, 50.0, 1.6, V(x / 2 - 40, y / 2 - 25, 10.0)),
        "chip": Part.makeBox(15.0, 15.0, 2.0, V(x / 2 - 7.5, y / 2 - 7.5, 11.6)),
    }
    if not lid:
        del shapes["lid"]
    out = {}
    for name, shape in shapes.items():
        if turn is not None:
            shape = shape.copy()
            shape.transformShape(turn.toMatrix(), True)
        out[name] = make_body(doc, shape.removeSplitter(), name.title())
    set_material(out["case"], "abs")
    if lid:
        set_material(out["lid"], "abs")
    set_material(out["board"], "fibreglass")
    set_material(out["chip"], "aluminium_6061")
    doc.recompute()
    return out


def face_of(body, pred):
    """"FaceN" of the one face for which pred(face) holds."""
    found = ["Face%d" % n for n, f in enumerate(body.Shape.Faces, 1) if pred(f)]
    assert len(found) == 1, (body.Label, found)
    return found[0]


def round_hole(body):
    return face_of(body, lambda f: "Cylinder" in type(f.Surface).__name__)
