# SPDX-License-Identifier: LGPL-2.1-or-later
"""Navigation bar > Display Settings, Fusion-style: Visual Style, Environment, Effects,
Object Visibility, Camera and Ground Plane Offset.

  Visual Style      Fusion's six styles on every 3D view: FreeCAD's draw styles (Shaded,
                    Flat Lines, As Is, Wireframe, Hidden Line), and for the two "with Hidden
                    Edges" styles Fission 180 draws the edges behind the faces dashed (a Coin
                    node per design: lines drawn only where something is in front of them).
  Environment       the background of the 3D views and the lights on the model (lighting_core:
                    Fission 180's own, by numbers). Theme: FreeCAD's lights.
  Effects           Ground Plane (a light floor under the model), Ground Shadow (the bodies'
                    outline straight below them) and Ground Reflection, at the Ground Plane
                    Offset; Object Shadow (bodies shade each other), Ambient Occlusion (corners
                    and gaps darker), Anti-Aliasing (smooth edges). view_effects draws the last
                    four; while they are off nothing of them is in the view.
  Object Visibility kinds of objects hidden in the display only (origins, sketches,
                    construction geometry, analyses, joints, canvases, meshes): a hidden
                    kind is neither drawn nor clickable; the browser's eyes are untouched.
  Camera            Orthographic, Perspective, Perspective with Ortho Faces (orthographic
                    while the view looks straight at a face, e.g. after a ViewCube click).

The choices (not Object Visibility) are remembered (preferences Mod/Fission180/Display). The
scenarios' harness puts them back to Fusion's defaults first (reset()), as a test run shares
one set of preferences. Nothing here goes into a design or its undo history.
"""

import contextlib

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, doc_epoch, log, mirror, nav_core, warn
from . import surface_analysis as sa
from . import ui_icon_path
from .compat import QtCore, QtWidgets
from .neon_scene_core import Live
from .i18n import tr

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180/Display"  # no-tr
DEFAULTS = {
    "VisualStyle": nav_core.DEFAULT_STYLE,
    "Environment": nav_core.DEFAULT_ENVIRONMENT,
    "Camera": nav_core.DEFAULT_CAMERA,
    "GroundShadow": False,
    "GroundPlane": False,
    "GroundReflection": False,
    "ObjectShadow": False,
    "AmbientOcclusion": False,
    "GroundOffset": 0,
}
NODE_NAME = "Fission180Display"
HIDE_NAME = "Fission180ObjectVisibility"
HIDDEN_EDGE_COLOR = Live((0.55, 0.58, 0.62), "hidden_edge")
HIDDEN_EDGE_MATERIAL = "Fission180HiddenEdgeColour"
# Object Visibility: the kinds in Fusion's order
KINDS = [
    tr("Origins"),
    tr("Analysis"),
    tr("Joints"),
    tr("Joint Origins"),
    tr("Sketches"),
    tr("Construction Planes"),
    tr("Construction Axes"),
    tr("Construction Points"),
    tr("Canvases"),
    tr("Mesh Bodies"),
]
_STATE = {
    "on": False,
    "hidden": set(),  # Object Visibility kinds switched off
    "nodes": {},  # document name -> its Coin node (hidden edges, ground)
    "hides": {},  # (document, object) -> [inserted nodes]
    "observer": None,
    "area": None,
    "camera_timer": None,
    "pending": set(),
    "changed": set(),  # of these, the designs in which more changed than where components stand
    "armed": False,
}


# -- preferences ---------------------------------------------------------------------------------
_NOW = {}  # settings that hold for one picture (only_now), over the stored ones


@contextlib.contextmanager
def only_now(doc, values):
    """Inside it the 3D views of `doc` are drawn with these settings ({name: value}), without
    storing them: a picture the AI asks for in another look."""

    def show():
        for view in views(doc):
            apply_view(view)
        draw(doc)

    _NOW.update(values)
    try:
        show()
        yield
    finally:
        _NOW.clear()
        show()


def get(name):
    if name in _NOW:
        return _NOW[name]
    default = DEFAULTS[name]
    try:
        group = App.ParamGet(PARAMS)
        if isinstance(default, bool):
            return group.GetBool(name, default)
        if isinstance(default, int):
            return group.GetInt(name, default)
        return group.GetString(name, default) or default
    except Exception:
        return default


def put(name, value):
    try:
        group = App.ParamGet(PARAMS)
        default = DEFAULTS[name]
        if isinstance(default, bool):
            group.SetBool(name, bool(value))
        elif isinstance(default, int):
            group.SetInt(name, int(value))
        else:
            group.SetString(name, str(value))
    except Exception as exc:
        warn("display settings: %s" % exc)


def reset():
    """Fusion's defaults again (the scenarios' harness calls this before each scenario)."""
    for name, value in DEFAULTS.items():
        put(name, value)
    _set_samples(0)
    _STATE["hidden"] = set()
    if _STATE["on"]:
        apply_all()


# Anti-Aliasing is FreeCAD's own setting (also Preferences > Graphics): its number is a kind,
# not a count. A view takes it when it is made; view_effects makes the switch work at once.
VIEW_PARAMS = "User parameter:BaseApp/Preferences/View"  # no-tr
SAMPLES = {2: 2, 3: 4, 5: 6, 4: 8}  # FreeCAD's number -> samples per pixel
SMOOTH = 3  # what the switch turns on: 4 samples


