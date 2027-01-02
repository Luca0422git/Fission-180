# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's GENERATIVE DESIGN workspace (docs/fission180/generative-design.md): say what a part must have, what it must stay
out of, how it is held and loaded and how it may be made; Generate works out several parts, each checked with a Static Stress
study; Explore compares them; the chosen one becomes a body of the design.

Switched to in the workspace menu, per design, like the others (workspace_switch). The ribbon shows the GENERATIVE DESIGN tab
alone, the timeline is away, the browser shows the design's generative studies (generative_browser), the 3D view the bodies in
their colours (generative_view) with the constraints and loads (simulation_glyphs).

The dialogs: generative_panels.py; Generate's progress and Explore: generative_explore.py; the work: generative.py."""

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, commands, log, ui_icon_path, warn
from . import generative as gen
from . import generative_core as core
from .compat import QtCore, QtWidgets
from .i18n import tr

NAME = "generative"
TICK_MS = 500
RUN_MS = 150
# Why the workspace is greyed in the workspace menu ("" = it is ready). FISSION180_GENERATIVE=1 opens it for the tests.
NOT_YET = ""  # (a sentence here greys the workspace out and says why)
STATE = {
    "on": False,
    "docs": {},  # document name -> in the workspace
    "active": {},  # document name -> the active study's name
    "timer": None,
    "watch": None,
    "connected": False,
    "key": None,  # what the view and the browser showed at the last look
    "run_timer": None,
}


def not_ready():
    """Why the workspace cannot be entered, or ""."""
    import os

    if os.environ.get("FISSION180_GENERATIVE"):
        return gen.problem() or ""
    return NOT_YET or gen.problem() or ""


def _ribbon():
    from . import shell

    return shell.ribbon()


def _doc():
    return App.ActiveDocument


def active():
    return bool(STATE["on"])


def in_workspace(doc=None):
    doc = doc or _doc()
    return doc is not None and bool(STATE["docs"].get(doc.Name))


# -- the active study --------------------------------------------------------------------------------
def active_study(doc=None):
    """The study the commands work on: the one made or activated last, else the newest."""
    doc = doc or _doc()
    found = gen.studies(doc) if doc is not None else []
    name = STATE["active"].get(doc.Name) if doc is not None else None
    return next((s for s in found if s.Name == name), found[-1] if found else None)


def set_active_study(study):
    if study is None:
        return
    STATE["active"][study.Document.Name] = study.Name
    from . import generative_view

    if generative_view.shown():
        generative_view.show_outcomes(study.Document, [])
    log("active generative study: %s" % study.Label)
    refresh()


def require_study():
    study = active_study()
    if study is None:
        commands.tell(tr("Make a study first: STUDY > New Study."))
    return study


def require_kept():
    """The active study with something to hold and load, or None after saying what is missing."""
    study = require_study()
    if study is not None and not gen.kept(study):
        commands.tell(tr("Choose the bodies to keep first (DESIGN SPACE > Keep): the part is held and loaded on them."))
        return None
    return study


# -- entering and leaving ----------------------------------------------------------------------------
def _finish_open():
    if not commands.finish_open_dialog():
        return False
    try:
        gdoc = Gui.ActiveDocument
        if gdoc is not None and gdoc.getInEdit() is not None:
            commands.leave_edit()
    except Exception as exc:
        warn("generative workspace: %s" % exc)
    return True


def enter_workspace():
    try:
        doc = _doc()
        if doc is None:
            commands.tell(tr("Open a design first: the Generative Design workspace works on a design."))
            return False
        reason = not_ready()
        if reason:
            commands.tell(reason)
            return False
        if in_workspace(doc) and STATE["on"]:
            return True
        if not _finish_open():
            return False
        from . import workspace_switch

        if not workspace_switch.leave_others(NAME):  # one workspace at a time
            return False
        try:
            from . import drawing_ui

            if drawing_ui.is_on():
                drawing_ui.show_design(doc)
                drawing_ui.sync_mode()
        except Exception as exc:
            warn("generative workspace: %s" % exc)
        Gui.Selection.clearSelection()
        _connect()
        STATE["docs"][doc.Name] = True
        _apply(True)
        if active_study(doc) is None:
            commands.tell(tr("Generative Design: STUDY > New Study starts one."))
        return True
    except Exception as exc:
        warn("generative workspace: %s" % exc)
        return False


def leave_workspace():
    """Back to DESIGN. Outcomes that are being worked out go on; they are in the design when it is entered again."""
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
        warn("generative workspace: %s" % exc)
        return False


