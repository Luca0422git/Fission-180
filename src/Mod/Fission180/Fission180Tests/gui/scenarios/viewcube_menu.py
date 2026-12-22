# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ViewCube's right-click menu, Ctrl+Alt+V, and the cube following Fission 180 on and off.

A block 40 x 30 x 10, isometric view. Right-click the cube: Fission 180's menu (Go Home,
Orthographic, Perspective, Set Current View as Home, Reset Home), Orthographic ticked, and
not the marking menu of the 3D view; a right click on a see-through corner of the cube's
square is the view's (marking menu). Perspective: the camera is a perspective one (ticked
in the menu next time); Orthographic: back. From FRONT, Go Home: the isometric view.
RIGHT, Set Current View as Front: the AI's front and top views and its picture, Named Views, the
panes of Multiple Views and a drawing's base view all take that front; Reset Front.
Ctrl+Alt+V hides the cube, again shows it. Switching to the Part Design workbench (Fission 180
off): no Fission 180 cube, FreeCAD's own NaviCube is back; back to Fission 180: the other way."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import viewcube_input as vc

st = {}
ISO = App.Rotation(0.4247081321999479, 0.1759200437218226, 0.339851090706265, 0.8204732639190053)
ENTRIES = [
    "Go Home",
    "Orthographic",
    "Perspective",
    "Perspective with Ortho Faces",
    "Set Current View as Home",
    "Reset Home",
    "Set Current View as Front",
    "Set Current View as Top",
    "Reset Front",
]


def setup():
    vc.setup("ViewCubeMenu")


def menu():
    from fission180 import marking_menu

    marking_menu._last_menu["widget"] = None
    result = vc.menu_texts()
    texts = [t for t, _ in result["texts"]]
    h.check("right-click on the cube opens the ViewCube menu", texts == ENTRIES, result)
    h.check("Orthographic is ticked", result["checked"] == ["Orthographic"], result["checked"])
    h.check(
        "the 3D view's marking menu did not open",
        marking_menu._last_menu["widget"] is None,
    )


def corner_right_click():
    """A right click on a see-through corner of the cube's square is for the 3D view."""
    from fission180 import marking_menu

    marking_menu._last_menu["widget"] = None
    cube = vc.cube()
    seen = []

    def close_cube_menu():  # only if the cube's menu wrongly opened (it would wait forever)
        for w in QtWidgets.QApplication.topLevelWidgets():
            if w.objectName() == "Fission180ViewCubeMenu" and w.isVisible():
                seen.append(w)
                w.close()

    def cube_menu_open():
        return any(
            w.objectName() == "Fission180ViewCubeMenu" and w.isVisible()
            for w in QtWidgets.QApplication.topLevelWidgets()
        )

    # set up before the right click (a menu that opens runs its own loop), dropped after it
    watch = h.when(cube_menu_open, close_cube_menu, "the right click to be handled")
    corner = QtCore.QPoint(cube.width() - 3, cube.height() - 3)
    h.check("nothing of the cube is drawn in that corner", cube.hit(corner.x(), corner.y()) is None)
    try:
        vc._open_menu(cube, corner)
        h.settle("the right click to be handled")
    finally:
        watch["cancelled"] = True
    st["marking"] = marking_menu._last_menu["widget"]
    st["marking_shown"] = st["marking"] is not None and st["marking"].isVisible()
    st["cube_menu"] = seen


def corner_done():
    menu = st["marking"]
    h.check(
        "a right click on a see-through corner opens the view's marking menu",
        st["marking_shown"],
    )
    h.check("and not the ViewCube menu", not st["cube_menu"])
    if menu is not None and menu.isVisible():
        QtTest.QTest.keyClick(menu, QtCore.Qt.Key_Escape)


def perspective():
    result = vc.choose(["Perspective"])
    h.check("Perspective chosen from the menu", result["ok"], result)


def perspective_done():
    h.check("the camera is perspective", h.view().getCameraType() == "Perspective")
    h.shot("1-perspective")
    result = vc.menu_texts()
    h.check("Perspective is ticked now", result["checked"] == ["Perspective"], result["checked"])
    vc.choose(["Orthographic"])


def orthographic_done():
    h.check("the camera is orthographic again", h.view().getCameraType() == "Orthographic")
    vc.click("front")


