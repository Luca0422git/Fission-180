# SPDX-License-Identifier: LGPL-2.1-or-later
"""The made-up designs in the pictures of the GitHub page (README.md): each is built step by step with Fission 180's
own tools (fission180/ai: the same code as the dialogs), in the window by readme_shots.py or without one.

    gearbox         a planetary gearbox: housing, ring gear, sun, three planets, carrier, clear cover, screws
    bracket         a wall bracket with ribs, bored and bolted: for the study and the drawing
    plate           a bearing plate with pockets: for the milling
    fan_controller  a small two-layer circuit board
    lever_sketch    a sketch with its dimensions
"""

import json
import math
import re


class Refused(Exception):
    """A tool said no (its words)."""


class Tools:
    """The design tools, called by name. call: (name, arguments) -> {text, is_error}."""

    def __init__(self, call):
        self._call = call
        self.parts = {}  # name of a component -> its id

    def __call__(self, name, /, **args):
        answer = self._call(name, args)
        if answer["is_error"] and "name what you made first" in answer["text"]:  # (the copies of a screw)
            for k, body in enumerate(re.findall(r"\(a body, id (\w+)\)", answer["text"])):
                self._call("rename", {"target": body, "name": "Screw %d" % (k + 2)})
            answer = self._call(name, args)
        if answer["is_error"]:
            raise Refused("%s %s: %s" % (name, json.dumps(args)[:300], " ".join(answer["text"].split())[:900]))
        return answer["text"]

    def made(self, name, /, **args):
        """... and the id of the step it made."""
        text = self(name, **args)
        found = re.search(r"Its id is '([^']+)'", text) or re.search(r"\bid[: ]+'?([A-Za-z_]\w*)", text)
        if not found:
            raise Refused("%s gave no id: %s" % (name, text[:300]))
        return found.group(1)

    def component(self, name):
        self.parts[name] = self.made("new_component", label=name)


# colours: the housing in Fission's blue, steel, brass, dark anodised aluminium
BLUE = [0.05, 0.36, 0.72]
STEEL = [0.70, 0.73, 0.77]
BRASS = [0.90, 0.62, 0.18]
DARK = [0.10, 0.11, 0.13]
LIGHT = [0.86, 0.88, 0.90]

MODULE, SUN, PLANET, RING = 1.5, 18, 18, 54
AWAY = MODULE * (SUN + PLANET) / 2.0  # from the middle of the sun to the middle of a planet
TOP = {"type": "plane", "normal": [0, 0, 1], "count": 1}


def _circle(x, y, r):
    return {"circle": [round(x, 4), round(y, 4), r]}


def _round(n, r, start=0.0):
    return [(r * math.cos(math.radians(start + 360.0 * k / n)), r * math.sin(math.radians(start + 360.0 * k / n)))
            for k in range(n)]


def housing(t):
    """A square flange, a round body with six screw bosses, bored in two steps."""
    t.component("Housing")
    s = t.made("create_sketch", plane="XY", geometry=[{"center_rect": [0, 0, 116, 116]}], name="Flange outline")
    t("extrude", profile=s, distance=9, operation="new_body", name="Housing")
    t("fillet", edges={"type": "line", "parallel": [0, 0, 1], "all": True, "count": 4}, radius=14)
    s = t.made("create_sketch", plane="XY", offset=9, geometry=[_circle(0, 0, 53)], name="Body outline")
    t("extrude", profile=s, distance=27, operation="join")
    s = t.made("create_sketch", plane="XY", offset=9, geometry=[_circle(x, y, 7) for x, y in _round(6, 52)],
               name="Screw bosses")
    t("extrude", profile=s, distance=27, operation="join")
    s = t.made("create_sketch", plane="XY", offset=36, geometry=[_circle(0, 0, 47)], name="Ring gear seat")
    t("extrude", profile=s, distance=20, operation="cut", flip=True)
    s = t.made("create_sketch", plane="XY", offset=16, geometry=[_circle(0, 0, 40)], name="Carrier space")
    t("extrude", profile=s, distance=10, operation="cut", flip=True)
    s = t.made("create_sketch", plane="XY", offset=6, geometry=[_circle(0, 0, 13)], name="Shaft hole")
    t("extrude", profile=s, distance=10, operation="cut", flip=True)
    s = t.made("create_sketch", plane="XY", offset=9, geometry=[_circle(x, y, 3) for x, y in _round(4, 66, 45)],
               name="Mounting holes")
    t("hole", sketch=s, diameter=6.6, through_all=True, counterbore={"diameter": 11, "depth": 5})
    s = t.made("create_sketch", plane="XY", offset=36, geometry=[_circle(x, y, 2) for x, y in _round(6, 53)],
               name="Cover screws")
    t("hole", sketch=s, diameter=4.2, depth=16)
    t("fillet", edges={"type": "circle", "radius": 53, "at": {"axis": "z", "value": 9}, "all": True}, radius=3)
    t("appearance", color=BLUE, shininess=0.7)


