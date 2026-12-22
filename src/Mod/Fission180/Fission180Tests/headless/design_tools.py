# SPDX-License-Identifier: LGPL-2.1-or-later
"""The headless calls of the DESIGN workspace's tools of wave 8 (builder ai-design; runner.py
runs SESSION after its own, so every tool of the catalogue is called): an assembly (an arm
turning on a base, a slider tied to it by a motion link, a cap locked to the arm by a rigid
group, a stop in a contact set, captured and reverted positions, a joint origin, a pin
duplicated into a second hole, a motion study), the INSERT tools (canvas, decal, SVG, derive
from a saved master), a user coordinate system, a base feature, Compute All, component
colours, and the analyses on parts whose numbers are known by hand (a box without draft, a
plate with a 4 mm hole, filleted edges, a 3 mm round, a blind hole).

    freecadcmd -c "from Fission180Tests.headless import design_tools; design_tools.main()"

runs these calls alone (the report goes to FISSION180_HEADLESS_OUT like the runner's)."""

import json
import math
import os
import struct
import zlib


def _json(answer):
    text = answer["text"]
    start = text.find("{")
    return json.loads(text[start:]) if start >= 0 else None


def _near(got, expected, tol=1e-3):
    return got is not None and abs(got - expected) <= tol


# -- fixtures written before the session ----------------------------------------------------------
def png_bytes(width, height):
    """A small RGB picture (a red frame on white), as a PNG file's bytes."""
    rows = b""
    for y in range(height):
        row = b"\x00"
        for x in range(width):
            edge = x in (0, width - 1) or y in (0, height - 1)
            row += b"\xd0\x20\x20" if edge else b"\xff\xff\xff"
        rows += row

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="30mm" height="20mm" viewBox="0 0 30 20">'
    '<rect x="0" y="0" width="30" height="20" fill="none" stroke="black" stroke-width="0.1"/>'
    '<circle cx="15" cy="10" r="5" fill="none" stroke="black" stroke-width="0.1"/></svg>'
)


def prepare(folder):
    """The pictures and the SVG the calls insert."""
    with open(os.path.join(folder, "label.png"), "wb") as handle:
        handle.write(png_bytes(40, 20))
    with open(os.path.join(folder, "logo.svg"), "w", encoding="utf-8") as handle:
        handle.write(SVG)


# -- checks ---------------------------------------------------------------------------------------
def _part(run, label):
    import FreeCAD as App

    found = [o for o in App.ActiveDocument.Objects if o.Label == label and o.TypeId == "App::Part"]
    return found[0] if found else None


def _joint_value(name, angle=None, slide=None, tol=0.05):
    def check(answer, run):
        from fission180 import joints

        joint = run.obj(name)
        a, s = joints.value(joint)
        if angle is not None and abs(a - angle) > tol:
            return "%s angle %.6g, expected %.6g" % (name, a, angle)
        if slide is not None and abs(s - slide) > tol:
            return "%s slide %.6g, expected %.6g" % (name, s, slide)
        return None

    return check


def _remember_place(label):
    def check(answer, run):
        part = _part(run, label)
        if part is None:
            return "no component %s" % label
        run.ids["place:" + label] = tuple(part.Placement.Base)
        return None

    return check


def _moved_by(label, dx=None, angle=None, tol=0.02):
    def check(answer, run):
        part = _part(run, label)
        base = run.ids.get("place:" + label)
        if part is None or base is None:
            return "no component %s or no place remembered" % label
        if dx is not None:
            got = abs(part.Placement.Base.x - base[0])
            if abs(got - dx) > tol:
                return "%s moved %.6g mm along X, expected %.6g" % (label, got, dx)
        if angle is not None:
            got = math.degrees(part.Placement.Rotation.Angle)
            if abs(got - angle) > tol * 10:
                return "%s turned %.6g degrees, expected %.6g" % (label, got, angle)
        return None

    return check


def _between(name, low, high):
    def check(answer, run):
        from fission180 import joints

        a, _s = joints.value(run.obj(name))
        if not low < a < high:
            return "%s angle %.6g not between %g and %g" % (name, a, low, high)
        return None

    return check


def _placed(name, point, tol=1e-4):
    def check(answer, run):
        obj = run.obj(name)
        if obj is None:
            return "no %s" % name
        got = obj.getGlobalPlacement().Base
        if (got - _vec(point)).Length > tol:
            return "%s at %s, expected %s" % (name, tuple(got), point)
        return None

    return check


def _vec(p):
    import FreeCAD as App

    return App.Vector(*p)


def _touch(label, y, tol=1e-4):
    """The body's lowest y in the design is `y`: it stands against a side there."""

    def check(answer, run):
        import FreeCAD as App

        from fission180 import bodies

        body = next(o for o in bodies.solid_bodies(App.ActiveDocument) if o.Label == label)
        low = bodies.global_shape(body).optimalBoundingBox(False).YMin
        return None if abs(low - y) < tol else "%s ends at y = %s, not %s" % (label, low, y)

    return check


def _copy_at(point, tol=1e-4):
    def check(answer, run):
        import FreeCAD as App

        for obj in App.ActiveDocument.Objects:
            if obj.TypeId == "App::Part" and obj.Label.startswith("Pin") and obj.Label != "Pin":
                bb = obj.Shape.BoundBox if hasattr(obj, "Shape") else None
                if bb is not None and (bb.Center - _vec(point)).Length < 5:
                    return None
        return "no copy of Pin near %s" % (point,)

    return check


def _study(answer, run):
    data = _json(answer)
    rows = data["at_steps"]
    values = [list(r["joints"].values())[0][0] for r in rows]
    want = [20.0, 25.0, 30.0]
    if any(abs(a - b) > 0.05 for a, b in zip(values, want)):
        return "study angles %s, expected %s" % (values, want)
    return None


def _canvas(answer, run):
    import FreeCAD as App

    found = [o for o in App.ActiveDocument.Objects if o.TypeId == "Image::ImagePlane"]
    if not found:
        return "no canvas"
    obj = found[-1]
    width, height = obj.XSize.Value, obj.YSize.Value
    if abs(width - 100) > 1e-6 or abs(height - 50) > 1e-6:
        return "canvas %g x %g, expected 100 x 50" % (width, height)
    return None


def _decal(answer, run):
    from fission180 import decal

    import FreeCAD as App

    found = decal.decals(App.ActiveDocument)
    if not found:
        return "no decal"
    obj = found[-1]
    width = obj.BaseWidth * obj.ScaleX
    height = obj.BaseHeight * obj.ScaleY
    if abs(width - 30) > 1e-6 or abs(height - 15) > 1e-6:
        return "decal %g x %g mm, expected 30 x 15" % (width, height)
    if not len(obj.MeshTriangles):
        return "the decal has no triangles"
    return None


def _svg(answer, run):
    text = answer["text"]
    if "2 closed areas" not in text:
        return "expected 2 closed areas: %s" % text[:300]
    if "30 x 20 mm" not in text:
        return "expected 30 x 20 mm: %s" % text[:300]
    return None


def _derived(answer, run):
    import FreeCAD as App

    from fission180 import bodies

    found = bodies.solid_bodies(App.ActiveDocument)
    vols = sorted(round(b.Shape.Volume, 3) for b in found)
    if vols != [24000.0]:
        return "derived bodies %s, expected one of 24000 mm3" % vols
    from fission180 import parameters

    if "width" not in parameters.derived_names(App.ActiveDocument):
        return "the parameter width did not come: %s" % parameters.derived_names(App.ActiveDocument)
    return None


