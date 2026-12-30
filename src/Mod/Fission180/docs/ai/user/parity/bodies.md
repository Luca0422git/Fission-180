<!-- A copy of docs/fission180/parity/bodies.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: body tools (outline 7.6 / 7.8): Combine, Split Body, Move/Copy, Delete, Appearance, Physical Material

Source: Fusion's documented behaviour (public help topics on Combine, Split Body, Move/Copy,
Delete, Appearance and Physical Material) and everyday use. Not yet checked against Luca's own
screen captures (outline 2.4); the choices marked **(assumed)** need his confirmation.
Status: **first pass, not yet signed off**.

Code (all in `src/Mod/Fission180/fission180/`):

| File | What |
|---|---|
| `bodies.py` | helpers every multi-body tool uses: `list_bodies(doc)`, `new_body(doc, label)`, `active_body(doc)`, `set_active_body(body)`, `find_body(doc)`, `body_of(obj)`, `global_shape()`, `to_local()`, `mass(body)` / `density(body)`, bodies "used up" by a step (`consumed`, `sync_consumed`; not in the design: `unlisted`, `present_bodies`, `solid_bodies`, `keep_hidden`) |
| `combine.py`, `combine_ui.py` | Combine (document side / dialog) |
| `split.py`, `split_ui.py` | Split Body |
| `move.py`, `move_ui.py` | Move/Copy (the manipulator is `move_ui.Triad`) |
| `delete.py`, `delete_ui.py` | Delete (Del), the Delete Face step |
| `appearance.py`, `appearance_ui.py` | Appearance |
| `material.py`, `material_ui.py` | Physical Material |
| `bodies_panel.py` | the dialog base all of them share (selection boxes, preview, OK/Cancel/Esc/Enter, Ctrl+Z) |
| `bodies_gui.py` | the view provider of their timeline steps; a document watch that keeps the view in line after recomputes, undo and deletes |

## When a body appears in the browser (2026-11-02)

