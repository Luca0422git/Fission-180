"""Fuzzy ranking for the command search box, which commands each workspace's search lists, and
why a listed command cannot run now. Pure Python, no FreeCAD/Qt."""

from . import find_words
from .find_words import starts_word as _starts_word
from .i18n import Text, english, language, shown, tr


def haystack(entry):
    return ("%s %s" % (entry.get("text", ""), entry.get("name", ""))).lower()


def _find_word(token, text):
    """Where `token` stands in text: at the start of a word if it can, else anywhere, or -1."""
    index = text.find(token)
    first = index
    while index >= 0 and not _starts_word(text, index):
        index = text.find(token, index + 1)
    return index if index >= 0 else first


def _letters_in_order(token, label):
    """1 to 40 when the token's letters stand in the label in this order, from the start of a
    word ("flt": Fillet), None otherwise."""
    for start in range(len(label)):
        if label[start] != token[0] or not _starts_word(label, start):
            continue
        pos, gaps = start, 0
        for ch in token[1:]:
            nxt = label.find(ch, pos + 1)
            if nxt < 0:
                break
            gaps += nxt - pos - 1
            pos = nxt
        else:
            return max(1, 40 - gaps)
    return None


class _Said:
    """What a row says, as it is compared, worked out once: a key typed looks through hundreds of rows. `labels`: the
    name in English; `here`: the ways to type its translation (find_words), none in English; `words`: what the
    command does (search_words)."""

    __slots__ = ("text", "labels", "here", "words", "name", "size", "bonus")

    def __init__(self, entry):
        self.text, words = entry.get("text", ""), entry.get("words", "")
        name = entry.get("name", "")
        self.name = name.lower()
        self.size = len(shown(self.text)) + 1 + len(name)
        self.bonus = 30 if entry.get("ribbon") else 0  # Fission 180's menu entry before a FreeCAD command of the same words
        self.here = ()
        if language() == "en":
            self.labels, self.words = (self.text.lower(),), (words,)
            return
        self.labels, self.words = (find_words.fold(english(self.text)),), (find_words.fold(english(words)),)
        if isinstance(self.text, Text) and self.text.shown != self.text.english:
            self.here = find_words.ways(self.text)
        if isinstance(words, Text):
            self.words += find_words.ways(words)


def _said(entry):
    said = entry.get("_said")
    if said is None or said.text is not entry.get("text", ""):
        said = entry["_said"] = _Said(entry)
    return said


def _tokens(query):
    return query.lower().split() if language() == "en" else find_words.words(query)


def _in_label(token, label):
    """Points for a word typed that a name has."""
    index = _find_word(token, label)
    if _starts_word(label, index):
        return 140 - min(index, 50)
    return 65 - min(index, 30)  # ("round" in Ground Plane: after Fillet)


def _in_words(token, words):
    index = _find_word(token, words)
    if not _starts_word(words, index):
        return 0
    end = index + len(token)
    whole = end == len(words) or not words[end].isalnum()
    return 70 + (15 if whole else 0)


def _score_token(token, said, loose):
    """(points, True when the token is really there, True when the name as shown has it) for one word typed; None: no
    match. The name a person sees counts most, then the words for what the command does (search_words), then the
    command's own name; `loose`: at last its letters in order."""
    here = 0
    for label in said.here:
        if token in label:
            here = max(here, _in_label(token, label))
    points = here
    for label in said.labels:
        if token in label:
            points = max(points, _in_label(token, label))
    for words in said.words:
        if token in words:
            points = max(points, _in_words(token, words))
    if points:
        return points, True, here > 0
    if token in said.name:
        return 45, True, False
    for label in said.here[:1] + said.labels if loose else ():
        points = _letters_in_order(token, label)
        if points is not None:
            return points, False, label in said.here
    return None


