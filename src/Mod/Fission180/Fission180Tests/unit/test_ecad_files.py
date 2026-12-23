# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which program an electronics file is of, and what is opened of the files a person picks or drops."""

import json

import pytest

from fission180 import exchange_core
from fission180.ecad import files, model
from fission180.ecad.kicad import project

SHEET = '(kicad_sch (version 20250114) (uuid "%s") (paper "A4") (lib_symbols) %s)'
BOX = '(sheet (at 0 0) (size 9 9) (uuid "b") (property "Sheetname" "Power" (at 0 0 0)) (property "Sheetfile" "power.kicad_sch" (at 0 0 0)))'


@pytest.mark.parametrize("name, start, kind", [
    ("a.kicad_pro", "{}", "kicad"), ("a.sch", "EESchema Schematic File Version 4\n", "kicad"),
    ("a.sch", '<?xml version="1.0"?>\n<!DOCTYPE eagle SYSTEM "eagle.dtd">\n<eagle version="9.6.2">', "eagle"),
    ("a.brd", '<?xml version="1.0"?>\n<eagle version="7">', "eagle"), ("a.brd", "PCBNEW-BOARD Version 1", "kicad"),
    ("a.lbr", "<eagle>", "eagle"), ("a.lib", "EESchema-LIBRARY Version 2.4", "kicad"), ("a.lib", ".subckt X 1 2", ""),
    ("a.sch", "v 20130925 2", ""), ("a.pro", "QT += core", ""), ("a.txt", "EESchema", ""), ("a.sch", "", ""),
])  # fmt: skip
def test_told_apart_by_what_is_in_it(tmp_path, name, start, kind):
    path = tmp_path / name
    path.write_text(start)
    assert files.kind_of(path) == kind


def test_a_kicad_5_project_file(tmp_path):
    (tmp_path / "a.pro").write_text("version=1")
    (tmp_path / "a.sch").write_text("EESchema Schematic File Version 4")
    assert files.kind_of(tmp_path / "a.pro") == "kicad"


def test_refusals_are_sentences(tmp_path):
    (tmp_path / "a.sch").write_text("v 20130925 2")
    (tmp_path / "b.kicad_pcb").write_text("nonsense")
    (tmp_path / "c.kicad_sym").write_text("(kicad_symbol_lib)")
    for name, said in (("a.sch", "no electronics file"), ("b.kicad_pcb", "b.kicad_pcb"), ("c.kicad_sym", "a library"), ("d.sch", "no file")):
        with pytest.raises(files.FileError, match=said):
            files.read(tmp_path / name)
    with pytest.raises(files.FileError, match="no library"):
        files.read_library(tmp_path / "b.kicad_pcb")
    assert exchange_core.file_kind("x.kicad_pro") == "electronics"


def _project(folder):
    (folder / "Lamp.kicad_pro").write_text(json.dumps({"meta": {"filename": "Lamp.kicad_pro"}}))
    (folder / "Lamp.kicad_sch").write_text(SHEET % ("t", BOX))
    (folder / "power.kicad_sch").write_text(SHEET % ("p", ""))


def test_a_sheet_opens_its_project_and_says_so(tmp_path):
    _project(tmp_path)
    told = []
    design, report = files.read(tmp_path / "power.kicad_sch", lambda *at: told.append(at))
    assert design.schematic.root == "Lamp.kicad_sch" and "power.kicad_sch is a sheet of the project Lamp" in report.text()
    assert [one[0] for one in told] == sorted(one[0] for one in told) and len(told) >= 3
    (tmp_path / "alone.kicad_sch").write_text(SHEET % ("a", ""))
    assert files.read(tmp_path / "alone.kicad_sch")[0].schematic.root == "alone.kicad_sch"


def test_reading_and_saving_can_be_stopped(tmp_path):
    _project(tmp_path)

    class Stop(BaseException):
        pass

    def stop(fraction, _text=""):
        if fraction > 0.9:
            raise Stop

    design = files.read(tmp_path / "Lamp.kicad_pro")[0]
    with pytest.raises(Stop):
        project.save_project(design, tmp_path / "new", tell=stop)
    assert not (tmp_path / "new").exists()


def test_files_of_one_design_open_once(tmp_path):
    _project(tmp_path)
    given = ["/x/a.kicad_pcb", "/x/a.kicad_sch", "/x/b.step", "/x/a.kicad_pro", "/y/a.kicad_sch", "/x/c.brd", "/x/c.sch"]
    assert files.one_each(given) == ["/x/b.step", "/x/a.kicad_pro", "/y/a.kicad_sch", "/x/c.sch"]
    assert files.project_in(tmp_path).endswith("Lamp.kicad_pro") and files.read(tmp_path)[0].name == "Lamp"
    (tmp_path / "Two.kicad_pro").write_text("{}")
    assert files.project_in(tmp_path) == "" == files.project_in(tmp_path / "nowhere")


def test_which_editor_and_what_is_said():
    design = model.new_design("Lamp", 2)
    assert not files.board_first("a.kicad_pro", design) and files.board_first("a.kicad_pcb", design)
    design.board.footprints.append(model.Footprint(name="x"))
    assert files.board_first("a.kicad_pro", design)
    assert files.summary(design) == "1 part, a board of 2 copper layers"


def test_a_library_goes_into_the_designs_own():
    design, library = model.new_design("Lamp"), model.Library()
    library.symbols = [model.Symbol(name="R", library="A"), model.Symbol(name="C", library="A")]
    assert files.add_library(design, library) == (2, 0)
    library.symbols[0].in_bom = False
    assert files.add_library(design, library) == (0, 2)
    assert [(one.id, one.in_bom) for one in design.library.symbols] == [("A:R", False), ("A:C", True)]
    assert design.library.symbols[0] is not library.symbols[0]


def test_an_eagle_design_with_its_pours(tmp_path):
    from Fission180Tests.unit import test_ecad_eagle as eagle

    pour = '<polygon width="0.2" layer="1"><vertex x="1" y="1"/><vertex x="29" y="1"/><vertex x="29" y="19"/><vertex x="1" y="19"/></polygon></signal>'
    sch = eagle.saved(tmp_path, "a.sch", eagle.schematic(eagle.PARTS, eagle.SHEET))
    brd = eagle.saved(tmp_path, "a.brd", eagle.BOARD.replace("</signal>", pour, 1))
    design, report = files.read(sch)
    assert not files.board_first(sch, design) and files.board_first(brd, design)
    zones = [zone for zone in design.board.zones if zone.keepout is None]
    assert zones and all(zone.filled for zone in zones) and files._NOT_POURED not in report.text()


def test_what_is_kept_is_said(tmp_path):
    _project(tmp_path)
    (tmp_path / "power.kicad_sch").write_text(SHEET % ("p", "(hologram (at 1 2)) (hologram (at 3 4))"))
    (tmp_path / "Lamp.kicad_pcb").write_text(
        '(kicad_pcb (version 20241229) (generator "x") (layers (0 "F.Cu" signal) (2 "B.Cu" signal)) (net 0 "") '
        '(via (at 1 1) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (capping none) (filling yes) (net 0) (uuid "v")) '
        '(via (at 5 1) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (capping none) (filling none) (net 0) (uuid "w")))'
    )
    text = files.read(tmp_path / "Lamp.kicad_pro")[1].text()
    assert "Not understood, but kept as it is for KiCad: hologram (1)." in text
    assert "Kept for KiCad, but not used here: 1 via with closed or filled holes" in text
