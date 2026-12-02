"""Fixture builders: sample-note copies, inline notes and the named sets of Test.md."""

from __future__ import annotations

import shutil
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SAMPLES = FIXTURES / "notes"

# Named sets from specs/list.md (files in tests/fixtures/notes/).
SETS: dict[str, list[str]] = {
    "QP": [
        "2026-09-01-quote-portal-kickoff.md",
        "2026-09-08-quote-portal-weekly.md",
        "2026-09-15-quote-portal-weekly.md",
    ],
    "BM": ["2026-09-17-billing-migration-sync.md"],
    "SU": ["2026-10-07-standup.md"],
    "AR": [
        "2026-09-10-acme-renewal-prep.md",
        "2026-09-28-acme-renewal-checkin.md",
        "2026-10-14-acme-renewal-wrapup.md",
    ],
    "BC": [
        "2026-09-29-billing-cutover-planning.md",
        "2026-10-08-billing-go-no-go.md",
    ],
}

LT_TASK = (
    "write up the findings from all twelve customer interviews, including quotes, "
    "pain points, feature requests and the pricing feedback from Orbit Labs and Acme"
)


def sample_names(*, md_only: bool = False) -> list[str]:
    names = sorted(p.name for p in SAMPLES.iterdir() if p.is_file())
    return [n for n in names if n.lower().endswith(".md")] if md_only else names


def copy_samples(dest: Path, names: list[str] | None = None) -> Path:
    """Copy sample notes (default: all 36) into ``dest`` as writable files."""
    dest.mkdir(parents=True, exist_ok=True)
    for name in names if names is not None else sample_names():
        shutil.copyfile(SAMPLES / name, dest / name)
    return dest


def write_note(folder: Path, filename: str, text: str | bytes) -> Path:
    """Write raw text (UTF-8, LF) or bytes to ``folder/filename``."""
    path = folder / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_bytes(text.encode("utf-8"))
    return path


def make_note(
    folder: Path,
    filename: str,
    *,
    title: str = "T",
    date: str = "2026-10-01",
    attendees: str | list[str] | None = "Sam Okafor",
    items: list[str] | tuple[str, ...] = (),
    body: str = "",
) -> Path:
    """Write a note in the standard header format.

    ``items`` are written verbatim (include ``- [ ]`` yourself) under
    ``## Action items``; ``attendees=None`` omits the Attendees line.
    """
    lines = [f"# Meeting: {title}", f"Date: {date}"]
    if attendees is not None:
        joined = attendees if isinstance(attendees, str) else ", ".join(attendees)
        lines.append(f"Attendees: {joined}")
    lines.append("")
    if body:
        lines += [body, ""]
    lines += ["## Action items", ""]
    lines += list(items)
    return write_note(folder, filename, "\n".join(lines) + "\n")


def edit_note(path: Path, old: str, new: str) -> None:
    """Replace text in a (copied, writable) note; fails loudly if absent."""
    text = path.read_bytes().decode("utf-8")
    assert old in text, f"{old!r} not found in {path.name}"
    path.write_bytes(text.replace(old, new, 1).encode("utf-8"))


def remove_line(path: Path, line_text: str) -> None:
    """Remove the line containing ``line_text`` from a copied note."""
    data = path.read_bytes().decode("utf-8")
    kept = [ln for ln in data.splitlines(keepends=True) if line_text not in ln]
    assert len(kept) < len(data.splitlines(keepends=True)), f"{line_text!r} not found"
    path.write_bytes("".join(kept).encode("utf-8"))


def build_set(folder: Path, name: str) -> Path:
    """Create the named fixture set of Test.md in ``folder``.

    Names: QP, BM, SU, AR, BC (sample files), TB, LT, CONFIRM-ONLY, SAME-DATE,
    KARAN-3 (sample files plus the new inline fixtures stated in the specs).
    OR and OX are the *first* ingest of SU and AR; the edit that orphans an
    item is made by the test with ``remove_line`` before re-ingesting.
    """
    key = name.upper()
    if key in ("OR", "OX"):
        key = "SU" if key == "OR" else "AR"
    if key in SETS:
        return copy_samples(folder, SETS[key])
    folder.mkdir(parents=True, exist_ok=True)
    if key == "TB":
        copy_samples(folder, ["2026-09-30-standup.md"])
        make_note(
            folder, "2026-09-30-finance-huddle.md", title="Finance huddle",
            date="2026-09-30", attendees="Karan Joshi, Sam Okafor",
            items=["- [ ] Karan to approve the Q4 cloud spend by 2026-10-02"],
        )
    elif key == "LT":
        make_note(
            folder, "2026-10-21-research-readout.md", title="Research readout",
            date="2026-10-21", attendees="Lena Fischer, Meera Iyer",
            items=[f"- [ ] Lena to {LT_TASK} by 2026-10-30"],
        )
    elif key == "CONFIRM-ONLY":
        make_note(
            folder, "2026-10-01-release-pairing.md", title="Release pairing",
            date="2026-10-01", attendees="Priya Nair, Priya Shah",
            items=["- [ ] Priya to update the release notes by 2026-10-20"],
        )
    elif key == "SAME-DATE":
        for fn, title in (("2026-10-01-alpha-sync.md", "Alpha sync"),
                          ("2026-10-01-beta-sync.md", "Beta sync")):
            make_note(folder, fn, title=title, date="2026-10-01",
                      attendees="Karan Joshi", items=["- [ ] Karan to file the expense report"])
    elif key == "KARAN-3":
        make_note(
            folder, "2026-10-01-karan-sync.md", title="Karan sync", date="2026-10-01",
            attendees="Karan Joshi",
            items=["- [ ] Karan to do a by 2026-10-05",
                   "- [ ] Karan to do b by 2026-10-10",
                   "- [ ] Karan to do c by 2026-10-20"],
        )
    else:
        raise KeyError(f"unknown fixture set {name!r}")
    return folder
