# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quest mode's start-up steps (fission180/quest_mode.py at_gui_init and _launch) with stand-ins
for Qt and FreeCAD: a step that raises is told and the others still run; VR's start is scheduled
whatever fails after it; no window goes off the screen unless VR's start was scheduled and the
window hook is in (on the Quest, a failed step must never leave every window off the screen
with no VR). Runs without FreeCAD and without Qt."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import quest_mode  # noqa: E402
from fission180 import quest_mode_core as core  # noqa: E402


class Calls(list):
    def boom(self, name):
        def fn(*args, **kwargs):
            self.append(name)
            raise RuntimeError("%s broke" % name)

        return fn


class FakeSignal:
    def __init__(self, calls, name):
        self.calls, self.name = calls, name

    def connect(self, fn):
        self.calls.append((self.name, fn))


class FakeWidget:
    def __init__(self):
        self.attributes = {}

    def testAttribute(self, attribute):
        return self.attributes.get(attribute, False)

    def setAttribute(self, attribute, on=True):
        self.attributes[attribute] = on

    def isVisible(self):
        return True

    def findChildren(self, kind):
        return []


class FakeApp:
    def __init__(self, calls):
        self.calls = calls
        self.aboutToQuit = FakeSignal(calls, "aboutToQuit")
        self.applicationStateChanged = FakeSignal(calls, "applicationStateChanged")
        self.filters = []

    def setAutoSipEnabled(self, on):
        self.calls.append(("autoSip", on))

    def installEventFilter(self, hook):
        self.filters.append(hook)

    def topLevelWidgets(self):
        return []


def fake_qt(calls, app):
    QtCore = types.SimpleNamespace()
    QtCore.QObject = object
    QtCore.QEvent = types.SimpleNamespace(Show=17, Resize=14, Quit=20, Hide=18)
    QtCore.QCoreApplication = FakeApp
    QtCore.Qt = types.SimpleNamespace(WA_DontShowOnScreen=103, AA_DontUseNativeDialogs=23, Popup=9, NonModal=0)

    class QTimer:
        @staticmethod
        def singleShot(ms, fn):
            calls.append(("singleShot", ms, fn))

    QtCore.QTimer = QTimer

    class QApplication:
        @staticmethod
        def instance():
            return app

        @staticmethod
        def setAttribute(attribute, on):
            calls.append(("appAttribute", attribute, on))

    QtWidgets = types.SimpleNamespace(QApplication=QApplication)
    return QtCore, QtWidgets


class StepsTestBase(unittest.TestCase):
    def setUp(self):
        self.calls = Calls()
        self.app = FakeApp(self.calls)
        self.main = FakeWidget()
        self.warned = []
        self.saved = {}
        qt = fake_qt(self.calls, self.app)
        gui = types.ModuleType("FreeCADGui")
        gui.getMainWindow = lambda: self.main
        self.saved_modules = {"FreeCADGui": sys.modules.get("FreeCADGui")}
        sys.modules["FreeCADGui"] = gui
        self.patch("_qt", lambda: qt)
        self.patch("_warn_once", lambda what, exc: self.warned.append((what, str(exc))))
        self.patch("log", lambda text: None)
        self.patch("_hide_freecad_gl", lambda main: self.calls.append("hidden gl"))
        self.patch("_open_in_fission", lambda: self.calls.append("open in Fission"))
        self.patch("_one_gl_context", lambda: self.calls.append("one gl context"))
        self.patch("_quest_shell", lambda: self.calls.append("quest shell"))  # (real modules: not here)
        self.patch("_window_size", lambda: self.calls.append("window size"))  # (a real window's: WindowSizeTest)
        self.state = dict(quest_mode.STATE)
        quest_mode.STATE.update(mode=core.TEST_FAKE, checked=True, hook=None, off_screen=0,
                                gui_steps=None, launch_steps=None, launched=False, quitting=False,
                                restarts=None, watch=None)
        quest_mode._Hook.cls = None

    def patch(self, name, value):
        self.saved.setdefault(name, getattr(quest_mode, name))
        setattr(quest_mode, name, value)

    def tearDown(self):
        for name, value in self.saved.items():
            setattr(quest_mode, name, value)
        quest_mode.STATE.clear()
        quest_mode.STATE.update(self.state)
        quest_mode._Hook.cls = None
        for name, module in self.saved_modules.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module

    def scheduled(self):
        return [c for c in self.calls if isinstance(c, tuple) and c[0] == "singleShot"]

    def off_screen(self):
        return self.main.testAttribute(103)