def _score(tokens, entry, loose=True):
    """(points, True when every word typed is really there, True when the name as shown has them all), or None. In
    another language than English each word typed may be that language's or the English one."""
    said = _said(entry)
    total, real, here = 0, True, True
    for token in tokens:
        part = _score_token(token, said, loose)
        if part is None:
            return None
        total += part[0]
        real, here = real and part[1], here and part[2]
    # the whole phrase as the user typed it, in the name they see: first (Luca, 2026-11-04:
    # "Control Point Spline" ran FreeCAD's "Toggle B-Spline Control Point Weight")
    labels, phrase = said.labels + said.here, " ".join(tokens)
    if phrase in labels:
        total += 400
    elif any(phrase in label and _starts_word(label, _find_word(phrase, label)) for label in labels):
        total += 200
    elif any(phrase in [w.strip() for w in words.split(",")] for words in said.words):
        total += 120
    return total + said.bonus, real, here


def _ours(entry):
    """A command of Fission 180: they come before FreeCAD's own ("cube": Box, then FreeCAD's
    Cube and its Movable Navigation Cube)."""
    return bool(entry.get("ribbon")) or str(entry.get("name", "")).startswith("Fission180_")


def score(query, entry):
    tokens = _tokens(query)
    found = _score(tokens, entry) if tokens else (0,)
    return None if found is None else found[0]


def once(entries, limit=None):
    """The entries without the ones a person reads as a repeat: a command listed under its
    own name although one of Fission 180's menus lists it already (book parity report:
    "Change Parameters" twice), and a second row with the same words and the same key (the
    first one stays: Fission 180's menu entries come first). `limit`: no more than so many."""
    in_menus = {e.get("name") for e in entries if e.get("ribbon")}
    seen, kept = set(), []
    for entry in entries:
        if not entry.get("ribbon") and entry.get("name") in in_menus:
            continue
        words = " ".join(_said(entry).labels[0].split())
        # (two of our menus' commands may have one name, a solid's Box and a form's: both stay)
        key = (words, entry.get("shortcut") or "", entry.get("name") if entry.get("place") else "")
        if key in seen or key[:2] in seen and not entry.get("place"):
            continue
        seen.update((key, key[:2]))
        kept.append(entry)
        if len(kept) == limit:
            break
    return kept


def places(entries):
    """The entries with "where": the place in the menus (SOLID > CREATE), for those whose name another
    one has too, and "" for the rest: two rows that read alike say which is which (two commands with
    one name in another language: their English too, "beside")."""
    names, read = {}, [" ".join(shown(entry.get("text", "")).lower().split()) for entry in entries]
    for entry, name in zip(entries, read):
        names.setdefault(name, {})[entry.get("name")] = entry.get("text", "")
    for entry, name in zip(entries, read):
        same = names[name]
        entry["where"] = (entry.get("place") or "") if len(same) > 1 else ""
        if len({text.lower() for text in same.values()}) > 1:
            entry["beside"] = english(entry.get("text", ""))
    return entries


# -- which commands a workspace's search lists -----------------------------------------------------
# Fusion's search (S) finds the commands of the workspace shown, nothing of another one (in
# MANUFACTURE it never offered Study Materials, a SIMULATION command that cannot run there:
# Fission 180's did, and choosing it did nothing). The ribbon tabs of each workspace (ribbon_ui
# shows one workspace's tabs at a time); Design's SKETCH and FLAT PATTERN tabs are Design's own.
WORKSPACE_TABS = {
    "design": (
        "solid",
        "surface",
        "mesh",
        "mesh_direct",
        "form",
        "sheet_metal",
        "plastic",
        "utilities",
        "sketch",
        "flat_pattern",
    ),
    "drawing": ("drawing",),
    "simulation": ("sim_setup", "sim_results"),
    "manufacture": ("cam_milling",),
    "animation": ("anim_animation",),
    "render": ("rnd_render",),
    "generative": ("gen_design",),
    "electronics": ("elec_schematic", "elec_pcb", "elec_pcb3d", "elec_library"),
}
# FreeCAD's own commands under their own names (beyond Fusion) belong to the workspace their
# workbench is for: a modelling workbench's to Design (UTILITIES > FREECAD TOOLS), TechDraw's to
# Drawing. FreeCAD's general ones (Std_: views, undo, files) and Fission 180's own commands that
# no ribbon tab lists are in every workspace.
FREECAD_WORKSPACE = {"TechDraw": "drawing", "CAM": "manufacture", "Path": "manufacture", "Fem": "simulation"}
EVERYWHERE = ("Std", "Fission180")
# Commands never asked whether they can run, never run and never listed: FreeCAD 1.1.4's
# Std_Expressions crashes FreeCAD when asked before its menu was ever made
# (StdCmdExpression::isActive uses its drop-down's actions; Fission 180 never builds FreeCAD's
# menus), and running it asks the same. Every command was asked in every workspace, inside an
# open sketch (and with its Line tool running) and inside 168 command dialogs of Design,
# Drawing, Simulation, Manufacture and Animation (2026-12-18): this one alone crashed.
NEVER_ASK = ("Std_Expressions",)


