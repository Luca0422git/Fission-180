# SPDX-License-Identifier: LGPL-2.1-or-later
"""A KiCad project as a whole: opened, saved, and nothing written where it should not be."""

import json

import pytest

from fission180.ecad import board_ops, model, parts
from fission180.ecad.kicad import pieces, project, sch, sexpr, sym

MM = 1_000_000
R = """(symbol "%s" (exclude_from_sim no) (in_bom yes) (on_board yes) (property "Reference" "R" (at 0 0 0))
  (symbol "R_1_1" (pin passive line (at 0 3.81 270) (length 1.27) (name "~") (number "1"))))"""


def sheet(uid, inside=""):
    return '(kicad_sch (version 20250114) (generator "eeschema") (uuid "%s") (paper "A4") (lib_symbols %s) %s)' % (
        uid, R % "Own:R", inside)  # fmt: skip


def box(uid, name, file):
    return ('(sheet (at 0 0) (size 9 9) (uuid "%s") (property "Sheetname" "%s" (at 0 0 0)) (property "Sheetfile" "%s" (at 0 0 0)))'
            % (uid, name, file))  # fmt: skip


PART = """(symbol (lib_id "%s") (at 10 10 0) (unit 1) (uuid "%s") (property "Reference" "R1" (at 0 0 0))
  (instances (project "Amp" (path "/top" (reference "R1") (unit 1)))))"""


@pytest.fixture()
def folder(tmp_path):
    """A project "Amp" with a sheet in a folder, a missing one, its own symbols, and KiCad's "Device" library."""
    made = tmp_path / "Amp"
    (made / "sub").mkdir(parents=True)
    (made / "lib").mkdir()
    inside = PART % ("Own:R", "p1") + PART % ("Device:C", "p2") + box("b1", "left", "sub\\\\Child.kicad_sch") + box("b2", "gone", "gone.kicad_sch")
    (made / "Amp.kicad_sch").write_text(sheet("top", inside))
    (made / "sub/child.kicad_sch").write_text(sheet("child"))
    (made / "Amp.kicad_pro").write_text(json.dumps({"meta": {"filename": "Amp.kicad_pro", "version": 3},
        "text_variables": {"REV": "7"}, "schematic": {"bus_aliases": {"USB": ["D+", "D-"]}}}))  # fmt: skip
    (made / "Amp.kicad_dru").write_text('(version 1)\n(rule "a" (constraint clearance (min 0.3mm)))\n')
    (made / "lib/own.kicad_sym").write_text(
        '(kicad_symbol_lib (version 20241209) (generator "x") %s %s)' % (R % "R", (R % "R9").replace('"R_1_1"', '"R9_1_1"'))
    )
    (made / "sym-lib-table").write_text("""(sym_lib_table (version 7)
      (lib (name "Own")(type "KiCad")(uri "${KIPRJMOD}/lib/own.kicad_sym")(options "")(descr "ours"))
      (lib (name "Else")(type "KiCad")(uri "/home/x/else.kicad_sym")(options "")(descr "")(disabled)))""")
    return made


def test_open(folder):
    design, report = project.open_project(folder)
    assert (design.name, design.schematic.root, design.schematic.project) == ("Amp", "Amp.kicad_sch", "Amp")
    assert sorted(design.schematic.sheets) == ["Amp.kicad_sch", "sub/Child.kicad_sch"]
    assert design.schematic.top.bus_aliases == {"USB": ["D+", "D-"]}
    assert design.rules.project["text_variables"] == {"REV": "7"} and "clearance" in design.rules.custom
    assert [one.id for one in design.library.symbols] == ["Own:R", "Own:R9"]
    said = report.text()
    for word in ("gone.kicad_sch", "Else", "Amp.kicad_pcb"):
        assert word in said
    # (where the disk takes Child for child, as on Windows, the file is simply there: nothing to say)
    assert ("child.kicad_sch" in said) != (folder / "sub/Child.kicad_sch").exists()
    for file in ("Amp.kicad_pro", "Amp.kicad_sch"):
        assert project.open_project(folder / file)[0].schematic.top.uid == "top"
    assert model.Design.from_dict(json.loads(json.dumps(design.to_dict()))) == design


def test_save_and_open_again(folder, tmp_path):
    design, _report = project.open_project(folder)
    before = design.copy()
    report = project.save_project(design, tmp_path / "new", "Amp")
    assert design == before  # (saving changes nothing in the design)
    assert {"Amp.kicad_sch", "Amp.kicad_pro", "Amp.kicad_dru", "sub/Child.kicad_sch", "lib/own.kicad_sym",
            "sym-lib-table"} <= set(report.files)  # fmt: skip
    assert "gone" in report.text()
    again, _report = project.open_project(tmp_path / "new")
    assert again.schematic == design.schematic and again.library == design.library
    assert again.rules.custom == design.rules.custom and again.rules.classes == design.rules.classes
    assert again.extra["kicad"]["elsewhere"] == ["Device"]
    assert "Else" in (tmp_path / "new/sym-lib-table").read_text()
    assert project.save_project(again, tmp_path / "new").files == []  # nothing new: no file is touched


