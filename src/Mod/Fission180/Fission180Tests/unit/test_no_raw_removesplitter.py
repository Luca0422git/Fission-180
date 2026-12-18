# SPDX-License-Identifier: LGPL-2.1-or-later
"""No Fission 180 code calls FreeCAD's removeSplitter() itself: every merge of faces after a
boolean goes through fission180/merge_faces.py (refined(), or splitter() where the input must
stay as it was). removeSplitter can leave a sliver edge that later booleans trip over, and it
changes the shape it is given (merge_faces.py says how; the Tesla Turbine's inlet round found
both). Branches kept adding raw calls; this test fails on the first new one, naming its file
and line. Comments and strings do not count."""

import io
import os
import tokenize
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "fission180")
ALLOWED = {os.path.join(PACKAGE, "merge_faces.py")}


def raw_calls(path):
    """[(line, text)] of code (not comments or strings) calling `.removeSplitter(`."""
    with open(path, encoding="utf-8") as handle:
        source = handle.read()
    found = []
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return [(0, "cannot be read as Python")]
    for i, token in enumerate(tokens):
        if token.type != tokenize.NAME or token.string != "removeSplitter":
            continue
        before = tokens[i - 1] if i else None
        after = tokens[i + 1] if i + 1 < len(tokens) else None
        if (
            before is not None
            and before.string == "."
            and after is not None
            and after.string == "("
        ):
            found.append((token.start[0], token.line.strip()))
    return found


class NoRawRemoveSplitter(unittest.TestCase):
    def test_every_merge_goes_through_merge_faces(self):
        offenders = []
        for folder, _dirs, files in os.walk(PACKAGE):
            for name in files:
                path = os.path.join(folder, name)
                if not name.endswith(".py") or path in ALLOWED:
                    continue
                for line, text in raw_calls(path):
                    offenders.append("%s:%d: %s" % (os.path.relpath(path, PACKAGE), line, text))
        self.assertEqual(
            offenders,
            [],
            "use merge_faces.refined(shape) (or merge_faces.splitter(shape) to count what "
            "would merge without changing the shape) instead of .removeSplitter():\n"
            + "\n".join(offenders),
        )

    def test_the_scan_sees_a_raw_call(self):
        sample = os.path.join(HERE, "_raw_removesplitter_sample.tmp")
        try:
            with open(sample, "w", encoding="utf-8") as handle:
                handle.write(
                    "x = shape.removeSplitter()  # counted\n"
                    "# shape.removeSplitter() in a comment: not counted\n"
                    "y = '.removeSplitter()'  # a string: not counted\n"
                    "z = a.fuse(b).removeSplitter ()\n"
                )
            self.assertEqual([line for line, _text in raw_calls(sample)], [1, 4])
        finally:
            os.remove(sample)


if __name__ == "__main__":
    unittest.main()
