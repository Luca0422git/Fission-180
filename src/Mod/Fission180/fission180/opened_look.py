# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design saved without a window opens showing its parts, as one saved here does.

What a design shows is kept in its file's GuiDocument.xml, which only a window writes. A
design saved without one (an AI working through the headless MCP server, a script run with
FreeCAD's command line, the golden builder, the designs SciForge's tests saved) has none, and
FreeCAD's restore then hides every body and shows its sketches: opened, the design showed
Sketch 1 alone, no part (fixtures/before_rename_box.FCStd, files bug hunt 2026-12-18).

Here: once such a design is opened (doc_opened), every body with a solid that the design
does not use up shows (its Tip) with the components it is in, and the sketches its steps were
made from are hidden, as Fusion shows a design (a sketch no step uses stays shown). The design is not marked as
changed. A design that has its GuiDocument.xml keeps what it was saved with.

    saved_without_window(path)   True for such a file (plain Python, unit tested)
    show_parts(doc)              the bodies and sketches as above; how many changed
"""

import os
import zipfile

GUI_FILE = "GuiDocument.xml"


def saved_without_window(path):
    """True when the design file at `path` holds no window state (no GuiDocument.xml).
    False when it does, when it is no design file or cannot be read."""
    try:
        if not path or not os.path.isfile(path):
            return False
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
        return "Document.xml" in names and GUI_FILE not in names
    except Exception:
        return False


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


def show_parts(doc):
    """Show the design's parts and hide the sketches its steps used. Returns how many
    objects changed. Never raises."""
    changed = 0
    try:
        from . import bodies, body_visibility, components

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
                if not body_visibility.body_shown(body):
                    body_visibility.show_body(body, True)
                    changed += 1
                # (a part in a hidden component is not drawn, and a storyboard, which starts
                # with the design's eyes, made an empty exploded view: drawing hunt 2026-12-22)
                for one in components.ancestors(body):
                    vobj = one.ViewObject
                    if vobj is not None and not vobj.Visibility:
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
        if not saved_without_window(getattr(doc, "FileName", "")):
            return
        import FreeCADGui as Gui

        gdoc = Gui.getDocument(doc.Name)
        was = gdoc.Modified if gdoc is not None else True
        changed = show_parts(doc)
        if gdoc is not None and not was and gdoc.Modified:
            gdoc.Modified = False
        if changed:
            from . import log

            log("%s was saved without a window: its parts are shown" % doc.Label)
    except Exception as exc:
        from . import warn

        warn("opened design: %s" % exc)


def _generative(doc):
    """Generative Design's outcomes whose study was undone go (generative.drop_orphans); a design without any loads nothing for it."""
    try:
        if any(o.Name.startswith("GenOutcome") for o in doc.Objects):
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
    except Exception as exc:
        from . import warn

        warn("opened design: %s" % exc)
