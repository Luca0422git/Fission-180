# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 Quest spike (W1): real designs -> plain-Coin .iv scenes the spike can draw.
#
# Runs inside real FreeCAD (GUI: the view providers build the 3D view's scene graph):
#   F180_SCENES_OUT=DIR F180_SCENES_IN="a.FCStd b.FCStd" F180_COIN_TYPES=coin_node_types.txt \
#       xvfb-run -a .fission180-cache/freecad/squashfs-root/AppRun freecad export_scenes.py
#
# The 3D view's scene graph is copied node by node. A node plain Coin knows (F180_COIN_TYPES: the
# type names a Coin without FreeCAD registers) is copied as it is. A FreeCAD node becomes its nearest
# plain-Coin ancestor (SoBrepFaceSet -> SoIndexedFaceSet, SoFCSelection -> SoGroup, SoFCTransform ->
# SoTransform, ...) with the fields both have; a FreeCAD node kit (SoShapeScale, ...) is dropped (an SoInfo keeps its place, so
# an SoSwitch still shows the same child). Writes NAME.iv per design and scenes.json (counts, what
# was converted and dropped).
import json
import os
import traceback
from collections import Counter

import FreeCAD as App
import FreeCADGui as Gui
from pivy import coin
from PySide import QtCore, QtWidgets

OUT = os.environ["F180_SCENES_OUT"]
INPUTS = os.environ["F180_SCENES_IN"].split()
KNOWN = set(open(os.environ["F180_COIN_TYPES"]).read().split())
RESULT = {"scenes": [], "errors": []}


def type_name(t):
    return t.getName().getString()


def known_ancestor(t):
    while not t.isBad():
        if type_name(t) in KNOWN:
            return t
        t = t.getParent()
    return None


def coin_class(t):
    return getattr(coin, "So" + type_name(t), None)


class Converter:
    def __init__(self):
        self.converted = Counter()
        self.dropped = Counter()
        self.memo = {}

    def copy_fields(self, src, dst):
        data = dst.getFieldData()
        if data is None:
            return
        for i in range(data.getNumFields()):
            name = data.getFieldName(i).getString()
            sf = src.getField(name)
            df = dst.getField(name)
            if sf is None or df is None or sf.isDefault():
                continue
            try:
                value = sf.get()
                if hasattr(value, "getString"):  # (this pivy returns an SbString)
                    value = value.getString()
                df.set(value)
            except Exception:
                self.dropped["field %s.%s" % (type_name(src.getTypeId()), name)] += 1

    def convert(self, node):
        key = None
        try:
            key = int(node.this)
        except Exception:
            pass
        if key is not None and key in self.memo:
            return self.memo[key]
        t = node.getTypeId()
        name = type_name(t)
        anc = known_ancestor(t)
        new = None
        if anc is not None:
            anc_name = type_name(anc)
            is_group = anc.isDerivedFrom(coin.SoGroup.getClassTypeId())
            is_shape = anc.isDerivedFrom(coin.SoShape.getClassTypeId())
            cls = coin_class(anc)
            is_kit = anc.isDerivedFrom(coin.SoBaseKit.getClassTypeId())
            # (a FreeCAD node kit, e.g. the screen-sized arrows of SoShapeScale or the placement
            # indicator, has no plain-Coin equivalent worth keeping: dropped)
            if cls is not None and anc.canCreateInstance() and (anc_name == name or not is_kit):
                new = cls()
                if anc_name != name:
                    self.converted["%s -> %s" % (name, anc_name)] += 1
                self.copy_fields(node, new)
                if is_group and node.isOfType(coin.SoGroup.getClassTypeId()):
                    for i in range(node.getNumChildren()):
                        child = self.convert(node.getChild(i))
                        if child is None:
                            child = coin.SoInfo()
                            child.string = "dropped"
                        new.addChild(child)
        if new is None:
            self.dropped[name] += 1
        if key is not None:
            self.memo[key] = new
        return new


def count_primitives(root):
    action = coin.SoGetPrimitiveCountAction(coin.SbViewportRegion(1000, 1000))
    action.apply(root)
    return {"triangles": action.getTriangleCount(), "lines": action.getLineCount(), "points": action.getPointCount()}


def export(path):
    doc = App.openDocument(path)
    Gui.ActiveDocument = Gui.getDocument(doc.Name)
    view = Gui.getDocument(doc.Name).ActiveView
    source = view.getSceneGraph()
    conv = Converter()
    root = conv.convert(source)
    sep = coin.SoSeparator()
    sep.addChild(root)
    name = os.path.splitext(os.path.basename(path))[0]
    out = os.path.join(OUT, name + ".iv")
    output = coin.SoOutput()
    output.setBinary(True)  # (Coin's binary .iv: a third of the text's size, faster to read)
    output.openFile(out)
    coin.SoWriteAction(output).apply(sep)
    output.closeFile()
    bbox = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(1000, 1000))
    bbox.apply(sep)
    box = bbox.getBoundingBox()
    lo, hi = box.getMin(), box.getMax()
    info = {
        "name": name,
        "source": os.path.relpath(path, os.environ.get("F180_REPO", "/")),
        "file": out,
        "bytes": os.path.getsize(out),
        "objects": len(doc.Objects),
        "primitives": count_primitives(sep),
        "bbox_mm": [list(lo.getValue()), list(hi.getValue())],
        "converted": dict(conv.converted),
        "dropped": dict(conv.dropped),
    }
    RESULT["scenes"].append(info)
    print("[Fission 180] scene %s: %s" % (name, json.dumps(info["primitives"])))
    App.closeDocument(doc.Name)


def run():
    try:
        os.makedirs(OUT, exist_ok=True)
        for path in INPUTS:
            try:
                export(path)
            except Exception:
                RESULT["errors"].append({"file": path, "error": traceback.format_exc()})
                print("[Fission 180] scene export failed for %s" % path)
                traceback.print_exc()
    finally:
        with open(os.path.join(OUT, "scenes.json"), "w") as f:
            json.dump(RESULT, f, indent=1)
        QtCore.QTimer.singleShot(0, QtWidgets.QApplication.instance().quit)


def start():
    def look():
        main = Gui.getMainWindow()
        if main is not None and main.isVisible():
            QtCore.QTimer.singleShot(0, run)
        else:
            QtCore.QTimer.singleShot(200, look)

    QtCore.QTimer.singleShot(0, look)


start()
