<!-- A copy of docs/fission180/parity/form-window.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: the Form workspace and Edit Form

How Fusion's Form workspace behaves, and what Fission 180 does. Code: `form_ui.py`, `form_draft.py`,
`form_view.py`, `form_look.py`, `form_mouse.py`, `form_pick.py`, `form_edit.py`, `form_edit_ui.py`,
`form_outside.py`, `form_tools.py`; the plan: `docs/fission180/dev/briefs/form.md`, part B.

**How far this is confirmed.** Autodesk's help and forum pages could not be opened from the session that wrote
this (its network settings do not allow the sites). **Help**: read as a web search's summary of that page,
not on the page itself. **Guess**: not found; Fission's own choice.

Pages (under `https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/`):
[Edit Form](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/FRM-MODIFY-EDIT-FORM.htm),
[display of a T-Spline body](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-06980CC1-3DD3-4C84-BBF4-EDFFAD4E50A7.htm),
[Modify tools](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/FRM-MODIFY-TOOLS.htm),
[Utilities](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/FRM-UTILITIES.htm).

| Subject | What Fusion does | Source | Fission 180, where Fusion's is not known |
|---|---|---|---|
| The tab | Create Form opens the contextual FORM tab in place of the design's tabs; Finish Form makes ordinary bodies | Help | The design's own tools and keys are refused with a sentence while a form is open |
| Other workspaces | Simulation, Animation, Manufacture, View and a new drawing wait for Finish Form | Guess | A sentence says so; the form is drawn in the design's own view alone |
| Undo | Every tool is a step inside the form | Guess | After Finish Form, Ctrl+Z goes back into the form |
| An open form | Finish Form makes a surface body of it | Help | It is said which body is open and how to close it |
| Edit | The timeline's step opens the form again | Help | Later steps are worked out again at Finish Form |
| Display | Box, Control Frame, Smooth: Alt+1, 2, 3 | Help | Starts in Smooth |
| Double click | An edge: its loop. A face: the body. A face, then the one beside it by double click: the row of faces | Help | The row crosses four-cornered faces. On the rim of an open body the whole rim is taken; a loop stops at star points (Guess) |
| Keys | Grow Shift+Up, Shrink Shift+Down, loop Alt+P, loop grow Alt+O, Invert Alt+N | Help | Loop grow takes one more edge at each end: Guess. Ring Alt+L, Select Next / Previous Alt+Right / Left: Guess |
| Edit Form | One manipulator: arrows, planes, discs, scale cubes; Transform Mode shows some of them | Help | |
| Coordinate Space | World, View, Selection, Local Per Entity | Help | World first: Guess |
| Alt+drag | Pulls new faces out; Alt+Ctrl keeps creases | Help | |
| Soft Modification | Takes the points round about along | Help | The names and order of its rows: Guess |
| Object Snap | After a move the vertices go to the closest place on solid, surface and mesh bodies; Offset (0 at first); Snap Direction World Space or View Space | Help: Snap vertices to objects, Edit Form reference | `form_snap.py`. It snaps when the mouse button is let go. Smooth: the surface at the vertex goes there; Box and Control Frame: the control point (Guess). Any body in sight counts, sketches and planes do not (forum). Face, Insert Edge, Subdivide and Insert Point have the box too, with Offset: the points they add go to the nearest place; a corner of Face goes where the mouse meets the body, so a form can be drawn over a scan. The bodies are read once (3 s for a million triangles), then again only when they change. |
| Symmetry | The other side moves along and is marked | Help | Marked in green: Guess |
| A finished body's lines | Every form face becomes a surface of its own (a training video, by a search's summary) | Help | Which lines Fusion draws on it is not known. Guess: none of the smooth inner ones, only creases and open edges (`form_lines.py`) |
