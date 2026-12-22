# SPDX-License-Identifier: LGPL-2.1-or-later
"""Simulate's drawing keeps its nodes from one tick to the next (manufacture_view.show_simulation)
and draws exactly what it drew when it made them again every tick (and the stock's sides); run without a window by
Fission180Tests/unit/test_manufacture_sim_view_freecad.py (a scene of its own stands for the
3D view). Prints "sim view check BAD <what>" for every failed check and "sim view check done
<n>" at the end."""

import FreeCAD as App
import numpy as np
from pivy import coin

from fission180 import manufacture_sim as sim
from fission180 import manufacture_view as mv

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("sim view check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def main():
    try:
        _checks()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "raised %s" % exc)
    print("sim view check done %d" % _count[0], flush=True)


def _old_part(stock, tool, position):
    """The simulation's part as show_simulation made it on every tick before (the reference)."""
    heights = stock.heights
    ny, nx = heights.shape
    sy = max(1, int(-(-ny // mv.SIM_GRID)))
    sx = max(1, int(-(-nx // mv.SIM_GRID)))
    grid = heights[::sy, ::sx]
    rows, cols = grid.shape
    x0, y0 = stock.box[0] + 0.5 * stock.cell, stock.box[1] + 0.5 * stock.cell
    points = []
    values = grid.tolist()
    # (and one row all round on the box's underside: the stock's sides)
    under = stock.bottom
    xs = [stock.box[0]] + [x0 + ix * sx * stock.cell for ix in range(cols)] + [stock.box[3]]
    points += [(x, stock.box[1], under) for x in xs]
    for iy in range(rows):
        y = y0 + iy * sy * stock.cell
        row = [under] + values[iy] + [under]
        points += [(x, y, z) for x, z in zip(xs, row)]
    points += [(x, stock.box[4], under) for x in xs]
    rows, cols = rows + 2, cols + 2
    sep = coin.SoSeparator()
    look = coin.SoMaterial()
    look.diffuseColor.setValue(0.80, 0.68, 0.45)
    sep.addChild(look)
    hints = coin.SoShapeHints()
    hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
    hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE
    hints.creaseAngle = 0.6
    sep.addChild(hints)
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(points), points)
    sep.addChild(coords)
    mesh = coin.SoQuadMesh()
    mesh.verticesPerRow = cols
    mesh.verticesPerColumn = rows
    sep.addChild(mesh)
    sep.addChild(mv._lines(mv._box_edges(stock.box), (0.45, 0.38, 0.25), 1.0))
    if tool is not None and position is not None:
        radius = float(tool["diameter"]) / 2.0
        length = max(float(tool.get("flute_length") or 10.0), 2.0 * radius) * 1.6
        tool_sep = coin.SoSeparator()
        colour = coin.SoMaterial()
        colour.diffuseColor.setValue(0.85, 0.85, 0.88)
        tool_sep.addChild(colour)
        move = coin.SoTranslation()
        move.translation.setValue(position[0], position[1], position[2] + length / 2.0)
        tool_sep.addChild(move)
        turn = coin.SoRotation()
        turn.rotation.setValue(coin.SbRotation(coin.SbVec3f(0, 1, 0), coin.SbVec3f(0, 0, 1)))
        tool_sep.addChild(turn)
        cylinder = coin.SoCylinder()
        cylinder.radius = radius
        cylinder.height = length
        tool_sep.addChild(cylinder)
        sep.addChild(tool_sep)
    return sep


def _walk(node, out, depth=0):
    """What a part draws, as text: node types in order and every field that matters."""
    out.append("%s%s" % ("  " * depth, node.getTypeId().getName().getString()))
    if isinstance(node, coin.SoCoordinate3):
        values = [node.point[i].getValue() for i in range(node.point.getNum())]
        out.append(np.array(values, dtype=np.float32).tobytes().hex())
    elif isinstance(node, coin.SoTranslation):
        out.append(repr(node.translation.getValue().getValue()))
    elif isinstance(node, coin.SoCylinder):
        out.append(repr((node.radius.getValue(), node.height.getValue())))
    elif isinstance(node, coin.SoQuadMesh):
        out.append(repr((node.verticesPerRow.getValue(), node.verticesPerColumn.getValue())))
    elif isinstance(node, coin.SoMaterial):
        out.append(repr(node.diffuseColor[0].getValue()))
    if isinstance(node, coin.SoGroup):
        for i in range(node.getNumChildren()):
            _walk(node.getChild(i), out, depth + 1)
    return out


class _Doc:
    Name = "sim_view_check"


class _Frame:
    placement = App.Placement(App.Vector(1, 2, 3), App.Rotation(App.Vector(0, 0, 1), 30))


def _checks():
    scene = coin.SoSeparator()

    class View:
        def getSceneGraph(self):
            return scene

    view = View()
    mv._view = lambda doc: view
    tools = ({"diameter": 6.0, "flute_length": 20.0}, {"diameter": 3.0}, None)
    sep_before = None
    kept_ticks = 0
    for box in ([0, 0, 0, 100, 80, 20], [0, 0, 0, 300, 200, 30], [-5, 3, 0, 40, 25, 8]):
        stock = sim.Stock(box)
        rng = np.random.RandomState(len(box) + int(box[3]))
        for k in range(12):
            stock.heights[:, :] = rng.uniform(box[2] + 1, box[5], stock.heights.shape)
            tool = tools[(k // 4) % 3]
            position = (10.0 + k, 10.5, 5.25) if k != 6 else None
            mv.show_simulation(_Doc, _Frame, stock, tool, position)
            part = mv.STATE["parts"]["simulation"]
            same = _walk(part, []) == _walk(_old_part(stock, tool, position), [])
            _print(same, "box %s tick %d: drawn as before" % (box, k))
            root = mv.STATE["root"]
            _print(root.findChild(part) == root.getNumChildren() - 1, "the part is drawn last")
            if part is sep_before:
                kept_ticks += 1
            sep_before = part
            if k == 3:  # another part set meanwhile: the simulation is put last again
                mv.show_marks(_Doc, _Frame, [[App.Vector(0, 0, 0), App.Vector(1, 1, 1)]])
            if k == 8:
                mv.drop("simulation")  # dropped: made again at the next tick
                _print("simulation" not in mv.STATE["parts"], "dropped")
    _print(kept_ticks >= 25, "the nodes were kept from tick to tick (%d of 36)" % kept_ticks)
    mv.clear()