class AtGuiInitTest(StepsTestBase):
    def test_every_step_runs(self):
        self.assertTrue(quest_mode.at_gui_init())
        self.assertEqual(self.scheduled(), [("singleShot", 0, quest_mode._launch)])
        self.assertTrue(self.off_screen())
        self.assertEqual(len(self.app.filters), 1)
        for done in ("hidden gl", "open in Fission", "one gl context", "quest shell", ("autoSip", False)):
            self.assertIn(done, self.calls)
        # (the recovery copies and settings are written when Fission leaves the front)
        self.assertIn(("applicationStateChanged", quest_mode._app_state), self.calls)
        self.assertEqual(quest_mode.STATE["gui_steps"]["failed"], [])
        self.assertEqual(self.warned, [])

    def test_a_failed_step_is_told_and_the_rest_still_run(self):
        self.app.setAutoSipEnabled = self.calls.boom("autoSip")
        self.patch("_hide_freecad_gl", self.calls.boom("hidden gl"))
        self.assertTrue(quest_mode.at_gui_init())
        self.assertEqual(len(self.scheduled()), 1)  # VR's start
        self.assertTrue(self.off_screen())
        self.assertIn("open in Fission", self.calls)
        self.assertIn("one gl context", self.calls)
        self.assertEqual(sorted(quest_mode.STATE["gui_steps"]["failed"]),
                         ["FreeCAD's hidden OpenGL widget", "the phone keyboard off"])
        self.assertEqual(len(self.warned), 2)
        self.assertTrue(all(what.startswith("at window start: ") for what, _e in self.warned))

    def test_no_window_goes_off_the_screen_without_vr_s_start(self):
        qt_core, qt_widgets = quest_mode._qt()
        qt_core.QTimer.singleShot = staticmethod(self.calls.boom("singleShot"))
        self.assertFalse(quest_mode.at_gui_init())
        self.assertFalse(self.off_screen())  # (the window stays on the screen: no VR to show it)
        self.assertEqual(self.app.filters, [])
        steps = quest_mode.STATE["gui_steps"]
        self.assertEqual(steps["failed"], ["VR's start"])
        self.assertIn("the main window off the screen", steps["skipped"])
        self.assertIn("the windows already up off the screen", steps["skipped"])
        self.assertIn("open in Fission", self.calls)  # (the others still ran)
        self.assertIn("one gl context", self.calls)

    def test_no_window_goes_off_the_screen_without_the_hook(self):
        # (the hook closes the off-screen main window at quit: without it Qt never would)
        self.app.installEventFilter = self.calls.boom("hook")
        self.assertTrue(quest_mode.at_gui_init())
        self.assertEqual(len(self.scheduled()), 1)
        self.assertFalse(self.off_screen())
        self.assertIn("the main window off the screen", quest_mode.STATE["gui_steps"]["skipped"])

    def test_off_on_a_pc(self):
        quest_mode.STATE.update(mode=None, checked=True)
        self.assertFalse(quest_mode.at_gui_init())
        self.assertEqual(self.calls, [])


class FakeVr:
    def __init__(self, calls):
        self.calls = calls
        self.LAYER_MODULES = ["vr_menus", "vr_panels", "vr_keypad", "vr_pointer"]
        self.EMPTY_START = False

    def running(self):
        return False


