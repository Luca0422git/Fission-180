# Fission 180 changelog

What changed in each release, newest first, in plain words. Each release's page on GitHub shows
its own section of this file (the release notes are made from it), so every release gets a
section here whose heading is exactly its version number, like `## 0.1.0-beta` below. Known
problems are in [docs/fission180/known-issues.md](docs/fission180/known-issues.md).

Fission 180 was called **SciForge** until 0.1.0-beta.3.2.1; the sections below that one describe
releases published under the old name (their tags are `sciforge-v...`).

## 0.1.0-beta.9

**Fission 180 speaks 12 more languages:** Español, Português (Brasil), Français, Deutsch, Italiano, 简体中文, 日本語, 한국어, Русский, हिन्दी,
Bahasa Indonesia and العربية, beside English. The toolbar, the dialogs, the messages, the help on hover, Home and the Windows installer.

### New: your language

- **It starts in your computer's language** when that is one of the 13. Another one: **Preferences > General > User Language**, from the next start on.
- **The translations are made by AI** and say so in the list: "translated by AI, not yet checked by a native speaker". Some sentences will be stiff and a few
  wrong. Anyone can correct them, without knowing how to code:
  [how to correct a translation](https://github.com/Luca0422git/Fission-180/blob/Release/docs/fission180/languages.md). What has no translation is shown in English.
- **Your designs do not depend on it.** A design made in German opens and rebuilds the same in Japanese. The names in it (Body1, Sketch1, your own), parameters,
  scripts and the tools of AI apps are the same in every language.
- **The command search finds a command by both names,** the translated one and the English one, so a tutorial in English still helps. The English name stands beside it.
- **Arabic goes from right to left,** with the window mirrored.
- **Drawings take every script,** Chinese, Japanese, Korean, Hindi and Arabic too, and the PDF keeps the words as text that can be searched.
- Some of FreeCAD's own commands stay English in Hindi and Arabic, and a few long labels are cut off; nearly all of those show the whole text when the mouse is on them.

### Improved

- **Numbers with a comma or a point, in every box.** 12,5 and 12.5 are the same size everywhere, whatever the language. Fission shows a point, and writes big
  counts with a space (1 377), as a comma there could be read either way.

### Fixed

- **Enter held down in the command search** could press OK in the dialog it had just opened.
- **A dialog that FreeCAD or a script takes away** ends as with Cancel. The next clicks could report "already deleted", and a step of Undo stayed open.
- **A body taken from another design** (Insert Derive, a linked component): in about one design in a hundred, a step on a face that is gone after
  the other design changed could go on to the face beside it without a word. It says now that its face is gone, as in all other designs.
- **A name in the browser that is cut off** shows all of it when the mouse is on it.
- About 80 sentences in English that were unclear or wrong.

## 0.1.0-beta.8

**The headset gets the rest of the program, and Fission 180 a new face.** A Home page, drawings, electronics, animation and Manufacture work on the
Quest now, on screens you can pull as large as you like. The logo and the project's page are new. And a new test that makes parts up at random found
shapes that came out wrong, which are right now.

### New: the logo

- **Fission 180 has a new logo:** half of it a sketch with the neutrons of the nucleus, the other half the part made from it, partly a gear, and the
  spark of the split between them. It is on the program, the installer, the Quest app and the button of the controller in VR. Small icons, in the
  taskbar for instance, have a simpler drawing that stays clear.

### New on the Quest: a Home page, drawings, electronics and Manufacture

- **The Home page.** Start Fission 180 on the headset and Home is there, as a big screen in front of you: your recent designs, New design,
  Open, the search. Two quick trigger pulls on a design open it; **≡ > Home** brings the page back at any time, and it comes by itself when you close your
  last design. Every design shows its picture, also one you saved on the headset (until now such a design got none, and one from the PC lost
  its own when you saved it there). A design last saved on the headset with an older version shows a plain cube until its next save.
- **Drawings.** ≡ > File > New Drawing (or Create Drawing on a component in the browser): the sheet is a big screen in the room. Place views and
  dimensions with the laser; every drawing tool is on the **Y** palette, and Export PDF and Export DXF save the sheet as a file.
- **Electronics.** New Electronics Design, schematics, boards and the library editor work the same way, with their tools on the **Y** palette. A
  board's 3D view is a design like any other.
- **On these screens** the trigger is the mouse's left button and A its right one, the left trigger held is Shift, a tap on B is Esc, the right thumbstick zooms where the
  laser points and the left one moves the page. Pins, traces and edges are caught from a little further away than with a mouse, as a hand is less
  steady.
- **Manufacture.** ≡ > Manufacture, then the milling tools on the **Y** palette: New Setup, every 2D, 3D and drilling toolpath the PC has, the Tool
  Library, Simulate with the stock being cut in front of you, and Post Process, which writes the program for your machine. A toolpath is made beside
  the picture, so your head's movement stays smooth meanwhile. The program is saved with your designs, in Documents. The app on phones and tablets has
  it too.
- Not on the headset: printing a drawing, DWG files, Simulation, Generative Design and Render.

### New in VR, on the Quest and on the PC: screens you move and resize

- **The grips move and resize a flat screen** (Home, a drawing, a schematic, a board) as they do the workspace: one grip carries and turns it, both make
  it larger or smaller, from about 20 cm to 8 m wide. Buttons too small? Pull the screen larger. The text stays sharp.
- Fission 180 remembers the size. **≡ > Reset to true size** brings the screen back in front of you at its normal size. Your design stays where it was
  meanwhile.
- On the PC drawings, schematics and boards now show in VR too (only Home did).

### Improved: VR on the Quest and on the PC

- **The ≡ menu is short and wide.** It was one narrow column 59 cm tall; now it is 42 cm wide and 25 cm tall, with a row for each kind of thing: the open
  designs side by side, Home, File, New, Open, Save, Undo and Redo, the workspaces, the toolbar tabs, then the switches and the pages behind it. All is still there:
  the draw styles (As is, Shaded, Wireframe ...) are under **Display & grid**, with the navigation bar's entries; the green screen, the skybox, smoothing and the
  controllers under **VR settings**.
- **The pages behind it are shorter too:** File, Display & grid and VR settings show their lists side by side.
- **Render is no longer on the Quest and the phone.** There is no renderer for them, so all its tools were grey. The ≡ menu says that it is on the PC; a design with
  scene settings and lamps still opens there and keeps them. On the PC, Render stays, in VR too.

### Fixed

- **Animation in the headset.** The ANIMATION workspace had no timeline there, so no Play and no way to move through the animation. Now X shows the **ANIMATION
  TIMELINE** in the design timeline's place: Play and Pause, the playhead and the bars to drag with the laser, the storyboards as tabs, a bar's times typed on the
  number pad. While it plays, the parts move with every picture of the headset, not 30 times a second.
- **Playing an animation of many parts** takes less than half the work for each picture, on the PC too.
- **Animation in VR no longer records the view:** it said "View: recording" while nobody saw the view it recorded. Your head is the view there.
- **Any tool you start ends the one that is running.** In a sketch, Measure, Change Parameters, Window Selection and a dozen more left the running tool on, and
  both took your clicks; and no sketch tool closed Measure. In Electronics, Delete, Align, Copper Pour and about 40 others left the tool in your hand, Ripup for
  instance. Checked with every tool of Sketch, Form, the Design tabs, Drawing, Simulation, Manufacture, Animation, Render, Generative
  Design and Electronics.
- **Measure has its own pointer:** the arrow with a ruler beside it, in the design and in a sketch. On a circuit board Measure, Dimension and Slice show
  their picture beside the crosshair.
- **Offset in a sketch goes both ways.** Type less than 0 for the other side, inside a closed shape for instance, or drag the arrow through zero: the
  number goes on into the negative and no longer counts up again. The number always says which side it is, Flip changes its sign, and at 0 there is
  no offset: OK is grey, and the dialog says why. A finished offset's dimension takes less than 0 too, and the offset moves to the other side. An offset
  that only just fits is no longer held a hundredth smaller.
- **An Extrude keeps its whole profile when sizes change.** A rectangle drawn over the edge of a pocket is three areas to click. Make the pocket wider and one
  of them is gone; make it narrower again and that strip used to stay out of the solid, without a word. A shape that grew across an edge of the part could
  lose most of itself the same way. Now the step stays on the outline you picked, whatever runs through it, and areas that
  were gone come back. The same holds for Revolve, Sweep and Loft, and for designs saved by older versions.
- **Configurations:** a Shell, Fillet or Chamfer that the sizes of one configuration broke, and that Fission then builds its own way, is still switched on and
  off by the table. Its column named the step that was gone.
- **A Shell whose open face was cut in two and is whole again** (the part made higher than a hole that had broken out of its top) no longer fails with "The
  face no longer exists".
- **The arrows of sizes stop at their smallest value** when you drag them past zero, and no longer grow again on the far side: the diameters of Cylinder, Sphere,
  Torus, Coil and Pipe, Rib, Web, Lip, Rest, Snap Fit, Flange and Bend. The arrows of Extrude, Revolve, Gear and the surface tools do so when
  they work on both sides (Symmetric), and Surface Extend's no longer runs into an error.
- **Rotate in a schematic** did nothing while Junction or No Connect was the tool in hand.
- **The Quest's right-click menu** (A) in ANIMATION no longer offers Publish Video, and the command search there no longer finds what is on the PC.
- **Ctrl+[ and Ctrl+]** on a keyboard at the Quest or the phone pass by the workspaces that are on the PC.
- **The right stick in VR scrolls wherever the laser is on a list or a long dialog.** It did nothing while the laser was on something inside it, a field for instance.
- **The ANIMATION TIMELINE's buttons** in the window: the one under the mouse no longer turns white on white, and they follow a change of the look (Dark, Light,
  Neon Lights) at once.
- **The timeline in VR** (X) is as tall as its row of steps. On the Quest it came with a large empty block above and below.
- **The grey line on the Quest's ≡ menu** that says what is on the PC is no longer cut off.
- **A sketch size typed in VR** no longer moves the shape. When the view behind VR was zoomed out, a rectangle or circle typed with the number pad could stick
  to a line or circle up to a centimetre away, and moved to touch it.
- **Next on the number pad in VR** no longer makes Fission lose track of its own window once the dialog is closed: the navigation bar stayed where it was
  when the window changed, and "already deleted" stood in the report.
- **Home** no longer opens a second time beside itself, with an empty page staying when the last design was closed.
- **An exploded view in ANIMATION** no longer closes by itself, with the playhead still at its end: right after a design was opened, for instance, when its joints
  put the parts in place once more.
- **2D Adaptive made by an AI app** no longer fails while no 3D view is in front, for instance on Home.

### Fixed: wrong shapes, found by random parts

A new test makes parts up at random, has them made in Fission 180, calculates the same part with plain maths, and compares the two after every step,
size change and Undo. It found these:

- **Shell** builds many parts it refused before (inside corners, open rims, walls that run into each other), and no longer leaves a piece of the hollow
  filled, a needle through the floor, or nothing but a sliver. A hollow that stopped half way, at the foot of a post, is noticed; a rounded rim can stay. A part made lower until a tunnel cuts its top in two is opened all over, not on one half.
- **Shell** also works beside counterbored holes and slots that the part's side cuts off, in a grid of holes that run into each other, under bosses that
  stand out over a bevel, on feet that stand out at a side, and through an opening with rounded edges, also beside a notch or a hole. It says so when a wall would hang on nothing, or would close the opening you
  picked.
- **Shell with Tangent Chain on a box with rounded top edges** takes the top, the rounds and the sides away, and leaves the floor as thick as asked. It was
  refused before. The dialog says why so little is left, and how to take only the face you clicked.
- **Shell beside many holes** is made hole by hole where OpenCASCADE gives up. That makes parts it refused, in seconds where it took a minute and a half. A wall
  behind a drilled hole's tip is no longer up to 0.4 mm too thick, and a wall that is too thick for the part is refused at once.
  The inside of a round part with a bite out of it is a true round now; it was up to 0.015 mm off.