def samples():
    """Samples per pixel wanted (0: Anti-Aliasing off)."""
    try:
        return SAMPLES.get(App.ParamGet(VIEW_PARAMS).GetInt("AntiAliasing", 0), 0)
    except Exception:
        return 0


def _set_samples(kind):
    try:
        group = App.ParamGet(VIEW_PARAMS)
        if group.GetInt("AntiAliasing", 0) != kind:
            group.SetInt("AntiAliasing", kind)
    except Exception as exc:
        warn("anti-aliasing: %s" % exc)


# -- the 3D views --------------------------------------------------------------------------------
def views(doc=None):
    """Every 3D view (of `doc`, or of every design)."""
    found = []
    docs = [doc] if doc is not None else [App.getDocument(n) for n in App.listDocuments()]
    for d in docs:
        try:
            gui = Gui.getDocument(d.Name)
            if gui is None:
                continue
            for view in gui.mdiViewsOfType("Gui::View3DInventor"):
                found.append(view)
        except Exception:
            continue
    return found


def apply_view(view):
    """Visual style, background and camera of one 3D view."""
    mode, _hidden, _fill = nav_core.style(get("VisualStyle"))
    viewer = view.getViewer()
    try:
        viewer.setOverrideMode(mode)
    except Exception as exc:
        warn("visual style: %s" % exc)
    apply_background(viewer)
    try:
        from . import view_effects

        view_effects.apply_lights(view, get("Environment"))
    except Exception as exc:
        warn("environment: %s" % exc)
    camera = get("Camera")
    try:
        want = camera
        if camera == "Perspective with Ortho Faces":
            want = (
                "Orthographic" if nav_core.wants_ortho(view.getViewDirection()) else "Perspective"
            )
        if view.getCameraType() != want:
            view.setCameraType(want)
    except Exception as exc:
        warn("camera: %s" % exc)


def apply_background(viewer):
    """The Environment's background on one viewer. "Theme" is the look's own: flat, or Neon
    Lights' faint gradient (neon_scene.gradient); any other environment is the person's choice
    and stays, in every look."""
    from . import neon_scene

    top, bottom = nav_core.environment(get("Environment"))
    try:
        if get("Environment") == "Theme":
            neon = neon_scene.gradient()
            if neon is not None:
                viewer.setGradientBackground("LINEAR")
                viewer.setGradientBackgroundColor(*neon)
                return
            viewer.setGradientBackground("NONE")
            viewer.setBackgroundColor(*nav_core.rgb(neon_scene.flat_background()))
        else:
            viewer.setGradientBackground("LINEAR")
            viewer.setGradientBackgroundColor(nav_core.rgb(top), nav_core.rgb(bottom))
    except Exception as exc:
        warn("environment: %s" % exc)


def apply_backgrounds():
    """The background of every 3D view again (the look or its colours changed)."""
    for view in views():
        try:
            apply_background(view.getViewer())
        except Exception as exc:
            warn("environment: %s" % exc)


def apply_all():
    for view in views():
        try:
            apply_view(view)
        except Exception as exc:
            warn("display settings: %s" % exc)
    for name in App.listDocuments():
        try:
            schedule(App.getDocument(name))
        except Exception:
            continue
    _camera_timer()


# -- per design: hidden edges, ground, object visibility -----------------------------------------
def schedule(doc, only_moved=False):
    """`only_moved`: components stand elsewhere, nothing else changed (a drag asks many times a
    second)."""
    try:
        _STATE["pending"].add(doc.Name)
        if not only_moved:
            _STATE["changed"].add(doc.Name)
    except Exception:
        return
    if not _STATE["armed"]:
        _STATE["armed"] = True
        QtCore.QTimer.singleShot(60, _run)


def _run():
    if doc_epoch.held(_run):
        return
    _STATE["armed"] = False
    names, _STATE["pending"] = _STATE["pending"], set()
    for name in names:
        try:
            doc = App.getDocument(name)
        except Exception:
            _forget(name)
            continue
        try:
            changed = name in _STATE["changed"]
            if doc.Recomputing:
                schedule(doc, only_moved=not changed)
                continue
            _STATE["changed"].discard(name)
            draw(doc, only_moved=not changed)
        except Exception as exc:
            warn("display settings: %s" % exc)


def _owners(doc):
    found = []
    for obj in doc.Objects:
        if sa.owner_of(obj) is not obj:
            continue
        try:
            if obj.ViewObject is None or not bodies.on_screen(obj):
                continue
            shape = obj.Shape
            if shape.isNull() or not shape.countElement("Face"):
                continue
        except Exception:
            continue
        found.append(obj)
    return found


def _detach(doc_name):
    node = _STATE["nodes"].pop(doc_name, None)
    if node is None:
        return
    try:
        doc = App.getDocument(doc_name)
    except Exception:
        doc = None
    if doc is not None:
        for view in views(doc):
            try:
                root = view.getSceneGraph()
                index = root.findChild(node)
                if index >= 0:
                    root.removeChild(index)
            except Exception:
                continue
    node.unref()