def go_home():
    h.check("at FRONT", vc.looks_along((0, 1, 0)), vc.describe())
    result = vc.choose(["Go Home"])
    h.check("Go Home chosen from the menu", result["ok"], result)


def go_home_done():
    h.check("Go Home turns to the isometric view", vc.turned(ISO) < 0.01, vc.describe())


def right():
    vc.click("right")


def other_front():
    h.check("at RIGHT", vc.looks_along((-1, 0, 0)), vc.describe())
    result = vc.choose(["Set Current View as Front"], on="right")
    h.check("Set Current View as Front chosen", result["ok"], result)


def _ai(tool, args):
    from fission180.ai import bridge

    answer = bridge.call(tool, args, from_chat=True)
    h.check("AI %s %s" % (tool, args), not answer.get("is_error"), str(answer)[:300])
    return answer


def ai_front():
    """(In this order: each view starts from another one.)"""
    from fission180 import drawing, viewcube_ui, viewports_ui

    for name, way in (("top", (0, 0, -1)), ("left", (0, 1, 0)), ("front", (-1, 0, 0))):
        _ai("set_view", {"orientation": name})
        h.check("AI's %s is the cube's" % name, vc.looks_along(way), vc.describe())
    _ai("set_view", {"orientation": "top"})
    _ai("screenshot", {"view": "front", "width": 64, "height": 64})
    h.check("AI's screenshot from the front", vc.looks_along((-1, 0, 0)), vc.describe())
    _ai("set_view", {"orientation": "home"})
    home = App.Rotation(*viewcube_ui.home_of(App.ActiveDocument)["rotation"])
    h.check("AI's home is the cube's Home", vc.turned(home) < 0.01, vc.describe())
    viewports_ui._turn(h.view(), "front")
    h.check("Multiple Views: the front pane", vc.looks_along((-1, 0, 0)), vc.describe())
    body = next(o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body")
    way, across = drawing.orientation_axes("Front", [body])
    h.check("a drawing's base view", max(map(abs, map(float.__sub__, way, (1.0, 0.0, 0.0)))) < 1e-9, way)
    h.check("...upright", abs(across[1] - 1) < 1e-9, across)
    _ai("named_view", {"action": "delete", "name": "front"})
    _ai("set_view", {"orientation": "front"})
    h.check("front is the old one again", vc.looks_along((0, 1, 0)), vc.describe())


def hide():
    from fission180 import shortcuts

    h.check(
        "Ctrl+Alt+V is bound to Show/Hide ViewCube",
        shortcuts.bound_keys().get("CTRL+ALT+V") == "Fission180_ToggleViewCube",
        shortcuts.bound_keys().get("CTRL+ALT+V"),
    )
    h.press(QtCore.Qt.Key_V, QtCore.Qt.ControlModifier | QtCore.Qt.AltModifier)


def hidden():
    cube = vc.cube()
    h.check("Ctrl+Alt+V hides the cube", cube is not None and not cube.isVisible())
    h.shot("2-hidden")
    h.press(QtCore.Qt.Key_V, QtCore.Qt.ControlModifier | QtCore.Qt.AltModifier)


def shown():
    cube = vc.cube()
    h.check("Ctrl+Alt+V again shows it", cube is not None and cube.isVisible())
    Gui.activateWorkbench("PartDesignWorkbench")


def freecad_cube():
    cube = vc.cube()
    h.check("without Fission 180 there is no Fission 180 cube", cube is None or not cube.isVisible())
    h.check(
        "and FreeCAD's NaviCube is back",
        h.view().getViewer().isEnabledNaviCube(),
    )
    h.shot("3-freecad")
    Gui.activateWorkbench("Fission180Workbench")


def back_in_fission180():
    cube = vc.cube()
    h.check("back in Fission 180 the ViewCube is there", cube is not None and cube.isVisible())
    h.check("and FreeCAD's NaviCube is hidden again", not h.view().getViewer().isEnabledNaviCube())


h.run(
    "viewcube_menu",
    [
        setup,
        menu,
        corner_right_click,
        corner_done,
        perspective,
        perspective_done,
        orthographic_done,
        go_home,
        go_home_done,
        right,
        other_front,
        ai_front,
        hide,
        hidden,
        shown,
        freecad_cube,
        back_in_fission180,
    ],
    paced_by="state",
)
