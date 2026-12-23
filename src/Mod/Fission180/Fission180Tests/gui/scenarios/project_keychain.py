# SPDX-License-Identifier: LGPL-2.1-or-later
"""A whole project in the window: a key chain with a name on it, in four versions (project_steps).

A  Change Parameters: word (a text) = LUCA, thick = 3 mm.
B  A plate 60 x 24 with a hole of 5, extruded by `thick`; the word as a sketch text on its top, extruded 1 mm.
C  Configurations by `word`: LUCA, ANNA, BOB (a letter with holes) and KEYS; each one's letters by the area of
   the same letters as Qt draws them.
D  Export Configurations: four STEP and four 3MF, read back.
E  A drawing (60 x 24) and a photo.
F  Saved, closed, opened; thick 3 -> 5: every letter still 1 mm on the top.
"""

import math
import os

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import project_steps as ps
from Fission180Tests.gui import stranger_input as p
from Fission180Tests.gui import text_input as ti

b.beginner()
s = b.s
WORDS = ("LUCA", "ANNA", "BOB", "KEYS")
HOLE = math.pi * 2.5**2
HIGH = 9.0


def ink(word):
    """mm2 of the word's letters, drawn by Qt in the text's own font, HIGH mm of type."""
    from PySide import QtGui

    from fission180 import text

    # (the very file the text uses: the tests' screen knows one family only, and Qt took that one)
    info = text.resolve_font(text.spec_of(text.texts_of(s["sketch"])[0])["font"])[0]
    number = QtGui.QFontDatabase.addApplicationFont(info.path)
    font = QtGui.QFont(QtGui.QFontDatabase.applicationFontFamilies(number)[0])
    font.setPixelSize(1000)
    path = QtGui.QPainterPath()
    path.addText(0, 0, font, word)
    scale = HIGH / 1000.0  # (Height is the size of the type, as in a text program)
    area = 0.0
    for polygon in path.simplified().toSubpathPolygons():
        points = [(q.x(), q.y()) for q in polygon]
        area += sum(u[0] * v[1] - v[0] * u[1] for u, v in zip(points, points[1:] + points[:1])) / 2.0
    return abs(area) * scale * scale


def a_start():
    b.start("project-keychain")
    b.new_design()
    b.save_as_new("Keychain")


def b_plate():
    p.begin("Key chain")
    p.plane("XY")
    p.frame(-35, -20, 35, 20)
    p.key("r")
    p.exact(-30, -12)
    p.exact(30, 12)
    p.key("escape")
    p.key("c")
    p.exact(-25, 0)
    p.typed("5\n")
    p.key("escape")
    p.finish()
    p.key("e")
    if not b.panel().profiles:
        p.on_part(0, 5, 0)
    b.finish_with("thick")
    want = 3 * (60 * 24 - HOLE)
    h.check("B: the plate by hand", b.near(b.volume(), want, 1e-3), (b.volume(), want))


def b_top():
    b.ribbon("Create Sketch")
    h.settle()
    p.on_part(0, 5, 3)


b_top.done = lambda: h.in_sketch() is not None
b_top.done_what = "a sketch on the plate's top"


def b_word():
    s["sketch"] = h.in_sketch()
    p.frame(-35, -20, 35, 20)
    ti.open_text_tool()
    h.settle()
    p.exact(-18, 6)
    p.exact(28, -6)
    ti.type_text("word")
    ti.type_field(ti.dialog().height, "9")
    h.settle()
    h.shot("text")
    ti.ok()
    h.settle()
    found = ti.texts(s["sketch"])
    h.check("B: the text is there", len(found) == 1, found)
    p.finish()


def letters():
    """A spot in the ink of the first letter, in the design."""
    from fission180 import sketch_regions, text

    face = max(text.texts_of(s["sketch"])[0].Shape.Faces, key=lambda f: f.Area)
    return sketch_regions.inner_point(face)


def b_letters():
    p.key("e")
    spot = letters()
    if not b.panel().profiles:
        p.on_part(spot.x, spot.y, 3)
    p.note("B: %d picked, %s" % (len(b.panel().profiles), b.said()))
    b.finish_with("1")
    by_word("LUCA", 3)
    p.end()
    h.shot("part")
    b.say_nothing_wrong("B")


def by_word(word, thick):
    want = thick * (60 * 24 - HOLE) + ink(word)
    h.check("%s, %g thick: the volume by Qt's letters" % (word, thick), abs(b.volume() - want) < 0.005 * ink(word),
            (b.volume(), want, ink(word)))  # fmt: skip


def check(word, thick=3):
    def look():
        by_word(word, thick)
        s.setdefault("volumes", {})[word] = b.volume()
        b.say_nothing_wrong(word)

    return look


def d_files():
    for ending, read in ((".step", ps.step_volumes), (".3mf", ps.print_volumes)):
        names = sorted(n for n in os.listdir(ps.out("files")) if n.endswith(ending))
        h.check("D: four%s files" % ending, len(names) == 4, names)
        for word in WORDS:
            name = next((n for n in names if word in n), None)
            got = sum(read(os.path.join(ps.out("files"), name))) if name else 0
            h.check("D: %s holds %s" % (name, word), abs(got - s["volumes"][word]) < 0.5, (got, s["volumes"][word]))


def e_sheet(view):
    wide, high = ps.extent(view)
    h.check("E: the sheet shows 60 x 24", b.near(wide, 60, 1e-2) and b.near(high, 24, 1e-2), (wide, high))


def f_opened():
    s["sketch"] = next(o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject"
                       and ti.texts(o))  # fmt: skip
    by_word("LUCA", 3)


def f_thick():
    h.shot("thick")
    check("LUCA", 5)()
    top = max(box.ZMax for _l, _v, box in b.solids())
    h.check("F: the letters end 6 up", b.near(top, 6, 1e-4), top)


h.run(
    "project_keychain",
    [a_start]
    + ps.new_parameters(("word", "Text", "LUCA"), ("thick", "mm", "3"))
    + [b_plate, b_top, b_word, b_letters]
    + ps.configured(lambda a: a.get("name") == "word", [{0: x, 1: x} for x in WORDS[1:]], first=WORDS[0])
    + [y for n, x in enumerate(WORDS) for y in ps.activate(n, check(x))]
    + ps.activate(0, check("LUCA"))
    + [ps.table_close]
    + ps.export_configurations("STEP", "files")
    + ps.export_configurations("3MF", "files")
    + [d_files]
    + ps.drawing("E", e_sheet)
    + ps.picture("keychain.png")
    + ps.reopened("Keychain")
    + [f_opened]
    + ps.change_parameter("thick", "5")
    + [f_thick]
    + [ps.table_open]
    + ps.activate(2, check("BOB", 5))
    + [ps.table_close],
    paced_by="state",
)