def _forget(doc_name):
    _detach(doc_name)
    _OWN.clear()
    from . import view_effects

    view_effects.forget(doc_name)
    for key in [k for k in _STATE["hides"] if k[0] == doc_name]:
        for node in _STATE["hides"].pop(key):
            node.unref()


def draw(doc, only_moved=False):
    """Put the display extras of `doc` in order: hidden edges, ground, object visibility (this one
    looks at every object of the design: not when components only moved)."""
    from pivy import coin

    _detach(doc.Name)
    if not only_moved:
        apply_visibility(doc)
    _draw(doc, coin)
    try:
        _effects(doc)
    except Exception as exc:
        warn("effects: %s" % exc)
    try:
        from . import surface_analysis_ui as ui

        ui.cover(doc)  # the model's faces under a hidden-line style off, or back on
        ui.redraw_views(doc)
    except Exception as exc:
        warn("display settings: %s" % exc)


def _draw(doc, coin):
    if not _STATE["on"]:
        return
    _mode, hidden_edges, fill = nav_core.style(get("VisualStyle"))
    shadow, plane = get("GroundShadow"), get("GroundPlane")
    if not (hidden_edges or fill or shadow or plane):
        return
    owners = _owners(doc)
    if not owners:
        return
    node = coin.SoSeparator()
    node.setName(NODE_NAME)
    node.ref()
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE
    node.addChild(pick)
    if fill:
        node.addChild(_fill(coin, fill_owners(doc)))
    if hidden_edges:
        node.addChild(_hidden_edges(coin, owners))
    if shadow or plane:
        node.addChild(_ground(coin, owners, shadow, plane))
    _STATE["nodes"][doc.Name] = node
    for view in views(doc):
        try:
            view.getSceneGraph().addChild(node)
        except Exception:
            continue


def shaded():
    """Whether the visual style shows the faces: effects belong to those only."""
    mode, _hidden, fill = nav_core.style(get("VisualStyle"))
    return mode != "Wireframe" and not fill


def effects_wanted():
    """What view_effects draws now, or None: nothing."""
    from . import lighting_core

    faces = shaded()
    want = {
        "samples": samples(),
        "occlusion": faces and get("AmbientOcclusion"),
        "shadow": faces and get("ObjectShadow"),
        "mirror": faces and get("GroundReflection") and get("GroundPlane"),
        "key": lighting_core.key_direction(get("Environment")),
    }
    return want


def effects_again(doc):
    """The component colours of `doc` changed: the effects on it follow."""
    if _STATE["on"] and doc.Name not in _STATE["pending"]:
        _effects(doc)


def _effects(doc):
    from . import component_colors_ui, view_effects

    want = effects_wanted() if _STATE["on"] else None
    ground = 0.0
    if want is not None and want["mirror"]:
        ground = ground_z(_owners(doc))
    colours = component_colors_ui.node_of(doc)
    extra = [colours] if colours is not None else []
    if want is not None:
        from . import section_ui

        extra += section_ui.cut_nodes(doc)  # (a cut part looked hollow in the reflection)
    view_effects.update(doc, want, ground, extra)


def recolour():
    """The hidden edges already drawn, in the colour of the look in use (Neon Lights was
    switched on or off, its colours changed, a save draws its preview picture)."""
    from pivy import coin

    for node in list(_STATE["nodes"].values()):
        try:
            search = coin.SoSearchAction()
            search.setName(coin.SbName(HIDDEN_EDGE_MATERIAL))
            search.setInterest(coin.SoSearchAction.ALL)
            search.setSearchingAll(True)
            search.apply(node)
            paths = search.getPaths()
            for i in range(paths.getLength()):
                paths[i].getTail().diffuseColor.setValue(*HIDDEN_EDGE_COLOR)
        except Exception as exc:
            warn("hidden edges: %s" % exc)


def filling():
    """True while a hidden-line visual style fills the faces."""
    return bool(_STATE["on"] and nav_core.style(get("VisualStyle"))[2])


def fill_owners(doc):
    """The bodies whose faces a hidden-line style fills with the background colour (not
    those an analysis covers: the analysis shows there)."""
    if not _STATE["on"] or not nav_core.style(get("VisualStyle"))[2]:
        return []
    from . import surface_analysis_ui as ui

    analysed = ui.analysed_owners(doc)
    return [o for o in _owners(doc) if o.Name not in analysed]


