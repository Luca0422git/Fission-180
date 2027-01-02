# SPDX-License-Identifier: LGPL-2.1-or-later
"""Copy (Ctrl+C), Cut (Ctrl+X), Paste (Ctrl+V) and Paste New of components and bodies,
Fusion's way.

  Copy       remembers the selected components / bodies (a browser row, or something of
             them clicked in the 3D view)
  Cut        the same, to move them: nothing changes in the design until Paste, which puts
             them into the active component (or the one whose row was right-clicked), where
             they stand: Fusion's "cut / paste" way of moving a body to another component.
             What is inside goes along (a body's sketches and features), joints follow their
             part; a joint that would then join a component to itself is switched off, and the
             message names it. The cut is used up by its Paste.
  Paste      a component: a linked instance ("Bracket:2", instances.py: editing the
             original changes it too), in the active component (or the component whose
             row was right-clicked); a body: Move/Copy opens with Create Copy on
  Paste New  a component: an independent copy ("Bracket (1)") with its own features
  then       Move/Copy opens on what was pasted (Fusion's manipulator), to put it in place;
             Cancel leaves it where it was pasted (right on the original)

Copied in one open design and pasted in another (G-16, design_paste.py): the component comes
in as an independent copy with its own features and the parameters they use, for Paste and
Paste New alike (a linked occurrence needs its original in the same design), a body with its
features too; Move/Copy then opens on it.

In a sketch the keys copy and paste sketch curves (sketch_mode). Each paste is one undo
step; the move after it is its own.
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import busy, commands, components, doc_opened, instances, log, stray_tools, ui_icon_path, warn
from . import transactions
from .compat import QtCore
from .i18n import tjoin, tr

_CLIP = {"doc": None, "names": [], "cut": False}


def _in_sketch():
    try:
        edit = Gui.ActiveDocument.getInEdit() if Gui.ActiveDocument is not None else None
        obj = edit.Object if edit is not None else None
        return obj is not None and obj.TypeId == "Sketcher::SketchObject"
    except Exception:
        return False


def _selected(doc):
    """Components and bodies selected (a body clicked in a component copies the body;
    a component row the component)."""
    from . import bodies
    from .bodies_panel import preselection

    found = []
    for obj, short, _point in preselection():
        if obj.Document is not doc:
            continue
        if components.is_component(obj) and not short:
            target = obj
        else:
            target = bodies.body_of(obj)
            if target is None and _is_mesh(obj):
                target = obj
        if target is not None and target not in found:
            found.append(target)
    return found


def _remember(doc, objects, cut):
    _CLIP["doc"] = doc.Name
    _CLIP["names"] = [o.Name for o in objects]
    _CLIP["cut"] = bool(cut)


def forget():
    """Nothing is copied or cut any more (a cut is used up by its Paste)."""
    _CLIP.update({"doc": None, "names": [], "cut": False})


def is_cut(doc=None):
    """What Paste holds was cut: it moves instead of making a copy."""
    return bool(_CLIP["cut"]) and bool(clipboard(doc))


def cut(objects=None):
    """Remember components / bodies to move with Paste. Returns how many."""
    doc = App.ActiveDocument
    if doc is None:
        commands.tell(tr("Open or start a design first."))
        return 0
    objects = [o for o in (objects if objects is not None else _selected(doc)) if o is not None]
    if not objects:
        commands.tell(tr("Select a component or a body to cut (click it, or its browser row)."))
        return 0
    if any(_is_mesh(o) for o in objects):
        commands.tell(tr("Cut moves solid bodies and components, not mesh bodies."))
        return 0
    for obj in objects:
        why = components.why_not_moved(obj)
        if why:
            commands.tell(why)
            return 0
    _remember(doc, objects, True)
    commands.tell(
        tr(
            "Cut: {names}. Right-click the component it goes into, then Paste.",
            names=", ".join(o.Label for o in objects),
        )
    )
    return len(objects)


def copy(objects=None):
    """Remember components / bodies for Paste. Returns how many."""
    doc = App.ActiveDocument
    if doc is None:
        commands.tell(tr("Open or start a design first."))
        return 0
    objects = [o for o in (objects if objects is not None else _selected(doc)) if o is not None]
    if not objects:
        commands.tell(tr("Select a component or a body to copy (click it, or its browser row)."))
        return 0
    _remember(doc, objects, False)
    log("copied: %s" % ", ".join(o.Label for o in objects))
    return len(objects)


def clipboard(doc=None):
    """The copied objects that still exist (in `doc`, default the active design)."""
    doc = doc or App.ActiveDocument
    if doc is None or _CLIP["doc"] != doc.Name:
        return []
    found = [doc.getObject(n) for n in _CLIP["names"]]
    return [o for o in found if o is not None]


def source_design(doc=None):
    """The other open design what was copied is in (None: this one, or it was closed)."""
    doc = doc or App.ActiveDocument
    name = _CLIP["doc"]
    if doc is None or not name or name == doc.Name or name not in App.listDocuments():
        return None
    return App.getDocument(name)


def _available(doc=None):
    """What Paste would paste into `doc`: copied in it, or in another open design."""
    other = source_design(doc)
    return clipboard(other if other is not None else doc)


def has_components(doc=None):
    return any(components.is_component(o) for o in _available(doc))


def has_anything(doc=None):
    return bool(_available(doc))


def _target(doc, source, into):
    """Where a pasted component goes: the right-clicked component, else the active one;
    never into the copied component itself (its container then)."""
    target = into if into is not None else components.active_component(doc)
    source = instances.repeated(source) or source
    if target is not None and components.is_inside(target, source):
        target = components.container_of(source)
    return target


@busy.says(tr("Pasting"))
def paste(into=None, new=False):
    """Paste (or Paste New) what was copied; then Move/Copy opens on it. What was cut moves."""
    doc = App.ActiveDocument
    if doc is None:
        commands.tell(tr("Open or start a design first."))
        return []
    found = _available(doc)
    if not found and _CLIP["doc"] and _CLIP["doc"] not in App.listDocuments():
        commands.tell(
            tr("Nothing to paste: the design it was copied in is closed. Open it, copy again, then "
            "paste here.")
        )
        return []
    if not found:
        commands.tell(tr("Nothing to paste: select a component or a body and press Ctrl+C first."))
        return []
    if not commands.finish_open_dialog():
        return []
    other = source_design(doc)
    if _CLIP["cut"] and other is not None:  # (the cut stays: its own design can still take it)
        commands.tell(
            tr(
                "Cut moves things inside one design. To bring {names} here, press Ctrl+C in {design}, then paste.",
                names=", ".join(o.Label for o in found),
                design=other.Label,
            )
        )
        return []
    if _CLIP["cut"]:
        return _paste_cut(doc, found, into)
    if other is not None:
        return _paste_between(doc, found, into, new)
    from . import electronics_carry, mesh_copies

    parts = [o for o in found if components.is_component(o)]
    others = [o for o in found if not components.is_component(o)]
    made = []
    if parts:
        doc.openTransaction(tr("Paste New") if new else "Paste")
        try:
            with electronics_carry.together() as words:  # (a circuit board and its enclosure)
                for part in parts:
                    where = _target(doc, part, into)
                    # (wave 7) the paste stands on the occurrence that was copied, not on
                    # its original: a copy of Bolt:5 starts where Bolt:5 is (book parity
                    # report, Tesla Turbine: its place was lost)
                    here = instances.global_placement(part)
                    if new:
                        made.append(instances.paste_new(part, where, placement=here))
                    else:
                        made.append(instances.make_instance(part, where, placement=here))
            doc.recompute()
            if mesh_copies.sync(doc):
                doc.recompute()
        except Exception as exc:
            transactions.close(doc, abort=True)
            doc.recompute()
            commands.tell(tr("Could not paste: {error}", error=str(exc)))
            warn("paste: %s" % exc)
            return []
        transactions.close(doc)
        log("pasted %s" % ", ".join(p.Label for p in made))
        _refresh_browser()
        if words:
            commands.tell(tjoin(" ", words))
        for said in [] if new else filter(None, map(instances.without_words, made)):
            commands.tell(said)
        for part, copy in zip(parts, made) if new else ():
            other_than_first(part, copy)
        step = tr("Paste New") if new else "Paste"
        QtCore.QTimer.singleShot(0, lambda: _move_after(doc.Name, [p.Name for p in made], step))
    elif others:
        bodies = [o for o in others if o.TypeId == "PartDesign::Body"]
        if not bodies:
            meshes = [o.Name for o in others if _is_mesh(o)]
            if meshes:
                QtCore.QTimer.singleShot(0, lambda: _copy_mesh(doc.Name, meshes[0]))
            return made
        QtCore.QTimer.singleShot(0, lambda: _copy_bodies(doc.Name, [b.Name for b in bodies]))
    return made


def other_than_first(part, copy):
    """Says so when a Paste New did not come out as what was copied (it came without a word before)."""
    try:
        labels = instances.not_alike(part, copy)
    except Exception as exc:
        warn("paste: is %s like its original: %s" % (copy.Label, exc))
        return
    if labels:
        names = ", ".join(labels[:5])
        if len(labels) > 5:
            said = tr(
                "{copy} is not the same as {part}: look at {names} and {count} more before you go on. "
                "Undo takes the copy away again.",
                copy=copy.Label,
                part=part.Label,
                names=names,
                count=len(labels) - 5,
            )
        else:
            said = tr(
                "{copy} is not the same as {part}: look at {names} before you go on. Undo takes the copy away again.",
                copy=copy.Label,
                part=part.Label,
                names=names,
            )
        commands.tell(said)


def _paste_cut(doc, found, into):
    """Paste after Cut: the parts go into the component, where they stand, one undo step."""
    from . import components_ui

    target = into if into is not None else components.active_component(doc)
    why = components.why_not_into(target, found)
    if why:
        commands.tell(why)  # (the cut stays: another component can still take it)
        return []
    before = _joined_now(doc)
    try:
        moved = components_ui.move_objects(doc, found, target, title="Cut and Paste")  # no-tr (the undo step)
    except Exception as exc:
        commands.tell(tr("Could not paste: {error}", error=str(exc)))
        warn("paste: %s" % exc)
        return []
    names = ", ".join(o.Label for o in found)
    if not moved:
        commands.tell(
            tr("{names} is in {component} already.", names=names, component=target.Label)
            if target is not None
            else tr("{names} is in the design's top level already.", names=names)
        )
        return []
    forget()
    off = [j for j in before if j not in _joined_now(doc)]
    lost = [doc.getObject(n) for n in off]
    lost = [j.Label for j in lost if j is not None]
    if lost:
        moved_to = (
            tr("{names} moved to {component}.", names=names, component=target.Label)
            if target is not None
            else tr("{names} moved to the design's top level.", names=names)
        )
        off_now = tr(
            "Switched off, because both sides are in one component now: {joints}.", joints=", ".join(lost)
        )
        commands.tell(tjoin(" ", [moved_to, off_now]))
    else:
        log("cut and pasted: %s to %s" % (names, target.Label if target is not None else "the design's top level"))
    _refresh_browser()
    return found


def _joined_now(doc):
    """The names of the joints that hold (not switched off)."""
    try:
        from . import joints

        return [j.Name for j in joints.joints(doc) if not getattr(j, "Suppressed", False)]
    except Exception:
        return []


def _paste_between(doc, found, into, new):
    """Paste into another design than the one it was copied in: one undo step, then Move."""
    from . import design_paste, electronics_carry

    if any(_is_mesh(o) for o in found):
        commands.tell(
            tr("A mesh body is not pasted into another design: export it there, then Insert Mesh here.")
        )
        return []
    step = tr("Paste New") if new else "Paste"
    parts = [o for o in found if components.is_component(o)]
    if new and parts:
        found = parts  # (Paste New is of components)
    where = into if into is not None else components.active_component(doc)
    reason = _locked(where)
    if reason:
        commands.tell(reason)
        return []
    doc.openTransaction(step)
    try:
        with electronics_carry.together() as words:
            made = design_paste.paste(doc, found, where)
        doc.recompute()
    except Exception as exc:
        transactions.close(doc, abort=True)
        doc.recompute()
        commands.tell(tr("Could not paste: {error}", error=str(exc)))
        if not isinstance(exc, ValueError):
            warn("paste between designs: %s" % exc)
        return []
    transactions.close(doc)
    _refresh_browser()
    from . import view_fit

    view_fit.bring_into_view(made)
    commands.tell(
        tjoin(
            " ",
            [
                tr(
                    "Pasted from {design}: {names}, an independent copy with its own features.",
                    design=found[0].Document.Label,
                    names=", ".join(p.Label for p in made),
                ),
                *words,
            ],
        )
    )
    names = [p.Name for p in made if components.is_component(p)]
    others = [p.Name for p in made if not components.is_component(p)]
    if names:
        QtCore.QTimer.singleShot(0, lambda: _move_after(doc.Name, names, step))
    elif others:
        QtCore.QTimer.singleShot(0, lambda: _move_bodies(doc.Name, others))
    return made


def _locked(component):
    """Why nothing can be pasted into `component` ("" when it can)."""
    if component is None:
        return ""
    from . import design_insert

    return design_insert.locked_reason(component)


def _move_bodies(doc_name, names):
    """Move/Copy on bodies pasted from another design (moved themselves: no Create Copy)."""
    try:
        if doc_name not in App.listDocuments():
            return
        doc = App.getDocument(doc_name)
        found = [b for b in (doc.getObject(n) for n in names) if b is not None]
        from . import move_ui
        from .bodies_panel import start

        if found:
            start(move_ui.MovePanel, picks=found)
    except Exception as exc:
        warn("paste: the move could not start: %s" % exc)


def _move_after(doc_name, names, step=None):
    """Fusion opens the move manipulator on what was pasted ("it pastes the new component
    in place, then immediately invokes Move so you can reposition the copy": forum).
    ``step``: the paste's undo step; Cancel or Esc in that Move takes the paste away again
    (ComponentMovePanel._cancel_paste)."""
    try:
        if doc_name not in App.listDocuments():
            return
        doc = App.getDocument(doc_name)
        parts = [doc.getObject(n) for n in names]
        parts = [p for p in parts if p is not None]
        if not parts:
            return
        from . import component_move_ui

        panel = component_move_ui.start(picks=parts)
        if panel is not None and step:
            panel.pasted = (step, list(names))
    except Exception as exc:
        warn("paste: the move could not start: %s" % exc)


def _is_mesh(obj):
    try:
        from . import mesh

        return mesh.is_mesh(obj)
    except Exception:
        return False


def _copy_mesh(doc_name, name):
    """A pasted mesh body: its Move/Copy with Create Copy on."""
    try:
        if doc_name not in App.listDocuments():
            return
        from . import mesh_copies, mesh_move_ui, mesh_ui

        body, said = mesh_copies.to_original(App.getDocument(doc_name).getObject(name))
        if said:
            commands.tell(said)

        if body is None or not mesh_ui.body_end(body):
            commands.tell(tr("That mesh body has changed since it was copied: copy it again."))
            return
        panel = mesh_ui._open(mesh_move_ui.MeshMovePanel, body)
        if panel is not None:
            panel.copy.setChecked(True)
    except Exception as exc:
        warn("paste: %s" % exc)


def _copy_bodies(doc_name, names):
    """A pasted body: Move/Copy with the body picked and Create Copy on."""
    try:
        if doc_name not in App.listDocuments() or not names:
            return
        doc = App.getDocument(doc_name)
        found = [doc.getObject(n) for n in names]
        found = [b for b in found if b is not None]
        from . import move_ui
        from .bodies_panel import start

        start(move_ui.MovePanel, carry={"copy": True}, picks=found)
    except Exception as exc:
        warn("paste: %s" % exc)


def _refresh_browser():
    try:
        from . import browser_ui

        tree = browser_ui.widget()
        if tree is not None:
            tree.refresh(force=True)
    except Exception:
        pass


# -- commands ---------------------------------------------------------------------------------
class CopyCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Copy"),
            "ToolTip": tr("Copy the selected component or body (Ctrl+C); paste it with Ctrl+V"),
            "Pixmap": ui_icon_path("new_component"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            if _in_sketch():
                Gui.runCommand("Sketcher_CopyClipboard")
                return
            copy()
        except Exception as exc:
            warn("Copy failed: %s" % exc)


class CutCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Cut", about="clipboard: cut and paste"),
            "ToolTip": tr("Cut the selected component or body (Ctrl+X); Paste then moves it into "
            "another component"),
            "Pixmap": ui_icon_path("new_component"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            if _in_sketch():
                Gui.runCommand("Sketcher_Cut")
                return
            cut()
        except Exception as exc:
            warn("Cut failed: %s" % exc)


class PasteCommand:
    new = False
    text = tr("Paste")
    tip = (
        tr("Paste the copied component as a linked instance (editing one changes both), or a "
        "copy of the copied body (Ctrl+V). Copied in another open design: an independent copy "
        "with its features")
    )

    def GetResources(self):
        return {
            "MenuText": self.text,
            "ToolTip": self.tip,
            "Pixmap": ui_icon_path("new_component"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            if _in_sketch() and not self.new:
                from . import sketch_mode

                sketch_mode.paste()
                return
            paste(new=self.new)
        except Exception as exc:
            warn("%s failed: %s" % (self.text, exc))


class PasteNewCommand(PasteCommand):
    new = True
    text = tr("Paste New")
    tip = tr("Paste the copied component as an independent copy with its own features")


COMMANDS = {
    "Fission180_Copy": CopyCommand,
    "Fission180_Cut": CutCommand,
    "Fission180_Paste": PasteCommand,
    "Fission180_PasteNew": PasteNewCommand,
}

try:
    instances.install_watch()
    doc_opened.on_opened(stray_tools.tell)
except Exception as _exc:  # never let an import fail the commands
    warn("instances watch unavailable: %s" % _exc)
