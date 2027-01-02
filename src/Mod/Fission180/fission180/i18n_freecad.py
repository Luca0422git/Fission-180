# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD's own names inside a design stay English in every language (docs/fission180/dev/languages-neutral.md).

In a German window FreeCAD itself calls a new design "Unbenannt", a body's planes "XY-Ebene", a drawing's front view
"Vorne", and writes the names of the unit systems into every design in German: the same design is another file
there, and a value taken from one design ("Standard (mm, kg, s, °)") is refused by another. Those few words, and no
others, get a translator of ours that answers with the English. It is asked before FreeCAD's own."""

import struct

# (Qt's name of the place in the program, the words): what FreeCAD puts into a design
WORDS = {
    "QObject": "Unnamed|Body|N/A|Not supported",
    "App::LocalCoordinateSystem": "X-axis|Y-axis|Z-axis|XY-plane|XZ-plane|YZ-plane|Origin",
    "App::OriginGroupExtension": "Origin",
    "Assembly::AssemblyLink": "Joints",
    "UnitsApi": "Standard (mm, kg, s, °)|MKS (m, kg, s, °)|US customary (in, lb)|Imperial decimal (in, lb)|"
    "Building Euro (cm, m², m³)|Building US (ft-in, sqft, cft)|Metric small parts & CNC (mm, mm/min)|"
    "Imperial for Civil Eng (ft, lb, mph)|FEM (mm, N, s)|Meter decimal (m, m², m³)",
    "draft": "Layers|mirrored",
    "DrawPage": "Page",
    "DrawSVGTemplate": "Template",
    "DrawProjGroupItem": "Front|Left|Right|Rear|Top|Bottom|FrontTopLeft|FrontTopRight|FrontBottomLeft|"
    "FrontBottomRight|View",
    "DrawViewSection": "Section",
    "DrawViewDetail": "Detail",
    "DrawViewDimension": "Dimension",
    "DrawViewDimimension": "Dimension",
    "DrawViewDimExtent": "DimExtent",
    "DrawViewBalloon": "Balloon",
    "DrawViewAnnotation": "Annotation",
    "DrawViewSymbol": "Symbol",
    "DrawViewImage": "Image",
    "DrawViewDraft": "DraftView",
    "DrawViewArch": "BIM view",
    "DrawViewSpreadsheet": "Sheet",
    "DrawLeaderLine": "LeaderLine",
    "DrawRichAnno": "RichTextAnnotation",
    "DrawTileWeld": "TileWeld",
    "DrawHatch": "Hatch",
    "DrawGeomHatch": "GeomHatch",
}
# one word of each of FreeCAD's files of translations: German again when that file was opened after ours
_PROBES = (
    ("App::LocalCoordinateSystem", "XY-plane"),
    ("UnitsApi", "Meter decimal (m, m², m³)"),
    ("QObject", "Body"),
    ("DrawPage", "Page"),
    ("Assembly::AssemblyLink", "Joints"),
    ("draft", "mirrored"),
)
_state = {"translator": None}


def _hash(data):
    h = 0
    for byte in data:
        h = (h << 4) + byte
        g = h & 0xF0000000
        if g:
            h ^= g >> 24
        h &= ~g & 0xFFFFFFFF
    return h or 1


def qm(words=WORDS):
    """The words as a file of translations in Qt's own form (.qm), each one "translated" into itself."""
    messages, places = b"", []
    for context, texts in words.items():
        for text in texts.split("|"):
            source, there = text.encode("utf-8"), text.encode("utf-16-be")
            places.append((_hash(source), len(messages)))
            messages += b"\x03" + struct.pack(">I", len(there)) + there
            for tag, data in ((b"\x06", source), (b"\x07", context.encode("utf-8"))):
                messages += tag + struct.pack(">I", len(data)) + data
            messages += b"\x01"
    hashes = b"".join(struct.pack(">II", *place) for place in sorted(places))
    magic = bytes.fromhex("3cb86418caef9c95cd211cbf60a1bddd")
    return magic + b"".join(t + struct.pack(">I", len(d)) + d for t, d in ((b"\x42", hashes), (b"\x69", messages)))


def keep():
    """FreeCAD's names in a design are English from now on. Called at the start and wherever a part of FreeCAD that
    brings its own translations is loaded (drawings, assemblies); nothing happens while they are English already."""
    from PySide import QtCore

    app = QtCore.QCoreApplication.instance()
    if app is None or all(app.translate(place, word) == word for place, word in _PROBES):
        return False
    ours = _state["translator"]
    if ours is None:
        ours, data = QtCore.QTranslator(), qm()
        if not ours.load(data):
            raise RuntimeError("Qt did not take the English names")
        _state.update(translator=ours, data=data)  # (Qt reads in our bytes: they must stay)
    else:
        app.removeTranslator(ours)  # (the one put in last is asked first)
    app.installTranslator(ours)
    return True


class _Watch:
    """A new design, a new step: FreeCAD may have loaded more translations since the last one."""

    def slotOpenTransaction(self, _doc, _name):
        keep_safely()

    def slotCreatedDocument(self, _doc):
        keep_safely()


def keep_safely():
    try:
        keep()
    except Exception as exc:
        import FreeCAD

        FreeCAD.Console.PrintWarning("[Fission 180] FreeCAD's names in English: %s\n" % exc)


def install():
    import FreeCAD

    keep_safely()
    if "watch" not in _state:
        _state["watch"] = _Watch()
        FreeCAD.addDocumentObserver(_state["watch"])