def _ucs(answer, run):
    import FreeCAD as App

    found = [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::CoordinateSystem"]
    obj = [o for o in found if o.Label == "Side frame"]
    if not obj:
        return "no coordinate system 'Side frame': %s" % [o.Label for o in found]
    place = obj[0].getGlobalPlacement()
    z = place.Rotation.multVec(App.Vector(0, 0, 1))
    if (place.Base - App.Vector(10, 0, 0)).Length > 1e-6 or (z - App.Vector(1, 0, 0)).Length > 1e-6:
        return "frame at %s, z %s" % (tuple(place.Base), tuple(z))
    return None


def _base_feature(answer, run):
    import FreeCAD as App

    from fission180 import bodies, direct

    found = [b for b in bodies.list_bodies(App.ActiveDocument) if direct.base_of(b) is not None]
    if not found:
        return "no body holds a base feature"
    return None


def _analysis(fn):
    def check(answer, run):
        return fn(_json(answer))

    return check


def _draft_box(data):
    counts = data["bodies"][0]["faces_by_worst_class"]
    if counts != {"along": 1, "against": 1, "under_min": 4, "between": 0}:
        return "draft classes %s, expected 1 / 1 / 4 / 0" % counts
    return None


def _drafted(data):
    body = [b for b in data["bodies"] if b["label"] == "Drafted"][0]
    counts = body["faces_by_worst_class"]
    if counts["under_min"] != 0 or counts["between"] != 0:
        return "a 5 degree drafted box flagged %s" % counts
    return None


def _hole_radius(data):
    if not _near(data["tightest"]["radius_mm"], 4.0, 1e-3):
        return "tightest %s, expected 4 mm" % data["tightest"]
    if data["bodies"][0]["too_tight"] != 1:
        return "faces too tight %s, expected 1" % data["bodies"][0]["too_tight"]
    return None


def _curvature(data):
    face = data["bodies"][0]["faces"][0]
    if not _near(face["tightest_bend_radius_mm"], 4.0, 1e-3):
        return "tightest bend %s, expected 4" % face
    return None


def _reach(data):
    # a 40 x 40 x 10 plate with a blind hole 8 mm across, 5 deep, from the top: a tool along
    # +Z reaches the top (1600 - pi 16) and the hole's floor (pi 16): 1600 mm2 of the whole
    share = data["bodies"][0]["area_reached_share"]
    total = 2 * 1600 + 4 * 400 + 2 * math.pi * 4 * 5
    want = 1600.0 / total
    if not _near(share, want, 0.002):
        return "reached share %s, expected %.4f" % (share, want)
    return None


def _zebra(data):
    counts = data["bodies"][0]["edges_by_class"]
    if counts["tangent"] != 8:
        return "tangent edges %s, expected 8 (4 rounds x 2 sides)" % counts
    return None


def _comb(data):
    edge = data["bodies"][0]["edges"][0]
    if not (_near(edge["min_radius_mm"], 4.0, 1e-3) and edge["constant"]):
        return "comb %s, expected a constant radius of 4" % edge
    return None


def _iso(data):
    face = data["bodies"][0]["faces"][0]
    radii = [face[d]["min_radius_mm"] for d in ("U", "V")]
    if not any(_near(r, 4.0, 1e-3) for r in radii if r is not None):
        return "isocurve radii %s, expected 4 one way" % radii
    return None


def _picture(answer, run):
    data = answer.get("image_png_base64") or ""
    if not data:
        return "no picture"
    return None


TOP_FACE = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
ARM_AXIS = {"type": "circle", "radius": 3, "at": {"axis": "z", "value": "max"}, "count": 1}
SLIDE_EDGE = {
    "type": "line",
    "parallel": [1, 0, 0],
    "at": [{"axis": "y", "value": "min"}, {"axis": "z", "value": "max"}],
    "count": 1,
}


def _hole_top(x, y):
    return {
        "type": "circle",
        "at": [{"axis": "x", "value": x}, {"axis": "y", "value": y}, {"axis": "z", "value": "max"}],
        "count": 1,
    }


def _block(label, rect, offset, height):
    return [
        {"tool": "new_component", "args": {"label": label}, "contains": [label]},
        {
            "tool": "create_sketch",
            "save": "s_" + label,
            "args": {"plane": "XY", "offset": offset, "geometry": [{"rect": rect}]},
        },
        {
            "tool": "extrude",
            "save": "b_" + label,
            "args": {"profile": "$s_" + label, "distance": height},
        },
    ]


ASSEMBLY = (
    [
        {"tool": "new_design", "args": {"name": "Assembly AI"}},
        {"tool": "new_component", "args": {"label": "Base"}, "contains": ["Base"]},
        {
            "tool": "create_sketch",
            "save": "s_Base",
            "args": {
                "plane": "XY",
                "geometry": [
                    {"rect": [-40, -40, 100, 40]},
                    {"circle": [80, 30, 2]},
                    {"circle": [80, -30, 2]},
                ],
            },
        },
        {"tool": "extrude", "save": "b_Base", "args": {"profile": "$s_Base", "distance": 10}},
        {"tool": "ground", "args": {"component": "Base"}, "contains": ["grounded"]},
        {"tool": "new_component", "args": {"label": "Arm"}},
        {
            "tool": "create_sketch",
            "save": "s_Arm",
            "args": {
                "plane": "XY",
                "offset": 10,
                "geometry": [{"rect": [-5, -5, 50, 5]}, {"circle": [0, 0, 3]}],
            },
        },
        {"tool": "extrude", "save": "b_Arm", "args": {"profile": "$s_Arm", "distance": 5}},
    ]
    + _block("ArmCap", [40, -5, 50, 5], 15, 5)
    + _block("Stop", [20, -20, 30, -10], 10, 5)
    + _block("Slide", [60, -30, 70, -20], 10, 10)
    + [
        {"tool": "new_component", "args": {"label": "Pin"}},
        {
            "tool": "create_sketch",
            "save": "s_Pin",
            "args": {"plane": "XY", "offset": 10, "geometry": [{"circle": [80, 30, 2]}]},
        },
        {"tool": "extrude", "save": "b_Pin", "args": {"profile": "$s_Pin", "distance": 8}},
        # -- as-built joints: nothing moves -------------------------------------------------------
        {
            "tool": "as_built_joint",
            "args": {"type": "revolute", "components": ["Arm", "Base"]},
            "expect": "error",
            "contains": ["needs position"],
        },
        {
            "tool": "as_built_joint",
            "save_joint": "j_arm",
            "args": {
                "type": "revolute",
                "components": ["Arm", "Base"],
                "position": {"component": "Arm", "edge": ARM_AXIS, "snap": "circle"},
            },
            "contains": ["where they stand", "It holds", "origin is at [0, 0, 15]"],
        },
        {
            "tool": "as_built_joint",
            "save_joint": "j_slide",
            "args": {
                "type": "slider",
                "components": ["Slide", "Base"],
                "position": {"component": "Slide", "edge": SLIDE_EDGE, "snap": "midpoint"},
            },
            "contains": ["It holds"],
        },
        {
            "tool": "as_built_joint",
            "args": {"components": ["Stop", "Base"]},
            "contains": ["as-built rigid joint"],
        },
        {
            "tool": "rigid_group",
            "args": {"components": ["Arm", "ArmCap"]},
            "contains": ["Rigid Group", "move as one"],
        },
        {
            "tool": "rigid_group",
            "args": {"components": ["Arm"]},
            "expect": "error",
            "contains": ["at least 2"],
        },
        {
            "tool": "motion_link",
            "args": {"joints": ["$j_arm", "$j_slide"], "values": [360, 36]},
            "contains": ["moves 0.1 mm"],
            "check": _remember_place("Slide"),
        },
        {
            "tool": "motion_link",
            "args": {"joints": ["$j_arm", "$j_slide"], "values": [0, 36]},
            "expect": "error",
            "contains": ["cannot be 0"],
        },
        {"tool": "get_design", "args": {}, "check": _remember_place("ArmCap")},
        {
            "tool": "drive_joint",
            "args": {"joint": "$j_arm", "angle": 10},
            "check": lambda a, r: _moved_by("Slide", dx=1.0)(a, r)
            or _moved_by("ArmCap", angle=10)(a, r),
        },
        # -- contact: the arm stops on the stop ----------------------------------------------------
        {
            "tool": "contact",
            "args": {"mode": "sets", "new_set": ["Arm", "Stop"]},
            "contains": ["on for contact sets", "Contact Set"],
        },
        {
            "tool": "drive_joint",
            "args": {"joint": "$j_arm", "angle": -45},
            "contains": ["touch", "stopped"],
            "check": _between("j_arm", -15, -5),
        },
        # -- capture / revert ----------------------------------------------------------------------
        {"tool": "drive_joint", "args": {"joint": "$j_arm", "angle": 20}},
        {"tool": "position", "args": {"action": "capture"}, "contains": ["Position"]},
        {"tool": "drive_joint", "args": {"joint": "$j_arm", "angle": 40}},
        {
            "tool": "position",
            "args": {"action": "revert"},
            "contains": ["back where"],
            "check": _joint_value("j_arm", angle=20),
        },
        # -- a joint origin, a pin joined and duplicated -------------------------------------------
        {
            "tool": "joint_origin",
            "save": "origin",
            "args": {"at": {"component": "Base", "face": TOP_FACE}, "offset": [0, 0, 5]},
            # (the top face's centre of mass: the 140 x 80 face less two 4 mm holes at x = 80,
            # (11200 * 30 - 2 * 4 pi * 80) / (11200 - 8 pi) = 29.8875)
            "contains": ["at [29.8875, ", ", 15]"],
        },
        {
            "tool": "joint",
            "save_joint": "j_pin",
            "args": {
                "type": "rigid",
                "first": {
                    "component": "Pin",
                    "face": {"normal": [0, 0, -1], "count": 1},
                    "snap": "centre",
                },
                "second": {"component": "Base", "edge": _hole_top(80, 30), "snap": "circle"},
            },
        },
        {
            "tool": "duplicate_with_joints",
            "args": {
                "components": ["Pin"],
                "at": [{"component": "Base", "edge": _hole_top(80, -30), "snap": "circle"}],
            },
            "contains": ["1 duplicate of Pin"],
            "check": _copy_at((80, -30, 14)),
        },
        # -- a motion study ------------------------------------------------------------------------
        {
            "tool": "edit_joint",
            "args": {"joint": "$j_arm", "limits": {"angle": {"min": 0, "max": 90}}},
            "contains": ["limits 0 to 90 degrees", "at angle 20 degrees"],
        },
        {
            "tool": "edit_joint",
            "args": {"joint": "$j_arm", "limits": {"slide": {"max": 5}}},
            "expect": "error",
            "contains": ["no slide limits"],
        },
        {
            "tool": "motion_study",
            "args": {
                "joints": ["$j_arm"],
                "keys": [
                    {"joint": "$j_arm", "step": 0, "value": 20},
                    {"joint": "$j_arm", "step": 100, "value": 30},
                ],
                "report": [0, 50, 100],
            },
            "contains": ["Motion Study", "back as it was"],
            "check": lambda a, r: _study(a, r) or _joint_value("j_arm", angle=20)(a, r),
        },
        {"tool": "contact", "args": {"mode": "off"}, "contains": ["contact is off"]},
        {
            "tool": "component_colors",
            "args": {},
            "contains": ["Arm", "#"],
        },
        {
            "tool": "component_colors",
            "args": {"on": True},
            "expect": "error",
            "contains": ["without one"],
        },
    ]
)

def _rides(answer, run):
    """The follower stands on the cam: a disc of radius 10 turning about a point 4 mm beside its
    centre holds a flat face at 10 + 4 sin(its angle). (The follower was drawn at y = 20.)"""
    import FreeCAD as App

    cam = _part(run, "Cam").Placement.Rotation.multVec(App.Vector(1, 0, 0))
    want = 10 + 4 * cam.y
    got = 20 + _part(run, "Follower").Placement.Base.y
    return None if abs(got - want) < 0.005 else "follower at %.6g, expected %.6g" % (got, want)


# (a design of its own, run after the others: runner.py)
TANGENT_SESSION = (
    [{"tool": "new_design", "args": {"name": "Cam"}}]
    + _block("Base", [-40, -40, 40, 40], 0, 5)
    + [
        {"tool": "ground", "args": {"component": "Base"}},
        {"tool": "new_component", "args": {"label": "Cam"}},
        {
            "tool": "create_sketch",
            "save": "s_Cam",
            "args": {"plane": "XY", "offset": 5, "geometry": [{"circle": [4, 0, 10]}]},
        },
        {"tool": "extrude", "args": {"profile": "$s_Cam", "distance": 6}},
    ]
    + _block("Follower", [-25, 20, 25, 30], 5, 6)
    + [
        {
            "tool": "as_built_joint",
            "save_joint": "j_cam",
            "args": {
                "type": "revolute",
                "components": ["Cam", "Base"],
                "position": {"component": "Base", "face": TOP_FACE, "snap": "centre"},
            },
        },
        {
            "tool": "as_built_joint",
            "args": {
                "type": "slider",
                "components": ["Follower", "Base"],
                "position": {
                    "component": "Base",
                    "face": {"normal": [0, 1, 0], "count": 1},
                    "snap": "centre",
                },
            },
        },
        {
            "tool": "tangent_relationship",
            "args": {
                "first": {"component": "Follower"},
                "second": {"component": "Cam", "face": {"type": "cylinder", "count": 1}},
            },
            "expect": "error",
            "contains": ["first.face is missing"],
        },
        {
            "tool": "tangent_relationship",
            "args": {
                "first": {"component": "Follower", "face": {"normal": [0, -1, 0], "count": 1}},
                "second": {"component": "Cam", "face": {"type": "cylinder", "count": 1}},
            },
            "contains": ["stay touching"],
            "check": _rides,
        },
        {"tool": "drive_joint", "args": {"joint": "$j_cam", "angle": 90}, "check": _rides},
        {
            "tool": "drive_joint",
            "args": {"joint": "$j_cam", "lock": True},
            "contains": ["locked there"],
        },
        {
            "tool": "drive_joint",
            "args": {"joint": "$j_cam", "angle": 10},
            "expect": "error",
            "contains": ["is locked"],
        },
        {
            "tool": "drive_joint",
            "args": {"joint": "$j_cam", "lock": False, "angle": 200},
            "check": _rides,
        },
    ]
)


_TOP = {"normal": [0, 0, 1], "count": 1}
_BACK = {"normal": [0, 1, 0], "count": 1}


def _one_solid(label, **size):
    """A component with one solid in it."""
    return [
        {"tool": "new_component", "args": {"label": label}},
        {"tool": "primitive", "args": dict(size, name=label + "Body")},
    ]


# A flat follower on a round cam that turns about a point 4 mm beside its middle; then the
# small body among them is found by its size and put into another component.
CAM = (
    [{"tool": "new_design", "args": {"name": "Cam AI"}}]
    + _one_solid("CamBase", kind="box", x=-40, y=-40, length=80, width=80, height=5)
    + [{"tool": "ground", "args": {"component": "CamBase"}}]
    + _one_solid("Cam", kind="cylinder", x=4, y=0, offset=5, diameter=20, height=6)
    + _one_solid("Follower", kind="box", x=-25, y=20, offset=5, length=50, width=10, height=6)
    + [
        {
            "tool": "as_built_joint",
            "args": {
                "type": "revolute",
                "components": ["Cam", "CamBase"],
                "position": {"component": "CamBase", "face": _TOP, "snap": "centre"},
            },
        },
        {
            "tool": "as_built_joint",
            "args": {
                "type": "slider",
                "components": ["Follower", "CamBase"],
                "position": {"component": "CamBase", "face": _BACK, "snap": "centre"},
            },
        },
        {
            # (the cam reaches y 10: the follower comes down from y 20 to it)
            "tool": "tangent_relationship",
            "args": {
                "first": {"component": "Follower", "face": {"normal": [0, -1, 0], "count": 1}},
                "second": {"component": "Cam", "face": {"type": "cylinder", "count": 1}},
            },
            "contains": ["touch and stay touching", "50 x 10 x 6 mm from (-25, 10, 5)"],
        },
        {
            "tool": "find_bodies",
            "args": {"max_size": 40},
            "contains": ['"count":1', "CamBody"],
        },
        {
            "tool": "find_bodies",
            "args": {"min_size": 40, "max_size": 30},
            "expect": "error",
        },
        {"tool": "new_component", "args": {"label": "Loose"}},
        {
            "tool": "move_to_component",
            "args": {"targets": ["Loose"], "component": "CamBase"},
            "contains": ["moved into CamBase"],
        },
        {
            "tool": "move_to_component",
            "args": {"targets": ["CamBase"], "component": "Loose"},
            "expect": "error",
        },
    ]
)

INSERT = [
    # -- INSERT: a canvas, a decal and an SVG ----------
    {
        "tool": "canvas",
        "args": {"image": "{tmp}/label.png", "plane": "XZ", "width": 100, "opacity": 40},
        "contains": ["100 x 50 mm", "40 % opaque"],
        "check": _canvas,
    },
    {
        "tool": "canvas",
        "args": {"image": "{tmp}/missing.png", "plane": "XZ"},
        "expect": "error",
        "contains": ["no file"],
    },
    {
        "tool": "activate",
        "args": {"target": "Base"},
    },
    {
        "tool": "decal",
        "args": {"image": "{tmp}/label.png", "face": TOP_FACE, "width": 30, "point": [0, 20, 10]},
        "contains": ["30 x 15 mm", "flat face"],
        "check": _decal,
    },
    {
        "tool": "decal",
        "args": {"image": "{tmp}/label.png", "face": TOP_FACE, "point": [0, 20, 30]},
        "expect": "error",
        "contains": ["away from"],
    },
    {
        "tool": "insert_svg",
        "args": {"path": "{tmp}/logo.svg", "plane": "XY", "dx": 10, "name": "Logo sketch"},
        "check": _svg,
    },
    {
        "tool": "insert_svg",
        "args": {"path": "{tmp}/logo.svg"},
        "expect": "error",
        "contains": ["give plane"],
    },
    # -- a user coordinate system ----------
    {
        "tool": "coordinate_system",
        "args": {"origin": [10, 0, 0], "z_axis": [1, 0, 0], "name": "Side frame"},
        "contains": ["X [0, 1, 0]"],
        "check": _ucs,
    },
    {"tool": "compute_all", "args": {}, "contains": ["Compute All:", "steps in"]},
    # -- a roller kept on a plate's side, a part found by its size and put into another ----------
    {"tool": "new_design", "args": {"name": "Roller"}},
    {
        "tool": "primitive",
        "args": {"kind": "box", "length": 40, "width": 30, "height": 10, "operation": "new_body"},
    },
    {
        "tool": "primitive",
        "args": {"kind": "cylinder", "diameter": 10, "height": 20, "x": 20, "y": 60,
                 "name": "Roll", "operation": "new_body"},
    },
    {
        "tool": "primitive",
        "args": {"kind": "box", "length": 40, "width": 4, "height": 4, "x": 60, "name": "Bar",
                 "operation": "new_body"},
    },
    {"tool": "components_from_bodies", "args": {"bodies": ["Primitive1"], "label": "Slab"}},
    {"tool": "components_from_bodies", "args": {"bodies": ["Roll"], "label": "Roller"}},
    {"tool": "ground", "args": {"component": "Slab"}},
    {
        "tool": "tangent_relationship",
        "args": {
            "first": {"component": "Roller", "face": {"type": "cylinder", "count": 1}},
            "second": {"component": "Slab", "face": {"normal": [0, 1, 0], "count": 1}},
        },
        "contains": ["Roller and Slab touch and stay touching"],
        "check": _touch("Roll", 30.0),  # (the slab ends at y = 30)
    },
    # (the roll is 10 x 10 x 20: 24.5 mm from corner to corner; the slab 51, the bar 40.4)
    {"tool": "find_bodies", "args": {"max_size": 25}, "contains": ['"count":1', "Roll"]},
    {
        "tool": "move_to_component",
        "args": {"targets": ["Bar"], "component": "Slab"},
        "contains": ["Bar moved into Slab"],
    },
    # -- Derive: a master design saved, then derived into another ----------
    {"tool": "new_design", "args": {"name": "Master"}},
    {"tool": "set_parameter", "args": {"name": "width", "value": 40}},
    {
        "tool": "primitive",
        "args": {"kind": "box", "length": 40, "width": 30, "height": 20, "name": "Housing"},
        "contains": ["Housing: 24000 mm3"],  # (its name was dropped until 2026-12-21)
    },
    {"tool": "save_as", "args": {"path": "{tmp}/master.FCStd"}},
    {"tool": "new_design", "args": {"name": "Child"}},
    {"tool": "save_as", "args": {"path": "{tmp}/child.FCStd"}},
    {
        "tool": "derive",
        "args": {"source": "{tmp}/master.FCStd", "list": True},
        "contains": ["Housing", "width"],
    },
    {
        "tool": "derive",
        "args": {"source": "{tmp}/master.FCStd", "items": ["Nothing"]},
        "expect": "error",
        "contains": ["Not in", "Housing"],
    },
    {
        "tool": "derive",
        "args": {"source": "{tmp}/master.FCStd", "items": ["Housing", "width"]},
        "contains": ["1 body and 1 parameter", "linked"],
        "check": _derived,
    },
    # -- a base feature ----------
    {"tool": "new_design", "args": {"name": "Direct bit"}},
    {
        "tool": "base_feature",
        "args": {"action": "finish"},
        "expect": "error",
        "contains": ["No base"],
    },
    {"tool": "base_feature", "args": {"action": "start"}, "contains": ["base feature is open"]},
    {"tool": "new_body", "args": {"label": "Direct block"}},
    {"tool": "primitive", "args": {"kind": "box", "length": 10, "width": 10, "height": 10}},
    {
        "tool": "base_feature",
        "args": {"action": "finish"},
        "contains": ["finished"],
        "check": _base_feature,
    },
]


def _offset_face(answer, run):
    import FreeCAD as App

    found = [
        o for o in App.ActiveDocument.Objects if getattr(o, "Fission180Type", "") == "OffsetFace"
    ]
    if not found:
        return "no Offset Face step"
    box = found[-1].Shape.BoundBox
    if abs(box.ZLength - 23) > 1e-6:  # (the rounded 20 mm block, its top 3 mm higher)
        return "Offset Face made a body %g high, expected 23" % box.ZLength
    return None


def _texture_map(answer, run):
    import FreeCAD as App

    from fission180 import appearance, bodies

    body = [b for b in bodies.list_bodies(App.ActiveDocument) if b.Label == "Rounded"][0]
    got = appearance.get_map(body)
    if got.get("projection") != "planar" or got.get("axis") != "x" or got.get("scale") != 50:
        return "texture map %s" % got
    return None


ANALYSIS = [
    # -- the analyses on parts whose numbers are known ----------
    {"tool": "new_design", "args": {"name": "Analysis AI"}},
    {"tool": "primitive", "args": {"kind": "box", "length": 40, "width": 40, "height": 20}},
    {
        "tool": "analysis",
        "args": {"kind": "draft", "direction": "Z", "draft_min": 1},
        "contains": ["4 faces under 1 degree(s)"],
        "check": _analysis(_draft_box),
    },
    {
        "tool": "analysis",
        "args": {"kind": "draft", "picture": True},
        "check": _picture,
    },
    {
        "tool": "analysis",
        "args": {"kind": "draft", "direction": [0, 0, 0]},
        "expect": "error",
        "contains": ["[0, 0, 0]"],
    },
    {"tool": "new_body", "args": {"label": "Drafted"}},
    {
        "tool": "create_sketch",
        "save": "s_drafted",
        "args": {"plane": "XY", "geometry": [{"rect": [100, 0, 140, 40]}]},
    },
    {
        "tool": "extrude",
        "save": "drafted",
        "args": {"profile": "$s_drafted", "distance": 20, "taper": -5},
    },
    {
        "tool": "analysis",
        "args": {"kind": "draft", "bodies": ["Drafted"], "draft_min": 1, "draft_ok": 3},
        "check": _analysis(_drafted),
    },
    {"tool": "new_body", "args": {"label": "Plate"}},
    {
        "tool": "create_sketch",
        "save": "s_plate",
        "args": {
            "plane": "XY",
            "geometry": [{"rect": [200, 0, 240, 40]}, {"circle": [220, 20, 4]}],
        },
    },
    {"tool": "extrude", "save": "plate", "args": {"profile": "$s_plate", "distance": 10}},
    {
        "tool": "analysis",
        "args": {"kind": "minimum_radius", "bodies": ["Plate"], "min_radius": 5, "tool_radius": 6},
        "contains": ["tightest inner round is 4 mm"],
        "check": _analysis(_hole_radius),
    },
    {
        "tool": "analysis",
        "args": {"kind": "curvature_map", "bodies": ["Plate"], "min_radius": 5},
        "contains": ["radius of 4 mm"],
        "check": _analysis(_curvature),
    },
    {
        "tool": "analysis",
        "args": {
            "kind": "curvature_comb",
            "bodies": ["Plate"],
            "edges": {"type": "circle", "at": {"axis": "z", "value": "max"}, "count": 1},
        },
        "check": _analysis(_comb),
    },
    {
        "tool": "analysis",
        "args": {
            "kind": "isocurve",
            "bodies": ["Plate"],
            "faces": {"type": "cylinder", "count": 1},
        },
        "check": _analysis(_iso),
    },
    {"tool": "new_body", "args": {"label": "Blind"}},
    {
        "tool": "create_sketch",
        "save": "s_blind",
        "args": {"plane": "XY", "geometry": [{"rect": [300, 0, 340, 40]}]},
    },
    {"tool": "extrude", "save": "blind", "args": {"profile": "$s_blind", "distance": 10}},
    {
        "tool": "create_sketch",
        "save": "s_blind_hole",
        "args": {"plane": "XY", "offset": 10, "geometry": [{"circle": [320, 20, 4]}]},
    },
    {
        "tool": "extrude",
        "args": {"profile": "$s_blind_hole", "distance": 5, "operation": "cut", "flip": True},
    },
    {
        "tool": "analysis",
        "args": {"kind": "accessibility", "bodies": ["Blind"], "direction": "Z"},
        "check": _analysis(_reach),
    },
    {"tool": "new_body", "args": {"label": "Rounded"}},
    {
        "tool": "create_sketch",
        "save": "s_round",
        "args": {"plane": "XY", "geometry": [{"rect": [400, 0, 440, 40]}]},
    },
    {"tool": "extrude", "save": "round", "args": {"profile": "$s_round", "distance": 20}},
    {
        "tool": "fillet",
        "args": {
            "edges": {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4},
            "radius": 3,
        },
    },
    {
        "tool": "analysis",
        "args": {"kind": "zebra", "bodies": ["Rounded"]},
        "contains": ["tangent edge"],
        "check": _analysis(_zebra),
    },
    {
        "tool": "analysis",
        "args": {"kind": "environment_map", "bodies": ["Rounded"], "picture": True},
        "check": _picture,
    },
    {
        "tool": "analysis",
        "args": {"kind": "curvature_comb", "bodies": ["Rounded"]},
        "expect": "error",
        "contains": ["needs edges"],
    },
    # -- Offset Face and Texture Map Controls ----------
    {
        "tool": "press_pull",
        "args": {"faces": TOP_FACE, "distance": 3, "offset_face": True},
        "check": _offset_face,
    },
    {
        "tool": "press_pull",
        "args": {"edges": {"type": "line", "count": 1}, "distance": 1, "offset_face": True},
        "expect": "error",
        "contains": ["offset_face takes faces"],
    },
    {
        "tool": "appearance",
        "args": {"texture_map": {"projection": "planar", "axis": "x", "scale": 50}},
        "contains": ["texture map", "projection planar"],
        "check": _texture_map,
    },
    {
        "tool": "appearance",
        "args": {"texture_map": {"reset": True}},
        "contains": ["back to the look's own"],
    },
]


# -- the SKETCH tab's tools ---------------------------------------------------------------------
def _sketch_obj(run, name):
    return run.obj(name)


def _geo(name, index, kind=None, check=None):
    def fn(answer, run):
        sketch = _sketch_obj(run, name)
        if sketch is None or index >= len(sketch.Geometry):
            return "%s has no curve %d" % (name, index)
        g = sketch.Geometry[index]
        if kind and g.TypeId != kind:
            return "curve %d is %s, expected %s" % (index, g.TypeId, kind)
        return check(g) if check else None

    return fn


def _close(a, b, tol=1e-4):
    return abs(a - b) <= tol


def _length(expected):
    return lambda g: None if _close(g.length(), expected) else "length %s" % g.length()


def _circle(cx, cy, r):
    def fn(g):
        if _close(g.Center.x, cx) and _close(g.Center.y, cy) and _close(g.Radius, r):
            return None
        return "circle at (%s, %s) r %s" % (g.Center.x, g.Center.y, g.Radius)

    return fn


def _new_curves(name, count):
    """The sketch has at least `count` curves of its own (not counting construction)."""

    def fn(answer, run):
        sketch = _sketch_obj(run, name)
        made = [i for i in range(len(sketch.Geometry)) if not sketch.getConstruction(i)]
        if len(made) < count:
            return "%s has %d curves, expected at least %d" % (name, len(made), count)
        if "Invalid" in list(sketch.State) or sketch.solve() != 0:
            return "%s does not solve" % name
        return None

    return fn


def _solves(name):
    def fn(answer, run):
        sketch = _sketch_obj(run, name)
        code = sketch.solve()
        if code != 0 or "Invalid" in list(sketch.State):
            return "%s does not solve (%s)" % (name, code)
        return None

    return fn


def _arcs(name, count, radius):
    def fn(answer, run):
        sketch = _sketch_obj(run, name)
        found = [
            g
            for g in sketch.Geometry
            if g.TypeId == "Part::GeomArcOfCircle" and _close(g.Radius, radius)
        ]
        if len(found) < count:
            return "%d arcs of radius %g in %s, expected %d" % (len(found), radius, name, count)
        return None

    return fn


def _circles_at(name, centres, radius):
    def fn(answer, run):
        sketch = _sketch_obj(run, name)
        have = [
            (round(g.Center.x, 4), round(g.Center.y, 4))
            for g in sketch.Geometry
            if g.TypeId == "Part::GeomCircle" and _close(g.Radius, radius)
        ]
        missing = [c for c in centres if (round(c[0], 4), round(c[1], 4)) not in have]
        return "circles missing at %s (have %s)" % (missing, have) if missing else None

    return fn


def _all(*checks):
    def fn(answer, run):
        for check in checks:
            problem = check(answer, run)
            if problem:
                return problem
        return None

    return fn


def _external(name, low):
    def fn(answer, run):
        sketch = _sketch_obj(run, name)
        # (ExternalGeo starts with the two axes)
        got = len(sketch.ExternalGeo) - 2
        return None if got >= low else "%s has %d projected curves, expected %d" % (name, got, low)

    return fn


def _kept_names(name):
    """get_sketch's kept_curves of sketch `name`: the first included and the first Project
    to Surface curve saved as <name>_inc / <name>_surf for the calls after it."""

    def fn(answer, run):
        text = answer["text"]
        data = json.loads(text[text.find("{") :])
        rows = data.get("kept_curves", [])
        for kind, key in (("included", "_inc"), ("project_to_surface", "_surf")):
            found = [r["curve"] for r in rows if r.get("kind") == kind]
            if not found:
                return "no %s curve listed: %s" % (kind, rows)
            run.ids[name + key] = found[0]
        if len(data.get("projected", [])) < 4:
            return "projected curves not listed: %s" % data.get("projected")
        return None

    return fn


def _g2(name):
    def fn(answer, run):
        sketch = _sketch_obj(run, name)
        kinds = [(c.Type, c.First, c.Second) for c in sketch.Constraints]
        if not any(t == "Tangent" for t, _a, _b in kinds):
            return "no tangent join: %s" % kinds
        if not any(t == "PointOnObject" for t, _a, _b in kinds):
            return "no pole on the line (G2): %s" % kinds
        return None

    return fn


SKETCH = [
    {"tool": "new_design", "args": {"name": "Sketch AI"}},
    {
        "tool": "create_curve_sketch",
        "save": "k1",
        "args": {
            "plane": "XY",
            "curves": [
                {"line": [200, 0, 260, 0]},
                {"line": [260, 0, 200, 60]},
                {"line": [200, 60, 200, 0]},
                {"line": [300, 0, 320, 0]},
            ],
        },
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "midpoint_line",
            "points": [[0, 0], [10, 0]],
            "length": 30,
        },
        "contains": ["New curves 4"],
        "check": _geo("k1", 4, "Part::GeomLineSegment", _length(30)),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "rectangle_3point",
            "points": [[0, 10], [20, 10], [5, 25]],
        },
        "check": _geo("k1", 6, "Part::GeomLineSegment", _length(20)),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "circle_2point",
            "points": [[50, 0], [60, 0]],
            "diameter": 12,
        },
        "check": _geo("k1", 10, "Part::GeomCircle", _circle(56, 0, 6)),
    },
    {
        "tool": "sketch_draw",
        "args": {"sketch": "$k1", "kind": "circle_3point", "points": [[80, 0], [90, 10], [100, 0]]},
        "check": _geo("k1", 11, "Part::GeomCircle", _circle(90, 0, 10)),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "circle_2tangent",
            "lines": [-1, -2],
            "points": [[-5, -5]],
            "radius": 3,
        },
        "check": _circles_at("k1", [(-3, -3)], 3),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "circle_3tangent",
            "lines": [0, 1, 2],
            "points": [[215, 15]],
        },
        # (the triangle's incircle: r = (60 + 60 - 60 sqrt 2) / 2)
        "check": _circles_at("k1", [(200 + 17.5736, 17.5736)], 17.573593),
    },
    {
        "tool": "sketch_draw",
        "args": {"sketch": "$k1", "kind": "arc_3point", "points": [[0, -20], [10, -10], [20, -20]]},
        "check": _arcs("k1", 1, 10),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "tangent_arc",
            "from": {"curve": 3, "point": "end"},
            "points": [[330, 10]],
        },
        "check": _solves("k1"),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "edge_polygon",
            "points": [[100, 20], [110, 20], [105, 30]],
            "sides": 6,
        },
        "check": _solves("k1"),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "slot_center_to_center",
            "points": [[0, -50], [30, -50]],
            "width": 8,
        },
        "check": _arcs("k1", 2, 4),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "slot_overall",
            "points": [[50, -50], [90, -50]],
            "width": 8,
        },
        "check": _arcs("k1", 4, 4),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "slot_center_point",
            "points": [[120, -50], [135, -50]],
            "width": 6,
        },
        "check": _arcs("k1", 2, 3),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "arc_slot",
            "points": [[0, -80], [20, -70], [40, -80]],
            "width": 4,
        },
        "check": _arcs("k1", 2, 2),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "arc_slot_center_point",
            "points": [[300, -80], [310, -80], [300, -70]],
            "width": 3,
        },
        "contains": ["Center Point Arc Slot"],
        "check": _arcs("k1", 2, 1.5),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "conic",
            "points": [[60, -80], [100, -80], [80, -60]],
            "rho": 0.5,
        },
        "check": _solves("k1"),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "ellipse",
            "points": [[150, -80], [170, -80], [150, -72]],
        },
        "check": _solves("k1"),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "control_point_spline",
            "points": [[320, 0], [330, 0], [340, 5], [350, 10]],
        },
        "check": _solves("k1"),
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k1",
            "kind": "fit_point_spline",
            "points": [[200, -100], [220, -90], [240, -100]],
        },
        "check": _new_curves("k1", 30),
    },
    {
        "tool": "sketch_draw",
        "args": {"sketch": "$k1", "kind": "circle_3point", "points": [[0, 0], [1, 1], [2, 2]]},
        "expect": "error",
        "contains": ["in a line"],
    },
    {
        "tool": "sketch_draw",
        "args": {"sketch": "$k1", "kind": "conic", "points": [[0, 0], [1, 1]]},
        "expect": "error",
        "contains": ["conic takes 3 points"],
    },
    {"tool": "get_sketch", "args": {"sketch": "$k1"}, "contains": ["BSplineCurve"]},
    {
        "tool": "scale",
        "args": {"sketch": "$k1", "factor": 2},
        "check": _solves("k1"),
    },
    # -- MODIFY on a plain rectangle of lines ----------
    {
        "tool": "create_sketch",
        "save": "k2",
        "args": {"plane": "XY", "offset": 50, "geometry": [{"rect": [0, 0, 40, 20]}]},
    },
    {
        "tool": "add_to_sketch",
        "args": {
            "sketch": "$k2",
            "curves": [
                {"line": [20, -10, 20, 10]},
                {"line": [50, 0, 50, 30]},
                {"line": [44, 25, 47, 25]},
            ],
        },
    },
    {
        "tool": "sketch_modify",
        "args": {"sketch": "$k2", "kind": "fillet", "points": [[0, 0]], "radius": 3},
        "check": _arcs("k2", 1, 3),
    },
    {
        "tool": "sketch_modify",
        "args": {"sketch": "$k2", "kind": "chamfer", "points": [[40, 20]], "distance": 2},
        "check": _solves("k2"),
    },
    {
        "tool": "sketch_modify",
        "args": {"sketch": "$k2", "kind": "fillet", "points": [[5, 5]], "radius": 3},
        "expect": "error",
        "contains": ["a corner is where exactly two meet"],
    },
    {
        "tool": "sketch_modify",
        "args": {"sketch": "$k2", "kind": "break", "points": [[20, -5]]},
        "contains": ["at 1 point"],
        "check": _solves("k2"),
    },
    {
        "tool": "sketch_modify",
        "args": {"sketch": "$k2", "kind": "extend", "points": [[46.9, 25]]},
        "contains": ["[50, 25]"],
    },
    {
        "tool": "sketch_modify",
        "args": {"sketch": "$k2", "kind": "toggle_construction", "curves": [5]},
        "contains": ["construction"],
    },
    {
        "tool": "create_sketch",
        "save": "k3",
        "args": {"plane": "XY", "offset": 100, "geometry": [{"rect": [0, 0, 40, 20]}]},
    },
    {
        "tool": "sketch_modify",
        "args": {"sketch": "$k3", "kind": "offset", "curves": [0, 1, 2, 3], "distance": 2},
        "check": _new_curves("k3", 8),
    },
    # -- mirror, patterns, move ----------
    {
        "tool": "create_curve_sketch",
        "save": "k4",
        "args": {"plane": "XY", "offset": 150, "curves": [{"circle": [10, 0, 2]}]},
    },
    {
        "tool": "sketch_pattern",
        "args": {"sketch": "$k4", "kind": "mirror", "curves": [0], "line": -2},
        "check": _circles_at("k4", [(-10, 0)], 2),
    },
    {
        "tool": "sketch_pattern",
        "args": {
            "sketch": "$k4",
            "kind": "rectangular",
            "curves": [0],
            "quantity": 3,
            "distance": 20,
            "direction": -2,
        },
        "check": _circles_at("k4", [(10, 10), (10, 20)], 2),
    },
    {
        "tool": "sketch_pattern",
        "args": {
            "sketch": "$k4",
            "kind": "circular",
            "curves": [0],
            "center": {"curve": -1, "point": "start"},
            "quantity": 4,
        },
        "check": _circles_at("k4", [(0, 10), (0, -10)], 2),
    },
    {
        "tool": "sketch_pattern",
        "args": {
            "sketch": "$k4",
            "kind": "move_copy",
            "curves": [0],
            "dx": 5,
            "dy": 50,
            "copy": True,
        },
        "check": _circles_at("k4", [(15, 50)], 2),
    },
    # -- Curvature and Unfix ----------
    {
        "tool": "create_curve_sketch",
        "save": "k7",
        "args": {"plane": "XY", "offset": 200, "curves": [{"line": [0, 0, 20, 0]}]},
    },
    {
        "tool": "sketch_draw",
        "args": {
            "sketch": "$k7",
            "kind": "control_point_spline",
            "points": [[20, 0], [30, 2], [40, 8], [50, 20]],
        },
        "contains": ["New curves 1"],
    },
    {
        "tool": "sketch_constraint",
        "args": {"sketch": "$k7", "kind": "curvature", "items": [{"curve": 0}, {"curve": 1}]},
        "check": _g2("k7"),
    },
    {
        "tool": "sketch_constraint",
        "args": {"sketch": "$k4", "kind": "fix", "items": [{"curve": 0}]},
    },
    {
        "tool": "sketch_constraint",
        "args": {"sketch": "$k4", "kind": "unfix", "items": [{"curve": 0}]},
        "contains": ["Unfix"],
    },
    {
        "tool": "sketch_constraint",
        "args": {"sketch": "$k4", "kind": "unfix", "items": [{"curve": 0}]},
        "expect": "error",
        "contains": ["not fixed"],
    },
    # -- Project / Include ----------
    {
        "tool": "primitive",
        "save": "box",
        "args": {"kind": "box", "length": 20, "width": 20, "height": 10},
    },
    {
        "tool": "create_curve_sketch",
        "save": "k5",
        "args": {"plane": "XY", "offset": 30, "curves": [{"circle": [10, 10, 3]}]},
    },
    {
        "tool": "sketch_project",
        "args": {"sketch": "$k5", "kind": "project", "faces": {"normal": [0, 0, 1], "count": 1}},
        "contains": ["4 curves"],
        "check": _external("k5", 4),
    },
    {
        "tool": "sketch_project",
        "args": {
            "sketch": "$k5",
            "kind": "include_3d",
            "edges": {"type": "line", "parallel": [0, 0, 1], "count": 4},
        },
        "contains": ["4 curves"],
    },
    {
        "tool": "sketch_project",
        "args": {
            "sketch": "$k5",
            "kind": "project_to_surface",
            "faces": {"normal": [0, 0, 1], "count": 1},
            "curves": [0],
        },
        "contains": ["3D curve"],
    },
    # projected and kept curves one at a time (2026-12-18)
    {
        "tool": "get_sketch",
        "args": {"sketch": "$k5"},
        "contains": ["kept_curves", "projected"],
        "check": _kept_names("k5"),
    },
    {
        "tool": "sketch_delete",
        "args": {"sketch": "$k5", "projected": [0], "kept": ["$k5_inc"]},
        "contains": ["1 projected curve(s) and 1 kept curve(s)"],
        "check": _external("k5", 3),
    },
    {
        "tool": "sketch_break_link",
        "args": {"sketch": "$k5", "projected": [0], "kept": ["$k5_surf"]},
        "contains": ["Break Link", "own curves", "own 3D curves"],
    },
    {
        "tool": "sketch_break_link",
        "args": {"sketch": "$k5", "kept": ["Nope.Edge1"]},
        "expect": "error",
        "contains": ["no kept curve"],
    },
    {
        "tool": "sketch_in_space",
        "args": {
            "sketch": "$k5",
            "constraints": [{"kind": "parallel", "items": ["l99", "Z"]}],
        },
        "expect": "error",
        "contains": ["there is no 3D point or curve 'l99'"],
    },
    {
        "tool": "sketch_in_space",
        "args": {"sketch": "$k5", "curves": [{"line": [[50, 50, 1], [50, 50, 21], [65, 50, 21]]}]},
        "contains": ["2 curve(s) drawn", "left to move"],
    },
    {
        "tool": "create_curve_sketch",
        "save": "auto",
        "args": {
            "plane": "XY",
            "dimensions": "none",  # (AutoConstrain's work here)
            "curves": [
                {"line": [5, 5, 45, 5]},
                {"line": [45, 5, 45, 25]},
                {"line": [45, 25, 5, 25]},
                {"line": [5, 25, 5, 5]},
            ],
        },
    },
    {
        "tool": "sketch_autoconstrain",
        "args": {"sketch": "$auto", "preview": True},
        "contains": ["nothing is changed", "datum:"],
    },
    {
        "tool": "sketch_autoconstrain",
        "args": {"sketch": "$auto", "result": "symmetric"},
        "expect": "error",
        "contains": ["no symmetric result"],
    },
    {
        "tool": "sketch_autoconstrain",
        "args": {"sketch": "$auto", "result": "datum"},
        "contains": ["Fully constrained"],
    },
    {
        "tool": "sketch_autoconstrain",
        "args": {"sketch": "$auto"},
        "expect": "error",
        "contains": ["fully constrained already"],
    },
    {
        "tool": "create_curve_sketch",
        "save": "side",
        "args": {"plane": "XZ", "curves": [{"line": [0, 0, 20, 10]}]},
    },
    {
        "tool": "create_curve_sketch",
        "save": "above",
        "args": {"plane": "XY", "curves": [{"line": [0, 0, 20, 20]}]},
    },
    {
        "tool": "create_curve_sketch",
        "save": "wire",
        "args": {"plane": "YZ", "curves": [{"point": [0, 0]}]},
    },
    {
        "tool": "sketch_project",
        "args": {
            "sketch": "$wire",
            "kind": "intersection_curve",
            "from_sketch": "$side",
            "curves": [0],
            "with_sketch": "$above",
            "with_curves": [0],
        },
        "contains": ["1 3D curve"],
    },
    {
        "tool": "sketch_project",
        "args": {
            "sketch": "$wire",
            "kind": "intersection_curve",
            "from_sketch": "$side",
            "curves": [0],
            "with_sketch": "$side",
            "with_curves": [0],
        },
        "expect": "error",
        "contains": ["another sketch"],
    },
    {
        "tool": "create_curve_sketch",
        "save": "k6",
        "args": {"plane": "YZ", "offset": 10, "curves": [{"point": [0, 0]}]},
    },
    {
        "tool": "sketch_project",
        "args": {"sketch": "$k6", "kind": "intersect", "body": True},
        "check": _external("k6", 1),
    },
    {
        "tool": "primitive",
        "save": "cyl",
        "args": {
            "kind": "cylinder",
            "diameter": 10,
            "height": 20,
            "x": 60,
            "operation": "new_body",
        },
    },
    {
        # (Fusion rolls the timeline back to a sketch edited from it: the cylinder, made
        # after k6, does not exist there yet)
        "tool": "sketch_project",
        "args": {
            "sketch": "$k6",
            "kind": "isoparametric",
            "of": "$cyl",
            "faces": {"type": "cylinder", "count": 1},
            "direction": "V",
            "count": 3,
        },
        "expect": "error",
        "contains": ["exists yet", "a sketch made after it"],
    },
    {
        "tool": "create_curve_sketch",
        "save": "k7",
        "args": {"plane": "XY", "offset": 40, "curves": [{"point": [0, 0]}]},
    },
    {
        "tool": "sketch_project",
        "args": {
            "sketch": "$k7",
            "kind": "isoparametric",
            "of": "$cyl",
            "faces": {"type": "cylinder", "count": 1},
            "direction": "V",
            "count": 3,
        },
        "contains": ["V curve"],
    },
    {
        "tool": "create_curve_sketch",
        "save": "k8",
        "args": {"plane": "XZ", "curves": [{"line": [40, 30, 80, 40]}]},
    },
    {
        "tool": "create_curve_sketch",
        "save": "k9",
        "args": {"plane": "XY", "offset": 60, "curves": [{"circle": [60, 0, 3]}]},
    },
    {
        "tool": "sketch_project",
        "args": {
            "sketch": "$k9", "kind": "intersection_curve", "curves": [0],
            "with_sketch": "$k8", "with_curves": [0],
        },
        "contains": ["1 3D curve where they meet"],
    },
    {
        "tool": "sketch_project",
        "args": {
            "sketch": "$k9", "kind": "intersection_curve", "curves": [0],
            "of": "$cyl", "faces": {"normal": [0, 0, 1], "count": 1},
        },
        "contains": ["3D curve"],
    },
    {
        "tool": "sketch_project",
        "args": {"sketch": "$k9", "kind": "spun_profile", "of": "$cyl", "axis": "H"},
        "contains": ["curves of the outline"],
    },
    {
        "tool": "sketch_project",
        "args": {"sketch": "$k9", "kind": "spun_profile", "of": "$cyl", "axis": "Z_Axis"},
        "expect": "error",
        "contains": ["does not run along the sketch plane"],
    },
    {
        "tool": "sketch_project",
        "args": {"sketch": "$k6", "kind": "project"},
        "expect": "error",
        "contains": ["needs edges, faces or body"],
    },
]


