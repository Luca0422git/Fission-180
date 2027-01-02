# SPDX-License-Identifier: LGPL-2.1-or-later
"""Files in and out with their structure (Fusion's File > Open of a STEP / IGES file,
Insert STEP into the current design, right-click a sketch > Save As DXF, right-click a body
or component > Save As Mesh, right-click a linked component > Break Link). The file work is
in step_import.py, exchange.py and design_insert.py. Spec and sources:
docs/fission180/parity/insert-export.md ("Part 2")."""

import os

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, busy, commands, components, export, log, ui_icon_path, warn
from . import exchange_core as core
from .compat import QtCore, QtWidgets
from .i18n import known_text, tfmt, tjoin, tr, trn

# Tests put a function() -> path here instead of the system's Open dialog.
OPEN_PICKER = None
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
OPEN_FILTER = (
    tr("Designs, CAD and mesh files (*.FCStd *.fcstd *.step *.stp *.STEP *.STP *.iges *.igs *.IGES "
    "*.IGS *.sat *.SAT *.stl *.STL *.obj *.OBJ *.3mf *.3MF *.ply *.PLY *.fbx *.FBX *.usdz *.USDZ *.usda "
    "*.USDA *.usdc *.USDC *.usd *.USD *.kicad_pro *.kicad_sch *.kicad_pcb *.pro *.sch *.brd *.part *.asm *.part.txt *.asm.txt "
    "*.zip);;Designs (*.FCStd *.fcstd);;STEP files (*.step "
    "*.stp *.STEP *.STP);;IGES files (*.iges *.igs *.IGES *.IGS);;SAT files (*.sat *.SAT);;Mesh "
    "files (*.stl *.STL *.obj *.OBJ *.3mf *.3MF *.ply *.PLY *.fbx *.FBX *.usdz *.USDZ *.usda *.USDA *.usdc "
    "*.USDC *.usd *.USD);;KiCad and EAGLE designs (*.kicad_pro *.kicad_sch *.kicad_pcb *.pro *.sch *.brd);;"
    "Partdown designs (*.part *.asm *.part.txt *.asm.txt *.zip);;All files (*)")
)


def _refresh_browser():
    try:
        from . import browser_ui

        widget = browser_ui.widget()
        if widget is not None:
            widget.refresh(force=True)
    except Exception:
        pass


def place_after(doc_name, name):
    """Fusion's Initial Position after an insert: the Move dialog opens on the new
    component (several names: on all of them; Esc leaves them where they came in)."""
    names = [name] if isinstance(name, str) else list(name)

    def run():
        try:
            if doc_name not in App.listDocuments():
                return
            doc = App.getDocument(doc_name)
            objs = [doc.getObject(n) for n in names]
            objs = [o for o in objs if o is not None]
            if not objs:
                return
            from . import component_move_ui

            component_move_ui.start(picks=objs)
        except Exception as exc:
            warn("insert: the move could not start: %s" % exc)

    QtCore.QTimer.singleShot(0, run)


# -- File > Open -------------------------------------------------------------------------------
def pick_open_file():
    if OPEN_PICKER is not None:
        return OPEN_PICKER()
    try:
        prefs = App.ParamGet(PREFS)
        start = prefs.GetString("LastOpenFolder", "")
        if not start or not os.path.isdir(start):
            try:
                from . import versions_ui

                start = versions_ui.project_folder()
            except Exception:
                start = os.path.expanduser("~")
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            Gui.getMainWindow(), tr("Open"), start, OPEN_FILTER
        )
        if path:
            prefs.SetString("LastOpenFolder", os.path.dirname(path))
            return path
    except Exception as exc:
        warn("open dialog: %s" % exc)
    return None


