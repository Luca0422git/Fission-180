# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Library editor's document side, without a window: 3D models kept in the design, KiCad files in and out.

    path = keep_shape(obj, shape, colours, "Plug", "file: plug.step")      a Model3D.path "design:<key>"; inside electronics.edit()
    shape, colours = read_step("plug.step")                              outside of an undo step (the reader opens a document)
    kept(doc, path) -> Kept or None                                      what electronics_board3d puts on the board
    export(obj, ["REG1"], "/folder", "mine")                             mine.kicad_sym, mine.pretty/, mine.3dshapes/

A kept shape is a property of the electronics design's own document object (ElecModel_<key>, with ElecModelInfo_<key>: its name,
where it is from, its colours): it is saved with the design, needs no file, and undo gives it back."""

import hashlib
import json
import os
import shutil
import tempfile

import FreeCAD as App

from . import electronics, shape_box, warn
from .ecad import lib_ops, parts, together
from .ecad.lib_ops import NotPossible
from .i18n import known_text, tjoin, tr

SCHEME = "design:"
SHAPE, INFO = "ElecModel_", "ElecModelInfo_"
LENT = "lent:"
_READ = {}  # {the path of a lent file: (size, time) it had}
_BYTES = {}  # {the same path: the STEP file itself, when its own place is gone}
_LENT = {}  # {the path a lent footprint's 3D model has: (shape, colours, name, where from) or the STEP file to read}


def libraries():
    """The shelves besides the design's own (electronics_sch_panels.libraries)."""
    return [parts.library()]


# ------------------------------------------------------------------------------------------------- 3D models in the design
class Kept(str):
    """A path "design:<key>" whose shape is there: str(it) is the path."""

    obj = None

    def read(self):
        """(shape, [(colour, opacity) of each face])."""
        key = self[len(SCHEME):]
        info = info_of(self.obj, self)
        shape = getattr(self.obj, SHAPE + key)
        colours = [(color, opacity) for color, opacity, count in info.get("colours", ()) for _n in range(count)]
        if len(colours) != len(shape.Faces):
            colours = [("#8c8c94", 1.0)] * len(shape.Faces)
        return shape, colours


def kept(doc, path):
    """The kept shape of a path "design:<key>", or None."""
    key = path[len(SCHEME):]
    for obj in electronics.designs(doc):
        if hasattr(obj, SHAPE + key):
            found = Kept(path)
            found.obj = obj
            return found
    return None


def info_of(obj, path):
    """{"name", "from", "colours"} of a kept shape."""
    try:
        return json.loads(getattr(obj, INFO + path[len(SCHEME):], "") or "{}")
    except ValueError:
        return {}


def keep_shape(obj, shape, colours, name, origin):
    """Puts a shape (mm, z up) into the design; returns its Model3D.path. Call it inside electronics.edit()."""
    from . import shape_print
    from .electronics_board3d import _runs

    if shape is None or shape.isNull() or not shape.Faces:
        raise NotPossible(tr("There is no solid or surface in it."))
    if len(colours) != len(shape.Faces):
        colours = (colours[:1] or [("#8c8c94", 1.0)]) * len(shape.Faces)
    info = {"name": name, "from": origin, "colours": json.loads(_runs(colours))}
    text = json.dumps(info, sort_keys=True)
    box = shape_box.plain(shape)  # (BoundBox is another one once the shape has been drawn: the same model was kept twice)
    mark = "%s|%d|%d|%.9g|%.9g|%.9g|%.9g|%.9g" % (text, len(shape.Faces), len(shape.Vertexes), box.XMin, box.YMin, box.ZMin, box.DiagonalLength, shape.Area)
    mark += "|%s" % shape_print.marks(shape)  # (two holes moved apart: the same area and box)
    key = hashlib.sha1(mark.encode()).hexdigest()[:12]
    if not hasattr(obj, SHAPE + key):
        _put_kept(obj, key, shape, text)
    return SCHEME + key


