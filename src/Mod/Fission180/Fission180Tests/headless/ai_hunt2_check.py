# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI bug hunt's second round (what the first left found but not fixed), each case the call
that showed it, through the tool layer the way an AI app's calls arrive
(fission180/ai/headless.py). In real FreeCAD without a window; run by
Fission180Tests/unit/test_ai_hunt2_freecad.py. Prints "ai hunt2 check BAD <what>" for every
failed check and "ai hunt2 check done <n>" at the end.

1. components_from_bodies on a body that is already a component of its own wrapped it in a
   second component, the first one left with no body (get_design: "bodies": []); a nested
   component did not say where it is.
2. drive_joint past a joint's limit stopped at the limit without saying why (the Drive Joints
   dialog neither: its box just showed the limit).
3. A symmetric tolerance given with a minus was written as ± its size, with no word.
4. An operation chosen by itself (a box that cut the plate) was not named in the answer; a Cut
   given for a box inside the plate, while another body was the current one, cut nothing (the
   Box dialog cuts the body the box goes into: step rules 3).
5. Project / Include 3D Geometry / Intersect of what uses the sketch repeated FreeCAD's "is not
   allowed as external geometry of this sketch" once per edge; Intersect refused every face
   of another body; an Intersect whose plane misses the part said "projected already?"; a
   selector that picked nothing because the sketch sees its body as it is at its place in the
   timeline did not say so.
