# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a rule check (erc.py, drc.py) has found."""

from dataclasses import dataclass, field

from ..i18n import Text, pair

LEVELS = ("error", "warning", "ignore")


@dataclass
class Finding:
    """`rule`: KiCad's name of the rule where it is the same one ("clearance", "pin_not_connected"). `text`: a sentence for
    the person. `items`: the uids of what is concerned. `place`: (x, y) in nm on the board or sheet."""

    rule: str
    severity: str
    text: str
    items: list = field(default_factory=list)
    place: tuple = None
    layer: str = ""
    sheet: str = ""  # the sheet path (ERC)
    value: float = None  # what was measured (nm)
    limit: float = None  # what the rule asks for (nm)
    about: str = ""  # which pin, where the items alone do not say it ("U1.3")

    def key(self):
        """The same for the same finding after a save, a move or a new check: how an accepted one is kept."""
        more = ["about " + self.about] if self.about else []
        return "|".join([self.rule, self.sheet, self.layer] + sorted(set(self.items)) + more)


def worse(finding, before):
    """Is an accepted finding worse now than what was measured (nm) when it was accepted, by more than a micrometre?"""
    if finding.value is None or finding.limit is None or before is None:
        return False
    if finding.rule == "too_many_vias":  # (a number, no length)
        return finding.value > before
    more = before - finding.value if finding.value < finding.limit else finding.value - before
    return more > 1_000


def big(text):
    """The text with a capital at its start, in the language it is shown in too."""
    if isinstance(text, Text):
        return pair(big(text.english), big(text.shown))
    return text[:1].upper() + text[1:]


def sort(findings):
    """Errors first, then by rule and place."""
    return sorted(findings, key=lambda f: (LEVELS.index(f.severity), f.rule, f.sheet, f.layer, f.place or (0, 0), f.key()))