def _put_kept(obj, key, shape, text):
    import Part  # noqa: F401  (its property types)

    obj.addProperty("Part::PropertyPartShape", SHAPE + key, "Electronics", "", 4 | 8)
    obj.addProperty("App::PropertyString", INFO + key, "Electronics", "", 4 | 8)
    setattr(obj, SHAPE + key, shape)
    setattr(obj, INFO + key, text)


# A part that comes from a zip or a library on this computer brings its 3D model along. The file is read before the undo step
# opens; whatever then puts the footprint into the design (Place, Replace, Import, an AI tool), the follower below keeps the shape.
def lend(path, shape, colours, name, origin):
    """The shape of a STEP file, for a footprint that is about to come into a design: the Model3D.path to give it."""
    key = LENT + path
    _LENT[key] = (shape, colours, name, origin)
    with open(path, "rb") as file:  # (My Library keeps the file as it came)
        _BYTES[key] = file.read()
    electronics.follow_first(keep_lent)
    return key


def lend_file(path, origin):
    """The same for a file that stays where it is: read when it is needed, better before (read_lent)."""
    try:
        said = os.stat(path)
        stamp = said.st_size, said.st_mtime_ns
    except OSError:
        stamp = None
    if path not in _LENT or _READ.get(path) != stamp:  # (another file stands there now: a part of My Library was replaced)
        _LENT[path], _READ[path] = (None, None, os.path.basename(path), origin), stamp
    electronics.follow_first(keep_lent)


def read_lent(footprints):
    """Reads the 3D models of footprints that are about to be placed; not inside an undo step. [what did not work]"""
    notes = []
    for one in footprints:
        for model in one.models:
            held = _LENT.get(model.path)
            if held is not None and held[0] is None:
                try:
                    _LENT[model.path] = read_step(model.path) + held[2:]
                except NotPossible as exc:
                    notes.append(tr("{footprint}: no 3D model. {error}", footprint=one.name, error=str(exc)))
    return notes


def _own_copy(obj, path):
    """A part copied from another electronics design brings a path of that design's kept shape: this one keeps it too (the other
    one can be deleted, or be in another file)."""
    key = path[len(SCHEME):]
    if hasattr(obj, SHAPE + key):
        return
    for doc in [obj.Document] + [one for one in App.listDocuments().values() if one != obj.Document]:
        for other in electronics.designs(doc):
            if other is not obj and hasattr(other, SHAPE + key):
                _put_kept(obj, key, getattr(other, SHAPE + key).copy(), getattr(other, INFO + key, ""))
                return


def keep_lent(obj, design, changed):
    """The follower: 3D models that came along with a part are kept in the design."""
    from .ecad import store

    done, out = {}, set()
    for section, many in (("library", design.library.footprints), ("board", design.board.footprints)):
        if not any(one.startswith(section) for one in changed):
            continue
        for path in {model.path for footprint in many for model in footprint.models if model.path.startswith(SCHEME)}:
            _own_copy(obj, path)
        for model in (model for footprint in many for model in footprint.models if model.path in _LENT):
            if model.path not in done:
                done[model.path] = _kept_path(obj, model.path)
            if done[model.path] != model.path:
                model.path = done[model.path]
                out.add(section)
    if "library" in out:  # (whether a part's 3D model is still the library's: lib_ops.renew)
        kept = set(done.values())
        for part in design.library.parts:
            now = lib_ops.models_of(design, part) if part.came else []
            if kept & set(now):
                part.came = dict(part.came, models=now)
    return [one for one in store.NAMES if one.startswith(tuple(out))] if out else None


electronics.follow_first(keep_lent)


def _kept_path(obj, path):
    shape, colours, name, origin = _LENT[path]
    if shape is None:  # (nobody read it before the step: without its colours, since that reader opens a document)
        import Part

        try:
            shape, colours = Part.read(path), [("#8c8c94", 1.0)]
        except Exception as exc:
            warn("electronics library, %s: %s" % (path, exc))
            return path
    return keep_shape(obj, shape, colours, name, origin)