def tab_workspace(tab_id):
    """The workspace a ribbon tab belongs to, or None for a tab of none."""
    for workspace, tabs in WORKSPACE_TABS.items():
        if tab_id in tabs:
            return workspace
    return None


def shown_workspace(tab_ids):
    """The workspace the window shows, from the ribbon tabs shown: another workspace's tab
    shown means that workspace (they never show together with Design's), else Design."""
    for tab_id in tab_ids:
        workspace = tab_workspace(tab_id)
        if workspace not in (None, "design"):
            return workspace
    return "design"


def command_workspace(name):
    """The workspace a command under its own name belongs to, or None for every workspace."""
    prefix, sep, _rest = name.partition("_")
    if not sep or prefix in EVERYWHERE:
        return None
    return FREECAD_WORKSPACE.get(prefix, "design")


def for_workspace(entries, workspace):
    """The entries the search lists in `workspace`: Fission 180's menu entries of its tabs
    (an entry's "workspaces": the workspaces whose tabs list it; none given: every one), and
    the commands under their own names that belong to it or to every workspace (a command
    another workspace's menus list belongs to that one)."""
    menus = {}
    for entry in entries:
        if entry.get("ribbon") and entry.get("workspaces"):
            menus.setdefault(entry.get("name"), set()).update(entry["workspaces"])
    kept = []
    for entry in entries:
        name = entry.get("name") or ""
        if name in NEVER_ASK:
            continue
        if entry.get("ribbon"):
            spaces = entry.get("workspaces")
            if spaces and workspace not in spaces:
                continue
        elif name in menus:
            if workspace not in menus[name]:
                continue
        else:
            home = command_workspace(name)
            if home is not None and home != workspace:
                continue
        kept.append(entry)
    return kept


