# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Fusion-style BROWSER panel on the left (replaces FreeCAD's tree while on).

Each row: expand arrow, eye (show/hide), icon, name. Click selects (also in the
3D view, and a selection made in the 3D view shows here), double-click edits a
sketch or construction plane or activates a body, hover lights the object up in
the 3D view, F2 or a second click on the selected row's name renames (after the
double-click time, like Fusion and Windows Explorer), Delete deletes, right click
opens Fusion's menu for that kind of row. A body with nothing solid in it yet is
not listed (Fusion has no body before the first solid feature). Structure:
browser_core.py; deleting goes through timeline_ops.py (one undo step, later steps
kept working where possible).
"""

import os
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import body_visibility, busy, change_log
from . import transactions, turns
from . import _remember, browser_core as core, direct_features_ui
from . import commands, components, deleted_need, doc_epoch, hover_ghost, in_pieces_ui, selectable, theme
from . import timeline_ops as ops
from . import log, neon_shell_paint as neon_paint, ui_icon, warn
from .compat import QtCore, QtGui, QtWidgets
from .inline_edit import InlineEditor
from . import mirror, pointer
from .i18n import tjoin, tr


def _neon(role, literal):
    """A painted colour of the browser: the literal in Dark and Light, the palette's `role`
    in Neon Lights (theme.neon)."""
    return QtGui.QColor(theme.neon(role, literal))


def _warning_text():
    if not neon_paint.on():
        return QtGui.QColor("#f2c440")
    from .neon_palette import mix

    return QtGui.QColor(mix(theme.neon("alert", "#f2c440"), theme.neon("text", "#ffffff"), 0.35))

ROLE_NODE = QtCore.Qt.UserRole
EYE = 18  # width of the eye area at the start of a row
RADIO = 14  # the activate mark at the end of a component row (Fusion's radio button)
# (wave 7, library-2) A colour mark on a component's row, before its activate ring
# (Fusion's Component Color Swatch): component_colors_ui registers a function here.
ROW_COLORS = []  # functions(node) -> "#rrggbb" or None
MARK = 9  # the mark's size
CYCLE_COLOR_COMMAND = "Fission180_CycleComponentColor"
META_VIEW = "Fission180.NamedView."
# Rows that can be dragged onto a component (or the design's row) to move them there, and
# the rows they can be dropped on.
DRAGGABLE = ("body", "component")
# the rows that carry a Selectable/Unselectable switch (selectable.py)
SELECTABLE_TYPES = core.BODY_TYPES | core.MESH_TYPES | core.COMPONENT_TYPES
DROP_TARGETS = ("component", "document")
# The SIMULATION workspace's rows (simulation_browser.py, beta 3) that can be renamed.
SIM_RENAMABLE = ("sim_study", "sim_item", "sim_document", "sim_loadcase")
# The MANUFACTURE workspace's rows (manufacture_browser.py, wave 7 cam): their kinds start with
# "sim_cam_" so they take the SIMULATION hooks below, which hand them to manufacture_browser.
SIM_RENAMABLE += ("sim_cam_setup", "sim_cam_op", "sim_cam_document")


def _manufacture_browser(doc=None):
    """manufacture_browser while the design is in the MANUFACTURE workspace, else None."""
    try:
        from . import manufacture_ui

        if not manufacture_ui.in_workspace(doc):
            return None
        from . import manufacture_browser

        return manufacture_browser
    except Exception as exc:
        warn("manufacture browser: %s" % exc)
        return None


# The ANIMATION workspace's rows (animation_browser.py, wave 7 animation): their kinds start
# with "sim_anim_", so they take the SIMULATION hooks below, which hand them to
# animation_browser (like MANUFACTURE's).
SIM_RENAMABLE += ("sim_anim_storyboard", "sim_anim_document")


def _animation_browser(doc=None):
    """animation_browser while the design is in the ANIMATION workspace, else None."""
    try:
        from . import animation_ui

        if not animation_ui.in_workspace(doc):
            return None
        from . import animation_browser

        return animation_browser
    except Exception as exc:
        warn("animation browser: %s" % exc)
        return None


# The GENERATIVE DESIGN workspace's rows (generative_browser.py): kinds starting with "sim_gen_", and the
# constraints, loads and load cases of its studies as SIMULATION shows them.
SIM_RENAMABLE += ("sim_gen_study", "sim_gen_outcome", "sim_gen_document")


def _generative_browser(doc=None):
    """generative_browser while the design is in the GENERATIVE DESIGN workspace, else None."""
    try:
        from . import generative_ui

        if not generative_ui.in_workspace(doc):
            return None
        from . import generative_browser

        return generative_browser
    except Exception as exc:
        warn("generative browser: %s" % exc)
        return None


def _simulation_tree(doc):
    """The study tree while the design is in the SIMULATION workspace, else None."""
    gen = _generative_browser(doc)  # GENERATIVE DESIGN workspace: its studies and outcomes
    if gen is not None:
        try:
            return gen.tree(doc)
        except Exception as exc:
            warn("generative browser: %s" % exc)
            return None
    anim = _animation_browser(doc)  # ANIMATION workspace: storyboards and components
    if anim is not None:
        try:
            return anim.tree(doc)
        except Exception as exc:
            warn("animation browser: %s" % exc)
            return None
    cam = _manufacture_browser(doc)  # MANUFACTURE workspace: its setups tree (wave 7 cam)
    if cam is not None:
        try:
            return cam.tree(doc)
        except Exception as exc:
            warn("manufacture browser: %s" % exc)
            return None
    try:
        from . import simulation_ui

        if not simulation_ui.in_workspace(doc):
            return None
        from . import simulation_browser

        return simulation_browser.tree(doc)
    except Exception as exc:
        warn("simulation browser: %s" % exc)
        return None


def _simulation_call(name, *args):
    """simulation_browser.<name>(*args), never raising."""
    try:
        from . import simulation_browser

        simulation_browser = _manufacture_browser() or simulation_browser  # (wave 7 cam)
        simulation_browser = _animation_browser() or simulation_browser  # (wave 7 animation)
        simulation_browser = _generative_browser() or simulation_browser

        return getattr(simulation_browser, name)(*args)
    except Exception as exc:
        warn("simulation browser: %s" % exc)
        return None


def _electronics_call(name, *args):
    """electronics_browser.<name>(*args) for the rows of electronics designs ("elec_..."), never raising."""
    try:
        from . import electronics_browser

        return getattr(electronics_browser, name)(*args)
    except Exception as exc:
        warn("electronics browser: %s" % exc)
        return None


def _is_electronics(node):
    return str(node["kind"]).startswith("elec_")


def _rename_mesh_body(doc, obj, text):
    """A mesh body's name is carried by every step of its history (mesh.py): one undo step."""
    from . import mesh

    doc.openTransaction("Rename %s" % obj.Label)  # no-tr
    try:
        mesh.rename_body(obj, text)
    except Exception as exc:
        warn("browser rename: %s" % exc)
    from . import transactions

    transactions.close(doc)
    try:
        App.closeActiveTransaction()
    except Exception:
        pass


def _isolated_names(doc):
    from . import components_ui

    return components_ui.ISOLATED.get(doc.Name if doc else None)


PROPERTIES_COMMAND = "Fission180_Properties"  # (wave 7) the component menu's Properties


def _is_isolate_target(doc, obj):
    """True when `obj` is what Isolate shows now (itself, or something around or inside
    it was isolated): its menu offers Exit Isolate. Anything else offers Isolate."""
    from . import components_ui

    try:
        return components_ui.is_isolate_target(doc, obj)
    except Exception:
        return True


def _used_up_bodies(doc):
    """Bodies a Combine (without Keep Tools) has used up: Fusion takes them out of the
    browser. While a body-tool dialog is open, the ones its own steps use up stay, so they
    can be picked here; those an earlier step used up stay out (bodies.unlisted)."""
    try:
        from . import bodies

        return bodies.unlisted(doc)
    except Exception:
        return set()


def _joints():
    from . import joints

    return joints


def _exchange_action(name, arg):
    """Save As DXF / Save As Mesh / Break Link (exchange_ui), run after the menu closed."""
    try:
        from . import exchange_core, exchange_ui

        getattr(exchange_ui, name)(arg)
    except exchange_core.ExchangeError as exc:
        commands.tell(str(exc))
    except Exception as exc:
        warn("%s: %s" % (name.replace("_", " "), exc))


def _from_partdown(doc, component):
    from . import partdown_ui

    return partdown_ui.can_update(doc, component)


def _update_partdown(component):
    from . import partdown_ui

    partdown_ui.update_now(component)


def _find_clay(node):
    from . import form_browser_ui

    form_browser_ui.look_at(node)


def _flat_pattern_export(obj):
    """Right-click a Flat Pattern > Export DXF (sheet metal, flatpattern_ui)."""
    try:
        from . import flatpattern_ui

        flatpattern_ui.export_dialog(obj)
    except Exception as exc:
        warn("flat pattern export: %s" % exc)


def _flat_pattern_edit(obj):
    """Right-click a Flat Pattern > Edit Flat Pattern: the face it is laid from."""
    try:
        if _locked(obj):
            return
        from . import flatpattern_ui

        flatpattern_ui.edit_dialog(obj)
    except Exception as exc:
        warn("edit flat pattern: %s" % exc)


def _flat_pattern_toggle(obj, prop):
    try:
        from . import flatpattern_ui

        flatpattern_ui.toggle(obj, prop)
    except Exception as exc:
        warn("flat pattern lines: %s" % exc)


def _locked(obj):
    """True (said next to the pointer) when `obj` is in a component linked to another design:
    it is not changed in place (Fusion: open the design, or Break Link)."""
    try:
        from . import design_insert

        reason = design_insert.locked_reason(obj)
    except Exception:
        return False
    if reason:
        commands.tell(reason)
    return bool(reason)


def _is_missing(obj):
    """A component inserted from another design whose file is not there."""
    try:
        from . import design_insert

        return _is_linked(obj) and not os.path.isfile(design_insert.source_path(obj))
    except Exception:
        return False


def _can_configure(obj):
    from . import configurations_ui

    return configurations_ui.offers_configure(obj)


def _configure(obj):
    from . import configurations_ui

    configurations_ui.configure_object(obj)


def _shows_configuration(obj):
    try:
        from . import design_insert

        return design_insert.configuration_of(obj) is not None
    except Exception:
        return False


def _switch_configuration(obj):
    from . import configurations_ui

    configurations_ui.switch_configuration(obj)


def _is_linked(obj):
    try:
        from . import design_insert

        return design_insert.is_linked(obj)
    except Exception:
        return False


# (beta 3 QA) a body being rebuilt: its right-click has the rebuild's own entries instead of
# Rebuild with Timeline (AI)... (which refused it: "the rebuild of ..."), as the 3D view's has
REBUILD_ENTRIES = (
    (tr("Compare with Reference"), "Fission180_CompareReference"),
    (tr("Finish Rebuild"), "Fission180_FinishRebuild"),
    (tr("Stop Rebuild..."), "Fission180_StopRebuild"),
)


def _rebuilt_body(obj):
    """Whether obj is the body a rebuild going on is made in."""
    try:
        from . import rebuild

        ref = rebuild.reference_for(obj)
        return (
            ref is not None
            and getattr(ref, "Shown", True)
            and getattr(ref, "TargetName", "") == obj.Name
        )
    except Exception:
        return False


def _settings_rows(doc):
    """Rows under Document Settings beside Units: the design's active sheet metal rule, once
    the design uses sheet metal (a click opens Sheet Metal Rules)."""
    try:
        from . import sheetmetal

        if sheetmetal.rules_object(doc) is None and not sheetmetal.sheet_metal_bodies(doc):
            return ()
        name = sheetmetal.active_rule_name(doc, components.active_component(doc))
        return (
            (
                "settings:sheet_metal",
                tr("Sheet Metal Rule: {name}", name=name),
                "sm_rules",
                "sheet_metal_rule",
                tr("Click to open Sheet Metal Rules"),
            ),
        )
    except Exception:
        return ()


def _plastic_rows(doc):
    """Rows under Document Settings: the plastic rule of the active component, once the
    design uses plastic rules (a click opens Assign Plastic Rule). plastic-1, wave 6."""
    try:
        from . import plastic

        if plastic.rules_object(doc) is None:
            return ()
        component = components.active_component(doc)
        name = plastic.assigned_rule_name(doc, component) or tr("none", about="no plastic rule")
        return (
            (
                "settings:plastic",
                tr("Plastic Rule: {name}", name=name),
                "pl_assign",
                "plastic_rule",
                tr("The active component's plastic rule. Click to assign one"),
            ),
        )
    except Exception:
        return ()


def _empty_body(body):
    """A body with nothing solid in it yet (bodies.is_empty: the one Create Sketch makes
    for a new design's first sketch): Fusion lists no body until the first solid feature.
    The body a rebuild is made in stays listed from the start (its right-click holds the
    rebuild's own entries, REBUILD_ENTRIES)."""
    try:
        from . import bodies, made_bodies

        if made_bodies.is_off(body):
            return True  # (a Mirror's copy, a Split's piece... while that step is suppressed)
        return bodies.is_empty(body) and not _rebuilt_body(body)
    except Exception:
        return False


def _is_surface_body(body):
    try:
        from . import surface

        return surface.is_surface_body(body)
    except Exception:
        return False


def _held_names(doc):
    """(names of the components grounded to their parent, names of the pinned ones)."""
    grounded, pinned = set(), set()
    try:
        joints = _joints()
        for part, why in joints.held_parts(doc):
            if joints.GROUNDED in why:
                grounded.add(part.Name)
            if joints.PINNED in why:
                pinned.add(part.Name)
    except Exception:
        pass
    return grounded, pinned


def _joint_row(row, obj):
    """What the browser's Joints / Joint Origins folders need to know about a joint."""
    kind = row.get("fission180_type") or ""
    if kind not in core.JOINT_TYPES and kind != "JointOrigin":
        return
    try:
        joints = _joints()
        if kind in ("Joint", "AsBuiltJoint"):
            row["joint_type"] = joints.fusion_type(obj)
            row["describe"] = joints.describe(obj)
            row["locked"] = joints.is_locked(obj)
        elif kind == "Tangent":
            from . import tangent

            row["describe"] = tangent.describe(obj)
        if ops.is_suppressed(obj):
            row["suppressed"] = True
        else:
            problem, reason = ops.problem(obj)
            if problem:
                row[problem] = reason
    except Exception:
        pass


def _in_place(obj):
    try:
        from . import design_insert

        return design_insert.in_place(obj)
    except Exception:
        return False


def _edit_in_place(what, obj):
    """Right-click a linked component > Edit In Place / Finish Edit In Place."""
    try:
        from . import edit_in_place_ui

        if what == "start":
            edit_in_place_ui.start(obj)
        else:
            edit_in_place_ui.finish(obj, keep=True)
    except Exception as exc:
        warn("Edit In Place: %s" % exc)


def _view_picks(doc):
    try:
        from . import selection_sets_ui

        return selection_sets_ui.current_picks(doc) if doc is not None else []
    except Exception:
        return []


def _selection_set_reselect(obj):
    try:
        from . import selection_sets_ui

        selection_sets_ui.reselect(obj)
    except Exception as exc:
        warn("selection set: %s" % exc)


def _selection_set_create(doc):
    """Right-click a component or body > Create Selection Set: of the selected rows (the
    right-click made the row the selection when it was not part of it)."""
    if doc is None or not commands.finish_open_dialog():
        return
    try:
        from . import selection_sets_ui

        selection_sets_ui.create(doc)
    except Exception as exc:
        warn("selection set: %s" % exc)


def _selection_set_update(obj, picks):
    if obj is None or not commands.finish_open_dialog():
        return
    try:
        from . import selection_sets_ui

        selection_sets_ui.update(obj, picks)
    except Exception as exc:
        warn("selection set: %s" % exc)


def _decal_copies(row, obj):
    """A decal is part of its component, so each copy of the component lists it too (Fusion);
    every row is the one decal."""
    try:
        from . import decal

        owner = components.container_of(obj)
        name = owner.Label if owner is not None else obj.Document.Label
        note = tr("The decal of {component}: a change here is a change in every copy", component=name)
        return [
            dict(row, component=copy.Name, copy_in=copy.Name, describe=note)
            for copy in decal.copies_of(obj)
        ]
    except Exception as exc:
        warn("browser: decals of copies: %s" % exc)
        return []


def _linked_row(row, obj):
    try:
        from . import design_insert

        row["linked"] = obj.Fission180LinkedFile
        row["out_of_date"] = design_insert.out_of_date(obj)
        row["in_place"] = design_insert.in_place(obj)
    except Exception:
        pass


def _selection_set_row(row, obj):
    try:
        from . import selection_sets

        row["describe"] = selection_sets.describe(obj)
    except Exception:
        pass


_ROWS = change_log.Kept()  # what each object's row says (change_log: read again once a change reaches it)
_BUILT = change_log.Same()  # the tree as last built: most changes change nothing a row says
_NO_ROW = "none"
FEW = 100  # so many rows to read: worth looking at every Origin once first (_origin_index)


def look_again(doc):
    """The panel's look while nothing happens: a few of the rows are read again, in case FreeCAD
    changed something without a word (change_log). True when one did."""

    def read(name):
        obj = doc.getObject(name)
        if obj is None:
            return None
        row = _read_row(doc, obj, None)
        return None if _asked_each_time(row) else row

    return _ROWS.look(doc, read)


def _read_row(doc, obj, origins):
    return _NO_ROW if _never_a_row(obj, origins) else _object_row(doc, obj, origins)


def _objects(doc):
    rows = []
    used_up = _used_up_bodies(doc)
    grounded, pinned = _held_names(doc)
    marker_hidden = _marker_hidden(doc)
    kept = _ROWS.values(doc)
    objects = [(obj.Name, obj) for obj in doc.Objects]
    origins = None
    if sum(name not in kept for name, _obj in objects) > FEW:
        origins = _origin_index(doc)  # (vex: each Origin looked at once, not per plane)
    for name, obj in objects:
        if name in used_up:
            continue
        try:
            row = kept.get(name)
            if row is None:
                row = _read_row(doc, obj, origins)
                if not _asked_each_time(row):
                    kept[name] = row
            if row is _NO_ROW:
                continue
            if marker_hidden and _in_hidden(obj, marker_hidden):
                continue  # a component made after the history marker does not exist yet
            row = dict(row, grounded=name in grounded, pinned=name in pinned)
            rows.append(row)
            if row["fission180_type"] == "Decal":
                rows += _decal_copies(row, obj)
        except Exception:
            continue
    _timeline_names(doc, rows)
    _instance_names(doc, rows)
    return rows


def _asked_each_time(row):
    """A row that says something the log of changes does not hear of: the state of a file on the
    disk, a rebuild that names its body in a text, sizes in the design's units, a mesh."""
    return row is not _NO_ROW and bool(
        "linked" in row
        or row.get("empty")
        or row["type_id"] in core.MESH_TYPES
        or row["fission180_type"] in ("FlatPattern", "SelectionSet")
    )