#: what an AI app asked for when it built assemblies (hunt-reports/ai-assembly.md, "Wishes")
WISHES = [
    {"tool": "new_design", "args": {"name": "Gear pair"}},
    {
        "tool": "gear",
        "save": "wheel",
        "args": {"module": 2, "teeth": 24, "hole": 6, "thickness": 8, "backlash": 0.05},
    },
    {
        "tool": "gear",
        "save": "pinion",
        "args": {
            "module": 2,
            "teeth": 12,
            "hole": 6,
            "thickness": 5,
            "backlash": 0.05,
            "x": 36,
            "rotation": 15,
            "offset": 1.5,
        },
        "contains": ["from (22.33, -13.67, 1.5)", "beside it along X turned 15 degrees"],
    },
    {"tool": "interference", "args": {}, "contains": ["No bodies overlap"]},
    {
        "tool": "edit_step",
        "args": {"step": "$pinion", "set": {"rotation": 0}},
    },
    {"tool": "interference", "args": {}, "contains": ["1 pair(s) overlap"]},
    {"tool": "list_tools", "args": {"goal": "set joint limits"}, "contains": ["first: edit_joint"]},
    {
        "tool": "get_help",
        "args": {"topic": "assemblies"},
        "contains": ["design coordinates", "edit_joint", "component of its own"],
    },
    {
        "tool": "plan_approach",
        "args": {"request": "build a toggle clamp with a handle and two links, and a drawing of it"},
        "contains": ["an assembly whose parts move together", "new_component", "create_drawing"],
    },
    {
        "tool": "plan_approach",
        "args": {"request": "two-stage gear reduction 9:1 in a housing, with a drawing"},
        "contains": ["an assembly whose parts move together", "gear", "create_drawing"],
    },
]

