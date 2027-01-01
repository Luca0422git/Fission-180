# SPDX-License-Identifier: LGPL-2.1-or-later
"""The big pictures of the GitHub page (README.md), chapter by chapter: tools/fission180/screenshots.sh runs one chapter
of these per start of Fission 180 (scenarios/readme_shots.py with FISSION180_README_SHOTS=<chapter>), at a window of
1480 x 925 on a screen of twice the points, so that the pictures are sharp on every screen.

The designs are made up (readme_designs.py) and built once: they stay in FISSION180_README_DESIGNS, later chapters open
them there. The pictures (<name>.png: the window, nothing else) go to FISSION180_README_RAW, the frames of a moving one
to a folder <name>/ in it.

    build     the gearbox being built, then turning (frames)     sketch   a sketch with its dimensions
    explode   the gearbox taken apart in ANIMATION
    study     a stress study's result                            drawing  a drawing sheet with dimensions
    board     the circuit board, flat and in 3D                  milling  toolpaths over a part
    render    a path-traced picture (no window in it)            neon     the Neon Lights look
    headset   the gearbox in VR
"""

import functools
import math
import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from fission180 import screens
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import readme_designs as designs

WINDOW = (1480, 925)
RAW = os.environ.get("FISSION180_README_RAW") or os.environ.get("FISSION180_SMOKE_OUT", ".")
DESIGNS = os.environ.get("FISSION180_README_DESIGNS") or os.path.join(RAW, "designs")
GEARBOX, BRACKET, PLATE, BOARD = "Planetary Gearbox", "Wall Bracket", "Bearing Plate", "Fan Controller"
s = {}


# -- helpers ----------------------------------------------------------------------------------
def tools():
    if "tools" not in s:
        from fission180.ai import bridge

        s["tools"] = designs.Tools(lambda name, args: bridge.call(name, args, from_chat=True))
    return s["tools"]


def window():
    """The main window at the pictures' size, on a screen that is bigger."""
    main = Gui.getMainWindow()
    main.showNormal()
    main.setGeometry(0, 0, *WINDOW)


def quiet():
    """Nothing in the picture that the chapter did not mean: no AI panel (every tool call opens it), nothing picked,
    the pointer away."""
    from fission180 import ai_panel_ui

    if ai_panel_ui.is_shown():
        ai_panel_ui.toggle()
    Gui.Selection.clearSelection()
    Gui.Selection.clearPreselection()


def whole():
    """The whole design is what is worked on (nothing see-through), its joints' signs off, the browser's long lists
    closed: a tidy window."""
    from fission180 import browser_ui, components_ui

    components_ui.activate(None)
    hide = [o.Name for o in App.ActiveDocument.Objects if o.TypeId == "Assembly::JointGroup"]
    for name in hide:
        App.ActiveDocument.getObject(name).Visibility = False
    browser = browser_ui.widget()
    keep = ("component:",)
    for item, _obj, _kind, key in list(browser._row_list):
        if item.isExpanded() and item.parent() is not None and (
                key.startswith(keep) or key.startswith(("joints", "bodies:", "sketches:"))) :
            item.setExpanded(False)
    quiet()


def fresh():
    """Every design closed: the next chapter's window shows only its own."""
    if Gui.ActiveDocument is not None and Gui.ActiveDocument.getInEdit():
        Gui.ActiveDocument.resetEdit()
    for name in list(App.listDocuments()):
        if name in App.listDocuments():
            Gui.getDocument(name).Modified = False
            App.closeDocument(name)


def no_note():
    """The note beside the pointer ("Saved ...") gone."""
    from fission180 import commands

    commands._TOLD["show"] = None
    QtWidgets.QToolTip.hideText()


no_note.done = lambda: not QtWidgets.QToolTip.isVisible()
no_note.done_what = "the note beside the pointer to go"


def grab():
    main = Gui.getMainWindow()
    corner = main.mapToGlobal(QtCore.QPoint(0, 0))
    return screens.of(main).grabWindow(0, corner.x(), corner.y(), main.width(), main.height())


def picture(name):
    os.makedirs(RAW, exist_ok=True)
    path = os.path.join(RAW, name + ".png")
    h.check("the picture %s is written" % name, grab().save(path), path)


def shoot(name):
    def step():
        picture(name)

    step.__name__ = "shoot_" + name
    return step


def drawn():
    h.view_drawn("the 3D view to draw what is shown now")


def path_of(name):
    return os.path.join(DESIGNS, name + ".FCStd")


