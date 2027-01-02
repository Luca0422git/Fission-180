# SPDX-License-Identifier: LGPL-2.1-or-later
"""Steps whose Python part was lost because an older Fission 180 saved the design (upgrade check, 2026-12-23).

A step made in Python is saved with the names of its module and class. A Fission 180 that has no such module
(0.1.0-beta.5.0 has no form, no code part, no scene settings) opens the design without a word, shows the
saved shape and, when it saves, writes the step without those names. Nothing looked wrong here afterwards,
but the step was dead: a form could not be edited, a code part kept its old shape when what is before it
changed. Everything it needs is still in its other properties, so once the design is open it gets its
Python part again and is worked out anew.

A new kind of step made in Python gets a line in KINDS."""

import importlib

from . import log, warn

# its Fission180Type: (module, class, what it is called)
KINDS = {
    "Form": ("form", "FormStep", "form"),
    "FormCut": ("voxel_form", "CutStep", "cut to the original"),  # no-tr (the log's words, all of them)
    "Code": ("code_step", "CodeFeature", "code part"),  # no-tr
    "RenderScene": ("render", "SceneProxy", "scene settings"),  # no-tr
    "ElecDesign": ("electronics", "ElecDesignProxy", "electronics design"),  # no-tr
}


def lost(doc, among=None):
    """The objects of these kinds that have no Python part (among: only these are looked at)."""
    found = []
    for obj in doc.Objects if among is None else among:
        if "Proxy" not in obj.PropertiesList or obj.Proxy is not None:
            continue
        if getattr(obj, "Fission180Type", "") in KINDS:
            found.append(obj)
    return found


def adopt(doc, among=None):
    """Gives them back. Returns their names. Never raises."""
    done = []
    try:
        for obj in lost(doc, among):
            module, name, words = KINDS[obj.Fission180Type]
            try:
                getattr(importlib.import_module("fission180." + module), name)(obj)
                obj.touch()
                done.append(obj.Name)
                log(
                    "%s: an older Fission 180 saved this design and could not keep the %s alive: it is again, "
                    "worked out anew" % (obj.Label, words)
                )
            except Exception as exc:
                warn("%s could not be brought back: %s" % (obj.Label, exc))
        if done:
            from . import timeline_ops

            timeline_ops.recompute_kept(doc)
    except Exception as exc:
        warn("steps an older Fission 180 saved: %s" % exc)
    return done


def install():
    """After every design that is opened, and for what is copied in from one that was not (once)."""
    from . import doc_opened

    doc_opened.on_opened(adopt)
    doc_opened.on_copied(adopt)