def clear_unused(obj, design):
    """Kept shapes that no footprint uses any more go (inside electronics.edit())."""
    used = {path[len(SCHEME):] for path in lib_ops.models_used(design) if path.startswith(SCHEME)}
    for name in [one for one in obj.PropertiesList if one.startswith(SHAPE)]:
        key = name[len(SHAPE):]
        if key not in used:
            obj.removeProperty(name)
            if hasattr(obj, INFO + key):
                obj.removeProperty(INFO + key)


def read_step(path):
    """(shape, colours) of a STEP file. Not inside an undo step. NotPossible in words."""
    from . import electronics_board3d

    if os.path.splitext(path)[1].lower() not in (".step", ".stp"):
        raise NotPossible(tr("{file} is no STEP file.", file=os.path.basename(path)))
    if not os.path.isfile(path):
        raise NotPossible(tr("{file} is not there.", file=path))
    try:
        shape, colours = electronics_board3d._read_file(path)
    except Exception as exc:
        warn("electronics library, %s: %s" % (path, exc))
        raise NotPossible(tr("{file} could not be read: {error}", file=os.path.basename(path), error=str(exc))) from None
    if not shape.Faces:
        raise NotPossible(tr("There is no solid in {file}.", file=os.path.basename(path)))
    return shape, colours


def bodies_of(doc):
    """[(label, body)] of the design's bodies that can be a part's 3D model (not those of a board)."""
    from . import electronics_board3d

    out = []
    for obj, _design in electronics.readable(doc):
        board = electronics_board3d.component(obj)
        if board is not None:
            out += [one for one in board.OutListRecursive]
    boards = {one.Name for one in out}
    found = []
    for one in doc.findObjects("PartDesign::Body"):
        shape = getattr(one, "Shape", None)
        if one.Name not in boards and shape is not None and not shape.isNull() and shape.Solids:
            found.append((one.Label, one))
    return found


def shape_of_body(body):
    """(shape, colours) of a body as it stands in the design now."""
    from . import bodies

    shape = bodies.global_shape(body).copy()
    colour = "#8c8c94"
    try:
        look = body.ViewObject.ShapeAppearance[0].DiffuseColor
        colour = "#%02x%02x%02x" % tuple(round(255 * c) for c in look[:3])
    except (AttributeError, IndexError, TypeError):
        pass  # (no window: no colours)
    return shape, [(colour, 1.0)] * len(shape.Faces)


def put_shape(obj, design, name, shape, colours, label, origin):
    """The part's 3D model is this shape, over the middle of its pads and on the board to begin with (inside edit())."""
    did = lib_ops.Did()
    footprint = lib_ops.own_footprint(design, name, did)
    path = keep_shape(obj, shape, colours, label, origin)
    box = shape_box.exact(shape)
    offset = lib_ops.first_offset((box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax), footprint)
    more = lib_ops.set_model(design, name, path, offset, [0, 0, 0], [1, 1, 1])
    did.changed += more.changed
    did.notes += [note for note in more.notes if note not in did.notes]
    return did


def set_shape(obj, name, shape, colours, label, origin):
    """put_shape() as one undo step."""
    with electronics.edit(obj, "3D Model", ["library"]) as design:
        did = put_shape(obj, design, name, shape, colours, label, origin)
        clear_unused(obj, design)
    return did


def model_words(obj, one):
    """What a Model3D is, in words."""
    if one.path.startswith(SCHEME):
        info = info_of(obj, one.path)
        return tr("{name} ({origin}, kept in this design)", name=info.get("name", tr("3D model")), origin=known_text(info.get("from", "")))
    if one.path.startswith("fission:"):
        from .ecad.parts import packages

        name = one.path[len("fission:"):].split("?")[0]
        family = packages.FAMILIES.get(name)
        return tr("Fission 180's own shape: {name}", name=family.title if family else name)
    from .electronics_board3d import resolve

    return one.path if resolve(one.path, obj.Document) else tr("{file} (this file is not on this computer)", file=one.path)


