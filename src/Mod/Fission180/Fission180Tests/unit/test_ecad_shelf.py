# SPDX-License-Identifier: LGPL-2.1-or-later
"""Libraries on this computer (ecad/shelf.py): found, searched, read in part, copied into a design and kept up to date. The files
are made by the tests."""

import json
import os

import pytest

from fission180.ecad import lib_ops as lib
from fission180.ecad import model as m
from fission180.ecad import sch_ops, script_sch, shelf
from fission180.ecad.kicad import mod, sym
from fission180.ecad.sch_ops import NotPossible

from .test_ecad_zipped import EAGLE

MM = 1_000_000


def write(folder, name, design, parts):
    """These parts of a design as a KiCad library in a folder, as the Library editor exports them."""
    library = lib.to_write(design, parts, name)
    (folder / (name + ".pretty")).mkdir(parents=True, exist_ok=True)
    (folder / (name + ".kicad_sym")).write_text(sym.write(library), encoding="utf-8")
    for one in library.footprints:
        (folder / (name + ".pretty") / (one.name + ".kicad_mod")).write_text(mod.save(one)[0], encoding="utf-8")


def drawings(*names, words="A regulator"):
    design = m.new_design()
    for name in names:
        lib.new_part(design, name, "U", words)
        lib.set_pins(design, name, lib.read_pins("1\tVIN\tpower_in\tleft\n2\tGND\tpower_in\n3\tVOUT\tpower_out"))
        lib.use_family(design, name, "sot23", {})
        lib.set_info(design, name, "MPN", name + "-TR")
    return design


@pytest.fixture
def place(tmp_path):
    write(tmp_path / "Libs", "Power", drawings("REG1", "REG2", 'Od"d\\1'), ["REG1", "REG2", 'Od"d\\1'])
    (tmp_path / "Libs" / "Old.lbr").write_text(EAGLE)
    made = shelf.Place("Mine", tmp_path / "Libs", cache=str(tmp_path / "cache" / "a.json"))
    made.refresh()
    return made


@pytest.fixture
def here(place):
    shelves = shelf.Shelves([place])
    shelf.use(shelves)
    yield shelves
    shelf.use(None)


# --------------------------------------------------------------------------------------------------- the index
def test_what_is_there(place):
    assert not place.problems and place.names() == ["Old", "Power"]
    assert sorted(row.id for row in place.rows)[0].startswith("Old:THING") and len(place.rows) == 4
    row = next(row for row in place.rows if row.title == "REG1")
    assert (row.description, row.number, row.footprint.split(":")[0], row.library) == ("A regulator", "REG1-TR", "Power", "Power")
    assert row.start and any(one.name.startswith("Od") for one in place.rows)


def test_the_same_as_reading_it_whole(place):
    """The quick look and the full reader find the same."""
    from fission180.ecad.kicad import project

    whole, _report = project.open_library(place.path / "Power.kicad_sym")
    rows = [row for row in place.rows if row.library == "Power"]
    assert [row.name for row in rows] == [one.name for one in whole.symbols]
    for row, one in zip(rows, whole.symbols):
        assert lib._drawing(place.symbol(row)) == lib._drawing(one)


def test_search(place):
    shelves = shelf.Shelves([place])
    names = lambda text: [row.title for row in shelves.search(text)]  # noqa: E731
    assert names("reg2") == ["REG2"] and names("regulator tr reg") == ["REG1", "REG2", "Od_d_1"] and names("nothing") == []
    assert len(names("")) == 4 and len(shelves.search("", 2)) == 2
    place.off = {"Power"}
    assert names("reg1") == [] and shelves.find("Power:REG1") is None
    place.off, place.on = set(), False
    assert names("") == []


def test_own_ones_come_first(tmp_path, place):
    write(tmp_path / "Own", "Own", drawings("A_REG1_LONG"), ["A_REG1_LONG"])
    own = shelf.Place("My Library", tmp_path / "Own", own=True)
    own.refresh()
    assert [row.title for row in shelf.Shelves([place, own]).search("reg1")] == ["A_REG1_LONG", "REG1"]