def design(name, *makers):
    """The step that brings a made-up design in front: opened when it was built before, else built and saved."""

    def step():
        t, began = tools(), time.monotonic()
        if os.path.isfile(path_of(name)):
            App.setActiveDocument(App.openDocument(path_of(name)).Name)
        else:
            for make in makers:
                make(t)
            look()
            whole()
            os.makedirs(DESIGNS, exist_ok=True)
            h.fit()
            t("save_as", path=path_of(name), overwrite=True)
        whole()
        h.fit()
        print("[Fission 180] readme: %s after %.0f s" % (name, time.monotonic() - began), flush=True)

    step.__name__ = "design_" + name.replace(" ", "_")
    step.timeout_s = 290
    return step


def look(**more):
    """Edges, soft shadows in the corners, smooth lines."""
    given = {"visual_style": "Shaded with Visible Edges Only", "effects": ["ambient_occlusion", "anti_aliasing"]}
    given.update(more)
    tools()("display_settings", **given)


def turned(across, down):
    """The camera on the whole design, `across` degrees round from the front and `down` degrees from above."""
    def step():
        around = App.Rotation(App.Vector(0, 0, 1), across)
        tilt = App.Rotation(App.Vector(1, 0, 0), 90 - down)
        h.view().setCameraOrientation(around.multiply(tilt).Q)
        h.view().fitAll()

    step.__name__ = "turned_%d_%d" % (across, down)
    return step


def middle(across, up):
    """The picture moved: `across` and `up` in hundredths of the view's height."""
    def step():
        camera = h.view().getCameraNode()
        turn = App.Rotation(*camera.orientation.getValue().getValue())
        high = camera.height.getValue() / 100.0
        go = turn.multVec(App.Vector(-across * high, -up * high, 0))
        camera.position = tuple(App.Vector(*camera.position.getValue().getValue()) + go)

    step.__name__ = "middle"
    return step


def closer(factor):
    def step():
        camera = h.view().getCameraNode()
        if hasattr(camera, "height"):
            camera.height = camera.height.getValue() / factor

    step.__name__ = "closer"
    return step


def shown(workspace, tab=None):
    def step():
        tools()("show_workspace", **({"workspace": workspace, "tab": tab} if tab else {"workspace": workspace}))
        quiet()

    step.__name__ = "show_" + workspace
    step.timeout_s = 120
    return step


def frame(name):
    """One more picture of a moving one."""
    folder = os.path.join(RAW, name)
    os.makedirs(folder, exist_ok=True)
    s[name] = s.get(name, 0) + 1
    grab().scaledToWidth(1660, QtCore.Qt.SmoothTransformation).save(os.path.join(folder, "%03d.png" % s[name]))


# -- the chapters -------------------------------------------------------------------------------
def build():
    """The timeline's marker from the start to the end, a step a picture; then the input shaft turns."""
    def back():
        s["camera"] = h.view().getCamera()
        tools()("roll_timeline", to="start")
        quiet()
        h.view().setCamera(s["camera"])

    def onward():
        if s.get("at_end"):
            return
        s["at_end"] = "already there" in tools()("roll_timeline", to="next")
        quiet()
        h.view().setCamera(s["camera"])

    def keep():
        frame("build")

    def end():
        tools()("roll_timeline", to="end")
        quiet()
        h.view().setCamera(s["camera"])

    def turning(k):
        def step():
            tools()("drive_joint", joint=s["sun"], angle=6.0 * k)
            quiet()

        step.__name__ = "turn_%d" % k
        step.timeout_s = 60
        return step

    def find_sun():
        with open(os.path.join(RAW, "build", "turning.txt"), "w", encoding="utf-8") as handle:
            handle.write(str(s["build"]))  # (front_page_pictures.py: the frames after this one go quicker)
        s["sun"] = next(o.Name for o in App.ActiveDocument.Objects if o.Label == "Revolute 1")  # (designs.motion's first)

    steps = [window, design(GEARBOX, designs.gearbox, designs.motion), no_note, turned(38, 36), closer(1.3), middle(0, 3),
             back, keep]
    for _k in range(int(os.environ.get("FISSION180_README_STEPS", "90"))):
        steps += [onward, keep]
    steps += [end, keep, find_sun]
    for k in range(1, int(os.environ.get("FISSION180_README_TURNS", "60")) + 1):
        steps += [turning(k), keep]
    for one in (back, onward, end):
        one.timeout_s = 120
    return steps


