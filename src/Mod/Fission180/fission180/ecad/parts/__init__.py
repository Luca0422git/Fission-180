# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's own electronic parts: symbols, footprints and parts, all made by code in this folder.

    library() -> model.Library      everything (made once, then kept: copy() what you change)
    find("led 0805") -> [Part]      the best ones first; find("", "Connectors"): a whole category
    part("LED 0805"), symbol("Fission180:LED"), footprint("Fission180:LED_0805") -> a new object each time, or None
    categories() -> ["Resistors", ...]

License: LGPL-2.1-or-later, Fission 180's own work, with the permission to use the parts freely in one's own designs
(docs/fission180/parts-license.md). The sizes are from the standards and data sheets named in each package's
description; where a part's pins were checked: Part.source."""

from functools import lru_cache

from .. import model as m
from ... import find_words
from ...i18n import tr

LIBRARY = "Fission180"
LICENSE = tr("LGPL-2.1-or-later, free to use in your own designs")  # (the permission's words: docs/fission180/parts-license.md)
SOURCE = (
    tr("Fission 180's own work: drawn and worked out by its code (fission180/ecad/parts) from the sizes in the standards"
    " (IPC-7351B, JEDEC, IEC) and the makers' data sheets that each entry names")
)


def _bare(text):
    library, colon, name = text.partition(":")
    return name if colon and library == LIBRARY else ("" if colon else text)


def symbol(id):
    """A new Symbol by "Fission180:R" or "R"; None when there is none."""
    from . import symbols

    name = _bare(id)
    return symbols.make(name) if name in symbols.MAKERS else None


def footprint(id):
    """A new Footprint by "Fission180:R_0805" or "R_0805"; None when there is none."""
    from . import packages

    name = _bare(id)
    return packages.make(name) if name in packages.NAMED else None


def part(name):
    """A copy of the Part of that name, or None."""
    from .parts import PARTS

    return next((one.copy() for one in PARTS if one.name == name), None)


def categories():
    from .parts import PARTS

    return list(dict.fromkeys(one.category for one in PARTS))


@lru_cache(maxsize=1)
def library():
    """All of it as one model.Library. The same object each time."""
    from . import packages, symbols
    from .parts import PARTS

    return m.Library(
        name=LIBRARY, description=tr("The parts Fission 180 brings"), license=LICENSE, source=SOURCE,
        symbols=[symbols.make(name) for name in symbols.MAKERS],
        footprints=[packages.make(name) for name in packages.NAMED],
        parts=PARTS,
    )


@lru_cache(maxsize=1)
def _index():
    from .parts import PARTS

    return [
        (one, one.name.lower(), find_words.hay(one.name, one.value, one.category, one.description, one.symbol, one.footprint, *one.fields.values()))
        for one in PARTS
    ]


def find(text="", category=None):
    """The parts in which every word of `text` is found, the closest names first."""
    words = find_words.words(text)
    whole = " ".join(words)
    found = []
    for place, (one, name, everything) in enumerate(_index()):
        if category and one.category != category:
            continue
        if all(word in everything for word in words):
            in_name = sum(word in name.split() for word in words) + 0.5 * sum(word in name for word in words)
            found.append((name != whole, not name.startswith(whole), -in_name, place, one))
    return [entry[-1] for entry in sorted(found, key=lambda entry: entry[:4])]
