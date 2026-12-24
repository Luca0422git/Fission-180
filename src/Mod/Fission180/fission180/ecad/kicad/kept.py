# SPDX-License-Identifier: LGPL-2.1-or-later
"""What of a KiCad file Fission 180 keeps without using it, in sentences for the person: nothing is kept in silence.

    kept.notes(design) -> ["Kept for KiCad, but not used here: 2 reference points (not drawn), ..."]

The readers put what they have no place for into `extra`, as KiCad's own text. USED names what our code does look at there and
what means nothing to a person; KNOWN what KiCad does with the rest; a name in neither is one we have never met."""

import collections
import dataclasses

from .. import drawings

USED = {
    "attr", "dimension", "do_not_autoplace", "duplicate_pad_numbers_are_jumpers", "embedded_fonts", "fields_autoplaced", "general",
    "instances", "lib_symbols", "locked", "pin", "placed", "private", "pts", "polygon", "rule_area", "sheet_instances",
    "sheetfile", "sheetname", "solder_mask_margin", "table", "target", "teardrop", "uuid",
}  # fmt: skip
DRAWN = {"dimension", "table", "target"}  # (by ecad/drawings.py, unless one is damaged)
KNOWN = {  # KiCad's name: (one, several) of it, with what is missing here
    "capping": ("via with closed or filled holes (the maker does not hear of it from here)",
                "vias with closed or filled holes (the maker does not hear of it from here)"),
    "component_classes": ("part in a component class", "parts in component classes"),
    "die_length": ("pad with a length inside the chip (not counted in trace lengths)",
                   "pads with a length inside the chip (not counted in trace lengths)"),
    "embedded_files": ("place with files inside the project", "places with files inside the project"),
    "generated": ("tuned trace or other pattern (its copper is there, but it is not tuned again)",
                  "tuned traces and other patterns (their copper is there, but they are not tuned again)"),
    "href": ("link on a text", "links on texts"),
    "loss_tangent": ("electric value of the board's material", "electric values of the board's material"),
    "placement": ("area that places parts", "areas that place parts"),
    "point": ("reference point (not drawn)", "reference points (not drawn)"),
    "teardrops": ("teardrop setting", "teardrop settings"),
    "tenting": ("pad with its own solder mask cover", "pads with their own solder mask cover"),
    "undrawn": ("dimension, table or mark that cannot be read (not drawn)", "dimensions, tables or marks that cannot be read (not drawn)"),
    "units": ("package that says which pads belong to which unit", "packages that say which pads belong to which unit"),
    "zone_layer_connections": ("via that is joined to some layers only", "vias that are joined to some layers only"),
}  # fmt: skip
SAME = {"covering": "capping", "filling": "capping", "plugging": "capping"}  # (one via has all four)


def names(design):
    """{KiCad's name of a node: how many things have it kept}, without what is used."""
    found = collections.Counter()
    waiting = [design]
    while waiting:
        one = waiting.pop()
        for field in dataclasses.fields(one):
            value = getattr(one, field.name)
            if field.name == "extra" and isinstance(value, list):
                heads = {text[1:].split(None, 1)[0].strip("()\"") for text in value if isinstance(text, str) and len(text) > 2}
                if heads & DRAWN and getattr(one, "kind", "") == "other" and drawings.kept(one) is None:
                    found["undrawn"] += 1
                found.update({SAME.get(head, head) for head in heads if _says(value, head)} - USED)
            elif dataclasses.is_dataclass(value):
                waiting.append(value)
            elif isinstance(value, (list, tuple, dict)):  # (of things, or of numbers: a pour has a million points)
                inside = value.values() if isinstance(value, dict) else value
                if dataclasses.is_dataclass(next(iter(inside), None)):
                    waiting.extend(inside)
    return found


def _says(extra, head):
    """KiCad writes a via's holes and masks also when nothing is set: "(capping none)" is nothing to tell."""
    if head not in ("capping", "covering", "filling", "plugging", "tenting", "embedded_files"):
        return True
    rest = " ".join(text for text in extra if text.startswith("(" + head))
    for idle in ("(", ")", '"', head, "front", "back", "none", "no"):
        rest = rest.replace(idle, " ")
    return bool(rest.strip())


def notes(design):
    found = names(design)
    known = ["%d %s" % (found[name], KNOWN[name][found[name] != 1]) for name in KNOWN if found[name]]
    new = ["%s (%d)" % (name, found[name]) for name in sorted(found) if name not in KNOWN]
    out = []
    if known:
        out.append("Kept for KiCad, but not used here: %s." % ", ".join(known))
    if new:
        out.append("Not understood, but kept as it is for KiCad: %s." % ", ".join(new[:12]) + (" And %d more." % (len(new) - 12) if len(new) > 12 else ""))
    return out