def _drawn(coin, owner, lit=False):
    """[(group, faces, edges)] of what shows `owner`: a group that puts things where the body
    is and holds FreeCAD's own points of it, and the body's face set and edge set. All are the
    very nodes the body is drawn from, so nothing is worked out again (copying the triangles
    of 500 parts took two seconds after every change) and what is drawn with them follows the
    body, live moves too. `lit`: with its normals, and without the see-through look of what is
    outside the active component."""
    from . import view_effects

    found = []
    try:
        around = view_effects.moves_of(owner)
        if lit:
            around = [n for n in around if n.isOfType(coin.SoTransform.getClassTypeId())]
        for shown in view_effects.shown_of(owner):
            places, points, faces, edges = _own_nodes(coin, shown.ViewObject.RootNode)
            if points is None:
                continue
            group = coin.SoSeparator()
            root = shown.ViewObject.RootNode
            cuts = [root.getChild(i) for i in range(root.getNumChildren())]  # (Section Analysis)
            cuts = [n for n in cuts if n.isOfType(coin.SoClipPlane.getClassTypeId())]
            for node in around + cuts + places + [points]:
                group.addChild(node)
            normals = _first(coin, root, "SoNormal") if lit else None
            if normals is not None:
                binding = coin.SoNormalBinding()
                binding.value = coin.SoNormalBinding.PER_VERTEX_INDEXED
                group.addChild(normals)
                group.addChild(binding)
            found.append((group, faces, edges))
    except Exception as exc:
        warn("display of %s: %s" % (owner.Label, exc))
    return found


_OWN = {}  # a view provider's scene -> what _own_nodes found (FreeCAD makes them once)


def _own_nodes(coin, root):
    """(transforms, points, face set, edge set) of one view provider's scene."""
    key = int(root.this)
    have = _OWN.get(key)
    if have is not None and root.findChild(have[1]) >= 0:
        return have
    places, points = [], None
    for i in range(root.getNumChildren()):
        child = root.getChild(i)
        if child.isOfType(coin.SoTransform.getClassTypeId()):
            places.append(child)
        elif points is None and child.isOfType(coin.SoCoordinate3.getClassTypeId()):
            points = child
    if points is None:
        return places, None, None, None
    have = places, points, _first(coin, root, "SoBrepFaceSet"), _first(coin, root, "SoBrepEdgeSet")
    if len(_OWN) > 5000:
        _OWN.clear()
    _OWN[key] = have
    return have


def _first(coin, root, kind):
    search = coin.SoSearchAction()
    search.setType(coin.SoType.fromName(coin.SbName(kind)))
    search.setInterest(coin.SoSearchAction.FIRST)
    search.setSearchingAll(True)
    search.apply(root)
    path = search.getPath()
    return path.getTail() if path is not None else None


def _plain(node, shape):
    """`shape` (a plain Coin face or line set) drawing what FreeCAD's set `node` draws."""
    shape.coordIndex.connectFrom(node.coordIndex)
    return shape


def _fill(coin, owners):
    """The faces in the background's colour, where the model's own faces are (switched off
    meanwhile): they hide what is behind them, only the edges show."""
    sep = coin.SoSeparator()
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*nav_core.background_of(get("Environment")))
    hints = coin.SoShapeHints()
    hints.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING
    offset = coin.SoPolygonOffset()  # like the model's own faces: its edges stay on top
    offset.factor.setValue(1.0)
    offset.units.setValue(1.0)
    for item in (light, material, hints, offset):
        sep.addChild(item)
    for owner in owners:
        for group, faces, _edges in _drawn(coin, owner):
            if faces is not None:
                group.addChild(_plain(faces, coin.SoIndexedFaceSet()))
                sep.addChild(group)
    return sep


def _hidden_edges(coin, owners):
    """The bodies' edges, drawn dashed only where something is in front of them."""
    sep = coin.SoSeparator()
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    depth = coin.SoDepthBuffer()
    # pivy shows SoNode's write() method under .write: the fields are reached by name
    depth.getField("test").setValue(True)
    depth.getField("write").setValue(False)
    depth.getField("function").setValue(coin.SoDepthBuffer.GREATER)
    # a hair nearer than they are: an edge you see is not behind itself (it was drawn dashed
    # in places over its own dark line)
    depth.range.setValue(0.0, 1.0 - 2e-5)
    style = coin.SoDrawStyle()
    style.lineWidth.setValue(1.0)
    style.linePattern.setValue(0x0F0F)
    material = coin.SoMaterial()
    material.setName(HIDDEN_EDGE_MATERIAL)
    material.diffuseColor.setValue(*HIDDEN_EDGE_COLOR)
    for item in (light, depth, style, material):
        sep.addChild(item)
    for owner in owners:  # (a hidden seam line is no line in the body's own set either)
        for group, _faces, edges in _drawn(coin, owner):
            if edges is not None:
                group.addChild(_plain(edges, coin.SoIndexedLineSet()))
                sep.addChild(group)
    return sep


def ground_box(owners):
    box = None
    for owner in owners:
        try:
            frame = sa.parent_placement(owner)
            shape = owner.Shape
            b = (
                shape.BoundBox
                if frame.isIdentity()
                else shape.transformed(frame.toMatrix()).BoundBox
            )
            box = b if box is None else box.united(b)
        except Exception:
            continue
    return box


def ground_z(owners):
    box = ground_box(owners)
    if box is None:
        return 0.0
    return nav_core.ground_level(box.ZMin, box.DiagonalLength, get("GroundOffset"))


