# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI tool `import_partdown`: a Partdown design (a text format for parametric CAD) becomes a design with its
timeline, and a changed one updates it. The work is in fission180/ai/actions/partdown_actions.py. Pure Python (the MCP server imports it)."""

from .kit import boolean, either, free_object, schema, string
from .registry import define, example

PIN = '''partdown 2
part "Pin" {
  param length: length = 24
  sketch round on xy { edge = circle(d: 5) }
  body = extrude(round, length)
}
'''


def _extra(args, problems):
    texts = args.get("files")
    given = [one for one in ("files", "path") if one in args]
    if len(given) > 1:
        problems.append("give files or path, not both")
    if not given and "batch" not in args:
        problems.append("give files (the texts by name) or path (a folder, .zip or file)")
    if texts is not None and not (isinstance(texts, dict) and texts and all(isinstance(t, str) for t in texts.values())):
        problems.append('files must be {"name.part": "its whole text", ...}')
    if "path" in args and "batch" in args:
        problems.append("batch goes on with files sent before: path needs none")
    if args.get("more"):
        if "files" not in args:
            problems.append("more needs files: the ones of this call")
        if args.get("dry_run"):
            problems.append("dry_run looks at the whole design: give it with the last files")
    if "update" in args:
        for one in ("insert", "expected", "main"):
            if args.get(one):
                problems.append("update brings a design up to date that is there already: %s does not go with it" % one)
    if "choices" in args:
        if "update" not in args:
            problems.append("choices belong to update")
        if not isinstance(args["choices"], dict) or set(map(str, args["choices"].values())) - {"file", "mine"}:
            problems.append('choices must be {"<id of a change>": "file" or "mine"}')


define(
    "import_partdown",
    "Import Partdown",
    "import_export",
    "File > Open, and INSERT > Insert STEP (a Partdown design)",
    "Bring a Partdown design into Fission 180 with its whole timeline: a component for each part, its sketches and "
    "features as steps, its parameters as user parameters, copies, mirror images and joints. Partdown is a text "
    "format for parametric CAD: files *.part.txt (a part) and *.asm.txt (an assembly) whose first line is "
    '"partdown 2" or "partdown 3", often in the folder project/ of a CAD artifact. '
    "How: read EVERY *.part.txt and *.asm.txt of the project (and each .svg or .dxf that a line imports), and send each one whole and unchanged in files, under "
    "its own name. Leave out *.mesh.txt. When it is too much for one call: send some files with more: true, and the "
    "rest with the batch the answer names; the last call leaves more out. A long file can be cut too: its next piece, "
    "under the same name, goes on where the last one stopped. Do not rewrite, shorten or repair a text: a line that "
    "Fission 180 cannot convert is answered with its file, its line and the reason; that part stops before the line "
    "and is marked unfinished, the other parts come in whole. Tell the person about these lines. "
    "insert brings it into the open design as one component; without it a new design is made. main: only when an answer "
    "asks which file is the design. dry_run only says what would come in and what cannot be converted; its batch then "
    "builds the design without sending the texts again. expected (the content or the path of the project's "
    "expected.json) and step_path (its STEP file) compare every part "
    "that was built with the numbers and the solids of the original; a part that cannot be built then gets its "
    "finished shape from the STEP file, marked as having no timeline. A STEP file that a line of the design imports or uses part by part comes "
    "along by itself with a folder or zip; with texts give its path as step_path. "
    "update: the text of a design that was imported changed: send the files that changed, with update: \"design\" (or "
    "the id of its component, when the open design has several), and only that is changed in the open design. What the person did in it since (dimensions, own steps, joint ranges) stays. Use dry_run first: "
    "it lists what will change, what stays, and what the person AND the file both changed, with both values: ask the "
    "person about those, then call again with the batch and choices: {the id of a change: \"file\" or \"mine\", the "
    "person's}. Without a choice the person's value stays. "
    "A large design takes minutes. One Undo takes all of it back; a stopped or failed call leaves nothing behind.",
    schema(
        {
            "files": free_object("{name: whole text} of every file; with update: of the changed ones"),
            "path": string("instead: a folder, .zip or file on this computer"),
            "more": boolean("the rest follows in a next call", default=False),
            "batch": string("the id of files sent before"),
            "main": string("the design's own file, when asked"),
            "dry_run": boolean("only say what would come in, or change", default=False),
            "insert": boolean("into the open design, not a new one", default=False),
            "expected": either("expected.json (content or path): compares the parts"),
            "step_path": string("its STEP file, compared too; or the one that a line imports"),
            "update": string('"design", or the id of the component to bring up to date'),
            "choices": free_object('with update: {id of a change: "file" or "mine"}'),
        }
    ),
    extra=_extra,
    needs=(),
    title_fn=lambda a: "AI: Import Partdown",
    examples=[
        example({"files": {"pin.part.txt": PIN}}, "a design sent as text"),
        example({"files": {"pin.part.txt": PIN}, "dry_run": True}, "what would come in, and what would not"),
        example({"path": "/home/me/designs/stand.zip", "insert": True}, "a design on this computer into the open one"),
        example({"files": {"pin.part.txt": PIN.replace("24", "30")}, "update": "design", "dry_run": True},
                "what a changed file would do to the design that was imported"),  # fmt: skip
    ],
)
