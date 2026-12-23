# SPDX-License-Identifier: LGPL-2.1-or-later
"""The fabrication files looked at before they go out (ecad/fab_view.py) and written (fab.save)."""

import zipfile

from fission180.ecad import fab, fab_view, poly
from Fission180Tests import ecad_lamp

MM = 1_000_000


def area(prims):
    """Square mm of the areas and lines."""
    rings = []
    for prim in prims:
        if prim[0] == "area":
            rings += poly.clean(prim[1], "odd")
    return sum(poly.area([one]) for one in rings) / 1e12


def made(design=None, **how):
    design = design or ecad_lamp.lamp()
    return fab.make_all(design, fab.Options(**how))


def test_every_file_is_shown_with_a_name_a_person_knows():
    texts, _report = made()
    sheets = fab_view.read(texts)
    assert {one.name for one in sheets} == {n for n in texts if not n.endswith(("gbrjob", "csv"))}
    titles = [one.title for one in sheets]
    assert titles[:2] == ["Copper, top", "Copper, bottom"] and "Holes with copper" in titles and "Board outline" in titles
    assert [one.role for one in sheets[:2]] == ["F.Cu", "B.Cu"] and not any(one.problems for one in sheets)


def test_the_picture_is_where_the_board_is():
    design = ecad_lamp.lamp()
    pads = ecad_lamp.pads(design, "J1")
    top = fab_view.read(made(design)[0])[0]
    for x, y, _net in pads.values():
        boxes = [(min(p[0] for p in ring), min(p[1] for p in ring), max(p[0] for p in ring), max(p[1] for p in ring))
                 for kind, rings, *_ in top.prims() if kind == "area" for ring in rings[:1]]
        assert any(x1 < x < x2 and y1 < y < y2 for x1, y1, x2, y2 in boxes)


def test_the_board_as_made():
    sheets = fab_view.read(made()[0])
    seen = {name: (colour, prims) for name, colour, prims in fab_view.as_made(sheets, "top", "#112233")}
    assert list(seen) == ["base", "copper", "mask", "silk", "holes"]
    assert seen["mask"][0] == "#112233bc" and seen["copper"][1] and seen["silk"][1] and seen["holes"][1]
    whole, mask = area(seen["base"][1]), area(seen["mask"][1])
    assert 590 < whole < 600 and mask < whole - 5  # 30 x 20 mm with round corners; the pads are open


def test_openings_that_overlap_and_reach_over_the_edge():
    square = lambda x, y, s: [[(x, y), (x + s, y), (x + s, y + s), (x, y + s)]]  # noqa: E731
    board = [square(0, 0, 100)]
    rings = fab_view.covered(board, [square(10, 10, 10), square(15, 10, 10), square(95, 40, 10), square(200, 200, 10)])
    assert sum(poly.area([one]) for one in poly.clean(rings, "odd")) == 100 * 100 - 150 - 50


def test_an_open_outline_makes_no_board_but_the_files_still_show():
    design = ecad_lamp.lamp()
    design.board.graphics = [one for one in design.board.graphics if one.layer != "Edge.Cuts"]
    sheets = fab_view.read(made(design, check=False)[0])
    assert fab_view.as_made(sheets) == [] and sheets[0].prims()


def test_what_a_file_takes_away_is_cut_out():
    text = "%FSLAX46Y46*%\n%MOMM*%\n%ADD10R,10X10*%\n%ADD11R,4X4*%\nD10*\nX0Y0D03*\n%LPC*%\nD11*\nX0Y0D03*\n%LPD*%\nM02*\n"
    (sheet,) = fab_view.read({"x.gbr": text, "list.csv": "a,b\n", "drawing.pdf": b"%PDF"})
    assert sheet.kind == "other" and sheet.title == "x.gbr" and abs(area(sheet.prims()) - 84) < 1e-6


def test_colours_of_the_layer_stack():
    design = ecad_lamp.lamp()
    mask, silk = fab_view.look(design)
    assert mask == fab_view.MASKS["green"] and silk == fab_view.SILKS["white"]


def test_saved_as_files_or_as_one_zip(tmp_path):
    design = ecad_lamp.lamp()
    texts, report = made(design)
    texts["Lamp-drawing.pdf"] = b"%PDF-1.4"
    fab.save(texts, report, str(tmp_path / "a"), "Lamp")
    assert sorted(report.files) == sorted(one.name for one in (tmp_path / "a").iterdir()) and report.zip == "Lamp-gerbers.zip"
    fab.save(texts, report, str(tmp_path / "b"), "Lamp", together=True)
    assert report.files == ["Lamp-fabrication.zip"]
    with zipfile.ZipFile(tmp_path / "b" / report.zip) as pack:
        assert set(pack.namelist()) == set(texts) and pack.read("Lamp-drawing.pdf") == b"%PDF-1.4"


def test_older_files_in_the_folder_are_told(tmp_path):
    (tmp_path / "Lamp-In1_Cu.g1").write_text("x")
    (tmp_path / "Lamp-notes.txt").write_text("x")
    report = fab.write_all(ecad_lamp.lamp(), str(tmp_path))
    told = [one for one in report.notes if "earlier export" in one]
    assert len(told) == 1 and "Lamp-In1_Cu.g1" in told[0] and "notes" not in told[0]
    assert (tmp_path / "Lamp-In1_Cu.g1").exists()


def test_an_order_makes_the_same_as_write_all_and_changes_nothing():
    design = ecad_lamp.lamp()
    before = design.to_dict()
    order = fab_view.Order(design)
    order.look_over()
    texts, report = order.files()
    whole, told = made(design)
    drop = lambda texts: {k: [l for l in v.splitlines() if "CreationDate" not in l and not l.startswith("; DRILL file")] for k, v in texts.items()}  # noqa: E731, E741
    assert drop(texts) == drop(whole) and set(report.upload) == set(told.upload) and report.summary == told.summary
    assert report.problems == told.problems and design.to_dict() == before
    only, report = order.files("jlcpcb", ("positions",))
    assert list(only) == ["Lamp-all-pos.csv"] and only["Lamp-all-pos.csv"].startswith("Designator,Mid X") and not report.upload


def test_an_order_says_what_is_wrong_every_time():
    design = ecad_lamp.lamp()
    design.board.tracks = []
    order = fab_view.Order(design)
    order.look_over()
    assert any("still open" in one for one in order.files()[1].problems)
    assert any("still open" in one for one in order.files("jlcpcb", ("bom",))[1].problems)
    stopped = fab_view.Order(design)
    stopped.look_over(cancel=lambda: True)
    assert stopped.check_stopped and any("stopped" in one for one in stopped.files()[1].notes)


def test_an_order_makes_what_is_alike_for_all_makers_once():
    order = fab_view.Order(ecad_lamp.lamp())
    first = order.files()[0]
    assert order.sheets("jlcpcb") is order.sheets() and order.as_made("top", "jlcpcb") is order.as_made("top")
    second = order.files("jlcpcb")[0]
    assert second["Lamp-F_Cu.gtl"] is first["Lamp-F_Cu.gtl"] and second["Lamp-bom.csv"] != first["Lamp-bom.csv"]
