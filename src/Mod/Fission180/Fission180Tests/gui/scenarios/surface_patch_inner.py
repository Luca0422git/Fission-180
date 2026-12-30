# SPDX-License-Identifier: LGPL-2.1-or-later
"""SURFACE > Patch through inner curves, and a Sweep that follows its rail, real input.

Ready sketches: a circle r 10 on XY, an arch 4 high from rim to rim on XZ and one on YZ; beside
them a circle r 5 at x 40, its path 30 up and a rail that starts and ends 5 beside the path and
bows out to 9 half way. Patch: a click on the circle gives a flat disc; a click in Interior Rails
/ Points and on the first arch lifts it (refused as broken before 2026-12-22); the second arch
makes it the ball's cap, pi x 116 mm2. OK; Undo, Redo; the timeline opens it with both arches,
Esc leaves it. Sweep, Type Path + Guide Rail: circle, path, rail: 9 in radius half way up.
Last a circle with a roof over it, one curve with a corner at the top: no smooth patch has that
corner, so the dialog says how far beside the patch passes, OK takes it, and its step is yellow in
the timeline. A square with an arch from corner to corner, patched as a design from before 2026-12-30
has it: Esc in its dialog leaves the surface it was made with, OK brings it closer to the arch."""

import math
import re

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import surface_steps as st

V = App.Vector
CAP = math.pi * 116
BALL = 14.5  # the ball through a rim of radius 10 and a top 4 above it
BOW = (15**2 + 4**2) / 8.0
s = {}


def sketch(label, geometry, plane="XY", at=V(0, 0, 0)):
    turns = {
        "XY": App.Rotation(),
        "XZ": App.Rotation(V(1, 0, 0), 90),
        "YZ": App.Rotation(V(1, 1, 1), 120),
    }
    sk = App.ActiveDocument.addObject("Sketcher::SketchObject", label)
    sk.Placement = App.Placement(at, turns[plane])
    sk.addGeometry(geometry, False)
    return sk


def arc(cx, cy, r, a0, a1):
    circle = Part.Circle(V(cx, cy, 0), V(0, 0, 1), r)
    return Part.ArcOfCircle(circle, math.radians(a0), math.radians(a1))


def circle(r):
    return Part.Circle(V(0, 0, 0), V(0, 0, 1), r)


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("PatchInner")
    half = math.degrees(math.asin(10 / BALL))
    arch = arc(0, 4 - BALL, BALL, 90 - half, 90 + half)
    sketch("Rim", circle(10))
    s["arch1"] = sketch("Arch1", arch, "XZ")
    sketch("Arch2", arch, "YZ")
    beside = V(40, 0, 0)
    turn = math.degrees(math.asin(15 / BOW))
    sketch("Ring", circle(5), at=beside)
    sketch("Path", Part.LineSegment(V(0, 0, 0), V(0, 30, 0)), "XZ", beside)
    sketch("Rail", arc(9 - BOW, 15, BOW, -turn, turn), "XZ", beside)
    far = V(0, 60, 0)
    sketch("Rim2", circle(10), at=far)
    roof = Part.BSplineCurve()  # (one curve with a corner in it: one click)
    roof.buildFromPolesMultsKnots([V(-10, 0, 0), V(0, 4, 0), V(10, 0, 0)], [2, 1, 2], [0, 1, 2], False, 1)
    sketch("Roof", roof, "XZ", far)
    corners = [V(10, 0, 0), V(0, 10, 0), V(-10, 0, 0), V(0, -10, 0), V(10, 0, 0)]
    sides = [Part.LineSegment(a, b) for a, b in zip(corners, corners[1:])]
    sketch("Square", sides, at=V(40, 60, 0))
    sketch("Corners", arch, "XZ", V(40, 60, 0))
    App.ActiveDocument.recompute()
    h.fit()


def open_patch():
    h.click_empty()
    st.tab("SURFACE")
    st.menu("CREATE", "Patch")


def click_rim():
    h.check("the Patch dialog is open", st.panel() is not None and st.panel().kind == "patch")
    h.fit()
    h.check("clicked the circle", h.click_edge(V(10 * math.cos(-1), 10 * math.sin(-1), 0)))