class LaunchTest(StepsTestBase):
    def setUp(self):
        super().setUp()
        self.vr = FakeVr(self.calls)
        self.patch("_vr", lambda: self.vr)
        self.patch("_all_windows_in_vr", lambda: self.calls.append("windows in VR"))
        self.patch("_tooltips_in_vr", lambda: self.calls.append("tooltips in VR"))
        self.patch("_modal_boxes_in_vr", lambda: self.calls.append("modal boxes in VR"))
        self.patch("_guard_exits", lambda vr_view: self.calls.append("exits guarded"))
        self.patch("try_start", lambda now=None: self.calls.append("try_start") or False)
        self.patch("_start_watch", lambda: self.calls.append("watch"))
        self.patch("_guard_scenes", lambda: self.calls.append("guard scenes"))
        self.patch("_keep_one_active", lambda: self.calls.append("active window"))
        self.patch("quiet_unseen_parts", lambda: self.calls.append("quiet parts"))
        self.patch("_empty_cache_when_settled", lambda polls: self.calls.append("cache"))
        self.patch("_quit_in_menu", lambda: self.calls.append("quit in menu"))
        self.patch("_x_panel_rests", lambda: self.calls.append("x panel rests"))
        self.patch("_viewcube_held", lambda: self.calls.append("viewcube held"))

    def test_every_step_runs(self):
        quest_mode._launch()
        for done in ("windows in VR", "modal boxes in VR", "tooltips in VR", "exits guarded", "try_start", "watch",
                     "guard scenes", "active window", "quiet parts", "cache", "quit in menu", "x panel rests", "viewcube held"):
            self.assertIn(done, self.calls)
        self.assertTrue(self.vr.EMPTY_START)
        self.assertIn("vr_keyboard", self.vr.LAYER_MODULES)
        self.assertEqual(quest_mode.STATE["launch_steps"]["failed"], [])

    def test_a_vr_hook_that_cannot_be_set_does_not_keep_vr_from_starting(self):
        self.patch("_guard_exits", self.calls.boom("exits guarded"))
        self.patch("_all_windows_in_vr", self.calls.boom("windows in VR"))
        quest_mode._launch()
        self.assertIn("try_start", self.calls)
        self.assertIn("watch", self.calls)  # (the restart watch runs too)
        self.assertEqual(sorted(quest_mode.STATE["launch_steps"]["failed"]),
                         ["VR's ways out guarded", "every window shown in VR"])
        self.assertEqual(len(self.warned), 2)

    def test_once(self):
        quest_mode._launch()
        quest_mode._launch()
        self.assertEqual(self.calls.count("try_start"), 1)

    def test_parts_that_cannot_be_quieted_do_not_keep_the_cache_from_being_emptied(self):
        self.patch("quiet_unseen_parts", self.calls.boom("quiet parts"))
        quest_mode._launch()
        self.assertIn("cache", self.calls)
        self.assertEqual(quest_mode.STATE["launch_steps"]["failed"], ["the parts VR never shows quiet"])


# -- the parts of the main window VR never shows (efficiency/qt-ui.md E8-06) ---------------------
class QToolBar:
    """(stand-ins for Qt's widget classes: findChildren's first argument)"""


class QStatusBar:
    pass


class QWidget:
    pass


DIRECT = "FindDirectChildrenOnly"


class Part:
    """A widget with its updates switch (Qt's updatesEnabled / setUpdatesEnabled)."""

    def __init__(self, name="", kind=QWidget, on=True):
        self.name, self.kind, self.on = name, kind, on
        self.switched = []

    def updatesEnabled(self):
        return self.on

    def setUpdatesEnabled(self, on):
        self.on = on
        self.switched.append(on)


class Holder(FakeWidget):
    """The main window or the 3D views' area: findChildren looks among its own children only
    (Quest mode never searches the whole window for these)."""

    def __init__(self, children=(), area=None):
        super().__init__()
        self.children = list(children)
        self.area = area
        self.searches = []

    def findChildren(self, kind, name=None, options=None):
        self.searches.append((kind, name, options))
        if options != DIRECT:
            raise AssertionError("searched the whole window")
        # (as PySide 6.8 in FreeCAD: a name, even an empty one, must match exactly; none: any)
        return [c for c in self.children if (kind is QWidget or c.kind is kind) and (name is None or c.name == name)]

    def centralWidget(self):
        return self.area