SESSION = ASSEMBLY + INSERT + ANALYSIS + SKETCH + CAM


def main():
    """Run these calls alone, with the runner's machinery."""
    import platform
    import tempfile

    import FreeCAD as App

    from Fission180Tests.headless import runner

    out_dir = os.environ.get("FISSION180_HEADLESS_OUT") or App.getUserAppDataDir()
    os.makedirs(out_dir, exist_ok=True)
    folder = tempfile.mkdtemp(prefix="fission180-design-tools-")
    prepare(folder)
    run = runner.Run(folder)
    runner.run_session(run, SESSION, os.environ.get("FISSION180_HEADLESS_FILTER", ""))
    report = {
        "freecad": ".".join(App.Version()[:3]),
        "platform": platform.platform(),
        "folder": folder,
        "results": run.results,
        "missing": [],
        "tools_called": len(run.called),
    }
    report["passed"] = all(r["status"] == "pass" for r in run.results)
    for r in run.results:
        App.Console.PrintMessage(
            "[Fission 180] design-tools %s %s %.2fs %s\n"
            % (r["status"].upper(), r["label"], r["seconds"], "; ".join(r["problems"])[:900])
        )
    with open(os.path.join(out_dir, "design-tools-report.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    App.Console.PrintMessage(
        "[Fission 180] design-tools summary: %d calls, %d failed\n"
        % (len(run.results), len([r for r in run.results if r["status"] != "pass"]))
    )
    return report