def _object_row(doc, obj, origins):
    """What an object's row says of it, all but what the whole design tells (used up, grounded)."""
    if obj.TypeId in ORIGIN_FEATURE_TYPES:
        return _origin_row(obj, origins)  # (thousands in a robot: the short way)
    parent = obj.getParentGeoFeatureGroup()
    visible = obj.ViewObject.Visibility if obj.ViewObject is not None else None
    if visible is not None and getattr(obj, "Role", None) in core.ORIGIN_ROLES:
        visible = _origin_visible(obj)
    elif visible is not None and body_visibility.is_body(obj):
        visible = body_visibility.body_shown(obj)  # its solid (a sketch may keep it on)
    container = components.container_of(obj)
    row = {
        "name": obj.Name,
        "label": obj.Label,
        "type_id": obj.TypeId,
        "visible": visible,
        "body": (
            parent.Name
            if parent is not None and parent.TypeId == "PartDesign::Body"
            else None
        ),
        "role": getattr(obj, "Role", None),
        "helper": getattr(obj, "Fission180Role", ""),  # made for a step (a Hole's sketch)
        "fission180_type": getattr(obj, "Fission180Type", ""),
        # The component the row is in (None: the root); a component's own row
        # carries its parent component, like any other member.
        "component": container.Name if container is not None else None,
    }
    if obj.TypeId in SELECTABLE_TYPES:  # Selectable/Unselectable (selectable.py)
        row["selectable"] = selectable.get(obj)
    _joint_row(row, obj)
    if row["fission180_type"] == "FlatPattern":  # sheet metal: the flat's size
        try:
            from . import design_units, flatpattern, sheetmetal_unfold

            # (wave 7) in the design's units: an inch design read millimetres
            row["describe"] = tr(
                "Flat {length} x {width}, {bends}",
                length=design_units.length_text(obj.FlatLength.Value, doc),
                width=design_units.length_text(obj.FlatWidth.Value, doc),
                bends=sheetmetal_unfold.bends_text(obj.BendCount),
            )
            wrong = flatpattern.trouble(obj)
            if wrong:
                row["describe"] += "\n" + wrong
        except Exception:
            pass
    try:
        from . import sketch_companions

        sketch = sketch_companions.owner(obj)
        if sketch is not None:  # listed under its sketch (Project to Surface, 3D)
            row["owner_sketch"] = sketch.Name
    except Exception:
        pass
    if obj.TypeId in core.MESH_TYPES:
        note = _mesh_note(obj)  # Fusion's warning beside a mesh body that is not closed
        if note:
            row[note[0]] = note[1]
        if _mesh_empty(obj):
            row["empty"] = True  # a half or part its step does not make now (mesh.py)
    if obj.TypeId in core.BODY_TYPES and _empty_body(obj):
        row["empty"] = True  # nothing solid yet: no row (Fusion, browser_core)
    if obj.TypeId in core.BODY_TYPES:
        features = direct_features_ui.rows(obj)  # (a design without history)
        if features:
            row["features"] = features
    if obj.TypeId in core.BODY_TYPES and _is_surface_body(obj):
        row["surface"] = True  # the surface icon (surface.py)
    if obj.TypeId in core.BODY_TYPES and getattr(obj, "Fission180SheetMetalRule", ""):
        row["sheet_metal"] = obj.Fission180SheetMetalRule  # bent-sheet icon (sheetmetal.py)
    if getattr(obj, "Fission180ComponentKind", "") == "SheetMetal":
        row["sheet_metal_component"] = True  # Type Sheet Metal (sheetmetal_component)
    if getattr(obj, "Fission180LinkedFile", ""):
        _linked_row(row, obj)  # an external component: its link icon, out of date
    if row["fission180_type"] == "SelectionSet":
        _selection_set_row(row, obj)
    if obj.TypeId == "Sketcher::SketchObject":
        from . import sketch_explain

        row["locked"] = sketch_explain.fully_constrained(obj)  # read, not solved
    if obj.TypeId in core.SKETCH_TYPES or obj.TypeId in core.CONSTRUCTION_TYPES:
        if ops.is_suppressed(obj):
            row["suppressed"] = True  # off, not broken: greyed, like Fusion
        else:
            kind, reason = ops.problem(obj)
            if kind:
                row[kind] = reason
    return row


ORIGIN_FEATURE_TYPES = ("App::Origin", "App::Line", "App::Plane", "App::Point")
# The timer's read of the design waits this many times as long as the last read took: on a
# design whose read takes a second (a VEX robot of 300 parts) dragging or driving a joint is
# not stopped by a read every half second; small designs (a read of 30 ms) are read as often
# as before. Commands still refresh the browser at once (refresh()).
POLL_PAUSE = 4.0


def _in_place_copy(body):
    """A linked component's copy body while the component is edited in place."""
    try:
        base = body.BaseFeature
        if base is None or getattr(base, "Fission180Type", "") != "LinkedCopy":
            return False
        return _in_an_edited(body.getParentGeoFeatureGroup())
    except Exception:
        return False


def _in_an_edited(holder):
    """`holder` is a component edited in place, or a row inside one that shows a component of
    its design (hidden with the copies in it: what is edited has its own row)."""
    from . import design_insert

    while design_insert.is_linked_row(holder):
        holder = holder.getParentGeoFeatureGroup()
    return holder is not None and design_insert.in_place(holder)


def _in_place_row(part):
    """A row of an inserted design's components while that design is edited in place."""
    try:
        if "Fission180LinkedOf" not in part.PropertiesList:
            return False
        return _in_an_edited(part)
    except Exception:
        return False


def _never_a_row(obj, origins=None):
    """Objects the browser never lists, passed over before their row is read (speed: a VEX
    robot of 300 parts has 6000 objects, most of them its occurrences' origins and copy
    steps; browser_core drops these rows anyway): a body's steps that change its solid, an
    occurrence's copy step, the origin planes / axes of a body inside a component (the
    component's own origin is listed, the root's shows a body's). `origins`:
    _origin_index (the answer for origin planes without asking FreeCAD for each)."""
    tid = obj.TypeId
    if tid == "PartDesign::FeatureBase" or core.only_in_the_timeline(tid, getattr(obj, "Fission180Type", "")):
        return True  # (most of what a dialog's OK shows, hides and computes: hundreds were read each time)
    if tid == "PartDesign::Body" and _in_place_copy(obj):
        return True  # (the copy a component edited in place shows otherwise: hidden)
    if tid == "App::Part" and _in_place_row(obj):
        return True
    if tid in ("PartDesign::Plane", "Part::Part2DObjectPython"):
        # (wave 7) a hidden reference to another component's face or plane: what a sketch
        # of the active component hangs on (components.REF_ROLE)
        if getattr(obj, "Fission180Role", "") == "ComponentRef":
            return True
    if tid == "Part::FeaturePython":
        return getattr(obj, "Fission180Type", "") == "InstanceCopy"
    if tid == "App::FeaturePython" and getattr(obj, "Fission180Type", "") == "ElecDesign":
        return True  # (electronics_browser makes its rows)
    if tid in ORIGIN_FEATURE_TYPES:
        known = origins.get(obj.Name) if origins else None
        if known is not None:
            return known[3]
        owner = obj.getParentGeoFeatureGroup()
        return (
            owner is not None
            and owner.TypeId == "PartDesign::Body"
            and owner.getParentGeoFeatureGroup() is not None
        )
    return False


def _row_data(node):
    """What a row's item keeps of its node: all but its children (the child items hold
    those). Qt copies an item's data in and out on every read, and the design's row held the
    whole tree: a robot's 3300 rows spent 0.25 s a refresh on that (speed, beta 3). What needs
    the children asks _with_children."""
    return {k: v for k, v in node.items() if k != "children"}


class _Row:
    """One row of the panel: its item, what the item was filled from (_row_data), its icon, the rows in it."""

    __slots__ = ("item", "data", "icon", "children")

    def __init__(self, item):
        self.item, self.data, self.icon, self.children = item, None, None, []


def _with_children(tree, node):
    """A row's node as the tree holds it, with its children (its item keeps none)."""
    if node is None or "children" in node:
        return node
    found = core.find(tree, node.get("key")) if tree is not None else None
    return found if found is not None else dict(node, children=[])


def _origin_index(doc):
    """{an Origin's or its plane / axis / point's name: (the Origin, the Origin's parent, the
    component it is in, never a row)}, worked out once per Origin for _never_a_row and
    _origin_row (a robot of 300 parts has 600 Origins and 4200 planes, axes and points)."""
    index = {}
    try:
        origins = doc.findObjects("App::Origin")
    except Exception:
        return index
    for origin in origins:
        try:
            parent = origin.getParentGeoFeatureGroup()
            container = parent
            while container is not None and container.TypeId != "App::Part":
                container = container.getParentGeoFeatureGroup()
            # a body's origin inside a component: not listed (the component's own is)
            hidden = (
                parent is not None
                and parent.TypeId == "PartDesign::Body"
                and parent.getParentGeoFeatureGroup() is not None
            )
            known = (origin, parent, container, hidden)
            index[origin.Name] = known
            for feature in origin.OriginFeatures:
                index[feature.Name] = known
        except Exception:
            continue
    return index


def _origin_row(obj, origins=None):
    """The row of an origin plane / axis / point (or of the Origin): what _objects reads for
    any object, without the questions that never apply to one (joints, sketches, meshes,
    sheet metal...): a robot of 300 parts lists 2400 of them. `origins`: _origin_index."""
    known = origins.get(obj.Name) if origins else None
    vobj = obj.ViewObject
    visible = vobj.Visibility if vobj is not None else None
    role = getattr(obj, "Role", None)
    if known is not None:
        origin, parent, container, _hidden = known
        if visible is not None and role in core.ORIGIN_ROLES:
            shown = origin.ViewObject
            visible = bool(visible and (shown is None or shown.Visibility))
    else:
        parent = obj.getParentGeoFeatureGroup()
        if visible is not None and role in core.ORIGIN_ROLES:
            visible = _origin_visible(obj)
        container = parent
        while container is not None and container.TypeId != "App::Part":
            container = container.getParentGeoFeatureGroup()
    return {
        "name": obj.Name,
        "label": obj.Label,
        "type_id": obj.TypeId,
        "visible": visible,
        "body": (
            parent.Name if parent is not None and parent.TypeId == "PartDesign::Body" else None
        ),
        "role": role,
        "fission180_type": getattr(obj, "Fission180Type", ""),
        "component": container.Name if container is not None else None,
        "grounded": False,
    }


def _component_rename(obj, text):
    """Renaming an occurrence renames the component (Fusion: all its occurrences take the
    new name); the ":n" after the name is the occurrence number, not part of the name."""
    from . import components_core

    base, number = components_core.split_instance_label(text)
    try:
        from . import instances

        if number is not None and (instances.is_instance(obj) or instances.has_instances(obj)):
            text = base
        # (a mirrored copy is a component of its own, the other hand of the part: renamed
        # alone, as the book's Steam Side Wall, made by mirroring the Power Side Wall)
        if instances.is_instance(obj) and not instances.is_mirrored(obj):
            source = instances.source_of(obj)
            if source is not None:
                return source, text
    except Exception:
        pass
    return obj, text


def _marker_hidden(doc):
    """Components the history marker hides (made after it): timeline_ops.hide_by_marker; and
    mesh steps after it (timeline_ops.follow_mesh_steps): their body is listed as it was."""
    return {o.Name for o in _ROLLED.of(doc)}


_ROLLED = change_log.Chosen(
    lambda o: (o.TypeId == "App::Part" and getattr(o, ops.ROLLED_HIDDEN, False)) or getattr(o, ops.ROLLED_BACK, False)
)
_NAMED = change_log.Chosen(lambda o: o.TypeId in core.SKETCH_TYPES | core.CONSTRUCTION_TYPES, shapes=False)
_NAMES = change_log.Once(errors=False, shapes=False)  # ... and what the timeline calls them


def _in_hidden(obj, hidden):
    if obj.Name in hidden:
        return True
    try:
        return any(c.Name in hidden for c in components.ancestors(obj))
    except Exception:
        return False


def _instance_names(doc, rows):
    """Fusion names every occurrence "<component>:<n>": once a component has instances
    (Paste, a pattern of components) its own row reads "<name>:1"; the instances carry
    their number in their own name."""
    try:
        from . import instances
    except Exception:
        return
    # one pass over the occurrences (not one per component: hundreds of occurrences)
    named = set()
    for part in _COPIES.of(doc):
        try:
            # copies the history marker hides do not exist at the marker (a pattern after it)
            if ops.hidden_by_marker(part):
                continue
            source = instances.source_of(part)
            if source is not None:
                named.add(source.Name)
        except Exception:
            continue
    for row in rows:
        if row["type_id"] != "App::Part" or row["name"] not in named:
            continue
        obj = doc.getObject(row["name"])
        try:
            if obj is None or instances.is_instance(obj):
                continue
            row["display"] = "%s:1" % obj.Label
        except Exception:
            continue


def _history_command(doc):
    try:
        from . import direct

        if doc is not None and direct.is_direct(doc):
            return "Fission180_CaptureDesignHistory"
    except Exception:
        pass
    return "Fission180_DoNotCaptureDesignHistory"


def _history_label(doc):
    try:
        from . import direct, direct_core

        return direct_core.history_menu_label(not direct.is_direct(doc))
    except Exception:
        return tr("Do Not Capture Design History")


def _can_remove(doc):
    try:
        from . import direct

        return doc is not None and not direct.is_direct(doc)
    except Exception:
        return True


def _run_command(name):
    try:
        if not commands.make_way_for(name):  # the running tool ends first (ribbon_ui.run)
            return
        Gui.runCommand(name)
    except Exception as exc:
        warn("%s failed: %s" % (name, exc))


def _mesh_empty(obj):
    try:
        from . import mesh

        return mesh.empty_piece(obj)
    except Exception:
        return False


def _mesh_note(obj):
    try:
        from . import mesh

        return mesh.browser_note(obj)
    except Exception:
        return None


def _is_copy(part):
    from . import instances

    return part.TypeId == "App::Part" and instances.is_instance(part)


_COPIES = change_log.Chosen(_is_copy, shapes=False)


def _timeline_names(doc, rows):
    """Sketches and construction are called what the timeline calls them ("Sketch 2",
    "Plane 1"), like Fusion, where both show one name; FreeCAD's labels ("Sketch001") are
    kept for looking rows up."""
    try:
        names = _NAMES.ask(doc, lambda: ops.display_names(doc, _NAMED.of(doc)))
        for row in rows:
            if row["name"] in names:
                row["display"] = names[row["name"]]
    except Exception as exc:
        _remember("info", "browser: FreeCAD's names shown: %s" % exc)  # no-tr


def _origin_of(feature):
    for parent in feature.InList:
        if parent.TypeId == "App::Origin":
            return parent
    return None


def _origin_visible(feature):
    """What you see: an origin plane shows only if it and its Origin are both on."""
    origin = _origin_of(feature)
    shown = feature.ViewObject.Visibility
    if origin is not None and origin.ViewObject is not None:
        shown = shown and origin.ViewObject.Visibility
    return bool(shown)


def _show_origin_feature(feature, visible, only=False):
    """Show/hide one origin plane/axis. FreeCAD shows them through their Origin, which
    shows all of them: turning one on alone turns the others off first."""
    origin = _origin_of(feature)
    if visible and origin is not None and origin.ViewObject is not None:
        if not origin.ViewObject.Visibility:
            if only:
                for other in origin.OriginFeatures:
                    if other is not feature and other.ViewObject is not None:
                        other.ViewObject.Visibility = False
            origin.ViewObject.Visibility = True
    feature.ViewObject.Visibility = visible
    if not visible and origin is not None and origin.ViewObject is not None:
        if not any(f.ViewObject.Visibility for f in origin.OriginFeatures if f.ViewObject):
            origin.ViewObject.Visibility = False


def units(doc):
    """Fusion's short unit name for the document ("mm")."""
    try:
        schema = doc.getEnumerationsOfProperty("UnitSystem").index(doc.UnitSystem)
    except Exception:
        try:
            schema = App.Units.getSchema()
        except Exception:
            return "mm"
    return core.unit_label(schema) or "mm"


def saved_views(doc):
    try:
        meta = doc.Meta
    except Exception:
        return []
    return sorted(k[len(META_VIEW) :] for k in meta if k.startswith(META_VIEW))


def _edit_object(obj):
    from . import taskui

    try:
        body = ops.body_of(obj)
        if body is not None:
            components.activate_body(body)  # and its component
    except Exception:
        pass
    taskui.edit_object(obj)


def _look(node):
    """Named Views > Top, Front, Right, Home: the ViewCube's own directions and Home."""
    try:
        from . import viewcube_ui

        viewcube_ui.look(node["key"].partition(":")[2].lower())
    except Exception:
        Gui.runCommand(node["object"])


def _sketch_show(name, sketch):
    from . import sketch_show

    getattr(sketch_show, name)(sketch)


def _sketch_shows(entry, sketch):
    from . import sketch_show

    if entry == "Show Profile":
        return sketch_show.profile_shown(sketch)
    return sketch_show.dimensions_shown(sketch)


def _save_copy_as(component):
    from . import save_copy_ui

    save_copy_ui.start(component)


def _add_to_my_library(part):
    from . import my_library_ui

    my_library_ui.add_component(part)


def _redefine_sketch_plane(sketch):
    from . import sketch_plane_ui

    sketch_plane_ui.start(sketch)


def _open_drawing(page):
    from . import drawing_ui

    drawing_ui.open_drawing(page)


def _drawing_settings(page):
    from . import drawing_sheets_ui

    drawing_sheets_ui.document_settings(page)


def _delete_drawings(doc, names):
    """Delete whole drawings (their views, dimensions and sheet), one undo step."""
    from . import drawing, drawing_sheets, drawing_ui

    tab = drawing_ui.active_tab()
    # every sheet of each drawing (drawing_sheets.py)
    pages = []
    for name in names:
        page = doc.getObject(name)
        if page is not None:
            for sheet in drawing_sheets.sheets(page):
                if sheet.Name not in pages:
                    pages.append(sheet.Name)
    for name in pages:
        page = doc.getObject(name)
        if page is not None:
            drawing_ui.close_tab(page)
    doc.openTransaction("Delete Drawing")  # no-tr
    try:
        for name in pages:
            page = doc.getObject(name)
            if page is not None:
                drawing.delete_drawing(page)
    except Exception as exc:
        warn("browser delete: %s" % exc)
    from . import transactions

    transactions.close(doc)
    try:
        App.closeActiveTransaction()
    except Exception:
        pass
    doc.recompute()
    drawing_ui.restore_tab(tab)


def _joint_action(name, obj):
    """A joint entry of the right-click menu (joints_ui does the work)."""
    from . import joints_ui

    getattr(joints_ui, name)(obj)


def _follow_active(doc):
    """Fusion's Active Component Visibility: what lies outside the active component is drawn
    see-through (component_look.py), following the active component as it changes."""
    try:
        from . import component_look

        component_look.update(doc)
    except Exception as exc:
        _remember("info", "component look: %s" % exc)  # no-tr