@busy.says(lambda path: tr("Opening {file}", file=os.path.basename(str(path))))
def open_file(path):
    """Open a design, or a STEP / IGES file as a new design with its components, or a KiCad / EAGLE design, or an STL /
    OBJ / 3MF file as a new design holding it as a mesh body (Fusion uploads such a file and
    opens it as a design), or a Partdown design (a file, a zip or a folder: partdown_ui.py). Returns the document,
    None when the person cancelled."""
    from . import partdown_ui

    if partdown_ui.mine(path):
        return partdown_ui.open_design(path)
    kind = core.file_kind(path)
    if kind == "design":
        from . import versions_ui

        return versions_ui.open_design(path)  # an open one comes to the front
    if kind == "mesh":
        return _open_mesh(path)
    if kind == "electronics":
        from . import electronics_files

        try:
            return electronics_files.open_file(path)
        except electronics_files.FileError as exc:
            raise core.ExchangeError(str(exc))
    from . import step_import

    name = core.base_name(path)
    doc = App.newDocument(_doc_name(name))
    doc.Label = name
    try:
        made = step_import.import_file(doc, path, core.OPEN)
    except Exception:
        try:
            if App.GuiUp:
                Gui.getDocument(doc.Name).Modified = False
            App.closeDocument(doc.Name)
        except Exception:
            pass
        raise
    doc.recompute()
    step_import.apply_looks(made)
    try:
        Gui.SendMsgToActiveView("ViewFit")
    except Exception:
        pass
    _refresh_browser()
    comps = [c for c in made.components]
    commands.tell(
        tr(
            "Opened {what}",
            what=core.describe(len(comps), len(made.instances), len(made.bodies), os.path.basename(path)),
        )
    )
    report_cad_import(made, path, "Opened")
    return doc


def try_open(path):
    """open_file(), for a file dropped on the window: "" when it opened, else why not."""
    name = os.path.basename(path)
    try:
        open_file(path)
        return ""
    except core.ExchangeError as exc:
        return tfmt("{file}: {error}", file=name, error=str(exc))
    except Exception as exc:
        warn("could not open %s: %s" % (path, exc))
        return tr("{file} could not be opened: {error}", file=name, error=str(exc))


def _open_mesh(path):
    """An STL / OBJ / 3MF / PLY file as a new, unsaved design named after it: one mesh body, made as
    Insert Mesh makes it (a 3MF at the unit it names, an STL / OBJ at the design's unit), so
    it is one "Insert Mesh" step in the timeline whose dialog (double-click) changes its Unit
    Type, Flip Up Direction and place."""
    from . import insert

    if not os.path.isfile(path):
        raise core.ExchangeError(tr("The file was not found: {file}", file=path))
    try:
        mesh = insert.read_mesh(path)
    except insert.InsertError as exc:
        raise core.ExchangeError(str(exc))
    name = core.base_name(path)
    doc = App.newDocument(_doc_name(name))
    doc.Label = name
    try:
        unit = insert.mesh_file_unit(path) or insert.design_unit(doc)
        obj = insert.make_mesh_body(doc, mesh, path, unit=unit)
        doc.recompute()
    except Exception:
        try:
            if App.GuiUp:
                Gui.getDocument(doc.Name).Modified = False
            App.closeDocument(doc.Name)
        except Exception:
            pass
        raise
    try:
        Gui.SendMsgToActiveView("ViewFit")
    except Exception:
        pass
    _refresh_browser()
    commands.tell(
        tr(
            "Opened {file}: a mesh body of {count} triangles ({unit})",
            file=os.path.basename(path),
            count=int(obj.Mesh.CountFacets),
            unit=known_text(unit),
        )
    )
    try:
        from . import insert_ui

        insert_ui.report_mesh_import(path, mesh, unit, obj)
    except Exception as exc:
        warn("import report: %s" % exc)
    return doc


def report_cad_import(made, path, verb):
    """Say what the STEP / IGES file had that did not come in (export_report). Never
    raises."""
    try:
        from . import export_report, export_report_ui

        export_report_ui.report_import(
            os.path.basename(path), export_report.cad_import_items(made.notes), verb
        )
    except Exception as exc:
        warn("import report: %s" % exc)


def _doc_name(label):
    """A document name FreeCAD takes (letters, digits, underscores)."""
    import re

    name = re.sub(r"[^A-Za-z0-9_]", "_", label) or "Design"
    if name[0].isdigit():
        name = "D_" + name
    return name


