# SPDX-License-Identifier: LGPL-2.1-or-later
"""Simulation studies in a design (Fusion's Simulation workspace, Static Stress), the document
side: no Qt. The rules (settings, kinds, units, safety factor, colours, pre-check) are in
simulation_core.py; the dialogs in simulation_ui.py; the results display in
simulation_results_ui.py. Spec: docs/fission180/parity/simulation.md.

How a study is kept (saved with the design, never a timeline step, never in the browser's
design folders):

- A **study** is an App::FeaturePython (Fission180Type "SimStudy", proxy StudyProxy) holding its
  type, settings and study materials as JSON (`Fission180SimStudy`), the bodies it simulates
  (`SimBodies`; empty = the design's bodies, design_bodies), and a summary of its last
  solve (`Fission180SimResult`).
- Every **constraint** and **load** is an App::FeaturePython of its own (Fission180Type
  "SimItem", proxy ItemProxy): its picks in `References` (faces / edges / corners of the
  design's bodies, so FreeCAD keeps them through renames and edits), its kind and options as
  JSON (`Fission180SimItem`), `Suppressed`, and the study it belongs to (`SimStudy`).
- A **solve** makes the study's hidden run (`SimRun`, a FreeCAD Fem::FemAnalysis, Fission180Type
  "SimRun"): the simulation model (`SimModel`, a Part::Feature holding the study's solids in
  design coordinates; touching bodies, and bodies closer than the contact tolerance, are split
  where they meet so the mesh is shared and they are glued, Fusion's bonded contacts),
  FreeCAD's Gmsh mesh, CalculiX solver, materials, forces, pressures and gravity made from the
  study's items (picks found again on the model by their geometry), and the results CalculiX
  gives back (a Fem::FemResultObject; the safety factor at every node is kept in its
  UserDefined list). A new solve replaces the run only once it has succeeded: a failed or
  cancelled solve leaves the last results as they were (out of date).
- The **constraints** (Fixed, Pin, Frictionless, Prescribed Displacement), the loads FreeCAD
  has no object for (Moment, Bearing Load, Remote Force) and Remove rigid body modes are
  written into CalculiX's input by Fission 180 itself, node by node
  (simulation_core.node_constraints merges what several constraints ask of one node), with a
  reaction force printed for every constraint (summary "reactions").
- **Generate Mesh** (`Job(study, mesh_only=True)`) makes a run with only the mesh
  (`SimMeshRun`), next to the last results; `mesh_object()` / `mesh_summary()` read it.
- A **local mesh control** is a study item too (category "mesh"): smaller elements on its
  faces, edges or bodies, blending into the global size (Gmsh size fields).

Solving: `solve(study)` does everything and waits (scripts, the AI, tests); `Job(study)` does
the same in stages so a dialog stays responsive: model, mesh, input, solver and results, with
the slow programs (Gmsh, CalculiX, Netgen when Gmsh cannot mesh) in a background thread and
everything that touches the document on the caller's thread (`Job.poll()` from a timer), and
`Job.cancel()`. Nothing a solve makes lands in the undo history (an undo step the caller left
open is closed first), and its temporary folder is removed whatever happens.
"""

import hashlib
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading
import time

import FreeCAD as App

from . import bodies, body_gap, change_log, log, mass_exact, warn
from . import shape_box, shape_id, shape_print
from . import simulation_balance
from . import simulation_core as core
from . import simulation_event_core as event_core
from . import simulation_extras as extras
from . import simulation_extras_core as xcore
from . import simulation_io as sio
from . import simulation_lattice as lattices
from . import simulation_meeting_core as meets
from . import simulation_nonlinear_core as nl_core
from . import simulation_own as own_solver
from . import simulation_print as printing
from . import simulation_print_core as print_core
from . import simulation_shake_core as shake_core
from . import simulation_simplify as simplify
from . import simulation_studies as studies_side
from . import simulation_motion_core as motion_core
from . import simulation_studies_core as rules
from . import simulation_time_core as time_core
from .ai import geometry_facts
from .i18n import known_text, tfmt, tjoin, tr, trn

STUDY = "SimStudy"
ITEM = "SimItem"
RUN = "SimRun"
MODEL = "SimModel"
HELPER = "SimHelper"  # a hidden line that gives a FreeCAD force its direction
STUDY_PROP = "Fission180SimStudy"  # JSON: {"type", "settings", "materials", "safety" (body_basis)}
ITEM_PROP = "Fission180SimItem"  # JSON: {"category", "kind", "options"}
RESULT_PROP = "Fission180SimResult"  # JSON: the summary of the last solve
MESH_PROP = "Fission180SimMesh"  # JSON: the statistics of the last mesh (Generate Mesh or solve)
CASE_PROP = "Fission180SimCase"  # a result object's load case id
CONTACT_PRESSURE_PROP = "Fission180ContactPressure"  # per node (MPa), with such contacts
EVENT_PROPS = {  # per node (mm/s, mm/s2), of an Event Simulation
    "velocity": "Fission180Velocity",
    "acceleration": "Fission180Acceleration",
}
STRAIN_PROP = "Fission180Strain"  # per node: the equivalent strain, of results without its components
HEAT_PROPS = {  # per node, of the studies that find temperatures (°C, kW/m2, °C/mm)
    "temperature": "Fission180Temperature",
    "heat_flux_x": "Fission180HeatFluxX",
    "heat_flux_y": "Fission180HeatFluxY",
    "heat_flux_z": "Fission180HeatFluxZ",
    "gradient": "Fission180ThermalGradient",
}
HEAT_PROPS.update(  # (and what an Injection Molding study finds: "Fission180FillTime"...)
    (key, "Fission180" + key.title().replace("_", "")) for key, _t, _u in core.MOLD_RESULTS
)
TYPE_PROP = "Fission180Type"
GEOMETRY_TOL = 1e-3  # mm: a model face lies on a picked face when its points are this close

SimulationError = core.SimulationError


# -- the saved objects (module and class names are written into files: never rename) -------------
class StudyProxy:
    """A simulation study. Saved as "fission180.simulation.StudyProxy"."""

    def __init__(self, obj):
        obj.Proxy = self
        StudyProxy.ensure(obj)

    @staticmethod
    def ensure(obj):
        bodies.add_prop(obj, "App::PropertyString", STUDY_PROP, "Fission180")
        bodies.add_prop(obj, "App::PropertyString", RESULT_PROP, "Fission180")
        bodies.add_prop(obj, "App::PropertyString", MESH_PROP, "Fission180")
        bodies.add_prop(obj, "App::PropertyLinkListHidden", "SimBodies", "Fission180")
        bodies.add_prop(obj, "App::PropertyLinkHidden", "SimRun", "Fission180")
        bodies.add_prop(obj, "App::PropertyLinkHidden", "SimMeshRun", "Fission180")

    def onDocumentRestored(self, obj):
        StudyProxy.ensure(obj)

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


class ItemProxy:
    """A constraint or load of a study. Saved as "fission180.simulation.ItemProxy"."""

    def __init__(self, obj):
        obj.Proxy = self
        ItemProxy.ensure(obj)

    @staticmethod
    def ensure(obj):
        bodies.add_prop(obj, "App::PropertyString", ITEM_PROP, "Fission180")
        bodies.add_prop(obj, "App::PropertyLinkHidden", "SimStudy", "Fission180")
        if "References" not in obj.PropertiesList:
            obj.addProperty(
                "App::PropertyLinkSubListGlobal", "References", "Fission180", "What it is on"
            )
        bodies.add_prop(obj, "App::PropertyBool", "Suppressed", "Fission180", hidden=False)

    def onDocumentRestored(self, obj):
        ItemProxy.ensure(obj)

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


# -- finding studies and items ---------------------------------------------------------------------
def _type(obj):
    try:
        return getattr(obj, TYPE_PROP, "") or ""
    except Exception:
        return ""


def is_study(obj):
    return _type(obj) == STUDY


_STUDIES = change_log.Chosen(is_study)  # (asked for at every click in the workspace)


def is_item(obj):
    return _type(obj) == ITEM


_ITEMS = change_log.Chosen(is_item)  # (asked for some hundred times while one study is solved)


def is_simulation_object(obj):
    """Anything a study made (study, item, run, model, FreeCAD's FEM objects inside a run):
    never a body, a step or a design folder entry."""
    if _type(obj) in (STUDY, ITEM, RUN, MODEL, HELPER):
        return True
    try:
        for parent in obj.InList:
            if _type(parent) == RUN:
                return True
    except Exception:
        pass
    return False


def studies(doc, every=False):
    """The design's simulation studies; every: Generative Design's too (generative.py)."""
    if doc is None:
        return []
    found = (o for o in _STUDIES.of(doc) if every or not hasattr(o, "Fission180Generative"))
    return sorted(found, key=lambda o: o.ID)


def items(study, category=None, case=None):
    """The study's constraints and loads in the order they were made (category:
    "constraint" / "load" / "mesh" / None for every one). case: None = every load case,
    "active" = the study's active load case, or a load case's id: its constraints and loads
    only (local mesh controls belong to the study, not to a load case). The study's Simplify
    item (simulation_simplify) only when asked for: "simplify", or "all" for every item."""
    if study is None:
        return []
    if case == "active":
        case = active_case(study)
    found = []
    for o in _ITEMS.of(study.Document):
        if getattr(o, "SimStudy", None) is study:
            data = item_data(o)
            if category is None and data.get("category") == "simplify":
                continue
            if category not in (None, "all") and data.get("category") != category:
                continue
            if case is not None and data.get("category") not in core.STUDY_WIDE:
                if str(data.get("case") or FIRST_CASE) != case:
                    continue
            found.append(o)
    return sorted(found, key=lambda o: o.ID)


# -- load cases ------------------------------------------------------------------------------------
# Fusion's Static Stress study holds one or more load cases: each its own constraints, loads and
# gravity's on / off stays the study's; the bodies, materials, contacts and mesh are shared. The
# study's data keeps [{"id", "label"}] as "cases" (none saved = one case "1", "Load Case 1", as
# every study made before 0.1.0-beta.4.5.1) and "active_case"; an item keeps its case's id
# ("case"; none = "1"). The solve solves every case on the same mesh, one after the other.
FIRST_CASE = "1"


def load_cases(study):
    """[{"id", "label"}] of the study's load cases, in order."""
    found = []
    for row in study_data(study).get("cases") or []:
        if isinstance(row, dict) and row.get("id") and row["id"] not in [c["id"] for c in found]:
            entry = {"id": str(row["id"]), "label": str(row.get("label") or row["id"])}
            if isinstance(row.get("gravity"), dict):
                entry["gravity"] = core.settings({"gravity": row["gravity"]})["gravity"]
            found.append(entry)
    return found or [{"id": FIRST_CASE, "label": "Load Case 1"}]  # no-tr (a name in the design)


def active_case(study):
    """The id of the study's active load case (the SETUP commands, the glyphs and the results
    shown are of it)."""
    ids = [c["id"] for c in load_cases(study)]
    chosen = str(study_data(study).get("active_case") or "")
    return chosen if chosen in ids else ids[0]


def shown_case(study, active=None):
    """The id of the result set shown: a mode (the one chosen last, else how the part shakes when
    that was asked for, else the first that is a vibration) or a moment (else the last) of a study
    whose results are such, the active load case of every other. active: of this load case instead
    of the active one."""
    done = bodies.load_meta(study, RESULT_PROP)
    active = active or active_case(study)
    found = [i for i in _solved_sets(study, done) if rules.load_case_of(i) == active]
    if not found:
        return active
    chosen = study_data(study).get("shown_mode")
    if chosen in found:
        return chosen
    if rules.is_moment(found[-1]):
        return found[-1]
    shaken = [i for i in found if rules.shown_kind("", i) == rules.SHAKE]
    if shaken:
        return shaken[-1]
    rows = _of_case(done, active).get("modes") or []
    first = rules.mode_id(rules.first_mode(rows), active)
    return first if first in found else found[0]


def _solved_sets(study, done):
    """The ids of a solve's modes or moments, in order ([]: its results are plain load cases)."""
    ids = [i for i in done.get("by_case") or () if rules.is_set(i)]
    if not ids:
        return []
    known = {c["id"] for c in load_cases(study)}
    return rules.set_order(i for i in ids if rules.load_case_of(i) in known)


def _of_case(done, case):
    """What a result summary says of a whole load case ("modes", "moments", "words"...): in its
    "by_load" with several of them, else in the summary itself."""
    return (done.get("by_load") or {}).get(case) or done


def case_label(study, case):
    """A load case's name, or a mode's with its frequency or load factor, or a moment's time."""
    if rules.is_set(case):
        done = bodies.load_meta(study, RESULT_PROP).get("cases") or {}
        own = tr("Mode {n}", n=rules.mode_number(case)) if rules.is_mode(case) else case
        return known_text(done.get(case, own))
    return next((c["label"] for c in load_cases(study) if c["id"] == case), str(case))


def case_gravity(study, case):
    """{"on", "direction", "g"} of load case `case`: its own, or (the first case of a study
    saved before load cases had gravity) the study's."""
    for c in load_cases(study):
        if c["id"] == case and c.get("gravity"):
            return dict(c["gravity"])
    return dict(study_data(study)["settings"]["gravity"])


def set_case_gravity(study, case, values):
    """Change load case `case`'s gravity (a partial dict is merged into it)."""
    current = case_gravity(study, case)
    current.update(values or {})
    current = core.settings({"gravity": current})["gravity"]
    cases = load_cases(study)
    data = study_data(study)
    own = any(c["id"] == case and c.get("gravity") for c in cases)
    if case == cases[0]["id"] and not own:
        data["settings"]["gravity"] = current  # (where a study kept it before load cases)
    else:
        for c in cases:
            if c["id"] == case:
                c["gravity"] = current
        data["cases"] = cases
    _save(study, STUDY_PROP, data)


def case_of(item):
    """The id of the load case a constraint or load belongs to."""
    return str(item_data(item).get("case") or FIRST_CASE)


def set_active_case(study, case):
    """Make load case `case` the active one (its setup, glyphs and results are shown); a mode's
    or a moment's id: the one shown."""
    if rules.is_set(case):
        if case not in solved_cases(study):
            raise SimulationError(
                "%s has no %s %d."  # no-tr (only a script can ask for it)
                % (study.Label, "mode" if rules.is_mode(case) else "result", rules.set_parts(case)[2])
            )
        data = study_data(study)
        if shown_case(study) != case:
            data["shown_mode"] = case
            if active_case(study) != rules.load_case_of(case):
                data["active_case"] = rules.load_case_of(case)
            _save(study, STUDY_PROP, data)
        return
    if case not in [c["id"] for c in load_cases(study)]:
        raise SimulationError("%s has no load case %r." % (study.Label, case))  # no-tr
    data = study_data(study)
    if data.get("active_case") != case:
        data["active_case"] = case
        _save(study, STUDY_PROP, data)


def add_load_case(study, label=None, copy_from=None):
    """A new load case (Fusion: New Load Case; with `copy_from`, a case's id, its copy with
    the same constraints and loads: Clone Load Case), made active. Returns its id."""
    cases = load_cases(study)
    labels = [c["label"] for c in cases]
    new_id = str(max(int(c["id"]) if c["id"].isdigit() else 0 for c in cases) + 1)
    if label:
        label = str(label).strip()
        if label in labels:
            raise SimulationError(tr("{study} already has a load case named {label}.", study=study.Label, label=label))
    else:
        label = "Load Case %d" % _label_number(labels, "Load Case")  # no-tr (a name in the design)
    gravity = (
        case_gravity(study, str(copy_from))
        if copy_from is not None
        else dict(core.settings({"gravity": {"on": False}})["gravity"])
    )
    if copy_from is None:
        # (Fusion: a new load case starts without gravity; its direction as the study's)
        gravity["direction"] = case_gravity(study, active_case(study))["direction"]
    data = study_data(study)
    data["cases"] = cases + [{"id": new_id, "label": label, "gravity": gravity}]
    data["active_case"] = new_id
    _save(study, STUDY_PROP, data)
    if copy_from is not None:
        doc = study.Document
        for item in items(study, case=str(copy_from)):
            if item_data(item).get("category") in core.STUDY_WIDE:
                continue
            d = dict(item_data(item))
            d["case"] = new_id
            obj = doc.addObject("App::FeaturePython", "SimItem")
            ItemProxy(obj)
            bodies.mark(obj, ITEM)
            bodies.hide_from_timeline(obj)
            obj.SimStudy = study
            obj.References = item.References
            title = core.kind_info(d["category"], d["kind"])["title"]
            obj.Label = "%s %d" % (title, _label_number(_all_item_labels(doc, obj), title))
            obj.Suppressed = bool(item.Suppressed)
            _save(obj, ITEM_PROP, d)
            _copy_direction(item, obj)
            _clean(obj)
    _clean(study)
    return new_id


def rename_load_case(study, case, label):
    label = str(label or "").strip()
    if not label:
        raise SimulationError(tr("A load case needs a name."))
    cases = load_cases(study)
    if case not in [c["id"] for c in cases]:
        raise SimulationError("%s has no load case %r." % (study.Label, case))  # no-tr
    if any(c["label"] == label and c["id"] != case for c in cases):
        raise SimulationError(tr("{study} already has a load case named {label}.", study=study.Label, label=label))
    for c in cases:
        if c["id"] == case:
            c["label"] = label
    data = study_data(study)
    data["cases"] = cases
    _save(study, STUDY_PROP, data)


def delete_load_case(study, case):
    """Delete a load case with its constraints and loads (a study keeps at least one)."""
    cases = load_cases(study)
    if case not in [c["id"] for c in cases]:
        raise SimulationError("%s has no load case %r." % (study.Label, case))  # no-tr
    if len(cases) == 1:
        raise SimulationError(tr("A study keeps at least one load case."))
    for item in items(study, case=case):
        if item_data(item).get("category") not in core.STUDY_WIDE:
            delete_item(item)
    data = study_data(study)
    data["cases"] = [c for c in cases if c["id"] != case]
    if data.get("active_case") == case or data.get("active_case") not in [
        c["id"] for c in data["cases"]
    ]:
        data["active_case"] = data["cases"][0]["id"]
    _save(study, STUDY_PROP, data)


def study_of(item):
    return getattr(item, "SimStudy", None) if is_item(item) else None


# -- studies ---------------------------------------------------------------------------------------
def _label_number(labels, stem):
    taken = set(labels)
    n = 1
    while any(
        label == "%s %d" % (stem, n) or label.startswith("%s %d " % (stem, n)) for label in taken
    ):
        n += 1
    return n


def _all_item_labels(doc, but=None):
    """Every study item's label in the design (FreeCAD keeps labels unique in a document, so
    items are numbered across all studies: "Fixed 1" in the first study, "Fixed 2" next)."""
    return [o.Label for o in doc.Objects if is_item(o) and o is not but]


def create_study(doc, kind="static_stress", label=None, study_bodies=None):
    """A new study of `kind` (simulation_core.STUDY_TYPES). Fusion names it "Study 1 - Static
    Stress"; `study_bodies` (default: the design's bodies, shown or hidden: design_bodies)."""
    if doc is None:
        raise SimulationError(tr("Open a design first."))
    if not core.study_type_available(kind):
        raise SimulationError(
            tjoin(" ", [
                tr("{type} studies are not in Fission 180 yet.", type=core.study_type_title(kind)),
                core.not_available_text(kind),
            ])
        )
    obj = doc.addObject("App::FeaturePython", "SimStudy")
    StudyProxy(obj)
    bodies.mark(obj, STUDY)
    bodies.hide_from_timeline(obj)
    number = _label_number([s.Label for s in studies(doc) if s is not obj], "Study")
    obj.Label = label or "Study %d - %s" % (number, core.study_type_title(kind))
    _save(obj, STUDY_PROP, {"type": kind, "settings": core.settings(), "materials": {}})
    if study_bodies:
        obj.SimBodies = list(study_bodies)
    if kind == rules.MOLDING:
        from . import simulation_molding

        simulation_molding.begin(obj)
    _clean(obj)
    return obj


def study_data(study):
    data = bodies.load_meta(study, STUDY_PROP)
    data.setdefault("type", "static_stress")
    data["settings"] = core.settings(data.get("settings"))
    data.setdefault("materials", {})
    return data


def settings(study):
    """The study's settings; "gravity" is the active load case's (Fusion keeps gravity in each
    load case)."""
    out = study_data(study)["settings"]
    out["gravity"] = case_gravity(study, active_case(study))
    return out


def removes_rigid(study):
    """Whether Remove rigid body modes holds the model in this study. A free part of a Modal
    Frequencies study is not held by it, whatever the setting says (it may come from a study of
    another type): three corners held would give other frequencies."""
    data = study_data(study)
    return bool(data["settings"]["remove_rigid"]) and not rules.no_rigid(data["type"])


def set_settings(study, new):
    """Change a study's settings (a partial dict is merged into the current settings)."""
    new = dict(new or {})
    gravity = new.pop("gravity", None)
    if "event_duration" in new:  # (refused, never changed to one that fits)
        wrong = event_core.duration_problem(new["event_duration"])
        if wrong:
            raise SimulationError(wrong)
    data = study_data(study)
    merged = data["settings"]
    for key, value in new.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key].update(value)
        else:
            merged[key] = value
    data["settings"] = core.settings(merged)
    if "safety_basis" in new:
        data.pop("safety", None)  # (the study's basis is every body's: set_body_basis for one)
    _save(study, STUDY_PROP, data)
    if gravity is not None:
        set_case_gravity(study, active_case(study), gravity)
    if "keep_results" in new:
        apply_keep_results(study)
    return settings(study)


def delete_study(study):
    doc = study.Document
    for item in items(study, "all"):
        doc.removeObject(item.Name)
    _remove_run(study)
    _remove_run(study, "SimMeshRun")
    doc.removeObject(study.Name)


def clone_study(study, label=None):
    """Fusion's Clone Study: a copy with the same bodies, settings, materials, constraints,
    loads and mesh controls, and no results."""
    doc = study.Document
    data = study_data(study)
    copy = create_study(doc, data["type"], label, list(getattr(study, "SimBodies", []) or []))
    _save(copy, STUDY_PROP, data)
    for item in items(study, "all"):
        d = item_data(item)
        obj = doc.addObject("App::FeaturePython", "SimItem")
        ItemProxy(obj)
        bodies.mark(obj, ITEM)
        bodies.hide_from_timeline(obj)
        obj.SimStudy = copy
        obj.References = item.References
        title = core.kind_info(d["category"], d["kind"])["title"]
        obj.Label = "%s %d" % (title, _label_number(_all_item_labels(doc, obj), title))
        obj.Suppressed = bool(item.Suppressed)
        _save(obj, ITEM_PROP, d)
        _copy_direction(item, obj)
    own_solver.ask(study, "clone", copy)
    _clean(copy)
    return copy


def _save(obj, prop, data):
    bodies.save_meta(obj, prop, data)
    _clean(obj)


def _clean(*objs):
    """Studies and their items have nothing to compute (their execute does nothing): a change
    Fission 180 makes to one leaves no recompute mark ("touched"), so the design does not ask for
    a recompute after a solve or a setting changed after it (a study changed after its solve
    was still touched when the design was saved, and came back touched). The design is still
    marked modified (Save asks), and the results' fingerprint still sees the change."""
    for obj in objs:
        try:
            obj.purgeTouched()
        except Exception:
            pass


def study_bodies(study):
    """The solid bodies the study simulates, in the design's order: the ones chosen for it
    (SimBodies), else the design's (design_bodies), less the bodies a Point Mass (Auto) stands
    for and the ones another body's primitive stands for (Replace with Primitives)."""
    found = chosen_bodies(study)
    replaced = set(extras.replaced_bodies(study)) | simplify.gone_bodies(study)
    return [b for b in found if b.Name not in replaced] if replaced else found


def chosen_bodies(study):
    """study_bodies with the bodies a Point Mass (Auto) stands for (they are not meshed, but
    their study material gives the mass)."""
    doc = study.Document
    chosen = [b for b in (getattr(study, "SimBodies", None) or []) if bodies.has_solid(b)]
    if chosen:
        return sorted(chosen, key=lambda b: b.ID)
    return design_bodies(doc)


def design_bodies(doc):
    """The bodies a study of the whole design simulates (Fusion: the simulation model is the
    design's bodies): every body with a solid, shown or hidden, but not the ones a step uses
    up (a Combine without Keep Tools: they are no longer part of the design) nor the ones the
    history marker has not made yet. Never by what is shown: it went by the eyes, so turning a
    body's eye off after a solve (the RESULTS tab says to, to look inside) made the results
    out of date, and changed the bodies the next solve took."""
    if doc is None:
        return []
    for name in ("combine", "mesh", "extrude_bodies"):  # (the steps that use bodies up)
        try:
            __import__("fission180." + name)
        except Exception:
            pass
    used = set()  # (solid_bodies has none that a step uses up)
    try:  # (what the active configuration has not: another variant's rib made this one stiff)
        from . import configurations

        used = configurations.hidden_by_table(doc)
    except Exception as exc:
        warn("simulation: the configuration's bodies: %s" % exc)
    return [
        b
        for b in lattices.solid_bodies(doc)
        if b.Name not in used and not getattr(b, "Fission180RolledHidden", False)
    ]


# -- constraints and loads -------------------------------------------------------------------------
def item_data(item):
    data = bodies.load_meta(item, ITEM_PROP)
    data.setdefault("category", "constraint")
    data.setdefault("kind", "fixed")
    data.setdefault("options", {})
    return data


# A load made with Direction Type Angle: {"angles": the turns (degrees) from its first face's
# normal, "vector": the direction they gave}. The angles hold only while the load's vector is
# still that one (a vector changed by Undo, a script or the AI since is what counts).
ANGLES_PROP = "SimDirectionAngles"


def direction_angles(item, opts):
    """The turns (degrees) of an item made with Direction Type Angle, or None."""
    meta = bodies.load_meta(item, ANGLES_PROP)
    angles, vector = meta.get("angles"), meta.get("vector")
    if opts.get("direction") != "vector" or not angles or not vector:
        return None
    now = opts.get("vector") or []
    if len(now) != 3 or any(abs(float(a) - float(b)) > 1e-9 for a, b in zip(vector, now)):
        return None
    return [float(a) for a in angles]


# A Bearing Load whose direction is a flat face's normal or a straight edge (Fusion's Reference):
# the pick; it counts while ANGLES_PROP says so, with the vector it gave, as for the angles
REFERENCE_PROP = "DirectionFrom"


def direction_reference(item, opts):
    """(object, element name) the direction of the item is taken from, or None."""
    meta = bodies.load_meta(item, ANGLES_PROP)
    vector, now = meta.get("vector"), opts.get("vector")
    if not meta.get("reference") or not vector or not now:
        return None
    if any(abs(float(a) - float(b)) > 1e-9 for a, b in zip(vector, now)):
        return None
    picks = _picks(getattr(item, REFERENCE_PROP, None))
    return picks[0] if picks else (None, "")


def reference_direction(pick):
    """The unit direction a flat face (into its body) or a straight edge gives, or None."""
    obj, name = pick
    try:
        element = bodies.global_shape(obj, copy=False).getElement(name.split(".")[-1])
        if element.ShapeType == "Face" and not _flat(element):
            return None
        if element.ShapeType == "Edge" and "Line" not in element.Curve.TypeId:
            return None
        found = extras.element_axis(element)
    except Exception:  # (gone: "?Face5", or its body)
        return None
    return None if found is None else list(found[1])


def keep_direction(item, angles=None, reference=None):
    """Remember what the direction of `item` is counted from: the turns (degrees) from its first
    face, or the pick (object, element name) it is taken from; neither: a plain vector."""
    if angles is None and reference is None:
        if getattr(item, ANGLES_PROP, None):
            bodies.save_meta(item, ANGLES_PROP, {})
        return
    meta = {"vector": item_data(item)["options"].get("vector")}
    if reference is not None:
        meta["reference"] = True
        if REFERENCE_PROP not in item.PropertiesList:
            item.addProperty("App::PropertyLinkSubListGlobal", REFERENCE_PROP, "Fission180", "")
        setattr(item, REFERENCE_PROP, [(reference[0], reference[1])])
    else:
        meta["angles"] = list(angles)
    bodies.save_meta(item, ANGLES_PROP, meta)


def _copy_direction(source, target):
    meta = bodies.load_meta(source, ANGLES_PROP)
    if meta:
        bodies.save_meta(target, ANGLES_PROP, meta)
    if meta.get("reference"):
        target.addProperty("App::PropertyLinkSubListGlobal", REFERENCE_PROP, "Fission180", "")
        setattr(target, REFERENCE_PROP, getattr(source, REFERENCE_PROP))


REFERENCE_LOST = tr("%s: the face or edge that gives its direction is gone: edit it and pick again.")


def angle_base(kind, refs):
    """Where a direction given by angles starts, for the picks `refs`: into the first face for a
    force, out of it for a moment's axis, across the hole for a bearing load; None without a
    face."""
    if kind == "bearing":
        axis = round_axis(refs)
        return None if axis is None else core.across_axis(axis)
    for obj, name in _picks(refs):
        name = name.split(".")[-1]
        if not name.startswith("Face"):
            continue
        try:
            face = bodies.global_shape(obj, copy=False).getElement(name)
            n = face.normalAt(*_middle_uv(face))
        except Exception:
            continue
        side = -1.0 if kind == "force" else 1.0  # (a force pushes into its face)
        return [side * c for c in n]
    return None


def current_options(item):
    """An item's options as the design is now: a direction given as an Angle from a face, or
    taken from a face or an edge, turns with it (a component turned after the load was made
    kept the old direction, and the results looked fine)."""
    data = item_data(item)
    opts = core.options(data["category"], data["kind"], data["options"])
    reference = direction_reference(item, opts)
    if reference is not None:
        found = reference_direction(reference)
        if found is None:
            raise SimulationError(REFERENCE_LOST % item.Label)
        opts["vector"] = found
        return opts
    angles = direction_angles(item, opts)
    if angles is None:
        return opts
    from . import simulation_setup_core

    picks = [(obj, name) for obj, names, _moved in resolve_picks(item) for name in names]
    base = angle_base(data["kind"], picks)
    if base is not None:
        opts["vector"] = simulation_setup_core.turned(base, angles)
    return opts


def _picks(refs):
    """[(obj, sub)] from what FreeCAD's LinkSubList gives or from [(obj, "Face1"), (obj,
    ["Face2", "Face3"])]."""
    out = []
    for entry in refs or []:
        obj, subs = entry[0], entry[1]
        if isinstance(subs, str):
            subs = [subs]
        for sub in subs or [""]:
            out.append((obj, sub))
    return out


def _element_kind(sub):
    name = sub.split(".")[-1]
    for prefix, kind in (("Face", "faces"), ("Edge", "edges"), ("Vertex", "vertices")):
        if name.startswith(prefix):
            return kind
    return "bodies"


def _global_once(obj, shapes):
    """bodies.global_shape(obj, copy=False), kept in `shapes` for the caller's loop over its
    picks: a moved body (or one in a moved component) is copied once, not once per pick
    (40 ms a copy of a 366-face plate, sweep S12-06)."""
    key = (obj.Document.Name, obj.Name)
    shape = shapes.get(key)
    if shape is None:
        shape = shapes[key] = bodies.global_shape(obj, copy=False)
    return shape


def _surface_of(obj, sub, shapes=None):
    try:
        shape = (
            bodies.global_shape(obj, copy=False) if shapes is None else _global_once(obj, shapes)
        )
        element = shape.getElement(sub.split(".")[-1])
        return element.Surface.TypeId.split("::")[-1].lower().replace("geom", "")
    except Exception:
        return None


def describe_picks(refs):
    """[(element kind, surface)] of picks, as simulation_core.check wants them."""
    out = []
    shapes = {}
    for obj, sub in _picks(refs):
        kind = _element_kind(sub)
        out.append((kind, _surface_of(obj, sub, shapes) if kind == "faces" else None))
    return out


def round_axis(refs):
    """The axis (x, y, z) of the first round (cylindrical) face of the picks, in design
    coordinates, or None."""
    shapes = {}
    for obj, sub in _picks(refs):
        try:
            face = _global_once(obj, shapes).getElement(sub.split(".")[-1])
            surface = face.Surface
            if "Cylinder" in surface.TypeId or "Cone" in surface.TypeId:
                return (surface.Axis.x, surface.Axis.y, surface.Axis.z)
        except Exception:
            continue
    return None


def _bearing_direction(kind, given, opts, refs):
    """A Bearing Load presses across its hole: with no direction given the default is turned
    across the picked hole's axis (core.across_axis); a direction along the axis is refused
    (no side would take the load)."""
    if kind != "bearing":
        return opts
    axis = round_axis(refs)
    if axis is None:
        return opts
    if "vector" not in (given or {}):
        opts["vector"] = core.across_axis(axis)
    elif core.runs_along(opts.get("vector") or (0.0, 0.0, -1.0), axis):
        raise SimulationError(core.BEARING_ALONG)
    return opts


SURFACES = ("convection", "radiation")  # (loads that are on much of a part's outside)


def _face_counts(refs):
    """{body name: how many faces it has} of the bodies with picked faces: when a body gets more
    of them later (a tenth fin), the pre-check asks whether they belong to the load too."""
    found = {}
    for obj, sub in _picks(refs):
        body = obj if bodies.is_body(obj) else bodies.body_of(obj)
        if sub and body is not None:
            found[body.Name] = len(body.Shape.Faces)
    return found


def new_faces(item):
    """[(body, how many faces more it has than when the item was put on faces of it)]."""
    was = item_data(item).get("faces") or {}
    now = _face_counts(item.References)
    doc = item.Document
    return [(doc.getObject(n), now[n] - was[n]) for n in now if now[n] > was.get(n, now[n])]


