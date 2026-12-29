# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Preferences window as data: its pages, the options Fission 180 honours, where each one
is kept (FreeCAD's own parameters or Fission 180's), and the defaults Restore Defaults puts back.
No FreeCAD, no Qt: unit tested (Fission180Tests/unit/test_misc_cores.py). preferences_ui.py is
the window and applies the values.

Options Fission 180 cannot honour yet are listed too, greyed with the reason (like the greyed
ribbon entries): Fusion's window shows them, and a person looking for one learns why it does
nothing here. Sources: docs/fission180/parity/misc.md.
"""

from . import __version__ as _version, program_line as _program_line, version_core as _version_core
from . import interface_scale as _interface_scale, update_core as _update_core
from . import titlebar_core as _titlebar
from . import touch_core as _touch
from . import touchpad_core as _touchpad

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Preferences"
FISSION180 = "User parameter:BaseApp/Preferences/Mod/Fission180"
FILES = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
VIEW = "User parameter:BaseApp/Preferences/View"
UNITS = "User parameter:BaseApp/Preferences/Units"
GENERAL = "User parameter:BaseApp/Preferences/General"
MACRO = "User parameter:BaseApp/Preferences/Macro"
ADDONS = "User parameter:BaseApp/Preferences/Addons"
INFERENCE = "User parameter:BaseApp/Preferences/Mod/Fission180/SketchInference"
# (wave 8, tips-ui) the ribbon's Fusion-style tooltips (tips_ui.py)
TOOLTIPS = "User parameter:BaseApp/Preferences/Mod/Fission180/Tooltips"

# (id, title, parent page id or None), in the order of Fusion's list on the left.
PAGES = [
    ("general", "General", None),
    ("design", "Design", "general"),
    ("api", "API", "general"),
    ("material", "Material", None),
    ("graphics", "Graphics", None),
    ("units", "Unit and Value Display", None),
    ("default_units", "Default Units", None),
    ("default_units_design", "Design", "default_units"),
    ("network", "Network", None),
    # Fission 180's own: every command's keyboard shortcut in one list (Fusion only changes them
    # one at a time from a command's three-dot menu; its users keep asking for a list)
    ("keyboard", "Keyboard Shortcuts", None),
    # Fission 180's own: AI apps (Claude Desktop, Gemini CLI...) building in Fission 180 (brief
    # home-cloud-ai.md M3); off unless switched on
    ("ai", "AI", None),
    # Fission 180's own: where 3D Print (UTILITIES > MAKE) sends the design. Fusion keeps its
    # print utility in the 3D Print dialog only; the dialog remembers its choices here too.
    ("print", "3D Print", None),
    # Fission 180's own: the Neon Lights look's presets, colours and effects (neon-lights-design.md
    # 6.10; neon_prefs_ui.py builds the page, everything on it applies at once)
    ("neon", "Neon Lights", None),
]

# 3D Print's Send to choices (slicer_core has the slicers) and its formats (export.py's
# PRINT_FORMATS: the unit tests keep the two lists the same).
PRINT_FORMATS = ["3MF", "STL (Binary)", "STL (ASCII)", "OBJ"]


def _send_to_choices():
    from . import slicer_core

    return (
        [("", "The first slicer found", True, "")]
        + [(e["id"], e["name"], True, "") for e in slicer_core.SLICERS]
        + [
            (slicer_core.OTHER, "Other (the program below)", True, ""),
            (slicer_core.FILE_ONLY, slicer_core.FILE_ONLY_LABEL, True, ""),
        ]
    )


# Fusion's Pan, Zoom, Orbit Shortcuts presets: (value, label, FreeCAD navigation style or None
# when Fission 180 cannot give it, why not).
MOUSE_PRESETS = [
    ("fusion", "Fusion", "Gui::RevitNavigationStyle", ""),
    ("solidworks", "SolidWorks", "Gui::SolidWorksNavigationStyle", ""),
    (
        "inventor",
        "Inventor",
        None,
        "Inventor's F2 / F3 / F4 with the left button are not built in Fission 180 yet.",
    ),
    (
        "tinkercad",
        "Tinkercad",
        None,
        "Tinkercad orbits with the right button, which opens Fission 180's marking menu.",
    ),
    ("alias", "Alias", None, "Alias's Shift + Alt + mouse buttons are not built yet."),
    ("powermill", "PowerMill", None, "PowerMill's orbit is not built yet."),
]
DEFAULT_MOUSE = "fusion"

# Fusion's design units -> FreeCAD's unit schema (browser_core.UNITS has the same numbers).
UNIT_SCHEMAS = [
    ("mm", "Millimeter", 0),
    ("cm", "Centimeter", 4),
    ("m", "Meter", 9),
    ("in", "Inch", 3),
    ("ft", "Foot", 7),
]

ANTI_ALIASING = [
    (0, "None"),
    (2, "2x"),
    (3, "4x"),
    (5, "6x"),
    (4, "8x"),
]


def _option(
    key,
    page,
    label,
    kind,
    default,
    store,
    group="",
    choices=None,
    tip="",
    available=True,
    why="",
    restart=False,
    minimum=None,
    maximum=None,
    suffix="",
    apply="",
    shown="",
):
    """One row of a page. kind: "choice" | "bool" | "int" | "text" | "folder" | "file".
    store: (parameter group, "Bool" | "Int" | "String", name) or None for a greyed row.
    choices: [(value, label, available, why)]. default None: Restore Defaults removes the
    parameter (FreeCAD's own default applies). apply: what preferences_ui runs after a
    change (mouse, zoom, orbit, recovery, ...). shown: "" (always on its page) or the name of
    a condition preferences_ui asks before showing the row ("experimental_lines")."""
    return {
        "key": key,
        "page": page,
        "label": label,
        "kind": kind,
        "default": default,
        "store": store,
        "group": group,
        "choices": [tuple(c) + ("",) * (4 - len(c)) for c in (choices or [])],
        "tip": tip,
        "available": bool(available),
        "why": why,
        "restart": bool(restart),
        "minimum": minimum,
        "maximum": maximum,
        "suffix": suffix,
        "apply": apply,
        "shown": shown,
    }


LANGUAGES = ["English"]  # the languages Fission 180's own words exist in


def languages(current=None):
    """What User Language lists: Fission 180's languages, and the one FreeCAD runs in now
    when that is another (chosen in FreeCAD itself), so a person can go back to English."""
    names = list(LANGUAGES)
    if current and current not in names:
        names.append(current)
    return names


OPTIONS = [
    # -- General ----------------------------------------------------------------------------
    _option(
        "language",
        "general",
        "User Language",
        "choice",
        None,
        (GENERAL, "String", "Language"),
        group="Language",
        tip="Fission 180 is in English. (FreeCAD's own windows, under UTILITIES > FreeCAD "
        "Tools, have more languages in FreeCAD's own Preferences.)",
        restart=True,
    ),
    _option(
        "start_in_fission180",
        "general",
        "Start in Fission 180",
        "bool",
        True,
        (FISSION180, "Bool", "StartInFission180"),
        group="Startup",
        tip="On: the program opens straight in Fission 180, without FreeCAD's Start page, from "
        "the next start. Off: FreeCAD's own start workbench and Start page as before.",
        apply="startup",
    ),
    _option(
        "show_home",
        "general",
        "Show Home at start",
        "bool",
        True,
        (FISSION180, "Bool", "ShowHomeAtStart"),
        group="Startup",
        tip="On: Fission 180 opens on its Home tab (your recent designs, New design, Open), and "
        "closing the last design comes back to it. Off: an empty window, as before.",
    ),
    _option(
        "theme",
        "general",
        "Look",
        "choice",
        "dark",
        (FISSION180, "String", "Theme"),
        group="Appearance",
        choices=[
            ("dark", "Dark (Fission 180's own)", True, ""),
            ("light", "Light (white, like Fusion's default)", True, ""),
            ("neon", "Neon Lights (cyberpunk, your colours)", True, ""),
        ],
        tip="Fission 180's colours. Dark: Fission 180's own look. Light: the white look of Fusion's "
        "default. Neon Lights: a cyberpunk look with glowing colours you choose (its own page "
        "in Preferences). The window changes at once; a few icons of FreeCAD's own menus "
        "change at the next start.",
        apply="theme",
    ),
    _option(
        "titlebar",
        "general",
        "Title bar",
        "choice",
        _titlebar.DEFAULT_MODE,
        (PREFS, "String", "TitleBar"),
        group="Appearance",
        choices=[(value, label, True, "") for value, label in _titlebar.CHOICES],
        tip="Fission 180's: no title bar from the system (more room for the design); minimize, "
        "maximize and close sit at the right end of Fission 180's top row, drag an empty part "
        "of that row to move the window, double-click it to maximize, drag the window's edges "
        "to resize it. The system's: the usual title bar above Fission 180.",
        apply="titlebar",
    ),
    _option(
        "interface_size",
        "general",
        "Interface size",
        "choice",
        "100",
        (FISSION180, "String", "InterfaceSize"),
        group="Appearance",
        choices=[(value, label, True, "") for value, label in _interface_scale.CHOICES],
        tip="The toolbar, panels, text and icons smaller (more room for the 3D view) or bigger, "
        "on top of the system's own display scaling. Shows when Fission 180 starts again.",
        restart=True,
    ),
    _option(
        "show_working",
        "general",
        "Show when Fission 180 is working",
        "bool",
        True,
        (PREFS, "Bool", "ShowWorking"),
        group="Appearance",
        tip="On: whenever something takes longer than about a second, a line over the 3D view says "
        "what it is and for how long (\"Opening Drone (12 s)\"), with a ring that turns, also while the "
        "window itself cannot answer. Off: no such line. (The windows with a Cancel button and the "
        "AI's line with Stop are always shown.)",
        apply="working",
    ),
    # (wave 8, tips-ui) Fusion's Preferences > General > Show Tooltips, with the expanded
    # tooltip's delay (docs/fission180/parity/tooltips.md)
    _option(
        "expanded_tooltips",
        "general",
        "Show expanded tooltips",
        "bool",
        True,
        (TOOLTIPS, "Bool", "Expanded"),
        group="Tooltips",
        tip="On: keep the pointer still on a ribbon command and its tooltip grows into a "
        "picture, what it does and the steps to use it. Off: only its name, one line and "
        "its key.",
    ),
    _option(
        "expanded_tooltip_delay",
        "general",
        "Expanded tooltip delay",
        "int",
        1000,
        (TOOLTIPS, "Int", "DelayMs"),
        group="Tooltips",
        minimum=200,
        maximum=5000,
        suffix=" ms",
        tip="How long the pointer stays still on a command before its expanded tooltip "
        "shows (1000 ms is one second).",
    ),
    _option(
        "mouse_preset",
        "general",
        "Pan, Zoom, Orbit Shortcuts",
        "choice",
        DEFAULT_MOUSE,
        (PREFS, "String", "MousePreset"),
        group="Navigation",
        choices=[(v, label, style is not None, why) for v, label, style, why in MOUSE_PRESETS],
        tip="Fusion: middle button pans, Shift + middle orbits, the wheel zooms. SolidWorks: "
        "middle button orbits, Ctrl + middle pans.",
        apply="mouse",
    ),
    _option(
        "reverse_zoom",
        "general",
        "Reverse zoom direction",
        "bool",
        False,
        (PREFS, "Bool", "ReverseZoom"),
        group="Navigation",
        tip="Off: rolling the wheel away from you zooms in. On: it zooms out.",
        apply="zoom",
    ),
    _option(
        "touchpad",
        "general",
        "Touchpad",
        "choice",
        _touchpad.DEFAULT_MODE,
        (PREFS, "String", "Touchpad"),
        group="Navigation",
        choices=[(value, label, True, "") for value, label in _touchpad.CHOICES],
        tip="Auto: on a laptop's touchpad, two fingers dragged pan the view (with Shift held "
        "they orbit it) and a pinch zooms about the pointer; a mouse wheel still zooms. Off: scrolling zooms, as with a mouse "
        "wheel (pick it if your mouse's wheel ever pans). On: scrolling always pans and a "
        "pinch or Ctrl + scroll zooms (for a touchpad Auto does not recognise; a mouse wheel "
        "then pans too).",
    ),
    _option(
        "touchpad_orbit",
        "general",
        "Touchpad orbit",
        "choice",
        _touchpad.ORBIT_DEFAULT,
        (PREFS, "String", "TouchpadOrbit"),
        group="Navigation",
        choices=[(value, label, True, "") for value, label in _touchpad.ORBIT_CHOICES],
        tip="Which way the view turns when you hold Shift and drag two fingers on a touchpad. "
        "Pick Reversed if it turns the opposite way to what you expect.",
    ),
    _option(
        "touchscreen",
        "general",
        "Touchscreen",
        "choice",
        _touch.DEFAULT_MODE,
        (PREFS, "String", "Touchscreen"),
        group="Navigation",
        choices=[(value, label, True, "") for value, label in _touch.CHOICES],
        tip="On: in the 3D view one finger dragged turns the view (while a command or a sketch "
        "is open it works like the mouse), two fingers pan, a pinch zooms, a tap clicks, and "
        "holding a finger still or tapping with two fingers right-clicks. Off: a finger works "
        "like the mouse everywhere.",
    ),
    _option(
        "orbit_type",
        "general",
        "Default Orbit type",
        "choice",
        "constrained",
        (FISSION180, "String", "OrbitMode"),
        group="Navigation",
        choices=[
            ("constrained", "Constrained Orbit", True, ""),
            ("free", "Free Orbit", True, ""),
        ],
        tip="Constrained turns about the up axis and never rolls; Free tumbles.",
        apply="orbit",
    ),
    _option(
        "recovery_minutes",
        "general",
        "Recovery save time interval",
        "int",
        5,
        (FILES, "Int", "AutosaveMinutes"),
        group="Saving and Recovery",
        minimum=1,
        maximum=120,
        suffix=" min",
        tip="How often a recovery copy of every changed design is written.",
        apply="recovery",
    ),
    _option(
        "version_on_close",
        "general",
        "Automatic version on close",
        "bool",
        True,
        (FILES, "Bool", "VersionOnClose"),
        group="Saving and Recovery",
        tip="On (Fusion's default): closing a saved design with changes saves them as a new "
        "version. Off: closing it asks whether to save a version first.",
    ),
    _option(
        "ask_description",
        "general",
        "Ask for a version description on every save",
        "bool",
        True,
        (FILES, "Bool", "AskDescription"),
        group="Saving and Recovery",
        tip="Fusion always asks; Enter saves without a description.",
    ),
    _option(
        "project_folder",
        "general",
        "Project folder",
        "folder",
        None,
        (FILES, "String", "ProjectFolder"),
        group="Saving and Recovery",
        tip="The folder the Data Panel shows (Fusion's project; your NAS folder).",
        apply="project",
    ),
    _option(
        "use_git",
        "general",
        "Keep versions with git in the project folder",
        "bool",
        True,
        (FILES, "Bool", "UseGit"),
        group="Saving and Recovery",
    ),
    # -- General > Updates (update_ui.py; brief beta-release.md R3) --------------------------
    _option(
        "check_updates",
        "general",
        "Check for updates when Fission 180 starts",
        "bool",
        True,
        (FISSION180, "Bool", "CheckForUpdates"),
        group="Updates",
        tip="On: once a day Fission 180 asks GitHub whether a newer version exists (one request, "
        "nothing about you is sent) and says so on the Home tab. Off: only Help > Check for "
        "Updates asks. Nothing is ever installed without your click on Update now.",
    ),
    _option(
        "update_channel",
        "general",
        "Updates",
        "choice",
        _update_core.default_channel(_version),
        (FISSION180, "String", "UpdateChannel"),
        group="Updates",
        choices=[
            (_update_core.STABLE, "Stable only", True, ""),
            (_update_core.BETA, "Betas too", True, ""),
        ],
        tip="Stable only: finished versions. Betas too: also the test versions that come before "
        "them. A beta starts with Betas too.",
    ),
    # Update lines (docs/superpowers/specs/2026-12-10-update-lines-design.md): shown once
    # Diagnostics > Experimental update lines is on, or on a build of an experimental line, and
    # only while there is a test line to choose (none since VR joined Fission 180 as a beta in
    # 0.1.0-beta.4.5.0: update_ui.lines_shown).
    _option(
        "update_line",
        "general",
        "Updates from",
        "choice",
        _program_line(),
        (FISSION180, "String", "UpdateLine"),
        group="Updates",
        choices=[(name, line["label"], True, "") for name, line in _version_core.LINES.items()],
        tip="Fission 180: the normal versions. A test line: builds of something still being tried, "
        "less tested than the normal ones. Switching offers the other one's newest version (the "
        "full installer); switch back the same way.",
        apply="update_line",
        shown="experimental_lines",
    ),
    # -- General > Design -------------------------------------------------------------------
    _option(
        "capture_history",
        "design",
        "Capture design history",
        "bool",
        True,
        (PREFS, "Bool", "CaptureHistory"),
        group="Design History",
        tip="New designs record a timeline (parametric). Off: new designs start without "
        "history (direct modeling); a design's own setting is in its browser menu.",
    ),
    _option(
        "orientation",
        # (wave 7) on General, where Fusion has it (it was on General > Design)
        "general",
        "Default modeling orientation",
        "choice",
        "z",
        (PREFS, "String", "ModelingOrientation"),
        group="Modeling",
        choices=[
            ("z", "Z up", True, ""),
            ("y", "Y up", False, "Fission 180's views, ViewCube and sketches are made for Z up."),
        ],
    ),
    _option(
        "active_component_visibility",
        "design",
        "Active component visibility",
        "bool",
        True,
        (PREFS, "Bool", "ActiveComponentVisibility"),
        group="General",
        tip="While a component is active, everything outside it is drawn see-through (it can "
        "still be picked). Off: everything stays as it is.",
        apply="components",
    ),
    _option(
        "first_component_grounded",
        "design",
        "First component Ground to Parent",
        "bool",
        True,
        (PREFS, "Bool", "FirstComponentGrounded"),
        group="General",
        tip="The first component made at each level of a design is grounded: it stays put "
        "while the parts joined to it move. Right-click it > Unground From Parent to free it.",
    ),
    _option(
        "sketch_guides",
        "design",
        "Show inference guides while sketching",
        "bool",
        True,
        (INFERENCE, "Bool", "Enabled"),
        group="Sketch",
        tip="Dashed guides from the points you hover, level / upright / perpendicular snaps.",
    ),
    _option(
        "sketch_guide_constraints",
        "design",
        "Add a constraint when a point is placed on a guide",
        "bool",
        True,
        (INFERENCE, "Bool", "GuideConstraint"),
        group="Sketch",
    ),
    _option(
        "sketch_auto_project",
        "design",
        "Auto project geometry on active sketch plane",
        "bool",
        True,
        (INFERENCE, "Bool", "AutoProject"),
        group="Sketch",
        tip="A new sketch on a flat face of the part gets the face's edges as projected "
        "(purple) curves, so the shapes you draw against them make profiles. Delete them "
        "in the sketch if you do not want them: they stay deleted.",
    ),
    _option(
        "sketch_project_on_reference",
        "design",
        "Auto project edges on reference",
        "bool",
        True,
        (INFERENCE, "Bool", "ProjectOnReference"),
        group="Sketch",
        tip="While you draw, constrain or dimension in a sketch, a click on an edge or "
        "corner of the model (also of another body or component) projects it into the "
        "sketch as a purple curve and snaps to it. Off: only what you project with "
        "Project (P) can be snapped to.",
    ),
    _option(
        "sketch_scale_first_dimension",
        "design",
        "Scale entire sketch at first dimension",
        "bool",
        True,
        (INFERENCE, "Bool", "ScaleAtFirstDimension"),
        group="Sketch",
        tip="The value typed into the first dimension you place in a sketch scales "
        "everything drawn in it by the same factor, so a shape drawn by eye keeps its "
        "proportions. Not when something in the sketch is fixed or projected.",
    ),
    # -- General > API ----------------------------------------------------------------------
    _option(
        "scripts_folder",
        "api",
        "Scripts folder",
        "folder",
        None,
        (MACRO, "String", "MacroPath"),
        group="Scripts and Add-Ins",
        tip="Where Scripts and Add-Ins finds and creates your scripts (FreeCAD's macros).",
    ),
    _option(
        "addins_folder",
        "api",
        "Add-ins folder",
        "folder",
        None,
        (PREFS, "String", "AddInsFolder"),
        group="Scripts and Add-Ins",
        tip="Where Scripts and Add-Ins finds and creates add-ins (one folder each).",
    ),
    _option(
        "script_editor",
        "api",
        "Editor for Edit",
        "file",
        None,
        (PREFS, "String", "ScriptEditor"),
        group="Scripts and Add-Ins",
        tip="A program (VS Code, Notepad++...) that Edit opens scripts with; empty: FreeCAD's "
        "own editor.",
    ),
    # -- Material ---------------------------------------------------------------------------
    _option(
        "default_material",
        "material",
        "Default physical material",
        "choice",
        "steel",
        (PREFS, "String", "DefaultMaterial"),
        group="Design",
        tip="What a body counts as (its mass) until it is given a Physical Material.",
    ),
    _option(
        "default_appearance",
        "material",
        "Default appearance",
        "choice",
        "",
        None,
        group="Design",
        available=False,
        why="A body shows its material's look; a default look of its own is not built yet.",
    ),
    # -- Graphics ---------------------------------------------------------------------------
    _option(
        "graphics_driver",
        "graphics",
        "Graphics driver",
        "choice",
        "opengl",
        None,
        group="Display",
        choices=[("opengl", "OpenGL", True, "")],
        available=False,
        why="Fission 180 always draws with OpenGL.",
    ),
    _option(
        "anti_aliasing",
        "graphics",
        "Anti-aliasing",
        "choice",
        None,
        (VIEW, "Int", "AntiAliasing"),
        group="Display",
        choices=[(v, label, True, "") for v, label in ANTI_ALIASING],
        tip="Smoother edges (the same as Display Settings > Effects > Anti-Aliasing). On a "
        "slow graphics card they rest while the view turns.",
        apply="display",
    ),
    _option(
        "transparency",
        "graphics",
        "Transparency effects",
        "choice",
        None,
        (VIEW, "Int", "TransparentObjectRenderType"),
        group="Display",
        choices=[(0, "Better performance", True, ""), (1, "Better display", True, "")],
    ),
    _option(
        "show_fps",
        "graphics",
        "Show frame rate",
        "bool",
        None,
        (VIEW, "Bool", "ShowFPS"),
        group="Diagnostics",
    ),
    # -- Unit and Value Display -------------------------------------------------------------
    _option(
        "decimals",
        "units",
        "General precision",
        "int",
        None,
        (UNITS, "Int", "Decimals"),
        group="Precision",
        minimum=0,
        maximum=8,
        suffix=" decimals",
        tip="Decimal places shown in value boxes and measurements.",
        restart=True,
    ),
    _option(
        "angular_precision",
        "units",
        "Angular precision",
        "int",
        2,
        None,
        group="Precision",
        available=False,
        why="Angles are shown with the general precision.",
    ),
    # -- Default Units > Design -------------------------------------------------------------
    _option(
        "default_units",
        "default_units_design",
        "Default units for new designs",
        "choice",
        None,
        (UNITS, "Int", "UserSchema"),
        group="Design",
        choices=[(schema, label, True, "") for _short, label, schema in UNIT_SCHEMAS],
        tip="A design's own units: Document Settings > Units in its browser.",
    ),
    # -- 3D Print (Fission 180's own page) -----------------------------------------------------
    _option(
        "print_send_to",
        "print",
        "Send to",
        "choice",
        "",
        (FISSION180, "String", "PrintSendTo"),
        group="Slicer",
        choices=_send_to_choices(),
        tip="Where 3D Print sends the design: a slicer Fission 180 found on this computer, the "
        "program below, or only a saved file. The 3D Print dialog changes it too.",
    ),
    _option(
        "slicer_program",
        "print",
        "Program (Other)",
        "file",
        "",
        (FISSION180, "String", "SlicerProgram"),
        group="Slicer",
        tip="Your slicer's program (its .exe, a shortcut to it, or an AppImage), for a slicer "
        "Fission 180 does not find by itself.",
    ),
    _option(
        "print_format",
        "print",
        "Format",
        "choice",
        "3MF",
        (FISSION180, "String", "PrintFormat"),
        group="File",
        choices=[(f, f, True, "") for f in PRINT_FORMATS],
        tip="3MF keeps every body as its own named object, in millimetres; STL is one mesh.",
    ),
    _option(
        "print_save_copy",
        "print",
        "Also save a copy next to the design",
        "bool",
        False,
        (FISSION180, "Bool", "PrintSaveCopy"),
        group="File",
        tip="When sending to a slicer, a copy of the file goes beside the design file too.",
    ),
    # -- Network ----------------------------------------------------------------------------
    _option(
        "proxy",
        "network",
        "Proxy",
        "choice",
        "system",
        (ADDONS, "String", "proxy_type"),
        group="Proxy settings",
        choices=[
            ("system", "Use the system's proxy settings", True, ""),
            ("none", "No proxy", True, ""),
            ("custom", "Use this proxy", True, ""),
        ],
        tip="For the Add-on Manager (Scripts and Add-Ins > Get Add-Ons). The check for updates goes "
        "through the system's own settings.",
        apply="proxy",
    ),
    _option(
        "proxy_host",
        "network",
        "Proxy host",
        "text",
        "",
        (ADDONS, "String", "proxy_host"),
        group="Proxy settings",
        apply="proxy",
    ),
    _option(
        "proxy_port",
        "network",
        "Proxy port",
        "int",
        8080,
        (ADDONS, "Int", "proxy_port"),
        group="Proxy settings",
        minimum=1,
        maximum=65535,
        apply="proxy",
    ),
    # -- AI (M3) -------------------------------------------------------------------------------
    _option(
        "allow_ai",
        "ai",
        "Allow AI apps to control Fission 180",
        "bool",
        False,
        ("User parameter:BaseApp/Preferences/Mod/Fission180/AI", "Bool", "AllowControl"),
        group="AI apps",
        tip="On: an AI app set up with File > Add an AI App can build, change and save "
        "designs; Fission 180 asks you the first time in each session, and every step is one "
        "Undo. Off: nothing reaches Fission 180.",
        apply="ai",
    ),
]

# Fusion options that are not listed at all (out of Fission 180's scope), with why: the parity
# doc lists them too.
LEFT_OUT = [
    ("General > Default workspace", "Fission 180 has the Design workspace only."),
    ("Data Collection and Use", "Fission 180 collects nothing (no telemetry, no account)."),
    ("Preview Features", "No preview features to switch on."),
    ("Render, Manufacture, Simulation, Electronics pages", "Out of scope (outline section 8)."),
    ("Offline cache, account, cloud data", "Everything is local (outline 0.6)."),
]


class PrefError(ValueError):
    pass


def pages():
    return list(PAGES)


def page_title(page_id):
    for pid, title, parent in PAGES:
        if pid == page_id:
            return title
    raise PrefError("Unknown page %r" % page_id)


def options(page=None):
    return [o for o in OPTIONS if page is None or o["page"] == page]


def option(key):
    for opt in OPTIONS:
        if opt["key"] == key:
            return opt
    raise PrefError("Unknown option %r" % key)


def groups(page):
    """[(group title, [options])] of a page, in order."""
    found = []
    for opt in options(page):
        if found and found[-1][0] == opt["group"]:
            found[-1][1].append(opt)
        else:
            found.append((opt["group"], [opt]))
    return found


def choice_values(opt, available_only=False):
    return [c[0] for c in opt["choices"] if c[2] or not available_only]


def normalise(opt, value):
    """A value the option can hold: ints clamped, choices checked; PrefError otherwise."""
    if isinstance(opt, str):
        opt = option(opt)
    kind = opt["kind"]
    if value is None:
        return None
    if kind == "bool":
        return bool(value)
    if kind == "int":
        try:
            number = int(round(float(value)))
        except (TypeError, ValueError):
            raise PrefError("%s needs a whole number." % opt["label"]) from None
        if opt["minimum"] is not None:
            number = max(opt["minimum"], number)
        if opt["maximum"] is not None:
            number = min(opt["maximum"], number)
        return number
    if kind == "choice":
        if opt["choices"]:
            allowed = [c for c in opt["choices"] if c[0] == value]
            if not allowed:
                raise PrefError("%s: %r is not one of its choices." % (opt["label"], value))
            if not allowed[0][2]:
                raise PrefError(allowed[0][3] or "%s is not available." % allowed[0][1])
        return value
    return str(value).strip()


def mouse_style(preset):
    """FreeCAD's navigation style for a Pan, Zoom, Orbit preset (Fusion's when unknown)."""
    for value, _label, style, _why in MOUSE_PRESETS:
        if value == preset and style:
            return style
    return MOUSE_PRESETS[0][2]


def invert_zoom(reverse):
    """FreeCAD's InvertZoom for Fusion's Reverse zoom direction (FreeCAD's default, True,
    zooms in when the wheel rolls away from you, as Fission 180 does by default)."""
    return not bool(reverse)


def unit_label(schema):
    for short, label, number in UNIT_SCHEMAS:
        if number == schema:
            return label
    return None


def writes(opt, value):
    """[(group path, kind, name, value or None = remove)] that store `value` for `opt`."""
    if isinstance(opt, str):
        opt = option(opt)
    store = opt["store"]
    if store is None:
        return []
    path, kind, name = store
    out = [(path, kind, name, normalise(opt, value))]
    if opt["key"] == "proxy":
        # FreeCAD's Add-on Manager moves its old proxy settings over once; marked done so it
        # never overwrites the choice made here.
        out.append((ADDONS, "Bool", "proxy_settings_migrated_2025", True))
    return out


def restore_plan():
    """[(key, default)] Restore Defaults sets, for every option that Fission 180 keeps."""
    return [(o["key"], o["default"]) for o in OPTIONS if o["store"] is not None]


def changed(before, after):
    """Keys whose value differs between two {key: value} snapshots."""
    return [k for k in after if before.get(k) != after.get(k)]