def sketch():
    def draw():
        s["sketch"] = designs.lever_sketch(tools()).Name
        quiet()

    def edit():
        Gui.ActiveDocument.setEdit(App.ActiveDocument.getObject(s["sketch"]))

    def face_on():
        """The lever in the middle of what the palette leaves free."""
        h.view().viewTop()
        camera = h.view().getCameraNode()
        camera.height = 128.0
        camera.position = (76.0, 0.0, camera.position.getValue().getValue()[2])

    return [window, draw, edit, face_on, shoot("sketch")]


def explode():
    def apart():
        t = tools()
        part = {o.Label: o.Name for o in App.ActiveDocument.Objects}
        t("anim_storyboard", action="new", name="Exploded view")
        t("anim_view", at=0, view="iso")
        up = [("Cover", 95), ("Sun gear", 62), ("Planet 1", 38), ("Planet 2", 38), ("Planet 3", 38), ("Ring gear", 14)]
        for k, (name, far) in enumerate(up):
            t("anim_manual_explode", at=1.0 + 0.5 * k, picks=[{"of": part[name], "axis": "Z+"}], distance=far, trails=True)
        t("anim_manual_explode", at=4.0, picks=[{"of": part["Housing"], "axis": "Z-"}], distance=40, trails=True)
        t("anim_view", at=5, direction=[1, -1, 0.55], zoom=1.05)

    apart.timeout_s = 200

    def lifted():
        """The 3D view draws the cover up in the air (a design that is still settling puts it back for a moment)."""
        from fission180 import animation_view

        doc = App.ActiveDocument
        cover = next(o for o in doc.Objects if o.Label == "Cover")
        there = animation_view.shown_placement(doc, cover.Name)
        return there is not None and there.Base.z - cover.Placement.Base.z > 90

    def at_the_end():
        from fission180 import animation_ui

        animation_ui.set_recording(False)
        animation_ui.to_end()

    at_the_end.done = lambda: not h._recomputing()
    at_the_end.done_what = "no design recomputing"

    def apart_on_screen():
        from fission180 import animation_ui

        animation_ui.refresh_view(camera=True, force=True)
        h.view_drawn("the 3D view to draw the parts taken apart")
        h.check("the picture has the parts taken apart", lifted())
        picture("explode")

    return [window, design(GEARBOX, designs.gearbox, designs.motion), apart, no_note, shown("animation"), at_the_end,
            apart_on_screen]


def study():
    def solve():
        t = tools()
        designs.study(t)
        t("solve_study", timeout=280)

    solve.timeout_s = 290

    def results():
        look(visual_style="Shaded")
        tools()("show_study_results", result="von_mises", deformation="adjusted", view="iso", min_max=True, legend_range=[0, 60])
        quiet()

    return [window, design(BRACKET, designs.bracket), solve, shown("simulation", "results"), results, no_note, closer(1.3), middle(8, 0),
            shoot("study")]


def drawing():
    def sheet():
        designs.plate_drawing(tools())

    sheet.timeout_s = 200
    return [window, design(PLATE, designs.plate), no_note, sheet, shown("drawing"), shoot("drawing")]


def board():
    return [window, design(BOARD, designs.fan_controller), no_note, shown("electronics", "pcb"), shoot("board"), shown("electronics", "board_3d"), whole, h.fit, turned(28, 48), closer(1.15),
            shoot("board_3d")]


def milling():
    def paths():
        designs.milling(tools())
        quiet()

    paths.timeout_s = 200

    def picked():
        """The toolpaths of the rows picked in the browser are drawn: all but Face's, which would cover the others."""
        from fission180 import browser_ui, manufacture_ui

        cam, doc, widget = manufacture_ui._cam(), App.ActiveDocument, browser_ui.widget()
        ops = [o for o in doc.Objects if cam.is_op(o) and "Face" not in o.Label]
        widget.refresh(force=True)
        widget.clearSelection()
        for op in ops:
            widget.item_for("sim_cam_op:" + op.Name).setSelected(True)
        manufacture_ui.show_ops(doc, [op.Name for op in ops])
        h.check("the toolpaths are drawn", manufacture_ui.shown_ops(doc) == ops, [o.Label for o in ops])

    return [window, design(PLATE, designs.plate), shown("manufacture"), paths, no_note, turned(-35, 40), closer(1.2), picked,
            drawn, shoot("milling")]


