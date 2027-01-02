# SPDX-License-Identifier: LGPL-2.1-or-later
"""Commands for right-click entries of the browser that had none, so that Command Search finds
them too (they act on what is selected): Lock / Unlock a joint, Show Profile and
Show Dimensions of a sketch (sketch_show.py), Show All Components; and Find in Browser, Find in
Window for the 3D view's right-click menu."""

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, joints, sketch_show, ui_icon_path, warn
from .i18n import tr


def _selected(wanted):
    """The objects selected (or that a selected piece belongs to) for which wanted(obj)."""
    found = []
    for obj in Gui.Selection.getSelection():
        if wanted(obj) and obj not in found:
            found.append(obj)
    return found


class _Command:
    title = tip = icon = ""

    def GetResources(self):
        return {"MenuText": self.title, "ToolTip": self.tip, "Pixmap": ui_icon_path(self.icon)}

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            self.run()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            commands.tell(tr("{command} did not work: {error}", command=self.title, error=exc))


class LockJointCommand(_Command):
    title = tr("Lock Joint")
    tip = tr("Hold the selected joint where it stands, or let a locked one move again")
    icon = "joint_locked"

    def run(self):
        found = _selected(joints.is_joint)
        if not found:
            commands.tell(tr("Select a joint in the browser first."))
            return
        from . import joints_ui

        for joint in found:
            joints_ui.toggle_lock(joint)


class _SketchCommand(_Command):
    icon = "sketch_create"

    def run(self):
        found = _selected(lambda o: o.TypeId == sketch_show.SKETCH)
        if not found:
            commands.tell(tr("Select a sketch in the browser first."))
            return
        for sketch in found:
            self.toggle(sketch)


class ShowProfileCommand(_SketchCommand):
    title = tr("Show Profile")
    tip = tr("Shade the closed areas of the selected sketch, or leave them clear")

    def toggle(self, sketch):
        sketch_show.toggle_profile(sketch)


class ShowDimensionsCommand(_SketchCommand):
    title = tr("Show Dimensions")
    tip = tr("Show the dimensions of the selected sketch while it is not being edited, or hide them")

    def toggle(self, sketch):
        sketch_show.toggle_dimensions(sketch)


class ShowAllComponentsCommand(_Command):
    title = tr("Show All Components")
    tip = tr("Show every hidden component of the design")
    icon = "new_component"

    def run(self):
        show_all_components(App.ActiveDocument)
        refresh()


def show_all_components(doc):
    """Every component's own eye on (Isolate ends); a body hidden by its own eye stays so."""
    from . import components, components_ui

    for part in components.list_components(doc):
        if part.ViewObject is not None and not part.ViewObject.Visibility:
            part.ViewObject.Visibility = True
    components_ui.ISOLATED.pop(doc.Name, None)


def _picked():
    """The bodies, components, sketches... selected: a face or edge counts as its body. (A sketch
    or a construction plane has a row of its own: it is never its body.)"""
    from . import bodies

    found = []
    for obj in Gui.Selection.getSelection():
        own_row = obj.TypeId in ("App::Part", sketch_show.SKETCH) or any(
            obj.isDerivedFrom(kind) for kind in ("Part::Datum", "App::DatumElement")
        )
        whole = obj if own_row else (bodies.body_of(obj) or obj)
        if whole not in found:
            found.append(whole)
    return found


class ToggleVisibilityCommand(_Command):
    title = tr("Toggle Visibility")
    tip = tr("Hide the selected bodies, components or sketches, or show them again (V)")
    icon = "nav_display"

    def run(self):
        found = _picked()
        if not found:
            commands.tell(tr("Select a body, component or sketch first."))
            return
        toggle_visibility(found)


def toggle_visibility(objects):
    """What a click on the eye of their browser rows does: all of them take the new state of the
    first. They stay selected, so that the same key brings them back."""
    from . import body_visibility, browser_core, browser_ui

    rows = browser_ui.widget()
    if rows is not None and rows._doc is not objects[0].Document:
        rows = None
    if rows is not None:
        rows.refresh(force=True)
        names = {obj.Name for obj in objects}
        nodes = [n for n in browser_core.walk(rows._tree) if n["object"] in names]
        nodes = [n for n in nodes if n["visible"] is not None]
        if nodes:
            rows._set_visible_rows(nodes, not rows._shows(nodes[0]))
            return
    show = not objects[0].ViewObject.Visibility
    for obj in objects:
        body_visibility.set_shown(obj, show)


class _FindCommand(_Command):
    def IsActive(self):
        return bool(Gui.Selection.hasSelection())

    def run(self):
        found = _picked()
        if not found:
            commands.tell(tr("Select a body, component or sketch first."))
            return
        self.find(found)


class FindInBrowserCommand(_FindCommand):
    title = tr("Find in Browser")
    tip = tr("Show what is selected in the browser: its folders open and its row lights up")
    icon = "folder"

    def find(self, found):
        from . import browser_ui, layout_ui

        if not layout_ui.browser_shown():
            layout_ui.show_browser(True)
        if not browser_ui.find(found[0].Name):
            commands.tell(tr("{name} has no row in the browser.", name=found[0].Label))


class FindInWindowCommand(_FindCommand):
    title = tr("Find in Window")
    tip = tr("Bring what is selected to the middle of the view, as large as fits")
    icon = "nav_zoom"

    def find(self, found):
        from . import view_fit

        if not view_fit.fit_objects(found):
            commands.tell(tr("There is nothing of {name} to show yet.", name=found[0].Label))


def refresh():
    from . import browser_ui

    found = browser_ui.widget()
    if found is not None:
        found.refresh(force=True)


COMMANDS = {
    "Fission180_LockJoint": LockJointCommand,
    "Fission180_ShowProfile": ShowProfileCommand,
    "Fission180_ShowSketchDimensions": ShowDimensionsCommand,
    "Fission180_ShowAllComponents": ShowAllComponentsCommand,
    "Fission180_ToggleVisibility": ToggleVisibilityCommand,
    "Fission180_FindInBrowser": FindInBrowserCommand,
    "Fission180_FindInWindow": FindInWindowCommand,
}

if App.GuiUp:
    sketch_show.install()  # (dimensions shown follow the sketch)