class UnseenPartsTest(StepsTestBase):
    """quiet_unseen_parts: the ribbon bar, the status bar, the navigation bar and the resize grips
    get their updates off, once; nothing else of the window does (the browser, the timeline and
    the task panel, which VR shows, are never among them)."""

    def setUp(self):
        super().setUp()
        qt_core, qt_widgets = quest_mode._qt()
        qt_core.Qt.FindDirectChildrenOnly = DIRECT
        qt_widgets.QToolBar, qt_widgets.QStatusBar, qt_widgets.QWidget = QToolBar, QStatusBar, QWidget
        quest_mode.STATE.update(quiet_parts=0, unseen_found=())
        self.ribbon = Part(core.RIBBON_BAR, QToolBar)
        self.other_bar = Part("File", QToolBar)  # (FreeCAD's own tool bars: hidden, left alone)
        self.status = Part("statusBar", QStatusBar)
        self.grips = [Part(core.RESIZE_GRIP) for _ in range(8)]
        self.nav = Part(core.NAV_BAR)
        self.browser_dock, self.timeline_dock, self.tasks = Part("Model"), Part("Fission180TimelineDock"), Part("Tasks")
        self.area = Holder([self.nav, Part("viewport")])
        self.main = Holder([self.ribbon, self.other_bar, self.status, self.browser_dock, self.timeline_dock,
                            self.tasks] + self.grips, area=self.area)

    def test_each_part_is_switched_off_once(self):
        self.assertEqual(quest_mode.quiet_unseen_parts(), 11)  # (ribbon, status bar, nav bar, 8 grips)
        for part in [self.ribbon, self.status, self.nav] + self.grips:
            self.assertEqual(part.switched, [False])
        self.assertEqual(quest_mode.STATE["unseen_found"], core.UNSEEN_PARTS)
        self.assertEqual(quest_mode.quiet_unseen_parts(), 0)  # (again: nothing more)
        self.assertEqual(quest_mode.status()["quiet_parts"], 11)
        for part in [self.ribbon, self.status, self.nav] + self.grips:
            self.assertEqual(part.switched, [False])

    def test_what_vr_shows_keeps_painting(self):
        quest_mode.quiet_unseen_parts()
        for part in (self.browser_dock, self.timeline_dock, self.tasks, self.other_bar, self.area.children[1]):
            self.assertTrue(part.on)
            self.assertEqual(part.switched, [])

    def test_a_part_made_later_is_found_later(self):
        self.main.children.remove(self.ribbon)
        self.area.children.remove(self.nav)
        self.assertEqual(quest_mode.quiet_unseen_parts(), 9)
        self.assertEqual(quest_mode.STATE["unseen_found"], ("the status bar", "the resize grips"))
        self.main.children.append(self.ribbon)
        self.area.children.append(self.nav)
        self.assertEqual(quest_mode.quiet_unseen_parts(), 2)
        self.assertEqual(quest_mode.STATE["unseen_found"], core.UNSEEN_PARTS)
        self.assertFalse(self.ribbon.on or self.nav.on)

    def test_a_part_already_off_is_not_counted(self):
        self.status.on = False
        self.assertEqual(quest_mode.quiet_unseen_parts(), 10)
        self.assertEqual(self.status.switched, [])

    def test_no_main_window(self):
        sys.modules["FreeCADGui"].getMainWindow = lambda: None
        self.assertEqual(quest_mode.quiet_unseen_parts(), 0)

    def test_once_the_start_settled_they_are_looked_for_again_then_the_cache_emptied(self):
        import fission180

        shell = types.SimpleNamespace(settling=lambda: False)
        missing = object()
        saved = (sys.modules.get("fission180.shell", missing), getattr(fission180, "shell", missing))
        sys.modules["fission180.shell"] = fission180.shell = shell
        self.patch("empty_source_cache", lambda: self.calls.append("cache"))
        self.patch("_set_aside_at_start", lambda: self.calls.append("set aside"))
        try:
            self.main.children.remove(self.ribbon)
            quest_mode.quiet_unseen_parts()
            self.main.children.append(self.ribbon)  # (made by the start after VR's start)
            quest_mode._empty_cache_when_settled(0)
            self.assertFalse(self.ribbon.on)
            self.assertIn("cache", self.calls)
            self.assertEqual(self.calls[-2:], ["cache", "set aside"])  # (then the long-lived objects)
            self.patch("quiet_unseen_parts", self.calls.boom("quiet parts"))
            quest_mode._empty_cache_when_settled(0)  # (a failure is told; the cache still goes)
            self.assertEqual(self.calls.count("cache"), 2)
            self.patch("empty_source_cache", self.calls.boom("cache"))
            quest_mode._empty_cache_when_settled(0)  # (and the objects are still set aside)
            self.assertEqual(self.calls.count("set aside"), 3)
            self.assertEqual([what for what, _e in self.warned], ["the parts VR never shows", "the parts VR never shows",
                                                                   "emptying the source cache"])
        finally:
            if saved[0] is missing:
                sys.modules.pop("fission180.shell", None)
            else:
                sys.modules["fission180.shell"] = saved[0]
            if saved[1] is missing:
                del fission180.shell
            else:
                fission180.shell = saved[1]