def gears(t):
    """Ring gear, sun and three planets, their teeth in each other (a planet's gap faces the sun's tooth)."""
    t.component("Ring gear")
    t("gear", type="internal", module=MODULE, teeth=RING, rim=94 / 2.0 - MODULE * (RING / 2.0 + 1.25), thickness=20,
      offset=16, backlash=0.1, operation="new_body", name="Ring gear")
    t("appearance", color=STEEL, shininess=0.8)
    t.component("Sun gear")
    t("gear", type="spur", module=MODULE, teeth=SUN, thickness=18, offset=17, backlash=0.1, hole=0,
      operation="new_body", name="Sun gear")
    s = t.made("create_sketch", plane="XY", offset=33, geometry=[_circle(0, 0, 9)], name="Collar")
    t("extrude", profile=s, distance=5, operation="join")
    s = t.made("create_sketch", plane="XY", offset=37, geometry=[_circle(0, 0, 6)], name="Input shaft")
    t("extrude", profile=s, distance=23, operation="join")
    t("chamfer", edges={"type": "circle", "radius": 6, "at": {"axis": "z", "value": "max"}, "count": 1}, distance=1)
    t("appearance", color=LIGHT, shininess=0.9)
    for k, (x, y) in enumerate(_round(3, AWAY)):
        t.component("Planet %d" % (k + 1))
        t("gear", type="spur", module=MODULE, teeth=PLANET, thickness=16, offset=18, x=x, y=y, hole=16,
          rotation=180.0 / PLANET + 120.0 * k, backlash=0.1, operation="new_body", name="Planet %d" % (k + 1))
        t("appearance", color=BRASS, shininess=0.8)
        bearing(t, x, y)


def carrier(t):
    """The plate that holds the planets, with a pin for each and the shaft that goes out."""
    t.component("Carrier")
    s = t.made("create_sketch", plane="XY", offset=8, geometry=[_circle(0, 0, 38)], name="Plate")
    t("extrude", profile=s, distance=7, operation="new_body", name="Carrier")
    s = t.made("create_sketch", plane="XY", offset=15, geometry=[_circle(x, y, 7) for x, y in _round(3, AWAY)],
               name="Shoulders")
    t("extrude", profile=s, distance=2.5, operation="join")
    s = t.made("create_sketch", plane="XY", offset=17.5, geometry=[_circle(x, y, 4) for x, y in _round(3, AWAY)],
               name="Pins")
    t("extrude", profile=s, distance=17.5, operation="join")
    s = t.made("create_sketch", plane="XY", offset=8, geometry=[_circle(0, 0, 11)], name="Output shaft")
    t("extrude", profile=s, distance=22, operation="join", flip=True)
    t("appearance", color=DARK, shininess=0.6)


def bearing(t, x, y):
    """A ball bearing in a planet (8 x 16 x 5 mm), its bodies in the planet's component."""
    for name, big, small, low, high, look in (("Outer race", 8, 6.5, 28, 5, (STEEL, 0.9)),
                                              ("Inner race", 5.4, 4, 28, 5, (STEEL, 0.9)),
                                              ("Seal", 6.5, 5.4, 28.8, 3.4, (DARK, 0.3))):
        s = t.made("create_sketch", plane="XY", offset=low, geometry=[_circle(x, y, big), _circle(x, y, small)],
                   name=name + " outline")
        t("extrude", profile=s, distance=high, operation="new_body", name=name)
        t("appearance", color=look[0], shininess=look[1])