6. The same drawing dimension added twice was added without a word.
"""

import os
import re

import FreeCAD as App

_count = [0]
_warnings = []


def _print(ok, what):
    _count[0] += 1
    print("ai hunt2 check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    import fission180

    keep = fission180._remember

    def remember(kind, msg):
        if kind == "WARNING":
            _warnings.append(msg)
        return keep(kind, msg)

    fission180._remember = remember
    try:
        for case in (
            case_component_twice,
            case_drive_past_limit,
            case_symmetric_minus,
            case_operation_named,
            case_project_reasons,
            case_dimension_twice,
        ):
            try:
                case()
            except Exception as exc:
                import traceback

                traceback.print_exc()
                _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
            for name in list(App.listDocuments()):
                App.closeDocument(name)
    finally:
        fission180._remember = keep
    print("ai hunt2 check done %d" % _count[0], flush=True)


_HOST = []


def call(tool, args=None):
    from fission180.ai import headless

    if not _HOST:
        _HOST.append(headless.HeadlessHost())
    del _warnings[:]
    answer = headless.call(tool, args or {}, _HOST[0])
    return answer["text"], bool(answer["is_error"]), list(_warnings)


def _done(text, error, what):
    _print(not error, "%s is done: %s" % (what, text[:160]))


def _id(text):
    found = re.search(r"Its id is '([^']+)'", text)
    return found.group(1) if found else "?"


def _design():
    import json

    text, _e, _w = call("get_design")
    return json.loads(text)


def case_component_twice():
    call("new_design", {"name": "Gears"})
    _done(*call("gear", {"module": 2, "teeth": 20, "thickness": 10, "hole": 8})[:2], "a pinion")
    _done(*call("gear", {"module": 2, "teeth": 40, "thickness": 10, "hole": 12, "x": 60})[:2], "a wheel")
    _done(*call("components_from_bodies", {"bodies": ["Gear2"], "label": "Wheel"})[:2], "the wheel as a component")
    text, error, warnings = call("components_from_bodies", {"bodies": ["Gear2"], "label": "Wheel again"})
    _print(
        error and "already the only body of the component Wheel" in text and "rename" in text,
        "a body that is a component of its own is not wrapped again: %s" % text,
    )
    _print(not warnings, "... and no warning is logged: %s" % warnings)
    comps = _design().get("components", [])
    _print(
        [c["label"] for c in comps] == ["Wheel"] and all(c["bodies"] for c in comps),
        "... no component with no body is left: %s" % comps,
    )
    # a component with two bodies: one of them into a component of its own, inside it (as
    # Fusion's Create Components from Bodies does); get_design says where it is
    _done(*call("new_component", {"label": "Frame"})[:2], "a component Frame")
    for x, operation in ((100, "join"), (130, "new_body")):
        text, error, _w = call("create_sketch", {"plane": "XY", "geometry": [{"rect": [x, 0, x + 20, 20]}]})
        sketch = _id(text)
        _done(*call("extrude", {"profile": sketch, "distance": 5, "operation": operation})[:2], "a plate in Frame")
    design = _design()
    frame = [c for c in design.get("components", []) if c["label"] == "Frame"]
    bodies = frame[0]["bodies"] if frame else []
    _print(len(bodies) >= 1, "Frame holds the plates' bodies: %s" % frame)
    if not bodies:
        return
    text, error, _w = call("components_from_bodies", {"bodies": [bodies[0]], "label": "Plate"})
    _print(not error, "a body beside others in a component becomes one: %s" % text[:200])
    comps = {c["label"]: c for c in _design().get("components", [])}
    plate, frame_row = comps.get("Plate"), comps.get("Frame")
    _print(
        plate is not None and frame_row is not None and plate.get("in") == frame_row["id"],
        "... get_design says the new component is inside Frame: %s" % comps,
    )
    _print("in" not in comps.get("Wheel", {"in": 1}), "... a component at the root says nothing more")


def case_drive_past_limit():
    from fission180 import joints

    call("new_design", {"name": "Hinge"})
    call("new_component", {"label": "Base"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [-40, -40, 100, 40]}]})
    call("extrude", {"profile": "Sketch1", "distance": 10})
    call("ground", {"component": "Base"})
    call("new_component", {"label": "Arm"})
    call("create_sketch", {"plane": "XY", "offset": 10, "geometry": [{"slot": [0, 0, 60, 0, 10]}, {"circle": [0, 0, 3]}]})
    call("extrude", {"profile": "Sketch2", "distance": 5})
    edge = {"type": "circle", "radius": 3, "at": {"axis": "z", "value": "max"}, "count": 1}
    text, error, _w = call(
        "as_built_joint",
        {"type": "revolute", "components": ["Arm", "Base"], "position": {"component": "Arm", "edge": edge, "snap": "circle"}},
    )
    _done(text, error, "a revolute joint")
    doc = App.ActiveDocument
    joint = [o for o in doc.Objects if joints.is_joint(o)][0]
    joints.set_limits(joint, angle={"min": -90, "max": 45, "rest": None})
    doc.recompute()
    text, error, _w = call("drive_joint", {"joint": joint.Name, "angle": 120})
    _print(
        not error and "at angle 45 degrees" in text
        and "120 degrees is past the joint's Maximum limit (45 degrees)" in text,
        "a drive past the limit stops there and says why: %s" % text[:300],
    )
    text, error, _w = call("drive_joint", {"joint": joint.Name, "angle": -200})
    _print(
        not error and "Minimum limit (-90 degrees)" in text,
        "... below the minimum too: %s" % text[:300],
    )
    text, error, _w = call("drive_joint", {"joint": joint.Name, "angle": 30})
    _print(not error and "past" not in text, "a drive inside the limits says nothing more: %s" % text[:200])
    joints.set_limits(joint, angle={"min": None, "max": None, "rest": None})
    text, error, _w = call("drive_joint", {"joint": joint.Name, "angle": 720})
    _print(
        not error and "at angle 720 degrees" in text and "past" not in text,
        "with no limits whole turns are kept, as in Drive Joints (a linked gear follows): %s" % text[:200],
    )
    _print(
        joints.past_limits(joint, 120) == "",
        "Drive Joints' note and the answer come from the same function (no limits: no note)",
    )


def case_symmetric_minus():
    call("new_design", {"name": "Plate"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [-40, -20, 40, 20]}]})
    call("extrude", {"profile": "Sketch1", "distance": 10})
    call("create_drawing", {"base_view": "Top"})
    text, error, _w = call(
        "add_drawing_dimension",
        {"view": "BaseView", "picks": [{"kind": "line", "near": [-40, 0]}, {"kind": "line", "near": [40, 0]}]},
    )
    _done(text, error, "the plate's length")
    dim = re.search(r"'(Dimension\d*)'", text)
    dim = dim.group(1) if dim else "Dimension"
    text, error, _w = call("edit_drawing_dimension", {"dimensions": [dim], "tolerance": "symmetric", "upper": -0.1})
    _print(
        error and "same size both ways" in text and "0.1 gives ±0.1" in text,
        "a symmetric tolerance with a minus is refused with the fix: %s" % text,
    )
    text, error, _w = call("edit_drawing_dimension", {"dimensions": [dim], "tolerance": "symmetric", "upper": 0.1})
    _print(not error and "±0.1" in text, "... given as 0.1 it is written ±0.1: %s" % text)


def case_operation_named():
    call("new_design", {"name": "Plate"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [-40, -20, 40, 20]}]})
    call("extrude", {"profile": "Sketch1", "distance": 10})
    text, error, _w = call("primitive", {"kind": "box", "plane": "XY", "x": -5, "y": -5, "length": 10, "width": 10, "height": 5})
    _print(
        not error and "Operation chosen by itself: Cut from Body1" in text,
        "a box inside the plate says it cut the plate: %s" % text[-220:],
    )
    text, error, _w = call(
        "primitive", {"kind": "box", "plane": "XY", "x": 30, "y": -5, "length": 20, "width": 10, "height": -5}
    )
    _print(
        not error and "Operation chosen by itself: Join to Body1" in text,
        "a box touching the plate from below says it joined: %s" % text[-220:],
    )
    text, error, _w = call("primitive", {"kind": "box", "plane": "XY", "x": 200, "y": 0, "length": 10, "width": 10, "height": 5})
    _print(
        not error and "Operation chosen by itself: New Body" in text,
        "a box far away says it is a new body: %s" % text[-220:],
    )
    text, error, _w = call(
        "primitive",
        {"kind": "box", "plane": "XY", "x": -30, "y": -5, "length": 4, "width": 4, "height": 4, "operation": "cut"},
    )
    _print(not error and "chosen by itself" not in text, "an operation that was given is not repeated: %s" % text[-160:])
    # (the far box became the current body: a Cut given still cuts the plate it is inside,
    # as the Box dialog does for an operation the person picked; it cut nothing before)
    _print(
        "Body1: 32436 mm3" in text and "no solid changed" not in text,
        "... and a Cut given cuts the plate the box is in, not the current body: %s" % text[:200],
    )
    call("new_design", {"name": "Shaft"})
    call("create_sketch", {"plane": "XZ", "geometry": [{"polyline": [[0, 0], [10, 0], [10, 60], [0, 60]]}]})
    call("revolve", {"profile": "Sketch1", "axis": "Z"})
    call("create_sketch", {"plane": "XZ", "geometry": [{"rect": [7, 20, 10, 25]}]})
    text, error, _w = call("revolve", {"profile": "Sketch2", "axis": "Z"})
    _print(
        not error and "Operation chosen by itself: Cut from Body1" in text,
        "a revolved groove in the shaft says it cut: %s" % text[-220:],
    )


def case_project_reasons():
    call("new_design", {"name": "Two"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [-10, -10, 10, 10]}]})
    call("extrude", {"profile": "Sketch1", "distance": 5})
    call("create_sketch", {"plane": "XY", "offset": 5, "geometry": [{"rect": [-5, -5, 5, 5]}]})
    _done(*call("extrude", {"profile": "Sketch2", "distance": 5, "operation": "new_body"})[:2], "a block on the plate")
    for kind in ("project", "include_3d"):
        text, error, warnings = call(
            "sketch_project", {"sketch": "Sketch2", "kind": kind, "of": "Extrude2", "edges": {"type": "line"}}
        )
        reason = "Extrude2 is made after this sketch in the timeline (it uses the sketch)"
        _print(
            error and text.count(reason) == 1 and "not allowed as external geometry" not in text
            and re.search(r"Edge\d+, Edge\d+, Edge\d+ and \d+ more: ", text) is not None,
            "%s of the block made from the sketch: one plain reason for all its edges: %s" % (kind, text),
        )
        _print(not warnings, "... no warning logged: %s" % warnings)
    # Intersect takes another body's faces (through a reference, as Project does)
    call("create_sketch", {"plane": "XZ", "geometry": [{"circle": [40, 40, 3]}]})
    text, error, _w = call("sketch_project", {"sketch": "Sketch3", "kind": "intersect", "of": "Extrude1", "body": True})
    _print(
        not error and re.search(r"Intersect: \d+ curves? into Sketch3", text) is not None,
        "intersect of the other body's faces works: %s" % text[:200],
    )
    call("create_sketch", {"plane": "XY", "offset": 40, "geometry": [{"circle": [40, 40, 3]}]})
    text, error, _w = call("sketch_project", {"sketch": "Sketch4", "kind": "intersect", "of": "Extrude1", "body": True})
    _print(
        error and "does not cut what was picked" in text and "projected already" not in text,
        "an intersect whose plane misses the part says so: %s" % text,
    )
    # the sketch sees its own body as it is at its place in the timeline
    call("new_design", {"name": "Shaft"})
    call("create_sketch", {"plane": "XZ", "geometry": [{"polyline": [[0, 0], [10, 0], [10, 40], [7.5, 40], [7.5, 60], [0, 60]]}]})
    call("revolve", {"profile": "Sketch1", "axis": "Z"})
    call("create_sketch", {"plane": "YZ", "offset": 10, "geometry": [{"rect": [-2.5, 10, 2.5, 30]}]})
    call("extrude", {"profile": "Sketch2", "distance": 3.5, "operation": "cut", "flip": True})
    _done(*call("chamfer", {"edges": {"type": "circle", "radius": 7.5}, "distance": 0.5})[:2], "a chamfer after the keyway")
    text, error, _w = call(
        "sketch_project", {"sketch": "Sketch2", "kind": "include_3d", "edges": {"type": "circle", "radius": 7}}
    )
    _print(
        error and "as it is where Sketch2 stands in the timeline" in text,
        "a later chamfer's edge the sketch cannot see: it says why: %s" % text,
    )


def case_dimension_twice():
    call("new_design", {"name": "Plate"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [-40, -20, 40, 20]}, {"circle": [-20, 0, 5]}]})
    call("extrude", {"profile": "Sketch1", "distance": 10})
    call("create_drawing", {"base_view": "Top"})
    picks = [{"kind": "line", "near": [-40, 0]}, {"kind": "line", "near": [40, 0]}]
    text, error, _w = call("add_drawing_dimension", {"view": "BaseView", "picks": picks})
    _print(not error and "already" not in text, "a first dimension: %s" % text[:200])
    first = re.search(r"'(Dimension\d*)'", text)
    first = first.group(1) if first else "?"
    text, error, _w = call("add_drawing_dimension", {"view": "BaseView", "picks": picks})
    _print(
        not error and ("%s measures the same on this view already" % first) in text and "modify_drawing" in text,
        "the same dimension again: the answer says it is there twice now: %s" % text,
    )
    text, error, _w = call("add_drawing_dimension", {"view": "BaseView", "picks": list(reversed(picks))})
    _print(not error and "already" in text, "... picked the other way round too: %s" % text[-200:])
    circle = [{"kind": "circle", "near": [-20, 0]}]
    text, error, _w = call("add_drawing_dimension", {"view": "BaseView", "picks": circle})
    _print(not error and "already" not in text, "a diameter is a new dimension: %s" % text[:160])
    text, error, _w = call("add_drawing_dimension", {"view": "BaseView", "picks": circle})
    _print(not error and "already" in text, "... the same diameter again is noted: %s" % text[-200:])
