# SPDX-License-Identifier: LGPL-2.1-or-later
"""My Library inside FreeCAD: where its folder is, and the mechanical half (its rules: my_library_core.py; its window:
my_library_ui.py). No Qt when it is imported.

    root()                      the folder ("My Library" beside the person's designs, or the one they chose)
    set_root(folder)            another folder; on_moved(function) hears of it: function(new folder)
    changed()                   something was added or removed: on_changed(function) hears of it: function()
    cache_folder()              for indexes and pictures that can be made again
    add_step(path), add_design(path), add_component(component or body)     -> (entry, sentences)
    bring(entry, doc, parent)   the part as a component of the design, its own copy
    change(entry, name=, category=, supplier=...), remove(entry)
    PROVIDER                    the mechanical parts, as my_library_core describes a provider

    LibraryError is said to the person as it is."""

import os
import tempfile

import FreeCAD as App

from . import design_save, log, warn
from . import my_library_core as core
from .my_library_core import LibraryError
from .i18n import tr

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/MyLibrary"  # no-tr
_moved, _changed = [], []


# -- the folder ----------------------------------------------------------------------------------
def prefs():
    return App.ParamGet(PREFS)


def root():
    """The library's folder (it need not be there yet). FISSION180_MY_LIBRARY: the tests' own."""
    asked = os.environ.get("FISSION180_MY_LIBRARY", "")
    if asked:
        return asked
    from . import versions_ui

    return core.root_folder(versions_ui.project_folder(), prefs().GetString("Folder", ""))


def set_root(folder):
    """The person chose another folder ("": the standard one). Nothing is moved: what lies in the new folder is the library."""
    if folder:
        why = core.refuse_folder(folder)
        if why:
            raise LibraryError(why)
    prefs().SetString("Folder", folder or "")
    log("My Library: its folder is %s" % root())
    _tell(_moved, root())
    changed()


def electronics_folder():
    return core.electronics_folder(root())


def cache_folder():
    return os.path.join(App.getUserCachePath(), "Fission180", "my-library")


def on_moved(function):
    _moved.append(function)


def on_changed(function):
    _changed.append(function)


def forget(function):
    """No longer told (a window that closed)."""
    for one in (_moved, _changed):
        if function in one:
            one.remove(function)


def changed():
    _tell(_changed)


def _tell(functions, *args):
    for function in list(functions):
        try:
            function(*args)
        except Exception as exc:
            warn("My Library: %s" % exc)


# -- a part's picture ---------------------------------------------------------------------------------
PICTURE_SIZE = 256
MOST_EDGES = 6000  # a part of more is drawn without its edge lines


def _colours(body):
    """[(0..255) x 3 of each face] as the person sees them, or None: the standard colour."""
    from . import appearance, appearance_faces

    def rgb(look):
        return tuple(int(round(255 * float(c))) for c in look["color"][:3])

    data = appearance.get(body)
    look = data["body"] or data["material"]
    count = len(body.Shape.Faces)
    if not look and not data["faces"]:
        return None
    colours = [rgb(look) if look else (168, 180, 196)] * count
    if data["faces"]:
        try:
            faces = appearance_faces.looks(body, data["faces"]).get(getattr(body.Tip, "Name", ""), ())
            if len(faces) == count:
                colours = [rgb(one) if one else colour for one, colour in zip(faces, colours)]
        except Exception as exc:
            log("My Library: a part's face colours are not in its picture (%s)" % exc)
    return colours


def picture_of(doc, size=PICTURE_SIZE):
    """A PNG of the design's solids from Fusion's Home side (drawn here, no 3D view needed), or None."""
    from . import bodies
    from .ai import render_core
    from .ai.actions import verify_actions

    try:
        meshes, lines = [], []
        for body in bodies.present_bodies(doc):
            if not bodies.is_shown(body) or body.Shape.isNull() or not body.Shape.Faces:
                continue
            shape = bodies.global_shape(body)
            tol = max(shape.BoundBox.DiagonalLength / 400.0, 1e-4)
            points, faces = verify_actions.face_meshes(shape, tol)
            groups = {}
            colours = _colours(body) or [None] * len(faces)
            for triangles, colour in zip(faces, colours):
                if len(triangles):
                    groups.setdefault(colour, []).append(triangles)
            for colour, parts in groups.items():
                meshes.append({"points": points, "triangles": verify_actions._joined(parts), "color": colour})
            if shape.countSubElements("Edge") <= MOST_EDGES:
                for edge in shape.Edges:
                    try:
                        lines.append({"points": [tuple(p) for p in edge.discretize(Deflection=tol)]})
                    except Exception:
                        continue  # (an edge without length)
        if not meshes:
            return None
        return render_core.render(meshes, lines, size, size, triad=False)[0]
    except Exception as exc:
        warn("My Library: no picture (%s)" % exc)
        return None