def cover(t):
    """A clear cover, held by six screws."""
    t.component("Cover")
    s = t.made("create_sketch", plane="XY", offset=36.1, geometry=[_circle(0, 0, 53)], name="Cover outline")
    t("extrude", profile=s, distance=5, operation="new_body", name="Cover")
    s = t.made("create_sketch", plane="XY", offset=36.1, geometry=[_circle(x, y, 7) for x, y in _round(6, 52)],
               name="Ears")
    t("extrude", profile=s, distance=5, operation="join")
    s = t.made("create_sketch", plane="XY", offset=41.1, geometry=[_circle(0, 0, 10)], name="Shaft opening")
    t("extrude", profile=s, distance=5, operation="cut", flip=True)
    s = t.made("create_sketch", plane="XY", offset=41.1, geometry=[_circle(x, y, 2) for x, y in _round(6, 53)],
               name="Screw holes")
    t("hole", sketch=s, diameter=5.5, through_all=True)
    t("appearance", color=[0.75, 0.88, 0.95], shininess=1.0, transparency=0.75)
    x, y = _round(6, 53)[0]
    screw = t.made("insert_hardware", standard="iso4762", size="5", length=16, similar=True, edge={
        "type": "circle", "radius": 2.75, "at": {"axis": "z", "value": "max"}, "near": [x, y, 41.1], "count": 1})
    t("appearance", body=screw, look="steel_satin")  # (as its five copies)


def motion(t):
    """Everything turns as in the real thing: the sun drives the planets, they walk round in the ring gear and take
    the carrier along, four times slower."""
    def turning(name, on, z, r, x=0.0, y=0.0):
        rim = {"type": "circle", "radius": r, "at": {"axis": "z", "value": z}, "near": [x + r, y, z], "count": 1}
        return t.made("as_built_joint", type="revolute", components=[t.parts[name], t.parts[on]],
                      position={"component": t.parts[name], "edge": rim, "snap": "centre"})

    t("ground", component=t.parts["Housing"])
    t("as_built_joint", type="rigid", components=[t.parts["Ring gear"], t.parts["Housing"]])
    if "Cover" in t.parts:
        t("as_built_joint", type="rigid", components=[t.parts["Cover"], t.parts["Housing"]])
    sun = turning("Sun gear", "Housing", 60, 5)
    plate = turning("Carrier", "Housing", 15, 38)
    t("motion_link", joints=[sun, plate], values=[360, 360.0 * SUN / (SUN + RING)])
    for k, (x, y) in enumerate(_round(3, AWAY)):
        planet = turning("Planet %d" % (k + 1), "Carrier", 34, 8, x, y)
        t("motion_link", joints=[sun, planet], values=[360, -360.0 * RING / (SUN + RING) * SUN / PLANET])
    t.sun = sun


def turn(t, angle):
    """Turn the input shaft."""
    return t("drive_joint", joint=t.sun, angle=angle)


PARTS = (("housing", housing), ("carrier", carrier), ("gears", gears), ("cover", cover))


def gearbox(t, parts=("housing", "carrier", "gears", "cover")):
    t("new_design", name="Planetary Gearbox")
    for name, make in PARTS:
        if name in parts:
            make(t)


CORNER = 100  # the board's lower left corner


