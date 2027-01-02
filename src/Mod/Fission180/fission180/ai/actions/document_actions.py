# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI actions for designs and files: undo / redo, new / open / save / save as / close /
list / switch designs, export to every format Fission 180 writes and insert (import) files,
with the same code as File > Open, Export and the INSERT menu (exchange.py, export.py,
step_import.py, insert.py, design_insert.py)."""

import os

import FreeCAD as App

from ... import warn
from ...i18n import tr
from .. import bridge_core, executor, where_words
from ..executor import UserError, _broken, broke_text, json_result, summary
from . import action

MESH_LABELS = {"stl": "STL (Binary)", "stl_ascii": "STL (ASCII)", "3mf": "3MF", "obj": "OBJ"}
MESH_LABELS.update({"fbx": "FBX", "usdz": "USDZ", "usda": "USDA"})
MESH_UNITS = {"mm": "Millimeter", "cm": "Centimeter", "m": "Meter", "in": "Inch", "ft": "Foot"}


def mark_modified(doc):
    if doc is not None:
        executor.MODIFIED.add(doc.Name)


def is_modified(ctx, doc):
    if ctx.host.gui:
        try:
            import FreeCADGui as Gui

            gdoc = Gui.getDocument(doc.Name)
            return bool(gdoc is not None and gdoc.Modified)
        except Exception:
            return False
    return doc.Name in executor.MODIFIED or not doc.FileName


def _check_overwrite(ctx, paths, own=None):
    """A file that is there already (or any of the files: a list, One File Per Body) is
    replaced when the call says overwrite (or the host replaces files: headless
    --allow-overwrite), else refused with its name. Nobody is asked: a question waited all
    night for a person in the 2026-12-20 report, and Fission 180 refused every other call
    meanwhile."""
    from ... import versions

    if isinstance(paths, str):
        paths = [paths]
    taken = [p for p in paths if os.path.exists(p) and not (own and versions.same_path(p, own))]
    if not taken:
        return
    if (getattr(ctx, "args", None) or {}).get("overwrite"):
        return
    what = taken[0] if len(taken) == 1 else taken
    if not ctx.host.confirm_overwrite(what):
        raise UserError(ctx.host.refuse_overwrite_text(what))


# -- undo / redo ------------------------------------------------------------------------------
def _undo_redo(ctx, which):
    doc = ctx.need_doc()
    names = doc.UndoNames if which == "undo" else doc.RedoNames
    if not names:
        raise UserError("There is nothing to %s." % which)
    from ... import undo_groups

    before = _broken(doc)
    title, count = undo_groups.step(doc, which == "undo")
    _settle_after_undo(doc)
    ctx.host.after_change(doc)
    mark_modified(doc)
    if count > 1:
        title += " (%d steps)" % count
    # (a redo that broke a later step again said only the new sizes, 2026-12-23)
    text = "%s: %s.%s %s" % (which.capitalize(), title, broke_text(doc, before), summary(doc))
    return bridge_core.result(text)


def _settle_after_undo(doc):
    """What the timeline does after Ctrl+Z / Ctrl+Y (timeline_ui.after_undo): no rebuild
    when FreeCAD already put back every shape built from the values it restored (undo_fast,
    whose ledger the window keeps), else the design is rebuilt the Fusion way."""
    from ... import picks, timeline_ops, undo_fast, undo_links

    try:
        # (FreeCAD forgets what a formula follows on undo + redo; the window links it again
        # from a timer, without a window nothing did: the next set_parameter changed nothing
        # and said "Done", 2026-12-22)
        undo_links.relink(doc)
        stale = bool(undo_fast.touched(doc))  # (the objects timeline_ui.after_undo looks at)
        settled = not stale or undo_fast.settle_without_rebuild(doc)
        if not settled:
            with undo_fast.rebuilding(doc):
                timeline_ops.recompute_kept(doc)
        elif picks.waiting(doc):
            timeline_ops.recompute_kept(doc)
    except Exception as exc:
        warn("AI undo: %s" % exc)
        doc.recompute()


@action("undo")
def undo(ctx, args):
    return _undo_redo(ctx, "undo")


@action("redo")
def redo(ctx, args):
    return _undo_redo(ctx, "redo")


# -- saving -----------------------------------------------------------------------------------
def usual_folder(doc=None):
    """Where a file goes when nobody named a folder: beside the design, else the person's
    Documents, else their home (blind round 1: no text said where to save)."""
    if doc is not None and doc.FileName:
        return os.path.dirname(doc.FileName)
    home = os.path.expanduser("~")
    documents = os.path.join(home, "Documents")
    return documents if os.path.isdir(documents) else home


def _file_name(label):
    """A design's name as a file's (without what a file name cannot have)."""
    return "".join(c for c in str(label) if c.isalnum() or c in " -_.").strip(" .")


@action("save")
def save(ctx, args):
    from ... import versions

    doc = ctx.need_doc()
    path = args.get("path")
    if not path:
        if not doc.FileName:
            raise UserError(
                "This design has never been saved: give path, e.g. %s (or the person saves it in "
                "Fission 180)."
                % os.path.join(usual_folder(doc), "%s.FCStd" % (_file_name(doc.Label) or "Design"))
            )
        written = ctx.host.save(doc, None)
        executor.MODIFIED.discard(doc.Name)
        return bridge_core.result("Saved %s." % written)
    path = ctx.full_path(path)
    if not versions.is_design(path):
        raise UserError("The path must end in .FCStd.")
    _check_overwrite(ctx, path, doc.FileName)
    ctx.host.save(doc, path)
    if not os.path.isfile(path):
        raise UserError("The design could not be saved to %s." % path)
    executor.MODIFIED.discard(doc.Name)
    return bridge_core.result("Saved as %s." % path)


def _save_component(ctx, args):
    """Right-click a component > Save Copy As."""
    from ... import components, save_copy_ui, versions

    comp = ctx.resolve(args["component"])
    if not components.is_component(comp):
        raise UserError("%s is not a component." % args["component"])
    path = ctx.full_path(args["path"])
    if not versions.is_design(path):
        raise UserError("The path must end in .FCStd.")
    _check_overwrite(ctx, path, None)
    try:
        new, hidden, left = save_copy_ui.copy_to_design(comp)
    except ValueError as exc:
        raise UserError(str(exc))
    try:
        save_copy_ui.aim_links(new, path)
        ctx.host.save(new, path)
    finally:
        save_copy_ui.drop(new)
    if not os.path.isfile(path):
        raise UserError("The copy could not be saved to %s." % path)
    text = "Saved %s as the design %s; the open design is unchanged." % (comp.Label, path)
    return bridge_core.result(text + save_copy_ui.notes(hidden, left))


@action("save_as")
def save_as(ctx, args):
    if args.get("component"):
        return _save_component(ctx, args)
    return save(ctx, {"path": args["path"]})


# -- designs ----------------------------------------------------------------------------------
def _designs():
    return [
        d
        for d in App.listDocuments().values()
        if not d.Name.startswith(("Fission180Export", "Fission180Temp")) and not _hidden(d)
    ]


def _hidden(doc):
    try:
        return bool(doc.Temporary) or bool(getattr(doc, "Hidden", False))
    except Exception:
        return False


def _answers_to(doc, name):
    """True when name is the design's id, its name, its file's name or its file's path."""
    from ... import versions

    if name in (doc.Name, doc.Label):
        return True
    if not doc.FileName:
        return False
    return os.path.basename(doc.FileName) == name or (
        os.path.isabs(name) and versions.same_path(doc.FileName, name)
    )