def test_save_under_another_name(folder, tmp_path):
    design, _report = project.open_project(folder)
    design.schematic.sheets["Mix.kicad_sch"] = model.Sheet(uid="m")
    design.schematic.top.sheets.append(model.SheetBox(name="mix", file="Mix.kicad_sch"))
    project.save_project(design, tmp_path / "new", "Mix")
    again, _report = project.open_project(tmp_path / "new")
    assert (again.schematic.root, again.schematic.project, again.schematic.top.uid) == ("Mix.kicad_sch", "Mix", "top")
    assert again.schematic.top.symbols[0].instances == {"/top": ["R1", 1]}
    assert again.schematic.top.sheets[-1].file == "Mix_2.kicad_sch" and again.schematic.sheets["Mix_2.kicad_sch"].uid == "m"
    data = json.loads((tmp_path / "new/Mix.kicad_pro").read_text())
    assert data["meta"]["filename"] == "Mix.kicad_pro" and data["sheets"][0] == ["top", "Root"] and len(data["sheets"]) == 3


def test_a_design_made_here_brings_its_libraries(tmp_path):
    design = model.new_design("Lamp")
    symbol = sym.read_symbol(sexpr.parse(R % "Fission:R"))
    design.schematic.symbols["Fission:R"] = symbol
    top = design.schematic.top
    top.symbols.append(model.SheetSymbol(symbol="Fission:R", instances={"/" + top.uid: ["R1", 1]}))
    pad = model.Pad(number="1", width=MM, height=MM, layers=["F.Cu"])
    design.library.footprints.append(model.Footprint(name="0603", library="Fission", pads=[pad]))
    report = project.save_project(design, tmp_path / "Lamp")
    assert {"libraries/Fission.kicad_sym", "libraries/Fission.pretty/0603.kicad_mod", "sym-lib-table", "fp-lib-table"} <= set(report.files)
    again, said = project.open_project(tmp_path / "Lamp")
    assert again.library.symbols[0].id == "Fission:R" and again.library.footprints[0].id == "Fission:0603"
    assert said.notes == [] and len(again.board.layers) == len(design.board.layers)


@pytest.mark.parametrize("name, wanted", [
    ("../../etc/x.kicad_sch", "etc/x.kicad_sch"), ("/abs/x", "abs/x.kicad_sch"), ("C:\\dir\\x.kicad_sch", "C_/dir/x.kicad_sch"),
    ("a/./b..", "a/b.kicad_sch"), ("con.kicad_sch", "_con.kicad_sch"), ("", "unnamed.kicad_sch"), ("..", "unnamed.kicad_sch"),
    ("a\0b?.kicad_sch", "a_b_.kicad_sch"),
])  # fmt: skip
def test_safe_names(name, wanted):
    assert project.safe_name(name, ".kicad_sch") == wanted


def test_nothing_is_written_outside(tmp_path):
    design = model.new_design("../../Evil")
    schematic = design.schematic
    for file in ("../up.kicad_sch", str(tmp_path / "abs.kicad_sch"), "..\\win.kicad_sch", "UP.kicad_sch"):
        schematic.sheets[file] = model.Sheet()
        schematic.top.sheets.append(model.SheetBox(name=file, file=file))
    design.library.symbols.append(model.Symbol(name="X", library="../../lib"))
    design.library.footprints.append(model.Footprint(name="../../foot", library="../../lib"))
    design.extra["kicad"] = {"files": {"../more.kicad_sch": "(x)"}, "local": {"symbols": {"L": {"file": "../../l.kicad_sym"}}}}
    design.library.symbols.append(model.Symbol(name="Y", library="L"))
    goal = tmp_path / "a/b/c"
    report = project.save_project(design, goal)
    inside = {one for one in goal.rglob("*") if one.is_file()}
    assert {one for one in tmp_path.rglob("*") if one.is_file()} == inside and len(inside) == len(report.files)
    assert "up.kicad_sch" in report.text()
    again, _said = project.open_project(goal)
    assert len(again.schematic.sheets) == 5
    # a folder in it that is a link to somewhere else
    (tmp_path / "other").mkdir()
    (tmp_path / "d").mkdir()
    try:
        (tmp_path / "d/sub").symlink_to(tmp_path / "other")
    except OSError:
        pytest.skip("a link needs rights on Windows")
    schematic.sheets["sub/x.kicad_sch"] = model.Sheet()
    with pytest.raises(pieces.KiCadFileError, match="outside"):
        project.save_project(design, tmp_path / "d")
    assert not list((tmp_path / "other").iterdir()) and len(list((tmp_path / "d").iterdir())) == 1