def _can_paste(doc, new):
    try:
        from . import clipboard_ui

        if new:  # (what was cut only moves: no Paste New of it)
            return clipboard_ui.has_components(doc) and not clipboard_ui.is_cut(doc)
        return clipboard_ui.has_anything(doc)
    except Exception:
        return False


def _clipboard_action(name, node, obj, selected_nodes, tree):
    """Copy / Cut / Paste / Paste New from the right-click menu (clipboard_ui does the
    work): Copy and Cut take the selected rows; Paste goes into the row's component (the
    design's row: the root)."""
    from . import clipboard_ui

    if name in ("copy", "cut"):
        picked = [tree._object(n) for n in selected_nodes if n["kind"] in ("body", "component")]
        picked = [o for o in picked if o is not None] or ([obj] if obj is not None else [])
        (clipboard_ui.cut if name == "cut" else clipboard_ui.copy)(picked)
        return
    into = obj if node["kind"] == "component" else None
    if node["kind"] == "body" and obj is not None:
        into = components.container_of(obj)
    clipboard_ui.paste(into=into, new=name == "paste_new")


def _double_click_ms():
    """The system's double-click time (Windows: 500 ms unless changed; Qt's default 400)."""
    try:
        return int(QtGui.QGuiApplication.styleHints().mouseDoubleClickInterval())
    except Exception:
        return 400


def _command_running():
    """A command's dialog is open or something is being edited (a sketch)."""
    try:
        if Gui.Control.activeDialog():
            return True
        gdoc = Gui.ActiveDocument
        return gdoc is not None and gdoc.getInEdit() is not None
    except Exception:
        return False


def _dialog_open():
    """A command's dialog is open (not just a sketch being edited: its menus stay whole)."""
    try:
        if not Gui.Control.activeDialog():
            return False
        from . import taskui

        if taskui.current() is not None:
            return True
        gdoc = Gui.ActiveDocument
        edit = gdoc.getInEdit() if gdoc is not None else None
        return not (edit is not None and edit.Object.TypeId == "Sketcher::SketchObject")
    except Exception:
        return False


def _later(fn, *args):
    def run():
        try:
            fn(*args)
        except ops.TimelineError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("browser: %s" % exc)

    QtCore.QTimer.singleShot(0, run)


def row_color(node):
    """The colour mark of a row (ROW_COLORS), or None."""
    for fn in ROW_COLORS:
        try:
            color = fn(node)
        except Exception:
            color = None
        if color:
            return color
    return None


def _cycle_color_offered():
    """Cycle Component Color shows while component colours do (Fusion)."""
    try:
        from . import component_colors_ui

        return bool(component_colors_ui.can_cycle())
    except Exception:
        return False


_NEON_WARNED = set()


def _neon_warn(what, exc):
    if what not in _NEON_WARNED:
        _NEON_WARNED.add(what)
        warn("browser: Neon Lights %s: %s" % (what, exc))


def theme_changed():
    """neon_shell_paint.theme_changed: the browser painted again in the look in use."""
    try:
        tree = widget()
        if tree is not None:
            tree.viewport().update()
    except RuntimeError:
        pass


