# Track B: the sculpt workspace, checked against what Luca asked for (2026-12-23)

Luca's words: "Sculpt workspace: box/plane/cylinder/sphere forms, edit form, insert edge, crease, bridge, symmetry,
convert to a valid B-rep solid", and for every feature MCP tools, docs, undo, save and reopen, headless tests.
The workspace is there since 0.1.0-beta.5.1 (not released; the plan was `form.md`, the reports are
`../hunt-reports/{solid,window,modify,create}.md`). This track proves it or fixes it.

## What a person does and gets

SOLID > CREATE > Create Form; a shape of clay with few faces; pull, crease, bridge, mirror; Finish Form. An ordinary
solid is in the timeline: it can be filleted, hollowed, cut, exported and printed. A double click opens the form
again, and the steps after it follow. An AI app does the same with `create_form`, `edit_form` and `get_form`.

## How it is proven

1. The table below: one headless test for each cell, by name. A window scenario alone does not count.
2. `Fission180Tests/headless/form_solid_search.py`: seeded random but sensible edits; every closed cage has to give a
   solid that is sound (BRepCheck and FreeCAD's check with the boolean test), closed, one, the right way out, of the
   limit surface's volume (measured from its small faces), and nowhere off that surface. A form that crosses itself
   (found by FreeCAD's Mesh module, not by our code) is said in words and never becomes a solid.
3. `Fission180Tests/headless/form_after_check.py`: ten finished forms and what comes next: shell, fillet, combine,
   split, a hole in a flattened face, STEP and 3MF out and in, a section, mass, and the form edited again under them.
4. Numbers for speed with 100, 500 and 2,000 faces, taken twice.

Left out: hands in the headset (forms are made on a computer), another name for the workspace, a rounded outside
corner of a sheet, anything `form.md` left out.
