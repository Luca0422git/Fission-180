# SPDX-License-Identifier: LGPL-2.1-or-later
"""${...} on a schematic's sheets. The expected texts are what kicad-cli 10.0.9 draws of a design made for the question (2026-12-23)."""

from fission180.ecad import model as m
from fission180.ecad import netlist, sch_ops, textvars


def design():
    out = m.new_design("t")
    out.rules.project["text_variables"] = {
        "TITLE": "project title", "VERSION": "1.2", "DATE": "some day", "BOTH": "${VERSION}/${TITLE}", "LOOP": "${LOOP}", "COMMENT1": "project c1",
    }
    title = out.schematic.top.title
    title.title, title.date, title.revision = "${TITLE} of ${VERSION}", "${DATE}", "${VERSION}"
    box = sch_ops.add_sheet(out, "Child sheet", 0, 0).thing
    root = netlist.uses(out.schematic)[0]
    box.pages = {root.path: "7"}
    box.fields.append(m.Field("OWN", "own of the box", 0, 0))
    child = out.schematic.sheets[box.file].title
    child.title, child.date, child.revision = "child title", "2020-01-01", "B"
    return out


def said(text, number):
    made = design()
    use = netlist.uses(made.schematic)[number]
    return textvars.expand(text, made, sheet=textvars.of_sheet(made, use))


def test_as_kicad_draws_them():
    for text, first, second in (
        ("${TITLE}", "project title of 1.2", "child title"),
        ("${ISSUE_DATE}", "some day", "2020-01-01"),
        ("${REVISION}", "1.2", "B"),
        ("${COMMENT1}", "", ""),  # (the title block's empty line counts, not the project's variable)
        ("${BOTH}", "1.2/project title of 1.2", "1.2/child title"),
        ("${LOOP}", "${LOOP}", "${LOOP}"),
        ("${NOPE}", "${NOPE}", "${NOPE}"),
        ("${PAPER}", "${PAPER}", "${PAPER}"),
        ("${SHEETNAME}", "t", "Child sheet"),
        ("${SHEETPATH}", "/", "/Child sheet/"),
        ("${##}", "2", "2"),
        ("${OWN}", "${OWN}", "own of the box"),
        ("${VERSION}", "1.2", "1.2"),
    ):
        assert (said(text, 0), said(text, 1)) == (first, second), text
    assert said("${#}", 1) == "7"


def test_what_a_sheet_is_called():
    made = design()
    assert [textvars.sheet_name(made, use) for use in netlist.uses(made.schematic)] == ["project title of 1.2", "Child sheet"]
    made.schematic.top.title.title = ""
    assert textvars.sheet_name(made, netlist.uses(made.schematic)[0]) == "Sheet 1"
