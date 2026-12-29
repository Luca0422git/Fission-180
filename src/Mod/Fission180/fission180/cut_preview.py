# SPDX-License-Identifier: LGPL-2.1-or-later
"""The red see-through volume a command dialog shows while its preview removes material
(Fusion shows a cut in red while you set it up), and the blue see-through copies of the
bodies the Extrude dialog's "Bodies to Cut" row lists while that row is active.

CutPreview(view).show(shape) draws `shape` (global coordinates) in red over the part;
clear() takes it away. BodyHighlight(view).show(shapes) draws each shape in Fission 180's
highlight blue, one node per shape; clear() takes them away. Both are only pictures in
the 3D view: Coin nodes that the dialog owns, never a colour on a real feature, so
nothing can stay behind after OK or Cancel. Mouse clicks go through them (they cannot be
picked).
"""
import FreeCADGui as Gui
from . import drawn_look
from .neon_scene_core import Live

NAME = "Fission180CutPreview"
RED = Live((0.95, 0.20, 0.20), "cut")
GLOW = Live((0.45, 0.05, 0.05), "cut_glow")
TRANSPARENCY = 0.45
EDGE = Live((0.85, 0.08, 0.08), "cut_edge")
# Where the part hides the cut (a hole inside a block), the cut still shows through it, fainter
# (Luca, 2026-11-09: "when im extruding a cut into an object and the cut is occluded by that
# object, i should still be able to see the red of the cut through the walls of that object")
XRAY_NAME = NAME + "XRay"
XRAY_TRANSPARENCY = 0.78
HIGHLIGHT_NAME = "Fission180BodyHighlight"
BLUE = Live((0.247, 0.663, 0.961), "pick")  # theme.ACCENT (#3fa9f5), Fission 180's highlight blue
BLUE_GLOW = Live((0.10, 0.28, 0.45), "pick_glow")
BLUE_TRANSPARENCY = 0.6
BLUE_EDGE = Live((0.20, 0.55, 0.90), "pick_edge")


def _mesh_node(coin, shape, name, color, glow, transparency, edge, shared=None):
    """A see-through copy of `shape` with its outline, clicks going through it. `shared`: a
    dict that keeps the mesh and outline nodes made for the first copy, so a second copy
    (the x-ray layer) draws the same nodes instead of tessellating the shape again."""
    node = coin.SoSeparator()
    node.setName(name)
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE  # clicks reach the faces behind it
    node.addChild(pick)
    # Drawn just in front of the part's own faces where they lie on each other (the walls
    # of the hole), as FreeCAD's own tool preview does.
    offset = coin.SoPolygonOffset()
    offset.factor = -1.0
    offset.units = -1.0
    node.addChild(offset)
    hints = coin.SoShapeHints()
    hints.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING
    hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE  # lit from both sides
    node.addChild(hints)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*color)
    material.emissiveColor.setValue(*glow)
    material.transparency.setValue(transparency)
    node.addChild(material)
    if shared is not None and "coords" in shared:
        coords, faces, outline = shared["coords"], shared["faces"], shared["outline"]
    else:
        size = max(shape.BoundBox.DiagonalLength, 1e-3)
        points, triangles = drawn_look.triangles(shape, max(0.002 * size, 0.005))
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(points), [(p.x, p.y, p.z) for p in points])
        faces = coin.SoIndexedFaceSet()
        index = []
        for a, b, c in triangles:
            index += [a, b, c, -1]
        faces.coordIndex.setValues(0, len(index), index)
        outline = _outline(coin, shape, size, edge)
        if shared is not None:
            shared.update(coords=coords, faces=faces, outline=outline)
    node.addChild(coords)
    node.addChild(faces)
    node.addChild(outline)
    return node


def _outline(coin, shape, size, color):
    """The shape's edges as lines, so its outline reads also where it is inside."""
    sep = coin.SoSeparator()
    style = coin.SoDrawStyle()
    style.lineWidth = 2.0
    sep.addChild(style)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*color)
    material.emissiveColor.setValue(*color)
    sep.addChild(material)
    points, counts = [], []
    for edge in shape.Edges:
        try:
            line = edge.discretize(Deflection=max(0.002 * size, 0.005))
        except Exception:
            continue
        if len(line) < 2:
            continue
        points += [(p.x, p.y, p.z) for p in line]
        counts.append(len(line))
    if counts:
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(points), points)
        sep.addChild(coords)
        lines = coin.SoLineSet()
        lines.numVertices.setValues(0, len(counts), counts)
        sep.addChild(lines)
    return sep


class CutPreview:
    def __init__(self, view=None):
        self.view = view if view is not None else Gui.ActiveDocument.ActiveView
        self.root = None
        self.shape = None  # the shape shown (tests read its BoundBox)

    @property
    def shown(self):
        return self.root is not None

    def show(self, shape):
        """Draw `shape` (a solid in global coordinates) in red, replacing what was shown."""
        from pivy import coin

        shared = {}
        node = _mesh_node(coin, shape, NAME, RED, GLOW, TRANSPARENCY, EDGE, shared)
        try:
            # drawn last, over everything (no depth test): the part's walls do not hide it
            xray = coin.SoAnnotation()
            xray.setName(XRAY_NAME)
            xray.addChild(
                _mesh_node(coin, shape, XRAY_NAME + "Mesh", RED, GLOW, XRAY_TRANSPARENCY, EDGE, shared)
            )
            node.addChild(xray)
        except Exception:
            pass  # (the normal red stays)
        self.clear()
        self.view.getSceneGraph().addChild(node)
        self.root = node
        self.shape = shape

    def clear(self):
        node, self.root = self.root, None
        self.shape = None
        if node is None:
            return
        try:
            self.view.getSceneGraph().removeChild(node)
        except Exception:
            pass  # the view closed with its document: the node went with it


class BodyHighlight:
    """The bodies listed in the Extrude dialog's "Bodies to Cut / Join / Intersect" row,
    drawn as see-through blue copies (with their outlines) while the row is active, so the
    person sees which bodies the extrude will change. show(shapes) replaces what is shown
    (one node per shape, in design coordinates); clear() takes them away."""

    def __init__(self, view=None):
        self.view = view if view is not None else Gui.ActiveDocument.ActiveView
        self.nodes = []

    @property
    def shown(self):
        return bool(self.nodes)

    def show(self, shapes):
        from pivy import coin

        self.clear()
        for shape in shapes:
            try:
                if shape is None or shape.isNull():
                    continue
                node = _mesh_node(
                    coin, shape, HIGHLIGHT_NAME, BLUE, BLUE_GLOW, BLUE_TRANSPARENCY, BLUE_EDGE
                )
            except Exception:
                continue
            self.view.getSceneGraph().addChild(node)
            self.nodes.append(node)

    def clear(self):
        nodes, self.nodes = self.nodes, []
        for node in nodes:
            try:
                self.view.getSceneGraph().removeChild(node)
            except Exception:
                pass  # the view closed with its document: the node went with it


def find(view=None, name=NAME):
    """The cut preview nodes (or, with name=HIGHLIGHT_NAME, the body highlight nodes) in
    the view's scene (tests: nothing may be left behind)."""
    try:
        view = view if view is not None else Gui.ActiveDocument.ActiveView
        root = view.getSceneGraph()
    except Exception:
        return []
    return [
        root.getChild(i)
        for i in range(root.getNumChildren())
        if root.getChild(i).getName().getString() == name
    ]


def find_highlights(view=None):
    return find(view, HIGHLIGHT_NAME)
