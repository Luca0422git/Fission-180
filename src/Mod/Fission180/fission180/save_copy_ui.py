# SPDX-License-Identifier: LGPL-2.1-or-later
"""Right-click a component > Save Copy As: the component saved as a design of its own, with its
bodies, sketches and every step (Fusion: "Save Copy As" makes a new design from a component; the
design it was in keeps its own, unlinked). Also Save As Latest for the File menu (an older version
opened from Version History becomes the newest: versions_ui.promote).

What the component takes from outside it (a sketch put on another component's face) keeps the
shape it had; a part of the design its steps cannot do without comes along hidden. The joints
between its parts come along (joints_copy.py); one to a component outside it cannot, and is
named."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from . import (
    bodies,
    commands,
    components,
    design_insert,
    design_paste,
    design_sync,
    electronics_board3d,
    electronics_carry,
    joints_carry,
    joints_copy,
    log,
    ui_icon_path,
    warn,
)
from .i18n import tjoin, tr

TITLE = tr("Save Copy As")
TEMP = "Fission180ExportCopy"  # (a design of ours: not listed to the AI, no tab)


def _inner(component):
    """What stands directly in the component: its components, bodies and own sketches."""
    skip = ("App::Origin", "App::LocalCoordinateSystem")
    return [
        o
        for o in component.Group
        if o.TypeId not in skip and not (components.is_body(o) and bodies.is_bare(o))
    ]


def why_not(component):
    """Why the component cannot be saved as a design now ("" when it can)."""
    if not components.is_component(component):
        return tr("Select a component first.")
    if not _inner(component):
        return tr("{component} is empty: there is nothing to save.", component=component.Label)
    return design_insert.busy_reason(component)


class Left(list):
    """The labels of the joints that were left out; `words`: other sentences for the person."""

    words = ()


def copy_to_design(component, sources=None):
    """(a new hidden design holding a copy of what is in `component` (or only of `sources`: bodies of it), labels of the parts of the
    old design that had to come along hidden, labels of the joints that were left out).
    ValueError with the reason when there is nothing to save. The caller saves and closes it."""
    why = why_not(component) if sources is None else ""
    if why:
        raise ValueError(why)
    # (a circuit board stays a component of the new design, so that it follows the circuit that goes along)
    board = sources is None and electronics_board3d.owner_of(component) is not None
    sources = [component] if board else sources or _inner(component)
    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    new = App.newDocument(TEMP, component.Label, True)
    try:
        # (from a design that has another one inserted anywhere, FreeCAD copies only into a
        # design that has a file: a name for one, never written, is enough)
        folder = os.path.dirname(component.Document.FileName) or tempfile.gettempdir()
        new.FileName = os.path.join(folder, TEMP + ".FCStd")
        copies, names = design_sync.copy_all(new, sources)
        for comp in design_insert.linked_components(component.Document):
            if comp.Name in names:
                there = new.getObject(names[comp.Name])
                design_sync.set_linked_file(there, design_insert.source_path(comp))
        for source, copied in zip(sources, copies):
            holder = components.container_of(copied)
            if holder is not None and holder not in copies:
                holder.removeObject(copied)
            if components.is_component(copied):
                components.mark(copied)
            design_paste._same_labels(source, copied)
        if board:
            copies[0].Placement = App.Placement()
        design_sync.settle_over(component.Document, new, names)
        hidden = _leave_outside(new, copies)
        with electronics_carry.together() as words:
            electronics_carry.carry(zip(sources, copies), None, ())
        new.recompute()
        inside = _names_in(component)
        if board:
            left = Left(joints_copy.split(component, inside)[1])
            joints_carry.carry_inside(component, copies[0])
        else:
            left = Left(
                joints_copy.along(
                    component, new, {n: c for n, c in names.items() if n in inside and new.getObject(c)}
                )
            )
        left.words = words
        return new, hidden, left
    except Exception:
        drop(new)
        raise
    finally:
        design_insert.keep_active(active)


def aim_links(new, path):
    """Before the copy is saved as `path`: the designs inserted in it are found from there."""
    for comp in design_insert.linked_components(new):
        design_sync.set_linked_file(comp, design_insert.source_path(comp), path)


def drop(new):
    """Close the copy."""
    try:
        name = new.Name
    except ReferenceError:
        return  # (closed already)
    if name in App.listDocuments():
        App.closeDocument(name)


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


def notes(hidden, left):
    """What to say about what came along hidden and which joints were left out."""
    said = []
    if hidden:
        said.append(tr("It uses {names}: that came along, hidden.", names=", ".join(hidden)))
    if left:
        said.append(tr("Left out, as they go to something outside it: {names}.", names=", ".join(left)))
    return tjoin("", [" " + words for words in said + list(getattr(left, "words", ()))])


def save_copy_to(component, path):
    """The component saved as the design `path` (its version 1). Returns the message for the
    person; ValueError with the reason when it cannot."""
    from . import versions_ui

    new, hidden, left = copy_to_design(component)
    try:
        aim_links(new, path)
        if not versions_ui.save_hidden(new, path, tr("Saved as a copy of {component}", component=component.Label)):
            return ""
    finally:
        drop(new)
    text = tr("{component} is saved as a design of its own.", component=component.Label) + notes(hidden, left)
    log("%s: %s -> %s" % (TITLE, component.Label, path))
    return text


def start(component=None):
    """The Save dialog for a copy of the component (the selected one)."""
    component = component or _selected()
    if component is None:
        commands.tell(tr("Select a component first: {command} saves it as a design of its own.", command=TITLE))
        return None
    if not commands.finish_open_dialog():
        return None
    why = why_not(component)
    if why:
        commands.tell(why)  # (before a name is asked for)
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
                commands.tell(tr("The component was deleted before it could be saved."))
                return
            text = save_copy_to(again, dialog.result_path)
            if text:
                commands.tell(text)
        except Exception as exc:
            warn("%s: %s" % (TITLE, exc))
            commands.tell(tr("The copy was not saved: {error}", error=str(exc)))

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
            "ToolTip": tr("Save the selected component as a new design of its own"),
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
            "MenuText": tr("Save As Latest"),
            "ToolTip": tr("Make the older version that is open the newest one; the later versions "
            "stay in the history"),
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
                    tr("This is the newest version already. To go back to an older one: File > "
                    "Version History, Open it, then Save As Latest.")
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