def flat():
    st.settle()
    s["cap"] = st.step_body(st.panel())
    h.check("a flat disc", st.near(st.area(s["cap"]), math.pi * 100, 1e-6), st.area(s["cap"]))
    st.click_box("interior")


def on_ball(angle, turned=False):
    """A point on an arch, `angle` degrees off its top."""
    t = math.radians(angle)
    out, up = BALL * math.sin(t), 4 - BALL + BALL * math.cos(t)
    return V(0, out, up) if turned else V(out, 0, up)


def click_arch():
    h.check("clicked the first arch", h.click_edge(on_ball(20)))


def lifted():
    st.settle()
    p = st.panel()
    h.check("one inner curve", len(p.picks["interior"]) == 1, p.picks["interior"])
    h.check("no refusal", "broken" not in st.message(), st.message())
    top = s["cap"].Shape.BoundBox.ZMax
    h.check("the patch goes up through the arch", abs(top - 4) < 0.02, top)
    h.check("clicked the second arch", h.click_edge(on_ball(-20, True)))


def ball_cap():
    st.settle()
    h.check("two inner curves", len(st.panel().picks["interior"]) == 2)
    area = st.area(s["cap"])
    h.check("the ball's cap", abs(area - CAP) < 0.3, (area, CAP))
    h.check("nothing to say of it", st.panel().message.text() == "", st.message())
    s["made"] = area
    h.shot("surface_patch_inner")
    st.ok()


def patched():
    h.check("OK closes it", st.panel() is None)
    st.undo()


def undone():
    left = [b for b in st.surface_bodies() if st.area(b) > 1]
    h.check("Undo: no patch", not left, [b.Label for b in left])
    st.redo()


def cap_area():
    found = [st.area(b) for b in st.surface_bodies()]
    return found[0] if len(found) == 1 else found


def redone():
    h.check("Redo: the cap", cap_area() == s["made"] or st.near(cap_area(), s["made"], 1e-6))
    st.double_click_timeline("Patch 1")


def edited():
    st.settle()
    p = st.panel()
    if h.check("a double click opens it", p is not None):
        h.check("both arches read back", len(p.picks["interior"]) == 2, p.picks["interior"])
    st.esc()


def open_sweep():
    h.check("Esc leaves the cap", st.panel() is None and st.near(cap_area(), s["made"], 1e-6))
    h.click_empty()
    st.menu("CREATE", "Sweep")


def click_ring():
    p = st.panel()
    h.check("the Sweep dialog is open", p is not None and p.kind == "sweep")
    st.choose("type", "Path + Guide Rail")
    h.fit()
    h.check("clicked the ring", h.click_edge(V(40 + 5 * math.cos(-1), 5 * math.sin(-1), 0)))


def click_path():
    st.settle()
    st.click_box("path")
    h.check("clicked the path", h.click_edge(V(40, 0, 22)))


def click_rail():
    st.settle()
    st.click_box("rail")
    h.check("clicked the rail", h.click_edge(V(40 + 9 - BOW + math.sqrt(BOW**2 - 25), 0, 20)))


def vase():
    st.settle()
    body = st.step_body(st.panel())
    ok = body is not None and not body.Shape.isNull()
    if h.check("the vase is shown", ok, st.message()):
        cut = body.Shape.slice(V(0, 0, 1), 15)
        wide = cut[0].BoundBox.XLength / 2 if cut else None
        h.check("9 in radius half way up", wide is not None and abs(wide - 9) < 1e-3, wide)
        h.check("30 high", abs(body.Shape.BoundBox.ZMax - 30) < 1e-3, body.Shape.BoundBox.ZMax)
    h.shot("surface_sweep_rail")
    st.cancel()


def nothing_left():
    h.check("Cancel closes it", st.panel() is None)
    h.check("only the cap is left", st.near(cap_area(), s["made"], 1e-6), cap_area())
    h.check("no pop-up", not h.popups(), h.popups())
    h.click_empty()
    st.menu("CREATE", "Patch")


