"""Find the ``.md`` files of a folder tree and classify each as note text or skipped.

Bytes become text here: UTF-8 with an optional BOM, CRLF/LF alike. Files that
are empty, not valid UTF-8, contain NUL bytes, or cannot be read are skipped
with a reason (ING-007..ING-010); other extensions are never looked at.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

BOM = b"\xef\xbb\xbf"


@dataclass(frozen=True)
class NoteFile:
    rel: str            # path relative to the ingested folder, always with "/"
    text: str           # decoded, BOM stripped
    content_hash: str   # sha256 of the raw bytes


@dataclass(frozen=True)
class Skip:
    rel: str
    reason: str


@dataclass
class Discovery:
    notes: list[NoteFile]
    skipped: list[Skip]
    md_count: int       # every .md file found, valid or not


def classify(rel: str, data: bytes) -> NoteFile | Skip:
    """Turn raw file bytes into note text, or a skip with its reason."""
    content_hash = hashlib.sha256(data).hexdigest()
    body = data[len(BOM):] if data.startswith(BOM) else data
    if b"\x00" in body:
        return Skip(rel, "not valid UTF-8 text (contains NUL bytes: corrupt or binary file)")
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        return Skip(rel, "not valid UTF-8 text (corrupt or binary file)")
    if not text.strip():
        return Skip(rel, "empty file (no content)")
    return NoteFile(rel, text, content_hash)


def discover(folder: Path) -> Discovery:
    """Scan ``folder`` recursively for ``.md`` files (case-insensitive), sorted by path."""
    found: list[tuple[str, Path]] = []
    skipped: list[Skip] = []

    def on_error(exc: OSError) -> None:
        name = Path(exc.filename).name if exc.filename else str(folder)
        skipped.append(Skip(name + "/", f"folder cannot be read ({exc.strerror or exc})"))

    for root, dirs, files in os.walk(folder, onerror=on_error):
        dirs.sort()
        for name in sorted(files):
            if name.lower().endswith(".md"):
                path = Path(root) / name
                found.append((path.relative_to(folder).as_posix(), path))
    found.sort(key=lambda item: item[0])

    notes: list[NoteFile] = []
    for rel, path in found:
        try:
            data = path.read_bytes()
        except OSError as exc:
            skipped.append(Skip(rel, f"file cannot be read ({exc.strerror or exc})"))
            continue
        result = classify(rel, data)
        if isinstance(result, Skip):
            skipped.append(result)
        else:
            notes.append(result)
    return Discovery(notes=notes, skipped=skipped, md_count=len(found))
