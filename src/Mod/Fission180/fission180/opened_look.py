# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design saved without a window opens showing its parts, as one saved here does.

What a design shows is kept in its file's GuiDocument.xml, which only a window writes. A
design saved without one (an AI working through the headless MCP server, a script run with
FreeCAD's command line, the golden builder, the designs SciForge's tests saved) has none, and
FreeCAD's restore then hides every body and shows its sketches: opened, the design showed
Sketch 1 alone, no part (fixtures/before_rename_box.FCStd, files bug hunt 2026-12-18).

Here: once such a design is opened (doc_opened), every body with a solid that the design
does not use up shows (its Tip) with the components it is in, and the sketches its steps were
made from are hidden, as Fusion shows a design (a sketch no step uses stays shown). What was hidden on purpose stays
hidden: Document.xml says so of each object, and only there, since FreeCAD's restore changes it (the shapes that a
Partdown design only cuts with lay over its parts, and the solid that a copied body begins with, 2026-12-24). The design is not marked as
changed. A design that has its GuiDocument.xml keeps what it was saved with.

    saved_without_window(path)   True for such a file (plain Python, unit tested)
    hidden_in(path)              the names of the objects that the file says are hidden (the same)
    show_parts(doc, hidden)      the bodies and sketches as above; how many changed
"""

import os
import struct
import xml.etree.ElementTree as ET
import zipfile

GUI_FILE = "GuiDocument.xml"


def saved_without_window(path):
    """True when the design file at `path` holds no window state (no GuiDocument.xml).
    False when it does, when it is no design file or cannot be read."""
    try:
        if not path or not os.path.isfile(path) or GUI_FILE.encode() in _directory(path):
            return False
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
        return "Document.xml" in names and GUI_FILE not in names
    except Exception:
        return False


def _directory(path):
    """The list of files at the end of a design file, as it is written there: the names are in it one after the
    other. (Python's zipfile makes an object of each, and a big design has thousands.) b"" where it is not
    told so simply."""
    with open(path, "rb") as file:
        size = file.seek(0, os.SEEK_END)
        file.seek(max(0, size - 65557))  # (its last record, with a comment of the greatest length)
        end = file.read()
        at = end.rfind(b"PK\x05\x06")
        if at < 0 or len(end) < at + 22:
            return b""
        length, start = struct.unpack("<II", end[at + 12 : at + 20])
        if start + length > size:
            return b""  # (a file of more than 4 GB says it elsewhere)
        file.seek(start)
        return file.read(length)


def hidden_in(path):
    """The names of the objects that the design file at `path` was saved with hidden. Never raises."""
    out, data = set(), False
    try:
        with zipfile.ZipFile(path) as archive, archive.open("Document.xml") as document:
            for event, item in ET.iterparse(document, events=("start", "end")):
                if event == "start":
                    data = data or item.tag == "ObjectData"  # (a list of all objects stands before it)
                elif data and item.tag == "Object":
                    for prop in item.iter("Property"):
                        if prop.get("name") == "Visibility":
                            value = prop.find("Bool")
                            if value is not None and value.get("value") == "false":
                                out.add(item.get("name"))
                            break
                    item.clear()
    except Exception as exc:
        from . import warn

        warn("opened design: what is hidden in it could not be read: %s" % exc)
    return out


def _used_sketches(body):
    """The sketches of `body` a step of it was made from (its Profile)."""
    used = []
    for obj in getattr(body, "Group", []) or []:
        profile = getattr(obj, "Profile", None)
        try:
            sketch = profile[0] if profile else None
        except Exception:
            sketch = None
        if sketch is not None and getattr(sketch, "TypeId", "").startswith("Sketcher::"):
            used.append(sketch)
    return used


def show_parts(doc, hidden=()):
    """Show the design's parts and hide the sketches its steps used; hidden: the names of what
    was hidden on purpose. Returns how many objects changed. Never raises."""
    changed = 0
    try:
        from . import bodies, body_visibility, components

        for name in hidden:  # (FreeCAD reads it from the file, and shows it again: a solid that a body begins with)
            obj = doc.getObject(name)
            vobj = obj.ViewObject if obj is not None else None
            if vobj is not None and vobj.Visibility:
                vobj.Visibility = False
                changed += 1
        gone = set(bodies.unlisted(doc))
        for body in bodies.list_bodies(doc):
            try:
                if body.Name in gone or not bodies.has_solid(body):
                    continue
                for sketch in _used_sketches(body):
                    vobj = sketch.ViewObject
                    if vobj is not None and vobj.Visibility:
                        vobj.Visibility = False
                        changed += 1
                if body.Name in hidden:
                    continue
                if not body_visibility.body_shown(body):
                    body_visibility.show_body(body, True)
                    changed += 1
                # (a part in a hidden component is not drawn, and a storyboard, which starts
                # with the design's eyes, made an empty exploded view: drawing hunt 2026-12-22)
                for one in components.ancestors(body):
                    vobj = one.ViewObject
                    if vobj is not None and not vobj.Visibility and one.Name not in hidden:
                        vobj.Visibility = True
                        changed += 1
            except Exception as exc:
                from . import warn

                warn("opened design: %s: %s" % (getattr(body, "Label", "?"), exc))
    except Exception as exc:
        from . import warn

        warn("opened design: %s" % exc)
    return changed


def _opened(doc):
    try:
        path = getattr(doc, "FileName", "")
        if not saved_without_window(path):
            return
        import FreeCADGui as Gui

        gdoc = Gui.getDocument(doc.Name)
        was = gdoc.Modified if gdoc is not None else True
        changed = show_parts(doc, hidden_in(path))
        if gdoc is not None and not was and gdoc.Modified:
            gdoc.Modified = False
        if changed:
            from . import log

            log("%s was saved without a window: its parts are shown" % doc.Label)
    except Exception as exc:
        from . import warn

        warn("opened design: %s" % exc)


def _generative(doc, among=None):
    """Generative Design's outcomes whose study was undone go (generative.drop_orphans); a design without any loads nothing for it."""
    try:
        if any(o.Name.startswith("GenOutcome") for o in (doc.Objects if among is None else among)):
            from . import generative

            generative.drop_orphans(doc)
    except Exception as exc:
        from . import warn

        warn("opened design: %s" % exc)


def install():
    """Watch the designs opened (once). Never raises."""
    try:
        import FreeCAD as App

        if App.GuiUp:
            from . import doc_opened

            doc_opened.on_opened(_opened)
            doc_opened.on_opened(_generative)
            doc_opened.on_copied(_generative)
    except Exception as exc:
        from . import warn

        warn("opened design: %s" % exc)
