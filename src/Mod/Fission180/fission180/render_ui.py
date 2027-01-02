# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's RENDER workspace: photo-like pictures of the design (docs/fission180/render.md).

Switched to in the workspace menu (or by a command of it started from the search), per design;
Fission 180's shell only. In the workspace the ribbon shows the RENDER tab alone, the design's
timeline is away and the design's keys do nothing, as in every other workspace
(workspace_switch); the 3D view stays the design's own: what it shows is what the picture shows.

    In-canvas Render the picture in the 3D view itself (render_canvas)
    Render           the dialog that makes a picture file (render_panels.RenderPanel)
    Turntable        pictures or a video of the design turning (render_turntable_ui)
    Scene Settings   light, background, ground, camera: saved in the design (ScenePanel)
    Lamps            soft boxes and spots placed in the scene (render_lamps_ui)
    Appearance, Decal, Texture Map Controls: the design's own commands

The picture is made by render.Job; here only what the window needs. Where no renderer is there
(a build without it) Render and Scene Settings are greyed and say why. There is none for Android: the
Quest and a phone do not offer RENDER at all (quest_shell_core). In a PC's VR it works, its dialogs and
pictures as panels; only In-canvas Render's picture is in the window alone (HEADSET_CANVAS says so).
"""

import sys
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, log, render, ui_icon_path, warn
from .compat import QtCore, QtWidgets
from .i18n import tr

NAME = "render"
TICK_MS = 500
PROBLEM_KEPT = 2.0  # seconds: how long the answer of render.problem() is good for
STATE = {
    "on": False,  # the workspace shows
    "docs": {},  # document name -> in the RENDER workspace
    "timer": None,
    "watch": None,
    "connected": False,
    "problem": (None, 0.0),  # render.problem()'s last answer, and when
}


def _ribbon():
    from . import shell

    return shell.ribbon()


def _doc():
    return App.ActiveDocument


def active():
    """True while the workspace shows (its ribbon tab)."""
    return bool(STATE["on"])


def in_workspace(doc=None):
    doc = doc or _doc()
    return doc is not None and bool(STATE["docs"].get(doc.Name))


def problem():
    """render.problem(), asked at most every two seconds (the menus ask for each command)."""
    answer, when = STATE["problem"]
    now = time.monotonic()
    if not when or now - when > PROBLEM_KEPT:
        answer = render.problem()
        STATE["problem"] = (answer, now)
    return answer


# -- entering and leaving -------------------------------------------------------------------------
def _finish_open():
    if not commands.finish_open_dialog():
        return False
    try:
        gdoc = Gui.ActiveDocument
        if gdoc is not None and gdoc.getInEdit() is not None:
            commands.leave_edit()
    except Exception as exc:
        warn("render workspace: %s" % exc)
    return True


def enter_workspace():
    """Switch the design in front to the RENDER workspace (the workspace menu)."""
    try:
        doc = _doc()
        if doc is None:
            commands.tell(tr("Open a design first: the Render workspace works on a design."))
            return False
        if in_workspace(doc) and STATE["on"]:
            return True
        if not _finish_open():
            return False
        from . import workspace_switch

        if not workspace_switch.leave_others(NAME):  # one workspace at a time
            return False
        try:  # (a drawing's tab in front: the design's own view comes to the front)
            from . import drawing_ui

            if drawing_ui.is_on():
                drawing_ui.show_design(doc)
                drawing_ui.sync_mode()
        except Exception as exc:
            warn("render workspace: %s" % exc)
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        _connect()
        STATE["docs"][doc.Name] = True
        _apply(True)
        reason = problem()
        if reason:
            commands.tell(reason)
        return True
    except Exception as exc:
        warn("render workspace: %s" % exc)
        return False


def leave_workspace():
    """Back to the DESIGN workspace. A picture that is being made goes on being made."""
    try:
        doc = _doc()
        if doc is not None and not STATE["docs"].get(doc.Name) and not STATE["on"]:
            return True
        if not _finish_open():
            return False
        if doc is not None:
            STATE["docs"][doc.Name] = False
        _apply(False)
        return True
    except Exception as exc:
        warn("render workspace: %s" % exc)
        return False


def _apply(on):
    """Show the workspace `on` for the design in front: ribbon, timeline, keys."""
    from . import workspace_switch

    was = STATE["on"]
    STATE["on"] = bool(on)
    ribbon = _ribbon()
    if ribbon is not None and hasattr(ribbon, "set_render_mode"):
        try:
            ribbon.set_render_mode(bool(on))
        except Exception as exc:
            warn("render ribbon: %s" % exc)
    workspace_switch.hold_timeline(NAME, on)
    workspace_switch.hold_design_keys(NAME, on)
    _grey_buttons()
    if on:
        _start_timer()
    elif STATE["timer"] is not None:
        STATE["timer"].stop()
    if was != STATE["on"]:
        doc = _doc()
        log(
            "%s workspace%s"
            % ("render" if on else "design", (": %s" % doc.Label) if doc is not None else "")
        )


def _grey_buttons():
    """The big icons that need the renderer: greyed while there is none (their tooltip says why)."""
    ribbon = _ribbon()
    if ribbon is None:
        return
    can = problem() is None
    for label in NEEDS_RENDERER.values():
        name = "Fission180Big_" + label.replace(" ", "_")
        for button in ribbon.findChildren(QtWidgets.QToolButton, name):
            if button.isEnabled() != can:
                button.setEnabled(can)


def open_marking_menu(global_pos):
    """The right-click marking menu with the workspace's commands instead of the design's."""
    from . import marking_menu, recent, ribbon_config as cfg

    ring, listing, last = cfg.MARKING_MENU, cfg.MARKING_LIST, recent.last

    def render_last():
        found = last()
        return found if found and str(found[0]) in COMMANDS else None

    cfg.MARKING_MENU, cfg.MARKING_LIST = cfg.RENDER_MARKING_MENU, cfg.RENDER_MARKING_LIST
    recent.last = render_last
    try:
        return marking_menu.open_at(global_pos)
    finally:
        cfg.MARKING_MENU, cfg.MARKING_LIST, recent.last = ring, listing, last


def sync():
    """The design in front changed (another tab, a design closed), or another workspace was
    entered: show what the design in front is in."""
    try:
        from . import workspace_switch

        doc = _doc()
        want = in_workspace(doc)
        if want and workspace_switch.other(NAME, doc) is not None:
            STATE["docs"][doc.Name] = False  # one workspace at a time
            want = False
        try:  # a drawing's tab or Home in front: the workspace waits behind it
            from . import drawing_ui, home_ui

            if want and (drawing_ui.is_on() or home_ui.is_active()):
                want = False
        except Exception:
            pass
        _finish_other_design_dialog(doc)
        if want != STATE["on"]:
            _apply(want)
    except Exception as exc:
        warn("render workspace: %s" % exc)


def _finish_other_design_dialog(doc):
    """A dialog of the workspace ends when its design is no longer the one in front."""
    try:
        from . import taskui

        dialog = taskui.current()
        if dialog is None or not getattr(dialog, "render_dialog", False) or dialog.doc is doc:
            return
        try:
            alive = dialog.doc.Name in App.listDocuments()
        except Exception:
            alive = False
        keep = getattr(dialog, "keep_rendering", None)
        if alive and callable(keep) and keep():
            return  # (the dialog went, its picture goes on being made)
        if alive:
            dialog.reject()
        else:
            from . import hole_common

            hole_common.abandon(dialog)
    except Exception as exc:
        warn("render dialog: %s" % exc)


class _Watch:
    def slotDeletedDocument(self, doc):
        try:
            STATE["docs"].pop(doc.Name, None)
            QtCore.QTimer.singleShot(50, sync)
        except Exception as exc:
            warn("render workspace: %s" % exc)

    def slotActivateDocument(self, doc):
        QtCore.QTimer.singleShot(0, sync)


def _window_changed(sub=None):
    if sub is not None:
        QtCore.QTimer.singleShot(0, sync)


def _connect():
    if STATE["connected"]:
        return
    try:
        area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
        if area is not None:
            area.subWindowActivated.connect(_window_changed)
        STATE["watch"] = _Watch()
        App.addDocumentObserver(STATE["watch"])
        connect_quit()
        STATE["connected"] = True
    except Exception as exc:
        warn("render workspace: %s" % exc)


_QUIT = []


def connect_quit():
    """A renderer never outlives Fission 180: every job ends when the program does."""
    if not _QUIT:
        app = QtWidgets.QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(render.stop_all)
            _QUIT.append(True)


def _start_timer():
    if STATE["timer"] is None:
        timer = QtCore.QTimer()
        timer.setInterval(TICK_MS)
        timer.timeout.connect(_tick)
        STATE["timer"] = timer
    if not STATE["timer"].isActive():
        STATE["timer"].start()


def _tick():
    """While the workspace shows: notice another workspace entered some other way, and a
    renderer that was put in its place meanwhile."""
    try:
        if not STATE["on"]:
            STATE["timer"].stop()
            return
        from . import shell, workspace_switch

        doc = _doc()
        if doc is None or not shell.is_on():
            return
        if workspace_switch.other(NAME, doc) is not None:
            STATE["docs"][doc.Name] = False
            _apply(False)
            return
        workspace_switch.hold_timeline(NAME, True)
        _grey_buttons()
    except Exception as exc:
        warn("render workspace: %s" % exc)


# -- the commands -----------------------------------------------------------------------------------
class _Command:
    label = ""
    tip = ""
    icon = "workspace_render"
    needs_renderer = True

    def GetResources(self):
        return {"MenuText": self.label, "ToolTip": self.tip, "Pixmap": ui_icon_path(self.icon)}

    def IsActive(self):
        if App.ActiveDocument is None:
            return False
        return not self.needs_renderer or problem() is None

    def Activated(self):
        try:
            self.run()
        except render.RenderError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("%s failed: %s" % (self.label, exc))

    def run(self):
        pass


class WorkspaceCommand(_Command):
    label = tr("Render Workspace")
    tip = tr("Switch to the Render workspace: photo-like pictures of the design")
    needs_renderer = False

    def run(self):
        enter_workspace()


class RenderCommand(_Command):
    label = tr("Render")
    tip = tr("Make a photo-like picture of the design as the 3D view shows it")
    icon = "render_picture"

    def run(self):
        if in_workspace() or enter_workspace():
            from . import render_panels

            render_panels.open_render(_doc())


class TurntableCommand(_Command):
    label = tr("Turntable")
    tip = tr("Pictures or a video of the design turning once round")
    icon = "render_turntable"

    def run(self):
        if in_workspace() or enter_workspace():
            from . import render_turntable_ui

            render_turntable_ui.open_turntable(_doc())


class SceneSettingsCommand(_Command):
    label = tr("Scene Settings")
    tip = tr("Light, background, ground and camera of the design's pictures")
    icon = "render_scene"

    def run(self):
        if in_workspace() or enter_workspace():
            from . import render_panels

            render_panels.open_scene(_doc())


class LampsCommand(_Command):
    label = tr("Lamps")
    tip = tr("Soft boxes and spots placed round the design")
    icon = "render_lamps"

    def run(self):
        if in_workspace() or enter_workspace():
            from . import render_lamps_ui

            render_lamps_ui.open_lamps(_doc())


class CanvasCommand(_Command):
    label = tr("In-canvas Render")
    tip = tr("Show the photo-like picture in the 3D view itself, finer from second to second")
    icon = "render_canvas"

    def run(self):
        if in_workspace() or enter_workspace():
            from . import render_canvas

            render_canvas.toggle(_doc())
            if render_canvas.canvas(_doc()) is not None and _in_headset():
                commands.tell(HEADSET_CANVAS)


# (VR shows the design itself, not the window's 3D view with the picture on it)
HEADSET_CANVAS = tr("The picture is in the 3D view of Fission's window: the headset does not show it. Render makes one that it shows.")


def _in_headset():
    """True while VR runs (loads nothing of VR)."""
    vr_view = sys.modules.get(__package__ + ".vr_view")
    return vr_view is not None and bool(vr_view.running())


COMMANDS = {
    "Fission180_RenderWorkspace": WorkspaceCommand,
    "Fission180_RenderPicture": RenderCommand,
    "Fission180_RenderScene": SceneSettingsCommand,
    "Fission180_RenderCanvas": CanvasCommand,
    "Fission180_RenderLamps": LampsCommand,
    "Fission180_RenderTurntable": TurntableCommand,
}
NEEDS_RENDERER = {
    "Fission180_RenderPicture": tr("Render"),
    "Fission180_RenderScene": tr("Scene Settings"),
    "Fission180_RenderCanvas": tr("In-canvas Render"),
    "Fission180_RenderLamps": tr("Lamps"),
    "Fission180_RenderTurntable": tr("Turntable"),
}