def _handle(doc, designs):
    """The shortest text that names this design alone ("id:<id>" when nothing else does)."""
    names = [doc.Label, doc.Name]
    if doc.FileName:
        names[1:1] = [os.path.basename(doc.FileName), doc.FileName]
    for name in names:
        if [d for d in designs if _answers_to(d, name)] == [doc]:
            return name
    return "id:" + doc.Name


def _find_design(name):
    """The open design name names: its id, its name, its file's name or path, or "id:<id>"
    (the id alone). A text that names several designs (one design's id is another's name: a
    new "Part" beside a saved design whose id is "Part") is refused with each one's id, so
    a close or a switch never acts on another design than the one meant."""
    designs = _designs()
    if name.startswith("id:"):
        found = [d for d in designs if d.Name == name[3:]]
    else:
        found = [d for d in designs if _answers_to(d, name)]
    if len(found) == 1:
        return found[0]
    if not found:
        raise UserError("No open design is called %r (list_designs lists them)." % name)
    raise UserError(
        "%r could mean %d open designs: %s. Nothing was done: give the one you mean exactly."
        % (
            name,
            len(found),
            "; ".join(
                "%s (id %r, %s): give %r"
                % (
                    d.Label,
                    d.Name,
                    ("file %s" % os.path.basename(d.FileName)) if d.FileName else "never saved",
                    _handle(d, designs),
                )
                for d in found
            ),
        )
    )


