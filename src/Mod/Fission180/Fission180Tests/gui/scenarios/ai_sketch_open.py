# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI tools in a sketch that is open for editing (Luca, 2026-12-15: every changing AI call was
refused with "Fission 180 is busy: a command dialog is open" while a sketch was open, with no
tool running and only the SKETCH PALETTE showing: the busy check took FreeCAD's sketch edit
panel for a command's dialog). Through the real MCP server and Fission 180's AI bridge
(Fission180Tests/gui/ai_design_steps.py), as an AI app calls them.

A  A sketch with a 40 x 30 rectangle is open for editing, no tool runs. get_sketch reads it,
   add_to_sketch draws a line (60,0)-(80,5) in it, sketch_constraint makes that line
   horizontal, sketch_polygon (a tool built as design steps) adds a hexagon at (150, 0): no
   answer is an error, the line is there and level, the sketch is still open
   (the same sketch session, the SKETCH PALETTE still up) and solves cleanly, each change is
   one Undo step named "AI: ...".
B  L (Fission 180's Line runs): add_to_sketch is refused, "Fission 180 is busy", naming the
   Line; the sketch is unchanged and the Line still runs. Esc ends the Line: the same call works.
   sketch_pattern move_copy of the bottom side 30 up, onto the top side: the copy stays (Line,
   the last command, made its twin rule take it away, 2026-12-16); Ctrl+Z takes it back.
C  T (Trim, Fission 180's own tool): sketch_constraint is refused naming Trim, Trim still runs;
   Esc; the same call works.
D  The ribbon's 2-Point Rectangle (FreeCAD's own drawing tool): add_to_sketch is refused; Esc;
   it works.
E  extrude (a change outside the sketch) with the sketch open and nothing running: the sketch
   is finished first, as Finish Sketch does (the answer says so), then the extrude is made
   (40 x 30 x 5 = 6000 mm3); no dialog is left open, the sketch kept every curve.
F  AI control off again.
"""

import json

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import ai_design_steps as ai
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

s = {}
BUSY = "Fission 180 is busy"


def session():
    from fission180 import sketch_mode

    return sketch_mode.current()


def sketch():
    return s["sk"]


def tool_title():
    from fission180 import sketch_draw

    tool = sketch_draw.current_tool()
    return tool.title if tool is not None else None


def tool_running():
    sess = session()
    return sess is not None and sess.tool_running()


def freecad_tool_running():
    """FreeCAD's own drawing tool runs: its pointer on the 3D view, no tool of Fission 180's
    (as tool_switch_any.freecad_tool_running)."""
    sess = session()
    if sess is None or sess.gl is None:
        return False
    return (
        sess.gl.cursor().shape() != QtCore.Qt.ArrowCursor
        and not sess.line.active
        and tool_title() is None
    )


def ok(label, answer):
    h.check(label, not answer["is_error"], answer["text"][:600])


def refused(label, answer, naming):
    text = answer["text"]
    h.check("%s: refused" % label, answer["is_error"], text[:400])
    h.check("%s: ... Fission 180 is busy" % label, BUSY in text, text[:400])
    h.check("%s: ... naming %s" % (label, naming), naming in text, text[:400])


# -- setup ------------------------------------------------------------------------------------
def setup():
    from fission180 import commands, sketch_ui

    ai.start()
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("SketchOpen")
    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(sk, 0, 0, 40, 30)
    App.ActiveDocument.recompute()
    s["sk"] = sk
    Gui.ActiveDocument.setEdit(sk.Name)
    h.fit(iso=False)


def levels(sk, curve):
    """How many Horizontal constraints hold this one curve level."""
    return len(
        [c for c in sk.Constraints if c.Type == "Horizontal" and c.First == curve and c.Second < 0]
    )


def _sketch_ready():
    sess = session()
    return sess is not None and sess.sketch is sketch() and si.palette() is not None


setup.done = _sketch_ready
setup.done_what = "the sketch is open with its SKETCH PALETTE"


# == A: the open sketch, no tool running ============================================================
def a_in_sketch():
    sk = sketch()
    s["session"] = session()
    h.check("A: the sketch is open, no tool runs", h.in_sketch() is sk and not tool_running())
    answer = ai.call("get_sketch", {"sketch": sk.Name})
    ok("A: get_sketch reads the open sketch", answer)
    try:
        info = json.loads(answer["text"])
    except ValueError:
        info = {}
    h.check("A: ... its four lines", len(info.get("geometry", [])) == 4, answer["text"][:300])
    answer = ai.call("add_to_sketch", {"sketch": sk.Name, "curves": [{"line": [60, 0, 80, 5]}]})
    ok("A: add_to_sketch draws in the open sketch", answer)
    h.check("A: ... the line is curve 4", sk.GeometryCount == 5, sk.GeometryCount)
    answer = ai.call(
        "sketch_constraint", {"sketch": sk.Name, "kind": "horizontal", "items": [{"curve": 4}]}
    )
    ok("A: sketch_constraint constrains in the open sketch", answer)
    sk.solve()
    line = sk.Geometry[4] if sk.GeometryCount > 4 else None
    h.check(
        "A: ... the line is level",
        line is not None and abs(line.StartPoint.y - line.EndPoint.y) < 1e-9,
        line and (line.StartPoint, line.EndPoint),
    )
    h.check(
        "A: ... a Horizontal constraint was added",
        levels(sk, 4) == 1,
        [(c.Type, c.First, c.Name) for c in sk.Constraints],
    )
    # (since 2026-12-22 a drawn line comes with its own dimensions: the height gives way)
    h.check(
        "A: ... and nothing is over-constrained",
        not sk.RedundantConstraints + sk.ConflictingConstraints,
    )
    count = sk.GeometryCount
    answer = ai.call(
        "sketch_polygon", {"sketch": sk.Name, "center": [150, 0], "point": [155, 0], "sides": 6}
    )
    ok("A: sketch_polygon (built as design steps) draws in the open sketch", answer)
    h.check("A: ... six more lines", sk.GeometryCount >= count + 6, sk.GeometryCount - count)
    h.check("A: the sketch is still open for editing", h.in_sketch() is sk)
    h.check("A: ... in the same sketch session", session() is s["session"] and not session().closed)
    h.check("A: ... its SKETCH PALETTE still up", si.palette() is not None)
    from fission180.ai import bridge

    facts = bridge._busy_facts()
    h.check(
        "A: the task panel is the sketch's own, nothing runs in it",
        facts["dialog"] == "sketch" and facts["edit"] == "sketch" and not facts["sketch_tool"],
        facts,
    )
    code = sk.solve()
    h.check(
        "A: the sketch solves cleanly",
        code == 0 and not sk.ConflictingConstraints and not sk.RedundantConstraints,
        (code, sk.ConflictingConstraints, sk.RedundantConstraints),
    )
    names = ai.undo_names()
    h.check(
        "A: each change is one Undo step named AI: ...",
        len(names) >= 3 and all(n.startswith("AI:") for n in names[:3]),
        names[:4],
    )
    h.fit(iso=False)
    h.shot("A-open-sketch")


# == B: Fission 180's Line running ==================================================================
def b_line():
    h.press("l")


b_line.done = lambda: session() is not None and session().line.active
b_line.done_what = "Fission 180's Line runs"


def b_refused():
    sk = sketch()
    count = sk.GeometryCount
    answer = ai.call("add_to_sketch", {"sketch": sk.Name, "curves": [{"line": [60, 10, 80, 10]}]})
    refused("B: add_to_sketch while the Line runs", answer, "Line")
    h.check("B: ... the sketch is unchanged", sk.GeometryCount == count, sk.GeometryCount)
    h.check("B: ... the Line still runs", session().line.active)
    answer = ai.call("get_sketch", {"sketch": sk.Name})
    ok("B: a call that only reads still runs", answer)
    h.press(QtCore.Qt.Key_Escape)


b_refused.done = lambda: not tool_running()
b_refused.done_what = "Esc ended the Line"


def b_works_again():
    sk = sketch()
    count = sk.GeometryCount
    # (not level: a level line is held level as it is drawn since 2026-12-21, and C levels it)
    answer = ai.call("add_to_sketch", {"sketch": sk.Name, "curves": [{"line": [60, 10, 80, 12]}]})
    ok("B: after Esc, add_to_sketch works again", answer)
    h.check("B: ... the line is there", sk.GeometryCount == count + 1, sk.GeometryCount)
    s["b_line"] = count  # (its index)
    h.check("B: ... the sketch is still open", h.in_sketch() is sk)
    # Line is still the last command run: a copy the AI puts on a line already there is no line
    # the tool drew, and stays (2026-12-16: the Line's twin rule took it away at once)
    count = sk.GeometryCount
    s["b_count"] = count
    answer = ai.call(
        "sketch_pattern",
        {"sketch": sk.Name, "kind": "move_copy", "curves": [0], "dy": 30, "copy": True},
    )
    ok("B: sketch_pattern copies the bottom side 30 up, onto the top side", answer)
    h.check(
        "B: ... the copy stays (one line more)",
        sk.GeometryCount == count + 1,
        sk.GeometryCount - count,
    )
    h.press("z", QtCore.Qt.ControlModifier)


def b_copy_undone():
    sk = sketch()
    h.check(
        "B: Ctrl+Z takes the copy back",
        sk.GeometryCount == s["b_count"],
        sk.GeometryCount - s["b_count"],
    )


# == C: Trim (Fission 180's own tool) running =======================================================
def c_trim():
    h.press("t")


c_trim.done = lambda: tool_title() == "Trim"
c_trim.done_what = "Trim runs"


def c_refused():
    sk = sketch()
    count = sk.ConstraintCount
    s["level"] = {"sketch": sk.Name, "kind": "horizontal", "items": [{"curve": s["b_line"]}]}
    answer = ai.call("sketch_constraint", s["level"])
    refused("C: sketch_constraint while Trim runs", answer, "Trim")
    h.check("C: ... no constraint added", sk.ConstraintCount == count, sk.ConstraintCount)
    h.check("C: ... Trim still runs", tool_title() == "Trim", tool_title())
    h.press(QtCore.Qt.Key_Escape)


c_refused.done = lambda: tool_title() is None and not tool_running()
c_refused.done_what = "Esc ended Trim"


def c_works_again():
    sk = sketch()
    h.check("C: ... the line is not held level yet", levels(sk, s["b_line"]) == 0)
    answer = ai.call("sketch_constraint", s["level"])
    ok("C: after Esc, sketch_constraint works again", answer)
    h.check(
        "C: ... the constraint is there",
        levels(sk, s["b_line"]) == 1,
        [(c.Type, c.First, c.Name) for c in sk.Constraints],
    )


# == D: FreeCAD's own drawing tool running ==========================================================
def d_rectangle():
    h.ribbon("2-Point Rectangle")


d_rectangle.done = freecad_tool_running
d_rectangle.done_what = "FreeCAD's Rectangle runs"


def d_refused():
    sk = sketch()
    count = sk.GeometryCount
    answer = ai.call("add_to_sketch", {"sketch": sk.Name, "curves": [{"point": [90, 0]}]})
    refused("D: add_to_sketch while FreeCAD's Rectangle runs", answer, "sketch tool")
    h.check("D: ... the sketch is unchanged", sk.GeometryCount == count, sk.GeometryCount)
    h.press(QtCore.Qt.Key_Escape)


d_refused.done = lambda: not tool_running()
d_refused.done_what = "Esc ended the Rectangle"


def d_works_again():
    sk = sketch()
    count = sk.GeometryCount
    answer = ai.call("add_to_sketch", {"sketch": sk.Name, "curves": [{"point": [90, 0]}]})
    ok("D: after Esc, add_to_sketch works again", answer)
    h.check("D: ... the point is there", sk.GeometryCount == count + 1, sk.GeometryCount)
    s["curves"] = sk.GeometryCount


# == E: a change outside the sketch ================================================================
def e_extrude():
    sk = sketch()
    answer = ai.call(
        "extrude",
        {"profile": sk.Name, "regions": [[20, 15]], "distance": 5, "operation": "new_body"},
    )
    s["extrude"] = answer
    ok("E: extrude with the sketch open works", answer)
    h.check(
        "E: ... the answer says the sketch was finished first",
        "finished it first" in answer["text"] and sk.Label in answer["text"],
        answer["text"][:600],
    )
    h.check("E: the sketch is closed", h.in_sketch() is None)
    h.check("E: ... no dialog left open", not Gui.Control.activeDialog())
    h.check("E: ... the sketch kept every curve", sk.GeometryCount == s["curves"], sk.GeometryCount)


e_extrude.done = lambda: session() is None
e_extrude.done_what = "the sketch session ended"


def e_extruded():
    from fission180 import bodies

    volumes = [
        b.Shape.Volume
        for b in bodies.list_bodies(App.ActiveDocument)
        if not b.Shape.isNull() and b.Shape.Volume > 0
    ]
    h.check(
        "E: the rectangle extruded 5 mm: 6000 mm3",
        any(abs(v - 6000.0) < 1e-6 for v in volumes),
        volumes,
    )
    names = ai.undo_names()
    h.check(
        "E: the extrude is one Undo step named AI: ...",
        names and names[0].startswith("AI:"),
        names[:3],
    )
    h.shot("E-extruded")


# == F ============================================================================================
def stop():
    ai.stop()
    h.expect_no_errors("AI calls in an open sketch")


STEPS = [
    setup,
    a_in_sketch,
    b_line,
    b_refused,
    b_works_again,
    b_copy_undone,
    c_trim,
    c_refused,
    c_works_again,
    d_rectangle,
    d_refused,
    d_works_again,
    e_extrude,
    e_extruded,
    stop,
]

h.run("ai_sketch_open", STEPS, paced_by="state")