def fan_controller(t):
    """A Wi-Fi fan controller: a USB-C supply, a regulator, a radio module and three switched outputs."""
    t("new_design", name="Fan Controller")
    t("electronics_design", action="new", name="Fan Controller", layers=2)
    r, c = "Resistor 0603", "Capacitor 0603"
    ops = [
        {"do": "place", "part": "USB-C receptacle", "ref": "J1", "nets": {
            "A4": "+5V", "A9": "+5V", "B4": "+5V", "B9": "+5V", "A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND",
            "SH": "GND", "A5": "CC1", "B5": "CC2"}},
        {"do": "place", "part": r, "ref": "R1", "value": "5.1k", "nets": {"1": "CC1", "2": "GND"}},
        {"do": "place", "part": r, "ref": "R2", "value": "5.1k", "nets": {"1": "CC2", "2": "GND"}},
        {"do": "place", "part": "AMS1117-3.3", "ref": "U1", "nets": {"IN": "+5V", "OUT": "+3V3", "GND": "GND"}},
        {"do": "place", "part": "Capacitor 0805", "ref": "C1", "value": "10u", "nets": {"1": "+5V", "2": "GND"}},
        {"do": "place", "part": "Capacitor 0805", "ref": "C2", "value": "22u", "nets": {"1": "+3V3", "2": "GND"}},
        {"do": "place", "part": "ESP32-WROOM-32E", "ref": "U2", "nets": {
            "3V3": "+3V3", "GND": "GND", "EN": "EN", "IO0/BOOT": "BOOT", "IO2": "STATUS", "IO25": "PWM1", "IO26": "PWM2",
            "IO27": "PWM3", "IO21": "SDA", "IO22": "SCL"}},
        {"do": "place", "part": c, "ref": "C3", "value": "100n", "nets": {"1": "+3V3", "2": "GND"}},
        {"do": "place", "part": r, "ref": "R3", "value": "10k", "nets": {"1": "+3V3", "2": "EN"}},
        {"do": "place", "part": c, "ref": "C4", "value": "1u", "nets": {"1": "EN", "2": "GND"}},
        {"do": "place", "part": "Push button 6 x 6 mm SMD", "ref": "SW1", "value": "Reset", "nets": {"1": "EN", "2": "GND"}},
        {"do": "place", "part": "Push button 6 x 6 mm SMD", "ref": "SW2", "value": "Boot", "nets": {"1": "BOOT", "2": "GND"}},
        {"do": "place", "part": r, "ref": "R4", "value": "1k", "nets": {"1": "STATUS", "2": "LED"}},
        {"do": "place", "part": "LED 0603", "ref": "D1", "value": "Green", "nets": {"A": "LED", "K": "GND"}},
        {"do": "place", "part": "Pin header 1x04", "ref": "J2", "value": "Sensors",
         "nets": {"1": "+3V3", "2": "SDA", "3": "SCL", "4": "GND"}},
    ]
    for k in (1, 2, 3):
        ops += [
            {"do": "place", "part": r, "ref": "R%d" % (3 + 2 * k), "value": "100", "nets": {"1": "PWM%d" % k, "2": "GATE%d" % k}},
            {"do": "place", "part": r, "ref": "R%d" % (4 + 2 * k), "value": "100k", "nets": {"1": "GATE%d" % k, "2": "GND"}},
            {"do": "place", "part": "AO3400A", "ref": "Q%d" % k, "nets": {"G": "GATE%d" % k, "S": "GND", "D": "OUT%d" % k}},
            {"do": "place", "part": "Screw terminal 2", "ref": "J%d" % (k + 2), "value": "Fan %d" % k,
             "nets": {"1": "+5V", "2": "OUT%d" % k}},
        ]
    ops += [{"do": "place", "part": "Power flag", "nets": {"1": net}} for net in ("+5V", "GND")]
    ops.append({"do": "no_connect", "refs": ["U2", "J1"]})
    t("electronics_schematic", ops=ops)
    places = {"U2": (17, 40.6, 0), "J1": (17, 3.6, 0), "R1": (9.5, 9, 90), "R2": (24.5, 9, 90), "U1": (35, 9.5, 0),
              "C1": (35, 15, 0), "C2": (42.5, 9.5, 90), "C3": (30, 44, 90), "R3": (4.0, 40, 90), "C4": (4.0, 35, 90),
              "SW1": (9, 20, 0), "SW2": (25, 20, 0), "R4": (35, 28, 0), "D1": (40, 28, 0), "J2": (39, 50.5, 90)}
    for k in (1, 2, 3):
        y = 14.5 + 13.0 * (k - 1)
        places.update({"J%d" % (k + 2): (64.6, y, 90), "Q%d" % k: (52, y, 0), "R%d" % (3 + 2 * k): (46.5, y + 2.5, 0),
                       "R%d" % (4 + 2 * k): (46.5, y - 1.5, 0)})
    ops = [{"do": "outline", "size": [72, 55], "at": [CORNER, CORNER], "radius": 3}]
    ops += [{"do": "hole", "at": [CORNER + a, CORNER + b], "diameter": 3.2} for a, b in ([3.5, 3.5], [68.5, 3.5], [68.5, 51.5], [53, 51.5])]
    ops += [{"do": "place", "refs": [ref], "at": [CORNER + x, CORNER + y], "angle": a} for ref, (x, y, a) in places.items()]
    t("electronics_board", ops=ops)
    t("electronics_board", ops=[{"do": "autoroute"}])
    t("electronics_board", ops=[{"do": "pour", "net": "GND", "layers": ["F.Cu", "B.Cu"]}])


