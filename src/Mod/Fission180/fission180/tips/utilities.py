# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the UTILITIES tab (wave 8, builder tips-sketch-drawing).

One entry per command id of the UTILITIES tab. The format is the one of
docs/fission180/dev/briefs/tips.md: summary, what, steps, tips, picture (a PNG in
fission180/icons/tips/, made by tools/fission180/tip_pictures_utilities.py: most of these
are the command's own dialog, as Fission 180 shows it).

The texts describe what Fission 180 does (export_ui.py, ai_*.py, rebuild_ui.py, versions_ui.py
and the rest, read and tried), in plain words for a beginner. Pure data: no FreeCAD, no Qt."""

from ..i18n import tr

TIPS = {
    # ------------------------------------------------------------------ MAKE
    "Fission180_3DPrint": {
        "summary": tr("Send the bodies straight to your slicer, or save a 3MF or STL file."),
        "what": tr("Turns the bodies into a mesh and opens it in your slicer (PrusaSlicer, Bambu "
        "Studio, OrcaSlicer, Cura...) ready to slice, or saves the file. Use it when the part "
        "is ready to print."),
        "steps": [
            tr("Pick the bodies under Selection."),
            tr("Pick the slicer under Send to (or save the file only)."),
            tr("Check the Format and the Refinement (finer means smoother and bigger)."),
            "Click OK.",
        ],
        "tips": [
            tr("Preferences > 3D Print sets the slicer to use every time."),
        ],
        "picture": "util_3d_print.png",
    },
    "Fission180_Export": {
        "summary": tr("Save the design, some bodies or a component as STEP, IGES, STL, 3MF, OBJ, FBX and more."),
        "what": tr("Writes a file other programs can open: STEP keeps exact solids and components "
        "for other CAD programs, STL, 3MF and OBJ are meshes for printing and rendering, and "
        "a sketch can be saved as DXF."),
        "steps": [
            tr("Pick what to export: the whole design, selected bodies or a component."),
            tr("Pick the Type (the file format) and the Unit Type."),
            tr("Check the Name and the Location."),
            tr("Click Export."),
        ],
        "tips": [
            tr("Select a sketch first to export it as DXF for a laser cutter."),
            tr("Export Everything writes all formats at once."),
        ],
        "picture": "util_export.png",
    },
    "Fission180_ExportEverything": {
        "summary": tr("Save the whole design as STEP, STL, 3MF, OBJ and a picture, in one go."),
        "what": tr("Writes every common format of the design into a folder beside the design file, "
        "with a picture and a short read-me, then opens the folder. Use it to share or back "
        "up a design for any program."),
        "steps": [
            tr("Save the design first (otherwise you are asked for a folder)."),
            tr("Click Export Everything: the files are written and the folder opens."),
        ],
        "tips": [
            tr("A message says what each format leaves out (colours, components...)."),
        ],
        "picture": "util_export_everything.png",
    },
    # ------------------------------------------------------------------ ADD-INS
    "Fission180_ScriptsAddIns": {
        "summary": tr("Run, create and edit scripts and add-ins; pick which run at start-up."),
        "what": tr("Lists the Python scripts and add-ins Fission 180 knows. Scripts automate "
        "repeated work; add-ins add commands of their own. Tick Run on Startup for those to "
        "start with Fission 180."),
        "steps": [
            tr("Pick a script or add-in in the list (Search narrows it)."),
            tr("Click Run, or Edit to change it."),
            tr("Click Create for a new one, or + to add one from another folder."),
        ],
        "tips": [
            tr("Get Add-Ons opens FreeCAD's Add-on Manager."),
        ],
        "picture": "util_scripts.png",
    },
    "Std_AddonMgr": {
        "summary": tr("FreeCAD's Add-on Manager: install workbenches and macros made by others."),
        "what": tr("Browses the community's FreeCAD add-ons (workbenches and macros) and installs, "
        "updates or removes them. Use it for tools Fission 180 does not have, such as "
        "fasteners or gears libraries."),
        "steps": [
            tr("Search or browse the list of add-ons."),
            tr("Pick one and click Install."),
            tr("Restart Fission 180 when asked."),
        ],
        "tips": [
            tr("Installed workbenches open through FreeCAD Tools."),
        ],
        "picture": "util_addon_manager.png",
    },
    # ------------------------------------------------------------------ AI
    "Fission180_AIPanel": {
        "summary": tr("Open the AI panel: chat, your AI apps, AI control on or off."),
        "what": tr("Shows the AI panel at the side: a chat with an AI that builds in this design, "
        "the AI apps you added, the AI control switch and what the AIs did. Nothing reaches "
        "an AI until you set one up."),
        "steps": [
            tr("Click AI to open the panel (again to close it)."),
            tr("Switch AI control on to let AI apps work in Fission 180."),
            tr("Use the Chat tab, or + Add an AI under Your AIs."),
        ],
        "tips": [
            tr("The Activity tab lists every AI step; Undo last AI step takes one back."),
        ],
        "picture": "util_ai_panel.png",
    },
    "Fission180_AddAI": {
        "summary": tr("Let Claude Desktop, Gemini CLI or another AI app build in Fission 180."),
        "what": tr("Sets up an AI app on this computer so it can see and build your design through "
        "Fission 180. Setting one up switches AI control on; Remove takes Fission 180 out of "
        "the app again."),
        "steps": [
            tr("Pick the AI app: Claude Desktop, Gemini CLI or another app."),
            tr("Click Set up (or copy the command line for another app)."),
            tr("Restart the AI app, then ask it for a part."),
        ],
        "tips": [
            tr("The app's settings file is backed up before it is changed."),
        ],
        "picture": "util_add_ai.png",
    },
    "Fission180_AIChat": {
        "summary": tr("Chat with an AI that builds in Fission 180, with your own key."),
        "what": tr("Opens the AI panel on its Chat tab. Pick an AI (Claude, ChatGPT, Gemini or a "
        "local model), give it your key once, and ask for parts or changes in plain words."),
        "steps": [
            tr("Pick the AI and paste your key (or a local model's address); Save key."),
            tr("Type what you want, such as a 40 x 30 x 10 block with a 6 mm hole."),
            tr("Click Send and watch the steps appear in the timeline."),
        ],
        "tips": [
            tr("Every AI step can be undone with Ctrl+Z."),
        ],
        "picture": "util_ai_chat.png",
    },
    "Fission180_AIActivity": {
        "summary": tr("See what AI apps did in Fission 180, and undo the last AI step."),
        "what": tr("Opens the AI panel on its Activity tab: every call an AI made, newest first, "
        "with its answer; errors are red. Use it to check what an AI changed."),
        "steps": [
            tr("Click AI Activity."),
            tr("Read the list; click Undo last AI step to take the newest one back."),
        ],
        "tips": [
            tr("Switch AI control off at the top to stop AI apps at once."),
        ],
        "picture": "util_ai_activity.png",
    },
    "Fission180_RebuildWithTimeline": {
        "summary": tr("Have an AI rebuild an imported or mesh body as real timeline steps."),
        "what": tr("Keeps the selected body (an imported STEP body, a mesh...) as a reference and "
        "asks an AI to rebuild it as sketches and features you can edit. Fission 180 writes "
        "the message for the AI."),
        "steps": [
            tr("Select the body to rebuild."),
            tr("Click Rebuild with Timeline (AI)..."),
            tr("Read the message for the AI and press Send in the chat (or paste it in an AI app)."),
            tr("Use Compare with Reference to check, then Finish Rebuild."),
        ],
        "tips": [
            tr("Also on the body's right-click menu."),
        ],
        "picture": "util_rebuild.png",
    },
    "Fission180_CompareReference": {
        "summary": tr("See how far the rebuild is from the original: missing red, extra green."),
        "what": tr("Compares the rebuilt body with the original: how much they match, the volumes, "
        "the faces matched and the largest gap. The 3D view shows missing material red and "
        "extra material green."),
        "steps": [
            tr("Click Compare with Reference while a rebuild is going on."),
            tr("Read the window; look at the red and green in the 3D view."),
            tr("Click Compare Again after changes, or Close."),
        ],
        "tips": [],
        "picture": "util_compare.png",
    },
    "Fission180_FinishRebuild": {
        "summary": tr("End the rebuild: it takes the original's name and place."),
        "what": tr("The rebuilt body replaces the original: its name, component, place and what "
        "used it (joints, sketches, drawings). The original is deleted or kept hidden."),
        "steps": [
            tr("Click Finish Rebuild."),
            tr("Choose Delete the original body or Keep the original, hidden."),
            tr("Click Finish."),
        ],
        "tips": [
            tr("A rebuild that does not match yet keeps the original by default."),
        ],
        "picture": "util_finish_rebuild.png",
    },
    "Fission180_StopRebuild": {
        "summary": tr("Give the rebuild up: the original is shown again as it was."),
        "what": tr("Stops a rebuild. The original body comes back as it was; the rebuilt body and "
        "its steps are deleted, or kept as a body of its own."),
        "steps": [
            tr("Click Stop Rebuild..."),
            tr("Choose to delete the rebuilt body or keep it."),
            tr("Click Stop Rebuild."),
        ],
        "tips": [],
        "picture": "util_stop_rebuild.png",
    },
    # ------------------------------------------------------------------ FREECAD
    "Fission180_FreeCADTools": {
        "summary": tr("Switch to one of FreeCAD's own workbenches; your designs stay open."),
        "what": tr("Fission 180 is built on FreeCAD. This opens FreeCAD's own interface with one of "
        "its workbenches (Part Design, TechDraw, FEM...), for a tool Fission 180 does not have "
        "yet."),
        "steps": [
            tr("Click FreeCAD Tools and pick a workbench."),
            tr("Use its menus and toolbars."),
            tr("Click Back to Fission 180 to return to the ribbon."),
        ],
        "tips": [],
        "picture": "util_freecad_tools.png",
    },
    # ------------------------------------------------------------------ UTILITY
    "Fission180_Preferences": {
        "summary": tr("Change how Fission 180 works: navigation, units, history, graphics, AI."),
        "what": tr("Opens Fission 180's preferences: the mouse navigation, the units of new "
        "designs, design history, materials, graphics, keyboard shortcuts, AI and 3D Print. "
        "Changes are kept between sessions."),
        "steps": [
            tr("Pick a page on the left (General, Graphics, Default Units...)."),
            tr("Change the settings."),
            "Click OK.",
        ],
        "tips": [
            tr("Keyboard Shortcuts lists every command's key in one place."),
        ],
        "picture": "util_preferences.png",
    },
    "Fission180_FilesSettings": {
        "summary": tr("Set the project folder, how often recovery copies are written, and versions."),
        "what": tr("Chooses where new designs are saved, how often Fission 180 writes a recovery "
        "copy of your open designs, whether every save asks for a version description, and "
        "whether versions are kept with git."),
        "steps": [
            tr("Choose the Project folder."),
            tr("Set Recovery copy every (minutes)."),
            tr("Tick the version options you want; OK."),
        ],
        "tips": [],
        "picture": "util_files_settings.png",
    },
    "Fission180_VersionHistory": {
        "summary": tr("See the saved versions of this design; open, compare or promote one."),
        "what": tr("Every save makes a new version. This lists them with their descriptions; open "
        "an old one read-only, compare it with the newest, mark it as a milestone, or make it "
        "the newest again."),
        "steps": [
            tr("Click Version History in a saved design."),
            tr("Pick a version in the list."),
            tr("Click Open, Compare, Promote or Mark as Milestone."),
        ],
        "tips": [
            tr("Milestones only hides the everyday saves."),
        ],
        "picture": "util_version_history.png",
    },
    "Fission180_RecoverDocuments": {
        "summary": tr("Open the recovery copies kept when Fission 180 did not close properly."),
        "what": tr("Fission 180 writes recovery copies of open designs every few minutes. After a "
        "crash this lists them so you can get your unsaved work back."),
        "steps": [
            tr("Click Recover Documents."),
            tr("Tick the designs to open."),
            tr("Click Recover (or Delete to throw the copies away)."),
        ],
        "tips": [
            tr("Later keeps the copies for next time."),
        ],
        "picture": "util_recover.png",
    },
    "Fission180_FindDesign": {
        "summary": tr("Say where an inserted or derived design is now, when its file has moved."),
        "what": tr("A design keeps the designs it uses by the place of their files. When such a file "
        "was moved or renamed outside Fission 180, the part keeps its last shape and no longer "
        "follows. This looks for the file and connects it again."),
        "steps": [
            tr("Click Find Design (or right-click the component or the Derive)."),
            tr("Check the file found for each design, or choose one."),
            tr("Click Connect, then save the design."),
        ],
        "tips": [
            tr("Move and rename designs in the Data Panel: the designs that use them follow by "
            "themselves."),
        ],
        "picture": "util_find_design.png",
    },
    "Fission180_SaveAs": {
        "summary": tr("Save the design as a new design in another place or under another name."),
        "what": tr("Makes a separate copy of the design, starting at version 1, in the folder and "
        "under the name you choose. The original stays as it was."),
        "steps": [
            tr("Click Save As."),
            tr("Click the project or folder to save in, and type the name."),
            tr("Click Save."),
        ],
        "tips": [
            tr("Ctrl+S saves the next version of the same design instead."),
        ],
        "picture": "util_save_as.png",
    },
    "Fission180_Diagnostics": {
        "summary": tr("Show the program's versions and any command Fission 180 could not find."),
        "what": tr("Lists the versions of Fission 180, FreeCAD and their libraries, and anything "
        "missing. Copy it into a problem report so the cause is found faster."),
        "steps": [
            tr("Click Fission 180 Diagnostics."),
            tr("Click Copy, then paste the text where you report the problem."),
        ],
        "tips": [
            tr("Report a Problem adds this for you."),
        ],
        "picture": "util_diagnostics.png",
    },
    "Fission180_ReportProblem": {
        "summary": tr("Tell us what went wrong; you see the whole report before anything is sent."),
        "what": tr("Writes a problem report with what happened, what you expected and the "
        "program's details. You read it all first; nothing is sent until you choose."),
        "steps": [
            tr("Type what happened (and what you expected)."),
            tr("Tick Include the last crash log if there was a crash."),
            tr("Click Open on GitHub, Save report... or Copy."),
        ],
        "tips": [],
        "picture": "util_report_problem.png",
    },
    "Fission180_CommandSearch": {
        "summary": tr("Find and run any command by typing a few letters of its name."),
        "what": tr("Opens a search box that finds commands by their menu names and shows their "
        "keys. Use it when you do not know where a command lives in the ribbon."),
        "steps": [
            tr("Press S (or click Command Search)."),
            tr("Type a few letters of the command's name."),
            tr("Press Enter, or click the command, to run it."),
        ],
        "tips": [],
        "picture": "util_command_search.png",
    },
    "Fission180_VR": {
        "summary": tr("Show the design in your VR headset at its true size, and work on it there."),
        "what": tr("The design appears in front of you at its real size, over a floor grid of 10 cm "
        "squares. The grips move and zoom the whole world; near true size it snaps back to "
        "exactly 1:1."),
        "steps": [
            tr("Start Virtual Desktop or SteamVR on the PC and put the headset on."),
            tr("Click VR (in the View workspace: its VR button)."),
            tr("Click VR again to end it (in the View workspace Esc ends it too)."),
        ],
        "tips": [
            tr("VR keeps running when you switch to another workspace."),
            tr("The label above the design says 1:1 only at exactly true size."),
        ],
        "picture": "util_vr.png",
    },
}