# -- into the library -----------------------------------------------------------------------------------
def reach():
    """LibraryError while the drive of the library's folder is away: a part added now went into a folder in the drive's empty
    place, and was not to be seen any more when the drive was back."""
    index = PROVIDER.index()
    index.refresh()
    if index.offline:
        raise LibraryError(AWAY % root())


AWAY = tr("My Library's folder %s cannot be reached now: connect its drive. If the folder was deleted, make an empty one there.")


def _store(doc, name, category, facts):
    """The open design `doc` as a part of the library; its entry."""
    from . import bodies, versions

    if not any(bodies.has_solid(b) for b in bodies.present_bodies(doc)):
        raise LibraryError(tr("There is no solid in it."))
    reach()
    where, picture = root(), picture_of(doc)
    os.makedirs(cache_folder(), exist_ok=True)
    scratch = os.path.join(cache_folder(), "new-%d.FCStd" % os.getpid())
    try:
        facts = dict(facts, added=facts.get("added") or core.today())
        doc.Meta = core.as_meta(facts, doc.Meta)
        while True:
            path = core.free_path(where, category, name)
            doc.Label = versions.design_name(path)
            design_save.save_copy(doc, scratch)
            core.write_facts(scratch, {}, picture)
            if not os.path.exists(path):  # (else another Fission 180 has put a part of that name there meanwhile)
                break
        os.makedirs(os.path.dirname(path), exist_ok=True)
        versions.atomic_copy(scratch, path)
    except OSError as exc:
        raise LibraryError(tr("My Library's folder {folder} cannot be written to ({error}).", folder=where, error=exc.strerror or str(exc)))
    finally:
        from . import os_files

        os_files.remove_file(scratch)
    log("My Library: added %s" % path)
    return _added(path)


def _added(path):
    PROVIDER.index().refresh()
    changed()
    entry = PROVIDER.index().entry_of(path)
    if entry is None:
        raise LibraryError(tr("The part was written to {file} but cannot be read there.", file=path))
    return entry


def _refuse_links(path):
    """A part must open without another file: LibraryError when it uses other designs."""
    from . import data_panel_core, versions

    used = data_panel_core.uses(path, versions.read_design_xml(path))
    if used:
        raise LibraryError(
            tr("It is linked to another design ({files}) and would not open without it. Use Break Link on it first.", files=", ".join(u[0] for u in used[:3]))
        )


def _forget_the_place(doc, name):
    """The part says which file it came from, not in which folder of whose computer that was."""
    from . import step_import

    for obj in doc.Objects:
        for prop in (step_import.SOURCE, step_import.FILE_PROP):
            if prop in obj.PropertiesList and getattr(obj, prop):
                setattr(obj, prop, name)
        if step_import.STAMP_PROP in obj.PropertiesList:
            setattr(obj, step_import.STAMP_PROP, "")


def _keep_active(work):
    """work(), and the design in front is the one it was before."""
    from . import design_insert

    before = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    try:
        return work()
    finally:
        if before is not None:
            design_insert.keep_active(before)


def _close(doc):
    try:
        if App.GuiUp:
            import FreeCADGui as Gui

            Gui.getDocument(doc.Name).Modified = False
        App.closeDocument(doc.Name)
    except Exception as exc:
        warn("My Library: %s" % exc)