class Node:
    """A widget in a chain of parents (stand-in for Qt's: className, isWindow, updates)."""

    def __init__(self, cls, parent=None, window=False):
        self.cls, self.parent, self.window, self.on = cls, parent, window, True
        self.switched = []

    def parentWidget(self):
        return self.parent

    def isWindow(self):
        return self.window

    def inherits(self, name):
        return self.cls == name

    def updatesEnabled(self):
        return self.on

    def setUpdatesEnabled(self, on):
        self.on = on
        self.switched.append(on)


def view_chain():
    """FreeCAD's 3D view in the main window, its drawing widget at the bottom."""
    main = Node("Gui::MainWindow", window=True)
    area = Node("QMdiArea", main)
    frame = Node("QMdiSubWindow", Node("QWidget", area))  # (the area's viewport)
    viewer = Node("Gui::View3DInventorViewer", Node("QStackedWidget", Node("Gui::View3DInventor", frame)))
    return frame, Node("QOpenGLWidget", viewer)


class ViewFrameTest(StepsTestBase):
    """quiet_view_frame: the frame a 3D view sits in gets its updates off once; a view in a window
    of its own is left alone; a failure never lets the drawing widget's Show through."""

    def setUp(self):
        super().setUp()
        quest_mode.STATE.update(quiet_parts=0, quiet_views=0)

    def test_the_frame_is_switched_off_once(self):
        frame, gl = view_chain()
        self.assertTrue(quest_mode.quiet_view_frame(gl))
        self.assertFalse(quest_mode.quiet_view_frame(gl))
        self.assertEqual(frame.switched, [False])
        self.assertEqual(quest_mode.STATE["quiet_parts"], 1)

    def test_shown_drawing_widget_its_frame_too(self):
        frame, gl = view_chain()
        self.assertTrue(quest_mode._gl_event(gl, True))  # (its Show is still kept from it)
        self.assertEqual(gl.switched, [False])
        self.assertEqual(frame.switched, [False])

    def test_resized_drawing_widget_frame_left_for_its_show(self):
        frame, gl = view_chain()
        quest_mode._gl_event(gl, False)
        self.assertEqual(gl.switched, [False])
        self.assertEqual(frame.switched, [])

    def test_a_view_in_a_window_of_its_own_is_left_alone(self):
        view = Node("Gui::View3DInventor", Node("Gui::MainWindow", window=True), window=True)
        gl = Node("QOpenGLWidget", Node("Gui::View3DInventorViewer", view))
        self.assertFalse(quest_mode.quiet_view_frame(gl))
        self.assertEqual(view.switched, [])
        self.assertEqual(quest_mode.STATE["quiet_parts"], 0)

    def test_a_failure_is_told_and_the_show_still_kept_from_the_widget(self):
        frame, gl = view_chain()

        def broken():
            raise RuntimeError("the frame is gone")

        frame.updatesEnabled = broken
        self.assertTrue(quest_mode._gl_event(gl, True))
        self.assertEqual(gl.switched, [False])
        self.assertEqual(self.warned, [("the 3D view's frame", "the frame is gone")])