def add_item(study, category, kind, refs, opts=None, label=None, case=None, roles=None):
    """A new constraint (category "constraint") or load ("load") of `kind` on `refs`, in
    load case `case` (the study's active one by default). roles: one word per pick, for the
    kinds whose picks are for different things (simulation_extras)."""
    info = core.kind_info(category, kind)
    if not info.get("built"):
        raise SimulationError("%s is not in Fission 180 yet." % info["title"])  # no-tr
    refused = rules.refused_item(study_data(study)["type"], category, info.get("family"), kind)
    if refused:
        raise SimulationError(refused)
    given = opts
    opts = _bearing_direction(kind, given, core.options(category, kind, opts), refs)
    problems = core.check(category, kind, opts, describe_picks(refs), roles)
    if problems:
        raise SimulationError(tjoin(" ", problems))
    if info.get("roles"):
        roles = extras.ordered_roles(refs, roles)
    doc = study.Document
    obj = doc.addObject("App::FeaturePython", "SimItem")
    ItemProxy(obj)
    bodies.mark(obj, ITEM)
    bodies.hide_from_timeline(obj)
    obj.SimStudy = study
    obj.References = _link_list(refs)
    number = _label_number(_all_item_labels(doc, obj), info["title"])
    obj.Label = label or "%s %d" % (info["title"], number)
    data = {"category": category, "kind": kind, "options": opts, "sigs": _signatures(refs)}
    if kind in SURFACES:
        data["faces"] = _face_counts(refs)
    if info.get("roles"):
        data["roles"] = roles
    if category not in core.STUDY_WIDE:
        if case is None:
            case = active_case(study)
        if str(case) not in [c["id"] for c in load_cases(study)]:
            raise SimulationError("%s has no load case %r." % (study.Label, case))  # no-tr
        if str(case) != FIRST_CASE:
            data["case"] = str(case)
    _save(obj, ITEM_PROP, data)
    return obj


def update_item(item, refs=None, opts=None, suppressed=None, roles=None):
    data = item_data(item)
    category, kind = data["category"], data["kind"]
    new_opts = core.options(category, kind, dict(data["options"], **(opts or {})))
    new_refs = refs if refs is not None else item.References
    if kind == "bearing" and (opts or {}).get("vector") is not None:
        _bearing_direction(kind, opts, new_opts, new_refs)
    has_roles = bool(core.kind_info(category, kind).get("roles"))
    new_roles = (roles if refs is not None else extras.roles_of(item)) if has_roles else None
    problems = core.check(category, kind, new_opts, describe_picks(new_refs), new_roles)
    if problems:
        raise SimulationError(tjoin(" ", problems))
    if refs is not None:
        if has_roles:
            data["roles"] = extras.ordered_roles(refs, new_roles)
        item.References = _link_list(refs)
        data["sigs"] = _signatures(refs)
        if kind in SURFACES:
            data["faces"] = _face_counts(refs)
    data["options"] = new_opts
    _save(item, ITEM_PROP, data)
    if suppressed is not None:
        item.Suppressed = bool(suppressed)
    _clean(item)
    return item


def delete_item(item):
    item.Document.removeObject(item.Name)


def _link_list(refs):
    grouped = {}
    order = []
    for obj, sub in _picks(refs):
        if obj.Name not in grouped:
            grouped[obj.Name] = (obj, [])
            order.append(obj.Name)
        if sub not in grouped[obj.Name][1]:
            grouped[obj.Name][1].append(sub)
    # (a whole object is the element "": FreeCAD drops an entry with no element at all)
    return [(grouped[n][0], grouped[n][1] or [""]) for n in order]


def is_thermal(item):
    """True for a thermal load (a temperature, heat, air)."""
    data = item_data(item)
    if data["category"] != "load":
        return False
    return core.kind_info("load", data["kind"]).get("family") == "thermal"


def is_holding(item):
    """True for a constraint that holds the model in place (a connector only joins)."""
    return item_data(item)["category"] == "constraint" and not extras.is_connector(item)


def _needs_no_pick(item):
    data = item_data(item)
    return bool(core.kind_info(data["category"], data["kind"]).get("optional"))


def lost_items(study):
    """Items whose picks are gone (deleted geometry, found nowhere by their shape): the
    pre-check refuses them."""
    lost = []
    for item in items(study):
        if item.Suppressed:
            continue
        resolved = resolve_picks(item)
        if not resolved and _needs_no_pick(item):
            continue
        if not resolved or any(not names for _obj, names, _moved in resolved):
            lost.append(item)
            continue
        reference = direction_reference(item, item_data(item)["options"])
        if reference is not None and reference_direction(reference) is None:
            lost.append(item)
    return lost


# -- picks that survive edits ----------------------------------------------------------------------
# FreeCAD follows a picked face through later edits by its history, and marks it lost ("?Face5")
# when it cannot (a Press Pull, a direct edit, a step changed early in the timeline). Every pick
# also remembers its shape (_signature: the kind of surface, its normal or axis, where it is,
# its size), and a pick FreeCAD lost is found again by that shape: the same face where it was
# (split in pieces: all of them), or the face it moved to.
def _vec(v):
    return [round(v.x, 9), round(v.y, 9), round(v.z, 9)]


def _signature(element):
    """What a picked face / edge / corner looks like, in design coordinates."""
    kind = element.ShapeType
    out = {"kind": kind}
    try:
        if kind == "Face":
            surface = element.Surface
            out["type"] = surface.TypeId.split("::")[-1]
            out["center"] = _vec(element.CenterOfMass)
            out["area"] = element.Area
            box = element.BoundBox
            out["box"] = [box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax]
            if out["type"] == "GeomPlane":
                n = element.normalAt(*_middle_uv(element))
                out["normal"] = _vec(n)
                out["offset"] = n.dot(element.CenterOfMass)
            elif out["type"] == "GeomCylinder":
                out["axis"] = _vec(surface.Axis)
                out["origin"] = _vec(surface.Center)
                out["radius"] = surface.Radius
        elif kind == "Edge":
            out["type"] = element.Curve.TypeId.split("::")[-1]
            out["center"] = _vec(element.CenterOfMass)
            out["length"] = element.Length
        elif kind == "Vertex":
            out["center"] = _vec(element.Point)
    except Exception:
        pass
    return out


_LOCAL_SHAPES = {}


def _local_shape(obj):
    """The object's shape in its own coordinates (its placement and its component's left
    out), so a pick's remembered shape does not change when the body or its component moves.
    Remembered per shape (callers only read it): the copy of a 366-face part takes 27 ms, and
    every pick asked for it (120 fixed holes: a pre-check of 8 s)."""
    own = obj.Shape
    key = None
    try:
        box = own.BoundBox
        key = (
            obj.Document.Name,
            obj.Name,
            own.hashCode(),
            tuple(
                round(v, 6) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
            ),
            tuple(round(x, 9) for x in own.Placement.toMatrix().A),
        )
        hit = _LOCAL_SHAPES.get(key)
        if hit is not None and hit[0].isSame(own):
            return hit[1]
    except Exception:
        key = None
    shape = own.copy(False)  # (FreeCAD's own is read-only; this copy shares geometry)
    shape.Placement = App.Placement()
    if key is not None:
        if len(_LOCAL_SHAPES) >= 8:
            _LOCAL_SHAPES.pop(next(iter(_LOCAL_SHAPES)))
        # hashCode() is a memory address: keeping the original too stops a changed shape of the
        # same outer size from getting the address, and with it the old shape.
        _LOCAL_SHAPES[key] = (own, shape)
    return shape


def forget_shapes(design):
    """Forgets the shapes remembered of a design (its document's name) that is closed for good: a scratch one of the
    strength checks. Their copies would stay in memory for the whole session."""
    for kept in (_LOCAL_SHAPES, _MEASURED):
        for key in [k for k in kept if k[0] == design]:
            del kept[key]


def _signatures(refs):
    """[[object name, element name, signature]] of picks, in the order of the picks (FreeCAD
    may rename a pick it lost, "?Face1" for what was Face8, but keeps their order)."""
    out = []
    shapes = {}
    for obj, sub in _picks(refs):
        name = sub.split(".")[-1]
        sig = None
        if name:
            try:
                if obj.Name not in shapes:  # (once per object)
                    shapes[obj.Name] = _local_shape(obj)
                sig = _signature(shapes[obj.Name].getElement(name))
            except Exception:
                sig = None
            if sig is not None:
                note = _made_note(obj, name)
                if note:
                    sig["made"] = note
        out.append([obj.Name, name, sig])
    return out


def _made_note(obj, name):
    from . import refind

    try:
        return refind.made_note(obj, name)
    except Exception:
        return None


def _is_other(obj, name, sig):
    """True when a face that fits is known to be another one than the picked one."""
    from . import refind

    try:
        return refind.made_otherwise(obj, name, sig.get("made"))
    except Exception:
        return False


def _signature_of(sigs, index, obj, name, positional=True):
    """The remembered shape of the index-th pick (by its place in the list when the list
    still matches the picks, else by its name)."""
    if isinstance(sigs, list):
        if positional and index < len(sigs) and sigs[index][0] == obj.Name:
            return sigs[index][2]
        for owner, element, sig in sigs:
            if owner == obj.Name and element == name.lstrip("?"):
                return sig
        return None
    if isinstance(sigs, dict):  # (the first form, never released)
        return sigs.get("%s:%s" % (obj.Name, name.lstrip("?")))
    return None


def _same_direction(a, b, tol=1e-6):
    return abs(a[0] * b[0] + a[1] * b[1] + a[2] * b[2]) > 1.0 - tol


def _distance(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


def _boxes_touch(a, b, tol):
    return all(a[i] <= b[i + 3] + tol and b[i] <= a[i + 3] + tol for i in range(3))


def _fits(element, sig, tol):
    """Whether an element still is the picked one (FreeCAD kept the name): the same kind of
    surface turned the same way (a face that moved or grew is still the same face)."""
    now = _signature(element)
    if now.get("kind") != sig.get("kind") or now.get("type") != sig.get("type"):
        return False
    if "normal" in sig:
        n, m = now.get("normal"), sig["normal"]
        return bool(n) and sum(a * b for a, b in zip(n, m)) > 1.0 - 1e-6
    if "axis" in sig:
        return (
            _same_direction(now.get("axis", [0, 0, 0]), sig["axis"])
            and abs(now.get("radius", 0) - sig["radius"]) <= tol
        )
    return True


def _refind(shape, sig, tol, other=lambda name: False):
    """Names of the elements of `shape` that are the picked one by its shape: the same face
    where it was (all its pieces when an edit split it), else the face it moved to. `other(name)`:
    that face is known to be another one."""
    kind = sig.get("kind")
    if kind == "Vertex":
        best = None
        for i, v in enumerate(shape.Vertexes, 1):
            d = _distance(_vec(v.Point), sig["center"])
            if best is None or d < best[0]:
                best = (d, "Vertex%d" % i)
        return [best[1]] if best and best[0] <= max(10 * tol, 1e-3) else []
    if kind == "Edge":
        best = None
        for i, e in enumerate(shape.Edges, 1):
            try:
                if e.Curve.TypeId.split("::")[-1] != sig.get("type"):
                    continue
            except Exception:
                continue
            d = _distance(_vec(e.CenterOfMass), sig["center"]) + abs(e.Length - sig["length"])
            if best is None or d < best[0]:
                best = (d, "Edge%d" % i)
        return [best[1]] if best and best[0] <= max(0.05 * sig["length"], tol) else []
    same, moved = [], []
    for i, f in enumerate(shape.Faces, 1):
        try:
            now = _signature(f)
        except Exception:
            continue
        if now.get("type") != sig.get("type"):
            continue
        name = "Face%d" % i
        if "normal" in sig:
            if not now.get("normal") or sum(a * b for a, b in zip(now["normal"], sig["normal"])) < (
                1.0 - 1e-6
            ):
                continue
            if abs(now["offset"] - sig["offset"]) <= tol and _boxes_touch(
                now["box"], sig["box"], tol
            ):
                same.append(name)
            else:
                # moved along its normal: how far its middle is from the old middle across it
                n = sig["normal"]
                d = [now["center"][k] - sig["center"][k] for k in range(3)]
                along = sum(d[k] * n[k] for k in range(3))
                across = _distance(d, [along * n[k] for k in range(3)])
                moved.append((across + abs(now["area"] - sig["area"]) ** 0.5, name))
        elif "axis" in sig:
            if not _same_direction(now.get("axis", [0, 0, 0]), sig["axis"]):
                continue
            if abs(now.get("radius", 0) - sig["radius"]) > tol:
                continue
            o = [now["origin"][k] - sig["origin"][k] for k in range(3)]
            a = sig["axis"]
            along = sum(o[k] * a[k] for k in range(3))
            off_axis = _distance(o, [along * a[k] for k in range(3)])
            if off_axis <= tol and _boxes_touch(now["box"], sig["box"], tol):
                same.append(name)
            else:
                moved.append((off_axis + _distance(now["center"], sig["center"]), name))
        else:
            if abs(now["area"] - sig["area"]) <= 0.2 * sig["area"]:
                moved.append((_distance(now["center"], sig["center"]), name))
    if same:
        return same
    if moved:
        moved.sort()
        size = max(sig["box"][3] - sig["box"][0], sig["box"][4] - sig["box"][1])
        size = max(size, sig["box"][5] - sig["box"][2], 1.0)
        for far, name in moved:
            if far > 0.5 * size:
                break
            if not other(name):
                return [name]
    return []


def resolve_picks(item):
    """[(object, [element names], moved)] of an item's picks as the design is now: FreeCAD's
    own name when it still fits, else the elements found again by the pick's shape (moved =
    True), else [] (lost). A whole-body pick gives [""]."""
    data = item_data(item)
    sigs = data.get("sigs")
    picks = _picks(item.References)
    # (the remembered shapes follow the picks' order, unless the picks were changed without
    # update_item: then they are matched by name)
    positional = isinstance(sigs, list) and len(sigs) == len(picks)
    out = []
    sizes = {}
    for index, (obj, sub) in enumerate(picks):
        if not bodies.alive(obj):
            out.append((obj, [], False))
            continue
        if not sub:
            out.append((obj, [""] if bodies.has_solid(obj) else [], False))
            continue
        name = sub.split(".")[-1]
        sig = _signature_of(sigs, index, obj, name, positional)
        try:
            if obj.Name not in sizes:  # (once per object)
                local = _local_shape(obj)
                sizes[obj.Name] = (local, max(1e-6 * _shape_size(local), 1e-4))
            shape, tol = sizes[obj.Name]
        except Exception:
            out.append((obj, [], False))
            continue
        element = None
        if not name.startswith("?"):
            try:
                element = shape.getElement(name)
                if element is None or element.isNull():
                    element = None
            except Exception:
                element = None
        if element is not None and (
            sig is None or (_fits(element, sig, tol) and not _is_other(obj, name, sig))
        ):
            out.append((obj, [name], False))
            continue
        if sig is None:
            out.append((obj, [], False))
            continue
        found = _refind(shape, sig, tol, lambda one, o=obj, s=sig: _is_other(o, one, s))
        out.append((obj, found, bool(found)))
    return out


def refresh_signatures(study):
    """Remember every resolved pick's shape as it is now (so the next edit is followed from
    here); items whose picks are lost are left as they are."""
    for item in items(study, "all"):
        resolved = resolve_picks(item)
        if not resolved or any(not names for _obj, names, _moved in resolved):
            continue
        data = item_data(item)
        fresh = _signatures(_picks(item.References))
        if fresh != data.get("sigs"):
            data["sigs"] = fresh
            _save(item, ITEM_PROP, data)


def _shape_size(shape):
    box = shape.BoundBox
    return max(box.XLength, box.YLength, box.ZLength, 1.0)


def repair_picks(study):
    """Point every item whose picks FreeCAD lost (or that moved) at the faces found again by
    their shape, and remember their shape there. Returns the labels of the items changed.
    (The Job calls it before a solve; the workspace may call it after an edit.)"""
    changed = []
    for item in items(study, "all"):
        resolved = resolve_picks(item)
        if not any(moved for _obj, _names, moved in resolved):
            continue
        if any(not names for _obj, names, _moved in resolved):
            continue  # (lost: the pre-check says so, nothing is changed)
        refs, roles = [], []
        for word, (obj, names, _moved) in zip(extras.roles_of(item), resolved):
            refs += [(obj, n) for n in names]
            roles += [word] * len(names)
        data = item_data(item)
        if data.get("roles"):
            data["roles"] = extras.ordered_roles(refs, roles)
        item.References = _link_list(refs)
        data["sigs"] = _signatures(refs)
        _save(item, ITEM_PROP, data)
        changed.append(item.Label)
    if changed:
        log(
            "simulation: found again what %s %s on"
            % (", ".join(changed), "is" if len(changed) == 1 else "are")
        )
    return changed


# -- materials -------------------------------------------------------------------------------------
def _number(mat, prop, unit):
    try:
        if not mat.hasPhysicalProperty(prop):
            return None
        value = mat.getPhysicalValue(prop)
        if value is None:
            return None
        if unit is None:
            return float(value)
        return float(value.getValueAs(unit))
    except Exception:
        return None


def card(mat, heat=False):
    """(name, {youngs_mpa, poisson, density (kg/m3), yield_mpa, ultimate_mpa}) of a FreeCAD
    material, with simulation_core.FALLBACK filling what the card lacks. heat: with
    "conductivity" (W/(m K)) and "expansion" (um/(m K)), None where it has none; "over_time":
    with "specific_heat" (J/(kg K)) too; "strain": with "ultimate_strain" alone, how far it stretches
    before it breaks (0.4: by 40 %), for the studies that follow it past its yield point."""
    name = getattr(mat, "Name", "") or "Material"
    props = {
        "youngs_mpa": _number(mat, "YoungsModulus", "MPa"),
        "poisson": _number(mat, "PoissonRatio", None),
        "density": _number(mat, "Density", "kg/m^3"),
        "yield_mpa": _number(mat, "YieldStrength", "MPa"),
        "ultimate_mpa": _number(mat, "UltimateTensileStrength", "MPa"),
    }
    for key, value in core.FALLBACK.get(name, {}).items():
        current = props.get(key)
        if current is None or current != current:  # missing or NaN
            props[key] = value
            props.setdefault("filled", []).append(key)
    if heat == "strain":
        percent = _number(mat, "UltimateStrain", None)
        props["ultimate_strain"] = percent / 100.0 if percent and percent > 0 else None
    elif heat:
        from . import material

        props.update(material.thermal_values(mat))
        if heat == "over_time":
            props["specific_heat"] = material.specific_heat(mat)
    return name, props


def _material_object(body):
    from . import material

    try:
        key = material.key_of(body)
    except Exception:
        key = None
    if not key:
        key = material.default_key()
    row = material.entry(key) or material.entry(material.DEFAULT_KEY)
    try:
        uuid = body.ShapeMaterial.UUID
        if uuid and uuid != material.FREECAD_DEFAULT_UUID:
            # FreeCAD's library copy of the body's material: reading a value of the body's
            # own (body.ShapeMaterial.getPhysicalValue) marks the body as changed, so the
            # design asked to be recomputed and stayed "unsaved" right after a Save
            try:
                return material._manager().getMaterial(uuid)
            except Exception:
                return body.ShapeMaterial  # (a material only this file has: read below)
    except Exception:
        pass
    return material.material_of(row)


def material_label(name):
    """The name Fission 180 shows for a material: its library's own ("PLA", "Steel") for one of
    FreeCAD's cards ("PLA-Generic", "Steel-Generic"), any other name as it is."""
    from . import material

    printed = print_core.mark_of(name)
    plain = print_core.plain_name(name)
    try:
        for row in material.LIBRARY:
            if row[2] == plain:
                return row[1] + printed
    except Exception:
        pass
    return name


def model_material(body, heat=False):
    """The body's own physical material as a card (Fusion's "Same as Model")."""
    was = _touched(body)
    try:
        return card(_material_object(body), heat)
    finally:
        # (a material only this file has is read from the body's own property, which marks
        # the body as changed: taken away again when the body had no such mark)
        if not was and _touched(body):
            try:
                body.purgeTouched()
            except Exception:
                pass


def _touched(obj):
    try:
        return "Touched" in (obj.State or [])
    except Exception:
        return False


def study_material(study, body):
    """(name, props, "model" | "study") of the material the study uses for `body`."""
    from . import material

    data = study_data(study)
    heat = rules.has_heat(data["type"])  # (its thermal values too)
    if time_core.over_time(data["type"], data["settings"]):
        heat = "over_time"
    if nl_core.stepped(data["type"]):
        heat = "strain"
    key = data["materials"].get(body.Name)
    if key:
        row = material.entry(key)
        if row is not None:
            name, props = card(material.material_of(row), heat)
            return (*printing.effective(study, body, name, props, data), "study")
    name, props = model_material(body, heat)
    return (*printing.effective(study, body, name, props, data), "model")


def set_study_material(study, body, key):
    """Use material `key` (material.LIBRARY / a user material) for `body` in this study only;
    None goes back to the body's own material (Fusion: Same as Model)."""
    from . import material

    data = study_data(study)
    if key is None:
        data["materials"].pop(body.Name, None)
    else:
        if material.entry(key) is None:
            raise SimulationError("Unknown material %r." % (key,))  # no-tr
        data["materials"][body.Name] = key
    _save(study, STUDY_PROP, data)


def body_basis(study, body, data=None):
    """What the safety factor of `body` divides in this study, "yield" or "ultimate": its own
    choice (Fusion has one per row of Study Materials), else the study's."""
    data = data if data is not None else study_data(study)
    own = (data.get("safety") or {}).get(body.Name)
    return own if own in core.SAFETY_BASES else data["settings"]["safety_basis"]


def set_body_basis(study, body, basis):
    """What the safety factor of `body` divides, "yield" or "ultimate", in this study."""
    if basis not in core.SAFETY_BASES:
        raise SimulationError("Unknown safety factor basis %r." % (basis,))  # no-tr
    data = study_data(study)
    own = dict(data.get("safety") or {})
    own[body.Name] = basis
    # (only what differs from the study's own is written: a study where nothing differs keeps
    # the fingerprint it had before this choice existed)
    own = {k: v for k, v in own.items() if v != data["settings"]["safety_basis"]}
    data.pop("safety", None)
    if own:
        data["safety"] = own
    _save(study, STUDY_PROP, data)


def study_basis(study):
    """The basis all the study's bodies have, core.PER_BODY when they differ."""
    data = study_data(study)
    return _shared_basis(
        [body_basis(study, b, data) for b in study_bodies(study)],
        data["settings"]["safety_basis"],
    )


def _shared_basis(bases, default):
    """The basis all of `bases` have, core.PER_BODY when they differ."""
    found = set(bases) or {default}
    return found.pop() if len(found) == 1 else core.PER_BODY


# -- contacts --------------------------------------------------------------------------------------
# Contacts and overlaps of the study's bodies, worked out once per geometry: the pre-check
# runs after every SETUP command, and for 20 stacked plates with holes they took 4 s and 2 s.
_GEOMETRY_CACHE = {}


def _geometry_key(found, tol):
    """What the contacts depend on: every body's shape (FreeCAD makes a new one at every
    change), its size and place, and its component's place; None when it cannot be told."""
    rows = []
    try:
        for b in found:
            shape = b.Shape
            parent = b.getParentGeoFeatureGroup()
            place = parent.getGlobalPlacement() if parent is not None else App.Placement()
            box = shape.BoundBox
            rows.append(
                (
                    b.Name,
                    # (not its hashCode: a new shape at a freed one's memory repeats it, and a hole that
                    # moved keeps all the numbers below)
                    shape_id.number((b.Document.Name, b.Name), shape),
                    # (counted, not listed: the lists made every face, edge and vertex a Python object, 35 ms
                    # on a 366-face plate, sweep S12-07)
                    (
                        shape.countElement("Face"),
                        shape.countElement("Edge"),
                        shape.countElement("Vertex"),
                    ),
                    tuple(
                        round(v, 6)
                        for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
                    ),
                    tuple(round(x, 9) for x in shape.Placement.toMatrix().A),
                    tuple(round(x, 9) for x in place.toMatrix().A),
                )
            )
    except Exception:
        return None
    return (tuple(rows), round(float(tol), 9))


def _touch_kind(cut, a, b):
    """How two touching bodies touch: None on a face, "edge" along a line only, "corner" at a
    point only. From the section of their shapes (its edges close around a shared area), and
    when that does not tell (two coincident round faces, a pin in its hole, give only lines),
    from their faces: a pair of faces with an area in common. a, b: body_gap.Measured."""
    import Part

    kind = "corner" if not cut.Edges else "edge"
    if cut.Edges:
        try:
            for group in Part.sortEdges(cut.Edges):
                if Part.Wire(group).isClosed():
                    return None
        except Exception:
            return None  # (when in doubt: a face, as before)
    try:
        for fa, fb in body_gap.face_pairs(a, b, 1e-6):
            common = fa.common(fb)
            if common.Area > 1e-6 * min(fa.Area, fb.Area):
                return None
    except Exception:
        return None
    return kind


_PAIRS = {}  # (two bodies' shapes and places, the tolerance) -> what _touch found: a part that moves
# has only its own pairs measured again, and Cancel keeps what was done


def _remember(pair, value):
    if len(_PAIRS) >= 20000:
        _PAIRS.clear()
    _PAIRS[pair] = value


def _drop_old_pairs(used):
    """Pairs of shapes that are gone (their keys keep them in memory) go when there are many."""
    if len(_PAIRS) > 200 + 4 * len(used):
        for pair in [p for p in _PAIRS if p not in used]:
            del _PAIRS[pair]


def _touch(one, other, tol):
    """(whether two bodies touch, "edge" / "corner" when only so, the volume mm3 they share or None).
    one, other: body_gap.Measured."""
    kind, meets = None, False
    try:
        cut = body_gap.section(one, other)
        if cut is not None and (cut.Edges or cut.Vertexes):
            meets = True
            kind = _touch_kind(cut, one, other)
    except Exception:
        pass
    try:
        if not meets:
            near = body_gap.gap(one, other, tol + 1e-9, apart=True)
            if near is None:
                return False, None, None
            if near[0] > 1e-9:
                return True, None, None
        volume = body_gap.shared_volume(one, other)
        if volume:
            return True, kind, volume
    except Exception:
        return meets, kind, None
    return True, kind, None


_MEASURED = {}  # (a body's shape and place) -> its body_gap.Measured


def _measured(study, found, key):
    """body_gap.Measured of the study's bodies as it has them; key: their _geometry_key. One that did not
    change is not read again."""
    if key is None:
        return [body_gap.Measured(simplify.shape_of(study, b)) for b in found]
    more, out = simplify.key(study), []
    if len(_MEASURED) > 500:
        _MEASURED.clear()
    for body, row in zip(found, key[0]):
        at = (study.Document.Name, row, more)
        made = _MEASURED.get(at)  # (a design may be closed meanwhile, which empties it: let_go)
        if made is None:
            made = _MEASURED[at] = body_gap.Measured(simplify.shape_of(study, body))
        out.append(made)
    return out


def _contact_data(study):
    """([(body, body, "bonded")] touching or closer than the contact tolerance, [(body, body,
    volume mm3)] overlapping, [(body, body, "edge" / "corner")] touching only along an edge or
    at a corner) of the study's bodies, remembered for the same geometry (at most 16 answers
    kept). Two bodies whose boundaries cross (OpenCASCADE's section) touch; the others are measured;
    only touching ones can overlap. Only near faces are looked at (body_gap.py)."""
    found = study_bodies(study)
    tol = float(settings(study)["contact_tolerance"])
    key = _geometry_key(found, tol)
    full = None if key is None else ("contacts", study.Document.Name, key, simplify.key(study))
    by_name = {b.Name: b for b in found}
    hit = _GEOMETRY_CACHE.get(full) if full is not None else None
    if hit is not None:
        return tuple([(by_name[a], by_name[b], v) for a, b, v in rows] for rows in hit)
    shapes = _measured(study, found, key)
    touching, overlapping, slight, used = [], [], [], set()
    for i, j in body_gap.looked_at(body_gap.near_boxes(shapes, tol)):
        a, b = found[i], found[j]
        pair = None if full is None else ("touch", key[0][i], key[0][j], key[1], full[3])
        if pair is None or pair not in _PAIRS:
            _remember(pair, _touch(shapes[i], shapes[j], tol))
        used.add(pair)
        touches, kind, volume = _PAIRS[pair]
        if touches:
            touching.append((a, b, "bonded"))
        if kind is not None:
            slight.append((a, b, kind))
        if volume is not None:
            overlapping.append((a, b, volume))
    _PAIRS.pop(None, None)
    _drop_old_pairs(used)
    if full is not None:
        if len(_GEOMETRY_CACHE) >= 16:
            _GEOMETRY_CACHE.pop(next(iter(_GEOMETRY_CACHE)))
        _GEOMETRY_CACHE[full] = tuple(
            [(x.Name, y.Name, v) for x, y, v in rows] for rows in (touching, overlapping, slight)
        )
    return touching, overlapping, slight


def contacts(study):
    """Fusion's automatic contacts: [(body, body, type)] of the study's bodies that touch or
    are closer than the contact tolerance, with the type each pair gets when the study solves
    (the study's automatic type, "bonded" by default, or the pair's own: contact_options),
    then the pairs glued across a gap (Offset Bonded: farther apart than the tolerance, within
    the search distance)."""
    if motion_core.moving(study_data(study)["type"]):
        from . import simulation_motion

        return [(a, b, opts["type"]) for a, b, opts in simulation_motion.pairs(study)]
    out = [(a, b, contact_options(study, a, b)["type"]) for a, b, _k in _contact_data(study)[0]]
    return out + _glued_across(study)


def _glued_across(study):
    """[(body, body, "offset_bonded")] of the pairs with a gap that Offset Bonded glues."""
    return [
        (a, b, "offset_bonded")
        for a, b, _gap in near_pairs(study)
        if contact_options(study, a, b)["type"] in core.GAP_CONTACT_TYPES
    ]


def near_pairs(study):
    """[(body, body, gap mm)] of the study's bodies farther apart than the contact tolerance
    but within Offset Bonded's search distance (settings "offset_search"): they do not touch,
    and can be glued across their gap. Remembered for the same geometry."""
    found = study_bodies(study)
    opts = settings(study)
    tol, search = float(opts["contact_tolerance"]), float(opts["offset_search"])
    if search <= tol or len(found) < 2:
        return []
    key = _geometry_key(found, tol)
    more = (round(search, 9), simplify.key(study))
    full = None if key is None else ("near", study.Document.Name, key) + more
    by_name = {b.Name: b for b in found}
    hit = _GEOMETRY_CACHE.get(full) if full is not None else None
    if hit is not None:
        return [(by_name[a], by_name[b], gap) for a, b, gap in hit]
    shapes = _measured(study, found, key)
    touching = {(a.Name, b.Name) for a, b, _kind in _contact_data(study)[0]}
    out, used = [], set()
    for i, j in body_gap.looked_at(body_gap.near_boxes(shapes, search)):
        a, b = found[i], found[j]
        if (a.Name, b.Name) in touching:
            continue
        pair = None if full is None else ("near", key[0][i], key[0][j], more)
        if pair is None or pair not in _PAIRS:
            try:
                _remember(pair, body_gap.gap(shapes[i], shapes[j], search + 1e-9))
            except Exception:
                continue
        used.add(pair)
        near = _PAIRS[pair]
        if near is not None and near[0] > tol + 1e-9:
            out.append((a, b, near[0]))
    _PAIRS.pop(None, None)
    _drop_old_pairs(used)
    if full is not None:
        if len(_GEOMETRY_CACHE) >= 16:
            _GEOMETRY_CACHE.pop(next(iter(_GEOMETRY_CACHE)))
        _GEOMETRY_CACHE[full] = [(a.Name, b.Name, gap) for a, b, gap in out]
    return out


def contact_options(study, a, b):
    """{"type", "friction"} of the contact between bodies `a` and `b` in this study: the type
    set for the pair in the Contact Manager, else the study's automatic contact type."""
    data = study_data(study)
    saved = data.get("contacts", {}).get(core.contact_key(a.Name, b.Name))
    return core.contact_options(saved, data["settings"]["contacts"])


def set_contact(study, a, b, kind, friction=None, penetration=None):
    """Give the pair of bodies `a`, `b` contact type `kind` (simulation_core.CONTACT_TYPES) in
    this study (Fusion's Contact Manager); None goes back to the study's automatic type.
    `friction`: Separation's friction coefficient (0 = none)."""
    data = study_data(study)
    pairs = data.setdefault("contacts", {})
    key = core.contact_key(a.Name, b.Name)
    if kind is None:
        pairs.pop(key, None)
    else:
        if not core.contact_type_available(kind):
            raise SimulationError(
                tfmt("{type}: {problem}", type=core.contact_title(kind), problem=core.CONTACT_NOT_AVAILABLE)
            )
        raw = {"type": kind}
        if friction is not None:
            raw["friction"] = friction
        if penetration is not None:
            raw["penetration"] = penetration
        pairs[key] = core.contact_options(raw)
    _save(study, STUDY_PROP, data)
    return contact_options(study, a, b)


def overlaps(study):
    """[(body, body, volume mm3)] of the study's bodies that overlap."""
    return _contact_data(study)[1]


def slight_contacts(study):
    """[(body, body, "edge" / "corner")] of the study's bodies that touch only along an edge or
    at a corner: glued only there, like a hinge (Fusion's contacts are between faces)."""
    return _contact_data(study)[2]


def loose_bodies(study, touching=None, case="active"):
    """The study's bodies that no constraint holds and that touch (through other bodies) no
    held body: they would fly away."""
    found = study_bodies(study)
    if touching is None:
        touching = contacts(study)
    held = set()
    for item in extras.holding(study, case):
        if item.Suppressed:
            continue
        for obj, _sub in _picks(item.References):
            body = obj if obj in found else bodies.body_of(obj)
            if body is not None:
                held.add(body.Name)
    links = {}
    for a, b, kind in touching:
        if kind == "no_contact":  # (nothing passes between them)
            continue
        links.setdefault(a.Name, set()).add(b.Name)
        links.setdefault(b.Name, set()).add(a.Name)
    whole, partial = extras.links(study, case)
    for a, b in whole + [row[:2] for row in partial]:  # (a bolt, a rigid connector)
        links.setdefault(a.Name, set()).add(b.Name)
        links.setdefault(b.Name, set()).add(a.Name)
    reached = set(held)
    todo = list(held)
    while todo:
        name = todo.pop()
        for other in links.get(name, ()):
            if other not in reached:
                reached.add(other)
                todo.append(other)
    return [b for b in found if b.Name not in reached]


def _twice(study, case="active"):
    """[(item, item)] of constraints that hold the same face (research 9.6, yellow)."""
    seen = {}
    out = []
    for item in extras.holding(study, case):
        if item.Suppressed:
            continue
        for obj, sub in _picks(item.References):
            if not sub.split(".")[-1].startswith("Face"):
                continue
            key = (obj.Name, sub.split(".")[-1])
            first = seen.get(key)
            if first is None:
                seen[key] = item
            elif first is not item and (first.Label, item.Label) not in out:
                out.append((first.Label, item.Label))
    return out


def _held_loads(study, case="active"):
    """[label] of the loads that act only on faces a Fixed constraint holds in X, Y and Z."""

    def picked(item):
        return [(obj.Name, sub.split(".")[-1]) for obj, sub in _picks(item.References)]

    held = set()
    for item in items(study, "constraint", case):
        d = item_data(item)
        if item.Suppressed or d["kind"] != "fixed":
            continue
        opts = core.options("constraint", "fixed", d["options"])
        if opts["x"] and opts["y"] and opts["z"]:
            held.update(p for p in picked(item) if p[1].startswith("Face"))
    out = []
    for item in items(study, "load", case):
        on = picked(item)
        if is_thermal(item):
            continue
        if on and not item.Suppressed and all(p in held for p in on):
            out.append(item.Label)
    return out


def _loose_pieces(study, found, case="active"):
    """[(body label, pieces, pieces held by nothing)] of the bodies made of several solids that
    a constraint holds in part only (a study of one body: with several, a piece may rest on
    another body, which the solve finds out)."""
    if len(found) != 1:
        return []
    body = found[0]
    solids = body.Shape.Solids
    if len(solids) < 2:
        return []
    held = []
    for item in extras.holding(study, case):
        if not item.Suppressed:
            for obj, sub in _picks(item.References):
                if obj == body or bodies.body_of(obj) == body:
                    held.append(obj.Shape.getElement(sub.split(".")[-1]))
    loose = 0
    for i, solid in enumerate(solids):
        near = [e for e in held if e.distToShape(solid)[0] <= 1e-6]
        touches = any(
            solid.distToShape(other)[0] <= 1e-6 for k, other in enumerate(solids) if k != i
        )
        loose += not near and not touches
    return [(body.Label, len(solids), loose)] if held and loose else []


def _half_held_pieces(study, found, case="active"):
    """[(body label, pieces, [free movement in words])] of the bodies made of several solids of
    which a constraint holds one, but not completely (as _loose_pieces: a study of one body). Only
    the solve noticed, and then said it of the whole body."""
    import Part

    if len(found) != 1 or len(found[0].Shape.Solids) < 2:
        return []
    body = found[0]
    groups = []  # (solids that touch hold each other)
    for solid in bodies.global_shape(body).Solids:
        near = [g for g in groups if any(solid.distToShape(s)[0] <= 1e-6 for s in g)]
        groups = [g for g in groups if g not in near] + [[solid] + [s for g in near for s in g]]
    if len(groups) < 2:
        return []
    rows = []
    for item in extras.holding(study, case):
        if not item.Suppressed:
            rows += [(p, d) for b, p, d in _held_rows(item) if b.Name == body.Name]
    if any(p is None for p, _d in rows):
        return []  # (a Remote constraint holds its faces as one patch)
    out = []
    for group in groups:
        spots = [(p, d, Part.Vertex(*p)) for p, d in rows]
        mine = [(p, d) for p, d, v in spots if any(v.distToShape(s)[0] <= 1e-4 for s in group)]
        box = App.BoundBox()
        for solid in group:
            box.add(solid.BoundBox)
        size = max(box.DiagonalLength, 1.0)
        modes = core.free_modes(mine, tuple(box.Center), size) if mine else []
        if modes:
            out.append((body.Label, len(groups), core.describe_free_modes(modes, size)))
    return out


def _expected_nodes(study, found):
    """About how many nodes the study's mesh gets (0 when it is far from being too many: the
    boxes of the bodies tell that without their volumes)."""
    try:
        opts = settings(study)["mesh"]
        shapes = {body.Name: simplify.shape_of(study, body) for body in found}
        if not shapes:
            return 0.0
        size_of = lambda box: core.element_size(  # noqa: E731
            (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax),
            opts["size_pct"],
            opts["size_mm"],
        )
        whole = shape_box.exact_of(shapes.values())
        sizes = {
            name: size_of(shape_box.exact(shape) if opts["scale_per_part"] else whole)
            for name, shape in shapes.items()
        }
        layers = []  # (a finer layer on picked faces, one element deep: at least that many)
        for item in items(study, "mesh"):
            if item.Suppressed:
                continue
            size = float(core.options("mesh", "local", item_data(item)["options"])["size"])
            for obj, sub in _picks(item.References):
                body = obj if bodies.is_body(obj) else bodies.body_of(obj)
                if body is None or body.Name not in shapes:
                    continue
                if not sub:
                    sizes[body.Name] = min(sizes[body.Name], size)
                elif sub.split(".")[-1].startswith("Face"):
                    layers.append((obj.Shape.getElement(sub.split(".")[-1]).Area * size, size))
        order = opts["order"]
        box_parts = [
            (box.XLength * box.YLength * box.ZLength, sizes[n])
            for n, box in ((name, shape_box.exact(shape)) for name, shape in shapes.items())
        ]
        if core.mesh_nodes(box_parts + layers, order) <= core.MANY_NODES:
            return 0.0
        return core.mesh_nodes([(geometry_facts.as_given(s, "Volume"), sizes[n]) for n, s in shapes.items()] + layers, order)
    except Exception as exc:
        warn("simulation pre-check (mesh size): %s" % exc)
        return 0.0


_WALLS = {}  # {(solid's own number, held faces and edges): [(wall, span, held around)]}


def _walls(shape, held, who=None):
    """[(wall thickness 2 V / A, span 4 A / P, whether it is held or joined to other walls round
    most of its edge)] of the wide faces of a body (mm). held: its faces and edges that constraints
    hold. who: the body, as in shape_id.number."""
    import Part

    volume, area = (geometry_facts.as_given(shape, name) for name in ("Volume", "Area"))
    if area <= 0 or volume <= 0:
        return []
    key = (shape_id.number(("walls", who), shape), tuple(sorted(e.hashCode() for e in held)))
    if key in _WALLS:
        return _WALLS[key]
    wall = 2.0 * volume / area
    out, owners = [], {}
    for face in shape.Faces:
        for edge in face.Edges:
            owners.setdefault(edge.hashCode(), []).append(face)
    kept = {e.hashCode() for e in held}
    kept |= {e.hashCode() for f in held if f.ShapeType == "Face" for e in f.Edges}
    for face in shape.Faces:
        if face.Area < 0.05 * area or face.Area < (core.STIFF_WIDE * wall) ** 2 / 4.0:
            continue
        rim = [e for e in face.OuterWire.Edges if not e.isSeam(face)]
        around = sum(e.Length for e in rim)
        if around <= 0:
            continue
        if not _flat(face):
            # (a tube or a dome is held by its own roundness)
            span = math.sqrt(face.Area)
            if isinstance(face.Surface, Part.Cylinder):
                span = min(span, math.pi * face.Surface.Radius)
            out.append((wall, span, True))
            continue
        joined = 0.0
        for edge in rim:
            other = [f for f in owners.get(edge.hashCode(), ()) if not f.isSame(face)]
            # (a neighbour that is only the wall's own thickness wide is its free side)
            wide = any(2.0 * f.Area / max(f.Length, 1e-9) > 1.6 * wall for f in other)
            if wide or edge.hashCode() in kept:
                joined += edge.Length
        out.append((wall, 4.0 * face.Area / around, joined >= 0.6 * around))
    if len(_WALLS) > 200:
        _WALLS.clear()
    _WALLS[key] = out
    return out


def _coarse_walls(study, found, kind, case):
    """The pre-check's sentences for bodies whose elements are too long for their walls."""
    if kind in ("thermal", rules.MOLDING) or not found:
        return []  # (heat and melt go through a wall right whatever its elements)
    opts = settings(study)["mesh"]
    shapes = {body.Name: simplify.shape_of(study, body) for body in found}
    whole = shape_box.exact_of(shapes.values())
    rows, local = [], {}
    for item in items(study, "mesh"):
        if not item.Suppressed:
            size = float(core.options("mesh", "local", item_data(item)["options"])["size"])
            for obj, sub in _picks(item.References):
                body = obj if bodies.is_body(obj) else bodies.body_of(obj)
                if body is not None and (not sub or "Face" in sub):
                    local[body.Name] = min(size, local.get(body.Name, size))
    for name, shape in shapes.items():
        box = shape_box.exact(shape) if opts["scale_per_part"] else whole
        size = core.element_size(
            (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax),
            opts["size_pct"],
            opts["size_mm"],
        )
        volume, area = (geometry_facts.as_given(shape, what) for what in ("Volume", "Area"))
        rows.append((name, min(size, local.get(name, size)), 2 * volume / area, volume))
    follows = bool(opts.get("thin_walls", True))
    finer = core.thin_wall_sizes(rows, opts["order"]) if follows else {}
    out = []
    from . import simulation_results

    unit = simulation_results.design_length_unit(study.Document)
    for (name, size, wall, _volume), body in zip(rows, found):
        size = finer.get(name, size)
        if size <= core.STIFF_RATIO * wall or printing.options(study, body):
            continue  # (a 3D print's elements follow its printed walls)
        shape, held = shapes[name], []
        for item in items(study, "constraint", case):
            if item.Suppressed or extras.is_connector(item):
                continue
            for obj, sub in _picks(item.References):
                owner = obj if bodies.is_body(obj) else bodies.body_of(obj)
                if owner is not None and owner.Name == name and sub:
                    try:
                        held.append(shape.getElement(sub.split(".")[-1]))
                    except Exception:
                        pass
        held = [e for e in held if e.ShapeType in ("Face", "Edge")]
        walls = _walls(shape, held, (study.Document.Name, name))
        if not rules.has_modes(kind):
            walls = [w for w in walls if w[2]]
        worst = max(walls, key=lambda w: core.too_stiff(size, *w), default=None)
        if worst is None or core.too_stiff(size, *worst) < core.STIFF_SAID:
            continue
        good = min(core.size_for_walls(*w) for w in walls if core.too_stiff(size, *w))
        out.append(
            core.coarse_walls(
                kind, body.Label, wall, size, good, follows,
                lambda mm: "%s %s" % (core.fmt(mm / _LENGTHS.get(unit, 1.0), 2), unit),
            )
        )
    return out


_LENGTHS = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "ft": 304.8}