def _ground(coin, owners, shadow, plane):
    """A light floor and / or the bodies' shadow straight below them, at the ground level."""
    sep = coin.SoSeparator()
    box = ground_box(owners)
    if box is None:
        return sep
    z = ground_z(owners)
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    sep.addChild(light)
    if plane:
        half = box.DiagonalLength * 1.2
        cx, cy = box.Center.x, box.Center.y
        floor = coin.SoSeparator()
        material = coin.SoMaterial()
        material.diffuseColor.setValue(0.82, 0.84, 0.87)
        material.transparency.setValue(0.55)
        coords = coin.SoCoordinate3()
        corners = [
            (cx - half, cy - half, z),
            (cx + half, cy - half, z),
            (cx + half, cy + half, z),
            (cx - half, cy + half, z),
        ]
        coords.point.setValues(0, 4, corners)
        face = coin.SoFaceSet()
        face.numVertices.setValue(4)
        # a hair back: at offset 0 it lies on the layout grid's height, and the two flickered
        back = coin.SoPolygonOffset()
        back.factor.setValue(1.0)
        back.units.setValue(2.0)
        for item in (material, back, coords, face):
            floor.addChild(item)
        sep.addChild(floor)
    if shadow:
        lift = box.DiagonalLength * 1e-3
        dark = coin.SoSeparator()
        material = coin.SoMaterial()
        material.diffuseColor.setValue(0.05, 0.05, 0.06)
        material.transparency.setValue(0.45)
        offset = coin.SoPolygonOffset()
        offset.factor.setValue(-1.0)
        offset.units.setValue(-1.0)
        flat = coin.SoMatrixTransform()  # everything straight down onto the ground
        flat.matrix.setValue(
            coin.SbMatrix(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, z + lift, 1)
        )
        for item in (material, offset, flat):
            dark.addChild(item)
        for owner in owners:
            for group, faces, _edges in _drawn(coin, owner):
                if faces is not None:
                    group.addChild(_plain(faces, coin.SoIndexedFaceSet()))
                    dark.addChild(group)
        sep.addChild(dark)
    return sep


# -- Object Visibility ----------------------------------------------------------------------------
def kind_of(obj):
    """The Object Visibility kind of an object, or ''."""
    try:
        type_id = obj.TypeId
        sf = getattr(obj, "Fission180Type", "") or ""
    except Exception:
        return ""
    if sf.endswith("Analysis"):
        return "Analysis"
    if sf in ("Joint", "AsBuiltJoint", "RigidGroup"):
        return "Joints"
    if sf == "JointOrigin":
        return tr("Joint Origins")
    if type_id in ("App::Origin", "App::Plane", "App::Line", "App::Point") or getattr(
        obj, "Role", None
    ) in ("Origin", "X_Axis", "Y_Axis", "Z_Axis", "XY_Plane", "XZ_Plane", "YZ_Plane"):
        return "Origins"
    if type_id == "Sketcher::SketchObject":
        return "Sketches"
    if type_id in ("PartDesign::Plane", "Part::DatumPlane"):
        return tr("Construction Planes")
    if type_id in ("PartDesign::Line", "Part::DatumLine"):
        return tr("Construction Axes")
    if type_id in ("PartDesign::Point", "Part::DatumPoint"):
        return tr("Construction Points")
    if type_id == "Image::ImagePlane":
        return "Canvases"
    if type_id in ("Mesh::Feature", "Mesh::FeaturePython"):  # (the second: a mesh step's body)
        return tr("Mesh Bodies")
    return ""


def kind_shown(kind):
    return kind not in _STATE["hidden"]


def analysis_shown():
    return kind_shown("Analysis")


def _in_edit(obj):
    try:
        edit = Gui.ActiveDocument.getInEdit() if Gui.ActiveDocument else None
        return edit is not None and edit.Object is obj
    except Exception:
        return False


def apply_visibility(doc):
    """Hide the switched-off kinds of `doc` in the display (and from clicks)."""
    from pivy import coin

    for obj in doc.Objects:
        key = (doc.Name, obj.Name)
        kind = kind_of(obj)
        hide = bool(kind) and not kind_shown(kind) and _STATE["on"] and not _in_edit(obj)
        held = _STATE["hides"].get(key)
        if hide and held is None:
            try:
                root = obj.ViewObject.RootNode
            except Exception:
                continue
            style = coin.SoDrawStyle()
            style.setName(HIDE_NAME)
            style.style = coin.SoDrawStyle.INVISIBLE
            style.setOverride(True)
            pick = coin.SoPickStyle()
            pick.setName(HIDE_NAME)
            pick.style = coin.SoPickStyle.UNPICKABLE
            pick.setOverride(True)
            for node in (pick, style):
                node.ref()
                root.insertChild(node, 0)
            _STATE["hides"][key] = [root, style, pick]
            root.ref()
        elif not hide and held is not None:
            _unhide(key)
    for key in [k for k in _STATE["hides"] if k[0] == doc.Name]:
        if doc.getObject(key[1]) is None:
            _unhide(key)


def _unhide(key):
    held = _STATE["hides"].pop(key, None)
    if not held:
        return
    root, nodes = held[0], held[1:]
    for node in nodes:
        try:
            index = root.findChild(node)
            if index >= 0:
                root.removeChild(index)
        except Exception:
            pass
        node.unref()
    root.unref()


def set_kind(kind, shown):
    if shown:
        _STATE["hidden"].discard(kind)
    else:
        _STATE["hidden"].add(kind)
    log("object visibility: %s %s" % (kind, "shown" if shown else "hidden"))
    _visibility_changed()


