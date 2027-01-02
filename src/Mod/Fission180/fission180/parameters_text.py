# SPDX-License-Identifier: LGPL-2.1-or-later
"""User parameters that hold a text (Fusion's Unit "Text"): 'Rev ' + Version. They are used in a
sketch's Text box and in other texts, joined with + (text_core.evaluate). No GUI code.

Kept as what was typed, in a string property of the Parameters container (its group TEXT_GROUP), and
worked out when it is asked for. parameters.py's functions hand a text parameter over to these.
"""

from . import parameters_core as core, text_core
from .i18n import tr

UNIT = "text"
TEXT_GROUP = "Texts"
PROPERTY = "App::PropertyString"


def replace_names(cell, fn, words=False):
    """fn(name) for each parameter's name in a value as it was typed: a size (there ' and " are
    feet and inches: 5' + width), or, with `words`, a text ('Rev ' + Version)."""
    if words and text_core.is_expression(cell):
        for name in text_core.names_in(cell):
            if fn(name) != name:
                cell = text_core.rename(cell, name, fn(name))
        return cell
    marks = {"'": "\x01", '"': "\x02"}
    for mark, stand_in in marks.items():
        cell = cell.replace(mark, stand_in)
    cell = core._replace(cell, fn)
    for mark, stand_in in marks.items():
        cell = cell.replace(stand_in, mark)
    return cell


def _container(doc):
    from . import parameters

    return parameters.container(doc)


def names(doc):
    """The parameters that hold a text, the ones a Derive brought in too."""
    from . import parameters

    held = parameters._in_group(doc, (TEXT_GROUP, parameters.DERIVED_GROUP))
    return [name for name in held if is_text(doc, name)]


def is_text(doc, name, holder=None):
    obj = holder if holder is not None else _container(doc)
    prop = core.prop_name(name)
    return (
        obj is not None
        and prop in obj.PropertiesList
        and obj.getTypeIdOfProperty(prop) == PROPERTY
        and obj.getGroupOfProperty(prop) in (TEXT_GROUP, "Derived")
    )


def source(doc, name):
    """What was typed for it: 'Rev ' + Version."""
    return getattr(_container(doc), core.prop_name(name))


def lookup(doc, _open=(), holder=None):
    """lookup(name) for text_core.evaluate: a text parameter's text, a number parameter's value.
    `holder`: the object that holds them (a design edited in place has its own)."""
    from . import parameters

    obj = holder if holder is not None else _container(doc)
    groups = (parameters.GROUP, parameters.DERIVED_GROUP)
    known = set()
    if obj is not None:
        held = [p for p in obj.PropertiesList if obj.getGroupOfProperty(p) in groups]
        known = {core.display_name(p) for p in held}

    def find(name):
        short = name.split(".", 1)[1] if name.startswith(core.CONTAINER + ".") else name
        if obj is not None and is_text(doc, short, obj):
            if short in _open:
                raise text_core.TextError(tr("'{name}' cannot be worked out from itself.", name=short))
            return text_core.evaluate(
                getattr(obj, core.prop_name(short)), lookup(doc, tuple(_open) + (short,), obj)
            )
        if short not in known:
            raise KeyError(name)
        return getattr(obj, core.prop_name(short))

    def test(condition):
        """Whether `condition` holds (text_core: if(Width > 30 mm; 'wide'; 'narrow'))."""
        try:
            got = parameters.read(doc, "if(%s; 1; 0)" % condition, "number", unit="mm")
        except core.ParameterError as exc:
            raise text_core.TextError(str(exc))
        return got.value != 0

    find.test = test
    return find


def value(doc, name):
    """The text it stands for now ("" when it cannot be worked out)."""
    try:
        return text_core.evaluate(source(doc, name), lookup(doc, (name,)))
    except text_core.TextError:
        return ""


def read(doc, text, name=None):
    """(what is kept, the text it stands for) of what was typed for the parameter `name` (None: a
    new one). Words without quotes are a text as typed, unless they are a parameter's name."""
    text = str("" if text is None else text).strip()
    if not text:
        raise core.ParameterError(tr("Type a text, for example 'Rev A'."))
    if len(text) > text_core.MAX_CHARS:
        raise core.ParameterError(tr("That is too much text (at most {count} characters).", count=text_core.MAX_CHARS))
    find = lookup(doc, (name,) if name else ())
    try:
        if not text_core.is_expression(text):
            try:
                find(text)
            except KeyError:
                text = text_core.literal(text)
        return text, text_core.evaluate(text, find)
    except text_core.TextError as exc:
        raise core.ParameterError(str(exc))


def put(doc, name, text):
    kept, _shown = read(doc, text, name)
    obj, prop = _container(doc), core.prop_name(name)
    if getattr(obj, prop) != kept:
        setattr(obj, prop, kept)


def row(doc, obj, name):
    """The parameter's row in Change Parameters (parameters.user_rows)."""
    from . import parameters

    typed = source(doc, name)
    shown = value(doc, name)
    return {
        "name": name,
        "unit": UNIT,
        "kind": UNIT,
        "expression": typed,
        "shown": typed,
        "value": shown,
        "display": shown,
        "comment": parameters.comment_of(obj, core.prop_name(name)),
        "favorite": name in parameters._list(obj, parameters.FAVORITES_PROP),
    }


def _sketch_texts(doc):
    from . import text

    return [obj for obj in doc.Objects if text.is_text(obj)]


def users(doc, name):
    """What uses the parameter `name` (a text or a number) in a text: other text parameters and the
    sketches with a Text that names it."""
    known = set([name])
    found = []
    for other in names(doc):
        if other != name and name in text_core.names_in(source(doc, other), known):
            found.append(tr("the parameter {name}", name=other))
    for obj in _sketch_texts(doc):
        if name in text_core.names_in(obj.Text, known):
            where = tr("the text in {sketch}", sketch=(obj.Sketch.Label if obj.Sketch is not None else obj.Label))
            if where not in found:
                found.append(where)
    return found


def renamed(doc, old, new):
    """The parameter `old` is called `new` now: every text that names it follows."""
    obj = _container(doc)
    for other in names(doc):
        typed = source(doc, other)
        if text_core.rename(typed, old, new) != typed:
            setattr(obj, core.prop_name(other), text_core.rename(typed, old, new))
    for item in _sketch_texts(doc):
        if text_core.rename(item.Text, old, new) != item.Text:
            item.Text = text_core.rename(item.Text, old, new)