def _apply(on):
    from . import generative_explore, generative_view, simulation_glyphs, workspace_switch

    was = STATE["on"]
    STATE["on"] = bool(on)
    ribbon = _ribbon()
    if ribbon is not None and hasattr(ribbon, "set_generative_mode"):
        try:
            ribbon.set_generative_mode(bool(on))
        except Exception as exc:
            warn("generative ribbon: %s" % exc)
    workspace_switch.hold_timeline(NAME, on)
    workspace_switch.hold_design_keys(NAME, on)
    if on:
        refresh()
        _start_timer()
    else:
        generative_view.clear()
        simulation_glyphs.set_visible(True)
        simulation_glyphs.clear()
        if STATE["timer"] is not None:
            STATE["timer"].stop()
        generative_explore.close_explore()
        _refresh_browser()
    if was != STATE["on"]:
        doc = _doc()
        log("%s workspace%s" % ("generative design" if on else "design", (": %s" % doc.Label) if doc is not None else ""))


def open_marking_menu(global_pos):
    """The right-click marking menu with the workspace's commands instead of the design's."""
    from . import marking_menu, recent, ribbon_config as cfg

    ring, listing, last = cfg.MARKING_MENU, cfg.MARKING_LIST, recent.last

    def mine():
        found = last()
        return found if found and str(found[0]) in COMMANDS else None

    cfg.MARKING_MENU, cfg.MARKING_LIST = cfg.GEN_MARKING_MENU, cfg.GEN_MARKING_LIST
    recent.last = mine
    try:
        return marking_menu.open_at(global_pos)
    finally:
        cfg.MARKING_MENU, cfg.MARKING_LIST, recent.last = ring, listing, last


def sync():
    """Another design came to the front, or this one closed: show what the one in front is in."""
    try:
        from . import workspace_switch

        doc = _doc()
        want = in_workspace(doc)
        if want and workspace_switch.other(NAME, doc) is not None:
            STATE["docs"][doc.Name] = False
            want = False
        try:
            from . import drawing_ui, home_ui

            if want and (drawing_ui.is_on() or home_ui.is_active()):
                want = False
        except Exception:
            pass
        _finish_other_design_dialog(doc)
        if want != STATE["on"]:
            _apply(want)
        elif want:
            refresh()
    except Exception as exc:
        warn("generative workspace: %s" % exc)


def _finish_other_design_dialog(doc):
    try:
        from . import hole_common, taskui

        dialog = taskui.current()
        if dialog is None or not getattr(dialog, "generative_dialog", False) or dialog.doc is doc:
            return
        try:
            there = dialog.doc.Name in App.listDocuments()
        except Exception:
            there = False
        if there:
            dialog.finish()
        else:
            hole_common.abandon(dialog)
    except Exception as exc:
        warn("generative dialog: %s" % exc)


class _Watch:
    def slotDeletedDocument(self, doc):
        try:
            STATE["docs"].pop(doc.Name, None)
            STATE["active"].pop(doc.Name, None)
            from . import generative_view

            generative_view.forget(doc.Name)
            QtCore.QTimer.singleShot(50, sync)
        except Exception as exc:
            warn("generative workspace: %s" % exc)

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
        STATE["connected"] = True
    except Exception as exc:
        warn("generative workspace: %s" % exc)


# -- keeping the view and the browser right ------------------------------------------------------------
def _refresh_browser():
    try:
        from . import browser_ui

        widget = browser_ui.widget()
        if widget is not None:
            widget.refresh(force=True)
    except Exception as exc:
        warn("generative browser: %s" % exc)


def redraw(force=False):
    """The coats, the space and the constraints' and loads' signs in the 3D view."""
    if not STATE["on"]:
        return
    from . import generative_view, simulation_glyphs

    doc, study = _doc(), active_study()
    generative_view.refresh(doc, study, force)
    simulation_glyphs.refresh(doc, study, force=force)
    simulation_glyphs.set_visible(not generative_view.shown())


def refresh():
    """After a change of the study."""
    if not STATE["on"]:
        return
    try:
        redraw(True)
        from . import generative_explore

        generative_explore.follow()
    except Exception as exc:
        warn("generative view: %s" % exc)
    _refresh_browser()


def _start_timer():
    if STATE["timer"] is None:
        timer = QtCore.QTimer()
        timer.setInterval(TICK_MS)
        timer.timeout.connect(_tick)
        STATE["timer"] = timer
    if not STATE["timer"].isActive():
        STATE["timer"].start()