def _visibility_changed():
    for name in App.listDocuments():
        try:
            doc = App.getDocument(name)
            apply_visibility(doc)
            from . import surface_analysis_ui as ui

            ui.schedule(doc)
        except Exception as exc:
            warn("object visibility: %s" % exc)
    _redraw()


def all_shown():
    return not _STATE["hidden"]


def toggle_all():
    _STATE["hidden"] = set() if _STATE["hidden"] else set(KINDS)
    log("object visibility: %s" % ("all shown" if not _STATE["hidden"] else "all hidden"))
    _visibility_changed()


def _redraw():
    for view in views():
        try:
            view.redraw()
        except Exception:
            continue


# -- the camera ---------------------------------------------------------------------------------
def _camera_timer():
    want = _STATE["on"] and get("Camera") == "Perspective with Ortho Faces"
    timer = _STATE["camera_timer"]
    if want and timer is None:
        timer = QtCore.QTimer()
        timer.setInterval(150)
        timer.timeout.connect(_camera_tick)
        timer.start()
        _STATE["camera_timer"] = timer
    elif not want and timer is not None:
        timer.stop()
        _STATE["camera_timer"] = None


def _camera_tick():
    try:
        for view in views():
            want = (
                "Orthographic" if nav_core.wants_ortho(view.getViewDirection()) else "Perspective"
            )
            if view.getCameraType() != want:
                view.setCameraType(want)
    except Exception as exc:
        warn("camera: %s" % exc)
        timer, _STATE["camera_timer"] = _STATE["camera_timer"], None
        if timer is not None:
            timer.stop()


def set_camera(name):
    put("Camera", name)
    log("camera: %s" % name)
    apply_all()


# -- watching designs ---------------------------------------------------------------------------
class _Watch:
    def slotRecomputedDocument(self, doc):
        schedule(doc)

    def slotCreatedObject(self, obj):
        try:
            schedule(obj.Document)
        except Exception:
            pass

    slotChangedObjectProperties = ("Visibility", "Placement")

    def slotChangedObject(self, obj, prop):
        try:
            if prop in ("Visibility", "Placement"):
                schedule(obj.Document, only_moved=prop == "Placement")
        except Exception:
            pass

    def slotDeletedObject(self, obj):
        try:
            _OWN.clear()
            schedule(obj.Document)
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            _forget(doc.Name)
        except Exception:
            pass

    def slotUndoDocument(self, doc):
        schedule(doc)

    def slotRedoDocument(self, doc):
        schedule(doc)


def _area_changed(*_):
    if _STATE["on"]:
        QtCore.QTimer.singleShot(0, apply_all)


def enable():
    """Fission 180's interface is on: the remembered display settings on every view."""
    _STATE["on"] = True
    try:
        from . import neon_scene

        neon_scene.leftover()  # a session that ended in Neon Lights: its background settings
    except Exception as exc:
        warn("display settings: %s" % exc)
    try:
        if _STATE["observer"] is None:
            _STATE["observer"] = _Watch()
            App.addDocumentObserver(_STATE["observer"])
        area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
        if area is not None and _STATE["area"] is None:
            area.subWindowActivated.connect(_area_changed)
            _STATE["area"] = area
    except Exception as exc:
        warn("display settings: %s" % exc)
    apply_all()


def disable():
    """Off: FreeCAD's own look again (As Is, its background) and nothing extra drawn."""
    _STATE["on"] = False
    _camera_timer()
    for name in list(_STATE["nodes"]):
        _detach(name)
    for key in list(_STATE["hides"]):
        _unhide(key)
    try:
        from . import view_effects

        view_effects.all_off()
    except Exception as exc:
        warn("display settings: %s" % exc)
    for view in views():
        try:
            view.getViewer().setOverrideMode("As Is")  # no-tr
        except Exception:
            continue


# -- the Ground Plane Offset slider ----------------------------------------------------------------
class OffsetPopup(QtWidgets.QFrame):
    """A small slider under the navigation bar, like Fusion's: how far below the model the
    ground (shadow, floor) lies, 0 .. 100 % of the model's size."""

    def __init__(self):
        super().__init__(Gui.getMainWindow(), QtCore.Qt.Popup)
        self.setObjectName("Fission180GroundOffset")
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(8, 6, 8, 6)
        row.addWidget(QtWidgets.QLabel(tr("Ground Plane Offset")))
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.setObjectName("Fission180GroundOffset_slider")
        self.slider.setRange(0, 100)
        self.slider.setValue(int(get("GroundOffset")))
        self.slider.setMinimumWidth(160)
        self.value = QtWidgets.QLabel("%d %%" % int(get("GroundOffset")))  # no-tr
        self.slider.valueChanged.connect(self._moved)
        row.addWidget(self.slider)
        row.addWidget(self.value)

    def _moved(self, value):
        try:
            put("GroundOffset", int(value))
            self.value.setText("%d %%" % int(value))
            for name in App.listDocuments():
                schedule(App.getDocument(name))
        except Exception as exc:
            warn("ground plane offset: %s" % exc)


_POPUP = {"widget": None}