- **A hole beside a cone** (a countersink, a drill's tip) could be cut wrong, or not at all. It is looked at now, and made another way.
- **A round or bevel that an earlier step's change breaks** is made again by itself where there is a way to make it. It stood in error until now.
- **A hole or pocket that left material in place:** a long hole across other holes could stay partly or wholly filled, and a joined piece could be left
  out, without a word. A window through a hollow part could also take more than its own shape. After every cut and join Fission looks at the
  result now, and makes it another way when something is wrong. That gives the same part on a slow computer as on a quick one.
- **Patterns whose copies lie over each other:** at times a copy was left out, or only half cut, without a word, or the whole part was lost. One left
  a piece of a drill's tip hanging in a tunnel. That is looked at now, and put right.
- **A round could spoil the Shell before it:** merging faces moved curves that the earlier step still used, so that step was wrong when it was needed again.
- **Modeled threads:** the second thread of the same size in a row was cut with a cutter that the first one had bent a little.
- **Holes and pockets on the back of a part drawn on the Front plane** go into the material, and stay on their side when an earlier step changes.
- **Holes no longer jump to the mirrored side** of the part when the Shell before them is deleted or switched off.
- **Holes and pockets no longer go to the other side of the part** when a Fillet before them is made larger than FreeCAD's own step can make it.
- **A boss on top of a pattern's copies stays** when the pattern before it is switched off; it was lost when its copies lay over each other.
- **A sketch on a face stays where it is** when an earlier step only turns the face's own axes (a Shell switched off under it moved it sideways).
- **Hole dialog:** a size typed while the preview was still being made was put back to the old one.
- **Hole > From Sketch takes a sketch point that lies on the part's corner.** A click there did nothing.
- **Hole takes the face when your click lands on its edge.** On a small pin nearly every click did, and the dialog only asked for a face.
- **Steps made by an AI app:** a Fillet or Chamfer can be changed to every size the dialogs make; it said "too big" at some of them. Two bevels of which one adds what the other takes off are no longer refused as "nothing changed", and turning a hole round
  means the same on every plane: the way an extrude of the sketch goes.
- **Edges in an inside corner:** Measure shows their snap points, and a click on one adds a point to a Variable fillet. Both took the face beside it.

## 0.1.0-beta.7.2

**Everything at once.** The fixes and the speed that were meant for several small updates, in one full version. Big designs stay usable while they are
worked on: most long jobs go on in pieces, with a Stop, and FreeCAD's own compiled part is quicker once more.

### Fixed: slow in a big design

- **Finish Sketch** no longer freezes the window until every later step is built: a small window says how far it is, with a Stop.
- **Compute All and Change Parameters** no longer freeze the window in a big design: they show how far they are, and Stop keeps your change and leaves
  the rest for later.
- **Moving, deleting, suppressing or unsuppressing a step** that many others stand on no longer freezes the window: a small window shows how far it
  is, and Cancel puts the design back as it was.
- **Keys you press while a progress window is up** are no longer lost: they work when the work is done.
- **After you stop a long computation,** the steps that were not built wait for your next change, and keep to their own edges and faces when they are built.
- **Opening a big design** is about a second quicker, and several processor cores read its shapes, so the window has less to do meanwhile. A design saved
  by an older version gets the second part once it was saved with a new one.
- **Designs with drawings** are quicker to open, edit and save: a drawing you do not see is redrawn when you look at it, print it or export it, not at
  every change. Save does not wait for it either; until it is brought up to date, other programs show a note on it that it is not. Going to the tab of
  a drawing that is already open is immediate.
- **Closing a design** no longer waits for drawing views that are still being worked out, and gives its memory back: opening and closing big designs one
  after the other no longer makes the program grow.
- **The first loose line or point in a sketch** no longer makes the steps built on it lose their edges: Finish Sketch was several times slower that once.
- **Copying a large component** (Paste New, Duplicate) takes less than half the time.
- **Paste New** no longer computes all copies again in some designs made with an older version.
- **Refining a detailed body** takes about half the time, less still for one that was moved.
- **Small cuts and holes in a big body** can be computed a little quicker.
- **After a big design is opened**, the window no longer stops for up to a second while the timeline, the seam lines and your own materials are made ready.
- **Combine and other dialogs** are quicker the second time in a design with many joints: Cancel now gives the joints back exactly as they were. Dialogs
  that change a jointed body also compute its joints fewer times.
- **A design with a step in error** opens faster after an update, also when it is not saved.
- **OK in Change Parameters after a value was refused** no longer makes your next change compute the design again.
- **Mirror in a big sketch** finishes sooner.
- **Automatic Views and every drawing view** of a design with springs, hoses or bent rods are drawn several times quicker.
- **In VR, the first sketch** opens a little faster.
- **Combine:** you can go on using the window while the preview is worked out, and an OK that takes long shows how far it is, with a Stop.
- **Typing a number in Hole, Extrude, Revolve, Sweep or Loft** no longer makes the window stand still while everything built on it is computed: you can
  turn the view and go on typing. OK no longer cuts a body a second time, and pressed right after a number in a big design it shows how far it is, with
  a Stop.
- **The AI's first change** in a big design comes sooner: about one second of work instead of more than four.
- **Changing a value of a Code part through the AI** takes half as long.
- **When an AI app looks at a big design for the first time**, or changes an early step of it, the window keeps responding and Stop works at once.
- **Draft:** the window no longer freezes while a steep draft of a round or flat wall is worked out, and Cancel stops it.

### Fixed

- **A Fillet or Chamfer size that FreeCAD's geometry kernel never finishes** no longer freezes Fission, such as a hair more than the radius of the
  round beside it. It is tried on the side first while you go on, Cancel works at once, and you are told if it does not work.
- **Fillet and Chamfer on a part with a modeled thread:** picking edges in the dialog is quicker.
- **Thicken and Offset of several faces at once** no longer freeze Fission. Three sides of a plain box could be enough. Corners that are not square come
  out exact.
- **Thicken and Offset** no longer give a body with missing walls, or with walls that run through each other, without a word: they put it right or say
  why it cannot be. A step in a saved design that is wrong this way stays as it is and gets a yellow note; Edit and OK make it anew where that works.
- **A slow Thicken with rounded corners** no longer freezes the window: the dialog says that it is working, Cancel ends it at once, and after OK the
  dialog closes when it is done.
- **Merge on the SURFACE tab** no longer freezes Fission for good on some faces of a cone.
- **The fillet of a rib or web, the root radius of a lip, and the AI's hint for the largest fillet or chamfer that fits** no longer freeze Fission for good
  at some sizes just above the radius of a round edge.
- **Rip, Scale, Lip, Unfold and a Shell or Draft over two bodies** no longer go on with another face, edge or corner when a sketch was drawn anew: they find
  their own again, or say that it is gone and turn red. A step in a saved design that already sits on the wrong one mostly turns red the next time it is
  computed: pick again.
- **Convert to Sheet Metal** no longer turns red, on a part that is still sheet metal, when the sketch the part is made from was drawn anew.
- **A Shell or Draft made by Fission 180** takes all the pieces of a face that was cut in two, finds its face again when the sketch was drawn anew, and
  says so when the face is gone. It could work on another face without a word. A draft in a saved design that already sits on the wrong face mostly turns
  red the next time it is computed: pick its face again.
- **A suppressed fillet, chamfer or sketch** keeps its edge or face when the design changes several times before it is switched on again.
- **After Stop,** a refused or cancelled timeline action, Ctrl+Z and Ctrl+Y leave every later step on its own edge, also a step in error and one that
  stands behind a step in error. The same goes for a long computation that you end with Esc: a fillet could be on another edge afterwards.
- **A fillet or chamfer that is switched on again** is on every piece of an edge that was cut meanwhile. It was on one piece only, without a word: a
  third of a hole's rim, when a slot had been drawn across the hole.
- **Looking at a step and pressing Cancel** no longer makes a saved design ask to be saved. Whenever something really changed, it still asks.
- **Redo:** closing a dialog with Cancel, giving up a half-drawn spline with Esc, or a step that was cancelled no longer empties the Redo list.
- **After Cancel, a joint again finds its face or corner** when the part changes later.
- **Looking at a sketch and finishing it without a change** no longer empties the Redo list.
- **When a shape is not drawn because it is already there,** the message that says so no longer disappears at once.
- **Saving a safety copy of a design, or exporting it,** no longer marks the open designs it is inserted in as changed.
- **A design saved, or recovered after a crash, while a design inserted in it was open with unsaved changes** shows that part as it was last saved in
  its own file when it is opened again. It did so before too, but now it tells you.
- **A spring made of one long tube** no longer shows its turns through one another in a drawing.
- **Patch** goes through inner curves that start in a corner of the boundary or run close to an edge. It could pass up to 0.4 mm beside them without a
  word. Where no smooth surface can follow a curve, the dialog and the timeline now say how far beside it passes. A patch in a design you saved before keeps
  the surface it has until you edit it and press OK.
- **Shell:** when a change before it breaks its walls, the step is red in the timeline and says what to do. It could stay broken without a word.
- **Draft:** some drafts gave a slightly or badly wrong part without a word; these are now right or refused. Drafts where neighbouring faces need new
  edges, such as two bores that touch, now work. A step in a saved design that was wrong this way becomes right, or shows its error, the next time it is computed.
- **Draft:** a wall that goes on round a corner and is parted by a hole is now tilted on both sides of the hole.
- **Draft:** walls tilted so far that they meet each other or another face are joined. They ran through each other, and the part counted as done with a
  wrong volume. The outer walls of a part can now also be tilted past the chamfered rim of a hole and on into the hole; they stopped at the rim.
- **Draft:** a free-form wall with holes, pockets, notches or a slanting top takes a second or two and is right round each hole. It took up to a minute,
  left a thin collar round a hole, or was refused. A draft where a boss runs into a free-form wall could hang Fission 180 for good.
- **Draft:** a wall that cannot be tilted because it goes on into a face that is not picked is no longer shown as done, or refused only after a long wait:
  the message comes at once and names the face to pick as well.
- **Coil:** a round wire that just touches a rod, a bore or a flat face is joined and cut correctly, or the step says that it cannot be. One wound
  down a rod from its top face is joined to it in one piece; OK refused it before.
- **A sweep that cannot be joined to the body**, or cut out of it, now says so, and what may help.
- **Extrude To Object on a corner** ends level with that corner also in a part that was moved. It ended too far or too short by as much as the part
  had moved along the extrude; a saved design gets the right length the next time that step is computed.
- **Spun Profile** in a part that was moved is drawn on the part's axis; it lay beside the part. An outline made before stays where it is, for what was built
  on it, and the timeline says so: make the profile again to have it on its axis. A sketch with a Spun Profile no longer stays yellow without a reason.
- **Moving a part** no longer changes the steps made before the move: a cut through two parts, a Hole, a Combine or a Loft to another part's sketch keeps
  its shape. The step's dialog says when a part was moved since, with the button **Use where it stands now**. Before, the hole could be gone, or somewhere
  else, at the next compute. Where a design you saved before had this already, Fission cannot know where the part stood.
- **A draft by a plane or face of another part** keeps its shape too when that part is moved later, and says so with the same button. By an origin plane
  of another part it no longer shows FreeCAD's message about links that go out of the allowed scope.
- **A body added to a cut, Hole, Scale, Mirror or Draft after a part was moved** is now worked on in the right place, repeated cuts through several
  components stay where they are when a part is moved, and a Box or a pattern keeps its place in the timeline when it is edited.
- **A step that comes out different from how it was saved,** though nothing it is made from has changed, is yellow and says why.
- **A component copied into another design** (Copy and Paste, Save Copy As) keeps the cuts, holes and Combines made with parts that stay behind.
- **The dialog of a Box, Cylinder, Coil or Gear** drawn on another part's face no longer moves it to that face again after the part was moved.
- **Intersect** no longer moves a part to its origin when the whole part, or the whole tool, is what is left. **Bend, Hem, Lofted Flange and the corners of a
  sheet** that starts with a Box away from the origin stay where they are too. A design saved with such a part stays as it was saved, and the timeline
  says how to put it right.
- **A crash is gone:** a design could be closed, or a view deleted, while an aligned section was being worked out.
- **Drawing views** no longer come out empty or with lines missing, when several are worked out at once or when the outline of one part is hard to find.
- **Drawings** no longer show a gentle bend as a circle, and a radius on a round edge that is stored as a spline is right.
- **The × of a design's tab** always closes the design. A click at the moment the tab's title changed, such as when the design was just saved, was lost.
- **Later steps stay on their edges and faces when you change an early one.** After OK in the dialog of an early step, a later chamfer, fillet, sketch or
  reference could move to another edge or face without a word. It could also happen after dragging the history marker back and forward, or behind a red step.
- **A chamfer, a fillet or a sketch on one copy of a pattern** stays on that copy when you change the pattern: after opening the design, after Undo or
  Cancel, and when you picked it again on another copy because the step was red. It could move to another copy without a word.
- **A hole that is moved over the side of its part and back again** keeps its fillet or chamfer. The step stayed red with a lost edge, although the edge
  was there again.
- **A closed hollow inside a part** is no longer filled when a step merges the faces of the hollow's own walls. The step ended with an error, or the part
  came out too heavy.
- **Split Body:** when what it was cut with is deleted or no longer reaches the body, all pieces stay as they were, and the step is red and says what to do.
  The first piece became the whole body again and lay over the others. A design saved in that state needs its tool picked once more.
- **The volume, mass and center of mass of a long bent hose, rod or spring** are right. They could be off by half or more, in Properties, the bill of
  materials, a simulation and what the AI is told.
- **The halves of a split body** no longer change places when their component is moved and the design is computed again.
- **Paste New** of a component that uses a face, a body or a cut of another component no longer gives a copy that is empty or lies in the wrong place. The
  copy now follows that other component as its original does. If a copy still differs from its original, Fission 180 says so.
- **Paste New** of a component that an extrude, a hole or a split of another component goes through: the copy keeps its hole or its half, also after it is
  moved.
- **Deleting a body** no longer breaks a component made with Paste New that stands on a copied or derived body of another component.
- **A pasted component that went wrong in one of these ways** in a saved design stays as it is: delete it and use Paste New again.
- **A safety copy written right after a change** has the jointed parts where they belong.
- **Refine** also merges the pieces of a loft whose outline has an open spline.
- **Configurations and Change Parameters** no longer take a surface for a solid that is empty.

## 0.1.0-beta.7.1

**A faster engine.** This time the compiled part underneath, FreeCAD itself, was made quicker as well: what could not be reached with the small updates.

### Fixed: slow in big designs

- **A pause of several seconds every 15 minutes** in a big design you had changed is gone. FreeCAD wrote a safety copy of its own each time, beside
  Fission 180's, and the window stood still for it.
- **Undo and Redo after you changed a sketch and closed it** build only what is made from areas that really changed. In a big design that can take about
  a second now, where each one took nine to eleven, but not every time yet.
- **Redo of a change in a sketch** no longer builds the whole design again when the areas the steps on it are made from are the same: under a second
  in a big design, where it could take more than nine.
- **Finishing a sketch you edited again** no longer builds every step made from it when their areas did not change. In a big design that can take about
  a second now, where it took eight, but not every time yet. Also after drawing from another part's edge, along an existing line, or in a sketch with a line through a circle.
- **Typing a number** in Extrude, Revolve, Sweep, Loft, Pipe, Box, Cylinder, Sphere, Torus, Coil and Gear no longer holds up the window while Fission looks at the
  bodies around the new shape.
- **Typing a number in Hole** no longer holds up the window while the other bodies the hole goes through are worked out. The hole itself changes first.
- **Deleting a component** with joints, and closing the dialog of a step, is quicker in a design with many bodies.
- **OK of a late step** is a little quicker in a big design.
- **Computing** a big design again takes a few seconds less: a shape is no longer kept and turned into triangles twice, and what is asked at every
  step is asked once.
- **Opening** a big design shows it a few seconds sooner: what still has to be computed, and the names of the sizes, come after the first picture. It also
  needs less memory: a body and its last step are one shape again, and hidden sketches are drawn when you show them.
- **Moving the mouse** over a very big design costs about half the work it did.
- **Turning a design with many hidden steps** costs less: what is hidden is no longer walked through for every picture.
- **Paste New** computes most steps of the copy no longer again: a small component takes about half the time, a very big one about a quarter less.
- **Sketches with hundreds of lines** are solved up to five times as fast.
- **Drawings:** a sheet with many edges is laid out and drawn sooner. Lines added by a command or a program are drawn alone, not the whole
  view again for each.
- **A large drawing sheet** follows the mouse and is painted more than twice as fast. Printing it or saving it as a PDF or SVG file no longer computes
  every view again: a PDF of four views with 1,300 holes took 13 seconds of work, now 2.
- **Copies of a part** are no longer turned into triangles once more after each change.
- **Generative Design and Shape Optimization** check a grown part about four times faster, with the same results, and the window no longer stands still
  for half a minute meanwhile. Making the editable form of an outcome no longer stops the window either.
- **While an AI app measures a big design** the window keeps answering and Stop works. Asking for the same section again is answered at once.
- Buttons and menus are no longer checked again and again while a design is being computed.
- **Draft:** while a long draft is being worked out, the view keeps turning, and you can type another angle, press OK or Cancel at any time.
- **OK of Fillet in a big sketch** solves the sketch once instead of five times.
- **The safety copy of a big design** is written when nobody minds: right after work you waited for, or while another program is in front. It used to
  come two and a half seconds after your last move, which is just when you go on.
- **Looking at a Rigid Group** no longer builds its hidden locks again.
- **Undo and Redo inside a big sketch** answer sooner: the curve goes first, what depends on it follows.
- **Offset in a big sketch** finishes sooner.
- **The first Create Sketch in a big design** no longer waits for the sizes of all bodies: they are read after opening, while nobody waits.
- **Change Parameters** opens about a third faster in a big design.
- **Combine with the bodies picked first:** the dialog opens at once, also in a big design; the preview follows a moment later.
- **In VR, closing the first sketch in a big design** no longer makes the picture jerk.

### Fixed: Fission 180 closed by itself, or stood still for good

- **On Linux and in the headset** some steps closed the whole program because the geometry engine crashed, such as a fillet exactly as big as the round
  end it lies on, and some drafts. Now the step fails, says so, and you can change it. (On Windows such a step already ended as an error.)
- **Draft** no longer freezes the program for good where round walls meet each other, such as on a rod with a second rod cut out of its side, where a
  round wall is cut off straight through its middle, or where an edge would shrink to nothing. It comes back with a result, or says that it cannot be
  built.
- **A slip in a script**, yours or an AI app's, no longer closes the whole program: `Part.Shape(None)` is an error message now.

### Fixed

- **Threads, coils and grooves round a rod**, and holes across one, no longer come out as a damaged part: a wrong volume, or a next step that fails, without
  a word about it. This was in every version since Beta 6. If you have such a design, run Compute All once: the part becomes right.
- **After a step on a loft or a sweep with a closed outline**, the next cut is no longer lost without a word.
- **Sheet metal corners cut at 45 degrees** no longer count as faulty when they are joined with something else.
- **Joining two pieces of the same round part** no longer loses one of them without a word.
- **A design brought back after a crash** stays marked as not saved until you save it. In a design where a step's link to a sketch area had to be found
  again, Fission took it for saved: closing it asked nothing, and deleted the safety copy too.
- **A named view, a new Front or a name** set while a sketch was open is no longer lost: when you finished the sketch without changing it, Fission took
  the whole design for saved, and closed it without a question.
- **A change made while a save is running**, by an AI app for example, still counts as unsaved when that save fails.
- **A fillet or a sketch put on a brand-new edge or face** no longer loses it when an earlier step is changed.
- **A fillet or chamfer that does not fit** no longer damages the step before it, wherever it is tried: also in a design made with FreeCAD's own steps.
- **Draft is right at once** in a body whose first sketch does not lie on the XY plane itself. Its first computing could fail, or tilt the walls about a
  wrong height without saying so. If you have such a design, run Compute All once: a draft that was saved wrong becomes right.
- **Draft on curved walls** (splines, ellipses) could leave a wall upright and still report success. Now it drafts such parts correctly, or says that it
  cannot.
- **Clearing the picked face in Hole** right after the dialog opened no longer leaves the hole in the preview of a design with many bodies.
- **Pasting or inserting a component that has a colour** is one step to undo again, not two.
- **A drawing's tab** keeps its sheet's name after Save As or the first Save. With two sheets open, Fission could show the wrong one.
- **Export and 3D Print** now say which body and where when the triangles of a solid keep a small gap, so you can choose a finer refinement.
  Export Configurations names the configuration too.
- **The frames of a drawing's views** come back when a file could not be written. They were gone until the design was opened again.
- **Toggle Frames** on a drawing sheet without a template no longer closes Fission.
- **Draft of walls that cross**, or stand beside a curved wall that is not drafted, is made right in more parts where it was refused.
- **Join on a part of another component** gives the same result whichever operation you picked before, and the dialog now says which component to
  activate to join to it.
- **Undo after a step got another sketch area** builds the step again where it has to. In rare cases it was left as it was.
- **Updating** no longer leaves a copy of every version you ever had: the last two are kept. After an update that needs administrator rights, Fission starts
  again sooner.
- **The temporary folders of a run that crashed** are taken away after a week. Work that is saved nowhere else is never touched.
- **Rendering pictures** of a design with a Section Analysis no longer leaves a step "Render" in the Undo list.

### On the Quest

- **The picture keeps moving while Fission computes.** It used to stop, and turn along with your head. Now the last picture is shown in 3D from where
  your head is until Fission is ready; buttons and the controllers wait that long. "Keep the picture moving while Fission computes" in the VR settings
  turns it off. This could not be tried on a real Quest before the release: please say how it feels.
- **A sketch with many dimensions** gives the graphics chip less to do in every picture.
- **The headset is asked for more processor speed**, and for its fastest while Fission computes. Until now Fission left it to the
  headset. The battery may empty somewhat sooner. This could not be measured without a Quest: please say whether it feels smoother.

## 0.1.0-beta.7.0.6

**Big designs, fifth round.** Only Fission 180's own files changed.

### Fixed: slow in a big design

- **After a change of a big design Fission no longer stands still in one piece.** The timeline, the browser, the looks and the joints follow one after
  the other, and the mouse, the keys and the picture in the headset come in between.
- **The first step after opening a big design** is as quick as the next ones. What it needs is read ahead while you do nothing.
- **The dialog of a step** opens in little more than half the time.
- **After OK, Undo and Redo** the browser, the timeline and the looks of the bodies follow sooner. The first OK after an Undo is much quicker in a
  design with a step in error or a repeated component.
- **A step that cannot be computed** is no longer tried again and again: changing something else, moving the history marker, suppressing and deleting do
  not wait for it any more. After an Undo it says why it failed, as before.
- **Moving the history marker**, to a step or back to the end, takes a third to a quarter of the time, and so do Undo and Redo of it.
- **Drawing in a sketch:** each click answers sooner, also in an early sketch that much is built on. So does Create Sketch on a face. In a large sketch, placing a
  dimension and trimming answer sooner too.
- **Typing a number or dragging an arrow** in Revolve, Sweep, Loft, Pipe, Box, Cylinder, Sphere, Torus, Coil and Gear no longer stutters. Opening an
  existing coil from the timeline is quicker.
- **Hole:** after a click on a face the hole shows in less than half the time.
- **Undo after pasting or deleting a component with many sketches** is quicker.
- **Copies of a detailed part** are drawn sooner after a change.
- **Choosing the motion of a second joint between two parts**, and Animate on a joint that rigid joints hold, no longer freeze a big assembly. The parts
  stay exactly where they are.
- **Dragging a big group of joined parts** follows the mouse more smoothly.
- **Moving the history marker after a joint** was made, undone or redone is as quick as before it.
- **Dragging the plane of a Section Analysis** no longer freezes the window.
- **Properties and Center of Mass** no longer freeze the window: they say how far they are and show the numbers when all bodies are measured. What a
  body comes to is kept until the body changes.
- **Adding a view to the drawing of a big design** starts sooner, and a detail view is quicker.
- **Exporting a big drawing as PDF** is quicker, and the window stays alive. Cancel leaves the old file as it was.

### On the Quest

- **An assembly with many joints is much smoother:** the small axes at each joint took most of the time of every picture. In a big assembly the
  processor has about a third of the work it had.

### Fixed

- **A round or bevel that ends at a corner**, three quarters round a boss for example, is built along its whole edge. A piece at its end could be missing,
  and nothing said so.
- **A fillet or chamfer size that does not fit** no longer damages the part it was tried on. A later step could fail or go wrong because of it, though
  the size had long been changed. A design saved with such damage is put right by Compute All.
- **Press Pull on a fillet** no longer accepts a size that breaks the part: it stops at the largest one that fits.
- **Rounds next to the seam of a round wall** have the right volume, so later cuts through them work.
- **A fillet exactly as big as the round boss it runs around** no longer closes Fission on Linux.
- **STL, 3MF and OBJ files, and Tessellate,** no longer have a hole where the triangles of a small face, or of a corner of one, were left out. A part
  where this happens is made a little finer.
- **A drawing in a design that was closed and opened again** keeps no old centre marks, thread circles and hatching beside the new ones when the design
  changes, and a centre line made by hand follows its edges again. Centre marks, thread circles and hatching that earlier versions had already saved
  twice go at the next change; doubled axis lines have to be deleted by hand.
- **A drawing exported or printed right after a change** shows that change completely.
- **Emboss opens at the top of an assembly too:** click the sketch and then a face of any part, and it goes on that part. It said that the part had to
  be made first.
- **A milling contour keeps its edge** when the sketch of the part is changed, also in designs made earlier. It could say that its edge was gone.
- **Activate Configuration:** the copies of a component (Mirror, patterns) go along at once when a joint moves that component in the other configuration.
- **Copies of a component** made across a plane or around an axis of another part go along when that part moves.
- **When a change of a size moves a part by its joint**, its mirrored and patterned copies go along at once, also with Undo.
- **A component used as one shape**, in a measurement or a projection, kept its old shape after an Undo or while a dialog was open.
- **A part that is shown again** has its appearance, not grey, when its opacity was changed while it was hidden.
- **Check for Updates** is in the menu's Help while a sketch is open too.

## 0.1.0-beta.7.0.5

**Big designs, fourth round:** the headset, Undo and Redo while you sketch, assemblies, drawings and STEP files. Only Fission 180's own files changed.

### Fixed: Fission 180 closed by itself

- **Shell:** some walls left the whole program standing still or, on Linux, closed it, such as a thick wall in a rod with a slot or in a cone cut in
  half. The dialog says now that this thickness does not fit, and which one does.
- **Shell of a rod or cone cut exactly in half** could get a wall with pieces missing, in the picture and in a 3MF file. It is refused now, with the
  advice that works: choose Shell Type Rounded. (A design that has such a wall shows this step in red once it is computed again.)

### Fixed: slow to start

- **Every start of an installed Fission 180 on Windows** (and of the AppImage after a patch release) prepared about a thousand of its files anew,
  because it may not save them in `C:\Program Files`: 5 of the 8 seconds of computing a start takes. The installer and Update now bring them ready
  made. The first start after this update is quicker already.

### Fixed: slow in the headset (Quest and PC)

- **Quest and phone: the parts of a design stay on the graphics chip.** Until now every triangle was sent to it again for each eye, in every picture
  (the PC has kept them for some time). The bigger the design, the more this saves. It looks the same.
- **A jerk every few seconds in a big design.** VR looked through the whole design for handles and sizes each time something in it had changed, a tenth of a
  second on a fast PC. It looks only at what changed now. The browser and the timeline did much the same behind the scenes; they look at a few rows at
  a time now, which helps on the desktop as well.
- **Moving, turning and scaling a big design with the grips** costs a tenth of the work: Fission no longer looks for what the laser is on while the
  design is on its way, only when it comes to rest or you press a button.
- **Pointing at the design with the laser** costs about half as much in a design with many sketches.
- **A big sketch open in the headset** costs less in each picture: its dimensions are looked at only when something changed.
- **After a change to a big design** the headset's picture no longer jerks when the laser points past the parts.

### Fixed: slow in big designs

- **AI apps** get their answers quicker in a big design, and the window stays alive while the bodies are measured the first time. An app
  that asks for something else while a long step is still being calculated is told how to wait for that step.
- **AI apps:** on a slow or busy computer, Check Design and Interference could leave out gaps between bodies without saying so. They find them now, and say when
  the time was up before all were measured.
- **Inserting or deriving a design with many bodies** is quicker.
- **Animating, driving or dragging a joint** in a big assembly runs smoother: a part that moves no longer makes Fission look through the design for
  decals, drawings and analyses.
- **With contact on,** the first drag, Drive Joints, Animate and motion studies in a big assembly start much sooner, show how far they are and can
  be cancelled.
- **Display Component Colors** switches at once in a big assembly, and a Section Analysis cuts the coloured faces too.
- **`Ctrl+Z` and `Ctrl+Y` in an open sketch** no longer build every step made from the sketch, also for a line that snapped to something: about one and
  a half seconds in a big design, where it took up to half a minute. The first `Ctrl+Z` after Finish Sketch no longer does either.
- **Finish Sketch** no longer builds the steps whose profiles you did not touch, such as after drawing something beside them (8 seconds became 1.4).
- **Undo and Redo** no longer build the design again after Compute All when it has a step that cannot be built, nor in a new design you come back
  to from another one, nor after a sketch was only opened and closed. Undoing a step of many parts, and hiding a component, are quicker too.
- **Undo and Redo after a paste:** once something was pasted, inserted or derived, every `Ctrl+Z` and `Ctrl+Y` until you closed the design computed
  all of it again. They stay quick now.
- **OK in a long session:** after a number of undone edits, every OK built linked copies of parts that had not changed. Not any more.
- **Combine, and an Extrude that joins or cuts,** no longer checks finished forms before it needs to.
- **Changing an early step** in a design with many sketches is computed quicker.
- **The browser and the timeline** do less work after OK, Cancel and Undo, and while nothing happens. A step that fails without FreeCAD saying so
  shows its error in the timeline now.
- **Deleting a step whose face another sketch was drawn on** no longer builds everything after it twice.
- **The Hole dialog** in a design with many bodies: the window answers while the other bodies are worked out.
- **Shell** looks for the thickest wall that fits beside the window: you can go on or cancel meanwhile. It does not find it sooner.
- **Shell and Press Pull:** the picture you drag comes a little quicker on parts with many holes.
- **Opening a STEP file** computes its parts once, shows how far it is and can be cancelled.
- **Section views and the lines of a big drawing view** (details, dimensions, notes) are worked out much quicker.
- **Picking a face of a coil or another curved part for a pattern or a mirror** no longer makes it heavier to draw.

## 0.1.0-beta.7.0.4

**Big designs, third round:** opening a dialog, typing in it, sketching and measuring. Only Fission 180's own files changed.

### Fixed: slow on the Quest

- **Everything got choppy while a long set of tools was open** (CREATE, MODIFY). The whole picture of the tools was painted again for each one you
  pointed at, and the headset waited for it. Only the tool you leave and the one you come to are painted now (about nine times less work), and
  opening a set brings its tools in over a few frames. The ≡ menu, the keyboard and the number pad do the same. The tools of ASSEMBLE no longer
  look through the whole design twice a second.

- **A big assembly made every picture in the headset late,** also on a PC. Each joint shows two small axes, and VR gave every one of them its
  size anew for each picture: about 27 thousandths of a second with a few hundred of them, where the headset has 14 for the whole picture.
  They share one size now, and the design moves smoothly. Pointing at the design with the laser holds the picture up less too.

### Fixed: slow in big designs

- **Opening a step to edit it, and Cancel,** no longer build the parts, joints and copies around it. A typed value shows sooner, and so does
  the first OK in a design with linked copies. The dialogs that cut or join are open before every body in the way has been checked.
- **`Ctrl+Z` in an open sketch** takes back what you drew without building everything that is made from the sketch: a second or two, not a
  quarter of a minute. (Not yet for a line that snapped to something, level with it or in line, as you drew it: that comes with the next
  patch.) Drawing in a sketch with many curves is quicker, and Finish Sketch builds nothing when you took back all you changed.
- **Pointing at a step in the timeline or a row in the browser** lights up detailed parts at once.
- **Press Pull, Offset Face, Scale, Shell, Fillet, Unstitch, Rest and Physical Material** open much sooner.
- **Design Advice** no longer freezes the window: it shows how far it is, with Cancel.
- **Measuring between two bodies, Center of Mass, the check for 3D printing** and the AI tools that read the design take a second or two, not up
  to half a minute.
- **3D Print and Export Everything** make each body's triangles once instead of again for every count and file. These exports, and those to
  STEP, IGES and SAT, say how far they are and can be cancelled.
- **Drawings:** Automatic Views, section views and every later look at the sheet do much less work. So do New Setup in **MANUFACTURE**, and
  solving and looking at results in **SIMULATION**.
- **The recovery copy** of a big design also waits while you are typing.
- **Undoing the deletion of a component** no longer builds the whole design again, and closing or undoing an edit builds no linked copies again.
- **Assemblies:** deleting a component builds no copies of it again, OK in a joint that you did not change leaves no undo step, and with contact on
  the first drag starts sooner. Going back to the whole design from a component is quicker.
- **Convert Mesh and Clay Analysis** hold the window up less, and the mesh dialogs close at once.
- **On a design with many bodies** the Hole dialog shows sooner, and a Coil follows a typed value sooner.
- **Showing or hiding a part, and Isolate,** no longer make the next step in an assembly slow.
- **Opening a design with a step that cannot be built** no longer tries that step again each time, and `Ctrl+Z` after Finish Sketch builds nothing.
- **Deleting a sketch or a step that much is built on** builds each step behind it once, not twice, and its Undo builds much less.
- **Changing to another configuration** takes a moment, not six seconds.
- **Pasting a component of many bodies, component patterns and Duplicate With Joints** look at the design's joints once, not for each body.
- **Every step** is built with less looking around: picked faces and edges are found again with less work.

### Fixed

- **`2` `5` typed for a distance could give 5 instead of 25:** on the VR number pad, while another of Fission 180's windows was in front, each
  digit replaced the one before.
- **Joints work again when the history marker goes back to the end.** With only joints or components after the marker they could stay switched
  off (no driving, no dragging) until something else in the design changed.
- **Delete on a component** removes everything in it. From the ribbon, or with `Del` in the view, its bodies stayed behind.
- **Copies of a component are really independent** (Paste New, Insert, Break Link, a paste into another design). A Combine in the copy was
  still cut with the first component's tool body, a Move changed in the copy moved the first component's bodies too, and switching a suppressed
  step on in the copy switched the first one's on. A Combine that an earlier version pasted this way stays as it is, and its step in the
  timeline has a yellow mark that says what to pick.
- **A component pasted with Paste New** has its steps in the right order in the timeline. A Move, or another step of several bodies, stood before the
  bodies it moves and could not be edited ("has nothing to move yet"). In copies pasted before this version the order stays, and their Moves can be edited too.
- **Save Copy As** works for a component with a pattern of bodies, or a sketch of its own, in it.
- **Deleting a body or a component that cut another part** (Combine) leaves that cut as it is. It could change without a word.
- **Closing a design while a sketch is open** finishes the sketch first. The file could keep the part as it was before your last change.
- **Opening several designs at once** left steps that wait to be computed waiting in some of them.
- **Interference** no longer gets stuck on a screw in its nut.
- **Undo in a design with a step in error** no longer makes the next command try that step again.
- **A body made from a profile of another body's sketch** no longer loses that profile after Undo and Redo of a line drawn in the sketch.
- **Loft:** a ball at the start of a profile that is dragged quickly moves the loft. Such a quick drag was lost.
- **Extrude, Revolve and Hole** cut every body in their way: a thin washer in a very long cut, and a round body that they only just reach
  (0.02 mm), could stay whole without a word. Steps that are in your designs already keep the bodies they were made with.

## 0.1.0-beta.7.0.3

**Big designs, second round:** the everyday things that were still slow after 0.1.0-beta.7.0.2. Only Fission 180's own files changed.

### Fixed: slow in big designs

- **Extrude with the extent All** opened in half a minute, and each typed value took as long again. Both take a second or two now.
- **Undo and Redo** no longer build the design again after a deleted component, after a step in error, or when a formula or a motion study is in
  the design: under two seconds instead of about ten.
- **Suppressing a step** that others stand on takes less than half the time: each step after it is computed once, not three times.
- **Every dialog** opens and closes quicker: a step that failed is not tried again by each of them, and what waited in the file is computed once,
  as the design opens. Create Sketch opens in half a second.
- **Hole, Shell, Box, Cylinder, Sphere, Torus, Coil and Gear** open much sooner, and snap to the right places in a component that was moved.
- **Every operation in MANUFACTURE** opens in a moment instead of six seconds.
- **Design Advice and Component Colors** take seconds instead of minutes on parts with springs and other free-form faces, and only what
  changed is colored again.
- **Select All, a box around everything and clearing it** answer at once.
- **Compute All** is about a sixth quicker.

## 0.1.0-beta.7.0.2

**Big designs work again:** looking, selecting, sketching, dragging a joint, Appearance and Render no longer freeze, and a part no longer
breaks after many changes, Undos and Redos. Only Fission 180's own files changed.

### New

- **You see that Fission is working.** When something takes longer than a moment, a small line says what it is and for how long
  ("Opening Drone (12 s)", "step 14 of 120, Fillet3"). Preferences > General > **Show when Fission 180 is working** turns it off.
- **The green dot while you turn the view** marks the point that you turn around, as in Fusion: the middle of the design, what is in
  front of you when you are zoomed in, or a point of your own (`Shift` + a click with the middle button on the model).
- **Render pictures only when you ask:** Scene Settings and Lamps have a **Generate Preview** button. A preview can be stopped, and says when
  it is out of date.
- **Partdown 3** files can be imported.

### Fixed: breaking

- **A design that is changed many times stays the same design.** Each time it was built again, the corners of its sketches got a little
  less exact, until a part broke by itself, often after an Undo or a Redo. Every build starts from exact sketches now.
- **Steps after a failed one** no longer keep what it had made, and a step that cannot be built says why, stops slowing the rest and is
  tried again when something about it changes.
- **Copies of a component with a joint** are no longer emptied by editing a step, and designs with linked copies are no longer red after opening.
- **Interference no longer says that nothing overlaps** when it had to leave out a step that failed: it names the body.
- **Section Analysis, Center of Mass, Interference, decals and drawings** follow a body that has a failed step in it. They could keep
  showing how the body was before your last change.
- **Keyboard shortcuts wait** while a design is being computed (a new or closed design in the middle of it could end Fission 180).

### Fixed: slow in big designs

- **Looking and selecting:** a click, a box around everything, and moving the mouse over the timeline answer at once. Volumes, areas and
  distances are worked out while you go on.
- **Sketches:** New Sketch, Finish Sketch, Undo and Redo in a sketch take a moment, not half a minute.
- **Cancel, or OK with nothing changed,** computes nothing, in Appearance and in every other dialog. Opening an earlier step builds none of the
  steps after it.
- **Undo and Redo** put back what was there, without building the design again, also in a design with a failed step.
- **Joints:** a dragged part follows the mouse and letting go takes about a second. Drive Joints, Animate, motion studies, Ground, Capture
  Position and Edit Joint Limits are quicker too. **Select Other** is quick on parts with many faces.
- **Enable All Contact** works in big designs: parts stop where they meet (within about 0.05 mm), and the window stays alive while a line says
  how far it is; `Esc` stops it. The first drag after opening a very big design can take half a minute, later ones a few seconds. Dragging
  a part back to where it touched another no longer takes a minute, and a quick jump of the mouse pushes parts as far as a slow drag does.
- **Appearance, Physical Material, Move and Render** open at once. A picture of a big design is prepared while you go on, and Stop answers
  at once.
- **Saving** a big design stops the window for a second or two, not a quarter of a minute. The copy for recovery waits until you pause.
- **Interference** can be canceled at once, leaves the window alive, and only looks again at what changed. The first look at a design with a
  hundred parts can still take minutes. **Undo stops an AI app** that is still working.
- **Fillet and Chamfer** start again when the top component has no solid of its own.

## 0.1.0-beta.7.0.1

**A small update:** Cancel always stops a Partdown import. Only Fission 180's own files changed.

### Fixed

- **Import Partdown: Cancel is always heard.** Pressed while a part was being cut out of another one with a gap, it could be passed
  over: the design came in all the same, with an unfinished part.
- **A design made by an AI app without the window:** a part put into My Library, or a recording, no longer hides its used sketches in the
  design that is open.

## 0.1.0-beta.7.0

**Electronics from circuit to board to box, parts that Fission 180 shapes by itself, drops and snap fits, and the designs that Claude
writes.**

**A quick update:** only Fission 180's own files changed (it is built on 0.1.0-beta.6.0's program), so **Update now** is the small download.

### Try this first

- **Electronics.** Workspace button > **ELECTRONICS** > **New Electronics Design**. Press `A`, type `led`, place it; add a resistor and a
  connector; `R` joins their pins. **Simulate** says in a sentence whether it works. `Ctrl+2` opens the board: **Autorouter** lays the
  traces, **Push to 3D PCB** makes the board a part of your design, and **Create Enclosure from Board** makes a box with a lid.
- **Drops and snap fits.** SIMULATION > New Simulation Study > **Event Simulation**, then LOADS > **Drop Test** and a height; or
  **Quasi-Static Event Simulation** for a snap fit that goes in and out. Start with a coarse mesh: they can take many minutes.
- **Designs that Claude makes as text ("3D Builds", Partdown files).** Drop the folder or the `.zip` on the window. It comes in as a
  real design: a component for each part, sketches, a timeline you can edit, your parameters, joints and colours. When Claude has
  changed the files, right-click the design in the browser > **Update from Partdown**: it shows what will change first, and keeps
  what you changed by hand.

### Added

- **Import Partdown:** File > Open, INSERT > Insert STEP, the Data Panel or a drop on the window; Claude can do it straight from a
  chat. STEP, SVG and DXF files that the design uses come in with it. What cannot be converted is listed with file, line and reason, and the other parts still come in. With a STEP file in the
  same folder or zip, a part that cannot be built has its finished shape from there, without a timeline. One Undo takes it all out.
