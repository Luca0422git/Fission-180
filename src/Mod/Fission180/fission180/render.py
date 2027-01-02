# SPDX-License-Identifier: LGPL-2.1-or-later
"""The RENDER workspace, the design side (no Qt: the window, the AI tools and the tests use this).
Spec: docs/fission180/dev/briefs/track-f.md.

    scene_settings(doc) / change_scene(doc, {...})   Scene Settings, stored in the design
    program() / problem()                            the renderer, or why there is none
    Job(doc, options)                                one picture: poll() until it is done

Where Scene Settings are stored: one hidden object "RenderScene" (App::FeaturePython,
Fission180Type "RenderScene") whose property Fission180RenderScene holds them as JSON, so one write
inside an undo step gives Undo, Redo, save and reopen. A design that never had them has none.

A picture is made by Cycles, a program of its own (render_core.py writes its scene file): the
bodies are turned into triangles one after the other on the caller's thread (a timer's turn
each, so the window answers), everything else happens in a background thread or in the
renderer. Whatever ends a job, its folder of temporary files and its process go with it, and
the file asked for appears only once it is complete.
"""

import errno
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading
import time

import FreeCAD as App

from . import appearance, bodies, busy, log, os_files, warn
from . import render_core as core
from . import render_images as images
from .i18n import tr, trn

RenderError = core.RenderError
STORE_TYPE = "RenderScene"
PROP = "Fission180RenderScene"
PICTURE_PROP = "Fission180RenderPicture"  # the design's own surroundings, an OpenEXR file kept in it
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Render"  # no-tr
FOLDER = "fission180-renderer"
TEXTURE_SIZE = 512
DECAL_SIZE = 4096  # pixels: a decal's picture is taken at most this big
MAX_TRIANGLES = 6000000  # (about 3 GB for the renderer)
ROWS = 256  # of the picture, turned into screen colours at once
SLOW_NORMALS = 60000  # points of a free-form face whose normals are asked of the surface itself
_LIVE = []  # the jobs not finished yet


# -- the saved object (module and class names are written into files: never rename) -------------
class SceneProxy:
    """The design's Scene Settings. Saved as "fission180.render.SceneProxy"."""

    def __init__(self, obj):
        obj.Proxy = self
        SceneProxy.ensure(obj)

    @staticmethod
    def ensure(obj):
        bodies.add_prop(obj, "App::PropertyString", PROP, "Fission180")
        bodies.add_prop(obj, "App::PropertyFileIncluded", PICTURE_PROP, "Fission180")

    def onDocumentRestored(self, obj):
        SceneProxy.ensure(obj)

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


def store(doc, create=False):
    """The object holding the design's Scene Settings (None when there is none yet)."""
    if doc is None:
        return None
    for obj in doc.findObjects("App::FeaturePython"):
        if bodies.kind(obj) == STORE_TYPE:
            return obj
    if not create:
        return None
    obj = doc.addObject("App::FeaturePython", "RenderScene")
    SceneProxy(obj)
    bodies.mark(obj, STORE_TYPE)
    bodies.hide_from_timeline(obj)
    obj.Label = "Render Scene"
    try:
        obj.purgeTouched()
    except Exception:
        pass
    return obj


def scene_settings(doc):
    """The design's Scene Settings (render_core.DEFAULTS' keys), the defaults when it has none."""
    obj = store(doc)
    try:
        data = json.loads(getattr(obj, PROP, "") or "{}") if obj is not None else {}
    except ValueError:
        data = {}
    return core.settings(data if isinstance(data, dict) else {})


def picture_file(doc):
    """The file with the design's own surroundings (read_picture made it), or None."""
    obj = store(doc)
    path = getattr(obj, PICTURE_PROP, "") if obj is not None else ""
    return path if path and os.path.isfile(path) else None


def read_picture(path, folder):
    """A person's picture (.hdr, .exr, or one of the ordinary kinds) made ready as surroundings: a file
    in `folder`, for change_scene(picture=...) and Job's "picture". Returns (that file, the setting
    "picture": its name and how it is shown). RenderError says why not."""
    from . import render_light as light

    path = os.path.abspath(os.path.expanduser(str(path or "").strip()))
    kind = os.path.splitext(path)[1].lower()
    try:
        if not os.path.isfile(path):
            raise RenderError(tr('There is no file "{path}".', path=path))
        if kind in (".hdr", ".pic"):
            with open(path, "rb") as handle:
                pixels = light.read_hdr(handle.read())
        elif kind == ".exr":
            pixels = _exr_of_any_kind(path, folder)
        else:
            pixels = _ordinary(path)
        around, show = light.surroundings(pixels, ordinary=kind not in (".hdr", ".pic", ".exr"))
    except RenderError:
        raise
    except images.PictureError as exc:
        raise RenderError(str(exc))
    except OSError as exc:
        raise RenderError(os_files.problem(exc))
    except MemoryError:
        raise RenderError(tr("The picture is too big for this computer's memory."))
    except Exception as exc:  # (damaged in a way nobody thought of: said, not lost in the report)
        raise RenderError(tr("This picture cannot be read ({error}).", error=str(exc)))
    out = os.path.join(folder, "surroundings%d.exr" % (time.time_ns() % 10**12))
    images.write_exr(out, around)
    return out, {"name": os.path.basename(path), "show": show}