def bracket(t):
    """A wall bracket: a plate with four holes, an arm with a bored eye, two ribs."""
    t("new_design", name="Wall Bracket")
    s = t.made("create_sketch", plane="XZ", geometry=[{"center_rect": [0, 0, 70, 96]}], name="Wall plate")
    t("extrude", profile=s, distance=10, operation="new_body", name="Bracket")
    t("fillet", edges={"type": "line", "parallel": [0, 1, 0], "all": True, "count": 4}, radius=10)
    s = t.made("create_sketch", plane="XY", offset=-8, name="Arm outline",
               geometry=[{"polyline": [[-20, 1], [20, 1], [15, -75], [-15, -75]]}])
    t("extrude", profile=s, distance=16, operation="join")
    s = t.made("create_sketch", plane="XY", offset=-15, geometry=[_circle(0, -78, 21)], name="Eye outline")
    t("extrude", profile=s, distance=30, operation="join")
    for name, z in (("Upper rib", 1), ("Lower rib", -1)):
        s = t.made("create_sketch", plane="YZ", name=name, geometry=[
            {"polyline": [[1, 40 * z], [1, 7 * z], [-56, 7 * z], [-56, 9 * z], [0, 40 * z]]}])
        t("extrude", profile=s, distance=9, direction="symmetric", operation="join")
    t("fillet", edges={"any_of": [{"type": "line", "near": [a * 4.5, -28, b * 8], "count": 1}
                                  for a in (1, -1) for b in (1, -1)]}, radius=3)  # ribs and arm
    round_plate = [(a * 4.5, 0, b * 28) for a in (1, -1) for b in (1, -1)]
    round_plate += [(a * 14, 0, b * 8) for a in (1, -1) for b in (1, -1)] + [(a * 20, 0, 0) for a in (1, -1)]
    t("fillet", edges={"any_of": [{"type": "line", "near": [x, y, z], "count": 1} for x, y, z in round_plate]},
      radius=3)
    s = t.made("create_sketch", plane="XY", offset=15, geometry=[_circle(0, -78, 5)], name="Bore")
    t("hole", sketch=s, diameter=24, through_all=True)
    s = t.made("create_sketch", plane="XZ", name="Wall holes",
               geometry=[_circle(x, z, 3) for x in (-24, 24) for z in (-37, 37)])
    t("hole", sketch=s, diameter=6.6, through_all=True, counterbore={"diameter": 11, "depth": 4})
    t("appearance", color=[0.72, 0.75, 0.79], shininess=0.8)


def study(t):
    """The bracket screwed to a wall, 2,500 N hanging on its eye."""
    t("physical_material", material="aluminium_6061")
    t("create_study", type="static_stress", label="2,500 N on the eye")
    t("add_constraint", kind="fixed", on=[{"face": {"type": "plane", "normal": [0, 1, 0], "count": 1}}])
    t("add_load", kind="force", on=[{"face": {"type": "plane", "normal": [0, 0, 1], "at": {"axis": "z", "value": 15}, "count": 1}}],
      magnitude=2500, direction="vector", vector=[0, 0, -1])
    t("local_mesh_control", size=1.6, on=[{"face": {"type": "cylinder", "radius": 3, "all": True}}])
    t("local_mesh_control", size=2.2, on=[{"face": {"type": "cylinder", "radius": r, "count": 1}} for r in (12, 21)])


