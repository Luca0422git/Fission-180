# SPDX-License-Identifier: LGPL-2.1-or-later
"""Theme tables of the Configuration Table (gap G-66) with real input.

The part: a 40 x 20 x 10 block, configurations Short (40 mm) and Long (60 mm), columns for its
width, material and appearance (materials and appearances have theme tables by themselves).

A  The table shows a Material Theme and an Appearance Theme column, with their tables below.
B  Material Theme table: right-click its row > Duplicate; the new theme gets PLA from the list;
   Long picks "Theme 2": the design (Short) is still steel. Click Long active: PLA.
C  Select the width column, Create Theme Table: a Custom Theme column, both sizes kept: the
   part is 12000 mm3; Short active: 8000.
D  In the theme table right-click the width column's title > Move to Top Table: as before.
E  A body's eye, clicked off in the browser: a Visibility column (Configure) says Hidden for
   the active configuration only.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import configurations_steps as cs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w

s = {}


def conf():
    from fission180 import configurations

    return configurations


def grids():
    return {g.owner.themes.tabText(i): g for i, g in enumerate(cs.table().grids())}


def key():
    from fission180 import material

    return material.key_of(App.ActiveDocument.getObject("Body")) or material.default_key()


def is_volume(what, wanted):
    got = h.solid_volume()
    h.check(what, abs(got - wanted) < 1e-3, (got, wanted))


def head(kind):
    table = conf().load(App.ActiveDocument)
    theme = [t for t in table["themes"] if t["kind"] == kind][0]
    return [c["id"] for c in table["columns"] if c.get("theme") == theme["id"]][0]


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    _doc, s["ids"] = cs.bracket(more=("material", "appearance"))
    h.fit()
    from fission180 import configurations_ui

    configurations_ui.show_table()


setup.done = lambda: cs.table() is not None
setup.done_what = "the table is open"


def a_check():
    h.check("A: two theme tables", list(grids()) == ["Material Theme", "Appearance Theme"], grids())
    heads = [
        cs.table().top.horizontalHeaderItem(c).text() for c in range(cs.table().top.columnCount())
    ]
    h.check("A: their columns", heads[2:] == ["width", "Material Theme", "Appearance Theme"], heads)
    grid = grids()["Material Theme"]
    s["theme1"] = grid.item(0, 0).data(QtCore.Qt.UserRole)
    cs.front(cs.table())
    w.right_click(grid.viewport(), cs.center(grid, s["theme1"]), "Duplicate")


a_check.done = lambda: grids()["Material Theme"].rowCount() == 2
a_check.done_what = "a second material theme"


def b_material():
    grid = grids()["Material Theme"]
    s["theme2"] = grid.item(1, 0).data(QtCore.Qt.UserRole)
    cs.pick(grid, s["theme2"], s["ids"]["material"], "PLA")


b_material.done = lambda: cs.text(
    grids()["Material Theme"], s["theme2"], s["ids"]["material"]
).startswith("PLA")
b_material.done_what = "the second theme says PLA"


def b_long():
    cs.pick(cs.table().top, s["ids"]["long"], head("material"), "Theme 2")


b_long.done = lambda: cs.text(cs.table().top, s["ids"]["long"], head("material")) == "Theme 2"
b_long.done_what = "Long takes Theme 2"


def b_activate():
    h.check("B: the design is still steel", key() == "steel", key())
    h.shot("B-themes")
    grid = cs.table().top
    cs.front(cs.table())
    w.click(grid.viewport(), cs.center(grid, s["ids"]["long"], None))


b_activate.done = lambda: key() == "pla"
b_activate.done_what = "the part is PLA"


def c_theme():
    is_volume("B: and 60 long", 12000)
    grid = cs.table().top
    w.click(grid.viewport(), cs.center(grid, s["ids"]["short"], s["ids"]["width"]))
    w.click(cs.table().theme_button)


c_theme.done = lambda: "Custom Theme" in grids()
c_theme.done_what = "a custom theme table"


def c_short():
    is_volume("C: nothing changed", 12000)
    grid = grids()["Custom Theme"]
    h.check("C: a theme for each width", grid.rowCount() == 2, grid.rowCount())
    top = cs.table().top
    w.click(top.viewport(), cs.center(top, s["ids"]["short"], None))


c_short.done = lambda: abs(h.solid_volume() - 8000) < 1e-3
c_short.done_what = "Short is active"


def d_back():
    h.check("C: steel again", key() == "steel", key())
    tabs = cs.table().themes
    tabs.setCurrentWidget(grids()["Custom Theme"])
    QtWidgets.QApplication.processEvents()
    header = grids()["Custom Theme"].horizontalHeader()
    x = header.sectionViewportPosition(1) + 20
    w.right_click(header.viewport(), QtCore.QPoint(x, header.height() // 2), "Move to Top Table")


d_back.done = lambda: "Custom Theme" not in grids()
d_back.done_what = "the custom theme table went"


def e_column():
    is_volume("D: as before", 8000)
    top = cs.table().top
    h.check("D: Long is 60", cs.text(top, s["ids"]["long"], s["ids"]["width"]) == "60 mm")
    doc = App.ActiveDocument
    s["eye"] = conf().add_columns(
        doc, [conf().aspect_for(doc, "visible", doc.getObject("Body"))]
    )[0]


e_column.done = lambda: cs.table().top.cell_of(s["ids"]["short"], s["eye"]) is not None
e_column.done_what = "the table shows the new column"


def e_eye():
    tree = Gui.getMainWindow().findChild(QtWidgets.QTreeWidget, "Fission180Browser")
    item = tree.row("Body")
    tree.scrollToItem(item)
    Gui.getMainWindow().activateWindow()
    w.click(tree.viewport(), tree.eye_point(item))


e_eye.done = lambda: cs.text(cs.table().top, s["ids"]["short"], s["eye"]) == "Hidden"
e_eye.done_what = "the active configuration says Hidden"


def e_check():
    h.check(
        "E: the other one is shown",
        cs.text(cs.table().top, s["ids"]["long"], s["eye"]) == "Shown",
    )
    top = cs.table().top
    cs.front(cs.table())
    w.click(top.viewport(), cs.center(top, s["ids"]["long"], None))


e_check.done = lambda: App.ActiveDocument.getObject("Body").ViewObject.Visibility
e_check.done_what = "Long shows the body"


def e_end():
    is_volume("E: Long", 12000)


h.run(
    "configurations_themes",
    [
        setup,
        a_check,
        b_material,
        b_long,
        b_activate,
        c_theme,
        c_short,
        d_back,
        e_column,
        e_eye,
        e_check,
        e_end,
    ],
    paced_by="state",
)
