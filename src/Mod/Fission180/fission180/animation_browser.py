# SPDX-License-Identifier: LGPL-2.1-or-later
"""The browser while a design is in the ANIMATION workspace: its storyboards, and its
components with their eyes (docs/fission180/parity/animation.md).

browser_ui hands every row whose kind starts with "sim_anim_" to this module (the hooks the
SIMULATION workspace's rows use):

    Storyboards    one row each; the one shown is marked. Double-click shows it; right-click:
                   Activate, Rename, Duplicate, Reverse, Delete, New Storyboard.
    Configurations a configured design's; double-click activates one: its storyboards show.
    Components     the design's components as a tree. A click selects the component (for
                   Transform Components, Auto Explode, Show/Hide, Restore Home); the eye is
                   Show/Hide at the playhead: in the scratch zone the storyboard starts that
                   way, later it is a visibility action. Nothing here changes the design's
                   own visibility.
"""

from . import animation, animation_ui as ui, animation_view, commands, components, ui_icon, warn
from . import animation_core as core
from .compat import QtCore, QtWidgets
from .i18n import tjoin, tr

DOCUMENT = "sim_anim_document"
STORYBOARDS = "sim_anim_storyboards"
STORYBOARD = "sim_anim_storyboard"
CONFIGURATIONS = "sim_anim_configurations"
CONFIGURATION = "sim_anim_configuration"
COMPONENTS = "sim_anim_components"
COMPONENT = "sim_anim_component"


def _later(fn, *args):
    def run():
        try:
            fn(*args)
        except core.AnimationError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("animation browser: %s" % exc)

    QtCore.QTimer.singleShot(0, run)


def _configurations(doc, node):
    """The design's configurations, as Fusion's browser lists them: each has storyboards of its
    own. [] when it has none."""
    from . import configurations

    table = configurations.stored(doc)
    if table is None:
        return []
    found = []
    for item in table["rows"]:
        row = node(
            "%s:%s" % (CONFIGURATION, item["id"]),
            item["name"],
            "configuration_table",
            CONFIGURATION,
            None,
            None,
            configuration=item["id"],
            tip=tr("Double-click to make the design this configuration: each has its own storyboards"),
        )
        row["active"] = item["id"] == table["active"]
        found.append(row)
    folder = node(
        CONFIGURATIONS, tr("Configurations"), "folder", CONFIGURATIONS, children=found
    )
    return [folder]


def _activate_configuration(doc, row_id):
    from . import configurations

    if not commands.finish_open_dialog():
        return
    ui.pause()
    animation_view.restore(doc)  # (the design is changed as it is, not as the storyboard has it)
    try:
        broken = configurations.activate(doc, row_id)
    except configurations.Error as exc:
        broken = str(exc)
    ui.refresh(camera=True)
    if broken:
        commands.tell(broken)


def tree(doc):
    from . import browser_core, browser_ui

    node = browser_core._node
    shown = ui.current(doc)
    boards = []
    for name in ui.storyboard_names(doc):
        row = node(
            "%s:%s" % (STORYBOARD, name),
            name,
            "anim_storyboard",
            STORYBOARD,
            None,
            None,
            storyboard=name,
            tip=tr("Double-click to show this storyboard"),
        )
        row["active"] = name == shown
        boards.append(row)
    board = ui.board(doc)
    at = ui.playhead(doc)
    eyes = animation.design_eyes(doc)
    opacity = core.opacity_at(board, at, eyes) if board is not None else dict(
        (n, 1.0 if on else 0.0) for n, on in eyes.items()
    )

    def rows(parent):
        out = []
        for comp in components.components_in(doc, parent):
            if not components.alive(comp):
                continue
            value = opacity.get(comp.Name, 1.0)
            visible = value > 0.0
            tip = [
                tr("Click to select; the eye shows or hides it at the playhead, in this "
                "storyboard only (the design keeps its own eye)")
            ]
            if not eyes.get(comp.Name, True):
                tip.append(tr("Hidden in the design: this storyboard starts with it hidden"))
            covered = [
                p for p in components.ancestors(comp) if opacity.get(p.Name, 1.0) <= 0.0
            ]
            if covered:
                tip.append(
                    tr(
                        "Not drawn now: it is inside {component}, hidden at the playhead",
                        component=covered[0].Label,
                    )
                )
            out.append(
                node(
                    "%s:%s" % (COMPONENT, comp.Name),
                    comp.Label,
                    "new_component",
                    COMPONENT,
                    comp.Name,
                    visible,
                    children=rows(comp),
                    object_label=comp.Label,
                    tip=tjoin(". ", tip),
                )
            )
        return out

    settings = node(
        "settings",
        tr("Document Settings"),
        "tl_settings",
        "settings",
        children=[
            node(
                "settings:units",
                tr("Units: {units}", units=browser_ui.units(doc)),
                "units",
                "units",
                tip=tr("Click to change the units of this design"),
            )
        ],
    )
    named = [
        node("view:" + label, label.upper(), "nav_lookat", "view", command)
        for label, command in browser_core.NAMED_VIEWS
    ]
    named += [
        node("saved_view:" + v, v, "nav_lookat", "saved_view", v)
        for v in browser_ui.saved_views(doc) or ()
    ]
    return node(
        DOCUMENT,
        doc.Label,
        "document",
        DOCUMENT,
        children=[
            settings,
            node("views", tr("Named Views"), "folder", "folder", children=named),
        ]
        + _configurations(doc, node)
        + [
            node(STORYBOARDS, tr("Storyboards"), "folder", STORYBOARDS, children=boards),
            node(COMPONENTS, tr("Components"), "folder", COMPONENTS, children=rows(None)),
        ],
    )