def render():
    def trace():
        t = tools()
        t("scene_settings", environment="strips", rotation=60, background="color", color="#20262f", ground=True,
          reflections=True, camera="perspective", focal_length=70)
        t("render_picture", path=os.path.join(RAW, "render.png"), direction=[1, -1.3, 0.95], width=2000, height=1240,
          quality=os.environ.get("FISSION180_README_QUALITY", "standard"), overwrite=True, timeout=3000)

    trace.timeout_s = 3000
    return [window, design(GEARBOX, designs.gearbox, designs.motion), trace]


def neon():
    def lights():
        from fission180 import neon_settings, theme

        neon_settings.put("Preset", os.environ.get("FISSION180_README_NEON", neon_settings.get("Preset")))
        theme.set_theme("neon")
        quiet()

    lights.timeout_s = 120

    def dark():
        from fission180 import theme

        theme.set_theme("dark")

    return [window, design(GEARBOX, designs.gearbox, designs.motion), lights, no_note, turned(38, 36), closer(1.3), middle(0, 3),
            shoot("neon"), dark]


def headset():
    """What a person with the headset sees: VR's own scene, drawn for one eye (vr_shot.py), with pretend hands."""
    from Fission180Tests.gui import fake_xr, vr_drive, vr_shot

    def start():
        from fission180 import vr_input, vr_view

        vr_view.XR_MODULE = fake_xr.FakeXR()
        s["hands"] = vr_input.TEST = vr_drive.Hands()
        s["hands"].then(2, left=dict(at=(-0.24, -0.30, -0.42)), right=dict(at=(0.24, -0.26, -0.42)))
        Gui.runCommand("Fission180_VR")

    def running():
        from fission180 import vr_view

        return vr_view.running() and vr_view.STATE["frames"] >= 30 and vr_view.context().room.placed

    start.done = running
    start.done_what = "VR running"

    def big():
        """As big as a person makes it with both grips, in front of them on a table's height."""
        from fission180 import vr_math, vr_view

        context = vr_view.context()
        vr_math.fit_in_front(context.world, context.frame.head, 112.0)
        x, y, z = context.world.position
        context.world.position = (x, y - 0.17, z)

    def sky(name):
        def step():
            from fission180 import vr_settings, vr_view

            vr_settings.set_skybox(name)
            vr_view.context().apply_settings()

        step.__name__ = "sky_" + name
        return step

    def eye(name, **how):
        def step():
            from fission180 import vr_view

            vr_view.context().room.ruler.removeAllChildren()  # (the 10 cm ruler would run off the picture's edge)
            path = os.path.join(RAW, name + ".png")
            ok, words = vr_shot.shoot(path, size=(4800, 3000), **how)
            picture = QtGui.QImage(path)  # (drawn twice as big, for smooth edges)
            if ok:
                picture.scaled(2400, 1500, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation).save(path)
            h.check("the picture %s is drawn" % name, ok, words)

        step.__name__ = "eye_" + name
        return step

    def hands(**to):
        def step():
            s["hands"].then(12, **to)

        step.__name__ = "hands"
        step.done = lambda: s["hands"].done()
        step.done_what = "the pretend hands"
        return step

    seen = dict(fov=77, down=17)
    shots = [window, design(GEARBOX, designs.gearbox, designs.motion), start, big,
             hands(left=dict(at=(-0.31, -0.25, -0.40), turn=_aimed(-25, 20)), right=dict(at=(0.31, -0.25, -0.40), turn=_aimed(58, -8)))]
    return shots + [sky("vaporwave"), hands(), eye("headset", **seen)]


def _aimed(left, up):
    """A hand's turn: so many degrees to the left and up."""
    from fission180 import vr_math as m

    return tuple(m.qmul(m.axis_angle((0.0, 1.0, 0.0), math.radians(left)), m.axis_angle((1.0, 0.0, 0.0), math.radians(up))))


CHAPTERS = {f.__name__: f for f in (build, sketch, explode, study, drawing, board, milling, render, neon, headset)}


def _told(step):
    """A step that fails says so and lets the next pictures come."""
    @functools.wraps(step)
    def run():
        try:
            step()
        except Exception:
            print(traceback.format_exc(), flush=True)
            h.check("%s works" % step.__name__, False, traceback.format_exc()[-1500:])

    return run


def steps(wanted):
    """The steps of the chapters named in `wanted` ("build,sketch")."""
    made = []
    for name in [one.strip() for one in wanted.split(",") if one.strip()]:
        made += ([fresh] if made else []) + CHAPTERS[name]()
    return [_told(step) for step in made]
