# SPDX-License-Identifier: LGPL-2.1-or-later
"""Small designs for the Electronics Cooling tests: a case of walls with a board and a chip."""

import FreeCAD as App
import Part

from Fission180Tests.headless.sim_benchmarks import make_body

V = App.Vector


def switch_on():
    """The study's card and its AI tools on in this program, whichever way they stand for people. Call it before the AI
    tools are first loaded."""
    import os

    from fission180 import cooling_core, simulation_core

    os.environ["FISSION180_TRY_COOLING"] = "1"
    simulation_core.STUDY_TYPES = tuple(
        (key, title, on or key == cooling_core.KIND) for key, title, on in simulation_core.STUDY_TYPES
    )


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


def by_ai(call):
    """A vented case with a board, a chip and a fan opening, drawn and set up as an Electronics Cooling
    study with the AI tools alone. call(tool, args) -> the answer's text."""
    call("new_design", {"name": "ByAI"})
    call("primitive", {"kind": "box", "x": 0, "y": 0, "length": 100, "width": 60, "height": 38, "name": "Case"})
    call("shell", {"faces": {"normal": [0, 0, 1], "count": 1}, "thickness": 2})
    call("create_sketch", {"plane": "YZ", "geometry": [{"circle": [30, 20, 12]}], "name": "Fan hole"})
    call("extrude", {"profile": "Fan hole", "operation": "cut", "distance": 5})
    call("create_sketch", {"plane": "YZ", "offset": 95, "name": "Slots",
                           "geometry": [{"rect": [10, 12 + 8 * k, 50, 16 + 8 * k]} for k in range(3)]})
    call("extrude", {"profile": "Slots", "operation": "cut", "distance": 10})
    for name, x, y, z, length, width, height in (
        ("Lid", 0, 0, 38, 100, 60, 2), ("Board", 10, 8, 10, 80, 44, 1.6), ("Chip", 42, 22, 11.6, 16, 16, 2)
    ):
        call("primitive", {"kind": "box", "x": x, "y": y, "offset": z, "length": length, "width": width,
                           "height": height, "operation": "new_body", "name": name})
    for name, stuff in (("Case", "abs"), ("Lid", "abs"), ("Board", "fibreglass"), ("Chip", "aluminium_6061")):
        call("physical_material", {"body": name, "material": stuff})
    call("create_study", {"type": "electronics_cooling", "label": "Is it cool enough"})
    call("add_load", {"kind": "part_heat", "on": [{"body": "Chip"}], "options": {"power": 2, "limited": True, "limit": 85}})
    call("add_load", {"kind": "circuit_board", "on": [{"body": "Board"}], "options": {"layers": 2}})
    call("add_load", {"kind": "fan", "on": [{"face": {"type": "cylinder", "radius": 12, "count": 1}, "of": "Case"}],
                      "options": {"flow": 3}})
