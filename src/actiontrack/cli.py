"""Command line entry point: argument parsing, exit codes and dispatch.

Conventions (D-25, D-26): exit 0 success, 1 runtime error, 2 usage error;
results go to stdout, errors/warnings/notices to stderr. ``--db`` and
``--today`` are accepted both before and after the subcommand.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from actiontrack import clock

DEFAULT_DB = "actiontrack.db"


def _iso_date(text: str) -> str:
    """argparse type for ``--today``: strict ISO date, error names the value."""
    try:
        clock.parse_iso_date(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"invalid date '{text}' (expected YYYY-MM-DD)"
        ) from None
    return text


def _add_globals(parser: argparse.ArgumentParser, *, suppress: bool) -> None:
    # On subparsers the default is SUPPRESS so a value given before the
    # subcommand is not overwritten by the subparser's own default.
    parser.add_argument(
        "--db",
        metavar="PATH",
        type=Path,
        default=argparse.SUPPRESS if suppress else Path(DEFAULT_DB),
        help="database file (default: ./%s)" % DEFAULT_DB,
    )
    parser.add_argument(
        "--today",
        metavar="YYYY-MM-DD",
        type=_iso_date,
        default=argparse.SUPPRESS if suppress else None,
        help="treat this date as today (default: system date)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="actiontrack",
        description="Track action items from markdown meeting notes.",
    )
    _add_globals(parser, suppress=False)
    sub = parser.add_subparsers(dest="command", metavar="<command>")
    sub.required = True

    p = sub.add_parser("ingest", help="read a folder of markdown notes")
    _add_globals(p, suppress=True)
    p.add_argument("folder", help="folder containing the .md notes")
    p.add_argument("--people", metavar="FILE", help="CSV with header name,email")

    p = sub.add_parser("list", help="show tracked action items")
    _add_globals(p, suppress=True)
    p.add_argument("--owner", metavar="NAME")
    p.add_argument("--status", metavar="STATUS")
    p.add_argument("--due-before", metavar="YYYY-MM-DD", dest="due_before")
    p.add_argument("--include-orphaned", action="store_true", dest="include_orphaned")

    p = sub.add_parser("done", help="mark an item done")
    _add_globals(p, suppress=True)
    p.add_argument("id", help="item ID shown by list")

    p = sub.add_parser("followup", help="prepare follow-up Gmail drafts (never sends)")
    _add_globals(p, suppress=True)
    p.add_argument("owner", nargs="?", help="full name, unique first name or First L.")
    p.add_argument("--all", action="store_true", help="every owner with open items")
    p.add_argument("--json", action="store_true", help="print the draft payloads as JSON")
    p.add_argument("--record", nargs=2, metavar=("REQUEST_ID", "GMAIL_DRAFT_ID"))
    p.add_argument("--failed", nargs=2, metavar=("REQUEST_ID", "REASON"))
    return parser


def _dispatch(args: argparse.Namespace) -> int:
    # Imported lazily so each command's module is only needed when it runs.
    if args.command == "ingest":
        from actiontrack import ingest

        return ingest.run(args)
    if args.command == "list":
        from actiontrack import listing

        return listing.run(args)
    if args.command == "done":
        from actiontrack import done

        return done.run(args)
    if args.command == "followup":
        from actiontrack import followup

        return followup.run(args)
    raise AssertionError(args.command)  # pragma: no cover


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return the exit code (never raises SystemExit)."""
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # argparse: --help (0) and usage errors (2)
        code = exc.code
        return code if isinstance(code, int) else (0 if code is None else 2)
    return _dispatch(args)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