@action("new_design")
def new_design(ctx, args):
    name = args.get("name") or "Untitled"
    doc = ctx.host.new_document(name)
    units = args.get("units")
    if units:  # (units hunt) an inch design, as Document Settings > Units makes it
        from ... import design_units

        design_units.set_units(doc, _UNIT_SCHEMA[units])
    ctx.host.ready(doc)
    body = ctx.host.ensure_body(doc)
    mark_modified(doc)
    from ... import design_units

    return bridge_core.result(
        "New design %r (id %r) with an empty body %r (units: %s); it is the active design."
        % (doc.Label, doc.Name, body.Name, design_units.length_unit(doc))
    )


@action("design_units")
def design_units_of(ctx, args):
    """Document Settings > Units > Change Active Units (no Undo step, as in the browser)."""
    from ... import design_units

    doc = ctx.need_doc()
    was, units = design_units.length_unit(doc), args["units"]
    if units != was:
        design_units.set_units(doc, _UNIT_SCHEMA[units])
        mark_modified(doc)
        ctx.host.after_change(doc)
    return bridge_core.result(
        "%s is %sin %s: the person reads and types that, and a length you give as a text without "
        'a unit ("1 1/2") is read in it. A number stays mm. No size changed.'
        % (doc.Label, "" if units != was else "already ", _UNIT_WORDS[units])
    )


_UNIT_WORDS = {"mm": "mm", "cm": "cm", "m": "metres", "in": "inches", "ft": "feet"}
_UNIT_SCHEMA = {"mm": 0, "cm": 4, "m": 9, "in": 3, "ft": 7}  # (FreeCAD's unit schemas)


@action("open_design")
def open_design(ctx, args):
    from ... import exchange_core, step_import

    path = ctx.full_path(args["path"])
    if not os.path.isfile(path):
        raise UserError("There is no file %s." % path)
    notes = ""
    if path.lower().endswith(".fcstd"):
        doc = ctx.host.open_design(path)
    else:
        name = exchange_core.base_name(path)
        doc = ctx.host.new_document(name)
        try:
            made = step_import.import_file(doc, path, exchange_core.OPEN)
        except Exception:
            App.closeDocument(doc.Name)
            raise
        doc.recompute()
        step_import.apply_looks(made)
        notes = _cad_notes(made, path, "Opened")
    ctx.host.ready(doc)
    body = ctx.host.find_body(doc)
    if body is not None:
        ctx.host.set_active_body(body)
    return bridge_core.result(
        "Opened %s as design %r (id %r).%s %s%s"
        % (path, doc.Label, doc.Name, broke_text(doc, {}, words="These steps fail in it"), summary(doc), notes)
    )


