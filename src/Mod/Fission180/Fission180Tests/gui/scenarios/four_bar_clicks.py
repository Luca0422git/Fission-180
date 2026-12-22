# SPDX-License-Identifier: LGPL-2.1-or-later
"""A four-bar linkage put together with real clicks from four bars lying about
(docs/fission180/parity/joints.md): base 60 (grounded), crank 20, rod 50, rocker 40 between
holes, each 4 mm thick, seen from above.

  A  J, a hole's edge of the crank, one of the base, Type Revolute, OK; the same for the rod on
     the crank's other end and the rocker on the rod's. Each bar comes to lie on the one below; they
     are pulled aside with the mouse, off the base's second hole.
  B  J asks about the parts moved by hand: Capture Position. The rocker's free end onto the
     base's other hole as a Revolute: the rocker lies 8 mm too high, so it cannot hold. The
     dialog says so and names the three joints it fights with; OK is refused. Type Cylindrical,
     which leaves the height open: both edges look up, so it would have to turn the rocker over,
     and the dialog says that Flip cures it. Flip: the loop closes, OK.
  C  The crank dragged a quarter turn: every joint holds, the rocker stands where the law of
     cosines puts it; one undo step; Ctrl+Z, Ctrl+Y.
  D  The rod's sketch changed from 50 to 55 mm: the loop closes again with the new rod.
  E  Save, close, open, Drive Joints of the crank to 120 degrees more.
"""

import math
import os
import tempfile

import FreeCAD as App
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import book_joints_steps as bj
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import widget_input as w
from Fission180Tests.headless import mechanisms_check as m

V = App.Vector
S = {"rod": 50.0}


def jm():
    return bj.jm()


def setup():
    bj.new_design("FourBarClicks")
    d = bj.doc()
    base = m.bar(d, "Base", 60)
    m.bar(d, "Crank", 20, (10, 35), 25)
    m.bar(d, "Rod", 50, (-10, 65), -10)
    m.bar(d, "Rocker", 40, (15, -30), 15)
    for label in ("Base", "Crank", "Rod", "Rocker"):  # (as Extrude does with the sketch it used)
        m.sketch_of(bj.part(label)).ViewObject.Visibility = False
    jm().ground(base)
    d.recompute()
    from fission180 import joints_ui

    joints_ui.attach_views(d)
    look()


def look():
    h.view().viewTop()
    h.fit(iso=False)


def pin(label, x):
    """The middle of a bar's hole on the side that faces up."""
    place = jm().global_placement(bj.part(label))
    ends = [place.multVec(V(x, 0, z)) for z in (0, 4)]
    return max(ends, key=lambda p: p.z)


def click_hole(label, x):
    at = pin(label, x)
    away = 3.0 * math.pi / 4.0  # (a point of the edge that no other bar's edge crosses)
    h.click_edge(at + V(2 * math.cos(away), 2 * math.sin(away), 0))


def joining(one, x1, other, x2, kind="Revolute"):
    """The steps of one Joint made with the mouse."""

    def press():
        look()
        h.press("j")

    def first():
        h.check("%s on %s: the Joint dialog" % (one, other), j.joint_panel() is not None)
        click_hole(one, x1)

    def second():
        click_hole(other, x2)

    def choose():
        j.choose_type(j.joint_panel(), kind)

    return [press, first, second, choose]


def ok():
    j.ok()


def message():
    p = j.joint_panel()
    return p.message.text() if p is not None else "no dialog"


def flat(p, q):
    return math.hypot(p.x - q.x, p.y - q.y)


def a_done():
    j.no_dialog("three joints")
    h.check("three Revolute joints", len(bj.labels()) == 3, bj.labels())
    for one, x1, other, x2 in (
        ("Crank", 0, "Base", 0),
        ("Rod", 0, "Crank", 20),
        ("Rocker", 40, "Rod", S["rod"]),
    ):
        off = flat(m.at(bj.part(one), x1), m.at(bj.part(other), x2))
        h.check("%s: its hole over the %s's" % (one, other), off < 1e-5, off)


def a_aside():
    """The bars came to lie on each other, over the base's second hole: they are pulled aside."""
    look()
    start = m.at(bj.part("Rocker"), 34) + V(0, 0, 4)
    h.drag(h.screen_point(start), h.screen_point(V(35, 45, start.z)), 16)
    h.settle("the drag to be applied")


def a_free():
    rod = m.at(bj.part("Rod"), 0) - m.at(bj.part("Crank"), 20)
    h.check("pulled aside: the chain holds", math.hypot(rod.x, rod.y) < 1e-5, rod)
    p = m.at(bj.part("Rocker"), 34)
    h.check("...and went with the mouse", flat(p, V(35, 45, 0)) < 1.5, p)


def b_capture():
    """The parts were moved by hand: J asks first, and the answer keeps them where they are."""
    from fission180 import joints_ui

    found = joints_ui.prompt()
    texts = [b.text().replace("&", "") for b in found.buttons()] if found is not None else []
    h.check("the question about the moved parts", "Capture Position" in texts, texts)
    if "Capture Position" in texts:
        QtTest.QTest.mouseClick(
            found.buttons()[texts.index("Capture Position")], QtCore.Qt.LeftButton
        )
        QtWidgets.QApplication.processEvents()