def test_the_cache(place, monkeypatch):
    kept = json.loads(open(place.cache).read())
    assert len(kept["files"]) == 2
    monkeypatch.setattr(shelf.Place, "_index", lambda *_: pytest.fail("read again"))
    again = shelf.Place("Mine", place.path, cache=place.cache)
    assert again.refresh() and not again.refresh()
    assert [row.id for row in again.rows] == [row.id for row in place.rows]
    monkeypatch.undo()
    open(place.cache, "w").write("{broken")
    third = shelf.Place("Mine", place.path, cache=place.cache)
    third.refresh()
    assert len(third.rows) == 4


def test_what_changes_is_read_again(place):
    write(place.path, "Power", drawings("REG7"), ["REG7"])
    old = next(row for row in place.rows if row.title == "REG1")
    with pytest.raises(shelf.ShelfError, match="REG1"):
        place.symbol(old)  # (the file is another one now; nothing is cut out at the old place)
    assert place.refresh() and [row.title for row in place.rows if row.library == "Power"] == ["REG7"]
    (place.path / "Old.lbr").unlink()
    assert place.refresh() and place.names() == ["Power"]


def test_missing_and_broken(tmp_path, place):
    gone = shelf.Place("Gone", tmp_path / "nowhere")
    assert gone.refresh() and "is not there" in gone.missing and not gone.refresh()
    (place.path / "Bad.kicad_sym").write_text("(kicad_symbol_lib (symbol")
    (place.path / "Bad2.lbr").write_text("<eagle><")
    place.refresh()
    assert len(place.problems) == 2 and len(place.rows) == 4
    assert len(shelf.Shelves([gone, place]).search("reg")) >= 2
    (tmp_path / "nowhere").mkdir()
    assert gone.refresh() and not gone.missing


def test_another_layout_is_read_whole(tmp_path):
    """One line, no line breaks: not as KiCad writes it."""
    folder = tmp_path / "x"
    write(folder, "Flat", drawings("REG1"), ["REG1"])
    file = folder / "Flat.kicad_sym"
    file.write_text(" ".join(file.read_text().split()))
    place = shelf.Place("x", file)
    place.refresh()
    assert [row.title for row in place.rows] == ["REG1"] and not place.rows[0].start
    assert place.symbol(place.rows[0]).pins


# ------------------------------------------------------------------------------------------------- into a design
def test_a_part_comes_with_all_of_it(place):
    shelves, design = shelf.Shelves([place]), m.new_design()
    loan = shelves.fetch(shelves.find("Power:REG1"))
    placed = sch_ops.place_part(design, loan, 0, 0).thing
    sch_ops.place_part(design, loan, 50 * MM, 0)
    library = design.library
    assert [len(many) for many in (library.parts, library.symbols, library.footprints)] == [1, 1, 1]
    part = library.parts[0]
    assert part.fields["MPN"] == "REG1-TR" and part.footprint == library.footprints[0].id == m.field_value(placed, "Footprint")
    assert "Mine" in part.origin["source"] and not part.origin.get("license")  # (not stated: not made up)
    assert lib.is_own(design, part) and not lib.why_not(design, part.name)


def test_by_its_name(here):
    design = m.new_design()
    sch_ops.place_part(design, "Power:REG2", 0, 0)
    script_sch.run(design, [{"do": "place", "part": "REG1", "at": [50, 50]}, {"do": "place", "part": "Old:THING", "at": [80, 50]}])
    assert lib.came_ids(design)[:2] == ["Power:REG2", "Power:REG1"] and len(design.library.parts) == 3
    with pytest.raises(NotPossible, match="There is no part"):
        sch_ops.place_part(design, "Power:REG99", 0, 0)
    assert shelf.lend_footprint("Power:" + here.places[0].print_names()[0].split(":")[1]) is not None


def test_a_name_that_is_taken(here):
    design = drawings("REG1", words="My own one")
    sch_ops.place_part(design, "Power:REG1", 0, 0)
    assert [one.name for one in design.library.parts] == ["REG1", "REG1 (Power)"]


def test_a_footprint_that_is_not_there(place):
    for one in (place.path / "Power.pretty").iterdir():
        one.unlink()
    shelves, design = shelf.Shelves([place]), m.new_design()
    did = sch_ops.place_part(design, shelves.fetch(shelves.find("REG1")), 0, 0)
    assert any("choose one" in note for note in did.notes) and not design.library.parts[0].footprint


def test_footprints_that_fit(place):
    shelves = shelf.Shelves([place])
    every = shelves.prints()
    assert every and shelves.prints("SOT*") == every and shelves.prints("QFN*") == [] and shelves.prints("", "zzz") == []