@action("close_design")
def close_design(ctx, args):
    doc = _find_design(args["design"]) if args.get("design") else ctx.need_doc()
    if is_modified(ctx, doc):
        if not args.get("discard_changes"):
            raise UserError(
                "%s has unsaved changes: save it first, or give discard_changes true." % doc.Label
            )
        if ctx.host.gui and not ctx.host.ask(
            "AI control",
            "The AI app wants to close %s without saving its changes.\n\n" "Allow it?" % doc.Label,
        ):
            raise UserError("The person did not allow closing %s without saving." % doc.Label)
    label = doc.Label
    name = doc.Name
    if ctx.host.gui:
        try:
            import FreeCADGui as Gui

            Gui.getDocument(name).Modified = False
        except Exception:
            pass
    App.closeDocument(name)
    executor.forget(name, closed=True)
    executor.MODIFIED.discard(name)
    left = App.ActiveDocument
    others = _designs()
    if (left is None or left not in others) and others:
        # The window makes another tab active; command-line FreeCAD leaves none active,
        # and every later tool would answer that no design is open.
        left = others[-1]
        ctx.host.show_document(left)
    return bridge_core.result(
        "Closed %s.%s"
        % (
            label,
            (
                (" The active design is now %s (id %r)." % (left.Label, left.Name))
                if left
                else " No design is open now."
            ),
        )
    )


@action("list_designs")
def list_designs(ctx, args):
    from ... import find_design

    active = App.ActiveDocument
    rows = []
    for doc in _designs():
        rows.append(
            {
                "id": doc.Name,
                "name": doc.Label,
                "file": doc.FileName or None,
                "unsaved_changes": is_modified(ctx, doc),
                "active": active is not None and doc is active,
            }
        )
        lost = find_design.missing(doc)
        if lost:  # (only when there are any: the find_design tool connects them)
            rows[-1]["designs_not_found"] = [entry["path"] for entry in lost]
    return json_result({"designs": rows})


@action("find_design")
def find_missing_design(ctx, args):
    """The designs the active one inserts or derives from that are not found, and (path) the file
    one of them is now."""
    from ... import find_design, versions

    doc = ctx.doc
    entries = find_design.missing(doc)
    wanted = args.get("missing")
    if wanted:
        entries = [
            e
            for e in entries
            if wanted.lower() == e["name"].lower() or versions.same_path(wanted, e["path"])
        ]
    path = args.get("path")
    if not path:
        folders = find_design.folders(doc)
        rows = []
        for entry in entries:
            found = find_design.candidates(entry, folders, doc.FileName)
            rows.append(
                {
                    "missing": entry["name"],
                    "was_at": entry["path"],
                    "used_by": entry["links"] + entry["derives"],
                    "may_be": [{"path": p, "same_file": same} for p, same in found[:10]],
                }
            )
        return json_result({"designs_not_found": rows})
    if len(entries) != 1:
        raise UserError(
            "Nothing like that is missing." if not entries else "Say which one with missing: %s."
            % ", ".join(e["name"] for e in entries)
        )
    try:
        ctx.change(lambda: find_design.connect(doc, entries[0], path, undo=False))
    except ValueError as exc:
        raise UserError(str(exc))
    mark_modified(doc)
    return ctx.done("%s is %s now, and followed again." % (entries[0]["name"], path), doc, None)


@action("switch_design")
def switch_design(ctx, args):
    doc = _find_design(args["design"])
    ctx.host.show_document(doc)
    return bridge_core.result("The active design is now %s. %s" % (doc.Label, summary(doc)))


# -- what a file leaves out (export_report: the same facts as the window's message) ----------
def report_lines(lead, entries):
    """The extra lines of an answer: the lead and one line per item ("" when none)."""
    if not entries:
        return ""
    return "\n%s\n%s" % (lead, "\n".join("- %s" % e["text"] for e in entries))


def export_losses(doc, objects, fmt, file_name, **options):
    """What the file does not keep (export_report.losses, the facts File > Export's message
    shows), as lines to add to the answer; the window also shows its message and every run
    logs the one-line report. Never raises: a report that cannot be made never turns a
    written file into a failure."""
    try:
        from ... import export_report, export_report_ui

        entries = export_report.safe_losses(doc, objects, fmt, **options)
        several = str(file_name).endswith(" files")
        lead = tr("Not kept in these files:") if several else tr("Not kept in this file:")
        export_report_ui.report_export(file_name, entries, lead=lead)
        return report_lines(lead, entries)
    except Exception as exc:
        warn("AI export report: %s" % exc)
        return ""


