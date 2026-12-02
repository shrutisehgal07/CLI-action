"""The ``ingest`` command: validate, read notes, sync the database, report."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

EXIT_OK, EXIT_ERROR, EXIT_USAGE = 0, 1, 2


def eprint(message: str) -> None:
    print(message, file=sys.stderr)


def validate_folder(folder: Path) -> str | None:
    """Return an error message when ``folder`` cannot be ingested, else None.

    Missing, not a folder, or unreadable: all usage errors (ING-074, D-74).
    Nothing is created or written here.
    """
    if not folder.exists():
        return f"error: folder not found: {folder}"
    if not folder.is_dir():
        return f"error: not a folder: {folder}"
    try:
        os.listdir(folder)
    except OSError as exc:
        return f"error: cannot read folder {folder}: {exc.strerror or exc}"
    return None


def run(args: argparse.Namespace) -> int:
    folder = Path(args.folder)
    problem = validate_folder(folder)
    if problem:
        eprint(problem)
        return EXIT_USAGE
    raise NotImplementedError("ingest: reading notes is implemented by T-ING-02 onwards")
