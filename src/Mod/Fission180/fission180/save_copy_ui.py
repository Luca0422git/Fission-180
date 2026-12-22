# SPDX-License-Identifier: LGPL-2.1-or-later
"""Right-click a component > Save Copy As: the component saved as a design of its own, with its
bodies, sketches and every step (Fusion: "Save Copy As" makes a new design from a component; the
design it was in keeps its own, unlinked). Also Save As Latest for the File menu (an older version
opened from Version History becomes the newest: versions_ui.promote).

What the component takes from outside it (a sketch put on another component's face) keeps the
shape it had; a part of the design its steps cannot do without comes along hidden. Joints are not
copied: the components stay where they stand."""

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, commands, components, design_insert, design_paste, log, ui_icon_path, warn

TITLE = "Save Copy As"
TEMP = "Fission180ExportCopy"  # (a design of ours: not listed to the AI, no tab)


def _inner(component):
    """What stands directly in the component: its components, bodies and own sketches."""
    skip = ("App::Origin", "App::LocalCoordinateSystem")
    return [
        o
        for o in component.Group
        if o.TypeId not in skip and not (components.is_body(o) and bodies.is_bare(o))
    ]


def copy_to_design(component):
    """(a new hidden design holding a copy of what is in `component`, labels of the parts of the
    old design that had to come along hidden). ValueError with the reason when there is nothing
    to save. The caller saves and closes it."""
    if not components.is_component(component):
        raise ValueError("Select a component first.")
    sources = _inner(component)
    if not sources:
        raise ValueError("%s is empty: there is nothing to save." % component.Label)
    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    new = App.newDocument(TEMP, component.Label, True)
    try:
        copies = new.copyObject(sources, True)
        copies = list(copies) if isinstance(copies, (list, tuple)) else [copies]
        for source, copied in zip(sources, copies):
            holder = components.container_of(copied)
            if holder is not None and holder not in copies:
                holder.removeObject(copied)
            if components.is_component(copied):
                components.mark(copied)
            design_paste._same_labels(source, copied)
        hidden = _leave_outside(new, copies)
        new.recompute()
        return new, hidden
    except Exception:
        App.closeDocument(new.Name)
        raise
    finally:
        design_insert.keep_active(active)


def _leave_outside(new, copies):
    """FreeCAD copies along what the copied steps refer to: other components' parts go again
    where only a reference took them (it keeps its shape); what a step needs stays, hidden.
    Returns the labels of those."""
    extra = [o for o in design_insert.top_level(new) if o not in copies]
    if not extra:
        return []
    inside = set()
    for top in extra:
        inside |= _names_in(top)
    for obj in new.Objects:
        if components.is_reference(obj) and obj.Name not in inside:
            source, _subs = components.reference_source(obj)
            if source is not None and source.Name in inside:
                obj.Source = None
    new.recompute()
    kept = []
    for top in extra:
        users = {u.Name for n in _names_in(top) for u in new.getObject(n).InList} - inside
        if users:
            top.Visibility = False
            kept.append(top.Label)
        elif components.is_component(top):
            components.remove(new, top, _top=False)
        else:
            bodies.remove_body(top)
    return kept


def _names_in(top):
    """Names of a body or component and of everything it holds."""
    names, todo = set(), [top]
    while todo:
        obj = todo.pop()
        if obj is None or obj.Name in names:
            continue
        names.add(obj.Name)
        todo += list(getattr(obj, "Group", []) or [])
        todo += [getattr(obj, "Origin", None)] + list(getattr(obj, "OriginFeatures", []) or [])
    return names


def save_copy_to(component, path):
    """The component saved as the design `path` (its version 1). Returns the message for the
    person; ValueError with the reason when it cannot."""
    from . import versions_ui

    new, hidden = copy_to_design(component)
    try:
        if not versions_ui.save_hidden(new, path, "Saved as a copy of %s" % component.Label):
            return ""
    finally:
        name = new.Name
        if name in App.listDocuments():
            App.closeDocument(name)
    text = "%s is saved as a design of its own." % component.Label
    if hidden:
        text += " It uses %s: that came along, hidden." % ", ".join(hidden)
    log("%s: %s -> %s" % (TITLE, component.Label, path))
    return text


def start(component=None):
    """The Save dialog for a copy of the component (the selected one)."""
    component = component or _selected()
    if component is None:
        commands.tell("Select a component first: %s saves it as a design of its own." % TITLE)
        return None
    if not commands.finish_open_dialog():
        return None
    from . import versions_ui

    doc_name, name = component.Document.Name, component.Name
    dialog = versions_ui.SaveDialog(component.Document, save_as=True)
    dialog.setWindowTitle(TITLE)
    dialog.name.setText(component.Label)

    def save():
        try:
            doc = App.getDocument(doc_name) if doc_name in App.listDocuments() else None
            again = doc.getObject(name) if doc is not None else None
            if again is None:
                commands.tell("The component was deleted before it could be saved.")
                return
            text = save_copy_to(again, dialog.result_path)
            if text:
                commands.tell(text)
        except Exception as exc:
            warn("%s: %s" % (TITLE, exc))
            commands.tell("The copy was not saved: %s" % exc)

    dialog.accepted.connect(save)
    versions_ui._show(dialog, "savecopy:" + doc_name)
    return dialog


def _selected():
    for sel in Gui.Selection.getSelection():
        comp = components.component_of(sel)
        if comp is not None:
            return comp
    return components.active_component()


class SaveCopyAsCommand:
    def GetResources(self):
        return {
            "MenuText": TITLE,
            "ToolTip": "Save the selected component as a new design of its own",
            "Pixmap": ui_icon_path("qa_save"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            start()
        except Exception as exc:
            warn("%s: %s" % (TITLE, exc))


class SaveAsLatestCommand:
    def GetResources(self):
        return {
            "MenuText": "Save As Latest",
            "ToolTip": "Make the older version that is open the newest one; the later versions "
            "stay in the history",
            "Pixmap": ui_icon_path("qa_save"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            from . import versions_ui

            doc = App.ActiveDocument
            older = versions_ui.version_of(doc)
            if not older:
                commands.tell(
                    "This is the newest version already. To go back to an older one: File > "
                    "Version History, Open it, then Save As Latest."
                )
                return
            if not commands.finish_open_dialog():
                return
            path, number = older
            versions_ui.promote(path, versions_ui.number_to_info(path, number), from_doc=doc)
        except Exception as exc:
            warn("Save As Latest: %s" % exc)


COMMANDS = {
    "Fission180_SaveCopyAs": SaveCopyAsCommand,
    "Fission180_SaveAsLatest": SaveAsLatestCommand,
}