def add_step(path, name=None, category=core.OTHER, **facts):
    """(entry, sentences) of a STEP or IGES file. The same file a second time: the part that is there, nothing new."""
    from . import exchange_core, export_report, step_import

    if not os.path.isfile(path):
        raise LibraryError(tr("The file is not there any more."))
    PROVIDER.index().refresh()
    mark = core.digest(path)
    there = PROVIDER.index().same(mark)
    if there is not None:
        return there, [tr("{part} was in My Library already.", part=there.name)]
    base = os.path.basename(path)
    facts = dict(facts, source=facts.get("source") or base)
    facts[core.DIGEST] = mark

    def work():
        doc = App.newDocument("Fission180Library", "library", True)
        try:
            made = step_import.import_file(doc, path, exchange_core.OPEN)
            doc.recompute()
            step_import.apply_looks(made)
            _forget_the_place(doc, base)
            entry = _store(doc, name or core.name_of_file(path), category, facts)
            left = export_report.cad_import_items(made.notes)
            notes = [export_report.describe(base, left)] if left else []
            return entry, notes
        except exchange_core.ExchangeError as exc:
            raise LibraryError(str(exc))
        finally:
            _close(doc)

    return _keep_active(work)


def add_design(path, name=None, category=core.OTHER, **facts):
    """(entry, sentences) of a Fission 180 design file: a copy of it."""
    from . import versions

    known = core.read_facts(path)  # (LibraryError: no design)
    _refuse_links(path)
    reach()
    where = root()
    target = core.free_path(where, category, name or versions.design_name(path))
    facts = {k: v for k, v in facts.items() if v}
    facts.setdefault("source", known["source"] or os.path.basename(path))
    facts.setdefault("added", core.today())
    try:
        versions.atomic_copy(path, target)
    except OSError as exc:
        raise LibraryError(tr("My Library's folder {folder} cannot be written to ({error}).", folder=where, error=exc.strerror or str(exc)))
    try:
        core.write_facts(target, facts, None if versions.thumbnail_bytes(target) else _picture_of_file(target))
    except LibraryError:
        os.remove(target)
        raise
    log("My Library: added %s" % target)
    return _added(target), []


def _picture_of_file(path):
    def work():
        doc = App.openDocument(path, True)
        try:
            return picture_of(doc)
        finally:
            _close(doc)

    try:
        return _keep_active(work)
    except Exception as exc:
        raise LibraryError(tr("The design cannot be opened ({error}).", error=str(exc)))


SUPPLIER, LINK = "Fission180Supplier", "Fission180SupplierLink"  # on a component that came from the library
PART, STAMP = "Fission180LibraryPart", "Fission180LibraryStamp"  # which part, and its state


def facts_of(component):
    """What a component of a design already says about itself, to fill in the form."""
    from . import instances

    source = instances.definition(component) or component
    return {
        "number": instances.typed_number(source),
        "supplier": getattr(source, SUPPLIER, ""),
        "link": getattr(source, LINK, ""),
    }


def add_component(part, name=None, category=core.OTHER, **facts):
    """(entry, sentences): a copy of a component, or of one body, of an open design. The design is not changed."""
    from . import components, design_insert, instances, save_copy_ui, versions

    sources = None
    if components.is_component(part):
        part = instances.definition(part) or part
        if design_insert.is_linked(part):
            path = design_insert.source_path(part)
            if not path or not os.path.isfile(path):
                raise LibraryError(tr("{part} is linked to a design that is not there. Find it, or use Break Link, first.", part=part.Label))
            return add_design(path, name or part.Label, category, **facts)
    elif components.is_body(part):
        sources = [part]
    else:
        raise LibraryError(tr("Choose a component or a body."))
    label, design = part.Label, part.Document

    def work():
        try:
            new, hidden, left = save_copy_ui.copy_to_design(part, sources)
        except ValueError as exc:
            raise LibraryError(str(exc))
        try:
            if design_insert.linked_components(new):
                raise LibraryError(tr("{part} holds a linked design and would not open without it. Use Break Link on it first.", part=label))
            _forget_the_place(new, "")
            more = dict(facts)
            more.setdefault("source", versions.design_name(design.FileName) if design.FileName else design.Label)
            return _store(new, name or label, category, more), [t for t in [save_copy_ui.notes(hidden, left).strip()] if t]
        finally:
            save_copy_ui.drop(new)

    return _keep_active(work)


# -- out of the library -----------------------------------------------------------------------------------
def _here_already(doc, stamp):
    """The component this same part came in as before, unchanged in the library since, or None."""
    from . import components, instances

    for comp in components.list_components(doc):
        if stamp and getattr(comp, STAMP, "") == stamp and not instances.is_instance(comp):
            return comp
    return None


