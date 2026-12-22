# Form, part B: the workspace (branch `form/window`)

## Next

1. `form_ui.py`: Create Form, the FORM tab, Finish Form, undo inside, the registry's dialog (in work)
2. `form_view.py`, `form_pick.py`, `form_edit_ui.py`
3. icons, tooltips, right-click ring, browser folder

## For A, C and D: how tools plug in

`form_tools.py`'s first comment says it all. In short: `form_tools.TOOLS["Bridge"] = Tool("Bridge", needs,
options, run)` at the end of your own `form_*.py` (every `form_*.py` is imported by itself), the key is one of
`form_tools.ENTRIES`. **One visit has one `Cage` with all its form bodies as separate pieces**: a tool that makes
a body returns `form_tools.join(cage, new_cage)`.
