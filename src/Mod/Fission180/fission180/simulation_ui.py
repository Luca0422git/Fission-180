# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's SIMULATION workspace (Static Stress): entering and leaving it, and the commands of
its SETUP tab. Owner: builder sim-ui (beta 3). The engine is simulation.py (builder sim-core),
the RESULTS tab simulation_results_ui.py (builder sim-results). Spec:
docs/fission180/parity/simulation.md "Setup"; Fusion's behaviour with sources:
docs/fission180/dev/research/fusion-simulation.md.

The workspace (research 1): picked from the workspace drop-down (Design / Simulation /
Drawing). In SIMULATION the ribbon shows SETUP and RESULTS instead of the design's tabs, the
timeline is hidden, the browser shows the study tree (simulation_browser.py), the loads and
constraints are drawn on the model (simulation_glyphs.py) and the Pre-check button shows the
active study's traffic light. Each open design remembers its own workspace: switching to
another design's tab shows that design's workspace; closing a design forgets it. Entering
ends the command or sketch that is open and clears the selection; a design without a study
opens Fusion's New Study dialog, else its last active study is the active one again.

Dialogs: simulation_dialogs.py (New Study, Settings, Study Materials, contacts, Load Case
Attributes, Pre-check, gravity), simulation_panels.py (Structural Constraints / Loads, picks on
the model), simulation_solve_dialog.py (Solve and its progress, Generate Mesh).
"""

import time

import FreeCAD as App
import FreeCADGui as Gui

from . import log, ui_icon_path, warn
from .compat import QtCore, QtWidgets
from .i18n import tjoin, tr

STATE = {
    "on": False,  # the ribbon shows the SIMULATION workspace now
    "docs": {},  # document name -> True while that design is in the SIMULATION workspace
    "active": {},  # document name -> name of its active study
    "timeline": False,  # the timeline was shown when the workspace hid it
    "connected": False,
    "watch": None,
    "timer": None,
    "light": None,  # (document, study, state) shown on the Pre-check button
    "light_key": None,
    "glyph_key": None,
    "dof": False,  # DOF View is on (SETUP > DISPLAY)
    "held": [],  # the design's shortcuts switched off while SIMULATION shows
}


def _ribbon():
    try:
        from . import shell

        return shell.ribbon()
    except Exception:
        return None


def _doc():
    return App.ActiveDocument


def active():
    """True while the SIMULATION workspace is shown."""
    return bool(STATE["on"])


def in_workspace(doc=None):
    """True when `doc` (the active design) is in the SIMULATION workspace."""
    doc = doc or _doc()
    return bool(doc is not None and STATE["docs"].get(doc.Name))


# -- the active study --------------------------------------------------------------------------
def active_study(doc=None):
    """The design's active study (the one the SETUP commands work on), or None: the one made
    or activated last, else the newest."""
    from . import simulation

    doc = doc or _doc()
    if doc is None:
        return None
    try:
        found = simulation.studies(doc)
    except Exception:
        return None
    name = STATE["active"].get(doc.Name)
    for study in found:
        if study.Name == name:
            return study
    return found[-1] if found else None


def set_active_study(study):
    """Make `study` the active one (Fusion: double-click a study in the browser)."""
    if study is None:
        return
    try:
        STATE["active"][study.Document.Name] = study.Name
        log("active study: %s" % study.Label)
        _setup_tab_without_results(study)
        from . import simulation_solve_dialog

        shown = simulation_solve_dialog.MESH["shown"]
        if shown is not None and shown != (study.Document.Name, study.Name):
            simulation_solve_dialog.hide_mesh()  # (another study's mesh)
    except Exception as exc:
        warn("active study: %s" % exc)
    refresh()


def _setup_tab_without_results(study):
    """A study without results made active while the RESULTS tab is in front (a new or cloned
    study): Fusion shows its SETUP tab."""
    from . import simulation

    ribbon = _ribbon()
    if ribbon is None or not STATE["on"] or not in_workspace(study.Document):
        return
    if ribbon.current_tab() == "sim_results" and not simulation.summary(study):
        ribbon.set_simulation_mode(True, "sim_setup")


def require_study(doc=None):
    """The active study, or None after telling the person to make one first."""
    from . import commands

    study = active_study(doc)
    if study is None:
        commands.tell(tr("Make a study first: STUDY > New Simulation Study."))
    return study


# -- entering and leaving ----------------------------------------------------------------------
def _finish_open():
    """Fusion: switching workspace ends the command in progress (a sketch is finished)."""
    from . import commands

    if not commands.finish_open_dialog():
        return False
    try:
        gdoc = Gui.ActiveDocument
        if gdoc is not None and gdoc.getInEdit() is not None:
            commands.leave_edit()
    except Exception as exc:
        warn("simulation workspace: %s" % exc)
    return True


def enter_workspace(tab=None):
    """Switch the active design to the SIMULATION workspace (the workspace menu's Simulation).
    Without a study, Fusion's New Study dialog opens."""
    try:
        from . import commands

        doc = _doc()
        if doc is None:
            commands.tell(tr("Open a design first: the Simulation workspace works on a design."))
            return False
        if not _finish_open():
            return False
        from . import workspace_switch  # (wave 7: one workspace at a time, whatever the route)

        if not workspace_switch.leave_others("simulation"):
            return False
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        _from_drawing(doc)
        _connect()
        STATE["docs"][doc.Name] = True
        _apply(True, tab)
        if active_study(doc) is None:
            QtCore.QTimer.singleShot(0, _new_study_on_entry)
        return True
    except Exception as exc:
        warn("simulation workspace: %s" % exc)
        return False


def _from_drawing(doc):
    """Simulation picked while a drawing's tab is in front: the design's own 3D view comes to
    the front first (the workspace works on the model)."""
    try:
        from . import drawing_ui

        if drawing_ui.is_on():
            drawing_ui.show_design(doc)
            drawing_ui.sync_mode()
    except Exception as exc:
        warn("simulation workspace: %s" % exc)


def _new_study_on_entry():
    try:
        if in_workspace() and active_study() is None:
            from . import simulation_dialogs

            simulation_dialogs.open_new_study()
    except Exception as exc:
        warn("new study: %s" % exc)


def leave_workspace():
    """Back to the DESIGN workspace (the workspace menu's Design). Studies and results stay
    in the design."""
    try:
        doc = _doc()
        if doc is not None and not STATE["docs"].get(doc.Name) and not STATE["on"]:
            return True
        if not _finish_open():
            return False
        if doc is not None:
            STATE["docs"][doc.Name] = False
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        _apply(False)
        return True
    except Exception as exc:
        warn("simulation workspace: %s" % exc)
        return False


def _results_hide():
    """The RESULTS display (sim-results) put away: the design's bodies shown again."""
    try:
        from . import simulation_results_ui as results
    except Exception:
        return
    for name in ("hide", "leave_workspace"):
        fn = getattr(results, name, None)
        if fn is not None:
            try:
                fn()
            except Exception as exc:
                warn("results display: %s" % exc)
            return


def _apply(on, tab=None):
    """Show the workspace `on` for the active design: ribbon tabs, timeline, browser, glyphs."""
    ribbon = _ribbon()
    was = STATE["on"]
    STATE["on"] = bool(on)
    if ribbon is not None and hasattr(ribbon, "set_simulation_mode"):
        try:
            ribbon.set_simulation_mode(bool(on), tab)
        except Exception as exc:
            warn("simulation ribbon: %s" % exc)
    _timeline(on)
    _hold_design_keys(on)
    if not on:
        _results_hide()
        STATE["dof"] = False  # (DOF View is a SIMULATION display: off when it is left)
        try:  # the mesh Generate Mesh showed is a SIMULATION display: not over the design
            from . import simulation_solve_dialog

            simulation_solve_dialog.hide_mesh()
        except Exception as exc:
            warn("simulation mesh: %s" % exc)
    try:
        from . import simulation_glyphs

        if on:
            simulation_glyphs.set_dof(STATE["dof"])
            simulation_glyphs.refresh(_doc(), active_study(), force=True)
        else:
            simulation_glyphs.set_dof(False)
            simulation_glyphs.clear()
    except Exception as exc:
        warn("simulation glyphs: %s" % exc)
    _lattices(_doc() if on else None)
    if on:
        _start_timer()
    else:
        _stop_timer()
    STATE["light_key"] = None
    refresh_light()
    _refresh_browser()
    if was != STATE["on"]:
        doc = _doc()
        log(
            "%s workspace%s"
            % ("simulation" if on else "design", (": %s" % doc.Label) if doc is not None else "")
        )


def _lattices(doc, changed=True):
    """A body with a lattice in it shows as the solid it was made of (simulation_lattice_ui), but not
    under results, which hide the design. doc None: the workspace is left; changed: the design may
    have changed."""
    from . import simulation_lattice_ui, simulation_results_ui as results

    if doc is not None and (results.is_shown() or results.compare_on()):
        return
    if changed:
        simulation_lattice_ui.sync(doc, doc is not None)
    else:
        simulation_lattice_ui.keep(doc)


def _hold_design_keys(on):
    """In SIMULATION the design's keys are off (Fusion does not change the design from
    there); one rule for every workspace (workspace_switch, wave 7)."""
    from . import workspace_switch

    workspace_switch.hold_design_keys("simulation", on)


def _results_tab():
    """True while the RESULTS tab is the one shown."""
    try:
        from . import shell

        return shell.ribbon().current_tab() == "sim_results"
    except Exception:
        return False


def open_marking_menu(global_pos):
    """The right-click marking menu with the SETUP commands (ribbon_config.SIM_MARKING_MENU
    and SIM_MARKING_LIST) instead of the design's; on the RESULTS tab the result tools
    (SIMR_MARKING_MENU / SIMR_MARKING_LIST: Surface Probes, Show Min/Max, Animate, Results
    Details, Finish Results...)."""
    from . import marking_menu, recent, ribbon_config as cfg

    ring, listing, last = cfg.MARKING_MENU, cfg.MARKING_LIST, recent.last
    results = _results_tab()

    def simulation_last():
        # Repeat offers the last command of the tab shown only (not a design command run
        # before, nor a RESULTS tool in SETUP or a SETUP command in RESULTS)
        found = last()
        name = str(found[0]) if found else ""
        if results:
            return found if name.startswith("Fission180_SimResults") else None
        if name.startswith("Fission180_Sim") and not name.startswith("Fission180_SimResults"):
            return found
        return None

    if results:
        cfg.MARKING_MENU, cfg.MARKING_LIST = cfg.SIMR_MARKING_MENU, cfg.SIMR_MARKING_LIST
    else:
        cfg.MARKING_MENU, cfg.MARKING_LIST = cfg.SIM_MARKING_MENU, cfg.SIM_MARKING_LIST
    recent.last = simulation_last
    try:
        return marking_menu.open_at(global_pos)
    finally:
        cfg.MARKING_MENU, cfg.MARKING_LIST, recent.last = ring, listing, last


def _timeline(on):
    """Fusion's Simulation workspace has no timeline: away while it shows, back after (one
    rule for every workspace, Home and drawings: workspace_switch, wave 7)."""
    from . import workspace_switch

    workspace_switch.hold_timeline("simulation", on)


def _refresh_browser():
    try:
        from . import browser_ui

        widget = browser_ui.widget()
        if widget is not None:
            widget.refresh(force=True)
    except Exception as exc:
        warn("simulation browser: %s" % exc)


def sync():
    """The active design changed (another tab, a design closed): show its own workspace."""
    try:
        want = in_workspace()
        _finish_sim_dialog()
        closed = STATE.get("closed_doc")
        if closed:
            try:
                from . import simulation_dialogs

                simulation_dialogs.close_for_closed_designs()
            except Exception as exc:
                warn("simulation windows: %s" % exc)
            if time.time() - closed > 5.0 or _close_leftover_step():
                STATE["closed_doc"] = None
            else:
                QtCore.QTimer.singleShot(200, sync)  # (the closed design's dialog still ends)
        if want != STATE["on"]:
            _apply(want)
        elif want:
            refresh()
    except Exception as exc:
        warn("simulation workspace: %s" % exc)


def _finish_sim_dialog():
    """A SETUP dialog of another design ends when its design is no longer in front (let go of
    without touching the design when it was closed)."""
    try:
        from . import taskui

        current = taskui.current()
        if current is not None and getattr(current, "simulation_dialog", False):
            if not _doc_open(current.doc):
                from . import hole_common

                hole_common.abandon(current)
                log("%s ended: its design was closed" % current.title)
            elif current.doc is not _doc():
                current.finish()
    except Exception as exc:
        warn("simulation dialog: %s" % exc)


def _doc_open(doc):
    try:
        return doc is not None and doc.Name in App.listDocuments()
    except Exception:
        return False


def _close_leftover_step():
    """A design closed while a dialog of it was open leaves the dialog's undo step open in
    FreeCAD (the step's name is application-wide): the next design's changes went into a step
    of that name, and a solve waited for it forever. Once no dialog is open it is closed
    (keeping what is in it). False while a dialog is still open (it is tried again).
    (undo_leftover.py now closes such a step for every dialog as the design closes; this
    stays as a second guard and then finds nothing open.)"""
    try:
        if Gui.Control.activeDialog():
            return False
        if App.getActiveTransaction():
            App.closeActiveTransaction(False)
            log("an undo step left open by a closed design's dialog was closed")
    except Exception as exc:
        log("undo step: %s" % exc)
    return True


def refresh():
    """After a setup change: the browser, the glyphs and the Pre-check light again."""
    if not STATE["on"]:
        return
    STATE["light_key"] = None
    STATE["glyph_key"] = None
    try:
        from . import simulation_glyphs

        simulation_glyphs.refresh(_doc(), active_study(), force=True)
    except Exception as exc:
        warn("simulation glyphs: %s" % exc)
    refresh_light()
    _refresh_browser()


# -- following the documents -------------------------------------------------------------------
class _Watch:
    """A design closed: forget its workspace and active study, show the next design's."""

    def slotDeletedDocument(self, doc):
        try:
            name = doc.Name
            STATE["docs"].pop(name, None)
            STATE["active"].pop(name, None)
            STATE["closed_doc"] = time.time()  # (sync closes an undo step its dialog left open)
            QtCore.QTimer.singleShot(50, sync)
        except Exception as exc:
            warn("simulation workspace: %s" % exc)

    def slotActivateDocument(self, doc):
        QtCore.QTimer.singleShot(0, sync)


def _window_changed(sub=None):
    if sub is None:
        return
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
        warn("simulation workspace: %s" % exc)


def _start_timer():
    if STATE["timer"] is None:
        timer = QtCore.QTimer()
        timer.setInterval(500)
        timer.timeout.connect(_tick)
        STATE["timer"] = timer
    if not STATE["timer"].isActive():
        STATE["timer"].start()


def _stop_timer():
    if STATE["timer"] is not None:
        STATE["timer"].stop()


def _tick():
    """While the workspace shows: the glyphs follow edits and the zoom, the Pre-check light
    follows the study (only after something changed: doc_epoch)."""
    try:
        if not STATE["on"]:
            return
        from . import contact_progress, doc_epoch, shell, simulation_glyphs

        if not shell.is_on():
            # Fission 180's interface is off (FreeCAD's own workbench): no glyphs in its view
            if simulation_glyphs.STATE["root"] is not None:
                simulation_glyphs.clear()
            STATE["glyph_key"] = None
            return
        if doc_epoch.busy() or contact_progress.busy():
            return
        doc = _doc()
        if doc is None or not in_workspace(doc):
            QtCore.QTimer.singleShot(0, sync)
            return
        study = active_study(doc)
        epoch = doc_epoch.key()
        key = (epoch, study.Name if study is not None else None)
        simulation_glyphs.follow_zoom()
        _lattices(doc, key != STATE["glyph_key"])
        if key != STATE["glyph_key"]:
            STATE["glyph_key"] = key
            simulation_glyphs.refresh(doc, study)
        if (
            not STATE.get("light_slow")
            or doc_epoch.undos() != STATE.get("light_undos")
            or _light_waited((epoch, study.Name if study is not None else None, STATE["on"]))
        ):
            # the design, its study and the change counter just read (the glyphs change no
            # design): not read a second time every half second
            refresh_light((doc, study, epoch))
    except Exception as exc:
        warn("simulation workspace: %s" % exc)


# -- the Pre-check light (Fusion: the toolbar icon is a traffic light, research 3.9) ------------
def precheck_state(study):
    """(light, [(level, sentence)]) of a study (light None without a study)."""
    from . import simulation, simulation_setup_core as score

    if study is None:
        return None, []
    try:
        checks = score.ordered_checks(simulation.precheck(study, "every"))
    except Exception as exc:
        return "red", [("error", tr("The study could not be checked: {error}", error=exc))]
    return score.light(checks), checks


def _checked(study):
    """precheck_state behind a window with Cancel; stopped: no light, and why."""
    from . import body_gap, contact_progress

    try:
        with contact_progress.window():
            return precheck_state(study)
    except body_gap.Stopped:
        return None, [(None, tr("Stopped before every part was looked at. Click Pre-check to go on."))]


_clock = time.monotonic  # (the tests give their own)


def _light_waited(key):
    """A slow pre-check: whether the design (key: refresh_light's) has changed since the light was
    made and then stayed as it is for a while, ten times as long as the pre-check takes. So the
    light is right again after any change, without stopping a person at every one."""
    if key == STATE.get("light_key"):
        STATE["light_wait"] = None
        return False
    wait = STATE.get("light_wait")
    if wait is None or wait[0] != key:
        STATE["light_wait"] = (key, _clock())
        return False
    return _clock() - wait[1] >= max(1.0, 10.0 * (STATE.get("light_cost") or 0.0))


def refresh_light(known=None):
    """The Pre-check button's icon and tooltip show the active study's state. `known`:
    (design, its active study, doc_epoch.key()) the caller has just read (the tick)."""
    try:
        from . import doc_epoch, simulation_setup_core as score

        if known is not None:
            doc, study, epoch = known
            study = study if STATE["on"] else None
        else:
            doc = _doc()
            study = active_study(doc) if STATE["on"] else None
            epoch = doc_epoch.key()
        key = (epoch, study.Name if study is not None else None, STATE["on"])
        if key == STATE["light_key"]:
            return
        STATE["light_key"] = key
        STATE["light_undos"] = doc_epoch.undos()
        STATE["light_wait"] = None
        started = time.perf_counter()
        state, checks = _checked(study) if STATE["on"] else (None, [])
        # a pre-check that takes long (many bodies: contacts, overlaps) is not redone after
        # every change, only after a SETUP command (refresh()), an Undo or Redo, on Pre-check
        # and when the design has stayed as it is for a while (_light_waited)
        STATE["light_cost"] = time.perf_counter() - started
        STATE["light_slow"] = STATE["light_cost"] > 0.3
        STATE["light"] = (doc.Name if doc else None, study.Name if study else None, state)
        ribbon = _ribbon()
        if ribbon is None:
            return
        from . import ui_icon

        _grey_refused(ribbon)
        icon = score.light_icon(state)
        lines = [score.light_text(state)] + [text for _level, text in checks]
        for button in ribbon.findChildren(QtWidgets.QToolButton):
            if button.objectName() == "Fission180Big_Pre-check":
                button.setIcon(ui_icon(icon))
                button.setProperty("fission180Icon", icon)
                button.setProperty("simLight", state or "")
                button.setToolTip(tjoin("\n", [tr("Pre-check")] + lines))
    except Exception as exc:
        warn("pre-check light: %s" % exc)


def _grey_refused(ribbon):
    """The big icons of the commands the active study's type has no use for are greyed (their
    tooltip says why)."""
    for button in ribbon.findChildren(QtWidgets.QToolButton):
        name = button.property("fission180Command")
        if name and name in COMMANDS and name.startswith("Fission180_Sim"):
            button.setEnabled(not (STATE["on"] and refused(name)))
    from . import simulation, simulation_own

    study = active_study() if STATE["on"] else None
    simulation_own.show_groups(ribbon, simulation.study_data(study)["type"] if study is not None else None)


def light():
    """The Pre-check light shown now: "green" / "yellow" / "red" / None (tests)."""
    value = STATE.get("light")
    return value[2] if value else None


# -- results hand-over ---------------------------------------------------------------------------
def show_results(study):
    """A solve ended: the results show (sim-results' simulation_results_ui.show(study) when it
    is there, else the RESULTS tab is selected). Only when the design is in front in the
    SIMULATION workspace: a person who went on working in DESIGN (or in another design) while
    it solved is not taken away from it; they are told where the results are."""
    try:
        if study is None:
            return
        doc = study.Document
        if not (STATE["on"] and in_workspace(doc) and App.ActiveDocument is doc):
            STATE["active"][doc.Name] = study.Name
            from . import commands

            commands.tell(
                tr("{study} is solved: its results are in Workspace > Simulation, RESULTS tab.", study=study.Label)
            )
            return
        set_active_study(study)
        from . import simulation_own

        if simulation_own.ask(study, "show"):
            return  # (a type that shows its results itself)
        try:
            from . import simulation_results_ui as results
        except Exception:
            results = None
        shown = False
        if results is not None and hasattr(results, "show"):
            try:
                results.show(study)
                shown = True
            except Exception as exc:
                warn("results display: %s" % exc)
        ribbon = _ribbon()
        if not shown and ribbon is not None and in_workspace(study.Document):
            ribbon.set_simulation_mode(True, "sim_results")
    except Exception as exc:
        warn("results: %s" % exc)


def open_results(study):
    """A person asked to see a study's results (its row in Job Status double-clicked): its
    design comes to the front in SIMULATION and the results show. (The end of a solve does not
    take a person away from their work: show_results.) Returns True when they show."""
    try:
        from . import bodies

        if study is None or not bodies.alive(study):
            return False
        doc = study.Document
        if App.ActiveDocument is not doc:
            from . import drawing_ui

            drawing_ui.show_design(doc)
        if App.ActiveDocument is not doc:
            show_results(study)  # (says where they are)
            return False
        if not (STATE["on"] and in_workspace(doc)):
            set_active_study(study)
            if not enter_workspace("sim_results"):
                return False
        show_results(study)
        return True
    except Exception as exc:
        warn("results: %s" % exc)
        return False


# -- commands ------------------------------------------------------------------------------------
def _run(fn, *args):
    try:
        fn(*args)
    except Exception as exc:
        warn("simulation: %s" % exc)


def _setup_active():
    return App.ActiveDocument is not None and in_workspace()


_KINDS = {}  # (design, study, its ID) -> study type (it never changes)


def active_kind():
    """The type of the active study, "" without one."""
    try:
        from . import simulation

        study = active_study()
        if study is None:
            return ""
        key = (study.Document.Name, study.Name, study.ID)
        if key not in _KINDS:
            if len(_KINDS) > 500:
                _KINDS.clear()
            _KINDS[key] = simulation.study_data(study)["type"]
        return _KINDS[key]
    except Exception:
        return ""


def refused(command):
    """Why a SETUP command is not for the active study's type (or for this design), "" when it
    is (or no study)."""
    from . import simulation_studies_core as rules

    kind = active_kind()
    why = rules.refuses(kind, command) if kind else ""
    if not why and command == "Fission180_SimSolveConfigurations" and _doc() is not None:
        from . import simulation_configurations

        return simulation_configurations.problem(_doc())
    return why


class _SetupCommand:
    """A SETUP command: active in the SIMULATION workspace, for the study types it is for."""

    TEXT = ""
    TIP = ""
    ICON = "workspace_simulation"
    NAME = ""  # (its key in COMMANDS)

    def GetResources(self):
        return {"MenuText": self.TEXT, "ToolTip": self.TIP, "Pixmap": ui_icon_path(self.ICON)}

    def IsActive(self):
        return _setup_active() and not refused(self.NAME)

    def Activated(self):
        _run(self.run)

    def run(self):
        pass


class NewStudyCommand(_SetupCommand):
    TEXT = tr("New Simulation Study")
    TIP = (
        tr("Make a new study of the design: pick the study type (Static Stress, Modal Frequencies, "
        "Structural Buckling, Thermal, Thermal Stress)")
    )
    ICON = "sim_new_study"

    def IsActive(self):
        return App.ActiveDocument is not None

    def run(self):
        from . import simulation_dialogs

        if not in_workspace():
            if not enter_workspace():
                return
            if active_study() is None:
                return  # entering opens New Study by itself
        simulation_dialogs.open_new_study()


class StudyMaterialsCommand(_SetupCommand):
    TEXT = tr("Study Materials")
    TIP = tr("The material of each body for this study, and what its safety factor is based on")
    ICON = "sim_materials"

    def run(self):
        from . import simulation_dialogs

        study = require_study()
        if study is not None:
            simulation_dialogs.open_materials(study)


class ConstraintsCommand(_SetupCommand):
    TEXT = tr("Structural Constraints")
    TIP = tr("Hold the model where it is fixed, pinned or supported")
    ICON = "sim_constraints"

    def run(self):
        from . import simulation_panels

        study = require_study()
        if study is not None:
            simulation_panels.open_item(study, "constraint")


class LoadsCommand(_SetupCommand):
    TEXT = tr("Structural Loads")
    TIP = tr("Push, pull or twist the model: force, pressure, moment")
    ICON = "sim_loads"

    def run(self):
        from . import simulation_panels

        study = require_study()
        if study is not None:
            simulation_panels.open_item(study, "load")


class ThermalLoadsCommand(_SetupCommand):
    TEXT = tr("Thermal Loads")
    TIP = (
        tr("Heat or cool the model: a temperature, a heat source, air that takes heat away "
        "(Thermal and Thermal Stress studies)")
    )
    ICON = "sim_heat_flux"

    def run(self):
        from . import simulation_panels

        study = require_study()
        if study is not None:
            simulation_panels.open_item(study, "load", kind="applied_temperature")


class InjectionLocationsCommand(_SetupCommand):
    TEXT = tr("Injection Locations")
    TIP = tr("Click where the molten plastic comes into the mold (Injection Molding studies)")
    ICON = "sim_injection"

    def run(self):
        from . import simulation_molding_ui

        study = require_study()
        if study is not None:
            simulation_molding_ui.open_locations(study)


class ProcessSettingsCommand(_SetupCommand):
    TEXT = tr("Process Settings")
    TIP = tr("Injection time, temperatures and the machine's highest pressure (Injection Molding studies)")
    ICON = "sim_process"

    def run(self):
        from . import simulation_molding_ui

        study = require_study()
        if study is not None:
            simulation_molding_ui.open_process(study)


class SetupSummaryCommand(_SetupCommand):
    TEXT = tr("Setup Summary")
    TIP = tr("What an Injection Molding study will be solved with, and what is missing")
    ICON = "sim_precheck"

    def run(self):
        from . import simulation_molding_ui

        study = require_study()
        if study is not None:
            simulation_molding_ui.open_summary(study)


class SimplifyCommand(_SetupCommand):
    TEXT = tr("Simplify")
    TIP = tr("Leave small features, faces or bodies out of this study: the design keeps them")
    ICON = "sim_simplify"

    def run(self):
        from . import simulation_simplify_ui

        study = require_study()
        if study is not None:
            simulation_simplify_ui.open_simplify(study)


class ReplacePrimitivesCommand(_SetupCommand):
    TEXT = tr("Replace with Primitives")
    TIP = tr("A box, cylinder or sphere instead of complicated bodies, in this study only")
    ICON = "sim_primitives"

    def run(self):
        from . import simulation_primitives_ui

        study = require_study()
        if study is not None:
            simulation_primitives_ui.open_replace(study)


class _ExtraCommand(_SetupCommand):
    """A command with a dialog of its own (simulation_extras_ui)."""

    WHAT = ("load", "linear_global")

    def run(self):
        from . import simulation_extras_ui

        study = require_study()
        if study is not None:
            simulation_extras_ui.open_extra(study, *self.WHAT)


class LinearLoadCommand(_ExtraCommand):
    TEXT = tr("Linear Global Load")
    TIP = tr("The whole model speeds up in a straight line: every body is pushed by its mass")
    ICON = "sim_global_linear"
    WHAT = ("load", "linear_global")


class AngularLoadCommand(_ExtraCommand):
    TEXT = tr("Angular Global Load")
    TIP = tr("The whole model turns about an axis: pulled outwards, and back while it speeds up")
    ICON = "sim_global_angular"
    WHAT = ("load", "angular_global")


class PointMassAutoCommand(_ExtraCommand):
    TEXT = tr("Point Mass (Auto)")
    TIP = tr("Take a body out of the study and let its mass pull on the faces that carry it")
    ICON = "sim_point_mass_auto"
    WHAT = ("load", "point_mass_auto")


class PointMassManualCommand(_ExtraCommand):
    TEXT = tr("Point Mass (Manual)")
    TIP = tr("The mass of a part you did not model, at a point, carried by the faces you pick")
    ICON = "sim_point_mass_manual"
    WHAT = ("load", "point_mass")


class RigidConnectorCommand(_ExtraCommand):
    TEXT = tr("Rigid Body Connector")
    TIP = tr("Make faces, edges or corners move as one stiff piece with a point")
    ICON = "sim_rigid_connector"
    WHAT = ("constraint", "rigid_connector")


class BoltConnectorCommand(_ExtraCommand):
    TEXT = tr("Bolt Connector")
    TIP = tr("Join parts with a bolt you did not model, tightened or not")
    ICON = "sim_bolt"
    WHAT = ("constraint", "bolt_connector")


class RigidBodiesCommand(_SetupCommand):
    TEXT = tr("Rigid Bodies")
    TIP = tr("Bodies that move and turn but do not bend: a tool, a table (event studies)")
    ICON = "sim_rigid_bodies"

    def run(self):
        from . import simulation_motion_ui

        study = require_study()
        if study is not None:
            simulation_motion_ui.open_rigid(study)


class _MotionCommand(_ExtraCommand):
    """A movement or a starting speed (simulation_motion_ui)."""

    def run(self):
        from . import simulation_motion_ui

        study = require_study()
        if study is not None:
            simulation_motion_ui.open_item(study, *self.WHAT)


class PrescribedTranslationCommand(_MotionCommand):
    TEXT = tr("Prescribed Translation")
    TIP = tr("Move a part by a distance, or hold it, step by step (event studies)")
    ICON = "sim_translation"
    WHAT = ("constraint", "prescribed_translation")


class PrescribedRotationCommand(_MotionCommand):
    TEXT = tr("Prescribed Rotation")
    TIP = tr("Turn a rigid body by an angle about an axis, step by step (event studies)")
    ICON = "sim_rotation"
    WHAT = ("constraint", "prescribed_rotation")


class LinearVelocityCommand(_MotionCommand):
    TEXT = tr("Initial Linear Velocity")
    TIP = tr("The speed bodies have when an event starts (Event Simulation)")
    ICON = "sim_linear_velocity"
    WHAT = ("load", "linear_velocity")


class AngularVelocityCommand(_MotionCommand):
    TEXT = tr("Initial Angular Velocity")
    TIP = tr("How fast bodies turn when an event starts (Event Simulation)")
    ICON = "sim_angular_velocity"
    WHAT = ("load", "angular_velocity")


class DropTestCommand(_SetupCommand):
    TEXT = tr("Drop Test")
    TIP = tr("Set up a fall from a height: the speed, the gravity and the floor (Event Simulation)")
    ICON = "sim_drop_test"

    def run(self):
        from . import simulation_event_ui

        study = require_study()
        if study is not None:
            simulation_event_ui.open_drop(study)


def dof_on():
    """True while DOF View is on (the menu's tick)."""
    return bool(STATE["dof"] and STATE["on"])


def gravity_on():
    """True when the active study has gravity on (the menu's tick)."""
    try:
        from . import simulation

        study = active_study()
        return bool(study is not None and simulation.settings(study)["gravity"]["on"])
    except Exception:
        return False


class GravityCommand(_SetupCommand):
    TEXT = tr("Toggle Gravity On/Off")
    TIP = tr("Switch the weight of the bodies on or off for this study (off by default)")
    ICON = "sim_gravity"

    def run(self):
        from . import simulation_dialogs

        study = require_study()
        if study is not None:
            simulation_dialogs.toggle_gravity(study)


class AutoContactsCommand(_SetupCommand):
    TEXT = tr("Automatic Contacts")
    TIP = tr("Find the bodies that touch and choose how they act on each other (Bonded: glued)")
    ICON = "sim_contacts"

    def run(self):
        from . import simulation_dialogs

        study = require_study()
        if study is not None:
            simulation_dialogs.open_contacts(study)


class ManualContactsCommand(_SetupCommand):
    TEXT = tr("Manual Contacts")
    TIP = tr("Click two bodies and choose how they act on each other")
    ICON = "sim_manual_contacts"

    def run(self):
        from . import simulation_contact_ui

        study = require_study()
        if study is not None:
            simulation_contact_ui.open_manual(study)


class ContactManagerCommand(_SetupCommand):
    TEXT = tr("Contact Manager")
    TIP = tr("Every pair of touching bodies, with a contact type per pair")
    ICON = "sim_contact_manager"

    def run(self):
        from . import simulation_dialogs

        study = require_study()
        if study is not None:
            simulation_dialogs.open_contact_manager(study)


class DOFViewCommand(_SetupCommand):
    TEXT = tr("DOF View")
    TIP = tr("On / off: arrows show how the bodies that are not held yet could still move")
    ICON = "sim_dof"

    def run(self):
        from . import simulation_dialogs

        study = require_study()
        if study is not None:
            simulation_dialogs.dof_view(study)


class SettingsCommand(_SetupCommand):
    TEXT = tr("Settings")
    TIP = tr("Study Settings: general, mesh, adaptive refinement")
    ICON = "sim_settings"

    def run(self):
        from . import simulation_dialogs

        study = require_study()
        if study is not None:
            simulation_dialogs.open_settings(study)


class LocalMeshCommand(_SetupCommand):
    TEXT = tr("Local Mesh Control")
    TIP = tr("Smaller mesh elements on picked faces or edges")
    ICON = "sim_local_mesh"

    def run(self):
        from . import simulation_panels

        study = require_study()
        if study is not None:
            simulation_panels.open_local_mesh(study)


class AttributesCommand(_SetupCommand):
    TEXT = tr("Load Case Attributes")
    TIP = tr("Every constraint and load of the study with where it is and how big")
    ICON = "sim_attributes"

    def run(self):
        from . import simulation_dialogs

        study = require_study()
        if study is not None:
            simulation_dialogs.open_attributes(study)


class PrecheckCommand(_SetupCommand):
    TEXT = tr("Pre-check")
    TIP = tr("Check the study before solving: what is missing or may be wrong")
    ICON = "sim_precheck"

    def run(self):
        from . import simulation_dialogs

        study = require_study()
        if study is not None:
            STATE["light_key"] = None
            refresh_light()
            simulation_dialogs.open_precheck(study)


class SolveCommand(_SetupCommand):
    TEXT = tr("Solve")
    TIP = tr("Solve the studies on this computer (CalculiX)")
    ICON = "sim_solve"

    def run(self):
        from . import simulation_solve_dialog

        if require_study() is not None:
            simulation_solve_dialog.open_solve()


class SolveConfigurationsCommand(_SetupCommand):
    TEXT = tr("Solve Configurations")
    TIP = tr("Solve the active study for every configuration of the design and compare them in a table")
    ICON = "sim_solve_configurations"

    def run(self):
        from . import simulation_configurations_ui

        study = require_study()
        if study is not None:
            simulation_configurations_ui.open_dialog(study)


class GenerateMeshCommand(_SetupCommand):
    TEXT = tr("Generate Mesh")
    TIP = tr("Make the mesh now and show it on the model (it is made at solve time otherwise)")
    ICON = "sim_mesh"

    def run(self):
        from . import simulation_solve_dialog

        study = require_study()
        if study is not None:
            simulation_solve_dialog.generate_mesh(study)


class JobStatusCommand(_SetupCommand):
    TEXT = tr("Job Status")
    TIP = (
        tr("The solve running now with its stages and Cancel, and this session's earlier solves "
        "and meshes (double-click a solved one to see its results)")
    )
    ICON = "sim_job_status"

    def run(self):
        from . import simulation_solve_dialog

        simulation_solve_dialog.show_status()


class ShowMeshCommand(_SetupCommand):
    TEXT = tr("Show Mesh")
    TIP = tr("Show or hide the mesh made by Generate Mesh on the model")
    ICON = "sim_mesh"

    def run(self):
        from . import simulation_solve_dialog

        simulation_solve_dialog.toggle_mesh()


class WorkspaceCommand:
    """The Simulation workspace for the search: "vibration" or "stress" typed in Design found nothing."""

    def GetResources(self):
        return {
            "MenuText": tr("Simulation Workspace"),
            "ToolTip": tr("Switch to the Simulation workspace: does it break, bend, shake, fold or get hot?"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            from . import ribbon_ui

            ribbon_ui.switch_workspace("simulation")
        except Exception as exc:
            warn("Simulation Workspace failed: %s" % exc)


COMMANDS = {
    "Fission180_SimulationWorkspace": WorkspaceCommand,
    "Fission180_SimNewStudy": NewStudyCommand,
    "Fission180_SimStudyMaterials": StudyMaterialsCommand,
    "Fission180_SimConstraints": ConstraintsCommand,
    "Fission180_SimLoads": LoadsCommand,
    "Fission180_SimThermalLoads": ThermalLoadsCommand,
    "Fission180_SimInjectionLocations": InjectionLocationsCommand,
    "Fission180_SimProcessSettings": ProcessSettingsCommand,
    "Fission180_SimSetupSummary": SetupSummaryCommand,
    "Fission180_SimGravity": GravityCommand,
    "Fission180_SimSimplify": SimplifyCommand,
    "Fission180_SimReplacePrimitives": ReplacePrimitivesCommand,
    "Fission180_SimLinearLoad": LinearLoadCommand,
    "Fission180_SimAngularLoad": AngularLoadCommand,
    "Fission180_SimPointMassAuto": PointMassAutoCommand,
    "Fission180_SimPointMassManual": PointMassManualCommand,
    "Fission180_SimRigidConnector": RigidConnectorCommand,
    "Fission180_SimBoltConnector": BoltConnectorCommand,
    "Fission180_SimRigidBodies": RigidBodiesCommand,
    "Fission180_SimPrescribedTranslation": PrescribedTranslationCommand,
    "Fission180_SimPrescribedRotation": PrescribedRotationCommand,
    "Fission180_SimLinearVelocity": LinearVelocityCommand,
    "Fission180_SimAngularVelocity": AngularVelocityCommand,
    "Fission180_SimDropTest": DropTestCommand,
    "Fission180_SimAutoContacts": AutoContactsCommand,
    "Fission180_SimManualContacts": ManualContactsCommand,
    "Fission180_SimContactManager": ContactManagerCommand,
    "Fission180_SimDOFView": DOFViewCommand,
    "Fission180_SimSettings": SettingsCommand,
    "Fission180_SimLocalMesh": LocalMeshCommand,
    "Fission180_SimAttributes": AttributesCommand,
    "Fission180_SimPrecheck": PrecheckCommand,
    "Fission180_SimSolve": SolveCommand,
    "Fission180_SimSolveConfigurations": SolveConfigurationsCommand,
    "Fission180_SimGenerateMesh": GenerateMeshCommand,
    "Fission180_SimJobStatus": JobStatusCommand,
    "Fission180_SimShowMesh": ShowMeshCommand,
}
from . import cooling_core  # noqa: E402

COMMANDS.update(cooling_core.setup_commands(_SetupCommand))
from . import shape_study_ui  # noqa: E402  (Shape Optimization's; it uses _SetupCommand above)

COMMANDS.update(getattr(shape_study_ui, "COMMANDS", {}))  # (loaded first, it is not done yet: it adds them itself)
for _name, _command in COMMANDS.items():
    _command.NAME = _name
