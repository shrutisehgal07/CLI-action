"""Ingest report: summary counts on stdout; skipped files and warnings on stderr."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field


@dataclass
class Report:
    files_read: int = 0
    items_new: int = 0
    items_updated: int = 0
    duplicates_merged: int = 0
    unchanged_files: int = 0
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (file, reason)
    warnings: list[str] = field(default_factory=list)

    def warn(self, message: str) -> None:
        self.warnings.append(message)

    def summary_lines(self) -> list[str]:
        return [
            f"files read: {self.files_read}",
            f"items new: {self.items_new}",
            f"items updated: {self.items_updated}",
            f"duplicates merged: {self.duplicates_merged}",
            f"unchanged files: {self.unchanged_files}",
        ]

    def print(self) -> None:
        """Summary to stdout; then skipped files, then warnings, to stderr (D-26)."""
        for line in self.summary_lines():
            print(line)
        for name, reason in self.skipped:
            print(f"skipped: {name}: {reason}", file=sys.stderr)
        for message in self.warnings:
            print(f"warning: {message}", file=sys.stderr)