# -- held enough? -------------------------------------------------------------------------------
def _sample_points(element):
    """Points spread over a picked face, edge or corner (design coordinates)."""
    kind = element.ShapeType
    if kind == "Vertex":
        return [element.Point]
    if kind == "Edge":
        a, b = element.FirstParameter, element.LastParameter
        return [element.valueAt(a + (b - a) * f) for f in (0.0, 0.25, 0.5, 0.75, 1.0)]
    pts = [v.Point for v in element.Vertexes]
    # points along the face's edges: the grid below can miss a narrow face entirely (a tube's
    # end ring had only its two seam corners, both on one line, and "could still turn")
    for edge in element.Edges:
        try:
            a, b = edge.FirstParameter, edge.LastParameter
            pts += [edge.valueAt(a + (b - a) * f) for f in (0.125, 0.375, 0.625, 0.875)]
        except Exception:
            continue
    try:
        u0, u1, v0, v1 = element.ParameterRange
        for i in range(5):
            for j in range(5):
                u = u0 + (u1 - u0) * (0.1 + 0.2 * i)
                v = v0 + (v1 - v0) * (0.1 + 0.2 * j)
                if element.isPartOfDomain(u, v):
                    pts.append(element.valueAt(u, v))
    except Exception:
        pts.append(element.CenterOfMass)
    return pts


def _held_rows(item):
    """[(body, point, direction)]: where an item's constraint stops the model moving and
    along which directions (sampled over its picks)."""
    data = item_data(item)
    kind = data["kind"]
    opts = core.options("constraint", kind, data["options"])
    axes = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    if motion_core.moving(study_data(study_of(item))["type"]):
        from . import simulation_motion

        whole = simulation_motion.held_whole(item, kind, opts, axes)
        if whole is not None:
            return whole
    if kind == "remote":  # (its point, not its faces, is what does not move)
        at = tuple(float(c) for c in opts["point"])
        # (faces of two bodies are held as one patch, which keeps neither of them alone: only
        # the first counts as held, and the other has to be joined to it)
        found = [
            obj if bodies.is_body(obj) else (bodies.body_of(obj) or obj)
            for obj, names, _moved in resolve_picks(item)
            if names
        ]
        return [
            (body, at if k < 3 else None, axes[k % 3])
            for body in found[:1]
            for k, key in enumerate(core.REMOTE_HOLDS)
            if opts.get(key)
        ]
    out = []
    shapes = {}  # (one copy per moved body, not one per pick: S12-06)
    for obj, names, _moved in resolve_picks(item):
        body = obj if bodies.is_body(obj) else (bodies.body_of(obj) or obj)
        try:
            shape = _global_once(obj, shapes)
        except Exception:
            continue
        for name in names:
            if not name:
                continue
            try:
                element = shape.getElement(name)
            except Exception:
                continue
            frame = None
            if kind == "pin" and element.ShapeType == "Face":
                try:
                    frame = _cylinder_frame(element)
                except Exception:
                    frame = None
            for p in _sample_points(element):
                point = (p.x, p.y, p.z)
                if kind == "fixed":
                    dirs = [axes[i] for i, a in enumerate("xyz") if opts.get(a)]
                elif kind in ("displacement", "prescribed_translation"):
                    dirs = [axes[i] for i, a in enumerate("xyz") if opts.get(a) is not None]
                elif kind == "pin" and frame is not None:
                    centre, axis, _sign = frame
                    radial = _radial(point, centre, axis)
                    dirs = []
                    if radial is not None:
                        if opts.get("radial"):
                            dirs.append(tuple(radial))
                        if opts.get("tangential"):
                            dirs.append(tuple(core._cross(axis, radial)))
                    if opts.get("axial"):
                        dirs.append(tuple(axis))
                elif kind == "frictionless" and element.ShapeType == "Face":
                    dirs = [_face_normal_at(element, point)]
                else:
                    dirs = []
                out += [(body, point, d) for d in dirs]
    return out


def _pieces(study, touching=None, joined=()):
    """The study's bodies grouped by what touches what (glued pieces move together); joined:
    [(body, body)] a connector joins completely."""
    found = study_bodies(study)
    if touching is None:
        touching = contacts(study) if len(found) > 1 else []
    parent = {b.Name: b.Name for b in found}

    def root(name):
        while parent[name] != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    for a, b, kind in touching:
        if not _holds_fully(study, a, b, kind):
            # (No Contact passes nothing; Sliding and Separation without friction only push
            # across the contact: _piece_motions takes those as partial holds)
            continue
        if a.Name in parent and b.Name in parent:
            parent[root(b.Name)] = root(a.Name)
    for a, b in joined:
        if a.Name in parent and b.Name in parent:
            parent[root(b.Name)] = root(a.Name)
    groups = {}
    for b in found:
        groups.setdefault(root(b.Name), []).append(b)
    return list(groups.values())


def _piece_box(piece):
    box = None
    for b in piece:
        bb = bodies.global_shape(b, copy=False).BoundBox
        if box is None:
            box = bb
        else:
            box.add(bb)
    return (box.Center.x, box.Center.y, box.Center.z), max(box.DiagonalLength, 1.0)


def _holds_fully(study, a, b, kind):
    """Whether a contact holds the two bodies together every way (they move as one piece):
    Bonded, Rough, Separation with friction; not Sliding, Separation without friction (they
    only push across the contact) or No Contact."""
    if kind in ("bonded", "rough", "offset_bonded"):
        return True
    if kind == "separation":
        try:
            return contact_options(study, a, b)["friction"] > 0
        except Exception:
            return False
    return False


def _contact_rows(a, b):
    """[(point, normal)] over the faces where bodies `a` and `b` touch: across them a Sliding
    or frictionless contact holds (DOF View, the held-enough check)."""
    sa = bodies.global_shape(a, copy=False)
    sb = bodies.global_shape(b, copy=False)
    rows = []
    others = [(fb, fb.BoundBox) for fb in sb.Faces]
    for fa in sa.Faces:
        box = fa.BoundBox
        box.enlarge(1e-3)
        for fb, fb_box in others:
            if not box.intersect(fb_box):
                continue
            try:
                common = fa.common(fb)
            except Exception:
                continue
            for face in common.Faces:
                if face.Area <= 1e-6 * min(fa.Area, fb.Area):
                    continue
                for p in _sample_points(face):
                    try:
                        n = _face_normal_at(fa, (p.x, p.y, p.z))
                    except Exception:
                        continue
                    rows.append(((p.x, p.y, p.z), tuple(n)))
    return rows


def _piece_motions(study, touching=None, case="active"):
    """[(bodies, centre, size, held, modes)] of every piece of the study (glued bodies move as
    one): `held` is True when a constraint is on the piece, `modes` the movements its
    constraints leave free (every one for a piece nothing holds)."""
    rows = []
    for item in extras.holding(study, case):
        if not item.Suppressed:
            rows += _held_rows(item)
    if touching is None:
        touching = contacts(study) if len(study_bodies(study)) > 1 else []
    whole, hinged = extras.links(study, case)
    pieces = _pieces(study, touching, whole)
    rows_of = []
    for piece in pieces:
        names = set(b.Name for b in piece)
        rows_of.append([(p, d) for body, p, d in rows if body.Name in names])
    # contacts that only push across (Sliding, Separation without friction): a piece held
    # completely holds its neighbour across them, along the contact's normal only
    partial = [
        (a, b, None)
        for a, b, kind in touching
        if not _holds_fully(study, a, b, kind) and kind != "no_contact"
    ]
    partial += hinged  # (a connector on a corner or an edge: joined there only)
    if partial:
        where = {b.Name: k for k, piece in enumerate(pieces) for b in piece}
        done = set()
        for _round in range(len(pieces)):
            changed = False
            for number, (a, b, joint) in enumerate(partial):
                ka, kb = where.get(a.Name), where.get(b.Name)
                if ka is None or kb is None or ka == kb:
                    continue
                for held_k, other_k, pair in ((ka, kb, (a, b)), (kb, ka, (b, a))):
                    key = (pair[0].Name, pair[1].Name, number)
                    if key in done or not rows_of[held_k]:
                        continue
                    piece = pieces[held_k]
                    centre, size = _piece_box(piece)
                    if core.free_modes(rows_of[held_k], centre, size):
                        continue  # (not held completely itself)
                    try:
                        rows_of[other_k] = rows_of[other_k] + (
                            _contact_rows(*pair) if joint is None else list(joint)
                        )
                    except Exception as exc:
                        warn(
                            "simulation: the contact between %s and %s: %s"
                            % (a.Label, b.Label, exc)
                        )
                    done.add(key)
                    changed = True
            if not changed:
                break
    out = []
    for piece, mine in zip(pieces, rows_of):
        box = None
        for b in piece:
            bb = bodies.global_shape(b, copy=False).BoundBox
            if box is None:
                box = bb
            else:
                box.add(bb)
        if box is None:
            continue
        centre = (box.Center.x, box.Center.y, box.Center.z)
        size = max(box.DiagonalLength, 1.0)
        out.append((piece, centre, size, bool(mine), core.free_modes(mine, centre, size)))
    return out


def free_motions(study, touching=None, case="active"):
    """[(bodies, centre (x, y, z), [(kind "slide" / "turn", direction, point on the axis or
    None)])] of the study's pieces (bodies glued together move as one) that can still move:
    every way for a piece nothing holds, the ways its constraints leave free for a piece held
    in part (Fusion's DOF View draws these). [] when the study is held completely."""
    return [
        (piece, centre, modes)
        for piece, centre, _size, _held, modes in _piece_motions(study, touching, case)
        if modes
    ]


def not_held(study, touching=None, case="active"):
    """[(bodies, [free movement in words])] of the pieces of the study that its constraints
    hold (at least one constraint on them) but not completely: they could still slide or turn
    as a whole, and the solve would fail or give nonsense (Fusion's rigid body motion)."""
    return [
        (piece, core.describe_free_modes(modes, size))
        for piece, _centre, size, held, modes in _piece_motions(study, touching, case)
        if held and modes  # (held by nothing: loose_bodies / Remove rigid body modes)
    ]


# -- pre-check -------------------------------------------------------------------------------------
def mesh_kind(obj):
    from . import mesh

    return mesh.kind(obj)


def _mesh_bodies(doc):
    """The design's mesh bodies (imported STL / OBJ), which a study cannot use."""
    try:
        from . import mesh

        return mesh.mesh_bodies(doc)
    except Exception:
        return []


def precheck(study, case="active"):
    """[(level, sentence)] of simulation_core.precheck for this study as it is now: of load
    case `case` (the active one by default; a load case's id; "every": each case's, named when
    the study has several, what they share once)."""
    if case == "every":
        return _precheck_every(study)
    if case == "active":
        case = active_case(study)
    own = own_solver.ask(study, "precheck", case)
    if own is not None:
        return own
    data = study_data(study)
    found = study_bodies(study)
    opts = dict(data["settings"])
    opts["gravity"] = case_gravity(study, case)
    summary = {
        "bodies": [b.Label for b in found],
        "materials": {},
        "constraints": [],
        "loads": [],
        "gravity": (bool(opts["gravity"]["on"]) and bool(opts["gravity"]["g"]))
        or extras.acts_on_mass(study, case),
        "safety_basis": opts["safety_basis"],
        "bases": {b.Label: body_basis(study, b, data) for b in found},
        "lost": [i.Label for i in lost_items(study)],
        "remove_rigid": removes_rigid(study),
        "twice": _twice(study, case),
        "order": opts["mesh"]["order"],
        "held_loads": _held_loads(study, case),
        "mesh_nodes": _expected_nodes(study, found),
        "type": data["type"],
        "free": not rules.needs_holding(data["type"], opts),
        "loadless": not rules.uses_loads(data["type"], opts),
    }
    for body in found:
        name, props, _source = study_material(study, body)
        summary["materials"][body.Label] = (name, props)
        if data["type"] != rules.STATIC:
            summary.setdefault("material_problems", {})[body.Label] = rules.material_problems(
                data["type"], name, props
            )
    for item in items(study, case=case):
        d = item_data(item)
        try:
            info = core.kind_info(d["category"], d["kind"])
        except SimulationError:
            summary.setdefault("unbuilt", []).append(item.Label)
            continue
        if d["category"] in ("constraint", "load") and info.get("family") in (None, motion_core.MOTION):
            # (a Prescribed Translation holds as a Fixed does; connectors hold nothing; global loads and
            # point masses act on mass: "gravity")
            row = (d["kind"], len(_picks(item.References)), bool(item.Suppressed))
            summary["constraints" if d["category"] == "constraint" else "loads"].append(row)
            if d["kind"] in motion_core.MOVES and not item.Suppressed:
                # (a face pushed 2 mm loads the model as a force does)
                moves = [d["options"].get(axis) for axis in ("x", "y", "z")]
                turned = d["kind"] == "prescribed_rotation"
                summary["moved"] = summary.get("moved") or turned or any(moves)
        if not item.Suppressed and not info.get("built"):
            summary.setdefault("unbuilt", []).append(item.Label)
    slight = []
    if len(found) > 1:
        try:
            # (one read for the three: contacts / overlaps / slight_contacts each read it all)
            touching, overlapping, slight_found = _contact_data(study)
            touching = [(a, b, contact_options(study, a, b)["type"]) for a, b, _k in touching]
            touching += _glued_across(study)
            if motion_core.moving(study_data(study)["type"]):
                touching = contacts(study)  # (every two bodies can meet there)
            summary["overlaps"] = [(a.Label, b.Label, v) for a, b, v in overlapping]
            slight = slight_found
            if motion_core.moving(study_data(study)["type"]):
                summary["overlaps"] = []  # (simulation_motion.checks: they push each other apart)
        except Exception as exc:
            warn("simulation pre-check: %s" % exc)
            touching = []
    else:
        touching = []
    if found and any(not c[2] for c in summary["constraints"]):
        summary["loose"] = [b.Label for b in loose_bodies(study, touching, case)]
    checks = core.precheck(summary)
    checks += studies_side.checks(study, case, touching, summary)
    try:
        lattice = lattices.checks(study, found)
    except Exception as exc:
        lattice = []
        warn("simulation pre-check (lattices): %s" % exc)
    checks += lattice
    if not found:
        named = {step.Name for _b, step in lattices.of_design(study.Document)}
        meshes = [m for m in _mesh_bodies(study.Document) if m.Name not in named]
        if meshes:
            filled = [m for m in meshes if mesh_kind(m) == "Lattice"]
            others = [m for m in meshes if m not in filled]
            for made in filled:  # (in a mesh body: the others are in lattices.checks)
                checks.append(("error", tr("{body} cannot be in a study: {reason}.", body=made.Label, reason=lattices.problem(made))))
            if others:
                # (an imported STL is a mesh: a beginner sees "no solid body" and his part)
                checks.append(
                    (
                        "error",
                        trn("{bodies} is a mesh (an imported STL or OBJ, made of triangles): a study needs a "
                        "solid body. MESH > Convert Mesh makes a solid body of it.", "{bodies} are meshes (an imported STL or OBJ, made of triangles): a study needs a "
                        "solid body. MESH > Convert Mesh makes solid bodies of them.", len(others),
                            bodies=", ".join(m.Label for m in others)),
                    )
                )
    checks += [row for row in extras.checks(study, case, touching) if row not in checks]
    checks += simplify.checks(study)
    checks += printing.checks(study)
    try:
        checks += [("warning", t) for t in _coarse_walls(study, found, data["type"], case)]
    except Exception as exc:
        warn("simulation pre-check (thin walls): %s" % exc)
    names = set(b.Name for b in found)
    if not found:  # (said above: a body a lattice or a Tessellate used up cannot be included)
        names |= bodies.consumed(study.Document)
    for item in items(study):
        if item.Suppressed or _needs_no_pick(item):
            continue
        outside = []
        for word, (obj, _sub) in zip(extras.roles_of(item), _picks(item.References)):
            if word == "body":
                continue  # (Point Mass (Auto) leaves its bodies out itself)
            body = obj if bodies.is_body(obj) else bodies.body_of(obj)
            if body is not None and bodies.alive(body) and body.Name not in names:
                if body.Label not in outside:
                    outside.append(body.Label)
        if outside:
            checks.append(
                (
                    "error",
                    trn(
                        "{item} is on {bodies}, which this study leaves out: include it in the study, or "
                        "suppress or delete {item}.",
                        "{item} is on {bodies}, which this study leaves out: include them in the study, or "
                        "suppress or delete {item}.",
                        len(outside),
                        item=item.Label,
                        bodies=core.both(outside),
                    ),
                )
            )
    freely = summary["free"] or summary["remove_rigid"]
    if motion_core.moving(data["type"]):
        # (parts that meet hold each other: simulation_motion.checks says what is held too little)
        freely, slight = freely or data["type"] == motion_core.EVENT, []
    try:
        held_badly = (
            []
            if summary["free"] or motion_core.moving(data["type"])
            else not_held(study, touching if len(found) > 1 else [], case)
        )
        for piece, free in held_badly:
            checks.append(
                (
                    "error",
                    trn("{bodies} is not held enough: it could still {motions}. Add a constraint that stops "
                    "it (a Fixed face is the simplest).", "{bodies} are not held enough: they could still {motions}. Add a constraint "
                    "that stops them (a Fixed face is the simplest).", len(piece), bodies=core.both(b.Label for b in piece), motions=core.either(free)),
                )
            )
    except Exception as exc:
        warn("simulation pre-check (held enough): %s" % exc)
    try:
        pieces = [] if freely else _loose_pieces(study, found, case)
        for label, count, loose in pieces:
            checks.append(
                (
                    "error",
                    trn(
                        "{body} is made of {count} separate pieces, and one of them is held by nothing: it would fly "
                        "away. Add a constraint on it, or join the pieces.",
                        "{body} is made of {count} separate pieces, and {n} of them are held by nothing: they would fly "
                        "away. Add a constraint on it, or join the pieces.",
                        loose,
                        body=label,
                        count=count,
                    ),
                )
            )
        for label, count, free in [] if freely else _half_held_pieces(study, found, case):
            checks.append(
                (
                    "error",
                    tr("{body} is made of {count} separate pieces, and one of them is not held enough: it "
                    "could still {motions}. Add a constraint on that piece that stops it, or join the "
                    "pieces.", body=label, count=count, motions=core.either(free)),
                )
            )
    except Exception as exc:
        warn("simulation pre-check (separate pieces): %s" % exc)
    for a, b, kind in slight if data["type"] == "thermal" else ():
        checks.append(
            (
                "warning",
                tr("{body} and {other} touch only along an edge: hardly any heat passes there. Let them share a "
                   "face if it should.", body=a.Label, other=b.Label)
                if kind == "edge"
                else tr("{body} and {other} touch only at a corner: hardly any heat passes there. Let them share a "
                        "face if it should.", body=a.Label, other=b.Label),
            )
        )
    for a, b, kind in slight if data["type"] != "thermal" else ():
        checks.append(
            (
                "warning",
                tr("{body} and {other} touch only along an edge: they are glued only there, like a hinge, so one "
                   "can still turn about it (the solve fails, or gives nonsense). Let them share a face, "
                   "or move them apart and hold each one.", body=a.Label, other=b.Label)
                if kind == "edge"
                else tr("{body} and {other} touch only at a corner: they are glued only there, like a hinge, so one "
                        "can still turn about it (the solve fails, or gives nonsense). Let them share a face, "
                        "or move them apart and hold each one.", body=a.Label, other=b.Label),
            )
        )
    for a, b, kind in touching:
        if data["type"] in ("thermal", motion_core.EVENT):
            break  # (nothing moves; in an event a body may be free)
        if kind in ("separation", "sliding", "rough"):
            checks.append(
                (
                    "warning",
                    tjoin(" ", [
                        tr(
                            "{body} and {other} have a {type} contact: {description}",
                            body=a.Label,
                            other=b.Label,
                            type=core.contact_title(kind),
                            description=core.CONTACT_DESCRIPTIONS[kind],
                        ),
                        tr("A body held only through it needs constraints that stop it sliding off, or the "
                           "solve cannot find where it rests.")
                        if kind != "rough"
                        else tr("A body held only through it needs constraints that stop it lifting off, or the "
                                "solve cannot find where it rests."),
                    ]),
                )
            )
    for label in summary.get("unbuilt", []):
        checks.append(("error", tr("{label} is not in Fission 180 yet: suppress or delete it.", label=label)))
    try:
        from . import material

        for body in found:
            key = data["materials"].get(body.Name)
            if key and material.entry(key) is None:
                name = summary["materials"][body.Label][0]
                checks.append(
                    (
                        "warning",
                        tr("{body}'s study material {material} is no longer in the materials: the study uses "
                        "{body}'s own material ({name}). Choose one in Study Materials.", body=body.Label, material="%r" % (key,), name=name),
                    )
                )
    except Exception as exc:
        warn("simulation pre-check (materials): %s" % exc)
    return checks


# -- the simulation model --------------------------------------------------------------------------


def _precheck_every(study):
    """precheck of every load case: with one case, its own; with several, each case's
    sentences named with the case (what all of them say, once)."""
    cases = load_cases(study)
    if len(cases) == 1:
        return precheck(study, cases[0]["id"])
    out, seen = [], set()
    per = [(c, precheck(study, c["id"])) for c in cases]
    shared = set(per[0][1])
    for _c, checks in per[1:]:
        shared &= set(checks)
    for c, checks in per:
        for level, text in checks:
            row = (
                (level, text) if (level, text) in shared else (level, tfmt("{case}: {problem}", case=c["label"], problem=text))
            )
            if row not in seen:
                seen.add(row)
                out.append(row)
    return out


class Owners(list):
    """The body of each solid of the model; inside: {number of a solid (from 1): what
    simulation_lattice.inside makes of the lattice it stands for}."""

    def __init__(self, owners=()):
        super().__init__(owners)
        self.inside = {}
        self.apart = False  # the bodies keep faces of their own where they touch (event studies)


def _study_solids(study):
    """[(body, solid in design coordinates, None or the lattice this solid stands for)] of every
    body of the study. A lattice's inside comes after its whole body and lies in it."""
    out = []
    for body in study_bodies(study):
        for solid in simplify.shape_of(study, body).copy().Solids:
            out.append((body, solid, None))
        step = lattices.of(body)
        if step is not None:
            why = lattices.problem(step)
            if why:
                raise SimulationError(tr("{body} cannot be in a study: {reason}.", body=step.Label, reason=why))
            if study_data(study)["type"] != rules.STATIC:
                raise SimulationError(lattices.STATIC_ONLY % step.Label)
            if printing.options(study, body):
                raise SimulationError(lattices.PRINTED % step.Label)
            facts = lattices.inside(study, body, step)
            out += [(body, solid.copy(), facts) for solid in lattices.room(study, body, step)]
    return out