# -- Python's long-lived objects set aside from its garbage collector (gc.freeze) ------------------
class Collector:
    """A stand-in for the gc module: what was asked, in order."""

    def __init__(self):
        self.asked = []
        self.frozen = 0

    def unfreeze(self):
        self.asked.append("unfreeze")
        self.frozen = 0

    def collect(self):
        self.asked.append("collect")

    def freeze(self):
        self.asked.append("freeze")
        self.frozen = 1000

    def get_freeze_count(self):
        return self.frozen


class SetAsideTest(StepsTestBase):
    def setUp(self):
        super().setUp()
        quest_mode.STATE.update(freezes=core.Freezes(), frozen=None)  # (put back by tearDown)
        self.gc = Collector()
        self.logged = []
        self.patch("log", self.logged.append)
        self.designs = []
        self.patch("_design_names", lambda: list(self.designs))
        self.set_aside = quest_mode.set_aside
        self.patch("set_aside", lambda action, why: self.set_aside(action, why, collector=self.gc))

    def test_collected_then_set_aside_once_the_start_settled(self):
        quest_mode._set_aside_at_start()
        self.assertEqual(self.gc.asked, ["collect", "freeze"])  # (the start's garbage freed first)
        self.assertEqual(quest_mode.status()["frozen"]["objects"], 1000)
        self.assertEqual(quest_mode.status()["frozen"]["times"], 1)
        self.assertIn("set aside from the garbage collector (the start has settled", self.logged[-1])

    def test_a_design_opened_is_set_aside_from_the_watch(self):
        quest_mode._set_aside_at_start()
        self.designs.append("Box")
        quest_mode._set_aside_after_open()  # (opened: still being read and shown)
        self.assertEqual(self.gc.asked, ["collect", "freeze"])
        quest_mode._set_aside_after_open()
        self.assertEqual(self.gc.asked, ["collect", "freeze"] * 2)
        self.assertIn("(a design was opened", self.logged[-1])
        quest_mode._set_aside_after_open()
        self.assertEqual(len(self.gc.asked), 4)  # (once)

    def test_a_design_closed_is_given_back_to_the_collector_first(self):
        self.designs.append("Box")
        quest_mode._set_aside_at_start()
        self.designs.clear()
        quest_mode._set_aside_after_open()
        quest_mode._set_aside_after_open()
        self.assertEqual(self.gc.asked[2:], ["unfreeze", "collect", "freeze"])
        self.assertIn("(a design was closed", self.logged[-1])

    def test_the_watch_looks(self):
        looked = []
        self.patch("_guard_scenes", lambda: None)
        self.patch("_set_aside_after_open", lambda: looked.append(True))
        self.patch("_vr", lambda: types.SimpleNamespace(running=lambda: True))
        quest_mode.STATE.update(restarts=core.Restarts())
        quest_mode._watch()
        self.assertEqual(looked, [True])

    def test_a_failure_is_told_never_raised(self):
        def broken():
            raise RuntimeError("no FreeCAD")

        self.patch("_design_names", broken)
        quest_mode._set_aside_at_start()
        quest_mode._set_aside_after_open()
        self.assertEqual(self.warned, [("setting long-lived objects aside", "no FreeCAD")] * 2)
        self.assertEqual(self.gc.asked, [])

    def test_nothing_else_is_asked_of_the_collector(self):
        self.assertFalse(self.set_aside(None, "why", collector=self.gc))
        self.assertEqual(self.gc.asked, [])


if __name__ == "__main__":
    unittest.main()