def import_notes(file_name, entries, verb="Inserted"):
    """What a file had that did not come in (or came in changed), as lines to add to the
    answer, the same facts as the window's message after Open / Insert. Never raises."""
    try:
        from ... import export_report_ui

        export_report_ui.report_import(file_name, entries, verb)
        return report_lines("Not brought in, or changed:", entries)
    except Exception as exc:
        warn("AI import report: %s" % exc)
        return ""


def _cad_notes(made, path, verb):
    try:
        from ... import export_report

        entries = export_report.cad_import_items(getattr(made, "notes", None))
    except Exception as exc:
        warn("AI import report: %s" % exc)
        return ""
    return import_notes(os.path.basename(path), entries, verb)


# -- export -----------------------------------------------------------------------------------
def _bodies_for_export(ctx, doc, args):
    from ... import export

    if args.get("bodies"):
        return [ctx.body_of(ident) for ident in args["bodies"]]
    found = export.exportable_bodies(doc)
    if not found:
        raise UserError("There is nothing to export: the design has no visible body.")
    return found


@action("export")
def export_file(ctx, args):
    from ... import exchange, export

    doc = ctx.need_doc()
    fmt = args["format"]
    path = ctx.full_path(args["path"])
    if fmt in ("dxf", "dwg"):
        if "sketch" in args:
            target = (ctx.resolve(args["sketch"], "sketch"), "")
            if target[0].TypeId != "Sketcher::SketchObject":
                raise UserError("%r is not a sketch." % args["sketch"])
        else:
            from ..ops import selectors

            tip = _tip(ctx, doc)
            names = selectors.select(tip.Shape, args["face"], "faces")
            if len(names) != 1:
                raise UserError(
                    "The face selector must pick exactly one face (it picked %d)." % len(names)
                )
            target = exchange.flat_target(tip, names[0])
            if target is None:
                raise UserError(
                    "That face is not flat: %s takes a sketch or a flat face." % fmt.upper()
                )
        _check_overwrite(ctx, path)
        if fmt == "dwg" and exchange.dwg_converter() is None:
            raise UserError(
                "Not written: a DWG can only be made by a free converter program and none is "
                "installed on this computer (the ODA File Converter, LibreDWG or QCAD; File > "
                "Export, Type DWG helps the user to get one). Export format dxf instead: every "
                "program that opens DWG opens DXF."
            )
        write = exchange.export_dxf if fmt == "dxf" else exchange.export_dwg
        written = write(target, path)
        lost = export_losses(doc, target, "DXF", os.path.basename(written))
        return bridge_core.result("Exported %s%s.%s" % (written, _curves_said(target), lost))
    if fmt in MESH_LABELS:
        label = MESH_LABELS[fmt]
        path = export.with_extension(path, export.extension_of(label))
        body_list = _bodies_for_export(ctx, doc, args)
        level = args.get("refinement", export.DEFAULT_REFINEMENT)
        unit = args.get("unit", "Millimeter")
        per_body = bool(args.get("one_file_per_body"))
        _check_overwrite(ctx, _mesh_files(export, body_list, path, label, per_body))
        written = export.export_mesh_files(
            doc, body_list, label, path, level=level, unit=unit, per_body=per_body
        )
        files = ", ".join("%s (%d triangles)" % (p, n) for p, n in written)
        lost = export_losses(
            doc,
            body_list,
            label,
            _files_label([p for p, _n in written]),
            unit=unit,
            per_body=per_body,
            level=level,
            whole=not args.get("bodies"),
        )
        return bridge_core.result("Exported %s.%s" % (files, lost))
    if fmt in ("step", "iges", "sat"):
        _check_overwrite(ctx, path)
        if args.get("bodies"):
            chosen = _bodies_for_export(ctx, doc, args)
            if fmt == "step":
                written = export.export_step(chosen, path)
            else:
                written = exchange.export_cad(doc, fmt, path, scope="bodies", chosen=chosen)
        else:
            # the whole design as File > Export writes it, in the window too: STEP keeps the
            # components (and the colours with the window open); the window wrote a flat list
            # of bodies, unlike fission180-cli (review X4)
            chosen = None
            written = exchange.export_cad(doc, fmt, path, scope="design")
        lost = export_losses(doc, chosen, fmt, os.path.basename(str(written)))
        return bridge_core.result("Exported %s.%s" % (written, lost))
    if fmt == "brep":
        import Part

        _check_overwrite(ctx, path)
        solids = []
        body_list = _bodies_for_export(ctx, doc, args)
        for body in body_list:
            from ... import bodies

            solids += bodies.global_shape(body).Solids
        if not solids:
            raise UserError("There is no solid to write.")
        Part.makeCompound(solids).exportBrep(path)
        lost = export_losses(
            doc, body_list, "brep", os.path.basename(path), whole=not args.get("bodies")
        )
        return bridge_core.result("Exported %s (%d solids).%s" % (path, len(solids), lost))
    raise UserError("Fission 180 cannot export %s." % fmt)