def build_model(study):
    """(model shape, [body of each model solid]): the study's solids in design coordinates.
    Several solids are split where they touch, or come closer than the study's contact
    tolerance (FreeCAD's general fuse with that fuzzy value), so the mesh is shared there and
    they are glued (Fusion's automatic bonded contacts)."""
    import Part

    pieces = _study_solids(study)
    if not pieces:
        raise SimulationError(tr("The study has no solid body to simulate."))
    if motion_core.moving(study_data(study)["type"]):
        from . import simulation_motion

        return simulation_motion.build_model(study, pieces)
    if len(pieces) == 1:
        return Part.makeCompound([pieces[0][1]]), Owners([pieces[0][0]])
    tol = float(settings(study)["contact_tolerance"])
    if len({p[0].Name for p in pieces}) == 1:
        tol = 0.0  # (one body: a skin thinner than the tolerance stays)
    for body, _solid, facts in pieces:
        if facts is not None and 0 < facts["skin"] <= 1.5 * tol:
            raise SimulationError(
                tr("{body}: the skin round its lattice is hardly thicker than the study's contact tolerance "
                "({tolerance} mm), so the two would become one. Make the tolerance smaller in Study Settings.", body=body.Label, tolerance=core.fmt(tol))
            )
    first, rest = pieces[0][1], [p[1] for p in pieces[1:]]
    try:
        fused, history = first.generalFuse(rest, tol)
    except Exception as exc:
        raise SimulationError(tr("The bodies could not be joined for the mesh: {error}", error=str(exc)))
    solids = list(fused.Solids)
    owners = Owners()
    for number, solid in enumerate(solids, 1):
        # the general fuse says which body each piece came from (where two bodies overlap,
        # the first); a piece's centre of mass is no guide: a plate with a hole in its middle
        # has it in the hole, nearer the next plate
        owner = None
        for (body, _piece, _facts), made in zip(pieces, history or []):
            if any(solid.isSame(m) for m in made):
                owner = body
                break
        if owner is None:
            owner = _owner_by_geometry(solid, pieces)
        owners.append(owner)
        inner = [(p, f) for b, p, f in pieces if f is not None and b.Name == owner.Name]
        if inner:
            point = _inside_point(solid)
            facts = next((f for p, f in inner if p.isInside(point, 1e-7, False)), None)
            if facts is not None:
                owners.inside[number] = facts
    return Part.makeCompound(solids), owners


def _inside_point(solid):
    """A point inside a solid: its centre of mass when that is inside, else a point just
    under one of its faces."""
    centre = solid.CenterOfMass
    try:
        if solid.isInside(centre, 1e-9, False):
            return centre
        size = max(solid.BoundBox.DiagonalLength, 1e-6)
        for face in solid.Faces:
            u0, u1, v0, v1 = face.ParameterRange
            for fu, fv in ((0.5, 0.5), (0.3, 0.3), (0.7, 0.7), (0.3, 0.7), (0.7, 0.3)):
                u, v = u0 + (u1 - u0) * fu, v0 + (v1 - v0) * fv
                if not face.isPartOfDomain(u, v):
                    continue
                p, n = face.valueAt(u, v), face.normalAt(u, v)
                for depth in (1e-4, 1e-3, 1e-2):
                    q = p - n * (depth * size)
                    if solid.isInside(q, 1e-9, False):
                        return q
    except Exception:
        pass
    return centre


def _owner_by_geometry(solid, pieces):
    """The body a model solid lies in (when the general fuse did not say): the first whose
    solid holds a point inside it, else the nearest."""
    import Part

    point = _inside_point(solid)
    for body, piece, _facts in pieces:
        try:
            if piece.isInside(point, 1e-6, True):
                return body
        except Exception:
            continue
    return min(pieces, key=lambda p: p[1].distToShape(Part.Vertex(point))[0])[0]


def _model_element(model, sub):
    """A sub-element of the model shape by name, solids too ("Solid2")."""
    if sub.startswith("Solid"):
        return model.Solids[int(sub[5:]) - 1]
    return model.getElement(sub)


def _probe_points(face):
    """A few points on a face: points at chosen spots of its parameter range that lie on the
    face (not in a hole of it), else points along its edges (an L-shaped or a ring face can
    have every chosen spot, and its centre of mass, off the face)."""
    pts = []
    try:
        u0, u1, v0, v1 = face.ParameterRange
        spots = ((0.5, 0.5), (0.31, 0.43), (0.69, 0.57), (0.43, 0.69), (0.57, 0.31))
        spots += tuple((0.1 + 0.2 * i, 0.1 + 0.2 * j) for i in range(5) for j in range(5))
        for fu, fv in spots:
            u, v = u0 + (u1 - u0) * fu, v0 + (v1 - v0) * fv
            if face.isPartOfDomain(u, v):
                pts.append(face.valueAt(u, v))
            if len(pts) >= 3:
                break
    except Exception:
        pass
    if len(pts) < 3:
        for edge in face.Edges:
            try:
                pts.append(edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0))
            except Exception:
                continue
            if len(pts) >= 3:
                break
    if not pts:
        pts.append(face.CenterOfMass)
    return pts


def _model_index(model):
    """The model's faces and edges with their boxes (made once for all the picks of a solve:
    120 picked holes on a 366-face part asked for every face's box 120 times, 3.4 s)."""
    faces, edges = list(model.Faces), list(model.Edges)
    return {
        "faces": faces,
        "face_boxes": [f.BoundBox for f in faces],
        "edges": edges,
        "edge_boxes": [e.BoundBox for e in edges],
        "vertexes": list(model.Vertexes),
    }


def map_picks(item, model, owners=None, index=None):
    """The model's sub-elements ("Face12", "Edge3", "Vertex5", "Solid2") that lie on the
    item's picks (a whole-body pick: the model solids that body owns). index: _model_index of
    the model, when several items are mapped onto it."""
    picked = []
    for obj, found, _moved in resolve_picks(item):
        picked += [(obj, n) for n in found]
    if getattr(owners, "apart", False):
        from . import simulation_motion

        return simulation_motion.map_picks(picked, model, owners, index, study_of(item))
    return _map_onto(picked, model, owners, index, study_of(item))


def map_pick_groups(item, model, owners=None, index=None):
    """[[the model's sub-elements of the 1st pick], [... of the 2nd], ...]: map_picks pick by
    pick. Force Per Entity and Moment Per Entity give each pick (Fusion's entity) the whole
    load, and one picked face can be several faces of the model: the bodies are split where
    another body touches them (a block glued on a plate splits the plate's top face), or an
    edit split the face. Giving every model face the whole load doubled it."""
    if index is None:
        index = _model_index(model)
    return [
        _map_onto([(obj, n) for n in found], model, owners, index, study_of(item))
        for obj, found, _moved in resolve_picks(item)
    ]


def _map_onto(picked, model, owners=None, index=None, study=None):
    """map_picks for [(object, element name)] of resolved picks (`study`: the picks are found
    on the bodies as its Simplify leaves them)."""
    import Part

    if index is None:
        index = _model_index(model)
    names = []
    shapes = {}
    for obj, sub in picked:
        if not sub:
            body = obj if bodies.is_body(obj) else bodies.body_of(obj)
            for i, owner in enumerate(owners or [], 1):
                if owner is obj or owner is body:
                    names.append("Solid%d" % i)
            continue
        try:
            if obj.Name not in shapes:  # (once per object: a moved body's shape is a copy)
                shapes[obj.Name] = bodies.global_shape(obj, copy=False)
            element = shapes[obj.Name].getElement(sub.split(".")[-1])
        except Exception:
            continue
        if element is None or element.isNull():
            continue
        kind = _element_kind(sub)
        for found in simplify.elements(study, obj, element, kind) if study else [element]:
            _map_element(found, kind, index, names)
    out = []
    for n in names:
        if n not in out:
            out.append(n)
    return out


def _map_element(element, kind, index, names):
    """Add to `names` the model's elements that lie on one face, edge or corner."""
    import Part

    box = element.BoundBox
    box.enlarge(GEOMETRY_TOL * 10)
    if kind == "faces":
        for i, (face, face_box) in enumerate(zip(index["faces"], index["face_boxes"]), 1):
            if not box.intersect(face_box):
                continue
            ok = True
            for p in _probe_points(face):
                if element.distToShape(Part.Vertex(p))[0] > GEOMETRY_TOL:
                    ok = False
                    break
            if ok:
                names.append("Face%d" % i)
    elif kind == "edges":
        for i, (edge, edge_box) in enumerate(zip(index["edges"], index["edge_boxes"]), 1):
            if not box.intersect(edge_box):
                continue
            mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
            ends = [v.Point for v in edge.Vertexes]
            if all(
                element.distToShape(Part.Vertex(p))[0] <= GEOMETRY_TOL for p in [mid] + ends
            ):
                names.append("Edge%d" % i)
    elif kind == "vertices":
        for i, vertex in enumerate(index["vertexes"], 1):
            if (vertex.Point - element.Point).Length <= GEOMETRY_TOL:
                names.append("Vertex%d" % i)


# -- the run (FreeCAD's FEM objects) ---------------------------------------------------------------
def run_of(study, link="SimRun"):
    """The study's run with its results (link "SimRun"), or its Generate Mesh run
    ("SimMeshRun"); None when there is none."""
    run = getattr(study, link, None)
    return run if bodies.alive(run) else None


def _remove_objects(doc, objs):
    for obj in objs:
        try:
            if bodies.alive(obj) and doc.getObject(obj.Name) is not None:
                doc.removeObject(obj.Name)
        except Exception:
            pass


def _run_members(run):
    """Everything a run holds: its members, theirs (a results pipeline's filters) and the
    result meshes its results link to (FreeCAD's result import does not put those in the
    analysis)."""
    found, todo = [], [run]
    while todo:
        obj = todo.pop()
        if not bodies.alive(obj) or obj in found:
            continue
        found.append(obj)
        todo += list(getattr(obj, "Group", []) or [])
        mesh = getattr(obj, "Mesh", None) if obj.isDerivedFrom("Fem::FemResultObject") else None
        if mesh is not None:
            todo.append(mesh)
    return found


def _remove_run(study, link="SimRun"):
    run = run_of(study, link)
    if run is None:
        return
    setattr(study, link, None)
    _remove_objects(study.Document, list(reversed(_run_members(run))))


# (document name, run name) of the runs a job is still making: not linked to their study yet
_LIVE_RUNS = set()


def _run_material(obj):
    """A material a run made (FreeCAD's own object, by the name _make_run gives it). The app for
    headsets and phones has no Fem: a design saved there loses its runs but keeps their materials,
    one more after every such round trip."""
    return obj.TypeId == "App::MaterialObjectPython" and obj.Name.startswith("SimMaterial")


def _orphans(doc):
    """The objects of solves that no study links and no job is still making: a design saved
    while a solve ran keeps that solve's half-made run (its mesh too), which nothing else would
    ever remove."""
    kept = set()
    for study in studies(doc):
        for link in ("SimRun", "SimMeshRun"):
            run = run_of(study, link)
            if run is not None:
                kept.update(o.Name for o in _run_members(run))
    for doc_name, name in list(_LIVE_RUNS):
        run = doc.getObject(name) if doc_name == doc.Name else None
        if run is not None:
            kept.update(o.Name for o in _run_members(run))
    found = [
        o for o in doc.Objects
        if (_type(o) in (RUN, MODEL, HELPER) or _run_material(o)) and o.Name not in kept
    ]
    # (a run's members with it)
    out = []
    for obj in found:
        for member in _run_members(obj) if _type(obj) == RUN else [obj]:
            if member.Name not in kept and member not in out:
                out.append(member)
    return out


def _hide(obj):
    try:
        obj.Visibility = False
        if App.GuiUp and obj.ViewObject is not None:
            obj.ViewObject.Visibility = False
    except Exception:
        pass


def _close_open_transaction(doc):
    """A solve never lands in the person's undo history: an undo step left open by whoever
    started the solve (a command's automatic one) is closed first, keeping what is in it, so
    what the solve makes is recorded nowhere."""
    try:
        if App.getActiveTransaction():
            App.closeActiveTransaction(False)
    except Exception:
        pass
    try:
        if getattr(doc, "HasPendingTransaction", False):
            doc.commitTransaction()
    except Exception:
        pass


def _make_run(study, model_shape, owners, mesh_only=False, straight=False):
    """A fresh hidden FEM analysis for `study` (not linked to it yet: the Job does that once
    it succeeds) with the model, the Gmsh mesh object and, unless `mesh_only`, the solver,
    materials, pressures and gravity. Returns (analysis, model feature, mesh object, {item
    name: model sub-elements})."""
    import ObjectsFem

    doc = study.Document
    data = study_data(study)
    opts = data["settings"]
    analysis = ObjectsFem.makeAnalysis(doc, "SimRun")
    bodies.mark(analysis, RUN)
    bodies.hide_from_timeline(analysis)
    analysis.Label = "%s %s" % (study.Label, "mesh" if mesh_only else "run")
    try:
        model = doc.addObject("Part::Feature", "SimModel")
        bodies.mark(model, MODEL)
        bodies.hide_from_timeline(model)
        model.Shape = model_shape
        _hide(model)
        analysis.addObject(model)

        subs = {}
        index = None
        for item in items(study, "mesh" if mesh_only else None):
            if item.Suppressed:
                continue
            if index is None:
                index = _model_index(model_shape)
            found = extras.map_item(item, model_shape, owners, index)
            if not found and not _needs_no_pick(item):
                raise SimulationError(
                    tr("{item} lost what it was on: edit it and pick again.", item=item.Label)
                )
            subs[item.Name] = found

        if not mesh_only:
            solver = ObjectsFem.makeSolverCalculiX(doc, "SimSolver")
            solver.AnalysisType = "static"
            if "GeometricalNonlinearity" in solver.PropertiesList:
                solver.GeometricalNonlinearity = "linear"
            analysis.addObject(solver)
            _add_materials(doc, study, analysis, model, owners)

        mesh = ObjectsFem.makeMeshGmsh(doc, "SimMesh")
        mesh.Shape = model
        size, smallest = _mesh_sizes(study, model_shape, owners)
        mesh.CharacteristicLengthMax = "%r mm" % size
        mesh.CharacteristicLengthMin = "%r mm" % smallest
        mesh.ElementOrder = "2nd" if opts["mesh"]["order"] == "parabolic" else "1st"
        if "SecondOrderLinear" in mesh.PropertiesList:
            mesh.SecondOrderLinear = not opts["mesh"]["curved"]
        if "MeshSizeFromCurvature" in mesh.PropertiesList:
            turn = max(float(opts["mesh"]["max_turn"]), 5.0)
            mesh.MeshSizeFromCurvature = int(round(360.0 / turn))
        if "CoherenceMesh" in mesh.PropertiesList:
            # Gmsh's "Coherence Mesh" merges nodes closer than a millionth of the model's size:
            # the two diagonals' middles of a flat sliver element became one node and CalculiX
            # refused the element (a 3 mm plate at 2 %). The model's bodies share their faces
            # (the general fuse), so the mesh needs no merging to be glued.
            mesh.CoherenceMesh = False
        if straight and "SecondOrderLinear" in mesh.PropertiesList:
            mesh.SecondOrderLinear = True
        if getattr(study, "SimMeshSmooth", False) and "OptimizeNetgen" in mesh.PropertiesList:
            mesh.OptimizeNetgen = True  # (only the check of an optimized body asks for it: shape_study_check)
        # (curved elements that turn inside out at a tight curve are made straight-sided
        # before the solve, _straighten_input: Gmsh's HighOrderOptimize took minutes on a big
        # part)
        _hide(mesh)
        analysis.addObject(mesh)

        if not mesh_only:
            for item in items(study, "load"):
                if item.Suppressed:
                    continue
                for fem in _fem_objects(doc, item, model, subs[item.Name]):
                    analysis.addObject(fem)
            if opts["gravity"]["on"]:
                gravity = ObjectsFem.makeConstraintSelfWeight(doc, "SimGravity")
                gravity.GravityAcceleration = "%r mm/s^2" % float(opts["gravity"]["g"])
                gravity.GravityDirection = App.Vector(
                    *core.unit_vector(opts["gravity"]["direction"])
                )
                analysis.addObject(gravity)
        for obj in analysis.Group:
            bodies.hide_from_timeline(obj)
            _hide(obj)
    except Exception:
        _remove_objects(doc, list(analysis.Group) + [analysis])
        raise
    return analysis, model, mesh, subs


def _add_materials(doc, study, analysis, model, owners):
    """One FreeCAD material per distinct study material, on the model's solids it is for."""
    import ObjectsFem

    groups = {}
    for index, body in enumerate(owners, 1):
        name, props, _source = study_material(study, body)
        problems = core.material_problems(name, props)
        if problems:
            raise SimulationError(tfmt("{body}: {problem}", body=body.Label, problem=tjoin(" ", problems)))
        key = json.dumps(
            [name, props.get("youngs_mpa"), props.get("poisson"), props.get("density")]
        )
        groups.setdefault(key, (name, props, []))[2].append("Solid%d" % index)
    for n, (name, props, solid_names) in enumerate(groups.values(), 1):
        mat = ObjectsFem.makeMaterialSolid(doc, "SimMaterial%d" % n)
        card_data = dict(mat.Material)
        density = props.get("density")
        card_data.update(
            {
                "Name": name,
                "YoungsModulus": "%r MPa" % props["youngs_mpa"],
                "PoissonRatio": "%r" % props["poisson"],
                # (without gravity the density is not used: the pre-check refuses gravity on
                # a material without one)
                "Density": "%r kg/m^3" % (density if density and density > 0 else 1000.0),
            }
        )
        mat.Material = card_data
        if len(groups) > 1:
            mat.References = [(model, solid_names)]
        analysis.addObject(mat)


def _bbox(shape):
    b = shape_box.exact(shape)  # (BoundBox is too large on free-form faces not drawn yet)
    return (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)


def _mesh_sizes(study, model_shape, owners):
    """(largest element size, smallest element size) the mesher is given (mm): the study's
    average size (each body's own with Scale Mesh Size Per Part), the smallest from the
    minimum %, the thin walls' sizes and the local mesh controls."""
    opts = settings(study)["mesh"]
    sizes = [_global_size(study, model_shape)]
    if opts["scale_per_part"]:
        sizes = list(_part_sizes(study, model_shape, owners).values()) or sizes
    largest = max(sizes)
    thin = list(_thin_sizes(study, model_shape, owners).values())
    smallest = min(sizes + thin) * opts["min_pct"] / 100.0
    for item in items(study, "mesh"):
        if item.Suppressed:
            continue
        size = float(core.options("mesh", "local", item_data(item)["options"])["size"])
        smallest = min(smallest, size * opts["min_pct"] / 100.0)
    return largest, max(smallest, 0.01)


def _global_size(study, model_shape):
    opts = settings(study)["mesh"]
    return core.element_size(_bbox(model_shape), opts["size_pct"], opts["size_mm"])


def _part_sizes(study, model_shape, owners):
    """{model solid index: element size} for Scale Mesh Size Per Part: each body's size from
    its own bounding box."""
    opts = settings(study)["mesh"]
    per_body = {}
    for index, (solid, body) in enumerate(zip(model_shape.Solids, owners), 1):
        per_body.setdefault(body.Name, []).append((index, solid))
    out = {}
    for _name, pieces in per_body.items():
        box = shape_box.exact_of(solid for _i, solid in pieces)
        size = core.element_size(
            (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax),
            opts["size_pct"],
            opts["size_mm"],
        )
        for index, _solid in pieces:
            out[index] = size
    return out


def _thin_sizes(study, model_shape, owners):
    """{model solid index: element size} of the bodies whose walls want smaller elements
    than the study's size gives them (simulation_core.thin_wall_sizes; Study Settings > Mesh,
    "Size elements to thin walls", on by default), {} when it is off."""
    opts = settings(study)["mesh"]
    if not opts.get("thin_walls", True):
        return {}
    per_part = _part_sizes(study, model_shape, owners) if opts["scale_per_part"] else {}
    size = _global_size(study, model_shape)
    rows, solids_of, volumes = [], {}, []
    for index, body in enumerate(owners, 1):
        solids_of.setdefault(body.Name, (body, []))[1].append(index)
    lattice = getattr(owners, "inside", {})
    for name, (body, indexes) in solids_of.items():
        try:
            shape = simplify.shape_of(study, body)
            volume, area = (geometry_facts.as_given(shape, name) for name in ("Volume", "Area"))
            soft = any(i in lattice for i in indexes)
            if soft:
                indexes[:] = [i for i in indexes if i not in lattice]
        except Exception:
            continue
        if volume <= 0 or area <= 0:
            continue
        got = min(per_part.get(i, size) for i in indexes)
        thick = 2.0 * volume / area
        if soft:
            thick = lattices.SKIN_ELEMENTS * lattices.skin_of(lattices.of(body))
        rows.append((name, got, thick, volume))
        volumes.append((body, volume))
    sizes = core.thin_wall_sizes(rows, opts["order"])
    # (a 3D print's walls and top layers are thin walls too)
    for name, h in printing.wall_sizes(study, volumes).items():
        if h < sizes.get(name, min(per_part.get(i, size) for i in solids_of[name][1])):
            sizes[name] = h
    out = {}
    for name, h in sizes.items():
        for index in solids_of[name][1]:
            out[index] = h
    return out


def _fem_objects(doc, item, model, subs):
    """FreeCAD FEM objects for one load: a pressure (FreeCAD writes it per element face,
    exact on curved faces too). Forces, moments, bearing loads and remote forces are written
    by Fission 180 itself (_solver_cards)."""
    import ObjectsFem

    data = item_data(item)
    kind = data["kind"]
    opts = core.options("load", kind, data["options"])
    info = core.kind_info("load", kind)
    if not info.get("built"):
        raise SimulationError("%s is not in Fission 180 yet." % info["title"])  # no-tr
    out = []
    if kind == "pressure":
        faces = [s for s in subs if s.startswith("Face")]
        pressure = ObjectsFem.makeConstraintPressure(doc, "SimPressure")
        pressure.References = [(model, faces)]
        pressure.Pressure = "%r MPa" % abs(float(opts["magnitude"]))
        # FreeCAD's pressure pushes into the face; a negative size or Flip pulls
        pressure.Reversed = bool(opts.get("flip")) != (float(opts["magnitude"]) < 0)
        out.append(pressure)
    return out


def _wall_rows(owners, study=None):
    """[(label, wall thickness 2 V / A, [model solid indexes])] per body of the study, for the
    note on walls much thinner than their elements (simulation_io.thin_wall_rows measures the
    elements). Not of a body with a lattice: that holds its skin (lattices.SKIN_ELEMENTS)."""
    per_body = {}
    soft = {owners[i - 1].Name for i in getattr(owners, "inside", {})}
    for index, body in enumerate(owners, 1):
        if body.Name not in soft:
            per_body.setdefault(body.Name, (body, []))[1].append(index)
    rows = []
    for body, indexes in per_body.values():
        try:
            shape = body.Shape if study is None else simplify.shape_of(study, body)
            volume, area = (geometry_facts.as_given(shape, name) for name in ("Volume", "Area"))
        except Exception:
            continue
        if area > 0 and volume > 0:
            rows.append((body.Label, 2.0 * volume / area, indexes))
    return rows


def _volumes_of_solid(plain, femmesh, model, index):
    """The volume elements of the model's solid `index` (1-based): Gmsh's group, else the
    elements whose corners FreeCAD finds on the solid (Netgen's mesh has no groups)."""
    group = plain.groups.get("Solid", {}).get(index)
    if group is not None:
        return [e for e in group[0] if e in plain.volumes]
    try:
        nodes = set(femmesh.getNodesBySolid(model.Solids[index - 1]))
    except Exception:
        return []
    return [e for e, n in plain.volumes.items() if all(k in nodes for k in n[:4])]


def _input_materials(study, owners, model, plain, mesh_obj, prints=None):
    """prints: the job's printed bodies (simulation_print.Prints): a row per mix. [(name, Young's modulus MPa, Poisson's ratio, density kg/m3, volume ids or None)] for
    simulation_io.write_input: one per distinct study material (as _add_materials makes
    FreeCAD's), None = every element; and one per lattice, a softer solid (simulation_io.Soft)."""
    groups, out = {}, []
    lattice = getattr(owners, "inside", {})
    printed = prints.bodies if prints is not None else {}
    for index, body in enumerate(owners, 1):
        if index in lattice:
            continue
        if index in printed:
            alone = len(owners) == 1
            whole = plain.volumes if alone else ()
            if not alone:
                whole = _volumes_of_solid(plain, mesh_obj.FemMesh, model, index)
            out += prints.rows(index, list(whole))
            continue
        name, props, _source = study_material(study, body)
        key = json.dumps(
            [name, props.get("youngs_mpa"), props.get("poisson"), props.get("density")]
        )
        groups.setdefault(key, (name, props, []))[2].append(index)
    for name, props, indexes in groups.values():
        density = props.get("density")
        elements = None
        if len(groups) > 1 or lattice or printed:
            elements = []
            for index in indexes:
                elements += _volumes_of_solid(plain, mesh_obj.FemMesh, model, index)
        out.append(
            (
                name,
                float(props["youngs_mpa"]),
                float(props["poisson"]),
                float(density if density and density > 0 else 1000.0),
                elements,
            )
        )
    for index, facts in sorted(lattice.items()):
        elastic, turned = lattices.cards(facts)
        soft = sio.Soft(
            (
                tr("{body}, its lattice", body=owners[index - 1].Label),
                float(max(facts["E"])),
                float(facts["nu"][0]),
                float(facts["density"] or 1000.0),
                _volumes_of_solid(plain, mesh_obj.FemMesh, model, index),
            )
        )
        soft.elastic, soft.turned = elastic, turned
        out.append(soft)
    return out


def _mesh_on_faces(subs, model, plain, mesh_obj):
    """(Gmsh's surface elements, [(volume, face)] found otherwise) of the mesh on model faces."""
    elements, found = [], []
    for sub in subs:
        if not sub.startswith("Face"):
            continue
        group = plain.groups.get("Face", {}).get(int(sub[4:]))
        if group is not None and group[0]:
            elements += group[0]
            continue
        try:
            nodes = set(mesh_obj.FemMesh.getNodesByFace(_model_element(model, sub)))
        except Exception:
            nodes = set()
        found += sio.faces_on_nodes(plain, nodes)
    return elements, found


def _input_pressures(study, model, subs, plain, mesh_obj, case=None):
    """[(label, MPa, Gmsh's surface elements or None, [(volume, face)] found otherwise)] of
    the study's pressures (positive pushes into the face; a negative size or Flip pulls, as
    FreeCAD's pressure did): the volume faces are found in the background
    (simulation_io.element_faces) from Gmsh's groups."""
    out = []
    for item in items(study, "load", case):
        if item.Suppressed or item_data(item)["kind"] != "pressure":
            continue
        opts = core.options("load", "pressure", item_data(item)["options"])
        value = abs(float(opts["magnitude"]))
        if bool(opts.get("flip")) != (float(opts["magnitude"]) < 0):
            value = -value
        elements, found = _mesh_on_faces(subs[item.Name], model, plain, mesh_obj)
        if found:
            out.append((item.Label, value, None, sorted(set(found))))
        if elements:
            out.append((item.Label, value, elements, None))
    return out


def _contact_plan(study, model, owners):
    """([{"label", "type", "friction", "a", "b"}], {model face index: [model solid indexes]})
    of the study's contacts other than Bonded (simulation_io.split_contacts cuts the mesh
    apart there): ([], {}) when every contact is Bonded."""
    if len(set(b.Name for b in owners)) < 2 or getattr(owners, "apart", False):
        return [], {}
    pairs = []
    touching = contacts(study)
    kinds = {frozenset((a.Name, b.Name)): kind for a, b, kind in touching}
    glued = {}
    for a, b, kind in touching:
        if kind in ("bonded", "offset_bonded"):
            glued.setdefault(a.Name, set()).add(b.Name)
            glued.setdefault(b.Name, set()).add(a.Name)

    def reach(start, avoid):
        """The bodies glued (Bonded) to `start`, through others, not through `avoid`."""
        seen, todo = {start}, [start]
        while todo:
            for other in glued.get(todo.pop(), ()):
                if other not in seen and other != avoid:
                    seen.add(other)
                    todo.append(other)
        return seen

    for a, b, kind in touching:
        if kind in ("bonded", "offset_bonded"):
            continue  # (Offset Bonded on touching bodies: the shared mesh glues them)
        opts = contact_options(study, a, b)
        # the second side: B and the bodies glued to it (not those glued to A too), so a body
        # glued to B that meets A and B along an edge goes with B there (it stayed joined to
        # A's side before 0.1.0-beta.4.5.1)
        side_a = reach(a.Name, b.Name)
        side_b = reach(b.Name, a.Name) - side_a
        if b.Name not in side_b:
            continue  # (A and B are glued together through other bodies: it acts as Bonded)
        a_solids = [i for i, o in enumerate(owners, 1) if o.Name in side_a]
        b_solids = [i for i, o in enumerate(owners, 1) if o.Name in side_b]
        if a_solids and b_solids:
            # a body on one side can have a contact of its own with one on the other side (a plate two
            # blocks stand on, glued to both): that one is not this one's to cut
            own, stay = [], []
            for i in a_solids:
                for j in b_solids:
                    names = frozenset((owners[i - 1].Name, owners[j - 1].Name))
                    if names == {a.Name, b.Name} or names not in kinds:
                        own.append((i, j))
                    elif kinds[names] in ("bonded", "offset_bonded"):
                        stay.append((i, j))
            pairs.append(
                {
                    "own": own,
                    "stay": stay,
                    "label": core.both((a.Label, b.Label)),
                    "type": opts["type"],
                    "friction": opts["friction"],
                    "penetration": opts.get("penetration", "symmetric"),
                    "a": a_solids,
                    "b": b_solids,
                }
            )
    if not pairs:
        return [], {}
    return pairs, _face_solids(model)


def _face_solids(model):
    """{model face index: [model solid indexes it bounds]}."""
    faces = {}
    for index, face in enumerate(model.Faces, 1):
        faces.setdefault(face.hashCode(), []).append((index, face))
    face_solids = {}
    for s_index, solid in enumerate(model.Solids, 1):
        for face in solid.Faces:
            for index, candidate in faces.get(face.hashCode(), ()):
                if candidate.isSame(face):
                    face_solids.setdefault(index, []).append(s_index)
    return face_solids


def _offset_plan(study, model, owners):
    """[{"label", "a_faces", "b_faces" (model face indexes), "search" (mm)}] of the study's
    Offset Bonded pairs across a gap: the faces of each body within the search distance of
    the other body (CalculiX's *TIE then ties the nodes that face the other side within it)."""
    import Part

    pairs = [(a, b) for a, b, kind in contacts(study) if kind == "offset_bonded"]
    if not pairs:
        return []
    near = {frozenset((a.Name, b.Name)) for a, b, _gap in near_pairs(study)}
    search = float(settings(study)["offset_search"])
    face_solids = None
    out = []
    for a, b in pairs:
        if frozenset((a.Name, b.Name)) not in near:
            continue  # (touching: Bonded through the shared mesh)
        if face_solids is None:
            face_solids = _face_solids(model)
        a_solids = {i for i, o in enumerate(owners, 1) if o.Name == a.Name}
        b_solids = {i for i, o in enumerate(owners, 1) if o.Name == b.Name}
        if not a_solids or not b_solids:
            continue
        sides = []
        for mine, other in ((a_solids, b_solids), (b_solids, a_solids)):
            shape = Part.makeCompound([model.Solids[i - 1] for i in sorted(other)])
            other_body = body_gap.Measured(shape)
            box = shape.BoundBox
            box.enlarge(search + 1e-6)
            faces = []
            for index, solids in face_solids.items():
                if not set(solids) <= mine:
                    continue
                face = model.Faces[index - 1]
                if not box.intersect(face.BoundBox):
                    continue
                try:
                    if body_gap.gap(body_gap.Measured(face), other_body, search + 1e-9):
                        faces.append(index)
                except Exception:
                    continue
            sides.append(sorted(faces))
        if sides[0] and sides[1]:
            out.append(
                {
                    "label": core.both((a.Label, b.Label)),
                    "a_faces": sides[0],
                    "b_faces": sides[1],
                    "search": search,
                }
            )
    return out


class _VectorNodes:
    """{node: FreeCAD Vector} over a PlainMesh's nodes (FreeCAD's mesh tools do vector
    arithmetic on them), made as they are asked for."""

    def __init__(self, nodes):
        self._nodes = nodes

    def __getitem__(self, node):
        return App.Vector(*self._nodes[node])

    def __contains__(self, node):
        return node in self._nodes

    def __len__(self):
        return len(self._nodes)

    def __iter__(self):
        return iter(self._nodes)

    def get(self, node, default=None):
        p = self._nodes.get(node)
        return default if p is None else App.Vector(*p)


