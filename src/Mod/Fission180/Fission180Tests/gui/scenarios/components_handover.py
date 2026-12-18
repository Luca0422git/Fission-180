# SPDX-License-Identifier: LGPL-2.1-or-later
"""An original component deleted in the browser while occurrences of it remain: the
occurrence that takes over keeps the whole component (Fusion keeps a component, whole, while
one occurrence remains; fission180/handover.py). Only real input for the deletes, Undo,
Redo.

Set-up (code): a Bracket designed here (a sketch, a Pad, a Cut; a description), two
occurrences of it ("Bracket:2" at x 40, "Bracket:3" at x 80); a plate with three holes and an
M3 screw put in by Hardware in all three (one part, "...:2", ":3"), a washer under every head.

A  The Bracket row clicked in the browser, Delete: "Bracket" stands at x 40 with the sketch,
   the Pad and the Cut (in the timeline too), its description; "Bracket:3" repeats it. A
   change of the Pad (code) shows in both.
B  Undo: the original back where it was, the copies linked to it again. Redo: taken
   over again.
C  The first screw's row, Delete: the second screw takes over the Hardware step (in the
   timeline), the two screws left stay out for their washers.
D  Saved, closed and opened again: all of it as it was.
E  Another design (code): a Bracket made from a body with a Rectangular Pattern of two
   copies (x 30, 60), a decal on its top, a drawing with a view of it and one of a copy.
   The Bracket row, Delete: the first copy takes the component over and leaves the pattern,
   the pattern keeps repeating it (its other copy where it was, nothing red), the decal is
   on the moved-in body, both views show what is left (none blank). The pattern's dialog
   (timeline double-click): its arrows and dots stand where the original stood, as the step
   builds it; Cancel. Undo: all as before.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as tl
from Fission180Tests.gui import vex_steps as vx

V = App.Vector
S = {}


def doc():
    return App.ActiveDocument


def obj(name):
    return doc().getObject(name) if name else None


def features(part):
    from fission180 import components

    if part is None:
        return []
    out = []
    for body in components.bodies_in(part.Document, part, recursive=True):
        out.append((body.Label, [o.TypeId for o in body.Group if o.TypeId != "App::Origin"]))
    return sorted(out)


def gbox(part):
    from fission180 import components

    box = None
    for body in components.bodies_in(part.Document, part, recursive=True):
        shape = body.Shape.copy()
        parent = body.getParentGeoFeatureGroup()
        if parent is not None:
            shape.transformShape(parent.getGlobalPlacement().toMatrix())
        if box is None:
            box = shape.BoundBox
        else:
            box.add(shape.BoundBox)
    return [round(v, 4) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)]


def broken():
    return [o.Label for o in doc().Objects if "Invalid" in o.State or "Error" in o.State]


def delete_row(label):
    from Fission180Tests.gui import widget_input as w

    h.check("the %s row is in the browser" % label, tl.click_row(label))
    w.key(tl.tree(), QtCore.Qt.Key_Delete)


# -- set-up ---------------------------------------------------------------------------------------
def setup():
    import Part
    import Sketcher

    from fission180 import components, hardware, hardware_place, instances

    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("HandOver")
    d.openTransaction("Set-up")
    bracket = components.new_component(d, "Bracket", None)
    bracket.Label2 = "A bracket for the test"
    body = components.new_body_in(d, bracket, label="Body1")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
    sketch.MapMode = "FlatFace"
    pts = [V(0, 0, 0), V(20, 0, 0), V(20, 10, 0), V(0, 10, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    for i in range(4):
        sketch.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 10
    cut = body.newObject("PartDesign::SubtractiveBox", "Cut")
    cut.Length, cut.Width, cut.Height = 5, 5, 10
    d.recompute()
    copies = [
        instances.make_instance(bracket, placement=App.Placement(V(x, 0, 0), App.Rotation()))
        for x in (40, 80)
    ]
    plate = d.addObject("PartDesign::Body", "Plate")
    shape = Part.makeBox(60, 20, 5, V(0, 40, 0))
    for x in (10, 30, 50):
        shape = shape.cut(Part.makeCylinder(1.7, 5, V(x, 50, 0)))
    source = d.addObject("Part::Feature", "PlateShape")
    source.Shape = shape
    base = plate.newObject("PartDesign::FeatureBase", "BaseFeature")
    base.BaseFeature = source
    d.recompute()
    rim = None
    for i, edge in enumerate(base.Shape.Edges):
        curve = getattr(edge, "Curve", None)
        if curve is not None and curve.TypeId == "Part::GeomCircle":
            if (V(curve.Center) - V(10, 50, 5)).Length < 1e-6:
                rim = "Edge%d" % (i + 1)
    pick = (base, rim, V(10, 50, 5))
    place = hardware.spot(*pick)
    more = [(base, sub, c) for sub, c in hardware_place.similar(base, place)]
    options = hardware.fit_to_place({"standard": "iso4762", "length": 12}, place)
    screw = hardware.make(d, pick, options, more=more)
    d.recompute()
    hardware.join(screw)
    wplace = hardware.spot(screw, "Face1", None, stack="head")
    woptions = hardware.fit_to_place({"standard": "iso7089"}, wplace)
    washer = hardware.make(
        d,
        (screw, "Face1", V(wplace["center"])),
        woptions,
        more=hardware_place.similar_screws(screw, wplace),
    )
    d.recompute()
    hardware.join(washer)
    d.commitTransaction()
    d.recompute()
    source.ViewObject.Visibility = False
    S.update(
        bracket=bracket.Name,
        copies=[c.Name for c in copies],
        want=features(bracket),
        boxes=[gbox(p) for p in [bracket] + copies],
        screws=[p.Name for p in hardware.occurrences(screw)],
        screw_label=hardware.component_of(screw).Label,
    )
    S["screw_boxes"] = [gbox(obj(n)) for n in S["screws"]]
    h.view().viewIsometric()
    vx.fit()
    h.check(
        "set-up: the bracket, its two occurrences, three screws out for their washers",
        len(copies) == 2 and all(b[5] == 8.5 for b in S["screw_boxes"]),
        S["screw_boxes"],
    )


# -- A --------------------------------------------------------------------------------------------
def a_delete():
    delete_row("Bracket")


def a_taken_over():
    from fission180 import instances

    heir, other = obj(S["copies"][0]), obj(S["copies"][1])
    h.check("Delete: the original's object is gone", obj(S["bracket"]) is None)
    h.check(
        "the occurrence at x 40 is the Bracket now, not an occurrence",
        heir is not None and heir.Label == "Bracket" and not instances.is_instance(heir),
        heir and heir.Label,
    )
    h.check(
        "with the sketch, the Pad and the Cut",
        features(heir) == S["want"],
        (features(heir), S["want"]),
    )
    h.check("its description", heir is not None and heir.Label2 == "A bracket for the test")
    h.check("where it stood", heir is not None and gbox(heir) == S["boxes"][1], heir and gbox(heir))
    h.check(
        "Bracket:3 repeats it",
        other is not None and instances.source_of(other) is heir and gbox(other) == S["boxes"][2],
    )
    titles = ui.timeline_titles()
    h.check(
        "the timeline shows its sketch, its extrude and its cut",
        all(any(t.startswith(w) for t in titles) for w in ("Sketch 1", "Extrude 1", "Box 1")),
        titles,
    )
    h.check("nothing in error", not broken(), broken())
    h.shot("A-taken-over")
    vx.undo()


def a_undone():
    from fission180 import instances

    first = obj(S["bracket"])
    h.check(
        "Undo: the original back, with its features, where it was",
        first is not None and features(first) == S["want"] and gbox(first) == S["boxes"][0],
        first and (features(first), gbox(first)),
    )
    h.check(
        "the copies are its occurrences again",
        all(instances.source_of(obj(n)) is first for n in S["copies"])
        and obj(S["copies"][0]).Label == "Bracket:2",
    )
    vx.redo()


def a_redone():
    heir = obj(S["copies"][0])
    h.check(
        "Redo: taken over again",
        obj(S["bracket"]) is None and features(heir) == S["want"] and not broken(),
        features(heir),
    )
    S["timeline"] = ui.timeline_titles()


# -- C --------------------------------------------------------------------------------------------
def c_delete_screw():
    delete_row(S["screw_label"])


def c_screw_taken_over():
    from fission180 import hardware

    heir = obj(S["screws"][1])
    steps = [
        s for s in hardware.steps(doc()) if hardware.load_meta(s)["options"]["kind"] == "screw"
    ]
    h.check(
        "the second screw holds the Hardware step",
        len(steps) == 1 and heir is not None and hardware.component_of(steps[0]) is heir,
        [hardware.component_of(s).Label for s in steps],
    )
    h.check(
        "the two screws left stand where they stood, out for their washers",
        [gbox(obj(n)) for n in S["screws"][1:]] == S["screw_boxes"][1:],
        [gbox(obj(n)) for n in S["screws"][1:]],
    )
    h.check(
        "the timeline still has a Hardware step",
        any(t.startswith("Hardware") for t in ui.timeline_titles()),
        ui.timeline_titles(),
    )
    h.check("nothing in error", not broken(), broken())
    h.shot("C-screw")


# -- D --------------------------------------------------------------------------------------------
def d_save():
    S["path"] = os.path.join(tempfile.mkdtemp(prefix="fission180-handover-"), "handover.FCStd")
    S["before"] = (
        features(obj(S["copies"][0])),
        [gbox(obj(n)) for n in S["copies"] + S["screws"][1:]],
    )
    doc().saveAs(S["path"])
    App.closeDocument(doc().Name)


def d_reopen():
    App.openDocument(S["path"])
    QtWidgets.QApplication.processEvents()


def d_reopened():
    after = (
        features(obj(S["copies"][0])),
        [gbox(obj(n)) for n in S["copies"] + S["screws"][1:]],
    )
    h.check("opened again: as it was", after == S["before"], (after, S["before"]))
    h.check("opened again: nothing in error", not broken(), broken())


# -- E --------------------------------------------------------------------------------------------
PATTERN = [
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 20, 10]}]},
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": 5},
    {"op": "components_from_bodies", "id": "k1", "bodies": ["e1"], "label": "Bracket"},
    {
        "op": "component_pattern",
        "id": "p1",
        "component": "k1",
        "kind": "rectangular",
        "direction": "X",
        "quantity": 3,
        "distance": 30,
        "distribution": "spacing",
    },
]


def _png(path):
    import struct
    import zlib

    raw = b"".join(b"\x00" + b"\xff\x00\x00\xff" * 4 for _ in range(4))

    def chunk(tag, data):
        body = tag + data
        return (
            struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
        )

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 6, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw)))
        f.write(chunk(b"IEND", b""))
    return path


def e_setup():
    from fission180 import component_pattern, components, decal, drawing
    from Fission180Tests.golden.builder import Builder

    d = App.newDocument("HandOverPattern")
    builder = Builder(d)
    for step in PATTERN:
        builder.run(step)
        d.recompute()
    bracket, pattern = builder.objects["k1"], builder.objects["p1"]
    body = components.bodies_in(d, bracket)[0]
    top = None
    for i, face in enumerate(body.Shape.Faces):
        if face.BoundBox.ZLength < 1e-9 and abs(face.BoundBox.ZMin - 5) < 1e-9:
            top = "Face%d" % (i + 1)
    image = _png(os.path.join(tempfile.mkdtemp(prefix="fission180-handover-"), "logo.png"))
    sticker = decal.make(body, top, V(10, 5, 5), image, (4, 4))
    made = component_pattern.copies(pattern)
    page = drawing.create_drawing(d, [body], label="Brackets")
    mine = drawing.add_base_view(page, [body], 100.0, 150.0, scale=1.0)
    theirs = drawing.add_base_view(page, [components.bodies_in(d, made[0])[0]], 200.0, 150.0)
    d.recompute()
    d.clearUndos()
    S.update(
        e_bracket=bracket.Name,
        e_pattern=pattern.Name,
        e_copies=[m.Name for m in made],
        e_boxes=[gbox(m) for m in made],
        e_want=features(bracket),
        e_decal=sticker.Name,
        e_views=[mine.Name, theirs.Name],
    )
    Gui.activeDocument().activeView().viewIsometric()
    vx.fit()


def e_delete():
    delete_row("Bracket")


def e_taken_over():
    from fission180 import component_pattern, components, instances

    heir, other = obj(S["e_copies"][0]), obj(S["e_copies"][1])
    pattern = obj(S["e_pattern"])
    h.check(
        "the first pattern copy takes the component over",
        heir is not None and not instances.is_instance(heir) and features(heir) == S["e_want"],
        heir and features(heir),
    )
    h.check(
        "the pattern keeps repeating it: its other copy where it was",
        pattern is not None
        and component_pattern.source_of(pattern) is heir
        and component_pattern.copies(pattern) == [other]
        and gbox(other) == S["e_boxes"][1]
        and gbox(heir) == S["e_boxes"][0],
        (gbox(heir), gbox(other), S["e_boxes"]),
    )
    h.check("nothing red", not broken(), broken())
    sticker = obj(S["e_decal"])
    moved = components.bodies_in(doc(), heir)
    h.check(
        "the decal is on the moved-in body",
        sticker is not None and moved and sticker.Body is moved[0],
        sticker and sticker.Body,
    )
    shown = [[x.Name for x in obj(n).Source if x is not None] for n in S["e_views"]]
    h.check(
        "both views show the body that took over (none blank)",
        bool(moved) and shown == [[moved[0].Name], [moved[0].Name]],
        shown,
    )
    h.shot("E-pattern")
    from Fission180Tests.gui import bodies_steps as bs

    bs.timeline_double_click(obj(S["e_pattern"]))


def pattern_panel():
    from fission180 import pattern_ui

    p = pattern_ui.PatternPanel.last
    return p if p is not None and not p._closed else None


e_taken_over.done = lambda: pattern_panel() is not None
e_taken_over.done_what = "the pattern's dialog is open"


def e_dialog():
    p = pattern_panel()
    h.check("the pattern's dialog is open on it", p is not None and p.target is obj(S["e_pattern"]))
    if p is None:
        return
    center = p._objects_center()[0]
    h.check(
        "its arrows start where the original stood (the stored place), not on the copy",
        (center - V(10, 5, 2.5)).Length < 1e-6,
        center,
    )
    points = p._instance_points()
    other = gbox(obj(S["e_copies"][1]))
    h.check(
        "its copies' dots on the copies: the left-out place (x 40) and the copy (x 70)",
        [round(q.x, 4) for q in points] == [40.0, 70.0]
        and abs(points[1].x - (other[0] + other[3]) / 2) < 1e-6,
        ([round(q.x, 4) for q in points], other),
    )
    vx.cancel()


def e_cancelled():
    h.check("Cancel: the dialog closes, nothing changes", pattern_panel() is None)
    h.check("the copy where it was", gbox(obj(S["e_copies"][1])) == S["e_boxes"][1])
    vx.undo()


def e_undone():
    from fission180 import component_pattern

    first = obj(S["e_bracket"])
    pattern = obj(S["e_pattern"])
    h.check(
        "Undo: the original back, the pattern repeating it with both copies",
        first is not None
        and component_pattern.source_of(pattern) is first
        and [p.Name for p in component_pattern.copies(pattern)] == S["e_copies"]
        and [gbox(obj(n)) for n in S["e_copies"]] == S["e_boxes"]
        and not broken(),
        (first, broken()),
    )


h.run(
    "components_handover",
    [
        setup,
        a_delete,
        a_taken_over,
        a_undone,
        a_redone,
        c_delete_screw,
        c_screw_taken_over,
        d_save,
        d_reopen,
        d_reopened,
        e_setup,
        e_delete,
        e_taken_over,
        e_dialog,
        e_cancelled,
        e_undone,
    ],
    paced_by="state",
)
