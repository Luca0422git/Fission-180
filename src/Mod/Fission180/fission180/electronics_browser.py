# SPDX-License-Identifier: LGPL-2.1-or-later
"""The browser's rows of an electronics design (electronics.py): under the design, each with

    Schematic     its sheets below it, when there are several
    2D PCB        "not placed: 3" in its tip
    3D PCB
    Parts         the designators with their values
    Libraries     where the symbols and footprints in use are from

A double-click opens the editor. browser_ui asks here for rows whose kind starts with "elec_"; the object itself is
never a row (browser_ui._never_a_row)."""

from . import browser_core as core
from . import commands, electronics, ui_icon, warn
from .compat import QtWidgets
from .ecad import netlist, textvars
from .i18n import tr

RENAMABLE = ("elec_design",)
OPENS = {"elec_schematic": "elec_schematic", "elec_sheet": "elec_schematic", "elec_pcb": "elec_pcb"}
_ROWS = {}  # (document, object) -> (its texts' stamp, the rows): a board of 300 parts is read once per change


def _parts(design):
    """[(designator, value, unplaced)] of the schematic and the board, sorted C1, C2, C10."""
    found = {}
    from .ecad import model

    for sheet in design.schematic.sheets.values():
        for symbol in sheet.symbols:
            names = {one[0] for one in symbol.instances.values()} or {model.field_value(symbol, "Reference")}
            for name in names:
                if name and not name.startswith("#"):  # ("#PWR01": a power symbol is no part)
                    found.setdefault(name, [model.field_value(symbol, "Value"), symbol.on_board])
    for one in design.board.footprints:
        name = one.reference
        if name:
            found[name] = [found.get(name, [one.value])[0] or one.value, False]

    def order(name):
        head = name.rstrip("0123456789")
        return head, int(name[len(head) :] or 0), name

    return [(name, found[name][0], found[name][1]) for name in sorted(found, key=order)]


def _libraries(design):
    names = {one.library for one in design.schematic.symbols.values()}
    names |= {one.library for one in design.board.footprints}
    return sorted(n for n in names if n)


def rows(obj):
    """The row of one electronics design, with everything under it."""
    design = electronics.read(obj)
    base = "elec:%s" % obj.Name
    name = obj.Name

    def node(key, label, icon, kind, **extra):
        return core._node("%s:%s" % (base, key), label, icon, kind, name, **extra)

    sheets = []
    if len(design.schematic.sheets) > 1:
        sheets = [node("sheet:" + file, name, "elec_schematic", "elec_sheet", sheet=file,
                       tip=tr("Double-click opens this sheet"))
                  for file, name in _sheets(design).items()]  # fmt: skip
    parts = _parts(design)
    unplaced = [p[0] for p in parts if p[2]]
    tip = tr("Double-click opens the circuit board")
    if unplaced:
        tip = tr("Double-click opens the circuit board. Not on the board yet: {parts}", parts=", ".join(unplaced[:12] + (["..."] if len(unplaced) > 12 else [])))
    children = [
        node("schematic", tr("Schematic"), "elec_schematic", "elec_schematic", children=sheets,
             tip=tr("Double-click opens the schematic")),
        node("pcb", tr("2D PCB"), "elec_pcb", "elec_pcb", tip=tip),
        node("pcb3d", tr("3D PCB"), "elec_pcb3d", "elec_pcb3d", tip=tr("Double-click shows the board with its parts in 3D")),
    ]  # fmt: skip
    if parts:
        below = [node("part:" + ref, "%s  %s" % (ref, value) if value else ref, "elec_place", "elec_part", ref=ref,
                      tip=tr("Not on the board yet") if waits else tr("Double-click shows it on the board"))
                 for ref, value, waits in parts]  # fmt: skip
        children.append(node("parts", tr("Parts ({count})", count=len(parts)), "folder", "elec_folder", children=below))
    libraries = _libraries(design)
    if libraries:
        children.append(node("libraries", tr("Libraries"), "folder", "elec_folder",
                             children=[node("library:" + n, n, "elec_library", "elec_library") for n in libraries]))  # fmt: skip
    return core._node(base, obj.Label, "workspace_electronics", "elec_design", name, children=children,
                      tip=tr("An electronics design: schematic and circuit board, linked"))  # fmt: skip


def _damaged_row(obj, why):
    """A design that cannot be read keeps its row: it says why, and can be deleted."""
    return core._node("elec:%s" % obj.Name, obj.Label, "workspace_electronics", "elec_design", obj.Name, children=[], tip=str(why))


