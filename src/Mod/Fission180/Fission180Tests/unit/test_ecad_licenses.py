# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every part, 3D shape, simulation model, letter and icon that comes with the Electronics workspace has a known source and a
license that goes with Fission 180's (docs/fission180/third-party.md). A new file of another kind, a 3D model from a file or an icon that no
recipe of ours draws makes this fail: then its license is looked up, written down there, and named here."""

import os
import re
import runpy

import pytest

from fission180.ecad import lib_ops, parts
from fission180.ecad import model as m
from fission180.ecad.parts import packages, symbols

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(MODULE)))
PACKAGE = os.path.join(MODULE, "fission180")
OURS = "SPDX-License-Identifier: LGPL-2.1-or-later"
THIRD = os.path.join(REPO, "docs", "fission180", "third-party.md")


def _files():
    for root, folders, names in os.walk(os.path.join(PACKAGE, "ecad")):
        folders[:] = [one for one in folders if one != "__pycache__"]
        for name in names:
            yield os.path.join(root, name)


def test_the_core_is_our_own_code_and_nothing_else():
    """No data file, no font, no library of anybody's lies in ecad/: only Python files of ours, each with its license."""
    for path in _files():
        assert path.endswith(".py"), "%s: a file of another kind needs its license checked (third-party.md)" % path
        with open(path, encoding="utf-8") as file:
            assert OURS in file.read(300), path


def test_every_part_symbol_and_footprint_says_where_it_is_from():
    library, design = parts.library(), m.Design()
    assert (library.license, library.source) == (parts.LICENSE, parts.SOURCE)
    assert parts.LICENSE == "LGPL-2.1-or-later, free to use in your own designs"
    assert "own work" in library.source
    many = list(library.parts) + list(library.symbols) + list(library.footprints)
    assert len(many) > 900
    for one in many:
        assert lib_ops.origin_of(design, one) == (parts.LICENSE, parts.SOURCE), one.name
        assert not one.origin, "%s is from somewhere else: check it and write it down" % one.name


def test_every_one_is_made_by_code_of_ours():
    """What the library holds is what the makers give: nothing was put in besides."""
    library = parts.library()
    assert {one.name for one in library.symbols} == set(symbols.MAKERS)
    assert {one.name for one in library.footprints} == set(packages.NAMED)
    for part in library.parts:
        assert part.symbol.startswith("Fission180:") and (not part.footprint or part.footprint.startswith("Fission180:")), part.name


def test_every_3d_shape_is_made_from_sizes():
    """Every bundled 3D model is a recipe of our package generator; none is a file."""
    seen = 0
    for footprint in parts.library().footprints:
        for one in footprint.models:
            family, _values = packages.read_recipe(one.path)
            assert family.source, family.name  # (the standard or data sheets its sizes are from)
            seen += 1
    assert seen > 300


def test_every_simulation_model_is_written_by_us():
    """The makers' own SPICE models have terms of their own: none is here. Ours are called FISSION_..."""
    names = 0
    for part in parts.library().parts:
        card = part.spice.get("card", "")
        for name in re.findall(r"(?im)^\s*\.(?:model|subckt)\s+(\S+)", card):
            assert name.startswith("FISSION_"), "%s: %s" % (part.name, name)
            names += 1
    assert names > 20


def test_the_letters_are_drawn_by_us():
    with open(os.path.join(PACKAGE, "ecad", "stroke_font.py"), encoding="utf-8") as file:
        text = file.read()
    assert "nothing is taken from another font" in text
    assert not re.search(r"\bopen\(|\.ttf|\.shx|newstroke", text, re.IGNORECASE)  # (the glyphs stand in the file itself)


def _icons():
    """{the icons of the Electronics workspace: where they are named}"""
    out = {}
    for name in sorted(os.listdir(PACKAGE)):
        if name == "ribbon_config.py" or name.startswith("electronics"):
            if name.endswith(".py"):
                with open(os.path.join(PACKAGE, name), encoding="utf-8") as file:
                    for icon in re.findall(r'"((?:elec|workspace_electronics)\w*)"', file.read()):
                        out.setdefault(icon, name)
    folder = os.path.join(PACKAGE, "icons", "ui")
    there = {one[:-4] for one in os.listdir(folder) if one.endswith(".svg")}
    return {icon: where for icon, where in out.items() if icon in there} | {one: "icons/ui" for one in there if one.startswith(("elec_", "workspace_elec"))}


@pytest.mark.skipif(not os.path.isfile(os.path.join(REPO, "tools", "fission180", "make_icons.py")), reason="the tools are not here")
def test_every_icon_is_drawn_by_our_recipe():
    drawn = runpy.run_path(os.path.join(REPO, "tools", "fission180", "make_icons.py"), run_name="fission180_make_icons")
    ours = set(drawn["ICONS"]) | set(drawn["RAW"])
    icons = _icons()
    assert len(icons) > 60
    missing = {icon: where for icon, where in icons.items() if icon not in ours}
    assert not missing, "no recipe of ours draws them: whose are they?"


@pytest.mark.skipif(not os.path.isfile(THIRD), reason="the docs are not here")
def test_it_is_written_down():
    with open(THIRD, encoding="utf-8") as file:
        text = file.read()
    part = text[text.index("### The Electronics workspace"):]
    for words in ("symbols", "footprints", "3D shapes", "stroke font", "icons", "SPICE", "KiCad"):
        assert words.lower() in part.lower(), words


@pytest.mark.skipif(not os.path.isfile(os.path.join(REPO, "tools", "fission180", "ecad", "corpus.json")), reason="the tools are not here")
def test_the_boards_of_the_checks_name_their_license():
    import json

    with open(os.path.join(REPO, "tools", "fission180", "ecad", "corpus.json"), encoding="utf-8") as file:
        for one in json.load(file):
            assert one.get("license") and (one.get("demo") or (one.get("repo") and one.get("commit"))), one.get("id")
