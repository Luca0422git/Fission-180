# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI actions for the timeline and parameters: list the steps, read and edit one (the way
double-clicking it opens its dialog), move the history marker, suppress, delete, reorder,
rename, group; list, delete and set parameters. The timeline work is timeline_ops.py (the
code behind the timeline's menus and drags, each one Undo step of its own); edits run the
"*_edit" design steps of fission180/ai/ops or the dialogs' own read / apply functions, so the
later steps keep their faces and edges (follow.py)."""

import time

from ... import change_log, warn
from .. import bridge_core, change_notes, compute, executor, out_of_date, person_units, reply, step_words
from .. import progress, value_fit
from .. import where_words
from ..executor import UserError, _broken, json_result, jsonable, summary
from . import action


def _round(value):
    try:
        return round(float(value), 6)
    except Exception:
        return value


_VALUES = change_log.Once(errors=False, eyes=False)


def _values_of(doc):
    """{object name: {label: value}} of every step's main values (model parameters); kept until the design changes
    (a look at one step read them all, and the next call's record of the design again). Only to be read."""
    return _VALUES.ask(doc, lambda: _read_values(doc))


def _read_values(doc):
    from ... import parameters, thread
    from .. import thread_facts

    found = {}
    try:
        for row in parameters.model_parameters(doc):
            if _joint_value_off(doc, row):
                continue
            entry = found.setdefault(row["object"], {})
            value = _round(row["size"])
            entry[row["label"]] = (
                {"value": value, "expression": row["typed"]} if row["typed"] else value
            )
        for name in list(found):
            if thread.is_thread(doc.getObject(name)):
                found[name] = thread_facts.values(doc.getObject(name), found[name])
    except Exception:
        pass
    return {name: entry for name, entry in found.items() if entry}


def _joint_value_off(doc, row):
    """True for a value of a joint that does nothing: a limit that is switched off, and FreeCAD's
    own Angle / Distance. They read as limits of 0 and took a number ("Done: Angle Max = 0"),
    and the joint turned on as before."""
    from ... import joints

    obj = doc.getObject(row["object"])
    if not joints.is_joint(obj):
        return False
    path = row["path"]
    if path in ("AngleMin", "AngleMax", "LengthMin", "LengthMax"):
        return not getattr(obj, "Enable" + path, False)
    return True


@action("get_timeline")
def get_timeline(ctx, args):
    from ... import joints, timeline_ops
    from .. import assembly_facts

    doc = ctx.need_doc()
    tl = timeline_ops.timeline(doc)
    values = _values_of(doc)
    rows = []
    start = int(args.get("start", 0))
    shown, _left = reply.page(tl.items, args.get("limit", reply.STEPS), start)
    for k, item in enumerate(shown):
        progress.step("reading the steps", k, len(shown))
        obj = doc.getObject(item.name)
        row = {
            "index": item.index,
            "id": item.name,
            "name": item.display,
            "kind": item.kind,
            "type": obj.TypeId if obj is not None else item.type_id,
            "body": item.body,
            "state": item.state,
        }
        if item.component:
            row["component"] = item.component_name or item.component
        if item.suppressed:
            row["suppressed"] = True
        if item.status != "ok":
            row["status"] = item.status
            row["message"] = item.message
        if item.group:
            row["group"] = item.group
            row["group_name"] = item.group_name
        if obj is not None and joints.is_joint(obj):
            row["values"] = assembly_facts.step_line(obj)  # (from where to where it moves)
        elif item.name in values:
            row["values"], cut = reply.few(values[item.name], args.get("values", reply.VALUES))
            if cut:
                row["more_values"] = cut  # (get_step has them all)
        if row["kind"]:
            row = reply.usual(row, state="done", type=row["type"])
        where = where_words.spot(obj) if obj is not None else ""
        if where:
            row["where"] = where
        rows.append(row)
    after = tl.items[tl.marker - 1].name if 0 < tl.marker <= len(tl.items) else None
    out = {
        "steps": rows,
        "history_marker": {"after_step": after, "slot": tl.marker, "at_end": tl.at_end},
    }
    later = len(tl.items) - start - len(rows)
    if len(rows) < len(tl.items):
        out["count"] = len(tl.items)
    if later > 0:
        out["more_steps"] = reply.more(later, "start: %d" % (start + len(rows)))
    return json_result(out)


# -- what kind of step --------------------------------------------------------------------------
_NATIVE = {
    "PartDesign::Pad": "extrude",
    "PartDesign::Pocket": "extrude",
    "PartDesign::Revolution": "revolve",
    "PartDesign::Groove": "revolve",
    "PartDesign::Fillet": "fillet",
    "PartDesign::Chamfer": "chamfer",
    "PartDesign::Thickness": "shell",
    "PartDesign::Hole": "hole",
    "PartDesign::LinearPattern": "pattern_rect",
    "PartDesign::PolarPattern": "pattern_circ",
}


def step_kind(obj):
    """The kind of edit a step takes (the name of its *_edit design step, or a kind of
    our own)."""
    from ... import (
        align,
        blend,
        coil,
        combine,
        construct,
        drafting,
        emboss,
        extrude,
        fillet_sets,
        gear,
        hardware,
        hole,
        loft,
        move,
        move_face,
        pattern,
        pipe,
        presspull,
        primitives,
        replace_face,
        revolve,
        rib,
        scale,
        shelling,
        silhouette,
        split,
        split_face,
        surface,
        sweep,
        text,
        thread,
    )

    from . import sheetmetal_actions  # (SHEET METAL, PLASTIC, SURFACE > MODIFY steps)

    found = sheetmetal_actions.edit_kind(obj)
    if found:
        return found
    checks = (
        ("sketch", lambda o: o.TypeId == "Sketcher::SketchObject"),
        ("text", text.is_text),
        ("fusion_pattern", pattern.is_pattern),
        ("sf_revolve", revolve.is_revolve),
        ("sf_pipe", pipe.is_ours),  # (before the sweep: a Pipe is FreeCAD's pipe feature too)
        ("sf_sweep", sweep.is_sweep),
        ("sf_loft", loft.is_loft),
        ("sf_rib", rib.is_rib),
        ("sf_shell", shelling.is_shell),
        ("sf_draft2", drafting.is_draft),
        ("sf_scale_sketch", scale.is_sketch_scale),
        ("sf_scale", scale.is_scale),
        ("sf_coil", coil.is_ours),
        ("sf_gear", gear.is_ours),
        ("sf_primitive", primitives.is_ours),
        ("sf_hardware", hardware.is_hardware),
        ("fillet_sets", fillet_sets.is_sets),
        ("blend", blend.is_blend),
        ("sf_surface", surface.is_surface_step),
        ("combine", combine.is_combine),
        ("split_body", split.is_split),
        ("move_bodies", move.is_move),
        ("replace_face", replace_face.is_replace_face),
        ("split_face", split_face.is_split_face),
        ("silhouette_split", silhouette.is_silhouette),
        ("align_bodies", align.is_align),
        ("move_face", move_face.is_move_face),
        ("extrude", extrude.is_extrude),
        ("hole", hole.is_hole),
        ("thread", thread.is_thread),
        ("emboss", emboss.is_emboss),
        ("press_pull", presspull.is_press_pull),
        ("construct", lambda o: o.TypeId in construct.DATUM_TYPES),
    )
    for kind, test in checks:
        try:
            if test(obj):
                return kind
        except Exception:
            continue
    return _NATIVE.get(obj.TypeId)


def _read(obj, kind):
    """The step's options as its dialog shows them (JSON-ready), or None."""
    from ... import (
        align,
        blend,
        coil,
        combine,
        construct,
        drafting,
        emboss,
        extrude,
        fillet_sets,
        gear,
        hardware,
        hole,
        loft,
        move,
        move_face,
        pattern,
        pipe,
        primitives,
        replace_face,
        revolve,
        rib,
        scale,
        shelling,
        silhouette,
        split,
        split_face,
        surface,
        sweep,
        text,
        thread,
    )

    readers = {
        "text": lambda o: text.spec_of(o),
        "fusion_pattern": lambda o: dict(zip(("kind", "options"), pattern.read(o))),
        "sf_revolve": lambda o: dict(zip(("profiles", "axis", "options"), revolve.read(o))),
        "sf_sweep": lambda o: sweep.read(o),
        "sf_loft": lambda o: loft.read(o),
        "sf_rib": lambda o: rib.read(o),
        "sf_shell": lambda o: dict(zip(("base", "faces", "options", "formulas"), shelling.read(o))),
        "sf_draft2": lambda o: dict(
            zip(("base", "plane", "faces", "options", "formula"), drafting.read(o))
        ),
        "sf_scale": lambda o: dict(zip(("base", "point", "options", "formulas"), scale.read(o))),
        "sf_coil": lambda o: coil.read(o),
        "sf_pipe": lambda o: pipe.read(o),
        "sf_gear": lambda o: gear.read(o),
        "sf_primitive": lambda o: dict(zip(("kind", "ref", "options"), primitives.read(o))),
        "sf_hardware": lambda o: hardware.read(o),
        "fillet_sets": lambda o: fillet_sets.told(o),
        "blend": lambda o: {
            "kind": blend.kind_of(o),
            "options": blend.read(o),
            "edges": blend.refs_of(o)[1],
        },
        "sf_surface": lambda o: dict(zip(("kind", "refs", "options"), surface.read(o))),
        "combine": lambda o: combine.read(o),
        "split_body": lambda o: split.read(o),
        "move_bodies": lambda o: move.read(o)[0],
        "replace_face": lambda o: replace_face.read(o),
        "split_face": lambda o: split_face.read(o),
        "silhouette_split": lambda o: silhouette.read(o),
        "align_bodies": lambda o: align.read(o),
        "move_face": lambda o: move_face.read(o),
        "extrude": lambda o: dict(zip(("profiles", "options"), extrude.read(o))),
        "hole": lambda o: hole.read(o),
        "thread": lambda o: thread.read(o),
        "emboss": lambda o: dict(
            zip(("base", "profiles", "faces", "options", "formulas"), emboss.read(o))
        ),
        "construct": lambda o: dict(
            zip(("preset", "refs", "points", "values", "formulas"), construct.read(o) or ())
        ),
    }
    from . import sheetmetal_actions

    reader = readers.get(kind) or sheetmetal_actions.READERS.get(kind)
    if reader is None:
        return None
    return jsonable(reader(obj))


@action("get_step")
def get_step(ctx, args):
    from ... import flatpattern, joints, timeline_ops

    obj = ctx.resolve(args["step"])
    doc = obj.Document
    kind = step_kind(obj)
    info = {"id": obj.Name, "label": obj.Label, "type": obj.TypeId, "kind": kind}
    try:
        item = timeline_ops.timeline(doc).find(obj.Name)
        if item is not None:
            info.update(
                name=item.display, state=item.state, status=item.status, suppressed=item.suppressed
            )
            if item.message:
                info["message"] = item.message
                limit = out_of_date.largest_blend(obj) if item.status == "error" else None
                if limit:
                    info["largest_that_fits_mm"] = limit
    except Exception:
        pass
    try:
        info["uses"] = sorted(timeline_ops.uses(obj))
    except Exception:
        pass
    if joints.is_joint(obj):
        from .. import assembly_facts
        from .assemble_actions import joint_keys

        info.update(kind="joint", definition=assembly_facts.joint_row(obj))
        info["edit_step_sets"] = list(joint_keys(obj))
        way = assembly_facts.way_text(obj).strip()
        info["note"] = "drive_joint moves it." + (" " + way if way else "")
    elif kind == "sketch":
        info["note"] = "A sketch: read it with get_sketch."
    elif getattr(obj, "Fission180Type", "") == "Code":
        from .code_actions import told

        info.update(told(obj))
    elif flatpattern.is_flat_pattern(obj):
        from .sheetmetal_actions import flat_definition

        info["kind"] = "flat_pattern"
        info["note"] = 'edit_step set {"face": selector} lays it flat from another face.'
        try:
            info["definition"] = flat_definition(obj)
        except Exception as exc:
            info["definition_error"] = str(exc)
    else:
        try:
            read = _read(obj, kind)
            if read is not None:
                info["definition"] = _way_said(obj, read) if kind == "extrude" else read
        except Exception as exc:
            info["definition_error"] = str(exc)
    if not joints.is_joint(obj) and kind != "sketch":
        keys = _option_keys(obj, kind)
        if keys:
            info["edit_step_sets"] = [k for k in keys if k != "expressions"]
    values = _values_of(doc).get(obj.Name)
    if values:
        info["values"] = values
    if kind == "sketch" and where_words.spot(obj):
        info["where"] = where_words.spot(obj)
    formulas = {p: e for p, e in obj.ExpressionEngine}
    if formulas:
        from ... import parameters_core

        info["formulas"] = {
            p: parameters_core.from_freecad(e, obj.Name) for p, e in formulas.items()
        }
    return json_result(info)


# -- edit -----------------------------------------------------------------------------------------
_EDIT_OPS = {
    "fusion_pattern": "pattern_edit",
    "sf_revolve": "sf_revolve_edit",
    "sf_sweep": "sf_sweep_edit",
    "sf_loft": "sf_loft_edit",
    "sf_rib": "sf_rib_edit",
    "sf_shell": "sf_shell_edit",
    "sf_draft2": "sf_draft2_edit",
    "sf_scale": "sf_scale_edit",
    "sf_coil": "sf_primitive_edit",
    "sf_pipe": "sf_primitive_edit",
    "sf_primitive": "sf_primitive_edit",
    "sf_gear": "sf_gear_edit",
    "sf_hardware": "sf_hardware_edit",
    "sf_surface": "sf_surface_edit",
    "combine": "body_tool_edit",
    "split_body": "body_tool_edit",
    "move_bodies": "body_tool_edit",
    "replace_face": "modify_edit",
    "split_face": "modify_edit",
    "silhouette_split": "modify_edit",
    "align_bodies": "modify_edit",
    # SHEET METAL, PLASTIC, SURFACE > MODIFY (sheetmetal_actions.edit_kind)
    "sf_flange": "sf_flange_edit",
    "sf_sm_more": "sf_sm_more_edit",
    "sf_snap_fit": "sf_snap_fit_edit",
    "sf_lip": "sf_lip_edit",
    "sf_surface_modify": "sf_surface_modify_edit",
}
_EXTRUDE_KEYS = {
    "distance": "distance",
    "distance2": "distance2",
    "taper": "taper",
    "taper2": "taper2",
    "direction": "direction",
    "operation": "operation",
    "measurement": "measurement",
    "start_offset": "start_offset",
    "object_offset": "object_offset",
    "object_offset2": "object_offset2",
    "bodies": "bodies",
}
# Steps that act on several bodies: an edit names them as the tool does (ids or names, "auto")
_TAKES_BODIES = ("extrude", "sf_revolve", "sf_sweep", "sf_loft")


def _option_keys(obj, kind):
    """The option names an edit of this kind of step takes (the options its dialog shows:
    get_step's definition), or None when they cannot be listed here (the edit then checks
    them itself, or the "nothing changed" check below catches a name it ignored)."""
    from ... import (
        blend,
        coil,
        combine,
        drafting,
        emboss,
        gear,
        hole,
        loft,
        pattern,
        pipe,
        primitives,
        replace_face,
        revolve,
        rib,
        shelling,
        silhouette,
        split_face,
        surface,
        sweep,
        thread,
    )
    from ..ops import bodies_ops, core, hardware_ops

    refs = ("target", "tool", "direction", "from", "to")  # (modify_edit: picked again)
    readers = {
        "blend": lambda o: blend.read(o),
        "hole": lambda o: hole.read(o),
        "thread": lambda o: thread.read(o),
        "emboss": lambda o: emboss.read(o)[3],
        "sf_shell": lambda o: list(shelling.read(o)[2]) + ["thickness"],
        "sf_primitive": lambda o: primitives.read(o)[2],
        "sf_coil": lambda o: coil.read(o)[1],
        "sf_pipe": lambda o: list(pipe.read(o)[1]) + ["path"],
        "sf_gear": lambda o: gear.read(o)[1],
        "sf_draft2": lambda o: drafting.read(o)[3],
        "sf_revolve": lambda o: list(revolve.read(o)[2]) + ["expressions"],
        "sf_sweep": lambda o: list(sweep.read(o)[3]) + ["expressions"],
        "sf_loft": lambda o: loft.read(o)[3],
        "sf_rib": lambda o: rib.read(o)[1],
        "sf_surface": lambda o: surface.read(o)[2],
        "combine": lambda o: combine.read(o),
        "fusion_pattern": lambda o: [k for k in pattern.read(o)[1] if k != "frames"] + ["type"],
        "replace_face": lambda o: list(replace_face.read(o)) + list(refs),
        "split_face": lambda o: list(split_face.read(o)) + list(refs),
        "silhouette_split": lambda o: list(silhouette.read(o)) + list(refs),
        "split_body": lambda o: ("tool", "extend"),
        "move_bodies": lambda o: bodies_ops.MOVE_KEYS
        + ("pivot", "from_point", "to_point", "bodies"),
        "sf_hardware": lambda o: hardware_ops.HARDWARE_KEYS,
        "sf_scale": lambda o: ("factor", "factors"),
        "sf_scale_sketch": lambda o: ("factor",),
        "move_face": lambda o: ("move", "rotate"),
        "extrude": lambda o: tuple(_EXTRUDE_KEYS) + ("through_all", "flip"),
        "construct": lambda o: ("distance", "angle", "fraction", "distance_type"),
    }
    from . import sheetmetal_actions

    reader = readers.get(kind) or sheetmetal_actions.OPTION_KEYS.get(kind)
    if reader is None:
        reader = (lambda o: core._EDIT_PROPS[kind]) if kind in core._EDIT_PROPS else None
    if reader is None:
        return None
    try:
        return sorted(str(k) for k in reader(obj))
    except Exception as exc:
        warn("AI edit_step: the options of %s could not be listed (%s)" % (obj.Name, exc))
        return None


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _numeric_options(obj, kind, changes):
    """The options of `changes` that hold a number in the step now (a text given for one is a
    value or a formula, not a word like "cut")."""
    from ..ops import core

    out = set(core._EDIT_PROPS.get(kind, {})) & set(changes)
    try:
        read = _read(obj, kind)
    except Exception:
        read = None

    def walk(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in changes and _is_number(item):
                    out.add(key)
                elif key != "expressions":
                    walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(read)
    return out


def _norm(key):
    return str(key).strip().lower().replace(" ", "_").replace("-", "_")


# The tool whose words an option of a kind of step takes (join | cut ...)
_WORDS_OF = {
    "extrude": "extrude", "hole": "hole", "thread": "thread", "emboss": "emboss",
    "sf_shell": "shell", "sf_coil": "coil", "sf_pipe": "pipe", "sf_sweep": "sweep",
    "sf_loft": "loft", "sf_rib": "rib", "sf_revolve": "revolve", "sf_gear": "gear",
    "combine": "combine",
}  # fmt: skip


def _check_words(obj, kind, changes):
    """Refuse a word an option does not know ("loosest" for a thread's class was stored with
    "Done": blind round 3)."""
    from .. import catalog, thread_facts

    now = _flat(_read(obj, kind) if any(isinstance(v, str) for v in changes.values()) else {})
    if changes.get("thread_class") and "thread_class" in now:
        given = {"thread_class": changes["thread_class"]}
        try:  # (and spelled as Fission 180 has it: "6h" in a hole is 6H)
            changes.update(
                thread_facts.checked(given, changes.get("standard", now.get("standard")), True)
            )
        except thread_facts.NotOffered as exc:
            raise UserError("%s: %s Nothing was changed." % (obj.Label, exc))
    entry = catalog.tool(_WORDS_OF.get(kind, "")) or {}
    known = (entry.get("input_schema") or {}).get("properties") or {}
    for key, value in changes.items():
        words = known.get(key, {}).get("enum") or ()
        if isinstance(value, str) and now.get(key) in words and value not in words:
            raise UserError(
                "%s: %s is one of %s, not %r. Nothing was changed."
                % (obj.Label, key, ", ".join(str(w) for w in words), value)
            )


def _flat(read):
    """The options of a step in one dict (its reader keeps them in "options" for some)."""
    read = read if isinstance(read, dict) else {}
    return dict(read, **(read["options"] if isinstance(read.get("options"), dict) else {}))


def _checked_changes(obj, kind, changes):
    """set with the option names as the step has them: "Radius" / "Length" (get_step's
    values spellings) become radius / length, a shell's thickness becomes its inside or
    outside wall (as the shell tool reads it). A name the step does not have is refused with
    the ones it has, instead of being ignored with "Done"."""
    keys = _option_keys(obj, kind)
    if keys is None:
        return changes
    if kind == "hole":
        keys = list(keys) + ["fastener_head"]  # (the hole tool's: sizes the head's pocket)
        if "through_all" in changes:  # (the hole tool's word for it)
            changes = dict(changes)
            changes.setdefault("extent", "all" if changes.pop("through_all") else "distance")
    known = {_norm(k): k for k in keys}
    out = {}
    unknown = []
    for key, value in changes.items():
        name = key if key in keys else known.get(_norm(key))
        if name is None:
            unknown.append(key)
        else:
            out[name] = value
    if unknown:
        shown = [k for k in keys if k != "expressions"]
        raise UserError(
            "%s has no option %s: set takes %s (get_step shows their values). Nothing was "
            "changed." % (obj.Label, ", ".join(repr(k) for k in unknown), ", ".join(shown))
        )
    if kind == "sf_shell" and "thickness" in out:
        from ... import shelling

        thickness = out.pop("thickness")
        direction = out.get("direction") or shelling.read(obj)[2].get("direction", "inside")
        for side in ("inside", "outside"):
            if direction in (side, "both"):
                out.setdefault(side, thickness)
    return out


class _EditState:
    """What an edit can change, to tell an edit that changed nothing: the step's options,
    its formulas, its own shape and every solid. Two states are equal when all of them are.

    The step's own shape is measured (volume, area, length, faces, edges, box) only when
    everything else is equal: its Volume and Area took about 0.8 s each time on a
    3,000-face part, and an edit that changed the options never needs them (efficiency
    sweep S01-03). They are measured later on the shape as it was taken (a shape does not
    change); the box is read at once, as before (FreeCAD's box can use the view's mesh,
    which the recompute adds). A measure that fails makes that side's own shape None, as
    before."""

    def __init__(self, doc, obj, kind):
        try:
            self.definition = json_result(_read(obj, kind))["text"] if kind else None
        except Exception:
            self.definition = None
        self.shape = self.facts = self._own = None
        try:
            shape = obj.Shape
            box = shape.BoundBox
            self.facts = (
                round(shape.Length, 6),
                shape.countSubElements("Face"),  # counted, not listed (same numbers)
                shape.countSubElements("Edge"),
                tuple(
                    round(v, 6)
                    for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
                ),
            )
            self.shape = shape
        except Exception:
            self.facts = None
        try:
            self.formulas = sorted(obj.ExpressionEngine)
        except Exception:
            self.formulas = None
        self.signature = executor.shape_signature(doc)

    def own(self):
        """(volume, area, length, faces, edges, box) of the step's own shape, or None."""
        if self.facts is None:
            return None
        if self._own is None:
            try:
                self._own = (round(self.shape.Volume, 6), round(self.shape.Area, 6)) + self.facts
            except Exception:
                self.facts = None  # as if measuring it had failed at once
                return None
        return self._own

    def __eq__(self, other):
        if not isinstance(other, _EditState):
            return NotImplemented
        return (
            self.definition == other.definition
            and self.formulas == other.formulas
            and self.signature == other.signature
            and self.own() == other.own()
        )

    def __ne__(self, other):
        equal = self.__eq__(other)
        return equal if equal is NotImplemented else not equal


def _edit_state(doc, obj, kind):
    return _EditState(doc, obj, kind)


class _Unchanged(UserError):
    """An edit that left the step exactly as it was (taken back: no Undo step)."""


def _way_said(obj, read):
    """An extrude's options with distance and flip as the extrude tool takes them: "flip": false
    stood beside "distance": -8 for one that goes the other way (blind round 3)."""
    options = dict(read["options"])
    options.update(distance=abs(options["distance"]), flip=options["distance"] < 0)
    way = where_words.extrude_way(obj)
    return dict(read, options=options, **({"goes": way} if way else {}))


def _redefine_sketch_plane(ctx, sketch, plane, offset=0.0):
    """Right-click a sketch > Redefine Sketch Plane: what was made from it follows. offset: mm
    off it, as create_sketch's, or a text ("3/8 in", "Box_H + 2": it follows that)."""
    import FreeCAD as App

    from ... import parameters, parameters_core, sketch_plane, timeline_ops
    from .. import formulas
    from ..ops import step_rules

    plane = str(plane)
    roles = {"XY": "XY_Plane", "XZ": "XZ_Plane", "YZ": "YZ_Plane"}
    if plane.upper() in roles:
        role, body = roles[plane.upper()], timeline_ops.body_of(sketch)
        found = [f for f in body.Origin.OriginFeatures if f.Role == role] if body else []
        if not found:
            raise UserError("%s is in no body, so its plane cannot be changed." % sketch.Label)
        target = (found[0], "")
    else:
        name, _dot, face = plane.partition(".")
        target = (ctx.resolve(name), face)
        if not face and target[0].TypeId not in ("PartDesign::Plane", "App::Plane"):
            raise UserError('%s is no plane: name one of its flat faces ("%s.Face1").' % (name, name))
    doc = sketch.Document
    before = _broken(doc)
    was = where_words.level(sketch) or "on %s" % (where_words.own_plane(sketch) or "its plane")
    try:
        typed = formulas.edit_values(doc, {"offset": offset or 0.0}, ("offset",))
    except parameters_core.ParameterError as exc:
        raise UserError("offset: %s Nothing was changed." % exc)
    off = float(typed[0]["offset"])
    if off and target[1]:
        raise UserError("offset goes with a plane, not with a face: the sketch lies on the face.")

    def work():
        parameters.set_expression(sketch, parameters.OFFSET_PATH, None)  # (else it stayed put)
        sketch_plane.place(sketch, target)
        if off or typed[1]:
            up = step_rules.offset_along({"rules": step_rules.RULES}, plane.upper(), off)
            sketch.AttachmentOffset = App.Placement(App.Vector(0, 0, up), App.Rotation())
            formulas.bind_steps(doc, [sketch], dict(typed[1]))
            timeline_ops.recompute(doc)

    try:
        ctx.change(work)
    except sketch_plane.PlaneRefused as exc:
        raise UserError("%s Nothing was changed." % exc)
    now = where_words.level(sketch) or "on %s" % plane
    words = " It is %s now (was %s)." % tuple(t.replace(MOVES_IT, "") for t in (now, was))
    words += where_words.ways_from(sketch)
    return ctx.done("Done: %s.%s" % (ctx.title, words), doc, before)


MOVES_IT = " (edit_step offset moves it)"


def _by_its_tool(ctx, obj, changes):
    """A Code step's values and a lattice's sizes set by edit_step: done by the tool that made the
    step, when that takes them as they are given (else None: the refusal names the tool)."""
    from ... import code_step, mesh
    from .. import catalog

    if code_step.is_code(obj):
        from .code_actions import code_part

        own = ("code", "operation", "body", "name", "values")
        given = {k: v for k, v in changes.items() if k in own}
        values = dict(given.pop("values", None) or {}, **{k: v for k, v in changes.items() if k not in own})
        return code_part(ctx, dict(given, step=obj.Name, **({"values": values} if values else {})))
    if mesh.kind(obj) == "Lattice":
        from .lattice_actions import lattice

        given = {str(k).strip().lower().replace(" ", "_"): v for k, v in changes.items()}
        given = {"skin" if k == "skin_thickness" else k: v for k, v in given.items()}
        given["lattice"] = obj.Name
        if not catalog.validate("lattice", given):
            return lattice(ctx, given)
    return None


@action("edit_step")
def edit_step(ctx, args):
    from ... import flatpattern, joints
    from .assemble_actions import edit_joint
    from .sheetmetal_actions import edit_flat

    obj = ctx.resolve(args["step"])
    doc = obj.Document
    others = [ctx.resolve(name) for name in dict.fromkeys(args.get("also") or [])]
    others = [o for o in others if o is not obj]
    changes = dict(args.get("set") or {})
    if others and any(joints.is_joint(o) or step_kind(o) == "sketch" for o in [obj, *others]):
        raise UserError("also takes no joint and no sketch: change those one at a time.")
    if joints.is_joint(obj):
        return edit_joint(ctx, obj, changes)
    if flatpattern.is_flat_pattern(obj) and not others:
        return edit_flat(ctx, obj, changes)
    if changes and not others:
        done = _by_its_tool(ctx, obj, changes)
        if done is not None:
            return done
    if step_kind(obj) == "sketch" and changes and set(changes) <= {"plane", "offset"}:
        plane = changes.get("plane") or where_words.own_plane(obj)
        if plane:
            offset = changes.get("offset")
            if offset is None and str(plane).upper() in ("XY", "XZ", "YZ"):  # (it was dropped)
                at, formula = where_words.offset_of(obj)
                offset = formula or at
            return _redefine_sketch_plane(ctx, obj, plane, offset)
    edits = [_edit_plan(ctx, args, o) for o in [obj, *others]]
    before = _broken(doc)
    if len(edits) == 1:
        return _edit_one(ctx, doc, edits[0], before)

    def work():
        for _obj, _kind, _changes, one, _builder in edits:
            one()
        now = [e[4].objects.get(name) for e, name in zip(edits, names)]  # (a Shell is made anew)
        if all(
            o is not None and executor._alive(o) and _edit_state(doc, o, e[1]) == was
            for o, e, was in zip(now, edits, states)
        ):
            raise _Unchanged(names[0])

    states = [_edit_state(doc, e[0], e[1]) for e in edits]
    names = [e[0].Name for e in edits]
    try:
        ctx.change(work)
    except _Unchanged:
        return bridge_core.result("No change: these steps already have these values.")
    return ctx.done("Done: %s and %d more." % (ctx.title, len(edits) - 1), doc, before)


def _body_named(ctx, name):
    from ... import bodies

    found = bodies.body_of(ctx.resolve(name, "body")) if isinstance(name, str) else name
    if found is None:
        raise UserError("bodies: %s is not a body. Nothing was changed." % name)
    return found


def _edit_plan(ctx, args, obj):
    """(step, its kind, the changes, work(changes) that makes them, builder) of an edit_step."""
    from ... import parameters_core
    from .. import formulas

    doc = obj.Document
    kind = step_kind(obj)
    changes = dict(args.get("set") or {})
    if kind is None:
        from ... import mesh

        if mesh.kind(obj) == "Lattice":
            raise UserError(
                "The lattice tool changes this step: lattice with lattice: %r and the new values "
                "(set_model_parameter ties one of its numbers to a formula)." % obj.Name)
        from ... import code_step

        if code_step.is_code(obj):
            raise UserError("The code_part tool changes this step: code_part with step: %r and values or code." % obj.Name)
        raise UserError("Fission 180 cannot edit a %s step here." % obj.TypeId.split("::")[-1])
    if kind == "sketch":
        raise UserError(
            "A sketch is changed with set_sketch_dimension (sizes; keep_through is there too), "
            "add_to_sketch, sketch_constraint and sketch_delete; edit_step takes only its plane "
            '({"plane": "XZ"}, {"offset": 5}: mm off it or a formula, a construction plane\'s id, or a flat face as "Extrude1.Face6").'
        )
    if kind == "fillet_sets":
        from ... import fillet_sets

        raise UserError(
            "Change this %s's sizes with set_model_parameter (label \"Set 1 %s\"...): list_parameters shows them."
            % (("chamfer", "Distance") if fillet_sets.kind_of(obj) == "chamfer" else ("fillet", "Size"))
        )
    if (args.get("add_edges") or args.get("add_faces")) and kind != "blend":
        raise UserError("add_edges / add_faces only apply to a fillet or chamfer.")
    changes = _checked_changes(obj, kind, changes)
    _check_words(obj, kind, changes)
    if kind in _TAKES_BODIES and isinstance(changes.get("bodies"), (list, tuple)):
        changes["bodies"] = [_body_named(ctx, name) for name in changes["bodies"]]
    try:
        changes, typed = formulas.edit_values(doc, changes, _numeric_options(obj, kind, changes))
    except parameters_core.ParameterError as exc:
        raise UserError("%s Nothing was changed." % exc)
    builder = ctx.builder(doc)

    def work(changes=changes):
        target = obj.Name
        builder.objects[target] = obj
        # a value given as a number no longer follows a formula it had; one given as a
        # parameter or formula follows that one (the hunt of 2026-12-21)
        follows = {k: v for k, v in typed.items() if changes.get(k) == v[1]}
        numbers = [k for k, v in changes.items() if _is_number(v)]
        kept = formulas.kept(obj)
        if kept is not None:
            changes = dict(changes)
            held = {k: v for k, v in kept.items() if k not in numbers}
            held.update({k: v[0] for k, v in follows.items()})
            if held != kept:
                changes["expressions"] = held
        else:
            formulas.let_go(obj, numbers)
        if kind in _EDIT_OPS:
            op = _EDIT_OPS[kind]
            builder.ops[target] = kind
            step = {"op": op, "target": target, "set": changes}
            if op == "sf_scale_sketch_edit":
                step = {"op": op, "target": target, "factor": changes.get("factor")}
            builder.run(step)
        elif kind == "sf_scale_sketch":
            if "factor" not in changes:
                raise UserError('A sketch scale takes set {"factor": ...}.')
            builder.run(
                {"op": "sf_scale_sketch_edit", "target": target, "factor": changes["factor"]}
            )
        elif kind == "move_face":
            step = {"op": "move_face_edit", "target": target}
            for key in ("move", "rotate"):
                if key in changes:
                    step[key] = changes[key]
            if len(step) == 2:
                raise UserError(
                    'A face move takes set {"move": [dx, dy, dz]} or {"rotate": '
                    '{"axis": [x, y, z], "angle": deg, "center": [x, y, z]}}.'
                )
            builder.run(step)
        elif kind == "blend":
            step = {"op": "blend_edit", "target": target, "set": changes}
            for key in ("add_edges", "add_faces"):
                if key in args:
                    step[key] = args[key]
            builder.run(step)
        elif kind == "extrude":
            builder.objects[target] = _edit_extrude(doc, obj, changes)
        elif kind == "hole":
            _edit_with(doc, obj, changes, "hole")
        elif kind == "thread":
            _edit_with(doc, obj, changes, "thread")
        elif kind == "emboss":
            _edit_with(doc, obj, changes, "emboss")
        elif kind == "construct":
            _edit_construct(doc, obj, changes)
        elif kind == "text":
            _edit_text(doc, obj, changes)
        else:  # PartDesign's own features and Press Pull: the "edit" step's option names
            builder.ops[target] = kind
            builder.run({"op": "edit", "target": target, "set": changes})
        compute.recompute(doc)
        if follows:
            made = builder.objects.get(target)
            formulas.bind_steps(doc, [made if executor._alive(made) else obj], follows)
            doc.recompute()
        ctx.untied = follows

    return obj, kind, changes, work, builder


def _edit_one(ctx, doc, edit, before):
    obj, kind, changes, work, builder = edit
    state = _edit_state(doc, obj, kind)
    name = obj.Name
    sizes, way = change_notes.sizes(obj), where_words.extrude_way(obj)

    def checked_work():
        work()
        if _edit_state(doc, obj, kind) == state:
            raise _Unchanged(obj.Label)  # (taken back by ctx.change: no Undo step)

    began = time.perf_counter()
    try:
        ctx.change(checked_work)
    except _Unchanged:
        return bridge_core.result(
            "No change: %s already has these values, so nothing was done (no Undo step). "
            "get_step shows its options and values." % obj.Label
        )
    except Exception as exc:
        text = executor._plain(exc)
        extra = ""
        if value_fit.is_limit(text) and edit_candidates(kind, changes):
            took = time.perf_counter() - began  # (what one try of the search will take)
            extra = _largest_edit(ctx, doc, kind, changes, work, took)
        if not extra:
            raise
        text = executor._clean(text).rstrip()
        raise UserError(
            "Not done (%s): %s%s%s" % (ctx.title, text, "" if text.endswith(".") else ".", extra)
        )
    made = builder.objects.get(name)  # (some edits make the step anew: a Shell's)
    words = ""
    if made is not None and executor._alive(made):
        obj = made
        if made.Name != name:
            words = " The step was made anew: its id is now %r." % made.Name
    facts = step_words.row(obj) if executor._alive(obj) else ""
    facts += where_words.edges_at(obj) if facts and executor._alive(obj) else ""
    alive = executor._alive(obj)
    changed = change_notes.changed_words(sizes, change_notes.sizes(obj)) if alive else ""
    if facts and not (changed and kind == "extrude"):  # (an extrude's facts are its distance)
        words += " It is now: %s." % facts
    words += changed + change_notes.pattern_words(obj)
    if alive:
        goes = where_words.extrude_way(obj)
        if goes and goes != way:
            words += " It goes %s now (was %s)." % (goes, way)
    words += where_words.others_words(obj) if kind in _TAKES_BODIES else ""
    words += where_words.thread_words(obj) if kind == "thread" else ""
    return ctx.done("Done: %s.%s" % (ctx.title, words), doc, before)


# Values of a step whose safe side is toward 0 (value_fit, as the dialogs hold them), per
# kind of step; "*": every kind not named.
_EDIT_LIMITED = {
    "extrude": ("taper", "taper2"),
    "*": (
        "radius",
        "chord",
        "start",
        "end",
        "distance",
        "distance2",
        "size",
        "size2",
        "thickness",
        "inside",
        "outside",
        "angle",
        "angle2",
        "torus_diameter",
        "section_size",
        "hole",
        "fillet",
        "backlash",
    ),
}
_EDIT_NOT_LIMITED = (
    "construct",
    "hole",
    "thread",
    "text",
    "fusion_pattern",
    "sf_scale",
    "sf_revolve",
    "emboss",
    "move_face",
    "sf_scale_sketch",
    "sf_hardware",
)


def edit_candidates(kind, changes):
    """[(key, value)] of the size values an edit sets that may not fit (tried in order)."""
    if kind in _EDIT_NOT_LIMITED:
        return []
    keys = _EDIT_LIMITED.get(kind, _EDIT_LIMITED["*"])
    out = []
    for key, value in changes.items():
        if key.lower() not in keys or isinstance(value, bool):
            continue
        if isinstance(value, (int, float)) and value != 0:
            out.append((key, float(value)))
    return out


def _largest_edit(ctx, doc, kind, changes, work, per_try=0.0):
    """The sentence giving the largest value of an edit that fits (value_fit, found by
    trying values in transactions that are taken back, within one time budget), or ""."""
    # What was broken before the edit: read once, with the refused edit's failures cleared (a
    # later step it broke was still marked so, counted as broken before in every try, and
    # "largest distance that fits: 0.99 mm" was a value refused for the same step).
    doc.recompute()
    before = _broken(doc)

    def trial(key, value):
        new = dict(changes)
        new[key] = value
        doc.openTransaction("AI: trying a value")
        try:
            work(new)
            return not executor.breaks(doc, before)
        except Exception:
            return False
        finally:
            doc.abortTransaction()
            # (FreeCAD leaves a step open that recorded nothing: the next change, a person's
            # click, was filed under "AI: trying a value", a step of its own in the Undo list)
            executor._close_left_transaction("AI: trying a value", True)

    try:
        items = []
        for key, value in edit_candidates(kind, changes):
            unit = "deg" if "angle" in key.lower() or "taper" in key.lower() else "mm"
            items.append(
                (lambda v, k=key: trial(k, v), value_fit.words_for(key), unit, value, "set." + key)
            )
        return value_fit.search_sentence(items, value_fit.BUDGET, per_try)
    except Exception as exc:
        warn("AI edit_step: the largest value that fits was not found (%s)" % exc)
        return ""
    finally:
        try:
            doc.recompute()
        except Exception:
            pass


def _later(doc, obj):
    from ... import bodies, follow

    return follow.snapshot(bodies.body_of(obj), obj)


def _settle(doc, records):
    from ... import follow

    follow.recompute(doc, records, lambda: compute.recompute(doc))


def _edit_extrude(doc, feature, changes):
    from ... import extrude

    unknown = set(changes) - set(_EXTRUDE_KEYS) - {"through_all", "flip"}
    if unknown:
        raise UserError(
            "An extrude takes set with %s (not %s)."
            % (
                ", ".join(sorted(_EXTRUDE_KEYS) + ["through_all", "flip"]),
                ", ".join(sorted(unknown)),
            )
        )
    profiles, options = extrude.read(feature)
    sign = -1.0 if options.get("distance", 1.0) < 0 else 1.0
    for key, name in _EXTRUDE_KEYS.items():
        if key in changes:
            options[name] = changes[key]
    if changes.get("start_offset") and options["start"] == "profile":
        options["start"] = "offset"  # (the dialog's Start: Offset Plane; the offset did nothing)
    if "start_offset" in changes:
        options["expressions"] = {
            k: v for k, v in (options.get("expressions") or {}).items() if k != "start_offset"
        }
    if "distance" in changes:
        distance = float(changes["distance"])
        # (a minus distance goes the other way, as in extrude; a plus one keeps the way it has)
        options["distance"] = -abs(distance) if distance < 0 else sign * distance
        options["extent"] = "distance"
    if "flip" in changes:  # (the way extrude's flip means it: true against the profile's normal)
        away = -1.0 if changes["flip"] else 1.0
        options["distance"] = away * abs(options.get("distance", 10.0))
    if "through_all" in changes:
        options["extent"] = "all" if changes["through_all"] else "distance"
    records = _later(doc, feature)
    try:
        feature = extrude.update(feature, profiles, options) or feature
    except extrude.ExtrudeError as exc:
        raise UserError(str(exc))
    _settle(doc, records)
    return feature  # (made anew when its bodies changed: it stands in the first of them)


def _hole_changes(feature, old, changes):
    """The changes with size and designation agreeing, as the hole tool and the dialog make
    them ("make the holes fit M5": size "M5" alone was ignored, the hole stayed M6 and the
    answer said Done). A size that cannot count is refused, with what to set instead."""
    from ..ops import hole_ops
    from ..ops.core import BuildError

    changes = {k: v for k, v in changes.items() if k != "fastener_head"}
    tap = changes.get("tap_type", old["tap_type"])
    named = [k for k in ("size", "designation") if k in changes]
    if named and tap not in ("clearance", "tapped"):
        raise UserError(
            "%s is a %s hole: %s only counts with tap_type clearance (a screw goes through it) "
            "or tapped (the screw's thread is in it). Set tap_type with it, or set diameter. "
            "Nothing was changed." % (feature.Label, tap, " and ".join(named))
        )
    if (
        "diameter" in changes
        and tap in ("clearance", "tapped", "taper")
        and abs(float(changes["diameter"]) - feature.Diameter.Value) > 1e-6
    ):
        raise UserError(
            "%s is a %s hole for %s: its diameter comes from that size. Set size (or fit), or "
            "tap_type simple with the diameter. Nothing was changed."
            % (feature.Label, tap, changes.get("designation") or old["designation"])
        )
    if named or "standard" in changes:
        found = {"standard": changes.get("standard", old["standard"])}
        found.update({k: changes[k] for k in named})
        try:
            hole_ops._size_and_designation(found, {"op": "hole", "id": feature.Name})
        except BuildError as exc:
            raise UserError("%s. Nothing was changed." % exc)
        changes.update(found)
    return changes


def _edit_with(doc, feature, changes, kind):
    from ... import emboss, hole, thread

    records = _later(doc, feature)
    if kind == "hole":
        options = hole.read(feature)
        options.update(_hole_changes(feature, options, changes))
        if changes.get("fastener_head"):
            options = hole.with_fastener_head(options)
        try:
            hole.apply(feature, options)
        except hole.HoleError as exc:
            raise UserError(str(exc))
    elif kind == "thread":
        from .. import thread_facts

        options = thread.read(feature)
        options.update(changes)
        try:
            options.update(
                thread_facts.checked(changes, options["standard"], bool(options["modeled"]))
            )
            thread.apply(feature, None, options)
        except (thread.ThreadError, thread_facts.NotOffered) as exc:
            raise UserError("%s Nothing was changed." % (str(exc)[:1].upper() + str(exc)[1:]))
    else:
        base, profiles, names, options, formulas = emboss.read(feature)
        options.update(changes)
        try:
            emboss.apply(feature, base, profiles, names, options, formulas)
        except Exception as exc:
            raise UserError(str(exc))
    _settle(doc, records)


def _edit_construct(doc, datum, changes):
    from ... import construct

    read = construct.read(datum)
    if read is None:
        raise UserError(
            "%s was not made by Fission 180's CONSTRUCT: it cannot be edited here." % datum.Label
        )
    key, refs, points, values, formulas = read
    unknown = set(changes) - {"distance", "angle", "fraction", "distance_type"}
    if unknown:
        raise UserError(
            "A construction takes set with distance, angle, fraction, " "distance_type."
        )
    values = dict(values or {})
    values.update(changes)
    try:
        construct.update(datum, key, refs, values, points, formulas)
    except construct.ConstructError as exc:
        raise UserError(str(exc))


def _edit_text(doc, obj, changes):
    from ... import text

    spec = text.spec_of(obj)
    unknown = set(changes) - set(spec)
    if unknown:
        raise UserError("A text takes set with %s." % ", ".join(sorted(spec)))
    spec.update(changes)
    try:
        text.check_spec(spec)
        text.apply_spec(obj, spec)
    except text.TextError as exc:
        raise UserError(str(exc))


# -- the marker and the steps --------------------------------------------------------------------
def _names(ctx, idents):
    return [ctx.resolve(i, "step").Name for i in idents]


@action("roll_timeline")
def roll_timeline(ctx, args):
    from ... import timeline_core, timeline_ops

    doc = ctx.need_doc()
    tl = timeline_ops.timeline(doc)
    before = None
    if "to" in args:
        where = {"previous": "prev"}.get(args["to"], args["to"])
        tips = timeline_core.tips_for_step(tl, where)
        if tips is None and where in ("end", "next") and not tl.at_end:
            # only steps outside the bodies are after the marker (a mirrored body, a pasted
            # component): the Tips are the end's already
            timeline_ops.roll_to_end(doc)
        elif tips is None:
            return bridge_core.result(
                "The history marker is already there (%s)." % _marker_text(doc)
            )
        else:
            timeline_ops.roll(doc, tips)
    else:
        name = ctx.resolve(args.get("after") or args.get("before"), "step").Name
        names = tl.names()
        if name not in names:
            raise UserError("%r is not a timeline step." % name)
        slot = names.index(name) + (1 if "after" in args else 0)
        tips, before = timeline_core.marker_for_slot(tl, slot)
        if tips is None and (before or "") == (tl.before or ""):
            return bridge_core.result(
                "The history marker is already there (%s)." % _marker_text(doc)
            )
        timeline_ops.roll(doc, tips or {}, before=before)
    ctx.host.after_change(doc)
    return bridge_core.result("History marker moved: %s. %s" % (_marker_text(doc), summary(doc)))


def _marker_text(doc):
    from ... import timeline_ops

    tl = timeline_ops.timeline(doc)
    if tl.at_end:
        return "at the end"
    if tl.marker == 0:
        return "at the start (an empty design)"
    item = tl.items[tl.marker - 1]
    return "after %s (%s), %d step(s) rolled back" % (
        item.display,
        item.name,
        len(tl.items) - tl.marker,
    )


@action("suppress_step")
def suppress_step(ctx, args):
    from ... import timeline_ops

    doc = ctx.need_doc()
    names = _names(ctx, args["steps"])
    on = args.get("suppress", True)
    before = _broken(doc)
    try:
        with_them = timeline_ops.suppress_many(doc, names, on)
    except timeline_ops.TimelineError as exc:
        raise UserError(str(exc))
    ctx.host.after_change(doc)
    others = [n for n in (with_them or []) if n not in names]
    text = "%s %s." % ("Suppressed" if on else "Unsuppressed", ", ".join(names))
    if others:
        text += " With them (they depend on them): %s." % ", ".join(others)
    return ctx.done(text, doc, before)


@action("delete_step")
def delete_step(ctx, args):
    from ... import timeline_ops

    doc = ctx.need_doc()
    names = _names(ctx, args["steps"])
    before = _broken(doc)
    try:
        timeline_ops.delete(doc, names)
    except timeline_ops.TimelineError as exc:
        raise UserError(str(exc))
    from .. import executor

    executor.forget(doc.Name)
    ctx.host.after_change(doc)
    return ctx.done("Deleted %s (undo brings them back)." % ", ".join(names), doc, before)


@action("move_step")
def move_step(ctx, args):
    from ... import timeline_ops

    doc = ctx.need_doc()
    name = ctx.resolve(args["step"], "step").Name
    ref = ctx.resolve(args.get("before") or args.get("after"), "step").Name
    names = timeline_ops.timeline(doc).names()
    if name not in names or ref not in names:
        raise UserError("Both must be timeline steps.")
    slot = names.index(ref) + (0 if "before" in args else 1)
    before = _broken(doc)
    try:
        timeline_ops.move(doc, name, slot)
    except timeline_ops.TimelineError as exc:
        raise UserError("Not moved: %s" % exc)
    ctx.host.after_change(doc)
    return ctx.done(
        "Moved %s %s %s." % (name, "before" if "before" in args else "after", ref), doc, before
    )


@action("rename")
def rename(ctx, args):
    from ... import bodies, components, timeline_ops

    from ... import parameters, parameters_core

    doc = ctx.need_doc()
    text = args["name"].strip()
    if not text:
        raise UserError("The new name must not be empty.")
    target = args["target"]
    if target in parameters.own_names(doc) and doc.getObject(target) is None:

        def work():
            try:
                parameters.rename_user(doc, target, text)
            except parameters_core.ParameterError as exc:
                raise UserError(str(exc))

        ctx.change(work)
        return ctx.done(
            "Renamed the parameter %s to %s: every formula with it follows." % (target, text), doc
        )
    obj = ctx.resolve(target)
    old = obj.Label
    if components.is_component(obj):
        components.rename(doc, obj, text)
    elif bodies.is_body(obj) or obj.TypeId in ("TechDraw::DrawPage",):
        ctx.change(lambda: setattr(obj, "Label", text))
    else:
        timeline_ops.rename(doc, obj.Name, text)
    ctx.host.after_change(doc)
    return bridge_core.result("Renamed %s (id %r) to %r." % (old, obj.Name, obj.Label))


@action("group_steps")
def group_steps(ctx, args):
    from ... import timeline_ops

    doc = ctx.need_doc()
    if args.get("ungroup"):
        if not timeline_ops.ungroup(doc, args["group"]):
            raise UserError("There is no group %r (get_timeline lists the groups)." % args["group"])
        ctx.host.after_change(doc)
        return bridge_core.result("Ungrouped %s." % args["group"])
    names = _names(ctx, args["steps"])
    try:
        # the name goes in with the group: one undo step (no "Rename Group" after it)
        gid = timeline_ops.group(doc, names, (args.get("name") or "").strip() or None)
    except timeline_ops.TimelineError as exc:
        raise UserError(str(exc))
    ctx.host.after_change(doc)
    return bridge_core.result(
        "Grouped %s as %r (group id %r)." % (", ".join(names), args.get("name") or gid, gid)
    )


# -- parameters ----------------------------------------------------------------------------------
@action("list_parameters")
def list_parameters(ctx, args):
    from ... import parameters

    doc = ctx.need_doc()
    out = {
        **reply.person_unit(doc),
        "user": reply.parameters_table(
            [
                reply.usual(
                    {
                        k: _round(v) if k == "value" else person_units.shown(v) if k == "shown" else v
                        for k, v in row.items()
                    },
                    unit="mm",
                    expression="",
                    comment="",
                )
                for row in parameters.user_parameters(doc)
            ]
        )
    }
    texts = parameters.text_parameters(doc)
    if texts:
        out["text"] = texts
    derived = parameters.derived_parameters(doc)
    if derived:
        out["derived"] = derived
    if args.get("model", True) or args.get("step"):
        found = [r for r in parameters.model_parameters(doc) if not _joint_value_off(doc, r)]
        if args.get("step"):
            step = ctx.resolve(args["step"], "step").Name
            found = [row for row in found if row["object"] == step]
        rows = []
        start = int(args.get("start", 0))
        shown, _left = reply.page(found, args.get("limit", reply.PARAMETERS), start)
        labels, minus = {}, {}
        for row in shown:
            line = {"step": row["object"], "label": row["label"]}
            if row.get("name") and row["name"] != row["label"]:
                line["name"] = row["name"]
            line["value"] = _round(row["size"])
            if row["object"] not in minus:
                minus[row["object"]] = where_words.minus_side(doc.getObject(row["object"]))
            if row["label"] in minus[row["object"]]:
                line["side"] = "minus"  # (it is at -value)
            if row["unit"] != "mm":
                line["unit"] = row["unit"]
            if row["typed"]:
                line["expression"] = row["typed"]
            rows.append(line)
            if row["owner"] != row["object"]:
                labels[row["object"]] = row["owner"]
        out["model"] = reply.by_step(rows)
        if labels:
            out["steps"] = labels
        later = len(found) - start - len(rows)
        if len(rows) < len(found):
            out["count"] = len(found)
        if later > 0:
            out["more"] = reply.more(
                later, "start: %d, or step for one step's" % (start + len(rows))
            )
    return json_result(out)


@action("delete_parameter")
def delete_parameter(ctx, args):
    from ... import parameters, parameters_core

    doc = ctx.need_doc()
    if args["name"] not in parameters.user_names(doc) + parameters.own_names(doc):
        raise UserError("There is no user parameter %r." % args["name"])

    def work():
        try:
            parameters.remove_user(doc, args["name"])
        except parameters_core.ParameterError as exc:
            raise UserError(str(exc))

    ctx.change(work)
    return bridge_core.result("Deleted the parameter %s." % args["name"])


def _older_move(obj):
    try:
        from ... import move

        return move.is_move(obj) and not move.values_on_properties(obj)
    except Exception:
        return False


@action("set_model_parameter")
def set_model_parameter(ctx, args):
    from ... import joints, parameters, parameters_core

    doc = ctx.need_doc()
    obj = ctx.resolve(args["step"], "step")
    rows = [r for r in parameters.model_parameters(doc) if r["object"] == obj.Name]
    if joints.is_joint(obj):  # (what is off is not in the list of parameters)
        rows = [r for r in rows if not _joint_value_off(doc, r)]
        if args["label"].lower() not in [r["label"].lower() for r in rows]:
            raise UserError(
                "%s is a joint and has no %r that is on: edit_joint sets its limits, drive_joint "
                "moves it." % (obj.Label, args["label"])
            )
    if not rows and _older_move(obj):
        from ... import move

        # a Move made before its values were model parameters: they become ones now
        ctx.change(lambda: move.keep_values_on_properties(obj))
        rows = [r for r in parameters.model_parameters(doc) if r["object"] == obj.Name]
    found = [r for r in rows if r["label"] == args["label"]]
    if not found:
        found = [r for r in rows if r["label"].lower() == args["label"].lower()]
    if not found:
        raise UserError(
            "%s has no model parameter %r (it has: %s)."
            % (obj.Name, args["label"], ", ".join(r["label"] for r in rows) or "none")
        )
    row = found[0]
    text = args.get("expression")
    unit = parameters.design_unit(doc)  # (a text's number without a unit: as in every tool)
    if text is None:
        value = args["value"]
        text = "%r %s" % (float(value), row["unit"]) if row["unit"] else repr(value)
    before = _broken(doc)

    def work():
        try:
            parameters.set_model(doc, row, text, unit)
        except parameters_core.ParameterError as exc:
            raise UserError(str(exc))
        compute.recompute(doc)
        held = parameters.keep_sketches(doc, shots, signs)
        if held:
            raise UserError(held)

    shots, signs = parameters._sketch_shots(doc), parameters.signs_of(doc)
    try:
        ctx.change(work)
    except BaseException:
        parameters._put_back_sketches(doc, shots)
        doc.recompute()
        raise
    now = [
        r
        for r in parameters.model_parameters(doc)
        if r["object"] == obj.Name and r["label"] == row["label"]
    ]
    shown = change_notes.with_unit(now[0]["size"], row["unit"]) if now else text
    if row["label"] in where_words.minus_side(obj):
        shown = "%s (on the minus side: at -%s)" % (shown, shown)
    was = change_notes.with_unit(row["size"], row["unit"])
    said = " (was %s)" % was if now and was != shown else ""
    return ctx.done("Done: %s %s = %s%s." % (obj.Name, row["label"], shown, said), doc, before)