def bring(entry, doc, parent=None, before_change=None):
    """The part as a component of `doc` in `parent` (None: the top): a copy of its own, without a link to the library. The same
    part again: another occurrence of the first ("Screw:2"), as with every other insert. No undo step of its own: before_change()
    is called when everything is read and the design is about to change. Returns the component."""
    from . import components, design_insert, instances, versions

    path = entry.path
    if not os.path.isfile(path):
        raise LibraryError(tr("{part} is not in My Library's folder now.", part=entry.name))
    if versions.same_path(doc.FileName, path):
        raise LibraryError(tr("A part cannot be inserted into itself."))
    stamp = core.content_stamp(path)
    first = _here_already(doc, stamp)
    if first is not None and not (parent is not None and (parent is first or components.is_inside(parent, first))):
        if before_change:
            before_change()
        comp = instances.make_instance(first, parent, placement=components._container_placement(parent))
        doc.recompute()
        return comp
    other, opened = None, False
    for one in App.listDocuments().values():
        if versions.same_path(one.FileName, path) and not getattr(one, "Partial", False):
            other = one
            break
    if other is None:
        other = _keep_active(lambda: App.openDocument(path, True))
        opened = True
    try:
        if before_change:
            before_change()
        try:
            comp = design_insert.insert_copy(doc, other, parent, entry.name)
        except ValueError as exc:
            raise LibraryError(str(exc))
        _say_where_from(comp, entry, stamp)
        return comp
    finally:
        if opened:
            _keep_active(lambda: _close(other))


def _say_where_from(comp, entry, stamp):
    from . import bodies, instances

    for prop, value, tip in (  # no-tr: begin (the properties' notes, stored in the design)
        (PART, entry.key, "The part of My Library it came from"),
        (STAMP, stamp, "The state that part was in"),
        (SUPPLIER, entry.supplier, "Supplier"),
        (LINK, entry.link, "The supplier's page"),
        (instances.NUMBER_PROP, entry.number, "Part number"),
    ):  # no-tr: end
        if value:
            bodies.add_prop(comp, "App::PropertyString", prop, "Fission180", tip)
            setattr(comp, prop, value)


# -- changing what is in it ----------------------------------------------------------------------------------
def _not_open(path):
    from . import versions

    for doc in App.listDocuments().values():
        if versions.same_path(doc.FileName, path):
            raise LibraryError(tr("{design} is open in a tab. Close it first.", design=versions.design_name(path)))


def change(entry, name=None, category=None, **facts):
    """Another name, category or facts; the entry as it is now."""
    if entry.origin != core.MINE or entry.kind != "mechanical":
        raise LibraryError(tr("{part} cannot be changed here.", part=entry.name))
    from . import versions

    _not_open(entry.path)
    path = core.move_part(root(), entry.path, name, category)
    if facts:
        try:
            core.write_facts(path, facts)
        except LibraryError:  # (all of it or nothing: its name and category as before)
            if path != entry.path:
                core.move_part(root(), path, versions.design_name(entry.path), os.path.relpath(os.path.dirname(entry.path), core.mechanical_folder(root())))
            raise
    return _added(path)


def remove(entry):
    """To the library's trash folder; the path there."""
    if entry.origin != core.MINE or entry.kind != "mechanical":
        raise LibraryError(tr("{part} cannot be removed here.", part=entry.name))
    _not_open(entry.path)
    target = core.trash_part(root(), entry.path)
    log("My Library: removed %s (it is in %s)" % (entry.name, target))
    PROVIDER.index().refresh()
    changed()
    return target


