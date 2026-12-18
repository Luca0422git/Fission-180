# SPDX-License-Identifier: LGPL-2.1-or-later
"""MESH > Combine on big bodies (refused before 2026-12-18; docs/fission180/known-issues.md):
two crossing spheres of 10,224 faces each, and two boxes of 24,576 faces in all side by side
(one face shared). Real STL files through INSERT > Insert Mesh, the dialog clicked.

The progress window shows when a Combine is still running after mesh_progress.SHOW_AFTER_S:
this scenario drives mesh_progress's clock (each reading 1 s later than the one before), so
the window shows on every machine, however fast, and no step waits for real time.

A  Insert Mesh sphere_a.stl and sphere_b.stl (10 mm spheres, centres 8.04 mm apart).
B  MESH > Combine, the first sphere then the second (browser rows): Join, one closed body,
   volume within 0.5 % of the spheres' (6,577.6 mm3), the small progress window was shown
   while the work ran on a worker thread.
C  Cut, with Cancel pressed as soon as the progress window shows: the dialog says
   "Cancelled"; then Intersect (no Cancel): 1,800 mm3 within 0.5 %, closed.
D  Join again, OK: "Combine 1" in the timeline, the second sphere used up, one body.
E  Insert Mesh box_a.stl and box_b.stl (20 mm boxes, sharing the face x = 20). MESH >
   Combine: Join: 16,000 mm3, closed, one shell; OK: "Combine 2".
"""

import math
import os

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps as m

R = 10.0
OFFSET = (8.0, 0.7, 0.3)
D = math.sqrt(sum(c * c for c in OFFSET))
SPHERE = 4.0 / 3.0 * math.pi * R**3
LENS = math.pi * (4 * R + D) * (2 * R - D) ** 2 / 12.0
state = {"ticks": 0.0}


def _write(name, made):
    path = os.path.join(i.OUT, name)
    made.write(path)
    return path


def sphere_files():
    import Mesh

    a = Mesh.createSphere(R, 72)  # 10,224 faces
    b = Mesh.createSphere(R, 72)
    b.translate(*OFFSET)
    return _write("sphere_a.stl", a), _write("sphere_b.stl", b)


def box_files():
    import Part

    from fission180 import mesh

    a = mesh.tessellate_shape(Part.makeBox(20, 20, 20), 0.08, 12.0, max_edge=1.0)[0]
    b = mesh.tessellate_shape(
        Part.makeBox(20, 20, 20, App.Vector(20, 0, 0)), 0.08, 12.0, max_edge=1.0
    )[0]
    return _write("box_a.stl", a), _write("box_b.stl", b)


def near(value, want, fraction):
    return value is not None and abs(value - want) <= fraction * abs(want)


def drive_clock():
    """mesh_progress reads a clock this scenario moves: 1 s on at each reading."""
    from fission180 import mesh_progress

    def ticking():
        state["ticks"] += 1.0
        return state["ticks"]

    mesh_progress.clock = ticking
    state["shown"] = mesh_progress.STATE["shown"]
    state["threads"] = mesh_progress.STATE["threads"]


def progress_state():
    from fission180 import mesh_progress

    return mesh_progress


# -- A ----------------------------------------------------------------------------------------
def a_check():
    a, b = m.body("sphere_a"), m.body("sphere_b")
    h.check("two sphere bodies", a is not None and b is not None, m.browser_labels())
    h.check(
        "10,224 faces each", m.facets(a) == 10224 and m.facets(b) == 10224,
        (m.facets(a), m.facets(b)),
    )
    drive_clock()


# -- B ----------------------------------------------------------------------------------------
def b_open():
    m.mesh_tab()
    h.fit()
    s.menu("MODIFY", "Combine")


def b_target():
    p = m.panel()
    h.check("Combine dialog", p is not None and p.title == "Combine", p)
    s.click_browser_row("sphere_a")


def b_tool():
    p = m.panel()
    h.check("the first sphere is the target", p is not None and p.body is not None
            and p.body.Label == "sphere_a", p and p.body and p.body.Label)
    s.click_browser_row("sphere_b")