def _curves_said(target):
    """What a DXF of a face or sketch holds, so that it can be told from the wrong face's:
    ": 90 x 60 mm, 1 outline and 3 openings, 1:1 in mm"."""
    from ... import exchange

    try:
        shape = exchange.flat_edges(target)
        box = shape.optimalBoundingBox(False)
        word = exchange.dxf_unit(target[0].Document)
        said = "%.6g x %.6g mm" % tuple(sorted((box.XLength, box.YLength), reverse=True))
        if target[1]:
            wires = len(target[0].Shape.getElement(target[1]).Wires)
            said += ", its outline and %d opening%s" % (wires - 1, "" if wires == 2 else "s")
        said += ", 1:1 in %s" % ("inches" if word[1] > 1.0 else "mm")
        return " (%s)" % said
    except Exception as exc:
        warn("AI export: DXF size: %s" % exc)
        return ""


def _mesh_files(export, body_list, path, label, per_body):
    """The files a mesh export writes (export_mesh_files: one per body with One File Per
    Body and several bodies, else the one path)."""
    if per_body and len(body_list) > 1:
        base = os.path.splitext(os.path.basename(path))[0]
        return export.body_file_names(
            [b.Label for b in body_list], os.path.dirname(path), base, export.extension_of(label)
        )
    return [path]


def _files_label(paths):
    """A file's name, or "N files" (One File Per Body), as the window's message says."""
    if len(paths) == 1:
        return os.path.basename(str(paths[0]))
    return "%d files" % len(paths)


def _tip(ctx, doc):
    body = ctx.host.find_body(doc)
    if body is None or body.Tip is None or body.Tip.Shape.isNull():
        raise UserError("There is no solid to pick a face from.")
    return body.Tip