def show_offset():
    popup = OffsetPopup()
    _POPUP["widget"] = popup
    try:
        from . import navbar_ui

        bar = navbar_ui.bar()
        if bar is not None:
            pos = bar.mapToGlobal(QtCore.QPoint(0, 0))
            popup.adjustSize()
            x = mirror.across(bar.width(), bar.width() - popup.width(), popup.width())
            popup.move(pos.x() + x, pos.y() - popup.height() - 6)
    except Exception:
        pass
    popup.show()
    return popup


# -- commands -------------------------------------------------------------------------------------
def _style_checked(name):
    return lambda: get("VisualStyle") == name


def _env_checked(name):
    return lambda: get("Environment") == name


def _camera_checked(name):
    return lambda: get("Camera") == name


def _kind_checked(kind):
    return lambda: kind_shown(kind)


# no-tr: begin
is_shaded = _style_checked("Shaded")
is_shaded_hidden = _style_checked("Shaded with Hidden Edges")
is_shaded_visible = _style_checked("Shaded with Visible Edges Only")
is_wireframe = _style_checked("Wireframe")
is_wireframe_hidden = _style_checked("Wireframe with Hidden Edges")
is_wireframe_visible = _style_checked("Wireframe with Visible Edges Only")
is_env_theme = _env_checked("Theme")
is_env_photo_booth = _env_checked("Photo Booth")
is_env_river_rubicon = _env_checked("River Rubicon")
is_env_cool_light = _env_checked("Cool Light")
is_env_rim_highlights = _env_checked("Rim Highlights")
is_env_soft_light = _env_checked("Soft Light")
is_env_sharp_highlights = _env_checked("Sharp Highlights")
is_env_grey_room = _env_checked("Grey Room")
is_env_dark_sky = _env_checked("Dark Sky")
is_env_infinity_pool = _env_checked("Infinity Pool")
is_env_tranquility_blue = _env_checked("Tranquility Blue")
is_env_warm_light = _env_checked("Warm Light")
is_orthographic = _camera_checked("Orthographic")
is_perspective = _camera_checked("Perspective")
is_ortho_faces = _camera_checked("Perspective with Ortho Faces")
shows_origins = _kind_checked("Origins")
shows_analysis = _kind_checked("Analysis")
shows_joints = _kind_checked("Joints")
shows_joint_origins = _kind_checked("Joint Origins")
shows_sketches = _kind_checked("Sketches")
shows_planes = _kind_checked("Construction Planes")
shows_axes = _kind_checked("Construction Axes")
shows_points = _kind_checked("Construction Points")
shows_canvases = _kind_checked("Canvases")
shows_meshes = _kind_checked("Mesh Bodies")
# no-tr: end


def ground_shadow_on():
    return get("GroundShadow")


def ground_plane_on():
    return get("GroundPlane")


def ground_reflection_on():
    return get("GroundReflection") and get("GroundPlane")


def object_shadow_on():
    return get("ObjectShadow")


def ambient_occlusion_on():
    return get("AmbientOcclusion")


def anti_aliasing_on():
    return samples() > 0


# the effects of view_effects, as it names them
EFFECT_KEYS = {"shadow": "ObjectShadow", "occlusion": "AmbientOcclusion", "mirror": "GroundReflection"}


def effect_on(effect):
    """Whether an effect is switched on (effects_core.EFFECTS)."""
    return anti_aliasing_on() if effect == "samples" else bool(get(EFFECT_KEYS[effect]))


def put_effect(effect, on):
    """Switch an effect on or off in the settings (nothing is drawn yet: apply_all)."""
    if effect == "samples":
        _set_samples(SMOOTH if on else 0)
        return
    put(EFFECT_KEYS[effect], on)
    if effect == "mirror" and on:
        put("GroundPlane", True)  # the ground plane carries the reflection (Fusion)


def set_effect(effect, on):
    """The person (or the AI) switches an effect: chosen again, it is also tried again."""
    from . import commands, effects_core, view_effects

    why = view_effects.refused() if on else None
    if why:
        commands.tell(tr("{effect} is not drawn here: {why}.", effect=effects_core.NAMES[effect], why=why))
        return False
    if on:
        view_effects.try_again(effect)
    put_effect(effect, on)
    log("%s %s" % (effects_core.NAMES[effect].lower(), "on" if on else "off"))
    apply_all()
    return True


def _toggle_effect(effect, tip):
    from . import effects_core

    def on():
        # (the reflection shows only with its plane: ticked and drawn together)
        return ground_reflection_on() if effect == "mirror" else effect_on(effect)

    return _command(
        effects_core.NAMES[effect], tip, "nav_display", lambda: set_effect(effect, not on())
    )


def _command(text, tip, icon, run):
    class Command:
        def GetResources(self):
            return {"MenuText": text, "ToolTip": tip, "Pixmap": ui_icon_path(icon)}

        def IsActive(self):
            return True

        def Activated(self):
            try:
                run()
            except Exception as exc:
                warn("%s: %s" % (text, exc))

    return Command


def _set_style(name):
    def run():
        put("VisualStyle", name)
        log("visual style: %s" % name)
        apply_all()

    return _command(name, tr("Visual style: {style}", style=name), "nav_display", run)


