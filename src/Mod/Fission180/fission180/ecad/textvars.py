# SPDX-License-Identifier: LGPL-2.1-or-later
"""${...} in texts: ${REFERENCE}, ${VALUE}, a part's or the project's own field, the title block's entries.

What is not known stays as it is written, as in KiCad."""

import datetime
import re

from .model import field_value

_VARIABLE = re.compile(r"\$\{([^${}]+)\}")
_TITLE = {"TITLE": "title", "ISSUE_DATE": "date", "REVISION": "revision", "COMPANY": "company"}


def expand(text, design=None, part=None, layer="", more=None, sheet=None):
    """`part`: the footprint or symbol the text belongs to; `more`: {name: value} asked first; `sheet`: {name: value} of the schematic's
    sheet the text stands on (of_sheet()), asked after the part's own."""
    if "${" not in text:
        return text
    more = more or {}

    def value(match):
        name = match.group(1)
        found = _value(name, design, part, layer, more, sheet or {})
        return match.group(0) if found is None else str(found)

    for _round in range(4):  # (a field may hold another one)
        new = _VARIABLE.sub(value, text)
        if new == text:
            break
        text = new
    return text


def _value(name, design, part, layer, more, sheet):
    if name in more:
        return more[name]
    if ":" in name and design is not None:  # ${R1:Value}
        owner, _colon, name = name.partition(":")
        for one in design.board.footprints:
            if one.reference == owner or one.uid == owner:
                return _of_part(name, one)
        return None
    if part is not None:
        found = _of_part(name, part)
        if found is not None:
            return found
    if name in sheet:
        return sheet[name]
    if name == "LAYER" and layer:
        return layer
    if name == "CURRENT_DATE":
        return datetime.date.today().isoformat()
    if design is None:
        return None
    title = design.board.title
    if name in _TITLE:
        return getattr(title, _TITLE[name])
    if name.startswith("COMMENT") and name[7:].isdigit():
        return title.comments.get(name[7:], "")
    if name in ("PROJECTNAME", "PROJECT_NAME"):
        return design.name
    if name in design.board.fields:
        return design.board.fields[name]
    own = design.rules.project.get("text_variables") if design.rules.project else None
    return own.get(name) if isinstance(own, dict) and name in own else None


def _of_part(name, part):
    low = name.lower()
    if low in ("reference", "value", "footprint", "datasheet", "description") or any(
        one.name.lower() == low for one in part.fields
    ):
        if low == "footprint" and hasattr(part, "pads"):
            return part.id
        if low == "reference":
            return field_value(part, "Reference")
        return field_value(part, name, "")
    return None


def of_project(design):
    """{name: text} of the project's own variables."""
    own = design.rules.project.get("text_variables") if design is not None and design.rules.project else None
    return own if isinstance(own, dict) else {}


def of_sheet(design, use):
    """{name: value} that counts on a schematic's sheet (netlist.Use), for `sheet`: its title block, its name, its number."""
    from . import netlist

    own, title = of_project(design), use.sheet.title
    found = {name: expand(getattr(title, key), None, more=own) for name, key in _TITLE.items()}
    found.update(("COMMENT%s" % number, expand(text, None, more=own)) for number, text in title.comments.items())
    found.update({
        "SHEETNAME": use.box.name if use.box is not None else "Root", "SHEETPATH": use.name, "SHEETFILE": use.file, "FILENAME": use.file,
        "#": use.page or "1", "##": str(len(netlist.uses(design.schematic))), "PAPER": use.sheet.paper,
    })
    return found
