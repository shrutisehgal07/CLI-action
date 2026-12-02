"""Task normalisation for the duplicate key (DM-013, D-38)."""

from __future__ import annotations

import re

FILLER_WORDS = {"the", "a", "an"}
_NOT_WORD_OR_SPACE = re.compile(r"[^\w\s]|_")


def task_key(task: str) -> str:
    """Lower-case, punctuation to spaces, drop the whole words the/a/an, single-space join.

    ``str.split()`` splits on any Unicode whitespace, so tabs and no-break
    spaces behave like spaces. ``welcome-email`` gives ``welcome email`` and
    ``Acme's`` gives ``acme s``.
    """
    cleaned = _NOT_WORD_OR_SPACE.sub(" ", task.lower())
    return " ".join(word for word in cleaned.split() if word not in FILLER_WORDS)