# -- what Fission 180 writes into CalculiX's input ----------------------------------------------------
class _MeshData:
    """The mesh's nodes and the lookups the solver cards need, made once per solve. `groups`
    ({"Face": {12: (elements, nodes)}, "Edge": ..., "Solid": ...}: what Gmsh put on each model
    face, edge and solid, read before the groups were dropped) answers at once what FreeCAD's
    search by geometry takes minutes for on a big mesh (getNodesByFace: 31 s for one face of
    a 366-face part at 2.5 % mesh)."""

    def __init__(self, femmesh, groups=None, plain=None):
        from femmesh import meshtools

        self.femmesh = femmesh
        self.plain = plain
        # (a PlainMesh: its nodes as FreeCAD vectors when asked for; FreeCAD's table of every
        # node took half a second on a big mesh)
        self.nodes = _VectorNodes(plain.nodes) if plain is not None else femmesh.Nodes
        self.groups = groups or {}
        self._elements = None
        self._meshtools = meshtools

    def _element_nodes(self, element):
        if self.plain is not None:
            found = self.plain.element_nodes(element)
            if found:
                return found
        return self.femmesh.getElementNodes(element)

    @property
    def elements(self):
        if self._elements is None:
            self._elements = self._meshtools.get_femelement_table(self.femmesh)
        return self._elements

    def _group(self, sub):
        for kind in ("Face", "Edge", "Solid"):
            if sub.startswith(kind) and sub[len(kind) :].isdigit():
                return self.groups.get(kind, {}).get(int(sub[len(kind) :]))
        return None

    def nodes_of(self, model, sub):
        group = self._group(sub)
        if group is not None:
            return list(group[1])
        element = _model_element(model, sub)
        kind = element.ShapeType
        if kind == "Face":
            return list(self.femmesh.getNodesByFace(element))
        if kind == "Edge":
            return list(self.femmesh.getNodesByEdge(element))
        if kind == "Vertex":
            return list(self.femmesh.getNodesByVertex(element))
        if kind == "Solid":
            return list(self.femmesh.getNodesBySolid(element))
        return []

    def face_weights(self, model, sub):
        """{node: area share} of a model face (FreeCAD's consistent shares for a uniform
        load: on a 6-node triangle the corners get 0, the mid-side nodes a third each)."""
        mt = self._meshtools
        group = self._group(sub)
        if group is not None and group[0]:
            table = {e: self._element_nodes(e) for e in group[0]}
        else:
            table = mt.get_ref_facenodes_table(
                self.femmesh, self.elements, _model_element(model, sub)
            )
        if not table:
            return {}
        return mt.get_ref_shape_node_sum_geom_table(mt.get_ref_facenodes_areas(self.nodes, table))

    def element_faces(self, model, subs):
        """[(volume id, CalculiX face number)] on model faces."""
        plain, found, picked = self.plain, set(), []
        for sub in subs:
            group = self._group(sub)
            if group is not None and group[0]:
                picked += list(group[0])
            else:
                found.update(sio.faces_on_nodes(plain, self.nodes_of(model, sub)))
        found.update(sio.element_faces(plain, picked))
        return sorted(found)

    def longest_edge(self, faces):
        plain, longest = self.plain, 0.0
        for volume, number in faces:
            a, b, c = [plain.nodes[plain.volumes[volume][k]] for k in sio.CCX_TET_FACES[number - 1]]
            longest = max(longest, sio.distance(a, b), sio.distance(b, c), sio.distance(c, a))
        return longest

    def edge_weights(self, model, sub):
        mt = self._meshtools
        group = self._group(sub)
        if group is not None and group[0]:
            table = {e: self._element_nodes(e) for e in group[0]}
        else:
            table = mt.get_ref_edgenodes_table(
                self.femmesh, self.elements, _model_element(model, sub)
            )
        if not table:
            return {}
        return mt.get_ref_shape_node_sum_geom_table(mt.get_ref_edgenodes_lengths(self.nodes, table))

    def point(self, node):
        if self.plain is not None:
            return tuple(self.plain.nodes[node])
        p = self.nodes[node]
        return (p.x, p.y, p.z)


def _mesh_groups(mesh):
    """{"Face" / "Edge" / "Solid": {index: (element ids, node ids)}} of the groups Gmsh named
    after the model's faces, edges and solids ("Face12"; the mesh reader adds a suffix such
    as "Face12_Faces" or "Face12_Nodes" when a group has nodes too); {} without groups."""
    import re

    pattern = re.compile(r"^(Edge|Face|Solid)(\d+)(?:_\w+)?$")
    found = {"Face": {}, "Edge": {}, "Solid": {}}
    try:
        for group in mesh.Groups:
            match = pattern.match(mesh.getGroupName(group))
            if not match:
                continue
            kind, number = match.group(1), int(match.group(2))
            elements, nodes = found[kind].setdefault(number, ([], set()))
            ids = list(mesh.getGroupElements(group))
            if mesh.getGroupElementType(group) == "Node":
                nodes.update(ids)
            else:
                elements.extend(ids)
                for element in ids:
                    nodes.update(mesh.getElementNodes(element))
    except Exception as exc:
        log("simulation: the mesh's groups could not be read (%s): searching by geometry" % exc)
        return {}
    return {
        kind: {n: (elements, sorted(nodes)) for n, (elements, nodes) in table.items()}
        for kind, table in found.items()
    }


def _face_normal_at(face, point):
    """The outward normal of a face at (near) a point."""
    try:
        u, v = face.Surface.parameter(App.Vector(*point))
        n = face.normalAt(u, v)
        return (n.x, n.y, n.z)
    except Exception:
        n = face.normalAt(*_middle_uv(face))
        return (n.x, n.y, n.z)


def _flat(face):
    """True for a planar face (its normal is the same everywhere)."""
    try:
        return face.Surface.TypeId == "Part::GeomPlane"
    except Exception:
        return False


def _middle_uv(face):
    u0, u1, v0, v1 = face.ParameterRange
    return (u0 + u1) / 2.0, (v0 + v1) / 2.0


def _cylinder_frame(face):
    """(point on the axis, unit axis, +1 / -1: whether the face's outward normal points away
    from the axis) of a cylindrical face."""
    surface = face.Surface
    axis = surface.Axis
    centre = surface.Center
    u, v = _middle_uv(face)
    p = face.valueAt(u, v)
    n = face.normalAt(u, v)
    d = p - centre
    radial = d - axis * d.dot(axis)
    sign = 1.0 if n.dot(radial) >= 0 else -1.0
    return (centre.x, centre.y, centre.z), core.unit_vector((axis.x, axis.y, axis.z)), sign


def _radial(point, centre, axis):
    d = [point[i] - centre[i] for i in range(3)]
    along = sum(d[i] * axis[i] for i in range(3))
    r = [d[i] - along * axis[i] for i in range(3)]
    length = sum(c * c for c in r) ** 0.5
    if length <= 1e-12:
        return None
    return [c / length for c in r]


def _weights_on(mesh, model, subs):
    """{node: area / length share} over the item's faces (or edges), summed where faces
    meet, and {node: the face it came from} (the first)."""
    weights, owner = {}, {}
    faces = [s for s in subs if s.startswith("Face")]
    edges = [s for s in subs if s.startswith("Edge")]
    for sub in faces:
        for node, w in mesh.face_weights(model, sub).items():
            weights[node] = weights.get(node, 0.0) + w
            owner.setdefault(node, sub)
    if not faces:
        for sub in edges:
            for node, w in mesh.edge_weights(model, sub).items():
                weights[node] = weights.get(node, 0.0) + w
                owner.setdefault(node, sub)
    return weights, owner


def _constraint_rows(item, model, mesh, subs):
    """node_constraints rows of one constraint item."""
    data = item_data(item)
    kind = data["kind"]
    opts = core.options("constraint", kind, data["options"])
    source = item.Label
    rows = []
    if kind in ("fixed", "displacement", "prescribed_translation"):
        values = {}
        for dof, axis in enumerate(("x", "y", "z")):
            if kind == "fixed" and opts.get(axis):
                values[dof] = 0.0
            elif kind != "fixed" and opts.get(axis) is not None:
                values[dof] = float(opts[axis])
        nodes = set()
        for sub in subs:
            nodes.update(mesh.nodes_of(model, sub))
        for node in sorted(nodes):
            for dof, value in values.items():
                rows.append((node, source, "spc", (dof, value)))
        return rows, nodes
    nodes = set()
    for sub in subs:
        if not sub.startswith("Face"):
            continue
        face = _model_element(model, sub)
        face_nodes = mesh.nodes_of(model, sub)
        nodes.update(face_nodes)
        if kind == "remote":
            continue  # (held as a whole: _remote_equations)
        if kind == "pin":
            centre, axis, _sign = _cylinder_frame(face)
            for node in face_nodes:
                radial = _radial(mesh.point(node), centre, axis)
                if radial is None:
                    continue
                if opts.get("radial"):
                    rows.append((node, source, "eq", tuple(radial)))
                if opts.get("axial"):
                    rows.append((node, source, "eq", tuple(axis)))
                if opts.get("tangential"):
                    tangent = (
                        axis[1] * radial[2] - axis[2] * radial[1],
                        axis[2] * radial[0] - axis[0] * radial[2],
                        axis[0] * radial[1] - axis[1] * radial[0],
                    )
                    rows.append((node, source, "eq", tangent))
        elif kind == "frictionless":
            flat = face.Surface.TypeId == "Part::GeomPlane"
            normal = (
                _face_normal_at(face, mesh.point(face_nodes[0])) if flat and face_nodes else None
            )
            for node in face_nodes:
                n = normal if flat else _face_normal_at(face, mesh.point(node))
                rows.append((node, source, "eq", tuple(n)))
    return rows, nodes


def _remote_equations(item, model, mesh, subs, blocked, first):
    """([equations as term lists], {(node, dof) they work out}, extra nodes [(number from `first`
    on, place)]) of a Remote constraint."""
    opts = core.options("constraint", "remote", item_data(item)["options"])
    weights, _owner = _weights_on(mesh, model, [s for s in subs if s.startswith("Face")])
    nodes = sorted(weights)
    points, shares = [mesh.point(n) for n in nodes], [weights[n] for n in nodes]
    at = [float(c) for c in opts["point"]]
    moves = [k for k in range(3) if opts.get("xyz"[k])]
    turns = [k for k in range(3) if opts.get("r" + "xyz"[k])]
    try:
        if first and len(nodes) > xcore.MANY_TIED:
            along, about = xcore.average_terms(nodes, points, shares, at)
            rows = [along[k] for k in moves] + [about[k] for k in turns]
            split = xcore.small_sums(nodes, points, rows, blocked, first)
            if split is not None:
                extra, found, used = split
                return found, used, extra
        found, used = xcore.held_as_a_whole(nodes, points, shares, at, moves, turns, blocked)
        return found, used, []
    except SimulationError as exc:
        raise SimulationError(tfmt("{item}: {problem}", item=item.Label, problem=str(exc)))


def _load_forces(item, model, mesh, subs):
    """{node: [fx, fy, fz]} of a force, moment, bearing load or remote force item."""
    kind = item_data(item)["kind"]
    opts = current_options(item)
    magnitude = float(opts["magnitude"]) * (-1.0 if opts.get("flip") else 1.0)
    out = {}

    def add(node, f):
        acc = out.setdefault(node, [0.0, 0.0, 0.0])
        for i in range(3):
            acc[i] += f[i]

    if kind == "hydrostatic" or (kind == "force" and float(opts.get("limit") or 0) > 0):
        return _load_over_faces(item, kind, opts, magnitude, model, mesh, subs)
    if kind == "force":
        faces = [s for s in subs if s.startswith("Face")]
        edges = [s for s in subs if s.startswith("Edge")]
        vertices = [s for s in subs if s.startswith("Vertex")]
        per_entity = bool(opts.get("per_entity"))
        normal = opts.get("direction") == "normal"
        # (the dialogs refuse these with the same sentences: simulation_core.check; an item
        # saved before they did is refused here rather than solved with a part of its picks
        # left out, or with its total counted twice)
        if normal and (edges or vertices or not faces):
            raise SimulationError(tfmt("{item}: {problem}", item=item.Label, problem=core.FORCE_NORMAL_NEEDS_FACES))
        kinds = [k for k in (faces, edges, vertices) if k]
        if not normal and not per_entity and len(kinds) > 1:
            raise SimulationError(tfmt("{item}: {problem}", item=item.Label, problem=core.FORCE_ONE_KIND))
        # an entity is one pick of the person's (each gets the whole force with Force Per
        # Entity), else all the picks together share it
        entities = map_pick_groups(item, model) if per_entity else [list(subs)]
        groups = []  # (direction, {node: weight}, share of the force)
        for entity in entities:
            e_faces = [s for s in entity if s.startswith("Face")]
            e_edges = [s for s in entity if s.startswith("Edge")]
            e_vertices = [s for s in entity if s.startswith("Vertex")]
            if normal:
                # each face along its own normal, the faces sharing the force by area (flat
                # faces: a curved one has no one normal, simulation_core.NORMAL_NEEDS_FLAT)
                if any(not _flat(_model_element(model, s)) for s in e_faces):
                    raise SimulationError(tfmt("{item}: {problem}", item=item.Label, problem=core.NORMAL_NEEDS_FLAT["force"]))
                areas = [_model_element(model, s).Area for s in e_faces]
                total = sum(areas) or 1.0
                for sub, area in zip(e_faces, areas):
                    face = _model_element(model, sub)
                    n = face.normalAt(*_middle_uv(face))
                    # a positive force pushes into the face (against its outward normal)
                    weights, _owner = _weights_on(mesh, model, [sub])
                    groups.append(((-n.x, -n.y, -n.z), weights, area / total))
                continue
            direction = core.unit_vector(opts.get("vector") or [0, 0, -1])
            if e_faces or e_edges:
                # faces share it by area, edges by length (FreeCAD's consistent node shares)
                weights, _owner = _weights_on(mesh, model, e_faces or e_edges)
                groups.append((direction, weights, 1.0))
            for sub in e_vertices:
                weights = {n: 1.0 for n in mesh.nodes_of(model, sub)}
                groups.append((direction, weights, 1.0 / len(e_vertices)))
        for direction, weights, share in groups:
            total = sum(weights.values())
            if total <= 0:
                continue
            for node, w in weights.items():
                f = magnitude * share * w / total
                add(node, [f * direction[0], f * direction[1], f * direction[2]])
        return out
    faces = [s for s in subs if s.startswith("Face")]
    if kind == "moment":
        if opts.get("per_entity"):
            # each pick of the person's gets the whole moment (map_pick_groups)
            sets = [[s for s in g if s.startswith("Face")] for g in map_pick_groups(item, model)]
            sets = [g for g in sets if g]
        else:
            sets = [faces]
        for group in sets:
            weights, _owner = _weights_on(mesh, model, group)
            nodes = sorted(weights)
            if not nodes:
                continue
            if opts.get("direction") == "normal":
                face = _model_element(model, group[0])
                if not _flat(face):
                    raise SimulationError(tfmt("{item}: {problem}", item=item.Label, problem=core.NORMAL_NEEDS_FLAT["moment"]))
                n = face.normalAt(*_middle_uv(face))
                axis = (n.x, n.y, n.z)
            else:
                axis = core.unit_vector(opts.get("vector") or [0, 0, 1])
            moment = [magnitude * c for c in axis]
            forces = core.distribute(
                [mesh.point(n) for n in nodes], [weights[n] for n in nodes], (0, 0, 0), moment
            )
            for node, f in zip(nodes, forces):
                add(node, f)
        return out
    weights, owner = _weights_on(mesh, model, faces)
    nodes = sorted(weights)
    if not nodes:
        return out
    points = [mesh.point(n) for n in nodes]
    w = [weights[n] for n in nodes]
    direction = core.unit_vector(opts.get("vector") or [0, 0, -1])
    if kind == "remote_moment":
        forces = core.distribute(points, w, (0, 0, 0), [magnitude * c for c in direction])
    elif kind == "remote_force":
        force = [magnitude * c for c in direction]
        moment = core.remote_moment(points, w, force, [float(c) for c in opts["point"]])
        forces = core.distribute(points, w, force, moment)
    elif kind == "bearing":
        frames = {s: _cylinder_frame(_model_element(model, s)) for s in faces}
        inward = []
        for node, p in zip(nodes, points):
            centre, axis, sign = frames[owner[node]]
            radial = _radial(p, centre, axis) or [0.0, 0.0, 0.0]
            # into the material: against the face's outward normal
            inward.append([-sign * c for c in radial])
        if magnitude < 0:
            direction = [-c for c in direction]
        forces = core.bearing_forces(points, w, inward, direction, abs(magnitude))
    else:
        raise SimulationError(
            "%s is not in Fission 180 yet." % core.kind_info("load", kind)["title"]  # no-tr
        )
    for node, f in zip(nodes, forces):
        add(node, f)
    return out


def _load_over_faces(item, kind, opts, magnitude, model, mesh, subs):
    """{node: [fx, fy, fz]} of a load that is not the same over its faces: a fluid's pressure
    (Hydrostatic Pressure), a force on a circle of a face (Limit Target)."""
    import numpy as np

    faces = mesh.element_faces(model, [s for s in subs if s.startswith("Face")])
    point = np.array([float(c) for c in opts["point"]])
    direction = core.unit_vector(opts.get("vector") or [0, 0, -1])
    if kind == "hydrostatic":
        down = np.array(direction)
        slope = core.hydrostatic_mpa(magnitude, 1.0)  # MPa per mm of depth
        _s, pushes, total, _f = sio.face_loads(
            mesh.plain, faces, lambda p: slope * np.maximum((p - point) @ down, 0.0), 2
        )
        if total <= 0.0:
            raise SimulationError(core.NOTHING_UNDER_WATER % item.Label)
        return {n: [-c for c in f] for n, f in pushes.items()}
    radius = float(opts["limit"])
    # (the edge of the circle cuts through elements: small enough pieces to follow it)
    longest = mesh.longest_edge(faces)
    cuts = int(max(6, min(40, round(10.0 * longest / radius))))
    # (the edge fades over one piece: all or nothing put the force 0.2 mm beside the middle of a
    # circle of 4 mm)
    blur = longest / cuts
    shares, _p, total, _f = sio.face_loads(
        mesh.plain,
        faces,
        lambda p: np.clip((radius - np.linalg.norm(p - point, axis=1)) / blur + 0.5, 0.0, 1.0),
        cuts,
    )
    if total <= 0.0:
        raise SimulationError(core.LIMIT_MISSES % item.Label)
    scale = magnitude / total
    return {n: [scale * s * c for c in direction] for n, s in shares.items() if s}


def _rigid_rows(study, model, mesh, held_nodes, joined=()):
    """Remove rigid body modes: 3-2-1 rows for every connected piece of the model that no
    constraint holds."""
    rows = []
    solids = list(model.Solids)
    # pieces: solids that share a face (the general fuse made them share it) belong together
    parent = list(range(len(solids)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    # each solid's faces read once, grouped by hashCode (the same face, isSame, has the same
    # hashCode; isSame still decides): not every face list again for every face (S12-12)
    faces = [s.Faces for s in solids]
    by_hash = []
    for face_list in faces:
        buckets = {}
        for face in face_list:
            buckets.setdefault(face.hashCode(), []).append(face)
        by_hash.append(buckets)
    for i in range(len(solids)):
        for j in range(i + 1, len(solids)):
            if find(i) == find(j):
                continue
            if any(fa.isSame(fb) for fa in faces[i] for fb in by_hash[j].get(fa.hashCode(), ())):
                parent[find(j)] = find(i)
    for first, second in joined:  # (model solids a connector joins: one piece)
        parent[find(second)] = find(first)
    groups = {}
    for i in range(len(solids)):
        groups.setdefault(find(i), []).append(i)
    for members in groups.values():
        nodes = set()
        for i in members:
            nodes.update(mesh.nodes_of(model, "Solid%d" % (i + 1)))
        if nodes & held_nodes:
            continue
        rows += core.three_two_one([(n, mesh.point(n)) for n in sorted(nodes)])
    return rows


def _middle_of(model, subs):
    """[x, y, z] the middle of the model's elements `subs`: of the faces by their area, else of
    the edges by their length, else of the corners. None when they cannot be read."""
    try:
        shapes = [model.getElement(s) for s in subs]
        for kind, weight in (("Face", "Area"), ("Edge", "Length"), ("Vertex", None)):
            found = [
                (s.CenterOfMass if weight else s.Point, getattr(s, weight) if weight else 1.0)
                for s in shapes
                if s.ShapeType == kind
            ]
            total = sum(w for _p, w in found)
            if total > 0:
                return [sum(p[k] * w for p, w in found) / total for k in range(3)]
    except Exception as exc:
        warn("simulation: the middle of a constraint: %s" % exc)
    return None


def _solver_cards(
    study, model, femmesh, subs, groups=None, plain=None, case=None, owners=None, side=None
):
    """The constraints, loads and reaction outputs Fission 180 writes into CalculiX's input:
    {"model": lines before *STEP, "spc": {node: {dof: value}}, "loads": {node: [fx, fy, fz]},
    "print": the outputs, "connectors": simulation_extras' cards or None, "reactions": {set
    name: item label}, "notes": [sentences]}. side: the study type's (simulation_studies.Side), which
    may write a constraint or a load its own way; it gets "loads_by" {load label: its forces} and
    "moved" {(node, direction 0..2): the constraint that moves it}."""
    mesh = _MeshData(femmesh, groups, plain)
    rows, reactions, notes = [], {}, []
    held = set()
    directions = {}  # node -> [(constraint label, direction it holds there)]
    model_lines, print_lines, remotes, tied = [], [], [], set()
    taken = set()  # the nodes of the constraints the study's type writes
    constraint_items = [i for i in extras.holding(study, case) if not i.Suppressed]
    for index, item in enumerate(constraint_items, 1):
        if side is not None and side.takes(item):
            for sub in subs[item.Name]:
                taken.update(mesh.nodes_of(model, sub))
            continue
        own = side.rounds(item, model, subs[item.Name]) if side is not None else ()
        rest = [s for s in subs[item.Name] if s not in own]
        item_rows, nodes = _constraint_rows(item, model, mesh, rest)
        for sub in own:
            taken.update(mesh.nodes_of(model, sub))
        if not nodes and not own:
            raise SimulationError(
                tr("{item} found no mesh nodes on what it holds: make the mesh finer there.", item=item.Label)
            )
        rows += item_rows
        held.update(nodes)
        for node, _source, kind, data in item_rows:
            d = [0.0, 0.0, 0.0]
            if kind == "spc":
                d[data[0]] = 1.0
            else:
                d = list(data)
            directions.setdefault(node, []).append((item.Label, tuple(d)))
        if item_data(item)["kind"] == "remote":
            remotes.append(item)
            for node in nodes:  # (what its faces feel is its reaction, whatever way)
                directions.setdefault(node, []).extend(
                    (item.Label, axis) for axis in ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0))
                )
        name = "SFR%d" % index
        reactions[name] = item.Label
        model_lines.append("*NSET,NSET=%s" % name)
        ordered = sorted(nodes)
        for i in range(0, len(ordered), 16):
            model_lines.append(",".join(str(n) for n in ordered[i : i + 16]))
    if removes_rigid(study):
        rows += _rigid_rows(
            study, model, mesh, held | taken, extras.joined_solids(study, case, owners or [])
        )
    merged = core.node_constraints(rows)
    if merged["conflicts"]:
        pairs = sorted({(b or "?", a) for _n, a, b in merged["conflicts"]})
        for first, second in pairs:
            notes.append(
                tr("{first} and {second} ask different things of the same corner or edge: {first} wins there.", first=first, second=second)
            )
    model_lines += core.inp_equations(merged["equations"])
    blocked = {(n, dof + 1) for n, values in merged["spc"].items() for dof in values}
    blocked |= {(n, dof) for n, _terms in merged["equations"] for dof in (1, 2, 3)}
    first = max(mesh.plain.nodes) + 1 if mesh.plain is not None else 0
    sums = []  # (the extra nodes of Remotes on finely meshed faces)
    for item in remotes:
        at = first + len(sums)
        found, used, extra = _remote_equations(
            item, model, mesh, subs[item.Name], blocked | tied, at
        )
        tied |= used
        sums += extra
        if extra:
            model_lines += ["*NODE"] + ["%d,%.13g,%.13g,%.13g" % ((n,) + p) for n, p in extra]
        for terms in found:
            model_lines += xcore.equation(terms)
    connectors = extras.connector_cards(
        study, model, mesh, subs, case, directions, merged["spc"], len(sums)
    )
    if connectors is not None:
        model_lines += connectors.model_lines()
        print_lines += connectors.print_lines()
        notes += connectors.notes
    moved = {}
    for node, source, kind, data in rows:
        if kind == "spc" and data[1]:
            moved.setdefault((node, data[0]), source)
    if side is not None:
        side.hold_rounds(model, mesh)
        side.stiffen(model, mesh, subs, set(directions) | {n for n, _dof in tied})
    loads, loads_by = {}, {}
    for item in items(study, "load", case):
        kind = item_data(item)["kind"]
        if item.Suppressed or kind == "pressure":
            continue
        family = core.kind_info("load", kind).get("family")
        if family in ("global", "thermal"):
            continue  # (extras.uniform_acceleration, extras.turning_fields; simulation_studies)
        if family == "point_mass":
            forces = extras.mass_forces(study, item, case, mesh, model, subs[item.Name])
        else:
            forces = side.forces(item, model, mesh, subs[item.Name]) if side is not None else None
            if forces is None:
                forces = _load_forces(item, model, mesh, subs[item.Name])
        loads_by[item.Label] = forces
        for node, f in forces.items():
            acc = loads.setdefault(node, [0.0, 0.0, 0.0])
            for i in range(3):
                acc[i] += f[i]
    if connectors is not None:
        extras.moved_bolts(connectors, loads)
    for name in reactions:
        print_lines.append("*NODE PRINT, NSET=%s, TOTALS=ONLY" % name)
        print_lines.append("RF")
    if held:
        # every held node's force too: the reactions are worked out node by node from them
        # (simulation_core.split_reactions; the totals above are the fallback)
        model_lines.append("*NSET,NSET=%s" % HELD_SET)
        ordered = sorted(held)
        for i in range(0, len(ordered), 16):
            model_lines.append(",".join(str(n) for n in ordered[i : i + 16]))
        print_lines.append("*NODE PRINT, NSET=%s" % HELD_SET)
        print_lines.append("RF")
    return {
        "model": model_lines,
        "spc": merged["spc"],
        "loads": loads,
        "loads_by": loads_by,
        "moved": moved,
        "print": print_lines,
        "connectors": connectors,
        "reactions": reactions,
        "middles": {i.Label: _middle_of(model, subs[i.Name]) for i in constraint_items},
        "held": directions,
        "points": {n: mesh.point(n) for n in directions},
        "notes": notes,
        "tied": tied,
        "sums": sums,
        "equations": len(merged["equations"]),
    }


def _solver_env():
    """The environment CalculiX runs in: every core but one, unless told otherwise."""
    env = dict(os.environ)
    if not env.get("OMP_NUM_THREADS"):
        env["OMP_NUM_THREADS"] = str(max(1, (os.cpu_count() or 2) - 1))
    return env


def _use_spooles(path):
    """The CalculiX input at `path` with SPOOLES as its equation solver
    (simulation_core.with_spooles). False when it was not changed."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text, changed = core.with_spooles(handle.read())
        if changed:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
        return changed
    except OSError as exc:
        warn("simulation: the solver input could not be changed: %s" % exc)
        return False


def _asks_spooles(path):
    """Whether the CalculiX input at `path` names SPOOLES as its solver already."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return "SOLVER=SPOOLES" in handle.read().upper().replace(" ", "")
    except OSError:
        return False


def _inject(path, cards):
    """Put Fission 180's cards into FreeCAD's CalculiX input: the node sets and equations before
    the step, the boundaries, loads and outputs at the end of the step."""
    with open(path, encoding="utf-8", errors="replace") as handle:
        lines = handle.read().splitlines()
    step = next((i for i, line in enumerate(lines) if line.upper().startswith("*STEP")), None)
    end = max(
        (i for i, line in enumerate(lines) if line.upper().startswith("*END STEP")), default=None
    )
    if step is None or end is None:
        raise SimulationError(tr("The solver input has no step: it could not be written."))
    head = ["**", "** Fission 180: node sets and equations"] + cards["model"] + ["**"]  # no-tr
    tail = ["**", "** Fission 180: constraints, loads and reactions"] + cards["step"] + ["**"]  # no-tr
    lines = lines[:step] + head + lines[step:end] + tail + lines[end:]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


HELD_SET = "SFRHELD"  # the node set of every held node (its forces are printed node by node)


def _load_for_results():
    """On the thread that reads the results: the parts of matplotlib that FreeCAD loads with its first result object, for
    a dialog of its own (a second of the window's time). Its pyplot, which chooses a window system, stays where it was."""
    if not App.GuiUp:
        return
    try:
        import matplotlib.figure
        import matplotlib.projections
        import matplotlib.style
        import matplotlib.widgets  # noqa: F401
    except Exception as exc:
        log("matplotlib: %s" % exc)


def _held_reactions(
    inp_path, dat_path, held, project=(), steps=1, connectors=None, nodes=None
):
    """({constraint label: [fx, fy, fz]}, None): the force each constraint takes, from the
    solver's forces at the held nodes less the loads acting right at them, each node shared
    among the constraints that hold it (simulation_core.split_reactions); or (None, the reason
    it could not be worked out). steps: how many of the solver's last tables add up (a bolt's
    preload and the loads, solved apart); connectors: the bolts and rigid connectors
    (simulation_extras), whose pull at a held node the solver leaves out of the node's own
    force. Pure file work, never raises (it runs in the background)."""
    if not held:
        return {}, None
    try:
        with open(dat_path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        forces = core.node_forces_from_dat(text, HELD_SET, steps)
        if not forces:
            return None, "the solver printed no forces at the held nodes"  # no-tr (for the log)
        passed = connectors.passed if connectors is not None else ()
        through = [(node, core.node_forces_from_dat(text, name, steps)) for node, name in passed]
        wanted = set(held)
        for _node, table in through:
            wanted.update(table)
        with open(inp_path, encoding="utf-8", errors="replace") as handle:
            applied = core.inp_loads_at(handle.read(), wanted)
        for node, table in through:
            for other, force in table.items():
                own = applied.get(other, (0.0, 0.0, 0.0))
                if node in forces and other not in held:
                    forces[node] = [forces[node][k] + force[k] - own[k] for k in range(3)]
        for (node, dof), pull in extras.bolt_pulls(connectors, dat_path, steps).items():
            if node in forces:
                forces[node][dof] -= pull
        return core.split_reactions(forces, applied, held, project, nodes), None
    except Exception as exc:
        return None, str(exc) or exc.__class__.__name__


def _straighten_input(path):
    """The curved elements of a CalculiX input that turned inside out (or nearly) made
    straight-sided (core.straighten_tets): the lines of the nodes it moved are rewritten.
    Pure file work (it runs in the background thread). Returns (elements made straight,
    elements still bad)."""
    import numpy as np

    with open(path, encoding="utf-8", errors="replace") as handle:
        lines = handle.read().split("\n")
    ids, xyz, where, elements, pending = [], [], [], [], []
    section = None
    for i, line in enumerate(lines):
        if line.startswith("*"):
            upper = line.upper().replace(" ", "")
            if upper == "*NODE" or upper.startswith("*NODE,"):
                section = "node"
            elif upper.startswith("*ELEMENT,") and "TYPE=C3D10," in upper + ",":
                section, pending = "tet10", []
            else:
                section = None
            continue
        if section == "node":
            parts = line.split(",")
            if len(parts) >= 4:
                ids.append(int(parts[0]))
                xyz.append((float(parts[1]), float(parts[2]), float(parts[3])))
                where.append(i)
        elif section == "tet10":
            pending += [int(p) for p in line.split(",") if p.strip()]
            if len(pending) >= 11:  # (an element's numbers may go on over two lines)
                elements.append(pending[1:11])
                pending = []
    if not elements or not ids:
        return 0, 0
    ids_a = np.array(ids, dtype=np.int64)
    row_of = np.full(int(ids_a.max()) + 1, -1, dtype=np.int64)
    row_of[ids_a] = np.arange(len(ids_a))
    elements_a = np.array(elements, dtype=np.int64)
    if elements_a.max() >= len(row_of) or elements_a.min() < 0:
        return 0, 0  # (an element names a node that is not listed: CalculiX will say so)
    rows = row_of[elements_a]
    if (rows < 0).any():
        return 0, 0
    xyz_a = np.array(xyz, dtype=float)
    moved, straightened, left = core.straighten_tets(xyz_a, rows)
    if moved:
        for row in moved:
            x, y, z = xyz_a[row]
            lines[where[row]] = "%d, %.13e, %.13e, %.13e" % (ids[row], x, y, z)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines))
    return straightened, left


