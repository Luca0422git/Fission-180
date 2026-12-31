# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI actions that let an agent check its own work (catalog/verify_tools.py says what each
one answers): inspect_design, query_geometry, check_design, render and diff_design. They
read the design with Fission 180's own code (bodies, timeline_ops, parameters, analysis,
material) and never change it; render draws with the 3D view of the window when there is
one (capture_ui) and with fission180/ai/render_core.py otherwise.

Snapshots: inspect_design keeps a small record of the design (each body's volume, area,
size and counts, each step's state and values, the parameters) under an id ("S1"), and the
executor keeps one taken just before the latest change ("last_change"); diff_design compares
the design with either, or with the solid as it was after a step."""

import base64
import copy
import os
import time

from ... import warn
from .. import bridge_core, geometry_facts, out_of_date, overlap_facts, progress, reply
from .. import person_units, where_words
from ..executor import UserError, json_result
from . import action
from .inspect_actions import measure_ahead

MAX_SNAPSHOTS = 20  # per design, oldest dropped first
_SNAPSHOTS = {}  # document name -> {"S1": record, ...} (records of that very document only)
_LAST = {}  # document name -> the record taken before the latest change
_COUNTER = {"n": 0}


def _r(value, digits=6):
    try:
        out = round(float(value), digits)
        return 0.0 if out == 0 else out
    except Exception:
        return value


def _bbox(box):
    return {
        "min": [_r(box.XMin), _r(box.YMin), _r(box.ZMin)],
        "max": [_r(box.XMax), _r(box.YMax), _r(box.ZMax)],
        "size": [_r(box.XLength), _r(box.YLength), _r(box.ZLength)],
    }


def _shape_counts(shape):
    return geometry_facts.counts(shape)


def _centre(shape, place=None):
    centre = geometry_facts.centre_of_mass(shape)
    if centre is None:
        return None
    if place is not None:
        centre = place.multVec(centre)
    return [_r(v) for v in centre]


def _chosen(ctx, args, doc):
    from ... import bodies

    if args.get("bodies"):
        return [ctx.body_of(ident) for ident in args["bodies"]]
    return bodies.present_bodies(doc)  # (a Combine's used-up tool bodies are not in the design)


def _global(body):
    """The body's solid in design coordinates (read only: not copied when not moved), or
    None."""
    from ... import bodies

    try:
        return bodies.global_shape(body, copy=False) if not body.Shape.isNull() else None
    except Exception:
        return None


def _placed(body):
    """(the body's own solid, the placement of the component it sits in or None): what
    _global would give, without the moved copy (wave 8, ai-speed: the numbers of the body's own
    solid are kept between calls, geometry_facts.shape_facts; a moved copy is new each time).
    (None, None) when it has no shape."""
    try:
        shape = body.Shape
        if shape.isNull():
            return None, None
        parent = body.getParentGeoFeatureGroup()
        place = parent.getGlobalPlacement() if parent is not None else None
        return shape, (None if place is None or place.isIdentity() else place)
    except Exception:
        return None, None


def _numbers(shape, row, place=None):
    """Put the shape's counts, volume, area and size in row; False when it is empty. place:
    where the shape is (the component's placement: the size is measured there)."""
    if shape is None or shape.isNull():
        row.update(solid=False, empty=True)
        return False
    row.update(_shape_counts(shape))
    row["solid"] = row["solids"] > 0
    # a surface body has no volume (FreeCAD's Volume of a lone face is meaningless)
    row["volume_mm3"] = _r(geometry_facts.solid_volume(shape)) if row["solid"] else 0.0
    row["area_mm2"] = _r(geometry_facts.area(shape))
    row["bbox_mm"] = _bbox(geometry_facts.placed_box(shape, place))
    return True


def forget_caches():
    """Empty what the read-only tools keep for an unchanged design (the speed benchmark's
    "cold" calls: the first call after a change)."""
    geometry_facts.forget()
    try:
        from ... import rebuild

        del rebuild._PIECES[:]  # (compare_to_reference's split of an unchanged pair)
    except Exception:
        pass


def _valid(shape):
    """shape.isValid(), kept for the same solid (a part of 1,700 faces took 5 s to check, and
    inspect_design, check_design and physical_properties all ask while nothing changed)."""
    return geometry_facts.is_valid(shape)


def body_row(body, full=True, numbers=None):
    """What inspect_design tells about one body. numbers: a dict that gets {body name: what
    _numbers measured} (a snapshot keeps those instead of the solid: record())."""
    from ... import bodies

    row = {"id": body.Name, "label": body.Label}
    try:
        row["shown"] = bool(bodies.is_shown(body))
    except Exception:
        pass
    shape, place = _placed(body)
    progress.step("measuring %s" % body.Label)
    if shape is not None:
        measure_ahead(body, "measuring %s" % body.Label)
    known = set(row)
    has_shape = _numbers(shape, row, place)
    if numbers is not None:
        numbers[body.Name] = copy.deepcopy({k: v for k, v in row.items() if k not in known})
    if not has_shape or not full:
        return row
    progress.step("checking that %s is a valid solid (OpenCASCADE)" % body.Label)
    row["valid"] = _valid(shape)
    if row["solid"]:
        row["center_of_mass_mm"] = _centre(shape, place)
        closed = geometry_facts.is_closed(shape)
        if closed is not None:
            row["closed"] = closed
    try:
        tip = getattr(body, "Tip", None)
        row["tip"] = tip.Name if tip is not None else None
    except Exception:
        pass
    try:
        from ... import material

        label, rho = material.effective(body)
        row["material"] = label
        if rho and row["solid"]:
            row["mass_g"] = _r(geometry_facts.volume(shape) * rho * 1000.0)
    except Exception:
        pass
    try:
        from ... import components

        comp = components.component_of(body)
        if comp is not None:
            row["component"] = comp.Name
    except Exception:
        pass
    return row


def _steps(doc, detail="summary"):
    from ... import timeline_ops
    from .timeline_actions import _read, _values_of, step_kind

    try:
        tl = timeline_ops.timeline(doc)
    except Exception:
        return [], None
    values = _values_of(doc)
    rows = []
    for k, item in enumerate(tl.items):
        progress.step("reading the steps", k, len(tl.items))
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
        if item.suppressed:
            row["suppressed"] = True
        row["status"] = item.status
        if item.message:
            row["message"] = item.message
        if item.component:
            row["component"] = item.component_name or item.component
        if item.name in values:
            row["values"] = values[item.name]
        where = where_words.spot(obj) if obj is not None else ""
        if where:
            row["where"] = where
        if detail == "full" and obj is not None:
            try:
                kind = step_kind(obj)
                read = _read(obj, kind) if kind and kind != "sketch" else None
                if read is not None:
                    row["definition"] = read
            except Exception as exc:
                row["definition_error"] = str(exc)
        rows.append(row)
    after = tl.items[tl.marker - 1].name if 0 < tl.marker <= len(tl.items) else None
    marker = {"after_step": after, "slot": tl.marker, "at_end": tl.at_end}
    return rows, marker


def _parameters(doc):
    from ... import parameters

    rows = []
    try:
        for row in parameters.user_parameters(doc):
            rows.append(
                {
                    "name": row["name"],
                    "value": _r(row["value"]),
                    "unit": row["unit"],
                    "expression": row["expression"],
                    "comment": row.get("comment") or "",
                }
            )
            if row.get("shown"):  # (in inches: what the person reads)
                rows[-1]["shown"] = person_units.shown(row["shown"])
    except Exception:
        pass
    return rows


def _freedom(sketch):
    """{fully_constrained, degrees_of_freedom}: Fusion's padlock and how many ways the curves
    can still move, as the browser, timeline and Sketch Palette show them (sketch_explain:
    read from the solver's last result, no solve; only a sketch not solved since its file
    was opened, whose count FreeCAD leaves at 0, is solved first)."""
    from ... import sketch_explain

    out = {}
    try:
        dof, locked, conflicting = sketch_explain.freedom(sketch)
        if dof == 0 and not locked and not conflicting and len(sketch.Geometry):
            sketch.solve()  # (0 before the first solve after opening a file)
            dof, locked, conflicting = sketch_explain.freedom(sketch)
        out["fully_constrained"] = bool(locked)
        if dof is not None:
            out["degrees_of_freedom"] = int(dof)
    except Exception:
        try:
            out["fully_constrained"] = bool(sketch.FullyConstrained)
        except Exception:
            pass
    return out


def closed_areas(sketch):
    """How many closed areas a sketch has, without changing it. FreeCAD's areas
    (InternalShape) when the sketch makes them; otherwise Fission 180's own reading of its
    curves (sketch_regions: what Extrude adds to FreeCAD's areas when it turns them on).
    Turning them on (extrude.regions) to count them changed the sketch: everything after it
    was computed again at the next recompute, 35 s for the benchmark's plate (wave 8). So did
    looking for the areas of a sketch that has none (a hole's centres) in a design just opened:
    reading it with get_design built the whole part again at the next call (2026-12-22)."""
    from ... import extrude

    return len(extrude.areas_unchanged(sketch))


def _sketches(doc):
    rows = []
    for obj in doc.Objects:
        if obj.TypeId != "Sketcher::SketchObject":
            continue
        progress.step("reading sketch %s" % obj.Label)
        row = {"id": obj.Name, "label": obj.Label, "curves": len(obj.Geometry)}
        try:
            row["closed_areas"] = closed_areas(obj)
        except Exception:
            row["closed_areas"] = None
        row.update(_freedom(obj))
        for key in ("Conflicting", "Redundant", "Malformed"):
            found = list(getattr(obj, key + "Constraints", []) or [])
            if found:
                row[key.lower() + "_constraints"] = [n - 1 for n in found]
        rows.append(row)
    return rows


def _components_and_joints(doc, info):
    """What an assembly is made of (get_design and inspect_design): each component with where it
    stands, each joint with what it joins and its limits."""
    from .. import assembly_facts as facts

    try:
        from ... import bodies, components

        comps = components.list_components(doc)
        if comps:
            gone = bodies.unlisted(doc)
            info["components"] = [facts.component_row(doc, c, gone) for c in comps]
    except Exception:
        pass
    try:
        from ... import joints

        found = joints.joints(doc)
        if found:
            info["joints"] = [facts.joint_row(j) for j in found]
        links = joints.motion_links(doc)
        if links:
            info["motion_links"] = [facts.link_row(link) for link in links]
        groups = joints.rigid_groups(doc)
        if groups:
            info["rigid_groups"] = [
                {
                    "id": g.Name,
                    "label": g.Label,
                    "components": [m.Name for m in g.Members if m is not None],
                }
                for g in groups
            ]
    except Exception:
        pass


def _assembly(doc, info):
    _components_and_joints(doc, info)
    datums = [
        o
        for o in doc.Objects
        if o.TypeId in ("PartDesign::Plane", "PartDesign::Line", "PartDesign::Point")
    ]
    if datums:
        info["construction"] = [
            {"id": o.Name, "label": o.Label, "type": o.TypeId.split("::")[1]} for o in datums
        ]
    pages = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"]
    if pages:
        info["drawings"] = [{"id": p.Name, "label": p.Label} for p in pages]


# -- the short form of the lists (reply.py says why) -------------------------------------------
def short_bodies(info, rows, drop=(), named=False):
    """info["bodies"]: the first bodies without what is usual (shown, closed, one skin for each
    solid), the others by name. named: the call named these bodies, so all of them."""
    shown, left = reply.page(rows, len(rows) if named else reply.BODIES)
    out = []
    for row in shown:
        row = reply.usual(row, shown=True, closed=True, shells=row.get("solids"))
        row = reply.usual(row, solids=1, solid=True, valid=True)
        if row.get("faces"):
            for key in ("vertices", "area_mm2", "center_of_mass_mm"):
                row.pop(key, None)  # (physical_properties has them)
        out.append({k: v for k, v in row.items() if k not in drop})
    same = {row.get("material") for row in out}
    if len(out) > 2 and len(same) == 1 and None not in same:
        info["material"] = "%s: every body" % same.pop()
        for row in out:
            row.pop("material")
    info["bodies"] = out
    if left:
        info["more_bodies"] = reply.more(
            left, "inspect_design with bodies tells about them. " + reply.names(rows[len(shown) :])
        )


def _named_by_id(row):
    """A step's row without what its id says already: Extrude1 is an extrude, called Extrude 1
    until somebody names it."""
    kind = str(row["id"]).rstrip("0123456789")
    number = str(row["id"])[len(kind) :]
    if str(row.get("kind", "")).replace("_", "") == kind.lower():
        row = {k: v for k, v in row.items() if k != "kind"}
    if row.get("name") in (row["id"], "%s %s" % (kind, number)):
        row = {k: v for k, v in row.items() if k != "name"}
    return row


def short_steps(info, steps, doc):
    """info["timeline"]: the first steps, their first values, their state when it is not the
    usual one."""
    from ... import joints
    from .. import assembly_facts

    shown, left = reply.page(steps, reply.STEPS)
    out = []
    for row in shown:
        row = reply.usual(row, state="done", status="ok", body=None)
        row = {k: v for k, v in row.items() if k not in ("index", "type") and v is not None}
        if row.get("body"):
            row.pop("component", None)  # (its body's: "bodies" says it)
        row = _named_by_id(row)
        if row.get("kind") == "joint" or joints.is_joint(doc.getObject(row["id"])):
            row["values"] = assembly_facts.step_line(doc.getObject(row["id"]))
        elif row.get("values"):
            row["values"], cut = reply.few(row["values"])
            row["values"] = reply.values_line(row["values"])
            if cut:
                row["more_values"] = cut
            if not row["values"]:
                row.pop("values")
        out.append(row)
    info["timeline"] = out
    if left:
        info["more_steps"] = reply.more(left, "get_timeline with start: %d" % len(shown))


def short_sketches(info):
    """info["sketches"]: the first sketches; the freedom of those that can still move."""
    rows = info["sketches"]
    fine = [r for r in rows if r.get("fully_constrained") and r.get("closed_areas")]
    if len(fine) > 2:
        info["sketches_locked"] = "%d more are fully locked, with closed areas" % len(fine)
        rows = [r for r in rows if r not in fine]
    shown, left = reply.page(rows, reply.STEPS)
    info["sketches"] = [reply.usual(row, degrees_of_freedom=0) for row in shown]
    if left:
        info["more_sketches"] = reply.more(
            left, "get_sketch reads one. " + reply.names(rows[len(shown) :])
        )


# -- snapshots --------------------------------------------------------------------------------
def record(doc, numbers=None):
    """A small record of the design for diff_design (cheap: the bodies' solids are kept and
    measured only when compared, see measured()). numbers: {body name: _numbers of its solid}
    measured just now (inspect_design's body_row, on the same solids): those bodies keep the
    numbers, not their solid (a kept solid kept that version of the part, and the triangles
    the 3D view hung on it, for the rest of the session: sweep S01-02)."""
    from ... import bodies, timeline_ops
    from .timeline_actions import _values_of

    out = {
        "doc": doc.Name,
        "uid": identity(doc),
        "time": time.time(),
        "bodies": {},
        "steps": {},
        "order": [],
    }
    # a body a Combine uses up leaves the record: the diff says it was removed, as in Fusion
    for body in bodies.present_bodies(doc):
        # the numbers are worked out when a diff needs them (measured): the executor takes
        # a record before every change, and measuring a part of 800 faces took 0.4 s
        row = {"id": body.Name, "label": body.Label}
        if numbers is not None and body.Name in numbers:
            row.update(copy.deepcopy(numbers[body.Name]))  # (what measured() would give)
        else:
            row["_shape"] = _placed(body)
        out["bodies"][body.Name] = row
    try:
        values = _values_of(doc)
        for item in timeline_ops.timeline(doc).items:
            out["order"].append(item.name)
            out["steps"][item.name] = {
                "index": item.index,
                "name": item.display,
                "kind": item.kind,
                "state": item.state,
                "status": item.status,
                "message": item.message,
                "suppressed": bool(item.suppressed),
                "values": values.get(item.name, {}),
            }
    except Exception:
        pass
    out["parameters"] = {p["name"]: p for p in _parameters(doc)}
    return out


def identity(doc):
    """What tells this document from a later one with the same internal name (FreeCAD gives
    "Unnamed" again once the first is closed, also when it was closed in the window, where
    forget() is not called): its Uid, new for every new document."""
    try:
        return str(doc.Uid)
    except Exception:
        return "%s@%x" % (doc.Name, id(doc))


def _snapshots(doc):
    """The snapshots of this document ({id: record}); those of a closed document that had
    the same name are dropped."""
    uid = identity(doc)
    store = _SNAPSHOTS.get(doc.Name)
    if store and any(rec.get("uid") != uid for rec in store.values()):
        store = None
    if store is None:
        store = _SNAPSHOTS[doc.Name] = {}
    if _LAST.get(doc.Name) is not None and _LAST[doc.Name].get("uid") != uid:
        _LAST.pop(doc.Name, None)
    return store


def measured(rec):
    """The record with its bodies' numbers worked out (once: kept in the record)."""
    for row in rec["bodies"].values():
        if "_shape" in row:
            shape, place = row.pop("_shape")
            _numbers(shape, row, place)
    return rec


def keep_snapshot(doc, numbers=None):
    _COUNTER["n"] += 1
    ident = "S%d" % _COUNTER["n"]
    store = _snapshots(doc)
    store[ident] = record(doc, numbers)
    while len(store) > MAX_SNAPSHOTS:
        store.pop(next(iter(store)))
    _watch_closing()
    return ident


def before_change(doc):
    """The executor calls this before a call that changes the design: a record, or None."""
    from ... import timeline_ops

    try:
        with timeline_ops.one_read():
            return record(doc) if doc is not None else None
    except Exception:
        return None


def after_change(doc_name, rec):
    """The change went through: rec becomes what last_change compares with."""
    if rec is not None and doc_name:
        _LAST[doc_name] = rec
        _watch_closing()


def forget(doc_name):
    _SNAPSHOTS.pop(doc_name, None)
    _LAST.pop(doc_name, None)


class _ClosedWatch:
    """A design closed in any way (in the window too, not only with close_design) drops its
    snapshots and the executor's step builder at once: they kept old versions of every
    body's solid for the rest of the session (sweep S01-02). Never raises."""

    def slotDeletedDocument(self, doc):
        try:
            from .. import executor

            executor.forget(doc.Name, closed=True)
        except Exception:
            pass


_WATCH = {"observer": None}


def _watch_closing():
    """Install _ClosedWatch once (FreeCAD's document observer). Never raises."""
    if _WATCH["observer"] is not None:
        return
    try:
        import FreeCAD as App

        observer = _ClosedWatch()
        App.addDocumentObserver(observer)
        _WATCH["observer"] = observer
    except Exception:
        pass


# -- inspect_design ---------------------------------------------------------------------------
def flat_lines(doc):
    """One line for each flat pattern: "FlatPattern of Bracket: 176.5 x 146.5 mm, 2 bends, up to
    date", or what is wrong with it."""
    from ... import flatpattern
    from ...sheetmetal_unfold import bends_text

    out = []
    for fp in flatpattern.all_of(doc):
        try:
            text = "%s of %s: %.9g x %.9g mm, %s" % (
                fp.Name,
                fp.Body.Label if fp.Body is not None else "a part that is gone",
                _r(fp.FlatLength.Value, 4),
                _r(fp.FlatWidth.Value, 4),
                bends_text(fp.BendCount),
            )
            wrong = flatpattern.trouble(fp)
            if not wrong and "Touched" in fp.State:
                wrong = "not computed again yet (recompute)"
            out.append(text + (", " + wrong if wrong else ", up to date"))
        except Exception as exc:
            out.append("%s: %s" % (fp.Name, exc))
    return out


def _mesh_rows(doc):
    """The mesh bodies (a lattice, an opened STL): the solid tools leave them out, and an AI took a
    design of nothing else for an empty one."""
    from ... import bodies, mesh
    from .approach_actions import _mesh_row

    rows = []
    try:
        for body in mesh.mesh_bodies(doc):
            row = _mesh_row(body)
            row.pop("kind")
            if row["triangles"] < 3e6:
                row["volume_mm3"] = _r(mesh.volume(body.Mesh))
            rows.append(reply.usual(row, closed=True))
            if not bodies.is_shown(body):
                rows[-1]["shown"] = False
    except Exception as exc:
        warn("AI: inspect_design meshes: %s" % exc)
    return rows


@action("inspect_design")
def inspect_design(ctx, args):
    doc = ctx.doc
    if doc is None:
        return json_result(
            {
                "design": None,
                "note": "No design is open: new_design, open_design or "
                "create_sketch starts one.",
            },
            "No design is open.",
            compact=True,
        )
    detail = args.get("detail", "summary")
    active = ctx.host.find_body(doc)
    info = {
        "design": doc.Label,
        "id": doc.Name,
        "file": doc.FileName or None,
        "units": "mm, mm2, mm3, g, degrees",
        **reply.person_unit(doc),
        "active_body": active.Name if active is not None else None,
    }
    numbers = {}  # (each body's numbers for the snapshot: it keeps no solid of them)
    rows = [body_row(b, numbers=numbers) for b in _chosen(ctx, args, doc)]
    steps, marker = _steps(doc, detail)
    if detail == "full":
        info["bodies"], info["timeline"] = rows, steps
    else:
        short_bodies(info, rows, named=bool(args.get("bodies")))
        short_steps(info, steps, doc)
    meshes = _mesh_rows(doc)
    if meshes:
        info["mesh_bodies"] = meshes
    if marker is not None:
        info["history_marker"] = marker
    info["parameters"] = _parameters(doc)
    info["sketches"] = _sketches(doc)
    if detail != "full":
        short_sketches(info)
        info["parameters"] = reply.parameters_table(
            [reply.usual(p, unit="mm", expression="", comment="") for p in info["parameters"]]
        )
    old = out_of_date.bodies(doc) if any(x.get("status") == "error" for x in steps) else []
    if old:
        info["out_of_date"] = [{k: r[k] for k in ("body", "since")} for r in old]
    _assembly(doc, info)
    from .approach_actions import shown_workspace  # (wave 8, ai-behaviour: what the window shows)

    info["workspace"] = shown_workspace(ctx.host, doc)  # (None: no window)
    try:
        info["selection"] = ctx.host.selection(doc)
    except Exception:
        info["selection"] = []
    flats = flat_lines(doc)
    if flats:
        info["flat_patterns"] = flats
    failed = [s for s in steps if s.get("status") == "error"]
    invalid = [b for b in rows if b.get("solid") and not b.get("valid", True)]
    info["summary"] = {
        "bodies": len(rows),
        "solid_bodies": len([b for b in rows if b.get("solid")]),
        "steps": len(steps),
        "failed_steps": [s["id"] for s in failed],
        "invalid_bodies": [b["id"] for b in invalid],
        "total_volume_mm3": _r(sum(b.get("volume_mm3", 0.0) for b in rows if b.get("solid"))),
    }
    if args.get("snapshot", True):
        info["snapshot"] = keep_snapshot(doc, numbers)
    words = "%s: %d bod%s, %d step%s" % (
        doc.Label,
        len(rows),
        "y" if len(rows) == 1 else "ies",
        len(steps),
        "" if len(steps) == 1 else "s",
    )
    if meshes:
        words += ", %d mesh bod%s" % (len(meshes), "y" if len(meshes) == 1 else "ies")
    if failed:
        words += ", %d failed (%s)" % (len(failed), ", ".join(s["id"] for s in failed))
    if invalid:
        words += ", %d invalid bod%s" % (len(invalid), "y" if len(invalid) == 1 else "ies")
    if info.get("snapshot"):
        words += ". Snapshot %s" % info["snapshot"]
    return json_result(info, words + ".", compact=True)


# -- query_geometry ---------------------------------------------------------------------------
def _rebuild_reference(obj):
    """The frozen original's solid when obj is a rebuild's reference, else None. (It is no
    step with a Shape: "RebuildReference has no shape to look at", while describe_reference
    tells the AI to look at it with render and query_geometry.)"""
    from ... import rebuild

    try:
        return rebuild.reference_shape(obj) if rebuild.is_reference(obj) else None
    except rebuild.RebuildError as exc:
        raise UserError(str(exc))


def target_shape(ctx, ident=None):
    """(object, shape, words) of what query_geometry / render's highlight look at: a body
    (its tip's solid, the shape the selectors of every tool look at) or a step (the solid
    as it was right after it)."""
    from ... import bodies

    doc = ctx.need_doc()
    if ident:
        obj = ctx.resolve(ident, "body or step")
        shape = _rebuild_reference(obj)
        if shape is not None:
            return obj, obj, shape, "the rebuild's reference %s" % obj.Name
    else:
        obj = ctx.host.find_body(doc)
        if obj is None:
            raise UserError("There is no body to look at: make one first.")
    if bodies.is_body(obj):
        tip = getattr(obj, "Tip", None)
        source = tip if tip is not None and not tip.Shape.isNull() else obj
        words = "body %s" % obj.Name
    else:
        source = obj
        words = "step %s" % obj.Name
    try:
        shape = source.Shape
    except Exception:
        shape = None
    if shape is None or shape.isNull():
        raise UserError("%s has no shape to look at." % obj.Name)
    return obj, source, shape, words


@action("query_geometry")
def query_geometry(ctx, args):
    import FreeCAD as App

    from .. import geometry_facts as gf
    from ..ops import selectors

    obj, source, shape, words = target_shape(ctx, args.get("of"))
    element = args.get("element", "faces")
    spec = args.get("select") or {"all": True}
    try:
        if element == "vertices":
            names = gf.select_vertices(shape, spec)
        else:
            names = selectors.select(shape, spec, element)
            if element == "edges" and not args.get("select") and not gf.counts(shape)["edges"]:
                names = []  # (a ball, a ring: only seams, which nobody sees)
    except (selectors.SelectionError, KeyError, ValueError) as exc:
        raise UserError("The selector does not fit %s: %s." % (words, exc))
    limit = int(args.get("limit", 40))
    shown = names[:limit]
    from ... import bodies

    try:
        body = obj if bodies.is_body(obj) else bodies.body_of(obj)
    except Exception:
        body = None
    refs = {}
    if args.get("refs", True) and element != "vertices":
        refs = gf.stable_refs(shape, element, wanted=set(shown))
        if body is not None:  # (a tool working on another body refuses the ref: selectors)
            gf.tie_to_body(refs, body.Name)
    rows = []
    for name in shown:
        sub = shape.getElement(name)
        row = {"name": name}
        row.update(reply.usual(gf.facts(sub, element), closed=False))
        if element == "vertices":
            row["pick"] = gf.pick_of(name, element, None, sub)
        elif args.get("refs", True):
            row["ref"] = refs.get(name)
        rows.append(row)
    out = {
        "of": obj.Name,
        "shape_of": source.Name,
        "element": element,
        "count": len(names),
        "elements": reply.table(rows, "type", digits={"bbox_mm": 3}),
        "note": (
            "use ref in other tools: a selector that finds the element again (as a pick: "
            '{"%s": ref}); names like Face3 change with the model. mm, in %s\'s own coordinates.'
            % ("face" if element == "faces" else "edge", obj.Name)
            if refs
            else "mm, in %s's own coordinates." % obj.Name
        ),
    }
    try:
        active = ctx.host.find_body(ctx.doc)
        if refs and body is not None and active is not None and active is not body:
            out["active_body"] = active.Name
            out["note"] += (
                " %s is not the active body (%s is): activate %s before passing these refs to "
                "a tool that changes the active body (fillet, chamfer...), which refuses them "
                "otherwise." % (body.Name, active.Name, body.Name)
            )
    except Exception:
        pass
    try:
        place = body.getGlobalPlacement() if body is not None else None
        # (a hinge driven back to 0 stood within a rounding error: "The body is moved")
        if place is not None and not place.isSame(App.Placement(), 1e-6):
            out["body_placement"] = {
                "base_mm": [_r(v) for v in place.Base],
                "axis": [_r(v) for v in place.Rotation.Axis],
                "angle_deg": _r(place.Rotation.Angle * 57.29577951308232),
            }
            out["note"] += " The body is moved: add body_placement for design coordinates."
    except Exception:
        pass
    if len(names) > len(rows):
        out["more"] = "%d more not shown: narrow select or raise limit" % (len(names) - len(rows))
    text = "%d %s of %s%s." % (
        len(names),
        element if len(names) != 1 else element[:-1] if element != "vertices" else "vertex",
        words,
        (" (showing %d)" % len(rows)) if len(names) > len(rows) else "",
    )
    if element == "edges":
        text += _odd_edges(out, shape, rows)
    elif "along" in spec and "normal" not in spec and any(r.get("type") == "plane" for r in rows):
        # (the ten faces that contain X came for those that look along it: blind round 3)
        text += " They run along %s; those that face it: normal." % (spec["along"],)
    out.update(reply.person_unit(ctx.doc))
    return json_result(out, text, compact=True)


SKIPPED_SHOWN = 20


def _odd_edges(out, shape, rows):
    """Say which edges query_geometry left out (degenerated: a point with no length, never
    picked by a selector) and which listed ones got their type from points along them
    (FreeCAD has no name for their curve), in "skipped" / "note" and in words for the
    answer's first line. Luca's Body1 (2026-12-15): one such edge made every edge query
    fail with "undefined curve type"."""
    from ..ops import selectors

    words = ""
    try:
        skipped = selectors.left_out(shape)
    except Exception:
        skipped = []
    if skipped:
        out["skipped"] = [{"name": n, "why": why} for n, why in skipped[:SKIPPED_SHOWN]]
        if len(skipped) > SKIPPED_SHOWN:
            out["skipped_more"] = len(skipped) - SKIPPED_SHOWN
        names = ", ".join(n for n, _why in skipped[:5]) + (", ..." if len(skipped) > 5 else "")
        out["note"] += (
            " skipped: edges left out of every pick (degenerated edges: points with no length "
            "where a revolved curve meets its axis, a sphere's pole, a cone's tip); nothing "
            "can be rounded or measured there."
        )
        words += " Left out: %d degenerated edge%s (%s), a point with no length." % (
            len(skipped),
            "" if len(skipped) == 1 else "s",
            names,
        )
    guessed = [r["name"] for r in rows if r.get("note")]
    if guessed:
        out["note"] += (
            " An edge with a note has a curve FreeCAD cannot name; its type comes from points "
            "along it."
        )
        words += " %d edge%s typed from points along %s (FreeCAD cannot name the curve: %s)." % (
            len(guessed),
            "" if len(guessed) == 1 else "s",
            "it" if len(guessed) == 1 else "them",
            ", ".join(guessed[:5]) + (", ..." if len(guessed) > 5 else ""),
        )
    return words


# -- check_design -----------------------------------------------------------------------------
def _inside_shells(shape):
    """The inner skins of a shape's solids: each bounds a closed space inside the material (a
    hole or a cut that does not come out, a shell without an opening)."""
    found = []
    if geometry_facts.counts(shape)["shells"] <= geometry_facts.counts(shape)["solids"]:
        return found  # (one skin each: nearly every part)
    for solid in shape.Solids:
        shells = solid.Shells
        if len(shells) > 1:
            outer = solid.OuterShell
            found += [s for s in shells if not s.isSame(outer)]
    return found


def _closed_spaces(body, name):
    """The warning that a body has closed spaces inside, with their size and place and the
    steps that made them, or "". Nothing else tells: the solid is valid and the space is
    seen from no side."""
    import Part

    shape, place = _placed(body)
    if shape is None or shape.isNull():
        return ""
    inside = _inside_shells(shape)
    if not inside:
        return ""

    def key(shell):
        at = shell.BoundBox.Center
        return tuple(round(v, 4) for v in (shell.Area, at.x, at.y, at.z))

    makers, wanted = [], {key(shell) for shell in inside}
    try:
        from ... import timeline_ops

        for item in timeline_ops.timeline(body.Document, deps=False).items:
            if item.body != body.Name or not item.solid or item.state != "done" or item.suppressed:
                continue
            there = {key(s) for s in _inside_shells(body.Document.getObject(item.name).Shape)}
            if there & wanted:
                makers.append("%s (%s)" % (item.display, item.name))
                wanted -= there
            if not wanted:
                break
    except Exception:
        makers = []
    spots = []
    for shell in inside[:5]:
        at = shell.BoundBox.Center
        at = place.multVec(at) if place is not None else at
        volume = abs(Part.Solid(shell).Volume)
        spots.append("%.4g mm3 at (%.4g, %.4g, %.4g) mm" % (volume, at.x, at.y, at.z))
    return (
        "%s has %s inside that nothing opens to the outside: %s%s%s. Unless it is meant to be "
        "hollow, a hole or cut stops inside the material: make it longer, or move it."
        % (
            name,
            "a closed space" if len(inside) == 1 else "%d closed spaces" % len(inside),
            "; ".join(spots),
            "; ..." if len(inside) > 5 else "",
            ", made by " + " and ".join(makers[:3]) if makers else "",
        )
    )


def _being_rebuilt(doc):
    """{name: why} for the originals that lie under their rebuild on purpose: being rebuilt,
    or kept hidden by Finish (beta 3 QA)."""
    try:
        from ... import rebuild

        return rebuild.under_rebuilds(doc)
    except Exception:
        return {}


def _first_bad_step(body):
    """The first step of an invalid body whose own result is invalid ("" when none is): the
    one to edit. (Read only for a body that is wrong: each step's solid is checked.)"""
    for obj in body.Group:
        try:
            if obj.isDerivedFrom("PartDesign::Feature") and not obj.Shape.isNull():
                if not obj.Shape.isValid():
                    return obj.Label
        except Exception:
            continue
    return ""


def _threads_biting(doc, solid, pairs):
    """[(screw's label, other's label)] of the overlaps that are only a screw's thread in the
    wall of its hole: a ring as wide as the screw outside and wider than its core inside. One
    without a hole overlaps with its whole body and stays a problem."""
    from ... import components, hardware, hardware_core

    wide = {}  # label -> the nominal diameters of the hardware bodies of that name
    for step in hardware.steps(doc):
        try:
            screws, options = [hardware.body_of(step)], hardware.load_meta(step).get("options", {})
            for part in hardware.occurrences(step)[1:]:  # (its further places: linked copies)
                screws += components.bodies_in(doc, part)
            across = hardware_core.thread_diameter(options.get("standard"), options.get("size"))
        except Exception:
            continue
        for body in screws:
            if body in solid and across:
                wide.setdefault(body.Label, set()).add(round(float(across), 6))
    found = []
    for first, second, _volume, common in pairs:
        for screw, other in ((first, second), (second, first)):
            if len(wide.get(screw, ())) != 1 or other in wide:
                continue
            radius = next(iter(wide[screw])) / 2.0
            radii = [f.Surface.Radius for f in common.Faces if _is_cylinder(f)]
            solids = common.Solids or [common]
            ring = all(any(_inner(f, radius) for f in s.Faces) for s in solids)
            if radii and ring and max(radii) <= radius * 1.02:
                found.append((screw, other))
    return found


def _is_cylinder(face):
    return face.Surface.TypeId == "Part::GeomCylinder"


def _inner(face, radius):
    """A hole's wall between a thread's core and its outside."""
    return _is_cylinder(face) and 0.7 * radius <= face.Surface.Radius < 0.999 * radius


def _lost_sizes(doc, names, problems):
    """The sizes on drawings whose edge is gone after a change, said sheet by sheet; the names left."""
    from ... import drawing

    sheets, left = {}, []
    for name in names:
        obj = doc.getObject(name)
        page = None
        if obj is not None and obj.TypeId == drawing.DIMENSION:
            try:
                page = drawing.page_of(obj)
            except Exception:
                page = None
        if page is None:
            left.append(name)
        else:
            sheets.setdefault(page.Label, []).append(name)
    for label, lost in sheets.items():
        one = len(lost) == 1
        problems.append(
            "On the drawing %s %d size%s lost the edge %s: %s (modify_drawing deletes one, "
            "add_drawing_dimension measures again)."
            % (label, len(lost), " has" if one else "s have", "it measured" if one else "they measured",
               ", ".join(lost)))
    return left


@action("check_design")
def check_design(ctx, args):
    from ... import analysis, bodies, flatpattern

    doc = ctx.need_doc()
    problems, warnings = [], []
    rows = []
    chosen = _chosen(ctx, args, doc)
    for n, body in enumerate(chosen):
        progress.step("looking at the bodies", n, len(chosen))
        row = body_row(body)
        rows.append(row)
        name = "%s (%s)" % (body.Label, body.Name)
        if row.get("empty"):
            made = [o for o in body.Group if o.TypeId.startswith("PartDesign::")]
            if made or not any(o.TypeId.startswith("Sketcher::") for o in body.Group):
                warnings.append("%s is empty: it has no shape." % name)
            # (a flat outline to cut out is a sketch and no more: nothing is wrong with it)
            continue
        if not row.get("solid"):
            warnings.append(
                "%s has no solid, only %d face(s) (a surface body)." % (name, row["faces"])
            )
            continue
        if not row.get("valid", True):
            detail = ""
            try:
                from ...bop_check import bop_check

                bop_check(bodies.global_shape(body))
            except Exception as exc:
                detail = ": " + (str(exc).strip().splitlines() or [""])[0][:200]
            first = _first_bad_step(body)
            if first:
                detail = " since step %s" % first + detail
            problems.append("%s is not a valid solid%s." % (name, detail))
        if row.get("closed") is False:
            problems.append("%s is not closed (it has holes in its skin)." % name)
        if row.get("solids", 0) > 1:
            warnings.append(
                "%s is made of %d separate pieces (Fusion would make them separate bodies; a "
                "3D printer prints them apart)." % (name, row["solids"])
            )
        if row.get("volume_mm3", 0) <= 1e-9:
            problems.append("%s has no volume." % name)
        try:
            hollow = _closed_spaces(body, name)
        except Exception as exc:
            hollow = "%s could not be looked at for closed spaces inside: %s." % (name, exc)
        if hollow:
            warnings.append(hollow)
    steps, marker = _steps(doc)
    failed = [s for s in steps if s.get("status") == "error"]
    for s in failed:
        problems.append(
            "Step %s (%s) failed: %s" % (s["name"], s["id"], s.get("message") or "no reason given")
        )
    for s in steps:
        if s.get("status") == "warning":
            warnings.append("Step %s (%s) warns: %s" % (s["name"], s["id"], s.get("message") or ""))
    for fp in flatpattern.all_of(doc):
        wrong = flatpattern.trouble(fp)
        if wrong:
            problems.append(wrong)
    suppressed = [s["id"] for s in steps if s.get("suppressed")]
    if suppressed:
        warnings.append("Suppressed steps (left out of the result): %s." % ", ".join(suppressed))
    if marker is not None and not marker["at_end"]:
        later = [s["id"] for s in steps if s.get("state") == "rolled_back"]
        warnings.append(
            "The history marker is rolled back: %d step(s) after it are not in the result (%s)."
            % (len(later), ", ".join(later))
        )
    sketches = _sketches(doc)
    for sk in sketches:
        for key in ("conflicting", "redundant", "malformed"):
            if sk.get(key + "_constraints"):
                problems.append(
                    "Sketch %s has %s constraints (numbers %s)."
                    % (sk["id"], key, ", ".join(str(n) for n in sk[key + "_constraints"]))
                )
    overlap, notes, mating, nearest = [], [], {}, ""
    if args.get("interference", True):
        solid = [b for b in chosen if bodies.has_solid(b)]
        # (beta 3 QA) the original of a rebuild going on lies under its rebuild on purpose
        # (hidden, the rebuild's reference): it is no overlap of the design
        rebuilt = _being_rebuilt(doc)
        if rebuilt and any(b.Name in rebuilt for b in solid):
            warnings.append(
                "Left out of the interference check: %s."
                % "; ".join(
                    "%s (%s)" % (b.Label, rebuilt[b.Name]) for b in solid if b.Name in rebuilt
                )
            )
            solid = [b for b in solid if b.Name not in rebuilt]
        if len(solid) >= 2:
            progress.step("looking for bodies that overlap (%d bodies)" % len(solid))
            biting = []
            try:
                from ... import overlap_look
                from .. import assembly_facts

                shapes = [overlap_look.of_body(b) for b in solid]

                pairs, _touch, near = assembly_facts.clashes(solid, shapes)
                nearest = assembly_facts.gaps_text(near)
                try:
                    biting = _threads_biting(doc, solid, pairs)
                except Exception as exc:  # (then every overlap is told as a clash)
                    warnings.append("Screws in their holes could not be told apart: %s" % exc)
                overlap = overlap_facts.add(pairs, solid, shapes, biting)
                mating = _only_the_angle(solid, overlap) if overlap else {}
            except Exception as exc:
                warnings.append("Interference could not be checked: %s" % exc)
            if biting:  # (as it should be: the screw cuts its thread in the hole's wall)
                notes.append(
                    "Screws overlap the wall of the smaller hole they screw into by the depth of "
                    "their thread, as they should: %s."
                    % ", ".join("%s in %s" % pair for pair in biting)
                )
                for pair in overlap:
                    if overlap_facts.among(pair["body1"], pair["body2"], biting):
                        pair["thread"] = True
                    if pair.get("thread"):  # (as it should be: where it is helps nobody)
                        pair.pop("places", None), pair.pop("count", None)
            for pair in overlap:
                if pair.get("thread"):
                    pair.pop("places", None)  # (as it should be: nothing to look for there)
                    continue
                problems.append(
                    "Bodies %s and %s overlap by %.6g mm3%s.%s"
                    % (
                        pair["body1"],
                        pair["body2"],
                        pair["volume_mm3"],
                        overlap_facts.words(pair),
                        mating.get(tuple(pair.get("ids") or ()), ""),
                    )
                )
            told = overlap_facts.not_looked(overlap).strip(" ()")
            if told:
                notes.append(told)
    if not args.get("bodies"):
        _joint_problems(doc, problems, warnings)
    others = []
    for obj in doc.Objects:
        try:
            state = list(obj.State)
        except Exception:
            continue
        if "Invalid" in state and obj.Name not in {s["id"] for s in steps}:
            if any(user.Name in {s["id"] for s in steps} for user in obj.InList):
                continue  # (a pipe's hidden path: said as the pipe's own problem)
            others.append(obj.Name)
    others = _lost_sizes(doc, others, problems)
    if others:
        problems.append("These objects are in error: %s." % ", ".join(others))
    out = {
        "ok": not problems,
        "problems": problems,
        "warnings": warnings,
        "failed_steps": [
            {"id": s["id"], "name": s["name"], "message": s.get("message", "")} for s in failed
        ],
        "interference": overlap if args.get("interference", True) else None,
    }
    old = out_of_date.bodies(doc) if failed else []
    if old:
        out["out_of_date"] = [{k: r[k] for k in ("body", "since")} for r in old]
    short_bodies(
        out,
        rows,
        drop=("area_mm2", "center_of_mass_mm", "tip", "material", "mass_g"),
        named=bool(args.get("bodies")),
    )
    own = {t["id"] for t in steps}  # (not a hole's own sketch, inside its step)
    sketches = [s for s in sketches if s["id"] in own]
    loose = [s for s in sketches if s.get("fully_constrained") is False]
    out["sketches"] = {
        "fully_constrained": len(sketches) - len(loose),
        "others": [
            {k: s.get(k) for k in ("id", "degrees_of_freedom", "closed_areas")}
            for s in loose[: reply.STEPS]
        ],
    }
    if notes:
        out["notes"] = notes
    out.update(reply.person_unit(doc))
    text = "Design check: %s, %d problem%s, %d warning%s." % (
        "OK" if not problems else "NOT OK",
        len(problems),
        "" if len(problems) == 1 else "s",
        len(warnings),
        "" if len(warnings) == 1 else "s",
    )
    return json_result(out, text + nearest + _not_saved(ctx, doc), compact=True)


def _not_saved(ctx, doc):
    """ " Not saved yet: save (path /home/ann/Documents/Hinge.FCStd, or the folder they name)." at
    the end of the last check: designs were left unsaved without a word (blind round 3)."""
    from . import document_actions as documents

    try:
        if not documents.is_modified(ctx, doc):
            return ""
        path = doc.FileName or os.path.join(
            documents.usual_folder(doc), "%s.FCStd" % (documents._file_name(doc.Label) or "Design")
        )
        how = "" if doc.FileName else " (path %s, or the folder they name)" % path
        return " Not saved yet: save%s." % how
    except Exception:
        return ""


def _joint_problems(doc, problems, warnings):
    """Joints that do not hold, lost what they were made on, or hold each other still, and parts
    nothing holds in a design with joints."""
    from .. import assembly_facts as facts

    try:
        from ... import joints

        for joint in joints.lost_joints(doc):
            problems.append(
                "Joint %s (%s) lost the face or edge it was made on." % (joint.Label, joint.Name)
            )
        for joint in {j.Name: j for j in joints.broken_joints(doc)}.values():
            problems.append(
                "Joint %s (%s) does not hold: another joint, a rigid group or a grounded "
                "component fights it." % (joint.Label, joint.Name)
            )
        told = set()
        for joint in joints.joints(doc):
            twins = [t for t in facts.twin_joints(joint) if t.Name not in told]
            if twins and joints.fusion_type(joint) != "rigid":
                told.add(joint.Name)
                warnings.append(
                    "Joints %s join the same two components (%s and %s) and hold each other still."
                    % (
                        " and ".join([joint.Label] + [t.Label for t in twins]),
                        joints.part1(joint).Label,
                        joints.part2(joint).Label,
                    )
                )
        left = facts.loose(doc)
        if left:
            warnings.append("No joint, rigid group or ground holds %s." % ", ".join(left))
    except Exception as exc:
        warnings.append("The joints could not be checked: %s" % exc)


def _only_the_angle(solid, overlap):
    """{(id, id): words} of the overlapping pairs whose threads are made for each other: a lid on
    its jar drawn at another angle is no mistake in the threads."""
    from .. import thread_facts

    ids = {name for pair in overlap for name in pair.get("ids") or ()}
    chosen = [body for body in solid if body.Name in ids]
    said = {}
    for i, j, mate in thread_facts.pairs(chosen, False):
        text = thread_facts.words(chosen[i], chosen[j], mate)
        said[(chosen[i].Name, chosen[j].Name)] = said[(chosen[j].Name, chosen[i].Name)] = text
    return said


# -- check_print ---------------------------------------------------------------------------------
@action("check_print")
def check_print(ctx, args):
    """Whether bodies print as they stand (print_facts): supports, thin walls, the best way up."""
    from .. import print_facts

    doc = ctx.need_doc()
    up = tuple(args.get("up") or (0, 0, 1))
    angle, least = float(args.get("angle", 45)), float(args.get("min_wall", 0.8))
    rows, said = [], []
    for body in _chosen(ctx, args, doc):
        shape = _global(body)
        if shape is None or not shape.Solids:
            continue
        progress.step("looking at %s for printing" % body.Label)
        row, words = _print_row(print_facts, body, shape, up, angle, least)
        rows.append(row)
        said.append("%s: %s." % (body.Label, "; ".join(words)))
    if not rows:
        raise UserError("There is no solid body to look at.")
    out = dict({"bodies": rows}, **reply.person_unit(doc))
    return json_result(out, " ".join(said), compact=True)


def _print_row(print_facts, body, shape, up, angle, least):
    skin = print_facts.Skin(shape)
    bed, under = skin.supports(up, angle)
    bridges, flanks = dict(skin.bridges), len(skin.flanks)
    need = sum(area for area, _p in under.values())
    row = {"id": body.Name, "label": body.Label, "supports_mm2": _r(need, 0)}
    words = []
    if under:
        most = sorted(under, key=lambda i: -under[i][0])[:4]
        refs = geometry_facts.stable_refs(
            body.Shape, "faces", wanted={"Face%d" % i for i in most}
        )
        geometry_facts.tie_to_body(refs, body.Name)
        row["overhangs"] = [
            {
                "area_mm2": _r(under[i][0], 1),
                "at": [_r(v, 2) for v in under[i][1]],
                "face": refs.get("Face%d" % i) or "Face%d" % i,
            }
            for i in most
        ]
    if under and need < print_facts.SPOTS:
        words.append("prints as it stands: only small spots hang free, %.0f mm2 in all" % need)
    elif under:
        words.append(
            "needs support as it stands, %.0f mm2 under %d face%s"
            % (need, len(under), "" if len(under) == 1 else "s")
        )
        name, less, _bed = print_facts.best_way(skin, angle)
        if less < 0.9 * need:
            row["better"] = {"up": name, "supports_mm2": less}
            words.append(
                "with its %s side up %s" % (name, "%d mm2" % less if less else "it needs none")
            )
        else:
            words.append("no way up needs less: a slope of %g degrees under it does" % angle)
    else:
        words.append("prints as it stands without support")
    if flanks:
        words.append("the flanks of its upright thread need none (60 degrees, but narrow)")
    if bridges:
        wide = max(bridges.values())
        row["bridges"] = {"count": len(bridges), "widest_mm": _r(wide, 1)}
        words.append(
            "%d flat ceiling%s up to %.3g mm wide print as a bridge"
            % (len(bridges), "" if len(bridges) == 1 else "s", wide)
        )
    row["stands_on_mm2"] = _r(bed, 0)
    if bed < 20.0:
        words.append("only %.0f mm2 of it lies on the bed" % bed)
    thin = skin.thin(least)
    if thin:
        row["thin_wall"] = {"mm": _r(thin[0], 2), "at": [_r(v, 2) for v in thin[1]]}
        words.append("a wall is only %.2g mm thick at (%.4g, %.4g, %.4g)" % (thin[0], *thin[1]))
    else:
        words.append("no wall under %.3g mm" % least)
    if len(shape.Solids) > 1:
        words.append("it is %d separate pieces" % len(shape.Solids))
    if _inside_shells(shape):
        words.append("it has a closed hollow inside: nothing gets in, support stays in")
    return row, words


# -- render -------------------------------------------------------------------------------------
FINE_FACES = 400


def _tolerance(shape):
    try:
        # (a part of few faces in fine steps: an AI measures round things off the picture)
        fine = 3000.0 if shape.countSubElements("Face") <= FINE_FACES else 600.0
        return max(shape.BoundBox.DiagonalLength / fine, 0.002)
    except Exception:
        return 0.05


def _highlights(ctx, highlight):
    """{"faces": set of (shape source name, element name), "edges": ...} to mark."""
    from ..ops import selectors

    marked = {"faces": set(), "edges": set(), "words": []}
    if not highlight:
        return marked
    _obj, source, shape, words = target_shape(ctx, highlight.get("of"))
    for element in ("faces", "edges"):
        if element not in highlight:
            continue
        try:
            names = selectors.select(shape, highlight[element], element)
        except (selectors.SelectionError, KeyError, ValueError) as exc:
            raise UserError("The highlight selector does not fit %s: %s." % (words, exc))
        if not names:
            raise UserError("The highlight's %s selector picked nothing on %s." % (element, words))
        marked[element].update(names)
        marked["words"].append("%d %s of %s" % (len(names), element, words))
    marked["source"] = source
    marked["shape"] = shape
    return marked


def face_meshes(shape, tol):
    """(points, [the triangles of Face1, of Face2, ...]) of a shape, the triangles as index
    triples into points. The whole shape is meshed at once by MeshPart, one segment per face
    (meshing face by face took 25 s on a plate with 400 chamfered holes, 2 s this way), with
    FreeCAD's 3D view's angular deflection; face by face when MeshPart cannot (or its
    segments do not match the faces, checked by their bounding boxes)."""
    import numpy

    faces = shape.Faces
    try:
        import MeshPart

        mesh = MeshPart.meshFromShape(
            Shape=shape,
            LinearDeflection=tol,
            AngularDeflection=0.2 if len(faces) <= FINE_FACES else 0.5,
            Relative=False,
            Segments=True,
        )
        if mesh.countSegments() == len(faces):
            verts, facets = mesh.Topology
            points = numpy.array([(p.x, p.y, p.z) for p in verts], dtype=float).reshape(-1, 3)
            facets = numpy.asarray(facets, dtype=numpy.int64).reshape(-1, 3)
            per_face = []
            for i, face in enumerate(faces):
                tris = facets[numpy.asarray(mesh.getSegment(i), dtype=numpy.int64)]
                if len(tris):
                    box = face.BoundBox
                    corner = points[tris.reshape(-1)]
                    lo, hi = corner.min(axis=0), corner.max(axis=0)
                    slack = 2.0 * tol + 1e-6
                    if (
                        lo[0] < box.XMin - slack
                        or lo[1] < box.YMin - slack
                        or lo[2] < box.ZMin - slack
                        or hi[0] > box.XMax + slack
                        or hi[1] > box.YMax + slack
                        or hi[2] > box.ZMax + slack
                    ):
                        raise ValueError("segment %d is not face %d" % (i, i + 1))
                per_face.append(tris)
            return points, per_face
    except Exception:
        pass
    points, per_face = [], []
    for face in faces:
        try:
            verts, tris = face.tessellate(tol)
        except Exception:
            verts, tris = [], []
        start = len(points)
        points.extend((p.x, p.y, p.z) for p in verts)
        per_face.append(numpy.asarray(tris, dtype=numpy.int64).reshape(-1, 3) + start)
    return numpy.asarray(points, dtype=float).reshape(-1, 3), per_face


def _joined(parts):
    import numpy

    return numpy.concatenate(parts) if parts else numpy.zeros((0, 3), dtype=numpy.int64)


def _only(ctx, ident):
    """(object, its solid where it is in the design) for render's `of`."""
    from ... import bodies

    obj, source, shape, _words = target_shape(ctx, ident)
    if source is not obj or bodies.is_body(obj):
        return obj, bodies.global_shape(obj)
    if _rebuild_reference(obj) is not None:
        return obj, shape
    return obj, bodies.global_shape(source)


CUT_COLOR = (214, 110, 82)  # the cut faces of a section picture


CLEAR = 0.1  # mm


def _cut_open(shape, section, direction):
    """(the half of `shape` behind the section plane as the camera looks, the plane's normal,
    its height) for render's `section`."""
    import FreeCAD as App
    import Part

    k = {"YZ": 0, "XZ": 1, "XY": 2}[section["plane"]]
    at = float(section.get("offset", 0.0))
    box = shape.BoundBox
    low = [box.XMin - 1, box.YMin - 1, box.ZMin - 1]
    high = [box.XMax + 1, box.YMax + 1, box.ZMax + 1]
    if direction[k] > 0:  # (the camera stands on the plus side: that half goes)
        high[k] = at
    else:
        low[k] = at
    if high[k] - low[k] <= 1e-6 or not (box.DiagonalLength > 0):
        return None
    # (most parts of a big design lie wholly on one side of the plane: nothing to cut; the box of a round
    # part is that of its triangles, a hair short)
    least, most = (box.XMin, box.YMin, box.ZMin)[k], (box.XMax, box.YMax, box.ZMax)[k]
    before, after = most + CLEAR <= at, least - CLEAR >= at
    if before or after:
        return shape if before == (direction[k] > 0) else None
    block = Part.makeBox(*[b - a for a, b in zip(low, high)], App.Vector(*low))
    out = shape.common(block)
    return None if out.isNull() or not out.Faces else out


def _on_cut(face, section):
    k = {"YZ": 0, "XZ": 1, "XY": 2}[section["plane"]]
    at = float(section.get("offset", 0.0))
    box = face.BoundBox
    low = (box.XMin, box.YMin, box.ZMin)[k]
    high = (box.XMax, box.YMax, box.ZMax)[k]
    return abs(low - at) < 1e-4 and abs(high - at) < 1e-4


def scene(ctx, doc, marked, edges=True, only=None, section=None, eye=None):
    """(meshes, lines) of the design for render_core: every shown body with a solid or
    faces, the shown sketches as blue lines, and the marked faces / edges in orange."""
    from ... import bodies
    from .. import render_core

    meshes, lines = [], []
    shown = [b for b in bodies.present_bodies(doc) if bodies.is_shown(b)]
    if only is not None:  # (one body, step or reference alone, hidden or not)
        shown = [only[0]]
    source = marked.get("source")
    for n, body in enumerate(shown):
        progress.step("drawing %s" % body.Label, n, len(shown))
        try:
            if only is not None:
                shape = only[1]
            elif body.Shape.isNull() or not body.Shape.Faces:
                continue
            else:
                shape = bodies.global_shape(body)
        except Exception:
            continue
        if section is not None:
            shape = _cut_open(shape, section, eye)
            if shape is None:
                continue
        color = render_core.BODY_COLORS[n % len(render_core.BODY_COLORS)]
        tol = _tolerance(shape)
        mark_here = section is None and source is not None and (source is body or getattr(body, "Tip", None) is source)
        points, per_face = face_meshes(shape, tol)
        plain, hot, cut = [], [], []
        faces = shape.Faces if section is not None else ()
        for i, tris in enumerate(per_face, start=1):
            marked_face = mark_here and ("Face%d" % i) in marked["faces"]
            on_cut = section is not None and _on_cut(faces[i - 1], section)
            (hot if marked_face else cut if on_cut else plain).append(tris)
        for parts, tint in ((plain, color), (hot, render_core.HIGHLIGHT), (cut, CUT_COLOR)):
            if parts:  # (one mesh per colour: the renderer draws it in one go)
                meshes.append({"points": points, "triangles": _joined(parts), "color": tint})
        if edges or mark_here:
            for i, edge in enumerate(shape.Edges, start=1):
                hot = mark_here and ("Edge%d" % i) in marked["edges"]
                if not edges and not hot:
                    continue
                try:
                    points = edge.discretize(Deflection=tol)
                except Exception:
                    continue
                lines.append(
                    {
                        "points": [(p.x, p.y, p.z) for p in points],
                        "color": render_core.HIGHLIGHT if hot else render_core.EDGE,
                        "width": 3 if hot else 1,
                    }
                )
    if section is None and source is not None and not any(
        source is b or getattr(b, "Tip", None) is source for b in shown
    ):  # an earlier step (not what the body shows now): its marked faces / edges drawn alone,
        # where that solid is in the design (its body's and component's placement applied)
        try:
            shape = bodies.global_shape(source)
        except Exception:
            shape = marked["shape"]
        tol = _tolerance(shape)
        if marked["faces"]:
            points, per_face = face_meshes(shape, tol)
            parts = [per_face[int(name[4:]) - 1] for name in sorted(marked["faces"])]
            meshes.append(
                {
                    "points": points,
                    "triangles": _joined(parts),
                    "color": render_core.HIGHLIGHT,
                    "in_front": True,  # (over the body's face it may lie on)
                }
            )
        for name in sorted(marked["edges"]):
            points = shape.getElement(name).discretize(Deflection=tol)
            lines.append(
                {
                    "points": [(p.x, p.y, p.z) for p in points],
                    "color": render_core.HIGHLIGHT,
                    "width": 3,
                    "on_top": True,
                }
            )
    for obj in doc.Objects if only is None and section is None else ():
        if obj.TypeId != "Sketcher::SketchObject" or not _sketch_shown(obj):
            continue
        try:
            wire_shape = bodies.global_shape(obj)
            tol = _tolerance(wire_shape)
            for edge in wire_shape.Edges:
                points = edge.discretize(Deflection=tol)
                lines.append(
                    {"points": [(p.x, p.y, p.z) for p in points], "color": render_core.SKETCH}
                )
        except Exception:
            continue
    return meshes, lines


def _sketch_shown(sketch):
    """Whether the window shows the sketch. Without the window nothing hides the sketches
    a feature used (the window's PartDesign does), so those count as hidden."""
    import FreeCAD as App

    from ... import bodies

    if App.GuiUp:
        return bodies.is_shown(sketch)
    if not getattr(sketch, "Visibility", True):
        return False
    return not any(o.TypeId not in ("PartDesign::Body", "App::Part") for o in sketch.InList)


def _axes(doc, args):
    """render_core.camera for the call's direction, or its named view of the design (its Front is
    the one the ViewCube shows: front.py)."""
    from ... import front
    from .. import render_core

    if args.get("direction"):
        return render_core.camera(direction=args["direction"])
    return render_core.camera("iso", *front.eye(doc, args.get("view") or "iso"))


def _software(ctx, doc, args, marked):
    from .. import render_core

    only = _only(ctx, args["of"]) if args.get("of") else None
    section = args.get("section")
    eye = None
    if section is not None:
        try:
            forward = render_core.camera(args.get("view", "iso"), args.get("direction"))[2]
        except render_core.RenderError as exc:
            raise UserError(str(exc))
        eye = [-c for c in forward]
    meshes, lines = scene(ctx, doc, marked, bool(args.get("edges", True)), only, section, eye)
    if section is not None and not meshes:
        raise UserError(
            "Nothing is left to draw behind that section plane: offset is where the %s plane "
            "cuts (inspect_design gives the part's box)." % section["plane"]
        )
    if not meshes and not lines:
        raise UserError(
            "There is nothing shown to draw: the design has no visible body or sketch. "
            "of draws one body, step or rebuild reference, hidden or not."
        )
    try:
        png, info = render_core.render(
            meshes,
            lines,
            int(args.get("width", 640)),
            int(args.get("height", 480)),
            args.get("view", "iso"),
            args.get("direction"),
            axes=_axes(doc, args),
        )
    except render_core.RenderError as exc:
        raise UserError(str(exc))
    return base64.b64encode(png).decode("ascii"), info


def _window(ctx, doc, args, marked):
    """The picture from Fission 180's own 3D view (the person's camera and selection are put
    back after). The camera is turned like the software renderer's (Z up, render_core.camera)
    and framed for the picture's own shape; the host takes the person's selection off (a
    selected body would come out tinted) and draws the marked faces and edges in orange."""
    from .. import render_core

    view = ctx.host.view(doc)
    if view is None:
        raise UserError("There is no 3D view to take the picture from.")
    try:
        camera = view.getCamera()
    except Exception:
        camera = None
    width, height = int(args.get("width", 640)), int(args.get("height", 480))
    try:
        right, up, forward = _axes(doc, args)
    except render_core.RenderError as exc:
        raise UserError(str(exc))
    from .view_actions import still_camera, with_look

    saved = ctx.host.push_highlight(doc, marked)
    try:
        # (Fit All at once: no animation still moving the camera; window work: never long)
        with still_camera(view, "turning the 3D view and taking its picture"):
            _turn(view, right, up, forward)
            if args.get("fit", True):
                view.fitAll()
                _frame(view, _corners(doc, marked), right, up, width, height)
            with with_look(doc, args.get("look")):
                data = ctx.host.screenshot(doc, width, height)
    finally:
        drawn = ctx.host.pop_highlight(doc, saved)
        if camera is not None:
            try:
                view.setCamera(camera)
            except Exception:
                pass
    return data, {
        "width": width,
        "height": height,
        "view": args.get("direction") or args.get("view", "iso"),
        "highlight_drawn": drawn is not False,
    }


def _turn(view, right, up, forward):
    """Point the window's camera like render_core.camera: set on the camera itself, so it
    is not animated (FreeCAD's setViewDirection kept whatever roll the camera had: looking
    from +X, the part lay on its side)."""
    import FreeCAD as App
    from pivy import coin

    eye = [-c for c in forward]  # the camera looks along its -Z, its up is +Y
    rot = App.Rotation(
        App.Matrix(
            right[0], up[0], eye[0], 0,
            right[1], up[1], eye[1], 0,
            right[2], up[2], eye[2], 0,
            0, 0, 0, 1,
        )
    )  # fmt: skip
    cam = view.getCameraNode()
    # turn about the point the camera looks at, as FreeCAD's standard views do
    pos = App.Vector(*cam.position.getValue().getValue())
    old = cam.orientation.getValue().multVec(coin.SbVec3f(0, 0, -1)).getValue()
    distance = cam.focalDistance.getValue()
    focal = pos + App.Vector(*old) * distance
    cam.orientation.setValue(coin.SbRotation(*rot.Q))
    cam.position.setValue(*(focal + App.Vector(*eye) * distance))


def _corners(doc, marked):
    """The corners of the bounding boxes of what the picture shows (the shown bodies and
    sketches, an earlier step's marked solid), in design coordinates."""
    import FreeCAD as App

    from ... import bodies

    objects = [b for b in bodies.present_bodies(doc) if bodies.is_shown(b)]
    objects += [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject" and _sketch_shown(o)]
    if marked.get("source") is not None:
        objects.append(marked["source"])
    points = []
    for obj in objects:
        try:
            box = obj.Shape.BoundBox
            if not box.isValid():
                continue
            parent = obj.getParentGeoFeatureGroup()
            place = parent.getGlobalPlacement() if parent is not None else App.Placement()
        except Exception:
            continue
        for x in (box.XMin, box.XMax):
            for y in (box.YMin, box.YMax):
                for z in (box.ZMin, box.ZMax):
                    points.append(place.multVec(App.Vector(x, y, z)))
    return points


def _frame(view, points, right, up, width, height):
    """Fill a width x height picture with the points' extent and render_core's margin
    (fitAll fits the window's own shape, so a picture of another shape got the part small
    in a wide frame). Only an orthographic camera is zoomed; its distance (and so what
    fitAll worked out about near and far) stays."""
    from pivy import coin

    from .. import render_core

    if not points:
        return
    xs = [p.x * right[0] + p.y * right[1] + p.z * right[2] for p in points]
    ys = [p.x * up[0] + p.y * up[1] + p.z * up[2] for p in points]
    span_x, span_y = max(xs) - min(xs), max(ys) - min(ys)
    if span_x < 1e-9 and span_y < 1e-9:
        return
    cam = view.getCameraNode()
    pos = cam.position.getValue().getValue()
    shift_x = (max(xs) + min(xs)) / 2.0 - sum(pos[i] * right[i] for i in range(3))
    shift_y = (max(ys) + min(ys)) / 2.0 - sum(pos[i] * up[i] for i in range(3))
    cam.position.setValue(*[pos[i] + shift_x * right[i] + shift_y * up[i] for i in range(3)])
    if cam.getTypeId() != coin.SoOrthographicCamera.getClassTypeId():
        return
    # Coin fits "height" to the picture's height when it is wide, to its width when tall
    aspect = float(width) / float(height)
    needed = max(span_x / max(aspect, 1.0), span_y * min(aspect, 1.0))
    cam.height.setValue(max(needed, 1e-6) / (1.0 - 2.0 * render_core.MARGIN))


@action("render")
def render(ctx, args):
    doc = ctx.need_doc()
    marked = _highlights(ctx, args.get("highlight"))
    renderer = args.get("renderer", "auto")
    if renderer == "window" and not ctx.host.gui:
        raise UserError(
            "renderer window needs the Fission 180 window, and Fission 180 is running without one: "
            "use renderer software (or auto)."
        )
    if args.get("of") or args.get("section"):
        renderer = "software"  # (one thing alone: the person's window is left as it is)
    use_window = renderer == "window" or (renderer == "auto" and ctx.host.view(doc) is not None)
    if args.get("look") and not use_window:
        raise UserError(
            "look needs the Fission 180 window's own picture (renderer window or auto); leave it out "
            "for the software renderer."
        )
    if use_window:
        data, info = _window(ctx, doc, args, marked)
        info["renderer"] = "window"
    else:
        data, info = _software(ctx, doc, args, marked)
        info["renderer"] = "software"
    what = info["view"] if isinstance(info["view"], str) else "direction %s" % info["view"]
    text = "A %d x %d picture of %s (%s view, %s renderer)" % (
        info["width"],
        info["height"],
        doc.Label,
        what,
        info["renderer"],
    )
    if marked["words"] and info.get("highlight_drawn", True):
        text += "; in orange: %s" % "; ".join(marked["words"])
    elif marked["words"]:
        text += (
            "; the window could not mark %s (use renderer software to see them in orange)"
            % "; ".join(marked["words"])
        )
    if args.get("section"):
        text += "; cut open at %s = %.6g mm (cut faces in red)" % (
            {"XY": "z", "XZ": "y", "YZ": "x"}[args["section"]["plane"]],
            float(args["section"].get("offset", 0.0)),
        )
    if info.get("mm_per_pixel"):
        text += "; 1 pixel = %.4g mm" % info["mm_per_pixel"]
    return bridge_core.result(text + ".", data)


# -- diff_design ------------------------------------------------------------------------------
_BODY_KEYS = ("volume_mm3", "area_mm2", "solids", "faces", "edges", "vertices")


def _num_change(before, after):
    out = {"before": before, "after": after}
    try:
        out["change"] = _r(after - before)
    except Exception:
        pass
    return out


def _body_changes(old, new):
    changes = {}
    for key in _BODY_KEYS:
        a, b = old.get(key), new.get(key)
        if a is None and b is None:
            continue
        if a is None or b is None or abs(float(a) - float(b)) > 1e-6 * max(1.0, abs(float(a))):
            changes[key] = _num_change(a, b)
    a, b = (old.get("bbox_mm") or {}).get("size"), (new.get("bbox_mm") or {}).get("size")
    if a != b:
        changes["size_mm"] = {"before": a, "after": b}
    if old.get("solid") != new.get("solid"):
        changes["solid"] = {"before": old.get("solid"), "after": new.get("solid")}
    return changes


def compare(old, new):
    """What differs between two records (record())."""
    out = {"bodies": {"added": [], "removed": [], "changed": []}}
    for name, row in new["bodies"].items():
        if name not in old["bodies"]:
            out["bodies"]["added"].append(row)
        else:
            changes = _body_changes(old["bodies"][name], row)
            if changes:
                out["bodies"]["changed"].append({"id": name, "label": row["label"], **changes})
    for name, row in old["bodies"].items():
        if name not in new["bodies"]:
            out["bodies"]["removed"].append({"id": name, "label": row.get("label")})
    steps = {"added": [], "removed": [], "changed": []}
    for name in new["order"]:
        row = new["steps"][name]
        if name not in old["steps"]:
            steps["added"].append({"id": name, "name": row["name"], "kind": row["kind"]})
            continue
        before = old["steps"][name]
        changes = {}
        for key in ("name", "state", "status", "message", "suppressed", "index"):
            if before.get(key) != row.get(key):
                changes[key] = {"before": before.get(key), "after": row.get(key)}
        values = {}
        for key in set(before.get("values", {})) | set(row.get("values", {})):
            a, b = before.get("values", {}).get(key), row.get("values", {}).get(key)
            if a != b:
                values[key] = {"before": a, "after": b}
        if values:
            changes["values"] = values
        if changes:
            steps["changed"].append({"id": name, "name": row["name"], **changes})
    for name in old["order"]:
        if name not in new["steps"]:
            row = old["steps"][name]
            steps["removed"].append({"id": name, "name": row["name"], "kind": row["kind"]})
    out["steps"] = steps
    params = {"added": [], "removed": [], "changed": []}
    for name, row in new["parameters"].items():
        if name not in old["parameters"]:
            params["added"].append(row)
        elif old["parameters"][name] != row:
            params["changed"].append(
                {
                    "name": name,
                    "before": {k: old["parameters"][name].get(k) for k in ("value", "expression")},
                    "after": {k: row.get(k) for k in ("value", "expression")},
                }
            )
    for name in old["parameters"]:
        if name not in new["parameters"]:
            params["removed"].append({"name": name})
    out["parameters"] = params
    return out


def _words(diff):
    parts = []
    b, s, p = diff["bodies"], diff["steps"], diff["parameters"]
    if s["added"]:
        parts.append(
            "steps added: %s" % ", ".join("%s (%s)" % (x["name"], x["id"]) for x in s["added"])
        )
    if s["removed"]:
        parts.append("steps removed: %s" % ", ".join(x["id"] for x in s["removed"]))
    if s["changed"]:
        parts.append("steps changed: %s" % ", ".join(x["id"] for x in s["changed"]))
    if b["added"]:
        parts.append("bodies added: %s" % ", ".join(x["id"] for x in b["added"]))
    if b["removed"]:
        parts.append("bodies removed: %s" % ", ".join(x["id"] for x in b["removed"]))
    for row in b["changed"]:
        if "volume_mm3" in row:
            v = row["volume_mm3"]
            parts.append(
                "%s volume %.6g -> %.6g mm3" % (row["label"], v["before"] or 0, v["after"] or 0)
            )
        else:
            parts.append(
                "%s changed (%s)"
                % (row["label"], ", ".join(k for k in row if k not in ("id", "label")))
            )
    if p["added"] or p["removed"] or p["changed"]:
        parts.append(
            "parameters: %d added, %d removed, %d changed"
            % (len(p["added"]), len(p["removed"]), len(p["changed"]))
        )
    return "; ".join(parts) if parts else "nothing changed"


def _since_step(ctx, doc, ident):
    from ... import bodies, timeline_ops

    try:
        obj = ctx.resolve(ident, "step")
    except UserError:
        raise UserError(
            "There is no step or snapshot called %r: give a snapshot id that inspect_design "
            'answered ("S1"), "last_change", or a step id from get_timeline.' % ident
        )
    body = obj if bodies.is_body(obj) else bodies.body_of(obj)
    if body is None:
        raise UserError("%s is not in a body: give a step of a body, or a snapshot id." % ident)
    try:
        tl = timeline_ops.timeline(doc)
        item = next((i for i in tl.items if i.name == obj.Name), None)
    except Exception:
        tl, item = None, None
    if item is not None and item.state == "rolled_back":
        # (FreeCAD keeps the solid it had before the marker was rolled back: not its result)
        raise UserError(
            "%s is after the history marker (rolled back), so its solid is not computed: "
            'roll_timeline {"to": "end"} (or to after %s) first, or diff since a snapshot.'
            % (obj.Name, obj.Name)
        )
    if item is not None and item.status == "error":
        raise UserError(
            "%s failed, so the solid it holds is not its result: repair it first (check_design "
            "says why), or diff since a snapshot." % obj.Name
        )
    try:
        old_shape = bodies.global_shape(obj)
    except Exception:
        old_shape = None
    if old_shape is None or old_shape.isNull() or not old_shape.Faces:
        raise UserError(
            "%s has no solid of its own (a sketch or a plane?): give a step that makes or "
            "changes a solid, or a snapshot id." % ident
        )
    from ... import mass_exact

    before = body_row(body, full=False)
    before.update(_shape_counts(old_shape))
    before.update(
        solid=bool(old_shape.Solids),
        volume_mm3=_r(mass_exact.volume(old_shape)) if old_shape.Solids else 0.0,
        area_mm2=_r(mass_exact.area(old_shape)),
        bbox_mm=_bbox(geometry_facts.tight_box(old_shape)),
    )
    now = body_row(body, full=False)
    later = []
    try:
        names = tl.names()
        if obj.Name in names:
            start = names.index(obj.Name)
            for item in tl.items[start + 1 :]:
                if item.body == body.Name:
                    later.append(
                        {
                            "id": item.name,
                            "name": item.display,
                            "kind": item.kind,
                            "state": item.state,
                            "status": item.status,
                        }
                    )
    except Exception:
        pass
    changes = _body_changes(before, now)
    out = {
        "since": obj.Name,
        "body": body.Name,
        "later_steps": later,
        "after_step": {k: before.get(k) for k in _BODY_KEYS + ("bbox_mm",)},
        "now": {k: now.get(k) for k in _BODY_KEYS + ("bbox_mm",)},
        "changes": changes,
    }
    text = "Since %s, %d later step(s) in %s" % (obj.Name, len(later), body.Label)
    if "volume_mm3" in changes:
        v = changes["volume_mm3"]
        text += "; volume %.6g -> %.6g mm3" % (v["before"], v["after"])
    elif not changes:
        text += "; the solid is the same"
    return json_result(out, text + ".", compact=True)


@action("diff_design")
def diff_design(ctx, args):
    doc = ctx.need_doc()
    since = args["since"]
    snapshots = _snapshots(doc)  # (also drops a last_change of a closed namesake)
    if since == "last_change":
        old = _LAST.get(doc.Name)
        if old is None:
            raise UserError(
                "No AI change was made to this design in this session yet, so there is no "
                "last_change: call inspect_design for a snapshot id and diff since it later."
            )
        label = "the last change"
    elif since in snapshots:
        old = snapshots[since]
        label = since
    elif since[:1] == "S" and since[1:].isdigit():
        raise UserError(
            "There is no snapshot %s of this design (snapshots last for this session; the "
            "newest %d are kept): call inspect_design for a new one." % (since, MAX_SNAPSHOTS)
        )
    else:
        return _since_step(ctx, doc, since)
    diff = compare(measured(old), measured(record(doc)))
    diff["since"] = since
    return json_result(diff, "Since %s: %s." % (label, _words(diff)), compact=True)