# ------------------------------------------------------------------------------------------------- KiCad's files
def open_files(path):
    """(Library, [sentences]) of a .kicad_sym, .kicad_mod, .pretty, EAGLE's .lbr, a folder of KiCad's, or a zip as part websites hand
    it out (its 3D model comes along: lend()). NotPossible in words. Not inside an undo step."""
    from .ecad import files
    from .ecad.kicad import project

    try:
        if path.lower().endswith(".zip"):
            return _open_zip(path)
        library, report = project.open_library(path) if os.path.isdir(path) else files.read_library(path)
        notes = list(report.notes)
        beside = os.path.splitext(path)[0] + ".pretty"
        if path.lower().endswith(".kicad_sym") and os.path.isdir(beside):  # (KiCad's own way: symbols here, their footprints there)
            more, report = project.open_library(beside)
            library.footprints += more.footprints
            notes += list(report.notes) + [tr("Its footprints were beside it, in {folder}.", folder=os.path.basename(beside))]
    except (ValueError, OSError) as exc:
        raise NotPossible(str(exc)) from None
    _lend_models(library, path)
    return library, notes


def _lend_models(library, path):
    """The STEP files that a library's footprints name and that are on this computer: what is taken in brings them along."""
    from .ecad import shelf

    place = shelf.Place("", os.path.dirname(os.path.abspath(path)))
    for footprint in library.footprints:
        for model in footprint.models:
            file = "" if model.path.startswith(("$", SCHEME, "fission:")) else place.model_file(footprint.library or library.name, model.path)
            if file:
                model.path = file
                lend_file(file, tr("from {file}", file=os.path.basename(path.rstrip("/\\"))))


MOST_READ = 40  # STEP files that an import reads by itself (some tenths of a second each)


def read_chosen(library, ids=None):
    """Before what is chosen of an opened library is taken in: its 3D models are read. [sentences]"""
    chosen = [one for one in library.footprints if ids is None or one.id in ids]
    waiting = {model.path for one in chosen for model in one.models if model.path in _LENT and _LENT[model.path][0] is None}
    if len(waiting) <= MOST_READ:
        return read_lent(chosen)
    for path in waiting:  # (they stay files; the board finds them there)
        del _LENT[path]
    return [tr("{count} 3D models are not kept in the design, because there are so many: they stay files on this computer. Take in fewer footprints to keep theirs.", count=len(waiting))]


def _open_zip(path):
    """Unpacked into a folder of its own, which is gone again at the end: the shapes are in memory then."""
    import tempfile

    from .ecad import zipped

    with tempfile.TemporaryDirectory(prefix="fission180-part-") as folder:
        opened = zipped.read(path, folder)
        name, notes, shapes = os.path.basename(path), opened.notes, {}
        for footprint in opened.library.footprints:
            for model in list(footprint.models):
                try:
                    if model.path not in shapes:
                        shapes[model.path] = read_step(model.path)
                except NotPossible as exc:
                    notes.append(tr("{footprint}: no 3D model. {error}", footprint=footprint.name, error=str(exc)))
                    footprint.models.remove(model)
                    continue
                shape, colours = shapes[model.path]
                if footprint.id in opened.loose:
                    box = shape_box.exact(shape)
                    model.offset = lib_ops.first_offset((box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax), footprint)
                    notes.append(tr("{footprint}: the files do not say where its 3D model stands: it is over the middle of the pads, look at it once.", footprint=footprint.name))
                model.path = lend(model.path, shape, colours, os.path.basename(model.path), tr("from {file}", file=name))
    return opened.library, notes


def export_name(nickname):
    from .ecad.kicad import project

    return project.safe_name(nickname or "library")


def export(obj, names, folder, nickname):
    """Writes the parts as a KiCad library: [the files], and what was left behind in words. 3D shapes go along as STEP files."""
    nickname = export_name(nickname)
    library, new = lib_ops.to_write(electronics.read(obj), names, nickname), []
    with tempfile.TemporaryDirectory(prefix="fission180-") as scratch:
        files, notes = write_library(library, scratch, nickname, obj.Document, folder)
        goals = {}
        for one in files:
            with open(one, "rb") as file:
                goals[os.path.join(folder, os.path.relpath(one, scratch))] = file.read()
    try:
        for place in dict.fromkeys(os.path.dirname(one) for one in goals):
            if not os.path.isdir(place):
                os.makedirs(place)
                new.append(place)
        together.write(goals)
    except OSError:
        for place in reversed(new):
            shutil.rmtree(place, ignore_errors=True)  # (made here, and nothing of it is whole)
        raise
    return list(goals), notes