def test_what_is_no_project(folder, tmp_path):
    with pytest.raises(pieces.KiCadFileError, match="no KiCad project"):
        project.open_project(tmp_path / "Amp/lib")
    with pytest.raises(pieces.KiCadFileError, match="not there"):
        project.open_project(tmp_path / "nowhere")
    with pytest.raises(pieces.KiCadFileError, match="is no KiCad project"):
        project.open_project(folder / "sym-lib-table")
    for name, text in (("Amp.kicad_sch", "(kicad_sch"), ("Amp.kicad_pcb", "nonsense"), ("Amp.kicad_pro", "[1"), ("Amp.kicad_sch", "")):
        old = (folder / name).read_text() if (folder / name).exists() else None
        (folder / name).write_text(text)
        with pytest.raises(ValueError, match=name.replace(".", r"\.")):
            project.open_project(folder)
        if old is None:
            (folder / name).unlink()
        else:
            (folder / name).write_text(old)
    (folder / "Amp.kicad_sch").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(pieces.KiCadFileError, match="not a text file"):
        project.open_project(folder)


def test_a_damaged_library_does_not_stop_the_project(folder, tmp_path):
    (folder / "lib/own.kicad_sym").write_text("(kicad_symbol_lib")
    design, report = project.open_project(folder)
    assert design.library.symbols == [] and '"Own" cannot be read' in report.text()
    assert "lib/own.kicad_sym" in project.save_project(design, tmp_path / "new").text()
    project.save_project(design, folder)
    assert (folder / "lib/own.kicad_sym").read_text() == "(kicad_symbol_lib"  # (left as it is)
    (folder / "sym-lib-table").write_text("(((")
    assert "sym-lib-table cannot be read" in project.open_project(folder)[1].text()


def test_one_damaged_footprint_leaves_the_others(folder, tmp_path):
    (folder / "own.pretty").mkdir()
    (folder / "own.pretty/good.kicad_mod").write_text('(footprint "good" (version 20241229) (generator "x") (layer "F.Cu"))')
    (folder / "own.pretty/bad.kicad_mod").write_text('(footprint "bad"))')
    (folder / "fp-lib-table").write_text('(fp_lib_table (lib (name "Own")(type "KiCad")(uri "$(KIPRJMOD)/own.pretty")(options "")(descr "")))')
    design, report = project.open_project(folder)
    assert [one.id for one in design.library.footprints] == ["Own:good"] and "bad.kicad_mod" in report.text()
    assert "own.pretty/bad.kicad_mod" in project.save_project(design, tmp_path / "new").text()


def test_a_project_of_kicad_5_opens_its_board(tmp_path):
    (tmp_path / "Old.pro").write_text("version=1")
    (tmp_path / "Old.kicad_pcb").write_text("(kicad_pcb (version 20171130) (host pcbnew 5.1.5) (layers (0 F.Cu signal) (31 B.Cu signal)))")
    design, report = project.open_project(tmp_path)
    assert "There is no schematic" in report.text()
    # no empty schematic beside the board: KiCad would take the parts off the board
    assert "Old.kicad_sch" not in project.save_project(design, tmp_path / "new").files
    again, _report = project.open_project(tmp_path / "new")
    assert project.save_project(again, tmp_path / "new").files == []
    design.schematic.top.labels.append(model.Label(text="A"))
    assert "Old.kicad_sch" in project.save_project(design, tmp_path / "new").files


def test_what_a_save_would_replace(folder, tmp_path):
    design, _report = project.open_project(folder)
    assert project.save_project(design, tmp_path / "new", look=True).files == [] and not (tmp_path / "new").exists()
    project.save_project(design, tmp_path / "new")
    (tmp_path / "new/sym-lib-table").write_text("of somebody else")
    assert project.save_project(design, tmp_path / "new", look=True).files == ["sym-lib-table"]
    assert (tmp_path / "new/sym-lib-table").read_text() == "of somebody else"


def test_a_sheet_named_from_the_projects_folder():
    assert sch.file_key("sub/a.kicad_sch", "${KIPRJMOD}/b.kicad_sch") == "b.kicad_sch"
    assert sch.file_key("sub/a.kicad_sch", "b.kicad_sch") == "sub/b.kicad_sch"


def test_a_folder_of_schematics_without_a_project(tmp_path):
    (tmp_path / "main.kicad_sch").write_text(sheet("top", box("b", "x", "a.kicad_sch")))
    (tmp_path / "a.kicad_sch").write_text(sheet("a"))
    assert project.open_project(tmp_path)[0].schematic.root == "main.kicad_sch"
    (tmp_path / "b.kicad_sch").write_text(sheet("b"))
    with pytest.raises(pieces.KiCadFileError, match="more than one"):
        project.open_project(tmp_path)


