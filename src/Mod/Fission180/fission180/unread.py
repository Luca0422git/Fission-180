# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a design's file holds and this device cannot open.

The app for headsets and phones has no simulation module (FreeCAD's Fem). A solved study opened
there kept its settings, but the mesh and the results (Fem:: objects) were left out without a word,
and the next save wrote the file without them: a solve of an hour gone (2026-12-23). It is said when
the design opens and again at the save that leaves them out; the version before that save still has
them (Version History: a file never saved here before is kept first, "The file as it was found").

missing() and the sentences are plain Python (unit/test_unread.py); versions_ui asks once a design is
open (_check_health) and at each save."""

import re
import zipfile
from .i18n import tr, trn

_OBJECT = re.compile(r'<Object\s[^>]*?>')
_NAME = re.compile(r'\bname="([^"]*)"')
_TYPE = re.compile(r'\btype="([^"]*)"')
RESULTS = "Fem::"

_left = {}  # document name -> [(name, type)] its file had and this device could not open


def in_file(path):
    """{object name: type} of a design file; {} when it cannot be read."""
    try:
        with zipfile.ZipFile(path) as archive:
            text = archive.read("Document.xml").decode("utf-8", "replace")
    except Exception:
        return {}
    text = text.partition("<ObjectData")[0]
    found = {}
    for tag in _OBJECT.findall(text):
        name, kind = _NAME.search(tag), _TYPE.search(tag)
        if name and kind:
            found[name.group(1)] = kind.group(1)
    return found


def missing(there, here):
    """[(name, type)] of the file (in_file) that the open design (its objects' names) has not."""
    here = set(here)
    return sorted((name, kind) for name, kind in there.items() if name not in here)


def unknown(left):
    """Those of a type this FreeCAD does not know (an older design's objects that Fission 180 has
    just made anew under another name are not lost)."""
    import FreeCAD as App

    def known(kind):
        try:
            return not App.Base.TypeId.fromName(kind).isBad()
        except Exception:
            return True

    return [(name, kind) for name, kind in left if not known(kind)]


def only_results(left):
    return all(kind.startswith(RESULTS) for _name, kind in left)


def on_opening(left):
    if only_results(left):
        return (tr("The solved results of this design's studies cannot be shown on this device. Everything "
                "else is here. If you save it here, they stay in the version before (Version History)."))
    return trn("{n} object of this design cannot be opened on this device ({kinds}). If you save it here, it "
               "stays in the version before (Version History).",
               "{n} objects of this design cannot be opened on this device ({kinds}). If you save it here, they "
               "stay in the version before (Version History).", len(left), kinds=_kinds(left))  # fmt: skip


def on_saving(left):
    if only_results(left):
        return (tr("Saved without the solved results of its studies: solve them again on a computer, or "
                "open the version before (Version History)."))
    return trn("Saved without {n} object this device cannot open ({kinds}): the version before has it "
               "(Version History).",
               "Saved without {n} objects this device cannot open ({kinds}): the version before has them "
               "(Version History).", len(left), kinds=_kinds(left))  # fmt: skip


def _kinds(left):
    kinds = sorted({kind.rpartition("::")[2] for _name, kind in left})
    return ", ".join(kinds[:3]) + (", ..." if len(kinds) > 3 else "")


def opened(name, left):
    if left:
        _left[name] = left
    return on_opening(left) if left else ""


def saved(name):
    """The sentence for a design just saved, once; "" when it lost nothing."""
    left = _left.pop(name, None)
    return on_saving(left) if left else ""


def forget(name):
    _left.pop(name, None)