def write_library(library, folder, nickname, doc=None, stands=None):
    """An ecad Library as KiCad's files in a folder. `stands`: the folder they will stand in, when that is another one (the
    footprints name their 3D models with the full path)."""
    from .ecad.kicad import mod, project, sym

    os.makedirs(folder, exist_ok=True)
    files, notes, written = [], [], False

    def put(place, text):
        with open(place, "w", encoding="utf-8", newline="\n") as out:
            out.write(text)
        files.append(place)

    put(os.path.join(folder, nickname + ".kicad_sym"), sym.write(library, notes=notes))
    if library.footprints:
        prints, shapes = os.path.join(folder, nickname + ".pretty"), nickname + ".3dshapes"
        os.makedirs(prints, exist_ok=True)
        for one in library.footprints:
            name = project.safe_name(one.name.replace("/", "_"))
            for number, model in enumerate(one.models):
                if not (model.path in _LENT or model.path.startswith((SCHEME, "fission:"))):
                    continue
                file = name + ("_%d" % (number + 1) if number else "") + ".step"
                os.makedirs(os.path.join(folder, shapes), exist_ok=True)
                words = _write_model(one, model, os.path.join(folder, shapes, file), doc)
                if words:
                    notes.append(tr("{footprint}: its 3D model was left out ({reason}).", footprint=one.name, reason=words))
                    model.hidden = True
                    continue
                written = True
                files.append(os.path.join(folder, shapes, file))
                model.path = os.path.join(stands or folder, shapes, file).replace(os.sep, "/")
            text, said = mod.save(one)
            notes += said
            put(os.path.join(prints, name + ".kicad_mod"), text)
        if written:
            if App.GuiUp:
                notes.append(tr("The 3D models are STEP files in {folder}; the footprints name them with their full path.", folder=shapes))
            else:
                notes.append(tr("The 3D models are STEP files in {folder} (without colours); the footprints name them with their full path.", folder=shapes))
    return files, notes


def _write_model(footprint, model, place, doc):
    """One 3D model as a STEP file; "" or what is wrong. A file that came from outside stays as it was."""
    from .electronics_board3d import package_shape, resolve

    if model.path in _BYTES:
        with open(place, "wb") as out:
            out.write(_BYTES[model.path])
        return ""
    if model.path in _LENT:
        shutil.copyfile(model.path, place)
        return ""
    alone, lonely = footprint.copy(), model.copy()
    lonely.offset, lonely.rotate, lonely.scale, lonely.hidden = [0, 0, 0], [0, 0, 0], [1, 1, 1], False
    alone.models = [lonely]
    shape, colours, words = package_shape(alone, {model.path: resolve(model.path, doc)})
    if words or shape is None:
        return tjoin("; ", words) or tr("empty", about="a 3D model without a shape")
    _write_step(shape, colours, place)
    return ""


def _write_step(shape, colours, place):
    """With its colours when there is a window (FreeCAD keeps them only there)."""
    from . import design_insert, exchange

    front = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    doc = App.newDocument("Fission180Step", "step", True)
    try:
        one = doc.addObject("Part::Feature", "Part")
        one.Shape = shape
        if App.GuiUp and len(colours) == len(shape.Faces):
            one.ViewObject.DiffuseColor = [tuple(int(colour[n:n + 2], 16) / 255 for n in (1, 3, 5)) + (0.0,) for colour, _opacity in colours]
        exchange._writer().export([one], place)
    except Exception as exc:
        warn("electronics library, %s: %s" % (place, exc))
    finally:
        App.closeDocument(doc.Name)
        if front is not None:
            design_insert.keep_active(front)
    if not os.path.isfile(place) or not os.path.getsize(place):
        shape.exportStep(place)