# -- the provider ------------------------------------------------------------------------------------------------
class Mechanical:
    kind = "mechanical"

    def __init__(self):
        self._index = None

    def index(self):
        """The index of the folder as it is now (the last time's rows until it is looked at)."""
        from . import versions

        where = root()
        if self._index is None or self._index.root != where:
            name = "index-%s.json" % versions.path_key(where)
            self._index = core.Index(where, os.path.join(cache_folder(), name)).load()
        return self._index

    def owns(self, entry):
        return entry.origin == core.MINE

    def refresh(self):
        return self.index().refresh()

    def search(self, words, category="", limit=200):
        return core.pick(self.index().entries(), words, category, limit)

    def categories(self):
        found = {}
        for entry in self.index().entries():
            found[entry.category] = found.get(entry.category, 0) + 1
        return found

    def picture(self, entry, size=PICTURE_SIZE):
        """PNG bytes, or None."""
        from . import home_core, versions

        return home_core.load_thumbnail(entry.path, versions.path_key(entry.path), os.path.join(cache_folder(), "pictures"))[2]

    def can_take(self, path):
        """A CAD file or a design; a zip with STEP files and nothing electronic (that one is the electronic half's)."""
        if not os.path.isfile(path):
            return False
        if path.lower().endswith(".zip"):
            from .ecad import zipped

            try:
                found = zipped.look(path)
            except ValueError:
                return False
            return bool(found.steps) and not found.electronic
        return path.lower().endswith(core.CAD_SUFFIXES + (".fcstd",))

    @staticmethod
    def _add_zip(path, category, facts):
        """The STEP files of a zip, each a part; (entries, sentences)."""
        import shutil

        from .ecad import zipped

        os.makedirs(cache_folder(), exist_ok=True)
        folder = tempfile.mkdtemp(prefix="zip-", dir=cache_folder())
        try:
            try:
                files, notes = zipped.unpack(path, folder)
            except ValueError as exc:
                raise LibraryError(str(exc))
            entries = []
            for one in files:
                if str(one).lower().endswith(zipped.STEPS):
                    entry, more = add_step(str(one), category=category, **dict(facts, source=facts.get("source") or os.path.basename(path)))
                    entries.append(entry)
                    notes += more
            return entries, notes
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def add_files(self, paths, category=core.OTHER, **facts):
        report = core.Report()
        for path in paths:
            try:
                if path.lower().endswith(".zip"):
                    entries, notes = self._add_zip(path, category, facts)
                    report.added += entries
                    report.notes += notes
                    continue
                add = add_design if path.lower().endswith(".fcstd") else add_step
                entry, notes = add(path, category=category, **facts)
                report.added.append(entry)
                report.notes += notes
            except LibraryError as exc:
                report.refused.append((path, str(exc)))
            except Exception as exc:
                warn("My Library: %s: %s" % (path, exc))
                report.refused.append((path, str(exc)))
        return report

    def insert(self, entry, doc):
        from . import my_library_ui

        return my_library_ui.insert(entry, doc)

    def remove(self, entry):
        return remove(entry)


class Hardware:
    """Fission 180's own standard parts (INSERT > Hardware...), found by the same search. Inserting one opens that dialog with the
    part chosen, since it also makes the hole."""

    kind = "mechanical"
    CATEGORY = tr("Standard Hardware")

    def __init__(self):
        self._found = {}  # key -> hardware_core.search's row

    def owns(self, entry):
        return entry.origin == core.FISSION

    def _entry(self, row, name, noun):
        key = "hardware:" + "|".join(str(row[k]) for k in ("standard", "size", "length", "thread", "variant") if k in row)
        self._found[key] = row
        return core.Entry(key, name, self.CATEGORY, words=noun, origin=core.FISSION, source=tr("Fission 180, from the public standards"))

    def search(self, words, category="", limit=200):
        from . import hardware_core

        if category and core.clean_category(category) != self.CATEGORY:
            return []
        if words.strip():
            return [self._entry(row, row["label"], words) for row in hardware_core.search(words, min(limit, 40))]
        if not category:
            return []  # (thousands of sizes: they show when searched for, or in their category)
        found = []
        for kind, label in hardware_core.KINDS:
            standard = hardware_core.standards(kind)[0][0]
            found.append(self._entry({"standard": standard, "size": hardware_core.default_size(standard)}, label, label))
        return found[:limit]

    def categories(self):
        from . import hardware_core

        return {self.CATEGORY: len(hardware_core.KINDS)}

    def insert(self, entry, doc):
        from . import my_library_ui

        row = self._found.get(entry.key)
        if row is None:
            raise LibraryError(tr("Search for {part} again.", part=entry.name))
        return my_library_ui.open_hardware(row)


PROVIDER = Mechanical()
MORE_PROVIDERS = (Hardware(),)