# -- B -------------------------------------------------------------------------------------------
def b_refused():
    text = message()
    h.check("too high: it says that it cannot hold", "cannot all be satisfied" in text, text)
    h.check(
        "...and with which joints",
        "Revolute 4 fights Revolute 1, Revolute 2 and Revolute 3" in text,
        text,
    )
    j.ok()


def b_open():
    p = j.joint_panel()
    h.check("OK is refused", p is not None and not p._closed)
    j.choose_type(p, "Cylindrical")


def b_other_way():
    text = message()
    h.check("...but the other way round", "Flip Cylindrical 1 and it holds" in text, text)
    j.click_tab(j.joint_panel(), "Position")


def b_flip():
    w.click(j.joint_panel().flip)


def b_cured():
    text = message()
    h.check("Flip: nothing fights any more", "satisfied" not in text, text)
    j.ok()


def holds(where):
    """Every hole over its neighbour's, and the rocker where the law of cosines puts it."""
    d = bj.doc()
    broken = [x.Label for x in jm().broken_joints(d)]
    h.check("%s: every joint holds" % where, not broken, broken)
    p, q = m.at(bj.part("Crank"), 20), m.at(bj.part("Rocker"), 40)
    base = [m.at(bj.part("Base"), x) for x in (0, 60)]
    crank = math.degrees(math.atan2(p.y, p.x))
    rocker = math.degrees(math.atan2(q.y, q.x - 60))
    wants = [m.rocker_angle(60, 20, S["rod"], 40, crank, side)[0] for side in (1, -1)]
    off = min(m.apart(rocker, want) for want in wants)
    h.check("%s: the rocker where it must stand" % where, off < 1e-3, (crank, rocker, wants))
    sizes = (flat(p, base[0]), flat(q, base[1]), flat(p, q))
    good = max(abs(a - b) for a, b in zip(sizes, (20, 40, S["rod"]))) < 1e-5
    h.check("%s: the bars keep their length" % where, good, sizes)
    return crank


def b_closed():
    j.no_dialog("four joints")
    h.check("four joints", len(bj.labels()) == 4, bj.labels())
    S["crank"] = holds("closed")
    look()


# -- C -------------------------------------------------------------------------------------------
def spot(turned):
    a = math.radians(turned)
    return V(12 * math.cos(a), 12 * math.sin(a), pin("Crank", 20).z)


def c_drag():
    S["undos"] = bj.doc().UndoCount
    S["before"] = jm().placements(bj.doc())
    h.drag(
        h.screen_point(spot(S["crank"])),
        h.screen_point(spot(S["crank"] + 90)),
        24,
    )
    h.settle("the drag to be applied")


def c_dragged():
    now = holds("dragged")
    h.check("the crank went with the mouse", abs(m.apart(now, S["crank"]) - 90) < 4, now)
    h.check("one undo step", bj.doc().UndoCount == S["undos"] + 1, bj.doc().UndoCount)
    S["after"] = now
    s.undo()


def c_undone():
    far = m._far(S["before"], jm().placements(bj.doc()))
    h.check("Ctrl+Z: as it was", far < 1e-6, far)
    s.redo()


# -- D -------------------------------------------------------------------------------------------
def d_resize():
    h.check("Ctrl+Y", m.apart(holds("Ctrl+Y"), S["after"]) < 1e-5)
    good = m.resize(bj.doc(), bj.part("Rod"), length=55)
    S["rod"] = 55.0
    h.check("the rod made 55 mm long", good)


def d_resized():
    S["crank"] = holds("a longer rod")


# -- E -------------------------------------------------------------------------------------------
def e_save():
    path = os.path.join(tempfile.mkdtemp(), "four_bar.FCStd")
    bj.doc().saveAs(path)
    App.closeDocument(bj.doc().Name)
    S["path"] = path


def e_open():
    App.openDocument(S["path"])
    look()


def e_drive():
    now = holds("opened again")
    h.check("the crank stands as it was", m.apart(now, S["crank"]) < 1e-5, (now, S["crank"]))
    j.browser_menu("Revolute 1", "Drive Joints")


def e_type():
    p = j.panel()
    s.type_value(p.angle.widget, "%.6f" % (p.angle.value() + 120))


def e_driven():
    now = holds("driven")
    h.check("the crank turned 120 degrees", abs(m.apart(now, S["crank"]) - 120) < 1e-3, now)
    j.ok()


def e_done():
    j.no_dialog("Drive Joints OK")


steps = [setup]
steps += joining("Crank", 0, "Base", 0) + [ok]
steps += joining("Rod", 0, "Crank", 20) + [ok]
steps += joining("Rocker", 40, "Rod", 50) + [ok, a_done, a_aside, a_free]
last = joining("Rocker", 0, "Base", 60)
steps += (
    last[:1] + [b_capture] + last[1:] + [b_refused, b_open, b_other_way, b_flip, b_cured, b_closed]
)
steps += [c_drag, c_dragged, c_undone, d_resize, d_resized]
steps += [e_save, e_open, e_drive, e_type, e_driven, e_done]

h.run("four_bar_clicks", steps, paced_by="state")