class OpenCommand:
    """File > Open (Ctrl+O): a design, or a STEP / IGES file opened as a new design."""

    def GetResources(self):
        return {
            "MenuText": tr("Open"),
            "ToolTip": tr("Open a design, a STEP / IGES / SAT file as a new design with its components, "
            "an STL / OBJ / 3MF / PLY / FBX / USD file as a new design with a mesh body, a KiCad or EAGLE design, "
            "or a Partdown design (.zip, .asm, .part) with its timeline"),
            "Pixmap": ui_icon_path("qa_open"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            if not commands.finish_open_dialog():
                return
            path = pick_open_file()
            if path:
                open_file(path)
        except core.ExchangeError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("Open failed: %s" % exc)
            commands.tell(tr("The file could not be opened: {error}", error=str(exc)))


# -- Insert STEP into the current design -------------------------------------------------------
GAP = 10.0  # mm between parts inserted side by side


def insert_cad_file(path):
    """Insert a STEP / IGES file into the active design as one component (named after the
    file, its products nested in it), one undo step; then place it (Fusion's Initial
    Position). A file the design already holds comes in as another occurrence of it.
    Returns the step_import.Made (None: a Partdown design, which has its own words)."""
    from . import partdown_ui

    made = insert_cad_files([path])
    if not made and partdown_ui.mine(path):
        return None
    if not made:
        raise core.ExchangeError(tr("Nothing could be read from the file."))
    return made[0]


@busy.says(
    lambda paths, *_, **__: tr("Inserting {file}", file=os.path.basename(paths[0]))
    if len(paths) == 1
    else trn("Inserting {n} file", "Inserting {n} files", len(paths))
)
def insert_cad_files(paths, parent=None, place=True):
    """Insert several STEP / IGES files in one go (Fission 180: Fusion inserts one design at a
    time): one undo step, one component per file named after it (a file the design already
    holds: another occurrence, "Screw:2"), laid side by side along X from the origin instead
    of on top of each other; then the Move dialog places them all (`place`). A file that
    cannot be read is reported and left out; the others come in. `parent`: the component
    they go into (default: the active one). Returns the step_import.Made list."""
    import time

    from . import step_import

    paths = [p for p in paths if p]
    if not paths:
        return []
    from . import partdown_ui

    designs = [p for p in paths if partdown_ui.mine(p)]
    if designs:
        return _insert_with_designs(designs, [p for p in paths if p not in designs], parent, place)
    if App.ActiveDocument is None:
        App.newDocument("Design")
    doc = App.ActiveDocument
    if parent is None:
        parent = components.active_component(doc) if App.GuiUp else None
    started = time.perf_counter()
    # every file is read first, outside the undo step (the reader's throw-away documents
    # would cut the step short); a file already in the design needs no reading
    trees = {}
    failed = []
    with export.Steps(tr("Inserting"), core.Stopped(tr("Stopped: nothing was inserted."))) as steps:
        for i, path in enumerate(paths):
            if path in trees or step_import.inserted_from(doc, path) is not None:
                continue
            steps.step(tr("reading {file}", file=os.path.basename(path)), i, len(paths))
            try:
                trees[path] = step_import.read(path)
            except core.Stopped:
                raise
            except core.ExchangeError as exc:
                failed.append((path, str(exc)))
        steps.step(tr("making the parts"))
    App.setActiveDocument(doc.Name)
    doc.openTransaction("Insert STEP")
    made = []
    try:
        for path in paths:
            if any(p == path for p, _w in failed):
                continue
            try:
                tree = trees.get(path) if step_import.inserted_from(doc, path) is None else None
                m = step_import.import_file(doc, path, core.INSERT, parent, tree=tree, finish=False)
                made.append((path, m))
            except core.ExchangeError as exc:
                failed.append((path, str(exc)))
        doc.recompute()  # once for all the files (each file's own cost ~0.4 s on a big design)
        for _path, m in made:
            step_import.finish_made(m)
        if len(made) > 1:
            lay_side_by_side([m.top for _p, m in made if m.top is not None])
    except Exception:
        from . import transactions

        transactions.close(doc, abort=True)
        App.closeActiveTransaction(True)
        doc.recompute()
        raise
    if not made:
        from . import transactions

        transactions.close(doc, abort=True)
        App.closeActiveTransaction(True)
        if failed:
            raise core.ExchangeError(failed[0][1])
        return []
    from . import transactions

    transactions.close(doc)
    App.closeActiveTransaction()
    doc.recompute()
    for _path, m in made:
        step_import.apply_looks(m)
    try:
        Gui.Selection.clearSelection()
        Gui.SendMsgToActiveView("ViewFit")
    except Exception:
        pass
    _refresh_browser()
    log(
        "inserted %d file(s) in %.1f s%s"
        % (len(made), time.perf_counter() - started, ", %d refused" % len(failed) if failed else "")
    )
    commands.tell(_inserted_text(made, failed))
    for path, m in made:
        report_cad_import(m, path, "Inserted")
    tops = [m.top for _p, m in made if m.top is not None]
    if tops and place:
        place_after(doc.Name, [t.Name for t in tops])
    return [m for _p, m in made]


def _insert_with_designs(designs, others, parent, place):
    """Partdown designs among the files to insert: each one an undo step of its own (it can take minutes, and
    Cancel), after the STEP / IGES files; then the Move dialog places them all."""
    from . import partdown_ui

    made = insert_cad_files(others, parent, place=False) if others else []
    tops = [m.top.Name for m in made if m.top is not None]
    for path in designs:
        tops += partdown_ui.insert(path, parent)
    if tops and place:
        place_after(App.ActiveDocument.Name, tops)
    return made


def _inserted_text(made, failed):
    """What the insert says (the one file's contents, or how many came in)."""
    if len(made) == 1 and not failed:
        path, m = made[0]
        if getattr(m, "occurrence", False):
            what = tr(
                "{file}: another occurrence ({component})", file=os.path.basename(path), component=m.top.Label
            )
        else:
            what = core.describe(
                len(m.components) - 1, len(m.instances), len(m.bodies), os.path.basename(path)
            )
        return tr("Inserted {what}. Place it with the arrows (or type the values), then OK.", what=what)
    again = len([m for _p, m in made if getattr(m, "occurrence", False)])
    if again:
        said = [
            trn(
                "Inserted {n} file ({again} of them again: occurrences of parts already here). Place them with the arrows (or type the values), then OK.",
                "Inserted {n} files ({again} of them again: occurrences of parts already here). Place them with the arrows (or type the values), then OK.",
                len(made), again=again,
            )
        ]
    else:
        said = [
            trn(
                "Inserted {n} file. Place it with the arrows (or type the values), then OK.",
                "Inserted {n} files. Place them with the arrows (or type the values), then OK.",
                len(made),
            )
        ]
    if failed:
        said.append(
            tr(
                "Not inserted: {files} ({why}).",
                files=", ".join(os.path.basename(p) for p, _w in failed),
                why=failed[0][1],
            )
        )
    return tjoin(" ", said)


def lay_side_by_side(parts, gap=GAP):
    """Put freshly inserted components in a row along X (each one's box starting where the
    previous one's ends, plus `gap`), the first where it came in."""
    x = None
    for part in parts:
        try:
            box = _global_box(part)
            if box is None:
                continue
            if x is not None:
                shift = x - box.XMin
                if abs(shift) > 1e-9:
                    plc = App.Placement(part.Placement)
                    plc.Base = plc.Base + App.Vector(shift, 0, 0)
                    part.Placement = plc
                x = box.XMax + shift + gap
            else:
                x = box.XMax + gap
        except Exception as exc:
            warn("insert: %s not laid out (%s)" % (part.Label, exc))


def _global_box(part):
    """A component's box in design coordinates (its bodies' shapes), or None."""
    import FreeCAD as _App

    box = None
    for body in components.present_bodies_in(part.Document, part, recursive=True):
        try:
            if body.Shape.isNull():
                continue
            b = bodies.global_shape(body, copy=False).BoundBox
        except Exception:
            continue
        if box is None:
            box = _App.BoundBox(b)
        else:
            box.add(b)
    return box


# -- Save As DXF / Save As Mesh ----------------------------------------------------------------
def _selected():
    try:
        return Gui.Selection.getSelectionEx()
    except Exception:
        return []


def selected_flat():
    """The sketch or flat face picked (window or browser), as (object, sub), or None."""
    from . import exchange

    for sel in _selected():
        subs = list(sel.SubElementNames) or [""]
        for sub in subs:
            found = exchange.flat_target(sel.Object, sub)
            if found is not None:
                return found
    return None


def save_as_dxf(target=None, path=None):
    """Right-click a sketch > Save As DXF (also a flat face from File > Export). Returns the
    path written, or None."""
    from . import export_ui, exchange

    target = target or selected_flat()
    if target is None:
        commands.tell(tr("Select a sketch (or a flat face) first, then Save As DXF."))
        return None
    if path is None:
        start = os.path.join(export_ui._home(App.ActiveDocument), core.dxf_name(target[0].Label))
        path = export_ui._save_dialog(tr("Save As DXF"), start, "DXF (*.dxf)")
        if not path:
            return None
    written = exchange.export_dxf(target, path)
    export_ui._remember_folder(written)
    commands.tell(tr("Saved {name} as {file}", name=target[0].Label, file=os.path.basename(written)))
    try:  # what the DXF leaves out of the sketch (dimensions, constraints ...), if anything
        from . import export_report_ui

        export_report_ui.report_losses(
            target[0].Document, target, "DXF", os.path.basename(written), verb="Saved"
        )
    except Exception as exc:
        warn("Save As DXF report: %s" % exc)
    return written


class SaveAsDXFCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Save As DXF"),
            "ToolTip": tr("The sketch's curves as a DXF file (for laser and plasma cutting)"),
            "Pixmap": ui_icon_path("export"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            if not commands.finish_open_dialog():
                return
            save_as_dxf()
        except core.ExchangeError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("Save As DXF failed: %s" % exc)
            commands.tell(tr("The DXF could not be saved: {error}", error=str(exc)))


def save_as_mesh(obj=None):
    """Right-click a body or component > Save As Mesh: Fusion's Save As Mesh dialog on it
    (Format, Unit Type, Structure, Refinement, Send to 3D Print Utility)."""
    from . import export_ui

    doc = App.ActiveDocument
    if doc is None:
        return None
    if obj is None:
        for sel in _selected():
            candidate = sel.Object
            if components.is_component(candidate) or bodies.is_body(candidate):
                obj = candidate
                break
            body = bodies.body_of(candidate)
            if body is not None:
                obj = body
                break
    if obj is None:
        commands.tell(tr("Select a body or a component first, then Save As Mesh."))
        return None
    # (wave 7) Fusion's Save As Mesh dialog, with Send to 3D Print Utility
    dialog = export_ui.SaveAsMeshDialog(doc, obj)
    dialog.show()
    return dialog


class SaveAsMeshCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Save As Mesh"),
            "ToolTip": tr("A body or component as 3MF, STL or OBJ"),
            "Pixmap": ui_icon_path("export"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            if not commands.finish_open_dialog():
                return
            save_as_mesh()
        except Exception as exc:
            warn("Save As Mesh failed: %s" % exc)


# -- Break Link --------------------------------------------------------------------------------
def break_link(component=None):
    """Right-click a linked component > Break Link: one undo step."""
    from . import design_insert

    if component is None:
        for sel in _selected():
            comp = components.component_of(sel.Object)
            if design_insert.is_linked(comp):
                component = comp
                break
    if component is None or not design_insert.is_linked(component):
        commands.tell(tr("Select a component inserted from another design first."))
        return None
    if not commands.finish_open_dialog():
        return None
    doc = component.Document
    doc.openTransaction(tr("Break Link"))
    try:
        made = design_insert.break_link(component)
    except ValueError as exc:
        from . import transactions

        transactions.close(doc, abort=True)
        commands.tell(str(exc))
        return None
    except Exception as exc:
        from . import transactions

        transactions.close(doc, abort=True)
        doc.recompute()
        warn("Break Link failed: %s" % exc)
        commands.tell(tr("The link could not be broken: {error}", error=str(exc)))
        return None
    from . import transactions

    transactions.close(doc)
    _refresh_browser()
    commands.tell(
        tr("{component} is now part of this design: its features can be edited here.", component=component.Label)
        if design_insert.features_came(made)
        else tr(
            "{component} is now part of this design as it stands. Its own design was not found, so it has "
            "no features: put that file back and press Ctrl+Z to link it again.",
            component=component.Label,
        )
    )
    return made


# -- Get Latest -------------------------------------------------------------------------------
def get_latest(component=None):
    """Right-click a linked component > Get Latest (Fusion): its other design read again from
    the saved file. Says what happened."""
    from . import design_insert

    if component is None:
        for sel in _selected():
            comp = components.component_of(sel.Object)
            if design_insert.is_linked(comp):
                component = comp
                break
    if component is None or not design_insert.is_linked(component):
        commands.tell(tr("Select a component inserted from another design first."))
        return None
    if not commands.finish_open_dialog():
        return None
    try:
        changed = design_insert.get_latest(component)
    except ValueError as exc:
        commands.tell(str(exc))
        return None
    except Exception as exc:
        warn("Get Latest failed: %s" % exc)
        commands.tell(
            tr(
                "{component} could not be brought up to date: {error}",
                component=component.Label,
                error=str(exc),
            )
        )
        return None
    _refresh_browser()
    commands.tell(
        tr("{component} is up to date with its design now.", component=component.Label)
        if changed
        else tr("{component} was up to date already.", component=component.Label)
    )
    return changed


def open_linked(component):
    """Right-click a linked component > Open (Fusion): its own design opens in a tab of its
    own, to be changed there (then Get Latest here)."""
    from . import design_insert, versions_ui

    if component is None or not design_insert.is_linked(component):
        return None
    path = design_insert.source_path(component)
    if not path or not os.path.isfile(path):
        commands.tell(
            tr(
                "{design} is not found ({file}): put it back in the project folder, or Break Link.",
                design=design_insert.design_name(getattr(component, design_insert.LINKED_FILE, "")),
                file=getattr(component, design_insert.LINKED_FILE, ""),
            )
        )
        return None
    if not commands.finish_open_dialog():
        return None
    return versions_ui.open_design(path)


def find_design(component=None):
    """Right-click a linked component whose design is not found > Find Design."""
    from . import find_design_ui

    doc = component.Document if component is not None else App.ActiveDocument
    if doc is None or not commands.finish_open_dialog():
        return None
    return find_design_ui.offer(doc, always=True, only=component)


class GetLatestCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Get Latest"),
            "ToolTip": tr("Bring a component inserted from another design up to date with that "
            "design's saved file"),
            "Pixmap": ui_icon_path("update_available"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            get_latest()
        except Exception as exc:
            warn("Get Latest failed: %s" % exc)


class BreakLinkCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Break Link"),
            "ToolTip": tr("Make an inserted design independent: its features are copied in"),
            "Pixmap": ui_icon_path("insert_component"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            break_link()
        except Exception as exc:
            warn("Break Link failed: %s" % exc)


COMMANDS = {
    "Fission180_Open": OpenCommand,
    "Fission180_SaveAsDXF": SaveAsDXFCommand,
    "Fission180_SaveAsMesh": SaveAsMeshCommand,
    "Fission180_BreakLink": BreakLinkCommand,
    "Fission180_GetLatest": GetLatestCommand,
}

try:
    from . import design_insert as _design_insert

    _design_insert.install_watch()
except Exception as _exc:  # pragma: no cover - only without a GUI
    warn("linked designs watch not installed: %s" % _exc)