def plate(t):
    """A bearing plate to mill: a stepped bore, two pockets, six holes."""
    t("new_design", name="Bearing Plate")
    s = t.made("create_sketch", plane="XY", geometry=[{"center_rect": [0, 0, 132, 84]}], name="Plate outline")
    t("extrude", profile=s, distance=14, operation="new_body", name="Bearing plate")
    t("fillet", edges={"type": "line", "parallel": [0, 0, 1], "all": True, "count": 4}, radius=12)
    s = t.made("create_sketch", plane="XY", offset=14, name="Pockets",
               geometry=[{"center_rect": [-46, 0, 24, 46]}, {"center_rect": [46, 0, 24, 46]}])
    t("extrude", profile=s, distance=9, operation="cut", flip=True)
    t("fillet", edges={"type": "line", "parallel": [0, 0, 1], "at": {"axis": "z", "value": 9.5}, "all": True, "count": 8},
      radius=6)
    s = t.made("create_sketch", plane="XY", offset=14, geometry=[_circle(0, 0, 27)], name="Bearing seat")
    t("extrude", profile=s, distance=7, operation="cut", flip=True)
    s = t.made("create_sketch", plane="XY", offset=7, geometry=[_circle(0, 0, 17)], name="Shaft opening")
    t("extrude", profile=s, distance=10, operation="cut", flip=True)
    s = t.made("create_sketch", plane="XY", offset=14, name="Screw holes",
               geometry=[_circle(x, y, 3) for x in (-54, 0, 54) for y in (-34, 34)])
    t("hole", sketch=s, diameter=6.6, through_all=True)
    t("physical_material", material="aluminium_6061")
    t("appearance", color=[0.80, 0.82, 0.85], shininess=0.9)


def plate_drawing(t):
    """The plate on paper: from above, cut through the middle, and as a picture."""
    import re

    def view(name, **args):
        said = t(name, **args)
        return (re.search(r"View '[^']*' \(id '(\w+)'\)", said) or re.search(r"views (\w+)", said)).group(1)

    top = view("create_drawing", sheet="A3", base_view="Top", at=[128, 200], scale=1.0, style="Visible Edges", projected=[],
               label="Bearing plate")
    cut = view("add_drawing_view", kind="section", parent=top, line=[[-74, 0], [74, 0]], at=[128, 98], label="A")
    view("add_drawing_view", kind="base", orientation="Home", at=[322, 192], scale=1.0, style="Shaded")
    line = lambda x, y: {"kind": "line", "near": [x, y]}
    hole = lambda x, y, r=3.3: {"kind": "circle", "near": [x, y], "radius": r}
    size = lambda on, picks, at, **more: t("add_drawing_dimension", view=on, picks=picks, at=at, **more)
    t("add_drawing_annotation", kind="center_marks", view=top)
    size(top, [line(-66, 0), line(66, 0)], [128, 275])
    size(top, [hole(-54, 34), hole(54, 34)], [128, 262])
    size(top, [line(0, -42), line(0, 42)], [36, 200])
    size(top, [hole(-54, -34), hole(-54, 34)], [48, 200])
    size(top, [hole(0, 0, 27)], [92, 147], type="diameter")
    size(top, [hole(0, 0, 17)], [150, 147], type="diameter")
    size(top, [line(34, 0), line(58, 0)], [174, 142])
    size(top, [line(46, -23), line(46, 23)], [214, 200])
    t("add_drawing_annotation", kind="hole_note", view=top, pick=hole(54, 34), at=[212, 258])
    size(cut, [line(0, -7), line(-20, 7)], [44, 98])
    size(cut, [line(46, 2), line(61, -7)], [206, 98])


def milling(t):
    """The plate's machining: face, pockets, seat, bore, holes, outline."""
    t("cam_setup", stock={"mode": "relative", "side": 4, "top": 1, "bottom": 0}, wcs={"origin": "stock_point", "box_point": [-1, -1, 1]},
      label="Top side")
    level = lambda z: {"type": "plane", "normal": [0, 0, 1], "at": {"axis": "z", "value": z}, "count": 1}
    t("cam_operation", kind="face", tool={"type": "flat", "diameter": 20})
    for x in (-46, 46):
        t("cam_operation", kind="pocket2d", faces={"type": "plane", "normal": [0, 0, 1], "near": [x, 0, 5], "count": 1},
          tool={"type": "flat", "diameter": 8})
    t("cam_operation", kind="pocket2d", faces=level(7), tool={"type": "flat", "diameter": 8})
    t("cam_operation", kind="circular", faces={"type": "cylinder", "radius": 17, "count": 1}, tool={"type": "flat", "diameter": 8})
    t("cam_operation", kind="drill", faces={"type": "cylinder", "radius": 3.3, "all": True}, tool={"type": "drill", "diameter": 6.6})
    t("cam_operation", kind="contour2d", faces={"type": "plane", "normal": [0, 0, -1], "count": 1}, tool={"type": "flat", "diameter": 8},
      options={"passes": {"multiple_depths": True, "stepdown": 5}, "geometry": {"tabs": {"on": True, "positioning": "count", "count": 4}}})
    return t("cam_simulate")