def click_second_rim():
    h.check("the Patch dialog is open again", st.panel() is not None and st.panel().kind == "patch")
    h.fit()
    h.check("clicked its circle", h.click_edge(V(10 * math.cos(-1), 60 + 10 * math.sin(-1), 0)))


def click_roof():
    st.settle()
    st.click_box("interior")
    h.check("clicked the roof", h.click_edge(V(-5, 60, 2)))


def passes_beside():
    st.settle()
    p = st.panel()
    h.check("the roof is taken", len(p.picks["interior"]) == 1, p.picks["interior"])
    text = p.message.text()
    s["said"] = text.replace("Note: ", "", 1)
    off = re.match(r"Note: The patch passes up to (\d\.\d\d) mm beside its inner curves", text)
    h.check("the dialog says how far beside it passes", off and 0.01 < float(off[1]) < 1, text)
    s["roof"] = p.step
    h.shot("surface_patch_beside")
    st.ok()


def yellow():
    from fission180 import timeline_ops

    h.check("OK takes it", st.panel() is None and len(st.surface_bodies()) == 2, st.surface_bodies())
    problem = timeline_ops.problem(s["roof"])
    h.check("its step is yellow and says the same", problem == ("warning", s["said"]), problem)
    h.click_empty()
    st.menu("CREATE", "Patch")


def click_square():
    h.check("the Patch dialog is open once more", st.panel() is not None and st.panel().kind == "patch")
    h.fit()
    h.check("clicked the square", h.click_edge(V(44, 54, 0)))


def click_corners():
    st.settle()
    st.click_box("interior")
    h.check("clicked its arch", h.click_edge(on_ball(20) + V(40, 60, 0)))


def through_the_corners():
    st.settle()
    p = st.panel()
    h.check("the arch is taken", len(p.picks["interior"]) == 1, p.picks["interior"])
    h.check("nothing to say", not p.message.text(), p.message.text())
    s["step"] = p.step
    st.ok()


def from_before():
    from fission180 import bodies, surface

    step = s["step"]
    s["closer"] = step.Shape.Area
    meta = bodies.load_meta(step, surface.META)
    del meta[surface.CLOSER]
    bodies.save_meta(step, surface.META, meta)
    step.recompute()
    s["before"] = step.Shape.Area
    other = not st.near(s["before"], s["closer"], 1e-3)
    h.check("as it was before: another surface", other, (s["before"], s["closer"]))
    st.double_click_timeline("Patch 3")


def left_alone():
    st.settle()
    h.check("a double click opens it", st.panel() is not None and st.panel().editing)
    area = s["step"].Shape.Area
    h.check("the dialog shows the closer one", st.near(area, s["closer"], 1e-6), area)
    st.esc()


def as_before():
    from fission180 import timeline_ops

    area = s["step"].Shape.Area
    h.check("Esc leaves the surface it had", st.panel() is None and st.near(area, s["before"], 1e-9), area)
    s["step"].recompute()
    area = s["step"].Shape.Area
    h.check("also when it is computed again", st.near(area, s["before"], 1e-9), area)
    problem = timeline_ops.problem(s["step"])
    h.check("its step says what to do", "press OK" in problem[1], problem)
    st.double_click_timeline("Patch 3")


def confirmed():
    st.settle()
    h.check("open again", st.panel() is not None and st.panel().editing)
    st.ok()


def brought_closer():
    h.check("OK closes it", st.panel() is None)
    s["step"].recompute()
    area = s["step"].Shape.Area
    h.check("OK brings it closer", st.near(area, s["closer"], 1e-6), (area, s["closer"]))


h.run(
    "surface_patch_inner",
    [
        setup,
        open_patch,
        click_rim,
        flat,
        click_arch,
        lifted,
        ball_cap,
        patched,
        undone,
        redone,
        edited,
        open_sweep,
        click_ring,
        click_path,
        click_rail,
        vase,
        nothing_left,
        click_second_rim,
        click_roof,
        passes_beside,
        yellow,
        click_square,
        click_corners,
        through_the_corners,
        from_before,
        left_alone,
        as_before,
        confirmed,
        brought_closer,
    ],
    paced_by="state",
)