# -- why a command listed cannot run now -----------------------------------------------------------
NO_DESIGN = tr("Open a design or start a new one first.")
SKETCH_ONLY = tr("Works inside a sketch: open a sketch, or start one with Create Sketch.")
RESULTS_ONLY = tr("Works on a solved study: Solve it first (SOLVE > Solve), then its results show.")
REBUILD_ONLY = tr("Only while a design is being rebuilt (UTILITIES > AI > Rebuild with Timeline (AI)...).")
SELECTION = tr("Select a body, component or sketch first.")
TWO_PARTS = tr("Needs two bodies or components in the design.")
CONFIGURED = tr("Needs a configured design: start one with CONFIGURE > Create Configured Design.")
A_DRAWING = tr("Works in a drawing: open one, or make one with File > New Drawing.")
A_STUDY = tr("Works in SIMULATION: choose it in the workspace list, left of the toolbar.")
FINISH_RESULTS = tr("Works on the study's setup: click Finish Results first.")
DIRECT_EDIT = tr("Works while a mesh is edited: MESH > Direct Edit first.")
A_FORM = tr("Works on a form: SOLID > CREATE > Create Form first (or double-click a form in the timeline).")
GENERIC = tr("Not available here now: it needs something selected first, or another kind of design.")
# Fission 180's commands that are often greyed, and what they wait for (their IsActive)
WHY = {
    "Fission180_DriveJoints": tr("Needs a joint that moves (not Rigid): add one with ASSEMBLE > Joint."),
    "Fission180_MotionStudy": tr("Needs a joint that moves (not Rigid): add one with ASSEMBLE > Joint."),
    "Fission180_MotionLink": tr("Needs two joints that move (not Rigid): add them with ASSEMBLE > Joint."),
    "Fission180_CapturePosition": tr("Nothing has moved since the last position (or there are no joints yet)."),
    "Fission180_RevertPosition": tr("Nothing has moved since the last position (or there are no joints yet)."),
    "Fission180_Joint": TWO_PARTS,
    "Fission180_AsBuiltJoint": TWO_PARTS,
    "Fission180_RigidGroup": TWO_PARTS,
    "Fission180_TangentRelationship": TWO_PARTS,
    "Fission180_NewContactSet": TWO_PARTS,
    "Fission180_JointOrigin": tr("Needs a body or component in the design to put it on."),
    "Fission180_ConfigurationTable": CONFIGURED,
    "Fission180_ExportConfigurations": CONFIGURED,
    "Fission180_CreateForm": tr("A form is open already: FINISH FORM first, or Cancel Form."),
    "Fission180_FindInBrowser": SELECTION,
    "Fission180_FindInWindow": SELECTION,
    "Fission180_CompareReference": REBUILD_ONLY,
    "Fission180_FinishRebuild": REBUILD_ONLY,
    "Fission180_StopRebuild": REBUILD_ONLY,
    "Fission180_FinishBaseFeature": tr("Only while a base feature is open (Create Base Feature)."),
    "Std_HideSelection": SELECTION,
    "Fission180_VR": tr("This copy of Fission 180 was built without VR."),
}
# a menu entry's note that says when it works ("Only for a study solved with ..."): its reason
CONDITION_STARTS = ("only ", "needs ", "works ")


def is_sketch_command(name):
    return name.startswith("Sketcher_") or name.startswith("Fission180_Sketch")


# Commands that something on this computer can switch off for good, and the function (module of
# fission180, name) that says why: a sentence, or None while they work
NEVER_HERE = {
    "Fission180_RenderPicture": ("render_ui", "problem"),
    "Fission180_RenderScene": ("render_ui", "problem"),
    "Fission180_RenderCanvas": ("render_ui", "problem"),
    "Fission180_RenderLamps": ("render_ui", "problem"),
    "Fission180_RenderTurntable": ("render_ui", "problem"),
    "Fission180_ElecSwitchSchematic": ("electronics_ui", "no_schematic"),
    "Fission180_ElecSwitchPCB": ("electronics_ui", "no_pcb"),
    "Fission180_ElecLibrary": ("electronics_ui", "no_library"),
    "Fission180_Elec3DPCB": ("electronics_ui", "no_board3d"),
    "Fission180_CreateForm": ("form_ui", "problem"),
}
NEVER_HERE.update(
    ("Fission180_Gen" + name, ("generative_ui", "not_ready"))
    for name in (
        "Workspace NewStudy Keep Avoid Start Symmetry PreviewSpace Constraints Loads LoadCase Gravity Objective Ways "  # no-tr
        "Materials Settings Precheck Generate Explore"
    ).split()
)


def why_never(name):
    """Why `name` cannot run on this computer at all ("" when it can)."""
    where = NEVER_HERE.get(name)
    if where is None:
        return ""
    try:
        import importlib

        return getattr(importlib.import_module("." + where[0], __package__), where[1])() or ""
    except Exception:
        return ""


def electronics_says(name):
    """What an electronics command waits for, in its own words (electronics_ui.waits_for); "" for others."""
    if not name.startswith("Fission180_Elec"):
        return ""
    try:
        from . import electronics_ui

        return electronics_ui.waits_for(name)
    except Exception:
        return ""