def b_join():
    p = m.panel()
    h.check("the second sphere is the tool", p is not None and [t.Label for t in p.tools]
            == ["sphere_b"], p and p.tools)
    step = m.steps("MeshCombine")[0]
    want = 2 * SPHERE - LENS
    h.check("Join: within 0.5 %% of %.1f mm3" % want, near(m.volume(step), want, 0.005),
            m.volume(step))
    h.check("Join: closed", m.closed(step), m.analysis(step))
    h.check("Join: one shell", m.analysis(step).get("shells") == 1, m.analysis(step))
    h.check("no message", p.message.text() == "", p.message.text())
    ui = progress_state()
    h.check("the progress window was shown", ui.STATE["shown"] > state["shown"], ui.STATE)
    h.check("the Combine ran on a worker thread", ui.STATE["threads"] > state["threads"],
            ui.STATE)
    h.check("and closed again", ui.STATE["open"] is None, ui.STATE)
    state["shown"] = ui.STATE["shown"]
    ui.ON_SHOW = lambda dialog: dialog.cancel()  # Cancel as soon as it shows
    m.choose(p.operation, "Cut")


# -- C ----------------------------------------------------------------------------------------
def c_cancelled():
    ui = progress_state()
    ui.ON_SHOW = None
    p = m.panel()
    text = p.message.text() if p else ""
    h.check("Cancel: the dialog says so", "Cancelled" in text, text)
    h.check("Cancel: counted", ui.STATE["cancelled"] >= 1, ui.STATE)
    h.check("the window closed", ui.STATE["open"] is None, ui.STATE)
    m.choose(p.operation, "Intersect")


def c_intersect():
    p = m.panel()
    step = m.steps("MeshCombine")[0]
    h.check("Intersect: within 0.5 %% of %.1f mm3" % LENS, near(m.volume(step), LENS, 0.005),
            m.volume(step))
    h.check("Intersect: closed", m.closed(step), m.analysis(step))
    h.check("Intersect: no message", p.message.text() == "", p.message.text())
    m.choose(p.operation, "Join")


# -- D ----------------------------------------------------------------------------------------
def d_ok():
    step = m.steps("MeshCombine")[0]
    h.check("Join again: closed", m.closed(step), m.analysis(step))
    h.task_button("OK")


def d_done():
    h.check("dialog closed", m.panel() is None)
    a = m.body("sphere_a")
    h.check("the sphere is the Combine step", a is not None and a.Fission180Type == "MeshCombine",
            a and a.Name)
    h.check("timeline: Combine 1", a is not None and m.timeline_title(a) == "Combine 1",
            a and m.timeline_title(a))
    h.check("the second sphere is used up", m.body("sphere_b") is None, m.browser_labels())
    h.check("one body listed", [x.Label for x in m.bodies()] == ["sphere_a"],
            [x.Label for x in m.bodies()])


# -- E ----------------------------------------------------------------------------------------
def e_open():
    s.menu("MODIFY", "Combine")


def e_target():
    s.click_browser_row("box_a")


def e_tool():
    s.click_browser_row("box_b")


def e_join():
    p = m.panel()
    h.check("box_a and box_b", p is not None and p.body is not None and p.body.Label == "box_a"
            and [t.Label for t in p.tools] == ["box_b"], p and (p.body, p.tools))
    step = m.steps("MeshCombine")[-1]
    h.check("more than 5,000 faces in all",
            m.facets(m.doc().getObject(step.Source.Name)) + m.facets(p.tools[0]) > 5000)
    h.check("Join: 16,000 mm3", near(m.volume(step), 16000.0, 1e-6), m.volume(step))
    info = m.analysis(step)
    h.check("Join: closed, one shell", info.get("closed") and info.get("shells") == 1, info)
    h.check("no message", p.message.text() == "", p.message.text())
    h.task_button("OK")


def e_done():
    h.check("dialog closed", m.panel() is None)
    a = m.body("box_a")
    h.check("timeline: Combine 2", a is not None and m.timeline_title(a) == "Combine 2",
            a and m.timeline_title(a))
    h.check("box_b used up", m.body("box_b") is None, m.browser_labels())
    h.shot("end")


def restore_clock():
    import time

    ui = progress_state()
    ui.clock = time.monotonic
    ui.ON_SHOW = None


SPHERES = sphere_files()
BOXES = box_files()

h.run(
    "mesh_combine_big",
    [i.new_design("MeshCombineBig")]
    + m.insert_file(SPHERES[0])
    + m.insert_file(SPHERES[1])
    + [a_check, b_open, b_target, b_tool, b_join, c_cancelled, c_intersect, d_ok, d_done]
    + m.insert_file(BOXES[0])
    + m.insert_file(BOXES[1])
    + [e_open, e_target, e_tool, e_join, e_done, restore_clock],
    paced_by="state",
)