def lever_sketch(t):
    """A lever's outline: two round ends with their bores, straight sides that touch both, a curved slot; every size
    a dimension. -> the sketch"""
    import FreeCAD as App
    import Part
    import Sketcher

    t("new_design", name="Lever")
    name = t.made("create_sketch", plane="XY", geometry=[_circle(0, 0, 13)], name="Lever outline")
    sk = App.ActiveDocument.getObject(name)
    sk.deleteAllGeometry()
    for k in reversed(range(sk.ConstraintCount)):
        sk.delConstraint(k)
    v, up = App.Vector, App.Vector(0, 0, 1)
    far, big, small = 96.0, 27.0, 14.0
    lean = math.acos((big - small) / far)  # where the sides touch the two ends
    touch = [v(c + r * math.cos(a), r * math.sin(a), 0)
             for c, r, a in ((0, big, lean), (far, small, lean), (0, big, -lean), (far, small, -lean))]
    around = [v(0, 0, 0), v(far, 0, 0)]
    arc = lambda middle, r, a, b: Part.ArcOfCircle(Part.Circle(middle, up, r), a, b)
    sk.addGeometry([
        arc(around[0], big, lean, 2 * math.pi - lean), arc(around[1], small, -lean, lean),  # 0 1
        Part.LineSegment(touch[0], touch[1]), Part.LineSegment(touch[2], touch[3]),  # 2 3
        Part.Circle(around[0], up, 13), Part.Circle(around[1], up, 6),  # 4 5
        Part.LineSegment(v(40, 5, 0), v(66, 5, 0)), Part.LineSegment(v(40, -5, 0), v(66, -5, 0)),  # 6 7
        arc(v(40, 0, 0), 5, math.pi / 2, 1.5 * math.pi), arc(v(66, 0, 0), 5, -math.pi / 2, math.pi / 2),  # 8 9
    ], False)
    c = Sketcher.Constraint
    sk.addConstraint([
        c("Tangent", 0, 1, 2, 1), c("Tangent", 0, 2, 3, 1), c("Tangent", 1, 2, 2, 2), c("Tangent", 1, 1, 3, 2),
        c("Coincident", 0, 3, -1, 1), c("Coincident", 4, 3, 0, 3), c("Coincident", 5, 3, 1, 3),
        c("PointOnObject", 1, 3, -1),
        c("Tangent", 8, 1, 6, 1), c("Tangent", 8, 2, 7, 1), c("Tangent", 9, 2, 6, 2), c("Tangent", 9, 1, 7, 2),
        c("Equal", 8, 9),
        c("PointOnObject", 8, 3, -1), c("PointOnObject", 9, 3, -1),
    ])
    sizes = [(c("DistanceX", 0, 3, 1, 3, far), -44, 0), (c("DistanceX", 0, 3, 8, 3, 40.0), 40, 0),
             (c("DistanceX", 8, 3, 9, 3, 26.0), 40, 0), (c("Radius", 0, big), 8, 2.45), (c("Radius", 1, small), 9, 0.8),
             (c("Diameter", 4, 26.0), -7, 0.6), (c("Diameter", 5, 12.0), 16, -0.75), (c("Radius", 9, 5.0), 15, -1.0)]
    for size, _away, _turn in sizes:
        sk.addConstraint(size)
    App.ActiveDocument.recompute()
    first = sk.ConstraintCount - len(sizes)
    for k, (_size, away, turn) in enumerate(sizes):
        for call, value in ((sk.setLabelDistance, away), (sk.setLabelPosition, turn)):
            try:
                call(first + k, value)
            except Exception:  # (a kind that has no such thing)
                pass
    return sk