# -- the mesh: Gmsh's size fields, Netgen when Gmsh fails, statistics ------------------------------
def _size_fields(study, model, owners, subs, global_size, view=None, finer=None):
    """Gmsh .geo lines for the local mesh controls and Scale Mesh Size Per Part: a size
    field per control (the picked faces / edges / bodies get the control's size, which grows
    back to the global size at the study's adjacent size ratio), combined with Min. finer: {model
    face index: size} the study type adds."""
    opts = settings(study)["mesh"]
    ratio = float(opts["adjacent_ratio"])
    lines, finals = [], []
    n = 100  # (FreeCAD's .geo uses no fields itself without boundary layers)
    controls = [  # (size, picks, mm that keep the size before it grows: SimReach, shape_study_check)
        (
            float(core.options("mesh", "local", item_data(item)["options"])["size"]),
            subs[item.Name],
            float(getattr(item, "SimReach", 0.0)),
        )
        for item in items(study, "mesh")
        if not item.Suppressed and item.Name in subs
    ]
    for size in sorted(set((finer or {}).values())):
        controls.append((size, ["Face%d" % f for f, s in sorted(finer.items()) if s == size], 0.0))
    for size, picked, reach in controls:
        faces = [s[4:] for s in picked if s.startswith("Face")]
        edges = [s[4:] for s in picked if s.startswith("Edge")]
        solids = [s[5:] for s in picked if s.startswith("Solid")]
        if solids:
            n += 1
            lines += [
                "Field[%d] = Constant;" % n,
                "Field[%d].VIn = %r;" % (n, size),
                "Field[%d].VOut = 1e22;" % n,
                "Field[%d].VolumesList = {%s};" % (n, ", ".join(solids)),
                "Field[%d].IncludeBoundary = 1;" % n,  # no-tr
            ]
            finals.append(n)
        if faces or edges:
            n += 1
            dist = n
            lines.append("Field[%d] = Distance;" % dist)
            if faces:
                lines.append("Field[%d].SurfacesList = {%s};" % (dist, ", ".join(faces)))
            if edges:
                lines.append("Field[%d].CurvesList = {%s};" % (dist, ", ".join(edges)))
            lines.append("Field[%d].Sampling = 40;" % dist)
            n += 1
            spread = max(global_size - size, 0.0) / max(ratio - 1.0, 0.05)
            lines += [
                "Field[%d] = Threshold;" % n,
                "Field[%d].InField = %d;" % (n, dist),
                "Field[%d].SizeMin = %r;" % (n, size),
                "Field[%d].SizeMax = %r;" % (n, max(global_size, size)),
                "Field[%d].DistMin = %r;" % (n, reach),
                "Field[%d].DistMax = %r;" % (n, reach + max(spread, size)),
            ]
            finals.append(n)
    if opts["scale_per_part"]:
        for index, size in sorted(_part_sizes(study, model, owners).items()):
            n += 1
            lines += [
                "Field[%d] = Constant;" % n,
                "Field[%d].VIn = %r;" % (n, size),
                "Field[%d].VOut = 1e22;" % n,
                "Field[%d].VolumesList = {%d};" % (n, index),
                "Field[%d].IncludeBoundary = 1;" % n,  # no-tr
            ]
            finals.append(n)
    for index, size in sorted(_thin_sizes(study, model, owners).items()):
        # (a thin wall's elements: at most twice its thickness)
        n += 1
        lines += [
            "Field[%d] = Constant;" % n,
            "Field[%d].VIn = %r;" % (n, size),
            "Field[%d].VOut = 1e22;" % n,
            "Field[%d].VolumesList = {%d};" % (n, index),
            "Field[%d].IncludeBoundary = 1;" % n,  # no-tr
        ]
        finals.append(n)
    if view:
        # adaptive refinement: the sizes of the last pass's elements, smaller where the
        # result changed the most (a Gmsh post-processing view used as a size field)
        n += 1
        lines += [
            'Merge "%s";' % view,
            "Field[%d] = PostView;" % n,
            "Field[%d].ViewIndex = 0;" % n,
        ]
        finals.append(n)
    if getattr(study, "SimSpots", ""):  # (the finer check of an optimized body)
        from . import shape_study_check

        n = shape_study_check.spot_fields(study, lines, finals, n, global_size)
    if not finals:
        return []
    n += 1
    lines += [
        "Field[%d] = Min;" % n,
        "Field[%d].FieldsList = {%s};" % (n, ", ".join(str(f) for f in finals)),
        "Background Field = %d;" % n,  # no-tr
    ]
    return ["// Fission 180: local mesh controls"] + lines + [""]


def _write_size_view(path, mesh, by_node, portion):
    """A Gmsh view (.pos) of the element sizes for the next adaptive pass: every element of
    this mesh with its size at its corners, halved on the `portion` % of the elements where
    the result ({node: value}) changes the most across the element."""
    nodes = mesh.Nodes
    elements = []
    for e in mesh.Volumes:
        ids = mesh.getElementNodes(e)
        corners = ids[:4]
        pts = [nodes[n] for n in corners]
        size = sum((pts[i] - pts[j]).Length for i in range(4) for j in range(i + 1, 4)) / 6.0
        found = [by_node[n] for n in ids if n in by_node]
        change = (max(found) - min(found)) if found else 0.0
        elements.append((change, size, corners))
    count = max(1, int(round(len(elements) * portion / 100.0)))
    marked = set(
        i
        for _c, i in sorted(((c, i) for i, (c, _s, _n) in enumerate(elements)), reverse=True)[
            :count
        ]
    )
    target = {}
    for i, (_change, size, corners) in enumerate(elements):
        want = size / 2.0 if i in marked else size
        for n in corners:
            if n not in target or want < target[n]:
                target[n] = want
    with open(path, "w", encoding="utf-8") as handle:
        handle.write('View "sizes" {\n')
        for _change, _size, corners in elements:
            xyz = ",".join("%.9g,%.9g,%.9g" % (nodes[n].x, nodes[n].y, nodes[n].z) for n in corners)
            handle.write("SS(%s){%s};\n" % (xyz, ",".join("%.9g" % target[n] for n in corners)))
        handle.write("};\n")


def _write_fields(geo_path, lines):
    """Fission 180's lines into FreeCAD's Gmsh input: the size fields, and one thread (Gmsh's
    threads mesh the surfaces in a different order on every run, so the same study gave a
    slightly different mesh and different numbers each time; its 3D meshing is on one thread
    anyway)."""
    import re

    with open(geo_path, encoding="utf-8") as handle:
        text = handle.read()
    text = re.sub(r"General\.NumThreads\s*=\s*\d+;", "General.NumThreads = 1;", text)
    if lines:
        marker = "// optimize the mesh"
        if marker not in text:
            marker = "Mesh  3;"
        text = text.replace(marker, "\n".join(lines) + "\n" + marker, 1)
    with open(geo_path, "w", encoding="utf-8") as handle:
        handle.write(text)


def _gmsh_problem(output, model, owners):
    """A sentence about what Gmsh could not mesh, naming the bodies of the surfaces it
    reported (Gmsh numbers the model's faces in order)."""
    errors, numbers = core.gmsh_errors(output)
    names = []
    for number in numbers:
        if 1 <= number <= len(model.Faces):
            face = model.Faces[number - 1]
            for solid, body in zip(model.Solids, owners):
                if any(face.isSame(f) for f in solid.Faces):
                    if body.Label not in names:
                        names.append(body.Label)
                    break
    text = " ".join(errors[-2:])
    if names:
        return tr("Gmsh could not mesh some faces of {bodies} ({error}).", bodies=", ".join(names), error=text)
    return tr("Gmsh could not mesh the model ({error}).", error=text or tr("no reason given"))


NETGEN_SCRIPT = """import sys
import FreeCAD as App
import Part
import ObjectsFem

shape = Part.Shape()
shape.read({brep!r})
doc = App.newDocument("Fission180Netgen")
feature = doc.addObject("Part::Feature", "Model")
feature.Shape = shape
mesh = ObjectsFem.makeMeshNetgenLegacy(doc, "Mesh")
mesh.Shape = feature
mesh.Fineness = "UserDefined"
mesh.MaxSize = {size!r}
mesh.MinSize = {smallest!r}
mesh.GrowthRate = 0.3
mesh.NbSegsPerEdge = 1
mesh.NbSegsPerRadius = 2
mesh.SecondOrder = {second!r}
mesh.Optimize = True
doc.recompute()
femmesh = mesh.FemMesh
if femmesh.VolumeCount == 0:
    print("Fission 180 netgen: no volume elements")
    sys.exit(2)
femmesh.write({out!r})
print("Fission 180 netgen: %d nodes" % femmesh.NodeCount)
"""