def starts_open(key):
    return key in (DOCUMENT, CONFIGURATIONS, STORYBOARDS, COMPONENTS) or key.startswith(COMPONENT + ":")


def _component(doc, node):
    name = node.get("object")
    return animation.component(doc, name) if name else None


def selection(doc, node):
    """A component's row selects the component in the 3D view."""
    comp = _component(doc, node) if node.get("kind") == COMPONENT else None
    return [(comp, None)] if comp is not None else []


def hover(doc, node):
    return _component(doc, node) if node.get("kind") == COMPONENT else None


def keep_selected(doc, rows_):
    return set()


def toggle_eye(widget, node):
    """The eye of a component's row: Show/Hide at the playhead."""
    doc = widget._doc
    comp = _component(doc, node)
    if comp is None:
        return
    if not commands.finish_open_dialog():
        return
    _later(ui.show_hide, doc, [comp], None)


def double_clicked(widget, node):
    if node.get("kind") == STORYBOARD:
        _later(ui.set_current, node.get("storyboard"))
    elif node.get("kind") == STORYBOARDS:
        _later(ui.new_storyboard_command)
    elif node.get("kind") == CONFIGURATION:
        _later(_activate_configuration, widget._doc, node.get("configuration"))


def rename(widget, node, text):
    doc = widget._doc
    if node.get("kind") == DOCUMENT and doc is not None:
        doc.Label = text
        return
    if node.get("kind") != STORYBOARD or doc is None:
        return
    from . import animation_timeline_ui

    panel = animation_timeline_ui.widget()
    if panel is not None:
        _later(panel._renamed, node.get("storyboard"), text)


def delete(widget, nodes):
    from . import animation_timeline_ui

    panel = animation_timeline_ui.widget()
    for node in nodes:
        if node.get("kind") == STORYBOARD and panel is not None:
            _later(panel._delete, node.get("storyboard"))
            return
    commands.tell(
        tr("Nothing of the design is deleted from the Animation workspace: go back to Design "
        "for that. (A storyboard's row or an action's bar can be deleted.)")
    )


def build_menu(widget, item, node):
    from . import animation_timeline_ui

    kind = node.get("kind")
    doc = widget._doc
    panel = animation_timeline_ui.widget()
    menu = QtWidgets.QMenu(widget)
    menu.setObjectName("Fission180BrowserMenu")
    widget._handlers = {}

    def add(text, fn, icon=None):
        action = menu.addAction(ui_icon(icon), text) if icon else menu.addAction(text)
        widget._handlers[action] = fn
        return action

    if kind == STORYBOARD and panel is not None:
        name = node.get("storyboard")
        add(tr("Activate"), lambda: ui.set_current(name))
        add(tr("Rename"), lambda key=node["key"]: widget._rename_key(key))
        add(tr("Copy"), lambda: animation_timeline_ui.copy_storyboard(name))
        if animation.can_paste(doc, "storyboard"):
            add(tr("Paste"), animation_timeline_ui.paste_storyboard)
        add(tr("Duplicate"), lambda: panel._duplicate(name))
        add(tr("Reverse"), lambda: panel._reverse(name))
        menu.addSeparator()
        add(tr("Delete"), lambda: panel._delete(name), "delete")
        menu.addSeparator()
        add(tr("New Storyboard"), ui.new_storyboard_command)
    elif kind in (STORYBOARDS, DOCUMENT):
        add(tr("New Storyboard"), ui.new_storyboard_command)
        if animation.can_paste(doc, "storyboard"):
            add(tr("Paste"), animation_timeline_ui.paste_storyboard)
        if kind == DOCUMENT:
            add(tr("Auto Explode: One Level"), lambda: ui.explode_command("one"))
            add(tr("Auto Explode: All Levels"), lambda: ui.explode_command("all"))
    elif kind == CONFIGURATION:
        add(tr("Activate"), lambda: _activate_configuration(doc, node.get("configuration")))
    elif kind == COMPONENT:
        comp = _component(doc, node)
        if comp is None:
            return None
        add(tr("Transform Components"), ui.transform_command)
        add(tr("Show/Hide"), lambda: ui.show_hide(doc, [comp], None))
        add(tr("Restore Home"), ui.restore_home_command)
        if animation.can_paste(doc, "actions"):
            menu.addSeparator()
            for text, backwards in ((tr("Paste Actions"), False), (tr("Paste Actions Reversed"), True)):
                add(text, lambda b=backwards: animation_timeline_ui.paste_actions(b, comp.Name))
        if components.components_in(doc, comp):
            menu.addSeparator()
            add(tr("Auto Explode: One Level"), lambda: ui.explode_command("one"))
            add(tr("Auto Explode: All Levels"), lambda: ui.explode_command("all"))
    else:
        return None
    return menu