def _tick():
    """While the workspace shows: the view follows edits, undo and the zoom; another workspace entered some other way."""
    try:
        if not STATE["on"]:
            STATE["timer"].stop()
            return
        from . import doc_epoch, generative_explore, generative_view, shell, simulation_glyphs, workspace_switch

        doc = _doc()
        if not shell.is_on():
            generative_view.clear()
            simulation_glyphs.clear()
            STATE["key"] = None
            return
        if doc is None or doc_epoch.busy():
            return
        if workspace_switch.other(NAME, doc) is not None:
            STATE["docs"][doc.Name] = False
            _apply(False)
            return
        workspace_switch.hold_timeline(NAME, True)
        simulation_glyphs.follow_zoom()
        study = active_study(doc)
        key = (doc_epoch.key(), study.Name if study is not None else None)
        if key != STATE["key"]:
            STATE["key"] = key
            redraw()
            generative_explore.follow()
            _refresh_browser()
    except Exception as exc:
        warn("generative workspace: %s" % exc)


# -- a run -------------------------------------------------------------------------------------------
def follow_run():
    """Look at the run that works, until it is done (whatever workspace shows)."""
    if STATE["run_timer"] is None:
        timer = QtCore.QTimer()
        timer.setInterval(RUN_MS)
        timer.timeout.connect(_run_tick)
        STATE["run_timer"] = timer
    STATE["run_timer"].start()


def _run_tick():
    try:
        from . import generative_explore, generative_view

        working = [r for r in gen.RUNS.values() if r.state == gen.WORKING]
        for run in working:
            run.poll()
        generative_explore.show_run()
        doc = _doc()
        if STATE["on"] and doc is not None:
            run = gen.RUNS.get(doc.Name)
            now = run.now if run is not None and run.state == gen.WORKING else None
            generative_view.show_live(doc, now.view if now is not None else None)
        if not any(r.state == gen.WORKING for r in working):
            STATE["run_timer"].stop()
            if working:
                generative_explore.run_ended(working[-1])
                refresh()
    except Exception as exc:
        warn("generative design: %s" % exc)


# -- the commands --------------------------------------------------------------------------------------
class _Command:
    label, tip, icon = "", "", "workspace_generative"

    def GetResources(self):
        return {"MenuText": self.label, "ToolTip": self.tip, "Pixmap": ui_icon_path(self.icon)}

    def IsActive(self):
        return App.ActiveDocument is not None and not not_ready()

    def Activated(self):
        try:
            if in_workspace() or enter_workspace():
                self.run()
        except core.GenerativeError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("%s failed: %s" % (self.label, exc))

    def run(self):
        pass


def new_study(doc=None, **space):
    """A new study, made the active one (one undo step)."""
    from .simulation_dialogs import _transaction

    doc = doc or _doc()
    made = {}

    def change():
        made["study"] = gen.create_study(doc, **space)

    _transaction(doc, tr("New Generative Study"), change)
    log("new generative study: %s" % made["study"].Label)
    set_active_study(made["study"])
    return made["study"]


def _picked_bodies(doc):
    out = []
    for sel in Gui.Selection.getSelectionEx(doc.Name):
        body = sel.Object if bodies.is_body(sel.Object) else bodies.body_of(sel.Object)
        if body is not None and bodies.has_solid(body) and body not in out:
            out.append(body)
    return out


class NewStudyCommand(_Command):
    label, icon = tr("New Study"), "gen_new_study"
    tip = tr("Start a generative study: Fission 180 works out parts that join the bodies you keep")

    def run(self):
        if not commands.finish_open_dialog():
            return
        study = new_study(keep=_picked_bodies(_doc()))  # (selected bodies are the kept ones)
        from . import generative_panels

        generative_panels.open_space(study, "keep")


def _panel(name, *args):
    def run(_self):
        study = require_study()
        if study is not None:
            from . import generative_panels

            getattr(generative_panels, name)(study, *args)

    return run


def _item(category):
    def run(_self):
        study = require_kept()
        if study is not None:
            from . import simulation_panels

            simulation_panels.open_item(study, category)

    return run


class KeepCommand(_Command):
    label, icon = tr("Keep"), "gen_keep"
    tip = tr("The bodies the part must have, such as the bosses round its bolts")
    run = _panel("open_space", "keep")


class AvoidCommand(_Command):
    label, icon = tr("Avoid"), "gen_avoid"
    tip = tr("The bodies the part must stay out of: other parts, tools, the way of a moving part")
    run = _panel("open_space", "avoid")


class StartCommand(_Command):
    label, icon = tr("Starting Shape"), "gen_start"
    tip = tr("A body the part is made out of (optional): it never grows past it")
    run = _panel("open_space", "start")