def _set_env(name):
    def run():
        put("Environment", name)
        log("environment: %s" % name)
        apply_all()

    return _command(name, tr("Environment: {environment} (the 3D view's background and lights)", environment=name), "nav_display", run)


def _set_cam(name):
    return _command(name, tr("Camera: {projection}", projection=name), "nav_display", lambda: set_camera(name))


def _toggle_kind(kind, tip):
    return _command(
        kind,
        tip,
        "nav_display",
        lambda: set_kind(kind, not kind_shown(kind)),
    )


def _toggle_pref(name, text):
    def run():
        put(name, not get(name))
        log("%s %s" % (text.lower(), "on" if get(name) else "off"))
        apply_all()

    return _command(text, text, "nav_display", run)


COMMANDS = {
    "Fission180_StyleShaded": _set_style(tr("Shaded")),
    "Fission180_StyleShadedHidden": _set_style(tr("Shaded with Hidden Edges")),
    "Fission180_StyleShadedVisible": _set_style(tr("Shaded with Visible Edges Only")),
    "Fission180_StyleWireframe": _set_style(tr("Wireframe")),
    "Fission180_StyleWireframeHidden": _set_style(tr("Wireframe with Hidden Edges")),
    "Fission180_StyleWireframeVisible": _set_style(tr("Wireframe with Visible Edges Only")),
    "Fission180_EnvTheme": _set_env(tr("Theme")),
    "Fission180_EnvPhotoBooth": _set_env(tr("Photo Booth")),
    "Fission180_EnvRiverRubicon": _set_env(tr("River Rubicon")),
    "Fission180_EnvCoolLight": _set_env(tr("Cool Light")),
    "Fission180_EnvRimHighlights": _set_env(tr("Rim Highlights")),
    "Fission180_EnvSoftLight": _set_env(tr("Soft Light")),
    "Fission180_EnvSharpHighlights": _set_env(tr("Sharp Highlights")),
    "Fission180_EnvGreyRoom": _set_env(tr("Grey Room")),
    "Fission180_EnvDarkSky": _set_env(tr("Dark Sky")),
    "Fission180_EnvInfinityPool": _set_env(tr("Infinity Pool")),
    "Fission180_EnvTranquilityBlue": _set_env(tr("Tranquility Blue")),
    "Fission180_EnvWarmLight": _set_env(tr("Warm Light")),
    "Fission180_GroundShadow": _toggle_pref("GroundShadow", tr("Ground Shadow")),
    "Fission180_GroundPlane": _toggle_pref("GroundPlane", tr("Ground Plane")),
    "Fission180_GroundReflection": _toggle_effect(
        "mirror", tr("Mirror the bodies in the ground plane")
    ),
    "Fission180_ObjectShadow": _toggle_effect("shadow", tr("Bodies cast shadows on each other")),
    "Fission180_AmbientOcclusion": _toggle_effect(
        "occlusion", tr("Corners and narrow gaps are drawn darker")
    ),
    "Fission180_AntiAliasing": _toggle_effect(
        "samples", tr("Draw edges and curves smoothly, without steps")
    ),
    "Fission180_GroundPlaneOffset": _command(
        tr("Ground Plane Offset"),
        tr("How far below the model the ground lies"),
        "nav_display",
        show_offset,
    ),
    "Fission180_ShowAllObjects": _command(
        tr("Show All"), tr("Show or hide every kind of object"), "nav_display", toggle_all
    ),
    "Fission180_ShowOrigins": _toggle_kind(
        tr("Origins"), tr("Show or hide every origins in the 3D view")
    ),
    "Fission180_ShowAnalysis": _toggle_kind(
        tr("Analysis"), tr("Show or hide every analysis in the 3D view")
    ),
    "Fission180_ShowJoints": _toggle_kind(
        tr("Joints"), tr("Show or hide every joints in the 3D view")
    ),
    "Fission180_ShowJointOrigins": _toggle_kind(
        tr("Joint Origins"), tr("Show or hide every joint origins in the 3D view")
    ),
    "Fission180_ShowSketches": _toggle_kind(
        tr("Sketches"), tr("Show or hide every sketches in the 3D view")
    ),
    "Fission180_ShowConstructionPlanes": _toggle_kind(
        tr("Construction Planes"), tr("Show or hide every construction planes in the 3D view")
    ),
    "Fission180_ShowConstructionAxes": _toggle_kind(
        tr("Construction Axes"), tr("Show or hide every construction axes in the 3D view")
    ),
    "Fission180_ShowConstructionPoints": _toggle_kind(
        tr("Construction Points"), tr("Show or hide every construction points in the 3D view")
    ),
    "Fission180_ShowCanvases": _toggle_kind(
        tr("Canvases"), tr("Show or hide every canvases in the 3D view")
    ),
    "Fission180_ShowMeshBodies": _toggle_kind(
        tr("Mesh Bodies"), tr("Show or hide every mesh bodies in the 3D view")
    ),
    "Fission180_CameraOrthographic": _set_cam(tr("Orthographic")),
    "Fission180_CameraPerspective": _set_cam(tr("Perspective")),
    "Fission180_CameraOrthoFaces": _set_cam(tr("Perspective with Ortho Faces")),
}