# -- insert -----------------------------------------------------------------------------------
@action("import_file")
def import_file(ctx, args):
    path = ctx.full_path(args["path"])
    if not os.path.isfile(path):
        raise UserError("There is no file %s." % path)
    ext = os.path.splitext(path)[1].lower()
    doc = ctx.need_doc(create=True)
    label = args.get("label")

    def work():
        from ... import components, exchange_core, insert, step_import

        body = ctx.host.find_body(doc)
        parent = components.container_of(body) if body is not None else None
        if ext in exchange_core.CAD_EXTENSIONS:
            made = step_import.import_file(doc, path, exchange_core.INSERT, parent, label)
            doc.recompute()
            step_import.apply_looks(made)
            reports.append(lambda: _cad_notes(made, path, "Inserted"))
            reports.append(lambda: where_words.imported_words(made.bodies))
            return "Inserted %s: %s." % (
                os.path.basename(path),
                exchange_core.describe(
                    len(made.components),
                    len(made.instances),
                    len(made.bodies),
                    os.path.basename(path),
                ),
            ), (made.top.Name if made.top is not None else None)
        if ext in insert.MESH_EXTENSIONS:
            mesh = insert.read_mesh(path)
            # a 3MF names its unit and comes in at it (unit, often "mm" by habit, would make
            # a 3MF in inches 25.4 times too small); STL / OBJ count in unit
            unit = insert.mesh_file_unit(path) or MESH_UNITS[args.get("unit", "mm")]
            obj = insert.make_mesh_body(doc, mesh, path, unit, label=label)
            reports.append(lambda: _mesh_notes(path, mesh, unit))
            return (
                "Inserted %s as a mesh body (%d triangles).%s"
                % (os.path.basename(path), mesh.CountFacets, insert.where_it_is(obj)),
                obj.Name,
            )
        if ext in (".dxf", ".dwg"):  # (a DWG through the free converter, else said)
            notes = {}
            layers = insert.read_curves(path, notes)
            edges = [e for _layer, found in layers for e in found]
            if not edges:
                raise UserError("The %s has no curves Fission 180 can read." % ext[1:].upper())
            body = ctx.host.ensure_body(doc)
            sketch = _sketch_on_plane(ctx, body, args.get("sketch_plane", "XY"), label)
            # A file that declares its unit is read in mm already: it keeps it (unit is
            # the mesh files' too, often given as "mm" by habit: dividing by the file's
            # unit then shrank an inch file 25.4 times). A unit-less one counts in `unit`,
            # else in the design's unit, as in Fusion (insert.dxf_unit_factor).
            file_unit = insert.dxf_file_unit(path)
            chosen = insert.unit_scale(MESH_UNITS[args["unit"]]) if args.get("unit") else None
            design = insert.unit_scale(insert.design_unit(doc))
            factor = insert.dxf_unit_factor(file_unit, None if file_unit else chosen, design)
            if abs(factor - 1.0) > 1e-12:
                import FreeCAD as App2

                matrix = App2.Matrix()
                matrix.scale(factor, factor, factor)
                edges = [e.transformGeometry(matrix) for e in edges]
            geos = insert.curves_to_geometry(edges)
            notes["skipped"] = max(0, len(edges) - len(geos))
            insert.add_geometry(sketch, geos)
            doc.recompute()
            reports.append(lambda: _curve_notes(path, notes))
            return (
                "Inserted %d curves of %s into the sketch %r."
                % (len(geos), os.path.basename(path), sketch.Name),
                sketch.Name,
            )
        if ext == ".fcstd":
            from ... import design_insert, versions

            if not doc.FileName:
                raise UserError(
                    "Save this design first (save_as): an inserted design is "
                    "linked to it by its file's place."
                )
            if versions.same_path(doc.FileName, path):
                raise UserError("A design cannot be inserted into itself.")
            other = None
            for name in App.listDocuments():
                if versions.same_path(App.getDocument(name).FileName, path):
                    other = App.getDocument(name)
            if other is None:
                other = App.openDocument(path, True)
                App.setActiveDocument(doc.Name)
            row_id = None
            if args.get("configuration"):
                from .configuration_actions import _row

                row_id = _row(other, args["configuration"])
            try:
                comp = design_insert.insert_linked(doc, other, parent, label, row_id)
            except ValueError as exc:
                raise UserError(str(exc))
            return (
                "Inserted %s as the linked component %r." % (os.path.basename(path), comp.Name),
                comp.Name,
            )
        raise UserError("Fission 180 cannot insert %s files." % ext)

    before = None
    reports = []  # what did not come in: told once the insert is done (not undone)
    text, made = ctx.change(work)
    mark_modified(doc)
    answer = ctx.done(text + ((" Its id is %r." % made) if made else ""), doc, before)
    notes = "".join(report() for report in reports)
    if notes:
        answer["text"] += notes
    return answer


def _mesh_notes(path, mesh, unit):
    try:
        from ... import export_report

        entries = export_report.mesh_import_items(path, mesh, unit)
    except Exception as exc:
        warn("AI import report: %s" % exc)
        return ""
    return import_notes(os.path.basename(path), entries)


def _curve_notes(path, notes):
    try:
        from ... import export_report

        entries = export_report.curve_import_items(path, notes)
    except Exception as exc:
        warn("AI import report: %s" % exc)
        return ""
    return import_notes(os.path.basename(path), entries)


def _sketch_on_plane(ctx, body, plane, label):
    roles = {"XY": "XY_Plane", "XZ": "XZ_Plane", "YZ": "YZ_Plane"}
    feature = [f for f in body.Origin.OriginFeatures if f.Role == roles[plane]][0]
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = [(feature, "")]
    sketch.MapMode = "FlatFace"
    if label:
        sketch.Label = label
    body.Document.recompute()
    return sketch