def _ordinary(path):
    """An ordinary picture's light (what its screen colors stand for), by Qt."""
    import numpy as np

    from . import render_light as light
    from .compat import QtCore, QtGui

    reader = QtGui.QImageReader(path)
    reader.setAutoTransform(True)  # (a phone's photo lies as it was taken)
    if hasattr(reader, "setAllocationLimit"):
        reader.setAllocationLimit(2048)
    size = reader.size()
    if size.isValid() and max(size.width(), size.height()) > light.READ_WIDTH:
        reader.setScaledSize(size.scaled(light.READ_WIDTH, light.READ_WIDTH, QtCore.Qt.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        raise images.PictureError(tr("This picture cannot be read: {reason}.", reason=(reader.errorString() or tr("unknown kind"))))
    image = image.convertToFormat(QtGui.QImage.Format_RGB888)
    data = np.frombuffer(bytes(image.constBits()), dtype=np.uint8).reshape(image.height(), image.bytesPerLine())
    curve = images.to_linear(np.arange(256) / 255.0).astype(np.float32)
    return curve[data[:, : 3 * image.width()].reshape(image.height(), image.width(), 3)]


def _exr_of_any_kind(path, folder):
    """An OpenEXR picture; what our own reader does not know (another packing, tiles) the renderer
    turns into one it does: it looks at nothing but the picture, all round."""
    from . import render_light as light

    with open(path, "rb") as handle:
        if handle.read(4) != images.EXR_MAGIC:
            raise images.PictureError(tr("The picture is not an OpenEXR (.exr) file."))
    try:
        return images.read_exr(path, light.READ_WIDTH)
    except images.PictureError as exc:
        if program() is None:
            raise images.PictureError(str(exc).replace(tr("The renderer's picture"), tr("The picture")))
    names = ("source.exr", "source.xml", "round.exr")
    source, scene, made = (os.path.join(folder, n) for n in names)
    shutil.copyfile(path, source)
    with open(scene, "w", encoding="utf-8") as handle:
        handle.write(core.all_round("source.exr", 2 * images.ENV_WIDTH))
    command, flags = _politely(core.command(program(), names[1], names[2], 4))  # (no folder: see _run)
    try:
        subprocess.run(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, env=os_files.program_environment(os.environ),
                       creationflags=flags, timeout=120)  # fmt: skip
        seen = images.read_exr(made)[..., :3]
        if abs(seen - (1.0, 0.0, 1.0)).max() < 1e-3:  # (pink: how the renderer shows a picture it cannot read)
            raise images.PictureError("pink")
        return seen
    except (subprocess.TimeoutExpired, OSError, images.PictureError):
        raise images.PictureError(tr("This OpenEXR picture is damaged, or of a kind that is not read here: save it as .hdr."))
    finally:
        for name in (source, scene, made):
            if os.path.isfile(name):
                os.remove(name)


@busy.says(tr("Changing the scene"))
def change_scene(doc, changes, step="Scene Settings", picture=None):  # no-tr
    """Change Scene Settings in one undo step (step None: the caller has one open). picture: the
    file read_picture made, to be kept in the design (changes then has its "picture"). Returns
    them all. RenderError: what is wrong, and nothing is changed."""
    if doc is None:
        raise RenderError(tr("Open a design first."))
    before = scene_settings(doc)
    after = core.changed(before, changes)
    if after["environment"] == core.OWN_PICTURE and picture is None and picture_file(doc) is None:
        raise RenderError(tr("The design has no picture of its own yet: choose one for its surroundings first."))
    if after == before and picture is None:
        return after
    text = json.dumps(after, sort_keys=True)
    if step is not None:
        doc.openTransaction(step)
    try:
        obj = store(doc, create=True)
        if picture is not None:
            SceneProxy.ensure(obj)  # (an object from before there were pictures)
            setattr(obj, PICTURE_PROP, picture)
        setattr(obj, PROP, text)
        obj.purgeTouched()
    except Exception:
        if step is not None:
            doc.abortTransaction()
        raise
    if step is not None:
        doc.commitTransaction()
    return after


# -- the renderer -----------------------------------------------------------------------------------
def user_folder():
    """Where a person can put a renderer (docs/fission180/render.md)."""
    return os.path.join(App.getUserAppDataDir(), "Fission180", FOLDER)


def places():
    """The folders a renderer is looked for in, best first."""
    found = [os.environ.get("FISSION180_RENDERER")]
    try:
        found.append(App.ParamGet(PREFS).GetString("Program", ""))
    except Exception:
        pass
    home = App.getHomePath()
    found += [os.path.join(home, FOLDER), os.path.join(home, "bin", FOLDER)]
    mine = user_folder()
    found.append(mine)
    try:  # (unzipped into a folder that got the zip file's name)
        beside = os.path.dirname(mine)
        for name in sorted(os.listdir(beside)) if os.path.isdir(beside) else []:
            if name.startswith(FOLDER) and name != FOLDER:
                found.append(os.path.join(beside, name))
    except OSError:
        pass
    return [p for p in found if p]


def program():
    """The path of the renderer, or None."""
    found = core.find_program(places(), os.name == "nt")
    return os.path.abspath(found) if found else None  # (it is started in a folder of its own)


def _runnable(path):
    """The renderer may be started (Linux: a folder that was unzipped by a program that knows
    nothing of that right has lost it)."""
    if os.name == "nt" or os.access(path, os.X_OK):
        return
    try:
        os.chmod(path, os.stat(path).st_mode | 0o111)
    except OSError as exc:
        raise RenderError(tr("The renderer {path} may not be started: {error}", path=path, error=os_files.problem(exc)))


def problem():
    """Why no picture can be rendered here (None: it can)."""
    try:
        from . import quest_android

        if quest_android.on_android():
            return (
                tr("Rendering needs a computer: there is no renderer for the headset or a phone. "
                "Open the design on a PC to render it.")
            )
    except Exception:
        pass
    if program() is None:
        return (
            tr("This build of Fission 180 has no renderer yet. One can be unzipped into {user_folder} "
            "(where to get it: docs/fission180/render.md).", user_folder=os.path.dirname(user_folder()))
        )
    try:
        import numpy  # noqa: F401
    except ImportError:
        return tr("Rendering needs numpy, which this Fission 180's Python does not have.")
    return None


# -- the design's view -----------------------------------------------------------------------------
def camera_of_view(view):
    """render_core.Camera of a 3D view."""
    from pivy import coin

    node = view.getCameraNode()
    place = App.Vector(*node.position.getValue().getValue())
    turn = App.Rotation(*[float(c) for c in node.orientation.getValue().getValue()])
    forward, up = turn.multVec(App.Vector(0, 0, -1)), turn.multVec(App.Vector(0, 1, 0))
    if node.isOfType(coin.SoOrthographicCamera.getClassTypeId()):
        kind, extent = "orthographic", float(node.height.getValue())
    else:
        kind, extent = "perspective", float(node.heightAngle.getValue())
    return core.Camera(kind, tuple(place), tuple(forward), tuple(up), extent)


def standard_camera(low, high, view="iso", kind="orthographic", shape=(4, 3)):
    """A camera that shows the whole box from one of the standard views, or from (direction, up);
    no window needed."""
    from .ai import render_core as views

    if isinstance(view, str):
        if view not in views.VIEWS:
            raise RenderError(tr("There is no view called {view}: {names}.", view=view, names=", ".join(views.VIEW_NAMES)))
        view = views.VIEWS[view]
    away, up = view
    low, high = App.Vector(*low), App.Vector(*high)
    middle, size = (low + high) * 0.5, max(1e-6, (high - low).Length)
    away = App.Vector(*away).normalize()
    # what the box measures across the picture, with a little room round it
    eye = core.Camera("orthographic", tuple(middle), tuple(away * -1), up, 1.0)
    corners = [(x, y, z) for x in (low.x, high.x) for y in (low.y, high.y) for z in (low.z, high.z)]
    flat = eye.project(corners, 2, 2) - 1.0
    wide, tall = (abs(flat[:, i]).max() for i in (0, 1))  # (halves, in mm: extent 1, 2 x 2 px)
    short = min(shape)
    extent = max(1e-6, core.FIT * max(wide * short / shape[0], tall * short / shape[1]))
    if kind == "perspective":
        angle = core.field_of_view(50.0)
        distance = extent / 2.0 / math.tan(angle / 2.0) + size / 2.0
        return core.Camera(kind, tuple(middle + away * distance), tuple(away * -1), up, angle)
    return core.Camera(kind, tuple(middle + away * size), tuple(away * -1), up, extent)


# -- the design's bodies ----------------------------------------------------------------------------
def visible(doc, without=()):
    """What the picture shows: every body on the screen (solids, surfaces, mesh bodies), but those
    named in `without`."""
    from . import mesh

    found = []
    for body in bodies.present_bodies(doc):
        try:
            if bodies.on_screen(body) and has_faces(body.Shape):
                found.append(body)
        except Exception:
            continue
    try:
        found += mesh.exportable(doc)
    except Exception as exc:
        warn("render: mesh bodies left out (%s)" % exc)
    return [body for body in found if body.Name not in without]


def has_faces(shape):
    """bool(shape.Faces), without making an object of every face (a tenth of a second for an assembly)."""
    return not shape.isNull() and shape.countSubElements("Face") > 0


def shown_decals(doc):
    """The decals (INSERT > Decal) the picture shows, with the bodies they lie on."""
    from . import decal

    found = []
    for obj in decal.decals(doc):
        try:
            if decal._shown(obj) and obj.MeshTriangles and bodies.alive(obj.Body):
                found.append(obj)
        except Exception:
            continue
    return found


def _is_mesh(body):
    return body.TypeId.startswith("Mesh::")


def box_of(found):
    """(low, high) corners of what `found` bodies fill in the design, or None."""
    box = None
    for body in found:
        try:
            if _is_mesh(body):
                from . import mesh

                here = mesh.global_mesh(body).BoundBox
            else:
                here = bodies.global_box(body)
        except Exception:
            continue
        if here is None or not here.isValid():
            continue
        if box is None:
            box = App.BoundBox(here)
        else:
            box.add(here)
    if box is None:
        return None
    return (box.XMin, box.YMin, box.ZMin), (box.XMax, box.YMax, box.ZMax)


def _step_of(body):
    """The step that gives the body its shape now."""
    tip = getattr(body, "Tip", None)
    try:
        if tip is not None and has_faces(tip.Shape):
            return tip
    except Exception:
        pass
    return None


def looks_of(body, step, faces):
    """(the look of the whole body, [look or None per face] or None): what the 3D view draws
    it with, asked of the design, not of the view."""
    if _is_mesh(body):
        look = appearance.mesh_look(body)
        if look is not None:  # (as shiny or clear as it is, not only its colour)
            return look, None
        try:
            vobj = body.ViewObject
            # (what Opacity Control does to it is said by _opacity)
            clear = 0.0 if _opacity(body) < 1.0 else float(vobj.Transparency or 0) / 100.0
            return appearance.custom(tuple(vobj.ShapeColor[:3]), 0.3, clear), None
        except Exception:
            return appearance.custom((0.8, 0.8, 0.8), 0.3, 0.0), None
    data = appearance.get(body)
    whole = data.get("body") or data.get("material") or appearance.default_look(body.Document)
    per_face = None
    if data["faces"] and step is not None:
        from . import appearance_faces

        try:
            per_face = appearance_faces.looks(body, data["faces"]).get(step.Name)
        except Exception as exc:
            warn("render: the appearances of the faces of %s: %s" % (body.Label, exc))
        if per_face is not None and (len(per_face) != faces or not any(per_face)):
            per_face = None
    if step is not None and not data.get("body"):  # (a circuit board and its parts have colours of their own)
        from . import electronics_board3d

        own = electronics_board3d.face_looks(step, faces)
        if own:
            per_face = [mine or its for mine, its in zip(per_face or [None] * faces, own)]
    return whole, per_face


def _opacity(body):
    """How much of the body Opacity Control lets show (1: all of it)."""
    clear = appearance._see_through(body)
    return 1.0 if clear is None else 1.0 - clear


# -- triangles ------------------------------------------------------------------------------------------
_MADE = []  # [(shape, tolerance, angle, its triangles)], the last used at the end
MOST_MADE = 2000000  # triangles kept in all
_READY = {}  # render_ahead.Ahead's id -> the same rows, made by the program beside this one for a picture under way


def _known(shape, tolerance, angle, rows):
    """The number of the row with this shape's triangles, None: there is none."""
    for number, (had, fine, turn, _made) in enumerate(rows):
        if turn == angle and 0.4 * tolerance <= fine <= 1.001 * tolerance and had.isEqual(shape):
            return number
    return None


def is_tessellated(shape, tolerance, angle=10.0):
    """True when tessellated() has the shape's triangles already."""
    return any(_known(shape, tolerance, angle, rows) is not None for rows in [_MADE, *_READY.values()])


def shape_to_read(body):
    """The shape whose triangles the picture of a body is made of (None: a mesh body, a decal, nothing)."""
    from . import decal

    if _is_mesh(body) or decal.is_decal(body) or not bodies.alive(body):
        return None
    step = _step_of(body)
    shape = step.Shape if step is not None else bodies.global_shape(body)
    return shape if has_faces(shape) else None


def tessellated(shape, tolerance, angle=10.0):
    """_tessellated, kept for the next time the same shape is asked for (another color, the next
    picture): a bolt with a modeled thread takes seconds, in which the window stands still."""
    tolerance = float(tolerance)
    number = _known(shape, tolerance, angle, _MADE)
    if number is not None:
        row = _MADE.pop(number)
        _MADE.append(row)
        return row[3]
    row = None
    for rows in _READY.values():
        number = _known(shape, tolerance, angle, rows)
        if number is not None:
            row = rows[number]
            break
    made = row[3] if row is not None else _tessellated(shape, tolerance, angle)
    _MADE.append(row or (shape, tolerance, angle, made))
    while len(_MADE) > 1 and sum(len(face[1]) for row in _MADE for face in row[3]) > MOST_MADE:
        _MADE.pop(0)
    while len(_MADE) > 600:
        _MADE.pop(0)
    return made


def _tessellated(shape, tolerance, angle):
    """[(points, triangles, normals)] per face of a shape, as numpy arrays in the shape's own
    coordinates: the triangles no further than `tolerance` (mm) from the surface and turning
    at most `angle` degrees from one to the next, wound to look outward; the normals are the
    surface's own, so a cylinder is round however few triangles it has."""
    import MeshPart
    import numpy as np

    copy = shape.copy()  # (the triangles stay with a shape: not with the design's)
    MeshPart.meshFromShape(
        Shape=copy,
        LinearDeflection=float(tolerance),
        AngularDeflection=math.radians(angle),
        Relative=False,
    )
    out = []
    for face in copy.Faces:
        points, triangles = face.tessellate(float(tolerance))
        points = np.array([(p.x, p.y, p.z) for p in points], dtype=np.float64).reshape(-1, 3)
        triangles = np.array(triangles, dtype=np.int64).reshape(-1, 3)
        if not len(triangles):
            out.append((points, triangles, points))
            continue
        out.append(_outward(face, points, triangles))
    return out


def _outward(face, points, triangles):
    import numpy as np

    a, b, c = (points[triangles[:, i]] for i in range(3))
    cross = np.cross(b - a, c - a)
    normals = _normals(face, points)
    if normals is None:  # the mean of the triangles round each point
        normals = np.zeros_like(points)
        for i in range(3):
            np.add.at(normals, triangles[:, i], cross)
    size = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = np.where(size > 1e-12, normals / np.maximum(size, 1e-300), (0.0, 0.0, 1.0))
    # which side is out: the face's own direction at a point inside it says it
    try:
        point, out = appearance._probe(face)
        near = int(np.argmin(((points - (point.x, point.y, point.z)) ** 2).sum(axis=1)))
        flip = float(normals[near] @ (out.x, out.y, out.z)) < 0.0
    except Exception:
        flip = face.Orientation == "Reversed"
    if flip:
        normals = -normals
    side = np.einsum("ij,ij->i", cross, normals[triangles].sum(axis=1))
    triangles = np.where((side < 0.0)[:, None], triangles[:, ::-1], triangles)
    return points, triangles, normals


def _normals(face, points):
    """The surface's own direction at each point (either side), or None: not known."""
    import numpy as np

    surface = face.Surface
    kind = surface.TypeId
    try:
        if kind == "Part::GeomPlane":
            return np.tile(np.array(tuple(surface.Axis)), (len(points), 1))
        if kind == "Part::GeomSphere":
            return points - np.array(tuple(surface.Center))
        if kind in ("Part::GeomCylinder", "Part::GeomCone", "Part::GeomToroid"):
            axis = np.array(tuple(surface.Axis))
            away = points - np.array(tuple(surface.Center))
            along = away @ axis
            radial = away - along[:, None] * axis
            if kind == "Part::GeomCylinder":
                return radial
            size = np.linalg.norm(radial, axis=1, keepdims=True)
            if (size < 1e-9).any() and kind == "Part::GeomCone":
                return None  # (a cone's tip has no direction: the triangles' mean)
            unit = radial / np.maximum(size, 1e-300)
            if kind == "Part::GeomToroid":
                return away - unit * float(surface.MajorRadius)
            angle = float(surface.SemiAngle)
            return unit * math.cos(angle) - axis * math.sin(angle)
        if len(points) > SLOW_NORMALS:
            return None
        # (asked of the surface: the face answers the same 50 times slower)
        nodes = face.getUVNodes()
        known = {}
        at = np.array([tuple(surface.value(u, v)) for u, v in nodes], dtype=np.float64)
        for index, key in enumerate(map(tuple, np.round(at, 5).tolist())):
            known[key] = index
        found = np.array([known.get(key, -1) for key in map(tuple, np.round(points, 5).tolist())])
        for index in np.flatnonzero(found < 0):
            # a point of an edge lies on the edge's own curve, a hair beside the surface: the nearest
            # (to look for its place on the surface took 5 thousandths of a second for each)
            apart = ((at - points[index]) ** 2).sum(axis=1)
            nearest = int(apart.argmin())
            found[index] = nearest if apart[nearest] < 1e-6 else -1
        out = np.empty_like(points)
        for index, node in enumerate(found.tolist()):
            uv = nodes[node] if node >= 0 else surface.parameter(App.Vector(*points[index]))
            out[index] = tuple(surface.normal(*uv))
        return out
    except Exception:
        return None  # (a pole, a surface that cannot say: the triangles' mean)


def _uvs(shape, look, mapped, old, points, triangles, of_face, normals):
    """Where the look's pattern lands on each corner (3 per triangle), as the 3D view lays it
    (appearance_draw.mapped). Where the view blends two projections (a fillet, a free-form
    face) each triangle takes the stronger one."""
    import numpy as np

    from . import appearance_draw as draw

    group = {
        "texture": look["texture"],
        "scale": appearance._field(look, "scale"),
        "rotation": appearance._field(look, "rotation"),
        "faces": None,
        "map": mapped,
        "legacy": bool(old),
    }
    counts = np.bincount(of_face, minlength=len(shape.Faces))
    corners = np.concatenate([triangles, np.full((len(triangles), 1), -1)], axis=1).ravel()
    display = (list(map(tuple, points.tolist())), corners.tolist(), counts.tolist())
    layers = draw.mapped(
        group,
        display,
        draw._face_kinds(shape),
        draw.body_box(shape),
        list(map(tuple, normals.tolist())),
        draw._whole_rounds(shape),
    )
    out = np.zeros((len(triangles), 3, 2))
    best = np.full(len(triangles), -1.0)
    # each layer names its triangles by their points: found again by their order
    where = {}
    for number, tri in enumerate(triangles.tolist()):
        where.setdefault(tuple(display[0][i] for i in tri), []).append(number)
    for layer in layers:
        alphas = layer["alphas"]
        for t in range(layer["triangles"]):
            weight = sum(alphas[3 * t : 3 * t + 3]) if alphas is not None else 3.0
            for number in where.get(tuple(layer["points"][3 * t : 3 * t + 3]), ()):
                if weight > best[number]:
                    best[number] = weight
                    out[number] = layer["uvs"][3 * t : 3 * t + 3]
    return out.reshape(-1, 2)


def plain_threads(found):
    """The bodies of `found` with a thread that is only noted on them, not cut (Modeled off): the 3D
    view draws dashes there, the picture shows a smooth surface."""
    from . import thread

    names = []
    for body in found:
        try:
            steps = [] if _is_mesh(body) else body.Group
            for step in steps:
                if thread.is_thread(step) and not step.Modeled and not bodies.is_suppressed(step):
                    names.append(body.Label)
                    break
        except Exception:
            continue
    return names


def shown_cuts(doc):
    """The Section Analyses the 3D view shows: [(a point of the plane, the direction that is cut
    away, the cut faces' own color or None: the body's, the cut's placement)]."""
    if not App.GuiUp:
        return []
    from . import section, section_ui

    found = []
    try:
        for one in section_ui.visible_sections(doc):
            place = one.CutPlacement
            color = tuple(one.CustomColor)[:3] if one.SectionColor == "Custom" else None
            found.append((tuple(place.Base), tuple(section.normal_of(place)), color, App.Placement(place)))
    except Exception as exc:
        warn("render: the section analysis is left out (%s)" % exc)
    return found


class Cut_:
    """What a thing of the picture needs to be cut by the Section Analyses that show."""

    cuts = ()
    caps = ()  # [(points, triangles, normals, look, None, the number of its cut)]

    def cut(self):
        """The pieces without what is cut away, and the cut faces (once; no FreeCAD in it)."""
        cuts, self.cuts = self.cuts, ()
        if not cuts:
            return self.pieces
        pieces = [(piece, None) for piece in self.pieces]
        pieces += [(cap[:5], cap[5]) for cap in self.caps]
        self.pieces = []
        for (points, triangles, normals, look, uvs), own in pieces:
            for number, (base, away, _color, _place) in enumerate(cuts):
                if number != own:
                    points, triangles, normals, uvs = core.clipped(
                        points, triangles, normals, uvs, base, away
                    )
            if len(triangles):
                self.pieces.append((points, triangles, normals, look, uvs))
        return self.pieces


class Part_(Cut_):
    """One body made ready: [(points, triangles, normals, look, uvs or None)] in design
    coordinates, one per look on it. cuts: shown_cuts."""

    def __init__(self, body, tolerance, cuts=()):
        self.label = body.Label
        self.pieces = []
        self.cuts, self.caps = tuple(cuts), []
        self.smooth = True
        self.opacity = _opacity(body)
        self.map_scale = 100.0  # (Texture Map Controls' Scale, for how deep a pattern is)
        if _is_mesh(body):
            self._mesh(body)
        else:
            self._brep(body, tolerance)
            self._print(body)
        for number, one in enumerate(self.cuts):
            self._cap(body, number, one, tolerance)
        self.triangles = sum(len(p[1]) for p in self.pieces) + sum(len(c[1]) for c in self.caps)

    def _print(self, body):
        """What is printed on a circuit board (its copper, pads and names): a picture on each side."""
        import numpy as np

        from . import electronics_board3d_look as look3d

        try:
            matrix = np.array(body.getGlobalPlacement().toMatrix().A).reshape(4, 4)
            for one in look3d.pictures_of(body):
                points = np.array(one["points"], dtype=np.float64) @ matrix[:3, :3].T + matrix[:3, 3]
                normals = np.tile(np.array(one["normal"], dtype=np.float64) @ matrix[:3, :3].T, (len(points), 1))
                triangles, uvs = np.array(one["triangles"], dtype=np.int64), np.array(one["uvs"], dtype=np.float64)
                self.pieces.append((points, triangles, normals, {"decal": one["file"], "opacity": self.opacity}, uvs))
        except Exception as exc:
            warn("render: the print on %s is left out (%s)" % (body.Label, exc))

    def _cap(self, body, number, one, tolerance):
        """The faces where a Section Analysis goes through the body, in the body's color."""
        import numpy as np

        from . import section, section_mesh

        _base, away, color, place = one
        try:
            shape = section_mesh.of(body) if _is_mesh(body) else bodies.global_shape(body)
            faces = section.cap_faces(shape, place)
        except Exception as exc:
            warn("render: the cut of %s: %s" % (body.Label, exc))
            return
        look = appearance.custom(color, 0.2, 0.0) if color else dict(looks_of(body, None, 0)[0], texture=None)
        for face in faces:
            points, triangles = face.tessellate(float(tolerance))
            if not triangles:
                continue
            points = np.array([tuple(p) for p in points], dtype=np.float64)
            triangles = np.array(triangles, dtype=np.int64).reshape(-1, 3)
            a, b, c = (points[triangles[:, i]] for i in range(3))
            wrong = np.cross(b - a, c - a) @ np.array(away) < 0.0
            triangles = np.where(wrong[:, None], triangles[:, ::-1], triangles)
            normals = np.tile(np.array(away, dtype=np.float64), (len(points), 1))
            self.caps.append((points, triangles, normals, look, None, number))

    def pattern_scale(self, look):
        """How many times its natural size the look's pattern is laid on this body."""
        from . import appearance_mapping as mapping

        return mapping.repeat_mm(1.0, appearance._field(look, "scale"), self.map_scale)

    def _mesh(self, body):
        import numpy as np

        from . import mesh

        whole, _faces = looks_of(body, None, 0)
        points, facets = mesh._arrays(mesh.global_mesh(body))
        points, facets = np.asarray(points, dtype=np.float64), np.asarray(facets, dtype=np.int64)
        self.pieces.append((points, facets, None, whole, None))
        self.smooth = False  # (its normals are worked out by smoothed(), off the window's thread)

    def smoothed(self):
        """The pieces, a mesh body's with its normals (they need the most time)."""
        if not self.smooth:
            self.pieces = [
                core.corner_normals(points, facets) + (look, uvs)
                for points, facets, _none, look, uvs in self.pieces
            ]
            self.smooth = True
        return self.cut()

    def _brep(self, body, tolerance):
        import numpy as np

        from . import appearance_mapping as mapping

        step = _step_of(body)
        shape = step.Shape if step is not None else body.Shape
        placement = body.getGlobalPlacement() if step is not None else App.Placement()
        if step is None:
            shape = bodies.global_shape(body)
        data = appearance.get(body)
        self.map_scale = mapping.with_defaults(data.get("map"))["scale"]
        whole, per_face = looks_of(body, step, len(shape.Faces))
        faces = tessellated(shape, tolerance)
        groups, order = {}, []
        for index in range(len(faces)):
            look = (per_face[index] if per_face else None) or whole
            key = json.dumps(look, sort_keys=True)
            if key not in groups:
                groups[key] = (look, [])
                order.append(key)
            groups[key][1].append(index)
        matrix = np.array(placement.toMatrix().A).reshape(4, 4)
        for key in order:
            look, members = groups[key]
            points, triangles, normals, of_face, base = [], [], [], [], 0
            for index in members:
                p, t, n = faces[index]
                points.append(p)
                triangles.append(t + base)
                normals.append(n)
                of_face.append(np.full(len(t), index, dtype=np.int64))
                base += len(p)
            points, triangles = np.concatenate(points), np.concatenate(triangles)
            normals, of_face = np.concatenate(normals), np.concatenate(of_face)
            if not len(triangles):
                continue
            uvs = None
            if look.get("texture"):
                try:
                    uvs = _uvs(
                        shape, look, data.get("map"), appearance.legacy(data),
                        points, triangles, of_face, normals,
                    )
                except Exception as exc:
                    warn("render: the pattern on %s is left out (%s)" % (body.Label, exc))
                    look = dict(look, texture=None)
            points = points @ matrix[:3, :3].T + matrix[:3, 3]
            normals = normals @ matrix[:3, :3].T
            self.pieces.append((points, triangles, normals, look, uvs))


class Decal_(Cut_):
    """One decal made ready, like Part_: its picture on its body and on the body's copies."""

    smooth = True
    opacity = 1.0  # (how solid the decal is stands in its look)

    def __init__(self, obj, tolerance, cuts=()):
        import numpy as np

        from . import components, decal

        self.cuts = tuple(cuts)

        self.label, self.pieces = obj.Label, []
        points = np.array([tuple(p) for p in obj.MeshPoints], dtype=np.float64)
        normals = np.array([tuple(n) for n in obj.MeshNormals], dtype=np.float64)
        triangles = np.array(obj.MeshTriangles, dtype=np.int64).reshape(-1, 3)
        uvs = np.array([(p.x, p.y) for p in obj.MeshUV], dtype=np.float64)[triangles].reshape(-1, 2)
        if obj.Surface != "Plane" or obj.ChainFaces:  # (above the body's triangles, wherever
            points = points + normals * tolerance  # they lie a little off the round face)
        look = {"decal": obj.ImageFile, "opacity": max(0, min(100, int(obj.Opacity))) / 100.0}
        own = components.container_of(obj)
        start = own.getGlobalPlacement() if own is not None else App.Placement()
        places = [decal.drawn_place(obj)] if bodies.on_screen(obj.Body) else []
        for place in places + decal.copy_places(obj):
            matrix = np.array(start.multiply(place).toMatrix().A).reshape(4, 4)
            turned = normals @ matrix[:3, :3].T
            self.pieces.append(
                (points @ matrix[:3, :3].T + matrix[:3, 3], triangles, turned, look, uvs)
            )
        self.triangles = len(triangles) * len(self.pieces)

    def smoothed(self):
        return self.cut()


_SKIES = {}  # environment -> its light, not turned (the last few: making one takes a second)


def light_around(scene, picture=None):
    """The light around the design as the Scene Settings say, turned (not yet its brightness).
    picture: the file of the design's own surroundings."""
    key = scene["environment"]
    if key == core.OWN_PICTURE:
        if picture is None or not os.path.isfile(picture):
            raise RenderError(tr("The picture of the design's surroundings is gone: choose one in Scene Settings."))
        facts = os.stat(picture)
        key = (picture, facts.st_mtime_ns, facts.st_size)
    light = _SKIES.get(key)
    if light is None:
        if isinstance(key, tuple):
            light = images.read_exr(picture)[..., :3]
        else:
            light = images.environment(key)
        while len(_SKIES) >= 3:
            _SKIES.pop(next(iter(_SKIES)))
        _SKIES[key] = light
    return images.turned(light, scene["rotation"])


# -- one picture ----------------------------------------------------------------------------------------
STAGES = ("model", "scene", "render", "picture")


def default_path(doc):
    """Where a picture of the design is proposed to go: beside it, a name not used yet."""
    folder = ""
    try:
        folder = os.path.dirname(doc.FileName) if doc.FileName else ""
    except Exception:
        pass
    if not folder or not os.path.isdir(folder):
        folder = os.path.expanduser("~")
    name = "".join(c if c.isalnum() or c in " -_." else "_" for c in doc.Label).strip() or "Design"
    path = os.path.join(folder, os_files.usable(name) + ".png")
    return os_files.free_name(path) if os.path.exists(path) else path


JPEGS = (".jpg", ".jpeg")
OTHER_KINDS = (".bmp", ".exr", ".gif", ".hdr", ".pdf", ".svg", ".tga", ".tif", ".tiff", ".webp")


def with_ending(path):
    """The path with the ending of a kind of picture that can be saved: .png when it has none ("Arm
    v1.2" has none). RenderError: it ends like a picture of a kind that is not written here."""
    ending = os.path.splitext(path)[1].lower()
    if ending in OTHER_KINDS:
        raise RenderError(tr("A picture is saved as PNG or JPEG, not as {ending}: end the name in .png or .jpg.", ending=ending))
    return path if ending == ".png" or ending in JPEGS else path + ".png"


def picture_bytes(pixels, path):
    """The file for these pixels, of the kind the path's ending says."""
    if os.path.splitext(path)[1].lower() not in JPEGS:
        return images.png_bytes(pixels)
    from .compat import QtCore, QtGui

    height, width = pixels.shape[:2]
    rows = pixels[..., :3].tobytes()
    image = QtGui.QImage(rows, width, height, 3 * width, QtGui.QImage.Format_RGB888)
    data = QtCore.QByteArray()
    buffer = QtCore.QBuffer(data)
    buffer.open(QtCore.QIODevice.WriteOnly)
    if not image.save(buffer, "JPEG", 95):
        raise RenderError(tr("The JPEG picture could not be made: save it as .png."))
    return bytes(data.data())


def checked_path(path):
    path = str(path or "").strip()
    if not path:
        raise RenderError(tr("Say where to save the picture."))
    path = with_ending(os.path.abspath(os.path.expanduser(path)))
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        raise RenderError(tr('The folder "{folder}" does not exist.', folder=folder))
    if not os.access(folder, os.W_OK):
        raise RenderError(tr('The folder "{folder}" cannot be written to.', folder=folder))
    return path


def _words(exc):
    """What to tell a person about a file that could not be written."""
    if getattr(exc, "errno", None) == errno.ENOSPC:
        return tr("There is no space left on the disk.")
    if isinstance(exc, PermissionError) and not os.path.isfile(str(getattr(exc, "filename", ""))):
        return tr("Your computer does not let Fission 180 write there.")
    return os_files.problem(exc)


def _try_place(path):
    """Refuse now, not after minutes of rendering, a place where the picture cannot be saved: a
    folder that may not be written to (Windows tells only when it is tried), a picture of
    this name that another program holds open."""
    part = path + ".part"
    try:
        if os.path.exists(path):
            with open(path, "r+b"):
                pass
        with open(part, "wb"):
            pass
        os.remove(part)
    except OSError as exc:
        if isinstance(exc, PermissionError) and os.path.isfile(path):
            raise RenderError(os_files.held_text(path))
        raise RenderError(
            tr('No picture can be saved in the folder "{folder}": {error}', folder=os.path.dirname(path), error=_words(exc))
        )


def _room_for(folder, size):
    """Refuse a picture whose light (16 bytes a pixel, packed to 70 % or less) does not fit on the
    disk with the temporary files: the renderer writes half a file then and says nothing."""
    need = 0.7 * 16.0 * size[0] * size[1] + 2e6
    try:
        free = shutil.disk_usage(folder).free
    except OSError:
        return
    if free < need:
        raise RenderError(
            tr('There is too little space on the disk for the temporary files of this picture ({free} MB '
            'free, about {needed} MB needed in "{folder}"). Make space, or make the picture smaller.', free="%d" % (free // 1000000,), needed="%d" % (need // 1000000 + 1,), folder=folder)
        )


LEFT_BEHIND = 2 * 86400.0  # seconds: a temporary folder this old belongs to no running program
TEMPORARY = "fission180-render-"


def _sweep():
    """Temporary folders of a Fission 180 that ended without ending its pictures (a crash, the power):
    up to a gigabyte each, and nobody else deletes them."""
    top = tempfile.gettempdir()
    try:
        for name in os.listdir(top):
            path = os.path.join(top, name)
            if name.startswith(TEMPORARY) and time.time() - os.path.getmtime(path) > LEFT_BEHIND:
                os_files.drop_folder(path)
    except OSError:
        pass


def being_made(path):
    """True while a picture of this name is being made. One that was stopped a moment ago (let_go) is waited
    for first, until its renderer has ended: Stop and then OK again is the same name."""
    for job in list(_LIVE):
        if os.path.normcase(job.path or "") == os.path.normcase(path):
            if not job.finished:
                return True
            job.wait(10.0)
            if job in _LIVE:
                return True
    return False


class Job:
    """One picture. Make it, then call poll() (a timer, or wait()) until `finished`.

    options: "path" (a .png or .jpg), "width", "height", "quality", "transparent" (leave the
    background open), "camera" (render_core.Camera; needed), "scene" (Scene Settings to use
    instead of the design's), "picture" (the file of its own surroundings, default: the
    design's), "denoise", "fit" (a number: the camera, one of the standard views,
    is moved until what the picture shows fills it and stands in its middle, then that many
    times closer).
    A preview (the Scene Settings dialog's little picture): "preview" True, no path; its pixels
    are in `pixels` when it is done. "parts": the bodies as an earlier job read them (its
    `parts`), so that they are read once. "without": names of bodies that are left out."""

    STOPPED = tr("Stopped: no picture was saved.")

    def __init__(self, doc, options):
        if doc is None:
            raise RenderError(tr("Open a design first."))
        reason = problem()
        if reason is not None:
            raise RenderError(reason)
        self.doc_name, self.made_of = doc.Name, doc
        self.program = program()
        _runnable(self.program)
        self.preview = bool(options.get("preview"))
        self.path = None if self.preview else checked_path(options.get("path"))
        self.pixels = None
        self.triangles = 0
        self.size = core.picture_size(options.get("width", 1280), options.get("height", 720))
        self.quality = "preview" if self.preview else options.get("quality") or "standard"
        core.samples(self.quality)
        if self.path:
            if being_made(self.path):
                raise RenderError(tr("A picture with this name is being made now: choose another name."))
            _try_place(self.path)
        self.transparent = bool(options.get("transparent"))
        if self.transparent and self.path and os.path.splitext(self.path)[1].lower() in JPEGS:
            raise RenderError(tr("A JPEG picture cannot have a transparent background: end the name in .png."))
        self.denoise = bool(options.get("denoise", True))
        self.scene = core.settings(options.get("scene") or scene_settings(doc))
        without = options.get("without") or ()
        self.surroundings = options.get("picture") or picture_file(doc)
        self.waiting = visible(doc, without)
        box = box_of(self.waiting)
        if box is None:
            raise RenderError(tr("There is nothing to render: no body of the design is visible."))
        self.waiting += [d for d in shown_decals(doc) if d.Body.Name not in without]
        self.cuts = shown_cuts(doc)
        self.made = core.Scene(*box)
        view = options.get("camera")
        if view is None:
            raise RenderError(tr("Say where the picture is taken from."))
        self.camera = view.changed(
            self.scene["camera"], self.scene["focal_length"], self.made.middle, box, self.size
        )
        self.fit = options.get("fit")
        self.tolerance = self._tolerance()
        self.parts = list(options.get("parts") or [])
        if self.parts:
            self.waiting = []
        self.total = len(self.waiting)
        self.state, self.stage, self.message = "running", "model", tr("Reading the design")
        self.started = time.time()
        self.timings = {}
        self.error = None
        self.result = None
        self.finished = False
        self.done = 0.0  # of the renderer's part
        self._cancel = False
        self._process = None
        self._thread = None
        self._leaving = None  # (let_go: the thread that tidies up after a stopped one)
        self._ahead = None  # (render_ahead: a big design's triangles, made without the window standing still)
        self._failure = None
        self._sky = None  # the light around the design, for the background
        self._output = ""
        self.note = ""  # what else the person has to know about a finished picture
        _sweep()
        _room_for(tempfile.gettempdir(), self.size)
        try:
            self.folder = tempfile.mkdtemp(prefix=TEMPORARY)
        except OSError as exc:
            raise RenderError(tr("The picture's temporary files cannot be written: {error}", error=_words(exc)))
        _LIVE.append(self)

    def _tolerance(self):
        """How far a triangle may be from the true surface: a third of a pixel, but never so
        fine that the design becomes millions of triangles by itself."""
        pixel = self.camera.seen(self.made.middle) / float(min(self.size))
        return max(self.made.reach / 20000.0, min(self.made.reach / 100.0, 0.35 * pixel))

    # -- from outside
    def cancel(self):
        """Stop as soon as possible; poll() then ends the job."""
        self._cancel = True
        process = self._process
        if process is not None:
            try:
                process.kill()
            except Exception:
                pass

    @property
    def progress(self):
        """0..1 of the whole."""
        if self.finished:
            return 1.0 if self.state == "done" else 0.0
        if self.stage == "model":
            ahead = self._ahead.share if self._ahead is not None else 0.0
            return 0.08 * max(ahead, 1.0 - len(self.waiting) / float(max(1, self.total)))
        return {"scene": 0.08, "render": 0.1 + 0.87 * self.done, "picture": 0.98}[self.stage]

    @property
    def elapsed(self):
        return time.time() - self.started

    def wait(self, timeout=None, tick=None):
        """poll() until it is finished; returns its state. tick(job): called between."""
        while not self.poll():
            if timeout is not None and self.elapsed > timeout:
                self.cancel()
            if tick is not None:
                tick(self)
            if self.stage != "model" or self.elsewhere:
                time.sleep(0.03)
        if self._leaving is not None:  # (let_go: until its folder is gone too)
            self._leaving.join(10.0)
        return self.state

    @property
    def elsewhere(self):
        """The bodies are being read by another program: poll() has nothing to do meanwhile."""
        return self._ahead is not None and self._ahead.elsewhere

    def let_go(self):
        """Stopped, and nobody waits for it: it is finished at once; a thread that still writes a big scene
        ends in its own time, and its folder goes then. (The window waited for it, up to ten seconds.)"""
        self.cancel()
        if self.finished:
            return
        thread, self._thread = self._thread, None
        if thread is None or not thread.is_alive():
            self._end("cancelled", self.STOPPED)
            return
        self.finished = True
        self.state = "cancelled"
        self.message = self.error = self.STOPPED

        def ended():
            thread.join()
            self._end("cancelled", self.STOPPED)

        self._leaving = threading.Thread(target=ended, name="Fission 180 render, stopped", daemon=True)  # no-tr
        self._leaving.start()

    def poll(self):
        """One turn of work on the caller's thread; True when the job is finished."""
        if self.finished:
            return True
        try:
            if self._thread is not None:
                if self._thread.is_alive():
                    return False
                self._thread.join()
                self._thread = None
                if self._failure is not None and not self._cancel:
                    raise self._failure
                return self._next()
            if self._cancel:
                return self._end("cancelled", self.STOPPED)
            if App.listDocuments().get(self.doc_name) is not self.made_of:
                return self._end("cancelled", tr("The design was closed: no picture was saved."))
            if self.waiting:
                if self._reads_ahead():
                    return False
                self._read(self.waiting.pop(0))
                return False
            if self._ahead is not None:
                self._ahead.close()  # (all of it was taken)
            return self._start("scene", self._write_scene, tr("Preparing the scene"))
        except RenderError as exc:
            return self._end("failed", str(exc))
        except OSError as exc:
            return self._end("failed", _words(exc))
        except Exception as exc:
            return self._end("failed", tr("The picture could not be made ({error}).", error=str(exc)))

    # -- its stages
    def _reads_ahead(self):
        """True while another program makes the triangles of a big design."""
        if self._ahead is None:
            from . import render_ahead

            self._ahead = render_ahead.Ahead(self.waiting, self.tolerance)
        if not self._ahead.busy():
            return False
        self.message = trn("Reading {n} bodies", "Reading {n} bodies", self.total)
        return True

    def _read(self, body):
        t = time.time()
        if bodies.alive(body):
            from . import decal

            self.message = tr("Reading {body}", body=body.Label)
            part = (Decal_ if decal.is_decal(body) else Part_)(body, self.tolerance, self.cuts)
            self.parts.append(part)
            if sum(p.triangles for p in self.parts) > MAX_TRIANGLES:
                raise RenderError(
                    tr("The visible bodies have more than {count} million triangles: hide some, or reduce "
                    "the mesh bodies (MESH > Reduce).", count="%d" % ((MAX_TRIANGLES // 1000000,)))
                )
        self.timings["model"] = self.timings.get("model", 0.0) + time.time() - t

    def _start(self, stage, work, message):
        self.stage, self.message, self._failure = stage, message, None
        began = time.time()

        def run():
            try:
                work()
            except Exception as exc:
                self._failure = exc
            finally:
                self.timings[stage] = time.time() - began

        self._thread = threading.Thread(target=run, name="Fission 180 render", daemon=True)  # no-tr
        self._thread.start()
        return False

    def _next(self):
        if self._cancel:
            return self._end("cancelled", self.STOPPED)
        if self.stage == "scene":
            return self._start("render", self._run, tr("Rendering"))
        if self.stage == "render":
            return self._start("picture", self._develop, tr("Saving the picture"))
        return self._end("done", tr("Done") if self.preview else self.note or tr("Saved {path}", path=self.path))

    def _file(self, name):
        return os.path.join(self.folder, name)

    @busy.says(tr("Getting the design ready to render"))
    def _write_scene(self):
        if not self._fill():
            return
        if self.fit:
            self._fit_camera(float(self.fit))
        sky = light_around(self.scene, self.surroundings)
        images.write_exr(self._file("environment.exr"), sky)
        self._sky = sky * core.shown_light(self.scene)
        if self._cancel:
            return
        text = self.made.text(
            self.camera,
            self.size,
            self.scene,
            self.quality,
            open_background=True,
            denoise=self.denoise,
        )
        with open(self._file("scene.xml"), "w", encoding="utf-8") as handle:
            handle.write(text)
        self.triangles = self.made.triangles
        self.made.meshes = []  # (the memory is the renderer's now)
        if not self.preview:
            self.parts = []

    def _fill(self):
        """The bodies and their looks into the scene (their pictures into the folder); False:
        stopped meanwhile."""
        names = {}
        for part in self.parts:
            for points, triangles, normals, look, uvs in part.smoothed():
                key = json.dumps([look, part.opacity], sort_keys=True)
                if key not in names:
                    names[key] = "look%d" % len(names)
                    if "decal" in look:
                        texture = self._decal(look, names[key])
                        self.made.add_decal(names[key], texture, look["opacity"])
                    else:
                        made = core.material(look, part.opacity)
                        texture = self._texture(look, names[key]) if uvs is not None else None
                        if uvs is not None and self.scene["relief"]:
                            made["relief"] = self._relief(look, part)
                        self.made.add_material(names[key], made, texture)
                self.made.add_mesh(points, triangles, normals, names[key], uvs)
                if self._cancel:
                    return False
        if not self.made.triangles:
            raise RenderError(tr("There is nothing to render: the visible bodies are empty."))
        return True

    def _fit_camera(self, zoom):
        import numpy as np

        points = np.concatenate([m[0][np.unique(m[1])] for m in self.made.meshes])
        self.camera = self.camera.fitted(points, self.size)
        if zoom != 1.0:
            self.camera = self.camera.zoomed(zoom, points.mean(axis=0))

    def _texture(self, look, name):
        """The look's pattern in its colours as a picture file; its name."""
        import numpy as np

        from . import appearance_textures as textures
        from . import render_relief as reliefs

        color = tuple(look["color"][:3])
        own = appearance._field(look, "pattern_color")
        dark, light = textures.inks(look["texture"], color, own)
        bumps = reliefs.relief(look["texture"]) if self.scene["relief"] else None
        if bumps is not None:  # (its light and shadow are real now, not painted; a color of its own stays)
            light = tuple(c + (i - c) * bumps.ink for c, i in zip(color, light))
            if not own:
                dark = tuple(c + (i - c) * bumps.ink for c, i in zip(color, dark))
        grain = reliefs.grain(look["texture"]) if bumps is not None else None
        if grain is not None:  # (a wood, its pores as fine as its relief's)
            low, high = textures.value_range(look["texture"])
            shows = np.where(grain < 0.0, grain / min(low, -1e-9), grain / max(high, 1e-9))
            shows = np.clip(shows, 0.0, 1.0)[..., None]
            mixed = np.where(grain[..., None] < 0.0, dark, light)
        else:
            data = textures.colored_pixels(look["texture"], dark, light, TEXTURE_SIZE)
            if data is None:
                return None
            ink = np.frombuffer(data, dtype=np.uint8).reshape(TEXTURE_SIZE, TEXTURE_SIZE, 4) / 255.0
            shows, mixed = ink[..., 3:4], ink[..., :3]
        mixed = mixed * shows + np.array(color) * (1.0 - shows)
        pixels = (np.clip(mixed, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)[::-1]  # (top row first)
        with open(self._file(name + ".png"), "wb") as handle:
            handle.write(images.png_bytes(pixels))
        return name + ".png"

    def _relief(self, look, part):
        """What the renderer needs for the heights of a look's pattern (render_core._relief), the
        height picture written once; None: this pattern is flat."""
        import numpy as np

        from . import render_relief as reliefs

        key = look["texture"]
        bumps = reliefs.relief(key)
        if bumps is None:
            return None
        files = {}
        for kind, make in (("heights", reliefs.heights), ("turns", reliefs.turns)):
            files[kind] = "%s_%s.exr" % (kind, key)
            if os.path.isfile(self._file(files[kind])):
                continue
            values = make(key)
            if values is None:
                files[kind] = None
                continue
            if kind == "turns":
                values = values * 0.25  # (a quarter of a turn)
            images.write_exr(self._file(files[kind]), values[::-1], whole=kind == "heights")
        return {
            "file": files["heights"],
            "turns": files["turns"],
            "depth": bumps.depth * part.pattern_scale(look),
            "duller": bumps.duller,
            "stretch": bumps.stretch,
            "lacquer": bumps.under_lacquer,
        }

    def _decal(self, look, name):
        """A decal's picture as a PNG file of its own (any kind of picture Qt reads); its name."""
        from .compat import QtCore, QtGui

        image = QtGui.QImage(look["decal"])
        if image.isNull():
            raise RenderError(tr("A decal's picture cannot be read."))
        if max(image.width(), image.height()) > DECAL_SIZE:
            image = image.scaled(
                DECAL_SIZE, DECAL_SIZE, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation
            )
        if not image.convertToFormat(QtGui.QImage.Format_ARGB32).save(self._file(name + ".png"), "PNG"):
            raise RenderError(tr("A decal's picture could not be prepared."))
        return name + ".png"

    def _run(self):
        threads = max(1, (os.cpu_count() or 2) - 1)  # (one stays for the window)
        # (names without a folder: the program starts in that folder. On Windows it takes its words
        # in the computer's old alphabet and opens files in the new one, so with the whole path no
        # picture was possible for a person called Müller, whose temporary files are in
        # that person's folder)
        command = core.command(self.program, "scene.xml", "picture.exr", self.quality, threads)
        command, flags = _politely(command)
        self._process = subprocess.Popen(
            command,
            cwd=self.folder,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=os_files.program_environment(os.environ),
            creationflags=flags,
        )
        leash = _on_a_leash(self._process)
        try:
            if self._cancel:  # (stopped while it was starting: cancel() saw no process)
                self._process.kill()
            tail = ""
            while True:
                chunk = self._process.stdout.read1(4096)
                if not chunk:
                    break
                tail = (tail + chunk.decode("utf-8", "replace"))[-4000:]
                here = core.progress(tail)
                if here is not None:
                    self.done = max(self.done, here)
            code = self._process.wait()
            self._output = tail
        finally:
            process, self._process = self._process, None
            if process.poll() is None:
                process.kill()
                process.wait()
            process.stdout.close()
            if leash is not None:
                leash()
        if self._cancel:
            return
        if code != 0 or not os.path.isfile(self._file("picture.exr")):
            said = core.complaint(tail)
            raise RenderError(
                tr("The renderer stopped without a picture: {message}", message=said)
                if said
                else tr("The renderer stopped without a picture (exit code {code}).", code=code)
            )

    def _develop(self):
        import numpy as np

        try:
            light = images.read_exr(self._file("picture.exr"))
        except images.PictureError as exc:
            _room_for(self.folder, self.size)  # (full by now: that is the reason)
            raise RenderError(str(exc))
        if light.shape[:2] != (self.size[1], self.size[0]):
            raise RenderError(tr("The renderer gave a picture of another size."))
        width, height = self.size
        rows = []
        far = core.far_blur(self.camera, self.scene, self.made.middle, self.size)
        around = None
        if far >= 0.5 and not self.transparent and self.scene["background"] != "color":
            around = images.behind(self._sky, self.camera, self.size, far)
        for first in range(0, height, ROWS):  # (in strips: a big picture is a lot of memory)
            last = min(height, first + ROWS)
            back = None
            if not self.transparent and self.scene["background"] == "color":
                back = self.scene["color"]
            elif around is not None:
                back = around[first:last]
            elif not self.transparent:
                back = images.seen(self._sky, self.camera.looks(width, height, first, last))
            strip = images.developed(light[first:last], self.scene["exposure"], back, self.transparent)
            rows.append(strip)
        self.pixels = pixels = np.concatenate(rows)
        if self.preview:
            return
        data = picture_bytes(pixels, self.path)
        try:
            self._save(data, self.path)
        except OSError as exc:  # (a stick pulled out, a full disk: minutes of work are kept)
            self._save_elsewhere(data, exc)

    def _save(self, data, path):
        part = path + ".part"
        try:
            with open(part, "wb") as handle:
                handle.write(data)
            if self._cancel:
                return
            os_files.move_path(part, path)
        finally:
            if os.path.isfile(part):
                os_files.remove_file(part)

    def _save_elsewhere(self, data, why):
        """The picture could not be saved where it was asked for: into the person's own folder, or
        the one of temporary files, under a free name."""
        for folder in (os.path.expanduser("~"), tempfile.gettempdir()):
            path = os.path.join(folder, os.path.basename(self.path))
            if os.path.exists(path):
                path = os_files.free_name(path)
            try:
                self._save(data, path)
            except OSError:
                continue
            self.note = tr("The picture could not be saved as {path} ({reason}). It is here instead: {other_path}", 
                path=self.path, reason=_words(why).rstrip("."), other_path=path,
            )
            self.path = path
            return
        raise why

    def _end(self, state, message):
        self.finished = True
        self.state, self.message = state, message
        if self._ahead is not None:
            self._ahead.cancel()
        if state == "done":
            self.result = self.path
        else:
            self.error = message
        os_files.drop_folder(self.folder)
        self.waiting = []
        if not self.preview:
            self.parts = []
        if self in _LIVE:
            _LIVE.remove(self)
        if not self.preview or state == "failed":
            text = "render %s after %.1f s: %s" % (state, self.elapsed, message)  # no-tr
            (warn if state == "failed" else log)(text)
        return True


def _politely(command):
    """(command, Windows' creation flags): the renderer leaves the processor to the window
    whenever that needs it, and opens no console window."""
    if os.name == "nt":
        return command, os_files.CREATE_NO_WINDOW | 0x00004000  # (BELOW_NORMAL_PRIORITY_CLASS)
    nice = shutil.which("nice")  # (it becomes the program it starts: Stop still ends it)
    return ([nice, "-n", "10"] + command if nice else command), 0


def _on_a_leash(process):
    """Windows: the renderer in a job object that only this program holds, so that Windows ends it
    when Fission 180 is gone, however it went (a crash too; on Linux the renderer ends by itself
    when nobody reads what it says). Returns what lets go of it afterwards, or None."""
    if os.name != "nt":
        return None
    try:
        import ctypes

        return leashed(process, ctypes.WinDLL("kernel32", use_last_error=True))
    except Exception as exc:  # (it renders without, as before)
        warn("render: the renderer is not tied to this program (%s)" % exc)
        return None


def leashed(process, kernel):
    """_on_a_leash with Windows' kernel32 (the tests give another)."""
    import ctypes

    word, number, pointer = ctypes.c_uint32, ctypes.c_size_t, ctypes.c_void_p

    class Basic(ctypes.Structure):  # JOBOBJECT_BASIC_LIMIT_INFORMATION
        _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", word),
                    ("least", number), ("most", number), ("active", word), ("affinity", number),
                    ("priority", word), ("scheduling", word)]  # fmt: skip

    class Extended(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("memory", number * 4)]

    kernel.CreateJobObjectW.restype = pointer
    kernel.CreateJobObjectW.argtypes = [pointer, pointer]
    kernel.SetInformationJobObject.argtypes = [pointer, ctypes.c_int, pointer, word]
    kernel.AssignProcessToJobObject.argtypes = [pointer, pointer]
    kernel.CloseHandle.argtypes = [pointer]
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise OSError("CreateJobObject")
    limits = Extended()
    limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    done = kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
    if not done or not kernel.AssignProcessToJobObject(job, int(process._handle)):
        kernel.CloseHandle(job)
        raise OSError("SetInformationJobObject or AssignProcessToJobObject")  # no-tr
    return lambda: kernel.CloseHandle(job)


def stop_all():
    """Every job of this session ends now (the program closes)."""
    for job in list(_LIVE):
        job.cancel()
        try:
            job.wait(5.0)
        except Exception:
            pass
