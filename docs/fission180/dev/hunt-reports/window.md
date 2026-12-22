# Form, part B: the workspace (branch `form/window`)

## Next

1. (done) `form_ui.py`: Create Form, the FORM tab, Finish / Cancel Form, undo inside, the registry's dialog
2. (done) `form_view.py`, `form_look.py`, `form_mouse.py`, `form_pick.py`, all icons, the right-click ring
3. (next) `form_edit_ui.py` (Edit Form), then picks outside the form (`form_outside.py`: curves, planes, faces)
4. browser folder, tooltips, Light and Neon, speed with 100 / 500 / 2,000 faces, scenarios of the four bodies

## For A, C and D: how tools plug in

`form_tools.py`'s first comment says it all. In short: `form_tools.TOOLS["Bridge"] = Tool("Bridge", needs,
options, run)` at the end of your own `form_*.py` (every `form_*.py` is imported by itself), the key is one of
`form_tools.ENTRIES`. **One visit has one `Cage` with all its form bodies as separate pieces**: a tool that makes
a body returns `form_tools.join(cage, new_cage)`.

A click scenario starts from `Fission180Tests/gui/form_steps.py` (where a point, edge or face is on the screen);
`gui/scenarios/form_first.py` shows how. Your tool's icon and ribbon entry are there already: it lights up as
soon as `TOOLS` has its key.

## For A: what the workspace asks of `form.py`

`form_draft.steps()` takes `form.py` as soon as it has `make` and `together`; until then `form_standin.py`, whose
first comment says what the four functions do (`make`, `together`, `cage_of`, `is_form`). `Fission180Type` is
"Form". The stand-in hides the visit's other steps from the timeline as `ExtrudeFollower`s of the first (`Source`).