def test_further_top_sheets_are_kept(folder, tmp_path):
    tops = [{"filename": "Amp.kicad_sch", "name": "Amp", "uuid": "top"}, {"filename": "two.kicad_sch", "name": "two", "uuid": "2"}]
    (folder / "Amp.kicad_pro").write_text(json.dumps({"schematic": {"top_level_sheets": tops}}))
    (folder / "two.kicad_sch").write_text(sheet("2", box("b", "x", "three.kicad_sch")))
    (folder / "three.kicad_sch").write_text(sheet("3"))
    design, report = project.open_project(folder)
    assert "2 top sheets" in report.text()
    project.save_project(design, tmp_path / "new", "Other")
    for name in ("two.kicad_sch", "three.kicad_sch"):
        assert (tmp_path / "new" / name).read_text() == (folder / name).read_text()
    saved = json.loads((tmp_path / "new/Other.kicad_pro").read_text())["schematic"]["top_level_sheets"]
    assert [one["filename"] for one in saved] == ["Other.kicad_sch", "two.kicad_sch"]


def test_libraries_alone(folder):
    library, _report = project.open_library(folder / "lib/own.kicad_sym")
    assert library.name == "own" and [one.id for one in library.symbols] == ["own:R", "own:R9"]
    assert len(project.open_library(folder / "lib")[0].symbols) == 2
    with pytest.raises(pieces.KiCadFileError):
        project.open_library(folder / "sub")
    assert sch.clean("a\\.\\b") == "a/b"


def test_saving_leaves_libraries_alone_that_nobody_changed(folder):
    file = folder / "lib/own.kicad_sym"
    before = file.read_text()
    design, _report = project.open_project(folder)
    assert "lib/own.kicad_sym" not in project.save_project(design, folder).files and file.read_text() == before
    design.library.symbols[0].in_bom = False
    assert "lib/own.kicad_sym" in project.save_project(design, folder).files
    assert not project.open_project(folder)[0].library.symbols[0].in_bom


def test_a_save_that_fails_changes_nothing(folder, monkeypatch):
    design, _report = project.open_project(folder)
    before = {one: one.read_bytes() for one in folder.rglob("*") if one.is_file()}
    count = []

    def full(*given):
        count.append(given)
        if len(count) == 3:
            raise OSError("no space left")

    monkeypatch.setattr(project.os, "chmod", full)
    with pytest.raises(OSError, match="no space"):
        project.save_project(design, folder)
    assert {one: one.read_bytes() for one in folder.rglob("*") if one.is_file()} == before


def test_packages_that_are_only_on_the_board_get_a_library(tmp_path):
    design = model.new_design("Blink")
    board_ops.add_mounting_hole(design, 5_000_000, 5_000_000)
    board_ops.place_footprint(design, parts.footprint("R_0805"), 20_000_000, 5_000_000, 90, "back", "R1", "10k", nets={"1": "GND"})
    design.board.footprints[1].library = "Mine"  # (a name we do not make ourselves)
    project.save_project(design, tmp_path, "Blink")
    library, _report = project.open_library(tmp_path / "libraries" / "Mine.pretty")
    one, theirs = library.footprints[0], parts.footprint("R_0805")
    assert [(p.number, p.x, p.y, sorted(p.layers), p.net) for p in one.pads] == [(p.number, p.x, p.y, sorted(p.layers), "") for p in theirs.pads]
    assert model.field_value(one, "Reference") == "REF**" and model.field_value(one, "Value") == "R_0805"
    assert (tmp_path / "libraries" / "Fission180.pretty" / "MountingHole_3.2mm.kicad_mod").is_file()
    assert [row["name"] for row in project.read_table((tmp_path / "fp-lib-table").read_text())] == ["Fission180", "Mine"]


def test_a_persons_library_table_is_only_added_to(tmp_path):
    theirs = '(fp_lib_table\n  (version 7)\n  (lib (name "Own")(type "KiCad")(uri "${MY_LIBS}/Own.pretty")(options "")(descr "do not lose me"))\n)\n'
    (tmp_path / "fp-lib-table").write_text(theirs)
    design = model.new_design("Blink")
    board_ops.add_mounting_hole(design, 5_000_000, 5_000_000)
    project.save_project(design, tmp_path, "Blink")
    rows = project.read_table((tmp_path / "fp-lib-table").read_text())
    assert [(row["name"], row["descr"]) for row in rows] == [("Own", "do not lose me"), ("Fission180", "Made with Fission 180")]
    assert not project.save_project(design, tmp_path, "Blink").files
    (tmp_path / "fp-lib-table").write_text(theirs.replace('"Own"', '"Fission180"'))
    report = project.save_project(design, tmp_path, "Blink")
    assert 'has a library "Fission180" at another place' in report.text() and "fp-lib-table" not in report.files
