"""Owner parsing and resolution (ING-029..039, ING-080, ING-085, D-05, D-10, D-27, D-68).

Pure functions: no database, no I/O. People are passed in as ``Person`` tuples.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import NamedTuple

GROUP_WORDS = {"everyone", "team", "someone", "tbd", "owner"}

_AT_FORM = re.compile(r"(@[^\s:]+):\s*(.*)", re.S)
_TO = re.compile(r"\s+to\s+", re.I)
_HELPER = re.compile(r"(.*?)\s*\(\s*(.*?)\s*\)\s*", re.S)
_INITIAL = re.compile(r"([A-Za-zÀ-ɏ][^\s.]*)\s+([^\W\d_])\.?", re.U)


class Person(NamedTuple):
    id: int
    full_name: str

    @property
    def first_name(self) -> str:
        return self.full_name.split(" ", 1)[0]

    @property
    def surname(self) -> str:
        parts = self.full_name.split(" ", 1)
        return parts[1] if len(parts) > 1 else ""


@dataclass
class OwnerSpec:
    names: list[str]            # owner names as written (``A & B`` gives two)
    helper: str | None = None   # ``with Priya`` from ``Lena (with Priya)``


@dataclass
class Resolution:
    state: str                  # resolved | ambiguous | unassigned
    raw: str                    # owner text as written
    candidates: list[Person] = field(default_factory=list)  # one when resolved, 2+ when ambiguous
    unknown: bool = False       # an owner name that matched nobody (warn)


def split_item_text(text: str) -> tuple[str, str]:
    """Split checkbox / ACTION text into (owner text, task text).

    ``@name: task`` gives owner ``@name``; otherwise the owner is the text before
    the first `` to `` (case-insensitive). With neither, the owner is empty and
    the whole text is the task (ING-029, ING-030, ING-080).
    """
    m = _AT_FORM.fullmatch(text)
    if m:
        return m.group(1), m.group(2).strip()
    m = _TO.search(text)
    if m:
        return text[: m.start()].strip(), text[m.end():].strip()
    return "", text.strip()


def parse_owner_text(owner_text: str) -> OwnerSpec:
    """``A & B`` -> two names; ``Name (with X)`` -> name plus helper note."""
    text = owner_text.strip()
    helper = None
    m = _HELPER.fullmatch(text)
    if m:
        text, helper = m.group(1).strip(), m.group(2).strip() or None
    names = [part.strip() for part in text.split("&")]
    return OwnerSpec([n for n in names if n] or [""], helper)


def _matches(name: str, pool: list[Person]) -> list[Person]:
    """People in ``pool`` that ``name`` can mean: full name, ``First L(.)`` or bare first name."""
    wanted = re.sub(r"\s+", " ", name.lstrip("@").strip()).casefold()
    if not wanted:
        return []
    exact = [p for p in pool if p.full_name.casefold() == wanted]
    if exact:
        return exact
    if " " not in wanted:
        return [p for p in pool if p.first_name.casefold() == wanted]
    m = _INITIAL.fullmatch(wanted)
    if m:
        first, initial = m.group(1), m.group(2)
        return [
            p for p in pool
            if p.first_name.casefold() == first and p.surname.casefold().startswith(initial)
        ]
    return []


def resolve(name: str, attendees: list[Person], everyone: list[Person]) -> Resolution:
    """Resolve one owner name: the meeting's attendees first, then all known people (D-10)."""
    raw = name.strip()
    if raw.lstrip("@").casefold() in GROUP_WORDS or not raw:
        return Resolution("unassigned", raw)
    found = _matches(raw, attendees) or _matches(raw, everyone)
    if len(found) == 1:
        return Resolution("resolved", raw, found)
    if len(found) > 1:
        return Resolution("ambiguous", raw, sorted(found, key=lambda p: p.full_name))
    return Resolution("unassigned", raw, unknown=True)
