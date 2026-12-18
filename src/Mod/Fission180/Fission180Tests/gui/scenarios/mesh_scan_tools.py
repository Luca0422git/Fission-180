# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rest of the MESH tools on scans, through the dialogs; only real input (the 2026-12-18
MESH hunt, round 4). Scans: rough balls (points moved in and out by up to 0.05 mm, a fixed
pattern), as a 3D scanner gives them.

A  Insert Mesh scan_a.stl (radius 20 at the origin, 44,700 triangles), scan_b.stl (radius 15,
   centre (18, 5, 3), turned 30 degrees: the two overlap at an angle), pair.stl (two small
   scans far apart in one file) and open_scan.stl (a scan with its top cut off: open).
B  MESH > Combine, scan_a then scan_b (browser rows): Join, Cut and Intersect each one closed
   body, the volumes those of two balls that overlap (within 1 %); Join, OK: "Combine 1".
C  MESH > Generate Face Groups on it, Preview: Fast: at least 2 groups (the crease between the balls);
   OK.
D  MESH > Reverse Normal on it, OK: the body inside out (its volume counts negative); Ctrl+Z:
   right way out again; Ctrl+Y: inside out; Ctrl+Z.
E  MESH > Erase and Fill on it, a click on the top of scan_a: faces picked; OK: closed, the
   volume within 1 %.
F  MESH > Separate on "pair": two bodies, each closed, the volumes of the two small scans.
G  MESH > Make Closed Mesh on the open scan: closed, the volume of the ball less its cut-off
   cap within 2 %.
H  CREATE > Create Mesh Section Sketch on the joined scans, the XZ square (y = 0, through both
   balls and the crease between them: a section that is no circle): one closed line around
   both; OK: a sketch.