def test_model_files(tmp_path):
    folder = tmp_path / "Libs"
    (folder / "3dmodels" / "A.3dshapes").mkdir(parents=True)
    (folder / "Mine.3dshapes").mkdir()
    for one in ("3dmodels/A.3dshapes/a.step", "Mine.3dshapes/b.step"):
        (folder / one).write_text("x")
    place = shelf.Place("x", folder)
    find = lambda path: place.model_file("Mine", path)[len(str(folder)) + 1:].replace(os.sep, "/")  # noqa: E731
    assert find("${KICAD9_3DMODEL_DIR}/A.3dshapes/a.wrl") == "3dmodels/A.3dshapes/a.step"
    assert find("/somewhere/else/Mine.3dshapes/b.step") == "Mine.3dshapes/b.step" == find("Mine.3dshapes/b.step") and find("c.step") == ""
    assert place.model_file("Mine", "../../etc/passwd.step") == ""


def renewed(design, shelves):
    return lib.renew(design, {id_: shelves.fetch(shelves.find(id_)) for id_ in lib.came_ids(design)})


def test_what_the_library_changed_comes_along(here, place):
    design = m.new_design()
    sch_ops.place_part(design, "Power:REG1", 0, 0)
    sch_ops.place_part(design, "Power:REG2", 50 * MM, 0)
    assert not renewed(design, here).changed
    newer = drawings("REG1", "REG2", words="A better regulator")
    for name in ("REG1", "REG2"):
        lib.symbol_of(newer, name).pins[0].name = "INPUT"
    write(place.path, "Power", newer, ["REG1", "REG2"])
    place.refresh()
    lib.set_info(design, "REG2", "MPN", "changed here")
    did = renewed(design, here)
    assert [one.name for one in did.changed] == ["REG1"] and any("REG2" in note and "left as" in note for note in did.notes)
    lib.update_placed(design)
    names = {m.field_value(one, "Value"): [pin.name for pin in drawn.pins][0] for one, drawn in (
        (one, design.schematic.symbols[one.drawn_as or one.symbol]) for one in design.schematic.sheets[design.schematic.root].symbols)}
    assert names == {"REG1": "INPUT", "REG2": "VIN"}
    assert m.field_value(sch_ops.symbol_called(design, "U1")[0][2], "Description") == "A better regulator"
    assert not renewed(design, here).changed


def test_the_kicads_of_this_computer(tmp_path, monkeypatch):
    for name, said in (("a", '(generator_version "9.0")'), ("b", '(generator_version "10.0")'), ("c", ""), ("empty", None)):
        (tmp_path / name / "symbols").mkdir(parents=True)
        if said is not None:
            (tmp_path / name / "symbols" / "Device.kicad_sym").write_text("(kicad_symbol_lib (version 20241209) %s)" % said)
    folders = [str(tmp_path / one) for one in ("a", "b", "c", "empty", "nowhere", "a")]
    assert shelf.installed_kicads(folders) == [("KiCad 10.0", folders[1]), ("KiCad 9.0", folders[0]), ("KiCad", folders[2])]
    monkeypatch.setenv("FISSION180_KICAD", folders[0])
    assert shelf.installed_kicads() == [("KiCad 9.0", folders[0])]
    monkeypatch.setenv("FISSION180_KICAD", "")
    assert shelf.installed_kicads() == []


def test_the_facts_of_a_part_come_back(tmp_path):
    """Where it stands, who sells it, how it is simulated: written into the library file and read again."""
    design = drawings("REG1")
    lib.set_info(design, "REG1", "category", "Power/Regulators")
    lib.set_info(design, "REG1", "Supplier", "Shop")
    lib.set_spice(design, "REG1", "Q", "1 2 3", "MYQ", ".model MYQ NPN")
    write(tmp_path, "One", design, ["REG1"])
    made = shelf.Place("Mine", tmp_path)
    made.refresh()
    row = made.rows[0]
    assert (row.category, row.supplier, row.number) == ("Power/Regulators", "Shop", "REG1-TR")
    part = shelf.Shelves([made]).fetch(row).thing
    assert (part.category, part.fields["Supplier"], part.spice) == ("Power/Regulators", "Shop", design.library.parts[0].spice)
    assert not [key for key in part.fields if "Simulation" in key or key == "Category"]