class _RowDelegate(QtWidgets.QStyledItemDelegate):
    """Draws the eye between the expand arrow and the icon, like Fusion, and turns a
    click on it into show/hide."""

    def __init__(self, tree):
        super().__init__(tree)
        self.tree = tree

    def _node(self, index):
        return index.data(ROLE_NODE) if index.column() == 1 else None

    def eye_rect(self, rect):
        eye = QtCore.QRect(rect.left() + 1, rect.top() + (rect.height() - 16) // 2, 16, 16)
        return mirror.rect(self.tree, eye, rect)

    @staticmethod
    def has_radio(node):
        """Component rows and the design's row carry Fusion's activate mark."""
        return node is not None and node["kind"] in ("component", "document")

    def radio_rect(self, rect):
        """The activate mark: a ring at the end of the row, filled for the active one
        (Autodesk's API help: "the radio button to the right of a component node")."""
        ring = QtCore.QRect(
            rect.right() - RADIO - 6, rect.top() + (rect.height() - RADIO) // 2, RADIO, RADIO
        )
        return mirror.rect(self.tree, ring, rect)

    def mark_rect(self, rect):
        """The colour mark of a component's row: a small square before the ring."""
        left = rect.right() - RADIO - 6 - MARK - 4
        mark = QtCore.QRect(left, rect.top() + (rect.height() - MARK) // 2, MARK, MARK)
        return mirror.rect(self.tree, mark, rect)

    def units_rect(self, rect):
        """Fusion's Change Active Units button, at the end of the Units row while the mouse
        is over the row (wave 7: the row showed nothing to click)."""
        button = QtCore.QRect(rect.right() - 26, rect.top() + (rect.height() - 18) // 2, 22, 18)
        return mirror.rect(self.tree, button, rect)

    def _units_button(self, painter, option):
        painter.save()
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
            box = self.units_rect(option.rect)
            painter.setPen(QtGui.QPen(QtGui.QColor(theme.ACCENT or "#3fa9f5")))
            painter.setBrush(QtGui.QBrush(QtGui.QColor(theme.ACCENT or "#3fa9f5")))
            if neon_paint.on():  # a chamfered key instead of a rounded one
                painter.drawPath(neon_paint.chamfer_path(QtCore.QRectF(box), 4.0))
            else:
                painter.drawRoundedRect(QtCore.QRectF(box), 3, 3)
            # a pencil: a slanted bar with a point
            pen = QtGui.QPen(_neon("background", "#ffffff"))
            pen.setWidthF(2.2)
            pen.setCapStyle(QtCore.Qt.RoundCap)
            painter.setPen(pen)
            c = box.center()
            painter.drawLine(
                QtCore.QPointF(c.x() - 3, c.y() + 3), QtCore.QPointF(c.x() + 4, c.y() - 4)
            )
            pen.setWidthF(1.0)
            painter.setPen(pen)
            painter.drawLine(
                QtCore.QPointF(c.x() - 6, c.y() + 6), QtCore.QPointF(c.x() - 3, c.y() + 3)
            )
        finally:
            painter.restore()

    def _neon_ground(self, painter, option, rect):
        """A strip of the row left out of the shifted cell the style tints (under the eye,
        under the activate mark) in the row's selection or hover tint, as the indent before
        it (BrowserWidget.drawBranches)."""
        try:
            selected = bool(option.state & QtWidgets.QStyle.State_Selected)
            painter.fillRect(rect, neon_paint.colour("view", "#000000"))
            for tint in self.tree._neon_row_tint(selected, option.rect.top(), option.rect.bottom() + 1):
                painter.fillRect(rect, tint)
        except Exception as exc:
            _neon_warn("row tint", exc)  # no-tr

    def helpEvent(self, event, view, option, index):
        try:
            node = self._node(index)
            if (
                node is not None
                and node["kind"] == "units"
                and event.type() == QtCore.QEvent.ToolTip
                and self.units_rect(option.rect).contains(event.pos())
            ):
                QtWidgets.QToolTip.showText(event.globalPos(), tr("Change Active Units"), view)
                return True
            words = index.data()
            if event.type() == QtCore.QEvent.ToolTip and words and not index.data(QtCore.Qt.ToolTipRole):
                if view.sizeHintForIndex(index).width() > view.visualRect(index).width():  # (cut off: in full)
                    QtWidgets.QToolTip.showText(event.globalPos(), str(words), view)
                    return True
        except Exception:
            pass
        return super().helpEvent(event, view, option, index)

    def paint(self, painter, option, index):
        node = self._node(index)
        if node is None:
            return super().paint(painter, option, index)
        if neon_paint.on():  # Neon Lights: the row's tint under the eye too (no gap)
            self._neon_ground(painter, option, mirror.rect(self.tree, QtCore.QRect(
                option.rect.left(), option.rect.top(), EYE + 2, option.rect.height()), option.rect))
        if node["visible"] is not None:
            icon = ui_icon("eye" if node["visible"] else "eye_off")
            mode = QtGui.QIcon.Normal if node["visible"] else QtGui.QIcon.Disabled
            icon.paint(painter, self.eye_rect(option.rect), QtCore.Qt.AlignCenter, mode)
        if node["key"] == self.tree._view_hover:
            # The mouse is over this body (or what it holds) in the 3D view (Fusion lights
            # the browser row of what the mouse is over).
            painter.save()
            try:
                color = QtGui.QColor(theme.ACCENT or "#3fa9f5")
                color.setAlpha(70)
                painter.fillRect(option.rect, color)
            finally:
                painter.restore()
        radio = self.has_radio(node)
        mark = row_color(node) if radio else None  # (library-2: Component Color Swatch)
        shifted = QtWidgets.QStyleOptionViewItem(option)
        # no keyboard frame round the row used last (or, after a menu closed, round the first
        # one): it looked like the mouse over it
        shifted.state &= ~QtWidgets.QStyle.State_HasFocus
        room = (RADIO + 10 + (MARK + 4 if mark else 0)) if radio else 0
        shifted.rect = mirror.rect(self.tree, option.rect.adjusted(EYE + 2, 0, -room, 0), option.rect)
        if room and neon_paint.on():  # ... and under the activate mark at the end
            self._neon_ground(painter, option, mirror.rect(self.tree, QtCore.QRect(
                option.rect.right() - room + 1, option.rect.top(), room, option.rect.height()), option.rect))
        if node["status"] == "error":
            shifted.palette.setColor(QtGui.QPalette.Text, _neon("alert", "#ff8a80"))
        elif node["status"] == "warning":
            shifted.palette.setColor(QtGui.QPalette.Text, _warning_text())
        elif node["status"] == "suppressed":
            shifted.palette.setColor(QtGui.QPalette.Text, _neon("disabled", "#8a94a6"))
            font = QtGui.QFont(shifted.font)
            font.setStrikeOut(True)
            shifted.font = font
        super().paint(painter, shifted, index)
        if node["kind"] == "units" and option.state & QtWidgets.QStyle.State_MouseOver:
            self._units_button(painter, option)
        if node.get("locked"):
            self._padlock(painter, shifted, index)
        if node.get("unselectable"):
            self._no_pick(painter, shifted, index)
        if mark:
            painter.fillRect(self.mark_rect(option.rect), QtGui.QColor(mark))
        if radio or node["key"] == self.tree._drop_key:
            painter.save()
            try:
                painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
                if radio:
                    ring = self.radio_rect(option.rect).adjusted(2, 2, -2, -2)
                    pen = QtGui.QPen(
                        _neon("secondary", "#4da3ff")
                        if node["active"]
                        else _neon("text_dim", "#9aa4b5")
                    )
                    pen.setWidthF(1.4)
                    painter.setPen(pen)
                    painter.setBrush(
                        QtGui.QBrush(_neon("secondary", "#4da3ff"))
                        if node["active"]
                        else QtCore.Qt.NoBrush
                    )
                    if neon_paint.on():  # Neon Lights: a diamond, like its radio buttons
                        c = QtCore.QRectF(ring).center()
                        r = ring.width() / 2.0 + 0.5
                        painter.drawPolygon(QtGui.QPolygonF([
                            QtCore.QPointF(c.x(), c.y() - r), QtCore.QPointF(c.x() + r, c.y()),
                            QtCore.QPointF(c.x(), c.y() + r), QtCore.QPointF(c.x() - r, c.y()),
                        ]))
                    else:
                        painter.drawEllipse(ring)
                if node["key"] == self.tree._drop_key:
                    # A dragged body or component is over this row: it can be dropped here.
                    pen = QtGui.QPen(_neon("secondary", "#4da3ff"))
                    pen.setWidthF(1.5)
                    painter.setPen(pen)
                    painter.setBrush(QtCore.Qt.NoBrush)
                    painter.drawRoundedRect(option.rect.adjusted(1, 1, -2, -2), 3, 3)
            finally:
                painter.restore()

    def _padlock(self, painter, option, index):
        """Fusion's padlock over the bottom corner of a fully constrained sketch's icon."""
        try:
            opt = QtWidgets.QStyleOptionViewItem(option)
            self.initStyleOption(opt, index)
            style = self.tree.style()
            icon = style.subElementRect(QtWidgets.QStyle.SE_ItemViewItemDecoration, opt, self.tree)
            if icon.width() <= 0:
                return
            size = max(8, icon.width() * 5 // 8)
            from . import sketch_explain

            sketch_explain.paint_padlock(
                painter,
                QtCore.QRect(icon.right() - size + 3, icon.bottom() - size + 3, size, size),
            )
        except Exception:
            pass

    def _no_pick(self, painter, option, index):
        """Selectable/Unselectable: a small red no-entry mark over the bottom corner of an
        unselectable body's or component's icon (drawn here, like Fusion's browser shows one)."""
        try:
            opt = QtWidgets.QStyleOptionViewItem(option)
            self.initStyleOption(opt, index)
            style = self.tree.style()
            icon = style.subElementRect(QtWidgets.QStyle.SE_ItemViewItemDecoration, opt, self.tree)
            if icon.width() <= 0:
                return
            size = max(8, icon.width() * 5 // 8)
            box = QtCore.QRectF(
                icon.right() - size + 3.5, icon.bottom() - size + 3.5, size - 1, size - 1
            )
            painter.save()
            try:
                painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
                painter.setBrush(_neon("background", "#1e2430"))
                pen = QtGui.QPen(_neon("alert", "#ff5a52"))
                pen.setWidthF(max(1.4, size / 7.0))
                painter.setPen(pen)
                painter.drawEllipse(box)
                inset = box.width() * 0.22
                painter.drawLine(
                    QtCore.QPointF(box.left() + inset, box.bottom() - inset),
                    QtCore.QPointF(box.right() - inset, box.top() + inset),
                )
            finally:
                painter.restore()
        except Exception:
            pass

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        return QtCore.QSize(size.width() + EYE + 2 + RADIO + 10, max(size.height(), 24))

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(mirror.rect(self.tree, option.rect.adjusted(EYE + 22, 0, 0, 0), option.rect))

    def editorEvent(self, event, model, option, index):
        node = self._node(index)
        if node is None:
            return False
        if event.type() not in (
            QtCore.QEvent.MouseButtonPress,
            QtCore.QEvent.MouseButtonRelease,
            QtCore.QEvent.MouseButtonDblClick,
        ):
            return False
        pos = event.position().toPoint()
        if node["visible"] is not None and self.eye_rect(option.rect).contains(pos):
            if event.type() == QtCore.QEvent.MouseButtonRelease:
                key = node["key"]
                QtCore.QTimer.singleShot(0, lambda: self.tree.toggle_eye(key))
            return True
        if self.has_radio(node) and self.radio_rect(option.rect).contains(pos):
            if event.type() == QtCore.QEvent.MouseButtonRelease:
                key = node["key"]
                QtCore.QTimer.singleShot(0, lambda: self.tree.activate_key(key))
            return True
        if node["kind"] == "units" and self.units_rect(option.rect).contains(pos):
            if event.type() == QtCore.QEvent.MouseButtonRelease:
                QtCore.QTimer.singleShot(0, open_units_panel)
            return True
        return False


class BrowserWidget(QtWidgets.QTreeWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._view_picks = []  # the 3D view's selection when a menu opened (selection sets)
        self._right_picks = None  # ... taken at the right button's press
        self._menu_open = False
        self.setObjectName("Fission180Browser")
        self.setColumnCount(2)
        self.setHeaderHidden(True)
        self.setTreePosition(1)
        self.setColumnHidden(0, True)  # the eye is drawn in the row (see _RowDelegate)
        self.setIndentation(14)
        self.setIconSize(QtCore.QSize(16, 16))
        self.setMouseTracking(True)
        self.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        # A design dragged from the Data Panel can be dropped here (onto a component row:
        # into that component); data_panel_ui's drag watch takes those drops, the tree's own
        # drop handling never runs (its rows move by the mouse handling below).
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.header().setStretchLastSection(True)
        self.delegate = _RowDelegate(self)
        self.setItemDelegateForColumn(1, self.delegate)
        self._sig = None
        self._building = False
        self._syncing = False
        self._tree = None
        self._as_built, self._read = False, (None, None)  # the tree last read, its signature
        self._expanded = {
            "document",
            "bodies",
            "sketches",
            "settings",
            "construction",
            "canvases",
            "decals",
            "joints",  # new joints show at once
            "joint_origins",
            "contacts",
            "motion_studies",
            "drawings",
            "selection_sets",  # a new set shows at once
        }
        # Component rows and their Bodies / Sketches folders start open (keys are made per
        # component); this remembers the ones the user closed.
        self._collapsed = set()
        self._doc = None
        self._renaming = None
        self._hover = None
        self._hover_again = False  # the mouse may be on a row whose hover was put out: its next move lights it again
        self._view_hover = None  # row lit by a hover in the 3D view (its key)
        self._hover_due = False
        self._rows = {}  # key -> item, rebuilt with the tree
        # (item, object name, kind, key) of every row in tree order, made with the rows:
        # the selection sync reads these instead of each row's data, which Qt copies out on
        # every read (3300 rows: 14 ms every half second while idle, sweep S03-02)
        self._row_list = []
        self._synced = None  # what the rows were last matched to the 3D view's selection for (_sync_selection)
        self._chosen = 0  # moved with every change of the rows' own selection
        self.selectionModel().selectionChanged.connect(self._other_chosen)
        self._top = None  # the design's _Row, with all the others in it
        self._top_of = None  # ... and the design (its name) it is of
        self._handlers = {}
        self._busy = 0
        self._press = None  # (row key, pos) of a left press on a draggable row
        self._dragging = False
        self._drop_key = None  # row under a dragged body / component
        # A second click on the name of the selected row renames it (Fusion, Windows
        # Explorer), once the double-click time has passed without a double-click.
        self._click = None  # (row key, pos, is a second click) of a plain left press
        self._last_click = None  # key of the row the last plain click selected
        self._slow_key = None  # the row whose rename waits for the double-click time
        self._slow_timer = QtCore.QTimer(self)
        self._slow_timer.setSingleShot(True)
        self._slow_timer.timeout.connect(self._slow_rename)
        self.itemClicked.connect(self._clicked)
        self.itemDoubleClicked.connect(self._double_clicked)
        self.itemEntered.connect(self._entered)
        self.itemSelectionChanged.connect(self._selection_changed)
        self.itemExpanded.connect(lambda i: self._opened(i.data(1, ROLE_NODE)["key"]))
        self.itemCollapsed.connect(lambda i: self._closed(i.data(1, ROLE_NODE)["key"]))
        self.customContextMenuRequested.connect(self._menu)
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._tick)
        self._gate = doc_epoch.Gate(pause=doc_epoch.LOOK_PAUSE)  # the poll reads the design only after a change
        self._observer = None
        self._read_cost = 0.0  # how long the last read took (s), and when it ended
        self._read_end = 0.0
        # Quest: resting while VR's X panel is closed (rest()): nobody sees the rows
        self._resting = _REST["on"]  # (a browser made while it is closed starts resting)
        self._stale = self._resting  # rows not read while resting: False, True or "force"

    # -- Neon Lights: circuit-trace tree lines and a selection bar ------------------------------
    def drawRow(self, painter, options, index):
        super().drawRow(painter, options, index)
        if not neon_paint.on():
            return
        try:
            if self.selectionModel().isSelected(index):
                rect = QtCore.QRectF(options.rect)
                bar = QtCore.QRectF(0.0, rect.top() + 1.0, 3.0, rect.height() - 2.0)
                bar = mirror.rect(self.viewport(), bar)
                painter.save()
                try:
                    glow = neon_paint.colour("primary", alpha=0.35)
                    painter.fillRect(mirror.rect(self.viewport(), QtCore.QRectF(0.0, bar.top(), 6.0, bar.height())), glow)
                    painter.fillRect(bar, neon_paint.colour("primary"))
                finally:
                    painter.restore()
        except Exception as exc:
            _neon_warn("selection bar", exc)  # no-tr

    def drawBranches(self, painter, rect, index):
        if not neon_paint.on():
            return super().drawBranches(painter, rect, index)
        try:
            self._neon_branches(painter, rect, index)
        except Exception as exc:
            _neon_warn("tree lines", exc)  # no-tr
            super().drawBranches(painter, rect, index)

    def _neon_branches(self, painter, rect, index):
        """Tree lines as circuit traces: thin glowing lines with small square pads where a row
        joins, and a chamfered chevron on rows that open."""
        model = self.model()
        index = index.sibling(index.row(), 0)
        indent = float(self.indentation())
        chain = []  # the row and its ancestors, nearest first
        walk = index
        while walk.isValid():
            chain.append(walk)
            walk = walk.parent()
        right = float(rect.right()) + 1.0
        top, bottom = float(rect.top()), float(rect.bottom()) + 1.0
        mid_y = (top + bottom) / 2.0
        selected = self.selectionModel().isSelected(index)
        dim = neon_paint.colour("primary_dim")
        lit = neon_paint.colour("primary")
        painter.save()
        try:
            if mirror.on(self):  # (drawn from left to right, seen in a mirror)
                painter.translate(2 * rect.left() + rect.width(), 0)
                painter.scale(-1, 1)
            painter.setRenderHint(QtGui.QPainter.Antialiasing, False)
            # the row's selection or hover tint across the indent, in exactly the row's own
            # colour (Qt painted this area in another shade: brighter when selected, fainter
            # under the mouse; the view's colour first wipes it)
            painter.fillRect(QtCore.QRectF(rect), neon_paint.colour("view", "#000000"))
            for tint in self._neon_row_tint(selected, top, bottom):
                painter.fillRect(QtCore.QRectF(rect), tint)
            for level, item in enumerate(chain):
                x = right - indent * (level + 1) + indent / 2.0
                if x < rect.left():
                    break
                has_next = item.row() < model.rowCount(item.parent()) - 1
                line = QtGui.QPen(lit if (selected and level == 0) else dim, 1.0)
                painter.setPen(line)
                if level == 0:
                    painter.drawLine(QtCore.QPointF(x, top), QtCore.QPointF(x, bottom if has_next else mid_y))
                    painter.drawLine(QtCore.QPointF(x, mid_y), QtCore.QPointF(right - 2.0, mid_y))
                    pad = QtCore.QRectF(x - 1.5, mid_y - 1.5, 3.0, 3.0)
                    if model.hasChildren(item):
                        self._neon_chevron(painter, x, mid_y, self.isExpanded(item), lit)
                    else:
                        painter.fillRect(pad, lit if selected else dim)
                elif has_next:
                    painter.drawLine(QtCore.QPointF(x, top), QtCore.QPointF(x, bottom))
        finally:
            painter.restore()

    def _neon_row_tint(self, selected, top, bottom):
        """The layers of tint a row's cell shows in Neon Lights, to paint over the view's
        colour (as measured on screen): ::item:selected once when selected (neon_qss_shell);
        under the mouse ::item:hover once more on a selected row, twice on another (Qt lays
        its row hover under the cell's own); none for a plain row."""
        from . import neon_qss_shell

        layers = []
        if selected:
            layers.append(neon_paint.colour("primary", alpha=neon_qss_shell.ROW_SELECTED))
        viewport = self.viewport()
        if viewport.underMouse():
            y = viewport.mapFromGlobal(pointer.global_pos()).y()
            if top <= y < bottom:
                hover = neon_paint.colour("primary", alpha=neon_qss_shell.ROW_HOVER)
                layers += [hover] if selected else [hover, hover]
        return layers

    @staticmethod
    def _neon_chevron(painter, x, y, opened, colour):
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        box = QtCore.QRectF(x - 5.0, y - 5.0, 10.0, 10.0)
        painter.fillPath(neon_paint.chamfer_path(box, 2.5), neon_paint.colour("view", "#000000"))
        neon_paint.glow_path(painter, neon_paint.chamfer_path(box, 2.5), colour, 1.0, 0.6)
        path = QtGui.QPainterPath()
        if opened:
            path.moveTo(x - 2.5, y - 1.0)
            path.lineTo(x, y + 1.5)
            path.lineTo(x + 2.5, y - 1.0)
        else:
            path.moveTo(x - 1.0, y - 2.5)
            path.lineTo(x + 1.5, y)
            path.lineTo(x - 1.0, y + 2.5)
        painter.setPen(neon_paint.glow_pen(neon_paint.colour("primary_hot"), 1.4))
        painter.setBrush(QtCore.Qt.NoBrush)
        painter.drawPath(path)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, False)

    def start(self):
        doc_epoch.install()
        self.refresh()
        self._timer.start()
        if self._observer is None:
            widget = self

            class Observer:
                """3D view selection -> browser (deferred: no work inside FreeCAD's
                selection handling; once for all that is selected in one go: a box round 100
                parts takes 1900 faces and edges, and the browser read the whole selection
                again after each, 3 s)."""

                waiting = False

                def _later(self, *args):
                    if not self.waiting:
                        self.waiting = True
                        QtCore.QTimer.singleShot(30, self._now)

                def _now(self):
                    self.waiting = False
                    widget._sync_selection()

                def _hover(self, *args):
                    widget._hover_soon()

                addSelection = removeSelection = setSelection = clearSelection = _later
                setPreselection = removePreselection = _hover

            self._observer = Observer()
            try:
                Gui.Selection.addObserver(self._observer)
            except Exception as exc:
                warn("browser selection sync unavailable: %s" % exc)

    def stop(self):
        hover_ghost.hide()
        self._slow_stop()
        self._timer.stop()
        if self._observer is not None:
            try:
                Gui.Selection.removeObserver(self._observer)
            except Exception:
                pass
            self._observer = None

    # -- Quest: resting while nobody sees it (efficiency/qt-ui.md E8-03) ------------------------
    def rest(self, on):
        """On the Quest the browser is seen only in VR's X panel (vr_windows.REST_WHILE_X_CLOSED;
        never on a PC). While that is closed (on) the design is not read for rows nobody sees
        (25-45 ms per change on a 40-body design, and every 5 s while idle): refresh() and the
        poll only mark the rows stale, and still make the 3D view follow the active component
        (component_look: the dimming is seen in VR); the selection is not matched to rows.
        When it opens (off): the design read once (refresh), before VR mirrors the rows.
        Everything start() set up stays (the poll keeps ticking: it only compares a key)."""
        on = bool(on)
        if on == self._resting:
            return
        self._resting = on
        if on:
            return
        stale, self._stale = self._stale, False
        if stale:
            self.refresh(force=stale == "force")
        else:  # (nothing changed meanwhile: the doc_epoch key, as the poll trusts it)
            self._sync_selection()
        self._hover_soon()

    def _rest_read(self, key, force=False):
        """Resting: what a read would change outside the rows (the active component's look)."""
        self._stale = "force" if force or self._stale == "force" else True
        _follow_active(App.ActiveDocument)
        if key is not None:
            self._gate.done(key)

    # -- building ------------------------------------------------------------------
    def _opened(self, key):
        self._expanded.add(key)
        self._collapsed.discard(key)

    def _closed(self, key):
        self._expanded.discard(key)
        self._collapsed.add(key)

    def _of_a_board(self, key):
        """The 3D board of the ELECTRONICS workspace and its parts (hundreds of them) come folded."""
        try:
            part = self._doc.getObject(key.partition(":")[2])
            return bool(getattr(part, "ElecPart", "") or getattr(part, "ElecOwner", ""))
        except Exception:
            return False

    def _starts_open(self, key):
        if key in self._expanded:
            return True
        if key in self._collapsed:
            return False
        if key.startswith("sim_"):  # SIMULATION workspace (simulation_browser)
            return _simulation_call("starts_open", key) is True
        if key.startswith("elec:"):
            return _electronics_call("starts_open", key) is True
        if key.startswith("component:") and self._of_a_board(key):
            return False
        return key.startswith(("component:", "bodies:", "sketches:", "decals:"))

    def tree(self):
        doc = App.ActiveDocument
        self._doc = doc
        self._as_built = False  # (True: nobody writes into this tree after it was built)
        if doc is None:
            return core._node("document", tr("(no design open)"), "document", "document")
        sim = _simulation_tree(doc)  # SIMULATION workspace: the study tree (beta 3, sim-ui)
        if sim is not None:
            return sim
        body = commands.active_body()
        component = components.active_component(doc)
        from . import form_browser_ui

        what = (
            doc.Label,
            _objects(doc),
            units(doc),
            body.Name if body is not None else None,
            saved_views(doc),
            component.Name if component is not None else None,
            _settings_rows(doc) + _plastic_rows(doc),
        )
        if form_browser_ui.adds(doc) or _electronics_call("adds", doc):  # (they write their rows into the tree)
            tree = form_browser_ui.with_form(doc, core.build(*what))
            return _electronics_call("with_electronics", doc, tree) or tree
        self._as_built = True
        return _BUILT.ask(doc, what, lambda: core.build(*what))

    def _tick(self):
        turns.soon(self._poll, self, shows=True)

    def _poll(self):
        """The timer's tick: reads the design only when something may have changed since
        the last read (doc_epoch: on a design of 160 objects the read took 55 ms every
        500 ms while nothing happened)."""
        try:
            if doc_epoch.busy() or not self._gate.calm():
                return  # a long recompute runs the timers from inside it: read it once done
            key = doc_epoch.key()
            if self._resting:
                if key is None or self._gate.ready(key):
                    self._rest_read(key)
                return
            if key is not None and not self._gate.ready(key):
                self._sync_selection()
                doc = App.ActiveDocument
                if doc is None or doc_epoch.button_held() or not look_again(doc):
                    return  # (nothing was told: only a short look at a few rows)
            elif time.monotonic() - self._read_end < POLL_PAUSE * self._read_cost:
                return  # a big design (a robot: a read takes a second): not on every tick
            self.refresh()
        except Exception as exc:
            _remember("info", "browser poll: %s" % exc)  # no-tr

    def refresh(self, force=False):
        if self._busy:
            return
        if self._resting:
            self._rest_read(doc_epoch.key(), force)
            return
        try:
            if self._renaming is not None:
                return  # do not rebuild under the user's typing
            key = doc_epoch.key()  # (before reading: a change during the read is read again)
            started = time.monotonic()
            tree = self.tree()
            _follow_active(self._doc)
            if not self._as_built or self._read[0] is not tree:  # (the very same one: no row says anything new)
                self._read = (tree, core.signature(tree))
            sig = self._read[1]
            if key is not None:
                self._gate.done(key, time.monotonic() - started)
            if sig != self._sig or force:
                self._sig = sig
                self._tree = tree
                self._rebuild(tree, force)
            self._sync_selection()
            self._read_end = time.monotonic()
            self._read_cost = self._read_end - started
        except Exception as exc:
            _remember("info", "browser refresh skipped: %s" % exc)  # no-tr

    def _rebuild(self, tree, force=False):
        """The rows say what `tree` does. Those that say the same stay as they are, the others are filled again, and
        only a row that comes or goes is made or taken away: opening the dialog of a step and closing it made every
        row of a big design anew, twice, for the few that had changed (2026-12-29). `force`: every icon is looked at
        (another look of the program) and every row opened or closed as it should be."""
        # the design changed: a hovered row's ghost would show it as it was
        self._hover_out()
        self._building = True
        name = self._doc.Name if self._doc is not None else None
        try:
            self._row_list, self._rows = [], {}  # (an item that goes takes its Python side with it)
            same = self._top is not None and self._top_of == name and self._top.data["key"] == tree["key"]
            if not (same and self._follow_all(tree, force)):
                self._make_all(tree)
                self._top_of = name
            self._list_rows(self._top)
        finally:
            self._building = False
        self._hover_soon()  # a row the hover lit may be under another folder now

    def _make_all(self, tree):
        selected = {i.data(1, ROLE_NODE)["key"] for i in self.selectedItems()}
        self._top = None
        self.clear()
        self._top = self._add(None, tree)
        self._select_keys(self._top, selected)

    def _select_keys(self, row, keys):
        if row.data["key"] in keys:
            row.item.setSelected(True)
        for child in row.children:
            self._select_keys(child, keys)

    def _follow_all(self, tree, force):
        """False when that did not go: all of them are made again."""
        try:
            current = self.currentItem()
            key = current.data(1, ROLE_NODE)["key"] if current is not None else None
            current = None
            self._follow(self._top, tree, force)
            now = self.currentItem()
            if now is not None and now.data(1, ROLE_NODE)["key"] != key:
                self.selectionModel().clearCurrentIndex()  # (its row went: the keys are for no other row)
            return True
        except Exception as exc:  # (an item that is gone, say)
            _remember("info", "browser rows made again: %s" % exc)  # no-tr
            return False

    def _follow(self, row, node, force):
        data = _row_data(node)
        if data != row.data or (force and ui_icon(node["icon"]) is not row.icon):
            self._fill(row, data)
        kids = node["children"]
        come = [n["key"] for n in kids] != [child.data["key"] for child in row.children]
        if come:
            self._match(row, kids)
        for child, inside in zip(row.children, kids):
            self._follow(child, inside, force)
        if kids and (come or force) and row.item.isExpanded() != self._starts_open(data["key"]):
            row.item.setExpanded(not row.item.isExpanded())

    def _match(self, row, kids):
        """The rows in `row` are those of the nodes `kids`, each in its place."""
        plan = core.row_changes([child.data["key"] for child in row.children], [n["key"] for n in kids])
        gone, come = plan if plan is not None else (range(len(row.children)), range(len(kids)))
        for at in reversed(gone):
            row.children.pop(at)
            row.item.takeChild(at)
        for at in come:
            row.children.insert(at, self._add(row.item, kids[at], at))

    def _list_rows(self, row):
        self._rows[row.data["key"]] = row.item
        self._row_list.append((row.item, row.data["object"], row.data["kind"], row.data["key"]))
        for child in row.children:
            self._list_rows(child)

    def _add(self, parent, node, at=None):
        """A new row for `node` with all in it: in the item `parent` (None: the panel), at its place `at` there."""
        if at is None:
            item = QtWidgets.QTreeWidgetItem(parent if parent is not None else self)
        else:
            item = QtWidgets.QTreeWidgetItem()
            parent.insertChild(at, item)
        row = _Row(item)
        self._fill(row, _row_data(node))  # (vex: without its children)
        row.children = [self._add(item, child) for child in node["children"]]
        if self._starts_open(node["key"]):  # (vex: a new item is closed already)
            item.setExpanded(True)
        return row

    def _fill(self, row, node):
        item, before = row.item, row.data or {}
        row.data, row.icon = node, ui_icon(node["icon"])
        item.setData(1, ROLE_NODE, node)
        item.setIcon(1, row.icon)
        text = node["label"]
        if node["active"]:
            font = item.font(1)
            font.setBold(True)
            item.setFont(1, font)
            if node["kind"] == "body":
                text += "  ●"
            # A component's mark is the filled ring at the end of its row (the delegate).
        elif before.get("active"):
            item.setData(1, QtCore.Qt.FontRole, None)
        item.setText(1, text)
        tips = [node["tip"]] if node["tip"] else []
        if node.get("locked"):
            tips.append(tr("Fully constrained: nothing in it can move"))
        if node.get("unselectable"):
            tips.append(tr("Unselectable: it cannot be picked in the canvas (right-click to change)"))
        if node["visible"] is not None:
            tips.append(tr("Click the eye to show or hide"))
        if node["kind"] in ("component", "document") and not node["active"]:
            tips.append(tr("Click the ring at the end of the row to activate"))
        if tips or before:
            item.setToolTip(1, tjoin("\n", tips))

    def _items(self):
        return core.tree_items(self)  # (no QTreeWidgetItemIterator: PySide kept every one)

    def item_for(self, key):
        for item in self._items():
            if item.data(1, ROLE_NODE)["key"] == key:
                return item
        return None

    def labels(self):
        return [i.text(1) for i in self._items()]

    def row(self, label):
        """The row whose name is ``label``: the name it shows or FreeCAD's label (tests
        and Find)."""
        for item in self._items():
            node = item.data(1, ROLE_NODE)
            if label in (node["label"], item.text(1), node.get("object_label")):
                return item
        return None

    def eye_point(self, item):
        """Viewport point of a row's eye (for a click)."""
        rect = self.visualRect(self.indexFromItem(item, 1))
        return self.delegate.eye_rect(rect).center()

    def label_point(self, item):
        rect = self.visualRect(self.indexFromItem(item, 1))
        return mirror.point(self, QtCore.QPoint(rect.left() + EYE + 30, rect.center().y()), rect)

    def icon_point(self, item):
        """Viewport point of a row's icon (a double-click there activates a body)."""
        rect = self.visualRect(self.indexFromItem(item, 1))
        return mirror.point(self, QtCore.QPoint(rect.left() + EYE + 10, rect.center().y()), rect)

    def radio_point(self, item):
        """Viewport point of a component row's activate ring (for a click)."""
        rect = self.visualRect(self.indexFromItem(item, 1))
        return self.delegate.radio_rect(rect).center()

    # -- drag a body or component onto a component -----------------------------------
    def _node_at(self, pos):
        item = self.itemAt(pos)
        return (item, item.data(1, ROLE_NODE)) if item is not None else (None, None)

    def mousePressEvent(self, event):
        self._press = None
        right = False
        try:
            self._slow_stop()  # any press ends a rename a second click had started
            self._note_press(event)
            right = event.button() == QtCore.Qt.RightButton
            # what is selected in the 3D view before this press selects the row: a selection
            # set's Update Selection Set takes it (and the row's set is not selected over it)
            self._right_picks = _view_picks(self._doc) if right else None
            if event.button() == QtCore.Qt.LeftButton:
                pos = event.position().toPoint()
                item, node = self._node_at(pos)
                if node is not None and node["kind"] in DRAGGABLE:
                    rect = self.visualItemRect(item)
                    if not self.delegate.eye_rect(rect).contains(pos):
                        self._press = (node["key"], pos)
        except Exception as exc:
            warn("browser: %s" % exc)
        self._menu_open = right
        try:
            super().mousePressEvent(event)
        finally:
            self._menu_open = False

    def mouseDoubleClickEvent(self, event):
        # a double-click keeps doing its own thing (edit a sketch, activate a body): the
        # rename its first click may have started is dropped, and its last release is no
        # click of its own
        try:
            self._slow_stop()
            self._click = None
            self._last_click = None
        except Exception as exc:
            warn("browser: %s" % exc)
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        try:
            if self._press is not None and event.buttons() & QtCore.Qt.LeftButton:
                pos = event.position().toPoint()
                if self._dragging or (pos - self._press[1]).manhattanLength() > 12:
                    self._dragging = True
                    _item, node = self._node_at(pos)
                    key = node["key"] if node is not None and node["kind"] in DROP_TARGETS else None
                    if key == self._press[0]:
                        key = None
                    if key != self._drop_key:
                        self._drop_key = key
                        self.viewport().update()
                    return  # a dragged row does not stretch the selection
        except Exception as exc:
            warn("browser: %s" % exc)
        super().mouseMoveEvent(event)
        if self._hover_again and event.buttons() == QtCore.Qt.NoButton:
            self._hover_again = False
            item = self.itemAt(event.position().toPoint())
            if item is not None:
                self._entered(item, 1)

    def mouseReleaseEvent(self, event):
        dragging, press, key = self._dragging, self._press, self._drop_key
        self._dragging, self._press, self._drop_key = False, None, None
        click, self._click = self._click, None
        if dragging:
            self._last_click = None  # a drag is no click
            self.viewport().update()
            try:
                # (wave 7) the row under the pointer NOW is where it lands: the tree is
                # rebuilt and expanded again after every drop, and a second drag landed on
                # the row that was lit before the rows moved (book parity report, Gear Train)
                _item, under = self._node_at(event.position().toPoint())
                if under is not None and under["kind"] in DROP_TARGETS:
                    key = under["key"] if press is None or under["key"] != press[0] else None
            except Exception as exc:
                warn("browser drag: %s" % exc)
            try:
                moving = [i.data(1, ROLE_NODE) for i in self.selectedItems()]
                moving = [n for n in moving if n["kind"] in DRAGGABLE]
                pressed = core.find(self._tree, press[0]) if self._tree is not None else None
                if pressed is not None and pressed["key"] not in [n["key"] for n in moving]:
                    moving = [pressed]
                target = core.find(self._tree, key) if key and self._tree is not None else None
                if target is not None and moving:
                    _later(self.move_to, moving, target)
            except Exception as exc:
                warn("browser drag: %s" % exc)
            return
        super().mouseReleaseEvent(event)
        try:
            self._note_release(click, event)
        except Exception as exc:
            warn("browser: %s" % exc)

    # -- a second click on the selected row's name renames it --------------------------------
    def _on_name(self, item, node, pos):
        """Whether a viewport point is on a row's name: not on its expand arrow, eye, icon or
        activate ring (a click there does what it always did)."""
        rect = self.visualRect(self.indexFromItem(item, 1))
        x = mirror.point(self, pos, rect).x()
        if not rect.contains(pos) or x < rect.left() + EYE + 22:  # (where the field opens)
            return False
        if self.delegate.has_radio(node) and x >= rect.right() - RADIO - 8:
            return False
        return True

    def _selected_keys(self):
        return [(i.data(1, ROLE_NODE) or {}).get("key") for i in self.selectedItems()]

    def _note_press(self, event):
        """A plain left press on a row's name is a click to look at on its release; any
        other press (right button, Ctrl or Shift, the eye, a double-click's) is no click,
        so the click after it is a first click again."""
        self._click = None
        plain = (
            event.type() == QtCore.QEvent.MouseButtonPress
            and event.button() == QtCore.Qt.LeftButton
            and event.modifiers() == QtCore.Qt.NoModifier
        )
        pos = event.position().toPoint()
        item, node = self._node_at(pos) if plain else (None, None)
        if node is None or not self._on_name(item, node, pos):
            self._last_click = None
            return
        again = core.second_click(
            node["key"],
            node["kind"],
            self._last_click,
            self._selected_keys(),
            True,
            self.RENAMABLE + SIM_RENAMABLE,
        )
        self._click = (node["key"], pos, again)

    def _note_release(self, click, event):
        """The release of a plain click on a row: that row is the last click (if it is the only
        one selected now); a second click on it starts the rename, after the double-click time
        (like Qt's own SelectedClicked: a double-click arriving first drops it)."""
        self._last_click = None
        if click is None or event.button() != QtCore.Qt.LeftButton:
            return
        key, at, again = click
        pos = event.position().toPoint()
        _item, node = self._node_at(pos)
        if node is None or node["key"] != key:
            return
        if (pos - at).manhattanLength() >= QtWidgets.QApplication.startDragDistance():
            return  # the mouse moved away: a drag, not a click
        if self._selected_keys() != [key]:
            return
        self._last_click = key
        if again:
            self._slow_key = key
            self._slow_timer.start(_double_click_ms())

    def _slow_stop(self):
        self._slow_key = None
        self._slow_timer.stop()

    def _slow_rename(self):
        """The double-click time after a second click has passed: rename the row in place
        (Rename's own code), unless something else happened meanwhile."""
        key, self._slow_key = self._slow_key, None
        try:
            if key is None or self._renaming is not None or self._busy or self._doc is None:
                return
            if not self.isVisible() or _command_running():
                return  # a click on a row while a command is open is a pick for it (Fusion)
            item = self.item_for(key)
            if item is None or self._selected_keys() != [key]:
                return  # the row went, or something else got selected meanwhile
            self.rename(item)
        except Exception as exc:
            warn("browser rename: %s" % exc)

    def move_to(self, nodes, target_node):
        """Move bodies / components into the component of ``target_node`` (the design's
        row: the root). Fusion: drag a body onto a component in the browser."""
        from . import components_ui

        doc = self._doc
        if doc is None or not commands.finish_open_dialog():
            return
        target = self._object(target_node) if target_node["kind"] == "component" else None
        objs = [self._object(n) for n in nodes if n["kind"] in DRAGGABLE]
        components_ui.move_objects(doc, [o for o in objs if o is not None], target)
        self.refresh(force=True)

    # -- selection: browser <-> 3D view ----------------------------------------------
    def _other_chosen(self, *_args):
        self._chosen += 1

    def _sync_selection(self):
        if self._building or self._syncing or self._resting:
            return  # (resting: the rows are matched to the selection when it wakes)
        try:
            names = set()
            for sel in Gui.Selection.getSelectionEx():
                if sel.SubElementNames and any(sel.SubElementNames):
                    continue  # a face or edge: Fusion does not light up the browser
                names.add(sel.ObjectName)
        except Exception:
            return
        # SIMULATION workspace: a constraint's or load's row selects the faces it is on, not an
        # object; its row stays selected while the view's selection is just what the selected
        # rows lit up (several rows picked with Ctrl stay picked for Delete)
        sim_rows = [
            item.data(1, ROLE_NODE)
            for item in self.selectedItems()
            if (item.data(1, ROLE_NODE) or {}).get("kind") == "sim_item"
        ]
        keep = (_simulation_call("keep_selected", self._doc, sim_rows) or set()) if sim_rows else ()
        same = self._synced  # (asked at every tick: every row of a big design, though nothing was chosen)
        if not sim_rows and same is not None and same[0] == names and same[1] == self._chosen:
            if same[2] is self._row_list:
                return
        self._synced = None
        self._syncing = True
        self.blockSignals(True)
        changed, wanted = [], []
        try:
            for item, name, kind, key in self._row_list:
                want = name in names and kind not in ("view", "saved_view")
                if kind == "sim_item":
                    want = key in keep
                if want:
                    wanted.append(item)
                if item.isSelected() != want:
                    changed.append((item, want))
            if len(changed) < 50:
                for item, want in changed:
                    item.setSelected(want)
            else:
                self._select_rows(wanted)
        finally:
            self.blockSignals(False)
            self._syncing = False
        if changed:
            # selected from elsewhere (the 3D view, the timeline): the next click on a row
            # is a first click, it selects (it does not rename)
            self._last_click = None
        self._synced = names, self._chosen, self._row_list  # (chosen: with what was just chosen here)

    def _select_rows(self, items):
        """Exactly these rows selected, in one go: one at a time Qt goes through all that are selected for each."""
        chosen, rows = QtCore.QItemSelection(), []
        for item in items:
            index = self.indexFromItem(item, 0)
            if rows and index.row() == rows[-1].row() + 1 and index.parent() == rows[-1].parent():
                rows[1:] = [index]
                continue
            if rows:
                chosen.select(rows[0], rows[-1])
            rows = [index]
        if rows:
            chosen.select(rows[0], rows[-1])
        flags = QtCore.QItemSelectionModel
        self.selectionModel().select(chosen, flags.ClearAndSelect | flags.Rows)

    def _selection_changed(self):
        """Rows picked in the browser are selected in the 3D view too."""
        if self._building or self._syncing or self._doc is None:
            return
        if self._last_click is not None and self._selected_keys() != [self._last_click]:
            self._last_click = None  # (keys, Ctrl+A ...): the next click is a first click
        self._syncing = True
        try:
            Gui.Selection.clearSelection()
            clay = [i.data(1, ROLE_NODE) for i in self.selectedItems()]
            clay = [n for n in clay if n["kind"] == "form_body"]
            if clay:
                from . import form_browser_ui

                form_browser_ui.pick(clay)
            for item in self.selectedItems():
                node = item.data(1, ROLE_NODE)
                if node["kind"] == "form_body" or _is_electronics(node):
                    continue
                if str(node["kind"]).startswith("sim_"):  # SIMULATION workspace
                    for obj, subs in _simulation_call("selection", self._doc, node) or []:
                        if subs:
                            Gui.Selection.addSelection(obj, subs)
                        else:
                            Gui.Selection.addSelection(self._doc.Name, obj.Name)
                    continue
                if node["kind"] == "direct_feature":
                    if self._object(node) is not None:
                        direct_features_ui.select(self._object(node), node["feature"])
                    continue
                if node["kind"] == "drawing":
                    # (not in the 3D view; FreeCAD would bring the drawing's tab to the
                    # front when it is selected, even for a right-click > Delete)
                    continue
                if node["kind"] == "selection_set":
                    # Fusion: a click on a selection set selects its things again
                    obj = self._object(node)
                    if obj is not None and not self._menu_open:
                        _selection_set_reselect(obj)
                    continue
                obj = self._object(node)
                if obj is not None:
                    Gui.Selection.addSelection(self._doc.Name, obj.Name)
        except Exception as exc:
            warn("browser: %s" % exc)
        finally:
            self._syncing = False

    def _hover_out(self):
        """The ghost goes. The row under the mouse stays the same one after most changes, and of such a row Qt does
        not say again that the mouse came to it (itemEntered): the mouse's next move asks."""
        hover_ghost.hide()
        self._hover, self._hover_again = None, True

    def _entered(self, item, column):
        """Hover: light the object up in the 3D view, like Fusion; a hidden body, component
        or mesh body shows as a faint ghost (hover_ghost)."""
        try:
            if _is_electronics(item.data(1, ROLE_NODE)):
                return  # (nothing of it to light up in the 3D view)
            obj = self._object(item.data(1, ROLE_NODE))
            if obj is self._hover:
                return
            Gui.Selection.clearPreselection()
            self._hover = obj
            node = item.data(1, ROLE_NODE)
            if str(node["kind"]).startswith("sim_"):  # SIMULATION workspace: the item's face
                target = _simulation_call("hover", self._doc, node)
                if target:
                    Gui.Selection.setPreselection(*target)
                return
            if obj is not None and obj.ViewObject is not None and obj.ViewObject.Visibility:
                Gui.Selection.setPreselection(obj, "")
            hover_ghost.show(obj)
        except Exception:
            pass

    # -- hover in the 3D view -> the row lights up ----------------------------------------
    def _hover_soon(self):
        """FreeCAD's preselection changed: look at it a moment later (never inside its
        handling; a quick mouse sweep over many faces is looked at once)."""
        if self._hover_due or self._resting:
            return
        self._hover_due = True
        QtCore.QTimer.singleShot(30, self._sync_hover)

    def hover_chain(self):
        """Names of what the mouse is over in the 3D view, outermost first, a step's body
        after the step (browser_core.hover_row)."""
        pre = Gui.Selection.getPreselection()
        root = getattr(pre, "Object", None)
        if root is None or self._doc is None or root.Document.Name != self._doc.Name:
            return []
        names = list(getattr(pre, "SubElementNames", []) or [])
        sub = names[0] if names else ""
        objects = [root]
        if sub:
            try:
                objects = list(root.getSubObjectList(sub)) or [root]
            except Exception:
                objects = [root]
        from . import bodies

        chain = []
        for obj in objects:
            chain.append(obj.Name)
            body = bodies.body_of(obj)
            if body is not None and body is not obj:
                chain.append(body.Name)
        return chain

    def _sync_hover(self):
        self._hover_due = False
        try:
            key = None
            if self._tree is not None and self.isVisible():
                key = core.hover_row(self._tree, self.hover_chain())
                if key is not None:
                    key = core.shown_row(self._tree, key, self._row_open)
        except Exception:
            key = None  # the object went (deleted, undone) between the hover and now
        if key != self._view_hover:
            self._view_hover = key
            self.viewport().update()

    def _row_open(self, key):
        item = self._rows.get(key)
        return item is None or item.isExpanded()

    def view_hover(self):
        """Key of the row the 3D view's hover lights, or None (tests)."""
        return self._view_hover

    def leaveEvent(self, event):
        hover_ghost.hide()
        if self._hover is not None:
            self._hover = None
            try:
                Gui.Selection.clearPreselection()
            except Exception:
                pass
        super().leaveEvent(event)

    # -- actions -------------------------------------------------------------------
    def _object(self, node):
        if node is None or node["kind"] in ("view", "saved_view"):
            return None
        return self._doc.getObject(node["object"]) if self._doc and node["object"] else None

    @busy.says(lambda self, node, visible, refresh=True: tr("Showing") if visible else tr("Hiding"))
    def _set_visible(self, node, visible, refresh=True):
        node = _with_children(self._tree, node)  # (vex: a row's item keeps no children)
        if any(n["kind"] == "form_body" for n in core.walk(node)):  # (the open form's bodies)
            from . import form_browser_ui

            form_browser_ui.eye(node, visible)
        targets = [n for n in core.walk(node) if n["object"] and n["visible"] is not None]
        if visible:
            # a sketch or plane that is off in the timeline (suppressed, or after the marker)
            # does not exist there (Fusion): its eye shows nothing and says why
            tl = _timeline_of(self._doc)
            why = _off_in_timeline(self._doc, self._object(node), tl)
            if why:
                commands.tell(why)
                return
            targets = [
                n for n in targets if not _off_in_timeline(self._doc, self._object(n), tl)
            ]
        if node["kind"] == "component":
            targets = self._component_eye(node, targets, visible)
        for n in targets:
            obj = self._doc.getObject(n["object"]) if self._doc else None
            if obj is None or obj.ViewObject is None:
                continue
            if n["kind"] == "origin":
                _show_origin_feature(obj, visible, only=node["kind"] == "origin")
            else:
                # bodies and sketches the Fusion way: a sketch shows on its own, even in a
                # hidden body (body_visibility)
                body_visibility.set_shown(obj, visible)
        if refresh:
            self._refresh_soon()

    def _shows(self, node):
        """Whether a row's object is shown now (not the row's state at the last rebuild: a
        component hidden just before took the rows inside it along)."""
        obj = self._object(node)
        try:
            if obj is not None and body_visibility.is_body(obj):
                return body_visibility.body_shown(obj)
            if obj is not None and obj.ViewObject is not None and node["kind"] != "origin":
                return bool(obj.ViewObject.Visibility)
        except Exception:
            pass
        return bool(node["visible"])

    @busy.says(lambda self, nodes, visible: tr("Showing") if visible else tr("Hiding"))
    def _set_visible_rows(self, nodes, visible):
        """Show / Hide (or an eye) on several selected rows: each takes `visible`, the new
        state of the row clicked (Fusion). Rows already that way are left alone (a hidden
        component keeps what it remembers to show again)."""
        if self._tree is None:
            return
        fresh = [core.find(self._tree, n["key"]) for n in nodes if n is not None]
        rows = core.eye_rows(core.with_depth(self._tree, [n for n in fresh if n is not None]))
        changed = 0
        for row in rows:
            node = core.find(self._tree, row["key"])
            if node is None or self._shows(node) == visible:
                continue
            self._set_visible(node, visible, refresh=False)
            changed += 1
        if changed > 1:
            log("%s %d rows" % ("showed" if visible else "hid", changed))
        self._refresh_soon()

    def _eye_targets(self, node):
        """The rows an eye click changes: every selected row with an eye when the clicked
        row is one of several selected (Fusion), else the row alone."""
        selected = [i.data(1, ROLE_NODE) for i in self.selectedItems()]
        rows = core.menu_targets(node, selected)
        return [n for n in rows if n is not None and n.get("visible") is not None] or [node]

    # what a component hid with its eye, to show again: {(document, component): {names}}
    _eye_memory = {}

    def _component_eye(self, node, targets, visible):
        """Fusion: a component's eye hides the component and shows it again as it was; what
        is inside keeps its own eyes. Showing every row under it turned on its origin planes
        and the sketches its extrudes had hidden (they then took the clicks in the view)."""
        from . import eye_memory

        key = (self._doc.Name if self._doc is not None else "", node["object"])
        comp = self._doc.getObject(node["object"]) if self._doc is not None else None
        if not visible:
            shown = {n["object"] for n in targets if n["visible"]}
            type(self)._eye_memory[key] = shown
            if comp is not None:  # (kept in the design too: it outlives a reopen)
                eye_memory.remember(comp, shown)
            return targets
        shown = type(self)._eye_memory.pop(key, None)
        if shown is None:
            shown = eye_memory.recall(comp)
        if comp is not None:
            eye_memory.forget(comp)
        if shown is None:  # hidden some other way (or an older design): not the extras
            hidden = ("origin", "sketch", "sketch_curves", "construction")
            return [n for n in targets if n is node or n["kind"] not in hidden]
        return [n for n in targets if n is node or n["object"] in shown]

    def _rename_key(self, key):
        item = self.item_for(key)
        if item is not None:
            self.rename(item)

    def toggle_eye(self, key):
        """The eye of a row was clicked; with several rows selected and this one among them,
        all of them take its new state."""
        try:
            node = core.find(self._tree, key) if self._tree is not None else None
            if node is None or node["visible"] is None:
                return
            if str(node["kind"]).startswith("sim_anim_"):  # ANIMATION workspace: Show/Hide
                _simulation_call("toggle_eye", self, node)
                return
            rows = self._eye_targets(node)
            if len(rows) > 1:
                self._set_visible_rows(rows, not node["visible"])
            else:
                self._set_visible(node, not node["visible"])
        except Exception as exc:
            warn("browser: %s" % exc)

    def selectionCommand(self, index, event=None):
        """A click on a row's eye or activate ring leaves the selection as it is (Qt would
        make the row the only selected one at the release when it was selected already:
        then the eye of one of several selected bodies could not act on them all)."""
        try:
            kinds = (
                QtCore.QEvent.MouseButtonPress,
                QtCore.QEvent.MouseButtonRelease,
                QtCore.QEvent.MouseButtonDblClick,
            )
            if event is not None and event.type() in kinds and self._on_mark(event):
                return QtCore.QItemSelectionModel.NoUpdate
        except Exception as exc:
            warn("browser: %s" % exc)
        return super().selectionCommand(index, event)

    def _on_mark(self, event):
        """Whether a mouse event is on a row's eye or activate ring."""
        pos = event.position().toPoint()
        item = self.itemAt(pos)
        node = item.data(1, ROLE_NODE) if item is not None else None
        if node is None:
            return False
        rect = self.visualRect(self.indexFromItem(item, 1))
        if node["visible"] is not None and self.delegate.eye_rect(rect).contains(pos):
            return True
        return self.delegate.has_radio(node) and self.delegate.radio_rect(rect).contains(pos)

    def _clicked(self, item, column):
        node = item.data(1, ROLE_NODE)
        self._hover_out()  # the click acts on the row: the ghost has done its job
        try:
            if column == 0 and node["visible"] is not None:
                self._set_visible(node, not node["visible"])
                return
            if node["kind"] == "view":
                _look(node)
            elif node["kind"] == "saved_view":
                self._go_to_view(node["object"])
            elif node["kind"] == "units":
                _later(open_units_panel)
            elif node["kind"] == "sheet_metal_rule":
                _later(lambda: Gui.runCommand("Fission180_SheetMetalRules"))
            elif node["kind"] == "plastic_rule":
                _later(lambda: Gui.runCommand("Fission180_AssignPlasticRule"))
        except Exception as exc:
            warn("browser: %s" % exc)

    def _double_clicked(self, item, column):
        node = item.data(1, ROLE_NODE)
        try:
            if str(node["kind"]).startswith("sim_"):  # SIMULATION workspace (simulation_browser)
                _simulation_call("double_clicked", self, node)
                return
            if _is_electronics(node):
                _electronics_call("double_clicked", self, node)
                return
            obj = self._object(node)
            if node["kind"] == "body" and obj is not None:
                # (wave 7) a double-click on a body's NAME renames it in place: the book
                # says "double-click Body1", and Fusion has nothing else a double-click on
                # a body could do (Fusion itself wants the second click slow: that works
                # too). On its icon it makes the body the active one, as before (also in
                # its right-click menu); a command waiting for picks takes neither.
                pos = self.viewport().mapFromGlobal(pointer.global_pos())
                if self._on_name(item, node, pos) and not _command_running():
                    _later(self._rename_key, node["key"])
                else:
                    self._activate(obj)
            elif node["kind"] == "direct_feature":
                if obj is not None and node["editable"]:
                    _later(direct_features_ui.edit, obj, node["feature"])
            elif node["kind"] == "component" and obj is not None:
                self.activate_component(obj)
            elif node["kind"] == "document" and self._doc is not None:
                self.activate_component(None)
            elif node["kind"] == "units":
                _later(open_units_panel)  # (wave 7) as Fusion's double-click on Units
            elif node["kind"] == "drawing" and obj is not None:
                _later(_open_drawing, obj)  # Fusion: open the drawing (its own tab)
            elif (
                node["kind"]
                in (
                    "sketch",
                    "construction",
                    "analysis",
                    "mesh_body",
                    "canvas",
                    "decal",
                    "flat_pattern",
                    "sketch_curves",  # (its sketch opens, Intersection Curves with their panel)
                )
                and obj is not None
            ):
                _later(_edit_object, obj)  # Fusion: double-click a section to edit it
        except Exception as exc:
            warn("browser: %s" % exc)

    def _activate(self, body):
        if not commands.finish_open_dialog():  # a command keeps the body it started in
            return
        if _locked(body):
            return
        components.activate_body(body)  # and its component
        self._refresh_soon()

    @busy.says(tr("Activating the component"))
    def activate_component(self, component):
        """Make a component (None: the root) the active one: new work goes there."""
        if not commands.finish_open_dialog():  # a command keeps the component it started in
            return
        if component is not None and _locked(component):
            return
        source = components.editable(component) if component is not None else None
        if source is not None and source is not component:
            commands.tell(
                tr(
                    "{component} is an instance of {source}: {source} is activated, and what you change shows in "
                    "every instance.",
                    component=component.Label,
                    source=source.Label,
                )
            )
        components.set_active(component, self._doc)
        self._refresh_soon()

    def activate_key(self, key):
        """The activate ring of a row was clicked."""
        try:
            node = core.find(self._tree, key) if self._tree is not None else None
            if node is None:
                return
            if node["kind"] == "document":
                self.activate_component(None)
            elif node["kind"] == "component":
                obj = self._object(node)
                if obj is not None:
                    self.activate_component(obj)
        except Exception as exc:
            warn("browser: %s" % exc)

    def keyPressEvent(self, event):
        try:
            self._slow_stop()  # a key after a second click: the key wins (F2, Delete...)
            item = self.currentItem()
            node = item.data(1, ROLE_NODE) if item is not None else None
            if node is not None and event.key() == QtCore.Qt.Key_F2:
                self.rename(item)
                return
            if node is not None and event.key() in (QtCore.Qt.Key_Delete, QtCore.Qt.Key_Backspace):
                nodes = [i.data(1, ROLE_NODE) for i in self.selectedItems()] or [node]
                _later(self.delete, nodes)
                return
        except Exception as exc:
            warn("browser: %s" % exc)
            return
        super().keyPressEvent(event)

    def event(self, event):
        if event.type() == QtCore.QEvent.ShortcutOverride and event.key() in (
            QtCore.Qt.Key_Delete,
            QtCore.Qt.Key_Backspace,
            QtCore.Qt.Key_F2,
        ):
            event.accept()
            return True
        return super().event(event)

    RENAMABLE = (
        "direct_feature",
        "body",
        "component",
        "sketch",
        "construction",
        "analysis",
        "saved_view",
        "document",
        "mesh_body",
        "canvas",
        "decal",
        "drawing",
        "joint",
        "rigid_group",
        "motion_link",
        "tangent",
        "contact_set",
        "motion_study",
        "flat_pattern",
        "selection_set",
        "form_body",
        "elec_design",
    )
    OBJECT_KINDS = (
        "direct_feature",
        "body",
        "component",
        "sketch",
        "construction",
        "analysis",
        "mesh_body",
        "canvas",
        "decal",
        "joint",
        "rigid_group",
        "joint_origin",
        "drawing",
        "motion_link",
        "tangent",
        "contact_set",
        "motion_study",
        "flat_pattern",
    )

    def rename(self, item):
        """The name becomes editable in place (Enter keeps it, Esc cancels)."""
        node = item.data(1, ROLE_NODE)
        self._slow_stop()  # (F2 or the menu after a second click: one field)
        if node["kind"] not in self.RENAMABLE + SIM_RENAMABLE:
            return
        if node["kind"] != "component" and _locked(self._object(node)):
            return  # a body of a component linked to another design: its name is that one's
        if node["kind"] not in ("document", "saved_view") and not commands.finish_open_dialog():
            return  # a rename is an undo step: never inside a command's own step
        self._cancel_rename()
        row = self.visualRect(self.indexFromItem(item, 1))
        rect = row.adjusted(EYE + 22, 0, 0, 0)
        rect.setWidth(max(rect.width(), 120))
        rect = mirror.rect(self, rect, row)
        key = node["key"]
        self._renaming = InlineEditor(
            self.viewport(), rect, node["label"], lambda text: self._renamed(key, text)
        )

    def _renamed(self, key, text):
        self._renaming = None
        node = core.find(self._tree, key) if self._tree is not None else None
        text = (text or "").strip()
        if node is None or not text:
            self._refresh_soon()
            return
        try:
            if str(node["kind"]).startswith("sim_"):  # SIMULATION workspace
                _simulation_call("rename", self, node, text)
            elif _is_electronics(node):
                _electronics_call("rename", self, node, text)
            elif node["kind"] == "document" and self._doc is not None:
                self._doc.Label = text
            elif node["kind"] == "form_body":
                from . import form_browser_ui

                form_browser_ui.rename(node, text)
            elif node["kind"] == "saved_view":
                self._rename_view(node["object"], text)
            elif node["kind"] == "direct_feature":
                obj = self._object(node)
                if obj is not None and text != node["label"]:
                    direct_features_ui.rename(obj, node["feature"], text)
            elif node["kind"] == "mesh_body":
                obj = self._object(node)
                if obj is not None and text != obj.Label:
                    _rename_mesh_body(self._doc, obj, text)
            else:
                obj = self._object(node)
                if obj is not None and node["kind"] == "component":
                    obj, text = _component_rename(obj, text)
                if obj is not None and text not in (obj.Label, node["label"]):
                    ops.rename(self._doc, obj.Name, text)
        except Exception as exc:
            warn("browser rename: %s" % exc)
        self._refresh_soon()

    def _cancel_rename(self):
        if self._renaming is not None:
            editor, self._renaming = self._renaming, None
            editor.on_commit = lambda _t: None
            editor.cancel()

    def _refresh_soon(self):
        """Rebuild after the current click/key has been handled (rows stay valid)."""
        QtCore.QTimer.singleShot(0, lambda: self.refresh(force=True))

    def delete(self, nodes):
        doc = self._doc
        sim = [n for n in nodes if str(n["kind"]).startswith("sim_")]
        if sim:  # SIMULATION workspace: studies, constraints, loads (simulation_browser)
            _simulation_call("delete", self, sim)
            self.refresh(force=True)
            return
        circuits = [n for n in nodes if _is_electronics(n)]
        if circuits:
            _electronics_call("delete", self, circuits)
            nodes = [n for n in nodes if n not in circuits]
            if not nodes:
                self.refresh(force=True)
                return
        if doc is None or not commands.finish_open_dialog():
            return
        self._features(nodes, direct_features_ui.delete)
        clay = [n for n in nodes if n["kind"] == "form_body"]
        if clay:
            from . import form_browser_ui

            form_browser_ui.delete(clay)
        step_kinds = (
            "sketch",
            "construction",
            "analysis",
            "joint",
            "rigid_group",
            "joint_origin",
            "decal",
            "motion_link",
        "tangent",
        )
        steps = [n["object"] for n in nodes if n["kind"] in step_kinds]
        body_names = [n["object"] for n in nodes if n["kind"] == "body"]
        part_names = [n["object"] for n in nodes if n["kind"] == "component"]
        views = [n["object"] for n in nodes if n["kind"] == "saved_view"]
        plain = [
            n["object"]
            for n in nodes
            if n["kind"]
            in (
                "mesh_body",
                "canvas",
                "contact_set",
                "motion_study",
                "sketch_curves",
                "flat_pattern",
                "selection_set",
            )
        ]
        drawings = [n["object"] for n in nodes if n["kind"] == "drawing"]
        Gui.Selection.clearSelection()
        if (steps or body_names or part_names) and not self._delete_parts(doc, steps, body_names, part_names):
            self.refresh(force=True)  # (cancelled: nothing of it goes)
            return
        if plain:
            self._delete_plain(doc, plain)
        for name in views:
            self._delete_view(name)
        if drawings:
            _delete_drawings(doc, drawings)
        self.refresh(force=True)

    def _delete_parts(self, doc, steps, body_names, part_names):
        """Delete steps, bodies and components, one undo step. False when the person cancelled it."""
        whole = steps + body_names + part_names
        labels = [doc.getObject(n).Label for n in whole if doc.getObject(n) is not None]
        words = ", ".join(labels[:3])

        def work():
            with ops.joined(doc, "Delete %s" % words):  # no-tr
                if steps:
                    ops.delete(doc, [s for s in steps if doc.getObject(s) is not None])
                if body_names:
                    left = [b for b in body_names if doc.getObject(b) is not None]
                    ops.delete_bodies(doc, left)
                if part_names:
                    from . import components_ui

                    parts = [doc.getObject(n) for n in part_names]
                    components_ui.delete_components(doc, [p for p in parts if p is not None])
            return True

        with deleted_need.watch(doc):
            return in_pieces_ui.operate(doc, tr("Deleting {names}", names=words), work, button=tr("Cancel"), cancelled=False)

    def _delete_plain(self, doc, names):
        """Delete mesh bodies (with the MESH steps that made only them) and canvases, one
        undo step."""
        doc.openTransaction("Delete")
        try:
            from . import mesh

            for name in names:
                obj = doc.getObject(name)
                if obj is None:
                    continue
                if mesh.kind(obj) == mesh.LINKED_COPY and obj.Source is not None:
                    from . import commands

                    commands.tell(
                        tr(
                            "{body} is in a linked copy: delete it in the original, or delete the whole copy.",
                            body=obj.Label,
                        )
                    )
                elif mesh.is_mesh(obj):
                    mesh.delete_body(obj)
                else:
                    doc.removeObject(name)
        except Exception as exc:
            warn("browser delete: %s" % exc)
        from . import transactions

        transactions.close(doc)
        try:
            App.closeActiveTransaction()
        except Exception:
            pass
        doc.recompute()

    def _new_drawing_of_design(self):
        """Create Drawing on the design's own row: the whole assembly (nothing selected, so
        the Create Drawing dialog starts on Full Assembly)."""
        if not commands.finish_open_dialog():
            return
        Gui.Selection.clearSelection()
        Gui.runCommand("Fission180_NewDrawing")

    def _run_with(self, obj, command, whole=False):
        """Run a command on a browser row's object (it is selected first, as a click does).
        whole: without an object (the design's own row) on the whole design."""
        if (obj is None and not whole) or not commands.finish_open_dialog():
            return
        Gui.Selection.clearSelection()
        if obj is not None:
            Gui.Selection.addSelection(obj.Document.Name, obj.Name)
        Gui.runCommand(command)

    # -- named views ----------------------------------------------------------------
    def new_named_view(self):
        doc = self._doc
        if doc is None:
            return None
        existing = set(saved_views(doc))
        n = 1
        while "Named View %d" % n in existing:  # no-tr
            n += 1
        name = "Named View %d" % n  # no-tr
        meta = dict(doc.Meta)
        meta[META_VIEW + name] = Gui.ActiveDocument.ActiveView.getCamera()
        doc.Meta = meta
        self._expanded.add("views")
        self.refresh(force=True)
        return name

    def _go_to_view(self, name):
        camera = self._doc.Meta.get(META_VIEW + name) if self._doc else None
        if camera:
            Gui.ActiveDocument.ActiveView.setCamera(camera)

    def _rename_view(self, old, new):
        if not new or new == old or self._doc is None:
            return
        meta = dict(self._doc.Meta)
        if META_VIEW + old in meta and META_VIEW + new not in meta:
            meta[META_VIEW + new] = meta.pop(META_VIEW + old)
            self._doc.Meta = meta

    def _delete_view(self, name):
        meta = dict(self._doc.Meta)
        if meta.pop(META_VIEW + name, None) is not None:
            self._doc.Meta = meta

    # -- context menu ----------------------------------------------------------------
    def _menu(self, pos):
        self._slow_stop()
        self._last_click = None
        item = self.itemAt(pos)
        if item is None:
            return
        # what is selected in the 3D view before the right-click selects the row: Update
        # Selection Set puts it into the set (taken at the press; the menu key has none)
        picks = getattr(self, "_right_picks", None)
        self._right_picks = None
        self._view_picks = picks if picks is not None else _view_picks(self._doc)
        self._menu_open = True
        # A right-click is not a pick for a command waiting for picks: the row is
        # marked here only, the command ends when a menu entry runs.
        quiet = bool(Gui.Control.activeDialog())
        if quiet:
            self.blockSignals(True)
        try:
            if not item.isSelected():
                # Fusion: a right-click outside the selection makes that row the selection
                self.clearSelection()
                item.setSelected(True)
                self.setCurrentItem(item)
            else:
                # one of the selected rows: they all stay selected (the menu acts on them all);
                # a plain setCurrentItem would make this row the only selected one
                self.setCurrentItem(item, 1, QtCore.QItemSelectionModel.NoUpdate)
        finally:
            if quiet:
                self.blockSignals(False)
            self._menu_open = False
        menu = self.build_menu(item)
        if menu is None:
            return
        self._busy += 1  # no rebuild under an open menu
        try:
            chosen = menu.exec_(self.viewport().mapToGlobal(pos))
        finally:
            self._busy -= 1
        action = self._handlers.get(chosen) if chosen is not None else None
        self._handlers = {}
        if action is not None:
            _later(action)

    def build_menu(self, item):
        node = item.data(1, ROLE_NODE)
        if str(node["kind"]).startswith("sim_"):  # SIMULATION workspace (simulation_browser)
            return _simulation_call("build_menu", self, item, node)
        if _is_electronics(node):
            return _electronics_call("build_menu", self, item, node)
        obj = self._object(node)
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("Fission180BrowserMenu")
        self._handlers = {}
        doc = self._doc
        selected_nodes = [i.data(1, ROLE_NODE) for i in self.selectedItems()]
        selected_bodies = [self._object(n) for n in selected_nodes if n["kind"] == "body"]
        selected_bodies = [b for b in selected_bodies if b is not None] or (
            [obj] if node["kind"] == "body" and obj is not None else []
        )
        # Several rows selected and this one among them: the entries act on all of them
        # (Fusion); a row outside the selection was made the selection by _menu.
        targets = core.menu_targets(node, selected_nodes)
        handlers = {
            "Show/Hide": lambda: self._set_visible_rows(targets, not node["visible"]),
            "Selectable/Unselectable": lambda: self._toggle_selectable(obj, selected_nodes),
            "Rename": lambda key=node["key"]: self._rename_key(key),
            "Delete": lambda: self.delete(targets),
            "Edit Sketch": lambda: _edit_object(obj),
            "Edit Feature": lambda: _edit_object(obj),
            "Redefine Sketch Plane": lambda: _redefine_sketch_plane(obj),
            "Activate Body": lambda: self._activate(obj),
            "Activate": lambda: self.activate_component(
                obj if node["kind"] == "component" else None
            ),
            "New Component": lambda: self._new_component(
                obj if node["kind"] == "component" else None
            ),
            "Create Components from Bodies": lambda: self._components_from_bodies(selected_bodies),
            "Isolate": lambda: self._isolate(obj, targets),
            "Find in Window": lambda: (
                self._find_in_window(obj, targets) if node["kind"] != "form_body" else _find_clay(node)
            ),
            "Find in Timeline": lambda: self._find_in_timeline(node, targets),
            "Physical Material": lambda: self._body_command(
                obj, targets, "Fission180_PhysicalMaterial"
            ),
            "Appearance": lambda: self._body_command(obj, targets, "Fission180_Appearance"),
            "Remove Appearance Override": lambda: self._remove_look_override(obj, targets),
            "Texture Map Controls": lambda: self._texture_map(obj, node),
            "Look At": lambda: self._look_at(obj),
            "Create Sketch": lambda: self._create_sketch(obj),
            "Change Active Units": open_units_panel,
            "Sheet Metal Rules": lambda: Gui.runCommand("Fission180_SheetMetalRules"),
            "Assign Plastic Rule": lambda: Gui.runCommand("Fission180_AssignPlasticRule"),
            "Manage Plastic Rules": lambda: Gui.runCommand("Fission180_ManagePlasticRules"),
            "New Named View": self.new_named_view,
            "Go to View": lambda: (
                _look(node)
                if node["kind"] == "view"
                else self._go_to_view(node["object"])
            ),
            "Capture Design History": lambda: _run_command(_history_command(doc)),
            "Remove": lambda: self._remove(node, obj),
            "Show All Components": self._show_all_components,
            "Show All Bodies": lambda: self._show_all("body", True),
            "Show All Sketches": lambda: self._show_all("sketch", True),
            "Hide All Sketches": lambda: self._show_all("sketch", False),
            "Convert Mesh": lambda: self._run_with(obj, "Fission180_ConvertMesh"),
            "Rebuild with Timeline (AI)...": lambda: self._run_with(
                obj, "Fission180_RebuildWithTimeline"
            ),
            "Repair": lambda: self._run_with(obj, "Fission180_MeshRepair"),
            "Edit Canvas": lambda: _edit_object(obj),
            "Edit Decal": lambda: _edit_object(obj),
            "Calibrate": lambda: self._run_with(obj, "Fission180_CalibrateCanvas"),
            "Ground to Parent": lambda: _joint_action("toggle_ground", obj),
            "Pin": lambda: _joint_action("toggle_pin", obj),
            "Rigid Group": lambda: self._rigid_group(obj, targets),
            "Show Profile": lambda: _sketch_show("toggle_profile", obj),
            "Show Dimensions": lambda: _sketch_show("toggle_dimensions", obj),
            "Move/Copy": lambda: self._run_with(obj, "Fission180_Move"),
            "Create Drawing": lambda: (
                self._new_drawing_of_design()
                if node["kind"] == "document"
                else self._run_with(obj, "Fission180_NewDrawing")
            ),
            "Properties": lambda: self._run_with(obj, PROPERTIES_COMMAND, whole=True),
            "Cycle Component Color": lambda: self._run_with(obj, CYCLE_COLOR_COMMAND),
            "Edit Joint": lambda: _edit_object(obj),
            "Edit Rigid Group": lambda: _edit_object(obj),
            "Edit Joint Origin": lambda: _edit_object(obj),
            "Edit Motion Link": lambda: _edit_object(obj),
            "Edit Tangent Relationship": lambda: _edit_object(obj),
            "Edit Contact Set": lambda: _edit_object(obj),
            "Edit Motion Study": lambda: _edit_object(obj),
            "Edit Joint Limits": lambda: _joint_action("edit_joint_limits", obj),
            "Drive Joints": lambda: _joint_action("drive", obj),
            "Lock": lambda: _joint_action("toggle_lock", obj),
            "Animate Joint": lambda: _joint_action("animate", obj),
            "Animate Joint Relationships": lambda: _joint_action("animate_relationships", obj),
            "Suppress": lambda: self._toggle_suppress(obj),
            "Configure": lambda: _configure(obj),
            "Switch Configuration": lambda: _switch_configuration(obj),
            "Open Drawing": lambda: _open_drawing(obj),
            "Document Settings": lambda: _drawing_settings(obj),
            "Copy": lambda: _clipboard_action("copy", node, obj, selected_nodes, self),
            "Cut": lambda: _clipboard_action("cut", node, obj, selected_nodes, self),
            "Paste": lambda: _clipboard_action("paste", node, obj, selected_nodes, self),
            "Paste New": lambda: _clipboard_action("paste_new", node, obj, selected_nodes, self),
            "Save As DXF": lambda: _exchange_action("save_as_dxf", (obj, "")),
            "Save Copy As": lambda: _save_copy_as(obj),
            "Add to My Library": lambda: _add_to_my_library(obj),
            "Save As Mesh": lambda: _exchange_action("save_as_mesh", obj),
            "Break Link": lambda: _exchange_action("break_link", obj),
            "Get Latest": lambda: _exchange_action("get_latest", obj),
            "Update from Partdown...": lambda: _update_partdown(obj if node["kind"] == "component" else None),
            "Find Design": lambda: _exchange_action("find_design", obj),
            "Open": lambda: _exchange_action("open_linked", obj),
            "Edit In Place": lambda: _edit_in_place("start", obj),
            "Finish Edit In Place": lambda: _edit_in_place("finish", obj),
            "Create Selection Set": lambda: _selection_set_create(self._doc),
            "Update Selection Set": lambda picks=list(self._view_picks): _selection_set_update(
                obj, picks
            ),
            "Open Flat Pattern": lambda: _edit_object(obj),
            "Edit Flat Pattern": lambda: _flat_pattern_edit(obj),
            "Export DXF": lambda: _flat_pattern_export(obj),
            "Show/Hide Bend Lines": lambda: _flat_pattern_toggle(obj, "ShowBendLines"),
            "Show/Hide Bend Extents": lambda: _flat_pattern_toggle(obj, "ShowBendExtents"),
        }
        isolated = _isolated_names(doc)
        if isolated and obj is not None and not _is_isolate_target(doc, obj):
            # (wave 7) Isolate on another row while something is isolated isolates that
            # row instead (a component made while another was isolated only offered Exit
            # Isolate: book parity report, Pizza Cutter)
            isolated = None
            handlers["Isolate"] = lambda: (self._unisolate(), self._isolate(obj, targets))
        if node["kind"] in ("body", "component") and isolated:
            handlers["Isolate"] = lambda: self._unisolate()
        if node["kind"] == "direct_feature":
            handlers["Edit Feature"] = lambda: direct_features_ui.edit(obj, node["feature"])
            handlers["Dissolve"] = lambda: self._features(targets, direct_features_ui.dissolve)
        entries = core.menu_for(node)
        if _dialog_open():
            # (wave 7) a look elsewhere does not end the command (book parity report: a
            # right-click > Find in Window closed the Decal dialog): while a dialog is open
            # the menu holds what changes only what is seen, and none of it ends the dialog
            entries = core.while_command(entries)
        if node["visible"] is None and "Show/Hide" in entries:
            entries.remove("Show/Hide")
        if node["kind"] in self.OBJECT_KINDS and obj is None:
            return None
        if node["kind"] == "document" and not components.list_components(doc):
            # Without components the design's row is not a component to activate.
            entries = [e for e in entries if e not in ("Activate", "Show All Components")]
        added = False
        for entry in entries:
            if entry == "-":
                if added:
                    menu.addSeparator()
                continue
            text = entry
            if entry == "Show/Hide":
                text = tr("Hide") if node["visible"] else tr("Show")
            if entry == "Capture Design History":
                text = _history_label(doc)
            if entry == "Remove" and not _can_remove(doc):
                continue  # a design without history deletes instead (Fusion)
            if entry == "Isolate" and isolated:
                text = tr("Exit Isolate")
            if entry == "Ground to Parent" and node.get("grounded"):
                text = tr("Unground From Parent")
            if entry == "Pin" and node.get("pinned"):
                text = tr("Unpin", about="a component: hold it where it is")
            if entry == "Lock":
                if node.get("joint_type") == "rigid":
                    continue  # nothing to lock
                text = tr("Unlock") if node.get("locked") else tr("Lock")
            if entry == "Suppress":
                text = tr("Unsuppress") if node.get("status") == "suppressed" else tr("Suppress")
            if entry in ("Activate Body", "Activate") and node["active"]:
                continue
            if entry == "Properties" and PROPERTIES_COMMAND not in Gui.listCommands():
                continue  # (the Properties dialog is the appearance work's)
            if entry == "Cycle Component Color" and not _cycle_color_offered():
                continue  # (library-2: only while component colours show, as in Fusion)
            if entry == "Switch Configuration" and not _shows_configuration(obj):
                continue
            if entry == "Configure" and not _can_configure(obj):
                continue  # only in a design with a configuration table
            if entry in ("Paste", "Paste New") and not _can_paste(doc, entry == "Paste New"):
                continue  # nothing copied (Paste New: no component copied)
            if entry == "Rebuild with Timeline (AI)..." and obj is not None and _rebuilt_body(obj):
                for text, command in REBUILD_ENTRIES:
                    action = menu.addAction(text)
                    self._handlers[action] = lambda c=command: self._run_with(obj, c)
                added = True
                continue
            if entry in ("Open", "Break Link", "Get Latest", "Edit In Place") and not _is_linked(
                obj
            ):
                continue  # only a component inserted from another design
            if entry == "Find Design" and not _is_missing(obj):
                continue
            if entry == "Update from Partdown..." and not _from_partdown(
                doc, obj if node["kind"] == "component" else None
            ):
                continue
            if entry in ("Break Link", "Get Latest", "Edit In Place") and _in_place(obj):
                continue  # (while it is edited in place: Finish Edit In Place first)
            if entry == "Finish Edit In Place" and not _in_place(obj):
                continue
            if entry == "Move to Component":
                if self._move_menu(menu, node, obj):
                    added = True
                continue
            if entry == "Opacity Control":
                if self._opacity_menu(menu, node, obj, selected_nodes):
                    added = True
                continue
            if entry == "Display Detail Control":
                if self._detail_menu(menu, obj, selected_nodes):
                    added = True
                continue
            action = (
                menu.addAction(ui_icon("delete"), text)
                if entry == "Delete"
                else menu.addAction(text)
            )
            self._handlers[action] = handlers.get(entry)
            if entry in ("Show Profile", "Show Dimensions"):
                action.setCheckable(True)
                action.setChecked(_sketch_shows(entry, obj))
            if entry.startswith("Edit ") and entry != "Edit Joint Limits":
                font = action.font()
                font.setBold(True)
                action.setFont(font)
            added = True
        return menu if added else None

    def _features(self, nodes, work):
        """work(body, ids) for the selected features of each body (a design without history)."""
        chosen = {}
        for n in nodes:
            if n["kind"] == "direct_feature":
                chosen.setdefault(n["object"], []).append(n["feature"])
        for name, idents in chosen.items():
            body = self._doc.getObject(name) if self._doc is not None else None
            if body is not None:
                work(body, idents)
        self.refresh(force=True)

    def _toggle_suppress(self, obj):
        if obj is None or self._doc is None or not commands.finish_open_dialog():
            return
        try:
            ops.toggle_suppress(self._doc, obj.Name)
        except Exception as exc:
            commands.tell(str(exc))
        self.refresh(force=True)

    def _remove(self, node, obj):
        """Remove (Fusion): the body or component is gone from this point of the timeline
        on; the selected bodies and components are removed together."""
        targets = [self._object(n) for n in self._selected_draggable()] or [obj]
        targets = [t for t in targets if t is not None]
        if not targets:
            return
        try:
            from . import remove_ui

            remove_ui.remove_now(targets)
        except Exception as exc:
            warn("Remove failed: %s" % exc)

    def _move_menu(self, menu, node, obj):
        """ "Move to Component" with one entry per component a row can go into (and the
        root). Fusion moves bodies by dragging them in the browser; Fission 180 has both."""
        if obj is None or self._doc is None:
            return False
        moving = [self._object(n) for n in self._selected_draggable()] or [obj]
        moving = [o for o in moving if o is not None]
        targets = components.move_targets(self._doc, moving)
        if not targets:
            return False
        sub = menu.addMenu(tr("Move to Component"))
        sub.setObjectName("Fission180MoveToMenu")
        from .shown_names import shown_name

        for label, target in targets:
            action = sub.addAction(shown_name(label))  # ("Nut & Bolt" keeps its &)
            self._handlers[action] = lambda t=target, m=list(moving): self._move_objects(m, t)
        return True

    def _toggle_selectable(self, obj, selected_nodes):
        """Fusion's Selectable/Unselectable: the row's object, or every selected body / mesh
        body / component when the row is one of them, turned the other way."""
        if obj is None:
            return
        kinds = ("body", "mesh_body", "component")
        targets = [self._object(n) for n in selected_nodes if n["kind"] in kinds]
        targets = [t for t in targets if t is not None]
        if obj not in targets:
            targets = [obj]
        try:
            changed = selectable.toggle([obj] + [t for t in targets if t is not obj])
            if changed:
                on = selectable.get(changed[0])
                names = ", ".join(o.Label for o in changed)
                commands.tell(
                    tr("{names} can be picked again.", names=names)
                    if on
                    else tr("{names} cannot be picked in the canvas now.", names=names)
                )
        except Exception as exc:
            warn("selectable: %s" % exc)
            commands.tell(tr("Selectable could not be changed: {error}", error=exc))
        self.refresh(force=True)

    def _opacity_menu(self, menu, node, obj, selected_nodes):
        """Fusion's Opacity Control: the row's object, or every selected body / mesh body /
        component when the row is one of them (opacity_ui builds the submenu)."""
        if obj is None:
            return False
        from . import opacity_ui

        targets = self._look_targets(obj, selected_nodes, ("body", "mesh_body", "component"))
        return opacity_ui.add_menu(menu, targets, self._handlers) is not None

    def _look_targets(self, obj, selected_nodes, kinds):
        """The selected rows' objects of these kinds when `obj` is one of them, else `obj`."""
        targets = [self._object(n) for n in selected_nodes if n["kind"] in kinds]
        targets = [t for t in targets if t is not None]
        return targets if obj in targets else [obj]

    def _detail_menu(self, menu, obj, selected_nodes):
        """Fusion's Display Detail Control, for the same rows (display_detail_ui)."""
        if obj is None:
            return False
        from . import display_detail_ui

        targets = self._look_targets(obj, selected_nodes, ("body", "component"))
        return display_detail_ui.add_menu(menu, targets, self._handlers) is not None

    def _selected_draggable(self):
        return [
            i.data(1, ROLE_NODE)
            for i in self.selectedItems()
            if i.data(1, ROLE_NODE)["kind"] in DRAGGABLE
        ]

    def _move_objects(self, objs, target):
        from . import components_ui

        if self._doc is None or not commands.finish_open_dialog():
            return
        components_ui.move_objects(self._doc, objs, target)
        self.refresh(force=True)

    def _new_component(self, parent):
        """New Component from a row's menu: inside that component (the design's row: at the
        root), whatever is active."""
        from . import components_ui

        components_ui.open_new_component(parent, use_active=False)

    def _components_from_bodies(self, bodies):
        from . import components_ui

        if self._doc is None or not commands.finish_open_dialog():
            return
        components_ui.create_from_bodies(self._doc, bodies)
        self.refresh(force=True)

    @busy.says(tr("Isolating"))
    def _isolate(self, obj, nodes=()):
        """Isolate the row's body or component, or every selected body and component when it
        is one of several selected: everything else hides (Exit Isolate shows it again)."""
        from . import components_ui

        targets = self._units_of(obj, nodes)
        if len(targets) > 1:
            self._isolate_many(targets)
        elif targets:
            components_ui.isolate(targets[0])
        self.refresh(force=True)

    def _units_of(self, obj, nodes):
        """The bodies and components among `nodes` (the row's own object when none is)."""
        found = []
        for n in nodes or ():
            if n["kind"] in ("body", "component"):
                o = self._object(n)
                if o is not None and o not in found:
                    found.append(o)
        if not found and obj is not None:
            found = [obj]
        return found

    @busy.says(tr("Isolating"))
    def _isolate_many(self, targets):
        """components_ui.isolate for several bodies / components at once: what none of them
        keeps (not one of them, above or inside one) hides."""
        from . import components_ui

        doc = targets[0].Document
        hide = None
        for target in targets:
            names = set(components.isolate_hidden(doc, target))
            hide = names if hide is None else hide & names
        hidden = []
        for name in components.parents_map(doc):  # (in the design's order)
            other = doc.getObject(name) if name in (hide or ()) else None
            if other is None or other.ViewObject is None:
                continue
            if other.ViewObject.Visibility:
                other.ViewObject.Visibility = False
                hidden.append(name)
        for target in targets:
            for shown in [target] + components.ancestors(target):
                components_ui.show_isolated(shown)
        components_ui.ISOLATED[doc.Name] = hidden
        components_ui.ISOLATE_TARGETS[doc.Name] = [t.Name for t in targets]
        log("%d isolated (%d hidden)" % (len(targets), len(hidden)))

    @busy.says(tr("Showing everything again"))
    def _unisolate(self):
        from . import components_ui

        components_ui.unisolate(self._doc)
        self.refresh(force=True)

    def _all_bodies(self):
        """Every body of the design a person knows (Physical Material on the design's row)."""
        from . import bodies

        gone = bodies.unlisted(self._doc)
        found = list(components.present_bodies_in(self._doc, None, gone=gone))
        for comp in components.list_components(self._doc):
            inside = components.present_bodies_in(self._doc, comp, gone=gone)
            found += [b for b in inside if b not in found]
        return found

    def _rigid_group(self, obj, nodes):
        """Rigid Group with the selected components (this row's alone when it is the only one)."""
        if not commands.finish_open_dialog():
            return
        picked = [self._object(n) for n in nodes or () if n["kind"] == "component"]
        Gui.Selection.clearSelection()
        for part in [p for p in picked if p is not None] or [obj]:
            Gui.Selection.addSelection(part.Document.Name, part.Name)
        Gui.runCommand("Fission180_RigidGroup")

    def _show_all_components(self):
        from . import browser_more_ui

        browser_more_ui.show_all_components(self._doc)
        self.refresh(force=True)

    @busy.says(lambda self, kind, visible: tr("Showing") if visible else tr("Hiding"))
    def _show_all(self, kind, visible):
        from . import components_ui

        types = core.BODY_TYPES if kind == "body" else core.SKETCH_TYPES
        # a body a Combine used up is not in the design (Fusion): Show All Bodies leaves it
        gone = _used_up_bodies(self._doc) if kind == "body" and visible else set()
        tl = _timeline_of(self._doc) if visible and kind == "sketch" else None
        for obj in self._doc.Objects:
            if obj.TypeId in types and obj.ViewObject is not None and obj.Name not in gone:
                if tl is not None and _off_in_timeline(self._doc, obj, tl):
                    continue  # (suppressed, or after the marker: not there to show)
                body_visibility.set_shown(obj, visible)
        if kind == "body":
            components_ui.ISOLATED.pop(self._doc.Name, None)
        self.refresh(force=True)

    def _find_in_window(self, obj, nodes=()):
        """The view fits the row's object, or every selected row's object when it is one of
        several selected."""
        objs = [obj] if obj is not None else []
        for n in nodes or ():
            other = self._object(n)
            if other is not None and other not in objs:
                objs.append(other)
        if not objs:
            return
        # (wave 7) the view is framed on the objects themselves: no selection is made, so a
        # command waiting for picks keeps running and keeps its picks
        from . import view_fit

        if not view_fit.fit_objects(objs):
            commands.tell(tr("There is nothing of {name} to show yet.", name=objs[0].Label))

    def _find_in_timeline(self, node, nodes=()):
        from . import timeline_ui

        if len([n for n in nodes or () if n is not None]) > 1:
            names = []
            for each in nodes:
                for name in self._timeline_names(each):
                    if name not in names:
                        names.append(name)
            w = timeline_ui.widget()
            if w is not None and names:
                w.refresh()
                w.select(names)
            return
        if node["kind"] in ("body", "component"):
            target = self._object(node)
            if node["kind"] == "body":
                names = [o.Name for o, b in ops.steps(self._doc) if b is target]
            else:  # the component's own step and every step of its timeline (a step it
                # made on a body of another component too: components.step_home)
                names = [
                    o.Name
                    for o, b in ops.steps(self._doc)
                    if o is target
                    or (
                        not ops.is_component(o)
                        and components.is_inside(components.step_home(o, b), target)
                        and components.step_home(o, b) is not None
                    )
                    or (ops.is_component(o) and components.is_inside(o, target))
                ]
            w = timeline_ui.widget()
            if w is not None and names:
                w.refresh()
                w.select(names)
            return
        timeline_ui.find(node["object"])

    def _timeline_names(self, node):
        """The timeline steps of a row: a body's or component's steps, a sketch's (or other
        step's) own."""
        target = self._object(node)
        if target is None:
            return []
        if node["kind"] == "body":
            return [o.Name for o, b in ops.steps(self._doc) if b is target]
        if node["kind"] == "component":
            return [
                o.Name
                for o, b in ops.steps(self._doc)
                if o is target or components.is_inside(b if b is not None else o, target)
            ]
        return [target.Name]

    def _texture_map(self, obj, node):
        """Texture Map Controls on the row's body, or on a component's first body that has a
        pattern (else its first body): the map belongs to a body."""
        try:
            if self._doc is None or obj is None or not commands.finish_open_dialog():
                return
            body = obj
            if node.get("kind") == "component":
                from . import appearance_map_ui

                found = components.bodies_in(self._doc, obj, recursive=True)
                textured = [b for b in found if appearance_map_ui.has_pattern(b)]
                body = (textured or found or [None])[0]
            if body is None:
                log("Texture Map Controls: %s has no body" % obj.Label)
                return
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(body.Document.Name, body.Name)
            Gui.runCommand("Fission180_TextureMapControls")
        except Exception as exc:
            warn("Texture Map Controls: %s" % exc)

    def _remove_look_override(self, obj, nodes):
        """Fusion's Remove Appearance Override: the bodies of the rows (a component's: all
        of its bodies) lose the Appearance given to them and to their faces, and show their
        physical material's look again. One undo step."""
        try:
            from . import appearance

            if self._doc is None or not commands.finish_open_dialog():
                return
            found = []
            for n in list(nodes or ()) or ([{"kind": "body", "object": obj.Name}] if obj else []):
                other = self._object(n)
                if other is None:
                    continue
                if n["kind"] == "component":
                    found += components.bodies_in(self._doc, other, recursive=True)
                elif n["kind"] == "body":
                    found.append(other)
            doc = self._doc
            changed = 0
            doc.openTransaction("Remove Appearance Override")  # no-tr
            try:
                for body in found:
                    data = appearance.get(body)
                    if data.get("body") or data["faces"]:
                        if data.get(appearance.OWN):
                            appearance.set_occurrence(body, None)
                        else:
                            appearance.set_body(body, None, keep_faces=False)
                            appearance.share(body)
                        changed += 1
            finally:
                transactions.close(doc)
            appearance.sync(doc)
            log(
                "Remove Appearance Override: %d bod%s"
                % (changed, "y" if changed == 1 else "ies")
            )
        except Exception as exc:
            warn("Remove Appearance Override: %s" % exc)

    def _body_command(self, obj, nodes, command):
        """Physical Material / Appearance on the row's body, or on every selected body (and
        the bodies in selected components) when it is one of several selected: the command
        starts with them selected and gives them all the first material / look picked (one
        undo step at OK)."""
        if self._doc is None or not commands.finish_open_dialog():
            return
        targets = []
        for n in nodes or ():
            other = self._object(n)
            if other is None and n["kind"] != "document":
                continue
            if n["kind"] == "body":
                found = [other]
            elif n["kind"] == "component":
                found = components.bodies_in(self._doc, other, recursive=True)
            elif n["kind"] == "document":
                found = self._all_bodies()
            else:
                found = []  # (sketches and the like have no material or look)
            targets.extend(b for b in found if b not in targets)
        if not targets and obj is not None:
            targets = [obj]
        Gui.Selection.clearSelection()
        for body in targets:
            Gui.Selection.addSelection(body.Document.Name, body.Name)
        Gui.runCommand(command)

    def _look_at(self, sketch):
        view = Gui.ActiveDocument.ActiveView
        view.setCameraOrientation(sketch.getGlobalPlacement().Rotation)
        if sketch.ViewObject is not None and sketch.ViewObject.Visibility:
            self._find_in_window(sketch)
        else:
            view.fitAll()

    def _create_sketch(self, plane):
        if not commands.finish_open_dialog():
            return
        body = ops.body_of(plane)
        if body is not None:
            components.activate_body(body)
        else:
            # A component's own origin plane: the sketch goes into that component (its
            # preferred body, or a new one), on the body's plane of the same role.
            owner = components.origin_owner(plane)
            if components.is_component(owner):
                components.set_active(owner, self._doc)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(plane.Document.Name, plane.Name)
        Gui.runCommand("Fission180_NewSketch")

    # -- find ------------------------------------------------------------------------
    def find(self, name):
        """Show and select the row of an object (Find in Browser from the timeline)."""
        resting, self._resting = self._resting, False  # (Find reads the design, even resting)
        try:
            return self._find(name)
        finally:
            self._resting = resting

    def _find(self, name):
        self.refresh(force=True)
        if self._doc is None or self._tree is None:
            return False
        obj = self._doc.getObject(name)
        body = ops.body_of(obj) if obj is not None else None
        key = core.node_for_object(self._tree, name, body.Name if body is not None else None)
        if key is None:
            return False
        for folder in core.path_to(self._tree, key) or []:
            self._expanded.add(folder)
        self.refresh(force=True)
        item = self.item_for(key)
        if item is None:
            return False
        self.clearSelection()
        item.setSelected(True)
        self.setCurrentItem(item)
        self.scrollToItem(item)
        return True


# -- Change Active Units (Document Settings > Units) -------------------------------------
class UnitsPanel:
    """Fusion's small 'Change Active Units' dialog, as a task panel."""

    last = None

    def __init__(self, doc):
        from . import taskui

        UnitsPanel.last = self
        self.doc = doc
        self._closed = False
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(tr("Change Active Units"))
        self.form.setWindowIcon(ui_icon("units"))
        layout = QtWidgets.QFormLayout(self.form)
        self.combo = QtWidgets.QComboBox()
        self.combo.setObjectName("Fission180UnitType")
        current = units(doc)
        for short, long, _index in core.UNITS:
            self.combo.addItem(long, short)
        self.combo.setCurrentIndex([u[0] for u in core.UNITS].index(current))
        layout.addRow(tr("Unit Type"), self.combo)
        self.default = QtWidgets.QCheckBox(tr("Set as Default"))
        self.default.setObjectName("Fission180UnitDefault")
        layout.addRow(self.default)
        taskui.set_current(self)
        from . import preview

        # Esc and Enter also with the focus in the 3D view, as in every other dialog
        self.guards = [preview.EscapeCancels(self), preview.EnterFinishes(self)]

    def getStandardButtons(self):
        buttons = QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        return getattr(buttons, "value", buttons)

    def accept(self):
        try:
            short = self.combo.currentData()
            schema = [u[2] for u in core.UNITS if u[0] == short][0]
            set_units(self.doc, schema, self.default.isChecked())
        except Exception as exc:
            warn("units: %s" % exc)
        return self._close()

    def reject(self):
        return self._close()

    def finish(self):
        self.accept()

    def _close(self):
        from . import taskui

        self._closed = True
        guards, self.guards = self.guards, []
        for guard in guards:
            guard.remove()
        if taskui._OPEN["dialog"] is self:
            taskui._OPEN["dialog"] = None
        Gui.Control.closeDialog()
        w = widget()
        if w is not None:
            w.refresh(force=True)
        return True


def set_units(doc, schema, as_default=False):
    """Units of a design (FreeCAD keeps them per document since 1.0). design_units holds the
    design to them from here on (FreeCAD's window code carried other documents' units over:
    bug 2 of the book parity report)."""
    from . import design_units

    design_units.set_units(doc, schema, as_default)
    try:
        Gui.updateGui()
    except Exception:
        pass


def open_units_panel():
    doc = App.ActiveDocument
    if doc is None or not commands.finish_open_dialog():
        return None
    panel = UnitsPanel(doc)
    Gui.Control.showDialog(panel)
    return panel


_state = {"widget": None, "dock": None, "original": None, "title": None}


# FreeCAD's own tree lives on, hidden, behind the browser. With its Sync View (on by default) a
# timer of its brought the design with the selection to the front 0.1 s after every change of the
# selection, and gave its 3D view the keyboard: a linked component's Open, right after the
# right-click that selected its row, showed the new design and went back to the old one (scenario
# exchange_get_latest on GitHub). Off while the browser stands in for that tree.
TREE_SETTINGS = [("User parameter:BaseApp/Preferences/TreeView", "Bool", "SyncView", False)]  # no-tr
TREE_BACKUP = "User parameter:BaseApp/Preferences/Mod/Fission180/TreeBackup"  # no-tr


class _NothingSelected(QtCore.QItemSelectionModel):
    """What the hidden tree marks its selected rows in while the browser stands in for it: nothing. It marked and
    unmarked each selected object's row one at a time, and each time went through all that were marked: 3 s of
    Select All and Clear Selection in a design of 2,500 objects, for rows nobody sees."""

    def select(self, *_args):
        pass


def _tree_marks(on):
    """on=False: the hidden tree marks no rows; True: it does again (from the next selection on)."""
    kept = _state.pop("tree_marks", None)
    try:
        if kept is not None:
            tree, model, none = kept
            if on:
                tree.setSelectionModel(model)
            else:
                _state["tree_marks"] = kept
        elif not on:
            for tree in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
                if tree.metaObject().className() == "Gui::TreeWidget":
                    model, none = tree.selectionModel(), _NothingSelected(tree.model(), tree)
                    model.clear()
                    tree.setSelectionModel(none)
                    _state["tree_marks"] = (tree, model, none)
                    break
    except RuntimeError:
        pass  # (the tree went with its window)
    except Exception as exc:
        warn("browser: FreeCAD's tree's rows: %s" % exc)


def _tree_sync(on):
    """on=False: the hidden tree leaves the tabs and the keyboard alone; True: as the user had it."""
    _tree_marks(on)
    try:
        if on:
            theme.give_back(TREE_SETTINGS, TREE_BACKUP)
        else:
            theme.keep_and_set(TREE_SETTINGS, TREE_BACKUP)
    except Exception as exc:
        warn("browser: FreeCAD's tree: %s" % exc)


def show():
    """Put the browser inside FreeCAD's "Model" dock in place of its tree. The dock
    itself stays visible, so FreeCAD never saves it as hidden."""
    main = Gui.getMainWindow()
    dock = main.findChild(QtWidgets.QDockWidget, "Model")
    if _state["widget"] is None:
        _state["widget"] = BrowserWidget()
    if dock is None:  # unusual layout: fall back to a dock of our own
        dock = QtWidgets.QDockWidget(tr("BROWSER"), main)
        dock.setObjectName("Fission180BrowserDock")
        main.addDockWidget(mirror.side(QtCore.Qt.LeftDockWidgetArea), dock)
    if dock.widget() is not _state["widget"]:
        _state["original"] = dock.widget()
        _state["title"] = dock.windowTitle()
        if _state["original"] is not None:
            _state["original"].hide()
        dock.setWidget(_state["widget"])
    _state["dock"] = dock
    _tree_sync(False)
    _out_of_overlay(dock)
    if mirror.docks_changed_sides() and not dock.isFloating():
        main.addDockWidget(mirror.side(QtCore.Qt.LeftDockWidgetArea), dock)
    _watch_overlay(dock)
    dock.setWindowTitle(tr("BROWSER"))
    _title_buttons(dock, True)
    dock.show()
    _state["widget"].show()
    _state["widget"].start()


def _title_buttons(dock, own):
    """The three small buttons FreeCAD puts in the browser's header were faint grey marks
    nobody could read (the book parity report's "tiny, faint square"). While Fission 180 is on:
    the close button is drawn with Fission 180's own icon; "overlay" (FreeCAD's see-through
    mode, which the browser is kept out of) and "float" are not shown. own=False gives
    FreeCAD its own back."""
    kept = _state.setdefault("title_buttons", {})
    try:
        bar = dock.titleBarWidget()
        if bar is None:
            return
        for button in bar.findChildren(QtWidgets.QToolButton):
            what = "%s %s" % (button.objectName(), button.toolTip())
            if own:
                if id(button) not in kept:
                    kept[id(button)] = (button, button.icon(), button.isVisibleTo(bar))
                if "Close" in what:
                    button.setIcon(ui_icon("panel_close"))
                    button.setProperty("fission180Icon", "panel_close")  # (redrawn for a new look)
                    button.setToolTip(tr("Close the browser"))
                    button.setVisible(True)
                else:
                    button.setVisible(False)
            elif id(button) in kept:
                _b, icon, shown = kept.pop(id(button))
                button.setProperty("fission180Icon", None)
                button.setIcon(icon)
                button.setVisible(shown)
    except RuntimeError:
        pass
    except Exception as exc:
        warn("browser: header buttons: %s" % exc)


OVERLAYS = ("OverlayLeft", "OverlayRight", "OverlayTop", "OverlayBottom")
OVERLAY_PARAMS = "User parameter:BaseApp/MainWindow/DockWindows/"  # no-tr


def _overlay_names(grp):
    return [n for n in (grp.GetString("Widgets", "") or "").split(",") if n]


def _out_of_overlay(dock):
    """The browser's dock never sits in FreeCAD's overlay (its see-through panels that float
    over the 3D view): there it was see-through until the mouse went in, had no title, and
    stayed over the Home tab (Luca, 2026-11-10). FreeCAD keeps which panels it overlays in its
    settings by name ("Model", the dock the browser lives in, put there by a key or by an
    older FreeCAD): the name is taken off those lists while Fission 180 is on (FreeCAD rebuilds
    its overlays at once) and given back by hide()."""
    name = dock.objectName()
    if not name:
        return
    kept = _state.setdefault("overlays", {})
    for area in OVERLAYS:
        try:
            grp = App.ParamGet(OVERLAY_PARAMS + area)
            names = _overlay_names(grp)
            if name not in names:
                continue
            kept.setdefault(area, list(names))
            rest = [n for n in names if n != name]
            grp.SetString("Widgets", "".join(n + "," for n in rest))
            log("browser: taken out of FreeCAD's %s overlay" % area)
        except Exception as exc:
            warn("browser: overlay %s: %s" % (area, exc))
    if _in_overlay(dock):
        # (FreeCAD did not rebuild its overlays: the dock back in the window's left side)
        try:
            Gui.getMainWindow().addDockWidget(mirror.side(QtCore.Qt.LeftDockWidgetArea), dock)
        except Exception as exc:
            warn("browser: out of the overlay: %s" % exc)


class _OverlayGuard(QtCore.QObject):
    """Takes the browser's dock out of FreeCAD's overlay again whenever something moves it in
    (FreeCAD's overlay buttons or menu): a moment later, once FreeCAD is done."""

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.ParentChange and _state.get("dock") is obj:
                QtCore.QTimer.singleShot(
                    0, lambda: _state.get("dock") is obj and _out_of_overlay(obj)
                )
        except Exception:
            pass
        return False


def _watch_overlay(dock):
    if _state.get("overlay_guard") is None:
        _state["overlay_guard"] = _OverlayGuard()
    if _state.get("guarded") is not dock:
        try:
            dock.installEventFilter(_state["overlay_guard"])
            _state["guarded"] = dock
        except Exception as exc:
            warn("browser: overlay guard: %s" % exc)


def _in_overlay(widget):
    try:
        parent = widget.parentWidget()
        while parent is not None:
            if parent.metaObject().className() in ("Gui::OverlayTabWidget", "Gui::OverlaySplitter"):
                return True
            parent = parent.parentWidget()
    except RuntimeError:
        pass
    return False


def _give_back_overlays():
    """FreeCAD's own overlay lists as they were before Fission 180 (its own interface again)."""
    kept = _state.pop("overlays", None) or {}
    for area, names in kept.items():
        try:
            App.ParamGet(OVERLAY_PARAMS + area).SetString(
                "Widgets", "".join(n + "," for n in names)
            )
        except Exception as exc:
            warn("browser: overlay %s: %s" % (area, exc))


def hide():
    """Give FreeCAD its tree back."""
    widget, dock = _state["widget"], _state["dock"]
    if widget is None or dock is None:
        return
    widget.stop()
    if dock.widget() is widget:
        dock.setWidget(_state["original"])
        widget.setParent(None)
        if _state["original"] is not None:
            _state["original"].show()
        if _state["title"]:
            dock.setWindowTitle(_state["title"])
    _title_buttons(dock, False)
    _tree_sync(True)
    _state["dock"] = None
    guard, guarded = _state.get("overlay_guard"), _state.pop("guarded", None)
    if guard is not None and guarded is not None:
        try:
            guarded.removeEventFilter(guard)
        except RuntimeError:
            pass
    _give_back_overlays()


def widget():
    return _state["widget"]


_REST = {"on": False}  # Quest: the browser rests while VR's X panel is closed (rest)


def rest(on):
    """Quest (vr_windows.REST_WHILE_X_CLOSED): the browser rests while VR's X panel is closed
    (on), and reads the design again when it opens (BrowserWidget.rest); a browser made later
    starts resting too. Never raises."""
    _REST["on"] = bool(on)
    w = _state["widget"]
    if w is None:
        return
    try:
        w.rest(on)
    except RuntimeError:
        pass  # (the window is closing)
    except Exception as exc:
        warn("browser: %s" % exc)


def _timeline_of(doc):
    try:
        return ops.timeline(doc, deps=False) if doc is not None else None
    except Exception:
        return None


def _off_in_timeline(doc, obj, tl=None):
    """Why a sketch or construction plane cannot be shown now ("" when it can): suppressed,
    or after the history marker (Fusion: it does not exist there). Its eye showed it all the
    same, a plane frozen where its face used to be. Other rows: "". `tl`: the timeline, when
    the caller has it."""
    if doc is None or obj is None:
        return ""
    if obj.TypeId not in core.SKETCH_TYPES and obj.TypeId not in core.CONSTRUCTION_TYPES:
        return ""
    tl = tl or _timeline_of(doc)
    item = tl.find(obj.Name) if tl is not None else None
    if item is None:
        return ""
    if item.suppressed or ops.is_suppressed(obj):
        return tr(
            "{step} is suppressed: Unsuppress Features in the timeline brings it back.", step=item.display
        )
    if item.state == "rolled_back":
        return tr(
            "{step} is after the history marker: it does not exist there yet. Move the marker "
            "past it to show it.",
            step=item.display,
        )
    return ""


def find(name):
    w = widget()
    if w is None:
        return False
    try:
        return w.find(name)
    except Exception as exc:
        warn("browser: %s" % exc)
        return False