| Fusion | Fission 180 |
|---|---|
| A body is made by its first solid feature (Extrude's New Body adds Bodies > Body1); a new design or a sketch alone has no body (**Autodesk** tutorial and **Forum** "Body missing from browser", search summaries) | Fission 180 holds a new design's first sketch in a PartDesign Body made by Create Sketch. A body with no step that makes a shape yet (`bodies.is_empty`: only its origin, sketches, construction) is not listed in the browser, also in a component; its sketches are. The first solid step goes into it and it is listed from then on. Hidden, surface, sheet metal and rolled-back bodies stay listed. Details and the Esc / Undo cases: `parity/timeline-browser.md`, "No body before the first solid". |

## What gets built (and why)

| Tool | Built as |
|---|---|
| Combine | a "Combine" step (`PartDesign::FeaturePython`, Fission180Type `Combine`) at the history marker of the target body; with New Body the first step of a new body. It links the step each tool body ended with when the Combine was made, so later steps of a kept tool body do not change an earlier Combine, and edits of earlier steps flow through (golden `bodies_combine_follows_tool`). FreeCAD's `PartDesign::Boolean` was not used: it adopts the tool bodies as its children (they move with the target and drop out of the body list) |
| Split Body | a "Split Body" step in the split body (it keeps one piece) + one new body per other piece, whose first step (hidden) takes that piece from the split. The body keeps the biggest piece; equal pieces: the one nearest the origin in X, then Y, then Z **(assumed)**. Pieces are matched by where they were, so edits of earlier steps keep each piece in its body |
| Move/Copy | a "Move" step at the end of each moved body (it moves the body's solid; later steps build on the moved solid, sketches made earlier stay where they are, as in Fusion). Create Copy: a "Move" step outside the bodies that copies the body's solid as it was at that point and moves it; a new body starts from it. One step per body, sharing a MoveId: editing one edits them all. The movement is stored as numbers (a placement), like Fusion's Move feature |
| Delete on faces | a "Delete Face" step: the faces go and the faces around them grow to close the gap (OpenCASCADE defeaturing) |
| Physical Material | the body's FreeCAD `ShapeMaterial` (FreeCAD's material library), on every step of the body |
| Appearance | stored in the design (a hidden JSON property of the body), so it is saved and undone with Ctrl+Z; put on every step's view after each recompute and undo |

## Behaviour spec: Move Object Faces (modify-2, 2026-10-14)

Sources (A = Autodesk help; F = Autodesk Community forum; G = guess, to be checked against
Fusion):

1. Autodesk help, "Move/Copy" (`SLD-MOVE-COPY-GEOMETRY`): Move Object Bodies / Components /
   Faces / Sketch Objects (https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-MOVE-COPY-GEOMETRY.htm).
2. Autodesk blog, "Timeline edits in Fusion" and "QUICK TIP: Edit Imported Geometry with Direct
   Editing" (moving faces of a body as a direct edit that is a timeline step)
   (https://www.autodesk.com/products/fusion-360/blog/timeline-edits-in-fusion/,
   https://www.autodesk.com/products/fusion-360/blog/quick-tip-edit-imported-geometry-direct-editing/).
3. Autodesk Community, "Edit Feature in Timeline does not work for Move"
   (https://forums.autodesk.com/t5/fusion-design-validate-document/edit-feature-in-timeline-does-not-work-for-move/m-p/7706360).

| # | Fusion | Fission 180 | Source |
|---|---|---|---|
| F1 | Move Object Faces: pick faces of a body, move them with the manipulator or typed values; the faces next to them stretch along, the body stays one solid | Same: Move Object Bodies / Faces; with Faces, click faces of one body (again: drop it); Free Move, Translate, Rotate, Point to Point and Point to Position work as for bodies; the manipulator starts at the middle of the picked faces | A (1, 2) |
| F2 | Changing Move Object clears the selection | Same | G |
| F3 | Create Copy is for bodies (and components) | Hidden for Faces | G |
| F4 | A Move of faces is a "Move" step in the timeline, double-click edits it | Same: a Move step in the faces' body (`move_face.py`): a feature closed by the faces (a boss, a hole) is moved whole; a flat face is replaced onto its moved plane (Replace Face's code); a face moved within its own plane changes nothing | A (1), F (3) |
| F5 | A move that cannot be made (the part would come apart) | The dialog says why, OK waits | G |

## What the user does (and what Fission 180 does)

### Combine (MODIFY > Combine)

| Fusion | Fission 180 |
|---|---|
| Target Body, Tool Bodies, Operation Join / Cut / Intersect, New Component, Keep Tools (**Autodesk**, *Combine reference*: New Component "creates a new component with the results") | Target Body, Tool Bodies, Operation Join / Cut / Intersect, **New Body** (a Fission 180 extra from before components: the result goes into a new body, the target is used up like the tools **(assumed)**), **New Component** (components-2: the result is the body of a new component, made in the active component; the target and the tools are used up; New Body is greyed while it is on; unticking it in an edit joins the target again and the component goes), Keep Tools |
| nothing selected: the dialog waits for the target | same; the Target Body box takes the first click, then the Tool Bodies box every further one (a click on a picked tool drops it, also where the Join preview is drawn over it: the click means the body really under the pointer) |
| bodies selected first | taken at once: the first is the target, the others tools |
| live preview | same; the tool bodies stay visible, see-through, while the dialog is open (they can be clicked to drop them) |
| tool bodies disappear after OK (Keep Tools off): they are no longer in the design | they are taken out of the design while the Combine is part of it: not listed in the browser's Bodies folder (also while another dialog is open: Move/Copy, a second Combine...), not counted, drawn (a Full Assembly drawing, its parts list), exported, inserted into another design, studied, shown to the AI (`get_design`), taken by a window selection, repeated in a copy of its component (Paste New, a component pattern: the copy's body is used up with it); Show All Bodies and the marking menu's Show All leave them hidden (`show_all.py`), an AI tool or a name cannot take them (`bodies.named` finds one only to edit the Combine that used it up: its own tools; the AI's ids refuse it, saying which step used it up) (`bodies.unlisted`, `present_bodies`, `solid_bodies`, `keep_hidden`; 2026-12-17, known issue "Combine leaves the bodies it used up in the browser, hidden"). They stay in the file, hidden, because the Combine links them: they come back (listed and shown) when it is deleted, suppressed, undone, rolled back (timeline marker), when a step before it is edited (the marker rolls back to it), or edited to Keep Tools. Designs saved before open the same way: their used-up bodies are left out too. Their sketches stay under Sketches (**(assumed)**: Fusion's sketches belong to the component). A used-up body is never left as the active body (new sketches and extrudes would go into a body nobody sees): the Combine's body becomes the active one, also in a design opened again |
| editing a Combine (timeline double-click) shows its tools | same: the used-up tools show, see-through, as soon as the dialog opens, and are listed in the browser while it is open (Fusion rolls back to before the Combine, where they exist); the bodies other steps used up stay out. A new Combine's tools are listed while its dialog is open |
| problems shown in the dialog (Intersect of bodies that do not overlap...) | same; OK keeps the dialog open |
| OK / Enter, Cancel / Esc, one undo step, Ctrl+Z in the dialog cancels it, double-click in the timeline edits | same |

### Split Body (MODIFY > Split Body)

| Fusion | Fission 180 |
|---|---|
| Body to Split, Splitting Tool(s), Extend Splitting Tool | same; the Splitting Tool(s) box takes several tools (components-2): every click adds one, a click on a picked tool drops it, the box reads "2 tools"; all of them split the body in one step (**Guess**: the dialog's "(s)"; older Autodesk forum posts ask for it, *Split body with multiple splitting tools*); click the box to show the origin squares again for a second plane |
| tools: planes, faces, bodies, sketch curves | origin planes (the big squares of Create Sketch are drawn while the box waits for a tool), construction planes, faces of any body (flat or round), bodies (click them in the browser), sketch lines and arcs (cut straight through along the sketch's normal) |
| Extend Splitting Tool | on: a flat face is taken as its whole plane, a round face as its whole cylinder; off: only where the face is (the reason is shown when it then does not cut) |
| result: bodies in the browser and the timeline | same; deleting the Split Body step deletes the bodies it made |
| Extend Splitting Tool(s) "extends the selected splitting tool(s) to ensure intersection with the body to split"; it can be unchecked when the tools already cross the body (**Autodesk**, *Split Body reference* SLD-REF-SPLIT-BODY.htm and *Split a solid body* SLD-SPLIT-BODY-SOLID.htm, read through search-result excerpts: the help site is blocked from the sandbox) | same (above) |
| the picked splitting tool is shown in red, see-through, over the part, extended across the body while Extend is on (**Guess**: Luca's description, "an extension of the face it is using to split the body. in red. like fusion"; no help page says it in words) | same (split-preview): with Extend on, a flat face, origin / construction plane or sketch line is drawn as its whole plane, a round face or sketch arc as its whole cylinder, cut down to the body to split and the picked face together plus a rim of 10 % of their size (at least 1 mm) on every side (**Guess**: how far Fusion's sheet reaches); Extend off: only the face itself (a sketch curve: swept just through the body); a body as the tool: the body itself in red. The same plane or cylinder the split cuts with (`split.tool_shape(..., fit=True)`, sizes in `split_core.py`), with a red outline, clicks go through it; it follows every pick and the Extend box, shows at once when a Split Body is edited from the timeline, and goes on OK, Cancel, Esc |
| A step that lost what it refers to keeps its last result and says so (**Guess** for Split Body: the general rule of Fusion's *reference was lost* warning) | what it was split with is deleted (a body, a face's step, a plane, a sketch), or one of several tools: every piece stays as it was, wherever its component is moved, with the steps made on it. **Difference:** the step is red, not yellow, for it does not follow changes before it any more; its words say to pick a tool again. Its dialog opens with the tools that are left, and OK splits with those. The same when the tool no longer crosses the body, and for Silhouette Split. A design saved before 2026-12-30 with such a red step keeps the shapes it was saved with (its first piece the whole body) until a tool is picked |

### Move/Copy (M, MODIFY > Move/Copy)

| Fusion | Fission 180 |
|---|---|
| Move Object Bodies / Components / Faces / Sketch Objects | Bodies, Components and Faces. Components (components-2) switches to the components dialog (`parity/components.md`; a component selected first opens it directly); Faces (modify-2, F1-F5 above) moves picked faces of one body as a Move Face step. M in an open sketch moves sketch curves (the sketch's own Move/Copy) |
| Move Type Free Move: manipulator with arrows and rotation handles; X/Y/Z Distance, X/Y/Z Angle | same: three arrows (X red, Y green, Z blue) and three curved turn handles at the middle of the bodies, drawn on top of the part; turns are about X, then Y, then Z through that middle **(assumed order)** |
| Translate: X/Y/Z Distance, arrows | same: positive values and the arrows go along +X / +Y / +Z (red, green, blue), a negative value the other way; a turn handle and a typed angle turn right-handed about their axis (X Angle 90: Y to Z) (`move_direction_check`, `bodies_move`) |
| Translate > Direction: Component XYZ, Design XYZ, **Pick Direction** ("select an edge or axis to move along, then specify Distance") (**Autodesk** help *Move/Copy reference*, read through search excerpts: help.autodesk.com is not reachable from the sandbox) | Design XYZ (the X / Y / Z Distances above) and Pick Direction (insert / export hunt, 2026-12-18): an Edge / Axis box takes a straight edge (of a body or a sketch), an origin or construction axis (drawn while the box waits) or a round edge or face (its axis); one Distance along it, with an arrow at the middle of the objects that drags it and a value box; a parameter or formula in Distance follows it. Which way positive goes: an axis its own way; an edge the way it rises along the design axis it runs most along (an upright edge: up), whichever end it starts at (**Guess**: Fusion's rule for an edge is not documented; its arrow shows the way, and so does Fission 180's). Component XYZ is not built (bodies in a turned component move along the design's axes) |
| Set Pivot (Free Move): press it, click geometry to snap the manipulator to it or type where it goes, the check (Done) to finish; turns are about the pivot from then on (**Autodesk**, *Move or copy geometry*: "Click Set Pivot to adjust the pivot point of the manipulator. In the canvas, hover over the geometry you want to snap to, then click to place the pivot point, or enter exact values in the dialog"; **Forum**, *Rotating Assemblies?*: "it is a toggle", click the green check when done) | same (components-2): Set Pivot and ✓ Done buttons; while it is on the arrows move only the manipulator (no turn handles), a click takes the corner / edge middle / circle centre / face centre under the pointer, Pivot X / Y / Z show and take its place; nothing that was moved moves (the distances are adjusted, `components_core.pivot_shift`); Done goes back to moving |
| Rotate: Axis, Angle | same; the axis: an origin axis (drawn as long lines while the box waits), a straight edge, a round edge or face (its axis); a blue handle turns round it |
| Turn handles (Free Move) and the Rotate handle: Fusion's angle steps depend on the zoom (Forum, *Smallest rotation unit too large*) | beyond Fusion (view-3, Luca's choice): snap to 0 / 45 / 90 ... while dragged, Ctrl held = free, Incremental Move keeps its steps; a protractor wheel shows the snap and the angle (`parity/ui-shell.md`). `view_angle_snap` F |
| Point to Point | same; a click near a corner takes the corner (Fusion lights it up), a round edge its centre (also right next to the point where OpenCASCADE starts the circle, which is no corner), a straight edge its middle |
| Move Type chosen before the bodies | the Objects box keeps the first click (the body), then the dialog moves on to the axis or the point |
| Point to Position | same: pick the point, X / Y / Z start at where it is; type where it goes |
| Create Copy | same: new bodies; the originals stay |
| recorded in the timeline, editable, undo | same (one Move step per body, edited together) |

### Delete (Del, MODIFY > Delete, marking menu)

| Fusion | Fission 180 |
|---|---|
| a body | deleted with everything in it; bodies copied or split from it keep their shape; a Combine that used it as a tool (or, with New Body, as its target) keeps it as it was (same result). This also holds for the browser's and the timeline's own Delete (bodies_gui.Watch keeps it, in the same undo step); editing such a Combine lists "N deleted bodies" in Tool Bodies, the X of the box drops them |
| a feature / sketch / plane | deleted; steps after it keep working where they can: fillets, sketches and other steps that used its edges or faces move onto the same edges/faces of the step before it, a Combine or a copy that used it uses the step before it, the body's history is re-linked, the Tip moves back; what cannot (an extrude whose sketch is gone; a fillet whose edge FreeCAD's naming loses because everything moved) is shown red in the timeline with the reason, never as errors in the Report view |
| faces | a Delete Face step closing the gap; refused with the reason next to the pointer when the faces around cannot close it (the box's top face) |
| sketch curves | deleted from the sketch |
| nothing selected | a note next to the pointer, nothing else |
| the browser and the timeline's own Delete | they keep doing theirs; deleting a Split Body or a copy there also deletes the bodies it made (a moment later, as their own undo step) |

### Appearance and Physical Material (MODIFY menu)

**Wave 7 (2026-11-11): the newer and fuller spec is `parity/appearance.md`** (200 looks in
categories with a search box, textured looks, the look editor, face looks under a body look,
Texture Map Controls, more physical materials, Properties, the selection read-out). Where
the rows below differ from it, that page holds.

| Fusion | Fission 180 |
|---|---|
| Appearance: Apply To Bodies/Components / Faces, In This Design, Library, drag a look onto a body or face | Apply To Bodies / Faces, In This Design, a library (steel, stainless, aluminium incl. anodized, titanium, iron, brass, copper, chrome, glossy plastics in 9 colours, matte plastics, clear plastic, rubber black/grey, glass, wood), a custom colour (#RRGGBB or R/G/B sliders). Pick a swatch and click bodies/faces, or drag the swatch onto them. A face keeps its look through later steps while it survives, also when the body is moved (Move/Copy); the faces without a look of their own keep the grey every part has |
| Physical Material: library, In This Design, assign to bodies | same; 19 materials from FreeCAD's library with their density (steel, stainless steel, iron, aluminium, aluminium 6061, copper, titanium, ABS, PLA, PET/PETG, nylon 6, polycarbonate, acetal, acrylic, polypropylene, PTFE, PEEK, wood, glass); the mass of each body is shown. A material gives the body its look unless the body has an Appearance of its own (as in Fusion). Drag a material from the library onto a body (Fusion's way), or pick it and click bodies |
| a design starts in Steel | FreeCAD starts with a weightless "Default"; such a body counts as Steel for its mass (`material.effective`) |
| OK / Cancel, undo | same (one undo step for everything done in the dialog) |

### Opacity Control (browser right-click, Luca's request 2026-10-23)

Sources: **Autodesk** support "How to adjust the opacity of a body in Fusion" (right-click
the body in the browser > Opacity Control > a percentage from the list, or Custom Opacity to
enter one); **Autodesk** support "Changing the opacity of a body does not work in Fusion" (a
component's opacity rules over its bodies' with Active Component Visibility on; glass-like
appearances look see-through anyway); **Autodesk** API `BRepBody.opacity` (1.0 completely
opaque, 0.0 completely transparent); **Forum** "Opacity control not like in video" (the old
slider is under Custom Opacity). Search summaries only (autodesk.com is blocked here).

| Fusion | Fission 180 |
|---|---|
| Right-click a body or a component > Opacity Control > a list of percentages, Custom Opacity | Bodies, mesh bodies and components: **Opacity Control** right after Show/Hide, a submenu **100% 80% 60% 40% 20%** (the current value ticked; a custom value shows ticked in its place) and **Custom Opacity...** (a slider and a value box, 0 to 100 %; the part shows each value while the slider moves; OK keeps it, Cancel puts the old look back). Several selected rows change together. |
| A component's opacity | rules its bodies: a body shows its own opacity times its components' (a component at 40 %: its bodies 40 %; a 50 % body in it: 20 %), new bodies and new steps included. |
| Saved with the design; undo | stored in the design (`Fission180Opacity` on the body / component), so it is saved and reopened; each change is one undo step ("Opacity 40%"). |
| See-through appearances | a glass look stays see-through on top of the opacity (60 % see-through glass at 50 % opacity: 80 % see-through). |

How it shows: FreeCAD's Transparency on the body's view and on each step's view (FreeCAD
shows a body through its steps), put there by `opacity.apply` after every recompute, undo and
redo (`bodies_gui.sync`, after the appearances). Code: `opacity_core.py` (numbers, unit
tested), `opacity.py`, `opacity_ui.py`. Scenario `browser_opacity_hover` P1-P3, P5.

Guesses: the preset list (Fusion's steps were not readable in the sources; 100/80/60/40/20
assumed); the multiplication of body and component values (Fusion is said to let the
component win; for a body at 100 % that is the same). Not built: Fusion's Active Component
Visibility preference (inactive components shown see-through automatically).

### Display Detail Control (browser right-click, 2026-12-22)

Source: search excerpts only (autodesk.com cannot be read here): Fusion offers Adaptive and three
fixed levels, low, medium and high, for a body. How it treats a component is not confirmed.

| Fusion | Fission 180 |
|---|---|
| Right-click a body > Display Detail Control > Adaptive, or a fixed level | Bodies and components: **Adaptive**, **Fixed: Low**, **Fixed: Medium**, **Fixed: High**, the current one ticked; one undo step; saved with the design. Greyed, with the reason, where there is no body to draw |
| A component's detail (not confirmed) | goes to the bodies in it; a body given its own afterwards keeps it |

It changes only how finely the 3D view draws a body, never its shape, its mass or an export. A decal
is drawn as finely as the body it lies on. The three levels are Fission 180's own numbers
(`display_detail.FIXED`). Scenario `menus_by_clicks` D1-D4.

## Known gaps (never faked: listed here)

| Fusion behaviour | Why not (yet) |
|---|---|
| Set Pivot turning the manipulator | Set Pivot only re-places the pivot; Fusion's manipulator can also be turned while setting it (its axes then follow): Fission 180's axes stay the design's X / Y / Z |
| Move Object Faces of several bodies at once | Built (G-48, 2026-12-22): faces of any number of bodies in one Move; each body gets a Move Face step, kept together (either opens the dialog with all the faces, a value set on one is set on all), as a Move of several bodies. Fusion's one timeline entry for them is two here |
| The timeline's and the browser's own Delete re-route dependants like Fission 180's Delete | they belong to the timeline/browser module; they delete the bodies a Split Body or a copy made (bodies_gui.Watch), and flag what breaks |
| Rolling the timeline marker back before a Create Copy hides the copy | the copy's step sits outside the bodies, so the marker does not hide it (a body copy inside a component sits in that component since components-2, so it is placed right in a moved component) |
| Physical material shown in the browser | the browser module shows no material; the Physical Material dialog lists them ("In This Design") with each body's mass |
| Inspect > mass properties | `bodies.mass(body)` gives the mass from the material; the Inspect module (separate work) is to use it |
| Fusion's photo-real appearances (textures, reflections) | FreeCAD's material colours (diffuse, specular, shininess, transparency) |
| A step on a Combine's face survives changing the Combine's operation | FreeCAD's naming (toponaming) keeps a face through dimension changes, but a face a Join merged from two faces is made another way by Cut: a Press Pull or sketch on it then says in the timeline that its face must be picked again (the same happens with FreeCAD's own Boolean) |