def why_greyed(name, note="", facts=None):
    """Why the command `name` cannot run now, in plain words for the search's greyed row.
    `note`: its menu entry's note (the ribbon's tooltip line); `facts`: what the window shows
    {"design": a design is open, "sketch": a sketch is open, "results": a study's results
    show, "study": the type of the active simulation study}."""
    facts = facts or {}
    never = why_never(name)  # (first: opening a design would not help)
    if never:
        return never
    if not facts.get("design", True):
        return NO_DESIGN
    if is_sketch_command(name) and not facts.get("sketch"):
        return SKETCH_ONLY
    if name.startswith("Fission180_SimResults") and not facts.get("results"):
        return RESULTS_ONLY
    if name.startswith("Fission180_Sim") and facts.get("study"):
        from . import simulation_studies_core

        said = simulation_studies_core.refuses(facts["study"], name)
        if said:
            return said
    if name in WHY:
        return WHY[name]
    said = electronics_says(name)
    if said:
        return said
    note = (note or "").strip()
    if note.lower().startswith(CONDITION_STARTS):
        return note if note.endswith(".") else note + "."
    if name.startswith("Fission180_Drawing"):
        return A_DRAWING
    if name.startswith("Fission180_MeshDirect"):
        return DIRECT_EDIT
    if name.startswith("Fission180_Form"):
        return A_FORM
    if name.startswith("Fission180_Sim") and not name.startswith("Fission180_SimResults"):
        return FINISH_RESULTS if facts.get("results") else A_STUDY
    return GENERIC


# Tools that take a click on something. In a design with nothing in it yet their dialog opens and
# waits, as every tool's (Fusion), and says what to make first: it asked for clicks where there was
# nothing to click. (Extrude, Revolve, Hole... say it themselves.)
A_BODY = tr("Make a body first (Create Sketch, then Extrude).")
TWO_BODIES = tr("Make two bodies first (Create Sketch, then Extrude).")
A_SKETCH = tr("Create a sketch first (Create Sketch).")
A_SURFACE = tr("Make a surface first (SURFACE > Create).")
# no-tr: begin
FIRST = {A_BODY: "Move Align OffsetFace ReplaceFace SplitFace SplitBody SilhouetteSplit Remove "
                 "Thicken BoundaryFill SurfaceOffset "
                 "Construct_TangentPlane Construct_PlaneAtPoint Construct_AxisCylinder Construct_AxisNormal "
                 "Construct_AxisEdge Construct_PointVertex Construct_PlaneThreePoints Construct_PlaneTwoEdges",
         TWO_BODIES: "Combine Interference",
         A_SKETCH: "SurfaceExtrude SurfaceRevolve SurfaceSweep SurfaceLoft Patch Ruled Flange Pipe",
         A_SURFACE: "Trim Untrim SurfaceExtend Stitch Unstitch ReverseNormal"}
# no-tr: end
NEEDS_FIRST = {"Fission180_" + n: words for words, names in FIRST.items() for n in names.split()}


def rank(query, entries, limit=30):
    """Best matches first, each row once. An empty query returns entries alphabetically. Rows
    that only have the letters in order ("flt") are for when nothing has the words: "weight"
    listed Warm Light. "beside" of a row: its English name, when what is typed is in that and not
    in the name as shown ("" otherwise)."""
    tokens = _tokens(query)
    if not tokens:
        found = once(sorted(entries, key=lambda e: find_words.sort_key(e.get("text", ""))), limit)
        for entry in found:
            entry["beside"] = ""
        return found
    scored = []
    for loose in (False, True):
        for entry in entries:
            found = _score(tokens, entry, loose)
            if found is not None:
                first = 0 if found[1] and _ours(entry) else 1
                said = _said(entry)
                scored.append((first, -found[0], said.size, entry))
                entry["beside"] = english(entry["text"]) if said.here and not found[2] else ""
        if scored:
            break
    scored.sort(key=lambda t: t[:3])
    return once([row[3] for row in scored], limit)