def _sheets(design):
    """{file: its name}, in the order of the pages."""
    found = {}
    for use in netlist.by_page(netlist.uses(design.schematic)):
        found.setdefault(use.file, textvars.sheet_name(design, use))
    return {**found, **{file: file for file in design.schematic.sheets if file not in found}}


def adds(doc):
    """Does the design hold electronics designs, whose rows with_electronics shows?"""
    return bool(electronics.designs(doc))


def with_electronics(doc, tree):
    """The browser's tree with the electronics designs of the document in it."""
    try:
        found = electronics.designs(doc)
        if not found:
            return tree
        new = []
        for obj in found:
            key = (doc.Name, obj.Name)
            stamp = (obj.Label,) + tuple(electronics.texts_of(obj).values())
            held = _ROWS.get(key)
            if held is None or held[0] != stamp:
                try:
                    made = rows(obj)
                except Exception as exc:  # (the others keep theirs)
                    warn("browser, electronics: %s" % exc)
                    made = _damaged_row(obj, exc)
                held = _ROWS[key] = (stamp, made)
            new.append(held[1])
        first = ("settings", "views", "selection_sets", "motion_studies", "analysis")
        at = sum(1 for n in tree["children"] if n["key"] in first or n["key"].startswith("origin"))
        tree["children"][at:at] = new
    except Exception as exc:
        warn("browser, electronics: %s" % exc)
    return tree


def starts_open(key):
    return key.count(":") == 1  # (the design's own row)


def _open(widget, node):
    from . import electronics_ui

    obj = widget._doc.getObject(node["object"]) if widget._doc is not None else None
    kind = node["kind"]
    if obj is None:
        return
    if kind in OPENS:
        if electronics_ui.open_editor(OPENS[kind], obj) and kind == "elec_sheet":
            _tell_editor("show_sheet", node["sheet"])
    elif kind == "elec_pcb3d":
        electronics_ui.show_board3d(obj)
    elif kind == "elec_part":
        placed = any(one.reference == node["ref"] for one in electronics.read(obj).board.footprints)
        if electronics_ui.open_editor("elec_pcb" if placed else "elec_schematic", obj):
            _tell_editor("show_part", node["ref"])
    elif kind == "elec_library":
        electronics_ui.open_editor("elec_library", obj)


def _tell_editor(name, value):
    """The editor in front shows a sheet or a part, when it has a way to (show_sheet(file), show_part(designator))."""
    from . import electronics_ui

    call = getattr(electronics_ui.editor(), name, None)
    if callable(call):
        call(value)


def double_clicked(widget, node):
    if node["kind"] == "elec_design":
        node = dict(node, kind="elec_schematic")
    _open(widget, node)


def rename(widget, node, text):
    obj = widget._doc.getObject(node["object"])
    if obj is not None and node["kind"] == "elec_design" and obj.Label != text:
        electronics.rename(obj, text)


def delete(widget, nodes):
    """Delete on an electronics design's own row; the rows under it are no things of their own."""
    if not commands.finish_open_dialog():
        return
    chosen = [n for n in nodes if n["kind"] == "elec_design"]
    if not chosen:
        commands.tell(tr("Delete a part in the schematic or on the board; Delete on the electronics design removes all of it."))
        return
    for node in chosen:
        obj = widget._doc.getObject(node["object"])
        if obj is not None:
            electronics.remove(obj)


def build_menu(widget, item, node):
    menu = QtWidgets.QMenu(widget)
    menu.setObjectName("Fission180BrowserMenu")
    widget._handlers = {}
    kind = node["kind"]

    def add(text, call, icon=None, bold=False):
        action = menu.addAction(ui_icon(icon), text) if icon else menu.addAction(text)
        widget._handlers[action] = call
        if bold:
            font = action.font()
            font.setBold(True)
            action.setFont(font)

    if kind == "elec_design":
        for text, other in ((tr("Open Schematic"), "elec_schematic"), (tr("Open 2D PCB"), "elec_pcb"),
                            (tr("Show 3D PCB"), "elec_pcb3d")):  # fmt: skip
            add(text, lambda o=other: _open(widget, dict(node, kind=o)), other, other == "elec_schematic")
        menu.addSeparator()
        add(tr("Rename"), lambda: widget.rename(item))
        add(tr("Delete"), lambda: widget.delete([node]), "delete")
    elif kind == "elec_folder":
        return None
    else:
        add(tr("Show on the Board") if kind == "elec_part" and "Not on" not in node["tip"] else tr("Open"), lambda: _open(widget, node), node["icon"], True)
    return menu
