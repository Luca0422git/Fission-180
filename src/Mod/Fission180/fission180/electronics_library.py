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

from . import electronics, warn
from .ecad import lib_ops, parts
from .ecad.lib_ops import NotPossible

SCHEME = "design:"
SHAPE, INFO = "ElecModel_", "ElecModelInfo_"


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
    from .electronics_board3d import _runs

    if shape is None or shape.isNull() or not shape.Faces:
        raise NotPossible("There is no solid or surface in it.")
    if len(colours) != len(shape.Faces):
        colours = (colours[:1] or [("#8c8c94", 1.0)]) * len(shape.Faces)
    info = {"name": name, "from": origin, "colours": json.loads(_runs(colours))}
    text = json.dumps(info, sort_keys=True)
    box = shape.BoundBox
    mark = "%s|%d|%d|%.9g|%.9g|%.9g|%.9g|%.9g" % (text, len(shape.Faces), len(shape.Vertexes), box.XMin, box.YMin, box.ZMin, box.DiagonalLength, shape.Area)
    key = hashlib.sha1(mark.encode()).hexdigest()[:12]
    if not hasattr(obj, SHAPE + key):
        import Part  # noqa: F401  (its property types)

        obj.addProperty("Part::PropertyPartShape", SHAPE + key, "Electronics", "", 4 | 8)
        obj.addProperty("App::PropertyString", INFO + key, "Electronics", "", 4 | 8)
        setattr(obj, SHAPE + key, shape)
        setattr(obj, INFO + key, text)
    return SCHEME + key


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
        raise NotPossible("%s is no STEP file." % os.path.basename(path))
    if not os.path.isfile(path):
        raise NotPossible("%s is not there." % path)
    try:
        shape, colours = electronics_board3d._read_file(path)
    except Exception as exc:
        warn("electronics library, %s: %s" % (path, exc))
        raise NotPossible("%s could not be read: %s" % (os.path.basename(path), exc)) from None
    if not shape.Faces:
        raise NotPossible("There is no solid in %s." % os.path.basename(path))
    return shape, colours


def bodies_of(doc):
    """[(label, body)] of the design's bodies that can be a part's 3D model (not those of a board)."""
    from . import electronics_board3d

    out = []
    for obj in electronics.designs(doc):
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
    box = shape.BoundBox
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
        return "%s (%s, kept in this design)" % (info.get("name", "3D model"), info.get("from", ""))
    if one.path.startswith("fission:"):
        from .ecad.parts import packages

        name = one.path[len("fission:"):].split("?")[0]
        family = packages.FAMILIES.get(name)
        return "Fission 180's own shape: %s" % (family.title if family else name)
    from .electronics_board3d import resolve

    return one.path + ("" if resolve(one.path, obj.Document) else " (this file is not on this computer)")


# ------------------------------------------------------------------------------------------------- KiCad's files
def open_files(path):
    """(Library, [sentences]) of a .kicad_sym, .kicad_mod, .pretty, EAGLE's .lbr, or a folder of KiCad's. NotPossible in words."""
    from .ecad import files
    from .ecad.kicad import project

    try:
        library, report = project.open_library(path) if os.path.isdir(path) else files.read_library(path)
        notes = list(report.notes)
        beside = os.path.splitext(path)[0] + ".pretty"
        if path.lower().endswith(".kicad_sym") and os.path.isdir(beside):  # (KiCad's own way: symbols here, their footprints there)
            more, report = project.open_library(beside)
            library.footprints += more.footprints
            notes += list(report.notes) + ["Its footprints were beside it, in %s." % os.path.basename(beside)]
    except (ValueError, OSError) as exc:
        raise NotPossible(str(exc)) from None
    return library, notes


def export(obj, names, folder, nickname):
    """Writes the parts as a KiCad library: [the files], and what was left behind in words. 3D shapes go along as STEP files."""
    from .ecad.kicad import mod, project, sym
    from .electronics_board3d import package_shape, resolve

    nickname = project.safe_name(nickname or "library")
    library = lib_ops.to_write(electronics.read(obj), names, nickname)
    os.makedirs(folder, exist_ok=True)
    files, notes = [], []

    def put(place, text):
        with open(place, "w", encoding="utf-8", newline="\n") as out:
            out.write(text)
        files.append(place)

    put(os.path.join(folder, nickname + ".kicad_sym"), sym.write(library, notes=notes))
    if library.footprints:
        prints, shapes = os.path.join(folder, nickname + ".pretty"), os.path.join(folder, nickname + ".3dshapes")
        os.makedirs(prints, exist_ok=True)
        for one in library.footprints:
            name = project.safe_name(one.name.replace("/", "_"))
            for number, model in enumerate(one.models):
                if not model.path.startswith((SCHEME, "fission:")):
                    continue
                alone = one.copy()
                lonely = model.copy()
                lonely.offset, lonely.rotate, lonely.scale, lonely.hidden = [0, 0, 0], [0, 0, 0], [1, 1, 1], False
                alone.models = [lonely]
                shape, _colours, words = package_shape(alone, {model.path: resolve(model.path, obj.Document)})
                if words or shape is None:
                    notes.append("%s: its 3D model was left out (%s)." % (one.name, "; ".join(words) or "empty"))
                    model.hidden = True
                    continue
                os.makedirs(shapes, exist_ok=True)
                place = os.path.join(shapes, name + ("_%d" % (number + 1) if number else "") + ".step")
                shape.exportStep(place)
                files.append(place)
                model.path = place.replace(os.sep, "/")
            text, said = mod.save(one)
            notes += said
            put(os.path.join(prints, name + ".kicad_mod"), text)
        if os.path.isdir(shapes):
            notes.append("The 3D models are STEP files in %s (without colours); the footprints name them with their full path." % os.path.basename(shapes))
    return files, notes
