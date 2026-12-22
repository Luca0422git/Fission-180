import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets
from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import cam_steps as cam
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import x_input as x

b.beginner()
count = [0]
real_widget, real_x = b.click_widget, x.click
def cw(*a, **k):
    count[0] += 1
    return real_widget(*a, **k)
def cx(*a, **k):
    count[0] += 1
    return real_x(*a, **k)
b.click_widget, x.click = cw, cx

def look(name):
    h.settle()
    print("WALK %s: clicks %d; tab %s; buttons %s" % (name, count[0], getattr(getattr(b.panel(), "tabs", None), "currentIndex", lambda: None)(), sorted(b.buttons())[:60]), flush=True)
    print("WALK %s SAID: %s" % (name, b.said()), flush=True)
    h.shot(name)

def part():
    b.start("walk")
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Plate")
    cam.plate(doc)
    h.fit()

def enter():
    cam.enter()
    look("1-workspace")

def setup():
    count[0] = 0
    b.ribbon("New Setup")
    look("2-setup")

def setup_ok():
    b.button("OK")
    look("3-setup-ok")

def face():
    b.ribbon("Face")
    look("4-face")

def face_ok():
    b.button("OK")
    look("5-face-ok-too-early")

def face_tool():
    b.click_widget(cam.panel().tool_button)
    h.wait_for(lambda: cam.library() is not None, "library")
    look("6-library")

def face_row():
    names = cam.library().tool_names()
    print("WALK tools", names)
    table = cam.library().table
    b.click_widget(table.viewport(), table.visualItemRect(table.item(0, 1)).center())
    look("7-library-picked")
    b.button("Select")
    look("8-face-tool")

def face_done():
    b.button("OK")
face_done.done = cam.generated
face_done.done_what = "made"

def after_face():
    look("9-face-made")
    print("WALK state", [(o.Label, cam.cam().state(o)) for o in cam.operations()])

def pocket():
    b.ribbon("2D Pocket")
    look("10-pocket")

def pocket_tool():
    cam.tab("Tool")
    b.click_widget(cam.panel().tool_button)
    h.wait_for(lambda: cam.library() is not None, "library")
    look("11-library")
    table = cam.library().table
    r = next(i for i, t in enumerate(cam.library().shown) if t["name"].startswith("6 mm flat"))
    table.scrollToItem(table.item(r, 1))
    h.settle()
    b.click_widget(table.viewport(), table.visualItemRect(table.item(r, 1)).center(), twice=True)
    look("12-pocket-tool")

def pocket_pick():
    x.click(h.screen_point(App.Vector(30, 30, 5)))
    look("13-pocket-picked")

def pocket_done():
    b.button("OK")
pocket_done.done = cam.generated
pocket_done.done_what = "made"

def drill():
    look("14-pocket-made")
    b.ribbon("Drill")
    look("15-drill")

def drill_tool():
    cam.tab("Tool")
    b.click_widget(cam.panel().tool_button)
    h.wait_for(lambda: cam.library() is not None, "library")
    look("16-library")
    table = cam.library().table
    r = next(i for i, t in enumerate(cam.library().shown) if t["name"].startswith("6 mm"))
    table.scrollToItem(table.item(r, 1))
    h.settle()
    b.click_widget(table.viewport(), table.visualItemRect(table.item(r, 1)).center(), twice=True)
    look("17-drill-tool")

def drill_pick():
    face = cam.hole_faces()[0]
    x.click(h.screen_point(cam.hole_point(cam.body(), face)))
    look("18-drill-picked")

def drill_done():
    b.button("OK")
drill_done.done = cam.generated
drill_done.done_what = "made"

def simulate():
    look("19-drill-made")
    print("WALK state", [(o.Label, cam.cam().state(o)) for o in cam.operations()])
    b.ribbon("Simulate")
    h.wait_for(lambda: cam.player() is not None, "player")
    look("20-simulate")

def post():
    b.button("Close")
    look("21-closed")
    b.ribbon("Post Process")
    h.wait_for(lambda: cam.post_dialog() is not None, "post")
    look("22-post")

h.run("zz_walk", [part, enter, setup, setup_ok, face, face_ok, face_tool, face_row, face_done, after_face, pocket, pocket_tool, pocket_pick, pocket_done, drill, drill_tool, drill_pick, drill_done, simulate, post], paced_by="state")