class SymmetryCommand(_Command):
    label, icon = tr("Symmetry"), "gen_symmetry"
    tip = tr("Make the part the same on both sides of a plane")
    run = _panel("open_symmetry")


class PreviewSpaceCommand(_Command):
    label, icon = tr("Preview Space"), "gen_space"
    tip = tr("Show the room the part may use")

    def run(self):
        from . import generative_view

        if require_kept() is None:
            return
        if generative_view.shown():
            generative_view.show_outcomes(_doc(), [])
        generative_view.show_space(not generative_view.space_on())
        redraw(True)


class ConstraintsCommand(_Command):
    label, icon = tr("Structural Constraints"), "sim_constraints"
    tip = tr("Where the part is held: faces of the kept bodies")
    run = _item("constraint")


class LoadsCommand(_Command):
    label, icon = tr("Structural Loads"), "sim_loads"
    tip = tr("What pushes and pulls on the part: faces of the kept bodies")
    run = _item("load")


class LoadCaseCommand(_Command):
    label, icon = tr("New Load Case"), "sim_loadcase"
    tip = tr("Another way the part is loaded, at another time: it must hold in every one")

    def run(self):
        study = require_kept()
        if study is not None:
            from . import simulation_browser

            simulation_browser.load_case(_doc(), study, "new")
            refresh()


class GravityCommand(_Command):
    label, icon = tr("Gravity"), "sim_gravity"
    tip = tr("The part's own weight, and which way it pulls")

    def run(self):
        study = require_kept()
        if study is not None:
            from . import simulation_panels

            simulation_panels.open_gravity(study)


class ObjectiveCommand(_Command):
    label, icon = tr("Objective"), "gen_objective"
    tip = tr("A light part that is strong enough, or the stiffest part of a given mass")
    run = _panel("open_objective")


class WaysCommand(_Command):
    label, icon = tr("Ways of Making"), "gen_ways"
    tip = tr("3D print, milling, cutting or any shape: each way gives outcomes of its own")
    run = _panel("open_ways")


class MaterialsCommand(_Command):
    label, icon = tr("Study Materials"), "sim_materials"
    tip = tr("What the part may be made of: each material gives outcomes of its own")
    run = _panel("open_materials")


class SettingsCommand(_Command):
    label, icon = tr("Study Settings"), "sim_settings"
    tip = tr("The detail, the room round the kept bodies, clearance and the thinnest wall")
    run = _panel("open_settings")


class PrecheckCommand(_Command):
    label, icon = tr("Pre-check"), "sim_precheck"
    tip = tr("What is still missing before Generate")

    def run(self):
        study = require_study()
        if study is not None and commands.finish_open_dialog():
            from . import generative_explore

            generative_explore.open_precheck(study)


class GenerateCommand(_Command):
    label, icon = tr("Generate"), "gen_generate"
    tip = tr("Work out the outcomes, each checked with a Static Stress study")

    def run(self):
        study = require_study()
        if study is not None and commands.finish_open_dialog():
            from . import generative_explore

            generative_explore.open_generate(study)


class ExploreCommand(_Command):
    label, icon = tr("Explore"), "gen_explore"
    tip = tr("Compare the outcomes and take one into the design")

    def run(self):
        study = require_study()
        if study is not None and commands.finish_open_dialog():
            from . import generative_explore

            generative_explore.open_explore(study)


class WorkspaceCommand(_Command):
    label = tr("Generative Design Workspace")
    tip = tr("Switch to the Generative Design workspace")


def space_on():
    """The tick of Preview Space in its menu."""
    from . import generative_view

    return generative_view.space_on()


COMMANDS = {
    "Fission180_GenWorkspace": WorkspaceCommand,
    "Fission180_GenNewStudy": NewStudyCommand,
    "Fission180_GenKeep": KeepCommand,
    "Fission180_GenAvoid": AvoidCommand,
    "Fission180_GenStart": StartCommand,
    "Fission180_GenSymmetry": SymmetryCommand,
    "Fission180_GenPreviewSpace": PreviewSpaceCommand,
    "Fission180_GenConstraints": ConstraintsCommand,
    "Fission180_GenLoads": LoadsCommand,
    "Fission180_GenLoadCase": LoadCaseCommand,
    "Fission180_GenGravity": GravityCommand,
    "Fission180_GenObjective": ObjectiveCommand,
    "Fission180_GenWays": WaysCommand,
    "Fission180_GenMaterials": MaterialsCommand,
    "Fission180_GenSettings": SettingsCommand,
    "Fission180_GenPrecheck": PrecheckCommand,
    "Fission180_GenGenerate": GenerateCommand,
    "Fission180_GenExplore": ExploreCommand,
}