def _thin_wall_note(femmesh, owners, groups, sample=2000):
    """simulation_core.thin_wall_note for the mesh: each body's wall thickness (2 V / A of
    its solid) against the median edge of its elements (Gmsh's groups say which elements are
    whose; without them, the whole mesh against all the bodies together). A sample of at most
    `sample` elements a body is measured."""
    import statistics

    solids = (groups or {}).get("Solid", {})
    per_body = {}
    for index, body in enumerate(owners, 1):
        entry = per_body.setdefault(body.Name, (body, []))
        found = solids.get(index)
        if found:
            entry[1].extend(found[0])
    if not any(elements for _b, elements in per_body.values()):
        everything = list(femmesh.Volumes)
        unique = [b for b, _e in per_body.values()]
        rows_in = [(core.both(b.Label for b in unique), unique, everything)]
    else:
        rows_in = [(b.Label, [b], elements) for b, elements in per_body.values() if elements]
    nodes = femmesh.Nodes
    rows = []
    for label, owned, elements in rows_in:
        volume = sum(mass_exact.volume(b.Shape) for b in owned)
        area = sum(mass_exact.area(b.Shape) for b in owned)
        if area <= 0 or volume <= 0:
            continue
        step = max(1, len(elements) // sample)
        sizes = []
        for e in elements[::step]:
            corners = femmesh.getElementNodes(e)[:4]
            if len(corners) < 4:
                continue
            p = [nodes[n] for n in corners]
            sizes.append(sum((p[i] - p[j]).Length for i in range(4) for j in range(i + 1, 4)) / 6)
        if sizes:
            rows.append((label, 2.0 * volume / area, statistics.median(sizes)))
    return core.thin_wall_note(rows)


def _mesh_stats(femmesh, limit):
    """{"nodes", "elements", "smallest", "largest", "worst_aspect", "over_limit", "sampled"}
    of a volume mesh (element edge lengths and aspect ratios from the corner nodes; a big
    mesh is measured on an even sample of its elements)."""
    nodes = femmesh.Nodes
    volumes = list(femmesh.Volumes)
    step = max(1, len(volumes) // 15000)
    lengths, ratios = [], []
    for e in volumes[::step]:
        corners = femmesh.getElementNodes(e)[:4]
        if len(corners) < 4:
            continue
        pts = [nodes[n] for n in corners]
        pts = [(p.x, p.y, p.z) for p in pts]
        for i in range(4):
            for j in range(i + 1, 4):
                a, b = pts[i], pts[j]
                lengths.append(
                    ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5
                )
        ratios.append(core.tetra_aspect(*pts))
    out = core.mesh_quality(lengths, ratios, limit)
    out.update({"nodes": femmesh.NodeCount, "elements": femmesh.VolumeCount, "sampled": step > 1})
    return out


# -- programs --------------------------------------------------------------------------------------
def _binary(name):
    """Path of a program FreeCAD ships (ccx, gmsh): next to FreeCAD first, then FreeCAD's FEM
    setting, then the PATH."""
    exe = name + (".exe" if os.name == "nt" else "")
    home = App.getHomePath()
    for folder in ("bin", os.path.join("Library", "bin")):
        candidate = os.path.join(home, folder, exe)
        if os.path.isfile(candidate):
            return candidate
    try:
        if name == "ccx":
            from femsolver import settings as fem_settings

            found = fem_settings.get_binary("Calculix", silent=True)
            if found and os.path.isfile(found):
                return found
    except Exception:
        pass
    found = shutil.which(exe) or shutil.which(name)
    if found:
        return found
    raise SimulationError(
        tr("Fission 180 could not find {program}, the program it uses to solve. Reinstall Fission 180.", program=name)
        if name == "ccx"
        else tr("Fission 180 could not find {program}, the program it uses to mesh. Reinstall Fission 180.", program=name)
    )


def _freecad_cmd():
    """The command-line FreeCAD (Fission 180's) next to this one, for Netgen in its own process;
    None when there is none."""
    home = App.getHomePath()
    names = ("Fission180Cmd", "fission180cmd", "FreeCADCmd", "freecadcmd")
    # (Linux / Windows: bin next to FreeCAD's home; macOS: the app bundle's Contents/MacOS)
    for folder in ("bin", "", os.path.join("..", "MacOS")):
        for name in names:
            candidate = os.path.join(home, folder, name + (".exe" if os.name == "nt" else ""))
            if os.path.isfile(candidate):
                return candidate
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


# -- solving ---------------------------------------------------------------------------------------
STAGES = ("model", "mesh", "input", "solve", "results")
# a mesh this big takes CalculiX minutes and GBs (143 000 nodes: 2 minutes on 2 threads; 300 000
# nodes: over 6 GB and 9 minutes): the solve's message says so
BIG_MESH_NODES = 150000
# The work on the document a solve does on the caller's thread is cut into turns of about this
# long (the window answers between two turns; a timer calls Job.poll), a check of the clock every
# SLICE_ITEMS nodes or elements
SLICE_SECONDS = 0.04
SLICE_ITEMS = 2000


class Job:
    """One solve of a study (or, with mesh_only, Fusion's Generate Mesh), in stages. Call
    poll() repeatedly (a timer every 100-200 ms) until done; everything that touches the
    document runs inside poll() on the caller's thread, Gmsh, Netgen and CalculiX run in a
    background thread. cancel() stops it at any stage; a failed or cancelled job leaves the
    study's last results (and its last mesh) as they were, and no temporary files.

    state: "running" | "done" | "failed" | "cancelled"; stage: one of STAGES; message: what
    it is doing (or why it failed); summary: the result summary once done (a mesh-only job:
    the mesh statistics, also in mesh_summary(study)); notes: sentences about what Fission 180
    adjusted (constraints that disagreed on a shared edge, Netgen used instead of Gmsh)."""

    def __new__(cls, study, mesh_only=False):
        # (a type with a solver of our own: its job, which has the same face, simulation_own.py)
        own = own_solver.of(study)
        if own is None:
            return super().__new__(cls)
        if mesh_only:
            raise SimulationError(own_solver.NO_MESH)
        return own.make_job(study)

    def __init__(self, study, mesh_only=False):
        self.study = study
        self.doc = study.Document
        self.mesh_only = bool(mesh_only)
        self.state = "running"
        self.stage = "model"
        self.message = tr("Preparing the model")
        self.summary = None
        self.notes = []
        self.started = time.time()
        self.work = tempfile.mkdtemp(prefix="fission180_sim_")
        self.timings = {}
        self.mesher = "gmsh"
        self.mesh_info = None
        self.passes = []  # adaptive refinement: [{"nodes", "value"}] per solve
        self._thread = None
        self._process = None
        self._output = ""
        self._returncode = None
        self._run_error = None
        self._cancel = False
        self._mesh_tools = None
        self._analysis = self._model = self._mesh = None
        self._model_shape = None
        self._owners = []
        self._materials = []  # what the elements are made of, as the input file was written
        self._subs = {}
        self._input = None
        self._reactions = {}
        self._meant = {}  # load case -> what was asked (simulation_balance.meant)
        self._balance = {}  # load case -> whether the constraints took it
        self._held_points, self._held_moments, self._held_middles = {}, {}, {}
        self._held = {}  # held node -> [(constraint label, direction it holds)]
        self._held_forces = None  # constraint label -> its reaction (node by node)
        self._held_inside = 0.0  # N: every held node's force added up, whichever way it points
        self._held_error = None
        self._netgen_out = None
        self._gmsh_problem = None
        self._straight = False  # mesh again with straight-sided elements (bad curved ones)
        self._spooles = False  # CalculiX's SPOOLES solver asked for (after a stop without reason)
        self._solve_attempts = 1  # this pass's solves so far (simulation_core.solve_again)
        self._solve_env = None  # the environment CalculiX ran in (a second try uses it again)
        self._curved = None  # (made straight, still bad, error) of the check before a solve
        self._curved_text = None  # its note
        self._fingerprints = None  # (signature, mesh signature) when the solve started
        self._mesh_scale = 1.0  # smaller elements (0.5, 0.25) after Gmsh's mesh crossed itself
        self.round_scale = 1.0  # smaller elements on round Sliding faces that came out too coarse
        self.round_notes = []  # the notes on them (simulation_meeting)
        self._round_smaller, self._round_tries = 1.0, 0
        self._quality_text = None  # the note on stretched mesh elements
        self._thin_text = None  # the note on walls much thinner than the elements
        self._checked = False  # the pre-check passed (the model is built on the next turn)
        self._getter = None  # FreeCAD's mesh tables for the input (made a turn earlier)
        self._made = set()  # (document name, run name) of the runs this job made
        self._solid_nodes = {}  # model solid index -> its mesh nodes (from Gmsh's groups)
        self._groups = {}  # Gmsh's groups: model faces / edges / solids -> elements, nodes
        self._previous_run = None  # adaptive refinement: the last pass's run, until the next
        self._pos = None  # adaptive refinement: the element sizes Gmsh meshes to next
        self._plain = None  # the mesh as plain Python (simulation_io), read in the background
        self._plain_info = None  # (statistics, thin wall rows) worked out with it
        self._slices = None  # work on the document cut into short turns (a generator)
        self._arrays = None  # the results worked out in the background (simulation_io)
        self._contact_info = []  # the contacts other than Bonded (simulation_io.split_contacts)
        self._offset = []  # Offset Bonded across a gap (_offset_plan)
        self._glue_at_supports = False  # (Offset Bonded faces that meet a held one)
        self._equation_nodes = set()  # nodes in a Sliding contact's equations
        self._connectors = None  # this load case's connectors (simulation_extras)
        self._parts = 1  # the solve's steps whose results add up (2: a bolt's preload apart)
        self._bolts_now = {}  # bolt label -> what it carries, of the load case just solved
        self._case_bolts = {}
        # load cases: solved one after the other on the same mesh ([ids], which one now,
        # {id: (result object, reactions, arrays)} of the ones done)
        self._cases = [c["id"] for c in load_cases(study)] if not mesh_only else [FIRST_CASE]
        self._case_index = 0
        self._case_results = {}
        self._prints = None  # the 3D-printed bodies (simulation_print.Prints)
        self._print_densities = {}  # body name -> kg/m3 of the ones just meshed
        self.finishing = None  # the load case whose summary is being made (_results_finish_all)
        self._side = None  # where the study's type parts from Static Stress (simulation_studies)
        self.turns = []  # (seconds, stage) of the longest turns on the caller's thread
        self.slice_step = None  # where the work cut into turns is (tests stop it there)
        # the study's bodies as the job starts: one deleted while it runs stops it with a
        # sentence (before a turn touches the gone body), whoever calls poll()
        try:
            self._bodies = [(b, b.Label) for b in study_bodies(study)]
        except Exception:
            self._bodies = []
        self._gone_text = None

    # -- public
    def poll(self):
        """Advance as far as possible without waiting. Returns the state."""
        if self.state != "running":
            return self.state
        if self._gone_text is None and not self._cancel:
            # (a caller that cancelled first, as the Solve dialog does on seeing the body
            # gone, gets its "cancelled")
            self._gone_text = self._gone()
            if self._gone_text:
                self.cancel()
        try:
            if self._thread is not None:
                if self._thread.is_alive():
                    if self._side is not None and self.stage == "solve":
                        self._side.watch()
                    return self.state
                self._thread = None
                if self._cancel:
                    return self._stop(*self._stopped())
                _close_open_transaction(self.doc)  # (what a turn changes is no undo step)
                self._after_background()
                return self.state
            if self._cancel:
                return self._stop(*self._stopped())
            _close_open_transaction(self.doc)
            started = time.perf_counter()
            if self._slices is not None:
                self._run_slices()
            else:
                getattr(self, "_stage_" + self.stage)()
            self._turn(time.perf_counter() - started)
        except SimulationError as exc:
            return self._stop("failed", self._disk_full() or str(exc))
        except Exception as exc:
            warn("simulation: %s" % exc)
            return self._stop("failed", self._disk_full() or tr("The solve failed: {error}", error=str(exc)))
        return self.state

    def _disk_full(self):
        """The sentence for a disk without room for the solve's files, "" while there is some."""
        try:
            free = shutil.disk_usage(self.work).free
        except Exception:
            return ""
        if free >= core.DISK_LEFT:
            return ""
        return core.DISK_FULL % (os.path.splitdrive(self.work)[0] or os.path.dirname(self.work))

    def wait(self, timeout=None, idle=None):
        """Run to the end on this thread (scripts, tests, the AI). idle(): called between the
        turns while the background thread works (the AI's solve keeps the window painted
        with it)."""
        end = None if timeout is None else time.time() + timeout
        while self.poll() == "running":
            if end is not None and time.time() > end:
                self.cancel()
                self.poll()
                return self._stop("failed", tr("The solve took longer than {seconds} s.", seconds="%d" % timeout))
            if idle is not None:
                try:
                    idle()
                except Exception:
                    pass
            if self._thread is not None:
                self._thread.join(0.05)
        return self.state

    def _turn(self, seconds):
        """Remember the longest turns on the caller's thread (the window waits for each)."""
        self.turns.append((round(seconds, 4), self.stage))
        self.turns.sort(reverse=True)
        del self.turns[8:]

    def _run_slices(self):
        """The next short piece of the work cut into turns: steps of the generator until
        SLICE_SECONDS have passed (the window answers between two turns)."""
        end = time.perf_counter() + SLICE_SECONDS
        while True:
            try:
                next(self._slices)
            except StopIteration:
                self._slices = None
                return
            if self._cancel or self.state != "running" or time.perf_counter() >= end:
                return

    def _cancelled(self):
        return self._cancel

    def _gone(self):
        """A sentence when the study or one of its bodies was deleted (or its design closed)
        since the job started, else None."""
        try:
            if not bodies.alive(self.study):
                return (
                    tr("The study was deleted (or its design closed) while it solved: the solve "
                    "stopped.")
                )
            names = [label for body, label in self._bodies if not bodies.alive(body)]
        except Exception:
            return None
        if not names:
            return None
        return (
            trn("{bodies} was deleted while it solved: the solve stopped. Solve again for the design as it "
            "is now.", "{bodies} were deleted while it solved: the solve stopped. Solve again for the design as it "
            "is now.", len(names), bodies=", ".join(names))
        )

    def _stopped(self):
        """(state, message) of a job stopped on the way: a deleted body's sentence, or a
        cancel."""
        if self._gone_text:
            return "failed", self._gone_text
        return "cancelled", tr("Cancelled.")

    def stop_early(self):
        """Stop the solver but keep the moments it has solved. False when there is nothing to keep: then
        cancel() is what stops the job."""
        process = self._process
        if self._cancel or self.state != "running" or self.stage != "solve" or process is None:
            return False
        if self._side is None or len(self._cases) > 1 or not self._side.stop_early():
            return False
        self.message = tr("Reading what it solved so far")
        try:
            process.kill()
        except Exception:
            pass  # (it ended by itself just now)
        return True

    def cancel(self):
        self._cancel = True
        process = self._process
        if process is not None:
            try:
                process.kill()
            except Exception:
                pass

    @property
    def progress(self):
        """0..1, by stage."""
        if self.state == "done":
            return 1.0
        stages = STAGES[:2] if self.mesh_only else STAGES
        index = stages.index(self.stage) if self.stage in stages else 0
        return index / float(len(stages))

    @property
    def elapsed(self):
        return time.time() - self.started

    # -- stages (main thread)
    def _stage_model(self):
        _close_open_transaction(self.doc)
        if self._checked:
            return self._build_model()
        try:
            left = _orphans(self.doc)
            if left:
                _remove_objects(self.doc, list(reversed(left)))
                log("simulation: removed %d objects of an unfinished solve" % len(left))
        except Exception as exc:
            warn("simulation: tidying up: %s" % exc)
        try:
            repaired = repair_picks(self.study)
        except Exception as exc:
            warn("simulation: finding picks again: %s" % exc)
            repaired = []
        if repaired:
            self.notes.append(
                tr("The design changed, so Fission 180 found again the faces of {items} by their shape.", items=", ".join(repaired))
            )
        try:
            refresh_signatures(self.study)
        except Exception as exc:
            warn("simulation: remembering picks: %s" % exc)
        if self._fingerprints is None:
            # what the results and the mesh are of: the study as the solve starts (a design
            # changed while it runs leaves them out of date)
            self._fingerprints = (signature(self.study), mesh_signature(self.study))
        checks = precheck(self.study, "every")
        if self.mesh_only:
            errors = [
                text
                for level, text in checks
                if level == "error"
                and ("no solid body" in text or "lost what" in text or "The mesh would" in text)
            ]
        else:
            errors = [text for level, text in checks if level == "error"]
        if errors:
            raise SimulationError(tjoin(" ", errors))
        # the model is built on the next turn (the window gets a moment between the two; a
        # further pass of the same solve starts there)
        self._checked = True
        self._side = studies_side.side_of(self)

    def _build_model(self):
        self._slices = self._model_slices()
        self._run_slices()

    def _model_slices(self):
        """(turns on the caller's thread) the model, the run's objects, Gmsh started."""
        t = time.time()
        shape, self._owners = build_model(self.study)
        self._model_shape = shape
        yield
        self._analysis, self._model, self._mesh, self._subs = _make_run(
            self.study, shape, self._owners, self.mesh_only, self._straight
        )
        made = (self.doc.Name, self._analysis.Name)
        self._made.add(made)
        _LIVE_RUNS.add(made)
        self.timings["model"] = time.time() - t
        yield
        self.stage, self.message = "mesh", tr("Meshing")
        self._start_mesh()

    def _start_mesh(self):
        from femmesh.gmshtools import GmshTools

        # (Gmsh first every time: a mesh made again after a failed solve tries Gmsh again)
        self.mesher, self._netgen_out = "gmsh", None
        self._plain = self._plain_info = None  # (read again from the new mesh)
        if self._mesh_scale != 1.0:  # (smaller elements after Gmsh's mesh crossed itself)
            size, smallest = _mesh_sizes(self.study, self._model_shape, self._owners)
            self._mesh.CharacteristicLengthMax = "%r mm" % (size * self._mesh_scale)
            self._mesh.CharacteristicLengthMin = "%r mm" % (smallest * self._mesh_scale)
            if "MeshSizeFromCurvature" in self._mesh.PropertiesList:
                turn = max(float(settings(self.study)["mesh"]["max_turn"]), 5.0)
                self._mesh.MeshSizeFromCurvature = int(round(360.0 / turn / self._mesh_scale))
        finer = self._side.finer() if self._side is not None else {}
        if finer:
            smallest = _mesh_sizes(self.study, self._model_shape, self._owners)[1]
            smallest = min([smallest] + [size / 2.0 for size in finer.values()])
            self._mesh.CharacteristicLengthMin = "%r mm" % (smallest * self._mesh_scale)
        tools = GmshTools(self._mesh)
        # GmshTools.prepare() without get_gmsh_command(): that one only looks on the PATH and
        # reports an error when Gmsh is elsewhere (next to Fission 180 on Windows)
        tools.load_properties()
        tools.update_mesh_data()
        tools.get_tmp_file_paths(self.work, True)
        tools.gmsh_bin = _binary("gmsh")
        tools.error = False
        tools.write_part_file()
        tools.write_geo()
        size = _global_size(self.study, self._model_shape) * self._mesh_scale
        _write_fields(
            tools.temp_file_geo,
            _size_fields(
                self.study, self._model_shape, self._owners, self._subs, size, self._pos, finer
            ),
        )
        self._mesh_tools = tools
        self._background([tools.gmsh_bin, "-", tools.temp_file_geo], "mesh")

    def _start_netgen(self):
        """Gmsh could not mesh: Netgen (FreeCAD's) in a FreeCAD of its own, in the
        background, on the same model."""
        cmd = _freecad_cmd()
        if cmd is None:
            raise SimulationError(tjoin(" ", [self._gmsh_problem, MESH_ADVICE]))
        self._plain = self._plain_info = None
        tools = self._mesh_tools
        opts = settings(self.study)["mesh"]
        size, smallest = _mesh_sizes(self.study, self._model_shape, self._owners)
        script = os.path.join(self.work, "netgen_mesh.py")
        self._netgen_out = os.path.join(self.work, "netgen_mesh.unv")
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(
                NETGEN_SCRIPT.format(
                    brep=tools.temp_file_geometry,
                    size=float(size) * self._mesh_scale,
                    smallest=float(smallest) * self._mesh_scale,
                    second=opts["order"] == "parabolic",
                    out=self._netgen_out,
                )
            )
        self.mesher = "netgen"
        self.message = tr("Meshing again with Netgen")
        log("simulation: %s Trying Netgen." % self._gmsh_problem)
        self._background([cmd, script], "mesh")

    def _after_background(self):
        full = self._disk_full()
        if full:  # (Gmsh and CalculiX say nothing of it: their files just end somewhere)
            raise SimulationError(full)
        if self._run_error:
            raise SimulationError(self._run_error)
        if self.stage == "mesh":
            self._after_mesh()
        elif self.stage == "solve":
            self._start_read()
        elif self.stage == "results":
            self._stage_results()

    def _solve_again_with_spooles(self):
        """CalculiX stopped without a result and without saying why (on Windows its ccx.exe
        stops like that now and then, exit 0xC0000005, on an input it solves the next time):
        the same input once more with SPOOLES, the solver Fission 180's accuracy tests run
        with, up to simulation_core.solve_attempts solves in all. False when the input
        could not be made to ask for SPOOLES (the failure then stands)."""
        self._spooles = True
        self._solve_attempts += 1
        path = os.path.join(self.work, self._input + ".inp")
        if not _use_spooles(path) and not _asks_spooles(path):
            return False
        lines = [line.strip() for line in (self._output or "").splitlines() if line.strip()]
        log(
            "simulation: CalculiX stopped without a reason (exit code %s; it last said: %s); "
            "solving again with its SPOOLES solver (solve %d of at most %d)"
            % (
                self._returncode,
                " | ".join(lines[-12:]),
                self._solve_attempts,
                core.solve_attempts(self._returncode),
            )
        )
        for ext in (".frd", ".dat", ".sta", ".cvg"):
            try:
                os.remove(os.path.join(self.work, self._input + ext))
            except OSError:
                pass
        self.stage, self.message = "solve", tr("Solving again with CalculiX's SPOOLES solver")
        self._background([_binary("ccx"), "-i", self._input], "solve", env=self._solve_env)
        return True

    def _start_read(self):
        """The solver's result file read (parsed) in the background: the slow part of
        reading results (tens of MB for a big mesh), done without the document."""
        if self._side is not None and self._side.solved():
            return
        self.stage, self.message = "results", tr("Reading the results")
        self._curved_note()
        frd = os.path.join(self.work, self._input + ".frd")
        if self._returncode not in (0, None) or not os.path.isfile(frd) or not os.path.getsize(frd):
            self._arrays = None
            self._stage_results()
            return
        from feminout import importCcxFrdResults as frd_module

        inp = os.path.join(self.work, self._input + ".inp")
        dat = os.path.join(self.work, self._input + ".dat")
        held = dict(self._held)
        project = set(self._equation_nodes)
        # (a tightened bolt without contacts that open: the preload and the loads solved apart
        # and added up; the last tables and result sets are theirs)
        steps = self._parts
        connectors = self._connectors

        def work():
            quiet, real = _Quiet(), frd_module.Console
            frd_module.Console = quiet  # (no printing from this thread)
            try:
                data = frd_module.read_frd_result(frd)
            finally:
                frd_module.Console = real
            nodes = {}
            self._held_forces, self._held_error = _held_reactions(
                inp, dat, held, project, steps, connectors, nodes
            )
            self._held_moments = core.reaction_moments(nodes, self._held_points, self._held_middles)
            self._held_inside = sum(
                sum(c * c for c in force) ** 0.5
                for forces in nodes.values()
                for force in forces.values()
            )
            self._bolts_now = extras.read_bolts(connectors, dat, steps)
            _load_for_results()
            sets = sio.last_sets(data)
            if steps > 1:
                sets = [sio.add_sets((data.get("Results") or [])[-steps:])]
            if data.get("Nodes") and sets:
                # (the numbers of every node with numpy, here: the window's turns only make
                # FreeCAD's objects from them)
                self._arrays = sio.result_arrays(data, sets[-1], self._cancelled_check)
                if any(isinstance(m, sio.Soft) for m in self._materials):
                    sio.leave_out_inside(self._arrays, self._plain, self._materials)
                contact = sio.read_contact(frd)
                if contact and self._plain is not None:
                    contact = sio.contact_corners(contact, self._plain.volumes)
                if contact:
                    points = {n: tuple(p) for n, p in data["Nodes"].items()}
                    self._arrays["contact_pressure"] = sio.contact_array(
                        contact, self._arrays["old_node_ids"], points
                    )

        self._background_call(work, "results")

    def _curved_note(self):
        """The note of the check of the curved elements that ran before the solver (the
        last solve's only, with adaptive refinement)."""
        done, self._curved = self._curved, None
        if not done:
            return
        straightened, _left, error = done
        if error:
            warn("simulation: checking the curved mesh elements: %s" % error)
        if self._curved_text in self.notes:
            self.notes.remove(self._curved_text)
        self._curved_text = None
        if straightened:
            self._curved_text = (
                trn("Fission 180 made {n} curved mesh element straight-sided: at tight curves it "
                "would have turned inside out.", "Fission 180 made {n} curved mesh elements straight-sided: at tight curves they "
                "would have turned inside out.", straightened)
            )
            self.notes.append(self._curved_text)

    def _after_mesh(self):
        if self._plain is None:
            return self._read_mesh()
        if self._round_smaller < 1.0 and self.mesher == "gmsh" and self._round_tries < meets.TRIES:
            self._round_tries += 1
            self.round_scale *= self._round_smaller
            self._round_smaller = 1.0
            self.message = tr("Meshing again with smaller elements on a round face")
            self._start_mesh()
            return
        self._slices = self._mesh_slices()

    def _read_mesh(self):
        """The mesher finished: its file is read (and measured) in the background thread."""
        if self.mesher == "gmsh":
            tools = self._mesh_tools
            made = os.path.isfile(tools.temp_file_mesh) and os.path.getsize(tools.temp_file_mesh)
            failed = not made or any(
                line.lstrip().startswith("Error") for line in self._output.splitlines()
            )
            if failed:
                if self._mesh_scale > 0.3 and core.mesh_crossed_itself(self._output):
                    # the surface mesh crossed itself (a wall thinner than the elements, a
                    # small gap): elements half as big, at most twice, before Netgen
                    self._mesh_scale *= 0.5
                    self.message = tr("Meshing again with smaller elements")
                    self._start_mesh()
                    return
                self._gmsh_problem = _gmsh_problem(self._output, self._model_shape, self._owners)
                self._start_netgen()
                return
            path = tools.temp_file_mesh
        else:
            if not (self._netgen_out and os.path.isfile(self._netgen_out)):
                raise SimulationError(
                    tjoin(" ", [
                        self._gmsh_problem or tr("The mesh could not be made."),
                        tr("Netgen could not mesh it either."),
                        MESH_ADVICE,
                    ])
                )
            path = self._netgen_out
        limit = float(settings(self.study)["mesh"]["aspect_ratio"])
        walls = _wall_rows(self._owners, self.study)
        pairs, face_solids = (
            ([], {})
            if self.mesh_only
            else _contact_plan(self.study, self._model_shape, self._owners)
        )
        if self._side is not None:
            pairs = self._side.contact_pairs(pairs)
        rounds = self._side.round_faces(pairs) if self._side is not None else []
        self._offset = (
            [] if self.mesh_only else _offset_plan(self.study, self._model_shape, self._owners)
        )
        self.message = tr("Reading the mesh")
        prints = printing.Prints(self.study, () if self.mesh_only else self._owners)

        def work():
            t = time.time()
            plain = sio.read_unv(path, self._cancelled_check)
            self.timings["mesh_read"] = time.time() - t
            self._round_smaller = self._side.fitted(plain, rounds) if rounds else 1.0
            self._contact_info = []
            if pairs:
                if plain.groups.get("Solid"):
                    self._contact_info = sio.split_contacts(plain, pairs, face_solids)
                else:
                    self._contact_info = None  # (Netgen's mesh: no groups to cut it apart by)
            t = time.time()
            stats = sio.mesh_stats(plain, limit)
            thin = sio.thin_wall_rows(plain, walls)
            self.timings["mesh_stats"] = time.time() - t
            self._plain_info = (stats, thin)
            t = time.time()
            prints.shares(plain)
            if prints:
                self._print_densities = prints.densities(sio.volume_sizes(plain))
                self.timings["prints"] = time.time() - t
            old = self._prints.notes() if self._prints else []  # (the last mesh's)
            self._prints = prints
            self.notes[:] = [n for n in self.notes if n not in old] + prints.notes()
            self._plain = plain

        self._background_call(work, "mesh", tr("Could not read the mesh"))

    def _cancelled_check(self):
        return self._cancel

    def _mesh_slices(self):
        """(turns on the caller's thread) FreeCAD's mesh object made from the mesh read in
        the background, a slice at a time, then the notes on the mesh."""
        import Fem

        plain = self._plain
        if not plain.volumes:
            raise SimulationError(
                tjoin(" ", [
                    tr("The mesh has no solid elements: the model may not be a closed solid."), MESH_ADVICE
                ])
            )
        t = time.time()
        femmesh = Fem.FemMesh()
        for k, (node, (x, y, z)) in enumerate(plain.nodes.items()):
            femmesh.addNode(x, y, z, node)
            if not k % SLICE_ITEMS:
                yield
        for k, (element, nodes) in enumerate(plain.smesh.items()):
            femmesh.addVolume(list(nodes), element)
            if not k % SLICE_ITEMS:
                yield
        yield
        self._mesh.FemMesh = femmesh
        self.timings["mesh_object"] = time.time() - t
        yield
        if self.mesher == "gmsh":
            if self._mesh_scale < 1.0:
                note = (
                    tr("Gmsh could not mesh at the study's element size (its surface mesh crossed "
                    "itself: a wall thinner than the elements, or a small gap), so Fission 180 "
                    "made the elements {factor} times smaller.", factor=int(round(1.0 / self._mesh_scale)))
                )
                if note not in self.notes:
                    self.notes.append(note)
        else:
            note = tr("Gmsh could not mesh the model, so Netgen made the mesh ({error}).",
                      error=self._gmsh_problem or "")
            if note not in self.notes:
                self.notes.append(note)
        self._groups = plain.groups
        solids = self._groups.get("Solid", {})
        self._solid_nodes = {}
        if len(solids) == len(self._model_shape.Solids):
            self._solid_nodes = {i: list(nodes) for i, (_elements, nodes) in solids.items()}
        limit = float(settings(self.study)["mesh"]["aspect_ratio"])
        stats, thin_rows = self._plain_info
        self.mesh_info = dict(stats)
        self.mesh_info.update(
            {
                "mesher": self.mesher,
                "size": _global_size(self.study, self._model_shape) * self._mesh_scale,
                "order": settings(self.study)["mesh"]["order"],
                "signature": (
                    self._fingerprints[1] if self._fingerprints else mesh_signature(self.study)
                ),
                "made": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
        quality = core.mesh_quality_note(self.mesh_info, limit)
        if self._quality_text in self.notes:  # (the last mesh's only, with adaptive passes)
            self.notes.remove(self._quality_text)
        self._quality_text = quality
        if quality:
            self.notes.append(quality)
        thin = core.thin_wall_note(thin_rows)
        if self._thin_text in self.notes:
            self.notes.remove(self._thin_text)
        self._thin_text = thin
        if thin:
            self.notes.append(thin)
        if self.mesh_only:
            _close_open_transaction(self.doc)
            _remove_run(self.study, "SimMeshRun")
            self.study.SimMeshRun = self._analysis
            _save(self.study, MESH_PROP, self.mesh_info)
            apply_keep_results(self.study)
            _untouch(self.study)
            self.summary = dict(self.mesh_info)
            self._analysis = None  # (kept)
            self._stop("done", tr("Done"))
            return
        # (the input is written on the next turn: the window gets a moment between the two)
        self.stage, self.message = "input", tr("Writing the solver input")

    def _stage_input(self):
        if self._slices is None and self.stage == "input":
            own = self._side.input_slices() if self._side is not None else None
            self._slices = own if own is not None else self._input_slices()

    def _input_slices(self):
        """(turns on the caller's thread) what the solver input needs from the design: the
        constraints' and loads' cards, the materials, the pressures, gravity; the file itself
        is written in the background thread, before CalculiX starts there."""
        t = time.time()
        self.slice_step = "input: cards"  # no-tr
        plain = self._plain
        groups = plain.groups
        case = self._cases[self._case_index]
        cards = _solver_cards(
            self.study,
            self._model_shape,
            self._mesh.FemMesh,
            self._subs,
            groups,
            plain=plain,
            case=case,
            owners=self._owners,
            side=self._side,
        )
        connectors = self._connectors = cards["connectors"]
        if self._side is not None:
            self._side.cards(cards)
        yield
        materials = _input_materials(
            self.study, self._owners, self._model_shape, plain, self._mesh, self._prints
        )
        self._materials = materials
        yield
        pressures = _input_pressures(
            self.study, self._model_shape, self._subs, plain, self._mesh, case
        )
        yield
        opts = settings(self.study)
        gravity = None
        push = extras.uniform_acceleration(self.study, case)  # (gravity, linear global loads)
        size = math.sqrt(sum(c * c for c in push)) if push else 0.0
        if size > 0:
            gravity = (size, tuple(c / size for c in push))
        turning = extras.turning_fields(self.study, case)
        extra = {
            "model": "\n".join(
                ["**", "** Fission 180: node sets and equations"] + cards["model"] + ["**"]  # no-tr
            )
            + "\n",
            "spc": cards["spc"],
            "print": "\n".join(cards["print"] + ["**"]) + "\n",
            "printed": self._prints,
        }
        self._equation_nodes = set(connectors.mesh_nodes) if connectors is not None else set()
        self._equation_nodes |= {n for n, _dof in cards["tied"]}
        taken = set(connectors.used) if connectors is not None else set()
        taken |= cards["tied"]
        # (nodes of a face that moves as one stiff piece: no other equation may work one out)
        stiff = {n: [("", (1.0, 1.0, 1.0))] for n in cards.get("stiff") or ()}
        tied_down = {**cards.get("held", {}), **stiff}
        if self._contact_info is None and self._case_index == 0:
            self.notes.append(
                tr("Netgen made the mesh, so Fission 180 could not tell the bodies' elements apart: "
                "every contact was solved as Bonded.")
            )
        elif self._contact_info:
            youngs = max(m[1] for m in materials)
            penalty = core.contact_penalty(youngs, self.mesh_info.get("size") or 1.0)
            follows = self._side is not None and self._side.bends
            found = self._contact_info
            if follows:
                found = self._side.reaching(found, cards)
            lines, nonlinear = sio.contact_cards(
                found, penalty, tied_down, self._equation_nodes, taken, bends=follows
            )
            extra["model"] += "\n".join(lines) + "\n"
            extra["nonlinear"] = nonlinear
            if nonlinear:
                extra["static"] = "1.0,1.0,%g,1.0" % core.CONTACT_MIN_STEP
            if nonlinear:
                # (contact pressure: Fusion's Contact Pressure result)
                extra["contact_output"] = "*CONTACT FILE\nCDIS, CSTR\n"
            yield
        if self._offset:
            if not plain.groups.get("Face"):
                if self._case_index == 0:
                    self.notes.append(
                        tr("Netgen made the mesh, so Fission 180 could not find the faces to glue "
                        "across a gap: Offset Bonded was left out.")
                    )
            else:
                glued_to = set()
                lines, counts = sio.tie_cards(
                    plain, self._offset, tied_down, self._equation_nodes, glued_to
                )
                self._equation_nodes |= glued_to
                self._glue_at_supports = bool(glued_to & set(cards.get("held", {})))
                if self._glue_at_supports and simulation_balance.GLUE_NOTE not in self.notes:
                    self.notes.append(simulation_balance.GLUE_NOTE)
                extra["model"] += "\n".join(lines) + "\n"
                for label, count in counts:
                    if not count and self._case_index == 0:
                        self.notes.append(
                            tr("Offset Bonded {bodies}: no faces within the search distance were "
                            "found to glue.", bodies=label)
                        )
            yield
        if connectors is not None:
            extra["held_extra"] = connectors.boundary
            extra["preload"] = connectors.preload
            extra["tightened"] = connectors.tightened
        self._parts = 2 if extra.get("preload") and not extra.get("nonlinear") else 1
        self._reactions = cards["reactions"]
        self._held = cards.get("held", {})
        self._held_points = cards.get("points", {})
        self._held_middles = cards.get("middles", {})
        self._held_moments = {}
        try:
            self._meant[case] = simulation_balance.meant(self.study, case, self._print_densities)
        except Exception as exc:  # (the solve goes on: only the check is missing)
            self._meant[case] = None
            warn("simulation: what was asked could not be added up: %s" % exc)
        many = len(self._cases) > 1
        for note in cards["notes"]:
            if many:
                note = tfmt("{case}: {note}", case=case_label(self.study, case), note=note)
            if note not in self.notes:
                self.notes.append(note)
        self._input = "SimMesh" if self._case_index == 0 else "SimMesh%d" % (self._case_index + 1)
        path = os.path.join(self.work, self._input + ".inp")
        self.timings["input"] = self.timings.get("input", 0.0) + time.time() - t
        nodes = plain.node_count
        self.stage = "solve"
        self.message = self._solving_text(
            "{:,}".format(nodes).replace(",", " "), bool(extra.get("nonlinear")), case if many else None
        )
        if nodes > BIG_MESH_NODES:
            self.message = tfmt(
                "{what}: {note}",
                what=self.message,
                note=tr("a big mesh, it can take several minutes and some GB of memory (a larger "
                        "element size solves faster)"),
            )
        self._solve_attempts = 1
        env = self._solve_env = _solver_env()
        mesh_opts = opts["mesh"]
        self._curved = None
        check = mesh_opts["order"] == "parabolic" and mesh_opts["curved"] and not self._straight
        spooles = self._spooles
        side = self._side

        def before():
            # (background thread) the input written, curved elements turned inside out made
            # straight-sided
            t = time.time()
            if check and side is not None:
                side.straighten()
            faces = [
                (
                    label,
                    value,
                    sio.element_faces(plain, elements) if elements is not None else found,
                )
                for label, value, elements, found in pressures
            ]
            loads = {n: list(f) for n, f in cards["loads"].items()}
            if turning:
                # (the force of a part turning about an axis at every node)
                density = {}
                for _name, _youngs, _poisson, rho, elements in materials:
                    for e in plain.volumes if elements is None else elements:
                        density[e] = rho * 1e-12  # (kg/m3 -> t/mm3)
                pulled = xcore.field_forces(
                    plain.nodes,
                    plain.volumes,
                    density,
                    xcore.add_fields(turning),
                    cancelled=self._cancelled,
                )
                for node, f in pulled.items():
                    acc = loads.setdefault(node, [0.0, 0.0, 0.0])
                    for k in range(3):
                        acc[k] += f[k]
            extra["loads"] = loads
            if side is not None:
                side.write(path, plain, materials, faces, gravity, extra)
            else:
                sio.write_input(
                    path, plain, materials, faces, gravity, extra, self._cancelled_check
                )
            if spooles:  # (adaptive refinement's later passes: as the pass that needed it)
                _use_spooles(path)
            self.timings["input_write"] = time.time() - t
            if check and side is None:
                try:
                    self._curved = _straighten_input(path) + (None,)
                except Exception as exc:
                    self._curved = (0, 0, str(exc))

        self._background([_binary("ccx"), "-i", self._input], "solve", env=env, before=before)

    def _stage_results(self):
        t = time.time()
        if self._side is not None and self._side.ready:
            self._slices = self._side.slices()
            return
        if self._side is not None and self._side.goes_on():
            return
        frd = os.path.join(self.work, self._input + ".frd")
        if self._returncode not in (0, None) or not os.path.isfile(frd) or not os.path.getsize(frd):
            if self._mesh_again_straight():
                return
            if core.solve_again(self._solve_attempts, self._output, self._returncode):
                if self._solve_again_with_spooles():
                    return
            raise SimulationError(_solver_failure(self._output, self._returncode))
        if self._arrays is None:
            raise SimulationError(_solver_failure(self._output))
        if self._side is not None and self._side.static_done():
            return
        self.timings["results"] = time.time() - t
        self._slices = self._results_slices()

    def _mesh_again_straight(self):
        """The solver met a curved element turned inside out all the same: the mesh is made once
        more with straight sides, and the study solved from the start. False when that is not
        why it stopped, or was tried."""
        if (
            "jacobian" not in (self._output or "").lower()
            or self._straight
            or settings(self.study)["mesh"]["order"] != "parabolic"
        ):
            return False
        self._straight = True
        if self._curved_text in self.notes:
            self.notes.remove(self._curved_text)
        self.notes.append(
            tr("Some curved mesh elements turned inside out, so Fission 180 made the mesh "
            "again with straight-sided elements.")
        )
        _remove_objects(self.doc, list(reversed(_run_members(self._analysis))))
        self._analysis = None
        self._case_index, self._case_results = 0, {}  # (every load case again)
        self._side = studies_side.side_of(self)  # (its first solve again)
        self.stage, self.message = "model", tr("Meshing again with straight-sided elements")
        return True

    def _results_slices(self):
        """(turns on the caller's thread) FreeCAD's result object and its mesh made from the
        numbers worked out in the background (simulation_io.result_arrays), a slice at a time:
        the same objects and values FreeCAD's import made (renumbered without gaps, as its
        compact_result did)."""
        import Fem
        import ObjectsFem

        t = time.time()
        a, self._arrays = self._arrays, None
        self.slice_step = "results: mesh"  # no-tr
        mesh = Fem.FemMesh()
        for k, (node, x, y, z) in enumerate(a["nodes"]):
            mesh.addNode(x, y, z, node)
            if not k % SLICE_ITEMS:
                yield
        for k, nodes in enumerate(a["volumes"], 1):
            mesh.addVolume(list(nodes), k)
            if not k % SLICE_ITEMS:
                yield
        yield
        _close_open_transaction(self.doc)
        result = ObjectsFem.makeResultMechanical(self.doc, "SimResults")
        mesh_obj = ObjectsFem.makeMeshResult(self.doc, "SimResults_Mesh")
        made = [result, mesh_obj]
        self.slice_step = "results: objects"  # no-tr
        try:
            for obj in made:
                bodies.mark(obj, HELPER)  # (the result mesh: not in the analysis' group)
                bodies.hide_from_timeline(obj)
                _hide(obj)
            yield
            mesh_obj.FemMesh = mesh
            yield
            result.Mesh = mesh_obj
            vectors = []
            for k, (x, y, z) in enumerate(a["displacement"].tolist()):
                vectors.append(App.Vector(x, y, z))
                if not k % SLICE_ITEMS:
                    yield
            values = [
                ("NodeNumbers", a["node_numbers"]),
                ("DisplacementVectors", vectors),
            ]
            for k, name in enumerate(("XX", "YY", "ZZ", "XY", "XZ", "YZ")):
                values.append(("NodeStress" + name, a["stress"][:, k].tolist()))
            for k, name in enumerate(("XX", "YY", "ZZ", "XY", "XZ", "YZ")):
                values.append(("NodeStrain" + name, a["strain"][:, k].tolist()))
            values += [
                ("DisplacementLengths", a["lengths"].tolist()),
                ("vonMises", a["von_mises"].tolist()),
                ("PrincipalMax", a["principal_max"].tolist()),
                ("PrincipalMed", a["principal_med"].tolist()),
                ("PrincipalMin", a["principal_min"].tolist()),
                ("MaxShear", a["max_shear"].tolist()),
                ("Stats", a["stats"]),
            ]
            for name, value in values:
                setattr(result, name, value)
                yield
            if "contact_pressure" in a:
                result.addProperty(
                    "App::PropertyFloatList", CONTACT_PRESSURE_PROP, "Fission180", "MPa per node"
                )
                setattr(result, CONTACT_PRESSURE_PROP, a["contact_pressure"].tolist())
                yield
            if self._side is not None:  # (the temperatures of a Thermal Stress study)
                for name, values in self._side.columns(a["old_node_ids"]).items():
                    result.addProperty("App::PropertyFloatList", name, "Fission180", "per node")
                    setattr(result, name, values.tolist())
                    yield
            self._analysis.addObject(result)
        except BaseException:
            for obj in made:
                try:
                    if bodies.alive(obj):
                        self.doc.removeObject(obj.Name)
                except Exception:
                    pass
            raise
        reactions = self._reactions_now()
        self.timings["results"] = self.timings.get("results", 0.0) + time.time() - t
        case = self._cases[self._case_index]
        self._balance[case] = self._balance_now(case, reactions)
        try:
            if CASE_PROP not in result.PropertiesList:
                result.addProperty("App::PropertyString", CASE_PROP, "Fission180", "load case")
            setattr(result, CASE_PROP, case)
            if len(self._cases) > 1:
                result.Label = "%s %s" % (self.study.Label, case_label(self.study, case))
        except Exception as exc:
            warn("simulation: naming the results of a load case: %s" % exc)
        self._case_results[case] = (result, reactions, a)
        self._case_bolts[case] = dict(self._bolts_now or {})
        self.slice_step = "results: finish"  # no-tr
        yield
        if self.next_case():
            if self._side is not None:
                self._side.begin()
            return
        self._results_finish_all()

    def _solving_text(self, nodes, in_steps, case):
        """What the solve does now; case: the load case it is at, None with only one."""
        if case is None:
            if in_steps:
                return tr("Solving {nodes} nodes with CalculiX (contacts: solved in steps)", nodes=nodes)
            return tr("Solving {nodes} nodes with CalculiX", nodes=nodes)
        at = {
            "case": case_label(self.study, case),
            "number": self._case_index + 1,
            "count": len(self._cases),
            "nodes": nodes,
        }
        if in_steps:
            return tr(
                "Solving {case} ({number} of {count}): {nodes} nodes with CalculiX (contacts: solved in steps)", **at
            )
        return tr("Solving {case} ({number} of {count}): {nodes} nodes with CalculiX", **at)

    def next_case(self):
        """The next load case on the same mesh: False when they are all solved."""
        if self._case_index + 1 >= len(self._cases):
            return False
        self._case_index += 1
        self.stage = "input"
        self.message = tr("Writing the solver input of {case}", case=case_label(
            self.study, self._cases[self._case_index]
        ))
        return True

    def _reactions_now(self):
        """{constraint label: {"x", "y", "z", "total"}} from the solver's printed forces."""
        reactions = {}
        dat = os.path.join(self.work, self._input + ".dat")
        if os.path.isfile(dat):
            with open(dat, encoding="utf-8", errors="replace") as handle:
                printed = core.reactions_from_dat(handle.read())
            split = self._held_forces
            if split is None and self._held_error:
                warn(
                    "simulation: the reactions could not be worked out node by node (%s): "
                    "CalculiX's totals are shown" % self._held_error
                )
            for name, label in self._reactions.items():
                if split is not None:
                    # node by node: CalculiX's force at a held node is the reaction plus the
                    # loads acting right there, and a node two constraints hold is shared
                    fx, fy, fz = split.get(label, (0.0, 0.0, 0.0))
                elif name.upper() in printed:
                    fx, fy, fz = printed[name.upper()]
                else:
                    continue
                reactions[label] = {
                    "x": fx,
                    "y": fy,
                    "z": fz,
                    "total": (fx * fx + fy * fy + fz * fz) ** 0.5,
                }
                turn = self._held_moments.get(label)
                if split is not None and turn is not None:
                    reactions[label].update(turn)
        return reactions

    def _balance_now(self, case, reactions):
        """simulation_balance.compare of what was asked and what the constraints took, or None
        when either is not known."""
        asked = self._meant.get(case)
        took = {k: v for k, v in reactions.items() if "origin" in v}
        remove = removes_rigid(self.study)
        if asked is None or len(took) != len(reactions) or not (took or remove):
            return None
        if self._glue_at_supports:
            return None  # (the reactions are not exact there: GLUE_NOTE says so)
        rows = {
            k: {"force": [v["x"], v["y"], v["z"]], "moment": v["origin"]} for k, v in took.items()
        }
        size = self._model_shape.BoundBox.DiagonalLength
        inside = sum(
            abs(b.get(k) or 0.0) for b in self._bolts_now.values() for k in ("preload", "axial")
        )
        if self._side is not None:  # (heat pushes the held nodes hard, and they cancel out)
            inside += self._held_inside
        return simulation_balance.compare(asked, rows, size, remove and not rows, inside)

    def check_held(self, case, arrays):
        """Raises with a sentence when the solve moved the model farther than its own size."""
        size = self._model_shape.BoundBox.DiagonalLength
        def said(problem):
            if len(self._cases) == 1:
                return problem
            return tfmt("{case}: {problem}", case=case_label(self.study, case), problem=problem)

        try:
            moved = float(arrays["lengths"].max()) if len(arrays["lengths"]) else 0.0
        except Exception:
            moved = 0.0
        if moved > size and core.bends_that_far(moved, _largest(arrays["strain"]), size):
            raise SimulationError(said(core.OVERLOADED % core.fmt(moved)))
        if not (moved == moved) or moved > size:
            # CalculiX does not always notice a model that can still move: its numbers
            # are then nonsense (it "moved" by more than its own size)
            raise SimulationError(
                said(tr("The model is not held enough: the solve moved it by more than its own "
                        "size, so a part can still move or spin freely. Add constraints so every "
                        "body is held in X, Y and Z (a Fixed face is the simplest)."))
            )

    def keep_run(self):
        """The new run is the study's, the last one goes: the job is done."""
        _remove_run(self.study, "SimRun")
        _remove_run(self.study, "SimMeshRun")
        self.study.SimRun = self._analysis
        _save(self.study, MESH_PROP, self.mesh_info)
        apply_keep_results(self.study)
        _untouch(self.study)
        self._analysis = None  # (kept)
        self._stop("done", tr("Done"))

    def _results_finish_all(self):
        """(results, last turn) every load case solved: the checks, the safety factor, the
        summaries (one per case), the run linked to the study (or the next adaptive pass,
        judged on the active load case)."""
        t = time.time()
        many = len(self._cases) > 1
        for case in self._cases:
            self.check_held(case, self._case_results[case][2])
        plan = core.adaptive_plan(settings(self.study)["adaptive"])
        if plan is not None and getattr(self._owners, "inside", None):
            plan = None  # (it judges the stress everywhere, and a lattice's inside has none)
            self.notes.append(tr("Adaptive mesh refinement was left out: it cannot judge a lattice."))
        judged = active_case(self.study)
        if judged not in self._case_results:
            judged = self._cases[0]
        if plan is not None and self._adapt(self._case_results[judged][0], plan):
            return  # (another pass, on a mesh refined where the result changes the most)
        _close_open_transaction(self.doc)
        self.timings["results"] = self.timings.get("results", 0.0) + time.time() - t
        per_case = {}
        for case in self._cases:
            result, reactions, arrays = self._case_results[case]
            self.finishing = case
            per_case[case] = _finish(
                self.study,
                result,
                self._mesh,
                self._owners,
                self,
                reactions,
                arrays,
                save=not many,
                balance=self._balance.get(case),
                bolts=self._case_bolts.get(case),
            )
        if many:
            done = dict(per_case[self._cases[0]])
            done["by_case"] = per_case
            done["cases"] = {c: case_label(self.study, c) for c in self._cases}
            _save(self.study, RESULT_PROP, done)
            self.summary = summary(self.study)
        else:
            self.summary = per_case[self._cases[0]]
        self.keep_run()

    def _adapt(self, result, plan):
        """Fusion's adaptive mesh refinement, one pass: True when another solve starts on a
        mesh made finer where the result changes the most across an element, False when it
        is done (the change of the result's extreme between two passes is within the
        tolerance, or the passes are used up)."""
        kind, opts = study_data(self.study)["type"], settings(self.study)
        key = rules.adaptive_result(kind, opts["adaptive"]["result"])
        found = Results(result)
        values = found.values(key)
        extreme = min(values) if key == "principal_3" else max(values)
        return self.refine(extreme, dict(zip(found.node_ids, values)), plan)

    def refine(self, extreme, by_node, plan):
        """One pass of the refinement (_adapt): extreme: the value watched; by_node: the result
        whose change across an element says where to make them smaller."""
        passes, tolerance, portion = plan
        kind, opts = study_data(self.study)["type"], settings(self.study)
        key = rules.adaptive_result(kind, opts["adaptive"]["result"])
        mesh = self._mesh.FemMesh
        self.passes.append(
            {"nodes": mesh.NodeCount, "elements": mesh.VolumeCount, "value": extreme}
        )
        previous = self.passes[-2]["value"] if len(self.passes) > 1 else None
        if core.converged(previous, extreme, tolerance) or len(self.passes) >= passes:
            if self._previous_run is not None:
                _remove_objects(self.doc, list(reversed(_run_members(self._previous_run))))
                self._previous_run = None
            told = {
                "count": len(self.passes),
                "result": dict(rules.adaptive_results(kind))[key]
                if kind != rules.STATIC
                else core.result_title(key),
                "values": " -> ".join(core.fmt(p["value"]) for p in self.passes),
                "tolerance": core.fmt(tolerance),
            }
            self.notes.append(
                tr("Adaptive mesh refinement: {count} solves, {result} {values} (converged within "
                   "{tolerance} %).", **told)
                if core.converged(previous, extreme, tolerance)
                else tr("Adaptive mesh refinement: {count} solves, {result} {values} (not converged within "
                        "{tolerance} % after {passes} solves).", passes=passes, **told)
            )
            return False
        t = time.time()
        path = os.path.join(self.work, "sizes%d.pos" % len(self.passes))
        _write_size_view(path, mesh, by_node, portion)
        self.timings["refine"] = self.timings.get("refine", 0.0) + time.time() - t
        if self._previous_run is not None:
            _remove_objects(self.doc, list(reversed(_run_members(self._previous_run))))
        self._previous_run, self._analysis = self._analysis, None
        self._pos = os.path.basename(path)
        self._case_index, self._case_results = 0, {}
        self._side = studies_side.side_of(self)
        self.stage = "model"
        self.message = tr("Refining the mesh (solve {number} of up to {passes})", number=len(self.passes) + 1, passes=passes)
        return False if self._cancel else True

    # -- helpers
    def _background_call(self, fn, stage, problem=tr("Could not read the solver's results")):
        """fn() in the background thread (Python work that needs no document)."""
        self.stage = stage
        self._run_error = None
        t = time.time()

        def work():
            try:
                fn()
            except sio.Cancelled:
                pass
            except Exception as exc:
                whole = getattr(exc, "whole", False)
                self._run_error = str(exc) if whole else tfmt("{problem}: {error}", problem=problem, error=str(exc))
            finally:
                self.timings[stage + "_read"] = time.time() - t

        self._thread = threading.Thread(target=work, name="Fission 180 %s" % stage, daemon=True)
        self._thread.start()

    def _background(self, command, stage, env=None, before=None):
        """Run `command` in the background thread (after `before()`, Python work on files
        only, when given); poll() picks up its output."""
        self.stage = stage
        self._output, self._returncode, self._run_error = "", None, None
        t = time.time()

        def work():
            try:
                if before is not None and not self._cancel:
                    before()
                if self._cancel:  # (cancelled before the program started)
                    return
                self._process = subprocess.Popen(
                    command,
                    cwd=self.work,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    env=env,
                    **_no_window(),
                )
                if self._cancel:  # (cancelled while it was starting: cancel() saw no process)
                    self._process.kill()
                out, _err = self._process.communicate()
                self._output = (out or b"").decode("utf-8", "replace")
                self._returncode = self._process.returncode
            except Exception as exc:
                self._run_error = tr("Could not run {program}: {error}", program=os.path.basename(command[0]), error=str(exc))
            finally:
                self._process = None
                self.timings[stage] = self.timings.get(stage, 0.0) + time.time() - t

        self._thread = threading.Thread(target=work, name="Fission 180 %s" % stage, daemon=True)
        self._thread.start()
        if self._cancel:  # cancelled while it was starting
            self.cancel()

    def _stop(self, state, message):
        self.state, self.message = state, message
        # FreeCAD's GmshTools holds a QProcess with a connected signal: dropped now, not when
        # Python shuts down (freecadcmd crashed in Qt at exit with a job still referenced)
        self._mesh_tools = None
        if state != "done":
            log("simulation %s: %s" % (state, message))
        # (no undo step is closed here: a cancel can come while a dialog of the person has
        # its own open, which its Cancel must still be able to undo)
        for run in (self._analysis, self._previous_run):
            if run is not None:  # a run that did not make it: nothing left behind
                try:
                    _remove_objects(self.doc, list(reversed(_run_members(run))))
                except Exception:
                    pass
        self._analysis = self._previous_run = None
        slices, self._slices = self._slices, None
        if slices is not None:
            try:
                slices.close()  # (objects it made and did not hand over are removed)
            except Exception:
                pass
        self._getter = self._arrays = None
        for doc_name, name in list(self._made):
            _LIVE_RUNS.discard((doc_name, name))
        _clear_folder(self.work, self._thread)
        return state


def _clear_folder(folder, thread=None):
    """The job's folder goes. A program just stopped may still write (and Windows keeps its files
    a moment longer): then it is tried again beside the work, until it is gone."""
    shutil.rmtree(folder, ignore_errors=True)
    if not os.path.isdir(folder) and (thread is None or not thread.is_alive()):
        return

    def again():
        if thread is not None:
            thread.join(30.0)
        for _try in range(50):
            shutil.rmtree(folder, ignore_errors=True)
            if not os.path.isdir(folder):
                return
            time.sleep(0.2)

    threading.Thread(target=again, name="Fission 180 folder", daemon=True).start()  # no-tr


MESH_ADVICE = (
    tr("Thin walls need elements about as small as they are thick: try a smaller Average Element "
    "Size, or a Local Mesh Control on the thin faces; also look for tiny gaps, slivers and very "
    "short edges in the model.")
)


def _largest_known(values):
    """The largest of an array's numbers, None when it has none (a lattice without a skin)."""
    import numpy as np

    known = values[~np.isnan(values)]
    return float(known.max()) if known.size else None


def _largest(values):
    """The largest size of the finite numbers of an array (0.0 when there is none)."""
    import numpy as np

    a = np.abs(np.asarray(values, dtype=float))
    a = a[np.isfinite(a)]
    return float(a.max()) if a.size else 0.0


def _stress_arrays(res_obj):
    import numpy as np

    return np.array(
        [
            res_obj.NodeStressXX,
            res_obj.NodeStressYY,
            res_obj.NodeStressZZ,
            res_obj.NodeStressXY,
            res_obj.NodeStressXZ,
            res_obj.NodeStressYZ,
        ],
        dtype=float,
    )


def _fast_stats(values):
    """simulation_core.stats with numpy, the same answer (15 results of 130 000 nodes took a
    second in plain Python)."""
    import numpy as np

    try:
        a = np.asarray(values, dtype=float)
    except (TypeError, ValueError):
        return core.stats(values)
    if a.ndim != 1:
        return core.stats(values)
    ok = ~np.isnan(a)
    count = int(ok.sum())
    if not count:
        return {"min": None, "max": None, "min_index": -1, "max_index": -1, "count": 0}
    lo_i = int(np.argmin(np.where(ok, a, np.inf)))
    hi_i = int(np.argmax(np.where(ok, a, -np.inf)))
    if np.isnan(a[lo_i]) or np.isnan(a[hi_i]):  # (only infinities besides NaN)
        return core.stats(values)
    return {
        "min": float(a[lo_i]),
        "max": float(a[hi_i]),
        "min_index": lo_i,
        "max_index": hi_i,
        "count": count,
    }


def _fast_displacement_lengths(res_obj):
    """FreeCAD's resulttools.add_disp_apps, for every node at once (it called numpy once per
    node: 1.3 s for 130 000 nodes)."""
    import numpy as np

    vectors = res_obj.DisplacementVectors
    if not vectors:
        res_obj.DisplacementLengths = []
        return res_obj
    a = np.array([(v.x, v.y, v.z) for v in vectors], dtype=float)
    res_obj.DisplacementLengths = np.sqrt((a * a).sum(axis=1)).tolist()
    return res_obj


def _fast_von_mises(res_obj):
    """FreeCAD's resulttools.add_von_mises, for every node at once (the same formula)."""
    import numpy as np

    s = _stress_arrays(res_obj)
    normal, shear = s[:3], s[3:]
    pressure = normal.mean(axis=0)
    vm = np.sqrt(1.5 * ((normal - pressure) ** 2).sum(axis=0) + 3.0 * (shear**2).sum(axis=0))
    res_obj.vonMises = vm.tolist()
    return res_obj


def _fast_principal_stresses(res_obj):
    """FreeCAD's resulttools.add_principal_stress_std, for every node at once (a node with a
    NaN stress gets NaN, as there; the nonlinear material part does not apply here)."""
    import numpy as np

    s = _stress_arrays(res_obj)
    n = s.shape[1]
    bad = np.isnan(s).any(axis=0)
    s = np.where(bad, 0.0, s)
    sigma = np.empty((n, 3, 3))
    sigma[:, 0, 0], sigma[:, 1, 1], sigma[:, 2, 2] = s[0], s[1], s[2]
    sigma[:, 0, 1] = sigma[:, 1, 0] = s[3]
    sigma[:, 0, 2] = sigma[:, 2, 0] = s[4]
    sigma[:, 1, 2] = sigma[:, 2, 1] = s[5]
    eig = np.linalg.eigvalsh(sigma) if n else np.zeros((0, 3))  # ascending
    big, mid, small = eig[:, 2].copy(), eig[:, 1].copy(), eig[:, 0].copy()
    for values in (big, mid, small):
        values[bad] = np.nan
    res_obj.PrincipalMax = big.tolist()
    res_obj.PrincipalMed = mid.tolist()
    res_obj.PrincipalMin = small.tolist()
    res_obj.MaxShear = ((big - small) / 2.0).tolist()
    return res_obj


def _untouch(study):
    """What a solve changed on the study, its items and its runs needs no recompute (their
    execute does nothing): cleared, so the design does not ask for one after the solve."""
    objects = [study] + items(study, "all")
    for link in ("SimRun", "SimMeshRun"):
        run = run_of(study, link)
        if run is not None:
            objects += _run_members(run)
    for obj in objects:
        try:
            obj.purgeTouched()
        except Exception:
            pass


class _Quiet:
    """Stands in for FreeCAD's Console in a background thread (it must not print there)."""

    def __init__(self):
        self.lines = []

    def _keep(self, text):
        self.lines.append(text)

    PrintMessage = PrintLog = PrintWarning = PrintError = _keep


def _no_window():
    if os.name == "nt":
        return {"creationflags": 0x08000000}  # CREATE_NO_WINDOW: no console flashes up
    return {}


def _last_lines(text, count=4):
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return " ".join(lines[-count:])


def _solver_failure(output, code=None):
    """CalculiX's complaint as a sentence a person can act on (simulation_core)."""
    return core.solver_failure(output, code)


def solve(study, timeout=None):
    """Solve a study and wait. Returns the result summary; raises SimulationError with a
    plain sentence when it cannot."""
    job = Job(study)
    state = job.wait(timeout)
    if state != "done":
        raise SimulationError(job.message)
    return job.summary


def generate_mesh(study, timeout=None):
    """Fusion's Generate Mesh, waiting: the mesh statistics (mesh_summary)."""
    job = Job(study, mesh_only=True)
    state = job.wait(timeout)
    if state != "done":
        raise SimulationError(job.message)
    return job.summary


def mesh_object(study):
    """The newest mesh of the study (Generate Mesh's, else the last solve's): FreeCAD's mesh
    object (its FemMesh has the nodes and elements), or None."""
    for link in ("SimMeshRun", "SimRun"):
        run = run_of(study, link)
        if run is None:
            continue
        for obj in run.Group:
            if obj.Name.startswith("SimMesh") and hasattr(obj, "FemMesh"):
                return obj
    return None


def mesh_summary(study):
    """The statistics of the newest mesh ({} without one): nodes, elements, smallest /
    largest element edge (mm), worst aspect ratio, how many elements are over the study's
    aspect ratio limit, the mesher (gmsh / netgen), its size and order, and whether it is out
    of date ("stale")."""
    data = bodies.load_meta(study, MESH_PROP)
    if data:
        data["stale"] = not _same(study, data.get("signature"), mesh_signature(study), _mesh_signatures)
    return data


def mesh_signature(study):
    """A fingerprint of what the mesh depends on: the bodies' shapes and places, the mesh
    settings and the local mesh controls."""
    return _mesh_signatures(study)[0] + shape_box.NOW


def _mesh_signatures(study, look=shape_box.plain):
    """[mesh_signature without its last letter, the same as it was written until 2026-12-24, until 2026-12-23]
    look: how the bodies' boxes are measured (shape_box.LOOKS, for what an older version kept)."""
    found = study_bodies(study)
    parts = [_shape_facts(body, look) for body in found]
    skins = [lattices.key(body) for body in found]
    if any(skins):
        parts.append(json.dumps(skins))
    parts.append(json.dumps(_mesh_key(settings(study)["mesh"]), sort_keys=True))
    parts.append(json.dumps(settings(study)["contact_tolerance"]))
    for item in items(study, "mesh") + items(study, "simplify"):
        parts.append(json.dumps(_item_key(item), sort_keys=True))
    return _hashes(parts)


def _hashes(parts):
    """The fingerprint of texts and _shape_facts: [now, as it was written until 2026-12-24 (without the
    second moments), as until 2026-12-23]."""
    out = []
    for before in (0, 1, 2):
        h = hashlib.sha1()
        for part in parts:
            text = part if isinstance(part, str) else json.dumps(_shape_key(part, before))
            h.update(text.encode())
        out.append(h.hexdigest())
    return out


def _steady(value, digits=4):
    """`value` rounded for a fingerprint so that the rounding noise of a sketch or of a turned
    body (1e-15 mm, another one by every way the same size is reached) cannot change it: no
    "-0.0", and no edge between two roundings where sizes really are (0.79375 mm is 1/32 in: at 4
    decimals it went up or down by its noise)."""
    if not abs(value) < 1e15:  # (the box of an empty shape; not a number)
        return round(value, digits)
    grid = 10.0**digits
    return math.floor(value * grid + 0.7887) / grid + 0.0


def _shape_key(facts, before=0):
    """What a fingerprint takes of a body's _shape_facts. before: for results solved by then, 1: as
    until 2026-12-24 (without the second moments), 2: as it was rounded until 2026-12-23 (a "-0.0"
    was no "0.0")."""
    if facts[1] == "?":
        return list(facts)
    name, volume, area, faces, box, middle, place, spread, corners = facts
    if before > 1:
        steady, size = lambda v, digits=4: round(v, digits) + 0.0, lambda v: round(v, 4)
    else:
        steady = size = _steady
    key = [name, size(volume), size(area), faces] + [size(v) for v in box]
    if middle is not None:
        key.append(middle if middle == "?" else [steady(c) for c in middle])
    if place is not None:
        key.append([steady(v, 6) for v in place])
    if spread is not None and not before:
        key.append(spread if spread == "?" else [steady(v, 9) for v in spread])
    if not before:
        key.append(corners)
    return key


def _shape_facts(body, look=shape_box.plain):
    """What of a body the results depend on: its size, its box, where its material lies
    (centre of mass) and how it is turned (its place in the design, its component's too).
    The size and the box alone missed changes that keep them: a hole moved along a plate, a
    square bar turned a quarter about its axis (its loaded top face then a side): the results
    stayed "in date". All of these missed a change the same on both sides of the middle: two holes
    moved apart (2026-12-24). So how far the material lies from its middle too (_spread), and where
    the corners are (shape_print: a bolt circle turned by half a step weighs the same).
    Kept for the same shape in the same place: a solve asks for it twice, and a study that is shown again and again."""
    if look is not shape_box.plain:
        return _read_facts(body, look)
    try:
        kept, key = geometry_facts.shape_facts(body.Shape), ("study", *body.getGlobalPlacement().toMatrix().A)
    except Exception:
        return _read_facts(body, look)
    if key not in kept:
        facts = _read_facts(body, look)
        if "?" in facts:
            return facts
        kept[key] = tuple(facts[1:])
    return [body.Name, *kept[key]]


def _read_facts(body, look):
    try:
        shape = bodies.global_shape(body, copy=False)
        box = look(shape, body)  # (never shape.BoundBox: that changes with how the body is drawn)
        corners = [box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax]
        volume, area = (geometry_facts.as_given(shape, name) for name in ("Volume", "Area"))
        faces = len(shape.Faces)
    except Exception:
        return [body.Name, "?"]
    middle = spread = None
    try:
        # (a body's shape is often a compound, which has no centre of mass of its own)
        # (each property is worked out again at every read: read each once)
        solids = shape.Solids
        if len(solids) == 1:  # (the usual body: no volumes to weigh)
            c = geometry_facts.as_given(solids[0], "CenterOfMass")
            middle = [c.x, c.y, c.z]
        else:
            parts = [(geometry_facts.as_given(solid, "CenterOfMass"), geometry_facts.as_given(solid, "Volume")) for solid in solids]
            total = sum(w for _c, w in parts) or 1.0
            middle = [sum(getattr(c, a) * w for c, w in parts) / total for a in "xyz"]
        if not solids:
            middle = None
    except Exception:
        middle = "?"
    if isinstance(middle, list):
        try:
            spread = _spread(solids, middle, box.DiagonalLength)
        except Exception:
            spread = "?"
    try:
        place = body.getGlobalPlacement()
    except Exception:
        place = getattr(body, "Placement", None)
    place = None if place is None else list(place.toMatrix().A)
    return [body.Name, volume, area, faces, corners, middle, place, spread, shape_print.marks(shape)]


def _spread(solids, middle, size):
    """The six second moments of the solids about `middle`, per volume and in parts of `size` squared
    (so that they round alike for a small body and a large one)."""
    total, sums = 0.0, [0.0] * 6
    for solid in solids:
        volume, m = (geometry_facts.as_given(solid, name) for name in ("Volume", "MatrixOfInertia"))  # (about its own centre of mass)
        c = geometry_facts.as_given(solid, "CenterOfMass") if len(solids) > 1 else App.Vector(*middle)
        x, y, z = c.x - middle[0], c.y - middle[1], c.z - middle[2]
        own = (m.A11, m.A22, m.A33, m.A12, m.A13, m.A23)
        moved = (y * y + z * z, x * x + z * z, x * x + y * y, -x * y, -x * z, -y * z)
        sums = [s + o + volume * v for s, o, v in zip(sums, own, moved)]
        total += volume
    scale = abs(total) * size * size
    return [s / scale for s in sums] if scale > 0 else None


# -- results ---------------------------------------------------------------------------------------
class Results:
    """The results of a study's last solve, node by node (lists in the same order as
    `node_ids`): coordinates, displacement vectors, every stress, the safety factor."""

    def __init__(self, result):
        self.result = result
        self.node_ids = list(result.NodeNumbers)
        mesh = result.Mesh.FemMesh if result.Mesh is not None else None
        nodes = mesh.Nodes if mesh is not None else {}
        self.points = [nodes.get(n) for n in self.node_ids]
        self.mesh = mesh

    def values(self, key):
        r = self.result
        if key == "von_mises":
            return list(r.vonMises)
        if key == "principal_1":
            return list(r.PrincipalMax)
        if key == "principal_3":
            return list(r.PrincipalMin)
        if key in ("sxx", "syy", "szz", "sxy", "syz", "szx"):
            name = {"sxx": "XX", "syy": "YY", "szz": "ZZ", "sxy": "XY", "syz": "YZ", "szx": "XZ"}[
                key
            ]
            return list(getattr(r, "NodeStress" + name))
        if key in ("displacement", "mode"):
            return list(r.DisplacementLengths)
        if key in ("mode_x", "mode_y", "mode_z"):
            key = "d" + key[-1]
        if key in ("dx", "dy", "dz"):
            index = "xyz".index(key[1])
            return [v[index] for v in r.DisplacementVectors]
        if key == "safety":
            return list(r.UserDefined)
        if key == "strain":
            if STRAIN_PROP in r.PropertiesList:
                return list(getattr(r, STRAIN_PROP))
            return _equivalent_strain(r)
        if key == "contact_pressure":
            if CONTACT_PRESSURE_PROP not in r.PropertiesList:
                raise SimulationError(tr("These results have no contact pressure."))
            return list(getattr(r, CONTACT_PRESSURE_PROP))
        if key == "plastic_strain":
            return list(r.Peeq)
        if key in EVENT_PROPS:
            if EVENT_PROPS[key] not in r.PropertiesList:
                raise SimulationError(tr("These results have no {result}.", result=core.result_title(key)))
            return list(getattr(r, EVENT_PROPS[key]))
        if key in HEAT_PROPS:
            if HEAT_PROPS[key] not in r.PropertiesList:
                if HEAT_PROPS["fill_time"] in r.PropertiesList:
                    from . import simulation_molding

                    found = simulation_molding.values(r, key)
                    if found is not None:
                        return found
                raise SimulationError(tr("These results have no {result}.", result=core.result_title(key)))
            return list(getattr(r, HEAT_PROPS[key]))
        if key == "heat_flux":
            rows = zip(*(self.values("heat_flux_" + axis) for axis in "xyz"))
            return [(x * x + y * y + z * z) ** 0.5 for x, y, z in rows]
        raise SimulationError("Unknown result %r." % (key,))  # no-tr

    def displacements(self):
        return list(self.result.DisplacementVectors)


def _equivalent_strain(r):
    out = []
    for exx, eyy, ezz, exy, eyz, exz in zip(
        r.NodeStrainXX,
        r.NodeStrainYY,
        r.NodeStrainZZ,
        r.NodeStrainXY,
        r.NodeStrainYZ,
        r.NodeStrainXZ,
    ):
        # von Mises equivalent strain (engineering shear strains from CalculiX's tensor)
        a = (exx - eyy) ** 2 + (eyy - ezz) ** 2 + (ezz - exx) ** 2
        b = 6.0 * (exy**2 + eyz**2 + exz**2)
        out.append((2.0 / 3.0) * ((a + b) / 2.0) ** 0.5)
    return out


def result_object(study, case=None):
    """The result object of the last solve: of load case `case` (the active one by default;
    the first solved one when that one has none)."""
    run = run_of(study)
    if run is None:
        return None
    found = [o for o in run.Group if o.isDerivedFrom("Fem::FemResultObject")]
    if not found:
        return None
    case = case or shown_case(study)
    if not rules.is_set(case):  # (a load case of modes or moments: the one shown of it)
        case = shown_case(study, case)
    for obj in found:
        if getattr(obj, CASE_PROP, FIRST_CASE) == case:
            return obj
    return found[0]


def results(study, case=None):
    """The Results of the study's last solve (of load case `case`, the active one by
    default), or None when it has not been solved (or its results were not kept in the file:
    results_dropped())."""
    obj = result_object(study, case)
    return Results(obj) if obj is not None and _has_data(obj) else None


def _has_data(result):
    try:
        mesh = result.Mesh.FemMesh if result.Mesh is not None else None
        return len(result.NodeNumbers) > 1 and mesh is not None and mesh.NodeCount > 0
    except Exception:
        return False


def results_dropped(study):
    """True when the study was solved but its coloured results are not here: the design was
    saved with Keep results in the file off (its numbers, summary(), are kept). Solve again
    to see them."""
    if not summary(study):
        return False
    obj = result_object(study)
    return obj is None or not _has_data(obj)


# What a solve adds to the design file: the meshes and the results (about 10 MB for 25 000
# nodes). With the study setting keep_results off they are left out of the file (FreeCAD's
# Transient status: the objects stay, empty after reopening; the summary's numbers stay).
def _heavy_properties(obj):
    out = []
    for prop in obj.PropertiesList:
        try:
            kind = obj.getTypeIdOfProperty(prop)
        except Exception:
            continue
        if prop in ("FemMesh", "Data", "CoolingAir"):
            out.append(prop)
        elif obj.isDerivedFrom("Fem::FemResultObject") and (
            "FloatList" in kind or "VectorList" in kind or "IntegerList" in kind
        ):
            out.append(prop)
    return out


def apply_keep_results(study):
    """Mark the study's meshes and results as saved or not saved with the design, as its
    keep_results setting says."""
    keep = bool(settings(study)["keep_results"])
    for link in ("SimRun", "SimMeshRun"):
        run = run_of(study, link)
        if run is None:
            continue
        for obj in _run_members(run):
            for prop in _heavy_properties(obj):
                try:
                    obj.setPropertyStatus(prop, "-Transient" if keep else "Transient")
                except Exception:
                    pass


def summary(study, case=None):
    """The summary of the last solve ({} when the study was never solved): of load case
    `case` (the active one by default) when the study has several; "cases" lists the solved
    load cases ({id: label})."""
    done = bodies.load_meta(study, RESULT_PROP)
    per_case = done.get("by_case")
    if not per_case:
        return done
    case = case or shown_case(study)
    if case not in per_case and not rules.is_set(case):  # (a load case of modes or moments)
        case = shown_case(study, case)
    if case not in per_case:
        case = rules.set_order(per_case)[0]
    out = {k: v for k, v in done.items() if k not in ("by_case", "by_load")}
    out.update((done.get("by_load") or {}).get(rules.load_case_of(case)) or {})
    out.update(per_case[case])
    out["case"] = case
    return out


def solved_cases(study):
    """[load case id] the last solve has results of and the study still has, in the study's
    order: a case made after the solve has none, one deleted since is gone."""
    done = bodies.load_meta(study, RESULT_PROP)
    if not done:
        return []
    sets = _solved_sets(study, done)
    if sets or rules.has_modes(study_data(study)["type"]):
        return sets
    ids = [c["id"] for c in load_cases(study)]
    solved = set(done.get("by_case") or ())
    if not solved:
        run = run_of(study)
        for obj in run.Group if run is not None else ():
            if obj.isDerivedFrom("Fem::FemResultObject"):
                solved.add(getattr(obj, CASE_PROP, FIRST_CASE) or FIRST_CASE)
        solved = solved or {ids[0]}  # (the results were not kept in the file)
    return [i for i in ids if i in solved]


def signature(study):
    """A fingerprint of everything a solve depends on: the bodies' shapes and places, the
    study's settings and materials, and its items. A study whose fingerprint differs from the
    one saved at its last solve is out of date (same_signature compares them)."""
    return _fingerprint(study)[0] + shape_box.NOW


def same_signature(study, saved):
    """Whether `saved`, the fingerprint kept with a result, is still the study's."""
    return _same(study, saved, signature(study), _fingerprint)


def _same(study, saved, now, prints):
    """`saved` is `now`, or what an older version wrote for the same (prints: _fingerprint, _mesh_signatures)."""
    whose = (study.Document.Name, study.Name, prints.__name__)
    return saved == now or shape_box.was_right(whose, saved, now, lambda look: saved in prints(study, look))


def catch_up(doc):
    """A design was opened: results solved by an older version that are in date now are kept with today's
    fingerprint. (With the old one they went on being in date after a change only the new one sees.)"""
    if not any(study_data(s) for s in studies(doc)):
        return
    for study in studies(doc):
        for prop, today, prints in (
            (RESULT_PROP, signature, _fingerprint),
            (MESH_PROP, mesh_signature, _mesh_signatures),
        ):
            kept = bodies.load_meta(study, prop)
            if not kept.get("signature"):
                continue
            now = today(study)
            if kept["signature"] != now and _same(study, kept["signature"], now, prints):
                _save(study, prop, dict(kept, signature=now))


def _fingerprint(study, look=shape_box.plain):
    """[signature without its last letter, the same as it was written until 2026-12-24, until 2026-12-23]
    look: how the bodies' boxes are measured (shape_box.LOOKS, for what an older version kept)."""
    parts = []
    # (a body a point mass stands for gives its mass; a type with its own solver may name the ones it takes)
    for body in own_solver.ask(study, "fingerprint_bodies") or chosen_bodies(study):
        parts.append(_shape_facts(body, look))
        name, props, _source = study_material(study, body)
        parts.append(json.dumps([name, props], sort_keys=True, default=str))
        if core.breaks_first(props) and _judged(study) and body_basis(study, body) == "yield":
            # (solved before the lower strength counted: its safety factor was too high)
            parts.append("the lower strength")  # no-tr
        lattice = lattices.key(body)
        if lattice is not None:
            parts.append(json.dumps(lattice))
    data = dict(study_data(study))
    # (whether the results are kept in the file changes nothing they say)
    data["settings"] = {k: v for k, v in data["settings"].items() if k != "keep_results"}
    data["settings"]["mesh"] = _mesh_key(data["settings"]["mesh"])
    # (a setting added later is left out at its default: a study solved before it came is not
    # out of date after an update)
    if data["settings"].get("offset_search") == core.DEFAULT_SETTINGS["offset_search"]:
        data["settings"].pop("offset_search", None)
    for key in rules.NEW_SETTINGS:
        if data["settings"].get(key) == core.DEFAULT_SETTINGS[key]:
            data["settings"].pop(key, None)
    # (which load case is active, or which mode is shown, only changes what is shown)
    data.pop("active_case", None)
    data.pop("shown_mode", None)
    parts.append(json.dumps(data, sort_keys=True))
    for item in items(study, "all"):
        parts.append(json.dumps(_item_key(item), sort_keys=True))
    own = own_solver.ask(study, "fingerprint")
    if own:
        parts.append(str(own))
    return _hashes(parts)


def _judged(study):
    """Whether a study compares stresses with the materials' strength."""
    data = study_data(study)
    kind = data["type"]
    return rules.has_safety(kind) or kind == "buckling" or shake_core.shakes(kind, data["settings"])


def _mesh_key(mesh):
    """The mesh settings as the fingerprints take them: a setting added later is left out at
    its default (on), so a study solved before it came (0.1.0-beta.4.5.1's "Size elements to
    thin walls") is not out of date after an update; changed, it counts."""
    out = dict(mesh)
    if out.get("thin_walls", True):
        out.pop("thin_walls", None)
    return out


def _item_key(item):
    """What of an item a solve depends on (its kind, options, picks; not the shapes its picks
    remember, which are refreshed at every solve)."""
    data = {k: v for k, v in item_data(item).items() if k != "sigs"}
    refs = [(o.Name, s) for o, s in _picks(item.References)]
    key = [data, refs, bool(item.Suppressed)]
    reference = direction_reference(item, data["options"])
    if reference is not None:  # (it may be on a body the study does not have)
        key.append([round(c, 9) for c in reference_direction(reference) or []])
    return key


def out_of_date(study):
    done = summary(study)
    return bool(done) and not same_signature(study, done.get("signature"))


def body_key(study, body):
    """The key of `body` in the result summary's "bodies": its label, with its component's
    label (or its name) added when another body of the study has the same label (two
    components' "Body1")."""
    return _body_keys(study_bodies(study)).get(body.Name, body.Label)


def _body_keys(found):
    """{body name: summary key} for the bodies `found` (see body_key)."""
    unique = []
    for b in found:
        if b not in unique:
            unique.append(b)
    count = {}
    for b in unique:
        count[b.Label] = count.get(b.Label, 0) + 1
    out = {}
    for b in unique:
        if count[b.Label] == 1:
            out[b.Name] = b.Label
            continue
        try:
            parent = b.getParentGeoFeatureGroup()
        except Exception:
            parent = None
        out[b.Name] = "%s (%s)" % (b.Label, parent.Label if parent is not None else b.Name)
    seen = {}
    for name, key in out.items():
        seen.setdefault(key, []).append(name)
    for key, names in seen.items():
        if len(names) > 1:  # (the same label in components of the same label)
            for name in names:
                out[name] = "%s (%s)" % (key, name)
    return out


def _finish(
    study,
    result,
    mesh_obj,
    owners,
    job,
    reactions=None,
    arrays=None,
    save=True,
    balance=None,
    bolts=None,
):
    """Safety factors into the result, and the study's result summary. `arrays`: the numbers
    simulation_io.result_arrays worked out in the background (read from the result object
    otherwise)."""
    import numpy as np

    data = study_data(study)
    mesh = mesh_obj.FemMesh
    model = mesh_obj.Shape.Shape if mesh_obj.Shape is not None else None
    if arrays is not None:
        # (the mesh's own node numbers: the groups' are those)
        node_ids = list(arrays["old_node_ids"])
    else:
        node_ids = list(result.NodeNumbers)
    position = {n: i for i, n in enumerate(node_ids)}
    strengths = {b: np.full(len(node_ids), np.nan) for b in core.SAFETY_BASES}
    per_body = {}
    grouped = getattr(job, "_solid_nodes", None) or {}
    prints = getattr(job, "_prints", None) if arrays is not None else None
    printed_safety = []  # [(node rows, safety factors)] of the 3D-printed bodies
    keys = _body_keys(owners)
    if model is not None:
        for index, (solid, body) in enumerate(zip(model.Solids, owners)):
            name, props, _source = study_material(study, body)
            basis = body_basis(study, body, data)
            s = core.strength(props, basis)
            nodes = grouped.get(index + 1)
            if nodes is None:
                if len(owners) == 1:
                    nodes = list(node_ids)  # (one body: every node is its)
                else:
                    try:
                        nodes = mesh.getNodesBySolid(solid)
                    except Exception:
                        nodes = []
            key = keys.get(body.Name, body.Label)
            per_body.setdefault(
                key,
                {
                    "nodes": set(),
                    "strength": s,
                    "basis": basis,
                    "breaks_first": basis == "yield" and core.breaks_first(props),
                    "material": name,
                    "name": body.Name,
                },
            )
            per_body[key]["nodes"].update(nodes)
            if prints and index + 1 in prints.bodies:
                per_body[key]["printed"] = True
                rows = [position[n] for n in nodes if n in position]
                found = prints.safety(
                    index + 1, arrays["stress"][rows], [node_ids[k] for k in rows], basis
                )
                if found is not None:
                    printed_safety.append((np.array(rows, dtype=np.int64), found))
                continue
            if s is None:
                continue
            idx = np.array([position[n] for n in nodes if n in position], dtype=np.int64)
            if idx.size:
                current = strengths[basis][idx]
                strengths[basis][idx] = np.where(np.isnan(current), s, np.fmin(current, s))
    if arrays is not None:
        vm = np.asarray(arrays["von_mises"], dtype=float)
        lengths = np.asarray(arrays["lengths"], dtype=float)
        p1 = np.asarray(arrays["principal_max"], dtype=float)
        p3 = np.asarray(arrays["principal_min"], dtype=float)
    else:
        vm = np.asarray(result.vonMises, dtype=float)
        lengths = np.asarray(result.DisplacementLengths, dtype=float)
        p1 = np.asarray(result.PrincipalMax, dtype=float)
        p3 = np.asarray(result.PrincipalMin, dtype=float)
    # Fusion: yield strength / von Mises, or ultimate tensile strength / 1st principal stress
    # (in compression the 3rd when it is the larger in size: simulation_core.ultimate_stresses),
    # each body by its own basis; a node two bodies share has the lower of the two
    safety = np.fmin(
        _safety_array(vm, strengths["yield"], core.SAFETY_CAP),
        _safety_array(
            np.where(np.isnan(p1) | np.isnan(p3), np.nan, np.maximum(p1, -p3)),
            strengths["ultimate"],
            core.SAFETY_CAP,
        ),
    )
    for rows, found in printed_safety:
        safety[rows] = np.fmin(safety[rows], found)
    result.UserDefined = safety.tolist()
    stats = {}
    if arrays is not None:
        columns = _array_columns(arrays, safety)
        nodes_out, number = arrays["nodes"], arrays["node_numbers"]
        at = lambda i: _xyz(nodes_out[number[i] - 1][1:])  # noqa: E731
    else:
        res = Results(result)
        columns = None
        at = lambda i: _point(res.points, i)  # noqa: E731
    for key, _title, _unit in core.RESULTS:
        try:
            values = columns[key] if columns is not None else res.values(key)
        except Exception:
            continue
        st = _fast_stats(values)
        if st["count"]:
            st["min_at"] = at(st["min_index"])
            st["max_at"] = at(st["max_index"])
            stats[key] = st
    safety_array = safety
    bodies_out = {}
    for label, entry in per_body.items():
        idx = np.array([position[n] for n in entry["nodes"] if n in position], dtype=np.int64)
        if not idx.size:
            continue
        sf = safety_array[idx]
        sf = sf[~np.isnan(sf)]
        bodies_out[label] = {
            "name": entry["name"],
            "material": entry["material"],
            "basis": entry["basis"],
            "strength": entry["strength"],
            "von_mises_max": _largest_known(vm[idx]),
            "displacement_max": float(np.max(lengths[idx])),
            "safety_min": float(sf.min()) if sf.size else None,
            **({"printed": True} if entry.get("printed") else {}),
            **({"breaks_first": True} if entry["breaks_first"] else {}),
        }
    far, some = core.moves_far(
        stats.get("displacement", {}).get("max"),
        mesh_obj.Shape.Shape.BoundBox.DiagonalLength if model is not None else None,
    )
    out = {
        "solved": time.strftime("%Y-%m-%d %H:%M:%S"),
        # (taken when the solve started: a design changed while it ran is out of date)
        "signature": (
            job._fingerprints[0] if getattr(job, "_fingerprints", None) else signature(study)
        ),
        "mesh": {
            "nodes": mesh.NodeCount,
            "elements": mesh.VolumeCount,
            "size": (
                _global_size(study, mesh_obj.Shape.Shape) if mesh_obj.Shape is not None else None
            ),
            "order": data["settings"]["mesh"]["order"],
        },
        "stats": stats,
        "bodies": bodies_out,
        "safety_basis": _shared_basis(
            [e["basis"] for e in per_body.values()], data["settings"]["safety_basis"]
        ),
        "reactions": reactions or {},
        "bolts": bolts or {},
        "balance": balance,
        "notes": [t for t in [simulation_balance.sentence(balance), far, some] if t]
        + list(job.notes),
        "moves_far": far,
        "results_kept": bool(data["settings"]["keep_results"]),
        "adaptive": (
            {
                "result": rules.adaptive_result(
                    data["type"], data["settings"]["adaptive"]["result"]
                ),
                "passes": list(job.passes),
            }
            if job.passes
            else None
        ),
        "seconds": round(time.time() - job.started, 2),
        "timings": {k: round(v, 3) for k, v in job.timings.items()},
    }
    lattice = {}
    for number, facts in getattr(owners, "inside", {}).items():
        body = owners[number - 1]
        lattice.setdefault(
            keys.get(body.Name, body.Label), dict(facts, said=lattices.said(study.Document.getObject(facts["step"]), facts))
        )
    if lattice:
        out["lattice"] = lattice
    if job.mesh_info:
        out["mesh"].update(
            {
                k: job.mesh_info.get(k)
                for k in ("smallest", "largest", "worst_aspect", "over_limit", "mesher")
            }
        )
    side = getattr(job, "_side", None)
    if side is not None and arrays is not None:
        rows = {}
        for key, entry in per_body.items():
            rows[key] = [position[n] for n in entry["nodes"] if n in position]
        side.finish(out, rows, arrays)
    if save:
        _save(study, RESULT_PROP, out)
    if balance is None or not balance["ok"]:
        log(
            "simulation %s: %s"
            % (
                study.Label,
                simulation_balance.sentence(balance) or "loads and reactions not compared",
            )
        )
    log(
        "simulation %s solved: %d nodes, max von Mises %s MPa, max displacement %s mm"
        % (
            study.Label,
            mesh.NodeCount,
            core.fmt(stats.get("von_mises", {}).get("max")),
            core.fmt(stats.get("displacement", {}).get("max")),
        )
    )
    return out


def _safety_array(divided, strengths, cap):
    """simulation_core.safety_factors for every node at once: strength / stress capped at
    `cap`, the cap where there is no stress, NaN where there is no strength."""
    import numpy as np

    divided = np.asarray(divided, dtype=float)
    out = np.full(divided.shape, float(cap))
    stressed = ~np.isnan(divided) & (divided > 1e-12)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = strengths / np.where(stressed, divided, 1.0)
    out = np.where(stressed, np.minimum(ratio, cap), out)
    # (a NaN stress: core.safety_factors compares NaN <= 1e-12 as False and divides: NaN)
    out = np.where(np.isnan(divided), np.nan, out)
    return np.where(np.isnan(strengths), np.nan, out)


def _array_columns(arrays, safety):
    """{result key: per-node values} of simulation_io.result_arrays (core.RESULTS' keys)."""
    from . import simulation_io as io

    s, d = arrays["stress"], arrays["displacement"]
    return {
        "safety": safety,
        "von_mises": arrays["von_mises"],
        "principal_1": arrays["principal_max"],
        "principal_3": arrays["principal_min"],
        "sxx": s[:, 0],
        "syy": s[:, 1],
        "szz": s[:, 2],
        "sxy": s[:, 3],
        "syz": s[:, 5],
        "szx": s[:, 4],
        "displacement": arrays["lengths"],
        "dx": d[:, 0],
        "dy": d[:, 1],
        "dz": d[:, 2],
        "strain": io.equivalent_strain(arrays["strain"]),
        **(
            {"contact_pressure": arrays["contact_pressure"]} if "contact_pressure" in arrays else {}
        ),
    }


def _xyz(p):
    try:
        return [round(p[0], 4), round(p[1], 4), round(p[2], 4)]
    except Exception:
        return None


def _point(points, index):
    try:
        p = points[index]
        return [round(p.x, 4), round(p.y, 4), round(p.z, 4)]
    except Exception:
        return None