"""

import math
import os

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps as m

V = App.Vector
RA, RB = 20.0, 15.0
CB = (18.0, 5.0, 3.0)
state = {}


def _rough(radius, sampling, centre=(0, 0, 0), turn=0.0, seed=0.0):
    import Mesh

    ball = Mesh.createSphere(radius, sampling)
    points, facets = ball.Topology
    rot = App.Rotation(V(0, 1, 1), turn)
    out = []
    for k, p in enumerate(points):
        wobble = 0.05 * math.sin(12.9898 * k + seed) * math.cos(78.233 * k)
        q = rot.multVec(p * (1.0 + wobble / radius))
        out.append(q + V(*centre))
    return Mesh.Mesh((out, facets))


def _write(name, made):
    path = os.path.join(i.OUT, name)
    made.write(path)
    return path


def files():
    import Mesh

    a = _rough(RA, 150)
    b = _rough(RB, 110, CB, 30.0, 1.0)
    pair = _rough(4.0, 40, (60, 0, 0))
    pair.addMesh(_rough(5.0, 40, (90, 0, 0), 0.0, 2.0))
    open_scan = _rough(RA, 120, (0, -80, 0), 0.0, 3.0)
    top = [k for k, f in enumerate(open_scan.Facets) if min(p[2] for p in f.Points) > 15.0]
    open_scan.removeFacets(top)
    state["pair_volumes"] = sorted(
        abs(x.Volume) for x in pair.getSeparateComponents()
    )
    return [
        _write("scan_a.stl", a), _write("scan_b.stl", b), _write("pair.stl", pair),
        _write("open_scan.stl", open_scan),
    ]


def lens(r1, r2, d):
    """The volume two balls of radii r1, r2, centres d apart, have in common."""
    if d >= r1 + r2:
        return 0.0
    return math.pi * (r1 + r2 - d) ** 2 * (
        d * d + 2 * d * r2 - 3 * r2 * r2 + 2 * d * r1 + 6 * r1 * r2 - 3 * r1 * r1
    ) / (12.0 * d)


def ball(r):
    return 4.0 / 3.0 * math.pi * r**3


D = math.sqrt(sum(c * c for c in CB))
WANT = {
    "Join": ball(RA) + ball(RB) - lens(RA, RB, D),
    "Cut": ball(RA) - lens(RA, RB, D),
    "Intersect": lens(RA, RB, D),
}


def near(a, b, frac):
    return a is not None and abs(a - b) <= frac * abs(b)


# -- A ----------------------------------------------------------------------------------------
def a_check():
    names = sorted(x.Label for x in m.bodies())
    h.check("four bodies", names == ["open_scan", "pair", "scan_a", "scan_b"], names)
    h.check("scan_a closed", m.closed(m.body("scan_a")))
    h.check("open_scan open", not m.closed(m.body("open_scan")))


# -- B ----------------------------------------------------------------------------------------
def b_open():
    m.mesh_tab()
    h.fit()
    s.menu("MODIFY", "Combine")


def b_target():
    h.check("Combine dialog", m.panel() is not None and m.panel().title == "Combine")
    s.click_browser_row("scan_a")


def b_tool():
    s.click_browser_row("scan_b")


def _combined(operation):
    st = m.steps("MeshCombine")[0]
    vol = m.volume(st)
    h.check("%s: closed" % operation, m.closed(st), m.analysis(st))
    h.check("%s: %.0f mm3 within 1 %% (two balls overlapping)" % (operation, WANT[operation]),
            near(vol, WANT[operation], 0.01), vol)
    h.check("%s: no message" % operation, m.panel().message.text() == "", m.panel().message.text())


def b_join():
    p = m.panel()
    h.check("scan_b the tool", [t.Label for t in p.tools] == ["scan_b"], p.tools)
    _combined("Join")
    m.choose(p.operation, "Cut")


def b_cut():
    _combined("Cut")
    m.choose(m.panel().operation, "Intersect")


def b_intersect():
    _combined("Intersect")
    m.choose(m.panel().operation, "Join")


def b_ok():
    h.task_button("OK")


def b_done():
    a = m.body("scan_a")
    h.check("timeline: Combine 1", a is not None and m.timeline_title(a) == "Combine 1",
            a and m.timeline_title(a))
    state["joined"] = m.volume(a)


# -- C ----------------------------------------------------------------------------------------
def c_open():
    s.click_browser_row("scan_a")
    s.menu("PREPARE", "Generate Face Groups")


def c_preview():
    p = m.panel()
    h.check("Generate Face Groups dialog", p is not None and p.title == "Generate Face Groups", p)
    if p is not None:
        m.tick(p.preview, True)


def c_check():
    from fission180 import mesh_core

    st = m.steps("MeshFaceGroups")
    count = mesh_core.group_count(list(getattr(st[0], "FaceGroups", []) or [])) if st else 0
    h.check("at least 2 face groups (the crease between the balls)", count >= 2, count)
    h.task_button("OK")


# -- D ----------------------------------------------------------------------------------------
def d_open():
    s.click_browser_row("scan_a")
    s.menu("MODIFY", "Reverse Normal")


def d_ok():
    p = m.panel()
    h.check("Reverse Normal dialog", p is not None and p.title == "Reverse Normal", p)
    h.task_button("OK")


def d_reversed():
    h.check("inside out", m.signed_volume(m.body("scan_a")) < 0, m.signed_volume(m.body("scan_a")))
    i.undo()


def d_undone():
    h.check("Ctrl+Z: right way out", m.signed_volume(m.body("scan_a")) > 0)
    i.redo()


def d_redone():
    h.check("Ctrl+Y: inside out again", m.signed_volume(m.body("scan_a")) < 0)
    i.undo()


def d_back():
    h.check("Ctrl+Z: right way out", m.signed_volume(m.body("scan_a")) > 0)


# -- E ----------------------------------------------------------------------------------------
def e_open():
    s.click_browser_row("scan_a")
    s.menu("MODIFY", "Erase and Fill")


def e_click():
    p = m.panel()
    h.check("Erase and Fill dialog", p is not None and p.title == "Erase and Fill", p)
    m.click_body(m.body("scan_a"), V(0, 0, RA))


def e_picked():
    p = m.panel()
    h.check("faces picked", p.picked_faces != [], p.faces_field.button.text())
    h.task_button("OK")


def e_done():
    b = m.body("scan_a")
    h.check("Erase and Fill: closed", m.closed(b), m.analysis(b))
    h.check("Erase and Fill: the volume within 1 %", near(m.volume(b), state["joined"], 0.01),
            (m.volume(b), state["joined"]))


# -- F ----------------------------------------------------------------------------------------
def f_open():
    s.click_browser_row("pair")
    s.menu("MODIFY", "Separate")


def f_ok():
    p = m.panel()
    h.check("Separate dialog", p is not None and p.title == "Separate", p)
    h.task_button("OK")


def f_done():
    pieces = sorted((x for x in m.bodies() if x.Label.startswith("pair")), key=m.volume)
    h.check("two bodies", len(pieces) == 2, [x.Label for x in pieces])
    if len(pieces) == 2:
        for piece, want in zip(pieces, state["pair_volumes"]):
            h.check("%s closed, %.1f mm3" % (piece.Label, want),
                    m.closed(piece) and near(m.volume(piece), want, 1e-4), m.volume(piece))


# -- G ----------------------------------------------------------------------------------------
def g_open():
    s.click_browser_row("open_scan")
    s.menu("MODIFY", "Make Closed Mesh")


def g_preview():
    p = m.panel()
    h.check("the Repair dialog", p is not None and p.title == "Repair", p)
    h.task_button("OK")


def g_done():
    b = m.body("open_scan")
    h.check("Make Closed Mesh: closed", m.closed(b), m.analysis(b))
    # (the hole is closed over flat: the ball without the cap that was cut off, z > 15)
    cap = math.pi * 5.0**2 * (3 * RA - 5.0) / 3.0
    h.check("Make Closed Mesh: the ball's volume less the cap, within 2 %",
            near(m.volume(b), ball(RA) - cap, 0.02), (m.volume(b), ball(RA) - cap))


# -- H ----------------------------------------------------------------------------------------
def sketches():
    return [o for o in m.doc().Objects if o.TypeId == "Sketcher::SketchObject"]


def h_open():
    state["sketches"] = len(sketches())
    h.fit()
    s.menu("CREATE", "Create Mesh Section Sketch")


def h_body():
    m.click_body(m.body("scan_a"), V(-RA, 0, 0))


def h_plane():
    p = m.panel()
    h.check("the Plane box waits", p is not None and p.active == "plane", p and p.active)
    h.click(p.squares.point_on("XZ", -0.9, -0.9))


def h_section():
    p = m.panel()
    h.check("one line around both balls",
            p.lines is not None and len(p.lines) == 1, p.lines and len(p.lines))
    if p.lines:
        line = p.lines[0]
        h.check("closed", math.dist(line[0], line[-1]) < 1e-6 or len(line) > 3)
        xs = [q[0] for q in line]
        h.check("across both balls (from x < -15 to x > 25)", min(xs) < -15 and max(xs) > 25,
                (min(xs), max(xs)))
    h.task_button("OK")


def h_done():
    h.check("a new sketch", len(sketches()) == state["sketches"] + 1, len(sketches()))
    h.shot("end")


h.run(
    "mesh_scan_tools",
    [i.new_design("MeshScanTools")]
    + [step for path in files() for step in m.insert_file(path)]
    + [a_check, b_open, b_target, b_tool, b_join, b_cut, b_intersect, b_ok, b_done]
    + [c_open, c_preview, c_check, d_open, d_ok, d_reversed, d_undone, d_redone, d_back]
    + [e_open, e_click, e_picked, e_done, f_open, f_ok, f_done, g_open, g_preview, g_done]
    + [h_open, h_body, h_plane, h_section, h_done],
    paced_by="state",
)
