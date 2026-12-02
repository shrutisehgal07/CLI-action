"""In-process CLI runner: returns stdout, stderr and the exit code."""

from __future__ import annotations

import contextlib
import io
from dataclasses import dataclass
from pathlib import Path

from actiontrack.cli import main

DEFAULT_TODAY = "2026-10-15"


@dataclass
class CliResult:
    stdout: str
    stderr: str
    code: int

    @property
    def out_lines(self) -> list[str]:
        return self.stdout.splitlines()

    @property
    def err_lines(self) -> list[str]:
        return self.stderr.splitlines()


def run_cli(*argv: str, db: Path | str | None = None, today: str | None = DEFAULT_TODAY) -> CliResult:
    """Call ``main(argv)`` in process.

    ``--db`` and ``--today`` are prepended (before the subcommand) unless the
    caller already passes them, or passes ``db=None`` / ``today=None``.
    """
    args = [str(a) for a in argv]
    prefix: list[str] = []
    if db is not None and "--db" not in args:
        prefix += ["--db", str(db)]
    if today is not None and "--today" not in args:
        prefix += ["--today", today]
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(prefix + args)
    return CliResult(out.getvalue(), err.getvalue(), code)