- **Threads of your own:** CREATE > Thread > Thread Type **Custom**: any pitch, and if you like the groove's depth, angle and root
  (a jar's lid, a coarse printed thread).
- **Pattern on Path** has the Distance Type **Path Points**: a copy at every point of the path.
- **Emboss** goes further round a cylinder than before.
- **Four new simulation studies.** **Nonlinear Static Stress**: large bending, yielding, rubber and contact. **Quasi-Static Event
  Simulation**: snap fits, and parts that push, slide and turn slowly. **Event Simulation**: drops and impacts, with a Drop Test.
  **Injection Molding**: a quick estimate of whether a part fills, where it ends and roughly what pressure it takes. All work with
  Claude, undo and save. Guide: [docs/fission180/nonlinear.md](docs/fission180/nonlinear.md).
- **Schematic:** parts, wires, named wires, supplies, buses, several sheets, and a check that says in words what is wrong.
- **Circuit simulation:** at rest, over time and by frequency, with a verdict in words and warnings for too much current, voltage or heat.
- **Board:** 2 and 4 layers, an outline from a sketch, traces that go round others or push them aside, pairs, ground areas, a check that
  runs while you draw, and an autorouter.
- **Board and box in 3D**, linked both ways with the flat drawing. The board shows its traces and names, also in Render.
- **Files for a board maker:** Gerber, drill, parts list, placing list and a drawing. It looks for mistakes that would make a dead board first.
- **My Library:** one place for your own electronic and mechanical parts: STEP files, zips from part websites, KiCad and EAGLE libraries.
- **KiCad** designs open and save (versions 5 to 10 read, 9 and 10 written), **EAGLE** designs open. What is not understood is kept and told.
- **AI:** Claude and other AI apps can do all of Electronics too.
- **Shape Optimization** (SIMULATION > New Simulation Study): say what pushes on a part, which areas must stay, how much weight may be left
  or how strong it must be, whether it is symmetric, and how you make it (any way, 3D print, milling, cutting). Fission 180 takes away what does
  not carry and makes a smooth, closed body you can print or go on working with.
- **Generative Design** (a workspace of its own): choose the bodies a part must keep and the ones it must stay clear of, the loads and the ways
  of making. You get several parts side by side with their weight and strength; the one you choose becomes a solid body, and often also a
  form you can push and pull.
- **Electronics Cooling** (SIMULATION > New Simulation Study): how hot chips, batteries and boards in a case get, with fans, vents and air that
  rises by itself; how the air flows, and what gets too hot.
- Every optimized part is checked again with an ordinary Static Stress study. Green: strong enough. Amber, "Close to the limit": the check
  cannot say for sure. Red: too weak. All three work through Claude (AI) too, with Undo, and are saved in the design.

### Fixed

- **Fillet** left a slit or failed where a round starts on its own seam (a round along a closed edge of curves).
- **Offset Face** can be kept inside a sketch's outline: only that patch of a face moves, its walls straight up from the outline.
- **Extrude** of areas whose lines lie on each other, that only touch, or with a line that ends inside: the solid has no fault in it
  any more, and no area gets lost.
- **A design made by an AI app without the window** opened with every used sketch lying over the parts, and formulas on named
  sketch dimensions were lost when it was opened without the window.
- **A design made by an AI app without the window** also opened with every hidden shape switched on. What was hidden stays hidden now.
- Changing the colour or material of many parts at once worked every step out a second time.
- **AI apps without the window:** changing one parameter worked out every step that uses any parameter. Now only the steps it
  reaches (a large design: 5 seconds in place of 2 minutes), as in the window.
- **Undo and Redo in a design with joints** built every part again when the change touched a part with a joint. A design of 39 parts took two
  minutes for one Undo through Claude (AI); now it takes a second or two.
- The first Ctrl+Z after opening a design, or after hiding or showing something in a component, is quick now. It built the
  whole design again before: about 10 seconds for a design of 39 bodies, now under 2.
- **Pipe** along a ring that is not flat gave a broken solid. **Volumes** of smooth parts with many faces were a few percent off.
- **Moving faces** could move one of them twice, and refused the sides of a tapered extrude as "not flat". Sketches with hundreds of lines (a gear) are many times faster to extrude and change.
- After **Cancel** on a command that had deleted a step, the step was back but no longer followed its parameters.
- Some large designs opened with a red step although nothing was wrong with it.
- Letters whose outlines lie over each other (ę in some bold fonts) had a gap in them.
- **"Damaged design" about a design that is fine.** It could appear while a new design was saved for the first time to a network
  drive (a NAS, for example), mostly when an AI app made and saved it in one go, or when you saved a design right after opening it
  in a folder that does not allow files to be renamed. The file was good, but the next Save could ask for a new name. A file that
  really is damaged is still said, and never saved over.
- **FreeCAD could crash** when the gap to a stretched ball or an egg shape was measured while it was on the screen.
- **Static Stress with three or more touching parts** and different contact types could show no force on a part that carries one.
- Some old study results still looked up to date, and the word that two parts touch only along a line could disappear.
- **Paste New** of a component followed a hidden second set of parameters instead of Change Parameters. (Copies made before stay as they are.)
- Editing an extrude in a pasted component changed the sketch and the bodies of the original.
- **A part that its load throws away** (nothing holds it) is told in clear words soon, on every computer: with some numbers of processor
  cores it took minutes and said less.
- An Undo in Manufacture, Render, View or a drawing, or with the timeline hidden, left the design half tidied: opened again, it counted as changed.

### Good to know

- Light parts often end up "Close to the limit". Allow 5 to 10 % more weight, or round the corner that the program names.
- A search takes from 20 minutes to some hours, on your computer only. You can go on working.
- Not every part gets an editable form. The solid body is always there.
- These are calculations; no real part was broken and no real case measured to prove them. For anything that people rely on, test a real part.
- A search needs a lot of memory: up to about 6.5 GB. A computer with 8 GB may not finish it.
- Simulation and Generative Design are not on the phone and the headset, and Electronics is not in the headset: use them on the PC.
- Everything new was tested automatically, but hardly by hand yet, least of all on Windows. Tell us what goes wrong.

## 0.1.0-beta.6.0.2

**A small update:** results and toolpaths stay in date when only the way a part is drawn changes. Only Fission 180's own files changed.

### Fixed

- **Study results and toolpaths no longer go out of date when nobody changed the part.** A finer or coarser Display Detail was
  enough on a round part, and so was hiding it, saving, and opening the design again: Simulation asked you to solve again and
  Manufacture to generate again. Results you saved with an older version are still in date when you open them, if the part
  is the same.
- **A linked part no longer counts as changed** because it was drawn finer in one design than in the other.
- **A free-form part gets the same mesh whether it has been on the screen or not.** Hidden since the design was opened, or solved by
  an AI app without a window, a sculpted part got a mesh up to half as coarse again as the same part in view.

## 0.1.0-beta.6.0.1

**A small update:** drawings that open in sight, a smooth gloss on sculpted parts, and answers that can no longer belong to another
part. Only Fission 180's own files changed.

### Fixed

- **A drawing opens with its whole sheet in the window.** When the pointer was over the view while a drawing opened, most of the
  sheet ended up outside the window, and you had to press Fit (F6) to find it. The sheet also stays in the middle now when the
  window changes its size, and after opening a saved design it is no longer a little too big for the window.
- **The gloss on a finished form is smooth.** It ran over the soft curves in little jags, because the 3D view drew them too
  coarsely. The solid itself was always smooth. A form you saved with an older version is drawn smoothly when you open it.
- **A drawing no longer leaves out the radius of a round hole now and then.** It happened on parts with free-form faces: Fission
  sometimes looked the hole up in the part you had before. The same mix-up is ruled out for section and thread lines, Draft, Press
  Pull, forms, lattices, Render, Simulation and what an AI app is told about a part.

## 0.1.0-beta.6.0

**Beyond Fusion: sculpting, lattices, photo-like pictures, parts made by a short program, and four new kinds of simulation.**

**A full build:** the program itself changed too (it brings its own renderer), so **Update now** downloads and runs the full
installer (on Linux, the new AppImage), not the small update.

### Try this first

- **Sculpting.** CREATE > **Create Form**, then **Quadball** on a plane. **MODIFY > Sculpt**: press on the clay and pull. Or **Edit
  Form**: click a face, an edge or a point and pull its arrow; the whole shape follows softly. **Finish Form** makes an ordinary solid of it: fillet it, cut it, print it.
  Double-click the form in the timeline to go back in; the steps after it follow.
- **Lattices.** MODIFY > **Volumetric Lattice** fills a body with a gyroid, a honeycomb or a grid of struts, as dense as you
  say, denser on one side if you like, and exports it as STL or 3MF.
- **Pictures.** Workspace button > **Render**: choose a light, click Render, and your own computer makes a photo-like picture.
- **Code.** CREATE > **Code** makes a part from a few lines of text. Change a number and the part follows. Ten examples to
  start from.
- **Simulation.** At what speed does it hum (**Modal Frequencies**), does this thin leg fold (**Structural Buckling**), how hot
  does it get (**Thermal**), and does the heat bend or break it (**Thermal Stress**)?

### Added

- **Form, shapes to start from:** Box, Plane, Cylinder, Sphere, Torus, Quadball, Pipe along sketch lines, a Face drawn
  corner by corner, and Extrude, Revolve, Sweep and Loft of sketches.
- **Form, pulling:** Edit Form moves, turns and scales points, edges and faces with one set of arrows. Hold Alt while you pull
  and new faces grow. Double-click takes a whole loop. Soft Modification takes the points round about along.
- **Form, more detail:** Insert Edge, Subdivide, Insert Point; Simple is quick, Exact keeps the shape as it was. Crease and
  UnCrease, Bevel Edge, Slide Edge, Smooth, Flatten, Straighten, Cylindrify, Bridge, Fill Hole, Erase and Fill, Weld Vertices,
  UnWeld Edges, Merge Edge, Thicken, Match, and symmetry, also round an axis.
- **Form, over a scan:** with Object Snap the points you draw or pull land on the scan or body under them, and Pull brings a
  finished form onto it. A solid's faces or a mesh of four-sided faces become a form you can pull on.
- **Form, brushes:** MODIFY > **Sculpt** pulls, inflates, smooths, flattens and pinches the clay under the mouse. Shift
  smooths, Ctrl presses in, and both sides of a symmetry follow. **Refine Here** gives a place more detail.
- **Wrap Mesh** (Form > CREATE) lays clay around a scan. **Clay Analysis** colours walls that get thinner than you say, tight
  bends, or how far you are from the scan, while you sculpt.
- **Shell after holes, pockets and roundings** on a sculpted part makes an even wall round them.
- **Volumetric Lattice:** seven cells, density in percent or walls in millimetres, a skin all round, with open faces, or none.
  The closed hollow of a shelled body can be filled. The result is one watertight mesh body, checked for crossing walls.
  **Blend Distance** rounds the corners where the walls meet the skin, and **Drain Holes** let resin or powder out.
- **A part with a lattice in a Static Stress study:** it says how far the light part bends (right to about 15 %), not how strong
  the lattice's own walls are.
- **Which size is strong enough? Solve Configurations** (SIMULATION > SOLVE) solves every size of a configured design and names
  the lightest one that holds. **Render** makes a picture of every size, and a lattice can differ from size to size.
- **Configurations, big tables:** send the table to Excel or CSV and read it back, with a list of what would change first. Add a
  whole series at once (50 to 200 in steps of 25). New columns: joints, hole sizes, thread sizes and engraved words. **Check
  All** builds every row while you go on working and says which one fails and why. A damaged table can be repaired.
- **Render:** seven lights from a studio to an evening sun, a floor that catches the shadow, a see-through background, and
  a small picture that follows while you set the scene. Stop works at once. On the processor, not yet on the graphics card.
- **In-canvas Render** lays the picture over the 3D view and makes it finer while you work. **Lamps** (soft boxes and spots), your own
  photo as the surroundings, **Depth of Field**, and a **Turntable** video. Knurled metal, leather and wood have real grooves.
- **Code** is a small language of its own that cannot reach your files or the internet, and opening a design runs nothing.
  A program can read the design's bodies and sketches (`body("Lid")`) and follows them. It has threads, nuts, gears and snap hooks, helps
  while you type, keeps your own programs under a name, and reads simple OpenSCAD files.
- **Loads and results for the new studies:** temperatures, convection, radiation and heat sources, mode shapes you can
  animate, and a report for each.
- **Heat over Time:** how long until it is hot? A slider plays it. **Shake at a Frequency:** a motor shakes it, how far does it swing?
  **3D-printed** in Study Materials counts with walls, infill and layers that come apart: an estimate, on the careful side.
- **Load cases and Adaptive Mesh Refinement** in the vibration and heat studies too.
- **Claude and other AI apps** can build and change forms, fill bodies with lattices, write parts as code, render pictures and
  run the new studies. After Undo, Redo and opening a design they are told which steps fail in it.

### Fixed

- **Closing a design with a command open** could end the whole program, or lose what the command was about to make. Now the
  command is finished first, with the number you were typing.
- **STEP files of assemblies:** Export Configurations, Export Everything and an AI's export put moved or turned parts back at
  their own origin. They stand where they belong now.
- **A bolt made shorter lost the chamfer on its threaded end** without a word. It keeps it now.
- **A timeline you can trust.** After a big change of an early step, some later steps moved to another face or edge without a word:
  rounds and bevels, sketch sizes to a projected edge, joints, milling paths, selection sets, and what stood on imported bodies.
  They stay where you put them now. When a face or edge is really gone, the step says so.
- **Revolve of a side of the part round its own edge** (Join or Cut) sometimes gave the part back as it was, or with a piece missing, and
  said nothing. Every Revolve is checked now, a wrong one is done again another way, and if none is right the step says so.
- **A Fillet or Chamfer whose edge is gone** goes on with its other edges, Variable and Asymmetric rounds too: each keeps its radius,
  the step says what is missing, and the edge gets its round back when it is there again.
- **A line drawn between two projected corners** stays on them when the corners get a round and lose it again.
- **Unsuppress in another order, Undo, Redefine Sketch Plane, and Extrude or Shell turned to the other side** keep what stands on the
  part in its place.
- **A new study in a design with many parts** held the window for minutes. It takes seconds now, and can be cancelled.
- **Drawings of parts with modeled threads** take seconds for each view, not minutes; a bolt seen along its axis never finished.
  A split sculpted body seen from above could hang for good, and a wavy outline got a false radius.
- **A linked copy of a component** left out its mesh bodies. It has them now.
- **A body with its eye off** came back when Shell, Fillet, Hole and others opened, and stayed after Cancel.
- **Suppress:** the bodies a Split Body, Mirror, Pattern or Move/Copy had made stayed when the step was switched off: seen,
  exported and weighed. They go and come back with their step now.
- **A sketch or fillet jumped to another face without a word** when the face it was on disappeared through a changed number.
  It stays where it was now, says so, and goes back when the face is there again.
- **Extrude up to a sculpted or many-sided body** could run right through it. A hollow sculpted part could become faulty by saving.
- **Configurations:** a row that cannot be built was exported, inserted and drawn anyway, without its rounds and without a
  word. Now it is refused, with the step and the reason. Parts on joints follow the row in files, inserts and drawings.
- **Old results that still counted as current.** Move two holes apart, or turn a ring of holes, so that the part stays as big and
  as heavy: a study went on showing its old safety factor, and a toolpath went on drilling the old places. Both say now that they
  are out of date, also in designs you saved with an older version. Linked parts, and drawings of another configuration, follow
  such a change too.
- **Static Stress:** very small pressures and accelerations counted a million times too much, and the force in a bolt was wrong
  when the parts it holds are moved. A Remote constraint on a fine mesh takes seconds, not minutes.
- **F6 (Fit)** fits the part, not the grid. **Small windows:** when OK is refused, the reason scrolls into view. **Greyed
  commands** say why they are grey in the first line of their tip. The **search** knows words like clay, vibration and realistic.
  A command started from the search with Enter was finished before you saw it.
- **A sketch or round on one copy of a pattern** sometimes went to another copy when the number of copies was changed: about one time
  in ten.
- **Split Face** refused any outline made of lines and arcs on a round face ("The splitting tool ends in the middle of the face"), a
  plain rectangle on a cylinder too. It takes them now, and outlines made of several splines.
- **A joint origin with a parameter in its offset** stayed where it was when an AI app changed the parameter without a window.
- **Data Panel:** a file dropped on the panel right after it opened was opened instead of copied into the project.
- **Headset:** a press on a button counts also when the dialog has just changed its size.
- **Shell, Press Pull, Delete Face and Split** next to smooth, free-form faces no longer hang, and Shell on them is up to
  three times faster.
- **Weight, volume and area** of some smooth and rounded parts were wrong, by up to 0.3 %, and by up to 3 % with more than 400 faces. Now they are right, and steps after a sculpted
  form are quicker.

### Good to know

- Sculpting and Render are for the computer: in the headset their commands tell you so.
- A lattice is a mesh body, as in Fusion: do Fillet, Shell and Hole first, then the lattice.
- All of this is new, so save often, and tell Claude what looks wrong.

## 0.1.0-beta.5.0

**70 more of Fusion's commands, and an AI connector that makes far fewer mistakes.**

**A full build:** the program itself changed too, so **Update now** downloads and runs the full installer (on Linux, the
new AppImage), not the small update. On the Quest the app tells you itself that there is a new version.

### The ones to try first

- **Configurations.** One design, several variants in a table: sizes, switched-off steps, what is shown,
  materials, colours. Click a row and the design becomes it. Inserting, drawing and exporting ask which one.
- **3D sketches with real sizes.** Dimensions, formulas, constraints, fillets and arcs work on 3D curves; pipes,
  sweeps and lofts along them follow.
- **Mechanisms that move.** Drag any part and everything joined to it follows, also in closed linkages. New:
  Tangent Relationship for cams, Lock on a joint, joint limits.
- **Edit In Place.** Change an inserted design inside the design that uses it; Finish saves it to its own file.
- **Later steps keep their edges and faces** after much bigger changes to an early step. What cannot be kept shows
  a yellow warning, and the rest of the step stays.
- **Typed numbers are safe.** In many boxes "1,5" was taken as 15 and "1,000" as 1. Now 1,5 is 1.5, and a number
  that can be read two ways is asked about. Sums, fractions and other units work in those boxes too.
- **Simulation:** more loads (bolts with preload, remote forces and moments, liquid pressure, point masses), rigid
  connectors, Simplify, and after every solve a check that the supports take what the loads give.
- **Long designs answer much faster.** Changing an early step of a 90-step design took 5 seconds and takes 1.2; with
  150 steps, 21 seconds became 3.
- Drawings of gears come up much faster (a view of four gears: 24 seconds became 4), and a design of 300 components
  opens in 12 seconds instead of 17.
- **Big meshes and big assemblies** draw, turn and open faster; long mesh steps can be stopped.
- **Threads you can print and screw together:** pick a looser fit for a modelled thread, and make a nut and bolt,
  or a jar and its lid, that turn on each other. Offset Face on a modelled thread changes its fit; it no longer
  freezes the program.
- **Designs in inches are in inches everywhere:** dialogs start with round inches, and messages, masses, materials,
  feeds, flat patterns and drawing DXFs follow the design's units.
- **Scans:** stand a scan square with two clicks, turn its section into lines and arcs you can extrude, cut it
  with Section Analysis, measure on it.
- **Claude and other AI apps** read about half as much before they start, build many steps in one call (one Undo
  takes them back), and are told what moved, what overlaps and what is still open.

### Added

**Sketch:** AutoConstrain, and Finish with AutoConstrain. Intersection Curve. Spun Profile. Redefine Sketch Plane.
Project to Surface with a preview. A finished sketch can show its dimensions. In a 3D sketch, drag the balls of the
manipulator to draw on a slanted plane.

**Solid and surface:** Loft follows any number of rails and can close smoothly; drag the balls on its profiles to take
out a twist; rails may run into one point. Patch takes inner curves and a Tangency Weight. Surface Extrude with a
taper from a slanted face. Hole goes through every shown body in its way (Bodies to Cut leaves one out), and a click
on a round edge puts it in the middle. Full Round Fillet takes side faces picked by hand. Loft and Emboss take a
sketch selected in the browser. Sizes of boxes, cylinders, spheres and tori in Change Parameters. Double-click a face
to edit the step that made it. Fillets and chamfers keep both pieces of an edge cut in two. Display Detail Control.
The part follows while you type in the box beside an arrow.

**Construct and parameters:** patterns and mirrors of construction planes, axes and points. User Coordinate System has
its own dialog. A text parameter can choose: `if(Length < 20 mm; 'Short'; 'Long')`. Change Parameters sorts, and lists
a pipe's sizes too. A configuration can give a whole component its material.

**Sheet metal:** pockets, counterbores and engraved text at their real depth in the flat pattern and its DXF.
Bend relief for flanges in notches and inside corners. Copies, mirrored components and split pieces stay sheet
metal. Rules can use your parameters. A flat pattern says when it may not fold, lies straight along its longest fold,
and its face can be changed in Edit Flat Pattern. Bend tables and bend notes give the radius in the drawing's units.

**Plastic:** bosses, snap fits, lips, rests and webs follow sloped and curved walls.

**Mesh:** Reduce and Remesh on the face groups you click; Shift+F shows the groups; Direct Edit has its own tab;
Move/Copy, copy and paste, Curvature Map; Insert Mesh opens PLY. Direct Edit, Erase and Fill and face groups answer
quickly on meshes with millions of triangles, and Undo no longer works a mesh step out again. A mesh that is too big for
Convert Mesh is refused with what to do about it; a scan of 4 million triangles, reduced first, now becomes a solid. A
mesh body can have a Physical Material.

**Assemble:** cut and paste into another component, copy a component into another open design, scale a whole
component, pin a component, mirrored and nested copies that follow, Save Copy As with its joints.

**Drawings:** Arrange Dimensions, Create Sketch on a sheet, configuration tables, threads seen from the side and
in sections, hole notes and tables that count patterns, balloons that keep off the parts list, templates. General
tolerance and surface finish in the title block. The number of a very short size stands beside it. Notes, balloons and
hole notes go along when the part grows.

**Manufacture:** four new finishing strategies: Scallop (even passes all over a surface), Pencil (inside corners),
Spiral and Radial (round shapes). Every command of Fusion's MILLING list is there now. Thread mills threads into
holes and onto bosses. Pockets take about half the time. Rest Machining, also for 2D and 3D Adaptive. A machining
boundary for 3D paths. Trace beside a line, 2D Contour on an open sketch line, 2D Chamfer on sketch lines. Letters
carved with a V tool. Your own operation templates and tool presets. Coolant and safer starts in the programs.

**Animation:** copy and paste of actions and storyboards, a timeline that zooms, animations for each configuration.

**Meta Quest:** sketching with a hand that is not perfectly still. The laser trembles about a third as much, a click
lands where you saw it, and a point caught on a guide, a direction or a curve stays there instead of jumping to and
fro. The last click of slots and rectangles goes onto the grid as well. A sketch shows its two axis lines, however far
you zoom.

**Files:** opens and inserts FBX and USD, SAT with flat faces; exports FBX, USDA, SAT. DWG in and out once a free
converter is installed (Fission 180 says which). Out-of-Date button. Find Design for a part whose file you
moved. Close Others, Close All.

**The view:** environments that light the model; object shadow, ambient occlusion, ground reflection and
anti-aliasing; what your graphics card cannot draw switches itself off and says why. File > View shows or
hides each part of the window. Set Current View as Front.

**Getting around:** the S box finds a command by what it does. Ctrl+Tab goes through the tabs, and a dialog or a
sketch waits in its own tab. A drawing key such as L starts a sketch. Drop files on the window to open them. Tools
used in an empty design say in plain words what is missing.

### Fixed

- A design that goes down in the middle of a save is offered again; older recovery copies never go over newer work.
- Measure gives the right distance on parts that were moved, and the shortest one everywhere.
- A box selection finds the parts of moved components, and none in hidden ones.
- A new flange from a sketch on the Front plane goes to the same side as Extrude does.
- No more false warning when a hole reaches into a bend.
- A sheet metal step can be deleted, moved or switched off without breaking the ones after it.
- Flanges that meet at a corner no longer run into each other when the flat pattern is folded. Flanges in saved
  designs stay as they were until you edit them.
- A design you opened stays in front; Home stays when another tab is closed.
- The browser no longer tints a row the mouse is not on, and Home's tab icon changes with the look.
- Small lengths read in mm: 0.02 mm, not "20.00 µm", in every dialog.
- "1,000 N" in Simulation was 1 N.
- Simulate no longer reports a crash for holes drilled right through.
- DXF: mirrored shapes come in on the right side, blocks once; SVG files at their real size.
- Dragging a part in Animation, Simulation or Manufacture no longer moves it in the design.
- A part inserted from another design weighs what its own material weighs.
- Equal screws are one line in a parts list. A nut on a bolt inside a moving part goes along with it.
- Extruding to a tilted plane no longer freezes.
- A box, cylinder or other primitive moved to another plane in its dialog stays there; it went back to its old face,
  while the dialog showed the new plane.
- The first tapped hole in an inch design is 1/4-20 UNC.
- Manufacture warns when a Clearance, Retract or Feed Height lies inside the stock, where the tool would go at full
  speed.
- 3D Contour touches the wall within its Tolerance, and Climb means climb. Parallel obeys the Top Height and stays
  down between rows. Adaptive's Keep Tool Down no longer rushes through material.
- A drawing you only opened no longer counts as changed, and its numbers stay where they were.
- A scan with a lot of noise could come back as a solid with a hole missing. Now it is right, or it stays triangles and
  says so.
- Thickness refuses the walls that crashed or froze the program, and says what to change.
- 3D sketch: Curvature between a spline and an arc stays right when you change a size. On most home PCs the spline came
  out bent too much.
- Sketch: mirrors, patterns and circles inside each other keep their shape when you drag or change a size. Drawing a
  shape twice on the same spot leaves no hidden second one. A selection box takes 3D curves too.
- Quest: an arc, ellipse, polygon or slot started on the middle of a sketch now and then stayed away after its last
  click.
- Clicks and keys are no longer lost while a design computes, and a quick typist loses no digits.
- Esc stops a long calculation while a dialog is open, too.
- Polygon: Tab after the size goes to the number of sides, Tab again to the angle.
- Shell works on twisted, tapered sweeps and on lofts from a square to a circle.
- Hole: X and Y are the design's own on parts drawn on the front or side plane.
- Extrude: rings drawn over a round face's edge, and openings in a face, can be picked.
- Split Body takes the origin plane you click. A double-click in the View workspace no longer opens a feature.
- Pattern on Path round a whole circle spreads the copies evenly; copies you left out stay left out when the quantity
  changes.
- Volume and mass of a round part scaled by different factors are right.
- Lofts along rails no longer ripple when their profiles are straight. Lofts in saved designs keep their shape.
- Center of Mass and mass of free-form bodies are exact.
- A look given to a body or face shows on every copy of its component.
- Extrude reacts much faster on outlines of lofted parts (23 seconds became 1 on a hard one).
- Joints come back when a configuration brings their body back.
- A Derive follows a parameter you rename in its design (renamed from this version on), and a sketch text copied into
  another design brings its parameters.
- Combine > Intersect could come out empty. Pictures of more than 60 megapixels were refused.
- A pattern asks before it builds many copies that lie over each other.
- A mirrored part pasted into another design comes in at the right place.
- Reduce comes to the number of faces you ask for, also on scans with millions of faces, and keeps their shape: it gave
  77,000 when you asked for 20,000. It leaves no stray faces that stop a mesh from becoming a solid.
- Erase and Fill closes a gap with even faces instead of thousands of slivers.
- A quick click while the window is busy no longer opens Select Other.
- Unstitch is no longer refused with "This cut would remove the whole body", and opens fast on big parts.

### For AI apps

- A step that takes too long can be stopped by the AI or by you, and its change is taken back; the program answers in
  the meantime. After a crash the design comes back up to the last finished step. When something can't be brought back,
  it says so.
- A STEP file of 300 parts opens in 16 seconds instead of a minute; a drawing of 60 parts in half the time.
- Drawings of an assembly can be made without the window, with a PDF.
- It says which way a joint turns and which other bodies a cut touched; an open lid keeps its angle and closes
  properly after a size change. Recipes for a jar with a screw lid, a sheet metal box with a lid, and a box with a
  real hinge.
- Claude can give a thread extra play for printing, and tell in one step whether two threads screw together.
- Claude's copies, joint offsets, arcs and start offsets follow your parameters. In an inch design its answers are in
  inches.
- Joints with limits, configurations, 3D sketches, animations, display settings, drawings with every size a
  workshop needs, and pictures cut open.
- A hole that is not on the face it was asked on is refused; answers say which face, from where to where.
- "Make the holes fit M5" makes them fit M5.
- Claude's Hole goes through every shown body in its way, like the Hole dialog.
- When Claude rebuilds a part beside the original, a hole made too early is refused; it was drilled into the original.
- STL files with round parts come back as true cylinders and holes, equal domes as one dome and a pattern.

## 0.1.0-beta.4.5.3

**The big bug hunt, and a steady Quest.** Every part of the program was tried out, by hand and by
test, to break it: more than 250 bugs were found and fixed. All in Fission 180's own files. On the
Quest, install this `.apk` from this page by hand, once: from this version on, the app tells you
itself when a newer one is out.

### The ten that matter most

- **Your parts no longer disappear after Ctrl+Z** of a sketch edit.
- **Saving never replaces a good design with a broken one**, also when the disk is full or the
  network drive goes away; a window says so when a design was not saved.
- **On the Quest the laser works again after an extrude**: planes and faces can be picked, and
  sketching on a part's top draws what you see. One press of A opens the menu, one press closes it.
- **Drawing and typing sizes is much harder to break:** fast typing, formulas, fractions, units,
  minus signs, Undo half way, double-clicks and wrong text all do what they say, or say why not.
- **Sketches on moved or turned parts open on the part**, not back at the origin.
- **Later steps keep the right edges and faces** when an early step is changed, taken away or
  switched off.
- **Press Pull is right on chamfered and slanted parts**, and says where it has to stop.
- **Drawing across a sketch area you have extruded** no longer makes parts of the solid vanish.
- **Parts with hundreds of rounded edges or thousands of faces** no longer freeze the program.
- **An AI app that builds in Fission** gets clear answers, and what it builds holds together.

### Added

- **The Quest app tells you when a new version is out.** When Fission 180 starts (and when you
  choose Check for Updates) it looks for a newer version; if there is one, a box in VR says so, with
  **Update now** and **Later**. Update now has the headset's browser download the new app: open the
  download and it installs over the old one, keeping your designs and settings. Later stops asking
  until an even newer version comes out.
- **Undo goes back 100 steps** (it was 20).
- **MESH > MODIFY > Scale Mesh.**
- **Move and Copy distances are parameters**, and take formulas, like every other size.
- **Sketch Offset works on splines and ellipses**, alone or joined to lines and arcs.
- **Sweep and Pipe follow a path round sharp corners** with one click, with clean mitred corners.

### Quest and VR

- The radial menu has no solid rectangle behind it, never piles up, and clicking beside it closes it.
- Sketching is steady: the laser stays still while your hand is still, and a point that snapped stays
  snapped while your hand shakes a little.
- The laser snaps to the grid lines you see (finer as you zoom in), shapes get exactly the size the
  grid shows, and small circles no longer vanish.
- Create Sketch's plane squares, joint and surface arrows and right-angle marks have a size you can
  see and hit, also with a big part round them.
- The laser no longer stops at empty, invisible parts of a panel, and recovers by itself after an error.
- Snapping keeps working after you type a size on the number pad; a typed value counts when you
  press OK; Next goes round a dialog's values.
- Animation callouts have the right size in the headset, and face you.
- B closes an open menu and windows such as Properties; Fit and Find in Window bring the design in
  front of you; small faces can be picked at true size; renaming in the browser keeps the name.

### Sketch

- Selecting everything and pressing Delete no longer closes the program. Undo or Redo in the middle
  of a shape no longer breaks the sketch. Ctrl+S keeps you in the sketch.
- `2 in`, `20,5`, `1 1/2`, `5' 6"`, 1/8" and signs pasted from web pages are understood, whether you
  end them with Enter, Tab or a click in the view. A value that makes no sense (`1e999`, `10/0`,
  `5 kg`) is refused in words and the shape stays; so is `1,000`, which could mean 1000 or 1.
- A formula or a name typed while drawing is no longer lost when the mouse moves, also for angles, a
  polygon's Sides and a conic's Rho. Enter counts while the design is still being computed, and a size
  typed right after a click goes to the size you are dragging.
- A formula no longer turns a line that runs left or down to the other side.
- What would move a fixed curve (a changed parameter too), or shrink a line to nothing, is refused and
  names it. Symmetry no longer leaves a broken sketch.
- A corner clicked on a grid crossing is exactly on it.
- Trim, Break and Extend find curves that end on another curve, work on circles at every angle, keep
  the shape of conics, splines and ellipses, and keep formulas and diameters.
- Chamfer moves nothing else; polygons keep equal sides; mirrored slots and ellipses are held; Offset
  takes a negative distance.
- An outline that misses closing by a hair counts as closed. If an outline is open, red rings show
  where, it can still be seen after Finish Sketch, and Extrude, Revolve and Press Pull tell you.
- Touching circles and splines that cross themselves give the right areas.
- The first dimension on a part's sketch no longer shrinks the whole part. New sketches on a face
  open the right way up. A circle clicked onto a line stays where you clicked it.
- 3D Sketch and Undo work together; Look At works on sketches; Esc and Enter really end Project; a
  second click on a circle's centre no longer makes a circle of no size.
- Sketches you draw again keep their extrudes.
- After your first sketch, what you drew is in view when Extrude opens. FreeCAD's empty "Sketch Edit"
  box no longer sits under the Sketch Palette, and Tangent Handle works at a spline's end.

### Features

- **Extrude and Revolve:** a sketch with overlapping or touching shapes is taken whole; editing one
  that uses a formula keeps its size and side; Two Sides takes a negative distance.
- **Sweep, Pipe and Loft** refuse what would make a broken body and say why (a bend tighter than the
  profile, profiles out of order), work with loose lines in the sketch, and keep to the area you
  picked, also when you draw more in that sketch later. If you make the path too tight later, the
  step turns yellow in the timeline and says how tight the bend is.
- **After New Component**, Extrude, Revolve, Sweep, Loft, Pipe and Rib take a sketch that is in view,
  whichever component it is in, instead of saying there is none.
- **Combine** keeps up with its tool bodies, and Combine and Extrude check their own result.
- **Hole:** tapped holes keep their countersink and counterbore when a design is opened again; editing
  a hole no longer moves it by a rounding; Taper Tapped through the part works for every size, and
  sizes that do not go together say why.
- **Shell:** no more crash on half-round shapes, none of the inside left without saying so, sharp
  outside walls on tapered boxes and cones, and the thickest wall found several times faster.
- **Fillet and Chamfer** work at a modeled thread's rim and run-out, and on patterns of them. In every
  dialog, a second Enter while the first is still being worked on no longer causes an error.
- **Loft and Sweep: a click inside a thin profile takes the profile.** Its outline beside the click
  was taken as a rail or a path before. On a slow computer that also happened with thick ones (and
  with an axis in Revolve).
- **Fillet and Chamfer** opened from the timeline close with one Esc, wherever the keyboard is; and
  any step opened from there takes a typed size and Enter at once, without a click in the view first.
- **A part from another program stays where it is** at its first Press Pull, Delete Face or other
  edit: one that stood away from the origin jumped to it.
- **Offset Face, Press Pull, Move, Replace Face, Split Face, Delete Face:** faces stretch their
  neighbours to meet them like Fusion; pockets, bosses and holes can be moved, tilted and pushed past
  their chamfers; Move takes the faces of an imported part.
- **Patterns and Mirror** follow their parameters both ways, work with planes, edges and paths of
  other components, and no longer move the part at a quantity of 1. A fillet, sketch or axis on a
  copy stays with that copy, and says so when you ask for fewer copies; a distance or quantity that
  becomes 0 names the parameter that did it.
- **Planes and axes** stay on their part when you move or turn it.
- **Sheet metal, plastic and surfaces:** right flat patterns with Tangent reliefs, Overlap corners and
  a corner gap of 0; Rest, Lip and Snap Fit stay where they belong or say why not; Extend, Ruled and
  Thicken make clean corners. Changing a part with four flanges is clearly quicker.
- **Designs made in FreeCAD:** the straight edge of a round part cut in half can be seen, picked,
  measured and joined to.

### Timeline, parameters, assemblies

- **A step behind a thread, coil, loft or sweep stays on its edge or face** when you change an
  earlier sketch: a chamfer could jump to another edge, and a sketch to another face, without a word.
- **What you extruded from a face of another part keeps that face** when that part is changed.
- **Joints and Align take the dot that is lit**, also in a drilled hole seen at a slant: a click could
  land on the edge next to it, and the part then moved a few mm when a limit was set.
- A joint limit ticked while Preview Motion plays starts where the part stands, not where the preview
  has it.
- **A quick click on OK right after a dialog opens is the dialog's**; on a busy computer it went
  through to the 3D view behind it.
- Ctrl+Z of a joint or a step no longer rebuilds parts it has nothing to do with.
- Rolled back, a new sketch or feature goes in at the marker. Deleting several things is one Undo
  step. Undo after an edit that broke later steps brings them all back.
- A step that lost its face, no longer touches the part or could not be built is marked and says why.
- A size is never rounded to the digits shown; a size typed in another unit is kept exactly; Change
  Parameters, and every other dialog, keeps open on a wrong value; deleting a step no longer breaks
  what was worked out from it.
- A size that measures to the left or down shows as 33 mm, not -33 mm, in Change Parameters; a new
  value no longer flips the shape over, and formulas use its real size. `2*(3 + 4) mm` works.
- Change a part's size and whatever is jointed to it goes along. Break Link keeps joints and sketches;
  Get Latest brings in new bodies and takes away deleted ones; copies of a component are changed
  together, also when you sketch on a copy.
- A linkage driven or dragged too far stops at the last place it can reach instead of flipping over; a
  joint's limits also stop the joint that drives it through a motion link.
- Remove takes away only what you selected. New Component ends with Enter and Esc from the 3D view.

### Files, drawings, looks

- Closing a design never writes over somebody else's work; Save As keeps inserted designs; a damaged
  design is said to be damaged; exports are written whole or not at all; opening shows the design you
  asked for, not one whose name begins the same. The backup kept beside a design is always the newest
  one, also after quick saves to a USB stick.
- **Windows:** no more black windows flashing up; a virus scanner or a sync app no longer makes a save,
  export or update fail; version history works with accents in names.
- **Drawings:** dimensions, centre marks and ordinates keep measuring their own edge; deleting what had
  a dimension hides it, and Undo brings it back; Break View keeps its notes; DXF shows angles,
  diameters and accents right.
- **Painted faces keep their colour** when you drill, cut, resize, copy or split the part; decals on
  round parts have no stray stripe; Section Analysis is right on moved components.
- **Measure** is exact on cones and drill tips; Draft Analysis no longer calls the asked angle too
  little. Publish Video and Animation keep parts where you put them.
  Animation callouts keep their size when you zoom.

### Mesh, Simulation, Manufacture

- **Mesh:** 3MF, OBJ and broken STL files come in complete; Repair keeps small parts; Convert Mesh
  makes good solids of files with several parts; a million triangles are 3 to 12 times faster.
- **Simulation:** a body pulled off its contact, tipping over, held by nothing or loaded with
  impossible numbers gets the real reason instead of a wrong picture or an endless solve; Bearing
  Load at an angle has the right strength.
- **Manufacture:** no rapid move into material above a low hole; a 2D chamfer has the width you asked
  for; Simulate always shows the newest toolpath and says when it cut into the part; tool changes stop
  the machine in Grbl and Marlin programs; impossible numbers get a plain reason.

### For AI apps

- Nothing waits for an answer that may never come: writing over a file has to be said (overwrite:
  true), other questions count as "no" after 5 minutes, and a long save gets its real answer.
- Extrude joins and cuts the bodies it really reaches; the Front plane's direction is told right (+Y);
  Offset's + always means outside; `get_sketch`'s curve numbers are taken by every tool.
- A size given as a parameter follows it, also after saving; sketches keep their shape when a dimension
  changes; parts get the names the AI gives; a call that makes no sense says what to give instead.
- `check_design` warns of a hole or cut that ends up closed inside the part; the list of bodies
  leaves out copies made after the history marker, and "roll to end" always goes to the end.
- Much faster in designs with gears and other free-form parts.

### Please tell us

- **The Quest laser that went straight through everything**: several causes were found and fixed, but
  none on a real headset. If you ever see it again, a message (under the right controller, and on the
  ≡ menu's Messages page) says why: a photo of it shows us the cause.

## 0.1.0-beta.4.5.2

**A patch with the rest of the bug hunt: the fixes that were not ready for 4.5.1, two problems
Luca found in it, and a freeze while saving.** All in Fission 180's own files.

### Fixed (reported in 4.5.1)

- **Fillet's Asymmetric round goes as far as the part allows** on a tapered extrude's top edges
  (it stopped at the first millimetre: the tapered walls were not seen as flat).
- **3D sketches snap again on another plane.** Drawing a 3D line on a plane other than the
  sketch's own, the cursor finds the sketch's points and curves (the middle of a projected circle).

### Fixed

- **A rare freeze:** FreeCAD could stop answering for good right after a save, when a background
  look at your design files and a new window part met at the wrong moment. It cannot happen now.
- **Undo is fast again** after every command (Ctrl+Z and Ctrl+Y rebuilt the whole design, because
  the kept dimension names counted as a change); no undo step is left open by a command that
  changed nothing, and holding a tool's key opens the tool once.
- **Delete Face** on a pocket's floor opens the pocket through, as in Fusion; on a box's top face it
  is refused as before instead of cutting through the part.
- **Tapered and lofted walls** count as flat (or straight) in every tool that needs a flat face or a
  straight edge.
- **Extrude** keeps its profile when more is drawn in its sketch; an edit that needs another kind
  of extrude is made and the later steps follow; whole sketches that touch build their areas.
- **Edited Box, Cylinder, Pipe...:** Bodies to Cut lists every body it was saved with.
- **Joints:** a click inside a hole takes that hole, not the part seen through it.
- **Sketch:** splines can be extended and filleted, keep their handles, show a curvature comb and
  close smoothly; copies of a slot in a pattern stay fully constrained; included work points and
  axes follow when moved; Include 3D Geometry keeps running after a pick in the sketch plane; a
  sketch edited from the timeline shows the design as it was there.
- **Timeline:** suppressed parts' copies are emptied; a Hardware part's two steps stay together.
- **Exports** are written whole or not at all; hidden bodies stay out; STL, OBJ and 3MF open as
  designs. **Publish Video** survives a closed design, a tab switch, a full disk and Cancel.
- **Lip, Boss and Snap Fit:** a value past what fits stops at the largest that fits.
- **Drawings:** a complex section computes as soon as it is made; centre lines follow their edges;
  exact detail circles and layers in DXF; the AI can add an auxiliary view.
- **Manufacture:** Face covers the whole stock top; no straight cut down through a wall's edge in
  Parallel; round stock is sized from the exact surface; two cutters with one tool number are
  refused at Post Process; NC Program's OK leaves no undo step open.
- **Mesh:** Remesh keeps shape and volume; Make Closed closes scans; Convert Mesh keeps the
  cylinders and cones of a noisy turned scan.
- **Assemblies:** Interference and Center of Mass follow a moved component; Align works in a moved
  subassembly; a copy shows its original's colour.
- **Inch designs:** every decimal is kept, one Enter after a fraction finishes the command.
- The AI's steps on the Front plane grow away from the viewer, as the dialogs do; the AI names
  bodies as the window does.

### Added

- **Dimension names that stay:** every step size has a d-name of its own, model parameters can be
  renamed in Change Parameters, and Trim and Break keep formulas safe.
- **Manufacture:** NC Programs (the operations of several setups in one program); Tool Library
  rename, delete, import and export.
- **Simulation:** Contact Pressure results and Offset Bonded across a gap; report pictures for
  every load case.
- **Fillet:** a full round (a band rounded at half its width along both edges).
- **Materials:** thermal values, and your own material edited in place.
- **Press Pull:** the first exact preview of a part with 100 rounded holes in 1.4 s (was 2.2 s).

## 0.1.0-beta.4.5.1

**A big patch: about 130 fixes and additions, all in Fission 180's own files.** It started from
four problems Luca reported (an Extrude taper preview leaning the wrong way, Draft refusing the
XY plane, previews overshooting past their limit, and 3D sketches that could not include faces
outside their plane) and grew into a bug hunt through every workspace.

### Fixed (the four reported)

- **Extrude's taper preview leans the way the result does.** While you drag the taper angle the
  live picture now matches the finished part, also for holes (a positive taper grows the outside
  and shrinks the holes, as in Fusion) and for two touching sketches extruded together.
- **Draft takes the XY, XZ or YZ plane as its fixed plane**, not only a face.
- **Live previews stop at the limit.** Dragging a Fillet, Chamfer, Taper or Press Pull past what
  the part allows no longer shows a wild overshoot: the picture stops where the part can follow,
  and hides where it cannot be drawn exactly (the exact preview appears when you pause).
- **3D sketches: Include 3D Geometry** brings in edges and faces outside the sketch's plane, so
  you can connect two faces in one sketch.

### Added

- **Selection Sets:** right-click > Create Selection Set; click the set in the browser to select
  the same things again, even after later changes.
- **Inserted designs stay linked** like Fusion's external components: an "out of date" mark, Get
  Latest, Open, and edits refused with the reason.
- **Sketch:** tangent handles on fit-point splines; Trim and Break on splines and ellipses; sketch
  dimension names (d6) in any formula; a mirrored component is a component of its own.
- **Joints:** offsets, limits and Motion Link values can be parameters; Motion Study can save an
  MP4 video; a part inside a pasted copy of a subassembly can be jointed on its own.
- **Simulation:** several load cases in one study, each with its own gravity; Penetration Type for
  contacts; one report for every load case.
- **Convert Mesh:** true round faces (cylinders, cones, spheres, tori), and a new Organic method
  for free-form scans; only an area that cannot be fitted stays as triangles.
- **Manufacture:** round stock along X or Y, and a Fixed size tube stock.
- **Sheet metal and plastic:** reliefs in the folded corners, Corner Closure from your rule,
  contour flange narrower than its edge, edge flange as a New Body, flat pattern to STEP, Rib and
  Web draft angle and base fillet.
- **Appearances:** replace a look everywhere at once, Remove Appearance Override, a material copy
  with its own stiffness and strength.
- **Drawings:** Hole Table, revision markers and clouds, title block layouts.
- **Animation:** playback speed (quarter to double), callouts with a leader line.
- **Delete Face** heals more: one round of a part rounded all round, a dome's top, a slot's end.
- **Inch designs:** type "1 1/2", "3/4 in" or "1 3/8 in"; mesh export starts in the design's unit.
- **Look At** works with nothing selected: click it, then a face.

### Fixed

- **Manufacture: Bore and Circular no longer move at rapid speed into the stock above the hole**
  (they feed in at cutting speed). Bore and Circular toolpaths saved before show as out of date:
  regenerate them before posting.
- **Later steps keep their faces and edges after a big early edit.** When Fission 180 cannot tell
  for sure which face it was, the step turns red and asks you to pick it again instead of
  guessing; edges projected into a sketch follow the part.
- **No more hidden broken edges after face tidy-ups**, which could make later steps fail for no
  visible reason. The Tesla Turbine's inlet round builds, faster.
- **Modeled threads** (Thread tool) have one face per flank and root, as in Fusion.
- **The 3D view no longer gets stuck** when a message pops up during a drag; each design tab keeps
  its own selection; the Layout Grid shows at once on a reopened design.
- **Opening a sketch just to look at it** no longer asks you to save.
- **The same design open in two windows** asks first instead of letting them overwrite each other.
- **Mesh:** true volumes far from the origin, Smooth keeps the size, Reduce twice as fast, Plane Cut
  through the middle closes.
- **Shell:** Sharp corners on outside walls over rounded edges; walls just thinner than the rounds.
- **Drawings:** DXF no longer draws edges twice; section and detail letters unique across sheets;
  an empty section or detail is refused with the reason.
- **The AI** cuts into the part the shape is in, names the operation it chose (and the component,
  when it cut another component's part), stays in its own component afterwards, and no longer
  wraps a component in another one.
- **Hardware:** suppressing a Hardware step removes the screws in all its holes.
- **Revolve and Pipe:** letting go of a blue arrow over the part no longer sometimes picks the
  face under the mouse when the preview took a moment to update.
- **Motion Link and Motion Study:** a value typed for a sliding joint is kept when you press OK
  straight away (its box had slipped out of the dialog's layout).
- **The Appearance dialog opens in about a second** the first time (it took about 25 seconds while
  it drew the pattern swatches).
- **The browser's Origin** stays at the top after the last root body moves into a component.
- Many more small fixes; the details are in docs/fission180/parity and known-issues.md.

### Changed

- **Rib and Web take a plastic rule's draft angle** by default (untick to choose your own).
- **Corner Closure's relief sits where Fusion puts it** (on the crossing of the bend lines), so
  a round or square corner relief now takes a little more material than before.

## 0.1.0-beta.4.5.0

**A full build: VR comes to Fission 180, as a beta.** VR used to be a test version of its own (the
Experimental: VR update line, 0.1.0-beta.4.3.2.vr.1 to .vr.4). It is now in every Fission 180, so the
program itself changed: **Update now** downloads and runs the full installer (on Linux, the new
AppImage), not the small update.

### Added

- **VR (beta).** UTILITIES > UTILITY > **VR (beta)**, or the View workspace's VR button, shows your
  design in a VR headset at true size, with the laser as your mouse and the ribbon's menus on the
  left controller (everything in the VR line's notes below, 0.1.0-beta.4.3.2.vr.1 to .vr.4). It is a
  beta: tested with a Meta Quest 3 through Virtual Desktop on Windows only; SteamVR, Quest Link and
  Windows Mixed Reality are not tested yet, and on Linux it needs an X11 desktop (not Wayland). The
  first time you start it, a short box says so; **Start VR** starts it. How to try it:
  docs/fission180/vr-view.md.

### Changed

- **One update line again.** The Experimental: VR line has ended, and Preferences > General > Updates
  no longer shows "Updates from". **If you have a VR version (0.1.0-beta.4.3.2.vr.x)**, it does not
  find this release by itself: choose Preferences > General > Updates > **Updates from: Fission 180**,
  OK, then **Update now**. From then on you get the normal updates.

### Fixed

- **A sketch fillet keeps a line's own horizontal or vertical distance the right way round** in
  FreeCAD's own part of the fillet too (0.1.0-beta.4.4.2 fixed Fission's part), so the shape never
  turns over.
- **Sketch Fillet and Chamfer round either corner of a "D"** (a line and an arc that start and end
  at the same two points), in either order, by clicks or by the AI; the second corner was refused,
  and a click on a D's bottom corner chamfered the top one. Also: a fillet at one tip of a lens of
  two equal arcs no longer lands on the other tip, a clockwise (mirrored or imported) arc can be
  filleted, and clicking a D's second corner no longer drops the first.
- **A sketch corner tied to something keeps that tie when it is filleted or chamfered** (a corner
  on the origin, on another line, level with or mirrored about a point), so the shape stays fixed
  where it was; a Distance and angle chamfer keeps its angle when the line's other end is cut too.
- **Mirror onto curves that are already there ties them.** No copy is made, as in 0.1.0-beta.4.4.2,
  and now the two sides are tied symmetric, so dragging one side moves the other (before, nothing
  tied them); the note says what was tied.
- **Trim of an edge with a second line lying on it keeps that line on the edge** (it could swing
  off it).
- **Rounds just past the edge of a ledge build.** Rounding the foot of a block standing near the
  rim of a cylinder, sizes a hair wider than the ledge were refused as "too big" with a limit
  smaller than sizes that did build, and after one such refusal every size up to 4 mm was refused.
  Every size builds now, and one refusal never makes later sizes fail. In the Fillet and Chamfer
  dialog a number typed bigger than a refused one is tried instead of held at the old limit; if
  it does not fit either, the sizes between are tried a few at a time and the largest that built
  is held (the note says "about" when the search stopped early, so a slow part never keeps you
  waiting).
- **Asymmetric fillets next to a Constant set build** at every Constant radius (some sizes between
  the two distances were refused with a wrong "largest that fits").
- **Both ends of a modeled thread can be filleted or chamfered** (after one end was chamfered, the
  other was refused at every size).
- **No "use a smaller size" when nothing smaller fits.** When no size fits at all, the red message,
  the greyed OK's tooltip and the AI's answer say so, and why when it is known.
- **No more mix-ups after a panel closes.** Now and then Fission 180 took a newly opened window for
  a piece of a panel that had already closed (Qt's Python layer kept a stale handle to it), which
  showed as "pop-up" warnings in the Report view and, rarely, a step that did not finish. Fission
  180 now lets go of those pieces as soon as it has used them.
- **A Shell wall too thick for the part is refused with the largest that fits**, and nothing
  changes. The AI's shell answered "Done" and left a broken solid for a wall thicker than an open
  box; on round parts a wall thicker than the radius was built inside out (a cup's 30 mm wall was
  held at 19.99 mm; the real limit is 9.99 mm).
- **A Shell wall exactly as thick as the part's rounds no longer freezes Fission 180.** For example
  3 mm inside a box whose top edges have 3 mm rounds (with Tangent Chain off, or through the AI):
  the geometry kernel froze on it, and a hair off that size it could crash. It is now refused at
  once with the reason and a size that works.
- **A value typed quickly after a too-big one is no longer lost in Extrude, Shell, Draft, the
  primitives, Gear and Pipe.** Typing a value that does not fit (a taper, a wall, a torus or hole
  size) and then, within a moment, the next one left the first one red and "too big", and OK did
  nothing. Each value typed is now held at the largest that fits, a blue note names it, and OK
  makes what the boxes show, as in Fillet and Chamfer. When no value can fit at all, OK is greyed
  and its tooltip says why; typing anything turns it back on.
- **A corner under the Sketch Fillet or Chamfer arrow can be clicked.** On a small shape the blue
  arrow lay over the next corner, and clicking that corner grabbed the arrow instead; the corner
  now wins, and the arrow is still grabbed anywhere else along it.

## 0.1.0-beta.4.4.2

### Added

- **Fillets that run off a ledge are built, trimmed flush.** A round wider than the face it
  lands on (the bottom edges of a prism standing near the rim of a cylinder) used to be refused
  as "too big". It is now built and cut flush by the wall it runs into, corners included, as
  Fusion does; chamfers too. A size is only refused when even the trimmed round cannot be made.
- **Variable radius on any number of edges.** A Variable set can hold several edges. Edges that
  join end to end are one run: Start Radius at one end, End Radius at the other, one radius at
  every corner so the round never steps; radius points can go on any edge.
- **Asymmetric fillets.** Radius Type has Asymmetric: Distance 1 and Distance 2 (how far the
  round runs onto each face) and Flip. It works on outside edges and inside corners, with
  Tangent Chain, in loops, at corners where three edges meet and next to Constant sets; equal
  distances give exactly the normal round. Where three Asymmetric rounds meet they cross in
  creases (Fusion's smooth "setback" corner patch is not there yet). The AI's asymmetric fillet
  needs both distances (it used to take 1 for a missing one).

### Fixed

- **Fillet and Chamfer make the size the box shows.** When a size was held at the largest that
  fits, OK could still refuse with an old "too big" message, or make the old size; a size typed
  next to an arrow was lost when OK was clicked. The message now always names the size in the
  box, OK makes that size, and if the very last build fails at the limit the size steps down
  instead of being refused. The same for Chamfer (all three types) and Press Pull.
- **A size typed quickly after a too-big one is no longer lost.** Typing a size that does not fit
  and then, within a moment, the next size (Two Distances, Distance and Angle, Asymmetric,
  Variable, two sets) left the first one red and "too big" and OK did nothing. Each size typed is
  now held at the largest that fits, a blue note names it, and OK makes what the boxes show. When
  no size can fit at all, OK is greyed and its tooltip says why; typing anything turns it back on.
- **Edges that meet at a corner are previewed and checked together.** Two edges that each took a
  round alone but not together were previewed one by one (each cut flat at the corner) and then
  refused; the preview now builds them in one piece as OK does, and the message says they meet at
  a corner.
- **A fillet or chamfer never cuts into the part away from its edges.** A Variable fillet larger
  than the face it runs along cut a piece out of the part's far side (the bottom of a plate) and
  was still built, and the dialog offered a limit that was too big (10 mm on a 5 mm plate). Such a
  result is now refused like any size that is too big, and the largest size offered fits.
- **Sketch Trim on a line with another line lying on top of it.** Trim tied the new end to the
  hidden twin (a redundant constraint, more freedom, the twin left whole); now both are trimmed,
  the end is tied to the curve that really crosses there, and only with ties the sketch accepts.
  Trim keeps the line's own constraints in place instead of deleting and adding them again. The
  AI's trim does the same.
- **No more lines on top of lines.** Mirror no longer copies a curve onto one that is already
  there (it ties them as symmetric instead); a rectangle drawn on an existing edge, or a line drawn
  along one, uses that edge.
- **Sketch fillets and chamfers leave no construction lines** where a side was used up (a
  polyline's sides too, not only horizontal and vertical ones), and two fillets sharing a short
  side are exactly the size asked and meet (no 1 % smaller rounds, tiny leftover lines or
  slivers). A side stays as construction only when it still holds a real constraint, and the
  tool says which.
- **A fully dimensioned sketch filleted at several corners is no longer left redundant.** The
  radius drives; the dimensions it makes redundant become references (still shown with their
  value) and the tool and the AI name them. The AI's message for a broken sketch now says which
  constraints conflict or are redundant instead of always "conflicting".
- **A sketch fillet or chamfer no longer turns a shape over.** At the start of a line with a
  horizontal or vertical distance on it, the distance was turned round and the shape flipped.
- **A sketch fillet between a line and an arc keeps the line's dimensions**, and the AI's sketch
  fillet and chamfer round the corner asked for (not another place where the line crosses the
  arc's circle, or the other end of a "D").
- **AI tools work in an open sketch.** They were refused as "busy" whenever a sketch was open;
  now only a running tool or a command dialog makes Fission busy. Tools that change more than the
  sketch finish it first, as the Extrude and Save buttons do.
- **Edge questions no longer fail on a body with a point-like edge** ("undefined curve type": a
  revolve meeting its axis, a sphere's pole). The AI's edge queries and selectors, Measure and the
  fillet dialog skip such edges and say so.
- **The AI's sketch chamfer takes its angle in degrees**, as documented (45 was read as radians).
- **One constraint numbering on screen.** The sketch palette's note (redundant, conflicting,
  broken constraints, degrees of freedom left) counts from 0 like the AI's get_sketch; FreeCAD's
  own solver line, which counted from 1, is hidden while the palette is shown.

## 0.1.0-beta.4.4.1

### Fixed

- **Enter in Connect a cloud or NAS connects.** It pressed Browse... and opened a folder picker
  (on every computer).
- **Enter never throws away changes to an older version.** Closing an older version you had
  changed asked "Don't Save / Cancel", and Enter pressed Don't Save; it now presses Cancel.
- **Mesh Combine no longer leaves a body uncut now and then.** FreeCAD's mesh booleans can
  give a different answer for the same bodies; once in a while a Cut came back as the whole,
  uncut body. A result that looks as if nothing happened is now worked out a second way and
  kept only when both agree.

## 0.1.0-beta.4.4.0

**A full build after 0.1.0-beta.4.3.2.1.** The program itself was built again (a change to
FreeCAD's own code for cuts, Python's compiled files in the Linux AppImage, and a fixed copy of
pivy, the part through which Fission 180 talks to the 3D view), so it comes as a new installer:
Fission 180's **Update now** downloads and runs it (the AppImage: download the new one). Many of
the fixes below were found while bringing Fission 180 to phones and the Meta Quest.

### Fixed

- **Enter in the Save window saves.** On macOS and on Linux desktops that put Cancel first (GNOME),
  Enter pressed Cancel: the window closed and nothing was saved. The same went for Save As, Version
  Description, Move/Copy, the close question and Recover (where Enter pressed Delete). Enter now
  presses Save (Copy, Recover...) whatever order the desktop puts the buttons in.
- **A click in the View workspace no longer freezes Fission 180.** A click whose mouse slid a
  few pixels was taken for Fission 180's selection box, which looked through every face, edge and
  corner of the design (3 to 5 seconds on a big one) and then selected what it found. In View the
  mouse now only turns, pans and zooms: nothing is picked, lit up or searched.
- **Windows: the View workspace's menu and tooltips show.** View fills the screen, and Windows
  showed nothing over such a window: its workspace button seemed to do nothing. The full screen
  window now has a 1-pixel border, so its menu and tooltips appear.
- **Enter in the Save window saves your design.** It used to make a new folder instead.
- **Enter in the Data Panel's Move / Copy window moves or copies the design.** It used to ask
  for a new folder's name.
- **Closing a design (or quitting) while a sketch is open no longer writes a list of
  warnings.** Fission 180 tried to tidy up the sketch after FreeCAD had already deleted it; now it
  notices that the design is closing and leaves the sketch alone.
- **The browser gets its own width back when the Data Panel closes.** It stayed about twice as
  wide and the 3D view narrower, even for the next design; opening the panel again no longer
  squeezes the browser.
- **OK and Cancel of the panels inside a sketch are always in sight.** Text, Rectangular and
  Circular Pattern, Mirror, Offset, Move/Copy, Sketch Scale, Fillet, Chamfer, Project to Surface,
  Isoparametric Curve and Measure now keep their buttons above the panel's scroll area, like a
  command's dialog; on a small window they could end up below the visible part.
- **Preferences > Keyboard Shortcuts shows every command's name in full.** The names were cut
  ("2-Point ...") next to a mostly empty Key column.
- **The application menu (the three lines) has one File menu.** FreeCAD's own File menu was
  listed too, so "File" appeared twice. What only FreeCAD's had (Save a Copy, Revert, Print...)
  is still under FreeCAD Tools; keyboard shortcuts are unchanged.
- **Linux: the Open and Save windows show the whole size, type and date of each file**, with no
  white strip at the end of the column titles in the dark look.
- **A change made in Preferences is kept even if Fission 180 does not close normally** (a crash,
  a forced close, the computer switched off): the settings file is written when you press OK or
  Apply, as FreeCAD's own Preferences window does, instead of only when Fission 180 closes.
- **The right-click menu always shows in full.** Right-clicking near the bottom or side of the
  window moves it just enough to fit, as the sketch's right-click menu already did.
- **The cheat sheet window fits on small screens.** Its Close button could end up off the screen.
- **A problem report after a crash quotes that session's crash log**, and says plainly when the
  log is empty (Fission 180 froze and was closed, or was stopped from outside). It used to quote
  an older crash log that had nothing to do with the problem.
- **Command dialogs no longer stay in memory after you close them.** Every Extrude, Fillet,
  Hole, Pattern... dialog was kept, with its handles and preview, for the rest of the session
  (about half a megabyte each time); now almost all of it is given back when you press OK or
  Cancel.
- **The 3D view no longer loses a little memory at every look-up.** The copy of pivy the
  Windows and Linux builds took lost memory for good, and was slow, each time Fission 180 looked
  up a part of the 3D scene by name (in every view, while sketching). The builds now ship pivy
  with Fission 180's two fixes: nothing lost, and those look-ups about 26 times faster.

### Changed

- **Two smaller interface sizes, 50 % and 60 %** (Preferences > General > Interface size), for
  more room on a small or very sharp screen.

### Improved

- **Faster and lighter almost everywhere.** A review of the whole program found more than 150
  places that did the same work again and again, or kept things nobody needed any more; each fix
  was checked to give the same results as before. Some you may notice: Shell's and Press Pull's
  live picture is two to three times faster; the ribbon is built in about half the time and
  memory, and its timer rests while it is hidden; hovering over the design finds its browser row
  at once; the browser's background check takes under 1 ms instead of 14; panels that update
  while you drag (Sketch Scale, Pattern, Simulate...) no longer redraw themselves when nothing in
  their look changed; a closed design no longer leaves its grid, views and AI notes behind in
  memory, and the Data Panel keeps only its newest 400 pictures; Home's recovery banner watches
  its folder instead of reading it every 3 seconds.
- **Drawings' section views and every cut through a part are faster.** FreeCAD checked both
  whole shapes before every cut, only to print a warning (up to 2 seconds a cut on a big part);
  now it checks them only when the cut fails or its result is rejected, and the warning still
  says which shape is invalid.
- **Linux: Fission 180 starts 3 to 5 seconds faster.** The AppImage now carries Python's
  compiled files; before, it compiled about 770 of them again at every start.

## 0.1.0-beta.4.3.2.vr.4

**Experimental: VR**, a full build on top of 0.1.0-beta.4.3.2.vr.3.1: a keyboard in VR, Home and the
AI panel in VR, double-click, Esc and Shift on the controllers, the reasons behind a refused click,
and every fix of the main line's coming 0.1.0-beta.4.4.0. Many of them were found while bringing
Fission 180 to phones and the Meta Quest 3 on its own (an Android app, not part of this download).

### Added

- **A keyboard in VR.** A text box (a name, a search, SKETCH > Text, a parameter's name, the AI
  chat) brings a keyboard below your left controller; its keys type into the box as real key
  presses, so the box does what it always does with them. Numbers keep the number pad, which now
  also opens for a sketch dimension's value (and a sketch fillet's radius) and for Change
  Parameters' cells; the pad's **= abc** key hands its box to the keyboard, so a formula like
  width/2 can be typed. An API key box shows only its dots, as on the desktop, never the key.
- **Home in VR.** While the Home tab is in front, VR shows the Home page as a big screen in front
  of you (placed once, it never follows your head): New design, Open, search, and two trigger
  pulls on a design's tile open it; A on a tile opens its menu. When a design opens, the screen
  goes and the design shows. VR can now also start on Home. Back on the same design after a visit
  to Home, it is where you left it (its zoom and place kept).
- **The AI panel in VR.** ≡ > AI panel (or UTILITIES > AI) shows the AI panel beside your left
  controller, live: what the AI does appears in its Activity list within a second. Its X, or the
  same entry, closes it. A chat message is typed on the keyboard.
- **Double-click, Esc and Shift on the controllers.** Two quick trigger pulls are a double-click,
  on the design (change a dimension, select a whole chain of lines, end a line chain) and on a
  panel (a Home tile, the browser). **B tapped is Esc** (ends a tool, closes a value box or a
  menu; with an X, Y or ≡ panel open, B only backs out of that panel). **B held while you click is
  Shift**, and so is **holding the left trigger** while no left-hand panel is open: clicks add to
  the selection, and the right controller's display shows "+". Two quick presses of A are a right
  double-click. A click no longer waits 0.3 s before it counts.
- **VR tells you why.** What Fission says next to the mouse on the desktop (why a tool did not
  start, why a step cannot move there, the sketch tool's prompt) now shows on the message line on
  your right controller, refusals in orange; it fades after a few seconds, and ≡ > **Messages**
  lists the recent ones. While Fission saves a version or recomputes for a long time, VR shows
  "Saving a version of ..." / "Working ..." instead of a silently frozen picture. A selection box
  dragged with the laser is drawn in VR.
- **The navigation bar in VR.** ≡ > Navigation bar: display, grid, snaps: the desktop's navigation
  bar as a page (Snap to Grid, Incremental Move, Set Increments, Grid Settings, the visual styles,
  show or hide sketches and planes), greyed and ticked as on the desktop.

### Fixed

- **Enter in the Save window saves.** On macOS and on Linux desktops that put Cancel first (GNOME),
  Enter pressed Cancel: the window closed and nothing was saved. The same went for Save As, Version
  Description, Move/Copy, the close question and Recover (where Enter pressed Delete). Enter now
  presses Save (Copy, Recover...) whatever order the desktop puts the buttons in.
- **Quitting Fission 180 while VR runs no longer crashes and freezes it.** Nothing stopped VR when
  Fission closed, so its drawing was torn down after the rest of the program and Fission often
  crashed on the way out, then hung in its own crash report. VR now stops first.
- **Closing a design while VR shows it is safe.** VR lets go of the design before FreeCAD takes it
  apart (it held on to it a moment too long), and while Fission saves the automatic version on
  close, VR says "Saving a version of ..." instead of a frozen picture.
- **A lit A, B, X, Y or menu button keeps its letter readable** (it was covered by the glow).
- **A click in the View workspace no longer freezes Fission 180.** A click whose mouse slid a
  few pixels was taken for Fission 180's selection box, which looked through every face, edge and
  corner of the design (3 to 5 seconds on a big one) and then selected what it found. In View the
  mouse now only turns, pans and zooms: nothing is picked, lit up or searched.
- **Windows: the View workspace's menu and tooltips show.** View fills the screen, and Windows
  showed nothing over such a window: its workspace button seemed to do nothing. The full screen
  window now has a 1-pixel border, so its menu and tooltips appear.
- **Enter in the Save window saves your design.** It used to make a new folder instead.
- **Enter in the Data Panel's Move / Copy window moves or copies the design.** It used to ask
  for a new folder's name.
- **Closing a design (or quitting) while a sketch is open no longer writes a list of
  warnings.** Fission 180 tried to tidy up the sketch after FreeCAD had already deleted it; now it
  notices that the design is closing and leaves the sketch alone.
- **The browser gets its own width back when the Data Panel closes.** It stayed about twice as
  wide and the 3D view narrower, even for the next design; opening the panel again no longer
  squeezes the browser.
- **OK and Cancel of the panels inside a sketch are always in sight.** Text, Rectangular and
  Circular Pattern, Mirror, Offset, Move/Copy, Sketch Scale, Fillet, Chamfer, Project to Surface,
  Isoparametric Curve and Measure now keep their buttons above the panel's scroll area, like a
  command's dialog; on a small window they could end up below the visible part.
- **Preferences > Keyboard Shortcuts shows every command's name in full.** The names were cut
  ("2-Point ...") next to a mostly empty Key column.
- **The application menu (the three lines) has one File menu.** FreeCAD's own File menu was
  listed too, so "File" appeared twice. What only FreeCAD's had (Save a Copy, Revert, Print...)
  is still under FreeCAD Tools; keyboard shortcuts are unchanged.
- **Linux: the Open and Save windows show the whole size, type and date of each file**, with no
  white strip at the end of the column titles in the dark look.
- **A change made in Preferences is kept even if Fission 180 does not close normally** (a crash,
  a forced close, the computer switched off): the settings file is written when you press OK or
  Apply, as FreeCAD's own Preferences window does, instead of only when Fission 180 closes.
- **The right-click menu always shows in full.** Right-clicking near the bottom or side of the
  window moves it just enough to fit, as the sketch's right-click menu already did.
- **The cheat sheet window fits on small screens.** Its Close button could end up off the screen.
- **A problem report after a crash quotes that session's crash log**, and says plainly when the
  log is empty (Fission 180 froze and was closed, or was stopped from outside). It used to quote
  an older crash log that had nothing to do with the problem.
- **Command dialogs no longer stay in memory after you close them.** Every Extrude, Fillet,
  Hole, Pattern... dialog was kept, with its handles and preview, for the rest of the session
  (about half a megabyte each time); now almost all of it is given back when you press OK or
  Cancel.
- **The 3D view no longer loses a little memory at every look-up.** The copy of pivy the
  Windows and Linux builds took lost memory for good, and was slow, each time Fission 180 looked
  up a part of the 3D scene by name (in every view, while sketching). The builds now ship pivy
  with Fission 180's two fixes: nothing lost, and those look-ups about 26 times faster.

### Changed

- **Two smaller interface sizes, 50 % and 60 %** (Preferences > General > Interface size), for
  more room on a small or very sharp screen.

### Improved

- **VR draws less while it waits.** The panels rest while the X panel is closed, and VR keeps
  FreeCAD's own wrappers of the design instead of making new ones for every picture.
- **Faster and lighter almost everywhere.** A review of the whole program found more than 150
  places that did the same work again and again, or kept things nobody needed any more; each fix
  was checked to give the same results as before. Some you may notice: Shell's and Press Pull's
  live picture is two to three times faster; the ribbon is built in about half the time and
  memory, and its timer rests while it is hidden; hovering over the design finds its browser row
  at once; the browser's background check takes under 1 ms instead of 14; panels that update
  while you drag (Sketch Scale, Pattern, Simulate...) no longer redraw themselves when nothing in
  their look changed; a closed design no longer leaves its grid, views and AI notes behind in
  memory, and the Data Panel keeps only its newest 400 pictures; Home's recovery banner watches
  its folder instead of reading it every 3 seconds.
- **Drawings' section views and every cut through a part are faster.** FreeCAD checked both
  whole shapes before every cut, only to print a warning (up to 2 seconds a cut on a big part);
  now it checks them only when the cut fails or its result is rejected, and the warning still
  says which shape is invalid.
- **Linux: Fission 180 starts 3 to 5 seconds faster.** The AppImage now carries Python's
  compiled files; before, it compiled about 770 of them again at every start.

## 0.1.0-beta.4.3.2.vr.3.1

**Experimental: VR**, a quick update on top of 0.1.0-beta.4.3.2.vr.3: Extrude no longer freezes on
a detailed body, the controllers sit where the real ones are, A is the right click and the
toolbar's tools can be pinned and unpinned in VR, better crash reports.

### Fixed

- **Extrude no longer freezes on a detailed body.** Extruding the top face of a body with
  hundreds of faces (a turntable platter with angle marks and engraved letters) froze Fission 180
  for minutes before anything happened. The checks that decide whether the extrusion joins the
  body or starts a new one tested thousands of points one by one. They now skip every point
  whose answer is already clear, and each check has a limit, so Extrude can no longer hang there.
  On that platter the checks take 3 seconds instead of several minutes.
- **The VR controllers sit where your real ones are.** Through Virtual Desktop they were drawn
  about 2 cm down the handle from the real controllers. They are moved up by that much now, with
  the laser and the panels on the left controller. If they still sit off yours: ≡ > VR >
  **Controller position** moves them half a centimetre a press (Lower / Higher, Back / Forward).
- **Opening a saved design with a section drawing no longer marks it as changed.** Fission 180
  compared the section's hatch colour too finely: the colour read back from the file looked
  different, was set again, and closing then asked to save a design nobody had changed.
- **A problem report after a crash quotes that session's crash log**, and says plainly when it is
  empty (the program froze and was closed, or was stopped from outside). It used to quote an
  older, unrelated crash log instead.

### Changed

- **A is the right click in VR** (it was B): on the design it opens the right-click menu, on a
  panel it right-clicks. B does nothing now.

### Added

- **Pin and unpin the toolbar's tools in VR.** In the Y toolbar, point at a tool (a big one, or
  any tool of a group you opened) and press **A**: a small menu offers **Pin to Toolbar** or
  **Unpin from Toolbar**, as the desktop's right-click does; pick it with the trigger. The desktop
  toolbar changes too. A again, the left trigger, or pointing away closes the menu.
- **A freeze while VR runs leaves a trace**: if VR stops responding for 30 seconds, Fission 180
  writes where every part of it was at that moment into the crash log, for the next problem
  report.

## 0.1.0-beta.4.3.2.vr.3

**Experimental: VR**, a full build (the VR module changed), after the headset test of
0.1.0-beta.4.3.2.vr.2.2.

### Added

- **Touch glow**: what your thumb or finger rests on (the trigger, the stick, A / B / X / Y)
  glows softly on the drawn controllers: the Quest controllers' touch sensors, read by the VR
  module.
- **Controller size** (≡ > VR, 100-130 %, 115 % unless you change it): Virtual Desktop reports
  the Quest 3 controllers' grip a little off, so at true size the drawn ones looked a bit small
  over the real ones.

### Changed

- **Smoothing is weight now** (≡ > VR > Smoothing, **Strong** by default): the controllers are
  drawn exactly where your hands are; the workspace follows a grab with weight and settles
  exactly where you put it; the laser has weight and trails slightly behind where you point.
  What lights up and what the trigger picks is the laser you see; whether a press is a click or a
  drag goes by your hand, so a quick point-and-click is still a click.
- **The scale on the right controller** faces you when you hold that controller the way you hold
  the left one to read its palette.
- **View shows only the bodies**: no 10 cm ruler there.

### Fixed

- **Sketch dimensions show their values in the headset** (they were drawn about 1000 times too
  small, so only their lines showed, like white rectangles), the right way round from either
  side, and the sketch's constraint icons sit beside their lines as on the desktop.

### Known problems

- With the browser open (X) while a value field is waiting for a number, the number pad covers
  the browser's lower left corner.
- Dragging the green-screen sliders can stutter a little while the key colour is near VR's own
  colours.
- The thumb rest has no glow of its own.
- A sketch tool's value boxes beside the shape (and Extrude's box by its arrow) are not drawn in
  VR: their value shows on the number pad's top line.
- Sketch constraint icons are about half the size of the handles in the headset.

## 0.1.0-beta.4.3.2.vr.2.2

**Experimental: VR**, a quick update on top of 0.1.0-beta.4.3.2.vr.2.1, after the first modelling
test in the headset.

### Added

- **Real Quest 3 controllers in VR**: the Touch Plus model (Meta's, from the WebXR Input Profiles
  project, MIT licence; 4,470 triangles each), so the stick, the buttons and their letters are
  exactly where your thumbs find them. The Fission logo replaces Meta's on the right one's system
  button. The trigger, grip and stick move with your fingers and what you press lights up. They
  follow the look: the real white controllers in Light, dark plastic in Dark, neon letters and
  edges in Neon Lights.
- **Smoothing** for the laser, the controllers and moving the world, so shaky hands don't
  shake the design. ≡ > VR: Off, Normal (the default) or Strong.
- **Skyboxes**: gradient, vaporwave, matrix (falling text) and geometric city, or none. ≡ > VR.
  They hide while a green-screen colour is on.
- **Green screen in any colour**: ≡ > VR has red, green and blue sliders (0-255, the same numbers
  as Virtual Desktop), presets, and Keying on/off. VR's own colours step away from the key colour,
  and a warning shows when the theme uses a colour close to it.
- **A Next key** on the number pad moves to the next value (a rectangle's second side after its
  first), like Tab on the desktop.

### Changed

- **Every toolbar tab's rings are the same size** as SOLID's.
- **The palette, the ≡ menu, dialogs and the number pad stay fixed to the left controller**; they
  no longer turn to face your head. Dialogs sit on its left side.
- **The number pad sits between the controller and the tool ring**, with + − × ÷ always shown,
  minus working as the first key (a negative number, to cut into a body) and Enter in place of =.
  Its keys are about 2.3 cm.
- **The scale (1:1, 2.4×) shows on the right controller**, like a small status display.
- **The floor grid shows only in the View workspace.**
- **The laser's dot is 60 % smaller.**
- **The left stick** shows a marker where it points, ignores small drift and never opens a group's
  drop-down (only the laser does); inside an open group it walks that group's tools.

### Fixed

- **Typing a sketch value on the pad**: several digits now go in (the pad used to start over after
  each one), and the shape stays where the laser left it while you type.
- **Drag arrows, Revolve's handles and Create Sketch's plane squares show in the headset** (they
  were drawn a thousand times too small, and behind the design) and the laser grabs them where
  they are drawn.
- **The face under the laser lights up**, not only its edges.
- **Sketch lines show in the headset** after a sketch is finished, not as a few scattered dots.
- **One trigger click picks a face in Extrude** (pulling the trigger jerked the laser a little,
  which turned the click into an empty selection box).

### Known problems

- Touched controls do not glow yet (it needs the controllers' touch sensors from the next full
  VR build); the thumb rest never glows.
- With the browser open (X) while a value field is waiting for a number, the number pad covers
  the browser's lower left corner.
- Dragging the green-screen sliders can stutter a little while the key colour is near VR's own
  colours.


## 0.1.0-beta.4.3.2.vr.2.1

**Experimental: VR**, a quick update on top of 0.1.0-beta.4.3.2.vr.2: the laser works more like the
mouse, and the palette backs out one step at a time.

### Fixed

- **Lines in a row**: drawing a chain of sketch lines with the laser joins each line to the last
  one, also when the desktop's 3D view looks somewhere else.
- **Select Other and the selection box** work from the laser (they used to look through the
  desktop's view a moment later).
- **Tool arrows** (Extrude, Fillet, Hole, Press Pull, Draft, Pattern) light up under the laser
  and are grabbed at the laser's size, however the desktop's view is zoomed.
- **The real mouse can't disturb a VR drag**: while the trigger or B is held, the mouse resting on
  the 3D view is ignored.
- **A trigger press in the 3D scene while a menu is open** only closes the menu (as with a mouse).
- **The left trigger backs out one step**: a fanned-out toolbar group folds back first, a second
  pull closes the palette.
- After a crash during VR, the file dialog setting VR changes comes back when Fission starts.

### Added

- **File** in the ≡ menu's quick access: the desktop's File menu, in VR.

## 0.1.0-beta.4.3.2.vr.2

**Experimental: VR.** The VR view becomes a way to *design* in VR, following Luca's drafts
(`docs/fission180/vr-ui-drafts/`). Start it from **UTILITIES > UTILITY > VR** or View's VR button;
it now stays on in every workspace. How to use it: `docs/fission180/vr-view.md`.

### Added

- **The laser is the mouse.** The right controller's laser works like the mouse on the desktop:
  hovering lights up faces, the **trigger** is the left mouse button (click, or hold and drag:
  select, place sketch points, drag Extrude's and Move's arrows), **B** is the right mouse button
  (the right-click menu), and the right thumbstick zooms the world about where the laser points.
- **Grips move the whole workspace.** One grip carries the world, both grips pulled apart or
  together zoom it about your hands and turn it; it snaps to exactly 1:1 near true size (with a
  short buzz). The scale label above the design always says the scale; a 10 cm ruler stands
  beside it.
- **The left controller is a palette.** **Y** opens the toolbar as half circles around the
  controller: the active tab's pinned tools, the groups around them, and a group fans out all its
  tools; pick with the laser and trigger, or tilt the left thumbstick like a weapon wheel and
  click it. **X** opens the browser and the timeline beside the controller. **≡** (a short
  press; holding it stays Virtual Desktop's) opens the top bar: documents, Home / New / Open /
  Save / Undo / Redo, the workspaces, the toolbar tabs, and VR's own settings: back to true
  size, Hologram and the draw styles (wireframe ...), the void colour (black, green, blue,
  magenta, white: match Virtual Desktop's green screen), and **Close VR**. The left trigger
  closes an open palette.
- **Dialogs and pop-ups in VR.** Tool dialogs, messages, menus and lists that open while VR runs
  are shown in front of you and clicked with the laser; a **number pad** pops up for any value
  box (Extrude's distance, a line's length ...).
- **Drawn controllers** (simple shapes of our own) and the laser, so you see your hands without
  the green screen.

### Changed

- Leaving the View workspace no longer ends VR (Esc in View still does). Reset to true size
  moved from A / X into the ≡ menu.

## 0.1.0-beta.4.3.2.vr.1

The first **Experimental: VR** build (Preferences > Updates from > Experimental: VR). It is
0.1.0-beta.4.3.2 plus the VR view; test builds like this one are less tested than the normal
versions. Back to the normal Fission 180 any time: Updates from > Fission 180, then Update now.

### Added

- **VR view (experimental).** The View workspace has a **VR** button: your design in your VR
  headset (made for a Meta Quest 3 through Virtual Desktop, any OpenXR headset should work), at
  **true size**, about an arm's length in front of you over a floor grid of 10 cm squares. Hold
  it with a pinch (hand tracking) or the grip or trigger (controllers) to move and turn it; hold
  it with both hands and pull apart or together to scale it (it snaps back to exactly 1:1 near
  true size); A or X puts it back at true size in front of you. Press VR again, Esc, or leave the
  View workspace to stop. How to try it and what to report: `docs/fission180/vr-view.md`.

## 0.1.0-beta.4.3.2.1

### Fixed

- **Extrude no longer freezes on a detailed body.** Extruding the top face of a body with
  hundreds of faces (a turntable platter with angle marks and engraved letters) froze Fission 180
  for minutes before anything happened. The checks that decide whether the extrusion joins the
  body or starts a new one tested thousands of points one by one. They now skip every point
  whose answer is already clear, and each check has a limit, so Extrude can no longer hang there.
  On that platter the checks take 3 seconds instead of several minutes.
- **Opening a saved design with a section drawing no longer marks it as changed.** Fission 180
  compared the section's hatch colour too finely: the colour read back from the file looked
  different, was set again, and closing then asked to save a design nobody had changed.

## 0.1.0-beta.4.3.2

### Added

- **Experimental update lines: switch to the VR test builds from inside Fission 180.** The
  **Fission 180 > Diagnostics** window has a new button, **Experimental update lines**. Turn it
  on and Preferences > General > Updates shows **Updates from**: **Fission 180** (the normal versions) or
  **Experimental: VR** (test builds of the VR view, less tested than the normal ones). Pick
  Experimental: VR and press OK: Fission 180 checks at once and offers the newest VR build, which
  **Update now** downloads and installs like any update (the full installer the first time). Pick
  Fission 180 again to go back the same way. Nothing changes for anyone who leaves it alone: the
  normal versions never offer a VR build.

## 0.1.0-beta.4.3.1

### Fixed

- **Quitting with a design open no longer freezes, and no longer asks to save a saved design.**
  Fission 180 used to switch its whole interface off the moment you closed the window, before
  FreeCAD asked anything, and then on again while the question was up: that was the long pause.
  Switching off also gave FreeCAD its own sketch colours back, which FreeCAD counted as a change
  to every open design, so it asked "Save changes?" even right after you saved. Now Fission 180
  only switches off once the close has gone through. A saved design closes without a question;
  a changed one gets Fission 180's own Save / Don't Save question at once (or becomes a version by
  itself, with Automatic version on close). Switching FreeCAD's workbench away from Fission 180
  and back no longer marks a saved design as changed either.
- **Windows: Fission 180's own title bar behaves like a normal window again.** The window could
  jump to the side when its top row was clicked, could not be moved or resized, hid a taskbar set
  to hide itself, and Windows+Down minimized it. On Windows the window now keeps its normal
  Windows frame and only its caption is taken away: drag the empty part of the top row to move
  the window (to the screen's top edge to maximize, to a side for half the screen), double-click
  it to maximize or restore, right-click it for the window menu, drag any edge to resize (the top
  edge too), and Windows+arrows, the Windows key and a self-hiding taskbar work as with any
  other window. Linux is unchanged.

## 0.1.0-beta.4.3.0

### New

- **The VIEW workspace, for see-through XR glasses.** Workspace menu > View shows nothing but the
  bodies that are visible when you switch to it: the window goes full screen, the background is
  black (in Dark, Light and Neon Lights alike), and the ribbon, browser, timeline, navigation bar,
  ViewCube, grid, sketches, origin and every other helper are gone. On OLED glasses black is
  see-through, so only the model shows. The mouse still turns, pans and zooms the view; clicks
  select nothing. Two small buttons stay in the corner: the workspace button (back to Design or
  any other workspace; Esc goes back too) and Hologram. Nothing in your design changes.
- **Hologram in Dark and Light.** In the View workspace the Hologram button also works in Dark
  and Light: the bodies turn into Fission blue glass with glowing edges. In Neon Lights it is Neon's
  own hologram, in Neon's colours, as before. It is one setting, shared with Neon Lights' Hologram
  button.

## 0.1.0-beta.4.2.3

### Fixed

- **Auto Timeline: a rebuilt part with a spline wall could never be "done".** An imported part
  keeps a spline wall as one kind of surface and the rebuild's extruded spline makes another
  kind; Compare only measured surfaces of the same kind against each other, so the wall never
  matched even when it lay 0.2 micrometres from the original. Free-form surfaces of any kind are
  now measured against each other.
- **Volumes and areas of parts with spline walls are exact.** FreeCAD's measuring was 1 to 3
  parts in 10,000 off on spline walls, and differently for two copies of the same wall (a
  rebuilt part read 2903.63 mm³ against the original's 2902.63 mm³). Inspect > Properties,
  Measure and the AI's numbers now measure such parts exactly.
- **AI splines with end tangents could hide a small loop.** The tangents are now directions
  (their length does not matter), the same points in reverse order give the same curve, and
  create_sketch warns when a tangent fights its points (the curve bends away from where the
  points alone put it). A spline drawn this way is a little fuller than before.
- **Auto Timeline says when the original part's solid has flaws** (for example "Unorientable
  shape" from its file), also when a repaired copy is used for comparing.
- **Auto Timeline's plan no longer proposes a "0 mm" chamfer** for a sliver that lies almost in
  the plane of a neighbouring face.

### New

- **The AI can read and write a spline's exact definition.** get_sketch and query_geometry give
  a spline's control points, knots and degree; create_sketch takes them back as a control point
  spline (the same curve, or Fusion's control point spline from its points alone); and
  sketch_project with linked false copies model edges into a sketch as its own curves (Fusion's
  Project with Projection Link off).

## 0.1.0-beta.4.2.2

### New

- **Fission 180 draws its own title bar.** The system's title bar above the window is gone
  (more room on a laptop screen): minimize, maximize and close sit at the right end of Fission
  180's top row, next to the profile button. Drag an empty part of that row to move the window
  (snapping to the screen's edges works as before), double-click it to maximize or restore,
  and drag the window's edges or corners to resize it. Preferences > General > Appearance >
  Title bar > The system's brings the usual title bar back. Switching between the two keeps
  the window where it is, with the keyboard (its shortcuts keep working).
- **Preferences > General > Navigation > Touchpad orbit** swaps which way Shift + two fingers on
  a touchpad turns the view.

### Fixed

- **Shift + two fingers on a touchpad turned the view the wrong way.** It now turns the way a
  mouse orbit does; pick Reversed in Preferences for the other way.

## 0.1.0-beta.4.2.1

### New

- **Shift + two fingers on a touchpad orbits the view.** Panning with two fingers and pressing
  Shift turns the view instead, as Shift + middle-drag does with a mouse; let go of Shift and
  the fingers pan again.

### Fixed

- **Measure's points no longer grow when you zoom in, and the distance is easy to read.** The
  measured points are small red-orange dots with a white edge that stay the same size however
  far you zoom in or out (they were balls sized to the part, so zooming in made them huge),
  and the distance sits in its own small box beside the line, never under the dots (it was
  pale text on top of pale yellow dots, and unreadable in the Light look). The snap dots and
  the Center of Mass dot keep one size on screen too.
- **Static Stress on Windows no longer fails now and then with "CalculiX could not solve the
  study".** The CalculiX solver that comes with FreeCAD for Windows sometimes stops with a
  crash on a study it solves fine the next time. Fission 180 tried once more and gave up when
  that try crashed too; it now tries up to three times before it reports a failure.
- **Pinching on a touchscreen zoomed the wrong way.** Fingers apart now zoom in and fingers
  together zoom out, as much as the fingers' distance changes.
- **Panning with two fingers on a touchscreen no longer shakes the view.** The fingers'
  distance changes a little while they move together, and each little change zoomed in or
  out. A pinch now starts only when the fingers clearly move apart or together, and small
  wobbles after that are ignored.
- **A sketch's redundant constraints were named with the wrong numbers.** The timeline (and
  the AI tools) passed on FreeCAD's own message, which counts constraints from 1, while the
  constraint list counts from 0: deleting the constraints it named removed a needed one and
  kept the redundant one. The message now names them in words and with the list's numbers,
  for example "It has a redundant constraint: the Coincident between Line 1 and Arc 1
  (constraint 3)", for conflicting and broken constraints too. In an open sketch, a click on
  the Sketch Palette's "Redundant constraints" or "Conflicting constraints" note shows which
  ones, highlighted in the sketch.

## 0.1.0-beta.4.2.0

### New

- **Touchscreen in the 3D view.** On a laptop or tablet with a touchscreen: one finger dragged
  turns the view, two fingers dragged pan it, pinching zooms about your fingers, a tap clicks
  (selects; a double tap double-clicks), and holding a finger still or tapping with two fingers
  opens the right-click menu. While a command's dialog is open or a sketch is being edited,
  one finger works like the mouse instead (it drags handles, picks faces, draws a selection
  box), and two fingers still pan and zoom. Preferences > General > Navigation > Touchscreen
  turns it off. Mouse and touchpad work as before.

### Fixed

- **No more long freezes when a connected NAS is offline.** With a NAS or other network folder
  connected (Home > + Connect a cloud or NAS) and the computer away from its network,
  Fission 180 froze at the start, after every open and save and when closing, then carried on
  minutes later (seen on Linux with a mounted share; the same could happen on Windows). Home,
  the Data Panel and the Save and Export dialogs checked whether the NAS folder was there, and
  the system makes such a check wait until it gives up on the share. Fission 180 now checks
  network folders in the background: the window answers at once, the NAS's row says "Looking
  for NAS..." and then "Offline", and its designs come back by themselves when the NAS is
  reachable again.

- **The mouse wheel zooms over the whole 3D view again.** Over a strip on the right of the
  view (below the ViewCube, down to the bottom) the wheel did nothing: FreeCAD's Tasks panel
  floats there, empty and invisible when no command is open, and it took the wheel (and the
  clicks). Now the empty panel lets the mouse through, and while a command's dialog is open
  only the dialog itself takes it: below the dialog the wheel zooms and a click picks in the
  3D view, as in Fusion.

- **An AI app's screenshot no longer freezes Fission 180.** When an AI app connected to
  Fission 180 (Claude through the AI connector) asked for a picture of the design, Fission 180
  could freeze for good, show no error, and leave the AI app waiting until it gave up. While an
  AI call runs, Fission 180 holds back its own background timers to keep the window steady,
  but the 3D view's animated "Fit All" waits for one of those timers, so it waited forever.
  Timers now run inside such a wait, the camera moves at once for a picture (so the picture
  shows the finished view), and if the window ever gets stuck during an AI call anyway, the
  AI app is told within seconds that Fission 180 needs to be restarted, and the crash log
  records where it was stuck.

## 0.1.0-beta.4.1.0

### New

- **Neon Lights, a third look.** Preferences > General > Look > **Neon Lights** turns the whole
  window into a cyberpunk screen: cut-corner glowing frames with bracket marks, see-through
  menus that fade in, hazard stripes on dialog titles and warnings, segmented progress bars,
  the techy Chakra Petch / Orbitron fonts, a glowing wireframe ViewCube and 426 icons redrawn
  as neon line art. Dark and Light look exactly as before.
- **17 colour presets with your own colours on top**: Johnny, V, Night City, Judy, Arasaka,
  The Grid, Replicant, Red Pill, Kaneda, Section 9, Outrun, Vaporwave, Miami, Pip-Boy,
  Mainframe, Augmented and Upside Down. The new **Neon Lights** page in Preferences picks a
  preset, changes any colour (including the outline colour of your bodies), saves your own
  colour sets, and shows every change in the window at once. Text always stays readable,
  whatever colours you pick.
- **Glowing body outlines and Hologram bodies.** In Neon Lights the edges of your bodies glow in
  the outline colour; the **Hologram** button on the navigation bar turns them into see-through
  tinted glass with bright edges. Only what you see changes: designs are saved exactly as in
  Dark, and the preview picture in the file stays the normal look. Capture Image shows the neon
  screen, or the normal look with its "Normal look" box ticked.
- **Screen effects** (each one switchable, with a strength): glow, scan lines, a CRT vignette and
  an occasional glitch that never fires while you drag, pick or type. They are lighter over the
  model and cost about 1 % while turning it.
- **Extras**, each with its own switch: a boot-up screen when Fission 180 starts in Neon Lights
  (any click or key skips it), an animated Home background, and UI sounds (off until you turn
  them on).
- **Fission 180 > Diagnostics > Neon self-check** measures the effects and Hologram on your
  graphics card and gives a report to paste back.

### Fixed

- **After switching between Light and Dark the whole window sat 4 pixels lower** than at start
  (the ribbon's bar got Qt's margin back). It stays where it was now.

## 0.1.0-beta.4.0.4

### Fixed

- **Faces and bodies no longer lit up under the mouse** in 0.1.0-beta.4.0.3, once an arrow or
  turn handle of Move had been dragged in a design (or a drag handle of Revolve, the
  primitives, the construction planes, Section and a few other tools): nothing was
  highlighted in that design any more until Fission 180 was started again.
  Clicking still worked; only the highlight was gone. Fission 180 switches the highlight off
  while such a handle is dragged (new in 0.1.0-beta.4.0.3, so nothing lights up under a
  moving manipulator) and could not switch it back on. It comes back the moment the handle is
  let go.

## 0.1.0-beta.4.0.3

### New

- **Tooltips like Fusion's on every tool.** Rest the mouse on any ribbon button or drop-down
  entry (all 377 commands, in every tab and workspace): a small tooltip says at once what it is,
  in one line, with its shortcut. Keep the mouse still about a second and it grows into a card:
  a picture of the tool at work (a small part before and after, with what you click and what
  changes in blue, or the tool's own window), a few sentences on what it does and when to use
  it, numbered steps, and a hint or two. Move away, click or press Esc to close it.
  Preferences > General > Tooltips switches the big cards off or changes their delay.
- **An AI can use all of Fission 180.** Every command that changes or measures a design now has
  an AI tool, in every workspace:
  - DESIGN: every sketch tool (slots, conics, tangent circles, splines, fillet, offset, break,
    patterns, projecting the model), assembly tools (as-built joints, joint origins, rigid
    groups, motion links, contact sets, motion studies, positions), decals, canvases, SVG,
    Derive, the inspection analyses with numbers (draft, minimum radius, curvature,
    accessibility...);
  - MESH: inspect, repair, reduce, remesh, cut, shell, smooth, combine, separate, edit faces,
    tessellate, section sketch, and Convert Mesh in one call;
  - SIMULATION: results at points, over faces and on a cut, the report, the mesh, the setup read
    back, loads changed or deleted, studies copied, results shown in the window;
  - MANUFACTURE: the Setup Sheet, your tool library, a simulation that finds where a tool cuts
    into the part;
  - ANIMATION: camera moves, timeline actions;
  - DRAWING: break, breakout and exploded views, the title block, sheets, every dimension kind,
    symbols, balloons, bend tables, DWG and CSV; the AI reads a drawing back to check it;
  - SHEET METAL, PLASTIC, UTILITIES > MAKE (3D print, Export Everything).
- **An AI plans before it builds, and asks first.** For any job of more than one step it now
  reads your design and plans the quickest route (one Convert Mesh call for a mesh, never
  copying triangles), says how long the slow steps will take, and asks you its questions in
  one message, each with a sensible default. It can switch the window to the workspace it works
  in so you can follow along, and it is warned when it starts repeating the same small step.
- **On a mesh it cannot read as features** (like Relic), the AI now says so plainly, says what
  the mesh is made of ("80 equal round bumps in a 10 x 8 grid") and offers the two honest
  routes: a solid now with Convert Mesh, or the main shapes rebuilt by hand with a pattern.
- **The window stays alive while an AI works.** A line shows "AI: working on <tool> (12 s)" with
  a Stop button; Stop ends the call at its next safe point and takes back what it had half
  made. Clicks elsewhere and autosave wait until the call is over, so nothing changes under the
  AI. AI apps that ask for progress get it.

### Faster

- **Move (M) is live on complex parts.** The dialog opens at once (before: about 4 s on a part
  of 600 faces and 30 steps, 15 s on a 3,000-face solid). While you drag an arrow or a turn
  handle the part follows the mouse smoothly, whatever its size: only its picture moves, as in
  Fusion (before, a complex part stood still until the hand stopped, then jumped seconds
  later). The real result is worked out once, when you let go (about 2.5 s on that 600-face
  part; from pressing M to the finished move it was about 8.6 s before), and the part stays
  where you dropped it meanwhile. Components move live the same way. Nothing else about Move
  changes: typed values, snapping, Point to Point, Rotate, Create Copy, one Undo step, editing
  it from the timeline.
- AI questions on big designs: about a second instead of 5 to 50 (get_design on a 1,700-face
  plate 10 s -> 1.2 s; the same question again under 0.1 s); an AI sketch of 320 circles 50 s ->
  0.6 s; reading Relic-like rebuilds several times faster.
- **Convert Mesh**: 9,000 triangles 5.9 s -> 1.8 s, about 76,000 from 4 min 40 s to about 20 s,
  by hand too.
- **MESH > Plane Cut** through a part with hundreds of holes: from minutes to seconds.
- **Drawings** of big designs: section views about 8 times quicker; moving a view 92 s -> 1.3 s;
  balloons no longer redraw their view.

### Fixed

- **An AI app could freeze Fission 180 for many minutes, and then again.** Fission 180 does one
  AI request at a time, on the same part of the program that draws its window, so the window
  does not respond while a request runs. Three things made that much worse, and are fixed:
  - **Reading a big original for Auto Timeline took minutes.** On a part made from a mesh (3,209
    faces), "describe the original" spent 3 min 40 s trying to take 74 tiny flat faces off,
    which cannot be interrupted, and then found no plan anyway. Parts with more than 1,500
    faces are not taken apart that way any more (the notes say so): the same request now takes
    15 seconds.
  - **Requests the AI app had given up on still ran later**, one after the other, so Fission 180
    came back and froze again. A request that waited its whole time is now answered "not done"
    and is never run later, and while a request has been running for more than 20 seconds a
    new one is answered at once that Fission 180 is busy, instead of being added to the line.
  - **The AI connector asked again** when Fission 180 did not answer in time, adding more work
    behind the long request; and requests the AI app cancelled were still sent. Neither happens
    now.
- **Claude Desktop could be connected to Fission 180 twice** (an extension "Fission 180" and a
  settings-file entry "fission180"), which sends Fission 180 the same work twice; the extension
  keeps the connector of the version it was made with, also after an update. Installing the
  extension now removes the settings-file entry, and setting up through the settings file says
  to remove the extension.
- **MANUFACTURE > 3D > Contour made no toolpath on a plain block**, and where it did make one
  it was unsafe: the whole wall in one pass at the bottom, and up to 1 mm of material left on
  the walls. FreeCAD's engine only looks for walls inside the stock's outline, so with a
  little stock at the sides it found none. It now looks round the part, steps down the walls
  as Multiple Depths says (5 passes on a 12 mm block with a 6 mm tool), and stays within
  0.25 mm of the walls for a 6 mm tool (never cutting into them). 3D Contour toolpaths in
  saved designs are marked as needing regenerating; the other operations' are not.
- **MESH > Combine crashed Fission 180 when the two bodies share a flat face** (a box and a
  cylinder standing on one floor, a body stacked on another, a pocket flush with the top): the
  whole program closed and unsaved work was lost, and a design saved with such a step crashed
  again when opened. FreeCAD's mesh booleans also gave wrong answers whenever bodies touched
  (a cone resting on a box: "Join gave nothing"; two identical boxes: Intersect of nothing).
  Combine now notices bodies that touch and combines them the exact way instead: all 30 such
  cases tried (10 shapes x Join, Cut, Intersect) give the right body. Bodies over 5,000 faces
  that share a flat face are refused in plain words (move one slightly, Reduce, or Merge),
  because the exact way would take too long there.
- Finishing a flat pattern no longer brings an open drawing's tab in front of the 3D view.
- With contact sets on, an AI turning a joint stops where the parts touch, as Drive Joints does.
- A flat pattern's bend table is now in the drawing's DXF, and bend labels no longer overlap.
- A step the geometry kernel refuses now says why in plain words in the timeline's tool tip and
  in Compute All ("could not round these edges at this size... try a smaller size"), not
  "BRep_API: command not done".

## 0.1.0-beta.4.0.2

### Fixed

- **The start-up picture, Help > About and the installer said 0.1.0-beta.3.3** in
  0.1.0-beta.4.0.1, and Windows' list of installed apps did too. A patch release reuses the
  program of the last full build (0.1.0-beta.3.3 here) and only replaces Fission 180's own
  files, and the program had its version number built in. Fission 180 now puts its own number
  in all of those places when it starts, and the installer and a quick update (Update now)
  write it into Windows' list of installed apps. This was so in every patch release since
  0.1.0-beta.3.3.1; it showed now because the number jumped to 4.
- **Fission 180 could crash the first time a drawing view was made** in a new install. FreeCAD's
  drawing code reads its settings from a background thread and creates the ones that do not
  exist yet there, which is not safe while anything else saves a setting. Fission 180 now
  creates those settings when it starts, before any drawing can be made.

## 0.1.0-beta.4.0.1

**The fourth beta: the Fusion tutorial book, replayed.** Fission 180 0.1.0-beta.3.3.9 was taken
through *Mastering Autodesk Fusion* (2nd edition) chapter by chapter, with a real mouse and
keyboard, and every step that did not go the way the book says was written down: 123 hiccups,
63 workarounds and 44 failures, among them 20 reproducible bugs. Every one of the 20 is fixed,
or explained below where the report had Fusion wrong; much of the rest is smoothed out; and
the two workspaces the book needs that Fission 180 did not have are here: **Animation**
(exploded views and assembly animations, saved as a video) and **Manufacture** (CNC milling
programs). Render is still not part of Fission 180. This version was then checked the same
way: every project of the book except the Render chapter was replayed step by step with real
mouse and keyboard input and a new user's settings, and every hitch found was fixed (the Hot
End was replayed about a third of the way, the Carabiner up to its path, the Football without
its laces).

**What you will notice first** (details under Changed): new sketches, bodies and planes always
go into the active component; Extrude chooses Cut, Join or New Body by one rule and never
changes the one you picked; on the Front plane a positive distance now goes away from you, for
new sketches and shapes; a design's first body is called Body1 and its first component is
grounded; with Snap on, every sketch point you click lands on a grid crossing, and the first
dimension you type scales the whole sketch; sketch axes have the origin's colours; **Select
Through is now on**, so a window selection takes hidden edges too; a new design opens in the
Home view with the Layout Grid on; and Undo pressed while a dialog is open cancels that dialog.

### New workspace: Animation

- **Workspace > Animation makes exploded views and assembly animations** of a design's
  components without changing the design; only the parts are drawn there (no sketches, planes
  or joint symbols). Storyboards are tabs under the ANIMATION TIMELINE: new (empty, or
  starting where the last one ends), rename, duplicate, reverse, delete, reorder.
- **The ANIMATION TIMELINE records at the playhead.** Drag a bar or its ends, double-click it to
  type its times, Delete removes it; play, pause and loop (Space, wherever the pointer is). The
  scratch zone at the start moves things without recording them, as in Fusion.
- **Transform Components** (manipulator or typed values, Set Pivot, trail lines; click a part
  inside a subassembly twice to take it alone), **Auto Explode** (One Level or All Levels,
  Explosion Scale, One-Step or Sequential), **Manual Explode**, **Show/Hide** (at once or as a
  fade), **Restore Home**, **Create Callout**, and **View** (camera moves are recorded).
- **Publish Video** saves one storyboard or all of them as an AVI video (plays in VLC and
  Windows' players), as an MP4 when the free ffmpeg program is installed (the greyed MP4 entry
  says where to get it), or as PNG pictures, at the size and speed you choose.
- **The AI assistant can animate too**: storyboards, explosions, callouts, the video.

### New workspace: Manufacture

- **Workspace > Manufacture turns a design into a CNC milling program**, with Fusion's names and
  dialogs, without leaving Fission 180 (FreeCAD's CAM engine does the computing). Toolpaths are
  kept in the design and say "needs regenerating" when the design changes.
- **Setup**: how the part sits on the machine (origin and axes) and the stock it is cut from (a
  margin round the part, a fixed size, a solid, or From preceding setup for the other side).
- **Milling operations** with Fusion's five-tab dialogs: Face, 2D Adaptive Clearing, 2D Pocket,
  2D Contour (with holding tabs, spread out or where you click), Slot, Trace, Engrave, 2D
  Chamfer, Bore, Circular, Drill, and the 3D Adaptive Clearing, Pocket Clearing, Parallel and
  Contour. The **Tool Library** has sample metric and inch tools and room for your own.
- **Simulate** shows the tool cutting the stock, the machining time and any rapid move into
  material. **Post Process** writes G-code for Grbl, LinuxCNC, Mach3 / Mach4, Fanuc, Marlin and
  four more controllers, checked before you see it; **Setup Sheet** lists tools, steps and times.
- **The AI assistant can do it too**: setups, operations, generate, simulate and post process.

### New: sketches and parameters

- **Sketch constraints work both ways**: select the things and click the constraint, or click
  the constraint and then the things. One that cannot be added says why, next to the pointer,
  and shows what is in the way. Collinear works on two vertical lines, Symmetry on two lines,
  circles or arcs, Tangent on the corner two splines share.
- **Sketch Dimension (D) is Fission 180's own tool.** The click that places a dimension is never
  taken as another pick, and a sketch line is taken before an axis under the pointer. A
  slanted line gives its length beside it; placed straight beside two points, a dimension is
  their vertical distance, above or below them the horizontal one (or right-click > Aligned /
  Horizontal / Vertical). A dimension the sketch already fixes is added as driven, in brackets.
- **New linetype Centerline**: a dimension to it is a diameter, and Revolve takes it as its axis.
- **Clicking an edge or corner of the model while you draw, constrain or dimension projects it
  into the sketch**, also from another body or component, and a click in the middle of a pin's
  round end or of a hole lands on its centre. Project (P) and Include 3D Geometry take other
  components too (Preferences > General > Design > Auto project edges on reference).
- **Sketch patterns stay tied to the original**: the copies follow it and its dimensions,
  Suppression leaves copies out, a typed Quantity counts without Enter. Mirror closes the
  outline on the mirror line; Offset hides its helper lines.
- **Drawing**: press on a line's end and drag for a tangent arc; a chain that ends on something
  already drawn stops, with a note. Polygons, splines and ellipses no longer show FreeCAD's
  helper circles, points and labels.
- **Change Parameters is rebuilt**: "+ User Parameter", a filter, Favorites, rename by typing
  over a name (formulas follow), a unit per parameter (in, ft, deg, none...), every step's sizes
  in the design's units; all of it is one Undo step, and Cancel puts it back.
- **Parameters are typed as in Fusion**: a name on its own in any value box (with a list of
  matching names as you type); "Thickness = -2.5 mm" in Extrude or "Width=5mm" in a slot's box
  makes the parameter and uses it; a number without a unit is in the design's units;
  "min(100; max(45; Arm_Length))" works; a typo gets "Did you mean Arm_Length?". A pattern of
  bodies follows a parameter as its Quantity.

### New: modelling

- **Extrude picks profiles the way Fusion does**: a profile behind a face is clicked through the
  part (faint blue); a hidden body's sketch can be used; a click beside a thin slot counts;
  plane squares, value boxes and the taper handle no longer catch the click; the only profile
  in view is picked by itself. Touching profiles taper as one, and **Bodies to Cut** has a check
  box per body.
- **Box, Cylinder, Torus and Coil have size boxes on the canvas**: type a size, Tab to the next,
  Enter to place, then the height; the boxes keep out of the pointer's way. Loft can end in the
  origin (click its dot) or a construction point.
- **Thread**: ISO pipe (G) and NPT threads; the size of the clicked face (a 6 mm hole is M6, not
  M7); Unified sizes in inch designs. A thread can be dragged before its chamfer (the book's
  Geocache, Metric Bolt and Pizza Cutter), a chamfer or fillet can follow a modeled thread, and
  Offset Face / Press Pull move a whole thread.
- **Fillet and Chamfer build the book's sizes**: the Tensegrity Tower's 20 mm corner chamfer
  (held at 1.79 mm before), the Carabiner's two 4 mm rounds on its 8 mm face (held at 3.99), a
  window-picked part. A size that does not fit is said within a second or two, with how many
  edges are in the way, instead of freezing the window.
- **Heavy patterns no longer freeze Fission 180**: a knurl shows shaded copies while you type
  and builds the real ones once, on OK, in the background, with progress and Cancel. Hole >
  From Sketch with modeled threads cuts them once, on OK.
- **Split Face stays split** under later features, also while the next Extrude is being changed,
  and a pattern of features can include it.
- **Spur Gear**: Scripts and Add-Ins lists SpurGear; each gear becomes a component of its own at
  the top of the design, named like Fusion's ("Spur Gear (20 teeth)"), and takes root fillets
  as large as Fusion's sample does (the book's 0.88 mm on 100 teeth).

### New: assemblies and joints

- **Mirror of components**; patterned, mirrored or pasted subassemblies keep their parts as rows
  in the browser. A mirrored component is called "Name (Mirror)" and can be renamed on its own.
  A click on a part inside a subassembly picks that part for Move/Copy and patterns.
- **Ground to Parent / Unground From Parent.** The first component you make is grounded, as in
  Fusion (Preferences > General > Design); Joint ungrounds the first part you click if needed.
- **The component right-click menu** has Move/Copy, Create Drawing and Properties. Move/Copy
  turns a component about its own origin; a paste starts where the copy came from, and Esc
  right after it takes the paste away again.
- **Joints**: limits with Flip, Preview Motion and With All Limits; a Rest position the part goes
  back to when let go; Link with Same Joint (a cap that turns as it slides); a closed linkage
  moves as one when dragged; Animate Joint plays one joint, the new Animate Joint Relationships
  everything connected; Motion Study draws a graph. A subassembly's joint can sit on any part
  inside it.
- **A step that changes a body outside the active component** says so next to the pointer, and
  dialogs name such bodies with their component: "Body1 (Bracket)" (Interference too).

### New: appearances, materials and hardware

- **200 appearances in 12 categories** (woods, leather, metals, anodized colours, ABS, rubber,
  glass, carbon fibre, LEDs...) with search and favourites; wood grain and other patterns are
  drawn on the part (MODIFY > Texture Map Controls). Double-click a look to edit it; In This
  Design starts with the editable default look; looks can be dropped on a browser row.
- **A look given to a body whose faces have their own** asks Keep, Remove or Cancel, inside the
  Appearance dialog, as Fusion does.
- **Physical materials**: Brass, Bronze, Gold, Silver, Carbon Fibre, anodized aluminium, woods,
  rubber and more, with search; double-click one for a copy with its own name and density. A
  material of your own can be called Brass or Gold (it was refused as taken).
- **Properties** (INSPECT, or right-click a body or component): mass, volume, area, centre of
  mass, moments of inertia, and a component's Part Number and Description for the parts list.
  A selected face shows its area at the bottom right, an edge its length.
- **Component Color Swatch** (the timeline's gear menu) marks each component's colour in the
  browser and the timeline; right-click a component > Cycle Component Color.
- **INSERT > Hardware is a full standard-parts library**, metric and inch: screws of every common
  head, set and shoulder screws, nuts, washers, O-rings, ball bearings, retaining rings, dowel
  pins, keys, standoffs, inserts, magnets, with a Search box ("set screw m3", "6202").
- **A hardware part goes on any part of a hole** (rim, wall, countersink, chamfer), takes its
  size (a threaded hole's thread size) and seats its head; "All holes like it" fills every such
  hole. Parts are named as you would order them, have a mass and follow their hole when it
  moves. **Insert Catalogue Part** opens a supplier's site (McMaster-Carr...) and inserts the
  STEP file you download there.

### New: drawings

- **TABLES > Parts List, Renumber and Align Balloons; EXPORT > Export CSV** and **Export DWG**
  (with a DWG converter program installed; otherwise it says so and writes a DXF). New: Move,
  Rotate and Center Mark Pattern.
- **Exploded views**: CREATE > Exploded View, or New Drawing > From Animation, draws the design
  as the storyboard in front leaves it, with its trail lines. Right-click a component, or the
  design's own row, > Create Drawing.

### New: the window, the Data Panel and export

- **The Data Panel works like Fusion's**: New Project; New Folder and Rename type the name on the
  card; folders can be moved, copied and deleted (to the computer's trash); a right-click
  anywhere has a menu. Save puts a new design in the folder open there and shows your projects.
- **A "+" beside the design tabs** makes a new design; a profile button at the top right opens
  Preferences, and so does Edit > Preferences.
- **Export USDZ** (a design in AR on a phone, with its colours); **Save As Mesh** is Fusion's
  dialog, with Send to 3D Print Utility; Export, Save As DXF and Insert start in the design's
  folder.

### Changed

- **New things go into the active component**, whatever you click: a sketch on another
  component's face, a New Body, planes, axes, points, primitives. A command aimed at another
  component's part (Shell, Hole, Thread, Fillet, a Cut) no longer makes it the active one. With
  the design's top row active, a sketch on a component's face is made at the top, as in Fusion:
  activate the component first to add to its body.
- **Extrude's operation follows one rule and keeps your choice**: Cut when the new shape starts
  in, or goes mostly into, a visible body of any component; Join when it builds on a body of the
  active component; New Body otherwise. Symmetric no longer turns a Cut into a Join, and an
  operation you picked is never changed.
- **On the Front plane a positive distance goes away from you**, as in Fusion: Extrude of a new
  sketch, Box, Cylinder, Coil and Offset Plane. What you made before keeps its side.
- **A design's first body is called Body1**, and **the first component you make is grounded**:
  to drag it, right-click > Unground From Parent (a joint ungrounds it by itself).
- **Select Through is on by default**, as in Fusion: a window drawn round a part takes its hidden
  edges too (switch it off under SELECT > Selection Filters).
- **Sketch selection**: a click selects only what you click; Ctrl+click adds or removes (it
  selected nothing before), Shift+click adds.
- **Sketch Snap works like Fusion's**: with Snap ticked, every point you click freely lands on a
  grid crossing, in every drawing tool (ends, middles, centres and guides come first); untick it
  for no pull. It used to pull from far away towards 50 mm lines. A line near 45 degrees gets no
  angle dimension.
- **The first dimension you type scales the whole sketch** (also when typed as a sum or a
  parameter), so a shape drawn by eye keeps its proportions (Preferences > General > Design >
  Scale entire sketch at first dimension).
- **Sketch axes have the origin's colours**: on the Front plane the upright axis is blue (Z), as
  in Fusion; it was green.
- **A sketch that is not fully dimensioned yet settles the same way every time.** When a
  constraint is added, the curves that are still free move as little as they can; before, the
  same steps could leave a short line a hair long or twice as long, depending on the run.
- **A new design opens like Fusion's**: Home view, Layout Grid on, with a red X line, a green Y
  line and an origin dot. Fit (F6) frames the design or the open sketch, never the grid.
- **Undo while a dialog is open cancels the dialog** (key, toolbar or menu, in every dialog);
  Redo there does nothing. In a sketch one Ctrl+Z takes back one line and never leaves it.
- **New bodies are drawn in the default look, Steel satin**, as In This Design lists it; plain
  grey bodies of older designs take it when opened.
- **Typing a number into a named dimension changes its parameter**: name it with "Width = 12",
  type 40 into it later and Width is 40 everywhere.
- **An inch design stays inches everywhere**: sketch grid, snap and drag steps, Thread, Fillet,
  Chamfer, Hardware, Motion Link, the "too big here" messages, the Insert dialogs and drawings;
  a tapped Hole starts as a Unified thread (1/4-20 UNC, not M6).
- **Smaller changes**: double-click a body's name to rename it (its icon makes it active); a
  Hole adds no sketch row to the browser; Group Features is now Create Group; the toolbar is in
  Fusion's order (ASSEMBLE after MODIFY); the command search lists each command once.

### Fixed: the 20 bugs of the book report

1. **Change Parameters' "+" did nothing** (a red "'bool' object" error): fixed, and the + and −
   buttons are no longer blank squares.
2. **An inch design went back to millimetres.** Not Undo's fault: rebuilding a chamfer or fillet
   with several sizes used a hidden helper design whose units FreeCAD copied into yours. Fixed.
3. **Deleting a sketch dimension moved formulas onto the wrong dimensions**: fixed; a dimension
   that follows a parameter is marked (ƒx).
4. **A negative parameter became 0**: fixed.
5. **A sketch on another component's face switched the active component**: fixed.
6. **Extrude's New Body went into the clicked face's component**: fixed.
7. **Offset Plane went into the clicked face's component**: fixed.
8. **Axis Through Cylinder went into the cylinder's component**: fixed.
9. **New Component ticked From Bodies by itself** when a step or face was selected (or, in a new
   design, offered its empty body): fixed; it says which bodies will move when you tick it.
10. **A new component's first extrude cut another component's body**: fixed. Fusion proposes Cut
    only when the shape lies mostly inside a body; the book's link barely overlaps the pin, so
    it is a New Body there.
11. **Edit Joint on an as-built joint was lost**: OK was silently refused, because joints made
    later were checked against parts the edit had rolled back. Later joints now wait during the
    edit, and a refused OK says why.
12. **Edit Joint Limits showed Rigid**: the same cause (the edit had just been cancelled); fixed.
13. **An as-built Slider without an axis became Rigid**: OK was refused, but a Rigid preview
    stayed that looked finished. No joint is kept until the type has what it needs.
14. **Joint references went stale ("Broken link", "?Face5")**: three causes fixed; a joint whose
    face is really gone says so and keeps its parts in place.
15. **A component inside a subassembly could not be picked from the browser** in As-built Joint
    and Rigid Group (the whole subassembly was taken): fixed.
16. **A body turned grey while its look was still listed**: FreeCAD reset the colours when the
    body's material was touched; the look is now put back at once, and dropping it again works.
17. **A face look dropped on an edge coloured the whole body**: it goes to the face next to the
    pointer now.
18. **Undo left an orphan "Combine 1"**: Combine was not the cause; Undo from the toolbar with a
    dialog open left the half-made step for Redo. Undo now cancels an open dialog.
19. **Gear with the book's 0.88 mm root fillet was refused, and OK "made a copy of the previous
    gear"**: the limit was stricter than Fusion's Spur Gear; it is now the same, so the book's
    gears build. A size that really does not fit is said next to the pointer.
20. **Edit Feature on a Gear step deleted it**: only while the Gear dialog was still open on
    that step; the timeline now asks you to finish the dialog first.

### Fixed: everything else the book ran into

- **A construction plane or a joint's symbol in front of a part no longer catches the click**:
  Project, Include 3D Geometry, Sketch Dimension, Fillet, Chamfer, Split Face, Emboss,
  As-built Joint, Physical Material and Appearance take the part behind it. Intersect on a
  construction plane brings in the line where it cuts the sketch (it showed an error).
- **Extrude**: "Sub shape not found: Sketch.InternalFace..." after a parameter changed a sketch
  (the areas are kept now); hair-thin slivers offered as profiles; a sketch pushed through All
  into a part after Flip came up as Join; a fin touching the board only along a curve made a
  second body; a profile was picked together with its face on a busy computer; a cut that only
  reached a hidden body said nothing about it; slow changes on lofted parts.
- **Box and Cylinder**: the height typed right after placing went into another size (the knob's
  -8 became its diameter); moving the mouse onto a size box froze the outline.
- **Commands that did nothing without a word now say why** next to the pointer (features,
  joints, Gear, the timeline, sketch constraints), and a dialog cancelled by another command
  says the change was not kept. A browser right-click no longer ends the command you are in.
- **A small circle, line or rectangle drawn with Snap on no longer vanishes**: a rim, end or
  corner clicked near the first point goes to the nearest grid crossing that gives the shape a
  size (a 5 mm circle on a coarse grid made nothing at all, without a word).
- **A sketch drawn after hiding a body now shows as soon as you finish it** (it went into the
  hidden body and stayed invisible with its eye open). It no longer belongs to that body, so
  hiding or deleting the body leaves the sketch alone, as in Fusion.
- **Extrude, Revolve, Sweep, Loft, Box and the other shapes leave hidden bodies alone**: they no
  longer propose Cut or Join because of a hidden body, list it under Bodies to Cut, draw it
  being cut or change it (since 0.1.0-beta.3.3.8 a hidden body that had been shown and hidden
  again could be cut away). Editing a sketch of a hidden body keeps the body hidden; an Offset
  Plane made while the body was hidden shows; Isolate shows a body hidden with a sketch on.
- **A Cut that reaches only a hidden body says so and names it** ("Hidden bodies are not cut
  (Body1 is hidden): show it, then start again"), in Extrude, Revolve, Sweep and Loft; Revolve
  said "There is no solid to cut yet". Box, Cylinder, Sphere, Torus, Coil, Gear and Pipe leave a
  hidden body alone also when Cut or Join is picked by hand.
- **Fillet and Chamfer never go quiet**: a size that does not fit is held at the largest that
  fits, with its note, also on lofted surfaces where even small sizes can fail (it stayed in the
  box with no note and OK did nothing); a refused OK says why next to the pointer too; a number
  typed over a formula counts at once.
- **MODIFY > Scale of a sketch failed now and then** with "conflicting constraints" (the dialog
  stayed open and the sketch was left half scaled), for example a sketch with an ellipse, or a
  triangle made twice as big. Every size is now changed at once.
- **Sketches**: one Ctrl+Z too many left the sketch, and Ctrl+Y closed it; a finished sketch was
  hidden after undo and redo; deleted projected edges came back; Fit zoomed out to 24 m; a
  dimension placed over an axis became an angle; Tangent popped up FreeCAD's "Constraint
  Substitution" box; pressing X stopped the Line chain; a click on the first corner did not
  always close the outline; a line with a typed length was not always exactly upright;
  "Width=5mm" typed in a slot's box ran its letters as shortcuts.
- **Fillet and Chamfer**: a size held at the largest that fits is always said; a fillet that
  cannot be built is refused at once instead of after many seconds; a size typed right after a
  click no longer waits behind the size search; "1/8" typed and OK clicked made a 1 in fillet;
  a part left slightly out of true by earlier steps can be chamfered.
- **Patterns and the timeline**: a pattern of features after a Box or Cylinder off the origin
  missed half its copies (the Geocache knurl); Create Group made the next change rebuild every
  step; after a timeline drag the part showed an unfinished step; CREATE > Pattern could vanish
  from the menu; Redo rebuilt a step (40 s for a knurl); a fast timeline drag did nothing.
- **Joints**: a round edge offered its seam as "(corner)"; a threaded hole's centre was 0.37 mm
  off; an O-ring's centre was inside the rubber; a bolt could go into its hole head first; a
  hover could keep another hole's rim; the lit dot was not always the one clicked; Rest did
  nothing after a drag; Enter closed Motion Study; copies of a patterned subassembly stayed
  bent after a Motion Study; moved parts loosened rigid groups.
- **Small things**: Draft dropped its pull direction; Section Analysis pressed twice made two
  sections, and with the design's top row active lost its section at OK; a hole dragged by its
  dot showed "-55 um"; a cancelled Create Sketch left an empty body; PLASTIC > Rest built on the
  wrong body; a cosmetic thread could turn the whole body a quarter turn; a gear placed on the
  origin landed a hair off it; Combine of mesh bodies sometimes made a body with holes.
- **Drawings**: a corner click beside a long view made no projected view; automatic views
  overlapped (a long assembly got none); balloons sat on one another; a section view landed on
  its base view; long part numbers ran into the next column; a circle clicked where its centre
  mark crosses gave no diameter; Export DXF of a section through two parts printed an error.
- **Export**: 3MF and OBJ files carry the colours you gave bodies and faces.
- **FreeCAD showing through**: its second recovery dialog after a crash, its pixels-per-inch
  question on SVG import, its "Bad base feature" box when Offset Plane started with a step
  selected and its "Solve failed" lines while a joint was previewed are gone; "&" no longer
  vanishes from names on buttons, and a long names button no longer pushes OK off the screen.

## 0.1.0-beta.3.3.10

### Fixed

- **The browser was see-through until the mouse went into it**, had no BROWSER title, and stayed
  over the Home tab. FreeCAD had put the panel the browser lives in into its "overlay" (its
  see-through panels that float over the 3D view) and remembers that in its settings; its keys
  Ctrl+Left / Right / Up / Down do it. While Fission 180 is on, the browser is kept out of
  FreeCAD's overlay (taken out again if anything moves it in), and those four keys do nothing.
  FreeCAD's own interface gets its settings back.
- **Going from a design to Home kept the browser and the timeline open.** Home now has the
  window to itself; both come back when you go back to a design (a browser you closed stays
  closed). Drawing tabs hide the timeline the same way.
- **Hovering a hidden body's row in the browser showed no ghost** while one of its sketches was
  shown. It does now. Section Analysis no longer draws cut faces for such a body's hidden solid.
- **Home made it look as if designs were in Documents\Fission 180 Designs when they were not.**
  A design saved in another folder (like a download you opened) was listed under This
  computer's heading. It now has its own row, Elsewhere on this computer, and its tile says
  which folder it is in; hover it for the full path, right-click > Show in Folder opens it.

## 0.1.0-beta.3.3.9

### New

- **Pattern and Mirror of several bodies at once.** Select several bodies (a box round them,
  Ctrl-clicks in the browser, or clicks while the dialog is open) and Rectangular Pattern,
  Circular Pattern, Pattern on Path and Mirror copy every one of them in one timeline step, as
  in Fusion. In the dialog a click adds a body and a click on a picked one drops it. Mirror
  with Operation Join joins each body with its own mirror image. Changing the quantity later
  keeps the copy bodies already made; deleting one of the original bodies keeps its copies as
  they were, and the step says why. The AI can do it too (`bodies` in its pattern tools).
- **The AI chat shows its answers word by word**, as they arrive, like Claude's and ChatGPT's
  own apps: Claude, ChatGPT, Gemini and local models (Ollama, LM Studio). Stop ends an answer
  at once, even in the middle of a sentence; the words already shown stay. If the connection
  drops in the middle of an answer, the chat says so. A local server that cannot stream works
  as before. The conversation keeps its newest lines in view unless you scrolled up to read.
- **The AI can use the SHEET METAL tab:** sheet metal rules, Flange (base, contour, edge),
  Lofted Flange, Bend, Hem, Join by Bend, Corner Closure, sheet metal Fillet and Chamfer,
  Convert to Sheet Metal, Unfold, Refold, Rip and Create Flat Pattern. It also tells you how
  big the flat sheet is, lists its bends, and saves the flat pattern as a DXF for a laser
  cutter.
- **The AI can use the PLASTIC tab:** Assign Plastic Rule (and change the rule), Boss with its
  screws, Rest, Snap Fit, Lip and Groove, and Design Advice (it only reads your part and lists
  moulding problems).
- **The AI can Fillet, Chamfer, Press Pull, Delete and Merge on surface bodies,** and change all
  of these steps afterwards, as a double-click in the timeline does.

### Fixed

- **The thin outline frame next to right-side panels** has been gone since 0.1.0-beta.3.3.5; a
  test now makes sure it stays gone, and it is off the known issues.

## 0.1.0-beta.3.3.8

### Fixed

- **Switching tools still failed while some dialogs were open.** Starting User Coordinate System
  (and editing other Part Design features with FreeCAD's own panel) made FreeCAD switch to its
  Part Design workbench, which turned the Fission 180 interface off: no ribbon, and no tool key
  (E, H, Q, F, M...) did anything until that panel closed. The interface now stays on, and a
  tool started from there finishes that panel first. A sweep of every SOLID tool followed by
  Extrude, Hole, Press Pull, Fillet, Shell and Move/Copy by their keys found no other case.
  The command search (S) and the browser's right-click commands now also end the running tool
  first (Fission 180's Line kept running under a tool started from the search).
- **Dragging an extrude into the part was slow to show the cut, and changed colours.** While
  the arrow was dragged the extrude stayed a Join, hidden inside the part, so nothing showed until
  you stopped; then the part turned see-through grey with a dark red block. Now it becomes a Cut
  as soon as the arrow goes into the part, and the cut looks the same while dragging as when you
  stop: see-through red, fainter red through the walls, the part keeping its colour. Press Pull
  pushing into a face looks the same way.
- **A shown sketch disappeared when its body was hidden.** In FreeCAD a hidden body hides its
  sketches. Now the body's eye hides only its solid while one of its sketches is shown, so you can
  hide every body and still show a sketch; the browser still shows the body as hidden.
- **Hovering a body in a tool that asks for bodies lit only one face.** In Move/Copy, Combine,
  Split Body, Scale, Interference, Center of Mass, Remove, Silhouette Split, Physical Material,
  Appearance, the Extrude "Bodies to Cut" row and Pattern / Mirror with Bodies, the whole body
  now lights up under the mouse. Boxes that pick faces or edges still light one face or edge.
- **Move/Copy took a "random" body of the ones selected first.** A box round several bodies
  selected each body once per face and edge, and the tool toggled it on and off again, so some
  dropped out. Now every selected body is taken, however it was selected (a box, the browser,
  Shift-clicks); Combine (the first is the Target, the others the Tools), Scale, Remove and
  Appearance take all of them too. A box drawn inside a tool's dialog adds the bodies it covers
  and no longer drops the ones already picked.

### Changed

- **Sketch Fillet no longer follows the mouse.** Click the corners you want (click one again to
  drop it), then drag the blue arrow or type the radius in the FILLET panel; nothing is made
  until OK or Enter, and all the fillets are one undo step.
- **Sketch Chamfer has a CHAMFER panel:** its type (Equal distance, Distance and angle, Two
  distances), the numbers, blue arrows to drag the distances, OK and Cancel.
- **Sketch Offset no longer follows the mouse:** drag its blue arrow (through the curve to switch
  sides), type the distance, or click where the offset should go.
- **Trim, Extend, Break, Project, Include 3D Geometry and Intersect** show a small panel saying
  what to click, with a Done button to finish.

## 0.1.0-beta.3.3.7

### Fixed

- **Extruding separate sketch areas made one body.** A New Body extrude of areas that do not
  touch now makes one body per separate piece, as Fusion does; areas that touch are one body.
  It is still one step in the timeline: editing it keeps each body, deleting it removes them.
- **Split Body split every separate piece of a body.** A body made of separate pieces (from
  older designs) split by a plane through one piece became a body per piece. Now only what the
  splitting tool crosses is split; the other pieces stay as they were.
- **Hidden sketches showed up while picking areas to extrude.** A sketch you hid stays hidden;
  only shown sketches offer their areas (the sketch of an extrude you edit still shows).
- **Clicking another tool sometimes did nothing.** FreeCAD's own commands refused to start
  while another command's panel was open (or, in a sketch, while a drawing tool ran), and the
  click was silently lost. Now the running command ends first (as in Fusion: its panel is
  finished, a sketch tool stops) and the new one starts; if a command really cannot start, a
  message says so. Drop-down menus no longer grey out commands just because another one is open.
- **The snap dot covered the midpoint triangle.** Inside a snap marker (the middle's triangle,
  an end's square) the dot is now small, so the marker stays readable.
- **A cut hidden inside the part could not be seen.** The red preview of a cut now also shows
  through the walls that hide it, fainter, as in Fusion.
- **The Split Body icon** has its blade line in the cut between the two pieces, not at the top.
- **Sketch Move/Copy did not work, or left orange dots behind.** It is now Fission 180's own
  tool, like Fusion's: it opens its MOVE/COPY panel every time (button or M), you pick curves by
  clicking or by dragging a box, and red / green arrows, a turn handle and a ball move them with
  the values shown live (X / Y Distance, Angle, Create Copy, Point to Point). Nothing is left
  behind, and one Ctrl+Z undoes it. Ctrl+V in a sketch hands the pasted curves to it too.
- **Moving or scaling sketch curves keeps them exactly where you put them:** dimensions show the
  new sizes, and ties to curves that stay are loosened instead of pulling them back.
- **A crash when closing a design while a sketch was open** (the right-angle marks read the 3D
  view after it was gone).

### New

- **Sketch Scale has its own panel:** pick curves (a box too), click a base point, and set the
  size as a factor (2, 0.5) or a percentage (150 %), or drag the blue arrow.
- **Sketch Rectangular and Circular Pattern have Fusion's panels:** pick curves by clicking or a
  box, see the copies before OK, drag blue arrows to space them or the white disc to set how far
  a circular pattern goes (360, 180, 90...), and undo the whole pattern in one step.
- **The body Circular Pattern's angle disc** can be dragged in Full too: dragging it turns the
  pattern into an Angle pattern that goes as far round as you drag.
- **Touchpads:** in the 3D view, drag two fingers to move the view, pinch to zoom around the
  pointer; a mouse wheel still zooms as before. Preferences > General > Navigation > Touchpad:
  Auto (default), Off (scrolling always zooms, as before) or On (scrolling always pans).
- **The browser acts on every selected body:** with several selected, a right-click's Hide /
  Show, Opacity, Delete, Remove, Isolate, Find in Window, Physical Material and Appearance apply to
  all of them, and clicking the eye of one hides or shows them all. A right-click no longer
  drops the others from the selection.

### Changed

- **Pattern and Mirror start with Bodies,** like the other body tools: a click on the part takes
  the whole body. Click a step in the timeline to pattern that feature instead.

- **AI: every body and sketch it makes must have a name.** Whatever AI you use (the chat panel or
  an AI app connected to Fission 180), it is told to name what it makes, the making tools take a
  name, and if it leaves something unnamed its next change is refused until it renames it.

## 0.1.0-beta.3.3.6

### New

- **Linux: Update now updates the AppImage itself.** Help > Check for Updates (or the update
  line on Home) > Update now downloads the new AppImage next to the one you run, checks it
  against its checksum, closes Fission 180 (it asks about unsaved designs first), puts the new
  AppImage in place of the old one under the same name and starts it. No terminal, no
  download folder; your menu entry and shortcuts keep working. If the AppImage is in a folder
  Fission 180 is not allowed to change, it says so and opens the release page instead (move
  the AppImage into a folder of your own, such as ~/Applications, and Update now works from
  then on).
  This works from this version on: an AppImage older than 0.1.0-beta.3.3.6 cannot replace
  itself, so download this one by hand once (make it executable, and put it where the old one
  was, under the same name).

## 0.1.0-beta.3.3.5

### Fixed

- **Linux: Fission 180 did not start on up-to-date systems** ("Could not initialize GLX", then
  it closed). The AppImage carried an old copy of a small graphics library (libdrm) that hid
  the newer one your system's graphics driver needs (seen on CachyOS with an AMD Radeon 680M).
  The AppImage now uses your system's copy. Linux users: download the new AppImage and replace
  the old file.
- **A thin line stayed on the 3D view where a dialog had been** (most visible on Linux). It
  was the frame of FreeCAD's empty Tasks area; it has no frame now.

### Changed

- **The toolbar fits narrow windows.** When the window is too narrow for every big icon, each
  group shows as many as fit, taking icons off the fullest groups first; nothing overlaps any
  more. Every command stays in its group's drop-down menu, and the icons come back as the
  window grows.
- **Any command can be taken off the toolbar.** A group's own icons can now be unpinned too
  (Unpin from Toolbar in its three-dot menu, or right-click its icon), and as many commands
  as you like can be pinned. Reset All Toolbar Customization (right-click the toolbar) puts
  everything back as it came.
- **Right-click a command in a drop-down menu** to get its options (Pin to Toolbar or Unpin,
  Change Keyboard Shortcut), the same as its three dots. It no longer runs the command.

### New

- **Interface size** (Preferences > General > Appearance): make the whole window (toolbar,
  panels, text, icons) smaller, for more room for the 3D view, or bigger: 75 % to 150 %, on top
  of your system's own display scaling. It shows the next time Fission 180 starts.

## 0.1.0-beta.3.3.4

### Fixed

- **Trim moved a spline.** When a spline ended on a line (not on its corner) and you trimmed
  that line, FreeCAD cut the line where the spline's hidden control-point circle crossed it,
  not at the spline's end, and tied what was left of the line to that circle, so the spline's
  end shifted. Trim now cuts lines, arcs and circles exactly where the curves crossing them
  are, joins what is left to them (to the spline's end itself when it ends there), and after
  every trim checks that nothing else in the sketch moved, even by a millionth of a
  millimetre. If something would move, the trim is not done and a note says so.
- **Spline points did not snap.** The spline tools now snap like the other tools: to ends,
  middles, centres, quadrants and crossings, to the grid and to the dashed alignment guides,
  with the snap dot. The point goes exactly there, and the spline's ends are joined to the
  point they snapped to.
- **The selected type in Feature Options was orange.** It is the theme's blue now.
- **Trim after the spline's green check.** Starting a tool after a spline now always stops
  FreeCAD's spline tool first, even when its pointer is not on the view. (Trim started from
  the ribbon, with T and from the right-click menu after the check in every test here.)

## 0.1.0-beta.3.3.3

### Fixed

- **OK in the right-click menu still lost a spline and left its orange points.** Fission 180
  decided "a spline is being drawn" from signs that can change while you draw (the mouse
  pointer's shape, the last command, FreeCAD's panel). When one of them said "no" at the
  moment you pressed OK, the spline was thrown away. Fission 180 now remembers the spline
  from your first click, as long as its points are in the sketch: OK in the right-click
  menu, the green check, Enter and Finish Sketch all make it, whatever else changed. And if
  FreeCAD's spline tool ever stops without making the spline, Fission 180 makes it from your
  points a moment later, so no loose points are left behind.
- **The green check beside a spline vanished when the pointer went onto it.** It is now
  placed by the spline's last point in the sketch, so it stays there until you click it.
- **A spline through three points looked like it left a dot behind.** With exactly three
  points, FreeCAD ties the middle one to the curve in a different way; Fission 180 now knows
  that point belongs to the spline (before, it could even be taken into the next spline).
- **Select in the toolbar closed the sketch.** Clicking Select while a sketch tool (Mirror,
  for example) was running left the sketch and went back to the SOLID tab. It now only ends
  the tool; the sketch stays open.

### Changed

- **Box selection in Mirror.** With Objects active, drag a box over the curves: left to right
  takes the curves fully inside the box, right to left takes every curve the box touches (as
  in Fusion). Shift adds to what is picked, Ctrl toggles.
- **Each sketch tool has its own icon.** Every way of drawing a rectangle, circle, arc,
  polygon, slot, spline and line has its own picture in the ribbon, the menus, the
  right-click menu and the Sketch Palette's Feature Options: the shape, with the points you
  click shown in blue.

## 0.1.0-beta.3.3.2

### Fixed

- **A spline could still vanish and leave its points behind.** 0.1.0-beta.3.3.1 fixed Finish
  Sketch, but Fission 180 still worked out "a spline is being drawn" from the last menu
  command. A spline started any other way (from the command search, FreeCAD's own menus),
  or right after the Line tool, was not recognised: the green check then ended the old line
  instead and the spline was thrown away. Fission 180 now also reads FreeCAD's own spline
  panel, the green check always belongs to the spline being drawn, and after every finish
  it checks that the spline really exists. If FreeCAD did not make it, Fission 180 makes it
  from the points you clicked, with its ends joined where you clicked them. Esc cancels a
  spline and now takes all of its points with it, so no dots are ever left behind.
- **Trim left pieces of a line at the corners under a spline.** A spline's control points
  have small helper circles; Trim stopped where they crossed the line, so the ends of a
  rectangle's top stayed behind. Trim (and Extend, Break) now ignore a spline's helpers: the
  piece that lights up is the piece that goes.
- **Command search ran the wrong command.** Typing "Control Point Spline" ran a FreeCAD
  command named "Toggle B-Spline Control Point Weight". The search now knows every tool by
  the name in Fission 180's menus, and the name you typed in full comes first.

### Changed

- **Mirror has Fusion's MIRROR panel.** Pick the Objects (click the curves), click Mirror
  Line's Select and the line (a line, a construction line, an axis or a projected line); the
  copies show where they will be; OK. The copies stay symmetric to the originals (move an
  original and its copy follows), and one Ctrl+Z takes the mirror back. Curves selected before
  Mirror are taken as the Objects.
- **Feature Options in the Sketch Palette.** While a rectangle, circle, arc, polygon, slot or
  spline tool runs, the palette lists its types (for example 2-Point, 3-Point and Center
  Rectangle); a click switches to that type and you go on drawing, as in Fusion.

## 0.1.0-beta.3.3.1

### Fixed

- **Finish Sketch threw away a spline you were still drawing.** If you clicked the points of a
  spline and then pressed the green Finish Sketch check (in the ribbon, the right-click menu or
  the Sketch Palette), the spline vanished and its points were left behind in the sketch. Only
  Enter made it. Finish Sketch now works like OK: the spline is made from the points you
  clicked, then the sketch closes. The same goes for the other tools that can be finished (a
  conic, an Offset with curves picked, a 3D spline).
- **Undoing a spline took two presses of Ctrl+Z.** The first one only took back how its ends
  were joined to other points; the spline stayed. One Ctrl+Z now takes the whole spline back
  (and Ctrl+Y brings it back whole).
- **No 90 degree mark where sketch lines meet at a right angle.** Where two lines meet at 90
  degrees and the sketch keeps it so (an upright line on a level one, or lines made
  perpendicular), a small square corner mark now shows at the corner, also where a line ends on
  the middle of another (a T). It stays the same size when you zoom and hides with **Show
  Constraints** in the Sketch Palette.
- **Fission 180's own sketch tools had no picture beside the pointer.** Trim (the scissors),
  Extend, Break, Fillet, Chamfer, Offset, 2-Point Circle, the tangent circles, Tangent Arc,
  Midpoint Line, 3-Point Rectangle, Edge Polygon, the slots, Conic Curve, Project to Surface,
  Collinear, Concentric, Midpoint, Curvature and the 3D Sketch tools only showed a plain cross.
  They now show the crosshair with the tool's own picture, like the other sketch tools.
- **The window title said "Fission 180 1.1.4".** 1.1.4 is the version of FreeCAD that Fission 180
  is built on, not Fission 180's. The title now says just **Fission 180** (with the design's
  name in front when one is open); Fission 180's own version is on the Home tab.

## 0.1.0-beta.3.3

### The new name: Fission 180

- **SciForge is now Fission 180.** The program, its window title, About box, splash screen,
  icon, menus, messages, installer, Start menu entry and this GitHub page all carry the new
  name, and it has a new logo: a circle splitting in two, with the spark of the split.
- **Nothing of yours is lost.** Designs saved by SciForge open as before (the names SciForge
  saved inside them are renamed when they open; saving writes the new ones). At the first start
  Fission 180 brings over SciForge's settings, shortcuts, Home list, places, AI keys, drawing
  templates and your own materials, and an AI app you connected to SciForge (Claude Desktop,
  Gemini CLI) is connected to Fission 180 instead. The AI connector is Fission 180's own now: a
  Claude Desktop extension made by SciForge no longer connects, so remove it in Claude
  (Settings > Extensions) and add Fission 180's from Preferences > AI.
- **The installer replaces SciForge**: it removes an installed SciForge (only the program, never
  your settings or designs), so you do not end up with two of them.
- The repository moves to `github.com/Luca0422git/Fission-180`; the old addresses keep working.

## 0.1.0-beta.3.2.1

### Fixed

- **Sketch value boxes: the arrow keys moved the view.** While you typed a value in a box
  beside the pointer (a fillet radius, a rectangle's width, a slot...), Left and Right panned
  the view instead of moving the typing cursor. The box now shows a cursor; Left, Right, Home
  and End move it, Backspace and Delete remove the character before or after it, and what you
  type goes in where the cursor is.
- **Picking another sketch tool did not stop the one running.** With Rectangle running,
  clicking Offset (or Mirror, a pattern, Move/Copy, Scale or a constraint) left Rectangle
  going: your clicks drew a rectangle instead of picking curves. Any sketch tool now replaces
  the one before, as in Fusion.
- **Sketch Fillet: several corners at once, and corners show when you point at them.** Click a
  corner, then more corners, then type the radius and press Enter: they are all rounded with
  the same radius in one step (one radius dimension; the others stay equal to it). With the
  pointer on a corner, both of its lines light up, the rounding it would get shows, and a dot
  sits on the corner. Enter with nothing typed now makes the fillet at the size shown.
- **Sketch Offset had no dialog and always took the whole chain.** Offset (O) now opens an
  OFFSET panel like Fusion's: untick **Chain Selection** to offset just one line (or pick
  several lines one by one; a click on a picked line drops it), choose **One Side** or
  **Symmetric** (both sides at once), **Flip** to change the side, type or drag the distance,
  then OK or Enter. Corners stay sharp (a rectangle offset is a bigger rectangle, not a rounded
  one), and the distance stays a dimension you can double-click and change later.
- **Snapping had no clear feedback.** While drawing, a white dot now shows exactly where the
  point will land when it snaps: on an end, a middle, a centre, a crossing, or on a line or
  curve.
- **A line at 90 degrees did not stay at 90 degrees when it ended on a curve.** Drawing a line
  straight out from another line (or level, or upright) onto an arc or circle used to end it
  wherever the pointer touched the curve, a degree or two off. The line now keeps its 90
  degrees (or level, or upright) and ends exactly where that meets the curve, with the
  constraints that keep it so.
- **Align was way off after splitting a body.** When you split a body with one of the XY / XZ
  / YZ planes, moved a piece and aligned it back, a click on the cut face could pick the plane
  drawn in the same place instead (or do nothing), and aligning to one of those planes threw
  the piece to the centre of the design or flipped it into the other piece. A click on the cut
  face now picks the face, so the piece goes back exactly where it was, and aligning to a plane
  just slides the piece straight onto it, keeping its side (Flip puts it on the other side).
- **A second click in the browser now renames.** Click a body, sketch or component (or another
  row that can be renamed) that is already selected, wait a moment, and its name opens for
  typing, as in Fusion and Windows Explorer. A quick double-click still edits the sketch or
  activates the body; clicks on the eye or the icon do what they always did.
- **A "Body" showed in the browser before anything was solid.** Starting a sketch in a new
  design listed a body although there were none yet (Fission 180 makes one to hold the sketch).
  It is no longer listed; it appears with your first extrude, as in Fusion. The sketch still
  shows under Sketches.

## 0.1.0-beta.3.2

**A full build after 0.1.0-beta.3.1.3.** The Linux AppImage needed a change in how it is
packed, so this version comes as a new installer: Fission 180's **Update now** downloads and runs
it (the AppImage: download the new one).

### Fixed

- **Renaming: the new name could end up after the old one.** Right after Rename (a timeline
  step or group, or a row in the browser) the 3D view takes the keyboard for a moment; the name
  field took it back, but the old name was no longer selected, so what you typed went after it
  ("Extrude 2Boss" instead of "Boss"). The old name now stays selected, and typing replaces it.
- **Closing a design could crash Fission180** in two cases: when its drawing was the tab you were
  looking at, and when a dialog with drag arrows (such as Point Probes on simulation results)
  was still open. Both close cleanly now.
- **Timeline playback went on after a command.** If you pressed Play on the timeline, then
  started a command (E for Extrude, say) and cancelled it quickly, the playback kept going and
  the design moved on under you. Starting a command now stops the playback at once, as in
  Fusion.

### Under the hood

- Fission 180's own tests now wait for what the program is doing instead of for fixed times, so
  they give the same result on every computer; they found the bugs above.

## 0.1.0-beta.3.1.3

### Fixed

- **Pan and orbit stopped working after dragging a component.** After you moved a component by
  dragging it in the 3D view (Component Drag), a middle-drag no longer panned and Shift +
  middle-drag no longer orbited, until you clicked an empty part of the view. FreeCAD's
  navigation saw the drag's mouse press but not its release, so it thought the left button was
  still held. It now gets the release too (without selecting anything), and panning and
  orbiting work right away.
- **The ViewCube could stay stuck to the mouse.** If the mouse button was let go somewhere the
  cube did not notice (for example as the window lost the mouse), the cube went on turning the
  view as the mouse moved, with no button held. A move without the button now ends the drag.

## 0.1.0-beta.3.1.2

### Fixed

- **Updating to a new full version could leave you with no Fission 180 (Windows).** If you had
  connected Fission 180 to Claude Desktop (or Gemini CLI, Claude Code), that app keeps Fission 180's
  AI connector running, a program from Fission 180's own folder. The installer deleted every file
  it could, stopped at the connector's files ("Failed to remove ... no files are in use") and
  gave up, with half of Fission 180 gone. Now the installer first stops the AI connector (it asks;
  the AI app starts it again the next time it opens), says which other program is still using
  the folder and lets you close it and click Retry, and only then replaces the old Fission 180, in
  one step: if anything still holds a file, nothing has been removed and your Fission 180 keeps
  working. Uninstalling stops the connector too. This version's installer has the fix; it is
  what **Update now** runs when you come from 0.1.0-beta.3 or older.

## 0.1.0-beta.3.1.1

### Fixed

- **Sketch Text: the TEXT panel was see-through.** In the floating panel on the right, a click
  on the Text box went through to the sketch behind it, so typing stopped working. The panel
  (and Measure's box in a sketch) now has its own background and takes the click.
- **Sketch Text: words stay inside the box you drew.** A word that runs past the frame's right
  edge goes on the next line (a word longer than the whole frame is broken). If the lines need
  more height than the frame has, the dialog says so. Texts in designs made before this keep
  their single line until you edit them.
- **Joint: OK right after picking a Type left the part moving.** The Joint dialog plays the
  new motion once when you pick a type (Revolute, Slider...). If OK came at the very moment
  that preview was about to start (easiest on a busy computer), it started after the dialog
  had closed: the part swung on its own, could stay a little turned, and Ctrl+Z no longer
  put it back. The preview now never starts once the dialog is closed.

## 0.1.0-beta.3.1

**A full build after beta 3, for VEX robots.** The program itself was built again with one
change to FreeCAD's own code, so it comes as a new installer: Fission 180's **Update now**
downloads and runs it (the AppImage: download the new one).

### Improved

- **Selectable/Unselectable** (right-click a body, mesh body or component in the browser, like
  Fusion): it stays visible but can no longer be clicked in the 3D view, so the screws and
  parts around a big frame are easy to pick. A small red mark on its icon shows it; the same
  entry turns it back. An unselectable component covers every body in it. Saved with the
  design, one Undo step; the browser still selects it.
- **Big assemblies open faster**: FreeCAD made a placement indicator (the axis cross of Show
  Placement) for every part and origin plane when a design opened, about 8 seconds of a
  300-part robot; it is now made only when someone turns Show Placement on.

## 0.1.0-beta.3

**The third beta.** Three new things: **stress simulation** (Fusion's Simulation workspace with
its Static Stress study, solved on your own computer), **Auto Timeline** (an AI turns a part
without a timeline, such as a STEP file or a simple mesh, into a real part with timeline
steps you can edit), and **VEX robotics assemblies** (snapping to the centre of square holes,
many STEP parts at once, Duplicate With Joints, and big assemblies much faster). Nothing in the
compiled program changed: if you have 0.1.0-beta.2 or later, **Update now** only replaces
Fission 180's own part.

### Simulation (Static Stress)

- **Workspace > Simulation** opens Fusion's SIMULATION workspace with its **SETUP** and
  **RESULTS** tabs; your studies are saved in the design, and **Design** takes you back.
- **New Simulation Study**: Static Stress. Fusion's other study types are listed greyed (they
  are not in Fission 180 yet). A study can be cloned (right-click > Clone Study) for another load
  case.
- **Study Materials** (try another material in the study only; yield or ultimate strength for
  the safety factor), **Study Settings** (mesh size, element type, adaptive mesh refinement,
  keep the results in the file or not), **Structural Constraints** (Fixed, Pin, Frictionless,
  Prescribed Displacement), **Structural Loads** (Force along the face, at an angle or along a
  direction; Pressure; Moment; Bearing Load; Remote Force; gravity, with Edit Gravity),
  **Automatic Contacts** (bodies that touch are bonded), **Local Mesh Control**, **Generate
  Mesh**, **DOF View** (arrows for every way a part could still move), **Load Case
  Attributes**, and **Pre-check** with a traffic light and a **Repair** button that opens what
  to fix. Every setup change is one Undo step; the values follow the design's units (mm, in...).
- **Solve runs on your own computer** (Fusion uses Autodesk's cloud), in the background: you can
  keep working, and **Cancel** stops it at any moment. **Job Status** lists your solves.
- **RESULTS**: the part coloured by **Safety Factor** (red is weak), von Mises and principal
  stresses, displacements and strains, with a legend you can change, units, **deformation scale**
  and **Animate** (save it as a GIF), **min / max** tags, **Surface** and **Point Probes**,
  **Slice Plane**, **Iso-surface**, **Reaction Force**, **Results Details** with a plain verdict
  ("meets the safety factor target", with the weakest body named), **Compare** up to four studies
  side by side, **Convergence Plot**, and a **Report** (a web page with the setup, the numbers and
  pictures). Right-click on the results for the results tools.
- **Out of date**: change the design or the setup after solving (a hole moved, a part turned)
  and the results say so; **Solve Again** brings them up to date.
- **Checked against hand calculations** (over 300 checks, on Linux and on Windows): beams,
  plates, tubes in torsion, gravity, two glued materials, pins and bearings, inch parts, very
  small and very large parts: within a few percent at the default mesh, and the reaction
  forces add up to the loads exactly. Thin walls get a note asking for a finer mesh, which
  then lands within about 1 %.
- **The AI can run studies too**: "hold the holes, push 1000 N on the top, solve and tell me
  the safety factor".

### Auto Timeline (AI)

- **Right-click a body > Rebuild with Timeline (AI)...** (also on the 3D view's right-click and in
  UTILITIES > AI). The part becomes a faint reference; a new body takes the rebuild. If
  Fission 180's chat has an AI set up, it opens with a ready message (you press Send); otherwise the
  message is copied for your AI app (Claude Desktop, Gemini CLI...).
- Fission 180 reads the part for the AI: its base shape and profile, holes (counterbores,
  countersinks, patterns), pockets, bosses, fillets, chamfers, revolved parts, and gives a step-by-
  step plan in Fusion's order. The AI builds it with the normal tools, so every step is a real
  timeline step, and checks itself after each one. The result really is parametric: make the
  rebuilt plate thicker and its pockets and holes move with its top face.
- **Compare with Reference** (UTILITIES > AI) shows how close the rebuild is: missing material in
  red, extra in green, and what to do next in words. **Finish Rebuild** gives the new part the
  original's name, place, material and spot in the timeline; joints, grounds and patterns that
  used the original move onto the rebuild (a VEX part keeps its joints). **Stop Rebuild...**
  gives a rebuild up. A design saved half way carries on when you open it again.
- Simple meshes (STL, OBJ, 3MF; closed, up to 10,000 triangles) work too. What Fission 180 cannot
  read (free-form surfaces, threads, raised or engraved text) is named, never guessed.

### VEX robotics and big assemblies

- **Square-hole centres**: in Joint, Joint Origin, As-built Joint, Align and Duplicate With
  Joints, a blue dot shows at the centre of any hole (square, hex, slot, the motor's square
  socket) under or near the mouse, and along a hole's walls. Fusion does not have this; VEX
  teams add points by hand there.
- **Ctrl** keeps the face you are on while you reach for its edge; **Shift** turns Align's dots
  off.
- **Insert STEP takes many files at once** (each becomes a part, laid out in a row, one Undo for
  all), the **Data Panel** uploads several files and drags STEP parts into the design, and
  **inserting the same file again** makes another copy of the same part ("screw:2"); a drawing's
  parts list counts the copies. Delete the first copy and the next one simply becomes the part.
- **Duplicate With Joints** (ASSEMBLE): click hole after hole to put more screws (with their nuts)
  in, each jointed like the first.
- **Big assemblies are much faster**: a 300-part robot opens in about 28 seconds (it took over
  two minutes), hovering a rail with 245 holes is instant, and driving a joint is live.
- **Aluminium AlMg3 (5754)** in the materials: the alloy next to the 5052 VEX metal is made
  of, so a stress test of a VEX part reads a realistic safety factor.
- A page for teams: [docs/fission180/vex.md](docs/fission180/vex.md).

### Fixed

- **Designs in inches:** a plain number typed into a dialog (Offset 1.5) or into a sketch's
  dimension or value box (a circle 1 across) was taken as millimetres. It is now in the
  design's units everywhere; type "20 mm" to give millimetres.
- **Closing a design while a tool waited for a click** (Extrude, Hole, Fillet, Offset...) left
  that tool's Undo step open: the next design's first edit went into it, and Undo then took
  back two edits at once under the other design's tool name. Fixed for every tool.

### Known problems

The list is in [docs/fission180/known-issues.md](docs/fission180/known-issues.md). New in this beta:
simulation does Static Stress only (one load case per study, bonded contacts only); opening a
300-part robot still takes about half a minute; Auto Timeline reads prismatic and turned parts,
not free-form ones.

## 0.1.0-beta.2.2

### Fixed

- **A joint lost its face when a later step changed the body.** A fillet (or another step)
  added after a joint renumbered the body's faces: the joint went red ("?Face6") and its part
  could jump. The joint now finds its face, edge or point again by its shape and place and
  keeps working. This is the likely cause of "deleting a joint breaks the body": deleting a
  joint itself (browser right-click, the Delete key, the timeline, Del in the 3D view) was
  tested every way and leaves both bodies exactly as they were, with their fillets still
  editable. If it still happens to you, please send the design.

### Improved

- **Drag a joint to set its limits.** In Edit Joint Limits (or the Joint dialog's Motion tab)
  a handle stands on the joint: a disc round its axis for a turn, an arrow for a slide. Drag
  it, or drag the moving part itself, and the joint moves with you. Tick Minimum, Maximum or
  Rest (or click into its box) and that value follows the drag. A faint amber ghost of the
  part shows where Minimum and Maximum are. OK keeps it as one undo step; Cancel puts
  everything back.
- **Hover a hidden body in the browser** and a faint see-through ghost of it shows in the 3D
  view (also hidden components and mesh bodies). Nothing about the body changes.
- **Fillet and Chamfer arrows are diagonal**, like Fusion's: the arrow stands on the middle of
  the round or bevel and points out of the part halfway between the two faces (Equal Distance
  chamfers, variable-radius points and Chord Length too). Two Distances keeps one arrow on
  each face.

## 0.1.0-beta.2.1

**A patch of 0.1.0-beta.2.** Only Fission 180's own files changed: **Help > Check for Updates >
Update now** installs it in about a minute.

### Fixed

- **Create Sketch on a face that a later step changed** (a Draft, a fillet or chamfer round
  it, Press Pull) showed the face's outline from before that step, so the purple outline was
  too big or in the wrong place. It now shows the face as it is. Suppressing or deleting that
  step later leaves the sketch and what you built on it in place, and the outline follows.
  Sketches made before this patch keep the outline they got: make them again to get the right
  one. (In 0.1.0-beta too.)
- **Hole > From Sketch** no longer drills at the circles of the face the sketch is on (a hole
  already in the face, a boss standing on it), only at the points and circles you drew.

## 0.1.0-beta.2

**The second beta.** Two new tabs, a complete SURFACE tab, a Data Panel like Fusion's, and a big
round of work on speed and on Fission 180 explaining itself. If you have 0.1.0-beta, **Update now**
only has to replace Fission 180's own part: the compiled program has not changed.

### New tabs and tools

- **SHEET METAL tab**: sheet metal rules (thickness, bend radius, K-factor, reliefs; a library
  and rules kept in the design), **Flange** (one command for base, contour and edge flanges),
  Bend, Hem (six kinds), Join by Bend, Corner Closure, Lofted Flange, sheet metal Fillet and
  Chamfer, Convert to Sheet Metal, Rip, Unfold and Refold, and **Create Flat Pattern** with
  **Export DXF** (bend lines on their own layers). Drawings get a Bend Table and Bend Notes.
- **PLASTIC tab**: plastic rules for each component (a library of 16, including FDM PLA and
  PETG) that Shell, Draft, Rib, Web and thin Extrude follow; Boss (with its screws), Rest, Rule
  Fillet, Snap Fit, Lip and Groove, and **Design Advice**.
- **The SURFACE tab is complete**: more of Fusion's options in Extrude, Revolve, Sweep, Loft,
  Patch, Offset, Untrim, Extend, Stitch, Trim and Ruled; SOLID's modify tools work on surface
  bodies (Fillet, Chamfer, Press Pull, Split Face, Merge, Replace Face, Move/Copy, Align, Scale,
  Pattern, Mirror); Environment Map analysis; Isoparametric Curve in sketches.
- **Draft takes curved and free-form walls** (splines, ellipses), not only flat and round ones.

### Designs, files and the browser

- **A Data Panel like Fusion's**: cards with pictures, search, sort, list or grid, and details
  with a design's versions and where it is used. **Drag a design into an open design** to
  insert a copy; drag files from your file manager onto the panel to add them.
- **Delete a design** from Home (the **...** on a tile, or the Delete key) and from the Data
  Panel. It goes to a trash folder in the same place, never deleted for good.
- **Opacity Control**: right-click a body or component in the browser.
- **Hovering over a body in the 3D view lights its row in the browser.**
- **Export and import reports**: after an export, a short card says what that file format does
  not keep; after an import, what did not come in.
- **Drawing PDFs** with layers you can switch on and off and text you can search.

### Faster, and it explains itself

- **Dragging never waits for the model**: Draft, Fillet, Chamfer, Shell, Press Pull and Extrude
  show a live picture while you drag; the exact result follows when the mouse rests.
- **Editing an earlier step rolls back the later ones while you edit**, as in Fusion.
- **Values stop at the limit**: Fillet, Chamfer, Draft, Shell, Press Pull, Thicken, a tapered or
  thin Extrude, Revolve, Coil, Pipe, Torus, Gear and sketch fillets stop at the largest value
  that works and say so, instead of failing.
- **Sketches explain themselves**: a conflict names the constraints involved and rings them in
  red; a padlock marks fully constrained sketches in the browser and the timeline, and the
  Sketch Palette says how many are left to define.
- **Big designs**: the browser and timeline re-read the design only after a change, and Undo /
  Redo on big parts take about a second instead of many.

### AI

- **117 AI tools** (there were 16), the same for the chat panel and for AI apps you connect,
  including tools the AI uses to check its own work (inspect the design, find geometry, check
  for problems, render a picture, compare two states), and a documentation library it can
  search.
- **Not yet**: the AI cannot use the new SHEET METAL and PLASTIC tabs, nor the SURFACE tab's
  Fillet, Chamfer, Press Pull, Delete and Merge on surface bodies. Its tools for them come
  next.

### Fixed

- **A crash when a design with a drawing closed** while the mouse pointer was on a view of
  the drawing sheet (closing with the keyboard, or the AI closing the design). It was in
  0.1.0-beta too.

### Known problems

The list is in [docs/fission180/known-issues.md](docs/fission180/known-issues.md). New in this beta:
the SHEET METAL and PLASTIC tabs are the least used parts of Fission 180 so far, and the AI cannot
use them yet.

## 0.1.0-beta

**The first public beta.** Fission 180 is parametric CAD that works the way people who know Fusion
expect it to, free and open source, built on FreeCAD 1.1.4. It is a beta: every feature is tested
by driving the real program, but it has had little use by anyone but its author, so expect rough
edges (read the known issues).

### What you can do

- **Design the Fusion way**: the ribbon (SOLID, SURFACE, MESH, UTILITIES, and SKETCH while
  sketching), the browser, the timeline with a rollback marker, the navigation bar and ViewCube,
  the `S` command search, Fusion's keys and mouse. Dark look by default, a light look in
  Preferences. Home tab with your recent designs, places and a design picture for each.
- **Sketches** with the sketch palette: lines, rectangles, circles, arcs, polygons, slots,
  splines, text; the Sketch Dimension tool; automatic constraints and snapping guides; trim,
  offset, mirror, patterns and more.
- **Solid modeling**: Extrude (all start and extent types, taper, thin), Revolve, Sweep, Loft,
  Rib, Web, Emboss, **Press Pull** (faces, edges, fillet faces, with a draggable arrow), Fillet
  and Chamfer, Shell, Draft, Scale, Combine, Split Body and Split Face, Replace Face, Move/Copy
  and Align, Hole and Thread (simple, counterbore, countersink, tapped, modeled threads),
  primitives (box, cylinder, sphere, torus, coil, pipe), gears, mirror and rectangular, circular
  and path patterns of features, faces and bodies.
- **Components and joints**: components, moving and copying them, rigid, revolute, slider,
  cylindrical, pin-slot, planar and ball joints, as-built joints, joint motion limits, joint drives.
- **Surfaces**: patch, stitch, unstitch, trim, extend, ruled, boundary fill, thicken, delete face.
- **Mesh**: insert, tessellate, repair, reduce, remesh, plane cut, separate and combine, face
  groups, direct edit.
- **Drawings**: base, projected, section, detail and broken views, dimensions with tolerances,
  balloons and parts list, export to PDF and DXF.
- **3D printing**: send to a slicer or export 3MF / STL; **hardware library** (screws, nuts, washers, heat-set inserts, magnets);
  insert STEP, DXF, SVG, canvas pictures, meshes; export everything to open formats.
- **Inspect**: measure, interference, section analysis, curvature, zebra and draft analysis,
  center of mass, construction planes, axes and points.
- **Parameters** you can use in every number field, and **version history** for each design.
- **AI features, off unless you use them**: a chat panel where you connect your own Claude,
  ChatGPT, Gemini or local (Ollama, LM Studio) key and ask it to build; and a connector so AI
  apps such as Claude Desktop can build in Fission 180 (off until you switch it on in Preferences,
  asks you before the first change in each session, every step is one Undo).
- **FreeCAD Tools**: FreeCAD's own workbenches one click away, with a "Back to Fission 180" bar.
- **An example design**: a Raspberry Pi 5 case, built with Fission 180, in
  [docs/fission180/examples/pi5-case](docs/fission180/examples/pi5-case/README.md).

### New in the way you get and look after Fission 180

- **Windows installer and portable download, and a Linux AppImage**, from the
  [Releases page](https://github.com/Luca0422git/Fission-180/releases). Fission 180 installs next to
  FreeCAD without touching it (its own settings folder, own installer entry).
- **Help > Report a Problem**: one dialog that gathers the useful details (versions, graphics
  card, recent Fission 180 messages, the last crash log) with your name and folders removed. You
  see everything first, then Save it, Copy it, or Open it on GitHub in your browser. Nothing is
  uploaded by Fission 180.
- **A crash log**: if Fission 180 closes unexpectedly, the next start shows a one-line note on Home
  with a button to report it.
- **Help > Check for Updates**, and a quiet check when Fission 180 starts (at most once a day, off in
  Preferences > General). A new version shows as an **update icon in the top right** of the window
  (next to the search button; it stays until you update) and as one line on Home with **Update
  now**, **What's new** and **Later**. Nothing is installed without your click.
- **A one-line welcome** on Home the first time you start it. It can be closed for good.
- **Version 0.1.0-beta** shown quietly on Home, in Fission 180 > Diagnostics, on the splash and in
  Help > About.
- **Privacy**: no accounts, no telemetry; the update check and the AI features you connect are
  the only things that go online ([docs/fission180/privacy.md](docs/fission180/privacy.md)).

### Known problems

The list is in [docs/fission180/known-issues.md](docs/fission180/known-issues.md). The ones to know
before you start: Windows will show "Windows protected your PC" for the unsigned installer
(the exact clicks are in the release notes and in the README); Press Pull is still work in
progress on complex curved shapes; Fission 180 has no macOS version and is English only.
